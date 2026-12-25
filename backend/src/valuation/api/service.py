"""Application service orchestrating ingestion, standardization, valuation, and Excel export."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from valuation.config import Settings, get_settings
from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.valuation import (
    DCFAssumptions,
    LBOAssumptions,
    MonteCarloAssumptions,
    ValuationPackage,
)
from valuation.engine.orchestrator import build_valuation_package
from valuation.export.workbook_builder import WorkbookBuildResult, build_valuation_workbook
from valuation.ingestion.cache import SQLiteCache
from valuation.ingestion.market_client import MarketClient
from valuation.ingestion.peer_resolver import PeerResolution, PeerResolver
from valuation.ingestion.sec_client import SECClient
from valuation.standardization.normalizer import FinancialNormalizer


class ValuationService:
    """Thread-safe coordinator with in-memory hot cache for sub-50ms DCF/LBO/MC recalculation."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.cache = SQLiteCache(self.settings.resolved_cache_db_path)
        self.sec_client = SECClient(self.settings, self.cache)
        self.market_client = MarketClient(self.settings, self.cache)
        self.peer_resolver = PeerResolver(self.sec_client)
        self.normalizer = FinancialNormalizer()
        self._lock = threading.Lock()
        self._mem_datasets: dict[str, tuple[CompanyFinancials, MarketSnapshot]] = {}
        self._mem_peers: dict[str, PeerResolution] = {}

    def _load_company(
        self,
        ticker: str,
        force_refresh: bool = False,
        include_beta_regression: bool = True,
    ) -> tuple[CompanyFinancials, MarketSnapshot]:
        norm = SECClient.normalize_ticker(ticker)
        with self._lock:
            if not force_refresh and norm in self._mem_datasets:
                fin_mem, mkt_mem = self._mem_datasets[norm]
                if not include_beta_regression or mkt_mem.ols_beta is not None:
                    return fin_mem, mkt_mem

        cik, title = self.sec_client.lookup_cik(norm)
        submissions = self.sec_client.get_submissions(cik, force_refresh=force_refresh)
        company_facts = self.sec_client.get_company_facts(cik, force_refresh=force_refresh)
        url_index = self.sec_client.build_filing_url_index(cik, submissions)

        financials = self.normalizer.normalize(
            ticker=norm,
            cik=cik,
            company_name=title,
            company_facts=company_facts,
            submissions=submissions,
            url_index=url_index,
        )
        market = self.market_client.get_market_snapshot(
            norm,
            force_refresh=force_refresh,
            include_beta_regression=include_beta_regression,
        )

        with self._lock:
            self._mem_datasets[norm] = (financials, market)
        return financials, market

    def _load_peers(
        self,
        peer_tickers: list[str],
        force_refresh: bool = False,
    ) -> tuple[list[tuple[CompanyFinancials, MarketSnapshot]], dict[str, str]]:
        if not peer_tickers:
            return [], {}
        loaded: list[tuple[CompanyFinancials, MarketSnapshot]] = []
        failed: dict[str, str] = {}
        # SECClient rate limiter is thread-safe (<= 8 req/s) while Yahoo Finance requests run concurrently
        with ThreadPoolExecutor(max_workers=min(4, len(peer_tickers))) as pool:
            futures = {
                pt: pool.submit(
                    self._load_company,
                    pt,
                    force_refresh=force_refresh,
                    include_beta_regression=False,
                )
                for pt in peer_tickers
            }
            for pt, fut in futures.items():
                try:
                    loaded.append(fut.result())
                except Exception as exc:
                    failed[pt] = str(exc)
        return loaded, failed

    def analyze(
        self,
        ticker: str,
        force_refresh: bool = False,
        include_operating_leases: bool = False,
        mid_year_convention: bool = True,
        peer_override: list[str] | None = None,
        assumptions_override: DCFAssumptions | None = None,
        lbo_assumptions_override: LBOAssumptions | None = None,
        mc_assumptions_override: MonteCarloAssumptions | None = None,
        active_scenario: str = "base",
        base_assumptions_override: DCFAssumptions | None = None,
    ) -> ValuationPackage:
        norm = SECClient.normalize_ticker(ticker)
        target_fin, target_mkt = self._load_company(norm, force_refresh=force_refresh)

        if peer_override is not None:
            # Keep manual/URL peer overrides strictly request-scoped so they never leak into default cached peers
            peer_res = self.peer_resolver.resolve_peers_detailed(
                norm, sic=target_fin.sic, manual_override=peer_override
            )
        else:
            with self._lock:
                peer_res = self._mem_peers.get(norm)
            if peer_res is None or force_refresh:
                peer_res = self.peer_resolver.resolve_peers_detailed(norm, sic=target_fin.sic)
                with self._lock:
                    self._mem_peers[norm] = peer_res

        peer_datasets, failed_peers = self._load_peers(peer_res.peers, force_refresh=force_refresh)
        return build_valuation_package(
            financials=target_fin,
            market=target_mkt,
            peer_datasets=peer_datasets,
            assumptions_override=assumptions_override,
            lbo_assumptions_override=lbo_assumptions_override,
            mc_assumptions_override=mc_assumptions_override,
            include_operating_leases=include_operating_leases,
            mid_year_convention=mid_year_convention,
            failed_peers=failed_peers,
            peer_source=peer_res.source,
            peer_warning=peer_res.warning,
            active_scenario=active_scenario,
            base_assumptions_override=base_assumptions_override,
        )

    def recalculate(
        self,
        ticker: str,
        assumptions: DCFAssumptions,
        peers: list[str] | None = None,
        lbo_assumptions: LBOAssumptions | None = None,
        mc_assumptions: MonteCarloAssumptions | None = None,
        active_scenario: str = "base",
        base_assumptions: DCFAssumptions | None = None,
    ) -> ValuationPackage:
        norm = SECClient.normalize_ticker(ticker)
        return self.analyze(
            ticker=norm,
            force_refresh=False,
            include_operating_leases=assumptions.include_operating_leases,
            mid_year_convention=assumptions.mid_year_convention,
            peer_override=peers,
            assumptions_override=assumptions,
            lbo_assumptions_override=lbo_assumptions,
            mc_assumptions_override=mc_assumptions,
            active_scenario=active_scenario,
            base_assumptions_override=base_assumptions,
        )

    def export_xlsx(
        self,
        ticker: str,
        assumptions: DCFAssumptions | None = None,
        lbo_assumptions: LBOAssumptions | None = None,
        mc_assumptions: MonteCarloAssumptions | None = None,
        peers: list[str] | None = None,
        output_path: Path | None = None,
        active_scenario: str = "base",
        base_assumptions: DCFAssumptions | None = None,
    ) -> tuple[WorkbookBuildResult, ValuationPackage]:
        norm = SECClient.normalize_ticker(ticker)
        pkg = self.analyze(
            ticker=norm,
            force_refresh=False,
            include_operating_leases=assumptions.include_operating_leases if assumptions else False,
            mid_year_convention=assumptions.mid_year_convention if assumptions else True,
            peer_override=peers,
            assumptions_override=assumptions,
            lbo_assumptions_override=lbo_assumptions,
            mc_assumptions_override=mc_assumptions,
            active_scenario=active_scenario,
            base_assumptions_override=base_assumptions,
        )
        if output_path is None:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            output_path = self.settings.resolved_outputs_dir / f"{norm}_Meridian_Valuation_{stamp}.xlsx"
        build_res = build_valuation_workbook(pkg, output_path)
        return build_res, pkg

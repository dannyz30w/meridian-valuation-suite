"""Pure Comparable Company Analysis (Comps) engine using SEC-audited LTM multiples."""

from __future__ import annotations

import statistics

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import Severity
from valuation.domain.valuation import (
    CompsImpliedRange,
    CompsOutput,
    CompsSummaryStats,
    EVBridge,
    MultipleSummaryStats,
    PeerCompanyMetrics,
)
from valuation.engine.ev_bridge import compute_ev_bridge


def _excel_percentile(values: list[float], p: float) -> float | None:
    """Linear-interpolation percentile matching Excel's classic PERCENTILE(range, p)."""
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    if n == 1:
        return s[0]
    pos = (n - 1) * p
    low = int(pos)
    high = min(low + 1, n - 1)
    frac = pos - low
    return s[low] + (s[high] - s[low]) * frac


def _stats(values: list[float | None]) -> MultipleSummaryStats:
    clean = [v for v in values if v is not None and v > 0]
    if not clean:
        return MultipleSummaryStats(count=0)
    return MultipleSummaryStats(
        count=len(clean),
        p25=_excel_percentile(clean, 0.25),
        median=statistics.median(clean),
        mean=statistics.mean(clean),
        p75=_excel_percentile(clean, 0.75),
    )


def _company_metrics(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    include_operating_leases: bool,
    is_target: bool,
) -> PeerCompanyMetrics:
    bridge = compute_ev_bridge(financials, market, include_operating_leases=include_operating_leases)
    ltm_key = financials.ltm_label
    is_ltm = financials.income_statement[ltm_key]
    rev = is_ltm.revenue.value
    ebitda = is_ltm.ebitda_memo.value
    ebit = is_ltm.ebit.value
    ni = is_ltm.net_income.value
    ebitda_margin = (ebitda / rev) if (rev is not None and rev > 0 and ebitda is not None) else None
    warn_count = sum(1 for a in financials.audit_log if a.severity == Severity.WARNING)

    return PeerCompanyMetrics(
        ticker=financials.ticker,
        company_name=financials.company_name,
        is_target=is_target,
        period_label=ltm_key,
        share_price=market.price,
        diluted_shares_m=bridge.diluted_shares_m,
        market_cap=bridge.market_cap,
        total_debt=bridge.total_debt_used,
        preferred_stock=bridge.preferred_stock,
        minority_interest=bridge.minority_interest,
        cash_and_st_investments=bridge.cash_and_st_investments,
        net_debt=bridge.net_debt,
        enterprise_value=bridge.enterprise_value,
        ltm_revenue=rev,
        ltm_ebitda=ebitda,
        ltm_ebit=ebit,
        ltm_net_income=ni,
        ebitda_margin=ebitda_margin,
        ev_revenue=bridge.ltm_ev_revenue,
        ev_ebitda=bridge.ltm_ev_ebitda,
        ev_ebit=bridge.ltm_ev_ebit,
        pe=bridge.ltm_pe,
        warning_count=warn_count,
    )


def compute_comps(
    target_financials: CompanyFinancials,
    target_market: MarketSnapshot,
    target_ev_bridge: EVBridge,
    peer_datasets: list[tuple[CompanyFinancials, MarketSnapshot]],
    include_operating_leases: bool = False,
    failed_peers: dict[str, str] | None = None,
    peer_source: str = "curated_cluster",
    peer_warning: str | None = None,
) -> CompsOutput:
    """Compute peer trading multiples (target strictly excluded from stats) and implied valuation."""
    target_row = _company_metrics(target_financials, target_market, include_operating_leases, is_target=True)
    peer_rows = [
        _company_metrics(pf, pm, include_operating_leases, is_target=False)
        for pf, pm in peer_datasets
        if pf.ticker.upper() != target_financials.ticker.upper()
    ]

    # Target is strictly excluded from peer summary statistics
    summary = CompsSummaryStats(
        ev_revenue=_stats([p.ev_revenue for p in peer_rows]),
        ev_ebitda=_stats([p.ev_ebitda for p in peer_rows]),
        ev_ebit=_stats([p.ev_ebit for p in peer_rows]),
        pe=_stats([p.pe for p in peer_rows]),
    )

    ltm_is = target_financials.income_statement[target_financials.ltm_label]
    shares = target_ev_bridge.diluted_shares_m
    net_debt = target_ev_bridge.net_debt

    def _ev_implied_range(
        metric_key: str,
        label: str,
        metric_val: float | None,
        stat: MultipleSummaryStats,
    ) -> CompsImpliedRange:
        if metric_val is None or metric_val <= 0 or stat.count == 0 or shares <= 0:
            return CompsImpliedRange(
                metric=metric_key,
                label=label,
                target_metric_value=metric_val,
                low_multiple=stat.p25,
                mid_multiple=stat.median,
                high_multiple=stat.p75,
            )
        low_ev = metric_val * stat.p25 if stat.p25 is not None else None
        mid_ev = metric_val * stat.median if stat.median is not None else None
        high_ev = metric_val * stat.p75 if stat.p75 is not None else None
        return CompsImpliedRange(
            metric=metric_key,
            label=label,
            target_metric_value=metric_val,
            low_multiple=stat.p25,
            mid_multiple=stat.median,
            high_multiple=stat.p75,
            low_ev=low_ev,
            mid_ev=mid_ev,
            high_ev=high_ev,
            low_share_price=(low_ev - net_debt) / shares if low_ev is not None else None,
            mid_share_price=(mid_ev - net_debt) / shares if mid_ev is not None else None,
            high_share_price=(high_ev - net_debt) / shares if high_ev is not None else None,
        )

    def _pe_implied_range(ni_val: float | None, stat: MultipleSummaryStats) -> CompsImpliedRange:
        if ni_val is None or ni_val <= 0 or stat.count == 0 or shares <= 0:
            return CompsImpliedRange(
                metric="pe",
                label="Comps — LTM P/E",
                target_metric_value=ni_val,
                low_multiple=stat.p25,
                mid_multiple=stat.median,
                high_multiple=stat.p75,
            )
        eps = ni_val / shares
        return CompsImpliedRange(
            metric="pe",
            label="Comps — LTM P/E",
            target_metric_value=ni_val,
            low_multiple=stat.p25,
            mid_multiple=stat.median,
            high_multiple=stat.p75,
            low_ev=(eps * stat.p25 * shares + net_debt) if stat.p25 is not None else None,
            mid_ev=(eps * stat.median * shares + net_debt) if stat.median is not None else None,
            high_ev=(eps * stat.p75 * shares + net_debt) if stat.p75 is not None else None,
            low_share_price=eps * stat.p25 if stat.p25 is not None else None,
            mid_share_price=eps * stat.median if stat.median is not None else None,
            high_share_price=eps * stat.p75 if stat.p75 is not None else None,
        )

    implied_ranges = [
        _ev_implied_range("ev_revenue", "Comps — LTM EV / Revenue", ltm_is.revenue.value, summary.ev_revenue),
        _ev_implied_range("ev_ebitda", "Comps — LTM EV / EBITDA", ltm_is.ebitda_memo.value, summary.ev_ebitda),
        _ev_implied_range("ev_ebit", "Comps — LTM EV / EBIT", ltm_is.ebit.value, summary.ev_ebit),
        _pe_implied_range(ltm_is.net_income.value, summary.pe),
    ]

    return CompsOutput(
        target_ticker=target_financials.ticker,
        peer_tickers=[p.ticker for p in peer_rows],
        peer_source=peer_source,
        peer_warning=peer_warning,
        include_operating_leases=include_operating_leases,
        companies=[target_row, *peer_rows],
        summary_stats=summary,
        implied_ranges=implied_ranges,
        failed_peers=failed_peers or {},
    )

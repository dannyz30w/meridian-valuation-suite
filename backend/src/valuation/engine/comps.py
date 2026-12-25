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
    NTMCompanyMetrics,
    NTMCompsData,
    NTMCompsSummaryStats,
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

    # Optional Forward (NTM) consensus comps (Yahoo Finance estimates — NOT SEC-audited GAAP)
    def _ntm_row(mkt: MarketSnapshot, ltm_row: PeerCompanyMetrics) -> NTMCompanyMetrics:
        ntm_rev = mkt.ntm_revenue_m if (mkt.ntm_revenue_m is not None and mkt.ntm_revenue_m > 0) else None
        ntm_ebitda = (
            ntm_rev * ltm_row.ebitda_margin
            if (ntm_rev is not None and ltm_row.ebitda_margin is not None and ltm_row.ebitda_margin > 0)
            else None
        )
        fwd_eps = mkt.forward_eps if (mkt.forward_eps is not None and mkt.forward_eps > 0) else None
        ntm_ev_rev = (
            ltm_row.enterprise_value / ntm_rev
            if (ntm_rev is not None and ltm_row.enterprise_value > 0)
            else None
        )
        ntm_ev_ebitda = (
            ltm_row.enterprise_value / ntm_ebitda
            if (ntm_ebitda is not None and ltm_row.enterprise_value > 0)
            else None
        )
        ntm_pe = (
            (mkt.price / fwd_eps)
            if (fwd_eps is not None and fwd_eps > 0)
            else (mkt.forward_pe if (mkt.forward_pe is not None and mkt.forward_pe > 0) else None)
        )
        has_cons = any(x is not None for x in (ntm_rev, ntm_ebitda, fwd_eps, ntm_pe))
        return NTMCompanyMetrics(
            ticker=ltm_row.ticker,
            company_name=ltm_row.company_name,
            is_target=ltm_row.is_target,
            share_price=ltm_row.share_price,
            market_cap=ltm_row.market_cap,
            enterprise_value=ltm_row.enterprise_value,
            ntm_revenue=ntm_rev,
            ntm_ebitda=ntm_ebitda,
            forward_eps=fwd_eps,
            ntm_ev_revenue=ntm_ev_rev,
            ntm_ev_ebitda=ntm_ev_ebitda,
            ntm_pe=ntm_pe,
            has_consensus=has_cons,
        )

    ntm_target = _ntm_row(target_market, target_row)
    filtered_peers = [
        (pf, pm) for pf, pm in peer_datasets if pf.ticker.upper() != target_financials.ticker.upper()
    ]
    ntm_peers = [_ntm_row(pm, prow) for (_, pm), prow in zip(filtered_peers, peer_rows)]
    ntm_summary = NTMCompsSummaryStats(
        ev_revenue=_stats([p.ntm_ev_revenue for p in ntm_peers]),
        ev_ebitda=_stats([p.ntm_ev_ebitda for p in ntm_peers]),
        pe=_stats([p.ntm_pe for p in ntm_peers]),
    )
    ntm_pe_implied_ni = (
        ntm_target.forward_eps * shares if (ntm_target.forward_eps is not None and shares > 0) else None
    )
    ntm_implied_ranges = [
        _ev_implied_range("ntm_ev_revenue", "Comps — NTM EV / Revenue", ntm_target.ntm_revenue, ntm_summary.ev_revenue),
        _ev_implied_range("ntm_ev_ebitda", "Comps — NTM EV / EBITDA", ntm_target.ntm_ebitda, ntm_summary.ev_ebitda),
        _pe_implied_range(ntm_pe_implied_ni, ntm_summary.pe).model_copy(
            update={"metric": "ntm_pe", "label": "Comps — NTM P/E"}
        ),
    ]
    ntm_data = NTMCompsData(
        companies=[ntm_target, *ntm_peers],
        summary_stats=ntm_summary,
        implied_ranges=ntm_implied_ranges,
        coverage_count=sum(1 for p in ntm_peers if p.has_consensus),
    )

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
        ntm=ntm_data,
    )

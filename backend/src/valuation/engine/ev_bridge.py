"""Pure Enterprise Value Bridge calculation and share count reconciliation."""

from __future__ import annotations

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import AuditEntry, Severity
from valuation.domain.valuation import EVBridge


def _safe_ratio(numerator: float, denominator: float | None) -> float | None:
    if denominator is None or denominator <= 0:
        return None
    return numerator / denominator


def compute_ev_bridge(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    include_operating_leases: bool = False,
    audit_out: list[AuditEntry] | None = None,
) -> EVBridge:
    """Compute Market Cap, Net Debt, Enterprise Value, and LTM trading multiples."""
    ltm_key = financials.ltm_label
    is_ltm = financials.income_statement[ltm_key]
    bs_ltm = financials.balance_sheet[ltm_key]

    filing_shares = financials.latest_diluted_shares.value
    if filing_shares is None or filing_shares <= 0:
        if market.market_shares_m is not None and market.market_shares_m > 0:
            diluted_shares = market.market_shares_m
            if audit_out is not None:
                audit_out.append(
                    AuditEntry(
                        severity=Severity.WARNING,
                        category="SHARE_FALLBACK",
                        line_item="Diluted Shares",
                        period=ltm_key,
                        message="SEC diluted shares unavailable; used market-reported shares outstanding.",
                    )
                )
        else:
            raise ValueError(f"No valid share count available for {financials.ticker}.")
    else:
        diluted_shares = filing_shares
        if market.market_shares_m is not None and market.market_shares_m > 0:
            diff_pct = abs(market.market_shares_m - filing_shares) / filing_shares
            if diff_pct > 0.05 and audit_out is not None:
                audit_out.append(
                    AuditEntry(
                        severity=Severity.WARNING,
                        category="SHARE_RECONCILIATION",
                        line_item="Diluted Shares",
                        period=ltm_key,
                        message=(
                            f"SEC diluted shares ({filing_shares:,.1f}M) diverge by {diff_pct * 100:.1f}% "
                            f"from market-reported shares ({market.market_shares_m:,.1f}M). "
                            "Verify recent splits, buybacks, or share-class structures."
                        ),
                        policy_applied="Using SEC filing diluted shares for EV Bridge",
                    )
                )

    market_cap = market.price * diluted_shares
    debt_excl = bs_ltm.total_debt_excl_leases.value or 0.0
    leases_total = (bs_ltm.operating_lease_current.value or 0.0) + (
        bs_ltm.operating_lease_noncurrent.value or 0.0
    )
    debt_used = debt_excl + leases_total if include_operating_leases else debt_excl

    if leases_total > 0 and audit_out is not None:
        audit_out.append(
            AuditEntry(
                severity=Severity.INFO,
                category="LEASE_POLICY",
                line_item="Operating Lease Liabilities",
                period=ltm_key,
                message=(
                    f"Reported ASC 842 operating lease liabilities total ${leases_total:,.1f}M. "
                    f"Currently {'INCLUDED in' if include_operating_leases else 'EXCLUDED from'} EV Bridge Debt."
                ),
                policy_applied="Include Leases = " + str(include_operating_leases),
            )
        )

    preferred = bs_ltm.preferred_stock.value or 0.0
    minority = bs_ltm.minority_interest.value or 0.0
    cash_st = bs_ltm.total_cash_and_st_investments.value or 0.0

    net_debt = debt_used + preferred + minority - cash_st
    enterprise_value = market_cap + net_debt

    return EVBridge(
        share_price=market.price,
        diluted_shares_m=diluted_shares,
        market_cap=market_cap,
        include_operating_leases=include_operating_leases,
        total_debt_excl_leases=debt_excl,
        operating_leases_total=leases_total,
        total_debt_used=debt_used,
        preferred_stock=preferred,
        minority_interest=minority,
        cash_and_st_investments=cash_st,
        net_debt=net_debt,
        enterprise_value=enterprise_value,
        ltm_ev_revenue=_safe_ratio(enterprise_value, is_ltm.revenue.value),
        ltm_ev_ebitda=_safe_ratio(enterprise_value, is_ltm.ebitda_memo.value),
        ltm_ev_ebit=_safe_ratio(enterprise_value, is_ltm.ebit.value),
        ltm_pe=_safe_ratio(market_cap, is_ltm.net_income.value),
    )

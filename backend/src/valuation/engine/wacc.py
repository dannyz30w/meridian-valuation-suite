"""Pure WACC (Weighted Average Cost of Capital) calculation and implied Cost of Debt helper."""

from __future__ import annotations

from valuation.domain.financials import CompanyFinancials
from valuation.domain.provenance import AuditEntry, Severity
from valuation.domain.valuation import WACCInputs, WACCOutput


def estimate_pretax_cost_of_debt(
    financials: CompanyFinancials,
    risk_free_rate: float,
    include_operating_leases: bool = False,
    audit_out: list[AuditEntry] | None = None,
) -> float:
    """Estimate implied pre-tax Kd = LTM Interest Expense / Average Total Debt with sanity bounds."""
    ltm_key = financials.ltm_label
    fy_labels = financials.fy_labels
    prev_key = fy_labels[-1] if fy_labels else ltm_key
    if prev_key == ltm_key and len(fy_labels) >= 2:
        prev_key = fy_labels[-2]

    int_exp = financials.income_statement[ltm_key].interest_expense.value
    bs_ltm = financials.balance_sheet[ltm_key]
    bs_prev = financials.balance_sheet[prev_key]

    debt_ltm = (
        bs_ltm.total_debt_incl_leases.value
        if include_operating_leases
        else bs_ltm.total_debt_excl_leases.value
    ) or 0.0
    debt_prev = (
        bs_prev.total_debt_incl_leases.value
        if include_operating_leases
        else bs_prev.total_debt_excl_leases.value
    ) or 0.0
    avg_debt = (debt_ltm + debt_prev) / 2.0

    floor_kd = risk_free_rate + 0.005
    cap_kd = risk_free_rate + 0.10
    default_kd = risk_free_rate + 0.015

    if int_exp is None or int_exp <= 0 or avg_debt <= 1.0:
        if audit_out is not None:
            audit_out.append(
                AuditEntry(
                    severity=Severity.INFO,
                    category="COST_OF_DEBT_FALLBACK",
                    line_item="Pre-Tax Cost of Debt (Kd)",
                    period=ltm_key,
                    message=(
                        f"Implied Kd unavailable (Interest=${int_exp or 0:,.1f}M, Avg Debt=${avg_debt:,.1f}M). "
                        f"Seeded Rf + 150 bps = {default_kd * 100:.2f}%."
                    ),
                    policy_applied="Fallback Kd = Rf + 1.50%",
                )
            )
        return round(default_kd, 4)

    implied = abs(int_exp) / avg_debt
    if implied < floor_kd or implied > cap_kd:
        clamped = min(max(implied, floor_kd), cap_kd)
        if audit_out is not None:
            audit_out.append(
                AuditEntry(
                    severity=Severity.WARNING,
                    category="COST_OF_DEBT_FALLBACK",
                    line_item="Pre-Tax Cost of Debt (Kd)",
                    period=ltm_key,
                    message=(
                        f"Implied Kd ({implied * 100:.2f}% = ${abs(int_exp):,.1f}M / ${avg_debt:,.1f}M) "
                        f"outside [{floor_kd * 100:.2f}%, {cap_kd * 100:.2f}%]; clamped to {clamped * 100:.2f}%."
                    ),
                    policy_applied="Bounded Kd within [Rf + 50bps, Rf + 1000bps]",
                )
            )
        return round(clamped, 4)

    return round(implied, 4)


def compute_wacc(inputs: WACCInputs) -> WACCOutput:
    """Compute CAPM Cost of Equity, after-tax Cost of Debt, market-value weights, and WACC."""
    cost_of_equity = inputs.risk_free_rate + inputs.beta * inputs.equity_risk_premium
    after_tax_kd = inputs.pretax_cost_of_debt * (1.0 - inputs.tax_rate)

    eq_val = max(0.0, inputs.equity_value_m)
    debt_val = max(0.0, inputs.debt_value_m)
    pref_val = max(0.0, inputs.preferred_value_m)
    total_cap = eq_val + debt_val + pref_val
    if total_cap <= 0:
        raise ValueError("Total capital (Equity + Debt + Preferred) must be positive to compute WACC.")

    we = eq_val / total_cap
    wd = debt_val / total_cap
    wp = pref_val / total_cap

    pref_cost = inputs.preferred_cost if inputs.preferred_cost > 0 else after_tax_kd
    wacc = we * cost_of_equity + wd * after_tax_kd + wp * pref_cost

    return WACCOutput(
        risk_free_rate=inputs.risk_free_rate,
        equity_risk_premium=inputs.equity_risk_premium,
        beta=inputs.beta,
        cost_of_equity=cost_of_equity,
        pretax_cost_of_debt=inputs.pretax_cost_of_debt,
        tax_rate=inputs.tax_rate,
        after_tax_cost_of_debt=after_tax_kd,
        equity_value_m=eq_val,
        debt_value_m=debt_val,
        preferred_value_m=pref_val,
        total_capital_m=total_cap,
        equity_weight=we,
        debt_weight=wd,
        preferred_weight=wp,
        wacc=wacc,
    )

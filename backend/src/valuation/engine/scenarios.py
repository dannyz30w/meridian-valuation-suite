"""Pure capital efficiency metrics and Bear / Base / Bull DCF scenario engine (stdlib only)."""

from __future__ import annotations

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.valuation import (
    CapitalEfficiencyMetrics,
    DCFAssumptions,
    DCFOutput,
    EVBridge,
    ScenarioCaseSummary,
    WACCInputs,
)
from valuation.engine.dcf import run_dcf
from valuation.engine.wacc import compute_wacc


def compute_capital_efficiency(
    financials: CompanyFinancials,
    ev_bridge: EVBridge,
    dcf: DCFOutput,
) -> CapitalEfficiencyMetrics:
    """Compute ROIC vs. WACC spread and cash conversion metrics (pure, zero I/O)."""
    ltm_lbl = financials.ltm_label
    ltm_is = financials.income_statement[ltm_lbl]
    ltm_bs = financials.balance_sheet[ltm_lbl]
    ltm_cf = financials.cash_flow[ltm_lbl]

    ebit_val = ltm_is.ebit.value
    eq_val = ltm_bs.stockholders_equity.value
    ni_val = ltm_is.net_income.value
    lfcf_val = ltm_cf.levered_fcf.value

    ltm_nopat = (ebit_val * (1.0 - dcf.assumptions.tax_rate)) if ebit_val is not None else None
    invested_capital = (ev_bridge.net_debt + eq_val) if eq_val is not None else None

    roic: float | None = None
    if ltm_nopat is not None and invested_capital is not None and invested_capital > 0:
        roic = ltm_nopat / invested_capital

    roic_wacc_spread = (roic - dcf.wacc.wacc) if roic is not None else None

    fcf_to_ni: float | None = None
    if lfcf_val is not None and ni_val is not None and ni_val > 0:
        fcf_to_ni = lfcf_val / ni_val

    y1 = dcf.projections[0]
    ufcf_to_ebitda = (y1.ufcf / y1.ebitda) if y1.ebitda > 0 else None

    ic_note: str | None = None
    if invested_capital is not None and invested_capital <= 0:
        ic_note = "NM: Negative net invested capital (cash exceeds total debt + book equity)."
    elif roic is not None and roic > 0.75:
        ic_note = (
            "Elevated ROIC reflects net cash and/or negative operating working capital "
            "reducing net invested capital."
        )

    return CapitalEfficiencyMetrics(
        ltm_nopat=ltm_nopat,
        invested_capital=invested_capital,
        roic=roic,
        wacc=dcf.wacc.wacc,
        roic_wacc_spread=roic_wacc_spread,
        ltm_levered_fcf=lfcf_val,
        ltm_net_income=ni_val,
        fcf_to_net_income=fcf_to_ni,
        y1_ufcf=y1.ufcf,
        y1_ebitda=y1.ebitda,
        ufcf_to_ebitda=ufcf_to_ebitda,
        ic_note=ic_note,
    )


def build_scenarios(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    ev_bridge: EVBridge,
    base_assumptions: DCFAssumptions,
) -> list[ScenarioCaseSummary]:
    """Build Bear / Base / Bull operating DCF cases anchored cleanly to base_assumptions."""
    margins = [abs(m) for m in base_assumptions.ebit_margin]
    avg_margin = (sum(margins) / len(margins)) if margins else 0.15

    rev_step = 0.02
    em_step = round(min(0.015, max(0.0025, 0.15 * avg_margin)), 4)
    beta_step = 0.10
    tg_step = 0.005
    exit_step = round(max(1.5, min(4.0, 0.15 * base_assumptions.exit_ebitda_multiple)), 1)

    ltm_bs = financials.balance_sheet[financials.ltm_label]
    pref_val = ltm_bs.preferred_stock.value or 0.0

    results: list[ScenarioCaseSummary] = []
    for case_id, label, mult in (
        ("bear", "Bear Case", -1),
        ("base", "Base Case", 0),
        ("bull", "Bull Case", 1),
    ):
        rev_d = mult * rev_step
        em_d = mult * em_step
        beta_d = -mult * beta_step
        tg_d = mult * tg_step
        exit_d = mult * exit_step

        if mult == 0:
            case_a = base_assumptions.model_copy(deep=True)
        else:
            rg = [min(0.60, max(-0.35, g + rev_d)) for g in base_assumptions.revenue_growth]
            em = [min(0.75, max(-0.20, m + em_d)) for m in base_assumptions.ebit_margin]
            beta_i = max(0.30, base_assumptions.beta + beta_d)
            wacc_i = compute_wacc(
                WACCInputs(
                    risk_free_rate=base_assumptions.risk_free_rate,
                    equity_risk_premium=base_assumptions.equity_risk_premium,
                    beta=beta_i,
                    pretax_cost_of_debt=base_assumptions.pretax_cost_of_debt,
                    tax_rate=base_assumptions.tax_rate,
                    equity_value_m=ev_bridge.market_cap,
                    debt_value_m=ev_bridge.total_debt_used,
                    preferred_value_m=pref_val,
                    preferred_cost=base_assumptions.pretax_cost_of_debt * (1.0 - base_assumptions.tax_rate),
                )
            ).wacc
            tg_i = min(wacc_i - 0.01, max(0.005, base_assumptions.terminal_growth_rate + tg_d))
            exit_i = max(3.0, base_assumptions.exit_ebitda_multiple + exit_d)
            case_a = base_assumptions.model_copy(
                update={
                    "revenue_growth": rg,
                    "ebit_margin": em,
                    "beta": beta_i,
                    "terminal_growth_rate": tg_i,
                    "exit_ebitda_multiple": exit_i,
                }
            )

        case_dcf = run_dcf(financials, market, ev_bridge, case_a)
        pgm_px = case_dcf.perpetuity_growth_result.implied_share_price
        exit_px = case_dcf.exit_multiple_result.implied_share_price
        blended_px = 0.5 * (pgm_px + exit_px)
        upside = (blended_px / ev_bridge.share_price - 1.0) if ev_bridge.share_price > 0 else 0.0

        results.append(
            ScenarioCaseSummary(
                case=case_id,
                label=label,
                assumptions=case_a,
                rev_growth_delta=rev_d,
                ebit_margin_delta=em_d,
                beta_delta=beta_d,
                terminal_g_delta=tg_d,
                exit_multiple_delta=exit_d,
                wacc=case_dcf.wacc.wacc,
                yr5_revenue=case_dcf.projections[-1].revenue,
                yr5_ebitda=case_dcf.projections[-1].ebitda,
                pgm_share_price=pgm_px,
                exit_share_price=exit_px,
                blended_share_price=blended_px,
                upside_downside_pct=upside,
            )
        )

    return results

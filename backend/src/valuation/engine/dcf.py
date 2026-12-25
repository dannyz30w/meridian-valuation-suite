"""Pure 5-Year Unlevered DCF engine, terminal value cross-checks, and 2D sensitivity grids."""

from __future__ import annotations

import statistics

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import AuditEntry, Severity
from valuation.domain.valuation import (
    DCFAssumptions,
    DCFOutput,
    DCFYearProjection,
    EVBridge,
    SensitivityGrid,
    TerminalValuationResult,
    WACCInputs,
)
from valuation.engine.wacc import compute_wacc, estimate_pretax_cost_of_debt


def _clamp(val: float, low: float, high: float) -> float:
    return min(max(val, low), high)


def calibrate_default_assumptions(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    ev_bridge: EVBridge,
    peer_median_ev_ebitda: float | None = None,
    include_operating_leases: bool = False,
    mid_year_convention: bool = True,
    audit_out: list[AuditEntry] | None = None,
) -> DCFAssumptions:
    """Calibrate transparent, rule-based DCF defaults from audited historical financials."""
    fy_labels = financials.fy_labels
    ltm_key = financials.ltm_label

    # 1. Revenue Growth: 3-year historical CAGR clamped [2%, 25%], fading linearly toward 3.0%
    revs_fy = [
        (lbl, financials.income_statement[lbl].revenue.value)
        for lbl in fy_labels
        if financials.income_statement[lbl].revenue.value is not None
        and financials.income_statement[lbl].revenue.value > 0
    ]
    if len(revs_fy) >= 4:
        r_end = revs_fy[-1][1]
        r_start = revs_fy[-4][1]
        assert r_end is not None and r_start is not None
        cagr_3y = (r_end / r_start) ** (1.0 / 3.0) - 1.0
    elif len(revs_fy) >= 2:
        r_end = revs_fy[-1][1]
        r_start = revs_fy[0][1]
        n_yrs = len(revs_fy) - 1
        assert r_end is not None and r_start is not None
        cagr_3y = (r_end / r_start) ** (1.0 / n_yrs) - 1.0
    else:
        cagr_3y = 0.05

    y1_growth = _clamp(cagr_3y, 0.02, 0.25)
    y5_fade_target = min(y1_growth, 0.035) if y1_growth > 0.035 else y1_growth
    step = (y5_fade_target - y1_growth) / 4.0
    revenue_growth = [round(y1_growth + i * step, 4) for i in range(5)]

    # 2. EBIT Margin: LTM gently converging to 3Y average
    recent_fy = fy_labels[-3:] if len(fy_labels) >= 3 else fy_labels
    hist_margins: list[float] = []
    for lbl in recent_fy:
        r = financials.income_statement[lbl].revenue.value
        e = financials.income_statement[lbl].ebit.value
        if r and r > 0 and e is not None:
            hist_margins.append(e / r)
    ltm_rev = financials.income_statement[ltm_key].revenue.value or 0.0
    ltm_ebit = financials.income_statement[ltm_key].ebit.value or 0.0
    ltm_margin = ltm_ebit / ltm_rev if ltm_rev > 0 else (statistics.mean(hist_margins) if hist_margins else 0.15)
    avg_margin = statistics.mean(hist_margins) if hist_margins else ltm_margin
    m_step = (avg_margin - ltm_margin) / 4.0
    ebit_margin = [round(ltm_margin + i * m_step, 4) for i in range(5)]

    # 3. Effective Tax Rate: 3Y median Tax / EBT clamped [10%, 30%], statutory 21% fallback
    tax_rates: list[float] = []
    for lbl in recent_fy:
        ebt = financials.income_statement[lbl].pretax_income.value
        tax = financials.income_statement[lbl].tax_expense.value
        if ebt is not None and ebt > 0 and tax is not None:
            tax_rates.append(tax / ebt)
    if tax_rates:
        eff_tax = round(_clamp(statistics.median(tax_rates), 0.10, 0.30), 4)
    else:
        eff_tax = 0.21
        if audit_out is not None:
            audit_out.append(
                AuditEntry(
                    severity=Severity.INFO,
                    category="TAX_RATE_FALLBACK",
                    line_item="Effective Tax Rate",
                    message="Positive EBT history unavailable; defaulted to 21.0% US federal statutory rate.",
                )
            )

    # 4. D&A % and CapEx % (3Y average); anchor NWC % directly to LTM to prevent artificial Year 1 NWC jump
    da_pcts: list[float] = []
    capex_pcts: list[float] = []
    for lbl in recent_fy:
        r = financials.income_statement[lbl].revenue.value
        if not r or r <= 0:
            continue
        da = financials.cash_flow[lbl].da.value
        cx = financials.cash_flow[lbl].capex.value
        if da is not None:
            da_pcts.append(da / r)
        if cx is not None:
            capex_pcts.append(abs(cx) / r)

    da_pct = round(statistics.mean(da_pcts), 4) if da_pcts else 0.03
    capex_pct = round(statistics.mean(capex_pcts), 4) if capex_pcts else 0.03

    ltm_nwc = financials.balance_sheet[ltm_key].operating_nwc.value
    if ltm_rev > 0 and ltm_nwc is not None:
        nwc_pct = round(ltm_nwc / ltm_rev, 6)
    else:
        fy_fallback = fy_labels[-1] if fy_labels else None
        fy_rev = financials.income_statement[fy_fallback].revenue.value if fy_fallback else None
        fy_nwc = financials.balance_sheet[fy_fallback].operating_nwc.value if fy_fallback else None
        nwc_pct = round(fy_nwc / fy_rev, 6) if (fy_rev and fy_rev > 0 and fy_nwc is not None) else 0.0

    # 5. Cost of Debt & WACC preview to enforce terminal growth < WACC - 1%
    pretax_kd = estimate_pretax_cost_of_debt(
        financials,
        market.risk_free_rate,
        include_operating_leases=include_operating_leases,
        audit_out=audit_out,
    )
    erp = 0.0475
    wacc_preview = compute_wacc(
        WACCInputs(
            risk_free_rate=market.risk_free_rate,
            equity_risk_premium=erp,
            beta=market.beta_used,
            pretax_cost_of_debt=pretax_kd,
            tax_rate=eff_tax,
            equity_value_m=ev_bridge.market_cap,
            debt_value_m=ev_bridge.total_debt_used,
            preferred_value_m=ev_bridge.preferred_stock,
        )
    )
    terminal_g = 0.025
    if terminal_g >= wacc_preview.wacc - 0.01:
        terminal_g = round(max(0.01, wacc_preview.wacc - 0.015), 4)

    # 6. Exit EV/EBITDA Multiple: seeded from Comps Peer Median (else Target LTM EV/EBITDA)
    if peer_median_ev_ebitda is not None and peer_median_ev_ebitda > 0:
        exit_mult = round(_clamp(peer_median_ev_ebitda, 5.0, 40.0), 1)
    elif ev_bridge.ltm_ev_ebitda is not None and ev_bridge.ltm_ev_ebitda > 0:
        exit_mult = round(_clamp(ev_bridge.ltm_ev_ebitda, 5.0, 40.0), 1)
    else:
        exit_mult = 15.0

    return DCFAssumptions(
        revenue_growth=revenue_growth,
        ebit_margin=ebit_margin,
        tax_rate=eff_tax,
        da_pct_rev=da_pct,
        capex_pct_rev=capex_pct,
        nwc_pct_rev=nwc_pct,
        mid_year_convention=mid_year_convention,
        include_operating_leases=include_operating_leases,
        risk_free_rate=market.risk_free_rate,
        equity_risk_premium=erp,
        beta=market.beta_used,
        pretax_cost_of_debt=pretax_kd,
        terminal_growth_rate=terminal_g,
        exit_ebitda_multiple=exit_mult,
    )


def _implied_price_from_ufcfs(
    ufcfs: list[float],
    periods: list[float],
    ebitda_5: float,
    wacc: float,
    net_debt_plus_pref_mi: float,
    diluted_shares_m: float,
    terminal_growth: float | None = None,
    exit_multiple: float | None = None,
    mid_year_convention: bool = True,
) -> float | None:
    if wacc <= 0 or diluted_shares_m <= 0:
        return None
    pv_ufcfs = sum(u / ((1.0 + wacc) ** t) for u, t in zip(ufcfs, periods))
    if terminal_growth is not None:
        if wacc <= terminal_growth + 1e-6:
            return None
        tv = (ufcfs[-1] * (1.0 + terminal_growth)) / (wacc - terminal_growth)
        tv_period = 4.5 if mid_year_convention else 5.0
    elif exit_multiple is not None:
        tv = ebitda_5 * exit_multiple
        tv_period = 5.0
    else:
        raise ValueError("Provide either terminal_growth or exit_multiple.")
    pv_tv = tv / ((1.0 + wacc) ** tv_period)
    implied_ev = pv_ufcfs + pv_tv
    implied_eq = implied_ev - net_debt_plus_pref_mi
    return implied_eq / diluted_shares_m


def run_dcf(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    ev_bridge: EVBridge,
    assumptions: DCFAssumptions,
    default_assumptions: DCFAssumptions | None = None,
) -> DCFOutput:
    """Execute the pure 5-Year Unlevered DCF, terminal value bridges, and 5x5 sensitivity grids."""
    ltm_key = financials.ltm_label
    base_rev = financials.income_statement[ltm_key].revenue.value
    if base_rev is None or base_rev <= 0:
        raise ValueError(f"Cannot run DCF: LTM revenue missing or non-positive for {financials.ticker}.")
    base_ebit = financials.income_statement[ltm_key].ebit.value or 0.0
    base_ebitda = financials.income_statement[ltm_key].ebitda_memo.value or base_ebit
    base_nwc = financials.balance_sheet[ltm_key].operating_nwc.value or 0.0

    wacc_out = compute_wacc(
        WACCInputs(
            risk_free_rate=assumptions.risk_free_rate,
            equity_risk_premium=assumptions.equity_risk_premium,
            beta=assumptions.beta,
            pretax_cost_of_debt=assumptions.pretax_cost_of_debt,
            tax_rate=assumptions.tax_rate,
            equity_value_m=ev_bridge.market_cap,
            debt_value_m=ev_bridge.total_debt_used,
            preferred_value_m=ev_bridge.preferred_stock,
        )
    )
    wacc = wacc_out.wacc
    g = assumptions.terminal_growth_rate
    if wacc <= g:
        raise ValueError(
            f"WACC ({wacc * 100:.2f}%) must exceed Terminal Growth Rate ({g * 100:.2f}%) for Perpetuity Growth TV."
        )

    projections: list[DCFYearProjection] = []
    prev_rev = base_rev
    prev_nwc = base_nwc
    for idx in range(5):
        yr = idx + 1
        rg = assumptions.revenue_growth[idx]
        em = assumptions.ebit_margin[idx]
        rev = prev_rev * (1.0 + rg)
        ebit = rev * em
        taxes = max(0.0, ebit * assumptions.tax_rate)
        nopat = ebit - taxes
        da = rev * assumptions.da_pct_rev
        capex = rev * assumptions.capex_pct_rev
        nwc = rev * assumptions.nwc_pct_rev
        d_nwc = nwc - prev_nwc
        ufcf = nopat + da - capex - d_nwc
        ebitda = ebit + da
        period = (yr - 0.5) if assumptions.mid_year_convention else float(yr)
        df = 1.0 / ((1.0 + wacc) ** period)
        pv_ufcf = ufcf * df

        projections.append(
            DCFYearProjection(
                year_index=yr,
                label=f"Year {yr}",
                revenue_growth=rg,
                revenue=rev,
                ebit_margin=em,
                ebit=ebit,
                taxes=taxes,
                nopat=nopat,
                da=da,
                capex=capex,
                nwc=nwc,
                change_in_nwc=d_nwc,
                ufcf=ufcf,
                ebitda=ebitda,
                discount_period=period,
                discount_factor=df,
                pv_ufcf=pv_ufcf,
            )
        )
        prev_rev = rev
        prev_nwc = nwc

    sum_pv_ufcf = sum(p.pv_ufcf for p in projections)
    y5 = projections[-1]
    shares = ev_bridge.diluted_shares_m
    price_now = market.price

    # 1. Perpetuity Growth Method (PGM) — mid-year discounting at 4.5 (vs 5.0 EOY)
    tv_pgm = (y5.ufcf * (1.0 + g)) / (wacc - g)
    tv_pgm_period = 4.5 if assumptions.mid_year_convention else 5.0
    pv_tv_pgm = tv_pgm / ((1.0 + wacc) ** tv_pgm_period)
    ev_pgm = sum_pv_ufcf + pv_tv_pgm
    eq_pgm = (
        ev_pgm
        - ev_bridge.total_debt_used
        - ev_bridge.preferred_stock
        - ev_bridge.minority_interest
        + ev_bridge.cash_and_st_investments
    )
    sp_pgm = eq_pgm / shares
    upside_pgm = (sp_pgm / price_now) - 1.0 if price_now > 0 else 0.0
    implied_mult_from_pgm = tv_pgm / y5.ebitda if y5.ebitda > 0 else None

    pgm_result = TerminalValuationResult(
        method="perpetuity_growth",
        label="Perpetuity Growth Method",
        terminal_value=tv_pgm,
        pv_terminal_value=pv_tv_pgm,
        pv_explicit_ufcf=sum_pv_ufcf,
        implied_enterprise_value=ev_pgm,
        tv_pct_of_ev=pv_tv_pgm / ev_pgm if ev_pgm > 0 else 0.0,
        less_total_debt=ev_bridge.total_debt_used,
        less_preferred=ev_bridge.preferred_stock,
        less_minority_interest=ev_bridge.minority_interest,
        plus_cash_and_st_inv=ev_bridge.cash_and_st_investments,
        implied_equity_value=eq_pgm,
        diluted_shares_m=shares,
        implied_share_price=sp_pgm,
        upside_downside_pct=upside_pgm,
        implied_exit_ebitda_multiple=implied_mult_from_pgm,
        implied_perpetuity_growth=None,
    )

    # 2. Exit EV/EBITDA Multiple Method
    exit_mult = assumptions.exit_ebitda_multiple
    tv_exit = y5.ebitda * exit_mult
    pv_tv_exit = tv_exit / ((1.0 + wacc) ** 5.0)
    ev_exit = sum_pv_ufcf + pv_tv_exit
    eq_exit = (
        ev_exit
        - ev_bridge.total_debt_used
        - ev_bridge.preferred_stock
        - ev_bridge.minority_interest
        + ev_bridge.cash_and_st_investments
    )
    sp_exit = eq_exit / shares
    upside_exit = (sp_exit / price_now) - 1.0 if price_now > 0 else 0.0
    denom_g = tv_exit + y5.ufcf
    implied_g_from_exit = (tv_exit * wacc - y5.ufcf) / denom_g if abs(denom_g) > 1e-6 else None

    exit_result = TerminalValuationResult(
        method="exit_multiple",
        label="Exit EV/EBITDA Multiple",
        terminal_value=tv_exit,
        pv_terminal_value=pv_tv_exit,
        pv_explicit_ufcf=sum_pv_ufcf,
        implied_enterprise_value=ev_exit,
        tv_pct_of_ev=pv_tv_exit / ev_exit if ev_exit > 0 else 0.0,
        less_total_debt=ev_bridge.total_debt_used,
        less_preferred=ev_bridge.preferred_stock,
        less_minority_interest=ev_bridge.minority_interest,
        plus_cash_and_st_inv=ev_bridge.cash_and_st_investments,
        implied_equity_value=eq_exit,
        diluted_shares_m=shares,
        implied_share_price=sp_exit,
        upside_downside_pct=upside_exit,
        implied_exit_ebitda_multiple=None,
        implied_perpetuity_growth=implied_g_from_exit,
    )

    # 3. 5x5 Sensitivity Matrices
    ufcfs = [p.ufcf for p in projections]
    periods = [p.discount_period for p in projections]
    bridge_deduction = ev_bridge.net_debt  # Debt + Pref + MI - CashST

    wacc_axis = [wacc + d for d in (-0.010, -0.005, 0.0, 0.005, 0.010)]
    g_axis = [g + d for d in (-0.005, -0.0025, 0.0, 0.0025, 0.005)]
    m_axis = [exit_mult + d for d in (-2.0, -1.0, 0.0, 1.0, 2.0)]

    grid_g = [
        [
            _implied_price_from_ufcfs(
                ufcfs, periods, y5.ebitda, rw, bridge_deduction, shares,
                terminal_growth=cg, mid_year_convention=assumptions.mid_year_convention,
            )
            for cg in g_axis
        ]
        for rw in wacc_axis
    ]
    grid_m = [
        [
            _implied_price_from_ufcfs(
                ufcfs, periods, y5.ebitda, rw, bridge_deduction, shares,
                exit_multiple=cm, mid_year_convention=assumptions.mid_year_convention,
            )
            for cm in m_axis
        ]
        for rw in wacc_axis
    ]

    return DCFOutput(
        assumptions=assumptions,
        default_assumptions=default_assumptions or assumptions,
        base_ltm_revenue=base_rev,
        base_ltm_ebit=base_ebit,
        base_ltm_ebitda=base_ebitda,
        base_ltm_nwc=base_nwc,
        wacc=wacc_out,
        projections=projections,
        sum_pv_ufcf=sum_pv_ufcf,
        perpetuity_growth_result=pgm_result,
        exit_multiple_result=exit_result,
        sensitivity_wacc_vs_g=SensitivityGrid(
            title="Implied Share Price — WACC vs. Terminal Growth Rate",
            row_label="WACC",
            col_label="Terminal Growth (g)",
            row_values=wacc_axis,
            col_values=g_axis,
            values=grid_g,
        ),
        sensitivity_wacc_vs_multiple=SensitivityGrid(
            title="Implied Share Price — WACC vs. Exit EV/EBITDA Multiple",
            row_label="WACC",
            col_label="Exit EV/EBITDA Multiple",
            row_values=wacc_axis,
            col_values=m_axis,
            values=grid_m,
        ),
    )

"""Pure 5-Year Leveraged Buyout (LBO) engine — Sources & Uses, non-circular cash sweep, IRR/MoM, Ability-to-Pay."""

from __future__ import annotations

from valuation.domain.valuation import (
    DCFOutput,
    EVBridge,
    LBOAbilityToPay,
    LBOAssumptions,
    LBOOutput,
    LBOSourcesAndUses,
    LBOValueCreationBridge,
    LBOYearSchedule,
    SensitivityGrid,
)


def calibrate_default_lbo_assumptions(ev_bridge: EVBridge, dcf: DCFOutput) -> LBOAssumptions:
    """Calibrate sensible, institutionally realistic LBO defaults with smart leverage cap."""
    ltm_ebitda = dcf.base_ltm_ebitda
    rf = dcf.wacc.risk_free_rate
    offer_premium = 0.20

    purchase_eq = ev_bridge.share_price * (1.0 + offer_premium) * ev_bridge.diluted_shares_m
    purchase_ev = purchase_eq + ev_bridge.net_debt

    if ltm_ebitda > 0 and purchase_ev > 0:
        entry_mult = purchase_ev / ltm_ebitda
        default_sen, default_sub = 3.5, 1.5
        total_lev = default_sen + default_sub
        # Cap total leverage so Sponsor Equity check stays >= 35% of Purchase EV
        max_debt_allowed = 0.65 * purchase_ev
        if total_lev * ltm_ebitda > max_debt_allowed:
            scale = max_debt_allowed / (total_lev * ltm_ebitda)
            default_sen = round(default_sen * scale, 2)
            default_sub = round(default_sub * scale, 2)
        exit_mult = round(min(max(entry_mult, 4.0), 45.0), 1)
    else:
        default_sen, default_sub = 0.0, 0.0
        exit_mult = round(dcf.assumptions.exit_ebitda_multiple, 1)

    return LBOAssumptions(
        offer_premium_pct=offer_premium,
        senior_debt_ebitda=default_sen,
        sub_debt_ebitda=default_sub,
        senior_interest_rate=round(rf + 0.0275, 4),
        sub_interest_rate=round(rf + 0.0475, 4),
        revolver_interest_rate=round(rf + 0.0225, 4),
        mandatory_amort_pct=0.05,
        cash_sweep_enabled=True,
        tx_fee_pct=0.015,
        fin_fee_pct=0.020,
        min_cash_pct_rev=0.0,
        exit_ebitda_multiple=exit_mult,
        tax_rate=dcf.assumptions.tax_rate,
    )


def _solve_max_offer_price(
    target_irr: float,
    exit_equity: float,
    entry_net_debt: float,
    fin_fees: float,
    tx_fee_pct: float,
    target_net_debt: float,
    diluted_shares_m: float,
) -> float | None:
    """Closed-form maximum offer share price delivering exact target 5Y IRR."""
    if exit_equity <= 0 or diluted_shares_m <= 0:
        return None
    req_sponsor_eq = exit_equity / ((1.0 + target_irr) ** 5.0)
    max_purchase_ev = (req_sponsor_eq + entry_net_debt - fin_fees) / (1.0 + tx_fee_pct)
    max_purchase_eq = max_purchase_ev - target_net_debt
    price = max_purchase_eq / diluted_shares_m
    return price if price > 0 else None


def _compute_sponsor_equity(
    offer_premium_pct: float,
    share_price: float,
    diluted_shares_m: float,
    target_net_debt: float,
    tx_fee_pct: float,
    fin_fees: float,
    entry_net_debt: float,
) -> float:
    offer_px = share_price * (1.0 + offer_premium_pct)
    purchase_ev = offer_px * diluted_shares_m + target_net_debt
    tx_fees = tx_fee_pct * max(0.0, purchase_ev)
    return purchase_ev + tx_fees + fin_fees - entry_net_debt


def run_lbo(
    ev_bridge: EVBridge,
    dcf: DCFOutput,
    assumptions: LBOAssumptions,
    default_assumptions: LBOAssumptions | None = None,
) -> LBOOutput:
    """Execute the pure 5-Year LBO model with BOP non-circular interest and exact bridge check."""
    ltm_ebitda = dcf.base_ltm_ebitda
    ltm_rev = dcf.base_ltm_revenue
    shares = ev_bridge.diluted_shares_m
    price_now = ev_bridge.share_price

    # 1. Sources & Uses (exact $0.0M balance)
    offer_price = price_now * (1.0 + assumptions.offer_premium_pct)
    purchase_eq = offer_price * shares
    refi_debt_pref_mi = ev_bridge.total_debt_used + ev_bridge.preferred_stock + ev_bridge.minority_interest
    purchase_ev = purchase_eq + refi_debt_pref_mi - ev_bridge.cash_and_st_investments
    implied_entry_mult = (purchase_ev / ltm_ebitda) if ltm_ebitda > 0 else None

    min_cash = assumptions.min_cash_pct_rev * ltm_rev
    senior_raised = max(0.0, assumptions.senior_debt_ebitda * max(0.0, ltm_ebitda))
    sub_raised = max(0.0, assumptions.sub_debt_ebitda * max(0.0, ltm_ebitda))
    total_new_debt = senior_raised + sub_raised
    tx_fees = assumptions.tx_fee_pct * max(0.0, purchase_ev)
    fin_fees = assumptions.fin_fee_pct * total_new_debt
    total_uses = purchase_eq + refi_debt_pref_mi + min_cash + tx_fees + fin_fees

    target_cash_applied = ev_bridge.cash_and_st_investments
    sponsor_equity = total_uses - target_cash_applied - total_new_debt
    total_sources = target_cash_applied + total_new_debt + sponsor_equity

    total_cap = total_new_debt + max(0.0, sponsor_equity)
    sources_uses = LBOSourcesAndUses(
        offer_share_price=offer_price,
        purchase_equity_value=purchase_eq,
        refinance_debt_pref_mi=refi_debt_pref_mi,
        purchase_enterprise_value=purchase_ev,
        implied_entry_ev_ebitda=implied_entry_mult,
        min_cash_required=min_cash,
        transaction_fees=tx_fees,
        financing_fees=fin_fees,
        total_uses=total_uses,
        target_cash_applied=target_cash_applied,
        senior_debt_raised=senior_raised,
        sub_debt_raised=sub_raised,
        total_new_debt=total_new_debt,
        sponsor_equity=sponsor_equity,
        total_sources=total_sources,
        sources_minus_uses=total_sources - total_uses,
        debt_pct_of_cap=(total_new_debt / total_cap) if total_cap > 0 else 0.0,
        equity_pct_of_cap=(max(0.0, sponsor_equity) / total_cap) if total_cap > 0 else 0.0,
    )

    entry_net_debt = total_new_debt - min_cash

    # 2. 5-Year Non-Circular Operating & Cash Sweep Debt Schedule (BOP interest)
    sen = senior_raised
    sub = sub_raised
    rev_bal = 0.0
    cash = min_cash
    schedule: list[LBOYearSchedule] = []

    for p in dcf.projections:
        bop_sen, bop_sub, bop_rev = sen, sub, rev_bal
        interest = (
            bop_sen * assumptions.senior_interest_rate
            + bop_sub * assumptions.sub_interest_rate
            + bop_rev * assumptions.revolver_interest_rate
        )
        ebt = p.ebit - interest
        cash_taxes = max(0.0, ebt * assumptions.tax_rate)
        ni = ebt - cash_taxes
        cfads = ni + p.da - p.capex - p.change_in_nwc

        mand_amort = min(bop_sen, senior_raised * assumptions.mandatory_amort_pct)
        cf_after_mand = cfads - mand_amort

        if cf_after_mand < 0.0:
            rev_draw_paydown = -cf_after_mand
            opt_prepay = 0.0
            cash_add = 0.0
        else:
            rev_paydown = min(bop_rev, cf_after_mand)
            rem = cf_after_mand - rev_paydown
            opt_prepay = min(bop_sen - mand_amort, rem) if assumptions.cash_sweep_enabled else 0.0
            cash_add = rem - opt_prepay
            rev_draw_paydown = -rev_paydown

        eop_sen = bop_sen - mand_amort - opt_prepay
        eop_sub = bop_sub
        eop_rev = bop_rev + rev_draw_paydown
        eop_total_debt = eop_sen + eop_sub + eop_rev
        eop_cash = cash + cash_add
        eop_net_debt = eop_total_debt - eop_cash

        schedule.append(
            LBOYearSchedule(
                year_index=p.year_index,
                label=p.label,
                revenue=p.revenue,
                ebit=p.ebit,
                da=p.da,
                ebitda=p.ebitda,
                capex=p.capex,
                change_in_nwc=p.change_in_nwc,
                bop_senior_debt=bop_sen,
                bop_sub_debt=bop_sub,
                bop_revolver=bop_rev,
                interest_expense=interest,
                ebt=ebt,
                cash_taxes=cash_taxes,
                net_income=ni,
                cfads=cfads,
                mandatory_amort=mand_amort,
                optional_prepayment=opt_prepay,
                revolver_draw_paydown=rev_draw_paydown,
                eop_senior_debt=eop_sen,
                eop_sub_debt=eop_sub,
                eop_revolver=eop_rev,
                eop_total_debt=eop_total_debt,
                eop_cash=eop_cash,
                eop_net_debt=eop_net_debt,
                total_leverage=(eop_total_debt / p.ebitda) if p.ebitda > 0 else None,
                net_leverage=(eop_net_debt / p.ebitda) if p.ebitda > 0 else None,
                interest_coverage=(p.ebitda / interest) if interest > 0 else None,
            )
        )
        sen, sub, rev_bal, cash = eop_sen, eop_sub, eop_rev, eop_cash

    # 3. Exit Returns & Value Creation Bridge
    y5 = schedule[-1]
    exit_ebitda = y5.ebitda
    exit_ev = exit_ebitda * assumptions.exit_ebitda_multiple
    exit_total_debt = y5.eop_total_debt
    exit_cash = y5.eop_cash
    exit_net_debt = y5.eop_net_debt
    exit_eq = exit_ev - exit_total_debt + exit_cash

    if sponsor_equity > 0 and exit_eq > 0:
        mom: float | None = exit_eq / sponsor_equity
        irr: float | None = (mom ** (1.0 / 5.0)) - 1.0
    else:
        mom = None
        irr = None

    entry_mult_val = implied_entry_mult if implied_entry_mult is not None else 0.0
    ebitda_growth_contrib = (exit_ebitda - ltm_ebitda) * entry_mult_val
    multiple_exp_contrib = (assumptions.exit_ebitda_multiple - entry_mult_val) * exit_ebitda
    delev_contrib = (entry_net_debt - exit_net_debt) - (tx_fees + fin_fees)
    total_gain = exit_eq - sponsor_equity
    bridge_diff = (ebitda_growth_contrib + multiple_exp_contrib + delev_contrib) - total_gain

    value_creation = LBOValueCreationBridge(
        ebitda_growth_contribution=ebitda_growth_contrib,
        multiple_expansion_contribution=multiple_exp_contrib,
        deleveraging_contribution=delev_contrib,
        total_equity_gain=total_gain,
        bridge_reconciliation_diff=bridge_diff,
    )

    # 4. Closed-Form Ability-to-Pay (15%, 20%, 25% IRR)
    atp = LBOAbilityToPay(
        irr_15_price=_solve_max_offer_price(
            0.15, exit_eq, entry_net_debt, fin_fees, assumptions.tx_fee_pct, ev_bridge.net_debt, shares
        ),
        irr_20_price=_solve_max_offer_price(
            0.20, exit_eq, entry_net_debt, fin_fees, assumptions.tx_fee_pct, ev_bridge.net_debt, shares
        ),
        irr_25_price=_solve_max_offer_price(
            0.25, exit_eq, entry_net_debt, fin_fees, assumptions.tx_fee_pct, ev_bridge.net_debt, shares
        ),
    )

    # 5. Dual 5x5 Sensitivity Grids (Entry Offer Premium vs. Exit EV/EBITDA Multiple)
    prem_axis = [max(-0.20, assumptions.offer_premium_pct + d) for d in (-0.20, -0.10, 0.0, 0.10, 0.20)]
    mult_axis = [max(3.0, assumptions.exit_ebitda_multiple + d) for d in (-2.0, -1.0, 0.0, 1.0, 2.0)]

    irr_grid: list[list[float | None]] = []
    mom_grid: list[list[float | None]] = []
    for rp in prem_axis:
        sp_eq_r = _compute_sponsor_equity(
            rp, price_now, shares, ev_bridge.net_debt, assumptions.tx_fee_pct, fin_fees, entry_net_debt
        )
        irr_row: list[float | None] = []
        mom_row: list[float | None] = []
        for cm in mult_axis:
            ex_eq_c = exit_ebitda * cm - exit_net_debt
            if sp_eq_r > 0 and ex_eq_c > 0:
                m_val = ex_eq_c / sp_eq_r
                mom_row.append(m_val)
                irr_row.append((m_val ** (1.0 / 5.0)) - 1.0)
            else:
                mom_row.append(None)
                irr_row.append(None)
        irr_grid.append(irr_row)
        mom_grid.append(mom_row)

    feasibility_note: str | None = None
    if sponsor_equity <= 0:
        feasibility_note = "Sponsor equity check is non-positive; lower leverage multiples or increase offer premium."
    elif exit_eq <= 0:
        feasibility_note = "Exit equity value is non-positive under current assumptions; cash flows cannot cover exit debt."
    elif implied_entry_mult is not None and implied_entry_mult > 20.0:
        feasibility_note = (
            f"High entry valuation ({implied_entry_mult:.1f}x LTM EBITDA): mega-cap public multiples typically "
            "produce compressed PE IRRs without meaningful multiple expansion or operational acceleration."
        )

    return LBOOutput(
        assumptions=assumptions,
        default_assumptions=default_assumptions or assumptions,
        sources_and_uses=sources_uses,
        schedule=schedule,
        exit_ebitda=exit_ebitda,
        exit_enterprise_value=exit_ev,
        exit_total_debt=exit_total_debt,
        exit_cash=exit_cash,
        exit_sponsor_equity=exit_eq,
        mom=mom,
        irr=irr,
        value_creation=value_creation,
        ability_to_pay=atp,
        sensitivity_irr=SensitivityGrid(
            title="LBO Sponsor 5Y IRR — Entry Offer Premium vs. Exit EV/EBITDA",
            row_label="Offer Prem.",
            col_label="Exit EV/EBITDA",
            row_values=prem_axis,
            col_values=mult_axis,
            values=irr_grid,
        ),
        sensitivity_mom=SensitivityGrid(
            title="LBO Multiple of Money (MoM) — Entry Offer Premium vs. Exit EV/EBITDA",
            row_label="Offer Prem.",
            col_label="Exit EV/EBITDA",
            row_values=prem_axis,
            col_values=mult_axis,
            values=mom_grid,
        ),
        feasibility_note=feasibility_note,
    )

"""Unit tests for pure architecture, period matching, EV Bridge, WACC, DCF, and Comps math."""

from __future__ import annotations

import ast
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from valuation.domain.financials import (
    BalanceSheetPeriod,
    CashFlowPeriod,
    CompanyFinancials,
    IncomeStatementPeriod,
    PeriodMeta,
)
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import CellValue, SourceType
from valuation.domain.valuation import DCFAssumptions, WACCInputs
from valuation.engine.comps import compute_comps
from valuation.engine.dcf import run_dcf
from valuation.engine.ev_bridge import compute_ev_bridge
from valuation.engine.wacc import compute_wacc
from valuation.standardization.period_matcher import (
    discover_fiscal_years,
    extract_tag_facts,
    pick_annual_flow_fact,
    pick_ytd_pair_for_ltm,
)


def _cv(val: float | None, unit: str = "USD_M") -> CellValue:
    return CellValue(value=val, unit=unit, source_type=SourceType.SEC_XBRL, concept_label="fixture")


def _make_fixture_company(
    ticker: str = "TEST",
    revenue: float = 1000.0,
    ebit: float = 200.0,
    da: float = 50.0,
    capex: float = 60.0,
    net_income: float = 150.0,
    shares: float = 100.0,
    cash: float = 120.0,
    st_debt: float = 20.0,
    lt_debt: float = 180.0,
    lease_c: float = 10.0,
    lease_nc: float = 40.0,
    tca: float = 320.0,
    tcl: float = 170.0,
    pref: float = 0.0,
    mi: float = 0.0,
) -> CompanyFinancials:
    pm = PeriodMeta(label="LTM", period_end=date(2025, 6, 30), is_ltm=True, primary_form="10-K+10-Q")
    is_p = IncomeStatementPeriod(
        revenue=_cv(revenue),
        cogs=_cv(revenue * 0.5),
        gross_profit=_cv(revenue * 0.5),
        rd_expense=_cv(100.0),
        sga_expense=_cv(revenue * 0.5 - 100.0 - ebit),
        other_opex=_cv(0.0),
        ebit=_cv(ebit),
        interest_expense=_cv(10.0),
        pretax_income=_cv(ebit - 10.0),
        tax_expense=_cv((ebit - 10.0) - net_income),
        net_income=_cv(net_income),
        diluted_shares=_cv(shares, unit="SHARES_M"),
        da_memo=_cv(da),
        ebitda_memo=_cv(ebit + da),
        sbc_memo=_cv(25.0),
    )
    op_nwc = (tca - cash) - (tcl - st_debt)
    bs_p = BalanceSheetPeriod(
        cash_and_equivalents=_cv(cash),
        short_term_investments=_cv(0.0),
        total_cash_and_st_investments=_cv(cash),
        accounts_receivable=_cv(100.0),
        inventory=_cv(100.0),
        other_current_assets=_cv(tca - cash - 200.0),
        total_current_assets=_cv(tca),
        ppe_net=_cv(500.0),
        goodwill_and_intangibles=_cv(180.0),
        other_noncurrent_assets=_cv(0.0),
        total_assets=_cv(1000.0),
        accounts_payable=_cv(100.0),
        accrued_liabilities=_cv(50.0),
        short_term_debt=_cv(st_debt),
        operating_lease_current=_cv(lease_c),
        other_current_liabilities=_cv(tcl - 150.0 - st_debt),
        total_current_liabilities=_cv(tcl),
        long_term_debt=_cv(lt_debt),
        operating_lease_noncurrent=_cv(lease_nc),
        other_noncurrent_liabilities=_cv(150.0),
        total_liabilities=_cv(tcl + lt_debt + 150.0),
        preferred_stock=_cv(pref),
        minority_interest=_cv(mi),
        stockholders_equity=_cv(1000.0 - (tcl + lt_debt + 150.0) - pref - mi),
        total_liabilities_and_equity=_cv(1000.0),
        operating_nwc=_cv(op_nwc),
        total_debt_excl_leases=_cv(st_debt + lt_debt),
        total_debt_incl_leases=_cv(st_debt + lt_debt + lease_c + lease_nc),
        balance_check_diff=_cv(0.0),
    )
    cf_p = CashFlowPeriod(
        net_income=_cv(net_income),
        da=_cv(da),
        sbc=_cv(25.0),
        change_in_working_capital=_cv(0.0),
        other_operating_cf=_cv(0.0),
        cfo=_cv(net_income + da + 25.0),
        capex=_cv(capex),
        levered_fcf=_cv(net_income + da + 25.0 - capex),
        acquisitions_and_other_investing=_cv(0.0),
        cfi=_cv(-capex),
        debt_issuance_repayment=_cv(0.0),
        share_repurchases=_cv(0.0),
        dividends_paid=_cv(0.0),
        cff=_cv(0.0),
    )
    return CompanyFinancials(
        ticker=ticker,
        cik="0000000001",
        company_name=f"{ticker} Corp",
        periods=[pm],
        income_statement={"LTM": is_p},
        balance_sheet={"LTM": bs_p},
        cash_flow={"LTM": cf_p},
        latest_diluted_shares=_cv(shares, unit="SHARES_M"),
    )


def _make_market(ticker: str = "TEST", price: float = 20.0) -> MarketSnapshot:
    return MarketSnapshot(
        ticker=ticker,
        price=price,
        price_timestamp=datetime.now(timezone.utc),
        market_shares_m=100.0,
        beta_used=1.2,
        beta_source="fixture",
        risk_free_rate=0.04,
        risk_free_source="fixture",
    )


def test_domain_and_engine_purity_no_io_imports():
    """Verify domain/ and engine/ contain zero IO, web, DB, or Excel library imports."""
    forbidden = {"fastapi", "httpx", "requests", "yfinance", "sqlite3", "openpyxl", "uvicorn"}
    pkg_root = Path(__file__).resolve().parents[2] / "src" / "valuation"
    for sub in ("domain", "engine"):
        for pyfile in (pkg_root / sub).rglob("*.py"):
            tree = ast.parse(pyfile.read_text(encoding="utf-8"), filename=str(pyfile))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        assert top not in forbidden, f"{pyfile} imports forbidden module {top}"
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    assert top not in forbidden, f"{pyfile} imports forbidden module {top}"


def test_ev_bridge_and_operating_lease_toggle():
    fin = _make_fixture_company(
        shares=100.0, cash=120.0, st_debt=20.0, lt_debt=180.0, lease_c=10.0, lease_nc=40.0, pref=5.0, mi=15.0
    )
    mkt = _make_market(price=20.0)

    ev_excl = compute_ev_bridge(fin, mkt, include_operating_leases=False)
    assert ev_excl.market_cap == pytest.approx(2000.0)
    assert ev_excl.total_debt_used == pytest.approx(200.0)
    # EV = 2000 + 200 + 5 + 15 - 120 = 2100
    assert ev_excl.enterprise_value == pytest.approx(2100.0)
    assert ev_excl.ltm_ev_revenue == pytest.approx(2.1)
    assert ev_excl.ltm_ev_ebitda == pytest.approx(2100.0 / 250.0)

    ev_incl = compute_ev_bridge(fin, mkt, include_operating_leases=True)
    assert ev_incl.total_debt_used == pytest.approx(250.0)
    assert ev_incl.enterprise_value == pytest.approx(2150.0)


def test_wacc_hand_calculated():
    w = compute_wacc(
        WACCInputs(
            risk_free_rate=0.04,
            equity_risk_premium=0.05,
            beta=1.2,
            pretax_cost_of_debt=0.06,
            tax_rate=0.25,
            equity_value_m=800.0,
            debt_value_m=200.0,
        )
    )
    # Ke = 0.04 + 1.2 * 0.05 = 0.10
    # Kd_after = 0.06 * 0.75 = 0.045
    # WACC = 0.8 * 0.10 + 0.2 * 0.045 = 0.089
    assert w.cost_of_equity == pytest.approx(0.10)
    assert w.after_tax_cost_of_debt == pytest.approx(0.045)
    assert w.wacc == pytest.approx(0.089)


def test_dcf_hand_calculated_midyear_and_eoy():
    """Verify exact 5Y UFCF, PGM, Exit Multiple, cross-checks, and sensitivity center parity."""
    # Negative NWC test (like AAPL/COST): TCA=220, Cash=120 -> Non-cash CA=100; TCL=220, STDebt=20 -> Non-debt CL=200 -> NWC=-100
    fin = _make_fixture_company(
        revenue=1000.0, ebit=200.0, da=50.0, capex=60.0, shares=100.0,
        cash=120.0, st_debt=20.0, lt_debt=180.0, tca=220.0, tcl=220.0,
    )
    mkt = _make_market(price=18.0)  # Mkt Cap = 1800, Debt = 200 -> Total Cap = 2000 (90% E / 10% D)
    ev = compute_ev_bridge(fin, mkt, include_operating_leases=False)

    assumptions = DCFAssumptions(
        revenue_growth=[0.10, 0.10, 0.10, 0.10, 0.10],
        ebit_margin=[0.20, 0.20, 0.20, 0.20, 0.20],
        tax_rate=0.20,
        da_pct_rev=0.05,
        capex_pct_rev=0.05,
        nwc_pct_rev=-0.10,  # Negative NWC = cash inflow as revenue grows!
        mid_year_convention=True,
        include_operating_leases=False,
        risk_free_rate=0.04,
        equity_risk_premium=0.05,
        beta=1.2,  # Ke = 10%
        pretax_cost_of_debt=0.05,  # Kd_after = 4%
        terminal_growth_rate=0.03,
        exit_ebitda_multiple=12.0,
    )
    # WACC = 0.9 * 0.10 + 0.1 * 0.04 = 0.094
    out = run_dcf(fin, mkt, ev, assumptions)
    assert out.wacc.wacc == pytest.approx(0.094)

    # Hand-check Year 1:
    # Rev1 = 1100, EBIT1 = 220, Tax1 = 44, NOPAT1 = 176
    # DA1 = 55, CapEx1 = 55, NWC1 = -110, dNWC1 = -110 - (-100) = -10
    # UFCF1 = 176 + 55 - 55 - (-10) = 186
    y1 = out.projections[0]
    assert y1.revenue == pytest.approx(1100.0)
    assert y1.nopat == pytest.approx(176.0)
    assert y1.change_in_nwc == pytest.approx(-10.0)
    assert y1.ufcf == pytest.approx(186.0)
    assert y1.discount_period == pytest.approx(0.5)
    assert y1.pv_ufcf == pytest.approx(186.0 / (1.094 ** 0.5))

    # Sensitivity matrix center cell MUST exactly equal base-case implied share price
    assert out.sensitivity_wacc_vs_g.values[2][2] == pytest.approx(
        out.perpetuity_growth_result.implied_share_price, abs=1e-6
    )
    assert out.sensitivity_wacc_vs_multiple.values[2][2] == pytest.approx(
        out.exit_multiple_result.implied_share_price, abs=1e-6
    )

    # End-of-year convention gives strictly lower PV than Mid-Year for positive UFCFs
    eoy = run_dcf(fin, mkt, ev, assumptions.model_copy(update={"mid_year_convention": False}))
    assert eoy.sum_pv_ufcf < out.sum_pv_ufcf


def test_comps_excludes_target_and_handles_negative_earnings():
    tgt = _make_fixture_company("TGT", revenue=1000, ebit=100, da=50, net_income=-10, cash=0, st_debt=0, lt_debt=0)
    p1 = _make_fixture_company("P1", revenue=1000, ebit=200, da=50, net_income=100, cash=0, st_debt=0, lt_debt=0)
    p2 = _make_fixture_company("P2", revenue=1000, ebit=300, da=50, net_income=200, cash=0, st_debt=0, lt_debt=0)
    # Give target an extreme price so we verify it does NOT pollute peer median
    tgt_mkt = _make_market("TGT", price=500.0)
    p1_mkt = _make_market("P1", price=20.0)  # EV=2000, EV/Rev=2.0x, P/E=20.0x
    p2_mkt = _make_market("P2", price=40.0)  # EV=4000, EV/Rev=4.0x, P/E=20.0x

    ev_t = compute_ev_bridge(tgt, tgt_mkt)
    comps = compute_comps(tgt, tgt_mkt, ev_t, [(p1, p1_mkt), (p2, p2_mkt)])

    # Target negative NI -> P/E is None (NM)
    assert comps.companies[0].pe is None
    # Peer median EV/Rev must be 3.0x (NOT affected by target's 50x!)
    assert comps.summary_stats.ev_revenue.count == 2
    assert comps.summary_stats.ev_revenue.median == pytest.approx(3.0)
    assert comps.summary_stats.pe.median == pytest.approx(20.0)


def test_period_matcher_52_53_week_restatement_and_ytd_ltm():
    """Verify COST-style 52/53-week duration, restatement dedup, and cumulative YTD LTM stitching."""
    raw_company_facts = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            # FY2024 originally filed (52-week = 363 days)
                            {"start": "2023-09-04", "end": "2024-09-01", "val": 100.0, "form": "10-K", "filed": "2024-10-08", "accn": "0001"},
                            # FY2024 restated comparative inside FY2025 10-K (must win!)
                            {"start": "2023-09-04", "end": "2024-09-01", "val": 105.0, "form": "10-K", "filed": "2025-10-07", "accn": "0002"},
                            # FY2025 (53-week = 370 days)
                            {"start": "2024-09-02", "end": "2025-09-07", "val": 120.0, "form": "10-K", "filed": "2025-10-07", "accn": "0002"},
                            # Q2 FY2026 standalone 3M (must NOT be picked for YTD!)
                            {"start": "2025-12-01", "end": "2026-03-01", "val": 32.0, "form": "10-Q", "filed": "2026-03-10", "accn": "0003"},
                            # Q2 FY2026 cumulative 6M YTD (MUST be picked!)
                            {"start": "2025-09-08", "end": "2026-03-01", "val": 66.0, "form": "10-Q", "filed": "2026-03-10", "accn": "0003"},
                            # Q2 FY2025 prior cumulative 6M YTD
                            {"start": "2024-09-02", "end": "2025-03-02", "val": 56.0, "form": "10-Q", "filed": "2025-03-11", "accn": "0004"},
                        ]
                    }
                }
            }
        }
    }
    fys = discover_fiscal_years(raw_company_facts, anchor_tags=("Revenues",), max_years=5)
    assert [x[0] for x in fys] == ["FY2024", "FY2025"]

    facts = extract_tag_facts(raw_company_facts, "Revenues")
    # Restatement dedup: picks 105.0 filed 2025-10-07
    fy24_fact = pick_annual_flow_fact(facts, fys[0][1])
    assert fy24_fact is not None and fy24_fact.val == 105.0

    # Cumulative YTD stitching: 120 + 66 - 56 = 130
    pair = pick_ytd_pair_for_ltm(facts, fys[1][1], date(2026, 3, 1))
    assert pair is not None
    curr_ytd, prior_ytd = pair
    assert curr_ytd.val == 66.0
    assert prior_ytd.val == 56.0
    assert 120.0 + curr_ytd.val - prior_ytd.val == 130.0


def test_excel_formula_evaluator_catches_errors():
    """Verify the independent Excel formula auditor strictly catches #DIV/0!, #NAME?, and #REF! errors."""
    from openpyxl import Workbook
    from valuation.export.excel_verifier import ExcelFormulaEvaluator

    wb = Workbook()
    ws = wb.active
    ws.title = "Test"
    ws["A1"] = 10
    ws["A2"] = 0
    ws["B1"] = "=A1/A2"
    ws["B2"] = "=XLOOKUP(A1,A1:A2,A1:A2)"
    ws["B3"] = "='Missing Sheet'!A1"
    ws["B4"] = "=IF(A2=0, 42, A1/A2)"  # short-circuit must avoid #DIV/0!
    ws["B5"] = "=B6+1"
    ws["B6"] = "=B5+1"  # cycle -> #REF!

    ev = ExcelFormulaEvaluator(wb)
    assert ev.eval_cell("Test", "B1") == "#DIV/0!"
    assert ev.eval_cell("Test", "B2") == "#NAME?"
    assert ev.eval_cell("Test", "B3") == "#REF!"
    assert ev.eval_cell("Test", "B4") == 42.0
    assert ev.eval_cell("Test", "B5") == "#REF!"


def test_lbo_hand_calculated_and_ability_to_pay_roundtrip():
    """Verify LBO Sources==Uses, BOP cash sweep, exact Value Creation Bridge, and Ability-to-Pay round-trip."""
    from valuation.domain.valuation import LBOAssumptions
    from valuation.engine.lbo import run_lbo

    fin = _make_fixture_company(
        revenue=1000.0, ebit=200.0, da=50.0, capex=50.0, shares=100.0,
        cash=100.0, st_debt=0.0, lt_debt=200.0, tca=200.0, tcl=100.0,
    )
    mkt = _make_market(price=20.0)  # Mkt Cap=2000, Net Debt=100, EV=2100, LTM EBITDA=250
    ev = compute_ev_bridge(fin, mkt)
    dcf_a = DCFAssumptions(
        revenue_growth=[0.05, 0.05, 0.05, 0.05, 0.05],
        ebit_margin=[0.20, 0.20, 0.20, 0.20, 0.20],
        tax_rate=0.20,
        da_pct_rev=0.05,
        capex_pct_rev=0.05,
        nwc_pct_rev=0.0,
        mid_year_convention=True,
        include_operating_leases=False,
        risk_free_rate=0.04,
        equity_risk_premium=0.05,
        beta=1.0,
        pretax_cost_of_debt=0.06,
        terminal_growth_rate=0.025,
        exit_ebitda_multiple=10.0,
    )
    dcf = run_dcf(fin, mkt, ev, dcf_a)
    lbo_a = LBOAssumptions(
        offer_premium_pct=0.25,  # Offer px=$25, Purchase Eq=2500, Refi=200, Cash=100 -> Purchase EV=2600
        senior_debt_ebitda=3.0,  # $750M senior
        sub_debt_ebitda=1.0,     # $250M sub
        senior_interest_rate=0.06,
        sub_interest_rate=0.09,
        revolver_interest_rate=0.05,
        mandatory_amort_pct=0.05,
        cash_sweep_enabled=True,
        tx_fee_pct=0.01,
        fin_fee_pct=0.02,
        min_cash_pct_rev=0.0,
        exit_ebitda_multiple=10.0,
        tax_rate=0.20,
    )
    out = run_lbo(ev, dcf, lbo_a)

    # Exact Sources == Uses
    assert out.sources_and_uses.sources_minus_uses == pytest.approx(0.0, abs=1e-6)
    assert out.sources_and_uses.purchase_enterprise_value == pytest.approx(2600.0)
    # Year 1 BOP interest = 750*0.06 + 250*0.09 = 45 + 22.5 = 67.5
    y1 = out.schedule[0]
    assert y1.interest_expense == pytest.approx(67.5)
    assert y1.mandatory_amort == pytest.approx(37.5)
    # Debt strictly pays down over 5 years with cash sweep
    assert out.schedule[-1].eop_total_debt < out.sources_and_uses.total_new_debt
    # Exact Value Creation Bridge reconciliation
    assert out.value_creation.bridge_reconciliation_diff == pytest.approx(0.0, abs=1e-5)
    # Sensitivity center cell matches base IRR & MoM
    assert out.sensitivity_irr.values[2][2] == pytest.approx(out.irr, abs=1e-6)
    assert out.sensitivity_mom.values[2][2] == pytest.approx(out.mom, abs=1e-6)
    # Ability-to-Pay round-trip: plugging irr_20_price premium back gives EXACTLY 20.00% IRR!
    p20 = out.ability_to_pay.irr_20_price
    assert p20 is not None and p20 > 0
    prem_20 = (p20 / mkt.price) - 1.0
    check_20 = run_lbo(ev, dcf, lbo_a.model_copy(update={"offer_premium_pct": prem_20}))
    assert check_20.irr == pytest.approx(0.20, abs=1e-5)


def test_monte_carlo_reproducibility_and_zero_volatility():
    """Verify deterministic seed, zero-sigma collapse to base DCF, histogram sum, and driver variance sum."""
    from valuation.domain.valuation import MonteCarloAssumptions
    from valuation.engine.monte_carlo import run_monte_carlo

    fin = _make_fixture_company(revenue=1000.0, ebit=200.0, da=50.0, capex=50.0, shares=100.0, cash=100.0, st_debt=0.0, lt_debt=200.0)
    mkt = _make_market(price=20.0)
    ev = compute_ev_bridge(fin, mkt)
    dcf_a = DCFAssumptions(
        revenue_growth=[0.08, 0.07, 0.06, 0.05, 0.04],
        ebit_margin=[0.20, 0.20, 0.20, 0.20, 0.20],
        tax_rate=0.21,
        da_pct_rev=0.05,
        capex_pct_rev=0.05,
        nwc_pct_rev=0.0,
        mid_year_convention=True,
        include_operating_leases=False,
        risk_free_rate=0.04,
        equity_risk_premium=0.0475,
        beta=1.1,
        pretax_cost_of_debt=0.055,
        terminal_growth_rate=0.025,
        exit_ebitda_multiple=12.0,
    )
    dcf = run_dcf(fin, mkt, ev, dcf_a)

    # Zero volatility must collapse identically to blended base DCF share price
    base_blended = 0.5 * (dcf.perpetuity_growth_result.implied_share_price + dcf.exit_multiple_result.implied_share_price)
    zero_mc = run_monte_carlo(
        dcf, ev,
        MonteCarloAssumptions(
            iterations=200, seed=7, valuation_basis="blended",
            revenue_growth_std=0.0, ebit_margin_std=0.0, wacc_std=0.0, terminal_g_std=0.0, exit_multiple_std=0.0,
        ),
    )
    assert zero_mc.mean == pytest.approx(base_blended, abs=1e-4)
    assert zero_mc.std_dev == pytest.approx(0.0, abs=1e-6)

    # Normal stochastic run: deterministic, ordered percentiles, exact histogram & variance share sums
    mc_a = MonteCarloAssumptions(iterations=1000, seed=123, valuation_basis="blended")
    r1 = run_monte_carlo(dcf, ev, mc_a)
    r2 = run_monte_carlo(dcf, ev, mc_a)
    assert r1.mean == r2.mean and r1.p50_median == r2.p50_median
    assert r1.p5 <= r1.p10 <= r1.p25 <= r1.p50_median <= r1.p75 <= r1.p90 <= r1.p95
    assert sum(b.count for b in r1.histogram) == r1.valid_iterations
    assert sum(d.variance_share for d in r1.driver_contributions) == pytest.approx(1.0, abs=1e-5)
    assert 0.0 <= r1.prob_above_market <= 1.0


def test_midyear_pgm_tv_4_5_vs_exit_5_0_and_ltm_nwc_anchor():
    """Verify PGM TV discounts at 4.5 (mid-year) vs 5.0 (EOY), Exit TV always at 5.0, and LTM NWC anchor prevents Yr1 jump."""
    from valuation.engine.dcf import calibrate_default_assumptions

    fin = _make_fixture_company(
        revenue=1000.0, ebit=200.0, da=50.0, capex=50.0, shares=100.0,
        cash=100.0, st_debt=0.0, lt_debt=200.0, tca=250.0, tcl=200.0,
    )
    # OpNWC = (250-100) - (200-0) = -50 -> LTM NWC % = -5.0%
    mkt = _make_market(price=20.0)
    ev = compute_ev_bridge(fin, mkt)
    defaults = calibrate_default_assumptions(fin, mkt, ev, peer_median_ev_ebitda=12.0, mid_year_convention=True)
    assert defaults.nwc_pct_rev == pytest.approx(-0.05, abs=1e-6)

    dcf_my = run_dcf(fin, mkt, ev, defaults)
    # Year 1 ΔNWC must equal pure incremental growth (Rev_1 - Rev_0) * nwc_pct_rev
    y1 = dcf_my.projections[0]
    expected_dnwc = (y1.revenue - 1000.0) * defaults.nwc_pct_rev
    assert y1.change_in_nwc == pytest.approx(expected_dnwc, abs=1e-6)

    # Mid-year PGM TV discounted at 4.5; Exit TV at 5.0
    w = dcf_my.wacc.wacc
    assert dcf_my.perpetuity_growth_result.pv_terminal_value == pytest.approx(
        dcf_my.perpetuity_growth_result.terminal_value / ((1.0 + w) ** 4.5), rel=1e-6
    )
    assert dcf_my.exit_multiple_result.pv_terminal_value == pytest.approx(
        dcf_my.exit_multiple_result.terminal_value / ((1.0 + w) ** 5.0), rel=1e-6
    )
    assert dcf_my.sensitivity_wacc_vs_g.values[2][2] == pytest.approx(
        dcf_my.perpetuity_growth_result.implied_share_price, abs=1e-6
    )

    # EOY discounts both at 5.0
    dcf_eoy = run_dcf(fin, mkt, ev, defaults.model_copy(update={"mid_year_convention": False}))
    assert dcf_eoy.perpetuity_growth_result.pv_terminal_value == pytest.approx(
        dcf_eoy.perpetuity_growth_result.terminal_value / ((1.0 + w) ** 5.0), rel=1e-6
    )


def test_unmapped_sic_peer_fallback_warns_loudly():
    """Verify unmapped SIC tickers flag generic_largecap_fallback + explicit warning."""
    from valuation.ingestion.peer_resolver import PeerResolver

    class _FakeSEC:
        @staticmethod
        def normalize_ticker(t: str) -> str:
            return t.strip().upper()

        def get_ticker_map(self):
            return {t: {"cik_str": "0000000001", "title": t} for t in ["MSFT", "AAPL", "WMT", "JNJ", "PG", "HON"]}

    resolver = PeerResolver(_FakeSEC())  # type: ignore[arg-type]
    res = resolver.resolve_peers_detailed("ZZZZ", sic="9999")
    assert res.source == "generic_largecap_fallback"
    assert res.warning is not None and "Unmapped SIC" in res.warning
    assert len(res.peers) == 6


def test_monte_carlo_limited_liability_floor_and_thin_margin_calibration():
    """Verify proportional EBIT margin sigma scaling and $0.00 limited-liability equity share price floor."""
    from valuation.domain.valuation import MonteCarloAssumptions
    from valuation.engine.monte_carlo import calibrate_default_mc_assumptions, run_monte_carlo

    # 1. Calibration checks: thin margin (4.0%) -> 48 bps; high margin (30.0%) -> capped at 150 bps
    fin_thin = _make_fixture_company(
        revenue=1000.0, ebit=40.0, da=10.0, capex=15.0, shares=100.0,
        cash=20.0, st_debt=100.0, lt_debt=300.0,
    )
    mkt = _make_market(price=10.0)
    ev_thin = compute_ev_bridge(fin_thin, mkt)
    dcf_a_thin = DCFAssumptions(
        revenue_growth=[0.04, 0.04, 0.04, 0.04, 0.04],
        ebit_margin=[0.04, 0.04, 0.04, 0.04, 0.04],
        tax_rate=0.21, da_pct_rev=0.01, capex_pct_rev=0.015, nwc_pct_rev=0.0,
        mid_year_convention=True, include_operating_leases=False,
        risk_free_rate=0.04, equity_risk_premium=0.0475, beta=1.0,
        pretax_cost_of_debt=0.06, terminal_growth_rate=0.025, exit_ebitda_multiple=10.0,
    )
    dcf_thin = run_dcf(fin_thin, mkt, ev_thin, dcf_a_thin)
    cal_thin = calibrate_default_mc_assumptions(dcf_thin)
    assert cal_thin.ebit_margin_std == pytest.approx(0.0048, abs=1e-6)

    dcf_a_high = dcf_a_thin.model_copy(update={"ebit_margin": [0.30, 0.30, 0.30, 0.30, 0.30]})
    dcf_high = run_dcf(fin_thin, mkt, ev_thin, dcf_a_high)
    cal_high = calibrate_default_mc_assumptions(dcf_high)
    assert cal_high.ebit_margin_std == pytest.approx(0.015, abs=1e-6)

    # 2. Distressed thin-margin + high-leverage run with large sigma must floor equity share price at $0.00
    mc_distressed = run_monte_carlo(
        dcf_thin, ev_thin,
        MonteCarloAssumptions(
            iterations=1000, seed=42, valuation_basis="blended",
            ebit_margin_std=0.05,
        ),
    )
    assert mc_distressed.min_val >= 0.0
    assert mc_distressed.p5 >= 0.0
    assert all(b.bin_start >= 0.0 for b in mc_distressed.histogram)


def test_capital_efficiency_roic_spread_and_negative_ic_guard():
    """Verify ROIC, ROIC - WACC spread, FCF/NI, UFCF/EBITDA, and negative IC NM guard."""
    from valuation.engine.scenarios import compute_capital_efficiency

    fin = _make_fixture_company(
        revenue=1000.0, ebit=200.0, da=50.0, capex=40.0, shares=100.0,
        cash=100.0, st_debt=0.0, lt_debt=200.0, tca=250.0, tcl=100.0,
    )
    mkt = _make_market(price=20.0)
    ev = compute_ev_bridge(fin, mkt)
    dcf_a = DCFAssumptions(
        revenue_growth=[0.05, 0.05, 0.05, 0.05, 0.05],
        ebit_margin=[0.20, 0.20, 0.20, 0.20, 0.20],
        tax_rate=0.20, da_pct_rev=0.05, capex_pct_rev=0.04, nwc_pct_rev=0.0,
        mid_year_convention=True, include_operating_leases=False,
        risk_free_rate=0.04, equity_risk_premium=0.05, beta=1.0,
        pretax_cost_of_debt=0.06, terminal_growth_rate=0.025, exit_ebitda_multiple=10.0,
    )
    dcf = run_dcf(fin, mkt, ev, dcf_a)
    ce = compute_capital_efficiency(fin, ev, dcf)
    # NOPAT = 200 * (1 - 0.20) = 160; Net Debt = 200 - 100 = 100; Book Equity = Total Assets - Total Liab
    eq = fin.balance_sheet[fin.ltm_label].stockholders_equity.value
    assert eq is not None
    expected_ic = 100.0 + eq
    assert ce.ltm_nopat == pytest.approx(160.0)
    assert ce.invested_capital == pytest.approx(expected_ic)
    assert ce.roic == pytest.approx(160.0 / expected_ic, abs=1e-6)
    assert ce.roic_wacc_spread == pytest.approx(ce.roic - dcf.wacc.wacc, abs=1e-6)
    assert ce.ufcf_to_ebitda is not None and ce.ufcf_to_ebitda > 0.5

    # Negative invested capital (huge cash exceeding debt + equity) must return roic=None + NM note
    fin_neg = _make_fixture_company(
        revenue=1000.0, ebit=200.0, da=50.0, capex=40.0, shares=100.0,
        cash=5000.0, st_debt=0.0, lt_debt=100.0, tca=5200.0, tcl=100.0,
    )
    ev_neg = compute_ev_bridge(fin_neg, mkt)
    eq_neg = fin_neg.balance_sheet[fin_neg.ltm_label].stockholders_equity.value
    assert eq_neg is not None
    # Force invested_capital <= 0 by simulating net cash > book equity via tiny equity cell
    fin_neg.balance_sheet[fin_neg.ltm_label].stockholders_equity = fin_neg.balance_sheet[fin_neg.ltm_label].stockholders_equity.model_copy(update={"value": 500.0})
    ce_neg = compute_capital_efficiency(fin_neg, ev_neg, dcf)
    assert ce_neg.invested_capital is not None and ce_neg.invested_capital < 0
    assert ce_neg.roic is None
    assert ce_neg.roic_wacc_spread is None
    assert ce_neg.ic_note is not None and "NM:" in ce_neg.ic_note


def test_bear_base_bull_scenarios_ordering_and_thin_margin_scaling():
    """Verify Bear < Base < Bull ordering, base parity, and proportional EBIT margin step."""
    from valuation.engine.scenarios import build_scenarios

    fin = _make_fixture_company(
        revenue=1000.0, ebit=40.0, da=10.0, capex=15.0, shares=100.0,
        cash=50.0, st_debt=0.0, lt_debt=100.0,
    )
    mkt = _make_market(price=10.0)
    ev = compute_ev_bridge(fin, mkt)
    base_a = DCFAssumptions(
        revenue_growth=[0.06, 0.055, 0.05, 0.045, 0.04],
        ebit_margin=[0.04, 0.04, 0.04, 0.04, 0.04],
        tax_rate=0.21, da_pct_rev=0.01, capex_pct_rev=0.015, nwc_pct_rev=0.0,
        mid_year_convention=True, include_operating_leases=False,
        risk_free_rate=0.04, equity_risk_premium=0.0475, beta=0.90,
        pretax_cost_of_debt=0.055, terminal_growth_rate=0.025, exit_ebitda_multiple=15.0,
    )
    scens = build_scenarios(fin, mkt, ev, base_a)
    assert [s.case for s in scens] == ["bear", "base", "bull"]
    bear, base, bull = scens
    # Thin margin 4.0% -> 15% rel = 60 bps (not 150 bps)
    assert bull.ebit_margin_delta == pytest.approx(0.006, abs=1e-6)
    assert bear.ebit_margin_delta == pytest.approx(-0.006, abs=1e-6)
    assert bear.wacc > base.wacc > bull.wacc
    assert bear.yr5_revenue < base.yr5_revenue < bull.yr5_revenue
    assert bear.blended_share_price < base.blended_share_price < bull.blended_share_price


def test_ntm_comps_computes_consensus_multiples_and_handles_missing():
    """Verify NTM comps computes forward multiples excluding target and handles missing consensus gracefully."""
    from valuation.engine.comps import compute_comps

    t_fin = _make_fixture_company(revenue=1000.0, ebit=150.0, da=50.0, shares=100.0, cash=50.0, lt_debt=100.0)
    t_fin.ticker = "TGTX"
    t_mkt = _make_market(price=20.0).model_copy(
        update={"ticker": "TGTX", "ntm_revenue_m": 1100.0, "forward_eps": 2.0, "forward_pe": 10.0}
    )
    t_ev = compute_ev_bridge(t_fin, t_mkt)

    p1_fin = _make_fixture_company(revenue=500.0, ebit=75.0, da=25.0, shares=50.0, cash=0.0, st_debt=0.0, lt_debt=100.0)
    p1_fin.ticker = "PONE"
    p1_mkt = _make_market(price=30.0).model_copy(
        update={"ticker": "PONE", "ntm_revenue_m": 600.0, "forward_eps": 3.0, "forward_pe": 10.0}
    )

    p2_fin = _make_fixture_company(revenue=800.0, ebit=120.0, da=40.0, shares=80.0, cash=0.0, st_debt=0.0, lt_debt=0.0)
    p2_fin.ticker = "PTWO"
    p2_mkt = _make_market(price=25.0).model_copy(update={"ticker": "PTWO"})  # missing consensus

    out = compute_comps(t_fin, t_mkt, t_ev, [(p1_fin, p1_mkt), (p2_fin, p2_mkt)])
    assert out.ntm is not None
    assert out.ntm.coverage_count == 1
    # PONE EV = 50*30 + 100 = 1600; NTM Rev = 600 -> EV/Rev = 2.6667x; target excluded from peer stats
    assert out.ntm.summary_stats.ev_revenue.count == 1
    assert out.ntm.summary_stats.ev_revenue.median == pytest.approx(1600.0 / 600.0, abs=1e-4)
    assert out.ntm.summary_stats.pe.median == pytest.approx(10.0, abs=1e-4)
    p2_row = [r for r in out.ntm.companies if r.ticker == "PTWO"][0]
    assert not p2_row.has_consensus
    assert p2_row.ntm_ev_revenue is None and p2_row.ntm_pe is None



"""Live end-to-end integration tests across 3 structurally distinct issuers: AAPL, COST, MSFT."""

from __future__ import annotations

import pytest

from valuation.api.service import ValuationService
from valuation.domain.provenance import Severity

TEST_TICKERS = ["AAPL", "COST", "MSFT"]


@pytest.fixture(scope="module")
def valuation_service() -> ValuationService:
    return ValuationService()


@pytest.mark.integration
@pytest.mark.parametrize("ticker", TEST_TICKERS)
def test_live_e2e_pipeline_and_accounting_invariants(valuation_service: ValuationService, ticker: str):
    pkg = valuation_service.analyze(ticker)

    # 1. Basic metadata & period depth (4-5 FY + optional LTM)
    assert pkg.ticker == ticker
    assert len(pkg.financials.fy_labels) >= 4
    ltm_lbl = pkg.financials.ltm_label
    ltm_is = pkg.financials.income_statement[ltm_lbl]
    ltm_bs = pkg.financials.balance_sheet[ltm_lbl]
    ltm_cf = pkg.financials.cash_flow[ltm_lbl]

    # 2. Core standardized values exist and are positive for AAPL, COST, MSFT
    assert ltm_is.revenue.value is not None and ltm_is.revenue.value > 50_000  # USD Millions
    assert ltm_is.ebit.value is not None and ltm_is.ebit.value > 1_000
    assert ltm_is.ebitda_memo.value is not None and ltm_is.ebitda_memo.value > ltm_is.ebit.value
    assert ltm_is.net_income.value is not None and ltm_is.net_income.value > 1_000
    assert ltm_cf.da.value is not None and ltm_cf.da.value > 500
    assert ltm_cf.capex.value is not None and ltm_cf.capex.value > 500

    # 3. Provenance audit trail populated on core SEC items
    assert len(ltm_is.revenue.filings) >= 1
    assert ltm_is.revenue.filings[0].sec_url.startswith("https://www.sec.gov/Archives/edgar/data/")
    assert len(ltm_bs.total_assets.filings) >= 1

    # 4. Balance sheet check reconciles within 0.5% of Total Assets
    assert ltm_bs.total_assets.value is not None and ltm_bs.total_assets.value > 0
    assert ltm_bs.balance_check_diff.value is not None
    assert abs(ltm_bs.balance_check_diff.value) <= 0.005 * ltm_bs.total_assets.value

    # 5. Enterprise Value Bridge identity
    ev = pkg.ev_bridge
    recomputed_ev = ev.market_cap + ev.total_debt_used + ev.preferred_stock + ev.minority_interest - ev.cash_and_st_investments
    assert ev.enterprise_value > 0
    assert abs(ev.enterprise_value - recomputed_ev) < 1e-3

    # 6. WACC and DCF sanity bounds
    wacc = pkg.dcf.wacc.wacc
    assert 0.05 <= wacc <= 0.16, f"{ticker} WACC out of institutional bounds: {wacc:.4f}"
    assert pkg.dcf.perpetuity_growth_result.implied_share_price > 0
    assert pkg.dcf.exit_multiple_result.implied_share_price > 0
    assert pkg.dcf.perpetuity_growth_result.implied_exit_ebitda_multiple is not None
    assert pkg.dcf.exit_multiple_result.implied_perpetuity_growth is not None

    # 7. Comps peer group populated (at least 4 peers)
    assert len(pkg.comps.peer_tickers) >= 4
    assert pkg.comps.summary_stats.ev_ebitda.median is not None
    assert pkg.comps.summary_stats.ev_ebitda.median > 0
    assert len(pkg.football_field) >= 6

    # 8. Phase 2 LBO invariants
    assert abs(pkg.lbo.sources_and_uses.sources_minus_uses) < 1e-3
    assert abs(pkg.lbo.value_creation.bridge_reconciliation_diff) < 1e-2
    assert pkg.lbo.sources_and_uses.sponsor_equity > 0
    assert pkg.lbo.exit_sponsor_equity > 0
    assert pkg.lbo.irr is not None and pkg.lbo.mom is not None
    assert pkg.lbo.ability_to_pay.irr_20_price is not None and pkg.lbo.ability_to_pay.irr_20_price > 0

    # 9. Phase 2 Monte Carlo invariants
    mc = pkg.monte_carlo
    assert mc.valid_iterations >= 200
    assert mc.min_val >= 0.0
    assert mc.p5 <= mc.p10 <= mc.p25 <= mc.p50_median <= mc.p75 <= mc.p90 <= mc.p95
    assert 0.0 <= mc.prob_above_market <= 1.0
    assert sum(b.count for b in mc.histogram) == mc.valid_iterations

    # 10. Capital Efficiency, Bear/Base/Bull Scenarios, and NTM Comps
    ce = pkg.capital_efficiency
    assert ce.ufcf_to_ebitda is not None
    assert ce.fcf_to_net_income is not None
    assert [s.case for s in pkg.scenarios] == ["bear", "base", "bull"]
    assert pkg.scenarios[0].blended_share_price < pkg.scenarios[1].blended_share_price < pkg.scenarios[2].blended_share_price
    assert pkg.comps.ntm is not None
    assert pkg.comps.ntm.coverage_count >= 1

    # 11. Zero ERROR-level audit entries
    errors = [a for a in pkg.audit_log if a.severity == Severity.ERROR]
    assert not errors, f"Unexpected audit errors for {ticker}: {errors}"

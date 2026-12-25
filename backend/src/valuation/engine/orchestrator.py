"""Pure valuation orchestrator assembling EV Bridge, Comps, DCF, LBO, Monte Carlo, and Football Field."""

from __future__ import annotations

from datetime import datetime, timezone

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import AuditEntry, Severity
from valuation.domain.valuation import (
    DCFAssumptions,
    FootballFieldRange,
    LBOAssumptions,
    MonteCarloAssumptions,
    SensitivityGrid,
    ValuationPackage,
)
from valuation.engine.comps import compute_comps
from valuation.engine.dcf import calibrate_default_assumptions, run_dcf
from valuation.engine.ev_bridge import compute_ev_bridge
from valuation.engine.lbo import calibrate_default_lbo_assumptions, run_lbo
from valuation.engine.monte_carlo import calibrate_default_mc_assumptions, run_monte_carlo
from valuation.engine.scenarios import build_scenarios, compute_capital_efficiency


def _band_from_grid(grid: SensitivityGrid) -> tuple[float | None, float | None]:
    """Extract low/high implied share price from the inner 3x3 (+/-50bps WACC) box."""
    vals = [
        grid.values[r][c]
        for r in (1, 2, 3)
        for c in (1, 2, 3)
        if grid.values[r][c] is not None
    ]
    if not vals:
        return None, None
    return min(vals), max(vals)


def build_valuation_package(
    financials: CompanyFinancials,
    market: MarketSnapshot,
    peer_datasets: list[tuple[CompanyFinancials, MarketSnapshot]],
    assumptions_override: DCFAssumptions | None = None,
    lbo_assumptions_override: LBOAssumptions | None = None,
    mc_assumptions_override: MonteCarloAssumptions | None = None,
    include_operating_leases: bool = False,
    mid_year_convention: bool = True,
    failed_peers: dict[str, str] | None = None,
    peer_source: str = "curated_cluster",
    peer_warning: str | None = None,
    active_scenario: str = "base",
    base_assumptions_override: DCFAssumptions | None = None,
) -> ValuationPackage:
    """Assemble the complete, auditable ValuationPackage using pure calculations."""
    audit_log: list[AuditEntry] = list(financials.audit_log)

    lease_flag = (
        assumptions_override.include_operating_leases
        if assumptions_override is not None
        else include_operating_leases
    )
    ev_bridge = compute_ev_bridge(
        financials,
        market,
        include_operating_leases=lease_flag,
        audit_out=audit_log,
    )

    if peer_warning:
        audit_log.append(
            AuditEntry(
                severity=Severity.WARNING,
                category="PEER_FALLBACK",
                line_item="Peer Group",
                message=peer_warning,
                policy_applied="Flagged generic baseline; manual peer override recommended",
            )
        )

    # Run Comps first so peer median LTM EV/EBITDA can seed default DCF Exit Multiple
    comps = compute_comps(
        target_financials=financials,
        target_market=market,
        target_ev_bridge=ev_bridge,
        peer_datasets=peer_datasets,
        include_operating_leases=lease_flag,
        failed_peers=failed_peers,
        peer_source=peer_source,
        peer_warning=peer_warning,
    )

    default_assumptions = calibrate_default_assumptions(
        financials=financials,
        market=market,
        ev_bridge=ev_bridge,
        peer_median_ev_ebitda=comps.summary_stats.ev_ebitda.median,
        include_operating_leases=lease_flag,
        mid_year_convention=mid_year_convention,
        audit_out=audit_log,
    )
    active_assumptions = assumptions_override or default_assumptions

    dcf = run_dcf(
        financials=financials,
        market=market,
        ev_bridge=ev_bridge,
        assumptions=active_assumptions,
        default_assumptions=default_assumptions,
    )

    # Phase 2: 5-Year LBO (non-circular BOP interest, cash sweep, Ability-to-Pay)
    default_lbo = calibrate_default_lbo_assumptions(ev_bridge, dcf)
    active_lbo = lbo_assumptions_override or default_lbo
    lbo = run_lbo(ev_bridge=ev_bridge, dcf=dcf, assumptions=active_lbo, default_assumptions=default_lbo)

    # Phase 2: Correlated Monte Carlo DCF simulation
    mc_assumptions = mc_assumptions_override or calibrate_default_mc_assumptions(dcf)
    monte_carlo = run_monte_carlo(dcf=dcf, ev_bridge=ev_bridge, assumptions=mc_assumptions)

    # Capital Efficiency (ROIC vs. WACC & FCF Conversion) + Bear / Base / Bull Scenarios
    capital_efficiency = compute_capital_efficiency(financials, ev_bridge, dcf)
    scenario_anchor = base_assumptions_override or active_assumptions
    scenarios = build_scenarios(financials, market, ev_bridge, base_assumptions=scenario_anchor)

    pgm_low, pgm_high = _band_from_grid(dcf.sensitivity_wacc_vs_g)
    exit_low, exit_high = _band_from_grid(dcf.sensitivity_wacc_vs_multiple)

    football_field: list[FootballFieldRange] = [
        FootballFieldRange(
            methodology="DCF — Perpetuity Growth",
            category="DCF",
            low=pgm_low,
            mid=dcf.perpetuity_growth_result.implied_share_price,
            high=pgm_high,
            detail="±50 bps WACC, ±25 bps Terminal g",
        ),
        FootballFieldRange(
            methodology="DCF — Exit EV/EBITDA",
            category="DCF",
            low=exit_low,
            mid=dcf.exit_multiple_result.implied_share_price,
            high=exit_high,
            detail="±50 bps WACC, ±1.0x Exit Multiple",
        ),
    ]
    for rng in comps.implied_ranges:
        football_field.append(
            FootballFieldRange(
                methodology=rng.label,
                category="Comps",
                low=rng.low_share_price,
                mid=rng.mid_share_price,
                high=rng.high_share_price,
                detail="Peer 25th – Median – 75th (target excluded)",
            )
        )
    if lbo.ability_to_pay.irr_20_price is not None and lbo.ability_to_pay.irr_20_price > 0:
        football_field.append(
            FootballFieldRange(
                methodology="LBO — Ability-to-Pay (15%–25% IRR)",
                category="LBO",
                low=lbo.ability_to_pay.irr_25_price,
                mid=lbo.ability_to_pay.irr_20_price,
                high=lbo.ability_to_pay.irr_15_price,
                detail="Max offer price for 25% / 20% / 15% 5Y IRR",
            )
        )

    policy_notes = [
        "All monetary figures strictly normalized to USD Millions ($M); share counts in Millions; per-share values in USD ($).",
        "Enterprise Value Bridge: Cash includes Cash & Equivalents + Short-Term Marketable Securities; "
        f"ASC 842 Operating Leases {'INCLUDED in' if lease_flag else 'EXCLUDED from'} Total Debt.",
        f"DCF Base: LTM ({financials.ltm_label}) · Discounting: {'Mid-Year (UFCF t-0.5, PGM TV 4.5, Exit TV 5.0)' if active_assumptions.mid_year_convention else 'End-of-Year (all t=1..5)'} · "
        "Default Operating NWC % anchored to LTM to prevent artificial Year 1 swings · GAAP EBIT (no SBC add-back; SBC shown as memo).",
        "Comps Multiples: 100% SEC-audited LTM financials; Peer statistics exclude the Target company.",
        "LBO Model: Non-circular Beginning-of-Period (BOP) interest debt schedule with mandatory amortization, revolver & optional cash sweep.",
        f"Monte Carlo DCF: {monte_carlo.valid_iterations:,} correlated iterations (seed={mc_assumptions.seed}, "
        f"basis={mc_assumptions.valuation_basis}, $0.00 limited-liability floor, "
        "EBIT Margin σ scaled at 12% of avg margin bounded 25–150 bps).",
        "Capital Efficiency & Scenarios: LTM ROIC = NOPAT / (Net Debt + Book Equity); "
        "Bear / Base / Bull cases shift revenue growth (±200 bps/yr), EBIT margin (±15% rel., 25–150 bps), "
        "Beta (∓0.10), Terminal g (±50 bps), and Exit Multiple (±15%, 1.5–4.0x). Optional NTM Comps use Yahoo Finance consensus (not SEC-audited GAAP).",
    ]

    return ValuationPackage(
        ticker=financials.ticker,
        company_name=financials.company_name,
        generated_at=datetime.now(timezone.utc),
        financials=financials,
        market=market,
        ev_bridge=ev_bridge,
        dcf=dcf,
        comps=comps,
        lbo=lbo,
        monte_carlo=monte_carlo,
        capital_efficiency=capital_efficiency,
        active_scenario=active_scenario if active_scenario in ("bear", "base", "bull") else "base",
        scenarios=scenarios,
        football_field=football_field,
        audit_log=audit_log,
        policy_notes=policy_notes,
    )

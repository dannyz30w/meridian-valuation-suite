"""Pure domain models for EV Bridge, WACC, DCF, Comps, and Football Field outputs."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from valuation.domain.financials import CompanyFinancials
from valuation.domain.market import MarketSnapshot
from valuation.domain.provenance import AuditEntry


class EVBridge(BaseModel):
    """Enterprise Value bridge tying market equity value to filing balance sheet items (USD Millions)."""

    share_price: float
    diluted_shares_m: float
    market_cap: float
    include_operating_leases: bool
    total_debt_excl_leases: float
    operating_leases_total: float
    total_debt_used: float
    preferred_stock: float
    minority_interest: float
    cash_and_st_investments: float
    net_debt: float
    enterprise_value: float
    ltm_ev_revenue: float | None = None
    ltm_ev_ebitda: float | None = None
    ltm_ev_ebit: float | None = None
    ltm_pe: float | None = None


class WACCInputs(BaseModel):
    """Inputs required for transparent WACC construction."""

    risk_free_rate: float
    equity_risk_premium: float
    beta: float
    pretax_cost_of_debt: float
    tax_rate: float
    equity_value_m: float
    debt_value_m: float
    preferred_value_m: float = 0.0
    preferred_cost: float = 0.0


class WACCOutput(BaseModel):
    """Computed WACC breakdown."""

    risk_free_rate: float
    equity_risk_premium: float
    beta: float
    cost_of_equity: float
    pretax_cost_of_debt: float
    tax_rate: float
    after_tax_cost_of_debt: float
    equity_value_m: float
    debt_value_m: float
    preferred_value_m: float
    total_capital_m: float
    equity_weight: float
    debt_weight: float
    preferred_weight: float
    wacc: float


class DCFAssumptions(BaseModel):
    """Editable assumptions driving the 5-Year Unlevered DCF and WACC."""

    revenue_growth: list[float] = Field(min_length=5, max_length=5)
    ebit_margin: list[float] = Field(min_length=5, max_length=5)
    tax_rate: float
    da_pct_rev: float
    capex_pct_rev: float
    nwc_pct_rev: float
    mid_year_convention: bool = True
    include_operating_leases: bool = False
    risk_free_rate: float
    equity_risk_premium: float = 0.0475
    beta: float
    pretax_cost_of_debt: float
    terminal_growth_rate: float = 0.025
    exit_ebitda_multiple: float = 15.0


class DCFYearProjection(BaseModel):
    """Single projected year in the 5-Year Unlevered DCF (USD Millions)."""

    year_index: int  # 1..5
    label: str  # Year 1..Year 5
    revenue_growth: float
    revenue: float
    ebit_margin: float
    ebit: float
    taxes: float
    nopat: float
    da: float
    capex: float
    nwc: float
    change_in_nwc: float
    ufcf: float
    ebitda: float
    discount_period: float
    discount_factor: float
    pv_ufcf: float


class TerminalValuationResult(BaseModel):
    """Implied valuation bridge for either Perpetuity Growth or Exit Multiple Terminal Value."""

    method: str  # "perpetuity_growth" | "exit_multiple"
    label: str
    terminal_value: float
    pv_terminal_value: float
    pv_explicit_ufcf: float
    implied_enterprise_value: float
    tv_pct_of_ev: float
    less_total_debt: float
    less_preferred: float
    less_minority_interest: float
    plus_cash_and_st_inv: float
    implied_equity_value: float
    diluted_shares_m: float
    implied_share_price: float
    upside_downside_pct: float
    implied_exit_ebitda_multiple: float | None = None
    implied_perpetuity_growth: float | None = None


class SensitivityGrid(BaseModel):
    """2D sensitivity matrix of implied share prices."""

    title: str
    row_label: str
    col_label: str
    row_values: list[float]  # WACC values
    col_values: list[float]  # Terminal g or Exit Multiple values
    values: list[list[float | None]]  # Implied share price; None = NM (e.g., WACC <= g)
    center_row: int = 2
    center_col: int = 2


class DCFOutput(BaseModel):
    """Complete 5-Year Unlevered DCF output package."""

    assumptions: DCFAssumptions
    default_assumptions: DCFAssumptions
    base_ltm_revenue: float
    base_ltm_ebit: float
    base_ltm_ebitda: float
    base_ltm_nwc: float
    wacc: WACCOutput
    projections: list[DCFYearProjection]
    sum_pv_ufcf: float
    perpetuity_growth_result: TerminalValuationResult
    exit_multiple_result: TerminalValuationResult
    sensitivity_wacc_vs_g: SensitivityGrid
    sensitivity_wacc_vs_multiple: SensitivityGrid


class PeerCompanyMetrics(BaseModel):
    """Standardized SEC-audited LTM metrics and multiples for a single company in Comps."""

    ticker: str
    company_name: str
    is_target: bool = False
    period_label: str
    share_price: float
    diluted_shares_m: float
    market_cap: float
    total_debt: float
    preferred_stock: float
    minority_interest: float
    cash_and_st_investments: float
    net_debt: float
    enterprise_value: float
    ltm_revenue: float | None = None
    ltm_ebitda: float | None = None
    ltm_ebit: float | None = None
    ltm_net_income: float | None = None
    ebitda_margin: float | None = None
    ev_revenue: float | None = None
    ev_ebitda: float | None = None
    ev_ebit: float | None = None
    pe: float | None = None
    warning_count: int = 0


class MultipleSummaryStats(BaseModel):
    """Peer group summary statistics (target strictly excluded)."""

    count: int
    p25: float | None = None
    median: float | None = None
    mean: float | None = None
    p75: float | None = None


class CompsSummaryStats(BaseModel):
    ev_revenue: MultipleSummaryStats
    ev_ebitda: MultipleSummaryStats
    ev_ebit: MultipleSummaryStats
    pe: MultipleSummaryStats


class CompsImpliedRange(BaseModel):
    metric: str
    label: str
    target_metric_value: float | None = None
    low_multiple: float | None = None
    mid_multiple: float | None = None
    high_multiple: float | None = None
    low_ev: float | None = None
    mid_ev: float | None = None
    high_ev: float | None = None
    low_share_price: float | None = None
    mid_share_price: float | None = None
    high_share_price: float | None = None


class NTMCompanyMetrics(BaseModel):
    """Forward NTM consensus estimate row (NOT SEC-audited GAAP)."""

    ticker: str
    company_name: str
    is_target: bool = False
    share_price: float
    market_cap: float
    enterprise_value: float
    ntm_revenue: float | None = None
    ntm_ebitda: float | None = None
    forward_eps: float | None = None
    ntm_ev_revenue: float | None = None
    ntm_ev_ebitda: float | None = None
    ntm_pe: float | None = None
    has_consensus: bool = False


class NTMCompsSummaryStats(BaseModel):
    ev_revenue: MultipleSummaryStats
    ev_ebitda: MultipleSummaryStats
    pe: MultipleSummaryStats


class NTMCompsData(BaseModel):
    """Optional Forward (NTM) consensus comps data strictly separated from SEC-audited LTM."""

    companies: list[NTMCompanyMetrics]
    summary_stats: NTMCompsSummaryStats
    implied_ranges: list[CompsImpliedRange]
    coverage_count: int = 0
    disclaimer: str = (
        "Forward NTM Consensus Estimates (Yahoo Finance — Not SEC-Audited GAAP). "
        "NTM Revenue blends FY1/FY2 analyst consensus; NTM EBITDA applies SEC LTM EBITDA margin "
        "to NTM Revenue; NTM P/E uses consensus Forward EPS."
    )


class CompsOutput(BaseModel):
    target_ticker: str
    peer_tickers: list[str]
    peer_source: str = "curated_cluster"
    peer_warning: str | None = None
    include_operating_leases: bool
    companies: list[PeerCompanyMetrics]
    summary_stats: CompsSummaryStats
    implied_ranges: list[CompsImpliedRange]
    failed_peers: dict[str, str] = Field(default_factory=dict)
    ntm: NTMCompsData | None = None


class FootballFieldRange(BaseModel):
    methodology: str
    category: str  # "DCF" | "Comps" | "LBO"
    low: float | None = None
    mid: float | None = None
    high: float | None = None
    detail: str = ""


class LBOAssumptions(BaseModel):
    """Editable assumptions driving the 5-Year Leveraged Buyout (LBO) model."""

    offer_premium_pct: float = 0.20
    senior_debt_ebitda: float = 3.5
    sub_debt_ebitda: float = 1.5
    senior_interest_rate: float = 0.0725
    sub_interest_rate: float = 0.0925
    revolver_interest_rate: float = 0.0675
    mandatory_amort_pct: float = 0.05
    cash_sweep_enabled: bool = True
    tx_fee_pct: float = 0.015
    fin_fee_pct: float = 0.020
    min_cash_pct_rev: float = 0.0
    exit_ebitda_multiple: float = 15.0
    tax_rate: float = 0.21


class LBOSourcesAndUses(BaseModel):
    """Transaction Sources & Uses table (USD Millions; exact balance required)."""

    offer_share_price: float
    purchase_equity_value: float
    refinance_debt_pref_mi: float
    purchase_enterprise_value: float
    implied_entry_ev_ebitda: float | None = None
    min_cash_required: float
    transaction_fees: float
    financing_fees: float
    total_uses: float
    target_cash_applied: float
    senior_debt_raised: float
    sub_debt_raised: float
    total_new_debt: float
    sponsor_equity: float
    total_sources: float
    sources_minus_uses: float
    debt_pct_of_cap: float
    equity_pct_of_cap: float


class LBOYearSchedule(BaseModel):
    """Single projected year in the 5-Year non-circular LBO debt & cash sweep schedule ($M)."""

    year_index: int
    label: str
    revenue: float
    ebit: float
    da: float
    ebitda: float
    capex: float
    change_in_nwc: float
    bop_senior_debt: float
    bop_sub_debt: float
    bop_revolver: float
    interest_expense: float
    ebt: float
    cash_taxes: float
    net_income: float
    cfads: float
    mandatory_amort: float
    optional_prepayment: float
    revolver_draw_paydown: float
    eop_senior_debt: float
    eop_sub_debt: float
    eop_revolver: float
    eop_total_debt: float
    eop_cash: float
    eop_net_debt: float
    total_leverage: float | None = None
    net_leverage: float | None = None
    interest_coverage: float | None = None


class LBOValueCreationBridge(BaseModel):
    """Decomposition of sponsor equity value creation (reconciles to Exit - Entry Equity)."""

    ebitda_growth_contribution: float
    multiple_expansion_contribution: float
    deleveraging_contribution: float
    total_equity_gain: float
    bridge_reconciliation_diff: float


class LBOAbilityToPay(BaseModel):
    """Closed-form maximum offer share price to achieve target 5-Year PE IRRs."""

    irr_15_price: float | None = None
    irr_20_price: float | None = None
    irr_25_price: float | None = None


class LBOOutput(BaseModel):
    """Complete 5-Year Leveraged Buyout (LBO) output package."""

    assumptions: LBOAssumptions
    default_assumptions: LBOAssumptions
    sources_and_uses: LBOSourcesAndUses
    schedule: list[LBOYearSchedule]
    exit_ebitda: float
    exit_enterprise_value: float
    exit_total_debt: float
    exit_cash: float
    exit_sponsor_equity: float
    mom: float | None = None
    irr: float | None = None
    value_creation: LBOValueCreationBridge
    ability_to_pay: LBOAbilityToPay
    sensitivity_irr: SensitivityGrid
    sensitivity_mom: SensitivityGrid
    feasibility_note: str | None = None


class MonteCarloAssumptions(BaseModel):
    """Stochastic simulation parameters for correlated Monte Carlo DCF."""

    iterations: int = Field(default=2500, ge=200, le=10000)
    seed: int = 42
    valuation_basis: str = "blended"  # "blended" | "perpetuity_growth" | "exit_multiple"
    revenue_growth_std: float = Field(default=0.025, ge=0.0, le=0.20)
    ebit_margin_std: float = Field(default=0.015, ge=0.0, le=0.15)
    wacc_std: float = Field(default=0.0075, ge=0.0, le=0.05)
    terminal_g_std: float = Field(default=0.0040, ge=0.0, le=0.025)
    exit_multiple_std: float = Field(default=2.0, ge=0.0, le=15.0)
    growth_margin_corr: float = Field(default=0.40, ge=-0.95, le=0.95)
    wacc_g_corr: float = Field(default=0.25, ge=-0.95, le=0.95)


class HistogramBin(BaseModel):
    bin_start: float
    bin_end: float
    bin_mid: float
    count: int
    frequency: float
    is_above_market: bool


class DriverContribution(BaseModel):
    driver: str
    correlation: float
    variance_share: float


class MonteCarloOutput(BaseModel):
    """Correlated Monte Carlo DCF valuation distribution and driver attribution."""

    assumptions: MonteCarloAssumptions
    current_share_price: float
    valid_iterations: int
    mean: float
    std_dev: float
    min_val: float
    p5: float
    p10: float
    p25: float
    p50_median: float
    p75: float
    p90: float
    p95: float
    max_val: float
    prob_above_market: float
    prob_upside_20pct: float
    prob_downside_20pct: float
    var_5pct_price: float
    cvar_5pct_price: float
    histogram: list[HistogramBin]
    driver_contributions: list[DriverContribution]


class CapitalEfficiencyMetrics(BaseModel):
    """Fundamental capital efficiency & cash conversion metrics."""

    ltm_nopat: float | None = None
    invested_capital: float | None = None
    roic: float | None = None
    wacc: float
    roic_wacc_spread: float | None = None
    ltm_levered_fcf: float | None = None
    ltm_net_income: float | None = None
    fcf_to_net_income: float | None = None
    y1_ufcf: float
    y1_ebitda: float
    ufcf_to_ebitda: float | None = None
    ic_note: str | None = None


class ScenarioCaseSummary(BaseModel):
    """Summary of one operating DCF scenario (Bear, Base, or Bull)."""

    case: str  # "bear" | "base" | "bull"
    label: str  # "Bear Case" | "Base Case" | "Bull Case"
    assumptions: DCFAssumptions
    rev_growth_delta: float
    ebit_margin_delta: float
    beta_delta: float
    terminal_g_delta: float
    exit_multiple_delta: float
    wacc: float
    yr5_revenue: float
    yr5_ebitda: float
    pgm_share_price: float
    exit_share_price: float
    blended_share_price: float
    upside_downside_pct: float


class ValuationPackage(BaseModel):
    """Top-level response payload consumed by API, UI, and Excel workbook exporter."""

    ticker: str
    company_name: str
    generated_at: datetime
    financials: CompanyFinancials
    market: MarketSnapshot
    ev_bridge: EVBridge
    dcf: DCFOutput
    comps: CompsOutput
    lbo: LBOOutput
    monte_carlo: MonteCarloOutput
    capital_efficiency: CapitalEfficiencyMetrics
    active_scenario: str = "base"
    scenarios: list[ScenarioCaseSummary] = Field(default_factory=list)
    football_field: list[FootballFieldRange]
    audit_log: list[AuditEntry] = Field(default_factory=list)
    policy_notes: list[str] = Field(default_factory=list)

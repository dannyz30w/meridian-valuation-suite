export type SourceType =
  | 'SEC_XBRL'
  | 'SEC_COMPOSITE'
  | 'LTM_COMPUTED'
  | 'DERIVED'
  | 'MARKET_DATA'
  | 'FALLBACK'
  | 'MISSING';

export type Severity = 'INFO' | 'WARNING' | 'ERROR';

export interface FilingRef {
  tag: string;
  taxonomy: string;
  form: string;
  filed: string;
  accn: string;
  start: string | null;
  end: string;
  raw_value: number;
  unit: string;
  sec_url: string;
}

export interface CellValue {
  value: number | null;
  unit: string;
  source_type: SourceType;
  concept_label: string;
  formula_note: string | null;
  filings: FilingRef[];
}

export interface AuditEntry {
  severity: Severity;
  category: string;
  line_item: string | null;
  period: string | null;
  message: string;
  policy_applied: string | null;
}

export interface PeriodMeta {
  label: string;
  period_end: string;
  period_start: string | null;
  is_ltm: boolean;
  fiscal_year: number | null;
  duration_days: number | null;
  primary_form: string;
}

export interface CompanyFinancials {
  ticker: string;
  cik: string;
  company_name: string;
  sic: string | null;
  sic_description: string | null;
  sector_warning: string | null;
  periods: PeriodMeta[];
  income_statement: Record<string, Record<string, CellValue>>;
  balance_sheet: Record<string, Record<string, CellValue>>;
  cash_flow: Record<string, Record<string, CellValue>>;
  latest_diluted_shares: CellValue;
  latest_basic_shares: CellValue | null;
  audit_log: AuditEntry[];
}

export interface MarketSnapshot {
  ticker: string;
  price: number;
  price_timestamp: string;
  price_source: string;
  market_shares_m: number | null;
  yahoo_beta: number | null;
  ols_beta: number | null;
  ols_r_squared: number | null;
  ols_observations: number | null;
  beta_used: number;
  beta_source: string;
  risk_free_rate: number;
  risk_free_source: string;
  risk_free_date: string | null;
  sector: string | null;
  industry: string | null;
  currency: string;
  ntm_revenue_m?: number | null;
  forward_eps?: number | null;
  forward_pe?: number | null;
  consensus_source?: string | null;
}

export interface EVBridge {
  share_price: number;
  diluted_shares_m: number;
  market_cap: number;
  include_operating_leases: boolean;
  total_debt_excl_leases: number;
  operating_leases_total: number;
  total_debt_used: number;
  preferred_stock: number;
  minority_interest: number;
  cash_and_st_investments: number;
  net_debt: number;
  enterprise_value: number;
  ltm_ev_revenue: number | null;
  ltm_ev_ebitda: number | null;
  ltm_ev_ebit: number | null;
  ltm_pe: number | null;
}

export interface WACCOutput {
  risk_free_rate: number;
  equity_risk_premium: number;
  beta: number;
  cost_of_equity: number;
  pretax_cost_of_debt: number;
  tax_rate: number;
  after_tax_cost_of_debt: number;
  equity_value_m: number;
  debt_value_m: number;
  preferred_value_m: number;
  total_capital_m: number;
  equity_weight: number;
  debt_weight: number;
  preferred_weight: number;
  wacc: number;
}

export interface DCFAssumptions {
  revenue_growth: number[];
  ebit_margin: number[];
  tax_rate: number;
  da_pct_rev: number;
  capex_pct_rev: number;
  nwc_pct_rev: number;
  mid_year_convention: boolean;
  include_operating_leases: boolean;
  risk_free_rate: number;
  equity_risk_premium: number;
  beta: number;
  pretax_cost_of_debt: number;
  terminal_growth_rate: number;
  exit_ebitda_multiple: number;
}

export interface DCFYearProjection {
  year_index: number;
  label: string;
  revenue_growth: number;
  revenue: number;
  ebit_margin: number;
  ebit: number;
  taxes: number;
  nopat: number;
  da: number;
  capex: number;
  nwc: number;
  change_in_nwc: number;
  ufcf: number;
  ebitda: number;
  discount_period: number;
  discount_factor: number;
  pv_ufcf: number;
}

export interface TerminalValuationResult {
  method: string;
  label: string;
  terminal_value: number;
  pv_terminal_value: number;
  pv_explicit_ufcf: number;
  implied_enterprise_value: number;
  tv_pct_of_ev: number;
  less_total_debt: number;
  less_preferred: number;
  less_minority_interest: number;
  plus_cash_and_st_inv: number;
  implied_equity_value: number;
  diluted_shares_m: number;
  implied_share_price: number;
  upside_downside_pct: number;
  implied_exit_ebitda_multiple: number | null;
  implied_perpetuity_growth: number | null;
}

export interface SensitivityGrid {
  title: string;
  row_label: string;
  col_label: string;
  row_values: number[];
  col_values: number[];
  values: (number | null)[][];
  center_row: number;
  center_col: number;
}

export interface DCFOutput {
  assumptions: DCFAssumptions;
  default_assumptions: DCFAssumptions;
  base_ltm_revenue: number;
  base_ltm_ebit: number;
  base_ltm_ebitda: number;
  base_ltm_nwc: number;
  wacc: WACCOutput;
  projections: DCFYearProjection[];
  sum_pv_ufcf: number;
  perpetuity_growth_result: TerminalValuationResult;
  exit_multiple_result: TerminalValuationResult;
  sensitivity_wacc_vs_g: SensitivityGrid;
  sensitivity_wacc_vs_multiple: SensitivityGrid;
}

export interface PeerCompanyMetrics {
  ticker: string;
  company_name: string;
  is_target: boolean;
  period_label: string;
  share_price: number;
  diluted_shares_m: number;
  market_cap: number;
  total_debt: number;
  preferred_stock: number;
  minority_interest: number;
  cash_and_st_investments: number;
  net_debt: number;
  enterprise_value: number;
  ltm_revenue: number | null;
  ltm_ebitda: number | null;
  ltm_ebit: number | null;
  ltm_net_income: number | null;
  ebitda_margin: number | null;
  ev_revenue: number | null;
  ev_ebitda: number | null;
  ev_ebit: number | null;
  pe: number | null;
  warning_count: number;
}

export interface MultipleSummaryStats {
  count: number;
  p25: number | null;
  median: number | null;
  mean: number | null;
  p75: number | null;
}

export interface CompsImpliedRange {
  metric: string;
  label: string;
  target_metric_value: number | null;
  low_multiple: number | null;
  mid_multiple: number | null;
  high_multiple: number | null;
  low_ev: number | null;
  mid_ev: number | null;
  high_ev: number | null;
  low_share_price: number | null;
  mid_share_price: number | null;
  high_share_price: number | null;
}

export interface NTMCompanyMetrics {
  ticker: string;
  company_name: string;
  is_target: boolean;
  share_price: number;
  market_cap: number;
  enterprise_value: number;
  ntm_revenue: number | null;
  ntm_ebitda: number | null;
  forward_eps: number | null;
  ntm_ev_revenue: number | null;
  ntm_ev_ebitda: number | null;
  ntm_pe: number | null;
  has_consensus: boolean;
}

export interface NTMCompsData {
  companies: NTMCompanyMetrics[];
  summary_stats: {
    ev_revenue: MultipleSummaryStats;
    ev_ebitda: MultipleSummaryStats;
    pe: MultipleSummaryStats;
  };
  implied_ranges: CompsImpliedRange[];
  coverage_count: number;
  disclaimer: string;
}

export interface CompsOutput {
  target_ticker: string;
  peer_tickers: string[];
  peer_source?: string;
  peer_warning?: string | null;
  include_operating_leases: boolean;
  companies: PeerCompanyMetrics[];
  summary_stats: {
    ev_revenue: MultipleSummaryStats;
    ev_ebitda: MultipleSummaryStats;
    ev_ebit: MultipleSummaryStats;
    pe: MultipleSummaryStats;
  };
  implied_ranges: CompsImpliedRange[];
  failed_peers: Record<string, string>;
  ntm?: NTMCompsData | null;
}

export interface FootballFieldRange {
  methodology: string;
  category: string;
  low: number | null;
  mid: number | null;
  high: number | null;
  detail: string;
}

export interface LBOAssumptions {
  offer_premium_pct: number;
  senior_debt_ebitda: number;
  sub_debt_ebitda: number;
  senior_interest_rate: number;
  sub_interest_rate: number;
  revolver_interest_rate: number;
  mandatory_amort_pct: number;
  cash_sweep_enabled: boolean;
  tx_fee_pct: number;
  fin_fee_pct: number;
  min_cash_pct_rev: number;
  exit_ebitda_multiple: number;
  tax_rate: number;
}

export interface LBOSourcesAndUses {
  offer_share_price: number;
  purchase_equity_value: number;
  refinance_debt_pref_mi: number;
  purchase_enterprise_value: number;
  implied_entry_ev_ebitda: number | null;
  min_cash_required: number;
  transaction_fees: number;
  financing_fees: number;
  total_uses: number;
  target_cash_applied: number;
  senior_debt_raised: number;
  sub_debt_raised: number;
  total_new_debt: number;
  sponsor_equity: number;
  total_sources: number;
  sources_minus_uses: number;
  debt_pct_of_cap: number;
  equity_pct_of_cap: number;
}

export interface LBOYearSchedule {
  year_index: number;
  label: string;
  revenue: number;
  ebit: number;
  da: number;
  ebitda: number;
  capex: number;
  change_in_nwc: number;
  bop_senior_debt: number;
  bop_sub_debt: number;
  bop_revolver: number;
  interest_expense: number;
  ebt: number;
  cash_taxes: number;
  net_income: number;
  cfads: number;
  mandatory_amort: number;
  optional_prepayment: number;
  revolver_draw_paydown: number;
  eop_senior_debt: number;
  eop_sub_debt: number;
  eop_revolver: number;
  eop_total_debt: number;
  eop_cash: number;
  eop_net_debt: number;
  total_leverage: number | null;
  net_leverage: number | null;
  interest_coverage: number | null;
}

export interface LBOValueCreationBridge {
  ebitda_growth_contribution: number;
  multiple_expansion_contribution: number;
  deleveraging_contribution: number;
  total_equity_gain: number;
  bridge_reconciliation_diff: number;
}

export interface LBOAbilityToPay {
  irr_15_price: number | null;
  irr_20_price: number | null;
  irr_25_price: number | null;
}

export interface LBOOutput {
  assumptions: LBOAssumptions;
  default_assumptions: LBOAssumptions;
  sources_and_uses: LBOSourcesAndUses;
  schedule: LBOYearSchedule[];
  exit_ebitda: number;
  exit_enterprise_value: number;
  exit_total_debt: number;
  exit_cash: number;
  exit_sponsor_equity: number;
  mom: number | null;
  irr: number | null;
  value_creation: LBOValueCreationBridge;
  ability_to_pay: LBOAbilityToPay;
  sensitivity_irr: SensitivityGrid;
  sensitivity_mom: SensitivityGrid;
  feasibility_note: string | null;
}

export interface MonteCarloAssumptions {
  iterations: number;
  seed: number;
  valuation_basis: 'blended' | 'perpetuity_growth' | 'exit_multiple';
  revenue_growth_std: number;
  ebit_margin_std: number;
  wacc_std: number;
  terminal_g_std: number;
  exit_multiple_std: number;
  growth_margin_corr: number;
  wacc_g_corr: number;
}

export interface HistogramBin {
  bin_start: number;
  bin_end: number;
  bin_mid: number;
  count: number;
  frequency: number;
  is_above_market: boolean;
}

export interface DriverContribution {
  driver: string;
  correlation: number;
  variance_share: number;
}

export interface MonteCarloOutput {
  assumptions: MonteCarloAssumptions;
  current_share_price: number;
  valid_iterations: number;
  mean: number;
  std_dev: number;
  min_val: number;
  p5: number;
  p10: number;
  p25: number;
  p50_median: number;
  p75: number;
  p90: number;
  p95: number;
  max_val: number;
  prob_above_market: number;
  prob_upside_20pct: number;
  prob_downside_20pct: number;
  var_5pct_price: number;
  cvar_5pct_price: number;
  histogram: HistogramBin[];
  driver_contributions: DriverContribution[];
}

export type ScenarioCaseId = 'bear' | 'base' | 'bull';

export interface CapitalEfficiencyMetrics {
  ltm_nopat: number | null;
  invested_capital: number | null;
  roic: number | null;
  wacc: number;
  roic_wacc_spread: number | null;
  ltm_levered_fcf: number | null;
  ltm_net_income: number | null;
  fcf_to_net_income: number | null;
  y1_ufcf: number;
  y1_ebitda: number;
  ufcf_to_ebitda: number | null;
  ic_note: string | null;
}

export interface ScenarioCaseSummary {
  case: ScenarioCaseId;
  label: string;
  assumptions: DCFAssumptions;
  rev_growth_delta: number;
  ebit_margin_delta: number;
  beta_delta: number;
  terminal_g_delta: number;
  exit_multiple_delta: number;
  wacc: number;
  yr5_revenue: number;
  yr5_ebitda: number;
  pgm_share_price: number;
  exit_share_price: number;
  blended_share_price: number;
  upside_downside_pct: number;
}

export interface ValuationPackage {
  ticker: string;
  company_name: string;
  generated_at: string;
  financials: CompanyFinancials;
  market: MarketSnapshot;
  ev_bridge: EVBridge;
  dcf: DCFOutput;
  comps: CompsOutput;
  lbo: LBOOutput;
  monte_carlo: MonteCarloOutput;
  capital_efficiency: CapitalEfficiencyMetrics;
  active_scenario: ScenarioCaseId;
  scenarios: ScenarioCaseSummary[];
  football_field: FootballFieldRange[];
  audit_log: AuditEntry[];
  policy_notes: string[];
}

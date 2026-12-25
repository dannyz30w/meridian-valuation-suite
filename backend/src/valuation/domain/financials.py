"""Pure domain models for standardized 3-statement financial data (USD Millions)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from valuation.domain.provenance import AuditEntry, CellValue


class PeriodMeta(BaseModel):
    """Metadata describing a fiscal year or LTM column."""

    label: str  # e.g., FY2024, LTM
    period_end: date
    period_start: date | None = None
    is_ltm: bool = False
    fiscal_year: int | None = None
    duration_days: int | None = None
    primary_form: str = "10-K"


class IncomeStatementPeriod(BaseModel):
    """Standardized Income Statement for a single period (USD Millions, shares in Millions)."""

    revenue: CellValue
    cogs: CellValue
    gross_profit: CellValue
    rd_expense: CellValue
    sga_expense: CellValue
    other_opex: CellValue
    ebit: CellValue
    interest_expense: CellValue
    pretax_income: CellValue
    tax_expense: CellValue
    net_income: CellValue
    diluted_shares: CellValue
    da_memo: CellValue
    ebitda_memo: CellValue
    sbc_memo: CellValue


class BalanceSheetPeriod(BaseModel):
    """Standardized Balance Sheet at period end (USD Millions)."""

    cash_and_equivalents: CellValue
    short_term_investments: CellValue
    total_cash_and_st_investments: CellValue
    accounts_receivable: CellValue
    inventory: CellValue
    other_current_assets: CellValue
    total_current_assets: CellValue
    ppe_net: CellValue
    goodwill_and_intangibles: CellValue
    other_noncurrent_assets: CellValue
    total_assets: CellValue
    accounts_payable: CellValue
    accrued_liabilities: CellValue
    short_term_debt: CellValue
    operating_lease_current: CellValue
    other_current_liabilities: CellValue
    total_current_liabilities: CellValue
    long_term_debt: CellValue
    operating_lease_noncurrent: CellValue
    other_noncurrent_liabilities: CellValue
    total_liabilities: CellValue
    preferred_stock: CellValue
    minority_interest: CellValue
    stockholders_equity: CellValue
    total_liabilities_and_equity: CellValue
    operating_nwc: CellValue
    total_debt_excl_leases: CellValue
    total_debt_incl_leases: CellValue
    balance_check_diff: CellValue


class CashFlowPeriod(BaseModel):
    """Standardized Cash Flow Statement for a single period (USD Millions; CapEx positive magnitude)."""

    net_income: CellValue
    da: CellValue
    sbc: CellValue
    change_in_working_capital: CellValue
    other_operating_cf: CellValue
    cfo: CellValue
    capex: CellValue
    levered_fcf: CellValue
    acquisitions_and_other_investing: CellValue
    cfi: CellValue
    debt_issuance_repayment: CellValue
    share_repurchases: CellValue
    dividends_paid: CellValue
    cff: CellValue


class CompanyFinancials(BaseModel):
    """Complete standardized 3-statement dataset with provenance and audit trail."""

    ticker: str
    cik: str
    company_name: str
    sic: str | None = None
    sic_description: str | None = None
    sector_warning: str | None = None
    periods: list[PeriodMeta]
    income_statement: dict[str, IncomeStatementPeriod]
    balance_sheet: dict[str, BalanceSheetPeriod]
    cash_flow: dict[str, CashFlowPeriod]
    latest_diluted_shares: CellValue
    latest_basic_shares: CellValue | None = None
    audit_log: list[AuditEntry] = Field(default_factory=list)

    @property
    def fy_labels(self) -> list[str]:
        return [p.label for p in self.periods if not p.is_ltm]

    @property
    def ltm_label(self) -> str:
        for p in self.periods:
            if p.is_ltm:
                return p.label
        return self.periods[-1].label

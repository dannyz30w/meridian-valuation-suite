"""Ordered US-GAAP / DEI XBRL concept priority maps with anti-double-counting rules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TagSpec:
    """Priority list of XBRL tags representing a single standardized concept."""

    key: str
    label: str
    tags: tuple[str, ...]
    taxonomy: str = "us-gaap"
    unit: str = "USD"
    required: bool = False
    is_instant: bool = False


# Ordered from most specific / modern ASC 606 tag to legacy fallback tags
INCOME_TAGS: dict[str, TagSpec] = {
    "revenue": TagSpec(
        key="revenue",
        label="Total Revenue",
        tags=(
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueGoodsNet",
            "SalesRevenueServicesNet",
        ),
        required=True,
    ),
    "cogs": TagSpec(
        key="cogs",
        label="Cost of Revenue / COGS",
        tags=(
            "CostOfGoodsAndServicesSold",
            "CostOfRevenue",
            "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
            "CostOfGoodsSold",
            "CostOfMerchandiseSold",
        ),
        required=True,
    ),
    "gross_profit": TagSpec(
        key="gross_profit",
        label="Gross Profit",
        tags=("GrossProfit",),
    ),
    "rd_expense": TagSpec(
        key="rd_expense",
        label="Research & Development",
        tags=(
            "ResearchAndDevelopmentExpense",
            "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
        ),
    ),
    "sga_expense": TagSpec(
        key="sga_expense",
        label="Selling, General & Administrative",
        tags=("SellingGeneralAndAdministrativeExpense",),
    ),
    "selling_marketing": TagSpec(
        key="selling_marketing",
        label="Selling & Marketing",
        tags=(
            "SellingAndMarketingExpense",
            "SellingExpense",
        ),
    ),
    "general_admin": TagSpec(
        key="general_admin",
        label="General & Administrative",
        tags=("GeneralAndAdministrativeExpense",),
    ),
    "ebit": TagSpec(
        key="ebit",
        label="Operating Income (EBIT)",
        tags=("OperatingIncomeLoss",),
        required=True,
    ),
    "interest_expense": TagSpec(
        key="interest_expense",
        label="Interest Expense",
        tags=(
            "InterestExpense",
            "InterestExpenseDebt",
            "InterestAndDebtExpense",
            "InterestExpenseNonoperating",
            "InterestIncomeExpenseNonoperatingNet",  # handled carefully if needed
        ),
    ),
    "interest_expense_strict": TagSpec(
        key="interest_expense_strict",
        label="Interest Expense",
        tags=(
            "InterestExpense",
            "InterestExpenseDebt",
            "InterestAndDebtExpense",
            "InterestExpenseNonoperating",
        ),
    ),
    "pretax_income": TagSpec(
        key="pretax_income",
        label="Income Before Taxes (EBT)",
        tags=(
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic",
        ),
        required=True,
    ),
    "tax_expense": TagSpec(
        key="tax_expense",
        label="Income Tax Expense",
        tags=("IncomeTaxExpenseBenefit",),
        required=True,
    ),
    "net_income": TagSpec(
        key="net_income",
        label="Net Income",
        tags=(
            "NetIncomeLoss",
            "ProfitLoss",
            "NetIncomeLossAvailableToCommonStockholdersBasic",
        ),
        required=True,
    ),
    "diluted_shares": TagSpec(
        key="diluted_shares",
        label="Diluted Weighted Avg. Shares",
        tags=(
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfSharesOutstandingDiluted",
        ),
        unit="shares",
        required=True,
    ),
    "basic_shares": TagSpec(
        key="basic_shares",
        label="Basic Weighted Avg. Shares",
        tags=("WeightedAverageNumberOfSharesOutstandingBasic",),
        unit="shares",
    ),
}

CASH_FLOW_TAGS: dict[str, TagSpec] = {
    "net_income": TagSpec(
        key="net_income",
        label="Net Income (CF)",
        tags=("ProfitLoss", "NetIncomeLoss"),
    ),
    "da_combined": TagSpec(
        key="da_combined",
        label="Depreciation & Amortization",
        tags=(
            "DepreciationDepletionAndAmortization",
            "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet",
            "DepreciationAndAmortizationDiscontinuedOperations",
        ),
        required=False,
    ),
    "depreciation": TagSpec(
        key="depreciation",
        label="Depreciation",
        tags=("Depreciation",),
    ),
    "amortization": TagSpec(
        key="amortization",
        label="Amortization of Intangibles",
        tags=("AmortizationOfIntangibleAssets",),
    ),
    "sbc": TagSpec(
        key="sbc",
        label="Stock-Based Compensation",
        tags=(
            "ShareBasedCompensation",
            "AllocatedShareBasedCompensationExpense",
        ),
    ),
    "cfo": TagSpec(
        key="cfo",
        label="Cash from Operations (CFO)",
        tags=(
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ),
        required=True,
    ),
    "capex": TagSpec(
        key="capex",
        label="Capital Expenditures",
        tags=(
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PaymentsToAcquireProductiveAssets",
            "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
            "CapitalExpendituresIncurredButNotYetPaid",
        ),
        required=True,
    ),
    "cfi": TagSpec(
        key="cfi",
        label="Cash from Investing (CFI)",
        tags=(
            "NetCashProvidedByUsedInInvestingActivities",
            "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations",
        ),
    ),
    "cff": TagSpec(
        key="cff",
        label="Cash from Financing (CFF)",
        tags=(
            "NetCashProvidedByUsedInFinancingActivities",
            "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations",
        ),
    ),
    "share_repurchases": TagSpec(
        key="share_repurchases",
        label="Share Repurchases",
        tags=("PaymentsForRepurchaseOfCommonStock",),
    ),
    "dividends_paid": TagSpec(
        key="dividends_paid",
        label="Dividends Paid",
        tags=(
            "PaymentsOfDividends",
            "PaymentsOfDividendsCommonStock",
            "PaymentsOfOrdinaryDividends",
        ),
    ),
    "debt_issuance": TagSpec(
        key="debt_issuance",
        label="Proceeds from Debt Issuance",
        tags=("ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromDebtNetOfIssuanceCosts"),
    ),
    "debt_repayment": TagSpec(
        key="debt_repayment",
        label="Repayments of Debt",
        tags=("RepaymentsOfLongTermDebt", "RepaymentsOfDebt"),
    ),
}

BALANCE_SHEET_TAGS: dict[str, TagSpec] = {
    "cash": TagSpec(
        key="cash",
        label="Cash & Cash Equivalents",
        tags=(
            "CashAndCashEquivalentsAtCarryingValue",
            "CashAndCashEquivalentsAtCarryingValueIncludingDiscontinuedOperations",
            "Cash",
        ),
        is_instant=True,
        required=True,
    ),
    "st_investments": TagSpec(
        key="st_investments",
        label="Short-Term Marketable Securities",
        tags=(
            "MarketableSecuritiesCurrent",
            "ShortTermInvestments",
            "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "OtherShortTermInvestments",
        ),
        is_instant=True,
    ),
    "cash_and_st_combined": TagSpec(
        key="cash_and_st_combined",
        label="Cash, Equivalents & ST Investments",
        tags=("CashCashEquivalentsAndShortTermInvestments",),
        is_instant=True,
    ),
    "accounts_receivable": TagSpec(
        key="accounts_receivable",
        label="Accounts Receivable, Net",
        tags=(
            "AccountsReceivableNetCurrent",
            "ReceivablesNetCurrent",
        ),
        is_instant=True,
    ),
    "inventory": TagSpec(
        key="inventory",
        label="Inventories",
        tags=("InventoryNet", "InventoryFinishedGoodsNetOfReserves"),
        is_instant=True,
    ),
    "total_current_assets": TagSpec(
        key="total_current_assets",
        label="Total Current Assets",
        tags=("AssetsCurrent",),
        is_instant=True,
        required=True,
    ),
    "ppe_net": TagSpec(
        key="ppe_net",
        label="Property, Plant & Equipment, Net",
        tags=("PropertyPlantAndEquipmentNet",),
        is_instant=True,
    ),
    "goodwill": TagSpec(
        key="goodwill",
        label="Goodwill",
        tags=("Goodwill",),
        is_instant=True,
    ),
    "intangibles": TagSpec(
        key="intangibles",
        label="Intangible Assets, Net",
        tags=(
            "IntangibleAssetsNetExcludingGoodwill",
            "FiniteLivedIntangibleAssetsNet",
        ),
        is_instant=True,
    ),
    "total_assets": TagSpec(
        key="total_assets",
        label="Total Assets",
        tags=("Assets",),
        is_instant=True,
        required=True,
    ),
    "accounts_payable": TagSpec(
        key="accounts_payable",
        label="Accounts Payable",
        tags=("AccountsPayableCurrent",),
        is_instant=True,
    ),
    "accrued_liabilities": TagSpec(
        key="accrued_liabilities",
        label="Accrued Liabilities",
        tags=(
            "AccruedLiabilitiesCurrent",
            "EmployeeRelatedLiabilitiesCurrent",
        ),
        is_instant=True,
    ),
    "debt_current_combined": TagSpec(
        key="debt_current_combined",
        label="Short-Term & Current Debt",
        tags=("DebtCurrent",),
        is_instant=True,
    ),
    "short_term_borrowings": TagSpec(
        key="short_term_borrowings",
        label="Short-Term Borrowings",
        tags=("ShortTermBorrowings",),
        is_instant=True,
    ),
    "commercial_paper": TagSpec(
        key="commercial_paper",
        label="Commercial Paper",
        tags=("CommercialPaper",),
        is_instant=True,
    ),
    "lt_debt_current": TagSpec(
        key="lt_debt_current",
        label="Current Portion of Long-Term Debt",
        tags=(
            "LongTermDebtCurrent",
            "LongTermDebtAndCapitalLeaseObligationsCurrent",
            "FinanceLeaseLiabilityCurrent",
        ),
        is_instant=True,
    ),
    "long_term_debt_noncurrent": TagSpec(
        key="long_term_debt_noncurrent",
        label="Long-Term Debt (Noncurrent)",
        tags=(
            "LongTermDebtNoncurrent",
            "LongTermDebtAndCapitalLeaseObligations",
        ),
        is_instant=True,
    ),
    "long_term_debt_total": TagSpec(
        key="long_term_debt_total",
        label="Long-Term Debt (Total)",
        tags=("LongTermDebt",),
        is_instant=True,
    ),
    "operating_lease_current": TagSpec(
        key="operating_lease_current",
        label="Operating Lease Liability (Current)",
        tags=("OperatingLeaseLiabilityCurrent",),
        is_instant=True,
    ),
    "operating_lease_noncurrent": TagSpec(
        key="operating_lease_noncurrent",
        label="Operating Lease Liability (Noncurrent)",
        tags=("OperatingLeaseLiabilityNoncurrent",),
        is_instant=True,
    ),
    "total_current_liabilities": TagSpec(
        key="total_current_liabilities",
        label="Total Current Liabilities",
        tags=("LiabilitiesCurrent",),
        is_instant=True,
        required=True,
    ),
    "total_liabilities": TagSpec(
        key="total_liabilities",
        label="Total Liabilities",
        tags=("Liabilities",),
        is_instant=True,
    ),
    "preferred_stock": TagSpec(
        key="preferred_stock",
        label="Preferred Stock",
        tags=(
            "PreferredStockValue",
            "TemporaryEquityCarryingAmountAttributableToParent",
        ),
        is_instant=True,
    ),
    "minority_interest": TagSpec(
        key="minority_interest",
        label="Noncontrolling / Minority Interest",
        tags=(
            "MinorityInterest",
            "NoncontrollingInterestInVariableInterestEntity",
        ),
        is_instant=True,
    ),
    "equity_incl_nci": TagSpec(
        key="equity_incl_nci",
        label="Total Equity incl. NCI",
        tags=("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",),
        is_instant=True,
    ),
    "stockholders_equity": TagSpec(
        key="stockholders_equity",
        label="Stockholders' Equity",
        tags=("StockholdersEquity",),
        is_instant=True,
        required=True,
    ),
}

COVER_SHARES_TAGS = TagSpec(
    key="cover_shares",
    label="Common Shares Outstanding (Cover Page)",
    tags=("EntityCommonStockSharesOutstanding",),
    taxonomy="dei",
    unit="shares",
    is_instant=True,
)

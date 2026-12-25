"""Standardizes raw SEC companyfacts JSON into clean 3-statement CompanyFinancials ($M)."""

from __future__ import annotations

from datetime import date
from typing import Any

from valuation.domain.financials import (
    BalanceSheetPeriod,
    CashFlowPeriod,
    CompanyFinancials,
    IncomeStatementPeriod,
    PeriodMeta,
)
from valuation.domain.provenance import AuditEntry, CellValue, FilingRef, Severity, SourceType
from valuation.standardization.period_matcher import (
    RawFact,
    discover_fiscal_years,
    discover_latest_ltm_end,
    extract_tag_facts,
    pick_annual_flow_fact,
    pick_instant_fact,
    pick_latest_standalone_quarter_shares,
    pick_ytd_pair_for_ltm,
)
from valuation.standardization.tag_registry import (
    BALANCE_SHEET_TAGS,
    CASH_FLOW_TAGS,
    COVER_SHARES_TAGS,
    INCOME_TAGS,
    TagSpec,
)

USD_SCALE = 1e6
SHARES_SCALE = 1e6


def _scale_val(raw_val: float, unit: str) -> float:
    return raw_val / (SHARES_SCALE if unit == "shares" else USD_SCALE)


def _cell_unit(spec_unit: str) -> str:
    return "SHARES_M" if spec_unit == "shares" else "USD_M"


def _missing(label: str, unit: str = "USD_M", note: str | None = None) -> CellValue:
    return CellValue(
        value=None,
        unit=unit,
        source_type=SourceType.MISSING,
        concept_label=label,
        formula_note=note or "Not reported in SEC XBRL filings",
        filings=[],
    )


def _zero_optional(label: str, note: str) -> CellValue:
    return CellValue(
        value=0.0,
        unit="USD_M",
        source_type=SourceType.FALLBACK,
        concept_label=label,
        formula_note=note,
        filings=[],
    )


def _derived(
    value: float | None,
    label: str,
    formula_note: str,
    filings: list[FilingRef] | None = None,
    unit: str = "USD_M",
    source_type: SourceType = SourceType.DERIVED,
) -> CellValue:
    return CellValue(
        value=round(value, 4) if value is not None else None,
        unit=unit,
        source_type=source_type if value is not None else SourceType.MISSING,
        concept_label=label,
        formula_note=formula_note,
        filings=filings or [],
    )


def _check_sector_guardrail(sic: str | None, sic_desc: str | None) -> str | None:
    if not sic:
        return None
    try:
        sic_num = int(sic)
    except ValueError:
        return None
    if 6000 <= sic_num <= 6499:
        return (
            f"SIC {sic} ({sic_desc or 'Financials/Banking/Insurance'}): "
            "Unlevered EV/EBITDA and traditional DCF are generally inappropriate for financial "
            "institutions because debt is operating raw material. Use DDM / Residual Income / P/B."
        )
    if sic_num == 6798:
        return (
            f"SIC {sic} ({sic_desc or 'REIT'}): "
            "Real Estate Investment Trusts are typically valued using FFO/AFFO multiples and NAV "
            "rather than standard corporate EV/EBITDA DCF."
        )
    return None


class FinancialNormalizer:
    """Transforms SEC EDGAR companyfacts into standardized, provenance-tagged 3-statement data."""

    def normalize(
        self,
        ticker: str,
        cik: str,
        company_name: str,
        company_facts: dict[str, Any],
        submissions: dict[str, Any] | None = None,
        url_index: dict[str, str] | None = None,
        max_years: int = 5,
    ) -> CompanyFinancials:
        audit_log: list[AuditEntry] = []
        urls = url_index or {}
        cik10 = str(cik).zfill(10)

        sic: str | None = None
        sic_desc: str | None = None
        if submissions:
            raw_sic = submissions.get("sic")
            sic = str(raw_sic).zfill(4) if raw_sic else None
            sic_desc = submissions.get("sicDescription") or None
            if submissions.get("name"):
                company_name = str(submissions["name"]).strip()

        sector_warning = _check_sector_guardrail(sic, sic_desc)
        if sector_warning:
            audit_log.append(
                AuditEntry(
                    severity=Severity.WARNING,
                    category="SECTOR_METHODOLOGY",
                    message=sector_warning,
                    policy_applied="Methodology guardrail warning",
                )
            )

        # Cache extracted tag facts per (taxonomy, tag, unit)
        fact_cache: dict[tuple[str, str, str], list[RawFact]] = {}

        def get_facts(tag: str, taxonomy: str = "us-gaap", unit: str = "USD") -> list[RawFact]:
            k = (taxonomy, tag, unit)
            if k not in fact_cache:
                fact_cache[k] = extract_tag_facts(company_facts, tag, taxonomy=taxonomy, unit=unit)
            return fact_cache[k]

        def resolve_annual_flow(spec: TagSpec, fy_end: date, period_label: str) -> CellValue:
            for idx, tag in enumerate(spec.tags):
                facts = get_facts(tag, taxonomy=spec.taxonomy, unit=spec.unit)
                match = pick_annual_flow_fact(facts, fy_end)
                if match is not None:
                    scaled = _scale_val(match.val, spec.unit)
                    if idx > 0 and spec.required:
                        audit_log.append(
                            AuditEntry(
                                severity=Severity.INFO,
                                category="XBRL_FALLBACK",
                                line_item=spec.label,
                                period=period_label,
                                message=f"Used fallback tag '{tag}' (primary '{spec.tags[0]}' absent).",
                            )
                        )
                    return CellValue(
                        value=round(scaled, 4),
                        unit=_cell_unit(spec.unit),
                        source_type=SourceType.SEC_XBRL,
                        concept_label=spec.label,
                        formula_note=f"Reported in {match.form} filed {match.filed.isoformat()}",
                        filings=[match.to_filing_ref(cik10, urls)],
                    )
            if spec.required:
                audit_log.append(
                    AuditEntry(
                        severity=Severity.WARNING,
                        category="MISSING_TAG",
                        line_item=spec.label,
                        period=period_label,
                        message=f"Missing required US-GAAP concept for {spec.label}. Tried: {', '.join(spec.tags)}.",
                    )
                )
            return _missing(spec.label, unit=_cell_unit(spec.unit))

        def resolve_instant(spec: TagSpec, target_end: date, period_label: str, prefer_10k: bool) -> CellValue:
            for idx, tag in enumerate(spec.tags):
                facts = get_facts(tag, taxonomy=spec.taxonomy, unit=spec.unit)
                match = pick_instant_fact(facts, target_end, prefer_10k=prefer_10k)
                if match is not None:
                    scaled = _scale_val(match.val, spec.unit)
                    if idx > 0 and spec.required:
                        audit_log.append(
                            AuditEntry(
                                severity=Severity.INFO,
                                category="XBRL_FALLBACK",
                                line_item=spec.label,
                                period=period_label,
                                message=f"Used fallback instant tag '{tag}'.",
                            )
                        )
                    return CellValue(
                        value=round(scaled, 4),
                        unit=_cell_unit(spec.unit),
                        source_type=SourceType.SEC_XBRL,
                        concept_label=spec.label,
                        formula_note=f"Instant as of {match.end.isoformat()} ({match.form} filed {match.filed.isoformat()})",
                        filings=[match.to_filing_ref(cik10, urls)],
                    )
            if spec.required:
                audit_log.append(
                    AuditEntry(
                        severity=Severity.WARNING,
                        category="MISSING_TAG",
                        line_item=spec.label,
                        period=period_label,
                        message=f"Missing required BS instant tag for {spec.label}. Tried: {', '.join(spec.tags)}.",
                    )
                )
            return _missing(spec.label, unit=_cell_unit(spec.unit))

        def resolve_ltm_flow(
            spec: TagSpec,
            latest_fy_label: str,
            latest_fy_end: date,
            ltm_end: date,
            fy_cell: CellValue,
        ) -> CellValue:
            # Prefer a single consistent tag across FY + Current YTD + Prior YTD
            for tag in spec.tags:
                facts = get_facts(tag, taxonomy=spec.taxonomy, unit=spec.unit)
                fy_fact = pick_annual_flow_fact(facts, latest_fy_end)
                pair = pick_ytd_pair_for_ltm(facts, latest_fy_end, ltm_end)
                if fy_fact is not None and pair is not None:
                    curr_ytd, prior_ytd = pair
                    ltm_raw = fy_fact.val + curr_ytd.val - prior_ytd.val
                    scaled = _scale_val(ltm_raw, spec.unit)
                    fy_m = _scale_val(fy_fact.val, spec.unit)
                    c_m = _scale_val(curr_ytd.val, spec.unit)
                    p_m = _scale_val(prior_ytd.val, spec.unit)
                    return CellValue(
                        value=round(scaled, 4),
                        unit=_cell_unit(spec.unit),
                        source_type=SourceType.LTM_COMPUTED,
                        concept_label=spec.label,
                        formula_note=(
                            f"LTM = {latest_fy_label} ({fy_m:,.1f}) + YTD {curr_ytd.end} ({c_m:,.1f}) "
                            f"- Prior YTD {prior_ytd.end} ({p_m:,.1f})"
                        ),
                        filings=[
                            fy_fact.to_filing_ref(cik10, urls),
                            curr_ytd.to_filing_ref(cik10, urls),
                            prior_ytd.to_filing_ref(cik10, urls),
                        ],
                    )
            # If YTD missing, fall back transparently to latest FY with explicit WARNING
            if fy_cell.value is not None:
                if spec.required:
                    audit_log.append(
                        AuditEntry(
                            severity=Severity.WARNING,
                            category="LTM_FALLBACK",
                            line_item=spec.label,
                            period="LTM",
                            message=(
                                f"Cumulative 10-Q YTD pair unavailable for {spec.label}; "
                                f"carried forward {latest_fy_label} annual value."
                            ),
                            policy_applied="Fallback to latest 10-K annual figure",
                        )
                    )
                return CellValue(
                    value=fy_cell.value,
                    unit=fy_cell.unit,
                    source_type=SourceType.FALLBACK,
                    concept_label=spec.label,
                    formula_note=f"Fallback to {latest_fy_label} (10-Q YTD pair unavailable)",
                    filings=list(fy_cell.filings),
                )
            return _missing(spec.label, unit=_cell_unit(spec.unit))

        # 1. Discover canonical fiscal years
        fy_periods = discover_fiscal_years(
            company_facts,
            anchor_tags=INCOME_TAGS["revenue"].tags + INCOME_TAGS["net_income"].tags,
            max_years=max_years,
        )
        if not fy_periods:
            raise ValueError(f"No annual 10-K XBRL revenue/net-income periods found for {ticker} (CIK {cik10}).")

        latest_fy_label, latest_fy_end, _, _ = fy_periods[-1]
        ltm_end = discover_latest_ltm_end(
            company_facts,
            latest_fy_end=latest_fy_end,
            anchor_tags=INCOME_TAGS["revenue"].tags + BALANCE_SHEET_TAGS["total_assets"].tags,
        )

        # Build PeriodMeta list
        periods: list[PeriodMeta] = []
        for label, p_end, p_start, dur in fy_periods:
            periods.append(
                PeriodMeta(
                    label=label,
                    period_end=p_end,
                    period_start=p_start,
                    is_ltm=False,
                    fiscal_year=int(label.replace("FY", "")),
                    duration_days=dur,
                    primary_form="10-K",
                )
            )
        if ltm_end is not None:
            periods.append(
                PeriodMeta(
                    label="LTM",
                    period_end=ltm_end,
                    period_start=None,
                    is_ltm=True,
                    fiscal_year=None,
                    duration_days=365,
                    primary_form="10-K+10-Q",
                )
            )
        else:
            audit_log.append(
                AuditEntry(
                    severity=Severity.INFO,
                    category="LTM_EQUALS_FY",
                    period="LTM",
                    message=(
                        f"No 10-Q newer than {latest_fy_label} ({latest_fy_end.isoformat()}) found; "
                        f"LTM column mirrors {latest_fy_label}."
                    ),
                )
            )

        income_stmt: dict[str, IncomeStatementPeriod] = {}
        balance_sheet: dict[str, BalanceSheetPeriod] = {}
        cash_flow: dict[str, CashFlowPeriod] = {}

        # Helper to build one period's 3 statements
        def build_period_statements(pmeta: PeriodMeta) -> tuple[IncomeStatementPeriod, BalanceSheetPeriod, CashFlowPeriod]:
            lbl = pmeta.label
            is_ltm = pmeta.is_ltm
            p_end = pmeta.period_end

            def flow_cell(spec: TagSpec, fy_ref: CellValue | None = None) -> CellValue:
                if not is_ltm:
                    return resolve_annual_flow(spec, p_end, lbl)
                assert fy_ref is not None
                return resolve_ltm_flow(spec, latest_fy_label, latest_fy_end, p_end, fy_ref)

            prev_is = income_stmt.get(latest_fy_label) if is_ltm else None
            prev_cf = cash_flow.get(latest_fy_label) if is_ltm else None

            # --- CASH FLOW FIRST (so D&A and SBC memos can feed Income Statement) ---
            cf_ni = flow_cell(CASH_FLOW_TAGS["net_income"], prev_cf.net_income if prev_cf else None)

            # D&A: combined tag first; fallback to Depreciation + Amortization ONLY when combined absent
            da = flow_cell(CASH_FLOW_TAGS["da_combined"], prev_cf.da if prev_cf else None)
            if da.value is None or da.source_type == SourceType.FALLBACK:
                dep_spec = CASH_FLOW_TAGS["depreciation"]
                amo_spec = CASH_FLOW_TAGS["amortization"]
                if not is_ltm:
                    dep_c = resolve_annual_flow(dep_spec, p_end, lbl)
                    amo_c = resolve_annual_flow(amo_spec, p_end, lbl)
                else:
                    dep_fy = resolve_annual_flow(dep_spec, latest_fy_end, latest_fy_label)
                    amo_fy = resolve_annual_flow(amo_spec, latest_fy_end, latest_fy_label)
                    dep_c = resolve_ltm_flow(dep_spec, latest_fy_label, latest_fy_end, p_end, dep_fy)
                    amo_c = resolve_ltm_flow(amo_spec, latest_fy_label, latest_fy_end, p_end, amo_fy)
                if dep_c.value is not None or amo_c.value is not None:
                    # Only prefer composite over FALLBACK if composite is actually LTM-stitched or da was None
                    if da.value is None or dep_c.source_type == SourceType.LTM_COMPUTED or amo_c.source_type == SourceType.LTM_COMPUTED:
                        total_da = (dep_c.value or 0.0) + (amo_c.value or 0.0)
                        da = _derived(
                            total_da,
                            "Depreciation & Amortization",
                            "Composite: Depreciation + Amortization of Intangibles",
                            filings=dep_c.filings + amo_c.filings,
                            source_type=SourceType.SEC_COMPOSITE,
                        )
                        audit_log.append(
                            AuditEntry(
                                severity=Severity.INFO,
                                category="XBRL_COMPOSITE",
                                line_item="Depreciation & Amortization",
                                period=lbl,
                                message="Combined D&A tag absent; summed Depreciation + AmortizationOfIntangibleAssets.",
                            )
                        )
            if da.value is None:
                audit_log.append(
                    AuditEntry(
                        severity=Severity.WARNING,
                        category="MISSING_TAG",
                        line_item="Depreciation & Amortization",
                        period=lbl,
                        message="Missing both combined D&A and Depreciation/Amortization tags.",
                    )
                )

            sbc = flow_cell(CASH_FLOW_TAGS["sbc"], prev_cf.sbc if prev_cf else None)
            cfo = flow_cell(CASH_FLOW_TAGS["cfo"], prev_cf.cfo if prev_cf else None)
            raw_capex = flow_cell(CASH_FLOW_TAGS["capex"], prev_cf.capex if prev_cf else None)
            capex = CellValue(
                value=round(abs(raw_capex.value), 4) if raw_capex.value is not None else None,
                unit="USD_M",
                source_type=raw_capex.source_type,
                concept_label="Capital Expenditures",
                formula_note=(
                    f"{raw_capex.formula_note} (stored as positive outflow magnitude)"
                    if raw_capex.formula_note
                    else "Stored as positive outflow magnitude"
                ),
                filings=raw_capex.filings,
            )
            cfi = flow_cell(CASH_FLOW_TAGS["cfi"], prev_cf.cfi if prev_cf else None)
            cff = flow_cell(CASH_FLOW_TAGS["cff"], prev_cf.cff if prev_cf else None)
            buybacks = flow_cell(
                CASH_FLOW_TAGS["share_repurchases"],
                prev_cf.share_repurchases if prev_cf else None,
            )
            dividends = flow_cell(
                CASH_FLOW_TAGS["dividends_paid"],
                prev_cf.dividends_paid if prev_cf else None,
            )

            # Debt issuance/repayment composite
            d_iss = flow_cell(CASH_FLOW_TAGS["debt_issuance"], _missing("Debt Issuance"))
            d_rep = flow_cell(CASH_FLOW_TAGS["debt_repayment"], _missing("Debt Repayment"))
            if d_iss.value is not None or d_rep.value is not None:
                net_d_cf = (d_iss.value or 0.0) - abs(d_rep.value or 0.0)
                debt_cf = _derived(
                    net_d_cf,
                    "Net Debt Issuance / (Repayment)",
                    "Proceeds from Debt - Repayments of Debt",
                    filings=d_iss.filings + d_rep.filings,
                    source_type=SourceType.SEC_COMPOSITE,
                )
            else:
                debt_cf = _missing("Net Debt Issuance / (Repayment)")

            # Derived CF lines
            if cfo.value is not None and capex.value is not None:
                lfcf = _derived(
                    cfo.value - capex.value,
                    "Levered Free Cash Flow (CFO - CapEx)",
                    "Derived: Cash from Operations - Capital Expenditures",
                    filings=cfo.filings + capex.filings,
                )
            else:
                lfcf = _missing("Levered Free Cash Flow (CFO - CapEx)")

            other_op_cf = _missing("Other Operating Cash Flow")
            if cfo.value is not None and cf_ni.value is not None and da.value is not None:
                rem = cfo.value - cf_ni.value - da.value - (sbc.value or 0.0)
                other_op_cf = _derived(
                    rem,
                    "Working Capital & Other Non-Cash",
                    "Derived residual: CFO - Net Income - D&A - SBC",
                )

            acq_other_inv = _missing("Acquisitions & Other Investing")
            if cfi.value is not None and capex.value is not None:
                acq_other_inv = _derived(
                    cfi.value + capex.value,
                    "Acquisitions & Other Investing",
                    "Derived residual: CFI + CapEx",
                )

            cf_obj = CashFlowPeriod(
                net_income=cf_ni,
                da=da,
                sbc=sbc,
                change_in_working_capital=_missing(
                    "Change in Working Capital (CF)",
                    note="Operating NWC change computed directly from Balance Sheet in DCF",
                ),
                other_operating_cf=other_op_cf,
                cfo=cfo,
                capex=capex,
                levered_fcf=lfcf,
                acquisitions_and_other_investing=acq_other_inv,
                cfi=cfi,
                debt_issuance_repayment=debt_cf,
                share_repurchases=CellValue(
                    value=round(abs(buybacks.value), 4) if buybacks.value is not None else None,
                    unit="USD_M",
                    source_type=buybacks.source_type,
                    concept_label="Share Repurchases",
                    formula_note=buybacks.formula_note,
                    filings=buybacks.filings,
                ),
                dividends_paid=CellValue(
                    value=round(abs(dividends.value), 4) if dividends.value is not None else None,
                    unit="USD_M",
                    source_type=dividends.source_type,
                    concept_label="Dividends Paid",
                    formula_note=dividends.formula_note,
                    filings=dividends.filings,
                ),
                cff=cff,
            )

            # --- INCOME STATEMENT ---
            revenue = flow_cell(INCOME_TAGS["revenue"], prev_is.revenue if prev_is else None)
            cogs = flow_cell(INCOME_TAGS["cogs"], prev_is.cogs if prev_is else None)
            gp = flow_cell(INCOME_TAGS["gross_profit"], prev_is.gross_profit if prev_is else None)
            if gp.value is None and revenue.value is not None and cogs.value is not None:
                gp = _derived(
                    revenue.value - cogs.value,
                    "Gross Profit",
                    "Derived: Total Revenue - COGS",
                    filings=revenue.filings + cogs.filings,
                )

            rd = flow_cell(INCOME_TAGS["rd_expense"], prev_is.rd_expense if prev_is else None)

            # SG&A: combined tag first; else composite S&M + G&A (handles MSFT cleanly!)
            sga = flow_cell(INCOME_TAGS["sga_expense"], prev_is.sga_expense if prev_is else None)
            if sga.value is None:
                sm_spec = INCOME_TAGS["selling_marketing"]
                ga_spec = INCOME_TAGS["general_admin"]
                if not is_ltm:
                    sm_c = resolve_annual_flow(sm_spec, p_end, lbl)
                    ga_c = resolve_annual_flow(ga_spec, p_end, lbl)
                else:
                    sm_fy = resolve_annual_flow(sm_spec, latest_fy_end, latest_fy_label)
                    ga_fy = resolve_annual_flow(ga_spec, latest_fy_end, latest_fy_label)
                    sm_c = resolve_ltm_flow(sm_spec, latest_fy_label, latest_fy_end, p_end, sm_fy)
                    ga_c = resolve_ltm_flow(ga_spec, latest_fy_label, latest_fy_end, p_end, ga_fy)
                if sm_c.value is not None or ga_c.value is not None:
                    sga = _derived(
                        (sm_c.value or 0.0) + (ga_c.value or 0.0),
                        "Selling, General & Administrative",
                        "Composite: Selling & Marketing + General & Administrative",
                        filings=sm_c.filings + ga_c.filings,
                        source_type=SourceType.SEC_COMPOSITE,
                    )
                    audit_log.append(
                        AuditEntry(
                            severity=Severity.INFO,
                            category="XBRL_COMPOSITE",
                            line_item="SG&A",
                            period=lbl,
                            message="Combined SG&A absent; summed SellingAndMarketingExpense + GeneralAndAdministrativeExpense.",
                        )
                    )

            ebit = flow_cell(INCOME_TAGS["ebit"], prev_is.ebit if prev_is else None)

            other_opex = _missing("Other Operating Expense / (Income)")
            if revenue.value is not None and cogs.value is not None and ebit.value is not None:
                calc_gp = revenue.value - cogs.value
                calc_other = calc_gp - (rd.value or 0.0) - (sga.value or 0.0) - ebit.value
                if abs(calc_other) > 0.05:
                    other_opex = _derived(
                        calc_other,
                        "Other Operating Expense / (Income)",
                        "Derived bridge plug: (Revenue - COGS) - R&D - SG&A - SEC EBIT",
                    )
                else:
                    other_opex = _derived(0.0, "Other Operating Expense / (Income)", "Zero variance")
            elif gp.value is not None and ebit.value is not None:
                calc_other = gp.value - (rd.value or 0.0) - (sga.value or 0.0) - ebit.value
                if abs(calc_other) > 0.05:
                    other_opex = _derived(
                        calc_other,
                        "Other Operating Expense / (Income)",
                        "Derived plug: Gross Profit - R&D - SG&A - EBIT",
                    )
                else:
                    other_opex = _derived(0.0, "Other Operating Expense / (Income)", "Zero variance")

            interest_raw = flow_cell(
                INCOME_TAGS["interest_expense_strict"],
                prev_is.interest_expense if prev_is else None,
            )
            interest_exp = CellValue(
                value=round(abs(interest_raw.value), 4) if interest_raw.value is not None else None,
                unit="USD_M",
                source_type=interest_raw.source_type,
                concept_label="Interest Expense",
                formula_note=interest_raw.formula_note,
                filings=interest_raw.filings,
            )
            ebt = flow_cell(INCOME_TAGS["pretax_income"], prev_is.pretax_income if prev_is else None)
            tax = flow_cell(INCOME_TAGS["tax_expense"], prev_is.tax_expense if prev_is else None)
            ni = flow_cell(INCOME_TAGS["net_income"], prev_is.net_income if prev_is else None)

            # Diluted shares: for LTM prefer latest standalone quarter (reflects recent buybacks!)
            if is_ltm:
                dil_facts = []
                for tag in INCOME_TAGS["diluted_shares"].tags:
                    dil_facts = get_facts(tag, unit="shares")
                    if dil_facts:
                        break
                q_match = pick_latest_standalone_quarter_shares(dil_facts, p_end) if dil_facts else None
                if q_match is not None:
                    dil_shares = CellValue(
                        value=round(q_match.val / SHARES_SCALE, 4),
                        unit="SHARES_M",
                        source_type=SourceType.SEC_XBRL,
                        concept_label="Diluted Shares (Latest Quarter)",
                        formula_note=(
                            f"Latest standalone quarter ({q_match.start} to {q_match.end}, "
                            f"{q_match.form} filed {q_match.filed.isoformat()})"
                        ),
                        filings=[q_match.to_filing_ref(cik10, urls)],
                    )
                else:
                    dil_shares = (
                        prev_is.diluted_shares
                        if prev_is and prev_is.diluted_shares.value is not None
                        else _missing("Diluted Weighted Avg. Shares", unit="SHARES_M")
                    )
            else:
                dil_shares = resolve_annual_flow(INCOME_TAGS["diluted_shares"], p_end, lbl)
                if dil_shares.value is None:
                    basic_fallback = resolve_annual_flow(INCOME_TAGS["basic_shares"], p_end, lbl)
                    if basic_fallback.value is not None:
                        dil_shares = basic_fallback
                        audit_log.append(
                            AuditEntry(
                                severity=Severity.WARNING,
                                category="SHARE_FALLBACK",
                                line_item="Diluted Shares",
                                period=lbl,
                                message="Diluted WASO unavailable; fell back to Basic WASO.",
                            )
                        )

            ebitda_memo = (
                _derived(
                    ebit.value + da.value,
                    "EBITDA (EBIT + D&A)",
                    "Derived: Operating Income (EBIT) + Cash Flow D&A (GAAP basis, no SBC add-back)",
                    filings=ebit.filings + da.filings,
                )
                if ebit.value is not None and da.value is not None
                else _missing("EBITDA (EBIT + D&A)")
            )

            is_obj = IncomeStatementPeriod(
                revenue=revenue,
                cogs=cogs,
                gross_profit=gp,
                rd_expense=rd,
                sga_expense=sga,
                other_opex=other_opex,
                ebit=ebit,
                interest_expense=interest_exp,
                pretax_income=ebt,
                tax_expense=tax,
                net_income=ni,
                diluted_shares=dil_shares,
                da_memo=da,
                ebitda_memo=ebitda_memo,
                sbc_memo=sbc,
            )

            # --- BALANCE SHEET (instant as of period_end) ---
            prefer_10k = not is_ltm
            cash = resolve_instant(BALANCE_SHEET_TAGS["cash"], p_end, lbl, prefer_10k)
            st_inv = resolve_instant(BALANCE_SHEET_TAGS["st_investments"], p_end, lbl, prefer_10k)
            cash_st_comb = resolve_instant(
                BALANCE_SHEET_TAGS["cash_and_st_combined"], p_end, lbl, prefer_10k
            )

            # Anti-double-counting for Cash & Short-Term Marketable Securities
            if cash.value is not None and st_inv.value is not None:
                total_cash_st = _derived(
                    cash.value + st_inv.value,
                    "Total Cash & ST Investments",
                    "Cash & Equivalents + Short-Term Marketable Securities",
                    filings=cash.filings + st_inv.filings,
                    source_type=SourceType.SEC_COMPOSITE,
                )
            elif cash_st_comb.value is not None and cash.value is not None and st_inv.value is None:
                derived_st = max(0.0, cash_st_comb.value - cash.value)
                st_inv = _derived(
                    derived_st,
                    "Short-Term Marketable Securities",
                    "Derived: CashCashEquivalentsAndShortTermInvestments - CashAndCashEquivalents",
                    filings=cash_st_comb.filings + cash.filings,
                )
                total_cash_st = cash_st_comb
            elif cash_st_comb.value is not None and cash.value is None:
                cash = cash_st_comb
                total_cash_st = cash_st_comb
            elif cash.value is not None:
                total_cash_st = _derived(
                    cash.value,
                    "Total Cash & ST Investments",
                    "Cash & Equivalents (no separate ST marketable securities reported)",
                    filings=cash.filings,
                )
            else:
                total_cash_st = _missing("Total Cash & ST Investments")

            ar = resolve_instant(BALANCE_SHEET_TAGS["accounts_receivable"], p_end, lbl, prefer_10k)
            inv = resolve_instant(BALANCE_SHEET_TAGS["inventory"], p_end, lbl, prefer_10k)
            tca = resolve_instant(BALANCE_SHEET_TAGS["total_current_assets"], p_end, lbl, prefer_10k)
            other_ca = (
                _derived(
                    tca.value - (total_cash_st.value or 0.0) - (ar.value or 0.0) - (inv.value or 0.0),
                    "Other Current Assets",
                    "Derived residual: Total Current Assets - Cash & ST Inv - AR - Inventory",
                )
                if tca.value is not None
                else _missing("Other Current Assets")
            )

            ppe = resolve_instant(BALANCE_SHEET_TAGS["ppe_net"], p_end, lbl, prefer_10k)
            gw = resolve_instant(BALANCE_SHEET_TAGS["goodwill"], p_end, lbl, prefer_10k)
            intang = resolve_instant(BALANCE_SHEET_TAGS["intangibles"], p_end, lbl, prefer_10k)
            if gw.value is not None or intang.value is not None:
                gw_intang = _derived(
                    (gw.value or 0.0) + (intang.value or 0.0),
                    "Goodwill & Intangibles",
                    "Goodwill + Intangible Assets, Net",
                    filings=gw.filings + intang.filings,
                    source_type=SourceType.SEC_COMPOSITE,
                )
            else:
                gw_intang = _missing("Goodwill & Intangibles")

            ta = resolve_instant(BALANCE_SHEET_TAGS["total_assets"], p_end, lbl, prefer_10k)
            other_nca = (
                _derived(
                    ta.value - (tca.value or 0.0) - (ppe.value or 0.0) - (gw_intang.value or 0.0),
                    "Other Non-Current Assets",
                    "Derived residual: Total Assets - Total CA - PP&E - Goodwill & Intangibles",
                )
                if ta.value is not None and tca.value is not None
                else _missing("Other Non-Current Assets")
            )

            ap = resolve_instant(BALANCE_SHEET_TAGS["accounts_payable"], p_end, lbl, prefer_10k)
            accrued = resolve_instant(BALANCE_SHEET_TAGS["accrued_liabilities"], p_end, lbl, prefer_10k)

            # Short-Term Debt (anti-double-count)
            d_curr = resolve_instant(BALANCE_SHEET_TAGS["debt_current_combined"], p_end, lbl, prefer_10k)
            cp = resolve_instant(BALANCE_SHEET_TAGS["commercial_paper"], p_end, lbl, prefer_10k)
            stb = resolve_instant(BALANCE_SHEET_TAGS["short_term_borrowings"], p_end, lbl, prefer_10k)
            lt_curr = resolve_instant(BALANCE_SHEET_TAGS["lt_debt_current"], p_end, lbl, prefer_10k)
            if d_curr.value is not None:
                st_debt = d_curr
            else:
                parts: list[CellValue] = []
                # Avoid double-counting ShortTermBorrowings == CommercialPaper
                if cp.value is not None:
                    parts.append(cp)
                    if stb.value is not None and abs(stb.value - cp.value) > 1.0:
                        parts.append(stb)
                elif stb.value is not None:
                    parts.append(stb)
                if lt_curr.value is not None:
                    parts.append(lt_curr)
                if parts:
                    st_debt = _derived(
                        sum(p.value or 0.0 for p in parts),
                        "Short-Term & Current Debt",
                        "Composite: " + " + ".join(p.concept_label for p in parts),
                        filings=[f for p in parts for f in p.filings],
                        source_type=SourceType.SEC_COMPOSITE,
                    )
                else:
                    st_debt = _zero_optional(
                        "Short-Term & Current Debt",
                        "No current debt / commercial paper reported; defaulted to $0.0M.",
                    )
                    if is_ltm:
                        audit_log.append(
                            AuditEntry(
                                severity=Severity.INFO,
                                category="DEFAULTED_OPTIONAL",
                                line_item="Short-Term Debt",
                                period=lbl,
                                message="No current debt tags found; treated as $0.0M.",
                            )
                        )

            # Long-Term Debt (anti-double-count)
            lt_nc = resolve_instant(BALANCE_SHEET_TAGS["long_term_debt_noncurrent"], p_end, lbl, prefer_10k)
            lt_tot = resolve_instant(BALANCE_SHEET_TAGS["long_term_debt_total"], p_end, lbl, prefer_10k)
            if lt_nc.value is not None:
                lt_debt = lt_nc
            elif lt_tot.value is not None:
                val_nc = max(0.0, lt_tot.value - (lt_curr.value or 0.0))
                lt_debt = _derived(
                    val_nc,
                    "Long-Term Debt (Noncurrent)",
                    "Derived: LongTermDebt - Current Portion",
                    filings=lt_tot.filings + lt_curr.filings,
                )
            else:
                lt_debt = _zero_optional(
                    "Long-Term Debt (Noncurrent)",
                    "No noncurrent long-term debt reported; defaulted to $0.0M.",
                )

            # Operating Leases (ASC 842 — separate memo, toggleable in EV Bridge)
            op_lease_c = resolve_instant(
                BALANCE_SHEET_TAGS["operating_lease_current"], p_end, lbl, prefer_10k
            )
            op_lease_nc = resolve_instant(
                BALANCE_SHEET_TAGS["operating_lease_noncurrent"], p_end, lbl, prefer_10k
            )

            tcl = resolve_instant(BALANCE_SHEET_TAGS["total_current_liabilities"], p_end, lbl, prefer_10k)
            other_cl = (
                _derived(
                    tcl.value - (ap.value or 0.0) - (accrued.value or 0.0) - (st_debt.value or 0.0),
                    "Other Current Liabilities",
                    "Derived residual: Total Current Liabilities - AP - Accrued - ST Debt",
                )
                if tcl.value is not None
                else _missing("Other Current Liabilities")
            )

            tl = resolve_instant(BALANCE_SHEET_TAGS["total_liabilities"], p_end, lbl, prefer_10k)
            eq = resolve_instant(BALANCE_SHEET_TAGS["stockholders_equity"], p_end, lbl, prefer_10k)
            eq_incl_nci = resolve_instant(BALANCE_SHEET_TAGS["equity_incl_nci"], p_end, lbl, prefer_10k)

            pref = resolve_instant(BALANCE_SHEET_TAGS["preferred_stock"], p_end, lbl, prefer_10k)
            if pref.value is None:
                pref = _zero_optional("Preferred Stock", "Not reported; defaulted to $0.0M.")

            mi = resolve_instant(BALANCE_SHEET_TAGS["minority_interest"], p_end, lbl, prefer_10k)
            if mi.value is None and eq_incl_nci.value is not None and eq.value is not None:
                diff_nci = eq_incl_nci.value - eq.value
                if abs(diff_nci) > 0.1:
                    mi = _derived(
                        diff_nci,
                        "Noncontrolling / Minority Interest",
                        "Derived: Total Equity incl. NCI - Stockholders' Equity",
                        filings=eq_incl_nci.filings + eq.filings,
                    )
            if mi.value is None:
                mi = _zero_optional("Noncontrolling / Minority Interest", "Not reported; defaulted to $0.0M.")

            # Total Liabilities fallback if issuer doesn't tag Liabilities directly (common on AAPL/COST!)
            if tl.value is None and ta.value is not None and eq.value is not None:
                tl = _derived(
                    ta.value - eq.value - (pref.value or 0.0) - (mi.value or 0.0),
                    "Total Liabilities",
                    "Derived: Total Assets - Stockholders' Equity - Preferred - Minority Interest",
                    filings=ta.filings + eq.filings,
                )

            other_ncl = (
                _derived(
                    tl.value - (tcl.value or 0.0) - (lt_debt.value or 0.0),
                    "Other Non-Current Liabilities",
                    "Derived residual: Total Liabilities - Total CL - Long-Term Debt",
                )
                if tl.value is not None and tcl.value is not None
                else _missing("Other Non-Current Liabilities")
            )

            tl_and_eq = (
                _derived(
                    tl.value + (pref.value or 0.0) + (mi.value or 0.0) + eq.value,
                    "Total Liabilities & Equity",
                    "Total Liabilities + Preferred + Minority Interest + Stockholders' Equity",
                )
                if tl.value is not None and eq.value is not None
                else _missing("Total Liabilities & Equity")
            )

            # Accounting Balance Sheet Check
            if ta.value is not None and tl_and_eq.value is not None:
                bal_diff = ta.value - tl_and_eq.value
                bal_check = _derived(
                    bal_diff,
                    "Balance Check (A - L&E)",
                    "Total Assets - Total Liabilities & Equity (target: $0.0M)",
                )
                if abs(bal_diff) > max(1.0, 0.005 * abs(ta.value)):
                    audit_log.append(
                        AuditEntry(
                            severity=Severity.WARNING,
                            category="BALANCE_CHECK",
                            line_item="Balance Sheet",
                            period=lbl,
                            message=(
                                f"Balance sheet check variance of ${bal_diff:,.1f}M "
                                f"({bal_diff / ta.value * 100:.2f}% of Total Assets)."
                            ),
                        )
                    )
            else:
                bal_check = _missing("Balance Check (A - L&E)")

            # Operating NWC = (Current Assets - Cash & ST Inv) - (Current Liabilities - ST Debt)
            if tca.value is not None and tcl.value is not None:
                op_ca = tca.value - (total_cash_st.value or 0.0)
                op_cl = tcl.value - (st_debt.value or 0.0)
                op_nwc = _derived(
                    op_ca - op_cl,
                    "Operating Net Working Capital",
                    "(Current Assets - Cash & ST Inv) - (Current Liabilities - ST Debt)",
                )
            else:
                op_nwc = _missing("Operating Net Working Capital")

            debt_excl = _derived(
                (st_debt.value or 0.0) + (lt_debt.value or 0.0),
                "Total Debt (Excl. Operating Leases)",
                "Short-Term & Current Debt + Long-Term Debt (ASC 842 operating leases excluded)",
                filings=st_debt.filings + lt_debt.filings,
            )
            leases_tot = (op_lease_c.value or 0.0) + (op_lease_nc.value or 0.0)
            debt_incl = _derived(
                (debt_excl.value or 0.0) + leases_tot,
                "Total Debt (Incl. Operating Leases)",
                "Financial Debt + Current & Noncurrent Operating Lease Liabilities (ASC 842)",
                filings=debt_excl.filings + op_lease_c.filings + op_lease_nc.filings,
            )

            bs_obj = BalanceSheetPeriod(
                cash_and_equivalents=cash,
                short_term_investments=st_inv,
                total_cash_and_st_investments=total_cash_st,
                accounts_receivable=ar,
                inventory=inv,
                other_current_assets=other_ca,
                total_current_assets=tca,
                ppe_net=ppe,
                goodwill_and_intangibles=gw_intang,
                other_noncurrent_assets=other_nca,
                total_assets=ta,
                accounts_payable=ap,
                accrued_liabilities=accrued,
                short_term_debt=st_debt,
                operating_lease_current=op_lease_c,
                other_current_liabilities=other_cl,
                total_current_liabilities=tcl,
                long_term_debt=lt_debt,
                operating_lease_noncurrent=op_lease_nc,
                other_noncurrent_liabilities=other_ncl,
                total_liabilities=tl,
                preferred_stock=pref,
                minority_interest=mi,
                stockholders_equity=eq,
                total_liabilities_and_equity=tl_and_eq,
                operating_nwc=op_nwc,
                total_debt_excl_leases=debt_excl,
                total_debt_incl_leases=debt_incl,
                balance_check_diff=bal_check,
            )

            return is_obj, bs_obj, cf_obj

        for pmeta in periods:
            is_obj, bs_obj, cf_obj = build_period_statements(pmeta)
            income_stmt[pmeta.label] = is_obj
            balance_sheet[pmeta.label] = bs_obj
            cash_flow[pmeta.label] = cf_obj

        # Latest cover-page basic shares (for reconciliation audit vs diluted & market shares)
        cover_facts = get_facts(COVER_SHARES_TAGS.tags[0], taxonomy="dei", unit="shares")
        latest_basic: CellValue | None = None
        if cover_facts:
            cover_facts.sort(key=lambda f: (f.end, f.filed), reverse=True)
            cf0 = cover_facts[0]
            latest_basic = CellValue(
                value=round(cf0.val / SHARES_SCALE, 4),
                unit="SHARES_M",
                source_type=SourceType.SEC_XBRL,
                concept_label=COVER_SHARES_TAGS.label,
                formula_note=f"Cover page instant as of {cf0.end.isoformat()} ({cf0.form})",
                filings=[cf0.to_filing_ref(cik10, urls)],
            )

        ltm_key = periods[-1].label
        latest_diluted = income_stmt[ltm_key].diluted_shares
        if latest_diluted.value is None and latest_basic is not None:
            latest_diluted = latest_basic
            audit_log.append(
                AuditEntry(
                    severity=Severity.WARNING,
                    category="SHARE_FALLBACK",
                    line_item="Latest Diluted Shares",
                    period=ltm_key,
                    message="Diluted WASO unavailable; used DEI cover-page basic shares.",
                )
            )

        return CompanyFinancials(
            ticker=ticker.strip().upper(),
            cik=cik10,
            company_name=company_name,
            sic=sic,
            sic_description=sic_desc,
            sector_warning=sector_warning,
            periods=periods,
            income_statement=income_stmt,
            balance_sheet=balance_sheet,
            cash_flow=cash_flow,
            latest_diluted_shares=latest_diluted,
            latest_basic_shares=latest_basic,
            audit_log=audit_log,
        )

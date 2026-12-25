"""Generates the 5-tab auditable institutional Excel workbook (.xlsx) with 100% live formulas."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from valuation.domain.provenance import Severity
from valuation.domain.valuation import ValuationPackage
from valuation.export.cell_registry import CellRegistry
from valuation.export.styles import (
    ALIGN_CENTER,
    ALIGN_LEFT,
    ALIGN_LEFT_INDENT,
    ALIGN_LEFT_WRAP,
    ALIGN_RIGHT,
    BORDER_CENTER,
    BORDER_DATA,
    BORDER_HEADER,
    BORDER_SUBTOTAL,
    BORDER_TOTAL,
    FILL_BAD,
    FILL_CENTER,
    FILL_GOOD,
    FILL_HEADER,
    FILL_INPUT,
    FILL_SUBTOTAL,
    FILL_WARN,
    FILL_ZEBRA,
    FMT_DEC2,
    FMT_DEC3,
    FMT_INT,
    FMT_MULT,
    FMT_NUM_M,
    FMT_PCT,
    FMT_PCT2,
    FMT_PRICE,
    FMT_USD_M,
    FONT_FORMULA,
    FONT_FORMULA_BOLD,
    FONT_HEADER,
    FONT_INPUT,
    FONT_INPUT_BOLD,
    FONT_LABEL,
    FONT_LABEL_BOLD,
    FONT_LABEL_ITALIC,
    FONT_LINK,
    FONT_LINK_BOLD,
    FONT_SMALL,
    FONT_URL,
    NAVY,
    WHITE,
    BAD_FG,
    GOOD_FG,
    WARN_FG,
    configure_sheet_basics,
    write_section_header,
    write_title_banner,
)

SHEET_EXEC = "Executive Summary"
SHEET_HIST = "Historical Financials"
SHEET_DCF = "DCF & WACC"
SHEET_COMPS = "Comps"
SHEET_LBO = "LBO Analysis"
SHEET_MC = "Monte Carlo"
SHEET_AUDIT = "Audit Log"

ALL_SHEETS = [SHEET_EXEC, SHEET_HIST, SHEET_DCF, SHEET_COMPS, SHEET_LBO, SHEET_MC, SHEET_AUDIT]


@dataclass
class WorkbookBuildResult:
    output_path: Path
    registry: CellRegistry


def _set_formula(
    ws: Worksheet,
    reg: CellRegistry,
    row: int,
    col: int,
    formula: str,
    fmt: str,
    is_link: bool = False,
    bold: bool = False,
    key: str | None = None,
    border=BORDER_DATA,
    fill=None,
):
    if not formula.startswith("="):
        raise ValueError(f"Expected live Excel formula starting with '=', got: {formula}")
    cell = ws.cell(row=row, column=col, value=formula)
    if is_link:
        cell.font = FONT_LINK_BOLD if bold else FONT_LINK
    else:
        cell.font = FONT_FORMULA_BOLD if bold else FONT_FORMULA
    cell.number_format = fmt
    cell.alignment = ALIGN_RIGHT
    if border is not None:
        cell.border = border
    if fill is not None:
        cell.fill = fill
    reg.mark_formula(ws.title, col, row, is_link=is_link)
    if key:
        reg.register(key, ws.title, col, row)
    return cell


def _set_input(
    ws: Worksheet,
    reg: CellRegistry,
    row: int,
    col: int,
    value,
    fmt: str,
    bold: bool = False,
    highlight_bg: bool = False,
    key: str | None = None,
    border=BORDER_DATA,
    align=ALIGN_RIGHT,
):
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = FONT_INPUT_BOLD if bold else FONT_INPUT
    cell.number_format = fmt
    cell.alignment = align
    if border is not None:
        cell.border = border
    if highlight_bg:
        cell.fill = FILL_INPUT
    reg.mark_input(ws.title, col, row)
    if key:
        reg.register(key, ws.title, col, row)
    return cell


def _build_historical_sheet(ws: Worksheet, pkg: ValuationPackage, reg: CellRegistry) -> None:
    fin = pkg.financials
    periods = fin.periods
    n_p = len(periods)
    max_col = 1 + n_p
    configure_sheet_basics(ws, tab_color="2563EB", freeze_cell="B5")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — Standardized Historical Financials",
        subtitle=(
            f"CIK: {fin.cik}  |  SIC: {fin.sic or 'N/A'} ({fin.sic_description or 'N/A'})  |  "
            "All monetary figures in USD Millions ($M) except share counts (M)  |  "
            "Blue = SEC Reported Input · Black = Same-Sheet Formula"
        ),
    )

    # Column Headers
    ws.cell(row=r, column=1, value="Line Item ($ Millions)").font = FONT_HEADER
    ws.cell(row=r, column=1).fill = FILL_HEADER
    ws.cell(row=r, column=1).border = BORDER_HEADER
    ws.cell(row=r, column=1).alignment = ALIGN_LEFT
    for i, p in enumerate(periods):
        c = ws.cell(row=r, column=2 + i, value=f"{p.label}\n({p.period_end.isoformat()})")
        c.font = FONT_HEADER
        c.fill = FILL_HEADER
        c.border = BORDER_HEADER
        c.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
    ws.row_dimensions[r].height = 28
    r += 1

    def write_input_row(label: str, key_prefix: str, getter, fmt: str = FMT_USD_M, indent: bool = False, note_zero: bool = True):
        nonlocal r
        lbl_c = ws.cell(row=r, column=1, value=label)
        lbl_c.font = FONT_LABEL
        lbl_c.alignment = ALIGN_LEFT_INDENT if indent else ALIGN_LEFT
        lbl_c.border = BORDER_DATA
        for i, p in enumerate(periods):
            val = getter(p.label)
            if val is None:
                val = 0.0 if note_zero else None
            _set_input(ws, reg, r, 2 + i, val, fmt, key=f"hist.{p.label}.{key_prefix}")
        ws.row_dimensions[r].height = 16
        r += 1

    def write_formula_row(label: str, key_prefix: str, formula_fn, fmt: str = FMT_USD_M, bold: bool = False, total: bool = False, subtotal: bool = False, italic: bool = False):
        nonlocal r
        lbl_c = ws.cell(row=r, column=1, value=label)
        lbl_c.font = FONT_LABEL_BOLD if bold else (FONT_LABEL_ITALIC if italic else FONT_LABEL)
        lbl_c.alignment = ALIGN_LEFT
        fill = FILL_SUBTOTAL if (total or subtotal) else None
        border = BORDER_TOTAL if total else (BORDER_SUBTOTAL if subtotal else BORDER_DATA)
        lbl_c.border = border
        if fill:
            lbl_c.fill = fill
        for i, p in enumerate(periods):
            _set_formula(
                ws,
                reg,
                r,
                2 + i,
                formula_fn(p.label, i, 2 + i),
                fmt,
                bold=bold,
                key=f"hist.{p.label}.{key_prefix}",
                border=border,
                fill=fill,
            )
        ws.row_dimensions[r].height = 17 if (total or subtotal) else 15.5
        r += 1

    # ==================== INCOME STATEMENT ====================
    write_section_header(ws, r, max_col, "INCOME STATEMENT (USD Millions, Shares in Millions)")
    r += 1

    write_input_row("Total Revenue", "revenue", lambda pl: fin.income_statement[pl].revenue.value)
    write_formula_row(
        "  % YoY Growth",
        "rev_growth",
        lambda pl, i, col: (
            '=""'
            if i == 0 or periods[i].is_ltm
            else f'=IFERROR(({reg.ref(f"hist.{pl}.revenue")}-{reg.ref(f"hist.{periods[i-1].label}.revenue")})/{reg.ref(f"hist.{periods[i-1].label}.revenue")},0)'
        ),
        fmt=FMT_PCT,
        italic=True,
    )
    write_input_row("Cost of Revenue (COGS)", "cogs", lambda pl: fin.income_statement[pl].cogs.value, indent=True)
    write_formula_row(
        "Gross Profit",
        "gross_profit",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.revenue")}-{reg.ref(f"hist.{pl}.cogs")}',
        bold=True,
        subtotal=True,
    )
    write_formula_row(
        "  Gross Margin %",
        "gross_margin",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.gross_profit")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )
    write_input_row("Research & Development", "rd", lambda pl: fin.income_statement[pl].rd_expense.value, indent=True)
    write_input_row("Selling, General & Administrative", "sga", lambda pl: fin.income_statement[pl].sga_expense.value, indent=True)
    write_input_row("Other Operating Expense / (Income)", "other_opex", lambda pl: fin.income_statement[pl].other_opex.value, indent=True)
    write_formula_row(
        "Operating Income (EBIT)",
        "ebit",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.gross_profit")}-{reg.ref(f"hist.{pl}.rd")}-{reg.ref(f"hist.{pl}.sga")}-{reg.ref(f"hist.{pl}.other_opex")}',
        bold=True,
        subtotal=True,
    )
    write_formula_row(
        "  EBIT Margin %",
        "ebit_margin",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.ebit")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )
    write_input_row("Interest Expense", "interest_exp", lambda pl: fin.income_statement[pl].interest_expense.value, indent=True)
    write_input_row("Income Before Taxes (EBT)", "ebt", lambda pl: fin.income_statement[pl].pretax_income.value)
    write_input_row("Income Tax Expense", "tax", lambda pl: fin.income_statement[pl].tax_expense.value, indent=True)
    write_formula_row(
        "  Effective Tax Rate %",
        "eff_tax_rate",
        lambda pl, i, col: f'=IF({reg.ref(f"hist.{pl}.ebt")}>0,{reg.ref(f"hist.{pl}.tax")}/{reg.ref(f"hist.{pl}.ebt")},"NM")',
        fmt=FMT_PCT,
        italic=True,
    )
    write_input_row("Net Income (SEC Reported)", "net_income", lambda pl: fin.income_statement[pl].net_income.value)
    write_input_row("Diluted Shares Outstanding (M)", "diluted_shares", lambda pl: fin.income_statement[pl].diluted_shares.value, fmt=FMT_NUM_M)
    write_formula_row(
        "Memo: Depreciation & Amortization (from CF)",
        "da_memo",
        lambda pl, i, col: '=0',
        italic=True,
    )
    # Placeholder row indices for CF D&A and SBC are wired after CF section is built!
    da_memo_row = r - 1
    write_formula_row(
        "Memo: EBITDA (GAAP EBIT + D&A, no SBC add-back)",
        "ebitda",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.ebit")}+{reg.ref(f"hist.{pl}.da_memo")}',
        bold=True,
        subtotal=True,
    )
    write_formula_row(
        "  EBITDA Margin %",
        "ebitda_margin",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.ebitda")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )
    write_formula_row(
        "Memo: Stock-Based Compensation (from CF)",
        "sbc_memo",
        lambda pl, i, col: f'=0',
        italic=True,
    )
    sbc_memo_row = r - 1

    r += 1
    # ==================== BALANCE SHEET ====================
    write_section_header(ws, r, max_col, "BALANCE SHEET & WORKING CAPITAL MEMOS (USD Millions)")
    r += 1

    write_input_row("Cash & Cash Equivalents", "cash", lambda pl: fin.balance_sheet[pl].cash_and_equivalents.value, indent=True)
    write_input_row("Short-Term Marketable Securities", "st_inv", lambda pl: fin.balance_sheet[pl].short_term_investments.value, indent=True)
    write_formula_row(
        "Total Cash & ST Investments",
        "cash_st",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.cash")}+{reg.ref(f"hist.{pl}.st_inv")}',
        bold=True,
        subtotal=True,
    )
    write_input_row("Accounts Receivable, Net", "ar", lambda pl: fin.balance_sheet[pl].accounts_receivable.value, indent=True)
    write_input_row("Inventories", "inv", lambda pl: fin.balance_sheet[pl].inventory.value, indent=True)
    write_input_row("Other Current Assets", "other_ca", lambda pl: fin.balance_sheet[pl].other_current_assets.value, indent=True)
    write_formula_row(
        "Total Current Assets",
        "tca",
        lambda pl, i, col: f'=SUM({reg.ref(f"hist.{pl}.cash_st")}:{reg.ref(f"hist.{pl}.other_ca")})',
        bold=True,
        subtotal=True,
    )
    write_input_row("PP&E, Net", "ppe", lambda pl: fin.balance_sheet[pl].ppe_net.value, indent=True)
    write_input_row("Goodwill & Intangibles", "gw_intang", lambda pl: fin.balance_sheet[pl].goodwill_and_intangibles.value, indent=True)
    write_input_row("Other Non-Current Assets", "other_nca", lambda pl: fin.balance_sheet[pl].other_noncurrent_assets.value, indent=True)
    write_formula_row(
        "Total Assets",
        "total_assets",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.tca")}+SUM({reg.ref(f"hist.{pl}.ppe")}:{reg.ref(f"hist.{pl}.other_nca")})',
        bold=True,
        total=True,
    )

    write_input_row("Accounts Payable", "ap", lambda pl: fin.balance_sheet[pl].accounts_payable.value, indent=True)
    write_input_row("Accrued Liabilities", "accrued", lambda pl: fin.balance_sheet[pl].accrued_liabilities.value, indent=True)
    write_input_row("Short-Term & Current Debt", "st_debt", lambda pl: fin.balance_sheet[pl].short_term_debt.value, indent=True)
    write_input_row("Other Current Liabilities", "other_cl", lambda pl: fin.balance_sheet[pl].other_current_liabilities.value, indent=True)
    write_formula_row(
        "Total Current Liabilities",
        "tcl",
        lambda pl, i, col: f'=SUM({reg.ref(f"hist.{pl}.ap")}:{reg.ref(f"hist.{pl}.other_cl")})',
        bold=True,
        subtotal=True,
    )
    write_input_row("Long-Term Debt (Noncurrent)", "lt_debt", lambda pl: fin.balance_sheet[pl].long_term_debt.value, indent=True)
    write_input_row("Other Non-Current Liabilities", "other_ncl", lambda pl: fin.balance_sheet[pl].other_noncurrent_liabilities.value, indent=True)
    write_formula_row(
        "Total Liabilities",
        "total_liab",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.tcl")}+{reg.ref(f"hist.{pl}.lt_debt")}+{reg.ref(f"hist.{pl}.other_ncl")}',
        bold=True,
        subtotal=True,
    )
    write_input_row("Preferred Stock", "pref", lambda pl: fin.balance_sheet[pl].preferred_stock.value, indent=True)
    write_input_row("Noncontrolling / Minority Interest", "mi", lambda pl: fin.balance_sheet[pl].minority_interest.value, indent=True)
    write_input_row("Stockholders' Equity", "equity", lambda pl: fin.balance_sheet[pl].stockholders_equity.value, indent=True)
    write_formula_row(
        "Total Liabilities & Equity",
        "total_le",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.total_liab")}+SUM({reg.ref(f"hist.{pl}.pref")}:{reg.ref(f"hist.{pl}.equity")})',
        bold=True,
        total=True,
    )
    write_formula_row(
        "Balance Check (Total Assets - Total L&E)",
        "bal_check",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.total_assets")}-{reg.ref(f"hist.{pl}.total_le")}',
        fmt=FMT_USD_M,
        italic=True,
    )

    # Memos for EV Bridge & DCF
    write_input_row("Memo: Operating Lease Liab. (Current)", "lease_c", lambda pl: fin.balance_sheet[pl].operating_lease_current.value, indent=True)
    write_input_row("Memo: Operating Lease Liab. (Noncurrent)", "lease_nc", lambda pl: fin.balance_sheet[pl].operating_lease_noncurrent.value, indent=True)
    write_formula_row(
        "Memo: Total Operating Lease Liabilities (ASC 842)",
        "leases_total",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.lease_c")}+{reg.ref(f"hist.{pl}.lease_nc")}',
        italic=True,
    )
    write_formula_row(
        "Memo: Total Debt (Excl. Operating Leases)",
        "debt_excl_leases",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.st_debt")}+{reg.ref(f"hist.{pl}.lt_debt")}',
        bold=True,
    )
    write_formula_row(
        "Memo: Total Debt (Incl. Operating Leases)",
        "debt_incl_leases",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.debt_excl_leases")}+{reg.ref(f"hist.{pl}.leases_total")}',
        italic=True,
    )
    write_formula_row(
        "Memo: Operating NWC (Non-Cash CA - Non-Debt CL)",
        "op_nwc",
        lambda pl, i, col: f'=({reg.ref(f"hist.{pl}.tca")}-{reg.ref(f"hist.{pl}.cash_st")})-({reg.ref(f"hist.{pl}.tcl")}-{reg.ref(f"hist.{pl}.st_debt")})',
        bold=True,
    )
    write_formula_row(
        "  Operating NWC % of Revenue",
        "op_nwc_pct",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.op_nwc")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )

    r += 1
    # ==================== CASH FLOW STATEMENT ====================
    write_section_header(ws, r, max_col, "CASH FLOW STATEMENT (USD Millions, CapEx Shown as Positive Outflow)")
    r += 1

    write_input_row("Net Income", "cf_ni", lambda pl: fin.cash_flow[pl].net_income.value, indent=True)
    write_input_row("Depreciation & Amortization (D&A)", "cf_da", lambda pl: fin.cash_flow[pl].da.value, indent=True)
    write_input_row("Stock-Based Compensation (SBC)", "cf_sbc", lambda pl: fin.cash_flow[pl].sbc.value, indent=True)
    write_input_row("Working Capital & Other Non-Cash", "cf_other_op", lambda pl: fin.cash_flow[pl].other_operating_cf.value, indent=True)
    write_formula_row(
        "Cash Flow from Operations (CFO)",
        "cfo",
        lambda pl, i, col: f'=SUM({reg.ref(f"hist.{pl}.cf_ni")}:{reg.ref(f"hist.{pl}.cf_other_op")})',
        bold=True,
        subtotal=True,
    )
    write_input_row("Capital Expenditures (CapEx)", "capex", lambda pl: fin.cash_flow[pl].capex.value, indent=True)
    write_formula_row(
        "Levered Free Cash Flow (CFO - CapEx)",
        "lfcf",
        lambda pl, i, col: f'={reg.ref(f"hist.{pl}.cfo")}-{reg.ref(f"hist.{pl}.capex")}',
        bold=True,
        total=True,
    )
    write_formula_row(
        "  D&A % of Revenue",
        "da_pct",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.cf_da")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )
    write_formula_row(
        "  CapEx % of Revenue",
        "capex_pct",
        lambda pl, i, col: f'=IFERROR({reg.ref(f"hist.{pl}.capex")}/{reg.ref(f"hist.{pl}.revenue")},0)',
        fmt=FMT_PCT,
        italic=True,
    )
    write_input_row("Acquisitions & Other Investing", "acq_other", lambda pl: fin.cash_flow[pl].acquisitions_and_other_investing.value, indent=True)
    write_formula_row(
        "Cash Flow from Investing (CFI)",
        "cfi",
        lambda pl, i, col: f'=-{reg.ref(f"hist.{pl}.capex")}+{reg.ref(f"hist.{pl}.acq_other")}',
        bold=True,
        subtotal=True,
    )
    write_input_row("Net Debt Issuance / (Repayment)", "debt_cf", lambda pl: fin.cash_flow[pl].debt_issuance_repayment.value, indent=True)
    write_input_row("Share Repurchases (Outflow)", "buybacks", lambda pl: fin.cash_flow[pl].share_repurchases.value, indent=True)
    write_input_row("Dividends Paid (Outflow)", "dividends", lambda pl: fin.cash_flow[pl].dividends_paid.value, indent=True)
    write_input_row("Cash Flow from Financing (CFF, SEC)", "cff", lambda pl: fin.cash_flow[pl].cff.value, indent=True)

    # Wire back the IS memo links for D&A and SBC now that CF coordinates are registered!
    for i, p in enumerate(periods):
        ws.cell(row=da_memo_row, column=2 + i, value=f'={reg.ref(f"hist.{p.label}.cf_da")}')
        ws.cell(row=sbc_memo_row, column=2 + i, value=f'={reg.ref(f"hist.{p.label}.cf_sbc")}')

    # Column widths
    ws.column_dimensions["A"].width = 46
    for i in range(n_p):
        ws.column_dimensions[get_column_letter(2 + i)].width = 16.5


def _build_comps_sheet(ws: Worksheet, pkg: ValuationPackage, reg: CellRegistry) -> None:
    comps = pkg.comps
    ltm_lbl = pkg.financials.ltm_label
    max_col = 13
    configure_sheet_basics(ws, tab_color="0D9488", freeze_cell="C5")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — Comparable Company Analysis (Comps)",
        subtitle=(
            "100% SEC-Audited LTM Financials ($M)  |  Peer Statistics Exclude Target Company  |  "
            "Blue = Inputs · Black = Same-Sheet Formulas · Green = Cross-Sheet Links"
        ),
    )

    headers = [
        "Ticker",
        "Company Name",
        "Share Price",
        "Dil. Shares (M)",
        "Market Cap ($M)",
        "Net Debt ($M)",
        "Enterprise Value",
        "LTM Rev ($M)",
        "LTM EBITDA ($M)",
        "EV / Revenue",
        "EV / EBITDA",
        "EV / EBIT",
        "P / E",
    ]
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=r, column=c_idx, value=h)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.border = BORDER_HEADER
        cell.alignment = ALIGN_LEFT if c_idx <= 2 else Alignment(horizontal="right", vertical="center", wrap_text=True)
    ws.row_dimensions[r].height = 28
    r += 1

    # Also keep hidden/auxiliary raw columns (O=EBIT, P=NI, Q=Debt, R=Pref, S=MI, T=CashST) so every multiple is 100% live formula!
    aux_headers = ["LTM EBIT ($M)", "LTM NI ($M)", "Total Debt ($M)", "Preferred ($M)", "Minority Int. ($M)", "Cash & ST Inv ($M)"]
    for offset, ah in enumerate(aux_headers):
        ac = ws.cell(row=r - 1, column=15 + offset, value=ah)
        ac.font = FONT_HEADER
        ac.fill = FILL_HEADER
        ac.border = BORDER_HEADER
        ac.alignment = ALIGN_RIGHT

    peer_rows_idx: list[int] = []
    target_row_idx = r

    for comp in comps.companies:
        is_tgt = comp.is_target
        if not is_tgt:
            peer_rows_idx.append(r)

        ws.cell(row=r, column=1, value=comp.ticker).font = FONT_LABEL_BOLD if is_tgt else FONT_LABEL
        ws.cell(row=r, column=1).alignment = ALIGN_LEFT
        ws.cell(row=r, column=2, value=comp.company_name[:34] + (" (Target)" if is_tgt else "")).font = (
            FONT_LABEL_BOLD if is_tgt else FONT_LABEL
        )
        ws.cell(row=r, column=2).alignment = ALIGN_LEFT
        row_fill = FILL_CENTER if is_tgt else (FILL_ZEBRA if len(peer_rows_idx) % 2 == 0 else None)
        if row_fill:
            ws.cell(row=r, column=1).fill = row_fill
            ws.cell(row=r, column=2).fill = row_fill
        ws.cell(row=r, column=1).border = BORDER_DATA
        ws.cell(row=r, column=2).border = BORDER_DATA

        if is_tgt:
            # Target price & balance sheet / IS links point cleanly to DCF/Historical sheets
            _set_input(ws, reg, r, 3, comp.share_price, FMT_PRICE, bold=True, highlight_bg=False, key="comps.target.price")
            _set_formula(ws, reg, r, 4, f'={reg.xref(f"hist.{ltm_lbl}.diluted_shares")}', FMT_NUM_M, is_link=True, bold=True, key="comps.target.shares", fill=row_fill)
            # Aux target links
            _set_formula(ws, reg, r, 15, f'={reg.xref(f"hist.{ltm_lbl}.ebit")}', FMT_USD_M, is_link=True, key="comps.target.ebit")
            _set_formula(ws, reg, r, 16, f'={reg.xref(f"hist.{ltm_lbl}.net_income")}', FMT_USD_M, is_link=True, key="comps.target.ni")
            _set_formula(ws, reg, r, 17, f'={reg.xref(f"hist.{ltm_lbl}.debt_excl_leases")}' if not comps.include_operating_leases else f'={reg.xref(f"hist.{ltm_lbl}.debt_incl_leases")}', FMT_USD_M, is_link=True, key="comps.target.debt")
            _set_formula(ws, reg, r, 18, f'={reg.xref(f"hist.{ltm_lbl}.pref")}', FMT_USD_M, is_link=True, key="comps.target.pref")
            _set_formula(ws, reg, r, 19, f'={reg.xref(f"hist.{ltm_lbl}.mi")}', FMT_USD_M, is_link=True, key="comps.target.mi")
            _set_formula(ws, reg, r, 20, f'={reg.xref(f"hist.{ltm_lbl}.cash_st")}', FMT_USD_M, is_link=True, key="comps.target.cash")
            _set_formula(ws, reg, r, 8, f'={reg.xref(f"hist.{ltm_lbl}.revenue")}', FMT_USD_M, is_link=True, bold=True, key="comps.target.rev", fill=row_fill)
            _set_formula(ws, reg, r, 9, f'={reg.xref(f"hist.{ltm_lbl}.ebitda")}', FMT_USD_M, is_link=True, bold=True, key="comps.target.ebitda", fill=row_fill)
        else:
            _set_input(ws, reg, r, 3, comp.share_price, FMT_PRICE, key=f"comps.{comp.ticker}.price")
            _set_input(ws, reg, r, 4, comp.diluted_shares_m, FMT_NUM_M, key=f"comps.{comp.ticker}.shares")
            _set_input(ws, reg, r, 8, comp.ltm_revenue or 0.0, FMT_USD_M, key=f"comps.{comp.ticker}.rev")
            _set_input(ws, reg, r, 9, comp.ltm_ebitda or 0.0, FMT_USD_M, key=f"comps.{comp.ticker}.ebitda")
            _set_input(ws, reg, r, 15, comp.ltm_ebit or 0.0, FMT_USD_M)
            _set_input(ws, reg, r, 16, comp.ltm_net_income or 0.0, FMT_USD_M)
            _set_input(ws, reg, r, 17, comp.total_debt, FMT_USD_M)
            _set_input(ws, reg, r, 18, comp.preferred_stock, FMT_USD_M)
            _set_input(ws, reg, r, 19, comp.minority_interest, FMT_USD_M)
            _set_input(ws, reg, r, 20, comp.cash_and_st_investments, FMT_USD_M)

        # Market Cap, Net Debt, EV, Multiples — 100% live formulas for target AND every peer
        _set_formula(ws, reg, r, 5, f"=C{r}*D{r}", FMT_USD_M, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 6, f"=Q{r}+R{r}+S{r}-T{r}", FMT_USD_M, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 7, f"=E{r}+F{r}", FMT_USD_M, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 10, f'=IF(H{r}>0,G{r}/H{r},"NM")', FMT_MULT, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 11, f'=IF(I{r}>0,G{r}/I{r},"NM")', FMT_MULT, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 12, f'=IF(O{r}>0,G{r}/O{r},"NM")', FMT_MULT, bold=is_tgt, fill=row_fill)
        _set_formula(ws, reg, r, 13, f'=IF(P{r}>0,E{r}/P{r},"NM")', FMT_MULT, bold=is_tgt, fill=row_fill)

        ws.row_dimensions[r].height = 17
        r += 1

    # Peer Summary Statistics (STRICTLY peer rows only — target row excluded!)
    if peer_rows_idx:
        p_start, p_end = peer_rows_idx[0], peer_rows_idx[-1]
        r += 1
        write_section_header(ws, r, max_col, f"PEER GROUP SUMMARY STATISTICS (Excludes {pkg.ticker})")
        r += 1

        stat_defs = [
            ("25th Percentile", "p25", lambda col: f"=IF(COUNT({col}{p_start}:{col}{p_end})>0,PERCENTILE({col}{p_start}:{col}{p_end},0.25),\"NM\")"),
            ("Median", "median", lambda col: f"=IF(COUNT({col}{p_start}:{col}{p_end})>0,MEDIAN({col}{p_start}:{col}{p_end}),\"NM\")"),
            ("Mean", "mean", lambda col: f"=IF(COUNT({col}{p_start}:{col}{p_end})>0,AVERAGE({col}{p_start}:{col}{p_end}),\"NM\")"),
            ("75th Percentile", "p75", lambda col: f"=IF(COUNT({col}{p_start}:{col}{p_end})>0,PERCENTILE({col}{p_start}:{col}{p_end},0.75),\"NM\")"),
        ]
        mult_cols = [("J", "ev_revenue"), ("K", "ev_ebitda"), ("L", "ev_ebit"), ("M", "pe")]
        for label, skey, fn in stat_defs:
            is_med = skey == "median"
            lc = ws.cell(row=r, column=2, value=label)
            lc.font = FONT_LABEL_BOLD if is_med else FONT_LABEL
            lc.fill = FILL_SUBTOTAL if is_med else FILL_ZEBRA
            lc.border = BORDER_SUBTOTAL if is_med else BORDER_DATA
            for c_idx in range(1, max_col + 1):
                if c_idx != 2:
                    ws.cell(row=r, column=c_idx).fill = FILL_SUBTOTAL if is_med else FILL_ZEBRA
                    ws.cell(row=r, column=c_idx).border = BORDER_SUBTOTAL if is_med else BORDER_DATA
            for col_let, mkey in mult_cols:
                c_idx = ord(col_let) - ord("A") + 1
                _set_formula(
                    ws,
                    reg,
                    r,
                    c_idx,
                    fn(col_let),
                    FMT_MULT,
                    bold=is_med,
                    key=f"comps.{skey}.{mkey}",
                    border=BORDER_SUBTOTAL if is_med else BORDER_DATA,
                    fill=FILL_SUBTOTAL if is_med else FILL_ZEBRA,
                )
            ws.row_dimensions[r].height = 17
            r += 1

        # Implied Target Valuation Block
        r += 1
        write_section_header(ws, r, max_col, f"IMPLIED {pkg.ticker} VALUATION FROM PEER MULTIPLES")
        r += 1
        imp_headers = [
            "Valuation Metric", "", "Target Metric ($M)",
            "Low (25th)", "Mid (Median)", "High (75th)",
            "Low EV ($M)", "Mid EV ($M)", "High EV ($M)",
            "Low Price", "Mid Price", "High Price", "Mid Upside",
        ]
        for ci, h in enumerate(imp_headers, start=1):
            hc = ws.cell(row=r, column=ci, value=h)
            hc.font = FONT_HEADER
            hc.fill = FILL_HEADER
            hc.border = BORDER_HEADER
            hc.alignment = ALIGN_LEFT if ci <= 2 else ALIGN_RIGHT
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        ws.row_dimensions[r].height = 20
        r += 1

        nd_ref = f"$F${target_row_idx}"
        sh_ref = f"$D${target_row_idx}"
        px_ref = f"$C${target_row_idx}"

        imp_defs = [
            ("EV / Revenue", "ev_revenue", f"=H{target_row_idx}", False),
            ("EV / EBITDA", "ev_ebitda", f"=I{target_row_idx}", False),
            ("EV / EBIT", "ev_ebit", f"=O{target_row_idx}", False),
            ("P / E", "pe", f"=P{target_row_idx}", True),
        ]
        for mlabel, mkey, target_m_formula, is_pe in imp_defs:
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
            lc = ws.cell(row=r, column=1, value=f"Comps — LTM {mlabel}")
            lc.font = FONT_LABEL_BOLD
            lc.border = BORDER_DATA
            ws.cell(row=r, column=2).border = BORDER_DATA

            _set_formula(ws, reg, r, 3, target_m_formula, FMT_USD_M)
            _set_formula(ws, reg, r, 4, f'={reg.ref(f"comps.p25.{mkey}")}', FMT_MULT)
            _set_formula(ws, reg, r, 5, f'={reg.ref(f"comps.median.{mkey}")}', FMT_MULT, bold=True)
            _set_formula(ws, reg, r, 6, f'={reg.ref(f"comps.p75.{mkey}")}', FMT_MULT)

            if is_pe:
                _set_formula(ws, reg, r, 7, f'=IF(AND(ISNUMBER(D{r}),C{r}>0),C{r}*D{r}+{nd_ref},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 8, f'=IF(AND(ISNUMBER(E{r}),C{r}>0),C{r}*E{r}+{nd_ref},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 9, f'=IF(AND(ISNUMBER(F{r}),C{r}>0),C{r}*F{r}+{nd_ref},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 10, f'=IF(AND(ISNUMBER(D{r}),C{r}>0),(C{r}/{sh_ref})*D{r},"NM")', FMT_PRICE, key=f"comps.imp.{mkey}.low")
                _set_formula(ws, reg, r, 11, f'=IF(AND(ISNUMBER(E{r}),C{r}>0),(C{r}/{sh_ref})*E{r},"NM")', FMT_PRICE, bold=True, key=f"comps.imp.{mkey}.mid")
                _set_formula(ws, reg, r, 12, f'=IF(AND(ISNUMBER(F{r}),C{r}>0),(C{r}/{sh_ref})*F{r},"NM")', FMT_PRICE, key=f"comps.imp.{mkey}.high")
            else:
                _set_formula(ws, reg, r, 7, f'=IF(AND(ISNUMBER(D{r}),C{r}>0),C{r}*D{r},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 8, f'=IF(AND(ISNUMBER(E{r}),C{r}>0),C{r}*E{r},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 9, f'=IF(AND(ISNUMBER(F{r}),C{r}>0),C{r}*F{r},"NM")', FMT_USD_M)
                _set_formula(ws, reg, r, 10, f'=IF(ISNUMBER(G{r}),(G{r}-{nd_ref})/{sh_ref},"NM")', FMT_PRICE, key=f"comps.imp.{mkey}.low")
                _set_formula(ws, reg, r, 11, f'=IF(ISNUMBER(H{r}),(H{r}-{nd_ref})/{sh_ref},"NM")', FMT_PRICE, bold=True, key=f"comps.imp.{mkey}.mid")
                _set_formula(ws, reg, r, 12, f'=IF(ISNUMBER(I{r}),(I{r}-{nd_ref})/{sh_ref},"NM")', FMT_PRICE, key=f"comps.imp.{mkey}.high")

            _set_formula(ws, reg, r, 13, f'=IF(ISNUMBER(K{r}),(K{r}/{px_ref})-1,"NM")', FMT_PCT)
            ws.row_dimensions[r].height = 17
            r += 1

    r += 1
    note = ws.cell(
        row=r,
        column=1,
        value="Note: Columns O–T hold underlying SEC-audited LTM EBIT, Net Income, Total Debt, Preferred, Minority Interest, and Cash & ST Investments supporting live multiple formulas.",
    )
    note.font = FONT_SMALL

    widths = [11, 30, 12, 14, 15, 14, 16, 15, 15, 12, 12, 12, 11, 3, 14, 14, 14, 12, 13, 15]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def _build_dcf_sheet(ws: Worksheet, pkg: ValuationPackage, reg: CellRegistry) -> None:
    dcf = pkg.dcf
    a = dcf.assumptions
    ltm_lbl = pkg.financials.ltm_label
    max_col = 7
    configure_sheet_basics(ws, tab_color="1B365D", freeze_cell="B4")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — 5-Year Unlevered DCF & WACC Model",
        subtitle=(
            "All calculated outputs, terminal values, cross-checks & 5×5 sensitivity matrices are 100% live Excel formulas  |  "
            "Blue = Editable Input · Black = Formula · Green = Cross-Sheet Link"
        ),
    )

    # ==================== SECTION 1: KEY INPUTS & POLICY TOGGLES (Left) + WACC BUILD (Right) ====================
    write_section_header(ws, r, 3, "KEY MODEL ASSUMPTIONS & TOGGLES (Editable)")
    write_section_header(ws, r, 7, "WEIGHTED AVERAGE COST OF CAPITAL (WACC)", start_col=5)
    r += 1
    top_r = r

    # Left: Inputs / Toggles
    left_inputs = [
        ("Current Share Price ($)", "dcf.price", pkg.market.price, FMT_PRICE),
        ("Diluted Shares (M) [Link]", "dcf.shares", None, FMT_NUM_M),
        ("Include Operating Leases (TRUE/FALSE)", "dcf.toggle_leases", a.include_operating_leases, "General"),
        ("Mid-Year Discounting (TRUE/FALSE)", "dcf.toggle_midyear", a.mid_year_convention, "General"),
        ("Effective Tax Rate %", "dcf.tax_rate", a.tax_rate, FMT_PCT),
        ("D&A % of Revenue", "dcf.da_pct", a.da_pct_rev, FMT_PCT),
        ("CapEx % of Revenue", "dcf.capex_pct", a.capex_pct_rev, FMT_PCT),
        ("Operating NWC % of Revenue", "dcf.nwc_pct", a.nwc_pct_rev, FMT_PCT),
        ("Terminal Growth Rate (g)", "dcf.terminal_g", a.terminal_growth_rate, FMT_PCT2),
        ("Exit EV/EBITDA Multiple", "dcf.exit_mult", a.exit_ebitda_multiple, FMT_MULT),
    ]
    for offset, (lbl, key, val, fmt) in enumerate(left_inputs):
        rr = top_r + offset
        lc = ws.cell(row=rr, column=1, value=lbl)
        lc.font = FONT_LABEL
        lc.border = BORDER_DATA
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=2)
        ws.cell(row=rr, column=2).border = BORDER_DATA
        if key == "dcf.shares":
            _set_formula(ws, reg, rr, 3, f'={reg.xref(f"hist.{ltm_lbl}.diluted_shares")}', fmt, is_link=True, key=key)
        else:
            _set_input(
                ws, reg, rr, 3, val, fmt,
                highlight_bg=True,
                bold=(key.startswith("dcf.toggle") or key in ("dcf.terminal_g", "dcf.exit_mult")),
                key=key,
                align=ALIGN_CENTER if fmt == "General" else ALIGN_RIGHT,
            )
        ws.row_dimensions[rr].height = 17

    # Right: WACC Build
    def wrow(offset: int, lbl: str, col_val_fn, is_header_bold: bool = False):
        rr = top_r + offset
        ws.merge_cells(start_row=rr, start_column=5, end_row=rr, end_column=6)
        lc = ws.cell(row=rr, column=5, value=lbl)
        lc.font = FONT_LABEL_BOLD if is_header_bold else FONT_LABEL
        lc.border = BORDER_TOTAL if is_header_bold else BORDER_DATA
        ws.cell(row=rr, column=6).border = BORDER_TOTAL if is_header_bold else BORDER_DATA
        if is_header_bold:
            lc.fill = FILL_SUBTOTAL
            ws.cell(row=rr, column=6).fill = FILL_SUBTOTAL
        col_val_fn(rr)

    wrow(0, "Risk-Free Rate (10Y Treasury)", lambda rr: _set_input(ws, reg, rr, 7, a.risk_free_rate, FMT_PCT2, highlight_bg=True, key="dcf.rf"))
    wrow(1, "Equity Risk Premium (ERP)", lambda rr: _set_input(ws, reg, rr, 7, a.equity_risk_premium, FMT_PCT2, highlight_bg=True, key="dcf.erp"))
    wrow(2, "Beta (Levered)", lambda rr: _set_input(ws, reg, rr, 7, a.beta, FMT_DEC3, highlight_bg=True, key="dcf.beta"))
    wrow(3, "Cost of Equity (Ke = Rf + β×ERP)", lambda rr: _set_formula(ws, reg, rr, 7, f'={reg.ref("dcf.rf")}+{reg.ref("dcf.beta")}*{reg.ref("dcf.erp")}', FMT_PCT2, bold=True, key="dcf.ke", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL))
    wrow(4, "Pre-Tax Cost of Debt (Kd)", lambda rr: _set_input(ws, reg, rr, 7, a.pretax_cost_of_debt, FMT_PCT2, highlight_bg=True, key="dcf.kd_pretax"))
    wrow(5, "After-Tax Cost of Debt", lambda rr: _set_formula(ws, reg, rr, 7, f'={reg.ref("dcf.kd_pretax")}*(1-{reg.ref("dcf.tax_rate")})', FMT_PCT2, bold=True, key="dcf.kd_after"))
    wrow(6, "Market Equity Value ($M)", lambda rr: _set_formula(ws, reg, rr, 7, f'={reg.ref("dcf.price")}*{reg.ref("dcf.shares")}', FMT_USD_M, key="dcf.mkt_cap"))
    wrow(7, "Total Debt Used ($M) [Lease Toggle]", lambda rr: _set_formula(ws, reg, rr, 7, f'=IF({reg.ref("dcf.toggle_leases")},{reg.xref(f"hist.{ltm_lbl}.debt_incl_leases")},{reg.xref(f"hist.{ltm_lbl}.debt_excl_leases")})', FMT_USD_M, is_link=True, key="dcf.debt_used"))
    wrow(8, "Equity Weight / Debt Weight", lambda rr: _set_formula(ws, reg, rr, 7, f'={reg.ref("dcf.mkt_cap")}/({reg.ref("dcf.mkt_cap")}+{reg.ref("dcf.debt_used")}+{reg.xref(f"hist.{ltm_lbl}.pref")})', FMT_PCT, is_link=True, key="dcf.we"))
    wrow(9, "WACC (Weighted Avg. Cost of Capital)", lambda rr: _set_formula(
        ws, reg, rr, 7,
        f'=({reg.ref("dcf.we")}*{reg.ref("dcf.ke")})+(({reg.ref("dcf.debt_used")}/({reg.ref("dcf.mkt_cap")}+{reg.ref("dcf.debt_used")}+{reg.xref(f"hist.{ltm_lbl}.pref")}))*{reg.ref("dcf.kd_after")})+(({reg.xref(f"hist.{ltm_lbl}.pref")}/({reg.ref("dcf.mkt_cap")}+{reg.ref("dcf.debt_used")}+{reg.xref(f"hist.{ltm_lbl}.pref")}))*{reg.ref("dcf.kd_after")})',
        FMT_PCT2, is_link=True, bold=True, key="dcf.wacc", border=BORDER_TOTAL, fill=FILL_SUBTOTAL
    ), is_header_bold=True)

    r = top_r + len(left_inputs) + 1

    # ==================== SECTION 2: 5-YEAR UNLEVERED FREE CASH FLOW PROJECTION ====================
    write_section_header(ws, r, max_col, "5-YEAR UNLEVERED FREE CASH FLOW (UFCF) PROJECTION (USD Millions)")
    r += 1
    proj_headers = ["Line Item ($M)", f"Base {ltm_lbl}", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5"]
    for ci, h in enumerate(proj_headers, start=1):
        hc = ws.cell(row=r, column=ci, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_LEFT if ci == 1 else ALIGN_RIGHT
    ws.row_dimensions[r].height = 20
    r += 1

    # Row-by-row projection schedule
    def label_cell(rr: int, txt: str, bold: bool = False, italic: bool = False, fill=None, border=BORDER_DATA):
        c = ws.cell(row=rr, column=1, value=txt)
        c.font = FONT_LABEL_BOLD if bold else (FONT_LABEL_ITALIC if italic else FONT_LABEL)
        c.alignment = ALIGN_LEFT
        c.border = border
        if fill:
            c.fill = fill

    # Revenue Growth % (Editable inputs Y1-Y5)
    rg_row = r
    label_cell(r, "Revenue Growth % (Input)", italic=True)
    ws.cell(row=r, column=2, value="—").alignment = ALIGN_CENTER
    ws.cell(row=r, column=2).border = BORDER_DATA
    for i in range(5):
        _set_input(ws, reg, r, 3 + i, a.revenue_growth[i], FMT_PCT, highlight_bg=True, key=f"dcf.rg.y{i+1}")
    r += 1

    # Revenue
    rev_row = r
    label_cell(r, "Revenue", bold=True, fill=FILL_SUBTOTAL, border=BORDER_SUBTOTAL)
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.revenue")}', FMT_USD_M, is_link=True, bold=True, key="dcf.rev.base", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
    for i in range(5):
        prev_ref = reg.ref("dcf.rev.base") if i == 0 else reg.ref(f"dcf.rev.y{i}")
        _set_formula(ws, reg, r, 3 + i, f'={prev_ref}*(1+{reg.ref(f"dcf.rg.y{i+1}")})', FMT_USD_M, bold=True, key=f"dcf.rev.y{i+1}", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
    r += 1

    # EBIT Margin % (Editable inputs Y1-Y5)
    em_row = r
    label_cell(r, "EBIT Margin % (Input)", italic=True)
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.ebit_margin")}', FMT_PCT, is_link=True)
    for i in range(5):
        _set_input(ws, reg, r, 3 + i, a.ebit_margin[i], FMT_PCT, highlight_bg=True, key=f"dcf.em.y{i+1}")
    r += 1

    # EBIT
    label_cell(r, "Operating Income (EBIT)", bold=True)
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.ebit")}', FMT_USD_M, is_link=True, bold=True, key="dcf.ebit.base")
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.rev.y{i+1}")}*{reg.ref(f"dcf.em.y{i+1}")}', FMT_USD_M, bold=True, key=f"dcf.ebit.y{i+1}")
    r += 1

    # Taxes on EBIT
    label_cell(r, "  Less: Taxes on EBIT")
    ws.cell(row=r, column=2, value="").border = BORDER_DATA
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'=MAX(0,{reg.ref(f"dcf.ebit.y{i+1}")}*{reg.ref("dcf.tax_rate", abs_col=True, abs_row=True)})', FMT_USD_M, key=f"dcf.tax.y{i+1}")
    r += 1

    # NOPAT
    label_cell(r, "NOPAT (Unlevered Net Income)", bold=True, fill=FILL_SUBTOTAL, border=BORDER_SUBTOTAL)
    ws.cell(row=r, column=2, value="").border = BORDER_SUBTOTAL
    ws.cell(row=r, column=2).fill = FILL_SUBTOTAL
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.ebit.y{i+1}")}-{reg.ref(f"dcf.tax.y{i+1}")}', FMT_USD_M, bold=True, key=f"dcf.nopat.y{i+1}", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
    r += 1

    # D&A
    label_cell(r, "  Plus: Depreciation & Amortization")
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.da_memo")}', FMT_USD_M, is_link=True, key="dcf.da.base")
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.rev.y{i+1}")}*{reg.ref("dcf.da_pct", abs_col=True, abs_row=True)}', FMT_USD_M, key=f"dcf.da.y{i+1}")
    r += 1

    # CapEx
    label_cell(r, "  Less: Capital Expenditures (CapEx)")
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.capex")}', FMT_USD_M, is_link=True, key="dcf.capex.base")
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.rev.y{i+1}")}*{reg.ref("dcf.capex_pct", abs_col=True, abs_row=True)}', FMT_USD_M, key=f"dcf.capex.y{i+1}")
    r += 1

    # Operating NWC Balance
    label_cell(r, "Memo: Operating NWC Balance", italic=True)
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.op_nwc")}', FMT_USD_M, is_link=True, key="dcf.nwc.base")
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.rev.y{i+1}")}*{reg.ref("dcf.nwc_pct", abs_col=True, abs_row=True)}', FMT_USD_M, key=f"dcf.nwc.y{i+1}")
    r += 1

    # Change in NWC (Positive = Cash Outflow)
    label_cell(r, "  Less: Change in Operating NWC")
    ws.cell(row=r, column=2, value="").border = BORDER_DATA
    for i in range(5):
        prev_nwc_ref = reg.ref("dcf.nwc.base") if i == 0 else reg.ref(f"dcf.nwc.y{i}")
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.nwc.y{i+1}")}-{prev_nwc_ref}', FMT_USD_M, key=f"dcf.dnwc.y{i+1}")
    r += 1

    # UFCF
    label_cell(r, "Unlevered Free Cash Flow (UFCF)", bold=True, fill=FILL_SUBTOTAL, border=BORDER_TOTAL)
    ws.cell(row=r, column=2, value="").border = BORDER_TOTAL
    ws.cell(row=r, column=2).fill = FILL_SUBTOTAL
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.nopat.y{i+1}")}+{reg.ref(f"dcf.da.y{i+1}")}-{reg.ref(f"dcf.capex.y{i+1}")}-{reg.ref(f"dcf.dnwc.y{i+1}")}', FMT_USD_M, bold=True, key=f"dcf.ufcf.y{i+1}", border=BORDER_TOTAL, fill=FILL_SUBTOTAL)
    r += 1

    # Projected EBITDA memo
    label_cell(r, "Memo: Projected EBITDA (EBIT + D&A)", italic=True)
    _set_formula(ws, reg, r, 2, f'={reg.xref(f"hist.{ltm_lbl}.ebitda")}', FMT_USD_M, is_link=True, key="dcf.ebitda.base")
    for i in range(5):
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.ebit.y{i+1}")}+{reg.ref(f"dcf.da.y{i+1}")}', FMT_USD_M, key=f"dcf.ebitda.y{i+1}")
    r += 1

    # Discount Period (responds live to Mid-Year toggle!)
    label_cell(r, "Discount Period (Mid-Year Toggle)", italic=True)
    ws.cell(row=r, column=2, value="").border = BORDER_DATA
    for i in range(5):
        yr = i + 1
        _set_formula(ws, reg, r, 3 + i, f'=IF({reg.ref("dcf.toggle_midyear", abs_col=True, abs_row=True)},{yr}-0.5,{yr})', FMT_DEC2, key=f"dcf.period.y{yr}")
    r += 1

    # Discount Factor
    label_cell(r, "Discount Factor", italic=True)
    ws.cell(row=r, column=2, value="").border = BORDER_DATA
    for i in range(5):
        yr = i + 1
        _set_formula(ws, reg, r, 3 + i, f'=1/((1+{reg.ref("dcf.wacc", abs_col=True, abs_row=True)})^{reg.ref(f"dcf.period.y{yr}")})', FMT_DEC3, key=f"dcf.df.y{yr}")
    r += 1

    # PV of UFCF
    label_cell(r, "Present Value of UFCF", bold=True, fill=FILL_SUBTOTAL, border=BORDER_TOTAL)
    ws.cell(row=r, column=2, value="").border = BORDER_TOTAL
    ws.cell(row=r, column=2).fill = FILL_SUBTOTAL
    for i in range(5):
        yr = i + 1
        _set_formula(ws, reg, r, 3 + i, f'={reg.ref(f"dcf.ufcf.y{yr}")}*{reg.ref(f"dcf.df.y{yr}")}', FMT_USD_M, bold=True, key=f"dcf.pv_ufcf.y{yr}", border=BORDER_TOTAL, fill=FILL_SUBTOTAL)
    r += 2

    # ==================== SECTION 3: TERMINAL VALUE & IMPLIED SHARE PRICE BRIDGES ====================
    write_section_header(ws, r, 3, "TERMINAL VALUE — PERPETUITY GROWTH METHOD")
    write_section_header(ws, r, 7, "TERMINAL VALUE — EXIT EV/EBITDA MULTIPLE", start_col=5)
    r += 1
    tv_start_r = r

    def tv_row(offset: int, col_lbl: int, lbl: str, col_val: int, formula: str, fmt: str, key: str, bold: bool = False, total: bool = False, is_link: bool = False):
        rr = tv_start_r + offset
        ws.merge_cells(start_row=rr, start_column=col_lbl, end_row=rr, end_column=col_lbl + 1)
        lc = ws.cell(row=rr, column=col_lbl, value=lbl)
        lc.font = FONT_LABEL_BOLD if bold else FONT_LABEL
        border = BORDER_TOTAL if total else (BORDER_SUBTOTAL if bold else BORDER_DATA)
        fill = FILL_SUBTOTAL if (bold or total) else None
        lc.border = border
        ws.cell(row=rr, column=col_lbl + 1).border = border
        if fill:
            lc.fill = fill
            ws.cell(row=rr, column=col_lbl + 1).fill = fill
        _set_formula(ws, reg, rr, col_val, formula, fmt, is_link=is_link, bold=bold, key=key, border=border, fill=fill)

    pv_range = reg.range_ref("dcf.pv_ufcf.y1", "dcf.pv_ufcf.y5")
    u5 = reg.ref("dcf.ufcf.y5")
    e5 = reg.ref("dcf.ebitda.y5")
    wc = reg.ref("dcf.wacc")
    tg = reg.ref("dcf.terminal_g")
    xm = reg.ref("dcf.exit_mult")
    debt_u = reg.ref("dcf.debt_used")
    pref_x = reg.xref(f"hist.{ltm_lbl}.pref")
    mi_x = reg.xref(f"hist.{ltm_lbl}.mi")
    cash_x = reg.xref(f"hist.{ltm_lbl}.cash_st")
    sh = reg.ref("dcf.shares")
    px = reg.ref("dcf.price")

    # Left: PGM Bridge (Mid-Year discounts perpetuity TV at 4.5, EOY at 5.0)
    my_ref = reg.ref("dcf.toggle_midyear", abs_col=True, abs_row=True)
    tv_row(0, 1, "Terminal Value (Undiscounted)", 3, f'=IF({wc}>{tg},({u5}*(1+{tg}))/({wc}-{tg}),"NM")', FMT_USD_M, "dcf.pgm.tv")
    tv_row(1, 1, "PV of Terminal Value (Mid-Yr 4.5 / EOY 5)", 3, f'=IF(ISNUMBER({reg.ref("dcf.pgm.tv")}),{reg.ref("dcf.pgm.tv")}/((1+{wc})^IF({my_ref},4.5,5)),"NM")', FMT_USD_M, "dcf.pgm.pv_tv")
    tv_row(2, 1, "PV of Explicit 5Y UFCFs", 3, f"=SUM({pv_range})", FMT_USD_M, "dcf.pgm.pv_ufcf")
    tv_row(3, 1, "Implied Enterprise Value", 3, f'=IF(ISNUMBER({reg.ref("dcf.pgm.pv_tv")}),{reg.ref("dcf.pgm.pv_ufcf")}+{reg.ref("dcf.pgm.pv_tv")},"NM")', FMT_USD_M, "dcf.pgm.ev", bold=True)
    tv_row(4, 1, "Terminal Value % of Implied EV", 3, f'=IF(AND(ISNUMBER({reg.ref("dcf.pgm.ev")}),{reg.ref("dcf.pgm.ev")}>0),{reg.ref("dcf.pgm.pv_tv")}/{reg.ref("dcf.pgm.ev")},"NM")', FMT_PCT, "dcf.pgm.tv_pct")
    tv_row(5, 1, "Less: Total Debt, Pref & MI", 3, f"=-({debt_u}+{pref_x}+{mi_x})", FMT_USD_M, "dcf.pgm.less_debt", is_link=True)
    tv_row(6, 1, "Plus: Cash & ST Investments", 3, f"={cash_x}", FMT_USD_M, "dcf.pgm.plus_cash", is_link=True)
    tv_row(7, 1, "Implied Equity Value", 3, f'=IF(ISNUMBER({reg.ref("dcf.pgm.ev")}),{reg.ref("dcf.pgm.ev")}+{reg.ref("dcf.pgm.less_debt")}+{reg.ref("dcf.pgm.plus_cash")},"NM")', FMT_USD_M, "dcf.pgm.eq", bold=True)
    tv_row(8, 1, "Implied Share Price ($)", 3, f'=IF(ISNUMBER({reg.ref("dcf.pgm.eq")}),{reg.ref("dcf.pgm.eq")}/{sh},"NM")', FMT_PRICE, "dcf.pgm.price", bold=True, total=True)
    tv_row(9, 1, "Implied Upside / (Downside)", 3, f'=IF(ISNUMBER({reg.ref("dcf.pgm.price")}),({reg.ref("dcf.pgm.price")}/{px})-1,"NM")', FMT_PCT, "dcf.pgm.upside")
    tv_row(10, 1, "Cross-Check: Implied Exit EV/EBITDA", 3, f'=IF(AND(ISNUMBER({reg.ref("dcf.pgm.tv")}),{e5}>0),{reg.ref("dcf.pgm.tv")}/{e5},"NM")', FMT_MULT, "dcf.pgm.implied_mult")

    # Right: Exit Multiple Bridge
    tv_row(0, 5, "Terminal Value (Undiscounted)", 7, f"={e5}*{xm}", FMT_USD_M, "dcf.exit.tv")
    tv_row(1, 5, "PV of Terminal Value (Year 5)", 7, f'={reg.ref("dcf.exit.tv")}/((1+{wc})^5)', FMT_USD_M, "dcf.exit.pv_tv")
    tv_row(2, 5, "PV of Explicit 5Y UFCFs", 7, f"=SUM({pv_range})", FMT_USD_M, "dcf.exit.pv_ufcf")
    tv_row(3, 5, "Implied Enterprise Value", 7, f'={reg.ref("dcf.exit.pv_ufcf")}+{reg.ref("dcf.exit.pv_tv")}', FMT_USD_M, "dcf.exit.ev", bold=True)
    tv_row(4, 5, "Terminal Value % of Implied EV", 7, f'=IF({reg.ref("dcf.exit.ev")}>0,{reg.ref("dcf.exit.pv_tv")}/{reg.ref("dcf.exit.ev")},"NM")', FMT_PCT, "dcf.exit.tv_pct")
    tv_row(5, 5, "Less: Total Debt, Pref & MI", 7, f"=-({debt_u}+{pref_x}+{mi_x})", FMT_USD_M, "dcf.exit.less_debt", is_link=True)
    tv_row(6, 5, "Plus: Cash & ST Investments", 7, f"={cash_x}", FMT_USD_M, "dcf.exit.plus_cash", is_link=True)
    tv_row(7, 5, "Implied Equity Value", 7, f'={reg.ref("dcf.exit.ev")}+{reg.ref("dcf.exit.less_debt")}+{reg.ref("dcf.exit.plus_cash")}', FMT_USD_M, "dcf.exit.eq", bold=True)
    tv_row(8, 5, "Implied Share Price ($)", 7, f'={reg.ref("dcf.exit.eq")}/{sh}', FMT_PRICE, "dcf.exit.price", bold=True, total=True)
    tv_row(9, 5, "Implied Upside / (Downside)", 7, f'=({reg.ref("dcf.exit.price")}/{px})-1', FMT_PCT, "dcf.exit.upside")
    tv_row(10, 5, "Cross-Check: Implied Perpetuity g", 7, f'=IF(({reg.ref("dcf.exit.tv")}+{u5})<>0,({reg.ref("dcf.exit.tv")}*{wc}-{u5})/({reg.ref("dcf.exit.tv")}+{u5}),"NM")', FMT_PCT2, "dcf.exit.implied_g")

    r = tv_start_r + 12

    # ==================== SECTION 4: TWO LIVE CLOSED-FORM 5×5 SENSITIVITY MATRICES ====================
    def _build_sensitivity_matrix(title: str, col_axis_deltas: list[float], base_col_key: str, axis_fmt: str, is_pgm: bool, prefix: str):
        nonlocal r
        write_section_header(ws, r, 7, title)
        r += 1
        hdr_row = r
        corner = ws.cell(row=hdr_row, column=2, value="WACC \\ g" if is_pgm else "WACC \\ Exit Mult")
        corner.font = FONT_HEADER
        corner.fill = FILL_HEADER
        corner.border = BORDER_HEADER
        corner.alignment = ALIGN_CENTER

        col_refs: list[str] = []
        for ci, delta in enumerate(col_axis_deltas):
            col_num = 3 + ci
            f_hdr = f"={reg.ref(base_col_key, abs_col=True, abs_row=True)}+({delta})"
            _set_formula(ws, reg, hdr_row, col_num, f_hdr, axis_fmt, bold=True, border=BORDER_HEADER, fill=FILL_HEADER)
            ws.cell(row=hdr_row, column=col_num).alignment = ALIGN_CENTER
            col_refs.append(f"{get_column_letter(col_num)}${hdr_row}")
        ws.row_dimensions[hdr_row].height = 19
        r += 1

        # Closed-form 5-term PV sum using live UFCF_Y1..Y5 and Period_Y1..Y5 rows!
        wacc_deltas = [-0.010, -0.005, 0.0, 0.005, 0.010]
        nd_expr = f"({reg.ref('dcf.debt_used', abs_col=True, abs_row=True)}+{pref_x}+{mi_x}-{cash_x})"
        sh_abs = reg.ref("dcf.shares", abs_col=True, abs_row=True)

        for ri, wd in enumerate(wacc_deltas):
            rr = r + ri
            w_formula = f"={reg.ref('dcf.wacc', abs_col=True, abs_row=True)}+({wd})"
            _set_formula(ws, reg, rr, 2, w_formula, FMT_PCT2, bold=True, border=BORDER_HEADER, fill=FILL_HEADER)
            w_ref = f"$B{rr}"

            pv_terms = "+".join(
                f"{reg.ref(f'dcf.ufcf.y{yr}', abs_col=True, abs_row=True)}/((1+{w_ref})^{reg.ref(f'dcf.period.y{yr}', abs_col=True, abs_row=True)})"
                for yr in range(1, 6)
            )
            u5_abs = reg.ref("dcf.ufcf.y5", abs_col=True, abs_row=True)
            e5_abs = reg.ref("dcf.ebitda.y5", abs_col=True, abs_row=True)

            for ci, c_ref in enumerate(col_refs):
                col_num = 3 + ci
                is_center = (ri == 2 and ci == 2)
                if is_pgm:
                    cell_f = (
                        f'=IF({w_ref}<={c_ref},"NM",'
                        f'((({pv_terms})+((({u5_abs}*(1+{c_ref}))/({w_ref}-{c_ref}))/((1+{w_ref})^IF({my_ref},4.5,5))))-{nd_expr})/{sh_abs})'
                    )
                else:
                    cell_f = (
                        f'=((({pv_terms})+(({e5_abs}*{c_ref})/((1+{w_ref})^5)))-{nd_expr})/{sh_abs}'
                    )
                _set_formula(
                    ws,
                    reg,
                    rr,
                    col_num,
                    cell_f,
                    FMT_PRICE,
                    is_link=True,  # References Historical Financials Pref/MI/Cash
                    bold=is_center,
                    key=f"dcf.sens.{prefix}.r{ri}c{ci}",
                    border=BORDER_CENTER if is_center else BORDER_DATA,
                    fill=FILL_CENTER if is_center else (FILL_ZEBRA if ri % 2 == 1 else None),
                )
            ws.row_dimensions[rr].height = 17
        r += 6

    _build_sensitivity_matrix(
        "SENSITIVITY MATRIX 1: IMPLIED SHARE PRICE — WACC vs. TERMINAL GROWTH RATE (g)",
        [-0.005, -0.0025, 0.0, 0.0025, 0.005],
        "dcf.terminal_g",
        FMT_PCT2,
        is_pgm=True,
        prefix="pgm",
    )
    _build_sensitivity_matrix(
        "SENSITIVITY MATRIX 2: IMPLIED SHARE PRICE — WACC vs. EXIT EV/EBITDA MULTIPLE",
        [-2.0, -1.0, 0.0, 1.0, 2.0],
        "dcf.exit_mult",
        FMT_MULT,
        is_pgm=False,
        prefix="exit",
    )

    # ==================== SECTION 5: LIVE BEAR / BASE / BULL SCENARIO ENGINE ====================
    if pkg.scenarios:
        write_section_header(ws, r, 7, "SCENARIO ANALYSIS ENGINE — BEAR / BASE / BULL (LIVE CAPM & 5-YEAR DCF)")
        r += 1
        nd_expr_s = f"({reg.ref('dcf.debt_used', abs_col=True, abs_row=True)}+{pref_x}+{mi_x}-{cash_x})"
        sh_abs_s = reg.ref("dcf.shares", abs_col=True, abs_row=True)
        we_abs = reg.ref("dcf.we", abs_col=True, abs_row=True)
        rf_abs = reg.ref("dcf.rf", abs_col=True, abs_row=True)
        erp_abs = reg.ref("dcf.erp", abs_col=True, abs_row=True)
        kd_abs = reg.ref("dcf.kd_after", abs_col=True, abs_row=True)
        tax_abs = reg.ref("dcf.tax_rate", abs_col=True, abs_row=True)
        da_abs = reg.ref("dcf.da_pct", abs_col=True, abs_row=True)
        cx_abs = reg.ref("dcf.capex_pct", abs_col=True, abs_row=True)
        nwc_abs = reg.ref("dcf.nwc_pct", abs_col=True, abs_row=True)
        rev0_abs = reg.ref("dcf.rev.base", abs_col=True, abs_row=True)
        nwc0_abs = reg.ref("dcf.nwc.base", abs_col=True, abs_row=True)
        beta_abs = reg.ref("dcf.beta", abs_col=True, abs_row=True)
        tg_abs = reg.ref("dcf.terminal_g", abs_col=True, abs_row=True)
        xm_abs = reg.ref("dcf.exit_mult", abs_col=True, abs_row=True)
        active_sc = pkg.active_scenario if pkg.active_scenario in ("bear", "base", "bull") else "base"

        for sc in pkg.scenarios:
            cid = sc.case
            is_active = cid == active_sc

            sub = ws.cell(row=r, column=1, value=f"{sc.label.upper()}" + (" (ACTIVE MAIN DCF LINK)" if is_active else " (LIVE SCENARIO MODEL)"))
            sub.font = FONT_HEADER
            sub.fill = FILL_HEADER
            sub.border = BORDER_HEADER
            sub.alignment = ALIGN_LEFT
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
            for cc in range(1, 8):
                ws.cell(row=r, column=cc).fill = FILL_HEADER
                ws.cell(row=r, column=cc).border = BORDER_HEADER
            ws.row_dimensions[r].height = 17
            r += 1

            if is_active:
                # Link summary outputs directly to main DCF & WACC block
                summary_cols = [
                    ("WACC", f'={reg.ref("dcf.wacc")}', FMT_PCT2, "wacc"),
                    ("Yr 5 Rev ($M)", f'={reg.ref("dcf.rev.y5")}', FMT_USD_M, "yr5_rev"),
                    ("Yr 5 EBITDA ($M)", f'={reg.ref("dcf.ebitda.y5")}', FMT_USD_M, "yr5_ebitda"),
                    ("PGM Price ($)", f'={reg.ref("dcf.pgm.price")}', FMT_PRICE, "pgm_price"),
                    ("Exit Price ($)", f'={reg.ref("dcf.exit.price")}', FMT_PRICE, "exit_price"),
                    ("Blended Price ($)", f'=({reg.ref("dcf.pgm.price")}+{reg.ref("dcf.exit.price")})/2', FMT_PRICE, "blended"),
                ]
                ws.cell(row=r, column=1, value="Summary Metric").font = FONT_LABEL_BOLD
                ws.cell(row=r, column=1).border = BORDER_DATA
                for ci, (hl, _, _, _) in enumerate(summary_cols, start=2):
                    hc = ws.cell(row=r, column=ci, value=hl)
                    hc.font = FONT_LABEL_BOLD
                    hc.alignment = ALIGN_RIGHT
                    hc.border = BORDER_DATA
                ws.row_dimensions[r].height = 15.5
                r += 1
                ws.cell(row=r, column=1, value=sc.label).font = FONT_LABEL_BOLD
                ws.cell(row=r, column=1).border = BORDER_SUBTOTAL
                ws.cell(row=r, column=1).fill = FILL_SUBTOTAL
                for ci, (_, fml, fmt, k_suf) in enumerate(summary_cols, start=2):
                    _set_formula(ws, reg, r, ci, fml, fmt, is_link=False, bold=(k_suf == "blended"), key=f"dcf.scen.{cid}.{k_suf}", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
                ws.row_dimensions[r].height = 16.5
                r += 2
                continue

            # Non-active scenario: write live inputs + compact 5Y schedule + exact valuation formulas
            use_deltas = (active_sc == "base")
            if use_deltas:
                hdr_labels = ["Deltas vs. Base", "Rev Δ", "EBIT Mgn Δ", "Beta Δ", "Term. g Δ", "Exit Mult Δ", "—"]
                for ci, hl in enumerate(hdr_labels, start=1):
                    hc = ws.cell(row=r, column=ci, value=hl)
                    hc.font = FONT_LABEL_BOLD
                    hc.alignment = ALIGN_LEFT if ci == 1 else ALIGN_RIGHT
                    hc.border = BORDER_DATA
                ws.row_dimensions[r].height = 15.5
                r += 1
                ws.cell(row=r, column=1, value=f"{sc.label} Inputs").font = FONT_LABEL_ITALIC
                ws.cell(row=r, column=1).border = BORDER_DATA
                _set_input(ws, reg, r, 2, sc.rev_growth_delta, FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.d_rg")
                _set_input(ws, reg, r, 3, sc.ebit_margin_delta, FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.d_em")
                _set_input(ws, reg, r, 4, sc.beta_delta, FMT_DEC2, highlight_bg=True, key=f"dcf.scen.{cid}.d_beta")
                _set_input(ws, reg, r, 5, sc.terminal_g_delta, FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.d_tg")
                _set_input(ws, reg, r, 6, sc.exit_multiple_delta, FMT_MULT, highlight_bg=True, key=f"dcf.scen.{cid}.d_xm")
                ws.cell(row=r, column=7, value="").border = BORDER_DATA
                ws.row_dimensions[r].height = 15.5
                r += 1

                beta_f = f"=MAX(0.3,{beta_abs}+{reg.ref(f'dcf.scen.{cid}.d_beta')})"
                _set_formula(ws, reg, r, 2, beta_f, FMT_DEC3, key=f"dcf.scen.{cid}.beta")
                ke_f = f"={rf_abs}+{reg.ref(f'dcf.scen.{cid}.beta')}*{erp_abs}"
                _set_formula(ws, reg, r, 3, ke_f, FMT_PCT2, key=f"dcf.scen.{cid}.ke")
                wacc_f = f"=({we_abs}*{reg.ref(f'dcf.scen.{cid}.ke')})+((1-{we_abs})*{kd_abs})"
                _set_formula(ws, reg, r, 4, wacc_f, FMT_PCT2, bold=True, key=f"dcf.scen.{cid}.wacc")
                tg_f = f"=MIN({reg.ref(f'dcf.scen.{cid}.wacc')}-0.01,MAX(0.005,{tg_abs}+{reg.ref(f'dcf.scen.{cid}.d_tg')}))"
                _set_formula(ws, reg, r, 5, tg_f, FMT_PCT2, key=f"dcf.scen.{cid}.tg")
                xm_f = f"=MAX(3,{xm_abs}+{reg.ref(f'dcf.scen.{cid}.d_xm')})"
                _set_formula(ws, reg, r, 6, xm_f, FMT_MULT, key=f"dcf.scen.{cid}.xm")
                lbl_c = ws.cell(row=r, column=1, value="β / Ke / WACC / g / Mult")
                lbl_c.font = FONT_LABEL_ITALIC
                lbl_c.border = BORDER_DATA
                ws.cell(row=r, column=7, value="").border = BORDER_DATA
                ws.row_dimensions[r].height = 15.5
                r += 1
            else:
                # Active scenario is Bear or Bull -> store explicit blue assumptions for this non-active case
                for ci, hl in enumerate(["Explicit Inputs", "Beta", "Term. g", "Exit Mult", "—", "—", "—"], start=1):
                    hc = ws.cell(row=r, column=ci, value=hl)
                    hc.font = FONT_LABEL_BOLD
                    hc.alignment = ALIGN_LEFT if ci == 1 else ALIGN_RIGHT
                    hc.border = BORDER_DATA
                r += 1
                ws.cell(row=r, column=1, value=f"{sc.label} Inputs").font = FONT_LABEL_ITALIC
                ws.cell(row=r, column=1).border = BORDER_DATA
                _set_input(ws, reg, r, 2, sc.assumptions.beta, FMT_DEC3, highlight_bg=True, key=f"dcf.scen.{cid}.beta")
                _set_input(ws, reg, r, 3, sc.assumptions.terminal_growth_rate, FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.tg")
                _set_input(ws, reg, r, 4, sc.assumptions.exit_ebitda_multiple, FMT_MULT, highlight_bg=True, key=f"dcf.scen.{cid}.xm")
                ke_f = f"={rf_abs}+{reg.ref(f'dcf.scen.{cid}.beta')}*{erp_abs}"
                _set_formula(ws, reg, r, 5, ke_f, FMT_PCT2, key=f"dcf.scen.{cid}.ke")
                wacc_f = f"=({we_abs}*{reg.ref(f'dcf.scen.{cid}.ke')})+((1-{we_abs})*{kd_abs})"
                _set_formula(ws, reg, r, 6, wacc_f, FMT_PCT2, bold=True, key=f"dcf.scen.{cid}.wacc")
                ws.cell(row=r, column=7, value="").border = BORDER_DATA
                r += 1

                ws.cell(row=r, column=1, value="Rev Growth Y1–Y5").font = FONT_LABEL_ITALIC
                ws.cell(row=r, column=1).border = BORDER_DATA
                ws.cell(row=r, column=2, value="—").alignment = ALIGN_CENTER
                ws.cell(row=r, column=2).border = BORDER_DATA
                for i in range(5):
                    _set_input(ws, reg, r, 3 + i, sc.assumptions.revenue_growth[i], FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.rg.y{i+1}")
                r += 1
                ws.cell(row=r, column=1, value="EBIT Margin Y1–Y5").font = FONT_LABEL_ITALIC
                ws.cell(row=r, column=1).border = BORDER_DATA
                ws.cell(row=r, column=2, value="—").alignment = ALIGN_CENTER
                ws.cell(row=r, column=2).border = BORDER_DATA
                for i in range(5):
                    _set_input(ws, reg, r, 3 + i, sc.assumptions.ebit_margin[i], FMT_PCT2, highlight_bg=True, key=f"dcf.scen.{cid}.em.y{i+1}")
                r += 1

            # Compact 4-row × 5-year live projection block
            sc_wacc_ref = reg.ref(f"dcf.scen.{cid}.wacc", abs_col=True, abs_row=True)
            sc_tg_ref = reg.ref(f"dcf.scen.{cid}.tg", abs_col=True, abs_row=True)
            sc_xm_ref = reg.ref(f"dcf.scen.{cid}.xm", abs_col=True, abs_row=True)

            # Row 1: Revenue
            ws.cell(row=r, column=1, value="Revenue ($M)").font = FONT_LABEL
            ws.cell(row=r, column=1).border = BORDER_DATA
            ws.cell(row=r, column=2, value="").border = BORDER_DATA
            for i in range(5):
                yr = i + 1
                prev_r = rev0_abs if i == 0 else reg.ref(f"dcf.scen.{cid}.rev.y{i}")
                if use_deltas:
                    g_expr = f"MIN(0.6,MAX(-0.35,{reg.ref(f'dcf.rg.y{yr}', abs_col=True, abs_row=True)}+{reg.ref(f'dcf.scen.{cid}.d_rg', abs_col=True, abs_row=True)}))"
                else:
                    g_expr = reg.ref(f"dcf.scen.{cid}.rg.y{yr}")
                _set_formula(ws, reg, r, 3 + i, f"={prev_r}*(1+{g_expr})", FMT_USD_M, key=f"dcf.scen.{cid}.rev.y{yr}")
            ws.row_dimensions[r].height = 15.5
            r += 1

            # Row 2: EBIT
            ws.cell(row=r, column=1, value="EBIT ($M)").font = FONT_LABEL
            ws.cell(row=r, column=1).border = BORDER_DATA
            ws.cell(row=r, column=2, value="").border = BORDER_DATA
            for i in range(5):
                yr = i + 1
                if use_deltas:
                    m_expr = f"MIN(0.75,MAX(-0.2,{reg.ref(f'dcf.em.y{yr}', abs_col=True, abs_row=True)}+{reg.ref(f'dcf.scen.{cid}.d_em', abs_col=True, abs_row=True)}))"
                else:
                    m_expr = reg.ref(f"dcf.scen.{cid}.em.y{yr}")
                _set_formula(ws, reg, r, 3 + i, f"={reg.ref(f'dcf.scen.{cid}.rev.y{yr}')}*{m_expr}", FMT_USD_M, key=f"dcf.scen.{cid}.ebit.y{yr}")
            ws.row_dimensions[r].height = 15.5
            r += 1

            # Row 3: UFCF
            ws.cell(row=r, column=1, value="UFCF ($M)").font = FONT_LABEL
            ws.cell(row=r, column=1).border = BORDER_DATA
            ws.cell(row=r, column=2, value="").border = BORDER_DATA
            for i in range(5):
                yr = i + 1
                eb_r = reg.ref(f"dcf.scen.{cid}.ebit.y{yr}")
                rv_r = reg.ref(f"dcf.scen.{cid}.rev.y{yr}")
                prev_nwc = nwc0_abs if i == 0 else f"({reg.ref(f'dcf.scen.{cid}.rev.y{i}')}*{nwc_abs})"
                ufcf_f = f"=({eb_r}-MAX(0,{eb_r}*{tax_abs}))+{rv_r}*({da_abs}-{cx_abs})-({rv_r}*{nwc_abs}-{prev_nwc})"
                _set_formula(ws, reg, r, 3 + i, ufcf_f, FMT_USD_M, key=f"dcf.scen.{cid}.ufcf.y{yr}")
            ws.row_dimensions[r].height = 15.5
            r += 1

            # Row 4: PV of UFCF
            ws.cell(row=r, column=1, value="PV of UFCF ($M)").font = FONT_LABEL
            ws.cell(row=r, column=1).border = BORDER_DATA
            ws.cell(row=r, column=2, value="").border = BORDER_DATA
            for i in range(5):
                yr = i + 1
                uf_r = reg.ref(f"dcf.scen.{cid}.ufcf.y{yr}")
                pd_r = reg.ref(f"dcf.period.y{yr}", abs_col=True, abs_row=True)
                _set_formula(ws, reg, r, 3 + i, f"={uf_r}/((1+{sc_wacc_ref})^{pd_r})", FMT_USD_M, key=f"dcf.scen.{cid}.pv.y{yr}")
            ws.row_dimensions[r].height = 15.5
            r += 1

            # Summary Row
            pv_rng = reg.range_ref(f"dcf.scen.{cid}.pv.y1", f"dcf.scen.{cid}.pv.y5")
            u5_s = reg.ref(f"dcf.scen.{cid}.ufcf.y5")
            rv5_s = reg.ref(f"dcf.scen.{cid}.rev.y5")
            eb5_s = reg.ref(f"dcf.scen.{cid}.ebit.y5")
            ws.cell(row=r, column=1, value=f"{sc.label} Valuation").font = FONT_LABEL_BOLD
            ws.cell(row=r, column=1).border = BORDER_SUBTOTAL
            ws.cell(row=r, column=1).fill = FILL_SUBTOTAL
            _set_formula(ws, reg, r, 2, f"={rv5_s}", FMT_USD_M, key=f"dcf.scen.{cid}.yr5_rev", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
            _set_formula(ws, reg, r, 3, f"={eb5_s}+{rv5_s}*{da_abs}", FMT_USD_M, key=f"dcf.scen.{cid}.yr5_ebitda", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
            pgm_s_f = f"=IF({sc_wacc_ref}>{sc_tg_ref},((SUM({pv_rng})+((({u5_s}*(1+{sc_tg_ref}))/({sc_wacc_ref}-{sc_tg_ref}))/((1+{sc_wacc_ref})^IF({my_ref},4.5,5))))-{nd_expr_s})/{sh_abs_s},\"NM\")"
            exit_s_f = f"=((SUM({pv_rng})+(({reg.ref(f'dcf.scen.{cid}.yr5_ebitda')}*{sc_xm_ref})/((1+{sc_wacc_ref})^5)))-{nd_expr_s})/{sh_abs_s}"
            _set_formula(ws, reg, r, 4, pgm_s_f, FMT_PRICE, is_link=True, bold=False, key=f"dcf.scen.{cid}.pgm_price", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
            _set_formula(ws, reg, r, 5, exit_s_f, FMT_PRICE, is_link=True, bold=False, key=f"dcf.scen.{cid}.exit_price", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
            _set_formula(ws, reg, r, 6, f"=IF(ISNUMBER({reg.ref(f'dcf.scen.{cid}.pgm_price')}),({reg.ref(f'dcf.scen.{cid}.pgm_price')}+{reg.ref(f'dcf.scen.{cid}.exit_price')})/2,\"NM\")", FMT_PRICE, bold=True, key=f"dcf.scen.{cid}.blended", border=BORDER_SUBTOTAL, fill=FILL_SUBTOTAL)
            c_lbl7 = ws.cell(row=r, column=7, value="Rev / EBITDA / PGM / Exit / Blend")
            c_lbl7.font = FONT_SMALL
            c_lbl7.border = BORDER_SUBTOTAL
            c_lbl7.fill = FILL_SUBTOTAL
            c_lbl7.alignment = ALIGN_CENTER
            ws.row_dimensions[r].height = 16.5
            r += 2

    widths = [24, 16, 16, 16, 16, 16, 16]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def _build_executive_summary(ws: Worksheet, pkg: ValuationPackage, reg: CellRegistry) -> None:
    ltm_lbl = pkg.financials.ltm_label
    max_col = 7
    configure_sheet_basics(ws, tab_color=NAVY, freeze_cell="A4")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — Institutional Valuation Summary",
        subtitle=(
            f"Generated {pkg.generated_at.strftime('%Y-%m-%d %H:%M UTC')}  |  "
            f"SEC CIK: {pkg.financials.cik}  |  Units: USD Millions ($M), Per-Share in USD ($)  |  "
            "Blue = Input · Black = Formula · Green = Cross-Sheet Link"
        ),
    )

    # Audit Status Banner using live COUNTIF formulas against Audit Log tab!
    warn_range = reg.range_ref("audit.warn.start", "audit.warn.end", cross=True)
    ws.cell(row=r, column=1, value="MODEL AUDIT STATUS").font = FONT_HEADER
    ws.cell(row=r, column=1).fill = FILL_HEADER
    ws.cell(row=r, column=1).border = BORDER_HEADER
    _set_formula(
        ws, reg, r, 2,
        f'=COUNTIF({warn_range},"WARNING")',
        '0" Warnings"',
        is_link=True, bold=True, border=BORDER_HEADER, fill=FILL_WARN if any(a.severity == Severity.WARNING for a in pkg.audit_log) else FILL_GOOD,
    )
    _set_formula(
        ws, reg, r, 3,
        f'=COUNTIF({warn_range},"ERROR")',
        '0" Errors"',
        is_link=True, bold=True, border=BORDER_HEADER, fill=FILL_GOOD,
    )
    _set_formula(
        ws, reg, r, 4,
        f'=ABS({reg.xref(f"hist.{ltm_lbl}.bal_check")})',
        '$#,##0.0" BS Δ"',
        is_link=True, bold=True, border=BORDER_HEADER, fill=FILL_GOOD,
    )
    ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=7)
    pnote = ws.cell(row=r, column=5, value=f'100% Live Formulas  |  Leases: {"INCL" if pkg.ev_bridge.include_operating_leases else "EXCL"}  |  Mid-Year: {"ON" if pkg.dcf.assumptions.mid_year_convention else "OFF"}')
    pnote.font = FONT_SMALL
    pnote.alignment = ALIGN_CENTER
    pnote.fill = FILL_HEADER
    pnote.border = BORDER_HEADER
    ws.row_dimensions[r].height = 20
    r += 2

    # ==================== EV BRIDGE (LEFT) + KEY METRICS SNAPSHOT (RIGHT) ====================
    write_section_header(ws, r, 3, "ENTERPRISE VALUE BRIDGE ($M)")
    write_section_header(ws, r, 7, "KEY VALUATION METRICS", start_col=5)
    r += 1
    ev_r = r

    ev_items = [
        ("Current Share Price ($)", lambda: f'={reg.xref("dcf.price")}', FMT_PRICE, "exec.ev.price", False),
        ("Diluted Shares Outstanding (M)", lambda: f'={reg.xref("dcf.shares")}', FMT_NUM_M, "exec.ev.shares", False),
        ("Market Capitalization", lambda: f'={reg.ref("exec.ev.price")}*{reg.ref("exec.ev.shares")}', FMT_USD_M, "exec.ev.mktcap", True),
        ("Plus: Total Debt Used", lambda: f'={reg.xref("dcf.debt_used")}', FMT_USD_M, "exec.ev.debt", False),
        ("Plus: Preferred Stock", lambda: f'={reg.xref(f"hist.{ltm_lbl}.pref")}', FMT_USD_M, "exec.ev.pref", False),
        ("Plus: Minority Interest", lambda: f'={reg.xref(f"hist.{ltm_lbl}.mi")}', FMT_USD_M, "exec.ev.mi", False),
        ("Less: Cash & ST Investments", lambda: f'=-{reg.xref(f"hist.{ltm_lbl}.cash_st")}', FMT_USD_M, "exec.ev.cash", False),
        ("Enterprise Value (EV)", lambda: f'=SUM({reg.ref("exec.ev.mktcap")}:{reg.ref("exec.ev.cash")})', FMT_USD_M, "exec.ev.total", True),
    ]
    for off, (lbl, fml_fn, fmt, key, is_tot) in enumerate(ev_items):
        rr = ev_r + off
        fml = fml_fn()
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=2)
        lc = ws.cell(row=rr, column=1, value=lbl)
        lc.font = FONT_LABEL_BOLD if is_tot else FONT_LABEL
        bdr = BORDER_TOTAL if key == "exec.ev.total" else (BORDER_SUBTOTAL if is_tot else BORDER_DATA)
        fl = FILL_SUBTOTAL if is_tot else None
        lc.border = bdr
        ws.cell(row=rr, column=2).border = bdr
        if fl:
            lc.fill = fl
            ws.cell(row=rr, column=2).fill = fl
        is_lnk = ("'" in fml)
        _set_formula(ws, reg, rr, 3, fml, fmt, is_link=is_lnk, bold=is_tot, key=key, border=bdr, fill=fl)
        ws.row_dimensions[rr].height = 17

    kpi_items = [
        ("WACC", lambda: f'={reg.xref("dcf.wacc")}', FMT_PCT2, "exec.kpi.wacc", True),
        ("LTM Revenue ($M)", lambda: f'={reg.xref(f"hist.{ltm_lbl}.revenue")}', FMT_USD_M, "exec.kpi.rev", False),
        ("LTM EBITDA ($M)", lambda: f'={reg.xref(f"hist.{ltm_lbl}.ebitda")}', FMT_USD_M, "exec.kpi.ebitda", False),
        ("LTM EV / Revenue", lambda: f'=IFERROR({reg.ref("exec.ev.total")}/{reg.ref("exec.kpi.rev")},0)', FMT_MULT, "exec.kpi.evrev", False),
        ("LTM EV / EBITDA", lambda: f'=IFERROR({reg.ref("exec.ev.total")}/{reg.ref("exec.kpi.ebitda")},0)', FMT_MULT, "exec.kpi.evebitda", False),
        ("DCF Implied Price (PGM)", lambda: f'={reg.xref("dcf.pgm.price")}', FMT_PRICE, "exec.kpi.pgm", True),
        ("DCF Implied Price (Exit Mult)", lambda: f'={reg.xref("dcf.exit.price")}', FMT_PRICE, "exec.kpi.exit", True),
        ("Peer Median EV / EBITDA", lambda: f'={reg.xref("comps.median.ev_ebitda")}' if pkg.comps.peer_tickers else "=0", FMT_MULT, "exec.kpi.peermed", False),
    ]
    for off, (lbl, fml_fn, fmt, key, is_b) in enumerate(kpi_items):
        rr = ev_r + off
        fml = fml_fn()
        ws.merge_cells(start_row=rr, start_column=5, end_row=rr, end_column=6)
        lc = ws.cell(row=rr, column=5, value=lbl)
        lc.font = FONT_LABEL_BOLD if is_b else FONT_LABEL
        bdr = BORDER_SUBTOTAL if is_b else BORDER_DATA
        fl = FILL_SUBTOTAL if is_b else None
        lc.border = bdr
        ws.cell(row=rr, column=6).border = bdr
        if fl:
            lc.fill = fl
            ws.cell(row=rr, column=6).fill = fl
        is_lnk = ("'" in fml)
        _set_formula(ws, reg, rr, 7, fml, fmt, is_link=is_lnk, bold=is_b, key=key, border=bdr, fill=fl)

    r = ev_r + len(ev_items) + 1

    # ==================== CAPITAL EFFICIENCY & CASH CONVERSION STRIP ====================
    write_section_header(ws, r, max_col, "CAPITAL EFFICIENCY & CASH CONVERSION (LIVE FORMULAS)")
    r += 1
    ce_headers = ["LTM NOPAT ($M)", "Invested Cap. ($M)", "LTM ROIC %", "ROIC − WACC", "Yr 1 UFCF / EBITDA", "LTM FCF / NI", "Status"]
    for ci, h in enumerate(ce_headers, start=1):
        hc = ws.cell(row=r, column=ci, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_CENTER
    ws.row_dimensions[r].height = 19
    r += 1

    _set_formula(ws, reg, r, 1, f'={reg.xref(f"hist.{ltm_lbl}.ebit")}*(1-{reg.xref("dcf.tax_rate")})', FMT_USD_M, is_link=True, key="exec.ce.nopat", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 2, f'={reg.xref("dcf.debt_used")}+{reg.xref(f"hist.{ltm_lbl}.pref")}+{reg.xref(f"hist.{ltm_lbl}.mi")}+{reg.xref(f"hist.{ltm_lbl}.equity")}-{reg.xref(f"hist.{ltm_lbl}.cash_st")}', FMT_USD_M, is_link=True, key="exec.ce.ic", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 3, f'=IF({reg.ref("exec.ce.ic")}>0,{reg.ref("exec.ce.nopat")}/{reg.ref("exec.ce.ic")},"NM")', FMT_PCT, bold=True, key="exec.ce.roic", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 4, f'=IF(ISNUMBER({reg.ref("exec.ce.roic")}),{reg.ref("exec.ce.roic")}-{reg.xref("dcf.wacc")},"NM")', FMT_PCT, is_link=True, bold=True, key="exec.ce.spread", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 5, f'=IF({reg.xref("dcf.ebitda.y1")}>0,{reg.xref("dcf.ufcf.y1")}/{reg.xref("dcf.ebitda.y1")},"NM")', FMT_PCT, is_link=True, bold=True, key="exec.ce.ufcf_ebitda", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 6, f'=IF({reg.xref(f"hist.{ltm_lbl}.net_income")}>0,{reg.xref(f"hist.{ltm_lbl}.lfcf")}/{reg.xref(f"hist.{ltm_lbl}.net_income")},"NM")', FMT_PCT, is_link=True, bold=True, key="exec.ce.fcf_ni", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    _set_formula(ws, reg, r, 7, f'=IF(ISNUMBER({reg.ref("exec.ce.spread")}),IF({reg.ref("exec.ce.spread")}>0,"Value-Accretive","Below WACC"),"NM")', "@", key="exec.ce.status", border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
    ws.cell(row=r, column=7).alignment = ALIGN_CENTER
    ws.row_dimensions[r].height = 18
    r += 2

    # ==================== VALUATION FOOTBALL FIELD TABLE ====================
    write_section_header(ws, r, max_col, "VALUATION SUMMARY & FOOTBALL FIELD DATA (Per Share, USD)")
    r += 1
    ff_hdr = r
    for ci, h in enumerate(["Methodology", "Low ($)", "Mid ($)", "High ($)", "Spread (High-Low)", "Mid Upside %", "Notes"], start=1):
        c = ws.cell(row=ff_hdr, column=ci, value=h)
        c.font = FONT_HEADER
        c.fill = FILL_HEADER
        c.border = BORDER_HEADER
        c.alignment = ALIGN_LEFT if ci in (1, 7) else ALIGN_RIGHT
    ws.row_dimensions[ff_hdr].height = 20
    r += 1

    ff_start = r
    # Helper formulas referencing inner 3x3 sensitivity box on DCF sheet for dynamic Football Field!
    pgm_box = reg.range_ref("dcf.sens.pgm.r1c1", "dcf.sens.pgm.r3c3", cross=True)
    exit_box = reg.range_ref("dcf.sens.exit.r1c1", "dcf.sens.exit.r3c3", cross=True)

    ff_rows = [
        ("DCF — Perpetuity Growth", f"=IFERROR(MIN({pgm_box}),0)", f'={reg.xref("dcf.pgm.price")}', f"=IFERROR(MAX({pgm_box}),0)", "±50 bps WACC, ±25 bps g"),
        ("DCF — Exit EV/EBITDA", f"=IFERROR(MIN({exit_box}),0)", f'={reg.xref("dcf.exit.price")}', f"=IFERROR(MAX({exit_box}),0)", "±50 bps WACC, ±1.0x Mult"),
        ("Comps — LTM EV/Revenue", f'=IF(ISNUMBER({reg.xref("comps.imp.ev_revenue.low")}),{reg.xref("comps.imp.ev_revenue.low")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_revenue.mid")}),{reg.xref("comps.imp.ev_revenue.mid")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_revenue.high")}),{reg.xref("comps.imp.ev_revenue.high")},0)', "Peer 25th – Med – 75th"),
        ("Comps — LTM EV/EBITDA", f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebitda.low")}),{reg.xref("comps.imp.ev_ebitda.low")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebitda.mid")}),{reg.xref("comps.imp.ev_ebitda.mid")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebitda.high")}),{reg.xref("comps.imp.ev_ebitda.high")},0)', "Peer 25th – Med – 75th"),
        ("Comps — LTM EV/EBIT", f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebit.low")}),{reg.xref("comps.imp.ev_ebit.low")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebit.mid")}),{reg.xref("comps.imp.ev_ebit.mid")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.ev_ebit.high")}),{reg.xref("comps.imp.ev_ebit.high")},0)', "Peer 25th – Med – 75th"),
        ("Comps — LTM P/E", f'=IF(ISNUMBER({reg.xref("comps.imp.pe.low")}),{reg.xref("comps.imp.pe.low")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.pe.mid")}),{reg.xref("comps.imp.pe.mid")},0)', f'=IF(ISNUMBER({reg.xref("comps.imp.pe.high")}),{reg.xref("comps.imp.pe.high")},0)', "Peer 25th – Med – 75th"),
        ("LBO — Ability-to-Pay (15–25%)", f'=IF(ISNUMBER({reg.xref("lbo.atp.25pct")}),{reg.xref("lbo.atp.25pct")},0)', f'=IF(ISNUMBER({reg.xref("lbo.atp.20pct")}),{reg.xref("lbo.atp.20pct")},0)', f'=IF(ISNUMBER({reg.xref("lbo.atp.15pct")}),{reg.xref("lbo.atp.15pct")},0)', "Max offer for 25/20/15% IRR"),
    ]
    for idx, (mlbl, f_low, f_mid, f_high, note) in enumerate(ff_rows):
        rr = ff_start + idx
        c1 = ws.cell(row=rr, column=1, value=mlbl)
        c1.font = FONT_LABEL_BOLD
        c1.border = BORDER_DATA
        _set_formula(ws, reg, rr, 2, f_low, FMT_PRICE, is_link=True)
        _set_formula(ws, reg, rr, 3, f_mid, FMT_PRICE, is_link=True, bold=True)
        _set_formula(ws, reg, rr, 4, f_high, FMT_PRICE, is_link=True)
        _set_formula(ws, reg, rr, 5, f"=MAX(0,D{rr}-B{rr})", FMT_PRICE)
        _set_formula(ws, reg, rr, 6, f'=IF(AND(ISNUMBER(C{rr}),{reg.ref("exec.ev.price", abs_col=True, abs_row=True)}>0),(C{rr}/{reg.ref("exec.ev.price", abs_col=True, abs_row=True)})-1,0)', FMT_PCT)
        c7 = ws.cell(row=rr, column=7, value=note)
        c7.font = FONT_SMALL
        c7.border = BORDER_DATA
        c7.alignment = ALIGN_LEFT
        ws.row_dimensions[rr].height = 17

    ff_end = ff_start + len(ff_rows) - 1
    r = ff_end + 2

    # ==================== SIDE-BY-SIDE BEAR / BASE / BULL SCENARIO TABLE ====================
    if pkg.scenarios:
        write_section_header(ws, r, max_col, "SCENARIO ANALYSIS: BEAR / BASE / BULL (LIVE DCF & WACC LINKS)")
        r += 1
        sc_hdrs = ["Metric", "Bear Case", "Base Case", "Bull Case", "Bull − Bear", "Notes"]
        for ci, h in enumerate(sc_hdrs, start=1):
            if ci == 6:
                ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
            hc = ws.cell(row=r, column=ci, value=h)
            hc.font = FONT_HEADER
            hc.fill = FILL_HEADER
            hc.border = BORDER_HEADER
            hc.alignment = ALIGN_LEFT if ci in (1, 6) else ALIGN_RIGHT
        ws.cell(row=r, column=7).fill = FILL_HEADER
        ws.cell(row=r, column=7).border = BORDER_HEADER
        ws.row_dimensions[r].height = 19
        r += 1

        sc_rows = [
            ("WACC", "wacc", FMT_PCT2, False, "CAPM β ± 0.10"),
            ("Yr 5 Revenue ($M)", "yr5_rev", FMT_USD_M, False, "Rev growth ± 200 bps/yr"),
            ("Yr 5 EBITDA ($M)", "yr5_ebitda", FMT_USD_M, False, "EBIT margin ± 15% rel."),
            ("DCF — PGM Price ($)", "pgm_price", FMT_PRICE, False, "Terminal g ± 50 bps"),
            ("DCF — Exit Mult Price ($)", "exit_price", FMT_PRICE, False, "Exit mult ± 15%"),
            ("Blended Implied Price ($)", "blended", FMT_PRICE, True, "50/50 PGM + Exit"),
        ]
        for lbl, suf, fmt, is_b, note in sc_rows:
            c1 = ws.cell(row=r, column=1, value=lbl)
            c1.font = FONT_LABEL_BOLD if is_b else FONT_LABEL
            bdr = BORDER_TOTAL if is_b else BORDER_DATA
            fl = FILL_SUBTOTAL if is_b else None
            c1.border = bdr
            if fl:
                c1.fill = fl
            for ci, cid in enumerate(("bear", "base", "bull"), start=2):
                _set_formula(
                    ws, reg, r, ci,
                    f'={reg.xref(f"dcf.scen.{cid}.{suf}")}',
                    fmt, is_link=True, bold=is_b,
                    key=f"exec.scen.{cid}.{suf}",
                    border=bdr, fill=fl,
                )
            _set_formula(
                ws, reg, r, 5,
                f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(B{r})),D{r}-B{r},"NM")',
                fmt, is_link=False, bold=is_b,
                border=bdr, fill=fl,
            )
            ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
            nc = ws.cell(row=r, column=6, value=note)
            nc.font = FONT_SMALL
            nc.alignment = ALIGN_LEFT
            nc.border = bdr
            ws.cell(row=r, column=7).border = bdr
            if fl:
                nc.fill = fl
                ws.cell(row=r, column=7).fill = fl
            ws.row_dimensions[r].height = 17
            r += 1

        # Upside / (Downside) row
        c1 = ws.cell(row=r, column=1, value="Blended Upside / (Downside)")
        c1.font = FONT_LABEL_BOLD
        c1.border = BORDER_DATA
        for ci, cid in enumerate(("bear", "base", "bull"), start=2):
            _set_formula(
                ws, reg, r, ci,
                f'=IF(AND(ISNUMBER({reg.ref(f"exec.scen.{cid}.blended")}),{reg.ref("exec.ev.price", True, True)}>0),({reg.ref(f"exec.scen.{cid}.blended")}/{reg.ref("exec.ev.price", True, True)})-1,"NM")',
                FMT_PCT, is_link=False, bold=True,
                key=f"exec.scen.{cid}.upside",
                border=BORDER_DATA,
            )
        _set_formula(
            ws, reg, r, 5,
            f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(B{r})),D{r}-B{r},"NM")',
            FMT_PCT, is_link=False, bold=False, border=BORDER_DATA,
        )
        ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
        nc = ws.cell(row=r, column=6, value="vs. Current Market Price")
        nc.font = FONT_SMALL
        nc.border = BORDER_DATA
        ws.cell(row=r, column=7).border = BORDER_DATA
        ws.row_dimensions[r].height = 17
        r += 2

    # Native Excel Stacked Horizontal Bar Chart (Football Field)
    chart = BarChart()
    chart.type = "bar"
    chart.grouping = "stacked"
    chart.overlap = 100
    chart.title = f"{pkg.ticker} Valuation Football Field (Implied Share Price, USD)"
    chart.y_axis.title = None
    chart.x_axis.title = "Implied Share Price ($)"
    chart.x_axis.number_format = "$#,##0"
    chart.legend = None
    chart.width = 24
    chart.height = 10.5

    cats = Reference(ws, min_col=1, min_row=ff_start, max_row=ff_end)
    low_data = Reference(ws, min_col=2, min_row=ff_hdr, max_row=ff_end)
    spread_data = Reference(ws, min_col=5, min_row=ff_hdr, max_row=ff_end)
    chart.add_data(low_data, titles_from_data=True)
    chart.add_data(spread_data, titles_from_data=True)
    chart.set_categories(cats)

    # Make base ("Low") series invisible and style "Spread" bars navy
    chart.series[0].graphicalProperties.noFill = True
    chart.series[0].graphicalProperties.line.noFill = True
    chart.series[1].graphicalProperties.solidFill = NAVY
    chart.series[1].graphicalProperties.line.solidFill = NAVY
    chart.series[1].dLbls = DataLabelList()
    chart.series[1].dLbls.showVal = False

    ws.add_chart(chart, f"A{r}")

    # Policy Notes below chart
    note_row = r + 21
    write_section_header(ws, note_row, max_col, "MODELING CONVENTIONS & POLICY DISCLOSURES")
    for idx, ptxt in enumerate(pkg.policy_notes, start=1):
        nc = ws.cell(row=note_row + idx, column=1, value=f"• {ptxt}")
        nc.font = FONT_SMALL
        nc.alignment = ALIGN_LEFT_WRAP
        ws.merge_cells(start_row=note_row + idx, start_column=1, end_row=note_row + idx, end_column=max_col)
        ws.row_dimensions[note_row + idx].height = 20

    widths = [27, 15, 16, 15, 18, 14, 24]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def _build_audit_log_sheet(ws: Worksheet, pkg: ValuationPackage, reg: CellRegistry) -> None:
    max_col = 11
    configure_sheet_basics(ws, tab_color="64748B", freeze_cell="A12")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — SEC XBRL Provenance & Audit Log",
        subtitle=(
            "Complete audit trail linking standardized financial figures back to exact US-GAAP XBRL tags, "
            "accession numbers, filing dates, and direct sec.gov links."
        ),
    )

    # Run Metadata
    meta = [
        ("Target Ticker / CIK", f"{pkg.ticker} / {pkg.financials.cik}"),
        ("SIC Classification", f"{pkg.financials.sic or 'N/A'} — {pkg.financials.sic_description or 'N/A'}"),
        ("Risk-Free Rate Source", f"{pkg.market.risk_free_rate * 100:.2f}% ({pkg.market.risk_free_source}, {pkg.market.risk_free_date or 'latest'})"),
        ("Beta Source", f"{pkg.market.beta_used:.3f} ({pkg.market.beta_source})"),
        ("OLS Beta Check (vs SPY)", f"{pkg.market.ols_beta:.3f} (R²={pkg.market.ols_r_squared:.2f}, n={pkg.market.ols_observations})" if pkg.market.ols_beta is not None else "Unavailable"),
        ("Sector Methodology Flag", pkg.financials.sector_warning or "None — standard corporate EV/EBITDA DCF eligible"),
    ]
    for lbl, val in meta:
        c_l = ws.cell(row=r, column=1, value=lbl)
        c_l.font = FONT_LABEL_BOLD
        c_l.border = BORDER_DATA
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=max_col)
        c_v = ws.cell(row=r, column=3, value=val)
        c_v.font = FONT_LABEL
        c_v.alignment = ALIGN_LEFT_WRAP
        c_v.border = BORDER_DATA
        ws.row_dimensions[r].height = 17
        r += 1

    r += 1
    write_section_header(ws, r, max_col, "WARNINGS, FALLBACKS & ACCOUNTING CHECKS")
    r += 1
    warn_headers = ["Severity", "Category", "Line Item", "Period", "Message / Disclosure", "Policy Applied"]
    warn_cols = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 8), (9, 11)]
    for h, (cs, ce) in zip(warn_headers, warn_cols):
        if cs != ce:
            ws.merge_cells(start_row=r, start_column=cs, end_row=r, end_column=ce)
        hc = ws.cell(row=r, column=cs, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_LEFT
        for cc in range(cs, ce + 1):
            ws.cell(row=r, column=cc).fill = FILL_HEADER
            ws.cell(row=r, column=cc).border = BORDER_HEADER
    ws.row_dimensions[r].height = 19
    r += 1

    if not pkg.audit_log:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=max_col)
        ws.cell(row=r, column=1, value="No warnings or fallbacks triggered.").font = FONT_LABEL_ITALIC
        reg.register("audit.warn.start", ws.title, 1, r)
        reg.register("audit.warn.end", ws.title, 1, r)
        r += 1
    else:
        reg.register("audit.warn.start", ws.title, 1, r)
        for entry in pkg.audit_log:
            sev_cell = ws.cell(row=r, column=1, value=entry.severity.value)
            sev_cell.alignment = ALIGN_CENTER
            sev_cell.border = BORDER_DATA
            if entry.severity == Severity.WARNING:
                sev_cell.fill = FILL_WARN
                sev_cell.font = Font(name="Calibri", size=10, bold=True, color=WARN_FG)
            elif entry.severity == Severity.ERROR:
                sev_cell.fill = FILL_BAD
                sev_cell.font = Font(name="Calibri", size=10, bold=True, color=BAD_FG)
            else:
                sev_cell.fill = FILL_GOOD
                sev_cell.font = Font(name="Calibri", size=10, bold=True, color=GOOD_FG)

            ws.cell(row=r, column=2, value=entry.category).font = FONT_SMALL
            ws.cell(row=r, column=3, value=entry.line_item or "—").font = FONT_SMALL
            ws.cell(row=r, column=4, value=entry.period or "—").font = FONT_SMALL
            ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=8)
            mc = ws.cell(row=r, column=5, value=entry.message)
            mc.font = FONT_SMALL
            mc.alignment = ALIGN_LEFT_WRAP
            ws.merge_cells(start_row=r, start_column=9, end_row=r, end_column=11)
            pc = ws.cell(row=r, column=9, value=entry.policy_applied or "—")
            pc.font = FONT_SMALL
            pc.alignment = ALIGN_LEFT_WRAP
            for cc in range(2, max_col + 1):
                ws.cell(row=r, column=cc).border = BORDER_DATA
            ws.row_dimensions[r].height = 22
            r += 1
        reg.register("audit.warn.end", ws.title, 1, r - 1)

    r += 1
    write_section_header(ws, r, max_col, "LINE-ITEM SEC XBRL TAG PROVENANCE LEDGER (LTM & Most Recent FY)")
    r += 1
    prov_headers = [
        "Statement", "Line Item", "Period", "Value ($M)", "Source",
        "US-GAAP Tag", "Form", "Filed", "Accession #", "Period End", "SEC Filing Link",
    ]
    for ci, h in enumerate(prov_headers, start=1):
        hc = ws.cell(row=r, column=ci, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_RIGHT if ci == 4 else ALIGN_LEFT
    ws.row_dimensions[r].height = 20
    r += 1

    # Dump provenance for LTM and latest FY across IS, BS, CF
    audit_periods = [pkg.financials.ltm_label]
    if pkg.financials.fy_labels and pkg.financials.fy_labels[-1] != pkg.financials.ltm_label:
        audit_periods.append(pkg.financials.fy_labels[-1])

    def dump_statement(stmt_name: str, obj, period_lbl: str):
        nonlocal r
        for field_name in obj.__class__.model_fields:
            cv = getattr(obj, field_name)
            first_f = cv.filings[0] if cv.filings else None
            ws.cell(row=r, column=1, value=stmt_name).font = FONT_SMALL
            ws.cell(row=r, column=2, value=cv.concept_label or field_name).font = FONT_SMALL
            ws.cell(row=r, column=3, value=period_lbl).font = FONT_SMALL
            vc = ws.cell(row=r, column=4, value=cv.value if cv.value is not None else "N/A")
            vc.font = FONT_SMALL
            vc.number_format = FMT_NUM_M if cv.unit == "SHARES_M" else FMT_USD_M
            vc.alignment = ALIGN_RIGHT
            ws.cell(row=r, column=5, value=cv.source_type.value).font = FONT_SMALL
            ws.cell(row=r, column=6, value=", ".join({f.tag for f in cv.filings}) if cv.filings else "—").font = FONT_SMALL
            ws.cell(row=r, column=7, value=first_f.form if first_f else "—").font = FONT_SMALL
            ws.cell(row=r, column=8, value=first_f.filed.isoformat() if first_f else "—").font = FONT_SMALL
            ws.cell(row=r, column=9, value=first_f.accn if first_f else "—").font = FONT_SMALL
            ws.cell(row=r, column=10, value=first_f.end.isoformat() if first_f else "—").font = FONT_SMALL
            link_c = ws.cell(row=r, column=11, value="Open Filing" if first_f else "—")
            if first_f:
                link_c.hyperlink = first_f.sec_url
                link_c.font = FONT_URL
            else:
                link_c.font = FONT_SMALL
            for cc in range(1, max_col + 1):
                ws.cell(row=r, column=cc).border = BORDER_DATA
            ws.row_dimensions[r].height = 15
            r += 1

    for pl in audit_periods:
        dump_statement("Income Statement", pkg.financials.income_statement[pl], pl)
        dump_statement("Balance Sheet", pkg.financials.balance_sheet[pl], pl)
        dump_statement("Cash Flow", pkg.financials.cash_flow[pl], pl)

    widths = [17, 32, 10, 14, 15, 38, 9, 12, 22, 12, 14]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def build_valuation_workbook(pkg: ValuationPackage, output_path: Path) -> WorkbookBuildResult:
    """Build and save the complete 7-tab auditable Excel workbook."""
    from valuation.export.lbo_mc_sheets import build_lbo_sheet, build_monte_carlo_sheet

    wb = Workbook()
    # Create all 7 tabs in final institutional order
    ws_exec = wb.active
    ws_exec.title = SHEET_EXEC
    ws_hist = wb.create_sheet(SHEET_HIST)
    ws_dcf = wb.create_sheet(SHEET_DCF)
    ws_comps = wb.create_sheet(SHEET_COMPS)
    ws_lbo = wb.create_sheet(SHEET_LBO)
    ws_mc = wb.create_sheet(SHEET_MC)
    ws_audit = wb.create_sheet(SHEET_AUDIT)

    reg = CellRegistry()

    # Build in strict reference-dependency order so every CellRegistry xref resolves cleanly
    _build_historical_sheet(ws_hist, pkg, reg)
    _build_comps_sheet(ws_comps, pkg, reg)
    _build_dcf_sheet(ws_dcf, pkg, reg)
    build_lbo_sheet(ws_lbo, pkg, reg, _set_input, _set_formula)
    build_monte_carlo_sheet(ws_mc, pkg, reg, _set_input, _set_formula)
    _build_audit_log_sheet(ws_audit, pkg, reg)
    _build_executive_summary(ws_exec, pkg, reg)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    return WorkbookBuildResult(output_path=output_path, registry=reg)

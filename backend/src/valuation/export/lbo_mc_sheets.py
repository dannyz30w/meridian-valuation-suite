"""Phase 2 Excel workbook builders for the 'LBO Analysis' (100% live formulas) and 'Monte Carlo' tabs."""

from __future__ import annotations

from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from valuation.domain.valuation import ValuationPackage
from valuation.export.cell_registry import CellRegistry
from valuation.export.styles import (
    ALIGN_CENTER,
    ALIGN_LEFT,
    ALIGN_LEFT_WRAP,
    ALIGN_RIGHT,
    BORDER_CENTER,
    BORDER_DATA,
    BORDER_HEADER,
    BORDER_SUBTOTAL,
    BORDER_TOTAL,
    FILL_CENTER,
    FILL_HEADER,
    FILL_SUBTOTAL,
    FILL_ZEBRA,
    FMT_INT,
    FMT_MULT,
    FMT_PCT,
    FMT_PCT2,
    FMT_PRICE,
    FMT_USD_M,
    FONT_HEADER,
    FONT_LABEL,
    FONT_LABEL_BOLD,
    FONT_LABEL_ITALIC,
    FONT_SMALL,
    NAVY,
    configure_sheet_basics,
    write_section_header,
    write_title_banner,
)


def build_lbo_sheet(
    ws: Worksheet,
    pkg: ValuationPackage,
    reg: CellRegistry,
    set_input_fn,
    set_formula_fn,
) -> None:
    """Build the 100% live-formula, non-circular 5-Year LBO tab."""
    lbo = pkg.lbo
    a = lbo.assumptions
    ltm_lbl = pkg.financials.ltm_label
    max_col = 7
    configure_sheet_basics(ws, tab_color="6D28D9", freeze_cell="B4")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — 5-Year Leveraged Buyout (LBO) Model",
        subtitle=(
            "Non-circular Beginning-of-Period (BOP) interest · Mandatory amort + Revolver + Cash Sweep · "
            "Blue = Editable Input · Black = Same-Sheet Formula · Green = Cross-Sheet Link"
        ),
    )

    # ==================== SECTION 1: ASSUMPTIONS (Left) + SOURCES & USES (Right) ====================
    write_section_header(ws, r, 3, "TRANSACTION & DEBT ASSUMPTIONS (Editable)")
    write_section_header(ws, r, 7, "SOURCES & USES OF FUNDS ($M)", start_col=5)
    r += 1
    top_r = r

    left_inputs = [
        ("Offer Premium vs. Market", "lbo.prem", a.offer_premium_pct, FMT_PCT),
        ("Senior Term Loan (x EBITDA)", "lbo.sen_mult", a.senior_debt_ebitda, FMT_MULT),
        ("Subordinated / Mezz (x EBITDA)", "lbo.sub_mult", a.sub_debt_ebitda, FMT_MULT),
        ("Senior Debt Interest Rate", "lbo.r_sen", a.senior_interest_rate, FMT_PCT2),
        ("Sub. Debt Interest Rate", "lbo.r_sub", a.sub_interest_rate, FMT_PCT2),
        ("Revolver Interest Rate", "lbo.r_rev", a.revolver_interest_rate, FMT_PCT2),
        ("Mandatory Senior Amort %", "lbo.mand_pct", a.mandatory_amort_pct, FMT_PCT),
        ("Cash Sweep Enabled (TRUE/FALSE)", "lbo.sweep", a.cash_sweep_enabled, "General"),
        ("Transaction Fee % of EV", "lbo.tx_fee_pct", a.tx_fee_pct, FMT_PCT2),
        ("Financing Fee % of New Debt", "lbo.fin_fee_pct", a.fin_fee_pct, FMT_PCT2),
        ("Minimum Cash (% LTM Rev)", "lbo.min_cash_pct", a.min_cash_pct_rev, FMT_PCT2),
        ("Exit EV / EBITDA Multiple", "lbo.exit_mult", a.exit_ebitda_multiple, FMT_MULT),
        ("Effective Tax Rate (DCF Link)", "lbo.tax_rate", None, FMT_PCT),
    ]
    for off, (lbl, key, val, fmt) in enumerate(left_inputs):
        rr = top_r + off
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=2)
        lc = ws.cell(row=rr, column=1, value=lbl)
        lc.font = FONT_LABEL
        lc.border = BORDER_DATA
        ws.cell(row=rr, column=2).border = BORDER_DATA
        if key == "lbo.tax_rate":
            set_formula_fn(ws, reg, rr, 3, f'={reg.xref("dcf.tax_rate")}', fmt, is_link=True, key=key)
        else:
            set_input_fn(
                ws, reg, rr, 3, val, fmt, highlight_bg=True,
                bold=(key in ("lbo.prem", "lbo.exit_mult", "lbo.sweep")),
                key=key, align=ALIGN_CENTER if fmt == "General" else ALIGN_RIGHT,
            )
        ws.row_dimensions[rr].height = 16.5

    # Right: Sources & Uses stacked cleanly (exact $0.0M check!)
    def su_row(off: int, lbl: str, fml_fn, fmt: str, key: str, bold: bool = False, total: bool = False, is_link: bool = False):
        rr = top_r + off
        fml = fml_fn()
        ws.merge_cells(start_row=rr, start_column=5, end_row=rr, end_column=6)
        lc = ws.cell(row=rr, column=5, value=lbl)
        lc.font = FONT_LABEL_BOLD if (bold or total) else FONT_LABEL
        bdr = BORDER_TOTAL if total else (BORDER_SUBTOTAL if bold else BORDER_DATA)
        fl = FILL_SUBTOTAL if (bold or total) else None
        lc.border = bdr
        ws.cell(row=rr, column=6).border = bdr
        if fl:
            lc.fill = fl
            ws.cell(row=rr, column=6).fill = fl
        set_formula_fn(ws, reg, rr, 7, fml, fmt, is_link=is_link, bold=(bold or total), key=key, border=bdr, fill=fl)

    px_x = reg.xref("dcf.price")
    sh_x = reg.xref("dcf.shares")
    debt_x = reg.xref("dcf.debt_used")
    pref_x = reg.xref(f"hist.{ltm_lbl}.pref")
    mi_x = reg.xref(f"hist.{ltm_lbl}.mi")
    cash_x = reg.xref(f"hist.{ltm_lbl}.cash_st")
    ebitda_base_x = reg.xref("dcf.ebitda.base")
    rev_base_x = reg.xref("dcf.rev.base")

    # Uses (rows 0..6) — write tot_fees right after Sources registers sen_raised/sub_raised
    su_row(0, "Offer Share Price ($)", lambda: f'={px_x}*(1+{reg.ref("lbo.prem")})', FMT_PRICE, "lbo.offer_px", is_link=True)
    su_row(1, "Purchase Equity Value", lambda: f'={reg.ref("lbo.offer_px")}*{sh_x}', FMT_USD_M, "lbo.purch_eq", is_link=True)
    su_row(2, "Refinance Debt, Pref & MI", lambda: f'={debt_x}+{pref_x}+{mi_x}', FMT_USD_M, "lbo.refi", is_link=True)
    su_row(3, "Minimum Balance Sheet Cash", lambda: f'={reg.ref("lbo.min_cash_pct")}*{rev_base_x}', FMT_USD_M, "lbo.min_cash", is_link=True)
    su_row(4, "Implied Purchase EV (Memo)", lambda: f'={reg.ref("lbo.purch_eq")}+{reg.ref("lbo.refi")}-{cash_x}', FMT_USD_M, "lbo.purch_ev", is_link=True)

    # Sources (rows 7..9 first so total new debt is registered before tot_fees)
    su_row(7, "Target Cash Applied", lambda: f'={cash_x}', FMT_USD_M, "lbo.cash_app", is_link=True)
    su_row(8, "New Senior Term Loan", lambda: f'=MAX(0,{reg.ref("lbo.sen_mult")}*MAX(0,{ebitda_base_x}))', FMT_USD_M, "lbo.sen_raised", is_link=True)
    su_row(9, "New Subordinated / Mezz Debt", lambda: f'=MAX(0,{reg.ref("lbo.sub_mult")}*MAX(0,{ebitda_base_x}))', FMT_USD_M, "lbo.sub_raised", is_link=True)

    # Complete Uses (rows 5..6)
    su_row(5, "Tx & Financing Fees", lambda: f'={reg.ref("lbo.tx_fee_pct")}*MAX(0,{reg.ref("lbo.purch_ev")})+{reg.ref("lbo.fin_fee_pct")}*({reg.ref("lbo.sen_raised")}+{reg.ref("lbo.sub_raised")})', FMT_USD_M, "lbo.tot_fees")
    su_row(6, "Total Uses of Funds", lambda: f'={reg.ref("lbo.purch_eq")}+{reg.ref("lbo.refi")}+{reg.ref("lbo.min_cash")}+{reg.ref("lbo.tot_fees")}', FMT_USD_M, "lbo.tot_uses", bold=True, total=True)

    # Complete Sources (rows 10..12)
    su_row(10, "Sponsor Equity Check (Plug)", lambda: f'={reg.ref("lbo.tot_uses")}-{reg.ref("lbo.cash_app")}-{reg.ref("lbo.sen_raised")}-{reg.ref("lbo.sub_raised")}', FMT_USD_M, "lbo.sponsor_eq", bold=True)
    su_row(11, "Total Sources of Funds", lambda: f'=SUM({reg.ref("lbo.cash_app")}:{reg.ref("lbo.sponsor_eq")})', FMT_USD_M, "lbo.tot_sources", bold=True, total=True)
    su_row(12, "Balance Check (Sources − Uses)", lambda: f'={reg.ref("lbo.tot_sources")}-{reg.ref("lbo.tot_uses")}', FMT_USD_M, "lbo.su_check")

    r = top_r + len(left_inputs) + 1

    # Also register helper cells for Tx Fees, Fin Fees, Entry Net Debt, Entry Multiple in a clean summary strip
    write_section_header(ws, r, max_col, "ENTRY TRANSACTION METRICS & FEE BREAKDOWN ($M)")
    r += 1
    strip_items = [
        ("Entry EV / EBITDA", lambda: f'=IF({ebitda_base_x}>0,{reg.ref("lbo.purch_ev")}/{ebitda_base_x},"NM")', FMT_MULT, "lbo.entry_mult", True),
        ("Transaction Fees", lambda: f'={reg.ref("lbo.tx_fee_pct")}*MAX(0,{reg.ref("lbo.purch_ev")})', FMT_USD_M, "lbo.tx_fees", False),
        ("Financing Fees", lambda: f'={reg.ref("lbo.fin_fee_pct")}*({reg.ref("lbo.sen_raised")}+{reg.ref("lbo.sub_raised")})', FMT_USD_M, "lbo.fin_fees", False),
        ("Total New Debt", lambda: f'={reg.ref("lbo.sen_raised")}+{reg.ref("lbo.sub_raised")}', FMT_USD_M, "lbo.new_debt", False),
        ("Entry Net Debt", lambda: f'={reg.ref("lbo.new_debt")}-{reg.ref("lbo.min_cash")}', FMT_USD_M, "lbo.entry_nd", False),
        ("Debt % Cap.", lambda: f'=IF(({reg.ref("lbo.new_debt")}+MAX(0,{reg.ref("lbo.sponsor_eq")}))>0,{reg.ref("lbo.new_debt")}/({reg.ref("lbo.new_debt")}+MAX(0,{reg.ref("lbo.sponsor_eq")})),0)', FMT_PCT, "lbo.debt_pct", False),
        ("Equity % Cap.", lambda: f'=1-{reg.ref("lbo.debt_pct")}', FMT_PCT, "lbo.eq_pct", False),
    ]
    for ci, (hl, fml_fn, fmt, key, is_lnk) in enumerate(strip_items, start=1):
        hc = ws.cell(row=r, column=ci, value=hl)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_CENTER
        set_formula_fn(ws, reg, r + 1, ci, fml_fn(), fmt, is_link=is_lnk, bold=True, key=key, border=BORDER_SUBTOTAL, fill=FILL_ZEBRA)
        ws.cell(row=r + 1, column=ci).alignment = ALIGN_CENTER
    ws.row_dimensions[r].height = 18
    ws.row_dimensions[r + 1].height = 18
    r += 3

    # Patch lbo.tot_fees formula to reference lbo.tx_fees + lbo.fin_fees cleanly? Current formula is already self-contained and non-circular!

    # ==================== SECTION 2: 5-YEAR NON-CIRCULAR DEBT & CASH SWEEP SCHEDULE ====================
    write_section_header(ws, r, max_col, "5-YEAR OPERATING & NON-CIRCULAR CASH SWEEP DEBT SCHEDULE ($M)")
    r += 1
    for ci, h in enumerate(["Line Item ($M)", "Close / LTM", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5"], start=1):
        hc = ws.cell(row=r, column=ci, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_LEFT if ci == 1 else ALIGN_RIGHT
    ws.row_dimensions[r].height = 19
    r += 1

    deferred_sched_formulas: list[tuple[int, int, object, str, bool, bool, object, object]] = []

    def sched_row(lbl: str, key_prefix: str, formula_fn, fmt: str = FMT_USD_M, bold: bool = False, total: bool = False, italic: bool = False, base_fn=None, is_link: bool = False):
        nonlocal r
        lc = ws.cell(row=r, column=1, value=lbl)
        lc.font = FONT_LABEL_BOLD if (bold or total) else (FONT_LABEL_ITALIC if italic else FONT_LABEL)
        bdr = BORDER_TOTAL if total else (BORDER_SUBTOTAL if bold else BORDER_DATA)
        fl = FILL_SUBTOTAL if (bold or total) else None
        lc.border = bdr
        if fl:
            lc.fill = fl
        if base_fn is not None:
            reg.register(f"lbo.{key_prefix}.y0", ws.title, 2, r)
            deferred_sched_formulas.append((r, 2, lambda _fn=base_fn: _fn()[0], fmt, bool(base_fn()[1]), (bold or total), bdr, fl))
        else:
            bc = ws.cell(row=r, column=2, value="")
            bc.border = bdr
            if fl:
                bc.fill = fl
        for yr in range(1, 6):
            reg.register(f"lbo.{key_prefix}.y{yr}", ws.title, 2 + yr, r)
            deferred_sched_formulas.append((r, 2 + yr, lambda _y=yr, _fn=formula_fn: _fn(_y), fmt, is_link, (bold or total), bdr, fl))
        ws.row_dimensions[r].height = 16
        r += 1

    # Operating links from DCF & WACC
    sched_row("Revenue", "rev", lambda y: f'={reg.xref(f"dcf.rev.y{y}")}', is_link=True)
    sched_row("EBIT", "ebit", lambda y: f'={reg.xref(f"dcf.ebit.y{y}")}', is_link=True)
    sched_row("EBITDA (EBIT + D&A)", "ebitda", lambda y: f'={reg.xref(f"dcf.ebitda.y{y}")}', bold=True, is_link=True, base_fn=lambda: (f'={ebitda_base_x}', True))

    # Cash Flow Available for Debt Service (BOP non-circular interest!)
    sched_row("BOP Senior Term Loan", "bop_sen", lambda y: f'={reg.ref(f"lbo.eop_sen.y{y-1}")}')
    sched_row("BOP Subordinated Debt", "bop_sub", lambda y: f'={reg.ref(f"lbo.eop_sub.y{y-1}")}')
    sched_row("BOP Revolver Balance", "bop_rev", lambda y: f'={reg.ref(f"lbo.eop_rev.y{y-1}")}')
    sched_row(
        "  Less: Interest Expense (BOP)",
        "int",
        lambda y: (
            f'={reg.ref(f"lbo.bop_sen.y{y}")}*{reg.ref("lbo.r_sen", True, True)}'
            f'+{reg.ref(f"lbo.bop_sub.y{y}")}*{reg.ref("lbo.r_sub", True, True)}'
            f'+{reg.ref(f"lbo.bop_rev.y{y}")}*{reg.ref("lbo.r_rev", True, True)}'
        ),
    )
    sched_row("EBT (Earnings Before Taxes)", "ebt", lambda y: f'={reg.ref(f"lbo.ebit.y{y}")}-{reg.ref(f"lbo.int.y{y}")}')
    sched_row("  Less: Cash Taxes", "tax", lambda y: f'=MAX(0,{reg.ref(f"lbo.ebt.y{y}")}*{reg.ref("lbo.tax_rate", True, True)})')
    sched_row("Net Income", "ni", lambda y: f'={reg.ref(f"lbo.ebt.y{y}")}-{reg.ref(f"lbo.tax.y{y}")}', bold=True)
    sched_row("  Plus: D&A", "da", lambda y: f'={reg.xref(f"dcf.da.y{y}")}', is_link=True)
    sched_row("  Less: CapEx", "capex", lambda y: f'={reg.xref(f"dcf.capex.y{y}")}', is_link=True)
    sched_row("  Less: Change in Operating NWC", "dnwc", lambda y: f'={reg.xref(f"dcf.dnwc.y{y}")}', is_link=True)
    sched_row(
        "Cash Flow Avail. for Debt Svc (CFADS)",
        "cfads",
        lambda y: f'={reg.ref(f"lbo.ni.y{y}")}+{reg.ref(f"lbo.da.y{y}")}-{reg.ref(f"lbo.capex.y{y}")}-{reg.ref(f"lbo.dnwc.y{y}")}',
        bold=True,
    )

    # Debt Repayment / Sweep Mechanics
    sched_row(
        "Mandatory Senior Amortization",
        "mand",
        lambda y: f'=MIN({reg.ref(f"lbo.bop_sen.y{y}")},{reg.ref("lbo.sen_raised", True, True)}*{reg.ref("lbo.mand_pct", True, True)})',
    )
    sched_row(
        "Optional Cash Sweep (Senior)",
        "sweep_amt",
        lambda y: (
            f'=IF({reg.ref("lbo.sweep", True, True)},'
            f'MIN({reg.ref(f"lbo.bop_sen.y{y}")}-{reg.ref(f"lbo.mand.y{y}")},'
            f'MAX(0,{reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}-MIN({reg.ref(f"lbo.bop_rev.y{y}")},MAX(0,{reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")})))),0)'
        ),
    )
    sched_row(
        "Revolver Draw / (Paydown)",
        "rev_chg",
        lambda y: (
            f'=IF(({reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")})<0,'
            f'-({reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}),'
            f'-MIN({reg.ref(f"lbo.bop_rev.y{y}")},{reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}))'
        ),
    )

    # Ending Balances (Close/LTM seeded in column B!)
    sched_row("EOP Senior Term Loan", "eop_sen", lambda y: f'={reg.ref(f"lbo.bop_sen.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}-{reg.ref(f"lbo.sweep_amt.y{y}")}', base_fn=lambda: (f'={reg.ref("lbo.sen_raised")}', False))
    sched_row("EOP Subordinated Debt", "eop_sub", lambda y: f'={reg.ref(f"lbo.bop_sub.y{y}")}', base_fn=lambda: (f'={reg.ref("lbo.sub_raised")}', False))
    sched_row("EOP Revolver Balance", "eop_rev", lambda y: f'={reg.ref(f"lbo.bop_rev.y{y}")}+{reg.ref(f"lbo.rev_chg.y{y}")}', base_fn=lambda: ("=0", False))
    sched_row("EOP Total Debt", "eop_debt", lambda y: f'={reg.ref(f"lbo.eop_sen.y{y}")}+{reg.ref(f"lbo.eop_sub.y{y}")}+{reg.ref(f"lbo.eop_rev.y{y}")}', bold=True, base_fn=lambda: (f'={reg.ref("lbo.new_debt")}', False))
    sched_row(
        "EOP Cash Balance",
        "eop_cash",
        lambda y: (
            f'={reg.ref(f"lbo.eop_cash.y{y-1}")}+MAX(0,'
            f'{reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}'
            f'-MIN({reg.ref(f"lbo.bop_rev.y{y}")},MAX(0,{reg.ref(f"lbo.cfads.y{y}")}-{reg.ref(f"lbo.mand.y{y}")}))'
            f'-{reg.ref(f"lbo.sweep_amt.y{y}")})'
        ),
        base_fn=lambda: (f'={reg.ref("lbo.min_cash")}', False),
    )
    sched_row("EOP Net Debt", "eop_nd", lambda y: f'={reg.ref(f"lbo.eop_debt.y{y}")}-{reg.ref(f"lbo.eop_cash.y{y}")}', bold=True, total=True, base_fn=lambda: (f'={reg.ref("lbo.entry_nd")}', False))
    sched_row("Credit: Total Debt / EBITDA", "lev", lambda y: f'=IF({reg.ref(f"lbo.ebitda.y{y}")}>0,{reg.ref(f"lbo.eop_debt.y{y}")}/{reg.ref(f"lbo.ebitda.y{y}")},"NM")', fmt=FMT_MULT, italic=True, base_fn=lambda: (f'=IF({ebitda_base_x}>0,{reg.ref("lbo.new_debt")}/{ebitda_base_x},"NM")', True))
    sched_row("Credit: EBITDA / Interest", "cov", lambda y: f'=IF({reg.ref(f"lbo.int.y{y}")}>0,{reg.ref(f"lbo.ebitda.y{y}")}/{reg.ref(f"lbo.int.y{y}")},"NM")', fmt=FMT_MULT, italic=True)
    # Pass 2: resolve all registered schedule formulas cleanly (zero forward-ref errors!)
    for rr, cc, fml_fn, fmt, is_lnk, is_b, bdr, fl in deferred_sched_formulas:
        set_formula_fn(ws, reg, rr, cc, fml_fn(), fmt, is_link=is_lnk, bold=is_b, border=bdr, fill=fl)
    r += 1

    # ==================== SECTION 3: EXIT RETURNS (Left) + VALUE CREATION & ABILITY-TO-PAY (Right) ====================
    write_section_header(ws, r, 3, "EXIT RETURNS SUMMARY (YEAR 5)")
    write_section_header(ws, r, 7, "VALUE CREATION BRIDGE & ABILITY-TO-PAY", start_col=5)
    r += 1
    ret_r = r

    def box_row(off: int, cl: int, lbl: str, cv: int, fml: str, fmt: str, key: str, bold: bool = False, total: bool = False):
        rr = ret_r + off
        ws.merge_cells(start_row=rr, start_column=cl, end_row=rr, end_column=cl + 1)
        lc = ws.cell(row=rr, column=cl, value=lbl)
        lc.font = FONT_LABEL_BOLD if (bold or total) else FONT_LABEL
        bdr = BORDER_TOTAL if total else (BORDER_SUBTOTAL if bold else BORDER_DATA)
        fl = FILL_SUBTOTAL if (bold or total) else None
        lc.border = bdr
        ws.cell(row=rr, column=cl + 1).border = bdr
        if fl:
            lc.fill = fl
            ws.cell(row=rr, column=cl + 1).fill = fl
        set_formula_fn(ws, reg, rr, cv, fml, fmt, is_link=("'" in fml), bold=(bold or total), key=key, border=bdr, fill=fl)

    e5 = reg.ref("lbo.ebitda.y5")
    xm = reg.ref("lbo.exit_mult")
    d5 = reg.ref("lbo.eop_debt.y5")
    c5 = reg.ref("lbo.eop_cash.y5")
    nd5 = reg.ref("lbo.eop_nd.y5")
    sp_eq = reg.ref("lbo.sponsor_eq")

    box_row(0, 1, "Year 5 Exit EBITDA", 3, f"={e5}", FMT_USD_M, "lbo.exit_ebitda")
    box_row(1, 1, "Exit EV / EBITDA Multiple", 3, f"={xm}", FMT_MULT, "lbo.exit_mult_out")
    box_row(2, 1, "Exit Enterprise Value", 3, f"={e5}*{xm}", FMT_USD_M, "lbo.exit_ev", bold=True)
    box_row(3, 1, "Less: Year 5 Ending Debt", 3, f"=-{d5}", FMT_USD_M, "lbo.exit_debt_neg")
    box_row(4, 1, "Plus: Year 5 Ending Cash", 3, f"={c5}", FMT_USD_M, "lbo.exit_cash")
    box_row(5, 1, "Exit Sponsor Equity Value", 3, f'={reg.ref("lbo.exit_ev")}+{reg.ref("lbo.exit_debt_neg")}+{reg.ref("lbo.exit_cash")}', FMT_USD_M, "lbo.exit_eq", bold=True, total=True)
    box_row(6, 1, "Multiple of Money (MoM)", 3, f'=IF(AND({reg.ref("lbo.exit_eq")}>0,{sp_eq}>0),{reg.ref("lbo.exit_eq")}/{sp_eq},"NM")', FMT_MULT, "lbo.mom", bold=True)
    box_row(7, 1, "5-Year Sponsor IRR", 3, f'=IF(AND({reg.ref("lbo.exit_eq")}>0,{sp_eq}>0),({reg.ref("lbo.exit_eq")}/{sp_eq})^(1/5)-1,"NM")', FMT_PCT2, "lbo.irr", bold=True, total=True)

    # Value Creation Bridge + Ability-to-Pay
    em_in = reg.ref("lbo.entry_mult")
    box_row(0, 5, "EBITDA Growth Contribution", 7, f'=IF(ISNUMBER({em_in}),({e5}-{ebitda_base_x})*{em_in},0)', FMT_USD_M, "lbo.vc.ebitda")
    box_row(1, 5, "Multiple Expansion Contrib.", 7, f'=IF(ISNUMBER({em_in}),({xm}-{em_in})*{e5},0)', FMT_USD_M, "lbo.vc.mult")
    box_row(2, 5, "De-leveraging (Net Fees)", 7, f'=({reg.ref("lbo.entry_nd")}-{nd5})-({reg.ref("lbo.tx_fees")}+{reg.ref("lbo.fin_fees")})', FMT_USD_M, "lbo.vc.delev")
    box_row(3, 5, "Total Equity Value Gain", 7, f'={reg.ref("lbo.exit_eq")}-{sp_eq}', FMT_USD_M, "lbo.vc.gain", bold=True)
    box_row(4, 5, "Bridge Check (Sum − Gain)", 7, f'=({reg.ref("lbo.vc.ebitda")}+{reg.ref("lbo.vc.mult")}+{reg.ref("lbo.vc.delev")})-{reg.ref("lbo.vc.gain")}', FMT_USD_M, "lbo.bridge_diff")

    target_nd_expr = f"({debt_x}+{pref_x}+{mi_x}-{cash_x})"
    for idx_t, (lbl_t, r_t, key_t) in enumerate([
        ("Ability-to-Pay @ 25% IRR", 0.25, "lbo.atp.25pct"),
        ("Ability-to-Pay @ 20% IRR", 0.20, "lbo.atp.20pct"),
        ("Ability-to-Pay @ 15% IRR", 0.15, "lbo.atp.15pct"),
    ]):
        atp_f = (
            f'=IF(AND({reg.ref("lbo.exit_eq")}>0,{sh_x}>0),'
            f'((({reg.ref("lbo.exit_eq")}/((1+{r_t})^5))+{reg.ref("lbo.entry_nd")}-{reg.ref("lbo.fin_fees")})/(1+{reg.ref("lbo.tx_fee_pct")})-{target_nd_expr})/{sh_x},"NM")'
        )
        box_row(5 + idx_t, 5, lbl_t, 7, atp_f, FMT_PRICE, key_t, bold=(r_t == 0.20))

    r = ret_r + 9

    # ==================== SECTION 4: 5×5 LIVE LBO IRR SENSITIVITY MATRIX ====================
    write_section_header(ws, r, max_col, "SENSITIVITY MATRIX: 5-YEAR SPONSOR IRR — ENTRY OFFER PREMIUM vs. EXIT EV/EBITDA")
    r += 1
    hdr_r = r
    corner = ws.cell(row=hdr_r, column=2, value="Prem. \\ Exit Mult")
    corner.font = FONT_HEADER
    corner.fill = FILL_HEADER
    corner.border = BORDER_HEADER
    corner.alignment = ALIGN_CENTER

    mult_deltas = [-2.0, -1.0, 0.0, 1.0, 2.0]
    col_refs: list[str] = []
    for ci, md in enumerate(mult_deltas):
        col_num = 3 + ci
        set_formula_fn(
            ws, reg, hdr_r, col_num,
            f'=MAX(3,{reg.ref("lbo.exit_mult", True, True)}+({md}))',
            FMT_MULT, bold=True, border=BORDER_HEADER, fill=FILL_HEADER,
        )
        ws.cell(row=hdr_r, column=col_num).alignment = ALIGN_CENTER
        col_refs.append(f"{get_column_letter(col_num)}${hdr_r}")
    ws.row_dimensions[hdr_r].height = 19
    r += 1

    prem_deltas = [-0.20, -0.10, 0.0, 0.10, 0.20]
    e5_abs = reg.ref("lbo.ebitda.y5", True, True)
    nd5_abs = reg.ref("lbo.eop_nd.y5", True, True)
    end_abs = reg.ref("lbo.entry_nd", True, True)
    fin_abs = reg.ref("lbo.fin_fees", True, True)
    txp_abs = reg.ref("lbo.tx_fee_pct", True, True)
    px_abs = reg.xref("dcf.price", True, True)
    sh_abs = reg.xref("dcf.shares", True, True)

    for ri, pd in enumerate(prem_deltas):
        rr = r + ri
        set_formula_fn(
            ws, reg, rr, 2,
            f'=MAX(-0.2,{reg.ref("lbo.prem", True, True)}+({pd}))',
            FMT_PCT, bold=True, border=BORDER_HEADER, fill=FILL_HEADER,
        )
        p_ref = f"$B{rr}"
        # Closed-form sponsor equity for row Offer Premium
        sp_expr = (
            f'(({px_abs}*(1+{p_ref})*{sh_abs}+{target_nd_expr})'
            f'+{txp_abs}*MAX(0,{px_abs}*(1+{p_ref})*{sh_abs}+{target_nd_expr})'
            f'+{fin_abs}-{end_abs})'
        )
        for ci, c_ref in enumerate(col_refs):
            col_num = 3 + ci
            is_center = (ri == 2 and ci == 2)
            ex_expr = f"({e5_abs}*{c_ref}-{nd5_abs})"
            irr_f = f'=IF(AND({sp_expr}>0,{ex_expr}>0),({ex_expr}/{sp_expr})^(1/5)-1,"NM")'
            set_formula_fn(
                ws, reg, rr, col_num, irr_f, FMT_PCT2,
                is_link=True, bold=is_center, key=f"lbo.sens.irr.r{ri}c{ci}",
                border=BORDER_CENTER if is_center else BORDER_DATA,
                fill=FILL_CENTER if is_center else (FILL_ZEBRA if ri % 2 == 1 else None),
            )
        ws.row_dimensions[rr].height = 17

    widths = [26, 15, 15, 15, 15, 15, 15]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w


def build_monte_carlo_sheet(
    ws: Worksheet,
    pkg: ValuationPackage,
    reg: CellRegistry,
    set_input_fn,
    set_formula_fn,
) -> None:
    """Build the Monte Carlo DCF Simulation summary, driver attribution & native Excel histogram."""
    mc = pkg.monte_carlo
    a = mc.assumptions
    max_col = 7
    configure_sheet_basics(ws, tab_color="0284C7", freeze_cell="A4")

    r = write_title_banner(
        ws,
        max_col=max_col,
        title=f"{pkg.company_name} ({pkg.ticker}) — Correlated Monte Carlo DCF Simulation",
        subtitle=(
            f"{mc.valid_iterations:,} iterations (Seed={a.seed}, Basis={a.valuation_basis})  |  "
            "Blue = Simulation Inputs · Black = Live Frequency/Cumulative Formulas · Green = Cross-Sheet Links"
        ),
    )

    write_section_header(ws, r, 3, "SIMULATION PARAMETERS")
    write_section_header(ws, r, 7, "DISTRIBUTION SUMMARY (USD PER SHARE)", start_col=5)
    r += 1
    top_r = r

    params = [
        ("Iterations", a.iterations, FMT_INT),
        ("Random Seed", a.seed, FMT_INT),
        ("Revenue Growth σ", a.revenue_growth_std, FMT_PCT2),
        ("EBIT Margin σ", a.ebit_margin_std, FMT_PCT2),
        ("WACC σ", a.wacc_std, FMT_PCT2),
        ("Terminal Growth σ", a.terminal_g_std, FMT_PCT2),
        ("Exit Multiple σ", a.exit_multiple_std, FMT_MULT),
        ("Growth / Margin Corr. (ρ)", a.growth_margin_corr, "0.00"),
        ("WACC / Terminal g Corr. (ρ)", a.wacc_g_corr, "0.00"),
    ]
    for off, (lbl, val, fmt) in enumerate(params):
        rr = top_r + off
        ws.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=2)
        ws.cell(row=rr, column=1, value=lbl).font = FONT_LABEL
        ws.cell(row=rr, column=1).border = BORDER_DATA
        ws.cell(row=rr, column=2).border = BORDER_DATA
        set_input_fn(ws, reg, rr, 3, val, fmt, highlight_bg=True)
        ws.row_dimensions[rr].height = 16.5

    stats = [
        ("Current Share Price", f'={reg.xref("dcf.price")}', FMT_PRICE, True),
        ("Mean Implied Price", mc.mean, FMT_PRICE, False),
        ("Median Implied Price (P50)", mc.p50_median, FMT_PRICE, False),
        ("Std. Deviation", mc.std_dev, FMT_PRICE, False),
        ("P10 (Downside 10th Pct.)", mc.p10, FMT_PRICE, False),
        ("P90 (Upside 90th Pct.)", mc.p90, FMT_PRICE, False),
        ("5% Value at Risk (P5)", mc.var_5pct_price, FMT_PRICE, False),
        ("5% Conditional VaR (CVaR)", mc.cvar_5pct_price, FMT_PRICE, False),
        ("Prob. (Implied > Market)", mc.prob_above_market, FMT_PCT, False),
    ]
    for off, (lbl, val, fmt, is_formula) in enumerate(stats):
        rr = top_r + off
        ws.merge_cells(start_row=rr, start_column=5, end_row=rr, end_column=6)
        lc = ws.cell(row=rr, column=5, value=lbl)
        lc.font = FONT_LABEL_BOLD if ("Median" in lbl or "Prob" in lbl) else FONT_LABEL
        lc.border = BORDER_DATA
        ws.cell(row=rr, column=6).border = BORDER_DATA
        if is_formula:
            set_formula_fn(ws, reg, rr, 7, str(val), fmt, is_link=True, bold=True)
        else:
            set_input_fn(ws, reg, rr, 7, val, fmt, bold=("Median" in lbl or "Prob" in lbl))

    r = top_r + len(params) + 1

    # Driver Sensitivity Attribution Table
    write_section_header(ws, r, max_col, "DRIVER CORRELATION & VARIANCE ATTRIBUTION")
    r += 1
    for ci, (cs, ce, h) in enumerate([(1, 3, "Stochastic Driver"), (4, 5, "Pearson Correlation (r)"), (6, 7, "Variance Share %")]):
        ws.merge_cells(start_row=r, start_column=cs, end_row=r, end_column=ce)
        hc = ws.cell(row=r, column=cs, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_LEFT if ci == 0 else ALIGN_RIGHT
        for cc in range(cs, ce + 1):
            ws.cell(row=r, column=cc).fill = FILL_HEADER
            ws.cell(row=r, column=cc).border = BORDER_HEADER
    r += 1

    drv_start = r
    for drv in mc.driver_contributions:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=5)
        ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
        ws.cell(row=r, column=1, value=drv.driver).font = FONT_LABEL_BOLD
        set_input_fn(ws, reg, r, 4, drv.correlation, "0.000")
        set_formula_fn(ws, reg, r, 6, f"=IFERROR((D{r}^2)/SUMPRODUCT(D${drv_start}:D${drv_start+len(mc.driver_contributions)-1},D${drv_start}:D${drv_start+len(mc.driver_contributions)-1}),0)", FMT_PCT)
        for cc in range(1, max_col + 1):
            ws.cell(row=r, column=cc).border = BORDER_DATA
        ws.row_dimensions[r].height = 16
        r += 1

    r += 1
    # Histogram Data Table + Live Frequency/Cumulative Formulas + Native Excel Histogram Chart
    write_section_header(ws, r, max_col, "SIMULATED SHARE PRICE HISTOGRAM (25 BINS)")
    r += 1
    hist_hdr = r
    for ci, h in enumerate(["Bin Mid ($)", "Bin Low ($)", "Bin High ($)", "Count", "Frequency %", "Cumulative %", "vs. Market"], start=1):
        hc = ws.cell(row=r, column=ci, value=h)
        hc.font = FONT_HEADER
        hc.fill = FILL_HEADER
        hc.border = BORDER_HEADER
        hc.alignment = ALIGN_CENTER if ci == 7 else ALIGN_RIGHT
    r += 1

    h_start = r
    h_end = h_start + len(mc.histogram) - 1
    for idx, b in enumerate(mc.histogram):
        rr = h_start + idx
        set_input_fn(ws, reg, rr, 1, round(b.bin_mid, 2), FMT_PRICE)
        set_input_fn(ws, reg, rr, 2, round(b.bin_start, 2), FMT_PRICE)
        set_input_fn(ws, reg, rr, 3, round(b.bin_end, 2), FMT_PRICE)
        set_input_fn(ws, reg, rr, 4, b.count, FMT_INT)
        set_formula_fn(ws, reg, rr, 5, f"=IFERROR(D{rr}/SUM($D${h_start}:$D${h_end}),0)", FMT_PCT)
        set_formula_fn(ws, reg, rr, 6, f"=SUM($E${h_start}:E{rr})", FMT_PCT)
        set_formula_fn(ws, reg, rr, 7, f'=IF(A{rr}>={reg.xref("dcf.price", True, True)},"Above","Below")', "@", is_link=True)
        ws.cell(row=rr, column=7).alignment = ALIGN_CENTER
        ws.row_dimensions[rr].height = 15

    # Native Excel Histogram Bar Chart positioned beside/below the table
    chart = BarChart()
    chart.type = "col"
    chart.title = f"{pkg.ticker} Monte Carlo DCF Distribution (Implied Share Price)"
    chart.y_axis.title = "Simulation Count"
    chart.x_axis.title = "Implied Share Price Bin ($)"
    chart.legend = None
    chart.width = 24
    chart.height = 11

    data_ref = Reference(ws, min_col=4, min_row=hist_hdr, max_row=h_end)
    cats_ref = Reference(ws, min_col=1, min_row=h_start, max_row=h_end)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.series[0].graphicalProperties.solidFill = NAVY
    chart.series[0].graphicalProperties.line.solidFill = NAVY
    ws.add_chart(chart, f"A{h_end + 2}")

    # Add note about Python simulation vs live Excel formulas
    note_r = h_end + 23
    ws.merge_cells(start_row=note_r, start_column=1, end_row=note_r, end_column=max_col)
    nc = ws.cell(
        row=note_r,
        column=1,
        value=(
            "Note: Random draws are executed deterministically in the pure Python engine with a $0.00 limited-liability equity floor "
            "and proportional EBIT Margin σ calibration for thin-margin issuers (no volatile Excel RAND() recalculation churn); "
            "Frequency %, Cumulative %, Driver Variance Share %, and vs. Market flags are live Excel formulas."
        ),
    )
    nc.font = FONT_SMALL
    nc.alignment = ALIGN_LEFT_WRAP

    widths = [18, 14, 14, 12, 14, 14, 14]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

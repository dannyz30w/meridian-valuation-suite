"""Institutional Wall Street Excel styling constants and reusable openpyxl helpers."""

from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

# Wall Street Font Color Conventions
COLOR_INPUT = "0000FF"       # Blue: hardcoded inputs & raw SEC/market data
COLOR_FORMULA = "000000"     # Black: same-sheet formulas
COLOR_LINK = "008000"        # Green: cross-sheet formula links

# Institutional Palette
NAVY = "1B365D"
SLATE_DARK = "334E68"
SLATE_LIGHT = "D9E1F2"
ZEBRA_FILL = "F7F9FC"
INPUT_BG = "FFFDF0"
CENTER_HIGHLIGHT = "E8F0FE"
GOOD_BG = "E6F4EA"
GOOD_FG = "137333"
WARN_BG = "FEF7E0"
WARN_FG = "B06000"
BAD_BG = "FCE8E6"
BAD_FG = "C5221F"
BORDER_GRAY = "CBD5E1"
WHITE = "FFFFFF"

FONT_FAMILY = "Calibri"

# Fonts
FONT_TITLE = Font(name=FONT_FAMILY, size=15, bold=True, color=WHITE)
FONT_SUBTITLE = Font(name=FONT_FAMILY, size=9, italic=True, color="DCE6F1")
FONT_SECTION = Font(name=FONT_FAMILY, size=10, bold=True, color=WHITE)
FONT_HEADER = Font(name=FONT_FAMILY, size=10, bold=True, color=NAVY)
FONT_LABEL = Font(name=FONT_FAMILY, size=10, bold=False, color="1F2937")
FONT_LABEL_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color="0F172A")
FONT_LABEL_ITALIC = Font(name=FONT_FAMILY, size=9, italic=True, color="475569")

FONT_INPUT = Font(name=FONT_FAMILY, size=10, bold=False, color=COLOR_INPUT)
FONT_INPUT_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_INPUT)
FONT_FORMULA = Font(name=FONT_FAMILY, size=10, bold=False, color=COLOR_FORMULA)
FONT_FORMULA_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_FORMULA)
FONT_LINK = Font(name=FONT_FAMILY, size=10, bold=False, color=COLOR_LINK)
FONT_LINK_BOLD = Font(name=FONT_FAMILY, size=10, bold=True, color=COLOR_LINK)
FONT_URL = Font(name=FONT_FAMILY, size=9, underline="single", color="1D4ED8")
FONT_SMALL = Font(name=FONT_FAMILY, size=9, color="475569")

# Fills
FILL_NAVY = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
FILL_SECTION = PatternFill(start_color=SLATE_DARK, end_color=SLATE_DARK, fill_type="solid")
FILL_HEADER = PatternFill(start_color=SLATE_LIGHT, end_color=SLATE_LIGHT, fill_type="solid")
FILL_SUBTOTAL = PatternFill(start_color=SLATE_LIGHT, end_color=SLATE_LIGHT, fill_type="solid")
FILL_ZEBRA = PatternFill(start_color=ZEBRA_FILL, end_color=ZEBRA_FILL, fill_type="solid")
FILL_INPUT = PatternFill(start_color=INPUT_BG, end_color=INPUT_BG, fill_type="solid")
FILL_CENTER = PatternFill(start_color=CENTER_HIGHLIGHT, end_color=CENTER_HIGHLIGHT, fill_type="solid")
FILL_GOOD = PatternFill(start_color=GOOD_BG, end_color=GOOD_BG, fill_type="solid")
FILL_WARN = PatternFill(start_color=WARN_BG, end_color=WARN_BG, fill_type="solid")
FILL_BAD = PatternFill(start_color=BAD_BG, end_color=BAD_BG, fill_type="solid")

# Borders
THIN_GRAY = Side(style="thin", color=BORDER_GRAY)
THIN_NAVY = Side(style="thin", color=NAVY)
DOUBLE_NAVY = Side(style="double", color=NAVY)
MED_NAVY = Side(style="medium", color=NAVY)

BORDER_DATA = Border(bottom=THIN_GRAY)
BORDER_HEADER = Border(top=MED_NAVY, bottom=THIN_NAVY)
BORDER_SUBTOTAL = Border(top=THIN_NAVY, bottom=THIN_NAVY)
BORDER_TOTAL = Border(top=THIN_NAVY, bottom=DOUBLE_NAVY)
BORDER_BOX = Border(top=THIN_GRAY, bottom=THIN_GRAY, left=THIN_GRAY, right=THIN_GRAY)
BORDER_CENTER = Border(top=MED_NAVY, bottom=MED_NAVY, left=MED_NAVY, right=MED_NAVY)

# Alignments
ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
ALIGN_LEFT_INDENT = Alignment(horizontal="left", vertical="center", indent=1)
ALIGN_LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")
ALIGN_CENTER = Alignment(horizontal="center", vertical="center")

# Accounting & Valuation Number Formats
FMT_USD_M = '$#,##0.0;($#,##0.0);"-"'
FMT_NUM_M = '#,##0.0;(#,##0.0);"-"'
FMT_PRICE = '$#,##0.00;($#,##0.00);"-"'
FMT_PCT = '0.0%'
FMT_PCT2 = '0.00%'
FMT_MULT = '0.0"x"'
FMT_DEC2 = '0.00'
FMT_DEC3 = '0.000'
FMT_INT = '#,##0'


def configure_sheet_basics(ws: Worksheet, tab_color: str = NAVY, freeze_cell: str | None = None) -> None:
    ws.views.sheetView[0].showGridLines = False
    ws.sheet_properties.tabColor = tab_color
    if freeze_cell:
        ws.freeze_panes = freeze_cell
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_LETTER
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0


def write_title_banner(
    ws: Worksheet,
    max_col: int,
    title: str,
    subtitle: str,
    start_row: int = 1,
) -> int:
    ws.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=max_col)
    ws.merge_cells(start_row=start_row + 1, start_column=1, end_row=start_row + 1, end_column=max_col)
    c1 = ws.cell(row=start_row, column=1, value=title)
    c1.font = FONT_TITLE
    c1.fill = FILL_NAVY
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    c2 = ws.cell(row=start_row + 1, column=1, value=subtitle)
    c2.font = FONT_SUBTITLE
    c2.fill = FILL_NAVY
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for col in range(1, max_col + 1):
        ws.cell(row=start_row, column=col).fill = FILL_NAVY
        ws.cell(row=start_row + 1, column=col).fill = FILL_NAVY
    ws.row_dimensions[start_row].height = 28
    ws.row_dimensions[start_row + 1].height = 17
    return start_row + 3


def write_section_header(ws: Worksheet, row: int, max_col: int, label: str, start_col: int = 1) -> None:
    ws.merge_cells(start_row=row, start_column=start_col, end_row=row, end_column=max_col)
    c = ws.cell(row=row, column=start_col, value=label)
    c.font = FONT_SECTION
    c.fill = FILL_SECTION
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for col in range(start_col, max_col + 1):
        ws.cell(row=row, column=col).fill = FILL_SECTION
    ws.row_dimensions[row].height = 19

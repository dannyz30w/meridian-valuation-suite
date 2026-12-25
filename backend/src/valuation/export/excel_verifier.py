"""Automated static formula audit + independent Excel formula evaluator + optional Windows Excel COM verifier."""

from __future__ import annotations

import math
import re
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.formula.tokenizer import Token, Tokenizer
from openpyxl.utils import column_index_from_string

from valuation.domain.valuation import ValuationPackage
from valuation.export.cell_registry import CellRegistry
from valuation.export.styles import COLOR_FORMULA, COLOR_INPUT, COLOR_LINK
from valuation.export.workbook_builder import ALL_SHEETS

EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
_CELL_REF_RE = re.compile(r"^\$?([A-Za-z]+)\$?(\d+)$")


def _is_error(v: Any) -> bool:
    return isinstance(v, str) and v in EXCEL_ERRORS


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _excel_percentile(values: list[float], p: float) -> float:
    s = sorted(values)
    n = len(s)
    if n == 1:
        return s[0]
    pos = (n - 1) * p
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


class _RangeValue:
    """Wrapper representing a 2D cell range passed into Excel functions."""

    def __init__(self, cells: list[Any]) -> None:
        self.cells = cells


class ExcelFormulaEvaluator:
    """Strict independent evaluator for classic Excel formulas using openpyxl's Tokenizer."""

    def __init__(self, wb: Workbook) -> None:
        self.wb = wb
        self._cache: dict[tuple[str, str], Any] = {}
        self._visiting: set[tuple[str, str]] = set()

    @staticmethod
    def _norm_coord(coord: str) -> str:
        return coord.replace("$", "").upper()

    @staticmethod
    def _split_ref(raw: str, current_sheet: str) -> tuple[str, str]:
        if "!" in raw:
            sh, ref = raw.rsplit("!", 1)
            sh = sh.strip()
            if sh.startswith("'") and sh.endswith("'"):
                sh = sh[1:-1].replace("''", "'")
            return sh, ref.strip()
        return current_sheet, raw.strip()

    def eval_cell(self, sheet: str, coord: str) -> Any:
        if sheet not in self.wb.sheetnames:
            return "#REF!"
        norm = self._norm_coord(coord)
        key = (sheet, norm)
        if key in self._cache:
            return self._cache[key]
        if key in self._visiting:
            return "#REF!"

        m = _CELL_REF_RE.match(norm)
        if not m:
            return "#REF!"
        ws = self.wb[sheet]
        raw = ws[norm].value
        if isinstance(raw, str) and raw.startswith("="):
            self._visiting.add(key)
            try:
                res = self.eval_formula(raw, sheet)
            finally:
                self._visiting.discard(key)
        else:
            res = raw
        self._cache[key] = res
        return res

    def _eval_range(self, sheet: str, ref_part: str) -> _RangeValue | str:
        if sheet not in self.wb.sheetnames:
            return "#REF!"
        parts = ref_part.split(":")
        if len(parts) != 2:
            return "#REF!"
        m1 = _CELL_REF_RE.match(self._norm_coord(parts[0]))
        m2 = _CELL_REF_RE.match(self._norm_coord(parts[1]))
        if not m1 or not m2:
            return "#REF!"
        c1, r1 = column_index_from_string(m1.group(1)), int(m1.group(2))
        c2, r2 = column_index_from_string(m2.group(1)), int(m2.group(2))
        c_lo, c_hi = min(c1, c2), max(c1, c2)
        r_lo, r_hi = min(r1, r2), max(r1, r2)
        ws = self.wb[sheet]
        vals: list[Any] = []
        for rr in range(r_lo, r_hi + 1):
            for cc in range(c_lo, c_hi + 1):
                coord = ws.cell(row=rr, column=cc).coordinate
                vals.append(self.eval_cell(sheet, coord))
        return _RangeValue(vals)

    def eval_formula(self, formula: str, current_sheet: str) -> Any:
        try:
            tok = Tokenizer(formula)
        except Exception:
            return "#VALUE!"
        items = [t for t in tok.items if t.type != Token.WSPACE]
        parser = _FormulaParser(self, items, current_sheet)
        try:
            val = parser.parse_comparison()
            if parser.pos != len(items):
                return "#VALUE!"
            return val
        except _EvalError as exc:
            return exc.code
        except ZeroDivisionError:
            return "#DIV/0!"
        except Exception:
            return "#VALUE!"


class _EvalError(Exception):
    def __init__(self, code: str) -> None:
        self.code = code


class _FormulaParser:
    def __init__(self, evaluator: ExcelFormulaEvaluator, tokens: list[Token], sheet: str) -> None:
        self.ev = evaluator
        self.tokens = tokens
        self.sheet = sheet
        self.pos = 0

    def peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> Token:
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def _to_num(self, v: Any) -> float:
        if _is_error(v):
            raise _EvalError(v)
        if v is None or v == "":
            return 0.0
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if _is_num(v):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError as exc:
                raise _EvalError("#VALUE!") from exc
        raise _EvalError("#VALUE!")

    def _flatten_nums(self, args: list[Any]) -> list[float]:
        out: list[float] = []
        for a in args:
            if isinstance(a, _RangeValue):
                for c in a.cells:
                    if _is_error(c):
                        raise _EvalError(c)
                    if _is_num(c):
                        out.append(float(c))
            else:
                if _is_error(a):
                    raise _EvalError(a)
                if _is_num(a):
                    out.append(float(a))
        return out

    def _skip_expr(self) -> None:
        """Advance past one argument expression without evaluating (for short-circuit IF)."""
        depth = 0
        while self.pos < len(self.tokens):
            t = self.tokens[self.pos]
            if t.type == Token.FUNC and t.subtype == Token.OPEN:
                depth += 1
            elif t.type == Token.PAREN and t.subtype == Token.OPEN:
                depth += 1
            elif (t.type in (Token.FUNC, Token.PAREN)) and t.subtype == Token.CLOSE:
                if depth == 0:
                    return
                depth -= 1
            elif t.type == Token.SEP and depth == 0:
                return
            self.pos += 1

    def parse_comparison(self) -> Any:
        left = self.parse_add()
        while True:
            t = self.peek()
            if t and t.type == Token.OP_IN and t.value in ("=", "<>", "<", "<=", ">", ">="):
                op = self.consume().value
                right = self.parse_add()
                if _is_error(left):
                    return left
                if _is_error(right):
                    return right
                if isinstance(left, str) and isinstance(right, str):
                    lv, rv = left.lower(), right.lower()
                elif _is_num(left) and _is_num(right):
                    lv, rv = float(left), float(right)
                elif isinstance(left, bool) and isinstance(right, bool):
                    lv, rv = left, right
                else:
                    # Excel cross-type ordering: number < text < bool
                    def rank(x: Any) -> int:
                        if x is None:
                            return 0
                        if _is_num(x):
                            return 1
                        if isinstance(x, str):
                            return 2
                        return 3

                    if op == "=":
                        left = (left is None and right == 0) or (right is None and left == 0)
                        continue
                    if op == "<>":
                        left = not ((left is None and right == 0) or (right is None and left == 0))
                        continue
                    lv, rv = rank(left), rank(right)
                if op == "=":
                    left = lv == rv
                elif op == "<>":
                    left = lv != rv
                elif op == "<":
                    left = lv < rv
                elif op == "<=":
                    left = lv <= rv
                elif op == ">":
                    left = lv > rv
                elif op == ">=":
                    left = lv >= rv
            else:
                break
        return left

    def parse_add(self) -> Any:
        left = self.parse_mul()
        while True:
            t = self.peek()
            if t and t.type == Token.OP_IN and t.value in ("+", "-"):
                op = self.consume().value
                right = self.parse_mul()
                ln, rn = self._to_num(left), self._to_num(right)
                left = ln + rn if op == "+" else ln - rn
            else:
                break
        return left

    def parse_mul(self) -> Any:
        left = self.parse_pow()
        while True:
            t = self.peek()
            if t and t.type == Token.OP_IN and t.value in ("*", "/"):
                op = self.consume().value
                right = self.parse_pow()
                ln, rn = self._to_num(left), self._to_num(right)
                if op == "/":
                    if rn == 0.0:
                        return "#DIV/0!"
                    left = ln / rn
                else:
                    left = ln * rn
            else:
                break
        return left

    def parse_pow(self) -> Any:
        base = self.parse_unary()
        t = self.peek()
        if t and t.type == Token.OP_IN and t.value == "^":
            self.consume()
            exp = self.parse_pow()  # right-associative
            bn, en = self._to_num(base), self._to_num(exp)
            try:
                res = bn**en
            except (OverflowError, ValueError):
                return "#NUM!"
            if isinstance(res, complex) or not math.isfinite(res):
                return "#NUM!"
            return res
        return base

    def parse_unary(self) -> Any:
        t = self.peek()
        if t and t.type == Token.OP_PRE and t.value in ("+", "-"):
            op = self.consume().value
            val = self.parse_unary()
            vn = self._to_num(val)
            return -vn if op == "-" else vn
        return self.parse_primary()

    def parse_primary(self) -> Any:
        t = self.peek()
        if t is None:
            raise _EvalError("#VALUE!")

        if t.type == Token.PAREN and t.subtype == Token.OPEN:
            self.consume()
            val = self.parse_comparison()
            end_t = self.consume()
            if not (end_t.type == Token.PAREN and end_t.subtype == Token.CLOSE):
                raise _EvalError("#VALUE!")
            return val

        if t.type == Token.FUNC and t.subtype == Token.OPEN:
            return self.parse_function()

        if t.type == Token.OPERAND:
            tok = self.consume()
            if tok.subtype == Token.NUMBER:
                return float(tok.value)
            if tok.subtype == Token.TEXT:
                s = tok.value
                if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
                    return s[1:-1].replace('""', '"')
                return s
            if tok.subtype == Token.LOGICAL:
                return tok.value.upper() == "TRUE"
            if tok.subtype == Token.ERROR:
                return tok.value.upper()
            if tok.subtype == Token.RANGE:
                sh, ref = self.ev._split_ref(tok.value, self.sheet)
                if ":" in ref:
                    return self.ev._eval_range(sh, ref)
                return self.ev.eval_cell(sh, ref)

        raise _EvalError("#VALUE!")

    def parse_function(self) -> Any:
        func_tok = self.consume()
        fname = func_tok.value[:-1].upper() if func_tok.value.endswith("(") else func_tok.value.upper()

        # Short-circuiting IF(cond, true_branch, [false_branch])
        if fname == "IF":
            cond = self.parse_comparison()
            if _is_error(cond):
                while self.pos < len(self.tokens):
                    tt = self.consume()
                    if tt.type == Token.FUNC and tt.subtype == Token.CLOSE:
                        break
                return cond
            truth = bool(cond) if isinstance(cond, bool) else (self._to_num(cond) != 0.0)
            has_sep = self.peek() and self.peek().type == Token.SEP
            if not has_sep:
                raise _EvalError("#VALUE!")
            self.consume()  # ,
            if truth:
                res = self.parse_comparison()
                if self.peek() and self.peek().type == Token.SEP:
                    self.consume()
                    self._skip_expr()
                self._expect_func_close()
                return res
            else:
                self._skip_expr()
                if self.peek() and self.peek().type == Token.SEP:
                    self.consume()
                    res = self.parse_comparison()
                else:
                    res = False
                self._expect_func_close()
                return res

        # Parse all arguments eagerly for standard functions
        args: list[Any] = []
        if not (self.peek() and self.peek().type == Token.FUNC and self.peek().subtype == Token.CLOSE):
            while True:
                args.append(self.parse_comparison())
                nxt = self.peek()
                if nxt and nxt.type == Token.SEP:
                    self.consume()
                    continue
                break
        self._expect_func_close()

        if fname == "IFERROR":
            if len(args) != 2:
                return "#VALUE!"
            return args[1] if _is_error(args[0]) else args[0]

        if fname == "ISNUMBER":
            return len(args) == 1 and _is_num(args[0])

        if fname == "ABS":
            return abs(self._to_num(args[0]))

        if fname == "AND":
            for a in args:
                items = a.cells if isinstance(a, _RangeValue) else [a]
                for x in items:
                    if _is_error(x):
                        return x
                    if x is None:
                        continue
                    if not (x if isinstance(x, bool) else self._to_num(x) != 0.0):
                        return False
            return True

        if fname == "OR":
            for a in args:
                items = a.cells if isinstance(a, _RangeValue) else [a]
                for x in items:
                    if _is_error(x):
                        return x
                    if x is None:
                        continue
                    if x if isinstance(x, bool) else self._to_num(x) != 0.0:
                        return True
            return False

        if fname == "SUM":
            return sum(self._flatten_nums(args))

        if fname == "SUMPRODUCT":
            if len(args) < 2:
                return "#VALUE!"
            vecs: list[list[float]] = []
            for a in args:
                cells = a.cells if isinstance(a, _RangeValue) else [a]
                vec = []
                for c in cells:
                    if _is_error(c):
                        return c
                    vec.append(float(c) if _is_num(c) else 0.0)
                vecs.append(vec)
            length = len(vecs[0])
            if any(len(v) != length for v in vecs):
                return "#VALUE!"
            total = 0.0
            for i in range(length):
                prod = 1.0
                for v in vecs:
                    prod *= v[i]
                total += prod
            return total

        if fname == "AVERAGE":
            nums = self._flatten_nums(args)
            return sum(nums) / len(nums) if nums else "#DIV/0!"

        if fname == "MEDIAN":
            nums = self._flatten_nums(args)
            return statistics.median(nums) if nums else "#NUM!"

        if fname == "PERCENTILE":
            if len(args) != 2:
                return "#VALUE!"
            nums = self._flatten_nums([args[0]])
            p = self._to_num(args[1])
            if not nums or p < 0.0 or p > 1.0:
                return "#NUM!"
            return _excel_percentile(nums, p)

        if fname == "COUNT":
            return len(self._flatten_nums(args))

        if fname == "COUNTIF":
            if len(args) != 2:
                return "#VALUE!"
            rng = args[0]
            crit = args[1]
            cells = rng.cells if isinstance(rng, _RangeValue) else [rng]
            cnt = 0
            for c in cells:
                if isinstance(crit, str) and isinstance(c, str):
                    if c.lower() == crit.lower():
                        cnt += 1
                elif c == crit:
                    cnt += 1
            return cnt

        if fname == "MAX":
            nums = self._flatten_nums(args)
            return max(nums) if nums else 0.0

        if fname == "MIN":
            nums = self._flatten_nums(args)
            return min(nums) if nums else 0.0

        # Unknown / unsupported function -> strict Excel #NAME? error
        return "#NAME?"

    def _expect_func_close(self) -> None:
        tok = self.peek()
        if tok and tok.type == Token.FUNC and tok.subtype == Token.CLOSE:
            self.consume()
        else:
            raise _EvalError("#VALUE!")


@dataclass
class VerificationReport:
    passed: bool
    formula_count: int = 0
    input_count: int = 0
    missing_formulas: list[str] = field(default_factory=list)
    color_violations: list[str] = field(default_factory=list)
    xlfn_violations: list[str] = field(default_factory=list)
    excel_errors: list[str] = field(default_factory=list)
    null_formulas: list[str] = field(default_factory=list)
    parity_checks: dict[str, dict[str, float]] = field(default_factory=dict)
    parity_failures: list[str] = field(default_factory=list)


def _normalize_rgb(font_color) -> str | None:
    if font_color is None or font_color.rgb is None:
        return None
    rgb = str(font_color.rgb).upper()
    return rgb[-6:] if len(rgb) >= 6 else rgb


def verify_workbook_static(xlsx_path: Path, reg: CellRegistry) -> VerificationReport:
    """Verify live formulas exist, zero _xlfn incompatibilities, and Blue/Black/Green colors hold."""
    wb = load_workbook(str(xlsx_path), data_only=False)
    missing: list[str] = []
    color_viols: list[str] = []
    xlfn_viols: list[str] = []
    link_set = set(reg.link_cells)

    for sh in ALL_SHEETS:
        if sh not in wb.sheetnames:
            missing.append(f"Missing tab: {sh}")

    for sheet_name, addr in reg.formula_cells:
        ws = wb[sheet_name]
        cell = ws[addr]
        val = cell.value
        if not isinstance(val, str) or not val.startswith("="):
            missing.append(f"{sheet_name}!{addr}: expected formula, got {val!r}")
            continue
        if "_xlfn" in val.lower():
            xlfn_viols.append(f"{sheet_name}!{addr}: contains _xlfn ({val})")
        rgb = _normalize_rgb(cell.font.color if cell.font else None)
        expected_rgb = COLOR_LINK if (sheet_name, addr) in link_set else COLOR_FORMULA
        if rgb and rgb != expected_rgb:
            color_viols.append(f"{sheet_name}!{addr}: expected #{expected_rgb}, got #{rgb}")

    for sheet_name, addr in reg.input_cells:
        ws = wb[sheet_name]
        cell = ws[addr]
        rgb = _normalize_rgb(cell.font.color if cell.font else None)
        if rgb and rgb != COLOR_INPUT:
            color_viols.append(f"{sheet_name}!{addr} (input): expected #{COLOR_INPUT}, got #{rgb}")

    for sh in wb.sheetnames:
        ws = wb[sh]
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("=") and "_xlfn" in cell.value.lower():
                    tag = f"{sh}!{cell.coordinate}"
                    if tag not in xlfn_viols:
                        xlfn_viols.append(f"{tag}: {cell.value}")

    passed = not missing and not color_viols and not xlfn_viols
    return VerificationReport(
        passed=passed,
        formula_count=len(reg.formula_cells),
        input_count=len(reg.input_cells),
        missing_formulas=missing,
        color_violations=color_viols,
        xlfn_violations=xlfn_viols,
    )


def _run_parity_checks(
    getter,
    reg: CellRegistry,
    pkg: ValuationPackage,
) -> tuple[dict[str, dict[str, float]], list[str]]:
    parity: dict[str, dict[str, float]] = {}
    failures: list[str] = []

    def check(name: str, key: str, py_val: float | None, tol: float):
        if py_val is None:
            return
        coord = reg.get(key)
        ex_val = getter(coord.sheet, coord.local_ref())
        if not _is_num(ex_val):
            failures.append(f"{name}: evaluated to {ex_val!r} instead of numeric (Python={py_val:.4f})")
            return
        diff = abs(float(ex_val) - float(py_val))
        parity[name] = {"excel": round(float(ex_val), 6), "python": round(float(py_val), 6), "diff": round(diff, 6)}
        if diff > tol:
            failures.append(f"{name}: Excel={ex_val:.4f} vs Python={py_val:.4f} (diff={diff:.4f} > tol={tol})")

    check("EV Bridge - Enterprise Value ($M)", "exec.ev.total", pkg.ev_bridge.enterprise_value, tol=0.25)
    check("WACC", "dcf.wacc", pkg.dcf.wacc.wacc, tol=0.0002)
    check("DCF PGM Implied EV ($M)", "dcf.pgm.ev", pkg.dcf.perpetuity_growth_result.implied_enterprise_value, tol=1.0)
    check("DCF PGM Implied Share Price ($)", "dcf.pgm.price", pkg.dcf.perpetuity_growth_result.implied_share_price, tol=0.02)
    check("DCF Exit Implied EV ($M)", "dcf.exit.ev", pkg.dcf.exit_multiple_result.implied_enterprise_value, tol=1.0)
    check("DCF Exit Implied Share Price ($)", "dcf.exit.price", pkg.dcf.exit_multiple_result.implied_share_price, tol=0.02)
    check("Sensitivity PGM Center Cell ($)", "dcf.sens.pgm.r2c2", pkg.dcf.perpetuity_growth_result.implied_share_price, tol=0.01)
    check("Sensitivity Exit Center Cell ($)", "dcf.sens.exit.r2c2", pkg.dcf.exit_multiple_result.implied_share_price, tol=0.01)
    if pkg.comps.summary_stats.ev_ebitda.median is not None:
        check("Comps Peer Median EV/EBITDA", "comps.median.ev_ebitda", pkg.comps.summary_stats.ev_ebitda.median, tol=0.02)

    # Phase 2 LBO Parity Checks
    check("LBO Sources - Uses Check ($M)", "lbo.su_check", 0.0, tol=0.01)
    check("LBO Sponsor Equity ($M)", "lbo.sponsor_eq", pkg.lbo.sources_and_uses.sponsor_equity, tol=0.5)
    check("LBO Exit Debt Y5 ($M)", "lbo.eop_debt.y5", pkg.lbo.exit_total_debt, tol=0.5)
    check("LBO Exit Equity ($M)", "lbo.exit_eq", pkg.lbo.exit_sponsor_equity, tol=1.0)
    check("LBO Value Creation Bridge Diff ($M)", "lbo.bridge_diff", 0.0, tol=0.05)
    if pkg.lbo.mom is not None:
        check("LBO MoM (x)", "lbo.mom", pkg.lbo.mom, tol=0.005)
    if pkg.lbo.irr is not None:
        check("LBO 5Y IRR", "lbo.irr", pkg.lbo.irr, tol=0.0005)
        check("LBO Sensitivity IRR Center", "lbo.sens.irr.r2c2", pkg.lbo.irr, tol=0.0005)
    if pkg.lbo.ability_to_pay.irr_20_price is not None:
        check("LBO Ability-to-Pay @ 20% IRR ($)", "lbo.atp.20pct", pkg.lbo.ability_to_pay.irr_20_price, tol=0.05)

    # Capital Efficiency & Bear / Base / Bull Scenario Parity Checks
    ce = pkg.capital_efficiency
    if ce.roic is not None:
        check("ROIC (LTM)", "exec.ce.roic", ce.roic, tol=0.0005)
    if ce.roic_wacc_spread is not None:
        check("ROIC - WACC Spread", "exec.ce.spread", ce.roic_wacc_spread, tol=0.0005)
    if ce.ufcf_to_ebitda is not None:
        check("Yr 1 UFCF / EBITDA", "exec.ce.ufcf_ebitda", ce.ufcf_to_ebitda, tol=0.0005)
    if ce.fcf_to_net_income is not None:
        check("LTM FCF / Net Income", "exec.ce.fcf_ni", ce.fcf_to_net_income, tol=0.0005)
    for sc in pkg.scenarios:
        check(f"Scenario {sc.label} Blended Price ($)", f"exec.scen.{sc.case}.blended", sc.blended_share_price, tol=0.02)
    return parity, failures


def verify_workbook_evaluated_python(
    xlsx_path: Path,
    reg: CellRegistry,
    pkg: ValuationPackage,
) -> VerificationReport:
    """Independently parse & evaluate every formula in the .xlsx workbook and verify zero errors + Python parity."""
    wb = load_workbook(str(xlsx_path), data_only=False)
    evaluator = ExcelFormulaEvaluator(wb)
    errors: list[str] = []
    nulls: list[str] = []

    for sh in wb.sheetnames:
        ws = wb[sh]
        for row in ws.iter_rows():
            for cell in row:
                raw = cell.value
                if isinstance(raw, str) and raw.startswith("="):
                    val = evaluator.eval_cell(sh, cell.coordinate)
                    if _is_error(val):
                        errors.append(f"{sh}!{cell.coordinate} = {val!r} (formula: {raw!r})")
                    elif val is None:
                        nulls.append(f"{sh}!{cell.coordinate} evaluated to None (formula: {raw!r})")

    parity, parity_failures = _run_parity_checks(
        lambda s, c: evaluator.eval_cell(s, c),
        reg,
        pkg,
    )
    passed = not errors and not nulls and not parity_failures
    return VerificationReport(
        passed=passed,
        formula_count=len(reg.formula_cells),
        input_count=len(reg.input_cells),
        excel_errors=errors,
        null_formulas=nulls,
        parity_checks=parity,
        parity_failures=parity_failures,
    )


def recalculate_with_excel_com(input_xlsx: Path, output_xlsx: Path, timeout_sec: int = 90) -> None:
    """Optional: open workbook in headless local Microsoft Excel, force full recalc, save cached values."""
    src = str(input_xlsx.resolve()).replace("'", "''")
    dst = str(output_xlsx.resolve()).replace("'", "''")
    output_xlsx.parent.mkdir(parents=True, exist_ok=True)
    if output_xlsx.exists():
        output_xlsx.unlink()

    ps_script = f"""
$ErrorActionPreference = 'Stop'
$excel = $null
$wb = $null
try {{
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.AskToUpdateLinks = $false
    $excel.AutomationSecurity = 3
    $wb = $excel.Workbooks.Open('{src}', 0, $true)
    $wb.ForceFullCalculation = $true
    $excel.CalculateFullRebuild()
    $wb.SaveCopyAs('{dst}')
}} finally {{
    if ($wb -ne $null) {{ try {{ $wb.Close($false) | Out-Null }} catch {{}}; [System.Runtime.Interopservices.Marshal]::ReleaseComObject($wb) | Out-Null }}
    if ($excel -ne $null) {{ try {{ $excel.Quit() }} catch {{}}; [System.Runtime.Interopservices.Marshal]::ReleaseComObject($excel) | Out-Null }}
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}}
"""
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=timeout_sec,
    )
    if proc.returncode != 0 or not output_xlsx.exists():
        raise RuntimeError(
            f"Excel COM recalculation failed (exit {proc.returncode}).\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )


def verify_workbook_evaluated(
    recalc_xlsx: Path,
    reg: CellRegistry,
    pkg: ValuationPackage,
) -> VerificationReport:
    """Inspect Excel COM-recalculated workbook for zero errors and exact parity vs Python engine."""
    wb_val = load_workbook(str(recalc_xlsx), data_only=True)
    wb_fml = load_workbook(str(recalc_xlsx), data_only=False)

    errors: list[str] = []
    nulls: list[str] = []

    for sh in wb_val.sheetnames:
        ws_v = wb_val[sh]
        ws_f = wb_fml[sh]
        for row in ws_v.iter_rows():
            for cell in row:
                v = cell.value
                if isinstance(v, str) and any(err in v for err in EXCEL_ERRORS):
                    errors.append(f"{sh}!{cell.coordinate} = {v!r} (formula: {ws_f[cell.coordinate].value!r})")
                f_raw = ws_f[cell.coordinate].value
                if isinstance(f_raw, str) and f_raw.startswith("=") and v is None:
                    nulls.append(f"{sh}!{cell.coordinate} evaluated to None (formula: {f_raw!r})")

    parity, parity_failures = _run_parity_checks(
        lambda s, c: wb_val[s][c].value,
        reg,
        pkg,
    )
    passed = not errors and not nulls and not parity_failures
    return VerificationReport(
        passed=passed,
        formula_count=len(reg.formula_cells),
        input_count=len(reg.input_cells),
        excel_errors=errors,
        null_formulas=nulls,
        parity_checks=parity,
        parity_failures=parity_failures,
    )

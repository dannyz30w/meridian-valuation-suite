"""Semantic cell coordinate registry preventing fragile hardcoded Excel cell references."""

from __future__ import annotations

from dataclasses import dataclass

from openpyxl.utils import get_column_letter


@dataclass(frozen=True)
class CellCoord:
    sheet: str
    col: int
    row: int

    @property
    def col_letter(self) -> str:
        return get_column_letter(self.col)

    def local_ref(self, abs_col: bool = False, abs_row: bool = False) -> str:
        c = f"${self.col_letter}" if abs_col else self.col_letter
        r = f"${self.row}" if abs_row else str(self.row)
        return f"{c}{r}"

    def cross_ref(self, abs_col: bool = False, abs_row: bool = False) -> str:
        quoted = f"'{self.sheet}'" if (" " in self.sheet or "&" in self.sheet or "-" in self.sheet) else self.sheet
        return f"{quoted}!{self.local_ref(abs_col=abs_col, abs_row=abs_row)}"


class CellRegistry:
    """Tracks semantic keys -> Excel (sheet, col, row) coordinates and expected formula cells."""

    def __init__(self) -> None:
        self._coords: dict[str, CellCoord] = {}
        self.formula_cells: list[tuple[str, str]] = []  # (sheet_name, cell_address)
        self.link_cells: list[tuple[str, str]] = []
        self.input_cells: list[tuple[str, str]] = []

    def register(self, key: str, sheet: str, col: int, row: int) -> CellCoord:
        coord = CellCoord(sheet=sheet, col=col, row=row)
        self._coords[key] = coord
        return coord

    def get(self, key: str) -> CellCoord:
        if key not in self._coords:
            raise KeyError(f"Semantic cell key '{key}' is not registered.")
        return self._coords[key]

    def ref(self, key: str, abs_col: bool = False, abs_row: bool = False) -> str:
        return self.get(key).local_ref(abs_col=abs_col, abs_row=abs_row)

    def xref(self, key: str, abs_col: bool = False, abs_row: bool = False) -> str:
        return self.get(key).cross_ref(abs_col=abs_col, abs_row=abs_row)

    def range_ref(self, start_key: str, end_key: str, cross: bool = False) -> str:
        s = self.get(start_key)
        e = self.get(end_key)
        if s.sheet != e.sheet:
            raise ValueError(f"Range spans different sheets: {s.sheet} vs {e.sheet}")
        if cross:
            quoted = f"'{s.sheet}'" if (" " in s.sheet or "&" in s.sheet or "-" in s.sheet) else s.sheet
            return f"{quoted}!{s.local_ref()}:{e.local_ref()}"
        return f"{s.local_ref()}:{e.local_ref()}"

    def mark_formula(self, sheet: str, col: int, row: int, is_link: bool = False) -> None:
        addr = f"{get_column_letter(col)}{row}"
        self.formula_cells.append((sheet, addr))
        if is_link:
            self.link_cells.append((sheet, addr))

    def mark_input(self, sheet: str, col: int, row: int) -> None:
        addr = f"{get_column_letter(col)}{row}"
        self.input_cells.append((sheet, addr))

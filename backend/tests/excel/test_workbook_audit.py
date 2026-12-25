"""Automated Excel static formula audit + independent formula evaluation & parity tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from valuation.api.service import ValuationService
from valuation.export.excel_verifier import (
    recalculate_with_excel_com,
    verify_workbook_evaluated,
    verify_workbook_evaluated_python,
    verify_workbook_static,
)

TEST_TICKERS = ["AAPL", "COST", "MSFT"]
EXCEL_EXE = Path(r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE")


@pytest.fixture(scope="module")
def valuation_service() -> ValuationService:
    return ValuationService()


@pytest.mark.excel
@pytest.mark.parametrize("ticker", TEST_TICKERS)
def test_workbook_static_and_evaluated_formula_audit(
    valuation_service: ValuationService,
    ticker: str,
):
    out_dir = valuation_service.settings.resolved_outputs_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_xlsx = out_dir / f"{ticker}_Institutional_Valuation.xlsx"

    build_res, pkg = valuation_service.export_xlsx(ticker=ticker, output_path=raw_xlsx)
    assert raw_xlsx.exists() and raw_xlsx.stat().st_size > 10_000

    # 1. Static formula, _xlfn compatibility, and Wall Street color check
    static_report = verify_workbook_static(raw_xlsx, build_res.registry)
    assert static_report.formula_count > 200, f"Expected >200 live formulas, got {static_report.formula_count}"
    assert not static_report.missing_formulas, f"Missing formulas: {static_report.missing_formulas[:10]}"
    assert not static_report.xlfn_violations, f"_xlfn violations: {static_report.xlfn_violations[:10]}"
    assert not static_report.color_violations, f"Color violations: {static_report.color_violations[:10]}"
    assert static_report.passed

    # 2. Independent strict Excel formula evaluation + zero-error + numerical parity check
    eval_report = verify_workbook_evaluated_python(raw_xlsx, build_res.registry, pkg)
    assert not eval_report.excel_errors, f"Formula errors in {ticker}: {eval_report.excel_errors[:10]}"
    assert not eval_report.null_formulas, f"Null formulas in {ticker}: {eval_report.null_formulas[:10]}"
    assert not eval_report.parity_failures, f"Parity failures in {ticker}: {eval_report.parity_failures}"
    assert eval_report.passed

    # 3. Optional desktop Excel COM pass when RUN_EXCEL_COM=1
    if os.getenv("RUN_EXCEL_COM") == "1" and EXCEL_EXE.exists():
        recalc_xlsx = out_dir / f"{ticker}_Institutional_Valuation_recalc.xlsx"
        recalculate_with_excel_com(raw_xlsx, recalc_xlsx)
        com_report = verify_workbook_evaluated(recalc_xlsx, build_res.registry, pkg)
        assert not com_report.excel_errors, f"Excel COM errors in {ticker}: {com_report.excel_errors}"
        assert not com_report.null_formulas, f"Excel COM null formulas in {ticker}: {com_report.null_formulas}"
        assert not com_report.parity_failures, f"Excel COM parity failures in {ticker}: {com_report.parity_failures}"
        assert com_report.passed

"""FastAPI route definitions for Automated Institutional Valuation Suite."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from valuation.api.service import ValuationService
from valuation.domain.valuation import (
    DCFAssumptions,
    LBOAssumptions,
    MonteCarloAssumptions,
    ValuationPackage,
)
from valuation.ingestion.market_client import MarketDataError
from valuation.ingestion.sec_client import SECClientError

router = APIRouter(prefix="/api")

_service: ValuationService | None = None


def get_service() -> ValuationService:
    global _service
    if _service is None:
        _service = ValuationService()
    return _service


class RecalculateRequest(BaseModel):
    ticker: str
    assumptions: DCFAssumptions
    peers: list[str] | None = None
    lbo_assumptions: LBOAssumptions | None = None
    mc_assumptions: MonteCarloAssumptions | None = None
    active_scenario: str = "base"
    base_assumptions: DCFAssumptions | None = None


class LBORecalculateRequest(BaseModel):
    ticker: str
    dcf_assumptions: DCFAssumptions
    lbo_assumptions: LBOAssumptions
    mc_assumptions: MonteCarloAssumptions | None = None
    peers: list[str] | None = None
    active_scenario: str = "base"
    base_assumptions: DCFAssumptions | None = None


class MonteCarloRunRequest(BaseModel):
    ticker: str
    dcf_assumptions: DCFAssumptions
    mc_assumptions: MonteCarloAssumptions
    lbo_assumptions: LBOAssumptions | None = None
    peers: list[str] | None = None
    active_scenario: str = "base"
    base_assumptions: DCFAssumptions | None = None


class UpdatePeersRequest(BaseModel):
    ticker: str
    peers: list[str]
    assumptions: DCFAssumptions | None = None
    lbo_assumptions: LBOAssumptions | None = None
    mc_assumptions: MonteCarloAssumptions | None = None
    active_scenario: str = "base"
    base_assumptions: DCFAssumptions | None = None


class ExportRequest(BaseModel):
    ticker: str
    assumptions: DCFAssumptions | None = None
    lbo_assumptions: LBOAssumptions | None = None
    mc_assumptions: MonteCarloAssumptions | None = None
    peers: list[str] | None = None
    active_scenario: str = "base"
    base_assumptions: DCFAssumptions | None = None


@router.get("/health")
def health() -> dict:
    svc = get_service()
    excel_available = Path(r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE").exists() or bool(
        shutil.which("excel")
    )
    return {
        "status": "ok",
        "service": "meridian-valuation",
        "sec_user_agent_configured": not svc.settings.is_placeholder_user_agent,
        "excel_com_available": excel_available,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/analyze/{ticker}", response_model=ValuationPackage)
def analyze_ticker(
    ticker: str,
    force_refresh: bool = Query(default=False),
    include_operating_leases: bool = Query(default=False),
    mid_year_convention: bool = Query(default=True),
) -> ValuationPackage:
    try:
        return get_service().analyze(
            ticker=ticker,
            force_refresh=force_refresh,
            include_operating_leases=include_operating_leases,
            mid_year_convention=mid_year_convention,
        )
    except (SECClientError, MarketDataError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unexpected analysis error: {exc}") from exc


@router.post("/recalculate", response_model=ValuationPackage)
def recalculate(req: RecalculateRequest) -> ValuationPackage:
    try:
        return get_service().recalculate(
            ticker=req.ticker,
            assumptions=req.assumptions,
            peers=req.peers,
            lbo_assumptions=req.lbo_assumptions,
            mc_assumptions=req.mc_assumptions,
            active_scenario=req.active_scenario,
            base_assumptions=req.base_assumptions,
        )
    except (ValueError, SECClientError, MarketDataError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lbo/recalculate", response_model=ValuationPackage)
def recalculate_lbo(req: LBORecalculateRequest) -> ValuationPackage:
    try:
        return get_service().recalculate(
            ticker=req.ticker,
            assumptions=req.dcf_assumptions,
            peers=req.peers,
            lbo_assumptions=req.lbo_assumptions,
            mc_assumptions=req.mc_assumptions,
            active_scenario=req.active_scenario,
            base_assumptions=req.base_assumptions,
        )
    except (ValueError, SECClientError, MarketDataError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/montecarlo/run", response_model=ValuationPackage)
def run_montecarlo(req: MonteCarloRunRequest) -> ValuationPackage:
    try:
        return get_service().recalculate(
            ticker=req.ticker,
            assumptions=req.dcf_assumptions,
            peers=req.peers,
            lbo_assumptions=req.lbo_assumptions,
            mc_assumptions=req.mc_assumptions,
            active_scenario=req.active_scenario,
            base_assumptions=req.base_assumptions,
        )
    except (ValueError, SECClientError, MarketDataError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/peers/update", response_model=ValuationPackage)
def update_peers(req: UpdatePeersRequest) -> ValuationPackage:
    try:
        return get_service().analyze(
            ticker=req.ticker,
            force_refresh=False,
            peer_override=req.peers,
            assumptions_override=req.assumptions,
            lbo_assumptions_override=req.lbo_assumptions,
            mc_assumptions_override=req.mc_assumptions,
            include_operating_leases=req.assumptions.include_operating_leases if req.assumptions else False,
            mid_year_convention=req.assumptions.mid_year_convention if req.assumptions else True,
            active_scenario=req.active_scenario,
            base_assumptions_override=req.base_assumptions,
        )
    except (ValueError, SECClientError, MarketDataError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/export/xlsx")
def export_xlsx(req: ExportRequest) -> Response:
    try:
        build_res, pkg = get_service().export_xlsx(
            ticker=req.ticker,
            assumptions=req.assumptions,
            lbo_assumptions=req.lbo_assumptions,
            mc_assumptions=req.mc_assumptions,
            peers=req.peers,
            active_scenario=req.active_scenario,
            base_assumptions=req.base_assumptions,
        )
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filename = f"{pkg.ticker}_Meridian_Valuation_{stamp}.xlsx"
        data = build_res.output_path.read_bytes()
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except (ValueError, SECClientError, MarketDataError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

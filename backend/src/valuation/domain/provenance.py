"""Pure domain models for provenance tracking and audit logging."""

from __future__ import annotations

from datetime import date
from enum import Enum

from pydantic import BaseModel, Field


class SourceType(str, Enum):
    SEC_XBRL = "SEC_XBRL"
    SEC_COMPOSITE = "SEC_COMPOSITE"
    LTM_COMPUTED = "LTM_COMPUTED"
    DERIVED = "DERIVED"
    MARKET_DATA = "MARKET_DATA"
    FALLBACK = "FALLBACK"
    MISSING = "MISSING"


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class FilingRef(BaseModel):
    """Exact reference to a single reported SEC XBRL fact."""

    tag: str
    taxonomy: str = "us-gaap"
    form: str
    filed: date
    accn: str
    start: date | None = None
    end: date
    raw_value: float
    unit: str = "USD"
    sec_url: str


class CellValue(BaseModel):
    """A standardized financial line item carrying full audit provenance."""

    value: float | None = None
    unit: str = "USD_M"  # USD_M | SHARES_M | USD_PER_SHARE | RATIO
    source_type: SourceType = SourceType.MISSING
    concept_label: str = ""
    formula_note: str | None = None
    filings: list[FilingRef] = Field(default_factory=list)


class AuditEntry(BaseModel):
    """Structured warning, fallback disclosure, or accounting check entry."""

    severity: Severity
    category: str
    line_item: str | None = None
    period: str | None = None
    message: str
    policy_applied: str | None = None

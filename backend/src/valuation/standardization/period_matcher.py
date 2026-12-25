"""XBRL fact selection, 52/53-week annual matching, restatement dedup, and LTM YTD stitching."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from valuation.domain.provenance import FilingRef
from valuation.ingestion.sec_client import SECClient

ANNUAL_FORMS = {"10-K", "10-K/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A"}
INSTANT_FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}

ANNUAL_MIN_DAYS = 330
ANNUAL_MAX_DAYS = 385


@dataclass(frozen=True)
class RawFact:
    tag: str
    taxonomy: str
    form: str
    filed: date
    accn: str
    start: date | None
    end: date
    val: float
    unit: str

    @property
    def duration_days(self) -> int | None:
        if self.start is None:
            return None
        return (self.end - self.start).days

    @property
    def is_amendment(self) -> bool:
        return self.form.endswith("/A")

    def to_filing_ref(self, cik: str, url_index: dict[str, str]) -> FilingRef:
        sec_url = url_index.get(self.accn) or SECClient.default_filing_url(cik, self.accn)
        return FilingRef(
            tag=self.tag,
            taxonomy=self.taxonomy,
            form=self.form,
            filed=self.filed,
            accn=self.accn,
            start=self.start,
            end=self.end,
            raw_value=self.val,
            unit=self.unit,
            sec_url=sec_url,
        )


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def extract_tag_facts(
    company_facts: dict[str, Any],
    tag: str,
    taxonomy: str = "us-gaap",
    unit: str = "USD",
) -> list[RawFact]:
    """Extract normalized RawFact entries for a single (taxonomy, tag, unit) tuple."""
    tax_node = company_facts.get("facts", {}).get(taxonomy, {})
    tag_node = tax_node.get(tag)
    if not tag_node:
        return []
    units_node = tag_node.get("units", {})
    entries = units_node.get(unit)
    if not entries:
        return []

    out: list[RawFact] = []
    for item in entries:
        form = str(item.get("form", "")).strip().upper()
        if form not in INSTANT_FORMS:
            continue
        end_dt = _parse_date(item.get("end"))
        filed_dt = _parse_date(item.get("filed"))
        if end_dt is None or filed_dt is None:
            continue
        start_dt = _parse_date(item.get("start"))
        accn = str(item.get("accn", "")).strip()
        try:
            val = float(item["val"])
        except (KeyError, TypeError, ValueError):
            continue
        out.append(
            RawFact(
                tag=tag,
                taxonomy=taxonomy,
                form=form,
                filed=filed_dt,
                accn=accn,
                start=start_dt,
                end=end_dt,
                val=val,
                unit=unit,
            )
        )
    return out


def infer_fiscal_year(period_end: date) -> int:
    """Assign clean fiscal year label (e.g., Jan 31 2025 -> FY2024; Sep 27 2025 -> FY2025)."""
    return period_end.year if period_end.month >= 2 else period_end.year - 1


def discover_fiscal_years(
    company_facts: dict[str, Any],
    anchor_tags: tuple[str, ...],
    max_years: int = 5,
) -> list[tuple[str, date, date | None, int | None]]:
    """Discover canonical annual period ends handling 52/53-week calendars (330-385 days).

    Returns chronological list of (label, period_end, period_start, duration_days).
    """
    candidates: list[RawFact] = []
    for tag in anchor_tags:
        facts = [
            f
            for f in extract_tag_facts(company_facts, tag)
            if f.form in ANNUAL_FORMS
            and f.start is not None
            and f.duration_days is not None
            and ANNUAL_MIN_DAYS <= f.duration_days <= ANNUAL_MAX_DAYS
        ]
        if facts:
            candidates.extend(facts)

    if not candidates:
        return []

    # Cluster end dates within ±7 days to collapse minor 52/53-week restatement shifts
    sorted_ends = sorted({f.end for f in candidates})
    clusters: list[list[date]] = []
    for dt in sorted_ends:
        if clusters and (dt - clusters[-1][-1]).days <= 7:
            clusters[-1].append(dt)
        else:
            clusters.append([dt])

    # For each cluster pick the latest filed matching fact's (end, start, duration)
    canonical: list[tuple[str, date, date | None, int | None]] = []
    for cluster in clusters:
        cluster_set = set(cluster)
        matching = [f for f in candidates if f.end in cluster_set]
        matching.sort(key=lambda f: (f.filed, f.is_amendment, f.end), reverse=True)
        best = matching[0]
        fy_num = infer_fiscal_year(best.end)
        canonical.append((f"FY{fy_num}", best.end, best.start, best.duration_days))

    # Deduplicate any duplicate FY label keeping the latest period_end
    by_label: dict[str, tuple[str, date, date | None, int | None]] = {}
    for entry in canonical:
        label = entry[0]
        if label not in by_label or entry[1] > by_label[label][1]:
            by_label[label] = entry

    result = sorted(by_label.values(), key=lambda x: x[1])
    return result[-max_years:]


def pick_annual_flow_fact(
    facts: list[RawFact],
    canonical_end: date,
    tolerance_days: int = 7,
) -> RawFact | None:
    """Pick the most recently filed annual 10-K/10-K/A fact matching canonical_end."""
    matches = [
        f
        for f in facts
        if f.form in ANNUAL_FORMS
        and f.start is not None
        and f.duration_days is not None
        and ANNUAL_MIN_DAYS <= f.duration_days <= ANNUAL_MAX_DAYS
        and abs((f.end - canonical_end).days) <= tolerance_days
    ]
    if not matches:
        return None
    matches.sort(key=lambda f: (f.filed, f.is_amendment, f.end), reverse=True)
    return matches[0]


def pick_instant_fact(
    facts: list[RawFact],
    target_end: date,
    tolerance_days: int = 7,
    prefer_10k: bool = False,
) -> RawFact | None:
    """Pick the most recently filed balance-sheet instant fact matching target_end."""
    matches = [
        f
        for f in facts
        if f.start is None
        and f.form in INSTANT_FORMS
        and abs((f.end - target_end).days) <= tolerance_days
    ]
    if not matches:
        return None
    matches.sort(
        key=lambda f: (
            f.filed,
            f.is_amendment,
            1 if (prefer_10k and f.form in ANNUAL_FORMS) else 0,
            -abs((f.end - target_end).days),
        ),
        reverse=True,
    )
    return matches[0]


def discover_latest_ltm_end(
    company_facts: dict[str, Any],
    latest_fy_end: date,
    anchor_tags: tuple[str, ...],
) -> date | None:
    """Find latest 10-Q/10-Q/A period_end strictly after latest_fy_end + 45 days."""
    min_end = latest_fy_end + timedelta(days=45)
    found_ends: list[date] = []
    for tag in anchor_tags:
        for f in extract_tag_facts(company_facts, tag):
            if f.form in QUARTERLY_FORMS and f.end > min_end:
                found_ends.append(f.end)
    if not found_ends:
        return None
    return max(found_ends)


def pick_ytd_pair_for_ltm(
    facts: list[RawFact],
    latest_fy_end: date,
    ltm_end: date,
) -> tuple[RawFact, RawFact] | None:
    """Select (current_ytd, prior_comparable_ytd) cumulative 10-Q facts for LTM stitching.

    Formula: LTM = Latest 10-K + Current Cumulative YTD (10-Q) - Prior Cumulative YTD (10-Q).
    Strictly matches cumulative YTD starting right after latest_fy_end (never a standalone 3M
    quarter for Q2/Q3!).
    """
    expected_start = latest_fy_end + timedelta(days=1)
    curr_candidates = [
        f
        for f in facts
        if f.form in QUARTERLY_FORMS
        and f.start is not None
        and abs((f.end - ltm_end).days) <= 7
        and abs((f.start - expected_start).days) <= 12
        and (f.duration_days or 0) >= 60
        and (f.duration_days or 0) <= 320
    ]
    if not curr_candidates:
        return None
    curr_candidates.sort(key=lambda f: (f.filed, f.is_amendment, f.end), reverse=True)
    curr = curr_candidates[0]
    curr_dur = curr.duration_days or 0

    target_prior_end = curr.end - timedelta(days=365)
    prior_candidates = [
        f
        for f in facts
        if f.form in QUARTERLY_FORMS
        and f.start is not None
        and abs((f.end - target_prior_end).days) <= 16
        and f.duration_days is not None
        and abs(f.duration_days - curr_dur) <= 14
    ]
    if not prior_candidates:
        return None
    prior_candidates.sort(key=lambda f: (f.filed, f.is_amendment, f.end), reverse=True)
    prior = prior_candidates[0]
    return curr, prior


def pick_latest_standalone_quarter_shares(
    facts: list[RawFact],
    ltm_end: date,
) -> RawFact | None:
    """Pick the most recent standalone quarter (~75-105d) diluted WASO ending near ltm_end."""
    matches = [
        f
        for f in facts
        if f.form in QUARTERLY_FORMS
        and f.start is not None
        and abs((f.end - ltm_end).days) <= 7
        and f.duration_days is not None
        and 70 <= f.duration_days <= 115
    ]
    if not matches:
        return None
    matches.sort(key=lambda f: (f.filed, f.is_amendment, f.end), reverse=True)
    return matches[0]

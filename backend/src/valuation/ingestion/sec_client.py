"""SEC EDGAR API client with User-Agent compliance, rate limiting, retries, and SQLite caching."""

from __future__ import annotations

import time
from typing import Any

import httpx

from valuation.config import Settings
from valuation.ingestion.cache import SQLiteCache
from valuation.ingestion.rate_limiter import RateLimiter

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"


class SECClientError(RuntimeError):
    """Raised when SEC EDGAR lookup or retrieval fails."""


class SECClient:
    """Client for free SEC EDGAR endpoints with fair-access rate limiting."""

    def __init__(self, settings: Settings, cache: SQLiteCache) -> None:
        self.settings = settings
        self.cache = cache
        self.rate_limiter = RateLimiter(settings.sec_max_rps)
        self.ttl_seconds = settings.sec_ttl_hours * 3600
        self._headers = {
            "User-Agent": settings.sec_user_agent,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "application/json",
        }
        self._ticker_map_mem: dict[str, dict[str, str]] | None = None
        self._http = httpx.Client(headers=self._headers, timeout=30.0, follow_redirects=True)

    def close(self) -> None:
        self._http.close()

    def _get_json(self, url: str, max_retries: int = 4) -> dict[str, Any]:
        if self.settings.is_placeholder_user_agent:
            raise SECClientError(
                "SEC_USER_AGENT is not configured. Set SEC_USER_AGENT='Your Name your.email@domain.com' "
                "in .env (local) or Vercel Environment Variables (production) before calling SEC EDGAR."
            )
        last_exc: Exception | None = None
        for attempt in range(max_retries):
            self.rate_limiter.acquire()
            try:
                response = self._http.get(url)
                if response.status_code in (429, 502, 503, 504):
                    backoff = 1.5 * (2**attempt)
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            backoff = max(backoff, float(retry_after))
                        except ValueError:
                            pass
                    time.sleep(min(backoff, 15.0))
                    continue
                if response.status_code == 403:
                    raise SECClientError(
                        f"SEC EDGAR returned HTTP 403 Forbidden for {url}. "
                        "Verify SEC_USER_AGENT in .env is a valid 'Name email@domain.com'."
                    )
                if response.status_code == 404:
                    raise SECClientError(f"SEC EDGAR resource not found (404): {url}")
                response.raise_for_status()
                return response.json()
            except SECClientError:
                raise
            except (httpx.HTTPError, ValueError) as exc:
                last_exc = exc
                time.sleep(1.0 * (2**attempt))
        raise SECClientError(f"Failed to fetch {url} after {max_retries} attempts: {last_exc}")

    @staticmethod
    def normalize_ticker(ticker: str) -> str:
        return ticker.strip().upper().replace(".", "-")

    def get_ticker_map(self, force_refresh: bool = False) -> dict[str, dict[str, str]]:
        """Returns mapping of normalized ticker -> {'cik_str': '0000320193', 'title': 'Apple Inc.'}."""
        if self._ticker_map_mem is not None and not force_refresh:
            return self._ticker_map_mem

        cache_key = "sec:company_tickers"
        if not force_refresh:
            cached = self.cache.get(cache_key, self.ttl_seconds)
            if cached is not None:
                self._ticker_map_mem = cached
                return cached

        raw = self._get_json(SEC_TICKERS_URL)
        mapping: dict[str, dict[str, str]] = {}
        for entry in raw.values():
            raw_ticker = str(entry.get("ticker", "")).strip().upper()
            if not raw_ticker:
                continue
            cik10 = str(entry["cik_str"]).zfill(10)
            info = {"cik_str": cik10, "title": str(entry.get("title", "")).strip(), "ticker": raw_ticker}
            mapping[raw_ticker] = info
            mapping[self.normalize_ticker(raw_ticker)] = info

        self.cache.set(cache_key, mapping)
        self._ticker_map_mem = mapping
        return mapping

    def lookup_cik(self, ticker: str) -> tuple[str, str]:
        """Return (cik10, company_title) for a US public ticker."""
        norm = self.normalize_ticker(ticker)
        tmap = self.get_ticker_map()
        if norm in tmap:
            return tmap[norm]["cik_str"], tmap[norm]["title"]
        raw_upper = ticker.strip().upper()
        if raw_upper in tmap:
            return tmap[raw_upper]["cik_str"], tmap[raw_upper]["title"]
        raise SECClientError(f"Ticker '{ticker}' was not found in SEC EDGAR company_tickers.json.")

    def get_submissions(self, cik_str: str, force_refresh: bool = False) -> dict[str, Any]:
        cik10 = str(cik_str).zfill(10)
        cache_key = f"sec:submissions:{cik10}"
        if not force_refresh:
            cached = self.cache.get(cache_key, self.ttl_seconds)
            if cached is not None:
                return cached
        data = self._get_json(SEC_SUBMISSIONS_URL.format(cik10=cik10))
        self.cache.set(cache_key, data)
        return data

    def get_company_facts(self, cik_str: str, force_refresh: bool = False) -> dict[str, Any]:
        cik10 = str(cik_str).zfill(10)
        cache_key = f"sec:companyfacts:{cik10}"
        if not force_refresh:
            cached = self.cache.get(cache_key, self.ttl_seconds)
            if cached is not None:
                return cached
        data = self._get_json(SEC_COMPANYFACTS_URL.format(cik10=cik10))
        self.cache.set(cache_key, data)
        return data

    @staticmethod
    def build_filing_url_index(cik_str: str, submissions: dict[str, Any]) -> dict[str, str]:
        """Map accessionNumber -> direct SEC.gov filing document URL."""
        cik_int = int(str(cik_str))
        recent = submissions.get("filings", {}).get("recent", {})
        accns = recent.get("accessionNumber", [])
        docs = recent.get("primaryDocument", [])
        urls: dict[str, str] = {}
        for idx, accn in enumerate(accns):
            accn_clean = str(accn).strip()
            accn_nodash = accn_clean.replace("-", "")
            doc = str(docs[idx]).strip() if idx < len(docs) and docs[idx] else ""
            if doc:
                urls[accn_clean] = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{doc}"
            else:
                urls[accn_clean] = (
                    f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{accn_clean}-index.htm"
                )
        return urls

    @staticmethod
    def default_filing_url(cik_str: str, accn: str) -> str:
        cik_int = int(str(cik_str))
        accn_nodash = accn.replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{accn}-index.htm"

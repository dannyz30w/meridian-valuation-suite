"""Market data ingestion: US 10Y Treasury risk-free rate, live price, beta, and OLS SPY beta check."""

from __future__ import annotations

import math
import os
from datetime import datetime, timezone
from typing import Any

import httpx
import yfinance as yf

if os.getenv("VERCEL") == "1" or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
    os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
    try:
        yf.set_tz_cache_location("/tmp/yfinance_cache")
    except Exception:
        pass

from valuation.config import Settings
from valuation.domain.market import MarketSnapshot
from valuation.ingestion.cache import SQLiteCache

FRED_DGS10_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"


class MarketDataError(RuntimeError):
    """Raised when required live market data cannot be obtained."""


def _compute_ols_beta(stock_closes: list[float], spy_closes: list[float]) -> tuple[float, float, int] | None:
    """Compute beta, R^2, and sample size via simple OLS on periodic log/pct returns."""
    if len(stock_closes) != len(spy_closes) or len(stock_closes) < 25:
        return None
    rs: list[float] = []
    rm: list[float] = []
    for i in range(1, len(stock_closes)):
        p0, p1 = stock_closes[i - 1], stock_closes[i]
        m0, m1 = spy_closes[i - 1], spy_closes[i]
        if p0 > 0 and p1 > 0 and m0 > 0 and m1 > 0:
            rs.append((p1 - p0) / p0)
            rm.append((m1 - m0) / m0)
    n = len(rs)
    if n < 24:
        return None
    mean_s = sum(rs) / n
    mean_m = sum(rm) / n
    cov = sum((rs[i] - mean_s) * (rm[i] - mean_m) for i in range(n))
    var_m = sum((rm[i] - mean_m) ** 2 for i in range(n))
    var_s = sum((rs[i] - mean_s) ** 2 for i in range(n))
    if var_m <= 1e-12:
        return None
    beta = cov / var_m
    r_sq = (cov * cov) / (var_m * var_s) if var_s > 1e-12 else 0.0
    if not math.isfinite(beta) or not math.isfinite(r_sq):
        return None
    return round(beta, 4), round(r_sq, 4), n


class MarketClient:
    """Fetches risk-free rate (10Y Treasury) and live equity quotes with 15-min caching."""

    def __init__(self, settings: Settings, cache: SQLiteCache) -> None:
        self.settings = settings
        self.cache = cache
        self.ttl_seconds = settings.market_ttl_minutes * 60
        self._spy_weekly_mem: dict[str, float] | None = None

    def get_risk_free_rate(self, force_refresh: bool = False) -> tuple[float, str, str | None]:
        """Return (rate_decimal, source_label, observation_date)."""
        cache_key = "market:rf_10y"
        if not force_refresh:
            cached = self.cache.get(cache_key, self.ttl_seconds)
            if cached is not None:
                return float(cached["rate"]), str(cached["source"]), cached.get("date")

        # Primary: FRED H.15 10-Year Treasury Constant Maturity (DGS10)
        try:
            with httpx.Client(timeout=15.0, follow_redirects=True) as client:
                resp = client.get(FRED_DGS10_CSV)
                resp.raise_for_status()
                lines = [ln.strip() for ln in resp.text.splitlines() if ln.strip()]
            for line in reversed(lines[1:]):
                parts = line.split(",")
                if len(parts) >= 2 and parts[1] not in ("", "."):
                    rate_pct = float(parts[1])
                    if 0.0 < rate_pct < 20.0:
                        payload = {
                            "rate": round(rate_pct / 100.0, 5),
                            "source": "US Treasury 10Y CMT (FRED: DGS10)",
                            "date": parts[0],
                        }
                        self.cache.set(cache_key, payload)
                        return payload["rate"], payload["source"], payload["date"]
        except Exception:
            pass

        # Fallback: Yahoo Finance ^TNX (quoted in percent, e.g. 4.25 -> 0.0425)
        try:
            tnx = yf.Ticker("^TNX")
            hist = tnx.history(period="1mo")
            if not hist.empty:
                last_val = float(hist["Close"].dropna().iloc[-1])
                last_dt = str(hist.index[-1].date())
                if 0.0 < last_val < 20.0:
                    payload = {
                        "rate": round(last_val / 100.0, 5),
                        "source": "10Y Treasury Yield (Yahoo Finance: ^TNX)",
                        "date": last_dt,
                    }
                    self.cache.set(cache_key, payload)
                    return payload["rate"], payload["source"], payload["date"]
        except Exception:
            pass

        # Offline stale fallback
        stale = self.cache.get_stale(cache_key)
        if stale is not None:
            return float(stale["rate"]), f"{stale['source']} (stale cache)", stale.get("date")

        raise MarketDataError("Unable to retrieve 10-Year US Treasury risk-free rate from FRED or ^TNX.")

    def _get_spy_weekly_closes(self, force_refresh: bool = False) -> dict[str, float]:
        if self._spy_weekly_mem is not None and not force_refresh:
            return self._spy_weekly_mem
        cache_key = "market:spy_2y_weekly"
        if not force_refresh:
            cached = self.cache.get(cache_key, 3600 * 6)
            if cached is not None:
                self._spy_weekly_mem = cached
                return cached
        try:
            hist = yf.Ticker("SPY").history(period="2y", interval="1wk", auto_adjust=True)
            closes = {
                str(idx.date()): float(val)
                for idx, val in hist["Close"].dropna().items()
                if math.isfinite(float(val))
            }
            if closes:
                self.cache.set(cache_key, closes)
                self._spy_weekly_mem = closes
                return closes
        except Exception:
            pass
        stale = self.cache.get_stale(cache_key)
        return stale or {}

    def get_market_snapshot(
        self,
        ticker: str,
        force_refresh: bool = False,
        include_beta_regression: bool = True,
    ) -> MarketSnapshot:
        norm = ticker.strip().upper().replace(".", "-")
        cache_key = f"market:snapshot:v2:{norm}"
        if not force_refresh:
            cached = self.cache.get(cache_key, self.ttl_seconds)
            if cached is not None:
                snap = MarketSnapshot.model_validate(cached)
                if not include_beta_regression or snap.ols_beta is not None:
                    return snap

        rf_rate, rf_source, rf_date = self.get_risk_free_rate(force_refresh=force_refresh)

        try:
            t = yf.Ticker(norm)
            info: dict[str, Any] = {}
            try:
                info = t.info or {}
            except Exception:
                info = {}

            price: float | None = None
            for candidate in (
                info.get("currentPrice"),
                info.get("regularMarketPrice"),
                info.get("previousClose"),
            ):
                if candidate is not None and float(candidate) > 0:
                    price = float(candidate)
                    break

            if price is None:
                try:
                    fi = t.fast_info
                    last_p = fi.get("lastPrice") or fi.get("last_price")
                    if last_p is not None and float(last_p) > 0:
                        price = float(last_p)
                except Exception:
                    pass

            if price is None:
                hist_5d = t.history(period="5d")
                if not hist_5d.empty:
                    price = float(hist_5d["Close"].dropna().iloc[-1])

            if price is None or not math.isfinite(price) or price <= 0:
                raise MarketDataError(f"Could not obtain a valid share price for {norm}.")

            raw_shares = info.get("sharesOutstanding") or info.get("impliedSharesOutstanding")
            market_shares_m = float(raw_shares) / 1e6 if raw_shares and float(raw_shares) > 0 else None

            raw_beta = info.get("beta")
            yahoo_beta: float | None = None
            if raw_beta is not None:
                try:
                    b = float(raw_beta)
                    if math.isfinite(b) and -0.5 < b < 5.0:
                        yahoo_beta = round(b, 4)
                except (TypeError, ValueError):
                    yahoo_beta = None

            # Compute auditable 2Y weekly OLS regression beta against SPY (skip for comps peers to save latency)
            ols_beta: float | None = None
            ols_r2: float | None = None
            ols_n: int | None = None
            if include_beta_regression:
                try:
                    spy_map = self._get_spy_weekly_closes(force_refresh=force_refresh)
                    if spy_map:
                        shist = t.history(period="2y", interval="1wk", auto_adjust=True)
                        aligned_s: list[float] = []
                        aligned_m: list[float] = []
                        for idx, val in shist["Close"].dropna().items():
                            dt = str(idx.date())
                            if dt in spy_map and math.isfinite(float(val)):
                                aligned_s.append(float(val))
                                aligned_m.append(float(spy_map[dt]))
                        res = _compute_ols_beta(aligned_s, aligned_m)
                        if res is not None:
                            ols_beta, ols_r2, ols_n = res
                except Exception:
                    pass

            if yahoo_beta is not None and yahoo_beta > 0.1:
                beta_used = yahoo_beta
                beta_source = "Yahoo Finance (5Y Monthly Reported Beta)"
            elif ols_beta is not None and ols_beta > 0.1:
                beta_used = ols_beta
                beta_source = f"Computed OLS Regression vs SPY (2Y Weekly, n={ols_n}, R²={ols_r2})"
            else:
                beta_used = 1.0
                beta_source = "Fallback Market Beta (1.00 — reported/OLS beta unavailable)"

            # Optional Forward (NTM) analyst consensus estimates (Yahoo Finance — NOT SEC-audited GAAP)
            forward_eps: float | None = None
            raw_feps = info.get("forwardEps")
            if raw_feps is not None:
                try:
                    fe = float(raw_feps)
                    if math.isfinite(fe) and fe > 0:
                        forward_eps = round(fe, 4)
                except (TypeError, ValueError):
                    forward_eps = None

            forward_pe: float | None = None
            raw_fpe = info.get("forwardPE")
            if raw_fpe is not None:
                try:
                    fp = float(raw_fpe)
                    if math.isfinite(fp) and fp > 0:
                        forward_pe = round(fp, 4)
                except (TypeError, ValueError):
                    forward_pe = None
            if forward_pe is None and forward_eps is not None and forward_eps > 0:
                forward_pe = round(price / forward_eps, 4)

            ntm_revenue_m: float | None = None
            try:
                rev_est = t.revenue_estimate
                if rev_est is not None and not rev_est.empty and "avg" in rev_est.columns:
                    r0_val = rev_est.loc["0y", "avg"] if "0y" in rev_est.index else None
                    r1_val = rev_est.loc["+1y", "avg"] if "+1y" in rev_est.index else None
                    vals_m: list[float] = []
                    for rv in (r0_val, r1_val):
                        if rv is not None:
                            f_rv = float(rv)
                            if math.isfinite(f_rv) and f_rv > 0:
                                vals_m.append(f_rv / 1e6)
                    if len(vals_m) == 2:
                        ntm_revenue_m = round(0.5 * (vals_m[0] + vals_m[1]), 2)
                    elif len(vals_m) == 1:
                        ntm_revenue_m = round(vals_m[0], 2)
            except Exception:
                ntm_revenue_m = None

            consensus_source = (
                "Yahoo Finance Consensus Estimates (Not SEC-Audited GAAP)"
                if any(x is not None for x in (ntm_revenue_m, forward_eps, forward_pe))
                else None
            )

            snapshot = MarketSnapshot(
                ticker=norm,
                price=round(price, 4),
                price_timestamp=datetime.now(timezone.utc),
                price_source="Yahoo Finance (yfinance)",
                market_shares_m=round(market_shares_m, 4) if market_shares_m is not None else None,
                yahoo_beta=yahoo_beta,
                ols_beta=ols_beta,
                ols_r_squared=ols_r2,
                ols_observations=ols_n,
                beta_used=beta_used,
                beta_source=beta_source,
                risk_free_rate=rf_rate,
                risk_free_source=rf_source,
                risk_free_date=rf_date,
                sector=info.get("sector"),
                industry=info.get("industry"),
                currency=str(info.get("currency", "USD")),
                ntm_revenue_m=ntm_revenue_m,
                forward_eps=forward_eps,
                forward_pe=forward_pe,
                consensus_source=consensus_source,
            )
            self.cache.set(cache_key, snapshot.model_dump(mode="json"))
            return snapshot
        except MarketDataError:
            stale = self.cache.get_stale(cache_key)
            if stale is not None:
                return MarketSnapshot.model_validate(stale)
            raise
        except Exception as exc:
            stale = self.cache.get_stale(cache_key)
            if stale is not None:
                return MarketSnapshot.model_validate(stale)
            raise MarketDataError(f"Market data lookup failed for {norm}: {exc}") from exc

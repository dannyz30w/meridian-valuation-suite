"""Pure domain models for market data quotes and risk-free rate sourcing."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class MarketSnapshot(BaseModel):
    """Point-in-time market data used in the EV Bridge, WACC, and Comps."""

    ticker: str
    price: float
    price_timestamp: datetime
    price_source: str = "Yahoo Finance (yfinance)"
    market_shares_m: float | None = None
    yahoo_beta: float | None = None
    ols_beta: float | None = None
    ols_r_squared: float | None = None
    ols_observations: int | None = None
    beta_used: float
    beta_source: str
    risk_free_rate: float
    risk_free_source: str
    risk_free_date: str | None = None
    sector: str | None = None
    industry: str | None = None
    currency: str = "USD"
    # Optional Forward (NTM) Consensus Estimates (Yahoo Finance — NOT SEC-audited GAAP)
    ntm_revenue_m: float | None = None
    forward_eps: float | None = None
    forward_pe: float | None = None
    consensus_source: str | None = None

"""Application configuration loaded from environment / .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sec_user_agent: str = "Your Name your.email@example.com"
    sec_max_rps: float = 8.0
    sec_ttl_hours: int = 24
    market_ttl_minutes: int = 15
    cache_db_path: str = "data/valuation_cache.sqlite3"
    outputs_dir: str = "outputs"
    frontend_dist_dir: str = "frontend/dist"

    @field_validator("sec_user_agent")
    @classmethod
    def validate_sec_user_agent(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or "@" not in cleaned or len(cleaned.split()) < 2:
            raise ValueError(
                "SEC_USER_AGENT must contain a descriptive name and email address "
                '(e.g. "Jane Doe jane.doe@example.com").'
            )
        return cleaned

    @field_validator("sec_max_rps")
    @classmethod
    def validate_sec_max_rps(cls, value: float) -> float:
        if value <= 0 or value >= 10:
            raise ValueError("SEC_MAX_RPS must be strictly between 0 and 10 per SEC fair-access policy.")
        return value

    @property
    def is_serverless(self) -> bool:
        return os.getenv("VERCEL") == "1" or bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))

    @property
    def resolved_cache_db_path(self) -> Path:
        p = Path(self.cache_db_path)
        if self.is_serverless and not str(p).startswith("/tmp"):
            return Path("/tmp/valuation_cache.sqlite3")
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def resolved_outputs_dir(self) -> Path:
        p = Path(self.outputs_dir)
        if self.is_serverless and not str(p).startswith("/tmp"):
            return Path("/tmp/outputs")
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def resolved_frontend_dist_dir(self) -> Path:
        p = Path(self.frontend_dist_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def is_placeholder_user_agent(self) -> bool:
        return "your.email@example.com" in self.sec_user_agent.lower()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

"""Lightweight SQLite TTL cache for SEC EDGAR payloads and market data."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class SQLiteCache:
    """Thread-safe key/value JSON cache backed by SQLite with TTL expiration."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cache_entries (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, key: str, max_age_seconds: float) -> Any | None:
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, fetched_at FROM cache_entries WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        payload_json, fetched_at = row
        if now - float(fetched_at) > max_age_seconds:
            return None
        return json.loads(payload_json)

    def get_stale(self, key: str) -> Any | None:
        """Return cached value even if expired (used as offline fallback if remote fails)."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM cache_entries WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        return json.loads(row[0])

    def set(self, key: str, payload: Any) -> None:
        now = time.time()
        encoded = json.dumps(payload)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO cache_entries (cache_key, payload_json, fetched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at
                """,
                (key, encoded, now),
            )
            conn.commit()

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM cache_entries WHERE cache_key LIKE ?", (f"{prefix}%",))
            conn.commit()

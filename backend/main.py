"""Vercel FastAPI ASGI entrypoint."""

from __future__ import annotations

import os
import sys
from pathlib import Path

if os.getenv("VERCEL") == "1":
    os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")

_src = Path(__file__).resolve().parent / "src"
if _src.exists() and str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from valuation.api.app import app  # noqa: E402, F401

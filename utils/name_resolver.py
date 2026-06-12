"""
Stock Name Resolver
===================
Multi-source stock name resolution with persistent caching.

Resolution priority:
  1. Local API (http://localhost:8005/api/stock/realtime)
  2. akshare (ak.stock_individual_info_em)
  3. Disk cache (data/cache/stock_names.json)
  4. Return raw code as last resort

Every successfully resolved name is saved to the cache file so future
lookups of the same code are instant — even without network access.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Dict, Iterable

import requests
import urllib.request

# ── Paths ──────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "stock_names.json"
API_URL = "http://localhost:8005/api/stock/realtime"

# ── Module-level cache ────────────────────────────────────────────────────
_cache: Dict[str, str] = {}
_cache_lock = threading.Lock()


def _load_cache() -> None:
    """Load the JSON cache file into the module-level ``_cache`` dict."""
    global _cache
    if not CACHE_FILE.exists():
        return
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            data: Dict[str, str] = json.load(f)
        _cache.update(data)
    except (json.JSONDecodeError, OSError):
        _cache.clear()


def _save_cache() -> None:
    """Persist the module-level cache to disk (best-effort)."""
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_cache, f, ensure_ascii=False, indent=2)
    except OSError:
        pass  # Cache writes are best-effort


def _normalize_code(code: str) -> str:
    """Return a clean 6-digit stock code from various input formats.

    Handles: ``300663``, ``300663.SZ``, ``300663.sz``, ``600000.SH``.
    """
    cleaned = code.upper().replace(".SZ", "").replace(".SH", "").strip()
    digits = re.sub(r"[^\d]", "", cleaned)
    # Take first 6 digits if longer (belt-and-suspenders)
    return digits[:6]



def _fetch_tencent(code: str):
    """Fetch name from Tencent Finance API (most reliable for A-shares)."""
    prefix = "sz" if code.startswith(("0", "3")) else "sh"
    url = "http://qt.gtimg.cn/q=" + prefix + code
    try:
        req = urllib.request.Request(url)
        resp = urllib.request.urlopen(req, timeout=5)
        data = resp.read().decode("gbk")
        parts = data.split("~")
        if len(parts) > 2 and parts[1].strip():
            return parts[1].strip()
    except Exception:
        pass
    return None


def get_stock_name(code: str) -> str:
    """Resolve a stock name for the given *code*.

    Resolution order:
    1. **In-memory cache** (loaded from disk at import time).
    2. **Local API** — POST ``{"symbol": "<code>"}`` to ``API_URL``.
    3. **akshare** — ``ak.stock_individual_info_em(symbol=code)``.
    4. **Fallback** — returns the raw *code* string.

    Every successfully resolved name is saved to the in-memory cache and
    persisted to disk so future lookups are instant.
    """
    normalized = _normalize_code(code)

    # 1 — In-memory cache (instant, no I/O)  ───────────────────────────
    cached = _cache.get(normalized)
    if cached:
        return cached

    # 2 — Local API  ────────────────────────────────────────────────────
    try:
        resp = requests.post(API_URL, json={"symbol": normalized}, timeout=5)
        if resp.ok:
            data = resp.json()
            name: str | None = data.get("名称") or data.get("name")
            if name and name.strip():
                name = name.strip()
                _cache[normalized] = name
                _save_cache()
                return name
    except (requests.RequestException, json.JSONDecodeError, LookupError):
        pass

    # 3 — akshare  ──────────────────────────────────────────────────────
    try:
        import akshare as ak

        df = ak.stock_individual_info_em(symbol=normalized, timeout=10)
        matches = df[df["item"].str.contains("名称", na=False)]
        if not matches.empty:
            name = str(matches.iloc[0]["value"]).strip()
            if name:
                _cache[normalized] = name
                _save_cache()
                return name
    except (ImportError, Exception):
        pass

    # 4 — Total fallback  ───────────────────────────────────────────────
    return code


def resolve_names(codes: Iterable[str]) -> Dict[str, str]:
    """Resolve names for a batch of stock codes.

    Args:
        codes: An iterable of stock code strings.

    Returns:
        A dict mapping each input code to its resolved name (or the raw
        code itself when resolution fails).
    """
    return {c: get_stock_name(c) for c in codes}


# ── Eager load at import time ─────────────────────────────────────────────
_load_cache()

# Public API
__all__ = ["get_stock_name", "resolve_names"]

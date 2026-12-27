"""Central Multi-Owner configuration for ELISHA BOT.

Supports comma-separated OWNER_IDS in .env (e.g. OWNER_IDS=8949872235,8735384132)
while keeping OWNER_ID as a single primary int so existing Telegram API calls
(chat_id=OWNER_ID) and supervisor alerts stay 100% compatible.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

DEFAULT_PRIMARY_OWNER_ID: int = 8949872235
DEFAULT_OWNER_IDS: tuple[int, ...] = (8949872235, 8735384132)

_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
_CACHE_KEY: tuple[float, str, str, str, str] | None = None
_CACHED_IDS: frozenset[int] = frozenset(DEFAULT_OWNER_IDS)
_CACHED_PRIMARY: int = DEFAULT_PRIMARY_OWNER_ID


def _parse_id_list(raw: Any) -> list[int]:
    out: list[int] = []
    if raw is None:
        return out
    if isinstance(raw, (list, tuple, set, frozenset)):
        for item in raw:
            out.extend(_parse_id_list(item))
        return out
    text = str(raw).replace(";", ",").replace(" ", ",")
    for part in text.split(","):
        part = part.strip()
        if part.isdigit():
            val = int(part)
            if val not in out:
                out.append(val)
    return out


def _refresh_cache() -> None:
    global _CACHE_KEY, _CACHED_IDS, _CACHED_PRIMARY

    mtime = 0.0
    try:
        if _ENV_PATH.exists():
            mtime = _ENV_PATH.stat().st_mtime
    except Exception:
        mtime = 0.0

    env_owner_ids = os.getenv("OWNER_IDS", "")
    env_elisha_ids = os.getenv("ELISHA_OWNER_IDS", "")
    env_owner_id = os.getenv("OWNER_ID", "")
    env_elisha_id = os.getenv("ELISHA_OWNER_ID", "")
    key = (mtime, env_owner_ids, env_elisha_ids, env_owner_id, env_elisha_id)
    if _CACHE_KEY == key:
        return

    file_vals: dict[str, str] = {}
    if _ENV_PATH.exists():
        try:
            for line in _ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                if k in ("OWNER_IDS", "ELISHA_OWNER_IDS", "OWNER_ID", "ELISHA_OWNER_ID"):
                    file_vals[k] = v.strip().strip('"').strip("'")
        except Exception:
            pass

    # Prefer live .env file values if present so editing .env works immediately;
    # also merge os.environ values.
    ordered: list[int] = []
    for raw in (
        file_vals.get("OWNER_ID", ""),
        env_owner_id,
        file_vals.get("ELISHA_OWNER_ID", ""),
        env_elisha_id,
        file_vals.get("OWNER_IDS", ""),
        env_owner_ids,
        file_vals.get("ELISHA_OWNER_IDS", ""),
        env_elisha_ids,
    ):
        for uid in _parse_id_list(raw):
            if uid not in ordered:
                ordered.append(uid)

    if not ordered:
        ordered = list(DEFAULT_OWNER_IDS)

    _CACHED_PRIMARY = ordered[0]
    _CACHED_IDS = frozenset(ordered)
    _CACHE_KEY = key


def get_owner_ids() -> set[int]:
    _refresh_cache()
    return set(_CACHED_IDS)


def get_primary_owner_id() -> int:
    _refresh_cache()
    return _CACHED_PRIMARY


def is_owner_user(user_id: Any) -> bool:
    if user_id is None or isinstance(user_id, bool):
        return False
    try:
        return int(user_id) in get_owner_ids()
    except Exception:
        return False


def is_same_or_owner(val: Any, target: Any) -> bool:
    """True if val == target OR both val and target are configured bot owners."""
    if val == target:
        return True
    if val is None or target is None or isinstance(val, bool) or isinstance(target, bool):
        return False
    try:
        iv = int(val)
        it = int(target)
        if iv == it:
            return True
        owners = get_owner_ids()
        return (it in owners) and (iv in owners)
    except Exception:
        return False


PRIMARY_OWNER_ID: int = get_primary_owner_id()
OWNER_ID: int = PRIMARY_OWNER_ID
OWNER_IDS: set[int] = get_owner_ids()

# Backward-compatible alias used by ai_question_controls & aiquestions_v37_bot
is_owner = is_owner_user

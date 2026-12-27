"""Unified Gemini key accessor for Rebrand/PDF + Gemini AI (reads api_keys.json + rebrand DB + .env)."""
import os
from app.rebrand import db
from app.rebrand.handlers.key_rotation import RotationState  # re-exported

__all__ = ["get_combined_keys", "key_source_counts", "RotationState"]


def get_combined_keys() -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def _add(k: str) -> None:
        s = str(k or "").strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)

    try:
        from app.services.api_key_manager import get_api_keys
        for _, k in get_api_keys("gemini"):
            _add(k)
    except Exception:
        pass

    try:
        for row in (db.get_gemini_keys() or []):
            k = row.get("api_key") if isinstance(row, dict) else row["api_key"]
            _add(k)
    except Exception:
        pass

    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        _add(os.getenv(env_name, ""))
    multi = os.getenv("GEMINI_API_KEYS", "").strip()
    if multi:
        for part in multi.split(","):
            _add(part)

    return out


def key_source_counts() -> tuple[int, int]:
    env_cnt = 1 if (os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()) else 0
    total = len(get_combined_keys())
    return env_cnt, max(0, total - env_cnt)

"""
handlers/groq_keys.py — the single source of truth for "which Groq API
keys does this bot have available right now," for rebrand.py's AI
caption generation.

Two layers, always combined, .env keys always first:
  1. config.GROQ_API_KEYS  — loaded once at process startup from .env.
  2. db.get_groq_keys()    — added live via DM (/addgroqkey, see
     handlers/groqkeys.py), take effect immediately with no restart.

RotationState lives in handlers/key_rotation.py (see that module's
docstring for the cooldown behavior on top of plain round-robin).
Re-exported here so `groq_keys.RotationState()` matches Annie's
original import shape.
"""

from app.rebrand import config
from app.rebrand import db
from app.rebrand.handlers.key_rotation import RotationState  # re-exported

__all__ = ["get_combined_keys", "key_source_counts", "RotationState"]


def get_combined_keys() -> list[str]:
    """.env keys first (original .env order), then DB-added keys
    oldest-first, de-duplicated (a key present in both layers keeps
    only its .env position)."""
    env_keys = list(config.GROQ_API_KEYS)
    seen = set(env_keys)
    db_keys = [row["api_key"] for row in db.get_groq_keys() if row["api_key"] not in seen]
    return env_keys + db_keys


def key_source_counts() -> tuple[int, int]:
    """(env_key_count, db_key_count) — for /groqkeys' display."""
    env_keys = list(config.GROQ_API_KEYS)
    db_rows = db.get_groq_keys()
    return len(env_keys), len(db_rows)

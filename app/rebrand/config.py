"""Isolated Rebrand configuration for the existing ELISHA application."""

import os
from pathlib import Path

from app.config.settings import BOT_TOKEN
from app.handlers.api_keys import OWNER_ID as ELISHA_OWNER_ID

# app/rebrand/config.py -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_DIR = str(Path(__file__).resolve().parent)

# Separate database: never reuse the quiz database.
DB_PATH = str(Path(BASE_DIR) / "data" / "rebrand.sqlite3")

# Always authorize the existing ELISHA owner.
_owner_ids_raw = os.getenv("OWNER_IDS", "")
_owner_ids = {
    int(value.strip())
    for value in _owner_ids_raw.split(",")
    if value.strip().isdigit()
}
_owner_ids.add(int(ELISHA_OWNER_ID))
OWNER_IDS = sorted(_owner_ids)

# Optional MTProto configuration. The Bot API remains the normal path.
_api_id_raw = os.getenv(
    "TELEGRAM_API_ID",
    os.getenv("TG_API_ID", ""),
).strip()

TELEGRAM_API_ID = (
    int(_api_id_raw)
    if _api_id_raw.isdigit()
    else None
)

TELEGRAM_API_HASH = (
    os.getenv("TELEGRAM_API_HASH")
    or os.getenv("TG_API_HASH")
    or ""
).strip() or None

# Rebrand-specific environment keys remain optional.
_groq_keys_raw = (
    os.getenv("GROQ_API_KEYS", "")
    or os.getenv("GROQ_API_KEY", "")
)

GROQ_API_KEYS = [
    key.strip()
    for key in _groq_keys_raw.split(",")
    if key.strip()
]

GROQ_MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-120b",
).strip()

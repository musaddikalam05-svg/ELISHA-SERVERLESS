import json
import os
from pathlib import Path


SETTINGS_FILE = Path("app/data/dm_ai_settings.json")


def _load() -> dict:
    if not SETTINGS_FILE.exists():
        return {}

    try:
        with SETTINGS_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)

    temp_file = SETTINGS_FILE.with_suffix(".tmp")

    with temp_file.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    os.replace(temp_file, SETTINGS_FILE)


def is_dm_ai_enabled() -> bool:
    data = _load()

    # Existing behavior remains ON by default.
    return data.get("enabled", True) is True


def set_dm_ai_enabled(enabled: bool) -> None:
    data = _load()
    data["enabled"] = bool(enabled)
    _save(data)

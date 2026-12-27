import json
import os
from pathlib import Path
from threading import RLock

SETTINGS_FILE = Path("app/data/group_ai_settings.json")
_LOCK = RLock()
MODE_DEFAULTS = {
    "groupchatty": False,
    "roastmode": False,
    "flirtmode": False,
    "ultraflirtmode": False,
    "jumpin": False,
    "jumpinnudge": False,
    "jumpin_nudge": False,
}

def _load() -> dict:
    with _LOCK:
        if not SETTINGS_FILE.exists():
            return {}
        try:
            with SETTINGS_FILE.open("r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

def _save(data: dict) -> None:
    with _LOCK:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp_file = SETTINGS_FILE.with_suffix(".tmp")
        with temp_file.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(temp_file, SETTINGS_FILE)
    try:
        import sync_state as _ss
        _ss.request_instant_sync("group_ai_settings")
    except Exception:
        pass

def get_group_ai_modes(group_id: int) -> dict:
    data = _load().get(str(group_id), {})
    if isinstance(data, bool):
        data = {"text": data}
    if not isinstance(data, dict):
        data = {}
    modes = dict(MODE_DEFAULTS)
    modes["text"] = bool(data.get("text", data.get("enabled", False)))
    for key in MODE_DEFAULTS:
        modes[key] = bool(data.get(key, MODE_DEFAULTS[key]))

    # Legacy files may contain several style flags at once. Resolve them
    # consistently using the established priority and expose only one active style.
    style_priority = ("ultraflirtmode", "flirtmode", "roastmode", "groupchatty")
    active_style = next((key for key in style_priority if modes.get(key)), None)
    for key in style_priority:
        modes[key] = (key == active_style)
    return modes

def set_group_ai_mode(group_id: int, mode: str, enabled: bool) -> dict:
    if mode not in MODE_DEFAULTS and mode != "text":
        raise ValueError(f"Unknown Group AI mode: {mode}")
    data = _load()
    current = data.get(str(group_id), {})
    if isinstance(current, bool):
        current = {"text": current}
    if not isinstance(current, dict):
        current = {}
    # Personality styles are mutually exclusive. Jump-in/Nudge switches remain
    # independent and can be combined with whichever single style is selected.
    style_modes = ("groupchatty", "roastmode", "flirtmode", "ultraflirtmode")
    if mode in style_modes:
        for style_mode in style_modes:
            current[style_mode] = False

    current[mode] = bool(enabled)
    # Enabling any Chatty AI mode must also activate the existing text-AI gate.
    if mode != "text" and enabled:
        current["text"] = True
    data[str(group_id)] = current
    _save(data)
    return get_group_ai_modes(group_id)

def toggle_group_ai_mode(group_id: int, mode: str) -> dict:
    current = get_group_ai_modes(group_id)
    return set_group_ai_mode(group_id, mode, not bool(current.get(mode, False)))

def is_group_ai_enabled(group_id: int) -> bool:
    return bool(get_group_ai_modes(group_id).get("text", False))

def set_group_ai_enabled(group_id: int, enabled: bool) -> None:
    set_group_ai_mode(group_id, "text", enabled)

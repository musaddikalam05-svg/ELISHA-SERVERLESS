import json
import os
import tempfile
from pathlib import Path
from threading import Lock

KEY_FILE = Path("app/data/api_keys.json")
_lock = Lock()

MAX_GROQ_KEYS = 20


def _load_keys() -> dict:
    if not KEY_FILE.exists():
        return {}

    try:
        with KEY_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_keys(data: dict) -> None:
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)

    fd, temp_path = tempfile.mkstemp(
        prefix=".api_keys_",
        suffix=".tmp",
        dir=str(KEY_FILE.parent),
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temp_path, KEY_FILE)

        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass

    finally:
        if os.path.exists(temp_path):
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def _normalise_groq(data: dict) -> dict:
    """
    Supports the old single-key format:
        {"groq": "KEY"}

    and converts it to:
        {"groq": {"1": "KEY", "2": "..."}}
    """
    groq = data.get("groq")

    if isinstance(groq, str):
        data["groq"] = {"1": groq}

    elif not isinstance(groq, dict):
        data["groq"] = {}

    return data


def get_api_key(provider: str, slot: int = 1) -> str | None:
    provider = provider.lower().strip()
    slot = int(slot)

    with _lock:
        data = _normalise_groq(_load_keys())

    provider_data = data.get(provider)

    if provider == "groq" and isinstance(provider_data, dict):
        value = provider_data.get(str(slot))

        if isinstance(value, str) and value.strip():
            return value.strip()

    elif isinstance(provider_data, str) and slot == 1:
        return provider_data.strip()

    return None


def get_api_keys(provider: str) -> list[tuple[int, str]]:
    provider = provider.lower().strip()

    with _lock:
        data = _normalise_groq(_load_keys())

    provider_data = data.get(provider)

    if not isinstance(provider_data, dict):
        return []

    result = []

    for slot in sorted(provider_data, key=lambda x: int(x)):
        try:
            slot_number = int(slot)
        except ValueError:
            continue

        value = provider_data.get(slot)

        if isinstance(value, str) and value.strip():
            result.append((slot_number, value.strip()))

    return result


def set_api_key(provider: str, api_key: str, slot: int = 1) -> None:
    provider = provider.lower().strip()
    api_key = api_key.strip()
    slot = int(slot)

    with _lock:
        data = _normalise_groq(_load_keys())

        if not isinstance(data.get(provider), dict):
            data[provider] = {}

        data[provider][str(slot)] = api_key

        _save_keys(data)


def has_api_key(provider: str, slot: int = 1) -> bool:
    return bool(get_api_key(provider, slot))


def mask_api_key(api_key: str | None) -> str:
    if not api_key:
        return "Not set"

    if len(api_key) <= 8:
        return "Configured"

    return f"{api_key[:4]}••••••{api_key[-4:]}"

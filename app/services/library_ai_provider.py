"""app/services/library_ai_provider.py — Library question generation adapter with smart model routing."""
import json
from pathlib import Path

from app.services.groq_ai import (
    GroqUnavailableError,
    ask_groq as ask_groq_fallback,
)

_KEY_FILE = Path("app/data/ai_question_daily_key.json")
DEFAULT_QUESTION_MODEL = "openai/gpt-oss-20b"


def _preferred_slot():
    try:
        value = json.loads(_KEY_FILE.read_text(encoding="utf-8")).get("slot")
        value = int(value)
        return value if value > 0 else None
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def ask_question_ai(
    prompt: str,
    conversation_history=None,
    *,
    system_prompt: str | None = None,
    max_completion_tokens: int = 700,
    model: str | None = None,
) -> str:
    chosen_model = (model or DEFAULT_QUESTION_MODEL).strip()
    return ask_groq_fallback(
        prompt,
        conversation_history,
        system_prompt=system_prompt,
        max_completion_tokens=max_completion_tokens,
        raise_on_unavailable=True,
        model=chosen_model,
        max_prompt_chars=14000,
        preferred_slot=_preferred_slot(),
    )

"""Safe Groq error telemetry bridge.

Groq requests may run in worker threads. This module forwards
sanitized error events to an asyncio consumer running on the bot loop.
"""

from __future__ import annotations

import asyncio
import re
import threading
from typing import Any

_loop: asyncio.AbstractEventLoop | None = None
_queue: asyncio.Queue | None = None
_lock = threading.Lock()


def configure(
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue,
) -> None:
    global _loop, _queue

    with _lock:
        _loop = loop
        _queue = queue


def clear() -> None:
    global _loop, _queue

    with _lock:
        _loop = None
        _queue = None


def _sanitize(value: Any, limit: int = 300) -> str:
    text = str(value or "")

    # Hide common Groq/OpenAI-style secret tokens.
    text = re.sub(
        r"gsk_[A-Za-z0-9_-]+",
        "gsk_[REDACTED]",
        text,
    )

    text = re.sub(
        r"(?i)(api[_ -]?key|token|secret)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        text,
    )

    text = " ".join(text.split())
    return text[:limit]


def _enqueue(queue: asyncio.Queue, payload: dict[str, str]) -> None:
    try:
        queue.put_nowait(payload)
    except asyncio.QueueFull:
        # Preserve quota alerts instead of dropping them during a burst.
        try:
            asyncio.create_task(queue.put(payload))
        except Exception as exc:
            print(
                f"⚠️ Provider telemetry queue fallback failed: {type(exc).__name__}",
                flush=True,
            )
    except Exception as exc:
        print(
            f"⚠️ Provider telemetry enqueue failed: " f"{type(exc).__name__}",
            flush=True,
        )


def dispatch(
    *,
    slot: int | None,
    category: str,
    action: str,
    error: Any,
    status_code: int | None = None,
    provider: str = "GROQ",
    next_slot: int | None = None,
    cooldown_seconds: int | None = None,
    event_id: str | None = None,
) -> None:
    with _lock:
        loop = _loop
        queue = _queue

    if loop is None or queue is None or loop.is_closed():
        print(
            "⚠️ Provider telemetry unavailable; event logged locally.",
            flush=True,
        )
        return

    payload = {
        "provider": _sanitize(provider, 20).upper(),
        "slot": _sanitize(slot),
        "next_slot": _sanitize(next_slot),
        "category": _sanitize(category, 80),
        "action": _sanitize(action, 80),
        "status": _sanitize(status_code),
        "error": _sanitize(error),
        "cooldown_seconds": _sanitize(cooldown_seconds),
        "event_id": _sanitize(event_id, 100),
    }

    try:
        loop.call_soon_threadsafe(
            _enqueue,
            queue,
            payload,
        )
    except Exception as exc:
        print(
            f"⚠️ Provider telemetry dispatch failed: " f"{type(exc).__name__}",
            flush=True,
        )

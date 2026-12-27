"""Independent fast sticker and GIF deletion guard."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import time
from collections import OrderedDict

from telegram.ext import ApplicationHandlerStop

_CACHE_TTL = 120.0
_CACHE_MAX = 10000

# Fresh cache: only successfully deleted stickers are cached.
_STICKER_DELETE_CACHE = OrderedDict()
_STICKER_IN_FLIGHT = set()

# Bound simultaneous Telegram deletion requests to avoid overload.
_STICKER_DELETE_SEMAPHORE = asyncio.Semaphore(8)
_GIF_DELETE_SEMAPHORE = asyncio.Semaphore(8)


def _already_deleted(key):
    now = time.monotonic()

    while _STICKER_DELETE_CACHE:
        first_key, expiry = next(iter(_STICKER_DELETE_CACHE.items()))
        if expiry > now:
            break
        _STICKER_DELETE_CACHE.pop(first_key, None)

    expiry = _STICKER_DELETE_CACHE.get(key)
    if expiry is not None and expiry > now:
        _STICKER_DELETE_CACHE.move_to_end(key)
        return True

    return False


def _remember_deleted(key):
    _STICKER_DELETE_CACHE[key] = time.monotonic() + _CACHE_TTL
    _STICKER_DELETE_CACHE.move_to_end(key)

    while len(_STICKER_DELETE_CACHE) > _CACHE_MAX:
        _STICKER_DELETE_CACHE.popitem(last=False)


async def _delete_sticker_background(message, context, key):
    """Delete a targeted sticker and log semaphore/API timings separately."""
    started = time.monotonic()
    chat = message.chat
    user = message.from_user
    semaphore_wait_ms = 0.0
    api_ms = 0.0

    try:
        queued_at = time.monotonic()

        semaphore = (
            _STICKER_DELETE_SEMAPHORE
            if message.sticker is not None
            else _GIF_DELETE_SEMAPHORE
        )
        async with semaphore:
            acquired_at = time.monotonic()
            semaphore_wait_ms = (acquired_at - queued_at) * 1000

            api_started = time.monotonic()
            try:
                await context.bot.delete_message(
                    chat_id=chat.id,
                    message_id=message.message_id,
                )
            finally:
                api_ms = (time.monotonic() - api_started) * 1000

        _remember_deleted(key)
        print(
            f"STICKER_GUARD_DELETED chat={chat.id} "
            f"user={user.id} message_id={message.message_id} "
            f"semaphore_wait_ms={semaphore_wait_ms:.1f} "
            f"api_ms={api_ms:.1f} "
            f"elapsed_ms={(time.monotonic() - started) * 1000:.1f}",
            flush=True,
        )
    except Exception as exc:
        print(
            f"STICKER_GUARD_DELETE_FAILED chat={chat.id} "
            f"user={user.id} message_id={message.message_id} "
            f"semaphore_wait_ms={semaphore_wait_ms:.1f} "
            f"api_ms={api_ms:.1f} "
            f"elapsed_ms={(time.monotonic() - started) * 1000:.1f} "
            f"error={exc!r}",
            flush=True,
        )
    finally:
        _STICKER_IN_FLIGHT.discard(key)


async def handle_sticker_guard(update, context):
    """Schedule fast deletion of stickers and GIFs from /chup-locked users."""
    message = update.effective_message

    if message is None or (message.sticker is None and message.animation is None):
        return

    chat = message.chat
    user = message.from_user

    if chat is None or chat.type not in ("group", "supergroup"):
        return
    if user is None or user.is_bot:
        return

    from app.services.approved_members import is_approved_member
    if await is_approved_member(chat.id, user.id):
        return

    from app.handlers.chup_lock import _ensure_cache, _LOCKED, OWNER_ID

    if _elisha_is_owner(user.id):
        return

    await _ensure_cache()

    if (int(chat.id), int(user.id)) not in _LOCKED:
        return

    key = (int(chat.id), int(message.message_id))

    if _already_deleted(key) or key in _STICKER_IN_FLIGHT:
        raise ApplicationHandlerStop

    _STICKER_IN_FLIGHT.add(key)

    try:
        context.application.create_task(
            _delete_sticker_background(message, context, key),
            update=update,
            name=f"elisha-sticker-delete-{chat.id}-{message.message_id}",
        )
    except Exception:
        _STICKER_IN_FLIGHT.discard(key)
        raise

    # Stop lower-priority handlers immediately; do not wait for Telegram's
    # deletion response before allowing the application to process updates.
    raise ApplicationHandlerStop

"""Independent fast sticker/GIF deletion for whole-group and emergency mute."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import time
from collections import OrderedDict
from datetime import datetime, timezone

from sqlalchemy import select
from telegram.ext import ApplicationHandlerStop

from app.db.session import SessionLocal
from app.models.group import Group

_OWNER_IDS = _elisha_get_owner_ids()
_EMERGENCY_OWNER_EXEMPT_ID = 8426068937

# Independent bounded deletion pipeline.
_STICKER_DELETE_SEMAPHORE = asyncio.Semaphore(8)
_GIF_DELETE_SEMAPHORE = asyncio.Semaphore(8)
_IN_FLIGHT = set()
_DELETED = OrderedDict()
_CACHE_MAX = 10000
_DELETED_TTL = 120.0

# Whole-group mute snapshot: chat_id -> cached state.
_GROUP_MUTE_CACHE = {}
_GROUP_CACHE_REFRESH_SECONDS = 20.0


def _normalize_until(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


async def refresh_group_mute_cache():
    """Read whole-group mute flags outside the incoming-message path."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group.id, Group.mute_enabled, Group.mute_until)
        )
        rows = result.all()

    refreshed = {}
    now = asyncio.get_running_loop().time()

    for chat_id, enabled, mute_until in rows:
        refreshed[int(chat_id)] = {
            "enabled": bool(enabled),
            "mute_until": _normalize_until(mute_until),
            "time": now,
        }

    # Swap the snapshot only after a successful database read.
    _GROUP_MUTE_CACHE.clear()
    _GROUP_MUTE_CACHE.update(refreshed)


async def _group_mute_cache_worker(application):
    while True:
        await asyncio.sleep(_GROUP_CACHE_REFRESH_SECONDS)
        try:
            await refresh_group_mute_cache()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Preserve last known state if a refresh fails.
            print(
                f"MUTE_MEDIA_CACHE_REFRESH_FAILED error={exc!r}",
                flush=True,
            )


async def start_mute_media_guard(application):
    """Warm the cache and start exactly one background refresh worker."""
    existing = application.bot_data.get("mute_media_cache_worker")
    if existing is not None and not existing.done():
        return

    await refresh_group_mute_cache()

    application.bot_data["mute_media_cache_worker"] = asyncio.create_task(
        _group_mute_cache_worker(application),
        name="mute-media-cache-refresh",
    )

    print(
        f"MUTE_MEDIA_GUARD started groups={len(_GROUP_MUTE_CACHE)}",
        flush=True,
    )


def _was_deleted(key):
    now = time.monotonic()

    while _DELETED:
        first_key, first_time = next(iter(_DELETED.items()))
        if now - first_time < _DELETED_TTL and len(_DELETED) <= _CACHE_MAX:
            break
        _DELETED.pop(first_key, None)

    return key in _DELETED


def _remember_deleted(key):
    _DELETED[key] = time.monotonic()
    _DELETED.move_to_end(key)

    while len(_DELETED) > _CACHE_MAX:
        _DELETED.popitem(last=False)


async def _delete_media(message, context, key):
    started = time.monotonic()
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
            semaphore_wait_ms = (time.monotonic() - queued_at) * 1000
            api_started = time.monotonic()

            try:
                await context.bot.delete_message(
                    chat_id=message.chat_id,
                    message_id=message.message_id,
                )
            finally:
                api_ms = (time.monotonic() - api_started) * 1000

        _remember_deleted(key)
        print(
            f"MUTE_MEDIA_DELETED chat={message.chat_id} "
            f"message={message.message_id} "
            f"semaphore_wait_ms={semaphore_wait_ms:.1f} "
            f"api_ms={api_ms:.1f} "
            f"elapsed_ms={(time.monotonic() - started) * 1000:.1f}",
            flush=True,
        )

    except Exception as exc:
        print(
            f"MUTE_MEDIA_DELETE_FAILED chat={message.chat_id} "
            f"message={message.message_id} error={exc!r}",
            flush=True,
        )

    finally:
        _IN_FLIGHT.discard(key)


async def handle_mute_media_guard(update, context):
    """Fast path for stickers and GIF animations during active mute."""
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if message.sticker is None and message.animation is None:
        return

    sender = message.from_user
    if sender is not None and not sender.is_bot:
        from app.services.approved_members import is_approved_member
        if await is_approved_member(message.chat_id, sender.id):
            return

    if chat.type not in ("group", "supergroup"):
        return

    user = message.from_user
    if user is None or user.is_bot or user.id in _OWNER_IDS:
        return

    # Whole-group mute: in-memory lookup only.
    group_state = _GROUP_MUTE_CACHE.get(int(chat.id))
    whole_group_active = False

    if group_state is not None and group_state["enabled"]:
        mute_until = group_state.get("mute_until")
        whole_group_active = (
            mute_until is None
            or datetime.now(timezone.utc).replace(tzinfo=None) < mute_until
        )

    # Emergency/topic mute: reuse the existing in-memory snapshots.
    from app.handlers.group_access import (
        _EXEMPT_TOPICS_CACHE,
        _TOPIC_MUTE_CACHE,
        _ADMIN_CACHE_READY,
        _ADMIN_STATUS_CACHE,
    )
    from app.services.emergency_mute_service import GROUP_WIDE_THREAD_ID

    thread_id = message.message_thread_id or 1
    # Exempt topics (/Excepexamtopic) stay unmuted even when Emergency Mute is ON.
    if (int(chat.id), int(thread_id)) in _EXEMPT_TOPICS_CACHE:
        return

    topic_state = _TOPIC_MUTE_CACHE.get((int(chat.id), GROUP_WIDE_THREAD_ID))
    if topic_state is None:
        topic_state = _TOPIC_MUTE_CACHE.get((int(chat.id), int(thread_id)))

    topic_active = False
    emergency_enabled = False
    admins_exempt = False

    if topic_state is not None:
        mute_until = topic_state.get("mute_until")
        topic_active = bool(topic_state.get("active"))

        if mute_until is not None:
            topic_active = (
                topic_active
                and datetime.now(timezone.utc).replace(tzinfo=None) < mute_until
            )

        emergency_enabled = bool(topic_state.get("emergency_enabled"))
        admins_exempt = bool(topic_state.get("admins_exempt"))

    emergency_active = emergency_enabled or topic_active

    if not whole_group_active and not emergency_active:
        return

    # Preserve Emergency Mute exemptions independently of whole-group state.
    if emergency_enabled:
        if user.id in _OWNER_IDS or user.id == _EMERGENCY_OWNER_EXEMPT_ID:
            return

        # Emergency Mute fails open until the admin snapshot is ready.
        # Whole-group mute can still apply independently in that situation.
        if int(chat.id) not in _ADMIN_CACHE_READY:
            if not whole_group_active:
                return
        else:
            status = _ADMIN_STATUS_CACHE.get((int(chat.id), int(user.id)))

            if status == "creator":
                return

            if admins_exempt and status == "administrator":
                return

    key = (int(chat.id), int(message.message_id))

    if _was_deleted(key) or key in _IN_FLIGHT:
        raise ApplicationHandlerStop

    _IN_FLIGHT.add(key)

    try:
        context.application.create_task(
            _delete_media(message, context, key),
            update=update,
            name=f"mute-media-delete-{chat.id}-{message.message_id}",
        )
    except Exception:
        _IN_FLIGHT.discard(key)
        raise

    # Prevent the same message from entering the regular deletion pipeline.
    raise ApplicationHandlerStop

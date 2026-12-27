"""Default-all Class Time (Day Mode) & Night Mode message enforcement.

Mirrors Total Silence's fast in-memory cache, cached creator check,
semaphore-bounded background deletion (all message types including stickers &
media), and ApplicationHandlerStop behavior.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.handlers.group_access import _EXEMPT_TOPICS_CACHE
from app.services.quiet_mode_service import (
    get_cached_quiet_mode,
    get_group_quiet_mode,
    is_minute_in_window,
    list_all_quiet_modes,
)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
IST = ZoneInfo("Asia/Kolkata")

_QUIET_CREATOR_IDS: dict[int, int] = {}
_QUIET_ADMIN_SCAN_AT: dict[int, float] = {}
_ADMIN_SCAN_INTERVAL = 300.0
_REFRESH_INTERVAL = 15.0
_DELETE_SEMAPHORE = asyncio.Semaphore(20)


async def refresh_quiet_mode_runtime_cache(bot=None) -> None:
    rows = await list_all_quiet_modes()
    if bot is None:
        return

    now = time.monotonic()
    for cfg in rows:
        chat_id = int(cfg["chat_id"])
        enabled = bool(cfg.get("day_enabled")) or bool(cfg.get("night_enabled"))
        if not enabled or now - _QUIET_ADMIN_SCAN_AT.get(chat_id, 0.0) < _ADMIN_SCAN_INTERVAL:
            continue
        try:
            admins = await bot.get_chat_administrators(chat_id)
            creator_id = next(
                (int(item.user.id) for item in admins if item.status == "creator"),
                None,
            )
            if creator_id is not None:
                _QUIET_CREATOR_IDS[chat_id] = creator_id
            _QUIET_ADMIN_SCAN_AT[chat_id] = now
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"QUIET_MODE_ADMIN_SCAN_FAILED chat={chat_id} error={exc!r}", flush=True)


async def _quiet_mode_cache_worker(application) -> None:
    while True:
        await asyncio.sleep(_REFRESH_INTERVAL)
        try:
            await refresh_quiet_mode_runtime_cache(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"QUIET_MODE_CACHE_REFRESH_FAILED error={exc!r}", flush=True)


async def start_quiet_mode_worker(application) -> None:
    existing = application.bot_data.get("quiet_mode_worker")
    if existing is not None and not existing.done():
        return
    await refresh_quiet_mode_runtime_cache(application.bot)
    application.bot_data["quiet_mode_worker"] = asyncio.create_task(
        _quiet_mode_cache_worker(application),
        name="quiet-mode-cache-worker",
    )


async def _delete_quiet_mode_message(bot, chat_id: int, message_id: int, thread_id) -> None:
    async with _DELETE_SEMAPHORE:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            err = str(exc).lower()
            if (
                "message to delete not found" not in err
                and "message can't be deleted" not in err
                and "chat_admin_required" not in err
                and "chat_write_forbidden" not in err
            ):
                print(
                    f"QUIET_MODE_DELETE_FAILED chat={chat_id}/{thread_id} "
                    f"message={message_id} error={exc!r}",
                    flush=True,
                )


async def handle_night_mode_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Fast auto-delete for messages, stickers & media during Class Time or Night Mode."""
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in ("group", "supergroup"):
        return

    chat_id = int(chat.id)
    cfg = get_cached_quiet_mode(chat_id)
    if cfg is None:
        try:
            cfg = await get_group_quiet_mode(chat_id)
        except Exception:
            cfg = None
    if cfg is None:
        return

    day_enabled = bool(cfg.get("day_enabled"))
    night_enabled = bool(cfg.get("night_enabled"))
    if not day_enabled and not night_enabled:
        return

    # Leave anonymous-admin sender_chat messages untouched just like Total Silence.
    if message.sender_chat is not None:
        return

    user = message.from_user
    if user is None or user.is_bot or int(user.id) in OWNER_IDS:
        return

    thread_id = message.message_thread_id or 1
    if (chat_id, int(thread_id)) in _EXEMPT_TOPICS_CACHE:
        return

    now = datetime.now(IST)
    now_minute = now.hour * 60 + now.minute

    day_active = day_enabled and is_minute_in_window(
        now_minute,
        cfg.get("day_start_minute", 540),
        cfg.get("day_end_minute", 1020),
    )
    night_active = night_enabled and is_minute_in_window(
        now_minute,
        cfg.get("night_start_minute", 1380),
        cfg.get("night_end_minute", 360),
    )

    if not day_active and not night_active:
        return

    # Exempt /Excepexamtopic command itself so admins can toggle exemptions.
    txt_val = (message.text or "").strip().lower()
    if txt_val.startswith("/excepexamtopic"):
        return

    # Approved members bypass quiet-hours auto-delete when permitted for active mode(s).
    try:
        from app.services.approved_members import is_approved_member

        if day_active and await is_approved_member(chat_id, user.id, "class_mode"):
            return
        if night_active and await is_approved_member(chat_id, user.id, "night_mode"):
            return
        if await is_approved_member(chat_id, user.id):
            return
    except Exception:
        pass

    # Fast cached creator check (same pattern as Total Silence; avoids per-message API lag).
    creator_id = _QUIET_CREATOR_IDS.get(chat_id)
    if creator_id is not None and int(user.id) == creator_id:
        return

    try:
        context.application.create_task(
            _delete_quiet_mode_message(
                context.bot,
                chat_id,
                int(message.message_id),
                thread_id,
            ),
            update=update,
            name=f"quiet-mode-delete-{chat_id}-{message.message_id}",
        )
    except Exception as exc:
        print(
            f"QUIET_MODE_TASK_FAILED chat={chat_id} "
            f"message={message.message_id} error={exc!r}",
            flush=True,
        )
        return

    raise ApplicationHandlerStop

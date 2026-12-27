"""TOTAL SILENCE: quietly delete group messages while enabled.

Bot owners and the group creator are exempt. Telegram does not reveal the
real user behind anonymous-admin messages; sender_chat messages are therefore
left untouched rather than risking deletion of an anonymous owner's message.
"""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import time

from sqlalchemy import text
from telegram.ext import ApplicationHandlerStop

from app.db.session import SessionLocal
from app.services.total_silence_service import (get_total_silence_state, increment_total_silence_warning)

_OWNER_IDS = _elisha_get_owner_ids()
_TOTAL_SILENCE_CACHE: dict[int, bool] = {}
_CREATOR_IDS: dict[int, int] = {}
_ADMIN_SCAN_AT: dict[int, float] = {}
_ADMIN_SCAN_INTERVAL = 300.0
_REFRESH_INTERVAL = 15.0
_DELETE_SEMAPHORE = asyncio.Semaphore(20)


async def refresh_total_silence_cache(bot=None) -> None:
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT chat_id, enabled FROM total_silence_settings")
        )
        rows = result.all()

    new_cache = {int(chat_id): bool(enabled) for chat_id, enabled in rows}
    _TOTAL_SILENCE_CACHE.clear()
    _TOTAL_SILENCE_CACHE.update(new_cache)

    if bot is None:
        return

    now = time.monotonic()
    for chat_id, enabled in new_cache.items():
        if not enabled or now - _ADMIN_SCAN_AT.get(chat_id, 0.0) < _ADMIN_SCAN_INTERVAL:
            continue
        try:
            admins = await bot.get_chat_administrators(chat_id)
            creator_id = next(
                (int(item.user.id) for item in admins if item.status == "creator"),
                None,
            )
            if creator_id is not None:
                _CREATOR_IDS[chat_id] = creator_id
            _ADMIN_SCAN_AT[chat_id] = now
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Fail closed for deletion until creator protection can be checked.
            print(f"TOTAL_SILENCE_ADMIN_SCAN_FAILED chat={chat_id} error={exc!r}", flush=True)


async def _total_silence_worker(application):
    while True:
        await asyncio.sleep(_REFRESH_INTERVAL)
        try:
            await refresh_total_silence_cache(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"TOTAL_SILENCE_CACHE_REFRESH_FAILED error={exc!r}", flush=True)


async def start_total_silence_worker(application):
    existing = application.bot_data.get("total_silence_worker")
    if existing is not None and not existing.done():
        return
    await refresh_total_silence_cache(application.bot)
    application.bot_data["total_silence_worker"] = asyncio.create_task(
        _total_silence_worker(application),
        name="total-silence-cache-worker",
    )


async def handle_total_silence(update, context):
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in ("group", "supergroup"):
        return

    if not _TOTAL_SILENCE_CACHE.get(int(chat.id), False):
        return

    # Do not try to identify an anonymous admin as an individual user.
    if message.sender_chat is not None:
        return

    user = message.from_user
    if user is None or user.is_bot or int(user.id) in _OWNER_IDS:
        return

    from app.services.approved_members import is_approved_member
    if await is_approved_member(chat.id, user.id, "total_silence"):
        return

    creator_id = _CREATOR_IDS.get(int(chat.id))
    if creator_id is None:
        # Do not delete until the creator is positively identified, but still
        # stop downstream AI handlers so Total Silence cannot trigger a reply.
        raise ApplicationHandlerStop
    if int(user.id) == creator_id:
        return

    try:
        context.application.create_task(
            _process_total_silence_message(message, context, user),
            update=update,
            name=f"total-silence-delete-{chat.id}-{message.message_id}",
        )
    except Exception as exc:
        print(
            f"TOTAL_SILENCE_TASK_FAILED chat={chat.id} "
            f"message={message.message_id} error={exc!r}",
            flush=True,
        )
        return

    # Keep silenced messages from reaching AI/quiz/other message handlers.
    raise ApplicationHandlerStop


async def _process_total_silence_message(message, context, user):
    """Delete the silenced message and issue at most three warnings per member."""
    async with _DELETE_SEMAPHORE:
        try:
            await context.bot.delete_message(
                chat_id=message.chat_id,
                message_id=message.message_id,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(
                f"TOTAL_SILENCE_DELETE_FAILED chat={message.chat_id} "
                f"message={message.message_id} error={exc!r}",
                flush=True,
            )

        # Count warnings independently for each member in each group.
        try:
            warning_count = await increment_total_silence_warning(
                message.chat_id,
                user.id,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(
                f"TOTAL_SILENCE_WARNING_COUNTER_FAILED "
                f"chat={message.chat_id} user={user.id} error={exc!r}",
                flush=True,
            )
            return

        # Only the first three messages receive a warning.
        if warning_count > 3:
            return

        warning_text = "⚠️ The group is totally SILENT right now."

        try:
            thread_id = getattr(message, "message_thread_id", None)
            send_options = {}

            # Keep the warning inside the same forum topic.
            if thread_id is not None:
                send_options["message_thread_id"] = thread_id

            warning_message = await context.bot.send_message(
                chat_id=message.chat_id,
                text=warning_text,
                parse_mode="HTML",
                **send_options,
            )

            context.application.create_task(
                _delete_temporary_silence_warning(
                    context.bot,
                    message.chat_id,
                    warning_message.message_id,
                ),
                name=f"total-silence-warning-delete-{warning_message.message_id}",
            )

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(
                f"TOTAL_SILENCE_WARNING_SEND_FAILED "
                f"chat={message.chat_id} user={user.id} error={exc!r}",
                flush=True,
            )


async def _delete_temporary_silence_warning(bot, chat_id, message_id):
    """Remove a warning three seconds after sending it."""
    try:
        await asyncio.sleep(3)
        await bot.delete_message(
            chat_id=chat_id,
            message_id=message_id,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(
            f"TOTAL_SILENCE_WARNING_DELETE_FAILED "
            f"chat={chat_id} message={message_id} error={exc!r}",
            flush=True,
        )

"""Owner-controlled, group/topic-scoped sticker-only deletion mode."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import logging
import time

from sqlalchemy import text
from telegram.ext import ApplicationHandlerStop
from telegram.error import BadRequest

from app.db.session import SessionLocal

OWNER_ID = 8949872235
_OWNER_IDS = _elisha_get_owner_ids()
logger = logging.getLogger(__name__)

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS sticker_delete_settings (
    chat_id INTEGER NOT NULL,
    thread_id INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 0,
    admins_exempt INTEGER NOT NULL DEFAULT 1,
    emoji_enabled INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, thread_id)
)
"""
_CREATE_TOPICS_SQL = """
CREATE TABLE IF NOT EXISTS sticker_delete_topics (
    chat_id INTEGER NOT NULL,
    thread_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, thread_id)
)
"""
_table_ready = False
_table_lock = asyncio.Lock()
# Mirror TOTAL SILENCE's fast path: message handlers read only in-memory state.
_TOPIC_CONFIG_CACHE: dict[tuple[int, int], tuple[bool, bool, bool]] = {}
_CREATOR_IDS: dict[int, int] = {}
_ADMIN_IDS: dict[int, set[int]] = {}
_ADMIN_SCAN_AT: dict[int, float] = {}
_REFRESH_INTERVAL = 15.0
_ADMIN_SCAN_INTERVAL = 300.0
_DELETE_SEMAPHORE = asyncio.Semaphore(20)

# Emoji-only text detector for Sticker Delete Mode.
_EMOJI_IGNORABLE = {
    0x200D, 0xFE0E, 0xFE0F, 0x20E3, 0x00A9, 0x00AE, 0x203C,
    0x2049, 0x2122, 0x2139, 0x3030, 0x303D, 0x3297, 0x3299,
}


def _is_emoji_codepoint(cp: int) -> bool:
    return (
        cp in _EMOJI_IGNORABLE
        or 0x1F000 <= cp <= 0x1FAFF
        or 0x1FC00 <= cp <= 0x1FFFD
        or 0x2600 <= cp <= 0x27BF
        or 0x2300 <= cp <= 0x23FF
        or 0x2B00 <= cp <= 0x2BFF
        or 0x1F1E6 <= cp <= 0x1F1FF
        or 0x1F3FB <= cp <= 0x1F3FF
        or 0xE0020 <= cp <= 0xE007F
    )


def _is_emoji_only_text(value: str | None) -> bool:
    if not value or not value.strip():
        return False
    has_emoji_base = False
    has_keycap = "\\u20e3" in value
    for char in value:
        if char.isspace():
            continue
        cp = ord(char)
        if _is_emoji_codepoint(cp):
            if cp not in (0x200D, 0xFE0E, 0xFE0F, 0x20E3) and not (
                0x1F3FB <= cp <= 0x1F3FF
            ) and not (0xE0020 <= cp <= 0xE007F):
                has_emoji_base = True
            continue
        if cp in range(0x30, 0x3A) or cp in (0x23, 0x2A):
            if has_keycap:
                continue
        return False
    return has_emoji_base or has_keycap



async def ensure_sticker_delete_table():
    global _table_ready
    if _table_ready:
        return
    async with _table_lock:
        if _table_ready:
            return
        async with SessionLocal() as session:
            await session.execute(text(_CREATE_SQL))
            await session.execute(text(_CREATE_TOPICS_SQL))
            # Safe in-place migration for databases created before emoji toggle.
            columns_result = await session.execute(
                text("PRAGMA table_info(sticker_delete_settings)")
            )
            existing_columns = {str(row[1]) for row in columns_result.fetchall()}
            if "emoji_enabled" not in existing_columns:
                await session.execute(
                    text(
                        "ALTER TABLE sticker_delete_settings "
                        "ADD COLUMN emoji_enabled INTEGER NOT NULL DEFAULT 0"
                    )
                )
            await session.commit()
        _table_ready = True


async def get_group_sticker_state(chat_id: int):
    """Return (group_enabled, admins_exempt); safe defaults are OFF/ON."""
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT enabled, admins_exempt FROM sticker_delete_settings "
                 "WHERE chat_id=:chat_id AND thread_id=0"),
            {"chat_id": int(chat_id)},
        )
        row = result.first()
    if row is None:
        return False, True
    return bool(row[0]), bool(row[1])


async def set_group_sticker_state(chat_id: int, *, enabled=None, admins_exempt=None):
    await ensure_sticker_delete_table()
    current_enabled, current_admins = await get_group_sticker_state(chat_id)
    new_enabled = current_enabled if enabled is None else bool(enabled)
    new_admins = current_admins if admins_exempt is None else bool(admins_exempt)
    async with SessionLocal() as session:
        await session.execute(
            text("INSERT INTO sticker_delete_settings "
                 "(chat_id, thread_id, enabled, admins_exempt, updated_at) "
                 "VALUES (:chat_id, 0, :enabled, :admins, CURRENT_TIMESTAMP) "
                 "ON CONFLICT(chat_id, thread_id) DO UPDATE SET "
                 "enabled=excluded.enabled, admins_exempt=excluded.admins_exempt, "
                 "updated_at=CURRENT_TIMESTAMP"),
            {"chat_id": int(chat_id), "enabled": int(new_enabled), "admins": int(new_admins)},
        )
        await session.commit()
    # Worker refreshes DB-backed state every 3 seconds, as in TOTAL SILENCE.
    return new_enabled, new_admins


async def get_group_emoji_state(chat_id: int) -> bool:
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT emoji_enabled FROM sticker_delete_settings "
                "WHERE chat_id=:chat_id AND thread_id=0"
            ),
            {"chat_id": int(chat_id)},
        )
        value = result.scalar_one_or_none()
    return bool(value) if value is not None else False


async def set_group_emoji_state(chat_id: int, enabled: bool) -> bool:
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT INTO sticker_delete_settings "
                "(chat_id, thread_id, enabled, admins_exempt, emoji_enabled, updated_at) "
                "VALUES (:chat_id, 0, 0, 1, :emoji_enabled, CURRENT_TIMESTAMP) "
                "ON CONFLICT(chat_id, thread_id) DO UPDATE SET "
                "emoji_enabled=excluded.emoji_enabled, updated_at=CURRENT_TIMESTAMP"
            ),
            {"chat_id": int(chat_id), "emoji_enabled": int(bool(enabled))},
        )
        await session.commit()
    return bool(enabled)


async def get_topic_sticker_enabled(chat_id: int, thread_id: int) -> bool:
    """A topic is OFF unless /stickermute explicitly registered and enabled it."""
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT s.enabled FROM sticker_delete_settings AS s "
                "INNER JOIN sticker_delete_topics AS t "
                "ON t.chat_id=s.chat_id AND t.thread_id=s.thread_id "
                "WHERE s.chat_id=:chat_id AND s.thread_id=:thread_id"
            ),
            {"chat_id": int(chat_id), "thread_id": int(thread_id)},
        )
        value = result.scalar_one_or_none()
    return bool(value) if value is not None else False


async def set_topic_sticker_enabled(chat_id: int, thread_id: int, enabled: bool):
    await ensure_sticker_delete_table()
    _group_enabled, admins_exempt = await get_group_sticker_state(chat_id)
    async with SessionLocal() as session:
        await session.execute(
            text("INSERT INTO sticker_delete_settings "
                 "(chat_id, thread_id, enabled, admins_exempt, updated_at) "
                 "VALUES (:chat_id, :thread_id, :enabled, :admins, CURRENT_TIMESTAMP) "
                 "ON CONFLICT(chat_id, thread_id) DO UPDATE SET "
                 "enabled=excluded.enabled, updated_at=CURRENT_TIMESTAMP"),
            {"chat_id": int(chat_id), "thread_id": int(thread_id),
             "enabled": int(bool(enabled)), "admins": int(admins_exempt)},
        )
        await session.commit()


async def register_sticker_topic(chat_id: int, thread_id: int, title: str | None = None):
    await ensure_sticker_delete_table()
    clean_title = (title or "").strip()[:100] or ("General" if int(thread_id) == 1 else f"Topic #{thread_id}")
    async with SessionLocal() as session:
        await session.execute(
            text("INSERT INTO sticker_delete_topics (chat_id, thread_id, title, updated_at) "
                 "VALUES (:chat_id, :thread_id, :title, CURRENT_TIMESTAMP) "
                 "ON CONFLICT(chat_id, thread_id) DO UPDATE SET "
                 "title=excluded.title, updated_at=CURRENT_TIMESTAMP"),
            {"chat_id": int(chat_id), "thread_id": int(thread_id), "title": clean_title},
        )
        await session.commit()
    return clean_title


async def get_saved_topics(chat_id: int):
    """Return only topics explicitly registered with /stickermute."""
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT thread_id, title FROM sticker_delete_topics "
                "WHERE chat_id=:chat_id ORDER BY thread_id"
            ),
            {"chat_id": int(chat_id)},
        )
        rows = result.fetchall()
    return [(int(row[0]), str(row[1])) for row in rows]


async def stickermute_command(update, context):
    """Register the current forum topic for the owner's Sticker Delete menu."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if message is None or chat is None or user is None:
        return
    if (not _elisha_is_owner(user.id)):
        await message.reply_text('🔒 Only the Bot Owner can use this command.')
        return
    if chat.type not in ("group", "supergroup") or not getattr(chat, "is_forum", False):
        await message.reply_text('⚠️ Use /stickermute inside a Forum Group topic.')
        return
    thread_id = getattr(message, "message_thread_id", None)
    if thread_id is None:
        thread_id = 1  # Telegram General topic
    thread_id = int(thread_id)
    title = " ".join(getattr(context, "args", []) or []).strip()
    saved_title = await register_sticker_topic(chat.id, thread_id, title or None)
    await message.reply_text(
        f"✅ Sticker Delete topic registered.\n"
        f"📍 {html.escape(saved_title)}\n"
        f"🆔 Forum Topic ID: <code>{thread_id}</code>\n\n"
        'This topic will now appear under DM Settings → Anti-Spam → Sticker Delete Mode.',
        parse_mode="HTML",
    )


async def refresh_sticker_delete_cache(bot=None):
    """Refresh enabled registered topics; handlers never query SQLite."""
    await ensure_sticker_delete_table()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT registered.chat_id, registered.thread_id, "
                "COALESCE(topic.enabled, 0), "
                "COALESCE(group_setting.admins_exempt, 1), "
                "COALESCE(group_setting.emoji_enabled, 0) "
                "FROM sticker_delete_topics AS registered "
                "LEFT JOIN sticker_delete_settings AS topic "
                "ON topic.chat_id=registered.chat_id "
                "AND topic.thread_id=registered.thread_id "
                "LEFT JOIN sticker_delete_settings AS group_setting "
                "ON group_setting.chat_id=registered.chat_id "
                "AND group_setting.thread_id=0"
            )
        )
        rows = result.fetchall()

    new_cache = {
        (int(chat_id), int(thread_id)): (
            bool(enabled), bool(admins_exempt), bool(emoji_enabled)
        )
        for chat_id, thread_id, enabled, admins_exempt, emoji_enabled in rows
    }
    _TOPIC_CONFIG_CACHE.clear()
    _TOPIC_CONFIG_CACHE.update(new_cache)

    if bot is None:
        return

    now = time.monotonic()
    active_chats = {chat_id for (chat_id, _), config in new_cache.items() if config[0]}
    for chat_id in active_chats:
        if now - _ADMIN_SCAN_AT.get(chat_id, 0.0) < _ADMIN_SCAN_INTERVAL:
            continue
        try:
            admins = await bot.get_chat_administrators(chat_id)
            creator_id = next(
                (int(item.user.id) for item in admins if getattr(item, "status", None) == "creator"),
                None,
            )
            admin_ids = {
                int(item.user.id) for item in admins
                if getattr(item, "status", None) in ("administrator", "creator")
            }
            _CREATOR_IDS[chat_id] = creator_id if creator_id is not None else OWNER_ID
            _ADMIN_IDS[chat_id] = admin_ids | _OWNER_IDS
            _ADMIN_SCAN_AT[chat_id] = now
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Sticker Delete Mode admin cache refresh failed chat=%s", chat_id)

    # Drop stale role caches for chats no longer using the feature.
    for chat_id in list(_ADMIN_IDS):
        if chat_id not in active_chats:
            _ADMIN_IDS.pop(chat_id, None)
            _CREATOR_IDS.pop(chat_id, None)
            _ADMIN_SCAN_AT.pop(chat_id, None)


async def _sticker_delete_cache_worker(application):
    while True:
        await asyncio.sleep(_REFRESH_INTERVAL)
        try:
            await refresh_sticker_delete_cache(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Sticker Delete Mode cache refresh failed")


async def start_sticker_delete_worker(application):
    existing = application.bot_data.get("sticker_delete_worker")
    if existing is not None and not existing.done():
        return
    await refresh_sticker_delete_cache(application.bot)
    application.bot_data["sticker_delete_worker"] = asyncio.create_task(
        _sticker_delete_cache_worker(application),
        name="sticker-delete-cache-worker",
    )

async def handle_sticker_delete_mode(update, context):
    """Fast Sticker Delete Mode path for stickers and emoji-only text."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if (message is None or chat is None or user is None
            or chat.type not in ("group", "supergroup")
            or (message.sticker is None and not _is_emoji_only_text(message.text))
            or user.is_bot):
        return
    if getattr(message, "sender_chat", None) is not None:
        return
    user_id = int(user.id)
    if user_id in _OWNER_IDS:
        return

    from app.services.approved_members import is_approved_member
    if await is_approved_member(chat.id, user_id):
        return

    thread_id = getattr(message, "message_thread_id", None)
    if thread_id is None and getattr(chat, "is_forum", False):
        thread_id = 1
    thread_id = int(thread_id or 0)
    chat_id = int(chat.id)

    config = _TOPIC_CONFIG_CACHE.get((chat_id, thread_id))
    if config is None:
        return
    sticker_enabled, admins_exempt, emoji_enabled = config
    is_sticker = message.sticker is not None
    if is_sticker and not sticker_enabled:
        return
    # Emoji-only deletion is allowed only in topics where
    # Sticker Delete Mode is also enabled.
    if not is_sticker and not (sticker_enabled and emoji_enabled):
        return

    creator_id = _CREATOR_IDS.get(chat_id, OWNER_ID)
    if user_id == creator_id or user_id in _OWNER_IDS:
        return
    if admins_exempt and user_id in _ADMIN_IDS.get(chat_id, set()):
        return

    try:
        context.application.create_task(
            _delete_sticker_message(context.bot, chat_id, message.message_id),
            update=update,
            name=f"sticker-emoji-delete-{chat_id}-{message.message_id}",
        )
    except Exception:
        logger.exception("Sticker Delete Mode task creation failed chat=%s message=%s", chat_id, message.message_id)
        return

    raise ApplicationHandlerStop


async def _delete_sticker_message(bot, chat_id: int, message_id: int):
    async with _DELETE_SEMAPHORE:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except asyncio.CancelledError:
            raise
        except BadRequest as exc:
            if "message to delete not found" in str(exc).lower():
                logger.debug(
                    "Sticker Delete Mode: message already unavailable chat=%s message=%s",
                    chat_id, message_id,
                )
                return
            logger.exception(
                "Sticker Delete Mode delete failed chat=%s message=%s",
                chat_id, message_id,
            )
        except Exception:
            logger.exception(
                "Sticker Delete Mode delete failed chat=%s message=%s",
                chat_id, message_id,
            )

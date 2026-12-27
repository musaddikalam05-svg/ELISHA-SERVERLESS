"""Owner-only per-member sticker controls using natural-language commands.

Commands (group/supergroup):
  Reply:    Elisha sticker off
  Mention:  Elisha sticker off @username
  Reply:    Elisha sticker on
  Mention:  Elisha sticker on @username

Only OWNER_ID may change settings. Target settings persist in SQLite.
"""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import logging
import re

from sqlalchemy import text
from telegram.constants import MessageEntityType
from telegram.ext import ApplicationHandlerStop

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.handlers.chup_lock import enqueue_chup_delete

logger = logging.getLogger(__name__)
_TABLE_READY = False
_TABLE_LOCK = asyncio.Lock()
_CHAT_CACHE: dict[int, set[int]] = {}
_SEEN_USERS: dict[tuple[int, int], tuple[str | None, str]] = {}
_DELETE_SEMAPHORE = asyncio.Semaphore(20)

_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS member_sticker_settings (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    username TEXT,
    display_name TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, user_id)
)
"""
_USERS_SQL = """
CREATE TABLE IF NOT EXISTS member_sticker_users (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    username TEXT,
    display_name TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, user_id)
)
"""

async def _ensure_tables():
    global _TABLE_READY
    if _TABLE_READY:
        return
    async with _TABLE_LOCK:
        if _TABLE_READY:
            return
        async with SessionLocal() as session:
            await session.execute(text(_CREATE_SQL))
            await session.execute(text(_USERS_SQL))
            await session.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_member_sticker_username "
                "ON member_sticker_users(chat_id, username)"
            ))
            await session.commit()
        _TABLE_READY = True

def _display_name(user):
    return " ".join(filter(None, [getattr(user, "first_name", None),
                                  getattr(user, "last_name", None)]))[:128]

async def _remember_user(chat_id: int, user):
    if user is None or getattr(user, "is_bot", False):
        return
    await _ensure_tables()
    username = (getattr(user, "username", None) or "").lower() or None
    display_name = _display_name(user)
    key = (int(chat_id), int(user.id))
    identity = (username, display_name)
    if _SEEN_USERS.get(key) == identity:
        return
    _SEEN_USERS[key] = identity
    async with SessionLocal() as session:
        await session.execute(text(
            "INSERT INTO member_sticker_users "
            "(chat_id,user_id,username,display_name,updated_at) "
            "VALUES (:chat_id,:user_id,:username,:name,CURRENT_TIMESTAMP) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET "
            "username=excluded.username, display_name=excluded.display_name, "
            "updated_at=CURRENT_TIMESTAMP"
        ), {"chat_id": int(chat_id), "user_id": int(user.id),
            "username": username, "name": display_name})
        await session.commit()

async def _load_chat_cache(chat_id: int):
    await _ensure_tables()
    if chat_id in _CHAT_CACHE:
        return
    async with SessionLocal() as session:
        result = await session.execute(text(
            "SELECT user_id FROM member_sticker_settings "
            "WHERE chat_id=:chat_id AND enabled=1"
        ), {"chat_id": int(chat_id)})
        _CHAT_CACHE[chat_id] = {int(row[0]) for row in result.fetchall()}

async def _resolve_target(message, chat_id: int):
    # Reply takes precedence and is the most reliable target resolution.
    replied = getattr(message, "reply_to_message", None)
    if replied is not None and getattr(replied, "from_user", None) is not None:
        return replied.from_user

    # text_mention embeds a stable Telegram user ID.
    for entity in (getattr(message, "entities", None) or []):
        if entity.type == MessageEntityType.TEXT_MENTION and entity.user is not None:
            return entity.user

    # @username mentions are resolved against users previously observed in this group.
    text_value = getattr(message, "text", None) or ""
    match = re.search(r"(?<![\w])@([A-Za-z0-9_]{5,32})", text_value)
    if not match:
        return None
    username = match.group(1).lower()
    await _ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(text(
            "SELECT user_id, username, display_name FROM member_sticker_users "
            "WHERE chat_id=:chat_id AND username=:username "
            "ORDER BY updated_at DESC LIMIT 2"
        ), {"chat_id": int(chat_id), "username": username})
        rows = result.fetchall()
    if len(rows) != 1:
        return None
    class Target:
        pass
    target = Target()
    target.id = int(rows[0][0])
    target.username = rows[0][1]
    target.first_name = rows[0][2] or username
    target.last_name = None
    target.is_bot = False
    return target

async def _set_member(chat_id: int, user, enabled: bool):
    await _ensure_tables()
    username = (getattr(user, "username", None) or "").lower() or None
    name = _display_name(user) or getattr(user, "first_name", None) or "member"
    async with SessionLocal() as session:
        await session.execute(text(
            "INSERT INTO member_sticker_settings "
            "(chat_id,user_id,enabled,username,display_name,updated_at) "
            "VALUES (:chat_id,:user_id,:enabled,:username,:name,CURRENT_TIMESTAMP) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET "
            "enabled=excluded.enabled, username=excluded.username, "
            "display_name=excluded.display_name, updated_at=CURRENT_TIMESTAMP"
        ), {"chat_id": int(chat_id), "user_id": int(user.id),
            "enabled": int(enabled), "username": username, "name": name})
        await session.commit()
    await _load_chat_cache(int(chat_id))
    if enabled:
        _CHAT_CACHE[int(chat_id)].add(int(user.id))
    else:
        _CHAT_CACHE[int(chat_id)].discard(int(user.id))

async def handle_member_sticker_controls(update, context):
    message = update.effective_message
    chat = update.effective_chat
    sender = update.effective_user
    if message is None or chat is None or chat.type not in ("group", "supergroup"):
        return

    # Maintain the local username directory so @username can resolve to a user ID.
    if sender is not None:
        try:
            await _remember_user(chat.id, sender)
        except Exception:
            logger.exception("Could not update member sticker username index")

    value = (getattr(message, "text", None) or "").strip()
    command_match = re.fullmatch(r"(?i)elisha[,:\s]+sticker\s+(off|on)(?:\s+@?[A-Za-z0-9_]{5,32})?[\s.!?,]*", value)
    if command_match:
        if sender is None or (not _elisha_is_owner(sender.id)):
            return
        target = await _resolve_target(message, chat.id)
        if target is None:
            await message.reply_text(
                '⚠️ Target not found. Us member ke message par reply karke '
                "type 'Elisha sticker off/on', or use @username "
                'jab member first group mein message kar chuka ho.'
            )
            return
        enabled = command_match.group(1).lower() == "off"
        await _set_member(chat.id, target, enabled)
        name = ("@" + target.username) if getattr(target, "username", None) else _display_name(target)
        if not name:
            name = "member"
        state = "OFF 🔒" if enabled else "ON ✅"
        await message.reply_text(
            f"🤫 Sticker restriction {state}\n"
            f"👤 Target: {name}\n"
            + ('New stickers from this member will be automatically deleted.' if enabled
               else 'Stickers from this member are now permitted.')
        )
        raise ApplicationHandlerStop

    if message.sticker is None or sender is None or sender.is_bot:
        return

    from app.services.approved_members import is_approved_member
    if await is_approved_member(chat.id, sender.id):
        return
    if getattr(message, "sender_chat", None) is not None:
        return

    chat_id = int(chat.id)
    try:
        await _load_chat_cache(chat_id)
        if int(sender.id) not in _CHAT_CACHE[chat_id]:
            return
        # Reuse /chup's background bulk-delete workers. The update handler
        # returns immediately; bursts can be grouped into delete_messages calls.
        if not enqueue_chup_delete(chat_id, int(message.message_id)):
            async with _DELETE_SEMAPHORE:
                await context.bot.delete_message(
                    chat_id=chat_id, message_id=message.message_id
                )
        raise ApplicationHandlerStop
    except ApplicationHandlerStop:
        raise
    except Exception:
        logger.exception("Targeted sticker deletion failed chat=%s user=%s", chat_id, sender.id)

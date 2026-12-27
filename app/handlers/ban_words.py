from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import html
import asyncio
import re
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.handlers.antispam_controls import get_antispam_enabled
from app.services.ai_provider_router import ask_ai

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
_WORD_CACHE = (-1e9, [])
_WORD_CACHE_TTL = 5.0
_MUTE_SECONDS_CACHE = (-1e9, 1800)
_ACTIVE_MUTE_CACHE = {}
_ACTIVE_MUTE_CACHE_TTL = 2.0
_ADMIN_CACHE = {}
_ADMIN_CACHE_TTL = 15.0
_ADMIN_CACHE_LOCKS = {}

# Notification themes are shared by all groups using this handler.
NOTIFICATION_THEMES = {
    "alert": {
        "label": "Alert",
        "heading": "🚨 <b>Banned word violation detected — review needed</b>",
    },
}
DEFAULT_NOTIFICATION_THEME = "alert"

CREATE_WORDS = """
CREATE TABLE IF NOT EXISTS banned_words (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL
)
"""

CREATE_SETTINGS = """
CREATE TABLE IF NOT EXISTS ban_word_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    mute_seconds INTEGER NOT NULL DEFAULT 1800
)
"""

CREATE_ACTIVE = """
CREATE TABLE IF NOT EXISTS ban_word_mutes (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    PRIMARY KEY (chat_id, user_id)
)
"""

CREATE_REVIEWS = """
CREATE TABLE IF NOT EXISTS ban_word_reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    source_text TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""

_tables_ready = False
_tables_lock = asyncio.Lock()


_BW_LINK_SKIP_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t|telegram)\.(?:me|dog)/\S+|"
    r"\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
    r"(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to)(?:/\S*)?\b)",
    re.I,
)


def _bw_has_link(msg) -> bool:
    if not msg:
        return False
    ents = list(getattr(msg, "entities", None) or []) + list(getattr(msg, "caption_entities", None) or [])
    if any(getattr(e, "type", None) in ("url", "text_link") for e in ents):
        return True
    t = getattr(msg, "text", None) or getattr(msg, "caption", None) or ""
    return bool(t and _BW_LINK_SKIP_RE.search(t))


async def _ensure_tables():
    global _tables_ready

    if _tables_ready:
        return

    async with _tables_lock:
        if _tables_ready:
            return

        async with SessionLocal() as session:
            await session.execute(text(CREATE_WORDS))
            await session.execute(text(CREATE_SETTINGS))
            await session.execute(text(CREATE_ACTIVE))
            await session.execute(text(CREATE_REVIEWS))

            # Safe SQLite migration for existing databases.
            settings_columns_result = await session.execute(
                text("PRAGMA table_info(ban_word_settings)")
            )
            settings_columns = {
                row[1] for row in settings_columns_result.fetchall()
            }
            if "notification_theme" not in settings_columns:
                await session.execute(
                    text(
                        "ALTER TABLE ban_word_settings "
                        "ADD COLUMN notification_theme TEXT "
                        "NOT NULL DEFAULT 'emerald'"
                    )
                )

            result = await session.execute(
                text(
                    "SELECT id FROM ban_word_settings "
                    "WHERE id = 1"
                )
            )

            if result.scalar_one_or_none() is None:
                await session.execute(
                    text(
                        "INSERT INTO ban_word_settings "
                        "(id, mute_seconds, notification_theme) "
                        "VALUES (1, 1800, 'emerald')"
                    )
                )

            await session.commit()

        _tables_ready = True


async def _get_notification_theme() -> str:
    await _ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT notification_theme FROM ban_word_settings "
                "WHERE id = 1"
            )
        )
        theme = result.scalar_one_or_none()

    if theme not in NOTIFICATION_THEMES:
        return DEFAULT_NOTIFICATION_THEME
    return theme


async def _set_notification_theme(theme: str) -> bool:
    if theme not in NOTIFICATION_THEMES:
        return False

    await _ensure_tables()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "UPDATE ban_word_settings SET notification_theme = :theme "
                "WHERE id = 1"
            ),
            {"theme": theme},
        )
        await session.commit()
    return True


def _parse_duration(value: str):
    value = value.strip().lower()
    match = re.fullmatch(r"(\d+)\s*(m|h|d)", value)

    if not match:
        return None

    amount = int(match.group(1))
    unit = match.group(2)

    if amount <= 0:
        return None

    if unit == "m":
        seconds = amount * 60
    elif unit == "h":
        seconds = amount * 3600
    else:
        seconds = amount * 86400

    if seconds > 30 * 86400:
        return None

    return seconds


def _format_duration(seconds: int) -> str:
    if seconds % 86400 == 0:
        return f"{seconds // 86400}d"

    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"

    return f"{seconds // 60}m"


def _extract_words(value: str):
    lines = value.splitlines()

    if lines and lines[0].strip().lower().startswith(
        ("/addban", "/delban")
    ):
        lines = lines[1:]

    raw = "\n".join(lines)
    parts = re.split(r"[,;\n]+", raw)

    words = []

    for part in parts:
        part = part.strip()

        if not part:
            continue

        for item in re.split(r"\s+", part):
            item = item.strip("`\"' ")

            if item:
                words.append(item)

    unique = []
    seen = set()

    for word in words:
        key = word.casefold()

        if key not in seen:
            seen.add(key)
            unique.append(word)

    return unique


async def _owner_only_private(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat

    return (
        user is not None
        and chat is not None
        and user.id in OWNER_IDS
        and chat.type == "private"
    )


async def addban_command(update, context):
    if not await _owner_only_private(update):
        return

    message = update.effective_message

    if message is None:
        return

    await _ensure_tables()

    words = _extract_words(message.text or "")

    if not words:
        await message.reply_text(
            "🙂‍↔️ No words found.\n\n"
            "Use:\n"
            "/addban\n"
            "word1\n"
            "word2\n"
            "word3"
        )
        return

    added = []
    existing = []

    async with SessionLocal() as session:
        for word in words:
            result = await session.execute(
                text(
                    "SELECT id FROM banned_words "
                    "WHERE word = :word COLLATE NOCASE"
                ),
                {"word": word},
            )

            if result.scalar_one_or_none() is not None:
                existing.append(word)
                continue

            await session.execute(
                text(
                    "INSERT INTO banned_words "
                    "(word, created_at) "
                    "VALUES (:word, :created_at)"
                ),
                {
                    "word": word,
                    "created_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                },
            )

            added.append(word)

        await session.commit()

    if added:
        _invalidate_word_cache_and_sync("addban")

    response = [
        f"✅ <b>{len(added)} new banned word(s) added.</b>"
    ]

    if added:
        response.append(
            "\n".join(
                f"🚫 <code>{word}</code>"
                for word in added
            )
        )

    if existing:
        response.append(
            f"♻️ Already existed / duplicate: "
            f"<b>{len(existing)}</b>"
        )

    await message.reply_text(
        "\n".join(response),
        parse_mode="HTML",
    )


async def delban_command(update, context):
    if not await _owner_only_private(update):
        return

    message = update.effective_message

    if message is None:
        return

    await _ensure_tables()

    words = _extract_words(message.text or "")

    if not words:
        await message.reply_text(
            "🙂‍↔️ Give the words to remove."
        )
        return

    removed = []
    missing = []

    async with SessionLocal() as session:
        for word in words:
            result = await session.execute(
                text(
                    "DELETE FROM banned_words "
                    "WHERE word = :word COLLATE NOCASE"
                ),
                {"word": word},
            )

            if result.rowcount:
                removed.append(word)
            else:
                missing.append(word)

        await session.commit()

    if removed:
        _invalidate_word_cache_and_sync("delban")

    response = [
        f"✅ Removed: <b>{len(removed)}</b>"
    ]

    if removed:
        response.append(
            "\n".join(
                f"🗑️ <code>{word}</code>"
                for word in removed
            )
        )

    if missing:
        response.append(
            f"ℹ️ Not found: <b>{len(missing)}</b>"
        )

    await message.reply_text(
        "\n".join(response),
        parse_mode="HTML",
    )


async def listban_command(update, context):
    if not await _owner_only_private(update):
        return

    message = update.effective_message

    if message is None:
        return

    await _ensure_tables()

    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT word FROM banned_words "
                "ORDER BY id ASC"
            )
        )

        words = [row[0] for row in result.fetchall()]

        setting = await session.execute(
            text(
                "SELECT mute_seconds "
                "FROM ban_word_settings "
                "WHERE id = 1"
            )
        )

        mute_seconds = setting.scalar_one()

    if not words:
        await message.reply_text(
            "📭 No banned words configured."
        )
        return

    lines = [
        "🚫 <b>Banned Words</b>",
        f"⏱ Restriction duration: "
        f"<b>{_format_duration(mute_seconds)}</b>",
        "",
    ]

    for index, word in enumerate(words, 1):
        lines.append(f"{index}. <code>{word}</code>")

    output = "\n".join(lines)

    if len(output) <= 4000:
        await message.reply_text(
            output,
            parse_mode="HTML",
        )
        return

    chunk = ""

    for line in lines:
        if len(chunk) + len(line) + 1 > 3900:
            await message.reply_text(
                chunk,
                parse_mode="HTML",
            )
            chunk = ""

        chunk += line + "\n"

    if chunk:
        await message.reply_text(
            chunk,
            parse_mode="HTML",
        )


async def setbanmute_command(update, context):
    if not await _owner_only_private(update):
        return

    message = update.effective_message

    if message is None:
        return

    await _ensure_tables()

    if not context.args:
        await message.reply_text(
            "⏱ Current restriction duration: 30m\n\n"
            "Examples:\n"
            "/setbanmute 30m\n"
            "/setbanmute 1h\n"
            "/setbanmute 2h\n"
            "/setbanmute 90m"
        )
        return

    seconds = _parse_duration(context.args[0])

    if seconds is None:
        await message.reply_text(
            "🙂‍↔️ Invalid duration."
        )
        return

    async with SessionLocal() as session:
        await session.execute(
            text(
                "UPDATE ban_word_settings "
                "SET mute_seconds = :seconds "
                "WHERE id = 1"
            ),
            {"seconds": seconds},
        )

        await session.commit()

    await message.reply_text(
        f"✅ Restriction duration set to "
        f"<b>{_format_duration(seconds)}</b>.",
        parse_mode="HTML",
    )


async def banmutestatus_command(update, context):
    if not await _owner_only_private(update):
        return

    message = update.effective_message

    if message is None:
        return

    await _ensure_tables()

    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT mute_seconds "
                "FROM ban_word_settings "
                "WHERE id = 1"
            )
        )

        seconds = result.scalar_one()

    await message.reply_text(
        f"⏱ Current restriction duration: "
        f"<b>{_format_duration(seconds)}</b>",
        parse_mode="HTML",
    )


async def _get_mute_seconds():
    global _MUTE_SECONDS_CACHE
    now = time.monotonic()
    if now - _MUTE_SECONDS_CACHE[0] < 5.0:
        return _MUTE_SECONDS_CACHE[1]
    await _ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT mute_seconds FROM ban_word_settings WHERE id = 1")
        )
        value = int(result.scalar_one())
    _MUTE_SECONDS_CACHE = (time.monotonic(), value)
    return value

def _msg_thread_id(msg) -> int | None:
    if msg is None:
        return None
    tid = getattr(msg, "message_thread_id", None)
    if tid is not None:
        try:
            ival = int(tid)
            if ival > 0:
                return ival
        except Exception:
            pass
    rt = getattr(msg, "reply_to_message", None)
    if rt is not None and getattr(rt, "message_thread_id", None) is not None:
        try:
            ival = int(rt.message_thread_id)
            if ival > 0:
                return ival
        except Exception:
            pass
    return None

async def _get_banned_words():
    global _WORD_CACHE
    now = time.monotonic()
    if now - _WORD_CACHE[0] < _WORD_CACHE_TTL:
        return list(_WORD_CACHE[1])
    await _ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT word FROM banned_words ORDER BY id ASC")
        )
        words = [row[0] for row in result.fetchall()]
    _WORD_CACHE = (time.monotonic(), words)
    return list(words)

def _find_banned_word(message_text: str, words):
    try:
        from app.services.ai_profanity_guard import match_manual_banned_words
        return match_manual_banned_words(message_text, words)
    except Exception:
        pass
    lowered = message_text.casefold()
    for word in words:
        word_cf = word.casefold().strip()
        if word_cf and re.search(rf"(?<!\w){re.escape(word_cf)}(?!\w)", lowered):
            return word
    return None


async def _active_mute(chat_id, user_id):
    key = (int(chat_id), int(user_id))
    cached = _ACTIVE_MUTE_CACHE.get(key)
    now_mono = time.monotonic()
    if cached and now_mono - cached[0] < _ACTIVE_MUTE_CACHE_TTL:
        expiry = cached[1]
        return expiry if expiry and expiry > datetime.now(timezone.utc) else None

    await _ensure_tables()
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                "SELECT expires_at FROM ban_word_mutes "
                "WHERE chat_id = :chat_id AND user_id = :user_id"
            ),
            {"chat_id": chat_id, "user_id": user_id},
        )
        row = result.first()
        expiry = datetime.fromisoformat(row[0]) if row else None
        if expiry is not None and expiry <= now:
            await session.execute(
                text(
                    "DELETE FROM ban_word_mutes "
                    "WHERE chat_id = :chat_id AND user_id = :user_id"
                ),
                {"chat_id": chat_id, "user_id": user_id},
            )
            await session.commit()
            expiry = None
    _ACTIVE_MUTE_CACHE[key] = (time.monotonic(), expiry)
    if len(_ACTIVE_MUTE_CACHE) > 20000:
        oldest = min(_ACTIVE_MUTE_CACHE, key=lambda item: _ACTIVE_MUTE_CACHE[item][0])
        _ACTIVE_MUTE_CACHE.pop(oldest, None)
    return expiry

async def _set_active_mute(chat_id, user_id, expires_at):
    await _ensure_tables()

    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO ban_word_mutes
                (chat_id, user_id, expires_at)
                VALUES
                (:chat_id, :user_id, :expires_at)
                ON CONFLICT(chat_id, user_id)
                DO UPDATE SET expires_at = excluded.expires_at
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
                "expires_at": expires_at.isoformat(),
            },
        )

        await session.commit()
    _ACTIVE_MUTE_CACHE[(int(chat_id), int(user_id))] = (time.monotonic(), expires_at)


async def _clear_active_mute(chat_id, user_id):
    await _ensure_tables()

    async with SessionLocal() as session:
        await session.execute(
            text(
                "DELETE FROM ban_word_mutes "
                "WHERE chat_id = :chat_id "
                "AND user_id = :user_id"
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
            },
        )

        await session.commit()
    _ACTIVE_MUTE_CACHE.pop((int(chat_id), int(user_id)), None)


async def _is_admin(bot, chat_id, user_id):
    if _elisha_is_owner(user_id):
        return True
    chat_id = int(chat_id)
    user_id = int(user_id)
    try:
        from app.handlers.group_access import _ADMIN_CACHE_READY, _ADMIN_STATUS_CACHE
        if chat_id in _ADMIN_CACHE_READY:
            return _ADMIN_STATUS_CACHE.get((chat_id, user_id)) in ("creator", "administrator")
    except Exception:
        pass
    cached = _ADMIN_CACHE.get(chat_id)
    now = time.monotonic()
    if cached and now - cached[0] < _ADMIN_CACHE_TTL:
        return user_id in cached[1]
    lock = _ADMIN_CACHE_LOCKS.setdefault(chat_id, asyncio.Lock())
    async with lock:
        cached = _ADMIN_CACHE.get(chat_id)
        now = time.monotonic()
        if cached and now - cached[0] < _ADMIN_CACHE_TTL:
            return user_id in cached[1]
        try:
            members = await bot.get_chat_administrators(chat_id)
            admins = {
                int(item.user.id) for item in members
                if getattr(item, "status", None) in ("administrator", "creator")
            }
            _ADMIN_CACHE[chat_id] = (time.monotonic(), admins)
            return user_id in admins
        except Exception:
            # Fail closed on uncertainty: do not punish a possible admin.
            return True

def _admin_link(user_id: int):
    return f'<a href="tg://user?id={user_id}">an admin</a>'


def _message_link(message):
    try:
        return message.link
    except Exception:
        return None



async def _save_ban_review_source(
    chat_id: int,
    user_id: int,
    source_text: str,
):
    await _ensure_tables()

    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO ban_word_reviews
                (chat_id, user_id, source_text, created_at)
                VALUES
                (:chat_id, :user_id, :source_text, :created_at)
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
                "source_text": source_text[:4000],
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )

        result = await session.execute(
            text("SELECT last_insert_rowid()")
        )

        review_id = result.scalar_one()
        await session.commit()

    return int(review_id)


async def ban_word_review_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    data = query.data or ""

    if not data.startswith("bwreview:"):
        return

    try:
        review_id = int(data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer(
            "🙂‍↔️ Invalid review.",
            show_alert=True,
        )
        return

    if query.message is None:
        await query.answer(
            "🙂‍↔️ Review unavailable.",
            show_alert=True,
        )
        return

    chat_id = query.message.chat_id
    admin_id = query.from_user.id

    if not await _is_admin(
        context.bot,
        chat_id,
        admin_id,
    ):
        await query.answer(
            "🚫 Only group admins can use this.",
            show_alert=True,
        )
        return

    # Answer the callback only once, after AI review is ready.

    await _ensure_tables()

    async with SessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT source_text
                FROM ban_word_reviews
                WHERE id = :review_id
                  AND chat_id = :chat_id
                """
            ),
            {
                "review_id": review_id,
                "chat_id": chat_id,
            },
        )

        row = result.first()

    if row is None:
        await query.answer(
            "🙂‍↔️ Review data expired or unavailable.",
            show_alert=True,
        )
        return

    source_text = str(row[0])[:4000]

    prompt = f"""
You are Elisha, a neutral Telegram group moderation assistant.

Review the following deleted message for a group admin.
Do not repeat the message, banned word, slurs, or offensive content.
Do not identify the user as guilty.
Give a short, factual review in maximum 160 characters.
Mention only the likely category and recommended admin attention.

Deleted message:
{source_text}
"""

    try:
        review = await asyncio.to_thread(
            ask_ai,
            prompt,
        )

        review = " ".join(str(review).split()).strip()

        if not review:
            review = "No reliable review could be generated."

    except Exception as exc:
        print(f"⚠️ Groq ban review failed: {exc}")
        review = "AI review is temporarily unavailable."

    # Telegram alert text should remain short.
    review = review[:180]

    # Telegram callback alert popups have a strict short-text limit.
    # Show the original message first, followed by the AI review, only to admins.
    source_preview = " ".join(source_text.split())
    popup_text = f"📝 Message: {source_preview}\n\n🤖 AI: {review}"
    popup_text = popup_text[:195]
    await query.answer(
        popup_text,
        show_alert=True,
    )


async def handle_banned_word_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """ELISHA_AI_PROFANITY_V82: Ultra-Fast Delete-First Manual + 2-Layer Smart AI Profanity Guard."""
    from telegram.ext import ApplicationHandlerStop

    if _bw_has_link(getattr(update, "effective_message", None)):
        return
    message = update.effective_message
    chat = update.effective_chat

    if (
        message is None
        or chat is None
        or chat.type not in ("group", "supergroup")
        or message.from_user is None
    ):
        return

    user = message.from_user

    # Master switch: Anti-Spam › Banned Words › PROFANITY FILTER
    if not await get_antispam_enabled(chat.id, "words"):
        return

    if user.is_bot or user.id in OWNER_IDS:
        return

    message_text = message.text or message.caption or ""
    if not message_text:
        return

    active = await _active_mute(chat.id, user.id)
    if active is not None:
        return

    if await _is_admin(context.bot, chat.id, user.id):
        return

    # ELISHA_APPROVE_SHIELD_V96_1: Approved members bypass banned-word moderation
    try:
        from app.services.approved_members import is_approved_member as _is_appr_bw_v96
        if await _is_appr_bw_v96(chat.id, user.id):
            return
    except Exception:
        pass

    try:
        from app.handlers.antispam_controls import get_bw_ai_detect
        ai_detect_on = await get_bw_ai_detect(chat.id)
    except Exception:
        ai_detect_on = True

    words = await _get_banned_words()

    triggered: str | None = None
    detect_source = "manual"

    # LAYER 1A (<2ms): Manual `/addban` words (plain + obfuscated symbols/leetspeak/spaces)
    if words:
        triggered = _find_banned_word(message_text, words)
        if triggered is not None:
            detect_source = "manual"

    # LAYER 1B (<3ms): Instant unambiguous explicit/disguised profanity when AI Detect is ON
    if triggered is None and ai_detect_on:
        try:
            from app.services.ai_profanity_guard import check_instant_ai_profanity
            hit_fast, rsn_fast = check_instant_ai_profanity(message_text)
            if hit_fast:
                triggered = rsn_fast or "profanity"
                detect_source = "ai_fast"
        except Exception:
            pass

    # LAYER 2 (~300-700ms): Context-Aware Smart AI Classifier (ONLY on suspicious/ambiguous messages!)
    if triggered is None and ai_detect_on:
        try:
            from app.services.ai_profanity_guard import check_ai_profanity_context
            hit_ai, rsn_ai = await check_ai_profanity_context(message_text, min_confidence=92)
            if hit_ai:
                triggered = rsn_ai or "ai_profanity"
                detect_source = "ai_smart"
        except Exception:
            pass

    if triggered is None:
        return

    # ── ULTRA-FAST DELETE-FIRST EXECUTION (fires delete BEFORE DB writes / punishment / alerts!) ──
    original_link = _message_link(message)
    try:
        await message.delete()
    except Exception as exc:
        print(f"⚠️ Trigger message delete failed {chat.id}/{user.id}: {exc}")

    punishment = "mute"
    mute_seconds = await _get_mute_seconds()
    try:
        from app.handlers.antispam_controls import get_bw_mute_duration, get_bw_punishment
        punishment = (await get_bw_punishment(chat.id) or "mute").lower()
        grp_mins = int(await get_bw_mute_duration(chat.id) or 0)
        if grp_mins > 0:
            mute_seconds = grp_mins * 60
    except Exception:
        pass

    try:
        review_id = await _save_ban_review_source(chat.id, user.id, message_text)
    except Exception as exc:
        print(f"⚠️ Ban review source save failed: {exc}")
        review_id = None

    action_status_line = "🗑️ Message deleted."
    if punishment == "mute":
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=mute_seconds)
        try:
            await context.bot.restrict_chat_member(
                chat_id=chat.id,
                user_id=user.id,
                permissions=ChatPermissions(
                    can_send_messages=False,
                    can_send_audios=False,
                    can_send_documents=False,
                    can_send_photos=False,
                    can_send_videos=False,
                    can_send_video_notes=False,
                    can_send_voice_notes=False,
                    can_send_polls=False,
                    can_send_other_messages=False,
                    can_add_web_page_previews=False,
                ),
                until_date=expires_at,
            )
            await _set_active_mute(chat.id, user.id, expires_at)
            action_status_line = f"🔇 Restricted for {_format_duration(mute_seconds)}."
        except Exception as exc:
            print(f"⚠️ Ban-word Telegram restriction failed {chat.id}/{user.id}: {type(exc).__name__}: {exc}")
            action_status_line = "⚠️ Restriction failed. Check bot admin permissions."
    elif punishment == "ban":
        try:
            await context.bot.ban_chat_member(chat_id=chat.id, user_id=user.id)
            action_status_line = "🚫 Member banned from group."
        except Exception as exc:
            print(f"⚠️ Ban-word ban failed {chat.id}/{user.id}: {exc}")
            action_status_line = "⚠️ Ban failed. Check bot admin permissions."
    elif punishment == "kick":
        try:
            await context.bot.ban_chat_member(chat_id=chat.id, user_id=user.id)
            await context.bot.unban_chat_member(chat_id=chat.id, user_id=user.id, only_if_banned=True)
            action_status_line = "👢 Member kicked from group."
        except Exception as exc:
            print(f"⚠️ Ban-word kick failed {chat.id}/{user.id}: {exc}")
            action_status_line = "⚠️ Kick failed. Check bot admin permissions."

    group_name = html.escape(chat.title or "Group")
    theme_name = await _get_notification_theme()
    theme_heading = NOTIFICATION_THEMES[theme_name]["heading"]
    reason_line = (
        "🤖 Smart AI detected abusive/profane language"
        if detect_source in ("ai_fast", "ai_smart")
        else "💬 Using a banned word detected"
    )

    lines = [
        theme_heading,
        "",
        f'👤 <a href="tg://user?id={user.id}">{html.escape(user.first_name or "User")}</a>',
        f"📍 Group: {group_name}",
        reason_line,
        action_status_line,
    ]
    if original_link:
        lines.extend(["", f'<a href="{original_link}">🔗 Jump to message</a>'])

    keyboard_rows = []
    if review_id is not None:
        keyboard_rows.append([
            InlineKeyboardButton("🔎 Admin Review", callback_data=f"bwreview:{review_id}")
        ])
    if punishment in ("mute", "delete"):
        keyboard_rows.append([
            InlineKeyboardButton("🔓 Unmute", callback_data=f"bw:unmute:{chat.id}:{user.id}"),
            InlineKeyboardButton("🚫 Ban", callback_data=f"bw:ban:{chat.id}:{user.id}"),
            InlineKeyboardButton("👢 Kick", callback_data=f"bw:kick:{chat.id}:{user.id}"),
        ])

    keyboard = InlineKeyboardMarkup(keyboard_rows) if keyboard_rows else None
    try:
        _bw_send_kwargs = {
            "chat_id": chat.id,
            "text": "\n".join(lines),
            "parse_mode": "HTML",
        }
        if keyboard is not None:
            _bw_send_kwargs["reply_markup"] = keyboard
        _bw_tid = getattr(update.effective_message, "message_thread_id", None)
        if _bw_tid is not None:
            _bw_send_kwargs["message_thread_id"] = _bw_tid
        await context.bot.send_message(**_bw_send_kwargs)
    except Exception as exc:
        print(f"⚠️ Ban-word notification failed {chat.id}/{user.id}: {exc}")

    # Stop downstream handlers (like Group AI at -93) from replying to a deleted abusive message!
    raise ApplicationHandlerStop



async def ban_word_theme_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query
    if query is None or not query.data:
        return

    parts = query.data.split(":")
    if len(parts) != 3 or parts[0] != "bwtheme":
        return

    try:
        chat_id = int(parts[1])
        target_id = int(parts[2])
    except ValueError:
        await query.answer("Invalid theme button.", show_alert=True)
        return

    message = query.message
    if message is None or message.chat_id != chat_id:
        await query.answer("This notification is no longer valid.", show_alert=True)
        return

    admin_id = query.from_user.id
    if not await _is_admin(context.bot, chat_id, admin_id):
        await query.answer(
            "🚫 Only group admins can change the notification theme.",
            show_alert=True,
        )
        return

    current_theme = await _get_notification_theme()
    theme_names = list(NOTIFICATION_THEMES)
    try:
        current_index = theme_names.index(current_theme)
    except ValueError:
        current_index = 0
    next_theme = theme_names[(current_index + 1) % len(theme_names)]

    if not await _set_notification_theme(next_theme):
        await query.answer("Could not save the theme. Try again.", show_alert=True)
        return

    # Preserve the rest of the notification text and every other button.
    current_html = message.text_html or message.text or ""
    body_parts = current_html.split("\n", 1)
    body = body_parts[1] if len(body_parts) == 2 else ""
    updated_text = NOTIFICATION_THEMES[next_theme]["heading"]
    if body:
        updated_text += "\n" + body

    keyboard_rows = []
    old_markup = message.reply_markup
    if old_markup:
        for row in old_markup.inline_keyboard:
            new_row = []
            for button in row:
                if button.callback_data and button.callback_data.startswith("bwtheme:"):
                    new_row.append(
                        InlineKeyboardButton(
                            f"🎨 Theme: {NOTIFICATION_THEMES[next_theme]['label']}",
                            callback_data=f"bwtheme:{chat_id}:{target_id}",
                        )
                    )
                else:
                    new_row.append(button)
            keyboard_rows.append(new_row)

    try:
        await query.edit_message_text(
            text=updated_text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard_rows) if keyboard_rows else None,
        )
    except Exception as exc:
        # The preference is already saved; report the UI edit failure clearly.
        print(f"⚠️ Ban-word theme message update failed: {exc}")
        await query.answer(
            f"Theme saved as {NOTIFICATION_THEMES[next_theme]['label']}, but this message could not be refreshed.",
            show_alert=True,
        )
        return

    await query.answer(
        f"🎨 Theme changed to {NOTIFICATION_THEMES[next_theme]['label']}."
    )


async def ban_word_action_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    data = query.data or ""
    parts = data.split(":")

    if len(parts) != 4 or parts[0] != "bw":
        return

    action = parts[1]

    try:
        chat_id = int(parts[2])
        target_id = int(parts[3])
    except ValueError:
        await query.answer(
            "🙂‍↔️ Invalid action.",
            show_alert=True,
        )
        return

    admin_id = query.from_user.id

    # Only group admins/creator can operate buttons.
    if not await _is_admin(
        context.bot,
        chat_id,
        admin_id,
    ):
        await query.answer(
            "🚫 Only group admins can use this.",
            show_alert=True,
        )
        return

    if target_id in OWNER_IDS:
        await query.answer(
            "🛡️ This user is protected.",
            show_alert=True,
        )
        return

    try:
        target_member = await context.bot.get_chat_member(
            chat_id=chat_id,
            user_id=target_id,
        )
    except Exception:
        target_member = None

    if target_member is not None:
        if target_member.status == "creator":
            await query.answer(
                "👑 Group owner cannot be moderated.",
                show_alert=True,
            )
            return

        if (
            target_member.status == "administrator"
            and target_id != admin_id
        ):
            await query.answer(
                "🛡️ Another administrator cannot be moderated.",
                show_alert=True,
            )
            return

    try:
        if action == "unmute":
            group_chat = await context.bot.get_chat(chat_id)
            default_permissions = getattr(group_chat, "permissions", None)
            if default_permissions is None:
                default_permissions = ChatPermissions(
                    can_send_messages=True,
                    can_send_audios=True,
                    can_send_documents=True,
                    can_send_photos=True,
                    can_send_videos=True,
                    can_send_video_notes=True,
                    can_send_voice_notes=True,
                    can_send_polls=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True,
                )
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_id,
                permissions=default_permissions,
            )
            await _clear_active_mute(
                chat_id,
                target_id,
            )

            action_text = (
                "✅ Unmuted by an admin."
            )

        elif action == "ban":
            await context.bot.ban_chat_member(
                chat_id=chat_id,
                user_id=target_id,
            )

            await _clear_active_mute(
                chat_id,
                target_id,
            )

            action_text = (
                "🚫 Banned by an admin."
            )

        elif action == "kick":
            await context.bot.ban_chat_member(
                chat_id=chat_id,
                user_id=target_id,
            )

            await context.bot.unban_chat_member(
                chat_id=chat_id,
                user_id=target_id,
                only_if_banned=True,
            )

            await _clear_active_mute(
                chat_id,
                target_id,
            )

            action_text = (
                "👢 Kicked by an admin."
            )

        else:
            await query.answer(
                "🙂‍↔️ Unknown action.",
                show_alert=True,
            )
            return

        # Remove the buttons, but preserve the original notification text.
        await query.edit_message_reply_markup(
            reply_markup=None
        )

        if action == "unmute":
            # Get the target's display name for a clickable profile mention.
            display_name = "User"
            try:
                if target_member is not None:
                    display_name = target_member.user.full_name
                else:
                    target_chat = await context.bot.get_chat(target_id)
                    display_name = target_chat.full_name or "User"
            except Exception:
                pass

            announcement = (
                f'🔊 <a href="tg://user?id={target_id}">'
                f'{html.escape(display_name)}</a> '
                "was unmuted by an admin."
            )

            # Update the original moderation alert to show completion.
            group_title = (
                (await context.bot.get_chat(chat_id)).title or "Group"
            )
            await query.edit_message_text(
                text=(
                    "✅ <b>Moderation action completed</b>\n\n"
                    f'👤 <a href="tg://user?id={target_id}">'
                    f'{html.escape(display_name)}</a>\n'
                    f"📍 Group: {html.escape(group_title)}\n"
                    "💬 Using a banned word detected\n\n"
                    "✅ Unmuted by an admin."
                ),
                parse_mode="HTML",
            )

            # Keep announcements inside the same forum topic — ZERO buttons in group!
            send_kwargs = {
                "chat_id": chat_id,
                "text": announcement,
                "parse_mode": "HTML",
            }
            thread_id = (
                getattr(query.message, "message_thread_id", None)
                if query.message is not None
                else None
            )
            if thread_id is not None:
                send_kwargs["message_thread_id"] = thread_id

            await context.bot.send_message(**send_kwargs)
            await _send_owner_mod_who_dm(
                context.bot,
                chat_id=chat_id,
                group_title=group_title,
                action_label="🔓 Unmuted by an admin",
                target_id=target_id,
                target_name=display_name,
                admin_id=admin_id,
                source_label="Banned word alert",
                thread_id=thread_id,
            )

        else:
            # Preserve the existing completion message, with the target's real name.
            display_name = "User"
            try:
                member = await context.bot.get_chat_member(
                    chat_id=chat_id,
                    user_id=target_id,
                )
                display_name = member.user.full_name or "User"
            except Exception:
                try:
                    target_chat = await context.bot.get_chat(target_id)
                    display_name = target_chat.full_name or "User"
                except Exception:
                    pass

            _bk_group_title = (await context.bot.get_chat(chat_id)).title or "Group"
            await query.edit_message_text(
                text=(
                    "✅ <b>Moderation action completed</b>\n\n"
                    f'👤 <a href="tg://user?id={target_id}">'
                    f'{html.escape(display_name)}</a>\n'
                    f"📍 Group: {html.escape(_bk_group_title)}\n"
                    "💬 Using a banned word detected\n\n"
                    f"{action_text}"
                ),
                parse_mode="HTML",
            )
            _bk_tid = getattr(query.message, "message_thread_id", None) if query.message is not None else None
            await _send_owner_mod_who_dm(
                context.bot,
                chat_id=chat_id,
                group_title=_bk_group_title,
                action_label=("🚫 Banned by an admin" if action == "ban" else "👢 Kicked by an admin"),
                target_id=target_id,
                target_name=display_name,
                admin_id=admin_id,
                source_label="Banned word alert",
                thread_id=_bk_tid,
            )

        # The moderation action and message update are complete.
        # Callback acknowledgement is best-effort: it may have expired.
        try:
            await query.answer("✅ Action completed.")
        except Exception as answer_exc:
            print(
                f"ℹ️ Ban-word action completed, but callback "
                f"acknowledgement failed: {answer_exc}"
            )

    except Exception as exc:
        print(
            f"⚠️ Ban-word admin action failed "
            f"{action}/{chat_id}/{target_id}: {exc}"
        )

        # The callback query may already be expired or invalid.
        # Do not let the error notification create another exception.
        try:
            await query.answer(
                "🙂‍↔️ Action failed. Check my admin permissions.",
                show_alert=True,
            )
        except Exception as answer_exc:
            print(
                f"⚠️ Could not answer expired ban-word callback: "
                f"{answer_exc}"
            )



# ELISHA_MOD_WHO_DM_V81: Route Who 🤨 button & moderation audit privately to Owner DM (zero buttons in group)
async def _send_owner_mod_who_dm(
    bot,
    *,
    chat_id: int,
    group_title: str,
    action_label: str,
    target_id: int,
    target_name: str,
    admin_id: int,
    source_label: str = "Banned word alert",
    thread_id: int | None = None,
) -> None:
    if not admin_id:
        return
    t_link = f'<a href="tg://user?id={int(target_id)}">{html.escape(str(target_name or "User"))}</a>'
    g_lbl = html.escape(str(group_title or chat_id))
    th_part = f" · Topic <code>#{int(thread_id)}</code>" if (thread_id and int(thread_id) > 1) else ""
    dm_text = (
        "🛡️ <b>MODERATION ACTION ALERT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Action:</b> {html.escape(action_label)}\n"
        f"• <b>User:</b> {t_link} (<code>{int(target_id)}</code>)\n"
        f"• <b>Group:</b> {g_lbl} (<code>{int(chat_id)}</code>{th_part})\n"
        f"• <b>Source:</b> <i>{html.escape(source_label)}</i>"
    )
    try:
        who_btn = InlineKeyboardButton("Who 🤨", callback_data=f"bwwho:{int(chat_id)}:{int(admin_id)}", style="primary")
    except TypeError:
        who_btn = InlineKeyboardButton("Who 🤨", callback_data=f"bwwho:{int(chat_id)}:{int(admin_id)}")
    dm_kb = InlineKeyboardMarkup([[who_btn]])
    for oid in OWNER_IDS:
        try:
            await bot.send_message(
                chat_id=int(oid),
                text=dm_text,
                parse_mode="HTML",
                reply_markup=dm_kb,
                disable_web_page_preview=True,
            )
        except Exception as _dm_exc:
            print(f"ℹ️ Owner mod DM alert skipped for {oid}: {_dm_exc}")


async def who_unmuted_admin_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query
    if query is None:
        return

    # Keep this lookup restricted to the bot owner.
    if query.from_user.id not in OWNER_IDS:
        await query.answer(
            "🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button.",
            show_alert=True,
        )
        return

    parts = (query.data or "").split(":")
    if len(parts) != 3 or parts[0] != "bwwho":
        await query.answer("Invalid button.", show_alert=True)
        return

    try:
        chat_id = int(parts[1])
        admin_id = int(parts[2])
    except ValueError:
        await query.answer("Invalid admin details.", show_alert=True)
        return

    if query.message is None or (
        getattr(query.message.chat, "type", None) != "private"
        and query.message.chat_id != chat_id
    ):
        await query.answer("This notification is unavailable.", show_alert=True)
        return

    admin_name = "Unknown admin"
    try:
        member = await context.bot.get_chat_member(
            chat_id=chat_id,
            user_id=admin_id,
        )
        admin_name = member.user.full_name or admin_name
    except Exception:
        try:
            admin_chat = await context.bot.get_chat(admin_id)
            admin_name = admin_chat.full_name or admin_name
        except Exception as exc:
            print(f"⚠️ Could not resolve unmute admin {admin_id}: {exc}")

    # Show the admin's name in a popup. Do not edit the notification message,
    # and leave the Who button available for later clicks.
    await query.answer(
        f"👮 Action by admin: {admin_name} (ID: {admin_id})"[:195],
        show_alert=True,
    )


# ELISHA_OWNER_BUTTON_MUSADDIK_V8

# ELISHA_BAN_WORDS_EXACT_THREAD_V9

# ELISHA_BANLIST_AUTOCLEAN_V82_2: Auto-clean AI-covered & non-abuse words from manual banned_words + /cleanban + instant cache/vault sync
def _invalidate_word_cache_and_sync(reason: str = "banned_words") -> None:
    global _WORD_CACHE
    _WORD_CACHE = (-1e9, [])
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


async def _perform_banlist_smart_clean(*, use_ai: bool = True) -> dict:
    await _ensure_tables()
    async with SessionLocal() as session:
        res = await session.execute(text("SELECT word FROM banned_words ORDER BY id ASC"))
        all_words = [str(r[0]) for r in res.fetchall() if r[0]]

    if not all_words:
        return {"total_before": 0, "remove_ai_covered": [], "remove_not_abuse": [], "keep_custom": []}

    from app.services.ai_profanity_guard import audit_manual_banlist
    audit = await audit_manual_banlist(all_words, use_ai=use_ai)
    to_remove = list(dict.fromkeys(audit["remove_ai_covered"] + audit["remove_not_abuse"]))

    if to_remove:
        async with SessionLocal() as session:
            for w in to_remove:
                await session.execute(
                    text("DELETE FROM banned_words WHERE word = :word COLLATE NOCASE"),
                    {"word": w},
                )
            await session.commit()
        _invalidate_word_cache_and_sync("ban_words_autoclean")

    return {
        "total_before": len(all_words),
        "remove_ai_covered": audit["remove_ai_covered"],
        "remove_not_abuse": audit["remove_not_abuse"],
        "keep_custom": audit["keep_custom"],
    }


def _format_cleanban_report(report: dict, *, is_startup: bool = False) -> tuple[str, InlineKeyboardMarkup | None]:
    rem_ai = report.get("remove_ai_covered") or []
    rem_na = report.get("remove_not_abuse") or []
    kept = report.get("keep_custom") or []
    total_before = int(report.get("total_before") or 0)
    total_removed = len(rem_ai) + len(rem_na)

    hdr = (
        "🧹 <b>BAN LIST AUTO-CLEANED ON BOOT (v82.2)</b>"
        if is_startup
        else "🧹 <b>ELISHA BAN LIST SMART CLEANUP</b>"
    )
    lines = [
        hdr,
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Scanned Manual Words:</b> <code>{total_before}</code>",
        f"• 🤖 <b>Removed (AI Auto-Detects):</b> <code>{len(rem_ai)}</code>",
        f"• 😊 <b>Removed (Not Hard Abuse):</b> <code>{len(rem_na)}</code>",
        f"• 📌 <b>Remaining Manual Words:</b> <code>{len(kept)}</code>",
    ]
    if rem_na:
        preview_na = ", ".join(html.escape(w) for w in rem_na[:15])
        if len(rem_na) > 15:
            preview_na += f" (+{len(rem_na) - 15} more)"
        lines.append(f"\n<b>😊 Non-Abuse Removed:</b>\n<blockquote>{preview_na}</blockquote>")
    if rem_ai:
        preview_ai = ", ".join(html.escape(w) for w in rem_ai[:15])
        if len(rem_ai) > 15:
            preview_ai += f" (+{len(rem_ai) - 15} more)"
        lines.append(f"\n<b>🤖 Handled by Smart AI Now (Removed from Manual):</b>\n<blockquote>{preview_ai}</blockquote>")
    if kept:
        preview_k = ", ".join(html.escape(w) for w in kept[:20])
        if len(kept) > 20:
            preview_k += f" (+{len(kept) - 20} more)"
        lines.append(f"\n<b>📌 Kept Custom Words:</b>\n<blockquote>{preview_k}</blockquote>")
    else:
        lines.append("\n✅ <i>Manual list is now 100% clean — Smart AI handles all abusive galis automatically!</i>")

    if total_removed > 0:
        lines.append("\n☁️ <i>Cache cleared &amp; synced to Cloud Vault.</i>")

    kb = None
    if kept:
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🗑️ Clear Remaining Manual Words", callback_data="bwclean:clearall"),
        ]])
    return "\n".join(lines), kb


async def cleanban_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _owner_only_private(update):
        return
    msg = update.effective_message
    if msg is None:
        return
    status = await msg.reply_text("🔍 Auditing manual banned words list (AI-covered + non-abuse)...")
    report = await _perform_banlist_smart_clean(use_ai=True)
    txt, kb = _format_cleanban_report(report, is_startup=False)
    try:
        await status.edit_text(txt, parse_mode="HTML", reply_markup=kb)
    except Exception:
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def cleanban_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if q is None or q.from_user is None or q.from_user.id not in OWNER_IDS:
        if q:
            await q.answer("⛔ Owner only.", show_alert=True)
        return
    if (q.data or "") == "bwclean:clearall":
        await _ensure_tables()
        async with SessionLocal() as session:
            res = await session.execute(text("DELETE FROM banned_words"))
            deleted = int(res.rowcount or 0)
            await session.commit()
        _invalidate_word_cache_and_sync("ban_words_clearall")
        await q.answer(f"🗑️ Cleared {deleted} remaining word(s)!", show_alert=True)
        try:
            await q.edit_message_text(
                f"✅ <b>Cleared all {deleted} remaining manual banned word(s)!</b>\n\n"
                "🤖 Smart AI Profanity Guard is active for hard abusive galis only — casual words like <i>pagal</i> will never be muted.",
                parse_mode="HTML",
                reply_markup=None,
            )
        except Exception:
            pass


async def run_startup_banlist_autoclean(bot) -> None:
    """One-time automatic cleanup on Render boot after v82.2 deploy (idempotent via ban_word_settings column)."""
    try:
        await asyncio.sleep(4.0)
        await _ensure_tables()
        async with SessionLocal() as session:
            cols = {r[1] for r in (await session.execute(text("PRAGMA table_info(ban_word_settings)"))).fetchall()}
            if "autoclean_v82_2" not in cols:
                await session.execute(text("ALTER TABLE ban_word_settings ADD COLUMN autoclean_v82_2 INTEGER NOT NULL DEFAULT 0"))
                await session.commit()
            done_r = await session.execute(text("SELECT autoclean_v82_2 FROM ban_word_settings WHERE id = 1"))
            already_done = bool(int(done_r.scalar_one_or_none() or 0))
        if already_done:
            return

        report = await _perform_banlist_smart_clean(use_ai=True)

        async with SessionLocal() as session:
            await session.execute(text("UPDATE ban_word_settings SET autoclean_v82_2 = 1 WHERE id = 1"))
            await session.commit()
        _invalidate_word_cache_and_sync("ban_words_autoclean_done")

        total_removed = len(report["remove_ai_covered"]) + len(report["remove_not_abuse"])
        if total_removed > 0 or report["total_before"] > 0:
            txt, kb = _format_cleanban_report(report, is_startup=True)
            for oid in list(OWNER_IDS)[:1]:
                try:
                    await bot.send_message(chat_id=int(oid), text=txt, parse_mode="HTML", reply_markup=kb)
                except Exception:
                    pass
    except Exception as exc:
        print(f"ℹ️ Startup banlist autoclean skipped: {exc}", flush=True)


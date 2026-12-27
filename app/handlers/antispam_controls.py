"""Group-scoped Anti-Spam switches and message protections.

Covers:
- Banned Words toggle (persisted per group)
- Flood Protection (deletes flood messages + 30-min mute + English notice)
- Link Restrictions (deletes links + 30-min mute + English notice)
- QR Code Blocker (pure-Python/PIL finder-pattern detector + optional cv2/pyzbar;
  deletes QR images + 30-min mute + English notice)
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
import io
import logging
import re
import time

from PIL import Image
from sqlalchemy import text
from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationHandlerStop, ContextTypes
from app.handlers.antispam_flood_pro import (
    clean_first_name as _afp_clean_first_name,
    clear_flood_state_for_user as _afp_clear_flood_state,
    evaluate_and_enforce_flood as _afp_evaluate_flood,
    fast_flood_precheck as _afp_fast_precheck,
    get_cached_antispam_cfg as _afp_get_cfg,
    invalidate_antispam_cache as _afp_invalidate_cache,
    is_cached_privileged as _afp_is_privileged,
    send_safe_topic_message as _afp_send_safe_topic,
)


from app.db.session import SessionLocal

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

logger = logging.getLogger(__name__)

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS group_antispam_settings (
    chat_id INTEGER PRIMARY KEY,
    banned_words_enabled INTEGER NOT NULL DEFAULT 1,
    flood_enabled INTEGER NOT NULL DEFAULT 0,
    links_enabled INTEGER NOT NULL DEFAULT 0,
    qr_enabled INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

_valid_features = {"words", "flood", "links", "bio_link", "qr"}
_table_ready = False
_table_lock = asyncio.Lock()
_defaults = {"words": False, "flood": False, "links": False, "bio_link": False, "qr": False}
_SETTINGS_CACHE: dict[tuple[int, str], tuple[float, bool]] = {}
_SETTINGS_CACHE_TTL = 5.0
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}
_NOTICE_COOLDOWN: dict[tuple[int, int, str], float] = {}


_QR_PUNISHMENTS = ("mute", "ban", "kick", "delete")
_QR_PUNISHMENT_LABELS = {
    "mute": "🔇 MUTE",
    "ban": "🔨 BAN",
    "kick": "👢 KICK",
    "delete": "🗑️ DELETE",
}


async def get_qr_punishment(chat_id: int) -> str:
    await ensure_antispam_table()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT qr_punishment FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        val = (res.scalar_one_or_none() or "mute").lower()
    return val if val in _QR_PUNISHMENTS else "mute"


async def cycle_qr_punishment(chat_id: int) -> str:
    _afp_invalidate_cache(chat_id)
    cur = await get_qr_punishment(chat_id)
    nxt = _QR_PUNISHMENTS[(_QR_PUNISHMENTS.index(cur) + 1) % len(_QR_PUNISHMENTS)]
    await ensure_antispam_table()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, qr_punishment) "
                "VALUES (:c, 0, 0, 0, 0, :p)"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.execute(
            text(
                "UPDATE group_antispam_settings SET qr_punishment=:p, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.commit()
    return nxt


async def ensure_qr_punishment_column():
    await ensure_antispam_table()
    async with SessionLocal() as session:
        col_res = await session.execute(text("PRAGMA table_info(group_antispam_settings)"))
        cols = {r[1] for r in col_res.all()}
        if "qr_punishment" not in cols:
            await session.execute(
                text("ALTER TABLE group_antispam_settings ADD COLUMN qr_punishment TEXT NOT NULL DEFAULT 'mute'")
            )
            await session.commit()


_FL_PUNISHMENTS = ("mute", "ban", "kick", "delete")
_FL_PUNISHMENT_LABELS = {
    "mute": "🔇 MUTE",
    "ban": "🔨 BAN",
    "kick": "👢 KICK",
    "delete": "🗑️ DELETE",
}

_SCAM_LINK_RE = re.compile(
    r"(?:free[-_ ]?(?:robux|nitro|spin|gift|money|crypto|airdrop|bonus|claim|reward)|"
    r"bit\.ly|tinyurl\.com|cutt\.ly|t\.co|rb\.gy|clck\.ru|grabify|iplogger|"
    r"airdrop|claim[-_ ]?now|wallet[-_ ]?connect|seed[-_ ]?phrase|kyc[-_ ]?update)",
    re.I,
)


async def ensure_flood_link_columns() -> None:
    await ensure_antispam_table()
    async with SessionLocal() as session:
        col_res = await session.execute(text("PRAGMA table_info(group_antispam_settings)"))
        cols = {r[1] for r in col_res.all()}
        alters = []
        if "flood_limit" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN flood_limit INTEGER NOT NULL DEFAULT 5")
        if "flood_punishment" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN flood_punishment TEXT NOT NULL DEFAULT 'mute'")
        if "link_punishment" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN link_punishment TEXT NOT NULL DEFAULT 'mute'")
        if "scam_link_punishment" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN scam_link_punishment TEXT NOT NULL DEFAULT 'mute'")
        for sql in alters:
            await session.execute(text(sql))
        if alters:
            await session.commit()


async def get_flood_limit(chat_id: int) -> int:
    await ensure_flood_link_columns()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT flood_limit FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        val = res.scalar_one_or_none()
    try:
        iv = int(val)
        return iv if 2 <= iv <= 100 else _FLOOD_LIMIT
    except Exception:
        return _FLOOD_LIMIT


async def set_flood_limit(chat_id: int, limit: int) -> int:
    _afp_invalidate_cache(chat_id)
    iv = max(2, min(100, int(limit)))
    await ensure_flood_link_columns()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, flood_limit) "
                "VALUES (:c, 0, 0, 0, 0, :l)"
            ),
            {"c": int(chat_id), "l": iv},
        )
        await session.execute(
            text(
                "UPDATE group_antispam_settings SET flood_limit=:l, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": int(chat_id), "l": iv},
        )
        await session.commit()
    return iv


async def get_fl_link_punishment(chat_id: int, kind: str) -> str:
    col = "flood_punishment" if kind == "flood" else ("scam_link_punishment" if kind == "scam_link" else "link_punishment")
    await ensure_flood_link_columns()
    async with SessionLocal() as session:
        res = await session.execute(
            text(f"SELECT {col} FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        val = (res.scalar_one_or_none() or "mute").lower()
    return val if val in _FL_PUNISHMENTS else "mute"


async def cycle_fl_link_punishment(chat_id: int, kind: str) -> str:
    _afp_invalidate_cache(chat_id)
    col = "flood_punishment" if kind == "flood" else ("scam_link_punishment" if kind == "scam_link" else "link_punishment")
    cur = await get_fl_link_punishment(chat_id, kind)
    nxt = _FL_PUNISHMENTS[(_FL_PUNISHMENTS.index(cur) + 1) % len(_FL_PUNISHMENTS)]
    await ensure_flood_link_columns()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                f"(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, {col}) "
                "VALUES (:c, 0, 0, 0, 0, :p)"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.execute(
            text(
                f"UPDATE group_antispam_settings SET {col}=:p, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.commit()
    return nxt


async def _force_mute_30m(bot, chat_id: int, user_id: int) -> bool:
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=_FLOOD_MUTE_SECONDS)
    await bot.restrict_chat_member(
        chat_id=int(chat_id),
        user_id=int(user_id),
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
    try:
        from app.handlers.ban_words import _set_active_mute
        await _set_active_mute(int(chat_id), int(user_id), expires_at)
    except Exception:
        pass
    return True


async def _apply_punishment(bot, chat_id: int, user_id: int, pun: str) -> tuple[bool, str]:
    if pun == "mute":
        try:
            muted = await _force_mute_30m(bot, chat_id, user_id)
            return muted, "🔇 <b>Action:</b> Message deleted &amp; member muted for 30 minutes."
        except Exception as exc:
            logger.warning("Flood/Link mute failed in %s/%s: %s", chat_id, user_id, exc, exc_info=True)
            return False, f"🗑️ <b>Action:</b> Message removed (mute failed: {html_escape(str(exc)[:80])})."
    if pun == "ban":
        try:
            await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
            return False, "🔨 <b>Action:</b> Message deleted &amp; member banned."
        except Exception:
            return False, "🗑️ <b>Action:</b> Message removed (ban failed)."
    if pun == "kick":
        try:
            await bot.ban_chat_member(chat_id=chat_id, user_id=user_id)
            await bot.unban_chat_member(chat_id=chat_id, user_id=user_id, only_if_banned=True)
            return False, "👢 <b>Action:</b> Message deleted &amp; member kicked."
        except Exception:
            return False, "🗑️ <b>Action:</b> Message removed (kick failed)."
    return False, "🗑️ <b>Action:</b> Message removed."


async def setfloodlimit_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or user.id not in OWNER_IDS:
        return
    target_chat_id = chat.id if chat.type in ("group", "supergroup") else context.user_data.get("fl_setlimit_chat_id")
    args = context.args or []
    if not args:
        await msg.reply_text("Usage: /setfloodlimit <2-100>")
        return
    try:
        lim = int(args[0])
    except ValueError:
        await msg.reply_text("❌ Send a valid number between 2 and 100.")
        return
    if not target_chat_id:
        await msg.reply_text("❌ Select a group from Flood Protection settings first.")
        return
    saved = await set_flood_limit(int(target_chat_id), lim)
    context.user_data.pop("fl_setlimit_chat_id", None)
    await msg.reply_text(f"✅ Flood message limit set to <b>{saved}</b> messages / {int(_FLOOD_WINDOW)}s.", parse_mode="HTML")


async def handle_fl_link_dm_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    # ELISHA_SETTINGS_RBAC_V92: Allow qualifying Settings admins with pending flood limit input
    if not msg or not user or not chat or chat.type != "private":
        return
    pending = context.user_data.get("fl_limit_pending")
    if not pending:
        return
    if user.id not in OWNER_IDS:
        from app.services.settings_rbac_pro import can_manage_group_settings as _fl_can_mgr
        if not await _fl_can_mgr(context.bot, int(pending.get("group_id", 0)), user.id):
            context.user_data.pop("fl_limit_pending", None)
            return
    if not pending:
        return
    raw = (msg.text or "").strip()
    if raw.lower() in ("/cancel", "cancel"):
        context.user_data.pop("fl_limit_pending", None)
        await msg.reply_text("Cancelled.")
        raise ApplicationHandlerStop
    try:
        val = int(raw)
        if not 2 <= val <= 100:
            raise ValueError
    except ValueError:
        await msg.reply_text("❌ Send a number between 2 and 100 (or /cancel).")
        raise ApplicationHandlerStop
    gid = int(pending["group_id"])
    saved = await set_flood_limit(gid, val)
    context.user_data.pop("fl_limit_pending", None)
    await msg.reply_text(f"✅ Flood Message Limit updated to <b>{saved}</b>.", parse_mode="HTML")
    raise ApplicationHandlerStop


_BW_PUNISHMENTS = ("mute", "ban", "kick", "delete")
_BW_PUNISHMENT_LABELS = {
    "mute": "🔇 MUTE",
    "ban": "🔨 BAN",
    "kick": "👢 KICK",
    "delete": "🗑️ DELETE",
}
_BW_DURATIONS = (10, 30, 60, 360, 720, 1440)


def _format_bw_duration(minutes: int) -> str:
    m = int(minutes or 30)
    if m < 60:
        return f"{m}m"
    h, rem = divmod(m, 60)
    return f"{h}h" if rem == 0 else f"{h}h {rem}m"


async def ensure_bw_settings_columns() -> None:
    await ensure_antispam_table()
    async with SessionLocal() as session:
        col_res = await session.execute(text("PRAGMA table_info(group_antispam_settings)"))
        cols = {r[1] for r in col_res.all()}
        alters = []
        if "bw_punishment" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN bw_punishment TEXT NOT NULL DEFAULT 'mute'")
        if "bw_mute_minutes" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN bw_mute_minutes INTEGER NOT NULL DEFAULT 30")
        if "bw_ai_detect" not in cols:
            alters.append("ALTER TABLE group_antispam_settings ADD COLUMN bw_ai_detect INTEGER NOT NULL DEFAULT 1")
        for sql in alters:
            await session.execute(text(sql))
        if alters:
            await session.commit()


# ELISHA_BW_AI_DETECT_V82: Per-group AI Profanity Detect toggle (with 5s RAM cache for <1ms checks)
_BW_AI_CACHE: dict[int, tuple[float, bool]] = {}
_BW_AI_CACHE_TTL = 5.0


async def get_bw_ai_detect(chat_id: int) -> bool:
    cid = int(chat_id)
    now = time.monotonic()
    cached = _BW_AI_CACHE.get(cid)
    if cached and (now - cached[0]) < _BW_AI_CACHE_TTL:
        return bool(cached[1])
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT bw_ai_detect FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": cid},
        )
        val = res.scalar_one_or_none()
    enabled = True if val is None else bool(int(val))
    _BW_AI_CACHE[cid] = (time.monotonic(), enabled)
    return enabled


async def toggle_bw_ai_detect(chat_id: int) -> bool:
    cid = int(chat_id)
    cur = await get_bw_ai_detect(cid)
    nxt = not cur
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, bw_ai_detect) "
                "VALUES (:c, 0, 0, 0, 0, :v)"
            ),
            {"c": cid, "v": 1 if nxt else 0},
        )
        await session.execute(
            text(
                "UPDATE group_antispam_settings SET bw_ai_detect=:v, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": cid, "v": 1 if nxt else 0},
        )
        await session.commit()
    _BW_AI_CACHE[cid] = (time.monotonic(), nxt)
    _afp_invalidate_cache(cid)
    return nxt


async def get_bw_punishment(chat_id: int) -> str:
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT bw_punishment FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        val = (res.scalar_one_or_none() or "mute").lower()
    return val if val in _BW_PUNISHMENTS else "mute"


async def cycle_bw_punishment(chat_id: int) -> str:
    cur = await get_bw_punishment(chat_id)
    nxt = _BW_PUNISHMENTS[(_BW_PUNISHMENTS.index(cur) + 1) % len(_BW_PUNISHMENTS)]
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, bw_punishment) "
                "VALUES (:c, 0, 0, 0, 0, :p)"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.execute(
            text(
                "UPDATE group_antispam_settings SET bw_punishment=:p, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": int(chat_id), "p": nxt},
        )
        await session.commit()
    return nxt


async def get_bw_mute_duration(chat_id: int) -> int:
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT bw_mute_minutes FROM group_antispam_settings WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        val = res.scalar_one_or_none()
    try:
        iv = int(val)
        return iv if 1 <= iv <= 43200 else 30
    except Exception:
        return 30


async def cycle_bw_mute_duration(chat_id: int) -> int:
    cur = await get_bw_mute_duration(chat_id)
    idx = _BW_DURATIONS.index(cur) if cur in _BW_DURATIONS else 1
    nxt = _BW_DURATIONS[(idx + 1) % len(_BW_DURATIONS)]
    await ensure_bw_settings_columns()
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled, bw_mute_minutes) "
                "VALUES (:c, 0, 0, 0, 0, :d)"
            ),
            {"c": int(chat_id), "d": nxt},
        )
        await session.execute(
            text(
                "UPDATE group_antispam_settings SET bw_mute_minutes=:d, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:c"
            ),
            {"c": int(chat_id), "d": nxt},
        )
        await session.commit()
    return nxt


async def ensure_antispam_table():
    global _table_ready
    if _table_ready:
        return
    async with _table_lock:
        if _table_ready:
            return
        async with SessionLocal() as session:
            await session.execute(text(CREATE_TABLE))
            # Safe additive migration for qr_enabled on existing databases.
            col_res = await session.execute(text("PRAGMA table_info(group_antispam_settings)"))
            existing_cols = {row[1] for row in col_res.all()}
            if "qr_enabled" not in existing_cols:
                await session.execute(
                    text("ALTER TABLE group_antispam_settings ADD COLUMN qr_enabled INTEGER NOT NULL DEFAULT 0")
                )
            await session.commit()
        _table_ready = True


async def get_antispam_enabled(chat_id: int, feature: str) -> bool:
    if feature not in _valid_features:
        return False
    key = (int(chat_id), feature)
    cached = _SETTINGS_CACHE.get(key)
    now = time.monotonic()
    if cached and now - cached[0] < _SETTINGS_CACHE_TTL:
        return cached[1]
    await ensure_antispam_table()
    if feature == "bio_link":
        from app.handlers.bio_link_detector import is_group_bio_detector_enabled
        enabled = await is_group_bio_detector_enabled(int(chat_id))
        _SETTINGS_CACHE[key] = (time.monotonic(), enabled)
        return enabled
    column = {
        "words": "banned_words_enabled",
        "flood": "flood_enabled",
        "links": "links_enabled",
        "qr": "qr_enabled",
    }[feature]
    async with SessionLocal() as session:
        result = await session.execute(
            text(f"SELECT {column} FROM group_antispam_settings WHERE chat_id=:chat_id"),
            {"chat_id": int(chat_id)},
        )
        value = result.scalar_one_or_none()
    enabled = _defaults[feature] if value is None else bool(value)
    _SETTINGS_CACHE[key] = (time.monotonic(), enabled)
    return enabled


async def set_antispam_enabled(chat_id: int, feature: str, enabled: bool) -> bool:
    _afp_invalidate_cache(chat_id)
    if feature not in _valid_features:
        raise ValueError("Unsupported Anti-Spam feature")
    await ensure_antispam_table()
    if feature == "bio_link":
        from app.handlers.bio_link_detector import set_group_bio_detector_enabled
        val = await set_group_bio_detector_enabled(int(chat_id), bool(enabled))
        _SETTINGS_CACHE[(int(chat_id), feature)] = (time.monotonic(), val)
        return val
    column = {
        "words": "banned_words_enabled",
        "flood": "flood_enabled",
        "links": "links_enabled",
        "qr": "qr_enabled",
    }[feature]
    async with SessionLocal() as session:
        await session.execute(
            text(
                "INSERT OR IGNORE INTO group_antispam_settings "
                "(chat_id, banned_words_enabled, flood_enabled, links_enabled, qr_enabled) "
                "VALUES (:chat_id, 0, 0, 0, 0)"
            ),
            {"chat_id": int(chat_id)},
        )
        await session.execute(
            text(
                f"UPDATE group_antispam_settings SET {column}=:enabled, "
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=:chat_id"
            ),
            {"chat_id": int(chat_id), "enabled": int(bool(enabled))},
        )
        await session.commit()
    _SETTINGS_CACHE[(int(chat_id), feature)] = (time.monotonic(), bool(enabled))
    return bool(enabled)


async def toggle_antispam(chat_id: int, feature: str) -> bool:
    _afp_invalidate_cache(chat_id)
    current = await get_antispam_enabled(chat_id, feature)
    return await set_antispam_enabled(chat_id, feature, not current)


async def get_banned_word_count() -> int:
    async with SessionLocal() as session:
        await session.execute(
            text(
                "CREATE TABLE IF NOT EXISTS banned_words ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "word TEXT NOT NULL UNIQUE COLLATE NOCASE, "
                "created_at TEXT NOT NULL)"
            )
        )
        result = await session.execute(text("SELECT COUNT(*) FROM banned_words"))
        await session.commit()
        return int(result.scalar() or 0)


async def _is_group_admin(bot, chat_id: int, user_id: int) -> bool:
    cid, uid = int(chat_id), int(user_id)
    if uid in OWNER_IDS:
        return True
    try:
        from app.handlers.group_access import _ADMIN_CACHE_READY, _ADMIN_STATUS_CACHE
        if cid in _ADMIN_CACHE_READY:
            return _ADMIN_STATUS_CACHE.get((cid, uid)) in ("creator", "administrator")
    except Exception:
        pass
    now = time.monotonic()
    cached = _ADMIN_CACHE.get((cid, uid))
    if cached and now - cached[0] < 60.0:
        return cached[1]
    try:
        member = await bot.get_chat_member(cid, uid)
        is_adm = getattr(member, "status", None) in ("creator", "administrator")
        _ADMIN_CACHE[(cid, uid)] = (now, is_adm)
        return is_adm
    except Exception:
        logger.warning("Anti-spam admin check failed for %s/%s", cid, uid)
        return True


_LINK_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t|telegram)\.(?:me|dog)/\S+|"
    r"\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\."
    r"(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to)(?:/\S*)?\b)",
    re.I,
)
_flood_events = defaultdict(deque)
_FLOOD_WINDOW = 8.0
_FLOOD_LIMIT = 5
_FLOOD_MUTE_SECONDS = 30 * 60


def _detect_qr_in_bytes(raw_bytes: bytes) -> bool:
    """Smart real-QR detector v4: ZBar decode + color/inverted channels + strict 3-corner geometry.

    Detects standard, colored/gradient, rounded-logo, and dark-mode QR codes.
    Zero false positives on book pages, notes, quotes, or 1D barcodes.
    """
    import math
    import os
    import shutil
    import subprocess
    import tempfile
    from PIL import ImageOps

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.load()
    except Exception:
        return False

    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        base = Image.alpha_composite(bg, rgba).convert("RGB")
    else:
        base = img.convert("RGB")

    w, h = base.size
    if w < 24 or h < 24:
        return False
    if max(w, h) > 1200:
        scale = 1200.0 / max(w, h)
        base = base.resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.LANCZOS,
        )

    gray = ImageOps.grayscale(base)
    r, g, b = base.split()
    rb, gb, bb = r.tobytes(), g.tobytes(), b.tobytes()
    min_rgb = Image.frombytes("L", base.size, bytes(min(x, y, z) for x, y, z in zip(rb, gb, bb)))
    max_rgb = Image.frombytes("L", base.size, bytes(max(x, y, z) for x, y, z in zip(rb, gb, bb)))

    padded_gray = ImageOps.expand(gray, border=32, fill=255)
    padded_color = ImageOps.expand(ImageOps.autocontrast(min_rgb, cutoff=1), border=32, fill=255)
    padded_inv = ImageOps.expand(ImageOps.invert(gray), border=32, fill=255)
    variants = [padded_gray, padded_color, padded_inv]

    # 1. pyzbar if installed
    try:
        from pyzbar.pyzbar import decode as zbar_decode, ZBarSymbol  # type: ignore
        for var in variants:
            found = zbar_decode(var, symbols=[ZBarSymbol.QRCODE])
            if any(getattr(sym, "data", b"") for sym in found):
                return True
    except Exception:
        pass

    # 2. Termux zbarimg CLI (real ISO QR payload decode)
    zbar_bin = shutil.which("zbarimg")
    if zbar_bin:
        for var in variants:
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                    tmp_path = tf.name
                var.save(tmp_path, format="PNG")
                proc = subprocess.run(
                    [zbar_bin, "-q", tmp_path],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                out = (proc.stdout or "") + "\n" + (proc.stderr or "")
                if "QR-Code:" in out:
                    return True
            except Exception:
                continue
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

    # 3. Strict 3-corner isosceles right-triangle QR geometry fallback
    def _has_3_corner_qr(channel_img: Image.Image) -> bool:
        scan = channel_img.copy()
        sw, sh = scan.size
        if max(sw, sh) > 360:
            s = 360.0 / max(sw, sh)
            scan = scan.resize(
                (max(1, int(sw * s)), max(1, int(sh * s))),
                Image.Resampling.BILINEAR,
            )
        sw, sh = scan.size
        px = scan.tobytes()
        mean_v = sum(px) / max(1, len(px))
        thresholds = sorted({max(40, min(210, int(mean_v * 0.75))), 165})

        def _ok_ratio(r0, r1, r2, r3, r4):
            tot = r0 + r1 + r2 + r3 + r4
            if tot < 14:
                return False
            m = tot / 7.0
            if m < 1.8:
                return False
            t = m * 0.36
            return (
                abs(r0 - m) <= t
                and abs(r1 - m) <= t
                and abs(r2 - 3.0 * m) <= t * 1.40
                and abs(r3 - m) <= t
                and abs(r4 - m) <= t
            )

        for thresh in thresholds:
            def _vert_ok(cx, cy, exp_m):
                if not (2 <= cx < sw - 2 and 2 <= cy < sh - 2):
                    return False
                if px[cy * sw + cx] >= thresh:
                    return False
                up = cy
                while up > 0 and px[(up - 1) * sw + cx] < thresh:
                    up -= 1
                dn = cy
                while dn + 1 < sh and px[(dn + 1) * sw + cx] < thresh:
                    dn += 1
                r2 = dn - up + 1
                p = up - 1
                r1 = 0
                while p >= 0 and px[p * sw + cx] >= thresh:
                    r1 += 1
                    p -= 1
                r0 = 0
                while p >= 0 and px[p * sw + cx] < thresh:
                    r0 += 1
                    p -= 1
                p = dn + 1
                r3 = 0
                while p < sh and px[p * sw + cx] >= thresh:
                    r3 += 1
                    p += 1
                r4 = 0
                while p < sh and px[p * sw + cx] < thresh:
                    r4 += 1
                    p += 1
                if min(r0, r1, r2, r3, r4) == 0 or not _ok_ratio(r0, r1, r2, r3, r4):
                    return False
                vm = (r0 + r1 + r2 + r3 + r4) / 7.0
                return abs(vm - exp_m) <= max(exp_m, vm) * 0.28

            eyes = []
            for y in range(2, sh - 2, 2):
                row = y * sw
                runs = []
                cur = px[row] < thresh
                ln = 1
                sx = 0
                for x in range(1, sw):
                    b = px[row + x] < thresh
                    if b == cur:
                        ln += 1
                    else:
                        runs.append((cur, ln, sx))
                        cur = b
                        ln = 1
                        sx = x
                runs.append((cur, ln, sx))
                for i in range(len(runs) - 4):
                    b0, r0, _ = runs[i]
                    if not b0:
                        continue
                    _, r1, _ = runs[i + 1]
                    _, r2, x2 = runs[i + 2]
                    _, r3, _ = runs[i + 3]
                    _, r4, _ = runs[i + 4]
                    if _ok_ratio(r0, r1, r2, r3, r4):
                        cx = x2 + r2 // 2
                        m = (r0 + r1 + r2 + r3 + r4) / 7.0
                        if _vert_ok(cx, y, m):
                            merged = False
                            for idx, (ex, ey, em, cnt) in enumerate(eyes):
                                if abs(ex - cx) <= em * 4 and abs(ey - y) <= em * 4:
                                    eyes[idx] = (
                                        (ex * cnt + cx) / (cnt + 1),
                                        (ey * cnt + y) / (cnt + 1),
                                        (em + m) / 2,
                                        cnt + 1,
                                    )
                                    merged = True
                                    break
                            if not merged:
                                eyes.append((float(cx), float(y), m, 1))

            strong = [e for e in eyes if e[3] >= 2]
            if len(strong) >= 3:
                for i in range(len(strong)):
                    for j in range(i + 1, len(strong)):
                        for k in range(j + 1, len(strong)):
                            a, b, c = strong[i], strong[j], strong[k]
                            scales = [a[2], b[2], c[2]]
                            if max(scales) > min(scales) * 1.45:
                                continue
                            sides = sorted([
                                math.hypot(a[0] - b[0], a[1] - b[1]),
                                math.hypot(b[0] - c[0], b[1] - c[1]),
                                math.hypot(a[0] - c[0], a[1] - c[1]),
                            ])
                            if sides[0] < 18 or sides[2] > 260:
                                continue
                            if abs(sides[0] - sides[1]) > sides[1] * 0.25:
                                continue
                            if abs((sides[2] ** 2) - (sides[0] ** 2 + sides[1] ** 2)) <= 0.30 * (sides[2] ** 2):
                                return True
        return False

    try:
        for ch in (gray, min_rgb, ImageOps.invert(gray), ImageOps.invert(max_rgb)):
            if _has_3_corner_qr(ch):
                return True
    except Exception:
        pass

    return False


async def _apply_qr_mute(bot, chat_id: int, user_id: int, minutes: int = 360) -> bool:
    """Mute member for QR violation (default 360 minutes / 6 hours)."""
    try:
        until = datetime.now(timezone.utc) + timedelta(minutes=minutes)
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until,
        )
        return True
    except Exception:
        logger.debug("QR 360m mute failed", exc_info=True)
        return False





async def _message_has_qr(bot, message) -> bool:
    file_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        if (message.document.file_size or 0) <= 5 * 1024 * 1024:
            file_id = message.document.file_id
    elif message.sticker and not getattr(message.sticker, "is_animated", False) and not getattr(message.sticker, "is_video", False):
        file_id = message.sticker.file_id

    if not file_id:
        return False

    try:
        tg_file = await bot.get_file(file_id)
        raw = bytes(await tg_file.download_as_bytearray())
        return await asyncio.to_thread(_detect_qr_in_bytes, raw)
    except Exception:
        logger.debug("QR download/scan failed", exc_info=True)
        return False


async def _delete_message(message, chat_id: int, user_id: int, reason: str) -> bool:
    try:
        await message.delete()
        return True
    except Exception:
        logger.warning(
            "Anti-spam could not delete %s message in chat %s from user %s",
            reason,
            chat_id,
            user_id,
        )
        return False


async def _apply_antispam_mute(bot, chat_id: int, user_id: int) -> bool:
    from app.handlers.ban_words import _active_mute, _set_active_mute

    try:
        existing_expiry = await _active_mute(chat_id, user_id)
        if existing_expiry is not None:
            return False
    except Exception:
        pass

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=_FLOOD_MUTE_SECONDS)
    try:
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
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
    except Exception:
        logger.warning("Anti-spam mute failed for %s/%s", chat_id, user_id, exc_info=True)
        return False

    try:
        await _set_active_mute(chat_id, user_id, expires_at)
    except Exception:
        pass
    return True



def _styled_mod_btn(label: str, callback_data: str, style: str) -> InlineKeyboardButton:
    try:
        return InlineKeyboardButton(label, callback_data=callback_data, style=style)
    except TypeError:
        return InlineKeyboardButton(label, callback_data=callback_data)


def _mod_action_keyboard(chat_id: int, user_id: int, prefix: str = "qract") -> InlineKeyboardMarkup:
    """Exact Bio-Link Detector 3-button layout: KICK + BAN (red) on row 1, UNMUTE (green) on row 2."""
    return InlineKeyboardMarkup([
        [
            _styled_mod_btn("👢 KICK", f"{prefix}:kick:{chat_id}:{user_id}", "danger"),
            _styled_mod_btn("🔨 BAN", f"{prefix}:ban:{chat_id}:{user_id}", "danger"),
        ],
        [
            _styled_mod_btn("🔊 UNMUTE", f"{prefix}:unmute:{chat_id}:{user_id}", "success"),
        ],
    ])


def _qr_action_keyboard(chat_id: int, user_id: int) -> InlineKeyboardMarkup:
    return _mod_action_keyboard(chat_id, user_id, prefix="qract")


async def qr_action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not (q.data or "").startswith(("qract:", "lnkact:", "fldact:")):
        return
    parts = (q.data or "").split(":")
    if len(parts) != 4:
        return
    _, act, chat_s, user_s = parts
    try:
        chat_id = int(chat_s)
        target_uid = int(user_s)
    except ValueError:
        await q.answer("Invalid action.", show_alert=True)
        return
    clicker = q.from_user
    if not clicker or not await _is_group_admin(context.bot, chat_id, clicker.id):
        await q.answer("🔒 Only group admins or the bot owner can use these actions.", show_alert=True)
        return

    base_txt = (q.message.text_html if q.message and q.message.text_html else "")
    target_name = "Member"
    try:
        cm = await context.bot.get_chat_member(chat_id, target_uid)
        if cm and cm.user and cm.user.full_name:
            target_name = cm.user.full_name
    except Exception:
        pass
    tlink = f'<a href="tg://user?id={target_uid}">{html_escape(target_name)}</a>'

    try:
        if act == "unmute":
            await context.bot.restrict_chat_member(
                chat_id=chat_id,
                user_id=target_uid,
                permissions=ChatPermissions(
                    can_send_messages=True, can_send_audios=True, can_send_documents=True,
                    can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                    can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                    can_add_web_page_previews=True,
                ),
            )
            try:
                from app.handlers.ban_words import _clear_active_mute
                await _clear_active_mute(chat_id, target_uid)
            except Exception:
                pass
            _afp_clear_flood_state(chat_id, target_uid)
            result_line = "🔊 Member unmuted; messaging permission restored."
            announce = f"🔊 {tlink} was unmuted by an admin."
            toast = "🔊 Member unmuted!"
        elif act == "ban":
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_uid)
            result_line = "🔨 Member banned."
            announce = f"🚫 {tlink} was banned by an admin."
            toast = "🔨 Member banned!"
        elif act == "kick":
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_uid)
            await context.bot.unban_chat_member(chat_id=chat_id, user_id=target_uid, only_if_banned=True)
            result_line = "👢 Member kicked from the group."
            announce = f"👢 {tlink} was kicked by an admin."
            toast = "👢 Member kicked!"
        else:
            return

        await q.answer(toast, show_alert=True)
        if q.message:
            await q.message.edit_text(
                f"{base_txt}\n\n<b>Action Result:</b> {html_escape(result_line)}",
                parse_mode="HTML",
                reply_markup=None,
            )
        # ELISHA_ANTISPAM_WHO_DM_V82: ZERO Who button in group -> send Who button privately to Owner DM!
        send_kw = {
            "chat_id": chat_id,
            "text": announce,
            "parse_mode": "HTML",
        }
        tid = getattr(q.message, "message_thread_id", None) if q.message else None
        if tid is not None:
            send_kw["message_thread_id"] = tid
        await context.bot.send_message(**send_kw)
        try:
            from app.handlers.ban_words import _send_owner_mod_who_dm
            _as_gtitle = str(getattr(getattr(q.message, "chat", None), "title", None) or chat_id)
            _src_map = {"qract": "QR Code Blocker", "lnkact": "Link Blocker", "fldact": "Flood Protection"}
            _act_lbl = ("🔓 Unmuted by an admin" if act == "unmute" else ("🚫 Banned by an admin" if act == "ban" else "👢 Kicked by an admin"))
            await _send_owner_mod_who_dm(
                context.bot,
                chat_id=chat_id,
                group_title=_as_gtitle,
                action_label=_act_lbl,
                target_id=target_uid,
                target_name=target_name,
                admin_id=clicker.id,
                source_label=_src_map.get(parts[0], "Anti-Spam alert"),
                thread_id=tid,
            )
        except Exception:
            pass
    except Exception as exc:
        await q.answer(f"❌ Failed: {str(exc)[:120]}", show_alert=True)

async def _send_english_notice(bot, message, user, title: str, reason: str, muted: bool, reply_markup: InlineKeyboardMarkup | None = None, action_line_override: str | None = None) -> None:
    key = (int(message.chat_id), int(user.id), title)
    now = time.monotonic()
    if now - _NOTICE_COOLDOWN.get(key, 0.0) < 15.0:
        return
    _NOTICE_COOLDOWN[key] = now

    name = _afp_clean_first_name(user)
    mention = f'<a href="tg://user?id={user.id}">{name}</a>'
    action_line = action_line_override or (
        "🔇 <b>Action:</b> Message deleted &amp; member muted for 30 minutes."
        if muted
        else "🗑️ <b>Action:</b> Message removed."
    )
    notice = (
        f"🛡️ <b>{html_escape(title)}</b>\n\n"
        f"👤 <b>Member:</b> {mention} (<code>{user.id}</code>)\n"
        f"{action_line}\n"
        f"📌 <b>Reason:</b> {html_escape(reason)}"
    )
    send_kwargs = {
        "chat_id": message.chat_id,
        "text": notice,
        "parse_mode": "HTML",
    }
    if reply_markup is not None:
        send_kwargs["reply_markup"] = reply_markup
    is_topic = bool(getattr(message, "is_topic_message", False))
    thread_id = getattr(message, "message_thread_id", None) if is_topic else None
    if thread_id is not None and int(thread_id) > 1:
        send_kwargs["message_thread_id"] = int(thread_id)
    try:
        await bot.send_message(**send_kwargs)
    except Exception:
        pass


async def handle_group_antispam_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if (
        not message
        or not chat
        or not user
        or chat.type not in ("group", "supergroup")
    ):
        return
    if user.is_bot or user.id in OWNER_IDS:
        return

    # 0ms RAM Lockout Gate: silently sweeps extra burst messages before ANY DB/API call!
    await _afp_fast_precheck(update, context)

    # Fast RAM-cached approved/admin check
    if await _afp_is_privileged(context.bot, chat.id, user.id):
        return

    cfg = await _afp_get_cfg(chat.id)
    text_value = message.text or message.caption or ""

    # 1. Link Restrictions (ELISHA_LINK_TYPES_V100_1)
    if cfg.get("links"):
        entities = list(message.entities or []) + list(message.caption_entities or [])
        from app.services.link_type_rules import check_links_allowed as _check_ltr_v100
        _ltr_blk, _ltr_cat, _ltr_lbl, _ltr_is_scam = _check_ltr_v100(
            chat.id,
            text_value,
            entities,
            scope="chat",
            fallback_scam_re=_SCAM_LINK_RE,
            chat_username=getattr(chat, "username", None),
            chat_invite_link=getattr(chat, "invite_link", None),
            bot_username=getattr(context.bot, "username", None),
        )
        if _ltr_blk:
            await _delete_message(message, chat.id, user.id, f"link:{_ltr_cat}")
            _pun_kind = "scam_link" if _ltr_is_scam else "link"
            _pun = await get_fl_link_punishment(chat.id, _pun_kind)
            if _pun == "mute":
                muted = await _apply_antispam_mute(context.bot, chat.id, user.id)
                _act_line = (
                    "🔇 <b>Action:</b> Message deleted &amp; member muted for 30 minutes."
                    if muted else "🗑️ <b>Action:</b> Message removed."
                )
            else:
                muted, _act_line = await _apply_punishment(context.bot, chat.id, user.id, _pun)
            _title = "Scam Link Blocked" if _ltr_is_scam else "Link Restriction Triggered"
            await _send_english_notice(
                context.bot, message, user, _title,
                f"{_ltr_lbl} is not allowed in this group.",
                muted,
                reply_markup=_mod_action_keyboard(chat.id, user.id, "lnkact"),
                action_line_override=_act_line,
            )
            raise ApplicationHandlerStop

    # 2. QR Code Blocker
    if cfg.get("qr"):
        if await _message_has_qr(context.bot, message):
            await _delete_message(message, chat.id, user.id, "qr_code")
            pun = await get_qr_punishment(chat.id)
            muted = False
            act_txt = "🗑️ <b>Action:</b> Message removed."
            if pun == "mute":
                muted = await _apply_qr_mute(context.bot, chat.id, user.id, minutes=360)
                act_txt = (
                    "🔇 <b>Action:</b> Message deleted &amp; member muted for 360 minutes (6 hours)."
                    if muted
                    else "🗑️ <b>Action:</b> Message removed (mute failed)."
                )
            elif pun == "ban":
                try:
                    await context.bot.ban_chat_member(chat.id, user.id)
                    act_txt = "🔨 <b>Action:</b> Message deleted &amp; member banned."
                except Exception:
                    act_txt = "🗑️ <b>Action:</b> Message removed (ban failed)."
            elif pun == "kick":
                try:
                    await context.bot.ban_chat_member(chat.id, user.id)
                    await context.bot.unban_chat_member(chat.id, user.id, only_if_banned=True)
                    act_txt = "👢 <b>Action:</b> Message deleted &amp; member kicked."
                except Exception:
                    act_txt = "🗑️ <b>Action:</b> Message removed (kick failed)."
            name = _afp_clean_first_name(user)
            mention = f'<a href="tg://user?id={user.id}">{name}</a>'
            qr_text = (
                "🛡️ <b>QR Code Blocker Triggered</b>\n\n"
                f"👤 <b>Member:</b> {mention} (<code>{user.id}</code>)\n"
                f"{act_txt}\n"
                "📌 <b>Reason:</b> Sending images or stickers containing QR codes is not allowed in this group."
            )
            await _afp_send_safe_topic(
                context.bot,
                message,
                qr_text,
                reply_markup=_qr_action_keyboard(chat.id, user.id),
            )
            raise ApplicationHandlerStop

    # 3. Ultra-Fast Advanced Flood Protection Pro (Atomic Dedupe + Burst Sweep + 1st Name Only)
    await _afp_evaluate_flood(update, context, cfg)

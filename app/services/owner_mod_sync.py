from __future__ import annotations

import html
import logging
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity
from telegram.constants import ParseMode

logger = logging.getLogger("elisha.owner_mod_sync")

IST = timezone(timedelta(hours=5, minutes=30))
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SYNC_DB_PATH = DATA_DIR / "owner_phase_sync.db"
QUIZ_DB_PATH = ROOT_DIR / "quiz_bot.db"

DEFAULT_GLOBAL_CONFIG = {
    "global_notify_enabled": "1",
    "duplicate_ai_guard": "1",
    "duplicate_ai_cooldown_sec": "3",
    "sync_whole_mute_with_emergency": "1",
    "auto_delete_prev_quiet_banner": "1",
}


def _utf16_len(s: str) -> int:
    return len((s or "").encode("utf-16-le")) // 2


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(SYNC_DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA busy_timeout=10000")
    return con


def init_sync_db() -> None:
    with _connect() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS global_sync_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS group_notify_prefs (
                chat_id INTEGER PRIMARY KEY,
                master_notify INTEGER NOT NULL DEFAULT 1,
                notify_total_silence INTEGER NOT NULL DEFAULT 1,
                notify_emergency INTEGER NOT NULL DEFAULT 1,
                notify_day_mode INTEGER NOT NULL DEFAULT 1,
                notify_night_mode INTEGER NOT NULL DEFAULT 1,
                notify_whole_mute INTEGER NOT NULL DEFAULT 1,
                updated_ts REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS owner_phase_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                ist_time TEXT NOT NULL,
                owner_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                new_state TEXT NOT NULL,
                notified INTEGER NOT NULL DEFAULT 0,
                detail TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_opa_ts ON owner_phase_audit(ts DESC);
            """
        )
        for k, v in DEFAULT_GLOBAL_CONFIG.items():
            con.execute(
                "INSERT OR IGNORE INTO global_sync_config(key, value) VALUES (?, ?)",
                (k, v),
            )
        con.commit()


def get_global_flag(key: str) -> str:
    init_sync_db()
    with _connect() as con:
        row = con.execute("SELECT value FROM global_sync_config WHERE key=?", (key,)).fetchone()
    if row:
        return str(row["value"])
    return DEFAULT_GLOBAL_CONFIG.get(key, "1")


def get_global_bool(key: str) -> bool:
    return get_global_flag(key).strip().lower() in ("1", "true", "yes", "on")


def set_global_flag(key: str, value: str) -> None:
    init_sync_db()
    with _connect() as con:
        con.execute(
            "INSERT INTO global_sync_config(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        con.commit()


def is_duplicate_ai_guard_enabled() -> bool:
    return get_global_bool("duplicate_ai_guard")


def get_duplicate_ai_cooldown() -> float:
    try:
        return max(1.0, min(15.0, float(get_global_flag("duplicate_ai_cooldown_sec"))))
    except Exception:
        return 3.0


def get_group_notify_prefs(chat_id: int) -> dict[str, bool]:
    init_sync_db()
    with _connect() as con:
        row = con.execute(
            "SELECT * FROM group_notify_prefs WHERE chat_id=?",
            (int(chat_id),),
        ).fetchone()
    if not row:
        return {
            "master_notify": True,
            "notify_total_silence": True,
            "notify_emergency": True,
            "notify_day_mode": True,
            "notify_night_mode": True,
            "notify_whole_mute": True,
        }
    return {
        "master_notify": bool(row["master_notify"]),
        "notify_total_silence": bool(row["notify_total_silence"]),
        "notify_emergency": bool(row["notify_emergency"]),
        "notify_day_mode": bool(row["notify_day_mode"]),
        "notify_night_mode": bool(row["notify_night_mode"]),
        "notify_whole_mute": bool(row["notify_whole_mute"]),
    }


def set_group_notify_pref(chat_id: int, field: str, enabled: bool) -> dict[str, bool]:
    init_sync_db()
    allowed = {
        "master_notify",
        "notify_total_silence",
        "notify_emergency",
        "notify_day_mode",
        "notify_night_mode",
        "notify_whole_mute",
    }
    if field not in allowed:
        return get_group_notify_prefs(chat_id)
    cur = get_group_notify_prefs(chat_id)
    cur[field] = bool(enabled)
    with _connect() as con:
        con.execute(
            """
            INSERT INTO group_notify_prefs(
                chat_id, master_notify, notify_total_silence, notify_emergency,
                notify_day_mode, notify_night_mode, notify_whole_mute, updated_ts
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                master_notify=excluded.master_notify,
                notify_total_silence=excluded.notify_total_silence,
                notify_emergency=excluded.notify_emergency,
                notify_day_mode=excluded.notify_day_mode,
                notify_night_mode=excluded.notify_night_mode,
                notify_whole_mute=excluded.notify_whole_mute,
                updated_ts=excluded.updated_ts
            """,
            (
                int(chat_id),
                int(cur["master_notify"]),
                int(cur["notify_total_silence"]),
                int(cur["notify_emergency"]),
                int(cur["notify_day_mode"]),
                int(cur["notify_night_mode"]),
                int(cur["notify_whole_mute"]),
                time.time(),
            ),
        )
        con.commit()
    return cur


def should_send_group_notification(chat_id: int, kind: str) -> bool:
    if not get_global_bool("global_notify_enabled"):
        return False
    prefs = get_group_notify_prefs(chat_id)
    if not prefs.get("master_notify", True):
        return False
    col_map = {
        "ts": "notify_total_silence",
        "total_silence": "notify_total_silence",
        "em": "notify_emergency",
        "emergency": "notify_emergency",
        "wm": "notify_whole_mute",
        "whole_mute": "notify_whole_mute",
        "cm": "notify_day_mode",
        "day": "notify_day_mode",
        "day_mode": "notify_day_mode",
        "nm": "notify_night_mode",
        "night": "notify_night_mode",
        "night_mode": "notify_night_mode",
    }
    col = col_map.get(kind)
    return bool(prefs.get(col, True)) if col else True


def log_owner_action(
    owner_id: int,
    chat_id: int,
    action: str,
    new_state: str,
    notified: bool,
    detail: str = "",
) -> None:
    init_sync_db()
    now = datetime.now(IST)
    with _connect() as con:
        con.execute(
            """
            INSERT INTO owner_phase_audit(ts, ist_time, owner_id, chat_id, action, new_state, notified, detail)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                time.time(),
                now.strftime("%d %b %I:%M %p"),
                int(owner_id),
                int(chat_id),
                str(action),
                str(new_state),
                1 if notified else 0,
                str(detail or "")[:240],
            ),
        )
        con.execute(
            "DELETE FROM owner_phase_audit WHERE id NOT IN "
            "(SELECT id FROM owner_phase_audit ORDER BY id DESC LIMIT 300)"
        )
        con.commit()


def get_recent_audit_logs(limit: int = 12) -> list[dict[str, Any]]:
    init_sync_db()
    with _connect() as con:
        rows = con.execute(
            "SELECT * FROM owner_phase_audit ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [dict(r) for r in rows]


def _fmt_min(minute: int | None) -> str:
    m = int(minute or 0) % 1440
    h, mn = divmod(m, 60)
    ampm = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{mn:02d} {ampm}"


def _build_quiet_button(cfg: dict[str, Any], mode: str) -> InlineKeyboardMarkup | None:
    prefix = "night" if mode == "night" else "day"
    btn_text = (cfg.get(f"{prefix}_btn_text") or "").strip()
    btn_url = (cfg.get(f"{prefix}_btn_url") or "").strip()
    if not btn_url:
        return None
    label = btn_text or "💬 DOUBTS DISCUSSION"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, url=btn_url)]])


# ============================================================
# EXACT EXISTING GROUP MODERATION ANNOUNCEMENTS
# Matches group_access.py & total_silence_commands.py 1-to-1
# ============================================================

async def send_exact_group_mute_notice(
    bot: Any,
    chat_id: int,
    *,
    enabled: bool,
    actor_user: Any = None,
    actor_name: str | None = None,
    thread_id: int | None = None,
    mute_until: datetime | None = None,
) -> bool:
    """100% exact blockquote + mention card from app/handlers/group_access.py."""
    name = (
        actor_name
        or (getattr(actor_user, "full_name", None) if actor_user is not None else None)
        or "Owner"
    )

    if not enabled:
        mention_prefix = (
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n"
            "🔊 𝓒𝓱𝓪𝓽'𝓼 𝓞𝓹𝓮𝓷 🔊\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n\n"
        )
        quote_text = "🚀 the group is free to speak again~"
        credit_text = "by " + name
        signature_text = "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"

        unmute_text = (
            mention_prefix
            + quote_text + "\n\n"
            + credit_text + "\n\n"
            + signature_text
        )

        quote_offset = _utf16_len(mention_prefix)
        credit_offset = _utf16_len(mention_prefix + quote_text + "\n\n")
        credit_prefix = mention_prefix + quote_text + "\n\nby "
        signature_offset = _utf16_len(mention_prefix + quote_text + "\n\n" + credit_text + "\n\n")

        entities = [
            MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=quote_offset, length=_utf16_len(quote_text)),
            MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=credit_offset, length=_utf16_len(credit_text)),
            MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=signature_offset, length=_utf16_len(signature_text)),
        ]
        if actor_user is not None:
            entities.append(
                MessageEntity(
                    type=MessageEntity.TEXT_MENTION,
                    offset=_utf16_len(credit_prefix),
                    length=_utf16_len(name),
                    user=actor_user,
                )
            )
        try:
            kwargs: dict[str, Any] = {"chat_id": chat_id, "text": unmute_text, "entities": entities}
            if thread_id is not None:
                kwargs["message_thread_id"] = thread_id
            await bot.send_message(**kwargs)
            return True
        except Exception:
            logger.exception("Failed sending exact group unmute notice to %s", chat_id)
            return False

    # Mute ON card (exact from group_access.py)
    header = (
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
        "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
        "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
    )
    quote_text = "Silence has fallen — study mode activated, not a peep till it's over! 🤫✨"
    body = header + quote_text + "\n\n"
    entities = [
        MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=_utf16_len(header), length=_utf16_len(quote_text))
    ]

    if mute_until is not None and mute_until != datetime.max:
        dt_ist = (
            mute_until.astimezone(IST)
            if mute_until.tzinfo is not None
            else mute_until.replace(tzinfo=timezone.utc).astimezone(IST)
        )
        until_str = f"⏰ Until {dt_ist.strftime('%I:%M %p').lstrip('0')} IST"
        entities.append(
            MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=_utf16_len(body), length=_utf16_len(until_str))
        )
        body += until_str + "\n\n"

    credit_text = "by " + name
    credit_offset = _utf16_len(body)
    credit_name_offset = _utf16_len(body + "by ")
    entities.append(
        MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=credit_offset, length=_utf16_len(credit_text))
    )
    if actor_user is not None:
        entities.append(
            MessageEntity(
                type=MessageEntity.TEXT_MENTION,
                offset=credit_name_offset,
                length=_utf16_len(name),
                user=actor_user,
            )
        )
    body += credit_text + "\n\n"

    signature_text = "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    entities.append(
        MessageEntity(type=MessageEntity.BLOCKQUOTE, offset=_utf16_len(body), length=_utf16_len(signature_text))
    )
    body += signature_text

    try:
        kwargs = {"chat_id": chat_id, "text": body, "entities": entities}
        if thread_id is not None:
            kwargs["message_thread_id"] = thread_id
        await bot.send_message(**kwargs)
        return True
    except Exception:
        logger.exception("Failed sending exact group mute notice to %s", chat_id)
        return False


async def send_exact_total_silence_notice(bot: Any, chat_id: int, enabled: bool) -> bool:
    """100% exact announcement + auto-pin from app/handlers/total_silence_commands.py."""
    if enabled:
        announcement = (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🤐 <b>TOTAL SILENCE</b> 🤐\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ The chat is now silent. ❞</blockquote>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "📍 <b>Scope</b>\n"
            "Applies across every topic.\n\n"
            "🧹 Messages from non-exempt members will be removed.\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    else:
        announcement = (
            "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
            "🔊 <b>CHAT REOPENED</b> 🔊\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴄʜᴀᴛ ʀᴇꜱᴛᴏʀᴇᴅ\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<blockquote>❝ The silence is over. ❞</blockquote>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "💬 <b>Chat Restored</b>\n"
            "Everyone can chat again!\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    try:
        sent = await bot.send_message(chat_id=chat_id, text=announcement, parse_mode=ParseMode.HTML)
        if enabled:
            try:
                await bot.pin_chat_message(
                    chat_id=chat_id,
                    message_id=sent.message_id,
                    disable_notification=True,
                )
            except Exception:
                pass
        return True
    except Exception:
        logger.exception("Failed sending exact Total Silence announcement to %s", chat_id)
        return False


async def send_exact_quiet_mode_notice(
    bot: Any,
    chat_id: int,
    mode: str,
    enabled: bool,
    cfg: dict[str, Any],
) -> bool:
    """Sends exact Class Mode (Day) / Night Mode banner + deletes previous ON banner."""
    is_night = mode == "night"
    id_col = "night_notification_message_id" if is_night else "day_notification_message_id"
    prev_msg_id = cfg.get(id_col)

    if prev_msg_id and get_global_bool("auto_delete_prev_quiet_banner"):
        try:
            await bot.delete_message(chat_id=chat_id, message_id=int(prev_msg_id))
        except Exception:
            pass

    if is_night:
        window = f"{_fmt_min(cfg.get('night_start_minute'))} – {_fmt_min(cfg.get('night_end_minute'))}"
        if enabled:
            text = (
                "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
                "🌙 <b>NIGHT MODE · ON</b> 🌙\n"
                "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
                "<blockquote>Night Mode is now active — rest well &amp; stay focused! 🌙✨</blockquote>\n\n"
                f"⏰ <b>Window:</b> <code>{html.escape(window)} IST</code>\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
            kb = _build_quiet_button(cfg, "night")
        else:
            text = (
                "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
                "☀️ <b>NIGHT MODE · OFF</b> ☀️\n"
                "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
                "<blockquote>Good morning! Night Mode is now OFF — chat is open again ✨</blockquote>\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
            kb = None
    else:
        window = f"{_fmt_min(cfg.get('day_start_minute'))} – {_fmt_min(cfg.get('day_end_minute'))}"
        if enabled:
            text = (
                "·˚ ✦ ˚· ☀ ·˚ ✦ ˚·\n"
                "☀️ <b>CLASS MODE · ON</b> ☀️\n"
                "·˚ ✦ ˚· ☀ ·˚ ✦ ˚·\n\n"
                "<blockquote>Class Mode is now active — focus on lectures &amp; revision! 📚✨</blockquote>\n\n"
                f"⏰ <b>Window:</b> <code>{html.escape(window)} IST</code>\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
            kb = _build_quiet_button(cfg, "day")
        else:
            text = (
                "·˚ ✦ ˚· ☀ ·˚ ✦ ˚·\n"
                "🔔 <b>CLASS MODE · OFF</b> 🔔\n"
                "·˚ ✦ ˚· ☀ ·˚ ✦ ˚·\n\n"
                "<blockquote>Class Mode is now OFF — discussion is open again! ✨</blockquote>\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
            kb = None

    try:
        sent = await bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        try:
            from app.services.quiet_mode_service import update_group_quiet_mode
            await update_group_quiet_mode(chat_id, **{id_col: sent.message_id if enabled else None})
        except Exception:
            pass
        return True
    except Exception:
        logger.exception("Failed sending %s banner to %s", mode, chat_id)
        return False


# ============================================================
# SYNCHRONISED EXECUTOR (EXPLICIT SET OR TOGGLE)
# Shared by Group Owner Phrase Commands, /owner, /mod & /dashboard
# ============================================================

async def set_synced_guard(
    kind: str,
    chat_id: int,
    bot: Any,
    *,
    desired_state: bool | None = None,
    owner_id: int = 0,
    actor_user: Any = None,
    thread_id: int | None = None,
    mute_until: datetime | None = None,
) -> dict[str, Any]:
    """
    Sets (if desired_state is True/False) or toggles (if desired_state is None)
    a synced moderation/quiet guard across DB + live caches + exact group announcement.
    """
    init_sync_db()
    notified = False
    already = False
    new_state_label = ""
    summary = "Updated"

    if kind == "ts":
        from app.services.total_silence_service import get_total_silence_state, set_total_silence_state
        cur = bool(await get_total_silence_state(chat_id))
        nxt = (not cur) if desired_state is None else bool(desired_state)
        if desired_state is not None and cur == nxt:
            already = True
        await set_total_silence_state(chat_id, nxt)
        try:
            from app.handlers.total_silence import refresh_total_silence_cache
            await refresh_total_silence_cache(bot)
        except Exception:
            pass
        if not already and should_send_group_notification(chat_id, "ts"):
            notified = await send_exact_total_silence_notice(bot, chat_id, nxt)
        new_state_label = "ON" if nxt else "OFF"
        summary = f"Total Silence: {new_state_label}" + (" (already)" if already else (" (📢 Announced)" if notified else " (🔕 Silent)"))

    elif kind in ("em", "wm"):
        from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute
        _has, enabled, admins_exempt = await get_group_emergency_state(chat_id)
        cur = bool(enabled)
        nxt = (not cur) if desired_state is None else bool(desired_state)
        if desired_state is not None and cur == nxt and mute_until is None:
            already = True

        if nxt:
            act_until = mute_until if mute_until is not None else datetime.max
            try:
                await set_group_emergency_mute(
                    chat_id,
                    enabled=True,
                    mute_until=act_until,
                    muted_by=owner_id or (getattr(actor_user, "id", None)),
                    admins_exempt=admins_exempt,
                )
            except TypeError:
                await set_group_emergency_mute(chat_id, True, admins_exempt=admins_exempt)
        else:
            await set_group_emergency_mute(chat_id, False, admins_exempt=admins_exempt)

        if get_global_bool("sync_whole_mute_with_emergency"):
            try:
                from app.db.session import SessionLocal
                from app.services.group_service import GroupService
                async with SessionLocal() as session:
                    gs = GroupService(session)
                    await gs.set_mute(chat_id, nxt)
            except Exception:
                logger.exception("Whole-group mute sync warning for %s", chat_id)

        try:
            from app.handlers.group_access import refresh_topic_mute_cache, refresh_admin_status_cache
            await refresh_topic_mute_cache()
            await refresh_admin_status_cache(bot, chat_id)
        except Exception:
            pass

        if not already and should_send_group_notification(chat_id, "em"):
            notified = await send_exact_group_mute_notice(
                bot,
                chat_id,
                enabled=nxt,
                actor_user=actor_user,
                thread_id=thread_id,
                mute_until=mute_until,
            )
        new_state_label = "ON" if nxt else "OFF"
        summary = f"Group Mute: {new_state_label}" + (" (already)" if already else (" (📢 Announced)" if notified else " (🔕 Silent)"))

    elif kind == "em_adm":
        from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute
        _has, enabled, admins_exempt = await get_group_emergency_state(chat_id)
        nxt_ex = (not bool(admins_exempt)) if desired_state is None else bool(desired_state)
        await set_group_emergency_mute(chat_id, enabled, admins_exempt=nxt_ex)
        try:
            from app.handlers.group_access import refresh_topic_mute_cache
            await refresh_topic_mute_cache()
        except Exception:
            pass
        new_state_label = "EXEMPT" if nxt_ex else "INCLUDED"
        summary = f"Emergency Admins Exempt: {'ON' if nxt_ex else 'OFF'}"

    elif kind in ("nm", "cm", "nm_adm", "cm_adm"):
        from app.services.quiet_mode_service import (
            get_group_quiet_mode,
            update_group_quiet_mode,
            refresh_quiet_mode_cache,
        )
        cfg = await get_group_quiet_mode(chat_id)
        if kind == "nm":
            cur = bool(cfg.get("night_enabled"))
            nxt = (not cur) if desired_state is None else bool(desired_state)
            if desired_state is not None and cur == nxt:
                already = True
            await update_group_quiet_mode(chat_id, night_enabled=nxt)
            await refresh_quiet_mode_cache()
            try:
                from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
                await refresh_quiet_mode_runtime_cache(bot)
            except Exception:
                pass
            cfg_after = await get_group_quiet_mode(chat_id)
            if not already and should_send_group_notification(chat_id, "nm"):
                notified = await send_exact_quiet_mode_notice(bot, chat_id, "night", nxt, cfg_after)
            new_state_label = "ON" if nxt else "OFF"
            summary = f"Night Mode: {new_state_label}" + (" (already)" if already else (" (📢 Announced)" if notified else " (🔕 Silent)"))

        elif kind == "cm":
            cur = bool(cfg.get("day_enabled"))
            nxt = (not cur) if desired_state is None else bool(desired_state)
            if desired_state is not None and cur == nxt:
                already = True
            await update_group_quiet_mode(chat_id, day_enabled=nxt)
            await refresh_quiet_mode_cache()
            try:
                from app.handlers.nightmode import refresh_quiet_mode_runtime_cache
                await refresh_quiet_mode_runtime_cache(bot)
            except Exception:
                pass
            cfg_after = await get_group_quiet_mode(chat_id)
            if not already and should_send_group_notification(chat_id, "cm"):
                notified = await send_exact_quiet_mode_notice(bot, chat_id, "day", nxt, cfg_after)
            new_state_label = "ON" if nxt else "OFF"
            summary = f"Day/Class Mode: {new_state_label}" + (" (already)" if already else (" (📢 Announced)" if notified else " (🔕 Silent)"))

        elif kind == "nm_adm":
            nxt = (not bool(cfg.get("night_admins_exempt", True))) if desired_state is None else bool(desired_state)
            await update_group_quiet_mode(chat_id, night_admins_exempt=nxt)
            await refresh_quiet_mode_cache()
            new_state_label = "ON" if nxt else "OFF"
            summary = f"Night Admins Exempt: {new_state_label}"

        elif kind == "cm_adm":
            nxt = (not bool(cfg.get("day_admins_exempt", True))) if desired_state is None else bool(desired_state)
            await update_group_quiet_mode(chat_id, day_admins_exempt=nxt)
            await refresh_quiet_mode_cache()
            new_state_label = "ON" if nxt else "OFF"
            summary = f"Day Admins Exempt: {new_state_label}"

    elif kind == "aq":
        from app.services.autoquiz_daily import get_config as aq_get_config, update_group_config
        root = await aq_get_config()
        g = (root.get("groups") or {}).get(str(chat_id))
        if g:
            nxt = (not bool(g.get("enabled"))) if desired_state is None else bool(desired_state)
            await update_group_config(chat_id, enabled=nxt)
            new_state_label = "ON" if nxt else "OFF"
            summary = f"AutoQuiz: {new_state_label}"

    log_owner_action(owner_id, chat_id, kind, new_state_label or "OK", notified, summary)
    return {
        "ok": True,
        "already": already,
        "summary": summary,
        "notified": notified,
        "state": new_state_label,
    }


async def toggle_synced_guard(
    kind: str,
    chat_id: int,
    bot: Any,
    owner_id: int = 0,
    actor_user: Any = None,
    thread_id: int | None = None,
) -> dict[str, Any]:
    return await set_synced_guard(
        kind,
        chat_id,
        bot,
        desired_state=None,
        owner_id=owner_id,
        actor_user=actor_user,
        thread_id=thread_id,
    )

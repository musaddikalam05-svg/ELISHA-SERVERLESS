"""app/handlers/info.py — ELISHA Executive Forensic /info Intelligence & Owner Control Suite (v3).

Upgrades in v3:
  - Clean 2-column executive button matrix (zero text truncation on mobile screens).
  - Timed CHUP Mute menu (10m / 30m / 1h / 6h / 24h / Permanent) 100% synced with `elisha_chup_locks`
    DB, in-memory `_LOCKED` cache, and auto-unmute expiry watcher.
  - 1-tap Kick Member & Approve/Whitelist Member toggles.
  - Live Telegram Permissions Matrix (10 individual toggles + Restore All / Read-Only Lock).
  - Deep Multi-DB Forensic Analytics (Telegram API + quiz_bot.db + sangmata.db + dm_forensic_archive.db).
  - Strictly Owner-only command & callbacks; 100% professional English throughout.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import html
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from telegram import (
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.handlers.member_info_plus import (
    ensure_plus_tables,
    get_member_snapshot,
    member_info_plus_callback,
    remember_info_card,
)
from app.handlers.warnings import (
    _ensure_warning_table,
    _get_warning_count,
)
from app.models.group_personal_mute import GroupPersonalMute
from app.models.group_welcome_history import GroupWelcomeHistory
from app.services.telethon_resolver import resolve_telegram_username

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "quiz_bot.db"
SANGMATA_DB = ROOT / "sangmata.db"
DM_ARCHIVE_DB = ROOT / "data" / "dm_forensic_archive.db"
ANNOUNCEMENT_DB = ROOT / "info_announcements.db"
IST = ZoneInfo("Asia/Kolkata")
HTML = ParseMode.HTML

OWNER_IDS = _elisha_get_owner_ids()

ACTIVE_STATUSES = {"member", "administrator", "creator", "restricted"}

STATUS_LABELS = {
    "creator": "Group Creator",
    "administrator": "Administrator",
    "member": "Member",
    "restricted": "Restricted",
    "left": "Left Group",
    "kicked": "Banned",
}

_MUTE_PRESETS: dict[str, tuple[int | None, str]] = {
    "10m": (600, "10 Minutes"),
    "30m": (1800, "30 Minutes"),
    "1h": (3600, "1 Hour"),
    "6h": (21600, "6 Hours"),
    "24h": (86400, "24 Hours"),
    "perm": (None, "Permanent"),
}

_PERM_TOGGLES: tuple[tuple[str, str], ...] = (
    ("can_send_messages", "Send Messages"),
    ("can_send_photos", "Send Photos"),
    ("can_send_videos", "Send Videos"),
    ("can_send_documents", "Send Documents"),
    ("can_send_other_messages", "Stickers & GIFs"),
    ("can_send_polls", "Send Polls"),
    ("can_add_web_page_previews", "Link Previews"),
    ("can_invite_users", "Invite Users"),
    ("can_pin_messages", "Pin Messages"),
    ("can_manage_topics", "Manage Topics"),
)

_ADMIN_RIGHTS: tuple[tuple[str, str], ...] = (
    ("can_manage_chat", "Manage Chat"),
    ("can_delete_messages", "Delete Messages"),
    ("can_restrict_members", "Restrict & Ban Members"),
    ("can_promote_members", "Promote Admins"),
    ("can_change_info", "Change Group Info"),
    ("can_invite_users", "Invite Users"),
    ("can_pin_messages", "Pin Messages"),
    ("can_manage_topics", "Manage Forum Topics"),
    ("can_manage_video_chats", "Manage Video Chats"),
    ("is_anonymous", "Anonymous Admin"),
)


def _is_owner(user_id: int | None) -> bool:
    return user_id is not None and int(user_id) in OWNER_IDS


def _display_name(user) -> str:
    if user is None:
        return "Unknown"
    first = (getattr(user, "first_name", None) or "").strip()
    last = (getattr(user, "last_name", None) or "").strip()
    return f"{first} {last}".strip() or getattr(user, "username", None) or "Unknown"


def _format_timestamp(value) -> str:
    if value is None or value == "":
        return "Not recorded"
    try:
        if isinstance(value, datetime):
            dt = value
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(IST)
        elif isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(float(value), tz=IST)
        else:
            s = str(value).strip()
            if re.fullmatch(r"\d+(?:\.\d+)?", s):
                dt = datetime.fromtimestamp(float(s), tz=IST)
            else:
                s_iso = s.replace("Z", "+00:00").replace(" ", "T")
                dt = datetime.fromisoformat(s_iso)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                dt = dt.astimezone(IST)
        return f"{dt:%d %b %Y, %I:%M %p IST}".replace(", 0", ", ")
    except Exception:
        return str(value)[:32]


def _styled_btn(
    text: str,
    callback_data: str,
    style: str | None = None,
    use_styles: bool = True,
) -> InlineKeyboardButton:
    if use_styles and style:
        return InlineKeyboardButton(text, callback_data=callback_data, api_kwargs={"style": style})
    return InlineKeyboardButton(text, callback_data=callback_data)


# ==============================================================================
# MULTI-DATABASE FORENSIC INTELLIGENCE COLLECTOR
# ==============================================================================
def _get_sangmata_profile(user_id: int) -> dict[str, Any]:
    if not SANGMATA_DB.exists():
        return {}
    try:
        with sqlite3.connect(f"file:{SANGMATA_DB}?mode=ro", uri=True, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT first_name, last_name, username FROM sangmata_users WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
            return dict(row) if row else {}
    except (sqlite3.Error, OSError):
        return {}


def _get_sangmata_history(user_id: int, change_type: str, limit: int = 5) -> list[dict[str, Any]]:
    if not SANGMATA_DB.exists():
        return []
    try:
        with sqlite3.connect(f"file:{SANGMATA_DB}?mode=ro", uri=True, timeout=5) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT old_value, new_value, created_at
                FROM sangmata_history
                WHERE user_id = ? AND change_type = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (int(user_id), change_type, int(limit)),
            ).fetchall()
            return [dict(row) for row in rows]
    except (sqlite3.Error, OSError):
        return []


def _history_lines(user_id: int, change_type: str, limit: int = 4) -> str:
    rows = _get_sangmata_history(user_id, change_type, limit=limit)
    if not rows:
        return "• No recorded changes"
    lines = []
    for row in rows:
        old = html.escape(str(row.get("old_value") or "None")[:64])
        new = html.escape(str(row.get("new_value") or "None")[:64])
        when = html.escape(_format_timestamp(row.get("created_at")))
        lines.append(f"• <code>{when}</code>: {old} → {new}")
    return "\n".join(lines)


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return set()


def _collect_local_forensics_sync(chat_id: int, user_id: int) -> dict[str, Any]:
    cid, uid = int(chat_id), int(user_id)
    intel: dict[str, Any] = {
        "chup_active": False,
        "chup_locked_by": None,
        "chup_locked_at": None,
        "chup_expires_at": None,
        "personal_mute_active": False,
        "spam_restricted": False,
        "topic_mutes": 0,
        "approved_member": False,
        "bonus_points": 0,
        "quiz_attempts": 0,
        "quiz_correct": 0,
        "study_registered": False,
        "study_minutes": 0,
        "study_logs": 0,
        "dm_messages": 0,
    }

    if DB_PATH.exists():
        try:
            with sqlite3.connect(str(DB_PATH), timeout=5) as conn:
                conn.row_factory = sqlite3.Row
                tables = {
                    r[0]
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                }

                if "elisha_chup_locks" in tables:
                    cols = _table_columns(conn, "elisha_chup_locks")
                    sel_cols = [c for c in ("locked_by", "locked_at", "expires_at") if c in cols]
                    if sel_cols:
                        row = conn.execute(
                            f"SELECT {', '.join(sel_cols)} FROM elisha_chup_locks WHERE chat_id = ? AND user_id = ? LIMIT 1",
                            (cid, uid),
                        ).fetchone()
                        if row:
                            exp_raw = row["expires_at"] if "expires_at" in sel_cols else None
                            expired = False
                            if exp_raw:
                                try:
                                    edt = datetime.fromisoformat(str(exp_raw).replace("Z", "+00:00"))
                                    if edt.tzinfo is None:
                                        edt = edt.replace(tzinfo=timezone.utc)
                                    if edt <= datetime.now(timezone.utc):
                                        expired = True
                                except Exception:
                                    pass
                            if not expired:
                                intel["chup_active"] = True
                                intel["chup_locked_by"] = row["locked_by"] if "locked_by" in sel_cols else None
                                intel["chup_locked_at"] = row["locked_at"] if "locked_at" in sel_cols else None
                                intel["chup_expires_at"] = exp_raw

                if "group_personal_mutes" in tables:
                    cols = _table_columns(conn, "group_personal_mutes")
                    if {"chat_id", "user_id"} <= cols:
                        row = conn.execute(
                            "SELECT 1 FROM group_personal_mutes WHERE chat_id = ? AND user_id = ? LIMIT 1",
                            (cid, uid),
                        ).fetchone()
                        intel["personal_mute_active"] = bool(row)

                if "group_spam_restrictions" in tables:
                    cols = _table_columns(conn, "group_spam_restrictions")
                    if {"chat_id", "user_id"} <= cols:
                        row = conn.execute(
                            "SELECT 1 FROM group_spam_restrictions WHERE chat_id = ? AND user_id = ? LIMIT 1",
                            (cid, uid),
                        ).fetchone()
                        intel["spam_restricted"] = bool(row)

                if "group_topic_mutes" in tables:
                    cols = _table_columns(conn, "group_topic_mutes")
                    ccol = "chat_id" if "chat_id" in cols else ("group_id" if "group_id" in cols else None)
                    if ccol and "user_id" in cols:
                        row = conn.execute(
                            f"SELECT COUNT(*) FROM group_topic_mutes WHERE {ccol} = ? AND user_id = ?",
                            (cid, uid),
                        ).fetchone()
                        intel["topic_mutes"] = int(row[0] or 0) if row else 0

                if "approved_group_members" in tables:
                    cols = _table_columns(conn, "approved_group_members")
                    ccol = "chat_id" if "chat_id" in cols else ("group_id" if "group_id" in cols else None)
                    if ccol and "user_id" in cols:
                        row = conn.execute(
                            f"SELECT 1 FROM approved_group_members WHERE {ccol} = ? AND user_id = ? LIMIT 1",
                            (cid, uid),
                        ).fetchone()
                        intel["approved_member"] = bool(row)

                if "bonus_points" in tables:
                    cols = _table_columns(conn, "bonus_points")
                    pcol = next((c for c in ("points", "balance", "total_points") if c in cols), None)
                    if pcol and "user_id" in cols:
                        if "chat_id" in cols:
                            row = conn.execute(
                                f"SELECT COALESCE(SUM({pcol}), 0) FROM bonus_points WHERE chat_id = ? AND user_id = ?",
                                (cid, uid),
                            ).fetchone()
                        elif "group_id" in cols:
                            row = conn.execute(
                                f"SELECT COALESCE(SUM({pcol}), 0) FROM bonus_points WHERE group_id = ? AND user_id = ?",
                                (cid, uid),
                            ).fetchone()
                        else:
                            row = conn.execute(
                                f"SELECT COALESCE(SUM({pcol}), 0) FROM bonus_points WHERE user_id = ?",
                                (uid,),
                            ).fetchone()
                        if row:
                            intel["bonus_points"] = int(row[0] or 0)

                total_q = 0
                correct_q = 0
                for qtbl in ("question_responses", "drip_poll_answers", "all_day_quiz_answers"):
                    if qtbl not in tables:
                        continue
                    cols = _table_columns(conn, qtbl)
                    if "user_id" not in cols:
                        continue
                    if "is_correct" in cols:
                        row = conn.execute(
                            f"SELECT COUNT(*), COALESCE(SUM(CASE WHEN is_correct THEN 1 ELSE 0 END), 0) FROM {qtbl} WHERE user_id = ?",
                            (uid,),
                        ).fetchone()
                        if row:
                            total_q += int(row[0] or 0)
                            correct_q += int(row[1] or 0)
                    else:
                        row = conn.execute(f"SELECT COUNT(*) FROM {qtbl} WHERE user_id = ?", (uid,)).fetchone()
                        if row:
                            total_q += int(row[0] or 0)
                intel["quiz_attempts"] = total_q
                intel["quiz_correct"] = correct_q

                if "tracker_users" in tables and "user_id" in _table_columns(conn, "tracker_users"):
                    row = conn.execute("SELECT 1 FROM tracker_users WHERE user_id = ? LIMIT 1", (uid,)).fetchone()
                    intel["study_registered"] = bool(row)
                if "tracker_logs" in tables:
                    cols = _table_columns(conn, "tracker_logs")
                    mcol = next((c for c in ("minutes", "study_minutes", "duration_minutes") if c in cols), None)
                    if mcol and "user_id" in cols:
                        row = conn.execute(
                            f"SELECT COUNT(*), COALESCE(SUM({mcol}), 0) FROM tracker_logs WHERE user_id = ?",
                            (uid,),
                        ).fetchone()
                        if row:
                            intel["study_logs"] = int(row[0] or 0)
                            intel["study_minutes"] = int(row[1] or 0)
        except Exception as exc:
            print(f"INFO forensics warning: {type(exc).__name__}: {exc}", flush=True)

    if DM_ARCHIVE_DB.exists():
        try:
            with sqlite3.connect(f"file:{DM_ARCHIVE_DB}?mode=ro", uri=True, timeout=3) as conn:
                row = conn.execute("SELECT COUNT(*) FROM dm_messages WHERE user_id = ?", (uid,)).fetchone()
                if row:
                    intel["dm_messages"] = int(row[0] or 0)
        except Exception:
            pass

    return intel


def _toggle_approved_member_sync(chat_id: int, user_id: int, actor_id: int) -> bool:
    """Toggle member approval/whitelist in `approved_group_members`. Returns new approved state."""
    cid, uid = int(chat_id), int(user_id)
    with sqlite3.connect(str(DB_PATH), timeout=5) as conn:
        cols = _table_columns(conn, "approved_group_members")
        if not cols:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approved_group_members (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    approved_by INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            cols = {"chat_id", "user_id", "approved_by", "created_at"}
        ccol = "chat_id" if "chat_id" in cols else "group_id"
        row = conn.execute(
            f"SELECT 1 FROM approved_group_members WHERE {ccol} = ? AND user_id = ? LIMIT 1",
            (cid, uid),
        ).fetchone()
        if row:
            conn.execute(
                f"DELETE FROM approved_group_members WHERE {ccol} = ? AND user_id = ?",
                (cid, uid),
            )
            return False
        ins_cols = [ccol, "user_id"]
        ins_vals: list[Any] = [cid, uid]
        if "approved_by" in cols:
            ins_cols.append("approved_by")
            ins_vals.append(int(actor_id))
        ph = ", ".join("?" for _ in ins_cols)
        conn.execute(
            f"INSERT OR IGNORE INTO approved_group_members ({', '.join(ins_cols)}) VALUES ({ph})",
            tuple(ins_vals),
        )
        return True


# ==============================================================================
# ORIGINAL /chup LOCK SYNCHRONIZATION
# ==============================================================================
async def _is_chup_locked(chat_id: int, user_id: int) -> bool:
    try:
        from app.handlers import chup_lock as cl
        await cl._ensure_cache()
        if (int(chat_id), int(user_id)) in cl._LOCKED:
            return True
    except Exception:
        pass
    intel = await asyncio.to_thread(_collect_local_forensics_sync, chat_id, user_id)
    return bool(intel["chup_active"])


async def _apply_chup_mute(
    application,
    chat_id: int,
    target_id: int,
    actor_id: int,
    *,
    duration_seconds: int | None = None,
    thread_id: int | None = None,
    target_name: str = "",
) -> datetime | None:
    from app.handlers import chup_lock as cl
    exp_dt = await cl._set_chup_lock(
        int(chat_id),
        int(target_id),
        int(actor_id),
        duration_seconds=duration_seconds,
        thread_id=thread_id,
        target_name=target_name,
    )
    if application is not None:
        with contextlib.suppress(Exception):
            cl._ensure_expiry_watcher(application)
    return exp_dt


async def _release_chup_mute(chat_id: int, target_id: int) -> bool:
    had_lock = await _is_chup_locked(chat_id, target_id)
    from app.handlers import chup_lock as cl
    await cl._clear_chup_lock(int(chat_id), int(target_id))

    removed_legacy = False
    try:
        async with SessionLocal() as session:
            mute_row = await session.get(
                GroupPersonalMute,
                {"chat_id": int(chat_id), "user_id": int(target_id)},
            )
            if mute_row is not None and not getattr(mute_row, "native_lock", False):
                from app.handlers.personal_mute import _remove_mute
                removed_legacy = bool(await _remove_mute(int(chat_id), int(target_id)))
    except Exception:
        pass
    return bool(had_lock or removed_legacy)


async def _add_one_warning(chat_id: int, target_id: int, actor_id: int) -> int:
    await _ensure_warning_table()
    def _inc_sync() -> None:
        with sqlite3.connect(str(DB_PATH), timeout=5) as conn:
            cols = _table_columns(conn, "group_warnings")
            ccol = "chat_id" if "chat_id" in cols else "group_id"
            if "count" in cols or "warning_count" in cols:
                wcol = "count" if "count" in cols else "warning_count"
                row = conn.execute(
                    f"SELECT {wcol} FROM group_warnings WHERE {ccol} = ? AND user_id = ? LIMIT 1",
                    (int(chat_id), int(target_id)),
                ).fetchone()
                if row:
                    conn.execute(
                        f"UPDATE group_warnings SET {wcol} = {wcol} + 1 WHERE {ccol} = ? AND user_id = ?",
                        (int(chat_id), int(target_id)),
                    )
                else:
                    conn.execute(
                        f"INSERT INTO group_warnings ({ccol}, user_id, {wcol}) VALUES (?, ?, 1)",
                        (int(chat_id), int(target_id)),
                    )
            else:
                insert_cols = [ccol, "user_id"]
                insert_vals: list[Any] = [int(chat_id), int(target_id)]
                if "warned_by" in cols:
                    insert_cols.append("warned_by")
                    insert_vals.append(int(actor_id))
                elif "admin_id" in cols:
                    insert_cols.append("admin_id")
                    insert_vals.append(int(actor_id))
                if "reason" in cols:
                    insert_cols.append("reason")
                    insert_vals.append("Warned via /info control panel")
                ph = ", ".join("?" for _ in insert_cols)
                conn.execute(
                    f"INSERT INTO group_warnings ({', '.join(insert_cols)}) VALUES ({ph})",
                    tuple(insert_vals),
                )
    await asyncio.to_thread(_inc_sync)
    return int(await _get_warning_count(chat_id, target_id))


async def _clear_all_warnings(chat_id: int, target_id: int) -> None:
    await _ensure_warning_table()
    def _clr_sync() -> None:
        with sqlite3.connect(str(DB_PATH), timeout=5) as conn:
            cols = _table_columns(conn, "group_warnings")
            ccol = "chat_id" if "chat_id" in cols else "group_id"
            conn.execute(
                f"DELETE FROM group_warnings WHERE {ccol} = ? AND user_id = ?",
                (int(chat_id), int(target_id)),
            )
    await asyncio.to_thread(_clr_sync)


# ==============================================================================
# TARGET RESOLVER & PERMISSION HELPERS
# ==============================================================================
async def _resolve_info_target(message, context):
    args = list(context.args or [])
    if args:
        value = args[0].strip()
        if re.fullmatch(r"\d{1,20}", value):
            from telegram import User
            return User(id=int(value), first_name="Unknown", is_bot=False)
        if re.fullmatch(r"@[A-Za-z0-9_]{5,32}", value):
            username = value[1:]
            if SANGMATA_DB.exists():
                try:
                    with sqlite3.connect(f"file:{SANGMATA_DB}?mode=ro", uri=True, timeout=5) as conn:
                        row = conn.execute(
                            "SELECT user_id, first_name, last_name, username FROM sangmata_users WHERE lower(username) = lower(?) LIMIT 1",
                            (username,),
                        ).fetchone()
                    if row:
                        from telegram import User
                        return User(id=int(row[0]), first_name=row[1] or "Unknown", last_name=row[2], username=row[3], is_bot=False)
                except (sqlite3.Error, OSError):
                    pass
            try:
                resolved = await resolve_telegram_username(username)
                if resolved and getattr(resolved, "id", None):
                    return resolved
            except Exception:
                pass

    for entity in message.entities or []:
        if entity.type == "text_mention" and entity.user:
            return entity.user

    reply = message.reply_to_message
    if reply and reply.from_user:
        return reply.from_user
    return None


async def _get_member_status(bot, chat_id: int, user_id: int):
    try:
        return await bot.get_chat_member(chat_id, user_id)
    except Exception:
        return None


async def _bot_has_permission(bot, chat_id: int, permission: str) -> bool:
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(chat_id, me.id)
        if member.status == "creator":
            return True
        if member.status != "administrator":
            return False
        return bool(getattr(member, permission, False))
    except Exception:
        return False


def _save_mute_announcement_id(chat_id: int, user_id: int, message_id: int) -> None:
    try:
        with sqlite3.connect(str(ANNOUNCEMENT_DB), timeout=5) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS mute_announcement_ids (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
            conn.execute(
                """
                INSERT INTO mute_announcement_ids (chat_id, user_id, message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET message_id = excluded.message_id
                """,
                (int(chat_id), int(user_id), int(message_id)),
            )
    except Exception:
        pass


def _pop_mute_announcement_id(chat_id: int, user_id: int) -> int | None:
    try:
        if not ANNOUNCEMENT_DB.exists():
            return None
        with sqlite3.connect(str(ANNOUNCEMENT_DB), timeout=5) as conn:
            row = conn.execute(
                "SELECT message_id FROM mute_announcement_ids WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            ).fetchone()
            if row:
                conn.execute(
                    "DELETE FROM mute_announcement_ids WHERE chat_id = ? AND user_id = ?",
                    (int(chat_id), int(user_id)),
                )
                return int(row[0])
    except Exception:
        pass
    return None


# ==============================================================================
# CLEAN 2-COLUMN EXECUTIVE KEYBOARD (ZERO MOBILE TRUNCATION)
# ==============================================================================
def _build_main_keyboard(
    chat_id: int,
    target_id: int,
    *,
    is_muted: bool,
    is_banned: bool,
    is_approved: bool,
    use_styles: bool = True,
) -> InlineKeyboardMarkup:
    mute_btn = _styled_btn(
        "🔊 Unmute" if is_muted else "🔇 Mute (Chup)",
        f"info:{'unmute' if is_muted else 'mute'}:{chat_id}:{target_id}",
        style="success" if is_muted else "primary",
        use_styles=use_styles,
    )
    timed_btn = _styled_btn(
        "⏱️ Timed Mute",
        f"info:mutemenu:{chat_id}:{target_id}",
        style="primary",
        use_styles=use_styles,
    )
    ban_btn = _styled_btn(
        "✅ Unban" if is_banned else "🚫 Ban",
        f"info:{'unban' if is_banned else 'ban'}:{chat_id}:{target_id}",
        style="success" if is_banned else "danger",
        use_styles=use_styles,
    )
    kick_btn = _styled_btn(
        "👢 Kick",
        f"info:kick:{chat_id}:{target_id}",
        style="danger",
        use_styles=use_styles,
    )
    return InlineKeyboardMarkup([
        [mute_btn, timed_btn],
        [ban_btn, kick_btn],
        [
            _styled_btn("⚡ Permissions", f"info:perms:{chat_id}:{target_id}", style="primary", use_styles=use_styles),
            _styled_btn(
                "✅ Approved" if is_approved else "🛡️ Approve",
                f"info:approve:{chat_id}:{target_id}",
                style="success" if is_approved else None,
                use_styles=use_styles,
            ),
        ],
        [
            _styled_btn("⚠️ Warn +1", f"info:warn:{chat_id}:{target_id}", use_styles=use_styles),
            _styled_btn("🧹 Clear Warns", f"info:clearwarns:{chat_id}:{target_id}", use_styles=use_styles),
        ],
        [
            _styled_btn("📊 Deep Intel", f"info:deep:{chat_id}:{target_id}", use_styles=use_styles),
            _styled_btn("🏷️ Custom Role", f"mplus:role:{chat_id}:{target_id}", use_styles=use_styles),
        ],
        [
            _styled_btn("🔄 Refresh Live Profile", f"info:refresh:{chat_id}:{target_id}", style="primary", use_styles=use_styles),
        ],
    ])


async def _build_full_info_card(
    bot,
    chat_id: int,
    target_id: int,
    fallback_user=None,
    *,
    use_styles: bool = True,
) -> tuple[str, InlineKeyboardMarkup]:
    def _load_sync_bundle():
        try:
            ensure_plus_tables()
            snap = get_member_snapshot(chat_id, target_id)
        except Exception:
            snap = {"role": None, "message_count": 0, "first_seen_at": None, "last_active_at": None}
        prof = _get_sangmata_profile(target_id)
        intel = _collect_local_forensics_sync(chat_id, target_id)
        name_hist = _history_lines(target_id, "name", limit=4)
        user_hist = _history_lines(target_id, "username", limit=4)
        return snap, prof, intel, name_hist, user_hist

    snapshot, profile, intel, name_hist, user_hist = await asyncio.to_thread(_load_sync_bundle)

    member = await _get_member_status(bot, chat_id, target_id)
    if member is not None:
        raw_status = str(getattr(member, "status", "unknown"))
        status_label = STATUS_LABELS.get(raw_status, raw_status.title())
        current_user = member.user
    else:
        raw_status = "unknown"
        status_label = "Not Found in Group"
        current_user = fallback_user

    is_chup_locked = bool(intel["chup_active"])
    try:
        from app.handlers import chup_lock as cl
        await cl._ensure_cache()
        if (int(chat_id), int(target_id)) in cl._LOCKED:
            is_chup_locked = True
    except Exception:
        pass

    bio_text = ""
    try:
        u_chat = await bot.get_chat(target_id)
        bio_text = (getattr(u_chat, "bio", None) or "").strip()
    except Exception:
        pass

    photo_count: int | None = None
    try:
        photos = await bot.get_user_profile_photos(target_id, limit=1)
        if photos is not None:
            photo_count = int(getattr(photos, "total_count", 0))
    except Exception:
        pass

    try:
        await _ensure_warning_table()
        warning_count = await _get_warning_count(chat_id, target_id)
    except Exception:
        warning_count = None

    joined_at = None
    left_count = 0
    try:
        async with SessionLocal() as session:
            result = await session.execute(
                select(GroupWelcomeHistory)
                .where(
                    GroupWelcomeHistory.group_id == chat_id,
                    GroupWelcomeHistory.user_id == target_id,
                )
                .order_by(GroupWelcomeHistory.id.desc())
                .limit(1)
            )
            h_row = result.scalars().first()
            if h_row is not None:
                joined_at = h_row.last_joined_at
                left_count = int(h_row.leave_count or 0)
    except Exception:
        pass

    name = _display_name(current_user)
    if name == "Unknown":
        name = f"{profile.get('first_name') or ''} {profile.get('last_name') or ''}".strip() or "Unknown"
    username = getattr(current_user, "username", None) or profile.get("username")
    is_bot = bool(getattr(current_user, "is_bot", False))
    is_premium = bool(getattr(current_user, "is_premium", False))
    lang_code = getattr(current_user, "language_code", None)

    safe_name = html.escape(str(name))
    safe_username = f"@{html.escape(str(username))}" if username else "Not set"
    acct_type = "Bot Account" if is_bot else ("Telegram Premium ⭐" if is_premium else "Standard User")

    if raw_status in ("administrator", "creator"):
        ct = str(getattr(member, "custom_title", None) or "").strip()
        tag_line = f"🛡️ <b>Admin Title:</b> <code>{html.escape(ct) if ct else 'Not set'}</code>"
        if getattr(member, "is_anonymous", False):
            tag_line += " · <i>Anonymous</i>"
    else:
        tag_line = f"🏷️ <b>Member Tag:</b> <code>#id{target_id}</code>"

    if is_chup_locked:
        if intel.get("chup_expires_at"):
            chup_badge = f"🔇 Active (Until {_format_timestamp(intel['chup_expires_at'])})"
        else:
            chup_badge = "🔇 Active (Permanent)"
    elif intel["personal_mute_active"]:
        chup_badge = "🔇 Personal Mute Active"
    else:
        chup_badge = "🟢 Clear (Can Chat)"

    if raw_status == "creator":
        perm_summary = "Full Group Ownership (All Rights)"
    elif raw_status == "administrator" and member is not None:
        granted = [lbl for fld, lbl in _ADMIN_RIGHTS if bool(getattr(member, fld, False))]
        perm_summary = f"{len(granted)} Admin Rights Active"
    elif raw_status == "restricted" and member is not None:
        allowed = sum(1 for fld, _ in _PERM_TOGGLES if getattr(member, fld, False) is True)
        perm_summary = f"Restricted ({allowed}/{len(_PERM_TOGGLES)} rights enabled)"
    elif raw_status == "member":
        perm_summary = "Default Group Permissions"
    else:
        perm_summary = status_label

    q_att = intel["quiz_attempts"]
    q_cor = intel["quiz_correct"]
    q_acc = f"{round((q_cor / q_att) * 100)}%" if q_att > 0 else "—"
    study_h, study_m = divmod(int(intel["study_minutes"]), 60)
    study_str = f"{study_h}h {study_m:02d}m ({intel['study_logs']} logs)" if intel["study_registered"] or intel["study_logs"] else "Not registered"
    warn_str = "Unavailable" if warning_count is None else f"{warning_count}/5"

    lines: list[str] = [
        "╭━━━ 🛡️ <b>ELISHA USER INTELLIGENCE</b> ━━━╮",
        "",
        f"🆔 <b>User ID:</b> <code>{target_id}</code>",
        f'👤 <b>Name:</b> <b><a href="tg://user?id={target_id}">{safe_name}</a></b>',
        f"🔖 <b>Username:</b> {safe_username}",
        tag_line,
        f"💎 <b>Account:</b> {acct_type}" + (f" · <code>{html.escape(str(lang_code).upper())}</code>" if lang_code else "")
        + (f" · 🖼️ {photo_count} photo(s)" if photo_count is not None else ""),
    ]
    if bio_text:
        lines.append(f"💬 <b>Bio:</b> <i>{html.escape(bio_text[:140])}{'…' if len(bio_text) > 140 else ''}</i>")

    lines.extend([
        "",
        "<blockquote>"
        f"📌 <b>Group Status:</b> <b>{html.escape(status_label)}</b>"
        + (" · ✅ <b>Approved</b>" if intel["approved_member"] else "")
        + "\n"
        f"🔇 <b>Chup / Mute:</b> <b>{html.escape(chup_badge)}</b>\n"
        f"🔐 <b>Permissions:</b> <code>{html.escape(perm_summary)}</code>\n"
        f"⚠️ <b>Warnings:</b> <b>{warn_str}</b>"
        + (f" · 🧵 Topic Mutes: <code>{intel['topic_mutes']}</code>" if intel["topic_mutes"] else "")
        + (" · 🚫 Spam Restricted" if intel["spam_restricted"] else "")
        + "\n"
        f"🏷️ <b>Custom Role:</b> <code>{html.escape(snapshot['role'] or 'None assigned')}</code>"
        "</blockquote>",
        "",
        "📊 <b>ACTIVITY &amp; STUDY PROFILE</b>",
        "<blockquote>"
        f"⤵️ <b>Last Joined:</b> <code>{html.escape(_format_timestamp(joined_at))}</code>\n"
        f"🚪 <b>Leaves Recorded:</b> <code>{left_count}</code> · 💬 <b>Messages:</b> <code>{snapshot['message_count']}</code>\n"
        f"🕒 <b>Last Active:</b> <code>{html.escape(_format_timestamp(snapshot['last_active_at']))}</code>\n"
        f"🎯 <b>Quizzes:</b> <code>{q_att}</code> (Accuracy: <code>{q_acc}</code>) · ⭐ <b>Points:</b> <code>{intel['bonus_points']}</code>\n"
        f"📈 <b>Study Tracker:</b> <code>{html.escape(study_str)}</code>"
        + (f" · 📩 <b>DM Archive:</b> <code>{intel['dm_messages']}</code>" if intel["dm_messages"] else "")
        + "</blockquote>",
        "",
        "📝 <b>IDENTITY HISTORY</b>",
        "<blockquote expandable>"
        f"<b>Name Changes</b>\n{name_hist}\n\n"
        f"<b>Username Changes</b>\n{user_hist}"
        "</blockquote>",
        "",
        "<i>Owner-only moderation &amp; permission controls below ↓</i>",
    ])

    is_muted = bool(is_chup_locked or intel["personal_mute_active"])
    is_banned = raw_status == "kicked"
    kb = _build_main_keyboard(
        chat_id,
        target_id,
        is_muted=is_muted,
        is_banned=is_banned,
        is_approved=bool(intel["approved_member"]),
        use_styles=use_styles,
    )
    return "\n".join(lines), kb


def _build_timed_mute_menu(chat_id: int, target_id: int, use_styles: bool = True) -> tuple[str, InlineKeyboardMarkup]:
    text = (
        "⏱️ <b>TIMED CHUP MUTE DURATION</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Target User ID:</b> <code>{target_id}</code>\n\n"
        "Select how long to mute this member (100% synced with <code>/chup</code> auto-unmute watcher):"
    )
    kb = InlineKeyboardMarkup([
        [
            _styled_btn("⏱️ 10 Minutes", f"info:mute_t:{chat_id}:{target_id}:10m", style="primary", use_styles=use_styles),
            _styled_btn("⏱️ 30 Minutes", f"info:mute_t:{chat_id}:{target_id}:30m", style="primary", use_styles=use_styles),
        ],
        [
            _styled_btn("🕐 1 Hour", f"info:mute_t:{chat_id}:{target_id}:1h", style="primary", use_styles=use_styles),
            _styled_btn("🕕 6 Hours", f"info:mute_t:{chat_id}:{target_id}:6h", style="primary", use_styles=use_styles),
        ],
        [
            _styled_btn("📅 24 Hours", f"info:mute_t:{chat_id}:{target_id}:24h", style="danger", use_styles=use_styles),
            _styled_btn("🔇 Permanent", f"info:mute_t:{chat_id}:{target_id}:perm", style="danger", use_styles=use_styles),
        ],
        [
            _styled_btn("↩️ Back to User Info", f"info:refresh:{chat_id}:{target_id}", use_styles=use_styles),
        ],
    ])
    return text, kb


async def _read_effective_member_perms(bot, chat_id: int, member) -> dict[str, bool]:
    status = getattr(member, "status", "")
    defaults = None
    if status == "member":
        with contextlib.suppress(Exception):
            chat_obj = await bot.get_chat(chat_id)
            defaults = getattr(chat_obj, "permissions", None)
    values: dict[str, bool] = {}
    for field, _ in _PERM_TOGGLES:
        v = getattr(member, field, None)
        if v is None and defaults is not None:
            v = getattr(defaults, field, None)
        values[field] = True if v is None else bool(v)
    return values


async def _build_permissions_panel(
    bot,
    chat_id: int,
    target_id: int,
    *,
    flash_note: str = "",
    use_styles: bool = True,
) -> tuple[str, InlineKeyboardMarkup]:
    member = await _get_member_status(bot, chat_id, target_id)
    if member is None:
        kb = InlineKeyboardMarkup([
            [_styled_btn("↩️ Back to User Info", f"info:refresh:{chat_id}:{target_id}", style="primary", use_styles=use_styles)]
        ])
        return (
            f"🔐 <b>TELEGRAM PERMISSIONS</b>\n\n🆔 <b>User ID:</b> <code>{target_id}</code>\n"
            "⚠️ Unable to fetch this user's live Telegram membership status.",
            kb,
        )

    status = str(getattr(member, "status", "unknown"))
    uname = html.escape(_display_name(member.user))
    rows: list[list[InlineKeyboardButton]] = []
    body_lines: list[str] = [
        "🔐 <b>TELEGRAM PERMISSIONS MATRIX</b>",
        "━━━━━━━━━━━━━━━━━━",
        f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{uname}</a></b> (<code>{target_id}</code>)',
        f"📌 <b>Status:</b> <b>{html.escape(STATUS_LABELS.get(status, status.title()))}</b>",
        "",
    ]

    if status in ("creator", "administrator"):
        for fld, lbl in _ADMIN_RIGHTS:
            val = True if status == "creator" and fld != "is_anonymous" else bool(getattr(member, fld, False))
            body_lines.append(f"{'🟢' if val else '🔴'} <b>{lbl}:</b> {'Enabled' if val else 'Disabled'}")
        body_lines.append("\n<i>Administrator rights are shown in read-only mode here.</i>")
    elif status in ("member", "restricted"):
        vals = await _read_effective_member_perms(bot, chat_id, member)
        enabled_cnt = sum(1 for v in vals.values() if v)
        body_lines.append(f"📊 <b>Active Rights:</b> <code>{enabled_cnt}/{len(_PERM_TOGGLES)}</code>")
        body_lines.append("<i>Tap any permission below to toggle it live on Telegram:</i>")

        for i in range(0, len(_PERM_TOGGLES), 2):
            btn_row: list[InlineKeyboardButton] = []
            for j in range(i, min(i + 2, len(_PERM_TOGGLES))):
                fld, lbl = _PERM_TOGGLES[j]
                on = vals[fld]
                btn_row.append(
                    _styled_btn(
                        f"{'🟢' if on else '🔴'} {lbl}",
                        f"info:pflip:{chat_id}:{target_id}:{j}",
                        style="success" if on else "danger",
                        use_styles=use_styles,
                    )
                )
            rows.append(btn_row)

        rows.append([
            _styled_btn("🔓 Restore All", f"info:pgrant:{chat_id}:{target_id}", style="success", use_styles=use_styles),
            _styled_btn("🔒 Read-Only Lock", f"info:plock:{chat_id}:{target_id}", style="danger", use_styles=use_styles),
        ])
    else:
        body_lines.append("⚠️ Permission toggles are only available for active members in this group.")

    if flash_note:
        body_lines.append(f"\n{flash_note}")

    rows.append([
        _styled_btn("↩️ Back to User Info", f"info:refresh:{chat_id}:{target_id}", style="primary", use_styles=use_styles)
    ])
    return "\n".join(body_lines), InlineKeyboardMarkup(rows)


async def _apply_member_permissions(bot, chat_id: int, target_id: int, perm_dict: dict[str, bool]) -> None:
    kwargs: dict[str, Any] = {fld: bool(perm_dict.get(fld, False)) for fld, _ in _PERM_TOGGLES}
    kwargs["can_send_audios"] = kwargs.get("can_send_videos", False)
    kwargs["can_send_voice_notes"] = kwargs.get("can_send_videos", False)
    kwargs["can_send_video_notes"] = kwargs.get("can_send_videos", False)
    await bot.restrict_chat_member(
        chat_id=chat_id,
        user_id=target_id,
        permissions=ChatPermissions(**kwargs),
        use_independent_chat_permissions=True,
    )


async def _build_deep_intel_panel(bot, chat_id: int, target_id: int, use_styles: bool = True) -> tuple[str, InlineKeyboardMarkup]:
    snap = await asyncio.to_thread(get_member_snapshot, chat_id, target_id)
    intel = await asyncio.to_thread(_collect_local_forensics_sync, chat_id, target_id)
    member = await _get_member_status(bot, chat_id, target_id)
    uname = html.escape(_display_name(member.user if member else None))

    q_att = intel["quiz_attempts"]
    q_cor = intel["quiz_correct"]
    q_acc = f"{round((q_cor / q_att) * 100)}%" if q_att > 0 else "N/A"
    sh, sm = divmod(int(intel["study_minutes"]), 60)

    text = (
        "📊 <b>DEEP FORENSIC ANALYTICS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{uname}</a></b> (<code>{target_id}</code>)\n\n'
        "<b>💬 Group Activity</b>\n"
        "<blockquote>"
        f"• Tracked Messages: <code>{snap['message_count']}</code>\n"
        f"• First Tracked: <code>{html.escape(_format_timestamp(snap['first_seen_at']))}</code>\n"
        f"• Last Active: <code>{html.escape(_format_timestamp(snap['last_active_at']))}</code>\n"
        f"• Custom Display Role: <code>{html.escape(snap['role'] or 'None')}</code>\n"
        f"• Approved / Whitelisted: <code>{'Yes' if intel['approved_member'] else 'No'}</code>"
        "</blockquote>\n\n"
        "<b>🛡️ Moderation &amp; Lock Audit</b>\n"
        "<blockquote>"
        f"• CHUP Lock (DB Synced): <code>{'Active' if intel['chup_active'] else 'Inactive'}</code>\n"
        f"• CHUP Locked By: <code>{intel['chup_locked_by'] or '—'}</code>\n"
        f"• CHUP Locked At: <code>{html.escape(_format_timestamp(intel['chup_locked_at']))}</code>\n"
        f"• Personal Mute Record: <code>{'Active' if intel['personal_mute_active'] else 'None'}</code>\n"
        f"• Topic Mutes Count: <code>{intel['topic_mutes']}</code>\n"
        f"• Spam Restriction: <code>{'Active' if intel['spam_restricted'] else 'None'}</code>"
        "</blockquote>\n\n"
        "<b>🎓 Study, Quiz &amp; DM Archive</b>\n"
        "<blockquote>"
        f"• Quiz Responses: <code>{q_att}</code> (Correct: <code>{q_cor}</code> · Accuracy: <code>{q_acc}</code>)\n"
        f"• Bonus Points Balance: <code>{intel['bonus_points']}</code>\n"
        f"• Study Tracker Registered: <code>{'Yes' if intel['study_registered'] else 'No'}</code>\n"
        f"• Logged Study Time: <code>{sh}h {sm:02d}m</code> across <code>{intel['study_logs']}</code> log(s)\n"
        f"• Archived DM Messages: <code>{intel['dm_messages']}</code>"
        "</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [
            _styled_btn("⚡ Permissions", f"info:perms:{chat_id}:{target_id}", style="primary", use_styles=use_styles),
            _styled_btn("↩️ Back to User Info", f"info:refresh:{chat_id}:{target_id}", style="success", use_styles=use_styles),
        ]
    ])
    return text, kb


async def _safe_edit_card(query, text: str, kb: InlineKeyboardMarkup, *, fallback_kb: InlineKeyboardMarkup | None = None) -> None:
    try:
        await query.edit_message_text(
            text=text,
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except BadRequest as exc:
        err = str(exc).lower()
        if "message is not modified" in err:
            return
        if ("style" in err or "button" in err or "reply markup" in err) and fallback_kb is not None:
            with contextlib.suppress(BadRequest):
                await query.edit_message_text(
                    text=text,
                    parse_mode=HTML,
                    reply_markup=fallback_kb,
                    disable_web_page_preview=True,
                )


# ==============================================================================
# /info COMMAND & OWNER-ONLY CALLBACKS
# ==============================================================================
async def info_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    actor = update.effective_user

    if not message or not chat or actor is None or not _is_owner(actor.id):
        return

    if chat.type not in ("group", "supergroup"):
        await message.reply_text(
            "ℹ️ Use /info inside a group by replying to a member, mentioning them, or specifying their user ID."
        )
        return

    target = await _resolve_info_target(message, context)
    if target is None:
        await message.reply_text(
            "⚠️ <b>Target user not found.</b>\n\n"
            "Usage:\n"
            "• Reply to a member's message with <code>/info</code>\n"
            "• <code>/info @username</code>\n"
            "• <code>/info USER_ID</code>",
            parse_mode=HTML,
        )
        return

    target_id = int(target.id)
    info_text, keyboard = await _build_full_info_card(
        context.bot,
        chat.id,
        target_id,
        fallback_user=target,
        use_styles=True,
    )

    try:
        sent = await message.reply_text(
            info_text,
            parse_mode=HTML,
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
    except BadRequest as exc:
        err = str(exc).lower()
        if "style" in err or "button" in err or "reply markup" in err:
            info_text, keyboard = await _build_full_info_card(
                context.bot,
                chat.id,
                target_id,
                fallback_user=target,
                use_styles=False,
            )
            sent = await message.reply_text(
                info_text,
                parse_mode=HTML,
                reply_markup=keyboard,
                disable_web_page_preview=True,
            )
        elif "parse entities" in err:
            plain = html.unescape(re.sub(r"<[^>\n]{1,200}>", "", info_text))
            sent = await message.reply_text(plain, reply_markup=keyboard, disable_web_page_preview=True)
        else:
            raise

    with contextlib.suppress(Exception):
        remember_info_card(context, chat.id, sent.message_id, info_text, keyboard, target_id)


async def info_action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None or not query.data:
        return

    actor = query.from_user
    if actor is None or not _is_owner(actor.id):
        await query.answer("🚫 Owner only.", show_alert=True)
        return

    parts = query.data.split(":")
    if len(parts) < 4 or parts[0] != "info":
        await query.answer("Invalid action.", show_alert=True)
        return

    action = parts[1]
    try:
        chat_id = int(parts[2])
        target_id = int(parts[3])
    except (ValueError, TypeError):
        await query.answer("Invalid target.", show_alert=True)
        return

    if query.message is None or query.message.chat_id != chat_id:
        await query.answer("This control panel is not valid in this chat.", show_alert=True)
        return

    thread_id = getattr(query.message, "message_thread_id", None)

    if action == "refresh":
        await query.answer("Refreshed live user profile.")
        txt, kb = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=True)
        _, kb_plain = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        with contextlib.suppress(Exception):
            remember_info_card(context, chat_id, query.message.message_id, txt, kb, target_id)
        return

    if action == "deep":
        await query.answer()
        txt, kb = await _build_deep_intel_panel(context.bot, chat_id, target_id, use_styles=True)
        _, kb_plain = await _build_deep_intel_panel(context.bot, chat_id, target_id, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        return

    if action == "mutemenu":
        await query.answer()
        txt, kb = _build_timed_mute_menu(chat_id, target_id, use_styles=True)
        _, kb_plain = _build_timed_mute_menu(chat_id, target_id, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        return

    if action == "perms":
        await query.answer()
        txt, kb = await _build_permissions_panel(context.bot, chat_id, target_id, use_styles=True)
        _, kb_plain = await _build_permissions_panel(context.bot, chat_id, target_id, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        return

    if action in ("pflip", "pgrant", "plock"):
        if _is_owner(target_id) or target_id == actor.id:
            await query.answer("Protected account cannot be modified here.", show_alert=True)
            return
        if not await _bot_has_permission(context.bot, chat_id, "can_restrict_members"):
            await query.answer("Bot needs Restrict Members permission.", show_alert=True)
            return
        member = await _get_member_status(context.bot, chat_id, target_id)
        if member is None or getattr(member, "status", "") not in ("member", "restricted"):
            await query.answer("Permissions can only be edited for active non-admin members.", show_alert=True)
            return

        cur_vals = await _read_effective_member_perms(context.bot, chat_id, member)
        note = ""
        if action == "pflip":
            idx = int(parts[4]) if len(parts) >= 5 and parts[4].isdigit() else -1
            if idx < 0 or idx >= len(_PERM_TOGGLES):
                await query.answer("Invalid permission index.", show_alert=True)
                return
            fld, lbl = _PERM_TOGGLES[idx]
            cur_vals[fld] = not cur_vals[fld]
            note = f"✅ <b>{lbl}</b> set to <b>{'Enabled' if cur_vals[fld] else 'Disabled'}</b>."
        elif action == "pgrant":
            cur_vals = {fld: True for fld, _ in _PERM_TOGGLES}
            note = "🔓 <b>All member permissions restored.</b>"
        elif action == "plock":
            cur_vals = {fld: False for fld, _ in _PERM_TOGGLES}
            note = "🔒 <b>Member placed in Read-Only mode.</b>"

        try:
            await _apply_member_permissions(context.bot, chat_id, target_id, cur_vals)
        except Exception as exc:
            await query.answer(f"Permission update failed: {str(exc)[:140]}", show_alert=True)
            return

        await query.answer("Permissions updated.")
        txt, kb = await _build_permissions_panel(context.bot, chat_id, target_id, flash_note=note, use_styles=True)
        _, kb_plain = await _build_permissions_panel(context.bot, chat_id, target_id, flash_note=note, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        return

    # Approve / Whitelist toggle
    if action == "approve":
        new_st = await asyncio.to_thread(_toggle_approved_member_sync, chat_id, target_id, actor.id)
        await query.answer("Member approved." if new_st else "Member approval removed.")
        txt, kb = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=True)
        _, kb_plain = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=False)
        await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
        return

    if _is_owner(target_id) or target_id == actor.id:
        await query.answer("This account is protected from moderation.", show_alert=True)
        return

    target_member = await _get_member_status(context.bot, chat_id, target_id)
    if target_member is None:
        await query.answer("Unable to verify the user's current group status.", show_alert=True)
        return

    status = str(getattr(target_member, "status", ""))
    if status == "creator":
        await query.answer("The group creator cannot be moderated here.", show_alert=True)
        return

    target_name = html.escape(_display_name(target_member.user))
    actor_name = html.escape(actor.full_name or "Owner")

    if action == "warn":
        new_cnt = await _add_one_warning(chat_id, target_id, actor.id)
        await query.answer(f"Warning added ({new_cnt}/5).")

    elif action == "clearwarns":
        await _clear_all_warnings(chat_id, target_id)
        await query.answer("All warnings cleared.")

    elif action in ("mute", "mute_t"):
        if status not in ACTIVE_STATUSES:
            await query.answer("This user is not an active member of this group.", show_alert=True)
            return
        if not await _bot_has_permission(context.bot, chat_id, "can_delete_messages"):
            await query.answer("Bot requires Delete Messages permission for Chup mute.", show_alert=True)
            return

        preset_key = parts[4] if action == "mute_t" and len(parts) >= 5 else "perm"
        dur_secs, dur_lbl = _MUTE_PRESETS.get(preset_key, (None, "Permanent"))
        try:
            await _apply_chup_mute(
                context.application,
                chat_id,
                target_id,
                actor.id,
                duration_seconds=dur_secs,
                thread_id=thread_id,
                target_name=_display_name(target_member.user),
            )
        except Exception as exc:
            await query.answer(f"Chup mute failed: {str(exc)[:120]}", show_alert=True)
            return

        notice = (
            "🔇 <b>MEMBER MUTED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{target_name}</a></b>\n'
            f'🛡️ <b>Action by:</b> <b><a href="tg://user?id={actor.id}">{actor_name}</a></b>\n'
            f"<blockquote>⏱️ <b>Duration:</b> {dur_lbl} (Synced with /chup)</blockquote>"
        )
        with contextlib.suppress(Exception):
            sent_n = await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id,
                text=notice,
                parse_mode=HTML,
                disable_web_page_preview=True,
            )
            _save_mute_announcement_id(chat_id, target_id, sent_n.message_id)
        await query.answer(f"Muted ({dur_lbl}).")

    elif action == "unmute":
        try:
            released = await _release_chup_mute(chat_id, target_id)
        except Exception as exc:
            await query.answer(f"Unmute failed: {str(exc)[:120]}", show_alert=True)
            return
        if not released:
            await query.answer("This user does not have an active mute.", show_alert=True)
        else:
            old_mid = _pop_mute_announcement_id(chat_id, target_id)
            if old_mid:
                with contextlib.suppress(Exception):
                    await context.bot.delete_message(chat_id=chat_id, message_id=old_mid)
            notice = (
                "🔊 <b>MEMBER UNMUTED</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{target_name}</a></b>\n'
                f'🛡️ <b>Action by:</b> <b><a href="tg://user?id={actor.id}">{actor_name}</a></b>\n'
                "<blockquote>✅ <b>Status:</b> Chat access restored</blockquote>"
            )
            with contextlib.suppress(Exception):
                await context.bot.send_message(
                    chat_id=chat_id,
                    message_thread_id=thread_id,
                    text=notice,
                    parse_mode=HTML,
                    disable_web_page_preview=True,
                )
            await query.answer("User unmuted (synced with /chup).")

    elif action == "kick":
        if status == "administrator":
            await query.answer("Administrators cannot be kicked from this panel.", show_alert=True)
            return
        if not await _bot_has_permission(context.bot, chat_id, "can_restrict_members"):
            await query.answer("Bot requires Restrict Members permission.", show_alert=True)
            return
        try:
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
            await context.bot.unban_chat_member(chat_id=chat_id, user_id=target_id, only_if_banned=True)
        except Exception as exc:
            await query.answer(f"Kick failed: {str(exc)[:120]}", show_alert=True)
            return
        notice = (
            "👢 <b>MEMBER KICKED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{target_name}</a></b>\n'
            f'🛡️ <b>Action by:</b> <b><a href="tg://user?id={actor.id}">{actor_name}</a></b>\n'
            "<blockquote>ℹ️ <b>Status:</b> Removed from group (may rejoin via invite)</blockquote>"
        )
        with contextlib.suppress(Exception):
            await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id,
                text=notice,
                parse_mode=HTML,
                disable_web_page_preview=True,
            )
        await query.answer("User kicked.")

    elif action == "ban":
        if status == "administrator":
            await query.answer("Administrators cannot be banned from this panel.", show_alert=True)
            return
        if not await _bot_has_permission(context.bot, chat_id, "can_restrict_members"):
            await query.answer("Bot requires Ban Users permission.", show_alert=True)
            return
        try:
            await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_id)
        except Exception as exc:
            await query.answer(f"Ban failed: {str(exc)[:120]}", show_alert=True)
            return
        notice = (
            "🚫 <b>MEMBER BANNED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{target_name}</a></b>\n'
            f'🛡️ <b>Action by:</b> <b><a href="tg://user?id={actor.id}">{actor_name}</a></b>\n'
            "<blockquote>🛡️ <b>Status:</b> Permanently banned from this group</blockquote>"
        )
        with contextlib.suppress(Exception):
            await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id,
                text=notice,
                parse_mode=HTML,
                disable_web_page_preview=True,
            )
        await query.answer("User banned.")

    elif action == "unban":
        if status != "kicked":
            await query.answer("This user is not currently banned.", show_alert=True)
            return
        if not await _bot_has_permission(context.bot, chat_id, "can_restrict_members"):
            await query.answer("Bot requires Ban Users permission.", show_alert=True)
            return
        try:
            await context.bot.unban_chat_member(chat_id=chat_id, user_id=target_id, only_if_banned=True)
        except Exception as exc:
            await query.answer(f"Unban failed: {str(exc)[:120]}", show_alert=True)
            return
        notice = (
            "🔓 <b>MEMBER UNBANNED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f'👤 <b>User:</b> <b><a href="tg://user?id={target_id}">{target_name}</a></b>\n'
            f'🛡️ <b>Action by:</b> <b><a href="tg://user?id={actor.id}">{actor_name}</a></b>\n'
            "<blockquote>✅ <b>Status:</b> Ban lifted — user may rejoin</blockquote>"
        )
        with contextlib.suppress(Exception):
            await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id,
                text=notice,
                parse_mode=HTML,
                disable_web_page_preview=True,
            )
        await query.answer("User unbanned.")

    else:
        await query.answer("Unknown action.", show_alert=True)
        return

    txt, kb = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=True)
    _, kb_plain = await _build_full_info_card(context.bot, chat_id, target_id, use_styles=False)
    await _safe_edit_card(query, txt, kb, fallback_kb=kb_plain)
    with contextlib.suppress(Exception):
        remember_info_card(context, chat_id, query.message.message_id, txt, kb, target_id)


async def _owner_guarded_mplus_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    actor = query.from_user
    if actor is None or not _is_owner(actor.id):
        await query.answer("🚫 Owner only.", show_alert=True)
        return
    await member_info_plus_callback(update, context)


def register_info_handlers(application) -> None:
    application.add_handler(
        CommandHandler("info", info_command, filters=filters.ChatType.GROUPS)
    )
    application.add_handler(
        CallbackQueryHandler(
            info_action_callback,
            pattern=r"^info:(mute|mute_t|mutemenu|unmute|ban|unban|kick|approve|perms|pflip|pgrant|plock|warn|clearwarns|deep|refresh):-?\d+:\d+(?::[a-z0-9_]+)?$",
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            _owner_guarded_mplus_callback,
            pattern=r"^mplus:(role|setrole|activity|warnings|history|permissions|permflip|back|close):-?\d+:\d+(?::[a-z0-9_]+)?$",
        )
    )


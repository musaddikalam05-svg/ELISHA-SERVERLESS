"""ELISHA Owner Dashboard v4 — Complete Bot Management & Customization Center.

Zero database schema changes. Reuses existing ELISHA services, SQLite tables,
and JSON configs. Owner-only, private DM only.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "quiz_bot.db"
BACKUP_DIR = ROOT / "backups"
HOME_BACKUP_DIR = Path.home() / "elisha_backups"
SUPERVISOR_PID = ROOT / "supervisor.pid"
LOG_CANDIDATES = (ROOT / "bot.log", ROOT / "supervisor.log")

AUTOLEAVE_FILE = ROOT / "autoleave_settings.json"
REBRAND_UPLOAD_FILE = ROOT / "app" / "rebrand" / "data" / "file_upload_settings.json"
GROUP_AI_FILE = ROOT / "app" / "data" / "group_ai_settings.json"
DOUBT_SOLVER_FILE = ROOT / "app" / "data" / "doubt_solver_config.json"
BIO_LINK_FILE = ROOT / "app" / "handlers" / "bio_link_detector_config.json"
TAG_MENTION_FILE = ROOT / "app" / "handlers" / "tag_mention_config.json"
BLOCKS_FILE = ROOT / "more_settings_pun_dur.json"
START_UI_FILE = ROOT / "data" / "elisha_start_ui.json"
QUIZ_READER_FILE = ROOT / "app" / "data" / "quiz_reader_config.json"
SHAYARI_FILE = ROOT / "app" / "data" / "shayari_topics.json"
AI_USAGE_FILE = ROOT / "app" / "data" / "ai_provider_usage.json"
API_KEYS_FILE = ROOT / "app" / "data" / "api_keys.json"
ROTATION_FILE = ROOT / "app" / "data" / "provider_rotation_state.json"
REACTION_LOCK_FILE = ROOT / "reaction_lock_users.json"
OWNER_CMDS_FILE = ROOT / "owner_group_commands.json"

IST = ZoneInfo("Asia/Kolkata")
CALLBACK_PREFIX = "elisha_owner:"
_BOOT_TIME = time.monotonic()
GROUPS_PER_PAGE = 6


# ============================================================
# SAFE HELPERS (DB + JSON + PARSERS)
# ============================================================

def _owner_private(update: Update, owner_id: int) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and chat and _elisha_eq_owner(user.id, owner_id) and chat.type == "private")


def _ro_connect() -> sqlite3.Connection:
    uri = DB_PATH.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


def _rw_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def _read_db_counts(table_names: tuple[str, ...]) -> tuple[bool, dict[str, int], str]:
    if not DB_PATH.exists():
        return False, {}, "quiz_bot.db not found"
    try:
        with _ro_connect() as conn:
            present = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            counts: dict[str, int] = {}
            for name in table_names:
                if name in present:
                    counts[name] = int(conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])
            return True, counts, "HEALTHY"
    except Exception as exc:
        return False, {}, f"Error ({type(exc).__name__})"


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {} if default is None else default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _fmt_minute(m: int) -> str:
    m = int(m) % 1440
    h, mn = divmod(m, 60)
    suf = "AM" if h < 12 else "PM"
    dh = h % 12 or 12
    return f"{dh}:{mn:02d} {suf}"


def _parse_single_time_to_min(raw: str) -> int | None:
    s = re.sub(r"\s+", "", (raw or "").strip().upper())
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(AM|PM)?", s)
    if not m:
        return None
    h = int(m.group(1))
    mn = int(m.group(2) or 0)
    mer = m.group(3)
    if mn > 59:
        return None
    if mer:
        if h < 1 or h > 12:
            return None
        if mer == "PM" and h != 12:
            h += 12
        elif mer == "AM" and h == 12:
            h = 0
    elif h > 23:
        return None
    return h * 60 + mn


def _parse_time_window(raw: str) -> tuple[int, int] | None:
    parts = re.split(r"\s*(?:-|to|–)\s*", (raw or "").strip(), maxsplit=1, flags=re.I)
    if len(parts) != 2:
        return None
    s_min = _parse_single_time_to_min(parts[0])
    e_min = _parse_single_time_to_min(parts[1])
    if s_min is None or e_min is None or s_min == e_min:
        return None
    return s_min, e_min


def _get_bool_json(path: Path, key: str = "enabled", default: bool = False) -> bool:
    d = _read_json(path, {})
    return bool(d.get(key, default)) if isinstance(d, dict) else default


def _set_bool_json(path: Path, value: bool, key: str = "enabled") -> None:
    d = _read_json(path, {})
    if not isinstance(d, dict):
        d = {}
    d[key] = bool(value)
    _write_json(path, d)


def _dm_ai_enabled() -> bool:
    try:
        from app.services.dm_ai_settings import is_dm_ai_enabled
        return bool(is_dm_ai_enabled())
    except Exception:
        return True


def _set_dm_ai(enabled: bool) -> None:
    from app.services.dm_ai_settings import set_dm_ai_enabled
    set_dm_ai_enabled(bool(enabled))


def _bio_link_group_enabled(chat_id: int) -> bool:
    d = _read_json(BIO_LINK_FILE, {})
    groups = d.get("groups") if isinstance(d, dict) else {}
    return bool(isinstance(groups, dict) and groups.get(str(chat_id), False))


def _toggle_bio_link_group(chat_id: int) -> bool:
    d = _read_json(BIO_LINK_FILE, {"enabled": True, "routes": {}, "groups": {}})
    if not isinstance(d, dict):
        d = {"enabled": True, "routes": {}, "groups": {}}
    groups = d.setdefault("groups", {})
    new_val = not bool(groups.get(str(chat_id), False))
    groups[str(chat_id)] = new_val
    _write_json(BIO_LINK_FILE, d)
    return new_val


def _format_uptime() -> str:
    secs = int(time.monotonic() - _BOOT_TIME)
    days, rem = divmod(secs, 86400)
    hrs, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    if days:
        return f"{days}d {hrs}h {mins}m"
    if hrs:
        return f"{hrs}h {mins}m"
    return f"{mins}m {secs}s"


def _disk_summary() -> str:
    try:
        usage = os.statvfs(ROOT)
        free = usage.f_bavail * usage.f_frsize / (1024**3)
        total = usage.f_blocks * usage.f_frsize / (1024**3)
        return f"{free:.2f} / {total:.2f} GiB free"
    except Exception:
        return "UNKNOWN"


def _supervisor_summary() -> str:
    if not SUPERVISOR_PID.exists():
        return "PID file not found"
    try:
        pid = int(SUPERVISOR_PID.read_text(encoding="utf-8").strip())
        os.kill(pid, 0)
        return f"🟢 Running (PID {pid})"
    except ProcessLookupError:
        return "🔴 Stopped (stale PID)"
    except PermissionError:
        return "🟡 Running (restricted)"
    except Exception:
        return "UNKNOWN"


# ============================================================
# DB READ & SAFE UPDATE HELPERS
# ============================================================

def _list_groups_sync() -> list[dict]:
    if not DB_PATH.exists():
        return []
    try:
        with _ro_connect() as conn:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(groups)")}
            sel = [c for c in ("id", "title", "chat_type", "is_approved", "is_bot_admin") if c in cols]
            rows = conn.execute(f"SELECT {', '.join(sel)} FROM groups ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows if dict(r).get("chat_type") in ("group", "supergroup", None)]
    except Exception:
        return []


def _update_group_column_sync(chat_id: int, column: str, value: Any) -> bool:
    allowed = {
        "is_approved",
        "welcome_enabled",
        "profile_enabled",
        "yakeen_announcement_enabled",
        "quiz_thread_id",
        "live_leaderboard_thread_id",
        "yakeen_announcement_thread_id",
    }
    if column not in allowed or not DB_PATH.exists():
        return False
    with _rw_connect() as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(groups)")}
        if column not in cols:
            return False
        conn.execute(f'UPDATE groups SET "{column}" = ? WHERE id = ?', (value, int(chat_id)))
        conn.commit()
    return True


def _group_detail_sync(chat_id: int) -> dict:
    info: dict[str, Any] = {
        "id": chat_id,
        "title": str(chat_id),
        "is_approved": False,
        "is_bot_admin": False,
        "welcome_enabled": False,
        "profile_enabled": False,
        "yakeen_announcement_enabled": False,
        "quiz_thread_id": None,
        "live_leaderboard_thread_id": None,
        "yakeen_announcement_thread_id": None,
        "total_silence": False,
        "emergency_mute": False,
        "emergency_admins_exempt": True,
        "day_enabled": False,
        "day_start_minute": 540,
        "day_end_minute": 1020,
        "day_admins_exempt": True,
        "night_enabled": False,
        "night_start_minute": 1380,
        "night_end_minute": 360,
        "night_admins_exempt": True,
        "approved_members": 0,
        "personal_mutes": 0,
        "warnings": 0,
    }
    if not DB_PATH.exists():
        return info
    try:
        with _ro_connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "groups" in tables:
                r = conn.execute("SELECT * FROM groups WHERE id = ?", (chat_id,)).fetchone()
                if r:
                    rd = dict(r)
                    info["title"] = rd.get("title") or str(chat_id)
                    for bcol in ("is_approved", "is_bot_admin", "welcome_enabled", "profile_enabled", "yakeen_announcement_enabled"):
                        if bcol in rd:
                            info[bcol] = bool(rd[bcol])
                    for tcol in ("quiz_thread_id", "live_leaderboard_thread_id", "yakeen_announcement_thread_id"):
                        if tcol in rd:
                            info[tcol] = rd[tcol]
            if "total_silence_settings" in tables:
                r = conn.execute("SELECT enabled FROM total_silence_settings WHERE chat_id = ?", (chat_id,)).fetchone()
                if r:
                    info["total_silence"] = bool(r[0])
            if "emergency_mute_settings" in tables:
                r = conn.execute(
                    "SELECT enabled, admins_exempt FROM emergency_mute_settings WHERE chat_id = ? ORDER BY enabled DESC LIMIT 1",
                    (chat_id,),
                ).fetchone()
                if r:
                    info["emergency_mute"] = bool(r[0])
                    info["emergency_admins_exempt"] = bool(r[1])
            if "group_quiet_mode_settings" in tables:
                r = conn.execute(
                    "SELECT day_enabled, day_start_minute, day_end_minute, day_admins_exempt, "
                    "night_enabled, night_start_minute, night_end_minute, night_admins_exempt "
                    "FROM group_quiet_mode_settings WHERE chat_id = ?",
                    (chat_id,),
                ).fetchone()
                if r:
                    info["day_enabled"] = bool(r[0])
                    info["day_start_minute"] = int(r[1])
                    info["day_end_minute"] = int(r[2])
                    info["day_admins_exempt"] = bool(r[3])
                    info["night_enabled"] = bool(r[4])
                    info["night_start_minute"] = int(r[5])
                    info["night_end_minute"] = int(r[6])
                    info["night_admins_exempt"] = bool(r[7])
            if "approved_group_members" in tables:
                r = conn.execute("SELECT COUNT(*) FROM approved_group_members WHERE chat_id = ?", (chat_id,)).fetchone()
                if r:
                    info["approved_members"] = int(r[0])
            if "group_personal_mutes" in tables:
                r = conn.execute("SELECT COUNT(*) FROM group_personal_mutes WHERE chat_id = ?", (chat_id,)).fetchone()
                if r:
                    info["personal_mutes"] = int(r[0])
            if "group_warnings" in tables:
                r = conn.execute("SELECT COUNT(*) FROM group_warnings WHERE chat_id = ?", (chat_id,)).fetchone()
                if r:
                    info["warnings"] = int(r[0])
    except Exception:
        pass
    return info


def _moderation_active_summary_sync() -> dict[str, int]:
    res = {"total_silence": 0, "emergency_mute": 0, "night_mode": 0, "class_mode": 0}
    if not DB_PATH.exists():
        return res
    try:
        with _ro_connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "total_silence_settings" in tables:
                res["total_silence"] = int(conn.execute("SELECT COUNT(*) FROM total_silence_settings WHERE enabled = 1").fetchone()[0])
            if "emergency_mute_settings" in tables:
                res["emergency_mute"] = int(conn.execute("SELECT COUNT(DISTINCT chat_id) FROM emergency_mute_settings WHERE enabled = 1").fetchone()[0])
            if "group_quiet_mode_settings" in tables:
                res["night_mode"] = int(conn.execute("SELECT COUNT(*) FROM group_quiet_mode_settings WHERE night_enabled = 1").fetchone()[0])
                res["class_mode"] = int(conn.execute("SELECT COUNT(*) FROM group_quiet_mode_settings WHERE day_enabled = 1").fetchone()[0])
    except Exception:
        pass
    return res


def _library_subject_breakdown_sync() -> list[tuple[str, int]]:
    if not DB_PATH.exists():
        return []
    try:
        with _ro_connect() as conn:
            rows = conn.execute(
                "SELECT subject, COUNT(*) AS cnt FROM question_bank "
                "WHERE subject IS NOT NULL AND TRIM(subject) != '' "
                "GROUP BY subject ORDER BY cnt DESC LIMIT 12"
            ).fetchall()
            return [(str(r[0]), int(r[1])) for r in rows]
    except Exception:
        return []


def _quiz_run_status_breakdown_sync() -> dict[str, int]:
    if not DB_PATH.exists():
        return {}
    try:
        with _ro_connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) FROM quiz_runs GROUP BY status").fetchall()
            return {str(r[0]): int(r[1]) for r in rows}
    except Exception:
        return {}


def _backups_list_sync() -> str:
    candidates: list[Path] = []
    for folder in (BACKUP_DIR, HOME_BACKUP_DIR):
        if folder.is_dir():
            for p in folder.iterdir():
                if p.is_file() and p.suffix.lower() in {".db", ".sqlite", ".sqlite3", ".zip", ".gz"}:
                    candidates.append(p)
                elif p.is_dir():
                    candidates.append(p)
    candidates = sorted(set(candidates), key=lambda p: p.stat().st_mtime, reverse=True)[:10]
    if not candidates:
        return "No backups found in <code>backups/</code> or <code>~/elisha_backups/</code>."
    lines = []
    for p in candidates:
        try:
            stamp = datetime.fromtimestamp(p.stat().st_mtime, IST).strftime("%d %b %H:%M")
            sz = f"{p.stat().st_size / (1024**2):.2f} MiB" if p.is_file() else "folder"
            lines.append(f"• <code>{html.escape(p.name)}</code> ({sz}) — {stamp}")
        except OSError:
            continue
    return "\n".join(lines) if lines else "No readable backups."


def _logs_summary_sync() -> str:
    lines = []
    for path in LOG_CANDIDATES:
        if not path.is_file():
            continue
        try:
            with path.open("rb") as h:
                h.seek(0, os.SEEK_END)
                end = h.tell()
                h.seek(max(0, end - 200_000))
                tail = h.read().decode("utf-8", errors="replace")
            low = tail.lower()
            lines.append(
                f"• <b>{html.escape(path.name)}</b> ({end / 1024:.0f} KB): "
                f"errors=<b>{low.count('error'):,}</b>, warnings=<b>{low.count('warning'):,}</b>"
            )
        except Exception:
            lines.append(f"• {html.escape(path.name)}: unreadable")
    return "\n".join(lines) if lines else "No bot.log / supervisor.log found."


# ============================================================
# PAGE RENDERERS
# ============================================================

async def _render_home() -> tuple[str, InlineKeyboardMarkup]:
    ok, counts, db_msg = await asyncio.to_thread(
        _read_db_counts,
        (
            "users", "groups", "question_bank", "quizzes", "quiz_runs",
            "quiz_attempts", "approved_group_members", "group_personal_mutes",
            "group_warnings", "banned_words",
        ),
    )
    mod_act = await asyncio.to_thread(_moderation_active_summary_sync)
    db_size = f"{DB_PATH.stat().st_size / (1024**2):.2f} MiB" if DB_PATH.exists() else "N/A"
    sup = await asyncio.to_thread(_supervisor_summary)
    disk = await asyncio.to_thread(_disk_summary)

    al = "🟢" if _get_bool_json(AUTOLEAVE_FILE) else "🔴"
    dm_ai = "🟢" if _dm_ai_enabled() else "🔴"
    reb = "🟢" if _get_bool_json(REBRAND_UPLOAD_FILE) else "🔴"
    bio = "🟢" if _get_bool_json(BIO_LINK_FILE, default=True) else "🔴"
    qr = "🟢" if _get_bool_json(QUIZ_READER_FILE) else "🔴"

    try:
        from app.services.autoquiz_daily import get_config as aq_get_config
        aq_root = await aq_get_config()
        aq_master = "🟢 ON" if aq_root.get("global_enabled", True) else "🔴 PAUSED"
        aq_groups = aq_root.get("groups") or {}
        aq_active = sum(1 for g in aq_groups.values() if g.get("enabled"))
        aq_line = f"{aq_master} ({aq_active}/{len(aq_groups)} groups)"
    except Exception:
        aq_line = "N/A"

    text = (
        "👑 <b>ELISHA COMPLETE COMMAND CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Bot:</b> {sup}  |  ⏱ <b>Up:</b> {_format_uptime()}\n"
        f"🗄 <b>DB:</b> {'🟢 ' + db_msg if ok else '🔴 ' + db_msg} ({db_size})  |  💾 {disk}\n\n"
        "📊 <b>LIVE BOT METRICS</b>\n"
        f"• 👥 Users: <b>{counts.get('users', 0):,}</b>  |  🏘 Groups: <b>{counts.get('groups', 0):,}</b>\n"
        f"• 📚 Bank: <b>{counts.get('question_bank', 0):,}</b>  |  📝 Quizzes: <b>{counts.get('quizzes', 0):,}</b>\n"
        f"• 🚀 Runs: <b>{counts.get('quiz_runs', 0):,}</b>  |  🎯 Attempts: <b>{counts.get('quiz_attempts', 0):,}</b>\n"
        f"• ✅ Approved: <b>{counts.get('approved_group_members', 0):,}</b>  |  🔇 Mutes: <b>{counts.get('group_personal_mutes', 0):,}</b>  |  ⚠️ Warns: <b>{counts.get('group_warnings', 0):,}</b>\n\n"
        "🛡 <b>ACTIVE GUARDS</b>\n"
        f"• Silence: <b>{mod_act['total_silence']}</b> | Emergency: <b>{mod_act['emergency_mute']}</b> | "
        f"Night: <b>{mod_act['night_mode']}</b> | Class: <b>{mod_act['class_mode']}</b>\n\n"
        "⚙️ <b>SWITCHES</b>\n"
        f"• 🤖 AutoQuiz: <b>{aq_line}</b>\n"
        f"• DM AI {dm_ai} · AutoLeave {al} · BioLink {bio} · QuizReader {qr} · Rebrand {reb}"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🏘 Groups A-Z Manager", callback_data=CALLBACK_PREFIX + "groups:0"),
            InlineKeyboardButton("🎨 UI & Studio", callback_data=CALLBACK_PREFIX + "studio"),
        ],
        [
            InlineKeyboardButton("🛡 Moderation & Blocks", callback_data=CALLBACK_PREFIX + "moderation"),
            InlineKeyboardButton("🤖 AutoQuiz Hub", callback_data=CALLBACK_PREFIX + "autoquiz"),
        ],
        [
            InlineKeyboardButton("📝 Quizzes & Library", callback_data=CALLBACK_PREFIX + "quizzes"),
            InlineKeyboardButton("🧠 AI, Keys & Doubt", callback_data=CALLBACK_PREFIX + "ai"),
        ],
        [
            InlineKeyboardButton("⚙️ Global Switches", callback_data=CALLBACK_PREFIX + "global"),
            InlineKeyboardButton("🩺 System & DB Health", callback_data=CALLBACK_PREFIX + "health"),
        ],
        [
            InlineKeyboardButton("💾 Backups & Logs", callback_data=CALLBACK_PREFIX + "backups"),
            InlineKeyboardButton("⚡ Maintenance Tools", callback_data=CALLBACK_PREFIX + "actions"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "home"),
            InlineKeyboardButton("❓ Help", callback_data=CALLBACK_PREFIX + "help"),
            InlineKeyboardButton("❌ Close", callback_data=CALLBACK_PREFIX + "close"),
        ],
    ])
    return text, kb


async def _render_studio() -> tuple[str, InlineKeyboardMarkup]:
    start_ui = _read_json(START_UI_FILE, {})
    start_preview = html.escape(str(start_ui.get("text", "Default"))[:140]).replace("\n", " ")
    qr_cfg = _read_json(QUIZ_READER_FILE, {})
    qr_on = bool(qr_cfg.get("enabled"))
    shayari = _read_json(SHAYARI_FILE, {})
    sh_total = len(shayari) if isinstance(shayari, dict) else 0
    sh_on = sum(1 for v in shayari.values() if isinstance(v, dict) and v.get("enabled")) if isinstance(shayari, dict) else 0

    text = (
        "🎨 <b>UI &amp; CUSTOMIZATION STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• 👋 <b>/start Welcome Text:</b>\n  <i>{start_preview}...</i>\n\n"
        f"• 📖 <b>Quiz Reader:</b> {'🟢 ON' if qr_on else '🔴 OFF'} "
        f"(Chat: <code>{qr_cfg.get('chat_id', 'None')}</code>, Topics: {len(qr_cfg.get('topics', []))})\n"
        f"• 🌹 <b>Shayari Topics:</b> <b>{sh_on}/{sh_total}</b> active\n\n"
        "Customize /start text, Quiz Reader, and Shayari topics from here:"
    )

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("⌨️ Edit /start Welcome Text", callback_data=CALLBACK_PREFIX + "ginput:start_ui:0:0")],
        [
            InlineKeyboardButton(f"📖 Quiz Reader: {'ON' if qr_on else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:quiz_reader"),
            InlineKeyboardButton(f"🌹 Shayari Topics ({sh_on}/{sh_total})", callback_data=CALLBACK_PREFIX + "shayari"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "studio"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ],
    ])
    return text, kb


async def _render_shayari_manager() -> tuple[str, InlineKeyboardMarkup]:
    shayari = _read_json(SHAYARI_FILE, {})
    lines = [
        "🌹 <b>SHAYARI TOPICS MANAGER</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Tap any topic to toggle ON/OFF:\n",
    ]
    rows = []
    if isinstance(shayari, dict) and shayari:
        for idx, (k, v) in enumerate(list(shayari.items())[:12]):
            if not isinstance(v, dict):
                continue
            on = bool(v.get("enabled"))
            cid = v.get("chat_id", k)
            tid = v.get("thread_id", 0)
            lines.append(f"{'🟢' if on else '🔴'} <code>{cid}</code> (Topic #{tid})")
            rows.append([
                InlineKeyboardButton(
                    f"{'🟢 ON' if on else '🔴 OFF'} · {cid} (#{tid})",
                    callback_data=f"{CALLBACK_PREFIX}act:sh_tog:{idx}",
                )
            ])
    else:
        lines.append("No Shayari topics configured.")

    rows.append([
        InlineKeyboardButton("🔙 Studio", callback_data=CALLBACK_PREFIX + "studio"),
        InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_groups_list(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    groups = await asyncio.to_thread(_list_groups_sync)
    total = len(groups)
    approved_cnt = sum(1 for g in groups if g.get("is_approved"))
    total_pages = max(1, (total + GROUPS_PER_PAGE - 1) // GROUPS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    chunk = groups[page * GROUPS_PER_PAGE : (page + 1) * GROUPS_PER_PAGE]

    lines = [
        f"🏘 <b>GROUPS A-Z MANAGER</b>  <i>(Page {page + 1}/{total_pages})</i>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"Total: <b>{total}</b>  |  ✅ Approved: <b>{approved_cnt}</b>  |  ⏳ Pending: <b>{total - approved_cnt}</b>\n",
        "Tap any group to configure or update its complete settings::",
    ]

    rows = []
    for g in chunk:
        gid = int(g["id"])
        badge = "✅" if g.get("is_approved") else "⏳"
        title = str(g.get("title") or gid)[:28]
        rows.append([
            InlineKeyboardButton(f"{badge} {title}", callback_data=f"{CALLBACK_PREFIX}gdetail:{gid}:{page}")
        ])

    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"{CALLBACK_PREFIX}groups:{page - 1}"))
        nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data=CALLBACK_PREFIX + "noop"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"{CALLBACK_PREFIX}groups:{page + 1}"))
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"{CALLBACK_PREFIX}groups:{page}"),
        InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_group_detail(chat_id: int, back_page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))

    ai_summary = "OFF"
    try:
        from app.services.group_ai_settings import get_group_ai_modes
        modes = get_group_ai_modes(chat_id)
        if modes.get("text"):
            active_styles = [k for k in ("ultraflirtmode", "flirtmode", "roastmode", "groupchatty", "jumpin") if modes.get(k)]
            ai_summary = "🟢 ON" + (f" ({', '.join(active_styles)})" if active_styles else "")
        else:
            ai_summary = "🔴 OFF"
    except Exception:
        pass

    aq_st = "Not Set"
    aq_configured = False
    aq_enabled = False
    try:
        from app.services.autoquiz_daily import get_config as aq_get_config, _format_time
        aq_root = await aq_get_config()
        g_aq = (aq_root.get("groups") or {}).get(str(chat_id))
        if g_aq:
            aq_configured = True
            aq_enabled = bool(g_aq.get("enabled"))
            aq_st = f"{'🟢 ON' if aq_enabled else '🔴 OFF'} ({_format_time(g_aq['time_ist'])} · {g_aq['question_count']}Q)"
    except Exception:
        pass

    night_win = f"{_fmt_minute(info['night_start_minute'])}–{_fmt_minute(info['night_end_minute'])}"
    day_win = f"{_fmt_minute(info['day_start_minute'])}–{_fmt_minute(info['day_end_minute'])}"
    bio_g = "🟢 ON" if _bio_link_group_enabled(chat_id) else "🔴 OFF"

    text = (
        f"🏘 <b>{title}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <code>{chat_id}</code>\n"
        f"📌 <b>Status:</b> {'✅ Approved' if info['is_approved'] else '⏳ Unapproved'}  |  "
        f"Bot Admin: {'✅' if info['is_bot_admin'] else '❌'}\n\n"
        "🛡 <b>GUARDS &amp; QUIET HOURS</b>\n"
        f"• Total Silence: <b>{'🔴 ON' if info['total_silence'] else '⚪ OFF'}</b>\n"
        f"• Emergency Mute: <b>{'🔴 ON' if info['emergency_mute'] else '⚪ OFF'}</b> "
        f"(Admins Exempt: {'✅' if info['emergency_admins_exempt'] else '❌'})\n"
        f"• Night Mode: <b>{'🌙 ON' if info['night_enabled'] else '⚪ OFF'}</b> ({night_win})\n"
        f"• Class Mode: <b>{'🏫 ON' if info['day_enabled'] else '⚪ OFF'}</b> ({day_win})\n\n"
        "⚙️ <b>FEATURES &amp; TOPICS</b>\n"
        f"• Welcome: {'🟢' if info['welcome_enabled'] else '🔴'} | Profile: {'🟢' if info['profile_enabled'] else '🔴'} | "
        f"Yakeen: {'🟢' if info['yakeen_announcement_enabled'] else '🔴'} | BioLink: {bio_g}\n"
        f"• Quiz Topic: <code>{info['quiz_thread_id'] or 'General'}</code> | "
        f"LB: <code>{info['live_leaderboard_thread_id'] or 'General'}</code> | "
        f"Yakeen: <code>{info['yakeen_announcement_thread_id'] or 'General'}</code>\n\n"
        "📊 <b>AI, AUTOQUIZ &amp; RECORDS</b>\n"
        f"• 🧠 Group AI: <b>{html.escape(ai_summary)}</b>\n"
        f"• 🤖 AutoQuiz: <b>{html.escape(aq_st)}</b>\n"
        f"• ✅ Approved: <b>{info['approved_members']}</b> | 🔇 Mutes: <b>{info['personal_mutes']}</b> | ⚠️ Warns: <b>{info['warnings']}</b>"
    )

    rows = [
        [
            InlineKeyboardButton("🛡 Guards & Quiet Hours", callback_data=f"{CALLBACK_PREFIX}gmod:{chat_id}:{back_page}"),
            InlineKeyboardButton("⚙️ Features & Topics", callback_data=f"{CALLBACK_PREFIX}gfeat:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton("🧠 Group AI Editor", callback_data=f"{CALLBACK_PREFIX}gai:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"✅ Approved ({info['approved_members']})", callback_data=f"{CALLBACK_PREFIX}gappr:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton("📜 Group Commands", callback_data=f"{CALLBACK_PREFIX}gcmds:{chat_id}:{back_page}"),
        ],
    ]
    if aq_configured:
        rows[-1].append(
            InlineKeyboardButton(
                f"🤖 AutoQuiz: {'ON' if aq_enabled else 'OFF'}",
                callback_data=f"{CALLBACK_PREFIX}gtog:aq:{chat_id}:{back_page}",
            )
        )
    rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}"),
        InlineKeyboardButton("🔙 Groups", callback_data=f"{CALLBACK_PREFIX}groups:{back_page}"),
        InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
    ])
    return text, InlineKeyboardMarkup(rows)


async def _render_group_commands_editor(chat_id: int, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    data = _read_json(OWNER_CMDS_FILE, {})
    all_cmds = data.get("__ALL_GROUPS__", [])
    if not isinstance(all_cmds, list) or not all_cmds:
        all_cmds = ["ban", "chup", "clear", "give", "info", "kick", "mute", "profile", "protect", "richest", "rts", "steal", "unban", "unmute", "warn", "yakeen"]
    g_cmds = data.get(str(chat_id))
    if not isinstance(g_cmds, list):
        g_cmds = list(all_cmds)
    enabled_set = set(g_cmds)

    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))
    text = (
        f"📜 <b>GROUP COMMANDS MANAGER</b>\n"
        f"👥 {title} (<code>{chat_id}</code>)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"Enabled: <b>{len(enabled_set)}/{len(all_cmds)}</b> commands.\n"
        "Tap any command to enable/disable it in this group:"
    )

    rows = []
    for i in range(0, len(all_cmds), 3):
        row = []
        for cmd in all_cmds[i : i + 3]:
            mark = "✅" if cmd in enabled_set else "❌"
            row.append(
                InlineKeyboardButton(
                    f"{mark} {cmd[:11]}",
                    callback_data=f"{CALLBACK_PREFIX}gcmd_tog:{cmd}:{chat_id}:{back_page}",
                )
            )
        rows.append(row)

    rows.append([InlineKeyboardButton("🔙 Group Cockpit", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}")])
    return text, InlineKeyboardMarkup(rows)


async def _render_group_mod_editor(chat_id: int, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))
    night_win = f"{_fmt_minute(info['night_start_minute'])} – {_fmt_minute(info['night_end_minute'])}"
    day_win = f"{_fmt_minute(info['day_start_minute'])} – {_fmt_minute(info['day_end_minute'])}"

    text = (
        f"🛡 <b>GUARDS &amp; QUIET HOURS EDITOR</b>\n"
        f"👥 {title} (<code>{chat_id}</code>)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🔇 <b>Total Silence:</b> {'🔴 ON' if info['total_silence'] else '⚪ OFF'}\n"
        f"• 🚨 <b>Emergency Mute:</b> {'🔴 ON' if info['emergency_mute'] else '⚪ OFF'}  "
        f"(Admins Exempt: {'✅' if info['emergency_admins_exempt'] else '❌'})\n"
        f"• 🌙 <b>Night Mode:</b> {'🌙 ON' if info['night_enabled'] else '⚪ OFF'}  |  <code>{night_win}</code>\n"
        f"• 🏫 <b>Class Mode:</b> {'🏫 ON' if info['day_enabled'] else '⚪ OFF'}  |  <code>{day_win}</code>"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🔇 Silence: {'ON' if info['total_silence'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gtog:ts:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"🚨 Emergency: {'ON' if info['emergency_mute'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gtog:em:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"👮 Em. Admins Exempt: {'ON' if info['emergency_admins_exempt'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gtog:em_adm:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"🌙 Night: {'ON' if info['night_enabled'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gtog:nm:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"🏫 Class: {'ON' if info['day_enabled'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gtog:cm:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton("⌨️ Edit Night Time", callback_data=f"{CALLBACK_PREFIX}ginput:night_win:{chat_id}:{back_page}"),
            InlineKeyboardButton("⌨️ Edit Class Time", callback_data=f"{CALLBACK_PREFIX}ginput:day_win:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton("🔔 Group Notifications ON/OFF", callback_data=f"oph:notify:{chat_id}:{back_page}"),
            InlineKeyboardButton("👑 Owner Phase", callback_data=f"oph:grp:{chat_id}:{back_page}"),
        ],
        [InlineKeyboardButton("🔙 Group Cockpit", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}")],
    ])
    return text, kb


async def _render_group_features_editor(chat_id: int, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))
    bio_g = _bio_link_group_enabled(chat_id)

    text = (
        f"⚙️ <b>FEATURES &amp; TOPICS EDITOR</b>\n"
        f"👥 {title} (<code>{chat_id}</code>)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• ✅ <b>Group Approved:</b> {'🟢 YES' if info['is_approved'] else '🔴 NO'}\n"
        f"• 👋 <b>Welcome Banner:</b> {'🟢 ON' if info['welcome_enabled'] else '🔴 OFF'}\n"
        f"• 👤 <b>Profile Card:</b> {'🟢 ON' if info['profile_enabled'] else '🔴 OFF'}\n"
        f"• 📢 <b>Yakeen Announce:</b> {'🟢 ON' if info['yakeen_announcement_enabled'] else '🔴 OFF'}\n"
        f"• 🔗 <b>Bio-Link Detector:</b> {'🟢 ON' if bio_g else '🔴 OFF'}\n\n"
        "🧵 <b>CONFIGURED FORUM TOPICS</b>\n"
        f"• Quiz Topic: <code>{info['quiz_thread_id'] or 'General'}</code>\n"
        f"• Live Leaderboard Topic: <code>{info['live_leaderboard_thread_id'] or 'General'}</code>\n"
        f"• Yakeen Topic: <code>{info['yakeen_announcement_thread_id'] or 'General'}</code>"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"✅ Approved: {'YES' if info['is_approved'] else 'NO'}", callback_data=f"{CALLBACK_PREFIX}gf_tog:is_approved:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"👋 Welcome: {'ON' if info['welcome_enabled'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gf_tog:welcome_enabled:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"👤 Profile: {'ON' if info['profile_enabled'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gf_tog:profile_enabled:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"📢 Yakeen: {'ON' if info['yakeen_announcement_enabled'] else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gf_tog:yakeen_announcement_enabled:{chat_id}:{back_page}"),
        ],
        [InlineKeyboardButton(f"🔗 Bio-Link Guard: {'ON' if bio_g else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gf_tog:bio_link:{chat_id}:{back_page}")],
        [
            InlineKeyboardButton("⌨️ Quiz Topic ID", callback_data=f"{CALLBACK_PREFIX}ginput:quiz_thread_id:{chat_id}:{back_page}"),
            InlineKeyboardButton("⌨️ LB Topic ID", callback_data=f"{CALLBACK_PREFIX}ginput:live_leaderboard_thread_id:{chat_id}:{back_page}"),
        ],
        [InlineKeyboardButton("⌨️ Yakeen Topic ID", callback_data=f"{CALLBACK_PREFIX}ginput:yakeen_announcement_thread_id:{chat_id}:{back_page}")],
        [InlineKeyboardButton("🔙 Group Cockpit", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}")],
    ])
    return text, kb


async def _render_group_ai_editor(chat_id: int, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.group_ai_settings import get_group_ai_modes
    modes = get_group_ai_modes(chat_id)
    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))

    text = (
        f"🧠 <b>GROUP AI PERSONALITY EDITOR</b>\n"
        f"👥 {title} (<code>{chat_id}</code>)\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• 💬 <b>Text AI:</b> {'🟢 ON' if modes.get('text') else '🔴 OFF'}\n"
        f"• 🗣 <b>GroupChatty:</b> {'🟢 ON' if modes.get('groupchatty') else '⚪ OFF'}\n"
        f"• 🔥 <b>Roast Mode:</b> {'🟢 ON' if modes.get('roastmode') else '⚪ OFF'}\n"
        f"• 😘 <b>Flirt Mode:</b> {'🟢 ON' if modes.get('flirtmode') else '⚪ OFF'}\n"
        f"• 💘 <b>UltraFlirt Mode:</b> {'🟢 ON' if modes.get('ultraflirtmode') else '⚪ OFF'}\n"
        f"• ⚡ <b>Jump-In:</b> {'🟢 ON' if modes.get('jumpin') else '⚪ OFF'}  |  "
        f"<b>Nudge:</b> {'🟢 ON' if modes.get('jumpinnudge') else '⚪ OFF'}  |  "
        f"<b>Nudge ×2:</b> {'🟢 ON' if modes.get('jumpin_nudge') else '⚪ OFF'}"
    )

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"💬 Text AI: {'🟢 ON' if modes.get('text') else '🔴 OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:text:{chat_id}:{back_page}")],
        [
            InlineKeyboardButton(f"🗣 Chatty: {'ON' if modes.get('groupchatty') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:groupchatty:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"🔥 Roast: {'ON' if modes.get('roastmode') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:roastmode:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"😘 Flirt: {'ON' if modes.get('flirtmode') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:flirtmode:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"💘 UltraFlirt: {'ON' if modes.get('ultraflirtmode') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:ultraflirtmode:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"⚡ JumpIn: {'ON' if modes.get('jumpin') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:jumpin:{chat_id}:{back_page}"),
            InlineKeyboardButton(f"👋 Nudge: {'ON' if modes.get('jumpinnudge') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:jumpinnudge:{chat_id}:{back_page}"),
        ],
        [
            InlineKeyboardButton(f"📂 Nudge ×2: {'ON' if modes.get('jumpin_nudge') else 'OFF'}", callback_data=f"{CALLBACK_PREFIX}gai_tog:jumpin_nudge:{chat_id}:{back_page}"),
        ],
        [InlineKeyboardButton("🔙 Group Cockpit", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}")],
    ])
    return text, kb


async def _render_group_approved_manager(chat_id: int, back_page: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.approved_members import list_approved_members
    members = await list_approved_members(chat_id)
    info = await asyncio.to_thread(_group_detail_sync, chat_id)
    title = html.escape(str(info["title"]))

    lines = [
        "✅ <b>APPROVED MEMBERS MANAGER</b>",
        f"👥 {title} (<code>{chat_id}</code>)",
        "━━━━━━━━━━━━━━━━━━━━",
        f"Total Approved: <b>{len(members)}</b>\n",
    ]
    rows = []
    if not members:
        lines.append("There are currently no approved members in this group.")
    else:
        for item in members[:12]:
            uid = int(item[0] if isinstance(item, (tuple, list)) else item.get("user_id", item))
            lines.append(f"• User ID: <code>{uid}</code>")
            rows.append([
                InlineKeyboardButton(f"❌ Unapprove {uid}", callback_data=f"{CALLBACK_PREFIX}gunappr:{chat_id}:{uid}:{back_page}")
            ])

    rows.append([InlineKeyboardButton("➕ Approve New User ID", callback_data=f"{CALLBACK_PREFIX}ginput:approve_uid:{chat_id}:{back_page}")])
    rows.append([InlineKeyboardButton("🔙 Group Cockpit", callback_data=f"{CALLBACK_PREFIX}gdetail:{chat_id}:{back_page}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_moderation(notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    ok, counts, _ = await asyncio.to_thread(
        _read_db_counts,
        (
            "total_silence_settings", "emergency_mute_settings", "group_quiet_mode_settings",
            "approved_group_members", "group_personal_mutes", "group_topic_mutes",
            "group_warnings", "banned_words", "ban_word_mutes", "group_spam_restrictions",
        ),
    )
    act = await asyncio.to_thread(_moderation_active_summary_sync)
    blk = _read_json(BLOCKS_FILE, {})
    blk_active = sum(1 for v in blk.values() if isinstance(v, dict) and v.get("active")) if isinstance(blk, dict) else 0
    rlock = _read_json(REACTION_LOCK_FILE, [])
    rlock_cnt = len(rlock) if isinstance(rlock, list) else 0

    head = f"{notice}\n\n" if notice else ""
    text = (
        head
        + "🛡 <b>MODERATION &amp; BLOCKS CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "⚡ <b>CURRENTLY ACTIVE</b>\n"
        f"• 🔇 Total Silence ON: <b>{act['total_silence']}</b> | 🚨 Emergency ON: <b>{act['emergency_mute']}</b>\n"
        f"• 🌙 Night ON: <b>{act['night_mode']}</b> | 🏫 Class ON: <b>{act['class_mode']}</b>\n"
        f"• 🧱 Active Block Rules: <b>{blk_active}</b> | 🔒 Reaction Locked Users: <b>{rlock_cnt}</b>\n\n"
        "📦 <b>DATABASE RECORDS</b>\n"
        + ("\n".join(f"• {k}: <b>{v:,}</b>" for k, v in counts.items()) if ok else "DB unavailable")
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🏘 Edit Group Guards (Groups Manager)", callback_data=CALLBACK_PREFIX + "groups:0")],
        [
            InlineKeyboardButton("🔓 Disable ALL Silence", callback_data=CALLBACK_PREFIX + "act:all_silence_off"),
            InlineKeyboardButton("🔓 Disable ALL Emergency", callback_data=CALLBACK_PREFIX + "act:all_em_off"),
        ],
        [
            InlineKeyboardButton("🧹 Clear Reaction Locks", callback_data=CALLBACK_PREFIX + "act:clear_rlock"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "moderation"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ],
    ])
    return text, kb


async def _render_autoquiz_hub() -> tuple[str, InlineKeyboardMarkup]:
    try:
        from app.services.autoquiz_daily import get_config as aq_get_config, _format_time, _schedule_summary, WEEKDAY_NAMES
        root = await aq_get_config()
        master = root.get("global_enabled", True)
        groups = root.get("groups") or {}
        today = WEEKDAY_NAMES[datetime.now(IST).weekday()]
        lines = [
            "🤖 <b>AUTOQUIZ HUB</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"🌐 <b>Master Switch:</b> {'🟢 ACTIVE' if master else '🔴 PAUSED'}",
            f"👥 <b>Configured Groups:</b> {len(groups)}  |  Today: <b>{today}</b>\n",
        ]
        rows = [
            [InlineKeyboardButton(
                "🔴 Pause AutoQuiz Master" if master else "🟢 Resume AutoQuiz Master",
                callback_data=CALLBACK_PREFIX + "act:aq_master_hub",
            )]
        ]
        for gkey, g in list(groups.items())[:8]:
            st = "🟢" if g.get("enabled") else "🔴"
            t = html.escape(str(g.get("group_title") or gkey))
            lines.append(
                f"{st} <b>{t}</b> — {_format_time(g['time_ist'])} IST ({g['question_count']}Q, {g['seconds_per_question']}s)\n"
                f"   📅 {today}: {html.escape(_schedule_summary(g, today, short=True))}"
            )
            rows.append([
                InlineKeyboardButton(
                    f"{st} Toggle {str(g.get('group_title') or gkey)[:22]}",
                    callback_data=f"{CALLBACK_PREFIX}act:aq_gtog:{gkey}",
                )
            ])
        lines.append("\n<i>Full weekly chapter/time editor ke liye <code>/autoquiz</code> please enter.</i>")
        rows.append([
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "autoquiz"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ])
        return "\n".join(lines), InlineKeyboardMarkup(rows)
    except Exception as exc:
        return f"🤖 <b>AUTOQUIZ HUB</b>\n\nError: <code>{html.escape(str(exc))}</code>", InlineKeyboardMarkup([
            [InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home")]
        ])


async def _render_quizzes() -> tuple[str, InlineKeyboardMarkup]:
    ok, counts, _ = await asyncio.to_thread(
        _read_db_counts,
        ("question_bank", "quizzes", "questions", "quiz_runs", "quiz_attempts", "question_responses", "autoquiz_jobs"),
    )
    subs = await asyncio.to_thread(_library_subject_breakdown_sync)
    runs = await asyncio.to_thread(_quiz_run_status_breakdown_sync)

    lines = [
        "📝 <b>QUIZZES &amp; QUESTION LIBRARY</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• 📚 Question Bank: <b>{counts.get('question_bank', 0):,}</b>",
        f"• 📝 Quizzes: <b>{counts.get('quizzes', 0):,}</b>  |  Questions: <b>{counts.get('questions', 0):,}</b>",
        f"• 🎯 Attempts: <b>{counts.get('quiz_attempts', 0):,}</b>  |  Responses: <b>{counts.get('question_responses', 0):,}</b>",
        f"• ⚙️ AutoQuiz Jobs: <b>{counts.get('autoquiz_jobs', 0):,}</b>",
    ]
    if runs:
        lines.append("\n🚀 <b>Quiz Runs:</b> " + " | ".join(f"{k}: <b>{v}</b>" for k, v in runs.items()))
    if subs:
        lines.append("\n📚 <b>LIBRARY SUBJECTS</b>")
        for s, c in subs:
            lines.append(f"• {html.escape(s)}: <b>{c:,}</b> Qs")

    return "\n".join(lines), InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "quizzes"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ]
    ])


async def _render_ai() -> tuple[str, InlineKeyboardMarkup]:
    ok, counts, _ = await asyncio.to_thread(_read_db_counts, ("ai_memory", "ai_group_context", "group_ai_memory"))
    dm_ai = _dm_ai_enabled()
    g_ai = _read_json(GROUP_AI_FILE, {})
    doubt = _read_json(DOUBT_SOLVER_FILE, {})
    doubt_on = bool(isinstance(doubt, dict) and doubt.get("enabled"))

    usage = _read_json(AI_USAGE_FILE, {})
    u_date = usage.get("utc_date", "N/A") if isinstance(usage, dict) else "N/A"
    u_provs = usage.get("providers", {}) if isinstance(usage, dict) else {}
    u_lines = [
        f"  • {k}: req=<b>{v.get('requests', 0)}</b>, ok=<b>{v.get('success', 0)}</b>, fail=<b>{v.get('failures', 0)}</b>"
        for k, v in u_provs.items() if isinstance(v, dict)
    ]

    ak = _read_json(API_KEYS_FILE, {})
    ak_summary = ", ".join(f"{k}: {len(v)}" for k, v in ak.items() if hasattr(v, "__len__")) if isinstance(ak, dict) else "N/A"

    text = (
        "🧠 <b>AI, KEYS &amp; DOUBT SOLVER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• 💬 <b>DM AI:</b> {'🟢 ON' if dm_ai else '🔴 OFF'}  |  ❓ <b>Doubt Solver:</b> {'🟢 ON' if doubt_on else '🔴 OFF'}\n"
        f"• 👥 <b>Group AI Configs:</b> {len(g_ai) if isinstance(g_ai, dict) else 0} groups\n"
        f"• 🔑 <b>Stored Keys (counts only):</b> {html.escape(ak_summary or 'None')}\n\n"
        f"📈 <b>AI USAGE ({html.escape(str(u_date))})</b>\n"
        + ("\n".join(u_lines) if u_lines else "  • No usage logged yet")
        + "\n\n🗄 <b>AI MEMORY TABLES</b>\n"
        + ("\n".join(f"• {k}: <b>{v:,}</b>" for k, v in counts.items()) if ok and counts else "• No AI tables")
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"💬 DM AI: {'ON' if dm_ai else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:dm_ai_ai"),
            InlineKeyboardButton(f"❓ Doubt: {'ON' if doubt_on else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:doubt_ai"),
        ],
        [InlineKeyboardButton("🏘 Edit Group AI Personalities", callback_data=CALLBACK_PREFIX + "groups:0")],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "ai"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ],
    ])
    return text, kb


async def _render_global_switches() -> tuple[str, InlineKeyboardMarkup]:
    al = _get_bool_json(AUTOLEAVE_FILE)
    dm_ai = _dm_ai_enabled()
    reb = _get_bool_json(REBRAND_UPLOAD_FILE)
    bio = _get_bool_json(BIO_LINK_FILE, default=True)
    tag = _get_bool_json(TAG_MENTION_FILE)
    doubt = _get_bool_json(DOUBT_SOLVER_FILE)
    qr = _get_bool_json(QUIZ_READER_FILE)
    aq_master = True
    try:
        from app.services.autoquiz_daily import get_config as aq_get_config
        aq_master = bool((await aq_get_config()).get("global_enabled", True))
    except Exception:
        pass

    text = (
        "⚙️ <b>GLOBAL MASTER SWITCHES</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Toggle all global bot features on or off with one tap:\n\n"
        f"• 🚪 <b>Auto-Leave Unapproved:</b> {'🟢 ON' if al else '🔴 OFF'}\n"
        f"• 💬 <b>DM AI Replies:</b> {'🟢 ON' if dm_ai else '🔴 OFF'}\n"
        f"• 🔗 <b>Bio-Link Detector:</b> {'🟢 ON' if bio else '🔴 OFF'}\n"
        f"• 🏷 <b>Tag / Mention Guard:</b> {'🟢 ON' if tag else '🔴 OFF'}\n"
        f"• ❓ <b>Doubt Solver:</b> {'🟢 ON' if doubt else '🔴 OFF'}\n"
        f"• 📖 <b>Quiz Reader:</b> {'🟢 ON' if qr else '🔴 OFF'}\n"
        f"• ♻️ <b>Rebrand File Uploads:</b> {'🟢 ON' if reb else '🔴 OFF'}\n"
        f"• 🤖 <b>AutoQuiz Master:</b> {'🟢 ON' if aq_master else '🔴 PAUSED'}"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🚪 AutoLeave: {'ON' if al else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:autoleave"),
            InlineKeyboardButton(f"💬 DM AI: {'ON' if dm_ai else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:dm_ai"),
        ],
        [
            InlineKeyboardButton(f"🔗 BioLink: {'ON' if bio else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:biolink"),
            InlineKeyboardButton(f"🏷 TagGuard: {'ON' if tag else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:tagguard"),
        ],
        [
            InlineKeyboardButton(f"❓ Doubt: {'ON' if doubt else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:doubt"),
            InlineKeyboardButton(f"📖 QuizReader: {'ON' if qr else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:quiz_reader_g"),
        ],
        [
            InlineKeyboardButton(f"♻️ Rebrand: {'ON' if reb else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:rebrand"),
            InlineKeyboardButton(f"🤖 AutoQuiz: {'ON' if aq_master else 'OFF'}", callback_data=CALLBACK_PREFIX + "act:aq_master"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "global"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ],
    ])
    return text, kb


async def _render_health() -> tuple[str, InlineKeyboardMarkup]:
    ok, counts, db_msg = await asyncio.to_thread(
        _read_db_counts,
        ("users", "groups", "quizzes", "question_bank", "quiz_runs", "quiz_attempts"),
    )
    db_size = f"{DB_PATH.stat().st_size / (1024**2):.2f} MiB" if DB_PATH.exists() else "N/A"
    wal_path = ROOT / "quiz_bot.db-wal"
    wal_size = f"{wal_path.stat().st_size / (1024**2):.2f} MiB" if wal_path.exists() else "0.00 MiB"
    sup = await asyncio.to_thread(_supervisor_summary)
    disk = await asyncio.to_thread(_disk_summary)

    text = (
        "🩺 <b>SYSTEM &amp; DATABASE HEALTH</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• ⚡ <b>Supervisor:</b> {sup}\n"
        f"• 🐍 <b>Python:</b> {sys.version.split()[0]}\n"
        f"• ⏱ <b>Uptime:</b> {_format_uptime()}\n"
        f"• 💾 <b>Storage:</b> {disk}\n\n"
        f"🗄 <b>DATABASE ({'🟢 ' + db_msg if ok else '🔴 ' + db_msg})</b>\n"
        f"• Main DB: <b>{db_size}</b>  |  WAL: <b>{wal_size}</b>\n"
        + "\n".join(f"• {k}: <b>{v:,}</b>" for k, v in counts.items())
    )
    return text, InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "health"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ]
    ])


async def _render_backups() -> tuple[str, InlineKeyboardMarkup]:
    bks = await asyncio.to_thread(_backups_list_sync)
    logs = await asyncio.to_thread(_logs_summary_sync)
    text = (
        "💾 <b>BACKUPS &amp; LOGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<b>Recent Backups:</b>\n"
        f"{bks}\n\n"
        "<b>Log Health:</b>\n"
        f"{logs}"
    )
    return text, InlineKeyboardMarkup([
        [InlineKeyboardButton("💾 Create Instant DB Backup Now", callback_data=CALLBACK_PREFIX + "act:backup_now")],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data=CALLBACK_PREFIX + "backups"),
            InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home"),
        ],
    ])


async def _render_actions(notice: str = "") -> tuple[str, InlineKeyboardMarkup]:
    head = f"{notice}\n\n" if notice else ""
    text = (
        head
        + "⚡ <b>MAINTENANCE &amp; CORRECTION TOOLS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>Refresh All Caches:</b> Immediately syncs Total Silence, Quiet Mode &amp; Emergency Mute caches.\n"
        "• <b>Instant DB Backup:</b> Saves a safe SQLite online backup to <code>~/elisha_backups/</code>.\n"
        "• <b>Cancel Pending Quizzes:</b> Cancels only scheduled (not yet started) quiz runs."
    )
    return text, InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Refresh All Runtime Caches", callback_data=CALLBACK_PREFIX + "act:refresh_caches")],
        [InlineKeyboardButton("💾 Create Instant DB Backup", callback_data=CALLBACK_PREFIX + "act:backup_now")],
        [InlineKeyboardButton("🗑 Cancel Pending Quiz Runs", callback_data=CALLBACK_PREFIX + "act:cancel_runs")],
        [InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home")],
    ])


async def _render_help() -> tuple[str, InlineKeyboardMarkup]:
    text = (
        "❓ <b>ELISHA COMPLETE DASHBOARD HELP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "• <b>🏘 Groups A-Z:</b> Har group ke 5 live editors — Guards/Quiet Hours, Features/Topics, Group AI, Approved Members, aur Group Commands.\n"
        "• <b>🎨 UI &amp; Studio:</b> /start welcome text editor, Quiz Reader toggle, Shayari topics manager.\n"
        "• <b>🛡 Moderation &amp; Blocks:</b> Active guards, panic off buttons, reaction lock cleanup.\n"
        "• <b>🧠 AI, Keys &amp; Doubt:</b> Live AI usage stats, key counts, DM AI &amp; Doubt Solver toggles.\n"
        "• <b>⚙️ Global Switches:</b> 8 bot-wide master toggles.\n"
        "• <b>⚡ Maintenance:</b> Cache sync, online DB backup, cancel pending quiz runs."
    )
    return text, InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data=CALLBACK_PREFIX + "home")]])


# ============================================================
# LIVE ACTION EXECUTORS
# ============================================================

async def _toggle_group_guard(kind: str, chat_id: int, bot) -> str:
    # ELISHA_OWNER_DASH_SYNC_V2
    from app.services.owner_mod_sync import toggle_synced_guard as _sync_toggle
    _res = await _sync_toggle(kind, chat_id, bot)
    return str(_res.get('summary') or 'Updated')

    if kind == "ts":
        from app.services.total_silence_service import get_total_silence_state, set_total_silence_state
        cur = await get_total_silence_state(chat_id)
        await set_total_silence_state(chat_id, not cur)
        try:
            from app.handlers.total_silence import refresh_total_silence_cache
            await refresh_total_silence_cache(bot)
        except Exception:
            pass
        return "Silence updated"

    if kind in ("em", "em_adm"):
        from app.services.emergency_mute_service import get_group_emergency_state, set_group_emergency_mute
        _has, enabled, admins_exempt = await get_group_emergency_state(chat_id)
        if kind == "em":
            await set_group_emergency_mute(chat_id, not enabled, admins_exempt=admins_exempt)
        else:
            await set_group_emergency_mute(chat_id, enabled, admins_exempt=not admins_exempt)
        try:
            from app.handlers.group_access import refresh_topic_mute_cache
            await refresh_topic_mute_cache()
        except Exception:
            pass
        return "Emergency updated"

    if kind in ("nm", "cm"):
        from app.services.quiet_mode_service import (
            get_group_quiet_mode,
            update_group_quiet_mode,
            refresh_quiet_mode_cache,
        )
        cfg = await get_group_quiet_mode(chat_id)
        if kind == "nm":
            await update_group_quiet_mode(chat_id, night_enabled=not bool(cfg.get("night_enabled")))
        else:
            await update_group_quiet_mode(chat_id, day_enabled=not bool(cfg.get("day_enabled")))
        await refresh_quiet_mode_cache()
        return "Quiet mode updated"

    if kind == "aq":
        from app.services.autoquiz_daily import get_config as aq_get_config, update_group_config
        root = await aq_get_config()
        g = (root.get("groups") or {}).get(str(chat_id))
        if g:
            await update_group_config(chat_id, enabled=not bool(g.get("enabled")))
        return "AutoQuiz updated"

    return "Updated"


async def _disable_all_guard_sync(table: str) -> int:
    if not DB_PATH.exists():
        return 0
    with _rw_connect() as conn:
        cur = conn.execute(f'UPDATE "{table}" SET enabled = 0 WHERE enabled = 1')
        conn.commit()
        return int(cur.rowcount or 0)


async def _refresh_all_caches(bot) -> str:
    done = []
    try:
        from app.handlers.group_access import refresh_topic_mute_cache
        await refresh_topic_mute_cache()
        done.append("Emergency/Topic")
    except Exception:
        pass
    try:
        from app.services.quiet_mode_service import refresh_quiet_mode_cache
        await refresh_quiet_mode_cache()
        done.append("QuietMode")
    except Exception:
        pass
    try:
        from app.handlers.total_silence import refresh_total_silence_cache
        await refresh_total_silence_cache(bot)
        done.append("TotalSilence")
    except Exception:
        pass
    return "✅ Refreshed caches: " + (", ".join(done) if done else "none")


def _create_instant_db_backup_sync() -> str:
    if not DB_PATH.exists():
        return "❌ quiz_bot.db not found."
    HOME_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y%m%d_%H%M%S")
    dest = HOME_BACKUP_DIR / f"quiz_bot_manual_{stamp}.db"
    src_conn = sqlite3.connect(str(DB_PATH))
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    sz = dest.stat().st_size / (1024**2)
    return f"✅ Backup created: <code>{dest.name}</code> ({sz:.2f} MiB)"


# ============================================================
# TELEGRAM HANDLERS & REGISTRATION
# ============================================================

async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup | None) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and query.message:
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def owner_dashboard_command(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    if not _owner_private(update, owner_id):
        return
    context.user_data.pop("dash_awaiting_input", None)
    if update.effective_message:
        text, kb = await _render_home()
        await update.effective_message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def owner_dashboard_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    if not _owner_private(update, owner_id):
        return
    pending = context.user_data.get("dash_awaiting_input")
    if not isinstance(pending, dict):
        return
    msg = update.effective_message
    if not msg or not msg.text:
        return

    raw = msg.text.strip()
    kind = pending["kind"]
    chat_id = int(pending.get("chat_id", 0))
    back_page = int(pending.get("page", 0))

    if kind == "start_ui":
        if len(raw) < 5:
            await msg.reply_text("❌ Welcome text must be at least 5 characters long.")
            return
        _write_json(START_UI_FILE, {"text": raw})
        context.user_data.pop("dash_awaiting_input", None)
        text, kb = await _render_studio()
        await msg.reply_text("✅ <b>/start Welcome Text updated!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        return

    if kind in ("night_win", "day_win"):
        parsed = _parse_time_window(raw)
        if not parsed:
            await msg.reply_text("❌ Invalid range. Example: <code>11PM-6AM</code> ya <code>23:00-06:00</code>", parse_mode="HTML")
            return
        from app.services.quiet_mode_service import update_group_quiet_mode, refresh_quiet_mode_cache
        if kind == "night_win":
            await update_group_quiet_mode(chat_id, night_start_minute=parsed[0], night_end_minute=parsed[1])
        else:
            await update_group_quiet_mode(chat_id, day_start_minute=parsed[0], day_end_minute=parsed[1])
        await refresh_quiet_mode_cache()
        context.user_data.pop("dash_awaiting_input", None)
        text, kb = await _render_group_mod_editor(chat_id, back_page)
        await msg.reply_text("✅ <b>Time window updated!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        return

    if kind in ("quiz_thread_id", "live_leaderboard_thread_id", "yakeen_announcement_thread_id"):
        try:
            val = int(raw)
            if val < 0:
                raise ValueError
        except Exception:
            await msg.reply_text("❌ Enter a numeric Topic ID (use <code>0</code>).", parse_mode="HTML")
            return
        await asyncio.to_thread(_update_group_column_sync, chat_id, kind, (val if val > 0 else None))
        context.user_data.pop("dash_awaiting_input", None)
        text, kb = await _render_group_features_editor(chat_id, back_page)
        await msg.reply_text("✅ <b>Topic ID updated!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        return

    if kind == "approve_uid":
        try:
            uid = int(raw)
            if uid <= 0:
                raise ValueError
        except Exception:
            await msg.reply_text("❌ Please enter a valid numeric Telegram User ID.")
            return
        from app.services.approved_members import set_approved_member
        await set_approved_member(chat_id, uid, owner_id, approved=True)
        context.user_data.pop("dash_awaiting_input", None)
        text, kb = await _render_group_approved_manager(chat_id, back_page)
        await msg.reply_text(f"✅ User <code>{uid}</code> approved!\n\n" + text, reply_markup=kb, parse_mode="HTML")
        return

    context.user_data.pop("dash_awaiting_input", None)


async def owner_dashboard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    query = update.callback_query
    if query is None or not _owner_private(update, owner_id):
        return
    data = query.data or ""
    if not data.startswith(CALLBACK_PREFIX):
        await query.answer()
        return

    route = data[len(CALLBACK_PREFIX):]
    if route == "noop":
        await query.answer()
        return
    if route == "close":
        await query.answer()
        context.user_data.pop("dash_awaiting_input", None)
        try:
            await query.delete_message()
        except Exception:
            await _safe_edit(query, "✅ Dashboard closed.", None)
        return

    await query.answer()
    context.user_data.pop("dash_awaiting_input", None)

    # ---- Top-level Pages ----
    if route in ("home", "refresh"):
        text, kb = await _render_home()
        await _safe_edit(query, text, kb)
        return
    if route == "studio":
        text, kb = await _render_studio()
        await _safe_edit(query, text, kb)
        return
    if route == "shayari":
        text, kb = await _render_shayari_manager()
        await _safe_edit(query, text, kb)
        return
    if route.startswith("groups:"):
        text, kb = await _render_groups_list(int(route.split(":", 1)[1]))
        await _safe_edit(query, text, kb)
        return
    if route == "moderation":
        text, kb = await _render_moderation()
        await _safe_edit(query, text, kb)
        return
    if route == "autoquiz":
        text, kb = await _render_autoquiz_hub()
        await _safe_edit(query, text, kb)
        return
    if route == "quizzes":
        text, kb = await _render_quizzes()
        await _safe_edit(query, text, kb)
        return
    if route == "ai":
        text, kb = await _render_ai()
        await _safe_edit(query, text, kb)
        return
    if route == "global":
        text, kb = await _render_global_switches()
        await _safe_edit(query, text, kb)
        return
    if route == "health":
        text, kb = await _render_health()
        await _safe_edit(query, text, kb)
        return
    if route == "backups":
        text, kb = await _render_backups()
        await _safe_edit(query, text, kb)
        return
    if route == "actions":
        text, kb = await _render_actions()
        await _safe_edit(query, text, kb)
        return
    if route == "help":
        text, kb = await _render_help()
        await _safe_edit(query, text, kb)
        return

    # ---- Per-Group Cockpit & Editors ----
    if route.startswith("gdetail:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_detail(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return
    if route.startswith("gmod:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_mod_editor(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return
    if route.startswith("gfeat:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_features_editor(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return
    if route.startswith("gai:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_ai_editor(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return
    if route.startswith("gappr:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_approved_manager(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return
    if route.startswith("gcmds:"):
        _, gid_s, pg_s = route.split(":")
        text, kb = await _render_group_commands_editor(int(gid_s), int(pg_s))
        await _safe_edit(query, text, kb)
        return

    if route.startswith("gcmd_tog:"):
        _, cmd, gid_s, pg_s = route.split(":")
        gid, pg = int(gid_s), int(pg_s)
        cfg = _read_json(OWNER_CMDS_FILE, {})
        if not isinstance(cfg, dict):
            cfg = {}
        all_cmds = cfg.get("__ALL_GROUPS__", [])
        g_cmds = cfg.get(str(gid))
        if not isinstance(g_cmds, list):
            g_cmds = list(all_cmds)
        if cmd in g_cmds:
            g_cmds = [c for c in g_cmds if c != cmd]
        else:
            g_cmds.append(cmd)
        cfg[str(gid)] = sorted(set(g_cmds))
        _write_json(OWNER_CMDS_FILE, cfg)
        text, kb = await _render_group_commands_editor(gid, pg)
        await _safe_edit(query, text, kb)
        return

    if route.startswith("gtog:"):
        _, kind, gid_s, pg_s = route.split(":")
        gid, pg = int(gid_s), int(pg_s)
        try:
            await _toggle_group_guard(kind, gid, context.bot)
        except Exception as exc:
            await query.answer(f"Failed: {exc}", show_alert=True)
        text, kb = await (_render_group_detail(gid, pg) if kind == "aq" else _render_group_mod_editor(gid, pg))
        await _safe_edit(query, text, kb)
        return

    if route.startswith("gf_tog:"):
        _, col, gid_s, pg_s = route.split(":")
        gid, pg = int(gid_s), int(pg_s)
        if col == "bio_link":
            _toggle_bio_link_group(gid)
        else:
            info = await asyncio.to_thread(_group_detail_sync, gid)
            cur = bool(info.get(col, False))
            await asyncio.to_thread(_update_group_column_sync, gid, col, int(not cur))
        text, kb = await _render_group_features_editor(gid, pg)
        await _safe_edit(query, text, kb)
        return

    if route.startswith("gai_tog:"):
        _, mode, gid_s, pg_s = route.split(":")
        gid, pg = int(gid_s), int(pg_s)
        from app.services.group_ai_settings import get_group_ai_modes, set_group_ai_enabled, toggle_group_ai_mode
        if mode == "text":
            cur = bool(get_group_ai_modes(gid).get("text"))
            set_group_ai_enabled(gid, not cur)
        else:
            toggle_group_ai_mode(gid, mode)
        text, kb = await _render_group_ai_editor(gid, pg)
        await _safe_edit(query, text, kb)
        return

    if route.startswith("gunappr:"):
        _, gid_s, uid_s, pg_s = route.split(":")
        gid, uid, pg = int(gid_s), int(uid_s), int(pg_s)
        from app.services.approved_members import set_approved_member
        await set_approved_member(gid, uid, owner_id, approved=False)
        text, kb = await _render_group_approved_manager(gid, pg)
        await _safe_edit(query, text, kb)
        return

    if route.startswith("ginput:"):
        _, kind, gid_s, pg_s = route.split(":")
        gid, pg = int(gid_s), int(pg_s)
        context.user_data["dash_awaiting_input"] = {"kind": kind, "chat_id": gid, "page": pg}
        prompts = {
            "start_ui": "👋 <b>Send New /start Welcome Text:</b>\nYou can use <code>{first_name}</code> placeholder.",
            "night_win": "🌙 <b>Type Night Mode Window (IST):</b>\nExamples: <code>11PM-6AM</code> or <code>22:30-05:30</code>",
            "day_win": "🏫 <b>Type Class Mode Window (IST):</b>\nExamples: <code>9AM-5PM</code> or <code>08:00-14:00</code>",
            "quiz_thread_id": "🧵 <b>Type Quiz Topic ID:</b>\nEnter a number (<code>0</code> for General)",
            "live_leaderboard_thread_id": "🏆 <b>Type Live Leaderboard Topic ID:</b>\nEnter a number (<code>0</code> for General)",
            "yakeen_announcement_thread_id": "📢 <b>Type Yakeen Announcement Topic ID:</b>\nEnter a number (<code>0</code> for General)",
            "approve_uid": "✅ <b>Type Telegram User ID to Approve:</b>\nExample: <code>1234567890</code>",
        }
        cancel_cb = CALLBACK_PREFIX + ("studio" if kind == "start_ui" else f"gdetail:{gid}:{pg}")
        await _safe_edit(
            query,
            prompts.get(kind, "Type value:"),
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=cancel_cb)]]),
        )
        return

    # ---- Global, Studio & Maintenance Actions ----
    if route == "act:autoleave":
        _set_bool_json(AUTOLEAVE_FILE, not _get_bool_json(AUTOLEAVE_FILE))
        text, kb = await _render_global_switches()
        await _safe_edit(query, text, kb)
        return
    if route in ("act:dm_ai", "act:dm_ai_ai"):
        _set_dm_ai(not _dm_ai_enabled())
        text, kb = await (_render_ai() if route.endswith("_ai") else _render_global_switches())
        await _safe_edit(query, text, kb)
        return
    if route == "act:biolink":
        _set_bool_json(BIO_LINK_FILE, not _get_bool_json(BIO_LINK_FILE, default=True))
        text, kb = await _render_global_switches()
        await _safe_edit(query, text, kb)
        return
    if route == "act:tagguard":
        _set_bool_json(TAG_MENTION_FILE, not _get_bool_json(TAG_MENTION_FILE))
        text, kb = await _render_global_switches()
        await _safe_edit(query, text, kb)
        return
    if route in ("act:doubt", "act:doubt_ai"):
        _set_bool_json(DOUBT_SOLVER_FILE, not _get_bool_json(DOUBT_SOLVER_FILE))
        text, kb = await (_render_ai() if route.endswith("_ai") else _render_global_switches())
        await _safe_edit(query, text, kb)
        return
    if route in ("act:quiz_reader", "act:quiz_reader_g"):
        _set_bool_json(QUIZ_READER_FILE, not _get_bool_json(QUIZ_READER_FILE))
        text, kb = await (_render_global_switches() if route.endswith("_g") else _render_studio())
        await _safe_edit(query, text, kb)
        return
    if route.startswith("act:sh_tog:"):
        idx = int(route.split(":", 2)[2])
        sh = _read_json(SHAYARI_FILE, {})
        if isinstance(sh, dict):
            keys = list(sh.keys())
            if 0 <= idx < len(keys) and isinstance(sh[keys[idx]], dict):
                sh[keys[idx]]["enabled"] = not bool(sh[keys[idx]].get("enabled"))
                _write_json(SHAYARI_FILE, sh)
        text, kb = await _render_shayari_manager()
        await _safe_edit(query, text, kb)
        return
    if route == "act:rebrand":
        _set_bool_json(REBRAND_UPLOAD_FILE, not _get_bool_json(REBRAND_UPLOAD_FILE))
        text, kb = await _render_global_switches()
        await _safe_edit(query, text, kb)
        return
    if route in ("act:aq_master", "act:aq_master_hub"):
        try:
            from app.services.autoquiz_daily import get_config as aq_get_config, save_root_config
            r = await aq_get_config()
            new_st = not r.get("global_enabled", True)
            await save_root_config(lambda cfg: cfg.__setitem__("global_enabled", new_st))
        except Exception:
            pass
        text, kb = await (_render_autoquiz_hub() if route.endswith("_hub") else _render_global_switches())
        await _safe_edit(query, text, kb)
        return
    if route.startswith("act:aq_gtog:"):
        gkey = route.split(":", 2)[2]
        try:
            from app.services.autoquiz_daily import get_config as aq_get_config, update_group_config
            r = await aq_get_config()
            g = (r.get("groups") or {}).get(gkey)
            if g:
                await update_group_config(gkey, enabled=not bool(g.get("enabled")))
        except Exception:
            pass
        text, kb = await _render_autoquiz_hub()
        await _safe_edit(query, text, kb)
        return
    if route == "act:all_silence_off":
        cnt = await _disable_all_guard_sync("total_silence_settings")
        await _refresh_all_caches(context.bot)
        text, kb = await _render_moderation(f"🔓 Disabled Total Silence in <b>{cnt}</b> group(s).")
        await _safe_edit(query, text, kb)
        return
    if route == "act:all_em_off":
        cnt = await _disable_all_guard_sync("emergency_mute_settings")
        await _refresh_all_caches(context.bot)
        text, kb = await _render_moderation(f"🔓 Disabled Emergency Mute in <b>{cnt}</b> record(s).")
        await _safe_edit(query, text, kb)
        return
    if route == "act:clear_rlock":
        _write_json(REACTION_LOCK_FILE, [])
        text, kb = await _render_moderation("🧹 Cleared all Reaction Lock users.")
        await _safe_edit(query, text, kb)
        return
    if route == "act:refresh_caches":
        msg = await _refresh_all_caches(context.bot)
        text, kb = await _render_actions(msg)
        await _safe_edit(query, text, kb)
        return
    if route == "act:backup_now":
        msg = await asyncio.to_thread(_create_instant_db_backup_sync)
        text, kb = await _render_actions(msg)
        await _safe_edit(query, text, kb)
        return
    if route == "act:cancel_runs":
        try:
            from app.services.autoquiz_daily import _cancel_all_scheduled_quiz_runs
            cnt = await _cancel_all_scheduled_quiz_runs()
            msg = f"🗑️ Cancelled <b>{cnt}</b> pending quiz run(s)."
        except Exception as exc:
            msg = f"❌ Failed: <code>{html.escape(str(exc))}</code>"
        text, kb = await _render_actions(msg)
        await _safe_edit(query, text, kb)
        return

    text, kb = await _render_home()
    await _safe_edit(query, text, kb)


def register_owner_dashboard(application, owner_id: int) -> None:
    """Register additive owner-only /dashboard handlers."""
    async def command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await owner_dashboard_command(update, context, owner_id)

    async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await owner_dashboard_callback(update, context, owner_id)

    async def text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await owner_dashboard_text_input(update, context, owner_id)

    application.add_handler(CommandHandler("dashboard", command, filters=filters.ChatType.PRIVATE), group=10)
    application.add_handler(CallbackQueryHandler(callback, pattern=r"^elisha_owner:"), group=10)
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(owner_id),
            text_input,
        ),
        group=10,
    )


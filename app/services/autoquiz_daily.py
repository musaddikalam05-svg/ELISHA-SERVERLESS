"""
ELISHA Daily AutoQuiz v2 (Multi-Group + Easy & Advanced Control Center)
-----------------------------------------------------------------------
Persistent multi-group Daily AutoQuiz automation without changing the
existing database schema or modifying existing database records.

Settings live in autoquiz_daily_config.json beside bot.py (auto-migrates v1 -> v2).
Quiz creation and quiz-run scheduling reuse QuizService, QuizRunService,
and QuizRunScheduler.
"""

from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
import copy
import html
import json
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from sqlalchemy import select, text, update as sql_update
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.models.quiz import Quiz
from app.models.quiz_run import QuizRun
from app.neet_chapters import NEET_CHAPTERS_BY_SUBJECT
from app.repositories.quiz_run_repository import QuizRunRepository
from app.services.quiz_run_service import QuizRunService
from app.services.quiz_service import QuizService

IST = ZoneInfo("Asia/Kolkata")
WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
WEEKDAY_NAMES = {
    0: "MON",
    1: "TUE",
    2: "WED",
    3: "THU",
    4: "FRI",
    5: "SAT",
    6: "SUN",
}

SUBJECT_ALIASES = {
    "PHYSICS": "Physics",
    "BOTANY": "Botany",
    "ZOOLOGY": "Zoology",
    "CHEMISTRY": "Chemistry",
    "PHYSICAL CHEMISTRY": "Physical Chemistry",
    "INORGANIC CHEMISTRY": "Inorganic Chemistry",
    "ORGANIC CHEMISTRY": "Organic Chemistry",
    "PC": "Physical Chemistry",
    "IOC": "Inorganic Chemistry",
    "OC": "Organic Chemistry",
    "MIXED": "PCBZ",
    "PCBZ": "PCBZ",
}

CHEMISTRY_SUBJECTS = (
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
)

DEFAULT_COUNT = 45
DEFAULT_TIMER = 60
DEFAULT_GENERATION_LEAD_MINUTES = 45
DEFAULT_TITLE_TEMPLATE = "{DAY} QUIZ • {DATE}"
CHAPTERS_PER_PAGE = 8

_BASE = Path(__file__).resolve().parents[2]
CONFIG_PATH = _BASE / "autoquiz_daily_config.json"
_LOCK = asyncio.Lock()


# ============================================================
# CONFIG & MULTI-GROUP STORAGE (v2 with automatic v1 migration)
# ============================================================

def _empty_schedule() -> dict:
    return {day: {"items": []} for day in WEEKDAYS}


def _clean_schedule(raw_schedule) -> dict:
    clean = _empty_schedule()
    if not isinstance(raw_schedule, dict):
        return clean
    for day in WEEKDAYS:
        value = raw_schedule.get(day)
        items = []
        if isinstance(value, dict) and isinstance(value.get("items"), list):
            for item in value.get("items", []):
                if not isinstance(item, dict):
                    continue
                subject = str(item.get("subject") or "").strip()
                chapter = str(item.get("chapter") or "").strip()
                if subject and subject.upper() != "OFF" and chapter:
                    items.append({"subject": subject, "chapter": chapter})
        elif isinstance(value, dict):
            subject = str(value.get("subject") or "").strip()
            chapter = str(value.get("chapter") or "").strip()
            if subject and subject.upper() != "OFF" and chapter:
                items.append({"subject": subject, "chapter": chapter})
        clean[day] = {"items": items}
    return clean


def _default_group_config(
    chat_id: int | None = None,
    group_title: str | None = None,
    thread_id: int | None = None,
) -> dict:
    return {
        "chat_id": int(chat_id) if chat_id is not None else None,
        "group_title": str(group_title).strip() if group_title else (str(chat_id) if chat_id is not None else "Not Set"),
        "thread_id": int(thread_id) if thread_id else None,
        "enabled": False,
        "timezone": "Asia/Kolkata",
        "time_ist": "20:00",
        "question_count": DEFAULT_COUNT,
        "seconds_per_question": DEFAULT_TIMER,
        "generation_lead_minutes": DEFAULT_GENERATION_LEAD_MINUTES,
        "alerts_enabled": True,
        "alert_start_time_ist": "08:00",
        "alert_cadence_mode": "smart",
        "alert_interval_minutes": 45,
        "alert_delete_on_start": True,
        "alert_message_ids": [],
        "title_template": DEFAULT_TITLE_TEMPLATE,
        "schedule": _empty_schedule(),
        "syllabus_mode": "manual",
        "syllabus_batches": ["yakeen2", "rts", "yakeen3"],
        "day_subjects": {},
        "ai_guard_strict": True,
        "ai_auto_heal": True,
        "chapter_cursor": {},
        "last_completed_slot": None,
        "last_generation_slot": None,
        "last_alert_slot": None,
        "last_alert_message_id": None,
        "last_alert_chat_id": None,
        "last_error": None,
        "updated_at": None,
    }


def _default_root_config() -> dict:
    return {
        "version": 2,
        "global_enabled": True,
        "active_group_id": None,
        "groups": {},
        "updated_at": None,
    }


def _normalize_group_dict(raw: dict, fallback_key: str | None = None) -> dict:
    cid = raw.get("chat_id")
    if cid is None and fallback_key is not None:
        try:
            cid = int(fallback_key)
        except Exception:
            cid = None
    g = _default_group_config(
        chat_id=int(cid) if cid is not None else None,
        group_title=raw.get("group_title"),
        thread_id=raw.get("thread_id"),
    )
    g["enabled"] = bool(raw.get("enabled", False))
    g["alert_start_time_ist"] = str(raw.get("alert_start_time_ist") or "08:00")
    _acm = str(raw.get("alert_cadence_mode") or "smart").strip().lower()
    g["alert_cadence_mode"] = _acm if _acm in ("smart", "hourly", "fast", "minimal", "custom") else "smart"
    try:
        g["alert_interval_minutes"] = max(5, min(240, int(raw.get("alert_interval_minutes", 45))))
    except Exception:
        g["alert_interval_minutes"] = 45
    g["alert_delete_on_start"] = bool(raw.get("alert_delete_on_start", True))
    _amids = raw.get("alert_message_ids")
    g["alert_message_ids"] = [int(x) for x in _amids if str(x).isdigit()] if isinstance(_amids, list) else []
    _sm = str(raw.get("syllabus_mode") or "manual").strip().lower()
    g["syllabus_mode"] = _sm if _sm in ("manual", "hybrid", "ai_full") else "manual"
    _sb = raw.get("syllabus_batches")
    g["syllabus_batches"] = [b for b in _sb if b in ("yakeen2", "rts", "yakeen3")] if isinstance(_sb, list) and _sb else ["yakeen2", "rts", "yakeen3"]
    _ds = raw.get("day_subjects")
    g["day_subjects"] = {str(k): [str(x).strip() for x in v if str(x).strip()] for k, v in _ds.items() if isinstance(v, list)} if isinstance(_ds, dict) else {}
    g["ai_guard_strict"] = bool(raw.get("ai_guard_strict", True))
    g["ai_auto_heal"] = bool(raw.get("ai_auto_heal", True))
    g["timezone"] = str(raw.get("timezone") or "Asia/Kolkata")
    g["time_ist"] = str(raw.get("time_ist") or "20:00")
    try:
        g["question_count"] = max(1, min(200, int(raw.get("question_count", DEFAULT_COUNT))))
    except Exception:
        g["question_count"] = DEFAULT_COUNT
    try:
        g["seconds_per_question"] = max(10, min(300, int(raw.get("seconds_per_question", DEFAULT_TIMER))))
    except Exception:
        g["seconds_per_question"] = DEFAULT_TIMER
    try:
        g["generation_lead_minutes"] = max(5, min(180, int(raw.get("generation_lead_minutes", DEFAULT_GENERATION_LEAD_MINUTES))))
    except Exception:
        g["generation_lead_minutes"] = DEFAULT_GENERATION_LEAD_MINUTES
    g["alerts_enabled"] = bool(raw.get("alerts_enabled", True))
    tpl = str(raw.get("title_template") or DEFAULT_TITLE_TEMPLATE).strip()
    g["title_template"] = tpl or DEFAULT_TITLE_TEMPLATE
    g["schedule"] = _clean_schedule(raw.get("schedule"))
    cursor = raw.get("chapter_cursor")
    g["chapter_cursor"] = cursor if isinstance(cursor, dict) else {}
    for k in (
        "last_completed_slot",
        "last_generation_slot",
        "last_alert_slot",
        "last_alert_message_id",
        "last_alert_chat_id",
        "last_error",
        "updated_at",
    ):
        g[k] = raw.get(k)
    return g


def _read_config_sync() -> dict:
    if not CONFIG_PATH.exists():
        return _default_root_config()

    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return _default_root_config()

    if not isinstance(data, dict):
        return _default_root_config()

    # Auto-migrate v1 single-group JSON to v2 multi-group JSON
    if int(data.get("version", 1)) < 2 or "groups" not in data:
        root = _default_root_config()
        cid = data.get("chat_id")
        if cid is not None:
            gkey = str(int(cid))
            root["groups"][gkey] = _normalize_group_dict(data, fallback_key=gkey)
            root["active_group_id"] = gkey
        root["updated_at"] = data.get("updated_at")
        return root

    root = _default_root_config()
    root["global_enabled"] = bool(data.get("global_enabled", True))
    root["updated_at"] = data.get("updated_at")

    raw_groups = data.get("groups")
    if isinstance(raw_groups, dict):
        for gkey, gval in raw_groups.items():
            if not isinstance(gval, dict):
                continue
            norm = _normalize_group_dict(gval, fallback_key=str(gkey))
            if norm.get("chat_id") is not None:
                root["groups"][str(norm["chat_id"])] = norm

    active_id = data.get("active_group_id")
    if active_id is not None and str(active_id) in root["groups"]:
        root["active_group_id"] = str(active_id)
    elif root["groups"]:
        root["active_group_id"] = next(iter(root["groups"]))
    else:
        root["active_group_id"] = None

    return root


def _write_config_sync(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    config["version"] = 2
    config["updated_at"] = datetime.now(IST).isoformat(timespec="seconds")
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


async def get_config() -> dict:
    async with _LOCK:
        return _read_config_sync()


async def save_root_config(mutator) -> dict:
    """Thread/async-safe read-modify-write helper for root multi-group config."""
    async with _LOCK:
        root = _read_config_sync()
        mutator(root)
        _write_config_sync(root)
        return root


def _get_active_group(root: dict) -> tuple[str | None, dict | None]:
    groups = root.get("groups") or {}
    if not groups:
        return None, None
    aid = root.get("active_group_id")
    if aid and str(aid) in groups:
        return str(aid), groups[str(aid)]
    first_key = next(iter(groups))
    root["active_group_id"] = first_key
    return first_key, groups[first_key]


async def update_group_config(chat_id: int | str, **changes) -> dict:
    gkey = str(int(chat_id))

    def _mutate(root: dict):
        groups = root.setdefault("groups", {})
        if gkey not in groups:
            groups[gkey] = _default_group_config(chat_id=int(chat_id))
        g = groups[gkey]
        for k, v in changes.items():
            g[k] = v
        g["updated_at"] = datetime.now(IST).isoformat(timespec="seconds")
        root["active_group_id"] = gkey

    root = await save_root_config(_mutate)
    return root["groups"][gkey]


async def update_config(**changes) -> dict:
    """Backward-compatible helper: updates the active group (or creates one if chat_id passed)."""
    async with _LOCK:
        root = _read_config_sync()
        cid = changes.get("chat_id")
        if cid is not None:
            gkey = str(int(cid))
            if gkey not in root["groups"]:
                root["groups"][gkey] = _default_group_config(chat_id=int(cid))
            root["active_group_id"] = gkey
        gkey, g = _get_active_group(root)
        if g is not None:
            for k, v in changes.items():
                g[k] = v
            g["updated_at"] = datetime.now(IST).isoformat(timespec="seconds")
        _write_config_sync(root)
        return g if g is not None else _default_group_config()


# ============================================================
# PARSING & FORMATTING HELPERS
# ============================================================

def _normalize_subject(raw: str) -> str | None:
    key = re.sub(r"\s+", " ", (raw or "").strip()).upper()
    if key in {"OFF", "NONE", "SKIP", "REST", "DISABLE"}:
        return "OFF"
    if key in SUBJECT_ALIASES:
        return SUBJECT_ALIASES[key]
    for candidate in NEET_CHAPTERS_BY_SUBJECT:
        if candidate.upper() == key:
            return candidate
    return None


def _parse_time(raw: str) -> str | None:
    text_val = re.sub(r"\s+", "", (raw or "").strip().upper())
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(AM|PM)?", text_val)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    meridiem = m.group(3)
    if minute > 59:
        return None
    if meridiem:
        if hour < 1 or hour > 12:
            return None
        if meridiem == "PM" and hour != 12:
            hour += 12
        elif meridiem == "AM" and hour == 12:
            hour = 0
    elif hour > 23:
        return None
    return f"{hour:02d}:{minute:02d}"


def _format_time(hhmm: str) -> str:
    try:
        dt = datetime.strptime(hhmm, "%H:%M")
        return dt.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return str(hhmm)


def _normalize_day(raw: str) -> str | None:
    key = (raw or "").strip().upper()[:3]
    return key if key in WEEKDAYS else None


def _slot_for(now: datetime, hhmm: str) -> tuple[str, datetime]:
    hour, minute = map(int, hhmm.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return target.strftime("%Y-%m-%d %H:%M"), target


def _owner_dm(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(user and _elisha_is_owner(user.id) and chat and chat.type == "private")


async def _send_owner(application, text_msg: str, reply_markup=None, parse_mode=None):
    try:
        await application.bot.send_message(
            chat_id=OWNER_ID,
            text=text_msg,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )
    except Exception:
        pass


def _schedule_items(gcfg: dict, day: str) -> list[dict]:
    raw = (gcfg.get("schedule") or {}).get(day)
    if isinstance(raw, dict) and isinstance(raw.get("items"), list):
        return [
            {"subject": str(x["subject"]).strip(), "chapter": str(x["chapter"]).strip()}
            for x in raw["items"]
            if isinstance(x, dict) and x.get("subject") and x.get("chapter")
        ]
    return []


def _schedule_summary(gcfg: dict, day: str, short: bool = False) -> str:
    # ELISHA_AI_SYLLABUS_SUMMARY_V1
    mode = str(gcfg.get("syllabus_mode") or "manual").lower()
    if mode == "ai_full":
        return "🤖 Full AI (Upcoming Syllabus)"
    if mode == "hybrid":
        d_subs = (gcfg.get("day_subjects") or {}).get(day) or []
        if d_subs:
            s = "🔀 " + ", ".join(d_subs) + " (AI Ch)"
            return s if len(s) <= 58 else s[:55] + "..."
    items = _schedule_items(gcfg, day)
    if not items:
        return "OFF"
    if short:
        by_sub: dict[str, int] = {}
        for x in items:
            by_sub[x["subject"]] = by_sub.get(x["subject"], 0) + 1
        parts = [f"{sub} ({cnt})" for sub, cnt in by_sub.items()]
        s = ", ".join(parts)
        return s if len(s) <= 58 else s[:55] + "..."
    parts = [f"{x['subject']} → {x['chapter']}" for x in items]
    out = " | ".join(parts)
    return out if len(out) <= 180 else out[:177] + "..."


def _render_quiz_title(gcfg: dict, target_time: datetime, subject_label: str) -> str:
    tpl = str(gcfg.get("title_template") or DEFAULT_TITLE_TEMPLATE).strip() or DEFAULT_TITLE_TEMPLATE
    local_t = target_time.astimezone(IST) if target_time.tzinfo else target_time
    title = (
        tpl.replace("{DAY}", local_t.strftime("%A"))
        .replace("{DATE}", local_t.strftime("%d %b"))
        .replace("{SUBJECT}", subject_label)
    )
    return title.strip()[:120]


# ============================================================
# LIBRARY QUESTION PICKING (Unchanged DB read-only queries)
# ============================================================

async def _library_subjects() -> list[tuple[str, int]]:
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT subject, COUNT(*) AS question_count
            FROM question_bank
            WHERE subject IS NOT NULL AND TRIM(subject) != ''
              AND chapter IS NOT NULL AND TRIM(chapter) != ''
            GROUP BY subject
            ORDER BY subject COLLATE NOCASE
        """))
        return [(str(row[0]), int(row[1])) for row in result.all()]


async def _library_chapters(subject: str) -> list[tuple[str, int]]:
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT chapter, COUNT(*) AS question_count
            FROM question_bank
            WHERE subject = :subject
              AND chapter IS NOT NULL AND TRIM(chapter) != ''
            GROUP BY chapter
            ORDER BY chapter COLLATE NOCASE
        """), {"subject": subject})
        return [(str(row[0]), int(row[1])) for row in result.all()]


async def _library_pick_questions(subject: str, chapter: str, requested_count: int) -> list[SimpleNamespace]:
    count = max(1, int(requested_count))
    async with SessionLocal() as session:
        result = await session.execute(text("""
            SELECT question_text, option_a, option_b, option_c, option_d,
                   correct_option, explanation, chapter, image_file_id
            FROM question_bank
            WHERE subject = :subject AND chapter = :chapter
            ORDER BY RANDOM()
            LIMIT :limit
        """), {"subject": subject, "chapter": chapter, "limit": count})
        rows = result.mappings().all()
    if not rows:
        raise RuntimeError(f"Library mein {subject} → {chapter} questions were not found.")
    return [SimpleNamespace(
        question_text=str(r["question_text"]),
        option_a=str(r["option_a"]),
        option_b=str(r["option_b"]),
        option_c=str(r["option_c"]),
        option_d=str(r["option_d"]),
        correct_option=str(r["correct_option"]).upper(),
        explanation=r["explanation"],
        chapter=r["chapter"],
        image_file_id=r["image_file_id"],
    ) for r in rows]


async def _library_pick_questions_multi(items: list[dict], requested_count: int) -> list[SimpleNamespace]:
    from app.services.autoquiz_smart_picker import smart_pick_and_verify_questions
    selected, _ = await smart_pick_and_verify_questions(
        SessionLocal, items, requested_count, bot=None, verify_with_ai=False
    )
    return selected

async def _ensure_auto_group(root: dict) -> dict:
    """If no groups exist yet, auto-register the first approved group from DB."""
    if root.get("groups"):
        return root
    try:
        from app.repositories.group_repository import GroupRepository
        async with SessionLocal() as session:
            groups = await GroupRepository(session).list_approved()
        groups = [g for g in groups if g.chat_type in {"group", "supergroup"}]
        if not groups:
            return root
        group = groups[0]
        tid = int(getattr(group, "quiz_thread_id", None)) if getattr(group, "quiz_thread_id", None) else None
        title = str(getattr(group, "title", None) or group.id)
        await update_group_config(
            int(group.id),
            group_title=title,
            thread_id=tid,
        )
        return await get_config()
    except Exception:
        return root


# ============================================================
# PREMIUM PANEL UI RENDERERS (HTML)
# ============================================================

async def _autoquiz_panel_text(root: dict) -> str:
    root = await _sync_setquiz_topics_into_config(root)
    groups = root.get("groups") or {}
    gkey, gcfg = _get_active_group(root)
    master_badge = "🟢 ACTIVE" if root.get("global_enabled", True) else "🔴 PAUSED (Master)"
    enabled_count = sum(1 for g in groups.values() if g.get("enabled"))

    if gcfg is None:
        return (
            "🤖 <b>AUTOQUIZ CONTROL CENTER</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🌐 <b>Master Switch:</b> {master_badge}\n"
            "👥 <b>Configured Groups:</b> 0\n\n"
            'No groups have been added yet.\n'
            "• Niche <b>➕ Add / Manage Groups</b> dabao, ya\n"
            "• Kisi bhi group/topic me <code>/autoquizsetgroup</code> bhejo."
        )

    idx = list(groups.keys()).index(gkey) + 1 if gkey in groups else 1
    g_status = "🟢 ON" if gcfg.get("enabled") else "🔴 OFF"
    title = html.escape(str(gcfg.get("group_title") or gcfg.get("chat_id")))
    topic = f"Topic #{gcfg['thread_id']} (/setquiz)" if gcfg.get("thread_id") else "General"
    alerts = "🔔 ON" if gcfg.get("alerts_enabled", True) else "🔕 OFF"
    today_day = WEEKDAY_NAMES[datetime.now(IST).weekday()]

    lines = [
        f"🤖 <b>AUTOQUIZ CONTROL CENTER</b>  <i>[{idx}/{len(groups)}]</i>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"🌐 <b>Master:</b> {master_badge}  •  Active Groups: <b>{enabled_count}/{len(groups)}</b>",
        "",
        f"👥 <b>Group:</b> {title}",
        f"🆔 <code>{gcfg['chat_id']}</code>  |  🧵 <b>{topic}</b>",
        f"⚡ <b>Group Status:</b> {g_status}",
        f"⏰ <b>Time:</b> {_format_time(gcfg['time_ist'])} IST",
        f"🔢 <b>Questions:</b> {gcfg['question_count']}  |  ⏱ <b>Timer:</b> {gcfg['seconds_per_question']}s/Q",
        f"⏳ <b>Lead:</b> {gcfg['generation_lead_minutes']}m  |  <b>Alerts:</b> {alerts}",
        "",
        "📅 <b>WEEKLY SCHEDULE</b>",
    ]

    for day in WEEKDAYS:
        marker = "▸ " if day == today_day else "• "
        summary = html.escape(_schedule_summary(gcfg, day, short=True))
        lines.append(f"{marker}<b>{day}:</b> {summary}")

    if gcfg.get("last_error"):
        err_short = html.escape(str(gcfg["last_error"])[:110])
        lines.append(f"\n⚠️ <b>Last Error:</b> <code>{err_short}</code>")

    return "\n".join(lines)


def _autoquiz_panel_keyboard(root: dict) -> InlineKeyboardMarkup:
    groups = root.get("groups") or {}
    _, gcfg = _get_active_group(root)
    master_on = root.get("global_enabled", True)

    if gcfg is None:
        return InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Add / Manage Groups", callback_data="aq:groups")],
            [
                InlineKeyboardButton("ℹ️ Help", callback_data="aq:help"),
                InlineKeyboardButton("❌ Close", callback_data="aq:close"),
            ],
        ])

    toggle_grp = "🔴 Disable This Group" if gcfg.get("enabled") else "🟢 Enable This Group"
    master_btn = "🌐 Master: ON" if master_on else "🌐 Master: PAUSED"

    rows = [
        [InlineKeyboardButton(toggle_grp, callback_data="aq:toggle")],
        [InlineKeyboardButton(f"👥 Groups ({len(groups)}) · Switch / Add", callback_data="aq:groups")],
        [
            InlineKeyboardButton(f"⏰ {_format_time(gcfg['time_ist'])}", callback_data="aq:time"),
            InlineKeyboardButton(f"🔢 {gcfg['question_count']} Qs", callback_data="aq:count"),
            InlineKeyboardButton(f"⏱ {gcfg['seconds_per_question']}s", callback_data="aq:timer"),
        ],
        [
            InlineKeyboardButton("🗓 Weekly Subject Planner (Auto)", callback_data="aq:weekplan"),
        ],
        [
            InlineKeyboardButton("📅 Manual Schedule", callback_data="aq:schedule"),
        ],
        [
            InlineKeyboardButton("🧠 AI Syllabus & Mode", callback_data="aq:aimode"),
            InlineKeyboardButton("🛡 AI Safety Guard", callback_data="aq:guard"),
        ],
        [
            InlineKeyboardButton("🔔 Send Alert Now", callback_data="aq:send_alert_now"),
            InlineKeyboardButton("🧪 Test Preview", callback_data="aq:test"),
        ],
        [
            InlineKeyboardButton("⚙️ Advanced Settings", callback_data="aq:adv"),
        ],
        [
            InlineKeyboardButton("📊 All Groups Status", callback_data="aq:status"),
            InlineKeyboardButton(master_btn, callback_data="aq:master_toggle"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="aq:panel"),
            InlineKeyboardButton("ℹ️ Help", callback_data="aq:help"),
            InlineKeyboardButton("❌ Close", callback_data="aq:close"),
        ],
    ]
    return InlineKeyboardMarkup(rows)


def _advanced_panel_text(gcfg: dict) -> str:
    # ELISHA_ADV_ALERT_TIMING_UI_V2
    from app.services.autoquiz_alert_settings_ui import describe_alert_schedule_short
    title = html.escape(str(gcfg.get("group_title") or gcfg.get("chat_id")))
    topic = f"Topic #{gcfg['thread_id']}" if gcfg.get("thread_id") else "General (No Topic)"
    if gcfg.get("alerts_enabled", True):
        alerts = f"🔔 ON ({html.escape(describe_alert_schedule_short(gcfg))})"
    else:
        alerts = "🔕 OFF"
    tpl = html.escape(str(gcfg.get("title_template") or DEFAULT_TITLE_TEMPLATE))
    return (
        f"⚙️ <b>ADVANCED SETTINGS</b>\n"
        f"👥 <b>Group:</b> {title}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🧵 <b>Topic:</b> {topic}\n"
        f"⏳ <b>Generation Lead:</b> {gcfg.get('generation_lead_minutes', 45)} min before quiz\n"
        f"🔔 <b>Day Alerts:</b> {alerts}\n"
        f"🏷️ <b>Title Template:</b> <code>{tpl}</code>\n"
        f"<i>Placeholders:</i> <code>{{DAY}}</code>, <code>{{DATE}}</code>, <code>{{SUBJECT}}</code>\n\n"
        "Manage topic routing, generation lead time, custom alert timings, auto-delete on start, title template, cloning, and instant launch from here."
    )



def _advanced_panel_keyboard(root: dict, gcfg: dict) -> InlineKeyboardMarkup:
    alerts_lbl = "🔔 Alerts: ON" if gcfg.get("alerts_enabled", True) else "🔕 Alerts: OFF"
    rows = [
        [
            InlineKeyboardButton("🧵 Set Topic / Thread", callback_data="aq:topic"),
            InlineKeyboardButton(f"⏳ Lead: {gcfg['generation_lead_minutes']}m", callback_data="aq:lead"),
        ],
        [
            InlineKeyboardButton(alerts_lbl, callback_data="aq:alerts_toggle"),
            InlineKeyboardButton("🏷️ Title Template", callback_data="aq:title"),
        ],
        [
            InlineKeyboardButton(
                f"⏰ Alert Timing ({_format_time(str(gcfg.get('alert_start_time_ist') or '08:00'))})",
                callback_data="aq:alert_cfg",
            ),
        ],
        [
            InlineKeyboardButton("🚀 Force Run Today Now", callback_data="aq:forcerun"),
        ],
    ]
    if len(root.get("groups") or {}) > 1:
        rows.append([InlineKeyboardButton("📋 Clone Schedule from Another Group", callback_data="aq:clone_menu")])
    rows.extend([
        [
            InlineKeyboardButton("🗑️ Cancel Pending Runs", callback_data="aq:cancel_all_scheduled"),
            InlineKeyboardButton("🗑 Remove Group", callback_data="aq:delgroup_ask"),
        ],
        [InlineKeyboardButton("🔙 Back to Control Center", callback_data="aq:panel")],
    ])
    return InlineKeyboardMarkup(rows)


async def _safe_edit(query, text_msg: str, reply_markup=None, parse_mode="HTML"):
    try:
        await query.edit_message_text(
            text_msg,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )
    except Exception as exc:
        if "message is not modified" not in str(exc).lower():
            raise


# ============================================================
# COMMAND HANDLERS
# ============================================================

async def autoquiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    context.user_data.pop("aq_awaiting_input", None)
    root = await _ensure_auto_group(await get_config())
    await update.effective_message.reply_text(
        await _autoquiz_panel_text(root),
        reply_markup=_autoquiz_panel_keyboard(root),
        parse_mode="HTML",
    )


async def autoquiz_help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    await update.effective_message.reply_text(
        "ℹ️ <b>AUTOQUIZ v2 GUIDE (MULTI-GROUP)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "<b>1️⃣ Multi-Group Setup</b>\n"
        "• Open <code>/autoquiz</code> → <b>👥 Groups · Switch / Add</b> se approved groups add karo.\n"
        "• Ya kisi bhi group/topic me <code>/autoquizsetgroup</code> bhejo — wo group &amp; topic auto-register ho jayega.\n\n"
        "<b>2️⃣ Per-Group Customization</b>\n"
        "• Har group ka apna alag <b>ON/OFF</b>, <b>Time (IST)</b>, <b>Questions</b>, <b>Timer</b>, <b>Weekly Subject+Chapter</b>, <b>Alerts</b>, aur <b>Title</b> hota hai.\n"
        "• Sab kuch buttons ya custom typing se change ho sakta hai.\n\n"
        "<b>3️⃣ Quick Shortcuts</b>\n"
        "• <code>/autoquizon</code> / <code>/autoquizoff</code> (Active group ON/OFF)\n"
        "• <code>/autoquizsettime 8:30PM</code>\n"
        "• <code>/autoquizcount 45</code> | <code>/autoquiztimer 30</code>\n"
        "• <code>/autoquizlead 30</code> | <code>/autoquizstatus</code> | <code>/autoquiztest</code>\n\n"
        "🛡️ <b>Zero DB Schema Risk:</b> Saari settings <code>autoquiz_daily_config.json</code> me safely save hoti hain.",
        parse_mode="HTML",
    )


async def _cancel_all_scheduled_quiz_runs() -> int:
    async with SessionLocal() as session:
        result = await session.execute(select(QuizRun).where(QuizRun.status == "scheduled"))
        rows = list(result.scalars().all())
        if not rows:
            return 0
        await session.execute(
            sql_update(QuizRun).where(QuizRun.status == "scheduled").values(status="cancelled")
        )
        await session.commit()
        return len(rows)


async def _build_all_groups_status_text(root: dict) -> str:
    groups = root.get("groups") or {}
    master = "🟢 ACTIVE" if root.get("global_enabled", True) else "🔴 PAUSED"
    today_day = WEEKDAY_NAMES[datetime.now(IST).weekday()]
    lines = [
        "📊 <b>ALL GROUPS AUTOQUIZ STATUS</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"🌐 <b>Master Switch:</b> {master}  •  Today: <b>{today_day}</b>",
        "",
    ]
    if not groups:
        lines.append("No groups configured yet.")
        return "\n".join(lines)

    for gkey, g in groups.items():
        st = "🟢 ON" if g.get("enabled") else "🔴 OFF"
        title = html.escape(str(g.get("group_title") or gkey))
        topic = f"#{g['thread_id']}" if g.get("thread_id") else "General"
        today_sum = html.escape(_schedule_summary(g, today_day, short=True))
        last_done = g.get("last_completed_slot") or "Never"
        lines.append(
            f"{st} <b>{title}</b> ({topic})\n"
            f"   ⏰ {_format_time(g['time_ist'])} IST · 🔢 {g['question_count']}Q · ⏱ {g['seconds_per_question']}s\n"
            f"   📅 Today ({today_day}): {today_sum}\n"
            f"   ✅ Last Run: <code>{last_done}</code>"
        )
        if g.get("last_error"):
            lines.append(f"   ⚠️ Err: <code>{html.escape(str(g['last_error'])[:80])}</code>")
        lines.append("")
    return "\n".join(lines).strip()


async def _build_autoquiz_test_preview(gcfg: dict) -> str:
    today_day = WEEKDAY_NAMES[datetime.now(IST).weekday()]
    items = _schedule_items(gcfg, today_day)
    title = html.escape(str(gcfg.get("group_title") or gcfg.get("chat_id")))
    if not items:
        return (
            f"🧪 <b>TEST PREVIEW — {title}</b>\n\n"
            f"Aaj (<b>{today_day}</b>) has no Subject + Chapter configured (OFF).\n"
            "📅 Open Weekly Schedule to add today's chapters."
        )
    count = int(gcfg.get("question_count", DEFAULT_COUNT))
    try:
        questions = await _library_pick_questions_multi(items, count)
    except Exception as exc:
        return (
            f"🧪 <b>TEST PREVIEW — {title}</b>\n\n"
            f"❌ Library pickup failed: <code>{html.escape(str(exc))}</code>"
        )
    sample = html.escape(questions[0].question_text[:160]) if questions else "None"
    status_line = (
        f"✅ Ready! {len(questions)}/{count} unique questions picked."
        if len(questions) >= count
        else f"⚠️ Low question count: only {len(questions)}/{count} unique questions found."
    )
    return (
        f"🧪 <b>TEST PREVIEW — {title}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📅 <b>Today ({today_day}):</b> {html.escape(_schedule_summary(gcfg, today_day, short=True))}\n"
        f"⏰ <b>Scheduled Time:</b> {_format_time(gcfg['time_ist'])} IST\n"
        f"📦 <b>Result:</b> {status_line}\n\n"
        f"<b>Sample Q1:</b>\n<i>{sample}...</i>"
    )


async def autoquiz_status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    root = await get_config()
    await update.effective_message.reply_text(
        await _build_all_groups_status_text(root),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Open Panel", callback_data="aq:panel")]]),
    )


async def autoquiz_on_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ First add a group via /autoquiz or by running /autoquizsetgroup inside a group.')
        return
    await update_group_config(gkey, enabled=True)
    await update.effective_message.reply_text(
        f"🟢 AutoQuiz <b>ENABLED</b> for <b>{html.escape(str(gcfg.get('group_title') or gkey))}</b>.",
        parse_mode="HTML",
    )


async def autoquiz_off_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    root = await get_config()
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ No active group is currently selected.')
        return
    await update_group_config(gkey, enabled=False)
    await update.effective_message.reply_text(
        f"🔴 AutoQuiz <b>DISABLED</b> for <b>{html.escape(str(gcfg.get('group_title') or gkey))}</b>.",
        parse_mode="HTML",
    )


async def autoquiz_settime_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    raw = " ".join(context.args or [])
    parsed = _parse_time(raw)
    if not parsed:
        await update.effective_message.reply_text("Usage: /autoquizsettime 8PM ya /autoquizsettime 20:30")
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    await update_group_config(gkey, time_ist=parsed)
    await update.effective_message.reply_text(f"⏰ Time set to <b>{_format_time(parsed)} IST</b>.", parse_mode="HTML")


async def autoquiz_set_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    args = context.args or []
    if len(args) < 2:
        await update.effective_message.reply_text('Usage: /autoquizset MON OFF  (or select Subject + Chapter via the /autoquiz panel)')
        return
    day = _normalize_day(args[0])
    subj = _normalize_subject(" ".join(args[1:]))
    if not day or not subj:
        await update.effective_message.reply_text('❌ Provide a valid day (MON–SUN) and subject, or use the /autoquiz panel.')
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    sched = copy.deepcopy(gcfg.get("schedule") or _empty_schedule())
    if subj == "OFF":
        sched[day] = {"items": []}
        await update_group_config(gkey, schedule=sched)
        await update.effective_message.reply_text(f"✅ {day} set to OFF.")
    else:
        await update.effective_message.reply_text(
            '📚 For multi-chapter selection, use /autoquiz → Weekly Schedule.'
        )


async def autoquiz_setcount_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    try:
        val = int((context.args or [""])[0])
        if not (5 <= val <= 200):
            raise ValueError
    except Exception:
        await update.effective_message.reply_text("Usage: /autoquizcount 45 (range 5–200)")
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    await update_group_config(gkey, question_count=val)
    await update.effective_message.reply_text(f"🔢 Questions set to <b>{val}</b>.", parse_mode="HTML")


async def autoquiz_settimer_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    try:
        val = int((context.args or [""])[0])
        if not (10 <= val <= 300):
            raise ValueError
    except Exception:
        await update.effective_message.reply_text("Usage: /autoquiztimer 30 (range 10–300 sec)")
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    await update_group_config(gkey, seconds_per_question=val)
    await update.effective_message.reply_text(f"⏱ Timer set to <b>{val} sec/Q</b>.", parse_mode="HTML")


async def autoquiz_setlead_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    try:
        val = int((context.args or [""])[0])
        if not (5 <= val <= 180):
            raise ValueError
    except Exception:
        await update.effective_message.reply_text("Usage: /autoquizlead 45 (range 5–180 min)")
        return
    root = await _ensure_auto_group(await get_config())
    gkey, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    await update_group_config(gkey, generation_lead_minutes=val)
    await update.effective_message.reply_text(f"⏳ Lead time set to <b>{val} minutes</b>.", parse_mode="HTML")


async def autoquiz_setgroup_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or (not _elisha_is_owner(user.id)) or not chat or not msg:
        return
    if chat.type not in {"group", "supergroup"}:
        return
    tid = msg.message_thread_id or None
    title = str(chat.title or chat.id)
    await update_group_config(int(chat.id), group_title=title, thread_id=tid)
    topic_label = f"Topic #{tid}" if tid else "General"
    await msg.reply_text(
        f"✅ <b>AutoQuiz Group Registered!</b>\n"
        f"👥 {html.escape(title)} (<code>{chat.id}</code>)\n"
        f"🧵 {topic_label}\n\n"
        'Open <code>/autoquiz</code> in DM to customize schedule, time, and question count.',
        parse_mode="HTML",
    )


async def autoquiz_test_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    root = await _ensure_auto_group(await get_config())
    _, gcfg = _get_active_group(root)
    if not gcfg:
        await update.effective_message.reply_text('❌ Please add a group first.')
        return
    await update.effective_message.reply_text(
        await _build_autoquiz_test_preview(gcfg),
        parse_mode="HTML",
    )


# ============================================================
# INTERACTIVE CALLBACK ROUTER (`aq:*`)
# ============================================================

async def _render_day_menu(query, gcfg: dict, day: str):
    # ELISHA_AI_DAY_MENU_V2
    from app.services.autoquiz_ai_syllabus_guard import MODE_LABELS
    mode = str(gcfg.get("syllabus_mode") or "manual").lower()
    items = _schedule_items(gcfg, day)
    day_subs = (gcfg.get("day_subjects") or {}).get(day) or []

    lines = [
        f"📅 <b>{day} SCHEDULE</b> — {html.escape(str(gcfg.get('group_title') or gcfg['chat_id']))}",
        "━━━━━━━━━━━━━━━━━━━━",
        f"🧠 <b>Mode:</b> {MODE_LABELS.get(mode, mode)}",
    ]
    if mode == "hybrid":
        lines.append(
            "🎯 <b>Selected Subjects (Auto Chapters):</b> "
            + (html.escape(", ".join(day_subs)) if day_subs else "<b>None (OFF)</b>")
        )
    elif mode == "ai_full":
        lines.append("🤖 <b>Full AI:</b> Subjects & chapters auto-selected from upcoming Yakeen 2.0 / RTS / 3.0 syllabus.")

    if items:
        lines.append("\n📚 <b>Active Chapters:</b>")
        for i, it in enumerate(items, 1):
            lines.append(f"{i}. <b>{html.escape(it['subject'])}</b> → {html.escape(it['chapter'])}")
    else:
        lines.append("\nStatus: <b>OFF</b> (No chapters selected)")

    rows = [
        [InlineKeyboardButton("🗓 Weekly Subject Planner (1-Tap Auto)", callback_data=f"aq:weekplan:{day}")],
        [
            InlineKeyboardButton("📚 Library (Sub+Ch)", callback_data=f"aq:subs:{day}"),
            InlineKeyboardButton("✍️ Manual Add", callback_data=f"aq:manadd:{day}"),
        ],
        [
            InlineKeyboardButton("📋 Copy Day → ...", callback_data=f"aq:copyday:{day}"),
            InlineKeyboardButton("🧹 Clear Day (OFF)", callback_data=f"aq:clearday:{day}"),
        ],
        [InlineKeyboardButton("🔙 All Days", callback_data="aq:schedule")],
    ]
    await _safe_edit(query, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))



async def _render_chapters_page(query, context, gcfg: dict, day: str, s_idx: int, page: int):
    subjects = context.user_data.get("aq_subjects")
    if not subjects:
        subjects = await _library_subjects()
        context.user_data["aq_subjects"] = subjects
    if s_idx < 0 or s_idx >= len(subjects):
        await _safe_edit(query, '❌ Subject selection expired. Please reopen.',
                         reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=f"aq:day:{day}")]]))
        return

    subject_name = subjects[s_idx][0]
    chapters = await _library_chapters(subject_name)
    context.user_data["aq_chapters"] = chapters
    context.user_data["aq_chapters_sub"] = subject_name

    current_items = _schedule_items(gcfg, day)
    selected_set = {(x["subject"].casefold(), x["chapter"].casefold()) for x in current_items}

    total_pages = max(1, (len(chapters) + CHAPTERS_PER_PAGE - 1) // CHAPTERS_PER_PAGE)
    page = max(0, min(page, total_pages - 1))
    start = page * CHAPTERS_PER_PAGE
    chunk = chapters[start:start + CHAPTERS_PER_PAGE]

    sel_count_in_sub = sum(1 for c, _ in chapters if (subject_name.casefold(), c.casefold()) in selected_set)

    rows = []
    for offset, (chap_name, q_cnt) in enumerate(chunk):
        c_idx = start + offset
        is_sel = (subject_name.casefold(), chap_name.casefold()) in selected_set
        mark = "✅" if is_sel else "⬜"
        short_c = chap_name if len(chap_name) <= 34 else chap_name[:31] + "..."
        rows.append([
            InlineKeyboardButton(
                f"{mark} {short_c} ({q_cnt})",
                callback_data=f"aq:chtog:{day}:{s_idx}:{c_idx}:{page}",
            )
        ])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"aq:chpage:{day}:{s_idx}:{page - 1}"))
    nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_pages}", callback_data="aq:noop"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"aq:chpage:{day}:{s_idx}:{page + 1}"))
    if total_pages > 1:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("➕ Select All in Subject", callback_data=f"aq:chall:{day}:{s_idx}:{page}"),
        InlineKeyboardButton("➖ Clear Subject", callback_data=f"aq:chclr:{day}:{s_idx}:{page}"),
    ])
    rows.append([
        InlineKeyboardButton("🔙 Subjects", callback_data=f"aq:subs:{day}"),
        InlineKeyboardButton(f"✅ Done ({day})", callback_data=f"aq:day:{day}"),
    ])

    await _safe_edit(
        query,
        f"📖 <b>{html.escape(subject_name)}</b> ({day})\n"
        f"Selected: <b>{sel_count_in_sub}/{len(chapters)}</b> chapters\n"
        "Tap chapters to toggle:",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def autoquiz_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not query or not user or (not _elisha_is_owner(user.id)):
        return
    await query.answer()

    data = query.data or ""
    if data == "aq:noop":
        return

    context.user_data.pop("aq_awaiting_input", None)
    root = await get_config()
    gkey, gcfg = _get_active_group(root)

    # ---- Close / Main Panel / Help / Status ----
    if gcfg is not None and data.startswith(("aq:weekplan", "aq:wptog:", "aq:wpclear:", "aq:wppreset:", "aq:wpsyncall:", "aq:aimode", "aq:setmode:", "aq:togglebatch:", "aq:upcoming", "aq:guard", "aq:guardtoggle:", "aq:hybsub:", "aq:hybtog:", "aq:hybclear:", "aq:aisync:", "aq:aisave:", "aq:aisyncall", "aq:manadd:")):
        from app.services.autoquiz_ai_syllabus_guard import handle_ai_syllabus_callback
        handled = await handle_ai_syllabus_callback(
            data=data,
            query=query,
            context=context,
            gkey=gkey,
            gcfg=gcfg,
            session_factory=SessionLocal,
            safe_edit_fn=_safe_edit,
            update_group_fn=update_group_config,
            save_root_fn=save_root_config,
            get_config_fn=get_config,
            get_active_group_fn=_get_active_group,
            render_day_menu_fn=_render_day_menu,
        )
        if handled:
            return

    if gcfg is not None and data.startswith(("aq:alert_cfg", "aq:alstart:", "aq:alstart_custom", "aq:alcad:", "aq:alint_custom", "aq:aldel_toggle")):
        from app.services.autoquiz_alert_settings_ui import handle_alert_timing_callback
        handled = await handle_alert_timing_callback(
            data=data,
            query=query,
            context=context,
            gkey=gkey,
            gcfg=gcfg,
            safe_edit_fn=_safe_edit,
            update_group_fn=update_group_config,
            get_config_fn=get_config,
            get_active_group_fn=_get_active_group,
        )
        if handled:
            return

    if data == "aq:close":
        try:
            await query.delete_message()
        except Exception:
            await _safe_edit(query, "✅ AutoQuiz panel closed.", reply_markup=None)
        return

    if data == "aq:panel":
        root = await _ensure_auto_group(root)
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    if data == "aq:help":
        await _safe_edit(
            query,
            "ℹ️ <b>AUTOQUIZ v2 QUICK HELP</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "• <b>Multi-Group:</b> Har group ka apna schedule, time, questions, timer aur topic hota hai.\n"
            "• <b>Add Group:</b> 👥 Groups → ➕ Add from DB, ya group me <code>/autoquizsetgroup</code> bhejo.\n"
            "• <b>Schedule:</b> Har day (MON–SUN) me multiple Subjects + Chapters select kar sakte ho.\n"
            "• <b>Copy Day / Clone Group:</b> Ek group ya day ka schedule 1-tap me copy karo.\n"
            "• <b>Force Run:</b> ⚙️ Advanced → 🚀 Force Run Today Now se turant test launch kar sakte ho.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="aq:panel")]]),
        )
        return

    if data == "aq:status":
        await _safe_edit(
            query,
            await _build_all_groups_status_text(root),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Refresh", callback_data="aq:status"),
                 InlineKeyboardButton("🔙 Panel", callback_data="aq:panel")]
            ]),
        )
        return

    # ---- Master Toggle ----
    if data == "aq:master_toggle":
        new_state = not root.get("global_enabled", True)
        await save_root_config(lambda r: r.__setitem__("global_enabled", new_state))
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # ---- Cancel Pending Runs ----
    if data == "aq:cancel_all_scheduled":
        await _safe_edit(
            query,
            "⚠️ <b>Cancel ALL scheduled quizzes?</b>\n\n"
            'All scheduled quizzes that have not started yet will be cancelled. Live quizzes safe rahengi.',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Yes, Cancel All", callback_data="aq:cancel_all_yes")],
                [InlineKeyboardButton("🔙 Back", callback_data="aq:panel")],
            ]),
        )
        return

    if data == "aq:cancel_all_yes":
        cnt = await _cancel_all_scheduled_quiz_runs()
        await _safe_edit(
            query,
            f"🗑️ <b>{cnt}</b> scheduled quiz run(s) cancelled.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Panel", callback_data="aq:panel")]]),
        )
        return

    # ---- Multi-Group Manager ----
    if data == "aq:groups":
        groups = root.get("groups") or {}
        lines = [
            "👥 <b>MULTI-GROUP MANAGER</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            'Tap any group below to select/edit it, or add a new group:',
        ]
        rows = []
        for k, g in groups.items():
            st = "🟢" if g.get("enabled") else "🔴"
            act = " ✦" if k == gkey else ""
            t_lbl = str(g.get("group_title") or k)[:26]
            rows.append([
                InlineKeyboardButton(
                    f"{st} {t_lbl} · {_format_time(g['time_ist'])}{act}",
                    callback_data=f"aq:gswitch:{k}",
                )
            ])
        rows.append([InlineKeyboardButton("➕ Add New Group (from Approved DB)", callback_data="aq:gadd_list")])
        rows.append([InlineKeyboardButton("🔙 Back to Panel", callback_data="aq:panel")])
        await _safe_edit(query, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("aq:gswitch:"):
        target_key = data.split(":", 2)[2]
        if target_key in (root.get("groups") or {}):
            await save_root_config(lambda r: r.__setitem__("active_group_id", target_key))
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    if data == "aq:gadd_list":
        try:
            from app.repositories.group_repository import GroupRepository
            async with SessionLocal() as session:
                db_groups = await GroupRepository(session).list_approved()
            db_groups = [g for g in db_groups if g.chat_type in {"group", "supergroup"}]
        except Exception as exc:
            await _safe_edit(
                query,
                f"❌ Failed to load approved groups: <code>{html.escape(str(exc))}</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="aq:groups")]]),
            )
            return

        existing = set((root.get("groups") or {}).keys())
        rows = []
        for g in db_groups[:20]:
            already = "✅ " if str(g.id) in existing else "➕ "
            name = str(getattr(g, "title", None) or g.id)[:30]
            rows.append([InlineKeyboardButton(f"{already}{name}", callback_data=f"aq:gadd:{int(g.id)}")])
        rows.append([InlineKeyboardButton("🔙 Back", callback_data="aq:groups")])

        await _safe_edit(
            query,
            "➕ <b>ADD GROUP TO AUTOQUIZ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            'Approved groups list se select (ya kisi bhi group/topic me <code>/autoquizsetgroup</code> bhejo):',
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:gadd:"):
        gid = int(data.split(":", 2)[2])
        try:
            from app.repositories.group_repository import GroupRepository
            async with SessionLocal() as session:
                group = await GroupRepository(session).get_by_id(gid)
            title = str(getattr(group, "title", None) or gid) if group else str(gid)
            tid = int(getattr(group, "quiz_thread_id", None)) if (group and getattr(group, "quiz_thread_id", None)) else None
            await update_group_config(gid, group_title=title, thread_id=tid)
        except Exception as exc:
            await _safe_edit(
                query,
                f"❌ Failed to add group: <code>{html.escape(str(exc))}</code>",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="aq:groups")]]),
            )
            return
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # Guard: actions below require an active group
    if gcfg is None or gkey is None:
        await _safe_edit(
            query,
            '❌ Please add a group first.',
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("➕ Add Group", callback_data="aq:groups")]]),
        )
        return

    # ---- Enable / Disable Active Group (Auto-Sync & Instant Alert on Enable) ----
    if data == "aq:toggle":
        new_state = not bool(gcfg.get("enabled"))
        await update_group_config(gkey, enabled=new_state, last_alert_slot=None)
        status_banner = ""
        if new_state:
            sent_msg = await _trigger_instant_group_alert(
                context.application, gkey, alert_kind="AutoQuiz Activated"
            )
            if sent_msg is not None:
                status_banner = (
                    f"🟢 <b>Group Enabled &amp; Quiz Alert Sent!</b> "
                    f"(Msg <code>{sent_msg.message_id}</code>)\n\n"
                )
            else:
                status_banner = "🟢 <b>Group Enabled!</b> (No upcoming schedule or alerts OFF)\n\n"
        else:
            status_banner = "🔴 <b>Group Disabled.</b>\n\n"
        root = await get_config()
        await _safe_edit(
            query,
            status_banner + await _autoquiz_panel_text(root),
            reply_markup=_autoquiz_panel_keyboard(root),
        )
        return

    # ---- Send Alert Now (Instant Synced AI Quiz Alert) ----
    # ELISHA_AI_QUIZ_ALERT_SYNC_V1
    if data == "aq:send_alert_now":
        now_ist = datetime.now(IST)
        today_day = WEEKDAY_NAMES[now_ist.weekday()]
        chosen_day = today_day
        chosen_target = None

        if _schedule_items(gcfg, today_day):
            _, t_dt = _slot_for(now_ist, gcfg["time_ist"])
            if t_dt <= now_ist:
                t_dt = now_ist + timedelta(minutes=15)
            chosen_target = t_dt
        else:
            for offset in range(1, 8):
                cand_dt = now_ist + timedelta(days=offset)
                cand_day = WEEKDAY_NAMES[cand_dt.weekday()]
                if _schedule_items(gcfg, cand_day):
                    chosen_day = cand_day
                    _, chosen_target = _slot_for(cand_dt, gcfg["time_ist"])
                    break

        if chosen_target is None:
            await query.answer("No subjects/chapters scheduled yet. Set a Weekly Schedule first.", show_alert=True)
            return

        await query.answer("🔔 Sending fresh AI Quiz Alert...", show_alert=False)
        sent_msg = await _send_autoquiz_day_alert(
            context.application,
            gkey,
            gcfg,
            chosen_day,
            chosen_target,
            "Manual Alert",
            force=True,
        )
        root = await get_config()
        if sent_msg is not None and getattr(sent_msg, "message_id", None):
            status_note = (
                f"✅ <b>Quiz Alert Sent!</b>\n"
                f"📅 Day: <b>{chosen_day.upper()}</b>  •  🆔 Msg ID: <code>{sent_msg.message_id}</code>\n"
                f"🗑️ Previous alert automatically removed.\n\n"
            )
        else:
            status_note = "⚠️ <b>Could not send Quiz Alert.</b> Check bot permissions or target group.\n\n"
        await _safe_edit(
            query,
            status_note + await _autoquiz_panel_text(root),
            reply_markup=_autoquiz_panel_keyboard(root),
        )
        return

    # ---- Test Preview ----
    if data == "aq:test":
        await _safe_edit(
            query,
            await _build_autoquiz_test_preview(gcfg),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔔 Send Alert Now", callback_data="aq:send_alert_now"),
                 InlineKeyboardButton("🔄 Retest", callback_data="aq:test")],
                [InlineKeyboardButton("🔙 Panel", callback_data="aq:panel")],
            ]),
        )
        return

    # ---- Time Selector ----
    if data == "aq:time":
        presets = [
            ("7:00 AM", "07:00"), ("8:00 AM", "08:00"), ("12:00 PM", "12:00"),
            ("4:00 PM", "16:00"), ("6:00 PM", "18:00"), ("7:00 PM", "19:00"),
            ("8:00 PM", "20:00"), ("9:00 PM", "21:00"), ("10:00 PM", "22:00"),
        ]
        rows = []
        for i in range(0, len(presets), 3):
            rows.append([
                InlineKeyboardButton(
                    ("✅ " if gcfg["time_ist"] == val else "") + lbl,
                    callback_data=f"aq:settime:{val}",
                )
                for lbl, val in presets[i:i + 3]
            ])
        rows.append([InlineKeyboardButton("⌨️ Type Custom Time (e.g. 8:30 PM)", callback_data="aq:custom:time")])
        rows.append([InlineKeyboardButton("🔙 Back", callback_data="aq:panel")])
        await _safe_edit(
            query,
            f"⏰ <b>SET QUIZ TIME (IST)</b>\nCurrent: <b>{_format_time(gcfg['time_ist'])} IST</b>",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:settime:"):
        val = data.split(":", 2)[2]
        if _parse_time(val):
            await update_group_config(gkey, time_ist=val, last_completed_slot=None, last_generation_slot=None, last_alert_slot=None)
            await _sync_after_settings_change(context.application, gkey, reason="Time Updated")
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # ---- Question Count Selector ----
    if data == "aq:count":
        presets = [10, 15, 20, 25, 30, 45, 50, 60, 90, 100]
        rows = []
        for i in range(0, len(presets), 5):
            rows.append([
                InlineKeyboardButton(
                    ("✅ " if gcfg["question_count"] == n else "") + str(n),
                    callback_data=f"aq:setcount:{n}",
                )
                for n in presets[i:i + 5]
            ])
        rows.append([InlineKeyboardButton("⌨️ Type Custom Count (5–200)", callback_data="aq:custom:count")])
        rows.append([InlineKeyboardButton("🔙 Back", callback_data="aq:panel")])
        await _safe_edit(
            query,
            f"🔢 <b>QUESTIONS PER QUIZ</b>\nCurrent: <b>{gcfg['question_count']} questions</b>",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:setcount:"):
        val = max(5, min(200, int(data.split(":", 2)[2])))
        await update_group_config(gkey, question_count=val, last_completed_slot=None, last_generation_slot=None, last_alert_slot=None)
        await _sync_after_settings_change(context.application, gkey, reason=f"{val} Questions Updated")
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # ---- Timer Selector ----
    if data == "aq:timer":
        presets = [10, 15, 20, 30, 45, 60, 90, 120]
        rows = []
        for i in range(0, len(presets), 4):
            rows.append([
                InlineKeyboardButton(
                    ("✅ " if gcfg["seconds_per_question"] == s else "") + f"{s}s",
                    callback_data=f"aq:settimer:{s}",
                )
                for s in presets[i:i + 4]
            ])
        rows.append([InlineKeyboardButton("⌨️ Type Custom Timer (10–300s)", callback_data="aq:custom:timer")])
        rows.append([InlineKeyboardButton("🔙 Back", callback_data="aq:panel")])
        await _safe_edit(
            query,
            f"⏱ <b>TIMER PER QUESTION</b>\nCurrent: <b>{gcfg['seconds_per_question']} sec/Q</b>",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:settimer:"):
        val = max(10, min(300, int(data.split(":", 2)[2])))
        await update_group_config(gkey, seconds_per_question=val, last_completed_slot=None, last_generation_slot=None, last_alert_slot=None)
        await _sync_after_settings_change(context.application, gkey, reason=f"{val}s Timer Updated")
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # ---- Weekly Schedule ----
    if data == "aq:schedule":
        rows = []
        day_btns = []
        for day in WEEKDAYS:
            cnt = len(_schedule_items(gcfg, day))
            badge = f"{day} ({cnt})" if cnt else f"{day} · OFF"
            day_btns.append(InlineKeyboardButton(badge, callback_data=f"aq:day:{day}"))
        rows.append(day_btns[:4])
        rows.append(day_btns[4:])
        rows.append([InlineKeyboardButton("🔙 Back to Panel", callback_data="aq:panel")])
        lines = [
            f"📅 <b>WEEKLY SCHEDULE</b> — {html.escape(str(gcfg.get('group_title') or gkey))}",
            "━━━━━━━━━━━━━━━━━━━━",
        ]
        for day in WEEKDAYS:
            lines.append(f"• <b>{day}:</b> {html.escape(_schedule_summary(gcfg, day, short=True))}")
        lines.append('\nSelect any day below to edit:')
        await _safe_edit(query, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("aq:day:"):
        day = data.split(":", 2)[2]
        await _render_day_menu(query, gcfg, day)
        return

    if data.startswith("aq:clearday:"):
        day = data.split(":", 2)[2]
        sched = copy.deepcopy(gcfg.get("schedule") or _empty_schedule())
        sched[day] = {"items": []}
        gcfg = await update_group_config(gkey, schedule=sched)
        await _render_day_menu(query, gcfg, day)
        return

    if data.startswith("aq:copyday:"):
        src_day = data.split(":", 2)[2]
        rows = []
        targets = [d for d in WEEKDAYS if d != src_day]
        rows.append([InlineKeyboardButton(f"→ {d}", callback_data=f"aq:copyto:{src_day}:{d}") for d in targets[:3]])
        rows.append([InlineKeyboardButton(f"→ {d}", callback_data=f"aq:copyto:{src_day}:{d}") for d in targets[3:]])
        rows.append([InlineKeyboardButton("✨ Copy to ALL Days", callback_data=f"aq:copyto:{src_day}:ALL")])
        rows.append([InlineKeyboardButton("🔙 Back", callback_data=f"aq:day:{src_day}")])
        await _safe_edit(
            query,
            f"📋 <b>COPY {src_day} SCHEDULE</b>\nWhich day should this schedule be copied to?",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:copyto:"):
        _, _, src_day, dst = data.split(":", 3)
        sched = copy.deepcopy(gcfg.get("schedule") or _empty_schedule())
        src_items = copy.deepcopy(_schedule_items(gcfg, src_day))
        if dst == "ALL":
            for d in WEEKDAYS:
                sched[d] = {"items": copy.deepcopy(src_items)}
        elif dst in WEEKDAYS:
            sched[dst] = {"items": src_items}
        gcfg = await update_group_config(gkey, schedule=sched)
        _schedule_debounced_live_sync(context.application, gkey, reason="Schedule Updated")
        await _render_day_menu(query, gcfg, src_day)
        return

    if data.startswith("aq:subs:"):
        day = data.split(":", 2)[2]
        subjects = await _library_subjects()
        context.user_data["aq_subjects"] = subjects
        if not subjects:
            await _safe_edit(
                query,
                '❌ No subjects found in the Question Library yet.',
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=f"aq:day:{day}")]]),
            )
            return
        rows = []
        for i in range(0, len(subjects), 2):
            row = []
            for j in range(i, min(i + 2, len(subjects))):
                sub_name, q_cnt = subjects[j]
                row.append(InlineKeyboardButton(f"📚 {sub_name} ({q_cnt})", callback_data=f"aq:chpage:{day}:{j}:0"))
            rows.append(row)
        rows.append([InlineKeyboardButton(f"🔙 Back to {day}", callback_data=f"aq:day:{day}")])
        await _safe_edit(
            query,
            f"📚 <b>SELECT SUBJECT ({day})</b>\nChoose a subject from the Library:",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:chpage:"):
        _, _, day, s_idx_s, page_s = data.split(":")
        await _render_chapters_page(query, context, gcfg, day, int(s_idx_s), int(page_s))
        return

    if data.startswith("aq:chtog:"):
        _, _, day, s_idx_s, c_idx_s, page_s = data.split(":")
        s_idx, c_idx, page = int(s_idx_s), int(c_idx_s), int(page_s)
        subjects = context.user_data.get("aq_subjects") or await _library_subjects()
        context.user_data["aq_subjects"] = subjects
        if 0 <= s_idx < len(subjects):
            sub_name = subjects[s_idx][0]
            chapters = context.user_data.get("aq_chapters")
            if not chapters or context.user_data.get("aq_chapters_sub") != sub_name:
                chapters = await _library_chapters(sub_name)
                context.user_data["aq_chapters"] = chapters
                context.user_data["aq_chapters_sub"] = sub_name
            if 0 <= c_idx < len(chapters):
                chap_name = chapters[c_idx][0]
                sched = copy.deepcopy(gcfg.get("schedule") or _empty_schedule())
                items = _schedule_items(gcfg, day)
                target_k = (sub_name.casefold(), chap_name.casefold())
                exists = any((x["subject"].casefold(), x["chapter"].casefold()) == target_k for x in items)
                if exists:
                    items = [x for x in items if (x["subject"].casefold(), x["chapter"].casefold()) != target_k]
                else:
                    items.append({"subject": sub_name, "chapter": chap_name})
                sched[day] = {"items": items}
                gcfg = await update_group_config(gkey, schedule=sched)
                _schedule_debounced_live_sync(context.application, gkey, reason="Syllabus Updated")
        await _render_chapters_page(query, context, gcfg, day, s_idx, page)
        return

    if data.startswith("aq:chall:") or data.startswith("aq:chclr:"):
        parts = data.split(":")
        action, day, s_idx, page = parts[1], parts[2], int(parts[3]), int(parts[4])
        subjects = context.user_data.get("aq_subjects") or await _library_subjects()
        if 0 <= s_idx < len(subjects):
            sub_name = subjects[s_idx][0]
            chapters = await _library_chapters(sub_name)
            sched = copy.deepcopy(gcfg.get("schedule") or _empty_schedule())
            items = _schedule_items(gcfg, day)
            if action == "chclr":
                items = [x for x in items if x["subject"].casefold() != sub_name.casefold()]
            else:
                existing = {(x["subject"].casefold(), x["chapter"].casefold()) for x in items}
                for c_name, _ in chapters:
                    k = (sub_name.casefold(), c_name.casefold())
                    if k not in existing:
                        items.append({"subject": sub_name, "chapter": c_name})
                        existing.add(k)
            sched[day] = {"items": items}
            gcfg = await update_group_config(gkey, schedule=sched)
            _schedule_debounced_live_sync(context.application, gkey, reason="Syllabus Updated")
        await _render_chapters_page(query, context, gcfg, day, s_idx, page)
        return

    # ---- Advanced Settings ----
    if data == "aq:adv":
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:alerts_toggle":
        gcfg = await update_group_config(gkey, alerts_enabled=not gcfg.get("alerts_enabled", True))
        root = await get_config()
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:synctopic":
        db_tid = await _fetch_setquiz_thread_id_from_db(int(gcfg["chat_id"]))
        gcfg = await update_group_config(gkey, thread_id=db_tid, last_completed_slot=None, last_generation_slot=None, last_alert_slot=None)
        await _cancel_pending_autoquiz_runs_for_group(int(gcfg["chat_id"]))
        root = await get_config()
        await query.answer(f"Synced from /setquiz: Topic #{db_tid}" if db_tid else "Synced: General (no /setquiz topic set)", show_alert=True)
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:topic":
        rows = [
            [InlineKeyboardButton("🔄 Sync from /setquiz Topic", callback_data="aq:synctopic")],
            [InlineKeyboardButton("💬 Set General (No Topic)", callback_data="aq:settopic:0")],
            [InlineKeyboardButton("⌨️ Type Custom Topic / Thread ID", callback_data="aq:custom:topic")],
            [InlineKeyboardButton("🔙 Advanced", callback_data="aq:adv")],
        ]
        cur = f"Topic #{gcfg['thread_id']}" if gcfg.get("thread_id") else "General"
        await _safe_edit(
            query,
            f"🧵 <b>SET TOPIC / THREAD</b>\nCurrent: <b>{cur}</b>\n\n"
            "Tip: Kisi bhi forum topic me directly <code>/autoquizsetgroup</code> bhejoge toh wo topic automatic save ho jayega.",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data == "aq:settopic:0":
        gcfg = await update_group_config(gkey, thread_id=None)
        root = await get_config()
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:lead":
        presets = [5, 10, 15, 30, 45, 60]
        rows = [
            [
                InlineKeyboardButton(
                    ("✅ " if gcfg["generation_lead_minutes"] == m else "") + f"{m}m",
                    callback_data=f"aq:setlead:{m}",
                )
                for m in presets[:3]
            ],
            [
                InlineKeyboardButton(
                    ("✅ " if gcfg["generation_lead_minutes"] == m else "") + f"{m}m",
                    callback_data=f"aq:setlead:{m}",
                )
                for m in presets[3:]
            ],
            [InlineKeyboardButton("⌨️ Type Custom Lead (5–180m)", callback_data="aq:custom:lead")],
            [InlineKeyboardButton("🔙 Advanced", callback_data="aq:adv")],
        ]
        await _safe_edit(
            query,
            f"⏳ <b>GENERATION LEAD TIME</b>\nCurrent: <b>{gcfg['generation_lead_minutes']} min</b> before quiz start.",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:setlead:"):
        val = max(5, min(180, int(data.split(":", 2)[2])))
        gcfg = await update_group_config(gkey, generation_lead_minutes=val)
        root = await get_config()
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:title":
        presets = [
            ("Day + Date", "{DAY} QUIZ • {DATE}"),
            ("Subject Daily", "⚡ {SUBJECT} QUIZ • {DATE}"),
            ("NEET Drill", "🎯 NEET {SUBJECT} • {DAY}"),
        ]
        rows = [[InlineKeyboardButton(f"{lbl}: {tpl}", callback_data=f"aq:settitle:{i}")] for i, (lbl, tpl) in enumerate(presets)]
        rows.append([InlineKeyboardButton("⌨️ Type Custom Title Template", callback_data="aq:custom:title")])
        rows.append([InlineKeyboardButton("🔙 Advanced", callback_data="aq:adv")])
        await _safe_edit(
            query,
            f"🏷️ <b>QUIZ TITLE TEMPLATE</b>\nCurrent: <code>{html.escape(gcfg.get('title_template', DEFAULT_TITLE_TEMPLATE))}</code>\n\n"
            "Placeholders: <code>{DAY}</code>, <code>{DATE}</code>, <code>{SUBJECT}</code>",
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:settitle:"):
        idx = int(data.split(":", 2)[2])
        templates = [
            "{DAY} QUIZ • {DATE}",
            "⚡ {SUBJECT} QUIZ • {DATE}",
            "🎯 NEET {SUBJECT} • {DAY}",
        ]
        if 0 <= idx < len(templates):
            gcfg = await update_group_config(gkey, title_template=templates[idx])
        root = await get_config()
        await _safe_edit(query, _advanced_panel_text(gcfg), reply_markup=_advanced_panel_keyboard(root, gcfg))
        return

    if data == "aq:clone_menu":
        rows = []
        for k, g in (root.get("groups") or {}).items():
            if k == gkey:
                continue
            rows.append([
                InlineKeyboardButton(
                    f"📋 From: {str(g.get('group_title') or k)[:28]}",
                    callback_data=f"aq:clonefrom:{k}",
                )
            ])
        rows.append([InlineKeyboardButton("🔙 Advanced", callback_data="aq:adv")])
        await _safe_edit(
            query,
            '📋 <b>CLONE SCHEDULE &amp; SETTINGS</b>\nSelect the source group to copy weekly schedule, time, count &amp; timer from:',
            reply_markup=InlineKeyboardMarkup(rows),
        )
        return

    if data.startswith("aq:clonefrom:"):
        src_key = data.split(":", 2)[2]
        src_g = (root.get("groups") or {}).get(src_key)
        if src_g:
            gcfg = await update_group_config(
                gkey,
                time_ist=src_g["time_ist"],
                question_count=src_g["question_count"],
                seconds_per_question=src_g["seconds_per_question"],
                generation_lead_minutes=src_g["generation_lead_minutes"],
                title_template=src_g.get("title_template", DEFAULT_TITLE_TEMPLATE),
                schedule=copy.deepcopy(src_g["schedule"]),
            )
        root = await get_config()
        await _safe_edit(
            query,
            "✅ <b>Schedule &amp; settings cloned!</b>\n\n" + _advanced_panel_text(gcfg),
            reply_markup=_advanced_panel_keyboard(root, gcfg),
        )
        return

    if data == "aq:forcerun":
        now = datetime.now(IST)
        day = WEEKDAY_NAMES[now.weekday()]
        items = _schedule_items(gcfg, day)
        if not items:
            await _safe_edit(
                query,
                f"❌ Aaj (<b>{day}</b>) has no Subject + Chapter configured.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Advanced", callback_data="aq:adv")]]),
            )
            return
        target = now + timedelta(minutes=2)
        slot = target.strftime("%Y-%m-%d %H:%M")
        subj_label = " + ".join(dict.fromkeys(x["subject"] for x in items))
        asyncio.create_task(_daily_worker(context.application, gkey, slot, target, subj_label, copy.deepcopy(gcfg)))
        await _safe_edit(
            query,
            f"🚀 <b>Force Run Triggered!</b>\n\n"
            f"👥 {html.escape(str(gcfg.get('group_title') or gkey))}\n"
            f"📚 {html.escape(subj_label)}\n"
            'Scheduled to launch in 2 minutes. A confirmation DM will be sent.',
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Panel", callback_data="aq:panel")]]),
        )
        return

    if data == "aq:delgroup_ask":
        await _safe_edit(
            query,
            f"🗑️ <b>Remove {html.escape(str(gcfg.get('group_title') or gkey))} from AutoQuiz?</b>\n\n"
            'This only removes the group from AutoQuiz config; the group and database remain intact.',
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ Yes, Remove", callback_data="aq:delgroup_yes")],
                [InlineKeyboardButton("🔙 Cancel", callback_data="aq:adv")],
            ]),
        )
        return

    if data == "aq:delgroup_yes":
        def _del(r: dict):
            r.get("groups", {}).pop(gkey, None)
            if r.get("active_group_id") == gkey:
                r["active_group_id"] = next(iter(r.get("groups", {})), None)
        await save_root_config(_del)
        root = await get_config()
        await _safe_edit(query, await _autoquiz_panel_text(root), reply_markup=_autoquiz_panel_keyboard(root))
        return

    # ---- Custom Text Input Prompts ----
    if data.startswith("aq:custom:"):
        field = data.split(":", 2)[2]
        context.user_data["aq_awaiting_input"] = {"field": field, "gkey": gkey}
        prompts = {
            "time": "⏰ <b>Type Custom Time (IST):</b>\nExamples: <code>8:30 PM</code>, <code>21:15</code>, <code>7AM</code>",
            "count": "🔢 <b>Type Question Count (5–200):</b>\nExample: <code>35</code>",
            "timer": "⏱ <b>Type Timer in Seconds (10–300):</b>\nExample: <code>25</code>",
            "lead": "⏳ <b>Type Generation Lead in Minutes (5–180):</b>\nExample: <code>30</code>",
            "topic": "🧵 <b>Type Topic / Thread ID (number):</b>\nExample: <code>4</code> (or <code>0</code> for General)",
            "title": "🏷️ <b>Type Custom Quiz Title Template:</b>\nUse <code>{DAY}</code>, <code>{DATE}</code>, <code>{SUBJECT}</code>\nExample: <code>⚡ {SUBJECT} TEST • {DATE}</code>",
        }
        await _safe_edit(
            query,
            prompts.get(field, "Type value:"),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="aq:panel")]]),
        )
        return


# ============================================================
# CUSTOM TEXT INPUT HANDLER (Private DM from Owner)
# ============================================================

async def autoquiz_custom_time_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Captures custom text input when Owner is editing a setting in /autoquiz."""
    if not _owner_dm(update):
        return
    pending = context.user_data.get("aq_awaiting_input")
    if not isinstance(pending, dict):
        return
    msg = update.effective_message
    if not msg or not msg.text:
        return

    raw = msg.text.strip()
    field = pending.get("field")
    gkey = pending.get("gkey")
    if not gkey:
        context.user_data.pop("aq_awaiting_input", None)
        return

    if field == "manual_add_item":
        if raw.lower() in ("cancel", "/cancel"):
            context.user_data.pop("aq_awaiting_input", None)
            await msg.reply_text("❌ Manual add cancelled.")
            return
        from app.services.autoquiz_ai_syllabus_guard import parse_manual_subject_chapters
        parsed_items = parse_manual_subject_chapters(raw)
        if not parsed_items:
            await msg.reply_text(
                "❌ Invalid format.\nUse: <code>Physics - Kinematics, Laws of Motion</code>",
                parse_mode="HTML",
            )
            return
        day = str(pending.get("day") or "MON")
        def _mut_add(root):
            g = (root.get("groups") or {}).get(gkey)
            if not g:
                return
            sch = g.setdefault("schedule", {})
            existing = list((sch.get(day) or {}).get("items") or [])
            seen = {(str(x.get("subject", "")).lower(), str(x.get("chapter", "")).lower()) for x in existing if isinstance(x, dict)}
            for it in parsed_items:
                k = (it["subject"].lower(), it["chapter"].lower())
                if k not in seen:
                    seen.add(k)
                    existing.append(it)
            sch[day] = {"items": existing}
        await save_root_config(_mut_add)
        context.user_data.pop("aq_awaiting_input", None)
        lines = [f"✅ <b>Added {len(parsed_items)} item(s) to {day}:</b>"]
        for it in parsed_items:
            lines.append(f"• <b>{html.escape(it['subject'])}</b> → {html.escape(it['chapter'])}")
        await msg.reply_text("\n".join(lines), parse_mode="HTML")
        return

    if field == "alert_start_time":
        if raw.lower() in ("cancel", "/cancel"):
            context.user_data.pop("aq_awaiting_input", None)
            await msg.reply_text("❌ Alert start time update cancelled.")
            return
        from app.services.autoquiz_alert_settings_ui import parse_hhmm_input, format_hhmm_12h, sync_chat_alert_prefs_from_gcfg
        parsed_al = parse_hhmm_input(raw)
        if not parsed_al:
            await msg.reply_text("❌ Invalid time. Try <code>8:00 AM</code>, <code>7:30 AM</code>, or <code>09:15</code>.", parse_mode="HTML")
            return
        await update_group_config(gkey, alert_start_time_ist=parsed_al)
        _r_al = await get_config()
        _g_al = (_r_al.get("groups") or {}).get(str(gkey)) or {}
        sync_chat_alert_prefs_from_gcfg(_g_al)
        context.user_data.pop("aq_awaiting_input", None)
        await msg.reply_text(f"✅ 1st Morning Quiz Alert set to <b>{format_hhmm_12h(parsed_al)} IST</b>.", parse_mode="HTML")
        return

    if field == "alert_interval":
        if raw.lower() in ("cancel", "/cancel"):
            context.user_data.pop("aq_awaiting_input", None)
            await msg.reply_text("❌ Custom interval update cancelled.")
            return
        try:
            iv = int(raw)
            if not (5 <= iv <= 240):
                raise ValueError
        except Exception:
            await msg.reply_text("❌ Please enter a number between 5 and 240 minutes.")
            return
        from app.services.autoquiz_alert_settings_ui import sync_chat_alert_prefs_from_gcfg
        await update_group_config(gkey, alert_cadence_mode="custom", alert_interval_minutes=iv)
        _r_al = await get_config()
        _g_al = (_r_al.get("groups") or {}).get(str(gkey)) or {}
        sync_chat_alert_prefs_from_gcfg(_g_al)
        context.user_data.pop("aq_awaiting_input", None)
        await msg.reply_text(f"✅ Custom Quiz Alert Interval set to <b>every {iv} minutes</b> (tightening to 5m → 2m before quiz).", parse_mode="HTML")
        return

    if field == "time":
        parsed = _parse_time(raw)
        if not parsed:
            await msg.reply_text("❌ Invalid time. Try <code>8:30 PM</code> ya <code>21:15</code>.", parse_mode="HTML")
            return
        await update_group_config(gkey, time_ist=parsed)
    elif field == "count":
        try:
            val = int(raw)
            if not (5 <= val <= 200):
                raise ValueError
        except Exception:
            await msg.reply_text('❌ Please enter a number between 5 and 200.')
            return
        await update_group_config(gkey, question_count=val)
    elif field == "timer":
        try:
            val = int(raw)
            if not (10 <= val <= 300):
                raise ValueError
        except Exception:
            await msg.reply_text('❌ Please enter a number between 10 and 300 seconds.')
            return
        await update_group_config(gkey, seconds_per_question=val)
    elif field == "lead":
        try:
            val = int(raw)
            if not (5 <= val <= 180):
                raise ValueError
        except Exception:
            await msg.reply_text('❌ Please enter a number between 5 and 180 minutes.')
            return
        await update_group_config(gkey, generation_lead_minutes=val)
    elif field == "topic":
        try:
            val = int(raw)
            if val < 0:
                raise ValueError
        except Exception:
            await msg.reply_text('❌ Please enter a valid numeric Topic ID (or 0 for General).')
            return
        await update_group_config(gkey, thread_id=(val if val > 0 else None))
    elif field == "title":
        if len(raw) < 3 or len(raw) > 100:
            await msg.reply_text('❌ Title must be between 3 and 100 characters.')
            return
        await update_group_config(gkey, title_template=raw)
    else:
        context.user_data.pop("aq_awaiting_input", None)
        return

    context.user_data.pop("aq_awaiting_input", None)
    if field in {"time", "count", "timer", "topic", "title"}:
        await update_group_config(gkey, last_completed_slot=None, last_generation_slot=None, last_alert_slot=None)
        await _sync_after_settings_change(context.application, gkey, reason=f"{field.title()} Updated")
    root = await get_config()
    await msg.reply_text(
        "✅ <b>Updated &amp; Synced!</b>\n\n" + await _autoquiz_panel_text(root),
        reply_markup=_autoquiz_panel_keyboard(root),
        parse_mode="HTML",
    )


# ============================================================
# DAILY GENERATION, ALERTS & MULTI-GROUP SCHEDULER
# ============================================================

async def _target_is_valid(application, chat_id: int) -> bool:
    try:
        me = await application.bot.get_me()
        member = await application.bot.get_chat_member(chat_id, me.id)
        return member.status in {"member", "administrator", "creator"}
    except Exception:
        return False


async def _generate_daily_quiz(application, *, slot: str, target_time: datetime, configured_subject: str, gcfg: dict):
    if not gcfg.get("chat_id"):
        raise RuntimeError("Target group is not configured.")
    target_chat_id = int(gcfg["chat_id"])
    if not await _target_is_valid(application, target_chat_id):
        raise RuntimeError(f"Bot is not a member of group {target_chat_id}, or access could not be verified.")

    # ELISHA_AI_SYLLABUS_AND_GUARD_PIPELINE_V1
    from app.services.autoquiz_ai_syllabus_guard import (
        resolve_effective_day_items,
        guard_quiz_batch_before_save,
    )
    _day_name = WEEKDAY_NAMES[target_time.weekday()]
    items, _syllabus_meta = await resolve_effective_day_items(
        SessionLocal, gcfg, _day_name, target_time=target_time
    )
    if not items:
        items = _schedule_items(gcfg, _day_name)
    if not items:
        raise RuntimeError('No Subject + Chapter is configured for today.')

    # ELISHA_AUTOQUIZ_SMART_PICKER_AND_AI_GUARD_V3
    count = int(gcfg.get("question_count", DEFAULT_COUNT))
    from app.services.autoquiz_smart_picker import smart_pick_and_verify_questions

    # ELISHA_ZERO_DUPLICATE_FRESH_HISTORY_V6
    questions, pick_stats = await smart_pick_and_verify_questions(
        SessionLocal,
        items,
        count,
        bot=application.bot,
        chat_id=target_chat_id,
        verify_with_ai=True,
        concurrency=4,
    )
    questions, _final_guard_stats = await guard_quiz_batch_before_save(
        SessionLocal,
        questions,
        items,
        count,
        strict_ai=bool(gcfg.get("ai_guard_strict", True)),
        auto_heal=bool(gcfg.get("ai_auto_heal", True)),
    )
    if len(questions) < count:
        raise RuntimeError(
            f"Only {len(questions)} verified unique questions are available after AI quality check; {count} required."
        )
    try:
        application.bot_data[f"aq_last_pick_stats:{target_chat_id}"] = pick_stats
    except Exception:
        pass

    subjects = list(dict.fromkeys(x["subject"] for x in items))
    generator_subject = subjects[0] if len(subjects) == 1 else "Mixed"
    source_label = " + ".join(f"{x['subject']} → {x['chapter']}" for x in items)
    date_label = target_time.strftime("%d %b %Y")
    title = _render_quiz_title(gcfg, target_time, generator_subject)
    old_title = f"🤖 {generator_subject} AutoQuiz — {len(items)} sources — {date_label}"
    thread_id = gcfg.get("thread_id") or await _fetch_setquiz_thread_id_from_db(target_chat_id)

    async with SessionLocal() as session:
        existing = await session.execute(
            select(Quiz)
            .where(
                Quiz.target_chat_id == target_chat_id,
                Quiz.title.in_([title, old_title]),
                Quiz.description.like("🤖 Daily AutoQuiz |%"),
            )
            .order_by(Quiz.id.desc())
        )
        existing_quiz = existing.scalars().first()

        # ELISHA_AUTOQUIZ_EXACT_COUNT_AND_ADAPTIVE_ALERT_V2
        if existing_quiz is not None:
            from sqlalchemy import func as _sq_func
            from app.models.question import Question as _QModel

            existing_q_count = (
                await session.execute(
                    select(_sq_func.count(_QModel.id)).where(_QModel.quiz_id == existing_quiz.id)
                )
            ).scalar_one() or 0
            existing_desc = str(existing_quiz.description or "")
            same_count = int(existing_q_count) == int(count)
            same_sources = source_label in existing_desc

            latest_run_result = await session.execute(
                select(QuizRun)
                .where(QuizRun.quiz_id == existing_quiz.id)
                .order_by(QuizRun.id.desc())
                .limit(1)
            )
            latest_run = latest_run_result.scalars().first()

            if latest_run is not None and latest_run.status == "running":
                return existing_quiz.id, latest_run.id, "already_exists"

            if same_count and same_sources:
                now_ist = datetime.now(IST).replace(tzinfo=None)
                scheduled_at = target_time.replace(tzinfo=None)
                if scheduled_at <= now_ist:
                    scheduled_at = now_ist + timedelta(minutes=2)
                desired_timer = int(gcfg.get("seconds_per_question", DEFAULT_TIMER))

                if latest_run is not None and latest_run.status == "scheduled":
                    changed = False
                    if latest_run.scheduled_at != scheduled_at:
                        latest_run.scheduled_at = scheduled_at
                        changed = True
                    if int(latest_run.seconds_per_question or 0) != desired_timer:
                        latest_run.seconds_per_question = desired_timer
                        changed = True
                    if changed:
                        await session.commit()
                        return existing_quiz.id, latest_run.id, "rescheduled"
                    return existing_quiz.id, latest_run.id, "already_exists"

                run_service = QuizRunService(QuizRunRepository(session))
                run = await run_service.create_run(
                    existing_quiz.id,
                    scheduled_at=scheduled_at,
                    seconds_per_question=desired_timer,
                    status="scheduled",
                    subject=generator_subject,
                    target_chat_id=target_chat_id,
                    target_thread_id=thread_id,
                )
                await session.commit()
                return existing_quiz.id, run.id, "rescheduled"
            else:
                # Question count (e.g. 20 -> 45) or syllabus changed!
                # Cancel any pending scheduled run on the old quiz and build a brand-new exact-count quiz!
                if latest_run is not None and latest_run.status == "scheduled":
                    latest_run.status = "cancelled"
                    await session.commit()

        quiz_service = QuizService(session)
        quiz = await quiz_service.create_quiz_with_questions(
            title=title,
            description=(
                f"🤖 Daily AutoQuiz | {source_label}\n"
                f"Generated automatically from the existing question library for {date_label}."
            ),
            questions=questions,
            subject=generator_subject,
            target_chat_id=target_chat_id,
            target_thread_id=thread_id,
        )

        run_service = QuizRunService(QuizRunRepository(session))
        now_ist = datetime.now(IST).replace(tzinfo=None)
        scheduled_at = target_time.replace(tzinfo=None)
        if scheduled_at <= now_ist:
            scheduled_at = now_ist + timedelta(minutes=2)

        run = await run_service.create_run(
            quiz.id,
            scheduled_at=scheduled_at,
            seconds_per_question=int(gcfg.get("seconds_per_question", DEFAULT_TIMER)),
            status="scheduled",
            subject=generator_subject,
            target_chat_id=target_chat_id,
            target_thread_id=thread_id,
        )
        await session.commit()

    return quiz.id, run.id, "created"


async def _daily_worker(application, gkey: str, slot: str, target_time: datetime, subject: str, gcfg: dict):
    # ELISHA_SLOT_LOCK_V1
    from app.services.autoquiz_ai_syllabus_guard import get_slot_lock
    _slock = get_slot_lock(gcfg.get("chat_id") or gkey, slot)
    if _slock.locked():
        return
    g_label = str(gcfg.get("group_title") or gkey)
    try:
        quiz_id, run_id, result = await _generate_daily_quiz(
            application,
            slot=slot,
            target_time=target_time,
            configured_subject=subject,
            gcfg=gcfg,
        )
        await update_group_config(
            gkey,
            last_completed_slot=slot,
            last_error=None,
            last_generation_slot=slot,
        )
        if result in {"created", "rescheduled"}:
            heading = "🤖 AUTOQUIZ READY" if result == "created" else "♻️ AUTOQUIZ RESCHEDULED"
            pstats = (application.bot_data or {}).get(f"aq_last_pick_stats:{gcfg.get('chat_id')}") or {}
            stats_extra = ""
            if pstats:
                df = pstats.get("difficulty") or {}
                stats_extra = (
                    f"\n📊 Mix: 🟢 Easy {df.get('easy', 0)} • 🟡 Med {df.get('medium', 0)} • 🔴 Hard {df.get('hard', 0)}"
                    f"\n📖 Chapters Covered: {pstats.get('chapters_covered', '?')}/{pstats.get('chapters_configured', '?')}"
                    f"\n🛡️ AI Guard: ✅ {pstats.get('selected', 0)} clean"
                    f" • 🛠️ {pstats.get('ai_fixed', 0)} fixed"
                    f" • 🗑️ {pstats.get('ai_deleted_replaced', 0)} replaced"
                )
            await _send_owner(
                application,
                f"{heading}\n\n"
                f"👥 Group: {g_label}\n"
                f"📚 {subject}\n"
                f"🆔 Quiz: {quiz_id}  |  🚀 Run: {run_id}\n"
                f"⏰ Target: {_format_time(target_time.strftime('%H:%M'))} IST"
                f"{stats_extra}",
            )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        await update_group_config(
            gkey,
            last_error=f"{type(exc).__name__}: {exc}",
            last_generation_slot=slot,
        )
        await _send_owner(
            application,
            f"❌ AUTOQUIZ FAILED\n\n"
            f"👥 Group: {g_label}\n"
            f"📚 Subject: {subject}\n"
            f"⏰ Slot: {slot} IST\n"
            f"Error: {type(exc).__name__}: {exc}",
        )
        print(f"❌ Daily AutoQuiz failed ({g_label}): {type(exc).__name__}: {exc}", flush=True)


def _autoquiz_alert_key(now: datetime, target: datetime, kind: str) -> str:
    return f"{target.strftime('%Y-%m-%d %H:%M')}|{kind}"


async def _send_autoquiz_day_alert(
    application,
    gkey: str,
    gcfg: dict,
    day: str,
    target: datetime,
    kind: str,
    *,
    force: bool = False,
):
    chat_id = gcfg.get("chat_id")
    if not chat_id or (not force and not gcfg.get("alerts_enabled", True)):
        return None
    items = _schedule_items(gcfg, day)
    if not items:
        return None

    old_message_id = gcfg.get("last_alert_message_id")
    old_chat_id = gcfg.get("last_alert_chat_id") or chat_id
    extra_del: list[int] = []
    if old_message_id:
        if int(old_chat_id) == int(chat_id):
            extra_del.append(int(old_message_id))
        else:
            try:
                await application.bot.delete_message(chat_id=int(old_chat_id), message_id=int(old_message_id))
            except Exception:
                pass

    grouped_chapters: dict[str, list[str]] = {}
    for item in items:
        s = str(item["subject"]).strip() or "Mixed"
        c = str(item["chapter"]).strip() or "Chapter"
        grouped_chapters.setdefault(s, [])
        if c not in grouped_chapters[s]:
            grouped_chapters[s].append(c)

    subject_chapters = list(grouped_chapters.items())
    subject_text = " + ".join(grouped_chapters.keys())
    chapter_text = " + ".join(dict.fromkeys(c for cs in grouped_chapters.values() for c in cs))
    alert_title = _render_quiz_title(gcfg, target, subject_text)

    try:
        from app.handlers.quiz import send_scheduled_quiz_alert
        context = SimpleNamespace(bot=application.bot, application=application)
        try:
            target_chat = await application.bot.get_chat(int(chat_id))
            group_title = str(getattr(target_chat, "title", None) or gcfg.get("group_title") or chat_id)
        except Exception:
            group_title = str(gcfg.get("group_title") or chat_id)

        sent = await send_scheduled_quiz_alert(
            context=context,
            chat_id=int(chat_id),
            group_title=group_title,
            title=alert_title,
            subject=subject_text,
            chapter=chapter_text,
            subject_chapters=subject_chapters,
            total_questions=int(gcfg.get("question_count", DEFAULT_COUNT)),
            seconds_per_question=int(gcfg.get("seconds_per_question", DEFAULT_TIMER)),
            scheduled_at=target.replace(tzinfo=None),
            message_thread_id=(int(gcfg["thread_id"]) if gcfg.get("thread_id") else await _fetch_setquiz_thread_id_from_db(int(chat_id))),
            ui_key="group_autoquiz_alert_v1",
            alert_kind=kind,
            force=force,
            extra_delete_ids=extra_del,
        )
        if sent is not None and getattr(sent, "message_id", None) is not None:
            await update_group_config(
                gkey,
                group_title=group_title,
                last_alert_message_id=int(sent.message_id),
                last_alert_chat_id=int(chat_id),
            )
            return sent
    except Exception as exc:
        print(f"⚠️ AutoQuiz alert failed (chat={chat_id}, kind={kind}): {type(exc).__name__}: {exc}", flush=True)
    return None


async def _cancel_pending_autoquiz_runs_for_group(chat_id: int) -> int:
    """Cancel stale scheduled (non-running) Daily AutoQuiz runs for this chat so exact count/timer rebuilds."""
    cancelled = 0
    try:
        async with SessionLocal() as session:
            q_res = await session.execute(
                select(Quiz.id).where(
                    Quiz.target_chat_id == int(chat_id),
                    Quiz.description.like("🤖 Daily AutoQuiz |%"),
                )
            )
            q_ids = [r[0] for r in q_res.all()]
            if q_ids:
                r_res = await session.execute(
                    select(QuizRun).where(
                        QuizRun.quiz_id.in_(q_ids),
                        QuizRun.status == "scheduled",
                    )
                )
                for run in r_res.scalars().all():
                    run.status = "cancelled"
                    cancelled += 1
                if cancelled:
                    await session.commit()
    except Exception as exc:
        print(f"⚠️ Could not cancel stale AutoQuiz runs (chat={chat_id}): {exc}", flush=True)
    return cancelled


async def _trigger_instant_group_alert(application, gkey: str, *, alert_kind: str = "Quiz Updated"):
    """Immediately send a fresh synced Quiz Alert for today's (or next upcoming) scheduled quiz."""
    root = await get_config()
    gcfg = (root.get("groups") or {}).get(str(gkey))
    if not gcfg or not gcfg.get("chat_id") or not gcfg.get("alerts_enabled", True):
        return None
    now_ist = datetime.now(IST)
    today_day = WEEKDAY_NAMES[now_ist.weekday()]
    chosen_day = None
    chosen_target = None

    if _schedule_items(gcfg, today_day):
        _, t_dt = _slot_for(now_ist, gcfg["time_ist"])
        if t_dt > now_ist:
            chosen_day = today_day
            chosen_target = t_dt

    if chosen_target is None:
        for offset in range(1, 8):
            cand_dt = now_ist + timedelta(days=offset)
            cand_day = WEEKDAY_NAMES[cand_dt.weekday()]
            if _schedule_items(gcfg, cand_day):
                chosen_day = cand_day
                _, chosen_target = _slot_for(cand_dt, gcfg["time_ist"])
                break

    if not chosen_day or chosen_target is None:
        return None

    return await _send_autoquiz_day_alert(
        application,
        str(gkey),
        gcfg,
        chosen_day,
        chosen_target,
        alert_kind,
        force=True,
    )



# ELISHA_SETQUIZ_TOPIC_AND_LIVE_SYNC_V4
_LIVE_SYNC_DEBOUNCE_TASKS: dict[str, asyncio.Task] = {}


async def _fetch_setquiz_thread_id_from_db(chat_id: int) -> int | None:
    try:
        from app.models.group import Group as _GrpModel
        async with SessionLocal() as session:
            res = await session.execute(
                select(_GrpModel.quiz_thread_id).where(_GrpModel.id == int(chat_id))
            )
            tid = res.scalar_one_or_none()
            return int(tid) if tid is not None and int(tid) > 0 else None
    except Exception:
        return None


async def _sync_setquiz_topics_into_config(root: dict, *, overwrite_all: bool = False) -> dict:
    """Sync /setquiz `quiz_thread_id` from DB into AutoQuiz groups whenever missing (or forced)."""
    groups = root.get("groups") or {}
    if not groups:
        return root
    try:
        from app.models.group import Group as _GrpModel
        async with SessionLocal() as session:
            res = await session.execute(select(_GrpModel.id, _GrpModel.quiz_thread_id))
            db_map = {
                str(int(gid)): (int(tid) if tid is not None and int(tid) > 0 else None)
                for gid, tid in res.all()
            }
    except Exception:
        return root

    changed = False
    for gkey, gcfg in list(groups.items()):
        if gkey not in db_map:
            continue
        db_tid = db_map[gkey]
        cur_tid = gcfg.get("thread_id")
        if overwrite_all:
            if cur_tid != db_tid:
                gcfg["thread_id"] = db_tid
                changed = True
        else:
            # Auto-fill from /setquiz whenever AutoQuiz has None/General but DB has a /setquiz topic!
            if not cur_tid and db_tid is not None:
                gcfg["thread_id"] = db_tid
                changed = True

    if changed:
        def _apply(r: dict):
            for k, v in (r.get("groups") or {}).items():
                if k in db_map:
                    db_t = db_map[k]
                    if overwrite_all or (not v.get("thread_id") and db_t is not None):
                        v["thread_id"] = db_t
        return await save_root_config(_apply)
    return root


async def sync_setquiz_topic_for_group(chat_id: int, thread_id: int | None) -> bool:
    """Called directly by /setquiz command so AutoQuiz stays 100% synced with /setquiz."""
    root = await get_config()
    gkey = str(int(chat_id))
    if gkey not in (root.get("groups") or {}):
        return False
    clean_tid = int(thread_id) if (thread_id is not None and int(thread_id) > 0) else None
    await update_group_config(
        gkey,
        thread_id=clean_tid,
        last_completed_slot=None,
        last_generation_slot=None,
        last_alert_slot=None,
    )
    await _cancel_pending_autoquiz_runs_for_group(int(chat_id))
    return True


async def _live_edit_or_refresh_group_alert(
    application,
    gkey: str,
    *,
    reason: str = "Live Updated",
    send_if_missing: bool = False,
) -> None:
    """Live-edit the posted group Quiz Alert in-place with latest Subject/Chapters/Time/Count/Timer."""
    root = await get_config()
    root = await _sync_setquiz_topics_into_config(root)
    gcfg = (root.get("groups") or {}).get(str(gkey))
    if not gcfg or not gcfg.get("chat_id"):
        return

    chat_id = int(gcfg["chat_id"])
    now_ist = datetime.now(IST)
    today_day = WEEKDAY_NAMES[now_ist.weekday()]

    chosen_day = None
    chosen_target = None
    if _schedule_items(gcfg, today_day):
        _, t_dt = _slot_for(now_ist, gcfg["time_ist"])
        chosen_day = today_day
        chosen_target = t_dt
    else:
        for offset in range(1, 8):
            cand_dt = now_ist + timedelta(days=offset)
            cand_day = WEEKDAY_NAMES[cand_dt.weekday()]
            if _schedule_items(gcfg, cand_day):
                chosen_day = cand_day
                _, chosen_target = _slot_for(cand_dt, gcfg["time_ist"])
                break

    if not chosen_day or chosen_target is None:
        return

    items = _schedule_items(gcfg, chosen_day)
    if not items:
        return

    grouped_chapters: dict[str, list[str]] = {}
    for item in items:
        s = str(item["subject"]).strip() or "Mixed"
        c = str(item["chapter"]).strip() or "Chapter"
        grouped_chapters.setdefault(s, [])
        if c not in grouped_chapters[s]:
            grouped_chapters[s].append(c)

    subject_chapters = list(grouped_chapters.items())
    subject_text = " + ".join(grouped_chapters.keys())
    chapter_text = " + ".join(dict.fromkeys(c for cs in grouped_chapters.values() for c in cs))
    alert_title = _render_quiz_title(gcfg, chosen_target, subject_text)

    thread_id = int(gcfg["thread_id"]) if gcfg.get("thread_id") else await _fetch_setquiz_thread_id_from_db(chat_id)
    known_mid = gcfg.get("last_alert_message_id")
    if gcfg.get("last_alert_chat_id") and int(gcfg["last_alert_chat_id"]) != chat_id:
        known_mid = None

    try:
        target_chat = await application.bot.get_chat(chat_id)
        group_title = str(getattr(target_chat, "title", None) or gcfg.get("group_title") or chat_id)
    except Exception:
        group_title = str(gcfg.get("group_title") or chat_id)

    from app.services.quiz_alert_engine import live_update_existing_quiz_alert

    ctx = SimpleNamespace(bot=application.bot, application=application)
    allow_send = bool(
        send_if_missing
        and gcfg.get("enabled")
        and gcfg.get("alerts_enabled", True)
        and chosen_target > now_ist
    )
    res = await live_update_existing_quiz_alert(
        ctx,
        chat_id=chat_id,
        group_title=group_title,
        title=alert_title,
        subject=subject_text,
        chapter=chapter_text,
        subject_chapters=subject_chapters,
        total_questions=int(gcfg.get("question_count", DEFAULT_COUNT)),
        seconds_per_question=int(gcfg.get("seconds_per_question", DEFAULT_TIMER)),
        scheduled_at=chosen_target.replace(tzinfo=None),
        message_thread_id=thread_id,
        known_message_id=(int(known_mid) if known_mid else None),
        alert_kind=reason,
        send_if_missing=allow_send,
        use_ai=False,
    )
    if res is not None and getattr(res, "message_id", None) is not None:
        await update_group_config(
            str(gkey),
            group_title=group_title,
            last_alert_message_id=int(res.message_id),
            last_alert_chat_id=chat_id,
            alert_message_ids=list(dict.fromkeys(list(gcfg.get("alert_message_ids") or []) + [int(res.message_id)])),
        )


def _schedule_debounced_live_sync(
    application,
    gkey: str,
    *,
    reason: str = "Syllabus Updated",
    delay: float = 1.2,
) -> None:
    """Debounce rapid chapter/subject clicks so Telegram gets 1 clean live edit with zero FloodWait."""
    key = str(gkey)
    prev = _LIVE_SYNC_DEBOUNCE_TASKS.get(key)
    if prev is not None and not prev.done():
        prev.cancel()

    async def _runner():
        try:
            await asyncio.sleep(delay)
            await update_group_config(
                key,
                last_completed_slot=None,
                last_generation_slot=None,
                last_alert_slot=None,
            )
            root = await get_config()
            gcfg = (root.get("groups") or {}).get(key)
            if gcfg and gcfg.get("chat_id"):
                await _cancel_pending_autoquiz_runs_for_group(int(gcfg["chat_id"]))
            await _live_edit_or_refresh_group_alert(
                application,
                key,
                reason=reason,
                send_if_missing=False,
            )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            print(f"⚠️ Debounced AutoQuiz live sync failed ({key}): {exc}", flush=True)
        finally:
            if _LIVE_SYNC_DEBOUNCE_TASKS.get(key) is asyncio.current_task():
                _LIVE_SYNC_DEBOUNCE_TASKS.pop(key, None)

    _LIVE_SYNC_DEBOUNCE_TASKS[key] = asyncio.create_task(_runner())


async def _sync_after_settings_change(application, gkey: str, *, reason: str = "Live Updated") -> None:
    """Invalidate stale scheduled AutoQuiz runs & LIVE-EDIT the posted group alert in-place!"""
    root = await get_config()
    root = await _sync_setquiz_topics_into_config(root)
    gcfg = (root.get("groups") or {}).get(str(gkey))
    if not gcfg or not gcfg.get("chat_id"):
        return
    await _cancel_pending_autoquiz_runs_for_group(int(gcfg["chat_id"]))
    await _live_edit_or_refresh_group_alert(
        application,
        str(gkey),
        reason=reason,
        send_if_missing=bool(gcfg.get("enabled") and gcfg.get("alerts_enabled", True)),
    )


async def _check_autoquiz_morning_alerts(application, gkey: str, gcfg: dict, now: datetime, day: str, target: datetime) -> None:
    if not gcfg.get("chat_id") or not gcfg.get("alerts_enabled", True) or not _schedule_items(gcfg, day):
        return
    # ELISHA_AUTODELETE_ON_QUIZ_START_V2
    try:
        from app.services.autoquiz_alert_settings_ui import sync_chat_alert_prefs_from_gcfg
        sync_chat_alert_prefs_from_gcfg(gcfg)
    except Exception:
        pass
    if now.replace(tzinfo=None) >= target.replace(tzinfo=None):
        if gcfg.get("alert_delete_on_start", True) and (gcfg.get("last_alert_message_id") or gcfg.get("alert_message_ids")):
            try:
                from app.services.quiz_alert_engine import cleanup_all_quiz_alerts_on_start
                _tid = int(gcfg["thread_id"]) if gcfg.get("thread_id") else None
                await cleanup_all_quiz_alerts_on_start(application.bot, int(gcfg["chat_id"]), _tid)
            except Exception:
                pass
        return

    from app.services.quiz_alert_engine import should_send_adaptive_alert

    thread_id = int(gcfg["thread_id"]) if gcfg.get("thread_id") else None
    due, due_kind = should_send_adaptive_alert(
        now,
        target,
        chat_id=int(gcfg["chat_id"]),
        thread_id=thread_id,
    )
    if not due:
        return

    sent = await _send_autoquiz_day_alert(application, gkey, gcfg, day, target, due_kind)
    if sent is not None:
        key = _autoquiz_alert_key(now, target, f"{due_kind}@{now.strftime('%H:%M')}")
        await update_group_config(gkey, last_alert_slot=key)


async def _check_single_group_due(application, gkey: str, gcfg: dict, now: datetime) -> None:
    if not gcfg.get("enabled") or not gcfg.get("chat_id"):
        return

    day = WEEKDAY_NAMES[now.weekday()]
    items = _schedule_items(gcfg, day)
    if not items:
        return
    configured_subject = " + ".join(dict.fromkeys(x["subject"] for x in items))

    time_ist = str(gcfg.get("time_ist", "20:00"))
    try:
        _, target = _slot_for(now, time_ist)
    except Exception:
        return

    await _check_autoquiz_morning_alerts(application, gkey, gcfg, now, day, target)

    lead = max(5, int(gcfg.get("generation_lead_minutes", DEFAULT_GENERATION_LEAD_MINUTES)))
    generation_start = target - timedelta(minutes=lead)
    if now < generation_start or now > target + timedelta(minutes=5):
        return

    slot = target.strftime("%Y-%m-%d %H:%M")
    if gcfg.get("last_completed_slot") == slot:
        return

    task_key = f"{gkey}|{slot}"
    tasks = application.bot_data.setdefault("autoquiz_daily_tasks", {})
    existing_task = tasks.get(task_key)
    if existing_task is not None and not existing_task.done():
        return

    await update_group_config(gkey, last_generation_slot=slot)

    task = asyncio.create_task(
        _daily_worker(application, gkey, slot, target, configured_subject, copy.deepcopy(gcfg)),
        name=f"autoquiz-{gkey}-{slot}",
    )
    tasks[task_key] = task
    task.add_done_callback(lambda _t: tasks.pop(task_key, None))


async def check_due_autoquiz_daily(application):
    # ELISHA_WEEKLY_AUTOSYNC_TICK_V2
    try:
        from app.services.autoquiz_ai_syllabus_guard import ensure_weekly_auto_syllabus_synced_for_today
        await ensure_weekly_auto_syllabus_synced_for_today(SessionLocal, get_config, save_root_config)
    except Exception:
        pass
    """Called by QuizRunScheduler every 30 seconds across ALL configured groups."""
    root = await get_config()
    if not root.get("global_enabled", True):
        return
    groups = root.get("groups") or {}
    if not groups:
        return
    now = datetime.now(IST)
    for gkey, gcfg in list(groups.items()):
        try:
            await _check_single_group_due(application, gkey, gcfg, now)
        except Exception as exc:
            print(f"⚠️ AutoQuiz scheduler error for group {gkey}: {type(exc).__name__}: {exc}", flush=True)


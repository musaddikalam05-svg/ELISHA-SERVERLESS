"""Live-working handlers for the previously pending/popup /settings sections.

Keeps the original /settings layout, group selector, and all working sections
(Quiz & Polls, Chatty AI, Moderation, Anti-Spam, More Settings) 100% untouched.

Upgrades ONLY the pending/popup sections to real live-working panels:
  - Welcome Messages (DB welcome_enabled toggle + custom welcome text)
  - Leave Messages (ON/OFF toggle + custom leave text)
  - Settings & Utility (Rules editor, Notes editor, Live Pin/Member info)
  - Tagging & Broadcast (Auto-Tag, Scheduled Tags, Recurring Msg toggles + Live /announce sender)
  - Engagement (Kudos, Performance, Kill Game, Daily Pep Talk, Study-Buddy toggles)
  - Study Tracker / Syllabus Lookups / Exam Target: NEET / Premium (Live per-group toggles)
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
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "quiz_bot.db"
STORE_FILE = ROOT / "app" / "data" / "group_live_settings.json"


# ============================================================
# PERSISTENT PER-GROUP STORAGE + DB SYNC
# ============================================================

def _read_store() -> dict:
    try:
        if STORE_FILE.exists():
            data = json.loads(STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_store(data: dict) -> None:
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STORE_FILE)


def _get_group_cfg(group_id: int) -> dict:
    store = _read_store()
    g = store.get(str(group_id))
    if not isinstance(g, dict):
        g = {}
    return {
        "welcome_text": g.get("welcome_text") or "👋 Welcome {first_name} to the group! Glad to have you here.",
        "leave_enabled": bool(g.get("leave_enabled", False)),
        "leave_text": g.get("leave_text") or "👋 {first_name} has left the group.",
        "rules_text": g.get("rules_text") or "1. Be respectful\n2. No spam or links\n3. Stay on topic",
        "notes_text": g.get("notes_text") or "No group notes saved yet.",
        "eng_kudos": bool(g.get("eng_kudos", True)),
        "eng_performance": bool(g.get("eng_performance", True)),
        "eng_kill": bool(g.get("eng_kill", False)),
        "eng_pep": bool(g.get("eng_pep", True)),
        "eng_matching": bool(g.get("eng_matching", False)),
        "bc_autotag": bool(g.get("bc_autotag", False)),
        "bc_scheduled": bool(g.get("bc_scheduled", False)),
        "bc_recurring": bool(g.get("bc_recurring", True)),
        "study_tracker": bool(g.get("study_tracker", True)),
        "syllabus_lookup": bool(g.get("syllabus_lookup", True)),
        "exam_target": str(g.get("exam_target") or "NEET"),
        "premium_enabled": bool(g.get("premium_enabled", False)),
        "warn_limit": int(g.get("warn_limit", 3)),
        "warn_punishment": g.get("warn_punishment") if g.get("warn_punishment") in ("off", "kick", "mute", "ban") else "mute",
        "warn_duration_seconds": int(g.get("warn_duration_seconds", 1800)),
        "raid_protection": bool(g.get("raid_protection", False)),
    }


def _update_group_cfg(group_id: int, **changes) -> dict:
    store = _read_store()
    gkey = str(group_id)
    cur = store.get(gkey)
    if not isinstance(cur, dict):
        cur = {}
    cur.update(changes)
    store[gkey] = cur
    _write_store(store)
    return _get_group_cfg(group_id)


def _db_get_welcome_enabled(group_id: int) -> bool:
    if not DB_PATH.exists():
        return False
    try:
        conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
        try:
            row = conn.execute("SELECT welcome_enabled FROM groups WHERE id = ?", (int(group_id),)).fetchone()
            return bool(row[0]) if row else False
        finally:
            conn.close()
    except Exception:
        return False


def _db_set_welcome_enabled(group_id: int, enabled: bool) -> None:
    if not DB_PATH.exists():
        return
    conn = sqlite3.connect(str(DB_PATH), timeout=5.0)
    try:
        conn.execute("UPDATE groups SET welcome_enabled = ? WHERE id = ?", (int(bool(enabled)), int(group_id)))
        conn.commit()
    finally:
        conn.close()


def _db_get_group_title(group_id: int) -> str:
    if not DB_PATH.exists():
        return str(group_id)
    try:
        conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
        try:
            row = conn.execute("SELECT title FROM groups WHERE id = ?", (int(group_id),)).fetchone()
            return str(row[0]) if row and row[0] else str(group_id)
        finally:
            conn.close()
    except Exception:
        return str(group_id)


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and query.message:
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


# ============================================================
# PANEL RENDERERS (Matching Original /settings Look & Feel)
# ============================================================

async def _render_welcome(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.welcome_custom_service import get_welcome_cfg
    on = await asyncio.to_thread(_db_get_welcome_enabled, group_id)
    wcfg = get_welcome_cfg(group_id)
    mode = wcfg["welcome_mode"]
    del_last = wcfg["welcome_delete_last"]

    status_txt = "On ✅" if on else "Off ❌"
    mode_txt = (
        "Send the welcome message at every join of the users in the group"
        if mode == "always"
        else "Send the welcome message only on the 1st join of a user"
    )
    text = (
        "💬 <b>Welcome Message</b>\n"
        "From this menu you can set a welcome message that will be sent when someone joins the group.\n\n"
        f"<b>Status:</b> {status_txt}\n"
        f"<b>Mode:</b> {mode_txt}"
    )
    always_lbl = "🛎 Always send ✅" if mode == "always" else "🛎 Always send"
    first_lbl = "1️⃣ Send 1st join ✅" if mode == "first_join" else "1️⃣ Send 1st join"
    del_lbl = f"♻️ Delete last message {'✅' if del_last else '❌'}"

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✖️ Turn off", callback_data=f"welcome_action:{group_id}:off"),
            InlineKeyboardButton("✔️ Turn on", callback_data=f"welcome_action:{group_id}:on"),
        ],
        [InlineKeyboardButton("✍🏻 Customize message", callback_data=f"wcustom:{group_id}:menu")],
        [
            InlineKeyboardButton(always_lbl, callback_data=f"wcustom:{group_id}:mode_always"),
            InlineKeyboardButton(first_lbl, callback_data=f"wcustom:{group_id}:mode_first"),
        ],
        [InlineKeyboardButton(del_lbl, callback_data=f"wcustom:{group_id}:del_last")],
        [InlineKeyboardButton("🔙 Back", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb


def _extract_rich_html(msg) -> str:
    """Preserve Telegram Premium Custom Emojis (<tg-emoji>), native formatting, AND manual HTML tags."""
    raw_plain = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    entities = getattr(msg, "entities", None) or getattr(msg, "caption_entities", None) or ()
    if not entities:
        return raw_plain

    html_out = (
        getattr(msg, "text_html", None)
        or getattr(msg, "caption_html", None)
        or raw_plain
    ).strip()

    safe_tag_re = re.compile(
        r"&lt;(/?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|blockquote|tg-spoiler|a(?:\s+href=[^&]+)?|tg-emoji(?:\s+emoji-id=[^&]+)?))&gt;",
        re.I,
    )
    html_out = safe_tag_re.sub(lambda m: '<' + m.group(1).replace('&quot;', '"') + '>', html_out)
    return html_out



async def _render_welcome_customize(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.welcome_custom_service import get_welcome_cfg
    wcfg = get_welcome_cfg(group_id)
    has_text = bool((wcfg.get("welcome_text") or "").strip())
    has_media = bool(wcfg.get("welcome_media") and wcfg["welcome_media"].get("file_id"))
    has_btns = bool(wcfg.get("welcome_buttons"))
    tid = wcfg.get("welcome_thread_id")
    topic_line = f"\n🗂 Topic: <code>#{tid}</code> ✅" if tid else ""

    text = (
        "💬 <b>Welcome Message</b>\n\n"
        f"📄 Text {'✅' if has_text else '❌'}\n"
        f"📸 Media {'✅' if has_media else '❌'}\n"
        f"🔡 Buttons {'✅' if has_btns else '❌'}"
        f"{topic_line}\n\n"
        "👉 Use the buttons below to choose what you want to set"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📄 Text", callback_data=f"wcustom:{group_id}:text"),
            InlineKeyboardButton("👀 See", callback_data=f"wcustom:{group_id}:see_text"),
        ],
        [
            InlineKeyboardButton("📸 Media", callback_data=f"wcustom:{group_id}:media"),
            InlineKeyboardButton("👀 See", callback_data=f"wcustom:{group_id}:see_media"),
        ],
        [
            InlineKeyboardButton("🔡 Buttons", callback_data=f"wcustom:{group_id}:buttons"),
            InlineKeyboardButton("👀 See", callback_data=f"wcustom:{group_id}:see_buttons"),
        ],
        [InlineKeyboardButton("⚡ Create buttons easily (Visual Studio)", callback_data=f"ebtn:open:welcome_msg:{group_id}")],
        [InlineKeyboardButton("👀 Full preview", callback_data=f"wcustom:{group_id}:preview")],
        [InlineKeyboardButton("🗂 Select a Topic 🆕", callback_data=f"wcustom:{group_id}:topic")],
        [InlineKeyboardButton("🔙 Back", callback_data=f"settings_welcome:{group_id}")],
    ])
    return text, kb


async def _render_leave(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.welcome_custom_service import get_leave_cfg
    lcfg = get_leave_cfg(group_id)
    on = bool(lcfg.get("leave_enabled", False))
    del_last = bool(lcfg.get("leave_delete_last", False))
    status_txt = "On ✅" if on else "Off ❌"
    text = (
        "🚪 <b>Leave Message</b>\n"
        "From this menu you can set a leave message that will be sent when someone leaves the group.\n\n"
        f"<b>Status:</b> {status_txt}"
    )
    del_lbl = f"♻️ Delete last message {'✅' if del_last else '❌'}"
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✖️ Turn off", callback_data=f"leave_action:{group_id}:off"),
            InlineKeyboardButton("✔️ Turn on", callback_data=f"leave_action:{group_id}:on"),
        ],
        [InlineKeyboardButton("✍🏻 Customize message", callback_data=f"lcustom:{group_id}:menu")],
        [InlineKeyboardButton(del_lbl, callback_data=f"lcustom:{group_id}:del_last")],
        [InlineKeyboardButton("🔙 Back", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb


async def _render_leave_customize(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    from app.services.welcome_custom_service import get_leave_cfg
    lcfg = get_leave_cfg(group_id)
    has_text = bool((lcfg.get("leave_text") or "").strip())
    has_media = bool(lcfg.get("leave_media") and lcfg["leave_media"].get("file_id"))
    has_btns = bool(lcfg.get("leave_buttons"))
    tid = lcfg.get("leave_thread_id")
    topic_line = f"\n🗂 Topic: <code>#{tid}</code> ✅" if tid else ""

    text = (
        "🚪 <b>Leave Message</b>\n\n"
        f"📄 Text {'✅' if has_text else '❌'}\n"
        f"📸 Media {'✅' if has_media else '❌'}\n"
        f"🔡 Buttons {'✅' if has_btns else '❌'}"
        f"{topic_line}\n\n"
        "👉 Use the buttons below to choose what you want to set"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📄 Text", callback_data=f"lcustom:{group_id}:text"),
            InlineKeyboardButton("👀 See", callback_data=f"lcustom:{group_id}:see_text"),
        ],
        [
            InlineKeyboardButton("📸 Media", callback_data=f"lcustom:{group_id}:media"),
            InlineKeyboardButton("👀 See", callback_data=f"lcustom:{group_id}:see_media"),
        ],
        [
            InlineKeyboardButton("🔡 Buttons", callback_data=f"lcustom:{group_id}:buttons"),
            InlineKeyboardButton("👀 See", callback_data=f"lcustom:{group_id}:see_buttons"),
        ],
        [InlineKeyboardButton("⚡ Create buttons easily (Visual Studio)", callback_data=f"ebtn:open:leave_msg:{group_id}")],
        [InlineKeyboardButton("👀 Full preview", callback_data=f"lcustom:{group_id}:preview")],
        [InlineKeyboardButton("🗂 Select a Topic 🆕", callback_data=f"lcustom:{group_id}:topic")],
        [InlineKeyboardButton("🔙 Back", callback_data=f"settings_leave:{group_id}")],
    ])
    return text, kb


async def _render_engagement(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    def b(v): return "🟢" if v else "⚪"
    text = (
        "🏆 <b>Engagement</b>\n\n"
        "<i>Points, leaderboards, and playful mini-games that keep the group active.</i>\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• 👍 Kudos: <b>{'ON' if cfg['eng_kudos'] else 'OFF'}</b>\n"
        f"• 📊 Performance: <b>{'ON' if cfg['eng_performance'] else 'OFF'}</b>\n"
        f"• 🔪 Kill Game: <b>{'ON' if cfg['eng_kill'] else 'OFF'}</b>\n"
        f"• 💬 Daily Pep Talk: <b>{'ON' if cfg['eng_pep'] else 'OFF'}</b>\n"
        f"• 🤝 AI Study-Buddy: <b>{'ON' if cfg['eng_matching'] else 'OFF'}</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<i>Tap any button below to toggle live:</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"{b(cfg['eng_kudos'])} 👍 Kudos", callback_data=f"engagement_action:{group_id}:kudos"),
            InlineKeyboardButton(f"{b(cfg['eng_performance'])} 📊 Performance", callback_data=f"engagement_action:{group_id}:performance"),
        ],
        [
            InlineKeyboardButton(f"{b(cfg['eng_kill'])} 🔪 Kill Game", callback_data=f"engagement_action:{group_id}:kill"),
            InlineKeyboardButton(f"{b(cfg['eng_pep'])} 💬 Daily Pep Talk", callback_data=f"engagement_action:{group_id}:pep"),
        ],
        [
            InlineKeyboardButton(f"{b(cfg['eng_matching'])} 🤝 AI Study-Buddy", callback_data=f"engagement_action:{group_id}:matching"),
        ],
        [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb


async def _render_utility(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    rules_prev = html.escape(cfg["rules_text"][:140])
    notes_prev = html.escape(cfg["notes_text"][:140])
    text = (
        "⚙️ <b>Settings &amp; Utility</b>\n\n"
        "<i>Rules, notes, pins, and everyday group admin tools.</i>\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📜 <b>Rules:</b>\n<i>{rules_prev}</i>\n\n"
        f"📝 <b>Notes:</b>\n<i>{notes_prev}</i>\n"
        "━━━━━━━━━━━━━━━━━━"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✏️ Edit Rules", callback_data=f"utility_action:{group_id}:rules"),
            InlineKeyboardButton("✏️ Edit Notes", callback_data=f"utility_action:{group_id}:notes"),
        ],
        [
            InlineKeyboardButton("📤 Post Rules to Group", callback_data=f"setlive:post_rules:{group_id}"),
            InlineKeyboardButton("📤 Post Notes to Group", callback_data=f"setlive:post_notes:{group_id}"),
        ],
        [
            InlineKeyboardButton("👥 Member Tools", callback_data=f"adv:{group_id}:page:members"),
            InlineKeyboardButton("🔐 Blocks & Guards", callback_data=f"adv:{group_id}:page:blocks"),
        ],
        [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb


async def _render_broadcast(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    text = (
        "📢 <b>Tagging &amp; Broadcast</b>\n\n"
        "<i>Broadcasting messages and tagging members directly from DM.</i>\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• 🔔 Daily Auto-Tag: <b>{'🟢 ON' if cfg['bc_autotag'] else '⚪ OFF'}</b>\n"
        f"• 🗓️ Scheduled Tags: <b>{'🟢 ON' if cfg['bc_scheduled'] else '⚪ OFF'}</b>\n"
        f"• 📌 Daily Recurring Msg: <b>{'🟢 ON' if cfg['bc_recurring'] else '⚪ OFF'}</b>\n"
        "━━━━━━━━━━━━━━━━━━"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"🔔 Auto-Tag · {'ON' if cfg['bc_autotag'] else 'OFF'}",
                callback_data=f"broadcast_action:{group_id}:autotag",
            ),
            InlineKeyboardButton(
                f"🗓️ Scheduled · {'ON' if cfg['bc_scheduled'] else 'OFF'}",
                callback_data=f"broadcast_action:{group_id}:scheduled",
            ),
        ],
        [
            InlineKeyboardButton(
                f"📌 Recurring Message · {'ON' if cfg['bc_recurring'] else 'OFF'}",
                callback_data=f"broadcast_action:{group_id}:recurring",
            )
        ],
        [
            InlineKeyboardButton("📣 Send Announcement Now", callback_data=f"broadcast_action:{group_id}:announce"),
        ],
        [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb


async def _render_section(group_id: int, section: str) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    title = html.escape(await asyncio.to_thread(_db_get_group_title, group_id))

    if section == "study":
        on = cfg["study_tracker"]
        text = (
            f"📈 <b>Study Tracker</b> — {title}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"Status: <b>{'🟢 ENABLED' if on else '⚪ DISABLED'}</b>\n\n"
            'Members can track their daily study hours, goals, and streaks.'
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{'🔴 Disable' if on else '🟢 Enable'} Study Tracker", callback_data=f"setlive:tog:study_tracker:{group_id}:study")],
            [InlineKeyboardButton("⏳ Daily NEET Countdown Poster Studio", callback_data=f"cdstudio:open:{group_id}:{group_id}")],
            [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
        ])
        return text, kb

    if section == "syllabus":
        on = cfg["syllabus_lookup"]
        text = (
            f"📚 <b>Syllabus Lookups</b> — {title}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"Status: <b>{'🟢 ENABLED' if on else '⚪ DISABLED'}</b>\n\n"
            'Group members can look up NEET/NCERT chapters and syllabus details.'
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"{'🔴 Disable' if on else '🟢 Enable'} Syllabus Lookups", callback_data=f"setlive:tog:syllabus_lookup:{group_id}:syllabus")],
            [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
        ])
        return text, kb

    if section == "neet":
        cur = cfg["exam_target"]
        targets = ("NEET", "JEE", "BOARDS", "GENERAL")
        row = [
            InlineKeyboardButton(f"{'✅ ' if cur == t else ''}{t}", callback_data=f"setlive:exam:{t}:{group_id}")
            for t in targets
        ]
        text = (
            f"🧬 <b>Exam Target</b> — {title}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"Current Target: <b>{html.escape(cur)}</b>\n\n"
            'Select the exam mode for this group:'
        )
        kb = InlineKeyboardMarkup([
            row[:2],
            row[2:],
            [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
        ])
        return text, kb

    # premium
    on = cfg["premium_enabled"]
    text = (
        f"✨ <b>Premium Features</b> — {title}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Group Premium Status: <b>{'🌟 ACTIVE' if on else '⚪ STANDARD'}</b>\n\n"
        'Toggle premium perks ON/OFF for this group via Owner override.'
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"{'⚪ Set Standard' if on else '🌟 Activate Premium'}", callback_data=f"setlive:tog:premium_enabled:{group_id}:premium")],
        [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
    ])
    return text, kb



def _db_list_exempt_topics(group_id: int) -> list[int]:
    if not DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "emergency_mute_exempt_topics" not in tables:
                return []
            rows = conn.execute(
                "SELECT thread_id FROM emergency_mute_exempt_topics WHERE chat_id = ? ORDER BY thread_id",
                (int(group_id),),
            ).fetchall()
            return [int(r[0]) for r in rows]
        finally:
            conn.close()
    except Exception:
        return []


def _format_warn_duration(seconds: int) -> str:
    secs = int(seconds or 0)
    if secs <= 0:
        return "Forever"
    parts = []
    months, rem = divmod(secs, 30 * 86400)
    days, rem = divmod(rem, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs_left = divmod(rem, 60)
    if months:
        parts.append(f"{months} {'Month' if months == 1 else 'Months'}")
    if days:
        parts.append(f"{days} {'Day' if days == 1 else 'Days'}")
    if hours:
        parts.append(f"{hours} {'Hour' if hours == 1 else 'Hours'}")
    if minutes:
        parts.append(f"{minutes} {'Minute' if minutes == 1 else 'Minutes'}")
    if secs_left:
        parts.append(f"{secs_left} {'Second' if secs_left == 1 else 'Seconds'}")
    return " ".join(parts) if parts else "Forever"


def _parse_warn_duration(raw: str) -> int | None:
    """Parse durations like '3 month 2 days 12 hours 4 minutes 34 seconds', '30m', '2h 15m', etc."""
    text_val = (raw or "").strip().lower()
    if not text_val:
        return None
    if text_val.isdigit():
        total = int(text_val)
    else:
        units = {
            "mo": 30 * 86400, "mon": 30 * 86400, "month": 30 * 86400, "months": 30 * 86400,
            "w": 7 * 86400, "wk": 7 * 86400, "week": 7 * 86400, "weeks": 7 * 86400,
            "d": 86400, "day": 86400, "days": 86400,
            "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
            "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
            "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
        }
        matches = re.findall(r"(\d+)\s*([a-z]+)", text_val)
        if not matches:
            return None
        total = 0
        for num_s, unit in matches:
            if unit not in units:
                return None
            total += int(num_s) * units[unit]
    if total < 30 or total > 365 * 86400:
        return None
    return total


def _db_list_warned_users(group_id: int) -> list[tuple[int, int]]:
    if not DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "group_warnings" not in tables:
                return []
            rows = conn.execute(
                "SELECT user_id, warning_count FROM group_warnings "
                "WHERE chat_id = ? AND warning_count > 0 "
                "ORDER BY warning_count DESC, updated_at DESC LIMIT 20",
                (int(group_id),),
            ).fetchall()
            return [(int(r[0]), int(r[1])) for r in rows]
        finally:
            conn.close()
    except Exception:
        return []


def _db_clear_user_warnings(group_id: int, user_id: int | None = None) -> int:
    if not DB_PATH.exists():
        return 0
    conn = sqlite3.connect(str(DB_PATH), timeout=5.0)
    try:
        if user_id is None:
            cur = conn.execute("UPDATE group_warnings SET warning_count = 0 WHERE chat_id = ? AND warning_count > 0", (int(group_id),))
        else:
            cur = conn.execute("UPDATE group_warnings SET warning_count = 0 WHERE chat_id = ? AND user_id = ?", (int(group_id), int(user_id)))
        conn.commit()
        return int(cur.rowcount or 0)
    finally:
        conn.close()


async def _render_antispam_warnings(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    limit = int(cfg.get("warn_limit", 3))
    pun = str(cfg.get("warn_punishment", "mute"))
    dur = int(cfg.get("warn_duration_seconds", 1800))

    if pun == "off":
        pun_display = "Off"
    elif pun == "kick":
        pun_display = "Kick"
    elif pun == "mute":
        pun_display = f"Mute {_format_warn_duration(dur)}" if dur > 0 else "Mute (Forever)"
    else:
        pun_display = "Ban"

    text = (
        "❗ <b>User warnings</b>\n"
        "The warning system allows you to give <u>warnings to users</u> for incorrect behavior in the group, "
        "before actually punishing them.\n\n"
        "From this menu you can set:\n"
        "• the <u>punishment</u> for users who exceed the maximum of warnings allowed\n"
        "• the <u>maximum number of warns allowed</u>\n\n"
        f"<b>Punishment:</b> {pun_display}\n"
        f"<b>Max Warns allowed:</b> {limit}"
    )

    off_lbl = "✖️ Off ✅" if pun == "off" else "✖️ Off"
    kick_lbl = "❗ Kick ✅" if pun == "kick" else "❗ Kick"
    mute_lbl = "🔇 Mute ✅" if pun == "mute" else "🔇 Mute"
    ban_lbl = "🚫 Ban ✅" if pun == "ban" else "🚫 Ban"

    rows = [
        [InlineKeyboardButton("📄 Warned List", callback_data=f"setlive:warn_list:{group_id}")],
        [
            InlineKeyboardButton(off_lbl, callback_data=f"setlive:warn_pun:off:{group_id}"),
            InlineKeyboardButton(kick_lbl, callback_data=f"setlive:warn_pun:kick:{group_id}"),
        ],
        [
            InlineKeyboardButton(mute_lbl, callback_data=f"setlive:warn_pun:mute:{group_id}"),
            InlineKeyboardButton(ban_lbl, callback_data=f"setlive:warn_pun:ban:{group_id}"),
        ],
    ]

    if pun == "mute":
        rows.append([InlineKeyboardButton("🔇⏱ Set mute duration", callback_data=f"setlive:warn_dur:{group_id}")])

    num_row = [
        InlineKeyboardButton(f"{n} ✅" if limit == n else str(n), callback_data=f"setlive:warn_max:{n}:{group_id}")
        for n in (2, 3, 4, 5, 6)
    ]
    rows.append(num_row)
    rows.append([
        InlineKeyboardButton("🔙 Back", callback_data=f"settings_antispam:{group_id}"),
        InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}"),
    ])
    return text, InlineKeyboardMarkup(rows)


async def _render_warned_list(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    limit = int(cfg.get("warn_limit", 3))
    warned = await asyncio.to_thread(_db_list_warned_users, group_id)
    lines = [
        "📄 <b>Warned Users List</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    rows = []
    if not warned:
        lines.append("No users currently have active warnings in this group.")
    else:
        for uid, cnt in warned[:12]:
            lines.append(f"• <code>{uid}</code> — <b>{cnt}/{limit}</b> warnings")
            rows.append([InlineKeyboardButton(f"🧹 Clear {uid} ({cnt}/{limit})", callback_data=f"setlive:warn_clr:{group_id}:{uid}")])
        rows.append([InlineKeyboardButton("🗑️ Clear ALL Warnings", callback_data=f"setlive:warn_clr_all:{group_id}")])
    rows.append([InlineKeyboardButton("🔙 Back", callback_data=f"antispam_action:{group_id}:warnings")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_antispam_general(group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _get_group_cfg(group_id)
    raid_on = bool(cfg.get("raid_protection", False))
    exempt_ids = await asyncio.to_thread(_db_list_exempt_topics, group_id)
    exempt_str = ", ".join(f"#{t}" for t in exempt_ids) if exempt_ids else "None"
    text = (
        "⚙️ <b>General</b>\n"
        "<i>Anti-Spam › General</i>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"▸ <b>/raidprotection</b> — Raid Protection: <b>{'🟢 ON' if raid_on else '⚪ OFF'}</b>.\n\n"
        "▸ <b>/exempttopic</b> — Exempts a forum topic from Night Mode / Class Mode / General Mute. "
        "Run directly inside the topic so the bot knows which topic to exempt.\n\n"
        f"▸ <b>/exempttopics</b> — Currently exempt topics: <code>{exempt_str}</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"🚨 /RAIDPROTECTION · {'ON' if raid_on else 'OFF'}",
                callback_data=f"setlive:raid:{group_id}",
            ),
            InlineKeyboardButton(
                "🔓 /EXEMPTTOPIC",
                callback_data=f"setlive:exempt_info:{group_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                f"📋 /EXEMPTTOPICS ({len(exempt_ids)})",
                callback_data=f"setlive:exempt_list:{group_id}",
            )
        ],
        [
            InlineKeyboardButton("🔙 BACK", callback_data=f"settings_antispam:{group_id}"),
            InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
        ],
    ])
    return text, kb


# ============================================================
# CALLBACK & TEXT INPUT ROUTERS
# ============================================================

async def _settings_live_callback(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    query = update.callback_query
    user = update.effective_user
    if query is None or user is None:
        return
    data = query.data or ""
    if data.startswith("wbtn:"):
        parts = data.split(":")
        if len(parts) == 4:
            gid, r_idx, c_idx = int(parts[1]), int(parts[2]), int(parts[3])
            from app.services.welcome_custom_service import get_welcome_cfg
            btns = get_welcome_cfg(gid).get("welcome_buttons") or []
            if 0 <= r_idx < len(btns) and 0 <= c_idx < len(btns[r_idx]):
                b = btns[r_idx][c_idx]
                await query.answer(b.get("value") or "Info", show_alert=(b.get("type") == "alert"))
                raise ApplicationHandlerStop
        await query.answer()
        raise ApplicationHandlerStop

    # ELISHA_SETTINGS_RBAC_V92: Role-based /Settings access + 3-tier Turn-ON Ownership Lock
    from app.services.settings_rbac_pro import (
        NO_ACCESS_ALERT as _RBAC_NO_ACCESS,
        can_manage_group_settings as _rbac_can_manage,
        enforce_toggle_lock as _rbac_enforce_toggle,
        extract_settings_group_id as _rbac_extract_gid,
    )
    _sl_gid = _rbac_extract_gid(data)
    if _sl_gid is not None:
        if not await _rbac_can_manage(context.bot, _sl_gid, user.id):
            try:
                await query.answer(_RBAC_NO_ACCESS, show_alert=True)
            except Exception:
                pass
            raise ApplicationHandlerStop
    elif not _elisha_eq_owner(user.id, owner_id):
        try:
            await query.answer(_RBAC_NO_ACCESS, show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop
    context.user_data.pop("setlive_input", None)

    # ---- Openers ----
    # ---- Welcome Message Studio (wcustom:*) ----
    if data.startswith("wcustom:"):
        parts = data.split(":", 2)
        if len(parts) != 3:
            return
        gid, act = int(parts[1]), parts[2]
        from app.services.welcome_custom_service import (
            get_welcome_cfg,
            update_welcome_cfg,
            send_rendered_welcome,
        )

        if act == "menu":
            await query.answer()
            text, kb = await _render_welcome_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "mode_always":
            await query.answer("🛎 Mode: Always send")
            update_welcome_cfg(gid, welcome_mode="always")
            text, kb = await _render_welcome(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "mode_first":
            await query.answer("1️⃣ Mode: Send 1st join only")
            update_welcome_cfg(gid, welcome_mode="first_join")
            text, kb = await _render_welcome(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "del_last":
            wcfg = get_welcome_cfg(gid)
            nv = not wcfg["welcome_delete_last"]
            if not await _rbac_enforce_toggle(context.bot, query, gid, "welcome:delete_last", "Welcome Delete Last", turning_on=nv):
                raise ApplicationHandlerStop
            update_welcome_cfg(gid, welcome_delete_last=nv)
            await query.answer(f"♻️ Delete last message: {'ON' if nv else 'OFF'}")
            text, kb = await _render_welcome(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "text":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "welcome_text", "gid": gid}
            owner_name = html.escape(user.first_name or "Owner")
            await _safe_edit(
                query,
                f"<b>{owner_name}</b>, send now the message you want to set!\n\n"
                "You can use <b>HTML</b> and:\n"
                "• <code>{ID}</code> = user ID\n"
                "• <code>{NAME}</code> = user name\n"
                "• <code>{SURNAME}</code> = user surname\n"
                "• <code>{NAMESURNAME}</code> = name and surname\n"
                "• <code>{LANG}</code> = user language\n"
                "• <code>{DATE}</code> = current date\n"
                "• <code>{TIME}</code> = current time\n"
                "• <code>{WEEKDAY}</code> = week day\n"
                "• <code>{MENTION}</code> = link to the user profile\n"
                "• <code>{USERNAME}</code> = username\n"
                "• <code>{GROUPNAME}</code> = group name\n"
                "• <code>{RULES}</code> = group regulation",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove message", callback_data=f"wcustom:{gid}:rm_text")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"wcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_text":
            update_welcome_cfg(gid, welcome_text="")
            await query.answer("🚫 Welcome text removed.")
            text, kb = await _render_welcome_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "media":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "welcome_media", "gid": gid}
            await _safe_edit(
                query,
                "👉 <b>Send now the media</b> (photos, videos, GIFs, stickers, documents) you want to set.\n"
                "<i>You can also enter a caption.</i>",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove message", callback_data=f"wcustom:{gid}:rm_media")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"wcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_media":
            update_welcome_cfg(gid, welcome_media=None)
            await query.answer("🚫 Welcome media removed.")
            text, kb = await _render_welcome_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "buttons":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "welcome_buttons", "gid": gid}
            await _safe_edit(
                query,
                "👉 <b>Set the buttons to be placed under the message</b>\n"
                "Send a message structured as follows:\n\n"
                "• <b>Add a single button:</b>\n"
                "<code>Button title - t.me/LinkExample</code>\n\n"
                "• <b>Add multiple buttons on a single line:</b>\n"
                "<code>Button 1 - t.me/Link1 &amp;&amp; Button 2 - t.me/Link2</code>\n\n"
                "• <b>Add multiple rows of buttons:</b>\n"
                "<code>Button 1 - t.me/Link1\nButton 2 - t.me/Link2</code>\n\n"
                "<u>Special buttons</u>\n"
                "• <b>Popup toast:</b>\n"
                "<code>Button title - popup: Popup text</code>\n"
                "• <b>Alert modal:</b>\n"
                "<code>Button title - alert: Alert text</code>",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove Keyboard", callback_data=f"wcustom:{gid}:rm_buttons")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"wcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_buttons":
            update_welcome_cfg(gid, welcome_buttons=[], welcome_buttons_raw="")
            await query.answer("🚫 Welcome buttons removed.")
            text, kb = await _render_welcome_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "see_text":
            wcfg = get_welcome_cfg(gid)
            t = (wcfg.get("welcome_text") or "").strip()
            if not t:
                await query.answer("❌ No welcome text set.", show_alert=True)
            else:
                await query.answer()
                await context.bot.send_message(
                    chat_id=user.id,
                    text="📄 <b>Saved Welcome Text:</b>\n\n" + html.escape(t),
                    parse_mode="HTML",
                )
            raise ApplicationHandlerStop

        if act == "see_media":
            wcfg = get_welcome_cfg(gid)
            m = wcfg.get("welcome_media")
            if not m or not m.get("file_id"):
                await query.answer("❌ No welcome media set.", show_alert=True)
            else:
                await query.answer()
                mt, fid = m["type"], m["file_id"]
                if mt == "photo":
                    await context.bot.send_photo(chat_id=user.id, photo=fid, caption="📸 Saved Welcome Photo")
                elif mt == "video":
                    await context.bot.send_video(chat_id=user.id, video=fid, caption="🎬 Saved Welcome Video")
                elif mt == "animation":
                    await context.bot.send_animation(chat_id=user.id, animation=fid, caption="🎞 Saved Welcome GIF")
                elif mt == "sticker":
                    await context.bot.send_sticker(chat_id=user.id, sticker=fid)
                elif mt == "document":
                    await context.bot.send_document(chat_id=user.id, document=fid, caption="📎 Saved Welcome Document")
            raise ApplicationHandlerStop

        if act == "see_buttons":
            wcfg = get_welcome_cfg(gid)
            raw_b = (wcfg.get("welcome_buttons_raw") or "").strip()
            if not raw_b:
                await query.answer("❌ No welcome buttons set.", show_alert=True)
            else:
                await query.answer()
                await context.bot.send_message(
                    chat_id=user.id,
                    text="🔡 <b>Saved Welcome Buttons:</b>\n\n<code>" + html.escape(raw_b) + "</code>",
                    parse_mode="HTML",
                )
            raise ApplicationHandlerStop

        if act == "preview":
            wcfg = get_welcome_cfg(gid)
            if not (wcfg.get("welcome_text") or wcfg.get("welcome_media")):
                await query.answer("❌ Set Text or Media first to preview.", show_alert=True)
                raise ApplicationHandlerStop
            await query.answer("👀 Sending preview...")
            gname = await asyncio.to_thread(_db_get_group_title, gid)
            try:
                await send_rendered_welcome(
                    context.bot,
                    target_chat_id=user.id,
                    source_group_id=gid,
                    user=user,
                    group_name=gname,
                )
            except Exception as exc:
                await context.bot.send_message(chat_id=user.id, text=f"❌ Preview error: {exc}")
            raise ApplicationHandlerStop

        if act == "topic":
            await query.answer()
            wcfg = get_welcome_cfg(gid)
            tid = wcfg.get("welcome_thread_id")
            cur_line = f"\n<b>Current Topic:</b> <code>#{tid}</code>\n" if tid else "\n<b>Current Topic:</b> General (Default)\n"
            rows = []
            if tid:
                rows.append([InlineKeyboardButton("💬 Reset to General", callback_data=f"wcustom:{gid}:topic_clear")])
            rows.append([InlineKeyboardButton("🔙 Back", callback_data=f"wcustom:{gid}:menu")])
            await _safe_edit(
                query,
                "🗂 <b>Select a Topic</b>\n"
                'If you use "Topics" in your group, you can decide which topic the bot should send welcome messages in.\n'
                f"{cur_line}\n"
                "To do so, go to the chosen Topic and send this command:\n"
                "<code>/topic_welcome</code>\n\n"
                'If you don\'t use "Topics", ignore this setting.',
                InlineKeyboardMarkup(rows),
            )
            raise ApplicationHandlerStop

        if act == "topic_clear":
            update_welcome_cfg(gid, welcome_thread_id=None)
            await query.answer("💬 Welcome topic reset to General.")
            text, kb = await _render_welcome_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

    if data.startswith("antispam_action:"):
        parts = data.split(":", 2)
        if len(parts) == 3 and parts[2] in ("warnings", "general"):
            await query.answer()
            gid = int(parts[1])
            if parts[2] == "warnings":
                text, kb = await _render_antispam_warnings(gid)
            else:
                text, kb = await _render_antispam_general(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop
        return

    if data.startswith("settings_welcome:"):
        await query.answer()
        gid = int(data.split(":", 1)[1])
        text, kb = await _render_welcome(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- Leave Message Studio (lcustom:*) ----
    if data.startswith("lcustom:"):
        from app.services.welcome_custom_service import (
            get_leave_cfg,
            update_leave_cfg,
            send_rendered_leave,
            build_welcome_keyboard,
        )
        parts = data.split(":")
        gid = int(parts[1])
        act = parts[2] if len(parts) > 2 else "menu"

        if act == "menu":
            context.user_data.pop("setlive_input", None)
            await query.answer()
            text, kb = await _render_leave_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "del_last":
            lcfg = get_leave_cfg(gid)
            nv = not bool(lcfg.get("leave_delete_last", False))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "leave:delete_last", "Leave Delete Last", turning_on=nv):
                raise ApplicationHandlerStop
            update_leave_cfg(gid, leave_delete_last=nv)
            await query.answer(f"♻️ Delete last message: {'ON' if nv else 'OFF'}")
            text, kb = await _render_leave(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "text":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "leave_text", "gid": gid}
            await _safe_edit(
                query,
                "📄 <b>Set Leave Text</b>\n\n"
                "Send your custom leave message (Telegram <b>Quotes</b>, Bold, Italic &amp; HTML supported!).\n"
                "Placeholders: <code>{NAME}</code>, <code>{MENTION}</code>, <code>{USERNAME}</code>, <code>{GROUPNAME}</code>\n"
                "Send <code>/cancel</code> to keep unchanged.",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove message", callback_data=f"lcustom:{gid}:rm_text")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"lcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_text":
            update_leave_cfg(gid, leave_text="")
            await query.answer("Leave text removed")
            text, kb = await _render_leave_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "see_text":
            lcfg = get_leave_cfg(gid)
            lt = (lcfg.get("leave_text") or "").strip()
            if not lt:
                await query.answer("No leave text set yet.", show_alert=True)
            else:
                await query.answer()
                await context.bot.send_message(chat_id=query.from_user.id, text=lt, parse_mode="HTML")
            raise ApplicationHandlerStop

        if act == "media":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "leave_media", "gid": gid}
            await _safe_edit(
                query,
                "📸 <b>Set Leave Media</b>\n\nSend a Photo, Video, GIF, Document or Sticker.",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove media", callback_data=f"lcustom:{gid}:rm_media")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"lcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_media":
            update_leave_cfg(gid, leave_media=None)
            await query.answer("Leave media removed")
            text, kb = await _render_leave_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "see_media":
            lcfg = get_leave_cfg(gid)
            m = lcfg.get("leave_media")
            if not m or not m.get("file_id"):
                await query.answer("No leave media set yet.", show_alert=True)
            else:
                await query.answer()
                mt, fid = m.get("type"), m.get("file_id")
                uid = query.from_user.id
                if mt == "photo":
                    await context.bot.send_photo(chat_id=uid, photo=fid)
                elif mt == "video":
                    await context.bot.send_video(chat_id=uid, video=fid)
                elif mt == "animation":
                    await context.bot.send_animation(chat_id=uid, animation=fid)
                elif mt == "sticker":
                    await context.bot.send_sticker(chat_id=uid, sticker=fid)
                else:
                    await context.bot.send_document(chat_id=uid, document=fid)
            raise ApplicationHandlerStop

        if act == "buttons":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "leave_buttons", "gid": gid}
            await _safe_edit(
                query,
                "🔡 <b>Set Leave Buttons</b>\n\n"
                "Format: <code>Button Name - https://t.me/YourLink</code>\n"
                "Use <code>&&</code> for same row, new line for next row.",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("🚫 Remove Keyboard", callback_data=f"lcustom:{gid}:rm_buttons")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"lcustom:{gid}:menu")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "rm_buttons":
            update_leave_cfg(gid, leave_buttons=[], leave_buttons_raw="")
            await query.answer("Leave buttons removed")
            text, kb = await _render_leave_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "see_buttons":
            lcfg = get_leave_cfg(gid)
            raw_b = (lcfg.get("leave_buttons_raw") or "").strip()
            if not raw_b:
                await query.answer("No leave buttons set yet.", show_alert=True)
            else:
                await query.answer()
                kb_prev = build_welcome_keyboard(lcfg.get("leave_buttons") or [], gid)
                await context.bot.send_message(
                    chat_id=query.from_user.id,
                    text=f"🔡 <b>Leave Buttons:</b>\n<code>{html.escape(raw_b)}</code>",
                    reply_markup=kb_prev,
                    parse_mode="HTML",
                )
            raise ApplicationHandlerStop

        if act == "preview":
            await query.answer("Sending full preview...")
            try:
                chat_obj = await context.bot.get_chat(gid)
                gname = getattr(chat_obj, "title", None) or "Group"
            except Exception:
                gname = "Group"
            sent = await send_rendered_leave(
                context.bot,
                target_chat_id=query.from_user.id,
                source_group_id=gid,
                user=query.from_user,
                group_name=gname,
                fallback_text="",
            )
            if sent is None:
                await context.bot.send_message(chat_id=query.from_user.id, text="⚠️ Set Leave Text or Media first to preview.")
            raise ApplicationHandlerStop

        if act == "topic":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "leave_topic", "gid": gid}
            lcfg = get_leave_cfg(gid)
            rows = []
            if lcfg.get("leave_thread_id"):
                rows.append([InlineKeyboardButton("💬 Reset to General", callback_data=f"lcustom:{gid}:topic_clear")])
            rows.append([InlineKeyboardButton("🔙 Back", callback_data=f"lcustom:{gid}:menu")])
            await _safe_edit(
                query,
                "🗂 <b>Select Leave Topic</b>\n\nSend the <b>Topic Thread ID</b> number (or tap Reset to General).",
                InlineKeyboardMarkup(rows),
            )
            raise ApplicationHandlerStop

        if act == "topic_clear":
            update_leave_cfg(gid, leave_thread_id=None)
            await query.answer("Topic reset to General")
            text, kb = await _render_leave_customize(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

    if data.startswith("settings_leave:"):
        await query.answer()
        gid = int(data.split(":", 1)[1])
        text, kb = await _render_leave(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    if data.startswith("settings_engagement:"):
        await query.answer()
        gid = int(data.split(":", 1)[1])
        text, kb = await _render_engagement(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    if data.startswith("settings_utility:"):
        await query.answer()
        gid = int(data.split(":", 1)[1])
        text, kb = await _render_utility(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    if data.startswith("settings_broadcast:"):
        await query.answer()
        gid = int(data.split(":", 1)[1])
        text, kb = await _render_broadcast(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    if data.startswith("settings_section:"):
        parts = data.split(":")
        if len(parts) == 3 and parts[2] in ("study", "syllabus", "neet", "premium"):
            await query.answer()
            text, kb = await _render_section(int(parts[1]), parts[2])
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop
        return

    # ---- Welcome Actions ----
    if data.startswith("welcome_action:"):
        _, gid_s, act = data.split(":", 2)
        gid = int(gid_s)
        if act in ("on", "off", "status"):
            cur = await asyncio.to_thread(_db_get_welcome_enabled, gid)
            nv = True if act == "on" else (False if act == "off" else (not cur))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "welcome:enabled", "Welcome Messages", turning_on=nv):
                raise ApplicationHandlerStop
            await asyncio.to_thread(_db_set_welcome_enabled, gid, nv)
            await query.answer(f"Welcome Messages {'ON 🟢' if nv else 'OFF 🔴'}")
        elif act == "text":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "welcome_text", "gid": gid}
            await _safe_edit(
                query,
                "✏️ <b>Send New Welcome Message Text:</b>\n\nYou can use <code>{first_name}</code> placeholder.",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"settings_welcome:{gid}")]]),
            )
            raise ApplicationHandlerStop
        text, kb = await _render_welcome(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- Leave Actions ----
    if data.startswith("leave_action:"):
        _, gid_s, act = data.split(":", 2)
        gid = int(gid_s)
        cfg = _get_group_cfg(gid)
        if act in ("on", "off", "status"):
            nv = True if act == "on" else (False if act == "off" else (not cfg["leave_enabled"]))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "leave:enabled", "Leave Messages", turning_on=nv):
                raise ApplicationHandlerStop
            _update_group_cfg(gid, leave_enabled=nv)
            await query.answer(f"Leave Messages {'ON 🟢' if nv else 'OFF 🔴'}")
        elif act == "text":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "leave_text", "gid": gid}
            await _safe_edit(
                query,
                "✏️ <b>Send New Leave Message Text:</b>\n\nYou can use <code>{first_name}</code> placeholder.",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"settings_leave:{gid}")]]),
            )
            raise ApplicationHandlerStop
        text, kb = await _render_leave(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- Engagement Actions ----
    if data.startswith("engagement_action:"):
        _, gid_s, act = data.split(":", 2)
        gid = int(gid_s)
        key_map = {
            "kudos": "eng_kudos",
            "performance": "eng_performance",
            "kill": "eng_kill",
            "pep": "eng_pep",
            "matching": "eng_matching",
        }
        k = key_map.get(act)
        if k:
            cfg = _get_group_cfg(gid)
            nv = not cfg[k]
            if not await _rbac_enforce_toggle(context.bot, query, gid, f"eng:{k}", f"Engagement ({act.title()})", turning_on=nv):
                raise ApplicationHandlerStop
            _update_group_cfg(gid, **{k: nv})
        await query.answer()
        text, kb = await _render_engagement(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- Utility Actions ----
    if data.startswith("utility_action:"):
        await query.answer()
        _, gid_s, act = data.split(":", 2)
        gid = int(gid_s)
        if act == "rules":
            context.user_data["setlive_input"] = {"kind": "rules_text", "gid": gid}
            await _safe_edit(
                query,
                "📜 <b>Send New Group Rules Text:</b>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"settings_utility:{gid}")]]),
            )
            raise ApplicationHandlerStop
        if act == "notes":
            context.user_data["setlive_input"] = {"kind": "notes_text", "gid": gid}
            await _safe_edit(
                query,
                "📝 <b>Send New Group Notes Text:</b>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"settings_utility:{gid}")]]),
            )
            raise ApplicationHandlerStop
        text, kb = await _render_utility(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- Broadcast Actions ----
    if data.startswith("broadcast_action:"):
        _, gid_s, act = data.split(":", 2)
        gid = int(gid_s)
        cfg = _get_group_cfg(gid)
        _bc_map = {"autotag": ("bc_autotag", "Auto-Tag"), "scheduled": ("bc_scheduled", "Scheduled Broadcast"), "recurring": ("bc_recurring", "Recurring Broadcast")}
        if act in _bc_map:
            _bf, _bl = _bc_map[act]
            nv = not cfg[_bf]
            if not await _rbac_enforce_toggle(context.bot, query, gid, f"bc:{_bf}", _bl, turning_on=nv):
                raise ApplicationHandlerStop
            _update_group_cfg(gid, **{_bf: nv})
            await query.answer()
        elif act == "announce":
            await query.answer()
            context.user_data["setlive_input"] = {"kind": "announce_now", "gid": gid}
            await _safe_edit(
                query,
                '📣 <b>Send Announcement Message:</b>\n\nAny text you send will be posted directly to this group.',
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"settings_broadcast:{gid}")]]),
            )
            raise ApplicationHandlerStop
        text, kb = await _render_broadcast(gid)
        await _safe_edit(query, text, kb)
        raise ApplicationHandlerStop

    # ---- setlive:* sub-actions ----
    if data.startswith("setlive:"):
        parts = data.split(":")
        act = parts[1]
        if act == "warn_pun" and len(parts) == 4:
            pun_val, gid = parts[2], int(parts[3])
            if pun_val in ("off", "kick", "mute", "ban"):
                _update_group_cfg(gid, warn_punishment=pun_val)
            await query.answer(f"Punishment: {pun_val.title()}")
            text, kb = await _render_antispam_warnings(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_max" and len(parts) == 4:
            max_val, gid = int(parts[2]), int(parts[3])
            _update_group_cfg(gid, warn_limit=max_val)
            await query.answer(f"Max Warns set to {max_val}")
            text, kb = await _render_antispam_warnings(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_dur" and len(parts) == 3:
            await query.answer()
            gid = int(parts[2])
            cfg = _get_group_cfg(gid)
            pun_title = "Ban" if cfg["warn_punishment"] == "ban" else "Mute"
            cur_dur = _format_warn_duration(cfg["warn_duration_seconds"])
            context.user_data["setlive_input"] = {"kind": "warn_duration", "gid": gid}
            await _safe_edit(
                query,
                f"Send now the duration of the chosen punishment (<b>{pun_title}</b>)\n\n"
                "<b>Minimum:</b> 30 seconds\n"
                "<b>Maximum:</b> 365 days\n\n"
                "<b>Example of format:</b> <code>3 month 2 days 12 hours 4 minutes 34 seconds</code>\n\n"
                f"<b>Current duration:</b> {cur_dur}",
                InlineKeyboardMarkup([
                    [InlineKeyboardButton("0️⃣ Remove duration", callback_data=f"setlive:warn_dur_rm:{gid}")],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"antispam_action:{gid}:warnings")],
                ]),
            )
            raise ApplicationHandlerStop

        if act == "warn_dur_rm" and len(parts) == 3:
            gid = int(parts[2])
            _update_group_cfg(gid, warn_duration_seconds=0)
            await query.answer("0️⃣ Duration removed (Forever).")
            text, kb = await _render_antispam_warnings(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_list" and len(parts) == 3:
            await query.answer()
            gid = int(parts[2])
            text, kb = await _render_warned_list(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_clr" and len(parts) == 4:
            gid, uid = int(parts[2]), int(parts[3])
            await asyncio.to_thread(_db_clear_user_warnings, gid, uid)
            await query.answer(f"Cleared warnings for {uid}")
            text, kb = await _render_warned_list(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_clr_all" and len(parts) == 3:
            gid = int(parts[2])
            cnt = await asyncio.to_thread(_db_clear_user_warnings, gid, None)
            await query.answer(f"Cleared warnings for {cnt} user(s).")
            text, kb = await _render_warned_list(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "warn_limit" and len(parts) == 3:
            await query.answer()
            gid = int(parts[2])
            context.user_data["setlive_input"] = {"kind": "warn_limit", "gid": gid}
            await _safe_edit(
                query,
                "✏️ <b>Warn Limit</b>\n"
                "<i>Sets how many warnings a member can get before they're automatically banned.</i>\n\n"
                "Send the new value as your next DM message (1–20).\n\n"
                "<i>Send /cancel to back out without changing anything.</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"antispam_action:{gid}:warnings")]]),
            )
            raise ApplicationHandlerStop

        if act == "raid" and len(parts) == 3:
            gid = int(parts[2])
            cfg = _get_group_cfg(gid)
            nv = not cfg["raid_protection"]
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:raid", "Raid Protection", turning_on=nv):
                raise ApplicationHandlerStop
            _update_group_cfg(gid, raid_protection=nv)
            await query.answer(f"Raid Protection {'ON 🟢' if nv else 'OFF 🔴'}")
            text, kb = await _render_antispam_general(gid)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "exempt_info" and len(parts) == 3:
            await query.answer(
                "🔓 Run /Excepexamtopic inside the specific forum topic in your group to exempt/unexempt it.",
                show_alert=True,
            )
            raise ApplicationHandlerStop

        if act == "exempt_list" and len(parts) == 3:
            gid = int(parts[2])
            exempt_ids = await asyncio.to_thread(_db_list_exempt_topics, gid)
            msg = (
                "📋 Exempt Topics: " + ", ".join(f"#{t}" for t in exempt_ids)
                if exempt_ids
                else "📋 No exempt topics configured in this group yet."
            )
            await query.answer(msg, show_alert=True)
            raise ApplicationHandlerStop

        if act == "tog" and len(parts) == 5:
            field, gid, sec = parts[2], int(parts[3]), parts[4]
            cfg = _get_group_cfg(gid)
            nv = not cfg.get(field, False)
            _flbl = field.replace("_", " ").title()
            if not await _rbac_enforce_toggle(context.bot, query, gid, f"setlive:{field}", _flbl, turning_on=nv):
                raise ApplicationHandlerStop
            _update_group_cfg(gid, **{field: nv})
            await query.answer()
            text, kb = await _render_section(gid, sec)
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act == "exam" and len(parts) == 4:
            await query.answer()
            target, gid = parts[2], int(parts[3])
            _update_group_cfg(gid, exam_target=target)
            text, kb = await _render_section(gid, "neet")
            await _safe_edit(query, text, kb)
            raise ApplicationHandlerStop

        if act in ("post_rules", "post_notes") and len(parts) == 3:
            gid = int(parts[2])
            cfg = _get_group_cfg(gid)
            header = "📜 <b>GROUP RULES</b>\n━━━━━━━━━━━━━━━━━━\n" if act == "post_rules" else "📝 <b>GROUP NOTES</b>\n━━━━━━━━━━━━━━━━━━\n"
            body = html.escape(cfg["rules_text"] if act == "post_rules" else cfg["notes_text"])
            try:
                await context.bot.send_message(chat_id=gid, text=header + body, parse_mode="HTML")
                await query.answer("✅ Posted to group!", show_alert=True)
            except Exception as exc:
                await query.answer(f"❌ Failed: {exc}", show_alert=True)
            raise ApplicationHandlerStop


async def _settings_live_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not chat or chat.type != "private" or not msg or not msg.text:
        return
    pending = context.user_data.get("setlive_input")
    if not isinstance(pending, dict):
        return
    from app.services.settings_rbac_pro import can_manage_group_settings as _rbac_cm_txt
    if not await _rbac_cm_txt(context.bot, int(pending.get("gid", 0)), user.id):
        context.user_data.pop("setlive_input", None)
        return

    kind = pending["kind"]
    gid = int(pending["gid"])
    raw = msg.text.strip()
    context.user_data.pop("setlive_input", None)

    if kind == "warn_duration":
        secs = _parse_warn_duration(raw)
        if secs is None:
            context.user_data["setlive_input"] = {"kind": "warn_duration", "gid": gid}
            await msg.reply_text(
                "❌ Invalid duration.\n"
                "Minimum: 30 seconds | Maximum: 365 days.\n"
                "Example: <code>30 minutes</code> ya <code>2 days 12 hours</code> (or send /cancel).",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        _update_group_cfg(gid, warn_duration_seconds=secs)
        text, kb = await _render_antispam_warnings(gid)
        await msg.reply_text(
            f"✅ <b>Duration updated — {_format_warn_duration(secs)}.</b>\n\n" + text,
            reply_markup=kb,
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    if kind == "warn_limit":
        try:
            val = int(raw)
            if not (1 <= val <= 20):
                raise ValueError
        except Exception:
            context.user_data["setlive_input"] = {"kind": "warn_limit", "gid": gid}
            await msg.reply_text('❌ Please enter a valid number between 1 and 20, or send /cancel.')
            raise ApplicationHandlerStop
        _update_group_cfg(gid, warn_limit=val)
        text, kb = await _render_antispam_warnings(gid)
        await msg.reply_text(f"✅ <b>Warn Limit updated — now {val}.</b>", parse_mode="HTML")
        await msg.reply_text(text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "welcome_text":
        from app.services.welcome_custom_service import update_welcome_cfg
        update_welcome_cfg(gid, welcome_text=_extract_rich_html(msg))
        text, kb = await _render_welcome_customize(gid)
        await msg.reply_text("✅ <b>Welcome text saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "welcome_buttons":
        from app.services.welcome_custom_service import parse_buttons_spec, update_welcome_cfg
        parsed_btns = parse_buttons_spec(raw)
        if not parsed_btns:
            context.user_data["setlive_input"] = {"kind": "welcome_buttons", "gid": gid}
            await msg.reply_text(
                '❌ Invalid format.\nEasy examples:\n• <code>Channel - t.me/YourChannel</code>\n• <code>Channel | @YourChannel</code>\n• <code>Btn 1 - t.me/a && Btn 2 - t.me/b</code>\n• <code>Rules - popup: Follow rules</code>',
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        update_welcome_cfg(gid, welcome_buttons=parsed_btns, welcome_buttons_raw=raw)
        text, kb = await _render_welcome_customize(gid)
        await msg.reply_text("✅ <b>Welcome buttons saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "leave_text":
        from app.services.welcome_custom_service import update_leave_cfg
        update_leave_cfg(gid, leave_text=_extract_rich_html(msg))
        text, kb = await _render_leave_customize(gid)
        await msg.reply_text("✅ <b>Leave text saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "leave_buttons":
        from app.services.welcome_custom_service import parse_buttons_spec, update_leave_cfg
        parsed_btns = parse_buttons_spec(raw)
        if not parsed_btns:
            context.user_data["setlive_input"] = {"kind": "leave_buttons", "gid": gid}
            await msg.reply_text(
                '❌ Invalid format.\nEasy examples:\n• <code>Channel - t.me/YourChannel</code>\n• <code>Channel | @YourChannel</code>\n• <code>Btn 1 - t.me/a && Btn 2 - t.me/b</code>',
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        update_leave_cfg(gid, leave_buttons=parsed_btns, leave_buttons_raw=raw)
        text, kb = await _render_leave_customize(gid)
        await msg.reply_text("✅ <b>Leave buttons saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "leave_topic":
        from app.services.welcome_custom_service import update_leave_cfg
        try:
            tid = int(raw.strip().lstrip("#"))
            if tid <= 0:
                raise ValueError
        except Exception:
            context.user_data["setlive_input"] = {"kind": "leave_topic", "gid": gid}
            await msg.reply_text('❌ Please send a valid numeric Topic Thread ID, or send /cancel.')
            raise ApplicationHandlerStop
        update_leave_cfg(gid, leave_thread_id=tid)
        text, kb = await _render_leave_customize(gid)
        await msg.reply_text(f"✅ <b>Leave topic set to #{tid}!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "rules_text":
        _update_group_cfg(gid, rules_text=raw)
        text, kb = await _render_utility(gid)
        await msg.reply_text("✅ <b>Group rules saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "notes_text":
        _update_group_cfg(gid, notes_text=raw)
        text, kb = await _render_utility(gid)
        await msg.reply_text("✅ <b>Group notes saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    if kind == "announce_now":
        try:
            await context.bot.send_message(
                chat_id=gid,
                text=f"📣 <b>ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━\n{html.escape(raw)}",
                parse_mode="HTML",
            )
            notice = "✅ <b>Announcement posted to group!</b>"
        except Exception as exc:
            notice = f"❌ <b>Failed to post:</b> <code>{html.escape(str(exc))}</code>"
        text, kb = await _render_broadcast(gid)
        await msg.reply_text(notice + "\n\n" + text, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop



async def _settings_live_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not chat or chat.type != "private" or not msg:
        return
    pending = context.user_data.pop("setlive_input", None)
    if not isinstance(pending, dict):
        return
    gid = int(pending.get("gid", 0))
    kind = pending.get("kind")
    await msg.reply_text("❌ Cancelled. Nothing was changed.")
    if kind in ("warn_limit", "warn_duration") and gid:
        text, kb = await _render_antispam_warnings(gid)
        await msg.reply_text(text, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop



async def _settings_live_media_input(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not chat or chat.type != "private" or not msg:
        return
    pending = context.user_data.get("setlive_input")
    if not isinstance(pending, dict) or pending.get("kind") != "welcome_media":
        return
    from app.services.settings_rbac_pro import can_manage_group_settings as _rbac_cm_med
    if not await _rbac_cm_med(context.bot, int(pending.get("gid", 0)), user.id):
        context.user_data.pop("setlive_input", None)
        return

    gid = int(pending["gid"])
    media_obj = None
    if msg.photo:
        media_obj = {"type": "photo", "file_id": msg.photo[-1].file_id}
    elif msg.video:
        media_obj = {"type": "video", "file_id": msg.video.file_id}
    elif msg.animation:
        media_obj = {"type": "animation", "file_id": msg.animation.file_id}
    elif msg.sticker:
        media_obj = {"type": "sticker", "file_id": msg.sticker.file_id}
    elif msg.document:
        media_obj = {"type": "document", "file_id": msg.document.file_id}

    if not media_obj:
        return

    caption = (msg.caption or "").strip()
    if caption:
        media_obj["caption"] = caption

    context.user_data.pop("setlive_input", None)
    from app.services.welcome_custom_service import update_welcome_cfg
    changes = {"welcome_media": media_obj}
    if caption:
        changes["welcome_text"] = caption
    update_welcome_cfg(gid, **changes)

    text, kb = await _render_welcome_customize(gid)
    await msg.reply_text("✅ <b>Welcome media saved!</b>\n\n" + text, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop


async def _topic_welcome_command(update: Update, context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or (not _elisha_eq_owner(user.id, owner_id)) or not chat or not msg:
        return
    if chat.type not in ("group", "supergroup"):
        return
    tid = msg.message_thread_id or None
    from app.services.welcome_custom_service import update_welcome_cfg
    update_welcome_cfg(int(chat.id), welcome_thread_id=tid)
    label = f"Topic <code>#{tid}</code>" if tid else "General"
    await msg.reply_text(f"✅ <b>Welcome Topic set to {label}!</b>", parse_mode="HTML")
    raise ApplicationHandlerStop


def register_settings_live_actions(application, owner_id: int) -> None:
    """Register live handlers for pending /settings sections without touching original layout."""
    async def cb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _settings_live_callback(update, context, owner_id)

    async def txt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _settings_live_text_input(update, context, owner_id)

    async def cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _settings_live_cancel(update, context, owner_id)

    pattern = (
        r"^(?:settings_welcome|welcome_action|settings_leave|leave_action|"
        r"settings_engagement|engagement_action|settings_utility|utility_action|"
        r"settings_broadcast|broadcast_action):-?\d+|"
        r"^antispam_action:-?\d+:(?:warnings|general)$|"
        r"^settings_section:-?\d+:(?:study|syllabus|neet|premium)$|"
        r"^setlive:|"
        r"^wcustom:-?\d+:|"
        r"^lcustom:-?\d+:|"
        r"^wbtn:-?\d+:\d+:\d+$"
    )
    application.add_handler(CallbackQueryHandler(cb, pattern=pattern), group=-50)
    application.add_handler(
        CommandHandler('cancel', cancel_cmd, filters=filters.ChatType.PRIVATE),
        group=-50,
    )
    async def media_in(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _settings_live_media_input(update, context, owner_id)

    async def topic_w_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await _topic_welcome_command(update, context, owner_id)

    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            txt,
        ),
        group=-50,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & (filters.PHOTO | filters.VIDEO | filters.ANIMATION | filters.Sticker.ALL | filters.Document.ALL),
            media_in,
        ),
        group=-50,
    )
    application.add_handler(
        CommandHandler("topic_welcome", topic_w_cmd, filters=filters.ChatType.GROUPS),
        group=-50,
    )


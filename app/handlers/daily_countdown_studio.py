"""app/handlers/daily_countdown_studio.py — Daily Auto-Scheduled Exam Countdown Poster Studio.

Integrated directly inside DM `/settings` -> Study Tracker for each group!
Features:
  - Per-group Daily Auto-Post Scheduler (IST) with custom schedule time & optional Forum Topic ID
  - Custom Exam Target Date (`DD-MM-YYYY`, `YYYY-MM-DD`, `2 May 2027`, or 1-tap presets) + Exam Name
  - 4 Selectable 1080x1080 HD Poster Themes (Warm Study Desk / Midnight Neon / Sunrise Gold / Emerald Medical)
  - Dual Caption Engine:
      * AI Daily Caption (Groq AI with 4 tones: Warm Doctor / Calm Aesthetic / Discipline Push / Hinglish Peer)
      * Custom Caption (supports `{DAYS}`, `{EXAM}`, `{DATE}`, `{WEEKDAY}`, `{PERCENT}`, `{QUOTE}`)
      * Hybrid Mode (Custom Caption + AI Daily Line)
  - Auto-Pin Daily Poster & Auto-Delete Yesterday's Poster toggles
  - 1-tap Live DM Preview, Test AI Caption, and Post Now to Group
  - Also exposes `/countdown` in groups for quick live days-left check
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
import inspect
import json
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services.daily_countdown_renderer import (
    THEME_LABELS,
    THEMES,
    get_daily_poster_quote,
    render_countdown_poster_png,
)

IST = ZoneInfo("Asia/Kolkata")
HTML = ParseMode.HTML
ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "quiz_bot.db"
STORE_PATH = ROOT / "data" / "daily_countdown_settings.json"

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()

# Active DM prompt states: owner_id -> {chat_id, field, back_group_id, ts}
_PENDING_INPUT: dict[int, dict[str, Any]] = {}
_PENDING_TTL = 15 * 60

CAPTION_MODE_LABELS = {
    "ai": "🤖 AI Daily Caption",
    "custom": "✏️ Custom Caption",
    "both": "✨ Custom + AI Quote",
}

AI_TONE_LABELS = {
    "doctor": "🩺 Warm Doctor Vibe",
    "aesthetic": "☀️ Calm Aesthetic",
    "savage": "🔥 Discipline Push",
    "hinglish": "💬 Hinglish Peer",
}

_FALLBACK_AI_CAPTIONS: dict[str, list[str]] = {
    "doctor": [
        "☀️ another day, another step closer to 'Dr.' before your name~",
        "🩺 every chapter you finish today brings that white coat one day closer.",
        "✨ {DAYS} days left for {EXAM} — show up with quiet discipline today, future doctor.",
        "🌅 sunrise reminder: your stethoscope is earned on ordinary mornings like today.",
        "📖 {DAYS} days to {EXAM}. revise NCERT deeply, protect your focus, and keep moving.",
        "🤍 future doctor, today's consistency is tomorrow's rank. make it count~",
    ],
    "aesthetic": [
        "☀️ {DAYS} days left — soft focus, calm mind, steady progress.",
        "🌿 small honest efforts today quietly build a brighter tomorrow.",
        "✨ another morning, another page turned toward {EXAM}. stay gentle and consistent.",
        "☕ breathe in, open your desk, and give today your cleanest 100%.",
        "🌤️ {DAYS} days to go — trust the rhythm you've built and keep going.",
    ],
    "savage": [
        "🔥 {DAYS} days left for {EXAM}. no excuses, no scrolling — lock in and finish today's target.",
        "⚡ while others wait for motivation, rankers execute their schedule. start now.",
        "🎯 {DAYS} days on the clock. revise NCERT, crush PYQs, and earn your seat.",
        "💪 comfort won't get you a medical seat — discipline today will. get to the desk.",
    ],
    "hinglish": [
        "☀️ ek aur naya din, apne naam ke aage 'Dr.' lagane ke ek kadam aur kareeb~",
        "🩺 {DAYS} days remaining until {EXAM} — finish today's target before calling it a day!",
        "✨ small daily steps build a top rank. Keep NCERT and PYQs strong today~",
        "🔥 {DAYS} days left! keep your phone aside and stay focused — prove your future as a doctor.",
    ],
}


# ==============================================================================
# PERSISTENT STORE & DB GROUP RESOLVER
# ==============================================================================
def _read_store() -> dict[str, Any]:
    try:
        if STORE_PATH.exists():
            data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("groups", {})
                return data
    except Exception:
        pass
    return {"groups": {}}


def _write_store(data: dict[str, Any]) -> None:
    STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STORE_PATH)


def _resolve_group_identity(raw_id: int) -> tuple[int, int, str]:
    """Resolve either DB primary key `groups.id` or Telegram `chat_id` (-100...) into:
    (telegram_chat_id, back_group_id, title).
    """
    gid = int(raw_id)
    title = f"Group {gid}"
    tg_id = gid
    back_id = gid
    if DB_PATH.exists():
        try:
            con = sqlite3.connect(str(DB_PATH), timeout=5)
            cur = con.cursor()
            cols = [r[1] for r in cur.execute("PRAGMA table_info(groups)").fetchall()]
            if "id" in cols:
                # Try matching telegram_group_id / chat_id / id
                id_cols = [c for c in ("telegram_group_id", "chat_id", "id") if c in cols]
                for col in id_cols:
                    row = cur.execute(
                        f"SELECT id, title{', telegram_group_id' if 'telegram_group_id' in cols else ''} FROM groups WHERE {col} = ? LIMIT 1",
                        (gid,),
                    ).fetchone()
                    if row:
                        back_id = int(row[0])
                        if row[1]:
                            title = str(row[1])
                        if len(row) >= 3 and row[2] is not None:
                            tg_id = int(row[2])
                        elif int(row[0]) < 0:
                            tg_id = int(row[0])
                        break
            con.close()
        except Exception:
            pass
    return tg_id, back_id, title


def _default_group_cfg(chat_id: int, title: str = "") -> dict[str, Any]:
    today = datetime.now(IST).date()
    # Default target: NEET 2027 (02 May 2027) if in future, else +180 days
    default_target = date(2027, 5, 2)
    if default_target <= today:
        default_target = today + timedelta(days=180)
    return {
        "chat_id": int(chat_id),
        "title": title or f"Group {chat_id}",
        "enabled": False,
        "thread_id": None,
        "post_time": "07:00",
        "exam_name": "NEET 2027",
        "target_date": default_target.isoformat(),
        "start_date": today.isoformat(),
        "theme": "desk",
        "caption_mode": "ai",
        "ai_tone": "doctor",
        "custom_caption": "☀️ <b>{DAYS} days left for {EXAM}!</b>\nAnother day, another step closer to 'Dr.' before your name~",
        "poster_quote": "",
        "pin_post": False,
        "delete_prev": True,
        "last_sent_date": "",
        "last_message_id": None,
        # ELISHA_COUNTDOWN_DAILY_DM_CSV_V13
        "dm_enabled": False,
        "dm_scope": "group_all",
        "dm_last_sent_date": "",
        "dm_last_delivered": 0,
        "dm_last_attempted": 0,
        "dm_last_run_id": 0,
    }


def get_countdown_cfg(chat_id: int, title: str = "") -> dict[str, Any]:
    store = _read_store()
    key = str(int(chat_id))
    base = _default_group_cfg(int(chat_id), title=title)
    cur = store.get("groups", {}).get(key)
    if isinstance(cur, dict):
        base.update(cur)
    if title and not base.get("title"):
        base["title"] = title
    base["chat_id"] = int(chat_id)
    if base.get("theme") not in THEMES:
        base["theme"] = "desk"
    if base.get("caption_mode") not in CAPTION_MODE_LABELS:
        base["caption_mode"] = "ai"
    if base.get("ai_tone") not in AI_TONE_LABELS:
        base["ai_tone"] = "doctor"
    return base


def update_countdown_cfg(chat_id: int, **changes) -> dict[str, Any]:
    store = _read_store()
    key = str(int(chat_id))
    cfg = get_countdown_cfg(int(chat_id))
    cfg.update(changes)
    store.setdefault("groups", {})[key] = cfg
    _write_store(store)
    return cfg


# ==============================================================================
# PARSING & FORMATTING HELPERS
# ==============================================================================
def _fmt_time_12h(hhmm: str) -> str:
    try:
        h, m = map(int, (hhmm or "07:00").split(":"))
        suffix = "AM" if h < 12 else "PM"
        h12 = h % 12 or 12
        return f"{h12}:{m:02d} {suffix}"
    except Exception:
        return hhmm or "7:00 AM"


def _parse_user_time(raw: str) -> str | None:
    s = re.sub(r"\s+", " ", (raw or "").strip()).upper()
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?", s)
    if not m:
        return None
    h = int(m.group(1))
    mi = int(m.group(2) or "0")
    ampm = m.group(3)
    if mi < 0 or mi > 59:
        return None
    if ampm:
        if h < 1 or h > 12:
            return None
        if ampm == "AM":
            h = 0 if h == 12 else h
        else:
            h = 12 if h == 12 else h + 12
    else:
        if h < 0 or h > 23:
            return None
    return f"{h:02d}:{mi:02d}"


def _parse_user_date(raw: str) -> date | None:
    s = re.sub(r"\s+", " ", (raw or "").strip()).replace(",", "")
    s = re.sub(r"\bSept\b", "Sep", s, flags=re.IGNORECASE)
    for fmt in (
        "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
        "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y",
        "%d-%m-%y", "%d/%m/%y",
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _safe_target_date(cfg: dict[str, Any]) -> date:
    d = _parse_user_date(str(cfg.get("target_date") or ""))
    return d or (datetime.now(IST).date() + timedelta(days=150))


def _safe_start_date(cfg: dict[str, Any], tgt: date) -> date:
    d = _parse_user_date(str(cfg.get("start_date") or ""))
    if d and d < tgt:
        return d
    return date.fromordinal(tgt.toordinal() - 365)


# ==============================================================================
# DUAL CAPTION ENGINE (GROQ AI + CUSTOM PLACEHOLDERS)
# ==============================================================================
def _render_custom_caption(cfg: dict[str, Any], today: date) -> str:
    tgt = _safe_target_date(cfg)
    s_date = _safe_start_date(cfg, tgt)
    days_left = max(0, (tgt - today).days)
    span = max(1, (tgt - s_date).days)
    pct = int(round((max(0, min(span, (today - s_date).days)) / span) * 100))
    quote = get_daily_poster_quote(today, str(cfg.get("poster_quote") or ""))

    tpl = str(cfg.get("custom_caption") or "").strip()
    if not tpl:
        tpl = "☀️ <b>{DAYS} days left for {EXAM}!</b>\nAnother day, another step closer to 'Dr.' before your name~"

    repl = {
        "{DAYS}": str(days_left),
        "{EXAM}": html.escape(str(cfg.get("exam_name") or "NEET 2027")),
        "{DATE}": tgt.strftime("%d %B %Y"),
        "{WEEKDAY}": today.strftime("%A"),
        "{PERCENT}": f"{pct}%",
        "{QUOTE}": html.escape(quote),
    }
    out = tpl
    for k, v in repl.items():
        out = out.replace(k, v).replace(k.lower(), v)
    return out


def _generate_ai_caption_sync(cfg: dict[str, Any], today: date) -> str:
    tgt = _safe_target_date(cfg)
    days_left = max(0, (tgt - today).days)
    exam = str(cfg.get("exam_name") or "NEET 2027").strip()
    tone = str(cfg.get("ai_tone") or "doctor")

    tone_guide = {
        "doctor": "warm, encouraging medical aspirant vibe mentioning becoming a Doctor / wearing the white coat (like: \"☀️ another day, another step closer to 'Dr.' before your name~\")",
        "aesthetic": "calm, poetic, soft aesthetic morning study vibe with 1 tasteful emoji",
        "savage": "crisp, high-discipline, zero-excuse NEET ranker focus push with 1 strong emoji",
        "hinglish": "warm natural Indian Hinglish peer encouragement (Roman script) with 1 emoji",
    }.get(tone, "warm encouraging NEET aspirant vibe")

    prompt = (
        f"Write ONE short, fresh Telegram photo caption (1 to 2 short lines, max 160 characters) "
        f"for today's daily countdown poster: {days_left} days left for {exam} (Date: {today.strftime('%d %B %Y')}). "
        f"Style: {tone_guide}. "
        f"Rules: Start with 1 subtle emoji. No hashtags, no quotes around the whole message, no markdown symbols (* or #), no extra intro."
    )

    ai_text = ""
    try:
        from app.services import groq_ai as gai

        fn = getattr(gai, "groq_chat_completion", None)
        if callable(fn):
            sig = inspect.signature(fn)
            params = list(sig.parameters.keys())
            msgs = [
                {"role": "system", "content": "You write ultra-short, memorable daily study countdown captions for Indian NEET aspirants."},
                {"role": "user", "content": prompt},
            ]
            kwargs: dict[str, Any] = {}
            if "messages" in params:
                kwargs["messages"] = msgs
            if "max_tokens" in params:
                kwargs["max_tokens"] = 90
            if "temperature" in params:
                kwargs["temperature"] = 0.88
            res = fn(**kwargs) if kwargs else fn(msgs)
            if isinstance(res, tuple):
                res = res[0]
            if isinstance(res, str) and res.strip():
                ai_text = res.strip()
        if not ai_text and callable(getattr(gai, "ask_groq_slot5", None)):
            res2 = gai.ask_groq_slot5(prompt)
            if isinstance(res2, str) and res2.strip():
                ai_text = res2.strip()
    except Exception:
        ai_text = ""

    if ai_text:
        ai_text = ai_text.strip().strip('"').strip("'").replace("*", "").replace("#", "")
        ai_text = re.sub(r"\n{3,}", "\n\n", ai_text)[:280]
        if len(ai_text) >= 12:
            return html.escape(ai_text)

    pool = _FALLBACK_AI_CAPTIONS.get(tone, _FALLBACK_AI_CAPTIONS["doctor"])
    line = pool[(today.toordinal() + abs(int(cfg.get("chat_id", 0)))) % len(pool)]
    line = line.replace("{DAYS}", str(days_left)).replace("{EXAM}", exam)
    return html.escape(line)


async def build_daily_poster_and_caption(cfg: dict[str, Any]) -> tuple[bytes, str]:
    """Generate both the 1080x1080 HD Poster PNG and the configured AI/Custom caption."""
    today = datetime.now(IST).date()
    tgt = _safe_target_date(cfg)
    s_date = _safe_start_date(cfg, tgt)

    png_task = asyncio.to_thread(
        render_countdown_poster_png,
        exam_name=str(cfg.get("exam_name") or "NEET 2027"),
        target_date=tgt,
        today=today,
        start_date=s_date,
        theme_key=str(cfg.get("theme") or "desk"),
        custom_quote=str(cfg.get("poster_quote") or ""),
        group_brand="ELISHA STUDY TRACKER",
    )

    mode = str(cfg.get("caption_mode") or "ai")
    if mode == "custom":
        png_bytes = await png_task
        caption = _render_custom_caption(cfg, today)
    elif mode == "both":
        png_bytes, ai_line = await asyncio.gather(
            png_task,
            asyncio.to_thread(_generate_ai_caption_sync, cfg, today),
        )
        custom_part = _render_custom_caption(cfg, today)
        caption = f"{custom_part}\n\n<blockquote>{ai_line}</blockquote>"
    else:
        png_bytes, caption = await asyncio.gather(
            png_task,
            asyncio.to_thread(_generate_ai_caption_sync, cfg, today),
        )

    if len(caption) > 1018:
        caption = caption[:1012].rstrip() + "…"
    return png_bytes, caption


async def dispatch_countdown_to_group(bot, cfg: dict[str, Any], *, update_last_sent: bool = True) -> int:
    """Send today's HD countdown poster to the configured group/topic, optionally cleaning up yesterday's post & pinning."""
    chat_id = int(cfg["chat_id"])
    thread_id = cfg.get("thread_id")
    png_bytes, caption = await build_daily_poster_and_caption(cfg)

    # Auto-delete previous countdown poster if enabled
    prev_mid = cfg.get("last_message_id")
    if cfg.get("delete_prev") and prev_mid:
        with contextlib.suppress(Exception):
            await bot.unpin_chat_message(chat_id=chat_id, message_id=int(prev_mid))
        with contextlib.suppress(Exception):
            await bot.delete_message(chat_id=chat_id, message_id=int(prev_mid))

    kwargs: dict[str, Any] = {
        "chat_id": chat_id,
        "photo": png_bytes,
        "caption": caption,
        "parse_mode": HTML,
    }
    if thread_id is not None and int(thread_id) > 0:
        kwargs["message_thread_id"] = int(thread_id)
    try:
        from app.services.easy_buttons_pro import build_easy_buttons_markup
        _cd_kb = build_easy_buttons_markup("daily_countdown_group", chat_id=chat_id, is_group=True)
        if _cd_kb is not None:
            kwargs["reply_markup"] = _cd_kb
    except Exception:
        pass

    try:
        sent = await bot.send_photo(**kwargs)
    except BadRequest:
        # Fallback to plain text caption if user's custom HTML had unclosed tags
        kwargs["parse_mode"] = None
        sent = await bot.send_photo(**kwargs)
    with contextlib.suppress(Exception):
        from app.services.easy_buttons_pro import capture_live_group_card
        capture_live_group_card("daily_countdown_group", chat_id=chat_id, text=caption, sent_message=sent, reply_markup=kwargs.get("reply_markup"))

    if cfg.get("pin_post"):
        with contextlib.suppress(Exception):
            await bot.pin_chat_message(chat_id=chat_id, message_id=sent.message_id, disable_notification=True)

    changes: dict[str, Any] = {"last_message_id": sent.message_id}
    if update_last_sent:
        changes["last_sent_date"] = datetime.now(IST).date().isoformat()
    update_countdown_cfg(chat_id, **changes)
    return sent.message_id


# ==============================================================================
# INTERACTIVE DM STUDIO PANEL (INSIDE /settings -> STUDY TRACKER)
# ==============================================================================
def _build_panel_text_and_kb(chat_id: int, back_group_id: int, title: str, flash_note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_countdown_cfg(chat_id, title=title)
    today = datetime.now(IST).date()
    tgt = _safe_target_date(cfg)
    days_left = max(0, (tgt - today).days)

    on = bool(cfg["enabled"])
    th_lbl = THEME_LABELS.get(cfg["theme"], "🪵 Warm Study Desk")
    cap_lbl = CAPTION_MODE_LABELS.get(cfg["caption_mode"], "🤖 AI Daily Caption")
    tone_lbl = AI_TONE_LABELS.get(cfg["ai_tone"], "🩺 Warm Doctor Vibe")
    topic_txt = f"Topic #{cfg['thread_id']}" if cfg.get("thread_id") else "General Chat (0)"
    quote_txt = html.escape(cfg["poster_quote"][:48] + ("…" if len(cfg["poster_quote"]) > 48 else "")) if cfg.get("poster_quote") else "Auto-Rotating Daily Quote"
    last_sent = cfg.get("last_sent_date") or "Never"

    text = (
        f"⏳ <b>DAILY EXAM COUNTDOWN STUDIO</b>\n"
        f"🏘 <b>Group:</b> {html.escape(cfg['title'])}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Auto-Post Status:</b> {'🟢 ON (Daily)' if on else '🔴 OFF'}\n"
        f"• <b>Schedule Time:</b> <code>{_fmt_time_12h(cfg['post_time'])} IST</code>  |  <b>Dest:</b> <code>{topic_txt}</code>\n"
        f"• <b>Target Exam:</b> <b>{html.escape(cfg['exam_name'])}</b>  ({tgt.strftime('%d %b %Y')} · <b>{days_left} days left</b>)\n"
        f"• <b>Poster Theme:</b> {th_lbl}\n"
        f"• <b>Caption Mode:</b> {cap_lbl}\n"
        f"• <b>AI Caption Tone:</b> {tone_lbl}\n"
        f"• <b>Poster Quote:</b> <i>{quote_txt}</i>\n"
        f"• <b>Auto-Pin:</b> {'✅ ON' if cfg['pin_post'] else '⚪ OFF'}  |  <b>Clean Old Post:</b> {'✅ ON' if cfg['delete_prev'] else '⚪ OFF'}\n"
        f"• <b>Last Sent:</b> <code>{last_sent}</code>\n"
        f"• <b>Member DM Auto-Send:</b> {'🟢 ON (Daily)' if cfg.get('dm_enabled') else '🔴 OFF'}  |  "
        f"<b>Scope:</b> <code>{html.escape(str(cfg.get('dm_scope') or 'group_all'))}</code>\n"
        f"• <b>Last DM Blast:</b> <code>{cfg.get('dm_last_sent_date') or 'Never'}</code> "
        f"(✅ <code>{int(cfg.get('dm_last_delivered') or 0)}</code>/<code>{int(cfg.get('dm_last_attempted') or 0)}</code>)"
    )
    if flash_note:
        text += f"\n\n{flash_note}"

    cid = int(chat_id)
    bg = int(back_group_id)
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🟢 Auto-Post: ON" if on else "🔴 Auto-Post: OFF",
                callback_data=f"cdstudio:tog:{cid}:{bg}:enabled",
            ),
            InlineKeyboardButton(
                f"⏰ {_fmt_time_12h(cfg['post_time'])}",
                callback_data=f"cdstudio:time:{cid}:{bg}",
            ),
        ],
        [
            InlineKeyboardButton(f"📅 Target Date ({tgt.strftime('%d %b %y')})", callback_data=f"cdstudio:date:{cid}:{bg}"),
            InlineKeyboardButton("🏷️ Exam Name", callback_data=f"cdstudio:ask:{cid}:{bg}:exam_name"),
        ],
        [
            InlineKeyboardButton(f"🎨 Theme: {THEMES[cfg['theme']]['name']}", callback_data=f"cdstudio:theme:{cid}:{bg}"),
            InlineKeyboardButton(f"🧵 {topic_txt}", callback_data=f"cdstudio:ask:{cid}:{bg}:thread_id"),
        ],
        [
            InlineKeyboardButton(f"💬 Mode: {cfg['caption_mode'].upper()}", callback_data=f"cdstudio:capmode:{cid}:{bg}"),
            InlineKeyboardButton(f"✨ Tone: {cfg['ai_tone'].title()}", callback_data=f"cdstudio:tone:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("✏️ Edit Custom Caption", callback_data=f"cdstudio:ask:{cid}:{bg}:custom_caption"),
            InlineKeyboardButton("📝 Poster Quote", callback_data=f"cdstudio:ask:{cid}:{bg}:poster_quote"),
        ],
        [
            InlineKeyboardButton(
                f"📌 Auto-Pin: {'ON' if cfg['pin_post'] else 'OFF'}",
                callback_data=f"cdstudio:tog:{cid}:{bg}:pin_post",
            ),
            InlineKeyboardButton(
                f"🧹 Delete Prev: {'ON' if cfg['delete_prev'] else 'OFF'}",
                callback_data=f"cdstudio:tog:{cid}:{bg}:delete_prev",
            ),
        ],
        [
            InlineKeyboardButton("👁 Preview in DM", callback_data=f"cdstudio:preview:{cid}:{bg}"),
            InlineKeyboardButton("🚀 Post to Group Now", callback_data=f"cdstudio:postnow:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton(
                "🟢 Daily DM: ON" if cfg.get("dm_enabled") else "🔴 Daily DM: OFF",
                callback_data=f"cddm:tog:{cid}:{bg}",
            ),
            InlineKeyboardButton("📨 Send All DMs Now", callback_data=f"cddm:sendnow:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("📊 DM Reports & CSV", callback_data=f"cddm:reports:{cid}:{bg}"),
            InlineKeyboardButton(
                f"🎯 DM Scope: {str(cfg.get('dm_scope') or 'group_all').replace('_', ' ').title()}",
                callback_data=f"cddm:scope:{cid}:{bg}",
            ),
        ],
        [
            # ELISHA_GLOBAL_JOINREQ_AUTODM_V15
            InlineKeyboardButton("👋 Join-Req Auto-DM (All Groups)", callback_data=f"jr_dm:open:cdstudio|open|{cid}|{bg}"),
        ],
        [
            InlineKeyboardButton("⚡ Easy Buttons", callback_data=f"ebtn:open:daily_countdown_group:{cid}"),
            InlineKeyboardButton("🎲 Test AI Caption", callback_data=f"cdstudio:testai:{cid}:{bg}"),
            InlineKeyboardButton("⬅️ Back to Study Tracker", callback_data=f"setlive:open:{bg}:study"),
        ],
    ])
    return text, kb


def _build_date_picker_screen(chat_id: int, back_group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_countdown_cfg(chat_id)
    today = datetime.now(IST).date()
    tgt = _safe_target_date(cfg)
    cid, bg = int(chat_id), int(back_group_id)

    presets = [
        ("NEET 2027 (02 May 2027)", "2027-05-02", "NEET 2027"),
        ("NEET 2028 (07 May 2028)", "2028-05-07", "NEET 2028"),
        ("90-Day Sprint", (today + timedelta(days=90)).isoformat(), cfg["exam_name"]),
        ("180-Day Mission", (today + timedelta(days=180)).isoformat(), cfg["exam_name"]),
    ]
    rows = [
        [InlineKeyboardButton(f"📅 {lbl}", callback_data=f"cdstudio:setdate:{cid}:{bg}:{iso}")]
        for lbl, iso, _ in presets
    ]
    rows.append([InlineKeyboardButton("✍️ Type Custom Date (e.g. 02-05-2027)", callback_data=f"cdstudio:ask:{cid}:{bg}:target_date")])
    rows.append([InlineKeyboardButton("⬅️ Back to Countdown Studio", callback_data=f"cdstudio:open:{cid}:{bg}")])

    text = (
        "📅 <b>SELECT TARGET EXAM DATE</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Current Target: <b>{tgt.strftime('%A, %d %B %Y')}</b> (<b>{max(0, (tgt - today).days)} days left</b>)\n\n"
        "Choose a preset date below or tap <b>Type Custom Date</b> to enter any exact date — daily countdown automatically updates every midnight IST."
    )
    return text, InlineKeyboardMarkup(rows)


def _build_time_picker_screen(chat_id: int, back_group_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_countdown_cfg(chat_id)
    cid, bg = int(chat_id), int(back_group_id)
    presets = ["06:00", "06:30", "07:00", "07:30", "08:00", "09:00", "21:00", "22:00"]
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(presets), 2):
        r = []
        for t in presets[i : i + 2]:
            mark = "✓ " if cfg["post_time"] == t else ""
            r.append(InlineKeyboardButton(f"{mark}⏰ {_fmt_time_12h(t)}", callback_data=f"cdstudio:settime:{cid}:{bg}:{t}"))
        rows.append(r)
    rows.append([InlineKeyboardButton("✍️ Type Custom Time (e.g. 7:15 AM)", callback_data=f"cdstudio:ask:{cid}:{bg}:post_time")])
    rows.append([InlineKeyboardButton("⬅️ Back to Countdown Studio", callback_data=f"cdstudio:open:{cid}:{bg}")])

    text = (
        "⏰ <b>DAILY SCHEDULE TIME (IST)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Current Schedule: <b>{_fmt_time_12h(cfg['post_time'])} IST</b>\n\n"
        "Select when ELISHA should automatically post the daily countdown poster to the group:"
    )
    return text, InlineKeyboardMarkup(rows)


async def on_cdstudio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data:
        return
    if user.id not in OWNER_IDS:
        await q.answer("Owner only.", show_alert=True)
        return

    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    raw_id = int(parts[2]) if len(parts) > 2 and re.fullmatch(r"-?\d+", parts[2]) else 0
    explicit_bg = int(parts[3]) if len(parts) > 3 and re.fullmatch(r"-?\d+", parts[3]) else None

    chat_id, resolved_bg, title = _resolve_group_identity(raw_id)
    back_gid = explicit_bg if explicit_bg is not None else resolved_bg

    if act == "open":
        await q.answer()
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "tog" and len(parts) >= 5:
        field = parts[4]
        cfg = get_countdown_cfg(chat_id, title=title)
        new_val = not bool(cfg.get(field, False))
        changes: dict[str, Any] = {field: new_val, "title": title}
        flash = ""
        if field == "enabled" and not new_val:
            changes["dm_enabled"] = False
            flash = "🔴 <b>Auto-Post &amp; Daily Member DM both turned OFF for this group.</b>"
        update_countdown_cfg(chat_id, **changes)
        await q.answer(f"Updated: {'ON' if new_val else 'OFF'}")
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title, flash_note=flash)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "theme":
        cfg = get_countdown_cfg(chat_id, title=title)
        order = list(THEMES.keys())
        nxt = order[(order.index(cfg["theme"]) + 1) % len(order)]
        update_countdown_cfg(chat_id, theme=nxt, title=title)
        await q.answer(f"Theme: {THEMES[nxt]['name']}")
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "capmode":
        cfg = get_countdown_cfg(chat_id, title=title)
        order = ["ai", "custom", "both"]
        nxt = order[(order.index(cfg["caption_mode"]) + 1) % len(order)]
        update_countdown_cfg(chat_id, caption_mode=nxt, title=title)
        await q.answer(CAPTION_MODE_LABELS[nxt])
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "tone":
        cfg = get_countdown_cfg(chat_id, title=title)
        order = list(AI_TONE_LABELS.keys())
        nxt = order[(order.index(cfg["ai_tone"]) + 1) % len(order)]
        update_countdown_cfg(chat_id, ai_tone=nxt, title=title)
        await q.answer(AI_TONE_LABELS[nxt])
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "date":
        await q.answer()
        txt, kb = _build_date_picker_screen(chat_id, back_gid)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "setdate" and len(parts) >= 5:
        iso_d = parts[4]
        d = _parse_user_date(iso_d)
        if not d:
            await q.answer("Invalid date.", show_alert=True)
            return
        update_countdown_cfg(chat_id, target_date=d.isoformat(), title=title)
        await q.answer(f"Target set: {d.strftime('%d %b %Y')}")
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title, flash_note=f"✅ Target date updated to <b>{d.strftime('%d %B %Y')}</b>!")
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "time":
        await q.answer()
        txt, kb = _build_time_picker_screen(chat_id, back_gid)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "settime" and len(parts) >= 5:
        hhmm = ":".join(parts[4:6]) if len(parts) >= 6 else parts[4]
        norm = _parse_user_time(hhmm)
        if not norm:
            await q.answer("Invalid time.", show_alert=True)
            return
        update_countdown_cfg(chat_id, post_time=norm, title=title)
        await q.answer(f"Scheduled: {_fmt_time_12h(norm)} IST")
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title, flash_note=f"✅ Daily post time set to <b>{_fmt_time_12h(norm)} IST</b>!")
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "ask" and len(parts) >= 5:
        field = parts[4]
        await q.answer()
        _PENDING_INPUT[user.id] = {
            "chat_id": chat_id,
            "back_gid": back_gid,
            "title": title,
            "field": field,
            "ts": time.time(),
        }
        prompts = {
            "target_date": (
                "📅 <b>SEND TARGET EXAM DATE</b>\n\n"
                "Examples: <code>02-05-2027</code>, <code>2027-05-02</code>, or <code>2 May 2027</code>.\n"
                "<i>Send /cancel to abort.</i>"
            ),
            "post_time": (
                "⏰ <b>SEND DAILY POST TIME (IST)</b>\n\n"
                "Examples: <code>7:00 AM</code>, <code>6:30 AM</code>, or <code>07:15</code>.\n"
                "<i>Send /cancel to abort.</i>"
            ),
            "exam_name": (
                "🏷️ <b>SEND EXAM TITLE FOR POSTER</b>\n\n"
                "Examples: <code>NEET 2027</code>, <code>NEET UG 2026</code>, or <code>AIIMS MISSION</code>.\n"
                "<i>Send /cancel to abort.</i>"
            ),
            "thread_id": (
                "🧵 <b>SEND FORUM TOPIC ID</b>\n\n"
                "Send a positive topic thread ID number, or send <code>0</code> for General chat.\n"
                "<i>Send /cancel to abort.</i>"
            ),
            "custom_caption": (
                "✏️ <b>SEND CUSTOM CAPTION</b>\n\n"
                "HTML formatting supported. Available smart placeholders:\n"
                "• <code>{DAYS}</code> — Days remaining\n"
                "• <code>{EXAM}</code> — Target exam title\n"
                "• <code>{DATE}</code> — Target exam date\n"
                "• <code>{WEEKDAY}</code> — Today's weekday\n"
                "• <code>{PERCENT}</code> — Journey completion %\n"
                "• <code>{QUOTE}</code> — Daily quote\n\n"
                "<i>Send /cancel to abort.</i>"
            ),
            "poster_quote": (
                "📝 <b>SEND CUSTOM POSTER QUOTE</b>\n\n"
                "This line appears right below the flip-calendar digits on the PNG poster.\n"
                "Send <code>auto</code> to restore daily auto-rotating quotes.\n"
                "<i>Send /cancel to abort.</i>"
            ),
        }
        await context.bot.send_message(
            chat_id=user.id,
            text=prompts.get(field, "Send your new value (or /cancel):"),
            parse_mode=HTML,
        )
        return

    if act == "preview":
        await q.answer("Rendering HD countdown poster…")
        cfg = get_countdown_cfg(chat_id, title=title)
        try:
            png_bytes, caption = await build_daily_poster_and_caption(cfg)
            await context.bot.send_photo(
                chat_id=user.id,
                photo=png_bytes,
                caption=caption,
                parse_mode=HTML,
            )
        except Exception as exc:
            await context.bot.send_message(user.id, f"⚠️ Preview error: <code>{html.escape(str(exc)[:200])}</code>", parse_mode=HTML)
        return

    if act == "testai":
        await q.answer("Generating fresh AI caption…")
        cfg = get_countdown_cfg(chat_id, title=title)
        sample = await asyncio.to_thread(_generate_ai_caption_sync, cfg, datetime.now(IST).date())
        txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title, flash_note=f"🤖 <b>Live AI Caption Sample:</b>\n<blockquote>{sample}</blockquote>")
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "postnow":
        await q.answer("Posting countdown to group…")
        cfg = get_countdown_cfg(chat_id, title=title)
        try:
            mid = await dispatch_countdown_to_group(context.bot, cfg, update_last_sent=True)
            txt, kb = _build_panel_text_and_kb(
                chat_id,
                back_gid,
                title,
                flash_note=f"🚀 <b>Posted to group!</b> (Message ID: <code>{mid}</code>)",
            )
        except Exception as exc:
            txt, kb = _build_panel_text_and_kb(
                chat_id,
                back_gid,
                title,
                flash_note=f"⚠️ <b>Post failed:</b> <code>{html.escape(str(exc)[:180])}</code>",
            )
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    await q.answer()


async def on_cdstudio_dm_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return
    st = _PENDING_INPUT.get(user.id)
    if not st:
        return
    if time.time() - float(st.get("ts", 0)) > _PENDING_TTL:
        _PENDING_INPUT.pop(user.id, None)
        return

    raw = (msg.text or "").strip()
    if not raw:
        return
    if raw.lower() in ("/cancel", "cancel"):
        _PENDING_INPUT.pop(user.id, None)
        await msg.reply_text("✅ Cancelled.", parse_mode=HTML)
        raise ApplicationHandlerStop

    chat_id = int(st["chat_id"])
    back_gid = int(st["back_gid"])
    title = str(st["title"])
    field = str(st["field"])
    note = ""

    if field == "target_date":
        d = _parse_user_date(raw)
        if not d:
            await msg.reply_text("⚠️ Invalid date format. Try <code>02-05-2027</code> or <code>2 May 2027</code> (or /cancel).", parse_mode=HTML)
            raise ApplicationHandlerStop
        update_countdown_cfg(chat_id, target_date=d.isoformat(), title=title)
        note = f"✅ Target date updated to <b>{d.strftime('%A, %d %B %Y')}</b>!"

    elif field == "post_time":
        t = _parse_user_time(raw)
        if not t:
            await msg.reply_text("⚠️ Invalid time. Try <code>7:00 AM</code> or <code>07:30</code> (or /cancel).", parse_mode=HTML)
            raise ApplicationHandlerStop
        update_countdown_cfg(chat_id, post_time=t, title=title)
        note = f"✅ Daily post time set to <b>{_fmt_time_12h(t)} IST</b>!"

    elif field == "exam_name":
        clean = re.sub(r"\s+", " ", raw)[:36]
        update_countdown_cfg(chat_id, exam_name=clean, title=title)
        note = f"✅ Exam title updated to <b>{html.escape(clean)}</b>!"

    elif field == "thread_id":
        if not re.fullmatch(r"\d+", raw):
            await msg.reply_text("⚠️ Send a non-negative integer Topic ID (or <code>0</code> for General).", parse_mode=HTML)
            raise ApplicationHandlerStop
        tid = int(raw)
        update_countdown_cfg(chat_id, thread_id=(tid if tid > 0 else None), title=title)
        note = f"✅ Destination set to <b>{'Topic #' + str(tid) if tid > 0 else 'General Chat'}</b>!"

    elif field == "custom_caption":
        update_countdown_cfg(chat_id, custom_caption=raw[:900], caption_mode="custom", title=title)
        note = "✅ Custom caption saved & active!"

    elif field == "poster_quote":
        val = "" if raw.lower() in ("auto", "clear", "default", "reset") else raw[:90]
        update_countdown_cfg(chat_id, poster_quote=val, title=title)
        note = "✅ Poster quote reset to Daily Auto-Rotate!" if not val else "✅ Custom poster quote saved!"

    _PENDING_INPUT.pop(user.id, None)
    txt, kb = _build_panel_text_and_kb(chat_id, back_gid, title, flash_note=note)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)
    raise ApplicationHandlerStop


async def countdown_group_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Quick `/countdown` command in any group to display today's live HD countdown poster."""
    msg, chat = update.effective_message, update.effective_chat
    if not msg or not chat or chat.type not in ("group", "supergroup"):
        return
    cfg = get_countdown_cfg(chat.id, title=chat.title or "")
    png_bytes, caption = await build_daily_poster_and_caption(cfg)
    kwargs: dict[str, Any] = {
        "chat_id": chat.id,
        "photo": png_bytes,
        "caption": caption,
        "parse_mode": HTML,
    }
    tid = getattr(msg, "message_thread_id", None)
    if tid is not None:
        kwargs["message_thread_id"] = tid
    try:
        await context.bot.send_photo(**kwargs)
    except BadRequest:
        kwargs["parse_mode"] = None
        await context.bot.send_photo(**kwargs)


# ==============================================================================
# IST BACKGROUND DAILY AUTO-POST SCHEDULER
# ==============================================================================
async def daily_countdown_scheduler_loop(application: Application) -> None:
    """Strict exact-minute IST countdown scheduler (v44): NEVER fires on restart or late after set time!"""
    boot_dt = datetime.now(IST)
    boot_date_iso = boot_dt.date().isoformat()
    boot_hhmm = boot_dt.strftime("%H:%M")
    print(f"⏳ ELISHA Daily Exam Countdown Scheduler started (IST · v44 Exact-Time · boot={boot_date_iso} {boot_hhmm})", flush=True)
    while True:
        try:
            now = datetime.now(IST)
            today_iso = now.date().isoformat()
            now_hhmm = now.strftime("%H:%M")

            # Strict boot-minute guard: NEVER auto-fire during or before the boot minute!
            if not (today_iso == boot_date_iso and now_hhmm <= boot_hhmm):
                store = _read_store()
                groups = store.get("groups") or {}
                dm_queue: list[tuple[int, dict[str, Any], bytes | None, str | None]] = []

                for gkey, raw_cfg in list(groups.items()):
                    if not isinstance(raw_cfg, dict):
                        continue
                    target_hhmm = str(raw_cfg.get("post_time") or "07:00").strip()
                    # STRICT EXACT MINUTE ONLY (Zero late catch-up, zero restart spam!)
                    if now_hhmm != target_hhmm:
                        continue

                    cid = int(raw_cfg.get("chat_id") or int(gkey))
                    grp_due = bool(raw_cfg.get("enabled")) and (str(raw_cfg.get("last_sent_date") or "") != today_iso)
                    dm_due = bool(raw_cfg.get("dm_enabled")) and (str(raw_cfg.get("dm_last_sent_date") or "") != today_iso)

                    if dm_due:
                        try:
                            from app.services.countdown_dm_broadcast import has_group_dm_run_today_sync
                            if await asyncio.to_thread(has_group_dm_run_today_sync, cid, today_iso):
                                update_countdown_cfg(cid, dm_last_sent_date=today_iso)
                                dm_due = False
                        except Exception:
                            pass

                    if not grp_due and not dm_due:
                        continue

                    cfg = get_countdown_cfg(cid)
                    shared_poster = None
                    shared_caption = None
                    if grp_due and dm_due:
                        try:
                            shared_poster, shared_caption = await build_daily_poster_and_caption(cfg)
                        except Exception:
                            shared_poster, shared_caption = None, None

                    if grp_due:
                        try:
                            update_countdown_cfg(cid, last_sent_date=today_iso)
                            mid = await dispatch_countdown_to_group(application.bot, cfg, update_last_sent=True)
                            print(f"✅ Daily Countdown posted -> chat={cid}, msg_id={mid} ({now_hhmm} IST)", flush=True)
                        except Exception as exc:
                            print(f"⚠️ Daily Countdown post failed for group {gkey}: {exc}", flush=True)

                    if dm_due:
                        update_countdown_cfg(cid, dm_last_sent_date=today_iso)
                        dm_queue.append((cid, cfg, shared_poster, shared_caption))

                for cid, cfg, shared_poster, shared_caption in dm_queue:
                    try:
                        from app.services.countdown_dm_broadcast import broadcast_countdown_to_members_dm
                        print(f"📨 Daily Countdown DM Broadcast starting -> chat={cid} ({now_hhmm} IST)", flush=True)
                        await broadcast_countdown_to_members_dm(
                            application.bot,
                            cfg,
                            run_type="scheduled",
                            poster_bytes=shared_poster,
                            caption=shared_caption,
                        )
                    except Exception as exc:
                        print(f"⚠️ Daily Countdown DM Broadcast failed for group {cid}: {exc}", flush=True)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"⚠️ Daily Countdown scheduler loop tick error: {exc}", flush=True)
        await asyncio.sleep(20)

def register_daily_countdown_studio(application: Application) -> None:
    existing = getattr(application, "handlers", {}) or {}
    in_grp = -24
    while in_grp in existing:
        in_grp -= 1
    cb_grp = 48
    while cb_grp in existing:
        cb_grp += 1

    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_cdstudio_dm_text),
        group=in_grp,
    )
    application.add_handler(
        CallbackQueryHandler(on_cdstudio_callback, pattern=r"^cdstudio:"),
        group=cb_grp,
    )
    application.add_handler(
        CommandHandler(["countdown", "neetdays"], countdown_group_command, filters=filters.ChatType.GROUPS),
        group=cb_grp,
    )
    from app.services.countdown_dm_broadcast import register_countdown_dm_handlers
    register_countdown_dm_handlers(application)
    print(f"✅ ELISHA Daily Countdown Studio + Member DM CSV Engine registered (dm_in={in_grp}, cb={cb_grp})", flush=True)


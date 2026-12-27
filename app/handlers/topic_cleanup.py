"""ELISHA — Advanced DM Telethon Message Deleter v3 (Group + Topic + Date + Time + Except Bots).

Features:
  - 100% DM-controlled (Multi-Owner via app.config.owners + OWNER_IDS fallback)
  - Uses existing shared Telethon userbot session (`app.services.telethon_resolver._get_client`)
  - Step 1: Live Group / Supergroup Picker (paginated, marks Forum groups, supports manual ID/@username)
  - Step 2: Live Forum Topic Picker (all topics + General + Whole Group + message link auto-detect)
  - Step 3: Date & Time Range Picker (IST — Asia/Kolkata):
      * Quick presets: Last 1h, 6h, Today, Yesterday, Last 3d, Last 7d, All Time
      * Specific Date (e.g. `01-12-2026`)
      * Custom Date + Time Range (e.g. `01-12-2026 14:00 to 01-12-2026 18:30`, `01-12-2026 14:00-18:30`, `14:00-18:30`)
  - Step 4: Safety Filters (ON/OFF toggles):
      * 📌 Protect Pinned (ON by default)
      * 🚫 Except Bots (ON/OFF — skips ALL bot messages safely)
      * 🤖 Bots Only (ON/OFF — deletes ONLY bot messages; mutually exclusive with Except Bots)
      * Topic Root service message always protected
  - Step 5: Dry-Run Scan & Preview (exact count, skipped pinned & skipped bots counts, oldest/newest IST,
      sample text, 6-digit Confirm Code + Double-Confirm Button)
  - Step 6: Batch Telethon Deletion (100/batch, FloodWait auto-sleep, Live Progress Bar, Instant 🛑 STOP button)
"""
from __future__ import annotations

import asyncio
import html
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.handlers.clear import OWNER_IDS
from app.services.telethon_resolver import _get_client

logger = logging.getLogger("elisha.topicdelete_pro")

IST = ZoneInfo("Asia/Kolkata")
PAGE_SIZE = 7
MAX_SCAN_LIMIT = 50000


def _is_owner(user_id: int | None) -> bool:
    if user_id is None:
        return False
    uid = int(user_id)
    if uid in OWNER_IDS:
        return True
    try:
        from app.config.owners import is_owner_user
        return bool(is_owner_user(uid))
    except Exception:
        return False


@dataclass
class DeleteSession:
    owner_id: int
    panel_chat_id: int = 0
    panel_msg_id: int = 0

    # Cached dialogs & topics
    groups: list[dict[str, Any]] = field(default_factory=list)
    groups_page: int = 0
    topics: list[dict[str, Any]] = field(default_factory=list)
    topics_page: int = 0

    # Active selection
    chat_id: int | None = None
    chat_title: str = ""
    is_forum: bool = False

    topic_id: int | None = None  # None = Whole Group; >=1 = Specific Forum Topic Root ID
    topic_title: str = "🌐 Whole Group (All Messages)"

    start_ist: datetime | None = None  # None = All Time
    end_ist: datetime | None = None
    time_label: str = ""

    protect_pinned: bool = True
    exclude_bots: bool = False
    only_bots: bool = False

    # Waiting text prompt: None | "custom_date" | "custom_range" | "manual_group" | "topic_link"
    awaiting_input: str | None = None

    # Dry-run scan result
    scanned_ids: list[int] = field(default_factory=list)
    skipped_pinned: int = 0
    skipped_bots: int = 0
    oldest_ist_str: str = ""
    newest_ist_str: str = ""
    sample_text: str = ""
    confirm_code: str = ""
    scan_created_at: float = 0.0

    # Active background delete job
    running: bool = False
    cancel_event: asyncio.Event | None = None
    task: asyncio.Task | None = None


_SESSIONS: dict[int, DeleteSession] = {}


def _get_session(owner_id: int) -> DeleteSession:
    sess = _SESSIONS.get(owner_id)
    if sess is None:
        sess = DeleteSession(owner_id=owner_id)
        _SESSIONS[owner_id] = sess
    return sess


def _make_bar(done: int, total: int, width: int = 14) -> str:
    total = max(1, int(total))
    done = max(0, min(total, int(done)))
    filled = int(round((done / total) * width))
    return "█" * filled + "░" * (width - filled)


def _fmt_ist(dt: datetime | None) -> str:
    if dt is None:
        return "All Time"
    return dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")


# ==============================================================================
# DATE & TIME PARSER (IST — FLEXIBLE HUMAN FORMATS)
# ==============================================================================
def _parse_single_date(raw: str) -> tuple[datetime, datetime, str]:
    """Parse DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD, 'today', 'yesterday' -> full IST day [00:00:00, 23:59:59]."""
    s = raw.strip().lower()
    now_ist = datetime.now(IST)
    if s in ("today", "aaj"):
        d = now_ist.date()
    elif s in ("yesterday", "kal"):
        d = (now_ist - timedelta(days=1)).date()
    else:
        d = None
        for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d %b %Y", "%d %B %Y"):
            try:
                d = datetime.strptime(raw.strip(), fmt).date()
                break
            except ValueError:
                continue
        if d is None:
            raise ValueError("Invalid date format. Example: 01-12-2026 or 2026-12-01")

    start = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST)
    end = datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=IST)
    return start, end, f"📅 {d.strftime('%d %b %Y')} (00:00 – 23:59 IST)"


def _parse_dt_point(raw: str, default_date: datetime) -> datetime:
    s = re.sub(r"\s+", " ", raw.strip())
    for tfmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            t = datetime.strptime(s.upper(), tfmt).time()
            return datetime(default_date.year, default_date.month, default_date.day, t.hour, t.minute, t.second, tzinfo=IST)
        except ValueError:
            pass
    for dfmt in (
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%d %H:%M",
        "%d-%m-%Y %I:%M %p",
        "%d-%m-%Y %I:%M%p",
        "%d/%m/%Y %I:%M %p",
        "%Y-%m-%d %I:%M %p",
    ):
        try:
            dt = datetime.strptime(s.upper(), dfmt)
            return dt.replace(tzinfo=IST)
        except ValueError:
            pass
    for dfmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, dfmt)
            return datetime(dt.year, dt.month, dt.day, 0, 0, 0, tzinfo=IST)
        except ValueError:
            pass
    raise ValueError(f"Could not parse date/time: '{raw}'")


def parse_custom_datetime_range(raw: str) -> tuple[datetime, datetime, str]:
    txt = re.sub(r"\s+", " ", raw.strip())
    now_ist = datetime.now(IST)

    m_before = re.match(r"^(?:before|older\s+than)\s+(.+)$", txt, flags=re.I)
    if m_before:
        end_dt = _parse_dt_point(m_before.group(1), now_ist)
        start_dt = datetime(2015, 1, 1, 0, 0, 0, tzinfo=IST)
        return start_dt, end_dt, f"⏪ Before {_fmt_ist(end_dt)}"

    m_after = re.match(r"^(?:after|since|from)\s+(.+)$", txt, flags=re.I)
    if m_after:
        start_dt = _parse_dt_point(m_after.group(1), now_ist)
        end_dt = now_ist
        if start_dt > end_dt:
            raise ValueError("Start time cannot be in the future.")
        return start_dt, end_dt, f"⏩ Since {_fmt_ist(start_dt)}"

    parts = re.split(r"\s+(?:to|->|–|—|-)\s+", txt, maxsplit=1, flags=re.I)
    if len(parts) == 1:
        m_compact = re.match(
            r"^(?:(\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}-\d{1,2}-\d{1,2})\s+)?(\d{1,2}:\d{2}(?:\s*[ap]m)?)\s*-\s*(\d{1,2}:\d{2}(?:\s*[ap]m)?)$",
            txt,
            flags=re.I,
        )
        if m_compact:
            d_part, t1, t2 = m_compact.groups()
            base_dt = _parse_dt_point(d_part, now_ist) if d_part else now_ist
            start_dt = _parse_dt_point(t1, base_dt)
            end_dt = _parse_dt_point(t2, base_dt)
            if end_dt < start_dt:
                raise ValueError("End time must be after start time.")
            return start_dt, end_dt, f"⏰ {start_dt.strftime('%d %b %Y, %H:%M')} → {end_dt.strftime('%H:%M IST')}"
        return _parse_single_date(txt)

    left_s, right_s = parts[0].strip(), parts[1].strip()
    start_dt = _parse_dt_point(left_s, now_ist)
    end_dt = _parse_dt_point(right_s, start_dt)
    if ":" not in right_s and not re.search(r"(?i)[ap]m", right_s):
        end_dt = end_dt.replace(hour=23, minute=59, second=59)

    if end_dt < start_dt:
        raise ValueError("End date/time must be after start date/time.")

    label = f"⏰ {start_dt.strftime('%d %b %H:%M')} → {end_dt.strftime('%d %b %Y %H:%M IST')}"
    return start_dt, end_dt, label


# ==============================================================================
# TELETHON HELPERS (CONNECTED SHARED CLIENT + COMPATIBLE FORUM TOPIC LISTING)
# ==============================================================================
async def _ensure_telethon():
    client = _get_client()
    if not client.is_connected():
        await client.connect()
    if not await client.is_user_authorized():
        raise RuntimeError("Shared Telethon session is not authorized.")
    return client


async def _fetch_groups() -> list[dict[str, Any]]:
    client = await _ensure_telethon()
    groups: list[dict[str, Any]] = []
    async for d in client.iter_dialogs(limit=150):
        ent = d.entity
        if not (d.is_group or (d.is_channel and bool(getattr(ent, "megagroup", False)))):
            continue
        is_forum = bool(getattr(ent, "forum", False))
        groups.append({
            "id": int(d.id),
            "title": str(d.name or getattr(ent, "title", None) or d.id)[:42],
            "is_forum": is_forum,
        })
    return groups


async def _fetch_forum_topics(chat_id: int) -> list[dict[str, Any]]:
    client = await _ensure_telethon()
    entity = await client.get_entity(chat_id)
    topics: list[dict[str, Any]] = []
    seen: set[int] = set()

    res = None
    try:
        from telethon.tl.functions.messages import GetForumTopicsRequest as MsgTopicsReq
        res = await client(
            MsgTopicsReq(peer=entity, offset_date=None, offset_id=0, offset_topic=0, limit=100)
        )
    except Exception:
        try:
            from telethon.tl.functions.channels import GetForumTopicsRequest as ChTopicsReq
            res = await client(
                ChTopicsReq(channel=entity, offset_date=0, offset_id=0, offset_topic=0, limit=100)
            )
        except Exception as exc:
            logger.warning("GetForumTopicsRequest failed for chat=%s: %s", chat_id, exc)
            res = None

    if res is not None and getattr(res, "topics", None):
        for tp in res.topics:
            tid = int(getattr(tp, "id", 0) or 0)
            title = str(getattr(tp, "title", "") or "").strip()
            if tid <= 0 or not title or tid in seen:
                continue
            seen.add(tid)
            topics.append({"id": tid, "title": title[:38]})

    return topics


async def _resolve_topic_from_link(raw: str) -> tuple[int, str, bool, int | None, str]:
    txt = raw.strip()
    m_c = re.search(r"t\.me/c/(\d+)/(\d+)(?:/(\d+))?", txt)
    m_u = re.search(r"t\.me/([A-Za-z0-9_]{4,})/(\d+)(?:/(\d+))?", txt)

    client = await _ensure_telethon()
    if m_c:
        chat_ref: Any = int(f"-100{m_c.group(1)}")
        id1 = int(m_c.group(2))
        id2 = int(m_c.group(3)) if m_c.group(3) else None
    elif m_u:
        chat_ref = m_u.group(1)
        id1 = int(m_u.group(2))
        id2 = int(m_u.group(3)) if m_u.group(3) else None
    else:
        raise ValueError("Invalid Telegram message link.")

    entity = await client.get_entity(chat_ref)
    chat_id = int(getattr(entity, "id", 0))
    if chat_id > 0 and (getattr(entity, "megagroup", False) or getattr(entity, "broadcast", False)):
        chat_id = int(f"-100{chat_id}")
    title = str(getattr(entity, "title", str(chat_id)))[:42]
    is_forum = bool(getattr(entity, "forum", False))

    msg_id = id2 or id1
    topic_id = id1 if id2 else None
    if topic_id is None and is_forum:
        ref_msg = await client.get_messages(entity, ids=msg_id)
        if ref_msg:
            r = getattr(ref_msg, "reply_to", None)
            if r and getattr(r, "reply_to_top_id", None):
                topic_id = int(r.reply_to_top_id)
            elif r and getattr(r, "forum_topic", False) and getattr(r, "reply_to_msg_id", None):
                topic_id = int(r.reply_to_msg_id)
            else:
                topic_id = 1

    topic_label = f"💬 Topic #{topic_id}" if topic_id else "🌐 Whole Group (All Messages)"
    return chat_id, title, is_forum, topic_id, topic_label


async def _scan_matching_messages(sess: DeleteSession) -> dict[str, Any]:
    """Dry-run Telethon scan for exact Group + Topic + Date/Time + Safety Filters."""
    if sess.chat_id is None:
        raise RuntimeError("No group selected.")

    client = await _ensure_telethon()
    entity = await client.get_entity(sess.chat_id)

    start_utc = sess.start_ist.astimezone(timezone.utc) if sess.start_ist else None
    end_utc = sess.end_ist.astimezone(timezone.utc) if sess.end_ist else None

    iter_kw: dict[str, Any] = {"limit": MAX_SCAN_LIMIT}
    if end_utc is not None:
        iter_kw["offset_date"] = end_utc + timedelta(seconds=1)

    matched_ids: list[int] = []
    skipped_pinned = 0
    skipped_bots = 0
    oldest_dt: datetime | None = None
    newest_dt: datetime | None = None
    sample_text = ""

    async def _collect(iterator, *, filter_general: bool = False):
        nonlocal skipped_pinned, skipped_bots, oldest_dt, newest_dt, sample_text
        async for msg in iterator:
            mid = int(getattr(msg, "id", 0) or 0)
            if mid <= 0:
                continue
            # Never delete the forum topic root service message itself
            if sess.topic_id is not None and mid == sess.topic_id:
                continue

            mdt = getattr(msg, "date", None)
            if mdt is not None:
                if mdt.tzinfo is None:
                    mdt = mdt.replace(tzinfo=timezone.utc)
                if start_utc is not None and mdt < start_utc:
                    break
                if end_utc is not None and mdt > end_utc:
                    continue

            if filter_general:
                r = getattr(msg, "reply_to", None)
                top_id = getattr(r, "reply_to_top_id", None) if r else None
                is_ft = bool(getattr(r, "forum_topic", False)) if r else False
                if top_id is not None and int(top_id) != 1:
                    continue
                if is_ft and top_id is None and int(getattr(r, "reply_to_msg_id", 1) or 1) != 1:
                    continue

            if sess.protect_pinned and bool(getattr(msg, "pinned", False)):
                skipped_pinned += 1
                continue

            if sess.exclude_bots or sess.only_bots:
                sender = getattr(msg, "sender", None)
                if sender is None:
                    try:
                        sender = await msg.get_sender()
                    except Exception:
                        sender = None
                is_bot_sender = bool(getattr(sender, "bot", False))
                if sess.exclude_bots and is_bot_sender:
                    skipped_bots += 1
                    continue
                if sess.only_bots and not is_bot_sender:
                    continue

            matched_ids.append(mid)
            if mdt is not None:
                if newest_dt is None or mdt > newest_dt:
                    newest_dt = mdt
                if oldest_dt is None or mdt < oldest_dt:
                    oldest_dt = mdt
            if not sample_text:
                raw_t = (getattr(msg, "raw_text", None) or "").strip()
                if raw_t:
                    sample_text = re.sub(r"\s+", " ", raw_t)[:75]

    if sess.topic_id is not None:
        try:
            it = client.iter_messages(entity, reply_to=sess.topic_id, **iter_kw)
            await _collect(it)
        except Exception as exc:
            if sess.topic_id == 1:
                logger.info("reply_to=1 fallback for General topic in chat=%s: %s", sess.chat_id, exc)
                it = client.iter_messages(entity, **iter_kw)
                await _collect(it, filter_general=True)
            else:
                raise
    else:
        it = client.iter_messages(entity, **iter_kw)
        await _collect(it)

    matched_ids = sorted(set(matched_ids))
    sess.scanned_ids = matched_ids
    sess.skipped_pinned = skipped_pinned
    sess.skipped_bots = skipped_bots
    sess.oldest_ist_str = _fmt_ist(oldest_dt) if oldest_dt else "—"
    sess.newest_ist_str = _fmt_ist(newest_dt) if newest_dt else "—"
    sess.sample_text = sample_text or "(Media / Service messages)"
    sess.confirm_code = str(random.randint(100000, 999999))
    sess.scan_created_at = time.monotonic()

    return {
        "count": len(matched_ids),
        "skipped_pinned": skipped_pinned,
        "skipped_bots": skipped_bots,
        "oldest": sess.oldest_ist_str,
        "newest": sess.newest_ist_str,
        "sample": sess.sample_text,
        "code": sess.confirm_code,
    }


# ==============================================================================
# UI RENDERERS
# ==============================================================================
def _render_group_picker(sess: DeleteSession) -> tuple[str, InlineKeyboardMarkup]:
    total = len(sess.groups)
    max_page = max(0, (total - 1) // PAGE_SIZE)
    sess.groups_page = max(0, min(sess.groups_page, max_page))
    start = sess.groups_page * PAGE_SIZE
    chunk = sess.groups[start : start + PAGE_SIZE]

    lines = [
        "🧹 <b>ADVANCED TELETHON DELETER (DM)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "Step <b>1/3</b> — Select Target Group:",
        f"<i>Found {total} group(s) on your Telethon session (📂 = Forum Topics enabled)</i>",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for idx, g in enumerate(chunk, start=start):
        icon = "📂" if g["is_forum"] else "👥"
        rows.append([InlineKeyboardButton(f"{icon} {g['title']}", callback_data=f"tdel:grp:{idx}")])

    nav: list[InlineKeyboardButton] = []
    if sess.groups_page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"tdel:gpage:{sess.groups_page - 1}"))
    if sess.groups_page < max_page:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"tdel:gpage:{sess.groups_page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("🔗 Paste Topic Link", callback_data="tdel:ask_link"),
        InlineKeyboardButton("✍️ Group ID / @user", callback_data="tdel:ask_grp"),
    ])
    rows.append([
        InlineKeyboardButton("🔄 Reload Groups", callback_data="tdel:reload_groups"),
        InlineKeyboardButton("✖️ Close", callback_data="tdel:close"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _render_topic_picker(sess: DeleteSession) -> tuple[str, InlineKeyboardMarkup]:
    total = len(sess.topics)
    max_page = max(0, (total - 1) // PAGE_SIZE)
    sess.topics_page = max(0, min(sess.topics_page, max_page))
    start = sess.topics_page * PAGE_SIZE
    chunk = sess.topics[start : start + PAGE_SIZE]

    lines = [
        "🧹 <b>ADVANCED TELETHON DELETER</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👥 <b>Group:</b> {html.escape(sess.chat_title)} (<code>{sess.chat_id}</code>)",
        "Step <b>2/3</b> — Select Topic (or Whole Group):",
    ]
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("🌐 Whole Group (All Topics & Messages)", callback_data="tdel:top:ALL")],
    ]
    if sess.is_forum:
        for tp in chunk:
            rows.append([InlineKeyboardButton(f"💬 {tp['title']} (#{tp['id']})", callback_data=f"tdel:top:{tp['id']}")])

        nav: list[InlineKeyboardButton] = []
        if sess.topics_page > 0:
            nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"tdel:tpage:{sess.topics_page - 1}"))
        if sess.topics_page < max_page:
            nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"tdel:tpage:{sess.topics_page + 1}"))
        if nav:
            rows.append(nav)
        rows.append([InlineKeyboardButton("🔗 Paste Message Link (Auto-Detect Topic)", callback_data="tdel:ask_link")])

    rows.append([
        InlineKeyboardButton("⬅️ Back to Groups", callback_data="tdel:groups"),
        InlineKeyboardButton("✖️ Close", callback_data="tdel:close"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _render_time_picker(sess: DeleteSession) -> tuple[str, InlineKeyboardMarkup]:
    pin_lbl = "📌 Protect Pinned: ON" if sess.protect_pinned else "📌 Protect Pinned: OFF"
    exbot_lbl = "🚫 Except Bots: ON" if sess.exclude_bots else "🚫 Except Bots: OFF"
    bot_lbl = "🤖 Bots Only: ON" if sess.only_bots else "🤖 Bots Only: OFF"
    lines = [
        "🧹 <b>ADVANCED TELETHON DELETER</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👥 <b>Group:</b> {html.escape(sess.chat_title)}",
        f"💬 <b>Scope:</b> {html.escape(sess.topic_title)}",
        "",
        "Step <b>3/3</b> — Choose <b>Date / Time Window (IST)</b> &amp; Filters:",
        "<i>Dry-run scan pehle hoga — bina confirmation ke kuch delete nahi hoga.</i>",
    ]
    rows = [
        [
            InlineKeyboardButton("⏱️ Last 1 Hour", callback_data="tdel:win:1h"),
            InlineKeyboardButton("⏱️ Last 6 Hours", callback_data="tdel:win:6h"),
        ],
        [
            InlineKeyboardButton("📅 Today (IST)", callback_data="tdel:win:today"),
            InlineKeyboardButton("📅 Yesterday", callback_data="tdel:win:yesterday"),
        ],
        [
            InlineKeyboardButton("🗓️ Last 3 Days", callback_data="tdel:win:3d"),
            InlineKeyboardButton("🗓️ Last 7 Days", callback_data="tdel:win:7d"),
        ],
        [
            InlineKeyboardButton("📆 Specific Date", callback_data="tdel:ask_date"),
            InlineKeyboardButton("⏰ Custom Date+Time", callback_data="tdel:ask_range"),
        ],
        [InlineKeyboardButton("♾️ All Time (Entire Scope)", callback_data="tdel:win:all")],
        [
            InlineKeyboardButton(pin_lbl, callback_data="tdel:tog_pin"),
            InlineKeyboardButton(exbot_lbl, callback_data="tdel:tog_exbot"),
        ],
        [
            InlineKeyboardButton(bot_lbl, callback_data="tdel:tog_bot"),
        ],
        [
            InlineKeyboardButton("⬅️ Back to Topics", callback_data="tdel:topics"),
            InlineKeyboardButton("✖️ Close", callback_data="tdel:close"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _render_preview(sess: DeleteSession, *, step2_armed: bool = False) -> tuple[str, InlineKeyboardMarkup]:
    cnt = len(sess.scanned_ids)
    pin_txt = "Protected (ON)" if sess.protect_pinned else "OFF"
    if sess.exclude_bots:
        who_txt = "🚫 Except Bots (Humans Only)"
    elif sess.only_bots:
        who_txt = "🤖 Only Bots"
    else:
        who_txt = "All Senders"

    lines = [
        "🔍 <b>DRY-RUN SCAN PREVIEW (0 Deleted Yet)</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👥 <b>Group:</b> {html.escape(sess.chat_title)} (<code>{sess.chat_id}</code>)",
        f"💬 <b>Scope:</b> {html.escape(sess.topic_title)}",
        f"🕒 <b>Window:</b> {html.escape(sess.time_label)}",
        f"🛡️ <b>Filters:</b> {who_txt} | Pinned: {pin_txt}",
        "",
        f"📦 <b>Messages Matched:</b> <b>{cnt:,}</b>",
    ]
    if sess.skipped_pinned:
        lines.append(f"📌 <b>Pinned Safely Skipped:</b> {sess.skipped_pinned:,}")
    if sess.skipped_bots:
        lines.append(f"🤖 <b>Bot Messages Safely Skipped:</b> {sess.skipped_bots:,}")
    if cnt > 0:
        lines.extend([
            f"⏮️ <b>Oldest:</b> <code>{html.escape(sess.oldest_ist_str)}</code>",
            f"⏭️ <b>Newest:</b> <code>{html.escape(sess.newest_ist_str)}</code>",
            f"📝 <b>Sample:</b> <i>{html.escape(sess.sample_text)}</i>",
            "",
            f"🔐 Confirm via button below OR send:\n<code>/topicdelete CONFIRM {sess.confirm_code}</code>",
        ])
    else:
        lines.append("\n✅ <i>Is date/time range &amp; filter mein koi matching message nahi mila.</i>")

    rows: list[list[InlineKeyboardButton]] = []
    if cnt > 0:
        if not step2_armed:
            rows.append([InlineKeyboardButton(f"🗑️ Proceed to Delete ({cnt:,} msgs)", callback_data=f"tdel:arm:{sess.confirm_code}")])
        else:
            rows.append([InlineKeyboardButton(f"🔥 CONFIRM PERMANENT DELETE ({cnt:,} msgs)", callback_data=f"tdel:exec:{sess.confirm_code}")])
    rows.append([
        InlineKeyboardButton("🕒 Change Date/Filters", callback_data="tdel:time"),
        InlineKeyboardButton("✖️ Cancel", callback_data="tdel:close"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


# ==============================================================================
# LIVE BATCH DELETION WORKER (FLOODWAIT SAFE + INSTANT STOP)
# ==============================================================================
async def _execute_deletion_job(bot, sess: DeleteSession, chat_id_dm: int, msg_id_dm: int) -> None:
    """TURBO Concurrent Batch Deletion (up to 8 parallel 100-msg batches, 0ms sleep, shared FloodWait gate)."""
    ids = list(sess.scanned_ids)
    total = len(ids)
    if total == 0:
        return

    sess.running = True
    cancel_ev = asyncio.Event()
    sess.cancel_event = cancel_ev
    deleted = 0
    failed = 0
    t0 = time.monotonic()
    last_edit = 0.0
    status_note = "⚡ Turbo Parallel Mode (8x)..."
    stopped_early = False

    async def _update_card(final: bool = False):
        nonlocal last_edit
        now = time.monotonic()
        if not final and (now - last_edit) < 1.5:
            return
        last_edit = now
        done = deleted + failed
        pct = (done / total * 100.0) if total else 100.0
        bar = _make_bar(done, total, width=16)
        elapsed = max(now - t0, 0.05)
        speed = done / elapsed
        header = (
            "🛑 <b>DELETION STOPPED BY OWNER</b>"
            if (final and stopped_early)
            else ("✅ <b>TURBO DELETION COMPLETE</b>" if final else "⚡ <b>TURBO DELETING LIVE...</b>")
        )
        lines = [
            header,
            "━━━━━━━━━━━━━━━━━━━━",
            f"👥 <b>Group:</b> {html.escape(sess.chat_title)}",
            f"💬 <b>Scope:</b> {html.escape(sess.topic_title)}",
            f"🕒 <b>Window:</b> {html.escape(sess.time_label)}",
            "",
            f"<code>[{bar}] {pct:.1f}%</code>",
            f"🗑️ Deleted: <b>{deleted:,} / {total:,}</b>",
            f"⚠️ Failed: <b>{failed:,}</b> | ⚡ <b>{speed:.1f} msg/s</b>",
            f"📡 Status: <i>{html.escape(status_note)}</i>",
        ]
        if final:
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("🧹 New Cleanup", callback_data="tdel:groups"),
                InlineKeyboardButton("✖️ Close", callback_data="tdel:close"),
            ]])
        else:
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("🛑 STOP DELETION", callback_data="tdel:stop")]])
        try:
            await bot.edit_message_text(
                chat_id=chat_id_dm,
                message_id=msg_id_dm,
                text="\n".join(lines),
                reply_markup=kb,
                parse_mode="HTML",
            )
        except Exception:
            pass

    try:
        client = await _ensure_telethon()
        entity = await client.get_entity(sess.chat_id)
        try:
            from telethon.errors import FloodWaitError
        except Exception:
            FloodWaitError = None

        batches = [ids[i : i + 100] for i in range(0, total, 100)]
        sem = asyncio.Semaphore(8)  # 8 parallel 100-msg batches = 800 msgs per round-trip!
        flood_resume_at = 0.0
        flood_lock = asyncio.Lock()

        await _update_card(final=False)

        async def _delete_one_batch(batch_idx: int, batch: list[int]) -> None:
            nonlocal deleted, failed, status_note, stopped_early, flood_resume_at
            if cancel_ev.is_set():
                stopped_early = True
                return

            async with sem:
                for attempt in range(3):
                    if cancel_ev.is_set():
                        stopped_early = True
                        return

                    # Respect shared FloodWait pause if any worker hit Telegram rate limit
                    wait_rem = flood_resume_at - time.monotonic()
                    if wait_rem > 0:
                        for _ in range(int(wait_rem) + 1):
                            if cancel_ev.is_set():
                                stopped_early = True
                                return
                            await asyncio.sleep(min(1.0, max(0.0, flood_resume_at - time.monotonic())))

                    try:
                        await client.delete_messages(entity, batch, revoke=True)
                        deleted += len(batch)
                        status_note = f"⚡ Turbo batch {batch_idx + 1}/{len(batches)}"
                        await _update_card(final=False)
                        return
                    except Exception as exc:
                        if FloodWaitError is not None and isinstance(exc, FloodWaitError):
                            wait_s = int(getattr(exc, "seconds", 5)) + 1
                            async with flood_lock:
                                flood_resume_at = max(flood_resume_at, time.monotonic() + wait_s)
                            status_note = f"⏳ Telegram FloodWait — auto-sleeping {wait_s}s..."
                            await _update_card(final=False)
                            continue
                        if attempt == 2:
                            # Fallback: split into chunks of 20 so 1 protected msg doesn't fail 100
                            for sub_i in range(0, len(batch), 20):
                                if cancel_ev.is_set():
                                    stopped_early = True
                                    return
                                sub = batch[sub_i : sub_i + 20]
                                try:
                                    await client.delete_messages(entity, sub, revoke=True)
                                    deleted += len(sub)
                                except Exception:
                                    failed += len(sub)
                            await _update_card(final=False)
                            return
                        await asyncio.sleep(0.25)

                failed += len(batch)

        await asyncio.gather(*(_delete_one_batch(i, b) for i, b in enumerate(batches)))

        if not stopped_early:
            status_note = f"⚡ Finished in {time.monotonic() - t0:.2f}s!"
    except Exception as exc:
        status_note = f"Error: {type(exc).__name__}: {str(exc)[:100]}"
        logger.exception("Telethon turbo deletion failed: %s", exc)
    finally:
        sess.running = False
        sess.confirm_code = ""
        sess.scanned_ids = []
        sess.cancel_event = None
        sess.task = None
        await _update_card(final=True)


# ==============================================================================
# COMMAND & CALLBACK & DM INPUT HANDLERS
# ==============================================================================
async def _open_group_wizard(update: Update, sess: DeleteSession) -> None:
    msg = await update.effective_message.reply_text("⏳ Loading your Telethon groups...")
    sess.panel_chat_id = msg.chat_id
    sess.panel_msg_id = msg.message_id
    sess.awaiting_input = None
    try:
        sess.groups = await _fetch_groups()
        sess.groups_page = 0
        txt, kb = _render_group_picker(sess)
        await msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")
    except Exception as exc:
        await msg.edit_text(f"❌ Telethon group load failed:\n<code>{html.escape(f'{type(exc).__name__}: {exc}')}</code>", parse_mode="HTML")


async def topicinspect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        return
    sess = _get_session(int(user.id))
    if sess.running:
        await update.effective_message.reply_text("⏳ Ek deletion job already chal rahi hai — pehle usko finish ya 🛑 STOP hone do.")
        return
    await _open_group_wizard(update, sess)


async def topicdelete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        return
    uid = int(user.id)
    sess = _get_session(uid)

    if context.args and len(context.args) == 2 and context.args[0].upper() == "CONFIRM":
        code = context.args[1].strip()
        if sess.running:
            await update.effective_message.reply_text("⏳ Deletion already running!")
            return
        if not sess.confirm_code or code != sess.confirm_code or not sess.scanned_ids:
            await update.effective_message.reply_text(
                "⚠️ Invalid ya expired confirmation code.\n"
                "Pehle DM mein <code>/topicdelete</code> bhej kar Group → Topic → Date/Time scan karo.",
                parse_mode="HTML",
            )
            return
        if (time.monotonic() - sess.scan_created_at) > 600:
            sess.confirm_code = ""
            await update.effective_message.reply_text("⏰ Confirmation code expire ho gaya (10 min limit). Dobara scan karo.")
            return
        msg = await update.effective_message.reply_text("🚀 Starting Telethon batch deletion...")
        sess.panel_chat_id = msg.chat_id
        sess.panel_msg_id = msg.message_id
        sess.task = asyncio.create_task(_execute_deletion_job(context.bot, sess, msg.chat_id, msg.message_id))
        return

    if sess.running:
        await update.effective_message.reply_text("⏳ Ek deletion job already chal rahi hai — live card par 🛑 STOP daba sakte ho.")
        return

    await _open_group_wizard(update, sess)


async def _run_scan_and_show(q_or_msg, sess: DeleteSession, *, is_callback: bool) -> None:
    loading_txt = (
        f"🔍 <b>Scanning messages via Telethon...</b>\n"
        f"👥 {html.escape(sess.chat_title)}\n"
        f"💬 {html.escape(sess.topic_title)}\n"
        f"🕒 {html.escape(sess.time_label)}\n\n"
        "<i>Please wait — 0 messages deleted yet...</i>"
    )
    if is_callback:
        await q_or_msg.edit_message_text(loading_txt, parse_mode="HTML")
    else:
        await q_or_msg.edit_text(loading_txt, parse_mode="HTML")

    try:
        await _scan_matching_messages(sess)
        txt, kb = _render_preview(sess, step2_armed=False)
    except Exception as exc:
        txt = f"❌ Scan failed:\n<code>{html.escape(f'{type(exc).__name__}: {exc}')}</code>"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="tdel:time")]])

    if is_callback:
        await q_or_msg.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
    else:
        await q_or_msg.edit_text(txt, reply_markup=kb, parse_mode="HTML")


async def topicdelete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not _is_owner(q.from_user.id if q.from_user else None):
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    uid = int(q.from_user.id)
    sess = _get_session(uid)
    sess.panel_chat_id = q.message.chat_id
    sess.panel_msg_id = q.message.message_id
    data = q.data or ""
    parts = data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""

    if action == "stop":
        if sess.cancel_event is not None:
            sess.cancel_event.set()
            await q.answer("🛑 Stopping right after current batch...", show_alert=False)
        else:
            await q.answer("No active deletion.")
        return

    if sess.running:
        await q.answer("⏳ Deletion running! Use 🛑 STOP first.", show_alert=True)
        return

    if action == "close":
        sess.awaiting_input = None
        await q.answer("Closed")
        try:
            await q.message.delete()
        except Exception:
            pass
        return

    if action == "groups":
        sess.awaiting_input = None
        await q.answer()
        txt, kb = _render_group_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "reload_groups":
        await q.answer("Reloading groups...")
        await q.edit_message_text("⏳ Reloading Telethon groups...")
        try:
            sess.groups = await _fetch_groups()
            sess.groups_page = 0
            txt, kb = _render_group_picker(sess)
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception as exc:
            await q.edit_message_text(f"❌ Failed: <code>{html.escape(str(exc))}</code>", parse_mode="HTML")
        return

    if action == "gpage":
        await q.answer()
        sess.groups_page = int(arg or 0)
        txt, kb = _render_group_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "grp":
        idx = int(arg)
        if idx < 0 or idx >= len(sess.groups):
            await q.answer("Group expired, reload.", show_alert=True)
            return
        g = sess.groups[idx]
        sess.chat_id = int(g["id"])
        sess.chat_title = str(g["title"])
        sess.is_forum = bool(g["is_forum"])
        sess.awaiting_input = None
        await q.answer(f"Selected: {sess.chat_title[:30]}")

        if sess.is_forum:
            await q.edit_message_text(f"⏳ Loading Forum Topics for <b>{html.escape(sess.chat_title)}</b>...", parse_mode="HTML")
            sess.topics = await _fetch_forum_topics(sess.chat_id)
            sess.topics_page = 0
            txt, kb = _render_topic_picker(sess)
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        else:
            sess.topic_id = None
            sess.topic_title = "🌐 Whole Group (All Messages)"
            txt, kb = _render_time_picker(sess)
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "topics":
        sess.awaiting_input = None
        await q.answer()
        if sess.is_forum:
            txt, kb = _render_topic_picker(sess)
        else:
            txt, kb = _render_group_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "tpage":
        await q.answer()
        sess.topics_page = int(arg or 0)
        txt, kb = _render_topic_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "top":
        await q.answer()
        if arg == "ALL":
            sess.topic_id = None
            sess.topic_title = "🌐 Whole Group (All Topics & Messages)"
        else:
            tid = int(arg)
            sess.topic_id = tid
            t_match = next((t["title"] for t in sess.topics if int(t["id"]) == tid), f"Topic #{tid}")
            sess.topic_title = f"💬 {t_match} (#{tid})"
        txt, kb = _render_time_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "time":
        sess.awaiting_input = None
        await q.answer()
        txt, kb = _render_time_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "tog_pin":
        sess.protect_pinned = not sess.protect_pinned
        await q.answer(f"📌 Protect Pinned: {'ON' if sess.protect_pinned else 'OFF'}")
        txt, kb = _render_time_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "tog_exbot":
        sess.exclude_bots = not sess.exclude_bots
        if sess.exclude_bots:
            sess.only_bots = False
        await q.answer(f"🚫 Except Bot Messages: {'ON (Bots Safe)' if sess.exclude_bots else 'OFF'}")
        txt, kb = _render_time_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "tog_bot":
        sess.only_bots = not sess.only_bots
        if sess.only_bots:
            sess.exclude_bots = False
        await q.answer(f"🤖 Bots Only: {'ON' if sess.only_bots else 'OFF'}")
        txt, kb = _render_time_picker(sess)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "win":
        await q.answer("Scanning...")
        now_ist = datetime.now(IST)
        if arg == "1h":
            sess.start_ist, sess.end_ist = now_ist - timedelta(hours=1), now_ist
            sess.time_label = f"⏱️ Last 1 Hour ({sess.start_ist.strftime('%H:%M')} – {now_ist.strftime('%H:%M IST')})"
        elif arg == "6h":
            sess.start_ist, sess.end_ist = now_ist - timedelta(hours=6), now_ist
            sess.time_label = f"⏱️ Last 6 Hours ({sess.start_ist.strftime('%d %b %H:%M')} – {now_ist.strftime('%H:%M IST')})"
        elif arg == "today":
            sess.start_ist = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
            sess.end_ist = now_ist
            sess.time_label = f"📅 Today ({now_ist.strftime('%d %b %Y')}, 00:00 – Now IST)"
        elif arg == "yesterday":
            y = (now_ist - timedelta(days=1)).date()
            sess.start_ist = datetime(y.year, y.month, y.day, 0, 0, 0, tzinfo=IST)
            sess.end_ist = datetime(y.year, y.month, y.day, 23, 59, 59, tzinfo=IST)
            sess.time_label = f"📅 Yesterday ({y.strftime('%d %b %Y')}, Full Day IST)"
        elif arg == "3d":
            sess.start_ist, sess.end_ist = now_ist - timedelta(days=3), now_ist
            sess.time_label = "🗓️ Last 3 Days (IST)"
        elif arg == "7d":
            sess.start_ist, sess.end_ist = now_ist - timedelta(days=7), now_ist
            sess.time_label = "🗓️ Last 7 Days (IST)"
        else:
            sess.start_ist, sess.end_ist = None, None
            sess.time_label = "♾️ All Time (Entire Scope)"

        await _run_scan_and_show(q, sess, is_callback=True)
        return

    if action == "ask_date":
        await q.answer()
        sess.awaiting_input = "custom_date"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data="tdel:time")]])
        await q.edit_message_text(
            "📆 <b>Send Specific Date (IST):</b>\n\n"
            "Examples:\n"
            "• <code>01-12-2026</code> (poora din 00:00 – 23:59 IST)\n"
            "• <code>28-11-2026</code>\n"
            "• <code>yesterday</code>\n\n"
            "<i>Abhi DM mein seedha date type karke bhej do.</i>",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    if action == "ask_range":
        await q.answer()
        sess.awaiting_input = "custom_range"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data="tdel:time")]])
        await q.edit_message_text(
            "⏰ <b>Send Custom Date &amp; Time Range (IST):</b>\n\n"
            "Supported formats:\n"
            "• Same day time: <code>01-12-2026 14:00 - 18:30</code>\n"
            "• Today time only: <code>14:00 - 18:30</code> or <code>2:00 PM to 6:30 PM</code>\n"
            "• Multi-day exact: <code>30-11-2026 20:00 to 01-12-2026 09:00</code>\n"
            "• Multi-day dates: <code>25-11-2026 to 28-11-2026</code>\n"
            "• Before / After: <code>before 20-11-2026 12:00</code> or <code>after 01-12-2026 15:00</code>\n\n"
            "<i>Abhi DM mein range type karke bhej do.</i>",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    if action == "ask_grp":
        await q.answer()
        sess.awaiting_input = "manual_group"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data="tdel:groups")]])
        await q.edit_message_text(
            "✍️ <b>Send Group ID or @username:</b>\n\n"
            "Examples:\n"
            "• <code>-1004424008724</code>\n"
            "• <code>@yourgroupusername</code>",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    if action == "ask_link":
        await q.answer()
        sess.awaiting_input = "topic_link"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data="tdel:groups")]])
        await q.edit_message_text(
            "🔗 <b>Paste any Telegram Message Link from the Target Topic:</b>\n\n"
            "Example: <code>https://t.me/c/1234567890/42/179219</code>\n"
            "<i>Bot automatically Group aur Topic dono detect kar lega!</i>",
            reply_markup=kb,
            parse_mode="HTML",
        )
        return

    if action == "arm":
        if not sess.confirm_code or arg != sess.confirm_code or not sess.scanned_ids:
            await q.answer("Scan expired, please re-scan.", show_alert=True)
            return
        await q.answer("⚠️ Tap FINAL CONFIRM to delete permanently!", show_alert=False)
        txt, kb = _render_preview(sess, step2_armed=True)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "exec":
        if not sess.confirm_code or arg != sess.confirm_code or not sess.scanned_ids:
            await q.answer("Scan expired, please re-scan.", show_alert=True)
            return
        await q.answer("🚀 Starting permanent deletion...")
        sess.task = asyncio.create_task(_execute_deletion_job(context.bot, sess, q.message.chat_id, q.message.message_id))
        return


async def topicdelete_dm_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Captures owner's DM text ONLY while actively waiting for date/range/link/group input."""
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not msg.text:
        return
    uid = int(user.id)
    sess = _SESSIONS.get(uid)
    if sess is None or not sess.awaiting_input or not _is_owner(uid):
        return

    mode = sess.awaiting_input
    raw = msg.text.strip()
    if raw.lower() in ("cancel", "/cancel"):
        sess.awaiting_input = None
        await msg.reply_text("❌ Input cancelled. /topicdelete bhej kar dobara start kar sakte ho.")
        raise ApplicationHandlerStop

    if mode in ("custom_date", "custom_range"):
        try:
            if mode == "custom_date":
                s_dt, e_dt, lbl = _parse_single_date(raw)
            else:
                s_dt, e_dt, lbl = parse_custom_datetime_range(raw)
        except Exception as exc:
            await msg.reply_text(
                f"⚠️ <b>Format error:</b> {html.escape(str(exc))}\n"
                "Try again (or send <code>cancel</code>).",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop

        sess.awaiting_input = None
        sess.start_ist = s_dt
        sess.end_ist = e_dt
        sess.time_label = lbl
        status_msg = await msg.reply_text("🔍 Starting dry-run scan...")
        sess.panel_chat_id = status_msg.chat_id
        sess.panel_msg_id = status_msg.message_id
        await _run_scan_and_show(status_msg, sess, is_callback=False)
        raise ApplicationHandlerStop

    if mode == "manual_group":
        sess.awaiting_input = None
        wait_m = await msg.reply_text("⏳ Resolving group via Telethon...")
        try:
            client = await _ensure_telethon()
            ref: Any = int(raw) if re.fullmatch(r"-?\d+", raw) else raw
            ent = await client.get_entity(ref)
            cid = int(getattr(ent, "id", 0))
            if cid > 0 and (getattr(ent, "megagroup", False) or getattr(ent, "broadcast", False)):
                cid = int(f"-100{cid}")
            sess.chat_id = cid
            sess.chat_title = str(getattr(ent, "title", str(cid)))[:42]
            sess.is_forum = bool(getattr(ent, "forum", False))
            if sess.is_forum:
                sess.topics = await _fetch_forum_topics(sess.chat_id)
                sess.topics_page = 0
                txt, kb = _render_topic_picker(sess)
            else:
                sess.topic_id = None
                sess.topic_title = "🌐 Whole Group (All Messages)"
                txt, kb = _render_time_picker(sess)
            await wait_m.edit_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception as exc:
            await wait_m.edit_text(f"❌ Group resolve failed: <code>{html.escape(str(exc))}</code>", parse_mode="HTML")
        raise ApplicationHandlerStop

    if mode == "topic_link":
        sess.awaiting_input = None
        wait_m = await msg.reply_text("⏳ Detecting Group & Topic from link...")
        try:
            cid, title, is_forum, tid, t_lbl = await _resolve_topic_from_link(raw)
            sess.chat_id = cid
            sess.chat_title = title
            sess.is_forum = is_forum
            sess.topic_id = tid
            sess.topic_title = t_lbl
            txt, kb = _render_time_picker(sess)
            await wait_m.edit_text(txt, reply_markup=kb, parse_mode="HTML")
        except Exception as exc:
            await wait_m.edit_text(f"❌ Link detect failed: <code>{html.escape(str(exc))}</code>", parse_mode="HTML")
        raise ApplicationHandlerStop


def register_topic_cleanup_handlers(application):
    application.add_handler(
        CommandHandler("topicinspect", topicinspect, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("topicdelete", topicdelete, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CallbackQueryHandler(topicdelete_callback, pattern=r"^tdel:"),
        group=-6,
    )
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, topicdelete_dm_text_input),
        group=-25,
    )

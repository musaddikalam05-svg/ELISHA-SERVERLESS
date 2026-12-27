import asyncio
import contextlib
import html
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, RetryAfter

from app.db.session import SessionLocal
from app.models.group import Group
from app.handlers.yakeen import (
    get_upcoming_yakeen_message,
    get_upcoming_nrts_message,
)
from app.handlers.batch_test_planners import (
    get_upcoming_yakeen3_message,
    get_upcoming_yakeen4_message,
    get_upcoming_abhiyaan700_message,
)

IST = ZoneInfo("Asia/Kolkata")
SEND_TIMES = (
    (9, 0),   # 09:00 AM IST
    (17, 0),  # 05:00 PM IST
)

BASE_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = BASE_DIR / "data" / "yakeen_announcement_pro.json"

_TASK = None
_LAST_SENT_DATE = None
_WAKE_EVENT: asyncio.Event | None = None

BATCH_META = {
    "auto": ("🤖 Auto (Soonest Test)", None),
    "yakeen": ("YAKEEN 2.0", get_upcoming_yakeen_message),
    "nrts": ("NRTS", get_upcoming_nrts_message),
    "yakeen3": ("YAKEEN 3.0", get_upcoming_yakeen3_message),
    "yakeen4": ("YAKEEN 4.0", get_upcoming_yakeen4_message),
    "abhiyaan700": ("ABHIYAAN 700+", get_upcoming_abhiyaan700_message),
}

DEFAULT_CONFIG = {
    "enabled": True,
    "times": ["09:00", "17:00"],
    "default_batch": "auto",
    "auto_pin": False,
    "ui_theme": "royal",        # "royal" | "classic"
    "expandable_syllabus": True,
    "custom_footer": "",
    "last_sent_at": "",
    "last_sent_batch": "",
    "last_sent_count": 0,
}


def load_yakeen_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        if CONFIG_PATH.exists():
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
    except Exception:
        pass
    # Sanitize times list
    clean_times = []
    for t in cfg.get("times") or []:
        parsed = parse_hhmm(str(t))
        if parsed:
            s = f"{parsed[0]:02d}:{parsed[1]:02d}"
            if s not in clean_times:
                clean_times.append(s)
    clean_times.sort()
    cfg["times"] = clean_times or ["09:00", "17:00"]
    if cfg.get("default_batch") not in BATCH_META:
        cfg["default_batch"] = "auto"
    if cfg.get("ui_theme") not in ("royal", "classic"):
        cfg["ui_theme"] = "royal"
    return cfg


def save_yakeen_config(cfg: dict) -> dict:
    merged = load_yakeen_config()
    merged.update(cfg)
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_PATH)
    except Exception as exc:
        print(f"⚠️ Failed to save yakeen_announcement_pro.json: {exc}", flush=True)
    notify_yakeen_scheduler_reload()
    return merged


def parse_hhmm(val: str) -> tuple[int, int] | None:
    s = (val or "").strip().upper()
    if not s:
        return None
    # Match 24h "09:00" or "9:30"
    m24 = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m24:
        h, m = int(m24.group(1)), int(m24.group(2))
        if 0 <= h <= 23 and 0 <= m <= 59:
            return (h, m)
    # Match 12h "9:00 AM", "5 PM", "05:30PM"
    m12 = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", s)
    if m12:
        h = int(m12.group(1))
        m = int(m12.group(2) or 0)
        ap = m12.group(3)
        if 1 <= h <= 12 and 0 <= m <= 59:
            if ap == "AM":
                h = 0 if h == 12 else h
            else:
                h = 12 if h == 12 else h + 12
            return (h, m)
    return None


def fmt_12h(hhmm: str) -> str:
    p = parse_hhmm(hhmm)
    if not p:
        return hhmm
    h, m = p
    ap = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12:02d}:{m:02d} {ap}"


def get_next_scheduled_slot(cfg: dict | None = None) -> datetime | None:
    cfg = cfg or load_yakeen_config()
    if not cfg.get("enabled", True):
        return None
    slots = [parse_hhmm(t) for t in cfg.get("times", [])]
    slots = [s for s in slots if s is not None]
    if not slots:
        return None
    now = datetime.now(IST)
    candidates = []
    for hour, minute in slots:
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target > now:
            candidates.append(target)
    if not candidates:
        tomorrow = now + timedelta(days=1)
        candidates = [
            tomorrow.replace(hour=hour, minute=minute, second=0, microsecond=0)
            for hour, minute in slots
        ]
    return min(candidates)


def notify_yakeen_scheduler_reload() -> None:
    global _WAKE_EVENT
    if _WAKE_EVENT is not None:
        with contextlib.suppress(Exception):
            _WAKE_EVENT.set()


def resolve_announcement_payload(batch_key: str | None = None) -> tuple[str | None, str]:
    """Return (raw_message, batch_label) for the chosen batch or earliest upcoming test."""
    cfg = load_yakeen_config()
    chosen = (batch_key or cfg.get("default_batch") or "auto").strip().lower()

    if chosen != "auto" and chosen in BATCH_META and BATCH_META[chosen][1] is not None:
        msg, _ = BATCH_META[chosen][1]()
        if msg:
            return msg, BATCH_META[chosen][0]

    yakeen_message, yakeen_date = get_upcoming_yakeen_message()
    nrts_message, nrts_date = get_upcoming_nrts_message()

    if yakeen_message and nrts_message:
        if nrts_date is not None and (yakeen_date is None or nrts_date < yakeen_date):
            return nrts_message, "NRTS"
        return yakeen_message, "YAKEEN 2.0"
    if yakeen_message:
        return yakeen_message, "YAKEEN 2.0"
    if nrts_message:
        return nrts_message, "NRTS"
    return None, "NONE"


# ==============================================================================
# ULTRA-PRO BEAUTIFUL ANNOUNCEMENT UI FORMATTER
# ==============================================================================
def _format_classic_html(message: str) -> str:
    heading_pattern = re.compile(
        r"^\s*(?:⚡|🧪|🌿|🫀)\s*(PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY)\s*$",
        re.IGNORECASE,
    )
    output = []
    section_heading = None
    section_lines = []

    def flush_section():
        nonlocal section_heading, section_lines
        if section_heading is None:
            return
        body = "\n".join(html.escape(line) for line in section_lines).strip()
        output.append(f"<u>{html.escape(section_heading)}</u>")
        if body:
            output.append(f"<blockquote>{body}</blockquote>")
        section_heading = None
        section_lines = []

    for line in message.splitlines():
        if section_heading is not None and (
            "╭────────────────────╮" in line or "╭━━━━━━━━━━━━━━━━━━━━╮" in line
        ):
            flush_section()
        if re.search(r"\b(?:TEST TODAY|TODAY)\b|\b\d+\s+days? left\b", line, re.IGNORECASE):
            flush_section()
            output.append(f"<blockquote><b>{html.escape(line.strip())}</b></blockquote>")
            continue
        if heading_pattern.match(line):
            flush_section()
            section_heading = line.strip()
            continue
        if section_heading is not None:
            section_lines.append(line)
        else:
            output.append(html.escape(line))
    flush_section()
    return "\n".join(output)


def format_test_announcement_html(message: str, batch_label: str | None = None) -> str:
    """Format upcoming test announcement into a luxury, structured Telegram HTML card."""
    cfg = load_yakeen_config()
    if cfg.get("ui_theme") == "classic":
        return _format_classic_html(message)

    expandable = bool(cfg.get("expandable_syllabus", True))
    bq_open = "<blockquote expandable>" if expandable else "<blockquote>"
    custom_footer = str(cfg.get("custom_footer") or "").strip()

    heading_pattern = re.compile(
        r"^\s*(?:⚡|🧪|🌿|🫀|📘|🔬|📚)?\s*(PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY|BIOLOGY|TEST\s+PLANNER|SYLLABUS)\s*:?\s*$",
        re.IGNORECASE,
    )
    subj_icons = {
        "PHYSICS": "⚡",
        "CHEMISTRY": "🧪",
        "BOTANY": "🌿",
        "ZOOLOGY": "🫀",
        "BIOLOGY": "🌿",
        "TEST PLANNER": "📚",
        "SYLLABUS": "📚",
    }

    lines = [ln.rstrip() for ln in (message or "").splitlines()]
    header_lines: list[str] = []
    countdown_line: str = ""
    sections: list[tuple[str, list[str]]] = []
    footer_lines: list[str] = []

    cur_subj: str | None = None
    cur_body: list[str] = []
    in_footer = False

    def flush_sec():
        nonlocal cur_subj, cur_body
        if cur_subj is not None:
            cleaned = [x.strip() for x in cur_body if x.strip()]
            sections.append((cur_subj, cleaned))
            cur_subj = None
            cur_body = []

    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        # Strip old heavy ASCII box borders so our new Royal Card stays ultra-clean
        if re.match(r"^[╭╰│─━┄═]+$", s) or "╭────────" in s or "╰────────" in s or "╭━━━━━━━━" in s or "╰━━━━━━━━" in s:
            if cur_subj is not None:
                flush_sec()
                in_footer = True
            continue

        if s in ("┊", "|", "•") or "TEST SYLLABUS" in s.upper() or "KEEP GOING, KEEP GROWING" in s.upper():
            if "KEEP GOING" in s.upper():
                flush_sec()
                in_footer = True
            continue

        if (
            s.startswith("◷")
            or re.fullmatch(r"(?:◷|⏳|🚨)?\s*(?:TEST\s+TODAY|TODAY|\d+\s+days?\s+left)\s*", s, re.IGNORECASE)
        ):
            flush_sec()
            countdown_line = s.lstrip("◷ ").strip()
            continue

        m_h = heading_pattern.match(s)
        if m_h:
            flush_sec()
            in_footer = False
            key = re.sub(r"\s+", " ", m_h.group(1).upper()).strip()
            cur_subj = f"{subj_icons.get(key, '📘')} {key}"
            continue

        if cur_subj is not None:
            clean_item = re.sub(r"^[┊|]+\s*", "", s).strip()
            if clean_item:
                cur_body.append(clean_item)
        elif in_footer or s.startswith("💫"):
            in_footer = True
            footer_lines.append(s)
        else:
            header_lines.append(s)

    flush_sec()

    # Build Royal Pro Announcement Card
    now_ist = datetime.now(IST).strftime("%d %b • %I:%M %p IST")
    badge = f" • {html.escape(batch_label)}" if batch_label else ""

    out: list[str] = [
        "╭━━━━━━━━━━━━━━━━━━━━━━╮",
        f"  🎯 <b>NEET TEST RADAR{badge}</b>",
        "╰━━━━━━━━━━━━━━━━━━━━━━╯",
    ]

    if header_lines:
        # First line bold title, remaining metadata compact
        out.append(f"🏆 <b>{html.escape(header_lines[0])}</b>")
        for hl in header_lines[1:6]:
            out.append(f"▫️ {html.escape(hl)}")

    if countdown_line:
        is_today = "today" in countdown_line.lower()
        cd_icon = "🚨" if is_today else "⏳"
        out.append(f"\n<blockquote>{cd_icon} <b>{html.escape(countdown_line)}</b></blockquote>")

    if sections:
        out.append("\n📚 <b>SYLLABUS BREAKDOWN</b>")
        for s_title, s_items in sections:
            out.append(f"\n<b><u>{html.escape(s_title)}</u></b>")
            if s_items:
                body_html = "\n".join(html.escape(x) for x in s_items)
                out.append(f"{bq_open}{body_html}</blockquote>")

    if custom_footer:
        out.append(f"\n✨ <i>{html.escape(custom_footer)}</i>")
    elif footer_lines:
        clean_f = " • ".join(footer_lines[:2])
        out.append(f"\n✨ <i>{html.escape(clean_f)}</i>")
    else:
        out.append("\n🔥 <i>Stay consistent, revise NCERT &amp; crack NEET!</i>")

    out.append(f"<i>Switch batch below ↓  •  {now_ist}</i>")
    return "\n".join(out)


_BATCH_EASY_SLOT = {
    "nrts": "yakeen_nrts",
    "yakeen": "yakeen_2",
    "yakeen 2.0": "yakeen_2",
    "yakeen3": "yakeen_3",
    "yakeen 3.0": "yakeen_3",
    "yakeen4": "yakeen_4",
    "yakeen 4.0": "yakeen_4",
    "abhiyaan700": "yakeen_abhiyaan",
    "abhiyaan 700+": "yakeen_abhiyaan",
}


def build_test_announcement_keyboard(chat_id: int = 0, batch_key: str | None = None, *, is_group: bool = True):
    """Build the five batch selector buttons + any Owner-configured Easy Buttons right below them!"""
    buttons = [
        ("NRTS", "nrts", "success"),
        ("YAKEEN 2.0", "yakeen", "success"),
        ("YAKEEN 3.0", "yakeen3", "primary"),
        ("YAKEEN 4.0", "yakeen4", "primary"),
        ("ABHIYAAN 700+", "abhiyaan700", "danger"),
    ]
    rows = []
    for row_items in (buttons[:2], buttons[2:4], buttons[4:]):
        rows.append([
            InlineKeyboardButton(
                label,
                callback_data=f"elisha_test_select_{key}",
                style=style,
            )
            for label, key, style in row_items
        ])
    base = InlineKeyboardMarkup(rows)
    try:
        from app.services.easy_buttons_pro import merge_easy_buttons
        slot_keys = ["yakeen_announcement"]
        bk = _BATCH_EASY_SLOT.get(str(batch_key or "").strip().lower())
        if bk:
            slot_keys.append(bk)
        merged = merge_easy_buttons(slot_keys, chat_id=int(chat_id or 0), base_markup=base, is_group=is_group)
        if merged is not None:
            return merged
    except Exception:
        pass
    return base


async def send_yakeen_announcements(
    application,
    delete_first: bool = False,
    *,
    batch_key: str | None = None,
    only_chat_id: int | None = None,
) -> dict:
    """Send upcoming test announcement to all enabled groups (or one specific group).
    Returns summary dict: {"sent": int, "failed": int, "total": int, "batch": str}.
    """
    selected_message, selected_test = resolve_announcement_payload(batch_key=batch_key)
    if not selected_message:
        print("📚 Test announcement: no upcoming test.", flush=True)
        return {"sent": 0, "failed": 0, "total": 0, "batch": "NONE"}

    cfg = load_yakeen_config()
    auto_pin = bool(cfg.get("auto_pin", False))
    keyboard = build_test_announcement_keyboard()
    html_text = format_test_announcement_html(selected_message, batch_label=selected_test)

    async with SessionLocal() as session:
        q = (
            select(
                Group.id,
                Group.title,
                Group.yakeen_announcement_thread_id,
                Group.yakeen_announcement_message_id,
                Group.yakeen_announcement_nrts_message_id,
            )
            .where(Group.yakeen_announcement_thread_id.is_not(None))
            .order_by(Group.title.asc())
        )
        if only_chat_id is not None:
            q = q.where(Group.id == int(only_chat_id))
        else:
            q = q.where(Group.yakeen_announcement_enabled.is_(True))
        result = await session.execute(q)
        groups = [dict(row._mapping) for row in result.all()]

    async def safe_delete(chat_id, message_id, label):
        if not message_id:
            return
        try:
            with contextlib.suppress(Exception):
                await application.bot.unpin_chat_message(chat_id=chat_id, message_id=message_id)
            await application.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except RetryAfter as exc:
            await asyncio.sleep(max(1, int(exc.retry_after)))
            with contextlib.suppress(Exception):
                await application.bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception as exc:
            print(f"ℹ️ {label} delete skipped chat={chat_id}: {exc}", flush=True)

    sent_ok = 0
    failed = 0
    for group in groups:
        chat_id = group["id"]
        title = group["title"]
        thread_id = group["yakeen_announcement_thread_id"]
        try:
            await safe_delete(chat_id, group["yakeen_announcement_message_id"], "Old announcement")
            old_nrts_id = group["yakeen_announcement_nrts_message_id"]
            if old_nrts_id != group["yakeen_announcement_message_id"]:
                await safe_delete(chat_id, old_nrts_id, "Old NRTS announcement")

            grp_keyboard = build_test_announcement_keyboard(chat_id=chat_id, batch_key=selected_test, is_group=True)
            send_kw = {
                "chat_id": chat_id,
                "text": html_text,
                "parse_mode": "HTML",
                "reply_markup": grp_keyboard,
            }
            if thread_id:
                send_kw["message_thread_id"] = thread_id

            sent = await application.bot.send_message(**send_kw)
            sent_ok += 1
            with contextlib.suppress(Exception):
                from app.services.easy_buttons_pro import capture_live_group_card
                capture_live_group_card("yakeen_announcement", chat_id=chat_id, text=html_text, sent_message=sent, reply_markup=grp_keyboard)

            if auto_pin:
                with contextlib.suppress(Exception):
                    await application.bot.pin_chat_message(
                        chat_id=chat_id,
                        message_id=sent.message_id,
                        disable_notification=True,
                    )

            async with SessionLocal() as session:
                res = await session.execute(select(Group).where(Group.id == chat_id))
                db_group = res.scalar_one_or_none()
                if db_group is not None:
                    db_group.yakeen_announcement_message_id = sent.message_id
                    db_group.yakeen_announcement_nrts_message_id = None
                    await session.commit()

            print(
                f"✅ Test announcement sent: {title} ({chat_id}) | selected={selected_test} | msg={sent.message_id}",
                flush=True,
            )
        except RetryAfter as exc:
            wait = max(1, int(exc.retry_after))
            await asyncio.sleep(wait)
            failed += 1
        except Exception as exc:
            failed += 1
            print(f"🙂‍↔️ Test announcement failed in {title} ({chat_id}): {type(exc).__name__}: {exc}", flush=True)

    # Record live telemetry without triggering a reload loop
    try:
        cur = load_yakeen_config()
        cur["last_sent_at"] = datetime.now(IST).strftime("%d %b, %I:%M %p IST")
        cur["last_sent_batch"] = selected_test
        cur["last_sent_count"] = sent_ok
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, CONFIG_PATH)
    except Exception:
        pass

    return {"sent": sent_ok, "failed": failed, "total": len(groups), "batch": selected_test}


async def elisha_test_announcement_callback(update, context) -> None:
    """Edit the existing scheduled announcement when a test button is clicked."""
    query = update.callback_query
    if query is None:
        return

    selectors = {
        "elisha_test_select_nrts": ("NRTS", get_upcoming_nrts_message),
        "elisha_test_select_yakeen": ("YAKEEN 2.0", get_upcoming_yakeen_message),
        "elisha_test_select_yakeen3": ("YAKEEN 3.0", get_upcoming_yakeen3_message),
        "elisha_test_select_yakeen4": ("YAKEEN 4.0", get_upcoming_yakeen4_message),
        "elisha_test_select_abhiyaan700": ("ABHIYAAN 700+", get_upcoming_abhiyaan700_message),
    }
    entry = selectors.get(query.data)
    if entry is None:
        await query.answer()
        return

    lbl, getter = entry
    message, _ = getter()
    if not message:
        await query.answer(f"No upcoming {lbl} test found.", show_alert=True)
        return

    try:
        _cb_cid = int(query.message.chat_id) if query.message else 0
        _cb_is_grp = bool(query.message and query.message.chat.type in ("group", "supergroup"))
        await query.edit_message_text(
            text=format_test_announcement_html(message, batch_label=lbl),
            parse_mode="HTML",
            reply_markup=build_test_announcement_keyboard(chat_id=_cb_cid, batch_key=lbl, is_group=_cb_is_grp),
        )
        await query.answer(f"Switched to {lbl} ✨")
    except BadRequest as exc:
        if "not modified" in str(exc).lower():
            await query.answer(f"Already showing {lbl}")
        else:
            await query.answer()
    except Exception as exc:
        print(f"🙂‍↔️ Test announcement button failed: {type(exc).__name__}: {exc}", flush=True)
        with contextlib.suppress(Exception):
            await query.answer()


async def _yakeen_loop(application) -> None:
    """Dynamic IST scheduler: reloads instantly whenever Owner changes schedule times in DM!"""
    global _WAKE_EVENT
    _WAKE_EVENT = asyncio.Event()

    while True:
        try:
            _WAKE_EVENT.clear()
            cfg = load_yakeen_config()
            if not cfg.get("enabled", True):
                print("⏸️ Yakeen Announcement scheduler paused by owner.", flush=True)
                await _WAKE_EVENT.wait()
                continue

            next_target = get_next_scheduled_slot(cfg)
            if next_target is None:
                await _WAKE_EVENT.wait()
                continue

            now = datetime.now(IST)
            sleep_seconds = max(1.0, (next_target - now).total_seconds())
            print(
                f"⏰ Next Yakeen announcement: {next_target.strftime('%d-%m-%Y %I:%M:%S %p IST')}",
                flush=True,
            )

            try:
                await asyncio.wait_for(_WAKE_EVENT.wait(), timeout=sleep_seconds)
                # Woken up because owner edited schedule times -> recalculate immediately!
                continue
            except asyncio.TimeoutError:
                pass

            # Re-verify still enabled at trigger moment
            cfg_now = load_yakeen_config()
            if not cfg_now.get("enabled", True):
                continue

            print(f"📚 Yakeen announcement slot reached: {next_target.strftime('%H:%M')} IST", flush=True)
            await send_yakeen_announcements(application)
            print(f"✅ Yakeen announcement completed for {next_target.strftime('%H:%M')} IST", flush=True)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"🙂‍↔️ Yakeen scheduler error: {exc}", flush=True)
            await asyncio.sleep(60)


async def start_yakeen_scheduler(application) -> None:
    global _TASK
    if _TASK is None or _TASK.done():
        _TASK = asyncio.create_task(_yakeen_loop(application))
        application.bot_data["yakeen_announcement_task"] = _TASK
        cfg = load_yakeen_config()
        times_str = ", ".join(fmt_12h(t) for t in cfg.get("times", []))
        print(f"📚 Yakeen Announcement Pro scheduler started ({times_str} IST).", flush=True)


async def stop_yakeen_scheduler(application) -> None:
    global _TASK
    if _TASK is not None:
        _TASK.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _TASK
        _TASK = None
    application.bot_data.pop("yakeen_announcement_task", None)


"""app/handlers/yakeen_rts_studio.py — Interactive HD Card & Colored Button Studio for /yakeen and /rts (v2).

Strictly scoped to `/yakeen` and `/rts` commands + `ykcard:` callbacks.
Does NOT alter daily scheduled announcements (`yakeen_announcement_scheduler.py`).
"""
from __future__ import annotations

import os
import asyncio
import contextlib
import html
import re
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import CallbackQueryHandler, ContextTypes

from app.services.yakeen_rts_card_renderer import (
    render_overview_card_png,
    render_subject_detail_card_png,
)

IST = ZoneInfo("Asia/Kolkata")
HTML = ParseMode.HTML

BATCH_META: dict[str, dict[str, str]] = {
    "yakeen2": {"short": "YAKEEN 2.0", "title": "Yakeen NEET 2.0 2027", "dot": "🩷"},
    "yakeen3": {"short": "YAKEEN 3.0", "title": "Yakeen NEET 3.0 2027", "dot": "🩵"},
    "yakeen4": {"short": "YAKEEN 4.0", "title": "Yakeen NEET 4.0 2027", "dot": "💚"},
    "abhiyaan700": {"short": "ABHIYAAN 700+", "title": "Abhiyaan 700+ NEET 2027", "dot": "🧡"},
    "rts": {"short": "RTS", "title": "PW Dropper NRTS 2027", "dot": "💙"},
}

SUBJECT_UI: dict[str, tuple[str, str, str]] = {
    "PHYSICS": ("⚡", "PHYSICS", "danger"),
    "CHEMISTRY": ("🧪", "CHEMISTRY", "primary"),
    "BOTANY": ("🌿", "BOTANY", "success"),
    "ZOOLOGY": ("🫀", "ZOOLOGY", "success"),
}


def _infer_test_subtitle(test_name: str, batch_key: str) -> str:
    low = (test_name or "").lower()
    if batch_key == "rts":
        return "Real Test Series (NRTS)  ·  NEET Pattern"
    if "rank booster" in low or "rbt" in low:
        return "Part Test (Rank Booster Test)  ·  NEET Pattern"
    if "full" in low or "aits" in low:
        return "Full Syllabus Test  ·  NEET Pattern"
    return "Part Test  ·  NEET Pattern"


def _parse_sections_from_formatted_message(msg: str) -> tuple[str, dict[str, list[str]]]:
    tname = "Upcoming Test"
    subjects: dict[str, list[str]] = {"PHYSICS": [], "CHEMISTRY": [], "BOTANY": [], "ZOOLOGY": []}
    cur: str | None = None
    for raw in (msg or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("◆ "):
            tname = s[2:].strip()
            continue
        m_sub = re.match(r"^(?:⚡|🧪|🌿|🫀|📚)?\s*(PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY)\s*$", s, re.I)
        if m_sub:
            cur = m_sub.group(1).upper()
            continue
        if "KEEP GOING" in s.upper() or s.startswith("╭───"):
            cur = None
            continue
        if cur and "◈ " in s:
            ch = s.split("◈ ", 1)[1].strip()
            if ch and ch not in subjects[cur]:
                subjects[cur].append(ch)
    return tname, subjects


def get_batch_test_payload(batch_key: str) -> dict[str, Any] | None:
    bkey = (batch_key or "yakeen2").strip().lower()
    if bkey not in BATCH_META:
        bkey = "yakeen2"
    today = datetime.now(IST).date()

    if bkey == "yakeen2":
        from app.handlers import yakeen as yk
        tests = (yk.get_effective_yakeen2_tests() if hasattr(yk, "get_effective_yakeen2_tests") else getattr(yk, "YAKEEN_TESTS", [])) or []
        upcoming = []
        all_rows = []
        for t in tests:
            try:
                td = date.fromisoformat(str(t["date"]))
            except Exception:
                continue
            all_rows.append((td, t))
            if td >= today:
                upcoming.append((td, t))
        chosen = min(upcoming, key=lambda x: x[0]) if upcoming else (max(all_rows, key=lambda x: x[0]) if all_rows else None)
        if not chosen:
            return None
        td, t = chosen
        tname = str(t.get("name") or "Yakeen Test")
        return {
            "batch_key": bkey,
            "batch_title": BATCH_META[bkey]["title"],
            "test_name": tname,
            "test_subtitle": _infer_test_subtitle(tname, bkey),
            "test_date": td,
            "days_left": max(0, (td - today).days),
            "subjects": {
                "PHYSICS": list(t.get("physics") or []),
                "CHEMISTRY": list(t.get("chemistry") or []),
                "BOTANY": list(t.get("botany") or []),
                "ZOOLOGY": list(t.get("zoology") or []),
            },
        }

    if bkey == "rts":
        # ELISHA_RTS_PDF_PRIORITY: Check uploaded RTS PDF first, else fall back to built-in NRTS_TESTS
        try:
            from app.handlers import batch_test_planners as _btp_rts
            _rts_ent = (_btp_rts.load_uploaded_syllabi_store().get("batches") or {}).get("rts")
            if isinstance(_rts_ent, dict) and _rts_ent.get("tests"):
                _rts_msg, _rts_td = _btp_rts.get_upcoming_batch_message("rts")
                if _rts_msg and _rts_td is not None:
                    _tn, _subjs = _parse_sections_from_formatted_message(_rts_msg)
                    return {
                        "batch_key": "rts",
                        "batch_title": BATCH_META["rts"]["title"],
                        "test_name": _tn,
                        "test_subtitle": _infer_test_subtitle(_tn, "rts"),
                        "test_date": _rts_td,
                        "days_left": max(0, (_rts_td - today).days),
                        "subjects": _subjs,
                    }
        except Exception:
            pass
        from app.handlers import yakeen as yk
        tests = getattr(yk, "NRTS_TESTS", []) or []
        upcoming = []
        all_rows = []
        for t in tests:
            try:
                td = datetime.strptime(str(t["date"]), "%Y-%m-%d").date()
            except Exception:
                continue
            all_rows.append((td, t))
            if td >= today:
                upcoming.append((td, t))
        chosen = min(upcoming, key=lambda x: x[0]) if upcoming else (max(all_rows, key=lambda x: x[0]) if all_rows else None)
        if not chosen:
            return None
        td, t = chosen
        syl = yk.get_nrts_syllabus(td) or {}
        tname = str(t.get("name") or "NRTS Test")
        return {
            "batch_key": bkey,
            "batch_title": BATCH_META[bkey]["title"],
            "test_name": tname,
            "test_subtitle": _infer_test_subtitle(tname, bkey),
            "test_date": td,
            "days_left": max(0, (td - today).days),
            "subjects": {
                "PHYSICS": list(syl.get("physics") or []),
                "CHEMISTRY": list(syl.get("chemistry") or []),
                "BOTANY": list(syl.get("botany") or []),
                "ZOOLOGY": list(syl.get("zoology") or []),
            },
        }

    from app.handlers import batch_test_planners as btp
    msg, td = btp.get_upcoming_batch_message(bkey)
    if not msg or td is None:
        return None
    tname, subjects = _parse_sections_from_formatted_message(msg)
    return {
        "batch_key": bkey,
        "batch_title": BATCH_META[bkey]["title"],
        "test_name": tname,
        "test_subtitle": _infer_test_subtitle(tname, bkey),
        "test_date": td,
        "days_left": max(0, (td - today).days),
        "subjects": subjects,
    }


def _styled_btn(text: str, callback_data: str, style: str | None = None, use_styles: bool = True) -> InlineKeyboardButton:
    if use_styles and style:
        return InlineKeyboardButton(text, callback_data=callback_data, api_kwargs={"style": style})
    return InlineKeyboardButton(text, callback_data=callback_data)


def build_studio_keyboard(batch_key: str, active_view: str = "all", use_styles: bool = True) -> InlineKeyboardMarkup:
    view = (active_view or "all").upper()
    rows: list[list[InlineKeyboardButton]] = []

    r1: list[InlineKeyboardButton] = []
    for sk in ("PHYSICS", "CHEMISTRY"):
        icon, label, style = SUBJECT_UI[sk]
        is_sel = view == sk
        btn_text = f"✓ {icon} {label}" if is_sel else f"{icon} {label}"
        target_v = "all" if is_sel else sk
        r1.append(_styled_btn(btn_text, f"ykcard:{batch_key}:{target_v}", style=style, use_styles=use_styles))
    rows.append(r1)

    r2: list[InlineKeyboardButton] = []
    for sk in ("BOTANY", "ZOOLOGY"):
        icon, label, style = SUBJECT_UI[sk]
        is_sel = view == sk
        btn_text = f"✓ {icon} {label}" if is_sel else f"{icon} {label}"
        target_v = "all" if is_sel else sk
        r2.append(_styled_btn(btn_text, f"ykcard:{batch_key}:{target_v}", style=style, use_styles=use_styles))
    rows.append(r2)

    if view in SUBJECT_UI:
        rows.append([
            _styled_btn("ALL SUBJECTS · OVERVIEW", f"ykcard:{batch_key}:all", style="primary", use_styles=use_styles)
        ])

    r_yk: list[InlineKeyboardButton] = []
    for bk in ("yakeen2", "yakeen3", "yakeen4"):
        is_cur = batch_key == bk
        lbl = f"✓ {BATCH_META[bk]['short']}" if is_cur else BATCH_META[bk]["short"]
        r_yk.append(_styled_btn(lbl, f"ykcard:{bk}:all", style="primary" if is_cur else None, use_styles=use_styles))
    rows.append(r_yk)

    r_ext: list[InlineKeyboardButton] = []
    for bk in ("abhiyaan700", "rts"):
        is_cur = batch_key == bk
        lbl = f"✓ {BATCH_META[bk]['short']}" if is_cur else BATCH_META[bk]["short"]
        r_ext.append(_styled_btn(lbl, f"ykcard:{bk}:all", style="success" if is_cur else None, use_styles=use_styles))
    rows.append(r_ext)

    return InlineKeyboardMarkup(rows)


def build_studio_caption(payload: dict[str, Any], active_view: str = "all") -> str:
    """Build clean, crisp Telegram HTML caption (no decorative dot-star symbols)."""
    bkey = payload["batch_key"]
    meta = BATCH_META.get(bkey, BATCH_META["yakeen2"])
    btitle = html.escape(payload["batch_title"].upper())
    tname = html.escape(payload["test_name"])
    tsub = html.escape(payload["test_subtitle"].split("·")[0].strip())
    td: date = payload["test_date"]
    days = int(payload["days_left"])
    cd_str = "TEST TODAY! 🚨" if days <= 0 else ("1 day to go" if days == 1 else f"{days} days to go")
    subjects: dict[str, list[str]] = payload["subjects"]
    total_ch = sum(len(subjects.get(s) or []) for s in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY"))

    view = (active_view or "all").upper()
    if view in SUBJECT_UI:
        icon, label, _ = SUBJECT_UI[view]
        chs = subjects.get(view) or []
        cnt_lbl = f"{len(chs)} Chapter" if len(chs) == 1 else f"{len(chs)} Chapters"
        if chs:
            body_lines = "\n".join(f"<b>{i:02d}.</b> {html.escape(c)}" for i, c in enumerate(chs, 1))
        else:
            body_lines = "<i>No chapters configured for this subject yet.</i>"
        bq_tag = "<blockquote expandable>" if len(chs) > 7 else "<blockquote>"
        caption = (
            f"{meta['dot']} <b>{btitle}</b>\n\n"
            f"<blockquote>🏆 <b>{tname}</b>  ·  <i>{tsub}</i>\n"
            f"📅 {td.strftime('%A, %d %B %Y')}\n"
            f"⏳ <b>{cd_str}</b></blockquote>\n\n"
            f"{icon} <b>{label} SYLLABUS</b>  <i>({cnt_lbl})</i>\n"
            f"{bq_tag}{body_lines}</blockquote>\n"
            "<i>Tap another subject, All Subjects, or switch batch below ↓</i>"
        )
    else:
        caption = (
            f"{meta['dot']} <b>{btitle}</b>\n\n"
            f"<blockquote>🏆 <b>{tname}</b>  ·  <i>{tsub}</i>\n"
            f"📅 {td.strftime('%A, %d %B %Y')}\n"
            f"⏳ <b>{cd_str}</b>  ·  📚 <b>{total_ch} chapters</b></blockquote>\n\n"
            "📚 <b>SYLLABUS</b>\n"
            "<i>Tap a subject below to view its full chapter checklist ↓</i>"
        )

    if len(caption) > 1020:
        caption = caption[:1012].rstrip() + "…"
    return caption


def _render_card_sync(payload: dict[str, Any], active_view: str = "all") -> bytes:
    view = (active_view or "all").upper()
    if view in SUBJECT_UI:
        return render_subject_detail_card_png(
            batch_key=payload["batch_key"],
            batch_title=payload["batch_title"],
            test_name=payload["test_name"],
            test_date=payload["test_date"],
            days_left=payload["days_left"],
            subject_key=view,
            chapters=payload["subjects"].get(view) or [],
        )
    return render_overview_card_png(
        batch_key=payload["batch_key"],
        batch_title=payload["batch_title"],
        test_name=payload["test_name"],
        test_subtitle=payload["test_subtitle"],
        test_date=payload["test_date"],
        days_left=payload["days_left"],
        subjects=payload["subjects"],
    )


async def send_yakeen_rts_studio_card(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    batch_key: str = "yakeen2",
) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat:
        return

    payload = await asyncio.to_thread(get_batch_test_payload, batch_key)
    if not payload:
        btitle = BATCH_META.get(batch_key, BATCH_META["yakeen2"])["title"]
        await msg.reply_text(
            f"🎯 <b>{html.escape(btitle)}</b>\n\n📅 No upcoming test found in the current planner.",
            parse_mode=HTML,
        )
        return

    png_bytes = await asyncio.to_thread(_render_card_sync, payload, "all")
    caption = build_studio_caption(payload, "all")
    kb = build_studio_keyboard(batch_key, "all", use_styles=True)
    _yr_slot = "rts_cmd" if batch_key == "nrts" else "yakeen_cmd"
    _yr_is_grp = int(chat.id) < 0
    if _yr_is_grp:
        with contextlib.suppress(Exception):
            from app.services.easy_buttons_pro import merge_easy_buttons
            kb = merge_easy_buttons(_yr_slot, chat_id=int(chat.id), base_markup=kb, is_group=True) or kb
    thread_id = getattr(msg, "message_thread_id", None)

    kwargs: dict[str, Any] = {
        "chat_id": chat.id,
        "photo": png_bytes,
        "caption": caption,
        "parse_mode": HTML,
        "reply_markup": kb,
    }
    if thread_id is not None:
        kwargs["message_thread_id"] = thread_id

    try:
        _yr_sent = await context.bot.send_photo(**kwargs)
    except BadRequest:
        kwargs["reply_markup"] = build_studio_keyboard(batch_key, "all", use_styles=False)
        _yr_sent = await context.bot.send_photo(**kwargs)
    if _yr_is_grp:
        with contextlib.suppress(Exception):
            from app.services.easy_buttons_pro import capture_live_group_card
            capture_live_group_card(_yr_slot, chat_id=int(chat.id), text=caption, sent_message=_yr_sent, reply_markup=kwargs.get("reply_markup"))


async def on_ykcard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.data:
        return

    parts = q.data.split(":")
    if len(parts) < 3 or parts[0] != "ykcard":
        await q.answer()
        return

    batch_key = parts[1].strip().lower()
    view = parts[2].strip()
    if batch_key not in BATCH_META:
        await q.answer("Unknown batch.", show_alert=True)
        return

    payload = await asyncio.to_thread(get_batch_test_payload, batch_key)
    if not payload:
        await q.answer(f"No upcoming test found for {BATCH_META[batch_key]['short']}.", show_alert=True)
        return

    v_up = view.upper()
    if v_up in SUBJECT_UI:
        toast = f"{SUBJECT_UI[v_up][0]} {BATCH_META[batch_key]['short']} · {SUBJECT_UI[v_up][1]}"
    else:
        toast = f"{BATCH_META[batch_key]['short']} · Overview"
    with contextlib.suppress(Exception):
        await q.answer(toast)

    png_bytes = await asyncio.to_thread(_render_card_sync, payload, view)
    caption = build_studio_caption(payload, view)
    media = InputMediaPhoto(media=png_bytes, caption=caption, parse_mode=HTML)

    try:
        await q.edit_message_media(
            media=media,
            reply_markup=build_studio_keyboard(batch_key, view, use_styles=True),
        )
    except BadRequest as exc:
        err_s = str(exc).lower()
        if "message is not modified" in err_s:
            return
        if "style" in err_s or "button" in err_s or "reply markup" in err_s:
            with contextlib.suppress(Exception):
                await q.edit_message_media(
                    media=media,
                    reply_markup=build_studio_keyboard(batch_key, view, use_styles=False),
                )


def install(app) -> None:
    existing = getattr(app, "handlers", {}) or {}
    grp = 45
    while grp in existing:
        grp += 1
    app.add_handler(CallbackQueryHandler(on_ykcard_callback, pattern=r"^ykcard:"), group=grp)
    print(f"✅ ELISHA /yakeen & /rts Interactive Card Studio v2 registered (group={grp})", flush=True)


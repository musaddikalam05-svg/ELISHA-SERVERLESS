# -*- coding: utf-8 -*-
"""ELISHA Browse Library Manual Deep-AI Auto-Guard Scanner (v11.0).

Provides Owner-only controls inside /menu -> Create Quiz -> Browse Library:
  - Scan ALL Subjects & ALL Chapters
  - Scan Subject-wise
  - Scan Chapter-wise (paginated)
  - Single-question "Deep AI Verify & Auto-Fix" directly from Find / Edit / Delete Q
  - Live progress updates, auto-fix / auto-repair / delete counters, and Stop control
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
from html import escape as html_escape
import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, ContextTypes

from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

PRIMARY_OWNER = 8949872235

DEFAULT_SUBJECTS = [
    "Physics",
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
    "Botany",
    "Zoology",
    "Mathematics",
]

_ACTIVE_SCAN: Dict[str, Any] = {
    "running": False,
    "stop_requested": False,
    "task": None,
    "scope_label": "",
    "total": 0,
    "scanned": 0,
    "valid": 0,
    "key_fixed": 0,
    "repaired": 0,
    "deleted": 0,
    "cached_skipped": 0,
    "errors": 0,
    "current_qid": 0,
    "current_chapter": "",
    "started_at": 0.0,
    "recent_events": [],
    "chat_id": None,
    "message_id": None,
}
_FORCE_RESCAN_PREF: Dict[int, bool] = {}


def _is_owner(user_id: Optional[int]) -> bool:
    if user_id is None:
        return False
    if _elisha_is_owner(user_id):
        return True
    try:
        from app.config.settings import OWNER_ID
        if OWNER_ID and _elisha_is_owner(user_id):
            return True
    except Exception:
        pass
    return False


def _get_subjects_list() -> List[str]:
    try:
        from app.constants.chapters import CHAPTERS_BY_SUBJECT
        if CHAPTERS_BY_SUBJECT:
            return list(CHAPTERS_BY_SUBJECT.keys())
    except Exception:
        pass
    return list(DEFAULT_SUBJECTS)


def _get_chapters_for_subject(subject: str) -> List[str]:
    try:
        from app.constants.chapters import CHAPTERS_BY_SUBJECT
        ch = CHAPTERS_BY_SUBJECT.get(subject)
        if ch:
            return list(ch)
    except Exception:
        pass
    return []


def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "░" * width + " 0%"
    frac = max(0.0, min(1.0, done / total))
    filled = int(round(frac * width))
    return ("▓" * filled) + ("░" * (width - filled)) + f" {int(round(frac * 100))}%"


def _fmt_elapsed(started_at: float) -> str:
    sec = max(0, int(time.time() - started_at))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m}m {s}s"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


async def _fetch_subject_counts() -> Dict[str, int]:
    counts: Dict[str, int] = {}
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT subject, COUNT(*) FROM question_bank WHERE subject IS NOT NULL GROUP BY subject")
        )
        for s, c in res.all():
            if s:
                counts[str(s).strip()] = int(c or 0)
    return counts


async def _fetch_chapter_counts(subject: str) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    async with SessionLocal() as session:
        res = await session.execute(
            text(
                "SELECT chapter, COUNT(*) FROM question_bank "
                "WHERE subject = :s AND chapter IS NOT NULL AND chapter != '' "
                "GROUP BY chapter"
            ),
            {"s": subject},
        )
        for ch, c in res.all():
            if ch:
                counts[str(ch).strip()] = int(c or 0)
    return counts


async def _fetch_scan_rows(subject: Optional[str] = None, chapter: Optional[str] = None) -> List[Dict[str, Any]]:
    clauses: List[str] = []
    params: Dict[str, Any] = {}
    if subject:
        clauses.append("subject = :s")
        params["s"] = subject
    if chapter:
        clauses.append("chapter = :c")
        params["c"] = chapter
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    async with SessionLocal() as session:
        res = await session.execute(
            text(
                f"SELECT id, subject, chapter, question_text, option_a, option_b, "
                f"option_c, option_d, correct_option, explanation, image_file_id "
                f"FROM question_bank {where_sql} ORDER BY id DESC"
            ),
            params,
        )
        return [dict(r) for r in res.mappings().all()]


def _build_main_menu_text(counts: Dict[str, int], force_rescan: bool) -> str:
    total = sum(counts.values())
    mode_txt = "🔄 Deep Full Rescan (Re-check All)" if force_rescan else "⚡ Smart Mode (Skip Already Verified)"
    status_line = (
        f"🟢 <b>Scan Active:</b> {html_escape(_ACTIVE_SCAN['scope_label'])} "
        f"({_ACTIVE_SCAN['scanned']}/{_ACTIVE_SCAN['total']})"
        if _ACTIVE_SCAN["running"]
        else "⚪ <b>Status:</b> Idle — Ready to Scan"
    )
    return (
        "🛡️ <b>ELISHA DEEP AI AUTO-GUARD SCANNER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📚 <b>Question Bank Total:</b> <code>{total:,}</code> Questions\n"
        "🧠 <b>AI Stack:</b> <code>gpt-oss-120b</code> + <code>groq/compound</code> + <code>qwen3-32b</code> + <code>llama-3.3-70b</code>\n"
        "🛠️ <b>Behavior:</b> Verify → Auto-Fix Key / Auto-Edit Flawed Q → Delete only if Unfixable\n\n"
        f"⚙️ <b>Scan Mode:</b> {mode_txt}\n"
        f"{status_line}\n\n"
        "Choose what you want to scan:"
    )


def _build_main_menu_kb(total: int, force_rescan: bool) -> InlineKeyboardMarkup:
    mode_btn = (
        "⚙️ Mode: 🔄 Force Rescan All" if force_rescan else "⚙️ Mode: ⚡ Smart (Skip Verified)"
    )
    rows: List[List[InlineKeyboardButton]] = []
    if _ACTIVE_SCAN["running"]:
        rows.append([
            InlineKeyboardButton("📊 Live Progress", callback_data="lib_ag:status"),
            InlineKeyboardButton("⏹️ Stop Scan", callback_data="lib_ag:stop"),
        ])
    rows.extend([
        [InlineKeyboardButton(f"🌐 Scan ALL Subjects & Chapters ({total:,} Q)", callback_data="lib_ag:confirm_all")],
        [
            InlineKeyboardButton("📚 Subject-Wise Scan", callback_data="lib_ag:subjects"),
            InlineKeyboardButton("📖 Chapter-Wise Scan", callback_data="lib_ag:ch_subjs"),
        ],
        [InlineKeyboardButton(mode_btn, callback_data="lib_ag:toggle_mode")],
        [
            InlineKeyboardButton("🔍 Find / Edit / Delete Q", callback_data="lib_find:open"),
            InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
        ],
    ])
    return InlineKeyboardMarkup(rows)


def _render_live_dashboard(finished: bool = False, stopped: bool = False) -> str:
    st = _ACTIVE_SCAN
    if finished:
        header = "⏹️ <b>AI AUTO-GUARD SCAN STOPPED</b>" if stopped else "✅ <b>AI AUTO-GUARD SCAN COMPLETE</b>"
    else:
        header = "🛡️ <b>AI AUTO-GUARD DEEP SCAN RUNNING...</b>"

    bar = _progress_bar(st["scanned"], st["total"])
    elapsed = _fmt_elapsed(st["started_at"]) if st["started_at"] else "0s"

    lines = [
        header,
        "━━━━━━━━━━━━━━━━━━━━",
        f"🎯 <b>Scope:</b> {html_escape(st['scope_label'])}",
        f"📊 <b>Progress:</b> <code>{bar}</code> ({st['scanned']}/{st['total']})",
        f"⏱️ <b>Elapsed:</b> <code>{elapsed}</code>",
    ]
    if not finished and st["current_qid"]:
        lines.append(
            f"🔎 <b>Now Checking:</b> <code>#{st['current_qid']}</code> · <i>{html_escape(st['current_chapter'][:40])}</i>"
        )

    lines.extend([
        "",
        f"✅ <b>Verified Valid:</b> <code>{st['valid']}</code>",
        f"🔑 <b>Key Auto-Fixed:</b> <code>{st['key_fixed']}</code>",
        f"🛠️ <b>Q Auto-Edited/Repaired:</b> <code>{st['repaired']}</code>",
        f"🗑️ <b>Unfixable Deleted:</b> <code>{st['deleted']}</code>",
        f"⚡ <b>Cached Skipped:</b> <code>{st['cached_skipped']}</code>",
        f"⚠️ <b>API / Timeout Skipped:</b> <code>{st['errors']}</code>",
    ])

    recents = st.get("recent_events") or []
    if recents:
        lines.extend(["", "<b>Recent AI Actions:</b>"])
        for ev in recents[-6:]:
            lines.append(f"• {ev}")

    return "\n".join(lines)


def _live_dashboard_kb(finished: bool = False) -> InlineKeyboardMarkup:
    if finished:
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🛡️ Auto-Guard Menu", callback_data="lib_ag:menu"),
                InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
            ]
        ])
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="lib_ag:status"),
            InlineKeyboardButton("⏹️ Stop Scan", callback_data="lib_ag:stop"),
        ]
    ])


async def _run_background_scan(
    bot,
    *,
    chat_id: int,
    message_id: int,
    scope_label: str,
    subject: Optional[str],
    chapter: Optional[str],
    force_rescan: bool,
) -> None:
    from app.services.drip_answer_guard import audit_and_heal_question_in_bank

    rows = await _fetch_scan_rows(subject=subject, chapter=chapter)
    _ACTIVE_SCAN.update({
        "running": True,
        "stop_requested": False,
        "scope_label": scope_label,
        "total": len(rows),
        "scanned": 0,
        "valid": 0,
        "key_fixed": 0,
        "repaired": 0,
        "deleted": 0,
        "cached_skipped": 0,
        "errors": 0,
        "current_qid": 0,
        "current_chapter": "",
        "started_at": time.time(),
        "recent_events": [],
        "chat_id": chat_id,
        "message_id": message_id,
    })

    if not rows:
        _ACTIVE_SCAN["running"] = False
        with contextlib.suppress(Exception):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=f"⚠️ <b>No questions found in scope:</b> {html_escape(scope_label)}",
                parse_mode="HTML",
                reply_markup=_live_dashboard_kb(finished=True),
            )
        return

    last_ui_edit = 0.0

    async def _push_ui(force: bool = False, finished: bool = False, stopped: bool = False) -> None:
        nonlocal last_ui_edit
        now = time.time()
        if not force and (now - last_ui_edit) < 3.5:
            return
        last_ui_edit = now
        with contextlib.suppress(Exception):
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=_render_live_dashboard(finished=finished, stopped=stopped),
                parse_mode="HTML",
                reply_markup=_live_dashboard_kb(finished=finished),
            )

    await _push_ui(force=True)

    sem = asyncio.Semaphore(2)

    async def _process_one(row: Dict[str, Any]) -> None:
        if _ACTIVE_SCAN["stop_requested"]:
            return
        async with sem:
            if _ACTIVE_SCAN["stop_requested"]:
                return
            qid = int(row["id"])
            chap = str(row.get("chapter") or "General")
            _ACTIVE_SCAN["current_qid"] = qid
            _ACTIVE_SCAN["current_chapter"] = chap
            try:
                res = await asyncio.wait_for(
                    audit_and_heal_question_in_bank(
                        bot,
                        question_id=qid,
                        stem=str(row.get("question_text") or ""),
                        options=[
                            str(row.get("option_a") or ""),
                            str(row.get("option_b") or ""),
                            str(row.get("option_c") or ""),
                            str(row.get("option_d") or ""),
                        ],
                        correct_option=str(row.get("correct_option") or ""),
                        explanation=str(row.get("explanation") or ""),
                        subject=str(row.get("subject") or ""),
                        chapter=chap,
                        has_image=bool(row.get("image_file_id")),
                        source=f"Manual Library Scan ({scope_label})",
                        force_fresh=force_rescan,
                        notify_owner_dm=False,
                    ),
                    timeout=55.0,
                )
            except Exception as exc:
                res = {"status": "error", "reason": str(exc)}

            status = str(res.get("status") or "error")
            _ACTIVE_SCAN["scanned"] += 1
            if status == "cached_valid":
                _ACTIVE_SCAN["cached_skipped"] += 1
            elif status == "valid":
                _ACTIVE_SCAN["valid"] += 1
            elif status == "auto_fixed_key":
                _ACTIVE_SCAN["key_fixed"] += 1
                old_k = html_escape(str(res.get("old_key") or "?"))
                new_k = html_escape(str(res.get("new_key") or "?"))
                _ACTIVE_SCAN["recent_events"].append(
                    f"🔑 <code>#{qid}</code> Key {old_k}→<b>{new_k}</b> ({html_escape(chap[:24])})"
                )
            elif status == "auto_fixed_explanation":
                _ACTIVE_SCAN["repaired"] += 1
                _ACTIVE_SCAN["recent_events"].append(
                    f"📝 <code>#{qid}</code> Explanation Auto-Fixed ({html_escape(chap[:24])})"
                )
            elif status == "auto_repaired_mcq":
                _ACTIVE_SCAN["repaired"] += 1
                new_k = html_escape(str(res.get("new_key") or "?"))
                _ACTIVE_SCAN["recent_events"].append(
                    f"🛠️ <code>#{qid}</code> Auto-Edited & Verified (Ans: <b>{new_k}</b>)"
                )
            elif status == "deleted":
                _ACTIVE_SCAN["deleted"] += 1
                rsn = html_escape(str(res.get("reason") or "Unfixable")[:46])
                _ACTIVE_SCAN["recent_events"].append(f"🗑️ <code>#{qid}</code> Deleted: {rsn}")
            else:
                _ACTIVE_SCAN["errors"] += 1

            if len(_ACTIVE_SCAN["recent_events"]) > 12:
                _ACTIVE_SCAN["recent_events"] = _ACTIVE_SCAN["recent_events"][-12:]

            await _push_ui(force=False)

    batch_size = 4
    try:
        for i in range(0, len(rows), batch_size):
            if _ACTIVE_SCAN["stop_requested"]:
                break
            batch = rows[i : i + batch_size]
            await asyncio.gather(*(_process_one(r) for r in batch))
            await _push_ui(force=False)
            if not _ACTIVE_SCAN["stop_requested"]:
                await asyncio.sleep(0.25)
    finally:
        stopped = bool(_ACTIVE_SCAN["stop_requested"])
        _ACTIVE_SCAN["running"] = False
        _ACTIVE_SCAN["task"] = None
        await _push_ui(force=True, finished=True, stopped=stopped)


async def lib_autoguard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    data = query.data
    user = query.from_user
    if not _is_owner(user.id if user else None):
        await query.answer("🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button.", show_alert=True)
        return

    uid = int(user.id)
    force_rescan = bool(_FORCE_RESCAN_PREF.get(uid, False))

    if data == "lib_ag:menu":
        await query.answer()
        counts = await _fetch_subject_counts()
        await query.edit_message_text(
            _build_main_menu_text(counts, force_rescan),
            parse_mode="HTML",
            reply_markup=_build_main_menu_kb(sum(counts.values()), force_rescan),
        )
        return

    if data == "lib_ag:toggle_mode":
        new_val = not force_rescan
        _FORCE_RESCAN_PREF[uid] = new_val
        await query.answer("🔄 Force Rescan ON" if new_val else "⚡ Smart Mode ON")
        counts = await _fetch_subject_counts()
        await query.edit_message_text(
            _build_main_menu_text(counts, new_val),
            parse_mode="HTML",
            reply_markup=_build_main_menu_kb(sum(counts.values()), new_val),
        )
        return

    if data == "lib_ag:status":
        await query.answer()
        if not _ACTIVE_SCAN["running"] and not _ACTIVE_SCAN["total"]:
            counts = await _fetch_subject_counts()
            await query.edit_message_text(
                _build_main_menu_text(counts, force_rescan),
                parse_mode="HTML",
                reply_markup=_build_main_menu_kb(sum(counts.values()), force_rescan),
            )
            return
        await query.edit_message_text(
            _render_live_dashboard(finished=not _ACTIVE_SCAN["running"], stopped=bool(_ACTIVE_SCAN["stop_requested"])),
            parse_mode="HTML",
            reply_markup=_live_dashboard_kb(finished=not _ACTIVE_SCAN["running"]),
        )
        return

    if data == "lib_ag:stop":
        if _ACTIVE_SCAN["running"]:
            _ACTIVE_SCAN["stop_requested"] = True
            await query.answer("⏹️ Stopping scan cleanly after current question...", show_alert=True)
        else:
            await query.answer("No active scan running.")
        return

    if data == "lib_ag:confirm_all":
        await query.answer()
        counts = await _fetch_subject_counts()
        total = sum(counts.values())
        mode_txt = "🔄 Deep Full Rescan (All Qs)" if force_rescan else "⚡ Smart Mode (Skip Already Verified)"
        await query.edit_message_text(
            "🌐 <b>Scan ALL Subjects & ALL Chapters?</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            f"📚 <b>Total Questions:</b> <code>{total:,}</code>\n"
            f"⚙️ <b>Mode:</b> {mode_txt}\n\n"
            "Deep AI will check every question, auto-fix wrong keys, auto-edit flawed questions, "
            "and delete only genuinely unfixable ones (with archive backup).\n\n"
            "You can tap <b>⏹️ Stop Scan</b> anytime.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🚀 Start Full Library Scan", callback_data="lib_ag:start:all")],
                [InlineKeyboardButton("⬅️ Back", callback_data="lib_ag:menu")],
            ]),
        )
        return

    if data == "lib_ag:subjects":
        await query.answer()
        subjects = _get_subjects_list()
        counts = await _fetch_subject_counts()
        kb: List[List[InlineKeyboardButton]] = []
        for idx, subj in enumerate(subjects):
            c = counts.get(subj, 0)
            kb.append([InlineKeyboardButton(f"🛡️ {subj} • {c} Q", callback_data=f"lib_ag:subj_direct:{idx}")])
        kb.append([InlineKeyboardButton("⬅️ Back", callback_data="lib_ag:menu")])
        await query.edit_message_text(
            "📚 <b>Subject-Wise Deep AI Auto-Guard</b>\n\nSelect a subject to scan:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    if data.startswith("lib_ag:subj_direct:"):
        await query.answer()
        subjects = _get_subjects_list()
        try:
            sidx = int(data.removeprefix("lib_ag:subj_direct:"))
            subj = subjects[sidx]
        except Exception:
            await query.answer("⚠️ Invalid subject.", show_alert=True)
            return
        counts = await _fetch_subject_counts()
        c = counts.get(subj, 0)
        mode_txt = "🔄 Force Rescan All" if force_rescan else "⚡ Smart (Skip Verified)"
        await query.edit_message_text(
            f"🛡️ <b>AI Auto-Guard — {html_escape(subj)}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            f"📝 <b>Questions:</b> <code>{c}</code>\n"
            f"⚙️ <b>Mode:</b> {mode_txt}\n\n"
            "Scan the whole subject or pick a specific chapter:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(f"🚀 Scan All {subj} ({c} Q)", callback_data=f"lib_ag:start:subj:{sidx}")],
                [InlineKeyboardButton("📖 Pick a Chapter Instead", callback_data=f"lib_ag:ch_list:{sidx}:0")],
                [
                    InlineKeyboardButton("⬅️ Auto-Guard Menu", callback_data="lib_ag:menu"),
                    InlineKeyboardButton("⬅️ Library", callback_data="quiz_browse"),
                ],
            ]),
        )
        return

    if data == "lib_ag:ch_subjs":
        await query.answer()
        subjects = _get_subjects_list()
        counts = await _fetch_subject_counts()
        kb = [
            [InlineKeyboardButton(f"📖 {subj} • {counts.get(subj, 0)} Q", callback_data=f"lib_ag:ch_list:{idx}:0")]
            for idx, subj in enumerate(subjects)
        ]
        kb.append([InlineKeyboardButton("⬅️ Back", callback_data="lib_ag:menu")])
        await query.edit_message_text(
            "📖 <b>Chapter-Wise Deep AI Auto-Guard</b>\n\nFirst select a subject:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    if data.startswith("lib_ag:ch_list:"):
        await query.answer()
        parts = data.split(":")
        subjects = _get_subjects_list()
        try:
            sidx = int(parts[2])
            page = max(0, int(parts[3])) if len(parts) > 3 else 0
            subj = subjects[sidx]
        except Exception:
            await query.answer("⚠️ Invalid chapter list.", show_alert=True)
            return

        ch_counts = await _fetch_chapter_counts(subj)
        chapters = _get_chapters_for_subject(subj)
        for db_ch in ch_counts:
            if db_ch not in chapters:
                chapters.append(db_ch)

        per_page = 10
        total_pages = max(1, (len(chapters) + per_page - 1) // per_page)
        page = min(page, total_pages - 1)
        slice_chaps = chapters[page * per_page : (page + 1) * per_page]

        kb: List[List[InlineKeyboardButton]] = []
        for offset, ch in enumerate(slice_chaps):
            cidx = page * per_page + offset
            c_cnt = ch_counts.get(ch, 0)
            label = ch if len(ch) <= 32 else ch[:31].rstrip() + "…"
            kb.append([InlineKeyboardButton(f"🛡️ {label} ({c_cnt} Q)", callback_data=f"lib_ag:start:chap:{sidx}:{cidx}")])

        nav: List[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"lib_ag:ch_list:{sidx}:{page - 1}"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"lib_ag:ch_list:{sidx}:{page + 1}"))
        if nav:
            kb.append(nav)
        kb.append([
            InlineKeyboardButton(f"🚀 Scan Whole {subj}", callback_data=f"lib_ag:start:subj:{sidx}"),
            InlineKeyboardButton("⬅️ Back", callback_data="lib_ag:ch_subjs"),
        ])

        await query.edit_message_text(
            f"📖 <b>{html_escape(subj)} — Select Chapter to Scan</b>\n"
            f"Page <code>{page + 1}/{total_pages}</code> · Tap any chapter to start Deep AI Auto-Guard:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    if data.startswith("lib_ag:start:"):
        if _ACTIVE_SCAN["running"]:
            await query.answer("⚠️ A scan is already running! Stop it first or check Live Progress.", show_alert=True)
            return
        await query.answer("🚀 Launching Deep AI Auto-Guard Scan...")
        parts = data.split(":")
        kind = parts[2] if len(parts) > 2 else "all"
        subjects = _get_subjects_list()
        subj_arg: Optional[str] = None
        chap_arg: Optional[str] = None
        scope_label = "ALL Subjects & ALL Chapters"

        if kind == "subj" and len(parts) > 3:
            sidx = int(parts[3])
            subj_arg = subjects[sidx]
            scope_label = f"{subj_arg} (All Chapters)"
        elif kind == "chap" and len(parts) > 4:
            sidx = int(parts[3])
            cidx = int(parts[4])
            subj_arg = subjects[sidx]
            ch_counts = await _fetch_chapter_counts(subj_arg)
            chapters = _get_chapters_for_subject(subj_arg)
            for db_ch in ch_counts:
                if db_ch not in chapters:
                    chapters.append(db_ch)
            chap_arg = chapters[cidx]
            scope_label = f"{subj_arg} → {chap_arg}"

        chat_id = query.message.chat_id
        msg_id = query.message.message_id
        task = asyncio.create_task(
            _run_background_scan(
                context.bot,
                chat_id=chat_id,
                message_id=msg_id,
                scope_label=scope_label,
                subject=subj_arg,
                chapter=chap_arg,
                force_rescan=force_rescan,
            )
        )
        _ACTIVE_SCAN["task"] = task
        return

    if data.startswith("lib_ag:one:"):
        try:
            qid = int(data.removeprefix("lib_ag:one:").strip())
        except ValueError:
            await query.answer("⚠️ Invalid Question ID.", show_alert=True)
            return
        await query.answer("🧠 Running Deep AI Verify & Auto-Fix...")

        from app.services.drip_answer_guard import audit_and_heal_question_in_bank
        from app.services.library_question_manager import (
            _fetch_question,
            _question_card_keyboard,
            _render_question_card_text,
        )

        row = await _fetch_question(qid)
        if not row:
            await query.edit_message_text(
                f"❌ Question ID <code>{qid}</code> was not found in the database.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔍 Find Another", callback_data="lib_find:open"),
                    InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
                ]]),
            )
            return

        with contextlib.suppress(Exception):
            await query.edit_message_text(
                f"🧠 <b>Deep AI Auto-Guard checking Q<code>#{qid}</code>...</b>\n"
                "Verifying facts, calculations, options & answer key (auto-repair enabled)...",
                parse_mode="HTML",
            )

        res = await audit_and_heal_question_in_bank(
            context.bot,
            question_id=qid,
            stem=str(row.get("question_text") or ""),
            options=[
                str(row.get("option_a") or ""),
                str(row.get("option_b") or ""),
                str(row.get("option_c") or ""),
                str(row.get("option_d") or ""),
            ],
            correct_option=str(row.get("correct_option") or ""),
            explanation=str(row.get("explanation") or ""),
            subject=str(row.get("subject") or ""),
            chapter=str(row.get("chapter") or ""),
            has_image=bool(row.get("image_file_id")),
            source="Manual Find/Edit Deep AI Verify",
            force_fresh=True,
            notify_owner_dm=False,
        )

        status = str(res.get("status") or "error")
        rsn = html_escape(str(res.get("reason") or "")[:360])

        if status == "deleted":
            await query.edit_message_text(
                f"🗑️ <b>Deep AI Deleted Unfixable Q<code>#{qid}</code></b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"💬 <b>Reason:</b> {rsn}\n\n"
                "<i>Backup safely saved in drip_invalid_question_archive.</i>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔍 Find Another", callback_data="lib_find:open"),
                    InlineKeyboardButton("⬅️ Browse Library", callback_data="quiz_browse"),
                ]]),
            )
            return

        updated_row = await _fetch_question(qid) or row
        if status == "auto_fixed_key":
            notice = (
                f"🔑 <b>AI Auto-Fixed Answer Key:</b> "
                f"<code>{html_escape(str(res.get('old_key') or '?'))}</code> → "
                f"<code>{html_escape(str(res.get('new_key') or '?'))}</code>\n"
                f"💬 <i>{rsn}</i>"
            )
        elif status == "auto_fixed_explanation":
            notice = (
                f"📝 <b>AI Verified Answer ({html_escape(str(res.get('new_key') or '?'))}) &amp; Auto-Fixed Wrong Explanation!</b>\n"
                f"💬 <i>{rsn}</i>"
            )
        elif status == "auto_repaired_mcq":
            notice = (
                f"🛠️ <b>AI Auto-Edited & Repaired Question!</b> "
                f"(Verified Ans: <code>{html_escape(str(res.get('new_key') or '?'))}</code>)\n"
                f"💬 <i>{rsn}</i>"
            )
        elif status in {"valid", "cached_valid"}:
            notice = f"✅ <b>Deep AI Verified: 100% Correct!</b>\n💬 <i>{rsn}</i>"
        else:
            notice = f"⚠️ <b>AI Verification Skipped/Unavailable:</b> <i>{rsn}</i>"

        await query.edit_message_text(
            _render_question_card_text(updated_row, notice=notice),
            parse_mode="HTML",
            reply_markup=_question_card_keyboard(qid),
        )
        return


def register_library_autoguard_scanner(application: Application) -> None:
    application.add_handler(
        CallbackQueryHandler(lib_autoguard_callback, pattern=r"^lib_ag:"),
        group=-15,
    )

# ELISHA_DEEP_AUTOGUARD_KEYPOOL_EXPFIX_V12

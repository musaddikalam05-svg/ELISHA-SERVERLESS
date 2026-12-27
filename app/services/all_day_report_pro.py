# -*- coding: utf-8 -*-
"""app/services/all_day_report_pro.py — All-Day Quiz Report System, Loud DM Pin & Live Admin Tools (v79).

Features:
- Red `🚩 Report` button right below `📝 Detailed Solution` on every All-Day Quiz poll
- Strict Answer-First Popup Lock: users CANNOT report before answering the poll (`show_alert=True`)
- Duplicate Report Spam Guard (`UNIQUE(poll_id, reporter_id)` in SQLite)
- Instant Owner DM Alert with:
  * Question ID (`#ID`), Subject/Chapter, Full Question, Options (A/B/C/D), Marked Correct Option & Member's Pick
  * Clickable Member Mention (`<a href="tg://user?id=...">Name</a>`), `@username`, and `User ID`
  * Group Name, Chat/Topic ID & Direct Jump Link
  * Loud Pin in Owner DM (`pin_chat_message(..., disable_notification=False)`)!
  * 1-Tap Quick-Fix buttons in DM: Fix Answer (A/B/C/D), Mark OK & Unpin, Delete Bad Question & Unpin
- Live Skip-Wait Event (`trigger_skip_wait` / `wait_or_skip_all_day`) for instant `⚡ Post Next Now` in DM!
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import re
from typing import Any

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.config.owners import get_owner_ids
from app.db.session import SessionLocal

logger = logging.getLogger("elisha.all_day_report_pro")
HTML = ParseMode.HTML
OWNER_IDS = get_owner_ids()

# Live per-config skip-wait events & phase telemetry (v79.1)
import time as _ad_time

_SKIP_WAIT_EVENTS: dict[int, asyncio.Event] = {}
_RUNNER_PHASES: dict[int, dict[str, Any]] = {}


def _get_skip_event(config_id: int) -> asyncio.Event:
    ev = _SKIP_WAIT_EVENTS.get(int(config_id))
    if ev is None:
        ev = asyncio.Event()
        _SKIP_WAIT_EVENTS[int(config_id)] = ev
    return ev


def trigger_skip_wait(config_id: int) -> None:
    _get_skip_event(int(config_id)).set()


def is_skip_wait_set(config_id: int) -> bool:
    ev = _SKIP_WAIT_EVENTS.get(int(config_id))
    return bool(ev is not None and ev.is_set())


def consume_skip_wait(config_id: int) -> bool:
    ev = _SKIP_WAIT_EVENTS.get(int(config_id))
    if ev is not None and ev.is_set():
        ev.clear()
        return True
    return False


async def wait_or_skip_all_day(config_id: int, timeout_sec: float) -> bool:
    """Wait up to `timeout_sec`; returns True immediately if Owner tapped `⚡ Post Next Now`."""
    ev = _get_skip_event(int(config_id))
    if ev.is_set():
        ev.clear()
        return True
    try:
        await asyncio.wait_for(ev.wait(), timeout=max(0.1, float(timeout_sec)))
        ev.clear()
        return True
    except asyncio.TimeoutError:
        return False


def clear_skip_wait(config_id: int) -> None:
    ev = _SKIP_WAIT_EVENTS.get(int(config_id))
    if ev is not None:
        ev.clear()


def set_runner_phase(config_id: int, phase: str, *, next_at: float = 0.0, detail: str = "") -> None:
    _RUNNER_PHASES[int(config_id)] = {
        "phase": str(phase or "idle"),
        "detail": str(detail or ""),
        "next_at": float(next_at or 0.0),
        "updated_at": _ad_time.monotonic(),
    }


def get_runner_phase(config_id: int) -> dict[str, Any]:
    return dict(_RUNNER_PHASES.get(int(config_id)) or {})


async def ensure_report_schema(session) -> None:
    await session.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS all_day_quiz_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                poll_id TEXT NOT NULL,
                config_id INTEGER NOT NULL DEFAULT 0,
                question_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                thread_id INTEGER NOT NULL DEFAULT 0,
                message_id INTEGER NOT NULL DEFAULT 0,
                reporter_id INTEGER NOT NULL,
                reporter_name TEXT NOT NULL DEFAULT '',
                reporter_username TEXT NOT NULL DEFAULT '',
                selected_option TEXT NOT NULL DEFAULT '',
                correct_option TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT '',
                chapter TEXT NOT NULL DEFAULT '',
                question_text TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open',
                dm_owner_id INTEGER NOT NULL DEFAULT 0,
                dm_message_id INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                resolved_at TEXT,
                UNIQUE(poll_id, reporter_id)
            )
            """
        )
    )


def build_poll_action_keyboard(
    poll_id: str,
    *,
    include_report: bool = True,
    use_style: bool = True,
) -> InlineKeyboardMarkup:
    """Build the clean stacked button pair below each All-Day Quiz poll (Detailed Solution + Red Report)."""
    def _mk_btn(lbl: str, cb: str, st: str | None) -> InlineKeyboardButton:
        if use_style and st:
            try:
                return InlineKeyboardButton(lbl, callback_data=cb, style=st)
            except TypeError:
                pass
        return InlineKeyboardButton(lbl, callback_data=cb)

    rows: list[list[InlineKeyboardButton]] = [
        [_mk_btn("📝 Detailed Solution", f"all_day_exp:{poll_id}", "success")]
    ]
    if include_report:
        rows.append([_mk_btn("🚩 Report", f"adrep:report:{poll_id}", "danger")])
    return InlineKeyboardMarkup(rows)


def _jump_link(chat_id: int, message_id: int, thread_id: int = 0) -> str:
    s = str(int(chat_id))
    if s.startswith("-100") and int(message_id or 0) > 0:
        internal = s[4:]
        if int(thread_id or 0) > 1:
            return f"https://t.me/c/{internal}/{int(thread_id)}/{int(message_id)}"
        return f"https://t.me/c/{internal}/{int(message_id)}"
    return ""


def _fmt_report_dm_card(rep: dict[str, Any], *, options: list[str] | None = None, group_title: str = "") -> tuple[str, InlineKeyboardMarkup]:
    rid = int(rep["id"])
    qid = int(rep["question_id"])
    uid = int(rep["reporter_id"])
    r_name = html.escape(str(rep.get("reporter_name") or f"User {uid}"))
    r_un = str(rep.get("reporter_username") or "").lstrip("@")
    un_part = f" (@{html.escape(r_un)})" if r_un else ""
    mention = f'<a href="tg://user?id={uid}">{r_name}</a>{un_part}'

    sub = html.escape(str(rep.get("subject") or "General"))
    chap = html.escape(str(rep.get("chapter") or "General"))
    qtext = html.escape(str(rep.get("question_text") or "")[:950])
    corr = html.escape(str(rep.get("correct_option") or "?").strip().upper())
    picked = html.escape(str(rep.get("selected_option") or "?").strip().upper())
    status = str(rep.get("status") or "open").lower()
    chat_id = int(rep.get("chat_id") or 0)
    thread_id = int(rep.get("thread_id") or 0)
    msg_id = int(rep.get("message_id") or 0)

    status_badge = {
        "open": "🔴 OPEN · NEEDS REVIEW",
        "fixed": "✅ ANSWER UPDATED",
        "deleted": "🗑️ QUESTION DELETED",
        "dismissed": "✅ REVIEWED & OK",
    }.get(status, status.upper())

    opt_lines = ""
    if options:
        rendered = []
        for idx, val in enumerate(options[:4]):
            ltr = chr(ord("A") + idx)
            mark = " ✅" if ltr == corr else ""
            rendered.append(f"<b>{ltr})</b> {html.escape(str(val or '')[:180])}{mark}")
        opt_lines = "\n" + "\n".join(rendered)

    g_lbl = html.escape(group_title or str(chat_id))
    th_lbl = f" · Topic <code>#{thread_id}</code>" if thread_id > 1 else ""
    jlink = _jump_link(chat_id, msg_id, thread_id)
    j_line = f' · <a href="{jlink}">Jump to Poll ↗</a>' if jlink else ""

    text_html = (
        "🚨 <b>ALL-DAY QUIZ — QUESTION REPORTED</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Report ID:</b> <code>#{rid}</code>  |  <b>Status:</b> <code>{status_badge}</code>\n"
        f"• <b>🆔 Question ID:</b> <code>#{qid}</code>\n"
        f"• <b>📚 Subject:</b> <b>{sub}</b> · <i>{chap}</i>\n"
        f"• <b>👤 Reported By:</b> {mention}\n"
        f"• <b>🪪 Member ID:</b> <code>{uid}</code>\n"
        f"• <b>📍 Group:</b> {g_lbl} (<code>{chat_id}</code>{th_lbl}){j_line}\n"
        f"• <b>✅ Marked Answer:</b> <code>Option {corr}</code>  |  <b>🙋 Member Picked:</b> <code>Option {picked}</code>\n\n"
        f"<blockquote expandable><b>❓ Question #{qid}:</b>\n{qtext}{opt_lines}</blockquote>"
    )

    rows: list[list[InlineKeyboardButton]] = []
    if status == "open":
        rows.append(
            [
                InlineKeyboardButton(f"{'✅ ' if corr == ltr else '✏️ '}Fix {ltr}", callback_data=f"adrep:fix:{rid}:{ltr}")
                for ltr in ("A", "B", "C", "D")
            ]
        )
        rows.append(
            [
                InlineKeyboardButton("✅ Mark OK & Unpin", callback_data=f"adrep:dismiss:{rid}", style="success"),
                InlineKeyboardButton("🗑️ Delete Q", callback_data=f"adrep:delask:{rid}", style="danger"),
            ]
        )
    else:
        rows.append(
            [
                InlineKeyboardButton("📌 Unpin Message", callback_data=f"adrep:unpin:{rid}"),
            ]
        )

    rows.append(
        [
            InlineKeyboardButton("🚩 Reports Inbox", callback_data="adpro:reports:0"),
            InlineKeyboardButton("🏠 All-Day Panel", callback_data="all_day_refresh"),
        ]
    )
    return text_html, InlineKeyboardMarkup(rows)


async def get_open_reports_count() -> int:
    try:
        async with SessionLocal() as s:
            await ensure_report_schema(s)
            r = await s.execute(text("SELECT COUNT(*) FROM all_day_quiz_reports WHERE status='open'"))
            return int(r.scalar() or 0)
    except Exception:
        return 0


async def _load_report_with_options(rid: int) -> tuple[dict[str, Any] | None, list[str], str]:
    async with SessionLocal() as s:
        await ensure_report_schema(s)
        r = await s.execute(text("SELECT * FROM all_day_quiz_reports WHERE id=:i"), {"i": int(rid)})
        row = r.mappings().first()
        if not row:
            return None, [], ""
        rep = dict(row)

        opts: list[str] = []
        pr = await s.execute(
            text("SELECT options_json FROM all_day_quiz_poll_tracking WHERE poll_id=:p"),
            {"p": rep["poll_id"]},
        )
        p_row = pr.first()
        if p_row and p_row[0]:
            try:
                opts = list(json.loads(p_row[0]))
            except Exception:
                opts = []
        if not opts:
            qr = await s.execute(
                text("SELECT option_a, option_b, option_c, option_d FROM question_bank WHERE id=:q"),
                {"q": int(rep["question_id"])},
            )
            q_row = qr.first()
            if q_row:
                opts = [str(x or "") for x in q_row]

        g_title = str(rep["chat_id"])
        try:
            gr = await s.execute(text("SELECT title FROM groups WHERE id=:g"), {"g": int(rep["chat_id"])})
            grow = gr.first()
            if grow and grow[0]:
                g_title = str(grow[0])
        except Exception:
            pass
        return rep, opts, g_title


async def _unpin_report_dm(bot, rep: dict[str, Any], fallback_chat_id: int = 0, fallback_msg_id: int = 0) -> None:
    dm_cid = int(rep.get("dm_owner_id") or fallback_chat_id or 0)
    dm_mid = int(rep.get("dm_message_id") or fallback_msg_id or 0)
    if dm_cid and dm_mid:
        with contextlib.suppress(Exception):
            await bot.unpin_chat_message(chat_id=dm_cid, message_id=dm_mid)


async def handle_allday_report_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `adrep:` callbacks: member Report button (answer-locked!) & Owner DM Quick-Fix actions."""
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    # ── 1. MEMBER TAPS `🚩 Report` ON AN ALL-DAY QUIZ POLL ──
    if act == "report" and len(parts) >= 3:
        poll_id = parts[2].strip()
        uid = int(user.id)

        from app.handlers import all_day_quiz as adq
        from app.handlers import all_day_pro_controls as adpro

        async with SessionLocal() as s:
            await adq.ensure_schema(s)
            await ensure_report_schema(s)

            # STRICT RULE: User MUST answer this poll first before reporting!
            ans_r = await s.execute(
                text("SELECT selected_option FROM all_day_quiz_answers WHERE poll_id=:p AND user_id=:u"),
                {"p": poll_id, "u": uid},
            )
            ans_row = ans_r.first()
            if ans_row is None:
                await q.answer(
                    "🔒 Answer this poll first!\nYou can report a question only after submitting your answer.",
                    show_alert=True,
                )
                return

            selected_opt = str(ans_row[0] or "?")

            # Prevent duplicate spam reports from the same member on the same poll
            dup_r = await s.execute(
                text("SELECT id FROM all_day_quiz_reports WHERE poll_id=:p AND reporter_id=:u"),
                {"p": poll_id, "u": uid},
            )
            if dup_r.first() is not None:
                await q.answer(
                    "✅ You already reported this question!\nThe Owner has already received your alert.",
                    show_alert=True,
                )
                return

            # Fetch full poll + question metadata
            p_res = await s.execute(
                text(
                    """
                    SELECT p.config_id, p.chat_id, p.thread_id, p.message_id,
                           p.question_id, p.question_text, p.correct_option, p.options_json,
                           qb.subject, qb.chapter, qb.option_a, qb.option_b, qb.option_c, qb.option_d
                    FROM all_day_quiz_poll_tracking p
                    LEFT JOIN question_bank qb ON qb.id = p.question_id
                    WHERE p.poll_id = :p
                    """
                ),
                {"p": poll_id},
            )
            prow = p_res.mappings().first()
            if not prow:
                await q.answer("⚠️ Question metadata is no longer available.", show_alert=True)
                return

            qid = int(prow["question_id"])
            full_name = " ".join(filter(None, [getattr(user, "first_name", ""), getattr(user, "last_name", "")])).strip() or f"User {uid}"
            uname = str(getattr(user, "username", "") or "").lstrip("@")
            sub = str(prow["subject"] or "General")
            chap = str(prow["chapter"] or "General")
            qtxt = str(prow["question_text"] or "")
            corr = str(prow["correct_option"] or "?").strip().upper()

            opts: list[str] = []
            if prow["options_json"]:
                try:
                    opts = list(json.loads(prow["options_json"]))
                except Exception:
                    opts = []
            if not opts:
                opts = [str(prow[k] or "") for k in ("option_a", "option_b", "option_c", "option_d")]

            g_title = str(prow["chat_id"])
            try:
                gr = await s.execute(text("SELECT title FROM groups WHERE id=:g"), {"g": int(prow["chat_id"])})
                grow = gr.first()
                if grow and grow[0]:
                    g_title = str(grow[0])
            except Exception:
                pass
            if g_title == str(prow["chat_id"]) and q.message and q.message.chat and q.message.chat.title:
                g_title = str(q.message.chat.title)

            ins = await s.execute(
                text(
                    """
                    INSERT INTO all_day_quiz_reports(
                        poll_id, config_id, question_id, chat_id, thread_id, message_id,
                        reporter_id, reporter_name, reporter_username, selected_option,
                        correct_option, subject, chapter, question_text, status
                    ) VALUES (
                        :poll_id, :cid, :qid, :chat_id, :tid, :mid,
                        :rid, :rname, :runame, :sel,
                        :corr, :sub, :chap, :qtxt, 'open'
                    )
                    """
                ),
                {
                    "poll_id": poll_id,
                    "cid": int(prow["config_id"] or 0),
                    "qid": qid,
                    "chat_id": int(prow["chat_id"] or 0),
                    "tid": int(prow["thread_id"] or 0),
                    "mid": int(prow["message_id"] or 0),
                    "rid": uid,
                    "rname": full_name[:80],
                    "runame": uname[:64],
                    "sel": selected_opt,
                    "corr": corr,
                    "sub": sub[:80],
                    "chap": chap[:120],
                    "qtxt": qtxt[:1500],
                },
            )
            rid = int(ins.lastrowid or 0)
            await s.commit()

        # Instant confirmation popup to the member!
        await q.answer(
            f"🚩 Reported! Question #{qid} has been sent to the Owner for verification. Thank you!",
            show_alert=True,
        )

        # Send loud DM alert + LOUD PIN to Owner!
        rep_dict = {
            "id": rid,
            "poll_id": poll_id,
            "question_id": qid,
            "chat_id": int(prow["chat_id"] or 0),
            "thread_id": int(prow["thread_id"] or 0),
            "message_id": int(prow["message_id"] or 0),
            "reporter_id": uid,
            "reporter_name": full_name,
            "reporter_username": uname,
            "selected_option": selected_opt,
            "correct_option": corr,
            "subject": sub,
            "chapter": chap,
            "question_text": qtxt,
            "status": "open",
        }
        dm_txt, dm_kb = _fmt_report_dm_card(rep_dict, options=opts, group_title=g_title)

        primary_owner = int(os.getenv("OWNER_ID", "8949872235"))
        loud_pin_on = adpro.get_loud_pin_enabled(primary_owner)
        target_owners = [primary_owner] + [int(oid) for oid in OWNER_IDS if int(oid) != primary_owner]

        saved_dm_owner = 0
        saved_dm_mid = 0
        for oid in target_owners:
            try:
                sent = await context.bot.send_message(
                    chat_id=oid,
                    text=dm_txt,
                    parse_mode=HTML,
                    reply_markup=dm_kb,
                    disable_web_page_preview=True,
                    disable_notification=False,
                )
                if saved_dm_mid == 0:
                    saved_dm_owner = oid
                    saved_dm_mid = int(sent.message_id)
                if loud_pin_on:
                    with contextlib.suppress(Exception):
                        await context.bot.pin_chat_message(
                            chat_id=oid,
                            message_id=sent.message_id,
                            disable_notification=False,
                        )
            except Exception as exc:
                logger.warning("Could not deliver All-Day Report #%s DM to owner %s: %s", rid, oid, exc)

        if rid and saved_dm_mid:
            try:
                async with SessionLocal() as s:
                    await s.execute(
                        text("UPDATE all_day_quiz_reports SET dm_owner_id=:o, dm_message_id=:m WHERE id=:i"),
                        {"o": saved_dm_owner, "m": saved_dm_mid, "i": rid},
                    )
                    await s.commit()
            except Exception:
                pass
        return

    # ── 2. OWNER-ONLY ACTIONS ON DM REPORT ALERTS ──
    if user.id not in OWNER_IDS:
        await q.answer("⛔ Owner only.", show_alert=True)
        return

    try:
        rid = int(parts[2])
    except (IndexError, ValueError):
        await q.answer("Invalid report ID.", show_alert=True)
        return

    rep, opts, g_title = await _load_report_with_options(rid)
    if not rep:
        await q.answer("Report record not found.", show_alert=True)
        return

    qid = int(rep["question_id"])

    if act == "fix" and len(parts) >= 4:
        new_opt = parts[3].strip().upper()[:1]
        if new_opt not in ("A", "B", "C", "D"):
            await q.answer("Invalid option.", show_alert=True)
            return
        async with SessionLocal() as s:
            await ensure_report_schema(s)
            await s.execute(text("UPDATE question_bank SET correct_option=:o WHERE id=:q"), {"o": new_opt, "q": qid})
            await s.execute(text("UPDATE all_day_quiz_poll_tracking SET correct_option=:o WHERE question_id=:q"), {"o": new_opt, "q": qid})
            with contextlib.suppress(Exception):
                await s.execute(text("DELETE FROM all_day_quiz_ai_explanations WHERE question_id=:q"), {"q": qid})
            await s.execute(
                text("UPDATE all_day_quiz_reports SET status='fixed', correct_option=:o, resolved_at=CURRENT_TIMESTAMP WHERE id=:i"),
                {"o": new_opt, "i": rid},
            )
            await s.commit()
        await _unpin_report_dm(context.bot, rep, q.message.chat_id if q.message else 0, q.message.message_id if q.message else 0)
        rep["status"] = "fixed"
        rep["correct_option"] = new_opt
        await q.answer(f"✅ Question #{qid} answer updated to Option {new_opt} & unpinned!", show_alert=True)
        txt, kb = _fmt_report_dm_card(rep, options=opts, group_title=g_title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "dismiss":
        async with SessionLocal() as s:
            await ensure_report_schema(s)
            await s.execute(
                text("UPDATE all_day_quiz_reports SET status='dismissed', resolved_at=CURRENT_TIMESTAMP WHERE id=:i"),
                {"i": rid},
            )
            await s.commit()
        await _unpin_report_dm(context.bot, rep, q.message.chat_id if q.message else 0, q.message.message_id if q.message else 0)
        rep["status"] = "dismissed"
        await q.answer("✅ Marked reviewed & unpinned!")
        txt, kb = _fmt_report_dm_card(rep, options=opts, group_title=g_title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "delask":
        await q.answer()
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"⚠️ Confirm Delete Q#{qid}", callback_data=f"adrep:delok:{rid}", style="danger"),
                InlineKeyboardButton("⬅️ Cancel", callback_data=f"adrep:back:{rid}"),
            ]
        ])
        with contextlib.suppress(BadRequest):
            await q.edit_message_reply_markup(reply_markup=kb)
        return

    if act == "back":
        await q.answer()
        txt, kb = _fmt_report_dm_card(rep, options=opts, group_title=g_title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "delok":
        async with SessionLocal() as s:
            await ensure_report_schema(s)
            await s.execute(text("DELETE FROM question_bank WHERE id=:q"), {"q": qid})
            with contextlib.suppress(Exception):
                await s.execute(text("DELETE FROM all_day_quiz_ai_explanations WHERE question_id=:q"), {"q": qid})
            await s.execute(
                text("UPDATE all_day_quiz_reports SET status='deleted', resolved_at=CURRENT_TIMESTAMP WHERE id=:i"),
                {"i": rid},
            )
            await s.commit()
        await _unpin_report_dm(context.bot, rep, q.message.chat_id if q.message else 0, q.message.message_id if q.message else 0)
        rep["status"] = "deleted"
        await q.answer(f"🗑️ Question #{qid} deleted from Question Bank & unpinned!", show_alert=True)
        txt, kb = _fmt_report_dm_card(rep, options=opts, group_title=g_title)
        with contextlib.suppress(BadRequest):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if act == "unpin":
        await _unpin_report_dm(context.bot, rep, q.message.chat_id if q.message else 0, q.message.message_id if q.message else 0)
        await q.answer("📌 Unpinned from DM!")
        return

    await q.answer()

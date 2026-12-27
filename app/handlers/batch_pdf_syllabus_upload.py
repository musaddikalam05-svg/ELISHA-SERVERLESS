"""app/handlers/batch_pdf_syllabus_upload.py — Direct PDF Syllabus Uploader for Yakeen 3.0, 4.0 & Abhiyaan 700+ (v2)."""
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
import tempfile
import time
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.handlers import batch_test_planners as btp

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
HTML = ParseMode.HTML

_WAIT_PDF: dict[int, dict[str, Any]] = {}
_WAIT_TTL = 20 * 60


def _build_pdf_hub_screen(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    store = btp.load_uploaded_syllabi_store().get("batches") or {}
    lines = [
        "📄 <b>BATCH SYLLABUS PDF MANAGER</b>",
        "━━━━━━━━━━━━━━━━━━",
        "<i>Upload a syllabus PDF for any batch below — ELISHA automatically extracts Physics, Chemistry, Botany &amp; Zoology chapters:</i>",
        "",
    ]
    for bkey, (bname, _) in btp.PLANNERS.items():
        ent = store.get(bkey)
        if isinstance(ent, dict) and ent.get("filename"):
            t_cnt = len(ent.get("tests") or [])
            lines.append(
                f"✅ <b>{html.escape(bname)}:</b> <code>{html.escape(ent['filename'])}</code> "
                f"({t_cnt} test(s) · {html.escape(ent.get('updated_at') or '')})"
            )
        else:
            lines.append(f"▫️ <b>{html.escape(bname)}:</b> <i>No PDF uploaded yet (using built-in/planner data)</i>")

    if note:
        lines.append(f"\n{note}")

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📤 Upload PDF — Yakeen 2.0", callback_data="ykpdf:pick:yakeen2")],
        [InlineKeyboardButton("📤 Upload PDF — Yakeen 3.0", callback_data="ykpdf:pick:yakeen3")],
        [InlineKeyboardButton("📤 Upload PDF — Yakeen 4.0", callback_data="ykpdf:pick:yakeen4")],
        [InlineKeyboardButton("📤 Upload PDF — Abhiyaan 700+", callback_data="ykpdf:pick:abhiyaan700")],
        [InlineKeyboardButton("📤 Upload PDF — RTS (NRTS)", callback_data="ykpdf:pick:rts")],
        [InlineKeyboardButton("⬅️ Back to Yakeen Pro", callback_data="ykpro:home")],
    ])
    return "\n".join(lines), kb


def _format_upload_preview(first_test: dict[str, Any] | None) -> str:
    if not isinstance(first_test, dict):
        return ""
    tname = html.escape(str(first_test.get("test_name") or "Upcoming Test"))
    tdate = html.escape(str(first_test.get("test_date") or ""))
    secs = first_test.get("sections") or []
    icons = {"PHYSICS": "⚡", "CHEMISTRY": "🧪", "BOTANY": "🌿", "ZOOLOGY": "🫀"}
    parts = [f"<b>Next Detected Test:</b> <code>{tname}</code> ({tdate})"]
    for s in secs[:5]:
        if len(s) >= 2 and s[1]:
            sk = str(s[0]).upper()
            chs = ", ".join(str(x) for x in s[1][:4])
            if len(s[1]) > 4:
                chs += f" (+{len(s[1]) - 4} more)"
            parts.append(f"{icons.get(sk, '📚')} <b>{html.escape(sk)}:</b> {html.escape(chs)}")
    return "<blockquote>" + "\n".join(parts) + "</blockquote>"


async def uploadsyllabus_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.id not in OWNER_IDS:
        return
    t, kb = _build_pdf_hub_screen()
    await msg.reply_text(t, parse_mode=HTML, reply_markup=kb)


async def on_ykpdf_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or user.id not in OWNER_IDS:
        if q:
            await q.answer("Owner only.", show_alert=True)
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    if act == "hub":
        await q.answer()
        t, kb = _build_pdf_hub_screen()
        with contextlib.suppress(Exception):
            await q.edit_message_text(t, parse_mode=HTML, reply_markup=kb)
        return

    if act == "pick":
        bkey = parts[2] if len(parts) > 2 else ""
        if bkey not in btp.PLANNERS:
            await q.answer("Unknown batch.", show_alert=True)
            return
        await q.answer()
        _WAIT_PDF[user.id] = {"batch_key": bkey, "ts": time.time()}
        bname = btp.PLANNERS[bkey][0]
        await context.bot.send_message(
            chat_id=user.id,
            text=(
                f"📤 <b>Send the Syllabus PDF for {html.escape(bname)} now</b>\n\n"
                "Attach a <code>.pdf</code> document in this DM (optional caption: test date/name).\n"
                "<i>Send /cancel anytime to abort.</i>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel", callback_data="ykpdf:cancel")]]),
        )
        return

    if act == "cancel":
        _WAIT_PDF.pop(user.id, None)
        await q.answer("Cancelled")
        with contextlib.suppress(Exception):
            await q.message.delete()
        return

    await q.answer()


async def on_pdf_document_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return
    doc = msg.document
    if not doc:
        return

    fname = (doc.file_name or "").strip()
    is_pdf = fname.lower().endswith(".pdf") or (doc.mime_type or "").lower() == "application/pdf"
    wait_entry = _WAIT_PDF.get(user.id)

    if not is_pdf:
        return

    if not wait_entry or (time.time() - wait_entry["ts"] > _WAIT_TTL):
        low = fname.lower()
        if "yakeen2" in low or "yakeen 2" in low or "2.0" in low:
            bkey = "yakeen2"
        elif "yakeen3" in low or "yakeen 3" in low or "3.0" in low:
            bkey = "yakeen3"
        elif "yakeen4" in low or "yakeen 4" in low or "4.0" in low:
            bkey = "yakeen4"
        elif "abhiyaan" in low:
            bkey = "abhiyaan700"
        elif "nrts" in low or "rts" in low:
            bkey = "rts"
        else:
            return
    else:
        bkey = wait_entry["batch_key"]

    _WAIT_PDF.pop(user.id, None)
    bname = btp.PLANNERS[bkey][0]
    status_m = await msg.reply_text(
        f"⏳ <b>Reading &amp; parsing PDF for {html.escape(bname)}…</b>",
        parse_mode=HTML,
    )

    tmp_pdf_path = ""
    try:
        tg_file = await doc.get_file()
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tmp_pdf_path = tf.name
        await tg_file.download_to_drive(custom_path=tmp_pdf_path)

        info = await asyncio.to_thread(
            btp.save_batch_pdf_syllabus,
            bkey,
            tmp_pdf_path,
            original_filename=fname or "syllabus.pdf",
        )
        preview_html = _format_upload_preview(info.get("first_test"))
        note = (
            f"✅ <b>Saved PDF for {html.escape(bname)}:</b> Extracted <code>{info['chars_extracted']}</code> chars "
            f"across <code>{info['tests_count']}</code> test(s)!"
            + (f"\n{preview_html}" if preview_html else "")
        )
        t_screen, kb = _build_pdf_hub_screen(note)
        with contextlib.suppress(Exception):
            await status_m.delete()
        await msg.reply_text(t_screen, parse_mode=HTML, reply_markup=kb)
        raise ApplicationHandlerStop
    except ApplicationHandlerStop:
        raise
    except Exception as exc:
        with contextlib.suppress(Exception):
            await status_m.edit_text(f"⚠️ PDF parse error: <code>{html.escape(str(exc)[:200])}</code>", parse_mode=HTML)
    finally:
        if tmp_pdf_path and os.path.exists(tmp_pdf_path):
            with contextlib.suppress(Exception):
                os.remove(tmp_pdf_path)


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    doc_grp = _pick_free_group(app, preferred=-25, step=-1)
    cb_grp = _pick_free_group(app, preferred=40, step=1)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.Document.ALL, on_pdf_document_message), group=doc_grp)
    app.add_handler(CallbackQueryHandler(on_ykpdf_callback, pattern=r"^ykpdf:"), group=cb_grp)
    app.add_handler(CommandHandler("uploadsyllabus", uploadsyllabus_command), group=cb_grp)
    print(f"✅ ELISHA Batch PDF Syllabus Uploader v2 registered (doc={doc_grp}, cb={cb_grp})", flush=True)


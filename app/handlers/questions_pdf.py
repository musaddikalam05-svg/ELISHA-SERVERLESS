from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import logging
import os
import time
from pathlib import Path
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from app.services.question_paper_pdf import create_question_pdf

log = logging.getLogger(__name__)
OWNER_ID = int(os.getenv("ELISHA_STUDY_PDF_OWNER_ID", os.getenv("OWNER_ID", "8949872235")))
MAX_QUESTIONS = int(os.getenv("ELISHA_QUESTIONS_MAX", "2000"))


def _authorized(update: Update) -> bool:
    user, chat = update.effective_user, update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type in {
        ChatType.PRIVATE, ChatType.GROUP, ChatType.SUPERGROUP
    })


def _bar(done: int, total: int, width: int = 12) -> tuple[str, int]:
    total = max(1, int(total))
    done = max(0, min(total, int(done)))
    pct = int(round((done / total) * 100))
    filled = int(round((done / total) * width))
    return ("█" * filled) + ("░" * (width - filled)), pct


async def questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message or not _authorized(update):
        return
    args = list(context.args or [])
    if len(args) < 2 or not args[0].isdigit():
        await message.reply_text(
            "📚 <b>ELISHA • MUSADDIK — QUESTION BANK PRO</b>\n\n"
            "Use: <code>/questions &lt;count&gt; &lt;chapter or topic&gt;</code>\n"
            "Examples:\n"
            "• <code>/questions 45 Ecosystem</code>\n"
            "• <code>/questions 200 Electrochemistry</code>\n"
            "• <code>/questions 1000 Human Physiology</code>\n\n"
            "Includes: 3 Difficulty Rounds (R2/R3/R4) • Framed Question &amp; Option Cards • "
            "Paginated Visual OMR Key • Detailed Solutions + Red Trap Alerts • Weak-Spot Finder.",
            parse_mode="HTML",
        )
        return

    count = int(args[0])
    topic = " ".join(args[1:]).strip()
    if not 5 <= count <= MAX_QUESTIONS:
        await message.reply_text(f"Question count 5–{MAX_QUESTIONS} questions.")
        return
    if len(topic) > 140:
        await message.reply_text("Please keep the topic within 140 characters.")
        return

    safe_topic = html.escape(topic)
    status = await message.reply_text(
        f"✨ <b>ELISHA • MUSADDIK — QUESTION BANK PRO</b>\n\n"
        f"📘 <b>Topic:</b> {safe_topic}\n"
        f"📝 <b>Target:</b> {count} Questions (R2 / R3 / R4)\n"
        f"📊 <code>[░░░░░░░░░░░░] 0%</code> (0/{count})\n"
        "⚡ Starting multi-provider AI engine (Groq ⇄ Gemini ⇄ CF)…",
        parse_mode="HTML",
    )

    last_edit_ts = 0.0
    last_reported_done = -1

    async def _on_progress(done: int, total: int, stage: str) -> None:
        nonlocal last_edit_ts, last_reported_done
        now = time.monotonic()
        if done != total and (now - last_edit_ts) < 3.5 and done == last_reported_done:
            return
        if done != total and (now - last_edit_ts) < 3.5:
            return
        last_edit_ts = now
        last_reported_done = done
        bar, pct = _bar(done, total)
        try:
            await status.edit_text(
                f"✨ <b>ELISHA • MUSADDIK — QUESTION BANK PRO</b>\n\n"
                f"📘 <b>Topic:</b> {safe_topic}\n"
                f"📊 <code>[{bar}] {pct}%</code> (<b>{done}/{total}</b>)\n"
                f"⚡ <i>{html.escape(stage)}</i>",
                parse_mode="HTML",
            )
        except Exception:
            pass

    path: Path | None = None
    try:
        path, data = await create_question_pdf(topic, count, progress_cb=_on_progress)
        cnts = data.get("counts") or {}
        actual_n = len(data.get("questions", []))
        size_mb = path.stat().st_size / (1024 * 1024)
        caption = (
            f"✨ <b>ELISHA • MUSADDIK — QUESTION BANK PRO</b>\n\n"
            f"📘 <b>{safe_topic}</b> ({html.escape(str(data.get('subject', 'NEET UG')))})\n"
            f"📝 <b>{actual_n} MCQs</b>  |  R2: {cnts.get('R2', 0)} • R3: {cnts.get('R3', 0)} • R4: {cnts.get('R4', 0)}\n"
            f"📑 Framed Q/Options • Paginated OMR Key • Solutions + Traps • Weak-Spot Finder ({size_mb:.1f} MB)"
        )
        chat = update.effective_chat
        thread_id = message.message_thread_id if (chat and getattr(chat, "is_forum", False)) else None
        try:
            with path.open("rb") as f:
                await message.reply_document(
                    document=f,
                    filename=path.name,
                    caption=caption[:1024],
                    parse_mode="HTML",
                    read_timeout=120,
                    write_timeout=120,
                )
        except Exception as send_exc:
            if "replied" not in str(send_exc).lower():
                raise
            send_kwargs = {
                "chat_id": chat.id,
                "filename": path.name,
                "caption": caption[:1024],
                "parse_mode": "HTML",
                "read_timeout": 120,
                "write_timeout": 120,
            }
            if thread_id:
                send_kwargs["message_thread_id"] = thread_id
            with path.open("rb") as f:
                await context.bot.send_document(document=f, **send_kwargs)
        try:
            await status.edit_text(
                f"✅ <b>Question Bank PDF Ready!</b>\n\n"
                f"📘 {safe_topic}\n"
                f"📝 <b>{actual_n}/{count} Questions</b> (R2: {cnts.get('R2', 0)} • R3: {cnts.get('R3', 0)} • R4: {cnts.get('R4', 0)})\n"
                f"📦 Size: {size_mb:.1f} MB • Paginated OMR + Solutions + Traps",
                parse_mode="HTML",
            )
        except Exception:
            pass
    except Exception as exc:
        log.exception("Question PDF generation failed for topic=%r count=%s", topic, count)
        err = str(exc)
        if "Missing API key" in err:
            note = "No AI API key configured. Check /aikeystatus."
        elif "429" in err:
            note = "AI rate limit reached across providers. Check /aikeystatus and retry."
        else:
            note = f"Failed to generate PDF ({html.escape(type(exc).__name__)}: {html.escape(err[:150])})."
        try:
            await status.edit_text(f"⚠️ <b>ELISHA • MUSADDIK</b>\n\n{note}", parse_mode="HTML")
        except Exception:
            try:
                await context.bot.send_message(chat_id=update.effective_chat.id, text=note)
            except Exception:
                pass
    finally:
        if path:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


def register_questions_pdf(application) -> None:
    from telegram.ext import CommandHandler
    application.add_handler(CommandHandler("questions", questions_command))


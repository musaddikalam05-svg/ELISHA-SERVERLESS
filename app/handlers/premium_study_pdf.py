"""Owner-only Telegram commands for ELISHA • MUSADDIK NEET Study Booklets."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import logging
import os
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from app.services.premium_study_pdf import create_pdf_async

log = logging.getLogger(__name__)
OWNER_ID = int(os.getenv("ELISHA_STUDY_PDF_OWNER_ID", os.getenv("OWNER_ID", "8949872235")))


def _authorized(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(
        user
        and chat
        and _elisha_is_owner(user.id)
        and chat.type in {ChatType.PRIVATE, ChatType.GROUP, ChatType.SUPERGROUP}
    )


async def _generate(update: Update, context: ContextTypes.DEFAULT_TYPE, kind: str) -> None:
    message = update.effective_message
    if not message or not _authorized(update):
        return

    topic = " ".join(context.args or []).strip()
    if not topic:
        command = "/formulasheet" if kind == "formulasheet" else "/shortnotes"
        await message.reply_text(
            f"📚 <b>ELISHA • MUSADDIK</b>\n\n"
            f"Use: <code>{command} chapter name</code>\n"
            f"Example: <code>{command} Electrochemistry</code>",
            parse_mode="HTML",
        )
        return

    if len(topic) > 140:
        await message.reply_text('Please keep the topic name concise (maximum 140 characters).')
        return

    kind_label = "Master Formula Sheet" if kind == "formulasheet" else "Complete Quick Notes Booklet"
    status = await message.reply_text(
        "✨ <b>ELISHA • MUSADDIK</b>\n\n"
        f"📘 <b>Topic:</b> {topic}\n"
        f"📄 <b>Type:</b> {kind_label}\n"
        "⚡ Multi-pass Groq engine se deep chapter booklet (Core Rules, Reactions, Formulas, Tables, Worked Examples, Exam Traps, NCERT Lines &amp; Practice MCQs) build ho raha hai…",
        parse_mode="HTML",
    )

    path = None
    try:
        path, data = await create_pdf_async(topic, kind)
        n_sec = len(data.get("sections") or [])
        n_q = sum(len(s.get("practice_mcqs") or []) for s in (data.get("sections") or []) if isinstance(s, dict)) + len(data.get("full_chapter_test") or [])
        caption = (
            "✨ <b>ELISHA • MUSADDIK</b>\n\n"
            f"📚 <b>{data.get('title', topic)}</b> ({data.get('subject', 'NEET UG')})\n"
            f"📄 {kind_label}\n"
            + (f"📑 {n_sec} Detailed Sections • {n_q} Practice MCQs + Answer Key &amp; Solutions" if kind == "shortnotes" else "🧮 Formulas + Short Derivations + Shortcuts")
        )
        with path.open("rb") as file_obj:
            await message.reply_document(document=file_obj, filename=path.name, caption=caption[:1024], parse_mode="HTML")
        await status.edit_text(
            f"✅ <b>ELISHA • MUSADDIK Booklet Ready!</b>\n\n📘 {data.get('title', topic)}\n📑 Clean editorial layout • Zero center watermark.",
            parse_mode="HTML",
        )
    except Exception as exc:
        log.exception("Premium study PDF generation failed (topic=%r, kind=%s)", topic, kind)
        safe_message = str(exc)
        if "key" in safe_message.lower() and "missing" in safe_message.lower():
            user_error = 'No Groq API key available. Check /addgroqkey or app/data/api_keys.json.'
        elif "HTTP 401" in safe_message or "HTTP 403" in safe_message:
            user_error = 'Groq rejected the API key. Please verify your Groq keys.'
        elif "HTTP 429" in safe_message:
            user_error = 'Groq rate limit reached. Please retry shortly.'
        else:
            user_error = f"PDF generation could not be completed ({type(exc).__name__}). Please check the logs and retry."
        try:
            await status.edit_text(f"⚠️ <b>ELISHA • MUSADDIK</b>\n\n{user_error}", parse_mode="HTML")
        except Exception:
            await message.reply_text(f"⚠️ {user_error}")
    finally:
        if path:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


async def formulasheet_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _generate(update, context, "formulasheet")


async def shortnotes_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _generate(update, context, "shortnotes")

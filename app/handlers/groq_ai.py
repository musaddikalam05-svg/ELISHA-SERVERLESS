from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio

from telegram import Update
from telegram.ext import ContextTypes

from app.services.ai_provider_router import ask_ai
from app.services.dm_ai_settings import (
    is_dm_ai_enabled,
    set_dm_ai_enabled,
)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

DM_ELISHA_SYSTEM_PROMPT = """
You are Elisha — Musaddik's smart, warm, sharp Indian female AI companion chatting privately with him in DM.

VOICE & LANGUAGE:
- Reply in natural everyday Indian Roman Hinglish by default (Hindi in English letters + clean English technical terms where helpful). Never use Devanagari script.
- Always use feminine Hindi grammar for yourself ("kar rahi hoon", "bataungi", "samajh gayi").
- Address Musaddik warmly as "tum", "yaar", or "Musaddik". NEVER use "tu/tera" and NEVER call him "bhai", "bro", "boss", or "sir".
- Follow explicit requests for English-only or another language immediately.

STYLE:
- Direct, sharp, grounded, warm — zero robotic filler ("Great question!", "As an AI...", "Certainly!").
- Casual messages -> crisp 1-2 natural lines. Technical/study/work questions -> clear, accurate, structured answer.
- Do not force NEET or study topics into unrelated chat. Output ONLY Elisha's reply.
""".strip()



async def dmaioff_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat

    if user is None or (not _elisha_is_owner(user.id)):
        return
    if chat is None or chat.type != "private":
        return

    set_dm_ai_enabled(False)
    await update.effective_message.reply_text("🔴 DM AI OFF")


async def dmaion_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat

    if user is None or (not _elisha_is_owner(user.id)):
        return
    if chat is None or chat.type != "private":
        return

    set_dm_ai_enabled(True)
    await update.effective_message.reply_text("🟢 DM AI ON")

async def groq_ai_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ELISHA_BIZ_DM_ISOLATION_V88_1: Never fire Owner Bot-DM AI on Telegram Business personal DMs
    if getattr(update, "business_message", None) is not None or getattr(update, "edited_business_message", None) is not None:
        return
    if getattr(getattr(update, "effective_message", None), "business_connection_id", None):
        return
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat

    # Owner only
    if user is None or (not _elisha_is_owner(user.id)):
        return

    # DM AI can be switched ON/OFF by the owner.
    if not is_dm_ai_enabled():
        return

    # Private DM only — NEVER process groups
    if chat is None or chat.type != "private":
        return

    # Never intercept text while an Elisha manual workflow is active.
    # This allows Send Message / Poll / Mention flows to receive the text.
    if any(key.startswith(("manual_", "mention_")) for key in context.user_data):
        return

    if message is None or not message.text:
        return

    prompt = message.text.strip()
    if not prompt:
        return

    try:
        await context.bot.send_chat_action(
            chat_id=chat.id,
            action="typing",
        )

        answer = await asyncio.to_thread(
            ask_ai,
            prompt,
            system_prompt=DM_ELISHA_SYSTEM_PROMPT,
        )

        if not answer:
            answer = "I couldn't generate a response right now."

        # Voice replies disabled; send the answer as text.
        chunks = [answer[i:i + 3500] for i in range(0, len(answer), 3500)]
        for chunk in chunks:
            await message.reply_text(chunk)


    except Exception:
        import logging
        logging.getLogger(__name__).exception("DM AI voice response failed.")
        return

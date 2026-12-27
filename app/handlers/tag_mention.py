"""
ELISHA TAG MENTION — owner-controlled AI replies when Musaddik is mentioned.
Toggle privately with /tagmention on|off|status.
"""
from __future__ import annotations

import os
import asyncio
import html
import json
import logging
import re
import unicodedata
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import MessageEntityType
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.handlers.api_keys import OWNER_ID
from app.services.ai_provider_router import ask_ai

logger = logging.getLogger(__name__)

OWNER_TELEGRAM_ID = int(OWNER_ID)
SETTINGS_PATH = Path(__file__).resolve().parents[2] / "data" / "tag_mention_settings.json"
TARGET_NAME = "musaddik"
TARGET_USER_ID = OWNER_TELEGRAM_ID
MAX_MATCH_SPAN = 25


def _read_enabled() -> bool:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return bool(data.get("enabled", False)) if isinstance(data, dict) else False
    except (OSError, ValueError, TypeError):
        return False


def _write_enabled(enabled: bool) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"enabled": bool(enabled)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(SETTINGS_PATH)


def _letters(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "").casefold()
    return "".join(ch for ch in value if ch.isalpha())


def _bounded_subsequence_match(text: str, target: str = TARGET_NAME) -> bool:
    """
    Match common spellings and target letters split across a short phrase.
    Example: 'Mu aaj saddik' -> 'muaajsaddik'. A bounded span reduces false hits.
    """
    source = _letters(text)
    if not source:
        return False

    variants = (target, "musaddika", "mussaddik", "mussadik", "musadik")
    for variant in dict.fromkeys(variants):
        needle = _letters(variant)
        if needle and needle in source:
            return True

        starts = [i for i, ch in enumerate(source) if needle and ch == needle[0]]
        for start in starts:
            pos = start
            for wanted in needle[1:]:
                next_pos = source.find(
                    wanted, pos + 1, min(len(source), start + MAX_MATCH_SPAN)
                )
                if next_pos < 0:
                    break
                pos = next_pos
            else:
                if pos - start + 1 <= MAX_MATCH_SPAN:
                    return True
    return False


def _message_mentions_owner(message) -> bool:
    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    if _bounded_subsequence_match(text):
        return True

    # A real Telegram text_mention carries the target user's numeric ID.
    entities = list(getattr(message, "entities", None) or [])
    entities += list(getattr(message, "caption_entities", None) or [])
    for entity in entities:
        if entity.type == MessageEntityType.TEXT_MENTION:
            mentioned = getattr(entity, "user", None)
            if mentioned and int(mentioned.id) == TARGET_USER_ID:
                return True
        elif entity.type == MessageEntityType.MENTION:
            # Username mentions are detected when the visible handle includes the name.
            fragment = text[entity.offset:entity.offset + entity.length]
            if _bounded_subsequence_match(fragment):
                return True
    return False



class OwnerMentionFilter(filters.MessageFilter):
    """Match only messages that mention or tag the owner."""

    def filter(self, message):
        return _message_mentions_owner(message)


def _display_name(user) -> str:
    if not user:
        return "Someone"
    name = (getattr(user, "full_name", None) or "").strip()
    return name[:80] if name else "Someone"


async def tagmention_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if not message or not user or update.effective_chat.type != "private":
        return
    if int(user.id) != OWNER_TELEGRAM_ID:
        await message.reply_text("This command is available only to the bot owner.")
        return

    action = (context.args[0].strip().lower() if context.args else "status")
    if action in {"on", "enable", "enabled"}:
        _write_enabled(True)
        await message.reply_text(
            "✨ TAG MENTION AI is ON.\n"
            "I'll reply when a group message mentions Musaddik or tags your Telegram account."
        )
    elif action in {"off", "disable", "disabled"}:
        _write_enabled(False)
        await message.reply_text("🤫 TAG MENTION AI is OFF.")
    elif action in {"status", ""}:
        state = "ON ✅" if _read_enabled() else "OFF 🤫"
        await message.reply_text(f"TAG MENTION AI: {state}\nUse /tagmention on or /tagmention off.")
    else:
        await message.reply_text("Use /tagmention on, /tagmention off, or /tagmention status.")


async def tag_mention_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    sender = update.effective_user
    if not message or not chat or chat.type not in {"group", "supergroup"}:
        return
    if not _read_enabled() or not sender or sender.is_bot:
        return
    if int(sender.id) == OWNER_TELEGRAM_ID:
        return
    if not _message_mentions_owner(message):
        return

    # Per-update guard prevents duplicate replies if multiple handlers see the update.
    seen = context.bot_data.setdefault("_tag_mention_seen", set())
    key = (chat.id, message.message_id)
    if key in seen:
        return
    seen.add(key)
    if len(seen) > 3000:
        seen.clear()
        seen.add(key)

    original = (message.text or message.caption or "").strip()
    mentioner = _display_name(sender)

    await _notify_owner(message, context, mentioner, original)

    prompt = (
        f"A group member named {mentioner!r} has mentioned Musaddik. "
        "Write a polite and professional English response. "
        "Inform them that Musaddik is currently offline for a few days. "
        "Invite them to leave their message here for him. "
        "Keep the response between 20 and 30 words. "
        "Use natural, fluent and grammatically correct English. "
        "Maintain a warm, respectful and professional tone. "
        "Use tasteful emojis sparingly. "
        "Use a short quoted phrase naturally where appropriate. "
        "Avoid dramatic language, excessive metaphors, fancy vocabulary "
        "and unnecessary greetings. "
        "Never invent his return date or reason for being offline. "
        "Return only the final message."
    )

    system_prompt = (
        "You are Elisha, a professional and friendly Telegram group assistant. "
        "Communicate clearly, politely and naturally. "
        "Always use professional English for these notifications. "
        "Keep every reply between 20 and 30 words. "
        "Inform members that Musaddik is temporarily offline for a few days. "
        "Invite them to leave a message for him. "
        "Use emojis sparingly and maintain a clean writing style. "
        "Never invent personal information, reasons or return dates. "
        "Avoid dramatic poetry, exaggerated expressions and repetitive wording."
    )

    try:
        response = await asyncio.to_thread(
            ask_ai,
            prompt,
            None,
            system_prompt=system_prompt,
            max_completion_tokens=220,
        )
        response = (response or "").strip()
        if not response:
            return
        response = response[:1000]
        await message.reply_text(response, disable_web_page_preview=True)
    except Exception:
        logger.exception("TAG MENTION AI response failed for chat %s", chat.id)




async def _notify_owner(message, context, mentioner, original):
    """Send owner a quoted notification with Delete and Reply actions."""
    chat = message.chat

    if chat.username:
        message_url = (
            f"https://t.me/{chat.username}/{message.message_id}"
        )
    elif chat.type == "supergroup":
        internal_id = str(chat.id)
        if internal_id.startswith("-100"):
            internal_id = internal_id[4:]
        message_url = (
            f"https://t.me/c/{internal_id}/{message.message_id}"
        )
    else:
        message_url = None

    buttons = [
        InlineKeyboardButton(
            "🗑 Delete",
            callback_data=f"tm:delete:{message.chat_id}:{message.message_id}",
        ),
        InlineKeyboardButton(
            "↩️ Reply",
            callback_data=f"tm:reply:{message.chat_id}:{message.message_id}",
        ),
    ]

    if message_url:
        buttons.append(
            InlineKeyboardButton("↗ Open Message", url=message_url)
        )

    keyboard = InlineKeyboardMarkup([buttons])

    quote = html.escape((original or "[No text]")[:2500])
    group_name = html.escape(message.chat.title or "Telegram Group")

    notification = (
        "🔔 <b>Musaddik was mentioned</b>\n\n"
        f"👤 <b>Member:</b> {html.escape(mentioner)}\n"
        f"👥 <b>Group:</b> {group_name}\n\n"
        "<b>Original message:</b>\n"
        f"<blockquote>{quote}</blockquote>"
    )

    try:
        await context.bot.send_message(
            chat_id=OWNER_TELEGRAM_ID,
            text=notification,
            parse_mode="HTML",
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
    except Exception:
        logger.exception("TAG MENTION OWNER DM failed")


async def tag_mention_callback(update, context):
    query = update.callback_query
    if not query:
        return

    if not query.from_user or int(query.from_user.id) != OWNER_TELEGRAM_ID:
        await query.answer("Owner only.", show_alert=True)
        return

    parts = (query.data or "").split(":")
    if len(parts) != 4 or parts[0] != "tm":
        await query.answer("Invalid action.", show_alert=True)
        return

    action = parts[1]
    try:
        chat_id = int(parts[2])
        message_id = int(parts[3])
    except ValueError:
        await query.answer("Invalid message reference.", show_alert=True)
        return

    if action == "delete":
        await query.answer("Deleting original message...")
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message_id,
            )
            await query.edit_message_text(
                "🗑 <b>Original group message deleted.</b>",
                parse_mode="HTML",
            )
        except Exception:
            logger.exception("TAG MENTION DELETE failed")
            await query.answer(
                "Could not delete. Check bot admin permissions.",
                show_alert=True,
            )
        return

    if action == "reply":
        context.user_data["tag_mention_pending_reply"] = {
            "chat_id": chat_id,
            "message_id": message_id,
        }
        await query.answer("Reply mode enabled.")
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass

        await context.bot.send_message(
            chat_id=OWNER_TELEGRAM_ID,
            text=(
                "↩️ <b>Reply mode enabled.</b>\n"
                "Send your reply here. Elisha will post it "
                "as a reply to the original group message.\n\n"
                "Cancel with /cancelreply."
            ),
            parse_mode="HTML",
        )


async def tag_mention_owner_reply(update, context):
    message = update.effective_message
    user = update.effective_user

    if not message or not user or int(user.id) != OWNER_TELEGRAM_ID:
        return

    target = context.user_data.get("tag_mention_pending_reply")
    if not target:
        return

    text = (message.text or message.caption or "").strip()
    if not text:
        await message.reply_text("Please send a text reply, or use /cancelreply.")
        return

    try:
        await context.bot.send_message(
            chat_id=target["chat_id"],
            text=text,
            reply_to_message_id=target["message_id"],
            allow_sending_without_reply=False,
        )
        context.user_data.pop("tag_mention_pending_reply", None)
        await message.reply_text("✅ Your reply was sent to the group.")
    except Exception:
        logger.exception("TAG MENTION OWNER REPLY failed")
        await message.reply_text(
            "❌ Reply could not be sent. The original message may be unavailable, "
            "or the bot may have lost group access. Your reply mode is still active."
        )


async def tag_mention_cancel_reply(update, context):
    context.user_data.pop("tag_mention_pending_reply", None)
    await update.effective_message.reply_text("Reply mode cancelled.")


def register_tag_mention_handlers(application):
    """Register owner controls, mention detection and DM actions."""
    application.add_handler(
        CommandHandler(
            "tagmention",
            tagmention_command,
            filters=filters.ChatType.PRIVATE,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            tag_mention_callback,
            pattern=r"^tm:(?:delete|reply):-?\d+:\d+$",
        ),
        group=-95,
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & (filters.TEXT | filters.CAPTION)
            & ~filters.COMMAND
            & OwnerMentionFilter(),
            tag_mention_message,
        ),
        group=-96,
    )

    owner_private = filters.ChatType.PRIVATE & filters.User(
        user_id=OWNER_TELEGRAM_ID
    )

    application.add_handler(
        CommandHandler(
            "cancelreply",
            tag_mention_cancel_reply,
            filters=owner_private,
        ),
        group=999,
    )

    application.add_handler(
        MessageHandler(
            owner_private
            & (filters.TEXT | filters.CAPTION)
            & ~filters.COMMAND,
            tag_mention_owner_reply,
        ),
        group=1000,
    )


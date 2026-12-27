"""Owner-only TOTAL SILENCE group commands."""

import logging

from telegram import Update
from telegram.ext import ContextTypes, ApplicationHandlerStop

from app.handlers.total_silence import (
    _OWNER_IDS,
    refresh_total_silence_cache,
)
from app.services.total_silence_service import set_total_silence_state

logger = logging.getLogger(__name__)


async def handle_total_silence_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or chat.type not in ("group", "supergroup"):
        return

    # Anonymous sender identity cannot be securely verified.
    if message.sender_chat is not None or user is None:
        return

    raw = (message.text or "").strip()
    lowered = raw.lower()

    enabled = None

    # Slash commands, including /mutegroup@BotUsername.
    command = lowered.split(maxsplit=1)[0] if lowered else ""
    command = command.split("@", 1)[0]

    if command == "/mutegroup" and len(lowered.split()) == 1:
        enabled = True
    elif command == "/unmutegroup" and len(lowered.split()) == 1:
        enabled = False
    elif lowered == "elisha mute all":
        enabled = True
    elif lowered == "elisha unmute all":
        enabled = False
    else:
        return

    # Bot owners can control any group.
    authorized = int(user.id) in _OWNER_IDS

    # Otherwise, only the actual group creator is allowed.
    if not authorized:
        try:
            member = await context.bot.get_chat_member(
                chat_id=chat.id,
                user_id=user.id,
            )
            authorized = member.status == "creator"
        except Exception:
            return

    # Unauthorized admins and members: silently delete their command.
    if not authorized:
        try:
            await context.bot.delete_message(
                chat_id=chat.id,
                message_id=message.message_id,
            )
        except Exception:
            logger.exception(
                "TOTAL_SILENCE_UNAUTHORIZED_COMMAND_DELETE_FAILED chat=%s",
                chat.id,
            )
        raise ApplicationHandlerStop

    try:
        await set_total_silence_state(chat.id, enabled)
        await refresh_total_silence_cache(context.bot)
        # ELISHA_TS_NOTIFY_SYNC_V3
        from app.services.owner_mod_sync import should_send_group_notification as _ts_should_notify
        if not _ts_should_notify(chat.id, "ts"):
            try:
                await context.bot.set_message_reaction(chat_id=chat.id, message_id=message.message_id, reaction="✅")
            except Exception:
                pass
            raise ApplicationHandlerStop

        if enabled:
            announcement = (
                "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
                "🤐 <b>TOTAL SILENCE</b> 🤐\n"
                "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ The chat is now silent. ❞</blockquote>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                "📍 <b>Scope</b>\n"
                "Applies across every topic.\n\n"
                "🧹 Messages from non-exempt members will be removed.\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
        else:
            announcement = (
                "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
                "🔊 <b>CHAT REOPENED</b> 🔊\n"
                "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴄʜᴀᴛ ʀᴇꜱᴛᴏʀᴇᴅ\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ The silence is over. ❞</blockquote>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                "💬 <b>Chat Restored</b>\n"
                "Everyone can chat again!\n\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )

        _ts_slot = "total_silence_on" if enabled else "total_silence_off"
        _ts_kb = None
        try:
            from app.services.easy_buttons_pro import build_easy_buttons_markup, get_slot_custom_text
            announcement = get_slot_custom_text(
                _ts_slot,
                chat_id=chat.id,
                default_text=announcement,
                vars_map={"group_name": getattr(chat, "title", "") or "Group"},
            )
            _ts_kb = build_easy_buttons_markup(_ts_slot, chat_id=chat.id, is_group=True)
        except Exception:
            _ts_kb = None

        sent = await context.bot.send_message(
            chat_id=chat.id,
            text=announcement,
            parse_mode="HTML",
            reply_markup=_ts_kb,
        )
        try:
            from app.services.easy_buttons_pro import capture_live_group_card
            capture_live_group_card(_ts_slot, chat_id=chat.id, text=announcement, sent_message=sent, reply_markup=_ts_kb)
        except Exception:
            pass

        if enabled:
            try:
                await context.bot.pin_chat_message(
                    chat_id=chat.id,
                    message_id=sent.message_id,
                    disable_notification=True,
                )
            except Exception:
                logger.exception(
                    "TOTAL_SILENCE_COMMAND_PIN_FAILED chat=%s",
                    chat.id,
                )

        logger.info(
            "TOTAL_SILENCE_COMMAND_UPDATED chat=%s enabled=%s by=%s",
            chat.id, enabled, user.id,
        )
    except Exception:
        logger.exception(
            "TOTAL_SILENCE_COMMAND_FAILED chat=%s",
            chat.id,
        )
    raise ApplicationHandlerStop

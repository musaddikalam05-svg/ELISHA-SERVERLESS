from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from telegram import Update
from telegram.ext import ContextTypes

OWNER_ID = 8949872235


async def _is_admin(bot, chat_id: int, user_id: int) -> bool:
    if _elisha_is_owner(user_id):
        return True

    member = await bot.get_chat_member(
        chat_id=chat_id,
        user_id=user_id,
    )
    return member.status in ("administrator", "creator")


async def handle_group_pin_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if message is None or chat is None or user is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    text = (message.text or "").strip().lower()

    if text not in ("elisha pin", "elisha unpin"):
        return

    if not await _is_admin(context.bot, chat.id, user.id):
        await message.reply_text(
            "⛔ Only group admins can use this command."
        )
        return

    if message.reply_to_message is None:
        await message.reply_text(
            "📌 Please reply to the message you want to pin/unpin."
        )
        return

    target = message.reply_to_message

    try:
        if text == "elisha pin":
            await context.bot.pin_chat_message(
                chat_id=chat.id,
                message_id=target.message_id,
                disable_notification=True,
            )

        else:
            await context.bot.unpin_chat_message(
                chat_id=chat.id,
                message_id=target.message_id,
            )

    except Exception as exc:
        print(f"⚠️ Pin/unpin failed in {chat.id}: {exc}")
        await message.reply_text(
            "🙂‍↔️ I couldn't pin/unpin that message.\n"
            "Please make sure I have permission to manage/pin messages."
        )

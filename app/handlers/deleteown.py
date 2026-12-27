from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import re
from urllib.parse import urlparse

from telegram import Update
from telegram.ext import (
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.handlers.api_keys import OWNER_ID


def _parse_message_link(text: str):
    """Return (chat_id, message_id) for supported Telegram links."""
    match = re.search(r"https?://t\.me/[^\s<>]+", text or "")
    if not match:
        return None

    url = match.group(0).rstrip(".,!?)]}")
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]

    if not parts:
        return None

    # Private-channel links:
    # t.me/c/<internal_chat_id>/<message_id>
    # t.me/c/<internal_chat_id>/<topic_id>/<message_id>
    if parts[0] == "c":
        if len(parts) not in (3, 4):
            return None
        internal_id = parts[1]
        if not internal_id.isdigit() or not parts[-1].isdigit():
            return None
        return int("-100" + internal_id), int(parts[-1])

    # Public links:
    # t.me/<username>/<message_id>
    # t.me/<username>/<topic_id>/<message_id>
    username = parts[0]
    if username.startswith("+") or username == "joinchat":
        return None

    if len(parts) not in (2, 3):
        return None

    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,}", username):
        return None

    if not parts[-1].isdigit():
        return None

    return "@" + username, int(parts[-1])


async def deleteown_start(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)) or chat.type != "private":
        return

    context.user_data["deleteown_waiting_for_link"] = True
    await message.reply_text(
        "🗑️ DELETE OWN MESSAGE\n\n"
        "Now send the Telegram message link.\n"
        "Send /canceldeleteown to cancel."
    )


async def deleteown_cancel(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)) or chat.type != "private":
        return

    context.user_data.pop("deleteown_waiting_for_link", None)
    await message.reply_text("Deletion request cancelled.")


async def deleteown_link(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)) or chat.type != "private":
        return

    if not context.user_data.get("deleteown_waiting_for_link"):
        return

    link = message.text or ""
    target = _parse_message_link(link)

    if not target:
        await message.reply_text(
            '⚠️ Valid Telegram message link not found.\n'
            "Send a public link or t.me/c/... link, "
            "or cancel with /canceldeleteown."
        )
        return

    chat_id, message_id = target
    context.user_data.pop("deleteown_waiting_for_link", None)

    try:
        await context.bot.delete_message(
            chat_id=chat_id,
            message_id=message_id,
        )
    except Exception as exc:
        print(
            "DELETEOWN_FAILED "
            f"owner={user.id} chat={chat_id} "
            f"message={message_id} error={exc}"
        )
        await message.reply_text(
            "❌ Could not delete the Telegram message.\n"
            'verify the link, ensure the bot is in that chat, '
            "and has delete permission."
        )
        return

    await message.reply_text(
        f"✅ Message delete ho gaya.\n"
        f"Chat: {chat_id}\nMessage ID: {message_id}"
    )


def register_deleteown_handlers(application):
    application.add_handler(
        CommandHandler(
            "deleteown",
            deleteown_start,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CommandHandler(
            "canceldeleteown",
            deleteown_cancel,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.TEXT
            & ~filters.COMMAND,
            deleteown_link,
        ),
        group=10,
    )

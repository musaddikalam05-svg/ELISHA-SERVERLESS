from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import re
from telegram import Update, MessageEntity
from telegram.ext import CommandHandler, ContextTypes, filters
from app.utils.telegram import user_mention

OWNER_ID = 8949872235


def _utf16_index(text: str, offset: int) -> int:
    used = 0
    for index, char in enumerate(text):
        if used >= offset:
            return index
        used += len(char.encode("utf-16-le")) // 2
    return len(text)


async def numbered_tag_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user is None or (not _elisha_is_owner(update.effective_user.id)):
        return

    msg = update.effective_message
    chat = update.effective_chat
    if msg is None or chat is None or not msg.text:
        return

    match = re.match(
        r"^/tag([1-9][0-9]{0,2})(?:@\w+)?(?:\s|$)",
        msg.text,
    )
    if not match:
        return

    count = int(match.group(1))
    if count > 100:
        await msg.reply_text("Maximum allowed: /tag100")
        return

    args_text = msg.text[match.end():].strip()
    target_user = None

    # Clickable Telegram user mention.
    entities = sorted(
        (
            e for e in (msg.entities or [])
            if e.type == MessageEntity.TEXT_MENTION
            and (not _elisha_is_owner(e.user.id))
            and e.offset >= match.end()
        ),
        key=lambda e: e.offset,
    )

    if entities:
        entity = entities[0]
        start = _utf16_index(msg.text, entity.offset)
        end = _utf16_index(msg.text, entity.offset + entity.length)
        target_user = entity.user
        args_text = (
            msg.text[match.end():start] + msg.text[end:]
        ).strip()

    # Reply target works even when custom text follows the command.
    if target_user is None and msg.reply_to_message:
        replied = msg.reply_to_message
        if replied.from_user and (not _elisha_is_owner(replied.from_user.id)):
            target_user = replied.from_user

    # Numeric user ID.
    if target_user is None and args_text:
        first, separator, rest = args_text.partition(" ")

        if first.isdigit():
            try:
                member = await context.bot.get_chat_member(
                    chat_id=chat.id,
                    user_id=int(first),
                )
                target_user = member.user
                args_text = rest.strip() if separator else ""
            except Exception as exc:
                print(f"[numbered_tag] User ID lookup failed: {exc}")
                await msg.reply_text(
                    "User ID lookup failed. Check the ID and bot permissions."
                )
                return

        elif first.startswith("@"):
            await msg.reply_text(
                "Username-only lookup is unavailable. Reply to the user's "
                "message, use a clickable user mention, or provide their ID."
            )
            return

        else:
            await msg.reply_text(
                "Usage: /tag5 USER_ID [text]\n"
                "Or reply to a user's message with /tag5 [text], "
                "or use a clickable user mention."
            )
            return

    if target_user is None:
        await msg.reply_text(
            "User not identified. Provide a user ID, reply to their "
            "message, or use a clickable user mention."
        )
        return

    custom_text = args_text.strip() or "Tag"
    mention = user_mention(target_user.id, target_user.full_name)

    if len(mention) + len(custom_text) + 20 > 4000:
        await msg.reply_text("Message too long; shorten your text.")
        return

    for i in range(1, count + 1):
        await context.bot.send_message(
            chat_id=chat.id,
            message_thread_id=msg.message_thread_id,
            text=f"{i}. {mention} {custom_text}",
            parse_mode="HTML",
        )


def register_numbered_tag_handlers(application):
    for count in range(1, 101):
        application.add_handler(
            CommandHandler(
                f"tag{count}",
                numbered_tag_command,
                filters=filters.ChatType.GROUPS,
            )
        )

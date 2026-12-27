from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from telegram import Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.group_service import GroupService


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


async def setliveleaderboard_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)):
        return

    if chat.type not in {"group", "supergroup"}:
        await message.reply_text(
            "🙂‍↔️ /setliveleaderboard can only be used inside a group."
        )
        return

    # General topic has no message_thread_id.
    # 0 is used as the database sentinel for General.
    thread_id = message.message_thread_id
    saved_thread_id = 0 if thread_id is None else thread_id

    location_text = (
        "General"
        if thread_id is None
        else f"Forum Topic (ID: {thread_id})"
    )

    async with SessionLocal() as session:
        service = GroupService(session)

        group = await service.register_group(
            group_id=chat.id,
            title=chat.title or "Telegram Group",
            chat_type=chat.type,
        )

        group.live_leaderboard_thread_id = saved_thread_id

        await session.commit()

    await message.reply_text(
        "✅ Live Leaderboard destination saved!\n\n"
        f"📚 Group: {chat.title}\n"
        f"📍 Location: {location_text}\n\n"
        "🏆 Live leaderboard will appear here."
    )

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

async def setquiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)):
        return

    if chat.type not in {"group", "supergroup"}:
        await message.reply_text(
            "🙂‍↔️ /setquiz can only be used inside a group topic."
        )
        return

    thread_id = message.message_thread_id


    async with SessionLocal() as session:
        service = GroupService(session)

        group = await service.register_group(
            group_id=chat.id,
            title=chat.title or "Telegram Group",
            chat_type=chat.type,
        )

        group.quiz_thread_id = thread_id
        await session.commit()

    # ELISHA_SETQUIZ_TOPIC_AND_LIVE_SYNC_V4
    try:
        from app.services.autoquiz_daily import sync_setquiz_topic_for_group
        await sync_setquiz_topic_for_group(chat.id, thread_id)
    except Exception:
        pass

    if thread_id is not None:
        reply = (
            "✅ Quiz topic saved!\n\n"
            f"📚 Group: {chat.title}\n"
            f"🧵 Topic ID: {thread_id}\n\n"
            "All new quizzes for this group will run in this topic.\n\n"
            "🏆 Live Leaderboard: use /setliveleaderboard in the topic where you want it."
        )
    else:
        reply = (
            "✅ General group quiz mode saved!\n\n"
            f"📚 Group: {chat.title}\n\n"
            "New quizzes will run in the normal group chat.\n\n"
            "🏆 Live Leaderboard: use /setliveleaderboard in the topic where you want it."
        )

    await message.reply_text(reply)

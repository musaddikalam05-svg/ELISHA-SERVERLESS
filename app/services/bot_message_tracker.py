from telegram import Message
from app.db.session import SessionLocal
from app.repositories.bot_message_repository import BotMessageRepository


async def track_bot_message(message: Message):
    """Persist a bot-sent group message so the owner can delete it later."""
    if message is None or message.chat is None:
        return None

    if message.chat.type not in ("group", "supergroup"):
        return None

    text = message.text or message.caption or ""

    async with SessionLocal() as session:
        repo = BotMessageRepository(session)
        record = await repo.create(
            chat_id=message.chat.id,
            message_id=message.message_id,
            chat_title=message.chat.title or str(message.chat.id),
            text=text[:4000],
        )
        await session.commit()
        return record


async def tracked_send_message(bot, *args, **kwargs):
    """Send a message and automatically track group messages."""
    message = await bot.send_message(*args, **kwargs)
    try:
        await track_bot_message(message)
    except Exception as exc:
        print(f"⚠️ Bot message tracking failed: {exc}")
    return message

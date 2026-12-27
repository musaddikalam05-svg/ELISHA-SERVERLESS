from sqlalchemy import select
from app.models.bot_message import BotMessage


class BotMessageRepository:
    def __init__(self, session):
        self.session = session

    async def create(
        self,
        chat_id: int,
        message_id: int,
        chat_title: str,
        text: str = "",
    ):
        # Tracking must be idempotent: the same Telegram message
        # may be observed more than once.
        result = await self.session.execute(
            select(BotMessage).where(
                BotMessage.chat_id == chat_id,
                BotMessage.message_id == message_id,
            )
        )
        existing = result.scalar_one_or_none()

        if existing is not None:
            return existing

        message = BotMessage(
            chat_id=chat_id,
            message_id=message_id,
            chat_title=chat_title,
            text=text or "",
        )
        self.session.add(message)
        await self.session.flush()
        return message

    async def get_by_chat(self, chat_id: int, limit: int = 20):
        result = await self.session.execute(
            select(BotMessage)
            .where(BotMessage.chat_id == chat_id)
            .order_by(BotMessage.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_id(self, message_db_id: int):
        result = await self.session.execute(
            select(BotMessage).where(BotMessage.id == message_db_id)
        )
        return result.scalar_one_or_none()

    async def delete_record(self, message_db_id: int):
        message = await self.get_by_id(message_db_id)
        if message is not None:
            await self.session.delete(message)
            await self.session.flush()
        return message

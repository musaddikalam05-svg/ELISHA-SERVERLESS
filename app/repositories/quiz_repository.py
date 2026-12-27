from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quiz import Quiz


class QuizRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        title: str,
        description: str | None = None,
        subject: str | None = None,
        target_chat_id: int | None = None,
        target_thread_id: int | None = None,
    ) -> Quiz:
        quiz = Quiz(
            title=title,
            description=description,
            subject=subject,
            target_chat_id=target_chat_id,
            target_thread_id=target_thread_id,
        )

        self.session.add(quiz)
        await self.session.flush()

        return quiz

    async def get_by_id(self, quiz_id: int) -> Quiz | None:
        result = await self.session.execute(
            select(Quiz).where(Quiz.id == quiz_id)
        )
        return result.scalar_one_or_none()

    async def list_all(self) -> list[Quiz]:
        result = await self.session.execute(
            select(Quiz).order_by(Quiz.id.desc())
        )
        return list(result.scalars().all())

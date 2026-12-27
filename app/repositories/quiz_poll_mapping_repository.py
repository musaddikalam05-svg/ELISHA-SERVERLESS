from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quiz_poll_mapping import QuizPollMapping


class QuizPollMappingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        quiz_run_id: int,
        question_id: int,
        poll_id: str,
    ) -> QuizPollMapping:
        mapping = QuizPollMapping(
            quiz_run_id=quiz_run_id,
            question_id=question_id,
            poll_id=poll_id,
        )

        self.session.add(mapping)
        await self.session.flush()

        return mapping

    async def get_by_poll_id(
        self,
        poll_id: str,
    ) -> QuizPollMapping | None:
        result = await self.session.execute(
            select(QuizPollMapping).where(
                QuizPollMapping.poll_id == poll_id
            )
        )

        return result.scalar_one_or_none()

    async def get_by_run_and_question(
        self,
        quiz_run_id: int,
        question_id: int,
    ) -> QuizPollMapping | None:
        result = await self.session.execute(
            select(QuizPollMapping).where(
                QuizPollMapping.quiz_run_id == quiz_run_id,
                QuizPollMapping.question_id == question_id,
            )
        )

        return result.scalar_one_or_none()

    async def list_by_run(
        self,
        quiz_run_id: int,
    ) -> list[QuizPollMapping]:
        result = await self.session.execute(
            select(QuizPollMapping)
            .where(QuizPollMapping.quiz_run_id == quiz_run_id)
            .order_by(QuizPollMapping.id.asc())
        )

        return list(result.scalars().all())

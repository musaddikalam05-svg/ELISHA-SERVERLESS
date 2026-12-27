from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quiz_run import QuizRun


class QuizRunRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        quiz_id: int,
        scheduled_at: datetime | None = None,
        seconds_per_question: int = 60,
        status: str = "scheduled",
        subject: str | None = None,
        target_chat_id: int | None = None,
        target_thread_id: int | None = None,
    ) -> QuizRun:
        quiz_run = QuizRun(
            quiz_id=quiz_id,
            status=status,
            scheduled_at=scheduled_at,
            seconds_per_question=seconds_per_question,
            subject=subject,
            target_chat_id=target_chat_id,
            target_thread_id=target_thread_id,
        )

        self.session.add(quiz_run)
        await self.session.flush()

        return quiz_run

    async def get_by_id(
        self,
        run_id: int,
    ) -> QuizRun | None:
        result = await self.session.execute(
            select(QuizRun).where(QuizRun.id == run_id)
        )
        return result.scalar_one_or_none()

    async def list_by_quiz(
        self,
        quiz_id: int,
    ) -> list[QuizRun]:
        result = await self.session.execute(
            select(QuizRun)
            .where(QuizRun.quiz_id == quiz_id)
            .order_by(QuizRun.id.desc())
        )
        return list(result.scalars().all())

    async def claim_scheduled(
        self,
        run_id: int,
        started_at: datetime,
    ) -> QuizRun | None:
        """Atomically claim a scheduled run for execution."""
        from sqlalchemy import update

        result = await self.session.execute(
            update(QuizRun)
            .where(
                QuizRun.id == run_id,
                QuizRun.status == "scheduled",
            )
            .values(
                status="running",
                started_at=started_at,
            )
        )

        if result.rowcount != 1:
            return None

        # Refresh the ORM object after the conditional UPDATE.
        return await self.get_by_id(run_id)

    async def update_status(
        self,
        run_id: int,
        status: str,
        *,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
    ) -> QuizRun | None:
        quiz_run = await self.get_by_id(run_id)

        if quiz_run is None:
            return None

        quiz_run.status = status

        if started_at is not None:
            quiz_run.started_at = started_at

        if ended_at is not None:
            quiz_run.ended_at = ended_at

        await self.session.flush()

        return quiz_run


    async def list_scheduled(
        self,
    ) -> list[QuizRun]:
        """Return all future scheduled quiz runs."""
        result = await self.session.execute(
            select(QuizRun)
            .where(
                QuizRun.status == "scheduled",
                QuizRun.scheduled_at.is_not(None),
            )
            .order_by(QuizRun.scheduled_at.asc(), QuizRun.id.asc())
        )

        return list(result.scalars().all())

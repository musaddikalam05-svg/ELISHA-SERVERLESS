from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.quiz_attempt import QuizAttempt


class QuizAttemptRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        quiz_run_id: int,
        user_id: int,
        total_questions: int = 0,
        started_at: datetime | None = None,
    ) -> QuizAttempt:
        attempt = QuizAttempt(
            quiz_run_id=quiz_run_id,
            user_id=user_id,
            total_questions=total_questions,
            started_at=started_at,
        )

        self.session.add(attempt)
        await self.session.flush()

        return attempt

    async def get_by_id(
        self,
        attempt_id: int,
    ) -> QuizAttempt | None:
        result = await self.session.execute(
            select(QuizAttempt).where(
                QuizAttempt.id == attempt_id
            )
        )
        return result.scalar_one_or_none()

    async def get_by_run_and_user(
        self,
        quiz_run_id: int,
        user_id: int,
    ) -> QuizAttempt | None:
        result = await self.session.execute(
            select(QuizAttempt).where(
                QuizAttempt.quiz_run_id == quiz_run_id,
                QuizAttempt.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def update_progress(
        self,
        attempt_id: int,
        *,
        score: int | None = None,
        total_questions: int | None = None,
        correct_answers: int | None = None,
        started_at: datetime | None = None,
        submitted_at: datetime | None = None,
    ) -> QuizAttempt | None:
        attempt = await self.get_by_id(attempt_id)

        if attempt is None:
            return None

        if score is not None:
            attempt.score = score

        if total_questions is not None:
            attempt.total_questions = total_questions

        if correct_answers is not None:
            attempt.correct_answers = correct_answers

        if started_at is not None:
            attempt.started_at = started_at

        if submitted_at is not None:
            attempt.submitted_at = submitted_at

        await self.session.flush()

        return attempt

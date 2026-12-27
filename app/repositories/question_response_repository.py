from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.question_response import QuestionResponse


class QuestionResponseRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        attempt_id: int,
        question_id: int,
        selected_option: str | None,
        is_correct: bool,
        answered_at: datetime | None = None,
    ) -> QuestionResponse:
        response = QuestionResponse(
            attempt_id=attempt_id,
            question_id=question_id,
            selected_option=selected_option,
            is_correct=is_correct,
            answered_at=answered_at,
        )

        self.session.add(response)
        await self.session.flush()

        return response

    async def get_by_id(
        self,
        response_id: int,
    ) -> QuestionResponse | None:
        result = await self.session.execute(
            select(QuestionResponse).where(
                QuestionResponse.id == response_id
            )
        )
        return result.scalar_one_or_none()

    async def get_by_attempt_and_question(
        self,
        attempt_id: int,
        question_id: int,
    ) -> QuestionResponse | None:
        result = await self.session.execute(
            select(QuestionResponse).where(
                QuestionResponse.attempt_id == attempt_id,
                QuestionResponse.question_id == question_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_attempt(
        self,
        attempt_id: int,
    ) -> list[QuestionResponse]:
        result = await self.session.execute(
            select(QuestionResponse)
            .where(QuestionResponse.attempt_id == attempt_id)
            .order_by(QuestionResponse.id.asc())
        )
        return list(result.scalars().all())

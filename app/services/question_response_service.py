from datetime import datetime

from app.repositories.question_response_repository import (
    QuestionResponseRepository,
)


class QuestionResponseService:
    def __init__(self, repository: QuestionResponseRepository):
        self.repository = repository

    async def record_response(
        self,
        attempt_id: int,
        question_id: int,
        selected_option: str | None,
        is_correct: bool,
    ):
        existing = await self.repository.get_by_attempt_and_question(
            attempt_id=attempt_id,
            question_id=question_id,
        )

        # One question can be answered only once.
        if existing is not None:
            return existing

        return await self.repository.create(
            attempt_id=attempt_id,
            question_id=question_id,
            selected_option=selected_option,
            is_correct=is_correct,
            answered_at=datetime.utcnow(),
        )

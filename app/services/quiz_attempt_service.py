from datetime import datetime

from app.repositories.quiz_attempt_repository import QuizAttemptRepository


class QuizAttemptService:
    def __init__(self, repository: QuizAttemptRepository):
        self.repository = repository

    async def start_attempt(
        self,
        quiz_run_id: int,
        user_id: int,
        total_questions: int = 0,
    ):
        existing = await self.repository.get_by_run_and_user(
            quiz_run_id=quiz_run_id,
            user_id=user_id,
        )

        if existing is not None:
            return existing

        return await self.repository.create(
            quiz_run_id=quiz_run_id,
            user_id=user_id,
            total_questions=total_questions,
            started_at=datetime.utcnow(),
        )

    async def submit_attempt(
        self,
        attempt_id: int,
        score: int,
        total_questions: int,
        correct_answers: int,
    ):
        return await self.repository.update_progress(
            attempt_id=attempt_id,
            score=score,
            total_questions=total_questions,
            correct_answers=correct_answers,
            submitted_at=datetime.utcnow(),
        )

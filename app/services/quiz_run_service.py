from datetime import datetime

from app.repositories.quiz_run_repository import QuizRunRepository


class QuizRunService:
    def __init__(self, repository: QuizRunRepository):
        self.repository = repository

    async def create_run(
        self,
        quiz_id: int,
        *,
        scheduled_at: datetime | None = None,
        seconds_per_question: int = 60,
        status: str = "scheduled",
        subject: str | None = None,
        target_chat_id: int | None = None,
        target_thread_id: int | None = None,
    ):
        if seconds_per_question <= 0:
            raise ValueError(
                "Seconds per question must be greater than 0."
            )

        return await self.repository.create(
            quiz_id=quiz_id,
            scheduled_at=scheduled_at,
            seconds_per_question=seconds_per_question,
            status=status,
            subject=subject,
            target_chat_id=target_chat_id,
            target_thread_id=target_thread_id,
        )

    async def start_run(
        self,
        run_id: int,
    ):
        now = datetime.utcnow()

        return await self.repository.claim_scheduled(
            run_id=run_id,
            started_at=now,
        )

    async def finish_run(
        self,
        run_id: int,
    ):
        now = datetime.utcnow()

        return await self.repository.update_status(
            run_id=run_id,
            status="finished",
            ended_at=now,
        )

    async def get_run(
        self,
        run_id: int,
    ):
        return await self.repository.get_by_id(run_id)

    async def list_runs(
        self,
        quiz_id: int,
    ):
        return await self.repository.list_by_quiz(quiz_id)


    async def list_scheduled(self):
        """Return all scheduled quiz runs."""
        return await self.repository.list_scheduled()

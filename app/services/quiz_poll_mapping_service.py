from app.repositories.quiz_poll_mapping_repository import (
    QuizPollMappingRepository,
)


class QuizPollMappingService:
    def __init__(self, repository: QuizPollMappingRepository):
        self.repository = repository

    async def create_mapping(
        self,
        quiz_run_id: int,
        question_id: int,
        poll_id: str,
    ):
        poll_id = poll_id.strip()

        if not poll_id:
            raise ValueError("Poll ID cannot be empty.")

        existing = await self.repository.get_by_poll_id(
            poll_id=poll_id,
        )

        if existing is not None:
            return existing

        existing_question = (
            await self.repository.get_by_run_and_question(
                quiz_run_id=quiz_run_id,
                question_id=question_id,
            )
        )

        if existing_question is not None:
            return existing_question

        return await self.repository.create(
            quiz_run_id=quiz_run_id,
            question_id=question_id,
            poll_id=poll_id,
        )

    async def get_by_poll_id(
        self,
        poll_id: str,
    ):
        return await self.repository.get_by_poll_id(
            poll_id=poll_id,
        )

    async def get_by_run_and_question(
        self,
        quiz_run_id: int,
        question_id: int,
    ):
        return await self.repository.get_by_run_and_question(
            quiz_run_id=quiz_run_id,
            question_id=question_id,
        )

    async def list_by_run(
        self,
        quiz_run_id: int,
    ):
        return await self.repository.list_by_run(
            quiz_run_id=quiz_run_id,
        )

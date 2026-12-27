from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.question_repository import QuestionRepository
from app.repositories.quiz_poll_mapping_repository import (
    QuizPollMappingRepository,
)
from app.repositories.quiz_run_repository import QuizRunRepository


class QuizPollService:
    def __init__(self, session: AsyncSession):
        self.session = session

        self.question_repository = QuestionRepository(session)
        self.quiz_run_repository = QuizRunRepository(session)
        self.mapping_repository = QuizPollMappingRepository(session)

    async def get_run(self, quiz_run_id: int):
        return await self.quiz_run_repository.get_by_id(
            quiz_run_id,
        )

    async def get_questions(self, quiz_run_id: int):
        quiz_run = await self.get_run(quiz_run_id)

        if quiz_run is None:
            raise ValueError("Quiz run not found.")

        return await self.question_repository.list_by_quiz(
            quiz_run.quiz_id,
        )

    async def save_poll_mapping(
        self,
        quiz_run_id: int,
        question_id: int,
        poll_id: str,
    ):
        poll_id = str(poll_id).strip()

        if not poll_id:
            raise ValueError("Poll ID cannot be empty.")

        existing = await self.mapping_repository.get_by_poll_id(
            poll_id=poll_id,
        )

        if existing is not None:
            return existing

        existing_question = (
            await self.mapping_repository.get_by_run_and_question(
                quiz_run_id=quiz_run_id,
                question_id=question_id,
            )
        )

        if existing_question is not None:
            return existing_question

        return await self.mapping_repository.create(
            quiz_run_id=quiz_run_id,
            question_id=question_id,
            poll_id=poll_id,
        )

    async def get_mapping_by_poll_id(
        self,
        poll_id: str,
    ):
        return await self.mapping_repository.get_by_poll_id(
            poll_id=poll_id,
        )

    async def get_mapping_by_run_and_question(
        self,
        quiz_run_id: int,
        question_id: int,
    ):
        return await self.mapping_repository.get_by_run_and_question(
            quiz_run_id=quiz_run_id,
            question_id=question_id,
        )

    async def list_by_run(
        self,
        quiz_run_id: int,
    ):
        return await self.mapping_repository.list_by_run(
            quiz_run_id=quiz_run_id,
        )

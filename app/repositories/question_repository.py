from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.question import Question


class QuestionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        quiz_id: int,
        question_text: str,
        option_a: str,
        option_b: str,
        option_c: str,
        option_d: str,
        correct_option: str,
        explanation: str | None = None,
        chapter: str | None = None,
        image_file_id: str | None = None,
        question_type: str = "normal",
    ) -> Question:
        question = Question(
            quiz_id=quiz_id,
            question_text=question_text,
            option_a=option_a,
            option_b=option_b,
            option_c=option_c,
            option_d=option_d,
            correct_option=correct_option,
            explanation=explanation,
            chapter=chapter,
            image_file_id=image_file_id,
            question_type=question_type or "normal",
        )

        self.session.add(question)
        await self.session.flush()

        return question

    async def get_by_id(self, question_id: int) -> Question | None:
        result = await self.session.execute(
            select(Question).where(Question.id == question_id)
        )
        return result.scalar_one_or_none()

    async def list_by_quiz(self, quiz_id: int) -> list[Question]:
        result = await self.session.execute(
            select(Question)
            .where(Question.quiz_id == quiz_id)
            .order_by(Question.id.asc())
        )
        return list(result.scalars().all())

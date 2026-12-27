from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.question_repository import QuestionRepository
from app.repositories.quiz_repository import QuizRepository
from app.services.question_bank_service import save_question_to_bank


class QuizService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.quiz_repo = QuizRepository(session)
        self.question_repo = QuestionRepository(session)

    async def create_quiz(
        self,
        title: str,
        description: str | None = None,
        subject: str | None = None,
        target_chat_id: int | None = None,
        target_thread_id: int | None = None,
    ):
        title = title.strip()

        if not title:
            raise ValueError("Quiz title cannot be empty.")

        quiz = await self.quiz_repo.create(
            title=title,
            description=description,
            subject=subject,
            target_chat_id=target_chat_id,
            target_thread_id=target_thread_id,
        )

        await self.session.commit()
        await self.session.refresh(quiz)

        return quiz

    async def get_quiz(self, quiz_id: int):
        return await self.quiz_repo.get_by_id(quiz_id)

    async def add_question(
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
    ):
        quiz = await self.quiz_repo.get_by_id(quiz_id)

        if quiz is None:
            raise ValueError("Quiz not found.")

        correct_option = correct_option.strip().upper()

        if correct_option not in {"A", "B", "C", "D"}:
            raise ValueError("correct_option must be A, B, C, or D.")

        fields = {
            "question_text": question_text,
            "option_a": option_a,
            "option_b": option_b,
            "option_c": option_c,
            "option_d": option_d,
        }

        if any(not value or not value.strip() for value in fields.values()):
            raise ValueError(
                "Question text and all four options are required."
            )

        question = await self.question_repo.create(
            quiz_id=quiz_id,
            question_text=question_text.strip(),
            option_a=option_a.strip(),
            option_b=option_b.strip(),
            option_c=option_c.strip(),
            option_d=option_d.strip(),
            correct_option=correct_option,
            explanation=explanation,
            chapter=chapter,
            image_file_id=image_file_id,
        )

        await self.session.commit()
        await self.session.refresh(question)

        return question

    async def get_questions(self, quiz_id: int):
        quiz = await self.quiz_repo.get_by_id(quiz_id)

        if quiz is None:
            raise ValueError("Quiz not found.")

        return await self.question_repo.list_by_quiz(quiz_id)

    async def validate_quiz(self, quiz_id: int) -> tuple[bool, str]:
        quiz = await self.quiz_repo.get_by_id(quiz_id)

        if quiz is None:
            return False, "Quiz not found."

        questions = await self.question_repo.list_by_quiz(quiz_id)

        if not questions:
            return False, "Quiz must contain at least one question."

        for question in questions:
            if question.correct_option not in {"A", "B", "C", "D"}:
                return False, f"Invalid answer key in question {question.id}."

        return True, "Quiz is valid."

    async def create_quiz_with_questions(
        self,
        title: str,
        description: str | None,
        questions,
        subject: str | None = None,
        target_chat_id: int | None = None,
        target_thread_id: int | None = None,
    ):
        title = title.strip()

        if not title:
            raise ValueError("Quiz title cannot be empty.")

        if not questions:
            raise ValueError("Quiz must contain at least one question.")

        quiz = await self.quiz_repo.create(
            title=title,
            description=description,
            subject=subject,
            target_chat_id=target_chat_id,
            target_thread_id=target_thread_id,
        )

        for question in questions:
            correct_option = question.correct_option.strip().upper()

            if correct_option not in {"A", "B", "C", "D"}:
                raise ValueError(
                    f"Invalid answer key in question: {correct_option}"
                )

            await self.question_repo.create(
                quiz_id=quiz.id,
                question_text=question.question_text.strip(),
                option_a=question.option_a.strip(),
                option_b=question.option_b.strip(),
                option_c=question.option_c.strip(),
                option_d=question.option_d.strip(),
                correct_option=correct_option,
                explanation=(
                    question.explanation.strip()
                    if question.explanation
                    else None
                ),
                chapter=(
                    question.chapter.strip()
                    if getattr(question, "chapter", None)
                    else None
                ),
                image_file_id=getattr(question, "image_file_id", None),
                question_type=getattr(question, "question_type", "normal") or "normal",
            )

            await save_question_to_bank(
                self.session,
                subject=subject,
                chapter=getattr(question, "chapter", None),
                question_text=question.question_text.strip(),
                option_a=question.option_a.strip(),
                option_b=question.option_b.strip(),
                option_c=question.option_c.strip(),
                option_d=question.option_d.strip(),
                correct_option=correct_option,
                explanation=(
                    question.explanation.strip()
                    if question.explanation
                    else None
                ),
                image_file_id=getattr(question, "image_file_id", None),
            )

        await self.session.commit()
        await self.session.refresh(quiz)

        return quiz

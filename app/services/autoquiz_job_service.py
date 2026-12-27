import json
from datetime import datetime

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.autoquiz_job import AutoQuizJob


class AutoQuizJobService:
    """Persistent state manager for restart-safe AutoQuiz generation."""

    @staticmethod
    def _question_to_dict(question) -> dict:
        return {
            "question_text": str(question.question_text),
            "option_a": str(question.option_a),
            "option_b": str(question.option_b),
            "option_c": str(question.option_c),
            "option_d": str(question.option_d),
            "correct_option": str(question.correct_option).upper().strip(),
            "explanation": str(question.explanation or ""),
            "question_type": str(getattr(question, "question_type", "normal") or "normal"),
        }

    @staticmethod
    def _questions_to_json(questions: list) -> str:
        return json.dumps(
            [
                AutoQuizJobService._question_to_dict(question)
                for question in questions
            ],
            ensure_ascii=False,
        )

    @staticmethod
    def _json_to_questions(payload: str | None) -> list[dict]:
        if not payload:
            return []

        try:
            value = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError):
            return []

        if not isinstance(value, list):
            return []

        return [
            item
            for item in value
            if isinstance(item, dict)
        ]

    async def create_job(
        self,
        *,
        owner_id: int,
        subject: str,
        chapter: str,
        chapter_details: list,
        requested_count: int,
        question_style: str = "normal",
        progress_chat_id: int | None = None,
        progress_message_id: int | None = None,
    ) -> int:
        now = datetime.utcnow()

        async with SessionLocal() as session:
            job = AutoQuizJob(
                owner_id=owner_id,
                status="running",
                subject=subject,
                chapter=chapter,
                chapter_details_json=json.dumps(
                    chapter_details or [],
                    ensure_ascii=False,
                ),
                requested_count=requested_count,
                question_style=question_style,
                generated_count=0,
                questions_json="[]",
                retry_round=0,
                max_retry_rounds=max(5, requested_count * 2),
                progress_chat_id=progress_chat_id,
                progress_message_id=progress_message_id,
                last_error=None,
                created_at=now,
                updated_at=now,
            )

            session.add(job)
            await session.commit()
            await session.refresh(job)

            return int(job.id)

    async def get_job(self, job_id: int) -> AutoQuizJob | None:
        async with SessionLocal() as session:
            return await session.get(AutoQuizJob, job_id)

    async def get_active_jobs(self) -> list[AutoQuizJob]:
        async with SessionLocal() as session:
            result = await session.execute(
                select(AutoQuizJob)
                .where(
                    AutoQuizJob.status.in_(
                        ["starting", "running"]
                    )
                )
                .order_by(AutoQuizJob.id.asc())
            )

            return list(result.scalars().all())

    async def save_progress(
        self,
        job_id: int,
        *,
        questions: list,
        retry_round: int | None = None,
        status: str | None = None,
        last_error: str | None = None,
        progress_chat_id: int | None = None,
        progress_message_id: int | None = None,
    ) -> None:
        async with SessionLocal() as session:
            job = await session.get(AutoQuizJob, job_id)

            if job is None:
                raise RuntimeError(
                    f"AutoQuiz job {job_id} not found."
                )

            job.questions_json = self._questions_to_json(
                questions
            )
            job.generated_count = len(questions)

            if retry_round is not None:
                job.retry_round = retry_round

            if status is not None:
                job.status = status

            if last_error is not None:
                job.last_error = last_error
            elif status in {"running", "starting", "ready"}:
                job.last_error = None

            if progress_chat_id is not None:
                job.progress_chat_id = progress_chat_id

            if progress_message_id is not None:
                job.progress_message_id = progress_message_id

            job.updated_at = datetime.utcnow()

            await session.commit()

    async def update_status(
        self,
        job_id: int,
        *,
        status: str,
        last_error: str | None = None,
    ) -> None:
        async with SessionLocal() as session:
            job = await session.get(AutoQuizJob, job_id)

            if job is None:
                return

            job.status = status
            job.last_error = last_error
            job.updated_at = datetime.utcnow()

            await session.commit()

    async def update_progress_message(
        self,
        job_id: int,
        *,
        chat_id: int | None,
        message_id: int | None,
    ) -> None:
        async with SessionLocal() as session:
            job = await session.get(AutoQuizJob, job_id)

            if job is None:
                return

            if chat_id is not None:
                job.progress_chat_id = chat_id

            if message_id is not None:
                job.progress_message_id = message_id

            job.updated_at = datetime.utcnow()

            await session.commit()

    async def load_questions(
        self,
        job_id: int,
    ) -> list[dict]:
        async with SessionLocal() as session:
            job = await session.get(AutoQuizJob, job_id)

            if job is None:
                return []

            return self._json_to_questions(
                job.questions_json
            )

    async def mark_ready(
        self,
        job_id: int,
        questions: list,
    ) -> None:
        await self.save_progress(
            job_id,
            questions=questions,
            status="ready",
            last_error=None,
        )

    async def mark_failed(
        self,
        job_id: int,
        *,
        questions: list,
        error: str,
    ) -> None:
        await self.save_progress(
            job_id,
            questions=questions,
            status="failed",
            last_error=error,
        )

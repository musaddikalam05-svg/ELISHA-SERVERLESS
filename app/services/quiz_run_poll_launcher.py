import random
import asyncio
import html
import json
from telegram.error import RetryAfter, NetworkError, TimedOut, BadRequest
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Bot, ChatPermissions
from telegram.helpers import mention_html

from app.services.quiz_poll_service import QuizPollService
from app.services.telegram_quiz_poll_service import (
    TelegramQuizPollService,
)
from app.db.session import SessionLocal
from app.services.points_wallet import apply_wallet_delta


ACTIVE_QUIZ_TASKS = {}

def _safe_chat_permissions(perms_dict: dict) -> ChatPermissions:
    import inspect
    valid_keys = set(inspect.signature(ChatPermissions.__init__).parameters.keys()) - {"self"}
    filtered = {k: v for k, v in (perms_dict or {}).items() if k in valid_keys}
    return ChatPermissions(**filtered)



from app.models.group import Group
from app.models.quiz_run import QuizRun
def get_active_quiz_task(quiz_run_id):
    task = ACTIVE_QUIZ_TASKS.get(quiz_run_id)
    if task is not None and task.done():
        ACTIVE_QUIZ_TASKS.pop(quiz_run_id, None)
        return None
    return task


def _display_quiz_title(title: str) -> str:
    """Hide the internal AutoQuiz title from live/result UI only."""
    if not title:
        return title

    if (
        "AutoQuiz" in title
        and "sources" in title
        and title.startswith("🤖 ")
    ):
        parts = title.rsplit(" — ", 1)
        if len(parts) == 2:
            return parts[1].strip()

        return title.replace("AutoQuiz", "").strip(" —")

    return title


async def _send_quizcard_image(
    bot,
    chat_id: int,
    question,
    question_number: int,
    total_questions: int,
    message_thread_id: int | None = None,
):
    from app.services.neet_question_card import render_neet_question_card_bytes
    opts = [
        getattr(question, "option_a", ""),
        getattr(question, "option_b", ""),
        getattr(question, "option_c", ""),
        getattr(question, "option_d", ""),
    ]
    buf = await asyncio.to_thread(
        render_neet_question_card_bytes,
        str(getattr(question, "question_text", "") or ""),
        opts,
        q_num=int(question_number or 0),
        total_q=int(total_questions or 0),
        subject=str(getattr(question, "subject", "") or ""),
        chapter=str(getattr(question, "chapter", "") or ""),
    )
    kw = {"chat_id": chat_id, "photo": buf}
    if message_thread_id is not None:
        kw["message_thread_id"] = message_thread_id
    return await bot.send_photo(**kw)

def _format_quiz_question_message(question_text: str) -> str:
    """Readable long-question companion message for Live Quiz and AutoQuiz."""
    import re
    from html import escape

    raw = str(question_text or "").strip()
    pattern = re.compile(
        r"(?is)\bAssertion\s*\(\s*A\s*\)\s*:\s*"
        r"(.*?)\s*\bReason\s*\(\s*R\s*\)\s*:\s*(.*)$"
    )
    match = pattern.search(raw)

    def readable(text):
        text = text.strip()
        text = re.sub(r"\s+(?=\d+[.)]\s)", "\n\n", text)
        text = re.sub(r"\s+(?=Options?\s*:)", "\n\n", text, flags=re.I)
        text = re.sub(r"\s+(?=[A-D][.)]\s)", "\n", text)
        text = re.sub(r"(?<=[.!?])\s+(?=[A-Z0-9])", "\n\n", text)
        return escape(re.sub(r"\n{3,}", "\n\n", text))

    if match:
        before = raw[:match.start()].strip()
        assertion = match.group(1).strip()
        reason = match.group(2).strip()
        parts = []
        if before:
            parts.append(readable(before))
        parts.append("<b>Assertion (A):</b> " + escape(assertion))
        parts.append("<b>Reason (R):</b> " + escape(reason))
        body = "\n\n".join(parts)
    else:
        body = readable(raw)

    return "<b>Q•</b>\n\n" + body


class QuizRunPollLauncher:
    def __init__(
        self,
        session: AsyncSession,
        bot: Bot,
    ):
        self.session = session
        self.bot = bot

        self.poll_service = QuizPollService(session)
        self.telegram_poll_service = TelegramQuizPollService(bot)

    async def launch(
        self,
        quiz_run_id: int,
        chat_id: int,
        message_thread_id: int | None = None,
        *,
        mute_group: bool = True,
        card_mode: bool = False,
    ):
        current_task = asyncio.current_task()
        if current_task is not None:
            existing_task = get_active_quiz_task(quiz_run_id)
            if existing_task is not None and existing_task is not current_task:
                raise RuntimeError(
                    f"QuizRun {quiz_run_id} is already running."
                )
            ACTIVE_QUIZ_TASKS[quiz_run_id] = current_task

        original_permissions = None
        group_muted = False
        quiz_finished = False

        # Persist the pre-quiz permissions so a process restart can restore
        # them after the resumed run eventually finishes.
        from app.services.smart_quiz_quality import get_run_state, save_run_state
        run_state = await get_run_state(quiz_run_id)
        saved_permissions = run_state.get("original_permissions_json")

        if saved_permissions:
            try:
                original_permissions = _safe_chat_permissions(json.loads(saved_permissions))
                group_muted = True
                if mute_group:
                    current_chat = await self.bot.get_chat(chat_id)
                    current_permissions = current_chat.permissions
                    if current_permissions.to_dict() == original_permissions.to_dict():
                        resumed_muted = _safe_chat_permissions(original_permissions.to_dict())
                        resumed_muted.can_send_messages = False
                        await self.bot.set_chat_permissions(
                            chat_id=chat_id,
                            permissions=resumed_muted,
                        )
                        print(
                            f"🔇 QuizRun {quiz_run_id}: group mute re-applied after restart.",
                            flush=True,
                        )
            except Exception as exc:
                print(
                    f"QUIZ_RECOVERY_PERMISSION_RESTORE_DATA_INVALID "
                    f"run={quiz_run_id}: {exc}",
                    flush=True,
                )

        if mute_group and original_permissions is None:
            try:
                chat = await self.bot.get_chat(chat_id)
                original_permissions = chat.permissions
                await save_run_state(
                    quiz_run_id,
                    question_index=int(run_state.get("question_index", 0)),
                    phase=str(run_state.get("phase", "starting")),
                    poll_id=run_state.get("poll_id"),
                    question_id=run_state.get("question_id"),
                    deadline_at=run_state.get("deadline_at"),
                    original_permissions_json=json.dumps(
                        original_permissions.to_dict()
                    ),
                )

                muted_permissions = _safe_chat_permissions(original_permissions.to_dict())
                muted_permissions.can_send_messages = False
                await self.bot.set_chat_permissions(
                    chat_id=chat_id,
                    permissions=muted_permissions,
                )
                group_muted = True
                print(
                    f"🔇 Group {chat_id} muted for QuizRun {quiz_run_id}.",
                    flush=True,
                )
                await self._send_live_topic_message(
                    chat_id,
                    "🔇 Live quiz is now running — group is muted.\n\n"
                    "Only the quiz itself will post here until it ends. "
                    "Normal messaging unmutes automatically when it finishes.",
                )
            except Exception as exc:
                print(
                    f"⚠️ Could not mute group {chat_id}: {exc}",
                    flush=True,
                )

        try:
            result = await self._launch_impl(
                quiz_run_id=quiz_run_id,
                chat_id=chat_id,
                message_thread_id=message_thread_id,
                card_mode=card_mode,
            )
            quiz_finished = True
            return result
        except asyncio.CancelledError:
            # Preserve normal asyncio cancellation semantics.
            raise
        except Exception as exc:
            # Centralized failure handling: every launch path (scheduler,
            # menu Live Start, and /newquiz Start Now) gets the same state.
            try:
                from sqlalchemy import select
                
                result = await self.session.execute(
                    select(QuizRun).where(QuizRun.id == quiz_run_id)
                )
                failed_run = result.scalar_one_or_none()

                if failed_run is not None and failed_run.status == "running":
                    transient_send = isinstance(exc, (NetworkError, TimedOut))
                    failed_run.status = "running" if transient_send else "failed"
                    await self.session.commit()
                    if transient_send:
                        print(
                            f"⏸️ QuizRun {quiz_run_id} paused after uncertain "
                            f"Telegram network result: {exc}. It will recover from checkpoint.",
                            flush=True,
                        )
                    else:
                        print(
                            f"🙂‍↔️ QuizRun {quiz_run_id} marked as failed: {exc}",
                            flush=True,
                        )
            except Exception as status_exc:
                print(
                    f"🙂‍↔️ Could not mark QuizRun {quiz_run_id} as failed: "
                    f"{status_exc}"
                )

            raise
        finally:
            if ACTIVE_QUIZ_TASKS.get(quiz_run_id) is current_task:
                ACTIVE_QUIZ_TASKS.pop(quiz_run_id, None)

            if group_muted and original_permissions is not None:
                try:
                    await self.bot.set_chat_permissions(
                        chat_id=chat_id,
                        permissions=original_permissions,
                    )

                    print(
                        f"🔊 Group {chat_id} unmuted after QuizRun "
                        f"{quiz_run_id}."
                    )

                    if quiz_finished:
                        await self._send_live_topic_message(
                            chat_id,
                            "🔊 Quiz has ended — group is unmuted. "
                            "Normal messaging is back on for everyone.",
                        )

                except Exception as exc:
                    print(
                        f"🙂‍↔️ Could not unmute group {chat_id}: {exc}"
                    )

    async def _send_live_topic_message(
        self,
        chat_id: int,
        text: str,
        parse_mode: str | None = None,
    ):
        """Send a standalone message to the configured LIVE leaderboard topic."""
        try:
            from sqlalchemy import select
            from app.models.group import Group

            async with SessionLocal() as session:
                result = await session.execute(
                    select(Group).where(Group.id == chat_id)
                )
                group = result.scalar_one_or_none()

                thread_id = (
                    group.live_leaderboard_thread_id
                    if group is not None
                    else None
                )

            if thread_id is None:
                return None

            kwargs = {
                "chat_id": chat_id,
                "message_thread_id": thread_id,
                "text": text,
            }

            if parse_mode is not None:
                kwargs["parse_mode"] = parse_mode

            return await self.bot.send_message(**kwargs)

        except Exception as exc:
            print(
                f"⚠️ QuizRun live-topic message failed: {exc}"
            )
            return None

    async def _update_live_leaderboard(
        self,
        quiz_run_id: int,
        chat_id: int,
        total_questions: int,
        quiz_title: str,
        fallback_message_id: int | None = None,
        current_question: int = 0,
    ) -> int | None:
        """Create/update LIVE scoreboard without ever stopping the quiz."""

        try:
            from sqlalchemy import func, select
            from app.models.quiz_attempt import QuizAttempt
            from app.models.question_response import QuestionResponse
            from app.models.quiz_poll_mapping import QuizPollMapping
            from app.models.user import User
            from app.models.group import Group

            async with SessionLocal() as session:
                group_result = await session.execute(
                    select(Group).where(Group.id == chat_id)
                )
                group = group_result.scalar_one_or_none()

                live_leaderboard_thread_id = (
                    group.live_leaderboard_thread_id
                    if group is not None
                    else None
                )

                if live_leaderboard_thread_id is None:
                    return fallback_message_id

                response_stats = (
                    select(
                        QuestionResponse.attempt_id.label("attempt_id"),
                        func.count(QuestionResponse.id).label("answered"),
                        func.sum(
                            QuestionResponse.is_correct
                        ).label("correct"),
                    )
                    .group_by(QuestionResponse.attempt_id)
                    .subquery()
                )

                
                current_run_result = await session.execute(
                    select(QuizRun).where(
                        QuizRun.id == quiz_run_id,
                        QuizRun.status == "running",
                    )
                )
                current_run = current_run_result.scalar_one_or_none()

                if current_run is None:
                    return fallback_message_id

                result = await session.execute(
                    select(
                        QuizAttempt,
                        User,
                        func.coalesce(
                            response_stats.c.answered,
                            0,
                        ).label("answered"),
                        func.coalesce(
                            response_stats.c.correct,
                            0,
                        ).label("response_correct"),
                    )
                    .join(User, User.id == QuizAttempt.user_id)
                    .outerjoin(
                        response_stats,
                        response_stats.c.attempt_id == QuizAttempt.id,
                    )
                    .where(
                        QuizAttempt.quiz_run_id == current_run.id,
                    )
                    .order_by(
                        QuizAttempt.score.desc(),
                        QuizAttempt.correct_answers.desc(),
                        QuizAttempt.id.asc(),
                    )
                )

                rows = result.all()
                # LIVE answer timing
                timing_result = await session.execute(
                    select(
                        QuizPollMapping.question_id,
                        QuizPollMapping.created_at,
                        QuestionResponse.attempt_id,
                        QuestionResponse.answered_at,
                    )
                    .join(
                        QuestionResponse,
                        QuestionResponse.question_id
                        == QuizPollMapping.question_id,
                    )
                    .join(
                        QuizAttempt,
                        QuizAttempt.id
                        == QuestionResponse.attempt_id,
                    )
                    .where(
                        QuizPollMapping.quiz_run_id == quiz_run_id,
                        QuizAttempt.quiz_run_id == quiz_run_id,
                    )
                )

                timing_rows = timing_result.all()

                question_times = {}

                for (
                    question_id,
                    poll_created_at,
                    attempt_id,
                    answered_at,
                ) in timing_rows:
                    if poll_created_at is None or answered_at is None:
                        continue

                    seconds = max(
                        0.0,
                        (
                            answered_at - poll_created_at
                        ).total_seconds(),
                    )

                    seconds = min(
                        seconds,
                        float(current_run.seconds_per_question),
                    )

                    question_times[
                        (attempt_id, question_id)
                    ] = seconds


                live_question_ids_result = await session.execute(
                    select(QuizPollMapping.question_id)
                    .where(
                        QuizPollMapping.quiz_run_id == quiz_run_id,
                    )
                    .order_by(
                        QuizPollMapping.created_at.asc(),
                    )
                )

                question_ids = [
                    row[0]
                    for row in live_question_ids_result.all()
                ]

            current_question = max(
                0,
                min(total_questions, current_question),
            )
            current_question_id = None

            if (
                current_question > 0
                and current_question <= len(question_ids)
            ):
                current_question_id = question_ids[
                    current_question - 1
                ]

            current_question_times = {}

            if current_question_id is not None:
                for (
                    attempt_id,
                    question_id,
                ), seconds in question_times.items():
                    if question_id == current_question_id:
                        current_question_times[attempt_id] = seconds

            def format_answer_time(seconds):
                if seconds is None:
                    return "—"

                seconds = max(0.0, float(seconds))

                if seconds < 60:
                    if seconds < 10:
                        return f"{seconds:.2f}s"
                    return f"{seconds:.1f}s"

                minutes = int(seconds // 60)
                remaining = seconds - (minutes * 60)

                return f"{minutes}m {remaining:04.1f}s"

            rows.sort(
                key=lambda row: (
                    -int(row[0].score or 0),
                    current_question_times.get(
                        row[0].id,
                        float("inf"),
                    ),
                    -int(row[0].correct_answers or 0),
                    row[0].id,
                )
            )


            remaining_questions = max(
                0,
                total_questions - current_question,
            )

            progress = (
                round((current_question / total_questions) * 100)
                if total_questions > 0
                else 0
            )

            bar_length = 16
            filled = round((progress / 100) * bar_length)
            filled = max(0, min(bar_length, filled))

            progress_bar = (
                "█" * filled
                + "░" * (bar_length - filled)
            )

            def display_name(user):
                if user.username:
                    return f"@{user.username}"
                if user.first_name:
                    return user.first_name
                return f"User {user.id}"

            if not rows:
                text = (
                    "🏆 LIVE QUIZ ARENA\n"
                    "━━━━━━━━━━━━━━━━━━━━\n\n"
                    f"📖 {quiz_title}\n\n"
                    "📊 QUIZ PROGRESS\n\n"
                    f"{progress_bar} {progress}%\n"
                    f"🎯 Q{current_question} / {total_questions}\n"
                    f"⏳ {remaining_questions} Questions Remaining\n\n"
                    "👥 Participants: 0\n\n"
                    "🔥 The race is about to begin!"
                )
            else:
                top_score = int(rows[0][0].score or 0)

                second_score = (
                    int(rows[1][0].score or 0)
                    if len(rows) > 1
                    else None
                )

                dead_heat = (
                    second_score is not None
                    and second_score == top_score
                )

                total_answered = sum(
                    int(row[2] or 0)
                    for row in rows
                )

                total_correct = sum(
                    int(row[3] or 0)
                    for row in rows
                )

                total_possible = len(rows) * current_question

                total_wrong = max(
                    0,
                    total_answered - total_correct,
                )

                total_unanswered = max(
                    0,
                    total_possible - total_answered,
                )

                group_accuracy = (
                    round((total_correct / total_answered) * 100)
                    if total_answered
                    else 0
                )

                if total_possible:
                    correct_pct = round(
                        (total_correct / total_possible) * 100
                    )
                    wrong_pct = round(
                        (total_wrong / total_possible) * 100
                    )
                    unanswered_pct = max(
                        0,
                        100 - correct_pct - wrong_pct,
                    )
                else:
                    correct_pct = 0
                    wrong_pct = 0
                    unanswered_pct = 0

                active_participants = sum(
                    1
                    for row in rows
                    if int(row[2] or 0) > 0
                )

                lines = [
                    "🏆 LIVE QUIZ ARENA",
                    "━━━━━━━━━━━━━━━━━━━━",
                    "",
                    f"📖 {quiz_title}",
                    "",
                    "📊 QUIZ PROGRESS",
                    "",
                    f"{progress_bar} {progress}%",
                    f"🎯 Q{current_question} / {total_questions}",
                    f"⏳ {remaining_questions} Questions Remaining",
                    "",
                ]

                medals = ["🥇", "🥈", "🥉"]

                # Top 3 — detailed.
                for rank, row in enumerate(rows[:3], start=1):
                    attempt, user, answered, response_correct = row

                    score = int(attempt.score or 0)

                    correct = int(
                        attempt.correct_answers
                        if attempt.correct_answers is not None
                        else response_correct or 0
                    )

                    answered = int(answered or 0)

                    accuracy = (
                        round((correct / answered) * 100)
                        if answered > 0
                        else 0
                    )

                    gap = top_score - score

                    lines.append(
                        f"{medals[rank - 1]} "
                        f"{'CHAMPION' if rank == 1 else 'RUNNER-UP' if rank == 2 else '3RD PLACE'}"
                    )
                    lines.append(
                        f"     {mention_html(user.id, display_name(user))} — "
                        f"{score} pts  ·  {accuracy}% acc"
                    )

                    if rank > 1 and gap > 0:
                        lines.append(
                            f"     {gap} behind the top"
                        )

                    lines.append("")

                # Positions 4–15 — compact.
                if len(rows) > 3:
                    lines.extend([
                        "Also in the running",
                    ])

                    for rank, row in enumerate(
                        rows[3:15],
                        start=4,
                    ):
                        attempt, user, answered, response_correct = row

                        score = int(attempt.score or 0)

                        correct = int(
                            attempt.correct_answers
                            if attempt.correct_answers is not None
                            else response_correct or 0
                        )

                        answered = int(answered or 0)

                        accuracy = (
                            round((correct / answered) * 100)
                            if answered > 0
                            else 0
                        )

                        lines.append(
                            f"{rank}. {display_name(user)} — "
                            f"{score} pts ({accuracy}% acc)"
                        )

                    remaining = max(
                        0,
                        len(rows) - 15,
                    )

                    if remaining:
                        lines.extend([
                            "",
                            f"...and {remaining} more participants",
                        ])

                    lines.extend([
                        "",
                        "» The board resets next quiz — climb it.",
                    ])

                else:
                    lines.extend([
                        "» The board resets next quiz — climb it.",
                    ])

                text = "\n".join(lines)

            # -----------------------------------------
            # Telegram operation with retry
            # -----------------------------------------
            async def telegram_scoreboard_call(func, **kwargs):
                for attempt in range(5):
                    try:
                        return await func(**kwargs)

                    except RetryAfter as exc:
                        wait = int(
                            getattr(exc, "retry_after", 5)
                        ) + 1

                        print(
                            f"⏳ Scoreboard flood control: "
                            f"waiting {wait}s "
                            f"(attempt {attempt + 1}/5)"
                        )

                        await asyncio.sleep(wait)

                    except (NetworkError, TimedOut) as exc:
                        wait = min(
                            2 ** attempt,
                            10,
                        )

                        print(
                            f"⚠️ Scoreboard network error: "
                            f"{exc} — retrying in {wait}s"
                        )

                        await asyncio.sleep(wait)

                return None

            # -----------------------------------------
            # Edit existing scoreboard
            # -----------------------------------------
            message_id = fallback_message_id

            if message_id is not None:
                edited = await telegram_scoreboard_call(
                    self.bot.edit_message_text,
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode="HTML",
                )

                if edited is not None:
                    return message_id

                print(
                    f"⚠️ QuizRun {quiz_run_id}: "
                    "existing scoreboard could not be edited."
                )

            # -----------------------------------------
            # Create new scoreboard
            # -----------------------------------------
            kwargs = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
            }

            if live_leaderboard_thread_id is not None:
                kwargs["message_thread_id"] = live_leaderboard_thread_id



            message = await telegram_scoreboard_call(
                self.bot.send_message,
                **kwargs,
            )

            if message is None:
                print(
                    f"⚠️ QuizRun {quiz_run_id}: "
                    "LIVE scoreboard skipped; quiz continues."
                )
                return fallback_message_id

            async with SessionLocal() as session:
                
                result = await session.execute(
                    select(QuizRun).where(
                        QuizRun.id == quiz_run_id
                    )
                )

                run = result.scalar_one_or_none()

                if run is not None:
                    run.live_leaderboard_message_id = (
                        message.message_id
                    )
                    await session.commit()

            return message.message_id

        except Exception as exc:
            print(
                f"⚠️ QuizRun {quiz_run_id}: "
                f"LIVE scoreboard error ignored: {exc}"
            )
            return fallback_message_id

    async def _get_question_attempt_count(
        self,
        quiz_run_id: int,
        question_id: int,
    ) -> int:
        """Return the number of unique members who answered this question."""

        from sqlalchemy import func, select
        from app.models.quiz_attempt import QuizAttempt
        from app.models.question_response import QuestionResponse

        result = await self.session.execute(
            select(
                func.count(
                    func.distinct(QuizAttempt.user_id)
                )
            )
            .select_from(QuestionResponse)
            .join(
                QuizAttempt,
                QuizAttempt.id == QuestionResponse.attempt_id,
            )
            .where(
                QuizAttempt.quiz_run_id == quiz_run_id,
                QuestionResponse.question_id == question_id,
            )
        )

        return int(result.scalar_one() or 0)

    async def _auto_stop_quiz(
        self,
        quiz_run_id: int,
        chat_id: int,
        message_thread_id: int | None,
        question_number: int,
        attempt_count: int,
        reason: str,
    ) -> None:
        """Mark the quiz finished and announce the automatic stop."""

        from datetime import datetime, timedelta

        quiz_run = await self.poll_service.get_run(quiz_run_id)

        if quiz_run is not None:
            quiz_run.status = "finished"
            quiz_run.ended_at = datetime.utcnow()
            await self.session.commit()

        text = (
            "🛑 <b>LIVE QUIZ AUTO-STOPPED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            f"📌 <b>Question:</b> Q{question_number}\n"
            f"👥 <b>Attempts:</b> {attempt_count}\n\n"
            f"⚠️ <b>Reason:</b> {reason}\n\n"
            "🔊 The quiz has been stopped automatically.\n"
            "Normal group messaging will be restored automatically."
        )

        kwargs = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
        }

        if message_thread_id is not None:
            kwargs["message_thread_id"] = message_thread_id

        try:
            await self.bot.send_message(**kwargs)
        except Exception as exc:
            print(
                f"⚠️ Could not send auto-stop message "
                f"for QuizRun {quiz_run_id}: {exc}"
            )

        print(
            f"🛑 QuizRun {quiz_run_id} AUTO-STOPPED: "
            f"Q{question_number}, attempts={attempt_count}, "
            f"reason={reason}"
        )

    async def _launch_impl(
        self,
        quiz_run_id: int,
        chat_id: int,
        message_thread_id: int | None = None,
        card_mode: bool = False,
    ):
        quiz_run = await self.poll_service.get_run(
            quiz_run_id,
        )

        if quiz_run is None:
            raise ValueError("Quiz run not found.")

        questions = list(await self.poll_service.get_questions(
            quiz_run_id,
        ))

        if not questions:
            raise ValueError(
                "No questions found for this quiz run."
            )

        seconds = quiz_run.seconds_per_question
        total_questions = len(questions)

        if not 5 <= seconds <= 600:
            raise ValueError(
                "Seconds per question must be between "
                "5 and 600 seconds for Telegram polls."
            )

        # The run is claimed by the scheduler or manual Live Start
        # before the launcher begins execution.
        if quiz_run.status != "running":
            raise ValueError(
                f"QuizRun {quiz_run.id} is not claimed for execution "
                f"(status={quiz_run.status!r})."
            )

        # Get quiz information for the start message.
        quiz_result = await self.session.execute(
            __import__("sqlalchemy").select(
                __import__("app.models.quiz", fromlist=["Quiz"]).Quiz
            ).where(
                __import__("app.models.quiz", fromlist=["Quiz"]).Quiz.id
                == quiz_run.quiz_id
            )
        )

        quiz = quiz_result.scalar_one_or_none()

        if quiz is None:
            quiz_run.status = "failed"
            await self.session.commit()
            raise ValueError("Quiz not found.")

        # ELISHA_LIVE_DRIP_AI_GUARD_SEPARATE_TEXT_V5
        if message_thread_id is None:
            try:
                message_thread_id = await self.telegram_poll_service._get_quiz_thread_id(chat_id)
            except Exception:
                pass

        from app.services.smart_quiz_quality import (
            get_run_state,
            save_run_state,
        )
        from app.services.live_quiz_ai_guard import (
            format_separate_question_html,
            needs_separate_text_message,
            verify_heal_or_replace_live_question,
        )
        run_state = await get_run_state(quiz_run_id)
        phase = str(run_state.get("phase") or "starting")
        start_index = max(0, int(run_state.get("question_index") or 0))
        if len(questions) > 1 and phase == "starting":
            random.shuffle(questions)

        from app.models.quiz_poll_mapping import QuizPollMapping
        existing_mapping_result = await self.session.execute(
            __import__("sqlalchemy").select(QuizPollMapping).where(
                QuizPollMapping.quiz_run_id == quiz_run_id
            )
        )
        created_mappings = list(existing_mapping_result.scalars().all())

        # One-time compatibility recovery for runs started before the durable
        # execution-state table existed. Use the latest committed mapping as
        # the current poll checkpoint so it is not re-sent after restart.
        if phase == "starting" and created_mappings:
            latest_mapping = max(
                created_mappings,
                key=lambda item: item.created_at or datetime.min,
            )
            mapped_index = next(
                (
                    i for i, item in enumerate(questions)
                    if int(item.id) == int(latest_mapping.question_id)
                ),
                None,
            )
            if mapped_index is not None:
                created_at = latest_mapping.created_at or datetime.utcnow()
                inferred_deadline = (
                    created_at + timedelta(seconds=seconds)
                ).isoformat(timespec="seconds")
                run_state.update({
                    "phase": "waiting",
                    "question_index": mapped_index,
                    "poll_id": str(latest_mapping.poll_id),
                    "question_id": int(latest_mapping.question_id),
                    "deadline_at": inferred_deadline,
                })
                phase = "waiting"
                start_index = mapped_index
                await save_run_state(
                    quiz_run_id,
                    question_index=mapped_index,
                    phase="waiting",
                    poll_id=str(latest_mapping.poll_id),
                    question_id=int(latest_mapping.question_id),
                    deadline_at=inferred_deadline,
                )
                print(
                    f"QUIZ_RECOVERY_LEGACY_CHECKPOINT run={quiz_run_id} "
                    f"question_index={mapped_index} poll_id={latest_mapping.poll_id}",
                    flush=True,
                )

        # If the process died during the non-idempotent sendPoll API call,
        # do not resend the same poll blindly. Advance past this uncertain
        # send boundary so a successfully accepted poll cannot be duplicated.
        if phase == "poll_sending":
            print(
                f"⚠️ QuizRun {quiz_run_id}: Q{start_index + 1} send outcome "
                "was uncertain at restart; skipping to prevent duplicate poll.",
                flush=True,
            )
            await save_run_state(
                quiz_run_id,
                question_index=start_index + 1,
                phase="between",
            )
            start_index += 1
            phase = "between"

        is_resuming = phase in {"preparing", "text_sent", "waiting", "between", "paused"}
        if is_resuming:
            resume_text = (
                "▶️ <b>LIVE QUIZ RESUMED</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"QuizRun: <code>{quiz_run_id}</code>\n"
                f"Continuing from question {min(start_index + 1, total_questions)}"
                f"/{total_questions}.\n"
                "Previously committed polls will not be posted again."
            )
            resume_kwargs = {
                "chat_id": chat_id,
                "text": resume_text,
                "parse_mode": "HTML",
            }
            if message_thread_id is not None:
                resume_kwargs["message_thread_id"] = message_thread_id
            await self.bot.send_message(**resume_kwargs)
            print(
                f"QUIZ_RECOVERY_RESUMED run={quiz_run_id} "
                f"phase={phase} index={start_index}",
                flush=True,
            )
        else:
            await save_run_state(
                quiz_run_id,
                question_index=0,
                phase="starting",
            )
            await self.telegram_poll_service.send_quiz_start_message(
                chat_id=chat_id,
                title=_display_quiz_title(quiz.title),
                subject=quiz_run.subject,
                total_questions=total_questions,
                seconds_per_question=seconds,
                message_thread_id=message_thread_id,
            )

        live_message_id = await self._update_live_leaderboard(
            quiz_run_id=quiz_run_id,
            chat_id=chat_id,
            total_questions=total_questions,
            quiz_title=_display_quiz_title(quiz.title),
            current_question=start_index,
        )

        quiz_run.live_leaderboard_message_id = live_message_id
        await self.session.commit()

        # If a poll was already committed before the process stopped, wait
        # only for its original deadline. Never create that poll again.
        if phase == "waiting" and run_state.get("poll_id"):
            current_question_id = run_state.get("question_id")
            current_question = next(
                (q for q in questions if int(q.id) == int(current_question_id or -1)),
                None,
            )
            if current_question is not None:
                deadline_raw = run_state.get("deadline_at")
                remaining = 0.0
                if deadline_raw:
                    try:
                        deadline = datetime.fromisoformat(str(deadline_raw))
                        remaining = max(0.0, (deadline - datetime.utcnow()).total_seconds())
                    except Exception:
                        remaining = 0.0
                if remaining:
                    print(
                        f"QUIZ_RECOVERY_WAIT run={quiz_run_id} "
                        f"remaining={remaining:.1f}s poll={run_state.get('poll_id')}",
                        flush=True,
                    )
                    await asyncio.sleep(remaining)
                await self.telegram_poll_service.send_question_result(
                    chat_id=chat_id,
                    question=current_question,
                    question_number=start_index + 1,
                    total_questions=total_questions,
                    message_thread_id=message_thread_id,
                )
                await save_run_state(
                    quiz_run_id,
                    question_index=start_index + 1,
                    phase="between",
                )
                start_index += 1
            else:
                print(
                    f"QUIZ_RECOVERY_QUESTION_MISSING run={quiz_run_id} "
                    f"question_id={current_question_id}",
                    flush=True,
                )

        # Number of consecutive questions with ZERO unique attempts.
        # This is reset whenever 2 or more members participate.
        zero_attempt_streak = 0

        # Track sequential display numbering & used stems for ZERO-GAP replacement!
        display_number = start_index
        run_used_keys: set[str] = {
            " ".join(str(getattr(q, "question_text", "") or "").split()).casefold()
            for q in questions
            if getattr(q, "question_text", None)
        }
        quiz_chapters: list[str] = list(
            dict.fromkeys(
                str(getattr(q, "chapter", "") or "").strip()
                for q in questions
                if str(getattr(q, "chapter", "") or "").strip()
            )
        )
        quiz_subjects: list[str] = [
            s.strip()
            for s in str(getattr(quiz_run, "subject", "") or getattr(quiz, "subject", "") or "").split("+")
            if s.strip() and s.strip().lower() != "mixed"
        ]

        # ELISHA_ZERO_DUPLICATE_FRESH_HISTORY_V6
        from app.services.question_dedup_engine import QuestionDedupTracker as _RunDedup
        sent_dedup = _RunDedup(threshold=0.80)

        for index, question in enumerate(questions[start_index:], start=start_index):
            # Persist the current position before any Telegram side effect.
            await save_run_state(
                quiz_run_id,
                question_index=index,
                phase="preparing",
            )

            # If this question is an exact/near duplicate of one ALREADY SENT in this run,
            # force a fresh replacement from question_bank immediately!
            _is_dup_in_run = sent_dedup.is_dup(str(getattr(question, "question_text", "") or ""))

            # Unified DripPractice-Style Blind Dual-AI Self-Healer + Auto-Fix + Zero-Gap Replacement!
            verified_q, guard_status = await verify_heal_or_replace_live_question(
                bot=self.bot,
                session=self.session,
                quiz_id=int(quiz.id),
                question=question,
                fallback_subject=str(getattr(quiz_run, "subject", "") or getattr(quiz, "subject", "") or "Mixed"),
                quiz_chapters=quiz_chapters,
                quiz_subjects=quiz_subjects,
                used_keys=run_used_keys,
                force_replace=_is_dup_in_run,
            )
            if verified_q is not None:
                sent_dedup.add(str(getattr(verified_q, "question_text", "") or ""))
            if verified_q is None:
                print(
                    f"⏭️ QuizRun {quiz_run_id} slot#{index + 1}: "
                    f"No verified replacement available ({guard_status}); advancing without number jump.",
                    flush=True,
                )
                await save_run_state(
                    quiz_run_id,
                    question_index=index + 1,
                    phase="between",
                )
                continue
            question = verified_q

            # Sequential display number: ALWAYS 8/45 -> 9/45 -> 10/45 (ZERO GAP!)
            question_number = display_number + 1

            poll = None
            for _send_attempt in range(2):
                question_text = (question.question_text or "").strip()
                _q_opts_raw = [
                    str(getattr(question, "option_a", "") or "").strip(),
                    str(getattr(question, "option_b", "") or "").strip(),
                    str(getattr(question, "option_c", "") or "").strip(),
                    str(getattr(question, "option_d", "") or "").strip(),
                ]

                # Live Quiz / AutoQuiz: NO IMAGE CARD!
                # Use clean separate HTML text message + poll when >300 chars or option >100 chars,
                # strictly inside the resolved /setquiz topic!
                _use_card = bool(card_mode)
                _need_sep_text, _opts_in_text = needs_separate_text_message(
                    question_number, total_questions, question_text, _q_opts_raw
                )
                poll_prompt = f"Q{question_number}/{total_questions}• {question_text}"
                options_override = None

                resumed_text_sent = (
                    phase == "text_sent" and index == start_index and _send_attempt == 0
                )
                if _use_card:
                    if not resumed_text_sent:
                        await _send_quizcard_image(
                            bot=self.bot,
                            chat_id=chat_id,
                            question=question,
                            question_number=question_number,
                            total_questions=total_questions,
                            message_thread_id=message_thread_id,
                        )
                        await save_run_state(
                            quiz_run_id,
                            question_index=index,
                            phase="text_sent",
                        )
                    poll_prompt = f"Q{question_number}/{total_questions}• Pick your answer from the card above 👆"
                    options_override = ["A", "B", "C", "D"]
                elif _need_sep_text:
                    if not resumed_text_sent:
                        sep_html = format_separate_question_html(
                            question_number=question_number,
                            total_questions=total_questions,
                            question_text=question_text,
                            options=_q_opts_raw,
                            include_options=_opts_in_text,
                        )
                        sep_kwargs = {
                            "chat_id": chat_id,
                            "text": sep_html,
                            "parse_mode": "HTML",
                            "disable_web_page_preview": True,
                        }
                        if message_thread_id is not None:
                            sep_kwargs["message_thread_id"] = message_thread_id
                        await self.bot.send_message(**sep_kwargs)
                        await save_run_state(
                            quiz_run_id,
                            question_index=index,
                            phase="text_sent",
                        )
                    if _opts_in_text:
                        poll_prompt = f"Q{question_number}/{total_questions}• Select the correct option (A / B / C / D) 👆"
                        options_override = ["A", "B", "C", "D"]
                    else:
                        poll_prompt = f"Q{question_number}/{total_questions}• Read the question above & choose the right option 👆"
                        options_override = None

                await save_run_state(
                    quiz_run_id,
                    question_index=index,
                    phase="poll_sending",
                )
                try:
                    poll = await self.telegram_poll_service.send_question_poll(
                        chat_id=chat_id,
                        question=question,
                        question_number=question_number,
                        total_questions=total_questions,
                        seconds_per_question=seconds,
                        message_thread_id=message_thread_id,
                        poll_prompt_override=poll_prompt,
                        options_override=options_override,
                    )
                    break
                except BadRequest as poll_error:
                    print(
                        f"⚠️ QuizRun {quiz_run_id} Q{question_number}: "
                        f"Telegram rejected poll ({poll_error}); fetching verified replacement...",
                        flush=True,
                    )
                    if _send_attempt == 0:
                        rep_q, _ = await verify_heal_or_replace_live_question(
                            bot=self.bot,
                            session=self.session,
                            quiz_id=int(quiz.id),
                            question=question,
                            fallback_subject=str(getattr(quiz_run, "subject", "") or getattr(quiz, "subject", "") or "Mixed"),
                            quiz_chapters=quiz_chapters,
                            quiz_subjects=quiz_subjects,
                            used_keys=run_used_keys,
                            force_replace=True,
                        )
                        if rep_q is not None:
                            question = rep_q
                            continue
                    poll = None
                    break

            if poll is None:
                await save_run_state(
                    quiz_run_id,
                    question_index=index + 1,
                    phase="between",
                )
                continue

            display_number += 1

            print(
                f"🔎 Telegram poll created: "
                f"poll.id={poll.id!r} "
                f"type={type(poll.id).__name__}"
            )

            print(
                f"🧪 QuizRun {quiz_run_id} Q{question_number}: "
                f"before save_poll_mapping "
                f"poll_id={str(poll.poll.id)!r}"
            )

            mapping = await self.poll_service.save_poll_mapping(
                quiz_run_id=quiz_run_id,
                question_id=question.id,
                poll_id=str(poll.poll.id),
            )

            print(
                f"🧪 QuizRun {quiz_run_id} Q{question_number}: "
                f"after save_poll_mapping"
            )

            created_mappings.append(mapping)

            # IMPORTANT:
            # Commit the poll mapping immediately before the user can
            # answer the next poll. This prevents PollAnswerHandler from
            # seeing an unknown poll due to a database race.
            print(
                f"🧪 QuizRun {quiz_run_id} Q{question_number}: "
                f"before session.commit"
            )
            await self.session.commit()
            print(
                f"🧪 QuizRun {quiz_run_id} Q{question_number}: "
                f"after session.commit"
            )
            deadline_at = (
                datetime.utcnow() + timedelta(seconds=seconds)
            ).isoformat(timespec="seconds")
            await save_run_state(
                quiz_run_id,
                question_index=index,
                phase="waiting",
                poll_id=str(poll.poll.id),
                question_id=int(question.id),
                deadline_at=deadline_at,
            )

            # Telegram's native open_period closes the poll
            # automatically when the timer expires.
            print(f"⏳ QuizRun {quiz_run_id} Q{question_number}: waiting {seconds}s")
            await asyncio.sleep(seconds)
            print(f"✅ QuizRun {quiz_run_id} Q{question_number}: timer finished")

            # Show the correct answer and explanation AFTER
            # the timer ends and BEFORE the next question.
            # Retry transient Telegram/DB errors so a single hiccup does not kill the run.
            print(f"📢 QuizRun {quiz_run_id} Q{question_number}: sending result")
            _result_sent = False
            for _res_try in range(4):
                try:
                    await asyncio.wait_for(
                        self.telegram_poll_service.send_question_result(
                            chat_id=chat_id,
                            question=question,
                            question_number=question_number,
                            total_questions=total_questions,
                            message_thread_id=message_thread_id,
                        ),
                        timeout=30.0,
                    )
                    _result_sent = True
                    break
                except asyncio.CancelledError:
                    raise
                except Exception as _res_exc:
                    print(
                        f"⚠️ QuizRun {quiz_run_id} Q{question_number}: "
                        f"result send attempt {_res_try + 1}/4 failed: {_res_exc}",
                        flush=True,
                    )
                    try:
                        await self.session.rollback()
                    except Exception:
                        pass
                    if _res_try < 3:
                        await asyncio.sleep(2)
            if _result_sent:
                print(f"✅ QuizRun {quiz_run_id} Q{question_number}: result sent")
            else:
                print(
                    f"⏭️ QuizRun {quiz_run_id} Q{question_number}: "
                    "result skipped after retries; advancing to next question.",
                    flush=True,
                )
            try:
                await save_run_state(
                    quiz_run_id,
                    question_index=index + 1,
                    phase="between",
                )
            except Exception as _st_exc:
                print(f"⚠️ QuizRun {quiz_run_id}: save_run_state warning: {_st_exc}", flush=True)

            # ---------------------------------------------------------
            # AUTO-STOP PARTICIPATION CHECK
            # ---------------------------------------------------------
            #
            # Count UNIQUE members who answered this exact question.
            # The DB-backed count avoids treating duplicate Telegram
            # updates from the same member as separate attempts.
            #
            # Rules:
            #   0 attempts -> count toward 3-question zero streak
            #   1+ attempts -> continue and reset zero streak
            # ---------------------------------------------------------

            # Give Telegram a brief moment to deliver any final
            # poll_answer updates before checking participation.
            await asyncio.sleep(0.5)

            try:
                await self.session.commit()
            except Exception:
                try:
                    await self.session.rollback()
                except Exception:
                    pass
            try:
                question_attempts = await self._get_question_attempt_count(
                    quiz_run_id=quiz_run_id,
                    question_id=question.id,
                )
            except Exception as _att_exc:
                print(
                    f"⚠️ QuizRun {quiz_run_id} Q{question_number}: "
                    f"attempt count check failed ({_att_exc}); treating as 1 to continue.",
                    flush=True,
                )
                try:
                    await self.session.rollback()
                except Exception:
                    pass
                question_attempts = 1

            print(
                f"📊 QuizRun {quiz_run_id} Q{question_number}: "
                f"unique attempts={question_attempts}"
            )

            if question_attempts == 0:
                zero_attempt_streak += 1

                print(
                    f"⚠️ QuizRun {quiz_run_id} Q{question_number}: "
                    f"zero-attempt streak={zero_attempt_streak}/3"
                )

                if zero_attempt_streak >= 3:
                    await self._auto_stop_quiz(
                        quiz_run_id=quiz_run_id,
                        chat_id=chat_id,
                        message_thread_id=message_thread_id,
                        question_number=question_number,
                        attempt_count=0,
                        reason=(
                            "3 consecutive questions received "
                            "zero attempts."
                        ),
                    )
                    # Exit the question loop, but continue through the
                    # shared finalization, leaderboard, and PDF report.
                    break

            else:
                zero_attempt_streak = 0

            # Update the same LIVE SCOREBOARD after each question.
            # The scoreboard itself decides whether a dedicated
            # /setliveleaderboard topic is configured.
            live_message_id = await self._update_live_leaderboard(
                quiz_run_id=quiz_run_id,
                chat_id=chat_id,
                total_questions=total_questions,
                quiz_title=_display_quiz_title(quiz.title),
                fallback_message_id=live_message_id,
                current_question=question_number,
            )

            print(
                f"✅ QuizRun {quiz_run_id} Q{question_number}: scoreboard updated"
            )

            quiz_run.live_leaderboard_message_id = live_message_id
            await self.session.commit()

            # Give Telegram a moment to deliver the result message
            # before sending the next poll.
            if index < total_questions - 1:
                print(f"⏳ QuizRun {quiz_run_id} Q{question_number}: waiting 1s before next poll")
                await asyncio.sleep(1)
                print(f"➡️ QuizRun {quiz_run_id}: moving to Q{question_number + 1}")

        # If every question failed verification, finish cleanly instead of
        # raising and marking the whole AutoQuiz as a crashed run.
        if not created_mappings:
            print(
                f"⚠️ QuizRun {quiz_run_id}: no questions passed validation; "
                "finishing cleanly without publishing a poll.",
                flush=True,
            )
            try:
                await self.bot.send_message(
                    chat_id=chat_id,
                    message_thread_id=message_thread_id,
                    text=(
                        "⚠️ This quiz had no questions that passed verification. "
                        "No polls were published. The owner has received the "
                        "question review alerts."
                    ),
                )
            except Exception as notice_exc:
                print(
                    f"QUIZ_EMPTY_NOTICE_FAILED run={quiz_run_id}: {notice_exc}",
                    flush=True,
                )

        # All remaining questions completed or were safely skipped.
        quiz_run.status = "finished"
        quiz_run.ended_at = datetime.utcnow()
        await self.session.commit()
        await save_run_state(
            quiz_run_id,
            question_index=total_questions,
            phase="finished",
        )

        # PollAnswerHandler writes answers using another DB session.
        # Close the old session and create a fresh one so all final
        # leaderboard queries can see the latest committed answers.
        await self.session.close()
        self.session = SessionLocal()

        # Show final leaderboard in the quiz group.
        from sqlalchemy import select
        from app.models.quiz_attempt import QuizAttempt
        from app.models.question_response import QuestionResponse
        from app.models.quiz_poll_mapping import QuizPollMapping
        from app.models.user import User

        # PollAnswerHandler may commit attempts slightly after the
        # final poll/result is delivered. Retry before declaring
        # that there are no participants.
        import logging

        leaderboard_rows = []

        for leaderboard_try in range(1, 6):
            leaderboard_result = await self.session.execute(
                select(QuizAttempt, User)
                .join(User, User.id == QuizAttempt.user_id)
                .where(
                    QuizAttempt.quiz_run_id == quiz_run_id
                )
            )

            leaderboard_rows = leaderboard_result.all()

            logging.getLogger(__name__).warning(
                "FINAL LEADERBOARD DEBUG run_id=%s try=%s rows=%s",
                quiz_run_id,
                leaderboard_try,
                len(leaderboard_rows),
            )

            if leaderboard_rows:
                break

            if leaderboard_try < 5:
                await asyncio.sleep(1)
                await self.session.close()
                self.session = SessionLocal()

        for debug_attempt, debug_user in leaderboard_rows:
            logging.getLogger(__name__).warning(
                "FINAL LEADERBOARD ROW run_id=%s attempt_id=%s user_id=%s score=%s",
                debug_attempt.quiz_run_id,
                debug_attempt.id,
                debug_attempt.user_id,
                debug_attempt.score,
            )

        # Credit each participant's final score once per completed quiz run.
        # The wallet event key prevents duplicate rewards on retries.
        try:
            for wallet_attempt, wallet_user in leaderboard_rows:
                await apply_wallet_delta(
                    session=self.session,
                    chat_id=int(chat_id),
                    user_id=int(wallet_attempt.user_id),
                    source_type="quiz",
                    source_id=str(quiz_run_id),
                    delta=int(wallet_attempt.score or 0),
                )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logging.getLogger(__name__).exception(
                "QuizRun %s: wallet reward credit failed",
                quiz_run_id,
            )
            raise

        # Count attempted questions for every participant.
        attempted_result = await self.session.execute(
            select(
                QuestionResponse.attempt_id,
                QuestionResponse.id,
            )
            .join(
                QuizAttempt,
                QuizAttempt.id == QuestionResponse.attempt_id,
            )
            .where(
                QuizAttempt.quiz_run_id == quiz_run_id,
            )
        )

        attempted_by_attempt = {}

        for attempt_id, response_id in attempted_result.all():
            attempted_by_attempt[attempt_id] = (
                attempted_by_attempt.get(attempt_id, 0) + 1
            )

        # Calculate total answer time for every participant.
        timing_result = await self.session.execute(
            select(
                QuizAttempt.id,
                QuizPollMapping.created_at,
                QuestionResponse.answered_at,
            )
            .join(
                QuestionResponse,
                QuestionResponse.attempt_id == QuizAttempt.id,
            )
            .join(
                QuizPollMapping,
                (
                    QuizPollMapping.question_id
                    == QuestionResponse.question_id
                )
                & (
                    QuizPollMapping.quiz_run_id
                    == quiz_run_id
                ),
            )
            .where(
                QuizAttempt.quiz_run_id == quiz_run_id,
            )
        )

        timing_rows = timing_result.all()

        total_time_by_attempt = {}

        for (
            attempt_id,
            poll_created_at,
            answered_at,
        ) in timing_rows:
            if poll_created_at is None or answered_at is None:
                continue

            seconds = max(
                0.0,
                (
                    answered_at - poll_created_at
                ).total_seconds(),
            )

            seconds = min(
                seconds,
                float(quiz_run.seconds_per_question),
            )

            total_time_by_attempt[attempt_id] = (
                total_time_by_attempt.get(attempt_id, 0.0)
                + seconds
            )

        def format_final_time(seconds):
            seconds = max(
                0.0,
                float(seconds or 0.0),
            )

            if seconds < 60:
                if seconds < 10:
                    return f"{seconds:.2f}s"
                return f"{seconds:.1f}s"

            minutes = int(seconds // 60)
            remaining = seconds - (minutes * 60)

            return f"{minutes}m {remaining:04.1f}s"

        def display_name(user):
            if user.username:
                return f"@{user.username}"
            if user.first_name:
                return user.first_name
            return f"User {user.id}"

        # Same points -> lower total answer time ranks higher.
        leaderboard_rows.sort(
            key=lambda row: (
                -int(row[0].score or 0),
                total_time_by_attempt.get(
                    row[0].id,
                    float("inf"),
                ),
                -int(row[0].correct_answers or 0),
                row[0].id,
            )
        )

        # Load the Question model without adding another module import.
        Question = __import__(
            "app.models.question",
            fromlist=["Question"],
        ).Question

        # ELISHA_FINAL_LB_ALERT_STYLE_MERGED_CHEM_V7
        from sqlalchemy import text as _lb_sql_text

        chapter_result = await self.session.execute(
            select(Question.chapter)
            .where(
                Question.quiz_id == quiz.id,
                Question.chapter.is_not(None),
            )
            .distinct()
        )
        chapter_names = [
            chapter.strip()
            for chapter in chapter_result.scalars().all()
            if chapter and chapter.strip()
        ]
        unique_chapters = list(dict.fromkeys(chapter_names))

        chap_to_subj: dict[str, str] = {}
        if unique_chapters:
            try:
                qb_rows = await self.session.execute(
                    _lb_sql_text(
                        "SELECT DISTINCT chapter, subject FROM question_bank "
                        "WHERE subject IS NOT NULL AND chapter IS NOT NULL"
                    )
                )
                for qb_c, qb_s in qb_rows.all():
                    if qb_c and qb_s:
                        chap_to_subj[str(qb_c).strip().casefold()] = str(qb_s).strip()
            except Exception:
                pass

        def _lb_unify_subj(raw_s: str) -> str:
            low = str(raw_s or "").strip().lower()
            if "chem" in low:
                return "CHEMISTRY"
            if "phys" in low:
                return "PHYSICS"
            if "bot" in low:
                return "BOTANY"
            if "zoo" in low:
                return "ZOOLOGY"
            if "bio" in low:
                return "BIOLOGY"
            if "math" in low:
                return "MATHEMATICS"
            return str(raw_s or "MIXED").strip().upper()

        def _lb_subj_icon(u_subj: str) -> str:
            return {
                "CHEMISTRY": "🧪",
                "PHYSICS": "⚛️",
                "BOTANY": "🌿",
                "ZOOLOGY": "🧬",
                "BIOLOGY": "🌿",
                "MATHEMATICS": "📐",
            }.get(u_subj, "📘")

        fallback_raw_subj = str(
            getattr(quiz_run, "subject", None) or getattr(quiz, "subject", None) or "Mixed"
        ).strip()
        grouped_lb: dict[str, list[str]] = {}
        for ch_name in unique_chapters:
            mapped_s = chap_to_subj.get(ch_name.casefold()) or fallback_raw_subj
            u_s = _lb_unify_subj(mapped_s)
            grouped_lb.setdefault(u_s, [])
            if ch_name not in grouped_lb[u_s]:
                grouped_lb[u_s].append(ch_name)

        syllabus_sections: list[str] = []
        for u_s, ch_list in grouped_lb.items():
            icon = _lb_subj_icon(u_s)
            ch_inner = "\n".join(f"{idx}. {html.escape(c)}" for idx, c in enumerate(ch_list, start=1))
            syllabus_sections.append(
                f"{icon} <b>{html.escape(u_s)}</b>\n<blockquote expandable>{ch_inner}</blockquote>"
            )

        syllabus_block_html = ("\n\n".join(syllabus_sections) + "\n\n") if syllabus_sections else ""

        leaderboard_text = (
            "◇ <b>FINAL LEADERBOARD</b> ◇\n\n"
            + syllabus_block_html
            + "━━━━━━━━━━━━━━━━━━━━\n\n"
        )

        medals = ["🥇", "🥈", "🥉"]
        rank_labels = ["CHAMPION", "RUNNER-UP", "3RD PLACE"]

        if leaderboard_rows:
            for rank, (attempt, user) in enumerate(leaderboard_rows[:3], start=1):
                attempted = attempted_by_attempt.get(attempt.id, 0)
                correct = int(attempt.correct_answers or 0)
                accuracy = round(correct / attempted * 100) if attempted else 0
                score = int(attempt.score or 0)

                leaderboard_text += (
                    f"{medals[rank - 1]} <b>{rank_labels[rank - 1]}</b>\n"
                    f"{mention_html(user.id, display_name(user))}\n"
                    f"<b>{score} pts</b>  ·  {accuracy}% acc\n"
                )

                if rank > 1:
                    previous_score = int(leaderboard_rows[rank - 2][0].score or 0)
                    gap = max(0, previous_score - score)
                    if gap:
                        leaderboard_text += f"<i>{gap} behind the top</i>\n"
                leaderboard_text += "\n"

            if len(leaderboard_rows) > 3:
                leaderboard_text += "<b>Also in the running</b>\n"
                for rank, (attempt, user) in enumerate(leaderboard_rows[3:20], start=4):
                    attempted = attempted_by_attempt.get(attempt.id, 0)
                    correct = int(attempt.correct_answers or 0)
                    accuracy = round(correct / attempted * 100) if attempted else 0
                    score = int(attempt.score or 0)
                    leaderboard_text += (
                        f"{rank}. {mention_html(user.id, display_name(user))} — "
                        f"{score} pts  ({accuracy}% acc)\n"
                    )

                remaining = max(0, len(leaderboard_rows) - 20)
                if remaining:
                    leaderboard_text += f"…and {remaining} more participants\n"

            leaderboard_text += (
                "\n◆ <i>The board resets next quiz — climb it.</i>\n\n"
                "📊 Curious how you did? /profile has your full breakdown."
            )
        else:
            leaderboard_text += "No participants recorded yet.\n\n"
            leaderboard_text += "Participants: 0"

        # LIVE topic: standalone Top-3 congratulations.
        # This does NOT replace the LIVE leaderboard.
        # ---------------------------------------------------------
        if leaderboard_rows:
            live_congrats_lines = [
                "࿐ ࿔*:･ 🏆 Give it up for today's stars! ✺",
                _display_quiz_title(quiz.title),
                "｡･:*:･ﾟ★",
                "",
            ]

            congrats_labels = [
                "🏆 Today's Legend",
                "⚡ Right on Their Heels",
                "🔥 Bringing the Heat",
            ]

            for rank, (attempt, user) in enumerate(
                leaderboard_rows[:3],
                start=1,
            ):
                live_congrats_lines.extend([
                    f"{medals[rank - 1]} {congrats_labels[rank - 1]}",
                    f"     {display_name(user)} — "
                    f"{int(attempt.score or 0)} pts",
                ])

            live_congrats_lines.extend([
                "",
                "Great going, everyone — see you at the next quiz! 🎯",
            ])

            await self._send_live_topic_message(
                chat_id,
                "\n".join(live_congrats_lines),
                parse_mode="HTML",
            )

        # Telegram message limit protection.
        leaderboard_chunks = []
        current_chunk = ""

        for line in leaderboard_text.splitlines(True):
            if (
                current_chunk
                and len(current_chunk) + len(line) > 3900
            ):
                leaderboard_chunks.append(
                    current_chunk.rstrip()
                )
                current_chunk = ""

            current_chunk += line

        if current_chunk.strip():
            leaderboard_chunks.append(
                current_chunk.rstrip()
            )

        # Final leaderboard Telegram call with retry protection.
        for chunk in leaderboard_chunks:
            kwargs = {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
            }

            if message_thread_id is not None:
                kwargs["message_thread_id"] = message_thread_id

            for retry_attempt in range(10):
                try:
                    await self.bot.send_message(**kwargs)
                    break

                except RetryAfter as exc:
                    wait = (
                        int(
                            getattr(
                                exc,
                                "retry_after",
                                5,
                            )
                        )
                        + 1
                    )

                    print(
                        f"⏳ Final leaderboard flood control: "
                        f"waiting {wait}s "
                        f"(attempt {retry_attempt + 1}/10)"
                    )

                    await asyncio.sleep(wait)

                except (NetworkError, TimedOut) as exc:
                    wait = min(
                        2 ** retry_attempt,
                        20,
                    )

                    print(
                        f"⚠️ Final leaderboard network error: "
                        f"{exc} — retrying in {wait}s "
                        f"(attempt {retry_attempt + 1}/10)"
                    )

                    await asyncio.sleep(wait)

            else:
                print(
                    f"⚠️ QuizRun {quiz_run_id}: "
                    "final leaderboard chunk could not be "
                    "sent after 10 retries."
                )

        # AUTO_QUIZ_RUN_PDF_REPORT_V1: send report after final leaderboard.
        try:
            from app.services.quiz_run_pdf_report import send_quiz_run_pdf_report
            await send_quiz_run_pdf_report(
                bot=self.bot,
                session=self.session,
                quiz_run_id=quiz_run_id,
                quiz=quiz,
                questions=questions,
                leaderboard_rows=leaderboard_rows,
                chat_id=chat_id,
                message_thread_id=message_thread_id,
            )
        except Exception:
            logging.getLogger(__name__).exception(
                "QuizRun %s: PDF report failed; quiz remains finished.",
                quiz_run_id,
            )

        return created_mappings

from telegram import Update
from telegram.error import TelegramError
from html import escape
import asyncio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.points_wallet import apply_wallet_delta
from app.repositories.quiz_attempt_repository import QuizAttemptRepository
from app.repositories.question_response_repository import QuestionResponseRepository
from app.repositories.quiz_poll_mapping_repository import QuizPollMappingRepository
from app.repositories.user_repository import UserRepository
from app.services.quiz_attempt_service import QuizAttemptService
from app.services.question_response_service import QuestionResponseService
from app.services.quiz_poll_mapping_service import QuizPollMappingService
from app.services.quiz_run_poll_launcher import QuizRunPollLauncher


CORRECT_POINTS = 4
WRONG_POINTS = -1


async def _delete_drip_result_after(bot, chat_id: int, message_id: int):
    await asyncio.sleep(5)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except TelegramError as exc:
        print(
            f"⚠️ Drip result deletion failed "
            f"(chat_id={chat_id}, message_id={message_id}): {exc}"
        )


async def _handle_drip_poll_answer(poll_answer, context) -> bool:
    """Handle Quiz Library Drip polls without changing normal quiz scoring."""
    poll_id = str(poll_answer.poll_id).strip()
    if not poll_id:
        return False

    selected_option = None
    if poll_answer.option_ids:
        selected_option = chr(ord("A") + poll_answer.option_ids[0])

    # Drip tables are created before the first Drip poll is sent. A single
    # lookup keeps ordinary quiz answers fast and avoids a write on every poll.
    tracking = None
    # A user may answer immediately after Telegram posts the poll. The drip
    # loop now writes tracking before pinning, but allow a brief retry to cover
    # the tiny send-poll/database-commit race without losing the result message.
    for attempt in range(4):
        try:
            async with SessionLocal() as session:
                result = await session.execute(text("""
                    SELECT chat_id, message_thread_id, question_text, correct_option
                    FROM drip_poll_tracking WHERE poll_id = :poll_id
                """), {"poll_id": poll_id})
                tracking = result.mappings().first()
        except SQLAlchemyError:
            # Drip has not been enabled yet, so its tracking table may not exist.
            return False
        if tracking is not None:
            break
        if attempt < 3:
            await asyncio.sleep(0.12)

    if tracking is None:
        return False

    # Telegram can send an empty option list when a user retracts an answer.
    if selected_option is None:
        return True

    correct = selected_option == str(tracking["correct_option"]).upper()
    points = CORRECT_POINTS if correct else WRONG_POINTS
    async with SessionLocal() as session:
        result = await session.execute(text("""
            INSERT OR IGNORE INTO drip_poll_answers
                (poll_id, user_id, selected_option, is_correct, points)
            VALUES (:poll_id, :user_id, :selected, :correct, :points)
        """), {
            "poll_id": poll_id,
            "user_id": poll_answer.user.id,
            "selected": selected_option,
            "correct": int(correct),
            "points": points,
        })
        inserted = result.rowcount == 1

        # The unique poll/user answer and wallet event commit together.
        if inserted:
            await apply_wallet_delta(
                session=session,
                chat_id=int(tracking["chat_id"]),
                user_id=int(poll_answer.user.id),
                source_type="drip",
                source_id=poll_id,
                delta=points,
            )

        await session.commit()

    # One award/result per user per question, even if they tap/change repeatedly.
    if not inserted:
        return True

    user = poll_answer.user
    display_name = " ".join(x for x in (user.first_name, user.last_name) if x).strip()
    display_name = display_name or user.username or f"User {user.id}"
    safe_name = escape(display_name)
    status = "✅ Correct" if correct else "❌ Incorrect"
    points_text = f"+{points}" if points > 0 else str(points)
    # Daily total for Drip Practice only. The result must not reveal either
    # the selected option or the correct option.
    async with SessionLocal() as session:
        total_result = await session.execute(text("""
            SELECT COALESCE(SUM(points), 0)
            FROM drip_poll_answers
            WHERE user_id = :user_id
              AND date(created_at, 'localtime') = date('now', 'localtime')
        """), {"user_id": user.id})
        today_total = int(total_result.scalar_one() or 0)

    message = (
        f"👤 <a href=\"tg://user?id={user.id}\">{safe_name}</a>\n"
        f"{status} · <b>{points_text} points</b>\n"
        f"🏆 Today's total score: <b>{today_total} points</b>"
    )
    kwargs = {
        "chat_id": int(tracking["chat_id"]),
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if tracking["message_thread_id"] is not None:
        kwargs["message_thread_id"] = int(tracking["message_thread_id"])
    try:
        sent = await context.bot.send_message(**kwargs)
        context.application.create_task(
            _delete_drip_result_after(context.bot, sent.chat_id, sent.message_id),
            name=f"drip-result-delete-{sent.message_id}",
        )
    except TelegramError as exc:
        print(f"⚠️ Could not send Drip result for poll {poll_id}: {exc}")
    return True


async def handle_poll_answer(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    poll_answer = update.poll_answer

    if poll_answer is None:
        return

    user = poll_answer.user
    poll_id = str(poll_answer.poll_id).strip()

    if not poll_id:
        return

    # Route only tracked All-Day Quiz polls to their dedicated scorer.
    # If scoring a tracked All-Day poll fails, do not fall through to the
    # normal quiz scorer; that could hide the failure or misroute the answer.
    try:
        from app.handlers.all_day_quiz import (
            handle_all_day_poll_answer,
            is_all_day_poll,
        )
        is_all_day = await is_all_day_poll(poll_id)
    except Exception as exc:
        # A database/lookup failure is not proof that this is a normal poll.
        # Avoid potentially double-scoring an All-Day answer while the tracking
        # store is unavailable; log it for diagnosis instead.
        print(f"⚠️ All-Day Quiz poll lookup failed; normal scoring skipped for poll {poll_id}: {exc}")
        return

    if is_all_day is None:
        print(f"⚠️ Ambiguous poll {poll_id} during All-Day send; normal scoring skipped.")
        return

    if is_all_day:
        try:
            await handle_all_day_poll_answer(poll_answer, context)
        except Exception as exc:
            print(f"⚠️ All-Day Quiz answer handler failed; normal scoring skipped: {exc}")
        return

    # Drip Practice polls are sourced directly from Quiz Library and use their
    # own idempotent point/result flow; leave normal quiz polls untouched.
    if await _handle_drip_poll_answer(poll_answer, context):
        return

    selected_option = None

    if poll_answer.option_ids:
        selected_option = chr(
            ord("A") + poll_answer.option_ids[0]
        )

    async with SessionLocal() as session:
        mapping_repository = QuizPollMappingRepository(session)
        mapping_service = QuizPollMappingService(mapping_repository)

        # Telegram can deliver poll_answer immediately after the poll
        # is created, before the launcher commits the poll mapping.
        # Retry briefly to avoid losing the answer because of this race.
        mapping = None

        for attempt_number in range(5):
            mapping = await mapping_service.get_by_poll_id(
                poll_id
            )

            if mapping is not None:
                break

            if attempt_number < 4:
                import asyncio
                await asyncio.sleep(0.25)

        if mapping is None:
            print(
                f"⚠️ Poll answer received for unknown poll: {poll_id}"
            )
            return

        user_repository = UserRepository(session)

        await user_repository.get_or_create(
            user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

        attempt_repository = QuizAttemptRepository(session)
        attempt_service = QuizAttemptService(attempt_repository)

        quiz_run_id = mapping.quiz_run_id

        # Get total question count from the run.
        from app.services.quiz_poll_service import QuizPollService

        poll_service = QuizPollService(session)
        questions = await poll_service.get_questions(quiz_run_id)

        total_questions = len(questions)

        attempt = await attempt_service.start_attempt(
            quiz_run_id=quiz_run_id,
            user_id=user.id,
            total_questions=total_questions,
        )

        question_repository = poll_service.question_repository

        question = await question_repository.get_by_id(
            mapping.question_id
        )

        if question is None:
            return

        correct_option = question.correct_option.upper()

        is_correct = (
            selected_option is not None
            and selected_option == correct_option
        )

        response_repository = QuestionResponseRepository(session)
        response_service = QuestionResponseService(
            response_repository
        )

        existing = await response_repository.get_by_attempt_and_question(
            attempt_id=attempt.id,
            question_id=mapping.question_id,
        )

        if existing is not None:
            return

        await response_service.record_response(
            attempt_id=attempt.id,
            question_id=mapping.question_id,
            selected_option=selected_option,
            is_correct=is_correct,
        )

        if is_correct:
            attempt.score += CORRECT_POINTS
            attempt.correct_answers += 1
        else:
            attempt.score += WRONG_POINTS

        await session.commit()


        print(
            f"📝 Answer recorded: "
            f"user={user.id} "
            f"run={quiz_run_id} "
            f"question={mapping.question_id} "
            f"answer={selected_option} "
            f"correct={is_correct} "
            f"score={attempt.score}"
        )

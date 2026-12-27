from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

from datetime import datetime

import asyncio
import os
import random
import tempfile
from pathlib import Path

from sqlalchemy import text, select
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID
from app.db.session import SessionLocal
from app.models.group import Group
from app.models.quiz import Quiz
from app.models.question import Question
from app.models.quiz_run import QuizRun
from app.repositories.group_repository import GroupRepository
from app.services.quiz_run_service import QuizRunService
from app.repositories.quiz_run_repository import QuizRunRepository
from app.services.quiz_run_poll_launcher import QuizRunPollLauncher


PREFIX = "qc:"
COUNTS = (5, 10, 15, 20, 30)
TIMERS = (15, 30, 45, 60, 90)


def _keyboard(rows):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=f"{PREFIX}{value}")]
        for label, value in rows
    ])


async def quizcard_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if (not _elisha_is_owner(user.id)):
        await msg.reply_text("🔒 /quizcard is owner-only.")
        return

    context.user_data["quizcard"] = {}
    async with SessionLocal() as session:
        groups = await GroupRepository(session).list_approved()

    if not groups:
        await msg.reply_text("❌ No approved groups are available.")
        return

    rows = [
        (f"👥 {g.title[:45]}", f"group:{g.id}")
        for g in groups
    ]
    await msg.reply_text(
        "🧠 QuizCard — Select destination group:",
        reply_markup=_keyboard(rows),
    )


async def quizcard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not query or not user:
        return
    if (not _elisha_is_owner(user.id)):
        await query.answer("Owner only.", show_alert=True)
        return

    await query.answer()
    data = query.data or ""
    if not data.startswith(PREFIX):
        return
    action = data[len(PREFIX):]
    state = context.user_data.setdefault("quizcard", {})

    try:
        if action.startswith("group:"):
            group_id = int(action.split(":", 1)[1])
            async with SessionLocal() as session:
                result = await session.execute(
                    select(Group).where(
                        Group.id == group_id,
                        Group.is_approved.is_(True),
                    )
                )
                group = result.scalar_one_or_none()
                if group is None:
                    await query.edit_message_text("❌ Group is not approved or no longer exists.")
                    return
                state.update(
                    group_id=group.id,
                    group_title=group.title,
                    thread_id=group.quiz_thread_id,
                )
                result = await session.execute(text("""
                    SELECT subject, COUNT(*) AS n
                    FROM question_bank
                    GROUP BY subject
                    HAVING COUNT(*) > 0
                    ORDER BY subject
                """))
                subjects = result.fetchall()

            if not subjects:
                await query.edit_message_text("❌ Question library is empty.")
                return
            state["subjects"] = [r.subject for r in subjects]
            await query.edit_message_text(
                f"Group: {group.title}\nSelect subject:",
                reply_markup=_keyboard([
                    (f"{r.subject} ({r.n})", f"subject:{i}")
                    for i, r in enumerate(subjects)
                ]),
            )
            return

        if action.startswith("subject:"):
            i = int(action.split(":", 1)[1])
            subject = state["subjects"][i]
            async with SessionLocal() as session:
                result = await session.execute(text("""
                    SELECT chapter, COUNT(*) AS n
                    FROM question_bank
                    WHERE subject = :subject
                    GROUP BY chapter
                    ORDER BY chapter
                """), {"subject": subject})
                chapters = result.fetchall()
            if not chapters:
                await query.edit_message_text("❌ No chapters found for this subject.")
                return
            state["subject"] = subject
            state["chapters"] = [r.chapter for r in chapters]
            await query.edit_message_text(
                f"Subject: {subject}\nSelect chapter:",
                reply_markup=_keyboard([
                    (f"{r.chapter} ({r.n})", f"chapter:{i}")
                    for i, r in enumerate(chapters)
                ]),
            )
            return

        if action.startswith("chapter:"):
            i = int(action.split(":", 1)[1])
            chapter = state["chapters"][i]
            state["chapter"] = chapter
            async with SessionLocal() as session:
                result = await session.execute(text("""
                    SELECT COUNT(*) FROM question_bank
                    WHERE subject=:subject AND chapter=:chapter
                """), {"subject": state["subject"], "chapter": chapter})
                available = int(result.scalar_one())
            state["available"] = available
            rows = [
                (f"{n} questions", f"count:{n}")
                for n in COUNTS if n <= available
            ]
            if available:
                rows.append((f"All available ({available})", f"count:{available}"))
            await query.edit_message_text(
                f"{state['subject']} · {chapter}\nAvailable: {available}\nSelect question count:",
                reply_markup=_keyboard(rows),
            )
            return

        if action.startswith("count:"):
            count = int(action.split(":", 1)[1])
            if count < 1 or count > state.get("available", 0):
                await query.edit_message_text("❌ Invalid question count. Run /quizcard again.")
                return
            state["count"] = count
            await query.edit_message_text(
                f"Questions: {count}\nSelect timer per question:",
                reply_markup=_keyboard([
                    (f"{n} seconds", f"timer:{n}") for n in TIMERS
                ]),
            )
            return

        if action.startswith("timer:"):
            seconds = int(action.split(":", 1)[1])
            if seconds not in TIMERS:
                await query.edit_message_text("❌ Invalid timer.")
                return
            state["seconds"] = seconds
            await query.edit_message_text(
                "⚠️ Confirm QuizCard launch\n\n"
                f"Group: {state['group_title']}\n"
                f"Subject: {state['subject']}\n"
                f"Chapter: {state['chapter']}\n"
                f"Questions: {state['count']}\n"
                f"Timer: {seconds}s\n\n"
                "Next stage will publish image cards and quiz polls.",
                reply_markup=_keyboard([
                    ("✅ Create & Start", "confirm"),
                    ("❌ Cancel", "cancel"),
                ]),
            )
            return

        if action == "cancel":
            context.user_data.pop("quizcard", None)
            await query.edit_message_text("QuizCard cancelled.")
            return

        if action == "confirm":
            required = (
                "group_id", "group_title", "thread_id",
                "subject", "chapter", "count", "seconds",
            )
            if any(key not in state for key in required):
                await query.edit_message_text(
                    "⚠️ Selection expired. Run /quizcard again."
                )
                context.user_data.pop("quizcard", None)
                return

            group_id = int(state["group_id"])
            subject = str(state["subject"])
            chapter = str(state["chapter"])
            count = int(state["count"])
            seconds = int(state["seconds"])
            thread_id = state["thread_id"]

            if count < 1 or count > 200 or seconds not in TIMERS:
                await query.edit_message_text("⚠️ Invalid selection.")
                context.user_data.pop("quizcard", None)
                return

            async with SessionLocal() as session:
                group_result = await session.execute(
                    select(Group).where(
                        Group.id == group_id,
                        Group.is_approved.is_(True),
                    )
                )
                group = group_result.scalar_one_or_none()
                if group is None:
                    await query.edit_message_text(
                        "❌ Destination group is no longer approved."
                    )
                    context.user_data.pop("quizcard", None)
                    return

                result = await session.execute(text("""
                    SELECT id, subject, chapter, question_text,
                           option_a, option_b, option_c, option_d,
                           correct_option, explanation, image_file_id
                    FROM question_bank
                    WHERE subject = :subject AND chapter = :chapter
                    ORDER BY RANDOM()
                    LIMIT :limit
                """), {
                    "subject": subject,
                    "chapter": chapter,
                    "limit": count,
                })
                bank_rows = result.mappings().all()

                valid_rows = []
                for row in bank_rows:
                    options = [
                        row["option_a"], row["option_b"],
                        row["option_c"], row["option_d"],
                    ]
                    answer = str(row["correct_option"] or "").strip().upper()
                    if (
                        row["question_text"]
                        and all(isinstance(x, str) and x.strip() for x in options)
                        and all(len(x) <= 100 for x in options)
                        and len(str(row["question_text"]).strip()) <= 250
                        and answer in ("A", "B", "C", "D")
                    ):
                        valid_rows.append(row)

                if len(valid_rows) < count:
                    await query.edit_message_text(
                        f"❌ Only {len(valid_rows)} valid questions found; "
                        f"{count} required. No quiz was created."
                    )
                    context.user_data.pop("quizcard", None)
                    return

                quiz = Quiz(
                    title=f"QuizCard — {chapter}"[:255],
                    subject=subject,
                    description="QuizCard question-bank run",
                    target_chat_id=group_id,
                    target_thread_id=thread_id,
                    status="published",
                )
                session.add(quiz)
                await session.flush()

                for row in valid_rows:
                    session.add(Question(
                        quiz_id=quiz.id,
                        question_text=str(row["question_text"]).strip(),
                        option_a=row["option_a"],
                        option_b=row["option_b"],
                        option_c=row["option_c"],
                        option_d=row["option_d"],
                        correct_option=str(row["correct_option"]).strip().upper(),
                        explanation=row["explanation"],
                        chapter=chapter,
                        image_file_id=row["image_file_id"],
                    ))

                await session.flush()
                run = QuizRun(
                    quiz_id=quiz.id,
                    status="running",
                    target_chat_id=group_id,
                    target_thread_id=thread_id,
                    subject=subject,
                    seconds_per_question=seconds,
                    started_at=datetime.utcnow(),
                )
                session.add(run)
                await session.commit()
                run_id = run.id

            context.user_data.pop("quizcard", None)
            await query.edit_message_text(
                f"🚀 QuizCard started!\n\n"
                f"Group: {group.title}\n"
                f"Subject: {subject}\n"
                f"Chapter: {chapter}\n"
                f"Questions: {count}\n"
                f"Timer: {seconds}s\n\n"
                "Image cards and native quiz polls will be posted. "
                "Group mute is disabled for this QuizCard run."
            )

            async def run_quizcard():
                async with SessionLocal() as launch_session:
                    launcher = QuizRunPollLauncher(
                        launch_session, context.bot
                    )
                    await launcher.launch(
                        quiz_run_id=run_id,
                        chat_id=group_id,
                        message_thread_id=thread_id,
                        mute_group=False,
                        card_mode=True,
                    )

            context.application.create_task(
                run_quizcard(),
                name=f"quizcard-{run_id}",
            )
            return

        await query.edit_message_text("Unknown action. Run /quizcard again.")

    except (ValueError, IndexError, KeyError) as exc:
        print(f"QuizCard callback input error: {type(exc).__name__}: {exc}")
        try:
            await query.edit_message_text("⚠️ Selection expired or invalid. Run /quizcard again.")
        except Exception:
            pass
    except Exception as exc:
        print(f"QuizCard callback error: {type(exc).__name__}: {exc}")
        try:
            await query.edit_message_text("⚠️ QuizCard menu failed. Check bot logs.")
        except Exception:
            pass


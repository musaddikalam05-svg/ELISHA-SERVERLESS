from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ConversationHandler,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

from sqlalchemy import select, or_

from app.db.session import SessionLocal
from app.models.quiz_run import QuizRun
from app.models.quiz import Quiz
from app.models.group import Group
from app.services.quiz_run_service import QuizRunService


IST = ZoneInfo("Asia/Kolkata")
OWNER_ID = 8949872235

TQ_QUIZ = 1
TQ_GROUP = 2
TQ_TIME = 3
TQ_SECONDS = 4


def today_bounds():
    now = datetime.now(IST)
    start = datetime.combine(now.date(), time.min)
    end = start + timedelta(days=1)
    return start, end


async def todayquiz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or (not _elisha_is_owner(update.effective_user.id)):
        return ConversationHandler.END

    start, end = today_bounds()

    async with SessionLocal() as session:
        result = await session.execute(
            select(QuizRun, Quiz)
            .join(Quiz, Quiz.id == QuizRun.quiz_id)
            .where(
                or_(
                    (
                        QuizRun.scheduled_at.is_not(None)
                        & (QuizRun.scheduled_at >= start)
                        & (QuizRun.scheduled_at < end)
                    ),
                    QuizRun.started_at.is_not(None),
                    QuizRun.ended_at.is_not(None),
                )
            )
            .order_by(QuizRun.id.desc())
        )

        rows = list(result.all())

    utc_today = datetime.utcnow().date()

    seen = set()
    items = []

    for run, quiz in rows:
        relevant = False

        if run.scheduled_at and run.scheduled_at.date() == start.date():
            relevant = True

        if run.started_at and run.started_at.date() == utc_today:
            relevant = True

        if run.ended_at and run.ended_at.date() == utc_today:
            relevant = True

        if not relevant or quiz.id in seen:
            continue

        seen.add(quiz.id)
        items.append((run, quiz))

    if not items:
        await update.message.reply_text(
            '📭 No existing quizzes found for today.'
        )
        return ConversationHandler.END

    keyboard = []

    for run, quiz in items:
        title = (
            getattr(quiz, "title", None)
            or getattr(quiz, "name", None)
            or f"Quiz #{quiz.id}"
        )

        keyboard.append([
            InlineKeyboardButton(
                f"#{quiz.id} • {title} • {run.status}",
                callback_data=f"tq_quiz:{quiz.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton("❌ Cancel", callback_data="tq_cancel")
    ])

    await update.message.reply_text(
        "📚 TODAY QUIZ RESCHEDULE\n\n"
        'Existing quiz select.\n'
        'Quiz/questions same rahenge — only NEW QuizRun banega.',
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

    return TQ_QUIZ


async def tq_quiz_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or (not _elisha_is_owner(query.from_user.id)):
        return ConversationHandler.END

    await query.answer()

    if query.data == "tq_cancel":
        await query.edit_message_text("❌ TodayQuiz cancelled.")
        return ConversationHandler.END

    quiz_id = int(query.data.split(":", 1)[1])
    context.user_data["todayquiz_quiz_id"] = quiz_id

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(
                Group.is_approved == True,
                Group.is_bot_admin == True,
            ).order_by(Group.id.asc())
        )
        groups = list(result.scalars().all())

    keyboard = []

    for group in groups:
        chat_id = getattr(group, "chat_id", None)

        if chat_id is None:
            chat_id = getattr(group, "telegram_id", None)

        if chat_id is None:
            continue

        name = (
            getattr(group, "title", None)
            or getattr(group, "name", None)
            or str(chat_id)
        )

        keyboard.append([
            InlineKeyboardButton(
                str(name),
                callback_data=f"tq_group:{chat_id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton("❌ Cancel", callback_data="tq_cancel")
    ])

    if len(keyboard) == 1:
        await query.edit_message_text(
            '❌ No valid group destination found.'
        )
        return ConversationHandler.END

    await query.edit_message_text(
        '👥 Select a group:',
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

    return TQ_GROUP


async def tq_group_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or (not _elisha_is_owner(query.from_user.id)):
        return ConversationHandler.END

    await query.answer()

    if query.data == "tq_cancel":
        await query.edit_message_text("❌ TodayQuiz cancelled.")
        return ConversationHandler.END

    chat_id = int(query.data.split(":", 1)[1])
    context.user_data["todayquiz_target_chat_id"] = chat_id

    await query.edit_message_text(
        '⏰ Enter the new time.\n\n'
        "Examples:\n"
        "8:30 PM\n"
        "20:30\n"
        "8 PM\n\n"
        'Only future times for today are allowed.'
    )

    return TQ_TIME


async def tq_time_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or (not _elisha_is_owner(update.effective_user.id)):
        return ConversationHandler.END

    raw = update.message.text.strip().upper()
    parsed = None

    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
        try:
            parsed = datetime.strptime(raw, fmt).time()
            break
        except ValueError:
            pass

    if parsed is None:
        await update.message.reply_text(
            "❌ Time format invalid.\nExample: 8:30 PM ya 20:30"
        )
        return TQ_TIME

    now = datetime.now(IST)

    scheduled = datetime.combine(now.date(), parsed)
    scheduled = scheduled.replace(tzinfo=None)
    current = now.replace(tzinfo=None)

    if scheduled <= current:
        await update.message.reply_text(
            "❌ That time has already passed.\n"
            "Enter a time later today."
        )
        return TQ_TIME

    context.user_data["todayquiz_scheduled_at"] = scheduled

    await update.message.reply_text(
        "⏱️ Enter seconds per question.\n"
        "Allowed: 5–600 seconds."
    )

    return TQ_SECONDS


async def tq_seconds_received(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or (not _elisha_is_owner(update.effective_user.id)):
        return ConversationHandler.END

    try:
        seconds = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text(
            '❌ Please enter numbers only. Example: 45'
        )
        return TQ_SECONDS

    if seconds < 5 or seconds > 600:
        await update.message.reply_text(
            '❌ Seconds must be between 5 and 600.'
        )
        return TQ_SECONDS

    quiz_id = context.user_data.get("todayquiz_quiz_id")
    chat_id = context.user_data.get("todayquiz_target_chat_id")
    scheduled_at = context.user_data.get("todayquiz_scheduled_at")

    if not quiz_id or not chat_id or not scheduled_at:
        await update.message.reply_text(
            '❌ Session data expired. Please run /todayquiz again.'
        )
        return ConversationHandler.END

    async with SessionLocal() as session:
        result = await session.execute(
            select(Quiz).where(Quiz.id == quiz_id)
        )
        quiz = result.scalar_one_or_none()

        if quiz is None:
            await update.message.reply_text(
                f"❌ Quiz #{quiz_id} not found."
            )
            return ConversationHandler.END

        service = QuizRunService(session)

        new_run = await service.create_run(
            quiz_id=quiz.id,
            scheduled_at=scheduled_at,
            seconds_per_question=seconds,
            status="scheduled",
            subject=getattr(quiz, "subject", None),
            target_chat_id=chat_id,
            target_thread_id=None,
        )

        await session.commit()

    context.user_data.clear()

    await update.message.reply_text(
        "✅ NEW QUIZ RUN SCHEDULED\n\n"
        f"📚 Quiz: #{quiz.id}\n"
        f"🆕 Run ID: #{new_run.id}\n"
        f"⏰ Time: {scheduled_at.strftime('%I:%M %p')}\n"
        f"⏱️ Seconds/Q: {seconds}\n"
        f"👥 Chat ID: {chat_id}\n\n"
        "♻️ Same Quiz + same questions reused.\n"
        "🆕 Existing QuizRun untouched.\n"
        "🚀 Scheduler automatically launch karega."
    )

    return ConversationHandler.END


async def tq_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(
            "❌ TodayQuiz cancelled."
        )

    context.user_data.clear()
    return ConversationHandler.END


todayquiz_handler = ConversationHandler(
    entry_points=[
        CommandHandler("todayquiz", todayquiz_command),
    ],
    states={
        TQ_QUIZ: [
            CallbackQueryHandler(
                tq_quiz_selected,
                pattern=r"^tq_(?:quiz:\d+|cancel)$",
            ),
        ],
        TQ_GROUP: [
            CallbackQueryHandler(
                tq_group_selected,
                pattern=r"^tq_(?:group:-?\d+|cancel)$",
            ),
        ],
        TQ_TIME: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                tq_time_received,
            ),
        ],
        TQ_SECONDS: [
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                tq_seconds_received,
            ),
        ],
    },
    fallbacks=[
        CommandHandler("cancel", tq_cancel),
        CallbackQueryHandler(
            tq_cancel,
            pattern=r"^tq_cancel$",
        ),
    ],
    allow_reentry=True,
)

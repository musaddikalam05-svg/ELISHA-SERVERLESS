from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import random
from datetime import datetime, timedelta

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.group import Group
from app.models.quiz import Quiz
from app.models.question import Question
from app.repositories.quiz_run_repository import QuizRunRepository
from app.services.quiz_run_service import QuizRunService
from app.services.quiz_run_poll_launcher import QuizRunPollLauncher


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

LIBRARY_COUNT = 1
LIBRARY_TIMER = 2
LIBRARY_DATE = 3
LIBRARY_TIME = 4
LIBRARY_GROUP = 5
LIBRARY_PREVIEW = 6


def state(context):
    return context.user_data.setdefault("library_quiz", {})


def clear_state(context):
    context.user_data.pop("library_quiz", None)
    context.user_data.pop("library_waiting", None)


def cancel_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="library_quiz_cancel",
            )
        ]
    ])


async def library_quiz_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    if (not _elisha_is_owner(query.from_user.id)):
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if not data.startswith("library_quiz_start:"):
        return ConversationHandler.END

    try:
        question_id = int(
            data.removeprefix("library_quiz_start:")
        )
    except ValueError:
        await query.edit_message_text(
            "❌ Invalid library question."
        )
        return ConversationHandler.END

    async with SessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT subject, chapter
                FROM question_bank
                WHERE id = :id
                """
            ),
            {"id": question_id},
        )

        row = result.first()

    if row is None:
        await query.edit_message_text(
            "❌ Library question no longer exists."
        )
        return ConversationHandler.END

    subject = (row[0] or "").strip()
    chapter = (row[1] or "").strip()

    if not subject or not chapter:
        await query.edit_message_text(
            "❌ Invalid subject/chapter."
        )
        return ConversationHandler.END

    # --------------------------------------------------------
    # LIBRARY MULTI-CHAPTER HANDOFF
    # The schedule selector stores selected chapter pairs as:
    # ["Subject|Chapter", ...]
    # Preserve them BEFORE clearing the quiz state.
    # --------------------------------------------------------
    multi_chapters = list(
        context.user_data.get(
            "library_schedule_chapters",
            []
        )
    )

    # Keep only valid unique Subject|Chapter pairs.
    cleaned_multi_chapters = []

    for item in multi_chapters:
        if not isinstance(item, str) or "|" not in item:
            continue

        selected_subject, selected_chapter = item.split(
            "|",
            1,
        )

        selected_subject = selected_subject.strip()
        selected_chapter = selected_chapter.strip()

        if not selected_subject or not selected_chapter:
            continue

        pair = f"{selected_subject}|{selected_chapter}"

        if pair not in cleaned_multi_chapters:
            cleaned_multi_chapters.append(pair)

    data = state(context)
    data.clear()

    if cleaned_multi_chapters:
        data["multi_chapters"] = cleaned_multi_chapters
        data["subject"] = "Multiple Subjects"
        data["chapter"] = (
            f"{len(cleaned_multi_chapters)} selected chapters"
        )
    else:
        data["subject"] = subject
        data["chapter"] = chapter

    await query.edit_message_text(
        f"<b>{subject}</b>\n"
        f"<b>{chapter}</b>\n\n"
        'How would you like to proceed with this quiz?',
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🚀 Start Quiz",
                    callback_data="library_mode:start",
                ),
                InlineKeyboardButton(
                    "📅 Schedule Quiz",
                    callback_data="library_mode:schedule",
                ),
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="library_quiz_cancel",
                )
            ],
        ]),
    )

    return LIBRARY_COUNT


async def library_mode(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        clear_state(context)

        await query.edit_message_text(
            "❌ Library quiz cancelled."
        )

        return ConversationHandler.END

    if data == "library_mode:start":
        state(context)["mode"] = "start"

    elif data == "library_mode:schedule":
        state(context)["mode"] = "schedule"

    else:
        return LIBRARY_COUNT

    await query.edit_message_text(
        "🔢 <b>Questions kitne?</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "5",
                    callback_data="library_count:5",
                ),
                InlineKeyboardButton(
                    "10",
                    callback_data="library_count:10",
                ),
                InlineKeyboardButton(
                    "20",
                    callback_data="library_count:20",
                ),
            ],
            [
                InlineKeyboardButton(
                    "30",
                    callback_data="library_count:30",
                ),
                InlineKeyboardButton(
                    "50",
                    callback_data="library_count:50",
                ),
                InlineKeyboardButton(
                    "✏️ Custom",
                    callback_data="library_count:custom",
                ),
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="library_quiz_cancel",
                )
            ],
        ]),
    )

    return LIBRARY_COUNT


async def library_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        clear_state(context)

        await query.edit_message_text(
            "❌ Library quiz cancelled."
        )

        return ConversationHandler.END

    if not data.startswith("library_count:"):
        return LIBRARY_COUNT

    value = data.removeprefix("library_count:")

    if value == "custom":
        context.user_data["library_waiting"] = "custom_count"

        await query.edit_message_text(
            "✏️ <b>Custom Question Count</b>\n\n"
            'Enter a number between 1 and 2000.\n\n'
            "Example: <code>75</code>",
            parse_mode="HTML",
            reply_markup=cancel_keyboard(),
        )

        return LIBRARY_COUNT

    try:
        count = int(value)
    except ValueError:
        await query.answer(
            "Invalid count.",
            show_alert=True,
        )
        return LIBRARY_COUNT

    return await set_count(
        update,
        context,
        count,
        query,
    )


async def library_count_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    message = update.effective_message

    if message is None:
        return LIBRARY_COUNT

    if context.user_data.get("library_waiting") != "custom_count":
        return LIBRARY_COUNT

    try:
        count = int(
            (message.text or "").strip()
        )
    except ValueError:
        await message.reply_text(
            '⚠️ Please enter numbers only. Example: 75'
        )
        return LIBRARY_COUNT

    if not 1 <= count <= 2000:
        await message.reply_text(
            '⚠️ Count must be between 1 and 2000.'
        )
        return LIBRARY_COUNT

    context.user_data.pop("library_waiting", None)

    return await set_count(
        update,
        context,
        count,
        None,
    )


async def set_count(
    update,
    context,
    count,
    query,
) -> int:
    data = state(context)

    subject = data["subject"]
    chapter = data["chapter"]

    # --------------------------------------------------------
    # MULTI-CHAPTER QUESTION POOL
    # --------------------------------------------------------
    multi_chapters = data.get("multi_chapters", [])

    async with SessionLocal() as session:

        if multi_chapters:
            conditions = []
            params = {}

            for index, pair in enumerate(multi_chapters):
                selected_subject, selected_chapter = pair.split(
                    "|",
                    1,
                )

                conditions.append(
                    f"(subject = :ms{index} AND chapter = :mc{index})"
                )

                params[f"ms{index}"] = selected_subject
                params[f"mc{index}"] = selected_chapter

            pool_sql = " OR ".join(conditions)

            result = await session.execute(
                text(
                    f"""
                    SELECT COUNT(*)
                    FROM question_bank
                    WHERE {pool_sql}
                    """
                ),
                params,
            )

        else:
            result = await session.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM question_bank
                    WHERE subject = :subject
                      AND chapter = :chapter
                    """
                ),
                {
                    "subject": subject,
                    "chapter": chapter,
                },
            )

        available = int(
            result.scalar() or 0
        )

    if available == 0:
        message = (
            '❌ No questions are available in this chapter.'
        )

        if query is not None:
            await query.edit_message_text(message)
        else:
            await update.effective_message.reply_text(
                message
            )

        clear_state(context)

        return ConversationHandler.END

    if count > available:
        message = (
            "⚠️ <b>Not enough questions</b>\n\n"
            f"{subject}\n"
            f"{chapter}\n\n"
            f"Available: <b>{available}</b>\n"
            f"Requested: <b>{count}</b>\n\n"
            'Duplicate questions will not be used.'
        )

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⬅️ Choose Again",
                    callback_data="library_back_count",
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="library_quiz_cancel",
                )
            ],
        ])

        if query is not None:
            await query.edit_message_text(
                message,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        else:
            await update.effective_message.reply_text(
                message,
                parse_mode="HTML",
                reply_markup=keyboard,
            )

        return LIBRARY_COUNT

    data["count"] = count

    await show_timer(
        update,
        context,
        query,
    )

    return LIBRARY_TIMER


async def show_timer(
    update,
    context,
    query,
):
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "30 sec",
                callback_data="library_timer:30",
            ),
            InlineKeyboardButton(
                "45 sec",
                callback_data="library_timer:45",
            ),
            InlineKeyboardButton(
                "60 sec",
                callback_data="library_timer:60",
            ),
        ],
        [
            InlineKeyboardButton(
                "75 sec",
                callback_data="library_timer:75",
            ),
            InlineKeyboardButton(
                "90 sec",
                callback_data="library_timer:90",
            ),
            InlineKeyboardButton(
                "120 sec",
                callback_data="library_timer:120",
            ),
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="library_quiz_cancel",
            )
        ],
    ])

    message = (
        "⏱️ <b>Timer</b>\n\n"
        f"📝 Questions: <b>{state(context)['count']}</b>\n\n"
        'Select seconds per question:'
    )

    if query is not None:
        await query.edit_message_text(
            message,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    else:
        await update.effective_message.reply_text(
            message,
            parse_mode="HTML",
            reply_markup=keyboard,
        )


async def library_timer(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        clear_state(context)

        await query.edit_message_text(
            "❌ Library quiz cancelled."
        )

        return ConversationHandler.END

    if not data.startswith("library_timer:"):
        return LIBRARY_TIMER

    try:
        seconds = int(
            data.removeprefix("library_timer:")
        )
    except ValueError:
        await query.answer(
            "Invalid timer.",
            show_alert=True,
        )
        return LIBRARY_TIMER

    if not 5 <= seconds <= 600:
        await query.answer(
            "Invalid timer.",
            show_alert=True,
        )
        return LIBRARY_TIMER

    state(context)["seconds"] = seconds

    if state(context)["mode"] == "start":
        return await show_groups(
            update,
            context,
            query,
        )

    await query.edit_message_text(
        "📅 <b>Select Date</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "📅 Today",
                    callback_data="library_date:today",
                ),
                InlineKeyboardButton(
                    "📅 Tomorrow",
                    callback_data="library_date:tomorrow",
                ),
            ],
            [
                InlineKeyboardButton(
                    "✏️ Custom Date",
                    callback_data="library_date:custom",
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ Cancel",
                    callback_data="library_quiz_cancel",
                )
            ],
        ]),
    )

    return LIBRARY_DATE


async def library_back_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return LIBRARY_COUNT

    await query.answer()

    data = state(context)

    return await set_count(
        update,
        context,
        data.get("count", 10),
        query,
    )


async def library_cancel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is not None:
        await query.answer()

        await query.edit_message_text(
            "❌ Library quiz cancelled."
        )

    clear_state(context)

    return ConversationHandler.END




async def library_date(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        return await library_cancel(update, context)

    if not data.startswith("library_date:"):
        return LIBRARY_DATE

    value = data.removeprefix("library_date:")

    now = datetime.now()

    if value == "today":
        selected = now.date()

    elif value == "tomorrow":
        selected = (now + timedelta(days=1)).date()

    elif value == "custom":
        context.user_data["library_waiting"] = "custom_date"

        await query.edit_message_text(
            "✏️ <b>Custom Date</b>\n\n"
            "Format:\n"
            "<code>DD-MM-YYYY</code>\n\n"
            "Example: <code>06-10-2026</code>",
            parse_mode="HTML",
            reply_markup=cancel_keyboard(),
        )

        return LIBRARY_DATE

    else:
        return LIBRARY_DATE

    state(context)["date"] = selected

    await show_time_selection(
        update,
        context,
        query,
    )

    return LIBRARY_TIME


async def library_date_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    message = update.effective_message

    if message is None:
        return LIBRARY_DATE

    if context.user_data.get("library_waiting") != "custom_date":
        return LIBRARY_DATE

    value = (message.text or "").strip()

    try:
        selected = datetime.strptime(
            value,
            "%d-%m-%Y",
        ).date()

    except ValueError:
        await message.reply_text(
            "⚠️ Invalid date.\n"
            "Format: DD-MM-YYYY\n"
            "Example: 06-10-2026"
        )
        return LIBRARY_DATE

    if selected < datetime.now().date():
        await message.reply_text(
            '⚠️ You cannot select a past date.'
        )
        return LIBRARY_DATE

    context.user_data.pop(
        "library_waiting",
        None,
    )

    state(context)["date"] = selected

    await show_time_selection(
        update,
        context,
        None,
    )

    return LIBRARY_TIME


async def show_time_selection(
    update,
    context,
    query,
):
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "06:00 PM",
                callback_data="library_time:18:00",
            ),
            InlineKeyboardButton(
                "06:30 PM",
                callback_data="library_time:18:30",
            ),
        ],
        [
            InlineKeyboardButton(
                "07:00 PM",
                callback_data="library_time:19:00",
            ),
            InlineKeyboardButton(
                "07:30 PM",
                callback_data="library_time:19:30",
            ),
        ],
        [
            InlineKeyboardButton(
                "08:00 PM",
                callback_data="library_time:20:00",
            ),
            InlineKeyboardButton(
                "09:00 PM",
                callback_data="library_time:21:00",
            ),
        ],
        [
            InlineKeyboardButton(
                "✏️ Custom Time",
                callback_data="library_time:custom",
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="library_quiz_cancel",
            )
        ],
    ])

    message = (
        "⏰ <b>Select Time</b>\n\n"
        f"📅 {state(context)['date'].strftime('%d-%m-%Y')}\n\n"
        'All times are in IST.'
    )

    if query is not None:
        await query.edit_message_text(
            message,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    else:
        await update.effective_message.reply_text(
            message,
            parse_mode="HTML",
            reply_markup=keyboard,
        )


async def library_time(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        return await library_cancel(update, context)

    if not data.startswith("library_time:"):
        return LIBRARY_TIME

    value = data.removeprefix("library_time:")

    if value == "custom":
        context.user_data["library_waiting"] = "custom_time"

        await query.edit_message_text(
            "✏️ <b>Custom Time</b>\n\n"
            "Format: <code>HH:MM</code>\n"
            "Example: <code>18:45</code>\n\n"
            "24-hour format • IST",
            parse_mode="HTML",
            reply_markup=cancel_keyboard(),
        )

        return LIBRARY_TIME

    try:
        selected_time = datetime.strptime(
            value,
            "%H:%M",
        ).time()
    except ValueError:
        await query.answer(
            "Invalid time.",
            show_alert=True,
        )
        return LIBRARY_TIME

    state(context)["time"] = selected_time

    return await show_groups(
        update,
        context,
        query,
    )


async def library_time_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    message = update.effective_message

    if message is None:
        return LIBRARY_TIME

    if context.user_data.get("library_waiting") != "custom_time":
        return LIBRARY_TIME

    value = (message.text or "").strip()

    try:
        selected_time = datetime.strptime(
            value,
            "%H:%M",
        ).time()
    except ValueError:
        await message.reply_text(
            "⚠️ Invalid time.\n"
            "Format: HH:MM\n"
            "Example: 18:45"
        )
        return LIBRARY_TIME

    context.user_data.pop(
        "library_waiting",
        None,
    )

    state(context)["time"] = selected_time

    return await show_groups(
        update,
        context,
        None,
    )


async def show_groups(
    update,
    context,
    query,
) -> int:
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(
                Group.is_approved.is_(True),
                Group.is_bot_admin.is_(True),
            )
            .order_by(Group.title)
        )

        groups = result.scalars().all()

    if not groups:
        message = (
            '❌ No approved groups are available.'
        )

        if query is not None:
            await query.edit_message_text(message)
        else:
            await update.effective_message.reply_text(
                message
            )

        clear_state(context)

        return ConversationHandler.END

    buttons = []

    for group in groups:
        buttons.append([
            InlineKeyboardButton(
                f"👥 {group.title}",
                callback_data=f"library_group:{group.id}",
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "❌ Cancel",
            callback_data="library_quiz_cancel",
        )
    ])

    message = (
        "👥 <b>Select Group</b>\n\n"
        'Which group should receive this quiz?'
    )

    markup = InlineKeyboardMarkup(buttons)

    if query is not None:
        await query.edit_message_text(
            message,
            parse_mode="HTML",
            reply_markup=markup,
        )
    else:
        await update.effective_message.reply_text(
            message,
            parse_mode="HTML",
            reply_markup=markup,
        )

    return LIBRARY_GROUP


async def library_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer()

    data = query.data or ""

    if data == "library_quiz_cancel":
        return await library_cancel(update, context)

    if not data.startswith("library_group:"):
        return LIBRARY_GROUP

    try:
        group_id = int(
            data.removeprefix("library_group:")
        )
    except ValueError:
        await query.answer(
            "Invalid group.",
            show_alert=True,
        )
        return LIBRARY_GROUP

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(
                Group.id == group_id
            )
        )

        group = result.scalar_one_or_none()

    if group is None:
        await query.answer(
            "Group not found.",
            show_alert=True,
        )
        return LIBRARY_GROUP

    state(context)["group_id"] = group.id
    state(context)["group_title"] = group.title
    state(context)["thread_id"] = group.quiz_thread_id

    return await show_preview(
        update,
        context,
        query,
    )


async def show_preview(
    update,
    context,
    query,
) -> int:
    data = state(context)

    mode = data["mode"]

    mode_text = (
        "🚀 Start Now"
        if mode == "start"
        else "📅 Scheduled"
    )

    schedule_text = "Immediately"

    if mode == "schedule":
        schedule_text = (
            f"{data['date'].strftime('%d-%m-%Y')} "
            f"{data['time'].strftime('%H:%M')} IST"
        )

    multi_chapters = data.get("multi_chapters", [])

    if multi_chapters:
        chapter_lines = []

        for pair in multi_chapters:
            selected_subject, selected_chapter = pair.split(
                "|",
                1,
            )

            chapter_lines.append(
                f"• {selected_subject} — {selected_chapter}"
            )

        selected_text = "\n".join(chapter_lines)

        selection_block = (
            f"<b>Selected Chapters ({len(multi_chapters)})</b>\n"
            f"{selected_text}\n"
        )
    else:
        selection_block = (
            f"Subject: <b>{data['subject']}</b>\n"
            f"Chapter: <b>{data['chapter']}</b>\n"
        )

    message = (
        "👀 <b>FINAL QUIZ PREVIEW</b>\n\n"
        f"{selection_block}"
        f"📝 Questions: <b>{data['count']}</b>\n"
        f"⏱️ Timer: <b>{data['seconds']} sec/Q</b>\n"
        f"👥 Group: <b>{data['group_title']}</b>\n"
        f"▶️ Mode: <b>{mode_text}</b>\n"
        f"📅 Time: <b>{schedule_text}</b>\n\n"
        "Questions will be copied from the master Library.\n"
        "Master questions will not be modified."
    )

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Confirm",
                callback_data="library_confirm",
            ),
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="library_quiz_cancel",
            ),
        ],
    ])

    if query is not None:
        await query.edit_message_text(
            message,
            parse_mode="HTML",
            reply_markup=markup,
        )
    else:
        await update.effective_message.reply_text(
            message,
            parse_mode="HTML",
            reply_markup=markup,
        )

    return LIBRARY_PREVIEW


async def library_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> int:
    query = update.callback_query

    if query is None:
        return ConversationHandler.END

    await query.answer(
        "Creating quiz..."
    )

    data = state(context)

    subject = data["subject"]
    chapter = data["chapter"]
    count = int(data["count"])
    multi_chapters = data.get("multi_chapters", [])

    async with SessionLocal() as session:

        if multi_chapters:
            conditions = []
            params = {}

            for index, pair in enumerate(multi_chapters):
                selected_subject, selected_chapter = pair.split(
                    "|",
                    1,
                )

                conditions.append(
                    f"(subject = :cs{index} AND chapter = :cc{index})"
                )

                params[f"cs{index}"] = selected_subject
                params[f"cc{index}"] = selected_chapter

            pool_sql = " OR ".join(conditions)
            params["limit"] = count

            result = await session.execute(
                text(
                    f"""
                    SELECT
                        id,
                        subject,
                        chapter,
                        question_text,
                        option_a,
                        option_b,
                        option_c,
                        option_d,
                        correct_option,
                        explanation,
                        image_file_id,
                        topic,
                        difficulty,
                        exam_type,
                        question_format
                    FROM question_bank
                    WHERE {pool_sql}
                    ORDER BY RANDOM()
                    LIMIT :limit
                    """
                ),
                params,
            )

        else:
            result = await session.execute(
                text(
                    """
                    SELECT
                        id,
                        subject,
                        chapter,
                        question_text,
                        option_a,
                        option_b,
                        option_c,
                        option_d,
                        correct_option,
                        explanation,
                        image_file_id,
                        topic,
                        difficulty,
                        exam_type,
                        question_format
                    FROM question_bank
                    WHERE subject = :subject
                      AND chapter = :chapter
                    ORDER BY RANDOM()
                    LIMIT :limit
                    """
                ),
                {
                    "subject": subject,
                    "chapter": chapter,
                    "limit": count,
                },
            )

        rows = result.mappings().all()

        if len(rows) < count:
            await query.edit_message_text(
                '❌ The required number of questions is not available.'
            )
            clear_state(context)
            return ConversationHandler.END

        if multi_chapters:
            quiz_title = (
                f"{len(multi_chapters)} Chapters — Library Quiz"
            )

            quiz_description = (
                "Library multi-chapter quiz • "
                + " | ".join(multi_chapters)
            )

        else:
            quiz_title = f"{chapter} — Library Quiz"
            quiz_description = (
                f"Library quiz • {chapter}"
            )

        quiz = Quiz(
            title=quiz_title,
            subject=subject,
            description=quiz_description,
            target_chat_id=data["group_id"],
            target_thread_id=data.get("thread_id"),
            status="draft",
        )

        session.add(quiz)

        await session.flush()

        for row in rows:
            session.add(
                Question(
                    quiz_id=quiz.id,
                    question_text=(
                        f"📚 {row.get('topic') or row['chapter']}  •  "
                        f"{str(row.get('difficulty') or 'medium').upper()}  •  "
                        f"{row.get('exam_type') or 'NEET'}\n\n"
                        f"{row['question_text']}"
                    ),
                    option_a=row["option_a"],
                    option_b=row["option_b"],
                    option_c=row["option_c"],
                    option_d=row["option_d"],
                    correct_option=row["correct_option"],
                    explanation=row["explanation"],
                    chapter=row["chapter"],
                    image_file_id=row["image_file_id"],
                )
            )

        scheduled_at = None

        if data["mode"] == "schedule":
            scheduled_at = datetime.combine(
                data["date"],
                data["time"],
            )

        run_service = QuizRunService(
            QuizRunRepository(session)
        )

        quiz_run = await run_service.create_run(
            quiz.id,
            scheduled_at=scheduled_at,
            seconds_per_question=data["seconds"],
            status=(
                "scheduled"
                if data["mode"] == "schedule"
                else "scheduled"
            ),
            subject=subject,
        )

        await session.commit()

        quiz_id = quiz.id
        run_id = quiz_run.id
        group_id = data["group_id"]
        thread_id = data.get("thread_id")

    if data["mode"] == "start":
        try:
            async with SessionLocal() as launch_session:
                launcher = QuizRunPollLauncher(
                    session=launch_session,
                    bot=context.bot,
                )

                await launcher.launch(
                    quiz_run_id=run_id,
                    chat_id=group_id,
                    message_thread_id=thread_id,
                )

            if multi_chapters:
                selection_summary = (
                    f"{len(multi_chapters)} selected chapters"
                )
            else:
                selection_summary = (
                    f"{subject}\n"
                    f"{chapter}"
                )

            await query.edit_message_text(
                "✅ <b>Quiz Started!</b>\n\n"
                f"{selection_summary}\n"
                f"📝 {count} questions\n"
                f"🆔 Quiz: <code>{quiz_id}</code>\n"
                f"🆔 Run: <code>{run_id}</code>",
                parse_mode="HTML",
            )

        except Exception as exc:
            await query.edit_message_text(
                "⚠️ Quiz create ho gaya, "
                "but an error occurred while starting.\n\n"
                f"Quiz ID: <code>{quiz_id}</code>\n"
                f"Run ID: <code>{run_id}</code>\n\n"
                f"<code>{str(exc)[:700]}</code>",
                parse_mode="HTML",
            )

    else:
        if multi_chapters:
            selection_summary = (
                f"{len(multi_chapters)} selected chapters"
            )
        else:
            selection_summary = (
                f"{subject}\n"
                f"{chapter}"
            )

        await query.edit_message_text(
            "✅ <b>Quiz Scheduled!</b>\n\n"
            f"{selection_summary}\n"
            f"📝 {count} questions\n"
            f"📅 {data['date'].strftime('%d-%m-%Y')}\n"
            f"⏰ {data['time'].strftime('%H:%M')} IST\n"
            f"👥 {data['group_title']}\n\n"
            f"🆔 Quiz: <code>{quiz_id}</code>\n"
            f"🆔 Run: <code>{run_id}</code>",
            parse_mode="HTML",
        )

    clear_state(context)

    return ConversationHandler.END


# Final state wiring additions.
# These are merged into the ConversationHandler below by replacing
# the temporary builder at the bottom of PART 1.


def build_library_quiz_handler():
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                library_quiz_start,
                pattern=r"^library_quiz_start:",
            ),
        ],
        states={
            LIBRARY_COUNT: [
                CallbackQueryHandler(
                    library_mode,
                    pattern=r"^library_mode:(start|schedule)$",
                ),
                CallbackQueryHandler(
                    library_count,
                    pattern=r"^library_count:(5|10|20|30|50|custom)$",
                ),
                CallbackQueryHandler(
                    library_back_count,
                    pattern=r"^library_back_count$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    library_count_text,
                ),
            ],

            LIBRARY_TIMER: [
                CallbackQueryHandler(
                    library_timer,
                    pattern=r"^library_timer:\d+$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
            ],

            LIBRARY_DATE: [
                CallbackQueryHandler(
                    library_date,
                    pattern=r"^library_date:(today|tomorrow|custom)$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    library_date_text,
                ),
            ],

            LIBRARY_TIME: [
                CallbackQueryHandler(
                    library_time,
                    pattern=r"^library_time:(\d{1,2}:\d{2}|custom)$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    library_time_text,
                ),
            ],

            LIBRARY_GROUP: [
                CallbackQueryHandler(
                    library_group,
                    pattern=r"^library_group:-?\d+$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
            ],

            LIBRARY_PREVIEW: [
                CallbackQueryHandler(
                    library_confirm,
                    pattern=r"^library_confirm$",
                ),
                CallbackQueryHandler(
                    library_cancel,
                    pattern=r"^library_quiz_cancel$",
                ),
            ],
        },

        fallbacks=[
            CallbackQueryHandler(
                library_cancel,
                pattern=r"^library_quiz_cancel$",
            ),
        ],

        allow_reentry=True,
    )

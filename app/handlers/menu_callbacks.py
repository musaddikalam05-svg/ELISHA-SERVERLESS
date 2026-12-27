from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import html
import os
from html import escape as html_escape
import io
from PIL import Image, ImageDraw, ImageFont, ImageOps
from sqlalchemy import select
from sqlalchemy import text
from sqlalchemy import case
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ForceReply
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.handlers.antispam_controls import (
    get_antispam_enabled, get_banned_word_count, toggle_antispam,
)
from app.handlers.join_captcha import get_join_captcha_summary_label
from app.handlers.sticker_delete_mode import (
    get_group_sticker_state, set_group_sticker_state,
    get_group_emoji_state, set_group_emoji_state,
    get_topic_sticker_enabled, set_topic_sticker_enabled,
    get_saved_topics,
)
from app.models.group import Group
from app.models.question import Question
from app.models.quiz import Quiz
from app.models.quiz_run import QuizRun
from app.models.quiz_attempt import QuizAttempt
from app.models.question_response import QuestionResponse
from app.models.night_mode_topic import NightModeTopic
from app.handlers.daymode_custom import build_quiet_button_panel
from app.services.quiet_mode_service import (
    format_minute as _format_quiet_minute,
    get_group_quiet_mode,
    send_quiet_mode_transition_banner,
    update_group_quiet_mode,
)
from app.models.emergency_mute_setting import EmergencyMuteSetting
from app.services.emergency_mute_service import (
    get_exempt_topic_ids,
    get_group_emergency_state,
    set_group_emergency_mute,
)
from app.services.total_silence_service import (
    get_total_silence_state,
    set_total_silence_state,
)
from app.models.group_topic_mute import GroupTopicMute
from app.models.user import User
from app.repositories.quiz_run_repository import QuizRunRepository
from app.services.quiz_run_service import QuizRunService
from app.services.quiz_run_poll_launcher import (
    QuizRunPollLauncher,
    get_active_quiz_task,
)
from app.repositories.bot_message_repository import BotMessageRepository
from app.handlers.quiz import send_scheduled_quiz_alert
from app.services.group_mute_permission import can_manage_group_mute
from app.services.group_service import GroupService
from app.services.library_generation_service import create_generation_job
from app.handlers.group_access import (
    refresh_topic_mute_cache,
    refresh_admin_status_cache,
    has_menu_access,
)

# Library chapter source of truth: EXACT same chapter list used by /newquiz
from app.handlers.quiz import CHAPTERS_BY_SUBJECT

OWNER_ID = 8949872235
PRIMARY_OWNER = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
# ELISHA_SETTINGS_RBAC_V92
from app.services.settings_rbac_pro import (
    NO_ACCESS_ALERT as _RBAC_NO_ACCESS_ALERT,
    can_manage_group_settings as _rbac_can_manage,
    enforce_parent_lock as _rbac_enforce_parent,
    enforce_toggle_lock as _rbac_enforce_toggle,
    extract_settings_group_id as _rbac_extract_gid,
    get_accessible_settings_groups as _rbac_accessible_groups,
    get_settings_actor_role as _rbac_actor_role,
    is_settings_callback as _rbac_is_settings_cb,
)
SPECIAL_USER_ID = 8426068937
IST = ZoneInfo("Asia/Kolkata")

# ELISHA_SETTINGS_TURBO_V95: 60s cache + strict 4s per-group timeout + enum-safe status check
_SETTINGS_GROUPS_CACHE_V95: dict[int, tuple[float, list]] = {}
_SETTINGS_GROUPS_TTL_V95 = 60.0


def _norm_member_status_v95(member) -> str:
    raw = getattr(member, "status", member)
    val = getattr(raw, "value", raw)
    s = str(val or "").strip().lower()
    return s.rsplit(".", 1)[-1] if "." in s else s


async def _get_live_settings_groups(bot, user_id: int | None = None, *, force_refresh: bool = False):
    """Return live groups accessible to `user_id` fast (<1s; cached <5ms) with strict per-group timeouts."""
    import time as _t95

    cache_key = int(user_id) if user_id is not None else -1
    now_m = _t95.monotonic()
    if not force_refresh:
        cached = _SETTINGS_GROUPS_CACHE_V95.get(cache_key)
        if cached and (now_m - cached[0]) < _SETTINGS_GROUPS_TTL_V95:
            return list(cached[1])

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).order_by(Group.title.asc())
        )
        stored_groups = list(result.scalars().all())

    if user_id is not None and not _elisha_is_owner(user_id):
        res_admin = await _rbac_accessible_groups(bot, int(user_id), stored_groups)
        _SETTINGS_GROUPS_CACHE_V95[cache_key] = (_t95.monotonic(), list(res_admin))
        if len(_SETTINGS_GROUPS_CACHE_V95) > 200:
            _SETTINGS_GROUPS_CACHE_V95.clear()
        return res_admin

    semaphore = asyncio.Semaphore(8)

    async def verify_group(group):
        async with semaphore:
            try:
                member = await asyncio.wait_for(
                    bot.get_chat_member(chat_id=group.id, user_id=bot.id),
                    timeout=4.0,
                )
            except Exception:
                return None
            status = _norm_member_status_v95(member)
            if status in ("creator", "owner", "administrator", "member"):
                return group
            if status == "restricted" and getattr(member, "is_member", False):
                return group
            return None

    try:
        raw_results = await asyncio.wait_for(
            asyncio.gather(*(verify_group(group) for group in stored_groups), return_exceptions=True),
            timeout=8.5,
        )
        live = [g for g in raw_results if g is not None and not isinstance(g, BaseException)]
    except asyncio.TimeoutError:
        live = list(stored_groups)

    if not live and stored_groups:
        live = list(stored_groups)

    ordered = sorted(live, key=lambda group: (getattr(group, "title", None) or "").casefold())
    _SETTINGS_GROUPS_CACHE_V95[cache_key] = (_t95.monotonic(), list(ordered))
    if len(_SETTINGS_GROUPS_CACHE_V95) > 200:
        _SETTINGS_GROUPS_CACHE_V95.clear()
    return ordered


async def scheduled_quizzes_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message

    if message is None:
        return

    if update.effective_user is None or (not _elisha_is_owner(update.effective_user.id)):
        return

    async with SessionLocal() as session:
        run_service = QuizRunService(
            QuizRunRepository(session)
        )
        runs = await run_service.list_scheduled()

        if not runs:
            await message.reply_text(
                "⏰ Upcoming scheduled quizzes\n\n"
                "No quizzes are currently scheduled."
            )
            return

        lines = ["⏰ Upcoming scheduled quizzes\n"]
        keyboard = []

        for quiz_run in runs:
            quiz_result = await session.execute(
                select(Quiz).where(
                    Quiz.id == quiz_run.quiz_id
                )
            )
            quiz = quiz_result.scalar_one_or_none()

            if quiz is None:
                continue

            group_title = "Unknown group"

            if quiz.target_chat_id is not None:
                group_result = await session.execute(
                    select(Group).where(
                        Group.id == quiz.target_chat_id
                    )
                )
                group = group_result.scalar_one_or_none()

                if group is not None:
                    group_title = group.title

            chapter_result = await session.execute(
                select(Question.chapter).where(
                    Question.quiz_id == quiz.id
                )
            )

            chapters = []

            for (chapter,) in chapter_result.all():
                if chapter and chapter not in chapters:
                    chapters.append(chapter)

            chapter_text = (
                " + ".join(chapters)
                if chapters
                else "Chapter not set"
            )

            question_count_result = await session.execute(
                select(func.count(Question.id)).where(
                    Question.quiz_id == quiz.id
                )
            )

            question_count = question_count_result.scalar_one()

            scheduled_at = quiz_run.scheduled_at

            if scheduled_at is not None:
                scheduled_ist = scheduled_at.replace(
                    tzinfo=IST
                )
                date_text = scheduled_ist.strftime("%-d %b")
                time_text = scheduled_ist.strftime(
                    "%I:%M %p"
                ).lstrip("0")
            else:
                date_text = "Not set"
                time_text = "Not set"

            lines.extend([
                f"✨ {group_title} ✨",
                "",
                f"#{quiz_run.id} — {date_text}, {time_text} IST",
                f"{chapter_text}",
                f"📝 {question_count} question(s)",
                f"⏱️ {quiz_run.seconds_per_question}s per question",
                "",
            ])

            keyboard.append([
                InlineKeyboardButton(
                    f"🔔 Ping #{quiz_run.id}",
                    callback_data=f"schedule_ping:{quiz_run.id}",
                ),
                InlineKeyboardButton(
                    f"🙂‍↔️ Cancel #{quiz_run.id}",
                    callback_data=f"schedule_cancel:{quiz_run.id}",
                ),
            ])

            keyboard.append([
                InlineKeyboardButton(
                    f"✏️ Rename #{quiz_run.id}",
                    callback_data=f"schedule_rename:{quiz_run.id}",
                )
            ])

        await message.reply_text(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(keyboard),
        )


def _chatty_ai_keyboard(group_id: int):
    # Build the Chatty AI keyboard from persisted per-group mode states.
    from app.services.group_ai_settings import get_group_ai_modes

    modes = get_group_ai_modes(group_id)

    def state(key):
        return "🟢" if modes.get(key) else "⚪"

    rows = [
        [
            InlineKeyboardButton(
                f"💬 Text AI Master: {'🟢 ON' if modes.get('text') else '🔴 OFF'}",
                callback_data=f"chatty_action:{group_id}:text",
            )
        ],
        [
            InlineKeyboardButton(
                f"{state('groupchatty')} GroupChatty",
                callback_data=f"chatty_action:{group_id}:groupchatty",
            ),
            InlineKeyboardButton(
                f"{state('roastmode')} RoastMode",
                callback_data=f"chatty_action:{group_id}:roastmode",
            ),
        ],
        [
            InlineKeyboardButton(
                f"{state('flirtmode')} FlirtMode",
                callback_data=f"chatty_action:{group_id}:flirtmode",
            ),
            InlineKeyboardButton(
                f"{state('ultraflirtmode')} UltraFlirt",
                callback_data=f"chatty_action:{group_id}:ultraflirtmode",
            ),
        ],
        [
            InlineKeyboardButton(
                f"{state('jumpin')} Jump-In",
                callback_data=f"chatty_action:{group_id}:jumpin",
            ),
            InlineKeyboardButton(
                f"{state('jumpinnudge')} Jump-In Nudge",
                callback_data=f"chatty_action:{group_id}:jumpinnudge",
            ),
        ],
        [
            InlineKeyboardButton(
                f"📂 Jump-In Nudge · ×2 {state('jumpin_nudge')}",
                callback_data=f"chatty_action:{group_id}:jumpin_nudge",
            )
        ],
        [
            InlineKeyboardButton(
                "🏠 Dashboard",
                callback_data=f"settings_group:{group_id}",
            )
        ],
    ]
    return InlineKeyboardMarkup(rows)


def _chatty_ai_panel_text(group_id: int) -> str:
    from app.services.group_ai_settings import get_group_ai_modes

    modes = get_group_ai_modes(group_id)
    active = next(
        (
            label
            for key, label in (
                ("ultraflirtmode", "💘 UltraFlirt"),
                ("flirtmode", "😘 FlirtMode"),
                ("roastmode", "🔥 RoastMode"),
                ("groupchatty", "🗣 GroupChatty"),
            )
            if modes.get(key)
        ),
        "🙂 Neutral",
    )
    return (
        "💬 <b>Chatty AI &amp; Personality</b>\n\n"
        f"• Master Text AI: <b>{'🟢 ON' if modes.get('text') else '🔴 OFF'}</b>\n"
        f"• Active Personality: <b>{active}</b>\n\n"
        "<i>Choose 1 personality mode at a time. Jump-In &amp; Nudge switches "
        "control unprompted group replies independently.</i>\n"
        "━━━━━━━━━━━━━━━━━━"
    )


# ELISHA_SETTINGS_RBAC_V92_1_SPINNER
async def menu_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    try:
        await _menu_callback_v92_1_impl(update, context)
    finally:
        _q_fin = getattr(update, "callback_query", None)
        if _q_fin is not None:
            try:
                await _q_fin.answer()
            except Exception:
                pass


async def _menu_callback_v92_1_impl(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    callback_data = query.data or ""
    _is_set_cb = _rbac_is_settings_cb(callback_data)
    _settings_rbac_ok = _elisha_is_owner(query.from_user.id)
    if _is_set_cb:
        _cb_gid = _rbac_extract_gid(callback_data)
        if _cb_gid is not None:
            _settings_rbac_ok = await _rbac_can_manage(context.bot, _cb_gid, query.from_user.id)
            if not _settings_rbac_ok:
                try:
                    await query.answer(_RBAC_NO_ACCESS_ALERT, show_alert=True)
                except Exception:
                    pass
                return
        elif not _settings_rbac_ok:
            _common_grps = await _get_live_settings_groups(context.bot, query.from_user.id)
            context.chat_data['_v95_prefetched_grps'] = _common_grps
            if not _common_grps:
                try:
                    await query.answer(_RBAC_NO_ACCESS_ALERT, show_alert=True)
                except Exception:
                    pass
                return
            _settings_rbac_ok = True
    else:
        if not has_menu_access(query.from_user.id):
            await query.answer(
                "🔒 You do not have menu access.",
                show_alert=True,
            )
            return
        try:
            await query.answer()
        except Exception as exc:
            error_text = str(exc).lower()
            if (
                "query is too old" not in error_text
                and "query id is invalid" not in error_text
                and "response timeout expired" not in error_text
            ):
                raise

    if query.data == "menu_quiz_polls":
        if (not _elisha_is_owner(query.from_user.id)):
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "📝 Create New Quiz",
                    callback_data="menu_quiz_generation",
                )
            ],
            [
                InlineKeyboardButton(
                    "▶️ Live Quiz",
                    callback_data="menu_live_quiz",
                ),
                InlineKeyboardButton(
                    "⏰ Schedule Quiz",
                    callback_data="menu_scheduling",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📈 Quiz Statistics",
                    callback_data="menu_stats",
                )
            ],
            [
                InlineKeyboardButton(
                    "🖼️ Option Photo Settings",
                    callback_data="poll_option_photos_menu",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔔 Tonight's Quiz",
                    callback_data="menu_scheduling",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data="menu_back",
                )
            ],
        ]

        await query.edit_message_text(
            "📊 Quiz & Polls\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Manage quizzes, live polls and schedules from here.\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return


    if query.data == "quiz_browse":
        # IMPORTANT:
        # Library subjects must ALWAYS match /newquiz subjects,
        # even when a subject currently has 0 questions.
        library_subjects = [
            "Physics",
            "Physical Chemistry",
            "Inorganic Chemistry",
            "Organic Chemistry",
            "Botany",
            "Zoology",
            "Mathematics",
        ]

        # Fetch current question counts from DB.
        subject_counts = {}

        async with SessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT subject, COUNT(*)
                    FROM question_bank
                    WHERE subject IS NOT NULL
                      AND subject != 'Mixed'
                      AND chapter IS NOT NULL
                      AND chapter != ''
                    GROUP BY subject
                """)
            )

            for subject_name, count in result.all():
                if subject_name:
                    subject_counts[str(subject_name).strip()] = int(count)

        # Keep all configured subjects visible, including 0 Q.
        subjects = [
            (subject, subject_counts.get(subject, 0))
            for subject in library_subjects
        ]

        keyboard = []

        for subject, count in subjects:
            keyboard.append([
                InlineKeyboardButton(
                    f"{subject} • {count} Q",
                    callback_data=f"library_subject:{subject}",
                )
            ])

        # ELISHA_DEEP_REASONING_AUTOGUARD_V11
        if query.from_user and _elisha_is_owner(query.from_user.id):
            keyboard.append([
                InlineKeyboardButton(
                    "🔍 Find / Edit / Delete Q",
                    callback_data="lib_find:open",
                )
            ])
            keyboard.append([
                InlineKeyboardButton(
                    "🛡️ AI Auto-Guard Scan (All / Subject / Chapter)",
                    callback_data="lib_ag:menu",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "📅 Schedule Quiz",
                callback_data="library_schedule",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="menu_quiz_generation",
            )
        ])

        await query.edit_message_text(
            "<b>Browse Library</b>\n\n"
            'Select a subject:',
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # =========================================================
    # LIBRARY SUBJECT → CHAPTERS
    # =========================================================
    if query.data and query.data.startswith("library_subject:"):
        subject = query.data.removeprefix(
            "library_subject:"
        ).strip()

        if subject not in CHAPTERS_BY_SUBJECT:
            await query.answer(
                "⚠️ Invalid subject.",
                show_alert=True,
            )
            return

        chapters = CHAPTERS_BY_SUBJECT.get(subject, [])

        if not chapters:
            await query.answer(
                "⚠️ No chapters configured for this subject.",
                show_alert=True,
            )
            return

        # Fetch chapter-wise question counts.
        chapter_counts = {}

        async with SessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT chapter, COUNT(*)
                    FROM question_bank
                    WHERE subject = :subject
                      AND chapter IS NOT NULL
                      AND chapter != ''
                    GROUP BY chapter
                """),
                {"subject": subject},
            )

            for chapter_name, count in result.all():
                if chapter_name:
                    chapter_counts[
                        str(chapter_name).strip()
                    ] = int(count)

        keyboard = []

        # Compact numeric callback prevents Telegram's
        # 64-byte callback_data limit from becoming a problem.
        subject_index = list(
            CHAPTERS_BY_SUBJECT.keys()
        ).index(subject)

        # Library chapter buttons are PRIMARY OWNER ONLY.
        if _elisha_is_owner(query.from_user.id):
            for chapter_index, chapter in enumerate(chapters):
                count = chapter_counts.get(chapter, 0)

                keyboard.append([
                    InlineKeyboardButton(
                        f"{chapter} • {count} Q",
                        callback_data=(
                            f"library_chapter:"
                            f"{subject_index}:"
                            f"{chapter_index}"
                        ),
                    )
                ])

        if _elisha_is_owner(query.from_user.id):
            keyboard.append([
                InlineKeyboardButton(
                    f"🛡️ AI Auto-Guard Scan {subject}",
                    callback_data=f"lib_ag:subj_direct:{subject_index}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="quiz_browse",
            )
        ])

        await query.edit_message_text(
            f"<b>{subject}</b>\n\n"
            'Select a chapter:',
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # =========================================================
    # LIBRARY CHAPTER
    # Chapter browsing ONLY.
    #
    # IMPORTANT:
    # - No Start Quiz here
    # - No Schedule Quiz here
    # - Schedule Quiz remains on the main Library screen
    # - Uses the existing 200-question background generator
    # =========================================================
    if query.data and query.data.startswith("library_chapter:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            subject_index, chapter_index = map(
                int,
                query.data.removeprefix(
                    "library_chapter:"
                ).split(":", 1),
            )

            subject_names = list(CHAPTERS_BY_SUBJECT.keys())

            if not 0 <= subject_index < len(subject_names):
                raise ValueError

            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])

            if not 0 <= chapter_index < len(chapters):
                raise ValueError

            chapter = chapters[chapter_index]

        except (ValueError, TypeError):
            await query.answer(
                "❌ Invalid chapter.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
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

            question_count = int(
                result.scalar() or 0
            )

        keyboard = []

        # Choose the generation target; keep each callback short and explicit.
        keyboard.append([
            InlineKeyboardButton(
                "🤖 200 Questions",
                callback_data=f"library_generate:{subject_index}:{chapter_index}:200",
            ),
            InlineKeyboardButton(
                "🤖 150 Questions",
                callback_data=f"library_generate:{subject_index}:{chapter_index}:150",
            ),
        ])
        keyboard.append([
            InlineKeyboardButton(
                "🤖 100 Questions",
                callback_data=f"library_generate:{subject_index}:{chapter_index}:100",
            ),
            InlineKeyboardButton(
                "🤖 50 Questions",
                callback_data=f"library_generate:{subject_index}:{chapter_index}:50",
            ),
        ])
        keyboard.append([
            InlineKeyboardButton(
                "👁️ View Questions",
                callback_data=f"library_view:{subject_index}:{chapter_index}:0",
            )
        ])
        keyboard.append([
            InlineKeyboardButton(
                "💥 Delete All from Chapter",
                callback_data=f"library_delete_all:{subject_index}:{chapter_index}",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data=f"library_subject:{subject}",
            )
        ])

        await query.edit_message_text(
            f"<b>{subject}</b>\n\n"
            f"<b>{chapter}</b>\n\n"
            f"📊 Questions available: <b>{question_count}</b>\n\n"
            "🤖 Choose how many NEW unique questions to generate "
            "for this chapter (200 / 150 / 100 / 50).",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # =========================================================
    # LIBRARY QUESTION MANAGEMENT — PRIMARY OWNER ONLY
    # Views one question per page and provides confirmed deletion.
    # =========================================================
    if query.data and query.data.startswith("library_view:"):
        if (not _elisha_is_owner(query.from_user.id)):
            await query.answer("⛔ Primary Owner only.", show_alert=True)
            return
        try:
            subject_index, chapter_index, page = map(
                int, query.data.removeprefix("library_view:").split(":", 2)
            )
            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names):
                raise ValueError
            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters) or page < 0:
                raise ValueError
            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid question page.", show_alert=True)
            return

        async with SessionLocal() as session:
            total_result = await session.execute(text("""
                SELECT COUNT(*) FROM question_bank
                WHERE subject = :subject AND chapter = :chapter
            """), {"subject": subject, "chapter": chapter})
            total = int(total_result.scalar() or 0)
            row_result = await session.execute(text("""
                SELECT id, question_text, option_a, option_b, option_c,
                       option_d, correct_option, explanation
                FROM question_bank
                WHERE subject = :subject AND chapter = :chapter
                ORDER BY id ASC LIMIT 1 OFFSET :offset
            """), {"subject": subject, "chapter": chapter, "offset": page})
            row = row_result.mappings().first()

        if not row:
            keyboard = [[InlineKeyboardButton(
                "⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}"
            )]]
            await query.edit_message_text(
                f"<b>{html_escape(subject)}</b> · <b>{html_escape(chapter)}</b>\n\n"
                f"📊 Questions available: <b>{total}</b>\n\n"
                "No question exists at this position.", parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
            return

        question_id = int(row["id"])
        lines = [
            f"<b>{html_escape(subject)}</b> · <b>{html_escape(chapter)}</b>",
            f"📄 Question <b>{page + 1}</b> of <b>{total}</b> · ID <code>{question_id}</code>",
            "",
            f"<b>{html_escape(str(row['question_text'] or ''))}</b>",
            f"A) {html_escape(str(row['option_a'] or ''))}",
            f"B) {html_escape(str(row['option_b'] or ''))}",
            f"C) {html_escape(str(row['option_c'] or ''))}",
            f"D) {html_escape(str(row['option_d'] or ''))}",
            "",
            f"✅ Answer: <b>{html_escape(str(row['correct_option'] or ''))}</b>",
        ]
        if row["explanation"]:
            lines.extend(["", f"💡 {html_escape(str(row['explanation']))}"])

        keyboard = []
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(
                "⬅️ Previous", callback_data=f"library_view:{subject_index}:{chapter_index}:{page - 1}"
            ))
        if page + 1 < total:
            nav.append(InlineKeyboardButton(
                "Next ➡️", callback_data=f"library_view:{subject_index}:{chapter_index}:{page + 1}"
            ))
        if nav:
            keyboard.append(nav)
        keyboard.append([InlineKeyboardButton(
            "✏️ Edit This Question",
            callback_data=f"lib_q_view:{question_id}"
        )])
        keyboard.append([InlineKeyboardButton(
            "🗑️ Delete This Question",
            callback_data=f"library_delete:{subject_index}:{chapter_index}:{question_id}:{page}"
        )])
        keyboard.append([InlineKeyboardButton(
            "💥 Delete All from Chapter",
            callback_data=f"library_delete_all:{subject_index}:{chapter_index}"
        )])
        keyboard.append([InlineKeyboardButton(
            "⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}"
        )])
        await query.edit_message_text(
            "\n".join(lines), parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data and query.data.startswith("library_delete:"):
        if (not _elisha_is_owner(query.from_user.id)):
            await query.answer("⛔ Primary Owner only.", show_alert=True)
            return
        try:
            subject_index, chapter_index, question_id, page = map(
                int, query.data.removeprefix("library_delete:").split(":", 3)
            )
            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names):
                raise ValueError
            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters) or question_id <= 0 or page < 0:
                raise ValueError
            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid delete request.", show_alert=True)
            return
        async with SessionLocal() as session:
            result = await session.execute(text("""
                SELECT question_text FROM question_bank
                WHERE id = :id AND subject = :subject AND chapter = :chapter
            """), {"id": question_id, "subject": subject, "chapter": chapter})
            row = result.first()
        if row is None:
            await query.answer("Question already deleted or not found.", show_alert=True)
            return
        keyboard = [
            [InlineKeyboardButton("✅ Confirm Delete", callback_data=f"library_delete_confirm:{subject_index}:{chapter_index}:{question_id}:{page}")],
            [InlineKeyboardButton("❌ Cancel", callback_data=f"library_view:{subject_index}:{chapter_index}:{page}")],
        ]
        preview = str(row[0] or "")[:500]
        await query.edit_message_text(
            "⚠️ <b>Delete this question?</b>\n\n"
            f"📚 {html_escape(subject)} · {html_escape(chapter)}\n"
            f"🆔 Question ID: <code>{question_id}</code>\n\n"
            f"{html_escape(preview)}\n\nThis action cannot be undone.",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data and query.data.startswith("library_delete_confirm:"):
        if (not _elisha_is_owner(query.from_user.id)):
            await query.answer("⛔ Primary Owner only.", show_alert=True)
            return
        try:
            subject_index, chapter_index, question_id, page = map(
                int, query.data.removeprefix("library_delete_confirm:").split(":", 3)
            )
            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names):
                raise ValueError
            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters) or question_id <= 0 or page < 0:
                raise ValueError
            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid delete request.", show_alert=True)
            return
        async with SessionLocal() as session:
            result = await session.execute(text("""
                DELETE FROM question_bank
                WHERE id = :id AND subject = :subject AND chapter = :chapter
            """), {"id": question_id, "subject": subject, "chapter": chapter})
            deleted = max(int(result.rowcount or 0), 0)
            await session.commit()
        await query.answer("🗑️ Question deleted." if deleted else "Question was already removed.", show_alert=True)
        # Re-render the same offset; if it was the last row, this shows the prior last row or empty state.
        async with SessionLocal() as session:
            count_result = await session.execute(text("""
                SELECT COUNT(*) FROM question_bank WHERE subject = :subject AND chapter = :chapter
            """), {"subject": subject, "chapter": chapter})
            remaining = int(count_result.scalar() or 0)
        next_page = min(page, max(remaining - 1, 0))
        # Render the updated page directly; do not mutate the Telegram callback object.
        if remaining:
            async with SessionLocal() as session:
                row_result = await session.execute(text("""
                    SELECT id, question_text, option_a, option_b, option_c, option_d, correct_option, explanation
                    FROM question_bank WHERE subject = :subject AND chapter = :chapter
                    ORDER BY id ASC LIMIT 1 OFFSET :offset
                """), {"subject": subject, "chapter": chapter, "offset": next_page})
                row = row_result.mappings().first()
            if row:
                lines = [f"<b>{html_escape(subject)}</b> · <b>{html_escape(chapter)}</b>",
                         f"📄 Question <b>{next_page + 1}</b> of <b>{remaining}</b> · ID <code>{int(row['id'])}</code>", "",
                         f"<b>{html_escape(str(row['question_text'] or ''))}</b>",
                         f"A) {html_escape(str(row['option_a'] or ''))}", f"B) {html_escape(str(row['option_b'] or ''))}",
                         f"C) {html_escape(str(row['option_c'] or ''))}", f"D) {html_escape(str(row['option_d'] or ''))}", "",
                         f"✅ Answer: <b>{html_escape(str(row['correct_option'] or ''))}</b>"]
                if row['explanation']:
                    lines.extend(["", f"💡 {html_escape(str(row['explanation']))}"])
                keyboard = []
                nav=[]
                if next_page > 0: nav.append(InlineKeyboardButton("⬅️ Previous", callback_data=f"library_view:{subject_index}:{chapter_index}:{next_page-1}"))
                if next_page + 1 < remaining: nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"library_view:{subject_index}:{chapter_index}:{next_page+1}"))
                if nav: keyboard.append(nav)
                keyboard.append([InlineKeyboardButton("🗑️ Delete This Question", callback_data=f"library_delete:{subject_index}:{chapter_index}:{int(row['id'])}:{next_page}")])
                keyboard.append([InlineKeyboardButton("💥 Delete All from Chapter", callback_data=f"library_delete_all:{subject_index}:{chapter_index}")])
                keyboard.append([InlineKeyboardButton("⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}")])
                await query.edit_message_text("\n".join(lines), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard))
                return
        await query.edit_message_text(
            f"<b>{html_escape(subject)}</b> · <b>{html_escape(chapter)}</b>\n\n📊 Questions available: <b>0</b>",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}")]])
        )
        return

    if query.data and query.data.startswith("library_delete_all:"):
        if (not _elisha_is_owner(query.from_user.id)):
            await query.answer("⛔ Primary Owner only.", show_alert=True)
            return
        try:
            subject_index, chapter_index = map(int, query.data.removeprefix("library_delete_all:").split(":", 1))
            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names): raise ValueError
            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters): raise ValueError
            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid chapter.", show_alert=True)
            return
        async with SessionLocal() as session:
            result = await session.execute(text("""
                SELECT COUNT(*) FROM question_bank WHERE subject = :subject AND chapter = :chapter
            """), {"subject": subject, "chapter": chapter})
            count = int(result.scalar() or 0)
        if count == 0:
            await query.answer("This chapter has no questions.", show_alert=True)
            await query.edit_message_text(
                f"<b>{html_escape(subject)}</b> · <b>{html_escape(chapter)}</b>\n\nNo questions to delete.",
                parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}")]])
            )
            return
        keyboard = [
            [InlineKeyboardButton("✅ YES, DELETE ALL", callback_data=f"library_delete_all_confirm:{subject_index}:{chapter_index}")],
            [InlineKeyboardButton("❌ Cancel", callback_data=f"library_chapter:{subject_index}:{chapter_index}")],
        ]
        await query.edit_message_text(
            "🚨 <b>DELETE ALL QUESTIONS?</b>\n\n"
            f"📚 {html_escape(subject)}\n📖 {html_escape(chapter)}\n"
            f"📊 Questions to delete: <b>{count}</b>\n\n"
            "Only rows matching this exact subject and chapter will be deleted.\n"
            "Other chapters and bot data will not be touched.\n\n"
            "This cannot be undone.", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data and query.data.startswith("library_delete_all_confirm:"):
        if (not _elisha_is_owner(query.from_user.id)):
            await query.answer("⛔ Primary Owner only.", show_alert=True)
            return
        try:
            subject_index, chapter_index = map(int, query.data.removeprefix("library_delete_all_confirm:").split(":", 1))
            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names): raise ValueError
            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters): raise ValueError
            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid chapter.", show_alert=True)
            return
        async with SessionLocal() as session:
            # Exact chapter scope is deliberately mandatory.
            result = await session.execute(text("""
                DELETE FROM question_bank WHERE subject = :subject AND chapter = :chapter
            """), {"subject": subject, "chapter": chapter})
            deleted = max(int(result.rowcount or 0), 0)
            await session.commit()
        await query.answer(f"Deleted {deleted} question(s).", show_alert=True)
        await query.edit_message_text(
            "✅ <b>Chapter cleanup complete</b>\n\n"
            f"📚 {html_escape(subject)}\n📖 {html_escape(chapter)}\n"
            f"🗑️ Deleted: <b>{deleted}</b>\n📊 Remaining: <b>0</b>",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Chapter", callback_data=f"library_chapter:{subject_index}:{chapter_index}")]])
        )
        return

    # =========================================================
    # LIBRARY QUESTION STYLE SELECTION
    # =========================================================
    if query.data and query.data.startswith("library_generate_style:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            parts = query.data.removeprefix(
                "library_generate_style:"
            ).split(":")
            if len(parts) != 4:
                raise ValueError

            subject_index, chapter_index, target_count = map(int, parts[:3])
            question_style = parts[3]

            if target_count not in {50, 100, 150, 200}:
                raise ValueError
            if question_style not in {
                "normal", "statement", "assertion_reason", "mixed"
            }:
                raise ValueError

            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names):
                raise ValueError

            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters):
                raise ValueError

            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid generation request.", show_alert=True)
            return

        async with SessionLocal() as session:
            job = await create_generation_job(
                session,
                subject=subject,
                chapter=chapter,
                target_count=target_count,
                requested_by=(
                    update.effective_user.id
                    if update.effective_user else None
                ),
                question_style=question_style,
            )
            await session.commit()

        style_labels = {
            "normal": "📝 Standard MCQs",
            "statement": "📊 Statement-Based",
            "assertion_reason": "⚖️ Assertion–Reason",
            "mixed": "🎯 Mixed Questions",
        }
        if job["created"]:
            status_text = (
                "🤖 <b>AI Generation Queued!</b>\n\n"
                f"📚 <b>Subject:</b> {html_escape(subject)}\n"
                f"📖 <b>Chapter:</b> {html_escape(chapter)}\n"
                f"🎯 <b>Target:</b> {target_count} new unique questions\n"
                f"🧩 <b>Style:</b> {style_labels[question_style]}\n"
                "⏳ <b>Status:</b> Queued\n\n"
                'Generation will continue in the background.'
            )
        else:
            status_text = (
                "🤖 <b>Generation Already Running</b>\n\n"
                f"📚 <b>Subject:</b> {html_escape(subject)}\n"
                f"📖 <b>Chapter:</b> {html_escape(chapter)}\n"
                f"🎯 <b>Target:</b> {job['target_count']} questions\n"
                f"📊 <b>Accepted:</b> {job['accepted_count']}\n"
                f"🧩 <b>Style:</b> "
                f"{style_labels.get(job.get('question_style', 'normal'), '📝 Standard MCQs')}\n"
                f"⏳ <b>Status:</b> {job['status'].title()}"
            )

        keyboard = [[
            InlineKeyboardButton(
                "⬅️ Back to Chapter",
                callback_data=f"library_chapter:{subject_index}:{chapter_index}",
            )
        ], [
            InlineKeyboardButton(
                "📚 Browse Library",
                callback_data="quiz_browse",
            )
        ]]
        await query.edit_message_text(
            status_text,
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    # =========================================================
    # LIBRARY GENERATION TARGET -> STYLE MENU
    # =========================================================
    if query.data and query.data.startswith("library_generate:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            parts = query.data.removeprefix("library_generate:").split(":")
            if len(parts) == 2:
                subject_index, chapter_index = map(int, parts)
                target_count = 200
            elif len(parts) == 3:
                subject_index, chapter_index, target_count = map(int, parts)
            else:
                raise ValueError

            if target_count not in {50, 100, 150, 200}:
                raise ValueError

            subject_names = list(CHAPTERS_BY_SUBJECT.keys())
            if not 0 <= subject_index < len(subject_names):
                raise ValueError

            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])
            if not 0 <= chapter_index < len(chapters):
                raise ValueError

            chapter = chapters[chapter_index]
        except (ValueError, TypeError):
            await query.answer("❌ Invalid generation request.", show_alert=True)
            return

        style_buttons = [
            [
                InlineKeyboardButton(
                    "📝 Standard MCQs",
                    callback_data=f"library_generate_style:{subject_index}:{chapter_index}:{target_count}:normal",
                ),
                InlineKeyboardButton(
                    "📊 Statement-Based",
                    callback_data=f"library_generate_style:{subject_index}:{chapter_index}:{target_count}:statement",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⚖️ Assertion–Reason",
                    callback_data=f"library_generate_style:{subject_index}:{chapter_index}:{target_count}:assertion_reason",
                ),
                InlineKeyboardButton(
                    "🎯 Mixed Questions",
                    callback_data=f"library_generate_style:{subject_index}:{chapter_index}:{target_count}:mixed",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back to Chapter",
                    callback_data=f"library_chapter:{subject_index}:{chapter_index}",
                )
            ],
        ]

        await query.edit_message_text(
            "🧩 <b>Choose Question Style</b>\n\n"
            f"📚 <b>Subject:</b> {html_escape(subject)}\n"
            f"📖 <b>Chapter:</b> {html_escape(chapter)}\n"
            f"🎯 <b>Target:</b> {target_count} questions\n\n"
            "Select the format for the generated question bank:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(style_buttons),
        )
        return

    # LIBRARY BOTTOM SCHEDULE FLOW
    # Multi Subject + Multi Chapter selection
    # -> existing Library Quiz / Scheduler flow
    # =========================================================

    if query.data == "library_schedule":
        subject_names = [
            "Physics",
            "Physical Chemistry",
            "Inorganic Chemistry",
            "Organic Chemistry",
            "Botany",
            "Zoology",
            "Mathematics",
        ]

        selected = context.user_data.get(
            "library_schedule_subjects",
            []
        )

        keyboard = []

        for subject_index, subject in enumerate(subject_names):
            mark = "☑️" if subject in selected else "⬜"
            keyboard.append([
                InlineKeyboardButton(
                    f"{mark} {subject}",
                    callback_data=(
                        "library_schedule_subject_toggle:"
                        f"{subject_index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"➡️ Continue • {len(selected)} Subject(s)",
                callback_data="library_schedule_subject_continue",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Library",
                callback_data="quiz_browse",
            )
        ])

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            "<b>Select Subject(s)</b>\n"
            'You can select multiple subjects:',
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data and query.data.startswith(
        "library_schedule_subject_toggle:"
    ):
        try:
            index = int(
                query.data.removeprefix(
                    "library_schedule_subject_toggle:"
                )
            )

            subject_names = [
                "Physics",
                "Physical Chemistry",
                "Inorganic Chemistry",
                "Organic Chemistry",
                "Botany",
                "Zoology",
                "Mathematics",
            ]

            if not 0 <= index < len(subject_names):
                raise ValueError

            subject = subject_names[index]

        except (ValueError, TypeError):
            await query.answer(
                "❌ Invalid subject.",
                show_alert=True,
            )
            return

        selected = list(
            context.user_data.get(
                "library_schedule_subjects",
                []
            )
        )

        if subject in selected:
            selected.remove(subject)
        else:
            selected.append(subject)

        context.user_data["library_schedule_subjects"] = selected

        keyboard = []

        for subject_index, item in enumerate(subject_names):
            mark = "☑️" if item in selected else "⬜"
            keyboard.append([
                InlineKeyboardButton(
                    f"{mark} {item}",
                    callback_data=(
                        "library_schedule_subject_toggle:"
                        f"{subject_index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"➡️ Continue • {len(selected)} Subject(s)",
                callback_data="library_schedule_subject_continue",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Library",
                callback_data="quiz_browse",
            )
        ])

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            "<b>Select Subject(s)</b>\n"
            "☑️ Selected  •  ⬜ Not selected",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data == "library_schedule_subject_continue":
        selected_subjects = list(
            context.user_data.get(
                "library_schedule_subjects",
                []
            )
        )

        if not selected_subjects:
            await query.answer(
                '⚠️ Please select at least one subject.',
                show_alert=True,
            )
            return

        context.user_data[
            "library_schedule_chapters"
        ] = []

        subject_names = [
            "Physics",
            "Physical Chemistry",
            "Inorganic Chemistry",
            "Organic Chemistry",
            "Botany",
            "Zoology",
            "Mathematics",
        ]

        subject_index = 0
        for i, subject in enumerate(subject_names):
            if subject == selected_subjects[0]:
                subject_index = i
                break

        context.user_data[
            "library_schedule_subject_cursor"
        ] = 0

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            f"<b>{len(selected_subjects)} Subject(s) selected</b>\n\n"
            'Now select chapters for each chosen subject.',
            parse_mode="HTML",
        )

        # Render first subject chapter selector.
        subject = selected_subjects[0]
        chapters = CHAPTERS_BY_SUBJECT.get(subject, [])

        async with SessionLocal() as session:
            result = await session.execute(
                text(
                    """
                    SELECT chapter, COUNT(*)
                    FROM question_bank
                    WHERE subject = :subject
                    GROUP BY chapter
                    """
                ),
                {"subject": subject},
            )
            counts = {
                str(row[0]).strip(): int(row[1])
                for row in result.all()
                if row[0]
            }

        keyboard = []

        for chapter_index, chapter in enumerate(chapters):
            key = f"{subject}|{chapter}"
            selected_chapters = context.user_data.get(
                "library_schedule_chapters",
                []
            )
            mark = "☑️" if key in selected_chapters else "⬜"
            count = counts.get(chapter, 0)

            keyboard.append([
                InlineKeyboardButton(
                    f"{mark} {chapter} • {count} Q",
                    callback_data=(
                        "library_schedule_chapter_toggle:"
                        f"{subject_index}:{chapter_index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "➡️ Next Subject",
                callback_data="library_schedule_next_subject",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Subjects",
                callback_data="library_schedule",
            )
        ])

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            f"<b>{subject}</b>\n\n"
            "<b>Select Chapter(s)</b>\n"
            'You can select multiple chapters:',
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data and query.data.startswith(
        "library_schedule_chapter_toggle:"
    ):
        try:
            a, b = query.data.removeprefix(
                "library_schedule_chapter_toggle:"
            ).split(":", 1)

            subject_index = int(a)
            chapter_index = int(b)

            subject_names = [
                "Physics",
                "Physical Chemistry",
                "Inorganic Chemistry",
                "Organic Chemistry",
                "Botany",
                "Zoology",
                "Mathematics",
            ]

            if not 0 <= subject_index < len(subject_names):
                raise ValueError

            subject = subject_names[subject_index]
            chapters = CHAPTERS_BY_SUBJECT.get(subject, [])

            if not 0 <= chapter_index < len(chapters):
                raise ValueError

            chapter = chapters[chapter_index]

        except (ValueError, TypeError):
            await query.answer(
                "❌ Invalid chapter.",
                show_alert=True,
            )
            return

        selected = list(
            context.user_data.get(
                "library_schedule_chapters",
                []
            )
        )

        key = f"{subject}|{chapter}"

        if key in selected:
            selected.remove(key)
        else:
            selected.append(key)

        context.user_data[
            "library_schedule_chapters"
        ] = selected

        async with SessionLocal() as session:
            result = await session.execute(
                text(
                    """
                    SELECT chapter, COUNT(*)
                    FROM question_bank
                    WHERE subject = :subject
                    GROUP BY chapter
                    """
                ),
                {"subject": subject},
            )

            counts = {
                str(row[0]).strip(): int(row[1])
                for row in result.all()
                if row[0]
            }

        keyboard = []

        for idx, item in enumerate(chapters):
            item_key = f"{subject}|{item}"
            mark = "☑️" if item_key in selected else "⬜"
            count = counts.get(item, 0)

            keyboard.append([
                InlineKeyboardButton(
                    f"{mark} {item} • {count} Q",
                    callback_data=(
                        "library_schedule_chapter_toggle:"
                        f"{subject_index}:{idx}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "➡️ Next Subject",
                callback_data="library_schedule_next_subject",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Subjects",
                callback_data="library_schedule",
            )
        ])

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            f"<b>{subject}</b>\n\n"
            "<b>Select Chapter(s)</b>\n"
            "☑️ Selected  •  ⬜ Not selected",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if query.data == "library_schedule_next_subject":
        selected_subjects = list(
            context.user_data.get(
                "library_schedule_subjects",
                []
            )
        )

        cursor = int(
            context.user_data.get(
                "library_schedule_subject_cursor",
                0,
            )
        )

        cursor += 1

        if cursor >= len(selected_subjects):
            selected_chapters = list(
                context.user_data.get(
                    "library_schedule_chapters",
                    []
                )
            )

            if not selected_chapters:
                await query.answer(
                    '⚠️ Please select at least one chapter.',
                    show_alert=True,
                )
                return

            # Resolve selected chapter keys to actual question IDs.
            ids = []

            async with SessionLocal() as session:
                for item in selected_chapters:
                    subject, chapter = item.split("|", 1)

                    result = await session.execute(
                        text(
                            """
                            SELECT id
                            FROM question_bank
                            WHERE subject = :subject
                              AND chapter = :chapter
                            ORDER BY id ASC
                            LIMIT 1
                            """
                        ),
                        {
                            "subject": subject,
                            "chapter": chapter,
                        },
                    )

                    row = result.first()

                    if row:
                        ids.append(str(int(row[0])))

            if not ids:
                await query.edit_message_text(
                    "🙂‍↔️ <b>No questions available</b>\n\n"
                    'Please generate or import questions for the selected chapters first.',
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton(
                                "⬅️ Back",
                                callback_data="library_schedule",
                            )
                        ]
                    ]),
                )
                return

            context.user_data[
                "library_schedule_selected_ids"
            ] = ids

            summary = "\n".join(
                f"• {item.replace('|', ' — ', 1)}"
                for item in selected_chapters
            )

            await query.edit_message_text(
                "📅 <b>Schedule Quiz</b>\n\n"
                "✅ <b>Selection complete</b>\n\n"
                f"{summary}\n\n"
                f"❓ <b>{len(ids)} selected chapter group(s)</b>\n\n"
                "Ab existing Library scheduler continue karega.",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "📅 Continue to Scheduler",
                            callback_data=(
                                "library_schedule_launch"
                            ),
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Change Selection",
                            callback_data="library_schedule",
                        )
                    ],
                ]),
            )
            return

        context.user_data[
            "library_schedule_subject_cursor"
        ] = cursor

        subject = selected_subjects[cursor]
        subject_names = [
            "Physics",
            "Physical Chemistry",
            "Inorganic Chemistry",
            "Organic Chemistry",
            "Botany",
            "Zoology",
            "Mathematics",
        ]
        subject_index = subject_names.index(subject)
        chapters = CHAPTERS_BY_SUBJECT.get(subject, [])

        async with SessionLocal() as session:
            result = await session.execute(
                text(
                    """
                    SELECT chapter, COUNT(*)
                    FROM question_bank
                    WHERE subject = :subject
                    GROUP BY chapter
                    """
                ),
                {"subject": subject},
            )

            counts = {
                str(row[0]).strip(): int(row[1])
                for row in result.all()
                if row[0]
            }

        selected = context.user_data.get(
            "library_schedule_chapters",
            []
        )

        keyboard = []

        for chapter_index, chapter in enumerate(chapters):
            key = f"{subject}|{chapter}"
            mark = "☑️" if key in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{mark} {chapter} • {counts.get(chapter, 0)} Q",
                    callback_data=(
                        "library_schedule_chapter_toggle:"
                        f"{subject_index}:{chapter_index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "➡️ Next Subject",
                callback_data="library_schedule_next_subject",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Subjects",
                callback_data="library_schedule",
            )
        ])

        await query.edit_message_text(
            "📅 <b>Schedule Quiz</b>\n\n"
            f"<b>{subject}</b>\n\n"
            "<b>Select Chapter(s)</b>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return


    if query.data == "menu_quiz_generation":
        print("🔥 DEBUG: menu_quiz_generation HIT", flush=True)
        keyboard = [
            [
                InlineKeyboardButton(
                    "Browse Library",
                    callback_data="quiz_browse",
                )
            ],
            [
                InlineKeyboardButton(
                    "✨ Create New Quiz",
                    callback_data="quiz_create",
                )
            ],
            [
                InlineKeyboardButton(
                    "🩸 Drip Practice",
                    callback_data="drip_practice_menu",
                )
            ],
            [
                InlineKeyboardButton(
                    "🌞 All-Day Quiz",
                    callback_data="all_day_quiz_menu",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_back",
                )
            ],
        ]

        await query.edit_message_text(
            "🧠 Quiz\n\n"
            "Browse saved quizzes to attempt, or "
            "create a new one.\n\n"
            "📊 Want to check your accuracy, weak "
            "topics, or streak? Run /profile inside "
            "your class group.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "drip_practice_menu":
        if (not _elisha_is_owner(query.from_user.id)):
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "⚛️ Physics",
                    callback_data="drip_subject_physics",
                ),
                InlineKeyboardButton(
                    "🧪 Physical Chemistry",
                    callback_data="drip_subject_physical_chemistry",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🧪 Inorganic Chemistry",
                    callback_data="drip_subject_inorganic_chemistry",
                ),
                InlineKeyboardButton(
                    "🧪 Organic Chemistry",
                    callback_data="drip_subject_organic_chemistry",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🌿 Botany",
                    callback_data="drip_subject_botany",
                ),
                InlineKeyboardButton(
                    "🦁 Zoology",
                    callback_data="drip_subject_zoology",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_quiz_generation",
                ),
            ],
        ]

        await query.edit_message_text(
            "🩸 Drip Practice\n\n"
            "Select a subject to continue.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_physics"
        or query.data == "drip_physics_done"
        or query.data == "drip_physics_cancel"
        or (query.data or "").startswith("drip_physics_chapter_")
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        physics_chapters = [
            "Physical World and Measurement",
            "Kinematics",
            "Laws of Motion",
            "Work, Energy and Power",
            "Motion of System of Particles and Rigid Body",
            "Gravitation",
            "Mechanical Properties of Solids",
            "Mechanical Properties of Fluids",
            "Thermal Properties of Matter",
            "Thermodynamics",
            "Kinetic Theory of Gases",
            "Oscillations",
            "Waves",
            "Electrostatics",
            "Current Electricity",
            "Moving Charges and Magnetism",
            "Magnetism and Matter",
            "Electromagnetic Induction",
            "Alternating Current",
            "Electromagnetic Waves",
            "Ray Optics and Optical Instruments",
            "Wave Optics",
            "Dual Nature of Radiation and Matter",
            "Atoms",
            "Nuclei",
            "Semiconductor Electronics",
            "Experimental Skills",
        ]

        data = query.data or ""

        if data == "drip_subject_physics":
            context.user_data["drip_physics_selected"] = []

        selected = context.user_data.setdefault(
            "drip_physics_selected",
            [],
        )

        if data.startswith("drip_physics_chapter_"):
            try:
                index = int(
                    data.removeprefix("drip_physics_chapter_")
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(physics_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_physics_cancel":
            context.user_data.pop(
                "drip_physics_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                        InlineKeyboardButton(
                            "🧪 Chemistry",
                            callback_data="drip_subject_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_physics_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            context.user_data["drip_selected_subject"] = "physics"
            context.user_data["drip_selected_chapters"] = [
                physics_chapters[index]
                for index in selected
            ]

            keyboard = [
                [
                    InlineKeyboardButton(
                        "⏱️ 15 Minutes",
                        callback_data="drip_interval_15",
                    ),
                    InlineKeyboardButton(
                        "⏱️ 30 Minutes",
                        callback_data="drip_interval_30",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "⏱️ 1 Hour",
                        callback_data="drip_interval_1h",
                    ),
                    InlineKeyboardButton(
                        "⏱️ 2 Hours",
                        callback_data="drip_interval_2h",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "⏱️ 3 Hours",
                        callback_data="drip_interval_3h",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "⬅️ Back",
                        callback_data="drip_subject_physics",
                    ),
                ],
            ]

            await query.edit_message_text(
                "🩸 Drip Practice — Physics\\n\\n"
                f"✅ {len(selected)} chapter(s) selected.\\n\\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
            return

        keyboard = []

        for index, chapter in enumerate(physics_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=f"drip_physics_chapter_{index}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_physics_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_physics_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Physics\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_physical_chemistry"
        or query.data == "drip_physical_chemistry_done"
        or query.data == "drip_physical_chemistry_cancel"
        or (query.data or "").startswith(
            "drip_physical_chemistry_chapter_"
        )
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        physical_chemistry_chapters = [
            "Some Basic Concepts of Chemistry",
            "Structure of Atom",
            "States of Matter",
            "Thermodynamics",
            "Equilibrium",
            "Redox Reactions",
            "Solid State",
            "Solutions",
            "Electrochemistry",
            "Chemical Kinetics",
            "Surface Chemistry",
        ]

        data = query.data or ""

        if data == "drip_subject_physical_chemistry":
            context.user_data["drip_physical_chemistry_selected"] = []

        selected = context.user_data.setdefault(
            "drip_physical_chemistry_selected",
            [],
        )

        if data.startswith("drip_physical_chemistry_chapter_"):
            try:
                index = int(
                    data.removeprefix(
                        "drip_physical_chemistry_chapter_"
                    )
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(physical_chemistry_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_physical_chemistry_cancel":
            context.user_data.pop(
                "drip_physical_chemistry_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Physical Chemistry",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Inorganic Chemistry",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                        InlineKeyboardButton(
                            "🧪 Organic Chemistry",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_physical_chemistry_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            selected_names = [
                physical_chemistry_chapters[index]
                for index in selected
            ]

            context.user_data["drip_selected_chapters"] = selected_names

            await query.edit_message_text(
                "🩸 Drip Practice — Physical Chemistry\n\n"
                "✅ Selected chapters:\n\n"
                + "\n".join(
                    f"• {chapter}"
                    for chapter in selected_names
                )
                + "\n\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⏱️ 15 minutes",
                            callback_data="drip_interval_15",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 30 minutes",
                            callback_data="drip_interval_30",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 1 hour",
                            callback_data="drip_interval_1h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 2 hours",
                            callback_data="drip_interval_2h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 3 hours",
                            callback_data="drip_interval_3h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "« Back",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                ]),
            )
            return

        keyboard = []

        for index, chapter in enumerate(physical_chemistry_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=(
                        f"drip_physical_chemistry_chapter_{index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_physical_chemistry_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_physical_chemistry_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Physical Chemistry\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_inorganic_chemistry"
        or query.data == "drip_inorganic_chemistry_done"
        or query.data == "drip_inorganic_chemistry_cancel"
        or (query.data or "").startswith(
            "drip_inorganic_chemistry_chapter_"
        )
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        inorganic_chemistry_chapters = [
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
            "Hydrogen",
            "The s-Block Elements",
            "The p-Block Elements (Groups 13 and 14)",
            "Environmental Chemistry",
            "General Principles and Processes of Isolation of Metals",
            "The p-Block Elements (Groups 15–18)",
            "The d- and f-Block Elements",
            "Coordination Compounds",
        ]

        data = query.data or ""

        if data == "drip_subject_inorganic_chemistry":
            context.user_data["drip_inorganic_chemistry_selected"] = []

        selected = context.user_data.setdefault(
            "drip_inorganic_chemistry_selected",
            [],
        )

        if data.startswith("drip_inorganic_chemistry_chapter_"):
            try:
                index = int(
                    data.removeprefix(
                        "drip_inorganic_chemistry_chapter_"
                    )
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(inorganic_chemistry_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_inorganic_chemistry_cancel":
            context.user_data.pop(
                "drip_inorganic_chemistry_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Physical Chemistry",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Inorganic Chemistry",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                        InlineKeyboardButton(
                            "🧪 Organic Chemistry",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_inorganic_chemistry_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            selected_names = [
                inorganic_chemistry_chapters[index]
                for index in selected
            ]

            context.user_data["drip_selected_chapters"] = selected_names

            await query.edit_message_text(
                "🩸 Drip Practice — Inorganic Chemistry\n\n"
                "✅ Selected chapters:\n\n"
                + "\n".join(
                    f"• {chapter}"
                    for chapter in selected_names
                )
                + "\n\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⏱️ 15 minutes",
                            callback_data="drip_interval_15",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 30 minutes",
                            callback_data="drip_interval_30",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 1 hour",
                            callback_data="drip_interval_1h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 2 hours",
                            callback_data="drip_interval_2h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 3 hours",
                            callback_data="drip_interval_3h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "« Back",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                    ],
                ]),
            )
            return

        keyboard = []

        for index, chapter in enumerate(inorganic_chemistry_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=(
                        f"drip_inorganic_chemistry_chapter_{index}"
                    ),
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_inorganic_chemistry_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_inorganic_chemistry_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Inorganic Chemistry\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_organic_chemistry"
        or query.data == "drip_oc_done"
        or query.data == "drip_oc_cancel"
        or (query.data or "").startswith("drip_oc_chapter_")
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        organic_chemistry_chapters = [
            "Organic Chemistry – Basic Principles and Techniques",
            "Hydrocarbons",
            "Haloalkanes and Haloarenes",
            "Alcohols, Phenols and Ethers",
            "Aldehydes, Ketones and Carboxylic Acids",
            "Organic Compounds Containing Nitrogen",
            "Biomolecules",
            "Polymers",
            "Chemistry in Everyday Life",
        ]

        data = query.data or ""

        if data == "drip_subject_organic_chemistry":
            context.user_data["drip_oc_selected"] = []

        selected = context.user_data.setdefault(
            "drip_oc_selected",
            [],
        )

        if data.startswith("drip_oc_chapter_"):
            try:
                index = int(
                    data.removeprefix("drip_oc_chapter_")
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(organic_chemistry_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_oc_cancel":
            context.user_data.pop(
                "drip_oc_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Physical Chemistry",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Inorganic Chemistry",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                        InlineKeyboardButton(
                            "🧪 Organic Chemistry",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_oc_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            selected_names = [
                organic_chemistry_chapters[index]
                for index in selected
            ]

            context.user_data["drip_selected_chapters"] = selected_names

            await query.edit_message_text(
                "🩸 Drip Practice — Organic Chemistry\n\n"
                "✅ Selected chapters:\n\n"
                + "\n".join(
                    f"• {chapter}"
                    for chapter in selected_names
                )
                + "\n\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⏱️ 15 minutes",
                            callback_data="drip_interval_15",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 30 minutes",
                            callback_data="drip_interval_30",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 1 hour",
                            callback_data="drip_interval_1h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 2 hours",
                            callback_data="drip_interval_2h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 3 hours",
                            callback_data="drip_interval_3h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "« Back",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                ]),
            )
            return

        keyboard = []

        for index, chapter in enumerate(organic_chemistry_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=f"drip_oc_chapter_{index}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_oc_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_oc_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Organic Chemistry\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_botany"
        or query.data == "drip_botany_done"
        or query.data == "drip_botany_cancel"
        or (query.data or "").startswith("drip_botany_chapter_")
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        botany_chapters = [
            "The Living World",
            "Biological Classification",
            "Plant Kingdom",
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
            "Cell: The Unit of Life",
            "Cell Cycle and Cell Division",
            "Photosynthesis in Higher Plants",
            "Respiration in Plants",
            "Plant Growth and Development",
            "Sexual Reproduction in Flowering Plants",
            "Principles of Inheritance and Variation",
            "Molecular Basis of Inheritance",
            "Microbes in Human Welfare",
            "Biotechnology: Principles and Processes",
            "Biotechnology and its Applications",
            "Organisms and Populations",
            "Ecosystem",
            "Biodiversity and Conservation",
        ]

        data = query.data or ""

        if data == "drip_subject_botany":
            context.user_data["drip_botany_selected"] = []

        selected = context.user_data.setdefault(
            "drip_botany_selected",
            [],
        )

        if data.startswith("drip_botany_chapter_"):
            try:
                index = int(
                    data.removeprefix("drip_botany_chapter_")
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(botany_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_botany_cancel":
            context.user_data.pop(
                "drip_botany_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Physical Chemistry",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Inorganic Chemistry",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                        InlineKeyboardButton(
                            "🧪 Organic Chemistry",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_botany_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            selected_names = [
                botany_chapters[index]
                for index in selected
            ]

            context.user_data["drip_selected_chapters"] = selected_names

            await query.edit_message_text(
                "🩸 Drip Practice — Botany\n\n"
                "✅ Selected chapters:\n\n"
                + "\n".join(
                    f"• {chapter}"
                    for chapter in selected_names
                )
                + "\n\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⏱️ 15 minutes",
                            callback_data="drip_interval_15",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 30 minutes",
                            callback_data="drip_interval_30",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 1 hour",
                            callback_data="drip_interval_1h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 2 hours",
                            callback_data="drip_interval_2h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 3 hours",
                            callback_data="drip_interval_3h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "« Back",
                            callback_data="drip_subject_botany",
                        ),
                    ],
                ]),
            )
            return

        keyboard = []

        for index, chapter in enumerate(botany_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=f"drip_botany_chapter_{index}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_botany_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_botany_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Botany\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (
        query.data == "drip_subject_zoology"
        or query.data == "drip_zoology_done"
        or query.data == "drip_zoology_cancel"
        or (query.data or "").startswith("drip_zoology_chapter_")
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        zoology_chapters = [
            "Animal Kingdom",
            "Biomolecules",
            "Structural Organisation in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
            "Excretory Products and their Elimination",
            "Locomotion and Movement",
            "Neural Control and Coordination",
            "Chemical Coordination and Integration",
            "Human Reproduction",
            "Reproductive Health",
            "Human Health and Disease",
            "Evolution",
            "Digestion and Absorption",
        ]

        data = query.data or ""

        if data == "drip_subject_zoology":
            context.user_data["drip_zoology_selected"] = []

        selected = context.user_data.setdefault(
            "drip_zoology_selected",
            [],
        )

        if data.startswith("drip_zoology_chapter_"):
            try:
                index = int(
                    data.removeprefix("drip_zoology_chapter_")
                )
            except ValueError:
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index < 0 or index >= len(zoology_chapters):
                await query.answer(
                    "Invalid chapter.",
                    show_alert=True,
                )
                return

            if index in selected:
                selected.remove(index)
            else:
                selected.append(index)

            selected.sort()

        if data == "drip_zoology_cancel":
            context.user_data.pop(
                "drip_zoology_selected",
                None,
            )

            await query.edit_message_text(
                "🩸 Drip Practice\n\n"
                "Select a subject to continue.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⚛️ Physics",
                            callback_data="drip_subject_physics",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Physical Chemistry",
                            callback_data="drip_subject_physical_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🧪 Inorganic Chemistry",
                            callback_data="drip_subject_inorganic_chemistry",
                        ),
                        InlineKeyboardButton(
                            "🧪 Organic Chemistry",
                            callback_data="drip_subject_organic_chemistry",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🌿 Botany",
                            callback_data="drip_subject_botany",
                        ),
                        InlineKeyboardButton(
                            "🦁 Zoology",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_quiz_generation",
                        ),
                    ],
                ]),
            )
            return

        if data == "drip_zoology_done":
            if not selected:
                await query.answer(
                    "⚠️ Select at least one chapter.",
                    show_alert=True,
                )
                return

            selected_names = [
                zoology_chapters[index]
                for index in selected
            ]

            context.user_data["drip_selected_chapters"] = selected_names

            await query.edit_message_text(
                "🩸 Drip Practice — Zoology\n\n"
                "✅ Selected chapters:\n\n"
                + "\n".join(
                    f"• {chapter}"
                    for chapter in selected_names
                )
                + "\n\n"
                "⏱️ Select posting interval:",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⏱️ 15 minutes",
                            callback_data="drip_interval_15",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 30 minutes",
                            callback_data="drip_interval_30",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 1 hour",
                            callback_data="drip_interval_1h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 2 hours",
                            callback_data="drip_interval_2h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "⏱️ 3 hours",
                            callback_data="drip_interval_3h",
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "« Back",
                            callback_data="drip_subject_zoology",
                        ),
                    ],
                ]),
            )
            return

        keyboard = []

        for index, chapter in enumerate(zoology_chapters):
            icon = "☑️" if index in selected else "⬜"

            keyboard.append([
                InlineKeyboardButton(
                    f"{icon} {chapter}",
                    callback_data=f"drip_zoology_chapter_{index}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)} selected)",
                callback_data="drip_zoology_done",
            )
        ])

        keyboard.append([
            InlineKeyboardButton(
                "« Cancel",
                callback_data="drip_zoology_cancel",
            )
        ])

        await query.edit_message_text(
            "🩸 Drip Practice — Zoology\n\n"
            "Tap one or more chapters, then Done:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (query.data or "").startswith("drip_target_group:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid group.",
                show_alert=True,
            )
            return

        try:
            async with SessionLocal() as session:
                group_service = GroupService(session)
                group = await group_service.get_group(group_id)

                if group is None:
                    await query.answer(
                        "🙂‍↔️ Group not found.",
                        show_alert=True,
                    )
                    return

                if not group.is_approved or not group.is_bot_admin:
                    await query.answer(
                        "⛔ This group is not eligible.",
                        show_alert=True,
                    )
                    return

            context.user_data["drip_target_chat_id"] = group.id
            context.user_data["drip_target_group_title"] = group.title
            context.user_data["drip_target_thread_id"] = group.quiz_thread_id

            interval_seconds = context.user_data.get(
                "drip_interval_seconds",
                15 * 60,
            )

            await query.edit_message_text(
                "🩸 Drip Practice — Group Selected\n\n"
                f"👥 Group: {group.title}\n"
                f"⏱️ Interval: {interval_seconds // 60} minutes\n\n"
                "✅ Group selected successfully.\n"
                "Next step: Start in Group will be added.",
            )

        except Exception as exc:
            print(f"⚠️ Drip group verification failed: {exc}")
            await query.answer(
                "🙂‍↔️ Could not verify group.",
                show_alert=True,
            )

        return

    elif (
        query.data == "drip_interval_menu"
        or (query.data or "").startswith("drip_interval_")
    ):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        data = query.data or ""

        interval_options = {
            "drip_interval_15": 15 * 60,
            "drip_interval_30": 30 * 60,
            "drip_interval_1h": 60 * 60,
            "drip_interval_2h": 2 * 60 * 60,
            "drip_interval_3h": 3 * 60 * 60,
        }

        if data in interval_options:
            interval_seconds = interval_options[data]
            context.user_data["drip_interval_seconds"] = (
                interval_seconds
            )

            interval_label = {
                "drip_interval_15": "15 minutes",
                "drip_interval_30": "30 minutes",
                "drip_interval_1h": "1 hour",
                "drip_interval_2h": "2 hours",
                "drip_interval_3h": "3 hours",
            }[data]

            try:
                async with SessionLocal() as session:
                    group_service = GroupService(session)
                    groups = await group_service.group_repo.list_approved()

                    groups = [
                        group
                        for group in groups
                        if group.is_approved and group.is_bot_admin
                    ]

                if not groups:
                    await query.edit_message_text(
                        "🙂‍↔️ No approved group available."
                    )
                    return

                keyboard = [
                    [
                        InlineKeyboardButton(
                            group.title,
                            callback_data=f"drip_target_group:{group.id}",
                        )
                    ]
                    for group in groups
                ]

                keyboard.append([
                    InlineKeyboardButton(
                        "⬅️ Back",
                        callback_data="drip_interval_menu",
                    )
                ])

                await query.edit_message_text(
                    "🩸 Drip Practice — Select Group\n\n"
                    f"✅ Interval: {interval_label}\n\n"
                    "Select the group where questions will be posted:",
                    reply_markup=InlineKeyboardMarkup(keyboard),
                )

            except Exception as exc:
                print(f"⚠️ Drip group loading failed: {exc}")
                await query.edit_message_text(
                    "🙂‍↔️ Could not load approved groups."
                )

            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "⏱️ 15 Minutes",
                    callback_data="drip_interval_15",
                ),
                InlineKeyboardButton(
                    "⏱️ 30 Minutes",
                    callback_data="drip_interval_30",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⏱️ 1 Hour",
                    callback_data="drip_interval_1h",
                ),
                InlineKeyboardButton(
                    "⏱️ 2 Hours",
                    callback_data="drip_interval_2h",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⏱️ 3 Hours",
                    callback_data="drip_interval_3h",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="drip_practice_menu",
                ),
            ],
        ]

        await query.edit_message_text(
            "🩸 Drip Practice — Posting Interval\n\n"
            "Select how often a new question should be posted:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "menu_live_quiz":
        keyboard = [
            [
                InlineKeyboardButton(
                    "▶️ Start Quiz",
                    callback_data="live_start",
                ),
                InlineKeyboardButton(
                    "⏹️ End Quiz",
                    callback_data="live_end",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔇 Mute Group",
                    callback_data="group_mute_select",
                ),
                InlineKeyboardButton(
                    "🔊 Unmute Group",
                    callback_data="group_unmute_select",
                ),
            ],
        ]

        if _elisha_is_owner(query.from_user.id):
            keyboard.append([
                InlineKeyboardButton(
                    "📢 Send Message",
                    callback_data="manual_message_start",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back to Menu",
                callback_data="menu_back",
            )
        ])

        await query.edit_message_text(
            "🎮 Live Quiz Controls\n\n"
            "Manage the currently running quiz.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "live_start":
        if (not _elisha_is_owner(query.from_user.id)):
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(QuizRun)
                .where(QuizRun.status == "scheduled")
                .order_by(QuizRun.scheduled_at.asc(), QuizRun.id.asc())
            )
            runs = list(result.scalars().all())

            keyboard = []

            for quiz_run in runs:
                quiz_result = await session.execute(
                    select(Quiz).where(Quiz.id == quiz_run.quiz_id)
                )
                quiz = quiz_result.scalar_one_or_none()

                if quiz is None or quiz.target_chat_id is None:
                    continue

                group_result = await session.execute(
                    select(Group).where(Group.id == quiz.target_chat_id)
                )
                group = group_result.scalar_one_or_none()

                group_title = (
                    group.title
                    if group is not None
                    else str(quiz.target_chat_id)
                )

                keyboard.append([
                    InlineKeyboardButton(
                        f"▶️ #{quiz_run.id} — {group_title}",
                        callback_data=f"live_start:{quiz_run.id}",
                    )
                ])

            keyboard.append([
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_live_quiz",
                )
            ])

            if not runs:
                message_text = (
                    "▶️ Start Live Quiz\n\n"
                    "No scheduled quizzes are available."
                )
            else:
                message_text = (
                    "▶️ Start Live Quiz\n\n"
                    "Select a scheduled quiz to start now:"
                )

            await query.edit_message_text(
                message_text,
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
        return

    elif query.data.startswith("live_start:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            run_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid quiz run.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(QuizRun).where(QuizRun.id == run_id)
            )
            quiz_run = result.scalar_one_or_none()

            if quiz_run is None:
                await query.answer(
                    "🙂‍↔️ Quiz run not found.",
                    show_alert=True,
                )
                return

            if quiz_run.status != "scheduled":
                await query.answer(
                    "⚠️ This quiz is no longer scheduled.",
                    show_alert=True,
                )
                return

            quiz_result = await session.execute(
                select(Quiz).where(Quiz.id == quiz_run.quiz_id)
            )
            quiz = quiz_result.scalar_one_or_none()

            if quiz is None or quiz.target_chat_id is None:
                await query.answer(
                    "🙂‍↔️ Quiz target group not found.",
                    show_alert=True,
                )
                return

            # Atomically claim the run before creating the task.
            repository = QuizRunRepository(session)
            claimed_run = await repository.claim_scheduled(
                quiz_run.id,
                datetime.utcnow(),
            )

            if claimed_run is None:
                await query.answer(
                    "⚠️ This quiz was already started or claimed.",
                    show_alert=True,
                )
                return

            await session.commit()

            chat_id = quiz.target_chat_id
            thread_id = getattr(quiz, "target_thread_id", None)

        async def _start_live_quiz():
            async with SessionLocal() as live_session:
                launcher = QuizRunPollLauncher(
                    session=live_session,
                    bot=context.bot,
                )
                try:
                    await launcher.launch(
                        quiz_run_id=run_id,
                        chat_id=chat_id,
                        message_thread_id=thread_id,
                    )
                except Exception as exc:
                    result = await live_session.execute(
                        select(QuizRun).where(QuizRun.id == run_id)
                    )
                    failed_run = result.scalar_one_or_none()
                    if failed_run is not None:
                        failed_run.status = "failed"
                        await live_session.commit()
                    print(
                        f"🙂‍↔️ Live QuizRun {run_id} failed: {exc}"
                    )

        context.application.create_task(_start_live_quiz())

        await query.answer("🚀 Live quiz started.")
        await query.edit_message_text(
            f"🚀 Quiz Run #{run_id} started successfully.\n\n"
            "The live quiz is now running.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⏹️ End This Quiz",
                        callback_data=f"live_end:{run_id}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "⬅️ Live Quiz Controls",
                        callback_data="menu_live_quiz",
                    )
                ],
            ]),
        )
        return

    elif query.data == "live_end":
        if (not _elisha_is_owner(query.from_user.id)):
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(QuizRun)
                .where(QuizRun.status == "running")
                .order_by(QuizRun.started_at.asc(), QuizRun.id.asc())
            )
            runs = list(result.scalars().all())

            keyboard = []

            for quiz_run in runs:
                quiz_result = await session.execute(
                    select(Quiz).where(Quiz.id == quiz_run.quiz_id)
                )
                quiz = quiz_result.scalar_one_or_none()

                if quiz is None:
                    continue

                group_title = "Unknown group"

                if quiz.target_chat_id is not None:
                    group_result = await session.execute(
                        select(Group).where(Group.id == quiz.target_chat_id)
                    )
                    group = group_result.scalar_one_or_none()

                    if group is not None:
                        group_title = group.title

                keyboard.append([
                    InlineKeyboardButton(
                        f"⏹️ #{quiz_run.id} — {group_title}",
                        callback_data=f"live_end:{quiz_run.id}",
                    )
                ])

            keyboard.append([
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_live_quiz",
                )
            ])

            if not runs:
                live_end_text = (
                    "⏹️ End Live Quiz\n\n"
                    "No live quizzes are currently running."
                )
            else:
                live_end_text = (
                    "⏹️ End Live Quiz\n\n"
                    "Select the quiz you want to end:"
                )

            await query.edit_message_text(
                live_end_text,
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
        return

    elif query.data.startswith("live_end:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            run_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid quiz run.",
                show_alert=True,
            )
            return

        task = get_active_quiz_task(run_id)

        if task is None:
            await query.answer(
                "⚠️ Active quiz task not found. It may have already ended or the bot may have restarted.",
                show_alert=True,
            )
            return

        task.cancel()

        async with SessionLocal() as session:
            result = await session.execute(
                select(QuizRun).where(QuizRun.id == run_id)
            )
            quiz_run = result.scalar_one_or_none()

            if quiz_run is not None:
                quiz_run.status = "finished"
                quiz_run.ended_at = datetime.utcnow()
                await session.commit()

        await query.answer("⏹️ Live quiz ended.")
        await query.edit_message_text(
            f"⏹️ Quiz Run #{run_id} has been ended.\n\n"
            "The quiz task was stopped and normal group permissions "
            "will be restored.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Live Quiz Controls",
                        callback_data="menu_live_quiz",
                    )
                ]
            ]),
        )
        return

    elif query.data == "menu_stats":
        keyboard = [
            [
                InlineKeyboardButton(
                    "🏆 Leaderboard",
                    callback_data="stats_leaderboard",
                ),
                InlineKeyboardButton(
                    "👑 All-Time Leaderboard",
                    callback_data="stats_all_time",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📅 Weekly Ranks",
                    callback_data="stats_weekly",
                ),
                InlineKeyboardButton(
                    "🪪 My Profile",
                    callback_data="stats_profile",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📜 Syllabus Progress",
                    callback_data="stats_syllabus",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_back",
                )
            ],
        ]

        await query.edit_message_text(
            "🏆 Leaderboards & Stats\n\n"
            "⚡ runs instantly  •  🧭 guides you with buttons  •  "
            "✍️ needs a bit of typing after tapping",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "stats_all_time":
        # Show every configured group that has a /setquiz topic.
        async with SessionLocal() as session:
            result = await session.execute(
                select(Group)
                .where(
                    Group.quiz_thread_id.is_not(None)
                )
                .order_by(Group.title.asc())
            )
            groups = list(result.scalars().all())

        if not groups:
            await query.edit_message_text(
                "📍 Which group is this for?\n\n"
                "No groups have a /setquiz topic configured yet.",
                reply_markup=InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_stats",
                        )
                    ]
                ]),
            )
            return

        keyboard = []

        for group in groups:
            keyboard.append([
                InlineKeyboardButton(
                    group.title,
                    callback_data=f"stats_all_time_group:{group.id}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="menu_stats",
            )
        ])

        await query.edit_message_text(
            "📍 Which group is this for?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (query.data or "").startswith("stats_all_time_group:"):
        try:
            group_id = int(
                query.data.split(":", 1)[1]
            )
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid group.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            group_result = await session.execute(
                select(Group).where(
                    Group.id == group_id
                )
            )
            group = group_result.scalar_one_or_none()

            if group is None:
                await query.answer(
                    "🙂‍↔️ Group not found.",
                    show_alert=True,
                )
                return

            if group.quiz_thread_id is None:
                await query.answer(
                    "🙂‍↔️ This group has no /setquiz topic.",
                    show_alert=True,
                )
                return

            # -------------------------------------------------
            # Cumulative points + correct answers from all
            # completed quiz runs belonging to this group.
            # -------------------------------------------------
            score_result = await session.execute(
                select(
                    QuizAttempt.user_id,
                    func.coalesce(
                        func.sum(QuizAttempt.score),
                        0,
                    ).label("points"),
                    func.coalesce(
                        func.sum(QuizAttempt.correct_answers),
                        0,
                    ).label("correct"),
                )
                .join(
                    QuizRun,
                    QuizRun.id == QuizAttempt.quiz_run_id,
                )
                .join(
                    Quiz,
                    Quiz.id == QuizRun.quiz_id,
                )
                .where(
                    Quiz.target_chat_id == group_id,
                    QuizRun.status == "finished",
                )
                .group_by(
                    QuizAttempt.user_id
                )
            )

            score_rows = score_result.all()

            # Count every answered question across all completed
            # quiz runs for accurate cumulative accuracy.
            response_result = await session.execute(
                select(
                    QuizAttempt.user_id,
                    func.count(
                        QuestionResponse.id
                    ).label("attempted"),
                )
                .join(
                    QuestionResponse,
                    QuestionResponse.attempt_id
                    == QuizAttempt.id,
                )
                .join(
                    QuizRun,
                    QuizRun.id == QuizAttempt.quiz_run_id,
                )
                .join(
                    Quiz,
                    Quiz.id == QuizRun.quiz_id,
                )
                .where(
                    Quiz.target_chat_id == group_id,
                    QuizRun.status == "finished",
                )
                .group_by(
                    QuizAttempt.user_id
                )
            )

            response_rows = response_result.all()

            attempted_by_user = {
                user_id: int(attempted or 0)
                for user_id, attempted in response_rows
            }

            if not score_rows:
                await query.edit_message_text(
                    f"🏆 All-Time Leaderboard\n\n"
                    f"👥 {group.title}\n\n"
                    "No completed quiz results are available yet.",
                    reply_markup=InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton(
                                "⬅️ Back",
                                callback_data="stats_all_time",
                            )
                        ]
                    ]),
                )
                return

            user_ids = [
                int(user_id)
                for user_id, _, _ in score_rows
            ]

            users_result = await session.execute(
                select(User).where(
                    User.id.in_(user_ids)
                )
            )

            users = {
                user.id: user
                for user in users_result.scalars().all()
            }

            leaderboard = []

            for user_id, points, correct in score_rows:
                user = users.get(user_id)

                if user is None:
                    continue

                points = int(points or 0)
                correct = int(correct or 0)
                attempted = attempted_by_user.get(
                    user_id,
                    0,
                )

                accuracy = (
                    round((correct / attempted) * 100)
                    if attempted > 0
                    else 0
                )

                leaderboard.append({
                    "user": user,
                    "points": points,
                    "correct": correct,
                    "attempted": attempted,
                    "accuracy": accuracy,
                })

            # Highest cumulative points first.
            # Same points -> higher cumulative accuracy.
            # Final fallback -> stable Telegram user ID order.
            leaderboard.sort(
                key=lambda item: (
                    -item["points"],
                    -item["accuracy"],
                    item["user"].id,
                )
            )

            def display_name(user):
                if user.username:
                    return f"@{user.username}"
                if user.first_name:
                    return user.first_name
                return f"User {user.id}"

            lines = [
                "◈ 𝗔𝗟𝗟-𝗧𝗜𝗠𝗘 𝗟𝗘𝗔𝗗𝗘𝗥𝗕𝗢𝗔𝗥𝗗 ◈",
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
                "",
            ]

            medals = ["🥇", "🥈", "🥉"]
            top_score = leaderboard[0]["points"]

            # Top 3.
            for rank, item in enumerate(
                leaderboard[:3],
                start=1,
            ):
                lines.append(
                    f"{medals[rank - 1]} "
                    f"{'CHAMPION' if rank == 1 else 'RUNNER-UP' if rank == 2 else '3RD PLACE'}"
                )
                lines.append(
                    f"     {display_name(item['user'])} — "
                    f"{item['points']} pts  ·  "
                    f"{item['accuracy']}% acc"
                )

                if rank > 1:
                    gap = top_score - item["points"]
                    if gap > 0:
                        lines.append(
                            f"     {gap} behind the top"
                        )

                lines.append("")

            # Positions 4–20.
            if len(leaderboard) > 3:
                lines.append("Also in the running")

                for rank, item in enumerate(
                    leaderboard[3:20],
                    start=4,
                ):
                    lines.append(
                        f"{rank}. "
                        f"{display_name(item['user'])} — "
                        f"{item['points']} pts  "
                        f"({item['accuracy']}% acc)"
                    )

            remaining = max(
                0,
                len(leaderboard) - 20,
            )

            if remaining:
                lines.extend([
                    "",
                    f"...and {remaining} more participants",
                ])

            lines.extend([
                "",
                "▷◁ The board resets next quiz — climb it.",
            ])

            leaderboard_text = "\n".join(lines)

            # Telegram message limit protection.
            chunks = []
            current_chunk = ""

            for line in leaderboard_text.splitlines(True):
                if (
                    current_chunk
                    and len(current_chunk) + len(line) > 3900
                ):
                    chunks.append(
                        current_chunk.rstrip()
                    )
                    current_chunk = ""

                current_chunk += line

            if current_chunk.strip():
                chunks.append(
                    current_chunk.rstrip()
                )

            # Post directly into the group's /setquiz topic.
            for chunk in chunks:
                await context.bot.send_message(
                    chat_id=group.id,
                    message_thread_id=group.quiz_thread_id,
                    text=chunk,
                )

        await query.edit_message_text(
            "✅ All-Time Leaderboard posted!\n\n"
            f"{group.title}\n"
            "🧵 Posted in the /setquiz topic.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "👑 View Another Group",
                        callback_data="stats_all_time",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "⬅️ Leaderboards & Stats",
                        callback_data="menu_stats",
                    )
                ],
            ]),
        )

    elif query.data == "menu_scheduling":
        keyboard = [
            [
                InlineKeyboardButton(
                    "⏰ Schedule Quiz",
                    callback_data="quiz_create",
                )
            ],
            [
                InlineKeyboardButton(
                    "📅 Scheduled Quizzes",
                    callback_data="schedule_list",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back to Menu",
                    callback_data="menu_back",
                )
            ],
        ]

        await query.edit_message_text(
            "🗓️ Reminders & Scheduling\n\n"
            "Manage quiz schedules:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "schedule_list":
        async with SessionLocal() as session:
            run_service = QuizRunService(
                QuizRunRepository(session)
            )
            runs = await run_service.list_scheduled()

            if not runs:
                await query.edit_message_text(
                    "⏰ Upcoming scheduled quizzes\n\n"
                    "No quizzes are currently scheduled.",
                    reply_markup=InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton(
                                "⬅️ Back",
                                callback_data="menu_scheduling",
                            )
                        ]
                    ]),
                )
                return

            lines = ["⏰ Upcoming scheduled quizzes\n"]
            keyboard = []

            for quiz_run in runs:
                quiz_result = await session.execute(
                    select(Quiz).where(
                        Quiz.id == quiz_run.quiz_id
                    )
                )
                quiz = quiz_result.scalar_one_or_none()

                if quiz is None:
                    continue

                if query.from_user.id not in OWNER_IDS and quiz.created_by != query.from_user.id:
                    continue

                # Actual group
                group_title = "Unknown group"
                if quiz.target_chat_id is not None:
                    group_result = await session.execute(
                        select(Group).where(
                            Group.id == quiz.target_chat_id
                        )
                    )
                    group = group_result.scalar_one_or_none()
                    if group is not None:
                        group_title = group.title

                # Actual chapters from questions
                chapter_result = await session.execute(
                    select(Question.chapter).where(
                        Question.quiz_id == quiz.id
                    )
                )

                chapters = []
                for (chapter,) in chapter_result.all():
                    if chapter and chapter not in chapters:
                        chapters.append(chapter)

                chapter_text = (
                    " + ".join(chapters)
                    if chapters
                    else "Chapter not set"
                )

                # Actual question count
                question_count_result = await session.execute(
                    select(func.count(Question.id)).where(
                        Question.quiz_id == quiz.id
                    )
                )
                question_count = question_count_result.scalar_one()

                # Actual scheduled date/time
                scheduled_at = quiz_run.scheduled_at

                if scheduled_at is not None:
                    scheduled_ist = scheduled_at.replace(
                        tzinfo=IST
                    )
                    date_text = scheduled_ist.strftime("%-d %b")
                    time_text = scheduled_ist.strftime(
                        "%I:%M %p"
                    ).lstrip("0")
                else:
                    date_text = "Not set"
                    time_text = "Not set"

                lines.extend([
                    f"✨ {group_title} ✨",
                    "",
                    f"#{quiz_run.id} — {date_text}, {time_text} IST",
                    f"{chapter_text}",
                    f"📝 {question_count} question(s)",
                    f"⏱️ {quiz_run.seconds_per_question}s per question",
                    "",
                ])

                if query.from_user.id in OWNER_IDS or quiz.created_by == query.from_user.id:
                    keyboard.append([
                        InlineKeyboardButton(
                            f"🔔 Ping #{quiz_run.id}",
                            callback_data=f"schedule_ping:{quiz_run.id}",
                        ),
                        InlineKeyboardButton(
                            f"🙂‍↔️ Cancel #{quiz_run.id}",
                            callback_data=f"schedule_cancel:{quiz_run.id}",
                        ),
                    ])
                    keyboard.append([
                        InlineKeyboardButton(
                            f"✏️ Rename #{quiz_run.id}",
                            callback_data=f"schedule_rename:{quiz_run.id}",
                        )
                    ])

            keyboard.append([
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data="menu_scheduling",
                )
            ])

            await query.edit_message_text(
                "\n".join(lines),
                reply_markup=InlineKeyboardMarkup(keyboard),
            )
            return

    elif query.data.startswith("schedule_ping:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            run_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid quiz run.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            run_service = QuizRunService(
                QuizRunRepository(session)
            )
            quiz_run = await run_service.get_run(run_id)

            if quiz_run is None:
                await query.answer(
                    "🙂‍↔️ Scheduled quiz not found.",
                    show_alert=True,
                )
                return

            if quiz_run.status != "scheduled":
                await query.answer(
                    "⚠️ This quiz is no longer scheduled.",
                    show_alert=True,
                )
                return

            quiz_result = await session.execute(
                select(Quiz).where(Quiz.id == quiz_run.quiz_id)
            )
            quiz = quiz_result.scalar_one_or_none()

            if quiz is None:
                await query.answer(
                    "🙂‍↔️ Quiz not found.",
                    show_alert=True,
                )
                return

            chat_id = quiz.target_chat_id

            if chat_id is None:
                await query.answer(
                    "🙂‍↔️ No target group found.",
                    show_alert=True,
                )
                return

            group_result = await session.execute(
                select(Group).where(Group.id == chat_id)
            )
            group = group_result.scalar_one_or_none()

            group_title = (
                group.title
                if group is not None
                else str(chat_id)
            )

            # ============================================================
            # PING REFRESH:
            # 1. Read previous alert ID.
            # 2. Delete it.
            # 3. Clear DB ID BEFORE sending the new alert.
            # 4. Send fresh alert.
            # 5. Store only the new message ID.
            # ============================================================

            old_message_id = quiz_run.alert_message_id

            if old_message_id is not None:
                print(
                    f"🔄 Ping refresh: deleting old alert "
                    f"QuizRun={run_id}, chat={chat_id}, "
                    f"message_id={old_message_id}"
                )

                try:
                    await context.bot.delete_message(
                        chat_id=chat_id,
                        message_id=int(old_message_id),
                    )
                    print(
                        f"✅ Previous quiz alert deleted: "
                        f"message_id={old_message_id}"
                    )
                except Exception as exc:
                    print(
                        f"⚠️ Previous alert delete failed: "
                        f"QuizRun={run_id}, chat={chat_id}, "
                        f"message_id={old_message_id} | {exc}"
                    )

            # Never keep the stale ID after this point.
            quiz_run.alert_message_id = None
            await session.commit()

            # ============================================================
            # GET ACTUAL CHAPTER(S) FROM QUIZ QUESTIONS
            # ============================================================
            chapter_result = await session.execute(
                select(Question.chapter).where(
                    Question.quiz_id == quiz.id
                )
            )

            chapters = []
            for (chapter,) in chapter_result.all():
                if chapter:
                    chapter = str(chapter).strip()
                    if chapter and chapter not in chapters:
                        chapters.append(chapter)

            chapter_text = (
                " + ".join(chapters)
                if chapters
                else "Chapter not set"
            )

            print(
                f"📌 Ping chapter resolved: "
                f"QuizRun={run_id} | {chapter_text}"
            )

            # Count questions.
            count_result = await session.execute(
                select(func.count(Question.id)).where(
                    Question.quiz_id == quiz.id
                )
            )
            total_questions = count_result.scalar_one() or 0

            # ============================================================
            # SEND NEW PING
            # ============================================================
            sent = None

            try:
                sent = await send_scheduled_quiz_alert(
                    context=context,
                    chat_id=chat_id,
                    group_title=group_title,
                    title=quiz.title,
                    subject=getattr(quiz, "subject", None),
                    chapter=chapter_text,
                    total_questions=total_questions,
                    seconds_per_question=quiz_run.seconds_per_question,
                    scheduled_at=quiz_run.scheduled_at,
                    message_thread_id=getattr(
                        quiz,
                        "target_thread_id",
                        None,
                    ),
                )
            except Exception as exc:
                print(
                    f"⚠️ Topic Ping failed for QuizRun={run_id}: {exc}"
                )

                # Topic fallback.
                sent = await send_scheduled_quiz_alert(
                    context=context,
                    chat_id=chat_id,
                    group_title=group_title,
                    title=quiz.title,
                    subject=getattr(quiz, "subject", None),
                    chapter=chapter_text,
                    total_questions=total_questions,
                    seconds_per_question=quiz_run.seconds_per_question,
                    scheduled_at=quiz_run.scheduled_at,
                    message_thread_id=None,
                )

            # ============================================================
            # SAVE ONLY THE NEW MESSAGE ID
            # ============================================================
            if sent is None:
                raise RuntimeError(
                    "Ping message was not returned by sender."
                )

            quiz_run.alert_message_id = sent.message_id
            await session.commit()

            print(
                f"✅ New Ping alert saved: "
                f"QuizRun={run_id}, message_id={sent.message_id}"
            )

        # Telegram TOP TOAST — not popup.
        await query.answer(
            "🔔 Ping sent — previous reminder replaced."
        )

    elif query.data.startswith("schedule_cancel:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            run_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid quiz run.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            run_service = QuizRunService(
                QuizRunRepository(session)
            )

            quiz_run = await run_service.get_run(run_id)

            if quiz_run is None:
                await query.answer(
                    "🙂‍↔️ Scheduled quiz not found.",
                    show_alert=True,
                )
                return

            if quiz_run.status != "scheduled":
                await query.answer(
                    "⚠️ This quiz is no longer scheduled.",
                    show_alert=True,
                )
                return

            quiz_result = await session.execute(
                select(Quiz).where(
                    Quiz.id == quiz_run.quiz_id
                )
            )
            quiz = quiz_result.scalar_one_or_none()

            if quiz is None:
                await query.answer(
                    "🙂‍↔️ Quiz not found.",
                    show_alert=True,
                )
                return

            if query.from_user.id not in OWNER_IDS and quiz.created_by != query.from_user.id:
                await query.answer(
                    "⛔ You can only cancel your own quizzes.",
                    show_alert=True,
                )
                return

            quiz_title = quiz.title

            quiz_run.status = "cancelled"
            await session.commit()

        await query.answer(
            "✅ Scheduled quiz cancelled.",
            show_alert=True,
        )

        await query.edit_message_text(
            f"✅ Quiz cancelled successfully.\n\n"
            f"📝 {quiz_title}\n"
            f"🆔 Quiz Run: #{run_id}\n\n"
            "The quiz will not start, even after a bot restart.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "📅 Scheduled Quizzes",
                            callback_data="schedule_list",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            "⬅️ Back",
                            callback_data="menu_scheduling",
                        )
                    ],
                ]
            ),
        )

    elif query.data == "menu_group_mute":
        if (not _elisha_is_owner(query.from_user.id)):
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group)
                .where(
                    Group.is_approved.is_(True),
                    Group.is_bot_admin.is_(True),
                )
                .order_by(Group.title.asc())
            )
            groups = list(result.scalars().all())

        if not groups:
            await query.edit_message_text(
                "🔇 Group Auto-Delete\n\n"
                "No approved groups are currently available.",
                reply_markup=InlineKeyboardMarkup(
                    [[
                        InlineKeyboardButton(
                            "⬅️ Back to Menu",
                            callback_data="menu_back",
                        )
                    ]]
                ),
            )
            return

        keyboard = []

        for group in groups:
            status = "🔴 OFF"
            if group.mute_enabled:
                status = "🟢 ON"

            keyboard.append([
                InlineKeyboardButton(
                    f"{status} {group.title}",
                    callback_data=f"group_mute:{group.id}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back to Menu",
                callback_data="menu_back",
            )
        ])

        await query.edit_message_text(
            "🔇 Group Auto-Delete\n\n"
            "Select a group to enable or disable automatic "
            "message deletion.\n\n"
            "⚠️ Messages will still be sent normally; "
            "the bot will delete them automatically.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data.startswith("group_mute:"):
        if (not _elisha_is_owner(query.from_user.id)):
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "🙂‍↔️ Invalid group.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:

            group_service = GroupService(session)
            group = await group_service.get_group(group_id)

            if group is None:
                await query.answer(
                    "🙂‍↔️ Group not found.",
                    show_alert=True,
                )
                return

            if not group.is_approved or not group.is_bot_admin:
                await query.answer(
                    "⚠️ This group is not currently eligible.",
                    show_alert=True,
                )
                return

            new_state = not group.mute_enabled

            await group_service.set_mute(
                group_id,
                new_state,
            )

            status_text = (
                "🟢 ENABLED"
                if new_state
                else "🔴 DISABLED"
            )

            group_title = group.title

        await query.answer(
            f"Auto-delete {status_text.lower()}.",
            show_alert=True,
        )

        await query.edit_message_text(
            "🔇 Group Auto-Delete\n\n"
            f"👥 Group: {group_title}\n"
            f"📌 Status: {status_text}\n\n"
            + (
                "🗑️ New group messages will be deleted automatically.\n"
                "Members can still send messages normally."
                if new_state
                else
                "💬 Normal group messaging has been restored."
            ),
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔇 Manage Groups",
                        callback_data="menu_group_mute",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "⬅️ Back to Menu",
                        callback_data="menu_back",
                    )
                ],
            ]),
        )

    elif query.data == "menu_help":
        keyboard = [
            [
                InlineKeyboardButton(
                    "⬅️ Back to Menu",
                    callback_data="menu_back",
                )
            ]
        ]

        help_text = """💡 How to run a quiz — start to finish

You don't need to memorize anything below — just follow it once and you'll have it.

📋 The normal flow

1️⃣ Run /menu and tap ✨ Create New Quiz — pick the subject(s), then the chapter(s) within each one.

2️⃣ Choose how to fill it: ✏️ Paste My Own Questions or 🤖 AI-Generate Questions.

3️⃣ Once questions are in, you'll see options to start the quiz, schedule it, add more questions, or cancel.

4️⃣ While it's running, you can use the available quiz controls to manage the live quiz.

🧭 Everything is available from /menu — use the buttons to move through the quiz flow.

✍️ Prefer typing it yourself?

You can also send /newquiz followed by your questions in this format:

Q1: What is the powerhouse of the cell?
A) Nucleus
B) Mitochondria
C) Ribosome
D) Golgi body
Answer: B
Explanation: Mitochondria generate ATP via oxidative phosphorylation.

The "Q1:" number is just a label. A bare "Q:" can also be used.

Statement/assertion-style questions work too — everything between the question marker and the first A) option is treated as part of the question.

🧭 Run /menu anytime — it's your tap-driven control panel.

Re-open this anytime with the 💡 Tips & Help button on /menu."""

        await query.edit_message_text(
            help_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "menu_settings":
        if not _settings_rbac_ok:
            return

        _pf95 = context.chat_data.pop('_v95_prefetched_grps', None)
        groups = _pf95 if isinstance(_pf95, list) else await _get_live_settings_groups(context.bot, query.from_user.id)

        keyboard = []

        for group in groups:
            group_name = getattr(group, "title", None) or getattr(
                group,
                "name",
                "Unnamed Group",
            )

            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"📍 {group_name}",
                        callback_data=f"settings_group:{group.id}",
                    )
                ]
            )

        if not keyboard:
            keyboard.append(
                [
                    InlineKeyboardButton(
                        "📍 No approved groups found",
                        callback_data="menu_settings",
                    )
                ]
            )

        try:
            await query.answer()
        except Exception:
            pass
        await query.edit_message_text(
            "⚙️ Settings\n"
            "<i>Which group would you like to manage?</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_group:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            group = result.scalars().first()

        if not group:
            await query.answer(
                "Group not found.",
                show_alert=True,
            )
            return

        group_name = (
            getattr(group, "title", None)
            or getattr(group, "name", None)
            or "Unnamed Group"
        )

        telegram_group_id = (
            getattr(group, "chat_id", None)
            or getattr(group, "telegram_id", None)
            or group_id
        )

        keyboard = [
            [
                InlineKeyboardButton(
                    "📈 Study Tracker",
                    callback_data=f"settings_section:{group_id}:study",
                ),
                InlineKeyboardButton(
                    "📊 Quiz & Polls",
                    callback_data=f"settings_quiz_polls:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏆 Engagement",
                    callback_data=f"settings_engagement:{group_id}",
                ),
                InlineKeyboardButton(
                    "Syllabus Lookups",
                    callback_data=f"settings_section:{group_id}:syllabus",
                ),
            ],
            [
                InlineKeyboardButton(
                    "💬 Chatty AI",
                    callback_data=f"settings_chatty_ai:{group_id}",
                ),
                InlineKeyboardButton(
                    "👋 Welcome Messages",
                    callback_data=f"settings_welcome:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📕 Leave Messages",
                    callback_data=f"settings_leave:{group_id}",
                ),
                InlineKeyboardButton(
                    "🔨 Moderation",
                    callback_data=f"settings_moderation:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🛡️ Anti-Spam",
                    callback_data=f"settings_antispam:{group_id}",
                ),
                InlineKeyboardButton(
                    "⚙️ Settings & Utility",
                    callback_data=f"settings_utility:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📢 Tagging & Broadcast",
                    callback_data=f"settings_broadcast:{group_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "🧬 Exam Target: NEET",
                    callback_data=f"settings_section:{group_id}:neet",
                )
            ],
            [
                InlineKeyboardButton(
                    "✨ Premium",
                    callback_data=f"settings_section:{group_id}:premium",
                )
            ],
            [
                InlineKeyboardButton(
                    "⚡ Easy Buttons Studio (64+ Slots)",
                    callback_data=f"ebtn:hub:{group_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "🎮 More Settings",
                    callback_data=f"adv:{group_id}:page:home",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔄 Switch group",
                    callback_data="menu_settings",
                )
            ],
        ]

        # Live group settings sync
        _live_mute = False
        _live_welcome = False
        _live_warn = 5
        _live_exam = "NEET"
        _live_qr = False
        try:
            async with SessionLocal() as _lsess:
                _gres = await _lsess.execute(select(Group).where(Group.id == group_id))
                _lgrp = _gres.scalar_one_or_none()
                if _lgrp is not None:
                    _live_mute = bool(getattr(_lgrp, "mute_enabled", False))
                    _live_welcome = bool(getattr(_lgrp, "welcome_enabled", False))
                    _live_warn = int(getattr(_lgrp, "warn_limit", 5) or 5)
                    _live_exam = str(getattr(_lgrp, "exam_target", None) or "NEET")
                    _live_qr = bool(getattr(_lgrp, "qr_enabled", False))
        except Exception:
            pass

        try:
            _live_flood = bool(await get_antispam_enabled(group_id, "flood"))
        except Exception:
            _live_flood = False
        try:
            _live_links = bool(await get_antispam_enabled(group_id, "links"))
        except Exception:
            _live_links = False
        try:
            _live_words = bool(await get_antispam_enabled(group_id, "words"))
        except Exception:
            _live_words = False
        try:
            _qr_fn_val = await get_antispam_enabled(group_id, "qr")
            if _qr_fn_val is not None:
                _live_qr = bool(_qr_fn_val)
        except Exception:
            pass

        try:
            _live_qm = await get_group_quiet_mode(group_id)
            _live_night = bool(_live_qm.get("night_enabled", False))
            _live_day = bool(_live_qm.get("day_enabled", False))
            _night_range = f"{_format_quiet_minute(_live_qm['night_start_minute'])} – {_format_quiet_minute(_live_qm['night_end_minute'])}"
            _day_range = f"{_format_quiet_minute(_live_qm['day_start_minute'])} – {_format_quiet_minute(_live_qm['day_end_minute'])}"
        except Exception:
            _live_night = False
            _live_day = False
            _night_range = "9:00 PM – 7:00 AM"
            _day_range = "9:00 AM – 3:00 PM"

        _dot = lambda v: "🟢" if v else "⚪"
        _active_total = sum((
            _live_flood,
            _live_links,
            _live_words,
            _live_qr,
            _live_mute,
            _live_night,
            _live_day,
            _live_welcome,
        ))

        settings_text = (
            f"⚙️ ✨ {group_name} ✨\n"
            f"<code>{telegram_group_id}</code>\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🛡️ <b>{_active_total}/8 protections active</b>\n\n"
            f"🧬 Exam target — <b>{_live_exam}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "—\n\n"
            "🛡️ <b>Protection</b>\n"
            f"{_dot(_live_flood)} Anti-flood  <i>(limit 5)</i>\n"
            f"{_dot(_live_links)} Link filter\n"
            f"{_dot(_live_words)} Foul-language filter\n"
            f"{_dot(_live_qr)} QR code blocker\n"
            f"{_dot(_live_mute)} General mute\n\n"
            "🕘 <b>Quiet Hours</b>\n"
            f"{_dot(_live_night)} Night mode  <i>({_night_range})</i>\n"
            f"{_dot(_live_day)} Class Mode  <i>({_day_range})</i>\n\n"
            "💬 <b>Community</b>\n"
            f"{_dot(_live_welcome)} Welcome greetings\n"
            f"⚠️ Warn limit — <b>{_live_warn}</b>\n\n"
            "<i>Pick a section below to configure ↓</i>"
        )

        await query.edit_message_text(
            settings_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_section:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":")
        if len(parts) != 3:
            await query.answer("Invalid settings section.", show_alert=True)
            return

        try:
            group_id = int(parts[1])
        except ValueError:
            await query.answer("Invalid group.", show_alert=True)
            return

        section = parts[2]
        section_names = {
            "study": "Study Tracker",
            "syllabus": "Syllabus Lookups",
            "neet": "🎯 Exam Target: NEET",
            "premium": "⭐ Premium",
        }
        section_name = section_names.get(section)

        if section_name is None:
            await query.answer("Unknown settings section.", show_alert=True)
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            group = result.scalars().first()

        if group is None:
            await query.answer("Group not found.", show_alert=True)
            return

        if section == "premium":
            message = (
                "⭐ <b>Premium</b>\\n\\n"
                "Premium features will be added after V1."
            )
        elif section == "neet":
            message = (
                "🎯 <b>Exam Target: NEET</b>\\n\\n"
                "This section does not yet have a dedicated settings handler."
            )
        elif section == "study":
            message = (
                "<b>Study Tracker</b>\\n\\n"
                "This section does not yet have a dedicated settings handler."
            )
        else:
            message = (
                "<b>Syllabus Lookups</b>\\n\\n"
                "This section does not yet have a dedicated settings handler."
            )

        keyboard = [[
            InlineKeyboardButton(
                "◀️ Back to Settings",
                callback_data=f"settings_group:{group_id}",
            )
        ]]

        await query.answer()
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_quiz_polls:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            group = result.scalars().first()

        if not group:
            await query.answer(
                "Group not found.",
                show_alert=True,
            )
            return

        group_name = getattr(
            group,
            "title",
            None,
        ) or getattr(
            group,
            "name",
            "Unnamed Group",
        )

        keyboard = [
            [
                InlineKeyboardButton(
                    "📥 Post quiz poll now",
                    callback_data=f"quizpoll_action:{group_id}:quiz",
                ),
                InlineKeyboardButton(
                    "📥 Post subject poll now",
                    callback_data=f"quizpoll_action:{group_id}:subject",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏁 /endsubjectpoll (Idle)",
                    callback_data=f"quizpoll_action:{group_id}:end",
                ),
                InlineKeyboardButton(
                    "🌟 View tonight's quiz",
                    callback_data=f"quizpoll_action:{group_id}:tonight",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📊 How to create a custom poll",
                    callback_data=f"quizpoll_action:{group_id}:custom",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔔 Send poll reminder now",
                    callback_data=f"quizpoll_action:{group_id}:reminder",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔒 🎯 Adaptive Difficulty Quizzes",
                    callback_data=f"quizpoll_action:{group_id}:adaptive",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data="menu_back",
                )
            ],
        ]

        await query.edit_message_text(
            "📊 Quiz & Polls\n\n"
            "<i>Attendance and subject polls for quiz nights, "
            "plus non-voter nudges.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/quizpoll</b> — Posts a quiz-attendance poll.\n"
            "Non-voters get auto-tagged after 2 hours.\n\n"
            "▸ <b>/subjectpoll</b> — Posts a poll for the group "
            "to vote on tonight's quiz subject.\n\n"
            "▸ <b>/endsubjectpoll</b> — Closes the subject poll "
            "and announces the winning subject.\n\n"
            "▸ <b>/tonightsquiz</b> — Shows tonight's decided "
            "quiz subject/details.\n\n"
            "▸ <b>/poll</b> — Quick generic poll. Type "
            "<code>/poll (question) | (opt1) | (opt2)</code> in DM.\n\n"
            "▸ <b>/pollreminder</b> — Sends a general reminder "
            "nudge about an open poll.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("quizpoll_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        messages = {
            "quiz": "📥 Quiz poll action selected.",
            "subject": "📥 Subject poll action selected.",
            "end": "🏁 End subject poll action selected.",
            "tonight": "🌟 Tonight's quiz action selected.",
            "custom": "📊 Custom poll help selected.",
            "reminder": "🔔 Poll reminder action selected.",
            "adaptive": "🎯 Adaptive quiz action selected.",
        }

        await query.answer(
            messages.get(action, "Action selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_engagement:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "👍 Kudos · ×2",
                    callback_data=f"engagement_action:{group_id}:kudos",
                ),
                InlineKeyboardButton(
                    "📊 Performance · ×4",
                    callback_data=f"engagement_action:{group_id}:performance",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔪 Kill Game · ×5",
                    callback_data=f"engagement_action:{group_id}:kill",
                ),
                InlineKeyboardButton(
                    "💬 Daily Pep Talk · ×1",
                    callback_data=f"engagement_action:{group_id}:pep",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔒 🤝 AI Study-Buddy Matching",
                    callback_data=f"engagement_action:{group_id}:matching",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "🏆 <b>Engagement</b>\n\n"
            "<i>Points, leaderboards, and playful mini-games "
            "that keep the group active.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_welcome:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "✏️ Welcome Message Text",
                    callback_data=f"welcome_action:{group_id}:text",
                ),
                InlineKeyboardButton(
                    "⚪ Welcome Greetings",
                    callback_data=f"welcome_action:{group_id}:status",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🟢 /welcome",
                    callback_data=f"welcome_action:{group_id}:on",
                ),
                InlineKeyboardButton(
                    "🔴 /welcomeoff",
                    callback_data=f"welcome_action:{group_id}:off",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "👋 <b>Welcome Messages</b>\n\n"
            "<i>What new members see when they join, "
            "and whether it's shown at all.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/setwelcome</b> — Sets or edits the "
            "new-member welcome text.\n\n"
            "▸ <b>/welcome</b> — Turns welcome messages back on.\n\n"
            "▸ <b>/welcomeoff</b> — Silences welcome messages "
            "without deleting the saved text.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("welcome_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        messages = {
            "text": "✏️ Use /setwelcome to edit the welcome text.",
            "status": "⚪ Welcome greeting status selected.",
            "on": "🟢 Use /welcome in the selected group.",
            "off": "🔴 Use /welcomeoff in the selected group.",
        }

        await query.answer(
            messages.get(action, "Welcome option selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_chatty_ai:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        from app.services.group_ai_settings import get_group_ai_modes
        mode_state = get_group_ai_modes(group_id)
        def _mode_label(key, title):
            return f"{'🟢' if mode_state.get(key) else '⚪'} {title}"

        new_panel = await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=_chatty_ai_panel_text(group_id),
            reply_markup=_chatty_ai_keyboard(group_id),
            parse_mode="HTML",
        )
        try:
            await query.message.delete()
        except Exception:
            logger = logging.getLogger(__name__)
            logger.warning("Could not delete previous menu message after Chatty AI panel sent.", exc_info=True)

    elif query.data.startswith("chatty_action:"):
        if not _settings_rbac_ok:
            return

        from app.services.group_ai_settings import toggle_group_ai_mode

        parts = query.data.split(":", 2)
        try:
            group_id = int(parts[1])
            action = parts[2]
        except (ValueError, IndexError):
            await query.answer("Invalid Chatty AI setting.", show_alert=True)
            return

        allowed_modes = {
            "text", "groupchatty", "roastmode", "flirtmode", "ultraflirtmode",
            "jumpin", "jumpinnudge", "jumpin_nudge",
        }
        if action not in allowed_modes:
            await query.answer("Unknown Chatty AI mode.", show_alert=True)
            return

        try:
            from app.services.group_ai_settings import get_group_ai_modes as _get_gai_m
            _cur_gai_on = bool(_get_gai_m(group_id).get(action))
            _gai_lbl = f'Chatty AI ({action.replace("_", " ").title()})'
            if not await _rbac_enforce_toggle(context.bot, query, group_id, f'chatty:{action}', _gai_lbl, turning_on=(not _cur_gai_on)):
                return
            modes = toggle_group_ai_mode(group_id, action)
            enabled = bool(modes.get(action))
            status = "ON 🟢" if enabled else "OFF ⚪"
            if action == "ultraflirtmode":
                callback_response = (
                    "✨ UltraFlirt activated — playful banter ON"
                    if enabled
                    else "UltraFlirt deactivated — playful banter OFF"
                )
            else:
                callback_response = f"{action.replace('_', ' ').title()}: {status}"

            # Give the button user an immediate Telegram callback response.
            # Keep this to one acknowledgement; the panel refresh follows below.
            try:
                await query.answer(callback_response)
            except Exception:
                logging.getLogger(__name__).warning(
                    "Chatty AI callback acknowledgement failed.", exc_info=True
                )

            # Send first. Only delete the previous panel after Telegram confirms
            # that the new message with a valid keyboard was created.
            new_panel = await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=_chatty_ai_panel_text(group_id),
                reply_markup=_chatty_ai_keyboard(group_id),
                parse_mode="HTML",
            )

            try:
                await query.message.delete()
            except Exception:
                logging.getLogger(__name__).warning(
                    "New Chatty AI panel sent, but old panel deletion failed.",
                    exc_info=True,
                )

        except Exception:
            logging.getLogger(__name__).exception("Chatty AI mode toggle failed")
            # Do not call query.answer again: it may already have been answered.


    elif query.data.startswith("settings_leave:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "✏️ Leave Message Text",
                    callback_data=f"leave_action:{group_id}:text",
                ),
                InlineKeyboardButton(
                    "🟢 Leave Messages",
                    callback_data=f"leave_action:{group_id}:status",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🟢 /leaveon",
                    callback_data=f"leave_action:{group_id}:on",
                ),
                InlineKeyboardButton(
                    "🔴 /leaveoff",
                    callback_data=f"leave_action:{group_id}:off",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "🚪 <b>Leave Messages</b>\n\n"
            "<i>What the group sees when a member leaves, "
            "and whether it's shown at all.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/setleave</b> — Sets or edits the "
            "member-departure goodbye text.\n\n"
            "▸ <b>/leaveon</b> — Turns leave messages back on.\n\n"
            "▸ <b>/leaveoff</b> — Silences leave messages "
            "without deleting the saved text.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("leave_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        messages = {
            "text": "✏️ Use /setleave to edit the leave text.",
            "status": "🟢 Leave-message status selected.",
            "on": "🟢 Use /leaveon in the selected group.",
            "off": "🔴 Use /leaveoff in the selected group.",
        }

        await query.answer(
            messages.get(action, "Leave option selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_antispam:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        has_topics, emergency_enabled, _admins_exempt = (
            await get_group_emergency_state(group_id)
        )

        emergency_dashboard_label = (
            "📢 Emergency Mute · ON"
            if has_topics and emergency_enabled
            else "📢 Emergency Mute · OFF"
        )

        _qm_cfg = await get_group_quiet_mode(group_id)
        _night_btn_label = "🌙 Night Mode · ON" if _qm_cfg["night_enabled"] else "🌙 Night Mode · OFF"
        _day_btn_label = "☀️ Class Mode · ON" if _qm_cfg["day_enabled"] else "☀️ Class Mode · OFF"

        words_on = await get_antispam_enabled(group_id, "words")
        flood_on = await get_antispam_enabled(group_id, "flood")
        links_on = await get_antispam_enabled(group_id, "links")
        qr_on = await get_antispam_enabled(group_id, "qr")
        jc_btn_label = await get_join_captcha_summary_label(group_id)
        word_count = await get_banned_word_count()
        keyboard = [
            [
                InlineKeyboardButton(
                    f"🚫 Banned Words · {'🟢 ON' if words_on else '🔴 OFF'} · {word_count}",
                    callback_data=f"bw_settings:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    f"🌊 Flood Protection · {'🟢 ON' if flood_on else '🔴 OFF'}",
                    callback_data=f"flood_settings:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    f"🔗 Link Restrictions · {'🟢 ON' if links_on else '🔴 OFF'}",
                    callback_data=f"link_settings:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    f"⬛ QR Code Blocker · {'🟢 ON' if qr_on else '🔴 OFF'}",
                    callback_data=f"qr_settings:{group_id}:open",
                ),
                InlineKeyboardButton(
                    _night_btn_label,
                    callback_data=f"settings_nightmode:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    _day_btn_label,
                    callback_data=f"settings_daymode:{group_id}",
                ),
                InlineKeyboardButton(
                    emergency_dashboard_label,
                    callback_data=f"settings_emergency_mute:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⚠️ Warnings · ×1",
                    callback_data=f"antispam_action:{group_id}:warnings",
                ),
                InlineKeyboardButton(
                    "⚙️ General · ×4",
                    callback_data=f"antispam_action:{group_id}:general",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🧩 Sticker Delete Mode",
                    callback_data=f"sticker_delete:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    "🧹 Auto Deletion",
                    callback_data=f"topic_autodelete:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    jc_btn_label,
                    callback_data=f"jc:{group_id}:open",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "🛡️ <b>Anti-Spam</b>\n\n"
            "<i>Automatic protection — flood limits, "
            "link/word filtering, and quiet hours.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("antispam_action:"):
        __import__("logging").getLogger(__name__).warning(
            "ANTISPAM_BIO_CLICK user=%s data=%s",
            getattr(query.from_user, "id", None),
            query.data,
        )
        if not _settings_rbac_ok:
            await query.answer("🔒 Owner only.", show_alert=True)
            return

        parts = query.data.split(":", 2)
        try:
            group_id = int(parts[1])
            action = parts[2]
        except (ValueError, IndexError):
            await query.answer("Invalid Anti-Spam setting.", show_alert=True)
            return

        if action in ("words", "flood", "links", "qr"):
            _as_cur = bool(await get_antispam_enabled(group_id, action))
            _as_lbls = {"words": "Banned Words", "flood": "Flood Protection", "links": "Link Restrictions", "qr": "QR Code Blocker"}
            if not await _rbac_enforce_toggle(context.bot, query, group_id, f'antispam:{action}', _as_lbls[action], turning_on=(not _as_cur)):
                return
            enabled = await toggle_antispam(group_id, action)
            feature_names = {
                "words": "Banned Words",
                "flood": "Flood Protection",
                "links": "Link Restrictions",
                "qr": "QR Code Blocker",
            }
            await query.answer(
                f"{feature_names[action]} {'enabled' if enabled else 'disabled'} for this group.",
                show_alert=True,
            )
            # Re-render this selected group's Anti-Spam panel with live status.
            words_on = await get_antispam_enabled(group_id, "words")
            flood_on = await get_antispam_enabled(group_id, "flood")
            links_on = await get_antispam_enabled(group_id, "links")
            qr_on = await get_antispam_enabled(group_id, "qr")
            jc_btn_label = await get_join_captcha_summary_label(group_id)
            _em_has, _em_on, _em_adm = await get_group_emergency_state(group_id)
            _em_btn_label = "📢 Emergency Mute · ON" if _em_on else "📢 Emergency Mute · OFF"
            _qm_live = await get_group_quiet_mode(group_id)
            word_count = await get_banned_word_count()
            keyboard = [
                [InlineKeyboardButton(f"🚫 Banned Words · {'🟢 ON' if words_on else '🔴 OFF'} · {word_count}", callback_data=f"bw_settings:{group_id}:open")],
                [InlineKeyboardButton(f"🌊 Flood Protection · {'🟢 ON' if flood_on else '🔴 OFF'}", callback_data=f"flood_settings:{group_id}:open")],
                [InlineKeyboardButton(f"🔗 Link Restrictions · {'🟢 ON' if links_on else '🔴 OFF'}", callback_data=f"link_settings:{group_id}:open")],
                [InlineKeyboardButton(f"⬛ QR Code Blocker · {'🟢 ON' if qr_on else '🔴 OFF'}", callback_data=f"qr_settings:{group_id}:open"), InlineKeyboardButton("🌙 Night Mode · ON" if _qm_live["night_enabled"] else "🌙 Night Mode · OFF", callback_data=f"settings_nightmode:{group_id}")],
                [InlineKeyboardButton("☀️ Class Mode · ON" if _qm_live["day_enabled"] else "☀️ Class Mode · OFF", callback_data=f"settings_daymode:{group_id}"), InlineKeyboardButton(_em_btn_label, callback_data=f"settings_emergency_mute:{group_id}")],
                [InlineKeyboardButton("⚠️ Warnings · ×1", callback_data=f"antispam_action:{group_id}:warnings"), InlineKeyboardButton("⚙️ General · ×4", callback_data=f"antispam_action:{group_id}:general")],
                [InlineKeyboardButton("🧩 Sticker Delete Mode", callback_data=f"sticker_delete:{group_id}:open")],
                [InlineKeyboardButton("🧹 Auto Deletion", callback_data=f"topic_autodelete:{group_id}:open")],
                [InlineKeyboardButton(jc_btn_label, callback_data=f"jc:{group_id}:open")],
                [InlineKeyboardButton("⚡ Easy Buttons (Modes & Silence)", callback_data=f"ebtn:cat:modes:{group_id}:0")],
                [InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id}")],
            ]
            try:
                await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))
            except Exception:
                try:
                    await query.edit_message_text(
                        "🛡️ <b>Anti-Spam</b>\n\n"
                        "<i>Automatic protection — flood limits, "
                        "link/word filtering, and quiet hours.</i>\n\n"
                        "━━━━━━━━━━━━━━━━━━",
                        reply_markup=InlineKeyboardMarkup(keyboard),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
            return

        labels = {
            "qr": "⬛ QR Code Blocker is not implemented yet.",
            "night": "🌙 Night Mode selected.",
            "day": "☀️ Class Mode selected.",
            "mute": "📢 Emergency Mute selected.",
            "warnings": "⚠️ Warnings selected.",
            "general": "⚙️ General settings selected.",
            "captcha": "🔒 Join Captcha is not implemented yet.",
        }
        await query.answer(labels.get(action, "Anti-Spam option selected."), show_alert=True)

    elif query.data.startswith("qr_settings:"):
        if not _settings_rbac_ok:
            await query.answer("🔒 Bot Owner only.", show_alert=True)
            return
        from app.handlers.antispam_controls import (
            _QR_PUNISHMENT_LABELS, cycle_qr_punishment, ensure_qr_punishment_column, get_qr_punishment,
        )
        await ensure_qr_punishment_column()
        qparts = (query.data or "").split(":")
        try:
            gid = int(qparts[1])
            qact = qparts[2] if len(qparts) > 2 else "open"
        except (ValueError, IndexError):
            await query.answer("Invalid QR setting.", show_alert=True)
            return
        if qact == "toggle":
            _cur_qr = bool(await get_antispam_enabled(gid, "qr"))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:qr", "QR Code Blocker", turning_on=(not _cur_qr)):
                return
            new_on = await toggle_antispam(gid, "qr")
            await query.answer(f"QR Code Blocker {'ON 🟢' if new_on else 'OFF 🔴'}")
        elif qact == "punish":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:qr", "QR Code Blocker"):
                return
            new_p = await cycle_qr_punishment(gid)
            await query.answer(f"QR Punishment: {_QR_PUNISHMENT_LABELS.get(new_p, new_p)}")
        q_on = await get_antispam_enabled(gid, "qr")
        q_pun = await get_qr_punishment(gid)
        q_pun_lbl = _QR_PUNISHMENT_LABELS.get(q_pun, q_pun.upper())
        q_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"{'🟢' if q_on else '⚪'} QR CODE BLOCKER", callback_data=f"qr_settings:{gid}:toggle"),
                InlineKeyboardButton(f"⚖️ QR PUNISHMENT: {q_pun_lbl}", callback_data=f"qr_settings:{gid}:punish"),
            ],
            [
                InlineKeyboardButton("◀️ BACK", callback_data=f"settings_antispam:{gid}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{gid}"),
            ],
        ])
        await query.edit_message_text(
            "⬛ <b>QR Code Blocker</b>\n"
            "<i>Anti-Spam › QR Code Blocker</i>\n"
            "━━━━━━━━━━━━━━━━━━━━",
            reply_markup=q_kb,
            parse_mode="HTML",
        )
        return

    elif query.data.startswith("bw_settings:"):
        if not _settings_rbac_ok:
            await query.answer("🔒 Bot Owner only.", show_alert=True)
            return
        # ELISHA_BW_AI_BTN_V82: Manual + Smart AI Detect toggle inside Anti-Spam › Banned Words
        from app.handlers.antispam_controls import (
            _BW_PUNISHMENT_LABELS, _format_bw_duration, cycle_bw_mute_duration,
            cycle_bw_punishment, ensure_bw_settings_columns, get_bw_ai_detect,
            get_bw_mute_duration, get_bw_punishment, toggle_bw_ai_detect,
        )
        await ensure_bw_settings_columns()
        bparts = (query.data or "").split(":")
        try:
            gid = int(bparts[1])
            bact = bparts[2] if len(bparts) > 2 else "open"
        except (ValueError, IndexError):
            await query.answer("Invalid Banned Words setting.", show_alert=True)
            return
        if bact == "toggle":
            _cur_bw = bool(await get_antispam_enabled(gid, "words"))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:words", "Profanity Filter", turning_on=(not _cur_bw)):
                return
            new_on = await toggle_antispam(gid, "words")
            await query.answer(f"Profanity Filter {'ON 🟢' if new_on else 'OFF 🔴'}")
        elif bact == "ai":
            _cur_ai = bool(await get_bw_ai_detect(gid))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:bw_ai", "AI Profanity Detect", turning_on=(not _cur_ai)):
                return
            new_ai = await toggle_bw_ai_detect(gid)
            await query.answer(f"🤖 AI Profanity Detect {'ON 🟢' if new_ai else 'OFF 🔴'}")
        elif bact == "punish":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:words", "Profanity Filter"):
                return
            new_p = await cycle_bw_punishment(gid)
            await query.answer(f"Foul Punishment: {_BW_PUNISHMENT_LABELS.get(new_p, new_p)}")
        elif bact == "dur":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:words", "Profanity Filter"):
                return
            new_d = await cycle_bw_mute_duration(gid)
            await query.answer(f"Mute Duration: {_format_bw_duration(new_d)}")
        b_on = await get_antispam_enabled(gid, "words")
        b_ai = await get_bw_ai_detect(gid)
        b_pun = _BW_PUNISHMENT_LABELS.get(await get_bw_punishment(gid), "🔇 MUTE")
        b_dur = _format_bw_duration(await get_bw_mute_duration(gid))
        b_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"{'🟢' if b_on else '⚪'} PROFANITY FILTER", callback_data=f"bw_settings:{gid}:toggle"),
            ],
            [
                InlineKeyboardButton(f"🤖 AI DETECT: {'🟢 ON' if b_ai else '🔴 OFF'}", callback_data=f"bw_settings:{gid}:ai"),
            ],
            [
                InlineKeyboardButton(f"⚖️ FOUL PUNISHMENT: {b_pun}", callback_data=f"bw_settings:{gid}:punish"),
            ],
            [
                InlineKeyboardButton(f"⏱️ MUTE DURATION: {b_dur}", callback_data=f"bw_settings:{gid}:dur"),
            ],
            [
                InlineKeyboardButton("◀️ BACK", callback_data=f"settings_antispam:{gid}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{gid}"),
            ],
        ])
        await query.edit_message_text(
            "🚫 <b>Banned Words</b>\n"
            "<i>Anti-Spam › Banned Words</i>\n"
            "━━━━━━━━━━━━━━━━━━━━",
            reply_markup=b_kb,
            parse_mode="HTML",
        )
        return

    elif query.data.startswith("flood_settings:"):
        if not _settings_rbac_ok:
            await query.answer("🔒 Bot Owner only.", show_alert=True)
            return
        from app.handlers.antispam_controls import (
            _FL_PUNISHMENT_LABELS, cycle_fl_link_punishment, ensure_flood_link_columns,
            get_fl_link_punishment, get_flood_limit,
        )
        await ensure_flood_link_columns()
        fparts = (query.data or "").split(":")
        try:
            gid = int(fparts[1])
            fact = fparts[2] if len(fparts) > 2 else "open"
        except (ValueError, IndexError):
            await query.answer("Invalid Flood setting.", show_alert=True)
            return
        if fact == "toggle":
            _cur_fl = bool(await get_antispam_enabled(gid, "flood"))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:flood", "Flood Protection", turning_on=(not _cur_fl)):
                return
            new_on = await toggle_antispam(gid, "flood")
            await query.answer(f"Flood Protection {'ON 🟢' if new_on else 'OFF 🔴'}")
        elif fact == "punish":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:flood", "Flood Protection"):
                return
            new_p = await cycle_fl_link_punishment(gid, "flood")
            await query.answer(f"Flood Punishment: {_FL_PUNISHMENT_LABELS.get(new_p, new_p)}")
        elif fact == "limit":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:flood", "Flood Protection"):
                return
            context.user_data["fl_limit_pending"] = {"group_id": gid}
            context.user_data["fl_setlimit_chat_id"] = gid
            await query.message.reply_text(
                "🔢 <b>Flood Message Limit</b>\n\n"
                "Send how many rapid messages trigger flood action (2–100), or use <code>/setfloodlimit &lt;number&gt;</code>.",
                parse_mode="HTML",
                reply_markup=ForceReply(selective=True),
            )
            return
        f_on = await get_antispam_enabled(gid, "flood")
        f_lim = await get_flood_limit(gid)
        f_pun = _FL_PUNISHMENT_LABELS.get(await get_fl_link_punishment(gid, "flood"), "🔇 MUTE")
        f_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"{'🟢' if f_on else '⚪'} FLOOD PROTECTION", callback_data=f"flood_settings:{gid}:toggle"),
                InlineKeyboardButton(f"🔢 FLOOD MESSAGE LIMIT ({f_lim})", callback_data=f"flood_settings:{gid}:limit"),
            ],
            [
                InlineKeyboardButton(f"⚖️ FLOOD PUNISHMENT: {f_pun}", callback_data=f"flood_settings:{gid}:punish"),
            ],
            [
                InlineKeyboardButton("◀️ BACK", callback_data=f"settings_antispam:{gid}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{gid}"),
            ],
        ])
        await query.edit_message_text(
            "🌊 <b>Flood Protection</b>\n"
            "<i>Anti-Spam › Flood Protection</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/setfloodlimit</b> — Sets how many rapid messages trigger flood action.",
            reply_markup=f_kb,
            parse_mode="HTML",
        )
        return

    elif query.data.startswith("link_settings:"):
        if not _settings_rbac_ok:
            await query.answer("🔒 Bot Owner only.", show_alert=True)
            return
        from app.handlers.antispam_controls import (
            _FL_PUNISHMENT_LABELS, cycle_fl_link_punishment, ensure_flood_link_columns,
            get_fl_link_punishment,
        )
        await ensure_flood_link_columns()
        lparts = (query.data or "").split(":")
        try:
            gid = int(lparts[1])
            lact = lparts[2] if len(lparts) > 2 else "open"
        except (ValueError, IndexError):
            await query.answer("Invalid Link setting.", show_alert=True)
            return
        if lact == "toggle":
            _cur_lk = bool(await get_antispam_enabled(gid, "links"))
            if not await _rbac_enforce_toggle(context.bot, query, gid, "antispam:links", "Link Restrictions", turning_on=(not _cur_lk)):
                return
            new_on = await toggle_antispam(gid, "links")
            await query.answer(f"Link Restrictions {'ON 🟢' if new_on else 'OFF 🔴'}")
        elif lact == "punish":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:links", "Link Restrictions"):
                return
            new_p = await cycle_fl_link_punishment(gid, "link")
            await query.answer(f"Link Punishment: {_FL_PUNISHMENT_LABELS.get(new_p, new_p)}")
        elif lact == "scam":
            if not await _rbac_enforce_parent(context.bot, query, gid, "antispam:links", "Link Restrictions"):
                return
            new_p = await cycle_fl_link_punishment(gid, "scam_link")
            await query.answer(f"Scam Link Punishment: {_FL_PUNISHMENT_LABELS.get(new_p, new_p)}")
        l_on = await get_antispam_enabled(gid, "links")
        l_pun = _FL_PUNISHMENT_LABELS.get(await get_fl_link_punishment(gid, "link"), "🔇 MUTE")
        s_pun = _FL_PUNISHMENT_LABELS.get(await get_fl_link_punishment(gid, "scam_link"), "🔇 MUTE")
        # ELISHA_LINK_TYPES_V100
        from app.services.link_type_rules import count_allowed as _ltr_count_v100
        _lt_allow, _lt_ban = _ltr_count_v100(gid, "chat")
        l_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"{'🟢' if l_on else '⚪'} LINK RESTRICTIONS", callback_data=f"link_settings:{gid}:toggle"),
            ],
            [
                InlineKeyboardButton(f"🎛 LINK TYPES (Allow/Ban) · {_lt_allow} Allowed", callback_data=f"ltr:open:chat:{gid}"),
            ],
            [
                InlineKeyboardButton(f"⚖️ LINK PUNISHMENT: {l_pun}", callback_data=f"link_settings:{gid}:punish"),
            ],
            [
                InlineKeyboardButton(f"⚖️ SCAM LINK PUNISHMENT: {s_pun}", callback_data=f"link_settings:{gid}:scam"),
            ],
            [
                InlineKeyboardButton("◀️ BACK", callback_data=f"settings_antispam:{gid}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{gid}"),
            ],
        ])
        await query.edit_message_text(
            "🔗 <b>Link Restrictions</b>\n"
            "<i>Anti-Spam › Link Restrictions</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Allowed types: <b>{_lt_allow}</b> · Banned types: <b>{_lt_ban}</b>\n"
            "<i>Tap Link Types to allow/ban YouTube, Telegram, Facebook, Website &amp; more.</i>",
            reply_markup=l_kb,
            parse_mode="HTML",
        )
        return

    elif query.data.startswith("sticker_delete:"):
        if not _settings_rbac_ok:
            await query.answer("🔒 Bot Owner only.", show_alert=True)
            return

        parts = (query.data or "").split(":")
        try:
            group_id = int(parts[1])
            action = parts[2]
        except (ValueError, IndexError):
            await query.answer("Invalid Sticker Delete setting.", show_alert=True)
            return

        if action == "group":
            registered_topics = await get_saved_topics(group_id)
            if not registered_topics:
                await query.answer(
                    'First run /stickermute inside the target Forum Topics.',
                    show_alert=True,
                )
                return
            topic_states = [
                await get_topic_sticker_enabled(group_id, thread_id)
                for thread_id, _title in registered_topics
            ]
            target = not all(topic_states)
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "sticker_delete:group", "Sticker Delete Mode", turning_on=target):
                return
            for thread_id, _title in registered_topics:
                await set_topic_sticker_enabled(group_id, thread_id, target)
            await query.answer(
                f"All registered topics {'ON' if target else 'OFF'}."
            )
        elif action == "emoji":
            emoji_enabled = await get_group_emoji_state(group_id)
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "sticker_delete:emoji", "Emoji-only Delete", turning_on=(not emoji_enabled)):
                return
            await set_group_emoji_state(group_id, not emoji_enabled)
            await query.answer(
                f"Emoji-only deletion {'ON' if not emoji_enabled else 'OFF'}."
            )
        elif action == "admins":
            _group_enabled, admins_exempt = await get_group_sticker_state(group_id)
            if not await _rbac_enforce_parent(context.bot, query, group_id, "sticker_delete:group", "Sticker Delete Mode"):
                return
            await set_group_sticker_state(
                group_id, admins_exempt=not admins_exempt
            )
            await query.answer(
                f"Except Admin {'ON' if not admins_exempt else 'OFF'}."
            )
        elif action == "select":
            try:
                thread_id = int(parts[3])
            except (ValueError, IndexError):
                await query.answer("Invalid topic.", show_alert=True)
                return
            current = await get_topic_sticker_enabled(group_id, thread_id)
            target = not current
            if not await _rbac_enforce_toggle(context.bot, query, group_id, f"sticker_delete:topic:{thread_id}", f"Topic #{thread_id} Sticker Delete", turning_on=target):
                return
            await set_topic_sticker_enabled(group_id, thread_id, target)
            await query.answer(
                f"Topic {'ON' if target else 'OFF'}."
            )

        _group_enabled, admins_exempt = await get_group_sticker_state(group_id)
        emoji_enabled = await get_group_emoji_state(group_id)
        topics = await get_saved_topics(group_id)
        topic_states = [
            await get_topic_sticker_enabled(group_id, thread_id)
            for thread_id, _title in topics
        ]
        all_registered_on = bool(topics) and all(topic_states)
        group_enabled = all_registered_on

        keyboard = [
            [
                InlineKeyboardButton(
                    f"🌐 All Registered Topics · {'🟢 ON' if group_enabled else '🔴 OFF'}",
                    callback_data=f"sticker_delete:{group_id}:group",
                )
            ],
            [
                InlineKeyboardButton(
                    f"👮 Except Admin · {'🟢 ON' if admins_exempt else '🔴 OFF'}",
                    callback_data=f"sticker_delete:{group_id}:admins",
                )
            ],
            [
                InlineKeyboardButton(
                    f"😂 Emoji-only Delete · {'🟢 ON' if emoji_enabled else '🔴 OFF'}",
                    callback_data=f"sticker_delete:{group_id}:emoji",
                )
            ],
        ]

        for thread_id, topic_name in topics:
            is_on = await get_topic_sticker_enabled(group_id, thread_id)
            display_name = html_escape(topic_name)
            keyboard.append([
                InlineKeyboardButton(
                    f"{display_name} · #{thread_id} · {'🟢 ON' if is_on else '🔴 OFF'}",
                    callback_data=f"sticker_delete:{group_id}:select:{thread_id}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back to Anti-Spam",
                callback_data=f"settings_antispam:{group_id}",
            )
        ])

        await query.edit_message_text(
            "🧩 <b>Sticker Delete Mode</b>\n\n"
            "<i>Sticker deletion and emoji-only text deletion have separate toggles. "
            "Normal text containing emojis is not deleted.</i>\n\n"
            f"🌐 <b>All Registered Topics:</b> {'ON' if group_enabled else 'OFF'}\n"
            f"👮 <b>Except Admin:</b> {'ON' if admins_exempt else 'OFF'}\n"
            f"😂 <b>Emoji-only Delete:</b> {'ON' if emoji_enabled else 'OFF'}\n\n"
            'Only topics where /stickermute has been configured appear here. '
            'Optional label: /stickermute Biology.\n'
            "Tap a topic button to toggle its status immediately.\n\n"
            "🛡️ Group Creator and Bot Owner are always exempt.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return

    elif query.data.startswith("settings_utility:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "📜 Rules · ×2",
                    callback_data=f"utility_action:{group_id}:rules",
                ),
                InlineKeyboardButton(
                    "👤 Member Actions · ×3",
                    callback_data=f"utility_action:{group_id}:members",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📝 Notes · ×3",
                    callback_data=f"utility_action:{group_id}:notes",
                ),
                InlineKeyboardButton(
                    "⚙️ /settings",
                    callback_data=f"utility_action:{group_id}:settings",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📌 /pin",
                    callback_data=f"utility_action:{group_id}:pin",
                ),
                InlineKeyboardButton(
                    "📌 /unpin",
                    callback_data=f"utility_action:{group_id}:unpin",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "⚙️ <b>Settings &amp; Utility</b>\n\n"
            "<i>Rules, notes, pins, and other everyday "
            "group admin tools.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/settings</b> — Shows the group's full "
            "settings overview.\n"
            "▸ <b>/pin</b> — Pins a message (reply to it).\n"
            "▸ <b>/unpin</b> — Unpins a message.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("utility_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        labels = {
            "rules": "📜 Rules section selected.",
            "members": "👤 Member Actions selected.",
            "notes": "📝 Notes section selected.",
            "settings": "⚙️ Use /settings in the group.",
            "pin": "📌 Reply to a message and use /pin.",
            "unpin": "📌 Use /unpin in the group.",
        }

        await query.answer(
            labels.get(action, "Utility option selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_broadcast:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "🔔 Daily Auto-Tag · off",
                    callback_data=f"broadcast_action:{group_id}:autotag",
                ),
                InlineKeyboardButton(
                    "🗓️ Scheduled Tags · ×1",
                    callback_data=f"broadcast_action:{group_id}:scheduled",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📌 Daily Recurring Message · 1/1 on",
                    callback_data=f"broadcast_action:{group_id}:recurring",
                )
            ],
            [
                InlineKeyboardButton(
                    "📣 /announce",
                    callback_data=f"broadcast_action:{group_id}:announce",
                ),
                InlineKeyboardButton(
                    "📦 /announcepoll",
                    callback_data=f"broadcast_action:{group_id}:announcepoll",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⏰ /schedulepoll",
                    callback_data=f"broadcast_action:{group_id}:schedulepoll",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "📢 <b>Tagging &amp; Broadcast</b>\n\n"
            "<i>Broadcasting messages and tagging members "
            "from DM.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/announce</b> — Rewrites your message in "
            "Annie's own voice and posts it to the group's "
            "configured Announcements topic.\n\n"
            "▸ <b>/announcepoll</b> — Turns a loose request "
            "into a real poll posted to the Announcements topic.\n\n"
            "▸ <b>/schedulepoll</b> — Schedules a poll to be "
            "generated and posted into this group later.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("broadcast_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        labels = {
            "autotag": "🔔 Daily Auto-Tag selected.",
            "scheduled": "🗓️ Scheduled Tags selected.",
            "recurring": "📌 Daily Recurring Message selected.",
            "announce": "📣 Use /announce in the group.",
            "announcepoll": "📦 Use /announcepoll in the group.",
            "schedulepoll": "⏰ Use /schedulepoll in the group.",
        }

        await query.answer(
            labels.get(action, "Broadcast option selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_moderation:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "⛔ Ban & Kick · ×3",
                    callback_data=f"settings_ban:{group_id}",
                ),
                InlineKeyboardButton(
                    "🔇 Mute · ×3",
                    callback_data=f"settings_mute:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⚠️ Warnings · ×3",
                    callback_data=f"settings_warnings:{group_id}",
                ),
                InlineKeyboardButton(
                    "🧹 Bulk Clear · ×2",
                    callback_data=f"moderation_action:{group_id}:purge",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🚩 /report",
                    callback_data=f"moderation_action:{group_id}:report",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            "🔨 <b>Moderation</b>\n\n"
            "<i>Bans, mutes, warnings, and message cleanup.</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <b>WARNINGS</b>\n"
            "▸ <b>/warn</b> — Reply to a member's message to issue "
            "a formal warning.\n\n"
            "▸ <b>/unwarn</b> — Clear all warnings for that member "
            "in this group.\n\n"
            "▸ <b>/warns</b> — Check the member's current warning "
            "count.\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/report</b> — Reply to a message to flag it "
            "to admins.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("moderation_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        group_id_str = parts[1] if len(parts) > 1 else "0"
        action = parts[2] if len(parts) > 2 else ""

        if action in ("purge", "clear"):
            await query.answer()
            clear_kb = [
                [
                    InlineKeyboardButton(
                        "🧹 /CLEAR",
                        callback_data=f"moderation_action:{group_id_str}:clear_info",
                    ),
                    InlineKeyboardButton(
                        "🗑 /DELETE (1D–3D)",
                        callback_data=f"moderation_action:{group_id_str}:delete_info",
                    ),
                ],
                [
                    InlineKeyboardButton(
                        "⬅️ BACK",
                        callback_data=f"settings_moderation:{group_id_str}",
                    ),
                    InlineKeyboardButton(
                        "🏠 DASHBOARD",
                        callback_data=f"settings_group:{group_id_str}",
                    ),
                ],
            ]
            await query.edit_message_text(
                "🧹 <b>Bulk Clear</b>\n"
                "<i>Moderation › Bulk Clear</i>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                "▸ <b>/clear</b> — Bulk-deletes recent human messages. "
                "Reply to the start message, then send <b>/clear</b> to delete "
                "everything up to and including this command (works in groups &amp; forum topics).\n\n"
                "▸ <b>/delete 1d | 2d | 3d</b> — Deletes your own indexed human messages "
                "from the last 1, 2, or 3 days. Group-only.",
                reply_markup=InlineKeyboardMarkup(clear_kb),
                parse_mode="HTML",
            )
            return

        if action == "clear_info":
            await query.answer(
                "Reply to the oldest message in the group/topic and send /clear to delete everything up to /clear.",
                show_alert=True,
            )
            return

        if action == "delete_info":
            await query.answer(
                "Send /delete 1d, /delete 2d, or /delete 3d in the group to delete your own indexed messages.",
                show_alert=True,
            )
            return
        if action in ("report", "report_toggle"):
            from app.handlers.report_handler import is_report_enabled, set_report_enabled
            try:
                gid_int = int(group_id_str)
            except ValueError:
                gid_int = 0

            if action == "report_toggle" and gid_int:
                cur = await is_report_enabled(gid_int)
                new_state = await set_report_enabled(gid_int, not cur)
                await query.answer(f"/report is now {'ON' if new_state else 'OFF'}.")
            else:
                new_state = await is_report_enabled(gid_int) if gid_int else True
                await query.answer()

            st_badge = "🟢 ON" if new_state else "⚪ OFF"
            toggle_label = "🔴 Turn OFF /report" if new_state else "🟢 Turn ON /report"
            rep_kb = [
                [
                    InlineKeyboardButton(
                        toggle_label,
                        callback_data=f"moderation_action:{group_id_str}:report_toggle",
                    )
                ],
                [
                    InlineKeyboardButton("⬅️ Back to Moderation", callback_data=f"settings_moderation:{group_id_str}"),
                    InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{group_id_str}"),
                ],
            ]
            await query.edit_message_text(
                "🚩 <b>/report — Admin Need Help Alerts</b>\n\n"
                f"Status: <b>{st_badge}</b>\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "▸ Members can reply to any message with <b>/report</b> (or type <b>/report reason</b>).\n\n"
                "▸ Group admins &amp; owner immediately receive a DM alert with a direct message link, "
                "<b>I'll Handle This</b>, and <b>Dismiss</b> buttons.\n"
                "━━━━━━━━━━━━━━━━━━",
                reply_markup=InlineKeyboardMarkup(rep_kb),
                parse_mode="HTML",
            )
            return

        labels = {
            "ban": "⛔ Ban & Kick selected.",
            "mute": "🔇 Mute selected.",
            "warnings": "⚠️ Warnings selected.",
            "report": "🚩 Reply to a message and use /report.",
        }

        await query.answer(
            labels.get(action, "Moderation option selected."),
            show_alert=True,
        )

    elif query.data.startswith("settings_mute:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "🔇 /mute",
                    callback_data="group_mute_select",
                ),
                InlineKeyboardButton(
                    "🔊 /unmute",
                    callback_data="group_unmute_select",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🔊 Unmute everyone",
                    callback_data=f"mute_action:{group_id}:all",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_moderation:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        await query.edit_message_text(
            "🔇 <b>Mute</b>\n\n"
            "<i>Moderation › Mute</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/mute</b> — Mutes a user. Reply/user_id "
            "in-group, or DM me for a group+member picker.\n\n"
            "▸ <b>/unmute</b> — Reverses a mute. Reply/user_id "
            "in-group, or DM me for a group+member picker.\n\n"
            "▸ <b>/unmuteall</b> — Unmutes everyone muted via "
            "/mute, warning auto-mute, or “annie mute him”. "
            "Doesn't touch captcha, /kill or /nope game mutes.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("mute_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        if action == "all":
            await query.answer(
                "🔊 Use /unmuteall in the selected group.",
                show_alert=True,
            )
        else:
            await query.answer(
                "Mute option selected.",
                show_alert=True,
            )

    elif query.data.startswith("settings_ban:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "⛔ /ban",
                    callback_data=f"ban_action:{group_id}:ban",
                ),
                InlineKeyboardButton(
                    "✅ /unban",
                    callback_data=f"ban_action:{group_id}:unban",
                ),
            ],
            [
                InlineKeyboardButton(
                    "👢 /kick",
                    callback_data=f"ban_action:{group_id}:kick",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_moderation:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        await query.edit_message_text(
            "⛔ <b>Ban &amp; Kick</b>\n\n"
            "<i>Moderation › Ban &amp; Kick</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/ban</b> — Bans a user. Reply to a message "
            "or provide the user ID in the group.\n\n"
            "▸ <b>/unban</b> — Reverses a ban. Reply to a "
            "message or provide the user ID in the group.\n\n"
            "▸ <b>/kick</b> — Removes a user. They can rejoin "
            "the group later.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("ban_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        messages = {
            "ban": "⛔ Reply to the user's message and send /ban.",
            "unban": "✅ Reply to the user's message and send /unban.",
            "kick": "👢 Reply to the user's message and send /kick.",
        }

        await query.answer(
            messages.get(action, "Select a valid moderation action."),
            show_alert=True,
        )

    elif query.data.startswith("settings_warnings:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    "⚠️ /warn",
                    callback_data=f"warnings_action:{group_id}:warn",
                ),
                InlineKeyboardButton(
                    "↩️ /unwarn",
                    callback_data=f"warnings_action:{group_id}:unwarn",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📋 /warns",
                    callback_data=f"warnings_action:{group_id}:warns",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_moderation:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        await query.edit_message_text(
            "⚠️ <b>Warnings</b>\n\n"
            "<i>Moderation › Warnings</i>\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "▸ <b>/warn</b> — Issues a formal warning. "
            "Hitting the limit auto-escalates.\n\n"
            "▸ <b>/unwarn</b> — Removes one warning from a user.\n\n"
            "▸ <b>/warns</b> — Shows a user's current warning count.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("warnings_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        action = parts[2] if len(parts) > 2 else ""

        messages = {
            "warn": "⚠️ Reply to the user's message and send /warn.",
            "unwarn": "↩️ Reply to the user's message and send /unwarn.",
            "warns": "📋 Reply to the user's message and send /warns.",
        }

        await query.answer()

    elif query.data.startswith("settings_emergency_mute:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        has_topics, enabled, admins_exempt = (
            await get_group_emergency_state(group_id)
        )

        emergency_label = (
            "🟢 Emergency Mute · ON"
            if enabled
            else "⚪ Emergency Mute · OFF"
        )

        admins_label = (
            "🟢 Admins Exempt · ON"
            if admins_exempt
            else "⚪ Admins Exempt · OFF"
        )

        keyboard = [
            [
                InlineKeyboardButton(
                    emergency_label,
                    callback_data=f"emergency_mute_action:{group_id}:toggle",
                )
            ],
            [
                InlineKeyboardButton(
                    admins_label,
                    callback_data=f"emergency_mute_action:{group_id}:admins",
                )
            ],
            [
                InlineKeyboardButton(
                    (
                        "🔴 TOTAL SILENCE · ON"
                        if await get_total_silence_state(group_id)
                        else "⚪ TOTAL SILENCE · OFF"
                    ),
                    callback_data=f"total_silence_action:{group_id}:toggle",
                )
            ],
            [
                InlineKeyboardButton("⚡ Silence Buttons", callback_data=f"ebtn:open:total_silence_on:{group_id}"),
                InlineKeyboardButton("⚡ Emergency Buttons", callback_data=f"ebtn:open:emergency_mute_on:{group_id}"),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_antispam:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        exempt_ids = await get_exempt_topic_ids(group_id)
        topic_status = (
            f"✅ Applies to all forum topics &amp; General by default.\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>"
        )

        await query.edit_message_text(
            "🔇 <b>Emergency Mute</b>\n\n"
            "<i>Anti-Spam › Emergency Mute</i>\n\n"
            f"{topic_status}\n"
            "🤫 TOTAL SILENCE applies across every topic.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("emergency_mute_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)

        try:
            group_id = int(parts[1])
        except (ValueError, IndexError):
            await query.answer(
                "Invalid group.",
                show_alert=True,
            )
            return

        action = parts[2] if len(parts) > 2 else ""

        has_topics, enabled, admins_exempt = (
            await get_group_emergency_state(group_id)
        )

        if action == "toggle":
            new_enabled = not enabled
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "emergency_mute", "Emergency Mute", turning_on=new_enabled):
                return

            await set_group_emergency_mute(
                group_id,
                enabled=new_enabled,
            )

            await refresh_topic_mute_cache()
            if new_enabled:
                await refresh_admin_status_cache(context.bot, group_id)

            actor = query.from_user
            actor_name = html.escape(actor.full_name)
            actor_mention = (
                f'<a href="tg://user?id={actor.id}">{actor_name}</a>'
            )

            if new_enabled:
                header = (
                    "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
                    "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
                    "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
                    "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
                )
                quote_text = (
                    "Silence has fallen — study mode activated, "
                    "not a peep till it's over! 🤫✨"
                )
            else:
                header = (
                    "｡ ❁ ˚ ✧ ˚ ❁ ｡\n"
                    "🔊 𝓒𝓱𝓪𝓽'𝓼 𝓞𝓹𝓮𝓷 🔊\n"
                    "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
                    "｡ ❁ ˚ ✧ ˚ ❁ ｡\n\n"
                )
                quote_text = "🚀 the group is free to speak again~"

            announcement = (
                header
                + f"<blockquote>{quote_text}</blockquote>\n\n"
                + f"<blockquote>by {actor_mention}</blockquote>\n\n"
                + "<blockquote>— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨</blockquote>"
            )

            try:
                _em_slot = "emergency_mute_on" if new_enabled else "emergency_mute_off"
                _em_kb = None
                try:
                    from app.services.easy_buttons_pro import build_easy_buttons_markup, get_slot_custom_text
                    announcement = get_slot_custom_text(
                        _em_slot,
                        chat_id=group_id,
                        default_text=announcement,
                        vars_map={"actor": actor_mention},
                    )
                    _em_kb = build_easy_buttons_markup(_em_slot, chat_id=group_id, is_group=True)
                except Exception:
                    _em_kb = None
                _em_sent = await context.bot.send_message(
                    chat_id=group_id,
                    text=announcement,
                    parse_mode="HTML",
                    reply_markup=_em_kb,
                )
                try:
                    from app.services.easy_buttons_pro import capture_live_group_card
                    capture_live_group_card(_em_slot, chat_id=group_id, text=announcement, sent_message=_em_sent, reply_markup=_em_kb)
                except Exception:
                    pass
            except Exception as exc:
                print(
                    f"⚠️ Emergency Mute announcement failed "
                    f"for chat {group_id}: {exc}"
                )

            await query.answer(
                "🔇 Emergency Mute updated.",
                show_alert=False,
            )

        elif action == "admins":
            if not await _rbac_enforce_parent(context.bot, query, group_id, "emergency_mute", "Emergency Mute"):
                return
            new_admins_exempt = not admins_exempt

            await set_group_emergency_mute(
                group_id,
                admins_exempt=new_admins_exempt,
            )
            await refresh_topic_mute_cache()
            if enabled:
                await refresh_admin_status_cache(context.bot, group_id)

            await query.answer(
                (
                    "👮 Admin exemption enabled."
                    if new_admins_exempt
                    else "👮 Admin exemption disabled."
                ),
                show_alert=True,
            )

        else:
            await query.answer(
                "Invalid Emergency Mute option.",
                show_alert=True,
            )

        has_topics, enabled, admins_exempt = (
            await get_group_emergency_state(group_id)
        )

        emergency_label = (
            "🟢 Emergency Mute · ON"
            if enabled
            else "⚪ Emergency Mute · OFF"
        )

        admins_label = (
            "🟢 Admins Exempt · ON"
            if admins_exempt
            else "⚪ Admins Exempt · OFF"
        )

        keyboard = [
            [
                InlineKeyboardButton(
                    emergency_label,
                    callback_data=f"emergency_mute_action:{group_id}:toggle",
                )
            ],
            [
                InlineKeyboardButton(
                    admins_label,
                    callback_data=f"emergency_mute_action:{group_id}:admins",
                )
            ],
            [
                InlineKeyboardButton(
                    (
                        "🔴 TOTAL SILENCE · ON"
                        if await get_total_silence_state(group_id)
                        else "⚪ TOTAL SILENCE · OFF"
                    ),
                    callback_data=f"total_silence_action:{group_id}:toggle",
                )
            ],
            [
                InlineKeyboardButton("⚡ Silence Buttons", callback_data=f"ebtn:open:total_silence_on:{group_id}"),
                InlineKeyboardButton("⚡ Emergency Buttons", callback_data=f"ebtn:open:emergency_mute_on:{group_id}"),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_antispam:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        exempt_ids = await get_exempt_topic_ids(group_id)
        await query.edit_message_text(
            "🔇 <b>Emergency Mute</b>\n\n"
            "<i>Anti-Spam › Emergency Mute</i>\n\n"
            "✅ Applies to all forum topics &amp; General by default.\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>\n"
            "🤫 TOTAL SILENCE applies across every topic.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("total_silence_action:"):
        if not _settings_rbac_ok:
            await query.answer("Owner only.", show_alert=True)
            return

        parts = query.data.split(":", 2)
        try:
            group_id = int(parts[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        action = parts[2] if len(parts) > 2 else ""
        if action != "toggle":
            await query.answer("Invalid Total Silence option.", show_alert=True)
            return

        old_enabled = await get_total_silence_state(group_id)
        new_enabled = not old_enabled
        if not await _rbac_enforce_toggle(context.bot, query, group_id, "total_silence", "Total Silence", turning_on=new_enabled):
            return
        await set_total_silence_state(group_id, new_enabled)

        try:
            from app.handlers.total_silence import refresh_total_silence_cache
            await refresh_total_silence_cache(context.bot)
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "Total Silence cache refresh failed for chat %s", group_id
            )

        # Replace the previous Total Silence announcement, if one is tracked.
        import json
        import logging
        from pathlib import Path

        logger = logging.getLogger(__name__)
        state_file = Path(__file__).resolve().parents[2] / "total_silence_announcement_ids.json"

        try:
            saved_ids = json.loads(state_file.read_text(encoding="utf-8"))
            if not isinstance(saved_ids, dict):
                saved_ids = {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            saved_ids = {}

        old_message_id = saved_ids.get(str(group_id))
        if old_message_id is not None:
            try:
                await context.bot.delete_message(
                    chat_id=group_id,
                    message_id=int(old_message_id),
                )
            except Exception as exc:
                # Continue even if the previous message was already deleted.
                logger.info(
                    "Previous Total Silence announcement could not be deleted "
                    "for chat %s: %s",
                    group_id, exc,
                )

        if new_enabled:
            announcement = (
                "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
                "🤐 <b>TOTAL SILENCE</b> 🤐\n"
                "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ 𝓣𝓱𝓮 𝓬𝓱𝓪𝓽 𝓲𝓼 𝓷𝓸𝔀 𝓼𝓲𝓵𝓮𝓷𝓽. ❞</blockquote>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                "📍 <b>𝑺𝒄𝒐𝒑𝒆</b>\n"
                "Applies across every topic.\n\n"
                "🧹 <b>𝑴𝒐𝒅𝒆𝒓𝒂𝒕𝒊𝒐𝒏</b>\n"
                "Messages from non-exempt members\n"
                "will be removed.\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ 𝑳𝒆𝒕 𝒕𝒉𝒆 𝒔𝒊𝒍𝒆𝒏𝒄𝒆 𝒃𝒆𝒈𝒊𝒏. ✨ ❞</blockquote>\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )
        else:
            announcement = (
                "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
                "🔊 <b>CHAT REOPENED</b> 🔊\n"
                "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴄʜᴀᴛ ʀᴇꜱᴛᴏʀᴇᴅ\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ 𝓣𝓱𝓮 𝓼𝓲𝓵𝓮𝓷𝓬𝓮 𝓲𝓼 𝓸𝓿𝓮𝓻. ❞</blockquote>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                "💬 <b>𝑪𝒉𝒂𝒕 𝑹𝒆𝒔𝒕𝒐𝒓𝒆𝒅</b>\n"
                "Everyone can chat again!\n\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>❝ 𝓛𝓮𝓽 𝓽𝓱𝓮 𝓬𝓸𝓷𝓿𝓮𝓻𝓼𝓪𝓽𝓲𝓸𝓷𝓼 𝓫𝓮𝓰𝓲𝓷. ✨ ❞</blockquote>\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
            )

        try:
            _ts_slot = "total_silence_on" if new_enabled else "total_silence_off"
            _ts_kb = None
            try:
                from app.services.easy_buttons_pro import build_easy_buttons_markup, get_slot_custom_text
                announcement = get_slot_custom_text(
                    _ts_slot,
                    chat_id=group_id,
                    default_text=announcement,
                )
                _ts_kb = build_easy_buttons_markup(_ts_slot, chat_id=group_id, is_group=True)
            except Exception:
                _ts_kb = None
            sent_message = await context.bot.send_message(
                chat_id=group_id,
                text=announcement,
                parse_mode="HTML",
                reply_markup=_ts_kb,
            )
            try:
                from app.services.easy_buttons_pro import capture_live_group_card
                capture_live_group_card(_ts_slot, chat_id=group_id, text=announcement, sent_message=sent_message, reply_markup=_ts_kb)
            except Exception:
                pass
            # TOTAL_SILENCE_ON_AUTOPIN: pin only the ON announcement.
            if new_enabled:
                try:
                    await context.bot.pin_chat_message(
                        chat_id=group_id,
                        message_id=sent_message.message_id,
                        disable_notification=True,
                    )
                    logger.info(
                        "Total Silence ON announcement pinned in chat %s",
                        group_id,
                    )
                except Exception:
                    logger.exception(
                        "Total Silence ON announcement pin failed in chat %s",
                        group_id,
                    )

            saved_ids[str(group_id)] = sent_message.message_id
            temp_file = state_file.with_suffix(".tmp")
            temp_file.write_text(
                json.dumps(saved_ids, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temp_file.replace(state_file)
        except Exception:
            logger.exception(
                "Total Silence announcement failed for chat %s", group_id
            )

        await query.answer(
            "Total Silence enabled." if new_enabled
            else "Total Silence disabled."
        )

        has_topics, enabled, admins_exempt = (
            await get_group_emergency_state(group_id)
        )
        total_enabled = await get_total_silence_state(group_id)

        emergency_label = (
            "🟢 Emergency Mute · ON" if enabled
            else "⚪ Emergency Mute · OFF"
        )
        admins_label = (
            "🟢 Admins Exempt · ON" if admins_exempt
            else "⚪ Admins Exempt · OFF"
        )
        total_label = (
            "🔴 TOTAL SILENCE · ON" if total_enabled
            else "⚪ TOTAL SILENCE · OFF"
        )

        keyboard = [
            [InlineKeyboardButton(
                emergency_label,
                callback_data=f"emergency_mute_action:{group_id}:toggle",
            )],
            [InlineKeyboardButton(
                admins_label,
                callback_data=f"emergency_mute_action:{group_id}:admins",
            )],
            [InlineKeyboardButton(
                total_label,
                callback_data=f"total_silence_action:{group_id}:toggle",
            )],
            [
                InlineKeyboardButton("⚡ Silence Buttons", callback_data=f"ebtn:open:total_silence_on:{group_id}"),
                InlineKeyboardButton("⚡ Emergency Buttons", callback_data=f"ebtn:open:emergency_mute_on:{group_id}"),
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"settings_antispam:{group_id}",
                ),
                InlineKeyboardButton(
                    "🏠 Dashboard",
                    callback_data=f"settings_group:{group_id}",
                ),
            ],
        ]

        exempt_ids = await get_exempt_topic_ids(group_id)
        topic_status = (
            f"✅ Applies to all forum topics &amp; General by default.\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>"
        )

        await query.edit_message_text(
            "🔇 <b>Emergency Mute</b>\n\n"
            "<i>Anti-Spam › Emergency Mute</i>\n\n"
            f"{topic_status}\n"
            "🤫 TOTAL SILENCE applies across every topic.\n\n"
            "━━━━━━━━━━━━━━━━━━",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_daymode:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        cfg = await get_group_quiet_mode(group_id)
        start_minute = cfg["day_start_minute"]
        end_minute = cfg["day_end_minute"]
        is_on = cfg["day_enabled"]
        admins_exempt = cfg["day_admins_exempt"]

        keyboard = [
            [
                InlineKeyboardButton(
                    "🟢 CLASS MODE" if is_on else "⚪ CLASS MODE",
                    callback_data=f"daymode_detail:{group_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    (
                        "🟢 ADMINS EXEMPT (CLASS MODE)"
                        if admins_exempt
                        else "⚪ ADMINS EXEMPT (CLASS MODE)"
                    ),
                    callback_data=f"daymode_admins:{group_id}",
                )
            ],
            [
                InlineKeyboardButton("8 AM–5 PM", callback_data=f"daymode_action:{group_id}:8-17"),
                InlineKeyboardButton("9 AM–5 PM", callback_data=f"daymode_action:{group_id}:9-17"),
            ],
            [
                InlineKeyboardButton("9 AM–6 PM", callback_data=f"daymode_action:{group_id}:9-18"),
                InlineKeyboardButton("10 AM–7 PM", callback_data=f"daymode_action:{group_id}:10-19"),
            ],
            [
                InlineKeyboardButton("7 AM–3 PM", callback_data=f"daymode_action:{group_id}:7-15"),
            ],
            [
                InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"daymode_custom:{group_id}"),
            ],
            [
                InlineKeyboardButton("🔘 ON NOTIFICATION BUTTON", callback_data=f"daymode_btn:{group_id}:open"),
            ],
            [
                InlineKeyboardButton("📝 CUSTOM ON NOTIFICATION", callback_data=f"qnotif:{group_id}:day:open"),
            ],
            [
                InlineKeyboardButton("⚡ Easy Buttons (Day ON)", callback_data=f"ebtn:open:day_mode_on:{group_id}"),
                InlineKeyboardButton("⚡ Easy Buttons (Day OFF)", callback_data=f"ebtn:open:day_mode_off:{group_id}"),
            ],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"settings_antispam:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]

        exempt_ids = await get_exempt_topic_ids(group_id)
        await query.edit_message_text(
            "☀️ <b>Class Mode</b>\n"
            "<i>Anti-Spam › Class Mode</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"🕘 <b>Current hours:</b> {_format_quiet_minute(start_minute)} – {_format_quiet_minute(end_minute)}\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>\n"
            "<i>Tap a preset below to change it instantly, or Custom for anything else.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("daymode_detail:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        cfg = await get_group_quiet_mode(group_id)
        start_minute = cfg["day_start_minute"]
        end_minute = cfg["day_end_minute"]
        is_on = cfg["day_enabled"]
        status_text = "🟢 On" if is_on else "⚪ Off"
        toggle_label = "⚪ TURN OFF" if is_on else "🟢 TURN ON"
        toggle_action = "disable" if is_on else "enable"

        keyboard = [
            [
                InlineKeyboardButton(toggle_label, callback_data=f"daymode_action:{group_id}:{toggle_action}"),
                InlineKeyboardButton("✏️ EDIT SETTING", callback_data=f"daymode_edit:{group_id}"),
            ],
            [
                InlineKeyboardButton("◀️ BACK TO MODULE", callback_data=f"settings_daymode:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]

        await query.edit_message_text(
            "⚙️ <b>Class Mode</b>\n"
            "<i>The daytime quiet window used while live classes run (called Class Mode). Turns it on/off.</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Status: {status_text}\n"
            f"Current setting: <code>{_format_quiet_minute(start_minute)} - {_format_quiet_minute(end_minute)}</code>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("daymode_edit:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        keyboard = [
            [
                InlineKeyboardButton("8 AM–5 PM", callback_data=f"daymode_action:{group_id}:8-17"),
                InlineKeyboardButton("9 AM–5 PM", callback_data=f"daymode_action:{group_id}:9-17"),
            ],
            [
                InlineKeyboardButton("9 AM–6 PM", callback_data=f"daymode_action:{group_id}:9-18"),
                InlineKeyboardButton("10 AM–7 PM", callback_data=f"daymode_action:{group_id}:10-19"),
            ],
            [
                InlineKeyboardButton("7 AM–3 PM", callback_data=f"daymode_action:{group_id}:7-15"),
            ],
            [
                InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"daymode_custom:{group_id}"),
            ],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"daymode_detail:{group_id}"),
            ],
        ]

        await query.edit_message_text(
            "✏️ <b>Edit Class Mode setting</b>\n\n"
            "Choose a preset or select Custom time.\n"
            "<i>Presets are saved silently without spamming the group.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("daymode_admins:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        if not await _rbac_enforce_parent(context.bot, query, group_id, "class_mode", "Class Mode"):
            return
        cfg = await get_group_quiet_mode(group_id)
        new_val = not bool(cfg["day_admins_exempt"])
        cfg = await update_group_quiet_mode(group_id, day_admins_exempt=new_val)

        await query.answer(
            f"🛡️ Class Mode admin exemption {'ON' if new_val else 'OFF'}.",
            show_alert=False,
        )

        # Re-render Class Mode main panel immediately (no group notification)
        start_minute = cfg["day_start_minute"]
        end_minute = cfg["day_end_minute"]
        is_on = cfg["day_enabled"]
        keyboard = [
            [InlineKeyboardButton("🟢 CLASS MODE" if is_on else "⚪ CLASS MODE", callback_data=f"daymode_detail:{group_id}")],
            [InlineKeyboardButton("🟢 ADMINS EXEMPT (CLASS MODE)" if new_val else "⚪ ADMINS EXEMPT (CLASS MODE)", callback_data=f"daymode_admins:{group_id}")],
            [
                InlineKeyboardButton("8 AM–5 PM", callback_data=f"daymode_action:{group_id}:8-17"),
                InlineKeyboardButton("9 AM–5 PM", callback_data=f"daymode_action:{group_id}:9-17"),
            ],
            [
                InlineKeyboardButton("9 AM–6 PM", callback_data=f"daymode_action:{group_id}:9-18"),
                InlineKeyboardButton("10 AM–7 PM", callback_data=f"daymode_action:{group_id}:10-19"),
            ],
            [InlineKeyboardButton("7 AM–3 PM", callback_data=f"daymode_action:{group_id}:7-15")],
            [InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"daymode_custom:{group_id}")],
            [InlineKeyboardButton("🔘 ON NOTIFICATION BUTTON", callback_data=f"daymode_btn:{group_id}:open")],
            [InlineKeyboardButton("📝 CUSTOM ON NOTIFICATION", callback_data=f"qnotif:{group_id}:day:open")],
            [InlineKeyboardButton("⚡ Easy Buttons (Day ON)", callback_data=f"ebtn:open:day_mode_on:{group_id}"), InlineKeyboardButton("⚡ Easy Buttons (Day OFF)", callback_data=f"ebtn:open:day_mode_off:{group_id}")],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"settings_antispam:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]
        exempt_ids = await get_exempt_topic_ids(group_id)
        await query.edit_message_text(
            "☀️ <b>Class Mode</b>\n"
            "<i>Anti-Spam › Class Mode</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"🕘 <b>Current hours:</b> {_format_quiet_minute(start_minute)} – {_format_quiet_minute(end_minute)}\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>\n"
            "<i>Tap a preset below to change it instantly, or Custom for anything else.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("daymode_custom:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        context.user_data.pop("nightmode_custom_group_id", None)
        context.user_data.pop("quiet_btn_input", None)
        context.user_data["daymode_custom_group_id"] = group_id

        await query.message.reply_text(
            "✏️ <b>Sets class-mode start/end time.</b>\n"
            "Send in any format: \"9:00AM to 5:00PM\", \"09:00-17:00\", \"9am-5pm\", or \"9 17\".\n\n"
            "Send the new value as your next DM message.\n\n"
            "<i>Send /cancel to back out without changing anything.</i>",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=True),
        )

    elif query.data.startswith("daymode_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        if len(parts) != 3:
            await query.answer("Invalid action.", show_alert=True)
            return
        try:
            group_id = int(parts[1])
        except ValueError:
            await query.answer("Invalid group.", show_alert=True)
            return

        action = parts[2]
        if action in ("enable", "disable"):
            new_enabled = action == "enable"
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "class_mode", "Class Mode", turning_on=new_enabled):
                return
            cfg = await update_group_quiet_mode(group_id, day_enabled=new_enabled)
        else:
            if not await _rbac_enforce_parent(context.bot, query, group_id, "class_mode", "Class Mode"):
                return
            cfg = await get_group_quiet_mode(group_id)
            if new_enabled:
                await refresh_admin_status_cache(context.bot, group_id)

        is_on = cfg["day_enabled"]
        status_text = "🟢 On" if is_on else "⚪ Off"
        toggle_label = "⚪ TURN OFF" if is_on else "🟢 TURN ON"
        toggle_action = "disable" if is_on else "enable"
        range_text = f"{_format_quiet_minute(cfg['day_start_minute'])} - {_format_quiet_minute(cfg['day_end_minute'])}"

        keyboard = [
            [
                InlineKeyboardButton(toggle_label, callback_data=f"daymode_action:{group_id}:{toggle_action}"),
                InlineKeyboardButton("✏️ EDIT SETTING", callback_data=f"daymode_edit:{group_id}"),
            ],
            [
                InlineKeyboardButton("◀️ BACK TO MODULE", callback_data=f"settings_daymode:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]
        await query.edit_message_text(
            "⚙️ <b>Class Mode</b>\n"
            "<i>The daytime quiet window used while live classes run (called Class Mode). Turns it on/off.</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Status: {status_text}\n"
            f"Current setting: <code>{range_text}</code>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("settings_nightmode:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        cfg = await get_group_quiet_mode(group_id)
        start_minute = cfg["night_start_minute"]
        end_minute = cfg["night_end_minute"]
        is_on = cfg["night_enabled"]
        admins_exempt = cfg["night_admins_exempt"]

        keyboard = [
            [
                InlineKeyboardButton(
                    "🟢 NIGHT MODE" if is_on else "⚪ NIGHT MODE",
                    callback_data=f"nightmode_detail:{group_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    (
                        "🟢 ADMINS EXEMPT (NIGHT MODE)"
                        if admins_exempt
                        else "⚪ ADMINS EXEMPT (NIGHT MODE)"
                    ),
                    callback_data=f"nightmode_admins:{group_id}",
                )
            ],
            [
                InlineKeyboardButton("10 PM–6 AM", callback_data=f"nightmode_action:{group_id}:22-6"),
                InlineKeyboardButton("11 PM–6 AM", callback_data=f"nightmode_action:{group_id}:23-6"),
            ],
            [
                InlineKeyboardButton("12 AM–6 AM", callback_data=f"nightmode_action:{group_id}:0-6"),
                InlineKeyboardButton("11 PM–7 AM", callback_data=f"nightmode_action:{group_id}:23-7"),
            ],
            [
                InlineKeyboardButton("10 PM–7 AM", callback_data=f"nightmode_action:{group_id}:22-7"),
            ],
            [
                InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"nightmode_custom:{group_id}"),
            ],
            [
                InlineKeyboardButton("🔘 ON NOTIFICATION BUTTON", callback_data=f"nightmode_btn:{group_id}:open"),
            ],
            [
                InlineKeyboardButton("📝 CUSTOM ON NOTIFICATION", callback_data=f"qnotif:{group_id}:night:open"),
            ],
            [
                InlineKeyboardButton("⚡ Easy Buttons (Night ON)", callback_data=f"ebtn:open:night_mode_on:{group_id}"),
                InlineKeyboardButton("⚡ Easy Buttons (Night OFF)", callback_data=f"ebtn:open:night_mode_off:{group_id}"),
            ],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"settings_antispam:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]

        exempt_ids = await get_exempt_topic_ids(group_id)
        await query.edit_message_text(
            "🌙 <b>Night Mode</b>\n"
            "<i>Anti-Spam › Night Mode</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"🕘 <b>Current hours:</b> {_format_quiet_minute(start_minute)} – {_format_quiet_minute(end_minute)}\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>\n"
            "<i>Tap a preset below to change it instantly, or Custom for anything else.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("nightmode_detail:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        cfg = await get_group_quiet_mode(group_id)
        start_minute = cfg["night_start_minute"]
        end_minute = cfg["night_end_minute"]
        is_on = cfg["night_enabled"]
        status_text = "🟢 On" if is_on else "⚪ Off"
        toggle_label = "⚪ TURN OFF" if is_on else "🟢 TURN ON"
        toggle_action = "disable" if is_on else "enable"

        keyboard = [
            [
                InlineKeyboardButton(toggle_label, callback_data=f"nightmode_action:{group_id}:{toggle_action}"),
                InlineKeyboardButton("✏️ EDIT SETTING", callback_data=f"nightmode_edit:{group_id}"),
            ],
            [
                InlineKeyboardButton("◀️ BACK TO MODULE", callback_data=f"settings_nightmode:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]

        await query.edit_message_text(
            "⚙️ <b>Night Mode</b>\n"
            "<i>Turns quiet-hours soft-mute on/off.</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Status: {status_text}\n"
            f"Current setting: <code>{_format_quiet_minute(start_minute)} - {_format_quiet_minute(end_minute)}</code>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("nightmode_edit:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        keyboard = [
            [
                InlineKeyboardButton("10 PM–6 AM", callback_data=f"nightmode_action:{group_id}:22-6"),
                InlineKeyboardButton("11 PM–6 AM", callback_data=f"nightmode_action:{group_id}:23-6"),
            ],
            [
                InlineKeyboardButton("12 AM–6 AM", callback_data=f"nightmode_action:{group_id}:0-6"),
                InlineKeyboardButton("11 PM–7 AM", callback_data=f"nightmode_action:{group_id}:23-7"),
            ],
            [
                InlineKeyboardButton("10 PM–7 AM", callback_data=f"nightmode_action:{group_id}:22-7"),
            ],
            [
                InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"nightmode_custom:{group_id}"),
            ],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"nightmode_detail:{group_id}"),
            ],
        ]

        await query.edit_message_text(
            "✏️ <b>Edit Night Mode setting</b>\n\n"
            "Choose a preset or select Custom time.\n"
            "<i>Presets are saved silently without spamming the group.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("nightmode_admins:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        if not await _rbac_enforce_parent(context.bot, query, group_id, "night_mode", "Night Mode"):
            return
        cfg = await get_group_quiet_mode(group_id)
        new_val = not bool(cfg["night_admins_exempt"])
        cfg = await update_group_quiet_mode(group_id, night_admins_exempt=new_val)

        await query.answer(
            f"🛡️ Night Mode admin exemption {'ON' if new_val else 'OFF'}.",
            show_alert=False,
        )

        start_minute = cfg["night_start_minute"]
        end_minute = cfg["night_end_minute"]
        is_on = cfg["night_enabled"]
        keyboard = [
            [InlineKeyboardButton("🟢 NIGHT MODE" if is_on else "⚪ NIGHT MODE", callback_data=f"nightmode_detail:{group_id}")],
            [InlineKeyboardButton("🟢 ADMINS EXEMPT (NIGHT MODE)" if new_val else "⚪ ADMINS EXEMPT (NIGHT MODE)", callback_data=f"nightmode_admins:{group_id}")],
            [
                InlineKeyboardButton("10 PM–6 AM", callback_data=f"nightmode_action:{group_id}:22-6"),
                InlineKeyboardButton("11 PM–6 AM", callback_data=f"nightmode_action:{group_id}:23-6"),
            ],
            [
                InlineKeyboardButton("12 AM–6 AM", callback_data=f"nightmode_action:{group_id}:0-6"),
                InlineKeyboardButton("11 PM–7 AM", callback_data=f"nightmode_action:{group_id}:23-7"),
            ],
            [InlineKeyboardButton("10 PM–7 AM", callback_data=f"nightmode_action:{group_id}:22-7")],
            [InlineKeyboardButton("✏️ CUSTOM TIME...", callback_data=f"nightmode_custom:{group_id}")],
            [InlineKeyboardButton("🔘 ON NOTIFICATION BUTTON", callback_data=f"nightmode_btn:{group_id}:open")],
            [InlineKeyboardButton("📝 CUSTOM ON NOTIFICATION", callback_data=f"qnotif:{group_id}:night:open")],
            [InlineKeyboardButton("⚡ Easy Buttons (Night ON)", callback_data=f"ebtn:open:night_mode_on:{group_id}"), InlineKeyboardButton("⚡ Easy Buttons (Night OFF)", callback_data=f"ebtn:open:night_mode_off:{group_id}")],
            [
                InlineKeyboardButton("⬅️ BACK", callback_data=f"settings_antispam:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]
        exempt_ids = await get_exempt_topic_ids(group_id)
        await query.edit_message_text(
            "🌙 <b>Night Mode</b>\n"
            "<i>Anti-Spam › Night Mode</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"🕘 <b>Current hours:</b> {_format_quiet_minute(start_minute)} – {_format_quiet_minute(end_minute)}\n"
            f"🛡️ Exempt topics (/Excepexamtopic): <b>{len(exempt_ids)}</b>\n"
            "<i>Tap a preset below to change it instantly, or Custom for anything else.</i>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith("nightmode_custom:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        context.user_data.pop("daymode_custom_group_id", None)
        context.user_data.pop("quiet_btn_input", None)
        context.user_data["nightmode_custom_group_id"] = group_id

        await query.message.reply_text(
            "✏️ <b>Sets night-mode start/end time.</b>\n"
            "Send in any format: \"8:00PM to 7:00AM\", \"23:00-06:00\", \"11pm-6am\", or \"23 6\".\n\n"
            "Send the new value as your next DM message.\n\n"
            "<i>Send /cancel to back out without changing anything.</i>",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=True),
        )

    elif query.data.startswith("nightmode_action:"):
        if not _settings_rbac_ok:
            return

        parts = query.data.split(":", 2)
        if len(parts) != 3:
            await query.answer("Invalid action.", show_alert=True)
            return
        try:
            group_id = int(parts[1])
        except ValueError:
            await query.answer("Invalid group.", show_alert=True)
            return

        action = parts[2]
        if action in ("enable", "disable"):
            new_enabled = action == "enable"
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "night_mode", "Night Mode", turning_on=new_enabled):
                return
            cfg = await update_group_quiet_mode(group_id, night_enabled=new_enabled)
        else:
            if not await _rbac_enforce_parent(context.bot, query, group_id, "night_mode", "Night Mode"):
                return
            cfg = await get_group_quiet_mode(group_id)
            if new_enabled:
                await refresh_admin_status_cache(context.bot, group_id)

        is_on = cfg["night_enabled"]
        status_text = "🟢 On" if is_on else "⚪ Off"
        toggle_label = "⚪ TURN OFF" if is_on else "🟢 TURN ON"
        toggle_action = "disable" if is_on else "enable"
        range_text = f"{_format_quiet_minute(cfg['night_start_minute'])} - {_format_quiet_minute(cfg['night_end_minute'])}"

        keyboard = [
            [
                InlineKeyboardButton(toggle_label, callback_data=f"nightmode_action:{group_id}:{toggle_action}"),
                InlineKeyboardButton("✏️ EDIT SETTING", callback_data=f"nightmode_edit:{group_id}"),
            ],
            [
                InlineKeyboardButton("◀️ BACK TO MODULE", callback_data=f"settings_nightmode:{group_id}"),
                InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{group_id}"),
            ],
        ]
        await query.edit_message_text(
            "⚙️ <b>Night Mode</b>\n"
            "<i>Turns quiet-hours soft-mute on/off.</i>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"Status: {status_text}\n"
            f"Current setting: <code>{range_text}</code>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )

    elif query.data.startswith(("daymode_btn:", "nightmode_btn:")):
        if not _settings_rbac_ok:
            return

        is_night = query.data.startswith("nightmode_btn:")
        mode = "night" if is_night else "day"
        col_prefix = "night" if is_night else "day"
        title = "Night Mode" if is_night else "Class Mode"

        parts = query.data.split(":")
        try:
            group_id = int(parts[1])
            action = parts[2] if len(parts) > 2 else "open"
        except (ValueError, IndexError):
            await query.answer("Invalid button setting.", show_alert=True)
            return

        if action == "open":
            cfg = await get_group_quiet_mode(group_id)
            panel_text, panel_markup = build_quiet_button_panel(group_id, mode, cfg)
            await query.edit_message_text(panel_text, reply_markup=panel_markup, parse_mode="HTML")
            return

        if action == "name":
            context.user_data.pop("daymode_custom_group_id", None)
            context.user_data.pop("nightmode_custom_group_id", None)
            context.user_data["quiet_btn_input"] = {
                "group_id": group_id,
                "mode": mode,
                "field": "name",
            }
            await query.message.reply_text(
                f"✏️ <b>{title} — Set Button Name</b>\n\n"
                "Send the button text as your next DM message (max 64 characters).\n"
                "Example: <code>💬 DOUBTS DISCUSSION</code>\n\n"
                "<i>Send <code>cancel</code> to back out without changing anything.</i>",
                parse_mode="HTML",
                reply_markup=ForceReply(selective=True),
            )
            return

        if action == "link":
            context.user_data.pop("daymode_custom_group_id", None)
            context.user_data.pop("nightmode_custom_group_id", None)
            context.user_data["quiet_btn_input"] = {
                "group_id": group_id,
                "mode": mode,
                "field": "link",
            }
            await query.message.reply_text(
                f"🔗 <b>{title} — Set Button Link</b>\n\n"
                "Send the URL as your next DM message.\n"
                "Example: <code>https://t.me/yourgroup/123</code>\n\n"
                "<i>Send <code>cancel</code> to back out without changing anything.</i>",
                parse_mode="HTML",
                reply_markup=ForceReply(selective=True),
            )
            return

        if action == "style":
            style_val = parts[3] if len(parts) > 3 else "default"
            db_style = style_val if style_val in ("primary", "success", "danger") else None
            cfg = await update_group_quiet_mode(group_id, **{f"{col_prefix}_btn_style": db_style})
            panel_text, panel_markup = build_quiet_button_panel(group_id, mode, cfg)
            try:
                await query.edit_message_text(panel_text, reply_markup=panel_markup, parse_mode="HTML")
            except Exception:
                pass
            return

        if action == "clear":
            cfg = await update_group_quiet_mode(
                group_id,
                **{
                    f"{col_prefix}_btn_text": None,
                    f"{col_prefix}_btn_url": None,
                    f"{col_prefix}_btn_style": None,
                },
            )
            panel_text, panel_markup = build_quiet_button_panel(group_id, mode, cfg)
            try:
                await query.edit_message_text(panel_text, reply_markup=panel_markup, parse_mode="HTML")
            except Exception:
                pass
            return

    elif query.data == "menu_premium":
        keyboard = [
            [
                InlineKeyboardButton(
                    "⬅️ Back to Menu",
                    callback_data="menu_back",
                )
            ]
        ]

        await query.edit_message_text(
            "⭐ Premium\n\n"
            "Premium features will be added after V1.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif query.data == "menu_modes":
        if not _settings_rbac_ok:
            return

        groups = await _get_live_settings_groups(context.bot, query.from_user.id)

        if not groups:
            await query.edit_message_text(
                "⚙️ Night/Class Mode Settings\n\n"
                "No approved groups available.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("⬅️ Back", callback_data="menu_back")]
                ]),
            )
            return

        keyboard = []
        for group in groups:
            cfg = await get_group_quiet_mode(group.id)
            night_status = "🟢 ON" if cfg["night_enabled"] else "🔴 OFF"
            class_status = "🟢 ON" if cfg["day_enabled"] else "🔴 OFF"
            keyboard.append([
                InlineKeyboardButton(
                    f"{night_status} 🌙 | {class_status} ☀️ | {group.title}",
                    callback_data=f"mode_group:{group.id}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton("⬅️ Back to Menu", callback_data="menu_back")
        ])

        await query.edit_message_text(
            "⚙️ Night/Class Mode Settings\n\n"
            "Select a group to manage its modes:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (query.data or "").startswith("mode_group:"):
        if not _settings_rbac_ok:
            return

        try:
            group_id = int(query.data.split(":", 1)[1])
        except (ValueError, IndexError):
            await query.answer("Invalid group.", show_alert=True)
            return

        async with SessionLocal() as session:
            group = await session.get(Group, group_id)
            if group is None:
                await query.answer("Group not found.", show_alert=True)
                return

        cfg = await get_group_quiet_mode(group_id)
        night_on = cfg["night_enabled"]
        class_on = cfg["day_enabled"]

        keyboard = [
            [
                InlineKeyboardButton("🌙 Night Mode ON", callback_data=f"mode_night_on:{group_id}"),
                InlineKeyboardButton("🌙 Night Mode OFF", callback_data=f"mode_night_off:{group_id}"),
            ],
            [
                InlineKeyboardButton("☀️ Class Mode ON", callback_data=f"mode_class_on:{group_id}"),
                InlineKeyboardButton("☀️ Class Mode OFF", callback_data=f"mode_class_off:{group_id}"),
            ],
            [
                InlineKeyboardButton("⬅️ Back to Groups", callback_data="menu_modes")
            ],
        ]

        await query.edit_message_text(
            f"⚙️ {group.title}\n\n"
            f"🌙 Night Mode: {'🟢 ON' if night_on else '🔴 OFF'} ({_format_quiet_minute(cfg['night_start_minute'])} – {_format_quiet_minute(cfg['night_end_minute'])})\n"
            f"☀️ Class Mode: {'🟢 ON' if class_on else '🔴 OFF'} ({_format_quiet_minute(cfg['day_start_minute'])} – {_format_quiet_minute(cfg['day_end_minute'])})\n\n"
            "Choose an action:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    elif (query.data or "").startswith(("mode_night_", "mode_class_")):
        if not _settings_rbac_ok:
            return

        try:
            action, group_id_text = query.data.rsplit(":", 1)
            group_id = int(group_id_text)
        except (ValueError, IndexError):
            await query.answer("Invalid mode action.", show_alert=True)
            return

        async with SessionLocal() as session:
            group = await session.get(Group, group_id)
            if group is None:
                await query.answer("Group not found.", show_alert=True)
                return

        if action.startswith("mode_night_"):
            value = action == "mode_night_on"
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "night_mode", "Night Mode", turning_on=value):
                return
            await update_group_quiet_mode(group_id, night_enabled=value)
            if value:
                await refresh_admin_status_cache(context.bot, group_id)
            label = f"🌙 Night Mode {'ON' if value else 'OFF'}"
        else:
            value = action == "mode_class_on"
            if not await _rbac_enforce_toggle(context.bot, query, group_id, "class_mode", "Class Mode", turning_on=value):
                return
            await update_group_quiet_mode(group_id, day_enabled=value)
            if value:
                await refresh_admin_status_cache(context.bot, group_id)
            label = f"☀️ Class Mode {'ON' if value else 'OFF'}"

        await query.answer("✅ Updated")
        await query.edit_message_text(
            f"⚙️ {group.title}\n\n"
            f"✅ {label}\n"
            "Applies to all forum topics & General (except /Excepexamtopic topics).",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("⬅️ Back to Group", callback_data=f"mode_group:{group_id}")],
                [InlineKeyboardButton("🏠 Main Menu", callback_data="menu_back")],
            ]),
        )

    elif query.data == "menu_back":
        from app.handlers.menu import build_main_menu

        await query.edit_message_text(
            "🏠 Main Menu\n\n"
            "Choose a section below:",
            reply_markup=build_main_menu(query.from_user.id in OWNER_IDS),
        )

    else:
        await query.answer("This option is not available yet.")

# ============================================================
# OWNER GROUP MUTE / UNMUTE CALLBACKS
# ============================================================

async def group_mute_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None:
        return
    if not can_manage_group_mute(query.from_user.id): 
        await query.answer(
            "⛔ You don't have permission to manage group mute/unmute.",
            show_alert=True,
        )
        return

    await query.answer()

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(
                Group.is_approved.is_(True),
                Group.is_bot_admin.is_(True),
            )
            .order_by(Group.title.asc())
        )

        groups = list(result.scalars().all())

    if not groups:
        await query.edit_message_text(
            "🔇 Mute Group\n\n"
            "🙂‍↔️ No approved groups are available.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Back",
                        callback_data="menu_live_quiz",
                    )
                ]
            ]),
        )
        return

    keyboard = []

    for group in groups:
        status = "🔇" if group.mute_enabled else "💬"

        keyboard.append([
            InlineKeyboardButton(
                f"{status} {group.title}",
                callback_data=f"group_mute:{group.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="menu_live_quiz",
        )
    ])

    await query.edit_message_text(
        "🔇 Select Group to Mute\n\n"
        "Choose a group below:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def group_unmute_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None:
        return
    if not can_manage_group_mute(query.from_user.id): 
        await query.answer(
            "⛔ You don't have permission to manage group mute/unmute.",
            show_alert=True,
        )
        return

    await query.answer()

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(
                Group.is_approved.is_(True),
                Group.is_bot_admin.is_(True),
                Group.mute_enabled.is_(True),
            )
            .order_by(Group.title.asc())
        )

        groups = list(result.scalars().all())

    if not groups:
        await query.edit_message_text(
            "🔊 Unmute Group\n\n"
            "ℹ️ No groups are currently muted.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Back",
                        callback_data="menu_live_quiz",
                    )
                ]
            ]),
        )
        return

    keyboard = []

    for group in groups:
        keyboard.append([
            InlineKeyboardButton(
                f"🔇 {group.title}",
                callback_data=f"group_unmute:{group.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="menu_live_quiz",
        )
    ])

    await query.edit_message_text(
        "🔊 Select Group to Unmute\n\n"
        "Choose a muted group below:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def group_mute_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None:
        return

    if not can_manage_group_mute(query.from_user.id):
        await query.answer(
            "⛔ You don't have permission to manage group mute/unmute.",
            show_alert=True,
        )
        return

    try:
        group_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer(
            "🙂‍↔️ Invalid group.",
            show_alert=True,
        )
        return

    if not can_manage_group_mute(query.from_user.id, group_id):
        await query.answer(
            "⛔ You don't have permission to manage this group's mute.",
            show_alert=True,
        )
        return

    async with SessionLocal() as session:
        group_service = __import__(
            "app.services.group_service",
            fromlist=["GroupService"],
        ).GroupService(session)

        group = await group_service.get_group(group_id)

        if group is None:
            await query.answer(
                "🙂‍↔️ Group not found.",
                show_alert=True,
            )
            return

        await group_service.set_mute(group_id, True)
        title = group.title

    await query.answer("🔇 Group muted.")

    await query.edit_message_text(
        "🔇 Group Message Mute: ON\n\n"
        f"👥 {title}\n"
        f"🆔 {group_id}\n\n"
        "📩 Messages can still be sent.\n"
        "🗑️ The bot will automatically delete them.\n\n"
        "👑 This includes members, admins and the group owner.",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔊 Unmute Group",
                    callback_data="group_unmute_select",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Live Quiz Controls",
                    callback_data="menu_live_quiz",
                )
            ],
        ]),
    )


async def group_unmute_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None:
        return

    if not can_manage_group_mute(query.from_user.id):
        await query.answer(
            "⛔ You don't have permission to manage group mute/unmute.",
            show_alert=True,
        )
        return

    try:
        group_id = int((query.data or "").split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer(
            "🙂‍↔️ Invalid group.",
            show_alert=True,
        )
        return

    if not can_manage_group_mute(query.from_user.id, group_id):
        await query.answer(
            "⛔ You don't have permission to manage this group's mute.",
            show_alert=True,
        )
        return

    async with SessionLocal() as session:
        group_service = __import__(
            "app.services.group_service",
            fromlist=["GroupService"],
        ).GroupService(session)

        group = await group_service.get_group(group_id)

        if group is None:
            await query.answer(
                "🙂‍↔️ Group not found.",
                show_alert=True,
            )
            return

        await group_service.set_mute(group_id, False)
        title = group.title

    await query.answer("🔊 Group unmuted.")

    await query.edit_message_text(
        "🔊 Group Message Mute: OFF\n\n"
        f"👥 {title}\n"
        f"🆔 {group_id}\n\n"
        "💬 Normal group messaging has been restored.",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔇 Mute Group",
                    callback_data="group_mute_select",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ Live Quiz Controls",
                    callback_data="menu_live_quiz",
                )
            ],
        ]),
    )


async def settings_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if message is None or user is None or chat is None:
        return

    # ELISHA_SETTINGS_RBAC_V92: Group + DM access for Bot Owner, Group Owner, or Admin with Change Group Info ON; 100% SILENT on others!
    _is_bot_owner = _elisha_is_owner(user.id)

    # GROUP: open settings for this exact group if authorized (silent on others!).
    if chat.type in ("group", "supergroup"):
        group_id = int(chat.id)
        # ELISHA_SETTINGS_V92_2_TRACE
        _grp_role = 'bot_owner' if _is_bot_owner else await _rbac_actor_role(context.bot, group_id, user.id)
        print(f"SETTINGS_CMD_TRACE scope=group chat={group_id} user={user.id} role={_grp_role}", flush=True)
        if _grp_role is None:
            return
        group_name = chat.title or "Telegram Group"

        # Ensure this group exists in the settings database.
        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            group = result.scalar_one_or_none()

            if group is None:
                group = Group(
                    id=group_id,
                    title=group_name,
                    chat_type=str(getattr(chat.type, "value", chat.type)),
                )
                session.add(group)
            else:
                group.title = group_name
                group.chat_type = str(getattr(chat.type, "value", chat.type))

            await session.commit()

        keyboard = [
            [
                InlineKeyboardButton(
                    "📈 Study Tracker",
                    callback_data=f"settings_section:{group_id}:study",
                ),
                InlineKeyboardButton(
                    "📊 Quiz & Polls",
                    callback_data=f"settings_quiz_polls:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🏆 Engagement",
                    callback_data=f"settings_engagement:{group_id}",
                ),
                InlineKeyboardButton(
                    "Syllabus Lookups",
                    callback_data=f"settings_section:{group_id}:syllabus",
                ),
            ],
            [
                InlineKeyboardButton(
                    "💬 Chatty AI",
                    callback_data=f"settings_chatty_ai:{group_id}",
                ),
                InlineKeyboardButton(
                    "👋 Welcome Messages",
                    callback_data=f"settings_welcome:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📕 Leave Messages",
                    callback_data=f"settings_leave:{group_id}",
                ),
                InlineKeyboardButton(
                    "🔨 Moderation",
                    callback_data=f"settings_moderation:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🛡️ Anti-Spam",
                    callback_data=f"settings_antispam:{group_id}",
                ),
                InlineKeyboardButton(
                    "⚙️ Settings & Utility",
                    callback_data=f"settings_utility:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📢 Tagging & Broadcast",
                    callback_data=f"settings_broadcast:{group_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🧬 Exam Target: NEET",
                    callback_data=f"settings_section:{group_id}:neet",
                ),
            ],
            [
                InlineKeyboardButton(
                    "✨ Premium",
                    callback_data=f"settings_section:{group_id}:premium",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🎮 More Settings",
                    callback_data=f"adv:{group_id}:page:home",
                ),
            ],
        ]
        if _is_bot_owner:
            keyboard.append([
                InlineKeyboardButton(
                    "🔄 Switch group",
                    callback_data="menu_settings",
                ),
            ])

        # Read ONLY this group's actual saved settings.
        async with SessionLocal() as session:
            group_result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            live_group = group_result.scalar_one()

            mute_on = bool(live_group.mute_enabled)
            welcome_on = bool(live_group.welcome_enabled)

            topic_result = await session.execute(
                select(NightModeTopic).where(
                    NightModeTopic.chat_id == group_id
                )
            )
            mode_topics = topic_result.scalars().all()

        _g_res = await asyncio.gather(
            get_group_quiet_mode(group_id),
            get_antispam_enabled(group_id, "words"),
            get_antispam_enabled(group_id, "flood"),
            get_antispam_enabled(group_id, "links"),
            get_antispam_enabled(group_id, "qr"),
            get_group_emergency_state(group_id),
            return_exceptions=True,
        )
        _sc_qm = _g_res[0] if isinstance(_g_res[0], dict) else {
            "night_enabled": False, "night_start_minute": 1380, "night_end_minute": 360,
            "day_enabled": False, "day_start_minute": 540, "day_end_minute": 1020,
        }
        words_on = bool(_g_res[1]) if not isinstance(_g_res[1], BaseException) else False
        flood_on = bool(_g_res[2]) if not isinstance(_g_res[2], BaseException) else False
        links_on = bool(_g_res[3]) if not isinstance(_g_res[3], BaseException) else False
        qr_on = bool(_g_res[4]) if not isinstance(_g_res[4], BaseException) else False
        if isinstance(_g_res[5], tuple) and len(_g_res[5]) >= 2:
            has_emergency_topics, emergency_on = bool(_g_res[5][0]), bool(_g_res[5][1])
        else:
            has_emergency_topics, emergency_on = False, False
        emergency_on = bool(has_emergency_topics and emergency_on)

        def status(value):
            return "🟢 ON" if value else "⚪ OFF"

        def mode_status(attribute):
            if not mode_topics:
                return "⚫ Not configured"

            enabled_count = sum(
                1 for topic in mode_topics if bool(getattr(topic, attribute))
            )
            total = len(mode_topics)

            if enabled_count == total:
                state = "🟢 ON"
            elif enabled_count == 0:
                state = "⚪ OFF"
            else:
                state = "🟡 PARTIAL"

            return f"{state} <i>({enabled_count}/{total} topics)</i>"

        def clock(value):
            hour, minute = divmod(int(value), 60)
            suffix = "AM" if hour < 12 else "PM"
            display_hour = hour % 12 or 12
            return f"{display_hour}:{minute:02d} {suffix}"

        def mode_times(start_attr, end_attr):
            if not mode_topics:
                return "Not configured"

            ranges = {
                (int(getattr(topic, start_attr)),
                 int(getattr(topic, end_attr)))
                for topic in mode_topics
            }

            if len(ranges) == 1:
                start_minute, end_minute = next(iter(ranges))
                return f"{clock(start_minute)} – {clock(end_minute)}"

            return "Different timings by topic"

        active_count = sum((
            bool(words_on),
            bool(flood_on),
            bool(links_on),
            bool(qr_on),
            bool(mute_on),
            bool(emergency_on),
        ))

        settings_text = (
            f"⚙️ ✨ {html_escape(group_name)} ✨\n"
            f"<code>{group_id}</code>\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"🛡️ <b>{active_count}/6 protections active</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "🛡️ <b>Protection</b>\n"
            f"🚫 Banned Words: {status(words_on)}\n"
            f"🌊 Anti-flood: {status(flood_on)}\n"
            f"🔗 Link filter: {status(links_on)}\n"
            f"⬛ QR Code Blocker: {status(qr_on)}\n"
            f"🔇 General mute: {status(mute_on)}\n"
            f"📢 Emergency mute: {status(emergency_on)}\n\n"
            "🕘 <b>Quiet Hours</b>\n"
            f"🌙 Night Mode: {status(_sc_qm['night_enabled'])}\n"
            f"<i>{_format_quiet_minute(_sc_qm['night_start_minute'])} – {_format_quiet_minute(_sc_qm['night_end_minute'])}</i>\n"
            f"☀️ Class Mode: {status(_sc_qm['day_enabled'])}\n"
            f"<i>{_format_quiet_minute(_sc_qm['day_start_minute'])} – {_format_quiet_minute(_sc_qm['day_end_minute'])}</i>\n\n"
            "💬 <b>Community</b>\n"
            f"👋 Welcome Messages: {status(welcome_on)}\n"
            "⚠️ Warn limit: <b>5</b>\n\n"
            "<i>Live status from this group's saved settings ↓</i>"
        )

        await message.reply_text(
            settings_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return

    # PRIVATE DM: Bot Owner sees ALL groups; qualifying admins see ONLY common groups where both they (Change Group Info ON) & ELISHA are admins; others = SILENT!
    if chat.type != "private":
        return

    groups = await _get_live_settings_groups(context.bot, user.id)
    print(f"SETTINGS_CMD_TRACE scope=dm user={user.id} is_owner={_is_bot_owner} groups={len(groups)}", flush=True)
    if not _is_bot_owner and not groups:
        return
    keyboard = []

    for group in groups:
        group_name = getattr(group, "title", None) or getattr(
            group,
            "name",
            "Unnamed Group",
        )

        keyboard.append(
            [
                InlineKeyboardButton(
                    f"📍 {group_name}",
                    callback_data=f"settings_group:{group.id}",
                )
            ]
        )

    if not keyboard:
        keyboard.append(
            [
                InlineKeyboardButton(
                    "📍 No approved groups found",
                    callback_data="menu_settings",
                )
            ]
        )

    await message.reply_text(
        "⚙️ Settings\n"
        "<i>Which group would you like to manage?</i>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )


async def _set_profile_enabled(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    enabled: bool,
) -> None:
    """Enable or disable /profile for the current group."""
    import logging

    log = logging.getLogger(__name__)
    message = update.effective_message
    telegram_user = update.effective_user
    chat = update.effective_chat

    if message is None or telegram_user is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        await message.reply_text(
            "⚠️ This command can only be used inside a group."
        )
        return

    # Only the bot owner can change the profile setting.
    if telegram_user.id not in OWNER_IDS and (not _elisha_is_owner(telegram_user.id)):
        await message.reply_text(
            "🔒 Only the bot owner can change /profile settings."
        )
        return

    group_id = int(chat.id)
    group_title = chat.title or "Telegram Group"

    try:
        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == group_id)
            )
            group = result.scalar_one_or_none()

            if group is None:
                group = Group(
                    id=group_id,
                    title=group_title,
                    chat_type=chat.type,
                    profile_enabled=bool(enabled),
                )
                session.add(group)
            else:
                group.profile_enabled = bool(enabled)
                group.title = group_title
                group.chat_type = chat.type

            await session.commit()

            # Verify persisted value in a fresh read to confirm DB update
            check_res = await session.execute(
                select(Group.profile_enabled).where(Group.id == group_id)
            )
            persisted = check_res.scalar_one_or_none()
    except Exception as exc:
        log.exception("Failed updating Group.profile_enabled for group %s", group_id)
        await message.reply_text(
            f"❌ Could not update /profile toggle: {html_escape(str(exc)[:200])}"
        )
        return

    if enabled:
        await message.reply_text(
            "✅ <b>Group Profile: ON</b>\n\n"
            f"Members can now use /profile (DB status: <b>{'ON' if persisted else 'OFF'}</b>).",
            parse_mode="HTML",
        )
    else:
        await message.reply_text(
            "🔒 <b>Group Profile: OFF</b>\n\n"
            f"Profile is currently disabled (DB status: <b>{'ON' if persisted else 'OFF'}</b>).",
            parse_mode="HTML",
        )


async def profile_on_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    await _set_profile_enabled(update, context, True)


async def profile_off_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    await _set_profile_enabled(update, context, False)




# ELSH_PROFILE_UI_PATCH_V1
def _profile_font(size: int, bold: bool = False):
    """
    Unicode-safe profile font loader.

    Priority:
      1. DejaVu Sans
      2. Noto Sans
      3. Noto Sans Bengali
      4. Noto Sans Devanagari
      5. Android Noto Sans

    The renderer itself keeps Unicode text intact.
    """

    import os
    from PIL import ImageFont

    candidates = []

    if bold:
        candidates += [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSans-Bold.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansDevanagari-Bold.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansBengali-Bold.ttf",
            "/system/fonts/NotoSans-Bold.ttf",
            "/system/fonts/NotoSansDevanagari-Bold.ttf",
        ]
    else:
        candidates += [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSans-Regular.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansDevanagari-Regular.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/NotoSansBengali-Regular.ttf",
            "/system/fonts/NotoSans-Regular.ttf",
            "/system/fonts/NotoSansDevanagari-Regular.ttf",
        ]

    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue

    raise RuntimeError(
        "Profile TrueType font unavailable. "
        "Install a Unicode TTF font package in Termux."
    )

def _profile_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚪ Overview", callback_data="profile_overview"), InlineKeyboardButton("📋 Activity", callback_data="profile_activity"), InlineKeyboardButton("Subjects", callback_data="profile_subjects")],
        [InlineKeyboardButton("📊 Weekly Status", callback_data="profile_weekly"), InlineKeyboardButton("📈 Subject Analytics", callback_data="profile_analytics")],
        [InlineKeyboardButton("🎯 Weak Topics", callback_data="profile_weak"), InlineKeyboardButton("📕 Wrong-Answer Book", callback_data="profile_wrong")],
        [InlineKeyboardButton("💡 Tips to Improve", callback_data="profile_tips"), InlineKeyboardButton("🚩 Goals", callback_data="profile_goals")],
        [InlineKeyboardButton("📉 Long-Term Dashboard", callback_data="profile_longterm")],
    ])


def safe_name(value):
    """Preserve user Unicode names while removing only invisible control characters."""
    import unicodedata

    text = unicodedata.normalize("NFC", str(value or "")).strip()
    out = []

    for ch in text:
        cat = unicodedata.category(ch)

        # Remove invisible/control/format characters only.
        if cat.startswith("C"):
            continue

        out.append(ch)

    cleaned = "".join(out).strip()
    cleaned = " ".join(cleaned.split())

    return cleaned or "Student"


# ---------------------------------------------------------------------------
# Unicode-safe profile typography & premium academic dashboard renderer
# ---------------------------------------------------------------------------

_PROFILE_FONT_FILES = None
_PROFILE_FONT_CACHE = {}
_PROFILE_FONT_CACHE_MAX = 512
_PROFILE_CMAP_CACHE = {}
_PROFILE_CMAP_CACHE_MAX = 64


def _profile_project_font(filename):
    """Return a project-local profile font path if it exists."""
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(here, "..", ".."))
    path = os.path.join(root, "profile_fonts", filename)

    return path if os.path.isfile(path) else None


def _profile_font_files():
    global _PROFILE_FONT_FILES

    if _PROFILE_FONT_FILES is None:
        import glob

        here = os.path.dirname(os.path.abspath(__file__))
        project_fonts = os.path.abspath(
            os.path.join(here, "..", "..", "profile_fonts")
        )
        search_dirs = (
            project_fonts,
            "/data/data/com.termux/files/usr/share/fonts/TTF",
            "/data/data/com.termux/files/usr/share/fonts/OTF",
            "/data/data/com.termux/files/usr/share/fonts",
            "/system/fonts",
            "/usr/share/fonts/truetype/dejavu",
            "/usr/share/fonts/truetype/noto",
            "/usr/share/fonts/truetype/liberation",
            "/usr/share/fonts/truetype/liberation2",
            "/usr/share/fonts/opentype/noto",
            "/usr/share/fonts",
        )

        found = {}
        for font_dir in search_dirs:
            if not os.path.isdir(font_dir):
                continue
            for pattern in ("*.ttf", "*.otf", "*.ttc"):
                for path in glob.glob(os.path.join(font_dir, pattern)):
                    base = os.path.basename(path).lower()
                    if base not in found:
                        found[base] = path

        _PROFILE_FONT_FILES = found

    return _PROFILE_FONT_FILES


def _profile_pick_font(*tokens):
    files = _profile_font_files()

    for token in tokens:
        token = token.lower()

        for name, path in files.items():
            if token in name:
                return path

    return None


def _profile_font_cmap(path):
    """Return a cached set of Unicode codepoints covered by a font file."""
    if not path or not os.path.isfile(path):
        return frozenset()

    cached = _PROFILE_CMAP_CACHE.get(path)
    if cached is not None:
        return cached

    cps = set()
    try:
        from fontTools.ttLib import TTFont

        tt = TTFont(path, lazy=True)
        try:
            if "cmap" in tt:
                for table in tt["cmap"].tables:
                    if table.cmap:
                        cps.update(table.cmap.keys())
        finally:
            tt.close()
    except Exception:
        cps = set()

    if not cps:
        import struct

        try:
            with open(path, "rb") as handle:
                data = handle.read()
            if len(data) >= 12:
                offset_base = 0
                if data[:4] == b"ttcf" and len(data) >= 16:
                    offset_base = struct.unpack_from(">I", data, 12)[0]
                if offset_base + 12 <= len(data):
                    num_tables = struct.unpack_from(">H", data, offset_base + 4)[0]
                    cmap_offset = None
                    for i in range(num_tables):
                        rec = offset_base + 12 + i * 16
                        if rec + 16 > len(data):
                            break
                        if data[rec:rec + 4] == b"cmap":
                            cmap_offset = struct.unpack_from(">I", data, rec + 8)[0]
                            break
                    if cmap_offset is not None and cmap_offset + 4 <= len(data):
                        num_sub = struct.unpack_from(">H", data, cmap_offset + 2)[0]
                        for i in range(num_sub):
                            sub_rec = cmap_offset + 4 + i * 8
                            if sub_rec + 8 > len(data):
                                break
                            _, _, sub_off = struct.unpack_from(">HHI", data, sub_rec)
                            off = cmap_offset + sub_off
                            if off + 2 > len(data):
                                continue
                            fmt = struct.unpack_from(">H", data, off)[0]
                            if fmt == 4 and off + 14 <= len(data):
                                seg_count = struct.unpack_from(">H", data, off + 6)[0] // 2
                                end_pos = off + 14
                                start_pos = end_pos + seg_count * 2 + 2
                                if start_pos + seg_count * 2 <= len(data):
                                    ends = struct.unpack_from(f">{seg_count}H", data, end_pos)
                                    starts = struct.unpack_from(f">{seg_count}H", data, start_pos)
                                    for s, e in zip(starts, ends):
                                        if s == 0xFFFF and e == 0xFFFF:
                                            continue
                                        cps.update(range(s, e + 1))
                            elif fmt == 12 and off + 16 <= len(data):
                                num_groups = struct.unpack_from(">I", data, off + 12)[0]
                                g_pos = off + 16
                                for g in range(num_groups):
                                    rec_g = g_pos + g * 12
                                    if rec_g + 12 > len(data):
                                        break
                                    s, e, _ = struct.unpack_from(">III", data, rec_g)
                                    if e - s < 65536:
                                        cps.update(range(s, e + 1))
        except Exception:
            pass

    frozen = frozenset(cps)
    while len(_PROFILE_CMAP_CACHE) >= _PROFILE_CMAP_CACHE_MAX:
        _PROFILE_CMAP_CACHE.pop(next(iter(_PROFILE_CMAP_CACHE)), None)
    _PROFILE_CMAP_CACHE[path] = frozen
    return frozen


def _font_covers(path, ch):
    if not path or not ch:
        return False
    if ch.isspace():
        return True
    cmap = _profile_font_cmap(path)
    return ord(ch) in cmap if cmap else False


def _profile_script_font(ch):
    import unicodedata

    name = unicodedata.name(ch, "")

    # Latin + common European scripts
    if "LATIN" in name or "CYRILLIC" in name or "GREEK" in name:
        return _profile_pick_font(
            "roboto-regular",
            "robotostatic-regular",
            "robotoflex-regular",
            "dejavusans.ttf",
            "notosans-regular",
            "liberationsans-regular",
            "googlesans-regular",
        )

    # Indian scripts
    script_fonts = (
        ("DEVANAGARI", "notosansdevanagari", "notoserifdevanagari"),
        ("BENGALI", "notosansbengali", "notoserifbengali"),
        ("GURMUKHI", "notosansgurmukhi"),
        ("GUJARATI", "notosansgujarati"),
        ("TAMIL", "notosanstamil"),
        ("TELUGU", "notosanstelugu"),
        ("KANNADA", "notosanskannada"),
        ("MALAYALAM", "notosansmalayalam"),
        ("ORIYA", "notosansoriya", "notosansodia"),
    )

    for marker, *tokens in script_fonts:
        if marker in name:
            return _profile_pick_font(*tokens)

    # Asian scripts
    if "CJK" in name or "HIRAGANA" in name or "KATAKANA" in name or "HANGUL" in name:
        return _profile_pick_font("notosanscjk", "notosanssc", "notoserifcjk")

    # Middle Eastern scripts
    if "ARABIC" in name:
        return _profile_pick_font("notonaskharabic", "notonaskharabicui", "misansarabic")

    if "HEBREW" in name:
        return _profile_pick_font("notosanshebrew")

    # South-East Asian
    for marker, token in (
        ("THAI", "notosansthai"),
        ("KHMER", "notosanskhmer"),
        ("LAO", "notosanslao"),
        ("MYANMAR", "notosansmyanmar"),
        ("SINHALA", "notosanssinhala"),
        ("TIBETAN", "notosanstibetan"),
        ("ARMENIAN", "notosansarmenian"),
        ("GEORGIAN", "notosansgeorgian"),
    ):
        if marker in name:
            return _profile_pick_font(token)

    if "ETHIOPIC" in name:
        return _profile_pick_font("notosansethiopic", "notosanseritrean")

    # Decorative Egyptian hieroglyphs such as 𓆩 𓆪
    if "EGYPTIAN HIEROGLYPH" in name:
        return _profile_pick_font("notosansegyptianhieroglyphs", "notoserifegyp")

    # Mathematical symbols / Mathematical Alphanumeric characters
    if "MATHEMATICAL" in name:
        path = _profile_pick_font(
            "notosanssymbols-regular-subsetted",
            "notosansmath",
            "dejavusans.ttf",
        )
        if path:
            return path

    # General symbols
    if unicodedata.category(ch).startswith("S") or "SYMBOL" in name:
        path = _profile_pick_font("notosanssymbols2", "notosanssymbols", "dejavusans.ttf")
        if path:
            return path

    # Digits, punctuation, spaces, etc.
    return _profile_pick_font(
        "roboto-regular",
        "robotostatic-regular",
        "robotoflex-regular",
        "dejavusans.ttf",
        "notosans-regular",
        "liberationsans-regular",
        "googlesans-regular",
    )


def _profile_font_for_char(ch, size):
    key = (ch, int(size))

    if key in _PROFILE_FONT_CACHE:
        font = _PROFILE_FONT_CACHE.pop(key)
        _PROFILE_FONT_CACHE[key] = font
        return font

    path = _profile_script_font(ch)

    if path is None or not _font_covers(path, ch):
        for candidate in (
            _profile_pick_font("dejavusans.ttf"),
            _profile_pick_font("notosans-regular"),
            _profile_pick_font("notosanssymbols2"),
            _profile_pick_font("notosanssymbols"),
            _profile_pick_font("roboto-regular", "robotostatic-regular", "robotoflex-regular"),
            _profile_pick_font("liberationsans-regular"),
            _profile_pick_font("googlesans-regular"),
        ):
            if candidate and _font_covers(candidate, ch):
                path = candidate
                break

    if path is None:
        path = _profile_pick_font(
            "dejavusans.ttf",
            "notosans-regular",
            "roboto-regular",
            "robotostatic-regular",
            "robotoflex-regular",
            "liberationsans-regular",
            "googlesans-regular",
        )

    if path is None:
        return ImageFont.load_default()

    try:
        font = ImageFont.truetype(path, int(size))
    except Exception:
        fallback = _profile_pick_font(
            "dejavusans.ttf",
            "roboto-regular",
            "robotostatic-regular",
            "liberationsans-regular",
            "googlesans-regular",
        )
        font = ImageFont.truetype(fallback, int(size)) if fallback else ImageFont.load_default()

    while len(_PROFILE_FONT_CACHE) >= _PROFILE_FONT_CACHE_MAX:
        _PROFILE_FONT_CACHE.pop(next(iter(_PROFILE_FONT_CACHE)), None)

    _PROFILE_FONT_CACHE[key] = font
    return font


def _sanitize_renderable_text(value, requested_font_path=None, fallback="Student"):
    """Preserve normal and supported styled characters; never emit tofu boxes."""
    import unicodedata

    raw = unicodedata.normalize("NFC", str(value or "")).strip()
    if not raw:
        return fallback

    fallback_paths = [
        p for p in (
            requested_font_path,
            _profile_pick_font("dejavusans.ttf"),
            _profile_pick_font("notosans-regular"),
            _profile_pick_font("roboto-regular", "robotostatic-regular"),
            _profile_pick_font("liberationsans-regular"),
            _profile_pick_font("googlesans-regular"),
        )
        if p
    ]

    out = []
    for ch in raw:
        cat = unicodedata.category(ch)
        cp = ord(ch)

        # Strip invisible control, format, variation selectors and ZWJ characters.
        if cat.startswith("C") or (0xFE00 <= cp <= 0xFE0F) or (0xE0100 <= cp <= 0xE01EF):
            continue

        if ch.isspace():
            out.append(" ")
            continue

        # Color emoji blocks cannot render properly in monochrome TTFs and become tofu boxes.
        if (
            0x1F300 <= cp <= 0x1FAFF
            or 0x1F000 <= cp <= 0x1F2FF
            or 0x2600 <= cp <= 0x27BF
            or 0x2300 <= cp <= 0x23FF
        ):
            continue

        # Check whether the requested font or script font genuinely covers this glyph.
        script_path = _profile_script_font(ch)
        if (
            (requested_font_path and _font_covers(requested_font_path, ch))
            or (script_path and _font_covers(script_path, ch))
            or any(_font_covers(fp, ch) for fp in fallback_paths)
        ):
            out.append(ch)
            continue

        # If a styled mathematical letter isn't covered by installed fonts, degrade cleanly to ASCII.
        if "MATHEMATICAL" in unicodedata.name(ch, ""):
            degraded = unicodedata.normalize("NFKC", ch)
            if degraded and all(
                (requested_font_path and _font_covers(requested_font_path, d))
                or any(_font_covers(fp, d) for fp in fallback_paths)
                for d in degraded
            ):
                out.append(degraded)
                continue

        # Otherwise drop the unrenderable glyph so no tofu rectangle can appear.

    cleaned = " ".join("".join(out).split()).strip()
    return cleaned or fallback


class _UnicodeProfileDraw:
    """
    ImageDraw-compatible proxy.

    The explicitly requested font is respected whenever it covers the glyph.
    Script-specific fonts are selected per run with verified cmap coverage.
    """

    def __init__(self, image):
        self._draw = ImageDraw.Draw(image)

    def __getattr__(self, name):
        return getattr(self._draw, name)

    @staticmethod
    def _runs(text):
        text = str(text)
        if not text:
            return []

        runs = []
        start = 0
        previous = None

        for index, ch in enumerate(text):
            key = _profile_script_font(ch) or "__fallback__"
            if previous is None:
                previous = key
                start = index
            elif key != previous:
                runs.append(text[start:index])
                start = index
                previous = key

        runs.append(text[start:])
        return runs

    @staticmethod
    def _is_special_script(ch):
        import unicodedata

        name = unicodedata.name(ch, "")
        return "MATHEMATICAL" in name or "EGYPTIAN HIEROGLYPH" in name

    def _font(self, run, requested_font):
        ch = run[0]
        req_path = getattr(requested_font, "path", None)

        if requested_font is not None and not self._is_special_script(ch):
            if req_path is None or _font_covers(req_path, ch):
                return requested_font

        import unicodedata

        size = getattr(requested_font, "size", 24) or 24
        char_name = unicodedata.name(ch, "")

        if "MATHEMATICAL" in char_name or "EGYPTIAN HIEROGLYPH" in char_name:
            size = int(round(size * 1.38))

        return _profile_font_for_char(ch, size)

    def text(self, xy, text, fill=None, font=None, *args, **kwargs):
        text = str(text)
        if not text:
            return

        x, y = xy
        kwargs = dict(kwargs)
        kwargs.pop("anchor", None)

        for run in self._runs(text):
            run_font = self._font(run, font)
            self._draw.text((x, y), run, fill=fill, font=run_font, *args, **kwargs)
            x += self._draw.textlength(run, font=run_font)

    def textbbox(self, xy, text, font=None, *args, **kwargs):
        text = str(text)
        if not text:
            return (xy[0], xy[1], xy[0], xy[1])

        kwargs = dict(kwargs)
        kwargs.pop("anchor", None)

        total_width = 0.0
        top = 0
        bottom = 0

        for run in self._runs(text):
            run_font = self._font(run, font)
            bbox = self._draw.textbbox((0, 0), run, font=run_font, *args, **kwargs)
            total_width += self._draw.textlength(run, font=run_font)
            top = min(top, bbox[1])
            bottom = max(bottom, bbox[3])

        return (xy[0], xy[1] + top, xy[0] + int(total_width), xy[1] + bottom)


def fit_text(draw, text, font, max_width):
    """Return text unchanged when it fits; otherwise shorten it safely."""
    text = str(text or "").strip()

    if not text:
        return "Student"

    try:
        if draw.textbbox((0, 0), text, font=font)[2] <= max_width:
            return text

        ellipsis = "..."
        candidate = text

        while candidate:
            candidate = candidate[:-1].rstrip()
            test = candidate + ellipsis

            if draw.textbbox((0, 0), test, font=font)[2] <= max_width:
                return test

        return ellipsis
    except Exception:
        return text[:32]


def _profile_card(
    name,
    position,
    total_players,
    points,
    accuracy,
    answered,
    correct,
    wrong,
    quizzes,
    best_score,
    average_score,
    perfect_quizzes,
    current_rank,
    next_rank,
    points_needed,
    progress,
    level_emoji="",
    level_color="#2DD4BF",
    *,
    weekly_rank=0,
    weekly_total_players=0,
    weekly_points=0,
    weekly_accuracy=0,
    weekly_speed=None,
    today_points=0,
    current_streak=0,
    best_streak=0,
    rival_name=None,
    rival_rank=None,
    rival_points=None,
    rival_gap=None,
    avatar_bytes=None,
):
    """
    Premium NEET / Academic Dark Dashboard profile card renderer (1107x1536).

    - Uses only live statistics passed from profile_command().
    - Supersamples rings, progress bar, and vector icons for razor-sharp mobile display.
    - Enforces safe Termux / Android / Linux font fallbacks and zero-tofu glyph filtering.
    """
    from PIL import ImageFilter

    W, H = 1107, 1536

    # =========================================================
    # FONT RESOLUTION (Termux -> Project -> Android -> Linux)
    # =========================================================
    font_regular_path = (
        _profile_project_font("Roboto-Regular.ttf")
        or _profile_pick_font(
            "roboto-regular",
            "robotostatic-regular",
            "notosans-regular",
            "dejavusans.ttf",
            "liberationsans-regular",
            "googlesans-regular",
        )
    )
    font_bold_path = (
        _profile_project_font("Roboto-Bold.ttf")
        or _profile_pick_font(
            "roboto-bold",
            "robotostatic-bold",
            "notosans-bold",
            "dejavusans-bold.ttf",
            "liberationsans-bold",
            "googlesans-bold",
        )
        or font_regular_path
    )
    satisfy_path = _profile_project_font("Satisfy-Regular.ttf")

    def get_font(size, bold=False):
        path = font_bold_path if bold else font_regular_path
        if path and os.path.isfile(path):
            try:
                return ImageFont.truetype(path, int(size))
            except Exception:
                pass
        return _profile_font_for_char("A", int(size))

    # =========================================================
    # DYNAMIC COLORFUL DARK THEMES (CHANGES ON EVERY /profile)
    # =========================================================
    import random

    _THEMES = (
        # 0: Ocean Cyan & Teal
        {
            "bg_top": (9, 21, 42), "bg_mid": (6, 15, 31), "bg_bot": (4, 9, 20),
            "card_bg": (13, 27, 48, 242), "card_elev": (16, 33, 59, 246),
            "card_border": (34, 62, 102, 220), "specular": (125, 211, 252, 46),
            "glow1": (20, 184, 166, 48), "glow2": (37, 99, 235, 40), "glow3": (14, 165, 233, 24),
            "grad_l": (56, 189, 248, 235), "grad_m": (45, 212, 191, 238), "grad_r": (59, 130, 246, 230),
            "bar_s": (37, 99, 235, 255), "bar_e": (45, 212, 191, 255),
            "ring_s": (56, 189, 248), "ring_e": (52, 211, 153),
            "accent1": "#38BDF8", "accent2": "#2DD4BF", "accent3": "#3B82F6",
            "chip_bg": "#142947", "chip_muted_bg": "#0B1628", "chip_muted_border": "#1C3150",
        },
        # 1: Royal Violet & Electric Cyan
        {
            "bg_top": (24, 14, 48), "bg_mid": (15, 10, 34), "bg_bot": (8, 6, 20),
            "card_bg": (24, 18, 50, 242), "card_elev": (30, 22, 62, 246),
            "card_border": (68, 48, 122, 220), "specular": (196, 181, 253, 46),
            "glow1": (139, 92, 246, 52), "glow2": (236, 72, 153, 38), "glow3": (56, 189, 248, 24),
            "grad_l": (167, 139, 250, 235), "grad_m": (232, 121, 249, 238), "grad_r": (56, 189, 248, 230),
            "bar_s": (124, 58, 237, 255), "bar_e": (232, 121, 249, 255),
            "ring_s": (167, 139, 250), "ring_e": (56, 189, 248),
            "accent1": "#C084FC", "accent2": "#38BDF8", "accent3": "#A855F7",
            "chip_bg": "#261B4A", "chip_muted_bg": "#15102B", "chip_muted_border": "#362761",
        },
        # 2: Emerald Forest & Mint Glow
        {
            "bg_top": (7, 30, 32), "bg_mid": (5, 20, 24), "bg_bot": (3, 11, 15),
            "card_bg": (10, 32, 37, 242), "card_elev": (13, 40, 46, 246),
            "card_border": (27, 82, 88, 220), "specular": (110, 231, 183, 46),
            "glow1": (16, 185, 129, 48), "glow2": (20, 184, 166, 40), "glow3": (56, 189, 248, 22),
            "grad_l": (52, 211, 153, 235), "grad_m": (45, 212, 191, 238), "grad_r": (56, 189, 248, 230),
            "bar_s": (5, 150, 105, 255), "bar_e": (45, 212, 191, 255),
            "ring_s": (52, 211, 153), "ring_e": (56, 189, 248),
            "accent1": "#34D399", "accent2": "#2DD4BF", "accent3": "#10B981",
            "chip_bg": "#10353B", "chip_muted_bg": "#081C21", "chip_muted_border": "#194850",
        },
        # 3: Sunset Coral & Amber Gold
        {
            "bg_top": (38, 15, 32), "bg_mid": (24, 11, 24), "bg_bot": (13, 7, 15),
            "card_bg": (37, 19, 36, 242), "card_elev": (46, 24, 44, 246),
            "card_border": (104, 48, 86, 220), "specular": (253, 186, 116, 46),
            "glow1": (244, 63, 94, 46), "glow2": (245, 158, 11, 38), "glow3": (168, 85, 247, 24),
            "grad_l": (251, 113, 133, 235), "grad_m": (251, 146, 60, 238), "grad_r": (250, 204, 21, 230),
            "bar_s": (225, 29, 72, 255), "bar_e": (251, 191, 36, 255),
            "ring_s": (251, 113, 133), "ring_e": (251, 191, 36),
            "accent1": "#FB7185", "accent2": "#FBBF24", "accent3": "#F97316",
            "chip_bg": "#3A1E36", "chip_muted_bg": "#211120", "chip_muted_border": "#572D50",
        },
        # 4: Neon Sapphire & Pink Pulse
        {
            "bg_top": (12, 18, 48), "bg_mid": (9, 13, 35), "bg_bot": (5, 8, 22),
            "card_bg": (16, 23, 56, 242), "card_elev": (21, 30, 68, 246),
            "card_border": (49, 64, 132, 220), "specular": (147, 197, 253, 46),
            "glow1": (59, 130, 246, 50), "glow2": (236, 72, 153, 40), "glow3": (45, 212, 191, 24),
            "grad_l": (96, 165, 250, 235), "grad_m": (192, 132, 252, 238), "grad_r": (244, 114, 182, 230),
            "bar_s": (59, 130, 246, 255), "bar_e": (244, 114, 182, 255),
            "ring_s": (96, 165, 250), "ring_e": (244, 114, 182),
            "accent1": "#60A5FA", "accent2": "#F472B6", "accent3": "#818CF8",
            "chip_bg": "#1A2557", "chip_muted_bg": "#0D1330", "chip_muted_border": "#2B3A7A",
        },
    )
    _T = random.choice(_THEMES)

    BG_TOP = _T["bg_top"]
    BG_MID = _T["bg_mid"]
    BG_BOT = _T["bg_bot"]

    WHITE = "#F8FAFC"
    TEXT_SOFT = "#CBD5E1"
    MUTED = "#94A3B8"
    MUTED2 = "#64748B"

    CARD_BG = _T["card_bg"]
    CARD_BG_ELEV = _T["card_elev"]
    CARD_BORDER = _T["card_border"]
    CARD_SPECULAR = _T["specular"]

    CHIP_BG = _T["chip_bg"]
    CHIP_MUTED_BG = _T["chip_muted_bg"]
    CHIP_MUTED_BORDER = _T["chip_muted_border"]

    CYAN = _T["accent1"]
    BLUE = _T["accent3"]
    TEAL = _T["accent2"]
    EMERALD = "#34D399"
    AMBER = "#FBBF24"

    TIER_ACCENTS = {
        "BRONZE": ("#E5A168", "#2B221E"),
        "SILVER": ("#CBD5E1", "#1B293E"),
        "GOLD": ("#FBBF24", "#292519"),
        "PLATINUM": ("#38BDF8", "#102C44"),
        "MASTER": ("#2DD4BF", "#0E2E37"),
    }

    # =========================================================
    # BACKGROUND — FAST GRADIENT + AMBIENT GLOW + SUBTLE GRID
    # =========================================================
    strip = Image.new("RGB", (1, H))
    strip_px = strip.load()
    mid_y = int(H * 0.48)
    for yy in range(H):
        if yy <= mid_y:
            t = yy / max(1, mid_y)
            c0, c1 = BG_TOP, BG_MID
        else:
            t = (yy - mid_y) / max(1, H - 1 - mid_y)
            c0, c1 = BG_MID, BG_BOT
        strip_px[0, yy] = (
            int(c0[0] + (c1[0] - c0[0]) * t),
            int(c0[1] + (c1[1] - c0[1]) * t),
            int(c0[2] + (c1[2] - c0[2]) * t),
        )
    canvas = strip.resize((W, H), Image.Resampling.BILINEAR).convert("RGBA")

    # Atmospheric teal, blue, and cyan radial lighting
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((-220, -210, 560, 520), fill=_T["glow1"])
    gdraw.ellipse((560, -160, 1300, 480), fill=_T["glow2"])
    gdraw.ellipse((620, 460, 1280, 1080), fill=_T["glow3"])
    gdraw.ellipse((-180, 980, 520, 1580), fill=_T["glow1"][:3] + (22,))
    glow = glow.filter(ImageFilter.GaussianBlur(95))
    canvas = Image.alpha_composite(canvas, glow)

    # Subtle academic dot matrix in the top backdrop
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(dots)
    for gx in range(28, W, 38):
        for gy in range(24, 520, 38):
            fade = max(0, int(22 * (1.0 - gy / 520.0)))
            if fade > 2:
                ddraw.ellipse((gx - 1, gy - 1, gx + 1, gy + 1), fill=(125, 211, 252, fade))
    canvas = Image.alpha_composite(canvas, dots)

    # =========================================================
    # PREMIUM VECTOR HELPERS (GLASS CARDS, GRADIENTS, 4X RINGS)
    # =========================================================
    def draw_glass_card(box, radius=30, fill=CARD_BG, border=CARD_BORDER, border_w=2, highlight=True):
        x1, y1, x2, y2 = (int(v) for v in box)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        # Soft drop shadow
        ld.rounded_rectangle(
            (x1 + 2, y1 + 8, x2 + 2, y2 + 10),
            radius=radius,
            fill=(2, 6, 15, 95),
        )
        # Card fill & border
        ld.rounded_rectangle(
            (x1, y1, x2, y2),
            radius=radius,
            fill=fill,
            outline=border,
            width=border_w,
        )
        # Top inner specular sheen line
        if highlight:
            ld.line(
                (x1 + radius, y1 + 2, x2 - radius, y1 + 2),
                fill=CARD_SPECULAR,
                width=2,
            )
        nonlocal canvas
        canvas = Image.alpha_composite(canvas, layer)

    def draw_gradient_border_card(box, radius=32, fill=CARD_BG, width=3):
        x1, y1, x2, y2 = (int(v) for v in box)
        bw, bh = x2 - x1, y2 - y1
        # Shadow + fill first
        draw_glass_card(box, radius=radius, fill=fill, border=(30, 58, 95, 160), border_w=1, highlight=True)
        # Crisp cyan -> teal horizontal gradient border via mask
        grad = Image.new("RGBA", (bw, 1))
        gpx = grad.load()
        c_left = _T["grad_l"]
        c_mid = _T["grad_m"]
        c_right = _T["grad_r"]
        for xx in range(bw):
            t = xx / max(1, bw - 1)
            if t < 0.5:
                u = t * 2.0
                col = tuple(int(c_left[k] + (c_mid[k] - c_left[k]) * u) for k in range(4))
            else:
                u = (t - 0.5) * 2.0
                col = tuple(int(c_mid[k] + (c_right[k] - c_mid[k]) * u) for k in range(4))
            gpx[xx, 0] = col
        grad_rect = grad.resize((bw, bh), Image.Resampling.BILINEAR)

        ss = 2
        mask = Image.new("L", (bw * ss, bh * ss), 0)
        md = ImageDraw.Draw(mask)
        md.rounded_rectangle((0, 0, bw * ss - 1, bh * ss - 1), radius=radius * ss, fill=255)
        inset = width * ss
        md.rounded_rectangle(
            (inset, inset, bw * ss - 1 - inset, bh * ss - 1 - inset),
            radius=max(1, (radius - width) * ss),
            fill=0,
        )
        mask = mask.resize((bw, bh), Image.Resampling.LANCZOS)
        grad_rect.putalpha(mask)
        canvas.alpha_composite(grad_rect, (x1, y1))

    def draw_pill_gradient(box, radius, c_start, c_end, vertical=False):
        x1, y1, x2, y2 = (int(v) for v in box)
        bw, bh = max(1, x2 - x1), max(1, y2 - y1)
        if vertical:
            strip_g = Image.new("RGBA", (1, bh))
            px = strip_g.load()
            for yy in range(bh):
                t = yy / max(1, bh - 1)
                px[0, yy] = tuple(int(c_start[k] + (c_end[k] - c_start[k]) * t) for k in range(4))
            grad = strip_g.resize((bw, bh), Image.Resampling.BILINEAR)
        else:
            strip_g = Image.new("RGBA", (bw, 1))
            px = strip_g.load()
            for xx in range(bw):
                t = xx / max(1, bw - 1)
                px[xx, 0] = tuple(int(c_start[k] + (c_end[k] - c_start[k]) * t) for k in range(4))
            grad = strip_g.resize((bw, bh), Image.Resampling.BILINEAR)

        ss = 4
        m = Image.new("L", (bw * ss, bh * ss), 0)
        ImageDraw.Draw(m).rounded_rectangle(
            (0, 0, bw * ss - 1, bh * ss - 1),
            radius=min(radius, min(bw, bh) // 2) * ss,
            fill=255,
        )
        m = m.resize((bw, bh), Image.Resampling.LANCZOS)
        grad.putalpha(m)
        canvas.alpha_composite(grad, (x1, y1))

    def draw_supersampled_ring(cx, cy, radius, stroke_w, pct_val):
        ss = 4
        pad = 24
        size = (radius + stroke_w + pad) * 2
        hi = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hi)
        center = (size * ss) // 2
        r_hi = radius * ss
        sw_hi = stroke_w * ss
        bbox_hi = (center - r_hi, center - r_hi, center + r_hi, center + r_hi)

        # Recessed dark track
        hd.ellipse(bbox_hi, outline=(26, 48, 82, 235), width=sw_hi)
        # Subtle inner ring guide
        inner_r = r_hi - sw_hi // 2 - 14 * ss
        hd.ellipse(
            (center - inner_r, center - inner_r, center + inner_r, center + inner_r),
            outline=(56, 189, 248, 34),
            width=2 * ss,
        )

        pct_clamped = max(0.0, min(100.0, float(pct_val)))
        if pct_clamped > 0:
            import math

            start_deg = -90.0
            sweep = 360.0 * (pct_clamped / 100.0)
            # Segmented smooth color sweep: Cyan -> Teal -> Emerald
            segments = max(12, int(sweep / 3.0))
            for seg in range(segments):
                f0 = seg / segments
                f1 = (seg + 1) / segments
                a0 = start_deg + sweep * f0
                a1 = start_deg + sweep * f1 + 0.6
                rs, re_ = _T["ring_s"], _T["ring_e"]
                col = (
                    int(rs[0] + (re_[0] - rs[0]) * f0),
                    int(rs[1] + (re_[1] - rs[1]) * f0),
                    int(rs[2] + (re_[2] - rs[2]) * f0),
                    255,
                )
                hd.arc(bbox_hi, a0, a1, fill=col, width=sw_hi)

            # Rounded end caps on arc start and end
            cap_r = sw_hi / 2.0
            mid_r = r_hi - sw_hi / 2.0
            for deg, cap_col in (
                (start_deg, _T["ring_s"] + (255,)),
                (start_deg + sweep, _T["ring_e"] + (255,)),
            ):
                rad = math.radians(deg)
                px = center + mid_r * math.cos(rad)
                py = center + mid_r * math.sin(rad)
                hd.ellipse((px - cap_r, py - cap_r, px + cap_r, py + cap_r), fill=cap_col)

        ring_img = hi.resize((size, size), Image.Resampling.LANCZOS)

        # Soft halo glow behind active arc
        if pct_clamped > 0:
            ring_glow = ring_img.filter(ImageFilter.GaussianBlur(10))
            canvas.alpha_composite(ring_glow, (cx - size // 2, cy - size // 2))
        canvas.alpha_composite(ring_img, (cx - size // 2, cy - size // 2))

    # =========================================================
    # PRE-DRAW ALL CARD SURFACES (LAYERED DEPTH)
    # =========================================================
    # 1. Header Card
    draw_glass_card((42, 32, W - 42, 212), radius=32, fill=CARD_BG)

    # Avatar slot geometry (exact center at (130, 122), diameter 146px -> (57, 49, 203, 195))
    av_size = 146
    av_x, av_y = 57, 49
    av_cx, av_cy = av_x + av_size // 2, av_y + av_size // 2

    # Soft themed glow behind avatar
    av_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(av_glow).ellipse(
        (av_cx - 84, av_cy - 84, av_cx + 84, av_cy + 84),
        fill=_T["grad_m"][:3] + (70,),
    )
    av_glow = av_glow.filter(ImageFilter.GaussianBlur(18))
    canvas = Image.alpha_composite(canvas, av_glow)

    # 4x supersampled gradient avatar ring
    ring_d = av_size + 14
    ring_ss = 4
    ring_hi = Image.new("RGBA", (ring_d * ring_ss, ring_d * ring_ss), (0, 0, 0, 0))
    # Horizontal cyan->teal->blue gradient
    r_grad = Image.new("RGBA", (ring_d * ring_ss, 1))
    rgpx = r_grad.load()
    for xx in range(ring_d * ring_ss):
        t = xx / max(1, ring_d * ring_ss - 1)
        gl, gr = _T["grad_l"], _T["grad_r"]
        rgpx[xx, 0] = (
            int(gl[0] + (gr[0] - gl[0]) * t),
            int(gl[1] + (gr[1] - gl[1]) * t),
            int(gl[2] + (gr[2] - gl[2]) * t),
            255,
        )
    r_grad = r_grad.resize((ring_d * ring_ss, ring_d * ring_ss), Image.Resampling.BILINEAR)
    r_mask = Image.new("L", (ring_d * ring_ss, ring_d * ring_ss), 0)
    rmd = ImageDraw.Draw(r_mask)
    rmd.ellipse((0, 0, ring_d * ring_ss - 1, ring_d * ring_ss - 1), fill=255)
    pad_ring = 5 * ring_ss
    rmd.ellipse(
        (pad_ring, pad_ring, ring_d * ring_ss - 1 - pad_ring, ring_d * ring_ss - 1 - pad_ring),
        fill=0,
    )
    r_grad.putalpha(r_mask)
    ring_final = r_grad.resize((ring_d, ring_d), Image.Resampling.LANCZOS)
    canvas.alpha_composite(ring_final, (av_cx - ring_d // 2, av_cy - ring_d // 2))

    # Avatar interior (real photo if passed, else clean initial monogram disc)
    av_pasted = False
    if avatar_bytes:
        try:
            av_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            av_img = ImageOps.fit(av_img, (av_size, av_size), method=Image.Resampling.LANCZOS)
            m_ss = Image.new("L", (av_size * 4, av_size * 4), 0)
            ImageDraw.Draw(m_ss).ellipse((0, 0, av_size * 4 - 1, av_size * 4 - 1), fill=255)
            m_aa = m_ss.resize((av_size, av_size), Image.Resampling.LANCZOS)
            av_img.putalpha(m_aa)
            canvas.alpha_composite(av_img, (av_x, av_y))
            av_pasted = True
        except Exception:
            av_pasted = False

    if not av_pasted:
        disc_ss = Image.new("RGBA", (av_size * 4, av_size * 4), (0, 0, 0, 0))
        ImageDraw.Draw(disc_ss).ellipse(
            (0, 0, av_size * 4 - 1, av_size * 4 - 1),
            fill=(18, 41, 74, 255),
        )
        canvas.alpha_composite(disc_ss.resize((av_size, av_size), Image.Resampling.LANCZOS), (av_x, av_y))

    # 2. Rank Card (Cyan -> Teal -> Blue gradient border, zero pink/rose)
    draw_gradient_border_card((42, 234, W - 42, 486), radius=34, fill=CARD_BG, width=3)

    # 3. Total Score + Accuracy Hero Card
    draw_glass_card((42, 508, W - 42, 836), radius=34, fill=CARD_BG_ELEV)
    draw_supersampled_ring(860, 672, 112, 18, max(0.0, min(100.0, float(accuracy or 0))))

    # 4. Four Stat Cards Row (taller 182px for clean mobile spacing)
    cards_y1, cards_y2 = 858, 1040
    left_m, right_m, card_gap = 42, W - 42, 18
    card_w = (right_m - left_m - (card_gap * 3)) // 4
    card_top_accents = [
        ((56, 189, 248, 255), (59, 130, 246, 255)),   # THIS WEEK: Cyan->Blue
        ((52, 211, 153, 255), (45, 212, 191, 255)),   # WEEK ACC: Emerald->Teal
        ((56, 189, 248, 255), (45, 212, 191, 255)),   # AVG SPEED: Cyan->Teal
        ((251, 191, 36, 255), (245, 158, 11, 255)),   # TODAY: Amber->Gold
    ]
    for idx in range(4):
        cx1 = left_m + idx * (card_w + card_gap)
        cx2 = cx1 + card_w
        draw_glass_card((cx1, cards_y1, cx2, cards_y2), radius=24, fill=CARD_BG)
        draw_pill_gradient(
            (cx1 + 28, cards_y1 + 2, cx1 + 94, cards_y1 + 6),
            radius=2,
            c_start=card_top_accents[idx][0],
            c_end=card_top_accents[idx][1],
            vertical=False,
        )

    # 5. Level Progress Card
    prog_y1, prog_y2 = 1062, 1298
    draw_glass_card((42, prog_y1, W - 42, prog_y2), radius=32, fill=CARD_BG_ELEV)
    draw_pill_gradient(
        (42, prog_y1 + 30, 50, prog_y2 - 30),
        radius=4,
        c_start=_T["bar_e"],
        c_end=_T["bar_s"],
        vertical=True,
    )

    # Genuine visual progress bar (4x supersampled capsule with Blue->Cyan->Teal fill)
    pct = max(0, min(100, int(progress or 0)))
    bar_x1, bar_y1, bar_x2, bar_y2 = 82, prog_y1 + 150, W - 82, prog_y1 + 184
    bar_w = bar_x2 - bar_x1
    bar_h = bar_y2 - bar_y1

    # Track capsule
    track_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(track_layer).rounded_rectangle(
        (bar_x1, bar_y1, bar_x2, bar_y2),
        radius=bar_h // 2,
        fill=(9, 20, 38, 255),
        outline=(30, 56, 94, 235),
        width=2,
    )
    canvas = Image.alpha_composite(canvas, track_layer)

    if pct > 0:
        fill_w = max(bar_h, int(round(bar_w * (pct / 100.0))))
        fill_w = min(bar_w, fill_w)
        # Soft glow under progress fill
        p_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(p_glow).rounded_rectangle(
            (bar_x1, bar_y1 - 2, bar_x1 + fill_w, bar_y2 + 2),
            radius=bar_h // 2,
            fill=(45, 212, 191, 90),
        )
        p_glow = p_glow.filter(ImageFilter.GaussianBlur(10))
        canvas = Image.alpha_composite(canvas, p_glow)
        draw_pill_gradient(
            (bar_x1, bar_y1, bar_x1 + fill_w, bar_y2),
            radius=bar_h // 2,
            c_start=_T["bar_s"],
            c_end=_T["bar_e"],
            vertical=False,
        )

    # 6. Weekly Rival / Standing Card
    riv_y1, riv_y2 = 1320, 1492
    draw_glass_card((42, riv_y1, W - 42, riv_y2), radius=32, fill=CARD_BG)
    draw_pill_gradient(
        (42, riv_y1 + 28, 50, riv_y2 - 28),
        radius=4,
        c_start=_T["grad_l"][:3] + (255,),
        c_end=_T["grad_m"][:3] + (255,),
        vertical=True,
    )

    # Flatten to RGB for crisp typography pass
    img = canvas.convert("RGB")
    draw = _UnicodeProfileDraw(img)

    def rounded(draw_obj, box, radius, fill, outline=None, width=1):
        draw_obj.rounded_rectangle(
            tuple(int(v) for v in box),
            radius=int(radius),
            fill=fill,
            outline=outline,
            width=int(width),
        )

    def text_width(draw_obj, text_val, font):
        bbox = draw_obj.textbbox((0, 0), str(text_val), font=font)
        return max(0, bbox[2] - bbox[0])

    def centered(draw_obj, cx, cy, text_val, font, fill):
        text_str = str(text_val)
        bbox = draw_obj.textbbox((0, 0), text_str, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw_obj.text(
            (float(cx) - tw / 2, float(cy) - th / 2 - bbox[1]),
            text_str,
            font=font,
            fill=fill,
        )

    def fit_font_size(text_val, max_w, start_sz, min_sz=24, bold=True):
        sz = start_sz
        while sz > min_sz:
            f = get_font(sz, bold)
            if text_width(draw, text_val, f) <= max_w:
                return f
            sz -= 4
        return get_font(min_sz, bold)

    # =========================================================
    # TYPOGRAPHY
    # =========================================================
    if satisfy_path and os.path.isfile(satisfy_path):
        f_name = ImageFont.truetype(satisfy_path, 56)
        name_font_path = satisfy_path
    else:
        f_name = get_font(48, True)
        name_font_path = font_bold_path

    f_label = get_font(27, True)
    f_small = get_font(26)
    f_medium = get_font(40, True)
    f_tiny = get_font(23)

    # =========================================================
    # 1. HEADER TEXT & TIER BADGE
    # =========================================================
    clean_name = _sanitize_renderable_text(safe_name(name), name_font_path, "Student")
    display_name = fit_text(draw, clean_name, f_name, 780)

    # If avatar wasn't available, draw crisp centered monogram inside disc
    if not av_pasted:
        initial = next((c.upper() for c in clean_name if c.isalnum()), "S")
        centered(draw, av_cx, av_cy - 2, initial, get_font(60, True), CYAN)

    pill_x1, pill_y1 = 236, 144
    name_y = 34
    nb_chk = draw.textbbox((236, name_y), display_name, font=f_name)
    if nb_chk[3] > pill_y1 - 14:
        name_y = max(24, name_y - (nb_chk[3] - (pill_y1 - 14)))
    draw.text((236, name_y), display_name, font=f_name, fill=WHITE)

    _Q_TIERS = (
        ("BRONZE", 0, 100, 1),
        ("SILVER", 100, 300, 2),
        ("GOLD", 300, 700, 3),
        ("PLATINUM", 700, 1000, 4),
        ("SAPPHIRE", 1000, 1500, 5),
        ("EMERALD", 1500, 2000, 6),
        ("RUBY", 2000, 2500, 7),
        ("DIAMOND", 2500, 3000, 8),
        ("CHAMPION", 3000, 5000, 9),
        ("GRANDMASTER", 5000, None, 10),
    )
    ans_q = int(answered or 0)
    _cur_tier = _Q_TIERS[0]
    for _t_item in _Q_TIERS:
        if ans_q >= _t_item[1]:
            _cur_tier = _t_item
        else:
            break
    _t_name, _t_floor, _t_ceil, _t_num = _cur_tier

    tier_key = str(_t_name or current_rank or "BRONZE").upper()
    tier_title = tier_key.title()
    tier_accent, tier_bg = TIER_ACCENTS.get(tier_key, (TEAL, CHIP_BG))
    f_tier = get_font(28, True)
    f_tier_sub = get_font(22, True)
    tier_w = text_width(draw, tier_title, f_tier)
    pill_x2 = pill_x1 + tier_w + 72
    pill_y2 = pill_y1 + 48
    pill_cy = (pill_y1 + pill_y2) // 2
    rounded(draw, (pill_x1, pill_y1, pill_x2, pill_y2), 24, tier_bg, outline=tier_accent, width=2)
    draw.ellipse((pill_x1 + 20, pill_cy - 7, pill_x1 + 34, pill_cy + 7), fill=tier_accent)
    tb = draw.textbbox((0, 0), tier_title, font=f_tier)
    draw.text((pill_x1 + 46, pill_cy - (tb[3] - tb[1]) / 2 - tb[1]), tier_title, font=f_tier, fill=WHITE)
    lvl_badge_txt = f"LVL {_t_num}/10"
    lb = draw.textbbox((0, 0), lvl_badge_txt, font=f_tier_sub)
    draw.text((pill_x2 + 18, pill_cy - (lb[3] - lb[1]) / 2 - lb[1]), lvl_badge_txt, font=f_tier_sub, fill=CYAN)

    # =========================================================
    # 2. RANK PANEL CONTENT
    # =========================================================
    draw.line((553, 264, 553, 412), fill="#1F3659", width=2)

    # Group Rank (left) — large bold number with '#' anchored at bottom-left
    draw.ellipse((84, 266, 94, 276), fill=TEAL)
    draw.text((106, 255), "GROUP RANK", font=f_label, fill=CYAN)
    group_val = int(position or 0)
    rank_baseline_y = 404
    if group_val > 0:
        g_digits = str(group_val)
        f_hash = get_font(54, True)
        f_num = fit_font_size(g_digits, 255, 126, 68, bold=True)
        hb = draw.textbbox((0, 0), "#", font=f_hash)
        nb = draw.textbbox((0, 0), g_digits, font=f_num)
        hw = hb[2] - hb[0]
        nw = nb[2] - nb[0]
        # Place '#' at bottom-left of the big rank number
        hash_y = rank_baseline_y - hb[3] - 2
        num_y = rank_baseline_y - nb[3]
        draw.text((84, hash_y), "#", font=f_hash, fill=TEAL)
        draw.text((84 + hw + 6, num_y), g_digits, font=f_num, fill=WHITE)
        g_rank_w = hw + 6 + nw
    else:
        f_dash = get_font(104, True)
        db = draw.textbbox((0, 0), "—", font=f_dash)
        draw.text((84, rank_baseline_y - db[3]), "—", font=f_dash, fill=WHITE)
        g_rank_w = db[2] - db[0]

    g_total = f"of {int(total_players or 0)}"
    gtb = draw.textbbox((0, 0), g_total, font=f_small)
    g_total_x = min(522 - (gtb[2] - gtb[0]), 84 + g_rank_w + 18)
    draw.text((g_total_x, rank_baseline_y - gtb[3] - 4), g_total, font=f_small, fill=MUTED)

    # Weekly Rank (right) — large bold number with '#' anchored at bottom-left
    draw.ellipse((596, 266, 606, 276), fill=CYAN)
    draw.text((618, 255), "WEEKLY RANK", font=f_label, fill=CYAN)
    week_val = int(weekly_rank or 0)
    if week_val > 0:
        w_digits = str(week_val)
        f_hash = get_font(54, True)
        f_num = fit_font_size(w_digits, 255, 126, 68, bold=True)
        whb = draw.textbbox((0, 0), "#", font=f_hash)
        wnb = draw.textbbox((0, 0), w_digits, font=f_num)
        whw = whb[2] - whb[0]
        wnw = wnb[2] - wnb[0]
        draw.text((596, rank_baseline_y - whb[3] - 2), "#", font=f_hash, fill=CYAN)
        draw.text((596 + whw + 6, rank_baseline_y - wnb[3]), w_digits, font=f_num, fill=WHITE)
        w_rank_w = whw + 6 + wnw
    else:
        f_dash = get_font(104, True)
        db = draw.textbbox((0, 0), "—", font=f_dash)
        draw.text((596, rank_baseline_y - db[3]), "—", font=f_dash, fill=WHITE)
        w_rank_w = db[2] - db[0]

    w_total = f"of {int(weekly_total_players or 0)}"
    wtb = draw.textbbox((0, 0), w_total, font=f_small)
    w_total_x = min(1030 - (wtb[2] - wtb[0]), 596 + w_rank_w + 18)
    draw.text((w_total_x, rank_baseline_y - wtb[3] - 4), w_total, font=f_small, fill=MUTED)

    # Rank footer bar
    draw.line((84, 428, W - 84, 428), fill="#1D3354", width=2)
    draw.text((84, 442), "Quiz Performance", font=f_tiny, fill=MUTED2)
    meta_right = f"Quizzes: {int(quizzes or 0)}  ·  Best: {int(best_score or 0):,}"
    draw.text((W - 84 - text_width(draw, meta_right, f_tiny), 442), meta_right, font=f_tiny, fill=MUTED)

    # =========================================================
    # 3. TOTAL SCORE + ACCURACY RING + STREAK
    # =========================================================
    draw.text((84, 536), "TOTAL SCORE", font=f_label, fill=CYAN)

    score_text = f"{int(points or 0):,}"
    score_font = fit_font_size(score_text, 490, 154, 78, bold=True)
    score_baseline_y = 712
    sb0 = draw.textbbox((0, 0), score_text, font=score_font)
    score_y = score_baseline_y - sb0[3]
    draw.text((80, score_y), score_text, font=score_font, fill=WHITE)
    sb = draw.textbbox((80, score_y), score_text, font=score_font)
    f_pts = get_font(42, True)
    pb = draw.textbbox((0, 0), "pts", font=f_pts)
    pts_y = score_baseline_y - pb[3] - 4
    draw.text((sb[2] + 16, pts_y), "pts", font=f_pts, fill=TEAL)

    # Accuracy Ring center typography
    acc = max(0.0, min(100.0, float(accuracy or 0)))
    centered(draw, 860, 646, f"{acc:.0f}%", get_font(54, True), WHITE)
    centered(draw, 860, 698, "ACCURACY", get_font(21, True), MUTED)
    centered(draw, 860, 732, f"{int(correct or 0)}/{int(answered or 0)}", get_font(25, True), TEAL)

    # Streak Pill (visually subtle when 0-day streak, vibrant when active)
    streak_days = int(current_streak or 0)
    streak_text = f"{streak_days}-day streak"
    if int(best_streak or 0) > 0:
        streak_text += f"  ·  best {int(best_streak)}"
    streak_text = fit_text(draw, streak_text, f_small, 470)

    is_active_streak = streak_days > 0
    s_fill = "#132947" if is_active_streak else CHIP_MUTED_BG
    s_outline = CYAN if is_active_streak else CHIP_MUTED_BORDER
    s_text_col = WHITE if is_active_streak else MUTED2
    flame_outer = AMBER if is_active_streak else "#475569"
    flame_inner = "#FEF08A" if is_active_streak else "#64748B"

    s_pill_w = max(250, min(540, text_width(draw, streak_text, f_small) + 78))
    rounded(draw, (84, 744, 84 + s_pill_w, 798), 27, s_fill, outline=s_outline, width=2)

    fx, fy = 118, 771
    draw.polygon(
        [
            (fx, fy + 10),
            (fx - 7, fy + 2),
            (fx - 4, fy - 8),
            (fx + 1, fy - 17),
            (fx + 5, fy - 7),
            (fx + 10, fy - 1),
            (fx + 8, fy + 7),
            (fx + 3, fy + 12),
        ],
        fill=flame_outer,
    )
    draw.ellipse((fx - 3, fy - 1, fx + 4, fy + 7), fill=flame_inner)
    draw.text((144, 756), streak_text, font=f_small, fill=s_text_col)

    # =========================================================
    # 4. FOUR STAT CARDS CONTENT
    # =========================================================
    stat_cards = [
        ("THIS WEEK", f"{int(weekly_points or 0):,}", "points", WHITE),
        (
            "WEEK ACCURACY",
            f"{float(weekly_accuracy or 0):.0f}%",
            f"{int(correct or 0)}/{int(answered or 0)} correct"
            if int(answered or 0) > 0
            else "0/0 correct",
            EMERALD,
        ),
        (
            "AVG SPEED",
            f"{int(round(float(weekly_speed)))}s"
            if weekly_speed is not None
            else "—",
            "per question",
            CYAN,
        ),
        ("TODAY", f"{int(today_points or 0):,}", "points", AMBER),
    ]

    for idx, (lbl, val, sub, val_col) in enumerate(stat_cards):
        cx1 = left_m + idx * (card_w + card_gap)
        lbl_font = fit_font_size(lbl, card_w - 40, 22, 18, bold=True)
        val_font = fit_font_size(val, card_w - 40, 56, 32, bold=True)
        sub_font = fit_font_size(sub, card_w - 40, 22, 17, bold=False)

        draw.text((cx1 + 22, cards_y1 + 24), lbl, font=lbl_font, fill=MUTED)
        vb = draw.textbbox((0, 0), val, font=val_font)
        draw.text((cx1 + 22, cards_y1 + 114 - vb[3]), val, font=val_font, fill=val_col)
        draw.text((cx1 + 22, cards_y1 + 138), sub, font=sub_font, fill=MUTED2)

    # =========================================================
    # 5. LEVEL PROGRESS CONTENT (QUESTION-BASED 10 LEVELS)
    # =========================================================
    draw.text((82, prog_y1 + 32), f"LEVEL PROGRESS · LVL {_t_num}/10", font=f_label, fill=CYAN)

    if _t_ceil is not None:
        q_rem = max(0, _t_ceil - ans_q)
        q_pct = max(0, min(100, round(((ans_q - _t_floor) / max(1, _t_ceil - _t_floor)) * 100)))
    else:
        q_rem = 0
        q_pct = 100

    pct_label = f"{q_pct}%"
    f_pct = get_font(28, True)
    pct_w = text_width(draw, pct_label, f_pct)
    pct_x2 = W - 82
    pct_x1 = pct_x2 - max(92, pct_w + 38)
    rounded(draw, (pct_x1, prog_y1 + 24, pct_x2, prog_y1 + 70), 23, "#122B49", outline=TEAL, width=2)
    centered(draw, (pct_x1 + pct_x2) // 2, prog_y1 + 47, pct_label, f_pct, TEAL)

    if _t_num < len(_Q_TIERS):
        _next_t = _Q_TIERS[_t_num]
        next_title = _next_t[0].title()
        prog_main = f"{q_rem:,} questions to {next_title}"
        draw.text((82, prog_y1 + 84), prog_main, font=get_font(38, True), fill=WHITE)
        f_route = get_font(23, True)
        from_lbl = f"L{_t_num} {tier_title}"
        to_lbl = f"L{_t_num + 1} {next_title}"
        w_from = text_width(draw, from_lbl, f_route)
        w_to = text_width(draw, to_lbl, f_route)
        arrow_span = 34
        total_route_w = w_from + arrow_span + w_to
        if 82 + text_width(draw, prog_main, get_font(38, True)) + 24 < W - 82 - total_route_w:
            rx = W - 82 - total_route_w
            ry = prog_y1 + 96
            draw.text((rx, ry), from_lbl, font=f_route, fill=MUTED)
            ax1 = rx + w_from + 9
            ax2 = ax1 + 15
            ay = ry + 13
            draw.line((ax1, ay, ax2, ay), fill=TEAL, width=3)
            draw.polygon([(ax2 + 3, ay), (ax2 - 4, ay - 5), (ax2 - 4, ay + 5)], fill=TEAL)
            draw.text((rx + w_from + arrow_span, ry), to_lbl, font=f_route, fill=CYAN)
    else:
        draw.text((82, prog_y1 + 84), f"MAX LEVEL · {tier_title}", font=get_font(38, True), fill=WHITE)

    # Subtle progress bar scale captions below bar (strictly questions)
    draw.text((82, bar_y2 + 12), f"{ans_q:,} Q answered", font=f_tiny, fill=MUTED2)
    if _t_ceil is not None:
        goal_str = f"Goal: {_t_ceil:,} Q"
        draw.text((W - 82 - text_width(draw, goal_str, f_tiny), bar_y2 + 12), goal_str, font=f_tiny, fill=MUTED2)
    else:
        max_str = "MAX LEVEL REACHED"
        draw.text((W - 82 - text_width(draw, max_str, f_tiny), bar_y2 + 12), max_str, font=f_tiny, fill=TEAL)

    # =========================================================
    # 6. WEEKLY RIVAL / STANDING CONTENT (NON-OVERLAPPING 2-ROW)
    # =========================================================
    if rival_name and rival_gap is not None and rival_rank:
        draw.text(
            (82, riv_y1 + 28),
            f"CATCH THE #{int(rival_rank)} SPOT THIS WEEK",
            font=f_label,
            fill=CYAN,
        )

        gap_label = f"{int(rival_gap):,} pts to pass"
        f_gap = get_font(28, True)
        gap_w = text_width(draw, gap_label, f_gap)
        gp_x2 = W - 82
        gp_x1 = gp_x2 - max(220, gap_w + 48)
        gp_y1, gp_y2 = riv_y1 + 86, riv_y1 + 140
        rounded(draw, (gp_x1, gp_y1, gp_x2, gp_y2), 27, "#1F2633", outline=AMBER, width=2)
        centered(draw, (gp_x1 + gp_x2) // 2, (gp_y1 + gp_y2) // 2, gap_label, f_gap, AMBER)

        rival_clean = _sanitize_renderable_text(safe_name(rival_name), font_bold_path, "Rival")
        max_rival_w = max(200, gp_x1 - 82 - 28)
        f_rival = get_font(38, True)
        rival_display = fit_text(draw, rival_clean, f_rival, max_rival_w)
        rb = draw.textbbox((0, 0), rival_display, font=f_rival)
        riv_cy = (gp_y1 + gp_y2) // 2
        draw.text((82, riv_cy - (rb[3] - rb[1]) / 2 - rb[1]), rival_display, font=f_rival, fill=WHITE)
    else:
        draw.text((82, riv_y1 + 30), "WEEKLY STANDING", font=f_label, fill=CYAN)
        if int(weekly_rank or 0) == 1:
            standing_msg = "You are currently #1 this week."
            standing_col = EMERALD
        else:
            standing_msg = "Keep playing to move up this week."
            standing_col = TEXT_SOFT
        draw.text((82, riv_y1 + 92), standing_msg, font=get_font(36, True), fill=standing_col)

    return img


def _profile_caption(section, st):
    if section == "overview":
        return f"<b>⚪ Overview</b>\n\n👤 <b>{st['name']}</b>\n🏆 Rank: <b>#{st['position'] or '—'}</b> of {st['total_players']}\n⭐ Points: <b>{st['points']}</b>\n🎯 Accuracy: <b>{st['accuracy']:.1f}%</b>\n📝 Questions: <b>{st['answered']}</b>  •  Quizzes: <b>{st['quizzes']}</b>"
    if section == "activity":
        return f"<b>📋 Activity</b>\n\n📝 Questions: <b>{st['answered']}</b>\n✅ Correct: <b>{st['correct']}</b>\n🙂‍↔️ Wrong: <b>{st['wrong']}</b>\n🏆 Best score: <b>{st['best']}</b>"
    if section == "subjects": return "<b>Subjects</b>\n\nSubject-level tracking is connected to your quiz history."
    if section == "weekly": return "<b>📊 Weekly Status</b>\n\nWeekly activity can be expanded from your recorded quiz attempts."
    if section == "analytics": return f"<b>📈 Subject Analytics</b>\n\n🎯 Overall accuracy: <b>{st['accuracy']:.1f}%</b>\n📝 Answered: <b>{st['answered']}</b>"
    if section == "weak": return "<b>🎯 Weak Topics</b>\n\nWeak-topic analysis will be based on your incorrect question history."
    if section == "wrong": return f"<b>📕 Wrong-Answer Book</b>\n\n🙂‍↔️ Wrong answers recorded: <b>{st['wrong']}</b>"
    if section == "tips": return "<b>💡 Tips to Improve</b>\n\nReview incorrect questions, revise weak chapters, then retest."
    if section == "goals": return "<b>🚩 Goals</b>\n\n🎯 Build accuracy and maintain regular quiz activity."
    return f"<b>📉 Long-Term Dashboard</b>\n\n⭐ Points: <b>{st['points']}</b>\n🎯 Accuracy: <b>{st['accuracy']:.1f}%</b>\n📝 Questions: <b>{st['answered']}</b>"

async def profile_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Show the current user's Cosmic Profile for the current group."""
    message = update.effective_message
    telegram_user = update.effective_user
    chat = update.effective_chat

    if message is None or telegram_user is None or chat is None:
        return

    user_id = telegram_user.id
    group_id = int(chat.id)

    # ---------------------------------------------------------
    # GROUP PROFILE TOGGLE
    # /profileoff must actually disable /profile
    # ---------------------------------------------------------
    async with SessionLocal() as session:
        profile_result = await session.execute(
            select(Group.profile_enabled).where(Group.id == group_id)
        )
        profile_enabled = profile_result.scalar_one_or_none()

    # If the group is not registered or explicitly disabled,
    # /profile stays unavailable.
    if profile_enabled is not True:
        return

    async with SessionLocal() as session:
        # ---------------------------------------------------------
        # Current user's quiz statistics
        # ---------------------------------------------------------
        attempt_filter = (
            QuizAttempt.user_id == user_id,
            Quiz.target_chat_id == group_id,
            QuizRun.status == "finished",
        )

        stats_result = await session.execute(
            select(
                func.count(QuizAttempt.id),
                func.coalesce(func.sum(QuizAttempt.score), 0),
            )
            .join(
                QuizRun,
                QuizRun.id == QuizAttempt.quiz_run_id,
            )
            .join(
                Quiz,
                Quiz.id == QuizRun.quiz_id,
            )
            .where(*attempt_filter)
        )

        total_quizzes, total_points = stats_result.one()

        # PROFILE_DRIP_ALLTIME_PATCH_V1
        # Add group-scoped Drip Practice stats without changing quiz counts.
        try:
            drip_user_result = await session.execute(
                text("""
                    SELECT
                        COALESCE(SUM(a.points), 0) AS points,
                        COUNT(*) AS answered,
                        COALESCE(SUM(
                            CASE WHEN a.is_correct = 1 THEN 1 ELSE 0 END
                        ), 0) AS correct
                    FROM drip_poll_answers AS a
                    JOIN drip_poll_tracking AS t
                      ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                    WHERE t.chat_id = :chat_id
                      AND a.user_id = :user_id
                """),
                {"chat_id": group_id, "user_id": user_id},
            )
            drip_user_stats = drip_user_result.mappings().one()
            total_points = int(total_points or 0) + int(
                drip_user_stats["points"] or 0
            )
            drip_answered = int(drip_user_stats["answered"] or 0)
            drip_correct = int(drip_user_stats["correct"] or 0)
        except Exception as exc:
            if "no such table" in str(exc).lower():
                drip_answered = 0
                drip_correct = 0
            else:
                raise

        # All-Day Quiz profile stats. Wallet-applied points match /richest;
        # keep its answer counters separate from Drip Practice until the
        # combined overall question totals are calculated below.
        all_day_answered = 0
        all_day_correct = 0
        try:
            all_day_stats_result = await session.execute(text("""
                SELECT
                    COALESCE((
                        SELECT SUM(e.applied_delta)
                        FROM points_wallet_events e
                        WHERE e.chat_id = :chat_id
                          AND e.user_id = :user_id
                          AND e.source_type = 'all_day_quiz'
                    ), 0) AS points,
                    COUNT(a.poll_id) AS answered,
                    COALESCE(SUM(CASE WHEN a.is_correct = 1 THEN 1 ELSE 0 END), 0) AS correct
                FROM all_day_quiz_answers a
                JOIN all_day_quiz_poll_tracking p ON p.poll_id = a.poll_id
                WHERE p.chat_id = :chat_id AND a.user_id = :user_id
            """), {"chat_id": group_id, "user_id": user_id})
            all_day_stats = all_day_stats_result.mappings().one()
            total_points = int(total_points or 0) + int(all_day_stats["points"] or 0)
            all_day_answered = int(all_day_stats["answered"] or 0)
            all_day_correct = int(all_day_stats["correct"] or 0)
        except Exception as exc:
            if "no such table" not in str(exc).lower():
                raise

        # ---------------------------------------------------------
        # Question statistics
        # ---------------------------------------------------------
        response_result = await session.execute(
            select(
                func.count(QuestionResponse.id),
                func.coalesce(
                    func.sum(
                        case(
                            (QuestionResponse.is_correct.is_(True), 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (QuestionResponse.is_correct.is_(False), 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .join(
                QuizAttempt,
                QuizAttempt.id == QuestionResponse.attempt_id,
            )
            .join(
                QuizRun,
                QuizRun.id == QuizAttempt.quiz_run_id,
            )
            .join(
                Quiz,
                Quiz.id == QuizRun.quiz_id,
            )
            .where(
                QuizAttempt.user_id == user_id,
                Quiz.target_chat_id == group_id,
                QuizRun.status == "finished",
            )
        )

        answered_questions, correct_answers, wrong_answers = (
            response_result.one()
        )

        answered_questions = int(answered_questions or 0) + drip_answered + all_day_answered
        correct_answers = int(correct_answers or 0) + drip_correct + all_day_correct
        wrong_answers = int(wrong_answers or 0) + (drip_answered - drip_correct) + (all_day_answered - all_day_correct)

        # ---------------------------------------------------------
        # All finished attempts for this user.
        # Used for highest score + perfect quizzes.
        # ---------------------------------------------------------
        user_attempt_result = await session.execute(
            select(
                QuizAttempt.id,
                QuizAttempt.score,
            )
            .join(
                QuizRun,
                QuizRun.id == QuizAttempt.quiz_run_id,
            )
            .join(
                Quiz,
                Quiz.id == QuizRun.quiz_id,
            )
            .where(
                QuizAttempt.user_id == user_id,
                Quiz.target_chat_id == group_id,
                QuizRun.status == "finished",
            )
        )

        user_attempts = user_attempt_result.all()

        highest_score = max(
            (int(score or 0) for _, score in user_attempts),
            default=0,
        )

        # ---------------------------------------------------------
        # Perfect quiz count
        # ---------------------------------------------------------
        perfect_result = await session.execute(
            select(
                QuizAttempt.id,
                func.count(QuestionResponse.id),
                func.coalesce(
                    func.sum(
                        case(
                            (QuestionResponse.is_correct.is_(True), 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .join(
                QuizRun,
                QuizRun.id == QuizAttempt.quiz_run_id,
            )
            .join(
                Quiz,
                Quiz.id == QuizRun.quiz_id,
            )
            .outerjoin(
                QuestionResponse,
                QuestionResponse.attempt_id == QuizAttempt.id,
            )
            .where(
                QuizAttempt.user_id == user_id,
                Quiz.target_chat_id == group_id,
                QuizRun.status == "finished",
            )
            .group_by(QuizAttempt.id)
        )

        perfect_quizzes = 0

        for _, attempted, correct in perfect_result.all():
            attempted = int(attempted or 0)
            correct = int(correct or 0)

            if attempted > 0 and attempted == correct:
                perfect_quizzes += 1

        # ---------------------------------------------------------
        # Current cumulative leaderboard position in this group.
        # ---------------------------------------------------------
        leaderboard_result = await session.execute(
            select(
                QuizAttempt.user_id,
                func.coalesce(func.sum(QuizAttempt.score), 0),
            )
            .join(
                QuizRun,
                QuizRun.id == QuizAttempt.quiz_run_id,
            )
            .join(
                Quiz,
                Quiz.id == QuizRun.quiz_id,
            )
            .where(
                Quiz.target_chat_id == group_id,
                QuizRun.status == "finished",
            )
            .group_by(QuizAttempt.user_id)
        )

        leaderboard = [
            (int(uid), int(points or 0))
            for uid, points in leaderboard_result.all()
        ]

        # Merge group-specific Drip Practice points into the leaderboard.
        try:
            drip_leaderboard_result = await session.execute(
                text("""
                    SELECT a.user_id, COALESCE(SUM(a.points), 0) AS points
                    FROM drip_poll_answers AS a
                    JOIN drip_poll_tracking AS t
                      ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                    WHERE t.chat_id = :chat_id
                    GROUP BY a.user_id
                """),
                {"chat_id": group_id},
            )
            combined_points = {uid: points for uid, points in leaderboard}
            for row in drip_leaderboard_result.mappings().all():
                uid = int(row["user_id"])
                combined_points[uid] = combined_points.get(uid, 0) + int(
                    row["points"] or 0
                )
            leaderboard = list(combined_points.items())
        except Exception as exc:
            if "no such table" not in str(exc).lower():
                raise

        leaderboard.sort(
            key=lambda row: (-row[1], row[0])
        )

        current_position = 0

        for position, (uid, _) in enumerate(leaderboard, start=1):
            if uid == user_id:
                current_position = position
                break

        total_players = len(leaderboard)


    # -------------------------------------------------------------
    # Basic values
    # -------------------------------------------------------------
    total_quizzes = int(total_quizzes or 0)
    total_points = int(total_points or 0)
    answered_questions = int(answered_questions or 0)
    correct_answers = int(correct_answers or 0)
    wrong_answers = int(wrong_answers or 0)

    # Do not generate a profile card if the user has zero activity in this group.
    if (
        total_quizzes <= 0
        and total_points <= 0
        and answered_questions <= 0
        and current_position <= 0
    ):
        await message.reply_text(
            "📊 <b>Profile Not Available Yet</b>\n\n"
            "You haven't participated in any quizzes or answered any questions in this group yet.\n"
            "Attempt at least one quiz or poll question to unlock your profile card!",
            parse_mode="HTML",
        )
        return

    accuracy = (
        (correct_answers / answered_questions) * 100
        if answered_questions > 0
        else 0
    )

    average_score = (
        total_points / total_quizzes
        if total_quizzes > 0
        else 0
    )

    # -------------------------------------------------------------
    # 10-LEVEL SYSTEM BASED ON NUMBER OF QUESTIONS ANSWERED
    # -------------------------------------------------------------
    LEVELS = (
        ("BRONZE", 0),
        ("SILVER", 100),
        ("GOLD", 300),
        ("PLATINUM", 700),
        ("SAPPHIRE", 1000),
        ("EMERALD", 1500),
        ("RUBY", 2000),
        ("DIAMOND", 2500),
        ("CHAMPION", 3000),
        ("GRANDMASTER", 5000),
    )

    LEVEL_EMOJI = {
        "BRONZE": "🥉",
        "SILVER": "🥈",
        "GOLD": "🥇",
        "PLATINUM": "💎",
        "SAPPHIRE": "🔷",
        "EMERALD": "💚",
        "RUBY": "❤️",
        "DIAMOND": "💠",
        "CHAMPION": "🏆",
        "GRANDMASTER": "👑",
    }

    LEVEL_COLORS = {
        "BRONZE": "#CD7F32",
        "SILVER": "#C9D2E3",
        "GOLD": "#F6BE45",
        "PLATINUM": "#68C8FF",
        "SAPPHIRE": "#38BDF8",
        "EMERALD": "#34D399",
        "RUBY": "#FB7185",
        "DIAMOND": "#A5F3FC",
        "CHAMPION": "#FACC15",
        "GRANDMASTER": "#DFA8FF",
    }

    level_index = 0
    for idx, (_, req_q) in enumerate(LEVELS):
        if answered_questions >= req_q:
            level_index = idx
        else:
            break

    current_level_num = level_index + 1
    current_rank = LEVELS[level_index][0]
    current_floor = LEVELS[level_index][1]

    if level_index < len(LEVELS) - 1:
        next_rank = LEVELS[level_index + 1][0]
        next_threshold = LEVELS[level_index + 1][1]
        questions_needed = max(0, next_threshold - answered_questions)
        level_range = max(1, next_threshold - current_floor)
        progress = round(
            ((answered_questions - current_floor) / level_range) * 100
        )
    else:
        next_rank = None
        next_threshold = current_floor
        questions_needed = 0
        progress = 100

    progress = max(0, min(100, progress))
    # Keep variable name points_needed mapped to questions remaining for the level card
    points_needed = questions_needed

    # -------------------------------------------------------------
    # IST boundaries -> UTC-naive DB boundaries
    # -------------------------------------------------------------
    now_ist = datetime.now(IST)
    today_ist = now_ist.date()
    tomorrow_ist = today_ist + timedelta(days=1)
    monday_ist = today_ist - timedelta(days=today_ist.weekday())
    next_monday_ist = monday_ist + timedelta(days=7)

    def _ist_midnight_utc(day):
        local_dt = datetime(
            day.year,
            day.month,
            day.day,
            tzinfo=IST,
        )
        return local_dt.astimezone(
            ZoneInfo("UTC")
        ).replace(tzinfo=None)

    today_start_utc = _ist_midnight_utc(today_ist)
    tomorrow_start_utc = _ist_midnight_utc(tomorrow_ist)
    week_start_utc = _ist_midnight_utc(monday_ist)
    next_week_start_utc = _ist_midnight_utc(next_monday_ist)

    # -------------------------------------------------------------
    # WEEKLY LEADERBOARD
    # -------------------------------------------------------------
    weekly_result = await session.execute(
        select(
            QuizAttempt.user_id,
            func.coalesce(func.sum(QuizAttempt.score), 0),
            func.coalesce(func.sum(QuizAttempt.correct_answers), 0),
            func.coalesce(func.sum(QuizAttempt.total_questions), 0),
        )
        .join(
            QuizRun,
            QuizRun.id == QuizAttempt.quiz_run_id,
        )
        .join(
            Quiz,
            Quiz.id == QuizRun.quiz_id,
        )
        .where(
            Quiz.target_chat_id == group_id,
            QuizRun.status == "finished",
            QuizRun.started_at.is_not(None),
            QuizRun.started_at >= week_start_utc,
            QuizRun.started_at < next_week_start_utc,
        )
        .group_by(QuizAttempt.user_id)
    )

    weekly_rows = [
        (
            int(uid),
            int(points or 0),
            int(correct or 0),
            int(total or 0),
        )
        for uid, points, correct, total in weekly_result.all()
    ]


    # PROFILE_DRIP_WEEKLY_TODAY_PATCH_V1
    # Include group-scoped Drip answers in weekly points and accuracy.
    try:
        drip_weekly_result = await session.execute(
            text("""
                SELECT
                    a.user_id,
                    COALESCE(SUM(a.points), 0) AS points,
                    COUNT(*) AS answered,
                    COALESCE(SUM(
                        CASE WHEN a.is_correct = 1 THEN 1 ELSE 0 END
                    ), 0) AS correct
                FROM drip_poll_answers AS a
                JOIN drip_poll_tracking AS t
                  ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                WHERE t.chat_id = :chat_id
                  AND a.created_at >= :start_time
                  AND a.created_at < :end_time
                GROUP BY a.user_id
            """),
            {
                "chat_id": group_id,
                "start_time": week_start_utc,
                "end_time": next_week_start_utc,
            },
        )
        weekly_combined = {
            uid: [points, correct, questions]
            for uid, points, correct, questions in weekly_rows
        }
        for row in drip_weekly_result.mappings().all():
            uid = int(row["user_id"])
            stats = weekly_combined.setdefault(uid, [0, 0, 0])
            stats[0] += int(row["points"] or 0)
            stats[1] += int(row["correct"] or 0)
            stats[2] += int(row["answered"] or 0)
        weekly_rows = [
            (uid, stats[0], stats[1], stats[2])
            for uid, stats in weekly_combined.items()
        ]
    except Exception as exc:
        if "no such table" not in str(exc).lower():
            raise

    weekly_rows.sort(key=lambda row: (-row[1], row[0]))

    weekly_rank = 0
    weekly_total_players = len(weekly_rows)
    weekly_points = 0
    weekly_correct = 0
    weekly_questions = 0

    for pos, (uid, pts, corr, ques) in enumerate(
        weekly_rows,
        start=1,
    ):
        if uid == user_id:
            weekly_rank = pos
            weekly_points = pts
            weekly_correct = corr
            weekly_questions = ques
            break

    weekly_accuracy = (
        (weekly_correct / weekly_questions) * 100
        if weekly_questions > 0
        else 0
    )

    # -------------------------------------------------------------
    # WEEKLY SPEED
    # -------------------------------------------------------------
    # REAL SPEED:
    # poll creation -> user's answer.
    #
    # QuizPollMapping.created_at = poll mapping creation time
    # QuestionResponse.answered_at = user's actual answer time
    #
    # Do NOT use:
    # - QuizRun.seconds_per_question as the speed
    # - previous answered_at
    # - QuizAttempt.started_at
    #
    # The configured timer is used only as a safety cap.

    from app.models.quiz_poll_mapping import QuizPollMapping

    speed_result = await session.execute(
        select(
            QuizAttempt.id,
            QuizRun.seconds_per_question,
            QuizPollMapping.created_at,
            QuestionResponse.answered_at,
        )
        .join(
            QuizRun,
            QuizRun.id == QuizAttempt.quiz_run_id,
        )
        .join(
            Quiz,
            Quiz.id == QuizRun.quiz_id,
        )
        .join(
            QuestionResponse,
            QuestionResponse.attempt_id == QuizAttempt.id,
        )
        .join(
            QuizPollMapping,
            (
                QuizPollMapping.quiz_run_id == QuizRun.id
            )
            & (
                QuizPollMapping.question_id
                == QuestionResponse.question_id
            ),
        )
        .where(
            QuizAttempt.user_id == user_id,
            Quiz.target_chat_id == group_id,
            QuizRun.status == "finished",
            QuizRun.started_at.is_not(None),
            QuizRun.started_at >= week_start_utc,
            QuizRun.started_at < next_week_start_utc,
            QuizPollMapping.created_at.is_not(None),
            QuestionResponse.answered_at.is_not(None),
        )
        .order_by(
            QuizAttempt.id.asc(),
            QuizPollMapping.created_at.asc(),
        )
    )

    speed_rows = speed_result.all()
    speed_samples = []

    for (
        attempt_id,
        seconds_per_question,
        poll_created_at,
        answered_at,
    ) in speed_rows:

        if poll_created_at is None or answered_at is None:
            continue

        elapsed = (
            answered_at - poll_created_at
        ).total_seconds()

        # Ignore impossible timestamp differences.
        if elapsed < 0:
            continue

        # Never allow a response time above the configured
        # question timer.
        if seconds_per_question is not None:
            elapsed = min(
                elapsed,
                float(seconds_per_question),
            )

        speed_samples.append(elapsed)

    weekly_speed = (
        round(
            sum(speed_samples) / len(speed_samples)
        )
        if speed_samples
        else None
    )

    # -------------------------------------------------------------
    # TODAY
    # -------------------------------------------------------------
    today_result = await session.execute(
        select(func.coalesce(func.sum(QuizAttempt.score), 0))
        .join(
            QuizRun,
            QuizRun.id == QuizAttempt.quiz_run_id,
        )
        .join(
            Quiz,
            Quiz.id == QuizRun.quiz_id,
        )
        .where(
            QuizAttempt.user_id == user_id,
            Quiz.target_chat_id == group_id,
            QuizRun.status == "finished",
            QuizRun.started_at.is_not(None),
            QuizRun.started_at >= today_start_utc,
            QuizRun.started_at < tomorrow_start_utc,
        )
    )

    today_points = int(today_result.scalar_one_or_none() or 0)

    # Include today's Drip Practice points in the profile.
    try:
        drip_today_result = await session.execute(
            text("""
                SELECT COALESCE(SUM(a.points), 0)
                FROM drip_poll_answers AS a
                JOIN drip_poll_tracking AS t
                  ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                WHERE t.chat_id = :chat_id
                  AND a.user_id = :user_id
                  AND a.created_at >= :start_time
                  AND a.created_at < :end_time
            """),
            {
                "chat_id": group_id,
                "user_id": user_id,
                "start_time": today_start_utc,
                "end_time": tomorrow_start_utc,
            },
        )
        today_points += int(drip_today_result.scalar_one_or_none() or 0)
    except Exception as exc:
        if "no such table" not in str(exc).lower():
            raise



    # -------------------------------------------------------------
    # STREAK
    # -------------------------------------------------------------
    streak_result = await session.execute(
        select(QuizRun.started_at)
        .join(
            QuizAttempt,
            QuizAttempt.quiz_run_id == QuizRun.id,
        )
        .join(
            Quiz,
            Quiz.id == QuizRun.quiz_id,
        )
        .where(
            QuizAttempt.user_id == user_id,
            Quiz.target_chat_id == group_id,
            QuizRun.status == "finished",
            QuizRun.started_at.is_not(None),
        )
    )

    quiz_dates = set()

    for (started_at,) in streak_result.all():
        if started_at is None:
            continue

        utc_dt = started_at.replace(
            tzinfo=ZoneInfo("UTC")
        )

        quiz_dates.add(
            utc_dt.astimezone(IST).date()
        )

    current_streak = 0
    cursor = today_ist

    if cursor not in quiz_dates:
        cursor -= timedelta(days=1)

    while cursor in quiz_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    best_streak = 0

    if quiz_dates:
        ordered = sorted(quiz_dates)
        run = 1
        best_streak = 1

        for previous, current in zip(
            ordered,
            ordered[1:],
        ):
            if current == previous + timedelta(days=1):
                run += 1
                best_streak = max(best_streak, run)
            else:
                run = 1

    # -------------------------------------------------------------
    # WEEKLY RIVAL
    # -------------------------------------------------------------
    rival_name = None
    rival_rank = None
    rival_points = None
    rival_gap = None

    if weekly_rank > 1:
        rival_uid, rival_points_value, _, _ = weekly_rows[
            weekly_rank - 2
        ]

        rival_points = int(rival_points_value or 0)
        rival_gap = max(
            0,
            rival_points - weekly_points + 1,
        )
        rival_rank = weekly_rank - 1

        rival_result = await session.execute(
            select(
                User.first_name,
                User.last_name,
            ).where(
                User.id == rival_uid
            )
        )

        rival_user = rival_result.first()

        if rival_user:
            rival_name = " ".join(
                part
                for part in (
                    rival_user[0] or "",
                    rival_user[1] or "",
                )
                if part
            ).strip() or None

    # -------------------------------------------------------------
    # CURRENT USER NAME
    # -------------------------------------------------------------
    full_name = " ".join(
        part
        for part in (
            telegram_user.first_name or "",
            telegram_user.last_name or "",
        )
        if part
    ).strip() or "Unknown"

    # -------------------------------------------------------------
    # Unlock tasks based only on real statistics.
    # -------------------------------------------------------------
    first_quiz_unlocked = total_quizzes >= 1
    perfect_unlocked = perfect_quizzes >= 1
    top3_unlocked = current_position in (1, 2, 3)
    points_50_unlocked = total_points >= 50
    points_75_unlocked = total_points >= 75

    # -------------------------------------------------------------
    # Name only. No ID, username, mention, or group name.
    # -------------------------------------------------------------
    full_name = " ".join(
        part
        for part in (
            telegram_user.first_name or "",
            telegram_user.last_name or "",
        )
        if part
    ).strip() or "Unknown"

    context.user_data["profile_stats"] = {
        "group_id": group_id,
        "name": full_name,

        "position": current_position,
        "total_players": total_players,
        "points": total_points,
        "accuracy": accuracy,
        "answered": answered_questions,
        "correct": correct_answers,
        "wrong": wrong_answers,
        "quizzes": total_quizzes,
        "best": highest_score,
        "average_score": average_score,
        "perfect_quizzes": perfect_quizzes,

        "current_rank": current_rank,
        "next_rank": next_rank,
        "points_needed": points_needed,
        "progress": progress,

        "weekly_rank": weekly_rank,
        "weekly_total_players": weekly_total_players,
        "weekly_points": weekly_points,
        "weekly_accuracy": weekly_accuracy,
        "weekly_speed": weekly_speed,

        "today_points": today_points,

        "current_streak": current_streak,
        "best_streak": best_streak,

        "rival_name": rival_name,
        "rival_rank": rival_rank,
        "rival_points": rival_points,
        "rival_gap": rival_gap,
    }

    avatar_bytes = None
    try:
        photos = await context.bot.get_user_profile_photos(user_id=user_id, limit=1)
        if photos.total_count and photos.photos:
            f = await context.bot.get_file(photos.photos[0][-1].file_id)
            avatar_bytes = await f.download_as_bytearray()
    except Exception:
        pass

    # Dynamic level metadata for the image renderer.
    # These values come from the existing group quiz statistics.
    profile_level_emoji = LEVEL_EMOJI.get(
        current_rank,
        "🏅",
    )

    profile_level_color = LEVEL_COLORS.get(
        current_rank,
        "#45E58B",
    )

    from app.services.profile_card_themes import get_user_theme_idx, render_themed_profile_card
    _av_raw = bytes(avatar_bytes) if avatar_bytes else None
    _stats_snap = dict(context.user_data.get("profile_stats", {}))
    _style_idx = get_user_theme_idx(user_id)
    output = await asyncio.to_thread(render_themed_profile_card, _stats_snap, _style_idx, _av_raw)
    sent_msg = await message.reply_photo(photo=output, reply_markup=_profile_bottom_keyboard("overview"))
    if sent_msg is not None:
        sessions = context.bot_data.setdefault("_profile_card_sessions", {})
        sessions[(chat.id, sent_msg.message_id)] = {"owner_id": user_id, "group_id": group_id, "stats": _stats_snap, "avatar_bytes": _av_raw, "applied_style": _style_idx}
        while len(sessions) > 80: sessions.pop(next(iter(sessions)))


# FREE_10_UNIQUE_PROFILE_THEMES_V2
from app.services.profile_card_themes import (
    THEMES as _FREE_CARD_STYLES,
    get_user_theme_idx as _user_card_style_idx,
    set_user_theme_idx as _set_user_card_style_idx,
    render_themed_profile_card as _render_themed_profile_card,
)

def _get_card_style(style_idx: int):
    idx = int(style_idx or 0) % len(_FREE_CARD_STYLES)
    t = _FREE_CARD_STYLES[idx]
    return {"index": idx, "name": t["name"], "tier": t["tier"], "desc": t["desc"]}

def _profile_bottom_keyboard(active_tab: str = "overview"):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("● Overview" if active_tab == "overview" else "Overview", callback_data="prof:overview"),
         InlineKeyboardButton("● Activity" if active_tab == "activity" else "Activity", callback_data="prof:activity"),
         InlineKeyboardButton("● Subjects" if active_tab == "subjects" else "Subjects", callback_data="prof:subjects")],
        [InlineKeyboardButton("📊 Weekly Status", callback_data="prof:weekly"), InlineKeyboardButton("📈 Subject Analytics", callback_data="prof:subj_analytics")],
        [InlineKeyboardButton("🎯 Weak Topics", callback_data="prof:weak_topics"), InlineKeyboardButton("📕 Wrong-Answer Book", callback_data="prof:wrong_book")],
        [InlineKeyboardButton("💡 Tips to Improve", callback_data="prof:tips"), InlineKeyboardButton("🚩 Goals", callback_data="prof:goals")],
        [InlineKeyboardButton("📉 Long-Term Dashboard", callback_data="prof:longterm")],
        [InlineKeyboardButton("🎨 Card Design (10 Unique)", callback_data="card_design:open")],
    ])

def _card_design_keyboard(style_idx: int, equipped_idx: int):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    idx = int(style_idx) % len(_FREE_CARD_STYLES)
    is_eq = idx == (int(equipped_idx) % len(_FREE_CARD_STYLES))
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("◀ Prev", callback_data=f"card_design:view:{(idx - 1) % len(_FREE_CARD_STYLES)}"),
         InlineKeyboardButton(f"{idx + 1} / {len(_FREE_CARD_STYLES)} • Free", callback_data="card_design:noop"),
         InlineKeyboardButton("Next ▶", callback_data=f"card_design:view:{(idx + 1) % len(_FREE_CARD_STYLES)}")],
        [InlineKeyboardButton("✅ Equipped (Free)" if is_eq else "🎨 Equip This Theme", callback_data=f"card_design:equip:{idx}")],
        [InlineKeyboardButton("⬅️ Back to Profile", callback_data="prof:overview")],
    ])

async def _fetch_profile_subject_rows(group_id: int, user_id: int) -> list[dict]:
    out = []
    try:
        async with SessionLocal() as session:
            res = await session.execute(
                select(Quiz.title, func.count(QuestionResponse.id), func.coalesce(func.sum(case((QuestionResponse.is_correct.is_(True), 1), else_=0)), 0))
                .join(QuizAttempt, QuizAttempt.id == QuestionResponse.attempt_id)
                .join(QuizRun, QuizRun.id == QuizAttempt.quiz_run_id)
                .join(Quiz, Quiz.id == QuizRun.quiz_id)
                .where(QuizAttempt.user_id == user_id, Quiz.target_chat_id == group_id, QuizRun.status == "finished")
                .group_by(Quiz.title).order_by(func.count(QuestionResponse.id).desc()).limit(6)
            )
            for title, tq, cq in res.all():
                tq, cq = int(tq or 0), int(cq or 0)
                out.append({"title": str(title or "Quiz").strip()[:34], "total": tq, "correct": cq, "wrong": max(0, tq - cq), "acc": round((cq / tq) * 100, 1) if tq else 0.0})
    except Exception:
        pass
    return out

async def _profile_tab_callback_handler(update, context):
    import html as _html
    from telegram import InputMediaPhoto
    q = update.callback_query if update else None
    if not q or not q.data or not q.data.startswith("prof:"): return
    tab = q.data.split(":", 1)[1].strip().lower()
    uid, cid, mid = (q.from_user.id if q.from_user else 0), (q.message.chat_id if q.message else 0), (q.message.message_id if q.message else 0)
    sess = context.bot_data.get("_profile_card_sessions", {}).get((cid, mid))
    if sess and sess.get("owner_id") and uid != sess["owner_id"]:
        await q.answer('This belongs to another user — send /profile to view your own!', show_alert=True); return
    s = (sess or {}).get("stats") or context.user_data.get("profile_stats") or {}
    if not s: await q.answer('Send /profile again to refresh your profile.', show_alert=True); return
    await q.answer()
    name, gid = _html.escape(str(s.get("name") or "Student")), int(s.get("group_id") or cid)
    pos, tp, pts = s.get("position") or "-", int(s.get("total_players") or 0), int(s.get("points") or 0)
    acc, ans, cor, wrg = float(s.get("accuracy") or 0), int(s.get("answered") or 0), int(s.get("correct") or 0), int(s.get("wrong") or 0)
    qz, best, avg, perf = int(s.get("quizzes") or 0), int(s.get("best") or 0), float(s.get("average_score") or 0), int(s.get("perfect_quizzes") or 0)
    crank, nrank = _html.escape(str(s.get("current_rank") or "Scholar")), _html.escape(str(s.get("next_rank") or "Max Rank"))
    pneed, prog = int(s.get("points_needed") or 0), float(s.get("progress") or 0)
    wr, wp, wpts, wacc, wspd = s.get("weekly_rank") or "-", int(s.get("weekly_total_players") or 0), int(s.get("weekly_points") or 0), float(s.get("weekly_accuracy") or 0), s.get("weekly_speed")
    tpts, cst, bst = int(s.get("today_points") or 0), int(s.get("current_streak") or 0), int(s.get("best_streak") or 0)
    rname, rrank, rgap = _html.escape(str(s.get("rival_name") or "")), s.get("rival_rank"), s.get("rival_gap")

    if tab == "overview":
        st = _get_card_style(_user_card_style_idx(uid))
        cap = f"👤 <b>{name}</b> • <b>{crank}</b>\n🏆 Rank: <b>#{pos}/{tp}</b> • ⭐ Points: <b>{pts}</b>\n🎯 Accuracy: <b>{acc:.1f}%</b> • 🔥 Streak: <b>{cst}d</b>\n🎨 Theme: <i>{_html.escape(st['name'])}</i>"
    elif tab == "activity":
        cap = f"📋 <b>Activity — {name}</b>\n• Quizzes: <b>{qz}</b> • Answered: <b>{ans}</b> (✅ {cor} | ❌ {wrg})\n• Today: <b>+{tpts} pts</b> • Streak: <b>{cst}d</b> (Best: <b>{bst}d</b>)\n• Perfect: <b>{perf}</b>"
    elif tab == "subjects":
        rows = await _fetch_profile_subject_rows(gid, uid)
        cap = "\n".join([f"📚 <b>Subjects — {name}</b>"] + [f"• <b>{_html.escape(r['title'])}</b>: {r['correct']}/{r['total']} (<b>{r['acc']:.0f}%</b>)" for r in rows]) if rows else f"📚 <b>Subjects — {name}</b>\nNo completed quiz records found yet.\n• Answered: <b>{ans}</b> • Accuracy: <b>{acc:.1f}%</b>"
    elif tab == "weekly":
        spd = f"{float(wspd):.1f}s/Q" if wspd is not None else "N/A"
        rv = f"\n⚔️ Rival: <b>{rname}</b> (#{rrank}) — gap <b>{rgap} pts</b>" if rname and rgap is not None else ""
        cap = f"📊 <b>Weekly Status — {name}</b>\n• Weekly Rank: <b>#{wr}/{wp}</b> • Points: <b>{wpts}</b> (+{tpts} today)\n• Weekly Accuracy: <b>{wacc:.1f}%</b> • Speed: <b>{spd}</b>{rv}"
    elif tab == "subj_analytics":
        rows = await _fetch_profile_subject_rows(gid, uid)
        ext = (f"\n• Strongest: <b>{_html.escape(max(rows, key=lambda x: x['acc'])['title'])}</b>\n• Needs Practice: <b>{_html.escape(min(rows, key=lambda x: x['acc'])['title'])}</b>") if len(rows) > 1 else ""
        cap = f"📈 <b>Subject Analytics — {name}</b>\n• Accuracy: <b>{acc:.1f}%</b> • Avg: <b>{avg:.1f}</b> • Best: <b>{best}</b>{ext}"
    elif tab == "weak_topics":
        rows = await _fetch_profile_subject_rows(gid, uid)
        wk = sorted([r for r in rows if r["wrong"] > 0], key=lambda x: (x["acc"], -x["wrong"]))[:5]
        cap = "\n".join([f"🎯 <b>Weak Topics — {name}</b>"] + [f"• <b>{_html.escape(r['title'])}</b> — {r['acc']:.0f}% ({r['wrong']} wrong)" for r in wk]) if wk else f"🎯 <b>Weak Topics — {name}</b>\n• Total Wrong: <b>{wrg}</b> / <b>{ans}</b>"
    elif tab == "wrong_book":
        cap = f"📕 <b>Wrong-Answer Book — {name}</b>\n• Mistakes: <b>{wrg}</b> • Correct: <b>{cor}/{ans}</b> • Accuracy: <b>{acc:.1f}%</b>"
    elif tab == "tips":
        cap = f"💡 <b>Tips — {name}</b>\n• {'Focus on improving accuracy.' if acc < 70 else 'Great accuracy — maintain daily revision.'}\n• {'Roz 1 quiz se 3+ day streak banao.' if cst < 3 else f'{cst}-day streak awesome hai!'}\n• Next rank (<b>{nrank}</b>) ke liye <b>{pneed} pts</b> remaining."
    elif tab == "goals":
        pct = min(100, max(0, int(round(prog * 100 if prog <= 1 else prog))))
        cap = f"🚩 <b>Goals — {name}</b>\n• Next Rank: <b>{nrank}</b> ({pct}% • {pneed} pts left)\n• Streak Target: <b>{max(7, bst + 1)}d</b> • Accuracy Goal: <b>{min(95, int(acc) + 5)}%</b>"
    else:
        cap = f"📉 <b>Long-Term Dashboard — {name}</b>\n• Rank: <b>#{pos}/{tp}</b> ({crank}) • Points: <b>{pts}</b>\n• Accuracy: <b>{acc:.1f}%</b> ({cor}/{ans}) • Quizzes: <b>{qz}</b> • Best: <b>{best}</b>"

    kb = _profile_bottom_keyboard(tab if tab in ("overview", "activity", "subjects") else "overview")
    try:
        eq = _user_card_style_idx(uid)
        if tab == "overview" and sess and sess.get("applied_style") != eq and q.message and q.message.photo:
            buf = await asyncio.to_thread(_render_themed_profile_card, s, eq, sess.get("avatar_bytes"))
            await q.edit_message_media(media=InputMediaPhoto(media=buf, caption=cap[:1020], parse_mode="HTML"), reply_markup=kb)
            sess["applied_style"] = eq; return
        if q.message and q.message.photo: await q.edit_message_caption(caption=cap[:1020], parse_mode="HTML", reply_markup=kb)
    except Exception:
        pass

async def _card_design_callback_handler(update, context):
    import html as _html
    from telegram import InputMediaPhoto
    q = update.callback_query if update else None
    if not q or not q.data or not q.data.startswith("card_design:"): return
    parts = q.data.split(":")
    action = parts[1] if len(parts) > 1 else "open"
    uid, cid, mid = (q.from_user.id if q.from_user else 0), (q.message.chat_id if q.message else 0), (q.message.message_id if q.message else 0)
    sess = context.bot_data.get("_profile_card_sessions", {}).get((cid, mid))
    if sess and sess.get("owner_id") and uid != sess["owner_id"]:
        await q.answer('This belongs to another user — send /profile to customize your theme!', show_alert=True); return
    equipped = _user_card_style_idx(uid)
    idx = equipped if action == "open" else (int(parts[2]) % len(_FREE_CARD_STYLES) if len(parts) > 2 and parts[2].isdigit() else equipped)
    if action == "noop": await q.answer(f"10 Unique Themes • #{idx + 1}", show_alert=False); return
    if action == "equip":
        equipped = _set_user_card_style_idx(uid, idx)
        await q.answer(f"Equipped '{_FREE_CARD_STYLES[equipped]['name']}'!", show_alert=False)
    else: await q.answer()
    st = _get_card_style(idx)
    cap = f"🎨 <b>{_html.escape(st['name'])}</b> • <i>{_html.escape(st['tier'])}</i> • <b>FREE</b> ({idx + 1}/{len(_FREE_CARD_STYLES)})\n{_html.escape(st['desc'])}\n<i>Unique UI layout, font, colors &amp; graphics!</i>"
    kb = _card_design_keyboard(idx, equipped)
    s = (sess or {}).get("stats") or context.user_data.get("profile_stats") or {}
    try:
        if s and q.message and q.message.photo:
            buf = await asyncio.to_thread(_render_themed_profile_card, s, idx, (sess or {}).get("avatar_bytes"))
            await q.edit_message_media(media=InputMediaPhoto(media=buf, caption=cap, parse_mode="HTML"), reply_markup=kb)
            if sess is not None: sess["applied_style"] = idx
            return
        if q.message and q.message.photo: await q.edit_message_caption(caption=cap, parse_mode="HTML", reply_markup=kb)
    except Exception:
        pass


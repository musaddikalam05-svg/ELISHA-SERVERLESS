# ELISHA_SIGUSR1_BOOT_SHIELD_V72_1: ignore SIGUSR1 until render_ram_guard attaches async trim handler
import signal as _elisha_sig_boot
if hasattr(_elisha_sig_boot, 'SIGUSR1'):
    try:
        _elisha_sig_boot.signal(_elisha_sig_boot.SIGUSR1, _elisha_sig_boot.SIG_IGN)
    except Exception:
        pass

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from app.utils.button_ui import install_global_button_styles
install_global_button_styles()

from app.handlers.numbered_tag import register_numbered_tag_handlers
from app.handlers.promote_admin import register_promote_admin_handlers
from app.handlers.richest import richest_command
from app.handlers.bonus_points import give_command, take_command
from app.handlers.steal_protect import protect_command, steal_callback, protect_callback
from app.handlers.quiz import queue_save_quiz
from app.handlers.drip_config import setdript_command, stopdript_command, handle_drip_config_callback, handle_drip_stop_callback, handle_drip_custom_time_input
from app.handlers.all_day_quiz import all_day_quiz_menu, all_day_quiz_callback, setalldayquiz_command, recover_all_day_quizzes
import asyncio
import fcntl
import os
import signal
import sys

from telegram import Update
from telegram import ReactionTypeEmoji, ReactionTypeCustomEmoji
import logging
import re

from telegram import Bot
from telegram.request import HTTPXRequest

# 🛡️ GLOBAL DELETE SAFETY LOCK
# Disabled so approved mute handlers can delete messages normally.
# Individual handlers remain responsible for permission and scope checks.

from telegram.ext import (
    ApplicationHandlerStop,

    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ConversationHandler,
    MessageHandler,
    MessageReactionHandler,
    PollAnswerHandler,
    ContextTypes,
    filters,
)

from app.config.settings import BOT_TOKEN
from app.owner_dashboard import register_owner_dashboard
from app.handlers.reaction_lock import (
    lock_non_owner_reactions,
    lock_reactions_command,
    unlock_reactions_command,
)
from app.handlers.aajao import aajao_command
from app.handlers.group_ai import (
    group_ai_message,
    group_ai_memory_collector,
)
from app.handlers.tag_mention import (
    tagmention_command,
    tag_mention_message,
)
from app.handlers.quiz_reader import (
    quiz_reader_message,
    quiz_reader_setup_command,
    quiz_reader_setup_text,
    quiz_reader_cancel_command,
    quiz_reader_status_command,
    quiz_reader_off_command,
    quiz_reader_id_command,
    quiz_reader_list_command,
    quiz_reader_list_callback,
)
from app.handlers.doubt_solver import (
    doubt_solver_command,
    doubt_solver_setup_text,
    doubt_solver_cancel,
    doubt_solver_message,
    doubt_solver_button_callback,
)
from app.handlers.pdf_search import (
    pdf_search_message,
    pdf_search_page,
)
# ELISHA_BOOK_HUNTER_AI_V1
from app.handlers.book_hunter_handler import register_book_hunter_handlers
from app.handlers.scanbooks import scanbooks_command
from app.handlers.scan_deleted_users import register_deleted_scan
from app.handlers.group_ai_controls import (
    ai_on_command,
    ai_off_command,
    ai_status_command,
    group_ai_panel_command,
    group_ai_panel_callback,
)
from app.handlers.clear import clear_command, delete_command, track_clear_message
from app.handlers.topic_cleanup import register_topic_cleanup_handlers

from app.handlers.delete_user_messages import (
    delete_user_messages_command,
    delete_my_messages_command,
)
from app.handlers.delete_bot_message import (
    delete_bot_start,
    delete_bot_group,
    delete_bot_message,
    delete_bot_cancel,
)
from app.handlers.groq_ai import groq_ai_message, dmaion_command, dmaioff_command
from app.handlers.shayari import (
    shayari_command,
    shayarioff_command,
    start_shayari_scheduler,
    stop_shayari_scheduler,
)
from app.handlers.roast import register_roast_handlers
from app.handlers.api_keys import (
    OWNER_ID,
    aikey_add_command,
    aikey_change_command,
    aikeystatus_command,
    aikey_del_command,
    aikeystatus_callback,
    aikey_pending_text_handler,
)
from app.handlers.start import (
    start_handler,
    start_open_menu_callback,
    start_help_commands_callback,
)
from app.handlers.contact_owner import (
    register_contact_owner_handlers,
    recover_contact_owner_deletions,
)
from app.handlers.ypt_list import yptlist_command
from app.handlers.group_pin import handle_group_pin_command
from app.handlers.daymode_custom import handle_daymode_custom_input
from app.handlers.nightmode import (
    handle_night_mode_message,
)
from app.handlers.group_access import (
    handle_my_chat_member,
    autoleave_command,
    handle_chat_member_update,
    handle_group_access_callback,
    handle_manual_rejoin_link,
    handle_user_access_callback,
    menuaccess_command,
    menustatus_command,
    menu_access_admin_callback,
    owner_mute_group,
    owner_unmute_group,
    owner_leave_group,
    scan_admins_command,
    group_selector_callback,
    handle_muted_group_message,
    handle_elisha_group_mute_command,
    handle_excepexamtopic_command,
    handle_group_spam_unmute_callback,
    _group_spam_expiry_worker,
)
from app.handlers.menu import menu_handler
from app.handlers.bot_access import (
    botaccess_command,
    botaccess_callback,
)
from app.handlers.manual_message import (
    manual_poll_option_count,
    MANUAL_POLL_OPTION_COUNT,
    manual_message_start,
    manual_group_select,
    manual_message_receive,
    manual_text_mode,
    manual_gif_mode,
    manual_gif_receive,
    manual_gif_confirm,
    manual_sticker_mode,
    manual_sticker_receive,
    manual_sticker_confirm,
    manual_poll_from_selected_group,
    manual_arena_toggle,
    manual_confirm,
    manual_poll_start,
    manual_poll_group_select,
    manual_poll_question,
    manual_poll_options,
    manual_poll_confirm,
    manual_mention_start,
    manual_mention_group_select,
    manual_mention_mode_select,
    manual_mention_single_user_select,
    manual_mention_multi_select,
    manual_mention_multi_message,
    manual_mention_multi_confirm,
    manual_mention_user_id,
    manual_mention_name,
    manual_mention_message,
    manual_mention_confirm,
    manual_mention_all_start,
    manual_mention_all_group_select,
    manual_mention_all_message,
    manual_mention_all_confirm,
    MANUAL_GROUP,
    MANUAL_MESSAGE,
    MANUAL_GIF,
    MANUAL_STICKER,
    MANUAL_POLL_GROUP,
    MANUAL_POLL_QUESTION,
    MANUAL_POLL_OPTIONS,
    MANUAL_POLL_CONFIRM,
    MANUAL_MENTION_GROUP,
    MANUAL_MENTION_USER_ID,
    MANUAL_MENTION_NAME,
    MANUAL_MENTION_MESSAGE,
    MANUAL_MENTION_CONFIRM,
    MANUAL_MENTION_ALL_GROUP,
    MANUAL_MENTION_MODE,
    MANUAL_MENTION_SINGLE_USER,
    MANUAL_MENTION_MULTI_USER,
    MANUAL_MENTION_MULTI_MESSAGE,
    MANUAL_MENTION_MULTI_CONFIRM,
    MANUAL_MENTION_ALL_MESSAGE,
    MANUAL_MENTION_ALL_CONFIRM,
)
from app.handlers.library_quiz import build_library_quiz_handler
from app.handlers.ai_question_controls import register_ai_question_controls
from app.handlers.menu_callbacks import (
    menu_callback,
    settings_command,
    scheduled_quizzes_command,
    group_mute_select,
    group_unmute_select,
    group_mute_action,
    group_unmute_action,
    profile_command,
    profile_on_command,
    profile_off_command,
)

from app.services.yakeen_announcement_scheduler import (
    start_yakeen_scheduler,
    stop_yakeen_scheduler,
    send_yakeen_announcements,
    elisha_test_announcement_callback,
)
from app.services.quiz_run_scheduler import QuizRunScheduler
from app.handlers.todayquiz import todayquiz_handler
from app.services.autoquiz_job_service import AutoQuizJobService
from app.services.autoquiz_daily import (
    autoquiz_command,
    autoquiz_help_command,
    autoquiz_status_command,
    autoquiz_on_command,
    autoquiz_off_command,
    autoquiz_settime_command,
    autoquiz_set_command,
    autoquiz_setcount_command,
    autoquiz_settimer_command,
    autoquiz_setlead_command,
    autoquiz_setgroup_command,
    autoquiz_test_command,
    autoquiz_callback,
    autoquiz_custom_time_message,
)
from app.services.groq_telemetry import (
    configure as configure_groq_telemetry,
    clear as clear_groq_telemetry,
)

from app.handlers.poll_answer import handle_poll_answer
from app.handlers.drip_explanation import drip_explanation_callback
from app.handlers.quizcard import quizcard_command, quizcard_callback
from app.handlers.member_tracker import track_group_member, track_chat_member_update
from app.handlers.welcome import (
    welcome_on_command,
    welcome_off_command,
    handle_welcome_chat_member,
    handle_welcome_service_message,
)
from app.handlers.scholars_promo import scholars_promo_command, scholars_promo_callback
from app.handlers.moderation import (
    handle_elisha_moderation_command,
)
from app.handlers.info import register_info_handlers
from app.handlers.member_info_plus import track_member_message
from app.handlers.warnings import (
    handle_warn_command,
    handle_unwarn_command,
    handle_warns_command,
)
from app.handlers.ban_words import (
    addban_command,
    delban_command,
    listban_command,
    setbanmute_command,
    banmutestatus_command,
    handle_banned_word_message,
    ban_word_action_callback,
    ban_word_review_callback,
    ban_word_theme_callback,
    who_unmuted_admin_callback,
)
from app.handlers.antispam_controls import handle_group_antispam_message, handle_fl_link_dm_input, setfloodlimit_command, qr_action_callback
from app.handlers.topic_auto_delete import (
    antispam_topic_command,
    track_topic_message,
    topic_auto_delete_settings_callback,
    start_topic_auto_delete_worker,
    stop_topic_auto_delete_worker,
)
from app.handlers.smart_moderation import (
    smart_auto_delete_message,
    smart_ai_detection,
    smart_moderation_callback,
)
from app.handlers.bio_link_detector import (
    bio_link_detector,
    bio_link_callback,
)

from app.handlers.mod_dashboard import (
    mod_dashboard_command,
    mod_dashboard_callback,
)
from app.handlers.first3_claim import first3_command, first3_callback

from app.handlers.secret_message import (
    secret_command,
    secret_callback,
)

from app.handlers.personal_mute import (
    handle_personal_mute_command,
    handle_personal_mute_callback,
    handle_personally_muted_message,
)

from app.handlers.chup_lock import (
    handle_chup_command,
    handle_chup_unmute_command,
    handle_unmuteall_command,
    handle_chup_locked_message,
    start_chup_workers,
    stop_chup_workers,
)

from app.handlers.personal_mute_dm import (
    DM_GROUP,
    DM_SEARCH,
    DM_MEMBER,
    DM_DURATION,
    personal_mute_dm_start,
    personal_mute_dm_group,
    personal_mute_dm_search,
    personal_mute_dm_member,
    personal_mute_dm_page,
    personal_mute_dm_search_prompt,
    personal_mute_dm_duration,
    personal_mute_dm_cancel,
)

from app.handlers.setquiz import setquiz_command
from app.handlers.setliveleaderboard import setliveleaderboard_command
from app.handlers.yakeen import yakeen_command, yakeen_announcement_command, yakeen5_command, rts_command
from app.handlers.poll_announcement import pollannouncement_command

from app.handlers.drip_practice import drip_practice_callback
from app.handlers.poll_option_photos import (
    poll_option_photos_callback, poll_option_photo_upload,
)
from app.handlers.quiz import (
    quiz_navigation,
    QUIZ_SUBJECT,
    QUIZ_QUESTIONS,
    QUIZ_TITLE,
    QUIZ_TIME,
    QUIZ_SCHEDULE,
    QUIZ_PICK_TIME,
    QUIZ_TARGET_GROUP,
    create_quiz_start,
    handle_quiz_preview_action,
    newquiz_command,
    receive_quiz_subject,
    receive_quiz_chapter,
    receive_quiz_questions,
    receive_quiz_title,
    select_quiz_target_group,
    receive_quiz_time,
    schedule_start_now,
    schedule_pick_time,
    receive_quiz_pick_time,
    schedule_day_today,
    schedule_day_tomorrow,
    library_schedule_handoff,
    handle_library_question_count,
    schedule_day_custom,
    receive_custom_quiz_date,
    receive_quiz_questions_file,
    select_quiz_mode,
    select_autoquiz_count,
    autoquiz_continue_setup,
    autoquiz_retry_remaining,
    queue_start_quiz,
    queue_view,
    queue_clear,
)


_INSTANCE_LOCK_FILE = None


def acquire_single_instance_lock() -> None:
    """Prevent accidental duplicate bot processes/getUpdates conflicts."""
    global _INSTANCE_LOCK_FILE

    lock_path = os.path.join(
        os.path.expanduser("~"),
        ".elisha_bot.lock",
    )

    _INSTANCE_LOCK_FILE = open(lock_path, "w")

    try:
        fcntl.flock(
            _INSTANCE_LOCK_FILE.fileno(),
            fcntl.LOCK_EX | fcntl.LOCK_NB,
        )
    except BlockingIOError:
        print(
            "🙂‍↔️ Another ELISHA BOT instance is already running.",
            flush=True,
        )
        sys.exit(1)


async def _groq_telemetry_consumer(application, queue) -> None:
    """Deliver durable Groq/Gemini cooldown alerts to the owner DM."""
    while True:
        event = await queue.get()
        retry_event = False

        try:
            provider = str(event.get("provider") or "GROQ").upper()
            next_slot = event.get("next_slot")
            next_line = (
                f"Switched to: Key #{next_slot}\n"
                if next_slot not in (None, "", "None")
                else "Switched to: No healthy key currently available\n"
            )
            cooldown_seconds = int(event.get("cooldown_seconds") or 0)
            if cooldown_seconds >= 3600:
                cooldown_label = f"{cooldown_seconds / 3600:g} hours"
            elif cooldown_seconds >= 60:
                cooldown_label = f"{cooldown_seconds // 60} minutes"
            else:
                cooldown_label = f"{max(1, cooldown_seconds)} seconds"

            text = (
                f"⚠️ {provider} KEY COOLDOWN ALERT\n"
                f"Affected key: #{event.get('slot', 'unknown')}\n"
                + next_line
                + f"Cooldown: {cooldown_label}\n"
                + f"Reason: {event.get('category', 'key_cooldown')}\n"
                + "This key will be skipped until its cooldown expires."
            )

            await application.bot.send_message(
                chat_id=OWNER_ID,
                text=text,
            )

            # Acknowledge only after Telegram confirms successful delivery.
            # Until then the durable outbox retains the event for retry/restart.
            from app.services.provider_rotation import acknowledge_notification
            acknowledge_notification(str(event.get("event_id") or ""))

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            retry_event = True
            print(
                "⚠️ Provider telemetry owner DM failed; event remains pending: "
                f"{type(exc).__name__}",
                flush=True,
            )

        finally:
            queue.task_done()

        if retry_event:
            # Avoid a tight retry loop during Telegram outages. The event
            # remains persisted, and shutdown cancellation leaves it for
            # replay on the next startup.
            await asyncio.sleep(30)
            await queue.put(event)



# ============================================================
# GROUP EYES REACTIONS
# Persistent per-group toggle; no automatic text/AI replies.
# ============================================================

async def _eyes_set_enabled(chat_id: int, enabled: bool) -> None:
    from app.db.session import engine
    from sqlalchemy import text

    async with engine.begin() as conn:
        await conn.execute(
            text("""
                INSERT INTO group_eyes_reaction_settings
                    (chat_id, enabled, updated_at)
                VALUES (:chat_id, :enabled, CURRENT_TIMESTAMP)
                ON CONFLICT (chat_id) DO UPDATE SET
                    enabled = excluded.enabled,
                    updated_at = CURRENT_TIMESTAMP
            """),
            {"chat_id": chat_id, "enabled": enabled},
        )


async def _eyes_is_enabled(chat_id: int) -> bool:
    from app.db.session import engine
    from sqlalchemy import text

    async with engine.connect() as conn:
        result = await conn.execute(
            text("""
                SELECT enabled FROM group_eyes_reaction_settings
                WHERE chat_id = :chat_id
            """),
            {"chat_id": chat_id},
        )
        row = result.fetchone()
        return bool(row[0]) if row else False


async def reaction_on_command(update, context) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup"):
        return
    if not user or (not _elisha_is_owner(user.id)):
        return
    await _eyes_set_enabled(chat.id, True)
    await message.reply_text("👀 Group reactions enabled.")


async def reaction_off_command(update, context) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup"):
        return
    if not user or (not _elisha_is_owner(user.id)):
        return
    await _eyes_set_enabled(chat.id, False)
    await message.reply_text("👀 Group reactions disabled.")


async def group_eyes_reaction_handler(update, context) -> None:
    message = update.effective_message
    chat = update.effective_chat

    # High-volume per-message diagnostic logging removed for production stability.

    if not message or not chat or chat.type not in ("group", "supergroup"):
        return

    user = message.from_user

    # Never react to bot messages, anonymous-admin messages,
    # or the owner's own messages.
    if user is None:
        return

    if user.is_bot or _elisha_is_owner(user.id):
        return

    if message.text and re.match(
        r"^/(?:reactionon|reactionoff)(?:@\\w+)?(?:\\s|$)",
        message.text,
        flags=re.IGNORECASE,
    ):
        return

    try:
        if not await _eyes_is_enabled(chat.id):
            return

        mode = await _rx_get_mode(chat.id)
        category = None

        # Owner and anonymous-admin messages are excluded above.
        # Determine the category for other users.
        if (not _elisha_is_owner(user.id)):
            try:
                member = await context.bot.get_chat_member(
                    chat_id=chat.id,
                    user_id=user.id,
                )
            except Exception:
                logging.getLogger(__name__).debug(
                    "Could not determine reaction sender role in chat %s",
                    chat.id,
                    exc_info=True,
                )
                return

            if member.status in ("creator", "administrator"):
                category = "admin_owner"
            elif member.status == "member":
                category = "members"
            elif member.status == "restricted" and getattr(
                member, "is_member", False
            ):
                category = "members"
            else:
                return

        if mode == "admin_owner" and category != "admin_owner":
            return
        if mode == "members" and category != "members":
            return

        # PREMIUM_CUSTOM_EMOJI_REACTION_V1: use an imported custom emoji when
        # the group explicitly allows it; otherwise continue with standard reactions.
        try:
            from app.handlers.premium_pack_manager import random_custom_emoji_id
            custom_emoji_id = random_custom_emoji_id()
            if custom_emoji_id:
                try:
                    await context.bot.set_message_reaction(
                        chat_id=chat.id,
                        message_id=message.message_id,
                        reaction=[ReactionTypeCustomEmoji(custom_emoji_id=custom_emoji_id)],
                    )
                    return
                except Exception:
                    logging.getLogger(__name__).debug(
                        "Custom emoji reaction unavailable in chat %s; using standard reaction",
                        chat.id, exc_info=True,
                    )
        except Exception:
            logging.getLogger(__name__).debug("Premium reaction pack unavailable", exc_info=True)

        smart_emojis = [
            "😌", "🌚", "😆", "🥸", "👀", "🤣", "💯", "🤧",
            "🙄", "😮‍💨", "🤨", "🤔", "😱", "😑", "🥴",
            "😀", "😃", "😄", "😁", "😅", "😂", "🙂", "😊",
            "😉", "😍", "🥰", "😘", "😎", "🤩", "🥳", "😇",
            "🤗", "🫡", "🤝", "👏", "🙌", "👍", "👌", "🫶",
            "💖", "❤️", "✨", "🔥", "⭐", "🌟", "🎉", "🎊",
            "💪", "🙏", "💐", "🫰", "🗿",
        ]

        # Match an emoji from the message text/caption first.
        content = message.text or message.caption or ""
        matches = [
            (content.find(emoji), emoji)
            for emoji in smart_emojis
            if emoji in content
        ]
        matched_emoji = min(matches)[1] if matches else None

        configured = await _rx_emojis(chat.id, category)
        if not configured:
            configured = smart_emojis

        # If no listed emoji appears, use a lightweight context-based choice.
        lower_content = content.lower()
        if matched_emoji:
            preferred = matched_emoji
        elif any(word in lower_content for word in (
            "congrat", "well done", "shabash", "sahi jawab", "correct",
        )):
            preferred = "💯"
        elif any(word in lower_content for word in (
            "lol", "lmao", "haha", "😂", "joke", "funny",
        )):
            preferred = "🤣"
        elif "?" in content or any(word in lower_content for word in (
            "why", "how", "kaise", "kyu", "kyun", "what",
        )):
            preferred = "🤔"
        elif any(word in lower_content for word in (
            "sad", "sorry", "miss you", "dukhi",
        )):
            preferred = "😭"
        else:
            preferred = __import__("random").choice(configured)

        # Wait 3 seconds before reacting.
        await asyncio.sleep(3)

        # Try the matched/context emoji first, then configured fallbacks.
        candidates = list(dict.fromkeys(
            [preferred] + configured + ["👀", "🤔"]
        ))

        for emoji in candidates:
            try:
                await context.bot.set_message_reaction(
                    chat_id=chat.id,
                    message_id=message.message_id,
                    reaction=[ReactionTypeEmoji(emoji)],
                )
                return
            except Exception:
                logging.getLogger(__name__).warning(
                    "Reaction %s failed in chat %s; trying fallback: %s",
                    emoji,
                    chat.id,
                    __import__("traceback").format_exc(),
                )

    except Exception:
        logging.getLogger(__name__).warning(
            "Eyes reaction failed in chat %s: %s",
            chat.id,
            __import__("traceback").format_exc(),
        )


# ============================================================
# OWNER DM REACTION CONTROL PANEL
# ============================================================

REACTION_EMOJI_CHOICES = [
    "👀", "❤️", "🔥", "👍", "👎", "😁",
    "🎉", "🤔", "👏", "💯", "😍", "🤩",
    "🙏", "💔", "⚡", "🥰", "🤯", "😢",
]


async def _rx_get_mode(chat_id: int) -> str:
    from app.db.session import engine
    from sqlalchemy import text

    async with engine.connect() as conn:
        result = await conn.execute(
            text("""
                SELECT mode FROM group_eyes_reaction_modes
                WHERE chat_id = :chat_id
            """),
            {"chat_id": chat_id},
        )
        row = result.fetchone()
        return row[0] if row else "both"


async def _rx_set_mode(chat_id: int, mode: str) -> None:
    if mode not in ("admin_owner", "members", "both"):
        raise ValueError("Invalid reaction mode")

    from app.db.session import engine
    from sqlalchemy import text

    async with engine.begin() as conn:
        await conn.execute(
            text("""
                INSERT INTO group_eyes_reaction_modes (chat_id, mode)
                VALUES (:chat_id, :mode)
                ON CONFLICT (chat_id) DO UPDATE SET mode = excluded.mode
            """),
            {"chat_id": chat_id, "mode": mode},
        )


async def _rx_emojis(chat_id: int, category: str = "admin_owner") -> list[str]:
    if category not in ("admin_owner", "members"):
        return []

    from app.db.session import engine
    from sqlalchemy import text

    async with engine.connect() as conn:
        result = await conn.execute(
            text("""
                SELECT emoji FROM group_eyes_reaction_category_emojis
                WHERE chat_id = :chat_id AND category = :category
                ORDER BY emoji
            """),
            {"chat_id": chat_id, "category": category},
        )
        return [row[0] for row in result.fetchall()]


async def _rx_panel_text(
    chat_id: int, category: str = "admin_owner"
) -> str:
    from app.db.session import engine
    from sqlalchemy import text

    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT title FROM groups WHERE id = :id"),
            {"id": chat_id},
        )
        row = result.fetchone()

    title = row[0] if row else str(chat_id)
    enabled = await _eyes_is_enabled(chat_id)
    mode = await _rx_get_mode(chat_id)
    admin_emojis = await _rx_emojis(chat_id, "admin_owner")
    member_emojis = await _rx_emojis(chat_id, "members")

    mode_labels = {
        "admin_owner": "👑 Admin + Owner",
        "members": "👥 Members",
        "both": "🔄 Both",
    }
    category_label = (
        "👑 Admin + Owner" if category == "admin_owner" else "👥 Members"
    )

    return (
        "🎛️ REACTION CONTROL PANEL\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👥 Group: {title}\n"
        f"🆔 ID: {chat_id}\n"
        f"⚙️ Status: {'🟢 ON' if enabled else '🔴 OFF'}\n"
        f"🎯 Mode: {mode_labels.get(mode, '🔄 Both')}\n\n"
        f"👑 Admin/Owner emojis: "
        f"{' '.join(admin_emojis) if admin_emojis else '👀 (default)'}\n"
        f"👥 Member emojis: "
        f"{' '.join(member_emojis) if member_emojis else '👀 (default)'}\n\n"
        f"✏️ Editing: {category_label}\n"
        "One reaction will be applied per eligible message."
    )


async def _rx_panel_keyboard(
    chat_id: int, category: str = "admin_owner"
):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    enabled = await _eyes_is_enabled(chat_id)
    mode = await _rx_get_mode(chat_id)

    categories = [
        ("👑 Admin/Owner", "admin_owner"),
        ("👥 Members", "members"),
    ]
    category_row = [
        InlineKeyboardButton(
            ("✅ " if category == key else "") + label,
            callback_data=f"rx:category:{chat_id}:{key}",
        )
        for label, key in categories
    ]

    mode_row = [
        InlineKeyboardButton(
            ("✅ " if mode == key else "") + label,
            callback_data=f"rx:mode:{chat_id}:{key}",
        )
        for label, key in (
            ("👑 Admin", "admin_owner"),
            ("👥 Members", "members"),
            ("🔄 Both", "both"),
        )
    ]

    return InlineKeyboardMarkup([
        [InlineKeyboardButton(
            "🔴 Turn OFF" if enabled else "🟢 Turn ON",
            callback_data=f"rx:toggle:{chat_id}:{category}",
        )],
        mode_row,
        category_row,
        [
            InlineKeyboardButton(
                "➕ Add Emoji",
                callback_data=f"rx:addmenu:{chat_id}:{category}",
            ),
            InlineKeyboardButton(
                "➖ Remove Emoji",
                callback_data=f"rx:removemenu:{chat_id}:{category}",
            ),
        ],
        [InlineKeyboardButton(
            "🔄 Refresh",
            callback_data=f"rx:group:{chat_id}:{category}",
        )],
        [InlineKeyboardButton(
            "⬅️ Group List", callback_data="rx:home"
        )],
    ])


async def _rx_show_group(
    query, chat_id: int, category: str = "admin_owner"
):
    if category not in ("admin_owner", "members"):
        category = "admin_owner"

    await _rx_safe_edit(
        query,
        await _rx_panel_text(chat_id, category),
        reply_markup=await _rx_panel_keyboard(chat_id, category),
    )


async def _rx_safe_edit(query, text, reply_markup=None):
    """Avoid treating unchanged Telegram panel messages as failures."""
    try:
        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
        )
    except Exception as exc:
        if "Message is not modified" not in str(exc):
            raise

async def _rx_show_groups(query):
    import asyncio
    from app.db.session import engine
    from sqlalchemy import text
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    bot = query.get_bot()
    me = await bot.get_me()

    async with engine.connect() as conn:
        result = await conn.execute(text("""
            SELECT id, title FROM groups
            ORDER BY title COLLATE NOCASE
        """))
        saved_groups = result.fetchall()

    # Verify group membership concurrently, with a modest API limit.
    semaphore = asyncio.Semaphore(5)

    async def verify_group(chat_id, title):
        async with semaphore:
            try:
                member = await bot.get_chat_member(
                    chat_id=int(chat_id),
                    user_id=me.id,
                )
                if member.status in ("member", "administrator", "creator"):
                    return (chat_id, title)
            except Exception:
                pass
            return None

    checked = await asyncio.gather(
        *(verify_group(chat_id, title)
          for chat_id, title in saved_groups)
    )
    groups = [item for item in checked if item is not None][:50]

    if not groups:
        await _rx_safe_edit(
            query,
            "⚠️ No active group was verified.\n"
            'Verify that the bot is added to the group and has access.\n\n'
            '🔄 To try again, /Reactions kholo.',
        )
        return

    keyboard = [
        [InlineKeyboardButton(
            str(title)[:55], callback_data=f"rx:group:{chat_id}"
        )]
        for chat_id, title in groups
    ]
    keyboard.append([
        InlineKeyboardButton("🔄 Refresh Groups", callback_data="rx:home")
    ])

    await _rx_safe_edit(
        query,
        "🎛️ REACTION CONTROL PANEL\n\n"
        f"Live groups: {len(groups)}\n"
        'Select a group:',
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def reactions_panel_command(update, context):
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or (not _elisha_is_owner(user.id)):
        return
    if not chat or chat.type != "private":
        await message.reply_text("Please DM me and use /Reactions.")
        return

    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    await message.reply_text(
        '🎛️ REACTION CONTROL PANEL\n\nSelect a group:',
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("📋 Select Group", callback_data="rx:home")
        ]]),
    )


async def reactions_panel_callback(update, context):
    query = update.callback_query
    user = update.effective_user

    if not query:
        return
    if not user or (not _elisha_is_owner(user.id)):
        return
    if not query.message or query.message.chat.type != "private":
        await query.answer()
        return

    await query.answer()
    data = query.data or ""

    try:
        if data == "rx:home":
            await _rx_show_groups(query)
            return

        parts = data.split(":", 4)
        if len(parts) < 3 or parts[0] != "rx":
            return

        action = parts[1]
        chat_id = int(parts[2])
        valid_categories = ("admin_owner", "members")
        category = "admin_owner"

        if len(parts) >= 4 and parts[3] in valid_categories:
            category = parts[3]

        from app.db.session import engine
        from sqlalchemy import text

        async with engine.connect() as conn:
            result = await conn.execute(
                text("SELECT 1 FROM groups WHERE id = :id"),
                {"id": chat_id},
            )
            if result.fetchone() is None:
                await _rx_safe_edit(query, 'Group not found in the database.')
                return

        if action == "group":
            await _rx_show_group(query, chat_id, category)
            return

        if action == "toggle":
            await _eyes_set_enabled(
                chat_id, not await _eyes_is_enabled(chat_id)
            )
            await _rx_show_group(query, chat_id, category)
            return

        if action == "mode" and len(parts) >= 4:
            mode = parts[3]
            if mode not in ("admin_owner", "members", "both"):
                await _rx_safe_edit(
                    query,
                    "Invalid mode.",
                    reply_markup=await _rx_panel_keyboard(chat_id, category),
                )
                return
            await _rx_set_mode(chat_id, mode)
            await _rx_show_group(query, chat_id, category)
            return

        if action == "category" and len(parts) >= 4:
            category = parts[3]
            if category not in valid_categories:
                return
            await _rx_show_group(query, chat_id, category)
            return

        if action in ("addmenu", "removemenu"):
            from telegram import InlineKeyboardButton, InlineKeyboardMarkup

            existing = await _rx_emojis(chat_id, category)
            adding = action == "addmenu"
            choices = (
                [e for e in REACTION_EMOJI_CHOICES if e not in existing]
                if adding else existing
            )

            if not choices:
                await _rx_safe_edit(
                    query,
                    'No emojis are available in this category.',
                    reply_markup=await _rx_panel_keyboard(chat_id, category),
                )
                return

            prefix = "add" if adding else "removeone"
            heading = (
                f"➕ Add Emoji — {category}:"
                if adding else f"➖ Remove Emoji — {category}:"
            )
            rows = [
                [InlineKeyboardButton(
                    emoji,
                    callback_data=f"rx:{prefix}:{chat_id}:{category}:{emoji}",
                )]
                for emoji in choices
            ]
            rows.append([InlineKeyboardButton(
                "⬅️ Back",
                callback_data=f"rx:group:{chat_id}:{category}",
            )])
            await _rx_safe_edit(
                query, heading, reply_markup=InlineKeyboardMarkup(rows)
            )
            return

        if action in ("add", "removeone"):
            # New callback format: rx:add:chat_id:category:emoji
            # Also accept old panels: rx:add:chat_id:emoji
            if len(parts) >= 5:
                category = parts[3]
                emoji = parts[4]
            elif len(parts) == 4:
                category = "admin_owner"
                emoji = parts[3]
            else:
                return

            if category not in valid_categories:
                return
            if emoji not in REACTION_EMOJI_CHOICES:
                await _rx_show_group(query, chat_id, category)
                return

            async with engine.begin() as conn:
                if action == "add":
                    await conn.execute(
                        text("""
                            INSERT INTO group_eyes_reaction_category_emojis
                                (chat_id, category, emoji)
                            VALUES (:chat_id, :category, :emoji)
                            ON CONFLICT (chat_id, category, emoji) DO NOTHING
                        """),
                        {
                            "chat_id": chat_id,
                            "category": category,
                            "emoji": emoji,
                        },
                    )
                else:
                    await conn.execute(
                        text("""
                            DELETE FROM group_eyes_reaction_category_emojis
                            WHERE chat_id = :chat_id
                              AND category = :category
                              AND emoji = :emoji
                        """),
                        {
                            "chat_id": chat_id,
                            "category": category,
                            "emoji": emoji,
                        },
                    )

            await _rx_show_group(query, chat_id, category)

    except Exception:
        logging.getLogger(__name__).exception(
            "Reaction panel callback failed"
        )
        try:
            await query.message.reply_text(
                'Panel action failed. Please check the bot logs.'
            )
        except Exception:
            pass


async def _recover_autoquiz_jobs(application) -> None:
    """Resume durable AutoQuiz jobs left running across a bot restart."""
    try:
        from app.handlers.quiz import _run_background_autoquiz

        service = AutoQuizJobService()
        jobs = await service.get_active_jobs()

        if not jobs:
            print("♻️ AutoQuiz recovery: no active jobs.")
            return

        recovery_tasks = application.bot_data.setdefault(
            "autoquiz_recovery_tasks",
            {},
        )

        recovered = 0

        for job in jobs:
            job_id = int(job.id)

            # Never create two recovery workers for the same job.
            existing_task = recovery_tasks.get(job_id)

            if (
                existing_task is not None
                and not existing_task.done()
            ):
                print(
                    "⚠️ AutoQuiz recovery already running for "
                    f"job={job_id}; skipping duplicate."
                )
                continue

            async def _resume_one(current_job):
                current_job_id = int(current_job.id)

                try:
                    # Build a real PTB CallbackContext for the
                    # recovered owner's user_data namespace.
                    context = ContextTypes.DEFAULT_TYPE(
                        application=application,
                        chat_id=current_job.progress_chat_id,
                        user_id=current_job.owner_id,
                    )

                    context.user_data["autoquiz_job_id"] = (
                        current_job_id
                    )
                    context.user_data["quiz_subject"] = (
                        current_job.subject
                    )
                    context.user_data["quiz_chapter"] = (
                        current_job.chapter
                    )
                    context.user_data["quiz_subjects"] = [
                        current_job.subject
                    ]
                    context.user_data["quiz_chapters"] = [
                        current_job.chapter
                    ]

                    context.user_data[
                        "quiz_chapter_details"
                    ] = []

                    context.user_data[
                        "autoquiz_requested_count"
                    ] = int(current_job.requested_count)

                    context.user_data[
                        "autoquiz_generation_status"
                    ] = "starting"

                    context.user_data[
                        "autoquiz_generation_error"
                    ] = None

                    context.user_data[
                        "autoquiz_progress_chat_id"
                    ] = current_job.progress_chat_id

                    context.user_data[
                        "autoquiz_progress_message_id"
                    ] = current_job.progress_message_id

                    context.user_data[
                        "autoquiz_generated_questions"
                    ] = []

                    context.user_data[
                        "question_batch_generation"
                    ] = context.user_data.get(
                        "question_batch_generation",
                        0,
                    ) + 1

                    await _run_background_autoquiz(
                        context,
                        int(current_job.requested_count),
                        job_id=current_job_id,
                        resume=True,
                    )

                except asyncio.CancelledError:
                    raise

                except Exception as exc:
                    print(
                        "❌ AutoQuiz recovery failed for "
                        f"job={current_job_id}: "
                        f"{type(exc).__name__}: {exc!r}"
                    )

                    try:
                        await service.update_status(
                            current_job_id,
                            status="failed",
                            last_error=str(exc),
                        )
                    except Exception as persist_exc:
                        print(
                            "⚠️ Failed to persist recovery failure "
                            f"for job={current_job_id}: "
                            f"{type(persist_exc).__name__}: "
                            f"{persist_exc!r}"
                        )

            task = asyncio.create_task(
                _resume_one(job)
            )

            recovery_tasks[job_id] = task
            recovered += 1

        print(
            "♻️ AutoQuiz recovery started: "
            f"{recovered} job(s)."
        )

    except Exception as exc:
        print(
            "❌ AutoQuiz startup recovery failed: "
            f"{type(exc).__name__}: {exc!r}"
        )


async def post_init(application) -> None:

    # Purge expired Group AI history globally at startup. Per-group cleanup
    # on each save alone leaves stale rows behind for inactive groups.
    try:
        from app.services.group_ai_memory import cleanup_group_memory
        deleted_memory_rows = await cleanup_group_memory()
        logging.getLogger("elisha.bot").info(
            "Group AI memory startup cleanup removed %s expired rows",
            deleted_memory_rows,
        )
    except Exception:
        logging.getLogger("elisha.bot").warning(
            "Group AI memory startup cleanup failed; continuing startup",
            exc_info=True,
        )

    application.create_task(recover_contact_owner_deletions(application), name="elisha_recover_contact_owner_v95")
    # ELISHA_BANLIST_BOOT_CLEAN_V82_2: Auto-clean AI-covered & non-abuse manual banned words once on deploy
    try:
        from app.handlers.ban_words import run_startup_banlist_autoclean as _run_bw_clean_v82_2
        application.create_task(_run_bw_clean_v82_2(application.bot), name="elisha_banlist_autoclean_v82_2")
    except Exception:
        pass

    # ELISHA_COMMAND_MENUS_V97_DELEGATED: All 4 role-based slash menus
    # (Owner DM 100, Members DM 14, Group Members 12, Group Admins 30 + -1004424008724 fix)
    # are published cleanly by `initialize_owner_command_manager(application)` below.

    # Additive migrations for AutoQuiz question presentation. Existing rows
    # default to Normal, preserving legacy quizzes and in-flight jobs.
    from app.db.session import engine

    async with engine.begin() as conn:
        for table, column, declaration in (
            ("questions", "question_type", "VARCHAR(32) NOT NULL DEFAULT 'normal'"),
            ("autoquiz_jobs", "question_style", "VARCHAR(32) NOT NULL DEFAULT 'normal'"),
        ):
            result = await conn.exec_driver_sql(f"PRAGMA table_info({table})")
            columns = {row[1] for row in result.fetchall()}
            if columns and column not in columns:
                await conn.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"
                )
                print(f"Added {table}.{column}", flush=True)

    from app.services.pdf_realtime_monitor import start_pdf_realtime_monitor
    await start_pdf_realtime_monitor(application)
    from app.handlers.group_access import start_group_delete_workers
    await start_group_delete_workers(application)
    await start_topic_auto_delete_worker(application)

    # Start MTProto history recovery for protected forum topics.
    from app.services.topic_auto_delete_recovery import (
        start_topic_auto_delete_recovery_worker,
    )
    await start_topic_auto_delete_recovery_worker(application)

    from app.handlers.owner_command_manager import initialize_owner_command_manager
    application.create_task(initialize_owner_command_manager(application), name="elisha_owner_cmd_menu_v95")

    # Dedicated owner-only /chup lock/cache and high-concurrency delete queue.
    await start_chup_workers(application)

    from telegram.ext import CallbackQueryHandler, CommandHandler
    from app.db.session import engine

    groq_telemetry_queue = asyncio.Queue(maxsize=100)
    configure_groq_telemetry(
        asyncio.get_running_loop(),
        groq_telemetry_queue,
    )

    application.bot_data["groq_telemetry_queue"] = groq_telemetry_queue
    application.bot_data["groq_telemetry_task"] = asyncio.create_task(
        _groq_telemetry_consumer(
            application,
            groq_telemetry_queue,
        )
    )

    # Replay any owner alerts that were persisted before a crash/shutdown.
    from app.services.provider_rotation import pending_notifications
    for pending_event in pending_notifications():
        await groq_telemetry_queue.put(pending_event)

    async with engine.begin() as conn:
        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS group_spam_restrictions (
                chat_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                user_name TEXT,
                restricted_until DATETIME NOT NULL,
                reason TEXT NOT NULL,
                saved_permissions TEXT NOT NULL,
                created_at DATETIME NOT NULL,
                PRIMARY KEY (chat_id, user_id)
            )
            """
        )

    async with engine.begin() as conn:
        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS emergency_mute_settings (
                chat_id BIGINT NOT NULL,
                thread_id INTEGER NOT NULL,
                enabled BOOLEAN NOT NULL DEFAULT 0,
                admins_exempt BOOLEAN NOT NULL DEFAULT 1,
                updated_at DATETIME NOT NULL,
                PRIMARY KEY (chat_id, thread_id)
            )
            """
        )

        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS emergency_mute_exempt_topics (
                chat_id BIGINT NOT NULL,
                thread_id INTEGER NOT NULL,
                exempt_by BIGINT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, thread_id)
            )
            """
        )

    async with engine.begin() as conn:
        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS total_silence_settings (
                chat_id BIGINT PRIMARY KEY,
                enabled BOOLEAN NOT NULL DEFAULT 0,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

    async with engine.begin() as conn:
        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS group_eyes_reaction_settings (
                chat_id BIGINT PRIMARY KEY,
                enabled BOOLEAN NOT NULL DEFAULT FALSE,
                updated_at DATETIME NOT NULL
            )
            """
        )

        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS group_eyes_reaction_emojis (
                chat_id BIGINT NOT NULL,
                emoji TEXT NOT NULL,
                PRIMARY KEY (chat_id, emoji)
            )
            """
        )

        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS group_eyes_reaction_modes (
                chat_id BIGINT PRIMARY KEY,
                mode TEXT NOT NULL DEFAULT 'both'
                    CHECK (mode IN ('admin_owner', 'members', 'both'))
            )
            """
        )

        await conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS group_eyes_reaction_category_emojis (
                chat_id BIGINT NOT NULL,
                category TEXT NOT NULL
                    CHECK (category IN ('admin_owner', 'members')),
                emoji TEXT NOT NULL,
                PRIMARY KEY (chat_id, category, emoji)
            )
            """
        )

        # Preserve legacy emojis by copying them into both categories.
        await conn.exec_driver_sql(
            """
            INSERT INTO group_eyes_reaction_category_emojis
                (chat_id, category, emoji)
            SELECT chat_id, 'admin_owner', emoji
            FROM group_eyes_reaction_emojis
            WHERE 1 = 1
            ON CONFLICT (chat_id, category, emoji) DO NOTHING
            """
        )
        await conn.exec_driver_sql(
            """
            INSERT INTO group_eyes_reaction_category_emojis
                (chat_id, category, emoji)
            SELECT chat_id, 'members', emoji
            FROM group_eyes_reaction_emojis
            WHERE 1 = 1
            ON CONFLICT (chat_id, category, emoji) DO NOTHING
            """
        )

    application.bot_data["_group_spam_expiry_task"] = (
        asyncio.create_task(
            _group_spam_expiry_worker(application)
        )
    )

    await start_yakeen_scheduler(application)
    await start_shayari_scheduler(application)

    # Start the IST 7 PM group / 8 PM personal Study Tracker reminders.
    from app.handlers.study_tracker import study_notification_loop
    application.bot_data["study_tracker_task"] = asyncio.create_task(
        study_notification_loop(application)
    )
    try:
        from app.handlers.daily_countdown_studio import daily_countdown_scheduler_loop
        application.bot_data["daily_countdown_task"] = asyncio.create_task(
            daily_countdown_scheduler_loop(application)
        )
    except Exception as _cd_loop_exc:
        print(f"⚠️ daily_countdown_scheduler_loop failed: {_cd_loop_exc}", flush=True)

    # One-time manual Yakeen resend trigger.
    resend_trigger = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".yakeen_manual_resend")

    if os.path.exists(resend_trigger):
        try:
            os.remove(resend_trigger)
            print("📚 Manual Yakeen resend triggered.", flush=True)
            await send_yakeen_announcements(
                application,
                delete_first=True,
            )
        except Exception as exc:
            print(
                f"🙂‍↔️ Manual Yakeen resend failed: {exc}",
                flush=True,
            )

    # OWNER_STARTUP_ALERT_V1
    # Notify the owner after startup initialization reaches this point.
    restart_trigger = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        ".restart_pending",
    )
    is_restart = os.path.exists(restart_trigger)
    notification_sent = False

    # ELISHA_ONLINE_COOLDOWN_V71: avoid duplicate online alerts within 90s
    _v71_cd_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", ".last_online_notify_ts")
    _v71_skip_online = False
    try:
        import time as _t71
        if not is_restart and os.path.exists(_v71_cd_file):
            _prev_t = float(open(_v71_cd_file, "r", encoding="utf-8").read().strip() or "0")
            if (_t71.time() - _prev_t) < 25.0:
                _v71_skip_online = True
        if not _v71_skip_online:
            os.makedirs(os.path.dirname(_v71_cd_file), exist_ok=True)
            with open(_v71_cd_file, "w", encoding="utf-8") as _fh71:
                _fh71.write(str(_t71.time()))
    except Exception:
        pass
    for attempt in ([] if _v71_skip_online else range(1, 4)):
        try:
            if is_restart:
                notification_text = (
                    "🔄 ELISHA RESTARTED\n\n"
                    "🟢 Bot startup initialization completed.\n"
                    "✅ Telegram application is ready."
                )
            else:
                notification_text = (
                    "🟢 ELISHA IS ONLINE!\n\n"
                    "✅ Bot startup initialization completed.\n"
                    "🤖 Telegram application is ready."
                )

            sent_message = await application.bot.send_message(
                chat_id=OWNER_ID,
                text=notification_text,
            )
            notification_sent = True

            print(
                "OWNER_STARTUP_NOTIFICATION_SENT "
                f"chat_id={sent_message.chat_id} "
                f"restart={is_restart} attempt={attempt}",
                flush=True,
            )
            break

        except Exception as exc:
            print(
                "OWNER_STARTUP_NOTIFICATION_FAILED "
                f"attempt={attempt}/3 error={exc!r}",
                flush=True,
            )
            if attempt < 3:
                await asyncio.sleep(2)

    if is_restart and notification_sent:
        try:
            os.remove(restart_trigger)
        except FileNotFoundError:
            pass
    elif is_restart:
        print(
            "Restart marker retained because owner notification failed.",
            flush=True,
        )

    # ELISHA_SAFE_POST_INIT_V71: isolated startup workers so no single worker error can crash-loop bot.py!
    # ELISHA_BOT_TURBO_V95: strict 12s timeout so NO worker can ever freeze bot startup!
    async def _v71_safe_start(label: str, fn, *args, **kwargs):
        try:
            res = fn(*args, **kwargs)
            if asyncio.iscoroutine(res):
                await asyncio.wait_for(res, timeout=12.0)
        except asyncio.TimeoutError:
            print(f"⚠️ post_init timeout (>12s) skipped {label} so polling stays fast", flush=True)
        except Exception as _exc71:
            logging.getLogger(__name__).exception("post_init worker %s failed (non-fatal): %s", label, _exc71)
            print(f"⚠️ post_init skipped {label}: {type(_exc71).__name__}: {_exc71}", flush=True)

    scheduler = application.bot_data.get("quiz_run_scheduler")
    if scheduler is not None:
        await _v71_safe_start("quiz_run_scheduler", scheduler.start)

    application.bot_data["autoquiz_recovery_task"] = asyncio.create_task(
        _recover_autoquiz_jobs(application)
    )

    from app.handlers.group_access import start_mute_cache_worker
    await _v71_safe_start("mute_cache_worker", start_mute_cache_worker, application)
    from app.services.quiet_mode_service import refresh_quiet_mode_cache
    await _v71_safe_start("quiet_mode_cache", refresh_quiet_mode_cache)
    from app.handlers.nightmode import start_quiet_mode_worker
    await _v71_safe_start("quiet_mode_worker", start_quiet_mode_worker, application)

    from app.handlers.mute_media_guard import start_mute_media_guard
    await _v71_safe_start("mute_media_guard", start_mute_media_guard, application)

    from app.handlers.total_silence import start_total_silence_worker
    await _v71_safe_start("total_silence_worker", start_total_silence_worker, application)

    from app.handlers.promo_hub import start_promo_hub_worker
    await _v71_safe_start("promo_hub_worker", start_promo_hub_worker, application)
    from app.handlers.sticker_ban_manager import start_sticker_ban_worker
    await _v71_safe_start("sticker_ban_worker", start_sticker_ban_worker, application)
    from app.services.chatautomation_userbot import start_chatautomation_bridge
    application.create_task(_v71_safe_start("chatautomation_bridge", start_chatautomation_bridge, application), name="elisha_chatauto_bridge_v95")

    from app.handlers.sticker_delete_mode import start_sticker_delete_worker
    await _v71_safe_start("sticker_delete_worker", start_sticker_delete_worker, application)

    from app.handlers.sticker_silence import start_sticker_silence_worker
    await _v71_safe_start("sticker_silence_worker", start_sticker_silence_worker, application)

    # Load personal mute IDs once for in-memory message checks.
    try:
        from app.handlers.personal_mute import warm_personal_mute_cache
        await warm_personal_mute_cache()
    except Exception:
        logging.getLogger(__name__).exception(
            "Personal mute cache warmup failed; handler will use DB fallback"
        )

    # Owner-only AI question generation dashboard.
    from app.services.library_generation_dashboard import start_library_generation_dashboard
    start_library_generation_dashboard(application, OWNER_ID)

    # DRIP_PRACTICE_RECOVERY_V1: resume saved random deck/cursor after restart.
    try:
        from app.services.drip_engine import restore_active_drips
        await restore_active_drips(application.bot)
    except Exception:
        logging.getLogger(__name__).exception("Drip Practice recovery failed")

    # All-Day Quiz recovery: restore active topic queues after restart.
    try:
        from app.handlers.all_day_quiz import recover_all_day_quizzes
        await recover_all_day_quizzes(application)
    except Exception:
        logging.getLogger(__name__).exception("All-Day Quiz recovery failed")

    # REBRAND_INTEGRATION_V1 startup
    try:
        from app.rebrand.integration import rebrand_post_init
        await rebrand_post_init(application)
    except Exception:
        logging.getLogger(__name__).exception("Rebrand startup failed")

    # ELISHA_MINIAPP_V1 startup: optional service; never block bot startup.
    try:
        from app.miniapp_server import start_miniapp_server
        await start_miniapp_server(application)
        try:
            from app.handlers.miniapp_command import sync_bot_menu_button
            application.create_task(sync_bot_menu_button(application.bot), name="elisha_sync_menu_btn_v95")
        except Exception:
            pass
    except Exception:
        logging.getLogger(__name__).exception(
            "Mini App startup failed; continuing without Mini App"
        )

    # ELISHA_RENDER_RAM_GUARD_V48: periodic malloc_trim + SQLite shrink + SIGUSR1 relief + /ram
    try:
        from app.services.render_ram_guard import start_render_ram_guard
        await start_render_ram_guard(application)
    except Exception:
        logging.getLogger(__name__).exception("Render RAM guard startup skipped")


async def post_stop(application) -> None:
    try:
        from app.services.render_ram_guard import stop_render_ram_guard
        await stop_render_ram_guard(application)
    except Exception:
        pass
    study_task = application.bot_data.get("study_tracker_task")
    if study_task is not None and not study_task.done():
        study_task.cancel()
        try:
            await study_task
        except asyncio.CancelledError:
            pass

    from app.handlers.group_access import (
        stop_group_delete_workers,
        stop_mute_cache_worker,
    )
    await stop_topic_auto_delete_worker(application)
    await stop_mute_cache_worker(application)
    await stop_group_delete_workers(application)

    await stop_chup_workers(application)


async def post_shutdown(application) -> None:
    # ELISHA_MINIAPP_V1 shutdown: release the local HTTP listener.
    try:
        from app.miniapp_server import stop_miniapp_server
        await stop_miniapp_server(application)
    except Exception:
        logging.getLogger(__name__).exception(
            "Mini App shutdown failed"
        )

    from app.services.pdf_realtime_monitor import stop_pdf_realtime_monitor
    await stop_pdf_realtime_monitor(application)
    from app.handlers.scanbooks import stop_scanbooks_scheduler
    await stop_scanbooks_scheduler(application)
    # Stop any AutoQuiz recovery workers before the application closes.
    recovery_tasks = application.bot_data.get(
        "autoquiz_recovery_tasks",
        {},
    )

    for job_id, task in list(recovery_tasks.items()):
        if task is not None and not task.done():
            task.cancel()

    for job_id, task in list(recovery_tasks.items()):
        if task is None:
            continue
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            print(
                "⚠️ AutoQuiz recovery shutdown error "
                f"for job={job_id}: "
                f"{type(exc).__name__}: {exc!r}"
            )

    recovery_tasks.clear()

    recovery_task = application.bot_data.pop(
        "autoquiz_recovery_task",
        None,
    )

    if recovery_task is not None and not recovery_task.done():
        recovery_task.cancel()

    if recovery_task is not None:
        try:
            await recovery_task
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            print(
                "⚠️ AutoQuiz recovery coordinator shutdown error: "
                f"{type(exc).__name__}: {exc!r}"
            )

    spam_task = application.bot_data.get(
        "_group_spam_expiry_task"
    )

    if spam_task is not None:
        spam_task.cancel()

        try:
            await spam_task
        except asyncio.CancelledError:
            pass

    await stop_yakeen_scheduler(application)
    await stop_shayari_scheduler(application)

    scheduler = application.bot_data.get("quiz_run_scheduler")

    if scheduler is not None:
        await scheduler.stop()

    telemetry_task = application.bot_data.get(
        "groq_telemetry_task"
    )

    if telemetry_task is not None:
        telemetry_task.cancel()

        try:
            await telemetry_task
        except asyncio.CancelledError:
            pass

    clear_groq_telemetry()

    # Stop the owner generation dashboard before its workers.
    try:
        from app.services.library_generation_dashboard import stop_library_generation_dashboard
        await stop_library_generation_dashboard(application)
    except Exception as exc:
        print(f"Generation dashboard shutdown error: {exc!r}", flush=True)

    # Disconnect Telethon before PTB closes the event loop.
    from app.services.telethon_resolver import close_telethon_client

    try:
        await close_telethon_client()
    except Exception as exc:
        print("TELETHON SHUTDOWN FAILED:", repr(exc), flush=True)

    # REBRAND_INTEGRATION_V1 shutdown
    try:
        from app.rebrand.integration import rebrand_post_shutdown
        await rebrand_post_shutdown(application)
    except Exception:
        logging.getLogger(__name__).exception("Rebrand shutdown failed")



async def restart_command(update, context):
    user = update.effective_user
    chat = update.effective_chat

    if not user or not chat or (not _elisha_is_owner(user.id)) or chat.type != "private":
        return

    message = update.effective_message

    # Mark this as an intentional owner-requested restart.
    restart_marker = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".restart_pending")

    try:
        with open(restart_marker, "w", encoding="utf-8") as f:
            f.write(str(user.id))

        # Confirm BEFORE the current bot process is terminated.
        await message.reply_text(
            "♻️ Restarting Elisha...\n\n"
            "Database and settings will remain safe."
        )

        await asyncio.sleep(1.5)

        # On Render (managed by render_start.py), NEVER launch bot_supervisor.sh (would spawn duplicate processes & OOM!).
        # Instead, trigger cloud DB sync & cleanly terminate self so render_start.py relaunches a single fresh bot.py.
        if os.environ.get("ELISHA_RENDER_MANAGED") == "1" or os.environ.get("RENDER"):
            try:
                import sync_state
                sync_state.request_instant_sync("owner_restart")
            except Exception:
                pass
            os.kill(os.getpid(), signal.SIGTERM)
            return

        # Launch the supervisor independently from the current
        # multi-threaded bot process. Do NOT use os.fork().
        supervisor = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_supervisor.sh")

        await asyncio.create_subprocess_exec(
            supervisor,
            "restart",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )

    except Exception:
        logging.getLogger("elisha.error").exception(
            "Telegram /restart failed to launch bot_supervisor.sh"
        )


async def global_error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Log unhandled update-processing errors."""
    error = context.error
    if error is None:
        return

    chat = getattr(update, "effective_chat", None)
    chat_id = getattr(chat, "id", None)
    update_id = getattr(update, "update_id", None)

    error_text = str(error)
    # These are benign Telegram-side races and should not flood bot.log.
    benign = (
        "query is too old",
        "query id is invalid",
        "message can't be deleted",
        "message to delete not found",
    )
    if any(marker in error_text.lower() for marker in benign):
        logging.getLogger("elisha.error").debug(
            "Benign Telegram update error update_id=%s chat_id=%s: %s",
            update_id,
            chat_id,
            error_text,
        )
        return

    logging.getLogger("elisha.error").error(
        "Unhandled update error update_id=%s chat_id=%s",
        update_id,
        chat_id,
        exc_info=(type(error), error, error.__traceback__),
    )


async def help_command(update, context):
    """ELISHA_HELP_CENTER_V78: Launch interactive A-to-Z Help & Command Center."""
    from app.services.help_center_pro import send_interactive_help
    await send_interactive_help(update, context)


async def silent_elisha_test_button(update, context):
    """Silently acknowledge Elisha announcement buttons.

    Telegram may deliver stale callback queries after a client/network delay.
    Those must never become noisy unhandled-update errors.
    """
    query = update.callback_query
    if not query:
        return

    try:
        await query.answer()
    except Exception as exc:
        # "Query is too old..." / invalid callback IDs are expected for stale
        # keyboards. Do not turn them into application-level failures.
        if "too old" in str(exc).lower() or "query id is invalid" in str(exc).lower():
            return
        logging.getLogger("elisha.error").debug(
            "Inert callback acknowledgement failed: %r", exc
        )



# BIG_EMOJI_AUTO_DELETE_V1
BIG_EMOJI_OWNER_IDS = _elisha_get_owner_ids()


async def delete_single_emoji_message(update, context):
    """Delete single-emoji messages from non-admin group members."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or chat.type not in ("group", "supergroup"):
        return

    # Exempt both configured owners.
    if user and user.id in BIG_EMOJI_OWNER_IDS:
        return

    if user is not None:
        from app.services.approved_members import is_approved_member
        if await is_approved_member(chat.id, user.id, "general_mute"):
            return

    # Anonymous admins may send messages as the group itself.
    sender_chat = getattr(message, "sender_chat", None)
    if sender_chat and sender_chat.id == chat.id:
        return

    # Fail safely if the sender cannot be identified.
    if not user or user.is_bot:
        return

    # FAST_DELETE_V3: cheap local single-emoji check first; the Telegram
    # admin lookup below only runs for real single-emoji messages.
    text = message.text or message.caption
    if not text:
        return

    try:
        import emoji
        matches = emoji.emoji_list(text.strip())

        # Exactly one emoji, with no additional text.
        if len(matches) != 1 or matches[0]["match_start"] != 0:
            return
        if matches[0]["match_end"] != len(text.strip()):
            return
    except Exception:
        return

    # Exempt administrators and the group creator.
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
    except Exception:
        logging.getLogger(__name__).warning(
            "Could not verify sender permissions; emoji message preserved."
        )
        return

    if member.status in ("administrator", "creator"):
        return

    try:
        await message.delete()
        from telegram.ext import ApplicationHandlerStop
        raise ApplicationHandlerStop
    except ApplicationHandlerStop:
        raise
    except Exception:
        logging.getLogger(__name__).warning(
            "Could not delete single-emoji message in chat %s",
            chat.id,
            exc_info=True,
        )



# LIVEQUESTIONS_ON_DEMAND_HANDLER_V2
async def _livequestions_cmd(update, context):
    user = update.effective_user if update else None
    owner_id = globals().get("OWNER_ID")
    if not user or not owner_id or (not _elisha_eq_owner(int(user.id), int(owner_id))):
        return
    if not update.effective_message:
        return
    try:
        from app.services import library_generation_dashboard as _lq
        text_out, kb = await _lq.build_livequestions_view()
    except Exception as exc:
        text_out, kb = f"⚠️ Live questions status error: <code>{exc}</code>", None
    await update.effective_message.reply_text(text_out, parse_mode="HTML", reply_markup=kb)


async def _livequestions_refresh_cb(update, context):
    query = update.callback_query
    if not query:
        return
    user = update.effective_user
    owner_id = globals().get("OWNER_ID")
    if not user or not owner_id or (not _elisha_eq_owner(int(user.id), int(owner_id))):
        await query.answer("⛔ Owner only.", show_alert=True)
        return
    try:
        from app.services import library_generation_dashboard as _lq
        text_out, kb = await _lq.build_livequestions_view()
        await query.edit_message_text(text_out, parse_mode="HTML", reply_markup=kb)
        await query.answer("✅ Updated!")
    except Exception as exc:
        if "message is not modified" in str(exc).lower():
            await query.answer("✅ Already up to date!")
        else:
            await query.answer(f"⚠️ {str(exc)[:120]}", show_alert=True)

# SILENT_NON_OWNER_GIVE_V1
async def _silent_non_owner_give(update, context):
    user = update.effective_user if update else None
    owner_id = globals().get("OWNER_ID")
    if not user or not owner_id or (not _elisha_eq_owner(int(user.id), int(owner_id))):
        from telegram.ext import ApplicationHandlerStop
        raise ApplicationHandlerStop()


def _v33_init_autoquiz_hook():
    try:
        from app.services import explanation_formatter_v33 as _ef33
        _ef33.install_telegram_autoquiz_blockquote_hook()
    except Exception:
        pass

_v33_init_autoquiz_hook()


def _v34_init_chat_history_hook():
    try:
        from app.handlers import chat_history_bot_v34 as _chb34
        _chb34.install_v34_ptb_autohook()
    except Exception:
        pass

_v34_init_chat_history_hook()


def _v37_init_aiquestions_hook():
    try:
        from app.handlers import aiquestions_v37_bot as _aiq37
        _aiq37.install_v37_aiquestions_autohook()
    except Exception:
        pass

_v37_init_aiquestions_hook()

def main() -> None:
    acquire_single_instance_lock()

    # Separate request pools: normal Bot API calls vs long polling.
    api_request = HTTPXRequest(
        connection_pool_size=64,
        connect_timeout=30,
        read_timeout=60,
        write_timeout=60,
        pool_timeout=10,
    )
    polling_request = HTTPXRequest(
        connection_pool_size=2,
        connect_timeout=30,
        read_timeout=60,
        write_timeout=60,
        pool_timeout=10,
    )

    application = (
        Application.builder()
        .token(BOT_TOKEN)
        .request(api_request)
        .get_updates_request(polling_request)
        .concurrent_updates(64)
        .post_init(post_init)
        .post_stop(post_stop)
        .post_shutdown(post_shutdown)
        .build()
    )

    # SENDFILE_SYSTEM_V1
    from app.handlers.sendfile import register_sendfile_handlers
    # PERMANENT_BLOCKLIST_V1
    from telegram.ext import TypeHandler
    from app.handlers.permanent_blocklist import permanent_blocklist_gate
    register_numbered_tag_handlers(application)

    application.add_handler(
        TypeHandler(Update, permanent_blocklist_gate),
        group=-100,
    )
    # ELISHA_SILENT_BLOCKLIST_V83: /sblock, /sunblock, /sblocklist & 1-tap Unblock buttons on FREE group=-22
    try:
        from app.handlers.permanent_blocklist import register_permanent_blocklist_handlers as _reg_sblk_v83
        _reg_sblk_v83(application)
    except Exception as _sblk_exc:
        print(f'⚠️ silent_blocklist v83 register skipped: {_sblk_exc}', flush=True)

    register_sendfile_handlers(application)

    # SENT_COMMANDS_V1
    from app.handlers.sent_commands import register_sent_handlers
    register_sent_handlers(application)

    # REBRAND_INTEGRATION_V1: use ELISHA's existing Application.
    from app.rebrand.integration import register_rebrand_handlers
    register_rebrand_handlers(application)

    # MELISHA_TEXT_STICKER_V1
    from app.handlers.sticker_maker import register_sticker_maker_handlers
    register_sticker_maker_handlers(application)

    # OWNER DM: import and manage Telegram sticker/custom-emoji packs.
    from app.handlers.premium_pack_manager import register_premium_pack_handlers
    register_premium_pack_handlers(application)

    # OWNER_ONLY_ADMIN_PROMOTION_V1
    register_promote_admin_handlers(application)


    # Delete single-emoji messages before regular group handlers.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.TEXT
            & ~filters.COMMAND,
            delete_single_emoji_message,
        ),
        group=-30,
    )


    # Interactive buttons for the scheduled single-message test announcement.
    application.add_handler(
        CallbackQueryHandler(
            elisha_test_announcement_callback,
            pattern=r"^elisha_test_select_(?:yakeen|nrts|yakeen3|yakeen4|abhiyaan700)$",
        ),
        group=-10,
    )

    # Keep the older image-announcement buttons inert.
    application.add_handler(
        CallbackQueryHandler(
            silent_elisha_test_button,
            pattern=r"^elisha_inert_(?:yakeen|nrts)$",
        ),
        group=-10,
    )

    application.add_error_handler(global_error_handler)

    scheduler = QuizRunScheduler(application)
    application.bot_data["quiz_run_scheduler"] = scheduler

    application.add_handler(todayquiz_handler)

    quiz_creation_handler = ConversationHandler(
        entry_points=[
            CommandHandler(
                "newquiz",
                newquiz_command,
                filters=filters.ChatType.PRIVATE,
            ),
            CallbackQueryHandler(
                create_quiz_start,
                pattern="^quiz_create$",
            ),
            CallbackQueryHandler(
                library_schedule_handoff,
                pattern=r"^library_schedule_launch$",
            ),
            # Allow a stale subject keyboard to recover into a new
            # conversation after a bot restart.
            CallbackQueryHandler(
                receive_quiz_subject,
                pattern=r"^quiz_(subject_|multi_subject_)",
            ),
            CallbackQueryHandler(
                quiz_navigation,
                pattern=r"^quiz_nav_(back_subject|cancel|reset)$",
            ),
        ],
        states={
            QUIZ_SUBJECT: [
                CallbackQueryHandler(
                    receive_quiz_subject,
                    pattern=r"^quiz_(subject_|multi_subject_)",
                ),
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(cancel|reset)$",
                ),
            ],
            QUIZ_QUESTIONS: [
                CallbackQueryHandler(
                    select_quiz_mode,
                    pattern=r"^quiz_mode_(auto|text|back_chapter)$",
                ),
                CallbackQueryHandler(
                    select_quiz_mode,
                    pattern=r"^quiz_auto_style_(normal|statement|assertion|mixed|back)$",
                ),
                CallbackQueryHandler(
                    select_autoquiz_count,
                    pattern=r"^quiz_auto_count_(10|20|30|45|custom|back)$",
                ),
                CallbackQueryHandler(
                    handle_library_question_count,
                    pattern=r"^library_count:(?:10|20|30|40|50|60|custom)$",
                ),
                CallbackQueryHandler(
                    autoquiz_continue_setup,
                    pattern=r"^autoquiz_continue_setup$",
                ),
                CallbackQueryHandler(
                    autoquiz_retry_remaining,
                    pattern=r"^autoquiz_retry_remaining$",
                ),
                CallbackQueryHandler(
                    receive_quiz_chapter,
                    pattern=r"^quiz_(chapter_|multi_chapter_|multi_back_subject$)",
                ),
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_subject|cancel|reset)$",
                ),
                CallbackQueryHandler(
                    queue_start_quiz,
                    pattern="^quiz_queue_start$",
                ),
                CallbackQueryHandler(
                    queue_save_quiz,
                    pattern="^quiz_queue_save$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_quiz_questions,
                ),
                MessageHandler(
                    filters.Document.ALL,
                    receive_quiz_questions_file,
                ),
            ],
            QUIZ_SCHEDULE: [
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_time|back_schedule|back_pick_time|cancel|reset)$",
                ),
                CallbackQueryHandler(
                    schedule_start_now,
                    pattern="^quiz_schedule_now$",
                ),
                CallbackQueryHandler(
                    schedule_pick_time,
                    pattern="^quiz_schedule_pick$",
                ),
                CallbackQueryHandler(
                    schedule_day_today,
                    pattern="^quiz_day_today$",
                ),
                CallbackQueryHandler(
                    schedule_day_tomorrow,
                    pattern="^quiz_day_tomorrow$",
                ),
                CallbackQueryHandler(
                    schedule_day_custom,
                    pattern="^quiz_day_custom$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_custom_quiz_date,
                ),
            ],
            QUIZ_PICK_TIME: [
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_schedule|cancel|reset)$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_quiz_pick_time,
                ),
            ],
            QUIZ_TITLE: [
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_schedule|cancel|reset)$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_quiz_title,
                ),
            ],
            QUIZ_TARGET_GROUP: [
                CallbackQueryHandler(
                    handle_quiz_preview_action,
                    pattern=r"^quiz_preview_(confirm|refresh|edit_questions|edit_timer|edit_schedule|edit_destination)$",
                ),
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_title|back_target|cancel|reset)$",
                ),
                CallbackQueryHandler(
                    select_quiz_target_group,
                    pattern=r"^quiz_target_group:-?\d+$",
                ),
                CallbackQueryHandler(
                    select_quiz_target_group,
                    pattern=r"^quiz_target_dm$",
                ),
            ],
            QUIZ_TIME: [
                CallbackQueryHandler(
                    quiz_navigation,
                    pattern=r"^quiz_nav_(back_questions|cancel|reset)$",
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_quiz_time,
                ),
                CommandHandler(
                    "skip",
                    receive_quiz_time,
                ),
            ],

        },
        fallbacks=[],
        allow_reentry=True,
    )

    personal_mute_dm_handler = ConversationHandler(
        entry_points=[
            CommandHandler(
                "personalmute",
                personal_mute_dm_start,
                filters=filters.ChatType.PRIVATE,
            ),
        ],
        states={
            DM_GROUP: [
                CallbackQueryHandler(
                    personal_mute_dm_group,
                    pattern=r"^pmd_(group:-?[0-9]+|cancel)$",
                ),
            ],
            DM_SEARCH: [
                MessageHandler(
                    filters.ChatType.PRIVATE & filters.TEXT,
                    personal_mute_dm_search,
                ),
            ],
            DM_MEMBER: [
                CallbackQueryHandler(
                    personal_mute_dm_member,
                    pattern=r"^pmd_(user:[0-9]+|cancel)$",
                ),
                CallbackQueryHandler(
                    personal_mute_dm_page,
                    pattern=r"^pmd_page:[0-9]+$",
                ),
                CallbackQueryHandler(
                    personal_mute_dm_search_prompt,
                    pattern=r"^pmd_search$",
                ),
            ],
            DM_DURATION: [
                CallbackQueryHandler(
                    personal_mute_dm_duration,
                    pattern=r"^pmd_(duration:[0-9]+|cancel)$",
                ),
            ],
        },
        fallbacks=[
            CommandHandler(
                "cancel",
                personal_mute_dm_cancel,
                filters=filters.ChatType.PRIVATE,
            ),
        ],
        allow_reentry=True,
    )

    application.add_handler(personal_mute_dm_handler)
    application.add_handler(
        CommandHandler("setalldayquiz", setalldayquiz_command, filters=filters.ChatType.GROUPS)
    )
    application.add_handler(
    CommandHandler("setquiz", setquiz_command,
    filters=filters.ChatType.GROUPS)
    )

    # Yakeen NEET 2.0 — upcoming test syllabus
    # Available to all group members.
    application.add_handler(
    CommandHandler(
    "yakeen",
    yakeen_command,
    filters=filters.ChatType.GROUPS | filters.ChatType.PRIVATE,
    )
    )

    application.add_handler(
    CommandHandler(
    "rts",
    rts_command,
    filters=filters.ChatType.GROUPS | filters.ChatType.PRIVATE,
    )
    )
    try:
        from app.handlers.yakeen_rts_studio import install as _install_yk_rts_studio
        _install_yk_rts_studio(application)
    except Exception as _yk_studio_exc:
        print(f"⚠️ yakeen_rts_studio install failed: {_yk_studio_exc}", flush=True)

    # Owner-only: save the current Forum Topic for daily Yakeen announcements.
    # Owner-only: save the current Forum Topic for daily Yakeen announcements.
    application.add_handler(
    CommandHandler(
    "yakeenannouncement",
    yakeen_announcement_command,
    filters=filters.ChatType.GROUPS,
    )
    )

    # Owner-only: refresh the current Yakeen topic announcement five times.
    application.add_handler(
        CommandHandler(
            "yakeen5",
            yakeen5_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    # Owner-only: save the Forum Topic for manual poll announcements.
    application.add_handler(
    CommandHandler(
    "pollannouncement",
    pollannouncement_command,
    filters=filters.ChatType.GROUPS,
    )
    )

    application.add_handler(
    CommandHandler(
    "setliveleaderboard",
    setliveleaderboard_command,
    filters=filters.ChatType.GROUPS,
    )
    )

    application.add_handler(
        CommandHandler(
            "restart",
            restart_command,
            filters=filters.ChatType.PRIVATE,
        )
    )

    application.add_handler(
        CommandHandler("start", start_handler)
    )

    # YPT ONLY: owner registration list
    application.add_handler(
        CommandHandler("yptlist", yptlist_command)
    )



    # ============================================================
    # TOPIC-WISE SHAYARI AUTO MODE
    # /shayari     -> current topic / General Topic ON
    # /shayarioff  -> current topic / General Topic OFF
    # ============================================================

    application.add_handler(
        CommandHandler("help", help_command),
    )
    # ELISHA_HELP_CB_REG_V78: Interactive /help buttons on 100% free group=-21
    try:
        from app.services.help_center_pro import help_center_callback as _elhelp_cb_v78
        application.add_handler(
            CallbackQueryHandler(_elhelp_cb_v78, pattern=r"^elhelp:"),
            group=-21,
        )
    except Exception as _eh78_exc:
        print(f'⚠️ help_center_pro v78 callback skipped: {_eh78_exc}', flush=True)

    application.add_handler(
        CommandHandler(
            "shayari",
            shayari_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    application.add_handler(
        CommandHandler(
            "shayarioff",
            shayarioff_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    application.add_handler(
        CommandHandler(
            "richest",
            richest_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    application.add_handler(
        CommandHandler("take", take_command, filters=filters.ChatType.GROUPS)
    )
    application.add_handler(
        CommandHandler("protect", protect_command, filters=filters.ChatType.GROUPS)
    )
    application.add_handler(
        CallbackQueryHandler(steal_callback, pattern=r"^sp:[0-9]+:[ABCD]$")
    )
    application.add_handler(
        CallbackQueryHandler(protect_callback, pattern=r"^sp_protect:[0-9]+:(3|6|12|24)$")
    )

    application.add_handler(
        CommandHandler(
            "profile",
            profile_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    from app.handlers.menu_callbacks import (
        _profile_tab_callback_handler,
        _card_design_callback_handler,
    )
    application.add_handler(CallbackQueryHandler(_profile_tab_callback_handler, pattern=r"^prof:"))
    application.add_handler(CallbackQueryHandler(_card_design_callback_handler, pattern=r"^card_design:"))

    application.add_handler(
        CommandHandler(
            "profileon",
            profile_on_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    application.add_handler(
        CommandHandler(
            "profileoff",
            profile_off_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    # ============================================================
    # DAILY AUTOQUIZ — owner controls
    # Settings are stored outside the database in JSON.
    # ============================================================
    application.add_handler(
        CommandHandler("autoquiz", autoquiz_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizhelp", autoquiz_help_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizstatus", autoquiz_status_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizon", autoquiz_on_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizoff", autoquiz_off_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizsettime", autoquiz_settime_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizset", autoquiz_set_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizcount", autoquiz_setcount_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquiztimer", autoquiz_settimer_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizlead", autoquiz_setlead_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquiztest", autoquiz_test_command, filters=filters.ChatType.PRIVATE)
    )
    application.add_handler(
        CommandHandler("autoquizsetgroup", autoquiz_setgroup_command, filters=filters.ChatType.GROUPS)
    )

    # AUTOQUIZ button control center. Keep this in the default handler group
    # before generic private-text/AI handlers so custom-time input is captured safely.
    application.add_handler(
        CallbackQueryHandler(autoquiz_callback, pattern=r"^aq:")
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.TEXT
            & ~filters.COMMAND
            & filters.User(_elisha_get_owner_ids()),
            autoquiz_custom_time_message,
        )
    )

    application.add_handler(
    CommandHandler(
    "scheduledquizzes",
    scheduled_quizzes_command,
    filters=filters.ChatType.PRIVATE,
    )
    )

    # Owner-only group message mute controls.
    # These commands are intended to be used from the owner's DM.
    application.add_handler(
    CommandHandler(
    "mutegroup",
    owner_mute_group,
    filters=filters.ChatType.PRIVATE,
    )
    )

    application.add_handler(
    CommandHandler(
    "unmutegroup",
    owner_unmute_group,
    filters=filters.ChatType.PRIVATE,
    )
    )

    application.add_handler(
    CommandHandler(
    "leavegroup",
    owner_leave_group,
    filters=filters.ChatType.PRIVATE,
    )
    )
    application.add_handler(
        CommandHandler(
            "scanadmins",
            scan_admins_command,
            filters=filters.ChatType.PRIVATE,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            group_selector_callback,
            pattern=r"^(scanadmins_group:-?\d+|leavegroup_(?:select|confirm):-?\d+|leavegroup_cancel)$",
        )
    )


    application.add_handler(
    CommandHandler(
    "menu",
    menu_handler,
    filters=filters.ChatType.PRIVATE,
    )
    )

    application.add_handler(
        CommandHandler(
            "menuaccess",
            menuaccess_command,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CommandHandler(
            "menustatus",
            menustatus_command,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            menu_access_admin_callback,
            pattern=r"^menuaccess_(?:revoke:-?\d+:\d+|page:\d+)$",
        )
    )

    # ELISHA_SETTINGS_CMD_PRIORITY_V92_2: Early priority (-52) so stale DM conversations & delete_commands (-27) never block /settings
    application.add_handler(
        CommandHandler("settings", settings_command),
        group=-52,
    )

    # ELISHA STUDY TRACKER — member dashboard and owner-only settings.
    from app.handlers.study_tracker import register_study_tracker, study_notification_loop
    register_study_tracker(application)
    try:
        from app.handlers.daily_countdown_studio import register_daily_countdown_studio
        register_daily_countdown_studio(application)
        try:
            from app.handlers.miniapp_command import register_miniapp_commands
            register_miniapp_commands(application)
        except Exception as _ma_reg_exc:
            print(f'⚠️ register_miniapp_commands failed: {_ma_reg_exc}', flush=True)
    except Exception as _cd_reg_exc:
        print(f"⚠️ register_daily_countdown_studio failed: {_cd_reg_exc}", flush=True)

    application.add_handler(
    CallbackQueryHandler(
    start_open_menu_callback,
    pattern=r"^start_open_menu$",
    )
    )

    application.add_handler(
        CallbackQueryHandler(
            start_help_commands_callback,
            pattern=r"^start_help_commands$",
        ),
        group=-20,
    )

    register_contact_owner_handlers(application)

    # ============================================================
    # MAIN MENU CALLBACK PRIORITY ROUTER
    # Must run before quiz_creation_handler so stale quiz
    # conversations cannot swallow main Menu button callbacks.
    # ============================================================
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^menu_",
        ),
        group=-10,
    )

    # Library AI generation callbacks must run before quiz conversations.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^library_generate(?:_style)?:",
        ),
        group=-10,
    )

    application.add_handler(
    quiz_creation_handler
    )

    # ============================================================
    # LIBRARY QUIZ FLOW
    # Browse Library -> Chapter -> Start/Schedule -> QuizRun
    # ============================================================
    application.add_handler(
    build_library_quiz_handler()
    )

    # OWNER-DM controls for daily Groq question generation.
    register_ai_question_controls(application)

    # OWNER Question Bank Search / Modify / Delete Manager
    from app.services.library_question_manager import register_library_question_manager
    register_library_question_manager(application)

# ============================================================
# OWNER PRIVATE AI — GROQ
# Owner 8949872235 only. Never runs in groups.
# ============================================================
    application.add_handler(
    CommandHandler("dmaion", dmaion_command),
    group=1,
    )
    application.add_handler(
    CommandHandler("dmaioff", dmaioff_command),
    group=1,
    )
    application.add_handler(
    MessageHandler(
    filters.ChatType.PRIVATE
    & filters.TEXT
    & ~filters.COMMAND
    & filters.User(_elisha_get_owner_ids()),
    groq_ai_message,
    ),
    group=1,
    )

    # Isolated NEET question-card + quiz-poll command; existing /newquiz untouched.
    # /quizcard retired — Smart Auto-Card merged into Drip Practice, All-Day Quiz & Live Quizzes

    application.add_handler(
        CallbackQueryHandler(drip_explanation_callback, pattern=r"^drip_exp:")
    )
    application.add_handler(
    PollAnswerHandler(handle_poll_answer)
    )

    # ============================================================
    # CLEAR MESSAGE INDEX — HUMAN MESSAGES ONLY
    # ============================================================
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.ALL,
            track_clear_message,
        ),
        group=60,
    )

    # Group-wide Elisha mute/unmute commands.
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS & filters.ALL,
    track_group_member,
    ),
    group=63,
    )

    application.add_handler(
    ChatMemberHandler(
    track_chat_member_update,
    ChatMemberHandler.CHAT_MEMBER,
    ),
    group=-1,
    )

# ============================================================
# AI WELCOME — NEW JOIN / LEAVE SERVICE MESSAGES
# ============================================================
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.StatusUpdate.NEW_CHAT_MEMBERS,
    handle_welcome_service_message,
    ),
    group=-2,
    )

    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.StatusUpdate.LEFT_CHAT_MEMBER,
    handle_welcome_service_message,
    ),
    group=-2,
    )

    # Chat-member fallback for join/leave events.
    # Service messages remain the primary path; welcome.py deduplicates
    # events when Telegram delivers both update types.
    application.add_handler(
    ChatMemberHandler(
    handle_welcome_chat_member,
    ChatMemberHandler.CHAT_MEMBER,
    ),
    group=-2,
    )

# ============================================================
# ELSH MODERATION — BAN / UNBAN / KICK
# ============================================================
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.TEXT
    & ~filters.COMMAND
    & filters.Regex(
    r"(?i)^\s*Elisha\s+(?:ban|unban|kick)\b"
    ),
    handle_elisha_moderation_command,
    )
    )

# ============================================================
# EMERGENCY MUTE TOPIC EXEMPTION (/Excepexamtopic)
# All forum topics & General are muted by default; exempted topics stay open.
# ============================================================
    application.add_handler(
    CommandHandler(
    "excepexamtopic",
    handle_excepexamtopic_command,
    filters=filters.ChatType.GROUPS,
    )
    )

# ============================================================
# WHOLE GROUP MUTE/UNMUTE
# Must run before the broad Night Mode text handler.
# ============================================================
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.TEXT
    & ~filters.COMMAND
    & filters.Regex(
    r"(?i)^\s*Elisha\s+(?:"
    r"unmute\s+whole\s+group"
    r"|mute\s+whole\s+group"
    r"(?:\s+till\s+\d{1,2}(?::\d{2})?\s*(?:AM|PM))?"
    r")\s*$"
    ),
    handle_elisha_group_mute_command,
    )
    )

    # ELISHA_OWNER_NL_ACTIONS_V1
    try:
        from app.handlers.owner_nl_actions import register_owner_nl_actions
        register_owner_nl_actions(application)
    except Exception as _nl_exc:
        print(f'⚠️ Failed to register owner_nl_actions: {_nl_exc}', flush=True)


# ============================================================
# NIGHT MODE — TOPIC-ONLY AUTO DELETE
# ============================================================
    # /nightmode & /daymode removed: all topics & General covered by default (use /Excepexamtopic to exempt).

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            handle_night_mode_message,
        ),
        group=-96,
    )

    # ============================================================
# /CLEAR — REPLY-BASED HUMAN MESSAGE CLEANER
# ============================================================

    application.add_handler(
        CommandHandler(
            "clear",
            clear_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-14,
    )

    application.add_handler(
        CommandHandler(
            "delete",
            delete_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-14,
    )

    from app.handlers.report_handler import register_report_handlers
    register_report_handlers(application)

    # ============================================================
    # /DELUSER — CURRENT TOPIC + SPECIFIC USER ID ONLY
    # /clear is intentionally untouched.
    # ============================================================
    application.add_handler(
        CommandHandler(
            "deluser",
            delete_user_messages_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-14,
    )

    # ============================================================
    # /DEL_MY_OWN_MSG — FIRST 30 DAYS, THEN INCREMENTAL FULL-GROUP SCANS
    # ============================================================
    application.add_handler(
        CommandHandler(
            "del_own_msgs",
            delete_my_messages_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-14,
    )
    # Explicit aliases for the same persistent incremental scanner.
    for command_name in ("del_my_own_msg", "del_my_own_msgs"):
        application.add_handler(
            CommandHandler(
                command_name,
                delete_my_messages_command,
                filters=filters.ChatType.GROUPS,
            ),
            group=-14,
        )


# ============================================================
# SLASH MODERATION: /ban /unban /kick
# ============================================================
    application.add_handler(
        CommandHandler(
            "ban",
            handle_elisha_moderation_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-13,
    )

    application.add_handler(
        CommandHandler(
            "unban",
            handle_elisha_moderation_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-13,
    )

    application.add_handler(
        CommandHandler(
            "kick",
            handle_elisha_moderation_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-13,
    )

# ============================================================
# WARNINGS
# ============================================================
    application.add_handler(
        CommandHandler(
            "warn",
            handle_warn_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-12,
    )

    application.add_handler(
        CommandHandler(
            "unwarn",
            handle_unwarn_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-12,
    )

    application.add_handler(
        CommandHandler(
            "warns",
            handle_warns_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-12,
    )

# ============================================================
    from app.handlers.approve_permissions import approve_command, approve_permission_callback
    application.add_handler(CommandHandler("approve", approve_command, filters=filters.ChatType.GROUPS), group=-110)
    application.add_handler(CallbackQueryHandler(approve_permission_callback, pattern=r"^app_perm:"), group=-110)

    # OWNER-ONLY APPROVED MEMBER EXEMPTIONS. Unauthorized users are silent.
    from app.handlers.approved_members import (
        approve_command, unapprove_command, approved_command,
    )
    application.add_handler(CommandHandler("unapprove", unapprove_command, filters=filters.ChatType.GROUPS), group=-110)
    application.add_handler(CommandHandler("approved", approved_command, filters=filters.ChatType.GROUPS), group=-110)
    from app.handlers.approved_members import unapprove_button_callback
    application.add_handler(CallbackQueryHandler(unapprove_button_callback, pattern=r"^unapprove_cb:"), group=-110)

    from app.handlers.mute_media_guard import handle_mute_media_guard
    from app.handlers.sticker_guard import handle_sticker_guard
    from app.handlers.member_sticker_controls import handle_member_sticker_controls

    # OWNER-ONLY PER-MEMBER STICKER OFF/ON NATURAL-LANGUAGE CONTROLS.
    # Runs before the general Sticker Delete Mode interceptor.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (filters.Sticker.ALL | filters.TEXT),
            handle_member_sticker_controls,
        ),
        group=-103,
    )

    # OWNER-CONTROLLED STICKER DELETE MODE — stickers only, topic scoped.
    from app.handlers.sticker_delete_mode import (
        handle_sticker_delete_mode, stickermute_command,
    )
    application.add_handler(
        CommandHandler(
            "stickermute",
            stickermute_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-101,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (filters.Sticker.ALL | filters.TEXT),
            handle_sticker_delete_mode,
        ),
        group=-102,
    )

    # FAST MEDIA GUARD — deletes stickers and GIF animations from /chup-locked users.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (filters.Sticker.ALL | filters.ANIMATION),
            handle_sticker_guard,
        ),
        group=-99,
    )

    # Independent FAST MEDIA GUARD for whole-group and Emergency Mute.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (filters.Sticker.ALL | filters.ANIMATION),
            handle_mute_media_guard,
        ),
        group=-98,
    )

    # TOTAL SILENCE COMMANDS — must run before the -97 interceptor.
    from app.handlers.total_silence_commands import handle_total_silence_command
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & (filters.COMMAND | filters.Regex(
                r"(?i)^\s*elisha\s+(?:mute|unmute)\s+all\s*$"
            )),
            handle_total_silence_command,
        ),
        group=-98,
    )

    # TOTAL SILENCE: intercept group messages before later handlers.
    from app.handlers.total_silence import handle_total_silence
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            handle_total_silence,
        ),
        group=-97,
    )

    # PERSONAL /unmute ROUTER: intercept only replies to users with personal-mute records.

    from app.handlers.personal_mute import handle_personal_unmute_precheck

    application.add_handler(
        CommandHandler(
            "unmute",
            handle_personal_unmute_precheck,
            filters=filters.ChatType.GROUPS,
        ),
        group=-12,
    )

    # OWNER-ONLY /CHUP ADMIN MESSAGE LOCK
# ============================================================
    application.add_handler(
        CommandHandler("chup", handle_chup_command, filters=filters.ChatType.GROUPS),
        group=-11,
    )
    application.add_handler(
        CommandHandler("unmute", handle_chup_unmute_command, filters=filters.ChatType.GROUPS),
        group=-11,
    )
    # ELISHA_UNCHUP_CMD_V84: Alias /unchup -> same 3-tier role-based chup unmute handler
    application.add_handler(
        CommandHandler("unchup", handle_chup_unmute_command, filters=filters.ChatType.GROUPS),
        group=-11,
    )
    application.add_handler(
        CommandHandler("unmuteall", handle_unmuteall_command, filters=filters.ChatType.GROUPS),
        group=-11,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            handle_chup_locked_message,
        ),
        group=-94,
    )

# ============================================================
# PERSONAL MUTE: AUTO-DELETE TARGET USER'S MESSAGES
# ============================================================
    # ============================================================
    # PERSONAL MUTE: /mute + /unmute
    # ============================================================

    application.add_handler(
        CommandHandler(
            "mute",
            handle_personal_mute_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-10,
    )

    application.add_handler(
        CommandHandler(
            "unmute",
            handle_personal_mute_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-10,
    )

    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.TEXT
    & ~filters.COMMAND
    & filters.Regex(
    r"(?i)^\s*Elisha\s+(?:mute(?!\s+whole\s+group)|unmute(?!\s+whole\s+group))\b"
    ),
    handle_personal_mute_command,
    ),
    group=-10,
    )

    application.add_handler(
    CallbackQueryHandler(
    handle_personal_mute_callback,
    pattern=r"^personal_mute:",
    ),
    group=-10,
    )

    register_info_handlers(application)

    # OWNER TAG MENTION DM NOTIFICATIONS
    from app.handlers.tag_mention import register_tag_mention_handlers
    register_tag_mention_handlers(application)

    # Track new group messages without replacing existing handlers.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.ALL,
            track_member_message,
        ),
        group=50,
    )


    # ELISHA_QUIET_CMD_BYPASS_FIX_V90: Delete ALL messages (including /g or any /command bypasses!) while Quiet/Mute Mode is enabled.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & ~filters.StatusUpdate.ALL,
            handle_muted_group_message,
        ),
        group=-95,
    )

    # Personal mute auto-delete runs after whole-group mute handler.
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS & filters.ALL,
    handle_personally_muted_message,
    ),
    group=2,
    )

    application.add_handler(
    CallbackQueryHandler(
    queue_view,
    pattern="^quiz_queue_view$",
    )
    )

    application.add_handler(
    CallbackQueryHandler(
    queue_clear,
    pattern="^quiz_queue_clear$",
    )
    )

# ============================================================
# GROUP PIN / UNPIN — REPLY TO TARGET MESSAGE
# Must run before broad group text handlers.
# ============================================================
    application.add_handler(
    MessageHandler(
    filters.ChatType.GROUPS
    & filters.TEXT
    & ~filters.COMMAND,
    handle_group_pin_command,
    ),
    group=-2,
    )

    application.add_handler(
    ChatMemberHandler(
    handle_my_chat_member,
    ChatMemberHandler.MY_CHAT_MEMBER,
    )
    )

    application.add_handler(CommandHandler("autoleave", autoleave_command))

    # Keep the in-memory admin exemption cache current from member updates.
    application.add_handler(
    ChatMemberHandler(
    handle_chat_member_update,
    ChatMemberHandler.CHAT_MEMBER,
    )
    )

    application.add_handler(
    CallbackQueryHandler(
    handle_group_access_callback,
    pattern=r"^elisha_leave_group:-?\d+$",
    )
    )

    # Owner-only manual invite-link submission for Rejoin.
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            handle_manual_rejoin_link,
        ),
        group=-10,
    )

    application.add_handler(
    CallbackQueryHandler(
    handle_user_access_callback,
    pattern=r"^user_(approve|reject|revoke):-?\d+$",
    )
    )

    # All-Day Quiz setup and detailed-solution callbacks
    application.add_handler(CallbackQueryHandler(all_day_quiz_menu, pattern=r"^all_day_quiz_menu$"))
    application.add_handler(CallbackQueryHandler(all_day_quiz_callback, pattern=r"^all_day_(subject:|chapters$|back_subjects$|pair:|confirm$|count:|exp:|configure$|start$|pause$|resume$|finish$|refresh$)"))

    # Owner DM controls for reusable poll-option photos across quiz systems.
    application.add_handler(
        CallbackQueryHandler(
            poll_option_photos_callback,
            pattern=r"^poll_option_photos_(?:menu|system:|option:|upload:|remove:)",
        ),
        group=-9,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.PHOTO,
            poll_option_photo_upload,
        ),
        group=-9,
    )

    # Dedicated Drip Practice callback router
    application.add_handler(
        CallbackQueryHandler(
            drip_practice_callback,
            pattern=r"^(drip_practice_menu|dripselect_.*|drip_question_text_.*|drip_auto_pin_.*)$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^(?:daymode|nightmode)_(detail|action|edit|admins|custom|btn):-?\d+(?::[^|]+)?$",
        )
    )

    # Dedicated group-selection callback router.
    # Run before ConversationHandlers so group buttons from /settings
    # cannot be swallowed by an unrelated/stale conversation.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^settings_group:-?\d+$",
        ),
        group=-99,
    )

    # Dedicated Emergency Mute callback router
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^emergency_mute_action:-?\d+:(toggle|admins)$",
        )
    )

    # Dedicated Total Silence callback router.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^total_silence_action:-?\d+:toggle$",
        )
    )

    # Dedicated Sticker Delete Mode callbacks from DM /Settings -> Anti-Spam.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^qr_settings:-?\d+:(?:open|toggle|punish)$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^sticker_delete:-?\d+:(?:open|group|admins|emoji|select:\d+|on|off)$",
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^(?:flood_settings|link_settings):-?\d+:(?:open|toggle|punish|limit|scam)$",
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^bw_settings:-?\d+:(?:open|toggle|ai|punish|dur)$",
        )
    )
    application.add_handler(CommandHandler("setfloodlimit", setfloodlimit_command))
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            handle_fl_link_dm_input,
        ),
        group=-19,
    )

    # Dedicated Forum Topic Auto Deletion settings callbacks.
    application.add_handler(
        CallbackQueryHandler(
            topic_auto_delete_settings_callback,
            pattern=r"^topic_autodelete:-?\d+:(?:open|toggle|interval|set:\d+|threshold|threshold_set:\d+|delete_now|delete_confirm:\d+|delete_execute:\d+|info|back)$",
        ),
        group=-99,
    )

    # Dedicated Settings action callback router
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=(
                r"^(?:engagement_action|welcome_action|chatty_action|"
                r"leave_action|antispam_action|utility_action|"
                r"broadcast_action):-?\d+:[a-z_]+$"
            ),
        )
    )

    # Dedicated Quiz Browse callback router.
    # The main menu button uses callback_data="quiz_browse".
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^quiz_browse$",
        )
    )

    # Dedicated Library callback router.
    # Handles Library browsing + AI generation + existing quiz actions
    # before the broad menu router.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^library_(subject|chapter|generate|view|delete|delete_confirm|delete_all|delete_all_confirm|schedule(?:_subject|_chapter)?|schedule_subject_toggle|schedule_subject_continue|schedule_chapter_toggle|schedule_next_subject|schedule_launch)(?::|$)",
        )
    )

    # Main menu callback router
    application.add_handler(
    CallbackQueryHandler(
    menu_callback,
    pattern=r"^(settings_[^|]+|quizpoll_action:-?\d+:[a-z]+$|menu_|drip_|mode_group:-?\d+$|mode_(night|class)_(on|off):-?\d+$|schedule_(list|ping:-?\d+|cancel:-?\d+)$|live_start(?::\d+)?$|live_end(?::\d+)?$|stats_all_time(?:_group:-?\d+)?$)"
    )
    )

    # Dedicated Day Mode callback router
    # Must be registered before broad menu callback handlers.
    application.add_handler(
        CallbackQueryHandler(
            menu_callback,
            pattern=r"^(?:daymode|nightmode)_(detail|edit|custom|admins|action|btn):",
        )
    )

    # Group mute/unmute callbacks
    application.add_handler(
    CallbackQueryHandler(
    group_mute_select,
    pattern=r"^group_mute_select$",
    )
    )

    application.add_handler(
    CallbackQueryHandler(
    group_unmute_select,
    pattern=r"^group_unmute_select$",
    )
    )

    application.add_handler(
    CallbackQueryHandler(
    group_mute_action,
    pattern=r"^group_mute:-?\d+$",
    )
    )

    application.add_handler(
    CallbackQueryHandler(
    group_unmute_action,
    pattern=r"^group_unmute:-?\d+$",
    )
    )

    # Owner-only manual group messaging.
    manual_message_handler = ConversationHandler(
    entry_points=[
    CallbackQueryHandler(
    manual_message_start,
    pattern=r"^manual_message_start$",
    ),
    ],
    states={
    MANUAL_GROUP: [
    CallbackQueryHandler(
    manual_group_select,
    pattern=r"^manual_(group:-?\d+|cancel)$",
    ),
    CallbackQueryHandler(
    manual_poll_start,
    pattern=r"^manual_poll_start$",
    ),
    CallbackQueryHandler(
    manual_mention_start,
    pattern=r"^manual_mention_start$",
    ),
    CallbackQueryHandler(
    manual_mention_all_start,
    pattern=r"^manual_mention_all_start$",
    ),
    ],
    MANUAL_MESSAGE: [
    CallbackQueryHandler(
    manual_text_mode,
    pattern=r"^manual_text_mode$",
    ),
    CallbackQueryHandler(
    manual_gif_mode,
    pattern=r"^manual_gif_mode$",
    ),
    CallbackQueryHandler(
    manual_sticker_mode,
    pattern=r"^manual_sticker_mode$",
    ),
    CallbackQueryHandler(
    manual_poll_from_selected_group,
    pattern=r"^manual_poll_selected$",
    ),
    CallbackQueryHandler(
    manual_arena_toggle,
    pattern=r"^manual_arena_toggle$",
    ),
    CallbackQueryHandler(
    manual_confirm,
    pattern=r"^manual_(confirm|cancel)$",
    ),
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_message_receive,
    ),
    ],
    MANUAL_GIF: [
    CallbackQueryHandler(
    manual_gif_confirm,
    pattern=r"^manual_gif_confirm$",
    ),
    CallbackQueryHandler(
    manual_confirm,
    pattern=r"^manual_cancel$",
    ),
    MessageHandler(
    filters.ANIMATION,
    manual_gif_receive,
    ),
    ],
    MANUAL_STICKER: [
    CallbackQueryHandler(
    manual_sticker_confirm,
    pattern=r"^manual_sticker_confirm$",
    ),
    CallbackQueryHandler(
    manual_confirm,
    pattern=r"^manual_cancel$",
    ),
    MessageHandler(
    filters.Sticker.ALL,
    manual_sticker_receive,
    ),
    ],
    MANUAL_MENTION_GROUP: [
    CallbackQueryHandler(
    manual_mention_group_select,
    pattern=r"^mention_(group:-?\d+|cancel)$",
    ),
    ],
    MANUAL_MENTION_MODE: [
    CallbackQueryHandler(
    manual_mention_mode_select,
    pattern=r"^mention_mode:(single|multiple|cancel)$",
    ),
    ],
    MANUAL_MENTION_SINGLE_USER: [
    CallbackQueryHandler(
    manual_mention_single_user_select,
    pattern=r"^(mention_user:\d+|mention_users_back)$",
    ),
    ],
    MANUAL_MENTION_MULTI_USER: [
    CallbackQueryHandler(
    manual_mention_multi_select,
    pattern=r"^mention_multi:(\d+|done|back|refresh)$",
    ),
    ],
    MANUAL_MENTION_MULTI_MESSAGE: [
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_mention_multi_message,
    ),
    ],
    MANUAL_MENTION_MESSAGE: [
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_mention_message,
    ),
    ],
    MANUAL_MENTION_CONFIRM: [
    CallbackQueryHandler(
    manual_mention_confirm,
    pattern=r"^mention_(confirm|cancel)$",
    ),
    ],
    MANUAL_MENTION_MULTI_CONFIRM: [
    CallbackQueryHandler(
    manual_mention_multi_confirm,
    pattern=r"^mention_multi_(confirm|cancel)$",
    ),
    ],
    MANUAL_MENTION_ALL_GROUP: [
    CallbackQueryHandler(
    manual_mention_all_group_select,
    pattern=r"^mentionall_(group:-?\d+|cancel)$",
    ),
    ],
    MANUAL_MENTION_ALL_MESSAGE: [
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_mention_all_message,
    ),
    ],
    MANUAL_MENTION_ALL_CONFIRM: [
    CallbackQueryHandler(
    manual_mention_all_confirm,
    pattern=r"^mentionall_(confirm|cancel)$",
    ),
    ],
    MANUAL_POLL_GROUP: [
    CallbackQueryHandler(
    manual_poll_group_select,
    pattern=r"^poll_(group:-?\d+|cancel)$",
    ),
    ],
    MANUAL_POLL_OPTION_COUNT: [
    CallbackQueryHandler(
    manual_poll_option_count,
    pattern=r"^manual_poll_count:(?:[2-9]|10)$",
    ),
    ],
    MANUAL_POLL_QUESTION: [
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_poll_question,
    ),
    ],
    MANUAL_POLL_OPTIONS: [
    MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    manual_poll_options,
    ),
    ],
    MANUAL_POLL_CONFIRM: [
    CallbackQueryHandler(
    manual_poll_confirm,
    pattern=r"^poll_(confirm|cancel)$",
    ),
    ],
    },
    fallbacks=[
    CallbackQueryHandler(
    manual_confirm,
    pattern=r"^manual_cancel$",
    ),
    ],
    allow_reentry=True,
    )

    async def _delete_elisha_pin_service_message(
        update, context: ContextTypes.DEFAULT_TYPE
    ):
        message = update.effective_message
        if not message:
            return

        pinned = message.pinned_message
        if not pinned:
            return

        try:
            await message.delete()
        except Exception as exc:
            print(
                f"PIN_SERVICE_DIAGNOSTIC: delete_failed "
                f"chat={message.chat_id} service_id={message.message_id} "
                f"error={exc}",
                flush=True,
            )

    # PIN_SERVICE_DELETE_DISABLED_V109: Owner disabled pin service-message auto-deletion
    # (Previously registered _delete_elisha_pin_service_message at group=-50)

    application.add_handler(manual_message_handler, group=-1)
    register_topic_cleanup_handlers(application)

    application.add_handler(
    CallbackQueryHandler(delete_bot_start, pattern=r"^delete_bot_message$")
    )
    application.add_handler(
    CallbackQueryHandler(
    delete_bot_group,
    pattern=r"^delmsg_group:-?[0-9]+$"))
    application.add_handler(
    CallbackQueryHandler(delete_bot_message, pattern=r"^delmsg:[0-9]+$")
    )
    application.add_handler(
    CallbackQueryHandler(delete_bot_cancel, pattern=r"^delmsg_cancel$")
    )

    # Owner-only AI welcome controls.
    application.add_handler(
    CommandHandler("welcomeon", welcome_on_command)
    )
    application.add_handler(
    CommandHandler("welcomeoff", welcome_off_command)
    )

    application.add_handler(CommandHandler("aion", ai_on_command))
    application.add_handler(CommandHandler("aioff", ai_off_command))
    application.add_handler(CommandHandler("aistatus", ai_status_command))
    application.add_handler(
        CommandHandler(
            "groupai",
            group_ai_panel_command,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            group_ai_panel_callback,
            pattern=r"^groupai:",
        )
    )
    application.add_handler(CommandHandler("aikeyadd", aikey_add_command))
    application.add_handler(
    CommandHandler(
    "aikeychange",
    aikey_change_command))
    application.add_handler(CommandHandler("aikeystatus", aikeystatus_command))
    # AIKEYSTATUS_PRO_HANDLERS_V1
    application.add_handler(CommandHandler("aikeydel", aikey_del_command))
    application.add_handler(CallbackQueryHandler(aikeystatus_callback, pattern=r"^aikeys:"), group=-120)
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, aikey_pending_text_handler),
        group=-110,
    )

    application.add_handler(
    CommandHandler(
    "scholars",
    scholars_promo_command,
    filters=filters.ChatType.PRIVATE))
    application.add_handler(
    CallbackQueryHandler(
    scholars_promo_callback,
    pattern=r"^scholars_(promo|dm|studio):"))
    from app.handlers.scholars_studio import scholars_studio_dm_input_handler
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO) & ~filters.COMMAND,
            scholars_studio_dm_input_handler,
        ),
        group=-125,
    )
    from app.handlers.scholars_studio import scholars_passive_dm_registry_capture
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.ALL,
            scholars_passive_dm_registry_capture,
        ),
        group=62,
    )
    # Owner-only quiz manager access controls.
    application.add_handler(
    CommandHandler(
    "botaccess",
    botaccess_command,
    filters=filters.ChatType.PRIVATE))
    application.add_handler(
    CallbackQueryHandler(
    botaccess_callback,
    pattern=r"^ba_(group|admin|toggle):|^ba_back_groups$",
    )
    )

# ============================================================
# ============================================================
# BAN-WORD MODERATION
# Owner-only controls in DM + automatic group moderation.
# ============================================================
    application.add_handler(
    CommandHandler(
    "addban",
    addban_command,
    filters=filters.ChatType.PRIVATE,
    )
    )
    application.add_handler(
    CommandHandler(
    "delban",
    delban_command,
    filters=filters.ChatType.PRIVATE,
    )
    )
    application.add_handler(
    CommandHandler(
    "listban",
    listban_command,
    filters=filters.ChatType.PRIVATE,
    )
    )
    # ELISHA_CLEANBAN_REG_V82_2: Owner DM /cleanban smart ban-list cleaner
    try:
        from app.handlers.ban_words import cleanban_command as _cleanban_cmd_v82_2, cleanban_callback as _cleanban_cb_v82_2
        application.add_handler(CommandHandler("cleanban", _cleanban_cmd_v82_2, filters=filters.ChatType.PRIVATE))
        application.add_handler(CallbackQueryHandler(_cleanban_cb_v82_2, pattern=r"^bwclean:"))
    except Exception:
        pass
    application.add_handler(
    CommandHandler(
    "setbanmute",
    setbanmute_command,
    filters=filters.ChatType.PRIVATE,
    )
    )
    application.add_handler(
    CommandHandler(
    "banmutestatus",
    banmutestatus_command,
    filters=filters.ChatType.PRIVATE,
    )
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.ALL
            & ~filters.COMMAND,
            handle_banned_word_message,
        ),
        group=-104,
    )

    # Forum-topic auto-deletion: command toggles one topic; tracker records only
    # messages belonging to enabled topics.
    application.add_handler(
        CommandHandler("antispam", antispam_topic_command, filters=filters.ChatType.GROUPS)
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.ALL & ~filters.COMMAND,
            track_topic_message,
        ),
        group=-28,
    )

    # Group-wise flood, link, and QR code protections (free group=-18, no /chup collision).
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.ALL & ~filters.COMMAND,
            handle_group_antispam_message,
        ),
        group=-92,
    )
    application.add_handler(
        CallbackQueryHandler(
            qr_action_callback,
            pattern=r"^(?:qract|lnkact|fldact):(?:unmute|ban|kick):-?\d+:\d+$",
        ),
        group=-18,
    )

    application.add_handler(
        CallbackQueryHandler(
            ban_word_action_callback,
            pattern=r"^bw:(unmute|ban|kick):-?[0-9]+:[0-9]+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            who_unmuted_admin_callback,
            pattern=r"^bwwho:-?[0-9]+:[0-9]+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            ban_word_review_callback,
            pattern=r"^bwreview:[0-9]+$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            ban_word_theme_callback,
            pattern=r"^bwtheme:-?[0-9]+:-?[0-9]+$",
        )
    )

    # ============================================================
    # SMART AI MODERATION
    # Original flagged message remains visible.
    # Subsequent messages auto-delete for 30 minutes.
    # ============================================================

    # DISABLED: Smart AI moderation / Groq detection.
    # DISABLED: Smart AI moderation / Groq detection.
    application.add_handler(
        CallbackQueryHandler(
            smart_moderation_callback,
            pattern=r"^sm:(unmute|ban|kick):-?[0-9]+:[0-9]+$",
        )
    )

    # BIO LINK DETECTOR
    application.add_handler(
        CallbackQueryHandler(
            bio_link_callback,
            pattern=r"^bio:(mute|unmute|ban|kick|dismiss):-?[0-9]+:-?[0-9]+$",
        )
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            bio_link_detector,
        ),
        group=99,
    )

    # AAJAO — ELISHA MEMBER MENTION
    # Owner/admin controlled.
    application.add_handler(
        CommandHandler(
            "aajao",
            aajao_command,
        ),
        group=-4,
    )

    # GROUP AI — 24H MEMORY COLLECTOR
    # Runs independently and never calls Groq.
    # ============================================================

    application.add_handler(
        CommandHandler(
            "scanbooks",
            scanbooks_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    # OWNER-ONLY DELETED USER SCAN
    register_deleted_scan(application)

    # ELISHA_BOOK_HUNTER_AI_V1
    register_book_hunter_handlers(application)

    # PDF filename search; intercept before Group AI.
    application.add_handler(
        CallbackQueryHandler(
            pdf_search_page,
            pattern=r"^pdfpage:",
        ),
        group=-5,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND,
            pdf_search_message,
        ),
        group=-5,
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.TEXT
            & ~filters.COMMAND,
            group_ai_memory_collector,
        ),
        group=3,
    )

    # ============================================================
    # QUIZ READER — owner DM setup + configured forum topic reader
    # ============================================================
    application.add_handler(CommandHandler("quizreader", quiz_reader_setup_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("quizreaderlist", quiz_reader_list_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CallbackQueryHandler(quiz_reader_list_callback, pattern=r"^qrl:"))
    application.add_handler(CommandHandler("quizreadercancel", quiz_reader_cancel_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("quizreaderstatus", quiz_reader_status_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("quizreaderoff", quiz_reader_off_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CommandHandler("quizreaderid", quiz_reader_id_command))
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            quiz_reader_setup_text,
        ),
        group=-11,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & (
                filters.TEXT
                | filters.PHOTO
                | filters.POLL
                | filters.Document.IMAGE
            )
            & ~filters.COMMAND,
            quiz_reader_message,
        ),
        group=-4,
    )

    # ============================================================
    # DOUBT SOLVER — independent owner controls + configured forum topic
    # ============================================================
    application.add_handler(
        CommandHandler(
            "doubtsolver", doubt_solver_command,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CommandHandler(
            "cancel", doubt_solver_cancel,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            doubt_solver_setup_text,
        ),
        group=-12,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & (
                filters.TEXT
                | filters.PHOTO
                | filters.Document.IMAGE
            )
            & ~filters.COMMAND,
            doubt_solver_message,
        ),
        group=-91,
    )
    application.add_handler(
        CallbackQueryHandler(
            doubt_solver_button_callback,
            pattern=r"^doubt_solver:(?:regenerate|delete|simplify|trick|practice|handwritten)$",
        ),
        group=-3,
    )
    # ELISHA_DOUBT_PANEL_REG_V76: Owner DM Button Studio + /dsadd & /dsremove + Passive Topic Tracker
    try:
        from app.services.doubt_solver_panel import (
            doubt_solver_panel_callback as _ds_panel_cb_v76,
            dsadd_group_command as _dsadd_cmd_v76,
            dsremove_group_command as _dsrem_cmd_v76,
            passive_topic_observer as _ds_topic_obs_v76,
        )
        application.add_handler(
            CallbackQueryHandler(_ds_panel_cb_v76, pattern=r'^dspanel:'),
            group=-3,
        )
        application.add_handler(
            CommandHandler(['dsadd', 'doubtadd'], _dsadd_cmd_v76, filters=filters.ChatType.GROUPS),
            group=-15,
        )
        application.add_handler(
            CommandHandler(['dsremove', 'doubtremove'], _dsrem_cmd_v76, filters=filters.ChatType.GROUPS),
            group=-15,
        )
        application.add_handler(
            MessageHandler(filters.ChatType.GROUPS, _ds_topic_obs_v76),
            group=98,
        )
        print('✅ ELISHA Doubt Solver Control Center v76 registered (/doubtsolver buttons, /dsadd, /dsremove)', flush=True)
    except Exception as _ds76_exc:
        print(f'⚠️ doubt_solver_panel v76 install skipped: {_ds76_exc}', flush=True)
    # ELISHA_INLINE_DOUBT_SOLVER_V108: NEET/JEE/Adv Inline Sender Solver
    try:
        from app.services.inline_doubt_solver import register_inline_doubt_solver
        register_inline_doubt_solver(application)
    except Exception as _inl108_exc:
        print(f'⚠️ inline_doubt_solver v108 skipped: {_inl108_exc}', flush=True)

    # ============================================================
    # GROUP AI — EXPLICIT TRIGGER RESPONSE
    # The handler itself verifies @Elisha / reply-to-Elisha.
    # ============================================================

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.TEXT
            & ~filters.COMMAND,
            group_ai_message,
        ),
        group=-93,
    )

    # Group AI — sticker replies to Elisha.
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.Sticker.ALL,
            group_ai_message,
        ),
        group=-93,
    )



    # DAY MODE CUSTOM TIME INPUT
    # Runs late so existing private handlers remain unaffected.
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.TEXT
            & ~filters.COMMAND,
            handle_daymode_custom_input,
        ),
        group=20,
    )

    print("🤖 ELISHA BOT is starting...")


    application.add_handler(
        CommandHandler(
            "setdript",
            setdript_command,
            filters=filters.ChatType.GROUPS,
        )
    )

    application.add_handler(
        CommandHandler("stopdript", stopdript_command)
    )

    application.add_handler(
        CallbackQueryHandler(
            handle_drip_stop_callback,
            pattern=r"^dripstop_(group:-?[0-9]+|action:-?[0-9]+:(stop|custom)|back)$",
        )
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            handle_drip_custom_time_input,
        ),
        group=-1,
    )

    application.add_handler(
        CallbackQueryHandler(
            handle_drip_config_callback,
            pattern=r"^dripcfg_(topic:[0-9]+|general|cancel)$",
        )
    )



    # ============================================================
    # 🔐 SECRET MESSAGE
    # OWNER DM → GROUP → TARGET USER ONLY
    # ============================================================

    application.add_handler(
        CommandHandler(
            "secret",
            secret_command,
            filters=filters.ChatType.PRIVATE,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            secret_callback,
            pattern=r"^secret:",
        )
    )

    application.add_handler(
        CommandHandler(
            "first3",
            first3_command,
            filters=filters.ChatType.PRIVATE,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            first3_callback,
            pattern=r"^first3:",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            handle_group_spam_unmute_callback,
            pattern=r"^group_spam_unmute:",
        )
    )

    # PER-USER REACTION LOCK enforcement.
    application.add_handler(
        MessageReactionHandler(lock_non_owner_reactions),
        group=-6,
    )


    # OWNER-ONLY DM REACTION LOCK COMMANDS
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.Regex(r"(?i)^/lockreactions(?:@\w+)?(?:\s|$)"),
            lock_reactions_command,
        ),
        group=-4,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.Regex(r"(?i)^/unlockreactions(?:@\w+)?(?:\s|$)"),
            unlock_reactions_command,
        ),
        group=-4,
    )

    # ELISHA_SMART_REACTIONS_PRO_V2
    from app.handlers.smart_reactions_pro import register_smart_reactions_pro
    register_smart_reactions_pro(application)
    # ELISHA_REACTION_LOCK_PRO_V112: DM Dashboard + Owner-Only /reactionlockall & /reactionunlock
    try:
        from app.handlers.reaction_lock import register_reaction_lock_pro
        register_reaction_lock_pro(application)
    except Exception as _rl112_exc:
        print(f'⚠️ reaction_lock_pro v112 skipped: {_rl112_exc}', flush=True)

    # OWNER-ONLY DM MODERATION DASHBOARD (read-only phase 1)
    application.add_handler(
        CommandHandler(
            "mod",
            mod_dashboard_command,
            filters=filters.ChatType.PRIVATE,
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            mod_dashboard_callback,
            pattern=r"^moddash:(groups|refresh|page:\d+|group:-?\d+)$",
        )
    )

    from app.handlers.sangmata import register_sangmata
    register_sangmata(application)

    # ELISHA_DM_ENGAGEMENT_PRO_V1
    from app.features.dm_engagement import register_dm_engagement
    register_dm_engagement(application)

    try:
        from app.handlers.font_studio_bot_v51 import register_font_studio_v51
        register_font_studio_v51(application)
        from app.handlers.voice_chat_v52 import register_voice_chat_v52
        register_voice_chat_v52(application)
    except Exception as _fnt_exc:
        print(f'⚠️ register_font_studio_v51 failed: {_fnt_exc}', flush=True)

    # ELISHA_GROUP_JOIN_WELCOME_V1
    from app.features.group_join_welcome import register_group_join_welcome
    register_group_join_welcome(application)

    # ELISHA_QUESTIONS_PDF_HANDLERS
    from app.handlers.questions_pdf import questions_command
    application.add_handler(CommandHandler("questions", questions_command))

    # ELISHA_PREMIUM_STUDY_PDF_HANDLERS
    from app.handlers.premium_study_pdf import (
        formulasheet_command,
        shortnotes_command,
    )
    application.add_handler(
        CommandHandler("formulasheet", formulasheet_command)
    )
    application.add_handler(
        CommandHandler("shortnotes", shortnotes_command)
    )


    # ELISHA NEET TRACKER ADDON
    from elisha_neet_tracker import register_neet_tracker
    register_neet_tracker(application)

    # ELISHA VOTING & UNLOCK SYSTEM
    from app.handlers.voting_system import register_voting_system
    register_voting_system(application)

    from app.handlers.owner_command_manager import register_owner_command_manager
    register_owner_command_manager(application)

    from app.handlers.deleteown import register_deleteown_handlers
    register_deleteown_handlers(application)

    # ELISHA_KICKME_COMMAND_V1
    from app.handlers.kickme import register_kickme_handlers
    register_kickme_handlers(application)

    # ELISHA_QUIET_NOTIF_CUSTOM_V1
    from app.handlers.quiet_notif_custom import register_quiet_notif_custom_handlers
    register_quiet_notif_custom_handlers(application)

    # ELISHA_CHATAUTOMATION_PRO_V1
    from app.handlers.chatautomation import register_chatautomation_handlers
    register_chatautomation_handlers(application)

    # ELISHA_OWNER_AI_COMMANDS_V1
    from app.handlers.owner_ai_commands import register_owner_ai_command_handlers
    register_owner_ai_command_handlers(application)

    # ELISHA_DM_FORENSIC_REPORT_V1 (Bidirectional DM Logger + /dmreport Colorful PDF Studio)
    from app.handlers import dm_report_studio as _elisha_dm_report
    _elisha_dm_report.install(application)

    # ELISHA_BATCH_PDF_SYLLABUS_V1 (Upload Syllabus PDFs for Yakeen 3.0, 4.0 & Abhiyaan 700+)
    from app.handlers import batch_pdf_syllabus_upload as _elisha_batch_pdf
    _elisha_batch_pdf.install(application)

    # ELISHA_YAKEEN_ANNOUNCER_PRO_V1 (DM Control Center for /yakeenannouncement)
    from app.handlers import yakeen_announcement_pro as _elisha_yk_pro
    _elisha_yk_pro.install(application)

    # ELISHA_ALLDAY_PRO_CONTROLS_V1 (DM Group Select, Timer Select, /alldayquiz, /drippractice)
    from app.handlers import all_day_pro_controls as _elisha_ad_pro
    _elisha_ad_pro.install(application)

    # ELISHA_MENU_PRO_STUDIO_V1 (Ultra-Pro /menu + AI Quiz & Poll Studio)
    from app.handlers import menu_pro_studio as _elisha_menu_pro
    _elisha_menu_pro.install(application)

    # ELISHA_PROMO_HUB_INSTALL_V1 (isolated data/promo_hub.db + free handler groups)
    from app.handlers import promo_hub as _elisha_promo_hub
    from app.handlers import dm_promo as _elisha_dm_promo
    _elisha_promo_hub.install(application)
    _elisha_dm_promo.install(application)

    # ELISHA_MODERATION_BAN_SHIELD_V117 (Global Ban-Shield: never auto-unban kicked users!)
    try:
        from app.services.moderation_shield import install_moderation_shield as _install_ban_shield_v117
        _install_ban_shield_v117(application.bot)
    except Exception as _bs117_exc:
        print(f"⚠️ moderation_shield v117 skipped: {_bs117_exc}", flush=True)

    # ELISHA_OWNER_MUTE_GUARD_V1 (Telegram native unrestrict re-mute + cache sync)
    from app.handlers.owner_mute_guard import register_owner_mute_guard_handlers
    register_owner_mute_guard_handlers(application)

    # ELISHA_STICKER_SILENCE_V1 (standalone group-wide sticker delete; /stickermute untouched)
    from app.handlers.sticker_silence import register_sticker_silence_handlers
    register_sticker_silence_handlers(application)

    # ELISHA_ADVANCED_GROUP_SETTINGS
    from app.handlers.advanced_group_settings import register_advanced_group_settings
    register_advanced_group_settings(application)

    # ELISHA_JOIN_CAPTCHA_V1
    from app.handlers.join_captcha import register_join_captcha_handlers
    register_join_captcha_handlers(application)

    # ELISHA_GLOBAL_TYPEWRITER_V121: Animate EVERY message & caption (1-by-1 Char short / 1-by-1 Word long)
    try:
        from app.services import global_typewriter_pro as _gtw_v121
        _gtw_v121.install(application)
    except Exception as _gtw_exc:
        print(f"⚠️ global_typewriter_pro install skipped: {_gtw_exc}", flush=True)

    # ELISHA_GROUP_UI_STUDIO_V7
    from app.handlers.group_ui_studio import register_group_ui_handlers
    register_group_ui_handlers(application)

    register_owner_dashboard(application, OWNER_ID)

    # ELISHA_OWNER_PHASE_SYNC_V2
    from app.features.owner_phase_console import register_owner_phase_console
    register_owner_phase_console(application)

    # ELISHA_OWNER_PHRASE_ENGINE_V3
    from app.features.owner_phrase_engine import register_owner_phrase_engine
    register_owner_phrase_engine(application)
    from app.handlers.settings_live_actions import register_settings_live_actions
    register_settings_live_actions(application, OWNER_ID)

    from app.handlers.ai_question_bank_admin import register_ai_question_bank_handlers
    register_ai_question_bank_handlers(application, OWNER_ID)
    application.bot_data["owner_ids"] = _elisha_get_owner_ids()
    register_roast_handlers(application)
    print("✅ Roast handlers registered")

    print("DIAG: About to enter run_polling()", flush=True)

    # [ADV_EXTRA_HANDLERS_START]
    try:
        from telegram.ext import CallbackQueryHandler as _AdvExtraCQH, MessageHandler as _AdvBotMH, ChatMemberHandler as _AdvBotCMH, filters as _AdvBotF
        from app.handlers.advanced_group_settings import (
            _adv_blocks_cb as _adv_ext_blocks_cb,
            _adv_item_selector_cb as _adv_ext_sel_cb,
            _adv_block_bots_enforce as _adv_ext_bot_enf,
            _adv_block_bots_chat_member as _adv_ext_bot_cm,
        )
        application.add_handler(_AdvExtraCQH(_adv_ext_blocks_cb, pattern=r"^adv:-?\d+:(?:bview|btog|bpen|bex|brm):"), group=-150)
        application.add_handler(_AdvExtraCQH(_adv_ext_sel_cb, pattern=r"^adv:-?\d+:(?:isel|ipun|idur|noop):"), group=-150)
        application.add_handler(_AdvBotMH(_AdvBotF.StatusUpdate.NEW_CHAT_MEMBERS, _adv_ext_bot_enf), group=-145)
        application.add_handler(_AdvBotCMH(_adv_ext_bot_cm, _AdvBotCMH.CHAT_MEMBER), group=-145)
        print("ADV_EXTRA_HANDLERS_READY: blocks+selector+bot_guard registered", flush=True)
    except Exception as _adv_ext_err:
        print("ADV_EXTRA_HANDLERS_ERR:", _adv_ext_err, flush=True)
    # [ADV_EXTRA_HANDLERS_END]
    
    # LIVEQUESTIONS_COMMANDS_V2
    try:
        from telegram.ext import CommandHandler as _LQCommandHandler, CallbackQueryHandler as _LQCBHandler
        application.add_handler(_LQCommandHandler("livequestions", _livequestions_cmd))
        application.add_handler(_LQCBHandler(_livequestions_refresh_cb, pattern=r"^livequestions:refresh$"))
    except Exception as _lq_reg_err:
        print("LIVEQUESTIONS_REG_ERR:", _lq_reg_err, flush=True)

    
    # SILENT_NON_OWNER_GIVE_REG_V1
    try:
        from telegram.ext import MessageHandler as _GiveMH, filters as _GiveFilters
        application.add_handler(
            _GiveMH(
                _GiveFilters.COMMAND & _GiveFilters.Regex(r"^/(?i:give)(?:@\w+)?(?:\s|$)"),
                _silent_non_owner_give,
            ),
            group=-1,
        )
    except Exception:
        pass

    from app.handlers.whisper_dm_group import register_whisper_dm_group
    register_whisper_dm_group(application)  # ELISHA Whisper DM+Group
    try:
        from app.handlers import cloud_vault_pro as _cv_v54
        _cv_v54.install(application)
    except Exception as _cv_exc:
        print(f'⚠️ cloud_vault_pro install skipped: {_cv_exc}', flush=True)
    try:
        from app.handlers import tag_blast_pro as _tbp_v56
        _tbp_v56.install(application)
    except Exception as _tbp_exc:
        print(f'⚠️ tag_blast_pro install skipped: {_tbp_exc}', flush=True)
    try:
        from app.handlers import id_swipe_pro as _idsw_v58
        _idsw_v58.install(application)
    except Exception as _idsw_exc:
        print(f'⚠️ id_swipe_pro install skipped: {_idsw_exc}', flush=True)
    try:
        from app.handlers import native_modes_pro as _nmp_v64
        _nmp_v64.install(application)
    except Exception as _nmp_exc:
        print(f'⚠️ native_modes_pro install skipped: {_nmp_exc}', flush=True)
    try:
        from app.handlers import dm_start_rescuer_cmd as _dmr_v68
        _dmr_v68.install(application)
    except Exception as _dmr_exc:
        print(f'⚠️ dm_start_rescuer_cmd install skipped: {_dmr_exc}', flush=True)
    try:
        from app.handlers import sticker_studio_cmd as _ss_v69
        _ss_v69.install(application)
    except Exception as _ss_exc:
        print(f'⚠️ sticker_studio_cmd install skipped: {_ss_exc}', flush=True)
    # ELISHA_WORD_STICKER_TRIGGERS_V88: Word -> Sticker/Emoji Auto-Reply (Owner exempt, 10s cooldown, Vault synced)
    try:
        from app.handlers.word_sticker_triggers import register_word_sticker_triggers as _reg_wstrig_v88
        _reg_wstrig_v88(application)
    except Exception as _ws88_exc:
        print(f'⚠️ word_sticker_triggers install skipped: {_ws88_exc}', flush=True)
    # ELISHA_EASY_BUTTON_STUDIO_V118: 64-Slot Easy Button Hub (/buttons) + Global ebpop: Runtime
    try:
        from app.handlers import easy_buttons_studio as _ebtn_studio_v118
        _ebtn_studio_v118.install(application)
    except Exception as _ebtn118_exc:
        print(f'⚠️ easy_buttons_studio install skipped: {_ebtn118_exc}', flush=True)
    # ELISHA_WEBHOOK_PRO_V107: Auto Render Webhook Mode (0ms polling lag, auto polling fallback)
    from app.services.webhook_engine_pro import run_elisha_hybrid_webhook_or_polling
    run_elisha_hybrid_webhook_or_polling(application, allowed_updates=Update.ALL_TYPES)
    print("DIAG: run_polling() returned normally", flush=True)


if __name__ == "__main__":
    main()


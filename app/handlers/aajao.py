from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import json
import logging

from telegram import Update
from telegram.ext import ContextTypes
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.group import Group
from app.models.user import User
from app.models.quiz import Quiz
from app.models.quiz_run import QuizRun
from app.models.quiz_attempt import QuizAttempt
from app.utils.telegram import user_mention

logger = logging.getLogger(__name__)

OWNER_ID = 8949872235

# Per-group enable/disable.
_AAJAO_ENABLED = {}

# Controlled globally from OWNER DM.
# Default = emoji mode.
_AAJAO_MODE = "emoji"

# Controlled concurrency for Telegram membership checks.
_VERIFY_CONCURRENCY = 15

# Telegram message chunk size.
_MENTION_CHUNK_SIZE = 35

_EMOJI_POOL = (
    "🎁", "🔮", "🎲", "🛼", "😕", "💅",
    "🧙‍♀️", "🧊", "🫂", "🌸", "✨", "✨",
    "🦋", "🌙", "⭐", "🍀", "🪄", "🐼",
    "🐱", "🦊", "🐻", "🌻", "🍭", "🎧",
)


def _is_enabled(chat_id: int) -> bool:
    return _AAJAO_ENABLED.get(chat_id, True)


def _set_enabled(chat_id: int, enabled: bool) -> None:
    _AAJAO_ENABLED[chat_id] = enabled


def _set_mode(mode: str) -> None:
    global _AAJAO_MODE
    _AAJAO_MODE = mode


def _get_mode() -> str:
    return _AAJAO_MODE


def _emoji_mention(user_id: int, emoji: str) -> str:
    """Create an emoji-only clickable Telegram mention."""
    return (
        f'<a href="tg://user?id={int(user_id)}">'
        f'{emoji}'
        f'</a>'
    )


async def _verify_one_member(
    bot,
    group_id: int,
    user_id: int,
    semaphore: asyncio.Semaphore,
):
    """
    Verify one member with controlled concurrency.

    Returns Telegram User if currently active and non-bot.
    """

    async with semaphore:
        try:
            member = await bot.get_chat_member(
                chat_id=group_id,
                user_id=user_id,
            )
        except Exception:
            return None

    # Ignore users who are no longer members.
    if member.status not in (
        "member",
        "administrator",
        "creator",
        "restricted",
    ):
        return None

    # A restricted user may still exist in Telegram data
    # after leaving. Only accept restricted users when
    # Telegram explicitly says they are still a member.
    if member.status == "restricted":
        if not getattr(member, "is_member", False):
            return None

    telegram_user = member.user

    if telegram_user is None or telegram_user.is_bot:
        return None

    return telegram_user


async def _get_verified_mentions(
    context: ContextTypes.DEFAULT_TYPE,
    group_id: int,
    mode: str,
):
    """
    Build clickable mentions.

    Membership verification is concurrent but controlled,
    so /aajao does not spend a long time checking users
    one-by-one.
    """

    async with SessionLocal() as session:
        group = await session.get(Group, group_id)

        if group is None:
            return []

        try:
            tracked_ids = json.loads(
                group.member_ids or "[]"
            )
        except (TypeError, ValueError):
            tracked_ids = []

        # Existing quiz-participant support.
        quiz_result = await session.execute(
            select(User.id)
            .join(
                QuizAttempt,
                QuizAttempt.user_id == User.id,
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
                Quiz.target_chat_id == group_id
            )
            .distinct()
        )

        quiz_ids = [
            row.id
            for row in quiz_result.all()
        ]

        # De-duplicate while preserving order.
        candidate_ids = list(
            dict.fromkeys(
                int(user_id)
                for user_id in (
                    tracked_ids + quiz_ids
                )
                if str(user_id)
                .lstrip("-")
                .isdigit()
            )
        )

    if not candidate_ids:
        return []

    semaphore = asyncio.Semaphore(
        _VERIFY_CONCURRENCY
    )

    tasks = [
        _verify_one_member(
            context.bot,
            group_id,
            user_id,
            semaphore,
        )
        for user_id in candidate_ids
    ]

    # gather() preserves candidate order.
    users = await asyncio.gather(
        *tasks,
        return_exceptions=False,
    )

    mentions = []

    for telegram_user in users:
        if telegram_user is None:
            continue

        # ==========================
        # NORMAL NAME MENTION MODE
        # ==========================
        if mode == "mention":
            name = " ".join(
                part
                for part in (
                    telegram_user.first_name,
                    telegram_user.last_name,
                )
                if part
            ).strip()

            if not name:
                name = str(telegram_user.id)

            mentions.append(
                user_mention(
                    telegram_user.id,
                    name,
                )
            )

        # ==========================
        # EMOJI-ONLY MENTION MODE
        # ==========================
        else:
            emoji = _EMOJI_POOL[
                len(mentions)
                % len(_EMOJI_POOL)
            ]

            mentions.append(
                _emoji_mention(
                    telegram_user.id,
                    emoji,
                )
            )

    return mentions


async def _send_aajao_chunks(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    mentions: list[str],
    custom_message: str = "",
    thread_id=None,
) -> None:
    """Send mentions safely in Telegram-sized chunks."""

    header = (
        custom_message.strip()
        if custom_message.strip()
        else '📢\nCome join everyone~ ✨ Elisha is calling you ✨'
    )

    chunks = [
        mentions[i:i + _MENTION_CHUNK_SIZE]
        for i in range(
            0,
            len(mentions),
            _MENTION_CHUNK_SIZE,
        )
    ]

    for index, chunk in enumerate(chunks):
        mention_text = " ".join(chunk)

        if index == 0:
            text = (
                f"{header}\n\n"
                f"{mention_text}"
            )
        else:
            text = mention_text

        try:
            await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id,
                text=text,
                parse_mode="HTML",
            )
        except Exception:
            logger.exception(
                "Failed /aajao chunk=%s chat=%s",
                index + 1,
                chat_id,
            )


async def aajao_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """
    GROUP:
        /aajao
        /aajao on
        /aajao off

    OWNER DM:
        /aajao emoji
        /aajao mention
        /aajao status

    Owner only.
    """

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if message is None or chat is None or user is None:
        return

    # STRICT OWNER ONLY.
    if (not _elisha_is_owner(user.id)):
        return

    raw_args = [
        arg.strip()
        for arg in (context.args or [])
        if arg.strip()
    ]
    args = [arg.lower() for arg in raw_args]

    # ==========================================
    # OWNER DM CONTROL
    # ==========================================

    if chat.type == "private":

        if not args:
            await message.reply_text(
                "✨ /aajao control\n\n"
                "🎁 /aajao emoji — emoji mentions\n"
                "👤 /aajao mention — name mentions\n"
                "📊 /aajao status — current mode"
            )
            return

        command = args[0]

        if command == "emoji":
            _set_mode("emoji")

            await message.reply_text(
                "✅ /aajao mode → 🎁 EMOJI"
            )
            return

        if command == "mention":
            _set_mode("mention")

            await message.reply_text(
                "✅ /aajao mode → 👤 MENTION"
            )
            return

        if command == "status":
            mode = _get_mode()

            label = (
                "🎁 EMOJI"
                if mode == "emoji"
                else "👤 MENTION"
            )

            await message.reply_text(
                f"📊 /aajao mode → {label}"
            )
            return

        return

    # Only groups can execute actual /aajao.
    if chat.type not in (
        "group",
        "supergroup",
    ):
        return

    # ==========================================
    # GROUP CONTROL
    # ==========================================

    # /aajao on
    if args and args[0] == "on":
        _set_enabled(chat.id, True)
        return

    # /aajao off
    if args and args[0] == "off":
        _set_enabled(chat.id, False)
        return

    # Use all text after /aajao as the custom message.
    custom_message = " ".join(raw_args).strip()

    # Disabled for this group.
    if not _is_enabled(chat.id):
        return

    try:
        mode = _get_mode()

        mentions = await _get_verified_mentions(
            context,
            chat.id,
            mode,
        )

        if not mentions:
            return

        await _send_aajao_chunks(
            context,
            chat.id,
            mentions,
            custom_message,
            getattr(message, "message_thread_id", None),
        )

    except asyncio.CancelledError:
        raise

    except Exception:
        logger.exception(
            "Unexpected /aajao failure in chat %s",
            chat.id,
        )

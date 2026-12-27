from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
from datetime import datetime

from sqlalchemy import select

from telegram import Update
from telegram.helpers import mention_html
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.models.group import Group
from app.models.group_welcome_history import (
    GroupWelcomeEvent,
    GroupWelcomeHistory,
)


# Prevent duplicate replies when Telegram delivers both
# service-message and chat_member updates for the same event.
_WELCOME_EVENT_DEDUPE: dict[tuple[int, int, bool], float] = {}
_WELCOME_EVENT_DEDUPE_SECONDS = 8
_WELCOME_EVENT_DEDUPE_LOCK = asyncio.Lock()

ACTIVE_STATUSES = {
    "member",
    "administrator",
    "creator",
    "restricted",
}


def _is_active(status: str | None) -> bool:
    return status in ACTIVE_STATUSES


def _safe_name(user) -> str:
    name = (user.first_name or "").strip()

    if not name:
        name = (user.username or "").strip()

    return name[:80] or "bro"


async def _get_welcome_enabled(chat_id: int) -> bool:
    async with SessionLocal() as session:
        group = await session.get(Group, chat_id)
        return bool(group and group.welcome_enabled)


async def _set_welcome_enabled(
    chat_id: int,
    chat_title: str,
    enabled: bool,
) -> None:
    async with SessionLocal() as session:
        group = await session.get(Group, chat_id)

        if group is None:
            group = Group(
                id=chat_id,
                title=chat_title or "Unknown Group",
                chat_type="supergroup",
                is_bot_admin=False,
                is_approved=False,
                mute_enabled=False,
                member_ids="[]",
                welcome_enabled=enabled,
            )
            session.add(group)
        else:
            group.welcome_enabled = enabled

        await session.commit()


async def welcome_on_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        return

    if chat.type not in ("group", "supergroup"):
        return

    if (not _elisha_is_owner(user.id)):
        return

    await _set_welcome_enabled(
        chat.id,
        chat.title or "Unknown Group",
        True,
    )

    await message.reply_text("👋 Welcome Message is ON.")


async def welcome_off_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not message or not chat or not user:
        return

    if chat.type not in ("group", "supergroup"):
        return

    if (not _elisha_is_owner(user.id)):
        return

    await _set_welcome_enabled(
        chat.id,
        chat.title or "Unknown Group",
        False,
    )

    await message.reply_text("🔕 Welcome Message is OFF.")


async def _get_history(
    session,
    chat_id: int,
    user_id: int,
):
    result = await session.execute(
        select(GroupWelcomeHistory).where(
            GroupWelcomeHistory.group_id == chat_id,
            GroupWelcomeHistory.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def _get_recent_messages(
    session,
    chat_id: int,
) -> list[str]:
    result = await session.execute(
        select(GroupWelcomeEvent.message_text)
        .where(
            GroupWelcomeEvent.group_id == chat_id,
            GroupWelcomeEvent.message_text.is_not(None),
        )
        .order_by(GroupWelcomeEvent.created_at.desc())
        .limit(15)
    )

    return [
        text.strip()
        for text in result.scalars().all()
        if isinstance(text, str) and text.strip()
    ]


def _clean_reply(text: str, name: str) -> str:
    text = (text or "").strip()

    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        text = text[1:-1].strip()

    if not text:
        return f"Welcome {name} 😄"

    return text[:700].rstrip()


async def _generate_join_message(
    name: str,
    username: str | None,
    join_count: int,
    leave_count: int,
    recent_messages: list[str],
) -> str:
    if join_count == 1:
        situation = (
            "First known join. Be casually welcoming, like a regular "
            "friend noticing someone new in the group."
        )
    elif join_count <= 3:
        situation = (
            "They have come back after leaving. Tease the comeback lightly, "
            "as if this is a familiar group member returning."
        )
    else:
        situation = (
            "They keep leaving and returning. Give a tiny playful roast "
            "about the repeated comeback, but keep it warm."
        )

    recent = "\n".join(
        f"- {item}" for item in recent_messages
    ) or "- none"

    prompt = f"""
You are Elisha, a regular human-like friend in a Telegram NEET study group.

{name} just joined the group.

Name: {name}
Username: @{username or "none"}
Known joins: {join_count}
Known leaves: {leave_count}

Situation:
{situation}

Write ONE very short message that feels like a real group member typed it
without thinking too much.

STYLE:
- Cute, soft and aesthetic Telegram chat language.
- Natural English + Roman Hinglish.
- NEVER use Devanagari.
- Use the person's name naturally, but don't force it.
- 1 short sentence is preferred. Maximum 2 very short sentences.
- Use a gentle Elisha vibe with small cute emojis like 🌸 ✨ 💌 ✨ 😭 😂.
- Be warm, playful and human.
- Fresh wording every time.
- It should NOT sound like a formal welcome announcement.
- Keep the message sweet, natural and not overly decorated.

STRICTLY AVOID:
- "Welcome to the group"
- "Nice to see you here"
- "Glad to have you"
- "We're happy to have you"
- "Guess we can't shake you off"
- "Welcome back" as a standalone/template phrase
- corporate, formal, motivational or customer-support language
- questions
- mentioning AI, bots, prompts or automation
- repeating the same sentence structure
- excessive emojis

For a first join, examples of the FEEL only:
"Arre {name}, aa jao 😭"
"Yo {name}, finally entry ho gayi 😂"
"{name} aa gaya, ab padhai ka scene set 😭"

For a rejoin, examples of the FEEL only:
"{name} phir tapak gaya 😂"
"Arre {name}, comeback bhi ho gaya 😭"
"{name} ne phir entry maar di 😂"

Do NOT copy those examples. Create a fresh line.

Recent welcome/leave messages to avoid copying:
{recent}
"""

    # Save Groq quota: use a local static welcome message.
    if join_count > 1:
        return _clean_reply(f"{name} ka comeback phir ho gaya 😂", name)
    return _clean_reply(f"{name} aa gaya, padhai ka scene set 😭", name)

async def _generate_leave_message(
    name: str,
    join_count: int,
    leave_count: int,
    recent_messages: list[str],
) -> str:
    if leave_count <= 1:
        situation = (
            "This is their first known leave. React casually and briefly; "
            "don't make it dramatic."
        )
    elif leave_count <= 3:
        situation = (
            "They have left before. Give a small playful roast about "
            "their disappearing act."
        )
    else:
        situation = (
            "They repeatedly leave and return. Give a tiny funny roast "
            "about their dramatic exits."
        )

    prompt = f"""
You are Elisha, a regular friend in a Telegram NEET study group.

{name} just LEFT the group.

Name: {name}
Known joins: {join_count}
Known leaves: {leave_count}

Situation:
{situation}

Write ONE very short, natural Telegram reaction.

STYLE:
- Sound like a real friend casually reacting in the group.
- Cute, soft and aesthetic Telegram chat language.
- English + Roman Hinglish only.
- NEVER use Devanagari.
- Maximum 1 short sentence.
- Playful, gentle and slightly funny.
- Use a soft Elisha vibe with small cute emojis like 🌸 ✨ 💌 ✨ 😭 😂.
- A line with the vibe of "accha hua chala gaya 😂" is allowed.
- If they repeatedly leave, lightly roast the repeated exit.
- Keep it sweet, not harsh or dramatic.
- Do not ask a question.
- Do not sound like an announcement.
- Do not mention AI, bots, prompts or automation.
- Do not be hateful, threatening, sexual or genuinely abusive.
- Do not make it overly dramatic or emotional.

Possible FEEL only, never copy:
"Accha hua {name} chala gaya 😂"
"{name} phir nikal liya 😭"
"Iska exit scene phir shuru 😂"

Recent messages to avoid repeating:
{chr(10).join(f"- {item}" for item in recent_messages) or "- none"}

IMPORTANT:
- Do NOT write the person's name.
- Do NOT write their username.
- The bot will add a clickable name mention separately.
- Make the wording genuinely different from the recent messages.
- Do not reuse the same sentence structure.

Create a fresh line.
"""

    # Save Groq quota: use a local static leave message.
    return _clean_reply(f"Accha hua {name} chala gaya 😂", name)

async def _process_welcome_event(
    chat,
    user,
    joined: bool,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if chat is None or user is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    if user.is_bot:
        return

    # Telegram can report the same join/leave through both service-message
    # and chat_member updates. Suppress duplicate AI replies.
    dedupe_key = (chat.id, user.id, joined)
    now_ts = datetime.utcnow().timestamp()

    async with _WELCOME_EVENT_DEDUPE_LOCK:
        previous_ts = _WELCOME_EVENT_DEDUPE.get(dedupe_key)

        if (
            previous_ts is not None
            and now_ts - previous_ts < _WELCOME_EVENT_DEDUPE_SECONDS
        ):
            return

        _WELCOME_EVENT_DEDUPE[dedupe_key] = now_ts

        # Keep this tiny in-memory cache clean.
        stale_before = now_ts - _WELCOME_EVENT_DEDUPE_SECONDS
        stale_keys = [
            key
            for key, ts in _WELCOME_EVENT_DEDUPE.items()
            if ts < stale_before
        ]
        for key in stale_keys:
            _WELCOME_EVENT_DEDUPE.pop(key, None)

    name = _safe_name(user)

    async with SessionLocal() as session:
        history = await _get_history(
            session,
            chat.id,
            user.id,
        )

        if history is None:
            history = GroupWelcomeHistory(
                group_id=chat.id,
                user_id=user.id,
                user_name=name,
                username=user.username,
                join_count=0,
                leave_count=0,
            )
            session.add(history)

        history.user_name = name
        history.username = user.username

        if joined:
            history.join_count += 1
            history.last_joined_at = datetime.utcnow()
        else:
            history.leave_count += 1
            history.last_left_at = datetime.utcnow()

        join_count = history.join_count
        leave_count = history.leave_count

        await session.commit()

    try:
        from app.services.welcome_custom_service import (
            get_welcome_cfg,
            update_welcome_cfg,
            send_rendered_welcome,
            get_leave_cfg,
            update_leave_cfg,
            send_rendered_leave,
        )

        text = ""
        if joined:
            enabled = await _get_welcome_enabled(chat.id)
            if not enabled:
                return

            wcfg = get_welcome_cfg(chat.id)
            if wcfg.get("welcome_mode") == "first_join" and join_count > 1:
                return

            has_custom = bool((wcfg.get("welcome_text") or "").strip()) or bool(
                wcfg.get("welcome_media") and wcfg["welcome_media"].get("file_id")
            )
            if not has_custom:
                return

            if wcfg.get("welcome_delete_last") and wcfg.get("welcome_last_msg_id"):
                try:
                    await context.bot.delete_message(
                        chat_id=chat.id,
                        message_id=int(wcfg["welcome_last_msg_id"]),
                    )
                except Exception:
                    pass

            sent_msg = await send_rendered_welcome(
                context.bot,
                target_chat_id=chat.id,
                source_group_id=chat.id,
                user=user,
                group_name=chat.title or "Group",
                thread_id=wcfg.get("welcome_thread_id"),
                fallback_text="",
            )
            if sent_msg is not None and getattr(sent_msg, "message_id", None):
                update_welcome_cfg(chat.id, welcome_last_msg_id=int(sent_msg.message_id))
            text = wcfg.get("welcome_text") or "[custom_welcome]"
        else:
            lcfg = get_leave_cfg(chat.id)
            if not lcfg.get("leave_enabled"):
                return

            has_custom = bool((lcfg.get("leave_text") or "").strip()) or bool(
                lcfg.get("leave_media") and lcfg["leave_media"].get("file_id")
            )
            if not has_custom:
                return

            if lcfg.get("leave_delete_last") and lcfg.get("leave_last_msg_id"):
                try:
                    await context.bot.delete_message(
                        chat_id=chat.id,
                        message_id=int(lcfg["leave_last_msg_id"]),
                    )
                except Exception:
                    pass

            sent_msg = await send_rendered_leave(
                context.bot,
                target_chat_id=chat.id,
                source_group_id=chat.id,
                user=user,
                group_name=chat.title or "Group",
                thread_id=lcfg.get("leave_thread_id"),
                fallback_text="",
            )
            if sent_msg is not None and getattr(sent_msg, "message_id", None):
                update_leave_cfg(chat.id, leave_last_msg_id=int(sent_msg.message_id))
            text = lcfg.get("leave_text") or "[custom_leave]" 

        async with SessionLocal() as session:
            session.add(
                GroupWelcomeEvent(
                    group_id=chat.id,
                    user_id=user.id,
                    event_type="join" if joined else "leave",
                    message_text=text,
                    created_at=datetime.utcnow(),
                )
            )
            await session.commit()

    except Exception as exc:
        # Welcome failures must NEVER stop Elisha.
        print(
            f"⚠️ Welcome AI error in {chat.id}: "
            f"{type(exc).__name__}: {exc}"
        )


async def handle_welcome_chat_member(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """
    Compatibility handler for Telegram chat_member updates.

    Kept available, but the bot registration uses the actual
    Telegram join/leave service-message updates below.
    """
    chat_member = update.chat_member
    chat = update.effective_chat

    if not chat_member or not chat:
        return

    new_member = chat_member.new_chat_member
    old_member = chat_member.old_chat_member

    if not new_member or not new_member.user:
        return

    user = new_member.user

    if user.is_bot:
        return

    old_status = old_member.status if old_member else None
    new_status = new_member.status

    joined = (
        _is_active(new_status)
        and not _is_active(old_status)
    )

    left = (
        new_status in ("left", "kicked")
        and _is_active(old_status)
    )

    if joined:
        await _process_welcome_event(
            chat,
            user,
            True,
            context,
        )
    elif left:
        await _process_welcome_event(
            chat,
            user,
            False,
            context,
        )


async def handle_welcome_service_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """
    Reliable Telegram service-message path.

    NEW_CHAT_MEMBERS:
        actual member(s) joined the group.

    LEFT_CHAT_MEMBER:
        a member left or was removed.
    """
    message = update.effective_message
    chat = update.effective_chat

    if not message or not chat:
        return

    if chat.type not in ("group", "supergroup"):
        return

    # One or more users can join in a single Telegram service message.
    new_members = getattr(message, "new_chat_members", None)

    if new_members:
        for user in new_members:
            await _process_welcome_event(
                chat,
                user,
                True,
                context,
            )

    left_member = getattr(message, "left_chat_member", None)

    if left_member:
        await _process_welcome_event(
            chat,
            left_member,
            False,
            context,
        )


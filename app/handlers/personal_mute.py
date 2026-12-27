from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import html
import json
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, MessageEntity, Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.models.group_personal_mute import GroupPersonalMute
from app.models.user import User
from app.services.telethon_resolver import resolve_telegram_username
from app.services.group_mute_permission import can_manage_group_moderation
from app.services.gemini_ai import ask_gemini
from app.services.group_mute_permission import can_manage_group_mute


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


def _is_topic_service_reply(reply) -> bool:
    """Return True if reply is an implicit Forum Topic service message, not a user reply."""
    if reply is None:
        return True
    for attr in (
        "forum_topic_created",
        "forum_topic_edited",
        "forum_topic_closed",
        "forum_topic_reopened",
        "general_forum_topic_hidden",
        "general_forum_topic_unhidden",
    ):
        if getattr(reply, attr, None) is not None:
            return True
    return False


async def _reply_in_topic(message, text, **kwargs):
    """Reply cleanly in General chat and any Forum Topic with safe fallbacks."""
    from telegram.error import BadRequest
    is_topic = bool(getattr(message, "is_topic_message", False))
    thread_id = getattr(message, "message_thread_id", None) if is_topic else None
    if thread_id is not None and int(thread_id) != 1:
        kwargs.setdefault("message_thread_id", int(thread_id))
    else:
        kwargs.pop("message_thread_id", None)
    try:
        return await message.reply_text(text, **kwargs)
    except BadRequest as exc:
        low = str(exc).lower()
        if "message thread not found" in low:
            kw2 = dict(kwargs)
            kw2.pop("message_thread_id", None)
            return await message.reply_text(text, **kw2)
        if "message to be replied not found" in low or "message to reply not found" in low:
            kw2 = dict(kwargs)
            kw2.pop("reply_to_message_id", None)
            return await message.get_bot().send_message(chat_id=message.chat_id, text=text, **kw2)
        raise


# In-memory personal-mute index. Incoming messages consult this dictionary first;
# database reads happen at startup and when a mute is created/removed/expired.
_PERSONAL_MUTE_CACHE: dict[tuple[int, int], dict] = {}
_PERSONAL_MUTE_CACHE_READY = False


def _cache_personal_mute_row(row) -> None:
    """Synchronously update one cache key from a committed ORM row."""
    key = (int(row.chat_id), int(row.user_id)) if row is not None else None
    if key is None:
        return
    _PERSONAL_MUTE_CACHE[key] = {
        "mute_until": row.mute_until,
        "native_lock": bool(row.native_lock),
        "admin_permissions": row.admin_permissions,
        "member_permissions": row.member_permissions,
        "mute_reason": row.mute_reason,
    }


def _drop_personal_mute_cache_key(chat_id: int, user_id: int) -> None:
    _PERSONAL_MUTE_CACHE.pop((int(chat_id), int(user_id)), None)


async def _refresh_personal_mute_cache_key(chat_id: int, user_id: int) -> None:
    """Refresh one key after legacy paths that update the ORM directly."""
    async with SessionLocal() as session:
        row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat_id, "user_id": user_id},
        )
        if row is None:
            _drop_personal_mute_cache_key(chat_id, user_id)
        else:
            _cache_personal_mute_row(row)


async def warm_personal_mute_cache() -> None:
    """Preload mute records before polling starts, avoiding per-message DB reads."""
    global _PERSONAL_MUTE_CACHE_READY
    async with SessionLocal() as session:
        result = await session.execute(select(GroupPersonalMute))
        rows = result.scalars().all()

    replacement = {}
    for row in rows:
        replacement[(int(row.chat_id), int(row.user_id))] = {
            "mute_until": row.mute_until,
            "native_lock": bool(row.native_lock),
            "admin_permissions": row.admin_permissions,
            "member_permissions": row.member_permissions,
            "mute_reason": row.mute_reason,
        }

    _PERSONAL_MUTE_CACHE.clear()
    _PERSONAL_MUTE_CACHE.update(replacement)
    _PERSONAL_MUTE_CACHE_READY = True
    print(
        f"PERSONAL_MUTE_CACHE_READY records={len(replacement)}",
        flush=True,
    )


def _duration_seconds(text: str):
    # strip_numeric_uid_for_duration
    text = re.sub(r"(?<![A-Za-z0-9_])\d{5,15}(?![A-Za-z0-9_])", " ", str(text or ""))
    m = re.search(
        r"(?:for\s*)?(?:(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)\b|a\s+(day|hour|minute)s?\b)",
        text,
        re.IGNORECASE,
    )
    if not m:
        return None

    if m.group(1) is not None:
        value = int(m.group(1))
        unit = m.group(2).lower()
    else:
        value = 1
        unit = m.group(3).lower()

    if unit.startswith("m"):
        return value * 60
    if unit.startswith("h"):
        return value * 3600
    return value * 86400



def _format_duration_seconds(seconds: int) -> str:
    """Return a clean human-readable duration for mute confirmations."""
    seconds = int(seconds)

    if seconds < 60:
        return f"{seconds} second" + ("" if seconds == 1 else "s")

    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute" + ("" if minutes == 1 else "s")

    hours = minutes // 60
    if hours < 24:
        remaining_minutes = minutes % 60
        if remaining_minutes:
            return (
                f"{hours} hour" + ("" if hours == 1 else "s")
                + f" {remaining_minutes} minute"
                + ("" if remaining_minutes == 1 else "s")
            )
        return f"{hours} hour" + ("" if hours == 1 else "s")

    days = hours // 24
    remaining_hours = hours % 24
    if remaining_hours:
        return (
            f"{days} day" + ("" if days == 1 else "s")
            + f" {remaining_hours} hour"
            + ("" if remaining_hours == 1 else "s")
        )

    return f"{days} day" + ("" if days == 1 else "s")



async def _ai_mute_condition(text: str):
    """
    Detect condition-based mute requests such as:
      until her breakup
      until he comes back
      until I say stop

    Returns a short human-readable reason, or None.
    AI only classifies/extracts the condition.
    It never invents a date or duration.
    """
    prompt = f"""
You are a strict Telegram mute-condition parser.

Determine whether this command contains a condition-based mute.

Examples:
"Elisha mute her until her breakup"
-> CONDITION: until her breakup

"mute him until he comes back"
-> CONDITION: until he comes back

"mute her until I say stop"
-> CONDITION: until I say stop

"mute him for 2 hours"
-> NONE

"mute her till 7PM"
-> NONE

Return exactly one of:

NONE
CONDITION: <short reason>

Never invent a condition.
Never convert a condition into a time or date.
Maximum reason length: 100 characters.

Command:
{text}
"""

    try:
        raw = await asyncio.to_thread(ask_gemini, prompt)
        value = (raw or "").strip()

        if value.upper() == "NONE":
            return None

        m = re.fullmatch(
            r"CONDITION:\s*(.{1,100})",
            value,
            re.IGNORECASE | re.DOTALL,
        )

        if not m:
            return None

        reason = re.sub(r"\s+", " ", m.group(1)).strip()

        return reason or None

    except Exception as exc:
        print(
            f"⚠️ [SMART_MUTE] Condition parser failed: "
            f"{type(exc).__name__}: {str(exc)[:300]}",
            flush=True,
        )
        return None

async def _ai_duration_seconds(text: str):
    """
    Use Gemini only to convert natural-language duration into seconds.
    AI does not decide target, permissions, or moderation actions.
    """
    prompt = f"""
You are a strict duration parser for a Telegram moderation bot.

Extract ONLY the requested mute duration from the command.

Return ONLY an integer number of seconds.
No words. No JSON. No markdown. No explanation.

Examples:
"for two hours" -> 7200
"for forty five minutes" -> 2700
"for half an hour" -> 1800
"for a couple of hours" -> 7200
"for three days" -> 259200
"for one week" -> 604800

Return 0 if there is no deterministic duration.

Return 0 for conditions such as:
"until her breakup"
"until he feels better"
"until further notice"
"until I say stop"
"for some time"

Maximum accepted duration: 30 days.

Command:
{text}
"""

    try:
        raw = await asyncio.to_thread(ask_gemini, prompt)
        value = (raw or "").strip()

        if not re.fullmatch(r"\d+", value):
            print(
                f"⚠️ [SMART_MUTE] Invalid AI duration: {value[:120]!r}",
                flush=True,
            )
            return None

        seconds = int(value)

        if seconds <= 0 or seconds > 30 * 86400:
            return None

        print(
            f"🤖 [SMART_MUTE] Parsed {seconds}s from {text[:120]!r}",
            flush=True,
        )

        return seconds

    except Exception as exc:
        print(
            f"⚠️ [SMART_MUTE] Parser failed: "
            f"{type(exc).__name__}: {str(exc)[:300]}",
            flush=True,
        )
        return None

def _clock_time_until(text: str):
    """
    Parse:
      till 7PM
      till 7 PM
      till 7:20PM
      till 11:45 PM

    Returns UTC-naive datetime for DB storage.
    If the time has already passed today, use tomorrow.
    """
    m = re.search(
        r"\btill\s+(\d{1,2})(?::(\d{2}))?\s*(AM|PM)\b",
        text,
        re.IGNORECASE,
    )

    if not m:
        return None

    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    am_pm = m.group(3).upper()

    if hour < 1 or hour > 12 or minute > 59:
        return None

    if am_pm == "AM":
        hour = 0 if hour == 12 else hour
    else:
        hour = 12 if hour == 12 else hour + 12

    ist = ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(ist)

    target = now_ist.replace(
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )

    if target <= now_ist:
        target += timedelta(days=1)

    return target.astimezone(timezone.utc).replace(tzinfo=None)


async def _is_admin(bot, chat_id: int, user_id: int) -> bool:
    # Bot owner has full moderation access even if not a group admin.
    if _elisha_is_owner(user_id):
        return True

    member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    return member.status in ("administrator", "creator")


async def _bot_can_delete(bot, chat_id: int) -> bool:
    me = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return me.status == "administrator" and bool(me.can_delete_messages)


async def _bot_can_restrict(bot, chat_id: int) -> bool:
    me = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return (
        me.status == "administrator"
        and bool(getattr(me, "can_restrict_members", False))
    )


def _serialize_member_permissions(permissions) -> str | None:
    if permissions is None:
        return None

    fields = (
        "can_send_messages",
        "can_send_audios",
        "can_send_documents",
        "can_send_photos",
        "can_send_videos",
        "can_send_video_notes",
        "can_send_voice_notes",
        "can_send_polls",
        "can_send_other_messages",
        "can_add_web_page_previews",
        "can_change_info",
        "can_invite_users",
        "can_pin_messages",
        "can_manage_topics",
    )
    data = {
        name: getattr(permissions, name, None)
        for name in fields
    }
    return json.dumps(data, separators=(",", ":"))


async def _apply_native_member_mute(bot, chat_id: int, target_id: int) -> bool:
    try:
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            permissions=ChatPermissions(
                can_send_messages=False,
                can_send_audios=False,
                can_send_documents=False,
                can_send_photos=False,
                can_send_videos=False,
                can_send_video_notes=False,
                can_send_voice_notes=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False,
                can_change_info=False,
                can_invite_users=False,
                can_pin_messages=False,
                can_manage_topics=False,
            ),
        )
        return True
    except Exception as exc:
        print(
            f"⚠️ NATIVE PERSONAL MUTE FAILED chat={chat_id} "
            f"user={target_id}: {type(exc).__name__}: {exc}",
            flush=True,
        )
        return False


async def _restore_saved_member(
    bot, chat_id: int, target_id: int, permissions_json: str | None
) -> bool:
    if not permissions_json:
        return False

    try:
        cm_chk = await bot.get_chat_member(chat_id=chat_id, user_id=target_id)
        if str(getattr(cm_chk, "status", "") or "").lower() in ("kicked", "banned", "left"):
            return True
        data = json.loads(permissions_json)
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            permissions=ChatPermissions(**data),
        )
        return True
    except Exception as exc:
        print(
            f"⚠️ MEMBER PERMISSION RESTORE FAILED chat={chat_id} "
            f"user={target_id}: {type(exc).__name__}: {exc}",
            flush=True,
        )
        return False


async def _resolve_username(
    session,
    username: str,
    *,
    allow_first_name: bool = False,
):
    username = username.lstrip("@").strip().lower()
    conditions = []

    if hasattr(User, "username"):
        conditions.append(func.lower(User.username) == username)

    # Display-name matching is only for legacy natural-language commands.
    # Never use a display name to resolve an explicit @username.
    if allow_first_name and hasattr(User, "first_name"):
        conditions.append(func.lower(User.first_name) == username)

    if not conditions:
        return None

    result = await session.execute(select(User).where(or_(*conditions)))
    users = result.scalars().all()

    if len(users) == 1:
        return users[0]

    return None


async def _target_from_message(message, session):
    text = message.text or ""

    # Ignore @BotUsername in commands such as /mute@BotUsername.
    # A separate @username in the remaining text can target a specific user.
    target_text = re.sub(
        r"^\s*/(?:mute|unmute)@[A-Za-z0-9_]+",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    )

    # Explicit target username, excluding the bot-command suffix.
    match = re.search(r"@([A-Za-z0-9_]{1,32})", target_text)
    if match:
        username = match.group(1)

        target = await _resolve_username(session, username)
        if target is not None:
            return target

        try:
            target = await resolve_telegram_username(username)
        except Exception:
            target = None

        if target is not None and getattr(target, "id", None) is not None:
            return target

        return None

    # Clickable Telegram mention.
    for entity in (message.entities or []):
        if entity.type == MessageEntity.TEXT_MENTION and entity.user:
            return entity.user

    # Explicit numeric Telegram User ID (e.g., /mute 6995053048 or /mute 6995053048 10m).
    cmd_stripped = re.sub(
        r"^\s*(?:elisha\s+(?:mute|unmute)|/(?:mute|unmute)(?:@[A-Za-z0-9_]+)?)\b",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    ).strip()
    id_match = re.search(r"(?<![A-Za-z0-9_])(\d{5,15})(?![A-Za-z0-9_])", cmd_stripped)
    if id_match:
        uid = int(id_match.group(1))
        try:
            cm = await message.get_bot().get_chat_member(chat_id=message.chat_id, user_id=uid)
            if cm and getattr(cm, "user", None) is not None:
                return cm.user
        except Exception:
            pass
        from types import SimpleNamespace
        return SimpleNamespace(
            id=uid,
            first_name=f"User {uid}",
            last_name=None,
            full_name=f"User {uid}",
            username=None,
            is_bot=False,
        )

    # Reply target: use the replied-to member if no explicit target was given.
    reply = message.reply_to_message
    if reply is not None and not _is_topic_service_reply(reply) and reply.from_user is not None:
        return reply.from_user

    # Legacy natural-language commands may use an exact first name.
    match = re.match(
        r"^\s*Elisha\s+(?:mute|unmute)\s+(?:him|her)\s+"
        r"([A-Za-z0-9_.-]+)\s*$",
        text,
        re.IGNORECASE,
    )
    if not match:
        match = re.match(
            r"^\s*Elisha\s+(?:mute|unmute)\s+"
            r"([A-Za-z0-9_.-]+)\s*$",
            text,
            re.IGNORECASE,
        )

    if match:
        return await _resolve_username(
            session, match.group(1), allow_first_name=True
        )

    return None


async def _target_member(bot, chat_id: int, target_id: int):
    """
    Fetch the LIVE Telegram member for exactly target_id.

    Group-role truth comes only from Telegram's current member object.
    Username, display name, database records, and message text are
    never used to determine whether someone is the group owner.
    """
    try:
        member = await bot.get_chat_member(
            chat_id=chat_id,
            user_id=target_id,
        )
    except Exception:
        return None

    # Hard identity check: Telegram must return the exact requested user.
    if getattr(getattr(member, "user", None), "id", None) != target_id:
        return None

    return member


def _serialize_admin_permissions(member) -> str | None:
    """Save the exact admin rights before temporary demotion."""
    if member is None or member.status != "administrator":
        return None

    data = {
        "is_anonymous": bool(getattr(member, "is_anonymous", False)),
        "can_manage_chat": bool(getattr(member, "can_manage_chat", False)),
        "can_change_info": bool(getattr(member, "can_change_info", False)),
        "can_post_messages": bool(getattr(member, "can_post_messages", False)),
        "can_edit_messages": bool(getattr(member, "can_edit_messages", False)),
        "can_delete_messages": bool(getattr(member, "can_delete_messages", False)),
        "can_invite_users": bool(getattr(member, "can_invite_users", False)),
        "can_restrict_members": bool(getattr(member, "can_restrict_members", False)),
        "can_pin_messages": bool(getattr(member, "can_pin_messages", False)),
        "can_promote_members": bool(getattr(member, "can_promote_members", False)),
        "can_manage_video_chats": bool(getattr(member, "can_manage_video_chats", False)),
        "can_manage_topics": bool(getattr(member, "can_manage_topics", False)),
        "can_post_stories": bool(getattr(member, "can_post_stories", False)),
        "can_edit_stories": bool(getattr(member, "can_edit_stories", False)),
        "can_delete_stories": bool(getattr(member, "can_delete_stories", False)),
    }

    return json.dumps(data, separators=(",", ":"))


_ADMIN_DEMOTION_ERRORS: dict[tuple[int, int], str] = {}


async def _temporarily_demote_admin(
    bot,
    chat_id: int,
    target_id: int,
) -> bool:
    """Demote an admin and then apply the existing personal mute."""
    _ADMIN_DEMOTION_ERRORS.pop((int(chat_id), int(target_id)), None)
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            is_anonymous=False,
            can_manage_chat=False,
            can_change_info=False,
            can_post_messages=False,
            can_edit_messages=False,
            can_delete_messages=False,
            can_invite_users=False,
            can_restrict_members=False,
            can_pin_messages=False,
            can_promote_members=False,
            can_manage_video_chats=False,
            can_manage_topics=False,
            can_post_stories=False,
            can_edit_stories=False,
            can_delete_stories=False,
        )

        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            permissions=ChatPermissions(
                can_send_messages=False,
                can_send_audios=False,
                can_send_documents=False,
                can_send_photos=False,
                can_send_videos=False,
                can_send_video_notes=False,
                can_send_voice_notes=False,
                can_send_polls=False,
                can_send_other_messages=False,
                can_add_web_page_previews=False,
                can_change_info=False,
                can_invite_users=False,
                can_pin_messages=False,
                can_manage_topics=False,
            ),
        )

        return True

    except Exception as exc:
        _ADMIN_DEMOTION_ERRORS[(int(chat_id), int(target_id))] = str(exc).strip()[:1000]
        print(
            f"⚠️ ADMIN TEMP DEMOTION FAILED "
            f"chat={chat_id} user={target_id}: "
            f"{type(exc).__name__}: {str(exc)[:300]}",
            flush=True,
        )
        return False


async def _restore_saved_admin(
    bot,
    chat_id: int,
    target_id: int,
    permissions_json: str | None,
) -> bool:
    """Restore the administrator rights saved before mute."""
    if not permissions_json:
        return False

    try:
        data = json.loads(permissions_json)

        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            is_anonymous=bool(data.get("is_anonymous", False)),
            can_manage_chat=bool(data.get("can_manage_chat", False)),
            can_change_info=bool(data.get("can_change_info", False)),
            can_post_messages=bool(data.get("can_post_messages", False)),
            can_edit_messages=bool(data.get("can_edit_messages", False)),
            can_delete_messages=bool(data.get("can_delete_messages", False)),
            can_invite_users=bool(data.get("can_invite_users", False)),
            can_restrict_members=bool(data.get("can_restrict_members", False)),
            can_pin_messages=bool(data.get("can_pin_messages", False)),
            can_promote_members=bool(data.get("can_promote_members", False)),
            can_manage_video_chats=bool(data.get("can_manage_video_chats", False)),
            can_manage_topics=bool(data.get("can_manage_topics", False)),
            can_post_stories=bool(data.get("can_post_stories", False)),
            can_edit_stories=bool(data.get("can_edit_stories", False)),
            can_delete_stories=bool(data.get("can_delete_stories", False)),
        )

        return True

    except Exception as exc:
        print(
            f"⚠️ ADMIN RESTORE FAILED "
            f"chat={chat_id} user={target_id}: "
            f"{type(exc).__name__}: {str(exc)[:300]}",
            flush=True,
        )
        return False


async def _save_mute(
    chat_id: int,
    target_id: int,
    muted_by: int,
    seconds,
    admin_permissions: str | None = None,
    mute_reason: str | None = None,
    member_permissions: str | None = None,
    native_lock: bool = False,
):
    mute_until = None
    if seconds and seconds > 0:
        mute_until = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=seconds)

    async with SessionLocal() as session:
        row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat_id, "user_id": target_id},
        )

        if row is None:
            row = GroupPersonalMute(
                chat_id=chat_id,
                user_id=target_id,
                mute_until=mute_until,
                muted_by=muted_by,
                admin_permissions=admin_permissions,
                mute_reason=mute_reason,
                member_permissions=member_permissions,
                native_lock=native_lock,
            )
            session.add(row)
        else:
            row.mute_until = mute_until
            if not (
                row.native_lock
                and _elisha_is_owner(row.muted_by)
                and (not _elisha_is_owner(muted_by))
            ):
                row.muted_by = muted_by
            if admin_permissions is not None:
                row.admin_permissions = admin_permissions
            if mute_reason is not None:
                row.mute_reason = mute_reason
            if member_permissions is not None:
                row.member_permissions = member_permissions
            if native_lock:
                row.native_lock = True

        await session.commit()

    await _refresh_personal_mute_cache_key(chat_id, target_id)


async def _remove_mute(chat_id: int, target_id: int) -> bool:
    async with SessionLocal() as session:
        row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat_id, "user_id": target_id},
        )
        if row is None:
            return False

        await session.delete(row)
        await session.commit()

    _drop_personal_mute_cache_key(chat_id, target_id)
    return True


async def _auto_delete_message(bot, chat_id: int, message_id: int, delay: int = 10):
    """Delete a bot announcement after a short delay."""
    try:
        await asyncio.sleep(delay)
        await bot.delete_message(
            chat_id=chat_id,
            message_id=message_id,
        )
    except Exception:
        # The message may already be deleted or permissions may have changed.
        pass




def _extract_custom_mute_reason(message, raw_text: str) -> str | None:
    # Extract reason from `/mute [target] [duration] [reason]` or `Elisha mute [target] [duration] [reason]`.
    t = (raw_text or "").strip()
    if not t:
        return None
    t = re.sub(
        r"^\s*(?:/(?:mute|tmute|pmute)(?:@\w+)?|(?:elisha|elisa)\s+(?:please\s+)?(?:mute|chup|silence))\b",
        "",
        t,
        count=1,
        flags=re.IGNORECASE,
    ).strip()
    if not t:
        return None

    is_reply = bool(getattr(message, "reply_to_message", None) and getattr(message.reply_to_message, "from_user", None))
    if not is_reply:
        t = re.sub(r"^\s*(?:@\w+|\d{5,15})\b", "", t, count=1).strip()

    t = re.sub(r"^(?:him|her|them|isko|isse|usko|usse|ye\s+banda|ko)\b\s*", "", t, flags=re.IGNORECASE).strip()

    t = re.sub(
        r"(?i)\b(?:for\s+)?\d+\s*(?:s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|week|weeks)\b(?:\s*(?:ke\s+liye|tak))?",
        " ",
        t,
    )
    t = re.sub(r"(?i)\b(?:till|til|until)\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\b", " ", t)
    t = re.sub(r"(?i)\b(?:permanent|perm|forever)\b", " ", t)

    t = re.sub(r"^(?:[-:|–—]+|(?:reason|for|because|kyuki|kyunki)\s*[:\-]?)\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s{2,}", " ", t).strip(" -:|,.")
    return t[:240] if t else None


async def handle_personal_mute_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    user = message.from_user
    sender_chat = message.sender_chat

    actor_id = user.id if user is not None else None
    sender_chat_id = sender_chat.id if sender_chat is not None else None
    actor_name = html.escape(user.full_name if user is not None else "Moderator")

    print(
        f"PERSONAL MUTE COMMAND: chat={chat.id} actor={actor_id} "
        f"text={(message.text or '')[:100]}",
        flush=True,
    )

    if not await can_manage_group_moderation(
        context.bot,
        chat.id,
        actor_id,
        sender_chat_id=sender_chat_id,
    ):
        # Strictly silent for regular members (zero response!)
        return

    if not await _bot_can_restrict(context.bot, chat.id):
        await _reply_in_topic(message, 
            "🙂‍↔️ I need <b>Restrict Members</b> permission to use personal mute.",
            parse_mode="HTML",
        )
        return

    text = (message.text or "").strip()
    lower = text.lower()

    # Support legacy Elisha commands + Telegram slash commands.
    is_unmute = bool(
        re.match(
            r"^\s*(?:elisha\s+unmute|/unmute(?:@[A-Za-z0-9_]+)?)\b",
            lower,
            re.IGNORECASE,
        )
    )

    is_mute = bool(
        re.match(
            r"^\s*(?:elisha\s+mute|/mute(?:@[A-Za-z0-9_]+)?)\b",
            lower,
            re.IGNORECASE,
        )
    )

    if not (is_mute or is_unmute):
        return

    if re.search(r"\bwhole\s+group\b", lower):
        return

    print(
        f"UNMUTE DEBUG: resolving target, chat={chat.id}",
        flush=True,
    )
    try:
        async with SessionLocal() as session:
            target = await _target_from_message(message, session)
    except Exception as exc:
        print(
            f"UNMUTE TARGET ERROR: {type(exc).__name__}: {exc}",
            flush=True,
        )
        await _reply_in_topic(message, "🙂‍↔️ Target lookup failed. Check bot logs.")
        return

    print(
        "UNMUTE TARGET RESOLVED: "
        f"type={type(target).__module__}.{type(target).__name__} "
        f"id={getattr(target, 'id', None)} "
        f"username={getattr(target, 'username', None)!r} "
        f"first_name={getattr(target, 'first_name', None)!r} "
        f"text={(message.text or '')[:100]!r}",
        flush=True,
    )

    if target is None:
            await _reply_in_topic(message, 
                "⚠️ <b>Target user not found.</b>\n"
                "Please verify the username or user ID and try again.",
                parse_mode="HTML",
            )
            return

    target_id = target.id

    # Owner + bot owner are permanently protected.
    if _elisha_is_owner(target_id):
        return

    print(
        f"UNMUTE DEBUG: fetching member chat={chat.id} user={target_id}",
        flush=True,
    )
    try:
        target_member = await _target_member(
            context.bot, chat.id, target_id
        )
    except Exception as exc:
        print(
            f"UNMUTE MEMBER ERROR: {type(exc).__name__}: {exc}",
            flush=True,
        )
        await _reply_in_topic(message, "🙂‍↔️ Member lookup failed. Check bot logs.")
        return

    returned_user = getattr(target_member, "user", None)
    print(
        "UNMUTE MEMBER DETAILS: "
        f"requested_id={target_id} "
        f"returned_id={getattr(returned_user, 'id', None)} "
        f"returned_username={getattr(returned_user, 'username', None)!r} "
        f"status={getattr(target_member, 'status', None)} "
        f"chat_id={chat.id}",
        flush=True,
    )

    if target_member is None:
        await _reply_in_topic(message, "🙂‍↔️ I couldn't find that member in this group.")
        return

    # Only the group creator is protected.
    # Other administrators are allowed to be personally muted.
    if target_member.status == "creator":
        return

    if target_member.status not in (
        "member",
        "restricted",
        "administrator",
    ):
        await _reply_in_topic(message, "🙂‍↔️ This user is not an active group member.")
        return

    if is_unmute:
        async with SessionLocal() as owner_lock_session:
            owner_locked_row = await owner_lock_session.get(
                GroupPersonalMute,
                {"chat_id": chat.id, "user_id": target_id},
            )

        actor_is_creator = False
        if actor_id is not None:
            try:
                actor_member = await context.bot.get_chat_member(
                    chat.id, actor_id
                )
                actor_is_creator = actor_member.status == "creator"
            except Exception:
                actor_is_creator = False

        # 1. Strictly protect /chup soft-mutes against ALL non-owners (including Group Owner)
        #    even when invoked via natural language ('Elisha unmute ...')!
        if (not _elisha_is_owner(actor_id)):
            try:
                from app.handlers import chup_lock as _cl
                await _cl._ensure_cache()
                if (int(chat.id), int(target_id)) in _cl._LOCKED:
                    from app.handlers.owner_mute_guard import build_owner_mute_restricted_notice
                    _t_name = (
                        getattr(target, "first_name", None)
                        or getattr(target, "username", None)
                        or "User"
                    )
                    await _reply_in_topic(
                        message,
                        build_owner_mute_restricted_notice(int(target_id), _t_name),
                        parse_mode="HTML",
                    )
                    return
            except Exception:
                pass

        # 2. Protect Musaddik's /mute against other admins (Musaddik & Group Owner allowed!)
        if (
            owner_locked_row is not None
            and _elisha_is_owner(owner_locked_row.muted_by)
            and (not _elisha_is_owner(actor_id))
            and not actor_is_creator
        ):
            from app.handlers.owner_mute_guard import build_owner_mute_restricted_notice
            _t_name = (
                getattr(target, "first_name", None)
                or getattr(target, "username", None)
                or "User"
            )
            await _reply_in_topic(
                message,
                build_owner_mute_restricted_notice(int(target_id), _t_name),
                parse_mode="HTML",
            )
            return

        # --------------------------------------------------------
        # CONDITION LOCK
        # Special group + specific user:
        # Only the bot owner can manually release this
        # condition-based mute.
        # --------------------------------------------------------
        if (
            chat.id == -1003960855529
            and target_id == 7815291508
        ):
            async with SessionLocal() as lock_session:
                locked_row = await lock_session.get(
                    GroupPersonalMute,
                    {"chat_id": chat.id, "user_id": target_id},
                )

            if (
                locked_row is not None
                and locked_row.mute_reason
            ):
                if (not _elisha_is_owner(actor_id)):
                    await _reply_in_topic(message, 
                        "🔒 <b>MUTE LOCKED</b> 🔒\n\n"
                        '⚠️ Cannot unmute right now.\n'
                        '💬 Reason: <b>Active mute lock is still enforced.</b>',
                        parse_mode="HTML",
                    )
                    return

                # Owner is allowed to release the condition lock.
                print(
                    f"🔓 CONDITION LOCK RELEASED: "
                    f"chat={chat.id} user={target_id} "
                    f"by_owner={actor_id}",
                    flush=True,
                )

                # A regular member may also have a separate native mute.
                # Continue through the existing /unmute logic to handle it.

        async with SessionLocal() as restore_session:
            mute_row = await restore_session.get(
                GroupPersonalMute,
                {"chat_id": chat.id, "user_id": target_id},
            )

            if mute_row is not None and mute_row.admin_permissions:
                restored = await _restore_saved_admin(
                    context.bot,
                    chat.id,
                    target_id,
                    mute_row.admin_permissions,
                )

                if not restored:
                    await _reply_in_topic(message, 
                        "🙂‍↔️ I couldn't restore this administrator's "
                        "previous permissions."
                    )
                    return

                await restore_session.delete(mute_row)
                await restore_session.commit()
                _drop_personal_mute_cache_key(chat.id, target_id)
                removed = True

            elif (
                mute_row is not None
                and mute_row.native_lock
                and mute_row.member_permissions
            ):
                restored = await _restore_saved_member(
                    context.bot,
                    chat.id,
                    target_id,
                    mute_row.member_permissions,
                )

                if not restored:
                    await _reply_in_topic(message, 
                        "🙂‍↔️ I couldn't restore this member's "
                        "previous permissions. The mute record is preserved."
                    )
                    return

                await restore_session.delete(mute_row)
                await restore_session.commit()
                _drop_personal_mute_cache_key(chat.id, target_id)
                removed = True

            else:
                removed = await _remove_mute(chat.id, target_id)

        # Sweep ALL auxiliary mute systems (Bio-Link, Ban-Words, Spam, Captcha, Smart AI, Telegram restricted)!
        aux_unmuted = False
        try:
            from app.services.moderation_shield import unmute_user_across_all_systems
            aux_unmuted, _cleared_srcs = await unmute_user_across_all_systems(
                context.bot,
                chat.id,
                target_id,
                bot_data=getattr(context.application, "bot_data", None),
                target_member=target_member,
            )
        except Exception as _aux_exc:
            print(f"UNIFIED_UNMUTE_SWEEP_ERR chat={chat.id} user={target_id}: {_aux_exc}", flush=True)

        username = getattr(target, "username", None)
        raw_first = str(getattr(target, "first_name", None) or getattr(target, "full_name", None) or username or "User").strip()
        safe_first = html.escape(raw_first or "User")
        user_label = f"{safe_first} @{html.escape(username)}" if username else safe_first

        if removed or aux_unmuted:
            actor_disp_html = (
                f'<a href="tg://user?id={actor_id}">{actor_name}</a>'
                if actor_id
                else f"<b>{actor_name}</b>"
            )
            await _reply_in_topic(message, 
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                "🔊 <b>𝚄𝙽𝙼𝚄𝚃𝙴𝙳</b> 🔊\n"
                "✼ ✧ ₊\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                f'👤 <b>User:</b> <a href="tg://user?id={target.id}">{user_label}</a>\n'
                f'🛡️ <b>Unmuted by:</b> {actor_disp_html}\n'
                "<blockquote>💬 <b>Status:</b> can chat again</blockquote>\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
                parse_mode="HTML",
                _egui_key="group_personal_unmute_notice",
            )
        else:
            await _reply_in_topic(message, 
                f'✨ <a href="tg://user?id={target.id}">{safe_first}</a> is not muted.',
                parse_mode="HTML",
            )
        return

    seconds = _duration_seconds(text)
    clock_mute_until = _clock_time_until(text)

    # "permanent" means no expiry.
    permanent = bool(re.search(r"\b(permanent|perm)\b", lower))

    # Avoid AI calls for plain mute commands such as a reply + "/mute",
    # "/mute @username", or "Elisha mute Ziya".
    # AI parsing remains enabled when the command contains a clear
    # condition or natural-language duration cue.
    condition_intent = bool(re.search(
        r"\b(until|unless|whenever|when|once|after|before|till|til|"
        r"breakup|comes back|come back|returns?|say stop|further notice)\b",
        lower,
    ))
    duration_intent = bool(re.search(
        r"\b(for|half|couple|few|some time|while|minute|minutes|min|"
        r"hour|hours|hr|hrs|minute|minutes|mins|day|days|week|weeks|month|months|"
        r"second|seconds|forever)\b",
        lower,
    ))

    # AI condition-based mute: preserve requests such as
    # "Elisha mute her until her breakup".
    mute_reason = None
    is_condition_mute = False
    if (
        seconds is None
        and clock_mute_until is None
        and is_mute
        and condition_intent
    ):
        mute_reason = await _ai_mute_condition(text)
        if mute_reason:
            is_condition_mute = True

    # Smart AI duration fallback remains available for natural-language
    # durations not handled by the deterministic parser.
    ai_duration_used = False
    if (
        seconds is None
        and clock_mute_until is None
        and not permanent
        and not mute_reason
        and is_mute
        and duration_intent
    ):
        seconds = await _ai_duration_seconds(text)
        if seconds is not None:
            ai_duration_used = True

    # "till 7PM" / "till 7:20PM" uses the exact IST clock time.
    if re.search(r"\btill\b", lower) and clock_mute_until is None:
        await _reply_in_topic(message, 
            "🙂‍↔️ Invalid time format.\n\n"
            "Use for example:\n"
            "<code>Elisha mute him till 7PM</code>\n"
            "<code>Elisha mute her till 7:20PM</code>",
            parse_mode="HTML",
        )
        return

    # Plain /mute with no duration = permanent/infinite mute.
    # No duration-selection keyboard is shown.
    if (
        seconds is None
        and clock_mute_until is None
        and not permanent
        and not is_condition_mute
        and is_mute
    ):
        permanent = True

    if is_mute and not mute_reason:
        mute_reason = _extract_custom_mute_reason(message, text)

    saved_admin_permissions = None
    saved_member_permissions = None

    async with SessionLocal() as prior_mute_session:
        prior_mute_row = await prior_mute_session.get(
            GroupPersonalMute,
            {"chat_id": chat.id, "user_id": target_id},
        )

    if target_member.status == "administrator":
        if (
            prior_mute_row is not None
            and prior_mute_row.native_lock
            and prior_mute_row.admin_permissions
        ):
            saved_admin_permissions = prior_mute_row.admin_permissions
        else:
            saved_admin_permissions = _serialize_admin_permissions(
                target_member
            )

        if saved_admin_permissions is None:
            await _reply_in_topic(message, 
                "🙂‍↔️ I couldn't save this administrator's permissions."
            )
            return

        if not await _temporarily_demote_admin(
            context.bot,
            chat.id,
            target_id,
        ):
            error_text = _ADMIN_DEMOTION_ERRORS.get(
                (int(chat.id), int(target_id)), ""
            )
            if error_text:
                safe_error = error_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                await _reply_in_topic(message, 
                    f"⚠️ Could not mute this administrator.\n<blockquote>{safe_error}</blockquote>",
                    parse_mode="HTML",
                )
            else:
                await _reply_in_topic(message, 
                    "⚠️ Could not mute this administrator because Telegram rejected the permission change."
                )
            return

    else:
        if (
            prior_mute_row is not None
            and prior_mute_row.native_lock
            and prior_mute_row.member_permissions
        ):
            saved_member_permissions = prior_mute_row.member_permissions
        else:
            current_permissions = getattr(target_member, "permissions", None)

            if current_permissions is None:
                group_chat = await context.bot.get_chat(chat.id)
                current_permissions = getattr(group_chat, "permissions", None)

            saved_member_permissions = _serialize_member_permissions(
                current_permissions
            )

        if saved_member_permissions is None:
            await _reply_in_topic(message, 
                "🙂‍↔️ I couldn't save the member's original permissions. "
                "No mute was applied."
            )
            return

        if not await _apply_native_member_mute(
            context.bot, chat.id, target_id
        ):
            await _reply_in_topic(message, 
                "🙂‍↔️ Telegram could not apply the native mute. "
                "Check the bot's Restrict Members permission."
            )
            return

    if clock_mute_until is not None:
        async with SessionLocal() as save_session:
            row = await save_session.get(
                GroupPersonalMute,
                {"chat_id": chat.id, "user_id": target_id},
            )

            if row is None:
                row = GroupPersonalMute(
                    chat_id=chat.id,
                    user_id=target_id,
                    mute_until=clock_mute_until,
                    muted_by=actor_id,
                    admin_permissions=saved_admin_permissions,
                    mute_reason=mute_reason,
                    member_permissions=saved_member_permissions,
                    native_lock=True,
                )
                save_session.add(row)
            else:
                row.mute_until = clock_mute_until
                if not (
                    row.native_lock
                    and _elisha_is_owner(row.muted_by)
                    and (not _elisha_is_owner(actor_id))
                ):
                    row.muted_by = actor_id
                if saved_admin_permissions is not None:
                    row.admin_permissions = saved_admin_permissions
                if saved_member_permissions is not None:
                    row.member_permissions = saved_member_permissions
                row.native_lock = True
                if mute_reason is not None:
                    row.mute_reason = mute_reason

            await save_session.commit()
        await _refresh_personal_mute_cache_key(chat.id, target_id)
    else:
        await _save_mute(
            chat.id,
            target_id,
            actor_id,
            0 if permanent else seconds,
            saved_admin_permissions,
            mute_reason,
            saved_member_permissions,
            True,
        )

    if is_condition_mute and mute_reason:
        duration_text = "Until condition is resolved"
    elif permanent:
        duration_text = "Permanent"
    elif clock_mute_until is not None:
        ist = ZoneInfo("Asia/Kolkata")
        duration_text = (
            clock_mute_until
            .replace(tzinfo=timezone.utc)
            .astimezone(ist)
            .strftime("%-I:%M %p IST")
        )
    elif seconds:
        duration_text = _format_duration_seconds(seconds)
    else:
        duration_text = text

    await _reply_in_topic(message, 
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "🤫 <b>𝙼𝚄𝚃𝙴𝙳</b> 🤫\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 <b>User:</b> <a href="tg://user?id={target.id}">{target.first_name}</a>\n'
        f'🛡️ <b>Muted by:</b> <a href="tg://user?id={actor_id}">{actor_name}</a>\n'
        f"<blockquote>⏱️ <b>Duration:</b> {duration_text}</blockquote>\n"
        + (
            f"<blockquote>💬 <b>Reason:</b> {html.escape(mute_reason)}</blockquote>\n"
            if mute_reason
            else ""
        )
        + "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
        parse_mode="HTML",
        _egui_key="group_personal_mute_notice",
    )


async def handle_personal_mute_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query
    if query is None:
        return

    await query.answer()

    try:
        _, seconds_s, chat_id_s, target_id_s = query.data.split(":")
        seconds = int(seconds_s)
        chat_id = int(chat_id_s)
        target_id = int(target_id_s)
    except Exception:
        await query.answer("Invalid mute request.", show_alert=True)
        return

    admin = query.from_user

    if admin is None or not await can_manage_group_moderation(
        context.bot,
        chat_id,
        admin.id,
    ):
        await query.answer(
            "⛔ You don't have permission to manage personal mute.",
            show_alert=True,
        )
        return

    if not await _is_admin(context.bot, chat_id, admin.id):
        await query.answer(
            "Only group admins can use this.",
            show_alert=True,
        )
        return

    if _elisha_is_owner(target_id):
        return

    if not await _bot_can_delete(context.bot, chat_id):
        await query.answer(
            "I need Delete Messages permission.",
            show_alert=True,
        )
        return

    target_member = await _target_member(
        context.bot,
        chat_id,
        target_id,
    )

    if target_member is None:
        await query.edit_message_text(
            "🙂‍↔️ Target is no longer in the group."
        )
        return

    # Only the group creator is protected.
    # Other administrators can be personally muted.
    if target_member.status == "creator":
        return

    if target_member.status not in (
        "member",
        "restricted",
        "administrator",
    ):
        await query.edit_message_text(
            "🙂‍↔️ This user is not an active group member."
        )
        return

    await _save_mute(
        chat_id,
        target_id,
        admin.id,
        seconds,
    )

    target_name = target_member.user.first_name or "User"

    duration = (
        "Permanent"
        if seconds == 0
        else (
            f"{seconds // 86400}d"
            if seconds % 86400 == 0
            else (
                f"{seconds // 3600}h"
                if seconds % 3600 == 0
                else f"{seconds // 60}m"
            )
        )
    )

    if query.message is None:
        return

    await query.message.reply_text(
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\\n"
        "🤫 <b>𝙼𝚄𝚃𝙴𝙳</b> 🤫\\n"
        "✼ ✧ ₊\\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\\n"
        f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(target_name)}</a>\\n'
        f'🛡️ <b>Muted by:</b> <a href="tg://user?id={admin.id}">{html.escape(admin.full_name)}</a>\\n'
        f"<blockquote>⏱️ <b>Duration:</b> {duration}</blockquote>\\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
        parse_mode="HTML",
        _egui_key="group_personal_mute_notice",
    )

    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass


async def _queue_personal_mute_delete(message, context, chat, user) -> None:
    """Queue personal-mute deletions into the shared batch pipeline when available."""
    delete_queue = context.application.bot_data.get("group_delete_queue")
    if delete_queue is not None:
        try:
            delete_queue.put_nowait((chat.id, message.message_id, user.id))
            return
        except asyncio.QueueFull:
            # Preserve deletion under overload; direct delete is the safe fallback.
            pass
    await message.delete()


async def handle_personally_muted_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    user = message.from_user

    if user is None or user.is_bot:
        return

    # Bot owner is always protected.
    if user.id in OWNER_IDS:
        return

    key = (int(chat.id), int(user.id))
    cached = _PERSONAL_MUTE_CACHE.get(key) if _PERSONAL_MUTE_CACHE_READY else None

    # When the cache is warm, an absent key means no personal mute. This is a
    # pure-memory lookup and avoids opening SQLite/SQLAlchemy sessions per message.
    if _PERSONAL_MUTE_CACHE_READY and cached is None:
        return

    # An active cached mute is handled immediately without a database round trip.
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if cached is not None:
        cached_until = cached.get("mute_until")
        if cached_until is None or now_utc < cached_until:
            if cached.get("native_lock"):
                return
            try:
                await _queue_personal_mute_delete(message, context, chat, user)
            except Exception as exc:
                message_type = (
                    "sticker" if message.sticker else
                    "animation" if message.animation else
                    "photo" if message.photo else
                    "video" if message.video else
                    "voice" if message.voice else
                    "audio" if message.audio else
                    "document" if message.document else
                    "text" if message.text else
                    "other"
                )
                print(
                    f"⚠️ PERSONAL MUTE DELETE FAILED "
                    f"chat={chat.id} user={user.id} type={message_type} "
                    f"message_id={message.message_id} error={exc!r}",
                    flush=True,
                )
            return

    # Cache miss before startup preload, or a timed mute has expired: use the
    # original DB-backed expiry/permission-restoration path as a safe fallback.
    async with SessionLocal() as session:
        row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat.id, "user_id": user.id},
        )

        if row is None:
            _drop_personal_mute_cache_key(chat.id, user.id)
            return

        _cache_personal_mute_row(row)

        # Expire timed mute.
        if row.mute_until is not None:
            if datetime.now(timezone.utc).replace(tzinfo=None) >= row.mute_until:

                if row.admin_permissions:
                    restored = await _restore_saved_admin(
                        context.bot,
                        chat.id,
                        user.id,
                        row.admin_permissions,
                    )

                    if not restored:
                        print(
                            f"⚠️ Could not restore admin after mute expiry: "
                            f"chat={chat.id} user={user.id}",
                            flush=True,
                        )
                        return

                await session.delete(row)
                await session.commit()
                _drop_personal_mute_cache_key(chat.id, user.id)
                return

    # Native slash-command mutes are enforced by Telegram restrictions.
    # Active personal-mute and callback records retain their message-deletion path.
    if row.native_lock:
        return

    try:
        # Delete EVERY Telegram message type:
        # text, sticker, GIF/animation, photo, video, voice,
        # audio, document, contact, location, etc.
        await _queue_personal_mute_delete(message, context, chat, user)

    except Exception as exc:
        message_type = (
            "sticker" if message.sticker else
            "animation" if message.animation else
            "photo" if message.photo else
            "video" if message.video else
            "voice" if message.voice else
            "audio" if message.audio else
            "document" if message.document else
            "text" if message.text else
            "other"
        )

        print(
            f"⚠️ PERSONAL MUTE DELETE FAILED "
            f"chat={chat.id} user={user.id} "
            f"type={message_type} "
            f"message_id={message.message_id} "
            f"error={exc!r}",
            flush=True,
        )


async def handle_personal_unmute_precheck(update, context):
    """Route reply-based /unmute to personal mute only when a record exists."""
    from telegram.ext import ApplicationHandlerStop

    message = update.effective_message
    if message is None or message.chat.type not in ("group", "supergroup"):
        return

    actor_user = message.from_user
    actor_cid = message.sender_chat.id if message.sender_chat is not None else None
    if not await can_manage_group_moderation(
        context.bot,
        message.chat_id,
        actor_user.id if actor_user is not None else None,
        sender_chat_id=actor_cid,
    ):
        return

    replied = message.reply_to_message
    target = replied.from_user if (replied and not _is_topic_service_reply(replied)) else None
    if target is None:
        return

    try:
        async with SessionLocal() as session:
            row = await session.get(
                GroupPersonalMute,
                {
                    "chat_id": int(message.chat_id),
                    "user_id": int(target.id),
                },
            )
    except Exception:
        # On a database lookup failure, don't intercept the existing handler.
        return

    if row is None:
        # No personal-mute record: preserve existing /chup routing.
        return

    # Personal mute exists: let its own permission and restoration logic decide.
    await handle_personal_mute_command(update, context)
    raise ApplicationHandlerStop


from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import html
import re

from sqlalchemy import func, select
from app.models.user import User
from app.services.telethon_resolver import resolve_telegram_username

from sqlalchemy import text
from telegram import Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.group_mute_permission import can_manage_group_moderation
from app.handlers.personal_mute import _save_mute

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
MAX_WARNINGS = 5


def _is_topic_service_reply(reply) -> bool:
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


async def _safe_warning_reply(message, context, text, **kwargs):
    """Reply cleanly in General and Forum Topics; fall back safely if needed."""
    from telegram.error import BadRequest

    is_topic = bool(getattr(message, "is_topic_message", False))
    thread_id = getattr(message, "message_thread_id", None) if is_topic else None
    if thread_id is not None and int(thread_id) != 1:
        kwargs.setdefault("message_thread_id", int(thread_id))
    else:
        kwargs.pop("message_thread_id", None)

    try:
        await message.reply_text(text, **kwargs)
    except BadRequest as exc:
        low = str(exc).lower()
        if "message thread not found" in low:
            kw2 = dict(kwargs)
            kw2.pop("message_thread_id", None)
            await message.reply_text(text, **kw2)
            return
        if "message to be replied not found" not in low and "message to reply not found" not in low:
            raise
        await context.bot.send_message(
            chat_id=message.chat_id,
            text=text,
            **kwargs,
        )


async def _ensure_warning_table() -> None:
    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS group_warnings (
                    chat_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    warning_count INTEGER NOT NULL DEFAULT 0,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chat_id, user_id)
                )
                """
            )
        )
        await session.commit()


async def _get_target(message):
    """Resolve a moderation target from username, mention, or reply."""
    text_value = message.text or ""

    # Remove the command itself, including an optional @BotUsername suffix.
    # This prevents /unwarn@BotUsername from being mistaken for the target.
    text_value = re.sub(
        r"^/\w+(?:@[A-Za-z0-9_]{1,32})?(?=\s|$)",
        "",
        text_value,
        count=1,
    ).strip()

    # Explicit target username takes priority over reply targeting.
    match = re.search(r"@([A-Za-z0-9_]{1,32})", text_value)
    if match:
        username = match.group(1)

        try:
            target = await resolve_telegram_username(username)
        except Exception:
            target = None

        if target is not None and getattr(target, "id", None) is not None:
            return target

        async with SessionLocal() as session:
            result = await session.execute(
                select(User).where(
                    func.lower(User.username) == username.lower()
                )
            )
            users = result.scalars().all()

            if len(users) == 1 and getattr(users[0], "id", None) is not None:
                return users[0]

        return None

    # Clickable mention without a literal @username.
    for entity in (message.entities or []):
        if entity.type == "text_mention" and entity.user:
            return entity.user

    # Explicit numeric Telegram User ID (e.g., /warn 6995053048, /unwarn 6995053048, /warns 6995053048).
    id_match = re.search(r"(?<![A-Za-z0-9_])(\d{5,15})(?![A-Za-z0-9_])", text_value)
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

    # Reply targeting works with /unwarn and /unwarn@BotUsername.
    reply = message.reply_to_message
    if reply is not None and not _is_topic_service_reply(reply) and reply.from_user is not None:
        return reply.from_user

    return None


async def _check_permission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if message is None or chat is None:
        return False

    if chat.type not in ("group", "supergroup"):
        return False

    sender_chat = message.sender_chat
    user_id = user.id if user is not None else None

    # OWNER_BYPASS:
    # Bot owners can use /warn even when the owner themselves
    # is not a Telegram group administrator.
    #
    # IMPORTANT:
    # This bypasses the ACTOR permission check only.
    # Telegram permissions are still required from the BOT itself
    # when an actual mute/restrict action is performed.
    if user_id in OWNER_IDS:
        return True
    sender_chat_id = (
        sender_chat.id
        if sender_chat is not None
        else None
    )

    if not await can_manage_group_moderation(
        context.bot,
        chat.id,
        user_id,
        sender_chat_id=sender_chat_id,
    ):
        return False

    try:
        me = await context.bot.get_chat_member(
            chat_id=chat.id,
            user_id=context.bot.id,
        )
    except Exception:
        await message.reply_text(
            "🙂‍↔️ I couldn't verify my moderation permissions."
        )
        return False

    if me.status != "administrator" or not bool(me.can_restrict_members):
        await message.reply_text(
            "🙂‍↔️ I need <b>Ban Users</b> permission to manage warnings.",
            parse_mode="HTML",
        )
        return False

    return True


async def _get_warning_count(chat_id: int, user_id: int) -> int:
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT warning_count
                FROM group_warnings
                WHERE chat_id = :chat_id
                  AND user_id = :user_id
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
            },
        )
        row = result.first()
        return int(row[0]) if row else 0


async def _set_warning_count(
    chat_id: int,
    user_id: int,
    count: int,
) -> None:
    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO group_warnings
                    (chat_id, user_id, warning_count, updated_at)
                VALUES
                    (:chat_id, :user_id, :warning_count, CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id, user_id)
                DO UPDATE SET
                    warning_count = excluded.warning_count,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
                "warning_count": max(0, count),
            },
        )
        await session.commit()



def _get_group_warn_settings(chat_id: int) -> tuple[int, str, int]:
    """Read per-group (max_warnings, punishment, duration_seconds) from group_live_settings.json."""
    import json
    from pathlib import Path
    store_path = Path(__file__).resolve().parents[2] / "app" / "data" / "group_live_settings.json"
    try:
        if store_path.exists():
            data = json.loads(store_path.read_text(encoding="utf-8"))
            g = data.get(str(chat_id), {}) if isinstance(data, dict) else {}
            if isinstance(g, dict):
                limit = max(1, min(20, int(g.get("warn_limit", MAX_WARNINGS))))
                pun = g.get("warn_punishment")
                if pun not in ("off", "kick", "mute", "ban"):
                    pun = "mute"
                dur = max(0, int(g.get("warn_duration_seconds", 0)))
                return limit, pun, dur
    except Exception:
        pass
    return MAX_WARNINGS, "mute", 0




def _extract_warn_reason(message) -> str:
    # Extract optional reason from `/warn [target] [reason]` or `Elisha warn [target] [reason]`.
    import re as _re
    raw = (getattr(message, "text", None) or "").strip()
    rem = _re.sub(
        r"^\s*(?:/warn(?:@\w+)?|(?:elisha|elisa)\s+warn)\b",
        "",
        raw,
        count=1,
        flags=_re.IGNORECASE,
    ).strip()
    if not rem:
        return ""
    rep = getattr(message, "reply_to_message", None)
    if rep is not None and getattr(rep, "from_user", None):
        reason = rem
    else:
        parts = rem.split(maxsplit=1)
        reason = parts[1].strip() if len(parts) > 1 else ""
    reason = _re.sub(r"^(?:reason\s*[:\-]?|[-:|]+)\s*", "", reason, flags=_re.IGNORECASE).strip()
    return reason[:240]


async def handle_warn_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    actor = update.effective_user

    if message is None or chat is None:
        return

    await _ensure_warning_table()

    if not await _check_permission(update, context):
        return

    target = await _get_target(message)

    if target is None:
        await _safe_warning_reply(message, context, 
            "🙂‍↔️ Reply to the user's message and send <code>/warn</code>.",
            parse_mode="HTML",
        )
        return

    if target.id in OWNER_IDS:
        await _safe_warning_reply(message, context, 
            "🛡️ This user is protected from moderation."
        )
        return

    try:
        target_member = await context.bot.get_chat_member(
            chat_id=chat.id,
            user_id=target.id,
        )
    except Exception:
        target_member = None

    if target_member is None:
        await _safe_warning_reply(message, context, 
            "🙂‍↔️ I couldn't find that member in this group."
        )
        return

    if target_member.status in ("administrator", "creator"):
        await _safe_warning_reply(message, context, 
            "👑 Administrators and the group owner cannot be warned."
        )
        return

    max_warns, punishment, dur_seconds = _get_group_warn_settings(chat.id)
    current = await _get_warning_count(chat.id, target.id)

    if current >= max_warns:
        await _safe_warning_reply(message, context, 
            f"⚠️ This user already has {max_warns}/{max_warns} warnings."
        )
        return

    new_count = current + 1
    await _set_warning_count(chat.id, target.id, new_count)
    warn_reason = _extract_warn_reason(message)
    reason_block = f"<blockquote>💬 <b>Reason:</b> {html.escape(warn_reason)}</blockquote>\n" if warn_reason else ""

    name = html.escape(
        target.first_name
        or target.username
        or "User"
    )

    if new_count >= max_warns:
        status_line = "⚠️ Status: <b>max warnings reached</b>"
        if punishment == "mute":
            await _save_mute(
                chat.id,
                target.id,
                actor.id if actor is not None else None,
                dur_seconds,
                mute_reason=warn_reason or "Max warnings reached",
            )
            status_line = (
                f"🔇 Status: <b>muted ({dur_seconds}s)</b>"
                if dur_seconds > 0
                else "🔇 Status: <b>personally muted</b>"
            )
        elif punishment == "kick":
            try:
                await context.bot.ban_chat_member(chat_id=chat.id, user_id=target.id)
                await context.bot.unban_chat_member(chat_id=chat.id, user_id=target.id, only_if_banned=True)
                status_line = "❗ Status: <b>kicked from group</b>"
            except Exception as exc:
                status_line = f"⚠️ Kick failed: {html.escape(str(exc)[:60])}"
        elif punishment == "ban":
            try:
                await context.bot.ban_chat_member(chat_id=chat.id, user_id=target.id)
                status_line = "🚫 Status: <b>banned from group</b>"
            except Exception as exc:
                status_line = f"⚠️ Ban failed: {html.escape(str(exc)[:60])}"
        elif punishment == "off":
            status_line = "ℹ️ Status: <b>punishment OFF (warning only)</b>"

        await _safe_warning_reply(message, context, 
            "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
            "⚠️ <b>WARNING ISSUED</b> ⚠️\n"
            "✼ ✧ ₊\n"
            "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
            f'👤 User: <a href="tg://user?id={target.id}">{name}</a>\n'
            f"⚠️ Warnings: <b>{new_count}/{max_warns}</b>\n"
            f"{status_line}\n"
            f"{reason_block}"
            "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
            parse_mode="HTML",
        )
        return

    await _safe_warning_reply(message, context, 
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "⚠️ <b>WARNING ISSUED</b> ⚠️\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target.id}">{name}</a>\n'
        f"⚠️ Warnings: <b>{new_count}/{max_warns}</b>\n"
        f"{reason_block}"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
        parse_mode="HTML",
    )


async def handle_unwarn_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    await _ensure_warning_table()

    if not await _check_permission(update, context):
        return

    target = await _get_target(message)

    if target is None:
        await message.reply_text(
            "🙂‍↔️ Reply to the user's message and send <code>/unwarn</code>.",
            parse_mode="HTML",
        )
        return

    current = await _get_warning_count(chat.id, target.id)

    if current <= 0:
        await message.reply_text(f'✨ <a href="tg://user?id={target.id}">{html.escape(target.first_name or "User")}</a> has no warnings.')
        return

    # Clear every warning for this user in this group.
    await _set_warning_count(chat.id, target.id, 0)

    name = html.escape(
        target.first_name
        or target.username
        or "User"
    )

    await message.reply_text(
        "══════════════════════\n"
        "♡ 🌸 <b>WARNS CLEARED</b> 🌸 ♡\n"
        "｡ ✿ ｡ ✿ ｡ ✿ ｡\n"
        "══════════════════════\n\n"
        f'👤 User: <a href="tg://user?id={target.id}">{name}</a>\n'
        f"🛡 Cleared by: {html.escape(update.effective_user.full_name if update.effective_user else 'Admin')}\n"
        "⚠️ Warnings: <b>0/5</b>\n"
        "✨ Fresh start!\n\n"
        "══════════════════════",
        parse_mode="HTML",
    )


async def handle_warns_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    await _ensure_warning_table()

    target = await _get_target(message)

    if target is None:
        await message.reply_text(
            "🙂‍↔️ Reply to the user's message and send <code>/warns</code>.",
            parse_mode="HTML",
        )
        return

    count = await _get_warning_count(chat.id, target.id)

    name = html.escape(
        target.first_name
        or target.username
        or "User"
    )

    await message.reply_text(
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "📋 <b>WARNING STATUS</b> 📋\n"
        "✼ ✧ ₊\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        f'👤 User: <a href="tg://user?id={target.id}">{name}</a>\n'
        f"⚠️ Warnings: <b>{count}/{MAX_WARNINGS}</b>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
        parse_mode="HTML",
    )

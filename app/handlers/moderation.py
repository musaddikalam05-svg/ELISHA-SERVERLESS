from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from sqlalchemy import or_
import html
import re

from sqlalchemy import func, select
from telegram import MessageEntity, Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.group_mute_permission import can_manage_group_moderation
from app.models.user import User
from app.services.telethon_resolver import resolve_telegram_username

OWNER_ID = 8949872235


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


async def _is_admin(bot, chat_id: int, user_id: int) -> bool:
    if _elisha_is_owner(user_id):
        return True

    member = await bot.get_chat_member(
        chat_id=chat_id,
        user_id=user_id,
    )
    return member.status in ("administrator", "creator")


async def _target_member(bot, chat_id: int, target_id: int):
    """
    Fetch the LIVE Telegram member for exactly target_id.

    Owner status is determined only by Telegram's current member status.
    """
    try:
        member = await bot.get_chat_member(
            chat_id=chat_id,
            user_id=target_id,
        )
    except Exception:
        return None

    # Never accept a mismatched Telegram user object.
    if getattr(getattr(member, "user", None), "id", None) != target_id:
        return None

    return member


async def _bot_can_restrict(bot, chat_id: int) -> bool:
    me = await bot.get_chat_member(
        chat_id=chat_id,
        user_id=bot.id,
    )

    return (
        me.status == "administrator"
        and bool(me.can_restrict_members)
    )


async def _resolve_username(session, username: str):
    username = username.lstrip("@").strip().lower()

    conditions = []

    if hasattr(User, "username"):
        conditions.append(
            func.lower(User.username) == username
        )

    if hasattr(User, "first_name"):
        conditions.append(
            func.lower(User.first_name) == username
        )

    if not conditions:
        return None

    result = await session.execute(
        select(User).where(or_(*conditions))
    )

    users = result.scalars().all()

    if len(users) == 1:
        return users[0]

    return None


async def _resolve_target(message, session):
    # 1. Reply target (ignore implicit Forum Topic service messages).
    if (
        message.reply_to_message
        and not _is_topic_service_reply(message.reply_to_message)
        and message.reply_to_message.from_user
    ):
        return message.reply_to_message.from_user

    text = message.text or ""
    # Strip /ban@BotUsername suffix before looking for a separate target mention.
    target_text = re.sub(
        r"^\s*/(?:ban|unban|kick)@[A-Za-z0-9_]+",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    )

    # 1b. Explicit numeric Telegram User ID (e.g., /ban 6995053048, /unban 6995053048, /kick 6995053048).
    cmd_stripped = re.sub(
        r"^\s*(?:(?:Elisha\s+)|/)(?:ban|unban|kick)(?:@[A-Za-z0-9_]+)?\b",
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

    # 2. Telegram TEXT_MENTION.
    for entity in (message.entities or []):
        if (
            entity.type == MessageEntity.TEXT_MENTION
            and entity.user
        ):
            return entity.user

    # 3. Telegram @username mention.
    for entity in (message.entities or []):
        if entity.type == MessageEntity.MENTION:
            username = text[
                entity.offset:
                entity.offset + entity.length
            ].lstrip("@")

            # First try Telegram/Telethon.
            target = await resolve_telegram_username(username)
            if target:
                return target

            # Existing DB fallback.
            target = await _resolve_username(
                session,
                username,
            )
            if target:
                return target

    # 4. Plain @username.
    match = re.search(
        r"@([A-Za-z0-9_]{1,32})",
        target_text,
    )

    if match:
        username = match.group(1)

        # First try Telegram/Telethon.
        target = await resolve_telegram_username(username)
        if target:
            return target

        # Existing DB fallback.
        target = await _resolve_username(
            session,
            username,
        )
        if target:
            return target

    # 5. "Elisha ban Ziya"
    #    Username/name lookup without reply.
    match = re.fullmatch(
        r"\s*Elisha\s+"
        r"(?:ban|unban|kick)\s+"
        r"([A-Za-z0-9_.-]+)\s*",
        text,
        re.IGNORECASE,
    )

    if match:
        username = match.group(1)

        # First try Telegram/Telethon.
        target = await resolve_telegram_username(username)
        if target:
            return target

        # Existing DB fallback.
        return await _resolve_username(
            session,
            username,
        )

    return None


def _target_name(target) -> str:
    return (
        getattr(target, "first_name", None)
        or getattr(target, "username", None)
        or "User"
    )



def _extract_ban_reason(message) -> str:
    text = (message.text or "").strip()

    remainder = re.sub(
        r"^\s*(?:/(?:ban|kick)(?:@\w+)?|Elisha\s+(?:ban|kick))\b",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    ).strip()

    if not remainder:
        return ""

    if message.reply_to_message and message.reply_to_message.from_user:
        return remainder

    parts = remainder.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


async def handle_elisha_moderation_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    text = (message.text or "").strip()

    match = re.match(
        r"^\s*(?:(?:Elisha\s+)|/)(ban|unban|kick)\b",
        text,
        re.IGNORECASE,
    )

    if not match:
        return

    action = match.group(1).lower()

    user = message.from_user
    sender_chat = message.sender_chat

    actor_id = user.id if user is not None else None
    sender_chat_id = sender_chat.id if sender_chat is not None else None

    if not await can_manage_group_moderation(
        context.bot,
        chat.id,
        actor_id,
        sender_chat_id=sender_chat_id,
    ):
        return

    if not await _bot_can_restrict(
        context.bot,
        chat.id,
    ):
        await _reply_in_topic(message, 
            "🙂‍↔️ I need <b>Ban Users</b> permission to use "
            "this moderation command.",
            parse_mode="HTML",
            _egui_key="group_buk_permission",
        )
        return

    async with SessionLocal() as session:
        target = await _resolve_target(
            message,
            session,
        )

        if target is None:
            await _reply_in_topic(message, 
                "⚠️ <b>Target user not found.</b>\n"
                "Please verify the username or user ID and try again.",
                parse_mode="HTML",
                _egui_key="group_buk_target_missing",
            )
            return

        target_id = target.id
        target_name = _target_name(target)

        # Bot owner protected.
        if _elisha_is_owner(target_id):
            return

        try:
            target_member = await _target_member(
                context.bot,
                chat.id,
                target_id,
            )
        except Exception:
            target_member = None

        if target_member is None:
            await _reply_in_topic(message, 
                "🙂‍↔️ I couldn't find that member in this group.",
                _egui_key="group_buk_member_missing",
            )
            return

        print(
            "🔎 MODERATION TARGET:",
            f"chat_id={chat.id}",
            f"target_id={target_id}",
            f"target_name={target_name!r}",
            f"telegram_status={target_member.status!r}",
            f"action={action!r}",
        )

        # Group owner protected.
        if target_member.status == "creator":
            return

        if action == "unban":
            try:
                await context.bot.unban_chat_member(
                    chat_id=chat.id,
                    user_id=target_id,
                    only_if_banned=True,
                )

                await _reply_in_topic(message, 
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                    "🔓 <b>𝚄𝙽𝙱𝙰𝙽𝙽𝙴𝙳</b> 🔓\n"
                    "✼ ✧ ₊\n"
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                    f'👤 User: <a href="tg://user?id={target_id}">'
                    f'{html.escape(target_name)}</a>\n'
                    "<blockquote>✅ <b>Status:</b> can chat again</blockquote>\n"
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
                    parse_mode="HTML",
                    _egui_key="group_unban_success",
                )
                # ELISHA_MOD_CMD_DM_WHO_V81
                if actor_id:
                    try:
                        from app.handlers.ban_words import _send_owner_mod_who_dm
                        await _send_owner_mod_who_dm(
                            context.bot,
                            chat_id=chat.id,
                            group_title=str(chat.title or chat.id),
                            action_label="🔓 Unbanned by an admin",
                            target_id=target_id,
                            target_name=target_name,
                            admin_id=actor_id,
                            source_label="/unban command",
                            thread_id=getattr(message, "message_thread_id", None),
                        )
                    except Exception:
                        pass

            except Exception as exc:
                print(
                    f"⚠️ Unban failed in {chat.id} "
                    f"for {target_id}: {exc}"
                )
                await _reply_in_topic(message, 
                    "🙂‍↔️ Unable to unban this user.",
                    _egui_key="group_unban_failure",
                )

            return

        # Do not silently target another administrator.
        # Telegram will reject it if the bot lacks hierarchy,
        # but this gives a clean response.
        if target_member.status == "administrator":
            await _reply_in_topic(message, 
                "🛡️ This user is an administrator.\n"
                "🙂‍↔️ I can't moderate another admin.",
                _egui_key="group_buk_admin_protected",
            )
            return

        # ELISHA_BAN_NO_ALREADY_V88_2: Never show "Already Banned / Not recorded" — always ban & show normal Banned card!
        if action == "kick":
            if target_member.status in ("left", "kicked"):
                await _reply_in_topic(message, 
                    "ℹ️ This user is not currently in this group.",
                    _egui_key="group_buk_member_left",
                )
                return
            if target_member.status not in ("member", "restricted"):
                await _reply_in_topic(message, 
                    "🙂‍↔️ This user cannot be moderated.",
                    _egui_key="group_buk_invalid_target",
                )
                return
        elif target_member.status not in ("member", "restricted", "kicked", "left"):
            await _reply_in_topic(message, 
                "🙂‍↔️ This user cannot be moderated.",
                _egui_key="group_buk_invalid_target",
            )
            return

        try:
            if action == "ban":
                await context.bot.ban_chat_member(
                    chat_id=chat.id,
                    user_id=target_id,
                )

                actor_name = (
                    user.full_name if user is not None
                    else sender_chat.title if sender_chat is not None
                    else "Unknown admin"
                )

                reason = _extract_ban_reason(message)

                notice = (
                    "══════════════════════\n"
                    "☾ 🔨 <b>𝗕𝗔𝗡𝗡𝗘𝗗</b> 🔨 ☾\n"
                    "˚ ✧ ˚ ✧ ˚ ✧ ˚\n"
                    "══════════════════════\n\n"
                    f'👤 User: <a href="tg://user?id={target_id}">'
                    f'{html.escape(target_name)}</a>\n'
                    f'🛡 Banned by: {html.escape(actor_name)}'
                )

                if reason:
                    notice += "\n📝 Reason: " + html.escape(reason)

                notice += "\n\n══════════════════════"

                await _reply_in_topic(message, 
                    notice,
                    parse_mode="HTML",
                    _egui_key="group_ban_success",
                )
                if actor_id:
                    try:
                        from app.handlers.ban_words import _send_owner_mod_who_dm
                        await _send_owner_mod_who_dm(
                            context.bot,
                            chat_id=chat.id,
                            group_title=str(chat.title or chat.id),
                            action_label="🚫 Banned by an admin",
                            target_id=target_id,
                            target_name=target_name,
                            admin_id=actor_id,
                            source_label="/ban command",
                            thread_id=getattr(message, "message_thread_id", None),
                        )
                    except Exception:
                        pass

            elif action == "kick":
                # Kick = ban + immediately unban.
                # This removes the user but allows them to
                # join again later.
                await context.bot.ban_chat_member(
                    chat_id=chat.id,
                    user_id=target_id,
                )

                await context.bot.unban_chat_member(
                    chat_id=chat.id,
                    user_id=target_id,
                    only_if_banned=True,
                )

                await _reply_in_topic(message, 
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                    "👢 <b>KICKED</b> 👢\n"
                    "✼ ✧ ₊\n"
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                    f'👤 User: <a href="tg://user?id={target_id}">'
                    f'{html.escape(target_name)}</a>\n'
                    "🛡️ Status: <b>removed from group</b>\n"
                    "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬",
                    parse_mode="HTML",
                    _egui_key="group_kick_success",
                )
                if actor_id:
                    try:
                        from app.handlers.ban_words import _send_owner_mod_who_dm
                        await _send_owner_mod_who_dm(
                            context.bot,
                            chat_id=chat.id,
                            group_title=str(chat.title or chat.id),
                            action_label="👢 Kicked by an admin",
                            target_id=target_id,
                            target_name=target_name,
                            admin_id=actor_id,
                            source_label="/kick command",
                            thread_id=getattr(message, "message_thread_id", None),
                        )
                    except Exception:
                        pass

        except Exception as exc:
            print(
                f"⚠️ {action} failed in {chat.id} "
                f"for {target_id}: {exc}"
            )

            await _reply_in_topic(message, 
                f"🙂‍↔️ Unable to {action} this user.\n"
                "Please check my admin permissions.",
                _egui_key="group_buk_action_failure",
            )

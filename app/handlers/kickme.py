"""ELISHA — /kickme command handler (Clean Single Command · Members + Elisha/Telethon Admins + Strict Silent Fallback)."""
from __future__ import annotations

import html
import logging
import os

from telegram import Update
from telegram.constants import ChatMemberStatus
from telegram.error import TelegramError
from telegram.ext import ApplicationHandlerStop, CommandHandler, ContextTypes, filters

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

logger = logging.getLogger(__name__)
OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))


async def _bot_kick(bot, chat_id: int, uid: int) -> bool:
    try:
        await bot.ban_chat_member(chat_id=chat_id, user_id=uid)
        await bot.unban_chat_member(chat_id=chat_id, user_id=uid, only_if_banned=True)
        return True
    except TelegramError:
        return False


async def _demote_and_kick_via_bot(bot, chat_id: int, uid: int) -> bool:
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=uid,
            is_anonymous=False,
            can_manage_chat=False,
            can_delete_messages=False,
            can_manage_video_chats=False,
            can_restrict_members=False,
            can_promote_members=False,
            can_change_info=False,
            can_invite_users=False,
            can_pin_messages=False,
            can_manage_topics=False,
        )
    except TelegramError:
        return False
    return await _bot_kick(bot, chat_id, uid)


async def _demote_and_kick_via_telethon(bot, chat_id: int, uid: int) -> bool:
    try:
        from app.services.telethon_resolver import _get_client
        from telethon.tl.functions.channels import EditAdminRequest
        from telethon.tl.types import ChatAdminRights

        client = _get_client()
        if client is None:
            return False
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            return False

        me = await client.get_me()
        if me is not None and int(me.id) == uid:
            return False

        chat_entity = await client.get_input_entity(chat_id)
        user_entity = await client.get_input_entity(uid)

        await client(
            EditAdminRequest(
                channel=chat_entity,
                user_id=user_entity,
                admin_rights=ChatAdminRights(),
                rank="",
            )
        )

        if await _bot_kick(bot, chat_id, uid):
            return True

        await client.kick_participant(chat_entity, user_entity)
        return True
    except Exception as exc:
        logger.debug("kickme telethon demote/kick skipped chat=%s user=%s: %s", chat_id, uid, exc)
        return False


async def kickme_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if msg is None or chat is None:
        return

    # 1. Group / Supergroup ONLY — silent in private DM
    if chat.type not in ("group", "supergroup"):
        return

    # 2. Anonymous admin / linked channel / bot -> 100% silent
    if msg.sender_chat is not None or user is None or user.is_bot:
        return

    uid = int(user.id)

    # 3. Bot Owner -> 100% silent
    if _elisha_is_owner(uid):
        return

    # 4. Inspect member status
    try:
        member = await context.bot.get_chat_member(chat_id=chat.id, user_id=uid)
    except TelegramError as exc:
        logger.warning("kickme get_chat_member failed chat=%s user=%s: %s", chat.id, uid, exc)
        return

    # Group Creator -> 100% silent
    if member.status == ChatMemberStatus.OWNER:
        return

    kicked = False
    if member.status == ChatMemberStatus.ADMINISTRATOR:
        if getattr(member, "can_be_edited", False):
            kicked = await _demote_and_kick_via_bot(context.bot, chat.id, uid)
        if not kicked:
            kicked = await _demote_and_kick_via_telethon(context.bot, chat.id, uid)
    else:
        kicked = await _bot_kick(context.bot, chat.id, uid)

    # Strict rule: if kick was not possible, send NO message at all
    if not kicked:
        return

    mention = f'<a href="tg://user?id={uid}">{html.escape(user.first_name or "Member")}</a>'
    kick_text = (
        f"👢 {mention} used <code>/kickme</code> and has been kicked from the group.\n"
        "<i>(You were unbanned right after kick, so you can rejoin anytime.)</i>"
    )
    try:
        await msg.reply_text(kick_text, parse_mode="HTML")
    except TelegramError:
        send_kw = {
            "chat_id": chat.id,
            "text": kick_text,
            "parse_mode": "HTML",
        }
        tid = getattr(msg, "message_thread_id", None)
        if tid is not None and bool(getattr(msg, "is_topic_message", False)) and int(tid) > 1:
            send_kw["message_thread_id"] = int(tid)
        try:
            await context.bot.send_message(**send_kw)
        except TelegramError:
            pass

    raise ApplicationHandlerStop


def register_kickme_handlers(application) -> None:
    application.add_handler(
        CommandHandler(
            "kickme",
            kickme_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-120,
    )

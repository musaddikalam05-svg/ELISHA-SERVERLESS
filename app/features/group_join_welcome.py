from __future__ import annotations

import html
import logging
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatMemberStatus, ChatType, ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import Application, ChatMemberHandler, ContextTypes

logger = logging.getLogger("elisha.group_join_welcome")

MINIAPP_URL = "https://app.elishaacademy.dpdns.org"
_RECENT_WELCOMES: dict[int, float] = {}


def _user_mention_html(user: Any) -> str:
    if not user:
        return "the Group Owner"
    uid = int(user.id)
    name = html.escape((getattr(user, "full_name", None) or getattr(user, "first_name", None) or "Group Owner").strip())
    return f'<a href="tg://user?id={uid}">{name}</a>'


async def _find_group_creator(bot: Any, chat_id: int) -> Any | None:
    try:
        admins = await bot.get_chat_administrators(chat_id)
        for member in admins:
            if member.status == ChatMemberStatus.CREATOR and member.user and not member.user.is_bot:
                return member.user
    except Exception:
        pass
    return None


async def on_bot_added_to_group(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cmu = update.my_chat_member
    if not cmu:
        return

    chat = cmu.chat
    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return

    old_st = cmu.old_chat_member.status
    new_st = cmu.new_chat_member.status

    # Trigger only when Elisha transitions from outside -> inside the group
    was_outside = old_st in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED)
    is_now_inside = new_st in (ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR)
    if not (was_outside and is_now_inside):
        return

    # Deduplicate rapid Telegram member/admin double events (30s window)
    now_ts = time.time()
    last_ts = _RECENT_WELCOMES.get(chat.id, 0.0)
    if now_ts - last_ts < 30.0:
        return
    _RECENT_WELCOMES[chat.id] = now_ts

    group_title = html.escape((chat.title or "this community").strip())
    adder = cmu.from_user
    creator = await _find_group_creator(context.bot, chat.id)
    owner_user = creator or (adder if (adder and not adder.is_bot) else None)
    owner_mention = _user_mention_html(owner_user)

    bot_username = getattr(context.bot, "username", None) or "ELISHA_M_Ai"

    # 1. Public Group Welcome Message (Professional English)
    group_text = (
        f"✨ <b>Hello, {group_title}!</b>\n\n"
        f"Thank you for welcoming <b>Elisha</b> to your community. "
        f"A special thank you to {owner_mention} for having me on board!\n\n"
        f"<b>What I can do for this group:</b>\n"
        f"• <b>Smart Moderation</b> — Clean group management, anti-spam &amp; quiet controls\n"
        f"• <b>Elisha AI</b> — Natural, intelligent conversations &amp; instant doubt support\n"
        f"• <b>Quizzes &amp; Study Tools</b> — Automated polls, daily practice &amp; leaderboards\n"
        f"• <b>Topic &amp; Utility Suite</b> — Fast topic cleanup, announcements &amp; Mini App access\n\n"
        f"<blockquote>Tip: Promote me to <b>Admin</b> to unlock full moderation, pinning, and automated tools.</blockquote>\n\n"
        f"— <i>Elisha</i> ✨"
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✨ Start Elisha in DM", url=f"https://t.me/{bot_username}?start=welcome"),
                InlineKeyboardButton("📱 Open Elisha App", url=MINIAPP_URL),
            ]
        ]
    )

    try:
        await context.bot.send_message(
            chat_id=chat.id,
            text=group_text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except TelegramError:
        logger.exception("Failed sending group welcome message to chat %s", chat.id)

    # 2. Extra Personal Welcome DM to Group Owner (if reachable)
    if owner_user and not owner_user.is_bot:
        owner_name = html.escape((owner_user.first_name or "there").strip())
        owner_dm = (
            f"👑 <b>Welcome, {owner_name}!</b>\n\n"
            f"Thank you for adding <b>Elisha</b> to <b>{group_title}</b>. "
            f"I'm ready to help you keep your community active, organized, and engaging.\n\n"
            f"<b>Quick Setup for Group Owners:</b>\n"
            f"• Grant <b>Admin permissions</b> (delete messages, pin, restrict) for full automation\n"
            f"• Use <code>/help</code> inside the group to explore available commands\n"
            f"• Configure AI chat, moderation, and scheduled quizzes directly from your group tools\n\n"
            f"<blockquote>If you ever need assistance or want to explore more features, feel free to message me right here.</blockquote>\n\n"
            f"— <i>Elisha</i> ✨"
        )
        try:
            await context.bot.send_message(
                chat_id=int(owner_user.id),
                text=owner_dm,
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("📱 Open Elisha App", url=MINIAPP_URL)]]
                ),
                disable_web_page_preview=True,
            )
        except Forbidden:
            # Group owner hasn't started the bot in DM yet — skip quietly
            pass
        except Exception:
            logger.exception("Failed sending owner welcome DM to %s", owner_user.id)


def register_group_join_welcome(application: Application) -> None:
    application.add_handler(
        ChatMemberHandler(on_bot_added_to_group, ChatMemberHandler.MY_CHAT_MEMBER),
        group=-20,
    )
    logger.info("ELISHA Group Join Welcome handler registered.")

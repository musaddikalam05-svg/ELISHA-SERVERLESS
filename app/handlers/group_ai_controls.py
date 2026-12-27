from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import logging
from math import ceil

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.models.group import Group
from app.services.group_ai_settings import (
    get_group_ai_modes,
    is_group_ai_enabled,
    set_group_ai_enabled,
    toggle_group_ai_mode,
)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

_GROUPAI_PAGE_SIZE = 10
_GROUPAI_CACHE = None
_GROUPAI_REFRESH_LOCK = asyncio.Lock()
_GROUPAI_REFRESH_CONCURRENCY = 5


def _owner_only(update: Update) -> bool:
    user = update.effective_user
    return user is not None and _elisha_is_owner(user.id)


async def ai_on_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_only(update):
        return
    chat = update.effective_chat
    if chat is None or chat.type not in ("group", "supergroup"):
        return
    set_group_ai_enabled(chat.id, True)
    await update.effective_message.reply_text("Group AI is ON ✅")


async def ai_off_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_only(update):
        return
    chat = update.effective_chat
    if chat is None or chat.type not in ("group", "supergroup"):
        return
    set_group_ai_enabled(chat.id, False)
    await update.effective_message.reply_text('🔕 Group AI has been disabled.')


async def ai_status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_only(update):
        return
    chat = update.effective_chat
    if chat is None or chat.type not in ("group", "supergroup"):
        return
    modes = get_group_ai_modes(chat.id)
    active = next(
        (m for m in ("ultraflirtmode", "flirtmode", "roastmode", "groupchatty") if modes.get(m)),
        "neutral",
    )
    status = "ON ✅" if modes.get("text") else "OFF 🔕"
    await update.effective_message.reply_text(
        f"Group AI status: {status}\nActive Personality: {active.upper()}"
    )


async def _groupai_saved_groups(bot, force_refresh=False):
    global _GROUPAI_CACHE
    logger = logging.getLogger(__name__)

    if _GROUPAI_CACHE is not None and not force_refresh:
        return list(_GROUPAI_CACHE)

    async with _GROUPAI_REFRESH_LOCK:
        if _GROUPAI_CACHE is not None and not force_refresh:
            return list(_GROUPAI_CACHE)

        async with SessionLocal() as session:
            result = await session.execute(
                select(Group)
                .where(Group.chat_type.in_(("group", "supergroup")))
                .order_by(Group.title.asc())
            )
            saved_groups = [
                (int(group.id), group.title or str(group.id))
                for group in result.scalars().all()
            ]

        if not saved_groups:
            _GROUPAI_CACHE = []
            return []

        try:
            bot_id = (await bot.get_me()).id
        except Exception:
            logger.exception("Group AI refresh: get_me failed")
            return list(_GROUPAI_CACHE or [])

        semaphore = asyncio.Semaphore(_GROUPAI_REFRESH_CONCURRENCY)

        async def check_one(group_id, title):
            async with semaphore:
                try:
                    member = await bot.get_chat_member(group_id, bot_id)
                    status = getattr(member, "status", "")
                    present = status in ("creator", "administrator", "member") or (
                        status == "restricted" and getattr(member, "is_member", False)
                    )
                    return group_id, title, present, False
                except Exception:
                    return group_id, title, False, True

        results = await asyncio.gather(*(check_one(gid, title) for gid, title in saved_groups))
        if results and all(item[3] for item in results):
            return list(_GROUPAI_CACHE or [])

        _GROUPAI_CACHE = [
            (gid, title) for gid, title, present, failed in results if present and not failed
        ]
        return list(_GROUPAI_CACHE)


def _groupai_groups_keyboard(groups, page):
    total_pages = max(1, ceil(len(groups) / _GROUPAI_PAGE_SIZE))
    start = page * _GROUPAI_PAGE_SIZE
    visible = groups[start : start + _GROUPAI_PAGE_SIZE]

    rows = [
        [InlineKeyboardButton(title[:55], callback_data=f"groupai:select:{gid}")]
        for gid, title in visible
    ]

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Previous", callback_data=f"groupai:page:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"groupai:page:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([InlineKeyboardButton("🔄 Refresh", callback_data=f"groupai:refresh:{page}")])
    return InlineKeyboardMarkup(rows), total_pages


async def _groupai_show_groups(query, page=0, refresh=False):
    groups = await _groupai_saved_groups(query.get_bot(), force_refresh=refresh)
    total_pages = max(1, ceil(len(groups) / _GROUPAI_PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))
    keyboard, total_pages = _groupai_groups_keyboard(groups, page)
    text = (
        "🎛 ELISHA — Group AI Controls\n\n"
        "Select a group to manage Text AI, 4 Personalities & Jump-In.\n"
        f"Groups found: {len(groups)}\n"
        f"Page: {page + 1}/{total_pages}"
    )
    try:
        await query.edit_message_text(text, reply_markup=keyboard)
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def _groupai_show_settings(query, group_id):
    groups = _GROUPAI_CACHE or []
    title = next((name for gid, name in groups if gid == group_id), str(group_id))
    modes = get_group_ai_modes(group_id)
    dot = lambda k: "🟢" if modes.get(k) else "⚪"
    active_style = next(
        (
            name
            for key, name in (
                ("ultraflirtmode", "💘 UltraFlirt"),
                ("flirtmode", "😘 Flirt"),
                ("roastmode", "🔥 Roast"),
                ("groupchatty", "🗣 GroupChatty"),
            )
            if modes.get(key)
        ),
        "🙂 Neutral",
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"💬 Text AI: {'🟢 ON' if modes.get('text') else '🔴 OFF'}",
                callback_data=f"groupai:toggle:{group_id}:text",
            )
        ],
        [
            InlineKeyboardButton(f"{dot('groupchatty')} GroupChatty", callback_data=f"groupai:toggle:{group_id}:groupchatty"),
            InlineKeyboardButton(f"{dot('roastmode')} RoastMode", callback_data=f"groupai:toggle:{group_id}:roastmode"),
        ],
        [
            InlineKeyboardButton(f"{dot('flirtmode')} FlirtMode", callback_data=f"groupai:toggle:{group_id}:flirtmode"),
            InlineKeyboardButton(f"{dot('ultraflirtmode')} UltraFlirt", callback_data=f"groupai:toggle:{group_id}:ultraflirtmode"),
        ],
        [
            InlineKeyboardButton(f"{dot('jumpin')} Jump-In", callback_data=f"groupai:toggle:{group_id}:jumpin"),
            InlineKeyboardButton(f"{dot('jumpinnudge')} Nudge", callback_data=f"groupai:toggle:{group_id}:jumpinnudge"),
        ],
        [
            InlineKeyboardButton(f"{dot('jumpin_nudge')} Jump-In Nudge ×2", callback_data=f"groupai:toggle:{group_id}:jumpin_nudge"),
        ],
        [
            InlineKeyboardButton("⬅️ Back to groups", callback_data="groupai:page:0"),
        ],
    ])

    text = (
        f"🎛 Group AI & Personality Controls\n\n"
        f"Group: {title}\n"
        f"ID: {group_id}\n"
        f"Text AI: {'🟢 ON' if modes.get('text') else '🔴 OFF'}\n"
        f"Active Personality: {active_style}\n\n"
        "Tap any personality (only 1 active at a time) or Jump-In trigger:"
    )
    try:
        await query.edit_message_text(text, reply_markup=keyboard)
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def group_ai_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_only(update):
        return
    message = update.effective_message
    if message is None or update.effective_chat.type != "private":
        return
    groups = await _groupai_saved_groups(context.bot)
    keyboard, total_pages = _groupai_groups_keyboard(groups, 0)
    await message.reply_text(
        "🎛 ELISHA — Group AI Controls\n\n"
        "Select a group to manage Text AI, 4 Personalities & Jump-In.\n"
        f"Groups found: {len(groups)}\n"
        f"Page: 1/{total_pages}",
        reply_markup=keyboard,
    )


async def group_ai_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    user = update.effective_user
    if user is None or (not _elisha_is_owner(user.id)):
        return
    if update.effective_chat is None or update.effective_chat.type != "private":
        await query.answer("Use this panel in the bot's private chat.", show_alert=True)
        return

    await query.answer()
    data = query.data or ""
    valid_modes = {
        "groupchatty",
        "roastmode",
        "flirtmode",
        "ultraflirtmode",
        "jumpin",
        "jumpinnudge",
        "jumpin_nudge",
    }

    try:
        parts = data.split(":")
        if len(parts) == 3 and parts[1] == "page":
            await _groupai_show_groups(query, int(parts[2]))
            return
        if len(parts) == 3 and parts[1] == "refresh":
            await _groupai_show_groups(query, int(parts[2]), refresh=True)
            return
        if len(parts) == 3 and parts[1] == "select":
            await _groupai_show_settings(query, int(parts[2]))
            return
        if len(parts) == 4 and parts[1] == "toggle":
            group_id = int(parts[2])
            action = parts[3]
            if action == "text":
                set_group_ai_enabled(group_id, not is_group_ai_enabled(group_id))
            elif action in valid_modes:
                toggle_group_ai_mode(group_id, action)
            elif action == "both_on":
                set_group_ai_enabled(group_id, True)
            elif action == "both_off":
                set_group_ai_enabled(group_id, False)
            else:
                await query.answer("Unknown setting.", show_alert=True)
                return
            await _groupai_show_settings(query, group_id)
            return
        await query.answer("Invalid panel action.", show_alert=True)
    except Exception:
        logging.getLogger(__name__).exception("Group AI panel callback failed")
        await query.answer("Could not update settings. Check bot logs.", show_alert=True)


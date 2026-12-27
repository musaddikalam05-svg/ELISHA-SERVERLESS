"""Owner-only DM dashboard for inspecting moderation across approved groups.

This first phase is intentionally read-only. Moderation actions will be added
only after the dashboard access and group-selection flow are verified.
"""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
import json
from html import escape

from sqlalchemy import select, text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.handlers.api_keys import OWNER_ID
from app.models.group import Group

PAGE_SIZE = 8
CALLBACK_PREFIX = "moddash:"


def _owner_private(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat
    return bool(
        user
        and chat
        and _elisha_is_owner(user.id)
        and chat.type == ChatType.PRIVATE
    )


def _groups_keyboard(groups, page: int, total_pages: int) -> InlineKeyboardMarkup:
    rows = []
    for group in groups:
        title = (group.title or "Untitled group").strip()
        rows.append([
            InlineKeyboardButton(
                f"👥 {title[:45]}",
                callback_data=f"{CALLBACK_PREFIX}group:{group.id}",
            )
        ])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "⬅️ Previous", callback_data=f"{CALLBACK_PREFIX}page:{page - 1}"
        ))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(
            "Next ➡️", callback_data=f"{CALLBACK_PREFIX}page:{page + 1}"
        ))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data=f"{CALLBACK_PREFIX}refresh")
    ])
    return InlineKeyboardMarkup(rows)


async def _show_groups(target, context: ContextTypes.DEFAULT_TYPE, page: int = 0):
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(Group.is_approved.is_(True))
            .order_by(Group.title.asc(), Group.id.asc())
        )
        groups = list(result.scalars().all())

    total = len(groups)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(int(page), total_pages - 1))
    start = page * PAGE_SIZE
    visible = groups[start:start + PAGE_SIZE]

    context.user_data["moddash_page"] = page
    context.user_data.pop("moddash_group_id", None)

    text_body = (
        "🛡️ <b>ELSH Moderation Dashboard</b>\n\n"
        f"📚 Approved groups: <b>{total}</b>\n"
        f"📄 Page: <b>{page + 1}/{total_pages}</b>\n\n"
        "Select a group to inspect its moderation status.\n"
        "<i>Phase 1 is read-only; no moderation action is performed here.</i>"
    )
    markup = _groups_keyboard(visible, page, total_pages) if visible else None

    if hasattr(target, "edit_message_text"):
        try:
            await target.edit_message_text(
                text_body, reply_markup=markup, parse_mode="HTML"
            )
            return
        except Exception as exc:
            # A refresh may produce identical text; send a new message only if
            # Telegram reports that editing is impossible for another reason.
            if "Message is not modified" in str(exc):
                return
            raise
    await target.reply_text(text_body, reply_markup=markup, parse_mode="HTML")


async def mod_dashboard_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not _owner_private(update):
        return
    await _show_groups(update.effective_message, context, page=0)


async def _show_group(query, context: ContextTypes.DEFAULT_TYPE, group_id: int):
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(
                Group.id == group_id,
                Group.is_approved.is_(True),
            )
        )
        group = result.scalar_one_or_none()

        if group is None:
            await query.edit_message_text(
                "🙂‍↔️ Group not found or is not approved.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("⬅️ All groups", callback_data="moddash:groups")
                ]]),
            )
            return

        try:
            row = await session.execute(
                text("SELECT COUNT(*) FROM group_warnings WHERE chat_id = :chat_id"),
                {"chat_id": group_id},
            )
            warning_records = int(row.scalar() or 0)
        except Exception:
            # The warning table may not have been initialized yet. This view
            # must stay read-only and must not create/migrate tables.
            await session.rollback()
            warning_records = None

        try:
            tracked = len(json.loads(group.member_ids or "[]"))
        except (TypeError, ValueError):
            tracked = 0

        title = group.title or "Untitled group"
        chat_type = group.chat_type or "unknown"
        mute_enabled = bool(group.mute_enabled)

    try:
        bot_member = await context.bot.get_chat_member(group_id, context.bot.id)
        bot_status = str(bot_member.status)
        can_restrict = bool(getattr(bot_member, "can_restrict_members", False))
        can_delete = bool(getattr(bot_member, "can_delete_messages", False))
    except Exception:
        bot_status = "unavailable / not accessible"
        can_restrict = False
        can_delete = False

    warning_text = "Unavailable" if warning_records is None else str(warning_records)
    body = (
        "🛡️ <b>Group Moderation Overview</b>\n\n"
        f"👥 <b>{escape(title)}</b>\n"
        f"🆔 <code>{group_id}</code>\n"
        f"🏷️ Type: <code>{escape(chat_type)}</code>\n"
        f"🤖 Bot status: <code>{escape(bot_status)}</code>\n\n"
        "<b>Recorded status</b>\n"
        f"• Tracked members: <b>{tracked}</b>\n"
        f"• Warning records: <b>{warning_text}</b>\n"
        f"• Whole-group mute flag: <b>{'ON' if mute_enabled else 'OFF'}</b>\n\n"
        "<b>Bot permissions</b>\n"
        f"• Restrict members: <b>{'Yes' if can_restrict else 'No / unknown'}</b>\n"
        f"• Delete messages: <b>{'Yes' if can_delete else 'No / unknown'}</b>\n\n"
        "<i>Counts reflect stored records, not a live Telegram member list.</i>"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Refresh", callback_data="moddash:refresh")],
        [InlineKeyboardButton("⬅️ All groups", callback_data="moddash:groups")],
    ])
    context.user_data["moddash_group_id"] = group_id
    from telegram.error import BadRequest

    try:
        await query.edit_message_text(
            body, reply_markup=keyboard, parse_mode="HTML"
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def mod_dashboard_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query is None:
        return

    # Always answer callbacks, including rejected ones, to stop Telegram's spinner.
    await query.answer()

    if not _owner_private(update):
        return

    data = query.data or ""
    if data == "moddash:groups":
        await _show_groups(query, context, page=0)
        return

    if data == "moddash:refresh":
        group_id = context.user_data.get("moddash_group_id")
        if group_id is not None:
            await _show_group(query, context, int(group_id))
        else:
            await _show_groups(query, context, int(context.user_data.get("moddash_page", 0)))
        return

    if data.startswith("moddash:page:"):
        try:
            page = int(data.rsplit(":", 1)[1])
        except (TypeError, ValueError):
            return
        await _show_groups(query, context, page=page)
        return

    if data.startswith("moddash:group:"):
        try:
            group_id = int(data.rsplit(":", 1)[1])
        except (TypeError, ValueError):
            return
        await _show_group(query, context, group_id)


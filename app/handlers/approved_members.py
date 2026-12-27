# -*- coding: utf-8 -*-
"""Role-based /unapprove, /approved & inline unapprove controls with 3-tier RBAC hierarchy (v93)."""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from html import escape
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes
from app.services.approved_members import (
    check_approve_hierarchy,
    list_approved_members,
    resolve_approve_role,
    set_approved_member,
)


def _get_real_reply_user(msg):
    """Return reply target user while ignoring Telegram Forum Topic root pseudo-replies."""
    rep = getattr(msg, "reply_to_message", None)
    if rep is None:
        return None
    if (
        getattr(rep, "forum_topic_created", None) is not None
        or getattr(rep, "forum_topic_reopened", None) is not None
        or getattr(rep, "forum_topic_edited", None) is not None
        or getattr(rep, "general_forum_topic_hidden", None) is not None
        or getattr(rep, "general_forum_topic_unhidden", None) is not None
    ):
        return None
    tid = getattr(msg, "message_thread_id", None)
    if tid is not None and getattr(rep, "message_id", None) == tid:
        return None
    return getattr(rep, "from_user", None)


async def _owner(user_id: int | None) -> bool:
    return bool(user_id is not None and _elisha_is_owner(user_id))


async def _resolve_member_name(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> str:
    try:
        mem = await context.bot.get_chat_member(chat_id, user_id)
        u = getattr(mem, "user", None)
        if u:
            full = " ".join(filter(None, [getattr(u, "first_name", None), getattr(u, "last_name", None)]))
            if full:
                return full
            if getattr(u, "username", None):
                return f"@{u.username}"
    except Exception:
        pass
    try:
        ch = await context.bot.get_chat(user_id)
        full = " ".join(filter(None, [getattr(ch, "first_name", None), getattr(ch, "last_name", None)]))
        if full:
            return full
        if getattr(ch, "title", None):
            return str(ch.title)
    except Exception:
        pass
    return f"User {user_id}"


async def _build_approved_view(context: ContextTypes.DEFAULT_TYPE, chat_id: int, chat_title: str):
    rows = await list_approved_members(chat_id)
    safe_group = escape(chat_title or f"Group {chat_id}")
    if not rows:
        text = (
            f"🛡️ <b>APPROVED MEMBERS</b>\n"
            f"👥 <b>Group:</b> {safe_group} (<code>{chat_id}</code>)\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<i>There are no approved members in this group.</i>"
        )
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton("✖️ Close", callback_data=f"unapprove_cb:{chat_id}:close:0")]
        ])
        return text, markup

    lines = [
        "🛡️ <b>APPROVED MEMBERS</b>",
        f"👥 <b>Group:</b> {safe_group} (<code>{chat_id}</code>)",
        "━━━━━━━━━━━━━━━━━━",
    ]
    keyboard_rows: list[list[InlineKeyboardButton]] = []

    for user_id, created_at in rows[:50]:
        name = await _resolve_member_name(context, chat_id, int(user_id))
        safe_name = escape(name)
        lines.append(f"• <b>{safe_name}</b> — <code>{user_id}</code> <i>({escape(str(created_at))})</i>")
        keyboard_rows.append([
            InlineKeyboardButton(
                f"🚫 Unapprove: {name[:28]}",
                callback_data=f"unapprove_cb:{chat_id}:{int(user_id)}:1",
            )
        ])

    keyboard_rows.append([
        InlineKeyboardButton("✖️ Close", callback_data=f"unapprove_cb:{chat_id}:close:0")
    ])
    return "\n".join(lines), InlineKeyboardMarkup(keyboard_rows)


async def approve_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Legacy fallback alias delegating cleanly to interactive approve_permissions.approve_command."""
    from app.handlers.approve_permissions import approve_command as _interactive_approve
    await _interactive_approve(update, context)


async def unapprove_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    actor = update.effective_user
    if not message or not chat or not actor or chat.type not in ("group", "supergroup"):
        return

    actor_role = await resolve_approve_role(context.bot, chat.id, actor.id)
    if actor_role == "member":
        # Silent for regular members
        return

    target_user = _get_real_reply_user(message)
    target_id = int(target_user.id) if target_user else None

    if not target_id and context.args:
        raw = context.args[0].strip().lstrip("@")
        if raw.isdigit():
            target_id = int(raw)

    if not target_id:
        await message.reply_text("Reply to the target user's message with /unapprove, or use /unapprove <user_id>.")
        return

    allowed, reason, _arole, _trole = await check_approve_hierarchy(
        context.bot,
        chat.id,
        actor.id,
        target_id,
        action_label="unapprove",
    )
    if not allowed:
        await message.reply_text(reason)
        return

    await set_approved_member(chat.id, target_id, int(actor.id), approved=False)
    await message.reply_text("✅ Approval removed.")


async def approved_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    actor = update.effective_user
    if not message or not chat or not actor or chat.type not in ("group", "supergroup"):
        return

    actor_role = await resolve_approve_role(context.bot, chat.id, actor.id)
    if actor_role == "member":
        # Silent for regular members
        return

    text, markup = await _build_approved_view(context, chat.id, chat.title or str(chat.id))
    await message.reply_text(text, reply_markup=markup, parse_mode="HTML")


async def unapprove_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    actor = update.effective_user
    if not query or not query.data or not actor:
        return

    parts = query.data.split(":")
    if len(parts) != 4 or parts[0] != "unapprove_cb":
        return

    try:
        chat_id = int(parts[1])
        target_raw = parts[2]
    except ValueError:
        await query.answer("Invalid request.", show_alert=True)
        return

    if target_raw == "close":
        actor_role = await resolve_approve_role(context.bot, chat_id, actor.id)
        if actor_role == "member":
            await query.answer("✨ Only group admins or owners can use this.", show_alert=True)
            return
        await query.answer()
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    try:
        target_id = int(target_raw)
    except ValueError:
        await query.answer("Invalid user.", show_alert=True)
        return

    allowed, reason, _arole, _trole = await check_approve_hierarchy(
        context.bot,
        chat_id,
        actor.id,
        target_id,
        action_label="unapprove",
    )
    if not allowed:
        await query.answer(reason, show_alert=True)
        return

    await set_approved_member(chat_id, target_id, int(actor.id), approved=False)
    await query.answer("✅ Unapproved")

    chat_title = str(chat_id)
    if query.message and getattr(query.message, "chat", None) and getattr(query.message.chat, "title", None):
        chat_title = str(query.message.chat.title)
    else:
        try:
            ch = await context.bot.get_chat(chat_id)
            if getattr(ch, "title", None):
                chat_title = str(ch.title)
        except Exception:
            pass

    text, markup = await _build_approved_view(context, chat_id, chat_title)
    try:
        await query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass

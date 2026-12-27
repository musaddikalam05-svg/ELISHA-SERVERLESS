# -*- coding: utf-8 -*-
"""Interactive /approve menu with 5 On/Off permission toggles & strict 3-tier RBAC hierarchy (v93).

Hierarchy:
- Bot Owner   : Can /approve & toggle permissions for EVERYONE (members, admins, group owner).
- Group Owner : Can /approve & toggle permissions for Group Admins & Regular Members (not Bot Owner).
- Group Admin : Can /approve & toggle permissions for Regular Members ONLY (not other admins or owners).
- Non-Admins  : Silent on /approve command; ✨ alert popup on button tap.
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from html import escape
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.services.approved_members import (
    DEFAULT_PERMS,
    check_approve_hierarchy,
    get_member_permissions,
    resolve_approve_role,
    set_approved_member,
    set_member_permission,
)

OWNER_IDS = _elisha_get_owner_ids()

PERM_LABELS: tuple[tuple[str, str], ...] = (
    ("total_silence", "TOTAL SILENCE"),
    ("emergency_mute", "EMERGENCY MUTE"),
    ("night_mode", "NIGHT MODE"),
    ("class_mode", "CLASS MODE"),
    ("general_mute", "GENERAL MUTE"),
)


def _st(flag: bool) -> str:
    return "🟢 On" if flag else "🔴 Off"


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


async def _is_authorized(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> bool:
    role = await resolve_approve_role(context.bot, chat_id, user_id)
    return role in ("bot_owner", "group_owner", "admin")


def _build_panel(chat_id: int, target_id: int, target_label: str, perms: dict[str, bool]):
    lines = [
        "🛡️ <b>Member Permissions</b>",
        f"👤 <b>User:</b> {escape(target_label)} (<code>{target_id}</code>)",
        "━━━━━━━━━━━━━━━━━━",
    ]
    rows = []
    for key, title in PERM_LABELS:
        val = bool(perms.get(key, False))
        lines.append(f"• <b>{title}:</b> {_st(val)}")
        rows.append([
            InlineKeyboardButton(
                f"{title}: {'🟢 On' if val else '🔴 Off'}",
                callback_data=f"app_perm:{chat_id}:{target_id}:{key}:{0 if val else 1}",
            )
        ])
    rows.append([InlineKeyboardButton("✖️ Close", callback_data=f"app_perm:{chat_id}:{target_id}:close:0")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _resolve_label(bot, chat_id: int, target_id: int, target_user=None) -> str:
    if target_user and getattr(target_user, "full_name", None):
        return str(target_user.full_name)
    try:
        mem = await bot.get_chat_member(chat_id, target_id)
        u = getattr(mem, "user", None)
        if u:
            full = " ".join(filter(None, [getattr(u, "first_name", None), getattr(u, "last_name", None)])).strip()
            if full:
                return full
            if getattr(u, "username", None):
                return f"@{u.username}"
    except Exception:
        pass
    return str(target_id)


async def approve_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    actor = update.effective_user
    if not msg or not chat or not actor:
        return
    if chat.type not in ("group", "supergroup"):
        await msg.reply_text("Use /approve inside a group (reply to a user or pass user ID).")
        return

    actor_role = await resolve_approve_role(context.bot, chat.id, actor.id)
    if actor_role == "member":
        # Silent for regular members
        return

    target_user = _get_real_reply_user(msg)
    target_id = int(target_user.id) if target_user else None

    if not target_id and context.args:
        raw = context.args[0].strip().lstrip("@")
        if raw.isdigit():
            target_id = int(raw)

    if not target_id:
        await msg.reply_text("Reply to a user's message with /approve, or use /approve <user_id>.")
        return

    allowed, reason, _arole, _trole = await check_approve_hierarchy(
        context.bot,
        chat.id,
        actor.id,
        target_id,
        action_label="approve",
    )
    if not allowed:
        await msg.reply_text(reason)
        return

    label = await _resolve_label(context.bot, chat.id, target_id, target_user)
    await set_approved_member(chat.id, target_id, actor.id, approved=True)
    perms = await get_member_permissions(chat.id, target_id)
    text, keyboard = _build_panel(chat.id, target_id, label, perms)
    await msg.reply_text(text, reply_markup=keyboard, parse_mode="HTML")


async def approve_permission_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    actor = update.effective_user
    if not query or not query.data or not actor:
        return

    parts = query.data.split(":")
    if len(parts) != 5 or parts[0] != "app_perm":
        return

    try:
        chat_id = int(parts[1])
        target_id = int(parts[2])
        field = parts[3]
        new_val = bool(int(parts[4]))
    except ValueError:
        await query.answer("Invalid selection", show_alert=True)
        return

    if field == "close":
        if not await _is_authorized(update, context, chat_id, actor.id):
            await query.answer("✨ Only group admins or owners can use this.", show_alert=True)
            return
        await query.answer()
        try:
            await query.message.delete()
        except Exception:
            pass
        return

    allowed, reason, _arole, _trole = await check_approve_hierarchy(
        context.bot,
        chat_id,
        actor.id,
        target_id,
        action_label="manage permissions for",
    )
    if not allowed:
        await query.answer(reason, show_alert=True)
        return

    if field not in DEFAULT_PERMS:
        await query.answer("Unknown option", show_alert=True)
        return

    await set_member_permission(chat_id, target_id, field, new_val, actor.id)
    perms = await get_member_permissions(chat_id, target_id)

    target_user = None
    if query.message:
        ru = _get_real_reply_user(query.message)
        if ru and int(ru.id) == target_id:
            target_user = ru
    label = await _resolve_label(context.bot, chat_id, target_id, target_user)

    text, keyboard = _build_panel(chat_id, target_id, label, perms)
    await query.answer(f"{'🟢 On' if new_val else '🔴 Off'}")
    try:
        await query.edit_message_text(text, reply_markup=keyboard, parse_mode="HTML")
    except BadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            try:
                await query.edit_message_reply_markup(reply_markup=keyboard)
            except Exception:
                pass
    except Exception:
        pass

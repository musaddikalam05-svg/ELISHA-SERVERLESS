"""Owner-only promote/demote admin controls for Elisha (PTB 22.8+)."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import os
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

OWNER_ID = 8949872235
STATE_KEY = "elisha_admin_management_state"

PERMISSIONS = [
    ("can_manage_chat", "Manage group"),
    ("can_change_info", "Change group info"),
    ("can_delete_messages", "Delete messages"),
    ("can_invite_users", "Invite users"),
    ("can_restrict_members", "Ban/restrict users"),
    ("can_pin_messages", "Pin messages"),
    ("can_promote_members", "Add/promote admins"),
    ("can_manage_video_chats", "Manage voice/video chats"),
    ("can_manage_topics", "Manage topics"),
    ("can_post_messages", "Post channel messages"),
    ("can_edit_messages", "Edit channel messages"),
    ("can_post_stories", "Post stories"),
    ("can_edit_stories", "Edit stories"),
    ("can_delete_stories", "Delete stories"),
    ("can_manage_direct_messages", "Manage direct messages"),
    ("can_manage_tags", "Manage member tags"),
    ("is_anonymous", "Remain anonymous"),
]
VALID_PERMISSION_KEYS = {key for key, _ in PERMISSIONS}


def _is_owner(update: Update) -> bool:
    user = update.effective_user
    return bool(user and _elisha_is_owner(user.id))


async def _actor_can_promote(context, chat_id: int, user_id: int) -> bool:
    """ELISHA_PROMOTE_DEMOTE_ADMIN_V98: Bot Owner, Group Creator, or Admin with can_promote_members."""
    if _elisha_is_owner(user_id):
        return True
    try:
        member = await context.bot.get_chat_member(chat_id, user_id)
        st = str(getattr(getattr(member, "status", ""), "value", getattr(member, "status", ""))).lower().rsplit(".", 1)[-1]
        if st in ("creator", "owner"):
            return True
        return st == "administrator" and bool(getattr(member, "can_promote_members", False))
    except TelegramError:
        return False


async def _bot_can_promote(context, chat_id: int) -> bool:
    try:
        member = await context.bot.get_chat_member(chat_id, context.bot.id)
        return member.status == "administrator" and bool(
            getattr(member, "can_promote_members", False)
        )
    except TelegramError:
        return False


def _is_group(chat) -> bool:
    return bool(chat and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP))


def _button(text, callback_data, style="primary"):
    return InlineKeyboardButton(text, callback_data=callback_data, style=style)


def _location_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            _button("👥 This group", "eladm:location:group", "primary"),
            _button("💬 Private chat", "eladm:location:private", "primary"),
        ],
        [_button("✖ Cancel", "eladm:cancel", "danger")],
    ])


def _permission_keyboard(selected: set[str]) -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(PERMISSIONS), 2):
        row = []
        for key, label in PERMISSIONS[i:i + 2]:
            enabled = key in selected
            mark = "✅" if enabled else "▫️"
            row.append(_button(
                f"{mark} {label}",
                f"eladm:toggle:{key}",
                "success" if enabled else "primary",
            ))
        rows.append(row)
    rows.append([
        _button("✅ Promote Admin", "eladm:promote", "success"),
        _button("✖ Cancel", "eladm:cancel", "danger"),
    ])
    return InlineKeyboardMarkup(rows)


def _selected_labels(selected: set[str]) -> str:
    if not selected:
        return "None selected"
    return ", ".join(label for key, label in PERMISSIONS if key in selected)


def _panel_text(state: dict, destination: str) -> str:
    return (
        "👑 Promote Admin\n"
        f"Group: {state['chat_title']}\n"
        f"Member: {state['target_name']} (ID: {state['target_user_id']})\n"
        f"Controls: {'Private chat' if destination == 'private' else 'This group'}\n\n"
        "Tap permissions to toggle them. Selected rights update immediately.\n"
        f"Selected ({len(state['selected'])}): {_selected_labels(state['selected'])}\n\n"
        "Press Promote Admin only when the selection is correct."
    )


async def _sync_group_status(context, state: dict, text: str) -> None:
    chat_id = state.get("origin_chat_id")
    message_id = state.get("origin_message_id")
    if not chat_id or not message_id:
        return
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id, message_id=message_id, text=text
        )
    except TelegramError:
        logging.debug("Could not update original group admin prompt", exc_info=True)


async def _refresh_panel(query, context, state: dict) -> None:
    destination = state.get("destination", "group")
    if query.message:
        state["control_chat_id"] = query.message.chat_id
        state["control_message_id"] = query.message.message_id
    await query.edit_message_text(
        _panel_text(state, destination),
        reply_markup=_permission_keyboard(state["selected"]),
    )
    # If the controls are in the group, this is the origin message too;
    # do not replace the active keyboard panel with status-only text.
    same_as_origin = (
        query.message
        and query.message.chat_id == state.get("origin_chat_id")
        and query.message.message_id == state.get("origin_message_id")
    )
    if destination == "private" or not same_as_origin:
        await _sync_group_status(
            context,
            state,
            f"👑 Admin promotion controls: {'owner private chat' if destination == 'private' else 'this group'}.\n"
            f"Group: {state['chat_title']}\n"
            f"Member: {state['target_name']} (ID: {state['target_user_id']})\n"
            f"Selected permissions ({len(state['selected'])}): {_selected_labels(state['selected'])}",
        )



async def promote_admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message, chat = update.effective_message, update.effective_chat
    actor = update.effective_user
    if not message or not chat or not actor:
        return

    if _is_group(chat):
        if not await _actor_can_promote(context, chat.id, actor.id):
            return
        if not await _bot_can_promote(context, chat.id):
            return

        replied = message.reply_to_message
        target = replied.from_user if replied else None
        if not target or target.is_bot:
            await message.reply_text(
                "Reply to a group member's message with /promote_admin."
            )
            return
        if _elisha_is_owner(target.id):
            await message.reply_text('The bot owner does not need to be promoted.')
            return

        prompt = await message.reply_text(
            f"👑 Promote Admin\nGroup: {chat.title or chat.id}\n"
            f"Member: {target.full_name} (ID: {target.id})\n\n"
            'Where should the admin controls be displayed?',
            reply_markup=_location_keyboard(),
        )
        context.user_data[STATE_KEY] = {
            "actor_user_id": actor.id,
            "chat_id": chat.id,
            "chat_title": chat.title or str(chat.id),
            "target_user_id": target.id,
            "target_name": target.full_name,
            "selected": set(),
            "destination": "group",
            "origin_chat_id": chat.id,
            "origin_message_id": prompt.message_id,
            "control_chat_id": chat.id,
            "control_message_id": prompt.message_id,
        }
        return

    if chat.type == ChatType.PRIVATE:
        state = context.user_data.get(STATE_KEY)
        if not state or state.get("actor_user_id") != actor.id:
            return
        chat_id = state.get("chat_id")
        if not chat_id:
            return
        if not await _actor_can_promote(context, chat_id, actor.id):
            return
        if not await _bot_can_promote(context, chat_id):
            return
        state["destination"] = "private"
        panel = await message.reply_text(
            _panel_text(state, "private"),
            reply_markup=_permission_keyboard(state["selected"]),
        )
        state["control_chat_id"] = panel.chat_id
        state["control_message_id"] = panel.message_id
        return



async def demote_admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message, chat = update.effective_message, update.effective_chat
    actor = update.effective_user
    if not message or not chat or not actor:
        return
    if _is_group(chat):
        if not await _actor_can_promote(context, chat.id, actor.id):
            return
    elif not _is_owner(update):
        return
    if not _is_group(chat):
        if chat.type == ChatType.PRIVATE:
            await message.reply_text(
                "Group mein target admin ke message par reply karke "
                "Use /demote_admin."
            )
        return

    replied = message.reply_to_message
    target = replied.from_user if replied else None
    if not target or target.is_bot:
        await message.reply_text(
            "Reply to an admin's message with /demote_admin."
        )
        return
    if _elisha_is_owner(target.id):
        await message.reply_text('The bot owner cannot be demoted.')
        return

    try:
        target_member = await context.bot.get_chat_member(chat.id, target.id)
        if target_member.status != "administrator":
            await context.bot.send_message(
                OWNER_ID, f"ℹ️ {target.full_name} is not an administrator in this group."
            )
            return
        bot_member = await context.bot.get_chat_member(chat.id, context.bot.id)
        if bot_member.status != "administrator" or not getattr(
            bot_member, "can_promote_members", False
        ):
            await context.bot.send_message(
                OWNER_ID,
                f"❌ {chat.title or chat.id}: ELISHA requires the 'Add New Admins' permission.",
            )
            return

        await context.bot.promote_chat_member(
            chat_id=chat.id,
            user_id=target.id,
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
            can_manage_direct_messages=False,
            can_manage_tags=False,
        )
        await context.bot.send_message(
            OWNER_ID,
            f"🔻 {target.full_name} (ID: {target.id}) ko "
            f"{chat.title or chat.id} has been demoted.",
        )
    except Exception as exc:
        logging.exception("Demote admin failed")
        try:
            await context.bot.send_message(
                OWNER_ID,
                f"❌ {target.full_name} could not be demoted. Telegram error: {exc}",
            )
        except Exception:
            logging.exception("Could not notify owner about demotion failure")



async def promote_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.from_user:
        return

    actor = query.from_user
    state = context.user_data.get(STATE_KEY)
    if not state or state.get("actor_user_id") != actor.id:
        return

    chat_id = state.get("chat_id")
    if not chat_id:
        return
    if not await _actor_can_promote(context, chat_id, actor.id):
        return
    if not await _bot_can_promote(context, chat_id):
        return

    data = query.data or ""
    if data == "eladm:cancel":
        context.user_data.pop(STATE_KEY, None)
        await query.answer("Cancelled")
        try:
            await query.edit_message_text("❌ Promotion cancelled.")
        except TelegramError:
            pass
        await _sync_group_status(context, state, "❌ Admin promotion cancelled.")
        return

    if data == "eladm:location:group":
        state["destination"] = "group"
        await query.answer()
        try:
            await _refresh_panel(query, context, state)
        except TelegramError:
            logging.exception("Could not refresh group permission panel")
        return

    if data == "eladm:location:private":
        state["destination"] = "private"
        try:
            panel = await context.bot.send_message(
                chat_id=actor.id,
                text=_panel_text(state, "private"),
                reply_markup=_permission_keyboard(state["selected"]),
            )
            state["control_chat_id"] = panel.chat_id
            state["control_message_id"] = panel.message_id
            await query.answer("Controls sent to your private chat.")
            await _sync_group_status(
                context,
                state,
                "💬 Controls sent to your private chat.\n"
                f"Group: {state['chat_title']}\n"
                f"Member: {state['target_name']} (ID: {state['target_user_id']})\n"
                f"Selected permissions ({len(state['selected'])}): {_selected_labels(state['selected'])}",
            )
        except TelegramError:
            logging.exception("Could not send private admin controls")
            try:
                await query.answer(
                    "First send /start in the bot's DM, then select Private Chat again.",
                    show_alert=True,
                )
            except TelegramError:
                pass
        return

    if data.startswith("eladm:toggle:"):
        permission = data.split(":", 2)[2]
        if permission not in VALID_PERMISSION_KEYS:
            await query.answer()
            return
        selected = state["selected"]
        if permission in selected:
            selected.remove(permission)
        else:
            selected.add(permission)
        await query.answer()
        try:
            await _refresh_panel(query, context, state)
        except TelegramError:
            logging.exception("Could not update admin permission panel")
        return

    if data == "eladm:promote":
        selected = set(state["selected"])
        if not selected:
            await query.answer('Please select at least one permission.', show_alert=True)
            return
        if not await _actor_can_promote(context, chat_id, actor.id):
            return
        if not await _bot_can_promote(context, chat_id):
            return
        try:
            kwargs = {key: key in selected for key, _ in PERMISSIONS}
            await context.bot.promote_chat_member(
                chat_id=chat_id,
                user_id=state["target_user_id"],
                **kwargs,
            )
            await query.answer("Admin promoted!")
            success_text = (
                "✅ Admin promotion successful\n"
                f"Group: {state['chat_title']}\n"
                f"Member: {state['target_name']} (ID: {state['target_user_id']})\n"
                f"Permissions: {_selected_labels(selected)}"
            )
            try:
                await query.edit_message_text(success_text)
            except TelegramError:
                pass
            await _sync_group_status(context, state, success_text)
            context.user_data.pop(STATE_KEY, None)
        except Exception as exc:
            logging.exception("Promote admin failed")
            try:
                await query.answer("Promotion failed.", show_alert=True)
            except TelegramError:
                pass
            try:
                await query.edit_message_text(
                    f"❌ Promotion failed for {state['target_name']}.\nTelegram error: {exc}"
                )
            except TelegramError:
                pass



def register_promote_admin_handlers(application) -> None:
    application.add_handler(CommandHandler("promote_admin", promote_admin_command))
    application.add_handler(CommandHandler("demote_admin", demote_admin_command))
    application.add_handler(
        CallbackQueryHandler(promote_admin_callback, pattern=r"^eladm:")
    )


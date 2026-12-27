from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID
from app.services.poll_option_photo_service import (
    SCOPES, get_option_photo_map, save_option_photo, remove_option_photo,
)

SCOPE_ORDER = ("drip_practice", "all_day_quiz", "live_quiz")


def _back_button(callback: str, label: str = "⬅️ Back"):
    return [InlineKeyboardButton(label, callback_data=callback)]


async def poll_option_photos_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    if not query.from_user or (not _elisha_is_owner(query.from_user.id)):
        await query.answer("Only the bot owner can manage poll option photos.", show_alert=True)
        return

    data = query.data or ""
    await query.answer()
    # Any navigation away from the upload prompt cancels the pending upload,
    # preventing a later unrelated photo from being saved accidentally.
    if not data.startswith("poll_option_photos_upload:"):
        context.user_data.pop("poll_option_photo_pending", None)

    if data == "poll_option_photos_menu":
        keyboard = [
            [InlineKeyboardButton("🩸 Drip Practice", callback_data="poll_option_photos_system:drip_practice")],
            [InlineKeyboardButton("☀️ All-Day Quiz", callback_data="poll_option_photos_system:all_day_quiz")],
            [InlineKeyboardButton("▶️ Live Quiz", callback_data="poll_option_photos_system:live_quiz")],
            _back_button("menu_quiz_polls", "🏠 Quiz & Polls"),
        ]
        await query.edit_message_text(
            "🖼️ <b>Poll Option Photo Settings</b>\n\n"
            "Choose where the option photos should be used.\n"
            "Each selected option keeps the same photo position in every upcoming poll.",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data.startswith("poll_option_photos_system:"):
        scope = data.split(":", 1)[1]
        if scope not in SCOPES:
            await query.edit_message_text("Invalid quiz system.")
            return
        photo_map = await get_option_photo_map(scope)
        labels = []
        for number, letter in enumerate("ABCD", start=1):
            status = "🟢 Photo set" if photo_map.get(number) else "⚪ No photo"
            labels.append([InlineKeyboardButton(
                f"Option {number} ({letter}) · {status}",
                callback_data=f"poll_option_photos_option:{scope}:{number}",
            )])
        labels.append(_back_button("poll_option_photos_menu", "⬅️ Quiz systems"))
        await query.edit_message_text(
            f"🖼️ <b>{SCOPES[scope]} — Option Photos</b>\n\n"
            "Select one option number. Its photo will be reused for that option in every new question poll.",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(labels),
        )
        return

    if data.startswith("poll_option_photos_option:"):
        parts = data.split(":")
        if len(parts) != 3 or parts[1] not in SCOPES or parts[2] not in ("1", "2", "3", "4"):
            await query.edit_message_text("Invalid option selection.")
            return
        scope, number = parts[1], int(parts[2])
        photo_map = await get_option_photo_map(scope)
        configured = bool(photo_map.get(number))
        status = "🟢 A photo is currently saved." if configured else "⚪ No photo is saved yet."
        keyboard = [
            [InlineKeyboardButton("📸 Add Photo" if not configured else "🔄 Change Photo", callback_data=f"poll_option_photos_upload:{scope}:{number}")],
        ]
        if configured:
            keyboard.append([InlineKeyboardButton("🗑 Remove Photo", callback_data=f"poll_option_photos_remove:{scope}:{number}")])
        keyboard.append(_back_button(f"poll_option_photos_system:{scope}", "⬅️ Options"))
        await query.edit_message_text(
            f"🖼️ <b>{SCOPES[scope]} · Option {number}</b>\n\n{status}\n"
            "Send one photo in this DM to set it. The same image will appear on this option in every upcoming poll for this quiz system.",
            parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data.startswith("poll_option_photos_upload:"):
        parts = data.split(":")
        if len(parts) != 3 or parts[1] not in SCOPES or parts[2] not in ("1", "2", "3", "4"):
            await query.edit_message_text("Invalid photo target.")
            return
        scope, number = parts[1], int(parts[2])
        context.user_data["poll_option_photo_pending"] = {"scope": scope, "option_number": number}
        await query.edit_message_text(
            f"📸 <b>Send photo for {SCOPES[scope]} · Option {number}</b>\n\n"
            "Please send the image as a Telegram photo in this DM. It will replace the existing photo, if any.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([_back_button(f"poll_option_photos_option:{scope}:{number}", "✖️ Cancel")]),
        )
        return

    if data.startswith("poll_option_photos_remove:"):
        parts = data.split(":")
        if len(parts) != 3 or parts[1] not in SCOPES or parts[2] not in ("1", "2", "3", "4"):
            await query.edit_message_text("Invalid photo target.")
            return
        scope, number = parts[1], int(parts[2])
        removed = await remove_option_photo(scope, number)
        await query.edit_message_text(
            ("🗑 Photo removed. Future polls will use text only for this option." if removed else "No saved photo was found."),
            reply_markup=InlineKeyboardMarkup([_back_button(f"poll_option_photos_option:{scope}:{number}", "⬅️ Option settings")]),
        )
        return


async def poll_option_photo_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    pending = context.user_data.get("poll_option_photo_pending")
    if not message or not user or (not _elisha_is_owner(user.id)) or not pending:
        return
    if not message.photo:
        return
    scope = pending.get("scope")
    number = int(pending.get("option_number", 0))
    if scope not in SCOPES or number not in (1, 2, 3, 4):
        context.user_data.pop("poll_option_photo_pending", None)
        await message.reply_text("Photo setup expired. Open /menu → Quiz & Polls again.")
        return
    file_id = message.photo[-1].file_id
    await save_option_photo(scope, number, file_id, user.id)
    context.user_data.pop("poll_option_photo_pending", None)
    await message.reply_text(
        f"✅ Photo saved for <b>{SCOPES[scope]} · Option {number}</b>.\n"
        "It will automatically appear on that option in all upcoming polls for this quiz system.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([_back_button(f"poll_option_photos_option:{scope}:{number}", "⚙️ Manage this option")]),
    )


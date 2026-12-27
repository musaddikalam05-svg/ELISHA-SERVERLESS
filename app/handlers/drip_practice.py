from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import os
from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.services.drip_engine import (
    get_drip_auto_pin_enabled,
    get_drip_question_text_delete_enabled,
    set_drip_auto_pin_enabled,
    set_drip_question_text_delete_enabled,
    start_drip,
)

# Keep both configured bot owners authorized for the DM control panel.
OWNER_IDS = _elisha_get_owner_ids()

# The Drip engine accepts intervals in integer seconds (minimum 15 seconds).
QUICK_INTERVALS = {
    15: "15 Seconds",
    30: "30 Seconds",
    60: "1 Minute",
}


def _button(text: str, callback_data: str, style: str = "primary"):
    """Create a Telegram inline button with Bot API button styling."""
    return InlineKeyboardButton(
        text=text,
        callback_data=callback_data,
        api_kwargs={"style": style},
    )


async def _enabled_groups():
    async with SessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT id, title, drip_mode, drip_thread_id
                FROM groups
                WHERE (drip_mode IS NOT NULL OR drip_enabled = 1)
                  AND is_approved = 1
                ORDER BY title COLLATE NOCASE
                """
            )
        )
        return result.fetchall()


def _main_keyboard(
    cleanup_enabled: bool,
    auto_pin_enabled: bool | None = None,
) -> InlineKeyboardMarkup:
    if auto_pin_enabled is None:
        auto_pin_enabled = get_drip_auto_pin_enabled()
    cleanup_label = (
        "🧹 Cleanup: ON" if cleanup_enabled else "🧹 Cleanup: OFF"
    )
    cleanup_style = "danger" if cleanup_enabled else "success"
    pin_label = (
        "📌 Auto-Pin: ON" if auto_pin_enabled else "📌 Auto-Pin: OFF"
    )
    pin_style = "success" if auto_pin_enabled else "danger"
    return InlineKeyboardMarkup([
        [
            _button("⚡ 15 Seconds", "dripselect_interval:15", "primary"),
            _button("⚡ 30 Seconds", "dripselect_interval:30", "primary"),
        ],
        [
            _button("⏱️ 1 Minute", "dripselect_interval:60", "primary"),
            _button("⚙️ Custom Minutes", "dripselect_custom", "success"),
        ],
        [
            _button(cleanup_label, "drip_question_text_settings", cleanup_style),
            _button(pin_label, "drip_auto_pin_settings", pin_style),
        ],
        [
            _button("⬅️ Back to Menu", "menu_quiz_generation", "danger"),
        ],
    ])


async def drip_practice_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    if not query:
        return

    if not query.from_user or query.from_user.id not in OWNER_IDS:
        await query.answer(
            "Only the bot owner can control Drip Practice.",
            show_alert=True,
        )
        return

    await query.answer()
    data = query.data or ""

    # Question-text cleanup settings are part of Drip Practice only.
    if (
        data == "drip_question_text_settings"
        or data.startswith("drip_question_text_set:")
    ):
        if data.startswith("drip_question_text_set:"):
            try:
                enabled_value = int(data.split(":", 1)[1])
                if enabled_value not in (0, 1):
                    raise ValueError
            except (TypeError, ValueError):
                await query.edit_message_text(
                    "⚠️ Invalid setting. Open Drip Practice again."
                )
                return
            set_drip_question_text_delete_enabled(bool(enabled_value))

        enabled = get_drip_question_text_delete_enabled()
        status = "ON ✅" if enabled else "OFF 🛑"
        button_label = (
            "🛑 Turn cleanup OFF" if enabled else "🧹 Turn cleanup ON"
        )
        next_value = 0 if enabled else 1
        keyboard = InlineKeyboardMarkup([
            [_button(
                button_label,
                f"drip_question_text_set:{next_value}",
                "danger" if enabled else "success",
            )],
            [_button(
                "⬅️ Back to Drip Practice",
                "drip_practice_menu",
                "primary",
            )],
        ])
        await query.edit_message_text(
            "🧹 <b>QUESTION TEXT CLEANUP</b>\n\n"
            f"Current status: <b>{status}</b>\n\n"
            "🟢 <b>ON</b> — previous question-text messages are deleted "
            "when the next question arrives.\n\n"
            "🔴 <b>OFF</b> — question-text messages remain in the group. "
            "Poll and explanation cleanup are unchanged.\n\n"
            "<i>This setting is saved across bot restarts.</i>",
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        return

    # Drip Practice Auto-Pin ON/OFF toggle (persistent across restarts).
    if (
        data == "drip_auto_pin_settings"
        or data.startswith("drip_auto_pin_set:")
    ):
        if data.startswith("drip_auto_pin_set:"):
            try:
                pin_val = int(data.split(":", 1)[1])
                if pin_val not in (0, 1):
                    raise ValueError
            except (TypeError, ValueError):
                await query.edit_message_text(
                    "⚠️ Invalid setting. Open Drip Practice again."
                )
                return
            set_drip_auto_pin_enabled(bool(pin_val))

        pin_enabled = get_drip_auto_pin_enabled()
        pin_status = "ON ✅" if pin_enabled else "OFF 🛑"
        pin_btn_label = (
            "🛑 Turn Auto-Pin OFF" if pin_enabled else "📌 Turn Auto-Pin ON"
        )
        next_pin_val = 0 if pin_enabled else 1
        keyboard = InlineKeyboardMarkup([
            [_button(
                pin_btn_label,
                f"drip_auto_pin_set:{next_pin_val}",
                "danger" if pin_enabled else "success",
            )],
            [_button(
                "⬅️ Back to Drip Practice",
                "drip_practice_menu",
                "primary",
            )],
        ])
        await query.edit_message_text(
            "📌 <b>DRIP AUTO-PIN QUESTIONS</b>\n\n"
            f"Current status: <b>{pin_status}</b>\n\n"
            "🟢 <b>ON</b> — every new Drip Practice question is automatically "
            "pinned in the group (previous Drip pin is unpinned).\n\n"
            "🔴 <b>OFF</b> — Drip Practice questions will NOT be pinned "
            "automatically.\n\n"
            "<i>This setting is saved across bot restarts.</i>",
            reply_markup=keyboard,
            parse_mode="HTML",
        )
        return

    if data == "drip_practice_menu":
        context.user_data.pop("drip_custom_mode", None)
        enabled = get_drip_question_text_delete_enabled()
        pin_enabled = get_drip_auto_pin_enabled()
        await query.edit_message_text(
            "🩸 <b>ELISHA · DRIP PRACTICE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "📚 <b>Source:</b> Quiz Library\n"
            "🎯 <b>Delivery:</b> Automatic group questions\n"
            "⭐ <b>Scoring:</b> +4 correct  ·  −1 wrong\n"
            f"📌 <b>Auto-Pin Questions:</b> {'ON ✅' if pin_enabled else 'OFF 🛑'}\n\n"
            "⏱️ <b>SELECT QUESTION INTERVAL</b>\n"
            "Choose a quick timer or set your own interval.\n\n"
            "⚡ 15s / 30s — rapid practice\n"
            "⏱️ 1m — standard practice\n"
            "⚙️ Custom — 1 to 1440 minutes\n\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<i>Select a timer to continue.</i>",
            reply_markup=_main_keyboard(enabled, pin_enabled),
            parse_mode="HTML",
        )
        return

    if data == "dripselect_custom":
        context.user_data["drip_custom_mode"] = True
        groups = await _enabled_groups()
        if not groups:
            context.user_data.pop("drip_custom_mode", None)
            await query.edit_message_text(
                "⚠️ <b>No saved Drip destination found.</b>\n\n"
                "Configure a target group/topic once using "
                "<code>/setdript</code>. Stopping Drip will not delete it.",
                parse_mode="HTML",
            )
            return

        keyboard = []
        for group_id, title, mode, thread_id in groups:
            destination = (
                "Forum topic" if mode == "topic" and thread_id
                else "General chat"
            )
            label = f"🎯 {title or group_id} · {destination}"
            keyboard.append([
                _button(
                    label[:60],
                    f"dripselect_dest:{group_id}",
                    "primary",
                )
            ])
        keyboard.append([
            _button("⬅️ Back", "drip_practice_menu", "danger")
        ])
        await query.edit_message_text(
            "⚙️ <b>CUSTOM DRIP INTERVAL</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            "First select the group/topic where Drip Practice should run.\n"
            "Next, enter an interval from <b>1 to 1440 minutes</b>.\n\n"
            "Example: <code>10</code> = one question every 10 minutes.\n\n"
            "🎯 <b>SELECT DESTINATION</b>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return

    if data.startswith("dripselect_interval:"):
        try:
            interval = int(data.split(":", 1)[1])
        except (TypeError, ValueError):
            await query.edit_message_text(
                "⚠️ Invalid interval. Open Drip Practice again."
            )
            return

        if interval not in QUICK_INTERVALS:
            await query.edit_message_text(
                "⚠️ Unsupported interval. Open Drip Practice again."
            )
            return

        context.user_data["drip_interval_seconds"] = interval
        context.user_data.pop("drip_custom_mode", None)

    elif data.startswith("dripselect_dest:"):
        try:
            chat_id = int(data.split(":", 1)[1])
        except (TypeError, ValueError):
            await query.edit_message_text(
                "⚠️ Invalid destination. Open Drip Practice again."
            )
            return

        groups = await _enabled_groups()
        selected = next(
            (row for row in groups if int(row[0]) == chat_id),
            None,
        )
        if selected is None:
            context.user_data.pop("drip_custom_mode", None)
            await query.edit_message_text(
                "⚠️ This destination is no longer enabled. "
                "Check <code>/setdript</code>.",
                parse_mode="HTML",
            )
            return

        # A stopped destination remains configured in the database.
        # Re-enable only its running flag; never overwrite drip_mode/thread_id.
        async with SessionLocal() as session:
            await session.execute(
                text("UPDATE groups SET drip_enabled = 1 WHERE id = :chat_id"),
                {"chat_id": chat_id},
            )
            await session.commit()

        if context.user_data.pop("drip_custom_mode", False):
            # Reuse the already-registered private text-input handler from
            # drip_config.py; no bot.py registration or other feature changes.
            context.user_data["drip_custom_group_id"] = chat_id
            await query.edit_message_text(
                "⏱️ <b>ENTER CUSTOM INTERVAL</b>\n"
                "━━━━━━━━━━━━━━━━━━\n\n"
                f"🎯 <b>Group:</b> {selected[1] or chat_id}\n\n"
                "Send interval in <b>minutes</b> (1–1440).\n"
                "Example: <code>10</code> = every 10 minutes.\n\n"
                "Type <code>/cancel</code> to cancel.",
                parse_mode="HTML",
            )
            return

        interval = int(context.user_data.get("drip_interval_seconds", 0))
        if interval not in QUICK_INTERVALS:
            await query.edit_message_text(
                "⚠️ Timer selection expired. Open Drip Practice again."
            )
            return

        task = start_drip(
            bot=context.bot,
            chat_id=chat_id,
            interval_seconds=interval,
        )
        title = selected[1] or str(chat_id)
        mode, thread_id = selected[2], selected[3]
        destination = (
            f"Forum topic · {thread_id}"
            if mode == "topic" and thread_id
            else "General chat"
        )
        await query.edit_message_text(
            "✅ <b>DRIP PRACTICE STARTED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"🎯 <b>Group:</b> {title}\n"
            f"📍 <b>Destination:</b> {destination}\n"
            "📚 <b>Source:</b> Quiz Library\n"
            f"⏱️ <b>Interval:</b> {QUICK_INTERVALS[interval]}\n\n"
            "⭐ Correct answer: <b>+4 points</b>\n"
            "➖ Wrong answer: <b>−1 point</b>\n"
            "🧹 Answer-result message: auto-delete in 5 seconds\n\n"
            "<i>Stop with /stopdript in the target group.</i>",
            parse_mode="HTML",
        )
        context.user_data.pop("drip_interval_seconds", None)
        return

    if data.startswith("dripselect_interval:"):
        interval = int(data.split(":", 1)[1])
        groups = await _enabled_groups()
        if not groups:
            context.user_data.pop("drip_interval_seconds", None)
            await query.edit_message_text(
                "⚠️ <b>No saved Drip destination found.</b>\n\n"
                "Configure a target group/topic once using "
                "<code>/setdript</code>. Stopping Drip will not delete it.",
                parse_mode="HTML",
            )
            return

        keyboard = []
        for group_id, title, mode, thread_id in groups:
            destination = (
                "Forum topic" if mode == "topic" and thread_id
                else "General chat"
            )
            label = f"🎯 {title or group_id} · {destination}"
            keyboard.append([
                _button(
                    label[:60],
                    f"dripselect_dest:{group_id}",
                    "primary",
                )
            ])
        keyboard.append([
            _button("⬅️ Back to timers", "drip_practice_menu", "danger")
        ])
        await query.edit_message_text(
            "🎯 <b>SELECT DRIP DESTINATION</b>\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            f"⏱️ <b>Selected interval:</b> {QUICK_INTERVALS[interval]}\n\n"
            "Choose the configured group or forum topic:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return


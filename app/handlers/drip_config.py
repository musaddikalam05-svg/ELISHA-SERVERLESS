from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import sqlite3
from pathlib import Path

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID


DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"


def _connect():
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection


def _ensure_columns():
    with _connect() as db:
        columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(groups)").fetchall()
        }

        if "drip_enabled" not in columns:
            db.execute(
                "ALTER TABLE groups ADD COLUMN drip_enabled "
                "BOOLEAN NOT NULL DEFAULT 0"
            )

        if "drip_mode" not in columns:
            db.execute(
                "ALTER TABLE groups ADD COLUMN drip_mode VARCHAR(16)"
            )

        if "drip_thread_id" not in columns:
            db.execute(
                "ALTER TABLE groups ADD COLUMN drip_thread_id INTEGER"
            )

        db.commit()


async def _is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    user = update.effective_user

    if not chat or chat.type not in ("group", "supergroup") or not user:
        return False

    member = await context.bot.get_chat_member(
        chat.id,
        user.id,
    )

    return member.status in ("administrator", "creator")


async def setdript_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Save the current group destination silently (no choice menu)."""
    chat = update.effective_chat
    msg = update.effective_message
    user = update.effective_user
    if not chat or not msg or not user:
        return

    if chat.type not in ("group", "supergroup"):
        return

    # Bot owner OR Telegram group admin can configure Drip Practice.
    is_owner = bool(_elisha_is_owner(user.id))
    if not is_owner and not await _is_admin(update, context):
        return

    _ensure_columns()

    # Telegram supplies message_thread_id only when /setdript is used
    # inside a forum topic. In General chat it is None.
    thread_id = msg.message_thread_id
    mode = "topic" if thread_id is not None else "general"

    with _connect() as db:
        cursor = db.execute(
            """
            UPDATE groups
            SET drip_enabled = 1,
                drip_mode = ?,
                drip_thread_id = ?
            WHERE id = ?
            """,
            (mode, thread_id, chat.id),
        )
        db.commit()
        saved = cursor.rowcount > 0

    if not saved:
        return

    # The only confirmation shown is the short-lived "Saved" message.
    confirmation = await msg.reply_text("Saved")
    await asyncio.sleep(3)
    try:
        await confirmation.delete()
    except Exception:
        pass


async def stopdript_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    msg = update.effective_message
    user = update.effective_user
    if not chat or not msg or not user:
        return

    _ensure_columns()

    if chat.type == "private":
        if (not _elisha_is_owner(user.id)):
            await msg.reply_text('⛔ Only the bot owner can perform this action from DM.')
            return

        with _connect() as db:
            rows = db.execute("""
                SELECT id, title, drip_enabled FROM groups
                WHERE drip_mode IS NOT NULL OR drip_enabled = 1
                ORDER BY title COLLATE NOCASE, id
            """).fetchall()

        if not rows:
            await msg.reply_text(
                'ℹ️ Koi saved Drip destination not found. '
                'configure /setdript in a group first.'
            )
            return

        buttons = [
            [InlineKeyboardButton(
                f"{'🟢' if row['drip_enabled'] else '⚪'} {str(row['title'] or row['id'])[:42]}",
                callback_data=f"dripstop_group:{row['id']}",
            )]
            for row in rows
        ]
        await msg.reply_text(
            "🩸 *Drip Practice Settings*\n\n"
            "🟢 = ON | ⚪ = OFF\nSelect a configured group:",
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="Markdown",
        )
        return

    if chat.type not in ("group", "supergroup"):
        return

    if (not _elisha_is_owner(user.id)) and not await _is_admin(update, context):
        await msg.reply_text('⛔ Only group admins or the bot owner can stop Drip.')
        return

    from app.services.drip_engine import cancel_drip
    with _connect() as db:
        db.execute("UPDATE groups SET drip_enabled = 0 WHERE id = ?", (chat.id,))
        db.commit()
    cancel_drip(chat.id)

    await msg.reply_text(
        "🛑 *Drip Practice stopped*\nSaved group/topic destination is preserved.",
        parse_mode="Markdown",
    )


async def handle_drip_stop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not query or not user:
        return
    if (not _elisha_is_owner(user.id)):
        await query.answer('Only the bot owner can perform this action.', show_alert=True)
        return

    data = query.data or ""
    _ensure_columns()

    if data == "dripstop_back":
        with _connect() as db:
            rows = db.execute("""
                SELECT id, title, drip_enabled FROM groups
                WHERE drip_mode IS NOT NULL OR drip_enabled = 1
                ORDER BY title COLLATE NOCASE, id
            """).fetchall()
        if not rows:
            await query.answer("No configured groups found.", show_alert=True)
            return
        buttons = [
            [InlineKeyboardButton(
                f"{'🟢' if row['drip_enabled'] else '⚪'} {str(row['title'] or row['id'])[:42]}",
                callback_data=f"dripstop_group:{row['id']}",
            )]
            for row in rows
        ]
        await query.answer()
        await query.edit_message_text(
            "🩸 *Drip Practice Settings*\n\nSelect a configured group:",
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode="Markdown",
        )
        return

    if data.startswith("dripstop_group:"):
        try:
            group_id = int(data.split(":", 1)[1])
        except (IndexError, ValueError):
            await query.answer("Invalid group.", show_alert=True)
            return

        with _connect() as db:
            row = db.execute(
                "SELECT title, drip_enabled, drip_mode FROM groups WHERE id = ?",
                (group_id,),
            ).fetchone()

        if row is None or row["drip_mode"] is None:
            await query.answer('Saved destination not found.', show_alert=True)
            return

        status = "ON 🟢" if row["drip_enabled"] else "OFF ⚪"
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🛑 Stop Drip", callback_data=f"dripstop_action:{group_id}:stop")],
            [InlineKeyboardButton("⏱️ Custom Time", callback_data=f"dripstop_action:{group_id}:custom")],
            [InlineKeyboardButton("↩️ Back", callback_data="dripstop_back")],
        ])
        await query.answer()
        await query.edit_message_text(
            f"⚙️ *Drip Practice Settings*\n\n"
            f"Group: {str(row['title'] or group_id)}\nStatus: {status}\n\nChoose an action:",
            reply_markup=keyboard,
            parse_mode="Markdown",
        )
        return

    if data.startswith("dripstop_action:"):
        parts = data.split(":")
        if len(parts) != 3:
            await query.answer("Invalid action.", show_alert=True)
            return
        try:
            group_id = int(parts[1])
        except ValueError:
            await query.answer("Invalid group.", show_alert=True)
            return

        action = parts[2]
        with _connect() as db:
            row = db.execute(
                "SELECT title, drip_mode, is_approved FROM groups WHERE id = ?", (group_id,)
            ).fetchone()

        if row is None or row["drip_mode"] is None:
            await query.answer('Saved destination not found.', show_alert=True)
            return

        if action == "stop":
            from app.services.drip_engine import cancel_drip
            with _connect() as db:
                db.execute("UPDATE groups SET drip_enabled = 0 WHERE id = ?", (group_id,))
                db.commit()
            cancel_drip(group_id)
            await query.answer("Drip stopped.")
            await query.edit_message_text(
                f"🛑 *Drip Practice stopped*\n\nGroup: {str(row['title'] or group_id)}\n"
                "Saved group/topic destination is preserved.",
                parse_mode="Markdown",
            )
            return

        if action == "custom":
            if not row["is_approved"]:
                await query.answer(
                    'ELISHA is no longer approved in this group.',
                    show_alert=True,
                )
                return
            context.user_data["drip_custom_group_id"] = group_id
            await query.answer()
            await query.edit_message_text(
                f"⏱️ *Custom Drip Interval*\n\nGroup: {str(row['title'] or group_id)}\n\n"
                "Enter the interval in minutes (1–1440).\n"
                "Example: `10` = har 10 minute.\n\n"
                "Cancel: /cancel",
                parse_mode="Markdown",
            )
            return

    await query.answer("Unknown selection.", show_alert=True)


async def handle_drip_custom_time_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or (not _elisha_is_owner(user.id)):
        return

    group_id = context.user_data.get("drip_custom_group_id")
    if group_id is None:
        return

    raw = (msg.text or "").strip()
    if raw.lower() in {"/cancel", "cancel"}:
        context.user_data.pop("drip_custom_group_id", None)
        await msg.reply_text("Custom interval cancelled.")
        return

    try:
        minutes = int(raw)
    except ValueError:
        await msg.reply_text('Please send numbers only: 1–1440 minutes. Cancel: /cancel')
        return

    if not 1 <= minutes <= 1440:
        await msg.reply_text('Interval must be between 1 and 1440 minutes.')
        return

    _ensure_columns()
    with _connect() as db:
        row = db.execute(
            "SELECT title, drip_mode, is_approved FROM groups WHERE id = ?", (int(group_id),)
        ).fetchone()
        if (row is None or row["drip_mode"] is None
                or not row["is_approved"]):
            context.user_data.pop("drip_custom_group_id", None)
            await msg.reply_text('Saved destination not found. Please configure /setdript inside the group first.')
            return
        # Only toggle enabled; preserve drip_mode and drip_thread_id.
        db.execute("UPDATE groups SET drip_enabled = 1 WHERE id = ? AND is_approved = 1", (int(group_id),))
        db.commit()

    from app.services.drip_engine import start_drip
    try:
        start_drip(context.bot, int(group_id), interval_seconds=minutes * 60)
    except Exception as exc:
        with _connect() as db:
            db.execute("UPDATE groups SET drip_enabled = 0 WHERE id = ?", (int(group_id),))
            db.commit()
        await msg.reply_text(
            f"❌ Failed to start Drip: {type(exc).__name__}: {exc}\n"
            "Saved destination preserve hai."
        )
        return

    context.user_data.pop("drip_custom_group_id", None)
    await msg.reply_text(
        f"✅ Drip Practice enabled!\n\nGroup: {str(row['title'] or group_id)}\n"
        f"⏱️ Interval: {minutes} minute(s)\nSaved destination unchanged hai."
    )

async def handle_drip_config_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    if not query or not query.message:
        return

    chat = query.message.chat

    # Bot owner OR Telegram group admin can change Drip destination.
    user = update.effective_user
    is_owner = bool(user and _elisha_is_owner(user.id))

    if not is_owner and not await _is_admin(update, context):
        await query.answer(
            'Only group admins or the bot owner can modify this setting.',
            show_alert=True,
        )
        return

    if chat.type not in ("group", "supergroup"):
        await query.answer('Please run /setdript inside a group.', show_alert=True)
        return

    await query.answer()
    _ensure_columns()

    data = query.data or ""

    if data == "dripcfg_cancel":
        await query.edit_message_text("🙂‍↔️ Drip configuration cancelled.")
        return

    if data == "dripcfg_general":
        mode = "general"
        thread_id = None
        title = "📚 General"
    elif data.startswith("dripcfg_topic:"):
        raw_thread_id = data.split(":", 1)[1]

        if raw_thread_id == "0":
            await query.edit_message_text(
                "🙂‍↔️ Particular Topic ke liye `/setdript` "
                "Run this inside a Forum Topic."
            )
            return

        mode = "topic"
        thread_id = int(raw_thread_id)
        title = f"🎯 Topic ID: {thread_id}"
    else:
        return

    with _connect() as db:
        cursor = db.execute(
            """
            UPDATE groups
            SET drip_enabled = 1,
                drip_mode = ?,
                drip_thread_id = ?
            WHERE id = ?
            """,
            (mode, thread_id, chat.id),
        )
        db.commit()
        saved = cursor.rowcount > 0

    if not saved:
        await query.edit_message_text(
            "⚠️ This group is not registered in the bot's database yet.\n\n"
            'initialize or approve the bot in the group first, then run /setdript again.'
        )
        return

    await query.edit_message_text(
        "✅ **Drip destination saved!**\n\n"
        f"📍 Destination: {title}\n"
        "🩸 Status: Enabled\n\n"
        "DM se quiz send karne par future Drip engine "
        "isi saved destination ko use karega.\n\n"
        "Use `/stopdript` to stop.",
        parse_mode="Markdown",
    )


from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.group import Group
from app.models.bot_message import BotMessage
from app.handlers.manual_message import _get_current_approved_groups

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


async def delete_bot_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or (not _elisha_is_owner(q.from_user.id)):
        return

    groups = await _get_current_approved_groups(context)

    buttons = [
        [InlineKeyboardButton(g.title[:50], callback_data=f"delmsg_group:{g.id}")]
        for g in groups
    ]
    buttons.append([InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="delmsg_cancel")])

    await q.edit_message_text(
        "🗑️ <b>Delete Bot Message</b>\n\nSelect Group:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def delete_bot_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or (not _elisha_is_owner(q.from_user.id)):
        return

    chat_id = int(q.data.split(":", 1)[1])

    async with SessionLocal() as session:
        result = await session.execute(
            select(BotMessage)
            .where(BotMessage.chat_id == chat_id)
            .order_by(BotMessage.created_at.desc())
            .limit(20)
        )
        messages = list(result.scalars().all())

    if not messages:
        return await q.edit_message_text(
            "🗑️ <b>Delete Bot Message</b>\n\n"
            "🙂‍↔️ No tracked bot messages found."
        )

    buttons = []
    for msg in messages:
        text = (msg.text or "Media / message").replace("\n", " ")
        label = f"🗑️ {text[:45]}"
        buttons.append([
            InlineKeyboardButton(
                label,
                callback_data=f"delmsg:{msg.id}",
            )
        ])

    buttons.append([
        InlineKeyboardButton("⬅️ Back", callback_data="delete_bot_message")
    ])

    await q.edit_message_text(
        "🗑️ <b>Select tracked bot message</b>\n\n"
        f"Group: <b>{messages[0].chat_title}</b>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def delete_bot_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or (not _elisha_is_owner(q.from_user.id)):
        return

    db_id = int(q.data.split(":", 1)[1])

    async with SessionLocal() as session:
        result = await session.execute(
            select(BotMessage).where(BotMessage.id == db_id)
        )
        msg = result.scalar_one_or_none()

        if msg is None:
            return await q.answer("🙂‍↔️ Message not found.", show_alert=True)

        try:
            await context.bot.delete_message(
                chat_id=msg.chat_id,
                message_id=msg.message_id,
            )
        except Exception as exc:
            error_text = str(exc).lower()

            # If Telegram says the message is already gone, remove the
            # stale tracking record. For other failures, keep the record.
            already_gone = (
                "message to delete not found" in error_text
                or "message_id_invalid" in error_text
            )
            if not already_gone:
                print(f"⚠️ Delete bot message failed: {exc}")
                await q.answer(
                    "🙂‍↔️ Telegram could not delete the message. "
                    "Tracking record was kept.",
                    show_alert=True,
                )
                return

            print(
                f"ℹ️ Tracked message was already deleted: "
                f"{msg.chat_id}/{msg.message_id}"
            )

        await session.delete(msg)
        await session.commit()

    try:
        await q.edit_message_text(
            "✅ <b>Tracked bot message removed.</b>",
            parse_mode="HTML",
        )
    except Exception as exc:
        if "Message is not modified" not in str(exc):
            raise


async def delete_bot_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q:
        await q.answer()
        await q.edit_message_text("🙂‍↔️ Delete cancelled.")

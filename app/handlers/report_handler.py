from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone, timedelta
from html import escape as html_escape

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, filters

from app.db.session import SessionLocal

IST = timezone(timedelta(hours=5, minutes=30))
OWNER_ID = 8949872235

CREATE_REPORT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS group_report_settings (
    chat_id INTEGER PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


async def _ensure_report_table(session) -> None:
    await session.execute(text(CREATE_REPORT_TABLE_SQL))


async def is_report_enabled(chat_id: int) -> bool:
    try:
        async with SessionLocal() as session:
            await _ensure_report_table(session)
            row = (
                await session.execute(
                    text("SELECT enabled FROM group_report_settings WHERE chat_id = :cid"),
                    {"cid": int(chat_id)},
                )
            ).first()
            await session.commit()
            return True if row is None else bool(row[0])
    except Exception:
        return True


async def set_report_enabled(chat_id: int, enabled: bool) -> bool:
    val = 1 if enabled else 0
    async with SessionLocal() as session:
        await _ensure_report_table(session)
        await session.execute(
            text(
                """
                INSERT INTO group_report_settings (chat_id, enabled, updated_at)
                VALUES (:cid, :en, CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id) DO UPDATE SET
                    enabled = excluded.enabled,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {"cid": int(chat_id), "en": val},
        )
        await session.commit()
    return bool(val)


def _msg_link(chat, message_id: int) -> str | None:
    if not chat or not message_id:
        return None
    username = getattr(chat, "username", None)
    if username:
        return f"https://t.me/{username}/{message_id}"
    cid = str(chat.id)
    if cid.startswith("-100"):
        return f"https://t.me/c/{cid[4:]}/{message_id}"
    return None


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user or chat.type not in ("group", "supergroup"):
        return

    if not await is_report_enabled(chat.id):
        return

    now_ts = datetime.now(timezone.utc).timestamp()
    cd_key = f"report_cd:{chat.id}"
    last_ts = context.application.bot_data.get(cd_key, 0)
    if now_ts - last_ts < 30:
        return
    context.application.bot_data[cd_key] = now_ts

    caller_name = html_escape(user.full_name or user.first_name or "Member")
    caller_link = f'<a href="tg://user?id={user.id}">{caller_name}</a>'

    reason = " ".join(context.args or []).strip()
    target_msg = message
    reported_line = ""

    if message.reply_to_message:
        rep = message.reply_to_message
        target_msg = rep
        if rep.from_user:
            rname = html_escape(rep.from_user.full_name or rep.from_user.first_name or "Member")
            reported_line = f'🎯 <b>Reported user:</b> <a href="tg://user?id={rep.from_user.id}">{rname}</a> (<code>{rep.from_user.id}</code>)\n'
        rep_text = (rep.text or rep.caption or "").strip()
        if not reason and rep_text:
            reason = rep_text

    if not reason:
        reason = "Needs an admin to take a look."
    matter_html = html_escape(reason[:800])

    group_text = (
        "🚩 <b>Report sent to admins!</b> 🚨\n"
        f"🙋 {caller_link} requested admin help:\n\n"
        "📌 <b>The matter</b>\n"
        f"<blockquote>{matter_html}</blockquote>\n\n"
        "🔔 Admins have been notified in DM — please take a look 🌸"
    )
    try:
        await message.reply_text(group_text, parse_mode="HTML")
    except Exception:
        pass

    ist_time = datetime.now(IST).strftime("%-d %b, %-I:%M %p IST")
    group_title = html_escape(chat.title or str(chat.id))
    dm_text = (
        f"🚩 <b>Report / Need Help in {group_title} · {ist_time}</b>\n"
        f"👤 <b>From:</b> {caller_link} (<code>{user.id}</code>)\n"
        f"{reported_line}\n"
        "📌 <b>The matter:</b>\n"
        f"<blockquote>{matter_html}</blockquote>"
    )

    msg_url = _msg_link(chat, target_msg.message_id)
    row1 = []
    if msg_url:
        row1.append(InlineKeyboardButton("🔗 OPEN MESSAGE", url=msg_url))
    row1.append(
        InlineKeyboardButton(
            "🙋 I'LL HANDLE THIS",
            callback_data=f"repdm:{chat.id}:handle:{target_msg.message_id}:{user.id}",
        )
    )
    dm_markup = InlineKeyboardMarkup(
        [
            row1,
            [
                InlineKeyboardButton(
                    "🟢 DISMISS",
                    callback_data=f"repdm:{chat.id}:dismiss:{target_msg.message_id}",
                )
            ],
        ]
    )

    recipient_ids = {OWNER_ID}
    try:
        admins = await context.bot.get_chat_administrators(chat.id)
        for adm in admins:
            if adm.user and not adm.user.is_bot:
                recipient_ids.add(adm.user.id)
    except Exception:
        pass

    for uid in recipient_ids:
        try:
            await context.bot.send_message(
                chat_id=uid,
                text=dm_text,
                parse_mode="HTML",
                reply_markup=dm_markup,
                disable_web_page_preview=True,
            )
        except Exception:
            continue


async def report_dm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    parts = query.data.split(":")
    action = parts[2] if len(parts) > 2 else ""
    actor = html_escape(query.from_user.full_name or query.from_user.first_name or "Admin")

    if action == "handle":
        await query.answer("Marked as handled by you.")
        try:
            base = query.message.text_html or query.message.text or ""
            await query.edit_message_text(
                f"{base}\n\n✅ <b>Handled by {actor}</b>",
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        except Exception:
            pass
    elif action == "dismiss":
        await query.answer("Report dismissed.")
        try:
            await query.message.delete()
        except Exception:
            try:
                await query.edit_message_reply_markup(reply_markup=None)
            except Exception:
                pass


def register_report_handlers(application) -> None:
    application.add_handler(
        CommandHandler("report", report_command, filters=filters.ChatType.GROUPS),
        group=-14,
    )
    application.add_handler(
        CallbackQueryHandler(report_dm_callback, pattern=r"^repdm:"),
        group=-14,
    )


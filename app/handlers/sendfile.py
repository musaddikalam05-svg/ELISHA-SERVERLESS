from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import json
import sqlite3
import asyncio
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

OWNER_ID = int(os.getenv("OWNER_ID", "0"))
DB_PATH = Path(__file__).resolve().parents[2] / "sendfile.db"

_SEND_LOCK = asyncio.Lock()


def _db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS destinations (
            chat_id INTEGER NOT NULL,
            thread_id INTEGER NOT NULL DEFAULT 0,
            title TEXT NOT NULL,
            PRIMARY KEY (chat_id, thread_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS topic_names (
            chat_id INTEGER NOT NULL,
            thread_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            PRIMARY KEY (chat_id, thread_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS queue (
            position INTEGER PRIMARY KEY,
            message_id INTEGER NOT NULL UNIQUE
        )
    """)
    conn.commit()
    return conn


def _get_setting(key, default=""):
    with _db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ).fetchone()
        return row["value"] if row else default


def _set_setting(key, value):
    with _db() as conn:
        conn.execute(
            "INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )


def _queue():
    with _db() as conn:
        rows = conn.execute(
            "SELECT message_id FROM queue ORDER BY position"
        ).fetchall()
        return [int(r["message_id"]) for r in rows]


def _keyboard():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ SENT", callback_data="sf:send"),
        InlineKeyboardButton("🗑 Clear Batch", callback_data="sf:clear"),
    ]])


async def _destination_keyboard(context):
    with _db() as conn:
        rows = conn.execute(
            "SELECT chat_id,thread_id,title FROM destinations "
            "ORDER BY chat_id, thread_id"
        ).fetchall()

    buttons = []
    membership_cache = {}
    bot_id = (await context.bot.get_me()).id

    for row in rows:
        chat_id = int(row["chat_id"])
        thread_id = int(row["thread_id"])
        saved_title = row["title"] or ""

        # Verify membership once per group, even if it has many topics.
        if chat_id not in membership_cache:
            try:
                member = await context.bot.get_chat_member(
                    chat_id=chat_id,
                    user_id=bot_id,
                )
                status = getattr(member, "status", None)

                membership_cache[chat_id] = (
                    status in ("creator", "administrator", "member")
                    or (
                        status == "restricted"
                        and getattr(member, "is_member", False)
                    )
                )
            except Exception as exc:
                membership_cache[chat_id] = False
                print(
                    "DESTINATION_MEMBERSHIP_CHECK_FAILED:",
                    chat_id, repr(exc), flush=True,
                )

        if not membership_cache[chat_id]:
            continue

        # Verify that a saved forum topic still exists.
        # General topic (thread_id=0) does not need this check.
        if thread_id:
            try:
                await context.bot.send_chat_action(
                    chat_id=chat_id,
                    action="typing",
                    message_thread_id=thread_id,
                )
            except Exception as exc:
                error_text = str(exc).lower()

                # Only hide topics when Telegram explicitly says
                # that the message thread does not exist.
                deleted_topic_errors = (
                    "message thread not found",
                    "thread not found",
                    "topic not found",
                )

                if any(error in error_text for error in deleted_topic_errors):
                    print(
                        "DESTINATION_TOPIC_DELETED:",
                        chat_id, thread_id, repr(exc), flush=True,
                    )
                    continue

                # A closed topic or an uncertain API error is not
                # sufficient evidence that the topic was deleted.
                print(
                    "DESTINATION_TOPIC_CHECK_UNCERTAIN:",
                    chat_id, thread_id, repr(exc), flush=True,
                )

        try:
            chat_info = await context.bot.get_chat(chat_id)
            group_title = chat_info.title or str(chat_id)
        except Exception as exc:
            print(
                "SENDFILE_GET_CHAT_FAILED:",
                chat_id, repr(exc), flush=True,
            )
            group_title = (
                saved_title.split(" • ", 1)[0]
                if " • " in saved_title else f"Group {chat_id}"
            )

        with _db() as conn:
            cached = conn.execute(
                "SELECT title FROM topic_names WHERE chat_id=? AND thread_id=?",
                (chat_id, thread_id),
            ).fetchone()

        if thread_id == 0:
            topic_title = "General"
        elif cached and cached["title"]:
            topic_title = cached["title"]
        elif " • " in saved_title:
            topic_title = saved_title.split(" • ", 1)[1]
        else:
            topic_title = saved_title or f"Topic {thread_id}"

        display_title = f"{group_title} • {topic_title}"
        buttons.append([InlineKeyboardButton(
            f"📍 {display_title}"[:60],
            callback_data=f"sf:dest:{chat_id}:{thread_id}",
        )])

    if not buttons:
        return None

    return InlineKeyboardMarkup(buttons)


async def sendfile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not user or (not _elisha_is_owner(user.id)):
        return

    if not chat or chat.type not in ("group", "supergroup"):
        await message.reply_text(
            "Send /Sendfile in that forum topic of the group "
            "that you want to set as the destination."
        )
        return

    thread_id = message.message_thread_id or 0

    topic_label = " ".join(context.args).strip() if context.args else ""

    if not topic_label and thread_id:
        with _db() as conn:
            cached = conn.execute(
                "SELECT title FROM topic_names WHERE chat_id=? AND thread_id=?",
                (chat.id, thread_id),
            ).fetchone()
        if cached:
            topic_label = cached["title"]

    if not topic_label:
        topic_label = "General" if not thread_id else f"Topic {thread_id}"

    group_title = chat.title or str(chat.id)
    destination_title = f"{group_title} • {topic_label}"

    with _db() as conn:
        conn.execute(
            "INSERT INTO destinations(chat_id,thread_id,title) "
            "VALUES(?,?,?) ON CONFLICT(chat_id,thread_id) "
            "DO UPDATE SET title=excluded.title",
            (chat.id, thread_id, destination_title),
        )

    _set_setting("active_destination", f"{chat.id}:{thread_id}")

    await message.reply_text(
        f"✅ Destination saved!\n"
        f"Destination: {destination_title}\n\n"
        'Now send /Sendingon in DM to start collecting messages.'
    )



async def destinations_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    if not update.effective_user or (not _elisha_is_owner(update.effective_user.id)):
        return

    keyboard = await _destination_keyboard(context)
    if not keyboard:
        await update.effective_message.reply_text(
            'currently koi destination saved is not available. '
            "Group ke forum topic mein /Sendfile likho."
        )
        return

    await update.effective_message.reply_text(
        "📍 Select destination topic:",
        reply_markup=keyboard,
    )


async def destination_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    if not query or not query.from_user or (not _elisha_is_owner(query.from_user.id)):
        if query:
            await query.answer("Not authorized.", show_alert=True)
        return

    parts = (query.data or "").split(":")
    if len(parts) != 4:
        await query.answer("Invalid destination.", show_alert=True)
        return

    chat_id, thread_id = int(parts[2]), int(parts[3])

    with _db() as conn:
        row = conn.execute(
            "SELECT 1 FROM destinations WHERE chat_id=? AND thread_id=?",
            (chat_id, thread_id),
        ).fetchone()

    if not row:
        await query.answer("Destination not found.", show_alert=True)
        return

    _set_setting("active_destination", f"{chat_id}:{thread_id}")
    await query.answer("Destination selected!")
    await query.edit_message_text(
        f"✅ Destination selected.\nGroup ID: {chat_id}\n"
        f"Topic ID: {thread_id}"
    )


async def _update_batch_card(context, note=""):
    ids = _queue()
    active = _get_setting("active_destination", "")
    collecting = _get_setting("collecting", "0") == "1"

    if len(ids) >= 1000:
        collecting = False
        _set_setting("collecting", "0")

    if len(ids) >= 1000:
        collection_text = "PAUSED — batch full"
    else:
        collection_text = "ON" if collecting else "OFF"

    text = (
        f"📦 Batch Ready: {len(ids)}/1000 messages\n"
        f"📍 Destination: {'Selected' if active else 'Not selected'}\n"
        f"📥 Collection: {collection_text}"
    )

    if note:
        text += f"\n\n{note}"

    text += "\n\nPress SENT when you want to copy this batch."

    status_id = _get_setting("status_message_id", "")

    if status_id:
        try:
            await context.bot.edit_message_text(
                chat_id=OWNER_ID,
                message_id=int(status_id),
                text=text,
                reply_markup=_keyboard() if ids else None,
            )
            return
        except Exception:
            _set_setting("status_message_id", "")

    msg = await context.bot.send_message(
        chat_id=OWNER_ID,
        text=text,
        reply_markup=_keyboard() if ids else None,
    )
    _set_setting("status_message_id", str(msg.message_id))


async def sending_on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat

    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        return

    if len(_queue()) >= 1000:
        _set_setting("collecting", "0")
        await _update_batch_card(
            context, "⚠️ Batch full. Press SENT to send it."
        )
        return

    _set_setting("collecting", "1")
    await _update_batch_card(
        context, "Forward messages here to add them to this batch."
    )


async def sending_off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat

    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        return

    _set_setting("collecting", "0")
    await _update_batch_card(
        context, "Collection stopped. Pending messages are preserved."
    )


async def collect_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat

    if (
        not user or (not _elisha_is_owner(user.id))
        or not chat or chat.type != "private"
        or not message or message.message_id is None
        or _get_setting("collecting", "0") != "1"
    ):
        return

    if (
        message.effective_attachment is None
        and not message.text
        and not message.caption
    ):
        return

    with _db() as conn:
        existing = conn.execute(
            "SELECT 1 FROM queue WHERE message_id=?",
            (message.message_id,),
        ).fetchone()

        if existing:
            return

        count = conn.execute(
            "SELECT COUNT(*) AS n FROM queue"
        ).fetchone()["n"]

        if count >= 1000:
            _set_setting("collecting", "0")
            return

        conn.execute(
            "INSERT INTO queue(position, message_id) VALUES(?, ?)",
            (count + 1, message.message_id),
        )

    ids = _queue()

    if len(ids) >= 1000:
        _set_setting("collecting", "0")

    await _update_batch_card(context)


async def batch_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query

    if not query or not query.from_user or (not _elisha_is_owner(query.from_user.id)):
        if query:
            await query.answer("Not authorized.", show_alert=True)
        return

    if query.data not in ("sf:send", "sf:clear"):
        await query.answer()
        return

    if _SEND_LOCK.locked():
        await query.answer("Batch already processing.", show_alert=True)
        return

    async with _SEND_LOCK:
        if query.data == "sf:clear":
            with _db() as conn:
                conn.execute("DELETE FROM queue")

            _set_setting("collecting", "0")
            await query.answer("Batch cleared.")
            await _update_batch_card(context, "Batch cleared.")
            return

        ids = _queue()

        if not ids:
            await query.answer("Batch empty.", show_alert=True)
            await _update_batch_card(context)
            return

        active = _get_setting("active_destination", "")
        if not active:
            await query.answer("Select a destination first.", show_alert=True)
            keyboard = _destination_keyboard()
            if keyboard:
                await query.message.reply_text(
                    "📍 Choose destination:", reply_markup=keyboard
                )
            return

        try:
            chat_id, thread_id = map(int, active.split(":"))
        except (ValueError, TypeError):
            await query.answer("Invalid destination.", show_alert=True)
            return

        # One click sends at most the next 100 queued messages.
        chunk = ids[:100]
        _set_setting("collecting", "0")
        await query.answer("Sending next 100-message batch...")

        try:
            await context.bot.copy_messages(
                chat_id=chat_id,
                from_chat_id=OWNER_ID,
                message_ids=chunk,
                message_thread_id=thread_id or None,
            )
        except Exception as exc:
            # Keep the queue unchanged. Check the destination before retrying,
            # because Telegram may have partially delivered an uncertain request.
            await _update_batch_card(
                context,
                f"⚠️ Send result uncertain for this batch. "
                f"Queue preserved ({len(ids)} messages remain).\n"
                "Check the destination before pressing SENT again.\n"
                f"Error: {str(exc)[:250]}",
            )
            return

        # Delete only the IDs in the confirmed successful chunk.
        with _db() as conn:
            conn.executemany(
                "DELETE FROM queue WHERE message_id=?",
                [(message_id,) for message_id in chunk],
            )

            # Keep positions compact and ordered for the remaining messages.
            remaining = conn.execute(
                "SELECT message_id FROM queue ORDER BY position"
            ).fetchall()
            conn.execute("DELETE FROM queue")
            conn.executemany(
                "INSERT INTO queue(position, message_id) VALUES(?, ?)",
                [
                    (index, int(row["message_id"]))
                    for index, row in enumerate(remaining, start=1)
                ],
            )

        remaining_count = len(_queue())

        if remaining_count:
            await _update_batch_card(
                context,
                f"✅ Sent {len(chunk)} messages.\n"
                f"📦 Remaining: {remaining_count}\n"
                "Press SENT again to send the next 100.",
            )
        else:
            await _update_batch_card(
                context,
                f"🎉 All messages sent! Last batch: {len(chunk)} messages.\n"
                "Use /Sendingon to start a new batch.",
            )


async def forum_topic_event(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    chat = update.effective_chat

    if not message or not chat:
        return

    created = message.forum_topic_created
    edited = message.forum_topic_edited

    print(
        "SENDFILE_TOPIC_EVENT:",
        "chat_id=", chat.id,
        "chat_type=", chat.type,
        "message_id=", message.message_id,
        "thread_id=", message.message_thread_id,
        "created=", repr(created),
        "edited=", repr(edited),
        flush=True,
    )

    if chat.type != "supergroup":
        return

    if created:
        topic_name = created.name
    elif edited:
        topic_name = edited.name
    else:
        return

    thread_id = message.message_thread_id
    if thread_id is None or not topic_name:
        print(
            "SENDFILE_TOPIC_EVENT_SKIPPED:",
            "thread_id=", thread_id,
            "topic_name=", repr(topic_name),
            flush=True,
        )
        return

    with _db() as conn:
        conn.execute(
            "INSERT INTO topic_names(chat_id, thread_id, title) VALUES(?,?,?) "
            "ON CONFLICT(chat_id, thread_id) "
            "DO UPDATE SET title=excluded.title",
            (chat.id, thread_id, topic_name),
        )

        group_title = chat.title or str(chat.id)
        conn.execute(
            "UPDATE destinations SET title=? "
            "WHERE chat_id=? AND thread_id=?",
            (f"{group_title} • {topic_name}", chat.id, thread_id),
        )

    print(
        "SENDFILE_TOPIC_SAVED:",
        chat.id, thread_id, repr(topic_name),
        flush=True,
    )

def register_sendfile_handlers(application: Application):
    # Learn topic names when Telegram reports topic creation or renaming.
    application.add_handler(
        MessageHandler(
            filters.ChatType.SUPERGROUP
            & (
                filters.StatusUpdate.FORUM_TOPIC_CREATED
                | filters.StatusUpdate.FORUM_TOPIC_EDITED
            ),
            forum_topic_event,
        ),
        group=-6,
    )

    # Group/topic registration
    application.add_handler(
        CommandHandler("sendfile", sendfile_command),
        group=-5,
    )

    # Private controls
    application.add_handler(
        CommandHandler("sendingon", sending_on, filters=filters.ChatType.PRIVATE),
        group=-5,
    )
    application.add_handler(
        CommandHandler("sendingoff", sending_off, filters=filters.ChatType.PRIVATE),
        group=-5,
    )
    application.add_handler(
        CommandHandler("destinations", destinations_command, filters=filters.ChatType.PRIVATE),
        group=-5,
    )

    application.add_handler(
        CallbackQueryHandler(destination_callback, pattern=r"^sf:dest:"),
        group=-5,
    )
    application.add_handler(
        CallbackQueryHandler(batch_callback, pattern=r"^sf:(?:send|clear)$"),
        group=-5,
    )

    # Collect ordinary DM content, including forwarded messages and media.
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & ~filters.COMMAND,
            collect_message,
        ),
        group=5,
    )


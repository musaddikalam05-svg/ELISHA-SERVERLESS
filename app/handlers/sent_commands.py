from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import logging
import os
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
)
from telegram.error import RetryAfter
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

from app.handlers.sendfile import _db

OWNER_ID = int(os.getenv("OWNER_ID", "0"))
INTERVAL = 5
FONT_PATH = (
    "/data/data/com.termux/files/usr/share/fonts/"
    "TTF/DejaVuSans-Bold.ttf"
)

CHOOSE_DESTINATION, ENTER_TOPIC, ENTER_CONTENT = range(3)
logger = logging.getLogger(__name__)


def parse_items(text):
    """Parse numbered lines; unnumbered input is one item."""
    text = (text or "").strip()
    if not text:
        return []

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    numbered = [
        re.match(r"^\s*\d+\s*[.)]\s*(.+?)\s*$", line)
        for line in lines
    ]

    if len(lines) > 1 and all(numbered):
        return [match.group(1).strip() for match in numbered]

    return [text]


def destination_keyboard():
    with _db() as conn:
        rows = conn.execute(
            "SELECT chat_id, thread_id, title "
            "FROM destinations ORDER BY title COLLATE NOCASE"
        ).fetchall()

    buttons = []
    for row in rows:
        title = str(row["title"])[:45]
        buttons.append([
            InlineKeyboardButton(
                f"📍 {title}",
                callback_data=(
                    f"sent:dest:{row['chat_id']}:{row['thread_id']}"
                ),
            )
        ])

    return InlineKeyboardMarkup(buttons) if buttons else None


async def start_sent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not user or (not _elisha_is_owner(user.id)):
        if message:
            await message.reply_text("⛔ Not authorized.")
        return ConversationHandler.END

    if not update.effective_chat or update.effective_chat.type != "private":
        await message.reply_text('Please send this command in my private DM.')
        return ConversationHandler.END

    keyboard = destination_keyboard()
    if not keyboard:
        await message.reply_text(
            'Koi saved destination not found. first group/topic mein '
            "save a destination first using /sendfile."
        )
        return ConversationHandler.END

    context.user_data["sent_mode"] = (
        "card" if (message.text or "").split()[0].lower().split("@")[0]
        == "/sentcard" else "text"
    )

    await message.reply_text(
        '📍 Select a group/topic:',
        reply_markup=keyboard,
    )
    return CHOOSE_DESTINATION


async def choose_destination(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    if not query or not query.from_user or (not _elisha_is_owner(query.from_user.id)):
        if query:
            await query.answer("Not authorized.", show_alert=True)
        return ConversationHandler.END

    try:
        _, _, chat_id, thread_id = query.data.split(":")
        chat_id, thread_id = int(chat_id), int(thread_id)
    except (ValueError, AttributeError):
        await query.answer("Invalid destination.", show_alert=True)
        return CHOOSE_DESTINATION

    with _db() as conn:
        row = conn.execute(
            "SELECT title FROM destinations WHERE chat_id=? AND thread_id=?",
            (chat_id, thread_id),
        ).fetchone()

    if not row:
        await query.answer("Destination not found.", show_alert=True)
        return ConversationHandler.END

    context.user_data["sent_destination"] = {
        "chat_id": chat_id,
        "thread_id": thread_id,
        "title": row["title"],
    }

    await query.answer("Destination selected.")
    await query.edit_message_text(
        f"✅ Selected: {row['title']}\n"
        f"Group ID: {chat_id}\n"
        f"Saved topic ID: {thread_id}\n\n"
        "Now enter the topic ID.\n"
        "Send 0 for the General topic."
    )
    return ENTER_TOPIC


async def receive_topic(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    if not message or not message.text:
        await message.reply_text('Please enter the Topic ID as a number.')
        return ENTER_TOPIC

    try:
        thread_id = int(message.text.strip())
        if thread_id < 0:
            raise ValueError
    except ValueError:
        await message.reply_text(
            '⚠️ Please enter a valid non-negative Topic ID (General = 0).'
        )
        return ENTER_TOPIC

    destination = context.user_data.get("sent_destination")
    if not destination:
        await message.reply_text('Destination missing. Please run the command again.')
        return ConversationHandler.END

    chat_id = destination["chat_id"]

    with _db() as conn:
        row = conn.execute(
            "SELECT title FROM destinations WHERE chat_id=? AND thread_id=?",
            (chat_id, thread_id),
        ).fetchone()

    if not row:
        await message.reply_text(
            '⚠️ Ye topic is group ke saved destinations mein not found.\n'
            'Group ke topic mein /sendfile chala kar use first save karo.'
        )
        return ENTER_TOPIC

    destination["thread_id"] = thread_id
    destination["title"] = row["title"]

    await message.reply_text(
        f"✅ Destination: {row['title']}\n\n"
        'Now send the content.\n\n'
        "Single item:\n"
        "GOOD MORNING\n\n"
        "Multiple items:\n"
        "1. GOOD MORNING\n"
        "2. AND EVERYONE\n"
        "3. HAVE A NICE DAY\n\n"
        "Multiple numbered items will cycle every 5 seconds.\n"
        "You can cancel with /cancel."
    )
    return ENTER_CONTENT


def make_image(text):
    if not Path(FONT_PATH).is_file():
        raise FileNotFoundError("DejaVuSans-Bold.ttf font missing.")

    image = Image.new("RGB", (1600, 900), "black")
    draw = ImageDraw.Draw(image)

    # Wrap long content to keep it inside the card.
    words = text.split()
    lines = []
    current = ""
    font = ImageFont.truetype(FONT_PATH, 120)

    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= 1450:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)

    if not lines:
        lines = [text]

    while font.size > 28:
        spacing = 18
        boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
        widths = [box[2] - box[0] for box in boxes]
        heights = [box[3] - box[1] for box in boxes]
        total_height = sum(heights) + spacing * (len(lines) - 1)

        if max(widths, default=0) <= 1480 and total_height <= 800:
            break

        font = ImageFont.truetype(FONT_PATH, font.size - 5)

    boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    heights = [box[3] - box[1] for box in boxes]
    total_height = sum(heights) + 18 * (len(lines) - 1)
    y = (900 - total_height) // 2

    for line, box, height in zip(lines, boxes, heights):
        width = box[2] - box[0]
        x = (1600 - width) // 2 - box[0]
        draw.text((x, y - box[1]), line, fill="white", font=font)
        y += height + 18

    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    output.name = "sentcard.png"
    return output


async def cycle_message(
    context: ContextTypes.DEFAULT_TYPE,
    destination: dict,
    items: list,
    mode: str,
):
    chat_id = destination["chat_id"]
    thread_id = destination["thread_id"]
    message = None
    index = 0

    try:
        if mode == "card":
            message = await context.bot.send_photo(
                chat_id=chat_id,
                message_thread_id=thread_id or None,
                photo=make_image(items[0]),
            )
        else:
            message = await context.bot.send_message(
                chat_id=chat_id,
                message_thread_id=thread_id or None,
                text=items[0],
            )

        logger.info(
            "Sent %s message_id=%s chat_id=%s thread_id=%s",
            mode, message.message_id, chat_id, thread_id,
        )

        if len(items) == 1:
            return

        index = 1
        while True:
            await asyncio.sleep(INTERVAL)

            try:
                if mode == "card":
                    await context.bot.edit_message_media(
                        chat_id=chat_id,
                        message_id=message.message_id,
                        media=InputMediaPhoto(media=make_image(items[index])),
                    )
                else:
                    await context.bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=message.message_id,
                        text=items[index],
                    )

                logger.info("Cycle displayed item %s/%s", index + 1, len(items))
                index = (index + 1) % len(items)

            except RetryAfter as exc:
                await asyncio.sleep(float(exc.retry_after) + 1)

            except asyncio.CancelledError:
                raise

            except Exception:
                logger.exception("Sent cycle stopped after an edit error.")
                return

    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Unable to send/cycle destination content.")


async def receive_content(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    message = update.effective_message
    user = update.effective_user

    if not user or (not _elisha_is_owner(user.id)) or not message or not message.text:
        return ENTER_CONTENT

    items = parse_items(message.text)
    if not items:
        await message.reply_text('Content is empty. Please send it again.')
        return ENTER_CONTENT

    destination = context.user_data.get("sent_destination")
    mode = context.user_data.get("sent_mode")

    if not destination or mode not in ("text", "card"):
        await message.reply_text('Session expired or missing. Please run the command again.')
        return ConversationHandler.END

    if any(len(item) > 4000 for item in items):
        await message.reply_text(
            '⚠️ Keep each text item under 4000 characters.'
        )
        return ENTER_CONTENT

    # One item is sent once; multiple items cycle in the background.
    if len(items) == 1:
        try:
            if mode == "card":
                sent = await context.bot.send_photo(
                    chat_id=destination["chat_id"],
                    message_thread_id=destination["thread_id"] or None,
                    photo=make_image(items[0]),
                )
            else:
                sent = await context.bot.send_message(
                    chat_id=destination["chat_id"],
                    message_thread_id=destination["thread_id"] or None,
                    text=items[0],
                )

            await message.reply_text(
                f"✅ Sent once.\nMessage ID: {sent.message_id}"
            )
        except Exception as exc:
            logger.exception("Single send failed.")
            await message.reply_text(
                f"❌ Send failed: {str(exc)[:250]}"
            )
        return ConversationHandler.END

    task_key = f"sent_cycle_{destination['chat_id']}_{destination['thread_id']}"
    old_task = context.application.bot_data.get(task_key)

    if old_task and not old_task.done():
        await message.reply_text(
            "⚠️ Is group/topic mein ek cycle already running hai. "
            'use /Sentstop first.'
        )
        return ConversationHandler.END

    task = context.application.create_task(
        cycle_message(context, destination, items, mode),
        name=task_key,
    )
    context.application.bot_data[task_key] = task

    await message.reply_text(
        f"✅ Cycle started!\n"
        f"Mode: {mode.upper()}\n"
        f"Items: {len(items)}\n"
        f"Interval: {INTERVAL} seconds\n"
        'Use /Sentstop to stop.'
    )
    return ConversationHandler.END


async def cancel_sent(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_message:
        await update.effective_message.reply_text("❎ Cancelled.")
    return ConversationHandler.END


async def stop_sent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message

    if not user or (not _elisha_is_owner(user.id)) or not update.effective_chat:
        return
    if update.effective_chat.type != "private":
        return

    count = 0
    for key, task in list(context.application.bot_data.items()):
        if key.startswith("sent_cycle_") and isinstance(task, asyncio.Task):
            if not task.done():
                task.cancel()
                count += 1

    await message.reply_text(
        f"🛑 Stop requested for {count} running cycle(s)."
        if count else 'No active cycle found.'
    )


def register_sent_handlers(application: Application):
    conversation = ConversationHandler(
        entry_points=[
            CommandHandler("senttext", start_sent, filters=filters.ChatType.PRIVATE),
            CommandHandler("sentcard", start_sent, filters=filters.ChatType.PRIVATE),
        ],
        states={
            CHOOSE_DESTINATION: [
                CallbackQueryHandler(
                    choose_destination, pattern=r"^sent:dest:-?\d+:\d+$"
                )
            ],
            ENTER_TOPIC: [
                MessageHandler(
                    filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                    receive_topic,
                )
            ],
            ENTER_CONTENT: [
                MessageHandler(
                    filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
                    receive_content,
                )
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_sent, filters=filters.ChatType.PRIVATE),
        ],
        allow_reentry=True,
        name="sent_commands_conversation",
        persistent=False,
        per_message=False,
    )

    application.add_handler(conversation, group=-5)
    application.add_handler(
        CommandHandler("sentstop", stop_sent, filters=filters.ChatType.PRIVATE),
        group=-5,
    )


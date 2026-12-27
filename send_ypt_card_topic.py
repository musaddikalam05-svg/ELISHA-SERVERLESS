import asyncio
import os
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram import ReplyParameters
from telegram.ext import Application

# Load .env
env_file = Path(__file__).resolve().parent / ".env"

if env_file.exists():
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(
            key.strip(),
            value.strip().strip('"').strip("'")
        )

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("TOKEN")
)

if not TOKEN:
    raise SystemExit("ERROR: Bot token .env mein nahi mila.")

CHAT_ID = -1004424008724
TARGET_MESSAGE_ID = 252

YPT_LINK = (
    "https://link.yeolpumta.com/"
    "P3R5cGU9Z3JvdXBJbnZpdGUmaWQ9NzQyMTQ5Nw=="
)

CARD = "👑 𝚈𝙿𝚃 • 𝚂𝙲𝙷𝙾𝙻𝙰𝚁'𝚂 𝙺𝙸𝙽𝙶𝙳𝙾𝙼\n⚡ 𝙽𝙴𝙴𝚃 𝟸𝟶𝟸𝟽 • 𝚂𝚃𝚄𝙳𝚈 𝙼𝙾𝙳𝙴\n\n<blockquote>⚡ 𝚂𝚃𝙰𝚃𝚄𝚂: 𝙶𝚁𝙸𝙽𝙳𝙸𝙽𝙶\n🎯 𝙼𝙸𝚂𝚂𝙸𝙾𝙽: 𝙽𝙴𝙴𝚃 𝟸𝟶𝟸𝟽\n🔛 𝙼𝙾𝙳𝙴: 𝙵𝙾𝙲𝚄𝚂 𝙾𝙽</blockquote>\n<blockquote>⏳ 𝚃𝚁𝙰𝙲𝙺 𝚈𝙾𝚄𝚁 𝙷𝙾𝚄𝚁𝚂\n📈 𝙻𝙴𝚅𝙴𝙻 𝚄𝙿 𝙳𝙰𝙸𝙻𝚈</blockquote>\n<blockquote>📚 𝚂𝚃𝚄𝙳𝚈 𝚃𝙾𝙶𝙴𝚃𝙷𝙴𝚁\n🚀 𝙶𝚁𝙾𝚆 𝚃𝙾𝙶𝙴𝚃𝙷𝙴𝚁\n🏆 𝙰𝙲𝙷𝙸𝙴𝚅𝙴 𝚃𝙾𝙶𝙴𝚃𝙷𝙴𝚁</blockquote>\n⚡ 𝙲𝙾𝙽𝙽𝙴𝙲𝚃 𝚃𝙾 𝚈𝙿𝚃 ⚡"
REGISTER_URL = (
    "https://t.me/Musaddik_ELSH_BOT?start=ypt_register"
)

KEYBOARD = InlineKeyboardMarkup([
    [
        InlineKeyboardButton(
            "📝 REGISTER",
            url=REGISTER_URL,
            style="success",
        ),
    ]
])

async def main():
    app = Application.builder().token(TOKEN).build()

    async with app:
        # Reply to the target message so Telegram can route
        # the card into the same forum topic.
        sent = await app.bot.send_message(
            chat_id=CHAT_ID,
            text=CARD,
            parse_mode="HTML",
            reply_markup=KEYBOARD,
            reply_parameters=ReplyParameters(
                message_id=TARGET_MESSAGE_ID,
                allow_sending_without_reply=False,
            ),
            disable_web_page_preview=True,
        )

        print(f"CARD SENT: message_id={sent.message_id}")
        print(f"THREAD ID: {sent.message_thread_id}")

        try:
            await app.bot.pin_chat_message(
                chat_id=CHAT_ID,
                message_id=sent.message_id,
                disable_notification=True,
            )
            print("SUCCESS: Card pinned!")
        except Exception as exc:
            print(f"CARD SENT, BUT PIN FAILED: {exc}")

if __name__ == "__main__":
    asyncio.run(main())

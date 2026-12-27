import asyncio
import os
from pathlib import Path
from datetime import datetime, timedelta

from dotenv import load_dotenv
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from apscheduler.schedulers.asyncio import AsyncIOScheduler

load_dotenv(Path.cwd() / ".env")

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("TOKEN")
)

CHAT_ID = -1004424008724
TARGET_URL = "https://t.me/c/4424008724/252"

KEYBOARD = InlineKeyboardMarkup([
    [
        InlineKeyboardButton(
            text="SHARE MY DAILY TARGET",
            url=TARGET_URL,
            style="primary",
        )
    ]
])

MESSAGE = """📢 <u><b>✦ DAILY ACCOUNTABILITY ✦</b></u>

Dear Aspirants, 💗

Let's stay consistent and accountable in our preparation. ✨

<u><b>▸ DAILY TARGET</b></u>
<blockquote expandable>Share your daily study target in the DAILY TARGET topic and sincerely try to complete it. Your progress can motivate others, too. 💗</blockquote>

<u><b>▸ SCREEN TIME</b></u>
<blockquote expandable>If you cannot share your target, share your study device's screen time. Reflect on whether your habits are taking you closer to your goal or distracting you from it. 🍂</blockquote>

<u><b>▸ FIX A TIME</b></u>
Share your target or screen time at the same time every day.

<u><b>▸ RESPONSE FORMAT</b></u>
<blockquote expandable>📅 Date:
🎯 Today's Target:
✓ Completed: Yes / Partially / No

📱 If unable to share target:
Study Screen Time: ___</blockquote>

💗 <u><b>Small steps. Consistent efforts. Bigger goals. ✨</b></u>"""


async def main():
    if not TOKEN:
        raise RuntimeError("Bot token not found in .env")

    async with Bot(TOKEN) as bot:

        async def send_announcement():
            # Retry temporary network failures; avoid retrying permanent API errors.
            from telegram.error import NetworkError, TimedOut
            for attempt in range(1, 4):
                try:
                    msg = await bot.send_message(
                        chat_id=CHAT_ID,
                        text=MESSAGE,
                        parse_mode="HTML",
                        reply_markup=KEYBOARD,
                    )
                    print(
                        f"✅ Sent | ID: {msg.message_id} | Button attached",
                        flush=True,
                    )
                    return
                except (NetworkError, TimedOut) as exc:
                    print(
                        f"⚠️ Network failure (attempt {attempt}/3): {exc}",
                        flush=True,
                    )
                    if attempt < 3:
                        await asyncio.sleep(attempt * 5)
                except Exception as exc:
                    print(f"❌ Send failed: {exc}", flush=True)
                    return

            print("❌ All 3 send attempts failed.", flush=True)

        scheduler = AsyncIOScheduler()
        scheduler.add_job(
            send_announcement,
            trigger="interval",
            hours=2,
            next_run_time=datetime.now() + timedelta(hours=2),
            id="daily_accountability_every_2_hours",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.start()

        print("✅ Scheduler started: every 2 hours", flush=True)
        print("🔗 Button: SHARE MY DAILY TARGET", flush=True)
        print("📌 Pinning disabled", flush=True)

        await send_announcement()

        try:
            await asyncio.Event().wait()
        finally:
            scheduler.shutdown(wait=False)


if __name__ == "__main__":
    asyncio.run(main())

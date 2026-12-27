import asyncio
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from telegram.ext import Application

from send_ypt_card_topic import (
    TOKEN,
    CHAT_ID,
    TARGET_MESSAGE_ID,
    CARD,
    KEYBOARD,
)

IST = ZoneInfo("Asia/Kolkata")
SEND_TIME = time(hour=10, minute=0, tzinfo=IST)


def next_run():
    now = datetime.now(IST)
    target = datetime.combine(now.date(), SEND_TIME)

    if target <= now:
        target += timedelta(days=1)

    return target


async def send_and_pin(app):
    print(
        f"[{datetime.now(IST).isoformat()}] Sending YPT card...",
        flush=True,
    )

    # Reply to message 252 to route the card to its topic.
    sent = await app.bot.send_message(
        chat_id=CHAT_ID,
        text=CARD,
            parse_mode="HTML",
        reply_markup=KEYBOARD,
        reply_parameters={
            "message_id": TARGET_MESSAGE_ID,
            "allow_sending_without_reply": False,
        },
        disable_web_page_preview=True,
    )

    print(
        f"Card sent: message_id={sent.message_id}, "
        f"thread_id={sent.message_thread_id}",
        flush=True,
    )

    try:
        await app.bot.pin_chat_message(
            chat_id=CHAT_ID,
            message_id=sent.message_id,
            disable_notification=True,
        )
        print("SUCCESS: Card pinned!", flush=True)

    except Exception as exc:
        print(f"PIN FAILED: {exc}", flush=True)


async def main():
    app = Application.builder().token(TOKEN).build()

    async with app:
        print("SCHOLAR'S KINGDOM YPT scheduler started.", flush=True)
        print("Schedule: Every day at 10:00 AM IST.", flush=True)

        while True:
            target = next_run()
            now = datetime.now(IST)
            delay = (target - now).total_seconds()

            print(
                f"Next send: {target.isoformat()}",
                flush=True,
            )

            await asyncio.sleep(delay)

            try:
                await send_and_pin(app)

            except Exception as exc:
                print(
                    f"SEND FAILED: {type(exc).__name__}: {exc}",
                    flush=True,
                )

            # Avoid accidentally sending twice in the same minute
            # if the process resumes immediately after a delay.
            await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(main())

import asyncio
import json
from datetime import datetime, timedelta, time
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import Bot
from telegram.error import TelegramError

from send_ypt_card_topic import TOKEN, CHAT_ID, CARD, KEYBOARD

TZ = ZoneInfo("Asia/Kolkata")
INTERVAL_MINUTES = 60

STATE_FILE = Path("ypt_general_last_message.json")


def is_active(dt):
    # Send cards from 8 AM until 1 AM
    return dt.hour >= 8 or dt.hour < 1


def should_delete_previous(dt):
    # Delete the previous tracked card between 8 AM and 3 PM inclusive
    return time(8, 0) <= dt.timetz().replace(tzinfo=None) <= time(15, 0)


def next_slot(now):
    current = now.replace(second=0, microsecond=0)

    minutes_to_add = INTERVAL_MINUTES - (
        current.minute % INTERVAL_MINUTES
    )
    target = current + timedelta(minutes=minutes_to_add)

    if not is_active(target):
        target = target.replace(
            hour=8, minute=0, second=0, microsecond=0
        )
        if target <= now:
            target += timedelta(days=1)

    return target


def load_last_message_id():
    try:
        data = json.loads(STATE_FILE.read_text())
        return data.get("message_id")
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def save_last_message_id(message_id):
    STATE_FILE.write_text(
        json.dumps({"message_id": message_id})
    )


async def main():
    print("🚀 YPT General Scheduler Started")
    print("⏰ Every 1 hour | 08:00 AM – 01:00 AM IST")
    print("🗑️ Previous-card deletion: 08:00 AM – 03:00 PM IST")
    print("📌 Pinning: OFF")

    last_message_id = load_last_message_id()

    if last_message_id:
        print(f"📌 Loaded previous message ID: {last_message_id}")

    async with Bot(token=TOKEN) as bot:
        while True:
            now = datetime.now(TZ)
            target = next_slot(now)
            wait_seconds = max(0, (target - now).total_seconds())

            print(
                f"⏳ Next card: {target.strftime('%d-%m-%Y %I:%M %p')} IST"
            )
            await asyncio.sleep(wait_seconds)

            send_time = datetime.now(TZ)

            try:
                if should_delete_previous(send_time) and last_message_id:
                    try:
                        await bot.delete_message(
                            chat_id=CHAT_ID,
                            message_id=last_message_id,
                        )
                        print(
                            f"🗑️ Previous card deleted: {last_message_id}"
                        )
                    except TelegramError as e:
                        print(f"⚠️ Previous card could not be deleted: {e}")

                message = await bot.send_message(
                    chat_id=CHAT_ID,
                    text=CARD,
                    reply_markup=KEYBOARD,
                    parse_mode="HTML",
                )

                last_message_id = message.message_id
                save_last_message_id(last_message_id)

                print(
                    f"✅ Card sent | ID: {last_message_id} | "
                    f"{send_time.strftime('%d-%m-%Y %I:%M:%S %p')} IST"
                )

            except Exception as e:
                print(f"❌ Send failed: {e}")

            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())

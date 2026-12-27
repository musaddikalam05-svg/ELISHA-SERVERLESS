import os
import asyncio
from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv()

api_id = int(os.environ["TG_API_ID"])
api_hash = os.environ["TG_API_HASH"]
session = os.environ.get("TG_SESSION_NAME", "elisha_moderation")

async def main():
    client = TelegramClient(session, api_id, api_hash)

    await client.start()

    me = await client.get_me()

    print()
    print("================================")
    print("✅ TELETHON LOGIN SUCCESS")
    print(f"👤 Account: {me.first_name or ''}")
    print(f"🆔 ID: {me.id}")
    print(f"🔹 Username: @{me.username}" if me.username else "🔹 Username: none")
    print("================================")

    await client.disconnect()

asyncio.run(main())

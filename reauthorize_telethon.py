import asyncio
import os
from pathlib import Path
from getpass import getpass
from dotenv import load_dotenv
from telethon import TelegramClient

async def main():
    root = Path(__file__).resolve().parent
    load_dotenv(root / ".env.rebranding")

    api_id = int(os.environ["TG_API_ID"])
    api_hash = os.environ["TG_API_HASH"]
    session_name = os.getenv(
        "TG_SESSION_NAME", "elisha_user_scan"
    )

    session_path = Path(session_name)
    if not session_path.is_absolute():
        session_path = root / session_path

    if session_path.suffix == ".session":
        session_path = session_path.with_suffix("")

    client = TelegramClient(
        str(session_path), api_id, api_hash
    )

    try:
        await client.connect()

        if await client.is_user_authorized():
            print("Already authorized!")
        else:
            print("Starting Telegram authorization...")

            await client.start(
                phone=lambda: input(
                    "Telegram phone (+91...): "
                ),
                code_callback=lambda: input(
                    "Telegram login code: "
                ),
                password=lambda: getpass(
                    "Telegram 2FA password (if enabled): "
                ),
            )

        me = await client.get_me()

        print("\nLOGIN SUCCESSFUL")
        print("Account ID:", me.id)
        print("Account name:", me.first_name)
        print("Is bot:", me.bot)

        if me.bot:
            print("WARNING: This is a bot account, not a personal account.")

    except Exception as e:
        print("LOGIN FAILED:", type(e).__name__, str(e))

    finally:
        if client.is_connected():
            await client.disconnect()

asyncio.run(main())

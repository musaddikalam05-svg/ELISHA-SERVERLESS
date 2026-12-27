import os

from dotenv import load_dotenv


load_dotenv()


BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set.")

# ELISHA Multi-Owner Export
from app.config.owners import OWNER_ID, OWNER_IDS, PRIMARY_OWNER_ID, get_owner_ids, is_owner_user

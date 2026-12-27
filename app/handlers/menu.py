from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio

from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from app.handlers.group_access import request_menu_access
from app.handlers.menu_pro_studio import (
    build_pro_menu_keyboard,
    build_pro_menu_text,
    collect_live_snapshot_sync,
)

OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


def build_main_menu(is_owner: bool = False) -> InlineKeyboardMarkup:
    """Return the Ultra-Pro /menu keyboard (preserves all original ELISHA callbacks)."""
    return build_pro_menu_keyboard(is_owner=is_owner)


async def menu_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.effective_message is None or update.effective_user is None:
        return

    # Require owner approval before allowing normal users into /menu.
    has_access = await request_menu_access(update, context)
    if not has_access:
        return

    is_owner = update.effective_user.id in OWNER_IDS
    snap = await asyncio.to_thread(collect_live_snapshot_sync)

    await update.effective_message.reply_text(
        build_pro_menu_text(is_owner=is_owner, snap=snap),
        reply_markup=build_main_menu(is_owner=is_owner),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )

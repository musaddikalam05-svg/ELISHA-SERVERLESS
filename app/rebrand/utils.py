"""
utils.py — small shared helpers. Deliberately minimal: this bot only
needs an owner check and a couple of list-pagination helpers for the
key-management commands, not Annie's full utility surface.
"""

import math

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from app.rebrand import config
DEFAULT_PAGE_SIZE = 10


def is_owner(user_id: int) -> bool:
    """The only source of truth for who can control this bot — group
    admin status on Telegram means nothing here, only OWNER_IDS from
    .env grants access, in groups and in DMs alike."""
    return user_id in config.OWNER_IDS


def paginate_items(lines: list, page: int, per_page: int = DEFAULT_PAGE_SIZE):
    total_pages = max(1, math.ceil(len(lines) / per_page))
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    return lines[start:start + per_page], page, total_pages


def build_list_page(
    lines: list,
    callback_prefix: str,
    page: int = 0,
    per_page: int = DEFAULT_PAGE_SIZE,
    header: str = "",
    empty_text: str = "Nothing to show yet.",
):
    """Builds (text, InlineKeyboardMarkup) for one page of a text list.
    See Annie's utils.py for the original, fuller version this is
    trimmed from (no main-menu button here — this bot has no menu)."""
    if not lines:
        return header + ("\n\n" if header else "") + empty_text, None

    page_lines, page, total_pages = paginate_items(lines, page, per_page)

    body = "\n".join(page_lines)
    footer = f"\n\n<i>Page {page + 1}/{total_pages}</i>"
    text = (header + "\n\n" if header else "") + body + footer

    if total_pages <= 1:
        return text, None

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"{callback_prefix}:{page - 1}"))
    nav_row.append(InlineKeyboardButton(f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("➡️ Next", callback_data=f"{callback_prefix}:{page + 1}"))

    return text, InlineKeyboardMarkup([nav_row])


def parse_page_callback(callback_data: str, callback_prefix: str) -> int:
    try:
        return int(callback_data.removeprefix(f"{callback_prefix}:"))
    except (ValueError, AttributeError):
        return 0

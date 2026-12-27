# -*- coding: utf-8 -*-
"""ELISHA Group Library Search (/books) — Group Vault Only, 100% English."""
from __future__ import annotations

import logging
import re

from telegram.ext import ApplicationHandlerStop

from app.handlers.book_hunter_handler import (
    run_books_ai_search,
    show_books_hub,
)
from app.services.book_hunter_ai import TARGET_CHAT_ID

logger = logging.getLogger(__name__)

SEARCH_PATTERN = re.compile(
    r"^\s*(?:/books(?:@\w+)?|@Musaddik_ELSH_BOT)(?:\s+(.*))?\s*$",
    re.IGNORECASE,
)


async def pdf_search_message(update, context):
    message = update.effective_message
    user = update.effective_user
    if not message or not message.text:
        return

    if message.chat_id != TARGET_CHAT_ID:
        return

    match = SEARCH_PATTERN.match(message.text)
    if not match:
        return

    query = (match.group(1) or "").strip()
    uid = int(user.id) if user else 0

    try:
        if not query:
            if message.text.lstrip().lower().startswith("/books"):
                await show_books_hub(message, context, user_id=uid)
                raise ApplicationHandlerStop
            return

        await run_books_ai_search(message, context, query, user_id=uid)
    except ApplicationHandlerStop:
        raise
    except Exception:
        logger.exception("Group /books search failed")
        await message.reply_text(
            "Unable to complete the PDF search right now. Please try again."
        )
        raise ApplicationHandlerStop

    raise ApplicationHandlerStop


async def pdf_search_page(update, context):
    """Legacy pdfpage: callback handler kept for older messages."""
    callback = update.callback_query
    if not callback:
        return
    await callback.answer(
        "This search session has expired. Please run /books again.",
        show_alert=True,
    )
    raise ApplicationHandlerStop

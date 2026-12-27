"""
handlers/groqkeys.py — /addgroqkey, /removegroqkey, /groqkeys: add or
remove Groq API keys live via DM, no .env edit or restart needed.
OWNER ONLY.

These are layered on top of whatever's already in .env (config.GROQ_API_KEYS)
— see groq_keys.py's module docstring. Keys added here take effect on the
very next Groq call from ANY caller (chat_ai.py's chatty replies,
intent_ai.py's NL action classifier), since both read the combined pool
fresh on every call rather than caching it at startup.

Deliberately DOES NOT touch .env or config.py at all — a key added here
lives only in the DB (see db.add_groq_key/remove_groq_key/get_groq_keys)
and disappears if removed the same way. Your original .env keys are
never affected by anything in this file.
"""

import asyncio
import os
import datetime
import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.rebrand import config
from app.rebrand import db
from app.rebrand.utils import is_owner, build_list_page, parse_page_callback
from app.rebrand.handlers import groq_keys

logger = logging.getLogger(__name__)

_PAGE_CB_PREFIX = "gqk:pg"


def _mask_key(key: str) -> str:
    """Never show a full key back, even to the owner in their own DM —
    Telegram message history/backups/screenshots are a real leak surface
    for something this sensitive. Shows just enough to identify which
    key is which (e.g. when deciding what to /removegroqkey)."""
    if len(key) <= 10:
        return "•" * len(key)
    return f"{key[:6]}{'•' * 6}{key[-4:]}"


async def add_groq_key_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/addgroqkey <key> — OWNER ONLY. Takes effect immediately, no restart."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    msg = update.effective_message
    args = msg.text.split()[1:]
    if len(args) != 1:
        await msg.reply_text("Usage: /addgroqkey <key>\n\n✨ Send it here in DM — I'll delete your message right after so it doesn't sit in chat history.")
        return

    new_key = args[0].strip()

    # A Groq key always starts with "gsk_" — a quick sanity check before
    # storing something that clearly isn't a Groq key at all (a pasted
    # Gemini key, a stray word, etc.).
    if not new_key.startswith("gsk_"):
        await msg.reply_text("🥺 That doesn't look like a Groq key (should start with \"gsk_\"). Double-check and try again.")
        return

    if new_key in groq_keys.get_combined_keys():
        await msg.reply_text("That key's already in my system (either from .env or added before).")
        return

    db.add_groq_key(new_key, added_by=user.id)
    env_count, db_count = groq_keys.key_source_counts()
    await msg.reply_text(
        f"✅ Added — <code>{_mask_key(new_key)}</code>\n\n"
        f"Now have {env_count + db_count} Groq key(s) total ({env_count} from .env, {db_count} added here). "
        f"Works immediately, no restart needed.",
        parse_mode="HTML",
    )

    # Delete the message containing the raw key right after, so it
    # doesn't linger in chat history/backups. Best-effort — DMs can't
    # always be deleted (e.g. if Telegram's deletion window has somehow
    # already passed), so a failure here is silent, not surfaced as an
    # error about the (already successful) key addition itself.
    try:
        await msg.delete()
    except Exception:
        pass


async def remove_groq_key_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/removegroqkey <key or masked-suffix> — OWNER ONLY. Only removes
    DB-added keys — a key that's in .env can't be removed this way (see
    module docstring: this file never touches .env). Matches either the
    full key or just its last 4+ characters, so the owner can copy the
    tail shown by /groqkeys without needing the full key on hand."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    msg = update.effective_message
    args = msg.text.split()[1:]
    if len(args) != 1:
        await msg.reply_text("Usage: /removegroqkey <key or last few characters>")
        return

    fragment = args[0].strip()
    db_keys = [row["api_key"] for row in db.get_groq_keys()]

    match = next((k for k in db_keys if k == fragment or k.endswith(fragment)), None)
    if not match:
        import config
        if any(k == fragment or k.endswith(fragment) for k in config.GROQ_API_KEYS):
            await msg.reply_text("🥺 That key is in your .env file, not something I can remove from here — edit .env directly for that one.")
            return
        await msg.reply_text("Couldn't find a matching key I added via DM. Check /groqkeys for what's there.")
        return

    db.remove_groq_key(match)
    await msg.reply_text(f"🚫 Removed — <code>{_mask_key(match)}</code>", parse_mode="HTML")

    try:
        await msg.delete()
    except Exception:
        pass


def _groqkeys_page(page: int = 0):
    db_rows = db.get_groq_keys()

    lines = []
    for i, key in enumerate(config.GROQ_API_KEYS, start=1):
        lines.append(f"• <code>{_mask_key(key)}</code>  <i>(.env #{i})</i>")
    for row in db_rows:
        when = datetime.datetime.fromtimestamp(row["added_at"]).strftime("%d %b %Y")
        lines.append(f"• <code>{_mask_key(row['api_key'])}</code>  <i>(added {when})</i>")

    header = f"🔑 <b>Groq keys</b> — {len(lines)} total\n━━━━━━━━━━━━━━━━━━━━"
    return build_list_page(
        lines,
        callback_prefix=_PAGE_CB_PREFIX,
        page=page,
        header=header,
        empty_text="No Groq keys configured at all — chatty AI and natural-language commands won't work until you add one.",
    )


async def groq_keys_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/groqkeys — OWNER ONLY. Lists every key (masked), from both .env
    and DB, paginated same as /blocklist."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    text, keyboard = _groqkeys_page(page=0)
    await update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def groq_keys_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if query is None or not user or not is_owner(user.id):
        return

    page = parse_page_callback(query.data, _PAGE_CB_PREFIX)
    text, keyboard = _groqkeys_page(page=page)
    await query.answer()
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)


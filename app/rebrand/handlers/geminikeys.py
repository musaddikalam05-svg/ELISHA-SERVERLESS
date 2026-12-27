"""
handlers/geminikeys.py — /addgeminikey, /removegeminikey, /geminikeys: add
or remove Gemini API keys live via DM, no .env edit or restart needed.
OWNER ONLY.

Same shape as groqkeys.py, with two real differences:
  1. No .env layer for Gemini (see gemini_keys.py's module docstring —
     no GEMINI_API_KEYS ever existed in this bot's .env), so every key
     shown/removed here came in via /addgeminikey. If a .env layer is
     ever added later, this file's listing/removal logic would need the
     same "is this one from .env" branch groqkeys.py already has — it's
     deliberately left out for now rather than pre-built for a layer
     that doesn't exist.
  2. /addgeminikey accepts MULTIPLE keys in one message (space- and/or
     newline-separated) — Gemini-only, added because bulk-provisioning
     several Gemini keys at once is common, and /addgroqkey's per-key
     "gsk_" prefix validation makes an equivalent batch mode a slightly
     different, separate change not made here.

Used by handlers/engagement.py's daily science-tidbit generator — see
that module for the actual Gemini call + Groq fallback. Until at least
one key is added here, the daily post falls back to the static
NEET_FACTS pool instead of failing outright.
"""

import datetime
import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.rebrand import db
from app.rebrand.utils import is_owner, build_list_page, parse_page_callback
from app.rebrand.handlers import gemini_keys

logger = logging.getLogger(__name__)

_PAGE_CB_PREFIX = "gmk:pg"


def _mask_key(key: str) -> str:
    """Same masking as groqkeys.py's _mask_key — never show a full key
    back, even to the owner in their own DM."""
    if len(key) <= 10:
        return "•" * len(key)
    return f"{key[:6]}{'•' * 6}{key[-4:]}"


async def add_gemini_key_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/addgeminikey <key> [key2] [key3] ... — OWNER ONLY. Takes effect
    immediately, no restart. Accepts MULTIPLE keys in one message —
    space and/or newline separated, any mix of both — so bulk-adding a
    batch of new keys doesn't need one command per key. A single key
    still works exactly as before; this is purely additive. No format
    prefix check (unlike /addgroqkey's "gsk_" check) — Google has been
    transitioning key formats (older keys start "AIza", newer ones can
    start "AQ." instead, both are valid against the real API), so a
    hardcoded prefix check here would risk rejecting a perfectly valid,
    newly-issued key. Just a basic non-empty/no-whitespace-WITHIN-a-key
    sanity check per key instead — GEMINI ONLY, by design (Groq's
    /addgroqkey deliberately keeps its single-key-only shape since it
    also validates a "gsk_" prefix per key, which is a slightly
    different flow not extended here)."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    msg = update.effective_message
    # split() with no args already splits on ANY whitespace run
    # (spaces, tabs, newlines) and collapses repeats — exactly what's
    # needed to accept keys separated by spaces, one-per-line, or a mix,
    # with no extra parsing beyond dropping the leading /addgeminikey
    # token itself.
    raw_keys = msg.text.split()[1:]
    if not raw_keys:
        await msg.reply_text(
            "Usage: /addgeminikey <key> [key2] [key3] ...\n\n"
            "✨ Send one key, or several at once (space- or newline-separated) — "
            "I'll delete your message right after so none of them sit in chat history."
        )
        return

    # De-dupe WITHIN the submitted batch itself (e.g. the same key pasted
    # twice by accident) while preserving first-seen order, before ever
    # touching the DB or the existing pool.
    seen_in_batch = set()
    candidates = []
    for k in raw_keys:
        k = k.strip()
        if k and k not in seen_in_batch:
            seen_in_batch.add(k)
            candidates.append(k)

    existing = set(gemini_keys.get_combined_keys())
    added, already_present = [], []
    for new_key in candidates:
        if new_key in existing:
            already_present.append(new_key)
            continue
        db.add_gemini_key(new_key, added_by=user.id)
        existing.add(new_key)  # keep this batch's own de-dupe check current as we go
        added.append(new_key)

    _, db_count = gemini_keys.key_source_counts()

    lines = []
    if added:
        lines.append(f"✅ Added {len(added)} key(s):")
        lines.extend(f"  • <code>{_mask_key(k)}</code>" for k in added)
    if already_present:
        lines.append(f"\n⚠️ Already in my system, skipped ({len(already_present)}):")
        lines.extend(f"  • <code>{_mask_key(k)}</code>" for k in already_present)
    lines.append(
        f"\nNow have {db_count} Gemini key(s) total. Works immediately, no restart needed."
    )
    text = "\n".join(lines)
    # Guard against Telegram's ~4096-char message limit on a very large
    # batch (each masked key line is short, but dozens of keys pasted at
    # once could still add up) — fall back to a compact summary instead
    # of letting reply_text fail outright on an oversized message.
    if len(text) > 3800:
        text = (
            f"✅ Added {len(added)} key(s), {len(already_present)} already present, "
            f"skipped.\n\nNow have {db_count} Gemini key(s) total. Works immediately, "
            f"no restart needed.\n\n<i>(Too many keys to list individually here — "
            f"check /geminikeys to see them all.)</i>"
        )
    await msg.reply_text(text, parse_mode="HTML")

    # Delete the message containing the raw key(s) right after, same
    # best-effort reasoning as add_groq_key_command.
    try:
        await msg.delete()
    except Exception:
        pass


async def remove_gemini_key_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/removegeminikey <key or masked-suffix> — OWNER ONLY. Matches
    either the full key or just its last 4+ characters, so the owner can
    copy the tail shown by /geminikeys without needing the full key on
    hand."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    msg = update.effective_message
    args = msg.text.split()[1:]
    if len(args) != 1:
        await msg.reply_text("Usage: /removegeminikey <key or last few characters>")
        return

    fragment = args[0].strip()
    db_keys = [row["api_key"] for row in db.get_gemini_keys()]

    match = next((k for k in db_keys if k == fragment or k.endswith(fragment)), None)
    if not match:
        await msg.reply_text("Couldn't find a matching key I added via DM. Check /geminikeys for what's there.")
        return

    db.remove_gemini_key(match)
    await msg.reply_text(f"🚫 Removed — <code>{_mask_key(match)}</code>", parse_mode="HTML")

    try:
        await msg.delete()
    except Exception:
        pass


def _geminikeys_page(page: int = 0):
    db_rows = db.get_gemini_keys()

    lines = []
    for row in db_rows:
        when = datetime.datetime.fromtimestamp(row["added_at"]).strftime("%d %b %Y")
        lines.append(f"• <code>{_mask_key(row['api_key'])}</code>  <i>(added {when})</i>")

    header = f"🔑 <b>Gemini keys</b> — {len(lines)} total\n━━━━━━━━━━━━━━━━━━━━"
    return build_list_page(
        lines,
        callback_prefix=_PAGE_CB_PREFIX,
        page=page,
        header=header,
        empty_text="No Gemini keys added yet — the daily science tidbit is using the static fallback pool until you /addgeminikey one.",
    )


async def gemini_keys_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/geminikeys — OWNER ONLY. Lists every key (masked), paginated
    same as /groqkeys."""
    user = update.effective_user
    if not user or not is_owner(user.id):
        return

    text, keyboard = _geminikeys_page(page=0)
    await update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def gemini_keys_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if query is None or not user or not is_owner(user.id):
        return

    page = parse_page_callback(query.data, _PAGE_CB_PREFIX)
    text, keyboard = _geminikeys_page(page=page)
    await query.answer()
    await query.edit_message_text(text, parse_mode="HTML", reply_markup=keyboard)

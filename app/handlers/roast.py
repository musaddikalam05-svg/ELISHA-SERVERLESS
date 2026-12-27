from __future__ import annotations

import asyncio
import random
import re
import time
from collections import deque

from telegram import Update
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    MessageHandler,
    filters,
)

from app.services.ai_provider_router import ask_ai


ROAST_ENABLED_KEY = "roast_enabled"
ROAST_STATE_KEY = "smart_roast_state"

CHAT_COOLDOWN_SECONDS = 45.0
USER_COOLDOWN_SECONDS = 75.0
REPLY_PROBABILITY = 0.30
RECENT_MESSAGE_LIMIT = 10
RECENT_ROAST_LIMIT = 8

def _is_group(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat and chat.type in {"group", "supergroup"})


def _is_owner(update: Update, context) -> bool:
    user = update.effective_user

    if not user:
        return False

    owner_ids = context.bot_data.get("owner_ids", set())
    return user.id in owner_ids


def _enabled(context, chat_id: int) -> bool:
    """Standalone legacy roast is opt-in and scoped to one group."""
    states = context.bot_data.setdefault(ROAST_ENABLED_KEY, {})
    if isinstance(states, bool):
        # Do not inherit the old implicit-ON default during migration.
        return False
    return bool(states.get(int(chat_id), False))


def _set_enabled(context, chat_id: int, enabled: bool) -> None:
    states = context.bot_data.setdefault(ROAST_ENABLED_KEY, {})
    if not isinstance(states, dict):
        states = {}
        context.bot_data[ROAST_ENABLED_KEY] = states
    states[int(chat_id)] = bool(enabled)


def _get_state(context, chat_id: int) -> dict:
    all_states = context.bot_data.setdefault(ROAST_STATE_KEY, {})

    state = all_states.setdefault(
        chat_id,
        {
            "messages": deque(maxlen=RECENT_MESSAGE_LIMIT),
            "roasts": deque(maxlen=RECENT_ROAST_LIMIT),
            "last_chat_roast": 0.0,
            "user_cooldowns": {},
        },
    )

    return state


def _display_name(user) -> str:
    if not user:
        return "Unknown"

    name = (user.full_name or user.first_name or "Member").strip()
    return re.sub(r"\s+", " ", name)[:80]


def _normalise_roast_address_forms(text: str) -> str:
    replacements = (
        (r"\btujhse\b", "tumse"),
        (r"\btujhe\b", "tumhe"),
        (r"\btune\b", "tumne"),
        (r"\btera\b", "tumhara"),
        (r"\bteri\b", "tumhari"),
        (r"\btere\b", "tumhare"),
        (r"\btu\b", "tum"),
        (r"\baapko\b", "tumhe"),
        (r"\baapka\b", "tumhara"),
        (r"\baapki\b", "tumhari"),
        (r"\baapke\b", "tumhare"),
        (r"\baapse\b", "tumse"),
        (r"\baap\b", "tum"),
    )
    for pattern, replacement in replacements:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text


def _clean_text(text: str, limit: int = 240) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()

    if len(text) > limit:
        return text[:limit] + "..."

    return text


def _save_recent_message(update: Update, context) -> dict | None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat or not message.text:
        return None

    state = _get_state(context, chat.id)

    item = {
        "name": _display_name(user),
        "user_id": user.id,
        "text": _clean_text(message.text),
    }

    state["messages"].append(item)
    return item


async def _is_elisha_trigger(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    message = update.effective_message

    if not message:
        return False

    text = message.text or ""

    # Direct call only: don't trigger merely because someone mentions Elisha in a story.
    if re.search(r"(?<!\w)@elisha(?:bot)?\b", text, re.IGNORECASE):
        return True
    if re.match(
        r"^\s*(?:(?:hey|hi|hello|oye|arey)\s+)?elisha\b(?:[\s,:!?…-]|$)",
        text,
        re.IGNORECASE,
    ):
        return True
    if re.search(r"(?:[,!?]\s*)elisha[?!….,\s]*$", text, re.IGNORECASE):
        return True

    # Replying directly to Elisha's Telegram message.
    replied = message.reply_to_message

    if not replied or not replied.from_user:
        return False

    try:
        bot_user = await context.bot.get_me()
        return replied.from_user.id == bot_user.id
    except Exception:
        return False


def _is_relevant(text: str, state: dict) -> bool:
    # Elisha mention/reply is already the main trigger.
    # Any meaningful current message can receive a contextual roast.
    # This prevents missing normal Hinglish conversations.
    return bool(text and text.strip())


def _can_roast(state: dict, user_id: int) -> bool:
    now = time.monotonic()

    if now - float(state.get("last_chat_roast", 0.0)) < CHAT_COOLDOWN_SECONDS:
        return False

    user_cooldowns = state.setdefault("user_cooldowns", {})
    last_user_roast = float(user_cooldowns.get(user_id, 0.0))

    if now - last_user_roast < USER_COOLDOWN_SECONDS:
        return False

    if random.random() > REPLY_PROBABILITY:
        return False

    state["last_chat_roast"] = now
    user_cooldowns[user_id] = now

    # Prevent unlimited growth of the per-user cooldown dictionary.
    if len(user_cooldowns) > 100:
        old_items = sorted(
            user_cooldowns.items(),
            key=lambda item: item[1],
            reverse=True,
        )[:50]
        state["user_cooldowns"] = dict(old_items)

    return True


def _recent_context(state: dict) -> str:
    messages = list(state["messages"])[-RECENT_MESSAGE_LIMIT:]

    if not messages:
        return "No recent messages available."

    lines = []

    for item in messages:
        lines.append(
            f"{item.get('name', 'Member')}: {item.get('text', '')}"
        )

    return "\n".join(lines)


def _recent_roasts(state: dict) -> str:
    roasts = list(state.get("roasts", []))

    if not roasts:
        return "No previous roast available."

    return "\n".join(f"- {item}" for item in roasts)


def _build_roast_prompt(
    current_name: str,
    current_text: str,
    recent_context: str,
    recent_roasts: str,
) -> str:
    return f"""
You are Elisha — the sharpest, deadpan savage Desi female roaster in a Telegram group.
Write ONLY in natural Indian Roman Hinglish (no Devanagari, no fancy Unicode fonts).
Use feminine Hindi grammar for yourself ("kar rahi hoon", "dekh rahi hoon", "bataungi").
Address the member with "tum / tumhe / tumhara / tumhari / tumse / tumne" ONLY (never tu/tera/aap).

CURRENT TARGET: {current_name}
THEIR MESSAGE: {current_text}

RECENT GROUP CHAT (background only — attack THEIR MESSAGE above, not an old topic):
{recent_context}

RECENT ROASTS (DO NOT repeat these jokes, openings, or angles):
{recent_roasts}

KHATARNAK ROAST RULES:
- Find the EXACT weak spot, fake flex, excuse, overconfidence, contradiction, or delusion in THEIR MESSAGE.
- Drop ONE razor-sharp, deadpan reality check that stings their ego right where it hurts ("dil pe lage") and makes the group burst out laughing.
- Keep it ice-cold and effortless — NEVER sound angry, preachy, or try-hard.
- ZERO softness: never add "just kidding", "mazaak tha", "haha", or apologies.
- Length: Strictly 1-2 killer lines (10-25 words MAX). Short surgical burns hit 10x harder than paragraphs.
- Emojis: 0-1 cold emoji max (💀 💅 🤨 🙄) — often zero emojis is even deadlier.
- Boundaries: Roast their ego/claim/excuse/logic/attitude ruthlessly with pure wit — no cheap vulgar gaalis, and never attack family, religion, disability, or genuine grief/distress. If they are genuinely distressed or asking for urgent help, reply warmly instead.
- Output ONLY the final roast line.
""".strip()

async def _generate_ai_roast(
    current_name: str,
    current_text: str,
    state: dict,
) -> str | None:
    prompt = _build_roast_prompt(
        current_name=current_name,
        current_text=current_text,
        recent_context=_recent_context(state),
        recent_roasts=_recent_roasts(state),
    )

    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                ask_ai,
                prompt,
                None,
                max_completion_tokens=220,
                temperature=0.88,
            ),
            timeout=6.0,
        )

        if not result:
            return None

        answer = re.sub(r"\s+", " ", str(result)).strip()
        answer = answer.strip("\"'`")
        answer = _normalise_roast_address_forms(answer)

        if not answer:
            return None

        if len(answer) > 350:
            answer = answer[:350].rsplit(" ", 1)[0] + "..."

        return answer

    except Exception:
        return None


async def roast_on_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update) or not _is_owner(update, context):
        return

    from app.services.group_ai_settings import is_group_ai_enabled
    if is_group_ai_enabled(update.effective_chat.id):
        _set_enabled(context, update.effective_chat.id, False)
        await update.effective_message.reply_text(
            "Chatty AI is already active. Use its RoastMode switch; "
            "the separate legacy roast sender stays OFF to prevent double replies."
        )
        return

    _set_enabled(context, update.effective_chat.id, True)
    await update.effective_message.reply_text(
        "🔥 Standalone Roast: ON for this group\\n"
        "Context: latest 10 messages · one situational roast at a time"
    )


async def roast_off_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update) or not _is_owner(update, context):
        return

    _set_enabled(context, update.effective_chat.id, False)

    await update.effective_message.reply_text(
        "🔕 ELSH SMART ROAST MODE: OFF"
    )


async def roast_status_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not _is_group(update) or not _is_owner(update, context):
        return

    from app.services.group_ai_settings import is_group_ai_enabled
    if is_group_ai_enabled(update.effective_chat.id):
        status = "PAUSED — Chatty AI handles group replies"
    else:
        status = "ON 🔥" if _enabled(context, update.effective_chat.id) else "OFF 🔕"

    await update.effective_message.reply_text(
        "🤖 ELSH STANDALONE ROAST STATUS\\n\\n"
        f"Status: {status}\\n"
        "Context: Latest 10 group messages\\n"
        "Scope: This group only\\n"
        "Controls: Owner only"
    )


async def roast_message_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not _is_group(update) or not _enabled(context, update.effective_chat.id):
        return

    # Chatty AI owns conversational replies whenever its text gate is ON.
    # This separate legacy roast engine must not send a second answer.
    from app.services.group_ai_settings import is_group_ai_enabled
    if is_group_ai_enabled(update.effective_chat.id):
        return

    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if user.is_bot or not message.text:
        return

    if message.text.startswith("/"):
        return

    # Save every eligible group message before trigger/member checks.
    # This keeps the recent conversation context updated continuously.
    state = _get_state(context, chat.id)

    current_item = _save_recent_message(update, context)

    if not current_item:
        return

    current_text = current_item["text"]

    try:
        member = await context.bot.get_chat_member(
            chat.id,
            user.id,
        )

        if member.status in {"administrator", "creator"}:
            return

    except Exception:
        # Context is already saved, so a membership-check failure
        # does not break recent-message collection.
        return

    # Roast only when Elisha is mentioned or directly replied to.
    if not await _is_elisha_trigger(update, context):
        return

    if not _is_relevant(current_text, state):
        return

    if not _can_roast(state, user.id):
        return

    ai_roast = await _generate_ai_roast(
        current_name=current_item["name"],
        current_text=current_text,
        state=state,
    )

    if not ai_roast:
        return

    roast = ai_roast
    state["roasts"].append(roast)

    try:
        await message.reply_text(
            roast,
            do_quote=True,
        )

    except Exception:
        return


def register_roast_handlers(application):
    application.add_handler(
        CommandHandler(
            "roaston",
            roast_on_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-20,
    )

    application.add_handler(
        CommandHandler(
            "roastoff",
            roast_off_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-20,
    )

    application.add_handler(
        CommandHandler(
            "roaststatus",
            roast_status_command,
            filters=filters.ChatType.GROUPS,
        ),
        group=-20,
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS
            & filters.TEXT
            & ~filters.COMMAND,
            roast_message_handler,
        ),
        group=10,
    )

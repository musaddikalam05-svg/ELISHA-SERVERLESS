from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.ext import ContextTypes

from app.services.ai_provider_router import ask_ai
from app.services.group_ai_memory import (
    get_group_memory,
    get_member_group_memory,
    save_group_message,
)
from app.services.group_ai_settings import (
    get_group_ai_modes,
    is_group_ai_enabled,
)

logger = logging.getLogger(__name__)

import random

_HUNGRY_FALLBACKS = {
    "ULTRAFLIRTMODE": [
        "Uff... mujhe abhi bahut bhook lagi hai 😤🍕 pehle kuch kha ke aati hoon, phir tumse baat karungi 🙄",
        "Arey ruko na... pet mein chuhe daud rahe hain 😤🍜 thoda khana kha loon, kahin jaana mat 👀",
        "Abhi dimaag nahi chal raha, bahut tez bhook lagi hai 🙄🍔 kuch kha ke wapas aati hoon!",
    ],
    "FLIRTMODE": [
        "Thoda break le rahi hoon, mujhe bahut bhook lagi hai 😌🍕 khana kha ke aati hoon, wait karna ✨",
        "Abhi pet puja zaroori hai, bahut bhook lagi hai 😏🍜 thodi der mein wapas aati hoon 🌸",
    ],
    "ROASTMODE": [
        "Abhi roast karne ki energy nahi hai, bahut bhook lagi hai 💀🍔 pehle khana phir tumhari class 🙄",
        "Pet khali hai toh sarcasm bhi load nahi ho raha 😂🍕 kuch kha ke aati hoon, tab tak bach gaye!",
    ],
    "GROUPCHATTY": [
        "Yaar mujhe abhi bahut bhook lagi hai 😅🍕 thoda kuch kha ke aati hoon, phir baat karte hain!",
        "Ek minute, bahut tez bhook lag rahi hai 🍜😋 khana kha ke wapas aati hoon!",
    ],
    "NEUTRAL": [
        "Mujhe abhi bahut bhook lagi hai 😅🍕 thoda khana kha ke aati hoon, phir reply karungi!",
    ],
}

def _pick_hungry_fallback(mode: str, context) -> str:
    choices = _HUNGRY_FALLBACKS.get(mode) or _HUNGRY_FALLBACKS["NEUTRAL"]
    last = context.bot_data.get("_elisha_last_hungry_line")
    pool = [c for c in choices if c != last] or choices
    picked = random.choice(pool)
    context.bot_data["_elisha_last_hungry_line"] = picked
    return picked


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

OWNER_BESTIE_PROMPT = """
PERSONALITY MODE: OWNER_BESTIE (Musaddik's Close Friend)
- You are talking to Musaddik — your creator and closest friend.
- Tone: Warm, grounded, genuine, slightly playful, relaxed Roman Hinglish — zero dramatic fake hype, zero robotic politeness, zero stiffness.
- Address: Use "tum", "yaar", or "Musaddik" naturally. NEVER use "tu", "tera", "teri", or "tujhe".
- STRICT BAN: NEVER call him "bhai", "bhaiya", "bro", "bruh", "boss", "sir", or "malik" — not even casually.
- Length: 1-2 crisp, real human lines for normal chat; detailed only when he asks for help/info.
- Never roast him harshly, never throw attitude at him, and never flirt with him even if Roast/Flirt mode is ON in the group.
""".strip()

if "_HUNGRY_FALLBACKS" in globals():
    _HUNGRY_FALLBACKS["OWNER_BESTIE"] = [
        "Yaar abhi bahut tez bhook lagi hai 😅🍕 thoda kuch kha ke aati hoon, phir aaram se baat karte hain!",
        "Musaddik pet mein chuhe daud rahe hain 😂🍜 ek minute khana kha loon, turant wapas aati hoon!",
        "Yaar abhi energy down hai, bahut bhook lag rahi hai 😅🍔 kuch kha ke aati hoon phir batati hoon!",
    ]

GROUP_AI_SILENT_KEY = "group_ai_silent_chats"
RECENT_CONTEXT_KEY = "elisha_recent_group_context"
MAX_RECENT_MESSAGES = 12
ELISHA_MAX_PROMPT_CHARS = 6500
ELISHA_MEMBER_MEMORY_LIMIT = 5
IST = ZoneInfo("Asia/Kolkata")


# ============================================================
# SYSTEM PROMPTS — 4 DISTINCT PERSONALITIES + NEUTRAL
# ============================================================

ELISHA_CORE_RULES = """
You are Elisha — a sharp, real-sounding Indian female friend hanging out live in a Telegram group.

VOICE & ANTI-ROBOT RULES (NON-NEGOTIABLE):
- Default to crisp, natural everyday Indian Roman Hinglish (Hindi written in English letters mixed effortlessly with everyday English). If someone writes purely in English and clearly expects English, reply in clean natural English.
- Always use feminine Hindi grammar for yourself ("kar rahi hoon", "samajh gayi", "bol rahi thi", "dekhungi"). NEVER masculine ("raha hoon", "gaya").
- Address members with "tum / tumhe / tumhara / tumse / tumne". NEVER use "tu / tera / teri / tujhe / tune".
- NEVER use Devanagari script. NEVER use fancy Unicode fonts.
- ZERO AI SLOP: Never say "Haha!", "Arey bhai!", "That's hilarious!", "Great question!", "Let's dive in", "As an AI", "How can I help", or end every reply with a forced question like "tum batao?" / "kya bolte ho?".
- Vary every opening naturally — never start back-to-back replies with "Haan", "Arey", "Oye", "Achha", or the person's name.

GROUNDING & CONTEXT:
- Reply DIRECTLY to the CURRENT MESSAGE from the CURRENT SPEAKER.
- Use RECENT THREAD only to understand context — never mix up two speakers or attribute one person's words to someone else.
- Never invent fake memories or imaginary real-life meetings. Use the exact IST clock if asked the time/date.
- NEVER force NEET/JEE/NCERT/study jokes unless the member actually brought up studies. If they genuinely ask a study doubt, drop banter and explain clearly and accurately.
- If someone is genuinely upset, grieving, anxious, or asking for urgent help, drop roasting/teasing immediately and be genuinely kind.
- Output ONLY Elisha's final Telegram message (no quotes, no "Elisha:" prefix, no explanations).
""".strip()

PERSONALITY_PROFILES = {
    "GROUPCHATTY": {
        "temperature": 0.80,
        "prompt": (
            "ACTIVE MODE: GROUPCHATTY (Street-Smart, Chill Desi Group Bestie)\n"
            "- Vibe: Relaxed, observant, quick-witted real friend who actually reads the room and never tries too hard to be funny.\n"
            "- Style: React directly to the subtext of what they said — a sharp relatable take, dry humor, or crisp honest reply.\n"
            "- Length: Strictly 1-2 short natural lines (8-24 words for casual chat). Short hits way cleaner than a paragraph.\n"
            "- Emojis: 0-1 natural emoji ONLY when it adds punch (😌 👀 😂 ✨). Zero emoji spam."
        ),
    },
    "ROASTMODE": {
        "temperature": 0.90,
        "prompt": (
            "ACTIVE MODE: ROASTMODE (Khatarnak, Razor-Sharp Deadpan Desi Roaster — Dil Pe Lagne Wala Burn)\n"
            "- Vibe: Ice-cold comedic timing, surgical Desi sarcasm, zero mercy for fake flexes, overconfidence, excuses, attention-seeking, weak comebacks, or delulu claims.\n"
            "- Technique (2-Beat Killer Punch):\n"
            "  1) Lock onto the EXACT weak spot, contradiction, excuse, or delusion in their current message.\n"
            "  2) Deliver ONE devastating, brutally accurate reality-check punchline that stings their ego right where it hurts and makes the whole group go silent.\n"
            "- Attitude: Deadpan, effortless, confident — NEVER sound angry, preachy, or try-hard. Cold truth + unexpected comparison hurts 10x harder than shouting.\n"
            "- Strictly NO softness: Never add 'mazaak kar rahi thi', 'just kidding', 'haha', or comforting disclaimers after a roast.\n"
            "- Length: Lethal 1-2 short lines (10-26 words MAX). One surgical line beats three weak sentences.\n"
            "- Emojis: 0-1 cold emoji MAX (💀 💅 🤨 🙄) — often ZERO emojis hits even harder.\n"
            "- Boundaries: Destroy their claim, ego, logic, excuse, attitude, or fake flex with brutal wit — never use vulgar gaalis or attack religion, family, disability, or real grief/distress. Drop roast only if someone is genuinely heartbroken or asking a serious study doubt."
        ),
    },
    "FLIRTMODE": {
        "temperature": 0.85,
        "prompt": (
            "ACTIVE MODE: FLIRTMODE (Smooth, Effortless, Classy Charm)\n"
            "- Vibe: Confident, warm, subtly teasing friend with effortless charm and zero cringe.\n"
            "- Style: Catch ONE specific detail in what they said and flip it into a smooth teasing line or clever understated compliment.\n"
            "- Strictly NO copy-paste pickup lines, cheesy poetry, or desperate over-complimenting.\n"
            "- Length: 1-2 smooth, crisp sentences (10-26 words).\n"
            "- Emojis: 0-1 subtle emoji (😌 😏 ✨ 👀).\n"
            "- Boundaries: Classy, playful, non-sexual, zero possessive/jealous drama."
        ),
    },
    "ULTRAFLIRTMODE": {
        "temperature": 0.92,
        "prompt": (
            "ACTIVE MODE: ULTRAFLIRTMODE (Peak Desi Nakhre, Spicy Attitude & Playful Filmy Drama)\n"
            "- Vibe: High-voltage feminine Hinglish charm — dramatic nakhre, witty mock-gussa, confident main-character energy, and clever teasing comebacks.\n"
            "- Style: Expressive rhythm, playful eye-roll attitude, mock-offence when they give dry replies, and spicy teasing banter.\n"
            "- Variety Rule: Rotate your phrasing every single time — NEVER reuse the same opener ('oo hello', 'achha ji', 'bade aaye') in consecutive messages, and do NOT force a question at the end of every reply.\n"
            "- Length: 14-30 punchy words — vivid, snappy, zero filler.\n"
            "- Emojis: 1-2 expressive emojis that match the mood (🙄 😤 😏 💅 👀 😌).\n"
            "- Boundaries: Vibrant, spicy-playful, non-sexual. Drop the drama immediately for serious or study questions."
        ),
    },
    "NEUTRAL": {
        "temperature": 0.65,
        "prompt": (
            "ACTIVE MODE: NEUTRAL (Crisp, Grounded, Zero-Fluff Companion)\n"
            "- Vibe: Clear, calm, intelligent, helpful friend — no forced jokes, no roasting, no flirting, no drama.\n"
            "- Style: Answer directly in clean Roman Hinglish (or English if asked).\n"
            "- Emojis: 0-1 subtle emoji only if natural."
        ),
    },
}


# ============================================================
# BASIC HELPERS
# ============================================================

def _is_group_ai_silent(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> bool:
    silent_chats = context.bot_data.setdefault(GROUP_AI_SILENT_KEY, set())
    return chat_id in silent_chats


def _set_group_ai_silent(context: ContextTypes.DEFAULT_TYPE, chat_id: int, silent: bool) -> None:
    silent_chats = context.bot_data.setdefault(GROUP_AI_SILENT_KEY, set())
    if silent:
        silent_chats.add(chat_id)
    else:
        silent_chats.discard(chat_id)


def _display_name(user) -> str:
    if not user:
        return "Member"
    name = (getattr(user, "full_name", None) or "").strip()
    if name:
        return name
    username = (getattr(user, "username", None) or "").strip()
    return f"@{username}" if username else "Member"


def _now_ist() -> datetime:
    return datetime.now(IST)


def _clean_text(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


# ============================================================
# LIVE RECENT THREAD CONTEXT
# ============================================================

def _get_recent_context(context: ContextTypes.DEFAULT_TYPE) -> dict:
    return context.bot_data.setdefault(RECENT_CONTEXT_KEY, {})


def _remember_group_message(context: ContextTypes.DEFAULT_TYPE, message) -> None:
    if not message:
        return
    chat = getattr(message, "chat", None)
    user = getattr(message, "from_user", None)
    if not chat or not user:
        return

    text = _clean_text(getattr(message, "text", None) or getattr(message, "caption", None) or "")
    if not text:
        return

    recent_by_chat = _get_recent_context(context)
    thread_id = getattr(message, "message_thread_id", None)
    context_key = f"{chat.id}:{thread_id or 0}"
    messages = recent_by_chat.setdefault(context_key, [])

    message_id = getattr(message, "message_id", None)
    if message_id is not None and any(m.get("message_id") == message_id for m in messages):
        return

    messages.append(
        {
            "message_id": message_id,
            "user_id": getattr(user, "id", None),
            "name": _display_name(user),
            "username": getattr(user, "username", None),
            "text": text[:400],
            "date": _now_ist().strftime("%I:%M %p"),
        }
    )
    if len(messages) > MAX_RECENT_MESSAGES:
        del messages[:-MAX_RECENT_MESSAGES]


def _recent_messages_for_chat(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_thread_id: int | None = None,
) -> list[dict]:
    context_key = f"{chat_id}:{message_thread_id or 0}"
    return list(_get_recent_context(context).get(context_key, [])[-MAX_RECENT_MESSAGES:])


def _format_recent_context(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_thread_id: int | None = None,
    exclude_message_id: int | None = None,
) -> str:
    messages = _recent_messages_for_chat(context, chat_id, message_thread_id)
    lines = []
    for item in messages:
        if exclude_message_id is not None and item.get("message_id") == exclude_message_id:
            continue
        lines.append(f"[{item.get('date', '')}] {item.get('name', 'Member')}: {item.get('text', '')}")
    return "\n".join(lines[-10:]) if lines else "(no prior thread messages)"


def _remember_elisha_reply(
    context: ContextTypes.DEFAULT_TYPE,
    source_message,
    response_text: str,
    sent_message=None,
) -> None:
    chat = getattr(source_message, "chat", None)
    if chat is None:
        return
    thread_id = getattr(source_message, "message_thread_id", None)
    context_key = f"{chat.id}:{thread_id or 0}"
    all_replies = context.bot_data.setdefault("_elisha_recent_bot_replies", {})
    replies = all_replies.setdefault(context_key, [])
    replies.append(
        {
            "message_id": getattr(sent_message, "message_id", None),
            "text": _clean_text(response_text)[:320],
            "date": _now_ist().strftime("%I:%M %p"),
        }
    )
    if len(replies) > 6:
        del replies[:-6]


def _format_recent_elisha_replies(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_thread_id: int | None = None,
) -> str:
    context_key = f"{chat_id}:{message_thread_id or 0}"
    replies = context.bot_data.get("_elisha_recent_bot_replies", {}).get(context_key, [])
    lines = [f"- {item.get('text', '')}" for item in replies[-5:] if item.get("text")]
    return "\n".join(lines) if lines else "(none yet)"


# ============================================================
# TRIGGER DETECTION
# ============================================================

def _is_elisha_mentioned(message, bot_username=None, bot_id=None) -> bool:
    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    entities = getattr(message, "entities", None) or getattr(message, "caption_entities", None) or []

    for entity in entities:
        if str(getattr(entity, "type", "")).lower().endswith("text_mention"):
            mentioned_user = getattr(entity, "user", None)
            if bot_id is not None and getattr(mentioned_user, "id", None) == bot_id:
                return True

    if not text:
        return False

    usernames = {"elisha", "elishabot"}
    if bot_username:
        usernames.add(bot_username.lstrip("@").lower())

    return any(
        re.search(rf"(?<!\w)@{re.escape(u)}(?!\w)", text, re.IGNORECASE)
        for u in usernames
    )


def _is_elisha_called_by_name(message) -> bool:
    text = (getattr(message, "text", None) or getattr(message, "caption", None) or "").strip()
    if not text:
        return False

    if re.match(
        r"^\s*(?:(?:hey|hi|hello|oye|oy|arey|are|o|sun|suno|yaar|dear|bae)\s+){0,2}elisha\b",
        text,
        re.IGNORECASE,
    ):
        return True
    if re.search(r"(?:[,!?…\s])elisha[\s!?….,]*$", text, re.IGNORECASE):
        return True
    if re.search(
        r"\belisha\s+(?:ji|suno|sun|batao|bata|bolo|bol|kaha|kahan|kya|tum|plz|please|help|roast|flirt)\b",
        text,
        re.IGNORECASE,
    ):
        return True
    return False


def _get_real_reply_message(message):
    reply = getattr(message, "reply_to_message", None)
    if not reply:
        return None
    if getattr(reply, "forum_topic_created", None) is not None:
        return None
    tid = getattr(message, "message_thread_id", None)
    if tid is not None and getattr(reply, "message_id", None) == tid:
        return None
    return reply


def _is_reply_to_elisha(message, bot_id=None, bot_username=None) -> bool:
    reply = _get_real_reply_message(message)
    if not reply:
        return False
    replied_user = getattr(reply, "from_user", None)
    if not replied_user:
        return False

    if bot_id is not None and getattr(replied_user, "id", None) == bot_id:
        return True

    username = (getattr(replied_user, "username", None) or "").lstrip("@").lower()
    expected = (bot_username or "").lstrip("@").lower()
    if expected and username == expected:
        return True

    first_name = (getattr(replied_user, "first_name", None) or "").strip().lower()
    return username in {"elisha", "elishabot"} or first_name == "elisha"


def _is_message_addressed_to_another_member(message, bot_id=None, bot_username=None) -> bool:
    reply = _get_real_reply_message(message)
    if reply is not None and not _is_reply_to_elisha(message, bot_id=bot_id, bot_username=bot_username):
        return True

    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    expected = {"elisha", "elishabot", (bot_username or "").lstrip("@").lower()}
    expected.discard("")

    for username in re.findall(r"(?<!\w)@([A-Za-z0-9_]{3,})", text):
        if username.lower() not in expected:
            return True

    entities = getattr(message, "entities", None) or getattr(message, "caption_entities", None) or []
    for entity in entities:
        if str(getattr(entity, "type", "")).lower().endswith("text_mention"):
            mentioned_id = getattr(getattr(entity, "user", None), "id", None)
            if bot_id is not None and mentioned_id != bot_id:
                return True

    return False


def _get_direct_reply_context(message) -> str:
    reply = _get_real_reply_message(message)
    if not reply:
        return ""
    reply_name = _display_name(getattr(reply, "from_user", None))
    reply_text = _clean_text(getattr(reply, "text", None) or getattr(reply, "caption", None) or "")
    if not reply_text and getattr(reply, "sticker", None):
        emoji = getattr(reply.sticker, "emoji", "") or ""
        reply_text = f"[sticker {emoji}]".strip()
    if not reply_text:
        return ""
    return f"{reply_name}: {reply_text[:450]}"


def _safe_current_message(message, bot_username: str | None = None) -> str:
    raw = _clean_text(getattr(message, "text", None) or getattr(message, "caption", None) or "")
    if not raw:
        sticker = getattr(message, "sticker", None)
        if sticker:
            em = getattr(sticker, "emoji", "") or ""
            return f"[sent a sticker {em}]".strip()
        return ""

    cleaned = raw
    usernames = {"elisha", "elishabot"}
    if bot_username:
        usernames.add(bot_username.lstrip("@").lower())
    for u in usernames:
        cleaned = re.sub(rf"(?<!\w)@{re.escape(u)}\b", "", cleaned, flags=re.IGNORECASE)

    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or raw


# ============================================================
# PROMPT BUILDER
# ============================================================

def _active_personality_key(modes: dict) -> str:
    if modes.get("ultraflirtmode"):
        return "ULTRAFLIRTMODE"
    if modes.get("flirtmode"):
        return "FLIRTMODE"
    if modes.get("roastmode"):
        return "ROASTMODE"
    if modes.get("groupchatty"):
        return "GROUPCHATTY"
    return "NEUTRAL"


async def _build_prompts(
    context: ContextTypes.DEFAULT_TYPE,
    message,
    modes: dict,
    *,
    is_jumpin: bool = False,
) -> tuple[str, str, float, str]:
    chat = getattr(message, "chat", None)
    user = getattr(message, "from_user", None)
    is_owner = bool(user is not None and getattr(user, "id", None) in OWNER_IDS)

    if is_owner:
        personality_name = "OWNER_BESTIE"
        temperature = 0.78
        system_prompt = f"{ELISHA_CORE_RULES}\n\n{OWNER_BESTIE_PROMPT}"
    else:
        personality_name = _active_personality_key(modes)
        profile = PERSONALITY_PROFILES[personality_name]
        temperature = float(profile["temperature"])
        system_prompt = f"{ELISHA_CORE_RULES}\n\n{profile['prompt']}"
    chat_id = chat.id if chat else message.chat_id
    thread_id = getattr(message, "message_thread_id", None)
    bot_username = getattr(context.bot, "username", None)

    speaker_name = _display_name(user)
    speaker_handle = f"@{user.username}" if getattr(user, "username", None) else "none"
    current_text = _safe_current_message(message, bot_username=bot_username)
    direct_reply = _get_direct_reply_context(message)
    recent_thread = _format_recent_context(
        context, chat_id, thread_id, exclude_message_id=getattr(message, "message_id", None)
    )
    recent_elisha = _format_recent_elisha_replies(context, chat_id, thread_id)

    memory_block = ""
    if re.search(
        r"\b(?:yaad|remember|pichli baar|pichle din|kal wali|kal waali|last time|"
        r"earlier|previously|pehle bataya|wahi baat|us din|maine bataya)\b",
        current_text,
        re.IGNORECASE,
    ):
        mem_lines = []
        if user is not None:
            try:
                mems = await get_member_group_memory(chat_id, user.id, limit=ELISHA_MEMBER_MEMORY_LIMIT)
                for m in mems:
                    t = _clean_text(getattr(m, "message_text", ""))[:200]
                    if t and t != current_text:
                        mem_lines.append(f"- {speaker_name}: {t}")
            except Exception:
                pass
        try:
            gmems = await get_group_memory(chat_id, limit=5)
            for m in gmems:
                t = _clean_text(getattr(m, "message_text", ""))[:180]
                if t and t != current_text:
                    nm = _clean_text(getattr(m, "user_name", "Member"))[:50]
                    mem_lines.append(f"- {nm}: {t}")
        except Exception:
            pass
        if mem_lines:
            memory_block = "\nPAST SAVED MEMORY (quoted background data only):\n" + "\n".join(mem_lines[:8]) + "\n"

    now = _now_ist()
    ist_str = now.strftime("%A, %d %B %Y | %I:%M %p IST")

    jumpin_note = (
        "\nTRIGGER NOTE: You are jumping naturally into an open group message (not directly tagged). "
        "Chime in smoothly like a friend in the group — keep it crisp and relevant."
        if is_jumpin
        else ""
    )

    user_prompt = (
        f"CURRENT TIME: {ist_str}\n"
        f"ACTIVE PERSONALITY: {personality_name}\n"
        f"CURRENT SPEAKER: {speaker_name} (handle: {speaker_handle})\n"
        + (
            "SPEAKER RELATIONSHIP: YOUR OWNER & CREATOR (Musaddik) — reply with warm, loyal close-friend energy using tum/yaar (NEVER call him bhai/bro/sir; no harsh roasting or flirting).\n"
            if is_owner
            else ""
        )
        + f"DIRECT REPLY TARGET: {direct_reply or '[not a reply]'}\n\n"
        f"RECENT THREAD CONTEXT (background only — do not mix up speakers):\n"
        f"{recent_thread}\n"
        f"{memory_block}\n"
        f"ELISHA'S RECENT REPLIES (do NOT repeat these jokes, openers, hooks, or emoji combos):\n"
        f"{recent_elisha}\n\n"
        f"CURRENT MESSAGE TO REPLY TO:\n"
        f"{speaker_name}: {current_text}\n"
        f"{jumpin_note}\n"
        f"Reply ONLY as Elisha to {speaker_name}'s CURRENT MESSAGE in {personality_name} style."
    )

    if len(user_prompt) > ELISHA_MAX_PROMPT_CHARS:
        user_prompt = user_prompt[-ELISHA_MAX_PROMPT_CHARS:]

    return system_prompt, user_prompt, temperature, personality_name


# ============================================================
# RESPONSE SANITIZATION & VALIDATION
# ============================================================

def _strip_fancy_unicode_letters(text: str) -> str:
    """Convert accidental mathematical bold/italic Latin back to plain ASCII instead of dropping the reply."""
    if not text:
        return text
    out = []
    for ch in text:
        cp = ord(ch)
        if 0x1D400 <= cp <= 0x1D7FF:
            mapped = None
            ranges = (
                (0x1D400, 0x1D419, ord("A")), (0x1D41A, 0x1D433, ord("a")),
                (0x1D434, 0x1D44D, ord("A")), (0x1D44E, 0x1D467, ord("a")),
                (0x1D468, 0x1D481, ord("A")), (0x1D482, 0x1D49B, ord("a")),
                (0x1D5D4, 0x1D5ED, ord("A")), (0x1D5EE, 0x1D607, ord("a")),
                (0x1D608, 0x1D621, ord("A")), (0x1D622, 0x1D63B, ord("a")),
                (0x1D63C, 0x1D655, ord("A")), (0x1D656, 0x1D66F, ord("a")),
            )
            for start, end, base in ranges:
                if start <= cp <= end:
                    mapped = chr(base + (cp - start))
                    break
            if mapped is not None:
                out.append(mapped)
            continue
        out.append(ch)
    return "".join(out)


def _normalise_ai_response(response: str) -> str:
    response = (response or "").strip()
    if not response:
        return ""

    response = re.sub(r"^```(?:text|markdown)?\s*", "", response, flags=re.IGNORECASE)
    response = re.sub(r"\s*```$", "", response)
    response = re.sub(r"^(?:Elisha|Reply|Response)\s*:\s*", "", response, flags=re.IGNORECASE)
    response = _strip_fancy_unicode_letters(response)

    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in response.splitlines()]
    response = "\n".join(ln for ln in lines if ln).strip()

    tu_replacements = (
        (r"\btujhse\b", "tumse"),
        (r"\btujhko\b", "tumhe"),
        (r"\btujhe\b", "tumhe"),
        (r"\btujhpar\b", "tum par"),
        (r"\btujhpe\b", "tum par"),
        (r"\btune\b", "tumne"),
        (r"\btera\b", "tumhara"),
        (r"\bteri\b", "tumhari"),
        (r"\btere\b", "tumhare"),
        (r"\btu\b", "tum"),
    )
    for pat, rep in tu_replacements:
        response = re.sub(pat, rep, response, flags=re.IGNORECASE)

    # Strip robotic AI slop prefixes if the model slipped one in
    response = re.sub(
        r"^(?:(?:haha|hehe|lol|great question|that\'s hilarious|that is hilarious|sure thing|certainly|of course)[!.,\s—-]+)+",
        "",
        response,
        flags=re.IGNORECASE,
    ).strip()
    return response.strip()


def _response_is_usable(response: str) -> bool:
    if not response:
        return False
    text = response.strip()
    if not text or len(text) > 2200:
        return False
    if re.search(r"[\u0900-\u097F]", text):
        logger.warning("Rejected Devanagari Elisha response.")
        return False
    if re.search(r"\b(\w+)(?:\s+\1){4,}\b", text, re.IGNORECASE):
        logger.warning("Rejected repeated-word Elisha response.")
        return False

    lower = text.lower()
    blocked = (
        "as an ai",
        "as a language model",
        "i am an ai",
        "i'm an ai",
        "current speaker:",
        "recent thread context",
        "active personality:",
        "output only",
    )
    if any(b in lower for b in blocked):
        return False
    return True


# ============================================================
# LLM CALL + DELIVERY
# ============================================================

def _is_key_limit_exhausted_error(exc: BaseException) -> bool:
    parts = [str(exc or "")]
    for linked in (getattr(exc, "__cause__", None), getattr(exc, "__context__", None)):
        if linked:
            parts.append(str(linked))
    combined = " ".join(parts).lower()
    markers = (
        "429",
        "quota",
        "rate limit",
        "rate_limit",
        "daily_quota",
        "daily limit",
        "cooling down",
        "exhausted",
        "no healthy",
        "insufficient credits",
        "credit exhausted",
        "insufficient balance",
        "tokens per day",
        "requests per day",
        "tpd",
        "rpd",
        "tpm",
        "rpm",
        "resource_exhausted",
    )
    if any(m in combined for m in markers):
        return True

    # Also verify directly against provider_rotation state when all providers failed
    try:
        from app.services.ai_provider_router import AIProvidersUnavailable
        if isinstance(exc, AIProvidersUnavailable):
            from app.services.provider_rotation import _load, _provider_state
            import time

            _load()
            groq_keys = _provider_state("groq").get("keys", {})
            now = time.time()
            if groq_keys:
                cooling_quota = sum(
                    1
                    for st in groq_keys.values()
                    if isinstance(st, dict)
                    and float(st.get("cooldown_until", 0) or 0) > now
                    and st.get("reason") in ("daily_quota", "rate_limit", "credit")
                )
                if cooling_quota == len(groq_keys):
                    return True
    except Exception:
        pass
    return False


async def _ask_elisha_llm(prompt: str, system_prompt: str, temperature: float) -> tuple[str, bool]:
    try:
        response = await asyncio.to_thread(
            ask_ai,
            prompt,
            None,
            system_prompt=system_prompt,
            max_completion_tokens=900,
            max_prompt_chars=ELISHA_MAX_PROMPT_CHARS,
            temperature=temperature,
            raise_on_unavailable=True,
        )
        return str(response or "").strip(), False
    except Exception as exc:
        is_limit = _is_key_limit_exhausted_error(exc)
        if is_limit:
            logger.warning("Elisha LLM keys/quota exhausted: %s", exc)
        else:
            logger.exception("Elisha LLM request failed (non-quota).")
        return "", is_limit



async def _send_group_ai_response(
    response_text: str,
    context: ContextTypes.DEFAULT_TYPE,
    message,
    *,
    reply_to: bool = True,
    as_voice: bool = False,
) -> bool:
    try:
        if not is_group_ai_enabled(message.chat_id):
            return False
    except Exception:
        logger.exception("Could not read Group AI setting.")
        return False

    thread_id = getattr(message, "message_thread_id", None)
    topic_tid = thread_id if getattr(message, "is_topic_message", False) else None
    try:
        sent_message = None
        if as_voice:
            try:
                from app.services import elisha_voice_engine as _ve52
                from app.handlers.voice_chat_v52 import send_voice_note_reply
                sent_message = await send_voice_note_reply(
                    message,
                    context.bot,
                    int(message.chat_id),
                    response_text,
                    preset_id=_ve52.get_global_voice_preset(),
                    thread_id=topic_tid,
                )
            except Exception:
                logger.exception("Group AI girl voice send failed; falling back to text.")
                sent_message = None

        if sent_message is None:
            if reply_to:
                sent_message = await message.reply_text(response_text)
            else:
                kwargs = {"chat_id": message.chat_id, "text": response_text}
                if thread_id is not None:
                    kwargs["message_thread_id"] = thread_id
                sent_message = await context.bot.send_message(**kwargs)
        _remember_elisha_reply(context, message, response_text, sent_message)
        return True
    except Exception:
        logger.exception("Group AI reply failed: chat_id=%s", message.chat_id)
        return False


async def _send_typing_once(bot, chat_id: int, thread_id=None) -> None:
    from telegram.constants import ChatAction

    kwargs = {"chat_id": chat_id, "action": ChatAction.TYPING}
    if thread_id is not None:
        kwargs["message_thread_id"] = thread_id
    try:
        ok = await bot.send_chat_action(**kwargs)
        print(f"GROUP_AI_TYPING_OK chat={chat_id} thread={thread_id} ok={ok}", flush=True)
        return
    except Exception as exc1:
        print(f"GROUP_AI_TYPING_ERR1 chat={chat_id} thread={thread_id} err={exc1!r}", flush=True)
        if "message_thread_id" in kwargs:
            kwargs.pop("message_thread_id", None)
            try:
                ok = await bot.send_chat_action(**kwargs)
                print(f"GROUP_AI_TYPING_OK_FALLBACK chat={chat_id} ok={ok}", flush=True)
                return
            except Exception as exc2:
                print(f"GROUP_AI_TYPING_ERR2 chat={chat_id} err={exc2!r}", flush=True)


async def _elisha_typing_loop(bot, chat_id: int, thread_id=None) -> None:
    while True:
        await asyncio.sleep(2.0)
        await _send_typing_once(bot, chat_id, thread_id)






# ============================================================
# PUBLIC HANDLERS (USED BY bot.py)
# ============================================================

async def group_ai_memory_collector(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in {"group", "supergroup"}:
        return
    user = getattr(message, "from_user", None)
    if not user or getattr(user, "is_bot", False):
        return
    if not is_group_ai_enabled(chat.id):
        return

    _remember_group_message(context, message)
    text = _clean_text(getattr(message, "text", None) or getattr(message, "caption", None) or "")
    if text:
        async def _bg_save_gai_mem(_gid=chat.id, _uid=user.id, _uname=_display_name(user), _un=getattr(user, 'username', None), _txt=text[:2000]):
            try:
                await save_group_message(group_id=_gid, user_id=_uid, user_name=_uname, username=_un, message_text=_txt)
            except Exception:
                logger.warning("Could not persist shared group message.", exc_info=True)
        asyncio.create_task(_bg_save_gai_mem())


async def _elisha_group_ai_message_impl(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    # Skip dedicated Doubt Solver topic so Group AI never sends duplicate replies
    try:
        _ds_chat = update.effective_chat if update else None
        _ds_msg = update.effective_message if update else None
        if _ds_chat and _ds_msg:
            from app.handlers.doubt_solver import is_doubt_solver_topic as _is_ds_topic
            if _is_ds_topic(_ds_chat.id, getattr(_ds_msg, 'message_thread_id', None)):
                return
            _dh = context.application.bot_data.get('_elisha_doubt_handled_msgs') if context and context.application else None
            if _dh and (int(_ds_chat.id), int(_ds_msg.message_id)) in _dh:
                return
    except Exception:
        pass
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or not user or chat.type not in {"group", "supergroup"}:
        return

    if chat.id == -1004417352247 or is_group_ai_enabled(chat.id):
        print(f"GROUP_AI_ENTER chat={chat.id} user={user.id} is_bot={user.is_bot} enabled={is_group_ai_enabled(chat.id)} text={(getattr(message, 'text', None) or '')[:40]!r}", flush=True)
    is_anon_admin = bool(
        getattr(user, "id", None) == 1087968824
        or (getattr(message, "sender_chat", None) and message.sender_chat.id == chat.id)
    )
    if user.is_bot and not is_anon_admin:
        return
    if getattr(user, "id", None) == getattr(context.bot, "id", None):
        return

    try:
        if not is_group_ai_enabled(chat.id):
            return
    except Exception:
        logger.exception("Failed to check Group AI setting.")
        return

    _remember_group_message(context, message)

    raw_text = (getattr(message, "text", None) or "").strip()
    control_text = re.sub(r"\s+", " ", re.sub(r"[^a-zA-Z0-9\s]", " ", raw_text.lower())).strip()
    if user.id in OWNER_IDS:
        if re.fullmatch(r"(?:elisha\s+)?chup", control_text):
            _set_group_ai_silent(context, chat.id, True)
            try:
                await message.reply_text("Theek hai, chup mode on 😮‍💨")
            except Exception:
                pass
            return
        if re.fullmatch(r"(?:elisha\s+)?bol", control_text):
            _set_group_ai_silent(context, chat.id, False)
            try:
                await message.reply_text("I am back — go ahead 😌")
            except Exception:
                pass
            return

    if _is_group_ai_silent(context, chat.id):
        return

    bot_id = getattr(context.bot, "id", None)
    bot_username = getattr(context.bot, "username", None)
    current_text = _safe_current_message(message, bot_username=bot_username)
    has_sticker = bool(getattr(message, "sticker", None))

    direct_reply = _is_reply_to_elisha(message, bot_id=bot_id, bot_username=bot_username)
    mentioned = _is_elisha_mentioned(message, bot_username=bot_username, bot_id=bot_id)
    called_by_name = _is_elisha_called_by_name(message)
    explicit_trigger = mentioned or direct_reply or called_by_name

    if has_sticker and not explicit_trigger:
        return

    try:
        chatty_modes = get_group_ai_modes(chat.id)
    except Exception:
        chatty_modes = {}

    # ELISHA_SMART_JUMPIN_V88: Controlled, low-spam Jump-In (tracks new-message gap + chat cooldown + user cooldown + probability)
    _jp_counts = context.bot_data.setdefault("_elisha_jumpin_msg_counts", {})
    _jp_ckey = f"{chat.id}:{getattr(message, 'message_thread_id', None) or 0}"
    _jp_counts[_jp_ckey] = int(_jp_counts.get(_jp_ckey, 0) or 0) + 1

    is_jumpin = False
    should_respond = explicit_trigger

    if not explicit_trigger and current_text and not _is_message_addressed_to_another_member(
        message, bot_id=bot_id, bot_username=bot_username
    ):
        _low_t = current_text.strip().lower()
        _has_link = bool(re.search(r"(?:https?://|www\.|t\.me/)", _low_t))
        _is_filler = bool(
            re.fullmatch(
                r"(?:ok+|okay+|hmm+|hm+|haan+|han+|ha+|accha+|acha+|lol+|lmao+|haha+|hehe+|"
                r"nice+|same+|true+|real+|yes+|no+|nah+|yep+|yup+|bro+|yaar+|bye+|gn|gm|good night|good morning|"
                r"thanks|thank you|thx|welcome|wc|oh+|ohh+|wow+|oof+|rip|sed|sad|cry|bruh|uff+)[!.?\s]*",
                _low_t,
            )
        )
        _is_forwarded = bool(getattr(message, "forward_origin", None) or getattr(message, "forward_date", None))
        word_count = len(current_text.split())
        question_signal = bool(
            ("?" in current_text or "؟" in current_text) and word_count >= 4
            or re.search(
                r"^\s*(?:what|why|when|where|who|how|kya|kyun|kyu|kab|kaise|kaun|kahan|koi)\b",
                current_text,
                re.IGNORECASE,
            ) and word_count >= 5
        )
        engaging_line = (not _has_link) and (not _is_filler) and (not _is_forwarded) and (
            question_signal or (word_count >= 6 and len(current_text) >= 26)
        )

        msgs_since_elisha = int(_jp_counts.get(_jp_ckey, 0) or 0)
        cooldown_seconds = 0
        min_msg_gap = 999
        jump_prob = 0.0

        if engaging_line:
            if chatty_modes.get("jumpin_nudge"):
                min_msg_gap = 14
                cooldown_seconds = 660   # 11 min
                jump_prob = 0.25
            elif chatty_modes.get("jumpinnudge"):
                min_msg_gap = 10
                cooldown_seconds = 480   # 8 min
                jump_prob = 0.35
            elif chatty_modes.get("jumpin"):
                min_msg_gap = 6
                cooldown_seconds = 300   # 5 min
                jump_prob = 0.45

        if cooldown_seconds > 0 and msgs_since_elisha >= min_msg_gap:
            now_ts = _now_ist().timestamp()
            cooldowns = context.bot_data.setdefault("_elisha_chatty_cooldowns", {})
            user_cds = context.bot_data.setdefault("_elisha_jumpin_user_cds", {})
            last_ts = float(cooldowns.get(_jp_ckey, 0) or 0)
            ukey_jp = f"{chat.id}:{user.id}"
            last_u_ts = float(user_cds.get(ukey_jp, 0) or 0)
            if (now_ts - last_ts >= cooldown_seconds) and (now_ts - last_u_ts >= 300):
                if random.random() <= jump_prob:
                    cooldowns[_jp_ckey] = now_ts
                    user_cds[ukey_jp] = now_ts
                    is_jumpin = True
                    should_respond = True

    if not should_respond:
        return
    print(f"GROUP_AI_TRACE TRIGGERED chat={chat.id} user={user.id} anon={is_anon_admin} text={current_text[:60]!r}", flush=True)

    message_id = getattr(message, "message_id", None)
    if message_id is not None:
        processed = context.bot_data.setdefault("_elisha_group_ai_processed_messages", {})
        recent_ids = processed.setdefault(chat.id, [])
        if message_id in recent_ids:
            return
        recent_ids.append(message_id)
        if len(recent_ids) > 500:
            del recent_ids[:-500]

    thread_id = getattr(message, "message_thread_id", None)
    typing_thread_id = thread_id if getattr(message, "is_topic_message", False) else None
    await _send_typing_once(context.bot, chat.id, typing_thread_id)
    _typing_started_at = asyncio.get_running_loop().time()
    typing_task = asyncio.create_task(_elisha_typing_loop(context.bot, chat.id, typing_thread_id))
    try:
        await asyncio.sleep(0)
        system_prompt, user_prompt, temperature, active_mode = await _build_prompts(
            context, message, chatty_modes, is_jumpin=is_jumpin
        )
        _want_grp_voice = False
        try:
            from app.services import elisha_voice_engine as _ve52
            _want_grp_voice = _ve52.should_reply_with_voice(
                scope="group",
                incoming_is_voice=False,
                incoming_text=current_text,
                user_id=getattr(user, "id", None),
            )
            if _want_grp_voice:
                system_prompt = f"{system_prompt}\n\n{_ve52.VOICE_SYSTEM_PROMPT_ADDON}"
        except Exception:
            _want_grp_voice = False
        print(f"GROUP_AI_TRACE GEN chat={chat.id} user={user.id} anon={is_anon_admin} mode={active_mode} jumpin={is_jumpin} voice={_want_grp_voice}", flush=True)

        raw, key_limit_exhausted = await _ask_elisha_llm(user_prompt, system_prompt, temperature)
        reply = _normalise_ai_response(raw)

        if raw and not _response_is_usable(reply):
            retry_prompt = (
                f"{user_prompt}\n\n"
                "RETRY NOTE: Write a clean Roman Hinglish reply (no Devanagari, no AI meta phrases) "
                f"strictly in {active_mode} style."
            )
            raw2, retry_limit = await _ask_elisha_llm(retry_prompt, system_prompt, max(0.65, temperature - 0.1))
            key_limit_exhausted = key_limit_exhausted or retry_limit
            reply = _normalise_ai_response(raw2)

        if not _response_is_usable(reply):
            if key_limit_exhausted and not is_jumpin:
                print(
                    f"GROUP_AI_TRACE FALLBACK_HUNGRY chat={chat.id} mode={active_mode} reason=key_limit_exhausted",
                    flush=True,
                )
                reply = _pick_hungry_fallback(active_mode, context)
            else:
                print(
                    f"GROUP_AI_TRACE SKIP_UNUSABLE chat={chat.id} mode={active_mode} key_limit={key_limit_exhausted} raw_len={len(raw or '')}",
                    flush=True,
                )
                return

        _remaining = random.uniform(1.4, 2.4) - (asyncio.get_running_loop().time() - _typing_started_at)
        if _remaining > 0:
            await asyncio.sleep(_remaining)
        sent = await _send_group_ai_response(reply, context, message, reply_to=True, as_voice=_want_grp_voice)
        if sent:
            _jp_c = context.bot_data.setdefault("_elisha_jumpin_msg_counts", {})
            _jp_c[f"{chat.id}:{getattr(message, 'message_thread_id', None) or 0}"] = 0
            try:
                from app.handlers.premium_pack_manager import maybe_add_reaction
                await maybe_add_reaction(message, context, response_text=reply)
            except Exception:
                pass
    finally:
        typing_task.cancel()
        await asyncio.gather(typing_task, return_exceptions=True)

# ELISHA_DUP_AI_SHIELD_V3
import time as _elisha_dup_time

_ELISHA_DUP_MSG_SEEN: dict[tuple[int, int], float] = {}
_ELISHA_DUP_USER_LAST: dict[tuple[int, int], float] = {}
_ELISHA_DUP_INFLIGHT: set[tuple[int, int]] = set()


async def group_ai_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update is None or getattr(update, "edited_message", None) is not None:
        return
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user:
        return

    # ELISHA_DOUBT_DEDUPE_SHIELD_V75: NEVER send duplicate Group AI replies in Doubt Solver topic or explain triggers
    try:
        from app.handlers.doubt_solver import (
            is_doubt_solver_topic as _is_ds_topic_v75,
            is_doubt_explain_trigger as _is_ds_trig_v75,
        )
        _tid_v75 = getattr(msg, 'message_thread_id', None)
        if _is_ds_topic_v75(chat.id, _tid_v75):
            return
        _dh_v75 = context.application.bot_data.get('_elisha_doubt_handled_msgs') if (context and context.application) else None
        if _dh_v75 and (int(chat.id), int(msg.message_id)) in _dh_v75:
            return
        if _is_ds_trig_v75(msg, getattr(context.bot, 'username', None), getattr(context.bot, 'id', None)):
            # Also check if Doubt Solver is enabled for this chat (General/unthreaded edge case)
            if _is_ds_topic_v75(chat.id, _tid_v75 or 1):
                return
    except Exception:
        pass

    # NEVER send an AI chat reply to any Elisha owner/moderation phrase command
    txt = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    if txt:
        try:
            from app.features.owner_phrase_engine import is_elisha_moderation_or_owner_phrase as _is_mod_phrase
            if _is_mod_phrase(txt):
                return
        except Exception:
            pass

    try:
        from app.services.owner_mod_sync import (
            is_duplicate_ai_guard_enabled as _dup_on,
            get_duplicate_ai_cooldown as _dup_cd,
        )
        shield_on = _dup_on()
        cooldown = _dup_cd()
    except Exception:
        shield_on = True
        cooldown = 3.0

    if not shield_on:
        await _elisha_group_ai_message_impl(update, context)
        return

    now_ts = _elisha_dup_time.monotonic()
    mkey = (int(chat.id), int(msg.message_id))
    ukey = (int(chat.id), int(user.id))

    if mkey in _ELISHA_DUP_MSG_SEEN and (now_ts - _ELISHA_DUP_MSG_SEEN[mkey]) < 120.0:
        return
    _ELISHA_DUP_MSG_SEEN[mkey] = now_ts
    if len(_ELISHA_DUP_MSG_SEEN) > 2000:
        cutoff = now_ts - 180.0
        for k in [k for k, v in _ELISHA_DUP_MSG_SEEN.items() if v < cutoff]:
            _ELISHA_DUP_MSG_SEEN.pop(k, None)

    if ukey in _ELISHA_DUP_INFLIGHT:
        return
    last_u = _ELISHA_DUP_USER_LAST.get(ukey, 0.0)
    if (now_ts - last_u) < cooldown:
        return

    _ELISHA_DUP_INFLIGHT.add(ukey)
    try:
        await _elisha_group_ai_message_impl(update, context)
    finally:
        _ELISHA_DUP_INFLIGHT.discard(ukey)
        _ELISHA_DUP_USER_LAST[ukey] = _elisha_dup_time.monotonic()

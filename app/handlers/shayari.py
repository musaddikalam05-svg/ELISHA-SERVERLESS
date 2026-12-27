from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import re
import json
import logging
import time
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

from app.services.ai_provider_router import ask_ai
from app.handlers.api_keys import OWNER_ID

logger = logging.getLogger(__name__)

# ============================================================
# SHAYARI CONFIG
# ============================================================

SHAYARI_INTERVAL = 8 * 60 * 60  # 8 hours

STATE_FILE = Path("app/data/shayari_topics.json")

_state_lock = asyncio.Lock()

# job name prefix prevents duplicate jobs after reload/restart
JOB_PREFIX = "shayari_topic:"


# ============================================================
# STATE HELPERS
# ============================================================

def _load_state():
    try:
        if not STATE_FILE.exists():
            return {}

        with STATE_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}

    except Exception:
        logger.exception("Failed to load Shayari state")
        return {}


def _save_state(data):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    tmp = STATE_FILE.with_suffix(".tmp")

    with tmp.open("w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2,
        )

    tmp.replace(STATE_FILE)


def _topic_id(update: Update) -> int:
    """
    General Topic = 0
    Forum Topic = actual Telegram message_thread_id
    """
    message = update.effective_message

    if message is None:
        return 0

    return int(message.message_thread_id or 0)


def _scope_key(chat_id: int, thread_id: int) -> str:
    return f"{chat_id}:{thread_id}"


def _job_name(chat_id: int, thread_id: int) -> str:
    return f"{JOB_PREFIX}{chat_id}:{thread_id}"


# ============================================================
# GROQ SHAYARI GENERATOR
# ============================================================

async def _is_quality_shayari(text, previous=None):
    """Reject generic, list-like and repetitive AI poetry."""
    if not text:
        return False

    raw_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    t = " ".join(raw_lines).lower()

    # Basic shape.
    if len(raw_lines) < 3 or len(raw_lines) > 7:
        return False

    if len(t) < 55 or len(t) > 700:
        return False

    # Reject obvious AI-poetry phrases.
    banned_phrases = (
        "raat ki khamoshi",
        "raat ki chandni",
        "notes ki chamak",
        "khwabon ki chamak",
        "manzil door",
        "hard work ka raag",
        "hope ka rang",
        "sapne sajate",
        "mushkil ko jeet",
        "neet ki raah",
        "late-night ka junoon",
        "pustakon ke beech",
        "kitabon ke beech",
        "chhota sa khana",
        "chhoti si khushi",
        "ek khamoshi ka saathi",
        "ek aaina jo",
        "sirf tumhe samajhti",
        "sirf khud ko samajhta",
    )

    if any(phrase in t for phrase in banned_phrases):
        return False

    # Too much recycled poetry vocabulary.
    overused = (
        "khamoshi",
        "khwab",
        "chandni",
        "chaand",
        "sitare",
        "umeed",
        "manzil",
        "sapne",
        "aankhon",
        "raat",
        "thakan",
    )

    if sum(
        1
        for word in overused
        if re.search(rf"\\b{re.escape(word)}\\b", t)
    ) >= 3:
        return False

    # Reject generic motivational vocabulary overload.
    generic = (
        "mehnat",
        "padhai",
        "neet",
        "success",
        "motivation",
        "struggle",
        "dream",
        "hard work",
        "future",
        "jeet",
        "manzil",
    )

    if sum(1 for word in generic if word in t) >= 3:
        return False

    # ---------------------------------------------------------
    # STRUCTURE FILTERS
    # ---------------------------------------------------------

    # Reject "Ek X, ek Y, ek Z..." object-list poetry.
    ek_starts = sum(
        1
        for line in raw_lines
        if re.match(r"^(ek|ek\s+|aur\s+ek)\b", line.lower())
    )

    if ek_starts >= 3:
        return False

    # Reject repeated "bina..." constructions.
    bina_starts = sum(
        1
        for line in raw_lines
        if line.lower().startswith("bina ")
    )

    if bina_starts >= 2:
        return False

    # Reject repeated "chhota/chhoti/chhote" construction.
    chhota_count = len(
        re.findall(r"\bchhota(?:\s+sa)?\b|\bchhoti(?:\s+si)?\b|\bchhote\b", t)
    )

    if chhota_count >= 2:
        return False

    # Reject lines that are mostly object descriptions.
    object_words = (
        "cup",
        "ghadi",
        "clock",
        "page",
        "aaina",
        "kursi",
        "kamra",
        "khidki",
        "diary",
        "kitab",
        "pustak",
        "notes",
        "phone",
        "chai",
    )

    object_hits = sum(1 for word in object_words if word in t)

    if object_hits >= 4:
        return False

    # Reject excessive "ek" usage even when lines don't start with it.
    if len(re.findall(r"\bek\b", t)) >= 4:
        return False

    # A good poem should contain at least one emotional/personal signal.
    emotional_signals = (
        "yaad",
        "yaad aaya",
        "yaad aayi",
        "mehsoos",
        "dil",
        "baat",
        "lafz",
        "keh",
        "kaha",
        "milna",
        "door",
        "paas",
        "intezaar",
        "muskurahat",
        "awaaz",
        "rishta",
        "apna",
        "tum",
        "tera",
        "meri",
        "mujhe",
    )

    if sum(1 for word in emotional_signals if word in t) < 2:
        return False

    # Previous Shayari similarity check.
    if previous:
        prev_words = set(
            re.findall(r"[a-zA-Z]{4,}", previous.lower())
        )
        curr_words = set(
            re.findall(r"[a-zA-Z]{4,}", t)
        )

        if prev_words and curr_words:
            overlap = len(prev_words & curr_words) / max(
                1,
                min(len(prev_words), len(curr_words))
            )

            if overlap > 0.65:
                return False

    return True


async def _generate_shayari(previous=None):
    previous_text = ""

    if previous:
        previous_text = (
            "\n\nPREVIOUS SHAYARI — DO NOT COPY ITS WORDING, "
            "STRUCTURE, IMAGERY OR EMOTIONAL ANGLE:\n"
            f"{previous}\n"
        )

    prompt = f"""
You are an experienced Indian poet writing for real people.

Write ONE original, emotionally beautiful Shayari.

This is NOT a motivational quote.
This is NOT an Instagram caption.
This is NOT a list of objects.
This is NOT a study poster.

The reader should feel that a real person experienced one small moment
and turned that feeling into poetry.

FIRST choose ONE emotional core:

missing someone
silent affection
friendship
distance between two people
unspoken feelings
loneliness
being emotionally tired
remembering someone
quiet attachment
feeling misunderstood
homesickness
self-doubt
a small moment of comfort
peace after a difficult day
student pressure

Choose ONLY ONE.

Do not combine five emotions into one poem.

STYLE:

- Roman Hindi / natural Hinglish only
- NEVER use Devanagari
- 4–6 poetic lines
- around 30–60 words
- intimate and human
- simple vocabulary
- emotionally specific
- natural rhythm
- no forced rhyme
- no title
- no explanation
- no hashtags
- no quotation marks

MOST IMPORTANT WRITING RULE:

Build the poem around ONE human moment.

For example:
someone typing a message and deleting it,
hearing a familiar voice after a long time,
seeing someone's name unexpectedly,
sitting beside someone but feeling distant,
remembering an ordinary conversation,
wanting to say something but choosing silence,
coming home after a difficult day,
or quietly noticing that someone is no longer around.

Do NOT copy these examples.
Invent your own situation.

The poem should move naturally:

small moment
→ feeling
→ deeper realization
→ memorable final line

DO NOT write:

"Ek cup..."
"Ek ghadi..."
"Ek page..."
"Ek aaina..."

Do NOT create a list of objects.

NEVER use the same construction repeatedly:

"Ek..."
"Ek..."
"Ek..."

Do not repeatedly start lines with "Ek".

Also avoid:

"chhota sa..."
"chhoti si..."
"bina kisi ke..."
"bina..."
"sirf khud ko..."
"jo sirf..."
"aur ek..."
"raat ki khamoshi..."
"raat ki chandni..."

Do NOT make the poem dependent on:

raat
chaand
chandni
sitare
khamoshi
khwab
manzil
umeed
aankhein
thakan

These words may appear naturally, but they must NOT become the poem's formula.

Do NOT force NEET, study, books, exams or motivation.
Most Shayari should simply be about human feelings.
Occasionally connect naturally with student life.

VERY IMPORTANT:

Avoid generic AI metaphors.

Do not write things like:
"mera dil ek aaina hai"
"khamoshi tumhe samajhti hai"
"khwab mujhse baatein karte hain"
"har page meri kahani hai"

Prefer human actions, memories and observations.

The ending must feel earned.

The final line should add a new emotional realization,
not simply repeat the previous lines.

EMOJI:

0 or 1 emoji maximum.
Optional.
Do not automatically use 🌙 📚 ✨.
Often use no emoji.

ORIGINALITY:

Change the:
- emotional situation
- opening
- sentence structure
- imagery
- vocabulary
- ending

from the previous Shayari.

{previous_text}

Return ONLY the Shayari.
""".strip()

    for attempt in range(5):
        try:
            result = await asyncio.to_thread(
                ask_ai,
                prompt,
            )

            if not result:
                continue

            result = result.strip().strip("`").strip()

            if result.lower().startswith("shayari:"):
                result = result.split(":", 1)[1].strip()

            if not result:
                continue

            if await _is_quality_shayari(result, previous):
                logger.info(
                    "Shayari quality check passed (attempt=%s)",
                    attempt + 1,
                )
                return result

            logger.warning(
                "Shayari quality check rejected candidate (attempt=%s)",
                attempt + 1,
            )

        except Exception:
            logger.exception(
                "Shayari Groq generation failed (attempt=%s)",
                attempt + 1,
            )

    logger.warning(
        "Shayari generation exhausted quality retries"
    )

    return None

async def _send_shayari(application, chat_id: int, thread_id: int):
    key = _scope_key(chat_id, thread_id)

    async with _state_lock:
        state = _load_state()
        item = state.get(key)

        if not item or not item.get("enabled"):
            return

        previous = item.get("last_shayari")

    shayari = await _generate_shayari(previous)

    if not shayari:
        logger.warning(
            "Shayari generation failed for chat=%s thread=%s",
            chat_id,
            thread_id,
        )
        return

    try:
        kwargs = {
            "chat_id": chat_id,
            "text": shayari,
        }

        # General Topic MUST NOT receive message_thread_id=0.
        if thread_id:
            kwargs["message_thread_id"] = thread_id

        try:
            from app.services.easy_buttons_pro import build_easy_buttons_markup
            _sh_kb = build_easy_buttons_markup("shayari_card", chat_id=int(chat_id), is_group=True)
            if _sh_kb is not None:
                kwargs["reply_markup"] = _sh_kb
        except Exception:
            pass
        _sh_sent = await application.bot.send_message(**kwargs)
        try:
            from app.services.easy_buttons_pro import capture_live_group_card
            capture_live_group_card("shayari_card", chat_id=int(chat_id), text=shayari, sent_message=_sh_sent, reply_markup=kwargs.get("reply_markup"))
        except Exception:
            pass

    except Exception:
        logger.exception(
            "Failed to send Shayari chat=%s thread=%s",
            chat_id,
            thread_id,
        )
        return

    async with _state_lock:
        state = _load_state()

        item = state.get(key)

        if item and item.get("enabled"):
            item["last_shayari"] = shayari
            item["updated_at"] = int(time.time())

            state[key] = item
            _save_state(state)


# ============================================================
# SCHEDULE MANAGEMENT
# ============================================================

def _remove_job(application, chat_id: int, thread_id: int):
    job = application.job_queue.get_jobs_by_name(
        _job_name(chat_id, thread_id)
    )

    for existing in job:
        existing.schedule_removal()


def _schedule_topic(
    application,
    chat_id: int,
    thread_id: int,
    first_seconds: float = SHAYARI_INTERVAL,
):
    _remove_job(
        application,
        chat_id,
        thread_id,
    )

    application.job_queue.run_repeating(
        _shayari_job,
        interval=SHAYARI_INTERVAL,
        first=max(1, first_seconds),
        name=_job_name(chat_id, thread_id),
        data={
            "chat_id": chat_id,
            "thread_id": thread_id,
        },
    )


async def _shayari_job(context: ContextTypes.DEFAULT_TYPE):
    data = context.job.data

    chat_id = int(data["chat_id"])
    thread_id = int(data["thread_id"])

    await _send_shayari(
        context.application,
        chat_id,
        thread_id,
    )


# ============================================================
# COMMAND: /shayari
# ============================================================

async def shayari_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat = update.effective_chat
    message = update.effective_message

    user = update.effective_user
    if not user or (not _elisha_is_owner(user.id)):
        return

    if chat is None or message is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    thread_id = _topic_id(update)
    key = _scope_key(chat.id, thread_id)

    now = int(time.time())
    next_run = now + SHAYARI_INTERVAL

    async with _state_lock:
        state = _load_state()

        state[key] = {
            "chat_id": chat.id,
            "thread_id": thread_id,
            "enabled": True,
            "created_at": state.get(key, {}).get(
                "created_at",
                now,
            ),
            "updated_at": now,
            "next_run": next_run,
            "last_shayari": state.get(key, {}).get(
                "last_shayari"
            ),
        }

        _save_state(state)

    # Schedule the next automatic Shayari exactly 2 hours later.
    _schedule_topic(
        context.application,
        chat.id,
        thread_id,
        SHAYARI_INTERVAL,
    )

    # Send one fresh Shayari immediately after enabling the topic.
    # This does NOT change the 2-hour repeating schedule.
    await _send_shayari(
        context.application,
        chat.id,
        thread_id,
    )

    if thread_id:
        location = "this topic"
    else:
        location = "General Topic"

    await message.reply_text(
        f"🌸 Shayari Mode ON\n\n"
        f"💭 Fresh Shayari har 2 ghante {location} mein aayegi.\n"
        f"🤍 Emotional • Soft Heart • Study • Feelings"
    )


# ============================================================
# COMMAND: /shayarioff
# ============================================================

async def shayarioff_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat = update.effective_chat
    message = update.effective_message

    user = update.effective_user
    if not user or (not _elisha_is_owner(user.id)):
        return

    if chat is None or message is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    thread_id = _topic_id(update)
    key = _scope_key(chat.id, thread_id)

    async with _state_lock:
        state = _load_state()

        item = state.get(key)

        if item:
            item["enabled"] = False
            item["updated_at"] = int(time.time())
            state[key] = item
            _save_state(state)

    _remove_job(
        context.application,
        chat.id,
        thread_id,
    )

    await message.reply_text(
        "🔕 Shayari Mode OFF\n\n"
        'Automatic Shayari posts are now disabled in this topic.'
    )


# ============================================================
# RESTORE AFTER BOT RESTART
# ============================================================

async def start_shayari_scheduler(application):
    """
    Restore every enabled chat/topic after bot restart.
    """

    async with _state_lock:
        state = _load_state()

    now = time.time()

    restored = 0

    for key, item in state.items():

        if not item.get("enabled"):
            continue

        try:
            chat_id = int(item["chat_id"])
            thread_id = int(item.get("thread_id", 0))
            next_run = float(
                item.get(
                    "next_run",
                    now + SHAYARI_INTERVAL,
                )
            )

            first_seconds = max(
                1,
                next_run - now,
            )

            _schedule_topic(
                application,
                chat_id,
                thread_id,
                first_seconds,
            )

            restored += 1

        except Exception:
            logger.exception(
                "Failed restoring Shayari job: %s",
                key,
            )

    logger.info(
        "🌸 Shayari scheduler restored: %s active topics",
        restored,
    )


async def stop_shayari_scheduler(application):
    jobs = application.job_queue.get_jobs_by_name(
        JOB_PREFIX
    )

    # PTB names are exact, so remove using prefix scan.
    for job in application.job_queue.jobs():
        if job.name.startswith(JOB_PREFIX):
            job.schedule_removal()

    logger.info("🌸 Shayari scheduler stopped.")

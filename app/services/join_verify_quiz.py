"""
ELISHA · 20-Type 3-Try Interactive Join Verification Engine (v117)
==================================================================
- Grades Attempt 1 from Cloudflare v117's 4 opaque /start deep-link buttons
- On wrong answer -> serves Attempt 2 & Attempt 3 with a DIFFERENT type each time
  (20 unique types, zero repeats within a user's 3-try session)
- On 3/3 fail -> polite "CHECK NOT PASSED" card + Admin manual-review notice (NO auto-decline)
- On pass -> marks verified in join_request_autodm + notifies Owner/Admins
- Unblock Auto-Resend -> when a user unblocks Elisha (MY_CHAT_MEMBER kicked->member),
  automatically sends a fresh Welcome + 20-type Quick Check if they have a pending request
"""

from __future__ import annotations

import asyncio
import contextlib
import html
import random
import secrets
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
)

HVQ_SALT = "elisha_hvq_v117_s9k"
MAX_ATTEMPTS = 3

# In-memory session stores (auto-pruned)
# (user_id, chat_id) -> session dict
_SESSIONS: Dict[Tuple[int, int], Dict[str, Any]] = {}
# sid -> (user_id, chat_id)
_SID_INDEX: Dict[str, Tuple[int, int]] = {}
# user_id -> {"chat_id": int, "chat_title": str, "first_name": str, "ts": float}
_PENDING_JR: Dict[int, Dict[str, Any]] = {}

# ==============================================================================
# 20-TYPE QUIZ BANK (EXACT PARITY WITH elisha_cf_worker_v117.js)
# ==============================================================================

_FRUITS = [
    ("🍎", "apple"), ("🍍", "pineapple"), ("🍇", "grapes"), ("🍌", "banana"),
    ("🍓", "strawberry"), ("🍉", "watermelon"), ("🥭", "mango"), ("🍒", "cherries"),
    ("🍑", "peach"), ("🥝", "kiwi"),
]
_ANIMALS = [
    ("🦁", "lion"), ("🐧", "penguin"), ("🐸", "frog"), ("🦊", "fox"),
    ("🐼", "panda"), ("🐘", "elephant"), ("🦉", "owl"), ("🐢", "turtle"),
    ("🐬", "dolphin"), ("🦋", "butterfly"),
]
_COLORS = [
    ("🔴", "red"), ("🔵", "blue"), ("🟢", "green"), ("🟡", "yellow"),
    ("🟣", "purple"), ("🟠", "orange"), ("⚪", "white"), ("⚫", "black"),
]
_VEHICLES = [
    ("🚗", "car"), ("🚀", "rocket"), ("✈️", "airplane"), ("🚲", "bicycle"),
    ("🚂", "train"), ("🚢", "ship"), ("🚁", "helicopter"), ("🛵", "scooter"),
]
_WEATHER = [
    ("☀️", "sun"), ("🌈", "rainbow"), ("❄️", "snowflake"), ("⚡", "lightning"),
    ("🌙", "moon"), ("☁️", "cloud"), ("🌪️", "tornado"), ("☄️", "comet"),
]
_ODD_SETS = [
    (["🍎", "🍌", "🍇"], ["🚗", "🚀", "⌚"]),
    (["🦁", "🐼", "🦊"], ["📱", "🚲", "📚"]),
    (["🚗", "✈️", "🚢"], ["🍕", "🍓", "🌺"]),
    (["☀️", "🌙", "⭐"], ["⚽", "🎸", "👟"]),
    (["✏️", "📚", "📏"], ["🐸", "🐬", "🦋"]),
]
_OPPOSITES = [
    ("HOT", "Cold", ["Fast", "Loud", "Tall"]),
    ("DAY", "Night", ["Bright", "Warm", "Early"]),
    ("BIG", "Small", ["Heavy", "Long", "Wide"]),
    ("FAST", "Slow", ["Hard", "High", "Near"]),
    ("HAPPY", "Sad", ["Calm", "Kind", "Bold"]),
    ("UP", "Down", ["Left", "Back", "Over"]),
    ("OPEN", "Closed", ["Clean", "Empty", "Quiet"]),
    ("LIGHT", "Dark", ["Soft", "Clear", "Thin"]),
    ("RICH", "Poor", ["Old", "Safe", "Full"]),
    ("STRONG", "Weak", ["Sharp", "Fresh", "Deep"]),
]
_CAPITALS = [
    ("India", "New Delhi", ["Mumbai", "Pune", "Goa"]),
    ("Japan", "Tokyo", ["Osaka", "Kyoto", "Seoul"]),
    ("France", "Paris", ["Lyon", "Rome", "Madrid"]),
    ("Italy", "Rome", ["Milan", "Venice", "Paris"]),
    ("Egypt", "Cairo", ["Dubai", "Riyadh", "Doha"]),
    ("Nepal", "Kathmandu", ["Pokhara", "Dhaka", "Thimphu"]),
    ("UK", "London", ["Bristol", "Dublin", "Berlin"]),
    ("Germany", "Berlin", ["Munich", "Vienna", "Zurich"]),
]
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_DAYS_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_WORD_NUMS = [
    ("TWENTY-FOUR", "24", ["42", "20", "34"]),
    ("FORTY-TWO", "42", ["24", "40", "52"]),
    ("THIRTY-SIX", "36", ["63", "30", "26"]),
    ("FIFTY-ONE", "51", ["15", "50", "61"]),
    ("EIGHTEEN", "18", ["81", "80", "16"]),
    ("SEVENTY-FIVE", "75", ["57", "70", "65"]),
    ("NINETY-THREE", "93", ["39", "90", "83"]),
    ("SIXTY-EIGHT", "68", ["86", "60", "78"]),
]
_RIDDLES = [
    ("Which one <b>flies in the sky</b>?", "🦅", ["🐟", "🐢", "🦀"]),
    ("Which one <b>lives in water</b>?", "🐬", ["🦁", "🦅", "🐪"]),
    ("Which one do we <b>use to write</b>?", "✏️", ["👟", "🍎", "🔑"]),
    ("Which one <b>shows us time</b>?", "⌚", ["📚", "⚽", "🎸"]),
    ("Which one <b>unlocks a door</b>?", "🔑", ["🎈", "🍕", "🌙"]),
    ("Which one <b>grows on trees</b>?", "🍎", ["🚗", "📱", "⌚"]),
]
_ARROWS = [("⬆️", "UP"), ("➡️", "RIGHT"), ("⬇️", "DOWN"), ("⬅️", "LEFT")]
_STUDY_FACTS = [
    ("<b>H₂O</b> is the formula of?", "Water", ["Salt", "Sugar", "Gold"]),
    ("Which is the <b>Red Planet</b>?", "Mars", ["Venus", "Saturn", "Earth"]),
    ("Gas humans need to <b>breathe</b>?", "Oxygen", ["Helium", "Neon", "Argon"]),
    ("How many sides in a <b>triangle</b>?", "3", ["4", "5", "6"]),
    ("Boiling point of <b>water</b>?", "100°C", ["50°C", "0°C", "200°C"]),
    ("Closest planet to the <b>Sun</b>?", "Mercury", ["Mars", "Jupiter", "Earth"]),
    ("National bird of <b>India</b>?", "Peacock", ["Eagle", "Crow", "Swan"]),
    ("<b>1 hour</b> equals how many minutes?", "60", ["30", "45", "100"]),
]
_COUNT_EMOJIS = ["⭐", "🌸", "💎", "🔥", "🍀", "⚡"]


def _make_numeric_options(ans: int, min_val: int = 1) -> Tuple[List[str], int]:
    opts: Set[int] = {ans}
    deltas = [-3, -2, -1, 1, 2, 3, 4, -4, 5]
    random.shuffle(deltas)
    for d in deltas:
        if len(opts) >= 4:
            break
        cand = ans + d
        if cand >= min_val:
            opts.add(cand)
    extra = ans + 1
    while len(opts) < 4:
        opts.add(extra)
        extra += 1
    labels = [str(x) for x in opts]
    random.shuffle(labels)
    return labels, labels.index(str(ans))


def _finalize_options(correct: str, wrongs: List[str]) -> Tuple[List[str], int]:
    labels = [correct] + list(wrongs[:3])
    random.shuffle(labels)
    return labels, labels.index(correct)


def generate_quiz(exclude_types: Optional[Set[int]] = None) -> Dict[str, Any]:
    excluded = set(exclude_types or ())
    pool = [i for i in range(20) if i not in excluded]
    if not pool:
        pool = list(range(20))
    tid = random.choice(pool)

    if tid == 0:
        picked = random.sample(_FRUITS, 4)
        opts, cidx = _finalize_options(picked[0][0], [x[0] for x in picked[1:]])
        return {"type_id": 0, "prompt": f"Tap the <b>{picked[0][1]}</b>", "options": opts, "correct_idx": cidx}
    if tid == 1:
        picked = random.sample(_ANIMALS, 4)
        opts, cidx = _finalize_options(picked[0][0], [x[0] for x in picked[1:]])
        return {"type_id": 1, "prompt": f"Tap the <b>{picked[0][1]}</b>", "options": opts, "correct_idx": cidx}
    if tid == 2:
        a, b = random.randint(3, 14), random.randint(2, 12)
        opts, cidx = _make_numeric_options(a + b, 3)
        return {"type_id": 2, "prompt": f"Solve: <b>{a} + {b} = ?</b>", "options": opts, "correct_idx": cidx}
    if tid == 3:
        b, ans = random.randint(3, 11), random.randint(3, 14)
        a = ans + b
        opts, cidx = _make_numeric_options(ans, 1)
        return {"type_id": 3, "prompt": f"Solve: <b>{a} − {b} = ?</b>", "options": opts, "correct_idx": cidx}
    if tid == 4:
        a, b = random.randint(2, 9), random.randint(2, 6)
        opts, cidx = _make_numeric_options(a * b, 2)
        return {"type_id": 4, "prompt": f"Solve: <b>{a} × {b} = ?</b>", "options": opts, "correct_idx": cidx}
    if tid == 5:
        same, odds = random.choice(_ODD_SETS)
        odd = random.choice(odds)
        opts, cidx = _finalize_options(odd, same)
        return {"type_id": 5, "prompt": "Tap the <b>odd one out</b>", "options": opts, "correct_idx": cidx}
    if tid == 6:
        picked = random.sample(_COLORS, 4)
        opts, cidx = _finalize_options(picked[0][0], [x[0] for x in picked[1:]])
        return {"type_id": 6, "prompt": f"Tap the <b>{picked[0][1]}</b> circle", "options": opts, "correct_idx": cidx}
    if tid == 7:
        em = random.choice(_COUNT_EMOJIS)
        cnt = random.randint(3, 7)
        opts, cidx = _make_numeric_options(cnt, 1)
        return {"type_id": 7, "prompt": f"How many {em} are here?\n{em * cnt}", "options": opts, "correct_idx": cidx}
    if tid == 8:
        step = random.choice([2, 3, 5, 10])
        start = random.randint(1, 5) * step
        ans = start + 3 * step
        opts, cidx = _make_numeric_options(ans, 1)
        return {
            "type_id": 8,
            "prompt": f"Complete: <b>{start}, {start + step}, {start + 2 * step}, ?</b>",
            "options": opts,
            "correct_idx": cidx,
        }
    if tid == 9:
        word, ans, wrongs = random.choice(_OPPOSITES)
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 9, "prompt": f"Opposite of <b>{word}</b>?", "options": opts, "correct_idx": cidx}
    if tid == 10:
        idx = random.randint(0, 23)
        ch = chr(65 + idx)
        ans = chr(66 + idx)
        deltas = [-1, 2, 3, 4, -2]
        random.shuffle(deltas)
        wrongs = []
        for d in deltas:
            if len(wrongs) >= 3:
                break
            c = idx + 1 + d
            if 0 <= c < 26 and c != idx + 1:
                wrongs.append(chr(65 + c))
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 10, "prompt": f"Letter after <b>{ch}</b>?", "options": opts, "correct_idx": cidx}
    if tid == 11:
        country, ans, wrongs = random.choice(_CAPITALS)
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 11, "prompt": f"Capital of <b>{country}</b>?", "options": opts, "correct_idx": cidx}
    if tid == 12:
        picked = random.sample(_VEHICLES, 4)
        opts, cidx = _finalize_options(picked[0][0], [x[0] for x in picked[1:]])
        return {"type_id": 12, "prompt": f"Tap the <b>{picked[0][1]}</b>", "options": opts, "correct_idx": cidx}
    if tid == 13:
        picked = random.sample(_WEATHER, 4)
        opts, cidx = _finalize_options(picked[0][0], [x[0] for x in picked[1:]])
        return {"type_id": 13, "prompt": f"Tap the <b>{picked[0][1]}</b>", "options": opts, "correct_idx": cidx}
    if tid == 14:
        idx = random.randint(0, 6)
        ans = _DAYS[(idx + 1) % 7]
        wrongs = random.sample([d for d in _DAYS if d != ans], 3)
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 14, "prompt": f"Day after <b>{_DAYS_FULL[idx]}</b>?", "options": opts, "correct_idx": cidx}
    if tid == 15:
        nums = random.sample(range(12, 90), 4)
        ask_big = bool(random.randint(0, 1))
        ans = max(nums) if ask_big else min(nums)
        opts = [str(x) for x in nums]
        return {
            "type_id": 15,
            "prompt": "Tap the <b>BIGGEST</b> number" if ask_big else "Tap the <b>SMALLEST</b> number",
            "options": opts,
            "correct_idx": opts.index(str(ans)),
        }
    if tid == 16:
        word, ans, wrongs = random.choice(_WORD_NUMS)
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 16, "prompt": f"Tap: <b>{word}</b>", "options": opts, "correct_idx": cidx}
    if tid == 17:
        q, ans, wrongs = random.choice(_RIDDLES)
        opts, cidx = _finalize_options(ans, wrongs)
        return {"type_id": 17, "prompt": q, "options": opts, "correct_idx": cidx}
    if tid == 18:
        target = random.choice(_ARROWS)
        arr = list(_ARROWS)
        random.shuffle(arr)
        opts = [x[0] for x in arr]
        return {"type_id": 18, "prompt": f"Arrow pointing <b>{target[1]}</b>", "options": opts, "correct_idx": opts.index(target[0])}

    q, ans, wrongs = random.choice(_STUDY_FACTS)
    opts, cidx = _finalize_options(ans, wrongs)
    return {"type_id": 19, "prompt": q, "options": opts, "correct_idx": cidx}


# ==============================================================================
# DETERMINISTIC FNV-1A TOKEN DECODER (BIT-IDENTICAL TO CF WORKER v117)
# ==============================================================================

def _fnv1a32(text: str) -> int:
    h = 2166136261
    for ch in text:
        h ^= ord(ch) & 0xFF
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def decode_hvq_start_payload(payload: str, user_id: int) -> Optional[Dict[str, Any]]:
    """
    Parses hvq_<m|p><chat_b36>_<nonce4>_<5hex> and verifies authenticity for user_id.
    Returns {"chat_id", "nonce", "type_id", "btn_idx", "is_ok"} or None.
    """
    if not payload or not payload.startswith("hvq_"):
        return None
    parts = payload.split("_")
    if len(parts) != 4:
        return None
    _, chat_tok, nonce, hex_tail = parts
    if len(chat_tok) < 2 or chat_tok[0] not in ("m", "p") or len(hex_tail) != 5:
        return None
    try:
        mag = int(chat_tok[1:], 36)
        chat_id = -mag if chat_tok[0] == "m" else mag
        enc_v = int(hex_tail[:2], 16)
        got_tag = int(hex_tail[2:], 16)
    except Exception:
        return None

    mask = _fnv1a32(f"{HVQ_SALT}:{user_id}:{chat_id}:{nonce}")
    expected_tag = ((mask >> 8) ^ (enc_v * 31)) & 0xFFF
    if got_tag != expected_tag:
        return None

    v = enc_v ^ (mask & 0xFF)
    return {
        "chat_id": chat_id,
        "nonce": nonce,
        "type_id": (v >> 3) & 0x1F,
        "btn_idx": (v >> 1) & 0x03,
        "is_ok": bool(v & 1),
    }


# ==============================================================================
# CARD RENDERERS & HELPERS
# ==============================================================================

def _prune_old_state() -> None:
    now = time.time()
    if len(_SESSIONS) > 1500:
        cutoff = now - 86400
        dead = [k for k, v in _SESSIONS.items() if float(v.get("ts", 0)) < cutoff]
        for k in dead:
            sess = _SESSIONS.pop(k, None)
            if sess and sess.get("sid"):
                _SID_INDEX.pop(sess["sid"], None)
    if len(_PENDING_JR) > 2000:
        cutoff = now - 86400
        dead_u = [uid for uid, v in _PENDING_JR.items() if float(v.get("ts", 0)) < cutoff]
        for uid in dead_u:
            _PENDING_JR.pop(uid, None)


def _build_try_again_card(
    first_name: str,
    chat_title: str,
    quiz: Dict[str, Any],
    attempts_left: int,
    sid: str,
    *,
    is_fresh: bool = False,
) -> Tuple[str, InlineKeyboardMarkup]:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or "our community")
    if is_fresh:
        header = (
            f"✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴊᴏɪɴ ᴠᴇʀɪꜰɪᴄᴀᴛɪᴏɴ</b>\n"
            f"━━━━━━━━━━━━━━\n\n"
            f"Hello, <b>{safe_name}</b> 🌸\n"
            f"Thanks for asking to join <b>{safe_group}</b>.\n"
            f"Please answer one quick question so the admins know you're a real person.\n\n"
        )
    else:
        header = (
            f"✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴛʀʏ ᴀɢᴀɪɴ</b>\n"
            f"━━━━━━━━━━━━━━\n\n"
            f"That wasn't the right one, <b>{safe_name}</b> — try this quick check instead!\n\n"
        )

    text = (
        f"{header}"
        f"<blockquote>❝ <b>𝗤𝘂𝗶𝗰𝗸 𝗖𝗵𝗲𝗰𝗸</b> ❞\n"
        f"{quiz['prompt']}\n\n"
        f"🎯 ᴀᴛᴛᴇᴍᴘᴛꜱ ʟᴇꜰᴛ · <b>{attempts_left}</b>\n"
        f"⏳ ɴᴏ ᴛɪᴍᴇ ʟɪᴍɪᴛ</blockquote>"
    )
    opts = quiz["options"]
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(str(opts[0]), callback_data=f"hvq:{sid}:0"),
            InlineKeyboardButton(str(opts[1]), callback_data=f"hvq:{sid}:1"),
        ],
        [
            InlineKeyboardButton(str(opts[2]), callback_data=f"hvq:{sid}:2"),
            InlineKeyboardButton(str(opts[3]), callback_data=f"hvq:{sid}:3"),
        ],
    ])
    return text, kb


def _build_passed_card(first_name: str, chat_title: str) -> str:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or "our community")
    return (
        f"✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴠᴇʀɪꜰɪᴄᴀᴛɪᴏɴ ᴘᴀꜱꜱᴇᴅ</b>\n"
        f"━━━━━━━━━━━━━━\n\n"
        f"Awesome, <b>{safe_name}</b>! You're verified. 🌸\n\n"
        f"<blockquote>"
        f"🛡 Your request to join <b>{safe_group}</b> is now marked <b>Human Verified</b>.\n"
        f"🕰 Admins check requests by hand, so it may take a little while.\n"
        f"🔔 You'll be added automatically the moment they approve you!"
        f"</blockquote>\n\n"
        f"Sit tight, keep studying, and stay focused — I'll message you here as soon as you're in! ✨"
    )


def _build_failed_card() -> str:
    return (
        "✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴄʜᴇᴄᴋ ɴᴏᴛ ᴘᴀꜱꜱᴇᴅ</b>\n"
        "━━━━━━━━━━━━━━\n"
        "That wasn't the right answer this time. 😔\n"
        "I've let the admins know. They will decide on your request."
    )


async def _resolve_chat_title(bot, chat_id: int, cached_title: str = "") -> str:
    if cached_title:
        return cached_title
    with contextlib.suppress(Exception):
        ch = await bot.get_chat(chat_id)
        t = str(getattr(ch, "title", None) or "").strip()
        if t:
            return t
    return "our community"


async def _handle_pass(
    bot,
    *,
    chat_id: int,
    user_id: int,
    first_name: str,
    full_name: str,
    username: str,
    cached_title: str = "",
) -> str:
    is_first = True
    chat_title = cached_title
    with contextlib.suppress(Exception):
        from app.services import join_request_autodm as jra
        is_first, db_title = await asyncio.to_thread(jra._mark_human_verified_sync, chat_id, user_id)
        if db_title:
            chat_title = db_title
        jra._HUMAN_VERIFIED_CACHE[(chat_id, user_id)] = time.monotonic()

    chat_title = await _resolve_chat_title(bot, chat_id, chat_title)
    _PENDING_JR.pop(user_id, None)

    if is_first:
        with contextlib.suppress(Exception):
            from app.services import join_request_autodm as jra
            await jra._send_owner_only_human_verify_ping(
                bot,
                chat_id=chat_id,
                chat_title=chat_title,
                user_id=user_id,
                full_name=full_name,
                username=username,
            )

    return _build_passed_card(first_name, chat_title)


async def _notify_admins_check_failed(
    bot,
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    full_name: str,
    username: str,
) -> None:
    recipients: Set[int] = set()
    with contextlib.suppress(Exception):
        from app.services.guard_multi_approver import get_all_guard_recipient_ids
        recipients.update(int(x) for x in get_all_guard_recipient_ids())
    if not recipients:
        with contextlib.suppress(Exception):
            from app.services import join_request_autodm as jra
            owner_ids = getattr(jra, "OWNER_IDS", None) or getattr(jra, "_OWNER_IDS", None) or []
            for oid in owner_ids:
                recipients.add(int(oid))
    if not recipients:
        return

    safe_name = html.escape(full_name or "Member")
    safe_group = html.escape(chat_title or f"Chat {chat_id}")
    uname_line = f"@{html.escape(username)}" if username else "<i>no username</i>"
    alert_text = (
        f"⚠️ <b>ELISHA · HUMAN CHECK NOT PASSED (0/3)</b>\n"
        f"━━━━━━━━━━━━━━\n"
        f"👤 <b>Applicant:</b> <a href=\"tg://user?id={user_id}\">{safe_name}</a> ({uname_line})\n"
        f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
        f"🏘 <b>Group:</b> <b>{safe_group}</b>\n\n"
        f"<blockquote>All 3 verification attempts failed. Request was <b>NOT</b> auto-declined — please review manually.</blockquote>"
    )
    for rid in recipients:
        with contextlib.suppress(Exception):
            await bot.send_message(
                chat_id=rid,
                text=alert_text,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )


# ==============================================================================
# HANDLERS
# ==============================================================================

async def on_track_join_request_for_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Passively tracks pending join requests for Unblock Auto-Resend & session reset."""
    jr = update.chat_join_request
    if not jr or not jr.from_user or jr.from_user.is_bot:
        return
    uid = int(jr.from_user.id)
    cid = int(jr.chat.id)
    ctitle = str(jr.chat.title or f"Group {cid}")
    fname = str(jr.from_user.first_name or "Friend")
    _prune_old_state()
    _PENDING_JR[uid] = {
        "chat_id": cid,
        "chat_title": ctitle,
        "first_name": fname,
        "ts": time.time(),
    }
    # Clear any stale failed session if the user re-submitted a brand new join request
    old_sess = _SESSIONS.get((uid, cid))
    if old_sess and old_sess.get("status") == "failed" and (time.time() - float(old_sess.get("ts", 0)) > 15):
        _SESSIONS.pop((uid, cid), None)
        if old_sess.get("sid"):
            _SID_INDEX.pop(old_sess["sid"], None)


async def on_hvq_start_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles /start hvq_... from the 4 buttons on Attempt 1 (Cloudflare v117)."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return
    args = context.args or []
    if not args:
        return
    payload = str(args[0]).strip()
    if not payload.startswith("hvq_"):
        return

    uid = int(user.id)
    decoded = decode_hvq_start_payload(payload, uid)
    if not decoded:
        await msg.reply_text(
            "⚠️ This verification link is invalid or expired. Please use the latest verification message.",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    chat_id = int(decoded["chat_id"])
    nonce = str(decoded["nonce"])
    type_id = int(decoded["type_id"])
    is_ok = bool(decoded["is_ok"])

    first_name = str(user.first_name or "Friend")
    last_name = str(user.last_name or "")
    full_name = " ".join(p for p in (first_name, last_name) if p).strip() or "Member"
    username = str(user.username or "").strip()

    pend = _PENDING_JR.get(uid) or {}
    cached_title = str(pend.get("chat_title") or "") if int(pend.get("chat_id") or 0) == chat_id else ""

    _prune_old_state()
    skey = (uid, chat_id)
    existing = _SESSIONS.get(skey)

    # Prevent cheating by tapping multiple Attempt 1 buttons from the same message
    if existing and existing.get("nonce") == nonce:
        st = existing.get("status")
        if st == "passed":
            ctitle = await _resolve_chat_title(context.bot, chat_id, existing.get("chat_title") or cached_title)
            await msg.reply_text(_build_passed_card(first_name, ctitle), parse_mode="HTML")
            raise ApplicationHandlerStop
        if st == "failed":
            await msg.reply_text(_build_failed_card(), parse_mode="HTML")
            raise ApplicationHandlerStop
        if st == "active":
            text, kb = _build_try_again_card(
                first_name,
                existing.get("chat_title") or cached_title,
                existing["quiz"],
                int(existing["attempts_left"]),
                existing["sid"],
            )
            await msg.reply_text(text, parse_mode="HTML", reply_markup=kb)
            raise ApplicationHandlerStop

    if is_ok:
        _SESSIONS[skey] = {
            "nonce": nonce,
            "status": "passed",
            "chat_title": cached_title,
            "ts": time.time(),
        }
        passed_txt = await _handle_pass(
            context.bot,
            chat_id=chat_id,
            user_id=uid,
            first_name=first_name,
            full_name=full_name,
            username=username,
            cached_title=cached_title,
        )
        await msg.reply_text(passed_txt, parse_mode="HTML", disable_web_page_preview=True)
        raise ApplicationHandlerStop

    # Attempt 1 WRONG -> Start Attempt 2 with a DIFFERENT type (2 attempts left)
    chat_title = await _resolve_chat_title(context.bot, chat_id, cached_title)
    used_types: Set[int] = {type_id}
    next_quiz = generate_quiz(exclude_types=used_types)
    used_types.add(int(next_quiz["type_id"]))
    sid = secrets.token_hex(4)

    _SESSIONS[skey] = {
        "sid": sid,
        "nonce": nonce,
        "status": "active",
        "chat_id": chat_id,
        "chat_title": chat_title,
        "attempts_left": MAX_ATTEMPTS - 1,  # 2
        "used_types": used_types,
        "quiz": next_quiz,
        "ts": time.time(),
    }
    _SID_INDEX[sid] = skey

    text, kb = _build_try_again_card(first_name, chat_title, next_quiz, MAX_ATTEMPTS - 1, sid)
    await msg.reply_text(text, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    raise ApplicationHandlerStop


async def on_hvq_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles Attempt 2 & Attempt 3 (and Unblock-Resend Attempt 1) inline button taps."""
    query = update.callback_query
    user = update.effective_user
    if not query or not user or not query.data or not query.data.startswith("hvq:"):
        return

    parts = query.data.split(":")
    if len(parts) != 3:
        with contextlib.suppress(Exception):
            await query.answer()
        return

    sid = parts[1]
    try:
        picked_idx = int(parts[2])
    except Exception:
        with contextlib.suppress(Exception):
            await query.answer()
        return

    uid = int(user.id)
    skey = _SID_INDEX.get(sid)
    sess = _SESSIONS.get(skey) if skey else None
    if not sess or skey[0] != uid:
        with contextlib.suppress(Exception):
            await query.answer("This check has expired.", show_alert=False)
        with contextlib.suppress(BadRequest, Exception):
            await query.edit_message_reply_markup(reply_markup=None)
        raise ApplicationHandlerStop

    st = sess.get("status")
    if st != "active":
        with contextlib.suppress(Exception):
            await query.answer("Already completed.")
        with contextlib.suppress(BadRequest, Exception):
            await query.edit_message_reply_markup(reply_markup=None)
        raise ApplicationHandlerStop

    chat_id = int(sess["chat_id"])
    chat_title = str(sess.get("chat_title") or "our community")
    first_name = str(user.first_name or "Friend")
    last_name = str(user.last_name or "")
    full_name = " ".join(p for p in (first_name, last_name) if p).strip() or "Member"
    username = str(user.username or "").strip()

    quiz = sess["quiz"]
    is_correct = picked_idx == int(quiz["correct_idx"])

    if is_correct:
        with contextlib.suppress(Exception):
            await query.answer("✅ Verified!")
        sess["status"] = "passed"
        sess["ts"] = time.time()
        passed_txt = await _handle_pass(
            context.bot,
            chat_id=chat_id,
            user_id=uid,
            first_name=first_name,
            full_name=full_name,
            username=username,
            cached_title=chat_title,
        )
        with contextlib.suppress(BadRequest, Exception):
            await query.edit_message_text(
                passed_txt,
                parse_mode="HTML",
                reply_markup=None,
                disable_web_page_preview=True,
            )
        raise ApplicationHandlerStop

    # Wrong answer
    rem = int(sess.get("attempts_left", 1)) - 1
    if rem > 0:
        with contextlib.suppress(Exception):
            await query.answer(f"❌ Wrong! {rem} attempt(s) left.")
        used_types: Set[int] = set(sess.get("used_types") or ())
        next_quiz = generate_quiz(exclude_types=used_types)
        used_types.add(int(next_quiz["type_id"]))
        sess["attempts_left"] = rem
        sess["used_types"] = used_types
        sess["quiz"] = next_quiz
        sess["ts"] = time.time()

        text, kb = _build_try_again_card(first_name, chat_title, next_quiz, rem, sid)
        with contextlib.suppress(BadRequest, Exception):
            await query.edit_message_text(
                text,
                parse_mode="HTML",
                reply_markup=kb,
                disable_web_page_preview=True,
            )
        raise ApplicationHandlerStop

    # All 3 tries exhausted -> CHECK NOT PASSED (No auto-decline!)
    with contextlib.suppress(Exception):
        await query.answer("Check not passed.")
    sess["attempts_left"] = 0
    sess["status"] = "failed"
    sess["ts"] = time.time()
    _PENDING_JR.pop(uid, None)

    with contextlib.suppress(BadRequest, Exception):
        await query.edit_message_text(
            _build_failed_card(),
            parse_mode="HTML",
            reply_markup=None,
            disable_web_page_preview=True,
        )

    await _notify_admins_check_failed(
        context.bot,
        chat_id=chat_id,
        chat_title=chat_title,
        user_id=uid,
        full_name=full_name,
        username=username,
    )
    raise ApplicationHandlerStop


async def on_private_unblock_resend(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Detects when a user unblocks Elisha in private chat (kicked -> member)
    and automatically sends them a fresh 20-type Quick Check if they have a pending request!
    """
    mcm = update.my_chat_member
    if not mcm or not mcm.chat or mcm.chat.type != "private":
        return
    old_st = str(getattr(mcm.old_chat_member, "status", "") or "").lower()
    new_st = str(getattr(mcm.new_chat_member, "status", "") or "").lower()
    if old_st not in ("kicked", "left") or new_st != "member":
        return

    user = mcm.from_user
    if not user or user.is_bot:
        return
    uid = int(user.id)

    pend = _PENDING_JR.get(uid)
    if not pend or (time.time() - float(pend.get("ts", 0)) > 86400):
        # Fallback: check recent blocked/failed log in join_request_dm_logs DB
        with contextlib.suppress(Exception):
            from app.services import join_request_autodm as jra
            def _lookup_recent():
                con = jra._db_connect()
                try:
                    row = con.execute(
                        """
                        SELECT chat_id, chat_title, created_ts
                        FROM join_request_dm_logs
                        WHERE user_id = ?
                        ORDER BY id DESC
                        LIMIT 1
                        """,
                        (uid,),
                    ).fetchone()
                    return dict(row) if row else None
                finally:
                    con.close()
            row = await asyncio.to_thread(_lookup_recent)
            if row and (time.time() - float(row.get("created_ts") or 0) <= 86400):
                pend = {
                    "chat_id": int(row["chat_id"]),
                    "chat_title": str(row.get("chat_title") or "our community"),
                    "first_name": str(user.first_name or "Friend"),
                    "ts": time.time(),
                }
    if not pend:
        return

    chat_id = int(pend["chat_id"])
    chat_title = str(pend.get("chat_title") or "our community")
    first_name = str(user.first_name or pend.get("first_name") or "Friend")

    # Don't resend if already passed
    skey = (uid, chat_id)
    old_sess = _SESSIONS.get(skey)
    if old_sess and old_sess.get("status") == "passed":
        return

    quiz = generate_quiz()
    sid = secrets.token_hex(4)
    _SESSIONS[skey] = {
        "sid": sid,
        "nonce": f"ub_{sid}",
        "status": "active",
        "chat_id": chat_id,
        "chat_title": chat_title,
        "attempts_left": MAX_ATTEMPTS,
        "used_types": {int(quiz["type_id"])},
        "quiz": quiz,
        "ts": time.time(),
    }
    _SID_INDEX[sid] = skey

    text, kb = _build_try_again_card(first_name, chat_title, quiz, MAX_ATTEMPTS, sid, is_fresh=True)
    with contextlib.suppress(Exception):
        await context.bot.send_message(
            chat_id=uid,
            text=text,
            parse_mode="HTML",
            reply_markup=kb,
            disable_web_page_preview=True,
        )


def register_join_verify_quiz(application: Application) -> None:
    application.add_handler(ChatJoinRequestHandler(on_track_join_request_for_quiz), group=-998)
    application.add_handler(CommandHandler("start", on_hvq_start_deeplink), group=-22)
    application.add_handler(CallbackQueryHandler(on_hvq_callback, pattern=r"^hvq:"), group=45)
    application.add_handler(
        ChatMemberHandler(on_private_unblock_resend, ChatMemberHandler.MY_CHAT_MEMBER),
        group=-22,
    )
    print("✅ ELISHA 20-Type 3-Try Join Verification + Unblock Auto-Resend (v117) registered!", flush=True)

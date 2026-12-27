"""
app/handlers/dm_promo.py — ELISHA Scholar's Kingdom DM Invite Card + Stats & Tap Tracking.

ELISHA-SAFE ADAPTATION:
- Uses its own isolated SQLite table inside data/promo_hub.db (zero impact on ELISHA's main DB).
- Dynamically picks a free handler group (never collides with ELISHA's -97 or DM handlers).
- Does NOT block ELISHA's /start recipient recorder or other DM features.
- Smart Mode (switchable with 1 tap inside /promostats):
    * "first" (DEFAULT — ELISHA-safe): sends the Scholar's Kingdom card when a user DMs ELISHA
      for the very first time, OR whenever anyone sends /join (owner can preview with /join too).
      Regular ongoing DM chats with ELISHA AI stay completely undisturbed!
    * "every": sends the card on every non-owner private message (original roaster-bot mode).
    * "off": pauses automatic DM cards while keeping /join and /promostats active.
"""

from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import csv
import html
import io
import json
import logging
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

logger = logging.getLogger("elisha.dm_promo")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = str(BASE_DIR / "data" / "promo_hub.db")

JOIN_LINK = "https://t.me/+EC2B1tRO7Qo3NTY1"
BUTTON_TEXT = "✨ Join Scholar’s Kingdom ✨"
MIN_GAP_SECONDS = 2.0
TRACK_TAPS = True
NOTIFY_OWNER_NEW_USER = True
NOTIFY_OWNER_FIRST_TAP = True
LIST_LIMIT = 20
TAP_CALLBACK = "dmp:join"
MODE_CALLBACK_PREFIX = "dmp:mode:"
IST = ZoneInfo("Asia/Kolkata")

PROMO_TEXT = (
    "꒰ა ✨ <b>𝑯𝒆𝒍𝒍𝒐, 𝒍𝒊𝒕𝒕𝒍𝒆 𝒔𝒕𝒂𝒓!</b> ໒꒱\n"
    "૮₍ ˶ᵔ ᵕ ᵔ˶ ₎ა 🩷\n"
    "\n"
    "<i>Psst… I've got a little invitation just for you!</i> 🌷🧸\n"
    "\n"
    "Welcome to your gateway to\n"
    "✨ <b>𝑺𝒄𝒉𝒐𝒍𝒂𝒓’𝒔 𝑲𝒊𝒏𝒈𝒅𝒐𝒎</b> ✨\n"
    "\n"
    "<blockquote>"
    "✨ A lovely community for NEET × JEE aspirants\n"
    "📚 Study discussions &amp; resources\n"
    "📝 Group quizzes &amp; MCQ practice\n"
    "🏆 Leaderboards &amp; friendly competition\n"
    "🌙 Motivation, growth &amp; study buddies"
    "</blockquote>\n"
    "\n"
    "Whether you're dreaming of a white coat 🩺 or an engineering future ⚡, there's a place for you here!\n"
    "\n"
    "୨ৎ ♡ <b>Tap the button below and meet your new study family!</b> 🧸💌\n"
    "\n"
    "━━━━━━━━━━━━━━━━\n"
    "\n"
    "<blockquote>"
    "🌷 <i>Little steps today, beautiful achievements tomorrow.</i>\n"
    "꒰ა <b>𝑲𝒆𝒆𝒑 𝒅𝒓𝒆𝒂𝒎𝒊𝒏𝒈, 𝒌𝒆𝒆𝒑 𝒈𝒓𝒐𝒘𝒊𝒏𝒈, 𝒍𝒊𝒕𝒕𝒍𝒆 𝒔𝒕𝒂𝒓!</b> ✨🩷 ໒꒱"
    "</blockquote>"
)

_last_sent: dict[int, float] = {}
_ready_for: str | None = None


@contextlib.contextmanager
def _db():
    global _ready_for
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        if _ready_for != DB_PATH:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS promo_users (
                    user_id INTEGER PRIMARY KEY,
                    first_name TEXT,
                    username TEXT,
                    first_ts REAL NOT NULL,
                    last_ts REAL NOT NULL,
                    msg_count INTEGER NOT NULL DEFAULT 0,
                    tap_count INTEGER NOT NULL DEFAULT 0,
                    first_tap_ts REAL,
                    last_tap_ts REAL
                );
                CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
            """)
            _ready_for = DB_PATH
        yield con
    finally:
        con.close()


def get_dm_mode() -> str:
    """'first' (default, ELISHA-safe), 'every' (every DM), or 'off' (/join only)."""
    with _db() as con:
        r = con.execute("SELECT v FROM kv WHERE k='dm_promo_mode'").fetchone()
    if r:
        try:
            val = json.loads(r["v"])
            if val in ("first", "every", "off"):
                return val
        except Exception:
            pass
    return "first"


def set_dm_mode(mode: str) -> str:
    m = mode if mode in ("first", "every", "off") else "first"
    with _db() as con:
        con.execute(
            "INSERT INTO kv (k, v) VALUES ('dm_promo_mode', ?) "
            "ON CONFLICT(k) DO UPDATE SET v=excluded.v",
            (json.dumps(m),),
        )
    return m


def _keyboard() -> InlineKeyboardMarkup:
    base = (
        InlineKeyboardMarkup([[InlineKeyboardButton(BUTTON_TEXT, callback_data=TAP_CALLBACK)]])
        if TRACK_TAPS
        else InlineKeyboardMarkup([[InlineKeyboardButton(BUTTON_TEXT, url=JOIN_LINK)]])
    )
    try:
        from app.services.easy_buttons_pro import merge_easy_buttons
        merged = merge_easy_buttons("dm_promo_card", chat_id=0, base_markup=base, is_group=False)
        if merged is not None:
            return merged
    except Exception:
        pass
    return base


def record_message(user) -> bool:
    """Count one message from this person. Returns True if brand new."""
    now = time.time()
    name = " ".join(x for x in (getattr(user, "first_name", None), getattr(user, "last_name", None)) if x) or ""
    with _db() as con:
        r = con.execute("SELECT 1 FROM promo_users WHERE user_id=?", (user.id,)).fetchone()
        if r is None:
            con.execute(
                "INSERT INTO promo_users (user_id, first_name, username, first_ts, last_ts, msg_count) "
                "VALUES (?,?,?,?,?,1)",
                (user.id, name, getattr(user, "username", None), now, now),
            )
            return True
        con.execute(
            "UPDATE promo_users SET first_name=?, username=?, last_ts=?, msg_count=msg_count+1 WHERE user_id=?",
            (name, getattr(user, "username", None), now, user.id),
        )
        return False


def record_tap(user) -> bool:
    """Count one tap of the join button. Returns True on first tap."""
    now = time.time()
    name = " ".join(x for x in (getattr(user, "first_name", None), getattr(user, "last_name", None)) if x) or ""
    with _db() as con:
        row = con.execute("SELECT tap_count FROM promo_users WHERE user_id=?", (user.id,)).fetchone()
        if row is None:
            con.execute(
                "INSERT INTO promo_users (user_id, first_name, username, first_ts, last_ts, msg_count, "
                "tap_count, first_tap_ts, last_tap_ts) VALUES (?,?,?,?,?,0,1,?,?)",
                (user.id, name, getattr(user, "username", None), now, now, now, now),
            )
            return True
        first = (row["tap_count"] or 0) == 0
        con.execute(
            "UPDATE promo_users SET tap_count=tap_count+1, last_tap_ts=?, "
            "first_tap_ts=COALESCE(first_tap_ts, ?) WHERE user_id=?",
            (now, now, user.id),
        )
        return first


def get_stats():
    with _db() as con:
        summary = dict(con.execute(
            "SELECT COUNT(*) AS people, COALESCE(SUM(msg_count),0) AS msgs, "
            "COALESCE(SUM(CASE WHEN tap_count>0 THEN 1 ELSE 0 END),0) AS tappers, "
            "COALESCE(SUM(tap_count),0) AS taps FROM promo_users"
        ).fetchone())
        everyone = [dict(r) for r in con.execute("SELECT * FROM promo_users ORDER BY first_ts DESC").fetchall()]
        tappers = [dict(r) for r in con.execute("SELECT * FROM promo_users WHERE tap_count>0 ORDER BY first_tap_ts DESC").fetchall()]
    return summary, everyone, tappers


def _who(row) -> str:
    name = html.escape((row["first_name"] or "").strip() or "Unknown")
    out = f'<a href="tg://user?id={row["user_id"]}">{name}</a>'
    if row.get("username"):
        out += f" (@{html.escape(row['username'])})"
    return out


def _when(ts) -> str:
    return datetime.fromtimestamp(ts, IST).strftime("%d %b, %I:%M %p").lstrip("0") if ts else "—"


async def _tell_owners(bot, text: str) -> None:
    for oid in OWNER_IDS:
        try:
            await bot.send_message(chat_id=oid, text=text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)
        except Exception:
            logger.debug("dm_promo: could not DM owner %s", oid, exc_info=True)


def _render_stats_screen() -> tuple[str, InlineKeyboardMarkup, list[dict]]:
    summary, everyone, tappers = get_stats()
    people, tapped = summary["people"], summary["tappers"]
    rate = f" ({tapped * 100 // people}%)" if people else ""
    mode = get_dm_mode()
    mode_label = {
        "first": "🟢 First DM + /join (ELISHA-safe)",
        "every": "🔥 Every DM + /join",
        "off": "⏸ /join Only (Auto DM OFF)",
    }[mode]

    lines = [
        "📊 <b>DM Invite Stats</b>",
        "",
        f"⚙️ <b>Card Mode:</b> {mode_label}",
        f"👥 People who messaged: <b>{people}</b>",
        f"💬 Messages received: <b>{summary['msgs']}</b>",
        f"🔗 People who tapped Join: <b>{tapped}</b>{rate}",
        f"👆 Total button taps: <b>{summary['taps']}</b>",
    ]
    lines += ["", f"🆕 <b>Latest people</b> (newest {min(LIST_LIMIT, len(everyone))} of {len(everyone)})"]
    for i, r in enumerate(everyone[:LIST_LIMIT], 1):
        lines.append(f"{i}. {_who(r)} · {r['msg_count']} msg · {_when(r['first_ts'])}")
    if not everyone:
        lines.append("<i>nobody yet</i>")

    lines += ["", f"🔗 <b>Tapped Join</b> (newest {min(LIST_LIMIT, len(tappers))} of {len(tappers)})"]
    for i, r in enumerate(tappers[:LIST_LIMIT], 1):
        lines.append(f"{i}. {_who(r)} · {r['tap_count']}× · {_when(r['first_tap_ts'])}")
    if not tappers:
        lines.append("<i>nobody yet</i>")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(("✅ " if mode == "first" else "") + "First DM", callback_data="dmp:mode:first"),
            InlineKeyboardButton(("✅ " if mode == "every" else "") + "Every DM", callback_data="dmp:mode:every"),
            InlineKeyboardButton(("✅ " if mode == "off" else "") + "/join Only", callback_data="dmp:mode:off"),
        ],
        [InlineKeyboardButton("⚡ Easy Buttons (DM Promo Card)", callback_data="ebtn:open:dm_promo_card:0")],
    ])
    return "\n".join(lines), kb, everyone


async def on_tap(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = q.from_user if q else None
    if not q or not user or user.is_bot:
        return
    try:
        first = record_tap(user)
    except Exception:
        logger.exception("dm_promo: tap record failed")
        first = False
    with contextlib.suppress(Exception):
        await q.answer("Opening your invite 💌")
    try:
        chat_id = q.message.chat.id if q.message else user.id
        await context.bot.send_message(
            chat_id=chat_id,
            text="💌 <b>Here’s your invite, future star!</b>\n\nTap below to step into the family ✨",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("💗 Join now 💗", url=JOIN_LINK)]]),
        )
    except Exception:
        logger.debug("dm_promo: could not send link to %s", user.id, exc_info=True)
    if first and NOTIFY_OWNER_FIRST_TAP:
        await _tell_owners(
            context.bot,
            f"🔗 {_who({'user_id': user.id, 'first_name': user.full_name, 'username': user.username})} "
            "<b>tapped the join button</b>.",
        )


async def on_mode_switch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = q.from_user if q else None
    if not q or not user or user.id not in OWNER_IDS:
        if q:
            await q.answer("Owner only.", show_alert=True)
        return
    new_mode = (q.data or "").replace(MODE_CALLBACK_PREFIX, "", 1)
    set_dm_mode(new_mode)
    await q.answer(f"DM Invite mode: {new_mode}")
    txt, kb, _ = _render_stats_screen()
    with contextlib.suppress(Exception):
        await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)


async def promostats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user, msg = update.effective_user, update.effective_message
    if not user or not msg or user.id not in OWNER_IDS:
        return
    txt, kb, everyone = _render_stats_screen()
    await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)

    if everyone:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["user_id", "name", "username", "messages", "first_message", "last_message",
                    "tapped_join", "taps", "first_tap", "last_tap"])
        for r in everyone:
            w.writerow([
                r["user_id"], r["first_name"], r["username"] or "", r["msg_count"],
                _when(r["first_ts"]), _when(r["last_ts"]),
                "yes" if (r["tap_count"] or 0) > 0 else "no", r["tap_count"] or 0,
                _when(r["first_tap_ts"]), _when(r["last_tap_ts"]),
            ])
        data = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
        data.name = "invite_stats.csv"
        await msg.reply_document(
            document=data,
            filename="invite_stats.csv",
            caption="Everyone who messaged, with who tapped the join button 📎",
        )


async def join_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Explicit /join command — works for everyone (including owner preview) in DM or group."""
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat:
        return
    try:
        await context.bot.send_message(
            chat_id=chat.id,
            text=(__import__("app.services.easy_buttons_pro", fromlist=["get_slot_custom_text"]).get_slot_custom_text("dm_promo_card", default_text=PROMO_TEXT)),
            parse_mode=ParseMode.HTML,
            reply_markup=_keyboard(),
            disable_web_page_preview=True,
        )
    except TelegramError:
        pass


def _is_join_command(text: str | None) -> bool:
    first = (text or "").strip().split(maxsplit=1)[0].lower() if (text or "").strip() else ""
    return first == "/join" or first.startswith("/join@")


async def on_private_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user, chat, msg = update.effective_user, update.effective_chat, update.effective_message
    if not user or user.is_bot or not chat or chat.type != "private" or not msg:
        return
    if user.id in OWNER_IDS:
        return  # Owner DM is reserved for ELISHA controls & Promo Hub; owner can use /join to preview
    if _is_join_command(msg.text):
        return  # Handled directly by join_command

    # Skip tracked promo deep links (/start pc_...) so user doesn't get double-carded
    txt_strip = (msg.text or "").strip()
    if txt_strip.lower().startswith("/start pc_"):
        return

    try:
        is_new = record_message(user)
    except Exception:
        logger.exception("dm_promo: stats record failed")
        is_new = False

    if is_new and NOTIFY_OWNER_NEW_USER:
        try:
            total = get_stats()[0]["people"]
        except Exception:
            total = "?"
        who = _who({"user_id": user.id, "first_name": user.full_name, "username": user.username})
        context.application.create_task(
            _tell_owners(
                context.bot,
                f"🆕 {who} <b>messaged ELISHA</b> for the first time.\n👥 Total people so far: <b>{total}</b>",
            )
        )

    mode = get_dm_mode()
    if mode == "off":
        return
    if mode == "first" and not is_new:
        return

    now = time.monotonic()
    if now - _last_sent.get(user.id, -1e9) < MIN_GAP_SECONDS:
        return
    _last_sent[user.id] = now
    if len(_last_sent) > 5000:
        _last_sent.clear()

    try:
        await context.bot.send_message(
            chat_id=chat.id,
            text=(__import__("app.services.easy_buttons_pro", fromlist=["get_slot_custom_text"]).get_slot_custom_text("dm_promo_card", default_text=PROMO_TEXT)),
            parse_mode=ParseMode.HTML,
            reply_markup=_keyboard(),
            disable_web_page_preview=True,
        )
    except TelegramError as exc:
        logger.debug("dm_promo: send to %s skipped: %s", user.id, exc)
    except Exception:
        logger.exception("dm_promo: unexpected failure sending to %s", user.id)


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    """Safe non-conflicting installer for ELISHA BOT."""
    priv_grp = _pick_free_group(app, preferred=31, step=1)
    cmd_grp = _pick_free_group(app, preferred=32, step=1)

    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE & ~filters.StatusUpdate.ALL,
            on_private_message,
            block=False,
        ),
        group=priv_grp,
    )
    app.add_handler(CommandHandler("join", join_command), group=cmd_grp)
    app.add_handler(CommandHandler("promostats", promostats_command), group=cmd_grp)
    app.add_handler(CallbackQueryHandler(on_tap, pattern=rf"^{TAP_CALLBACK}$"), group=cmd_grp)
    app.add_handler(CallbackQueryHandler(on_mode_switch, pattern=rf"^{MODE_CALLBACK_PREFIX}(first|every|off)$"), group=cmd_grp)
    print(f"✅ ELISHA DM Invite Promo registered (priv_group={priv_grp}, cmd_group={cmd_grp}, mode={get_dm_mode()})", flush=True)


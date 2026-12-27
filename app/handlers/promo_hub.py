"""
app/handlers/promo_hub.py — ELISHA Promo Hub (Full Scheduled Promotion & Broadcast Engine).

ELISHA-SAFE ADAPTATION:
- Runs inside ELISHA's Application with its own isolated SQLite WAL DB (data/promo_hub.db).
  Never modifies ELISHA's main SQLAlchemy database or existing moderation handlers.
- Reads ELISHA's approved groups automatically for "🌐 All approved groups".
- Uses ELISHA's Groq API keys (.env / environment) for ✨ AI Variants (plain & funny Hinglish).
- Dynamically selects free PTB handler groups so it NEVER collides with ELISHA's
  Total Silence, Sticker Silence, Owner AI Commands, or ChatAutomation PRO.

OWNER-ONLY DM COMMANDS:
  /promo     Full Promo Hub control panel (campaigns, creatives, buttons, groups/channels, schedule, behaviour, stats)
  /blast     Quick one-off promo blast (send message -> pick targets -> send now)
  /cancel    Cancel any active wizard step
"""

from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import copy
import csv
import datetime as dt
import html
import io
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

from telegram import (
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.handlers import promo_core as core
from app.handlers import promo_recurring_core as rc

logger = logging.getLogger("elisha.promo_hub")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
BASE_DIR = Path(__file__).resolve().parents[2]

HTML = ParseMode.HTML
IST = core.IST
DB_PATH = str(BASE_DIR / "data" / "promo_hub.db")
JOB_INTERVAL_SECONDS = 30
WIZARD_TTL_SECONDS = 15 * 60
PREVIEW_LIFETIME_SECONDS = 120
CAPTION_MAX = 1024
SEND_PAUSE = 0.5
_NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

_DEAD_CHAT_HINTS = (
    "chat not found", "bot was kicked", "bot is not a member", "message thread not found",
    "forum topic not found", "group chat was deleted", "have no rights to send",
    "not enough rights to send", "need administrator rights in the channel",
    "channel_private", "chat_write_forbidden",
)

_QUICK_PLANS = {
    "d8": ("⚡ Daily 8 AM", 8, 0, 1440, None, None),
    "d18": ("⚡ Daily 6 PM", 18, 0, 1440, None, None),
    "h3": ("⚡ Every 3h · 8AM–10PM", 8, 0, 180, 480, 1320),
    "h2": ("⚡ Every 2h · 9AM–9PM", 9, 0, 120, 540, 1260),
}
_GAP_PRESETS = [0, 10, 20, 30, 60]
_DEL_PRESETS = [None, 60, 360, 720, 1440, 2880]
_JITTER_PRESETS = [0, 5, 10, 20, 30, 60]
_MAX_PRESETS = [None, 1, 5, 10, 30, 100]
_REPEAT_PRESETS = [
    ("30 min", 30), ("1 hour", 60), ("2 hours", 120), ("3 hours", 180), ("6 hours", 360),
    ("12 hours", 720), ("Daily", 1440), ("2 days", 2880), ("Weekly", 10080),
]

GROUPS_PROVIDER = None
CHANNELS_PROVIDER = None

_ELISHA_GROUPS_CACHE: dict[int, str] = {}
_ELISHA_GROUPS_CACHE_TS: float = 0.0


# ==========================================================================
# storage (isolated data/promo_hub.db)
# ==========================================================================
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
                CREATE TABLE IF NOT EXISTS campaigns (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sends (id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL, message_id INTEGER, ts REAL NOT NULL, ok INTEGER NOT NULL, error TEXT);
                CREATE INDEX IF NOT EXISTS sends_chat ON sends(chat_id, ok, ts);
                CREATE INDEX IF NOT EXISTS sends_camp ON sends(campaign_id, ts);
                CREATE TABLE IF NOT EXISTS clicks (id INTEGER PRIMARY KEY AUTOINCREMENT, campaign_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL, name TEXT, username TEXT, label TEXT, ts REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS clicks_camp ON clicks(campaign_id);
                CREATE TABLE IF NOT EXISTS deletions (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL, due_ts REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
            """)
            _ready_for = DB_PATH
        yield con
    finally:
        con.close()


def _row_to_campaign(row) -> dict:
    c = core.merged(json.loads(row["data"]))
    c["id"] = row["id"]
    return c


def _dump(c: dict) -> str:
    return json.dumps({k: v for k, v in c.items() if k != "id"}, ensure_ascii=False)


def list_campaigns() -> list:
    with _db() as con:
        return [_row_to_campaign(r) for r in con.execute("SELECT * FROM campaigns ORDER BY id")]


def get_campaign(cid: int):
    with _db() as con:
        r = con.execute("SELECT * FROM campaigns WHERE id=?", (cid,)).fetchone()
    return _row_to_campaign(r) if r else None


def create_campaign(name: str) -> dict:
    c = core.new_campaign(name)
    with _db() as con:
        cur = con.execute("INSERT INTO campaigns (data) VALUES (?)", (_dump(c),))
        c["id"] = cur.lastrowid
    return c


def delete_campaign(cid: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM campaigns WHERE id=?", (cid,))
        con.execute("DELETE FROM sends WHERE campaign_id=?", (cid,))
        con.execute("DELETE FROM clicks WHERE campaign_id=?", (cid,))


def mutate(cid: int, fn):
    with _db() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            r = con.execute("SELECT * FROM campaigns WHERE id=?", (cid,)).fetchone()
            if not r:
                con.execute("ROLLBACK")
                return None
            c = _row_to_campaign(r)
            fn(c)
            con.execute("UPDATE campaigns SET data=? WHERE id=?", (_dump(c), cid))
            con.execute("COMMIT")
            return c
        except Exception:
            con.execute("ROLLBACK")
            raise


def set_fields(cid: int, **kw):
    return mutate(cid, lambda c: c.update(kw))


def record_send(cid, chat_id, message_id, ok: bool, error: str | None = None, ts: float | None = None) -> None:
    with _db() as con:
        con.execute(
            "INSERT INTO sends (campaign_id, chat_id, message_id, ts, ok, error) VALUES (?,?,?,?,?,?)",
            (cid, chat_id, message_id, ts or time.time(), 1 if ok else 0, (error or "")[:300] or None),
        )


def last_message(cid: int, chat_id: int):
    with _db() as con:
        r = con.execute(
            "SELECT message_id FROM sends WHERE campaign_id=? AND chat_id=? AND ok=1 ORDER BY id DESC LIMIT 1",
            (cid, chat_id),
        ).fetchone()
    return r["message_id"] if r else None


def live_posts(cid: int, *, latest_only: bool) -> list:
    with _db() as con:
        if latest_only:
            rows = con.execute(
                "SELECT s.chat_id, s.message_id FROM sends s JOIN (SELECT chat_id, MAX(id) AS mid FROM sends "
                "WHERE campaign_id=? AND ok=1 GROUP BY chat_id) m ON s.id=m.mid "
                "WHERE s.message_id IS NOT NULL",
                (cid,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT chat_id, message_id FROM sends WHERE campaign_id=? AND ok=1 AND message_id IS NOT NULL",
                (cid,),
            ).fetchall()
    return [dict(r) for r in rows]


def mark_gone(chat_id: int, message_id: int) -> None:
    with _db() as con:
        con.execute("UPDATE sends SET message_id=NULL WHERE chat_id=? AND message_id=?", (chat_id, message_id))
        con.execute("DELETE FROM deletions WHERE chat_id=? AND message_id=?", (chat_id, message_id))


def last_promo_ts(chat_id: int):
    with _db() as con:
        r = con.execute("SELECT MAX(ts) AS t FROM sends WHERE chat_id=? AND ok=1", (chat_id,)).fetchone()
    return r["t"] if r and r["t"] else None


def send_totals(cid: int) -> dict:
    with _db() as con:
        r = con.execute(
            "SELECT COALESCE(SUM(ok=1),0) AS ok, COALESCE(SUM(ok=0),0) AS bad FROM sends WHERE campaign_id=?",
            (cid,),
        ).fetchone()
        recent = con.execute(
            "SELECT * FROM sends WHERE campaign_id=? ORDER BY id DESC LIMIT 6",
            (cid,),
        ).fetchall()
    return {"ok": r["ok"], "bad": r["bad"], "recent": [dict(x) for x in recent]}


def chat_totals(cid: int, limit: int = 8) -> list:
    with _db() as con:
        rows = con.execute(
            "SELECT chat_id, COALESCE(SUM(ok=1),0) AS ok, COALESCE(SUM(ok=0),0) AS bad, "
            "MAX(CASE WHEN ok=1 THEN ts END) AS last FROM sends WHERE campaign_id=? "
            "GROUP BY chat_id ORDER BY ok DESC, bad ASC LIMIT ?",
            (cid, limit),
        ).fetchall()
    return [dict(r) for r in rows]


_DUP_SKIP = {"id", "name", "enabled", "next_due_ts", "sent_rounds", "last_sent_at", "last_error", "next_idx", "last_idx"}


def duplicate_campaign(cid: int):
    src = get_campaign(cid)
    if not src:
        return None
    new = create_campaign(f"Copy of {src['name']}"[:core.MAX_NAME])
    return set_fields(new["id"], **{k: copy.deepcopy(v) for k, v in src.items() if k not in _DUP_SKIP})


def pause_all() -> int:
    ids = [c["id"] for c in list_campaigns() if c["enabled"]]
    for i in ids:
        set_fields(i, enabled=False, next_due_ts=None)
    set_setting("paused_all_ids", ids)
    return len(ids)


def resume_all() -> tuple:
    ids = get_setting("paused_all_ids", []) or []
    n = 0
    for i in ids:
        c = get_campaign(i)
        if c and not c["enabled"] and core.can_activate(c) is None:
            set_fields(i, enabled=True, next_due_ts=None, last_error=None)
            n += 1
    set_setting("paused_all_ids", [])
    return n, len(ids)


def record_click(cid: int, user, label: str) -> None:
    name = " ".join(x for x in (getattr(user, "first_name", None), getattr(user, "last_name", None)) if x)
    with _db() as con:
        con.execute(
            "INSERT INTO clicks (campaign_id, user_id, name, username, label, ts) VALUES (?,?,?,?,?,?)",
            (cid, user.id, name, getattr(user, "username", None), label, time.time()),
        )


def click_stats(cid: int) -> dict:
    with _db() as con:
        tot = con.execute(
            "SELECT COUNT(*) AS n, COUNT(DISTINCT user_id) AS u FROM clicks WHERE campaign_id=?",
            (cid,),
        ).fetchone()
        per = con.execute(
            "SELECT label, COUNT(*) AS n, COUNT(DISTINCT user_id) AS u FROM clicks "
            "WHERE campaign_id=? GROUP BY label ORDER BY n DESC",
            (cid,),
        ).fetchall()
    return {"taps": tot["n"], "people": tot["u"], "per": [dict(x) for x in per]}


def all_clicks(cid: int) -> list:
    with _db() as con:
        return [dict(x) for x in con.execute("SELECT * FROM clicks WHERE campaign_id=? ORDER BY ts", (cid,))]


def queue_deletion(chat_id: int, message_id: int, due_ts: float) -> None:
    with _db() as con:
        con.execute("INSERT INTO deletions (chat_id, message_id, due_ts) VALUES (?,?,?)", (chat_id, message_id, due_ts))


def due_deletions(ts: float) -> list:
    with _db() as con:
        return [dict(x) for x in con.execute("SELECT * FROM deletions WHERE due_ts<=? LIMIT 100", (ts,))]


def drop_deletion(did: int) -> None:
    with _db() as con:
        con.execute("DELETE FROM deletions WHERE id=?", (did,))


def get_setting(key: str, default=None):
    with _db() as con:
        r = con.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
    return json.loads(r["v"]) if r else default


def set_setting(key: str, value) -> None:
    with _db() as con:
        con.execute("INSERT INTO kv (k, v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                    (key, json.dumps(value)))


def min_gap() -> int:
    v = get_setting("min_gap_min", core.DEFAULT_MIN_GAP_MIN)
    return v if isinstance(v, (int, float)) and v >= 0 else core.DEFAULT_MIN_GAP_MIN


# ==========================================================================
# ELISHA approved groups & channels bridge (100% read-only on ELISHA's DB!)
# ==========================================================================
def _read_elisha_approved_groups_sync() -> dict[int, str]:
    global _ELISHA_GROUPS_CACHE, _ELISHA_GROUPS_CACHE_TS
    now = time.monotonic()
    if _ELISHA_GROUPS_CACHE and (now - _ELISHA_GROUPS_CACHE_TS) < 15.0:
        return dict(_ELISHA_GROUPS_CACHE)

    db_candidates: list[Path] = []
    try:
        from app.db.session import engine
        db_str = getattr(getattr(engine, "url", None), "database", None)
        if db_str:
            p = Path(db_str)
            db_candidates.append(p if p.is_absolute() else (BASE_DIR / p))
    except Exception:
        pass
    db_candidates.extend([
        BASE_DIR / "elisha.db",
        BASE_DIR / "bot.db",
        BASE_DIR / "app.db",
        BASE_DIR / "data" / "elisha.db",
        BASE_DIR / "data" / "bot.db",
    ])

    found: dict[int, str] = {}
    for dbp in db_candidates:
        if not dbp.exists() or not dbp.is_file():
            continue
        try:
            con = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=2.0)
            cur = con.cursor()
            tbls = {r[0].lower(): r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            gtbl = tbls.get("groups") or tbls.get("group")
            if gtbl:
                cols = {c[1].lower(): c[1] for c in cur.execute(f"PRAGMA table_info({gtbl})").fetchall()}
                id_c = cols.get("id") or cols.get("chat_id")
                title_c = cols.get("title") or cols.get("name")
                app_c = cols.get("is_approved")
                if id_c and title_c:
                    q = f"SELECT {id_c}, {title_c} FROM {gtbl}" + (f" WHERE {app_c}=1" if app_c else "")
                    for gid, title in cur.execute(q).fetchall():
                        found[int(gid)] = str(title or gid)
            con.close()
            if found:
                break
        except Exception:
            continue

    if found:
        _ELISHA_GROUPS_CACHE = found
        _ELISHA_GROUPS_CACHE_TS = now
    return dict(_ELISHA_GROUPS_CACHE)


async def _refresh_elisha_groups_async() -> None:
    """Async refresh via ELISHA's SQLAlchemy Group model (keeps cache 100% accurate)."""
    global _ELISHA_GROUPS_CACHE, _ELISHA_GROUPS_CACHE_TS
    try:
        from sqlalchemy import select
        from app.db.session import SessionLocal
        from app.models.group import Group

        async with SessionLocal() as session:
            res = await session.execute(
                select(Group).where(Group.is_approved.is_(True)).order_by(Group.title.asc())
            )
            groups = list(res.scalars().all())
        if groups:
            _ELISHA_GROUPS_CACHE = {int(g.id): str(g.title or g.id) for g in groups}
            _ELISHA_GROUPS_CACHE_TS = time.monotonic()
    except Exception:
        _read_elisha_approved_groups_sync()


def known_groups() -> dict:
    """{chat_id: title} of every approved ELISHA group plus any added manually in Promo Hub."""
    if GROUPS_PROVIDER is not None:
        return dict(GROUPS_PROVIDER())
    out = _read_elisha_approved_groups_sync()
    for cid, title in (get_setting("extra_groups", {}) or {}).items():
        out.setdefault(int(cid), title or str(cid))
    return out


def known_channels() -> dict:
    if CHANNELS_PROVIDER is not None:
        return dict(CHANNELS_PROVIDER())
    return {int(k): (v or str(k)) for k, v in (get_setting("extra_channels", {}) or {}).items()}


def _remember_channel(chat_id: int, title: str | None) -> bool:
    extra = get_setting("extra_channels", {}) or {}
    new = str(chat_id) not in extra
    extra[str(chat_id)] = title or str(chat_id)
    set_setting("extra_channels", extra)
    return new


def _forget_channel(chat_id: int) -> bool:
    extra = get_setting("extra_channels", {}) or {}
    had = extra.pop(str(chat_id), None) is not None
    if had:
        set_setting("extra_channels", extra)
    return had


def group_title(chat_id: int) -> str:
    return known_groups().get(chat_id) or known_channels().get(chat_id) or str(chat_id)


def resolve_targets(c: dict) -> list:
    seen: dict = {}
    for t in c.get("targets") or []:
        seen[int(t["chat_id"])] = t.get("thread_id") or None
    if c.get("all_groups"):
        for gid in known_groups():
            seen.setdefault(gid, None)
    if c.get("all_channels"):
        for chid in known_channels():
            seen.setdefault(chid, None)
    return list(seen.items())


_activity: dict = {}
_seen_chats: set = set()


async def on_activity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u, ch = update.effective_user, update.effective_chat
    if u and not u.is_bot and ch and ch.type in ("group", "supergroup"):
        _activity[ch.id] = time.time()
        _seen_chats.add(ch.id)


# ==========================================================================
# sending
# ==========================================================================
def _styles_on() -> bool:
    return os.getenv("PROMO_BUTTON_STYLES", "1").strip().lower() not in ("0", "false", "no")


def build_markup(c: dict, bot_username: str | None, *, icons=True, styles=True, track=None):
    rows = rc.normalise_buttons(c.get("buttons"))
    track = c.get("track") if track is None else track
    out = []
    for ri, row in enumerate(rows):
        o = []
        for ci, b in enumerate(row):
            kw = {"text": b["text"]}
            if b["kind"] == "url":
                kw["url"] = (
                    f"https://t.me/{bot_username}?start=pc_{c['id']}_{ri}_{ci}"
                    if track and bot_username else b["value"]
                )
            elif b["kind"] == "popup":
                kw["callback_data"] = f"pp:{c['id']}:{ri}:{ci}"
            elif b["kind"] == "copy":
                kw["copy_text"] = CopyTextButton(text=b["value"])
            extra = {}
            if styles and b.get("style") and _styles_on():
                extra["style"] = b["style"]
            if icons and b.get("emoji"):
                extra["icon_custom_emoji_id"] = str(b["emoji"])
            if extra:
                kw["api_kwargs"] = extra
            o.append(InlineKeyboardButton(**kw))
        out.append(o)
    return InlineKeyboardMarkup(out) if out else None


def _uses_premium(c: dict, text: str) -> bool:
    return rc.has_custom_emoji(text) or any(
        b.get("emoji") or b.get("style")
        for r in rc.normalise_buttons(c.get("buttons")) for b in r
    )


async def _send_once(bot, c, cr, text, chat_id, thread_id, *, fallback: bool, track=None):
    if fallback:
        text = rc.strip_custom_emoji(text)
    markup = build_markup(c, getattr(bot, "username", None), icons=not fallback, styles=not fallback, track=track)
    common = {
        "chat_id": chat_id,
        "disable_notification": bool(c.get("silent")),
        "protect_content": bool(c.get("protect")),
    }
    if thread_id:
        common["message_thread_id"] = thread_id
    mt, fid = cr.get("media_type"), cr.get("media_file_id")
    if fid and mt in ("photo", "video", "animation", "document"):
        send = {
            "photo": bot.send_photo,
            "video": bot.send_video,
            "animation": bot.send_animation,
            "document": bot.send_document,
        }[mt]
        if rc.u16len(rc.plain_from_html(text)) > CAPTION_MAX:
            await send(**{mt: fid}, **common)
            return await bot.send_message(
                text=text, parse_mode=HTML, reply_markup=markup,
                link_preview_options=_NO_PREVIEW, **common,
            )
        return await send(**{mt: fid}, caption=text or None, parse_mode=HTML, reply_markup=markup, **common)
    return await bot.send_message(
        text=text, parse_mode=HTML, reply_markup=markup,
        link_preview_options=(None if c.get("preview") else _NO_PREVIEW), **common,
    )


async def deliver(bot, c: dict, cr: dict, text: str, chat_id: int, thread_id=None, track=None):
    try:
        return await _send_once(bot, c, cr, text, chat_id, thread_id, fallback=False, track=track), None
    except BadRequest as e:
        low = str(e).lower()
        if any(h in low for h in _DEAD_CHAT_HINTS) or not _uses_premium(c, text):
            raise
        logger.warning("promo %s: premium emoji/colors rejected (%s) — retrying plain", c.get("id"), e)
        msg = await _send_once(bot, c, cr, text, chat_id, thread_id, fallback=True, track=track)
        return msg, (
            "Telegram rejected premium emoji / button icons / colors, so it was sent without them "
            "(the bot owner needs Telegram Premium)."
        )


async def fire(bot, c: dict, *, force: bool = False, now: dt.datetime | None = None, sleep: float = SEND_PAUSE) -> dict:
    now = now or dt.datetime.now(IST)
    res = {"ok": 0, "skipped": [], "failed": [], "notes": []}
    idx, cr, new_next, new_last = core.pick_creative(c)
    if cr is None:
        res["failed"].append(("—", "no creatives"))
        return res
    gap = min_gap()
    channels = known_channels()
    dead: list = []
    for chat_id, thread_id in resolve_targets(c):
        title = group_title(chat_id)
        if chat_id in channels:
            thread_id = None
        if not force:
            last_ts = last_promo_ts(chat_id)
            if not core.gap_ok(last_ts, now.timestamp(), gap):
                res["skipped"].append((title, f"another promo went out less than {gap} min ago"))
                continue
            if c.get("skip_dead") and chat_id not in channels and core.dead_chat(_activity.get(chat_id), last_ts, chat_id in _seen_chats):
                res["skipped"].append((title, "nobody has chatted since the last promo"))
                continue
        text = core.render_text(cr.get("text_html") or "", group=title, now=now)
        prev_id = last_message(c["id"], chat_id) if c.get("delete_last") else None
        try:
            msg, note = await deliver(bot, c, cr, text, chat_id, thread_id)
        except Exception as e:
            why = str(e)[:160]
            record_send(c["id"], chat_id, None, False, why)
            res["failed"].append((title, why))
            if any(h in why.lower() for h in _DEAD_CHAT_HINTS):
                dead.append((chat_id, title, why))
            logger.warning("promo %s: send to %s failed: %s", c["id"], chat_id, why)
            continue
        record_send(c["id"], chat_id, msg.message_id, True)
        res["ok"] += 1
        if c.get("heart"):
            await _heart(bot, chat_id, msg.message_id, title, res, c)
        if note and note not in res["notes"]:
            res["notes"].append(note)
        if prev_id:
            with contextlib.suppress(TelegramError):
                await bot.delete_message(chat_id=chat_id, message_id=prev_id)
        if c.get("pin"):
            try:
                await bot.pin_chat_message(
                    chat_id=chat_id, message_id=msg.message_id,
                    disable_notification=not c.get("pin_notify"),
                )
            except TelegramError as e:
                res["notes"].append(f"{title}: couldn't pin: {str(e)[:60]}")
        if c.get("delete_after_min"):
            queue_deletion(chat_id, msg.message_id, time.time() + c["delete_after_min"] * 60)
        if sleep:
            await asyncio.sleep(sleep)

    if dead and not force:
        with contextlib.suppress(Exception):
            await _alert_dead(bot, c, dead)
    if res["ok"]:
        def _bump(x):
            x["next_idx"], x["last_idx"] = new_next, new_last
            x["last_sent_at"] = time.time()
            if not force:
                x["sent_rounds"] = (x.get("sent_rounds") or 0) + 1
            x["last_error"] = None
        mutate(c["id"], _bump)
    if res["failed"]:
        bad = "; ".join(f"{t}: {w}" for t, w in res["failed"][:3])
        set_fields(c["id"], last_error=f"Some sends failed — {bad}"[:300])
    return res


# ELISHA_PROMO_MULTI_PREMIUM_REACTIONS_V17
HEART = "❤"
MAX_PROMO_REACTIONS = 3

# Official Telegram Bot API standard reaction emojis (variation-selector normalized)
_TG_STANDARD_REACTIONS = (
    "❤‍🔥", "👨‍💻", "🤷‍♂", "🤷‍♀",
    "❤", "🔥", "👍", "👎", "🥰", "👏", "😁", "🤔", "🤯", "😱", "🤬", "😢",
    "🎉", "🤩", "🤮", "💩", "🙏", "👌", "🕊", "🤡", "🥱", "🥴", "😍", "🐳",
    "🌭", "💯", "🤣", "⚡", "🍌", "🏆", "💔", "🤨", "😐", "🍓", "🍾", "💋",
    "🖕", "😈", "😴", "😭", "🤓", "👻", "👀", "🎃", "🙈", "😇", "😨", "🤝",
    "✍", "🤗", "🫡", "🎅", "🎄", "☃", "💅", "🤪", "🗿", "🆒", "💘", "🙉",
    "🦄", "😘", "💊", "🙊", "😎", "👾", "🤷", "😡",
)
_TG_STANDARD_SET = set(_TG_STANDARD_REACTIONS)

# ELISHA_PROMO_REACTIONS_NONEMPTY_FIX_V17_1
_PROMO_RX_PRESETS = [
    ("❤", "❤️ Heart"),
    ("🔥", "🔥 Fire"),
    ("⚡", "⚡ Zap"),
    ("👍", "👍 Like"),
    ("🎉", "🎉 Party"),
    ("🤩", "🤩 Star"),
    ("💯", "💯 100"),
    ("🏆", "🏆 Trophy"),
    ("👏", "👏 Clap"),
    ("🥰", "🥰 Love"),
    ("👀", "👀 Eyes"),
    ("🫡", "🫡 Salute"),
]


def _norm_std_reaction(raw: str) -> str:
    s = str(raw or "").strip().replace("\ufe0f", "")
    return s if s in _TG_STANDARD_SET else ""


def get_campaign_reactions(c: dict) -> list[dict]:
    """Return normalized list of 0..3 reaction dicts preserving custom_emoji_id."""
    raw = c.get("reactions")
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            rtype = str(item.get("type") or "").strip()
            if rtype == "custom_emoji":
                ceid = str(item.get("custom_emoji_id") or "").strip()
                fb = str(item.get("emoji") or "✨").strip() or "✨"
                if ceid.isdigit() and ("custom", ceid) not in seen:
                    seen.add(("custom", ceid))
                    out.append({"type": "custom_emoji", "custom_emoji_id": ceid, "emoji": fb})
            elif rtype == "emoji":
                em = _norm_std_reaction(item.get("emoji") or "")
                if em and ("emoji", em) not in seen:
                    seen.add(("emoji", em))
                    out.append({"type": "emoji", "emoji": em})
            if len(out) >= MAX_PROMO_REACTIONS:
                break
    if not out and c.get("heart"):
        return [{"type": "emoji", "emoji": HEART}]
    return out


def _fmt_rx_html(item: dict) -> str:
    if item.get("type") == "custom_emoji" and item.get("custom_emoji_id"):
        ceid = html.escape(str(item["custom_emoji_id"]))
        fb = html.escape(str(item.get("emoji") or "✨"))
        return f'<tg-emoji emoji-id="{ceid}">{fb}</tg-emoji>'
    return html.escape(str(item.get("emoji") or HEART))


def _fmt_rx_list_html(rx_list: list[dict]) -> str:
    if not rx_list:
        return "<i>None selected</i>"
    return " ".join(_fmt_rx_html(x) for x in rx_list)


def _fmt_rx_list_plain(rx_list: list[dict]) -> str:
    if not rx_list:
        return "None"
    parts = []
    for x in rx_list:
        em = str(x.get("emoji") or "✨")
        parts.append(f"{em}✦" if x.get("type") == "custom_emoji" else em)
    return " ".join(parts)


def parse_reactions_from_message(msg) -> list[dict]:
    """Extract up to 3 reactions (Premium custom_emoji entities + standard emojis) in exact UTF-16 order."""
    text = str(getattr(msg, "text", None) or getattr(msg, "caption", None) or "")
    entities = list(getattr(msg, "entities", None) or getattr(msg, "caption_entities", None) or [])
    if not text:
        return []

    raw_u16 = text.encode("utf-16-le")
    total_u16 = len(raw_u16) // 2

    def _slice_u16(start_u16: int, end_u16: int) -> str:
        s = max(0, min(total_u16, int(start_u16)))
        e = max(s, min(total_u16, int(end_u16)))
        return raw_u16[s * 2 : e * 2].decode("utf-16-le", errors="ignore")

    custom_spans: list[tuple[int, int, str, str]] = []
    for ent in entities:
        etype = str(getattr(ent, "type", "") or "").lower()
        ceid = str(getattr(ent, "custom_emoji_id", "") or "").strip()
        if etype == "custom_emoji" and ceid.isdigit():
            st = int(getattr(ent, "offset", 0) or 0)
            ln = int(getattr(ent, "length", 0) or 0)
            fb = _slice_u16(st, st + ln).strip() or "✨"
            custom_spans.append((st, st + ln, ceid, fb))
    custom_spans.sort(key=lambda x: x[0])

    ordered: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def _scan_std_text(chunk: str) -> None:
        clean = chunk.replace("\ufe0f", "")
        idx = 0
        n = len(clean)
        while idx < n and len(ordered) < MAX_PROMO_REACTIONS:
            matched = ""
            for cand in _TG_STANDARD_REACTIONS:
                if clean.startswith(cand, idx):
                    matched = cand
                    break
            if matched:
                if ("emoji", matched) not in seen:
                    seen.add(("emoji", matched))
                    ordered.append({"type": "emoji", "emoji": matched})
                idx += len(matched)
            else:
                idx += 1

    cursor = 0
    for st, en, ceid, fb in custom_spans:
        if len(ordered) >= MAX_PROMO_REACTIONS:
            break
        if st > cursor:
            _scan_std_text(_slice_u16(cursor, st))
        if len(ordered) >= MAX_PROMO_REACTIONS:
            break
        if ("custom", ceid) not in seen:
            seen.add(("custom", ceid))
            ordered.append({"type": "custom_emoji", "custom_emoji_id": ceid, "emoji": fb})
        cursor = max(cursor, en)

    if len(ordered) < MAX_PROMO_REACTIONS and cursor < total_u16:
        _scan_std_text(_slice_u16(cursor, total_u16))

    return ordered[:MAX_PROMO_REACTIONS]


def _build_ptb_reaction_objs(rx_list: list[dict]) -> list:
    from telegram import ReactionTypeCustomEmoji, ReactionTypeEmoji
    objs = []
    for item in rx_list[:MAX_PROMO_REACTIONS]:
        if item.get("type") == "custom_emoji" and item.get("custom_emoji_id"):
            objs.append(ReactionTypeCustomEmoji(custom_emoji_id=str(item["custom_emoji_id"])))
        elif item.get("type") == "emoji" and item.get("emoji"):
            objs.append(ReactionTypeEmoji(emoji=str(item["emoji"])))
    return objs


# ELISHA_PROMO_BOT_ONLY_1RX_V18_1
def _telethon_engine_status_line() -> str:
    return "🤖 ELISHA Bot Only (1 reaction/post · Personal ID disabled)"


async def _try_premium_userbot_reactions(
    chat_id: int,
    message_id: int,
    rx_list: list[dict],
) -> tuple[bool, int, str]:
    """Disabled by owner request: reactions must ONLY be sent by ELISHA Bot, never personal ID."""
    return False, 0, "Disabled (Bot-only mode)"


async def _heart(bot, chat_id: int, message_id: int, title: str, res: dict, c: dict | None = None) -> None:
    """Strictly Bot-API ONLY: ELISHA bot sends 1 reaction per promo post (never uses owner Telethon ID).
    If multiple reactions are saved, rotates through them cleanly across rounds (1 reaction per post).
    """
    rx_list = get_campaign_reactions(c or {"heart": True})
    if not rx_list:
        return

    try:
        from telegram import ReactionTypeEmoji
        rx_objs = _build_ptb_reaction_objs(rx_list)
        if not rx_objs:
            return

        # Pick 1 reaction for this post (rotates cleanly if multiple are selected)
        rot_idx = int((c or {}).get("sent_rounds") or 0) % len(rx_objs)
        ordered_objs = rx_objs[rot_idx:] + rx_objs[:rot_idx]
        ordered_raw = rx_list[rot_idx:] + rx_list[:rot_idx]

        last_err = None
        for obj in ordered_objs:
            try:
                await bot.set_message_reaction(chat_id=chat_id, message_id=message_id, reaction=[obj])
                return
            except TelegramError as exc:
                last_err = exc
                continue

        # Fallback to standard unicode emoji if a custom emoji reaction isn't allowed in this chat
        for item in ordered_raw:
            std_fb = _norm_std_reaction(item.get("emoji") or "")
            if std_fb:
                try:
                    await bot.set_message_reaction(
                        chat_id=chat_id,
                        message_id=message_id,
                        reaction=[ReactionTypeEmoji(std_fb)],
                    )
                    return
                except TelegramError as exc:
                    last_err = exc
                    continue

        if last_err is not None:
            note = f"{title}: couldn't add reaction ({str(last_err)[:60]})"
            if len(res["notes"]) < 4 and note not in res["notes"]:
                res["notes"].append(note)
    except Exception:
        logger.debug("promo_hub: bot-only reaction unavailable", exc_info=True)


ALERT_EVERY_SEC = 12 * 3600


async def delete_posts(bot, cid: int, *, latest_only: bool) -> dict:
    out = {"deleted": 0, "already_gone": 0, "failed": []}
    for p in live_posts(cid, latest_only=latest_only):
        try:
            await bot.delete_message(chat_id=p["chat_id"], message_id=p["message_id"])
            out["deleted"] += 1
        except TelegramError as e:
            why = str(e)
            if "not found" in why.lower():
                out["already_gone"] += 1
            else:
                out["failed"].append((group_title(p["chat_id"]), why[:80]))
                continue
        mark_gone(p["chat_id"], p["message_id"])
        await asyncio.sleep(0.05)
    return out


def scr_delposts(c: dict, note: str = ""):
    cid = c["id"]
    last_n, all_n = len(live_posts(cid, latest_only=True)), len(live_posts(cid, latest_only=False))
    lines = [
        f"🧹 <b>Remove posted promos</b> — {html.escape(c['name'])}", "",
        "Deletes the promo messages this campaign already posted. <b>Nothing new is sent</b> and the schedule is not changed.", "",
        f"• Last round: <b>{last_n}</b> post{'s' if last_n != 1 else ''}",
        f"• Everything it posted: <b>{all_n}</b> post{'s' if all_n != 1 else ''}", "",
        "<i>Telegram only lets a bot delete messages less than 48 h old; older ones are reported as failed.</i>",
        "<i>Want it automatic instead? ⚙️ Behaviour → ⏳ Auto-delete.</i>",
    ]
    if note:
        lines += ["", note]
    rows = []
    if last_n:
        rows.append([_B(f"🗑 Delete last round ({last_n})", f"ph:dpl:{cid}", "danger")])
    if all_n > last_n:
        rows.append([_B(f"🧹 Delete everything ({all_n})", f"ph:dpa:{cid}", "danger")])
    rows.append([_B("⬅️ Back", f"ph:open:{cid}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _delete_note(res: dict) -> str:
    bits = [f"🗑 Deleted <b>{res['deleted']}</b> post{'s' if res['deleted'] != 1 else ''}."]
    if res["already_gone"]:
        bits.append(f"{res['already_gone']} were already gone.")
    for t, w in res["failed"][:4]:
        bits.append(f"⚠️ {html.escape(t)} — {html.escape(w)}")
    return "\n".join(bits)


async def _alert_dead(bot, c: dict, dead: list) -> None:
    alerted = get_setting("dead_alerts", {}) or {}
    now, lines = time.time(), []
    for chat_id, title, why in dead:
        if now - float(alerted.get(str(chat_id), 0)) < ALERT_EVERY_SEC:
            continue
        alerted[str(chat_id)] = now
        kind = "channel" if chat_id in known_channels() else "chat"
        lines.append(f"• <b>{html.escape(title)}</b> ({kind}): {html.escape(why[:90])}")
    if lines:
        set_setting("dead_alerts", alerted)
        await _tell_owners(
            bot,
            f"⚠️ Promo <b>{html.escape(c['name'])}</b> couldn't post to:\n" + "\n".join(lines)
            + "\n\nFix: make ELISHA an admin with “Post messages”, or take it off the campaign. "
              "Tap 🩺 Check chats in /promo to see every chat at once.",
        )


def _grace(c: dict) -> int:
    unit, every = rc.normalise_repeat(c.get("repeat_unit") or "day", c.get("repeat_every") or 1)
    return rc.DAILY_CATCHUP_SECONDS if rc.interval_minutes(unit, every) >= 1440 else rc.LATE_GRACE_SECONDS


async def _tell_owners(bot, text: str) -> None:
    for oid in OWNER_IDS:
        with contextlib.suppress(Exception):
            await bot.send_message(chat_id=oid, text=text, parse_mode=HTML, link_preview_options=_NO_PREVIEW)


async def tick_campaign(bot, c: dict, now: dt.datetime) -> None:
    ts = now.timestamp()
    if c.get("next_due_ts") is None:
        nxt = core.next_due(c, now)
        if nxt is None:
            set_fields(c["id"], enabled=False, last_error="Nothing is due in the future, so it switched itself off.")
        else:
            set_fields(c["id"], next_due_ts=nxt.timestamp())
        return
    if ts < c["next_due_ts"]:
        return
    nxt = core.next_due(c, now)
    set_fields(c["id"], next_due_ts=nxt.timestamp() if nxt else None)
    late = ts - c["next_due_ts"]
    if late > _grace(c):
        logger.info("promo %s: %.0f min late — skipped", c["id"], late / 60)
    else:
        await fire(bot, get_campaign(c["id"]) or c, now=now)
    c2 = get_campaign(c["id"])
    if not c2:
        return
    if core.finished(c2):
        set_fields(c["id"], enabled=False, next_due_ts=None, last_error="🏁 Finished — reached its max sends.")
        await _tell_owners(
            bot,
            f"🏁 Promo <b>{html.escape(c2['name'])}</b> finished its {c2['max_sends']} rounds and switched itself off.",
        )
    elif nxt is None:
        set_fields(c["id"], enabled=False, next_due_ts=None, last_error="🏁 Finished — the end date was reached.")
        await _tell_owners(
            bot,
            f"🏁 Promo <b>{html.escape(c2['name'])}</b> reached its end date and switched itself off.",
        )


_job_lock = asyncio.Lock()


async def _run_promo_tick(bot) -> None:
    if _job_lock.locked():
        return
    async with _job_lock:
        now = dt.datetime.now(IST)
        try:
            camps = [c for c in list_campaigns() if c["enabled"]]
        except Exception:
            logger.exception("promo_job: could not load campaigns")
            return
        if camps:
            await _refresh_elisha_groups_async()
        for c in camps:
            try:
                await tick_campaign(bot, c, now)
            except Exception:
                logger.exception("promo_job: campaign %s failed", c.get("id"))
        try:
            for d in due_deletions(time.time()):
                with contextlib.suppress(TelegramError):
                    await bot.delete_message(chat_id=d["chat_id"], message_id=d["message_id"])
                drop_deletion(d["id"])
        except Exception:
            logger.exception("promo_job: deletions failed")


async def promo_job(context: ContextTypes.DEFAULT_TYPE):
    await _run_promo_tick(context.bot)


async def _asyncio_promo_loop(application) -> None:
    await asyncio.sleep(20)
    while True:
        try:
            await _run_promo_tick(application.bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("promo_hub asyncio worker failed")
        await asyncio.sleep(JOB_INTERVAL_SECONDS)


# ==========================================================================
# ELISHA-NATIVE GROQ AI VARIANTS (zero roaster_bot dependency!)
# ==========================================================================
_AI_STYLES = {
    "plain": "Keep the SAME tone, language and energy as the original (Hinglish stays Hinglish). Fresh wording, "
             "different opening and different emoji each time.",
    "roast": "Make it a FUNNY ROASTER-STYLE promo in Hinglish: playful sarcasm and cheeky teasing of the reader "
             "for not having joined yet, short punchy lines, jokes about procrastination and FOMO. Playful only: "
             "no abuse words, no slurs, nothing about family, religion, caste, looks or marks.",
}


def _ai_prompt(style: str, n: int) -> str:
    return (
        "You write variations of ONE Telegram group-promotion message.\n"
        f"Write exactly {n} DIFFERENT variants. {_AI_STYLES.get(style, _AI_STYLES['plain'])}\n"
        "HARD RULES:\n"
        "- Keep EVERY link (http/https/t.me) and EVERY @username exactly as written. Never invent links.\n"
        "- Never invent facts, prices, dates, discounts or promises that are not in the original.\n"
        "- Use only these HTML tags, correctly closed: <b> <i> <u> <s> <code> <blockquote> <a href=\"...\">. "
        "No Markdown, no other tags.\n"
        "- Keep tokens like {group} {date} {day} {time} or {days_left:YYYY-MM-DD} if present.\n"
        "- Similar length to the original. No numbering, no commentary.\n"
        "- Separate variants with a line containing only ---"
    )


def _load_elisha_groq_keys() -> list[str]:
    keys: list[str] = []
    for env_name in ("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_KEY"):
        raw = os.getenv(env_name, "").strip()
        if raw:
            for k in re.split(r"[\s,;]+", raw):
                k = k.strip().strip('"').strip("'")
                if k and k not in keys:
                    keys.append(k)
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                kname, kval = line.split("=", 1)
                if kname.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_KEY"):
                    for k in re.split(r"[\s,;]+", kval.strip().strip('"').strip("'")):
                        if k and k not in keys:
                            keys.append(k)
        except Exception:
            pass
    return keys


def ai_variants_blocking(base_html: str, style: str = "plain", n: int = 5):
    """Generate validated HTML variants using ELISHA's Groq API keys."""
    keys = _load_elisha_groq_keys()
    if not keys:
        return [], "No GROQ_API_KEY found in ELISHA's .env — add one to generate AI variants."

    models = ["openai/gpt-oss-20b", "llama-3.3-70b-versatile"]
    raw_text = None
    for key in keys[:4]:
        for model in models:
            payload = json.dumps({
                "model": model,
                "messages": [
                    {"role": "system", "content": _ai_prompt(style, n)},
                    {"role": "user", "content": base_html},
                ],
                "temperature": 0.9,
                "max_tokens": 2200,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=payload,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "User-Agent": "ElishaPromoHub/1.0",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=28) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    if content.strip():
                        raw_text = content.strip()
                        break
            except Exception as exc:
                logger.debug("promo_hub AI variant try failed (%s): %s", model, exc)
                continue
        if raw_text:
            break

    if not raw_text:
        return [], "Groq AI didn't answer (busy / rate-limited). Try again in a minute."

    seen, good = {base_html.strip()}, []
    for v in core.parse_variants(raw_text, n + 2):
        if v not in seen and core.valid_variant(base_html, v):
            seen.add(v)
            good.append(v)
    if not good:
        return [], "The AI's rewrites didn't keep your links / HTML formatting, so I discarded them. Try again."
    return good[:n], None


# ==========================================================================
# panel: screens
# ==========================================================================
def _B(text, data, style=None):
    kw = {"api_kwargs": {"style": style}} if (style and _styles_on()) else {}
    return InlineKeyboardButton(text, callback_data=data, **kw)


def _snip(cr: dict, n: int = 48) -> str:
    t = " ".join(rc.plain_from_html(core.render_text(cr.get("text_html") or "", group="…")).split())
    icon = {"photo": "🖼", "video": "🎞", "animation": "🎬", "document": "📎"}.get(cr.get("media_type"), "📝")
    return f"{icon} {html.escape(t[:n] + ('…' if len(t) > n else '')) or '(media only)'}"


def _ts(ts) -> str:
    return dt.datetime.fromtimestamp(ts, IST).strftime("%d %b, %I:%M %p").lstrip("0") if ts else "—"


def _status(c: dict) -> str:
    return "🟢 Active" if c["enabled"] else "⏸ Paused"


def _next_line(c: dict) -> str:
    if not c["enabled"]:
        return ""
    if c.get("next_due_ts"):
        return f"🚀 <b>Next send:</b> {_ts(c['next_due_ts'])}"
    nxt = rc.next_occurrence(rc.rec_cfg(c), dt.datetime.now(IST))
    return f"🚀 <b>Next send:</b> {rc.fmt_dt(nxt)}"


def _targets_line(c: dict) -> str:
    parts = []
    if c["all_groups"]:
        parts.append("🌐 all approved groups")
    if c.get("all_channels"):
        parts.append("📢 all channels")
    for t in c["targets"][:5]:
        topic = f" 🧵{t['thread_id']}" if t.get("thread_id") else ""
        parts.append(html.escape(group_title(t["chat_id"])[:24]) + topic)
    if len(c["targets"]) > 5:
        parts.append(f"+{len(c['targets']) - 5} more")
    return ", ".join(parts) or "<i>none yet</i>"


def _extras_line(c: dict) -> str:
    bits = []
    if c["pin"]:
        bits.append("📌 pin" + (" 🔔" if c["pin_notify"] else ""))
    if c["delete_last"]:
        bits.append("♻️ replaces previous")
    if c["delete_after_min"]:
        bits.append(f"⏳ deletes after {rc.fmt_minutes(c['delete_after_min'])}")
    if c["silent"]:
        bits.append("🔕 silent")
    if c["protect"]:
        bits.append("🔒 protected")
    if c["jitter_min"]:
        bits.append(f"🎲 jitter ≤{c['jitter_min']}m")
    if c["max_sends"]:
        bits.append(f"🎯 max {c['max_sends']} rounds")
    if c["skip_dead"]:
        bits.append("💤 skips quiet chats")
    return " · ".join(bits) or "—"


def scr_list():
    camps = list_campaigns()
    lines = ["📣 <b>ELISHA Promo Hub</b>", ""]
    if not camps:
        lines.append("No campaigns yet. Tap <b>➕ New campaign</b> — it takes a minute.")
    rows = []
    for c in camps:
        n = len(resolve_targets(c))
        rows.append([_B(
            f"{'🟢' if c['enabled'] else '⏸'} #{c['id']} {c['name']} · {n} chat{'s' if n != 1 else ''} · {len(c['creatives'])} msg",
            f"ph:open:{c['id']}",
        )])
    rows.append([_B("➕ New campaign", "ph:new", "success"), _B("⚡ Quick blast", "ph:blast")])
    rows.append([_B("📢 Channels", "ph:chs"), _B("🩺 Check chats", "ph:hc")])
    if any(c["enabled"] for c in camps):
        rows.append([_B("⏸ Pause ALL campaigns", "ph:pall")])
    elif get_setting("paused_all_ids", []):
        rows.append([_B(f"▶️ Resume all ({len(get_setting('paused_all_ids', []))})", "ph:rall", "success")])
    rows.append([_B("⚙️ Settings", "ph:set")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def scr_main(c: dict, note: str = ""):
    unit, every = rc.normalise_repeat(c["repeat_unit"], c["repeat_every"])
    tracking = "on" if c["track"] else "off"
    lines = [
        f"📣 <b>{html.escape(c['name'])}</b>  <i>#{c['id']}</i>", "",
        f"💡 <b>Status:</b> {_status(c)}",
        f"🎨 <b>Creatives:</b> {len(c['creatives'])} ({c['rotation']})",
        f"🔘 <b>Buttons:</b> {rc.button_count(c['buttons'])} · tap tracking {tracking}",
        f"👥 <b>Groups &amp; channels:</b> {_targets_line(c)}",
        f"🕒 <b>Schedule:</b> {rc.fmt_repeat(unit, every)}, first at {rc.fmt_clock(c['hour'], c['minute'])}",
    ]
    if c["weekdays"] != rc.ALL_WEEKDAYS:
        lines.append(f"🗓 <b>Days:</b> {rc.fmt_weekdays(c['weekdays'])}")
    if c["slot_start"] is not None:
        lines.append(f"⏱ <b>Time slot:</b> {rc.fmt_slot(c['slot_start'], c['slot_end'])}")
    if c["start_date"]:
        lines.append(f"🗓 <b>Starts:</b> {rc.fmt_date(c['start_date'])}")
    if c["end_date"]:
        lines.append(f"🏁 <b>Ends:</b> {rc.fmt_date(c['end_date'])}")
    lines.append(f"⚙️ <b>Behaviour:</b> {_extras_line(c)}")
    nl = _next_line(c)
    if nl:
        lines += ["", nl]
    lines.append(f"📈 <b>Rounds sent:</b> {c['sent_rounds']} · last: {_ts(c['last_sent_at'])}")
    if c.get("last_error"):
        lines += ["", f"⚠️ <i>{html.escape(c['last_error'][:250])}</i>"]
    if note:
        lines += ["", note]
    cid = c["id"]
    kb = [
        [_B("⏸ Pause" if c["enabled"] else "▶️ Activate", f"ph:tog:{cid}", None if c["enabled"] else "success"),
         _B("🚀 Send now", f"ph:now:{cid}")],
        [_B(f"🎨 Creatives ({len(c['creatives'])})", f"ph:cre:{cid}"), _B("🔘 Buttons", f"ph:btn:{cid}")],
        [_B("👥 Groups & channels", f"ph:tgt:{cid}"), _B("🕒 Schedule", f"ph:sch:{cid}")],
        [_B("⚙️ Behaviour", f"ph:beh:{cid}"), _B("📊 Stats", f"ph:stats:{cid}")],
        [_B("👀 Preview", f"ph:prev:{cid}"), _B("✏️ Rename", f"ph:ren:{cid}"), _B("📄 Duplicate", f"ph:dup:{cid}")],
        [_B("🧹 Remove posted promos", f"ph:dps:{cid}")],
        [_B("🗑 Delete", f"ph:del:{cid}", "danger")],
        [_B("⬅️ All campaigns", "ph:list")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def scr_creatives(c: dict, note: str = ""):
    cid = c["id"]
    lines = [
        f"🎨 <b>Creatives</b> — {html.escape(c['name'])}", "",
        "Each send uses the next one" + (" in order." if c["rotation"] == "sequential" else
                                         " at random (never the same twice in a row)."),
        "Tip: write <code>{Join now|Come in|Hop in}</code> for random words, "
        "<code>{group}</code> <code>{day}</code> <code>{date}</code> <code>{time}</code>, "
        "<code>{days_left:2026-12-31}</code> for a countdown.", "",
    ]
    rows = []
    for i, cr in enumerate(c["creatives"]):
        lines.append(f"<b>{i + 1}.</b> {_snip(cr)}")
        rows.append([
            _B(f"👀 View {i + 1}", f"ph:cview:{cid}:{i}"),
            _B("✏️ Edit", f"ph:cedit:{cid}:{i}"),
            _B("✨ AI", f"ph:cai:{cid}:{i}"),
            _B("🗑 Del", f"ph:cdel:{cid}:{i}"),
        ])
    if not c["creatives"]:
        lines.append("<i>Nothing yet.</i>")
    if note:
        lines += ["", note]
    rows.append([
        _B("➕ Add creative", f"ph:cadd:{cid}", "success"),
        _B(f"🔀 Order: {c['rotation']}", f"ph:crot:{cid}"),
    ])
    rows.append([_B("⬅️ Back", f"ph:open:{cid}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def scr_buttons(c: dict, note: str = ""):
    cid = c["id"]
    src = rc.buttons_to_source(c["buttons"])
    lines = [
        f"🔘 <b>Buttons</b> — {html.escape(c['name'])}", "",
        "Shared by every creative. One row per line, <code>&amp;&amp;</code> = same row:",
        "<code>🔥 Join now | https://t.me/yourgroup | green</code>",
        "<code>Notes | https://example.com &amp;&amp; Rules | popup:Be kind!</code>",
        "<code>Code | copy:NEET2027</code>", "",
    ]
    lines.append(f"<pre>{html.escape(src)}</pre>" if src else "<i>No buttons yet.</i>")
    lines += [
        "",
        f"📈 <b>Tap tracking:</b> {'ON — link buttons first count the tap (opens via ELISHA DM)' if c['track'] else 'OFF — buttons open links directly'}",
    ]
    if note:
        lines += ["", note]
    kb = [
        [_B("⚡ Create buttons easily (Visual Studio)", f"ebtn:open:promo:{cid}:0", "primary")],
        [_B("✏️ Set / replace buttons (Text)", f"ph:bedit:{cid}", "success")],
        [_B(f"📈 Tracking: {'ON' if c['track'] else 'OFF'}", f"ph:btrack:{cid}"),
         _B("🧹 Clear", f"ph:bclear:{cid}")],
        [_B("⬅️ Back", f"ph:open:{cid}")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def scr_targets(c: dict, note: str = ""):
    cid = c["id"]
    groups = known_groups()
    channels = known_channels()
    chosen = {t["chat_id"]: t for t in c["targets"]}
    lines = [
        f"👥 <b>Groups &amp; channels</b> — {html.escape(c['name'])}", "",
        "Tap to select / unselect. 🧵 Topic = send into a specific forum topic (groups only). 📢 = channel.", "",
    ]
    rows = [
        [_B(("✅ " if c["all_groups"] else "⬜ ") + "🌐 All approved groups", f"ph:tgall:{cid}")],
        [_B(("✅ " if c.get("all_channels") else "⬜ ") + "📢 All channels", f"ph:tgallch:{cid}")],
    ]
    ids = list(groups) + [i for i in chosen if i not in groups and i not in channels]
    for gid in ids:
        t = chosen.get(gid)
        mark = ("✅ " if t else "⬜ ") + (groups.get(gid) or str(gid))[:26] + (f" 🧵{t['thread_id']}" if t and t.get("thread_id") else "")
        row = [_B(mark, f"ph:tgtog:{cid}:{gid}")]
        if t:
            row.append(_B("🧵 Topic", f"ph:tgtopic:{cid}:{gid}"))
        rows.append(row)
    for chid, ctitle in channels.items():
        mark = ("✅ " if chid in chosen else "⬜ ") + "📢 " + (ctitle or str(chid))[:26]
        rows.append([_B(mark, f"ph:tgtog:{cid}:{chid}")])
    if not ids and not channels:
        lines.append("<i>Nothing here yet — approve a group in ELISHA, make ELISHA an admin of your channel, or add one below.</i>")
    if note:
        lines += ["", note]
    rows.append([_B("➕ Add group / channel", f"ph:tgadd:{cid}")])
    if resolve_targets(c):
        rows.append([_B("🩺 Check these chats", f"ph:hcc:{cid}")])
    if c["creatives"] and (c["targets"] or c["all_groups"] or c.get("all_channels")):
        rows.append([_B("🚀 Send now", f"ph:now:{cid}", "success")])
    rows.append([_B("⬅️ Back", f"ph:open:{cid}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def scr_schedule(c: dict, note: str = ""):
    cid = c["id"]
    unit, every = rc.normalise_repeat(c["repeat_unit"], c["repeat_every"])
    cur_min = rc.interval_minutes(unit, every)
    lines = [
        f"🕒 <b>Schedule</b> — {html.escape(c['name'])}", "",
        f"⏰ <b>First send of each day:</b> {rc.fmt_clock(c['hour'], c['minute'])} (IST)",
        f"🔁 <b>Repeat:</b> {rc.fmt_repeat(unit, every)}",
        f"🗓 <b>Days:</b> {rc.fmt_weekdays(c['weekdays'])}",
        f"⏱ <b>Time slot:</b> {rc.fmt_slot(c['slot_start'], c['slot_end'])} <i>(repeats shorter than a day)</i>",
        f"▶️ <b>Start date:</b> {rc.fmt_date(c['start_date'])}",
        f"🏁 <b>End date:</b> {rc.fmt_date(c['end_date'])}",
    ]
    if note:
        lines += ["", note]
    rows, row = [], []
    for label, m in _REPEAT_PRESETS:
        row.append(_B(("✅ " if m == cur_min else "") + label, f"ph:reps:{cid}:{m}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    plan_row = []
    for key, (label, *_r) in _QUICK_PLANS.items():
        plan_row.append(_B(label, f"ph:qp:{cid}:{key}"))
        if len(plan_row) == 2:
            rows.append(plan_row)
            plan_row = []
    rows.append([_B("✏️ Custom repeat", f"ph:repc:{cid}"), _B("⏰ Set time", f"ph:time:{cid}")])
    rows.append([
        _B(("✅" if c["weekdays"] >> i & 1 else "▫️") + n[:2], f"ph:dow:{cid}:{i}")
        for i, n in enumerate(rc.WEEKDAY_NAMES)
    ])
    rows.append([_B("⏱ Time slot", f"ph:slot:{cid}"), _B("▶️ Start", f"ph:sdate:{cid}"), _B("🏁 End", f"ph:edate:{cid}")])
    rows.append([_B("⬅️ Back", f"ph:open:{cid}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def scr_behaviour(c: dict, note: str = ""):
    cid = c["id"]
    pin = "off" if not c["pin"] else ("pin 🔔 loud" if c["pin_notify"] else "pin 🔕 quiet")
    lines = [
        f"⚙️ <b>Behaviour</b> — {html.escape(c['name'])}", "",
        "Tap a row to change it.", "",
        "🎲 <b>Jitter:</b> random delay up to N minutes so it doesn't look robotic",
        "🎯 <b>Max rounds:</b> switches itself off after N rounds",
        f"❤️ <b>Reactions ({len(get_campaign_reactions(c))}/{MAX_PROMO_REACTIONS}):</b> "
        f"{(_fmt_rx_list_html(get_campaign_reactions(c)) if c.get('heart') else 'OFF')} (tap Pick Reactions to set 1–3 custom/Premium emojis)",
        "💤 <b>Skip quiet chats:</b> don't post if nobody spoke since our last promo there",
        f"⛔ <b>Global minimum gap</b> between promos in one chat: {min_gap()} min (⚙️ Settings)",
    ]
    if note:
        lines += ["", note]
    on = lambda v: "✅" if v else "⬜"  # noqa: E731
    kb = [
        [_B(f"📌 Pin: {pin}", f"ph:bc:{cid}:pin")],
        [
            _B(f"{on(c.get('heart'))} Reactions: {_fmt_rx_list_plain(get_campaign_reactions(c))}", f"ph:bt:{cid}:heart"),
            _B("✨ Pick 1–3 Reactions", f"ph:rx:{cid}"),
        ],
        [_B(f"{on(c['delete_last'])} ♻️ Replace previous post", f"ph:bt:{cid}:delete_last")],
        [_B(f"⏳ Auto-delete: {rc.fmt_minutes(c['delete_after_min']) if c['delete_after_min'] else 'off'}", f"ph:bc:{cid}:delete_after_min")],
        [_B(f"{on(c['silent'])} 🔕 Silent", f"ph:bt:{cid}:silent"), _B(f"{on(c['protect'])} 🔒 Protect", f"ph:bt:{cid}:protect")],
        [_B(f"{on(c['preview'])} 🔗 Link preview", f"ph:bt:{cid}:preview"), _B(f"{on(c['skip_dead'])} 💤 Skip quiet", f"ph:bt:{cid}:skip_dead")],
        [_B(f"🎲 Jitter: {str(c['jitter_min']) + ' min' if c['jitter_min'] else 'off'}", f"ph:bc:{cid}:jitter_min"),
         _B(f"🎯 Max rounds: {c['max_sends'] or '∞'}", f"ph:bc:{cid}:max_sends")],
        [_B("⬅️ Back", f"ph:open:{cid}")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def scr_reactions(c: dict, note: str = ""):
    cid = c["id"]
    rx_list = get_campaign_reactions(c)
    rx_on = bool(c.get("heart"))
    selected_std = {x["emoji"] for x in rx_list if x.get("type") == "emoji"}

    lines = [
        f"✨ <b>Post Reactions</b> — {html.escape(c['name'])}",
        "",
        f"• <b>Status:</b> {'🟢 ON' if rx_on else '🔴 OFF'}",
        f"• <b>Selected ({len(rx_list)}/{MAX_PROMO_REACTIONS}):</b> {_fmt_rx_list_html(rx_list)}",
        f"• <b>Engine:</b> {_telethon_engine_status_line()}",
        "",
        "<b>Slots:</b>",
    ]
    if rx_list:
        for i, item in enumerate(rx_list, 1):
            badge = "Premium Custom" if item.get("type") == "custom_emoji" else "Standard"
            lines.append(f"  {i}. {_fmt_rx_html(item)}  <i>({badge})</i>")
    else:
        lines.append("  <i>No reactions selected yet.</i>")

    lines += [
        "",
        "<i>• Tap presets below to toggle up to 3 reactions at once.</i>",
        "<i>• Or tap <b>✨ Send Custom / Premium Reactions</b> and send 1–3 Telegram Premium or normal emojis — exact Premium custom_emoji_id is preserved!</i>",
    ]
    if note:
        lines += ["", note]

    on = lambda v: "✅" if v else "⬜"  # noqa: E731
    kb = [
        [_B(f"{on(rx_on)} React on every post ({len(rx_list)}/{MAX_PROMO_REACTIONS})", f"ph:rxon:{cid}")],
        [_B("✨ Send Custom / Premium Reactions (1–3)", f"ph:rxask:{cid}")],
    ]

    # Preset grid (3 per row, always non-empty text even after icon_custom_emoji_id extraction)
    row = []
    for idx, (norm_em, disp_lbl) in enumerate(_PROMO_RX_PRESETS):
        mark = "✅ " if norm_em in selected_std else ""
        row.append(_B(f"{mark}{disp_lbl}", f"ph:rxtog:{cid}:{idx}"))
        if len(row) == 3:
            kb.append(row)
            row = []
    if row:
        kb.append(row)

    # Slot removal row if any selected
    if rx_list:
        rem_row = []
        for slot_i, item in enumerate(rx_list):
            em = str(item.get("emoji") or "✨")
            rem_row.append(_B(f"🗑 Remove #{slot_i + 1} {em}", f"ph:rxdel:{cid}:{slot_i}"))
        kb.append(rem_row)

    kb.append([
        _B("❤️ Default", f"ph:rxdef:{cid}"),
        _B("🗑 Clear All", f"ph:rxclr:{cid}"),
        _B("⬅️ Back", f"ph:beh:{cid}"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def scr_stats(c: dict):
    cid = c["id"]
    tot, ck = send_totals(cid), click_stats(cid)
    lines = [
        f"📊 <b>Stats</b> — {html.escape(c['name'])}", "",
        f"📈 Rounds sent: <b>{c['sent_rounds']}</b>",
        f"✅ Messages delivered: <b>{tot['ok']}</b>   ⚠️ failed: <b>{tot['bad']}</b>",
        f"🕘 Last sent: {_ts(c['last_sent_at'])}",
    ]
    if c["track"] or ck["taps"]:
        lines += ["", f"👆 Button taps: <b>{ck['taps']}</b> · people: <b>{ck['people']}</b>"]
        for p in ck["per"][:8]:
            lines.append(f"   • {html.escape(p['label'] or '?')}: {p['n']} taps ({p['u']} people)")
    else:
        lines += ["", "<i>Tap tracking is off (Buttons → Tracking) so taps aren't counted.</i>"]
    per_chat = chat_totals(cid)
    if len(per_chat) > 1 or any(p["bad"] for p in per_chat):
        lines += ["", "<b>📍 By chat</b>"]
        for p in per_chat:
            lines.append(f"   ✅ {p['ok']}" + (f"  ⚠️ {p['bad']}" if p["bad"] else "") + f" · {html.escape(group_title(p['chat_id'])[:26])}")
    if tot["recent"]:
        lines += ["", "<b>Recent sends</b>"]
        for r in tot["recent"]:
            lines.append(
                f"   {'✅' if r['ok'] else '⚠️'} {html.escape(group_title(r['chat_id'])[:26])} · {_ts(r['ts'])}"
                + ("" if r["ok"] else f" · {html.escape((r['error'] or '')[:50])}")
            )
    kb = [[_B("📎 Export taps (CSV)", f"ph:csv:{cid}")], [_B("⬅️ Back", f"ph:open:{cid}")]]
    return "\n".join(lines), InlineKeyboardMarkup(kb)


async def check_chats(bot, chat_ids, *, want_pin: bool = False) -> list:
    out, channels = [], known_channels()
    for chat_id in chat_ids:
        title, is_ch = group_title(chat_id), chat_id in channels
        try:
            me = await bot.get_chat_member(chat_id, bot.id)
        except TelegramError as e:
            out.append((chat_id, title, "bad", f"can't reach it ({str(e)[:60]})"))
            continue
        st = me.status
        if st in ("left", "kicked"):
            out.append((chat_id, title, "bad", "ELISHA is no longer in it"))
        elif is_ch and st != "administrator":
            out.append((chat_id, title, "bad", "not an admin — make ELISHA admin with “Post messages”"))
        elif is_ch and getattr(me, "can_post_messages", None) is False:
            out.append((chat_id, title, "bad", "admin, but without the “Post messages” right"))
        elif not is_ch and st == "restricted" and getattr(me, "can_send_messages", None) is False:
            out.append((chat_id, title, "bad", "restricted — can't send messages here"))
        elif want_pin and is_ch and getattr(me, "can_edit_messages", None) is False:
            out.append((chat_id, title, "warn", "can post, but can't pin (needs “Edit messages”)"))
        elif want_pin and not is_ch and (st != "administrator" or getattr(me, "can_pin_messages", None) is False):
            out.append((chat_id, title, "warn", "can post, but can't pin (needs admin + “Pin messages”)"))
        else:
            out.append((chat_id, title, "ok", "channel · can post" if is_ch else "can post"))
        await asyncio.sleep(0.05)
    return out


def scr_health(results: list, recheck: str, back: str, note: str = ""):
    icon = {"ok": "✅", "warn": "⚠️", "bad": "❌"}
    bad = sum(1 for r in results if r[2] == "bad")
    warn = sum(1 for r in results if r[2] == "warn")
    lines = ["🩺 <b>Chat check</b>", ""]
    if not results:
        lines.append("<i>No chats to check yet.</i>")
    for _cid, title, lvl, txt in results[:30]:
        lines.append(f"{icon[lvl]} <b>{html.escape(title[:30])}</b> — {html.escape(txt)}")
    lines += [
        "",
        ("🎉 Everything is fine." if not bad and not warn else
         f"{bad} problem{'s' if bad != 1 else ''}, {warn} warning{'s' if warn != 1 else ''}."),
    ]
    if note:
        lines += ["", note]
    return "\n".join(lines), InlineKeyboardMarkup([[_B("🔄 Check again", recheck)], [_B("⬅️ Back", back)]])


def scr_channels(note: str = ""):
    chans = known_channels()
    lines = [
        "📢 <b>Channels</b>", "",
        "Channels the Promo Hub can post to. ELISHA must be an <b>admin with “Post messages”</b> in each one. "
        "Making ELISHA admin yourself adds the channel here automatically.", "",
    ]
    rows = []
    if not chans:
        lines.append("<i>None yet — add one below.</i>")
    for chid, title in chans.items():
        lines.append(f"📢 <b>{html.escape((title or str(chid))[:34])}</b>  <code>{chid}</code>")
        rows.append([_B(f"🗑 Forget {(title or str(chid))[:24]}", f"ph:chdel:{chid}", "danger")])
    if note:
        lines += ["", note]
    rows.append([_B("➕ Add channel", "ph:chadd", "success"), _B("🩺 Check chats", "ph:hc")])
    rows.append([_B("⬅️ Back", "ph:list")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def forget_channel_everywhere(chat_id: int) -> None:
    _forget_channel(chat_id)
    for c in list_campaigns():
        if any(t["chat_id"] == chat_id for t in c["targets"]):
            mutate(c["id"], lambda x: x.update(targets=[t for t in x["targets"] if t["chat_id"] != chat_id]))


def scr_settings(note: str = ""):
    g = min_gap()
    lines = [
        "⚙️ <b>Promo Hub settings</b>", "",
        f"⛔ <b>Minimum gap between promos in one chat:</b> {g} min",
        "Applies to every campaign together, so two campaigns can never stack in the same group. "
        "<i>Send now</i> ignores it.", "",
        f"👥 Approved groups: {len(known_groups())} · 📢 channels: {len(known_channels())}",
    ]
    if note:
        lines += ["", note]
    rows = [
        [_B(("✅ " if g == m else "") + (f"{m} min" if m else "off"), f"ph:gap:{m}") for m in _GAP_PRESETS],
        [_B("⬅️ Back", "ph:list")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def scr_confirm(kind: str, c: dict):
    cid = c["id"]
    if kind == "now":
        n = len(resolve_targets(c))
        text = (
            f"🚀 Send <b>{html.escape(c['name'])}</b> to <b>{n}</b> chat{'s' if n != 1 else ''} right now?\n"
            "<i>(Ignores the gap / quiet-chat rules; the normal schedule is untouched.)</i>"
        )
        yes = _B("✅ Yes, send", f"ph:nowok:{cid}", "success")
    else:
        text = f"🗑 Delete campaign <b>{html.escape(c['name'])}</b> and its stats? This can't be undone."
        yes = _B("🗑 Yes, delete", f"ph:delok:{cid}", "danger")
    return text, InlineKeyboardMarkup([[yes, _B("↩️ No", f"ph:open:{cid}")]])


# ==========================================================================
# wizard
# ==========================================================================
_wiz: dict = {}

_PROMPTS = {
    "new_name": "📝 Send the <b>name</b> for this campaign (for your eyes only, e.g. <i>Test series promo</i>).",
    "rename": "✏️ Send the new <b>name</b>.",
    "add_creative": (
        "🎨 Send me the <b>message</b> to promote — exactly how it should look.\n"
        "Text, or a photo / video / gif / file with a caption. Bold, links and premium emoji are kept. "
        "You can use <code>{a|b|c}</code>, <code>{group}</code>, <code>{day}</code>, "
        "<code>{days_left:2026-12-31}</code>."
    ),
    "edit_creative": "✏️ Send the <b>replacement</b> message (text, or media with a caption).",
    "buttons": (
        "🔘 Send the buttons, one row per line (<code>&amp;&amp;</code> = same row):\n"
        "<code>🔥 Join now | https://t.me/yourgroup | green</code>\n"
        "<code>Notes | https://example.com &amp;&amp; Rules | popup:Be kind!</code>\n"
        "<code>Code | copy:NEET2027</code>\nColors: green · blue · red. Premium emoji at the start become the icon."
    ),
    "time": "⏰ Send the time of the <b>first send each day</b>, e.g. <code>18:30</code> or <code>9am</code> (IST).",
    "repeat": "🔁 Send how often, e.g. <code>45m</code>, <code>3h</code>, <code>2d</code>, <code>1w</code> (minimum 5m).",
    "slot": "⏱ Send the allowed time window, e.g. <code>9am-10pm</code> (or <code>clear</code>). Only used for repeats shorter than a day.",
    "sdate": "▶️ Send the <b>start date</b>: <code>today</code>, <code>tomorrow</code>, <code>9 Nov</code>, <code>2026-11-09</code> (or <code>clear</code>).",
    "edate": "🏁 Send the <b>end date</b>, same formats (or <code>clear</code>). It switches itself off after that day.",
    "topic": "🧵 Send the topic: a topic link (<code>t.me/c/123456/7</code>) or its number, or <code>0</code> for the main chat.",
    "addgroup": (
        "➕ Send the <b>group or channel</b>: its chat ID (<code>-1001234567890</code>), <code>@channelusername</code>, "
        "its <code>t.me/…</code> link, or <b>forward any post from the channel</b> here.\n"
        "ELISHA must already be in it — for a channel, as an <b>admin with “Post messages”</b>."
    ),
}


def _cancel_kb(cid=None):
    return InlineKeyboardMarkup([[_B("✖️ Cancel", "ph:wcancel")]])


async def _ask(update_or_q, context, user_id: int, step: str, cid=None, **extra):
    _wiz[user_id] = {"step": step, "cid": cid, "ts": time.time(), **extra}
    await context.bot.send_message(
        chat_id=user_id, text=_PROMPTS[step], parse_mode=HTML,
        reply_markup=_cancel_kb(), link_preview_options=_NO_PREVIEW,
    )


def _extract_media(msg):
    if msg.photo:
        return "photo", msg.photo[-1].file_id
    if msg.video:
        return "video", msg.video.file_id
    if msg.animation:
        return "animation", msg.animation.file_id
    if msg.document:
        return "document", msg.document.file_id
    return None, None


def _entities(msg):
    ents = msg.entities if msg.text else msg.caption_entities
    return [(e.type, e.offset, e.length, getattr(e, "custom_emoji_id", None)) for e in (ents or [])]


def creative_from_message(msg):
    mt, fid = _extract_media(msg)
    text = (msg.text_html if msg.text else msg.caption_html) or ""
    if not text.strip() and not fid:
        return None, "I need some text, or a photo / video / gif / file."
    return {"text_html": text, "media_type": mt, "media_file_id": fid}, None


def parse_topic(text: str):
    t = (text or "").strip().lower()
    if t in ("0", "none", "main", "clear", "general", ""):
        return None
    m = re.search(r"t\.me/c/\d+/(\d+)", t)
    if m:
        return int(m.group(1))
    if t.isdigit():
        return int(t)
    raise ValueError(t)


def parse_chat_ref(msg):
    fo = getattr(msg, "forward_origin", None)
    for attr in ("chat", "sender_chat"):
        ch = getattr(fo, attr, None) if fo else None
        if ch is not None and getattr(ch, "id", None):
            return ch.id
    text = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    if not text:
        return None
    first = text.split()[0]
    if re.fullmatch(r"-?\d{5,}", first):
        return int(first)
    m = re.search(r"(?:https?://)?t(?:elegram)?\.me/c/(\d+)", text, re.I)
    if m:
        return int("-100" + m.group(1))
    m = re.search(r"(?:https?://)?t(?:elegram)?\.me/([A-Za-z][A-Za-z0-9_]{3,})", text, re.I)
    if m and m.group(1).lower() not in ("joinchat", "addstickers", "share", "c"):
        return "@" + m.group(1)
    if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,}", first):
        return first
    return None


def _upsert_target(c: dict, chat_id: int, thread_id=None):
    for t in c["targets"]:
        if t["chat_id"] == chat_id:
            t["thread_id"] = thread_id
            return
    c["targets"].append({"chat_id": chat_id, "thread_id": thread_id})


async def _reply_panel(context, user_id: int, screen):
    text, kb = screen
    await context.bot.send_message(
        chat_id=user_id, text=text, parse_mode=HTML, reply_markup=kb, link_preview_options=_NO_PREVIEW,
    )


def _recompute(cid: int) -> None:
    set_fields(cid, next_due_ts=None)


async def on_wizard_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Intercept ONLY owner's DM while actively inside a Promo Hub wizard step."""
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or user.id not in OWNER_IDS:
        return
    w = _wiz.get(user.id)
    if not w:
        return
    if time.time() - w["ts"] > WIZARD_TTL_SECONDS:
        _wiz.pop(user.id, None)
        return
    text = msg.text or ""
    if text.startswith("/"):
        cmd = text.split()[0][1:].split("@")[0].lower()
        _wiz.pop(user.id, None)
        if cmd == "cancel":
            await msg.reply_text("Cancelled.")
            raise ApplicationHandlerStop
        return
    step, cid = w["step"], w.get("cid")
    done = False
    try:
        done = await _wizard_step(context, user.id, msg, step, cid, w)
    except ApplicationHandlerStop:
        raise
    except Exception:
        logger.exception("promo_hub: wizard step %s failed", step)
        await msg.reply_text("Something went wrong with that. Try again, or /cancel.")
    if done:
        _wiz.pop(user.id, None)
    raise ApplicationHandlerStop


async def _wizard_step(context, uid: int, msg, step: str, cid, w: dict) -> bool:
    text = (msg.text or msg.caption or "").strip()
    reply = msg.reply_text

    async def bad(why: str) -> bool:
        await reply(f"⚠️ {why}\nTry again, or /cancel.", parse_mode=HTML)
        return False

    if step == "new_name":
        c = create_campaign(text or "Untitled")
        await reply(f"✅ Created <b>{html.escape(c['name'])}</b>. Now add what to promote 👇", parse_mode=HTML)
        _wiz[uid] = {"step": "add_creative", "cid": c["id"], "ts": time.time(), "fresh": True}
        await context.bot.send_message(uid, _PROMPTS["add_creative"], parse_mode=HTML, reply_markup=_cancel_kb(),
                                       link_preview_options=_NO_PREVIEW)
        return False
    if step == "rename":
        set_fields(cid, name=core.clean_name(text))
        await _reply_panel(context, uid, scr_main(get_campaign(cid)))
        return True
    if step in ("add_creative", "edit_creative"):
        cr, err = creative_from_message(msg)
        if err:
            return await bad(err)
        if step == "add_creative":
            c0 = get_campaign(cid)
            if len(c0["creatives"]) >= core.MAX_CREATIVES:
                return await bad(f"Max {core.MAX_CREATIVES} creatives per campaign.")
            mutate(cid, lambda c: c["creatives"].append(cr))
            c = get_campaign(cid)
            await _refresh_elisha_groups_async()
            if w.get("fresh") or w.get("blast"):
                await reply("✅ Saved. Now pick the groups 👇" if w.get("blast") else
                            "✅ Saved. Next: pick the groups and schedule. (Add more creatives any time for rotation.)")
                await _reply_panel(context, uid, scr_targets(c) if w.get("blast") else scr_main(c))
            else:
                await _reply_panel(context, uid, scr_creatives(c, f"✅ Added creative #{len(c['creatives'])}."))
        else:
            i = w["idx"]
            def _rep(c):
                if 0 <= i < len(c["creatives"]):
                    c["creatives"][i] = cr
            mutate(cid, _rep)
            await _reply_panel(context, uid, scr_creatives(get_campaign(cid), f"✅ Creative #{i + 1} replaced."))
        return True
    if step == "buttons":
        ents = _entities(msg)
        rows, errs = rc.parse_buttons(text, ents)
        if errs:
            return await bad("\n".join(errs[:5]))
        set_fields(cid, buttons=rows)
        await _reply_panel(context, uid, scr_buttons(get_campaign(cid), "✅ Buttons saved."))
        return True
    if step == "time":
        ck = rc.parse_clock(text)
        if not ck:
            return await bad("I couldn't read that time. Try <code>18:30</code> or <code>6:30pm</code>.")
        set_fields(cid, hour=ck[0], minute=ck[1])
        _recompute(cid)
        await _reply_panel(context, uid, scr_schedule(get_campaign(cid), "✅ Time saved."))
        return True
    if step == "repeat":
        unit, every, err = rc.parse_interval(text)
        if err:
            return await bad(err)
        set_fields(cid, repeat_unit=unit, repeat_every=every)
        _recompute(cid)
        await _reply_panel(context, uid, scr_schedule(get_campaign(cid), "✅ Repeat saved."))
        return True
    if step == "slot":
        sl = rc.parse_slot(text)
        if sl is None:
            return await bad("Try <code>9am-10pm</code> (end must be after start) or <code>clear</code>.")
        s, e = (None, None) if sl == rc.CLEAR else sl
        set_fields(cid, slot_start=s, slot_end=e)
        _recompute(cid)
        await _reply_panel(context, uid, scr_schedule(get_campaign(cid), "✅ Time slot saved."))
        return True
    if step in ("sdate", "edate"):
        d = rc.parse_date(text, dt.datetime.now(IST).date())
        if d is None:
            return await bad("Try <code>today</code>, <code>9 Nov</code>, <code>2026-11-09</code> or <code>clear</code>.")
        val = None if d == rc.CLEAR else d.isoformat()
        set_fields(cid, **{"start_date" if step == "sdate" else "end_date": val})
        _recompute(cid)
        await _reply_panel(context, uid, scr_schedule(get_campaign(cid), "✅ Date saved."))
        return True
    if step == "topic":
        try:
            th = parse_topic(text)
        except ValueError:
            return await bad("I couldn't read a topic from that.")
        gid = w["chat_id"]
        mutate(cid, lambda c: _upsert_target(c, gid, th))
        await _reply_panel(context, uid, scr_targets(get_campaign(cid), "✅ Topic saved." if th else "✅ Using the main chat."))
        return True
    if step == "addgroup":
        ref = parse_chat_ref(msg)
        if ref is None:
            return await bad(
                "I couldn't read that. Send a chat ID (<code>-1001234567890</code>), "
                "<code>@channelusername</code>, a <code>t.me/…</code> link, or forward a post from the channel."
            )
        try:
            chat = await context.bot.get_chat(ref)
            me = await context.bot.get_chat_member(chat.id, context.bot.id)
        except TelegramError as e:
            return await bad(f"I can't reach that chat ({html.escape(str(e)[:80])}). Is ELISHA in it?")
        gid = chat.id
        if chat.type == "private":
            return await bad("That's a person, not a group or channel.")
        if me.status in ("left", "kicked"):
            return await bad("ELISHA isn't in that chat.")
        if chat.type == "channel":
            if me.status != "administrator" or getattr(me, "can_post_messages", None) is False:
                return await bad(
                    "ELISHA must be an <b>admin</b> of that channel with the <b>Post messages</b> right. "
                    "Add ELISHA as admin, then send the channel again."
                )
            _remember_channel(gid, chat.title)
            what = "📢 channel"
        else:
            extra = get_setting("extra_groups", {}) or {}
            extra[str(gid)] = chat.title or str(gid)
            set_setting("extra_groups", extra)
            what = "group"
        done_note = f"✅ Added {what} {html.escape(chat.title or str(gid))}."
        if cid is None:
            await _reply_panel(context, uid, scr_channels(done_note + ("" if chat.type == "channel" else " Pick it inside a campaign.")))
            return True
        mutate(cid, lambda c: _upsert_target(c, gid, None))
        await _reply_panel(context, uid, scr_targets(get_campaign(cid), done_note))
        return True
    if step == "reactions":
        parsed = parse_reactions_from_message(msg)
        if not parsed:
            return await bad(
                "No valid reaction emoji found. Send 1 to 3 Telegram Premium custom emojis or standard reaction emojis (e.g. 🔥⚡❤️), or /cancel."
            )
        set_fields(cid, reactions=parsed, heart=True)
        await _reply_panel(
            context, uid,
            scr_reactions(get_campaign(cid), f"✅ Saved {len(parsed)} reaction(s): {_fmt_rx_list_html(parsed)}"),
        )
        return True
    return True


# ==========================================================================
# callbacks
# ==========================================================================
def _is_owner_q(q) -> bool:
    return bool(q.from_user and q.from_user.id in OWNER_IDS and q.message and q.message.chat.type == "private")


async def _edit(q, screen):
    text, kb = screen
    try:
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb, link_preview_options=_NO_PREVIEW)
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


def _cycle(values: list, cur):
    try:
        return values[(values.index(cur) + 1) % len(values)]
    except ValueError:
        return values[0]


async def _send_preview(context, uid: int, c: dict, cr: dict):
    probe = dict(c, track=False)
    text = core.render_text(cr.get("text_html") or "", group="Preview group")
    try:
        msg, note = await deliver(context.bot, probe, cr, text, uid, None, track=False)
    except TelegramError as e:
        await context.bot.send_message(uid, f"⚠️ Preview failed: {html.escape(str(e)[:200])}", parse_mode=HTML)
        return
    cap = f"👆 <i>Preview (random words re-roll every send). Deletes itself in {PREVIEW_LIFETIME_SECONDS}s.</i>"
    if note:
        cap += f"\n⚠️ {html.escape(note)}"
    note_msg = await context.bot.send_message(uid, cap, parse_mode=HTML)
    if context.application.job_queue:
        for m in (msg, note_msg):
            context.application.job_queue.run_once(
                _autodelete, PREVIEW_LIFETIME_SECONDS,
                data={"chat_id": uid, "message_id": m.message_id},
            )


async def _autodelete(context: ContextTypes.DEFAULT_TYPE):
    d = context.job.data
    with contextlib.suppress(TelegramError):
        await context.bot.delete_message(chat_id=d["chat_id"], message_id=d["message_id"])


def _result_text(name: str, res: dict) -> str:
    lines = [f"🚀 <b>{html.escape(name)}</b>: delivered to <b>{res['ok']}</b> chat{'s' if res['ok'] != 1 else ''}."]
    for t, w in res["skipped"][:6]:
        lines.append(f"⏭ {html.escape(t)} — {html.escape(w)}")
    for t, w in res["failed"][:6]:
        lines.append(f"⚠️ {html.escape(t)} — {html.escape(w[:100])}")
    for n in res["notes"][:3]:
        lines.append(f"ℹ️ {html.escape(n)}")
    return "\n".join(lines)


async def _bg_send_now(context, uid: int, cid: int):
    await _refresh_elisha_groups_async()
    c = get_campaign(cid)
    if not c:
        return
    try:
        res = await fire(context.bot, c, force=True)
        await context.bot.send_message(uid, _result_text(c["name"], res), parse_mode=HTML)
    except Exception as e:
        logger.exception("promo_hub: send-now failed")
        await context.bot.send_message(uid, f"⚠️ Send failed: {html.escape(str(e)[:200])}", parse_mode=HTML)


async def on_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not _is_owner_q(q):
        await q.answer("Owner only.", show_alert=True)
        return
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    arg = parts[2:]
    uid = q.from_user.id

    def cid_() -> int:
        return int(arg[0])

    try:
        if act in ("list", "tgt", "hc", "set"):
            await _refresh_elisha_groups_async()

        if act == "wcancel":
            _wiz.pop(uid, None)
            await q.answer("Cancelled")
            with contextlib.suppress(TelegramError):
                await q.message.delete()
            return
        if act == "list":
            await q.answer()
            return await _edit(q, scr_list())
        if act == "set":
            await q.answer()
            return await _edit(q, scr_settings())
        if act == "gap":
            set_setting("min_gap_min", int(arg[0]))
            await q.answer("Saved")
            return await _edit(q, scr_settings())
        if act == "new":
            await q.answer()
            return await _ask(q, context, uid, "new_name")
        if act == "blast":
            c = create_campaign(f"Blast {dt.datetime.now(IST).strftime('%d %b %H:%M')}")
            await q.answer()
            return await _ask(q, context, uid, "add_creative", c["id"], blast=True)

        if act == "chs":
            await q.answer()
            return await _edit(q, scr_channels())
        if act == "chadd":
            await q.answer()
            return await _ask(q, context, uid, "addgroup", None)
        if act == "chdel":
            forget_channel_everywhere(int(arg[0]))
            await q.answer("Forgotten")
            return await _edit(q, scr_channels("🗑 Removed (and taken off every campaign)."))
        if act == "hc":
            await q.answer("Checking… 🩺")
            res = await check_chats(context.bot, list(known_groups()) + list(known_channels()))
            return await _edit(q, scr_health(res, "ph:hc", "ph:list"))
        if act == "pall":
            n = pause_all()
            await q.answer(f"Paused {n} campaign{'s' if n != 1 else ''}")
            return await _edit(q, scr_list())
        if act == "rall":
            n, asked = resume_all()
            await q.answer(f"Resumed {n} of {asked}")
            return await _edit(q, scr_list())

        c = get_campaign(cid_())
        if not c:
            await q.answer("That campaign no longer exists.", show_alert=True)
            return await _edit(q, scr_list())
        cid = c["id"]

        if act == "open":
            await q.answer()
            return await _edit(q, scr_main(c))
        if act == "tog":
            if c["enabled"]:
                set_fields(cid, enabled=False, next_due_ts=None)
                await q.answer("Paused")
            else:
                err = core.can_activate(c)
                if err:
                    return await q.answer(err, show_alert=True)
                set_fields(cid, enabled=True, next_due_ts=None, last_error=None,
                           sent_rounds=0 if core.finished(c) else c["sent_rounds"])
                await q.answer("Active ✅")
            return await _edit(q, scr_main(get_campaign(cid)))
        if act == "dps":
            await q.answer()
            return await _edit(q, scr_delposts(c))
        if act in ("dpl", "dpa"):
            await q.answer("Deleting…")
            res = await delete_posts(context.bot, cid, latest_only=(act == "dpl"))
            return await _edit(q, scr_delposts(get_campaign(cid), _delete_note(res)))
        if act == "dup":
            new = duplicate_campaign(cid)
            await q.answer("Copied — it's paused until you activate it")
            return await _edit(q, scr_main(new, "📄 This is the copy. Change what you like, then ▶️ Activate."))
        if act == "hcc":
            await q.answer("Checking… 🩺")
            res = await check_chats(context.bot, [x for x, _ in resolve_targets(c)], want_pin=bool(c.get("pin")))
            return await _edit(q, scr_health(res, f"ph:hcc:{cid}", f"ph:tgt:{cid}"))
        if act == "ren":
            await q.answer()
            return await _ask(q, context, uid, "rename", cid)
        if act == "del":
            await q.answer()
            return await _edit(q, scr_confirm("del", c))
        if act == "delok":
            delete_campaign(cid)
            await q.answer("Deleted")
            return await _edit(q, scr_list())
        if act == "now":
            if not core.is_sendable(c):
                return await q.answer("Add a creative first.", show_alert=True)
            if not resolve_targets(c):
                return await q.answer("Pick at least one group or channel first.", show_alert=True)
            await q.answer()
            return await _edit(q, scr_confirm("now", c))
        if act == "nowok":
            await q.answer("Sending…")
            await _edit(q, scr_main(c, "🚀 Sending now — I'll DM you the result."))
            context.application.create_task(_bg_send_now(context, uid, cid))
            return
        if act == "prev":
            idx, cr, _, _ = core.pick_creative(c)
            if cr is None:
                return await q.answer("Add a creative first.", show_alert=True)
            await q.answer()
            return await _send_preview(context, uid, c, cr)

        # ---- creatives
        if act == "cre":
            await q.answer()
            return await _edit(q, scr_creatives(c))
        if act == "cadd":
            await q.answer()
            return await _ask(q, context, uid, "add_creative", cid)
        if act == "cedit":
            await q.answer()
            return await _ask(q, context, uid, "edit_creative", cid, idx=int(arg[1]))
        if act == "cview":
            i = int(arg[1])
            if not 0 <= i < len(c["creatives"]):
                return await q.answer("Gone.")
            await q.answer()
            return await _send_preview(context, uid, c, c["creatives"][i])
        if act == "cdel":
            i = int(arg[1])
            mutate(cid, lambda x: x["creatives"].pop(i) if 0 <= i < len(x["creatives"]) else None)
            mutate(cid, lambda x: x.update(next_idx=0, last_idx=None))
            await q.answer("Deleted")
            return await _edit(q, scr_creatives(get_campaign(cid)))
        if act == "crot":
            set_fields(cid, rotation="random" if c["rotation"] == "sequential" else "sequential")
            await q.answer("Order changed")
            return await _edit(q, scr_creatives(get_campaign(cid)))
        if act == "cai":
            i = int(arg[1])
            if not 0 <= i < len(c["creatives"]) or not (c["creatives"][i].get("text_html") or "").strip():
                return await q.answer("That creative has no text to rewrite.", show_alert=True)
            await q.answer()
            kb = InlineKeyboardMarkup([
                [_B("✨ Same tone, fresh wording", f"ph:caigo:{cid}:{i}:plain")],
                [_B("🔥 Funny roaster-style", f"ph:caigo:{cid}:{i}:roast")],
                [_B("⬅️ Back", f"ph:cre:{cid}")],
            ])
            return await _edit(
                q,
                (
                    f"✨ <b>AI variants</b> of creative #{i + 1}\n\n"
                    "I'll write up to 6 rewrites via ELISHA's Groq AI, keep every link and @username intact, "
                    "and add the validated ones as new creatives.",
                    kb,
                ),
            )
        if act == "caigo":
            i, style = int(arg[1]), arg[2]
            room = core.MAX_CREATIVES - len(c["creatives"])
            if room <= 0:
                return await q.answer(f"Already at {core.MAX_CREATIVES} creatives.", show_alert=True)
            base = c["creatives"][i]
            await q.answer("Writing… (10–20 s)")
            await _edit(q, ("✨ Writing variants via Groq AI… give me a few seconds.", InlineKeyboardMarkup([])))
            await context.bot.send_chat_action(uid, "typing")
            variants, err = await asyncio.to_thread(ai_variants_blocking, base.get("text_html") or "", style, min(6, room))
            if err:
                return await _edit(q, scr_creatives(c, f"⚠️ {html.escape(err)}"))
            added = [
                {"text_html": v, "media_type": base.get("media_type"), "media_file_id": base.get("media_file_id")}
                for v in variants
            ]
            mutate(cid, lambda x: x["creatives"].extend(added))
            return await _edit(q, scr_creatives(get_campaign(cid), f"✅ Added {len(added)} AI variants."))

        # ---- buttons
        if act == "btn":
            await q.answer()
            return await _edit(q, scr_buttons(c))
        if act == "bedit":
            await q.answer()
            return await _ask(q, context, uid, "buttons", cid)
        if act == "bclear":
            set_fields(cid, buttons=[])
            await q.answer("Cleared")
            return await _edit(q, scr_buttons(get_campaign(cid)))
        if act == "btrack":
            set_fields(cid, track=not c["track"])
            await q.answer("Tracking " + ("ON" if not c["track"] else "OFF"))
            return await _edit(q, scr_buttons(get_campaign(cid)))

        # ---- groups
        if act == "tgt":
            await q.answer()
            return await _edit(q, scr_targets(c))
        if act == "tgall":
            set_fields(cid, all_groups=not c["all_groups"])
            await q.answer("All approved groups " + ("ON" if not c["all_groups"] else "OFF"))
            return await _edit(q, scr_targets(get_campaign(cid)))
        if act == "tgallch":
            set_fields(cid, all_channels=not c.get("all_channels"))
            await q.answer("All channels " + ("ON" if not c.get("all_channels") else "OFF"))
            return await _edit(q, scr_targets(get_campaign(cid)))
        if act == "tgtog":
            gid = int(arg[1])
            def _tg(x):
                if any(t["chat_id"] == gid for t in x["targets"]):
                    x["targets"] = [t for t in x["targets"] if t["chat_id"] != gid]
                else:
                    x["targets"].append({"chat_id": gid, "thread_id": None})
            mutate(cid, _tg)
            await q.answer()
            return await _edit(q, scr_targets(get_campaign(cid)))
        if act == "tgtopic":
            if int(arg[1]) in known_channels():
                return await q.answer("Channels have no topics.", show_alert=True)
            await q.answer()
            return await _ask(q, context, uid, "topic", cid, chat_id=int(arg[1]))
        if act == "tgadd":
            await q.answer()
            return await _ask(q, context, uid, "addgroup", cid)

        # ---- schedule
        if act == "sch":
            await q.answer()
            return await _edit(q, scr_schedule(c))
        if act == "reps":
            m = int(arg[1])
            unit, every = rc.normalise_repeat("minute", m)
            set_fields(cid, repeat_unit=unit, repeat_every=every, next_due_ts=None)
            await q.answer("Saved")
            return await _edit(q, scr_schedule(get_campaign(cid)))
        if act == "qp":
            plan = _QUICK_PLANS.get(arg[1])
            if not plan:
                return await q.answer()
            _label, hh, mm, every_min, s0, s1 = plan
            unit, every = rc.normalise_repeat("minute", every_min)
            set_fields(cid, hour=hh, minute=mm, repeat_unit=unit, repeat_every=every,
                       slot_start=s0, slot_end=s1, next_due_ts=None)
            await q.answer("Schedule set ✅")
            return await _edit(q, scr_schedule(get_campaign(cid), f"⚡ {_label[2:]} applied."))
        if act == "dow":
            i = int(arg[1])
            set_fields(cid, weekdays=rc.toggle_bit(c["weekdays"], i, rc.ALL_WEEKDAYS), next_due_ts=None)
            await q.answer()
            return await _edit(q, scr_schedule(get_campaign(cid)))
        if act in ("time", "repc", "slot", "sdate", "edate"):
            await q.answer()
            return await _ask(q, context, uid, {"repc": "repeat"}.get(act, act), cid)

        # ---- behaviour
        if act == "beh":
            await q.answer()
            return await _edit(q, scr_behaviour(c))
        if act == "rx":
            await q.answer()
            return await _edit(q, scr_reactions(c))
        if act == "rxon":
            new_val = not bool(c.get("heart"))
            if new_val and not get_campaign_reactions(c):
                set_fields(cid, heart=True, reactions=[{"type": "emoji", "emoji": HEART}])
            else:
                set_fields(cid, heart=new_val)
            await q.answer("Reactions ON" if new_val else "Reactions OFF")
            return await _edit(q, scr_reactions(get_campaign(cid)))
        if act == "rxtog":
            pidx = int(arg[1])
            if not 0 <= pidx < len(_PROMO_RX_PRESETS):
                return await q.answer()
            em = _PROMO_RX_PRESETS[pidx][0]
            cur_rx = list(get_campaign_reactions(c))
            exists = [i for i, x in enumerate(cur_rx) if x.get("type") == "emoji" and x.get("emoji") == em]
            if exists:
                cur_rx.pop(exists[0])
                set_fields(cid, reactions=cur_rx, heart=bool(cur_rx))
                await q.answer("Removed")
            else:
                if len(cur_rx) >= MAX_PROMO_REACTIONS:
                    return await q.answer(f"Max {MAX_PROMO_REACTIONS} reactions allowed. Remove one first!", show_alert=True)
                cur_rx.append({"type": "emoji", "emoji": em})
                set_fields(cid, reactions=cur_rx, heart=True)
                await q.answer(f"Added ({len(cur_rx)}/{MAX_PROMO_REACTIONS})")
            return await _edit(q, scr_reactions(get_campaign(cid)))
        if act == "rxdel":
            slot = int(arg[1])
            cur_rx = list(get_campaign_reactions(c))
            if 0 <= slot < len(cur_rx):
                cur_rx.pop(slot)
                set_fields(cid, reactions=cur_rx, heart=bool(cur_rx))
                await q.answer("Removed")
            else:
                await q.answer()
            return await _edit(q, scr_reactions(get_campaign(cid)))
        if act == "rxclr":
            set_fields(cid, reactions=[], heart=False)
            await q.answer("Cleared")
            return await _edit(q, scr_reactions(get_campaign(cid), "🗑 Cleared all reactions."))
        if act == "rxdef":
            set_fields(cid, reactions=[{"type": "emoji", "emoji": HEART}], heart=True)
            await q.answer("Reset to ❤")
            return await _edit(q, scr_reactions(get_campaign(cid), "❤️ Reset to default ❤."))
        if act == "rxask":
            await q.answer()
            _wiz[uid] = {"step": "reactions", "cid": cid, "ts": time.time()}
            prompt_txt = (
                "✨ <b>Send 1 to 3 Custom / Premium Reactions</b>\n\n"
                "Send <b>1, 2, or 3 emojis</b> in a single message right now — "
                "any mix of <b>Telegram Premium Custom Emojis</b> and standard reactions (e.g. 🔥⚡❤️).\n\n"
                "• Exact Premium <code>custom_emoji_id</code> will be preserved!\n"
                "• Send <code>/cancel</code> to abort."
            )
            return await _edit(q, (prompt_txt, InlineKeyboardMarkup([[_B("⬅️ Cancel", f"ph:rx:{cid}")]])))
        if act == "bt":
            f = arg[1]
            if f not in ("delete_last", "silent", "protect", "preview", "skip_dead", "heart"):
                return await q.answer()
            set_fields(cid, **{f: not c.get(f, f == "heart")})
            await q.answer()
            return await _edit(q, scr_behaviour(get_campaign(cid)))
        if act == "bc":
            f = arg[1]
            if f == "pin":
                nxt = (False, False) if (c["pin"] and c["pin_notify"]) else ((True, True) if c["pin"] else (True, False))
                set_fields(cid, pin=nxt[0], pin_notify=nxt[1])
            elif f == "delete_after_min":
                set_fields(cid, delete_after_min=_cycle(_DEL_PRESETS, c["delete_after_min"]))
            elif f == "jitter_min":
                set_fields(cid, jitter_min=_cycle(_JITTER_PRESETS, c["jitter_min"]), next_due_ts=None)
            elif f == "max_sends":
                set_fields(cid, max_sends=_cycle(_MAX_PRESETS, c["max_sends"]))
            await q.answer()
            return await _edit(q, scr_behaviour(get_campaign(cid)))

        # ---- stats
        if act == "stats":
            await q.answer()
            return await _edit(q, scr_stats(c))
        if act == "csv":
            rows = all_clicks(cid)
            if not rows:
                return await q.answer("No taps recorded yet.", show_alert=True)
            await q.answer()
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(["time", "user_id", "name", "username", "button"])
            for r in rows:
                w.writerow([_ts(r["ts"]), r["user_id"], r["name"] or "", r["username"] or "", r["label"] or ""])
            data = io.BytesIO(buf.getvalue().encode("utf-8-sig"))
            data.name = f"promo_{cid}_taps.csv"
            await context.bot.send_document(uid, data, filename=data.name, caption="Everyone who tapped a button 📎")
            return
        await q.answer()
    except ApplicationHandlerStop:
        raise
    except BadRequest as e:
        if "not modified" in str(e).lower():
            return
        logger.exception("promo_hub: panel action %s failed", act)
        with contextlib.suppress(Exception):
            await q.answer("Telegram refused that. Check logs.", show_alert=True)
    except Exception:
        logger.exception("promo_hub: panel action %s failed", act)
        with contextlib.suppress(Exception):
            await q.answer("Something went wrong.", show_alert=True)


# ==========================================================================
# public side: popup buttons + tap tracking deep links
# ==========================================================================
async def on_popup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    try:
        _, cid, ri, ci = (q.data or "").split(":")
        c = get_campaign(int(cid))
        b = rc.normalise_buttons(c["buttons"])[int(ri)][int(ci)] if c else None
    except (ValueError, IndexError, TypeError):
        b = None
    if not b or b["kind"] != "popup":
        await q.answer()
        return
    with contextlib.suppress(Exception):
        record_click(c["id"], q.from_user, b["text"])
    await q.answer(b["value"][:200], show_alert=True)


async def on_track_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/start pc_<campaign>_<row>_<col>: count tap, hand over real link; normal /start passes through untouched!"""
    msg, user = update.effective_message, update.effective_user
    args = context.args or []
    if not msg or not user or not args or not args[0].startswith("pc_"):
        return
    try:
        _, cid, ri, ci = args[0].split("_")
        c = get_campaign(int(cid))
        b = rc.normalise_buttons(c["buttons"])[int(ri)][int(ci)] if c else None
    except (ValueError, IndexError, TypeError):
        b = None
    if not b or b["kind"] != "url":
        await msg.reply_text("That link has expired.")
        raise ApplicationHandlerStop
    with contextlib.suppress(Exception):
        record_click(c["id"], user, b["text"])
    await msg.reply_text(
        "🔗 Here you go!",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(b["text"][:60], url=b["value"])]]),
    )
    raise ApplicationHandlerStop


# ==========================================================================
# commands + conflict-free ELISHA install
# ==========================================================================
def _owner_dm(update: Update) -> bool:
    return bool(
        update.effective_user and update.effective_user.id in OWNER_IDS
        and update.effective_chat and update.effective_chat.type == "private"
    )


async def cmd_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id not in OWNER_IDS:
        return
    if not _owner_dm(update):
        if update.effective_chat and update.effective_chat.type in ("group", "supergroup"):
            with contextlib.suppress(Exception):
                await update.effective_message.reply_text("Promo Hub opens in my DM — message me /promo there 📣")
        return
    _wiz.pop(update.effective_user.id, None)
    await _refresh_elisha_groups_async()
    text, kb = scr_list()
    await update.effective_message.reply_text(text, parse_mode=HTML, reply_markup=kb)


async def cmd_blast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _owner_dm(update):
        return
    await _refresh_elisha_groups_async()
    c = create_campaign(f"Blast {dt.datetime.now(IST).strftime('%d %b %H:%M')}")
    await _ask(None, context, update.effective_user.id, "add_creative", c["id"], blast=True)


async def on_bot_membership(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cm = update.my_chat_member
    if not cm or cm.chat.type != "channel":
        return
    cid, new = cm.chat.id, cm.new_chat_member
    if new.status in ("left", "kicked"):
        if _forget_channel(cid):
            await _tell_owners(
                context.bot,
                f"📢 Removed from channel <b>{html.escape(cm.chat.title or str(cid))}</b> — off the Promo Hub list.",
            )
        return
    by_owner = bool(cm.from_user and cm.from_user.id in OWNER_IDS)
    if new.status == "administrator" and getattr(new, "can_post_messages", None) is not False and by_owner:
        if _remember_channel(cid, cm.chat.title):
            await _tell_owners(
                context.bot,
                f"📢 Channel <b>{html.escape(cm.chat.title or str(cid))}</b> added to ELISHA Promo Hub. "
                "Pick it in a campaign (👥 Groups &amp; channels) or switch on “All channels”.",
            )


def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


async def start_promo_hub_worker(app) -> None:
    """Called in ELISHA post_init: warms approved groups cache + ensures fallback scheduler if job_queue is None."""
    await _refresh_elisha_groups_async()
    if app.job_queue is None:
        existing = app.bot_data.get("promo_hub_worker")
        if existing is None or existing.done():
            app.bot_data["promo_hub_worker"] = asyncio.create_task(
                _asyncio_promo_loop(app),
                name="elisha-promo-hub-worker",
            )
            print("✅ ELISHA Promo Hub asyncio scheduler started (fallback mode)", flush=True)


def install(app) -> None:
    """Conflict-free installer for ELISHA BOT."""
    track_grp = _pick_free_group(app, preferred=-108, step=-1)
    wiz_grp = _pick_free_group(app, preferred=-28, step=-1)
    cmd_grp = _pick_free_group(app, preferred=25, step=1)
    act_grp = _pick_free_group(app, preferred=26, step=1)
    mem_grp = _pick_free_group(app, preferred=27, step=1)

    app.add_handler(CommandHandler("start", on_track_start, filters=filters.ChatType.PRIVATE), group=track_grp)
    app.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO | filters.VIDEO | filters.ANIMATION | filters.Document.ALL),
            on_wizard_message,
        ),
        group=wiz_grp,
    )
    app.add_handler(CommandHandler("promo", cmd_promo), group=cmd_grp)
    app.add_handler(CommandHandler("blast", cmd_blast), group=cmd_grp)
    app.add_handler(CallbackQueryHandler(on_panel, pattern=r"^ph:"), group=cmd_grp)
    app.add_handler(CallbackQueryHandler(on_popup, pattern=r"^pp:"), group=cmd_grp)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, on_activity, block=False), group=act_grp)
    app.add_handler(ChatMemberHandler(on_bot_membership, ChatMemberHandler.MY_CHAT_MEMBER), group=mem_grp)

    if app.job_queue is not None:
        app.job_queue.run_repeating(promo_job, interval=JOB_INTERVAL_SECONDS, first=20, name="elisha_promo_hub")
        sched = "JobQueue (30s)"
    else:
        sched = "Asyncio worker (post_init)"

    print(
        f"✅ ELISHA Promo Hub registered (track={track_grp}, wiz={wiz_grp}, cmd={cmd_grp}, "
        f"act={act_grp}, mem={mem_grp}, scheduler={sched})",
        flush=True,
    )


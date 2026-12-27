# -*- coding: utf-8 -*-
"""ELISHA Global Join-Request Instant Auto-DM Engine (v15.0).

Works automatically across ALL groups and channels where ELISHA is an admin with
'Invite Users via Link' permission and Join Requests are enabled:
  - Instantly DMs every new member on ChatJoinRequest WITHOUT any /start tap
  - Sends an aesthetic 'Request Received' card + optional Today's HD Exam Countdown Poster
  - Sends a follow-up 'You're In!' DM note the moment an admin approves the request
  - Syncs contacted users into dm_forensic_archive.db (dm_users) & auto-revives dead cache
  - Includes a 1-tap deep-link opt-in (/start cd_dm) to lock in permanent daily DMs
  - Full Owner Control Panel (/joinreqdm & inside Daily Exam Countdown Studio) + CSV export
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
from datetime import datetime
import html
import io
import json
import logging
from pathlib import Path
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from telegram import (
    ChatMember,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputFile,
    Update,
)
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
)

logger = logging.getLogger(__name__)

# ELISHA_GLOBAL_JOINREQ_AUTODM_V15
IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CFG_PATH = DATA_DIR / "join_request_autodm_config.json"
REPORT_DB_PATH = DATA_DIR / "countdown_dm_reports.db"

PRIMARY_OWNER = 8949872235

# Daily in-memory poster cache: (cache_key, date_iso) -> {"bytes": bytes, "caption": str, "file_id": str | None}
_DAILY_POSTER_CACHE: Dict[Tuple[int, str], Dict[str, Any]] = {}
# Dedup guard for duplicate updates within 20s
_JOINREQ_DEDUP: Dict[Tuple[int, int], float] = {}


def _get_owner_ids() -> List[int]:
    ids: List[int] = [PRIMARY_OWNER]
    for mod_name in ("app.config.settings", "app.handlers.api_keys"):
        try:
            m = __import__(mod_name, fromlist=["OWNER_ID", "OWNER_IDS"])
            oid = getattr(m, "OWNER_ID", None)
            if oid and int(oid) not in ids:
                ids.append(int(oid))
            for x in (getattr(m, "OWNER_IDS", ()) or ()):
                if x and int(x) not in ids:
                    ids.append(int(x))
        except Exception:
            pass
    return ids


def _is_owner(user_id: Optional[int]) -> bool:
    return bool(user_id and int(user_id) in _get_owner_ids())


# ==============================================================================
# PERSISTENT GLOBAL CONFIG (DEFAULT: ON FOR ALL GROUPS & CHANNELS!)
# ==============================================================================
def _default_cfg() -> Dict[str, Any]:
    return {
        "enabled": True,
        "send_countdown_poster": False,
        "send_approved_note": True,
        "notify_owner": True,
        "disabled_groups": [],
    }


# TURBO_JOINREQ_AUTODM_V1
_TURBO_CFG_CACHE: Optional[Dict[str, Any]] = None
_TURBO_CFG_TS: float = 0.0
_TURBO_BOT_USERNAME: str = ""
_TURBO_JCAP_CACHE: Dict[int, Tuple[bool, bool, float]] = {}


def get_joinreq_cfg() -> Dict[str, Any]:
    global _TURBO_CFG_CACHE, _TURBO_CFG_TS
    now_m = time.monotonic()
    if _TURBO_CFG_CACHE is not None and (now_m - _TURBO_CFG_TS) < 15.0:
        return _TURBO_CFG_CACHE
    base = _default_cfg()
    if CFG_PATH.exists():
        try:
            raw = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
    if not isinstance(base.get("disabled_groups"), list):
        base["disabled_groups"] = []
    _TURBO_CFG_CACHE = base
    _TURBO_CFG_TS = now_m
    return base


def update_joinreq_cfg(**changes) -> Dict[str, Any]:
    global _TURBO_CFG_CACHE, _TURBO_CFG_TS
    _TURBO_CFG_CACHE = None
    cfg = dict(get_joinreq_cfg())
    cfg.update(changes)
    tmp = CFG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CFG_PATH)
    _TURBO_CFG_CACHE = cfg
    _TURBO_CFG_TS = time.monotonic()
    return cfg


# ==============================================================================
# SQLITE TRACKING TABLES
# ==============================================================================
def _db_connect() -> sqlite3.Connection:
    REPORT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(REPORT_DB_PATH, timeout=30.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("""
        CREATE TABLE IF NOT EXISTS join_request_dm_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            chat_title TEXT DEFAULT '',
            user_id INTEGER NOT NULL,
            username TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            status TEXT NOT NULL,
            poster_sent INTEGER DEFAULT 0,
            approved_note_sent INTEGER DEFAULT 0,
            error_detail TEXT DEFAULT '',
            requested_date_ist TEXT NOT NULL,
            requested_at_ist TEXT NOT NULL,
            approved_at_ist TEXT DEFAULT ''
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS join_request_pending (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            user_chat_id INTEGER NOT NULL,
            chat_title TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            log_id INTEGER DEFAULT 0,
            created_ts REAL NOT NULL,
            PRIMARY KEY (chat_id, user_id)
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_jr_logs_date ON join_request_dm_logs(requested_date_ist DESC)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_jr_logs_chat ON join_request_dm_logs(chat_id)")
    if not globals().get("_V108_SCHEMA_READY"):
        existing_cols = {r[1] for r in con.execute("PRAGMA table_info(join_request_dm_logs)").fetchall()}
        for col_name, col_def in (
            ("created_ts", "REAL DEFAULT 0"),
            ("dm_ms", "INTEGER DEFAULT 0"),
            ("req_age_ms", "INTEGER DEFAULT -1"),
            ("error_cat", "TEXT DEFAULT ''"),
            ("fire_path", "TEXT DEFAULT 'ptb'"),
        ):
            if col_name not in existing_cols:
                with contextlib.suppress(Exception):
                    con.execute(f"ALTER TABLE join_request_dm_logs ADD COLUMN {col_name} {col_def}")
        con.execute("CREATE INDEX IF NOT EXISTS idx_jr_logs_ts ON join_request_dm_logs(created_ts DESC)")
        globals()["_V108_SCHEMA_READY"] = True
    con.commit()
    return con


def classify_autodm_error(status: str, error_detail: str = "") -> str:
    if str(status or "").strip().lower() == "delivered":
        return "delivered"
    low = str(error_detail or "").lower()
    if "blocked by the user" in low or "user is deactivated" in low or "user_is_blocked" in low:
        return "blocked"
    if (
        "can't initiate conversation" in low
        or "cannot initiate conversation" in low
        or "chat not found" in low
        or "peer_id_invalid" in low
        or "user_privacy" in low
        or "forbidden" in low
    ):
        return "refused"
    if "retryafter" in low or "too many requests" in low or "429" in low:
        return "flood"
    return "other"


def _log_joinreq_sync(
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    user_chat_id: int,
    username: str,
    full_name: str,
    first_name: str,
    status: str,
    poster_sent: bool,
    error_detail: str = "",
    dm_ms: Optional[int] = None,
    req_age_ms: Optional[int] = None,
    error_cat: str = "",
    fire_path: str = "ptb",
) -> int:
    con = _db_connect()
    try:
        now_dt = datetime.now(IST)
        now_ts = time.time()
        d_iso = now_dt.date().isoformat()
        ts_s = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        ecat = str(error_cat or classify_autodm_error(status, error_detail))
        dm_ms_i = int(dm_ms) if dm_ms is not None else 0
        age_ms_i = int(req_age_ms) if req_age_ms is not None else -1
        fpath = str(fire_path or "ptb")[:24]
        cur = con.execute(
            """
            INSERT INTO join_request_dm_logs
            (chat_id, chat_title, user_id, username, full_name, status, poster_sent, error_detail,
             requested_date_ist, requested_at_ist, created_ts, dm_ms, req_age_ms, error_cat, fire_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(chat_id), str(chat_title or ""), int(user_id), str(username or ""),
                str(full_name or ""), str(status), 1 if poster_sent else 0,
                str(error_detail or "")[:200], d_iso, ts_s,
                now_ts, dm_ms_i, age_ms_i, ecat, fpath,
            ),
        )
        log_id = int(cur.lastrowid)
        if status == "delivered":
            con.execute(
                """
                INSERT INTO join_request_pending
                (chat_id, user_id, user_chat_id, chat_title, first_name, log_id, created_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    user_chat_id = excluded.user_chat_id,
                    chat_title = excluded.chat_title,
                    first_name = excluded.first_name,
                    log_id = excluded.log_id,
                    created_ts = excluded.created_ts
                """,
                (int(chat_id), int(user_id), int(user_chat_id), str(chat_title or ""), str(first_name or ""), log_id, time.time()),
            )
        con.commit()
        return log_id
    finally:
        con.close()


def _pop_pending_joinreq_sync(chat_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    con = _db_connect()
    try:
        row = con.execute(
            "SELECT * FROM join_request_pending WHERE chat_id = ? AND user_id = ?",
            (int(chat_id), int(user_id)),
        ).fetchone()
        if not row:
            return None
        con.execute("DELETE FROM join_request_pending WHERE chat_id = ? AND user_id = ?", (int(chat_id), int(user_id)))
        con.commit()
        return dict(row)
    finally:
        con.close()


def _mark_approved_note_sent_sync(log_id: int) -> None:
    if not log_id:
        return
    con = _db_connect()
    try:
        ts_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        con.execute(
            "UPDATE join_request_dm_logs SET approved_note_sent = 1, approved_at_ist = ? WHERE id = ?",
            (ts_s, int(log_id)),
        )
        con.commit()
    finally:
        con.close()


def _sync_user_to_dm_and_revive_sync(
    *,
    user_id: int,
    username: str,
    first_name: str,
    last_name: str,
) -> None:
    """Register contacted user in dm_forensic_archive.db (dm_users) and auto-revive
    from countdown_dm_suppressed_users so future daily broadcasts include them!"""
    now_ts = time.time()
    dm_db = DATA_DIR / "dm_forensic_archive.db"
    if dm_db.exists():
        try:
            dcon = sqlite3.connect(dm_db, timeout=10.0)
            cols = {r[1] for r in dcon.execute("PRAGMA table_info(dm_users)").fetchall()}
            if "user_id" in cols:
                existing = dcon.execute("SELECT 1 FROM dm_users WHERE user_id = ?", (int(user_id),)).fetchone()
                if existing:
                    dcon.execute(
                        """
                        UPDATE dm_users
                        SET username = CASE WHEN ? != '' THEN ? ELSE username END,
                            first_name = CASE WHEN ? != '' THEN ? ELSE first_name END,
                            last_name = CASE WHEN ? != '' THEN ? ELSE last_name END,
                            last_seen_ts = ?,
                            out_count = COALESCE(out_count, 0) + 1
                        WHERE user_id = ?
                        """,
                        (username, username, first_name, first_name, last_name, last_name, now_ts, int(user_id)),
                    )
                else:
                    dcon.execute(
                        """
                        INSERT INTO dm_users
                        (user_id, username, first_name, last_name, language_code, is_premium,
                         first_seen_ts, last_seen_ts, in_count, out_count, last_preview)
                        VALUES (?, ?, ?, ?, '', 0, ?, ?, 0, 1, 'Join-Request Auto-DM')
                        """,
                        (int(user_id), username, first_name, last_name, now_ts, now_ts),
                    )
                dcon.commit()
            dcon.close()
        except Exception:
            pass

    # Revive if previously suppressed as chat_not_found_dead
    try:
        rcon = _db_connect()
        try:
            rcon.execute(
                "DELETE FROM countdown_dm_suppressed_users WHERE user_id = ? AND reason = 'chat_not_found_dead'",
                (int(user_id),),
            )
            rcon.commit()
        finally:
            rcon.close()
    except Exception:
        pass


# ==============================================================================
# MESSAGE TEMPLATES + CACHED DAILY COUNTDOWN POSTER
# ==============================================================================
def _build_join_request_dm_text(first_name: str, chat_title: str) -> str:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or "our community")
    return (
        f"✨ <b>Request Received, {safe_name}!</b>\n\n"
        f"Your request to join <b>{safe_group}</b> has been received. 🌸\n\n"
        "<blockquote>"
        "🛡 <b>Quick Step:</b> Tap <b>Complete Human Verification</b> below to confirm you're a real member.\n"
        "⏳ Once verified, the group owner will be notified right away to review your request.\n"
        "🔔 You'll be added automatically the moment you're approved."
        "</blockquote>\n\n"
        "Sit tight, keep studying, and stay focused — I'll message you here as soon as you're in! ✨"
    )


def _build_join_request_verified_dm_text(first_name: str, chat_title: str) -> str:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or "our community")
    return (
        f"✅ <b>Human Verification Complete, {safe_name}!</b>\n\n"
        f"You're verified! We've notified the owner of <b>{safe_group}</b> to review your join request. 🔔\n\n"
        "<blockquote>"
        "⏳ Requests are reviewed manually, so approval may take a short while.\n"
        "💌 You'll be added automatically and get a quick confirmation right here once approved."
        "</blockquote>\n\n"
        "Nothing else to do — keep studying and see you inside soon! ✨"
    )


_GROUP_OPEN_LINK_CACHE: Dict[int, Tuple[str, float]] = {}
_APPROVED_WELCOME_DEDUP: Dict[Tuple[int, int], float] = {}


def _is_usable_tg_link(url: Any) -> bool:
    s = str(url or "").strip()
    if not s or " " in s:
        return False
    if not (s.startswith("https://t.me/") or s.startswith("http://t.me/")):
        return False
    if s.endswith("...") or s.endswith("…"):
        return False
    return True


async def _resolve_group_open_url(bot: Any, chat: Any, cm_invite_link: Any = None) -> str:
    """Resolve the best direct link to open the approved group/channel in Telegram."""
    chat_id = int(getattr(chat, "id", 0) or 0)
    uname = str(getattr(chat, "username", "") or "").strip().lstrip("@")
    if uname:
        return f"https://t.me/{uname}"

    now_m = time.monotonic()
    cached = _GROUP_OPEN_LINK_CACHE.get(chat_id)
    if cached and (now_m - cached[1]) < 600.0 and cached[0]:
        return cached[0]

    # 1. Check invite_link attached directly on the ChatMemberUpdated event (if full & not revoked)
    if cm_invite_link is not None and not bool(getattr(cm_invite_link, "is_revoked", False)):
        inv_u = str(getattr(cm_invite_link, "invite_link", "") or "").strip()
        if _is_usable_tg_link(inv_u):
            _GROUP_OPEN_LINK_CACHE[chat_id] = (inv_u, now_m)
            return inv_u

    # 2. Fetch live chat info (returns public @username or primary invite_link when bot is admin)
    with contextlib.suppress(Exception):
        ch_obj = await asyncio.wait_for(bot.get_chat(chat_id), timeout=2.5)
        ch_un = str(getattr(ch_obj, "username", "") or "").strip().lstrip("@")
        if ch_un:
            url = f"https://t.me/{ch_un}"
            _GROUP_OPEN_LINK_CACHE[chat_id] = (url, now_m)
            return url
        ch_inv = str(getattr(ch_obj, "invite_link", "") or "").strip()
        if _is_usable_tg_link(ch_inv):
            _GROUP_OPEN_LINK_CACHE[chat_id] = (ch_inv, now_m)
            return ch_inv

    # 3. Guaranteed private supergroup/channel direct deep-link fallback for approved members
    cid_str = str(chat_id)
    if cid_str.startswith("-100") and len(cid_str) > 4:
        return f"https://t.me/c/{cid_str[4:]}/1"
    return ""


def _build_approved_welcome_dm_text(first_name: str, chat_title: str, *, is_channel: bool = False) -> str:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or ("the channel" if is_channel else "the group"))
    if is_channel:
        return (
            f"🎉 <b>You're In, {safe_name}!</b>\n\n"
            f"Your request to join <b>{safe_group}</b> has just been approved. ✨\n\n"
            "<blockquote>"
            "✨ <b>Welcome Aboard</b>\n"
            "• Explore the latest posts &amp; pinned updates\n"
            "• Turn on notifications so you never miss out\n"
            "• Glad to have you with us"
            "</blockquote>\n\n"
            "Tap <b>Open Channel</b> below to jump right in! 👇"
        )
    return (
        f"🎉 <b>You're In, {safe_name}!</b>\n\n"
        f"Your request to join <b>{safe_group}</b> has just been approved. ✨\n\n"
        "<blockquote>"
        "✨ <b>Welcome Aboard</b>\n"
        "• Jump in and say hello to everyone\n"
        "• Check pinned messages &amp; group guidelines\n"
        "• Stay respectful and enjoy your time here"
        "</blockquote>\n\n"
        "Tap <b>Open Group</b> below to head straight inside! 👇"
    )



async def _get_daily_poster_for_chat(chat_id: int, chat_title: str) -> Tuple[Optional[bytes], Optional[str], Optional[str]]:
    """Fetch (or build & cache for today) the HD Daily Exam Countdown Poster for this chat
    (falls back to primary configured Countdown Studio group or NEET 2027 default)."""
    today_iso = datetime.now(IST).date().isoformat()
    cache_key = (int(chat_id), today_iso)
    cached = _DAILY_POSTER_CACHE.get(cache_key)
    if cached:
        return cached.get("bytes"), cached.get("caption"), cached.get("file_id")

    try:
        from app.handlers.daily_countdown_studio import (
            _read_store,
            build_daily_poster_and_caption,
            get_countdown_cfg,
        )

        store = _read_store()
        groups = store.get("groups") or {}
        if str(int(chat_id)) in groups:
            cfg = get_countdown_cfg(int(chat_id), title=chat_title)
        elif groups:
            # Reuse the primary group's exam/theme settings with this chat's title
            first_key = next(iter(groups.keys()))
            primary_cid = int(groups[first_key].get("chat_id") or int(first_key))
            cfg = dict(get_countdown_cfg(primary_cid))
            cfg["title"] = chat_title or cfg.get("title") or "SCHOLAR'S KINGDOM"
        else:
            cfg = get_countdown_cfg(int(chat_id), title=chat_title or "SCHOLAR'S KINGDOM")

        poster_bytes, caption = await build_daily_poster_and_caption(cfg)
        # Keep cache compact (evict stale dates)
        for k in list(_DAILY_POSTER_CACHE.keys()):
            if k[1] != today_iso:
                _DAILY_POSTER_CACHE.pop(k, None)
        _DAILY_POSTER_CACHE[cache_key] = {
            "bytes": poster_bytes,
            "caption": caption,
            "file_id": None,
        }
        return poster_bytes, caption, None
    except Exception as exc:
        logger.warning("JoinReq Auto-DM poster build failed for chat=%s: %s", chat_id, exc)
        return None, None, None


async def _get_bot_username(bot) -> str:
    global _TURBO_BOT_USERNAME
    if _TURBO_BOT_USERNAME:
        return _TURBO_BOT_USERNAME
    un = getattr(bot, "username", None)
    if un:
        _TURBO_BOT_USERNAME = str(un).lstrip("@")
        return _TURBO_BOT_USERNAME
    with contextlib.suppress(Exception):
        me = await bot.get_me()
        if getattr(me, "username", None):
            _TURBO_BOT_USERNAME = str(me.username).lstrip("@")
            return _TURBO_BOT_USERNAME
    return ""


async def _refresh_jcap_cache_bg(chat_id: int) -> None:
    try:
        from app.handlers.join_captcha import get_join_captcha_config
        jcfg = await get_join_captcha_config(int(chat_id))
        _TURBO_JCAP_CACHE[int(chat_id)] = (
            bool(jcfg.get("join_req_captcha")),
            bool(jcfg.get("auto_approve_welcome_dm")),
            time.monotonic(),
        )
    except Exception:
        pass


def _prewarm_turbo_caches() -> None:
    get_joinreq_cfg()
    try:
        import sqlite3 as _tsql
        db_file = Path(__file__).resolve().parents[2] / "quiz_bot.db"
        if db_file.exists():
            con = _tsql.connect(str(db_file), timeout=2.0)
            try:
                rows = con.execute(
                    "SELECT chat_id, join_req_captcha, auto_approve_welcome_dm FROM join_captcha_config"
                ).fetchall()
                now_m = time.monotonic()
                for cid, jrc, aaw in rows:
                    _TURBO_JCAP_CACHE[int(cid)] = (bool(jrc), bool(aaw), now_m)
            finally:
                con.close()
    except Exception:
        pass


async def _is_handled_by_join_captcha(chat_id: int) -> Tuple[bool, bool]:
    """Return (join_req_captcha_on, auto_approve_welcome_dm_on) from RAM cache (0ms hot path)."""
    cid = int(chat_id)
    now_m = time.monotonic()
    cached = _TURBO_JCAP_CACHE.get(cid)
    if cached is not None:
        cap_on, auto_app_on, ts = cached
        if (now_m - ts) > 20.0:
            asyncio.create_task(_refresh_jcap_cache_bg(cid))
        return cap_on, auto_app_on
    # Cold cache for an unconfigured group: fire DM immediately, populate cache in background
    _TURBO_JCAP_CACHE[cid] = (False, False, now_m)
    asyncio.create_task(_refresh_jcap_cache_bg(cid))
    return False, False


# ==============================================================================
# ELISHA_DIRECT_FIRE_AUTODM_V108: ZERO-QUEUE WEBHOOK DIRECT-FIRE BLASTER
# ==============================================================================
_DIRECT_FIRE_DEDUP: Dict[Tuple[int, int], float] = {}
_DIRECT_FIRE_TASKS: Dict[Tuple[int, int], Tuple[float, asyncio.Task]] = {}
_EDGE_FIRE_RESULTS: Dict[Tuple[int, int], Tuple[float, Dict[str, Any]]] = {}


def register_edge_joinreq_result(chat_id: int, user_id: int, result: Dict[str, Any]) -> None:
    """Store pre-completed render_start.py Edge Blaster DM result so bot.py never double-DMs."""
    now_m = time.monotonic()
    _EDGE_FIRE_RESULTS[(int(chat_id), int(user_id))] = (now_m, dict(result))
    if len(_EDGE_FIRE_RESULTS) > 500:
        cutoff = now_m - 90.0
        for k in [k for k, (ts, _) in _EDGE_FIRE_RESULTS.items() if ts < cutoff]:
            _EDGE_FIRE_RESULTS.pop(k, None)


def set_turbo_bot_username(username: str) -> None:
    global _TURBO_BOT_USERNAME
    un = str(username or "").strip().lstrip("@")
    if un:
        _TURBO_BOT_USERNAME = un


def _build_verify_kb_sync(chat_id: int, bot_un: str) -> InlineKeyboardMarkup:
    _hv_tag = f"hv_m{abs(chat_id)}" if chat_id < 0 else f"hv_p{chat_id}"
    base = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "🛡 Complete Human Verification",
            url=f"https://t.me/{bot_un}?start={_hv_tag}",
        )
        if bot_un
        else InlineKeyboardButton(
            "🛡 Complete Human Verification",
            callback_data=f"jr_verify:{chat_id}",
        )
    ]])
    try:
        from app.services.easy_buttons_pro import merge_easy_buttons
        merged = merge_easy_buttons("joinreq_autodm", chat_id=chat_id, base_markup=base, is_group=False)
        if merged is not None:
            return merged
    except Exception:
        pass
    return base


async def _direct_fire_dm_worker(
    *,
    bot: Any,
    chat_id: int,
    user_id: int,
    target_dm_id: int,
    first_name: str,
    chat_title: str,
    bot_un: str,
    req_age_ms: Optional[int],
) -> Dict[str, Any]:
    _t0 = time.perf_counter()
    try:
        from app.services.joinreq_intel_pro import blast_joinreq_dm_fast
        dm_text = _build_join_request_dm_text(first_name, chat_title)
        dm_kb = _build_verify_kb_sync(chat_id, bot_un)
        dm_delivered, sent_mid, err_detail, ra = await blast_joinreq_dm_fast(
            bot,
            chat_id=target_dm_id,
            text=dm_text,
            reply_markup=dm_kb,
        )
        if not dm_delivered and ra > 0:
            await asyncio.sleep(min(3.5, ra + 0.1))
            dm_delivered, sent_mid, err_detail, _ = await blast_joinreq_dm_fast(
                bot,
                chat_id=target_dm_id,
                text=dm_text,
                reply_markup=dm_kb,
            )
        elif not dm_delivered and int(target_dm_id) != int(user_id):
            dm_delivered, sent_mid, err_detail, _ = await blast_joinreq_dm_fast(
                bot,
                chat_id=user_id,
                text=dm_text,
                reply_markup=dm_kb,
            )
        if dm_delivered and sent_mid:
            _PENDING_VERIFY_MSG[(chat_id, user_id)] = int(sent_mid)
        dm_ms = max(1, int((time.perf_counter() - _t0) * 1000))
        return {
            "delivered": bool(dm_delivered),
            "message_id": sent_mid,
            "err_detail": str(err_detail or ""),
            "dm_ms": dm_ms,
            "req_age_ms": req_age_ms,
            "fire_path": "webhook_direct",
        }
    except Exception as exc:
        dm_ms = max(1, int((time.perf_counter() - _t0) * 1000))
        return {
            "delivered": False,
            "message_id": None,
            "err_detail": f"{type(exc).__name__}: {exc}"[:180],
            "dm_ms": dm_ms,
            "req_age_ms": req_age_ms,
            "fire_path": "webhook_direct",
        }


def fire_webhook_direct_joinreq_dm(jr_raw: Dict[str, Any], bot: Any) -> bool:
    """0ms RAM check + immediate parallel sendMessage launch directly from aiohttp webhook."""
    try:
        chat_d = jr_raw.get("chat") or {}
        from_d = jr_raw.get("from") or {}
        if not isinstance(chat_d, dict) or not isinstance(from_d, dict):
            return False
        if from_d.get("is_bot"):
            return False

        cfg = get_joinreq_cfg()
        if not cfg.get("enabled", True):
            return False

        chat_id = int(chat_d.get("id") or 0)
        user_id = int(from_d.get("id") or 0)
        if not chat_id or not user_id:
            return False
        if chat_id in (cfg.get("disabled_groups") or []):
            return False

        now_m = time.monotonic()
        jcap_ent = _TURBO_JCAP_CACHE.get(chat_id)
        if jcap_ent is not None:
            cap_on, auto_app_on = bool(jcap_ent[0]), bool(jcap_ent[1])
            if (now_m - float(jcap_ent[2])) > 45.0:
                asyncio.create_task(_refresh_jcap_cache_bg(chat_id))
            if cap_on or auto_app_on:
                return False
        else:
            _TURBO_JCAP_CACHE[chat_id] = (False, False, now_m)
            asyncio.create_task(_refresh_jcap_cache_bg(chat_id))

        dkey = (chat_id, user_id)
        if now_m - _DIRECT_FIRE_DEDUP.get(dkey, 0.0) < 20.0:
            return False
        _DIRECT_FIRE_DEDUP[dkey] = now_m
        if len(_DIRECT_FIRE_DEDUP) > 1000:
            cutoff = now_m - 60.0
            for k in [k for k, v in _DIRECT_FIRE_DEDUP.items() if v < cutoff]:
                _DIRECT_FIRE_DEDUP.pop(k, None)
        if len(_DIRECT_FIRE_TASKS) > 500:
            cutoff = now_m - 60.0
            for k in [k for k, (ts, _) in _DIRECT_FIRE_TASKS.items() if ts < cutoff]:
                _DIRECT_FIRE_TASKS.pop(k, None)

        target_dm_id = int(jr_raw.get("user_chat_id") or user_id)
        chat_title = str(chat_d.get("title") or f"Group {chat_id}")
        first_name = str(from_d.get("first_name") or "Friend")
        bot_un = str(_TURBO_BOT_USERNAME or getattr(bot, "username", "") or "").strip().lstrip("@")
        req_date = int(jr_raw.get("date") or 0)
        req_age_ms = max(0, int((time.time() - req_date) * 1000)) if req_date > 0 else None

        task = asyncio.create_task(
            _direct_fire_dm_worker(
                bot=bot,
                chat_id=chat_id,
                user_id=user_id,
                target_dm_id=target_dm_id,
                first_name=first_name,
                chat_title=chat_title,
                bot_un=bot_un,
                req_age_ms=req_age_ms,
            )
        )
        _DIRECT_FIRE_TASKS[dkey] = (now_m, task)
        return True
    except Exception as exc:
        logger.debug("Direct-Fire webhook hook skipped: %s", exc)
        return False


# ==============================================================================
# CORE HANDLERS: CHAT JOIN REQUEST (NO TAP!) + APPROVAL FOLLOW-UP + DEEP LINK
# ==============================================================================
async def on_global_chat_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Fires for EVERY group & channel where ELISHA receives a ChatJoinRequest."""
    req = update.chat_join_request
    if not req or not req.from_user or req.from_user.is_bot:
        return

    cfg = get_joinreq_cfg()
    if not cfg.get("enabled", True):
        return

    chat = req.chat
    user = req.from_user
    chat_id = int(chat.id)
    user_id = int(user.id)
    if chat_id in (cfg.get("disabled_groups") or []):
        return

    now_m = time.monotonic()
    dkey = (chat_id, user_id)
    if now_m - _JOINREQ_DEDUP.get(dkey, 0.0) < 20.0:
        return
    _JOINREQ_DEDUP[dkey] = now_m
    if len(_JOINREQ_DEDUP) > 1000:
        cutoff = now_m - 60.0
        for k in [k for k, v in _JOINREQ_DEDUP.items() if v < cutoff]:
            _JOINREQ_DEDUP.pop(k, None)

    target_dm_id = int(getattr(req, "user_chat_id", None) or user_id)
    chat_title = str(getattr(chat, "title", None) or f"Group {chat_id}")
    first_name = str(user.first_name or "Friend")
    last_name = str(user.last_name or "")
    full_name = " ".join(p for p in (first_name, last_name) if p).strip()
    username = str(user.username or "")

    async def _finalize_post_dm(
        *,
        dm_delivered: bool,
        poster_sent: bool,
        err_detail: str,
        dm_ms: Optional[int],
        req_age_ms: Optional[int],
        fire_path: str,
    ) -> None:
        status = "delivered" if dm_delivered else "failed"
        ecat = classify_autodm_error(status, err_detail)
        with contextlib.suppress(Exception):
            await asyncio.to_thread(
                _log_joinreq_sync,
                chat_id=chat_id,
                chat_title=chat_title,
                user_id=user_id,
                user_chat_id=target_dm_id,
                username=username,
                full_name=full_name,
                first_name=first_name,
                status=status,
                poster_sent=poster_sent,
                error_detail=err_detail,
                dm_ms=dm_ms,
                req_age_ms=req_age_ms,
                error_cat=ecat,
                fire_path=fire_path,
            )
        if dm_delivered:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(
                    _sync_user_to_dm_and_revive_sync,
                    user_id=user_id,
                    username=username,
                    first_name=first_name,
                    last_name=last_name,
                )
        if cfg.get("notify_owner", False):
            try:
                from app.services.guard_multi_approver import get_all_guard_recipient_ids as _jr_all_recips
                _notify_targets = await asyncio.to_thread(_jr_all_recips)
            except Exception:
                _notify_targets = _get_owner_ids()
            try:
                from app.services.joinreq_intel_pro import send_advanced_joinreq_card
                await send_advanced_joinreq_card(
                    bot=context.bot,
                    req=req,
                    chat_id=chat_id,
                    chat_title=chat_title,
                    user_id=user_id,
                    full_name=full_name,
                    username=username,
                    dm_delivered=dm_delivered,
                    poster_sent=poster_sent,
                    err_detail=err_detail,
                    notify_targets=_notify_targets,
                    dm_ms=dm_ms,
                    req_age_ms=req_age_ms,
                    fire_path=fire_path,
                )
            except Exception as _jri_exc:
                logger.warning("Advanced joinreq card fallback: %s", _jri_exc)
                uname_s = f"@{username}" if username else f"<code>{user_id}</code>"
                reason_line = (
                    f"\n⚠️ <b>Reason:</b> <code>{html.escape(err_detail[:110])}</code>"
                    if (not dm_delivered and err_detail)
                    else ""
                )
                note = (
                    f"👋 <b>New Join Request Auto-DM</b>\n"
                    f"🏘 <b>Chat:</b> {html.escape(chat_title)}\n"
                    f"👤 <b>Member:</b> {html.escape(full_name)} ({uname_s})\n"
                    f"📨 <b>DM Status:</b> {'✅ Sent' if dm_delivered else '❌ Failed'}"
                    f"{' + 🖼️ Countdown Poster' if poster_sent else ''}"
                    f"{reason_line}"
                )
                for oid in _notify_targets:
                    with contextlib.suppress(Exception):
                        await context.bot.send_message(chat_id=oid, text=note, parse_mode="HTML")

    # 0. EDGE-BLASTER HANDOFF (v109): render_start.py already fired DM at front door — zero duplicate DM!
    edge_ent = _EDGE_FIRE_RESULTS.pop(dkey, None)
    if edge_ent is not None and (now_m - float(edge_ent[0])) < 60.0:
        edge_res = edge_ent[1]
        _emid = edge_res.get("message_id")
        if edge_res.get("delivered") and _emid:
            _PENDING_VERIFY_MSG[(chat_id, user_id)] = int(_emid)
        asyncio.create_task(
            _finalize_post_dm(
                dm_delivered=bool(edge_res.get("delivered")),
                poster_sent=False,
                err_detail=str(edge_res.get("err_detail") or ""),
                dm_ms=edge_res.get("dm_ms"),
                req_age_ms=edge_res.get("req_age_ms"),
                fire_path=str(edge_res.get("fire_path") or "edge_render"),
            )
        )
        return

    # FAST-PATH HANDOFF: If Webhook Direct-Fire already launched sendMessage, do ZERO blocking here!
    direct_ent = _DIRECT_FIRE_TASKS.pop(dkey, None)
    if direct_ent is not None and (now_m - float(direct_ent[0])) < 35.0:
        direct_task = direct_ent[1]

        async def _handoff_bg() -> None:
            res = await direct_task
            await _finalize_post_dm(
                dm_delivered=bool(res.get("delivered")),
                poster_sent=False,
                err_detail=str(res.get("err_detail") or ""),
                dm_ms=res.get("dm_ms"),
                req_age_ms=res.get("req_age_ms"),
                fire_path=str(res.get("fire_path") or "webhook_direct"),
            )

        asyncio.create_task(_handoff_bg())
        return

    # Fallback / Polling / Captcha-check path
    _jcap_ent = _TURBO_JCAP_CACHE.get(chat_id)
    if _jcap_ent is not None:
        cap_on, auto_app_on = bool(_jcap_ent[0]), bool(_jcap_ent[1])
        if (now_m - float(_jcap_ent[2])) > 45.0:
            asyncio.create_task(_refresh_jcap_cache_bg(chat_id))
    else:
        cap_on, auto_app_on = False, False
        _TURBO_JCAP_CACHE[chat_id] = (False, False, now_m)
        asyncio.create_task(_refresh_jcap_cache_bg(chat_id))

    if cap_on:
        asyncio.create_task(
            asyncio.to_thread(
                _sync_user_to_dm_and_revive_sync,
                user_id=user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )
        )
        return

    bot_un = str(getattr(context.bot, "username", "") or "").strip().lstrip("@") or await _get_bot_username(context.bot)
    dm_kb = _build_verify_kb_sync(chat_id, bot_un)

    dm_delivered = False
    err_detail = ""
    dm_ms: Optional[int] = None
    _req_dt = getattr(req, "date", None)
    req_age_ms: Optional[int] = (
        max(0, int((time.time() - _req_dt.timestamp()) * 1000))
        if _req_dt is not None and hasattr(_req_dt, "timestamp")
        else None
    )

    if not auto_app_on:
        from app.services.joinreq_intel_pro import blast_joinreq_dm_fast
        _dm_text = _build_join_request_dm_text(first_name, chat_title)
        _t_dm0 = time.perf_counter()
        dm_delivered, _sent_mid, err_detail, _ra = await blast_joinreq_dm_fast(
            context.bot,
            chat_id=target_dm_id,
            text=_dm_text,
            reply_markup=dm_kb,
        )
        if not dm_delivered and _ra > 0:
            await asyncio.sleep(min(3.5, _ra + 0.1))
            dm_delivered, _sent_mid, err_detail, _ = await blast_joinreq_dm_fast(
                context.bot,
                chat_id=target_dm_id,
                text=_dm_text,
                reply_markup=dm_kb,
            )
        elif not dm_delivered and int(target_dm_id) != int(user_id):
            dm_delivered, _sent_mid, err_detail, _ = await blast_joinreq_dm_fast(
                context.bot,
                chat_id=user_id,
                text=_dm_text,
                reply_markup=dm_kb,
            )
        if dm_delivered and _sent_mid:
            _PENDING_VERIFY_MSG[(chat_id, user_id)] = int(_sent_mid)
        dm_ms = max(1, int((time.perf_counter() - _t_dm0) * 1000))
    else:
        dm_delivered = True

    asyncio.create_task(
        _finalize_post_dm(
            dm_delivered=dm_delivered,
            poster_sent=False,
            err_detail=err_detail,
            dm_ms=dm_ms,
            req_age_ms=req_age_ms,
            fire_path="ptb",
        )
    )


async def on_member_approved_followup_dm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """When approved manually or via any admin/bot, send a classy welcome DM with an Open Group button."""
    cm = update.chat_member
    if not cm or not cm.chat or not cm.new_chat_member or not cm.new_chat_member.user:
        return
    old_st = str(getattr(cm.old_chat_member, "status", "") or "").lower()
    new_st = str(getattr(cm.new_chat_member, "status", "") or "").lower()
    if old_st not in ("left", "kicked", "banned") or new_st not in ("member", "restricted", "administrator"):
        return

    cfg = get_joinreq_cfg()
    if not cfg.get("enabled", True) or not cfg.get("send_approved_note", True):
        return

    chat = cm.chat
    user = cm.new_chat_member.user
    if user.is_bot:
        return

    chat_id = int(chat.id)
    user_id = int(user.id)
    if chat_id in (cfg.get("disabled_groups") or []):
        return

    # 30s dedup guard so duplicate Telegram chat_member updates never send 2 DMs
    now_m = time.monotonic()
    dkey = (chat_id, user_id)
    if now_m - _APPROVED_WELCOME_DEDUP.get(dkey, 0.0) < 30.0:
        return

    pending = await asyncio.to_thread(_pop_pending_joinreq_sync, chat_id, user_id)
    via_jr = bool(getattr(cm, "via_join_request", False))
    if not pending and not via_jr:
        return

    _APPROVED_WELCOME_DEDUP[dkey] = now_m
    if len(_APPROVED_WELCOME_DEDUP) > 1000:
        cutoff = now_m - 120.0
        for k in [k for k, v in _APPROVED_WELCOME_DEDUP.items() if v < cutoff]:
            _APPROVED_WELCOME_DEDUP.pop(k, None)

    target_dm_id = int(pending["user_chat_id"]) if pending and pending.get("user_chat_id") else user_id
    is_channel = str(getattr(chat, "type", "") or "").lower() == "channel"
    open_url = await _resolve_group_open_url(context.bot, chat, getattr(cm, "invite_link", None))

    btn_label = "📢 Open Channel" if is_channel else "✨ Open Group"
    kb = (
        InlineKeyboardMarkup([[InlineKeyboardButton(btn_label, url=open_url)]])
        if open_url
        else None
    )

    chat_title = str(
        getattr(chat, "title", None)
        or (pending.get("chat_title") if pending else None)
        or ("the channel" if is_channel else "the group")
    )
    first_name = str(user.first_name or (pending.get("first_name") if pending else None) or "Friend")

    try:
        try:
            from app.services.easy_buttons_pro import merge_easy_buttons
            kb = merge_easy_buttons("joinreq_approved_dm", chat_id=int(getattr(chat, "id", 0) or 0), base_markup=kb, is_group=False)
        except Exception:
            pass
        await context.bot.send_message(
            chat_id=target_dm_id,
            text=_build_approved_welcome_dm_text(first_name, chat_title, is_channel=is_channel),
            parse_mode="HTML",
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        if pending and pending.get("log_id"):
            await asyncio.to_thread(_mark_approved_note_sent_sync, int(pending["log_id"]))
    except Exception:
        pass


async def on_cd_dm_start_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles `/start cd_dm...` deep-link button so members permanently unlock Daily Countdown DMs."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or getattr(msg.chat, "type", "") != "private":
        return
    args = context.args or []
    if not args or not str(args[0]).startswith("cd_dm"):
        return

    await asyncio.to_thread(
        _sync_user_to_dm_and_revive_sync,
        user_id=int(user.id),
        username=str(user.username or ""),
        first_name=str(user.first_name or ""),
        last_name=str(user.last_name or ""),
    )

    # Extract optional chat_id suffix
    raw_arg = str(args[0])
    target_cid = 0
    if raw_arg.startswith("cd_dm_") and raw_arg[6:].isdigit():
        target_cid = -int(raw_arg[6:])

    p_bytes, p_cap, p_fid = await _get_daily_poster_for_chat(target_cid, "SCHOLAR'S KINGDOM")
    await msg.reply_text(
        f"✅ <b>Daily Exam Countdown DM Activated, {html.escape(user.first_name or 'Friend')}!</b>\n\n"
        "You will now receive your HD Exam Countdown Poster and daily study motivation directly in your DM every morning! ✨",
        parse_mode="HTML",
    )
    if p_fid or p_bytes:
        with contextlib.suppress(Exception):
            photo_arg: Any = p_fid or InputFile(io.BytesIO(p_bytes), filename="daily_countdown.png")
            await context.bot.send_photo(
                chat_id=int(user.id),
                photo=photo_arg,
                caption=(p_cap or "")[:1024],
                parse_mode="HTML",
            )
    raise ApplicationHandlerStop


# ==============================================================================
# OWNER CONTROL PANEL (`/joinreqdm` + `jr_dm:*` CALLBACKS) + CSV EXPORT
# ==============================================================================
def get_joinreq_stats_sync() -> Dict[str, Any]:
    con = _db_connect()
    try:
        agg = con.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(CASE WHEN status='delivered' THEN 1 ELSE 0 END), 0) AS delivered,
                   COALESCE(SUM(poster_sent), 0) AS posters,
                   COALESCE(SUM(approved_note_sent), 0) AS approved_notes,
                   COUNT(DISTINCT chat_id) AS groups_cnt
            FROM join_request_dm_logs
            """
        ).fetchone()
        today_iso = datetime.now(IST).date().isoformat()
        td = con.execute(
            "SELECT COUNT(*) FROM join_request_dm_logs WHERE requested_date_ist = ? AND status = 'delivered'",
            (today_iso,),
        ).fetchone()[0]
        return {
            "total": int(agg["total"] or 0),
            "delivered": int(agg["delivered"] or 0),
            "posters": int(agg["posters"] or 0),
            "approved_notes": int(agg["approved_notes"] or 0),
            "groups_cnt": int(agg["groups_cnt"] or 0),
            "today_delivered": int(td or 0),
        }
    finally:
        con.close()


def build_joinreq_csv_sync() -> Tuple[bytes, str, int]:
    con = _db_connect()
    try:
        rows = con.execute("SELECT * FROM join_request_dm_logs ORDER BY id DESC").fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "Log ID", "Date (IST)", "Requested At (IST)", "Chat ID", "Group/Channel Title",
            "User ID", "Username", "Full Name", "DM Status", "Countdown Poster Sent",
            "Approved Note Sent", "Approved At (IST)", "Error Detail",
        ])
        for r in rows:
            w.writerow([
                r["id"], r["requested_date_ist"], r["requested_at_ist"], r["chat_id"], r["chat_title"],
                r["user_id"], f"@{r['username']}" if r["username"] else "", r["full_name"],
                r["status"], "YES" if r["poster_sent"] else "NO",
                "YES" if r["approved_note_sent"] else "NO", r["approved_at_ist"], r["error_detail"],
            ])
        today_s = datetime.now(IST).strftime("%Y-%m-%d")
        return buf.getvalue().encode("utf-8-sig"), f"join_request_autodm_report_{today_s}.csv", len(rows)
    finally:
        con.close()


def _build_joinreq_panel_ui(back_cb: str = "") -> Tuple[str, InlineKeyboardMarkup]:
    cfg = get_joinreq_cfg()
    st = get_joinreq_stats_sync()
    on = bool(cfg.get("enabled", True))
    ps = bool(cfg.get("send_countdown_poster", True))
    an = bool(cfg.get("send_approved_note", True))
    no = bool(cfg.get("notify_owner", False))

    txt = (
        "👋 <b>GLOBAL JOIN-REQUEST AUTO-DM ENGINE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Automatically sends an instant DM (NO /start tap required!) whenever a new member "
        "requests to join ANY group or channel where ELISHA is admin!</i>\n\n"
        f"• <b>Global Status (All Groups/Channels):</b> {'🟢 ON' if on else '🔴 OFF'}\n"
        f"• <b>Attach Today's HD Countdown Poster:</b> {'✅ ON' if ps else '⚪ OFF'}\n"
        f"• <b>Send 'You're In!' Note on Approval:</b> {'✅ ON' if an else '⚪ OFF'}\n"
        f"• <b>Owner Instant Request Alerts:</b> {'🔔 ON' if no else '🔕 OFF'}\n\n"
        f"📊 <b>All-Time Join Requests Handled:</b> <code>{st['total']:,}</code> (Today: <code>{st['today_delivered']:,}</code>)\n"
        f"✅ <b>Instant DMs Delivered:</b> <code>{st['delivered']:,}</code>  |  🖼️ <b>Posters Sent:</b> <code>{st['posters']:,}</code>\n"
        f"🎉 <b>Approval Notes Sent:</b> <code>{st['approved_notes']:,}</code>  |  🏘 <b>Active Chats:</b> <code>{st['groups_cnt']}</code>\n\n"
        "<i>Requirement: Group/Channel invite link must have 'Approve New Members' ON &amp; ELISHA must have 'Invite Users via Link' admin right.</i>"
    )
    rows: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                "🟢 Auto-DM (All Groups): ON" if on else "🔴 Auto-DM (All Groups): OFF",
                callback_data=f"jr_dm:tog:enabled:{back_cb}",
            )
        ],
        [
            InlineKeyboardButton(
                f"🖼️ Countdown Poster: {'ON' if ps else 'OFF'}",
                callback_data=f"jr_dm:tog:send_countdown_poster:{back_cb}",
            ),
            InlineKeyboardButton(
                f"🎉 Approval Note: {'ON' if an else 'OFF'}",
                callback_data=f"jr_dm:tog:send_approved_note:{back_cb}",
            ),
        ],
        [
            InlineKeyboardButton(
                f"🔔 Owner Alerts: {'ON' if no else 'OFF'}",
                callback_data=f"jr_dm:tog:notify_owner:{back_cb}",
            ),
            InlineKeyboardButton("👁 Preview DM", callback_data=f"jr_dm:preview:{back_cb}"),
        ],
        [
            InlineKeyboardButton("📥 Export Join-Req CSV", callback_data=f"jr_dm:csv:{back_cb}"),
        ],
    ]
    if back_cb:
        rows.append([InlineKeyboardButton("⬅️ Back to Countdown Studio", callback_data=back_cb.replace("|", ":"))])
    return txt, InlineKeyboardMarkup(rows)


async def joinreqdm_owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    txt, kb = await asyncio.to_thread(_build_joinreq_panel_ui, "")
    await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def on_joinreq_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    user = query.from_user
    if not _is_owner(user.id if user else None):
        await query.answer("🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button.", show_alert=True)
        return

    parts = query.data.split(":", 3)
    action = parts[1] if len(parts) > 1 else "open"

    if action == "open":
        await query.answer()
        back_cb = parts[2] if len(parts) > 2 else ""
        txt, kb = await asyncio.to_thread(_build_joinreq_panel_ui, back_cb)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "tog":
        field = parts[2] if len(parts) > 2 else "enabled"
        back_cb = parts[3] if len(parts) > 3 else ""
        if field in {"enabled", "send_countdown_poster", "send_approved_note", "notify_owner"}:
            cur = get_joinreq_cfg()
            new_v = not bool(cur.get(field, False))
            update_joinreq_cfg(**{field: new_v})
            await query.answer(f"✅ Updated: {'ON' if new_v else 'OFF'}")
        else:
            await query.answer()
        txt, kb = await asyncio.to_thread(_build_joinreq_panel_ui, back_cb)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "preview":
        await query.answer("👁 Sending Join-Request DM preview...")
        first_name = str(user.first_name or "Friend")
        bot_un = await _get_bot_username(context.bot)
        preview_kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "🛡 Complete Human Verification",
                url=f"https://t.me/{bot_un}?start=hv_p0",
            )
            if bot_un
            else InlineKeyboardButton("🛡 Complete Human Verification", callback_data="jr_verify:0")
        ]])
        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=_build_join_request_dm_text(first_name, "THE SCHOLAR'S REALM"),
            parse_mode="HTML",
            reply_markup=preview_kb,
        )
        return


    if action == "csv":
        await query.answer("📥 Exporting Join-Request Auto-DM CSV...")
        raw_b, fname, cnt = await asyncio.to_thread(build_joinreq_csv_sync)
        if cnt == 0:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text="📭 <b>No join requests recorded yet.</b>",
                parse_mode="HTML",
            )
            return
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_b), filename=fname),
            caption=f"📥 <b>Global Join-Request Auto-DM Report CSV</b>\nTotal Rows: <code>{cnt:,}</code>",
            parse_mode="HTML",
        )
        return


# ELISHA_HUMAN_VERIFY_JOINREQ_V3
_HUMAN_VERIFIED_CACHE: Dict[Tuple[int, int], float] = {}
_PENDING_VERIFY_MSG: Dict[Tuple[int, int], int] = {}


def _decode_hv_chat_id(arg: str) -> Optional[int]:
    if not arg or not arg.startswith("hv_"):
        return None
    tail = arg[3:]
    if tail.startswith("m") and tail[1:].isdigit():
        return -int(tail[1:])
    if tail.startswith("p") and tail[1:].isdigit():
        return int(tail[1:])
    if tail.lstrip("-").isdigit():
        return int(tail)
    return None


def _mark_human_verified_sync(chat_id: int, user_id: int) -> Tuple[bool, str]:
    """Record human verification in SQLite. Returns (is_first_time, chat_title)."""
    con = _db_connect()
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS join_request_human_verified (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                verified_at_ist TEXT NOT NULL,
                PRIMARY KEY (chat_id, user_id)
            )
        """)
        existing = con.execute(
            "SELECT 1 FROM join_request_human_verified WHERE chat_id = ? AND user_id = ?",
            (int(chat_id), int(user_id)),
        ).fetchone()
        row = con.execute(
            "SELECT chat_title FROM join_request_pending WHERE chat_id = ? AND user_id = ?",
            (int(chat_id), int(user_id)),
        ).fetchone()
        chat_title = str(row["chat_title"]) if (row and row["chat_title"]) else ""
        if not chat_title:
            row2 = con.execute(
                "SELECT chat_title FROM join_request_dm_logs WHERE chat_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                (int(chat_id), int(user_id)),
            ).fetchone()
            chat_title = str(row2["chat_title"]) if (row2 and row2["chat_title"]) else ""

        if existing:
            return False, chat_title

        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        con.execute(
            "INSERT OR IGNORE INTO join_request_human_verified (chat_id, user_id, verified_at_ist) VALUES (?, ?, ?)",
            (int(chat_id), int(user_id), now_s),
        )
        con.commit()
        return True, chat_title
    finally:
        con.close()


async def _send_owner_only_human_verify_ping(
    bot,
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    full_name: str,
    username: str,
) -> None:
    """Send exact Human Verification Completed card (with Approve / Decline buttons) to Owner + ALL /autodmapprove users."""
    from app.services.guard_multi_approver import send_autodm_human_verify_to_all
    await send_autodm_human_verify_to_all(
        bot,
        chat_id=int(chat_id),
        chat_title=str(chat_title or ''),
        user_id=int(user_id),
        full_name=str(full_name or 'Member'),
        username=str(username or ''),
    )


async def on_human_verify_start_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles /start hv_<chat_id> deep-link tap: permanently starts bot DM, verifies user, pings ONLY Owner DM (NO popup)."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not context.args:
        return

    arg = str(context.args[0] or "").strip()
    chat_id = _decode_hv_chat_id(arg)
    if chat_id is None:
        return

    first_name = str(user.first_name or "Friend")
    last_name = str(user.last_name or "")
    full_name = " ".join(p for p in (first_name, last_name) if p).strip() or "Member"
    username = str(user.username or "").strip()

    # Permanently sync user into DM list so scheduled daily countdowns work when enabled in settings
    if "_sync_user_to_dm_and_revive_sync" in globals():
        with contextlib.suppress(Exception):
            await asyncio.to_thread(
                globals()["_sync_user_to_dm_and_revive_sync"],
                user_id=int(user.id),
                username=username,
                first_name=first_name,
                last_name=last_name,
            )

    # Preview mode (chat_id == 0)
    if chat_id == 0:
        await msg.reply_text(
            _build_join_request_verified_dm_text(first_name, "THE SCHOLAR'S REALM")
            + "\n\n<i>(Preview Mode — bot is started and only Owner DM would be pinged here.)</i>",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    is_first, chat_title = await asyncio.to_thread(_mark_human_verified_sync, chat_id, int(user.id))
    if not chat_title:
        with contextlib.suppress(Exception):
            ch_obj = await context.bot.get_chat(chat_id)
            chat_title = str(getattr(ch_obj, "title", None) or "")
    if not chat_title:
        chat_title = "our community"

    # Remove verification button from original join-request DM if tracked
    old_mid = _PENDING_VERIFY_MSG.pop((chat_id, int(user.id)), None)
    if old_mid:
        with contextlib.suppress(Exception):
            await context.bot.edit_message_reply_markup(
                chat_id=msg.chat_id,
                message_id=old_mid,
                reply_markup=None,
            )

    if not is_first:
        await msg.reply_text(
            f"✅ <b>You're already verified, {html.escape(first_name)}!</b>\n\n"
            f"The owner has already been notified about your request to join <b>{html.escape(chat_title)}</b>. "
            "You'll be added automatically as soon as you're approved! ✨",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    _HUMAN_VERIFIED_CACHE[(chat_id, int(user.id))] = time.monotonic()

    await msg.reply_text(
        _build_join_request_verified_dm_text(first_name, chat_title),
        parse_mode="HTML",
    )

    await _send_owner_only_human_verify_ping(
        context.bot,
        chat_id=chat_id,
        chat_title=chat_title,
        user_id=int(user.id),
        full_name=full_name,
        username=username,
    )
    raise ApplicationHandlerStop


async def on_joinreq_human_verify_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Silent fallback for any older callback-based verification buttons (NO popup alert)."""
    query = update.callback_query
    if not query or not query.data:
        return
    user = query.from_user
    if not user:
        return

    with contextlib.suppress(Exception):
        await query.answer()

    payload = query.data.split(":", 1)[1] if ":" in query.data else ""
    if payload == "done":
        with contextlib.suppress(Exception):
            await query.edit_message_reply_markup(reply_markup=None)
        return

    try:
        chat_id = int(payload)
    except Exception:
        return

    first_name = str(user.first_name or "Friend")
    last_name = str(user.last_name or "")
    full_name = " ".join(p for p in (first_name, last_name) if p).strip() or "Member"
    username = str(user.username or "").strip()

    if chat_id == 0:
        with contextlib.suppress(Exception):
            await query.edit_message_text(
                _build_join_request_verified_dm_text(first_name, "THE SCHOLAR'S REALM"),
                parse_mode="HTML",
                reply_markup=None,
            )
        return

    is_first, chat_title = await asyncio.to_thread(_mark_human_verified_sync, chat_id, int(user.id))
    if not chat_title:
        with contextlib.suppress(Exception):
            ch_obj = await context.bot.get_chat(chat_id)
            chat_title = str(getattr(ch_obj, "title", None) or "")
    if not chat_title:
        chat_title = "our community"

    with contextlib.suppress(Exception):
        await query.edit_message_text(
            _build_join_request_verified_dm_text(first_name, chat_title),
            parse_mode="HTML",
            reply_markup=None,
        )

    if is_first:
        _HUMAN_VERIFIED_CACHE[(chat_id, int(user.id))] = time.monotonic()
        await _send_owner_only_human_verify_ping(
            context.bot,
            chat_id=chat_id,
            chat_title=chat_title,
            user_id=int(user.id),
            full_name=full_name,
            username=username,
        )


async def on_joinreq_admin_action_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """1-tap Approve / Decline for Owner & all /autodmapprove users with live cross-DM sync."""
    from app.services.guard_multi_approver import handle_autodm_admin_action
    await handle_autodm_admin_action(update, context)



# ==============================================================================
# /autodmstats — LIVE 24H / 48H / 7D / ALL-TIME PERFORMANCE & RACE ANALYTICS
# ==============================================================================
def _is_stats_authorized(user_id: Optional[int]) -> bool:
    if not user_id:
        return False
    uid = int(user_id)
    if _is_owner(uid):
        return True
    try:
        from app.services.guard_multi_approver import get_all_guard_recipient_ids
        return uid in {int(x) for x in get_all_guard_recipient_ids()}
    except Exception:
        return False


def _parse_ist_ts(ts_str: str) -> float:
    try:
        dt = datetime.strptime(str(ts_str or "").strip(), "%Y-%m-%d %H:%M:%S")
        return dt.replace(tzinfo=IST).timestamp()
    except Exception:
        return 0.0


def _compute_autodm_stats_sync(window_hours: int = 24, chat_id: Optional[int] = None) -> Dict[str, Any]:
    con = _db_connect()
    try:
        now_ts = time.time()
        cutoff = (now_ts - window_hours * 3600.0) if window_hours > 0 else 0.0
        if chat_id is not None:
            rows = con.execute(
                """
                SELECT chat_id, chat_title, status, error_detail, requested_at_ist,
                       created_ts, dm_ms, req_age_ms, error_cat, fire_path
                FROM join_request_dm_logs
                WHERE chat_id = ?
                ORDER BY id DESC
                LIMIT 10000
                """,
                (int(chat_id),),
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT chat_id, chat_title, status, error_detail, requested_at_ist,
                       created_ts, dm_ms, req_age_ms, error_cat, fire_path
                FROM join_request_dm_logs
                ORDER BY id DESC
                LIMIT 15000
                """
            ).fetchall()

        buckets: Dict[str, Dict[str, Any]] = {
            k: {"count": 0, "api_ms": [], "e2e_ms": []}
            for k in ("delivered", "refused", "blocked", "flood", "other")
        }
        groups: Dict[int, Dict[str, Any]] = {}
        recv_lags: List[int] = []
        edge_cnt = 0
        direct_cnt = 0
        ptb_cnt = 0
        total = 0
        target_title = ""

        for r in rows:
            cts = float(r["created_ts"] or 0.0)
            if cts <= 0.0:
                cts = _parse_ist_ts(str(r["requested_at_ist"] or ""))
            if cutoff > 0.0 and cts > 0.0 and cts < cutoff:
                continue
            if cutoff > 0.0 and cts <= 0.0:
                continue

            total += 1
            cid = int(r["chat_id"])
            ctitle = str(r["chat_title"] or f"Chat {cid}")
            if chat_id is not None and not target_title:
                target_title = ctitle

            ecat = str(r["error_cat"] or "").strip().lower()
            if ecat not in buckets:
                ecat = classify_autodm_error(str(r["status"] or ""), str(r["error_detail"] or ""))
            b = buckets[ecat]
            b["count"] += 1

            dm_ms = int(r["dm_ms"] or 0)
            age_ms = int(r["req_age_ms"]) if r["req_age_ms"] is not None else -1
            if dm_ms > 0:
                b["api_ms"].append(dm_ms)
                if age_ms >= 0:
                    b["e2e_ms"].append(age_ms + dm_ms)
            if age_ms >= 0:
                recv_lags.append(age_ms)

            fp = str(r["fire_path"] or "ptb")
            if fp in ("edge_render", "edge_inline", "edge_inline_probe"):
                edge_cnt += 1
            elif fp == "webhook_direct":
                direct_cnt += 1
            else:
                ptb_cnt += 1

            g = groups.setdefault(cid, {"title": ctitle, "total": 0, "del": 0, "ref": 0, "blk": 0})
            g["total"] += 1
            if ecat == "delivered":
                g["del"] += 1
            elif ecat == "refused":
                g["ref"] += 1
            elif ecat == "blocked":
                g["blk"] += 1

        top_groups = sorted(groups.values(), key=lambda x: x["total"], reverse=True)[:5]
        return {
            "window_hours": window_hours,
            "chat_id": chat_id,
            "chat_title": target_title,
            "total": total,
            "buckets": buckets,
            "recv_lags": recv_lags,
            "edge_cnt": edge_cnt,
            "direct_cnt": direct_cnt,
            "ptb_cnt": ptb_cnt,
            "top_groups": top_groups,
        }
    finally:
        con.close()


def _fmt_speed_pair(e2e_list: List[int], api_list: List[int]) -> str:
    if e2e_list:
        avg_s = (sum(e2e_list) / len(e2e_list)) / 1000.0
        max_s = max(e2e_list) / 1000.0
        api_avg = int(sum(api_list) / len(api_list)) if api_list else 0
        return f" (avg <code>{avg_s:.2f}s</code>, max <code>{max_s:.2f}s</code> · API <code>{api_avg}ms</code>)"
    if api_list:
        avg_s = (sum(api_list) / len(api_list)) / 1000.0
        max_s = max(api_list) / 1000.0
        return f" (API avg <code>{avg_s:.2f}s</code>, max <code>{max_s:.2f}s</code>)"
    return ""


def _build_autodmstats_ui(window_hours: int = 24, chat_id: Optional[int] = None) -> Tuple[str, InlineKeyboardMarkup]:
    st = _compute_autodm_stats_sync(window_hours=window_hours, chat_id=chat_id)
    total = int(st["total"])
    bk = st["buckets"]

    def _pct(n: int) -> str:
        return f"{(n / total * 100.0):.1f}%" if total > 0 else "0.0%"

    w_label = f"Last {window_hours}h" if window_hours > 0 else "All-Time"
    scope = (
        f"{html.escape(st['chat_title'] or str(chat_id))} (<code>{chat_id}</code>)"
        if chat_id is not None
        else "All Active Groups"
    )

    d_n = bk["delivered"]["count"]
    r_n = bk["refused"]["count"]
    b_n = bk["blocked"]["count"]
    f_n = bk["flood"]["count"]
    o_n = bk["other"]["count"]

    q1_lines = [
        f"📊 <b>Total Logged / Seen:</b> <code>{total:,}</code>",
        f"✅ <b>DM Delivered:</b> <code>{d_n:,}</code> ({_pct(d_n)}){_fmt_speed_pair(bk['delivered']['e2e_ms'], bk['delivered']['api_ms'])}",
        f"⚔️ <b>Refused / Other Bot:</b> <code>{r_n:,}</code> ({_pct(r_n)}){_fmt_speed_pair(bk['refused']['e2e_ms'], bk['refused']['api_ms'])}",
        f"🚫 <b>Blocked by User:</b> <code>{b_n:,}</code> ({_pct(b_n)}){_fmt_speed_pair(bk['blocked']['e2e_ms'], bk['blocked']['api_ms'])}",
    ]
    if f_n:
        q1_lines.append(f"⏳ <b>FloodWait (429):</b> <code>{f_n:,}</code> ({_pct(f_n)})")
    if o_n:
        q1_lines.append(f"⚠️ <b>Other Errors:</b> <code>{o_n:,}</code> ({_pct(o_n)})")

    wh_mode = "UNKNOWN"
    wh_edge_live = 0
    wh_direct_live = 0
    try:
        from app.services.webhook_engine_pro import _STATE as _WH_STATE
        wh_mode = str(_WH_STATE.get("mode") or "unknown").upper()
        wh_edge_live = int(_WH_STATE.get("edge_blasted_joinreqs", 0))
        wh_direct_live = int(_WH_STATE.get("direct_fired_joinreqs", 0))
    except Exception:
        pass

    recv_lags = st["recv_lags"]
    lag_str = (
        f"avg <code>{(sum(recv_lags) / len(recv_lags)) / 1000.0:.2f}s</code>, max <code>{max(recv_lags) / 1000.0:.2f}s</code>"
        if recv_lags
        else "<i>waiting for new v109 events</i>"
    )
    q2_lines = [
        f"🚀 <b>Engine Mode:</b> <code>{html.escape(wh_mode)}</code>",
        f"⚡ <b>Fire Path ({w_label}):</b> Edge <code>{st.get('edge_cnt', 0):,}</code> · Direct <code>{st['direct_cnt']:,}</code> · PTB <code>{st['ptb_cnt']:,}</code> (live: E<code>{wh_edge_live}</code>/D<code>{wh_direct_live}</code>)",
        f"📡 <b>TG Recv Lag:</b> {lag_str}",
    ]

    blocks = [
        f"⚡ <b>ELISHA · AUTO-DM RACE STATS ({w_label})</b>\n🏘 <b>Scope:</b> {scope}",
        "<blockquote>" + "\n".join(q1_lines) + "</blockquote>",
        "<blockquote>" + "\n".join(q2_lines) + "</blockquote>",
    ]

    if chat_id is None and st["top_groups"]:
        g_lines = ["<b>TOP GROUPS</b>"]
        for g in st["top_groups"]:
            gpct = (g["del"] / g["total"] * 100.0) if g["total"] else 0.0
            g_lines.append(
                f"• <b>{html.escape(g['title'][:28])}</b> — "
                f"<code>{g['del']}/{g['total']}</code> ({gpct:.0f}%) · Ref <code>{g['ref']}</code> · Blk <code>{g['blk']}</code>"
            )
        blocks.append("<blockquote>" + "\n".join(g_lines) + "</blockquote>")

    now_s = datetime.now(IST).strftime("%d %b · %I:%M %p IST")
    blocks.append(f"<i>Updated {now_s}</i>")

    cid_tok = str(chat_id) if chat_id is not None else "all"
    btn_row = []
    for hrs, lbl in ((24, "24h"), (48, "48h"), (168, "7d"), (0, "All")):
        mark = "• " if hrs == window_hours else ""
        btn_row.append(InlineKeyboardButton(f"{mark}{lbl}", callback_data=f"jrs:{hrs}:{cid_tok}"))
    kb = InlineKeyboardMarkup([
        btn_row,
        [InlineKeyboardButton("🔄 Refresh", callback_data=f"jrs:{window_hours}:{cid_tok}")],
    ])
    return "\n\n".join(blocks), kb


async def autodmstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not _is_stats_authorized(user.id):
        return

    window_hours = 24
    target_cid: Optional[int] = None
    if chat and getattr(chat, "type", "") in ("group", "supergroup"):
        target_cid = int(chat.id)

    for arg in (context.args or []):
        a = str(arg).strip().lower()
        if a in ("all", "total", "alltime"):
            window_hours = 0
        elif a == "global":
            target_cid = None
        elif a.endswith("h") and a[:-1].isdigit():
            window_hours = max(1, int(a[:-1]))
        elif a.endswith("d") and a[:-1].isdigit():
            window_hours = max(1, int(a[:-1])) * 24
        elif a.lstrip("-").isdigit():
            val = int(a)
            if abs(val) > 100000:
                target_cid = val
            else:
                window_hours = max(1, val)

    txt, kb = await asyncio.to_thread(_build_autodmstats_ui, window_hours, target_cid)
    await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    raise ApplicationHandlerStop


async def on_autodmstats_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data or not q.data.startswith("jrs:"):
        return
    if not _is_stats_authorized(user.id):
        await q.answer("🔒 Authorized admins only.", show_alert=True)
        return
    parts = q.data.split(":")
    hrs = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 24
    cid_tok = parts[2] if len(parts) > 2 else "all"
    target_cid = int(cid_tok) if cid_tok != "all" and cid_tok.lstrip("-").isdigit() else None
    await q.answer("⚡ Updated")
    txt, kb = await asyncio.to_thread(_build_autodmstats_ui, hrs, target_cid)
    with contextlib.suppress(BadRequest):
        await q.edit_message_text(txt, parse_mode="HTML", reply_markup=kb, disable_web_page_preview=True)
    raise ApplicationHandlerStop


def register_join_request_autodm(application: Application) -> None:
    # Runs at group=-16 (immediately after join_captcha at group=-17) across ALL groups & channels!
    _prewarm_turbo_caches()
    # ELISHA_JOINREQ_TURBO_V106_1: Top priority (group=-999) + non-blocking (block=False) to beat 2nd bots!
    # ELISHA_JOINREQ_ZERO_WAIT_V106_2: Top priority group=-999 (block=True stops internal join_captcha/guard race;
    # bot.py concurrent_updates(64) runs parallel join requests concurrently, while Owner Dossier runs in bg task!)
    application.add_handler(ChatJoinRequestHandler(on_global_chat_join_request), group=-999)
    application.add_handler(ChatMemberHandler(on_member_approved_followup_dm, ChatMemberHandler.CHAT_MEMBER), group=-16)
    from app.services.join_verify_quiz import register_join_verify_quiz
    register_join_verify_quiz(application)
    application.add_handler(CommandHandler("start", on_human_verify_start_deeplink), group=-21)
    application.add_handler(CommandHandler("start", on_cd_dm_start_deeplink), group=-20)
    application.add_handler(CommandHandler("joinreqdm", joinreqdm_owner_command), group=47)
    application.add_handler(CallbackQueryHandler(on_joinreq_panel_callback, pattern=r"^jr_dm:"), group=47)
    application.add_handler(CallbackQueryHandler(on_joinreq_human_verify_callback, pattern=r"^jr_verify:"), group=46)
    application.add_handler(CallbackQueryHandler(on_joinreq_admin_action_callback, pattern=r"^jr_adm:"), group=46)
    application.add_handler(CommandHandler("autodmstats", autodmstats_command), group=-152)
    application.add_handler(CallbackQueryHandler(on_autodmstats_callback, pattern=r"^jrs:"), group=-152)
    print("✅ ELISHA Global Join-Request Instant Auto-DM Engine v108 (Direct-Fire + /autodmstats) registered!", flush=True)

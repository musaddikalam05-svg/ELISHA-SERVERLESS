"""
ELISHA /chup — owner-only admin/member soft-mute lock with automatic duration expiry (v3).

Fixes & Upgrades:
- Supports duration in ANY position (reply or explicit target):
    /chup 5min                     (on reply)
    /chup 5min spam                (on reply, with reason)
    /chup spam 5min                (on reply, reason before duration)
    /chup @username 5min [reason]
    /chup 5min @username [reason]
    /chup NUMERIC_ID 5min [reason]
    /chup 5min NUMERIC_ID [reason]
    /chup <text_mention> 5min [reason]
    /chup 5min <text_mention> [reason]
- Ignores Telegram Forum Topic service-message phantom replies (`forum_topic_created`)
- Multi-layer `@username` & display-name resolution:
    1) Group admins (`get_chat_administrators`)
    2) Local SQLite DB (`quiz_bot.db`) & `data/scholars_dm_recipients.json`
    3) Telethon username resolver (if authorized)
    4) Bot API `get_chat(@username)` fallback
- Persistent SQLite `expires_at` + 1-second background auto-unmute watcher + same Forum Topic notice.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
from datetime import datetime, timedelta, timezone
import html
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
from typing import Optional
from zoneinfo import ZoneInfo

from telegram import Update
from telegram.error import RetryAfter, TelegramError
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.db.session import engine
from app.handlers.api_keys import OWNER_ID
from app.handlers.personal_mute import (
    _restore_saved_member,
    _restore_saved_admin,
    _remove_mute,
    GroupPersonalMute,
)

log = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
QUIZ_DB_PATH = BASE_DIR / "quiz_bot.db"
SCHOLARS_JSON_PATH = BASE_DIR / "data" / "scholars_dm_recipients.json"

_TABLE = "elisha_chup_locks"
_LOCKED: set[tuple[int, int]] = set()
_LOCKED_CHATS: set[int] = set()
_EXPIRIES: dict[tuple[int, int], datetime] = {}
_META: dict[tuple[int, int], dict[str, object]] = {}
_CACHE_READY = False
_CACHE_LOCK = asyncio.Lock()
_EXPIRING_KEYS: set[tuple[int, int]] = set()

# ELISHA_CHUP_BOT_SILENCER_V46 (MTProto real-time bot-message deletion engine)
_MTPROTO_WATCHER_TASK: asyncio.Task | None = None
_MTPROTO_APP_REF = None
_MTPROTO_NEW_HANDLER = None
_MTPROTO_EDIT_HANDLER = None
_MTPROTO_LIVE = False
_MTPROTO_LAST_ERR = ""


class _ChupTargetProxy:
    """Lightweight User/Bot proxy when target is resolved via Telethon or cache."""
    __slots__ = ("id", "first_name", "last_name", "username", "is_bot")

    def __init__(self, uid: int, first_name: str = "", last_name: str = "", username: str = "", is_bot: bool = False):
        self.id = int(uid)
        self.first_name = str(first_name or username or ("Bot" if is_bot else "User"))
        self.last_name = str(last_name or "")
        self.username = str(username or "").lstrip("@")
        self.is_bot = bool(is_bot)


def _rebuild_locked_chats() -> None:
    _LOCKED_CHATS.clear()
    for cid, _ in _LOCKED:
        _LOCKED_CHATS.add(int(cid))


def _request_chup_cloud_sync(reason: str = "chup_lock") -> None:
    """Queue zero-RAM cloud DB sync on Render (v45 compatible)."""
    try:
        import sync_state
        if hasattr(sync_state, "request_instant_sync"):
            sync_state.request_instant_sync(reason)
    except Exception:
        pass

_QUEUE: asyncio.Queue[tuple[int, int]] | None = None
_BATCH_QUEUE: asyncio.Queue[tuple[int, list[int], int]] | None = None
_COLLECTOR_TASK: asyncio.Task | None = None
_EXPIRY_TASK: asyncio.Task | None = None
_WORKERS: list[asyncio.Task] = []
_WORKER_COUNT = 20
_QUEUE_LIMIT = 20000
_BATCH_QUEUE_LIMIT = 2000

_NUMERIC_ID = re.compile(r"^\d+$")
_USERNAME_TOKEN_RE = re.compile(r"^@([A-Za-z0-9_]{1,32})$")

# Supports: 30s, 5m, 5min, 5mins, 5mint, 5minute, 5minutes, 2h, 2hr, 2hrs, 2hour, 1d, 1day, 1h30m, 1d2h30m
_COMPOUND_DURATION_RE = re.compile(
    r"^(?:(\d+)\s*(?:d|days?))?"
    r"(?:(\d+)\s*(?:h|hrs?|hours?))?"
    r"(?:(\d+)\s*(?:m|mins?|mints?|minutes?))?"
    r"(?:(\d+)\s*(?:s|secs?|seconds?))?$",
    re.IGNORECASE,
)
_UNIT_WORD_MAP = {
    "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
    "m": 60, "min": 60, "mins": 60, "mint": 60, "mints": 60, "minute": 60, "minutes": 60,
    "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
    "d": 86400, "day": 86400, "days": 86400,
}
_MAX_DURATION_SECONDS = 365 * 86400


def _parse_iso_dt(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt_obj = datetime.fromisoformat(str(raw).strip())
        if dt_obj.tzinfo is None:
            dt_obj = dt_obj.replace(tzinfo=timezone.utc)
        return dt_obj.astimezone(timezone.utc)
    except Exception:
        return None


def _parse_single_duration_token(token: str) -> Optional[int]:
    """Parse compact duration tokens like '30s', '5min', '10m', '2h', '1d', '1h30m'."""
    t = (token or "").strip().strip(",.;:")
    if not t or _NUMERIC_ID.fullmatch(t):
        return None
    m = _COMPOUND_DURATION_RE.fullmatch(t)
    if not m or not any(m.groups()):
        return None
    days = int(m.group(1) or 0)
    hours = int(m.group(2) or 0)
    mins = int(m.group(3) or 0)
    secs = int(m.group(4) or 0)
    total = days * 86400 + hours * 3600 + mins * 60 + secs
    if total <= 0:
        return None
    return min(total, _MAX_DURATION_SECONDS)


def _match_duration_span(tokens: list[str], start: int) -> tuple[Optional[int], int]:
    """Try to consume a duration starting at `start`. Returns (seconds, end_index)."""
    idx = start
    total = 0
    matched_any = False
    n = len(tokens)
    while idx < n:
        compact = _parse_single_duration_token(tokens[idx])
        if compact is not None:
            total += compact
            matched_any = True
            idx += 1
            continue
        if (
            idx + 1 < n
            and _NUMERIC_ID.fullmatch(tokens[idx])
            and tokens[idx + 1].strip(",.;:").lower() in _UNIT_WORD_MAP
        ):
            val = int(tokens[idx])
            if val > 0:
                total += val * _UNIT_WORD_MAP[tokens[idx + 1].strip(",.;:").lower()]
                matched_any = True
                idx += 2
                continue
        break
    if not matched_any or total <= 0:
        return None, start
    return min(total, _MAX_DURATION_SECONDS), idx


def _extract_duration_anywhere(tokens: list[str]) -> tuple[Optional[int], list[str]]:
    """Find and remove the first duration expression anywhere in `tokens`."""
    for i in range(len(tokens)):
        dur, end_i = _match_duration_span(tokens, i)
        if dur is not None:
            remaining = tokens[:i] + tokens[end_i:]
            return dur, remaining
    return None, list(tokens)


def _format_duration(seconds: int) -> str:
    sec = max(1, int(seconds))
    parts: list[str] = []
    for unit_sec, label in ((86400, "d"), (3600, "h"), (60, "m"), (1, "s")):
        if sec >= unit_sec:
            q, sec = divmod(sec, unit_sec)
            parts.append(f"{q}{label}")
    return " ".join(parts[:2])


def _get_real_reply(message):
    """Return reply_to_message ONLY when the user actually replied to a message.
    In Telegram Forum Topics, non-reply messages automatically carry the topic-creation
    service message as `reply_to_message` — ignore those phantom replies!
    """
    reply = getattr(message, "reply_to_message", None)
    if reply is None:
        return None
    if getattr(reply, "forum_topic_created", None) is not None:
        return None
    if getattr(reply, "general_forum_topic_hidden", None) is not None:
        return None
    if getattr(reply, "general_forum_topic_unhidden", None) is not None:
        return None
    # Extra Forum Topic safeguard: if reply ID equals thread ID and has no content, it's the topic root
    thread_id = getattr(message, "message_thread_id", None)
    if (
        thread_id is not None
        and getattr(reply, "message_id", None) == thread_id
        and getattr(reply, "text", None) is None
        and getattr(reply, "caption", None) is None
        and getattr(reply, "sticker", None) is None
        and getattr(reply, "photo", None) is None
        and getattr(reply, "video", None) is None
        and getattr(reply, "document", None) is None
        and getattr(reply, "voice", None) is None
    ):
        return None
    return reply


def _extract_text_mention_info(message) -> tuple[object | None, str]:
    """Return (User, mentioned_substring) if message contains a text_mention entity."""
    raw = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    entities = list(getattr(message, "entities", None) or []) + list(getattr(message, "caption_entities", None) or [])
    for entity in entities:
        if getattr(entity, "type", None) == "text_mention" and getattr(entity, "user", None):
            try:
                # UTF-16 safe slice
                raw_u16 = raw.encode("utf-16-le")
                s = int(entity.offset) * 2
                e = (int(entity.offset) + int(entity.length)) * 2
                sub = raw_u16[s:e].decode("utf-16-le", errors="ignore").strip()
            except Exception:
                sub = ""
            return entity.user, sub
    return None, ""


def _split_chup_args(
    args: list[str],
    has_reply: bool,
    has_text_mention: bool = False,
    text_mention_text: str = "",
) -> tuple[list[str], Optional[int], str]:
    """Return (target_tokens, duration_seconds, reason_text).

    Handles ALL natural orders cleanly:
      - Reply mode:
          /chup 5min                  -> ([], 300, "")
          /chup 5min spam             -> ([], 300, "spam")
          /chup 5 min spam            -> ([], 300, "spam")
          /chup spam 5min             -> ([], 300, "spam")
          /chup spam                  -> ([], None, "spam")
      - Explicit target mode (duration BEFORE or AFTER target!):
          /chup @user 5min spam       -> (["@user"], 300, "spam")
          /chup 5min @user spam       -> (["@user"], 300, "spam")
          /chup @user spam 5min       -> (["@user"], 300, "spam")
          /chup 123456 5min spam      -> (["123456"], 300, "spam")
          /chup 5min 123456 spam      -> (["123456"], 300, "spam")
          /chup <mention> 5min spam   -> ([], 300, "spam")   (resolved via text_mention entity)
          /chup 5min <mention> spam   -> ([], 300, "spam")   (resolved via text_mention entity)
          /chup Rahul 5min spam       -> (["Rahul"], 300, "spam")
          /chup 5min Rahul            -> (["Rahul"], 300, "")
    """
    tokens = [str(a).strip() for a in (args or []) if str(a).strip()]
    if not tokens:
        return [], None, ""

    # 1. Check if an explicit @username or numeric user ID (5+ digits) is anywhere in tokens
    #    Even if replying to someone, an explicit @username or numeric user ID overrides reply!
    explicit_idx: Optional[int] = None
    explicit_tok = ""
    for i, tok in enumerate(tokens):
        clean_t = tok.strip(",.;:")
        if _USERNAME_TOKEN_RE.fullmatch(clean_t):
            explicit_idx = i
            explicit_tok = clean_t
            break
        if _NUMERIC_ID.fullmatch(clean_t) and len(clean_t) >= 5:
            # Avoid confusing e.g. `10 min` with a Telegram user ID
            if not (i + 1 < len(tokens) and tokens[i + 1].strip(",.;:").lower() in _UNIT_WORD_MAP):
                explicit_idx = i
                explicit_tok = clean_t
                break

    if explicit_idx is not None:
        other_tokens = tokens[:explicit_idx] + tokens[explicit_idx + 1 :]
        dur, reason_tokens = _extract_duration_anywhere(other_tokens)
        return [explicit_tok], dur, " ".join(reason_tokens).strip()

    # 2. If message has a text_mention entity, target is resolved from entity.user directly!
    if has_text_mention:
        # Remove the mention's words from tokens so they don't pollute reason/duration
        rem_tokens = list(tokens)
        mention_words = [w for w in text_mention_text.split() if w]
        if mention_words:
            # Remove first contiguous match of mention_words
            mw_low = [w.casefold() for w in mention_words]
            for i in range(len(rem_tokens) - len(mw_low) + 1):
                if [w.casefold().strip(",.;:") for w in rem_tokens[i : i + len(mw_low)]] == mw_low:
                    rem_tokens = rem_tokens[:i] + rem_tokens[i + len(mw_low) :]
                    break
        dur, reason_tokens = _extract_duration_anywhere(rem_tokens)
        return [], dur, " ".join(reason_tokens).strip()

    # 3. Reply mode: ALL args are duration + optional reason!
    if has_reply:
        dur, reason_tokens = _extract_duration_anywhere(tokens)
        return [], dur, " ".join(reason_tokens).strip()

    # 4. Non-reply display-name mode (e.g. `/chup Rahul 5min spam` or `/chup 5min Rahul`):
    #    Check leading duration first (`/chup 5min Rahul`)
    lead_dur, after_lead = _match_duration_span(tokens, 0)
    if lead_dur is not None:
        rest = tokens[after_lead:]
        # If nothing after duration (`/chup 5min` without reply!), target_tokens = [] -> triggers usage hint!
        return rest, lead_dur, ""

    #    Otherwise scan for duration after display name (`/chup Rahul Sharma 5min spam`)
    for i in range(1, len(tokens)):
        dur, end_i = _match_duration_span(tokens, i)
        if dur is not None:
            return tokens[:i], dur, " ".join(tokens[end_i:]).strip()

    return tokens, None, ""


# ==============================================================================
# LOCAL DB USERNAME & NAME FALLBACK LOOKUP (WORKS EVEN IF TELETHON IS OFFLINE!)
# ==============================================================================
def _lookup_user_ids_in_local_db_sync(
    *,
    username: Optional[str] = None,
    display_name: Optional[str] = None,
) -> list[int]:
    """Search quiz_bot.db and scholars_dm_recipients.json for matching user_id(s)."""
    found: list[int] = []
    u_target = (username or "").strip().lstrip("@").casefold()
    n_target = " ".join((display_name or "").split()).casefold()

    # 1. Check scholars_dm_recipients.json
    if SCHOLARS_JSON_PATH.exists():
        try:
            data = json.loads(SCHOLARS_JSON_PATH.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict):
                for rec in data.values():
                    if not isinstance(rec, dict) or not rec.get("id"):
                        continue
                    uid = int(rec["id"])
                    if u_target and str(rec.get("username") or "").strip().lstrip("@").casefold() == u_target:
                        if uid not in found:
                            found.append(uid)
                    elif n_target:
                        full = " ".join(
                            p for p in (rec.get("first_name"), rec.get("last_name")) if p
                        ).strip().casefold()
                        first = str(rec.get("first_name") or "").strip().casefold()
                        if (full == n_target or first == n_target) and uid not in found:
                            found.append(uid)
        except Exception:
            pass

    # 2. Dynamically inspect tables in quiz_bot.db that store username / user_id
    if QUIZ_DB_PATH.exists():
        try:
            con = sqlite3.connect(str(QUIZ_DB_PATH), timeout=5)
            try:
                tables = [
                    r[0]
                    for r in con.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                ]
                for tbl in tables:
                    if not re.fullmatch(r"[A-Za-z0-9_]+", tbl):
                        continue
                    cols = [r[1].lower() for r in con.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    id_col = None
                    for cand in ("telegram_id", "user_id", "tg_id", "id"):
                        if cand in cols:
                            # Skip generic 'id' on non-user tables
                            if cand == "id" and "user" not in tbl.lower():
                                continue
                            id_col = cand
                            break
                    if not id_col:
                        continue

                    if u_target and "username" in cols:
                        rows = con.execute(
                            f'SELECT DISTINCT "{id_col}" FROM "{tbl}" '
                            f'WHERE LOWER(LTRIM(COALESCE(username, ""), "@")) = ? LIMIT 5',
                            (u_target,),
                        ).fetchall()
                        for r in rows:
                            if r[0] is not None and str(r[0]).isdigit():
                                uid = int(r[0])
                                if uid > 0 and uid not in found:
                                    found.append(uid)
                    elif n_target:
                        name_cols = [c for c in ("user_name", "full_name", "first_name", "name") if c in cols]
                        for nc in name_cols:
                            rows = con.execute(
                                f'SELECT DISTINCT "{id_col}" FROM "{tbl}" '
                                f'WHERE LOWER(TRIM(COALESCE("{nc}", ""))) = ? LIMIT 5',
                                (n_target,),
                            ).fetchall()
                            for r in rows:
                                if r[0] is not None and str(r[0]).isdigit():
                                    uid = int(r[0])
                                    if uid > 0 and uid not in found:
                                        found.append(uid)
            finally:
                con.close()
        except Exception:
            pass

    return found


async def _ensure_chup_table_and_columns(conn) -> None:
    await conn.exec_driver_sql(
        f"""
        CREATE TABLE IF NOT EXISTS {_TABLE} (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            locked_by INTEGER NOT NULL,
            locked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at TEXT,
            thread_id INTEGER,
            target_name TEXT,
            is_bot INTEGER NOT NULL DEFAULT 0,
            target_username TEXT DEFAULT '',
            locked_by_role TEXT NOT NULL DEFAULT 'bot_owner',
            PRIMARY KEY (chat_id, user_id)
        )
        """
    )
    info_res = await conn.exec_driver_sql(f"PRAGMA table_info({_TABLE})")
    cols = {str(r[1]).lower() for r in info_res.fetchall()}
    if "expires_at" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN expires_at TEXT")
    if "thread_id" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN thread_id INTEGER")
    if "target_name" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN target_name TEXT")
    if "is_bot" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN is_bot INTEGER NOT NULL DEFAULT 0")
    if "target_username" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN target_username TEXT DEFAULT ''")
    if "locked_by_role" not in cols:
        await conn.exec_driver_sql(f"ALTER TABLE {_TABLE} ADD COLUMN locked_by_role TEXT NOT NULL DEFAULT 'bot_owner'")


async def warm_chup_cache() -> None:
    """Load every lock once during startup and purge any already-expired locks."""
    global _CACHE_READY
    async with _CACHE_LOCK:
        if _CACHE_READY:
            return
        now_utc = datetime.now(timezone.utc)
        expired_keys: list[tuple[int, int]] = []
        active_rows: list[tuple[tuple[int, int], Optional[datetime], Optional[int], str]] = []

        async with engine.begin() as conn:
            await _ensure_chup_table_and_columns(conn)
            result = await conn.exec_driver_sql(
                f"SELECT chat_id, user_id, expires_at, thread_id, target_name, is_bot, target_username, locked_by, locked_by_role FROM {_TABLE}"
            )
            rows = result.fetchall()
            for row in rows:
                cid, uid = int(row[0]), int(row[1])
                exp_dt = _parse_iso_dt(row[2] if len(row) > 2 else None)
                tid = int(row[3]) if (len(row) > 3 and row[3] is not None) else None
                tname = str(row[4] or "") if len(row) > 4 else ""
                tbot = bool(row[5]) if len(row) > 5 and row[5] is not None else False
                tuname = str(row[6] or "") if len(row) > 6 else ""
                lby = int(row[7]) if (len(row) > 7 and row[7] is not None) else int(OWNER_ID)
                lrole = _normalize_chup_role(row[8] if len(row) > 8 else None, lby)
                if exp_dt is not None and exp_dt <= now_utc:
                    expired_keys.append((cid, uid))
                else:
                    active_rows.append(((cid, uid), exp_dt, tid, tname, tbot, tuname, lby, lrole))

            for cid, uid in expired_keys:
                await conn.exec_driver_sql(
                    f"DELETE FROM {_TABLE} WHERE chat_id = ? AND user_id = ?",
                    (cid, uid),
                )

        _LOCKED.clear()
        _EXPIRIES.clear()
        _META.clear()
        for key, exp_dt, tid, tname, tbot, tuname, lby, lrole in active_rows:
            _LOCKED.add(key)
            if exp_dt is not None:
                _EXPIRIES[key] = exp_dt
            _META[key] = {
                "thread_id": tid,
                "target_name": tname,
                "is_bot": tbot,
                "target_username": tuname,
                "locked_by": lby,
                "locked_by_role": lrole,
                "deleted_count": 0,
            }
        _rebuild_locked_chats()

        _CACHE_READY = True
        log.info(
            "CHUP_CACHE_READY locks=%s timed=%s purged_expired=%s",
            len(_LOCKED), len(_EXPIRIES), len(expired_keys),
        )
        print(
            f"CHUP_CACHE_READY locks={len(_LOCKED)} timed={len(_EXPIRIES)} purged_expired={len(expired_keys)}",
            flush=True,
        )


async def _ensure_cache() -> None:
    if not _CACHE_READY:
        await warm_chup_cache()


def _ensure_expiry_watcher(application) -> None:
    """Guarantee the background auto-unmute watcher task is running."""
    global _EXPIRY_TASK
    if application is None:
        return
    if _EXPIRY_TASK is None or _EXPIRY_TASK.done():
        _EXPIRY_TASK = asyncio.create_task(
            _chup_expiry_loop(application),
            name="elisha-chup-expiry-watcher",
        )
        application.bot_data["chup_expiry_task"] = _EXPIRY_TASK


async def _set_chup_lock(
    chat_id: int,
    user_id: int,
    locked_by: int,
    *,
    duration_seconds: Optional[int] = None,
    thread_id: Optional[int] = None,
    target_name: str = "",
    is_bot: bool = False,
    target_username: str = "",
    locked_by_role: Optional[str] = None,
) -> Optional[datetime]:
    await _ensure_cache()
    key = (int(chat_id), int(user_id))
    exp_dt: Optional[datetime] = None
    exp_iso: Optional[str] = None
    if duration_seconds is not None and duration_seconds > 0:
        exp_dt = datetime.now(timezone.utc) + timedelta(seconds=int(duration_seconds))
        exp_iso = exp_dt.isoformat()
    clean_uname = str(target_username or "").strip().lstrip("@")[:64]
    norm_role = _normalize_chup_role(locked_by_role, locked_by)

    async with engine.begin() as conn:
        await _ensure_chup_table_and_columns(conn)
        await conn.exec_driver_sql(
            f"""
            INSERT INTO {_TABLE} (chat_id, user_id, locked_by, locked_at, expires_at, thread_id, target_name, is_bot, target_username, locked_by_role)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                locked_by = excluded.locked_by,
                locked_at = CURRENT_TIMESTAMP,
                expires_at = excluded.expires_at,
                thread_id = excluded.thread_id,
                target_name = excluded.target_name,
                is_bot = excluded.is_bot,
                target_username = excluded.target_username,
                locked_by_role = excluded.locked_by_role
            """,
            (key[0], key[1], int(locked_by), exp_iso, thread_id, target_name[:120], 1 if is_bot else 0, clean_uname, norm_role),
        )

    prev_del = int((_META.get(key) or {}).get("deleted_count") or 0)
    _LOCKED.add(key)
    _LOCKED_CHATS.add(key[0])
    _EXPIRING_KEYS.discard(key)
    if exp_dt is not None:
        _EXPIRIES[key] = exp_dt
    else:
        _EXPIRIES.pop(key, None)
    _META[key] = {
        "thread_id": thread_id,
        "target_name": target_name[:120],
        "is_bot": bool(is_bot),
        "target_username": clean_uname,
        "locked_by": int(locked_by),
        "locked_by_role": norm_role,
        "deleted_count": prev_del,
    }
    _request_chup_cloud_sync("chup_set")
    return exp_dt


async def _clear_chup_lock(chat_id: int, user_id: int) -> None:
    key = (int(chat_id), int(user_id))
    _LOCKED.discard(key)
    _EXPIRIES.pop(key, None)
    _META.pop(key, None)
    _rebuild_locked_chats()
    async with engine.begin() as conn:
        await _ensure_chup_table_and_columns(conn)
        await conn.exec_driver_sql(
            f"DELETE FROM {_TABLE} WHERE chat_id = ? AND user_id = ?",
            key,
        )
    _request_chup_cloud_sync("chup_clear")


async def _release_expired_lock(application, chat_id: int, user_id: int, *, send_notice: bool = True) -> bool:
    """Atomically clear an expired /chup lock once and notify the group/topic."""
    key = (int(chat_id), int(user_id))
    if key in _EXPIRING_KEYS:
        return False
    _EXPIRING_KEYS.add(key)
    try:
        meta = dict(_META.get(key) or {})
        await _clear_chup_lock(chat_id, user_id)
        log.info("CHUP_AUTO_UNMUTE chat=%s user=%s", chat_id, user_id)
        print(f"🔓 CHUP_AUTO_UNMUTE chat={chat_id} user={user_id}", flush=True)

        if not send_notice or application is None:
            return True

        saved_name = str(meta.get("target_name") or "").strip()
        thread_id = meta.get("thread_id")

        if chat_id == user_id:
            label_line = f"👥 <b>Group:</b> {html.escape(saved_name or 'Anonymous Admin')}"
        else:
            display_name = saved_name
            if not display_name:
                try:
                    member = await application.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
                    display_name = (
                        getattr(member.user, "first_name", None)
                        or getattr(member.user, "username", None)
                        or str(user_id)
                    )
                except Exception:
                    display_name = str(user_id)
            icon_lbl = "🤖 <b>Bot:</b>" if meta.get("is_bot") else "👤 <b>User:</b>"
            label_line = f'{icon_lbl} <a href="tg://user?id={user_id}">{html.escape(display_name)}</a>'

        text = (
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
            "🔊 𝓐𝓾𝓽𝓸-𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴅᴜʀᴀᴛɪᴏɴ ᴇɴᴅᴇᴅ\n"
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
            f"{label_line}\n"
            "<blockquote>⏱ Soft mute duration ended — automatically unmuted!</blockquote>\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )

        send_kw = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if thread_id is not None:
            send_kw["message_thread_id"] = int(thread_id)
        try:
            await application.bot.send_message(**send_kw)
        except TelegramError:
            if "message_thread_id" in send_kw:
                send_kw.pop("message_thread_id", None)
                with contextlib.suppress(Exception):
                    await application.bot.send_message(**send_kw)
        return True
    finally:
        _EXPIRING_KEYS.discard(key)


async def _expire_due_chup_locks(application) -> None:
    await _ensure_cache()
    if not _EXPIRIES:
        return
    now_utc = datetime.now(timezone.utc)
    due_keys = [k for k, exp in list(_EXPIRIES.items()) if exp <= now_utc]
    for chat_id, user_id in due_keys:
        await _release_expired_lock(application, chat_id, user_id, send_notice=True)


async def _chup_expiry_loop(application) -> None:
    """Background loop checking timed /chup expirations every second."""
    while True:
        try:
            await asyncio.sleep(1.0)
            await _expire_due_chup_locks(application)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("CHUP_EXPIRY_LOOP_ERROR")
            await asyncio.sleep(2.0)


def enqueue_chup_delete(chat_id: int, message_id: int) -> bool:
    """Queue a message for the shared bulk-delete pipeline without waiting."""
    queue = _QUEUE
    if queue is None:
        return False
    try:
        queue.put_nowait((int(chat_id), int(message_id)))
        return True
    except asyncio.QueueFull:
        return False



# ==============================================================================
# MTPROTO REAL-TIME BOT SILENCER ENGINE (DELETES OTHER BOTS' MESSAGES INSTANTLY!)
# ==============================================================================
async def _instant_delete_via_bot_or_mtproto(
    bot,
    mtproto_client,
    chat_id: int,
    message_id: int,
    matched_uid: int,
) -> None:
    """Ultra-fast deletion for locked bots/users: Bot API first (0ms), MTProto fallback."""
    deleted = False
    try:
        await bot.delete_message(chat_id=int(chat_id), message_id=int(message_id))
        deleted = True
    except Exception as exc:
        err = str(exc).lower()
        if "message to delete not found" in err:
            deleted = True
        else:
            # Fallback to MTProto user session delete if Bot API couldn't delete
            if mtproto_client is not None:
                try:
                    await mtproto_client.delete_messages(int(chat_id), [int(message_id)])
                    deleted = True
                except Exception as exc2:
                    log.debug(
                        "CHUP_MTPROTO_DELETE_FALLBACK_FAILED chat=%s msg=%s err1=%r err2=%r",
                        chat_id, message_id, exc, exc2,
                    )
    if deleted:
        meta = _META.get((int(chat_id), int(matched_uid)))
        if isinstance(meta, dict):
            meta["deleted_count"] = int(meta.get("deleted_count") or 0) + 1


async def _handle_mtproto_event(event) -> None:
    """Fires on every incoming/edited group message on shared Telethon session (catches ALL other bots!)."""
    app = _MTPROTO_APP_REF
    if app is None or not _LOCKED_CHATS:
        return
    try:
        raw_cid = getattr(event, "chat_id", None)
        if raw_cid is None:
            return
        chat_id = int(raw_cid)
        if chat_id >= 0 or chat_id not in _LOCKED_CHATS:
            return

        msg = getattr(event, "message", None)
        if msg is None:
            return
        msg_id = int(getattr(msg, "id", 0) or 0)
        if msg_id <= 0:
            return

        sender_id = getattr(event, "sender_id", None)
        via_bot_id = getattr(msg, "via_bot_id", None)

        # Resolve Elisha's own bot ID so we NEVER touch Elisha's own messages
        own_bot_id = int(getattr(getattr(app, "bot", None), "id", 0) or 0)

        matched_uid: int | None = None
        for cand in (sender_id, via_bot_id):
            if cand is None:
                continue
            uid = int(cand)
            if uid == own_bot_id or _elisha_is_owner(uid):
                continue
            if (chat_id, uid) in _LOCKED:
                matched_uid = uid
                break

        if matched_uid is None:
            return

        key = (chat_id, matched_uid)
        exp_dt = _EXPIRIES.get(key)
        if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
            asyncio.create_task(
                _release_expired_lock(app, chat_id, matched_uid, send_notice=True),
                name=f"chup-mtproto-expire-{chat_id}-{matched_uid}",
            )
            return

        asyncio.create_task(
            _instant_delete_via_bot_or_mtproto(
                app.bot,
                getattr(event, "client", None),
                chat_id,
                msg_id,
                matched_uid,
            ),
            name=f"chup-mtproto-del-{chat_id}-{msg_id}",
        )
    except Exception as exc:
        log.debug("CHUP_MTPROTO_EVENT_ERROR: %r", exc)


async def _attach_mtproto_bot_watcher_once() -> bool:
    """Connect shared Telethon moderation session & register NewMessage + MessageEdited listeners."""
    global _MTPROTO_NEW_HANDLER, _MTPROTO_EDIT_HANDLER, _MTPROTO_LIVE, _MTPROTO_LAST_ERR
    try:
        from telethon import events
        from app.services.telethon_resolver import _get_client
    except Exception as exc:
        _MTPROTO_LIVE = False
        _MTPROTO_LAST_ERR = f"Telethon import unavailable: {exc}"
        return False

    client = _get_client()
    if client is None:
        _MTPROTO_LIVE = False
        _MTPROTO_LAST_ERR = "TG_API_ID / TG_API_HASH not configured"
        return False

    try:
        if not client.is_connected():
            await client.connect()
        if not await client.is_user_authorized():
            _MTPROTO_LIVE = False
            _MTPROTO_LAST_ERR = "elisha_moderation session not authorized"
            return False

        # Prime update state with get_me() so Telegram pushes real-time group updates!
        await client.get_me()

        if _MTPROTO_NEW_HANDLER is None:
            _MTPROTO_NEW_HANDLER = _handle_mtproto_event
            client.add_event_handler(_MTPROTO_NEW_HANDLER, events.NewMessage())
        if _MTPROTO_EDIT_HANDLER is None:
            _MTPROTO_EDIT_HANDLER = _handle_mtproto_event
            client.add_event_handler(_MTPROTO_EDIT_HANDLER, events.MessageEdited())

        _MTPROTO_LIVE = True
        _MTPROTO_LAST_ERR = ""
        return True
    except Exception as exc:
        _MTPROTO_LIVE = False
        _MTPROTO_LAST_ERR = str(exc)[:120]
        return False


async def _mtproto_bot_watcher_loop() -> None:
    """Self-healing keepalive loop for the MTProto bot-message silencer."""
    global _MTPROTO_LIVE, _MTPROTO_LAST_ERR
    first_ok_logged = False
    while True:
        try:
            ok = await _attach_mtproto_bot_watcher_once()
            if ok and not first_ok_logged:
                first_ok_logged = True
                print("🤖 CHUP_MTPROTO_BOT_SILENCER_LIVE (real-time deletion of locked bots active!)", flush=True)
            await asyncio.sleep(25 if ok else 45)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            _MTPROTO_LIVE = False
            _MTPROTO_LAST_ERR = str(exc)[:120]
            await asyncio.sleep(45)


def _ensure_mtproto_bot_watcher(application) -> None:
    # ELISHA_CHUP_BOT_SILENCER_V86: Dual-Client MTProto (Moderation + Userbot Bridge) + Raw + 1.2s Sweeper
    global _MTPROTO_APP_REF
    if application is not None:
        _MTPROTO_APP_REF = application
    try:
        from app.services.chup_bot_silencer_pro import ensure_bot_silencer_started
        ensure_bot_silencer_started(application)
    except Exception as _bs86_exc:
        log.warning("chup_bot_silencer_pro v86 boot skipped: %r", _bs86_exc)


async def _stop_mtproto_bot_watcher() -> None:
    global _MTPROTO_WATCHER_TASK, _MTPROTO_NEW_HANDLER, _MTPROTO_EDIT_HANDLER, _MTPROTO_LIVE
    task = _MTPROTO_WATCHER_TASK
    _MTPROTO_WATCHER_TASK = None
    if task is not None:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    try:
        from app.services.telethon_resolver import _get_client
        client = _get_client()
        if client is not None:
            if _MTPROTO_NEW_HANDLER is not None:
                client.remove_event_handler(_MTPROTO_NEW_HANDLER)
            if _MTPROTO_EDIT_HANDLER is not None:
                client.remove_event_handler(_MTPROTO_EDIT_HANDLER)
    except Exception:
        pass
    _MTPROTO_NEW_HANDLER = None
    _MTPROTO_EDIT_HANDLER = None
    try:
        from app.services.chup_bot_silencer_pro import stop_bot_silencer
        await stop_bot_silencer()
    except Exception:
        pass
    _MTPROTO_LIVE = False


async def start_chup_workers(application) -> None:
    """Start batch collector, parallel deletion workers, and automatic expiry watcher."""
    global _QUEUE, _BATCH_QUEUE, _COLLECTOR_TASK, _WORKERS, _WORKER_COUNT
    await warm_chup_cache()
    if _QUEUE is None:
        _QUEUE = asyncio.Queue(maxsize=_QUEUE_LIMIT)
    if _BATCH_QUEUE is None:
        _BATCH_QUEUE = asyncio.Queue(maxsize=_BATCH_QUEUE_LIMIT)

    if _COLLECTOR_TASK is None or _COLLECTOR_TASK.done():
        _COLLECTOR_TASK = asyncio.create_task(
            _batch_collector(), name="elisha-chup-batch-collector"
        )

    _ensure_expiry_watcher(application)
    _ensure_mtproto_bot_watcher(application)

    _WORKER_COUNT = 20
    _WORKERS = [task for task in _WORKERS if not task.done()]
    while len(_WORKERS) < _WORKER_COUNT:
        number = len(_WORKERS) + 1
        task = asyncio.create_task(
            _delete_worker(application, number),
            name=f"elisha-chup-delete-{number}",
        )
        _WORKERS.append(task)

    application.bot_data["chup_delete_queue"] = _QUEUE
    application.bot_data["chup_delete_batch_queue"] = _BATCH_QUEUE
    application.bot_data["chup_delete_workers"] = _WORKERS
    print(
        f"CHUP_BULK_V3_READY collector=1 workers={len(_WORKERS)} expiry_watcher=1 "
        f"batch_max=100 collect_ms=5 queue_limit={_QUEUE_LIMIT}",
        flush=True,
    )


async def stop_chup_workers(application=None) -> None:
    global _WORKERS, _QUEUE, _BATCH_QUEUE, _COLLECTOR_TASK, _EXPIRY_TASK
    await _stop_mtproto_bot_watcher()
    tasks = list(_WORKERS)
    _WORKERS = []
    if _COLLECTOR_TASK is not None:
        tasks.append(_COLLECTOR_TASK)
        _COLLECTOR_TASK = None
    if _EXPIRY_TASK is not None:
        tasks.append(_EXPIRY_TASK)
        _EXPIRY_TASK = None
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    _QUEUE = None
    _BATCH_QUEUE = None
    if application is not None:
        application.bot_data.pop("chup_delete_queue", None)
        application.bot_data.pop("chup_delete_batch_queue", None)
        application.bot_data.pop("chup_delete_workers", None)
        application.bot_data.pop("chup_expiry_task", None)


async def _batch_collector() -> None:
    global _QUEUE, _BATCH_QUEUE
    queue = _QUEUE
    batch_queue = _BATCH_QUEUE
    if queue is None or batch_queue is None:
        return

    batch_max = 100
    collect_window = 0.005
    while True:
        first = await queue.get()
        items = [first]
        try:
            deadline = asyncio.get_running_loop().time() + collect_window
            while len(items) < batch_max:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=remaining)
                    items.append(item)
                except asyncio.TimeoutError:
                    break

            by_chat: dict[int, list[int]] = {}
            for chat_id, message_id in items:
                ids = by_chat.setdefault(int(chat_id), [])
                if int(message_id) not in ids:
                    ids.append(int(message_id))

            for chat_id, message_ids in by_chat.items():
                for offset in range(0, len(message_ids), batch_max):
                    batch = message_ids[offset:offset + batch_max]
                    await batch_queue.put((chat_id, batch, len(batch)))
        except asyncio.CancelledError:
            for item in items:
                try:
                    queue.put_nowait(item)
                except asyncio.QueueFull:
                    break
            raise
        except Exception:
            log.exception("CHUP_BATCH_COLLECTOR_ERROR")
        finally:
            for _ in items:
                queue.task_done()


async def _delete_one(application, chat_id: int, message_id: int, worker_number: int) -> bool:
    try:
        await application.bot.delete_message(chat_id=chat_id, message_id=message_id)
        return True
    except RetryAfter as exc:
        delay = float(getattr(exc, "retry_after", 1))
        await asyncio.sleep(max(0.5, delay))
        try:
            await application.bot.delete_message(chat_id=chat_id, message_id=message_id)
            return True
        except TelegramError as retry_exc:
            log.debug(
                "CHUP_SINGLE_DELETE_RETRY_FAILED worker=%s chat=%s message=%s error=%r",
                worker_number, chat_id, message_id, retry_exc,
            )
    except TelegramError as exc:
        log.debug(
            "CHUP_SINGLE_DELETE_FAILED worker=%s chat=%s message=%s error=%r",
            worker_number, chat_id, message_id, exc,
        )
    return False


async def _delete_worker(application, worker_number: int) -> None:
    batch_queue = _BATCH_QUEUE
    if batch_queue is None:
        return
    while True:
        chat_id, message_ids, source_count = await batch_queue.get()
        try:
            if not message_ids:
                continue
            try:
                started_at = asyncio.get_running_loop().time()
                await application.bot.delete_messages(
                    chat_id=chat_id,
                    message_ids=message_ids[:100],
                )
                elapsed_ms = (
                    asyncio.get_running_loop().time() - started_at
                ) * 1000
                log.info(
                    "CHUP_BULK_DELETE_OK worker=%s chat=%s count=%s "
                    "pending_batches=%s elapsed_ms=%.1f",
                    worker_number, chat_id, len(message_ids[:100]),
                    batch_queue.qsize(), elapsed_ms,
                )
            except RetryAfter as exc:
                delay = float(getattr(exc, "retry_after", 1))
                log.warning(
                    "CHUP_RATE_LIMIT worker=%s retry_after=%s batch=%s",
                    worker_number, delay, len(message_ids),
                )
                await asyncio.sleep(max(0.5, delay))
                try:
                    await application.bot.delete_messages(
                        chat_id=chat_id,
                        message_ids=message_ids[:100],
                    )
                except TelegramError as retry_exc:
                    log.warning(
                        "CHUP_BULK_RETRY_FAILED worker=%s chat=%s count=%s error=%r; fallback=individual",
                        worker_number, chat_id, len(message_ids), retry_exc,
                    )
                    for message_id in message_ids:
                        await _delete_one(application, chat_id, message_id, worker_number)
            except TelegramError as exc:
                log.warning(
                    "CHUP_BULK_DELETE_FAILED worker=%s chat=%s count=%s error=%r; fallback=individual",
                    worker_number, chat_id, len(message_ids), exc,
                )
                for message_id in message_ids:
                    await _delete_one(application, chat_id, message_id, worker_number)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception(
                "CHUP_BULK_WORKER_UNEXPECTED worker=%s chat=%s count=%s",
                worker_number, chat_id, len(message_ids),
            )
        finally:
            batch_queue.task_done()


async def _resolve_username_in_chat(bot, chat_id: int, username: str, *, allow_bots: bool = True):
    """Multi-layer @username resolver (supports BOTH Users and Bots!):
    1) Group administrators list (catches admin bots like Rose/GroupHelp instantly!)
    2) Currently /chup-locked cache (by saved target_username)
    3) Local SQLite DB (`quiz_bot.db`) & `scholars_dm_recipients.json`
    4) Telethon resolver (`allow_bots=True` — resolves ANY @botusername!)
    5) Bot API `get_chat(@username)` fallback
    """
    uname_low = username.strip().lstrip("@").casefold()

    # Layer 1: Group admins (instant & catches almost every group management bot!)
    try:
        admins = await bot.get_chat_administrators(chat_id)
        for admin in admins:
            if admin.user and (allow_bots or not admin.user.is_bot):
                au = (getattr(admin.user, "username", None) or "").strip().lstrip("@").casefold()
                if au == uname_low:
                    return admin.user
    except TelegramError:
        pass

    # Layer 2: Existing /chup locked cache (super handy for /unmute @botusername!)
    try:
        await _ensure_cache()
        for (lcid, luid), meta in list(_META.items()):
            if int(lcid) != int(chat_id):
                continue
            saved_un = str((meta or {}).get("target_username") or "").strip().lstrip("@").casefold()
            if saved_un and saved_un == uname_low:
                return _ChupTargetProxy(
                    luid,
                    first_name=str((meta or {}).get("target_name") or saved_un),
                    username=saved_un,
                    is_bot=bool((meta or {}).get("is_bot")),
                )
    except Exception:
        pass

    # Layer 3: Local SQLite DB & JSON cache -> verify membership via Bot API
    try:
        local_ids = await asyncio.to_thread(_lookup_user_ids_in_local_db_sync, username=uname_low)
        for uid in local_ids:
            try:
                member = await bot.get_chat_member(chat_id=chat_id, user_id=int(uid))
                if member.user and (allow_bots or not member.user.is_bot):
                    au = (getattr(member.user, "username", None) or "").strip().lstrip("@").casefold()
                    if not au or au == uname_low:
                        return member.user
            except TelegramError:
                continue
    except Exception:
        pass

    # Layer 4: Telethon resolver (supports bots too when allow_bots=True!)
    try:
        from app.services.telethon_resolver import resolve_telegram_username

        resolved = await resolve_telegram_username(username, allow_bots=allow_bots)
        if resolved is not None and getattr(resolved, "id", None):
            expected_id = int(resolved.id)
            is_ent_bot = bool(getattr(resolved, "bot", False))
            try:
                member = await bot.get_chat_member(chat_id=chat_id, user_id=expected_id)
                if member.user and (allow_bots or not member.user.is_bot) and int(member.user.id) == expected_id:
                    return member.user
            except TelegramError:
                # For inline bots not joined as group members, allow proxy if entity IS a bot!
                if allow_bots and is_ent_bot:
                    return _ChupTargetProxy(
                        expected_id,
                        first_name=str(getattr(resolved, "first_name", "") or username),
                        last_name=str(getattr(resolved, "last_name", "") or ""),
                        username=str(getattr(resolved, "username", "") or username),
                        is_bot=True,
                    )
    except Exception as exc:
        log.warning("CHUP_TELETHON_RESOLVE_SKIPPED username=@%s err=%r", username, exc)

    # Layer 5: Direct Bot API get_chat(@username) fallback
    try:
        chat_obj = await bot.get_chat(f"@{username}")
        cid = getattr(chat_obj, "id", None)
        if cid and int(cid) > 0:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=int(cid))
            if member.user and (allow_bots or not member.user.is_bot):
                return member.user
    except Exception:
        pass

    return None


async def _get_target(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    target_tokens: Optional[list[str]] = None,
    *,
    allow_bots: bool = True,
):
    """Resolve explicit target first (supports Humans + Bots + Inline Bots); ignore Forum Topic phantom replies."""
    message = update.effective_message
    if message is None or message.chat is None:
        return None, "no_message"

    args = list(target_tokens if target_tokens is not None else (context.args or []))
    query = " ".join(args).strip()

    # 1. Explicit numeric user/bot ID
    if query and _NUMERIC_ID.fullmatch(query):
        tid_num = int(query)
        try:
            member = await context.bot.get_chat_member(
                chat_id=message.chat_id,
                user_id=tid_num,
            )
            if member.user and (allow_bots or not member.user.is_bot):
                return member.user, None
            return None, "not_found"
        except TelegramError:
            # Check locked cache or Telethon ID resolver (useful for inline bots / unmute!)
            await _ensure_cache()
            if (int(message.chat_id), tid_num) in _LOCKED:
                m = _META.get((int(message.chat_id), tid_num)) or {}
                return _ChupTargetProxy(
                    tid_num,
                    first_name=str(m.get("target_name") or tid_num),
                    username=str(m.get("target_username") or ""),
                    is_bot=bool(m.get("is_bot")),
                ), None
            if allow_bots:
                try:
                    from app.services.telethon_resolver import resolve_telegram_entity_by_id
                    ent = await resolve_telegram_entity_by_id(tid_num, allow_bots=True)
                    if ent is not None and bool(getattr(ent, "bot", False)):
                        return _ChupTargetProxy(
                            tid_num,
                            first_name=str(getattr(ent, "first_name", "") or tid_num),
                            username=str(getattr(ent, "username", "") or ""),
                            is_bot=True,
                        ), None
                except Exception:
                    pass
            return None, "not_found"

    # 2. Explicit @username (multi-layer resolution: admins -> cache -> local DB -> Telethon -> Bot API)
    if query.startswith("@"):
        match = _USERNAME_TOKEN_RE.fullmatch(query)
        if not match:
            return None, "not_found"
        username = match.group(1)
        resolved_user = await _resolve_username_in_chat(
            context.bot, message.chat_id, username, allow_bots=allow_bots
        )
        if resolved_user is not None:
            return resolved_user, None
        return None, "not_found"

    # 3. A text_mention carries the actual Telegram User/Bot object
    tm_user, _ = _extract_text_mention_info(message)
    if tm_user is not None:
        if getattr(tm_user, "is_bot", False) and not allow_bots:
            return None, "not_found"
        return tm_user, None

    # 4. Real reply (ignoring Forum Topic creation service messages; supports replying to ANY bot or via_bot!)
    real_reply = _get_real_reply(message)
    if not query:
        if real_reply is not None:
            if real_reply.from_user is not None:
                target = real_reply.from_user
                if target.is_bot and not allow_bots:
                    return None, "not_found"
                return target, None
            via_b = getattr(real_reply, "via_bot", None)
            if allow_bots and via_b is not None:
                return via_b, None
        return None, "usage"

    # 5. Display name lookup across group admins, /chup-locked users/bots, and local DB members
    candidates = {}

    try:
        admins = await context.bot.get_chat_administrators(message.chat_id)
        for admin in admins:
            if admin.user and (allow_bots or not admin.user.is_bot):
                candidates[int(admin.user.id)] = admin.user
    except TelegramError:
        pass

    try:
        await _ensure_cache()
        locked_ids = [
            int(uid)
            for chat_id, uid in list(_LOCKED)
            if int(chat_id) == int(message.chat_id)
        ]
        for uid in locked_ids:
            if uid in candidates:
                continue
            try:
                member = await context.bot.get_chat_member(
                    chat_id=message.chat_id,
                    user_id=uid,
                )
                if member.user and (allow_bots or not member.user.is_bot):
                    candidates[int(member.user.id)] = member.user
            except TelegramError:
                m = _META.get((int(message.chat_id), uid)) or {}
                if m.get("target_name"):
                    candidates[uid] = _ChupTargetProxy(
                        uid,
                        first_name=str(m.get("target_name") or uid),
                        username=str(m.get("target_username") or ""),
                        is_bot=bool(m.get("is_bot")),
                    )
    except Exception:
        log.exception("CHUP_TARGET_CANDIDATES_FAILED chat=%s", message.chat_id)

    try:
        db_ids = await asyncio.to_thread(_lookup_user_ids_in_local_db_sync, display_name=query)
        for uid in db_ids:
            if uid in candidates:
                continue
            try:
                member = await context.bot.get_chat_member(
                    chat_id=message.chat_id,
                    user_id=uid,
                )
                if member.user and (allow_bots or not member.user.is_bot):
                    candidates[int(member.user.id)] = member.user
            except TelegramError:
                continue
    except Exception:
        pass

    normalized = " ".join(query.split()).casefold()
    matches = [
        user for user in candidates.values()
        if (
            " ".join(part for part in [user.first_name, user.last_name or ""] if part).strip().casefold() == normalized
            or (user.first_name or "").strip().casefold() == normalized
            or (getattr(user, "username", None) or "").strip().lstrip("@").casefold() == normalized
        )
    ]

    unique = {int(user.id): user for user in matches}
    if len(unique) == 1:
        return next(iter(unique.values())), None
    if len(unique) > 1:
        return None, "ambiguous"

    return None, "not_found"

def _is_admin_status(status) -> bool:
    return str(status) in {"administrator", "creator", "ChatMemberStatus.ADMINISTRATOR", "ChatMemberStatus.OWNER"}


async def _enqueue_if_locked(message, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Enqueue messages from /chup-locked users, including anonymous group senders."""
    if message is None or message.chat is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return

    chat_id = int(message.chat.id)
    anonymous_sender = (
        message.sender_chat is not None
        and int(message.sender_chat.id) == chat_id
    )

    await _ensure_cache()
    if chat_id not in _LOCKED_CHATS:
        return

    own_bot_id = int(getattr(context.bot, "id", 0) or 0)
    user_id: int | None = None
    if anonymous_sender:
        if (chat_id, chat_id) in _LOCKED:
            user_id = chat_id
    else:
        cand_ids = []
        if message.from_user is not None:
            cand_ids.append(int(message.from_user.id))
        via_b = getattr(message, "via_bot", None)
        if via_b is not None and getattr(via_b, "id", None):
            cand_ids.append(int(via_b.id))
        for cid_u in cand_ids:
            if cid_u == own_bot_id or _elisha_is_owner(cid_u):
                continue
            if (chat_id, cid_u) in _LOCKED:
                user_id = cid_u
                break

    if user_id is None:
        return
    key = (chat_id, user_id)

    exp_dt = _EXPIRIES.get(key)
    if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
        await _release_expired_lock(context.application, chat_id, user_id, send_notice=True)
        return

    if message.sticker is not None:
        if enqueue_chup_delete(chat_id, int(message.message_id)):
            return
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message.message_id,
            )
        except TelegramError as exc:
            log.warning(
                "CHUP sticker delete failed chat=%s user=%s message=%s: %s",
                chat_id, user_id, message.message_id, exc,
            )
        return

    queue = _QUEUE
    if queue is None:
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message.message_id,
            )
        except TelegramError:
            pass
        return

    try:
        queue.put_nowait((chat_id, int(message.message_id)))
    except asyncio.QueueFull:
        try:
            await context.bot.delete_message(
                chat_id=chat_id,
                message_id=message.message_id,
            )
        except TelegramError:
            pass


def _clean_reason(raw_reason: str) -> str:
    reason = re.sub(r"^(?:reason\s*[:\-]?|[-:|]+)\s*", "", (raw_reason or "").strip(), flags=re.IGNORECASE).strip()
    return reason[:240]


def _duration_display(duration_seconds: Optional[int], exp_dt: Optional[datetime]) -> str:
    if duration_seconds is not None and duration_seconds > 0 and exp_dt is not None:
        until_ist = exp_dt.astimezone(IST).strftime("%I:%M %p IST")
        return f"{_format_duration(duration_seconds)} (auto-unmute at {until_ist})"
    return "indefinite"


# ELISHA_CHUP_HIERARCHY_V84: 3-tier /chup & /unmute role hierarchy
#   Bot Owner (3)   -> can /chup ANYONE (members, admins, group owner, bots); ONLY Bot Owner can unmute
#   Group Owner (2) -> can /chup admins & members; Group Owner + Bot Owner can unmute
#   Group Admin (1) -> can /chup normal members ONLY; ANY Admin + Group Owner + Bot Owner can unmute
_CHUP_ROLE_RANK: dict[str, int] = {
    "member": 0,
    "admin": 1,
    "group_owner": 2,
    "bot_owner": 3,
}

_CHUP_ROLE_LABELS: dict[str, str] = {
    "bot_owner": "👑 Bot Owner",
    "group_owner": "👑 Group Owner",
    "admin": "🛡️ Admin",
}


def _normalize_chup_role(raw_role: Optional[str], locked_by: Optional[int] = None) -> str:
    r = str(raw_role or "").strip().lower()
    if r in ("bot_owner", "group_owner", "admin"):
        if locked_by is not None and _elisha_is_owner(locked_by):
            return "bot_owner"
        return r
    if locked_by is not None and _elisha_is_owner(locked_by):
        return "bot_owner"
    return "bot_owner"


def _member_status_kind(status) -> str:
    st = str(status or "").strip().lower()
    if st in ("creator", "owner") or "creator" in st or "owner" in st:
        return "group_owner"
    if st == "administrator" or "administrator" in st:
        return "admin"
    if st in ("left", "kicked", "banned") or "left" in st or "kicked" in st or "banned" in st:
        return "absent"
    return "member"


async def _get_chup_actor_role(bot, chat_id: int, user, message) -> str:
    """Resolve caller's hierarchy tier: 'bot_owner' | 'group_owner' | 'admin' | 'member'."""
    if user is not None and _elisha_is_owner(user.id):
        return "bot_owner"
    # Anonymous group admin posts as the chat itself; treat safely as 'admin' (cannot spoof creator/bot_owner).
    if (
        message is not None
        and getattr(message, "sender_chat", None) is not None
        and int(message.sender_chat.id) == int(chat_id)
    ):
        return "admin"
    if user is None:
        return "member"
    try:
        cm = await bot.get_chat_member(chat_id=int(chat_id), user_id=int(user.id))
        kind = _member_status_kind(getattr(cm, "status", ""))
        if kind in ("group_owner", "admin"):
            return kind
    except Exception:
        pass
    return "member"


def _can_actor_unmute_chup(actor_role: str, lock_role: str) -> bool:
    """Enforce exact 3-tier unmute permissions:
    - bot_owner lock   -> ONLY bot_owner (3 >= 3)
    - group_owner lock -> group_owner (2) or bot_owner (3)
    - admin lock       -> any admin (1), group_owner (2), or bot_owner (3)
    """
    return _CHUP_ROLE_RANK.get(actor_role, 0) >= _CHUP_ROLE_RANK.get(lock_role, 3)


def _build_group_owner_chup_protected_notice(target_id: int, target_name: str, locker_id: int = 0) -> str:
    safe_target = html.escape((target_name or "User").strip() or "User")
    target_link = f'<a href="tg://user?id={int(target_id)}">{safe_target}</a>'
    locker_part = (
        f'the <a href="tg://user?id={int(locker_id)}">Group Owner</a>'
        if locker_id and int(locker_id) > 0
        else "the Group Owner"
    )
    return (
        f"👤 {target_link}'s soft mute was issued by {locker_part} and remains protected.\n"
        "<blockquote>👑 Only the Group Owner or Bot Owner can revoke this restriction.</blockquote>\n"
        "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    )


async def handle_chup_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Role-based /chup:
    - Bot Owner: can /chup members, admins, group owner & bots (only Bot Owner can unmute)
    - Group Owner: can /chup admins & members (Group Owner + Bot Owner can unmute)
    - Group Admin: can /chup normal members ONLY (any Admin + Group Owner + Bot Owner can unmute)
    """
    user = update.effective_user
    message = update.effective_message
    if user is None or message is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        return

    chat_id = int(message.chat_id)
    actor_role = await _get_chup_actor_role(context.bot, chat_id, user, message)
    if actor_role == "member":
        await _enqueue_if_locked(message, context)
        raise ApplicationHandlerStop

    is_anon_admin = bool(
        actor_role == "admin"
        and getattr(message, "sender_chat", None) is not None
        and int(message.sender_chat.id) == chat_id
    )
    actor_id = chat_id if is_anon_admin else int(user.id)
    actor_display_name = (
        (message.chat.title or "Group Admin")
        if is_anon_admin
        else (user.first_name or user.full_name or "Admin")
    )
    actor_link = (
        f"<b>{html.escape(actor_display_name)}</b>"
        if is_anon_admin
        else f'<a href="tg://user?id={user.id}">{html.escape(actor_display_name)}</a>'
    )
    actor_role_badge = _CHUP_ROLE_LABELS.get(actor_role, "🛡️ Admin")

    _ensure_expiry_watcher(context.application)
    _ensure_mtproto_bot_watcher(context.application)
    thread_id = getattr(message, "message_thread_id", None)

    # /chup list — show all currently /chup-locked users & bots in this group
    raw_args = list(context.args or [])
    # ELISHA_CHUP_DEBUG_V86_1: Owner live Bot Silencer diagnostic (`/chup debug`)
    if len(raw_args) == 1 and raw_args[0].strip().lower() in ("debug", "diag") and actor_role == "bot_owner":
        from app.services.chup_bot_silencer_pro import build_debug_report_html as _v86_1_dbg
        dbg_txt = await _v86_1_dbg(chat_id, bot=context.bot)
        await message.reply_text(dbg_txt, parse_mode="HTML")
        raise ApplicationHandlerStop

    if len(raw_args) == 1 and raw_args[0].strip().lower() in ("list", "status", "bots"):
        await _ensure_cache()
        now_utc = datetime.now(timezone.utc)
        rows_txt = []
        bot_cnt = 0
        usr_cnt = 0
        for lcid, luid in sorted(_LOCKED):
            if int(lcid) != chat_id:
                continue
            meta = _META.get((lcid, luid)) or {}
            is_b = bool(meta.get("is_bot"))
            nm = str(meta.get("target_name") or luid)
            un = str(meta.get("target_username") or "")
            un_part = f" (@{html.escape(un)})" if un else ""
            del_c = int(meta.get("deleted_count") or 0)
            l_role = _normalize_chup_role(meta.get("locked_by_role"), meta.get("locked_by"))
            l_tag = _CHUP_ROLE_LABELS.get(l_role, "👑 Bot Owner")
            exp = _EXPIRIES.get((lcid, luid))
            if exp is not None:
                rem = max(0, int((exp - now_utc).total_seconds()))
                dur_t = f"{_format_duration(rem)} left" if rem > 0 else "Expiring..."
            else:
                dur_t = "Permanent"
            if is_b:
                bot_cnt += 1
                icon = "🤖"
            else:
                usr_cnt += 1
                icon = "👤"
            rows_txt.append(
                f"{icon} <a href=\"tg://user?id={luid}\">{html.escape(nm)}</a>{un_part} — "
                f"<code>{dur_t}</code> · {l_tag} · 🗑️ <b>{del_c}</b>"
            )

        mt_status = "🟢 LIVE (Instant Bot Auto-Delete)" if _MTPROTO_LIVE else f"🔴 Offline ({html.escape(_MTPROTO_LAST_ERR or 'reconnecting...')})"
        body = "\n".join(rows_txt) if rows_txt else "<i>Is group me abhi koi user ya bot /chup locked nahi hai.</i>"
        await message.reply_text(
            "🤐 <b>ELISHA /CHUP ACTIVE LOCKS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• 🤖 Bots Locked: <b>{bot_cnt}</b> | 👤 Users Locked: <b>{usr_cnt}</b>\n"
            f"• ⚡ MTProto Bot Silencer: <b>{mt_status}</b>\n\n"
            f"{body}\n\n"
            "<i>Unmute: /unmute (or /unchup) @user · Clear All (Bot Owner): /unmuteall</i>",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    real_reply = _get_real_reply(message)
    has_reply = bool(
        real_reply is not None
        and (
            real_reply.from_user is not None
            or (real_reply.sender_chat is not None and int(real_reply.sender_chat.id) == chat_id)
        )
    )
    tm_user, tm_text = _extract_text_mention_info(message)
    has_text_mention = tm_user is not None

    target_tokens, duration_seconds, parsed_reason = _split_chup_args(
        list(context.args or []),
        has_reply=has_reply,
        has_text_mention=has_text_mention,
        text_mention_text=tm_text,
    )

    # Anonymous group sender lock (Bot Owner ONLY!)
    if (
        not target_tokens
        and not has_text_mention
        and real_reply is not None
        and real_reply.sender_chat is not None
        and int(real_reply.sender_chat.id) == chat_id
    ):
        if actor_role != "bot_owner":
            await message.reply_text("🔒 Only the Bot Owner can /chup anonymous group admins.")
            raise ApplicationHandlerStop
        exp_dt = await _set_chup_lock(
            chat_id,
            chat_id,
            actor_id,
            duration_seconds=duration_seconds,
            thread_id=thread_id,
            target_name=message.chat.title or "This group",
            locked_by_role=actor_role,
        )
        chup_reason = _clean_reason(parsed_reason)
        dur_label = _duration_display(duration_seconds, exp_dt)
        reason_line = f"<blockquote>💬 <b>Reason:</b> {html.escape(chup_reason)}</blockquote>\n" if chup_reason else ""
        await message.reply_text(
            "˚ ♡ ˚ ♡ ˚\n"
            "🤐 𝓢𝓸𝓯𝓽 𝓜𝓾𝓽𝓮𝓭 🤐\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n"
            "˚ ♡ ˚ ♡ ˚\n\n"
            f"👥 <b>Group:</b> {html.escape(message.chat.title or 'This group')}\n"
            f"🛡 Muted by: {actor_link} ({actor_role_badge})\n"
            f"<blockquote>⏱ Duration: {html.escape(dur_label)}</blockquote>\n"
            f"{reason_line}"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    target, problem = await _get_target(update, context, target_tokens=target_tokens, allow_bots=True)
    if target is None:
        print(
            f"CHUP_TARGET_FAILED chat={chat_id} args={list(context.args or [])!r} "
            f"has_reply={has_reply} target_tokens={target_tokens!r} dur={duration_seconds} problem={problem}",
            flush=True,
        )
        if problem == "ambiguous":
            text = "⚠️ <b>Multiple targets match this name.</b>\nPlease specify the exact <code>@username</code> or numeric ID."
        elif problem == "not_found":
            text = "⚠️ <b>Target user/bot not found.</b>\nReply to their message or pass <code>@username</code> / numeric ID."
        else:
            text = (
                "ℹ️ <b>Usage:</b>\n"
                "• <code>/chup @username [5m] [reason]</code>\n"
                "• Reply to a message with <code>/chup [5m] [reason]</code>\n"
                "• <code>/chup list</code> (view active locks)"
            )
        await message.reply_text(text, parse_mode="HTML")
        raise ApplicationHandlerStop

    own_bot_id = int(getattr(context.bot, "id", 0) or 0)
    target_id = int(target.id)
    if target_id == own_bot_id:
        await message.reply_text("🤖 <b>Elisha khud ko chup nahi kar sakti!</b>", parse_mode="HTML")
        raise ApplicationHandlerStop
    if _elisha_is_owner(target_id):
        await message.reply_text("🛡️ The Bot Owner account cannot be locked.")
        raise ApplicationHandlerStop
    if not is_anon_admin and target_id == int(user.id):
        await message.reply_text("🙂‍↔️ You cannot /chup yourself.")
        raise ApplicationHandlerStop

    target_is_bot = bool(getattr(target, "is_bot", False))
    target_uname = str(getattr(target, "username", "") or "").strip().lstrip("@")

    # ── STRICT 3-TIER TARGET PERMISSION ENFORCEMENT ──
    if target_is_bot:
        if actor_role != "bot_owner":
            await message.reply_text("🤖 Only the Bot Owner can /chup bots.")
            raise ApplicationHandlerStop
        from app.services.chup_bot_silencer_pro import set_lock_baseline_msg_id as _v86_1_base, verify_and_prime_chat_watcher as _v86_prime
        _v86_1_base(chat_id, target_id, int(getattr(message, "message_id", 0) or 0))
        _bot_watch_ok, _bot_watch_status = await _v86_prime(chat_id, bot=context.bot)
    else:
        try:
            target_cm = await context.bot.get_chat_member(chat_id=chat_id, user_id=target_id)
        except TelegramError:
            await message.reply_text("Unable to verify target user. Please check the numeric Telegram ID and try again.")
            raise ApplicationHandlerStop

        target_kind = _member_status_kind(getattr(target_cm, "status", ""))
        if actor_role == "admin":
            if target_kind == "group_owner":
                await message.reply_text("👑 Admins cannot /chup the Group Owner.")
                raise ApplicationHandlerStop
            if target_kind == "admin":
                await message.reply_text("🛡️ Admins can only /chup regular members (not other admins).")
                raise ApplicationHandlerStop
            if target_kind == "absent":
                await message.reply_text("ℹ️ That user is not currently an active member of this group.")
                raise ApplicationHandlerStop
        elif actor_role == "group_owner":
            if target_kind == "group_owner":
                await message.reply_text("👑 You cannot /chup the Group Owner.")
                raise ApplicationHandlerStop
            if target_kind == "absent":
                await message.reply_text("ℹ️ That user is not currently an active member of this group.")
                raise ApplicationHandlerStop
        # bot_owner -> allowed on members, admins, AND group owner!

    # ── HIERARCHY OVERWRITE GUARD: lower role CANNOT overwrite/downgrade a higher role's active /chup lock! ──
    await _ensure_cache()
    key = (chat_id, target_id)
    t_name = target.first_name or target_uname or ("Bot" if target_is_bot else "User")
    if key in _LOCKED:
        prev_meta = _META.get(key) or {}
        prev_role = _normalize_chup_role(prev_meta.get("locked_by_role"), prev_meta.get("locked_by"))
        if _CHUP_ROLE_RANK.get(actor_role, 0) < _CHUP_ROLE_RANK.get(prev_role, 3):
            if prev_role == "bot_owner":
                from app.handlers.owner_mute_guard import build_owner_mute_restricted_notice
                await message.reply_text(
                    build_owner_mute_restricted_notice(target_id, t_name),
                    parse_mode="HTML",
                )
            else:
                await message.reply_text(
                    _build_group_owner_chup_protected_notice(target_id, t_name, int(prev_meta.get("locked_by") or 0)),
                    parse_mode="HTML",
                )
            raise ApplicationHandlerStop

    exp_dt = await _set_chup_lock(
        chat_id,
        target_id,
        actor_id,
        duration_seconds=duration_seconds,
        thread_id=thread_id,
        target_name=t_name,
        is_bot=target_is_bot,
        target_username=target_uname,
        locked_by_role=actor_role,
    )
    chup_reason = _clean_reason(parsed_reason)
    dur_label = _duration_display(duration_seconds, exp_dt)
    reason_line = f"<blockquote>💬 <b>Reason:</b> {html.escape(chup_reason)}</blockquote>\n" if chup_reason else ""
    un_suffix = f" (<code>@{html.escape(target_uname)}</code>)" if target_uname else ""
    target_line = (
        f'🤖 <b>Bot:</b> <a href="tg://user?id={target_id}">{html.escape(t_name)}</a>{un_suffix}\n'
        if target_is_bot
        else f'👤 <b>User:</b> <a href="tg://user?id={target_id}">{html.escape(t_name)}</a>\n'
    )
    bot_engine_line = ""
    if target_is_bot:
        _bw_st = locals().get("_bot_watch_status") or ("🟢 LIVE (Instant Push + 1.2s Sweeper)" if _MTPROTO_LIVE else f"🟡 Offline ({html.escape(_MTPROTO_LAST_ERR or 'connecting')})")
        bot_engine_line = f"⚡ <b>Bot Silencer:</b> {_bw_st}\n"
    print(
        f"CHUP_LOCKED chat={chat_id} target={target_id} by={actor_id} role={actor_role} is_bot={target_is_bot} "
        f"mtproto_live={_MTPROTO_LIVE} dur={duration_seconds}s reason={chup_reason!r}",
        flush=True,
    )
    await message.reply_text(
        "˚ ♡ ˚ ♡ ˚\n"
        "🤐 𝓢𝓸𝓯𝓽 𝓜𝓾𝓽𝓮𝓭 🤐\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n"
        "˚ ♡ ˚ ♡ ˚\n\n"
        f"{target_line}"
        f"{bot_engine_line}"
        f"🛡 Muted by: {actor_link} ({actor_role_badge})\n"
        f"<blockquote>⏱ Duration: {html.escape(dur_label)}</blockquote>\n"
        f"{reason_line}"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
        parse_mode="HTML",
    )
    raise ApplicationHandlerStop


async def handle_chup_unmute_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Role-based /unmute & /unchup for /chup locks (and bot-owner /mute records):
    - Bot Owner lock   -> ONLY Bot Owner can unmute
    - Group Owner lock -> Group Owner OR Bot Owner can unmute
    - Admin lock       -> ANY Admin, Group Owner, OR Bot Owner can unmute
    """
    user = update.effective_user
    message = update.effective_message
    if user is None or message is None:
        return
    if message.chat.type not in ("group", "supergroup"):
        raise ApplicationHandlerStop

    chat_id = int(message.chat_id)
    actor_role = await _get_chup_actor_role(context.bot, chat_id, user, message)
    is_unchup_cmd = bool((message.text or "").strip().lower().startswith("/unchup"))

    if actor_role == "member":
        await _enqueue_if_locked(message, context)
        raise ApplicationHandlerStop

    is_anon_admin = bool(
        actor_role == "admin"
        and getattr(message, "sender_chat", None) is not None
        and int(message.sender_chat.id) == chat_id
    )
    actor_display_name = (
        (message.chat.title or "Group Admin")
        if is_anon_admin
        else (user.first_name or user.full_name or "Admin")
    )
    actor_link = (
        f"<b>{html.escape(actor_display_name)}</b>"
        if is_anon_admin
        else f'<a href="tg://user?id={user.id}">{html.escape(actor_display_name)}</a>'
    )

    await _ensure_cache()
    reply = _get_real_reply(message)

    # 1. Anonymous group sender lock check
    if (
        not (context.args or [])
        and reply is not None
        and reply.sender_chat is not None
        and int(reply.sender_chat.id) == chat_id
        and (chat_id, chat_id) in _LOCKED
    ):
        anon_meta = _META.get((chat_id, chat_id)) or {}
        anon_lock_role = _normalize_chup_role(anon_meta.get("locked_by_role"), anon_meta.get("locked_by"))
        if not _can_actor_unmute_chup(actor_role, anon_lock_role):
            from app.handlers.owner_mute_guard import build_owner_mute_restricted_notice
            await message.reply_text(
                build_owner_mute_restricted_notice(chat_id, message.chat.title or "This group"),
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        await _clear_chup_lock(chat_id, chat_id)
        await message.reply_text(
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
            "🔊 𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
            f"👥 <b>Group:</b> {html.escape(message.chat.title or 'This group')}\n"
            f"🛡 Unmuted by: {actor_link}\n"
            "<blockquote>🎉 Welcome back!</blockquote>\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    # 2. Resolve target user / bot
    target, problem = await _get_target(update, context, allow_bots=True)
    if target is None:
        # For non-bot-owner running `/unmute` without matching a chup target, allow personal_mute handler if needed
        if actor_role != "bot_owner" and not is_unchup_cmd:
            return
        if problem == "ambiguous":
            text = "⚠️ <b>Multiple users match this name.</b>\nPlease specify the exact <code>@username</code> or numeric user ID."
        elif problem == "not_found":
            text = "⚠️ <b>Target user not found.</b>\nPlease verify the username or user ID and try again."
        else:
            text = "ℹ️ <b>Usage:</b> <code>/unmute @username</code> or <code>/unmute USER_ID</code>"
        await message.reply_text(text, parse_mode="HTML")
        raise ApplicationHandlerStop

    target_id = int(target.id)
    key = (chat_id, target_id)
    t_name = getattr(target, "first_name", None) or getattr(target, "username", None) or "User"

    # 3. If target HAS an active `/chup` lock -> enforce 3-tier unmute hierarchy!
    if key in _LOCKED:
        meta = _META.get(key) or {}
        lock_role = _normalize_chup_role(meta.get("locked_by_role"), meta.get("locked_by"))
        locker_id = int(meta.get("locked_by") or 0)

        if not _can_actor_unmute_chup(actor_role, lock_role):
            if lock_role == "bot_owner":
                from app.handlers.owner_mute_guard import build_owner_mute_restricted_notice
                await message.reply_text(
                    build_owner_mute_restricted_notice(target_id, t_name),
                    parse_mode="HTML",
                )
            else:
                await message.reply_text(
                    _build_group_owner_chup_protected_notice(target_id, t_name, locker_id),
                    parse_mode="HTML",
                )
            raise ApplicationHandlerStop

        await _clear_chup_lock(chat_id, target_id)
        from app.handlers.personal_mute import _drop_personal_mute_cache_key
        _drop_personal_mute_cache_key(chat_id, target_id)
        if not is_unchup_cmd:
            try:
                from app.services.moderation_shield import unmute_user_across_all_systems
                await unmute_user_across_all_systems(
                    context.bot,
                    chat_id,
                    target_id,
                    bot_data=getattr(context.application, "bot_data", None),
                )
            except Exception:
                pass

        await message.reply_text(
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
            "🔊 𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
            "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
            "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
            f"{'🤖 Bot' if getattr(target, 'is_bot', False) else '👤 User'}: <a href=\"tg://user?id={target_id}\">{html.escape(t_name)}</a>\n"
            f"🛡 Unmuted by: {actor_link}\n"
            "<blockquote>🎉 Welcome back!</blockquote>\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

    # 4. Target is NOT `/chup`-locked:
    #    - For non-bot-owners running `/unmute`, let `group=-10` (`personal_mute`) handle normal `/mute` records!
    if actor_role != "bot_owner":
        if is_unchup_cmd:
            await message.reply_text(
                f'✨ <a href="tg://user?id={target_id}">{html.escape(t_name)}</a> is not /chup muted.',
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        return

    # Bot Owner native-lock / personal-mute restoration path (preserved 100% identically!)
    async with __import__("app.db.session", fromlist=["SessionLocal"]).SessionLocal() as session:
        mute_row = await session.get(
            GroupPersonalMute,
            {"chat_id": chat_id, "user_id": target_id},
        )

        if mute_row is not None and mute_row.native_lock:
            if mute_row.admin_permissions:
                restored = await _restore_saved_admin(
                    context.bot,
                    chat_id,
                    target_id,
                    mute_row.admin_permissions,
                )
                if not restored:
                    await message.reply_text(
                        "⚠️ Couldn't restore this user's original admin permissions. "
                        "The mute record has been preserved."
                    )
                    raise ApplicationHandlerStop

            elif mute_row.member_permissions:
                restored = await _restore_saved_member(
                    context.bot,
                    chat_id,
                    target_id,
                    mute_row.member_permissions,
                )
                if not restored:
                    await message.reply_text(
                        "⚠️ Couldn't restore this member's original Telegram permissions. "
                        "The mute record has been preserved."
                    )
                    raise ApplicationHandlerStop

            else:
                await message.reply_text(
                    "⚠️ Original permissions were not saved for this mute record. "
                    "The record has been preserved; permissions were not changed."
                )
                raise ApplicationHandlerStop

            await session.delete(mute_row)
            await session.commit()

            from app.handlers.personal_mute import _drop_personal_mute_cache_key
            _drop_personal_mute_cache_key(chat_id, target_id)

            await message.reply_text(
                "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
                "🔊 𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
                "ᴛᴇʟᴇɢʀᴀᴍ ᴘᴇʀᴍɪssɪᴏɴs ʀᴇsᴛᴏʀᴇᴅ\n"
                "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
                f"{'🤖 Bot' if getattr(target, 'is_bot', False) else '👤 User'}: <a href=\"tg://user?id={target_id}\">{html.escape(t_name)}</a>\n"
                f"🛡 Unmuted by: {actor_link}\n"
                "<blockquote>🎉 Welcome back!</blockquote>\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop

    if mute_row is not None:
        return

    # Bot Owner `/unmute` also sweeps Bio-Link, Ban-Words, Spam, Captcha, Smart AI & Telegram native restricted mutes!
    if not is_unchup_cmd:
        aux_unmuted = False
        try:
            from app.services.moderation_shield import unmute_user_across_all_systems
            aux_unmuted, _ = await unmute_user_across_all_systems(
                context.bot,
                chat_id,
                target_id,
                bot_data=getattr(context.application, "bot_data", None),
            )
        except Exception:
            aux_unmuted = False
        if aux_unmuted:
            await message.reply_text(
                "✿ ˚ ✧ ☼ ✧ ˚ ✿\n"
                "🔊 𝓤𝓷𝓶𝓾𝓽𝓮𝓭 🔊\n"
                "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
                "✿ ˚ ✧ ☼ ✧ ˚ ✿\n\n"
                f"{'🤖 Bot' if getattr(target, 'is_bot', False) else '👤 User'}: <a href=\"tg://user?id={target_id}\">{html.escape(t_name)}</a>\n"
                f"🛡 Unmuted by: {actor_link}\n"
                "<blockquote>🎉 Welcome back!</blockquote>\n"
                "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop

    await message.reply_text(
        f'✨ <a href="tg://user?id={target_id}">{html.escape(t_name)}</a> is not muted.',
        parse_mode="HTML",
    )
    raise ApplicationHandlerStop


async def handle_unmuteall_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Owner-only bulk release of all Elisha-recorded /mute and /chup locks."""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if user is None or message is None or chat is None:
        return
    if (not _elisha_is_owner(user.id)):
        await message.reply_text("⛔ Only the bot owner can use /unmuteall.")
        return
    if chat.type not in ("group", "supergroup"):
        await message.reply_text("Use /unmuteall inside the group.")
        return

    from app.db.session import SessionLocal
    from sqlalchemy import select
    from app.handlers.personal_mute import (
        _drop_personal_mute_cache_key,
        GroupPersonalMute,
    )

    chat_id = int(chat.id)
    restored = 0
    removed_records = 0
    failed = 0

    async with SessionLocal() as session:
        result = await session.execute(
            select(GroupPersonalMute).where(GroupPersonalMute.chat_id == chat_id)
        )
        mute_rows = list(result.scalars().all())

        for row in mute_rows:
            target_id = int(row.user_id)
            if _elisha_is_owner(target_id):
                continue

            if row.native_lock:
                if row.admin_permissions:
                    ok = await _restore_saved_admin(
                        context.bot, chat_id, target_id, row.admin_permissions
                    )
                elif row.member_permissions:
                    ok = await _restore_saved_member(
                        context.bot, chat_id, target_id, row.member_permissions
                    )
                else:
                    failed += 1
                    continue
                if not ok:
                    failed += 1
                    continue
                restored += 1

            await session.delete(row)
            removed_records += 1
            _drop_personal_mute_cache_key(chat_id, target_id)

        await session.commit()

    await _ensure_cache()
    async with engine.begin() as conn:
        await _ensure_chup_table_and_columns(conn)
        result = await conn.exec_driver_sql(
            f"SELECT user_id FROM {_TABLE} WHERE chat_id = ?", (chat_id,)
        )
        chup_ids = [int(row[0]) for row in result.fetchall()]
        await conn.exec_driver_sql(
            f"DELETE FROM {_TABLE} WHERE chat_id = ?", (chat_id,)
        )
    for target_id in chup_ids:
        key = (chat_id, target_id)
        _LOCKED.discard(key)
        _EXPIRIES.pop(key, None)
        _META.pop(key, None)
    _rebuild_locked_chats()
    if chup_ids:
        _request_chup_cloud_sync("chup_unmuteall")
    removed_records += len(chup_ids)

    await message.reply_text(
        "🔊 <b>UNMUTE ALL COMPLETE</b>\n\n"
        f"👥 Personal mute records cleared: <b>{removed_records - len(chup_ids)}</b>\n"
        f"🤐 /Chup locks cleared: <b>{len(chup_ids)}</b>\n"
        f"🔓 Telegram permissions restored: <b>{restored}</b>\n"
        f"⚠️ Records kept because restore failed/was unsafe: <b>{failed}</b>\n\n"
        "Only Elisha-recorded mute entries in this group were processed.",
        parse_mode="HTML",
    )


_CHUP_DELETE_SEMAPHORE = asyncio.Semaphore(20)


async def _delete_chup_locked_message(bot, chat_id: int, message_id: int) -> None:
    async with _CHUP_DELETE_SEMAPHORE:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            err = str(exc).lower()
            if (
                "message to delete not found" not in err
                and "message can't be deleted" not in err
                and "chat_admin_required" not in err
                and "chat_write_forbidden" not in err
            ):
                print(
                    f"CHUP_DELETE_FAILED chat={chat_id} "
                    f"message={message_id} error={exc!r}",
                    flush=True,
                )


async def handle_chup_locked_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Fast auto-delete for /chup-locked users (Total Silence pattern)."""
    message = update.effective_message
    if message is None:
        return
    chat = message.chat
    if chat is None or chat.type not in ("group", "supergroup"):
        return

    chat_id = int(chat.id)
    anonymous_sender = (
        message.sender_chat is not None
        and int(message.sender_chat.id) == chat_id
    )

    await _ensure_cache()
    if chat_id not in _LOCKED_CHATS:
        return

    own_bot_id = int(getattr(context.bot, "id", 0) or 0)
    user_id: int | None = None
    if anonymous_sender:
        if (chat_id, chat_id) in _LOCKED:
            user_id = chat_id
    else:
        cand_ids = []
        if message.from_user is not None:
            cand_ids.append(int(message.from_user.id))
        via_b = getattr(message, "via_bot", None)
        if via_b is not None and getattr(via_b, "id", None):
            cand_ids.append(int(via_b.id))
        for cid_u in cand_ids:
            if cid_u == own_bot_id or _elisha_is_owner(cid_u):
                continue
            if (chat_id, cid_u) in _LOCKED:
                user_id = cid_u
                break

    if user_id is None:
        return
    key = (chat_id, user_id)

    exp_dt = _EXPIRIES.get(key)
    if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
        await _release_expired_lock(context.application, chat_id, user_id, send_notice=True)
        return

    try:
        context.application.create_task(
            _delete_chup_locked_message(
                context.bot,
                chat_id,
                int(message.message_id),
            ),
            update=update,
            name=f"chup-delete-{chat_id}-{message.message_id}",
        )
    except Exception as exc:
        print(
            f"CHUP_TASK_FAILED chat={chat_id} "
            f"message={message.message_id} error={exc!r}",
            flush=True,
        )
        return

    raise ApplicationHandlerStop

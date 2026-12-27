# -*- coding: utf-8 -*-
"""ELISHA Signature Join Request Dossier & Invite Link Analytics Pro (v106.3).

100% original ELISHA editorial dossier design (dual native Telegram `<blockquote>` cards):
- APPLICANT CARD  : Clickable Name, @username, copyable User ID, Premium/Lang/Visit badges, Bio.
- INVITE SOURCE   : Custom Link Name / Primary / Revoked badge, Exact URL, Creator Admin
                    (Clickable Name + @username + ID), and Total Members Added via THIS Link
                    (Hybrid Live MTProto historical `usage` + Persistent SQLite `invite_link_stats.db`),
                    plus Member Limit (`X / Y`), Waiting Queue, and Created/Expiry dates.
- TELEMETRY STRIP : Live Auto-DM delivery status + exact speed in milliseconds (`⚡ Delivered · 32ms`) + IST time.
- ACTION BAR      : [ ✅ Accept ] [ ❌ Reject ] / [ 🚫 Ban & Block ] [ 📈 Link Report ]
                    Auto-colored by v102.3 Premium UI + live cross-DM sync across Owner & `/autodmapprove` users.
- `/linkstats`    : Signature Invite Link Leaderboard showing every admin's link reach.
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
)

logger = logging.getLogger("elisha.joinreq_intel_pro")

ROOT_DIR = Path(__file__).resolve().parents[2]
DB_PATH = ROOT_DIR / "data" / "invite_link_stats.db"
IST = ZoneInfo("Asia/Kolkata")
HTML = ParseMode.HTML

_DB_LOCK = threading.RLock()
_DB_READY = False
_DECISION_LOCKS: dict[str, asyncio.Lock] = {}

_MEMBER_COUNT_CACHE: dict[int, tuple[float, int]] = {}
_MTPROTO_INV_CACHE: dict[tuple[int, str], tuple[float, dict[str, Any]]] = {}
_ADMIN_ENTITY_PRIMING: dict[int, float] = {}

# ==============================================================================
# ULTRA-LOW-LATENCY WARM KEEP-ALIVE DM BLASTER (ZERO COLD TLS HANDSHAKE!)
# ==============================================================================
_BLASTER_CLIENT: Any = None
_BLASTER_TOKEN: str = ""
_BLASTER_KEEPALIVE_TASK: asyncio.Task | None = None


def _ensure_blaster_client(bot_token: str) -> Any:
    global _BLASTER_CLIENT, _BLASTER_TOKEN
    if not bot_token:
        return None
    if _BLASTER_CLIENT is not None and _BLASTER_TOKEN == bot_token:
        return _BLASTER_CLIENT
    try:
        import httpx
        # ELISHA_DIRECT_FIRE_V108: Tuned persistent pool & fast timeouts
        limits = httpx.Limits(max_connections=32, max_keepalive_connections=16, keepalive_expiry=45.0)
        try:
            import h2  # noqa: F401
            use_h2 = True
        except Exception:
            use_h2 = False
        _BLASTER_CLIENT = httpx.AsyncClient(
            base_url=f"https://api.telegram.org/bot{bot_token}",
            http2=use_h2,
            limits=limits,
            timeout=httpx.Timeout(connect=2.5, read=5.0, write=3.0, pool=1.5),
        )
        _BLASTER_TOKEN = bot_token
        return _BLASTER_CLIENT
    except Exception as exc:
        logger.debug("Blaster httpx init skipped: %s", exc)
        return None


async def _blaster_keepalive_loop(bot_token: str) -> None:
    """Ping Telegram `getMe` every 15s so TCP+TLS socket to api.telegram.org NEVER goes cold!"""
    cli = _ensure_blaster_client(bot_token)
    if cli is None:
        return
    while True:
        with contextlib.suppress(Exception):
            await cli.get("/getMe")
        await asyncio.sleep(15.0)


def start_dm_blaster_keepalive(bot_token: str) -> None:
    global _BLASTER_KEEPALIVE_TASK
    if not bot_token:
        return
    _ensure_blaster_client(bot_token)
    if _BLASTER_KEEPALIVE_TASK is not None and not _BLASTER_KEEPALIVE_TASK.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _BLASTER_KEEPALIVE_TASK = loop.create_task(_blaster_keepalive_loop(bot_token))
    except RuntimeError:
        pass


async def blast_joinreq_dm_fast(
    bot: Any,
    *,
    chat_id: int,
    text: str,
    reply_markup: Any | None = None,
) -> tuple[bool, int | None, str, float]:
    """Fire join-request DM directly over pre-warmed persistent TCP/TLS socket to api.telegram.org.

    Returns `(delivered, message_id, error_detail, retry_after_sec)`.
    """
    token = str(getattr(bot, "token", "") or "").strip()
    cli = _ensure_blaster_client(token)
    if cli is not None:
        start_dm_blaster_keepalive(token)
        payload: dict[str, Any] = {
            "chat_id": int(chat_id),
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            if hasattr(reply_markup, "to_dict"):
                payload["reply_markup"] = reply_markup.to_dict()
            elif isinstance(reply_markup, dict):
                payload["reply_markup"] = reply_markup
        for _attempt in range(2):
            try:
                resp = await cli.post("/sendMessage", json=payload)
                data = resp.json()
                if data.get("ok"):
                    mid = int((data.get("result") or {}).get("message_id") or 0) or None
                    return True, mid, "", 0.0
                desc = str(data.get("description") or f"HTTP {resp.status_code}")
                code = int(data.get("error_code") or resp.status_code)
                params = data.get("parameters") or {}
                ra = float(params.get("retry_after") or 0.0)
                if code == 429 and ra > 0:
                    return False, None, f"RetryAfter: {desc}", ra
                prefix = "Forbidden" if code == 403 else ("BadRequest" if code == 400 else f"TG{code}")
                return False, None, f"{prefix}: {desc}"[:180], 0.0
            except Exception as exc:
                if _attempt == 0:
                    logger.debug("Blaster stale-socket retry: %s", exc)
                    continue
                logger.debug("Blaster fast POST fallback: %s", exc)

    # Safe fallback to standard PTB send_message if httpx unavailable or transport hiccup
    try:
        m = await bot.send_message(
            chat_id=int(chat_id),
            text=text,
            parse_mode="HTML",
            reply_markup=reply_markup,
        )
        return True, int(getattr(m, "message_id", 0) or 0) or None, "", 0.0
    except Exception as exc:
        ra = float(getattr(exc, "retry_after", 0.0) or 0.0)
        return False, None, f"{type(exc).__name__}: {exc}"[:180], ra


# ==============================================================================
# AUTHORIZATION & LOCK HELPERS
# ==============================================================================

def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _get_all_approver_ids() -> set[int]:
    try:
        from app.services.guard_multi_approver import get_all_guard_recipient_ids
        return {int(x) for x in get_all_guard_recipient_ids()}
    except Exception:
        return _get_owner_ids()


def _is_authorized_approver(user_id: int) -> bool:
    uid = int(user_id)
    if uid in _get_owner_ids():
        return True
    return uid in _get_all_approver_ids()


def _get_decision_lock(token: str) -> asyncio.Lock:
    lk = _DECISION_LOCKS.get(token)
    if lk is None:
        if len(_DECISION_LOCKS) > 500:
            for k in list(_DECISION_LOCKS.keys())[:200]:
                if not _DECISION_LOCKS[k].locked():
                    _DECISION_LOCKS.pop(k, None)
        lk = asyncio.Lock()
        _DECISION_LOCKS[token] = lk
    return lk


# ==============================================================================
# PERSISTENT SQLITE TRACKER (`data/invite_link_stats.db` — AUTO-SYNCED BY VAULT)
# ==============================================================================

def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    return con


def init_invite_stats_db() -> None:
    global _DB_READY
    if _DB_READY:
        return
    with _DB_LOCK:
        if _DB_READY:
            return
        con = _conn()
        try:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS invite_links (
                    chat_id          INTEGER NOT NULL,
                    link_key         TEXT    NOT NULL,
                    chat_title       TEXT    DEFAULT '',
                    invite_url       TEXT    DEFAULT '',
                    link_name        TEXT    DEFAULT '',
                    is_primary       INTEGER DEFAULT 0,
                    is_revoked       INTEGER DEFAULT 0,
                    creator_id       INTEGER DEFAULT 0,
                    creator_name     TEXT    DEFAULT '',
                    creator_username TEXT    DEFAULT '',
                    total_requests   INTEGER DEFAULT 0,
                    total_approved   INTEGER DEFAULT 0,
                    total_declined   INTEGER DEFAULT 0,
                    total_banned     INTEGER DEFAULT 0,
                    mtproto_usage    INTEGER DEFAULT -1,
                    pending_count    INTEGER DEFAULT -1,
                    member_limit     INTEGER DEFAULT 0,
                    created_ts       INTEGER DEFAULT 0,
                    expire_ts        INTEGER DEFAULT 0,
                    last_seen_ts     INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, link_key)
                );

                CREATE TABLE IF NOT EXISTS link_joined_users (
                    chat_id   INTEGER NOT NULL,
                    link_key  TEXT    NOT NULL,
                    user_id   INTEGER NOT NULL,
                    joined_ts INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, link_key, user_id)
                );

                CREATE TABLE IF NOT EXISTS join_request_history (
                    chat_id     INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    req_count   INTEGER DEFAULT 1,
                    last_req_ts INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS joinreq_cards (
                    token       TEXT    PRIMARY KEY,
                    chat_id     INTEGER NOT NULL,
                    chat_title  TEXT    DEFAULT '',
                    user_id     INTEGER NOT NULL,
                    user_name   TEXT    DEFAULT '',
                    link_key    TEXT    DEFAULT '',
                    base_html   TEXT    NOT NULL,
                    decision    TEXT    DEFAULT '',
                    decided_by  TEXT    DEFAULT '',
                    created_ts  INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS joinreq_card_msgs (
                    token       TEXT    NOT NULL,
                    dm_chat_id  INTEGER NOT NULL,
                    dm_msg_id   INTEGER NOT NULL,
                    PRIMARY KEY (token, dm_chat_id)
                );

                CREATE INDEX IF NOT EXISTS idx_inv_chat ON invite_links (chat_id, last_seen_ts DESC);
                CREATE INDEX IF NOT EXISTS idx_cards_ts ON joinreq_cards (created_ts);
                """
            )
            con.commit()
            _DB_READY = True
        finally:
            con.close()


def _normalize_link_key(url: str | None) -> str:
    s = str(url or "").strip()
    if not s:
        return "__direct__"
    return s.rstrip(".…").strip()[:120]


def _ts_to_int(dt_val: Any) -> int:
    if dt_val is None:
        return 0
    if isinstance(dt_val, (int, float)):
        return int(dt_val)
    if isinstance(dt_val, datetime):
        return int(dt_val.timestamp())
    return 0


def _db_record_request_and_get_stats(
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    link_info: dict[str, Any],
) -> dict[str, Any]:
    init_invite_stats_db()
    now = int(time.time())
    lk = str(link_info["link_key"])

    with _DB_LOCK:
        con = _conn()
        try:
            row_h = con.execute(
                "SELECT req_count FROM join_request_history WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            ).fetchone()
            prev_reqs = int(row_h["req_count"]) if row_h else 0
            con.execute(
                """
                INSERT INTO join_request_history (chat_id, user_id, req_count, last_req_ts)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    req_count = req_count + 1,
                    last_req_ts = excluded.last_req_ts
                """,
                (int(chat_id), int(user_id), now),
            )

            existing = con.execute(
                "SELECT * FROM invite_links WHERE chat_id=? AND link_key=?",
                (int(chat_id), lk),
            ).fetchone()
            if existing is None and lk != "__direct__" and len(lk) >= 16:
                existing = con.execute(
                    "SELECT * FROM invite_links WHERE chat_id=? AND (link_key LIKE ? OR ? LIKE link_key || '%')",
                    (int(chat_id), lk + "%", lk),
                ).fetchone()
                if existing is not None:
                    lk = str(existing["link_key"])

            mt_usage = int(link_info.get("mtproto_usage", -1))
            pend = int(link_info.get("pending_count", -1))
            m_limit = int(link_info.get("member_limit", 0))
            c_ts = int(link_info.get("created_ts", 0))
            e_ts = int(link_info.get("expire_ts", 0))

            if existing is None:
                con.execute(
                    """
                    INSERT INTO invite_links (
                        chat_id, link_key, chat_title, invite_url, link_name,
                        is_primary, is_revoked, creator_id, creator_name, creator_username,
                        total_requests, total_approved, total_declined, total_banned,
                        mtproto_usage, pending_count, member_limit, created_ts, expire_ts, last_seen_ts
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 0, 0, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(chat_id), lk, chat_title[:120],
                        str(link_info.get("invite_url") or ""),
                        str(link_info.get("link_name") or ""),
                        int(bool(link_info.get("is_primary"))),
                        int(bool(link_info.get("is_revoked"))),
                        int(link_info.get("creator_id") or 0),
                        str(link_info.get("creator_name") or ""),
                        str(link_info.get("creator_username") or ""),
                        mt_usage, pend, m_limit, c_ts, e_ts, now,
                    ),
                )
            else:
                best_url = str(link_info.get("invite_url") or existing["invite_url"] or "")
                if len(str(existing["invite_url"] or "")) > len(best_url) and not str(existing["invite_url"]).endswith("..."):
                    best_url = str(existing["invite_url"])
                best_mt = mt_usage if mt_usage >= 0 else int(existing["mtproto_usage"])
                best_pend = pend if pend >= 0 else int(existing["pending_count"])
                best_cts = c_ts if c_ts > 0 else int(existing["created_ts"])
                best_ets = e_ts if e_ts > 0 else int(existing["expire_ts"])
                best_lim = m_limit if m_limit > 0 else int(existing["member_limit"])

                con.execute(
                    """
                    UPDATE invite_links SET
                        chat_title = ?,
                        invite_url = ?,
                        link_name = CASE WHEN ? != '' THEN ? ELSE link_name END,
                        is_primary = ?,
                        is_revoked = ?,
                        creator_id = CASE WHEN ? > 0 THEN ? ELSE creator_id END,
                        creator_name = CASE WHEN ? != '' THEN ? ELSE creator_name END,
                        creator_username = CASE WHEN ? != '' THEN ? ELSE creator_username END,
                        total_requests = total_requests + 1,
                        mtproto_usage = ?,
                        pending_count = ?,
                        member_limit = ?,
                        created_ts = ?,
                        expire_ts = ?,
                        last_seen_ts = ?
                    WHERE chat_id=? AND link_key=?
                    """,
                    (
                        chat_title[:120], best_url,
                        str(link_info.get("link_name") or ""), str(link_info.get("link_name") or ""),
                        int(bool(link_info.get("is_primary"))),
                        int(bool(link_info.get("is_revoked"))),
                        int(link_info.get("creator_id") or 0), int(link_info.get("creator_id") or 0),
                        str(link_info.get("creator_name") or ""), str(link_info.get("creator_name") or ""),
                        str(link_info.get("creator_username") or ""), str(link_info.get("creator_username") or ""),
                        best_mt, best_pend, best_lim, best_cts, best_ets, now,
                        int(chat_id), lk,
                    ),
                )

            con.commit()
            row = con.execute(
                "SELECT * FROM invite_links WHERE chat_id=? AND link_key=?",
                (int(chat_id), lk),
            ).fetchone()
            j_row = con.execute(
                "SELECT COUNT(*) AS c FROM link_joined_users WHERE chat_id=? AND link_key=?",
                (int(chat_id), lk),
            ).fetchone()
            unique_joined = int(j_row["c"]) if j_row else 0
            return {
                "link_key": lk,
                "prev_requests": prev_reqs,
                "total_requests": int(row["total_requests"]) if row else 1,
                "total_approved": int(row["total_approved"]) if row else 0,
                "unique_joined": unique_joined,
                "mtproto_usage": int(row["mtproto_usage"]) if row else -1,
                "pending_count": int(row["pending_count"]) if row else -1,
                "member_limit": int(row["member_limit"]) if row else 0,
                "created_ts": int(row["created_ts"]) if row else 0,
                "expire_ts": int(row["expire_ts"]) if row else 0,
                "invite_url": str(row["invite_url"]) if row else str(link_info.get("invite_url") or ""),
            }
        finally:
            con.close()


def _db_record_member_join(
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    link_key: str,
    link_meta: dict[str, Any] | None = None,
    from_button: bool = False,
) -> None:
    init_invite_stats_db()
    now = int(time.time())
    lk = str(link_key or "__direct__")
    with _DB_LOCK:
        con = _conn()
        try:
            if lk != "__direct__" and len(lk) >= 16:
                ex = con.execute(
                    "SELECT link_key FROM invite_links WHERE chat_id=? AND (link_key=? OR link_key LIKE ? OR ? LIKE link_key || '%')",
                    (int(chat_id), lk, lk + "%", lk),
                ).fetchone()
                if ex is not None:
                    lk = str(ex["link_key"])

            cur = con.execute(
                "INSERT OR IGNORE INTO link_joined_users (chat_id, link_key, user_id, joined_ts) VALUES (?, ?, ?, ?)",
                (int(chat_id), lk, int(user_id), now),
            )
            inserted = cur.rowcount > 0

            ex_row = con.execute(
                "SELECT mtproto_usage FROM invite_links WHERE chat_id=? AND link_key=?",
                (int(chat_id), lk),
            ).fetchone()
            if ex_row is None and link_meta is not None:
                con.execute(
                    """
                    INSERT INTO invite_links (
                        chat_id, link_key, chat_title, invite_url, link_name,
                        is_primary, is_revoked, creator_id, creator_name, creator_username,
                        total_requests, total_approved, total_declined, total_banned,
                        mtproto_usage, pending_count, member_limit, created_ts, expire_ts, last_seen_ts
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0, 0, -1, ?, ?, 0, ?, ?)
                    """,
                    (
                        int(chat_id), lk, chat_title[:120],
                        str(link_meta.get("invite_url") or ""),
                        str(link_meta.get("link_name") or ""),
                        int(bool(link_meta.get("is_primary"))),
                        int(bool(link_meta.get("is_revoked"))),
                        int(link_meta.get("creator_id") or 0),
                        str(link_meta.get("creator_name") or ""),
                        str(link_meta.get("creator_username") or ""),
                        1 if inserted else 0,
                        int(link_meta.get("pending_count", -1)),
                        int(link_meta.get("member_limit", 0)),
                        int(link_meta.get("expire_ts", 0)),
                        now,
                    ),
                )
            elif ex_row is not None and inserted:
                con.execute(
                    """
                    UPDATE invite_links SET
                        total_approved = total_approved + 1,
                        mtproto_usage = CASE WHEN mtproto_usage >= 0 THEN mtproto_usage + 1 ELSE mtproto_usage END,
                        last_seen_ts = ?
                    WHERE chat_id=? AND link_key=?
                    """,
                    (now, int(chat_id), lk),
                )
            con.commit()
        finally:
            con.close()


def _db_record_decision(token: str, decision: str, decided_by: str) -> None:
    init_invite_stats_db()
    with _DB_LOCK:
        con = _conn()
        try:
            row = con.execute("SELECT chat_id, link_key FROM joinreq_cards WHERE token=?", (token,)).fetchone()
            con.execute(
                "UPDATE joinreq_cards SET decision=?, decided_by=? WHERE token=?",
                (decision, decided_by, token),
            )
            if row and row["link_key"]:
                cid, lk = int(row["chat_id"]), str(row["link_key"])
                if decision == "rejected":
                    con.execute("UPDATE invite_links SET total_declined = total_declined + 1 WHERE chat_id=? AND link_key=?", (cid, lk))
                elif decision == "banned":
                    con.execute("UPDATE invite_links SET total_banned = total_banned + 1 WHERE chat_id=? AND link_key=?", (cid, lk))
            con.commit()
        finally:
            con.close()


def _db_save_card(
    *,
    token: str,
    chat_id: int,
    chat_title: str,
    user_id: int,
    user_name: str,
    link_key: str,
    base_html: str,
    sent_msgs: list[tuple[int, int]],
) -> None:
    init_invite_stats_db()
    now = int(time.time())
    with _DB_LOCK:
        con = _conn()
        try:
            con.execute(
                """
                INSERT OR REPLACE INTO joinreq_cards
                (token, chat_id, chat_title, user_id, user_name, link_key, base_html, decision, decided_by, created_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, '', '', ?)
                """,
                (token, int(chat_id), chat_title[:120], int(user_id), user_name[:120], link_key, base_html, now),
            )
            for dm_cid, dm_mid in sent_msgs:
                con.execute(
                    "INSERT OR REPLACE INTO joinreq_card_msgs (token, dm_chat_id, dm_msg_id) VALUES (?, ?, ?)",
                    (token, int(dm_cid), int(dm_mid)),
                )
            cutoff = now - (14 * 86400)
            con.execute("DELETE FROM joinreq_card_msgs WHERE token IN (SELECT token FROM joinreq_cards WHERE created_ts < ?)", (cutoff,))
            con.execute("DELETE FROM joinreq_cards WHERE created_ts < ?", (cutoff,))
            con.commit()
        finally:
            con.close()


def _db_get_card(token: str) -> tuple[dict[str, Any] | None, list[tuple[int, int]]]:
    init_invite_stats_db()
    with _DB_LOCK:
        con = _conn()
        try:
            row = con.execute("SELECT * FROM joinreq_cards WHERE token=?", (token,)).fetchone()
            if not row:
                return None, []
            msgs = con.execute("SELECT dm_chat_id, dm_msg_id FROM joinreq_card_msgs WHERE token=?", (token,)).fetchall()
            return dict(row), [(int(r["dm_chat_id"]), int(r["dm_msg_id"])) for r in msgs]
        finally:
            con.close()



# ==============================================================================
# ELISHA_CONFIRM_25S_V119 - LIVE 25s CONFIRMATION EDIT ON JOIN DOSSIER
# ==============================================================================

_PENDING_CONFIRM_25S: dict[tuple[int, int], dict[str, Any]] = {}


def _pretty_confirm_fail_reason(bucket: str, reason: str) -> str:
    b = str(bucket or "").strip().lower()
    raw = str(reason or "").strip()
    label_map = {
        "blocked": "User blocked the bot",
        "deactivated": "User account deactivated/deleted",
        "bot_applicant": "Applicant is a bot",
        "race_or_closed": "Join request closed/expired",
        "invalid_peer": "DM unavailable / privacy restricted",
        "rate_limit": "Telegram rate limit (429)",
        "auth": "Bot token / auth error",
        "network": "Network timeout reaching Telegram",
    }
    base = label_map.get(b, "")
    if raw:
        clean_raw = raw.replace("\n", " ").strip()
        if base and base.lower() not in clean_raw.lower():
            out = f"{base} ({clean_raw})"
        else:
            out = clean_raw
    else:
        out = base or "Delivery failed (unknown error)"
    return out[:125]


def _fmt_confirm_25s_line(payload: dict[str, Any]) -> str:
    confirmed = bool(payload.get("confirmed"))
    status = str(payload.get("status") or "").strip().lower()
    pinned = bool(payload.get("pinned"))
    dm_ms = payload.get("dm_ms")
    elapsed_sec = payload.get("elapsed_sec")
    bucket = str(payload.get("bucket") or "")
    reason = str(payload.get("reason") or "")

    if confirmed:
        if status == "started":
            el_s = f" (<code>{int(elapsed_sec)}s</code>)" if elapsed_sec else ""
            return f"✅ <b>25s Confirm:</b> Confirmed · User Started Bot{el_s}"
        ms_s = f" (<code>{int(dm_ms)}ms</code>)" if dm_ms is not None and int(dm_ms) >= 0 else ""
        if status == "delivered_pinned" or pinned:
            return f"✅ <b>25s Confirm:</b> Confirmed · Reminder Delivered &amp; Pinned{ms_s}"
        return f"✅ <b>25s Confirm:</b> Confirmed · Reminder Delivered{ms_s}"

    pretty = _pretty_confirm_fail_reason(bucket, reason)
    return f"❌ <b>25s Confirm:</b> Failed · Reason: <i>{html.escape(pretty)}</i>"


def _inject_or_replace_confirm_25s(base_html: str, new_line: str, confirmed: bool | None = None, reason: str = "") -> str:
    import re as _re_c25

    out = base_html
    # Smart state flip: if initial Auto-DM line was still Pending (e.g. unverified Edge-Inline),
    # flip it to Delivered or Failed based on the actual 25s confirmation result!
    if confirmed is not None:
        pat_pending = _re_c25.compile(r"(?m)^⏳\s*<b>Auto-DM:</b>\s*Pending[^\n]*$")
        if pat_pending.search(out):
            if confirmed:
                out = pat_pending.sub("✅ <b>Auto-DM:</b> Delivered (Confirmed)", out, count=1)
            else:
                out = pat_pending.sub("⚠️ <b>Auto-DM:</b> Failed (Unconfirmed)", out, count=1)

    pat_existing = _re_c25.compile(r"(?m)^(?:⏳|✅|❌)\s*<b>25s Confirm:</b>.*$")
    if pat_existing.search(out):
        return pat_existing.sub(lambda _m: new_line, out, count=1)

    pat_autodm = _re_c25.compile(
        r"(?m)^((?:⚡|⏳|✅|⚠️)\s*<b>Auto-DM:</b>[^\n]*(?:\n<i>Error:[^\n]*</i>)?)"
    )
    if pat_autodm.search(out):
        return pat_autodm.sub(lambda m: f"{m.group(1)}\n{new_line}", out, count=1)

    return f"{out}\n{new_line}"


def _db_find_latest_card_for_user(
    chat_id: int,
    user_id: int,
    max_age_sec: int = 240,
) -> tuple[dict[str, Any] | None, list[tuple[int, int]]]:
    init_invite_stats_db()
    min_ts = int(time.time()) - int(max_age_sec)
    with _DB_LOCK:
        con = _conn()
        try:
            row = con.execute(
                "SELECT * FROM joinreq_cards WHERE chat_id=? AND user_id=? AND created_ts>=? ORDER BY created_ts DESC LIMIT 1",
                (int(chat_id), int(user_id), min_ts),
            ).fetchone()
            if not row:
                return None, []
            tok = str(row["token"])
            msgs = con.execute(
                "SELECT dm_chat_id, dm_msg_id FROM joinreq_card_msgs WHERE token=?",
                (tok,),
            ).fetchall()
            return dict(row), [(int(r["dm_chat_id"]), int(r["dm_msg_id"])) for r in msgs]
        finally:
            con.close()


def _db_update_card_base_html(token: str, new_base_html: str) -> None:
    init_invite_stats_db()
    with _DB_LOCK:
        con = _conn()
        try:
            con.execute(
                "UPDATE joinreq_cards SET base_html=? WHERE token=?",
                (str(new_base_html), str(token)),
            )
            con.commit()
        finally:
            con.close()


async def apply_edge_confirm_25s(payload: dict[str, Any], bot: Any) -> bool:
    try:
        chat_id = int(payload.get("chat_id") or 0)
        user_id = int(payload.get("user_id") or 0)
    except Exception:
        return False
    if not chat_id or not user_id:
        return False

    card: dict[str, Any] | None = None
    sent_msgs: list[tuple[int, int]] = []
    for _ in range(12):
        card, sent_msgs = await asyncio.to_thread(_db_find_latest_card_for_user, chat_id, user_id, 240)
        if card and sent_msgs:
            break
        await asyncio.sleep(0.5)

    if not card or not sent_msgs:
        now_t = time.time()
        _PENDING_CONFIRM_25S[(chat_id, user_id)] = {**payload, "_ts": now_t}
        if len(_PENDING_CONFIRM_25S) > 256:
            cutoff = now_t - 300.0
            for k in [k for k, v in _PENDING_CONFIRM_25S.items() if float(v.get("_ts") or 0) < cutoff]:
                _PENDING_CONFIRM_25S.pop(k, None)
        return True

    token = str(card.get("token") or "")
    old_html = str(card.get("base_html") or "")
    new_line = _fmt_confirm_25s_line(payload)
    _is_confirmed = bool(payload.get("confirmed"))
    _fail_reason = str(payload.get("reason") or "")
    # Smart rule: If the card ALREADY shows "✅ Auto-DM: Delivered · TG-Serverless" (real API ok:true),
    # keep Auto-DM as Delivered even if the 25s reminder failed because an admin accepted early!
    _was_pending = "<b>Auto-DM:</b> Pending" in old_html
    updated_base = _inject_or_replace_confirm_25s(
        old_html,
        new_line,
        confirmed=(_is_confirmed if _was_pending else None),
        reason=_fail_reason,
    )

    await asyncio.to_thread(_db_update_card_base_html, token, updated_base)

    decision = str(card.get("decision") or "").strip()
    decided_by = str(card.get("decided_by") or "").strip()
    edit_html = updated_base
    if decision:
        if "Decision:" not in edit_html and decision.lower() not in edit_html.lower():
            by_s = f" by <b>{html.escape(decided_by)}</b>" if decided_by else ""
            edit_html += f"\n\n📌 <b>Decision:</b> <b>{html.escape(decision.title())}</b>{by_s}"
        kb = _build_card_keyboard(token, int(chat_id), decided=True)
    else:
        kb = _build_card_keyboard(token, int(chat_id), decided=False)

    edited_any = False
    for dm_cid, dm_mid in sent_msgs:
        try:
            await bot.edit_message_text(
                chat_id=int(dm_cid),
                message_id=int(dm_mid),
                text=edit_html,
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            edited_any = True
        except Exception as exc:
            if "message is not modified" in str(exc).lower():
                edited_any = True
            else:
                logger.debug("25s confirm dossier edit failed cid=%s mid=%s: %s", dm_cid, dm_mid, exc)
    return edited_any


def _db_get_group_link_leaderboard(chat_id: int, limit: int = 10) -> tuple[str, list[dict[str, Any]]]:
    init_invite_stats_db()
    with _DB_LOCK:
        con = _conn()
        try:
            rows = con.execute(
                """
                SELECT il.*,
                       (SELECT COUNT(*) FROM link_joined_users lju
                        WHERE lju.chat_id = il.chat_id AND lju.link_key = il.link_key) AS tracked_joins
                FROM invite_links il
                WHERE il.chat_id = ?
                ORDER BY MAX(il.mtproto_usage, il.total_approved, tracked_joins) DESC, il.total_requests DESC
                LIMIT ?
                """,
                (int(chat_id), int(limit)),
            ).fetchall()
            title = str(rows[0]["chat_title"]) if rows and rows[0]["chat_title"] else str(chat_id)
            return title, [dict(r) for r in rows]
        finally:
            con.close()


def _db_get_tracked_groups(limit: int = 12) -> list[dict[str, Any]]:
    init_invite_stats_db()
    with _DB_LOCK:
        con = _conn()
        try:
            rows = con.execute(
                """
                SELECT chat_id, MAX(chat_title) AS chat_title,
                       COUNT(*) AS link_count,
                       SUM(total_requests) AS sum_req,
                       MAX(last_seen_ts) AS last_ts
                FROM invite_links
                GROUP BY chat_id
                ORDER BY last_ts DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            con.close()


# ==============================================================================
# LIVE TELEGRAM INTEL FETCHERS (BOT API + SAFE NON-CLONING TELETHON MTPROTO)
# ==============================================================================

async def _get_cached_group_member_count(bot: Any, chat_id: int) -> int | None:
    now = time.monotonic()
    c = _MEMBER_COUNT_CACHE.get(int(chat_id))
    if c and now < c[0]:
        return c[1]
    try:
        cnt = int(await asyncio.wait_for(bot.get_chat_member_count(int(chat_id)), timeout=2.5))
        _MEMBER_COUNT_CACHE[int(chat_id)] = (now + 60.0, cnt)
        if len(_MEMBER_COUNT_CACHE) > 300:
            _MEMBER_COUNT_CACHE.clear()
        return cnt
    except Exception:
        return None


def _borrow_live_telethon_client() -> Any | None:
    """Safely borrow an already-connected live Telethon client (ZERO .session cloning!)."""
    for mod_path, attr_names in (
        ("app.services.chatautomation_userbot", ("_client", "client")),
        ("app.services.telethon_resolver", ("_client",)),
        ("app.services.pdf_realtime_monitor", ("_client",)),
    ):
        try:
            mod = __import__(mod_path, fromlist=["*"])
            for an in attr_names:
                cli = getattr(mod, an, None)
                if cli is not None and cli.is_connected():
                    return cli
        except Exception:
            continue
    return None


async def _fetch_mtproto_invite_stats(
    chat_id: int,
    invite_url: str,
    creator_id: int = 0,
    creator_username: str = "",
    is_revoked: bool = False,
) -> dict[str, Any]:
    if not invite_url:
        return {}
    lk = _normalize_link_key(invite_url)
    now = time.monotonic()
    ck = (int(chat_id), lk)
    cached = _MTPROTO_INV_CACHE.get(ck)
    if cached and now < cached[0]:
        return dict(cached[1])

    cli = _borrow_live_telethon_client()
    if cli is None:
        return {}

    async def _query() -> dict[str, Any]:
        from telethon.tl.functions.messages import (
            GetExportedChatInviteRequest,
            GetExportedChatInvitesRequest,
        )
        peer = await cli.get_input_entity(int(chat_id))
        inv_obj = None

        if not invite_url.rstrip().endswith(("...", "…")):
            with contextlib.suppress(Exception):
                res = await cli(GetExportedChatInviteRequest(peer=peer, link=invite_url.strip()))
                inv_obj = getattr(res, "invite", None)

        if inv_obj is None and (creator_id > 0 or creator_username):
            prefix = invite_url.rstrip(".…").strip()
            adm_peer = None
            # 1) Try resolving admin by @username or cached ID
            for target in ([creator_username.lstrip("@")] if creator_username else []) + ([int(creator_id)] if creator_id > 0 else []):
                with contextlib.suppress(Exception):
                    adm_peer = await cli.get_input_entity(target)
                    if adm_peer is not None:
                        break
            # 2) If still uncached, fetch channel admins once (10m cache) to populate Telethon access_hash cache!
            if adm_peer is None:
                last_p = _ADMIN_ENTITY_PRIMING.get(int(chat_id), 0.0)
                if (time.monotonic() - last_p) > 600.0:
                    _ADMIN_ENTITY_PRIMING[int(chat_id)] = time.monotonic()
                    with contextlib.suppress(Exception):
                        from telethon.tl.types import ChannelParticipantsAdmins
                        admins = await cli.get_participants(peer, filter=ChannelParticipantsAdmins())
                        for adm in admins or []:
                            if creator_id > 0 and int(getattr(adm, "id", 0) or 0) == int(creator_id):
                                adm_peer = await cli.get_input_entity(adm)
                                break
                    if adm_peer is None and creator_id > 0:
                        with contextlib.suppress(Exception):
                            adm_peer = await cli.get_input_entity(int(creator_id))
            if adm_peer is not None:
                with contextlib.suppress(Exception):
                    res_list = await cli(
                        GetExportedChatInvitesRequest(
                            peer=peer,
                            admin_id=adm_peer,
                            revoked=bool(is_revoked),
                            limit=100,
                        )
                    )
                    for cand in getattr(res_list, "invites", []) or []:
                        clink = str(getattr(cand, "link", "") or "")
                        if clink and (clink == invite_url or clink.startswith(prefix)):
                            inv_obj = cand
                            break

        if inv_obj is None:
            return {}
        return {
            "mtproto_usage": int(getattr(inv_obj, "usage", 0) or 0),
            "pending_count": int(getattr(inv_obj, "requested", 0) or 0),
            "member_limit": int(getattr(inv_obj, "usage_limit", 0) or 0),
            "created_ts": _ts_to_int(getattr(inv_obj, "date", None)),
            "expire_ts": _ts_to_int(getattr(inv_obj, "expire_date", None)),
            "full_link": str(getattr(inv_obj, "link", "") or ""),
            "title": str(getattr(inv_obj, "title", "") or ""),
        }

    try:
        data = await asyncio.wait_for(_query(), timeout=2.5)
    except Exception as exc:
        logger.debug("MTProto invite lookup skipped chat=%s: %s", chat_id, exc)
        data = {}

    if data:
        _MTPROTO_INV_CACHE[ck] = (now + 90.0, data)
        if len(_MTPROTO_INV_CACHE) > 400:
            _MTPROTO_INV_CACHE.clear()
    return data


def _extract_bot_invite_meta(inv: Any) -> dict[str, Any]:
    if inv is None:
        return {
            "has_link": False,
            "link_key": "__direct__",
            "invite_url": "",
            "link_name": "",
            "is_primary": False,
            "is_revoked": False,
            "creator_id": 0,
            "creator_name": "",
            "creator_username": "",
            "pending_count": -1,
            "member_limit": 0,
            "expire_ts": 0,
            "created_ts": 0,
            "mtproto_usage": -1,
        }

    url = str(getattr(inv, "invite_link", "") or "").strip()
    name = str(getattr(inv, "name", "") or "").strip()
    is_primary = bool(getattr(inv, "is_primary", False))
    is_revoked = bool(getattr(inv, "is_revoked", False))
    pend = getattr(inv, "pending_join_request_count", None)
    mlim = getattr(inv, "member_limit", None)
    exp = getattr(inv, "expire_date", None)

    creator = getattr(inv, "creator", None)
    cid = int(getattr(creator, "id", 0) or 0) if creator is not None else 0
    if creator is not None:
        c_first = str(getattr(creator, "first_name", "") or "").strip()
        c_last = str(getattr(creator, "last_name", "") or "").strip()
        cname = str(getattr(creator, "full_name", "") or f"{c_first} {c_last}".strip() or "Admin").strip()
        cun = str(getattr(creator, "username", "") or "").strip().lstrip("@")
    else:
        cname, cun = "", ""

    return {
        "has_link": True,
        "link_key": _normalize_link_key(url),
        "invite_url": url,
        "link_name": name,
        "is_primary": is_primary,
        "is_revoked": is_revoked,
        "creator_id": cid,
        "creator_name": cname,
        "creator_username": cun,
        "pending_count": int(pend) if pend is not None else -1,
        "member_limit": int(mlim) if mlim is not None else 0,
        "expire_ts": _ts_to_int(exp),
        "created_ts": 0,
        "mtproto_usage": -1,
    }


# ==============================================================================
# ORIGINAL ELISHA SIGNATURE DOSSIER CARD BUILDER (DUAL NATIVE `<blockquote>`)
# ==============================================================================

def _fmt_short_date(ts: int) -> str:
    if not ts or ts <= 0:
        return ""
    return datetime.fromtimestamp(int(ts), tz=IST).strftime("%d %b %Y")


def _build_card_keyboard(token: str, chat_id: int, *, decided: bool = False) -> InlineKeyboardMarkup:
    if decided:
        return InlineKeyboardMarkup([
            [InlineKeyboardButton("📈 Link Report", callback_data=f"jradv:stats:{int(chat_id)}")],
        ])
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Accept", callback_data=f"jradv:app:{token}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"jradv:rej:{token}"),
        ],
        [
            InlineKeyboardButton("🚫 Ban & Block", callback_data=f"jradv:ban:{token}"),
            InlineKeyboardButton("📈 Link Report", callback_data=f"jradv:stats:{int(chat_id)}"),
        ],
    ])


async def send_advanced_joinreq_card(
    *,
    bot: Any,
    req: Any,
    chat_id: int,
    chat_title: str,
    user_id: int,
    full_name: str,
    username: str,
    dm_delivered: bool,
    poster_sent: bool = False,
    err_detail: str = "",
    notify_targets: set[int] | list[int] | None = None,
    dm_ms: int | None = None,
    req_age_ms: int | None = None,
    fire_path: str = "",
) -> str:
    """Build & dispatch the 100% original ELISHA Dual-Blockquote Join Dossier Card."""
    inv_obj = getattr(req, "invite_link", None) if req is not None else None
    from_user = getattr(req, "from_user", None) if req is not None else None
    user_bio = str(getattr(req, "bio", "") or "").strip() if req is not None else ""

    meta = _extract_bot_invite_meta(inv_obj)

    tasks = [_get_cached_group_member_count(bot, int(chat_id))]
    if meta["has_link"] and meta["invite_url"]:
        tasks.append(
            _fetch_mtproto_invite_stats(
                int(chat_id),
                meta["invite_url"],
                creator_id=int(meta["creator_id"]),
                creator_username=str(meta.get("creator_username") or ""),
                is_revoked=bool(meta["is_revoked"]),
            )
        )
    results = await asyncio.gather(*tasks, return_exceptions=True)

    group_members = results[0] if (len(results) > 0 and isinstance(results[0], int)) else None
    mt_data = results[1] if (len(results) > 1 and isinstance(results[1], dict)) else {}

    if mt_data:
        meta["mtproto_usage"] = int(mt_data.get("mtproto_usage", -1))
        if int(mt_data.get("pending_count", -1)) >= 0:
            meta["pending_count"] = int(mt_data["pending_count"])
        if int(mt_data.get("member_limit", 0)) > 0:
            meta["member_limit"] = int(mt_data["member_limit"])
        if int(mt_data.get("created_ts", 0)) > 0:
            meta["created_ts"] = int(mt_data["created_ts"])
        if int(mt_data.get("expire_ts", 0)) > 0:
            meta["expire_ts"] = int(mt_data["expire_ts"])
        if mt_data.get("full_link"):
            meta["invite_url"] = str(mt_data["full_link"])
        if mt_data.get("title") and not meta["link_name"]:
            meta["link_name"] = str(mt_data["title"])

    db_stats = await asyncio.to_thread(
        _db_record_request_and_get_stats,
        chat_id=int(chat_id),
        chat_title=str(chat_title or "Group"),
        user_id=int(user_id),
        link_info=meta,
    )

    # --- SECTION 1: HEADER ---
    gm_s = f" · <b>{group_members:,}</b> members" if group_members is not None else ""
    header_block = (
        "✦ <b>ELISHA · JOIN DOSSIER</b>\n"
        f"<b>{html.escape(chat_title or 'Group')}</b>{gm_s}\n"
        f"<i>Group ID:</i> <code>{int(chat_id)}</code>"
    )

    # --- SECTION 2: APPLICANT BLOCKQUOTE ---
    u_clean = str(username or "").strip().lstrip("@")
    u_link = f'<a href="tg://user?id={int(user_id)}"><b>{html.escape(full_name or "Member")}</b></a>'
    u_head = f"{u_link} (@{html.escape(u_clean)})" if u_clean else u_link

    traits: list[str] = [f"ID <code>{int(user_id)}</code>"]
    if from_user is not None and bool(getattr(from_user, "is_premium", False)):
        traits.append("Premium")
    if from_user is not None and bool(getattr(from_user, "is_bot", False)):
        traits.append("Bot")
    lang = str(getattr(from_user, "language_code", "") or "").strip() if from_user is not None else ""
    if lang:
        traits.append(html.escape(lang.upper()[:8]))
    prev_r = int(db_stats.get("prev_requests", 0))
    traits.append(f"Repeat #{prev_r + 1}" if prev_r > 0 else "First Visit")

    app_lines = [
        "<b>APPLICANT</b>",
        u_head,
        " · ".join(traits),
    ]
    if user_bio:
        app_lines.append(f"<i>Bio: {html.escape(user_bio[:110])}</i>")
    applicant_quote = "<blockquote>" + "\n".join(app_lines) + "</blockquote>"

    # --- SECTION 3: INVITE SOURCE & REACH BLOCKQUOTE ---
    src_lines = ["<b>INVITE SOURCE &amp; REACH</b>"]
    if meta["has_link"]:
        url_disp = str(db_stats.get("invite_url") or meta["invite_url"] or "")
        badges: list[str] = []
        if meta["link_name"]:
            badges.append(f"<b>{html.escape(meta['link_name'][:50])}</b>")
        elif meta["is_primary"]:
            badges.append("<b>Primary Invite</b>")
        else:
            badges.append("<b>Custom Invite</b>")
        if meta["is_revoked"]:
            badges.append("<i>Revoked</i>")

        src_lines.append(f"Label: {' · '.join(badges)}")
        if url_disp:
            src_lines.append(f"Link: <code>{html.escape(url_disp)}</code>")

        if meta["creator_id"] > 0:
            adm_link = f'<a href="tg://user?id={int(meta["creator_id"])}"><b>{html.escape(meta["creator_name"] or "Admin")}</b></a>'
            adm_meta = [f"@{html.escape(meta['creator_username'])}"] if meta["creator_username"] else []
            adm_meta.append(f"<code>{int(meta['creator_id'])}</code>")
            src_lines.append(f"Admin: {adm_link} ({' · '.join(adm_meta)})")
        else:
            src_lines.append("Admin: <i>Unknown</i>")

        mt_u = int(db_stats.get("mtproto_usage", -1))
        tr_j = max(int(db_stats.get("unique_joined", 0)), int(db_stats.get("total_approved", 0)))
        mlim = int(db_stats.get("member_limit", 0))
        pend = int(db_stats.get("pending_count", -1))
        cts = int(db_stats.get("created_ts", 0))
        ets = int(db_stats.get("expire_ts", 0))

        if mt_u >= 0:
            tot_added = max(mt_u, tr_j)
            reach_main = f"<b>{tot_added:,} / {mlim:,}</b> joined" if mlim > 0 else f"<b>{tot_added:,}</b> total joined"
        else:
            reach_main = f"<b>{tr_j:,}</b> tracked joined"
            if mlim > 0:
                reach_main += f" (cap {mlim:,})"

        reach_bits = [reach_main]
        if pend >= 0:
            reach_bits.append(f"<b>{pend:,}</b> waiting")
        else:
            reach_bits.append(f"<b>{int(db_stats.get('total_requests', 1)):,}</b> requests")
        if cts > 0:
            reach_bits.append(f"since {_fmt_short_date(cts)}")
        if ets > 0:
            reach_bits.append(f"exp {_fmt_short_date(ets)}")
        src_lines.append(f"Reach: {' · '.join(reach_bits)}")
    else:
        tr_j = max(int(db_stats.get("unique_joined", 0)), int(db_stats.get("total_approved", 0)))
        src_lines.append("Label: <b>Direct / Public Group</b>")
        src_lines.append("Admin: <i>No Invite Link Used</i>")
        src_lines.append(
            f"Reach: <b>{tr_j:,}</b> tracked joined · <b>{int(db_stats.get('total_requests', 1)):,}</b> requests"
        )
    source_quote = "<blockquote>" + "\n".join(src_lines) + "</blockquote>"

    # --- SECTION 4: LIVE DELIVERY TELEMETRY FOOTER ---
    t_bits: list[str] = []
    if dm_ms is not None and dm_ms >= 0:
        t_bits.append(f"<code>{int(dm_ms)}ms</code>")
    if req_age_ms is not None and req_age_ms >= 0:
        if req_age_ms >= 1000:
            t_bits.append(f"recv +{req_age_ms / 1000:.1f}s")
        else:
            t_bits.append(f"recv +{int(req_age_ms)}ms")
    speed_s = f" ({' · '.join(t_bits)})" if t_bits else ""

    _fp_map = {"edge_render": " · TG-Serverless", "edge_inline": " · Edge-Inline", "edge_inline_probe": " · Edge-Inline✓", "webhook_direct": " · Direct-Fire"}
    _fp_tag = _fp_map.get(str(fire_path or ""), "")
    if str(fire_path or "") == "edge_inline":
        dm_line = f"⏳ <b>Auto-DM:</b> Pending (Verifying…){_fp_tag}{speed_s}"
    elif dm_delivered:
        dm_line = f"✅ <b>Auto-DM:</b> Delivered{_fp_tag}{speed_s}"
        if poster_sent:
            dm_line += " + Poster"
    else:
        dm_line = f"⚠️ <b>Auto-DM:</b> Failed{_fp_tag}{speed_s}"
        if err_detail:
            dm_line += f"\n<i>Error: {html.escape(err_detail[:115])}</i>"

    confirm_line = ""
    _fp_str = str(fire_path or "")
    if _fp_str == "edge_inline":
        _pend_c25 = _PENDING_CONFIRM_25S.pop((int(chat_id), int(user_id)), None)
        if _pend_c25 and (time.time() - float(_pend_c25.get("_ts") or 0)) <= 180.0:
            confirm_line = _fmt_confirm_25s_line(_pend_c25)
        elif dm_delivered:
            confirm_line = "⏳ <b>25s Confirm:</b> Waiting for confirmation..."
    elif _fp_str == "edge_inline_probe":
        if dm_delivered:
            confirm_line = "✅ <b>25s Confirm:</b> Confirmed · Edge Probe Verified"
        else:
            confirm_line = f"❌ <b>25s Confirm:</b> Failed · Reason: <i>{html.escape(_pretty_confirm_fail_reason('', str(err_detail or '')))}</i>"

    now_str = datetime.now(IST).strftime("%d %b · %I:%M %p IST")
    footer_block = f"{dm_line}\n{confirm_line}\n<i>{now_str}</i>" if confirm_line else f"{dm_line}\n<i>{now_str}</i>"

    base_html = f"{header_block}\n\n{applicant_quote}\n{source_quote}\n\n{footer_block}"

    token = secrets.token_urlsafe(7)
    kb = _build_card_keyboard(token, int(chat_id), decided=False)
    targets = list(notify_targets) if notify_targets is not None else list(await asyncio.to_thread(_get_all_approver_ids))

    sent_msgs: list[tuple[int, int]] = []
    for oid in targets:
        try:
            m = await bot.send_message(
                chat_id=int(oid),
                text=base_html,
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            sent_msgs.append((int(oid), int(m.message_id)))
        except Exception as exc:
            logger.debug("Signature joinreq dossier send failed oid=%s: %s", oid, exc)

    if sent_msgs:
        await asyncio.to_thread(
            _db_save_card,
            token=token,
            chat_id=int(chat_id),
            chat_title=str(chat_title or "Group"),
            user_id=int(user_id),
            user_name=str(full_name or "Member"),
            link_key=str(db_stats.get("link_key") or meta["link_key"]),
            base_html=base_html,
            sent_msgs=sent_msgs,
        )
    return token


# ==============================================================================
# PASSIVE `ChatMemberHandler` — TRACKS EVERY APPROVED & DIRECT LINK JOIN
# ==============================================================================

async def _passive_chat_member_join_tracker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cm = getattr(update, "chat_member", None)
    if not cm or not cm.chat or not cm.new_chat_member or not cm.new_chat_member.user:
        return
    old_st = str(getattr(cm.old_chat_member, "status", "")).lower()
    new_st = str(getattr(cm.new_chat_member, "status", "")).lower()
    if old_st not in ("left", "kicked", "banned") or new_st not in ("member", "restricted", "administrator"):
        return
    user = cm.new_chat_member.user
    if getattr(user, "is_bot", False):
        return
    inv = getattr(cm, "invite_link", None)
    meta = _extract_bot_invite_meta(inv)
    await asyncio.to_thread(
        _db_record_member_join,
        chat_id=int(cm.chat.id),
        chat_title=str(getattr(cm.chat, "title", "") or "Group"),
        user_id=int(user.id),
        link_key=meta["link_key"],
        link_meta=meta,
    )


# ==============================================================================
# LIVE ACTION BUTTONS (`jradv:app`, `jradv:rej`, `jradv:ban`, `jradv:stats`)
# ==============================================================================

def _build_link_stats_text(chat_id: int, chat_title: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return (
            "✦ <b>ELISHA · INVITE LINK REPORT</b>\n"
            f"<b>{html.escape(chat_title)}</b> · <code>{int(chat_id)}</code>\n\n"
            "<blockquote><i>Abhi tak is group ka koi invite-link data track nahi hua hai.</i></blockquote>"
        )

    total_all_added = 0
    blocks = [
        "✦ <b>ELISHA · INVITE LINK REPORT</b>",
        f"<b>{html.escape(chat_title)}</b> · <code>{int(chat_id)}</code>",
    ]
    entry_lines: list[str] = []
    for idx, r in enumerate(rows, 1):
        lk = str(r.get("link_key") or "")
        url = str(r.get("invite_url") or "")
        lname = str(r.get("link_name") or "")
        is_prim = bool(r.get("is_primary"))
        cid = int(r.get("creator_id") or 0)
        cname = str(r.get("creator_name") or "Unknown Admin")
        cun = str(r.get("creator_username") or "").lstrip("@")

        mt_u = int(r.get("mtproto_usage", -1))
        tr_j = max(int(r.get("tracked_joins", 0)), int(r.get("total_approved", 0)))
        added = max(mt_u, tr_j) if mt_u >= 0 else tr_j
        total_all_added += added

        reqs = int(r.get("total_requests", 0))
        dec = int(r.get("total_declined", 0))
        ban = int(r.get("total_banned", 0))
        pend = int(r.get("pending_count", -1))

        if lk == "__direct__":
            head = f"<b>{idx}. Direct / Public Group</b>"
            adm_l = "Admin: <i>No Invite Link</i>"
        else:
            tag = f" ({html.escape(lname[:32])})" if lname else (" (Primary)" if is_prim else "")
            head = f"<b>{idx}.</b> <code>{html.escape(url or lk)}</code><i>{tag}</i>"
            adm_un = f" (@{html.escape(cun)})" if cun else ""
            adm_id = f" · <code>{cid}</code>" if cid else ""
            adm_l = f"Admin: <b>{html.escape(cname)}</b>{adm_un}{adm_id}"

        src_lbl = "total joined" if mt_u >= 0 else "tracked joined"
        bits = [f"<b>{added:,}</b> {src_lbl}", f"<b>{reqs:,}</b> reqs"]
        if pend >= 0:
            bits.append(f"<b>{pend:,}</b> waiting")
        if dec:
            bits.append(f"{dec} rejected")
        if ban:
            bits.append(f"{ban} banned")
        entry_lines.append(f"{head}\n{adm_l}\nReach: {' · '.join(bits)}")

    blocks.append("\n<blockquote>" + "\n\n".join(entry_lines) + "</blockquote>")
    blocks.append(f"\n<b>Total Added (Top {len(rows)} Sources):</b> <code>{total_all_added:,}</code> members")
    return "\n".join(blocks)[:4000]


async def jradv_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data or not q.data.startswith("jradv:"):
        return
    if not await asyncio.to_thread(_is_authorized_approver, int(user.id)):
        await q.answer("🔒 Only Bot Owner or /autodmapprove admins can do this.", show_alert=True)
        return

    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""

    if act == "stats":
        try:
            cid = int(arg)
        except ValueError:
            await q.answer("Invalid chat ID.", show_alert=True)
            return
        title, rows = await asyncio.to_thread(_db_get_group_link_leaderboard, cid, 10)
        txt = _build_link_stats_text(cid, title, rows)
        await q.answer("📈 Loaded Invite Link Report!")
        await context.bot.send_message(
            chat_id=int(q.message.chat_id),
            text=txt,
            parse_mode=HTML,
            disable_web_page_preview=True,
        )
        raise ApplicationHandlerStop

    if act not in ("app", "rej", "ban") or not arg:
        await q.answer()
        return

    lk = _get_decision_lock(arg)
    async with lk:
        card, msg_list = await asyncio.to_thread(_db_get_card, arg)
        if not card:
            await q.answer("⏳ Ye join request card expire ho chuka hai.", show_alert=True)
            return
        if card.get("decision"):
            await q.answer(f"Already {card['decision']} by {card.get('decided_by') or 'Admin'}.", show_alert=True)
            return

        cid = int(card["chat_id"])
        uid = int(card["user_id"])
        ctitle = str(card.get("chat_title") or "Group")
        link_key = str(card.get("link_key") or "__direct__")
        actor_name = str(user.full_name or user.first_name or "Admin").strip()
        actor_un = f" (@{user.username})" if user.username else ""
        actor_disp = f"{actor_name}{actor_un}"
        now_t = datetime.now(IST).strftime("%I:%M %p IST")

        action_note = ""
        dec_key = ""
        if act == "app":
            try:
                await context.bot.approve_chat_join_request(chat_id=cid, user_id=uid)
                action_note = f"\n\n<blockquote><b>STATUS · ACCEPTED</b>\nApproved by <b>{html.escape(actor_disp)}</b> · <i>{now_t}</i></blockquote>"
                toast = "✅ Accepted!"
            except BadRequest as exc:
                low = str(exc).lower()
                if "already" in low or "hide_requester_missing" in low or "not found" in low:
                    action_note = f"\n\n<blockquote><b>STATUS · ALREADY HANDLED</b>\nVerified by <b>{html.escape(actor_disp)}</b> · <i>{now_t}</i></blockquote>"
                    toast = "ℹ️ Request already handled."
                else:
                    await q.answer(f"⚠️ Accept failed: {str(exc)[:120]}", show_alert=True)
                    return
            dec_key = "approved"
            await asyncio.to_thread(
                _db_record_member_join,
                chat_id=cid,
                chat_title=ctitle,
                user_id=uid,
                link_key=link_key,
                from_button=True,
            )
        elif act == "rej":
            try:
                await context.bot.decline_chat_join_request(chat_id=cid, user_id=uid)
                action_note = f"\n\n<blockquote><b>STATUS · REJECTED</b>\nDeclined by <b>{html.escape(actor_disp)}</b> · <i>{now_t}</i></blockquote>"
                toast = "❌ Rejected!"
            except BadRequest as exc:
                low = str(exc).lower()
                if "hide_requester_missing" in low or "not found" in low:
                    action_note = f"\n\n<blockquote><b>STATUS · ALREADY HANDLED</b>\nVerified by <b>{html.escape(actor_disp)}</b> · <i>{now_t}</i></blockquote>"
                    toast = "ℹ️ Request already handled."
                else:
                    await q.answer(f"⚠️ Reject failed: {str(exc)[:120]}", show_alert=True)
                    return
            dec_key = "rejected"
        elif act == "ban":
            with contextlib.suppress(Exception):
                await context.bot.decline_chat_join_request(chat_id=cid, user_id=uid)
            try:
                await context.bot.ban_chat_member(chat_id=cid, user_id=uid)
                action_note = f"\n\n<blockquote><b>STATUS · BANNED &amp; BLOCKED</b>\nAction by <b>{html.escape(actor_disp)}</b> · <i>{now_t}</i></blockquote>"
                toast = "🚫 Banned & Blocked!"
            except BadRequest as exc:
                await q.answer(f"⚠️ Ban failed: {str(exc)[:120]}", show_alert=True)
                return
            dec_key = "banned"

        await asyncio.to_thread(_db_record_decision, arg, dec_key, actor_disp)
        await q.answer(toast)

        new_html = str(card["base_html"]) + action_note
        done_kb = _build_card_keyboard(arg, cid, decided=True)
        for dm_cid, dm_mid in msg_list:
            with contextlib.suppress(Exception):
                await context.bot.edit_message_text(
                    chat_id=int(dm_cid),
                    message_id=int(dm_mid),
                    text=new_html,
                    parse_mode=HTML,
                    reply_markup=done_kb,
                    disable_web_page_preview=True,
                )
    raise ApplicationHandlerStop


# ==============================================================================
# `/linkstats` COMMAND
# ==============================================================================

async def cmd_linkstats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user:
        return
    if not await asyncio.to_thread(_is_authorized_approver, int(user.id)):
        return

    if str(getattr(chat, "type", "")).lower() in ("group", "supergroup"):
        title, rows = await asyncio.to_thread(_db_get_group_link_leaderboard, int(chat.id), 10)
        txt = _build_link_stats_text(int(chat.id), str(getattr(chat, "title", "") or title), rows)
        await msg.reply_text(txt, parse_mode=HTML, disable_web_page_preview=True)
        raise ApplicationHandlerStop

    if context.args:
        try:
            cid = int(context.args[0])
            title, rows = await asyncio.to_thread(_db_get_group_link_leaderboard, cid, 10)
            txt = _build_link_stats_text(cid, title, rows)
            await msg.reply_text(txt, parse_mode=HTML, disable_web_page_preview=True)
            raise ApplicationHandlerStop
        except ValueError:
            pass

    groups = await asyncio.to_thread(_db_get_tracked_groups, 12)
    if not groups:
        await msg.reply_text(
            "✦ <b>ELISHA · INVITE LINK REPORT</b>\n\n"
            "<blockquote><i>Abhi tak koi join request track nahi hui hai. Nayi join request aate hi data yahan dikhne lagega.</i></blockquote>",
            parse_mode=HTML,
        )
        raise ApplicationHandlerStop

    kb_rows = [
        [
            InlineKeyboardButton(
                f"📈 {str(g['chat_title'] or g['chat_id'])[:28]} ({int(g['link_count'])} links)",
                callback_data=f"jradv:stats:{int(g['chat_id'])}",
            )
        ]
        for g in groups
    ]
    await msg.reply_text(
        "✦ <b>ELISHA · INVITE LINK REPORT</b>\n"
        "<blockquote>Group select karo — har admin ke invite link se total kitne members join hue, sab detail milegi.</blockquote>",
        parse_mode=HTML,
        reply_markup=InlineKeyboardMarkup(kb_rows),
    )
    raise ApplicationHandlerStop


def register_joinreq_intel_pro(application) -> None:
    init_invite_stats_db()
    with contextlib.suppress(Exception):
        _tok = str(getattr(getattr(application, "bot", None), "token", "") or "").strip()
        if _tok:
            _ensure_blaster_client(_tok)
            _jq = getattr(application, "job_queue", None)
            if _jq is not None:
                async def _warm_job(ctx: Any) -> None:
                    start_dm_blaster_keepalive(_tok)
                _jq.run_once(_warm_job, when=3)
    application.add_handler(
        CallbackQueryHandler(jradv_callback, pattern=r"^jradv:"),
        group=-153,
    )
    application.add_handler(
        CommandHandler("linkstats", cmd_linkstats),
        group=-153,
    )
    application.add_handler(
        ChatMemberHandler(_passive_chat_member_join_tracker, ChatMemberHandler.CHAT_MEMBER),
        group=-252,
    )
    logger.info("Registered ELISHA Signature Join Request Dossier & Invite Link Report Pro (v106.3).")

# -*- coding: utf-8 -*-
"""app/services/native_modes_store.py — ELISHA BotFather Native Modes & Threaded AI Store (v64).

Isolated SQLite store (`data/elisha_native_modes.db`) powering:
1. Threaded Mode & Sidebar Mode private threads registry
2. Guard Mode Mini App Join Gate queue & HMAC challenge verification
3. Bot Management Mode (`managed_bot` sub-bots & token vault)
4. Secretary Mode Pro (Business connections, away mode & deleted business message logs)
5. Bot-to-Bot Communication Anti-Loop Circuit Breaker & Whitelist
6. Inline Mode encrypted whispers & live verified MCQ lookup
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import random
import re
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.native_modes_store")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
NATIVE_DB_PATH = DATA_DIR / "elisha_native_modes.db"
QUIZ_DB_PATH = ROOT_DIR / "quiz_bot.db"

DEFAULT_MODE_FLAGS: dict[str, str] = {
    "threaded_streaming": "1",
    "auto_sidebar_threads": "1",
    "inline_mode": "1",
    "guest_chat_mode": "1",
    "guard_mode_default": "1",
    "secretary_mode": "1",
    "secretary_away_mode": "0",
    "secretary_away_text": "Abhi thoda busy hoon — message mil gaya hai, jaldi reply karunga ✨",
    "secretary_del_alert": "1",
    "bot2bot_shield": "1",
    "bot2bot_max_turns": "2",
    "bot2bot_cooldown_sec": "60",
}

# In-memory sliding windows for Bot-to-Bot Anti-Loop Firewall
_B2B_CONSECUTIVE_TURNS: dict[tuple[int, int], int] = {}
_B2B_COOLDOWN_UNTIL: dict[tuple[int, int], float] = {}
_B2B_RECENT_HASHES: dict[tuple[int, int, str], float] = {}
_B2B_BLOCKED_COUNT: int = 0


def _now_ist_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def _trigger_vault_sync(reason: str = "native_modes") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(NATIVE_DB_PATH), timeout=20.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=15000;")
    return con


def init_native_modes_db() -> None:
    con = _connect()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS native_mode_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dm_private_threads (
                user_id INTEGER NOT NULL,
                thread_id INTEGER NOT NULL,
                thread_key TEXT NOT NULL DEFAULT 'general',
                title TEXT NOT NULL DEFAULT '',
                msg_count INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, thread_id)
            );

            CREATE TABLE IF NOT EXISTS guard_group_settings (
                chat_id INTEGER PRIMARY KEY,
                chat_title TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                require_miniapp INTEGER NOT NULL DEFAULT 1,
                auto_approve INTEGER NOT NULL DEFAULT 0,
                custom_welcome TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS guard_join_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                chat_title TEXT NOT NULL DEFAULT '',
                user_id INTEGER NOT NULL,
                username TEXT NOT NULL DEFAULT '',
                full_name TEXT NOT NULL DEFAULT '',
                challenge_q TEXT NOT NULL DEFAULT '',
                challenge_ans TEXT NOT NULL DEFAULT '',
                options_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                resolved_at TEXT NOT NULL DEFAULT '',
                resolved_by TEXT NOT NULL DEFAULT '',
                UNIQUE(chat_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS managed_bots (
                bot_id INTEGER PRIMARY KEY,
                bot_username TEXT NOT NULL DEFAULT '',
                bot_name TEXT NOT NULL DEFAULT '',
                owner_user_id INTEGER NOT NULL DEFAULT 0,
                bot_token TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS secretary_connections (
                bc_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL DEFAULT 0,
                user_name TEXT NOT NULL DEFAULT '',
                can_reply INTEGER NOT NULL DEFAULT 0,
                is_enabled INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS secretary_deleted_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bc_id TEXT NOT NULL DEFAULT '',
                chat_id INTEGER NOT NULL DEFAULT 0,
                message_id INTEGER NOT NULL DEFAULT 0,
                sender_name TEXT NOT NULL DEFAULT '',
                deleted_text TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bot2bot_whitelist (
                bot_identifier TEXT PRIMARY KEY,
                label TEXT NOT NULL DEFAULT '',
                added_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inline_whispers (
                wid TEXT PRIMARY KEY,
                sender_id INTEGER NOT NULL,
                sender_name TEXT NOT NULL DEFAULT '',
                target_username TEXT NOT NULL DEFAULT '',
                secret_text TEXT NOT NULL,
                peek_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
        """)
        con.commit()
    finally:
        con.close()


init_native_modes_db()


# ==============================================================================
# 1. GLOBAL MODE FLAGS
# ==============================================================================
def get_mode_flag(key: str) -> str:
    con = _connect()
    try:
        r = con.execute("SELECT value FROM native_mode_settings WHERE key=?", (key,)).fetchone()
        if r and r["value"] is not None:
            return str(r["value"])
    finally:
        con.close()
    return DEFAULT_MODE_FLAGS.get(key, "0")


def get_mode_bool(key: str) -> bool:
    return get_mode_flag(key).strip().lower() in ("1", "true", "yes", "on")


def set_mode_flag(key: str, value: str) -> None:
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO native_mode_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
            """,
            (key, str(value), _now_ist_str()),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync(f"mode_flag:{key}")


def toggle_mode_flag(key: str) -> bool:
    nxt = not get_mode_bool(key)
    set_mode_flag(key, "1" if nxt else "0")
    return nxt


# ==============================================================================
# 2. THREADED MODE & SIDEBAR MODE PRIVATE THREADS
# ==============================================================================
def upsert_private_thread(user_id: int, thread_id: int, *, thread_key: str = "general", title: str = "", inc_msg: int = 0) -> None:
    if not user_id or not thread_id:
        return
    con = _connect()
    try:
        ex = con.execute(
            "SELECT thread_key, title, msg_count FROM dm_private_threads WHERE user_id=? AND thread_id=?",
            (int(user_id), int(thread_id)),
        ).fetchone()
        if ex:
            tk = thread_key if thread_key != "general" else str(ex["thread_key"] or "general")
            tt = title or str(ex["title"] or "")
            mc = int(ex["msg_count"] or 0) + max(0, int(inc_msg))
            con.execute(
                "UPDATE dm_private_threads SET thread_key=?, title=?, msg_count=?, updated_at=? WHERE user_id=? AND thread_id=?",
                (tk, tt, mc, _now_ist_str(), int(user_id), int(thread_id)),
            )
        else:
            con.execute(
                "INSERT INTO dm_private_threads (user_id, thread_id, thread_key, title, msg_count, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (int(user_id), int(thread_id), thread_key, title, max(0, int(inc_msg)), _now_ist_str()),
            )
        con.commit()
    finally:
        con.close()


def list_user_private_threads(user_id: int) -> list[dict[str, Any]]:
    con = _connect()
    try:
        rows = con.execute(
            "SELECT * FROM dm_private_threads WHERE user_id=? ORDER BY updated_at DESC LIMIT 20",
            (int(user_id),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_private_thread_info(user_id: int, thread_id: int) -> dict[str, Any] | None:
    con = _connect()
    try:
        r = con.execute(
            "SELECT * FROM dm_private_threads WHERE user_id=? AND thread_id=?",
            (int(user_id), int(thread_id)),
        ).fetchone()
        return dict(r) if r else None
    finally:
        con.close()


# ==============================================================================
# 3. GUARD MODE (MINI APP JOIN GATE & QUEUE)
# ==============================================================================
_GUARD_CHALLENGES: list[tuple[str, str, list[str]]] = [
    ("Powerhouse of the cell is:", "Mitochondria", ["Ribosome", "Mitochondria", "Golgi Body", "Lysosome"]),
    ("SI unit of Electric Current is:", "Ampere", ["Volt", "Ohm", "Ampere", "Watt"]),
    ("pH of pure neutral water at 25°C is:", "7", ["5", "7", "9", "14"]),
    ("Universal donor human blood group is:", "O Negative", ["AB Positive", "O Negative", "A Positive", "B Negative"]),
    ("Speed of light in vacuum is approx:", "3 × 10⁸ m/s", ["3 × 10⁶ m/s", "3 × 10⁸ m/s", "3 × 10⁵ m/s", "3 × 10¹⁰ m/s"]),
    ("Quick Human Check: 14 + 9 = ?", "23", ["21", "23", "24", "25"]),
    ("Quick Human Check: 8 × 7 = ?", "56", ["54", "56", "58", "64"]),
]


def _guard_secret() -> bytes:
    raw = (os.getenv("BOT_TOKEN") or os.getenv("OWNER_ID") or "elisha-guard-v64").encode("utf-8")
    return hashlib.sha256(raw).digest()


def sign_guard_token(chat_id: int, user_id: int) -> str:
    msg = f"guard:{int(chat_id)}:{int(user_id)}".encode("utf-8")
    return hmac.new(_guard_secret(), msg, hashlib.sha256).hexdigest()[:24]


def verify_guard_token(chat_id: int, user_id: int, token: str) -> bool:
    expected = sign_guard_token(int(chat_id), int(user_id))
    return hmac.compare_digest(expected, str(token or "").strip())


def get_guard_group_cfg(chat_id: int, chat_title: str = "") -> dict[str, Any]:
    con = _connect()
    try:
        r = con.execute("SELECT * FROM guard_group_settings WHERE chat_id=?", (int(chat_id),)).fetchone()
        if r:
            d = dict(r)
            if chat_title and not d.get("chat_title"):
                con.execute("UPDATE guard_group_settings SET chat_title=? WHERE chat_id=?", (chat_title, int(chat_id)))
                con.commit()
                d["chat_title"] = chat_title
            return d
        default_en = 1 if get_mode_bool("guard_mode_default") else 0
        return {
            "chat_id": int(chat_id),
            "chat_title": chat_title,
            "enabled": default_en,
            "require_miniapp": 1,
            "auto_approve": 0,
            "custom_welcome": "",
            "updated_at": "",
        }
    finally:
        con.close()


def update_guard_group_cfg(chat_id: int, *, chat_title: str = "", **changes: Any) -> dict[str, Any]:
    cur = get_guard_group_cfg(int(chat_id), chat_title=chat_title)
    cur.update({k: v for k, v in changes.items() if v is not None})
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO guard_group_settings (chat_id, chat_title, enabled, require_miniapp, auto_approve, custom_welcome, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                chat_title=COALESCE(NULLIF(excluded.chat_title, ''), guard_group_settings.chat_title),
                enabled=excluded.enabled,
                require_miniapp=excluded.require_miniapp,
                auto_approve=excluded.auto_approve,
                custom_welcome=excluded.custom_welcome,
                updated_at=excluded.updated_at
            """,
            (
                int(chat_id),
                str(cur.get("chat_title") or ""),
                1 if cur.get("enabled") else 0,
                1 if cur.get("require_miniapp", 1) else 0,
                1 if cur.get("auto_approve") else 0,
                str(cur.get("custom_welcome") or ""),
                _now_ist_str(),
            ),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("guard_cfg")
    return get_guard_group_cfg(int(chat_id))


def enqueue_guard_join_request(
    chat_id: int,
    chat_title: str,
    user_id: int,
    username: str = "",
    full_name: str = "",
) -> dict[str, Any]:
    q, ans, opts = random.choice(_GUARD_CHALLENGES)
    shuffled = opts[:]
    random.shuffle(shuffled)
    now_s = _now_ist_str()
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO guard_join_queue (
                chat_id, chat_title, user_id, username, full_name,
                challenge_q, challenge_ans, options_json, status, created_at, resolved_at, resolved_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, '', '')
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                chat_title=excluded.chat_title,
                username=excluded.username,
                full_name=excluded.full_name,
                challenge_q=excluded.challenge_q,
                challenge_ans=excluded.challenge_ans,
                options_json=excluded.options_json,
                status='pending',
                created_at=excluded.created_at,
                resolved_at='',
                resolved_by=''
            """,
            (
                int(chat_id),
                str(chat_title or "Group"),
                int(user_id),
                str(username or "").lstrip("@"),
                str(full_name or "Member"),
                q,
                ans,
                json.dumps(shuffled, ensure_ascii=False),
                now_s,
            ),
        )
        con.commit()
        row = con.execute("SELECT * FROM guard_join_queue WHERE chat_id=? AND user_id=?", (int(chat_id), int(user_id))).fetchone()
        out = dict(row)
        out["options"] = json.loads(out["options_json"] or "[]")
        out["token"] = sign_guard_token(int(chat_id), int(user_id))
        return out
    finally:
        con.close()


def get_guard_queue_item(chat_id: int, user_id: int) -> dict[str, Any] | None:
    con = _connect()
    try:
        row = con.execute("SELECT * FROM guard_join_queue WHERE chat_id=? AND user_id=?", (int(chat_id), int(user_id))).fetchone()
        if not row:
            return None
        d = dict(row)
        d["options"] = json.loads(d.get("options_json") or "[]")
        return d
    finally:
        con.close()


def get_latest_guard_item_for_user(user_id: int) -> dict[str, Any] | None:
    """Fallback lookup when Guard Mini App is opened via Telegram initData without query params."""
    con = _connect()
    try:
        row = con.execute(
            """
            SELECT * FROM guard_join_queue
            WHERE user_id=?
            ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'verified' THEN 1 ELSE 2 END, id DESC
            LIMIT 1
            """,
            (int(user_id),),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["options"] = json.loads(d.get("options_json") or "[]")
        d["token"] = sign_guard_token(int(d["chat_id"]), int(d["user_id"]))
        return d
    finally:
        con.close()


def mark_guard_request_resolved(chat_id: int, user_id: int, status: str, resolved_by: str = "miniapp") -> None:
    con = _connect()
    try:
        con.execute(
            "UPDATE guard_join_queue SET status=?, resolved_at=?, resolved_by=? WHERE chat_id=? AND user_id=?",
            (status, _now_ist_str(), resolved_by, int(chat_id), int(user_id)),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("guard_resolved")


def list_guard_queue(chat_id: int | None = None, status: str = "pending", limit: int = 25) -> list[dict[str, Any]]:
    con = _connect()
    try:
        if chat_id is not None:
            rows = con.execute(
                "SELECT * FROM guard_join_queue WHERE chat_id=? AND status=? ORDER BY id DESC LIMIT ?",
                (int(chat_id), status, int(limit)),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM guard_join_queue WHERE status=? ORDER BY id DESC LIMIT ?",
                (status, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_guard_stats(chat_id: int | None = None) -> dict[str, int]:
    con = _connect()
    try:
        out = {"pending": 0, "verified": 0, "approved": 0, "rejected": 0}
        if chat_id is not None:
            rows = con.execute("SELECT status, COUNT(*) FROM guard_join_queue WHERE chat_id=? GROUP BY status", (int(chat_id),)).fetchall()
        else:
            rows = con.execute("SELECT status, COUNT(*) FROM guard_join_queue GROUP BY status").fetchall()
        for st, cnt in rows:
            if st in out:
                out[st] = int(cnt or 0)
        return out
    finally:
        con.close()


# ==============================================================================
# 4. BOT MANAGEMENT MODE (MANAGED SUB-BOTS)
# ==============================================================================
def save_managed_bot(
    bot_id: int,
    bot_username: str,
    bot_name: str,
    owner_user_id: int,
    bot_token: str = "",
) -> None:
    now_s = _now_ist_str()
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO managed_bots (bot_id, bot_username, bot_name, owner_user_id, bot_token, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
            ON CONFLICT(bot_id) DO UPDATE SET
                bot_username=COALESCE(NULLIF(excluded.bot_username, ''), managed_bots.bot_username),
                bot_name=COALESCE(NULLIF(excluded.bot_name, ''), managed_bots.bot_name),
                owner_user_id=excluded.owner_user_id,
                bot_token=COALESCE(NULLIF(excluded.bot_token, ''), managed_bots.bot_token),
                status='active',
                updated_at=excluded.updated_at
            """,
            (int(bot_id), str(bot_username or "").lstrip("@"), str(bot_name or ""), int(owner_user_id), str(bot_token or ""), now_s, now_s),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("managed_bot_saved")


def list_managed_bots() -> list[dict[str, Any]]:
    con = _connect()
    try:
        rows = con.execute("SELECT * FROM managed_bots ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def delete_managed_bot_record(bot_id: int) -> None:
    con = _connect()
    try:
        con.execute("DELETE FROM managed_bots WHERE bot_id=?", (int(bot_id),))
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("managed_bot_del")


def call_bot_api_method_sync(parent_token: str, method: str, payload: dict[str, Any] | None = None, timeout: float = 12.0) -> dict[str, Any]:
    url = f"https://api.telegram.org/bot{parent_token}/{method}"
    data_b = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data_b, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="ignore")
        try:
            return json.loads(raw)
        except Exception:
            return {"ok": False, "description": raw[:200]}
    except Exception as exc:
        return {"ok": False, "description": str(exc)[:200]}


# ==============================================================================
# 5. SECRETARY MODE PRO (BUSINESS CONNECTIONS & DELETED MSG LOGS)
# ==============================================================================
def upsert_secretary_connection(bc_id: str, user_id: int, user_name: str, can_reply: bool, is_enabled: bool) -> None:
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO secretary_connections (bc_id, user_id, user_name, can_reply, is_enabled, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(bc_id) DO UPDATE SET
                user_id=excluded.user_id,
                user_name=excluded.user_name,
                can_reply=excluded.can_reply,
                is_enabled=excluded.is_enabled,
                updated_at=excluded.updated_at
            """,
            (str(bc_id), int(user_id), str(user_name or ""), 1 if can_reply else 0, 1 if is_enabled else 0, _now_ist_str()),
        )
        con.commit()
    finally:
        con.close()


def list_secretary_connections() -> list[dict[str, Any]]:
    con = _connect()
    try:
        rows = con.execute("SELECT * FROM secretary_connections ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def log_secretary_deleted_msg(bc_id: str, chat_id: int, message_id: int, sender_name: str, deleted_text: str) -> None:
    con = _connect()
    try:
        con.execute(
            "INSERT INTO secretary_deleted_logs (bc_id, chat_id, message_id, sender_name, deleted_text, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(bc_id), int(chat_id), int(message_id), str(sender_name or ""), str(deleted_text or "")[:1500], _now_ist_str()),
        )
        con.commit()
    finally:
        con.close()


def list_secretary_deleted_logs(limit: int = 10) -> list[dict[str, Any]]:
    con = _connect()
    try:
        rows = con.execute("SELECT * FROM secretary_deleted_logs ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


# ==============================================================================
# 6. BOT-TO-BOT ANTI-LOOP & RATE-LIMIT FIREWALL
# ==============================================================================
def add_bot2bot_whitelist(identifier: str, label: str = "") -> str:
    clean = str(identifier or "").strip().lstrip("@").lower()
    if not clean:
        raise ValueError("Bot username or numeric ID required.")
    con = _connect()
    try:
        con.execute(
            "INSERT OR REPLACE INTO bot2bot_whitelist (bot_identifier, label, added_at) VALUES (?, ?, ?)",
            (clean, label or clean, _now_ist_str()),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("b2b_whitelist")
    return clean


def remove_bot2bot_whitelist(identifier: str) -> None:
    clean = str(identifier or "").strip().lstrip("@").lower()
    con = _connect()
    try:
        con.execute("DELETE FROM bot2bot_whitelist WHERE bot_identifier=?", (clean,))
        con.commit()
    finally:
        con.close()


def list_bot2bot_whitelist() -> list[dict[str, Any]]:
    con = _connect()
    try:
        rows = con.execute("SELECT * FROM bot2bot_whitelist ORDER BY added_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def reset_bot2bot_turns(chat_id: int, thread_id: int = 0) -> None:
    """Called whenever a REAL human speaks in the chat — resets the bot-to-bot turn counter!"""
    _B2B_CONSECUTIVE_TURNS.pop((int(chat_id), int(thread_id or 0)), None)


def evaluate_bot2bot_message(
    chat_id: int,
    thread_id: int,
    sender_bot_id: int,
    sender_bot_username: str,
    text: str,
) -> tuple[bool, str]:
    """Circuit-breaker & anti-loop firewall for Bot-to-Bot Communication Mode.
    Returns (allowed_to_respond, reason).
    """
    global _B2B_BLOCKED_COUNT
    if not get_mode_bool("bot2bot_shield"):
        return False, "shield_off"

    cid = int(chat_id)
    tid = int(thread_id or 0)
    key = (cid, tid)
    now = time.monotonic()

    # 1. Check whitelist (only trusted whitelisted bots can trigger AI conversation!)
    wl = {r["bot_identifier"] for r in list_bot2bot_whitelist()}
    uname_l = str(sender_bot_username or "").lstrip("@").lower()
    id_s = str(int(sender_bot_id))
    if wl and (uname_l not in wl and id_s not in wl):
        _B2B_BLOCKED_COUNT += 1
        return False, "not_in_whitelist"

    # 2. Circuit breaker cooldown check
    if now < _B2B_COOLDOWN_UNTIL.get(key, 0.0):
        _B2B_BLOCKED_COUNT += 1
        return False, "circuit_breaker_cooldown"

    # 3. Duplicate loop payload suppression (60s window)
    norm_txt = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if not norm_txt:
        return False, "empty_bot_text"
    thash = hashlib.sha256(norm_txt.encode("utf-8")).hexdigest()[:16]
    hkey = (cid, tid, thash)
    if now - _B2B_RECENT_HASHES.get(hkey, 0.0) < 60.0:
        _B2B_BLOCKED_COUNT += 1
        return False, "duplicate_loop_blocked"
    _B2B_RECENT_HASHES[hkey] = now

    # 4. Consecutive bot-turn limit (prevents ping-pong infinite loops!)
    max_turns = max(1, min(5, int(get_mode_flag("bot2bot_max_turns") or 2)))
    turns = _B2B_CONSECUTIVE_TURNS.get(key, 0) + 1
    _B2B_CONSECUTIVE_TURNS[key] = turns
    if turns > max_turns:
        cd_sec = max(15, int(get_mode_flag("bot2bot_cooldown_sec") or 60))
        _B2B_COOLDOWN_UNTIL[key] = now + cd_sec
        _B2B_CONSECUTIVE_TURNS[key] = 0
        _B2B_BLOCKED_COUNT += 1
        return False, f"max_consecutive_turns({max_turns})_cooldown_{cd_sec}s"

    return True, "ok"


def get_bot2bot_blocked_count() -> int:
    return int(_B2B_BLOCKED_COUNT)


# ==============================================================================
# 7. INLINE MODE HELPERS (WHISPERS + VERIFIED MCQ SEARCH)
# ==============================================================================
def create_inline_whisper(sender_id: int, sender_name: str, target_username: str, secret_text: str) -> str:
    wid = uuid.uuid4().hex[:10]
    con = _connect()
    try:
        con.execute(
            "INSERT INTO inline_whispers (wid, sender_id, sender_name, target_username, secret_text, peek_count, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
            (wid, int(sender_id), str(sender_name or "User"), str(target_username or "").lstrip("@"), str(secret_text or "")[:800], _now_ist_str()),
        )
        con.commit()
    finally:
        con.close()
    return wid


def get_inline_whisper(wid: str) -> dict[str, Any] | None:
    con = _connect()
    try:
        r = con.execute("SELECT * FROM inline_whispers WHERE wid=?", (str(wid),)).fetchone()
        if not r:
            return None
        con.execute("UPDATE inline_whispers SET peek_count = peek_count + 1 WHERE wid=?", (str(wid),))
        con.commit()
        return dict(r)
    finally:
        con.close()


def search_inline_mcqs(query: str = "", limit: int = 8) -> list[dict[str, Any]]:
    if not QUIZ_DB_PATH.is_file():
        return []
    q = str(query or "").strip()
    con = sqlite3.connect(str(QUIZ_DB_PATH), timeout=10.0)
    con.row_factory = sqlite3.Row
    try:
        if q:
            like = f"%{q}%"
            rows = con.execute(
                """
                SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation
                FROM question_bank
                WHERE LENGTH(TRIM(question_text)) BETWEEN 20 AND 380
                  AND (subject LIKE ? OR chapter LIKE ? OR question_text LIKE ?)
                ORDER BY RANDOM() LIMIT ?
                """,
                (like, like, like, int(limit)),
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation
                FROM question_bank
                WHERE LENGTH(TRIM(question_text)) BETWEEN 20 AND 380
                ORDER BY RANDOM() LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]
    except Exception:
        return []
    finally:
        con.close()


def get_inline_mcq_by_id(qid: int) -> dict[str, Any] | None:
    if not QUIZ_DB_PATH.is_file():
        return None
    con = sqlite3.connect(str(QUIZ_DB_PATH), timeout=10.0)
    con.row_factory = sqlite3.Row
    try:
        r = con.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation FROM question_bank WHERE id=?",
            (int(qid),),
        ).fetchone()
        return dict(r) if r else None
    except Exception:
        return None
    finally:
        con.close()

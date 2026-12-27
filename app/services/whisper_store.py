"""
ELISHA BOT — Isolated SQLite (WAL) + Authenticated Encryption Store
for Command + Auto-Mention DM/Group Whisper System.
Zero extra dependencies; completely separate from ELISHA BOT's main DB.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA_DIR = Path(os.getenv("ELISHA_WHISPER_DATA_DIR", "data"))
DB_PATH = DATA_DIR / "elisha_whisper_v2.db"
KEY_PATH = DATA_DIR / ".whisper_v2.key"

_DB_LOCK = threading.RLock()
_MASTER_KEY: Optional[bytes] = None


def _load_master_key() -> bytes:
    global _MASTER_KEY
    if _MASTER_KEY is not None:
        return _MASTER_KEY

    env_key = os.getenv("WHISPER_SECRET_KEY", "").strip()
    if env_key:
        _MASTER_KEY = hashlib.sha256(env_key.encode("utf-8")).digest()
        return _MASTER_KEY

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_PATH.exists():
        raw = KEY_PATH.read_bytes().strip()
        if len(raw) >= 32:
            _MASTER_KEY = hashlib.sha256(raw).digest()
            return _MASTER_KEY

    raw_new = base64.urlsafe_b64encode(secrets.token_bytes(32))
    KEY_PATH.write_bytes(raw_new)
    try:
        os.chmod(KEY_PATH, 0o600)
    except OSError:
        pass
    _MASTER_KEY = hashlib.sha256(raw_new).digest()
    return _MASTER_KEY


def _derive_subkeys(master: bytes) -> tuple[bytes, bytes]:
    enc_key = hmac.new(master, b"elisha-wh-v2-enc", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"elisha-wh-v2-mac", hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    buf = bytearray()
    counter = 0
    while len(buf) < length:
        buf.extend(hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest())
        counter += 1
    return bytes(buf[:length])


def encrypt_text(plaintext: str) -> str:
    master = _load_master_key()
    enc_key, mac_key = _derive_subkeys(master)
    nonce = secrets.token_bytes(16)
    pt = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    return "wh2:" + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def decrypt_text(stored: str) -> str:
    if not stored.startswith("wh2:"):
        return stored
    master = _load_master_key()
    enc_key, mac_key = _derive_subkeys(master)
    raw = base64.urlsafe_b64decode(stored[4:].encode("ascii"))
    if len(raw) < 48:
        raise ValueError("Corrupted secret payload")
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    expected = hmac.new(mac_key, nonce + ct, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Secret MAC check failed")
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.row_factory = sqlite3.Row
    return conn


def init_whisper_db() -> None:
    _load_master_key()
    with _DB_LOCK, _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS wh_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                full_name TEXT,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_whu_uname ON wh_users(username);
            CREATE INDEX IF NOT EXISTS idx_whu_fname ON wh_users(first_name);

            CREATE TABLE IF NOT EXISTS wh_secrets (
                wid TEXT PRIMARY KEY,
                sender_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                card_message_id INTEGER,
                targets_json TEXT NOT NULL,
                text_enc TEXT NOT NULL,
                mode TEXT NOT NULL,                  -- normal | burn | timed | pin
                pin_hash TEXT,
                created_at REAL NOT NULL,
                expires_at REAL,
                seen_by_json TEXT NOT NULL DEFAULT '[]',
                seen_at TEXT,
                peek_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active' -- active | burned | revoked | expired
            );
            CREATE INDEX IF NOT EXISTS idx_whs_exp ON wh_secrets(status, expires_at);
            CREATE INDEX IF NOT EXISTS idx_whs_sender ON wh_secrets(sender_id);

            CREATE TABLE IF NOT EXISTS wh_blocks (
                blocker_id INTEGER NOT NULL,
                blocked_sender_id INTEGER NOT NULL,
                created_at REAL NOT NULL,
                PRIMARY KEY (blocker_id, blocked_sender_id)
            );
            
            CREATE TABLE IF NOT EXISTS wh_channels (
                channel_id INTEGER PRIMARY KEY,
                username TEXT,
                title TEXT NOT NULL DEFAULT '',
                chat_type TEXT NOT NULL DEFAULT 'channel',
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_whc_uname ON wh_channels(username);

            CREATE TABLE IF NOT EXISTS wh_channel_links (
                channel_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                channel_username TEXT DEFAULT '',
                channel_title TEXT DEFAULT '',
                role TEXT NOT NULL DEFAULT 'creator',
                verified_via TEXT NOT NULL DEFAULT 'telegram_api',
                linked_at REAL NOT NULL,
                PRIMARY KEY (channel_id, user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_whcl_user ON wh_channel_links(user_id);
            CREATE INDEX IF NOT EXISTS idx_whcl_uname ON wh_channel_links(channel_username);

            CREATE TABLE IF NOT EXISTS wh_channel_challenges (
                user_id INTEGER PRIMARY KEY,
                channel_ref TEXT NOT NULL,
                channel_id INTEGER NOT NULL DEFAULT 0,
                channel_username TEXT DEFAULT '',
                channel_title TEXT DEFAULT '',
                code TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            """
        )


def upsert_user(
    user_id: int,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
) -> None:
    uname = username.lower() if username else None
    fname = unicodedata.normalize("NFKC", (first_name or "")).strip()
    lname = unicodedata.normalize("NFKC", (last_name or "")).strip()
    full_name = f"{fname} {lname}".strip() or f"User {user_id}"
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT INTO wh_users (user_id, username, first_name, full_name, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                full_name = excluded.full_name,
                updated_at = excluded.updated_at
            """,
            (user_id, uname, fname.lower(), full_name, time.time()),
        )


def find_by_username(uname: str) -> Optional[Dict[str, Any]]:
    clean = uname.lstrip("@").lower()
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT user_id, username, full_name FROM wh_users WHERE username = ?",
            (clean,),
        ).fetchone()
    return dict(row) if row else None


def find_by_id(uid: int) -> Optional[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT user_id, username, full_name FROM wh_users WHERE user_id = ?",
            (uid,),
        ).fetchone()
    return dict(row) if row else None


def search_by_name(query_text: str, limit: int = 5) -> List[Dict[str, Any]]:
    norm = unicodedata.normalize("NFKC", query_text).strip().lower()
    if not norm:
        return []
    q_pre = f"{norm}%"
    q_sub = f"%{norm}%"
    with _DB_LOCK, _connect() as conn:
        rows = conn.execute(
            """
            SELECT user_id, username, full_name FROM wh_users
            WHERE first_name LIKE ? OR LOWER(full_name) LIKE ? OR username LIKE ?
            ORDER BY
                CASE WHEN first_name LIKE ? THEN 0 ELSE 1 END,
                updated_at DESC
            LIMIT ?
            """,
            (q_pre, q_sub, q_pre, q_pre, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def hash_pin(wid: str, pin: str) -> str:
    return hashlib.sha256(f"{wid}:{pin}".encode("utf-8")).hexdigest()


def verify_pin(wid: str, pin: str, expected_hash: Optional[str]) -> bool:
    if not expected_hash:
        return True
    return hmac.compare_digest(hash_pin(wid, pin), expected_hash)


def _row_to_secret(row: sqlite3.Row) -> Dict[str, Any]:
    text_plain = ""
    if row["text_enc"]:
        try:
            text_plain = decrypt_text(row["text_enc"])
        except Exception:
            text_plain = "[Payload unavailable]"
    return {
        "wid": row["wid"],
        "sender_id": row["sender_id"],
        "chat_id": row["chat_id"],
        "card_message_id": row["card_message_id"],
        "targets": json.loads(row["targets_json"]),
        "text": text_plain,
        "mode": row["mode"],
        "pin_hash": row["pin_hash"],
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "seen_by": json.loads(row["seen_by_json"]),
        "seen_at": row["seen_at"],
        "peek_count": row["peek_count"],
        "status": row["status"],
    }


def save_secret(w: Dict[str, Any]) -> None:
    enc = encrypt_text(w["text"]) if w.get("text") else ""
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO wh_secrets (
                wid, sender_id, chat_id, card_message_id, targets_json,
                text_enc, mode, pin_hash, created_at, expires_at,
                seen_by_json, seen_at, peek_count, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                w["wid"],
                w["sender_id"],
                w["chat_id"],
                w.get("card_message_id"),
                json.dumps(w["targets"], ensure_ascii=False),
                enc,
                w["mode"],
                w.get("pin_hash"),
                w["created_at"],
                w.get("expires_at"),
                json.dumps(w.get("seen_by", [])),
                w.get("seen_at"),
                w.get("peek_count", 0),
                w.get("status", "active"),
            ),
        )


def get_secret(wid: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        row = conn.execute("SELECT * FROM wh_secrets WHERE wid = ?", (wid,)).fetchone()
    return _row_to_secret(row) if row else None


def update_secret(wid: str, **kwargs: Any) -> None:
    if not kwargs:
        return
    cols: List[str] = []
    vals: List[Any] = []
    for k, v in kwargs.items():
        if k == "text":
            cols.append("text_enc = ?")
            vals.append(encrypt_text(v) if v else "")
        elif k == "seen_by":
            cols.append("seen_by_json = ?")
            vals.append(json.dumps(v))
        elif k == "targets":
            cols.append("targets_json = ?")
            vals.append(json.dumps(v, ensure_ascii=False))
        else:
            cols.append(f"{k} = ?")
            vals.append(v)
    vals.append(wid)
    with _DB_LOCK, _connect() as conn:
        conn.execute(f"UPDATE wh_secrets SET {', '.join(cols)} WHERE wid = ?", vals)


def increment_peek(wid: str) -> int:
    with _DB_LOCK, _connect() as conn:
        conn.execute("UPDATE wh_secrets SET peek_count = peek_count + 1 WHERE wid = ?", (wid,))
        row = conn.execute("SELECT peek_count FROM wh_secrets WHERE wid = ?", (wid,)).fetchone()
    return int(row["peek_count"]) if row else 0


def burn_secret_payload(wid: str, seen_by: List[int], seen_at: str) -> None:
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            UPDATE wh_secrets
            SET status = 'burned', text_enc = '', seen_by_json = ?, seen_at = ?
            WHERE wid = ?
            """,
            (json.dumps(seen_by), seen_at, wid),
        )


def list_active_timed_secrets() -> List[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM wh_secrets WHERE status = 'active' AND expires_at IS NOT NULL"
        ).fetchall()
    return [_row_to_secret(r) for r in rows]


def get_user_stats(user_id: int) -> Dict[str, int]:
    with _DB_LOCK, _connect() as conn:
        sent = conn.execute(
            "SELECT COUNT(*) AS c FROM wh_secrets WHERE sender_id = ?", (user_id,)
        ).fetchone()["c"]
        active = conn.execute(
            "SELECT COUNT(*) AS c FROM wh_secrets WHERE sender_id = ? AND status = 'active'",
            (user_id,),
        ).fetchone()["c"]
        blocked = conn.execute(
            "SELECT COUNT(*) AS c FROM wh_blocks WHERE blocker_id = ?", (user_id,)
        ).fetchone()["c"]
        indexed = conn.execute("SELECT COUNT(*) AS c FROM wh_users").fetchone()["c"]
    return {
        "sent": int(sent),
        "active": int(active),
        "blocked": int(blocked),
        "indexed": int(indexed),
    }


def is_blocked(blocker_id: int, sender_id: int) -> bool:
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM wh_blocks WHERE blocker_id = ? AND blocked_sender_id = ?",
            (blocker_id, sender_id),
        ).fetchone()
    return bool(row)


def block_sender(blocker_id: int, sender_id: int) -> None:
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO wh_blocks (blocker_id, blocked_sender_id, created_at) VALUES (?, ?, ?)",
            (blocker_id, sender_id, time.time()),
        )


def unblock_all(blocker_id: int) -> int:
    with _DB_LOCK, _connect() as conn:
        cur = conn.execute("DELETE FROM wh_blocks WHERE blocker_id = ?", (blocker_id,))
    return int(cur.rowcount)


# ---------------------------------------------------------------------------
# v103.0 Channel Directory, Ownership Links & Zero-Admin Bio-Code Verification
# ---------------------------------------------------------------------------
def upsert_channel(
    channel_id: int,
    username: Optional[str] = None,
    title: Optional[str] = None,
    chat_type: str = "channel",
) -> None:
    if not channel_id or int(channel_id) >= 0:
        return
    uname = str(username or "").lstrip("@").lower() or None
    ttl = unicodedata.normalize("NFKC", str(title or "")).strip()[:90] or f"Channel {channel_id}"
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT INTO wh_channels (channel_id, username, title, chat_type, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(channel_id) DO UPDATE SET
                username = COALESCE(excluded.username, wh_channels.username),
                title = CASE WHEN excluded.title <> '' THEN excluded.title ELSE wh_channels.title END,
                chat_type = excluded.chat_type,
                updated_at = excluded.updated_at
            """,
            (int(channel_id), uname, ttl, str(chat_type or "channel"), time.time()),
        )


def find_channel_by_id(channel_id: int) -> Optional[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT channel_id, username, title, chat_type FROM wh_channels WHERE channel_id = ?",
            (int(channel_id),),
        ).fetchone()
    return dict(row) if row else None


def find_channel_by_username(uname: str) -> Optional[Dict[str, Any]]:
    clean = str(uname or "").lstrip("@").lower()
    if not clean:
        return None
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT channel_id, username, title, chat_type FROM wh_channels WHERE username = ?",
            (clean,),
        ).fetchone()
    return dict(row) if row else None


def link_channel_owner(
    channel_id: int,
    user_id: int,
    *,
    channel_username: Optional[str] = None,
    channel_title: Optional[str] = None,
    role: str = "creator",
    verified_via: str = "telegram_api",
) -> None:
    if not channel_id or not user_id:
        return
    uname = str(channel_username or "").lstrip("@").lower()
    ttl = unicodedata.normalize("NFKC", str(channel_title or "")).strip()[:90]
    upsert_channel(int(channel_id), uname or None, ttl or None)
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT INTO wh_channel_links (
                channel_id, user_id, channel_username, channel_title, role, verified_via, linked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(channel_id, user_id) DO UPDATE SET
                channel_username = CASE WHEN excluded.channel_username <> '' THEN excluded.channel_username ELSE wh_channel_links.channel_username END,
                channel_title = CASE WHEN excluded.channel_title <> '' THEN excluded.channel_title ELSE wh_channel_links.channel_title END,
                role = excluded.role,
                verified_via = excluded.verified_via,
                linked_at = excluded.linked_at
            """,
            (int(channel_id), int(user_id), uname, ttl, str(role), str(verified_via), time.time()),
        )


def unlink_channel_owner(channel_id: int, user_id: int) -> int:
    with _DB_LOCK, _connect() as conn:
        cur = conn.execute(
            "DELETE FROM wh_channel_links WHERE channel_id = ? AND user_id = ?",
            (int(channel_id), int(user_id)),
        )
    return int(cur.rowcount)


def is_verified_channel_owner(
    user_id: int,
    *,
    channel_id: int = 0,
    channel_username: str = "",
) -> bool:
    uid = int(user_id or 0)
    cid = int(channel_id or 0)
    uname = str(channel_username or "").lstrip("@").lower()
    if uid <= 0 or (cid == 0 and not uname):
        return False
    with _DB_LOCK, _connect() as conn:
        if cid < 0:
            row = conn.execute(
                "SELECT 1 FROM wh_channel_links WHERE channel_id = ? AND user_id = ?",
                (cid, uid),
            ).fetchone()
            if row:
                return True
        if uname:
            row = conn.execute(
                "SELECT 1 FROM wh_channel_links WHERE LOWER(channel_username) = ? AND user_id = ?",
                (uname, uid),
            ).fetchone()
            if row:
                return True
    return False


def list_user_linked_channels(user_id: int) -> List[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        rows = conn.execute(
            """
            SELECT channel_id, channel_username, channel_title, role, verified_via, linked_at
            FROM wh_channel_links
            WHERE user_id = ?
            ORDER BY linked_at DESC
            """,
            (int(user_id),),
        ).fetchall()
    return [dict(r) for r in rows]


def save_channel_verify_challenge(
    user_id: int,
    *,
    channel_ref: str,
    channel_id: int,
    channel_username: str,
    channel_title: str,
    code: str,
) -> None:
    with _DB_LOCK, _connect() as conn:
        conn.execute(
            """
            INSERT INTO wh_channel_challenges (
                user_id, channel_ref, channel_id, channel_username, channel_title, code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                channel_ref = excluded.channel_ref,
                channel_id = excluded.channel_id,
                channel_username = excluded.channel_username,
                channel_title = excluded.channel_title,
                code = excluded.code,
                created_at = excluded.created_at
            """,
            (int(user_id), channel_ref, int(channel_id), channel_username.lstrip("@").lower(), channel_title[:90], code, time.time()),
        )


def get_channel_verify_challenge(user_id: int) -> Optional[Dict[str, Any]]:
    with _DB_LOCK, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM wh_channel_challenges WHERE user_id = ?",
            (int(user_id),),
        ).fetchone()
    return dict(row) if row else None


def clear_channel_verify_challenge(user_id: int) -> None:
    with _DB_LOCK, _connect() as conn:
        conn.execute("DELETE FROM wh_channel_challenges WHERE user_id = ?", (int(user_id),))

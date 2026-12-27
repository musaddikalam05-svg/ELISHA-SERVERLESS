"""SQLite + O(1) in-memory cache store for Elisha Owner Natural-Language Moderation Engine."""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("ELISHA_OWNER_MOD_DB", str(ROOT / "app" / "data" / "owner_nl_mod.db")))

VALID_MEDIA_TYPES: tuple[str, ...] = (
    "sticker",
    "gif",
    "photo",
    "video",
    "videonote",
    "voice",
    "audio",
    "document",
    "poll",
    "link",
    "forward",
    "media",
    "all",
)

MEDIA_LABELS: dict[str, str] = {
    "sticker": "Stickers",
    "gif": "GIFs",
    "photo": "Photos",
    "video": "Videos",
    "videonote": "Video Notes",
    "voice": "Voice Notes",
    "audio": "Audio",
    "document": "Documents/Files",
    "poll": "Polls",
    "link": "Links/URLs",
    "forward": "Forwarded Messages",
    "media": "All Media",
    "all": "All Messages",
}

MEDIA_EXPANSION = {"sticker", "gif", "photo", "video", "videonote", "voice", "audio", "document", "poll"}

_LOCK = threading.RLock()
_INITIALIZED = False

# Fast O(1) RAM caches
# (chat_id, user_id) -> list[dict(media_type, topic_id, expires_at, display_name)]
_USER_BLOCKS: dict[tuple[int, int], list[dict[str, Any]]] = {}
# (chat_id, topic_id_or_0) -> dict[media_type, float_expires_at]
_TOPIC_LOCKS: dict[tuple[int, int], dict[str, float]] = {}
# (chat_id, topic_id_or_0) -> int delay_seconds
_SLOWMODE: dict[tuple[int, int], int] = {}
# (chat_id, topic_id_or_0, user_id) -> float last_msg_ts
_SLOWMODE_LAST: dict[tuple[int, int, int], float] = {}
# (chat_id, username_lower) -> (user_id, full_name)
_SEEN_USERNAMES: dict[tuple[int, str], tuple[int, str]] = {}


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA busy_timeout=10000')
    conn.row_factory = sqlite3.Row
    return conn


def init_store() -> None:
    global _INITIALIZED
    with _LOCK:
        if _INITIALIZED:
            return
        with _conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS owner_user_media_blocks (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    topic_id INTEGER NOT NULL DEFAULT 0,
                    media_type TEXT NOT NULL,
                    expires_at REAL NOT NULL DEFAULT 0,
                    display_name TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, user_id, topic_id, media_type)
                );
                CREATE TABLE IF NOT EXISTS owner_topic_locks (
                    chat_id INTEGER NOT NULL,
                    topic_id INTEGER NOT NULL DEFAULT 0,
                    media_type TEXT NOT NULL,
                    expires_at REAL NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, topic_id, media_type)
                );
                CREATE TABLE IF NOT EXISTS owner_slowmode (
                    chat_id INTEGER NOT NULL,
                    topic_id INTEGER NOT NULL DEFAULT 0,
                    delay_seconds INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, topic_id)
                );
                CREATE TABLE IF NOT EXISTS owner_seen_users (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS owner_user_warns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                );
            """)
            now = time.time()
            _USER_BLOCKS.clear()
            for r in c.execute("SELECT * FROM owner_user_media_blocks"):
                exp = float(r["expires_at"] or 0)
                if exp > 0 and exp <= now:
                    continue
                key = (int(r["chat_id"]), int(r["user_id"]))
                _USER_BLOCKS.setdefault(key, []).append({
                    "topic_id": int(r["topic_id"] or 0),
                    "media_type": str(r["media_type"]),
                    "expires_at": exp,
                    "display_name": str(r["display_name"] or ""),
                })

            _TOPIC_LOCKS.clear()
            for r in c.execute("SELECT * FROM owner_topic_locks"):
                exp = float(r["expires_at"] or 0)
                if exp > 0 and exp <= now:
                    continue
                tkey = (int(r["chat_id"]), int(r["topic_id"] or 0))
                _TOPIC_LOCKS.setdefault(tkey, {})[str(r["media_type"])] = exp

            _SLOWMODE.clear()
            for r in c.execute("SELECT * FROM owner_slowmode WHERE delay_seconds > 0"):
                _SLOWMODE[(int(r["chat_id"]), int(r["topic_id"] or 0))] = int(r["delay_seconds"])

            _SEEN_USERNAMES.clear()
            for r in c.execute("SELECT chat_id, user_id, username, full_name FROM owner_seen_users WHERE username != ''"):
                _SEEN_USERNAMES[(int(r["chat_id"]), str(r["username"]).lower())] = (
                    int(r["user_id"]),
                    str(r["full_name"] or ""),
                )
        _INITIALIZED = True


def normalize_media_types(raw_types: list[str] | tuple[str, ...] | str) -> list[str]:
    if isinstance(raw_types, str):
        raw_types = [raw_types]
    alias = {
        "stickers": "sticker", "stiker": "sticker", "stikers": "sticker",
        "gifs": "gif", "animation": "gif", "animations": "gif",
        "photos": "photo", "pic": "photo", "pics": "photo", "image": "photo", "images": "photo", "picture": "photo", "pictures": "photo",
        "videos": "video", "vid": "video", "vids": "video",
        "video_note": "videonote", "video_notes": "videonote", "roundvideo": "videonote", "circle": "videonote",
        "voices": "voice", "voice_note": "voice", "vn": "voice", "mic": "voice",
        "audios": "audio", "music": "audio", "song": "audio", "songs": "audio",
        "documents": "document", "doc": "document", "docs": "document", "file": "document", "files": "document", "pdf": "document", "pdfs": "document",
        "polls": "poll", "quiz": "poll",
        "links": "link", "url": "link", "urls": "link", "invite": "link",
        "forwards": "forward", "forwarded": "forward", "fwd": "forward",
        "all_media": "media",
        "everything": "all", "messages": "all", "chat": "all", "text": "all",
    }
    out: list[str] = []
    for item in raw_types or []:
        t = str(item or "").strip().lower().replace("-", "_").replace(" ", "_")
        t = alias.get(t, t)
        if t in VALID_MEDIA_TYPES and t not in out:
            out.append(t)
    return out


# ---------------- USER SURGICAL BLOCKS ----------------
def set_user_media_block(
    chat_id: int,
    user_id: int,
    media_types: list[str],
    *,
    topic_id: int = 0,
    duration_seconds: int = 0,
    display_name: str = "",
) -> list[str]:
    init_store()
    types_clean = normalize_media_types(media_types)
    if not types_clean:
        return []
    now = time.time()
    expires_at = (now + duration_seconds) if duration_seconds > 0 else 0.0
    cid, uid, tid = int(chat_id), int(user_id), int(topic_id or 0)

    with _LOCK:
        with _conn() as c:
            for mt in types_clean:
                c.execute("""
                    INSERT INTO owner_user_media_blocks
                        (chat_id, user_id, topic_id, media_type, expires_at, display_name, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chat_id, user_id, topic_id, media_type)
                    DO UPDATE SET expires_at=excluded.expires_at,
                                  display_name=COALESCE(NULLIF(excluded.display_name, ''), display_name),
                                  created_at=excluded.created_at
                """, (cid, uid, tid, mt, expires_at, display_name or "", now))
        cur = _USER_BLOCKS.setdefault((cid, uid), [])
        for mt in types_clean:
            cur = [r for r in cur if not (r["topic_id"] == tid and r["media_type"] == mt)]
            cur.append({
                "topic_id": tid,
                "media_type": mt,
                "expires_at": expires_at,
                "display_name": display_name or "",
            })
        _USER_BLOCKS[(cid, uid)] = cur
    return types_clean


def remove_user_media_block(
    chat_id: int,
    user_id: int,
    media_types: list[str] | None = None,
    *,
    topic_id: int | None = None,
) -> list[str]:
    init_store()
    cid, uid = int(chat_id), int(user_id)
    types_clean = normalize_media_types(media_types or [])
    clear_all = (not types_clean) or ("all" in types_clean)

    with _LOCK:
        cur = list(_USER_BLOCKS.get((cid, uid), []))
        removed: list[str] = []
        kept: list[dict[str, Any]] = []
        for r in cur:
            tid_match = (topic_id is None) or (r["topic_id"] in (0, int(topic_id)))
            mt_match = clear_all or (r["media_type"] in types_clean)
            if tid_match and mt_match:
                if r["media_type"] not in removed:
                    removed.append(r["media_type"])
            else:
                kept.append(r)

        if kept:
            _USER_BLOCKS[(cid, uid)] = kept
        else:
            _USER_BLOCKS.pop((cid, uid), None)

        with _conn() as c:
            if clear_all and topic_id is None:
                c.execute("DELETE FROM owner_user_media_blocks WHERE chat_id=? AND user_id=?", (cid, uid))
            elif clear_all:
                c.execute(
                    "DELETE FROM owner_user_media_blocks WHERE chat_id=? AND user_id=? AND topic_id IN (0, ?)",
                    (cid, uid, int(topic_id)),
                )
            else:
                for mt in types_clean:
                    if topic_id is None:
                        c.execute(
                            "DELETE FROM owner_user_media_blocks WHERE chat_id=? AND user_id=? AND media_type=?",
                            (cid, uid, mt),
                        )
                    else:
                        c.execute(
                            "DELETE FROM owner_user_media_blocks WHERE chat_id=? AND user_id=? AND topic_id IN (0, ?) AND media_type=?",
                            (cid, uid, int(topic_id), mt),
                        )
    return removed


def check_user_message_blocked(chat_id: int, user_id: int, topic_id: int, msg_types: set[str]) -> str | None:
    """O(1) hot-path check: returns matched blocked media_type or None."""
    init_store()
    key = (int(chat_id), int(user_id))
    rules = _USER_BLOCKS.get(key)
    if not rules:
        return None
    now = time.time()
    tid = int(topic_id or 0)
    expired_any = False
    matched: str | None = None

    for r in rules:
        exp = float(r.get("expires_at") or 0)
        if exp > 0 and exp <= now:
            expired_any = True
            continue
        r_tid = int(r.get("topic_id") or 0)
        if r_tid != 0 and r_tid != tid:
            continue
        mt = r["media_type"]
        if mt == "all":
            matched = "all"
            break
        if mt == "media" and (msg_types & MEDIA_EXPANSION):
            matched = "media"
            break
        if mt in msg_types:
            matched = mt
            break

    if expired_any:
        with _LOCK:
            fresh = [r for r in _USER_BLOCKS.get(key, []) if not (r["expires_at"] > 0 and r["expires_at"] <= now)]
            if fresh:
                _USER_BLOCKS[key] = fresh
            else:
                _USER_BLOCKS.pop(key, None)
            try:
                with _conn() as c:
                    c.execute(
                        "DELETE FROM owner_user_media_blocks WHERE chat_id=? AND user_id=? AND expires_at > 0 AND expires_at <= ?",
                        (int(chat_id), int(user_id), now),
                    )
            except Exception:
                pass
    return matched


# ---------------- TOPIC / GROUP LOCKS ----------------
def set_topic_lock(
    chat_id: int,
    topic_id: int,
    media_types: list[str],
    *,
    duration_seconds: int = 0,
) -> list[str]:
    init_store()
    types_clean = normalize_media_types(media_types)
    if not types_clean:
        return []
    now = time.time()
    expires_at = (now + duration_seconds) if duration_seconds > 0 else 0.0
    cid, tid = int(chat_id), int(topic_id or 0)

    with _LOCK:
        with _conn() as c:
            for mt in types_clean:
                c.execute("""
                    INSERT INTO owner_topic_locks (chat_id, topic_id, media_type, expires_at, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(chat_id, topic_id, media_type)
                    DO UPDATE SET expires_at=excluded.expires_at, created_at=excluded.created_at
                """, (cid, tid, mt, expires_at, now))
        d = _TOPIC_LOCKS.setdefault((cid, tid), {})
        for mt in types_clean:
            d[mt] = expires_at
    return types_clean


def remove_topic_lock(chat_id: int, topic_id: int, media_types: list[str] | None = None) -> list[str]:
    init_store()
    cid, tid = int(chat_id), int(topic_id or 0)
    types_clean = normalize_media_types(media_types or [])
    clear_all = (not types_clean) or ("all" in types_clean)

    with _LOCK:
        d = _TOPIC_LOCKS.get((cid, tid), {})
        removed: list[str] = []
        if clear_all:
            removed = list(d.keys())
            _TOPIC_LOCKS.pop((cid, tid), None)
        else:
            for mt in types_clean:
                if mt in d:
                    d.pop(mt, None)
                    removed.append(mt)
            if not d:
                _TOPIC_LOCKS.pop((cid, tid), None)

        with _conn() as c:
            if clear_all:
                c.execute("DELETE FROM owner_topic_locks WHERE chat_id=? AND topic_id=?", (cid, tid))
            else:
                for mt in types_clean:
                    c.execute(
                        "DELETE FROM owner_topic_locks WHERE chat_id=? AND topic_id=? AND media_type=?",
                        (cid, tid, mt),
                    )
    return removed


def check_topic_locked(chat_id: int, topic_id: int, msg_types: set[str]) -> str | None:
    """O(1) hot-path check for topic-specific OR group-wide (topic_id=0) locks."""
    init_store()
    now = time.time()
    cid, tid = int(chat_id), int(topic_id or 0)
    check_keys = [(cid, tid)] if tid == 0 else [(cid, tid), (cid, 0)]

    for key in check_keys:
        locks = _TOPIC_LOCKS.get(key)
        if not locks:
            continue
        expired = [mt for mt, exp in locks.items() if exp > 0 and exp <= now]
        if expired:
            with _LOCK:
                for mt in expired:
                    locks.pop(mt, None)
                if not locks:
                    _TOPIC_LOCKS.pop(key, None)
                try:
                    with _conn() as c:
                        c.execute(
                            "DELETE FROM owner_topic_locks WHERE chat_id=? AND topic_id=? AND expires_at > 0 AND expires_at <= ?",
                            (key[0], key[1], now),
                        )
                except Exception:
                    pass
        if not locks:
            continue
        if "all" in locks:
            return "all"
        if "media" in locks and (msg_types & MEDIA_EXPANSION):
            return "media"
        for mt in msg_types:
            if mt in locks:
                return mt
    return None


# ---------------- BOT-ENFORCED SLOWMODE ----------------
def set_slowmode(chat_id: int, topic_id: int, delay_seconds: int) -> int:
    init_store()
    cid, tid = int(chat_id), int(topic_id or 0)
    delay = max(0, min(int(delay_seconds or 0), 3600))
    now = time.time()
    with _LOCK:
        if delay <= 0:
            _SLOWMODE.pop((cid, tid), None)
        else:
            _SLOWMODE[(cid, tid)] = delay
        with _conn() as c:
            if delay <= 0:
                c.execute("DELETE FROM owner_slowmode WHERE chat_id=? AND topic_id=?", (cid, tid))
            else:
                c.execute("""
                    INSERT INTO owner_slowmode (chat_id, topic_id, delay_seconds, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(chat_id, topic_id)
                    DO UPDATE SET delay_seconds=excluded.delay_seconds, updated_at=excluded.updated_at
                """, (cid, tid, delay, now))
    return delay


def check_slowmode_violation(chat_id: int, topic_id: int, user_id: int) -> int:
    """Returns remaining wait seconds if user violated slowmode, else 0."""
    init_store()
    cid, tid, uid = int(chat_id), int(topic_id or 0), int(user_id)
    delay = _SLOWMODE.get((cid, tid)) or _SLOWMODE.get((cid, 0)) or 0
    if delay <= 0:
        return 0
    scope_tid = tid if (cid, tid) in _SLOWMODE else 0
    now = time.time()
    skey = (cid, scope_tid, uid)
    last_ts = _SLOWMODE_LAST.get(skey, 0.0)
    if last_ts > 0 and (now - last_ts) < delay:
        return max(1, int(delay - (now - last_ts) + 0.99))
    _SLOWMODE_LAST[skey] = now
    if len(_SLOWMODE_LAST) > 10_000:
        cutoff = now - 3600
        for k in [k for k, v in list(_SLOWMODE_LAST.items()) if v < cutoff]:
            _SLOWMODE_LAST.pop(k, None)
    return 0


# ---------------- SEEN USERS & WARNS ----------------
def remember_user(chat_id: int, user_id: int, username: str | None, full_name: str | None) -> None:
    if not chat_id or not user_id:
        return
    init_store()
    uname = str(username or "").lstrip("@").strip().lower()
    fname = str(full_name or "").strip()[:120]
    if not uname:
        return
    key = (int(chat_id), uname)
    prev = _SEEN_USERNAMES.get(key)
    if prev and prev[0] == int(user_id) and prev[1] == fname:
        return
    _SEEN_USERNAMES[key] = (int(user_id), fname)
    try:
        with _LOCK:
            with _conn() as c:
                c.execute("""
                    INSERT INTO owner_seen_users (chat_id, user_id, username, full_name, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(chat_id, user_id)
                    DO UPDATE SET username=excluded.username, full_name=excluded.full_name, updated_at=excluded.updated_at
                """, (int(chat_id), int(user_id), uname, fname, time.time()))
    except Exception:
        pass


def lookup_user_by_username(chat_id: int, username: str) -> tuple[int, str] | None:
    init_store()
    uname = str(username or "").lstrip("@").strip().lower()
    if not uname:
        return None
    hit = _SEEN_USERNAMES.get((int(chat_id), uname))
    if hit:
        return hit
    # Fallback: check across all chats in our seen table
    for (_cid, u), val in list(_SEEN_USERNAMES.items()):
        if u == uname:
            return val
    # Fallback: scan main elisha.db if present
    for db_cand in (ROOT / "elisha.db", ROOT / "app" / "data" / "elisha.db"):
        if not db_cand.is_file():
            continue
        try:
            with sqlite3.connect(str(db_cand), timeout=3) as c:
                for tbl in ("users", "group_members", "tracked_users", "sangmata_users"):
                    try:
                        cols = {r[1] for r in c.execute(f"PRAGMA table_info({tbl})").fetchall()}
                        if "username" in cols and ("user_id" in cols or "telegram_id" in cols or "id" in cols):
                            id_col = "user_id" if "user_id" in cols else ("telegram_id" if "telegram_id" in cols else "id")
                            name_col = "full_name" if "full_name" in cols else ("first_name" if "first_name" in cols else "username")
                            row = c.execute(
                                f"SELECT {id_col}, {name_col} FROM {tbl} WHERE LOWER(REPLACE(username, '@', '')) = ? LIMIT 1",
                                (uname,),
                            ).fetchone()
                            if row and row[0]:
                                return int(row[0]), str(row[1] or f"@{uname}")
                    except Exception:
                        continue
        except Exception:
            continue
    return None


def add_user_warn(chat_id: int, user_id: int, reason: str = "") -> int:
    init_store()
    with _LOCK:
        with _conn() as c:
            c.execute(
                "INSERT INTO owner_user_warns (chat_id, user_id, reason, created_at) VALUES (?, ?, ?, ?)",
                (int(chat_id), int(user_id), str(reason or "")[:200], time.time()),
            )
            cnt = int(c.execute(
                "SELECT COUNT(*) FROM owner_user_warns WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            ).scalar() if False else c.execute(
                "SELECT COUNT(*) FROM owner_user_warns WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            ).fetchone()[0])
    return cnt


def clear_user_warns(chat_id: int, user_id: int) -> int:
    init_store()
    with _LOCK:
        with _conn() as c:
            cur = c.execute(
                "DELETE FROM owner_user_warns WHERE chat_id=? AND user_id=?",
                (int(chat_id), int(user_id)),
            )
            return int(cur.rowcount or 0)


def get_chat_active_rules(chat_id: int) -> dict[str, Any]:
    init_store()
    now = time.time()
    cid = int(chat_id)
    user_rules: list[dict[str, Any]] = []
    for (c, uid), rules in list(_USER_BLOCKS.items()):
        if c != cid:
            continue
        active = [r for r in rules if not (r["expires_at"] > 0 and r["expires_at"] <= now)]
        if active:
            user_rules.append({"user_id": uid, "rules": active})

    topic_rules: dict[int, list[str]] = {}
    for (c, tid), d in list(_TOPIC_LOCKS.items()):
        if c != cid:
            continue
        active = [mt for mt, exp in d.items() if not (exp > 0 and exp <= now)]
        if active:
            topic_rules[tid] = active

    slowmodes = {tid: sec for (c, tid), sec in list(_SLOWMODE.items()) if c == cid and sec > 0}
    return {"users": user_rules, "topics": topic_rules, "slowmodes": slowmodes}

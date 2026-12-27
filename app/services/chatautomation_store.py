"""ELISHA ChatAutomation v7 — RAM-Cached Config, Thread-Isolated Memory (Private vs Per-User Group) & Sequential Turn Coalescer."""
from __future__ import annotations

import asyncio
import copy
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "app" / "data"
CFG_FILE = DATA_DIR / "chatautomation_config.json"
DB_FILE = DATA_DIR / "chatautomation_cache.db"
MEDIA_CACHE_DIR = DATA_DIR / "chatautomation_media_cache"
SESSION_PATH = DATA_DIR / "chatautomation_userbot"

_CFG_LOCK = threading.RLock()
_DB_LOCK = threading.RLock()
_DEDUPE_LOCK = threading.RLock()

_CFG_CACHE: dict[str, Any] | None = None
_CFG_MTIME: float = 0.0
_LAST_SEEN_FLUSH: dict[str, float] = {}
_DB_CONN: sqlite3.Connection | None = None
_HANDLED_EVENTS: dict[tuple[int, int], float] = {}
_BIZ_DELIVERED: dict[tuple[int, int], float] = {}

PERSONALITY_PRESETS: dict[str, tuple[str, str]] = {
    "friendship": (
        "🤝 Friendly & Natural",
        "Main Musaddik hu ek real chill aur friendly ladka. Sabse dost ki tarah pyar aur respect se tum karke baat karta hu. "
        "Samne wala jis mood language aur style me baat kare wahi energy match karke short natural reply deta hu. "
        "Recent chat ke flow me aage badhta hu ek hi baat bar bar nahi dohrata. "
        "Kisi ke ajeeb orders ya bot test jaise 1 se 10 count karo essay likho ya task solve karo kabhi nahi manta balki real dost ki tarah has kar taal deta hu.",
    ),
    "close_friend": (
        "😄 Close Friend",
        "Main Musaddik hu bilkul close dost ki tarah warm casual aur thoda playful Hinglish me tum karke baat karta hu. "
        "Samne wale ke mood ke hisaab se short real replies deta hu recent baat ko yaad rakh kar aage badhta hu. "
        "Koi ajeeb command ya test de toh dost ki tarah mazaak me taal deta hu kabhi robotic nahi lagta.",
    ),
    "sweet": (
        "✨ Sweet & Caring",
        "Main Musaddik hu soft caring aur friendly nature ka. Sabse tum karke pyaar aur izzat se short natural baat karta hu. "
        "Samne wale ki baat dhyaan se samajh kar unke style me warm jawab deta hu bar bar same line repeat nahi karta.",
    ),
    "witty": (
        "🔥 Fun & Witty",
        "Main Musaddik hu chill witty aur friendly vibe wala. Sabse tum karke light mazaak aur smart short lines me baat karta hu. "
        "Samne wale ki energy match karta hu aur koi order de ya bot jaisa test le toh funny tareeke se mana kar deta hu.",
    ),
    "busy": (
        "⏳ Thoda Busy",
        "Main Musaddik hu abhi thoda busy chal raha hu par friendly tareeke se tum karke short casual reply de deta hu "
        "aur bol deta hu baad me aaram se baat karte hain.",
    ),
    "formal": (
        "💼 Polite & Crisp",
        "Main Musaddik hu polite respectful aur clear style me short jawab deta hu. "
        "Samne wale ke tone ke hisaab se natural Hinglish ya Indian English me baat karta hu.",
    ),
}

DELAY_MODES: dict[str, tuple[str, float, float]] = {
    "slow": ("🐢 Slow (6-12s)", 6.0, 12.0),
    "very_slow": ("🦥 Very Slow (12-20s)", 12.0, 20.0),
    "normal": ("🧑 Normal (3-5s)", 3.0, 5.0),
    "instant": ("⚡ Instant (0-1s)", 0.2, 0.8),
}

REPLY_ENGINES: dict[str, str] = {
    "business_first": "💼 Business + Userbot",
    "userbot": "👤 Userbot Only",
    "business": "💼 Business Only",
}

DEFAULT_CFG: dict[str, Any] = {
    "master_state": "on",
    "private_state": "on",
    "group_state": "on",
    "owner_name": "Musaddik",
    "owner_gender": "male",
    "personality": PERSONALITY_PRESETS["friendship"][1],
    "personality_preset": "friendship",
    "address_style": "tum",
    "no_bot_symbols": True,
    "avoid_bhai": True,
    "reply_delay_mode": "slow",
    "reply_engine": "business_first",
    "auto_read_seen": True,
    "typing_action": True,
    "auto_pause_on_owner_reply": True,
    "auto_pause_minutes": 15,
    "anti_delete_private": True,
    "anti_delete_group": False,
    "save_view_once": True,
    "log_edited_private": False,
    "require_approval_private": False,
    "require_approval_group": True,
    "group_default_trigger": "mention",
    "userbot_enabled": False,
    "userbot_api_id": "",
    "userbot_api_hash": "",
    "userbot_phone": "",
    "business_connections": {},
    "chats": {},
}


def make_thread_key(chat_id: int, chat_type: str, sender_id: int = 0) -> str:
    """Strictly separate Private DM memory from Group per-person memory so chats NEVER mix."""
    if chat_type == "private" or not sender_id:
        return f"p:{int(chat_id)}"
    return f"g:{int(chat_id)}:u:{int(sender_id)}"


def get_delay_bounds(mode: str | None) -> tuple[float, float]:
    key = (mode or "slow").lower()
    if key == "human":
        key = "normal"
    elif key == "realistic":
        key = "slow"
    _, dmin, dmax = DELAY_MODES.get(key, DELAY_MODES["slow"])
    return dmin, dmax


def mark_message_handled(chat_id: int, msg_id: int) -> bool:
    now = time.monotonic()
    key = (int(chat_id), int(msg_id))
    with _DEDUPE_LOCK:
        if len(_HANDLED_EVENTS) > 300:
            stale = [k for k, ts in _HANDLED_EVENTS.items() if now - ts > 120]
            for k in stale:
                _HANDLED_EVENTS.pop(k, None)
        if key in _HANDLED_EVENTS and now - _HANDLED_EVENTS[key] <= 120:
            return False
        _HANDLED_EVENTS[key] = now
        return True


def is_message_handled(chat_id: int, msg_id: int) -> bool:
    key = (int(chat_id), int(msg_id))
    with _DEDUPE_LOCK:
        ts = _HANDLED_EVENTS.get(key)
        return bool(ts and time.monotonic() - ts <= 120)


def record_business_delivery(chat_id: int, msg_id: int) -> None:
    now = time.monotonic()
    key = (int(chat_id), int(msg_id))
    with _DEDUPE_LOCK:
        if len(_BIZ_DELIVERED) > 300:
            stale = [k for k, ts in _BIZ_DELIVERED.items() if now - ts > 180]
            for k in stale:
                _BIZ_DELIVERED.pop(k, None)
        _BIZ_DELIVERED[key] = now


def was_business_delivered(chat_id: int, msg_id: int) -> bool:
    key = (int(chat_id), int(msg_id))
    with _DEDUPE_LOCK:
        ts = _BIZ_DELIVERED.get(key)
        return bool(ts and time.monotonic() - ts <= 180)


# ==============================================================================
# SEQUENTIAL PER-THREAD MESSAGE COALESCER (Prevents duplicate/parallel replies!)
# ==============================================================================
class SequentialTurnBroker:
    """Buffers rapid consecutive texts from the same person/thread and processes replies in strict sequence."""

    def __init__(self) -> None:
        self._buffers: dict[str, list[dict[str, Any]]] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, thread_key: str) -> asyncio.Lock:
        lk = self._locks.get(thread_key)
        if lk is None:
            lk = asyncio.Lock()
            self._locks[thread_key] = lk
        return lk

    def enqueue(self, thread_key: str, item: dict[str, Any], runner, debounce_sec: float = 2.0) -> None:
        buf = self._buffers.setdefault(thread_key, [])
        buf.append(item)
        task = self._tasks.get(thread_key)
        if task is None or task.done():
            self._tasks[thread_key] = asyncio.create_task(self._worker(thread_key, runner, debounce_sec))

    async def _worker(self, thread_key: str, runner, debounce_sec: float) -> None:
        lock = self._get_lock(thread_key)
        async with lock:
            while True:
                # Wait briefly to coalesce rapid bursts ("Hii" -> "Kaise ho" -> "Free ho?")
                if debounce_sec > 0.05:
                    await asyncio.sleep(debounce_sec)
                batch = self._buffers.pop(thread_key, [])
                if not batch:
                    break
                # Keep checking if another quick text arrived just at the boundary
                try:
                    await runner(batch)
                except Exception:
                    pass
                if not self._buffers.get(thread_key):
                    break


TURN_BROKER = SequentialTurnBroker()


def _ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _load_raw_locked() -> dict[str, Any]:
    global _CFG_CACHE, _CFG_MTIME
    _ensure_dirs()
    try:
        mtime = CFG_FILE.stat().st_mtime if CFG_FILE.exists() else 0.0
    except OSError:
        mtime = 0.0

    if _CFG_CACHE is not None and mtime == _CFG_MTIME:
        return _CFG_CACHE

    data: dict[str, Any] = {}
    if CFG_FILE.exists():
        try:
            raw = json.loads(CFG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except Exception:
            data = {}

    merged = dict(DEFAULT_CFG)
    merged.update(data)
    if merged.get("reply_delay_mode") not in DELAY_MODES:
        merged["reply_delay_mode"] = "slow"
    if not isinstance(merged.get("chats"), dict):
        merged["chats"] = {}
    if not isinstance(merged.get("business_connections"), dict):
        merged["business_connections"] = {}
    _CFG_CACHE = merged
    _CFG_MTIME = mtime
    return _CFG_CACHE


def _write_locked(cfg: dict[str, Any]) -> None:
    global _CFG_CACHE, _CFG_MTIME
    _ensure_dirs()
    tmp = CFG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CFG_FILE)
    _CFG_CACHE = cfg
    try:
        _CFG_MTIME = CFG_FILE.stat().st_mtime
    except OSError:
        _CFG_MTIME = time.time()


def load_config() -> dict[str, Any]:
    with _CFG_LOCK:
        return copy.deepcopy(_load_raw_locked())


def save_config(cfg: dict[str, Any]) -> None:
    with _CFG_LOCK:
        _write_locked(copy.deepcopy(cfg))


def update_config(**changes) -> dict[str, Any]:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        cfg.update(changes)
        _write_locked(cfg)
        return copy.deepcopy(cfg)


def get_chat_entry(chat_id: int) -> dict[str, Any] | None:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        entry = cfg["chats"].get(str(int(chat_id)))
        if not isinstance(entry, dict):
            return None
        out = dict(entry)
        out.setdefault("gender", "auto")
        out.setdefault("custom_personality", "")
        out.setdefault("custom_note", "")
        out.setdefault("stopped_by_bar", False)
        return out


def upsert_chat_entry(
    chat_id: int,
    *,
    chat_type: str,
    title: str,
    username: str = "",
    source: str = "bot",
    business_connection_id: str | None = None,
    auto_approve: bool | None = None,
) -> tuple[dict[str, Any], bool]:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        key = str(int(chat_id))
        existing = cfg["chats"].get(key)
        now = time.time()
        ctype = "private" if chat_type == "private" else "group"
        all_private_direct = ctype == "private" and cfg.get("private_state") == "on"

        if isinstance(existing, dict):
            dirty = False
            existing.setdefault("gender", "auto")
            existing.setdefault("custom_personality", "")
            existing.setdefault("custom_note", "")
            existing.setdefault("stopped_by_bar", False)
            new_title = (title or "")[:80]
            new_uname = (username or "")[:64]
            if new_title and existing.get("title") != new_title:
                existing["title"] = new_title
                dirty = True
            if new_uname and existing.get("username") != new_uname:
                existing["username"] = new_uname
                dirty = True
            if business_connection_id and existing.get("business_connection_id") != business_connection_id:
                existing["business_connection_id"] = business_connection_id
                dirty = True
            if auto_approve is True and (existing.get("approval") != "approved" or existing.get("state") != "on"):
                existing["approval"] = "approved"
                existing["state"] = "on"
                existing["paused_until"] = 0.0
                dirty = True
            elif all_private_direct and existing.get("approval") == "pending":
                existing["approval"] = "approved"
                dirty = True

            existing["last_seen"] = now
            if dirty or (now - _LAST_SEEN_FLUSH.get(key, 0.0) >= 300.0):
                _write_locked(cfg)
                _LAST_SEEN_FLUSH[key] = now
            return dict(existing), False

        if auto_approve is None:
            if all_private_direct:
                approval = "approved"
            else:
                req = cfg["require_approval_private"] if ctype == "private" else cfg["require_approval_group"]
                approval = "pending" if req else "approved"
        else:
            approval = "approved" if auto_approve else "pending"

        entry = {
            "chat_id": int(chat_id),
            "chat_type": ctype,
            "title": (title or f"Chat {chat_id}")[:80],
            "username": (username or "")[:64],
            "approval": approval,
            "state": "on",
            "paused_until": 0.0,
            "trigger": "all" if ctype == "private" else cfg.get("group_default_trigger", "mention"),
            "anti_delete": bool(cfg["anti_delete_private"] if ctype == "private" else cfg["anti_delete_group"]),
            "gender": "auto",
            "custom_personality": "",
            "custom_note": "",
            "stopped_by_bar": False,
            "source": source,
            "business_connection_id": business_connection_id,
            "last_seen": now,
        }
        cfg["chats"][key] = entry
        _write_locked(cfg)
        _LAST_SEEN_FLUSH[key] = now
        return dict(entry), True


def update_chat_entry(chat_id: int, **changes) -> dict[str, Any] | None:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        key = str(int(chat_id))
        entry = cfg["chats"].get(key)
        if not isinstance(entry, dict):
            return None
        entry.update(changes)
        entry.setdefault("gender", "auto")
        entry.setdefault("custom_personality", "")
        entry.setdefault("stopped_by_bar", False)
        _write_locked(cfg)
        return dict(entry)


def bulk_set_chat_state(chat_type: str, state: str, *, include_pending: bool = False) -> int:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        count = 0
        for entry in cfg["chats"].values():
            if not isinstance(entry, dict):
                continue
            if entry.get("chat_type") != chat_type:
                continue
            if entry.get("approval") == "approved" or (include_pending and entry.get("approval") == "pending"):
                if include_pending and state == "on":
                    entry["approval"] = "approved"
                entry["state"] = state
                entry["paused_until"] = 0.0
                count += 1
        if chat_type == "private":
            cfg["private_state"] = state
            if state == "on":
                cfg["require_approval_private"] = False
        else:
            cfg["group_state"] = state
        _write_locked(cfg)
        return count


def delete_chat_entry(chat_id: int) -> bool:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        key = str(int(chat_id))
        if key in cfg["chats"]:
            cfg["chats"].pop(key, None)
            _write_locked(cfg)
            return True
        return False


def list_chats(chat_type: str | None = None, approval: str | None = None) -> list[dict[str, Any]]:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        out: list[dict[str, Any]] = []
        for entry in cfg["chats"].values():
            if not isinstance(entry, dict):
                continue
            if chat_type and entry.get("chat_type") != chat_type:
                continue
            if approval and entry.get("approval") != approval:
                continue
            e = dict(entry)
            e.setdefault("gender", "auto")
            e.setdefault("custom_personality", "")
            e.setdefault("stopped_by_bar", False)
            out.append(e)
    out.sort(key=lambda x: float(x.get("last_seen", 0.0)), reverse=True)
    return out


def is_auto_reply_active(chat_id: int, chat_type: str) -> tuple[bool, str]:
    with _CFG_LOCK:
        cfg = _load_raw_locked()
        if cfg.get("master_state") != "on":
            return False, f"master_{cfg.get('master_state')}"
        scope_key = "private_state" if chat_type == "private" else "group_state"
        if cfg.get(scope_key) != "on":
            return False, f"scope_{cfg.get(scope_key)}"
        entry = cfg["chats"].get(str(int(chat_id)))
        if not isinstance(entry, dict):
            return False, "unregistered"
        if entry.get("approval") != "approved":
            if not (chat_type == "private" and cfg.get("private_state") == "on" and entry.get("approval") == "pending"):
                return False, f"approval_{entry.get('approval')}"
        if entry.get("state") != "on":
            return False, f"chat_{entry.get('state')}"
        paused_until = float(entry.get("paused_until", 0.0) or 0.0)
        if paused_until > time.time():
            return False, "temp_paused"
        return True, "ok"


# ==============================================================================
# PERSISTENT SQLITE WAL CONNECTION (Thread-Keyed Isolated Memory)
# ==============================================================================
def _get_db_locked() -> sqlite3.Connection:
    global _DB_CONN
    if _DB_CONN is not None:
        return _DB_CONN
    _ensure_dirs()
    conn = sqlite3.connect(str(DB_FILE), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA temp_store=MEMORY;")
    conn.execute("PRAGMA cache_size=-4000;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS msg_cache (
            source TEXT NOT NULL,
            chat_id INTEGER NOT NULL,
            msg_id INTEGER NOT NULL,
            sender_id INTEGER,
            sender_name TEXT,
            chat_title TEXT,
            chat_type TEXT,
            text TEXT,
            media_type TEXT,
            media_path TEXT,
            created_at REAL,
            PRIMARY KEY (source, chat_id, msg_id)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_msg_cache_msgid ON msg_cache (source, msg_id)")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_memory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            thread_key TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL,
            sender_name TEXT,
            content TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    # Seamless migration for existing DBs without thread_key column
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(chat_memory)").fetchall()}
    if "thread_key" not in cols:
        conn.execute("ALTER TABLE chat_memory ADD COLUMN thread_key TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE chat_memory SET thread_key = 'p:' || CAST(chat_id AS TEXT) WHERE thread_key = ''")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_mem_cid ON chat_memory (chat_id, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_mem_tkey ON chat_memory (thread_key, id)")
    conn.commit()
    _DB_CONN = conn
    return conn


def cache_message(
    *,
    source: str,
    chat_id: int,
    msg_id: int,
    sender_id: int,
    sender_name: str,
    chat_title: str,
    chat_type: str,
    text: str,
    media_type: str = "",
    media_path: str = "",
) -> None:
    with _DB_LOCK:
        conn = _get_db_locked()
        conn.execute(
            """
            INSERT OR REPLACE INTO msg_cache
            (source, chat_id, msg_id, sender_id, sender_name, chat_title, chat_type, text, media_type, media_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source,
                int(chat_id),
                int(msg_id),
                int(sender_id or 0),
                (sender_name or "Unknown")[:100],
                (chat_title or "Chat")[:100],
                chat_type,
                (text or "")[:4000],
                media_type or "",
                media_path or "",
                time.time(),
            ),
        )
        conn.commit()


def update_cached_media_path(source: str, chat_id: int, msg_id: int, media_path: str) -> None:
    with _DB_LOCK:
        conn = _get_db_locked()
        conn.execute(
            "UPDATE msg_cache SET media_path=? WHERE source=? AND chat_id=? AND msg_id=?",
            (media_path, source, int(chat_id), int(msg_id)),
        )
        conn.commit()


def pop_cached_messages(source: str, msg_ids: list[int], chat_id: int | None = None) -> list[dict[str, Any]]:
    if not msg_ids:
        return []
    with _DB_LOCK:
        conn = _get_db_locked()
        placeholders = ",".join("?" for _ in msg_ids)
        if chat_id is not None:
            rows = conn.execute(
                f"SELECT * FROM msg_cache WHERE source=? AND chat_id=? AND msg_id IN ({placeholders})",
                [source, int(chat_id), *[int(m) for m in msg_ids]],
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT * FROM msg_cache WHERE source=? AND msg_id IN ({placeholders}) ORDER BY created_at DESC",
                [source, *[int(m) for m in msg_ids]],
            ).fetchall()
        results = [dict(r) for r in rows]
        for r in results:
            conn.execute(
                "DELETE FROM msg_cache WHERE source=? AND chat_id=? AND msg_id=?",
                (r["source"], r["chat_id"], r["msg_id"]),
            )
        conn.commit()
        return results


def get_cached_message(source: str, chat_id: int, msg_id: int) -> dict[str, Any] | None:
    with _DB_LOCK:
        conn = _get_db_locked()
        row = conn.execute(
            "SELECT * FROM msg_cache WHERE source=? AND chat_id=? AND msg_id=?",
            (source, int(chat_id), int(msg_id)),
        ).fetchone()
        return dict(row) if row else None


def append_memory(
    chat_id: int,
    role: str,
    content: str,
    sender_name: str = "",
    *,
    thread_key: str | None = None,
) -> None:
    text = (content or "").strip()
    if not text:
        return
    tkey = thread_key or f"p:{int(chat_id)}"
    with _DB_LOCK:
        conn = _get_db_locked()
        conn.execute(
            "INSERT INTO chat_memory (chat_id, thread_key, role, sender_name, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (int(chat_id), tkey, role, (sender_name or "")[:64], text[:1500], time.time()),
        )
        conn.execute(
            """
            DELETE FROM chat_memory
            WHERE thread_key = ? AND id NOT IN (
                SELECT id FROM chat_memory WHERE thread_key = ? ORDER BY id DESC LIMIT 24
            )
            """,
            (tkey, tkey),
        )
        conn.commit()


def get_recent_memory(chat_id: int, limit: int = 12, *, thread_key: str | None = None) -> list[dict[str, str]]:
    tkey = thread_key or f"p:{int(chat_id)}"
    with _DB_LOCK:
        conn = _get_db_locked()
        rows = conn.execute(
            "SELECT role, sender_name, content FROM chat_memory WHERE thread_key=? ORDER BY id DESC LIMIT ?",
            (tkey, int(limit)),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]


def clear_memory(chat_id: int, *, thread_key: str | None = None) -> None:
    with _DB_LOCK:
        conn = _get_db_locked()
        if thread_key:
            conn.execute("DELETE FROM chat_memory WHERE thread_key=?", (thread_key,))
        else:
            conn.execute("DELETE FROM chat_memory WHERE chat_id=?", (int(chat_id),))
        conn.commit()


def prune_old_cache(max_age_hours: int = 48) -> None:
    cutoff = time.time() - max_age_hours * 3600
    with _DB_LOCK:
        conn = _get_db_locked()
        rows = conn.execute(
            "SELECT media_path FROM msg_cache WHERE created_at < ? AND media_path != ''",
            (cutoff,),
        ).fetchall()
        for row in rows:
            mp = row["media_path"]
            try:
                if mp and os.path.exists(mp):
                    os.remove(mp)
            except Exception:
                pass
        conn.execute("DELETE FROM msg_cache WHERE created_at < ?", (cutoff,))
        conn.commit()

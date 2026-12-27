"""Persistent SQLite + O(1) RAM store for Elisha Smart AI Reactions Pro v2."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("ELISHA_SMART_REACTIONS_DB", str(ROOT / "app" / "data" / "smart_reactions.db")))

# 100% Telegram Bot API verified standard reaction emojis (never throws REACTION_INVALID!)
TELEGRAM_VALID_REACTIONS: tuple[str, ...] = (
    "👍", "👎", "❤️", "🔥", "🥰", "👏", "😁", "🤔",
    "🤯", "😱", "😢", "🎉", "🤩", "🙏", "👌", "🤡",
    "🥱", "🥴", "😍", "❤️‍🔥", "🌚", "💯", "🤣", "⚡",
    "🏆", "💔", "🤨", "😐", "😈", "😴", "😭", "🤓",
    "👻", "👀", "🙈", "😇", "🤝", "✍️", "🤗", "🫡",
    "💅", "🤪", "🗿", "💘", "😘", "😎", "👾", "🤷",
)

VIBE_PRESETS: dict[str, dict[str, Any]] = {
    "balanced": {
        "label": "✨ Balanced (Natural)",
        "desc": "Mix of warm, witty & study-friendly reactions",
        "emojis": ["🔥", "💯", "🏆", "🤣", "🤔", "👀", "👏", "❤️", "🤩", "🤯", "🤗", "🫡", "😎", "🗿", "🎉", "⚡", "🙏", "😁"],
    },
    "study_mentor": {
        "label": "📚 Study Mentor (NEET)",
        "desc": "Focused on motivation, doubts, milestones & focus",
        "emojis": ["💯", "🔥", "🏆", "👏", "🤔", "✍️", "🤓", "⚡", "🫡", "🙏", "👍", "🤩", "🎉", "👀"],
    },
    "chill_funny": {
        "label": "😂 Chill & Witty",
        "desc": "Playful banter, savage moments & laughs",
        "emojis": ["🤣", "🗿", "🌚", "👀", "😎", "🤡", "🤯", "🤨", "😁", "🔥", "💅", "🤪", "🫡", "👻"],
    },
    "hype_supportive": {
        "label": "💖 Hype & Supportive",
        "desc": "Warm, encouraging & celebratory vibes",
        "emojis": ["❤️", "❤️‍🔥", "🥰", "🤗", "🎉", "👏", "🤩", "🔥", "💯", "🏆", "🙏", "😍", "😇", "💘"],
    },
    "minimal_cool": {
        "label": "🧊 Minimal & Subtle",
        "desc": "Clean, low-key subtle reactions only",
        "emojis": ["👀", "👍", "🔥", "💯", "🤔", "🫡", "😎", "🗿", "👏", "❤️"],
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "enabled": False,
    "ai_mode": "hybrid",          # "hybrid" | "smart_ai" | "heuristic"
    "chance_pct": 22,             # 10..100 — occasional by default!
    "min_gap_msgs": 4,            # min messages between reactions in same chat/topic
    "cooldown_sec": 45,           # min seconds between reactions in same chat/topic
    "user_cooldown_sec": 180,     # min seconds before reacting to same user again
    "audience": "all",            # "all" | "members" | "admins"
    "react_to_owner": False,      # whether to react to owner messages
    "vibe": "balanced",           # key in VIBE_PRESETS
    "use_custom_pack": False,     # optional premium custom emoji pack
    "delay_mode": "natural",      # "natural" (2-6s) | "instant" (0-1s) | "slow" (5-12s)
    "allowed_emojis": list(VIBE_PRESETS["balanced"]["emojis"]),
    "ignored_topics": [],         # list[int] of muted forum topic IDs
    "chat_title": "",
    "total_reactions": 0,
    "ai_reactions": 0,
    "today_date": "",
    "today_count": 0,
    "last_reaction_ts": 0.0,
}

_LOCK = threading.RLock()
_INITIALIZED = False
_CACHE: dict[int, dict[str, Any]] = {}
_KNOWN_TOPICS: dict[tuple[int, int], str] = {}
_CHAT_BAD_EMOJIS: dict[int, set[str]] = {}


def _today_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA busy_timeout=10000')
    conn.row_factory = sqlite3.Row
    return conn


def _sanitize_emojis(raw: Any, vibe: str = "balanced") -> list[str]:
    valid_set = set(TELEGRAM_VALID_REACTIONS)
    out: list[str] = []
    if isinstance(raw, (list, tuple)):
        for e in raw:
            s = str(e or "").strip()
            if s in valid_set and s not in out:
                out.append(s)
    if not out:
        out = list(VIBE_PRESETS.get(vibe, VIBE_PRESETS["balanced"])["emojis"])
    return out


def _row_to_cfg(row: sqlite3.Row) -> dict[str, Any]:
    cfg = dict(DEFAULT_SETTINGS)
    vibe = str(row["vibe"] or "balanced")
    if vibe not in VIBE_PRESETS:
        vibe = "balanced"
    try:
        allowed = json.loads(row["allowed_emojis_json"] or "[]")
    except Exception:
        allowed = []
    try:
        ignored = [int(x) for x in json.loads(row["ignored_topics_json"] or "[]")]
    except Exception:
        ignored = []
    cfg.update({
        "enabled": bool(row["enabled"]),
        "ai_mode": str(row["ai_mode"] or "hybrid") if str(row["ai_mode"] or "") in ("hybrid", "smart_ai", "heuristic") else "hybrid",
        "chance_pct": max(5, min(100, int(row["chance_pct"] or 22))),
        "min_gap_msgs": max(1, min(30, int(row["min_gap_msgs"] or 4))),
        "cooldown_sec": max(5, min(900, int(row["cooldown_sec"] or 45))),
        "user_cooldown_sec": max(15, min(3600, int(row["user_cooldown_sec"] or 180))),
        "audience": str(row["audience"] or "all") if str(row["audience"] or "") in ("all", "members", "admins") else "all",
        "react_to_owner": bool(row["react_to_owner"]),
        "vibe": vibe,
        "use_custom_pack": bool(row["use_custom_pack"]),
        "delay_mode": str(row["delay_mode"] or "natural") if str(row["delay_mode"] or "") in ("natural", "instant", "slow") else "natural",
        "allowed_emojis": _sanitize_emojis(allowed, vibe),
        "ignored_topics": sorted(set(ignored)),
        "chat_title": str(row["chat_title"] or ""),
        "total_reactions": int(row["total_reactions"] or 0),
        "ai_reactions": int(row["ai_reactions"] or 0),
        "today_date": str(row["today_date"] or ""),
        "today_count": int(row["today_count"] or 0),
        "last_reaction_ts": float(row["last_reaction_ts"] or 0.0),
    })
    return cfg


def _bootstrap_from_legacy_db(c: sqlite3.Connection) -> None:
    """Import existing groups & legacy group_eyes_reaction_settings from quiz_bot.db on first load."""
    for legacy_db in (ROOT / "quiz_bot.db", ROOT / "elisha.db"):
        if not legacy_db.is_file():
            continue
        try:
            with sqlite3.connect(str(legacy_db), timeout=3) as lc:
                tables = {r[0] for r in lc.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                # 1. Import enabled status from group_eyes_reaction_settings
                if "group_eyes_reaction_settings" in tables:
                    for cid, en in lc.execute("SELECT chat_id, enabled FROM group_eyes_reaction_settings").fetchall():
                        cid_i = int(cid)
                        exists = c.execute("SELECT 1 FROM smart_reaction_settings WHERE chat_id=?", (cid_i,)).fetchone()
                        if not exists:
                            c.execute(
                                """INSERT INTO smart_reaction_settings (chat_id, enabled, updated_at)
                                   VALUES (?, ?, ?)""",
                                (cid_i, 1 if en else 0, time.time()),
                            )
                # 2. Discover group titles from common group tables
                for tbl in ("groups", "tracked_groups", "approved_groups"):
                    if tbl not in tables:
                        continue
                    cols = {r[1] for r in lc.execute(f"PRAGMA table_info({tbl})").fetchall()}
                    id_col = "chat_id" if "chat_id" in cols else ("group_id" if "group_id" in cols else ("telegram_id" if "telegram_id" in cols else None))
                    title_col = "title" if "title" in cols else ("group_title" if "group_title" in cols else ("name" if "name" in cols else None))
                    if not id_col:
                        continue
                    q = f"SELECT {id_col}, {title_col} FROM {tbl}" if title_col else f"SELECT {id_col}, '' FROM {tbl}"
                    for row in lc.execute(q).fetchall():
                        try:
                            cid_i = int(row[0])
                        except Exception:
                            continue
                        if cid_i >= 0:
                            continue
                        title = str(row[1] or "").strip()[:120]
                        exists = c.execute("SELECT chat_title FROM smart_reaction_settings WHERE chat_id=?", (cid_i,)).fetchone()
                        if not exists:
                            c.execute(
                                """INSERT INTO smart_reaction_settings (chat_id, enabled, chat_title, updated_at)
                                   VALUES (?, 0, ?, ?)""",
                                (cid_i, title, time.time()),
                            )
                        elif title and not str(exists[0] or "").strip():
                            c.execute(
                                "UPDATE smart_reaction_settings SET chat_title=? WHERE chat_id=?",
                                (title, cid_i),
                            )
                # 3. Discover known topic names from sticker_delete_topics if present
                if "sticker_delete_topics" in tables:
                    try:
                        for cid, tid, tname in lc.execute("SELECT chat_id, thread_id, topic_name FROM sticker_delete_topics").fetchall():
                            if int(tid or 0) > 1 and tname:
                                c.execute(
                                    """INSERT OR IGNORE INTO smart_reaction_topics (chat_id, topic_id, topic_name, updated_at)
                                       VALUES (?, ?, ?, ?)""",
                                    (int(cid), int(tid), str(tname)[:80], time.time()),
                                )
                    except Exception:
                        pass
        except Exception as exc:
            logger.debug("Legacy DB bootstrap skipped for %s: %s", legacy_db, exc)


def init_store() -> None:
    global _INITIALIZED
    with _LOCK:
        if _INITIALIZED:
            return
        with _conn() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS smart_reaction_settings (
                    chat_id INTEGER PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    ai_mode TEXT NOT NULL DEFAULT 'hybrid',
                    chance_pct INTEGER NOT NULL DEFAULT 22,
                    min_gap_msgs INTEGER NOT NULL DEFAULT 4,
                    cooldown_sec INTEGER NOT NULL DEFAULT 45,
                    user_cooldown_sec INTEGER NOT NULL DEFAULT 180,
                    audience TEXT NOT NULL DEFAULT 'all',
                    react_to_owner INTEGER NOT NULL DEFAULT 0,
                    vibe TEXT NOT NULL DEFAULT 'balanced',
                    use_custom_pack INTEGER NOT NULL DEFAULT 0,
                    delay_mode TEXT NOT NULL DEFAULT 'natural',
                    allowed_emojis_json TEXT NOT NULL DEFAULT '[]',
                    ignored_topics_json TEXT NOT NULL DEFAULT '[]',
                    chat_title TEXT NOT NULL DEFAULT '',
                    total_reactions INTEGER NOT NULL DEFAULT 0,
                    ai_reactions INTEGER NOT NULL DEFAULT 0,
                    today_date TEXT NOT NULL DEFAULT '',
                    today_count INTEGER NOT NULL DEFAULT 0,
                    last_reaction_ts REAL NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS smart_reaction_topics (
                    chat_id INTEGER NOT NULL,
                    topic_id INTEGER NOT NULL,
                    topic_name TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, topic_id)
                );
            """)
            _bootstrap_from_legacy_db(c)
            _CACHE.clear()
            for r in c.execute("SELECT * FROM smart_reaction_settings").fetchall():
                _CACHE[int(r["chat_id"])] = _row_to_cfg(r)
            _KNOWN_TOPICS.clear()
            for r in c.execute("SELECT chat_id, topic_id, topic_name FROM smart_reaction_topics").fetchall():
                _KNOWN_TOPICS[(int(r["chat_id"]), int(r["topic_id"]))] = str(r["topic_name"] or f"Topic #{r['topic_id']}")
        _INITIALIZED = True


def _persist_cfg(chat_id: int, cfg: dict[str, Any]) -> None:
    cid = int(chat_id)
    with _conn() as c:
        c.execute(
            """
            INSERT INTO smart_reaction_settings (
                chat_id, enabled, ai_mode, chance_pct, min_gap_msgs, cooldown_sec,
                user_cooldown_sec, audience, react_to_owner, vibe, use_custom_pack,
                delay_mode, allowed_emojis_json, ignored_topics_json, chat_title,
                total_reactions, ai_reactions, today_date, today_count, last_reaction_ts, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
                enabled=excluded.enabled,
                ai_mode=excluded.ai_mode,
                chance_pct=excluded.chance_pct,
                min_gap_msgs=excluded.min_gap_msgs,
                cooldown_sec=excluded.cooldown_sec,
                user_cooldown_sec=excluded.user_cooldown_sec,
                audience=excluded.audience,
                react_to_owner=excluded.react_to_owner,
                vibe=excluded.vibe,
                use_custom_pack=excluded.use_custom_pack,
                delay_mode=excluded.delay_mode,
                allowed_emojis_json=excluded.allowed_emojis_json,
                ignored_topics_json=excluded.ignored_topics_json,
                chat_title=COALESCE(NULLIF(excluded.chat_title, ''), chat_title),
                total_reactions=excluded.total_reactions,
                ai_reactions=excluded.ai_reactions,
                today_date=excluded.today_date,
                today_count=excluded.today_count,
                last_reaction_ts=excluded.last_reaction_ts,
                updated_at=excluded.updated_at
            """,
            (
                cid,
                1 if cfg["enabled"] else 0,
                cfg["ai_mode"],
                int(cfg["chance_pct"]),
                int(cfg["min_gap_msgs"]),
                int(cfg["cooldown_sec"]),
                int(cfg["user_cooldown_sec"]),
                cfg["audience"],
                1 if cfg["react_to_owner"] else 0,
                cfg["vibe"],
                1 if cfg["use_custom_pack"] else 0,
                cfg["delay_mode"],
                json.dumps(cfg["allowed_emojis"], ensure_ascii=False),
                json.dumps(cfg["ignored_topics"]),
                cfg.get("chat_title", ""),
                int(cfg["total_reactions"]),
                int(cfg["ai_reactions"]),
                cfg.get("today_date", ""),
                int(cfg["today_count"]),
                float(cfg["last_reaction_ts"]),
                time.time(),
            ),
        )


def _sync_legacy_eyes_flag(chat_id: int, enabled: bool) -> None:
    """Keep legacy group_eyes_reaction_settings in sync if it exists."""
    for legacy_db in (ROOT / "quiz_bot.db",):
        if not legacy_db.is_file():
            continue
        try:
            with sqlite3.connect(str(legacy_db), timeout=2) as lc:
                lc.execute(
                    """INSERT INTO group_eyes_reaction_settings (chat_id, enabled, updated_at)
                       VALUES (?, ?, CURRENT_TIMESTAMP)
                       ON CONFLICT(chat_id) DO UPDATE SET enabled=excluded.enabled, updated_at=CURRENT_TIMESTAMP""",
                    (int(chat_id), 1 if enabled else 0),
                )
        except Exception:
            pass


def get_group_config(chat_id: int) -> dict[str, Any]:
    init_store()
    cid = int(chat_id)
    with _LOCK:
        cfg = _CACHE.get(cid)
        if cfg is None:
            cfg = dict(DEFAULT_SETTINGS)
            cfg["allowed_emojis"] = list(DEFAULT_SETTINGS["allowed_emojis"])
            cfg["ignored_topics"] = []
            _CACHE[cid] = cfg
        return dict(cfg)


def update_group_config(chat_id: int, **updates: Any) -> dict[str, Any]:
    init_store()
    cid = int(chat_id)
    with _LOCK:
        cfg = _CACHE.get(cid)
        if cfg is None:
            cfg = dict(DEFAULT_SETTINGS)
            cfg["allowed_emojis"] = list(DEFAULT_SETTINGS["allowed_emojis"])
            cfg["ignored_topics"] = []
        for k, v in updates.items():
            if k == "vibe" and v in VIBE_PRESETS:
                cfg["vibe"] = v
            elif k == "allowed_emojis":
                cfg["allowed_emojis"] = _sanitize_emojis(v, cfg.get("vibe", "balanced"))
            elif k == "ignored_topics":
                cfg["ignored_topics"] = sorted({int(x) for x in (v or []) if int(x) > 0})
            elif k in DEFAULT_SETTINGS:
                cfg[k] = v
        _CACHE[cid] = cfg
        _persist_cfg(cid, cfg)
        if "enabled" in updates:
            _sync_legacy_eyes_flag(cid, bool(cfg["enabled"]))
        return dict(cfg)


def register_group_seen(chat_id: int, title: str | None = None, topic_id: int | None = None, topic_name: str | None = None) -> None:
    if not chat_id or int(chat_id) >= 0:
        return
    init_store()
    cid = int(chat_id)
    clean_title = str(title or "").strip()[:120]
    with _LOCK:
        cur = _CACHE.get(cid)
        if cur is None:
            cfg = dict(DEFAULT_SETTINGS)
            cfg["allowed_emojis"] = list(DEFAULT_SETTINGS["allowed_emojis"])
            cfg["ignored_topics"] = []
            cfg["chat_title"] = clean_title
            _CACHE[cid] = cfg
            _persist_cfg(cid, cfg)
        elif clean_title and cur.get("chat_title") != clean_title:
            cur["chat_title"] = clean_title
            _persist_cfg(cid, cur)

        if topic_id and int(topic_id) > 1:
            tid = int(topic_id)
            tname = str(topic_name or "").strip()[:80]
            prev = _KNOWN_TOPICS.get((cid, tid))
            if prev is None or (tname and prev.startswith("Topic #")):
                final_name = tname or prev or f"Topic #{tid}"
                _KNOWN_TOPICS[(cid, tid)] = final_name
                try:
                    with _conn() as c:
                        c.execute(
                            """INSERT INTO smart_reaction_topics (chat_id, topic_id, topic_name, updated_at)
                               VALUES (?, ?, ?, ?)
                               ON CONFLICT(chat_id, topic_id) DO UPDATE SET
                                   topic_name=COALESCE(NULLIF(excluded.topic_name, ''), topic_name),
                                   updated_at=excluded.updated_at""",
                            (cid, tid, final_name, time.time()),
                        )
                except Exception:
                    pass


def list_all_groups() -> list[tuple[int, dict[str, Any]]]:
    init_store()
    with _LOCK:
        items = [(cid, dict(cfg)) for cid, cfg in _CACHE.items() if cid < 0]
    items.sort(key=lambda pair: (0 if pair[1]["enabled"] else 1, (pair[1].get("chat_title") or str(pair[0])).lower()))
    return items


def list_group_topics(chat_id: int) -> list[tuple[int, str]]:
    init_store()
    cid = int(chat_id)
    with _LOCK:
        topics = [(tid, name) for (c, tid), name in _KNOWN_TOPICS.items() if c == cid]
    topics.sort(key=lambda x: x[0])
    return topics


def toggle_ignored_topic(chat_id: int, topic_id: int, force_ignore: bool | None = None) -> tuple[bool, list[int]]:
    cfg = get_group_config(chat_id)
    ignored = set(cfg["ignored_topics"])
    tid = int(topic_id)
    if force_ignore is True:
        ignored.add(tid)
        is_ignored = True
    elif force_ignore is False:
        ignored.discard(tid)
        is_ignored = False
    else:
        if tid in ignored:
            ignored.discard(tid)
            is_ignored = False
        else:
            ignored.add(tid)
            is_ignored = True
    new_cfg = update_group_config(chat_id, ignored_topics=sorted(ignored))
    return is_ignored, new_cfg["ignored_topics"]


def set_all_groups_enabled(enabled: bool) -> int:
    init_store()
    count = 0
    with _LOCK:
        for cid in list(_CACHE.keys()):
            if cid < 0:
                _CACHE[cid]["enabled"] = bool(enabled)
                _persist_cfg(cid, _CACHE[cid])
                _sync_legacy_eyes_flag(cid, bool(enabled))
                count += 1
    return count


def record_reaction_sent(chat_id: int, used_ai: bool = False) -> None:
    init_store()
    cid = int(chat_id)
    today = _today_ist()
    with _LOCK:
        cfg = _CACHE.get(cid)
        if cfg is None:
            cfg = dict(DEFAULT_SETTINGS)
            cfg["allowed_emojis"] = list(DEFAULT_SETTINGS["allowed_emojis"])
            cfg["ignored_topics"] = []
            _CACHE[cid] = cfg
        if cfg.get("today_date") != today:
            cfg["today_date"] = today
            cfg["today_count"] = 0
        cfg["today_count"] = int(cfg["today_count"]) + 1
        cfg["total_reactions"] = int(cfg["total_reactions"]) + 1
        if used_ai:
            cfg["ai_reactions"] = int(cfg["ai_reactions"]) + 1
        cfg["last_reaction_ts"] = time.time()
        _persist_cfg(cid, cfg)


def reset_group_stats(chat_id: int) -> dict[str, Any]:
    return update_group_config(
        chat_id,
        total_reactions=0,
        ai_reactions=0,
        today_date=_today_ist(),
        today_count=0,
        last_reaction_ts=0.0,
    )


def mark_emoji_invalid_for_chat(chat_id: int, emoji: str) -> None:
    _CHAT_BAD_EMOJIS.setdefault(int(chat_id), set()).add(emoji)


def get_invalid_emojis_for_chat(chat_id: int) -> set[str]:
    return _CHAT_BAD_EMOJIS.get(int(chat_id), set())

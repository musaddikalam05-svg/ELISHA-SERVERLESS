# -*- coding: utf-8 -*-
"""app/services/sticker_studio_store.py — ELISHA Sticker Studio Pro SQLite Store (v69).

100% isolated database (`data/elisha_sticker_studio.db`) — NEVER touches `quiz_bot.db` or
`elisha_miniapp_pro.db`. Auto-backed up by `sync_state.py` because it lives in `data/`.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.sticker_studio_store")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
STUDIO_DB_PATH = DATA_DIR / "elisha_sticker_studio.db"

# In-memory live progress store for multi-sticker clone/mashup/migration jobs
_JOBS: dict[str, dict[str, Any]] = {}


def _now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def _trigger_vault_sync(reason: str = "sticker_studio") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(STUDIO_DB_PATH), timeout=20.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA busy_timeout=15000;")
    return con


def init_sticker_studio_db() -> None:
    con = _connect()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS user_sticker_packs (
                pack_name TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                sticker_type TEXT NOT NULL DEFAULT 'regular',
                source_pack TEXT NOT NULL DEFAULT '',
                sticker_count INTEGER NOT NULL DEFAULT 0,
                thumb_file_id TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_usp_user ON user_sticker_packs(user_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS user_bookmarks (
                user_id INTEGER NOT NULL,
                pack_name TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                sticker_type TEXT NOT NULL DEFAULT 'regular',
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, pack_name)
            );

            CREATE TABLE IF NOT EXISTS studio_activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                pack_name TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
        """)
        con.commit()
    finally:
        con.close()


init_sticker_studio_db()


def normalize_pack_input(raw: str) -> str:
    """Extract Telegram sticker/emoji pack short name from URL or raw slug."""
    s = str(raw or "").strip()
    if not s:
        return ""
    m = re.search(r"(?:t\.me|telegram\.me|telegram\.dog)/(?:addstickers|addemoji)/([A-Za-z0-9_]+)", s, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    s = s.lstrip("@").strip("/")
    m2 = re.match(r"^([A-Za-z0-9_]{3,64})", s)
    return m2.group(1) if m2 else ""


def build_valid_pack_name(raw_slug: str, bot_username: str) -> str:
    """Build a Telegram-compliant pack short name ending with `_by_<bot_username>` (<= 64 chars, starts with letter)."""
    bot_un = re.sub(r"[^A-Za-z0-9_]", "", str(bot_username or "Elisha_m_bot").lstrip("@"))
    suffix = f"_by_{bot_un}"
    max_slug_len = max(4, 64 - len(suffix))

    slug = str(raw_slug or "").strip()
    # Strip existing _by_... if user pasted a full pack name
    slug = re.sub(r"_by_[A-Za-z0-9_]+$", "", slug, flags=re.IGNORECASE)
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    if not slug:
        slug = f"pack_{uuid.uuid4().hex[:6]}"
    if not slug[0].isalpha():
        slug = "p_" + slug
    slug = slug[:max_slug_len].rstrip("_")
    if not slug:
        slug = "elisha_pack"
    return f"{slug}{suffix}"


def upsert_user_pack(
    user_id: int,
    pack_name: str,
    title: str,
    *,
    sticker_type: str = "regular",
    source_pack: str = "",
    sticker_count: int = 0,
    thumb_file_id: str = "",
) -> None:
    now_s = _now_ist()
    con = _connect()
    try:
        con.execute(
            """
            INSERT INTO user_sticker_packs (
                pack_name, user_id, title, sticker_type, source_pack, sticker_count, thumb_file_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(pack_name) DO UPDATE SET
                title=COALESCE(NULLIF(excluded.title, ''), user_sticker_packs.title),
                sticker_type=COALESCE(NULLIF(excluded.sticker_type, ''), user_sticker_packs.sticker_type),
                source_pack=COALESCE(NULLIF(excluded.source_pack, ''), user_sticker_packs.source_pack),
                sticker_count=CASE WHEN excluded.sticker_count > 0 THEN excluded.sticker_count ELSE user_sticker_packs.sticker_count END,
                thumb_file_id=COALESCE(NULLIF(excluded.thumb_file_id, ''), user_sticker_packs.thumb_file_id),
                updated_at=excluded.updated_at
            """,
            (
                str(pack_name),
                int(user_id),
                str(title or pack_name)[:64],
                "custom_emoji" if str(sticker_type) == "custom_emoji" else "regular",
                str(source_pack or ""),
                int(sticker_count or 0),
                str(thumb_file_id or ""),
                now_s,
                now_s,
            ),
        )
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("sticker_pack_save")


def delete_user_pack_record(pack_name: str) -> None:
    con = _connect()
    try:
        con.execute("DELETE FROM user_sticker_packs WHERE pack_name=?", (str(pack_name),))
        con.commit()
    finally:
        con.close()
    _trigger_vault_sync("sticker_pack_del")


def get_user_pack(pack_name: str) -> dict[str, Any] | None:
    con = _connect()
    try:
        r = con.execute("SELECT * FROM user_sticker_packs WHERE pack_name=?", (str(pack_name),)).fetchone()
        return dict(r) if r else None
    finally:
        con.close()


def list_user_packs(user_id: int, *, include_all_for_owner: bool = False, limit: int = 50) -> list[dict[str, Any]]:
    con = _connect()
    try:
        if include_all_for_owner:
            rows = con.execute(
                "SELECT * FROM user_sticker_packs ORDER BY updated_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM user_sticker_packs WHERE user_id=? ORDER BY updated_at DESC LIMIT ?",
                (int(user_id), int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def log_studio_action(user_id: int, action: str, pack_name: str = "", detail: str = "") -> None:
    con = _connect()
    try:
        con.execute(
            "INSERT INTO studio_activity_log (user_id, action, pack_name, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (int(user_id), str(action)[:40], str(pack_name)[:64], str(detail)[:240], _now_ist()),
        )
        con.commit()
    finally:
        con.close()


def get_user_studio_stats(user_id: int) -> dict[str, int]:
    con = _connect()
    try:
        r = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(sticker_count), 0) FROM user_sticker_packs WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        r_all = con.execute("SELECT COUNT(*) FROM user_sticker_packs").fetchone()
        return {
            "my_packs": int((r[0] if r else 0) or 0),
            "my_stickers": int((r[1] if r else 0) or 0),
            "total_studio_packs": int((r_all[0] if r_all else 0) or 0),
        }
    finally:
        con.close()


# ==============================================================================
# ASYNC BACKGROUND JOB TRACKER (FOR FAST CLONE / LINK CHANGE / MASHUP PROGRESS)
# ==============================================================================
def create_job(user_id: int, kind: str, total: int, title: str = "", pack_name: str = "") -> str:
    # Prune old finished jobs (>30m)
    now = time.time()
    for jid in [k for k, v in list(_JOBS.items()) if now - float(v.get("created_ts", 0)) > 1800]:
        _JOBS.pop(jid, None)

    jid = uuid.uuid4().hex[:12]
    _JOBS[jid] = {
        "job_id": jid,
        "user_id": int(user_id),
        "kind": str(kind),
        "status": "running",
        "total": max(1, int(total)),
        "done": 0,
        "skipped": 0,
        "title": str(title),
        "pack_name": str(pack_name),
        "pack_url": "",
        "sticker_type": "regular",
        "message": "Starting...",
        "error": "",
        "created_ts": now,
    }
    return jid


def update_job(job_id: str, **fields: Any) -> None:
    if job_id in _JOBS:
        _JOBS[job_id].update(fields)


def get_job(job_id: str) -> dict[str, Any] | None:
    j = _JOBS.get(str(job_id))
    return dict(j) if j else None

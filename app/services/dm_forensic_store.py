"""app/services/dm_forensic_store.py — Bidirectional DM Forensic Logger & Search Engine (v114.1).

Upgrades in v114.1:
  - AUTOMATIC HISTORICAL & LIVE SYNC FROM `data/dm_engagement.db` (`dm_messages`):
    * Recovers ALL past ELISHA AI replies (`role='assistant'`), Owner manual replies (`role='admin'`),
      and Subah/Raat broadcasts (`role IN ('subah','sawaal')`) seamlessly into `dm_forensic_archive.db`!
    * Smart deduplication prevents duplicate rows when both PTB Outgoing Hook and `dm_engagement.db`
      capture the same reply.
  - Captures BOTH sides of every private chat with ELISHA (User incoming + ELISHA outgoing),
    with structured JSON media/sticker/reply metadata (`file_id`, `thumb_file_id`, `emoji`, `set_name`, `reply_preview`).
  - Disk-I/O-safe WAL SQLite PRAGMAs (`temp_store=MEMORY`, `busy_timeout=15000`, `mmap_size=0`).
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import contextlib
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.dm_forensic")

IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
ARCHIVE_DB_PATH = BASE_DIR / "data" / "dm_forensic_archive.db"
ENGAGEMENT_DB_PATH = BASE_DIR / "data" / "dm_engagement.db"
QUIZ_DB_PATH = BASE_DIR / "quiz_bot.db"
SCHOLARS_JSON_PATH = BASE_DIR / "data" / "scholars_dm_recipients.json"

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()

_DB_READY = False
_BACKFILLED = False
_LAST_ENG_SYNC_TS = 0.0
_OUTGOING_HOOK_STATUS: dict[str, Any] = {
    "armed": False,
    "cls_name": "",
    "methods_wrapped": 0,
    "error": "",
}


def set_outgoing_hook_status(*, armed: bool, cls_name: str = "", methods_wrapped: int = 0, error: str = "") -> None:
    _OUTGOING_HOOK_STATUS["armed"] = bool(armed)
    _OUTGOING_HOOK_STATUS["cls_name"] = str(cls_name or "")
    _OUTGOING_HOOK_STATUS["methods_wrapped"] = int(methods_wrapped or 0)
    _OUTGOING_HOOK_STATUS["error"] = str(error or "")


def get_outgoing_hook_status() -> dict[str, Any]:
    return dict(_OUTGOING_HOOK_STATUS)


@contextlib.contextmanager
def _connect():
    global _DB_READY
    ARCHIVE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ARCHIVE_DB_PATH), timeout=20, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        for _p in (
            "PRAGMA busy_timeout=15000;",
            "PRAGMA temp_store=MEMORY;",
            "PRAGMA mmap_size=0;",
            "PRAGMA cache_size=-1000;",
        ):
            with contextlib.suppress(Exception):
                con.execute(_p)
        if not _DB_READY:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA synchronous=NORMAL;
                PRAGMA wal_autocheckpoint=400;
                PRAGMA journal_size_limit=4194304;
                CREATE TABLE IF NOT EXISTS dm_users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    last_name TEXT DEFAULT '',
                    language_code TEXT DEFAULT '',
                    is_premium INTEGER DEFAULT 0,
                    first_seen_ts REAL NOT NULL,
                    last_seen_ts REAL NOT NULL,
                    in_count INTEGER NOT NULL DEFAULT 0,
                    out_count INTEGER NOT NULL DEFAULT 0,
                    last_preview TEXT DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_dm_users_last_seen ON dm_users(last_seen_ts DESC);
                CREATE INDEX IF NOT EXISTS idx_dm_users_username ON dm_users(username);

                CREATE TABLE IF NOT EXISTS dm_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    direction TEXT NOT NULL,          -- 'in' (User -> ELISHA) | 'out' (ELISHA -> User)
                    message_id INTEGER,
                    reply_to_message_id INTEGER,
                    msg_type TEXT NOT NULL DEFAULT 'text',
                    content TEXT NOT NULL DEFAULT '',
                    extra_meta TEXT DEFAULT '',
                    latency_ms INTEGER,
                    created_ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_dm_msgs_user_ts ON dm_messages(user_id, created_ts ASC, id ASC);
                CREATE INDEX IF NOT EXISTS idx_dm_msgs_user_dir ON dm_messages(user_id, direction);
                CREATE INDEX IF NOT EXISTS idx_dm_msgs_user_mid ON dm_messages(user_id, message_id);

                CREATE TABLE IF NOT EXISTS sync_state_meta (
                    k TEXT PRIMARY KEY,
                    v TEXT NOT NULL
                );
            """)
            _DB_READY = True
        yield con
    finally:
        con.close()


def _clean_preview(text: str, limit: int = 110) -> str:
    s = " ".join((text or "").split()).strip()
    if len(s) > limit:
        return s[: limit - 1].rstrip() + "…"
    return s


def _norm_dedup_text(text: str) -> str:
    return " ".join(str(text or "").split()).strip().lower()[:240]


def parse_extra_meta(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    s = str(raw or "").strip()
    if not s or s == "legacy_import":
        return {}
    if s.startswith("{"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    out: dict[str, Any] = {}
    for part in s.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    if not out:
        out["note"] = s
    return out


def _serialize_extra_meta(extra: Any) -> str:
    if extra is None:
        return ""
    if isinstance(extra, dict):
        clean = {k: v for k, v in extra.items() if v not in (None, "", False)}
        if not clean:
            return ""
        try:
            return json.dumps(clean, ensure_ascii=False, separators=(",", ":"))[:2000]
        except Exception:
            return ""
    return str(extra).strip()[:2000]


def _upsert_user_sync(
    con: sqlite3.Connection,
    *,
    user_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    language_code: str = "",
    is_premium: bool = False,
    ts: float | None = None,
    inc_in: int = 0,
    inc_out: int = 0,
    last_preview: str | None = None,
) -> None:
    now_ts = float(ts if ts is not None else time.time())
    uid = int(user_id)
    if uid <= 0:
        return
    uname = (username or "").strip().lstrip("@")
    fname = (first_name or "").strip()
    lname = (last_name or "").strip()
    lang = (language_code or "").strip()
    prem = 1 if is_premium else 0
    prev = _clean_preview(last_preview) if last_preview is not None else None

    existing = con.execute("SELECT * FROM dm_users WHERE user_id = ?", (uid,)).fetchone()
    if existing is None:
        con.execute(
            """
            INSERT INTO dm_users
            (user_id, username, first_name, last_name, language_code, is_premium,
             first_seen_ts, last_seen_ts, in_count, out_count, last_preview)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                uname,
                fname or f"User {uid}",
                lname,
                lang,
                prem,
                now_ts,
                now_ts,
                max(0, int(inc_in)),
                max(0, int(inc_out)),
                prev or "",
            ),
        )
    else:
        ex = dict(existing)
        new_uname = uname if uname else (ex.get("username") or "")
        new_fname = fname if fname else (ex.get("first_name") or f"User {uid}")
        new_lname = lname if lname else (ex.get("last_name") or "")
        new_lang = lang if lang else (ex.get("language_code") or "")
        new_prem = max(prem, int(ex.get("is_premium") or 0))
        first_ts = min(float(ex.get("first_seen_ts") or now_ts), now_ts)
        last_ts = max(float(ex.get("last_seen_ts") or now_ts), now_ts)
        new_in = int(ex.get("in_count") or 0) + max(0, int(inc_in))
        new_out = int(ex.get("out_count") or 0) + max(0, int(inc_out))
        new_prev = prev if (prev is not None and prev != "") else (ex.get("last_preview") or "")
        con.execute(
            """
            UPDATE dm_users
            SET username = ?, first_name = ?, last_name = ?, language_code = ?, is_premium = ?,
                first_seen_ts = ?, last_seen_ts = ?, in_count = ?, out_count = ?, last_preview = ?
            WHERE user_id = ?
            """,
            (new_uname, new_fname, new_lname, new_lang, new_prem, first_ts, last_ts, new_in, new_out, new_prev, uid),
        )


def log_incoming_dm_sync(
    *,
    user_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    language_code: str = "",
    is_premium: bool = False,
    message_id: int | None = None,
    reply_to_message_id: int | None = None,
    msg_type: str = "text",
    content: str = "",
    extra_meta: Any = "",
    ts: float | None = None,
) -> None:
    uid = int(user_id or 0)
    if uid <= 0:
        return
    now_ts = float(ts if ts is not None else time.time())
    body = (content or "").strip() or f"[{msg_type}]"
    meta_str = _serialize_extra_meta(extra_meta)
    try:
        with _connect() as con:
            if message_id is not None:
                dup = con.execute(
                    "SELECT id FROM dm_messages WHERE user_id = ? AND direction = 'in' AND message_id = ?",
                    (uid, int(message_id)),
                ).fetchone()
                if dup is not None:
                    return
            con.execute(
                """
                INSERT INTO dm_messages
                (user_id, direction, message_id, reply_to_message_id, msg_type, content, extra_meta, latency_ms, created_ts)
                VALUES (?, 'in', ?, ?, ?, ?, ?, NULL, ?)
                """,
                (
                    uid,
                    int(message_id) if message_id is not None else None,
                    int(reply_to_message_id) if reply_to_message_id is not None else None,
                    (msg_type or "text")[:32],
                    body[:12000],
                    meta_str,
                    now_ts,
                ),
            )
            _upsert_user_sync(
                con,
                user_id=uid,
                username=username,
                first_name=first_name,
                last_name=last_name,
                language_code=language_code,
                is_premium=is_premium,
                ts=now_ts,
                inc_in=1,
                last_preview=f"User: {body}",
            )
    except Exception as exc:
        logger.debug("log_incoming_dm_sync failed user=%s: %s", uid, exc)


def log_outgoing_dm_sync(
    *,
    user_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    message_id: int | None = None,
    reply_to_message_id: int | None = None,
    msg_type: str = "text",
    content: str = "",
    extra_meta: Any = "",
    ts: float | None = None,
) -> None:
    uid = int(user_id or 0)
    if uid <= 0:
        return
    now_ts = float(ts if ts is not None else time.time())
    body = (content or "").strip() or f"[{msg_type}]"
    meta_str = _serialize_extra_meta(extra_meta)
    try:
        with _connect() as con:
            if message_id is not None:
                dup = con.execute(
                    "SELECT id, extra_meta, msg_type FROM dm_messages WHERE user_id = ? AND direction = 'out' AND message_id = ?",
                    (uid, int(message_id)),
                ).fetchone()
                if dup is not None:
                    prev_meta = parse_extra_meta(dup["extra_meta"])
                    new_meta = parse_extra_meta(meta_str)
                    merged = {**prev_meta, **new_meta}
                    merged["edited"] = True
                    final_mtype = str(dup["msg_type"] or "text")
                    if msg_type not in ("text_edit", "caption_edit") and msg_type:
                        final_mtype = msg_type[:32]
                    con.execute(
                        "UPDATE dm_messages SET content = ?, msg_type = ?, extra_meta = ? WHERE id = ?",
                        (body[:12000], final_mtype, _serialize_extra_meta(merged), int(dup["id"])),
                    )
                    _upsert_user_sync(
                        con,
                        user_id=uid,
                        username=username,
                        first_name=first_name,
                        last_name=last_name,
                        ts=now_ts,
                        last_preview=f"ELISHA: {body}",
                    )
                    return

            latency_ms: int | None = None
            last_in = con.execute(
                "SELECT created_ts FROM dm_messages WHERE user_id = ? AND direction = 'in' AND created_ts <= ? ORDER BY created_ts DESC, id DESC LIMIT 1",
                (uid, now_ts + 2.0),
            ).fetchone()
            if last_in is not None:
                diff = now_ts - float(last_in["created_ts"])
                if 0 <= diff <= 600:
                    latency_ms = int(round(diff * 1000))

            clean_mtype = "text" if msg_type == "text_edit" else ("media" if msg_type == "caption_edit" else (msg_type or "text"))
            con.execute(
                """
                INSERT INTO dm_messages
                (user_id, direction, message_id, reply_to_message_id, msg_type, content, extra_meta, latency_ms, created_ts)
                VALUES (?, 'out', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    int(message_id) if message_id is not None else None,
                    int(reply_to_message_id) if reply_to_message_id is not None else None,
                    clean_mtype[:32],
                    body[:12000],
                    meta_str,
                    latency_ms,
                    now_ts,
                ),
            )
            _upsert_user_sync(
                con,
                user_id=uid,
                username=username,
                first_name=first_name,
                last_name=last_name,
                ts=now_ts,
                inc_out=1,
                last_preview=f"ELISHA: {body}",
            )
    except Exception as exc:
        logger.debug("log_outgoing_dm_sync failed user=%s: %s", uid, exc)


# ==============================================================================
# AUTO-SYNC FROM `data/dm_engagement.db` (RECOVERS ALL PAST & LIVE ELISHA REPLIES!)
# ==============================================================================
def sync_from_dm_engagement_db_sync(target_user_id: int | None = None, *, force: bool = False) -> int:
    """Import missing ELISHA AI / Owner / Series replies (and user msgs) from `data/dm_engagement.db`."""
    global _LAST_ENG_SYNC_TS
    if not ENGAGEMENT_DB_PATH.is_file():
        return 0

    now_m = time.monotonic()
    if not force and target_user_id is None and (now_m - _LAST_ENG_SYNC_TS) < 8.0:
        return 0
    if target_user_id is None:
        _LAST_ENG_SYNC_TS = now_m

    imported = 0
    src = None
    try:
        src = sqlite3.connect(f"file:{ENGAGEMENT_DB_PATH}?mode=ro", uri=True, timeout=10)
        src.row_factory = sqlite3.Row
        src.execute("PRAGMA temp_store=MEMORY;")

        has_tbl = src.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='dm_messages'"
        ).fetchone()
        if not has_tbl:
            return 0

        with _connect() as dst:
            # Determine watermark for global sync (target_user_id sync checks all rows for that user)
            last_synced_id = 0
            if target_user_id is None:
                m_row = dst.execute(
                    "SELECT v FROM sync_state_meta WHERE k = 'dm_eng_last_id'"
                ).fetchone()
                if m_row:
                    with contextlib.suppress(Exception):
                        last_synced_id = int(m_row["v"])
                src_rows = src.execute(
                    "SELECT id, user_id, role, text, ts FROM dm_messages WHERE id > ? ORDER BY id ASC LIMIT 6000",
                    (last_synced_id,),
                ).fetchall()
            else:
                src_rows = src.execute(
                    "SELECT id, user_id, role, text, ts FROM dm_messages WHERE user_id = ? ORDER BY ts ASC, id ASC",
                    (int(target_user_id),),
                ).fetchall()

            if not src_rows:
                return 0

            # Also cache contact metadata from dm_contacts if present
            contacts_map: dict[int, dict[str, str]] = {}
            with contextlib.suppress(Exception):
                has_c = src.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='dm_contacts'"
                ).fetchone()
                if has_c:
                    uids_needed = sorted({int(r["user_id"]) for r in src_rows if int(r["user_id"] or 0) > 0})
                    if uids_needed:
                        ph = ",".join("?" for _ in uids_needed[:500])
                        for cr in src.execute(
                            f"SELECT user_id, username, first_name, last_name FROM dm_contacts WHERE user_id IN ({ph})",
                            uids_needed[:500],
                        ).fetchall():
                            contacts_map[int(cr["user_id"])] = {
                                "username": str(cr["username"] or ""),
                                "first_name": str(cr["first_name"] or ""),
                                "last_name": str(cr["last_name"] or ""),
                            }

            max_seen_id = last_synced_id
            touched_uids: set[int] = set()

            for r in src_rows:
                eng_id = int(r["id"])
                if eng_id > max_seen_id:
                    max_seen_id = eng_id
                uid = int(r["user_id"] or 0)
                if uid <= 0:
                    continue
                role = str(r["role"] or "").strip().lower()
                raw_txt = str(r["text"] or "").strip()
                if not raw_txt:
                    continue
                ts_val = float(r["ts"] or time.time())
                direction = "in" if role == "user" else "out"

                # Determine clean msg_type & metadata
                mtype = "text"
                meta: dict[str, Any] = {"eng_id": eng_id}
                if role == "assistant":
                    if raw_txt.startswith("[🎙️ Voice]") or raw_txt.startswith("[Voice]"):
                        mtype = "voice"
                    meta["source"] = "dm_ai"
                elif role == "admin":
                    meta["source"] = "owner_reply"
                    if raw_txt.startswith("[Photo"):
                        mtype = "photo"
                    elif raw_txt.startswith("[Sticker"):
                        mtype = "sticker"
                    elif raw_txt.startswith("[Voice"):
                        mtype = "voice"
                    elif raw_txt.startswith("[Video"):
                        mtype = "video"
                    elif raw_txt.startswith("[GIF"):
                        mtype = "animation"
                    elif raw_txt.startswith("[Audio"):
                        mtype = "audio"
                elif role in ("subah", "sawaal"):
                    meta["source"] = f"{role}_series"
                elif role == "user" and raw_txt.startswith("/"):
                    mtype = "command"

                # Smart deduplication:
                # 1) Already imported by exact eng_id?
                tag_like = f'%"eng_id":{eng_id}%'
                if dst.execute(
                    "SELECT 1 FROM dm_messages WHERE user_id = ? AND extra_meta LIKE ? LIMIT 1",
                    (uid, tag_like),
                ).fetchone():
                    continue

                # 2) Same direction + same normalized text within +/- 25 seconds (already captured by live hook!)
                norm_new = _norm_dedup_text(raw_txt)
                near_rows = dst.execute(
                    "SELECT content FROM dm_messages WHERE user_id = ? AND direction = ? AND created_ts BETWEEN ? AND ?",
                    (uid, direction, ts_val - 25.0, ts_val + 25.0),
                ).fetchall()
                if any(_norm_dedup_text(nr["content"]) == norm_new for nr in near_rows):
                    continue

                # Compute response latency for recovered outgoing ELISHA replies
                latency_ms: int | None = None
                if direction == "out":
                    prev_in = dst.execute(
                        "SELECT created_ts FROM dm_messages WHERE user_id = ? AND direction = 'in' AND created_ts <= ? ORDER BY created_ts DESC, id DESC LIMIT 1",
                        (uid, ts_val + 1.0),
                    ).fetchone()
                    if prev_in is not None:
                        diff = ts_val - float(prev_in["created_ts"])
                        if 0 <= diff <= 600:
                            latency_ms = int(round(diff * 1000))

                dst.execute(
                    """
                    INSERT INTO dm_messages
                    (user_id, direction, message_id, reply_to_message_id, msg_type, content, extra_meta, latency_ms, created_ts)
                    VALUES (?, ?, NULL, NULL, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        direction,
                        mtype,
                        raw_txt[:12000],
                        _serialize_extra_meta(meta),
                        latency_ms,
                        ts_val,
                    ),
                )

                cinfo = contacts_map.get(uid) or {}
                _upsert_user_sync(
                    dst,
                    user_id=uid,
                    username=cinfo.get("username", ""),
                    first_name=cinfo.get("first_name", ""),
                    last_name=cinfo.get("last_name", ""),
                    ts=ts_val,
                    inc_in=1 if direction == "in" else 0,
                    inc_out=1 if direction == "out" else 0,
                    last_preview=("User: " if direction == "in" else "ELISHA: ") + raw_txt,
                )
                touched_uids.add(uid)
                imported += 1

            if target_user_id is None and max_seen_id > last_synced_id:
                dst.execute(
                    "INSERT INTO sync_state_meta(k, v) VALUES ('dm_eng_last_id', ?) "
                    "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
                    (str(max_seen_id),),
                )

            # Reconcile exact counts for touched users
            for uid in touched_uids:
                ic = dst.execute(
                    "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND direction = 'in'", (uid,)
                ).fetchone()[0]
                oc = dst.execute(
                    "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND direction = 'out'", (uid,)
                ).fetchone()[0]
                dst.execute(
                    "UPDATE dm_users SET in_count = ?, out_count = ? WHERE user_id = ?",
                    (int(ic or 0), int(oc or 0), uid),
                )
    except Exception as exc:
        logger.debug("sync_from_dm_engagement_db_sync error: %s", exc)
    finally:
        if src is not None:
            with contextlib.suppress(Exception):
                src.close()

    return imported


def backfill_from_legacy_sources_sync() -> dict[str, int]:
    """Import historical private messages/users from `dm_engagement.db`, `quiz_bot.db`, & `scholars_dm_recipients.json`."""
    global _BACKFILLED
    if _BACKFILLED:
        return {"users": 0, "messages": 0}
    _BACKFILLED = True

    imported_users = 0
    imported_msgs = 0

    try:
        with _connect() as dst:
            if SCHOLARS_JSON_PATH.exists():
                try:
                    raw = json.loads(SCHOLARS_JSON_PATH.read_text(encoding="utf-8", errors="ignore"))
                    if isinstance(raw, dict):
                        for rec in raw.values():
                            if not isinstance(rec, dict) or not rec.get("id"):
                                continue
                            uid = int(rec["id"])
                            if uid <= 0:
                                continue
                            ts_val = time.time()
                            for k in ("last_started_at", "first_started_at"):
                                if rec.get(k):
                                    with contextlib.suppress(Exception):
                                        ts_val = datetime.fromisoformat(str(rec[k])).timestamp()
                                        break
                            _upsert_user_sync(
                                dst,
                                user_id=uid,
                                username=str(rec.get("username") or ""),
                                first_name=str(rec.get("first_name") or ""),
                                last_name=str(rec.get("last_name") or ""),
                                ts=ts_val,
                            )
                            imported_users += 1
                except Exception:
                    pass

            if QUIZ_DB_PATH.exists():
                src = sqlite3.connect(str(QUIZ_DB_PATH), timeout=10)
                src.row_factory = sqlite3.Row
                try:
                    src.execute("PRAGMA temp_store=MEMORY;")
                    known_ids = [
                        int(r["user_id"])
                        for r in dst.execute("SELECT user_id FROM dm_users").fetchall()
                    ]
                    for uid in known_ids:
                        urow = src.execute(
                            "SELECT username, first_name, last_name FROM users WHERE id = ?",
                            (uid,),
                        ).fetchone()
                        if urow:
                            _upsert_user_sync(
                                dst,
                                user_id=uid,
                                username=str(urow["username"] or ""),
                                first_name=str(urow["first_name"] or ""),
                                last_name=str(urow["last_name"] or ""),
                            )

                    has_bm = src.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name='bot_messages'"
                    ).fetchone()
                    if has_bm:
                        bm_rows = src.execute(
                            "SELECT chat_id, message_id, chat_title, text, created_at "
                            "FROM bot_messages WHERE chat_id > 0 ORDER BY created_at ASC LIMIT 5000"
                        ).fetchall()
                        for r in bm_rows:
                            uid = int(r["chat_id"])
                            mid = int(r["message_id"]) if r["message_id"] is not None else None
                            txt = str(r["text"] or "").strip()
                            if not txt:
                                continue
                            ts_val = time.time()
                            if r["created_at"]:
                                with contextlib.suppress(Exception):
                                    dt_obj = datetime.fromisoformat(str(r["created_at"]))
                                    if dt_obj.tzinfo is None:
                                        dt_obj = dt_obj.replace(tzinfo=timezone.utc)
                                    ts_val = dt_obj.timestamp()

                            if mid is not None:
                                dup = dst.execute(
                                    "SELECT id FROM dm_messages WHERE user_id = ? AND direction = 'out' AND message_id = ?",
                                    (uid, mid),
                                ).fetchone()
                                if dup is not None:
                                    continue

                            dst.execute(
                                """
                                INSERT INTO dm_messages
                                (user_id, direction, message_id, reply_to_message_id, msg_type, content, extra_meta, latency_ms, created_ts)
                                VALUES (?, 'out', ?, NULL, 'text', ?, 'legacy_import', NULL, ?)
                                """,
                                (uid, mid, txt[:12000], ts_val),
                            )
                            urow = src.execute(
                                "SELECT username, first_name, last_name FROM users WHERE id = ?",
                                (uid,),
                            ).fetchone()
                            _upsert_user_sync(
                                dst,
                                user_id=uid,
                                username=str(urow["username"] or "") if urow else "",
                                first_name=str(urow["first_name"] or "") if urow else str(r["chat_title"] or f"User {uid}"),
                                last_name=str(urow["last_name"] or "") if urow else "",
                                ts=ts_val,
                                inc_out=1,
                                last_preview=f"ELISHA: {txt}",
                            )
                            imported_msgs += 1
                finally:
                    src.close()
    except Exception as exc:
        logger.debug("backfill_from_legacy_sources_sync error: %s", exc)

    # Immediately recover ALL ELISHA replies from dm_engagement.db!
    imported_msgs += sync_from_dm_engagement_db_sync(force=True)
    return {"users": imported_users, "messages": imported_msgs}


# ==============================================================================
# QUERY & SEARCH API FOR /dmreport UI AND PDF GENERATOR
# ==============================================================================
def get_dm_overview_stats_sync() -> dict[str, Any]:
    backfill_from_legacy_sources_sync()
    sync_from_dm_engagement_db_sync()
    with _connect() as con:
        total_users = con.execute("SELECT COUNT(*) FROM dm_users").fetchone()[0]
        total_msgs = con.execute("SELECT COUNT(*) FROM dm_messages").fetchone()[0]
        in_msgs = con.execute("SELECT COUNT(*) FROM dm_messages WHERE direction = 'in'").fetchone()[0]
        out_msgs = con.execute("SELECT COUNT(*) FROM dm_messages WHERE direction = 'out'").fetchone()[0]

        today_start = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        active_today = con.execute(
            "SELECT COUNT(*) FROM dm_users WHERE last_seen_ts >= ?", (today_start,)
        ).fetchone()[0]

    return {
        "total_users": int(total_users or 0),
        "total_messages": int(total_msgs or 0),
        "incoming_messages": int(in_msgs or 0),
        "outgoing_messages": int(out_msgs or 0),
        "active_today": int(active_today or 0),
    }


def list_dm_users_sync(
    *,
    query: str = "",
    page: int = 0,
    page_size: int = 8,
    exclude_owner: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    backfill_from_legacy_sources_sync()
    sync_from_dm_engagement_db_sync()
    q = (query or "").strip()
    where_clauses: list[str] = []
    params: list[Any] = []

    if exclude_owner:
        owner_list = sorted({int(x) for x in OWNER_IDS if int(x) > 0} | {int(OWNER_ID)})
        ph = ",".join("?" for _ in owner_list)
        where_clauses.append(f"user_id NOT IN ({ph})")
        params.extend(owner_list)

    if q:
        q_clean = q.lstrip("@").strip()
        like = f"%{q_clean.lower()}%"
        where_clauses.append(
            "("
            "CAST(user_id AS TEXT) LIKE ? OR "
            "LOWER(COALESCE(username, '')) LIKE ? OR "
            "LOWER(TRIM(COALESCE(first_name, '') || ' ' || COALESCE(last_name, ''))) LIKE ? OR "
            "user_id IN (SELECT DISTINCT user_id FROM dm_messages WHERE LOWER(content) LIKE ?)"
            ")"
        )
        params.extend([like, like, like, like])

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    with _connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM dm_users {where_sql}", params).fetchone()[0]
        offset = max(0, int(page)) * max(1, int(page_size))
        rows = con.execute(
            f"""
            SELECT * FROM dm_users
            {where_sql}
            ORDER BY last_seen_ts DESC, (in_count + out_count) DESC
            LIMIT ? OFFSET ?
            """,
            params + [int(page_size), offset],
        ).fetchall()
        return [dict(r) for r in rows], int(total or 0)


def get_user_forensic_dossier_sync(
    user_id: int,
    max_messages: int | None = None,
    since_ts: float | None = None,
) -> dict[str, Any] | None:
    """Fetch complete profile, analytics, and chronological bidirectional chat messages for one user."""
    backfill_from_legacy_sources_sync()
    uid = int(user_id)
    # Always pull any ELISHA AI / Owner replies from dm_engagement.db for this exact user!
    sync_from_dm_engagement_db_sync(target_user_id=uid, force=True)

    with _connect() as con:
        urow = con.execute("SELECT * FROM dm_users WHERE user_id = ?", (uid,)).fetchone()
        if urow is None:
            m_any = con.execute("SELECT COUNT(*) FROM dm_messages WHERE user_id = ?", (uid,)).fetchone()[0]
            if not m_any:
                return None
            _upsert_user_sync(con, user_id=uid, first_name=f"User {uid}")
            urow = con.execute("SELECT * FROM dm_users WHERE user_id = ?", (uid,)).fetchone()

        user_info = dict(urow)

        where_m = "WHERE user_id = ?"
        m_params: list[Any] = [uid]
        if since_ts is not None and since_ts > 0:
            where_m += " AND created_ts >= ?"
            m_params.append(float(since_ts))

        if max_messages is not None and max_messages > 0:
            mrows = con.execute(
                f"""
                SELECT * FROM (
                    SELECT * FROM dm_messages
                    {where_m}
                    ORDER BY created_ts DESC, id DESC
                    LIMIT ?
                ) sub
                ORDER BY created_ts ASC, id ASC
                """,
                m_params + [int(max_messages)],
            ).fetchall()
        else:
            mrows = con.execute(
                f"SELECT * FROM dm_messages {where_m} ORDER BY created_ts ASC, id ASC",
                m_params,
            ).fetchall()

        messages = [dict(r) for r in mrows]

        msg_lookup: dict[int, tuple[str, str]] = {}
        all_mid_rows = con.execute(
            "SELECT message_id, direction, content FROM dm_messages WHERE user_id = ? AND message_id IS NOT NULL",
            (uid,),
        ).fetchall()
        for mr in all_mid_rows:
            mid_v = mr["message_id"]
            if mid_v is not None:
                msg_lookup[int(mid_v)] = (str(mr["direction"] or "in"), _clean_preview(str(mr["content"] or ""), 110))

        for m in messages:
            meta = parse_extra_meta(m.get("extra_meta"))
            m["_meta"] = meta
            rep_id = m.get("reply_to_message_id")
            if rep_id is not None and not meta.get("reply_preview"):
                hit = msg_lookup.get(int(rep_id))
                if hit:
                    meta["reply_sender"] = "User" if hit[0] == "in" else "ELISHA AI"
                    meta["reply_preview"] = hit[1]

        in_total = con.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND direction = 'in'", (uid,)
        ).fetchone()[0]
        out_total = con.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND direction = 'out'", (uid,)
        ).fetchone()[0]
        cmd_total = con.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND direction = 'in' AND msg_type = 'command'",
            (uid,),
        ).fetchone()[0]
        media_total = con.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND msg_type NOT IN ('text', 'command', 'text_edit')",
            (uid,),
        ).fetchone()[0]
        sticker_total = con.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE user_id = ? AND msg_type = 'sticker'",
            (uid,),
        ).fetchone()[0]
        avg_lat_row = con.execute(
            "SELECT AVG(latency_ms) FROM dm_messages WHERE user_id = ? AND direction = 'out' AND latency_ms IS NOT NULL",
            (uid,),
        ).fetchone()[0]

        if int(user_info.get("in_count") or 0) != int(in_total or 0) or int(user_info.get("out_count") or 0) != int(out_total or 0):
            with contextlib.suppress(Exception):
                con.execute(
                    "UPDATE dm_users SET in_count = ?, out_count = ? WHERE user_id = ?",
                    (int(in_total or 0), int(out_total or 0), uid),
                )
                user_info["in_count"] = int(in_total or 0)
                user_info["out_count"] = int(out_total or 0)

        cmd_rows = con.execute(
            "SELECT content FROM dm_messages WHERE user_id = ? AND direction = 'in' AND content LIKE '/%'",
            (uid,),
        ).fetchall()
        cmd_freq: dict[str, int] = {}
        for cr in cmd_rows:
            tok = (str(cr["content"] or "").split()[0].split("@")[0]).lower()
            if tok.startswith("/") and len(tok) <= 32:
                cmd_freq[tok] = cmd_freq.get(tok, 0) + 1
        top_commands = sorted(cmd_freq.items(), key=lambda x: (-x[1], x[0]))[:6]

        type_rows = con.execute(
            "SELECT msg_type, COUNT(*) AS cnt FROM dm_messages WHERE user_id = ? GROUP BY msg_type ORDER BY cnt DESC",
            (uid,),
        ).fetchall()
        type_breakdown = [(str(r["msg_type"]), int(r["cnt"])) for r in type_rows]

        hour_counts: dict[int, int] = {}
        active_days: set[str] = set()
        for m in messages:
            dt_ist = datetime.fromtimestamp(float(m["created_ts"]), tz=IST)
            hour_counts[dt_ist.hour] = hour_counts.get(dt_ist.hour, 0) + 1
            active_days.add(dt_ist.strftime("%Y-%m-%d"))
        peak_hour = max(hour_counts.items(), key=lambda x: x[1])[0] if hour_counts else None

    return {
        "user": user_info,
        "messages": messages,
        "stats": {
            "total_all": int(in_total or 0) + int(out_total or 0),
            "shown_count": len(messages),
            "in_count": int(in_total or 0),
            "out_count": int(out_total or 0),
            "cmd_count": int(cmd_total or 0),
            "media_count": int(media_total or 0),
            "sticker_count": int(sticker_total or 0),
            "active_days": len(active_days),
            "avg_latency_ms": int(round(float(avg_lat_row))) if avg_lat_row is not None else None,
            "top_commands": top_commands,
            "type_breakdown": type_breakdown,
            "peak_hour_ist": peak_hour,
            "since_ts": since_ts,
        },
    }

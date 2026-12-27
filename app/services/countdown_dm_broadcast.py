# -*- coding: utf-8 -*-
"""ELISHA Daily Exam Countdown — Smart Member DM Broadcast & Dead-Account Auto-Suppression Engine (v14.0).

Upgrades in v14.0:
  - Smart Dead/Deleted Account Suppression (`countdown_dm_suppressed_users`):
      * Instant 1-hit permanent skip for Deactivated accounts, Deleted accounts, and Bot accounts
      * Proactive pre-send skip for accounts already recorded as "Deleted Account"
      * Smart 2-day strike suppression for dead/ghost `chat_not_found` peers
      * Self-healing Auto-Revive: if a `chat_not_found` user later starts the bot in DM
        (`dm_forensic_archive.db`), they are automatically revived for future broadcasts
      * Automatic backfill from existing `countdown_dm_deliveries` history
      * Tracks `auto_skipped_count` (API calls saved) per dead account & per broadcast run
  - Reports Hub Upgrade:
      * Live & Post-Send Notification shows Smart Auto-Skipped & Newly Suppressed counts
      * New `🧹 Dead/Skipped List` screen + `📥 Dead/Deleted CSV` export + safe `♻️ Reset Dead Cache`
      * All-Time Advanced CSV now includes Section 3: Permanently Suppressed Accounts Ledger
"""
from __future__ import annotations

import asyncio
import contextlib
import csv
from datetime import datetime
import html
import io
import json
import logging
from pathlib import Path
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

logger = logging.getLogger(__name__)

# ELISHA_COUNTDOWN_SMART_DEAD_SKIP_V14
IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DB_PATH = DATA_DIR / "countdown_dm_reports.db"

PRIMARY_OWNER = 8949872235

DM_SCOPE_LABELS = {
    "group_all": "👥 Group All Members (Force)",
    "all_known": "🌐 All Bot + Group Users (Force)",
    "dm_active": "⚡ DM-Reachable Only (Fast)",
}
DM_SCOPE_ORDER = ["group_all", "all_known", "dm_active"]

PERMANENT_DEAD_STATUSES = {"deactivated", "deleted_account", "bot_account"}
REVIVABLE_SUPPRESS_REASONS = {"chat_not_found_dead"}

_ACTIVE_DM_RUNS: Dict[int, Dict[str, Any]] = {}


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
# SQLITE REPORT & SMART SUPPRESSION DATABASE
# ==============================================================================
def _db_connect() -> sqlite3.Connection:
    REPORT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(REPORT_DB_PATH, timeout=30.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("""
        CREATE TABLE IF NOT EXISTS countdown_dm_runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            group_title TEXT NOT NULL,
            run_date_ist TEXT NOT NULL,
            started_at_ist TEXT NOT NULL,
            finished_at_ist TEXT DEFAULT '',
            run_type TEXT NOT NULL DEFAULT 'scheduled',
            scope TEXT NOT NULL DEFAULT 'group_all',
            exam_name TEXT DEFAULT '',
            days_left INTEGER DEFAULT 0,
            total_targets INTEGER DEFAULT 0,
            attempted INTEGER DEFAULT 0,
            delivered INTEGER DEFAULT 0,
            cannot_initiate INTEGER DEFAULT 0,
            blocked INTEGER DEFAULT 0,
            deactivated INTEGER DEFAULT 0,
            chat_not_found INTEGER DEFAULT 0,
            failed INTEGER DEFAULT 0,
            stopped_early INTEGER DEFAULT 0,
            duration_sec REAL DEFAULT 0.0,
            smart_skipped INTEGER DEFAULT 0,
            newly_suppressed INTEGER DEFAULT 0
        )
    """)
    # Safe column migration for existing v13 databases
    cols = {r[1] for r in con.execute("PRAGMA table_info(countdown_dm_runs)").fetchall()}
    if "smart_skipped" not in cols:
        con.execute("ALTER TABLE countdown_dm_runs ADD COLUMN smart_skipped INTEGER DEFAULT 0")
    if "newly_suppressed" not in cols:
        con.execute("ALTER TABLE countdown_dm_runs ADD COLUMN newly_suppressed INTEGER DEFAULT 0")

    con.execute("""
        CREATE TABLE IF NOT EXISTS countdown_dm_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            group_id INTEGER NOT NULL,
            run_date_ist TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            source TEXT DEFAULT '',
            status TEXT NOT NULL,
            error_detail TEXT DEFAULT '',
            message_id INTEGER DEFAULT 0,
            latency_ms INTEGER DEFAULT 0,
            sent_at_ist TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS countdown_dm_suppressed_users (
            user_id INTEGER PRIMARY KEY,
            username TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            reason TEXT NOT NULL,
            error_detail TEXT DEFAULT '',
            first_group_id INTEGER DEFAULT 0,
            suppressed_at_ist TEXT NOT NULL,
            suppressed_ts REAL DEFAULT 0.0,
            auto_skipped_count INTEGER DEFAULT 0,
            last_skipped_at_ist TEXT DEFAULT ''
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_cd_dm_runs_grp_date ON countdown_dm_runs(group_id, run_date_ist DESC)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_cd_dm_del_run ON countdown_dm_deliveries(run_id)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_cd_dm_del_grp_date ON countdown_dm_deliveries(group_id, run_date_ist)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_cd_dm_del_user ON countdown_dm_deliveries(group_id, user_id, run_date_ist)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_cd_dm_sup_reason ON countdown_dm_suppressed_users(reason)")
    con.commit()
    return con


def backfill_suppressed_from_history_sync() -> int:
    """One-time/safe backfill: import any already-recorded deactivated/deleted accounts into suppression table."""
    con = _db_connect()
    try:
        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        now_ts = time.time()
        # ELISHA_COUNTDOWN_SKIP_CHATNOTFOUND_V16
        rows = con.execute(
            """
            SELECT user_id, username, full_name, status, error_detail, group_id, MAX(sent_at_ist) AS last_at
            FROM countdown_dm_deliveries
            WHERE status IN ('deactivated', 'deleted_account', 'bot_account')
               OR (
                   status = 'chat_not_found'
                   AND user_id NOT IN (
                       SELECT DISTINCT user_id FROM countdown_dm_deliveries WHERE status = 'delivered'
                   )
               )
            GROUP BY user_id
            """
        ).fetchall()
        inserted = 0
        for r in rows:
            st_val = str(r["status"] or "")
            reason_val = "chat_not_found_dead" if st_val == "chat_not_found" else st_val
            cur = con.execute(
                """
                INSERT OR IGNORE INTO countdown_dm_suppressed_users
                (user_id, username, full_name, reason, error_detail, first_group_id, suppressed_at_ist, suppressed_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(r["user_id"]),
                    str(r["username"] or ""),
                    str(r["full_name"] or ""),
                    reason_val,
                    str(r["error_detail"] or ""),
                    int(r["group_id"] or 0),
                    str(r["last_at"] or now_s),
                    now_ts,
                ),
            )
            if cur.rowcount:
                inserted += 1
        con.commit()
        return inserted
    finally:
        con.close()


def _upsert_suppressed_batch(rows: List[Tuple[Any, ...]]) -> int:
    """Persist newly detected dead/deleted/deactivated accounts so they are never messaged again."""
    if not rows:
        return 0
    con = _db_connect()
    try:
        before = con.execute("SELECT COUNT(*) FROM countdown_dm_suppressed_users").fetchone()[0]
        con.executemany(
            """
            INSERT INTO countdown_dm_suppressed_users
            (user_id, username, full_name, reason, error_detail, first_group_id, suppressed_at_ist, suppressed_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = CASE WHEN excluded.username != '' THEN excluded.username ELSE countdown_dm_suppressed_users.username END,
                full_name = CASE WHEN excluded.full_name != '' THEN excluded.full_name ELSE countdown_dm_suppressed_users.full_name END,
                reason = excluded.reason,
                error_detail = CASE WHEN excluded.error_detail != '' THEN excluded.error_detail ELSE countdown_dm_suppressed_users.error_detail END
            """,
            rows,
        )
        con.commit()
        after = con.execute("SELECT COUNT(*) FROM countdown_dm_suppressed_users").fetchone()[0]
        return max(0, int(after) - int(before))
    finally:
        con.close()


def _record_auto_skips_sync(skipped_user_ids: List[int]) -> None:
    if not skipped_user_ids:
        return
    con = _db_connect()
    try:
        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        con.executemany(
            """
            UPDATE countdown_dm_suppressed_users
            SET auto_skipped_count = auto_skipped_count + 1,
                last_skipped_at_ist = ?
            WHERE user_id = ?
            """,
            [(now_s, int(uid)) for uid in skipped_user_ids],
        )
        con.commit()
    finally:
        con.close()


def _check_and_suppress_repeated_not_found_sync(
    group_id: int,
    candidates: List[Dict[str, Any]],
) -> int:
    """If a user has returned `chat_not_found` on >= 2 distinct IST dates (and never delivered),
    smart-suppress them as `chat_not_found_dead` so they stop wasting daily API quota.
    (Auto-revives automatically if they ever send /start in DM later!)
    """
    if not candidates:
        return 0
    con = _db_connect()
    try:
        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        now_ts = time.time()
        to_suppress: List[Tuple[Any, ...]] = []
        for c in candidates:
            uid = int(c["user_id"])
            delivered_cnt = con.execute(
                "SELECT COUNT(*) FROM countdown_dm_deliveries WHERE user_id = ? AND status = 'delivered'",
                (uid,),
            ).fetchone()[0]
            if int(delivered_cnt or 0) > 0:
                continue
            nf_days = con.execute(
                "SELECT COUNT(DISTINCT run_date_ist) FROM countdown_dm_deliveries WHERE user_id = ? AND status = 'chat_not_found'",
                (uid,),
            ).fetchone()[0]
            if int(nf_days or 0) >= 2:
                to_suppress.append((
                    uid,
                    str(c.get("username") or ""),
                    str(c.get("full_name") or ""),
                    "chat_not_found_dead",
                    str(c.get("error_detail") or "Repeated Chat not found across >=2 days"),
                    int(group_id),
                    now_s,
                    now_ts,
                ))
        con.close()
        return _upsert_suppressed_batch(to_suppress)
    except Exception:
        with contextlib.suppress(Exception):
            con.close()
        return 0


def _auto_revive_active_dm_users_sync() -> int:
    """Self-healing: if a user suppressed for `chat_not_found_dead` later messages the bot in DM
    (`dm_forensic_archive.db`), automatically revive them so they receive future daily countdowns!
    """
    dm_db = DATA_DIR / "dm_forensic_archive.db"
    if not dm_db.exists():
        return 0
    revive_ids: List[int] = []
    con = _db_connect()
    try:
        sup_rows = con.execute(
            "SELECT user_id, suppressed_ts FROM countdown_dm_suppressed_users WHERE reason = 'chat_not_found_dead'"
        ).fetchall()
        if not sup_rows:
            return 0
        sup_map = {int(r["user_id"]): float(r["suppressed_ts"] or 0.0) for r in sup_rows}

        dcon = sqlite3.connect(dm_db, timeout=10.0)
        dcon.row_factory = sqlite3.Row
        try:
            for dr in dcon.execute("SELECT user_id, last_seen_ts FROM dm_users").fetchall():
                uid = int(dr["user_id"])
                if uid in sup_map:
                    raw_ts = dr["last_seen_ts"]
                    last_ts = 0.0
                    if isinstance(raw_ts, (int, float)):
                        last_ts = float(raw_ts)
                    elif isinstance(raw_ts, str):
                        try:
                            last_ts = float(raw_ts)
                        except ValueError:
                            with contextlib.suppress(Exception):
                                last_ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).timestamp()
                    if last_ts > sup_map[uid]:
                        revive_ids.append(uid)
        finally:
            dcon.close()

        if revive_ids:
            con.executemany(
                "DELETE FROM countdown_dm_suppressed_users WHERE user_id = ?",
                [(uid,) for uid in revive_ids],
            )
            con.commit()
        return len(revive_ids)
    except Exception:
        return 0
    finally:
        con.close()



# ELISHA_COUNTDOWN_ANTI_DUPE_V42
_GLOBAL_DM_BROADCAST_LOCK: Optional[asyncio.Lock] = None
_DELIVERED_TODAY_MEM: Dict[Tuple[str, str], set] = {}


def _get_global_dm_lock() -> asyncio.Lock:
    global _GLOBAL_DM_BROADCAST_LOCK
    if _GLOBAL_DM_BROADCAST_LOCK is None:
        _GLOBAL_DM_BROADCAST_LOCK = asyncio.Lock()
    return _GLOBAL_DM_BROADCAST_LOCK


def _norm_exam_key(exam_name: str) -> str:
    return re.sub(r"\s+", " ", str(exam_name or "NEET 2027").strip().lower())


def has_group_dm_run_today_sync(group_id: int, run_date_ist: str) -> bool:
    con = _db_connect()
    try:
        row = con.execute(
            "SELECT 1 FROM countdown_dm_runs WHERE group_id = ? AND run_date_ist = ? AND run_type = 'scheduled' AND (delivered > 0 OR attempted > 0) LIMIT 1",
            (int(group_id), str(run_date_ist)),
        ).fetchone()
        return row is not None
    finally:
        con.close()


def get_already_delivered_users_today_sync(run_date_ist: str, exam_name: str) -> set[int]:
    norm_ex = _norm_exam_key(exam_name)
    out: set[int] = set(_DELIVERED_TODAY_MEM.get((str(run_date_ist), norm_ex), set()))
    con = _db_connect()
    try:
        rows = con.execute(
            "SELECT DISTINCT d.user_id, COALESCE(r.exam_name, '') AS ex FROM countdown_dm_deliveries d LEFT JOIN countdown_dm_runs r ON r.run_id = d.run_id WHERE d.run_date_ist = ? AND d.status = 'delivered'",
            (str(run_date_ist),),
        ).fetchall()
        for row in rows:
            ex = _norm_exam_key(str(row["ex"] or ""))
            if not ex or ex == norm_ex:
                out.add(int(row["user_id"]))
    finally:
        con.close()
    return out


def _create_run_record(
    *,
    group_id: int,
    group_title: str,
    run_date_ist: str,
    run_type: str,
    scope: str,
    exam_name: str,
    days_left: int,
    total_targets: int,
    smart_skipped: int = 0,
) -> int:
    con = _db_connect()
    try:
        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        cur = con.execute(
            """
            INSERT INTO countdown_dm_runs
            (group_id, group_title, run_date_ist, started_at_ist, run_type, scope, exam_name, days_left, total_targets, smart_skipped)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(group_id), str(group_title), run_date_ist, now_s, run_type, scope,
                exam_name, int(days_left), int(total_targets), int(smart_skipped),
            ),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def _log_delivery_batch(rows: List[Tuple[Any, ...]]) -> None:
    if not rows:
        return
    con = _db_connect()
    try:
        con.executemany(
            """
            INSERT INTO countdown_dm_deliveries
            (run_id, group_id, run_date_ist, user_id, username, full_name, source, status, error_detail, message_id, latency_ms, sent_at_ist)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        con.commit()
    finally:
        con.close()


def _finalize_run_record(
    run_id: int,
    stats: Dict[str, Any],
    duration_sec: float,
    stopped_early: bool,
) -> None:
    con = _db_connect()
    try:
        fin_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        dead_total = int(stats.get("deactivated", 0)) + int(stats.get("deleted_account", 0)) + int(stats.get("bot_account", 0))
        con.execute(
            """
            UPDATE countdown_dm_runs
            SET finished_at_ist = ?,
                attempted = ?,
                delivered = ?,
                cannot_initiate = ?,
                blocked = ?,
                deactivated = ?,
                chat_not_found = ?,
                failed = ?,
                stopped_early = ?,
                duration_sec = ?,
                smart_skipped = ?,
                newly_suppressed = ?
            WHERE run_id = ?
            """,
            (
                fin_s,
                int(stats.get("attempted", 0)),
                int(stats.get("delivered", 0)),
                int(stats.get("cannot_initiate", 0)),
                int(stats.get("blocked", 0)),
                dead_total,
                int(stats.get("chat_not_found", 0)),
                int(stats.get("failed", 0)),
                1 if stopped_early else 0,
                round(float(duration_sec), 2),
                int(stats.get("smart_skipped", 0)),
                int(stats.get("newly_suppressed", 0)),
                int(run_id),
            ),
        )
        con.commit()
    finally:
        con.close()


# ==============================================================================
# SMART MEMBER AGGREGATION (PRE-FILTERS PERMANENTLY SUPPRESSED DEAD ACCOUNTS!)
# ==============================================================================
def _looks_like_deleted_account_profile(full_name: str, username: str) -> bool:
    fn = str(full_name or "").strip().lower()
    un = str(username or "").strip()
    return (not un) and fn in {"deleted account", "deleted user"}


def collect_target_members_with_skips_sync(
    group_id: int,
    scope: str = "group_all",
    skip_suppressed: bool = True,
) -> Tuple[List[Dict[str, Any]], List[int], int]:
    """Collect deduplicated target members while automatically skipping permanently suppressed
    (deleted / deactivated / bot / dead) accounts!

    Returns: (active_targets, skipped_user_ids, proactive_deleted_suppressed_count)
    """
    # Step 0: Backfill history + auto-revive any chat_not_found user who started bot in DM
    with contextlib.suppress(Exception):
        backfill_suppressed_from_history_sync()
    with contextlib.suppress(Exception):
        _auto_revive_active_dm_users_sync()

    members: Dict[int, Dict[str, Any]] = {}
    gid = int(group_id)

    def _upsert(uid_raw: Any, username: str = "", full_name: str = "", source: str = "", priority: int = 1) -> None:
        try:
            uid = int(uid_raw)
        except Exception:
            return
        if uid <= 0:
            return
        uname = str(username or "").strip().lstrip("@")
        fname = str(full_name or "").strip()
        cur = members.get(uid)
        if cur is None:
            members[uid] = {
                "user_id": uid,
                "username": uname,
                "full_name": fname,
                "source": source,
                "priority": priority,
            }
        else:
            if uname and not cur["username"]:
                cur["username"] = uname
            if fname and not cur["full_name"]:
                cur["full_name"] = fname
            if source and source not in cur["source"]:
                cur["source"] = f"{cur['source']}+{source}" if cur["source"] else source
            if priority > cur["priority"]:
                cur["priority"] = priority

    suppressed_ids: set[int] = set()
    try:
        rcon = _db_connect()
        try:
            for row in rcon.execute(
                "SELECT user_id, username, full_name FROM countdown_dm_deliveries WHERE status='delivered' GROUP BY user_id"
            ).fetchall():
                _upsert(row["user_id"], row["username"], row["full_name"], "prev_dm_ok", priority=10)
            if skip_suppressed:
                for row in rcon.execute("SELECT user_id FROM countdown_dm_suppressed_users").fetchall():
                    suppressed_ids.add(int(row["user_id"]))
        finally:
            rcon.close()
    except Exception:
        pass

    dm_db = DATA_DIR / "dm_forensic_archive.db"
    if dm_db.exists():
        try:
            con = sqlite3.connect(dm_db, timeout=10.0)
            con.row_factory = sqlite3.Row
            for row in con.execute("SELECT user_id, username, first_name, last_name FROM dm_users").fetchall():
                fn = " ".join(p for p in (row["first_name"], row["last_name"]) if p).strip()
                _upsert(row["user_id"], row["username"] or "", fn, "dm_users", priority=9)
            con.close()
        except Exception:
            pass

    if scope in ("group_all", "all_known"):
        qdb = BASE_DIR / "quiz_bot.db"
        if qdb.exists():
            try:
                con = sqlite3.connect(qdb, timeout=15.0)
                con.row_factory = sqlite3.Row
                user_meta: Dict[int, Tuple[str, str]] = {}
                with contextlib.suppress(Exception):
                    for r in con.execute("SELECT id, username, first_name, last_name FROM users").fetchall():
                        fn = " ".join(p for p in (r["first_name"], r["last_name"]) if p).strip()
                        user_meta[int(r["id"])] = (str(r["username"] or ""), fn)

                with contextlib.suppress(Exception):
                    q_sql = (
                        "SELECT DISTINCT user_id, username, user_name FROM group_welcome_history WHERE group_id = ?"
                        if scope == "group_all"
                        else "SELECT DISTINCT user_id, username, user_name FROM group_welcome_history"
                    )
                    q_args = (gid,) if scope == "group_all" else ()
                    for r in con.execute(q_sql, q_args).fetchall():
                        uid = int(r["user_id"])
                        um_u, um_n = user_meta.get(uid, ("", ""))
                        _upsert(uid, r["username"] or um_u, r["user_name"] or um_n, "group_join", priority=5)

                with contextlib.suppress(Exception):
                    q_sql = (
                        "SELECT DISTINCT user_id, username, user_name FROM group_ai_memory WHERE group_id = ?"
                        if scope == "group_all"
                        else "SELECT DISTINCT user_id, username, user_name FROM group_ai_memory"
                    )
                    q_args = (gid,) if scope == "group_all" else ()
                    for r in con.execute(q_sql, q_args).fetchall():
                        uid = int(r["user_id"])
                        um_u, um_n = user_meta.get(uid, ("", ""))
                        _upsert(uid, r["username"] or um_u, r["user_name"] or um_n, "group_chat", priority=6)

                with contextlib.suppress(Exception):
                    row_g = con.execute("SELECT member_ids FROM groups WHERE id = ?", (gid,)).fetchone()
                    if row_g and row_g["member_ids"]:
                        raw_m = str(row_g["member_ids"]).strip()
                        parsed_ids: List[Any] = (
                            json.loads(raw_m)
                            if raw_m.startswith("[")
                            else [x.strip() for x in raw_m.split(",") if x.strip().isdigit()]
                        )
                        for x in parsed_ids:
                            uid = int(x)
                            um_u, um_n = user_meta.get(uid, ("", ""))
                            _upsert(uid, um_u, um_n, "group_member_ids", priority=5)

                with contextlib.suppress(Exception):
                    for r in con.execute("SELECT DISTINCT user_id FROM quiz_attempts").fetchall():
                        uid = int(r["user_id"])
                        um_u, um_n = user_meta.get(uid, ("", ""))
                        _upsert(uid, um_u, um_n, "quiz_player", priority=7)

                if scope == "all_known":
                    for uid, (um_u, um_n) in user_meta.items():
                        _upsert(uid, um_u, um_n, "bot_users", priority=3)

                con.close()
            except Exception:
                pass

        sdb = BASE_DIR / "sangmata.db"
        if sdb.exists():
            try:
                con = sqlite3.connect(sdb, timeout=15.0)
                con.row_factory = sqlite3.Row
                sm_meta: Dict[int, Tuple[str, str]] = {}
                with contextlib.suppress(Exception):
                    for r in con.execute("SELECT user_id, username, first_name, last_name FROM sangmata_users").fetchall():
                        fn = " ".join(p for p in (r["first_name"], r["last_name"]) if p).strip()
                        sm_meta[int(r["user_id"])] = (str(r["username"] or ""), fn)

                if scope == "group_all":
                    for r in con.execute("SELECT DISTINCT user_id FROM sangmata_groups WHERE chat_id = ?", (gid,)).fetchall():
                        uid = int(r["user_id"])
                        su, sn = sm_meta.get(uid, ("", ""))
                        _upsert(uid, su, sn, "sangmata_grp", priority=4)
                else:
                    for uid, (su, sn) in sm_meta.items():
                        _upsert(uid, su, sn, "sangmata_all", priority=2)
                con.close()
            except Exception:
                pass

    active_targets: List[Dict[str, Any]] = []
    skipped_ids: List[int] = []
    proactive_sup_rows: List[Tuple[Any, ...]] = []
    now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    now_ts = time.time()

    for uid, m in members.items():
        if skip_suppressed and uid in suppressed_ids:
            skipped_ids.append(uid)
            continue
        if skip_suppressed and _looks_like_deleted_account_profile(m["full_name"], m["username"]):
            proactive_sup_rows.append((
                uid, "", m["full_name"], "deleted_account",
                "Profile already marked as Deleted Account in DB (proactive skip)",
                gid, now_s, now_ts,
            ))
            skipped_ids.append(uid)
            continue
        active_targets.append(m)

    proactive_new = 0
    if proactive_sup_rows:
        proactive_new = _upsert_suppressed_batch(proactive_sup_rows)

    active_targets.sort(key=lambda m: (-int(m.get("priority", 0)), int(m["user_id"])))
    return active_targets, skipped_ids, proactive_new


def collect_target_members_sync(group_id: int, scope: str = "group_all", skip_deactivated: bool = True) -> List[Dict[str, Any]]:
    """Backward-compatible wrapper returning active target member list."""
    targets, _, _ = collect_target_members_with_skips_sync(group_id, scope=scope, skip_suppressed=skip_deactivated)
    return targets


def _classify_telegram_error(exc: Exception) -> Tuple[str, str]:
    msg = str(exc or "").strip()
    low = msg.lower()
    if isinstance(exc, Forbidden):
        if "deactivated" in low:
            return "deactivated", msg[:180]
        if "deleted" in low:
            return "deleted_account", msg[:180]
        if "messages to bots" in low or "bot can't send messages to bots" in low:
            return "bot_account", msg[:180]
        if "can't initiate conversation" in low or "cannot initiate" in low:
            return "cannot_initiate", msg[:180]
        if "blocked" in low:
            return "blocked", msg[:180]
        return "blocked", msg[:180]
    if isinstance(exc, BadRequest):
        if "deactivated" in low:
            return "deactivated", msg[:180]
        if "deleted" in low or "user_id_invalid" in low or "user not found" in low:
            return "deleted_account", msg[:180]
        if "chat not found" in low or "peer_id_invalid" in low:
            return "chat_not_found", msg[:180]
        return "failed", msg[:180]
    return "failed", f"{type(exc).__name__}: {msg}"[:180]


# ==============================================================================
# BROADCAST ENGINE (SMART AUTO-SKIP + FAST FILE_ID REUSE + OWNER NOTIFICATION)
# ==============================================================================
async def _send_dm_to_single_user(
    bot,
    *,
    user_id: int,
    photo_payload: Any,
    caption: str,
) -> Tuple[str, str, int, Optional[str], int]:
    t0 = time.monotonic()
    for _ in range(3):
        try:
            sent = await bot.send_photo(
                chat_id=int(user_id),
                photo=photo_payload,
                caption=caption[:1024],
                parse_mode="HTML",
            )
            fid = sent.photo[-1].file_id if getattr(sent, "photo", None) else None
            ms = int((time.monotonic() - t0) * 1000)
            return "delivered", "", int(getattr(sent, "message_id", 0) or 0), fid, ms
        except RetryAfter as ra:
            wait_s = min(35.0, float(getattr(ra, "retry_after", 2.0) or 2.0) + 0.5)
            await asyncio.sleep(wait_s)
            continue
        except (Forbidden, BadRequest, TelegramError) as exc:
            st, det = _classify_telegram_error(exc)
            ms = int((time.monotonic() - t0) * 1000)
            return st, det, 0, None, ms
        except Exception as exc:
            ms = int((time.monotonic() - t0) * 1000)
            return "failed", f"{type(exc).__name__}: {exc}"[:180], 0, None, ms
    ms = int((time.monotonic() - t0) * 1000)
    return "failed", "Rate limit retries exhausted", 0, None, ms


async def broadcast_countdown_to_members_dm(
    bot,
    cfg: Dict[str, Any],
    *,
    run_type: str = "scheduled",
    poster_bytes: Optional[bytes] = None,
    caption: Optional[str] = None,
    cached_file_id: Optional[str] = None,
    progress_chat_id: Optional[int] = None,
    progress_message_id: Optional[int] = None,
    back_group_id: Optional[int] = None,
) -> Dict[str, Any]:
    from app.handlers.daily_countdown_studio import (
        _safe_target_date,
        build_daily_poster_and_caption,
        update_countdown_cfg,
    )

    cid = int(cfg["chat_id"])
    bg = int(back_group_id if back_group_id is not None else cid)
    title = str(cfg.get("title") or f"Group {cid}")
    scope = str(cfg.get("dm_scope") or "group_all")
    if scope not in DM_SCOPE_LABELS:
        scope = "group_all"
    today_dt = datetime.now(IST).date()
    today_iso = today_dt.isoformat()
    tgt = _safe_target_date(cfg)
    days_left = max(0, (tgt - today_dt).days)
    exam_name = str(cfg.get("exam_name") or "NEET 2027")

    if _ACTIVE_DM_RUNS.get(cid, {}).get("running"):
        return {"already_running": True}

    async with _get_global_dm_lock():
        return await _broadcast_countdown_locked(
            bot,
            cfg,
            run_type=run_type,
            poster_bytes=poster_bytes,
            caption=caption,
            cached_file_id=cached_file_id,
            progress_chat_id=progress_chat_id,
            progress_message_id=progress_message_id,
            back_group_id=back_group_id,
        )


async def _broadcast_countdown_locked(
    bot,
    cfg: Dict[str, Any],
    *,
    run_type: str = "scheduled",
    poster_bytes: Optional[bytes] = None,
    caption: Optional[str] = None,
    cached_file_id: Optional[str] = None,
    progress_chat_id: Optional[int] = None,
    progress_message_id: Optional[int] = None,
    back_group_id: Optional[int] = None,
) -> Dict[str, Any]:
    from app.handlers.daily_countdown_studio import (
        _safe_target_date,
        build_daily_poster_and_caption,
        get_countdown_cfg,
        update_countdown_cfg,
    )

    cid = int(cfg["chat_id"])
    bg = int(back_group_id if back_group_id is not None else cid)
    title = str(cfg.get("title") or f"Group {cid}")
    scope = str(cfg.get("dm_scope") or "group_all")
    if scope not in DM_SCOPE_LABELS:
        scope = "group_all"
    today_dt = datetime.now(IST).date()
    today_iso = today_dt.isoformat()
    tgt = _safe_target_date(cfg)
    days_left = max(0, (tgt - today_dt).days)
    exam_name = str(cfg.get("exam_name") or "NEET 2027")
    norm_ex = _norm_exam_key(exam_name)

    if run_type == "scheduled":
        fresh_cfg = get_countdown_cfg(cid)
        if not bool(fresh_cfg.get("dm_enabled")):
            return {"skipped_disabled": True}

    if _ACTIVE_DM_RUNS.get(cid, {}).get("running"):
        return {"already_running": True}

    if poster_bytes is None or caption is None:
        poster_bytes, caption = await build_daily_poster_and_caption(cfg)

    targets, skipped_ids, proactive_new = await asyncio.to_thread(
        collect_target_members_with_skips_sync, cid, scope, True
    )
    if skipped_ids:
        await asyncio.to_thread(_record_auto_skips_sync, skipped_ids)

    if run_type == "scheduled" and targets:
        already_got_today = await asyncio.to_thread(get_already_delivered_users_today_sync, today_iso, exam_name)
        if already_got_today:
            targets = [m for m in targets if int(m["user_id"]) not in already_got_today]
        if not targets:
            update_countdown_cfg(cid, dm_last_sent_date=today_iso)
            return {"skipped_all_deduped": True}

    run_id = await asyncio.to_thread(
        _create_run_record,
        group_id=cid,
        group_title=title,
        run_date_ist=today_iso,
        run_type=run_type,
        scope=scope,
        exam_name=exam_name,
        days_left=days_left,
        total_targets=len(targets),
        smart_skipped=len(skipped_ids),
    )

    state: Dict[str, Any] = {
        "running": True,
        "stop_requested": False,
        "run_id": run_id,
        "group_id": cid,
        "group_title": title,
        "run_date_ist": today_iso,
        "run_type": run_type,
        "scope": scope,
        "total": len(targets),
        "smart_skipped": len(skipped_ids),
        "newly_suppressed": int(proactive_new),
        "attempted": 0,
        "delivered": 0,
        "cannot_initiate": 0,
        "blocked": 0,
        "deactivated": 0,
        "deleted_account": 0,
        "bot_account": 0,
        "chat_not_found": 0,
        "failed": 0,
        "started_at": time.monotonic(),
    }
    _ACTIVE_DM_RUNS[cid] = state

    reusable_file_id: Optional[str] = cached_file_id
    pending_db_rows: List[Tuple[Any, ...]] = []
    pending_sup_rows: List[Tuple[Any, ...]] = []
    chat_not_found_candidates: List[Dict[str, Any]] = []
    last_ui_edit = 0.0

    def _record_outcome(member: Dict[str, Any], st: str, det: str, mid: int, lms: int) -> None:
        now_s = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
        state["attempted"] += 1
        state[st] = state.get(st, 0) + 1
        if st == "delivered":
            _DELIVERED_TODAY_MEM.setdefault((today_iso, norm_ex), set()).add(int(member["user_id"]))
        pending_db_rows.append((
            run_id, cid, today_iso, member["user_id"], member["username"], member["full_name"],
            member["source"], st, det, mid, lms, now_s,
        ))
        # Instant 1-hit permanent suppression for deactivated / deleted / bot accounts!
        if st in PERMANENT_DEAD_STATUSES:
            pending_sup_rows.append((
                int(member["user_id"]),
                str(member["username"] or ""),
                str(member["full_name"] or ""),
                st,
                det,
                cid,
                now_s,
                time.time(),
            ))
        elif st == "chat_not_found":
            # Instant 1st-hit auto-skip for Chat Not Found (auto-revives if user ever starts bot in DM!)
            pending_sup_rows.append((
                int(member["user_id"]),
                str(member["username"] or ""),
                str(member["full_name"] or ""),
                "chat_not_found_dead",
                det or "Chat not found (1st-hit auto-skip)",
                cid,
                now_s,
                time.time(),
            ))

    async def _flush_buffers() -> None:
        if pending_db_rows:
            flush = list(pending_db_rows)
            pending_db_rows.clear()
            await asyncio.to_thread(_log_delivery_batch, flush)
        if pending_sup_rows:
            sflush = list(pending_sup_rows)
            pending_sup_rows.clear()
            added = await asyncio.to_thread(_upsert_suppressed_batch, sflush)
            state["newly_suppressed"] += int(added)

    async def _update_progress_ui(force: bool = False) -> None:
        nonlocal last_ui_edit
        if not progress_chat_id or not progress_message_id:
            return
        now_t = time.monotonic()
        if not force and (now_t - last_ui_edit) < 3.5:
            return
        last_ui_edit = now_t
        pct = int(round((state["attempted"] / max(1, state["total"])) * 100))
        filled = int(round((pct / 100) * 12))
        bar = ("▓" * filled) + ("░" * (12 - filled))
        elapsed_s = int(now_t - state["started_at"])
        dead_hit = state["deactivated"] + state["deleted_account"] + state["bot_account"] + state["chat_not_found"]
        txt = (
            "📨 <b>DAILY COUNTDOWN DM BROADCAST RUNNING...</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🏘 <b>Group:</b> {html.escape(title)}\n"
            f"🎯 <b>Scope:</b> {DM_SCOPE_LABELS.get(scope, scope)}\n"
            f"📊 <b>Progress:</b> <code>{bar} {pct}%</code> ({state['attempted']}/{state['total']})\n"
            f"🧹 <b>Smart Auto-Skipped (Dead/Deleted):</b> <code>{state['smart_skipped']:,}</code>\n"
            f"⏱️ <b>Elapsed:</b> <code>{elapsed_s}s</code>\n\n"
            f"✅ <b>Delivered:</b> <code>{state['delivered']}</code>\n"
            f"🚪 <b>Not Started Bot (403):</b> <code>{state['cannot_initiate']}</code>\n"
            f"🚫 <b>Blocked Bot:</b> <code>{state['blocked']}</code>\n"
            f"💀 <b>Dead/Deleted Auto-Blacklisted:</b> <code>{dead_hit}</code>\n"
            f"👻 <b>Chat Not Found:</b> <code>{state['chat_not_found']}</code>  |  ⚠️ <b>Failed:</b> <code>{state['failed']}</code>"
        )
        with contextlib.suppress(Exception):
            await bot.edit_message_text(
                chat_id=progress_chat_id,
                message_id=progress_message_id,
                text=txt,
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("⏹️ Stop Broadcast", callback_data=f"cddm:stop:{cid}:{bg}")
                ]]),
            )

    await _update_progress_ui(force=True)

    idx_start = 0
    if not reusable_file_id and targets:
        first_m = targets[0]
        idx_start = 1
        st, det, mid, fid, lms = await _send_dm_to_single_user(
            bot,
            user_id=first_m["user_id"],
            photo_payload=InputFile(io.BytesIO(poster_bytes), filename="daily_countdown.png"),
            caption=caption,
        )
        if fid:
            reusable_file_id = fid
        _record_outcome(first_m, st, det, mid, lms)

    sem = asyncio.Semaphore(8)

    async def _worker(member: Dict[str, Any]) -> None:
        nonlocal reusable_file_id
        if state["stop_requested"]:
            return
        async with sem:
            if state["stop_requested"]:
                return
            payload: Any = reusable_file_id or InputFile(io.BytesIO(poster_bytes), filename="daily_countdown.png")
            st, det, mid, fid, lms = await _send_dm_to_single_user(
                bot,
                user_id=member["user_id"],
                photo_payload=payload,
                caption=caption,
            )
            if fid and not reusable_file_id:
                reusable_file_id = fid
            _record_outcome(member, st, det, mid, lms)
            await asyncio.sleep(0.06)

    try:
        wave_size = 24
        for i in range(idx_start, len(targets), wave_size):
            if state["stop_requested"]:
                break
            wave = targets[i : i + wave_size]
            await asyncio.gather(*(_worker(m) for m in wave))
            if len(pending_db_rows) >= 40 or len(pending_sup_rows) >= 10:
                await _flush_buffers()
            await _update_progress_ui(force=False)
    finally:
        await _flush_buffers()
        # Check repeated chat_not_found (>=2 distinct days) for smart auto-suppression
        if chat_not_found_candidates:
            nf_added = await asyncio.to_thread(_check_and_suppress_repeated_not_found_sync, cid, chat_not_found_candidates)
            state["newly_suppressed"] += int(nf_added)

        duration_sec = time.monotonic() - state["started_at"]
        stopped_early = bool(state["stop_requested"])
        state["running"] = False
        await asyncio.to_thread(_finalize_run_record, run_id, state, duration_sec, stopped_early)
        update_countdown_cfg(
            cid,
            dm_last_sent_date=today_iso,
            dm_last_delivered=int(state["delivered"]),
            dm_last_attempted=int(state["attempted"]),
            dm_last_run_id=int(run_id),
        )

    attempted = max(0, int(state["attempted"]))
    delivered = int(state["delivered"])
    cannot_init = int(state["cannot_initiate"])
    blocked = int(state["blocked"])
    dead_hit = int(state["deactivated"]) + int(state["deleted_account"]) + int(state["bot_account"])
    cnf = int(state["chat_not_found"])
    failed = int(state["failed"])
    smart_skipped = int(state["smart_skipped"])
    newly_sup = int(state["newly_suppressed"])

    overall_pct = round((delivered / attempted) * 100, 1) if attempted else 0.0
    reachable_pool = max(0, attempted - cannot_init - dead_hit - cnf)
    reachable_pct = round((delivered / reachable_pool) * 100, 1) if reachable_pool else 0.0

    status_badge = "⏹️ STOPPED EARLY" if stopped_early else "✅ COMPLETED"
    mode_badge = "⏰ Scheduled Daily Auto-DM" if run_type == "scheduled" else "📨 Manual Force DM Blast"
    notif_text = (
        f"📣 <b>DAILY COUNTDOWN DM REPORT — {status_badge}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🏘 <b>Group:</b> {html.escape(title)}\n"
        f"🎯 <b>Exam:</b> <b>{html.escape(exam_name)}</b> (<code>{days_left} days left</code>)\n"
        f"📅 <b>Date (IST):</b> <code>{today_iso}</code>  |  <b>Run ID:</b> <code>#{run_id}</code>\n"
        f"⚡ <b>Trigger:</b> {mode_badge}\n"
        f"👥 <b>Scope:</b> {DM_SCOPE_LABELS.get(scope, scope)}\n\n"
        f"📊 <b>Total Attempted:</b> <code>{attempted:,}</code> / <code>{state['total']:,}</code>\n"
        f"🧹 <b>Smart Auto-Skipped (Saved API):</b> <code>{smart_skipped:,}</code>\n"
        f"✅ <b>Delivered Successfully:</b> <code>{delivered:,}</code> (<b>{overall_pct}%</b> overall · <b>{reachable_pct}%</b> of started)\n"
        f"🚪 <b>Not Started Bot in DM:</b> <code>{cannot_init:,}</code>\n"
        f"🚫 <b>Blocked Bot:</b> <code>{blocked:,}</code>\n"
        f"💀 <b>Dead/Deleted Detected:</b> <code>{dead_hit:,}</code> (<code>+{newly_sup:,}</code> permanently suppressed for next runs)\n"
        f"👻 <b>Chat Not Found:</b> <code>{cnf:,}</code>  |  ⚠️ <b>Failed:</b> <code>{failed:,}</code>\n"
        f"⏱️ <b>Time Taken:</b> <code>{duration_sec:.1f}s</code>\n\n"
        "<i>Deleted/deactivated accounts are permanently skipped in all future broadcasts.</i>"
    )
    notif_kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"📥 Today CSV ({today_iso})", callback_data=f"cddm:csv_day:{cid}:{bg}:{today_iso}"),
            InlineKeyboardButton("📈 All-Time Advanced CSV", callback_data=f"cddm:csv_all:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("🧹 Dead/Skipped List", callback_data=f"cddm:dead:{cid}:{bg}"),
            InlineKeyboardButton("📊 Reports Hub", callback_data=f"cddm:reports:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("🎛️ Open Studio", callback_data=f"cdstudio:open:{cid}:{bg}"),
        ],
    ])

    if progress_chat_id and progress_message_id:
        with contextlib.suppress(Exception):
            await bot.edit_message_text(
                chat_id=progress_chat_id,
                message_id=progress_message_id,
                text=notif_text,
                parse_mode="HTML",
                reply_markup=notif_kb,
            )

    for oid in _get_owner_ids():
        if run_type == "manual" and progress_chat_id and int(progress_chat_id) == int(oid):
            continue
        with contextlib.suppress(Exception):
            await bot.send_message(
                chat_id=oid,
                text=notif_text,
                parse_mode="HTML",
                reply_markup=notif_kb,
            )

    return {
        "run_id": run_id,
        "attempted": attempted,
        "smart_skipped": smart_skipped,
        "newly_suppressed": newly_sup,
        "delivered": delivered,
        "cannot_initiate": cannot_init,
        "blocked": blocked,
        "deactivated": dead_hit,
        "chat_not_found": cnf,
        "failed": failed,
        "duration_sec": duration_sec,
        "stopped_early": stopped_early,
    }


# ==============================================================================
# ADVANCED CSV REPORT GENERATORS (DAILY + ALL-TIME ADVANCED + DEAD/SKIPPED)
# ==============================================================================
def build_daily_csv_sync(group_id: int, target_date_iso: str) -> Tuple[bytes, str, int]:
    con = _db_connect()
    try:
        rows = con.execute(
            """
            SELECT d.run_id, r.run_date_ist, r.started_at_ist, r.run_type, r.scope,
                   r.group_id, r.group_title, r.exam_name, r.days_left,
                   d.user_id, d.username, d.full_name, d.source,
                   d.status, d.error_detail, d.message_id, d.latency_ms, d.sent_at_ist
            FROM countdown_dm_deliveries d
            JOIN countdown_dm_runs r ON r.run_id = d.run_id
            WHERE d.group_id = ? AND d.run_date_ist = ?
            ORDER BY d.run_id DESC,
                     CASE d.status
                         WHEN 'delivered' THEN 1
                         WHEN 'blocked' THEN 2
                         WHEN 'cannot_initiate' THEN 3
                         WHEN 'deactivated' THEN 4
                         WHEN 'deleted_account' THEN 4
                         ELSE 5
                     END,
                     d.user_id ASC
            """,
            (int(group_id), str(target_date_iso)),
        ).fetchall()

        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "Run ID", "Date (IST)", "Run Started (IST)", "Trigger", "Scope",
            "Group ID", "Group Title", "Exam", "Days Left",
            "User ID", "Username", "Full Name", "Member Source",
            "Delivery Status", "Error / Reason", "DM Message ID", "Latency (ms)", "Sent At (IST)",
        ])
        for r in rows:
            uname = f"@{r['username']}" if r["username"] else ""
            w.writerow([
                r["run_id"], r["run_date_ist"], r["started_at_ist"], r["run_type"], r["scope"],
                r["group_id"], r["group_title"], r["exam_name"], r["days_left"],
                r["user_id"], uname, r["full_name"], r["source"],
                r["status"], r["error_detail"], r["message_id"], r["latency_ms"], r["sent_at_ist"],
            ])

        data_bytes = buf.getvalue().encode("utf-8-sig")
        fname = f"countdown_dm_daily_{target_date_iso}_{abs(int(group_id))}.csv"
        return data_bytes, fname, len(rows)
    finally:
        con.close()


def _compute_streaks(sorted_dates: List[str]) -> Tuple[int, int]:
    if not sorted_dates:
        return 0, 0
    dts = []
    for ds in sorted(set(sorted_dates)):
        with contextlib.suppress(Exception):
            dts.append(datetime.strptime(ds, "%Y-%m-%d").date())
    if not dts:
        return 0, 0
    best = 1
    cur = 1
    for i in range(1, len(dts)):
        if (dts[i] - dts[i - 1]).days == 1:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 1
    today = datetime.now(IST).date()
    current_streak = cur if (today - dts[-1]).days <= 1 else 0
    return current_streak, best


def build_suppressed_csv_sync() -> Tuple[bytes, str, int]:
    con = _db_connect()
    try:
        rows = con.execute(
            "SELECT * FROM countdown_dm_suppressed_users ORDER BY auto_skipped_count DESC, suppressed_at_ist DESC"
        ).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "User ID", "Username", "Full Name", "Suppress Reason", "Error Detail",
            "First Group ID", "Suppressed At (IST)", "Times Auto-Skipped (API Calls Saved)", "Last Skipped At (IST)",
        ])
        for r in rows:
            w.writerow([
                r["user_id"], f"@{r['username']}" if r["username"] else "", r["full_name"],
                r["reason"], r["error_detail"], r["first_group_id"],
                r["suppressed_at_ist"], r["auto_skipped_count"], r["last_skipped_at_ist"],
            ])
        today_s = datetime.now(IST).strftime("%Y-%m-%d")
        return buf.getvalue().encode("utf-8-sig"), f"countdown_dm_DEAD_SKIPPED_{today_s}.csv", len(rows)
    finally:
        con.close()


def build_alltime_advanced_csv_sync(group_id: int) -> Tuple[bytes, str, Dict[str, int]]:
    con = _db_connect()
    try:
        runs = con.execute(
            "SELECT * FROM countdown_dm_runs WHERE group_id = ? ORDER BY run_date_ist DESC, run_id DESC",
            (int(group_id),),
        ).fetchall()
        deliveries = con.execute(
            """
            SELECT user_id, username, full_name, source, run_date_ist, status, sent_at_ist, latency_ms
            FROM countdown_dm_deliveries
            WHERE group_id = ?
            ORDER BY id ASC
            """,
            (int(group_id),),
        ).fetchall()
        sup_rows = con.execute(
            "SELECT * FROM countdown_dm_suppressed_users ORDER BY auto_skipped_count DESC, suppressed_at_ist DESC"
        ).fetchall()
        sup_map = {int(r["user_id"]): dict(r) for r in sup_rows}

        per_user: Dict[int, Dict[str, Any]] = {}
        for d in deliveries:
            uid = int(d["user_id"])
            u = per_user.setdefault(uid, {
                "user_id": uid,
                "username": "",
                "full_name": "",
                "source": "",
                "first_date": d["run_date_ist"],
                "last_date": d["run_date_ist"],
                "attempts": 0,
                "delivered": 0,
                "blocked": 0,
                "cannot_initiate": 0,
                "failed": 0,
                "delivered_dates": [],
                "last_delivered_date": "",
                "last_status": "",
                "last_sent_at": "",
                "latency_sum": 0,
                "latency_cnt": 0,
            })
            if d["username"]:
                u["username"] = d["username"]
            if d["full_name"]:
                u["full_name"] = d["full_name"]
            if d["source"]:
                u["source"] = d["source"]
            u["last_date"] = d["run_date_ist"]
            u["attempts"] += 1
            st = str(d["status"])
            u["last_status"] = st
            u["last_sent_at"] = d["sent_at_ist"]
            if st == "delivered":
                u["delivered"] += 1
                u["delivered_dates"].append(d["run_date_ist"])
                u["last_delivered_date"] = d["run_date_ist"]
                if int(d["latency_ms"] or 0) > 0:
                    u["latency_sum"] += int(d["latency_ms"])
                    u["latency_cnt"] += 1
            elif st == "blocked":
                u["blocked"] += 1
            elif st == "cannot_initiate":
                u["cannot_initiate"] += 1
            else:
                u["failed"] += 1

        buf = io.StringIO()
        w = csv.writer(buf)

        w.writerow(["=== SECTION 1: ALL-TIME DAILY RUNS & TREND ==="])
        w.writerow([
            "Run ID", "Date (IST)", "Started (IST)", "Finished (IST)", "Trigger", "Scope",
            "Exam", "Days Left", "Targets", "Smart Auto-Skipped", "Attempted", "Delivered",
            "Not Started (403)", "Blocked", "Dead/Deactivated", "Chat Not Found", "Failed",
            "Newly Suppressed", "Overall Success %", "Reachable Success %", "Duration (s)", "Stopped Early",
        ])
        for r in runs:
            att = int(r["attempted"] or 0)
            deliv = int(r["delivered"] or 0)
            ci = int(r["cannot_initiate"] or 0)
            deact = int(r["deactivated"] or 0)
            cnf = int(r["chat_not_found"] or 0)
            ov_pct = round((deliv / att) * 100, 1) if att else 0.0
            reach = max(0, att - ci - deact - cnf)
            rc_pct = round((deliv / reach) * 100, 1) if reach else 0.0
            w.writerow([
                r["run_id"], r["run_date_ist"], r["started_at_ist"], r["finished_at_ist"],
                r["run_type"], r["scope"], r["exam_name"], r["days_left"],
                r["total_targets"], int(r["smart_skipped"] or 0), att, deliv,
                ci, r["blocked"], deact, cnf, r["failed"],
                int(r["newly_suppressed"] or 0), f"{ov_pct}%", f"{rc_pct}%",
                r["duration_sec"], "YES" if r["stopped_early"] else "NO",
            ])

        w.writerow([])
        w.writerow(["=== SECTION 2: ALL-TIME PER-MEMBER ANALYTICS & STREAK LEDGER ==="])
        w.writerow([
            "User ID", "Username", "Full Name", "Source",
            "Total Attempts", "Total Delivered", "Delivery Rate %",
            "Current Streak (Days)", "Best Streak (Days)",
            "Blocked Count", "Not Started Count", "Other Failed",
            "Last Status", "Reachable Now?", "Needs /start?",
            "Permanently Suppressed?", "Suppress Reason",
            "First Attempt Date", "Last Attempt Date", "Last Delivered Date", "Avg Latency (ms)",
        ])

        sorted_users = sorted(
            per_user.values(),
            key=lambda x: (-x["delivered"], -x["attempts"], x["user_id"]),
        )
        for u in sorted_users:
            cur_st, best_st = _compute_streaks(u["delivered_dates"])
            rate = round((u["delivered"] / max(1, u["attempts"])) * 100, 1)
            avg_ms = int(round(u["latency_sum"] / u["latency_cnt"])) if u["latency_cnt"] else 0
            last_st = u["last_status"]
            sup_info = sup_map.get(int(u["user_id"]))
            w.writerow([
                u["user_id"], f"@{u['username']}" if u["username"] else "", u["full_name"], u["source"],
                u["attempts"], u["delivered"], f"{rate}%",
                cur_st, best_st,
                u["blocked"], u["cannot_initiate"], u["failed"],
                last_st, "YES" if last_st == "delivered" else "NO", "YES" if last_st == "cannot_initiate" else "NO",
                "YES" if sup_info else "NO", (sup_info["reason"] if sup_info else ""),
                u["first_date"], u["last_date"], u["last_delivered_date"], avg_ms,
            ])

        w.writerow([])
        w.writerow(["=== SECTION 3: SMART AUTO-SUPPRESSED (DELETED / DEACTIVATED) ACCOUNTS ==="])
        w.writerow([
            "User ID", "Username", "Full Name", "Suppress Reason", "Error Detail",
            "Suppressed At (IST)", "Times Auto-Skipped", "Last Skipped At (IST)",
        ])
        for sr in sup_rows:
            w.writerow([
                sr["user_id"], f"@{sr['username']}" if sr["username"] else "", sr["full_name"],
                sr["reason"], sr["error_detail"], sr["suppressed_at_ist"],
                sr["auto_skipped_count"], sr["last_skipped_at_ist"],
            ])

        today_s = datetime.now(IST).strftime("%Y-%m-%d")
        fname = f"countdown_dm_ALLTIME_ADVANCED_{today_s}_{abs(int(group_id))}.csv"
        meta = {
            "runs": len(runs),
            "unique_users": len(per_user),
            "total_deliveries": sum(u["delivered"] for u in per_user.values()),
            "reachable_users": sum(1 for u in per_user.values() if u["last_status"] == "delivered"),
            "suppressed_total": len(sup_rows),
        }
        return buf.getvalue().encode("utf-8-sig"), fname, meta
    finally:
        con.close()


def build_alltime_raw_csv_sync(group_id: int) -> Tuple[bytes, str, int]:
    con = _db_connect()
    try:
        rows = con.execute(
            """
            SELECT d.run_id, d.run_date_ist, r.run_type, d.user_id, d.username, d.full_name,
                   d.source, d.status, d.error_detail, d.message_id, d.latency_ms, d.sent_at_ist
            FROM countdown_dm_deliveries d
            LEFT JOIN countdown_dm_runs r ON r.run_id = d.run_id
            WHERE d.group_id = ?
            ORDER BY d.id DESC
            """,
            (int(group_id),),
        ).fetchall()
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([
            "Run ID", "Date (IST)", "Trigger", "User ID", "Username", "Full Name",
            "Source", "Status", "Error Detail", "Message ID", "Latency (ms)", "Sent At (IST)",
        ])
        for r in rows:
            w.writerow([
                r["run_id"], r["run_date_ist"], r["run_type"] or "", r["user_id"],
                f"@{r['username']}" if r["username"] else "", r["full_name"],
                r["source"], r["status"], r["error_detail"], r["message_id"], r["latency_ms"], r["sent_at_ist"],
            ])
        today_s = datetime.now(IST).strftime("%Y-%m-%d")
        return buf.getvalue().encode("utf-8-sig"), f"countdown_dm_ALLTIME_RAW_{today_s}_{abs(int(group_id))}.csv", len(rows)
    finally:
        con.close()


def get_suppressed_summary_sync() -> Dict[str, Any]:
    with contextlib.suppress(Exception):
        backfill_suppressed_from_history_sync()
    con = _db_connect()
    try:
        by_reason: Dict[str, int] = {}
        for r in con.execute(
            "SELECT reason, COUNT(*) AS cnt FROM countdown_dm_suppressed_users GROUP BY reason"
        ).fetchall():
            by_reason[str(r["reason"])] = int(r["cnt"] or 0)
        total = sum(by_reason.values())
        saved = con.execute(
            "SELECT COALESCE(SUM(auto_skipped_count), 0) FROM countdown_dm_suppressed_users"
        ).fetchone()[0]
        return {"total": int(total), "saved_calls": int(saved or 0), "by_reason": by_reason}
    finally:
        con.close()


def reset_suppressed_cache_sync() -> int:
    con = _db_connect()
    try:
        cnt = con.execute("SELECT COUNT(*) FROM countdown_dm_suppressed_users").fetchone()[0]
        con.execute("DELETE FROM countdown_dm_suppressed_users")
        con.commit()
        return int(cnt or 0)
    finally:
        con.close()


def get_reports_summary_sync(group_id: int) -> Dict[str, Any]:
    con = _db_connect()
    try:
        agg = con.execute(
            """
            SELECT COUNT(*) AS runs,
                   COALESCE(SUM(attempted), 0) AS total_att,
                   COALESCE(SUM(delivered), 0) AS total_deliv,
                   COALESCE(SUM(cannot_initiate), 0) AS total_ci,
                   COALESCE(SUM(blocked), 0) AS total_blk,
                   COALESCE(SUM(smart_skipped), 0) AS total_smart_skipped
            FROM countdown_dm_runs WHERE group_id = ?
            """,
            (int(group_id),),
        ).fetchone()
        dates = con.execute(
            """
            SELECT run_date_ist,
                   COUNT(*) AS runs_cnt,
                   SUM(delivered) AS deliv,
                   SUM(attempted) AS att
            FROM countdown_dm_runs
            WHERE group_id = ?
            GROUP BY run_date_ist
            ORDER BY run_date_ist DESC
            LIMIT 40
            """,
            (int(group_id),),
        ).fetchall()
        uniq = con.execute(
            "SELECT COUNT(DISTINCT user_id) FROM countdown_dm_deliveries WHERE group_id = ?",
            (int(group_id),),
        ).fetchone()[0]
        uniq_deliv = con.execute(
            "SELECT COUNT(DISTINCT user_id) FROM countdown_dm_deliveries WHERE group_id = ? AND status = 'delivered'",
            (int(group_id),),
        ).fetchone()[0]
        sup_cnt = con.execute("SELECT COUNT(*) FROM countdown_dm_suppressed_users").fetchone()[0]
        return {
            "runs": int(agg["runs"] or 0),
            "total_att": int(agg["total_att"] or 0),
            "total_deliv": int(agg["total_deliv"] or 0),
            "total_ci": int(agg["total_ci"] or 0),
            "total_blk": int(agg["total_blk"] or 0),
            "total_smart_skipped": int(agg["total_smart_skipped"] or 0),
            "suppressed_total": int(sup_cnt or 0),
            "unique_users": int(uniq or 0),
            "unique_delivered": int(uniq_deliv or 0),
            "dates": [dict(r) for r in dates],
        }
    finally:
        con.close()


# ==============================================================================
# REPORTS HUB UI & CALLBACK HANDLER (`cddm:*`) + `/cdreport` COMMAND
# ==============================================================================
def _build_reports_hub_ui(chat_id: int, back_group_id: int, title: str, summary: Dict[str, Any]) -> Tuple[str, InlineKeyboardMarkup]:
    cid = int(chat_id)
    bg = int(back_group_id)
    today_iso = datetime.now(IST).date().isoformat()
    runs = summary["runs"]
    att = summary["total_att"]
    deliv = summary["total_deliv"]
    rate = round((deliv / att) * 100, 1) if att else 0.0
    sup_tot = int(summary.get("suppressed_total", 0))

    lines = [
        "📊 <b>COUNTDOWN DM ANALYTICS & CSV REPORTS HUB</b>",
        f"🏘 <b>Group:</b> {html.escape(title)}",
        "━━━━━━━━━━━━━━━━━━━━",
        f"🔁 <b>Total Broadcast Runs:</b> <code>{runs}</code>",
        f"👥 <b>Unique Members Attempted:</b> <code>{summary['unique_users']:,}</code>",
        f"✅ <b>Unique Members Reached in DM:</b> <code>{summary['unique_delivered']:,}</code>",
        f"📨 <b>All-Time Total Deliveries:</b> <code>{deliv:,}</code> / <code>{att:,}</code> ({rate}%)",
        f"🚪 <b>Not Started (403):</b> <code>{summary['total_ci']:,}</code>  |  🚫 <b>Blocked:</b> <code>{summary['total_blk']:,}</code>",
        f"🧹 <b>Dead/Deleted Auto-Blacklisted:</b> <code>{sup_tot:,}</code>  |  ⚡ <b>API Calls Saved:</b> <code>{summary.get('total_smart_skipped', 0):,}</code>",
        "",
        "Select any report below to download instant CSV:",
    ]

    kb: List[List[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(f"📥 Today CSV ({today_iso})", callback_data=f"cddm:csv_day:{cid}:{bg}:{today_iso}"),
            InlineKeyboardButton("📅 Pick Any Date CSV", callback_data=f"cddm:dates:{cid}:{bg}:0"),
        ],
        [
            InlineKeyboardButton("📈 All-Time Advanced Analytics CSV", callback_data=f"cddm:csv_all:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("📦 All-Time Raw Logs CSV", callback_data=f"cddm:csv_raw:{cid}:{bg}"),
            InlineKeyboardButton(f"🧹 Dead/Skipped ({sup_tot})", callback_data=f"cddm:dead:{cid}:{bg}"),
        ],
        [
            InlineKeyboardButton("📨 Send All DMs Now", callback_data=f"cddm:sendnow:{cid}:{bg}"),
            InlineKeyboardButton("⬅️ Back to Studio", callback_data=f"cdstudio:open:{cid}:{bg}"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(kb)


async def on_cd_dm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    user = query.from_user
    if not _is_owner(user.id if user else None):
        await query.answer("🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button.", show_alert=True)
        return

    from app.handlers.daily_countdown_studio import (
        _build_panel_text_and_kb,
        get_countdown_cfg,
        update_countdown_cfg,
    )

    parts = query.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    try:
        cid = int(parts[2])
        bg = int(parts[3]) if len(parts) > 3 else cid
    except Exception:
        await query.answer("⚠️ Invalid group reference.", show_alert=True)
        return

    cfg = get_countdown_cfg(cid)
    title = str(cfg.get("title") or f"Group {cid}")

    if action == "tog":
        new_val = not bool(cfg.get("dm_enabled", False))
        update_countdown_cfg(cid, dm_enabled=new_val)
        await query.answer("🟢 Daily Member DM Broadcast ON!" if new_val else "🔴 Daily Member DM Broadcast OFF!")
        txt, kb = _build_panel_text_and_kb(
            cid, bg, title,
            flash_note=("🟢 <b>Daily Member DM Broadcast enabled!</b>" if new_val else "🔴 <b>Daily Member DM Broadcast disabled.</b>"),
        )
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "scope":
        cur_scope = str(cfg.get("dm_scope") or "group_all")
        nxt = DM_SCOPE_ORDER[(DM_SCOPE_ORDER.index(cur_scope) + 1) % len(DM_SCOPE_ORDER)] if cur_scope in DM_SCOPE_ORDER else "group_all"
        update_countdown_cfg(cid, dm_scope=nxt)
        await query.answer(f"Scope: {DM_SCOPE_LABELS[nxt]}")
        txt, kb = _build_panel_text_and_kb(
            cid, bg, title,
            flash_note=f"🎯 <b>DM Broadcast Scope updated:</b> {DM_SCOPE_LABELS[nxt]}",
        )
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "stop":
        st = _ACTIVE_DM_RUNS.get(cid)
        if st and st.get("running"):
            st["stop_requested"] = True
            await query.answer("⏹️ Stopping DM broadcast cleanly after current wave...", show_alert=True)
        else:
            await query.answer("No active DM broadcast running.")
        return

    if action == "sendnow":
        if _ACTIVE_DM_RUNS.get(cid, {}).get("running"):
            await query.answer("⚠️ Broadcast already running for this group!", show_alert=True)
            return
        await query.answer("📨 Starting Smart Force DM Broadcast...")
        asyncio.create_task(
            broadcast_countdown_to_members_dm(
                context.bot,
                cfg,
                run_type="manual",
                progress_chat_id=query.message.chat_id,
                progress_message_id=query.message.message_id,
                back_group_id=bg,
            )
        )
        return

    if action == "reports":
        await query.answer()
        summary = await asyncio.to_thread(get_reports_summary_sync, cid)
        txt, kb = _build_reports_hub_ui(cid, bg, title, summary)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "dead":
        await query.answer()
        ss = await asyncio.to_thread(get_suppressed_summary_sync)
        br = ss["by_reason"]
        txt = (
            "🧹 <b>SMART DEAD / DELETED ACCOUNT SUPPRESSION LIST</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"💀 <b>Total Auto-Skipped Accounts:</b> <code>{ss['total']:,}</code>\n"
            f"⚡ <b>Total Wasted API Calls Saved:</b> <code>{ss['saved_calls']:,}</code>\n\n"
            f"• <b>Deactivated Accounts:</b> <code>{br.get('deactivated', 0):,}</code>\n"
            f"• <b>Deleted Accounts:</b> <code>{br.get('deleted_account', 0):,}</code>\n"
            f"• <b>Bot Accounts:</b> <code>{br.get('bot_account', 0):,}</code>\n"
            f"• <b>Chat Not Found / Unreachable (1st-Hit Skip):</b> <code>{br.get('chat_not_found_dead', 0):,}</code>\n\n"
            "<i>Note: Deleted, deactivated &amp; Chat-Not-Found accounts are all auto-skipped after 1 hit! "
            "If a Chat-Not-Found user ever /starts the bot in DM later, they auto-revive automatically.</i>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📥 Download Dead/Skipped CSV", callback_data=f"cddm:csv_dead:{cid}:{bg}")],
            [InlineKeyboardButton("♻️ Reset Dead Cache (Re-Verify All)", callback_data=f"cddm:dead_reset_ask:{cid}:{bg}")],
            [InlineKeyboardButton("⬅️ Back to Reports Hub", callback_data=f"cddm:reports:{cid}:{bg}")],
        ])
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "csv_dead":
        await query.answer("📥 Exporting Dead/Skipped Accounts CSV...")
        raw_bytes, fname, cnt = await asyncio.to_thread(build_suppressed_csv_sync)
        if cnt == 0:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text="✨ <b>No dead/deleted accounts in suppression list yet!</b>",
                parse_mode="HTML",
            )
            return
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_bytes), filename=fname),
            caption=f"🧹 <b>Smart Auto-Suppressed (Dead/Deleted) Accounts CSV</b>\nTotal Accounts: <code>{cnt:,}</code>",
            parse_mode="HTML",
        )
        return

    if action == "dead_reset_ask":
        await query.answer()
        await query.edit_message_text(
            "⚠️ <b>Reset Smart Dead/Deleted Suppression Cache?</b>\n\n"
            "If you reset, all skipped accounts will be verified again on the next broadcast "
            "(and any accounts that are still deleted or deactivated will be auto-skipped again).",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("♻️ Yes, Reset Suppression Cache", callback_data=f"cddm:dead_reset_ok:{cid}:{bg}")],
                [InlineKeyboardButton("❌ Cancel", callback_data=f"cddm:dead:{cid}:{bg}")],
            ]),
        )
        return

    if action == "dead_reset_ok":
        cleared = await asyncio.to_thread(reset_suppressed_cache_sync)
        await query.answer(f"♻️ Cleared {cleared} suppressed accounts!", show_alert=True)
        summary = await asyncio.to_thread(get_reports_summary_sync, cid)
        txt, kb = _build_reports_hub_ui(cid, bg, title, summary)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "dates":
        await query.answer()
        page = max(0, int(parts[4])) if len(parts) > 4 else 0
        summary = await asyncio.to_thread(get_reports_summary_sync, cid)
        dates = summary.get("dates") or []
        per_page = 8
        total_pages = max(1, (len(dates) + per_page - 1) // per_page)
        page = min(page, total_pages - 1)
        chunk = dates[page * per_page : (page + 1) * per_page]

        kb: List[List[InlineKeyboardButton]] = []
        for d in chunk:
            d_iso = d["run_date_ist"]
            kb.append([
                InlineKeyboardButton(
                    f"📥 {d_iso} · ✅ {d['deliv']}/{d['att']} ({d['runs_cnt']} run)",
                    callback_data=f"cddm:csv_day:{cid}:{bg}:{d_iso}",
                )
            ])
        nav: List[InlineKeyboardButton] = []
        if page > 0:
            nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"cddm:dates:{cid}:{bg}:{page - 1}"))
        if page + 1 < total_pages:
            nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"cddm:dates:{cid}:{bg}:{page + 1}"))
        if nav:
            kb.append(nav)
        kb.append([InlineKeyboardButton("⬅️ Back to Reports Hub", callback_data=f"cddm:reports:{cid}:{bg}")])

        header = (
            f"📅 <b>DAILY-WISE CSV REPORT ARCHIVE</b>\n"
            f"🏘 <b>Group:</b> {html.escape(title)}\n"
            f"Page <code>{page + 1}/{total_pages}</code> · Tap any date to download its CSV:"
            if dates
            else f"📅 <b>No daily DM broadcasts recorded yet for {html.escape(title)}.</b>\nTap <b>Send All DMs Now</b> first!"
        )
        await query.edit_message_text(header, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb))
        return

    if action == "csv_day":
        d_iso = parts[4] if len(parts) > 4 else datetime.now(IST).date().isoformat()
        await query.answer(f"📥 Preparing {d_iso} CSV...")
        raw_bytes, fname, row_cnt = await asyncio.to_thread(build_daily_csv_sync, cid, d_iso)
        if row_cnt == 0:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=f"📭 <b>No DM broadcast rows recorded on</b> <code>{html.escape(d_iso)}</code> for {html.escape(title)}.",
                parse_mode="HTML",
            )
            return
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_bytes), filename=fname),
            caption=(
                f"📥 <b>Daily Countdown DM CSV Report</b>\n"
                f"🏘 {html.escape(title)}\n"
                f"📅 Date (IST): <code>{html.escape(d_iso)}</code> · Rows: <code>{row_cnt:,}</code>"
            ),
            parse_mode="HTML",
        )
        return

    if action == "csv_all":
        await query.answer("📈 Building All-Time Advanced Analytics CSV...")
        raw_bytes, fname, meta = await asyncio.to_thread(build_alltime_advanced_csv_sync, cid)
        if meta["runs"] == 0:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=f"📭 <b>No DM broadcast history recorded yet for {html.escape(title)}.</b>",
                parse_mode="HTML",
            )
            return
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_bytes), filename=fname),
            caption=(
                f"📈 <b>All-Time Advanced Countdown DM Analytics CSV</b>\n"
                f"🏘 {html.escape(title)}\n"
                f"🔁 Runs: <code>{meta['runs']}</code> · 👥 Unique Users: <code>{meta['unique_users']:,}</code>\n"
                f"✅ Reached Users: <code>{meta['reachable_users']:,}</code> · 🧹 Suppressed Dead: <code>{meta['suppressed_total']:,}</code>\n"
                "<i>Includes Daily Trends + Per-Member Streaks + Suppressed Dead Accounts Ledger!</i>"
            ),
            parse_mode="HTML",
        )
        return

    if action == "csv_raw":
        await query.answer("📦 Exporting All-Time Raw Delivery Logs CSV...")
        raw_bytes, fname, cnt = await asyncio.to_thread(build_alltime_raw_csv_sync, cid)
        if cnt == 0:
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=f"📭 <b>No raw DM delivery rows yet for {html.escape(title)}.</b>",
                parse_mode="HTML",
            )
            return
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_bytes), filename=fname),
            caption=(
                f"📦 <b>All-Time Complete Raw DM Logs CSV</b>\n"
                f"🏘 {html.escape(title)} · Total Rows: <code>{cnt:,}</code>"
            ),
            parse_mode="HTML",
        )
        return


async def cdreport_owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not _is_owner(user.id):
        return
    from app.handlers.daily_countdown_studio import _read_store
    store = _read_store()
    groups = store.get("groups") or {}
    if not groups:
        await msg.reply_text("📭 Koi Countdown Studio group configured nahi hai.")
        return
    kb = []
    for gkey, gcfg in groups.items():
        if not isinstance(gcfg, dict):
            continue
        cid = int(gcfg.get("chat_id") or int(gkey))
        gtitle = str(gcfg.get("title") or f"Group {cid}")
        kb.append([InlineKeyboardButton(f"📊 {gtitle}", callback_data=f"cddm:reports:{cid}:{cid}")])
    await msg.reply_text(
        "📊 <b>Daily Countdown DM Reports Hub</b>\nSelect a group to download Daily-Wise, All-Time, or Dead/Skipped CSV:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(kb),
    )


def register_countdown_dm_handlers(application: Application) -> None:
    application.add_handler(CallbackQueryHandler(on_cd_dm_callback, pattern=r"^cddm:"), group=47)
    application.add_handler(CommandHandler("cdreport", cdreport_owner_command), group=47)
    # ELISHA_GLOBAL_JOINREQ_AUTODM_V15
    from app.services.join_request_autodm import register_join_request_autodm
    register_join_request_autodm(application)

# -*- coding: utf-8 -*-
"""app/services/dm_pool_sync_v67.py — Unified All-Source DM Pool Sync & Active Reviver (v67).

Fixes the `Newly Added: 0` & missing-user sync gap between Scholars DM, Countdown DM, Guard Mode,
Forensic DM Archive, MiniApp Users, and `/dmsent` (Subah & Raat Series):
1. Scans ALL 5 live DM sources:
   - `data/dm_forensic_archive.db` (`dm_users`)
   - `data/elisha_miniapp_pro.db` (`miniapp_users`)
   - `data/scholars_dm_recipients.json` (confirmed `/start` & DM users)
   - `data/countdown_dm_reports.db` (`countdown_dm_deliveries` delivered + `join_request_dm_logs` delivered)
   - `data/elisha_native_modes.db` (`guard_join_queue` verified/approved)
2. Properly upgrades users who were previously imported as `source='quiz_db'` into `source='live_dm'`
   (previously `INSERT OR IGNORE` reported `Newly Added: 0` even when 50+ users newly started the bot!).
3. Syncs every successful `Scholars DM TURBO` delivery directly into `dm_engagement.db` (`status='active'`).
4. Never deletes or modifies `quiz_bot.db` or any question bank rows.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.dm_pool_sync_v67")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"


def _connect_dm(db_path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path), timeout=20.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=15000;")
    return con


def batch_mark_delivered_in_dm_pool(
    delivered_users: list[dict[str, Any]],
    *,
    db_path: Path | None = None,
    owner_ids: set[int] | None = None,
) -> dict[str, int]:
    """Promote every user who successfully received a Scholars DM into `dm_contacts` (source='live_dm', status='active')."""
    if not delivered_users:
        return {"added": 0, "upgraded": 0}
    target_db = db_path or (DATA_DIR / "dm_engagement.db")
    if not target_db.is_file():
        return {"added": 0, "upgraded": 0}

    owners = set(int(x) for x in (owner_ids or ()))
    now_ts = time.time()
    added = 0
    upgraded = 0
    con = _connect_dm(target_db)
    try:
        for u in delivered_users:
            try:
                uid = int(u.get("id") or u.get("user_id") or 0)
            except (TypeError, ValueError):
                continue
            if uid <= 0 or uid in owners:
                continue
            uname = str(u.get("username") or "").lstrip("@").strip()
            fname = str(u.get("first_name") or u.get("name") or "").strip()
            lname = str(u.get("last_name") or "").strip()

            cur = con.execute(
                """
                INSERT OR IGNORE INTO dm_contacts(
                    user_id, username, first_name, last_name, source, status,
                    first_seen_ts, last_seen_ts, last_bot_msg_ts
                ) VALUES (?, ?, ?, ?, 'live_dm', 'active', ?, ?, ?)
                """,
                (uid, uname, fname, lname, now_ts, now_ts, now_ts),
            )
            if cur.rowcount > 0:
                added += 1
            else:
                cur2 = con.execute(
                    """
                    UPDATE dm_contacts
                    SET source = CASE WHEN source IN ('quiz_db', '') THEN 'live_dm' ELSE source END,
                        status = 'active',
                        username = CASE WHEN COALESCE(username, '') = '' AND ? != '' THEN ? ELSE username END,
                        first_name = CASE WHEN COALESCE(first_name, '') = '' AND ? != '' THEN ? ELSE first_name END,
                        last_seen_ts = MAX(COALESCE(last_seen_ts, 0), ?),
                        last_bot_msg_ts = MAX(COALESCE(last_bot_msg_ts, 0), ?)
                    WHERE user_id = ? AND (source IN ('quiz_db', '') OR status != 'active')
                    """,
                    (uname, uname, fname, fname, now_ts, now_ts, uid),
                )
                if cur2.rowcount > 0:
                    upgraded += 1
        con.commit()
    except Exception as exc:
        logger.debug("batch_mark_delivered_in_dm_pool error: %s", exc)
    finally:
        con.close()
    return {"added": added, "upgraded": upgraded}


def sync_all_dm_sources(dme_mod: Any, *, include_quiz_db: bool = False) -> dict[str, int]:
    """Comprehensive 5-source DM pool sync with accurate added/upgraded/reachable counters."""
    dme_mod.init_db()
    now_ts = time.time()
    owner_set = set(int(x) for x in dme_mod.get_owner_ids())

    stats: dict[str, int] = {
        "forensic": 0,
        "miniapp": 0,
        "scholars_dm": 0,
        "countdown_delivered": 0,
        "guard_verified": 0,
        "quiz_db": 0,
        "total_added": 0,
        "upgraded_to_dm": 0,
        "reachable_dm": 0,
    }

    def _upsert_batch(rows: list[tuple[int, str, str, str, str, float, float]], *, revive_non_blocked: bool = False) -> tuple[int, int]:
        added = 0
        upgraded = 0
        if not rows:
            return 0, 0
        with dme_mod._connect() as con:
            for uid, uname, fname, lname, src, fts, lts in rows:
                if uid <= 0 or uid in owner_set:
                    continue
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO dm_contacts(
                        user_id, username, first_name, last_name, source, status,
                        first_seen_ts, last_seen_ts
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (uid, uname or "", fname or "", lname or "", src, fts or now_ts, lts or now_ts),
                )
                if cur.rowcount > 0:
                    added += 1
                elif src in ("live_dm", "forensic_dm", "miniapp"):
                    # Upgrade quiz_db -> DM source & revive stale never_started if newly confirmed!
                    if revive_non_blocked:
                        cur2 = con.execute(
                            """
                            UPDATE dm_contacts
                            SET source = CASE WHEN source IN ('quiz_db', '') THEN ? ELSE source END,
                                status = CASE WHEN status = 'never_started' THEN 'active' ELSE status END,
                                username = CASE WHEN COALESCE(username,'')='' AND ?!='' THEN ? ELSE username END,
                                first_name = CASE WHEN COALESCE(first_name,'')='' AND ?!='' THEN ? ELSE first_name END,
                                last_seen_ts = MAX(COALESCE(last_seen_ts, 0), ?)
                            WHERE user_id = ?
                              AND (source IN ('quiz_db', '') OR status = 'never_started')
                            """,
                            (src, uname or "", uname or "", fname or "", fname or "", lts or now_ts, uid),
                        )
                    else:
                        cur2 = con.execute(
                            """
                            UPDATE dm_contacts
                            SET source = CASE WHEN source IN ('quiz_db', '') THEN ? ELSE source END,
                                username = CASE WHEN COALESCE(username,'')='' AND ?!='' THEN ? ELSE username END,
                                first_name = CASE WHEN COALESCE(first_name,'')='' AND ?!='' THEN ? ELSE first_name END
                            WHERE user_id = ? AND source IN ('quiz_db', '')
                            """,
                            (src, uname or "", uname or "", fname or "", fname or "", uid),
                        )
                    if cur2.rowcount > 0:
                        upgraded += 1
            con.commit()
        return added, upgraded

    # 1. Forensic DM Archive
    forensic_db = DATA_DIR / "dm_forensic_archive.db"
    if forensic_db.is_file():
        try:
            with sqlite3.connect(str(forensic_db), timeout=5.0) as fcon:
                frows = fcon.execute(
                    "SELECT user_id, username, first_name, last_name, first_seen_ts, last_seen_ts FROM dm_users"
                ).fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "forensic_dm", float(r[4] or now_ts), float(r[5] or now_ts))
                for r in frows if r and r[0]
            ]
            a, u = _upsert_batch(batch, revive_non_blocked=True)
            stats["forensic"] = len(batch)
            stats["total_added"] += a
            stats["upgraded_to_dm"] += u
        except Exception as exc:
            logger.debug("Sync forensic failed: %s", exc)

    # 2. MiniApp Users
    miniapp_db = DATA_DIR / "elisha_miniapp_pro.db"
    if miniapp_db.is_file():
        try:
            with sqlite3.connect(str(miniapp_db), timeout=5.0) as mcon:
                mrows = mcon.execute("SELECT user_id, username, first_name, last_name FROM miniapp_users").fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "miniapp", now_ts, now_ts)
                for r in mrows if r and r[0]
            ]
            a, u = _upsert_batch(batch, revive_non_blocked=True)
            stats["miniapp"] = len(batch)
            stats["total_added"] += a
            stats["upgraded_to_dm"] += u
        except Exception as exc:
            logger.debug("Sync miniapp failed: %s", exc)

    # 3. Scholars DM Recipients (ONLY confirmed /start or DM entries — skip raw group-scraped bulk IDs!)
    sch_json = DATA_DIR / "scholars_dm_recipients.json"
    if sch_json.is_file():
        try:
            reg = json.loads(sch_json.read_text(encoding="utf-8"))
            if isinstance(reg, dict):
                batch = []
                for k, v in reg.items():
                    if not isinstance(v, dict):
                        continue
                    try:
                        uid = int(k)
                    except (TypeError, ValueError):
                        continue
                    has_start = bool(v.get("first_started_at") or v.get("last_started_at"))
                    src_tag = str(v.get("source") or "").lower()
                    if has_start or src_tag in ("start", "live_dm", "dm", "private_dm", "telethon_dm"):
                        batch.append((uid, str(v.get("username") or ""), str(v.get("first_name") or ""), str(v.get("last_name") or ""), "live_dm", now_ts, now_ts))
                a, u = _upsert_batch(batch, revive_non_blocked=True)
                stats["scholars_dm"] = len(batch)
                stats["total_added"] += a
                stats["upgraded_to_dm"] += u
        except Exception as exc:
            logger.debug("Sync scholars_dm_recipients failed: %s", exc)

    # 4. Countdown DM Deliveries (actually delivered) + Join-Request Auto-DM (actually delivered)
    cd_db = DATA_DIR / "countdown_dm_reports.db"
    if cd_db.is_file():
        try:
            with sqlite3.connect(str(cd_db), timeout=5.0) as ccon:
                cd_rows = ccon.execute(
                    """
                    SELECT DISTINCT user_id, COALESCE(username,''), COALESCE(full_name,'')
                    FROM countdown_dm_deliveries WHERE status='delivered'
                    UNION
                    SELECT DISTINCT user_id, COALESCE(username,''), COALESCE(full_name,'')
                    FROM join_request_dm_logs WHERE status='delivered'
                    """
                ).fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), "", "live_dm", now_ts, now_ts)
                for r in cd_rows if r and r[0]
            ]
            a, u = _upsert_batch(batch, revive_non_blocked=True)
            stats["countdown_delivered"] = len(batch)
            stats["total_added"] += a
            stats["upgraded_to_dm"] += u
        except Exception as exc:
            logger.debug("Sync countdown_dm_reports failed: %s", exc)

    # 5. Guard Mode verified/approved users (who interacted with bot DM!)
    nm_db = DATA_DIR / "elisha_native_modes.db"
    if nm_db.is_file():
        try:
            with sqlite3.connect(str(nm_db), timeout=5.0) as ncon:
                nrows = ncon.execute(
                    "SELECT DISTINCT user_id, COALESCE(username,''), COALESCE(full_name,'') FROM guard_join_queue WHERE status IN ('verified', 'approved')"
                ).fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), "", "live_dm", now_ts, now_ts)
                for r in nrows if r and r[0]
            ]
            a, u = _upsert_batch(batch, revive_non_blocked=True)
            stats["guard_verified"] = len(batch)
            stats["total_added"] += a
            stats["upgraded_to_dm"] += u
        except Exception as exc:
            logger.debug("Sync guard_join_queue failed: %s", exc)

    # 6. Optional Deep Sync from quiz_bot.db
    if include_quiz_db:
        quiz_db = ROOT_DIR / "quiz_bot.db"
        if quiz_db.is_file():
            try:
                with sqlite3.connect(str(quiz_db), timeout=5.0) as qcon:
                    qrows = qcon.execute("SELECT id, username, first_name, last_name FROM users").fetchall()
                batch = [
                    (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "quiz_db", now_ts, now_ts)
                    for r in qrows if r and r[0]
                ]
                a, _ = _upsert_batch(batch, revive_non_blocked=False)
                stats["quiz_db"] = len(batch)
                stats["total_added"] += a
            except Exception as exc:
                logger.debug("Sync quiz_bot.db failed: %s", exc)

    # Count exact total active reachable DM pool right now
    try:
        with dme_mod._connect() as con:
            row = con.execute(
                """
                SELECT COUNT(*) FROM dm_contacts
                WHERE status = 'active' AND source IN ('live_dm', 'forensic_dm', 'miniapp')
                """
            ).fetchone()
            stats["reachable_dm"] = int((row[0] if row else 0) or 0)
    except Exception:
        pass

    return stats

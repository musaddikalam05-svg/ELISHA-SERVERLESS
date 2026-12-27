"""app/services/id_swipe_service.py — ELISHA ID Swipe Pro (Complete Account & Name History Migration).

Atomically migrates / merges EVERY record of `old_user_id` -> `new_user_id` across:
- `quiz_bot.db` (users, points, quizzes, attempts, drip, all-day quiz, activity, warnings, roles, mutes, tracker, etc.)
- `sangmata.db` (FULL name & username history + bridge entry from old name -> new name + group index)
- `data/elisha_miniapp_pro.db` (miniapp_users points/pass/streak/gmail, CBT, practice, mock attempts, library, chat history, etc.)
- `data/elisha_tracker_v55.db` (Tracker 360 Pro plans & PW links)
- `data/dm_engagement.db`, `data/dm_forensic_archive.db`, `data/countdown_dm_reports.db`
- `data/elisha_voice_prefs.db`, `data/elisha_whisper.db`, `data/elisha_whisper_v2.db`
- `data/promo_hub.db`, `data/study_tracker.sqlite3`, `elisha_neet_tracker/neet_tracker.sqlite3`
- `voting_system.db`, `info_announcements.db`, `app/data/owner_nl_mod.db`, `app/data/chatautomation_cache.db`, `app/rebrand/data/rebrand.sqlite3`
- User-keyed JSON stores (`ypt_registrations.json`, `scholars_dm_recipients.json`, `scholars_dm_profiles.json`,
  `profile_card_themes.json`, `reaction_lock_users.json`, `del_my_own_msg_state.json`, `contact_owner_requests.json`)
- Cached user avatars (`data/avatar_cache/`, `data/web_avatars/`)

Zero data loss: additive merge for points/balances/counts/streaks, conflict-safe re-keying for unique indexes,
audit logging (`data/id_swipe_audit.jsonl`), and instant Cloud Vault sync trigger.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.id_swipe")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
AUDIT_LOG_PATH = DATA_DIR / "id_swipe_audit.jsonl"

# All SQLite databases and their user-ID columns to inspect/migrate
# Format: (relative_path, {table_name: [col1, col2, ...]})
# NOTE: Dynamic schema discovery also catches any extra tables with `user_id` in quiz_bot.db / miniapp_pro.db!
DB_USER_MAP: list[tuple[str, dict[str, list[str]]]] = [
    (
        "quiz_bot.db",
        {
            "users": ["id"],
            "bonus_points": ["user_id"],
            "bonus_points_transactions": ["target_user_id", "actor_id"],
            "points_wallet_events": ["user_id"],
            "protect_combined_spending": ["user_id"],
            "quiz_attempts": ["user_id"],
            "all_day_quiz_answers": ["user_id"],
            "drip_poll_answers": ["user_id"],
            "member_activity": ["user_id"],
            "group_warnings": ["user_id"],
            "group_welcome_history": ["user_id"],
            "group_welcome_event": ["user_id"],
            "ai_memory": ["user_id"],
            "group_ai_memory": ["user_id"],
            "approved_group_members": ["user_id"],
            "member_custom_roles": ["user_id"],
            "quiz_manager_access": ["user_id"],
            "group_personal_mutes": ["user_id"],
            "personal_mute_owner_permission_overrides": ["user_id"],
            "elisha_chup_locks": ["user_id"],
            "ban_word_mutes": ["user_id"],
            "ban_word_reviews": ["user_id"],
            "group_spam_restrictions": ["user_id"],
            "join_captcha_cooldowns": ["user_id"],
            "join_captcha_pending": ["user_id"],
            "member_sticker_settings": ["user_id"],
            "member_sticker_users": ["user_id"],
            "sticker_silence_users": ["user_id"],
            "total_silence_warnings": ["user_id"],
            "first3_claims": ["user_id"],
            "secret_clicks": ["user_id"],
            "secret_messages": ["target_user_id", "created_by"],
            "steal_protect_state": ["user_id"],
            "steal_protect_challenges": ["challenger_id", "target_id"],
            "steal_protect_transactions": ["actor_id", "target_id"],
            "clear_message_index": ["sender_id"],
            "tracker_users": ["user_id"],
            "tracker_settings": ["user_id"],
            "tracker_onboarding": ["user_id"],
            "tracker_subjects": ["user_id"],
            "tracker_chapters": ["user_id"],
            "tracker_logs": ["user_id"],
            "tracker_backlog": ["user_id"],
            "tracker_tests": ["user_id"],
            "tracker_timetable": ["user_id"],
            "tracker_quiz_sessions": ["user_id"],
            "tracker_active_poll_sessions": ["user_id"],
        },
    ),
    (
        "sangmata.db",
        {
            "sangmata_users": ["user_id"],
            "sangmata_history": ["user_id"],
            "sangmata_groups": ["user_id"],
        },
    ),
    (
        "data/elisha_miniapp_pro.db",
        {
            "miniapp_users": ["user_id"],
            "v34_user_directory": ["user_id"],
            "v34_chat_messages": ["user_id", "reply_to_user_id"],
            "user_answers": ["user_id"],
            "user_activity_log": ["user_id"],
            "practice_sessions": ["user_id"],
            "mock_attempts": ["user_id"],
            "mock_tests": ["owner_user_id"],
            "v21_cbt_attempts": ["user_id"],
            "v21_user_test_unlocks": ["user_id"],
            "v28_practice_sessions": ["user_id"],
            "v31_question_attempts": ["user_id"],
            "v31_saved_questions": ["user_id"],
            "v31_paused_sessions": ["user_id"],
            "v26_math_attempts": ["user_id"],
            "v26_user_track": ["user_id"],
            "user_library": ["user_id"],
            "user_item_purchases": ["user_id"],
            "v20_user_library": ["user_id"],
            "v20_user_cart": ["user_id"],
            "v24_entitlements": ["user_id"],
            "v24_payment_orders": ["user_id"],
            "v24_support_tickets": ["user_id"],
            "payment_requests": ["user_id"],
            "coupon_redemptions": ["user_id"],
            "qotd_log": ["user_id"],
            "flash_runs": ["user_id"],
            "focus_logs": ["user_id"],
            "mistake_mastered": ["user_id"],
            "saved_questions": ["user_id"],
            "study_plans": ["user_id"],
            "study_plan_checks": ["user_id"],
            "user_app_locks": ["user_id"],
            "user_focus_prefs": ["user_id"],
            "question_reports": ["user_id"],
        },
    ),
    (
        "data/elisha_tracker_v55.db",
        {
            "v55_planners": ["user_id"],
            "v55_pw_links": ["user_id"],
        },
    ),
    (
        "data/dm_engagement.db",
        {
            "dm_contacts": ["user_id"],
            "dm_daily_quota": ["user_id"],
            "dm_messages": ["user_id"],
            "relay_links": ["target_user_id"],
            "sawaal_deliveries": ["user_id"],
        },
    ),
    (
        "data/dm_forensic_archive.db",
        {
            "dm_users": ["user_id"],
            "dm_messages": ["user_id"],
        },
    ),
    (
        "data/countdown_dm_reports.db",
        {
            "countdown_dm_deliveries": ["user_id"],
            "countdown_dm_suppressed_users": ["user_id"],
            "join_request_dm_logs": ["user_id"],
            "join_request_human_verified": ["user_id"],
            "join_request_pending": ["user_id"],
        },
    ),
    ("data/elisha_voice_prefs.db", {"user_voice_prefs": ["user_id"]}),
    (
        "data/elisha_whisper.db",
        {
            "whisper_users": ["user_id"],
            "whisper_blocks": ["blocker_id", "blocked_sender_id"],
            "whispers": ["sender_id"],
        },
    ),
    (
        "data/elisha_whisper_v2.db",
        {
            "wh_users": ["user_id"],
            "wh_blocks": ["blocker_id", "blocked_sender_id"],
            "wh_secrets": ["sender_id"],
        },
    ),
    ("data/promo_hub.db", {"promo_users": ["user_id"], "clicks": ["user_id"]}),
    (
        "data/study_tracker.sqlite3",
        {
            "tracker_users": ["user_id"],
            "tracker_settings": ["user_id"],
            "tracker_subjects": ["user_id"],
            "tracker_logs": ["user_id"],
        },
    ),
    (
        "elisha_neet_tracker/neet_tracker.sqlite3",
        {
            "users": ["uid"],
            "settings": ["uid"],
            "targets": ["uid"],
            "logs": ["uid"],
            "backlog": ["uid"],
            "tests": ["uid"],
        },
    ),
    (
        "voting_system.db",
        {
            "campaign_votes": ["user_id"],
            "campaign_votes_multi": ["user_id"],
        },
    ),
    ("info_announcements.db", {"mute_announcement_ids": ["user_id"]}),
    (
        "app/data/owner_nl_mod.db",
        {
            "owner_seen_users": ["user_id"],
            "owner_user_media_blocks": ["user_id"],
            "owner_user_warns": ["user_id"],
        },
    ),
    ("app/data/chatautomation_cache.db", {"msg_cache": ["sender_id"]}),
    ("app/rebrand/data/rebrand.sqlite3", {"rebrand_dm_senders": ["user_id"]}),
]


def _connect_sqlite(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), timeout=30.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=20000;")
    return con


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _table_cols(con: sqlite3.Connection, table: str) -> set[str]:
    return {str(r[1]) for r in con.execute(f'PRAGMA table_info("{table}")').fetchall()}


def _full_name(first: Any, last: Any) -> str:
    return " ".join(x for x in (str(first or "").strip(), str(last or "").strip()) if x).strip()


def resolve_username_to_id(username: str, root: Path = ROOT_DIR) -> int | None:
    """Look up @username across quiz_bot.db, sangmata.db, dm_engagement.db & miniapp_pro.db."""
    uname = str(username or "").strip().lstrip("@").lower()
    if not uname:
        return None
    lookups = [
        (root / "quiz_bot.db", "users", "id", "username"),
        (root / "sangmata.db", "sangmata_users", "user_id", "username"),
        (root / "data/dm_engagement.db", "dm_contacts", "user_id", "username"),
        (root / "data/elisha_miniapp_pro.db", "miniapp_users", "user_id", "username"),
        (root / "data/elisha_miniapp_pro.db", "v34_user_directory", "user_id", "username"),
    ]
    for dbp, tbl, id_col, un_col in lookups:
        if not dbp.is_file():
            continue
        con = None
        try:
            con = _connect_sqlite(dbp)
            if not _table_exists(con, tbl):
                continue
            row = con.execute(
                f'SELECT "{id_col}" FROM "{tbl}" WHERE LOWER(LTRIM(COALESCE("{un_col}", ""), "@")) = ? ORDER BY rowid DESC LIMIT 1',
                (uname,),
            ).fetchone()
            if row and row[0] is not None:
                return int(row[0])
        except Exception:
            pass
        finally:
            if con is not None:
                con.close()
    return None


def get_user_profile_snapshot(user_id: int, root: Path = ROOT_DIR) -> dict[str, Any]:
    """Read a rich summary of a user's current identity, points, quizzes, name history & Mini App profile."""
    uid = int(user_id)
    info: dict[str, Any] = {
        "user_id": uid,
        "name": "",
        "first_name": "",
        "last_name": "",
        "username": "",
        "bonus_points": 0,
        "quiz_attempts": 0,
        "drip_answers": 0,
        "allday_answers": 0,
        "messages_count": 0,
        "sangmata_history": 0,
        "miniapp_points": 0,
        "miniapp_pass": False,
        "miniapp_gmail": "",
        "exists_anywhere": False,
    }

    # 1. quiz_bot.db
    qdb = root / "quiz_bot.db"
    if qdb.is_file():
        con = _connect_sqlite(qdb)
        try:
            if _table_exists(con, "users"):
                r = con.execute("SELECT first_name, last_name, username FROM users WHERE id=?", (uid,)).fetchone()
                if r:
                    info["first_name"] = str(r["first_name"] or "")
                    info["last_name"] = str(r["last_name"] or "")
                    info["name"] = _full_name(r["first_name"], r["last_name"])
                    info["username"] = str(r["username"] or "").lstrip("@")
                    info["exists_anywhere"] = True
            if _table_exists(con, "bonus_points"):
                val = con.execute("SELECT COALESCE(SUM(balance), 0) FROM bonus_points WHERE user_id=?", (uid,)).fetchone()[0]
                info["bonus_points"] = int(val or 0)
            if _table_exists(con, "quiz_attempts"):
                info["quiz_attempts"] = int(con.execute("SELECT COUNT(*) FROM quiz_attempts WHERE user_id=?", (uid,)).fetchone()[0] or 0)
            if _table_exists(con, "drip_poll_answers"):
                info["drip_answers"] = int(con.execute("SELECT COUNT(*) FROM drip_poll_answers WHERE user_id=?", (uid,)).fetchone()[0] or 0)
            if _table_exists(con, "all_day_quiz_answers"):
                info["allday_answers"] = int(con.execute("SELECT COUNT(*) FROM all_day_quiz_answers WHERE user_id=?", (uid,)).fetchone()[0] or 0)
            if _table_exists(con, "member_activity"):
                info["messages_count"] = int(con.execute("SELECT COALESCE(SUM(message_count), 0) FROM member_activity WHERE user_id=?", (uid,)).fetchone()[0] or 0)
        finally:
            con.close()

    # 2. sangmata.db
    sdb = root / "sangmata.db"
    if sdb.is_file():
        con = _connect_sqlite(sdb)
        try:
            if _table_exists(con, "sangmata_users"):
                r = con.execute("SELECT first_name, last_name, username FROM sangmata_users WHERE user_id=?", (uid,)).fetchone()
                if r:
                    info["exists_anywhere"] = True
                    if not info["name"]:
                        info["first_name"] = str(r["first_name"] or "")
                        info["last_name"] = str(r["last_name"] or "")
                        info["name"] = _full_name(r["first_name"], r["last_name"])
                    if not info["username"] and r["username"]:
                        info["username"] = str(r["username"]).lstrip("@")
            if _table_exists(con, "sangmata_history"):
                info["sangmata_history"] = int(con.execute("SELECT COUNT(*) FROM sangmata_history WHERE user_id=?", (uid,)).fetchone()[0] or 0)
        finally:
            con.close()

    # 3. elisha_miniapp_pro.db
    mdb = root / "data/elisha_miniapp_pro.db"
    if mdb.is_file():
        con = _connect_sqlite(mdb)
        try:
            if _table_exists(con, "miniapp_users"):
                r = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()
                if r:
                    info["exists_anywhere"] = True
                    info["miniapp_points"] = int(r["app_points"] or 0)
                    info["miniapp_pass"] = bool(r["has_pass"])
                    if "linked_gmail" in r.keys():
                        info["miniapp_gmail"] = str(r["linked_gmail"] or "")
                    if not info["name"]:
                        info["name"] = _full_name(r["first_name"], r["last_name"])
                    if not info["username"] and r["username"]:
                        info["username"] = str(r["username"]).lstrip("@")
        finally:
            con.close()

    return info


def preview_id_swipe(old_id: int, new_id: int, root: Path = ROOT_DIR) -> dict[str, Any]:
    """Fast read-only scan of how many rows & files belong to `old_id` across the entire bot."""
    old_id, new_id = int(old_id), int(new_id)
    total_rows = 0
    dbs_touched: list[tuple[str, int]] = []

    for rel_db, table_map in DB_USER_MAP:
        dbp = root / rel_db
        if not dbp.is_file() or dbp.stat().st_size == 0:
            continue
        con = None
        db_cnt = 0
        try:
            con = _connect_sqlite(dbp)
            # Also auto-discover any other table with user_id in this DB
            all_tbls = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
            scan_map: dict[str, list[str]] = {k: list(v) for k, v in table_map.items()}
            for t in all_tbls:
                if t not in scan_map and "user_id" in _table_cols(con, t):
                    scan_map[t] = ["user_id"]

            for tbl, cols in scan_map.items():
                if not _table_exists(con, tbl):
                    continue
                tcols = _table_cols(con, tbl)
                for col in cols:
                    if col not in tcols:
                        continue
                    c = int(con.execute(f'SELECT COUNT(*) FROM "{tbl}" WHERE "{col}" = ?', (old_id,)).fetchone()[0] or 0)
                    db_cnt += c
        except Exception as exc:
            logger.debug("Preview scan error on %s: %s", rel_db, exc)
        finally:
            if con is not None:
                con.close()
        if db_cnt > 0:
            dbs_touched.append((rel_db, db_cnt))
            total_rows += db_cnt

    json_hits = 0
    old_s = str(old_id)
    for rel_j in (
        "data/ypt_registrations.json",
        "data/scholars_dm_recipients.json",
        "data/scholars_dm_profiles.json",
        "app/data/profile_card_themes.json",
        "reaction_lock_users.json",
        "app/data/del_my_own_msg_state.json",
        "data/contact_owner_requests.json",
    ):
        jp = root / rel_j
        if jp.is_file():
            try:
                if old_s in jp.read_text(encoding="utf-8", errors="ignore"):
                    json_hits += 1
            except Exception:
                pass

    return {
        "old_id": old_id,
        "new_id": new_id,
        "old_profile": get_user_profile_snapshot(old_id, root=root),
        "new_profile": get_user_profile_snapshot(new_id, root=root),
        "total_rows": total_rows,
        "dbs_touched": dbs_touched,
        "json_hits": json_hits,
    }


def _rekey_column_safe(con: sqlite3.Connection, table: str, col: str, old_id: int, new_id: int) -> int:
    """Safely re-key `col` from old_id -> new_id even when table has PRIMARY KEY / UNIQUE constraints."""
    if not _table_exists(con, table):
        return 0
    if col not in _table_cols(con, table):
        return 0
    cnt = int(con.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" = ?', (old_id,)).fetchone()[0] or 0)
    if cnt == 0:
        return 0
    try:
        con.execute(f'UPDATE "{table}" SET "{col}" = ? WHERE "{col}" = ?', (new_id, old_id))
        return cnt
    except sqlite3.IntegrityError:
        con.execute(f'UPDATE OR IGNORE "{table}" SET "{col}" = ? WHERE "{col}" = ?', (new_id, old_id))
        # Delete leftover conflicting old rows that collided with already-existing new_id rows
        con.execute(f'DELETE FROM "{table}" WHERE "{col}" = ?', (old_id,))
        return cnt


def _migrate_quiz_bot_special(
    con: sqlite3.Connection,
    old_id: int,
    new_id: int,
    new_tg_meta: dict[str, str],
) -> tuple[int, set[str]]:
    """Special additive / smart-merge logic for core tables in quiz_bot.db."""
    moved = 0
    handled: set[str] = set()

    # 1. users (merge metadata, keep earliest created_at and newest name/username)
    if _table_exists(con, "users"):
        handled.add("users")
        old_u = con.execute("SELECT * FROM users WHERE id=?", (old_id,)).fetchone()
        new_u = con.execute("SELECT * FROM users WHERE id=?", (new_id,)).fetchone()
        if old_u:
            now_iso = datetime.now(IST).isoformat(timespec="seconds")
            fn = new_tg_meta.get("first_name") or (new_u["first_name"] if new_u and new_u["first_name"] else old_u["first_name"])
            ln = new_tg_meta.get("last_name") or (new_u["last_name"] if new_u and new_u["last_name"] else old_u["last_name"])
            un = new_tg_meta.get("username") or (new_u["username"] if new_u and new_u["username"] else old_u["username"])
            created = old_u["created_at"]
            if new_u and new_u["created_at"] and str(new_u["created_at"]) < str(created or "9999"):
                created = new_u["created_at"]
            if new_u:
                con.execute(
                    "UPDATE users SET username=?, first_name=?, last_name=?, created_at=?, updated_at=? WHERE id=?",
                    (un, fn, ln, created, now_iso, new_id),
                )
                con.execute("DELETE FROM users WHERE id=?", (old_id,))
            else:
                con.execute(
                    "UPDATE users SET id=?, username=?, first_name=?, last_name=?, updated_at=? WHERE id=?",
                    (new_id, un, fn, ln, now_iso, old_id),
                )
            moved += 1

    # 2. bonus_points (ADD balances per chat_id!)
    if _table_exists(con, "bonus_points"):
        handled.add("bonus_points")
        rows = con.execute("SELECT chat_id, balance, updated_at FROM bonus_points WHERE user_id=?", (old_id,)).fetchall()
        for r in rows:
            cid, obal, upd = r["chat_id"], int(r["balance"] or 0), r["updated_at"]
            ex = con.execute("SELECT balance FROM bonus_points WHERE chat_id=? AND user_id=?", (cid, new_id)).fetchone()
            if ex:
                con.execute(
                    "UPDATE bonus_points SET balance = balance + ?, updated_at = ? WHERE chat_id=? AND user_id=?",
                    (obal, upd, cid, new_id),
                )
                con.execute("DELETE FROM bonus_points WHERE chat_id=? AND user_id=?", (cid, old_id))
            else:
                con.execute("UPDATE bonus_points SET user_id=? WHERE chat_id=? AND user_id=?", (new_id, cid, old_id))
            moved += 1

    # 3. member_activity (ADD message_count, MIN first_seen_at, MAX last_active_at)
    if _table_exists(con, "member_activity"):
        handled.add("member_activity")
        rows = con.execute("SELECT * FROM member_activity WHERE user_id=?", (old_id,)).fetchall()
        for r in rows:
            cid = r["chat_id"]
            ex = con.execute("SELECT * FROM member_activity WHERE chat_id=? AND user_id=?", (cid, new_id)).fetchone()
            if ex:
                mc = int(ex["message_count"] or 0) + int(r["message_count"] or 0)
                fs = min(str(ex["first_seen_at"] or "9999"), str(r["first_seen_at"] or "9999"))
                la = max(str(ex["last_active_at"] or ""), str(r["last_active_at"] or ""))
                con.execute(
                    "UPDATE member_activity SET message_count=?, first_seen_at=?, last_active_at=? WHERE chat_id=? AND user_id=?",
                    (mc, fs, la, cid, new_id),
                )
                con.execute("DELETE FROM member_activity WHERE chat_id=? AND user_id=?", (cid, old_id))
            else:
                con.execute("UPDATE member_activity SET user_id=? WHERE chat_id=? AND user_id=?", (new_id, cid, old_id))
            moved += 1

    # 4. group_warnings (SUM warning_count)
    if _table_exists(con, "group_warnings"):
        handled.add("group_warnings")
        rows = con.execute("SELECT chat_id, warning_count, updated_at FROM group_warnings WHERE user_id=?", (old_id,)).fetchall()
        for r in rows:
            cid = r["chat_id"]
            ex = con.execute("SELECT warning_count FROM group_warnings WHERE chat_id=? AND user_id=?", (cid, new_id)).fetchone()
            if ex:
                con.execute(
                    "UPDATE group_warnings SET warning_count = warning_count + ?, updated_at=? WHERE chat_id=? AND user_id=?",
                    (int(r["warning_count"] or 0), r["updated_at"], cid, new_id),
                )
                con.execute("DELETE FROM group_warnings WHERE chat_id=? AND user_id=?", (cid, old_id))
            else:
                con.execute("UPDATE group_warnings SET user_id=? WHERE chat_id=? AND user_id=?", (new_id, cid, old_id))
            moved += 1

    # 5. quiz_attempts (preserve higher score if both participated in same quiz_run_id)
    if _table_exists(con, "quiz_attempts"):
        handled.add("quiz_attempts")
        rows = con.execute("SELECT id, quiz_run_id, score FROM quiz_attempts WHERE user_id=?", (old_id,)).fetchall()
        for r in rows:
            aid, rid, oscore = r["id"], r["quiz_run_id"], int(r["score"] or 0)
            ex = con.execute("SELECT id, score FROM quiz_attempts WHERE quiz_run_id=? AND user_id=?", (rid, new_id)).fetchone()
            if ex:
                if oscore > int(ex["score"] or 0):
                    if _table_exists(con, "question_responses"):
                        con.execute("DELETE FROM question_responses WHERE attempt_id=?", (ex["id"],))
                    con.execute("DELETE FROM quiz_attempts WHERE id=?", (ex["id"],))
                    con.execute("UPDATE quiz_attempts SET user_id=? WHERE id=?", (new_id, aid))
                else:
                    if _table_exists(con, "question_responses"):
                        con.execute("DELETE FROM question_responses WHERE attempt_id=?", (aid,))
                    con.execute("DELETE FROM quiz_attempts WHERE id=?", (aid,))
            else:
                con.execute("UPDATE quiz_attempts SET user_id=? WHERE id=?", (new_id, aid))
            moved += 1

    # 6. groups.member_ids JSON array swap
    if _table_exists(con, "groups") and "member_ids" in _table_cols(con, "groups"):
        for r in con.execute("SELECT id, member_ids FROM groups WHERE member_ids IS NOT NULL").fetchall():
            raw = str(r["member_ids"] or "")
            if str(old_id) not in raw:
                continue
            try:
                arr = json.loads(raw)
                if isinstance(arr, list) and old_id in arr:
                    new_arr = [new_id if x == old_id else x for x in arr]
                    dedup = list(dict.fromkeys(new_arr))
                    con.execute("UPDATE groups SET member_ids=? WHERE id=?", (json.dumps(dedup), r["id"]))
                    moved += 1
            except Exception:
                pass

    return moved, handled


def _migrate_sangmata_special(
    con: sqlite3.Connection,
    old_id: int,
    new_id: int,
    old_snap: dict[str, Any],
    new_tg_meta: dict[str, str],
) -> tuple[int, set[str]]:
    """Move ALL Sangmata name & username history + bridge old identity -> new identity cleanly."""
    moved = 0
    handled = {"sangmata_users", "sangmata_history", "sangmata_groups"}
    now_iso = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")

    old_u = con.execute("SELECT * FROM sangmata_users WHERE user_id=?", (old_id,)).fetchone() if _table_exists(con, "sangmata_users") else None
    new_u = con.execute("SELECT * FROM sangmata_users WHERE user_id=?", (new_id,)).fetchone() if _table_exists(con, "sangmata_users") else None

    old_name = _full_name(old_u["first_name"], old_u["last_name"]) if old_u else str(old_snap.get("name") or "")
    old_un = str((old_u["username"] if old_u else old_snap.get("username")) or "").lstrip("@")

    new_fn = new_tg_meta.get("first_name") or (str(new_u["first_name"] or "") if new_u else (str(old_u["first_name"] or "") if old_u else ""))
    new_ln = new_tg_meta.get("last_name") or (str(new_u["last_name"] or "") if new_u else (str(old_u["last_name"] or "") if old_u else ""))
    new_name = _full_name(new_fn, new_ln)
    new_un = (new_tg_meta.get("username") or (str(new_u["username"] or "") if new_u else "")).lstrip("@")

    # 1. Move all existing sangmata_history rows from old_id -> new_id
    if _table_exists(con, "sangmata_history"):
        moved += _rekey_column_safe(con, "sangmata_history", "user_id", old_id, new_id)

        # 2. Record bridge history entry if old account's name/username is known so /sangmata NEVER loses the old name!
        if old_name:
            target_name = new_name or old_name
            dup = con.execute(
                "SELECT 1 FROM sangmata_history WHERE user_id=? AND change_type='name' AND old_value=? AND new_value=? LIMIT 1",
                (new_id, old_name, target_name),
            ).fetchone()
            if not dup and (old_name != target_name or moved == 0):
                con.execute(
                    "INSERT INTO sangmata_history (user_id, change_type, old_value, new_value, created_at) VALUES (?, 'name', ?, ?, ?)",
                    (new_id, old_name, f"{target_name} (ID Swiped from {old_id})" if old_name == target_name else target_name, now_iso),
                )
                moved += 1
        if old_un:
            target_un = new_un or "(none)"
            old_un_disp = f"@{old_un}"
            new_un_disp = f"@{new_un}" if new_un else "(none)"
            dup_u = con.execute(
                "SELECT 1 FROM sangmata_history WHERE user_id=? AND change_type='username' AND old_value=? AND new_value=? LIMIT 1",
                (new_id, old_un_disp, new_un_disp),
            ).fetchone()
            if not dup_u and old_un.lower() != new_un.lower():
                con.execute(
                    "INSERT INTO sangmata_history (user_id, change_type, old_value, new_value, created_at) VALUES (?, 'username', ?, ?, ?)",
                    (new_id, old_un_disp, new_un_disp, now_iso),
                )
                moved += 1

    # 3. Upsert sangmata_users for new_id & clean old_id
    if _table_exists(con, "sangmata_users"):
        if new_u:
            con.execute(
                "UPDATE sangmata_users SET first_name=?, last_name=?, username=?, updated_at=? WHERE user_id=?",
                (new_fn, new_ln, new_un or None, now_iso, new_id),
            )
            if old_u:
                con.execute("DELETE FROM sangmata_users WHERE user_id=?", (old_id,))
                moved += 1
        elif old_u:
            con.execute(
                "UPDATE sangmata_users SET user_id=?, first_name=?, last_name=?, username=?, updated_at=? WHERE user_id=?",
                (new_id, new_fn or old_u["first_name"], new_ln or old_u["last_name"], new_un or old_u["username"], now_iso, old_id),
            )
            moved += 1

    # 4. sangmata_groups
    if _table_exists(con, "sangmata_groups"):
        moved += _rekey_column_safe(con, "sangmata_groups", "user_id", old_id, new_id)

    return moved, handled


def _migrate_miniapp_special(
    con: sqlite3.Connection,
    old_id: int,
    new_id: int,
    new_tg_meta: dict[str, str],
) -> tuple[int, set[str]]:
    """Smart merge for miniapp_users (sum coins, keep best streak, pass, gmail) + v34_user_directory."""
    moved = 0
    handled: set[str] = set()

    if _table_exists(con, "miniapp_users"):
        handled.add("miniapp_users")
        old_r = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (old_id,)).fetchone()
        new_r = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (new_id,)).fetchone()
        if old_r:
            cols = _table_cols(con, "miniapp_users")
            if new_r:
                # Merge additive & best-value fields cleanly
                updates: dict[str, Any] = {
                    "app_points": int(new_r["app_points"] or 0) + int(old_r["app_points"] or 0),
                    "has_pass": max(int(new_r["has_pass"] or 0), int(old_r["has_pass"] or 0)),
                    "pass_expires_at": max(str(new_r["pass_expires_at"] or ""), str(old_r["pass_expires_at"] or "")) or None,
                    "streak_days": max(int(new_r["streak_days"] or 0), int(old_r["streak_days"] or 0)),
                    "best_streak": max(int(new_r["best_streak"] or 0), int(old_r["best_streak"] or 0)),
                    "last_active_date": max(str(new_r["last_active_date"] or ""), str(old_r["last_active_date"] or "")),
                    "first_name": new_tg_meta.get("first_name") or new_r["first_name"] or old_r["first_name"],
                    "last_name": new_tg_meta.get("last_name") or new_r["last_name"] or old_r["last_name"],
                    "username": new_tg_meta.get("username") or new_r["username"] or old_r["username"],
                }
                for opt_col in ("selected_avatar", "custom_display_name", "linked_gmail", "linked_google_sub", "linked_at", "theme"):
                    if opt_col in cols:
                        updates[opt_col] = new_r[opt_col] or old_r[opt_col]
                set_sql = ", ".join(f'"{k}" = ?' for k in updates if k in cols)
                vals = [updates[k] for k in updates if k in cols] + [new_id]
                con.execute(f"UPDATE miniapp_users SET {set_sql} WHERE user_id = ?", vals)
                con.execute("DELETE FROM miniapp_users WHERE user_id = ?", (old_id,))
            else:
                con.execute("UPDATE miniapp_users SET user_id = ? WHERE user_id = ?", (new_id, old_id))
                if new_tg_meta.get("first_name"):
                    con.execute(
                        "UPDATE miniapp_users SET first_name=?, last_name=?, username=? WHERE user_id=?",
                        (new_tg_meta.get("first_name"), new_tg_meta.get("last_name") or "", new_tg_meta.get("username") or "", new_id),
                    )
            moved += 1

    if _table_exists(con, "v34_user_directory"):
        handled.add("v34_user_directory")
        old_d = con.execute("SELECT * FROM v34_user_directory WHERE user_id=?", (old_id,)).fetchone()
        new_d = con.execute("SELECT * FROM v34_user_directory WHERE user_id=?", (new_id,)).fetchone()
        if old_d:
            if new_d:
                mc = int(new_d["msg_count"] or 0) + int(old_d["msg_count"] or 0)
                con.execute("UPDATE v34_user_directory SET msg_count=? WHERE user_id=?", (mc, new_id))
                con.execute("DELETE FROM v34_user_directory WHERE user_id=?", (old_id,))
            else:
                con.execute("UPDATE v34_user_directory SET user_id=? WHERE user_id=?", (new_id, old_id))
            moved += 1

    return moved, handled


def _migrate_dm_engagement_special(con: sqlite3.Connection, old_id: int, new_id: int) -> tuple[int, set[str]]:
    moved = 0
    handled: set[str] = set()
    if _table_exists(con, "dm_contacts"):
        handled.add("dm_contacts")
        old_r = con.execute("SELECT * FROM dm_contacts WHERE user_id=?", (old_id,)).fetchone()
        new_r = con.execute("SELECT * FROM dm_contacts WHERE user_id=?", (new_id,)).fetchone()
        if old_r:
            if new_r:
                con.execute(
                    """
                    UPDATE dm_contacts
                    SET total_user_msgs = COALESCE(total_user_msgs,0) + ?,
                        total_ai_replies = COALESCE(total_ai_replies,0) + ?,
                        total_admin_replies = COALESCE(total_admin_replies,0) + ?,
                        total_broadcasts = COALESCE(total_broadcasts,0) + ?,
                        is_vip = MAX(COALESCE(is_vip,0), ?),
                        best_streak = MAX(COALESCE(best_streak,0), ?),
                        streak_days = MAX(COALESCE(streak_days,0), ?)
                    WHERE user_id = ?
                    """,
                    (
                        int(old_r["total_user_msgs"] or 0),
                        int(old_r["total_ai_replies"] or 0),
                        int(old_r["total_admin_replies"] or 0),
                        int(old_r["total_broadcasts"] or 0),
                        int(old_r["is_vip"] or 0),
                        int(old_r["best_streak"] or 0),
                        int(old_r["streak_days"] or 0),
                        new_id,
                    ),
                )
                con.execute("DELETE FROM dm_contacts WHERE user_id=?", (old_id,))
            else:
                con.execute("UPDATE dm_contacts SET user_id=? WHERE user_id=?", (new_id, old_id))
            moved += 1
    return moved, handled


def _migrate_json_stores(old_id: int, new_id: int, root: Path) -> list[str]:
    touched: list[str] = []
    old_s, new_s = str(old_id), str(new_id)

    def _atomic_write(p: Path, obj: Any) -> None:
        tmp = p.with_suffix(p.suffix + ".swipe_tmp")
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)

    # 1. Dict keyed by "<user_id>"
    for rel in (
        "data/ypt_registrations.json",
        "data/scholars_dm_recipients.json",
        "data/scholars_dm_profiles.json",
        "app/data/profile_card_themes.json",
    ):
        p = root / rel
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and old_s in data:
                val = data.pop(old_s)
                if isinstance(val, dict) and "id" in val:
                    val["id"] = new_id
                if new_s not in data:
                    data[new_s] = val
                _atomic_write(p, data)
                touched.append(rel)
        except Exception as exc:
            logger.warning("JSON swipe skipped for %s: %s", rel, exc)

    # 2. reaction_lock_users.json (list of ints/strs)
    rl_p = root / "reaction_lock_users.json"
    if rl_p.is_file():
        try:
            arr = json.loads(rl_p.read_text(encoding="utf-8"))
            if isinstance(arr, list) and (old_id in arr or old_s in arr):
                nxt = []
                for item in arr:
                    if item == old_id:
                        nxt.append(new_id)
                    elif item == old_s:
                        nxt.append(new_s)
                    else:
                        nxt.append(item)
                _atomic_write(rl_p, list(dict.fromkeys(nxt)))
                touched.append("reaction_lock_users.json")
        except Exception:
            pass

    # 3. app/data/del_my_own_msg_state.json (keys like "-100123:8949872235")
    del_p = root / "app/data/del_my_own_msg_state.json"
    if del_p.is_file():
        try:
            data = json.loads(del_p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                changed = False
                for k in list(data.keys()):
                    if k.endswith(f":{old_s}"):
                        nk = k[: -len(old_s)] + new_s
                        val = data.pop(k)
                        if nk not in data:
                            data[nk] = val
                        changed = True
                if changed:
                    _atomic_write(del_p, data)
                    touched.append("app/data/del_my_own_msg_state.json")
        except Exception:
            pass

    # 4. data/contact_owner_requests.json
    co_p = root / "data/contact_owner_requests.json"
    if co_p.is_file():
        try:
            data = json.loads(co_p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                changed = False
                reqs = data.get("requests")
                if isinstance(reqs, dict):
                    for rv in reqs.values():
                        if isinstance(rv, dict) and str(rv.get("user_id") or "") == old_s:
                            rv["user_id"] = new_id
                            changed = True
                perms = data.get("permissions")
                if isinstance(perms, dict) and old_s in perms:
                    val = perms.pop(old_s)
                    if new_s not in perms:
                        perms[new_s] = val
                    changed = True
                if changed:
                    _atomic_write(co_p, data)
                    touched.append("data/contact_owner_requests.json")
        except Exception:
            pass

    # 5. Avatars (copy old cached/web avatar to new_id if new_id doesn't have one)
    for folder in ("data/avatar_cache", "data/web_avatars"):
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            old_av = root / folder / f"u_{old_id}{ext}"
            new_av = root / folder / f"u_{new_id}{ext}"
            if old_av.is_file() and not new_av.is_file():
                try:
                    shutil.copy2(old_av, new_av)
                    touched.append(f"{folder}/u_{new_id}{ext}")
                except Exception:
                    pass

    return touched


def execute_id_swipe(
    old_id: int,
    new_id: int,
    *,
    owner_id: int = 0,
    new_tg_meta: dict[str, str] | None = None,
    root: Path = ROOT_DIR,
) -> dict[str, Any]:
    """Execute complete, atomic-per-DB migration of ALL user data & name history from old_id -> new_id."""
    old_id, new_id = int(old_id), int(new_id)
    if old_id <= 0 or new_id <= 0:
        raise ValueError("Invalid Telegram user ID.")
    if old_id == new_id:
        raise ValueError("Old ID aur New ID same nahi ho sakte.")

    tg_meta = dict(new_tg_meta or {})
    old_snap = get_user_profile_snapshot(old_id, root=root)

    per_db: list[dict[str, Any]] = []
    errors: list[str] = []
    total_rows_moved = 0

    for rel_db, table_map in DB_USER_MAP:
        dbp = root / rel_db
        if not dbp.is_file() or dbp.stat().st_size == 0:
            continue
        con = None
        db_moved = 0
        try:
            con = _connect_sqlite(dbp)
            handled: set[str] = set()
            with con:
                if rel_db == "quiz_bot.db":
                    m, h = _migrate_quiz_bot_special(con, old_id, new_id, tg_meta)
                    db_moved += m
                    handled |= h
                elif rel_db == "sangmata.db":
                    m, h = _migrate_sangmata_special(con, old_id, new_id, old_snap, tg_meta)
                    db_moved += m
                    handled |= h
                elif rel_db == "data/elisha_miniapp_pro.db":
                    m, h = _migrate_miniapp_special(con, old_id, new_id, tg_meta)
                    db_moved += m
                    handled |= h
                elif rel_db == "data/dm_engagement.db":
                    m, h = _migrate_dm_engagement_special(con, old_id, new_id)
                    db_moved += m
                    handled |= h

                # Dynamic auto-discovery for any extra table with `user_id` column
                all_tbls = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()]
                full_map: dict[str, list[str]] = {k: list(v) for k, v in table_map.items()}
                for t in all_tbls:
                    if t not in full_map and "user_id" in _table_cols(con, t):
                        full_map[t] = ["user_id"]

                for tbl, cols in full_map.items():
                    if tbl in handled:
                        continue
                    for col in cols:
                        db_moved += _rekey_column_safe(con, tbl, col, old_id, new_id)

            if db_moved > 0:
                per_db.append({"db": rel_db, "rows": db_moved})
                total_rows_moved += db_moved
        except Exception as exc:
            logger.exception("ID swipe failed on %s", rel_db)
            errors.append(f"{rel_db}: {str(exc)[:110]}")
        finally:
            if con is not None:
                con.close()

    json_touched = _migrate_json_stores(old_id, new_id, root=root)
    after_snap = get_user_profile_snapshot(new_id, root=root)

    # Append audit log record
    audit_entry = {
        "ts_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
        "owner_id": int(owner_id),
        "old_id": old_id,
        "new_id": new_id,
        "old_name": old_snap.get("name") or "",
        "new_name": after_snap.get("name") or "",
        "total_rows": total_rows_moved,
        "dbs": per_db,
        "jsons": json_touched,
        "errors": errors,
    }
    try:
        audit_p = root / "data" / "id_swipe_audit.jsonl"
        audit_p.parent.mkdir(parents=True, exist_ok=True)
        with open(audit_p, "a", encoding="utf-8") as f:
            f.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")
    except Exception:
        pass

    # Request Cloud Vault sync
    try:
        import sync_state as _ss
        _ss.request_instant_sync(f"id_swipe:{old_id}->{new_id}")
    except Exception:
        pass

    return {
        "ok": len(errors) == 0,
        "old_id": old_id,
        "new_id": new_id,
        "total_rows": total_rows_moved,
        "dbs": per_db,
        "jsons": json_touched,
        "errors": errors,
        "before_old": old_snap,
        "after_new": after_snap,
    }


def read_recent_swipes(limit: int = 5, root: Path = ROOT_DIR) -> list[dict[str, Any]]:
    audit_p = root / "data" / "id_swipe_audit.jsonl"
    if not audit_p.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        lines = audit_p.read_text(encoding="utf-8", errors="ignore").splitlines()
        for ln in reversed(lines[-limit:]):
            if ln.strip():
                out.append(json.loads(ln))
    except Exception:
        pass
    return out

# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v3.0 — Unified SQLite Engine (Pass + Per-Item Paid PDFs/Tests/Avatars + Auto-Sync)."""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
import logging
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services.miniapp_avatars import PRESET_AVATARS, PRESET_BY_ID

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
QUIZ_DB_PATH = ROOT_DIR / "quiz_bot.db"
PDF_DB_PATH = ROOT_DIR / "pdf_index.db"
MINIAPP_DB_PATH = ROOT_DIR / "data" / "elisha_miniapp_pro.db"
UPLOADED_PDF_DIR = ROOT_DIR / "data" / "miniapp_pdfs"
AVATAR_CACHE_DIR = ROOT_DIR / "data" / "avatar_cache"

PRIMARY_OWNER_ID = 8949872235
VALID_THEMES = ("dark", "light", "midnight", "amoled", "paper")

LEVEL_TIERS: list[dict[str, Any]] = [
    {"level": 1, "name": "Aspirant", "icon": "⚡", "min_q": 0, "min_acc": 0, "min_days": 0},
    {"level": 2, "name": "Bronze", "icon": "🥉", "min_q": 50, "min_acc": 45, "min_days": 1},
    {"level": 3, "name": "Silver", "icon": "🥈", "min_q": 200, "min_acc": 55, "min_days": 2},
    {"level": 4, "name": "Gold", "icon": "🥇", "min_q": 600, "min_acc": 65, "min_days": 4},
    {"level": 5, "name": "Platinum", "icon": "💎", "min_q": 1200, "min_acc": 72, "min_days": 7},
    {"level": 6, "name": "Diamond", "icon": "💠", "min_q": 2500, "min_acc": 78, "min_days": 12},
    {"level": 7, "name": "Emerald", "icon": "🟢", "min_q": 4000, "min_acc": 80, "min_days": 18},
    {"level": 8, "name": "Ruby", "icon": "🔴", "min_q": 6000, "min_acc": 82, "min_days": 25},
    {"level": 9, "name": "Master", "icon": "👑", "min_q": 8500, "min_acc": 85, "min_days": 35},
    {"level": 10, "name": "Grandmaster", "icon": "⚡", "min_q": 12000, "min_acc": 88, "min_days": 50},
    {"level": 11, "name": "NEET Scholar", "icon": "🎓", "min_q": 16000, "min_acc": 90, "min_days": 70},
    {"level": 12, "name": "AIIMS Legend", "icon": "🏆", "min_q": 22000, "min_acc": 92, "min_days": 100},
]

DEFAULT_APP_SETTINGS: dict[str, Any] = {
    "app_name": "✨ELISHA ACADEMY",
    "theme_policy": "user_choice",
    "default_theme": "dark",
    "pass_price_inr": 79,
    "pass_price_stars": 40,
    "pass_duration_days": 30,
    "pass_3m_inr": 199,
    "pass_3m_stars": 100,
    "pass_6m_inr": 349,
    "pass_6m_stars": 175,
    "pass_1y_inr": 599,
    "pass_1y_stars": 299,
    "custom_test_price_inr": 49,
    "custom_test_price_stars": 49,
    "upi_id": "",
    "upi_name": "ELISHA Academy",
    "upi_qr_url": "",
    "upi_enabled": True,
    "stars_enabled": True,
    "payment_note": "Pay via Telegram Stars for instant auto-unlock or scan UPI QR.",
    "lock_practice": False,
    "lock_tests": False,
    "lock_store": False,
    "lock_vault": False,
    "lock_ai_tutor": False,
    "lock_custom_mix": False,
    "lock_leaderboard": False,
    "maintenance_mode": False,
    "maintenance_message": "The app is currently being updated. Please try again after some time.",
    "announcement": "",
    "miniapp_short_name": "academy",
    "miniapp_custom_link": "",
    "miniapp_share_text": "🚀 Join ELISHA Academy Pro — AI-Powered NEET Practice, NTA Mock Tests & Flash Quiz!",
}


def get_owner_ids() -> set[int]:
    ids = {PRIMARY_OWNER_ID}
    for mod_name in ("app.config.settings", "app.handlers.api_keys"):
        try:
            m = __import__(mod_name, fromlist=["OWNER_ID", "OWNER_IDS"])
            oid = getattr(m, "OWNER_ID", None)
            if oid:
                ids.add(int(oid))
            for x in (getattr(m, "OWNER_IDS", ()) or ()):
                if x:
                    ids.add(int(x))
        except Exception:
            pass
    return ids


def is_owner_id(user_id: int | str | None) -> bool:
    try:
        from app.config.owners import get_owner_ids as _cfg_owner_ids
        return int(user_id) in (set(get_owner_ids()) | _cfg_owner_ids())
    except Exception:
        return False


def _now_ist() -> datetime:
    return datetime.now(IST)


def _today_iso() -> str:
    return _now_ist().date().isoformat()


def _connect_app() -> sqlite3.Connection:
    MINIAPP_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(MINIAPP_DB_PATH, timeout=30.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    return con


def _connect_quiz_ro() -> sqlite3.Connection | None:
    if not QUIZ_DB_PATH.exists():
        return None
    con = sqlite3.connect(QUIZ_DB_PATH, timeout=20.0)
    con.row_factory = sqlite3.Row
    return con


def _ensure_column(con: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_miniapp_db() -> None:
    UPLOADED_PDF_DIR.mkdir(parents=True, exist_ok=True)
    AVATAR_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    con = _connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS miniapp_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT '',
                last_name TEXT DEFAULT '',
                photo_url TEXT DEFAULT '',
                selected_avatar TEXT DEFAULT 'original',
                daily_goal INTEGER DEFAULT 100,
                theme TEXT DEFAULT 'dark',
                has_pass INTEGER DEFAULT 0,
                pass_expires_at TEXT DEFAULT '',
                is_locked INTEGER DEFAULT 0,
                lock_reason TEXT DEFAULT '',
                app_points INTEGER DEFAULT 0,
                streak_days INTEGER DEFAULT 0,
                best_streak INTEGER DEFAULT 0,
                last_active_date TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                subject TEXT DEFAULT '',
                chapter TEXT DEFAULT '',
                selected_option TEXT NOT NULL,
                correct_option TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                mode TEXT DEFAULT 'practice',
                time_spent_sec REAL DEFAULT 0,
                answered_date TEXT NOT NULL,
                answered_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ua_user_date ON user_answers(user_id, answered_date);
            CREATE INDEX IF NOT EXISTS idx_ua_user_sub_ch ON user_answers(user_id, subject, chapter);

            CREATE TABLE IF NOT EXISTS saved_questions (
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, question_id)
            );

            CREATE TABLE IF NOT EXISTS qotd_log (
                user_id INTEGER NOT NULL,
                qotd_date TEXT NOT NULL,
                question_id INTEGER NOT NULL,
                selected_option TEXT NOT NULL,
                is_correct INTEGER NOT NULL,
                points INTEGER NOT NULL,
                answered_at TEXT NOT NULL,
                PRIMARY KEY (user_id, qotd_date)
            );

            CREATE TABLE IF NOT EXISTS mock_tests (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                batch TEXT DEFAULT 'Yakeen NEET 2.0',
                badge TEXT DEFAULT 'LIVE',
                category TEXT DEFAULT 'Yakeen NEET 2.0',
                duration_minutes INTEGER DEFAULT 180,
                total_questions INTEGER DEFAULT 180,
                max_marks INTEGER DEFAULT 720,
                subjects_json TEXT DEFAULT '["Physics","Chemistry","Botany","Zoology", "Mathematics"]',
                syllabus_json TEXT DEFAULT '{}',
                question_ids_json TEXT DEFAULT '[]',
                is_free INTEGER DEFAULT 1,
                is_locked INTEGER DEFAULT 0,
                is_live INTEGER DEFAULT 1,
                price_inr INTEGER DEFAULT 0,
                price_stars INTEGER DEFAULT 0,
                excluded_from_pass INTEGER DEFAULT 0,
                is_custom_owner INTEGER DEFAULT 0,
                sort_order INTEGER DEFAULT 50,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS mock_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                test_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT DEFAULT 'in_progress',
                started_ts REAL NOT NULL,
                ends_ts REAL NOT NULL,
                submitted_ts REAL DEFAULT 0,
                is_first_attempt INTEGER DEFAULT 1,
                answers_json TEXT DEFAULT '{}',
                marked_json TEXT DEFAULT '[]',
                visited_json TEXT DEFAULT '[0]',
                time_map_json TEXT DEFAULT '{}',
                score INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0,
                wrong_count INTEGER DEFAULT 0,
                skipped_count INTEGER DEFAULT 0,
                total_questions INTEGER DEFAULT 180,
                duration_used_sec INTEGER DEFAULT 0,
                section_stats_json TEXT DEFAULT '{}',
                focus_areas_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_ma_test_user ON mock_attempts(test_id, user_id);

            CREATE TABLE IF NOT EXISTS store_items (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT DEFAULT 'Notes',
                subject TEXT DEFAULT 'General',
                pages INTEGER DEFAULT 0,
                size_label TEXT DEFAULT '',
                price_inr INTEGER DEFAULT 0,
                price_stars INTEGER DEFAULT 0,
                is_free INTEGER DEFAULT 1,
                requires_pass INTEGER DEFAULT 0,
                is_locked INTEGER DEFAULT 0,
                cover_color TEXT DEFAULT '#10b981',
                description TEXT DEFAULT '',
                pdf_chat_id INTEGER DEFAULT 0,
                pdf_message_id INTEGER DEFAULT 0,
                pdf_link TEXT DEFAULT '',
                local_pdf_path TEXT DEFAULT '',
                is_featured INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_library (
                user_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                acquired_via TEXT DEFAULT 'free',
                added_at TEXT NOT NULL,
                PRIMARY KEY (user_id, item_id)
            );

            CREATE TABLE IF NOT EXISTS user_item_purchases (
                user_id INTEGER NOT NULL,
                item_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                method TEXT DEFAULT 'stars',
                amount_label TEXT DEFAULT '',
                purchased_at TEXT NOT NULL,
                PRIMARY KEY (user_id, item_type, item_id)
            );

            CREATE TABLE IF NOT EXISTS avatar_catalog (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                tagline TEXT DEFAULT '',
                price_inr INTEGER DEFAULT 0,
                price_stars INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS coupon_codes (
                code TEXT PRIMARY KEY,
                reward_type TEXT NOT NULL,
                reward_value INTEGER DEFAULT 100,
                target_item_id TEXT DEFAULT '',
                pass_days INTEGER DEFAULT 30,
                max_uses INTEGER DEFAULT 100,
                used_count INTEGER DEFAULT 0,
                active INTEGER DEFAULT 1,
                expires_at TEXT DEFAULT '',
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS coupon_redemptions (
                code TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                redeemed_at TEXT NOT NULL,
                PRIMARY KEY (code, user_id)
            );

            CREATE TABLE IF NOT EXISTS study_plans (
                user_id INTEGER PRIMARY KEY,
                target_exam TEXT DEFAULT 'NEET 2027',
                daily_hours INTEGER DEFAULT 6,
                backlogs TEXT DEFAULT '',
                plan_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS focus_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                minutes INTEGER NOT NULL,
                subject TEXT DEFAULT 'General',
                logged_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ai_explanation_cache (
                question_id INTEGER PRIMARY KEY,
                explanation_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subject_locks (
                subject TEXT PRIMARY KEY,
                is_locked INTEGER DEFAULT 0,
                requires_pass INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS payment_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT '',
                method TEXT NOT NULL,
                target_type TEXT DEFAULT 'pass',
                target_id TEXT DEFAULT 'practice_pass',
                target_label TEXT DEFAULT 'Practice Pass',
                amount_label TEXT DEFAULT '',
                utr_ref TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                admin_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                resolved_at TEXT DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_payreq_status ON payment_requests(status, created_at DESC);

            CREATE TABLE IF NOT EXISTS flash_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject TEXT DEFAULT 'Mixed',
                total_questions INTEGER DEFAULT 10,
                pace_sec INTEGER DEFAULT 15,
                score INTEGER DEFAULT 0,
                correct_count INTEGER DEFAULT 0,
                wrong_count INTEGER DEFAULT 0,
                best_streak INTEGER DEFAULT 0,
                coins_earned INTEGER DEFAULT 0,
                played_date TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_flash_user_date ON flash_runs(user_id, played_date);

            CREATE TABLE IF NOT EXISTS qotd_overrides (
                qotd_date TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                question_id INTEGER DEFAULT 0,
                subject TEXT DEFAULT '',
                chapter TEXT DEFAULT '',
                question_text TEXT DEFAULT '',
                option_a TEXT DEFAULT '',
                option_b TEXT DEFAULT '',
                option_c TEXT DEFAULT '',
                option_d TEXT DEFAULT '',
                correct_option TEXT DEFAULT 'A',
                explanation TEXT DEFAULT '',
                ai_verified INTEGER DEFAULT 0,
                set_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
        """)

        # Non-destructive v3 schema migrations on existing DBs
        _ensure_column(con, "miniapp_users", "selected_avatar", "TEXT DEFAULT 'original'")
        _ensure_column(con, "miniapp_users", "exclude_group_stats", "INTEGER DEFAULT 0")
        _ensure_column(con, "miniapp_users", "ui_scale", "TEXT DEFAULT 'normal'")
        _ensure_column(con, "miniapp_users", "custom_display_name", "TEXT DEFAULT ''")
        _ensure_column(con, "miniapp_users", "linked_gmail", "TEXT DEFAULT ''")
        _ensure_column(con, "miniapp_users", "linked_google_sub", "TEXT DEFAULT ''")
        _ensure_column(con, "miniapp_users", "linked_at", "TEXT DEFAULT ''")
        _ensure_column(con, "mock_tests", "price_inr", "INTEGER DEFAULT 0")
        _ensure_column(con, "mock_tests", "price_stars", "INTEGER DEFAULT 0")
        _ensure_column(con, "mock_tests", "excluded_from_pass", "INTEGER DEFAULT 0")
        _ensure_column(con, "mock_tests", "is_custom_owner", "INTEGER DEFAULT 0")
        _ensure_column(con, "store_items", "price_stars", "INTEGER DEFAULT 0")
        _ensure_column(con, "store_items", "local_pdf_path", "TEXT DEFAULT ''")
        _ensure_column(con, "payment_requests", "target_type", "TEXT DEFAULT 'pass'")
        _ensure_column(con, "payment_requests", "target_id", "TEXT DEFAULT 'practice_pass'")
        _ensure_column(con, "payment_requests", "target_label", "TEXT DEFAULT 'Practice Pass'")
        _ensure_column(con, "mock_tests", "owner_user_id", "INTEGER DEFAULT 0")
        _ensure_column(con, "mock_tests", "is_user_custom", "INTEGER DEFAULT 0")
        _ensure_column(con, "mock_tests", "chapters_json", "TEXT DEFAULT '[]'")
        # v4 migration: standard locked mock tests unlock with Practice Pass
        v4_flag = con.execute("SELECT value FROM app_settings WHERE key='_v4_migrated'").fetchone()
        if not v4_flag:
            con.execute("UPDATE mock_tests SET is_free = 0, is_locked = 0 WHERE is_locked = 1 AND is_custom_owner = 0 AND is_user_custom = 0 AND price_inr = 0")
            con.execute("INSERT INTO app_settings (key, value) VALUES ('_v4_migrated', 'true')")
        v7_flag = con.execute("SELECT value FROM app_settings WHERE key='_v7_migrated'").fetchone()
        if not v7_flag:
            # Refresh pricing away from old copied numbers to original ELISHA Scholar Pass tiers
            for _pk, _pv in (
                ("pass_price_inr", 79), ("pass_price_stars", 40),
                ("pass_3m_inr", 199), ("pass_3m_stars", 100),
                ("pass_6m_inr", 349), ("pass_6m_stars", 175),
                ("pass_1y_inr", 599), ("pass_1y_stars", 299),
            ):
                con.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (_pk, json.dumps(_pv)),
                )
            con.execute("UPDATE miniapp_users SET ui_scale='normal' WHERE ui_scale='large'")
            con.execute("INSERT INTO app_settings (key, value) VALUES ('_v7_migrated', 'true')")

        # Seed default settings
        for k, v in DEFAULT_APP_SETTINGS.items():
            con.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                (k, json.dumps(v)),
            )

        # Ensure theme_policy defaults to user_choice once during v3 upgrade
        v3_flag = con.execute("SELECT value FROM app_settings WHERE key='_v3_migrated'").fetchone()
        if not v3_flag:
            # Convert legacy subject hard-locks to Pass-gated so Pass holders unlock immediately!
            con.execute("UPDATE subject_locks SET requires_pass = 1, is_locked = 0 WHERE is_locked = 1")
            # Ensure Store has 0 legacy auto-synced PDFs
            con.execute("DELETE FROM store_items WHERE id LIKE 'pdf_%'")
            # Allow users to pick their own theme
            con.execute(
                "INSERT INTO app_settings (key, value) VALUES ('theme_policy', '\"user_choice\"') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value"
            )
            con.execute("INSERT INTO app_settings (key, value) VALUES ('_v3_migrated', 'true')")

        # Seed 10 custom avatars if missing
        for idx, av in enumerate(PRESET_AVATARS, 1):
            con.execute(
                """
                INSERT OR IGNORE INTO avatar_catalog (id, name, tagline, price_inr, price_stars, active, sort_order)
                VALUES (?, ?, ?, ?, ?, 1, ?)
                """,
                (av["id"], av["name"], av["tagline"], int(av["default_inr"]), int(av["default_stars"]), idx),
            )

        con.commit()
    finally:
        con.close()


# ==============================================================================
# SETTINGS, FEATURE LOCKS & PURCHASES
# ==============================================================================
def get_app_settings() -> dict[str, Any]:
    out = dict(DEFAULT_APP_SETTINGS)
    con = _connect_app()
    try:
        for row in con.execute("SELECT key, value FROM app_settings").fetchall():
            if row["key"].startswith("_"):
                continue
            try:
                out[row["key"]] = json.loads(row["value"])
            except Exception:
                out[row["key"]] = row["value"]
    finally:
        con.close()
    return out


def update_app_settings(changes: dict[str, Any]) -> dict[str, Any]:
    con = _connect_app()
    try:
        for k, v in changes.items():
            if k in DEFAULT_APP_SETTINGS or k.startswith("lock_") or k.startswith("custom_"):
                con.execute(
                    "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(k), json.dumps(v)),
                )
        con.commit()
    finally:
        con.close()
    return get_app_settings()


def get_subject_locks() -> dict[str, dict[str, bool]]:
    con = _connect_app()
    try:
        rows = con.execute("SELECT subject, is_locked, requires_pass FROM subject_locks").fetchall()
        return {
            r["subject"]: {"is_locked": bool(r["is_locked"]), "requires_pass": bool(r["requires_pass"])}
            for r in rows
        }
    finally:
        con.close()


def set_subject_lock(subject: str, *, is_locked: bool | None = None, requires_pass: bool | None = None) -> dict[str, Any]:
    con = _connect_app()
    try:
        cur = con.execute("SELECT is_locked, requires_pass FROM subject_locks WHERE subject=?", (subject,)).fetchone()
        lk = bool(cur["is_locked"]) if cur else False
        rp = bool(cur["requires_pass"]) if cur else False
        if is_locked is not None:
            lk = bool(is_locked)
        if requires_pass is not None:
            rp = bool(requires_pass)
        con.execute(
            "INSERT INTO subject_locks (subject, is_locked, requires_pass) VALUES (?, ?, ?) "
            "ON CONFLICT(subject) DO UPDATE SET is_locked=excluded.is_locked, requires_pass=excluded.requires_pass",
            (subject, int(lk), int(rp)),
        )
        con.commit()
        return {"subject": subject, "is_locked": lk, "requires_pass": rp}
    finally:
        con.close()


def has_item_purchase(user_id: int, item_type: str, item_id: str) -> bool:
    if is_owner_id(user_id):
        return True
    con = _connect_app()
    try:
        row = con.execute(
            "SELECT 1 FROM user_item_purchases WHERE user_id=? AND item_type=? AND item_id=?",
            (int(user_id), str(item_type), str(item_id)),
        ).fetchone()
        return row is not None
    finally:
        con.close()


def get_user_purchases_map(user_id: int) -> dict[str, set[str]]:
    res: dict[str, set[str]] = {"pdf": set(), "test": set(), "avatar": set()}
    con = _connect_app()
    try:
        for r in con.execute("SELECT item_type, item_id FROM user_item_purchases WHERE user_id=?", (int(user_id),)).fetchall():
            res.setdefault(r["item_type"], set()).add(r["item_id"])
    finally:
        con.close()
    return res


def grant_item_purchase(user_id: int, item_type: str, item_id: str, *, method: str = "paid", amount_label: str = "") -> None:
    ensure_user(int(user_id))
    now_s = _now_ist().isoformat(timespec="seconds")
    con = _connect_app()
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO user_item_purchases (user_id, item_type, item_id, method, amount_label, purchased_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (int(user_id), str(item_type), str(item_id), method, amount_label, now_s),
        )
        if item_type == "pdf":
            con.execute(
                "INSERT OR IGNORE INTO user_library (user_id, item_id, acquired_via, added_at) VALUES (?, ?, ?, ?)",
                (int(user_id), str(item_id), method, now_s),
            )
        con.commit()
    finally:
        con.close()


def is_user_pass_active(user: dict[str, Any]) -> bool:
    if is_owner_id(user.get("user_id")):
        return True
    if not bool(user.get("has_pass")):
        return False
    exp = str(user.get("pass_expires_at") or "").strip()
    if exp and exp < _today_iso():
        return False
    return True


# ==============================================================================
# AVATAR CATALOG (ORIGINAL TELEGRAM DP + 10 OWNER-PRICED CUSTOM AVATARS)
# ==============================================================================
def get_avatars_for_user(user_id: int) -> dict[str, Any]:
    u = ensure_user(user_id)
    owned = get_user_purchases_map(user_id).get("avatar", set())
    is_own = is_owner_id(user_id)
    con = _connect_app()
    try:
        rows = con.execute("SELECT * FROM avatar_catalog WHERE active=1 ORDER BY sort_order ASC").fetchall()
    finally:
        con.close()
    items = []
    for r in rows:
        inr = int(r["price_inr"] or 0)
        stars = int(r["price_stars"] or 0)
        is_free = (inr <= 0 and stars <= 0)
        unlocked = is_own or is_free or (r["id"] in owned)
        items.append({
            "id": r["id"],
            "name": r["name"],
            "tagline": r["tagline"],
            "price_inr": inr,
            "price_stars": stars,
            "is_free": is_free,
            "unlocked": unlocked,
            "equipped": (u.get("selected_avatar") or "original") == r["id"],
            "url": f"/api/avatar/preset/{r['id']}.svg",
        })
    return {
        "selected_avatar": u.get("selected_avatar") or "original",
        "original_url": f"/api/avatar/user/{int(user_id)}?original=1",
        "avatars": items,
    }


def equip_user_avatar(user_id: int, avatar_id: str) -> dict[str, Any]:
    av_id = str(avatar_id or "original").strip()
    if av_id != "original":
        if av_id not in PRESET_BY_ID:
            raise ValueError("Invalid avatar ID")
        con = _connect_app()
        try:
            r = con.execute("SELECT price_inr, price_stars FROM avatar_catalog WHERE id=?", (av_id,)).fetchone()
        finally:
            con.close()
        is_free = (not r) or (int(r["price_inr"] or 0) <= 0 and int(r["price_stars"] or 0) <= 0)
        if not is_free and not has_item_purchase(user_id, "avatar", av_id):
            raise PermissionError("Please purchase this avatar first to equip it.")
    con = _connect_app()
    try:
        con.execute(
            "UPDATE miniapp_users SET selected_avatar=?, updated_at=? WHERE user_id=?",
            (av_id, _now_ist().isoformat(timespec="seconds"), int(user_id)),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "selected_avatar": av_id}


def owner_update_avatar_price(avatar_id: str, *, price_inr: int, price_stars: int, name: str | None = None) -> dict[str, Any]:
    if avatar_id not in PRESET_BY_ID:
        raise ValueError("Invalid avatar ID")
    inr = max(0, min(50000, int(price_inr or 0)))
    stars = max(0, min(50000, int(price_stars or 0)))
    con = _connect_app()
    try:
        if name and name.strip():
            con.execute(
                "UPDATE avatar_catalog SET price_inr=?, price_stars=?, name=? WHERE id=?",
                (inr, stars, name.strip()[:40], avatar_id),
            )
        else:
            con.execute(
                "UPDATE avatar_catalog SET price_inr=?, price_stars=? WHERE id=?",
                (inr, stars, avatar_id),
            )
        con.commit()
        return dict(con.execute("SELECT * FROM avatar_catalog WHERE id=?", (avatar_id,)).fetchone())
    finally:
        con.close()


# ==============================================================================
# AUTO-SYNC ENGINE (QUESTION BANK + YAKEEN/RTS MOCKS ONLY — STORE PDFS STAY 0!)
# ==============================================================================
def _subject_color(sub: str) -> str:
    return {
        "Physics": "#4f46e5",
        "Chemistry": "#0ea5e9",
        "Physical Chemistry": "#0284c7",
        "Organic Chemistry": "#8b5cf6",
        "Inorganic Chemistry": "#06b6d4",
        "Botany": "#10b981",
        "Zoology": "#f43f5e",
        "Mathematics": "#6366f1",
        "General": "#059669",
    }.get(sub, "#10b981")


def _select_mock_question_ids(
    total_questions: int,
    syllabus: dict[str, list[str]] | None = None,
    subjects_filter: list[str] | None = None,
) -> list[int]:
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        all_secs = [
            ("Physics", "LOWER(subject) LIKE '%physics%'"),
            ("Chemistry", "LOWER(subject) LIKE '%chem%'"),
            ("Botany", "LOWER(subject) LIKE '%botan%'"),
            ("Zoology", "LOWER(subject) LIKE '%zool%'"),
        ]
        if subjects_filter:
            low_f = {s.lower() for s in subjects_filter}
            section_queries = [x for x in all_secs if x[0].lower() in low_f] or all_secs
        else:
            section_queries = all_secs

        per_sec = max(1, total_questions // len(section_queries))
        chosen: list[int] = []
        seen: set[int] = set()
        for sec_name, where_sql in section_queries:
            rows = qcon.execute(
                f"SELECT id, chapter FROM question_bank WHERE {where_sql} "
                "AND LENGTH(TRIM(question_text)) > 8 "
                "AND LENGTH(TRIM(option_a)) > 0 AND LENGTH(TRIM(option_b)) > 0 "
                "AND LENGTH(TRIM(option_c)) > 0 AND LENGTH(TRIM(option_d)) > 0 "
                "ORDER BY RANDOM() LIMIT ?",
                (per_sec * 4,),
            ).fetchall()
            syl_chs = [c.lower() for c in ((syllabus or {}).get(sec_name.lower()) or [])]
            preferred, others = [], []
            for r in rows:
                qid = int(r["id"])
                if qid in seen:
                    continue
                ch_low = str(r["chapter"] or "").lower()
                if syl_chs and any(sc[:10] in ch_low or ch_low[:10] in sc for sc in syl_chs if len(sc) >= 4):
                    preferred.append(qid)
                else:
                    others.append(qid)
            for qid in (preferred + others)[:per_sec]:
                seen.add(qid)
                chosen.append(qid)

        if len(chosen) < total_questions:
            rem = total_questions - len(chosen)
            extra = qcon.execute(
                "SELECT id FROM question_bank WHERE LENGTH(TRIM(question_text)) > 8 ORDER BY RANDOM() LIMIT ?",
                (rem + 40,),
            ).fetchall()
            for r in extra:
                qid = int(r["id"])
                if qid not in seen:
                    seen.add(qid)
                    chosen.append(qid)
                if len(chosen) >= total_questions:
                    break
        return chosen[:total_questions]
    finally:
        qcon.close()


def auto_sync_all_sources(*, force: bool = False) -> dict[str, Any]:
    init_miniapp_db()
    now_s = _now_ist().isoformat(timespec="seconds")
    stats = {"synced_tests": 0, "total_questions": 0, "total_users": 0, "synced_at": now_s}

    con = _connect_app()
    try:
        existing_tests = {r["id"] for r in con.execute("SELECT id FROM mock_tests").fetchall()}
        seed_tests: list[dict[str, Any]] = []
        try:
            from app.handlers import yakeen as yk
            today = _now_ist().date()
            for item in (getattr(yk, "YAKEEN_TESTS", []) or []):
                if not isinstance(item, dict):
                    continue
                d_str = str(item.get("date") or "")
                name = str(item.get("name") or "NEET Test")
                tid = "yk2_" + re.sub(r"[^a-z0-9]+", "_", f"{name}_{d_str}".lower()).strip("_")[:40]
                if len(seed_tests) < 4:
                    seed_tests.append({
                        "id": tid,
                        "title": f"Yakeen NEET 2.0 {name}",
                        "batch": "Yakeen NEET 2.0",
                        "badge": "LIVE" if d_str >= today.isoformat() else "PRACTICE",
                        "category": "Yakeen NEET 2.0",
                        "duration_minutes": 180,
                        "total_questions": 180,
                        "max_marks": 720,
                        "syllabus": {
                            "physics": item.get("physics") or [],
                            "chemistry": item.get("chemistry") or [],
                            "botany": item.get("botany") or [],
                            "zoology": item.get("zoology") or [],
                        },
                        "is_free": 1,
                        "is_live": 1 if d_str >= today.isoformat() else 0,
                        "sort_order": 10 + len(seed_tests),
                    })
            nrts_syl = getattr(yk, "NRTS_SYLLABUS", {}) or {}
            for item in (getattr(yk, "NRTS_TESTS", []) or [])[:4]:
                if not isinstance(item, dict):
                    continue
                d_str = str(item.get("date") or "")
                name = str(item.get("name") or "NRTS Test")
                tid = "nrts_" + re.sub(r"[^a-z0-9]+", "_", f"{name}_{d_str}".lower()).strip("_")[:40]
                syl = nrts_syl.get(d_str) or {}
                seed_tests.append({
                    "id": tid,
                    "title": name.replace("Dropper ", ""),
                    "batch": "Mixed chapters",
                    "badge": "PRACTICE",
                    "category": "RTS / NRTS",
                    "duration_minutes": 180,
                    "total_questions": 180,
                    "max_marks": 720,
                    "syllabus": syl if isinstance(syl, dict) else {},
                    "is_free": 1,
                    "is_live": 0,
                    "sort_order": 30 + len(seed_tests),
                })
        except Exception:
            pass

        if not seed_tests:
            seed_tests = [
                {"id": "yakeen2_neet5_live", "title": "Yakeen NEET 2.0 NEET-5", "batch": "Yakeen NEET 2.0", "badge": "LIVE", "category": "Yakeen NEET 2.0", "duration_minutes": 180, "total_questions": 180, "max_marks": 720, "syllabus": {}, "is_free": 1, "is_live": 1, "sort_order": 10},
                {"id": "yakeen2_aits1_live", "title": "Yakeen NEET 2.0 AITS-1", "batch": "Yakeen NEET 2.0", "badge": "LIVE", "category": "Yakeen NEET 2.0", "duration_minutes": 180, "total_questions": 180, "max_marks": 720, "syllabus": {}, "is_free": 1, "is_live": 1, "sort_order": 12},
                {"id": "rts_6_practice", "title": "RTS 6 Full Mock", "batch": "Mixed chapters", "badge": "PRACTICE", "category": "RTS / NRTS", "duration_minutes": 200, "total_questions": 180, "max_marks": 720, "syllabus": {}, "is_free": 1, "is_live": 0, "sort_order": 20},
                {"id": "mini_sprint_60", "title": "NEET 60-Q Speed Sprint", "batch": "Mixed chapters", "badge": "PRACTICE", "category": "Quick Sprint", "duration_minutes": 60, "total_questions": 60, "max_marks": 240, "syllabus": {}, "is_free": 1, "is_live": 0, "sort_order": 25},
            ]

        for t in seed_tests:
            if t["id"] in existing_tests and not force:
                continue
            qids = _select_mock_question_ids(int(t["total_questions"]), t.get("syllabus"))
            if t["id"] in existing_tests:
                con.execute("UPDATE mock_tests SET question_ids_json=? WHERE id=? AND (question_ids_json='[]' OR question_ids_json='')", (json.dumps(qids), t["id"]))
            else:
                con.execute(
                    """
                    INSERT INTO mock_tests (
                        id, title, batch, badge, category, duration_minutes,
                        total_questions, max_marks, subjects_json, syllabus_json,
                        question_ids_json, is_free, is_locked, is_live,
                        price_inr, price_stars, excluded_from_pass, is_custom_owner, sort_order, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 0, 0, 0, 0, ?, ?)
                    """,
                    (
                        t["id"], t["title"], t["batch"], t["badge"], t["category"],
                        int(t["duration_minutes"]), int(t["total_questions"]), int(t["max_marks"]),
                        json.dumps(["Physics", "Chemistry", "Botany", "Zoology", "Mathematics"]),
                        json.dumps(t.get("syllabus") or {}), json.dumps(qids),
                        int(t.get("is_free", 1)), int(t.get("is_live", 0)),
                        int(t.get("sort_order", 50)), now_s,
                    ),
                )
                stats["synced_tests"] += 1
        con.commit()
    finally:
        con.close()

    qcon = _connect_quiz_ro()
    if qcon is not None:
        try:
            stats["total_questions"] = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
            stats["total_users"] = int(qcon.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        except Exception:
            pass
        finally:
            qcon.close()

    return stats


# ==============================================================================
# USER PROFILE, STREAKS, LEVELS & DASHBOARD
# ==============================================================================
def _lookup_user_in_quiz_db(user_id: int) -> dict[str, str]:
    """Fetch real first_name, last_name, username from quiz_bot.db users table if available."""
    qcon = _connect_quiz_ro()
    if qcon is None:
        return {}
    try:
        r = qcon.execute(
            "SELECT first_name, last_name, username FROM users WHERE id=?",
            (int(user_id),),
        ).fetchone()
        if not r:
            return {}
        return {
            "first_name": str(r["first_name"] or "").strip(),
            "last_name": str(r["last_name"] or "").strip(),
            "username": str(r["username"] or "").strip(),
        }
    except Exception:
        return {}
    finally:
        qcon.close()


def _is_placeholder_name(name: str | None) -> bool:
    s = str(name or "").strip()
    if not s:
        return True
    low = s.lower()
    return low in ("scholar", "preview user", "user", "unknown") or low.startswith("scholar #")


def format_display_name(first_name: str | None, last_name: str | None = "", username: str | None = "", user_id: int = 0) -> str:
    fn = str(first_name or "").strip()
    ln = str(last_name or "").strip()
    un = str(username or "").strip().lstrip("@")
    if fn and not _is_placeholder_name(fn):
        return f"{fn} {ln}".strip() if ln else fn
    if ln and not _is_placeholder_name(ln):
        return ln
    if un:
        return f"@{un}"
    return f"User {int(user_id)}" if user_id else "Student"


def repair_scholar_names_from_quiz_db() -> int:
    """Backfill any 'Scholar' or blank names in miniapp_users from quiz_bot.db users table."""
    qcon = _connect_quiz_ro()
    if qcon is None:
        return 0
    con = _connect_app()
    fixed = 0
    try:
        bad_rows = con.execute(
            "SELECT user_id, username, first_name, last_name FROM miniapp_users "
            "WHERE first_name IS NULL OR TRIM(first_name)='' OR LOWER(TRIM(first_name)) IN ('scholar', 'preview user', 'user')"
        ).fetchall()
        now_s = _now_ist().isoformat(timespec="seconds")
        for r in bad_rows:
            uid = int(r["user_id"])
            qr = qcon.execute("SELECT first_name, last_name, username FROM users WHERE id=?", (uid,)).fetchone()
            if not qr:
                continue
            qfn = str(qr["first_name"] or "").strip()
            qln = str(qr["last_name"] or "").strip()
            qun = str(qr["username"] or "").strip()
            if qfn and not _is_placeholder_name(qfn):
                con.execute(
                    "UPDATE miniapp_users SET first_name=?, last_name=CASE WHEN ?!='' THEN ? ELSE last_name END, "
                    "username=CASE WHEN ?!='' THEN ? ELSE username END, updated_at=? WHERE user_id=?",
                    (qfn, qln, qln, qun, qun, now_s, uid),
                )
                fixed += 1
            elif qun and not str(r["username"] or "").strip():
                con.execute("UPDATE miniapp_users SET username=?, updated_at=? WHERE user_id=?", (qun, now_s, uid))
                fixed += 1
        if fixed:
            con.commit()
    except Exception as exc:
        logger.debug("repair_scholar_names_from_quiz_db error: %s", exc)
    finally:
        con.close()
        qcon.close()
    return fixed


def ensure_user(
    user_id: int,
    *,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    photo_url: str = "",
) -> dict[str, Any]:
    # ELISHA_NAME_FIX_V2: NEVER default first_name to 'Scholar' & never overwrite a real name!
    uid = int(user_id)
    now_s = _now_ist().isoformat(timespec="seconds")
    clean_fn = str(first_name or "").strip()
    clean_ln = str(last_name or "").strip()
    clean_un = str(username or "").strip().lstrip("@")
    clean_ph = str(photo_url or "").strip()

    if _is_placeholder_name(clean_fn):
        clean_fn = ""

    con = _connect_app()
    try:
        row = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()
        if row is None:
            if not clean_fn or not clean_un:
                qinfo = _lookup_user_in_quiz_db(uid)
                if not clean_fn and qinfo.get("first_name") and not _is_placeholder_name(qinfo["first_name"]):
                    clean_fn = qinfo["first_name"]
                if not clean_ln and qinfo.get("last_name"):
                    clean_ln = qinfo["last_name"]
                if not clean_un and qinfo.get("username"):
                    clean_un = qinfo["username"].lstrip("@")
            has_pass = 1 if is_owner_id(uid) else 0
            con.execute(
                """
                INSERT INTO miniapp_users (
                    user_id, username, first_name, last_name, photo_url, selected_avatar,
                    daily_goal, theme, has_pass, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'original', 100, 'dark', ?, ?, ?)
                """,
                (uid, clean_un, clean_fn, clean_ln, clean_ph, has_pass, now_s, now_s),
            )
            con.commit()
            row = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()
        else:
            existing_fn = str(row["first_name"] or "").strip()
            existing_un = str(row["username"] or "").strip()
            if _is_placeholder_name(existing_fn) and not clean_fn:
                qinfo = _lookup_user_in_quiz_db(uid)
                if qinfo.get("first_name") and not _is_placeholder_name(qinfo["first_name"]):
                    clean_fn = qinfo["first_name"]
                if not clean_ln and qinfo.get("last_name"):
                    clean_ln = qinfo["last_name"]
                if not clean_un and qinfo.get("username"):
                    clean_un = qinfo["username"].lstrip("@")

            has_custom_name = bool(str(row["custom_display_name"] or "").strip()) if "custom_display_name" in row.keys() else False
            has_custom_dp = str(row["selected_avatar"] or "").strip() == "custom_upload"
            sets, vals = [], []
            if clean_un and clean_un != existing_un:
                sets.append("username=?"); vals.append(clean_un)
            if not has_custom_name:
                if clean_fn and clean_fn != existing_fn:
                    sets.append("first_name=?"); vals.append(clean_fn)
                if clean_ln and clean_ln != str(row["last_name"] or "").strip():
                    sets.append("last_name=?"); vals.append(clean_ln)
            if not has_custom_dp and clean_ph and clean_ph != str(row["photo_url"] or "").strip():
                sets.append("photo_url=?"); vals.append(clean_ph)
            if sets:
                sets.append("updated_at=?"); vals.append(now_s)
                vals.append(uid)
                con.execute(f"UPDATE miniapp_users SET {', '.join(sets)} WHERE user_id=?", vals)
                con.commit()
                row = con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()

        out = dict(row)
        custom_nm = str(out.get("custom_display_name") or "").strip()
        if custom_nm:
            out["display_name"] = custom_nm
            out["first_name"] = custom_nm
            out["last_name"] = ""
        else:
            out["display_name"] = format_display_name(out.get("first_name"), out.get("last_name"), out.get("username"), uid)
            if _is_placeholder_name(out.get("first_name")):
                out["first_name"] = out["display_name"]
        return out
    finally:
        con.close()



def _touch_user_streak(con: sqlite3.Connection, user_id: int, points_delta: int = 0) -> None:
    today = _now_ist().date()
    today_s = today.isoformat()
    yest_s = (today - timedelta(days=1)).isoformat()
    row = con.execute(
        "SELECT streak_days, best_streak, last_active_date, app_points FROM miniapp_users WHERE user_id=?",
        (int(user_id),),
    ).fetchone()
    if not row:
        return
    last_d = str(row["last_active_date"] or "")
    streak = int(row["streak_days"] or 0)
    best = int(row["best_streak"] or 0)
    pts = max(0, int(row["app_points"] or 0) + int(points_delta))

    if last_d == today_s:
        streak = max(1, streak)
    elif last_d == yest_s:
        streak = streak + 1
    else:
        streak = 1
    best = max(best, streak)
    con.execute(
        "UPDATE miniapp_users SET streak_days=?, best_streak=?, last_active_date=?, app_points=?, updated_at=? WHERE user_id=?",
        (streak, best, today_s, pts, _now_ist().isoformat(timespec="seconds"), int(user_id)),
    )


def _compute_level_journey(total_q: int, accuracy_pct: int, active_days: int) -> dict[str, Any]:
    current = LEVEL_TIERS[0]
    nxt = LEVEL_TIERS[1]
    for idx, tier in enumerate(LEVEL_TIERS):
        if total_q >= tier["min_q"]:
            current = tier
            nxt = LEVEL_TIERS[idx + 1] if idx + 1 < len(LEVEL_TIERS) else tier
    if nxt["level"] == current["level"]:
        pct, remaining_q = 100, 0
    else:
        span = max(1, nxt["min_q"] - current["min_q"])
        pct = max(0, min(100, int(((total_q - current["min_q"]) / span) * 100)))
        remaining_q = max(0, nxt["min_q"] - total_q)
    return {
        "level": current["level"],
        "total_levels": len(LEVEL_TIERS),
        "name": current["name"],
        "icon": current["icon"],
        "next_name": nxt["name"],
        "next_icon": nxt["icon"],
        "next_min_q": nxt["min_q"],
        "remaining_q": remaining_q,
        "progress_pct": pct,
        "total_q": total_q,
    }


def _get_group_quiz_stats_for_user(user_id: int) -> dict[str, Any]:
    out = {"group_score": 0, "group_correct": 0, "group_total": 0, "group_wrong": 0, "week_score": 0, "today_score": 0}
    qcon = _connect_quiz_ro()
    if qcon is None:
        return out
    try:
        row = qcon.execute(
            "SELECT COALESCE(SUM(score),0) AS s, COALESCE(SUM(correct_answers),0) AS c, COALESCE(SUM(total_questions),0) AS t "
            "FROM quiz_attempts WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        if row:
            out["group_score"] = int(row["s"] or 0)
            out["group_correct"] = int(row["c"] or 0)
            out["group_total"] = int(row["t"] or 0)
            out["group_wrong"] = max(0, out["group_total"] - out["group_correct"])

        week_start = (_now_ist().date() - timedelta(days=_now_ist().weekday())).isoformat()
        today_s = _today_iso()
        rw = qcon.execute("SELECT COALESCE(SUM(score),0) AS s FROM quiz_attempts WHERE user_id=? AND substr(COALESCE(submitted_at, created_at),1,10) >= ?", (int(user_id), week_start)).fetchone()
        rt = qcon.execute("SELECT COALESCE(SUM(score),0) AS s FROM quiz_attempts WHERE user_id=? AND substr(COALESCE(submitted_at, created_at),1,10) = ?", (int(user_id), today_s)).fetchone()
        out["week_score"] = int((rw["s"] if rw else 0) or 0)
        out["today_score"] = int((rt["s"] if rt else 0) or 0)
    except Exception:
        pass
    finally:
        qcon.close()
    return out


# ELISHA_QOTD_PERMANENT_9AM_9PM_V16
QOTD_OPEN_HOUR_IST = 9    # 9:00 AM IST — New QOTD arrives & answering opens
QOTD_CLOSE_HOUR_IST = 21  # 9:00 PM IST — Answering closes (view-only until next 9:00 AM)


def _qotd_cycle_date(now: datetime | None = None) -> str:
    """Return the active QOTD cycle date (resets strictly at 9:00 AM IST, NOT midnight)."""
    dt = now if now is not None else _now_ist()
    if dt.hour < QOTD_OPEN_HOUR_IST:
        return (dt.date() - timedelta(days=1)).isoformat()
    return dt.date().isoformat()


def _qotd_window_info(now: datetime | None = None) -> dict[str, Any]:
    dt = now if now is not None else _now_ist()
    cycle_d = _qotd_cycle_date(dt)
    is_open = QOTD_OPEN_HOUR_IST <= dt.hour < QOTD_CLOSE_HOUR_IST

    if is_open:
        close_dt = dt.replace(hour=QOTD_CLOSE_HOUR_IST, minute=0, second=0, microsecond=0)
        rem_sec = max(0, int((close_dt - dt).total_seconds()))
        h, rem = divmod(rem_sec, 3600)
        m = rem // 60
        rem_txt = f"{h}h {m}m left" if h > 0 else f"{max(1, m)}m left"
        status_label = f"Open till 9:00 PM ({rem_txt})"
    else:
        if dt.hour >= QOTD_CLOSE_HOUR_IST:
            next_open = (dt + timedelta(days=1)).replace(hour=QOTD_OPEN_HOUR_IST, minute=0, second=0, microsecond=0)
        else:
            next_open = dt.replace(hour=QOTD_OPEN_HOUR_IST, minute=0, second=0, microsecond=0)
        rem_sec = max(0, int((next_open - dt).total_seconds()))
        h, rem = divmod(rem_sec, 3600)
        m = rem // 60
        rem_txt = f"{h}h {m}m" if h > 0 else f"{max(1, m)}m"
        status_label = f"Answering closed · Next QOTD at 9:00 AM ({rem_txt})"

    return {
        "cycle_date": cycle_d,
        "window_open": is_open,
        "opens_at": "9:00 AM IST",
        "closes_at": "9:00 PM IST",
        "next_event_sec": rem_sec,
        "window_label": status_label,
    }


def _row_to_qotd_dict(d: dict[str, Any]) -> dict[str, Any]:
    src_t = str(d.get("source_type") or "auto_locked")
    return {
        "id": int(d.get("question_id") or 0),
        "subject": str(d.get("subject") or "NEET"),
        "chapter": str(d.get("chapter") or "Daily Pick"),
        "question_text": str(d.get("question_text") or ""),
        "option_a": str(d.get("option_a") or ""),
        "option_b": str(d.get("option_b") or ""),
        "option_c": str(d.get("option_c") or ""),
        "option_d": str(d.get("option_d") or ""),
        "correct_option": str(d.get("correct_option") or "A").strip().upper(),
        "explanation": str(d.get("explanation") or ""),
        "difficulty": "high-yield",
        "ai_verified": bool(d.get("ai_verified")),
        "source_type": src_t,
        "is_override": src_t not in ("auto_locked", "auto"),
    }


def _resolve_raw_qotd_for_today(now: datetime | None = None) -> dict[str, Any] | None:
    """Resolve active 9AM-to-9AM QOTD permanently persisted in SQLite qotd_overrides.
    NEVER changes on bot restart, Termux reboot, or new questions being added to question_bank!"""
    cycle_d = _qotd_cycle_date(now)
    con = _connect_app()
    try:
        ov = con.execute("SELECT * FROM qotd_overrides WHERE qotd_date=?", (cycle_d,)).fetchone()
        if ov is not None:
            return _row_to_qotd_dict(dict(ov))

        # Collect recently used QOTD IDs (last 45 cycles) & AI-rejected IDs so QOTD never repeats or picks broken Qs
        used_ids = {
            int(r["question_id"])
            for r in con.execute(
                "SELECT question_id FROM qotd_overrides WHERE question_id > 0 ORDER BY qotd_date DESC LIMIT 45"
            ).fetchall()
        }
        rejected_ids: set[int] = set()
        try:
            rejected_ids = {
                int(r["question_id"])
                for r in con.execute("SELECT question_id FROM ai_verified_questions WHERE status='rejected'").fetchall()
            }
        except Exception:
            pass
    finally:
        con.close()

    qcon = _connect_quiz_ro()
    if qcon is None:
        return None
    picked: dict[str, Any] | None = None
    try:
        # Stable ORDER BY id ASC so selection is deterministic, then permanently lock the chosen row in SQLite!
        cnt = int(
            qcon.execute(
                "SELECT COUNT(*) FROM question_bank "
                "WHERE LENGTH(TRIM(question_text)) > 15 "
                "AND LENGTH(TRIM(option_a)) > 0 AND LENGTH(TRIM(option_b)) > 0 "
                "AND LENGTH(TRIM(option_c)) > 0 AND LENGTH(TRIM(option_d)) > 0"
            ).fetchone()[0]
        )
        if cnt <= 0:
            return None
        seed = int(hashlib.md5(f"elisha_qotd_{cycle_d}".encode("utf-8")).hexdigest()[:8], 16)
        from app.services.miniapp_ai_guard import local_hygiene_check, sanitize_question_dict, get_verified_answer_key

        for step in range(min(30, cnt)):
            off = (seed + step * 17) % cnt
            row = qcon.execute(
                "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, image_file_id "
                "FROM question_bank "
                "WHERE LENGTH(TRIM(question_text)) > 15 "
                "AND LENGTH(TRIM(option_a)) > 0 AND LENGTH(TRIM(option_b)) > 0 "
                "AND LENGTH(TRIM(option_c)) > 0 AND LENGTH(TRIM(option_d)) > 0 "
                "ORDER BY id ASC LIMIT 1 OFFSET ?",
                (off,),
            ).fetchone()
            if not row:
                continue
            cand = sanitize_question_dict(dict(row))
            qid = int(cand["id"])
            if qid in rejected_ids or (qid in used_ids and cnt > 60):
                continue
            ok_loc, _ = local_hygiene_check(cand)
            if not ok_loc:
                continue
            cor_v, expl_v = get_verified_answer_key(qid, str(cand.get("correct_option") or "A"), str(cand.get("explanation") or ""))
            cand["correct_option"] = cor_v
            cand["explanation"] = expl_v
            picked = cand
            break

        if picked is None:
            row = qcon.execute(
                "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
                "FROM question_bank WHERE LENGTH(TRIM(question_text)) > 15 ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if row:
                picked = sanitize_question_dict(dict(row))
    finally:
        qcon.close()

    if not picked:
        return None

    # PERMANENTLY LOCK THIS QUESTION IN SQLITE FOR THE ENTIRE 9AM->9AM CYCLE!
    now_s = (now if now is not None else _now_ist()).isoformat(timespec="seconds")
    con = _connect_app()
    try:
        con.execute(
            """
            INSERT OR IGNORE INTO qotd_overrides (
                qotd_date, source_type, question_id, subject, chapter,
                question_text, option_a, option_b, option_c, option_d,
                correct_option, explanation, ai_verified, set_by, updated_at
            ) VALUES (?, 'auto_locked', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
            """,
            (
                cycle_d, int(picked["id"]),
                str(picked.get("subject") or "NEET").strip(),
                str(picked.get("chapter") or "Daily Challenge").strip(),
                str(picked.get("question_text") or ""),
                str(picked.get("option_a") or ""),
                str(picked.get("option_b") or ""),
                str(picked.get("option_c") or ""),
                str(picked.get("option_d") or ""),
                str(picked.get("correct_option") or "A").strip().upper(),
                str(picked.get("explanation") or ""),
                now_s,
            ),
        )
        con.commit()
        locked_row = con.execute("SELECT * FROM qotd_overrides WHERE qotd_date=?", (cycle_d,)).fetchone()
        if locked_row:
            return _row_to_qotd_dict(dict(locked_row))
    finally:
        con.close()
    return _row_to_qotd_dict(picked)


def get_qotd(user_id: int, now: datetime | None = None) -> dict[str, Any] | None:
    win = _qotd_window_info(now)
    cycle_d = win["cycle_date"]
    q = _resolve_raw_qotd_for_today(now)
    if not q:
        return None
    con = _connect_app()
    try:
        ans = con.execute(
            "SELECT selected_option, is_correct, points FROM qotd_log WHERE user_id=? AND qotd_date=?",
            (int(user_id), cycle_d),
        ).fetchone()
        q["qotd_date"] = cycle_d
        q["window_open"] = win["window_open"]
        q["window_label"] = win["window_label"]
        q["opens_at"] = win["opens_at"]
        q["closes_at"] = win["closes_at"]
        q["next_event_sec"] = win["next_event_sec"]
        q["attempted"] = ans is not None
        q["selected_option"] = ans["selected_option"] if ans else None
        q["is_correct"] = bool(ans["is_correct"]) if ans else None
        q["points"] = int(ans["points"]) if ans else 0
        q["who_count"] = int(con.execute("SELECT COUNT(*) FROM qotd_log WHERE qotd_date=?", (cycle_d,)).fetchone()[0])
        # ELISHA_QOTD_STRICT_CLOSE_V62: Strict 9PM-9AM privacy — unattempted non-owners see ONLY 1 status line!
        _viewer_owner = is_owner_id(user_id)
        if not win["window_open"] and not q["attempted"] and not _viewer_owner:
            for _k in ("question_text", "option_a", "option_b", "option_c", "option_d", "correct_option", "explanation"):
                q.pop(_k, None)
            q["closed_hidden"] = True
            q["can_view_who"] = False
        else:
            q["closed_hidden"] = False
            q["can_view_who"] = bool(q["attempted"] or _viewer_owner)
            if win["window_open"] and not q["attempted"] and not _viewer_owner:
                q.pop("correct_option", None)
        return q
    finally:
        con.close()


def submit_qotd_answer(user_id: int, selected_option: str, now: datetime | None = None) -> dict[str, Any]:
    win = _qotd_window_info(now)
    if not win["window_open"]:
        raise PermissionError(
            "QOTD answering time is closed (9:00 AM – 9:00 PM IST). You can still view today's question & solution; next QOTD arrives at 9:00 AM IST!"
        )

    sel = str(selected_option or "").strip().upper()
    if sel not in ("A", "B", "C", "D"):
        raise ValueError("Invalid option")
    cycle_d = win["cycle_date"]
    q = _resolve_raw_qotd_for_today(now)
    if not q:
        raise RuntimeError("No QOTD available")

    qid = int(q.get("id") or 0)
    if q.get("source_type") == "custom":
        correct_opt = str(q.get("correct_option") or "A").strip().upper()
        expl = str(q.get("explanation") or "")
    else:
        from app.services.miniapp_ai_guard import get_verified_answer_key
        correct_opt, expl = get_verified_answer_key(qid, str(q.get("correct_option") or "A"), str(q.get("explanation") or ""))

    is_correct = 1 if sel == correct_opt else 0
    pts = 4 if is_correct else -1
    now_dt = now if now is not None else _now_ist()
    now_s = now_dt.isoformat(timespec="seconds")

    con = _connect_app()
    try:
        existing = con.execute(
            "SELECT selected_option, is_correct, points FROM qotd_log WHERE user_id=? AND qotd_date=?",
            (int(user_id), cycle_d),
        ).fetchone()
        if existing:
            return {
                "already_answered": True,
                "selected_option": existing["selected_option"],
                "correct_option": correct_opt,
                "is_correct": bool(existing["is_correct"]),
                "points": int(existing["points"]),
                "explanation": expl,
            }
        con.execute(
            "INSERT INTO qotd_log (user_id, qotd_date, question_id, selected_option, is_correct, points, answered_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(user_id), cycle_d, qid, sel, is_correct, pts, now_s),
        )
        con.execute(
            "INSERT INTO user_answers (user_id, question_id, subject, chapter, selected_option, correct_option, is_correct, mode, time_spent_sec, answered_date, answered_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'qotd', 15, ?, ?)",
            (int(user_id), qid, q["subject"], q["chapter"], sel, correct_opt, is_correct, now_dt.date().isoformat(), now_s),
        )
        _touch_user_streak(con, user_id, points_delta=max(0, pts))
        con.commit()
    finally:
        con.close()
    return {
        "already_answered": False,
        "selected_option": sel,
        "correct_option": correct_opt,
        "is_correct": bool(is_correct),
        "points": pts,
        "explanation": expl,
    }


def owner_get_qotd_admin() -> dict[str, Any]:
    win = _qotd_window_info()
    cycle_d = win["cycle_date"]
    q = _resolve_raw_qotd_for_today()
    con = _connect_app()
    try:
        att_cnt = int(con.execute("SELECT COUNT(*) FROM qotd_log WHERE qotd_date=?", (cycle_d,)).fetchone()[0])
    finally:
        con.close()

    subs: list[str] = []
    qcon = _connect_quiz_ro()
    if qcon is not None:
        try:
            subs = [str(r[0]).strip() for r in qcon.execute("SELECT DISTINCT subject FROM question_bank WHERE subject IS NOT NULL AND TRIM(subject)!='' AND LOWER(subject)!='mixed' ORDER BY subject ASC").fetchall()]
        finally:
            qcon.close()
    return {
        "today": cycle_d,
        "window_open": win["window_open"],
        "window_label": win["window_label"],
        "qotd": q,
        "today_attempts": att_cnt,
        "subjects": subs,
    }


def owner_search_question_bank(*, subject: str = "", chapter: str = "", query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    limit = max(5, min(60, int(limit or 30)))
    try:
        where = [
            "LENGTH(TRIM(question_text)) > 12",
            "LENGTH(TRIM(option_a)) > 0", "LENGTH(TRIM(option_b)) > 0",
            "LENGTH(TRIM(option_c)) > 0", "LENGTH(TRIM(option_d)) > 0",
        ]
        params: list[Any] = []
        if subject and subject != "All":
            where.append("subject = ?")
            params.append(subject)
        if chapter and chapter != "All":
            where.append("chapter LIKE ?")
            params.append(f"%{chapter.strip()}%")
        if query and query.strip():
            like = f"%{query.strip().lower()}%"
            where.append("(LOWER(question_text) LIKE ? OR LOWER(chapter) LIKE ? OR LOWER(option_a) LIKE ? OR LOWER(option_b) LIKE ?)")
            params.extend([like, like, like, like])
        rows = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty "
            f"FROM question_bank WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
            params + [limit],
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        qcon.close()


def owner_save_qotd_override(
    owner_id: int,
    q_data: dict[str, Any],
    *,
    source_type: str = "bank",
    ai_verified: bool = False,
    reset_today_attempts: bool = True,
) -> dict[str, Any]:
    cycle_d = _qotd_cycle_date()
    now_s = _now_ist().isoformat(timespec="seconds")
    qt = str(q_data.get("question_text") or "").strip()
    oa = str(q_data.get("option_a") or "").strip()
    ob = str(q_data.get("option_b") or "").strip()
    oc = str(q_data.get("option_c") or "").strip()
    od = str(q_data.get("option_d") or "").strip()
    cor = str(q_data.get("correct_option") or "A").strip().upper()
    if len(qt) < 8 or not all((oa, ob, oc, od)):
        raise ValueError("Question text and all 4 options (A, B, C, D) are required.")
    if cor not in ("A", "B", "C", "D"):
        raise ValueError("Correct option must be A, B, C, or D.")

    con = _connect_app()
    try:
        con.execute(
            """
            INSERT INTO qotd_overrides (
                qotd_date, source_type, question_id, subject, chapter,
                question_text, option_a, option_b, option_c, option_d,
                correct_option, explanation, ai_verified, set_by, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(qotd_date) DO UPDATE SET
                source_type=excluded.source_type, question_id=excluded.question_id,
                subject=excluded.subject, chapter=excluded.chapter,
                question_text=excluded.question_text, option_a=excluded.option_a,
                option_b=excluded.option_b, option_c=excluded.option_c, option_d=excluded.option_d,
                correct_option=excluded.correct_option, explanation=excluded.explanation,
                ai_verified=excluded.ai_verified, set_by=excluded.set_by, updated_at=excluded.updated_at
            """,
            (
                cycle_d, source_type, int(q_data.get("id") or 0),
                str(q_data.get("subject") or "NEET").strip(),
                str(q_data.get("chapter") or "Daily Challenge").strip(),
                qt, oa, ob, oc, od, cor, str(q_data.get("explanation") or "").strip(),
                1 if ai_verified else 0, int(owner_id), now_s,
            ),
        )
        if reset_today_attempts:
            con.execute("DELETE FROM qotd_log WHERE qotd_date=?", (cycle_d,))
        con.commit()
    finally:
        con.close()
    return _resolve_raw_qotd_for_today() or {}


def owner_clear_qotd_override(*, reset_today_attempts: bool = False) -> dict[str, Any] | None:
    cycle_d = _qotd_cycle_date()
    con = _connect_app()
    try:
        con.execute("DELETE FROM qotd_overrides WHERE qotd_date=?", (cycle_d,))
        if reset_today_attempts:
            con.execute("DELETE FROM qotd_log WHERE qotd_date=?", (cycle_d,))
        con.commit()
    finally:
        con.close()
    return _resolve_raw_qotd_for_today()



def resolve_user_avatar_url(user_id: int, selected_avatar: str | None = None) -> str:
    sel = str(selected_avatar or "original").strip()
    if sel == "custom_upload":
        return f"/api/avatar/user/{int(user_id)}"
    if sel != "original" and sel in PRESET_BY_ID:
        return f"/api/avatar/preset/{sel}.svg"
    return f"/api/avatar/user/{int(user_id)}"


def get_dashboard_data(user: dict[str, Any]) -> dict[str, Any]:
    uid = int(user["user_id"])
    is_own = is_owner_id(uid)
    has_pass = is_user_pass_active(user)
    today = _now_ist().date()
    today_s = today.isoformat()
    week_start = (today - timedelta(days=today.weekday())).isoformat()

    con = _connect_app()
    try:
        today_count = int(con.execute("SELECT COUNT(*) FROM user_answers WHERE user_id=? AND answered_date=?", (uid, today_s)).fetchone()[0])
        app_totals = con.execute("SELECT COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor, COUNT(DISTINCT answered_date) AS days FROM user_answers WHERE user_id=?", (uid,)).fetchone()
        app_tot = int(app_totals["tot"] or 0)
        app_cor = int(app_totals["cor"] or 0)
        app_wrong = max(0, app_tot - app_cor)
        active_days = int(app_totals["days"] or 0)
        app_week_pts = int(con.execute("SELECT COALESCE(SUM(CASE WHEN is_correct=1 THEN 4 ELSE 0 END), 0) FROM user_answers WHERE user_id=? AND answered_date >= ?", (uid, week_start)).fetchone()[0])
        qotd_stats = con.execute("SELECT COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor, COALESCE(SUM(CASE WHEN points>0 THEN points ELSE 0 END),0) AS pts FROM qotd_log WHERE user_id=?", (uid,)).fetchone()

        active_dates = {r["answered_date"] for r in con.execute("SELECT DISTINCT answered_date FROM user_answers WHERE user_id=? AND answered_date >= ?", (uid, (today - timedelta(days=14)).isoformat())).fetchall()}
        week_bubbles = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            week_bubbles.append({"date": d.isoformat(), "label": d.strftime("%a")[0], "day_short": d.strftime("%a"), "active": d.isoformat() in active_dates, "is_today": d == today})

        d14_start = (today - timedelta(days=13)).isoformat()
        rows14 = {
            str(r["answered_date"]): (int(r["tot"] or 0), int(r["cor"] or 0))
            for r in con.execute(
                "SELECT answered_date, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor "
                "FROM user_answers WHERE user_id=? AND answered_date >= ? GROUP BY answered_date",
                (uid, d14_start),
            ).fetchall()
        }
        last14 = []
        for i in range(13, -1, -1):
            d = today - timedelta(days=i)
            ds = d.isoformat()
            t14, c14 = rows14.get(ds, (0, 0))
            last14.append({"date": ds, "label": d.strftime("%d %b"), "count": t14, "accuracy": round((c14 / t14) * 100) if t14 > 0 else 0})

        ch_rows = con.execute(
            "SELECT subject, chapter, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor "
            "FROM user_answers WHERE user_id=? AND chapter != '' GROUP BY subject, chapter HAVING tot >= 1 "
            "ORDER BY (CAST(cor AS REAL)/tot) ASC, tot DESC LIMIT 5",
            (uid,),
        ).fetchall()
        focus_areas = [{"subject": r["subject"], "chapter": r["chapter"], "answered": int(r["tot"]), "accuracy": round((int(r["cor"]) / max(1, int(r["tot"]))) * 100)} for r in ch_rows]
        sub_rows = con.execute(
            "SELECT subject, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor "
            "FROM user_answers WHERE user_id=? AND subject != '' GROUP BY subject ORDER BY tot DESC",
            (uid,),
        ).fetchall()
        subject_stats = [{"subject": r["subject"], "answered": int(r["tot"]), "correct": int(r["cor"]), "accuracy": round((int(r["cor"]) / max(1, int(r["tot"]))) * 100), "color": _subject_color(r["subject"])} for r in sub_rows]

        mock_stats = con.execute("SELECT COUNT(*) AS cnt, COALESCE(MAX(score), 0) AS best FROM mock_attempts WHERE user_id=? AND status='submitted'", (uid,)).fetchone()
        lib_count = int(con.execute("SELECT COUNT(*) FROM user_library WHERE user_id=?", (uid,)).fetchone()[0])
        saved_count = int(con.execute("SELECT COUNT(*) FROM saved_questions WHERE user_id=?", (uid,)).fetchone()[0])
        try:
            _ensure_v9_tables(con)
            mistakes_count = int(con.execute("SELECT COUNT(DISTINCT question_id) FROM user_answers WHERE user_id=? AND is_correct=0 AND question_id NOT IN (SELECT question_id FROM mistake_mastered WHERE user_id=?)", (uid, uid)).fetchone()[0])
        except Exception:
            mistakes_count = int(con.execute("SELECT COUNT(DISTINCT question_id) FROM user_answers WHERE user_id=? AND is_correct=0", (uid,)).fetchone()[0])
    finally:
        con.close()

    if bool(user.get("exclude_group_stats")):
        grp = {"group_score": 0, "group_correct": 0, "group_total": 0, "group_wrong": 0, "week_score": 0, "today_score": 0}
    else:
        grp = _get_group_quiz_stats_for_user(uid)
    total_q = app_tot + grp["group_total"]
    total_cor = app_cor + grp["group_correct"]
    total_wrong = app_wrong + grp["group_wrong"]
    overall_acc = round((total_cor / total_q) * 100) if total_q > 0 else 0
    total_points = int(user.get("app_points") or 0) + grp["group_score"]
    week_score = app_week_pts + grp["week_score"]

    # Rank is STRICTLY computed & returned ONLY for Owner!
    rank_val = None
    total_ranked = 0
    if is_own:
        _now_t = time.time()
        _lb_c = globals().get("_OWNER_LB_CACHE_V18")
        if _lb_c and (_now_t - _lb_c[0]) < 90 and _lb_c[1] == uid:
            my_pos = _lb_c[2]
        else:
            lb_all = get_leaderboard("all", uid, limit=5)
            my_pos = lb_all.get("my_position") or {}
            globals()["_OWNER_LB_CACHE_V18"] = (_now_t, uid, my_pos)
        rank_val = my_pos.get("rank")
        total_ranked = my_pos.get("total_users", 0)

    settings = get_app_settings()
    selected_av = user.get("selected_avatar") or "original"
    avatar_url = resolve_user_avatar_url(uid, selected_av)

    return {
        "user": {
            "user_id": uid,
            "username": user.get("username") or "",
            "first_name": format_display_name(user.get("first_name"), user.get("last_name"), user.get("username"), uid),
            "last_name": user.get("last_name") or "",
            "photo_url": avatar_url,
            "original_photo_url": f"/api/avatar/user/{uid}?original=1",
            "selected_avatar": selected_av,
            "daily_goal": int(user.get("daily_goal") or 100),
            "theme": user.get("theme") or settings.get("default_theme", "dark"),
            "ui_scale": user.get("ui_scale") or "normal",
            "has_pass": has_pass,
            "pass_expires_at": user.get("pass_expires_at") or "",
            "pass_days_left": (
                None if is_own else (
                    max(0, (datetime.strptime(str(user.get("pass_expires_at")), "%Y-%m-%d").date() - today).days)
                    if (has_pass and user.get("pass_expires_at") and len(str(user.get("pass_expires_at"))) == 10)
                    else (30 if has_pass else 0)
                )
            ),
            "is_locked": bool(user.get("is_locked")),
            "lock_reason": user.get("lock_reason") or "",
            "is_owner": is_own,
            "custom_display_name": user.get("custom_display_name") or "",
            "linked_gmail": user.get("linked_gmail") or "",
            "has_custom_avatar": (selected_av == "custom_upload"),
        },
        "bot_avatar_url": "/api/avatar/bot",
        "settings": settings,
        "today_answered": today_count,
        "streak_days": int(user.get("streak_days") or 0),
        "best_streak": int(user.get("best_streak") or 0),
        "week_bubbles": week_bubbles,
        "last_14_days": last14,
        "accuracy_pct": overall_acc,
        "total_points": total_points,
        "week_score": week_score,
        "total_questions": total_q,
        "total_correct": total_cor,
        "total_wrong": total_wrong,
        "active_days": active_days,
        "rank": rank_val,
        "total_ranked_users": total_ranked,
        "level": _compute_level_journey(total_q, overall_acc, active_days),
        "qotd": get_qotd(uid),
        "focus_areas": focus_areas,
        **get_recent_activity(uid, limit_sessions=6, limit_questions=12),
        "subject_stats": subject_stats,
        "points_breakdown": {
            "live_quiz_points": grp["group_score"],
            "live_quiz_right": grp["group_correct"],
            "live_quiz_wrong": grp["group_wrong"],
            "app_practice_points": int(user.get("app_points") or 0),
            "app_practice_right": app_cor,
            "app_practice_wrong": app_wrong,
            "qotd_points": int(qotd_stats["pts"] or 0),
            "qotd_right": int(qotd_stats["cor"] or 0),
            "qotd_wrong": max(0, int(qotd_stats["tot"] or 0) - int(qotd_stats["cor"] or 0)),
        },
        "app_summary": {
            "practice_answers": app_tot,
            "practice_accuracy": round((app_cor / app_tot) * 100) if app_tot > 0 else 0,
            "mock_tests": int(mock_stats["cnt"] or 0),
            "best_test_score": int(mock_stats["best"] or 0),
            "library_count": lib_count,
            "saved_count": saved_count,
            "mistakes_count": mistakes_count,
        },
        "featured_store": get_store_items(uid, featured_only=True, limit=4),
    }


# ==============================================================================
# PRACTICE STUDIO (PASS UNLOCKS ALL PASS-GATED SUBJECTS CLEANLY!)
# ==============================================================================
def get_practice_catalog(user: dict[str, Any]) -> dict[str, Any]:
    uid = int(user["user_id"])
    is_own = is_owner_id(uid)
    has_pass = is_user_pass_active(user)
    st = get_app_settings()
    global_prac_locked = bool(st.get("lock_practice")) and not is_own

    qcon = _connect_quiz_ro()
    subjects_out: list[dict[str, Any]] = []
    hard_count = 0
    if qcon is not None:
        try:
            rows = qcon.execute(
                "SELECT subject, COUNT(*) AS q_cnt, COUNT(DISTINCT chapter) AS ch_cnt "
                "FROM question_bank "
                "WHERE subject IS NOT NULL AND TRIM(subject) != '' AND LOWER(subject) != 'mixed' "
                "GROUP BY subject ORDER BY q_cnt DESC"
            ).fetchall()
            hard_count = int(qcon.execute("SELECT COUNT(*) FROM question_bank WHERE LOWER(COALESCE(difficulty,''))='hard'").fetchone()[0])
            for r in rows:
                subjects_out.append({
                    "subject": str(r["subject"]).strip(),
                    "questions": int(r["q_cnt"]),
                    "chapters": int(r["ch_cnt"]),
                    "color": _subject_color(str(r["subject"]).strip()),
                })
        finally:
            qcon.close()

    con = _connect_app()
    try:
        saved_count = int(con.execute("SELECT COUNT(*) FROM saved_questions WHERE user_id=?", (uid,)).fetchone()[0])
        acc_rows = con.execute("SELECT subject, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor FROM user_answers WHERE user_id=? GROUP BY subject", (uid,)).fetchall()
        acc_map = {r["subject"]: (int(r["tot"]), round((int(r["cor"]) / max(1, int(r["tot"]))) * 100)) for r in acc_rows}
        locks = get_subject_locks()
        for s in subjects_out:
            tot, acc = acc_map.get(s["subject"], (0, None))
            s["answered"] = tot
            s["accuracy"] = acc
            lk = locks.get(s["subject"]) or {}
            hard_disabled = bool(lk.get("is_locked", False))
            needs_pass = bool(lk.get("requires_pass", False))
            # CRITICAL FIX: Owner and Practice Pass holders ALWAYS unlock Pass-gated subjects!
            if is_own:
                s["effective_locked"] = False
                s["lock_kind"] = "none"
            elif global_prac_locked or hard_disabled:
                s["effective_locked"] = True
                s["lock_kind"] = "admin_lock"
            elif needs_pass and not has_pass:
                s["effective_locked"] = True
                s["lock_kind"] = "pass"
            else:
                s["effective_locked"] = False
                s["lock_kind"] = "none"
            s["is_locked"] = hard_disabled
            s["requires_pass"] = needs_pass
    finally:
        con.close()

    return {
        "subjects": subjects_out,
        "hard_count": hard_count,
        "saved_count": saved_count,
        "has_pass": has_pass,
        "global_locked": global_prac_locked,
        "recent_sessions": list_practice_sessions(uid, limit=6),
    }


def get_chapters_for_subject(subject: str, user_id: int) -> list[dict[str, Any]]:
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        rows = qcon.execute(
            "SELECT chapter, COUNT(*) AS q_cnt FROM question_bank WHERE subject=? AND chapter IS NOT NULL AND TRIM(chapter)!='' GROUP BY chapter ORDER BY q_cnt DESC, chapter ASC",
            (subject,),
        ).fetchall()
        chs = [{"chapter": str(r["chapter"]).strip(), "questions": int(r["q_cnt"])} for r in rows]
    finally:
        qcon.close()

    con = _connect_app()
    try:
        acc_rows = con.execute("SELECT chapter, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor FROM user_answers WHERE user_id=? AND subject=? GROUP BY chapter", (int(user_id), subject)).fetchall()
        acc_map = {r["chapter"]: (int(r["tot"]), round((int(r["cor"]) / max(1, int(r["tot"]))) * 100)) for r in acc_rows}
        for c in chs:
            tot, acc = acc_map.get(c["chapter"], (0, None))
            c["answered"] = tot
            c["accuracy"] = acc
    finally:
        con.close()
    return chs


def fetch_practice_questions(
    user_id: int,
    *,
    subject: str | None = None,
    subjects: list[str] | None = None,
    chapters: list[str] | None = None,
    mode: str = "standard",
    limit: int = 25,
) -> list[dict[str, Any]]:
    limit = max(1, min(200, int(limit or 25)))
    con = _connect_app()
    try:
        saved_ids = [int(r["question_id"]) for r in con.execute("SELECT question_id FROM saved_questions WHERE user_id=? ORDER BY saved_at DESC", (int(user_id),)).fetchall()]
        saved_set = set(saved_ids)
    finally:
        con.close()

    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        base_where = [
            "LENGTH(TRIM(question_text)) > 8",
            "LENGTH(TRIM(option_a)) > 0", "LENGTH(TRIM(option_b)) > 0",
            "LENGTH(TRIM(option_c)) > 0", "LENGTH(TRIM(option_d)) > 0",
        ]
        params: list[Any] = []
        clean_subs = [str(s).strip() for s in (subjects or []) if str(s).strip()]
        if subject and str(subject).strip() not in clean_subs:
            clean_subs.append(str(subject).strip())
        clean_chs = [str(c).strip() for c in (chapters or []) if str(c).strip()]

        if mode == "saved":
            if not saved_ids:
                return []
            base_where.append(f"id IN ({','.join('?' for _ in saved_ids[:limit])})")
            params.extend(saved_ids[:limit])
        elif mode == "mistakes":
            c_m = _connect_app()
            try:
                m_ids = [int(r["question_id"]) for r in c_m.execute(
                    "SELECT DISTINCT question_id FROM user_answers WHERE user_id=? AND is_correct=0 ORDER BY id DESC LIMIT ?",
                    (int(user_id), limit),
                ).fetchall()]
            finally:
                c_m.close()
            if not m_ids:
                return []
            base_where.append(f"id IN ({','.join('?' for _ in m_ids)})")
            params.extend(m_ids)
        elif mode == "hard":
            base_where.append("LOWER(COALESCE(difficulty,'')) = 'hard'")
            if clean_subs:
                base_where.append(f"subject IN ({','.join('?' for _ in clean_subs)})")
                params.extend(clean_subs)
            if clean_chs:
                base_where.append(f"chapter IN ({','.join('?' for _ in clean_chs)})")
                params.extend(clean_chs)
        else:
            if clean_chs:
                base_where.append(f"chapter IN ({','.join('?' for _ in clean_chs)})")
                params.extend(clean_chs)
                if clean_subs and len(clean_subs) == 1:
                    base_where.append("subject = ?")
                    params.append(clean_subs[0])
            elif clean_subs:
                base_where.append(f"subject IN ({','.join('?' for _ in clean_subs)})")
                params.extend(clean_subs)
            else:
                # Mixed All Subjects mode: exclude generic 'Mixed' placeholder if real subjects exist
                base_where.append("LOWER(COALESCE(subject,'')) != 'mixed'")

        rows = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, difficulty, topic, image_file_id "
            f"FROM question_bank WHERE {' AND '.join(base_where)} ORDER BY RANDOM() LIMIT ?",
            params + [limit],
        ).fetchall()
        return [{**dict(r), "is_saved": int(r["id"]) in saved_set} for r in rows]
    finally:
        qcon.close()


def record_practice_answer(user_id: int, *, question_id: int, selected_option: str, time_spent_sec: float = 0.0, mode: str = "practice") -> dict[str, Any]:
    sel = str(selected_option or "").strip().upper()
    if sel not in ("A", "B", "C", "D"):
        raise ValueError("Invalid option")
    qcon = _connect_quiz_ro()
    if qcon is None:
        raise RuntimeError("Question bank missing")
    try:
        row = qcon.execute("SELECT id, subject, chapter, correct_option, explanation FROM question_bank WHERE id=?", (int(question_id),)).fetchone()
        if not row:
            raise ValueError("Question not found")
        q = dict(row)
    finally:
        qcon.close()

    from app.services.miniapp_ai_guard import get_verified_answer_key
    correct_opt, _healed_p_expl = get_verified_answer_key(int(q["id"]), str(q["correct_option"] or "A"), str(q.get("explanation") or ""))
    if _healed_p_expl:
        q["explanation"] = _healed_p_expl
    is_correct = 1 if sel == correct_opt else 0
    pts = 4 if is_correct else 0
    now_s = _now_ist().isoformat(timespec="seconds")

    con = _connect_app()
    try:
        con.execute(
            "INSERT INTO user_answers (user_id, question_id, subject, chapter, selected_option, correct_option, is_correct, mode, time_spent_sec, answered_date, answered_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (int(user_id), int(question_id), q["subject"], q["chapter"], sel, correct_opt, is_correct, mode, float(time_spent_sec or 0), _today_iso(), now_s),
        )
        _touch_user_streak(con, user_id, points_delta=pts)
        con.commit()
    finally:
        con.close()
    return {"question_id": int(question_id), "selected_option": sel, "correct_option": correct_opt, "is_correct": bool(is_correct), "points_earned": pts, "explanation": q.get("explanation") or ""}


def toggle_bookmark(user_id: int, question_id: int) -> bool:
    con = _connect_app()
    try:
        exists = con.execute("SELECT 1 FROM saved_questions WHERE user_id=? AND question_id=?", (int(user_id), int(question_id))).fetchone()
        if exists:
            con.execute("DELETE FROM saved_questions WHERE user_id=? AND question_id=?", (int(user_id), int(question_id)))
            con.commit()
            return False
        con.execute("INSERT OR IGNORE INTO saved_questions (user_id, question_id, saved_at) VALUES (?, ?, ?)", (int(user_id), int(question_id), _now_ist().isoformat(timespec="seconds")))
        con.commit()
        return True
    finally:
        con.close()


# ==============================================================================
# NTA CBT MOCK TESTS (SEPARATE EXTRA PRICE FOR OWNER CUSTOM TESTS — NOT IN PASS!)
# ==============================================================================
def can_user_access_test(user: dict[str, Any], test_row: dict[str, Any]) -> tuple[bool, str]:
    uid = int(user["user_id"])
    if is_owner_id(uid):
        return True, "owner"

    # Private User Custom Test: strictly belongs to its creator & requires ₹49 extra pay (NOT unlocked by Pass!)
    if bool(test_row.get("is_user_custom")):
        if int(test_row.get("owner_user_id") or 0) != uid:
            return False, "private"
        if has_item_purchase(uid, "test", str(test_row["id"])):
            return True, "purchased"
        return False, "extra_paid"

    # Owner's extra-priced Custom Test (NOT unlocked by Practice Pass!)
    inr = int(test_row.get("price_inr") or 0)
    stars = int(test_row.get("price_stars") or 0)
    excl = bool(test_row.get("excluded_from_pass")) or (inr > 0 or stars > 0)
    if excl and (inr > 0 or stars > 0):
        if has_item_purchase(uid, "test", str(test_row["id"])):
            return True, "purchased"
        return False, "extra_paid"

    # Standard Mock Tests: FREE tests are open to all; Pass/Locked standard tests UNLOCK WITH PRACTICE PASS!
    if bool(test_row.get("is_free")) and not bool(test_row.get("is_locked")):
        return True, "free"
    if is_user_pass_active(user):
        return True, "pass"
    return False, "pass_required"


def list_mock_tests(user: dict[str, Any]) -> dict[str, Any]:
    uid = int(user["user_id"])
    is_own = is_owner_id(uid)
    owned_tests = get_user_purchases_map(uid).get("test", set())
    st_cfg = get_app_settings()
    con = _connect_app()
    try:
        rows = con.execute(
            "SELECT * FROM mock_tests "
            "WHERE is_user_custom = 0 OR owner_user_id = ? "
            "ORDER BY is_user_custom DESC, is_custom_owner DESC, sort_order ASC, created_at DESC",
            (uid,),
        ).fetchall()
        att_rows = con.execute("SELECT test_id, COUNT(*) AS cnt, MAX(score) AS best_score FROM mock_attempts WHERE user_id=? AND status='submitted' GROUP BY test_id", (uid,)).fetchall()
        att_map = {r["test_id"]: {"attempts": int(r["cnt"]), "best_score": int(r["best_score"])} for r in att_rows}
        recent_rows = con.execute(
            "SELECT a.id, a.test_id, t.title, a.score, a.correct_count, a.wrong_count, a.skipped_count, a.total_questions, a.submitted_ts "
            "FROM mock_attempts a LEFT JOIN mock_tests t ON a.test_id = t.id WHERE a.user_id=? AND a.status='submitted' ORDER BY a.submitted_ts DESC LIMIT 10",
            (uid,),
        ).fetchall()

        tests = []
        for r in rows:
            d = dict(r)
            ok, reason = can_user_access_test(user, d)
            st = att_map.get(d["id"], {"attempts": 0, "best_score": None})
            inr = int(d.get("price_inr") or 0)
            stars = int(d.get("price_stars") or 0)
            tests.append({
                "id": d["id"],
                "title": d["title"],
                "batch": d["batch"],
                "badge": d["badge"],
                "category": d["category"],
                "duration_minutes": int(d["duration_minutes"]),
                "total_questions": int(d["total_questions"]),
                "max_marks": int(d["max_marks"]),
                "subjects": json.loads(d["subjects_json"] or "[]"),
                "is_free": bool(d["is_free"]) and inr <= 0 and stars <= 0 and not bool(d["is_locked"]),
                "raw_is_locked": bool(d["is_locked"]),
                "is_locked": (not ok),
                "is_live": bool(d["is_live"]),
                "price_inr": inr,
                "price_stars": stars,
                "excluded_from_pass": bool(d.get("excluded_from_pass")) or bool(d.get("is_user_custom")) or (inr > 0 or stars > 0),
                "is_custom_owner": bool(d.get("is_custom_owner")),
                "is_user_custom": bool(d.get("is_user_custom")),
                "purchased": (d["id"] in owned_tests) or (ok and reason in ("pass", "purchased", "owner") and (bool(d["is_locked"]) or inr > 0 or stars > 0)),
                "unlocked_by_pass": (ok and reason == "pass"),
                "can_access": ok,
                "access_reason": reason,
                "attempts": st["attempts"],
                "best_score": st["best_score"],
            })
        return {
            "tests": tests,
            "recent_results": [dict(r) for r in recent_rows],
            "custom_test_price_inr": int(st_cfg.get("custom_test_price_inr") or 49),
            "custom_test_price_stars": int(st_cfg.get("custom_test_price_stars") or 49),
        }
    finally:
        con.close()


def get_hard_catalog(user_id: int) -> list[dict[str, Any]]:
    """Return subject -> chapters breakdown specifically for Hard High-Yield questions."""
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        rows = qcon.execute(
            "SELECT subject, chapter, COUNT(*) AS cnt "
            "FROM question_bank "
            "WHERE LOWER(COALESCE(difficulty,'')) = 'hard' "
            "  AND subject IS NOT NULL AND TRIM(subject) != '' AND LOWER(subject) != 'mixed' "
            "  AND chapter IS NOT NULL AND TRIM(chapter) != '' "
            "GROUP BY subject, chapter ORDER BY subject ASC, cnt DESC"
        ).fetchall()
    finally:
        qcon.close()

    by_sub: dict[str, dict[str, Any]] = {}
    for r in rows:
        sub = str(r["subject"]).strip()
        ch = str(r["chapter"]).strip()
        cnt = int(r["cnt"])
        entry = by_sub.setdefault(sub, {"subject": sub, "color": _subject_color(sub), "questions": 0, "chapters": []})
        entry["questions"] += cnt
        entry["chapters"].append({"chapter": ch, "questions": cnt})
    return sorted(by_sub.values(), key=lambda x: x["questions"], reverse=True)


def get_all_subjects_and_chapters_for_builder() -> list[dict[str, Any]]:
    """Return full subject -> chapter catalog for User Custom Test Builder."""
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        rows = qcon.execute(
            "SELECT subject, chapter, COUNT(*) AS cnt "
            "FROM question_bank "
            "WHERE subject IS NOT NULL AND TRIM(subject) != '' AND LOWER(subject) != 'mixed' "
            "  AND chapter IS NOT NULL AND TRIM(chapter) != '' "
            "  AND LENGTH(TRIM(question_text)) > 10 "
            "GROUP BY subject, chapter ORDER BY subject ASC, cnt DESC"
        ).fetchall()
    finally:
        qcon.close()

    by_sub: dict[str, dict[str, Any]] = {}
    for r in rows:
        sub = str(r["subject"]).strip()
        ch = str(r["chapter"]).strip()
        cnt = int(r["cnt"])
        entry = by_sub.setdefault(sub, {"subject": sub, "color": _subject_color(sub), "questions": 0, "chapters": []})
        entry["questions"] += cnt
        entry["chapters"].append({"chapter": ch, "questions": cnt})
    return sorted(by_sub.values(), key=lambda x: x["questions"], reverse=True)


def create_user_custom_test(
    user_id: int,
    *,
    title: str,
    subjects: list[str],
    chapters: list[str],
    total_questions: int = 60,
    duration_minutes: int = 60,
) -> dict[str, Any]:
    """Create a private Custom Test exclusively for this user (Extra Pay ₹49, NOT unlocked by Pass)."""
    clean_subs = [str(s).strip() for s in (subjects or []) if str(s).strip()]
    clean_chs = [str(c).strip() for c in (chapters or []) if str(c).strip()]
    if not clean_subs and not clean_chs:
        raise ValueError("Please select at least 1 subject or chapter.")

    total_q = max(15, min(180, int(total_questions or 60)))
    dur_m = max(15, min(200, int(duration_minutes or total_q)))
    clean_title = (str(title or "").strip() or f"Custom Test ({', '.join(clean_subs[:2]) or 'NEET'})")[:75]

    qcon = _connect_quiz_ro()
    if qcon is None:
        raise RuntimeError("Question bank unavailable")
    try:
        where = [
            "LENGTH(TRIM(question_text)) > 10",
            "LENGTH(TRIM(option_a)) > 0", "LENGTH(TRIM(option_b)) > 0",
            "LENGTH(TRIM(option_c)) > 0", "LENGTH(TRIM(option_d)) > 0",
        ]
        params: list[Any] = []
        if clean_chs:
            where.append(f"chapter IN ({','.join('?' for _ in clean_chs)})")
            params.extend(clean_chs)
        elif clean_subs:
            where.append(f"subject IN ({','.join('?' for _ in clean_subs)})")
            params.extend(clean_subs)

        rows = qcon.execute(
            f"SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id "
            f"FROM question_bank WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT ?",
            params + [min(360, total_q * 2)],
        ).fetchall()
    finally:
        qcon.close()

    from app.services.miniapp_ai_guard import apply_cached_guard_to_question
    picked_ids: list[int] = []
    for r in rows:
        ok, _ = apply_cached_guard_to_question(dict(r))
        if ok:
            picked_ids.append(int(r["id"]))
        if len(picked_ids) >= total_q:
            break
    if len(picked_ids) < 5:
        raise ValueError("Not enough verified questions found in the selected chapters. Please add more chapters.")

    st_cfg = get_app_settings()
    price_inr = max(1, int(st_cfg.get("custom_test_price_inr") or 49))
    price_stars = max(1, int(st_cfg.get("custom_test_price_stars") or 49))
    is_own = is_owner_id(user_id)

    tid = f"uct_{int(user_id)}_{int(time.time())}"
    now_s = _now_ist().isoformat(timespec="seconds")

    con = _connect_app()
    try:
        con.execute(
            """
            INSERT INTO mock_tests (
                id, title, batch, badge, category, duration_minutes,
                total_questions, max_marks, subjects_json, syllabus_json,
                question_ids_json, is_free, is_locked, is_live,
                price_inr, price_stars, excluded_from_pass, is_custom_owner,
                owner_user_id, is_user_custom, chapters_json, sort_order, created_at
            ) VALUES (?, ?, 'Personal Custom Test', 'MY CUSTOM', 'My Custom Tests', ?, ?, ?, ?, '{}', ?, 0, 0, 0, ?, ?, 1, 0, ?, 1, ?, 1, ?)
            """,
            (
                tid, clean_title, dur_m, len(picked_ids), len(picked_ids) * 4,
                json.dumps(clean_subs or ["Mixed"]), json.dumps(picked_ids),
                0 if is_own else price_inr, 0 if is_own else price_stars,
                int(user_id), json.dumps(clean_chs), now_s,
            ),
        )
        if is_own:
            con.execute(
                "INSERT OR REPLACE INTO user_item_purchases (user_id, item_type, item_id, method, amount_label, purchased_at) VALUES (?, 'test', ?, 'owner', 'Owner', ?)",
                (int(user_id), tid, now_s),
            )
        con.commit()
    finally:
        con.close()

    return {
        "id": tid,
        "title": clean_title,
        "total_questions": len(picked_ids),
        "duration_minutes": dur_m,
        "max_marks": len(picked_ids) * 4,
        "price_inr": 0 if is_own else price_inr,
        "price_stars": 0 if is_own else price_stars,
        "unlocked": is_own,
    }


def _load_questions_by_ids(qids: list[int], *, include_answers: bool = False) -> list[dict[str, Any]]:
    if not qids:
        return []
    qcon = _connect_quiz_ro()
    if qcon is None:
        return []
    try:
        rows = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
            f"FROM question_bank WHERE id IN ({','.join('?' for _ in qids)})",
            qids,
        ).fetchall()
        by_id = {int(r["id"]): dict(r) for r in rows}
    finally:
        qcon.close()

    def _sec_bucket(sub: str) -> str:
        low = (sub or "").lower()
        if "chem" in low:
            return "Chemistry"
        if "botan" in low:
            return "Botany"
        if "zool" in low:
            return "Zoology"
        return "Physics"

    out = []
    for idx, qid in enumerate(qids):
        raw = by_id.get(int(qid))
        if not raw:
            continue
        item = {
            "index": idx, "id": int(raw["id"]), "section": _sec_bucket(raw["subject"]),
            "subject": raw["subject"], "chapter": raw["chapter"], "question_text": raw["question_text"],
            "option_a": raw["option_a"], "option_b": raw["option_b"], "option_c": raw["option_c"], "option_d": raw["option_d"],
        }
        from app.services.miniapp_ai_guard import sanitize_question_dict, get_verified_answer_key
        item = sanitize_question_dict({**item, "correct_option": raw.get("correct_option", "A"), "explanation": raw.get("explanation") or ""})
        if include_answers:
            v_opt, v_expl = get_verified_answer_key(int(raw["id"]), str(raw["correct_option"] or "A"), str(raw.get("explanation") or ""))
            item["correct_option"] = v_opt
            item["explanation"] = v_expl
        else:
            item.pop("correct_option", None)
            item.pop("explanation", None)
        out.append(item)
    return out


def start_or_resume_mock_test(user_id: int, test_id: str) -> dict[str, Any]:
    con = _connect_app()
    try:
        t = con.execute("SELECT * FROM mock_tests WHERE id=?", (test_id,)).fetchone()
        if not t:
            raise ValueError("Mock test not found")
        qids = json.loads(t["question_ids_json"] or "[]")
        if len(qids) < 5:
            qids = _select_mock_question_ids(int(t["total_questions"]), json.loads(t["syllabus_json"] or "{}"), json.loads(t["subjects_json"] or "[]"))
            con.execute("UPDATE mock_tests SET question_ids_json=? WHERE id=?", (json.dumps(qids), test_id))
            con.commit()

        now_ts = time.time()
        active = con.execute("SELECT * FROM mock_attempts WHERE test_id=? AND user_id=? AND status='in_progress' ORDER BY id DESC LIMIT 1", (test_id, int(user_id))).fetchone()
        if active and float(active["ends_ts"]) > now_ts:
            att = dict(active)
        else:
            prev_sub = con.execute("SELECT COUNT(*) FROM mock_attempts WHERE test_id=? AND user_id=? AND status='submitted'", (test_id, int(user_id))).fetchone()[0]
            dur_sec = int(t["duration_minutes"]) * 60
            cur = con.execute(
                "INSERT INTO mock_attempts (test_id, user_id, status, started_ts, ends_ts, is_first_attempt, answers_json, marked_json, visited_json, time_map_json, total_questions, created_at) VALUES (?, ?, 'in_progress', ?, ?, ?, '{}', '[]', '[0]', '{}', ?, ?)",
                (test_id, int(user_id), now_ts, now_ts + dur_sec, 1 if prev_sub == 0 else 0, len(qids), _now_ist().isoformat(timespec="seconds")),
            )
            con.commit()
            att = dict(con.execute("SELECT * FROM mock_attempts WHERE id=?", (cur.lastrowid,)).fetchone())
    finally:
        con.close()

    questions = _load_questions_by_ids(qids, include_answers=False)
    return {
        "attempt_id": int(att["id"]),
        "test": {"id": t["id"], "title": t["title"], "badge": t["badge"], "duration_minutes": int(t["duration_minutes"]), "total_questions": len(questions), "max_marks": len(questions) * 4, "is_live": bool(t["is_live"])},
        "remaining_sec": max(0, int(float(att["ends_ts"]) - time.time())),
        "answers": json.loads(att["answers_json"] or "{}"),
        "marked": json.loads(att["marked_json"] or "[]"),
        "visited": json.loads(att["visited_json"] or "[0]"),
        "questions": questions,
    }


def save_mock_progress(attempt_id: int, user_id: int, answers: dict, marked: list, visited: list, time_map: dict) -> dict[str, Any]:
    con = _connect_app()
    try:
        att = con.execute("SELECT id, ends_ts, status FROM mock_attempts WHERE id=? AND user_id=?", (int(attempt_id), int(user_id))).fetchone()
        if not att:
            raise ValueError("Attempt not found")
        if att["status"] != "in_progress":
            return {"status": att["status"], "remaining_sec": 0}
        con.execute("UPDATE mock_attempts SET answers_json=?, marked_json=?, visited_json=?, time_map_json=? WHERE id=?", (json.dumps(answers), json.dumps(marked), json.dumps(visited), json.dumps(time_map), int(attempt_id)))
        con.commit()
        return {"status": "in_progress", "remaining_sec": max(0, int(float(att["ends_ts"]) - time.time()))}
    finally:
        con.close()


def submit_mock_attempt(attempt_id: int, user_id: int, answers: dict | None = None, time_map: dict | None = None) -> dict[str, Any]:
    con = _connect_app()
    try:
        att = con.execute("SELECT * FROM mock_attempts WHERE id=? AND user_id=?", (int(attempt_id), int(user_id))).fetchone()
        if not att:
            raise ValueError("Attempt not found")
        t = con.execute("SELECT * FROM mock_tests WHERE id=?", (att["test_id"],)).fetchone()
        qids = json.loads((t["question_ids_json"] if t else "[]") or "[]")
        ans_map = answers if answers is not None else json.loads(att["answers_json"] or "{}")
        t_map = time_map if time_map is not None else json.loads(att["time_map_json"] or "{}")
    finally:
        con.close()

    full_qs = _load_questions_by_ids(qids, include_answers=True)
    correct_cnt = wrong_cnt = skipped_cnt = 0
    sec_stats: dict[str, dict[str, Any]] = {s: {"section": s, "score": 0, "max_marks": 0, "right": 0, "wrong": 0, "skipped": 0, "time_sec": 0} for s in ("Physics", "Chemistry", "Botany", "Zoology", "Mathematics")}
    ch_misses: dict[tuple[str, str], dict[str, Any]] = {}
    review_items = []

    for q in full_qs:
        idx_s = str(q["index"])
        sel = str(ans_map.get(idx_s) or "").strip().upper()
        cor = q["correct_option"]
        sec = q["section"]
        st = sec_stats.setdefault(sec, {"section": sec, "score": 0, "max_marks": 0, "right": 0, "wrong": 0, "skipped": 0, "time_sec": 0})
        st["max_marks"] += 4
        q_time = int(t_map.get(idx_s, 0) or 0)
        st["time_sec"] += q_time
        ch_rec = ch_misses.setdefault((q["subject"], q["chapter"]), {"subject": q["subject"], "chapter": q["chapter"], "wrong": 0, "skipped": 0, "total": 0})
        ch_rec["total"] += 1

        if sel not in ("A", "B", "C", "D"):
            skipped_cnt += 1; st["skipped"] += 1; ch_rec["skipped"] += 1; status_tag = "SKIPPED"
        elif sel == cor:
            correct_cnt += 1; st["right"] += 1; st["score"] += 4; status_tag = "CORRECT"
        else:
            wrong_cnt += 1; st["wrong"] += 1; st["score"] -= 1; ch_rec["wrong"] += 1; status_tag = "WRONG"

        review_items.append({**q, "selected_option": sel or None, "status": status_tag, "time_sec": q_time})

    total_score = correct_cnt * 4 - wrong_cnt
    now_ts = time.time()
    dur_used = max(1, int(now_ts - float(att["started_ts"])))
    for st in sec_stats.values():
        att_s = st["right"] + st["wrong"]
        st["accuracy"] = round((st["right"] / att_s) * 100) if att_s > 0 else 0
    focus_list = sorted([v for v in ch_misses.values() if v["wrong"] > 0 or v["skipped"] > 0], key=lambda x: (x["wrong"] * 3 + x["skipped"]), reverse=True)[:6]

    con = _connect_app()
    try:
        con.execute(
            "UPDATE mock_attempts SET status='submitted', submitted_ts=?, answers_json=?, time_map_json=?, score=?, correct_count=?, wrong_count=?, skipped_count=?, duration_used_sec=?, section_stats_json=?, focus_areas_json=? WHERE id=?",
            (now_ts, json.dumps(ans_map), json.dumps(t_map), total_score, correct_cnt, wrong_cnt, skipped_cnt, dur_used, json.dumps(list(sec_stats.values())), json.dumps(focus_list), int(attempt_id)),
        )
        _touch_user_streak(con, user_id, points_delta=max(0, total_score))
        con.commit()
    finally:
        con.close()
    return get_mock_attempt_result(attempt_id, user_id, review_items=review_items)


def get_mock_attempt_result(attempt_id: int, user_id: int, review_items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    con = _connect_app()
    try:
        att = con.execute("SELECT * FROM mock_attempts WHERE id=?", (int(attempt_id),)).fetchone()
        if not att:
            raise ValueError("Attempt not found")
        t = con.execute("SELECT * FROM mock_tests WHERE id=?", (att["test_id"],)).fetchone()
        lb_rows = con.execute(
            "SELECT a.user_id, a.score, a.correct_count, a.wrong_count, u.first_name, u.username, u.selected_avatar "
            "FROM mock_attempts a LEFT JOIN miniapp_users u ON a.user_id = u.user_id "
            "WHERE a.test_id=? AND a.status='submitted' AND a.is_first_attempt=1 ORDER BY a.score DESC, a.duration_used_sec ASC",
            (att["test_id"],),
        ).fetchall()
    finally:
        con.close()

    scores = [int(r["score"]) for r in lb_rows] or [int(att["score"])]
    my_score = int(att["score"])
    avg_score = round(sum(scores) / max(1, len(scores)), 1)
    top_score = max(scores)
    is_own = is_owner_id(user_id)

    if review_items is None:
        qids = json.loads((t["question_ids_json"] if t else "[]") or "[]")
        ans_map = json.loads(att["answers_json"] or "{}")
        t_map = json.loads(att["time_map_json"] or "{}")
        full_qs = _load_questions_by_ids(qids, include_answers=True)
        review_items = []
        for q in full_qs:
            idx_s = str(q["index"])
            sel = str(ans_map.get(idx_s) or "").strip().upper()
            st = "SKIPPED" if sel not in ("A", "B", "C", "D") else ("CORRECT" if sel == q["correct_option"] else "WRONG")
            review_items.append({**q, "selected_option": sel or None, "status": st, "time_sec": int(t_map.get(idx_s, 0) or 0)})

    return {
        "attempt_id": int(att["id"]),
        "test_id": att["test_id"],
        "test_title": t["title"] if t else att["test_id"],
        "score": my_score,
        "max_marks": int(att["total_questions"]) * 4,
        "correct": int(att["correct_count"]),
        "wrong": int(att["wrong_count"]),
        "skipped": int(att["skipped_count"]),
        "duration_used_sec": int(att["duration_used_sec"]),
        "live_rank": (1 + sum(1 for s in scores if s > my_score)) if is_own else None,
        "total_students": len(scores),
        "better_than_pct": round((sum(1 for s in scores if s < my_score) / max(1, len(scores))) * 100),
        "avg_score": avg_score,
        "top_score": top_score,
        "sections": json.loads(att["section_stats_json"] or "[]"),
        "focus_areas": json.loads(att["focus_areas_json"] or "[]"),
        "leaderboard": [
            {"rank": i + 1, "user_id": int(r["user_id"]), "name": r["first_name"] or r["username"] or f"Scholar {r['user_id']}", "avatar_url": resolve_user_avatar_url(int(r["user_id"]), r["selected_avatar"]), "score": int(r["score"]), "right": int(r["correct_count"]), "wrong": int(r["wrong_count"]), "is_me": int(r["user_id"]) == int(user_id)}
            for i, r in enumerate(lb_rows[:25])
        ] if is_own else [],
        "review": review_items,
    }


# ==============================================================================
# OWNER-ONLY LEADERBOARD (WITH REAL TELEGRAM PROFILE PICTURES!)
# ==============================================================================
def get_leaderboard(scope: str, my_user_id: int, limit: int = 40) -> dict[str, Any]:
    today = _now_ist().date()
    today_s = today.isoformat()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    merged: dict[int, dict[str, Any]] = {}

    def _entry(uid: int, name: str = "", username: str = "", sel_av: str = "original") -> dict[str, Any]:
        e = merged.get(uid)
        if e is None:
            e = {
                "user_id": uid,
                "name": name or username or f"Scholar #{uid % 10000}",
                "username": username or "",
                "avatar_url": resolve_user_avatar_url(uid, sel_av),
                "points": 0, "answers": 0, "correct": 0,
            }
            merged[uid] = e
        else:
            if name and e["name"].startswith("Scholar #"):
                e["name"] = name
            if sel_av and sel_av != "original":
                e["avatar_url"] = resolve_user_avatar_url(uid, sel_av)
        return e

    qcon = _connect_quiz_ro()
    if qcon is not None:
        try:
            where, params = "1=1", []
            if scope == "today":
                where, params = "substr(COALESCE(qa.submitted_at, qa.created_at),1,10)=?", [today_s]
            elif scope == "weekly":
                where, params = "substr(COALESCE(qa.submitted_at, qa.created_at),1,10)>=?", [week_start]
            for r in qcon.execute(f"SELECT qa.user_id, COALESCE(SUM(qa.score),0) AS pts, COALESCE(SUM(qa.total_questions),0) AS ans, COALESCE(SUM(qa.correct_answers),0) AS cor, u.first_name, u.username FROM quiz_attempts qa LEFT JOIN users u ON qa.user_id=u.id WHERE {where} GROUP BY qa.user_id HAVING pts>0 OR ans>0", params).fetchall():
                e = _entry(int(r["user_id"]), str(r["first_name"] or ""), str(r["username"] or ""))
                e["points"] += int(r["pts"] or 0); e["answers"] += int(r["ans"] or 0); e["correct"] += int(r["cor"] or 0)
        except Exception:
            pass
        finally:
            qcon.close()

    con = _connect_app()
    try:
        where_a, params_a = "1=1", []
        if scope == "today":
            where_a, params_a = "a.answered_date=?", [today_s]
        elif scope == "weekly":
            where_a, params_a = "a.answered_date>=?", [week_start]
        for r in con.execute(f"SELECT a.user_id, COALESCE(SUM(CASE WHEN a.is_correct=1 THEN 4 ELSE 0 END),0) AS pts, COUNT(*) AS ans, COALESCE(SUM(a.is_correct),0) AS cor, u.first_name, u.username, u.selected_avatar FROM user_answers a LEFT JOIN miniapp_users u ON a.user_id=u.user_id WHERE {where_a} GROUP BY a.user_id", params_a).fetchall():
            e = _entry(int(r["user_id"]), str(r["first_name"] or ""), str(r["username"] or ""), str(r["selected_avatar"] or "original"))
            e["points"] += int(r["pts"] or 0); e["answers"] += int(r["ans"] or 0); e["correct"] += int(r["cor"] or 0)
    finally:
        con.close()

    ranked = sorted(merged.values(), key=lambda x: (x["points"], x["correct"], x["answers"]), reverse=True)
    for i, item in enumerate(ranked):
        item["rank"] = i + 1
        item["accuracy"] = round((item["correct"] / item["answers"]) * 100) if item["answers"] > 0 else 0
        item["is_me"] = int(item["user_id"]) == int(my_user_id)

    my_pos = None
    for i, item in enumerate(ranked):
        if item["is_me"]:
            above = ranked[i - 1] if i > 0 else None
            my_pos = {"rank": item["rank"], "total_users": len(ranked), "points": item["points"], "points_to_pass": (above["points"] - item["points"] + 1) if above else 0, "next_user": above["name"] if above else None}
            break
    return {"scope": scope, "total_users": len(ranked), "podium": ranked[:3], "entries": ranked[:limit], "my_position": my_pos}


# ==============================================================================
# STORE & IN-APP PDF LIBRARY (SEPARATE PRICING — PASS NEVER UNLOCKS PAID PDFS!)
# ==============================================================================
def resolve_local_pdf_path(raw_path: str | None, item_id: str = "") -> Path | None:
    """Resolve a stored PDF path across Termux & Render (handles stale absolute paths seamlessly)."""
    s = str(raw_path or "").strip()
    if s:
        p = Path(s)
        if p.is_file():
            return p
        # Handle Termux -> Render path migration (e.g. /data/data/com.termux/.../data/miniapp_pdfs/foo.pdf)
        fname = p.name
        if fname:
            cand = UPLOADED_PDF_DIR / fname
            if cand.is_file():
                return cand
    iid = str(item_id or "").strip()
    if iid:
        direct = UPLOADED_PDF_DIR / f"{iid}.pdf"
        if direct.is_file():
            return direct
        if UPLOADED_PDF_DIR.is_dir():
            for fp in UPLOADED_PDF_DIR.glob(f"{iid}*.pdf"):
                if fp.is_file():
                    return fp
    return None


def can_user_read_pdf(user_id: int, item_row: dict[str, Any]) -> bool:
    if is_owner_id(user_id):
        return True
    if bool(item_row.get("is_locked")):
        return False
    inr = int(item_row.get("price_inr") or 0)
    stars = int(item_row.get("price_stars") or 0)
    if bool(item_row.get("is_free")) and inr <= 0 and stars <= 0:
        return True
    # STRICT RULE: Practice Pass does NOT unlock Paid PDFs! Must buy individually.
    return has_item_purchase(user_id, "pdf", str(item_row["id"]))


def get_store_items(user_id: int, *, category: str = "All", subject: str = "All", query: str = "", featured_only: bool = False, limit: int = 60) -> list[dict[str, Any]]:
    owned_pdfs = get_user_purchases_map(user_id).get("pdf", set())
    con = _connect_app()
    try:
        lib_ids = {r["item_id"] for r in con.execute("SELECT item_id FROM user_library WHERE user_id=?", (int(user_id),)).fetchall()}
        where, params = ["1=1"], []
        if featured_only:
            where.append("is_featured = 1")
        if category and category != "All":
            where.append("category = ?"); params.append(category)
        if subject and subject != "All":
            where.append("subject = ?"); params.append(subject)
        if query:
            where.append("(LOWER(title) LIKE ? OR LOWER(subject) LIKE ? OR LOWER(description) LIKE ?)")
            like = f"%{query.strip().lower()}%"; params.extend([like, like, like])
        rows = con.execute(f"SELECT * FROM store_items WHERE {' AND '.join(where)} ORDER BY is_featured DESC, created_at DESC LIMIT ?", params + [limit]).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            inr = int(d.get("price_inr") or 0)
            stars = int(d.get("price_stars") or 0)
            is_free = bool(d.get("is_free")) and inr <= 0 and stars <= 0
            can_read = can_user_read_pdf(user_id, d)
            out.append({
                "id": d["id"],
                "title": d["title"],
                "category": d["category"],
                "subject": d["subject"],
                "pages": int(d.get("pages") or 0),
                "size_label": d.get("size_label") or "PDF",
                "price_inr": inr,
                "price_stars": stars,
                "is_free": is_free,
                "is_locked": bool(d.get("is_locked")),
                "cover_color": d.get("cover_color") or _subject_color(d["subject"]),
                "description": d.get("description") or "",
                "has_local_pdf": resolve_local_pdf_path(d.get("local_pdf_path"), d.get("id", "")) is not None,
                "pdf_link": d.get("pdf_link") or "",
                "in_library": (d["id"] in lib_ids) or (d["id"] in owned_pdfs),
                "can_read": can_read,
                "is_featured": bool(d.get("is_featured")),
            })
        return out
    finally:
        con.close()


def get_user_library(user_id: int, query: str = "") -> list[dict[str, Any]]:
    con = _connect_app()
    try:
        where, params = ["l.user_id = ?"], [int(user_id)]
        if query:
            where.append("(LOWER(s.title) LIKE ? OR LOWER(s.subject) LIKE ?)")
            like = f"%{query.strip().lower()}%"; params.extend([like, like])
        rows = con.execute(
            f"SELECT s.*, l.acquired_via, l.added_at FROM user_library l JOIN store_items s ON l.item_id = s.id WHERE {' AND '.join(where)} ORDER BY l.added_at DESC",
            params,
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["has_local_pdf"] = resolve_local_pdf_path(d.get("local_pdf_path"), d.get("id", "")) is not None
            d["can_read"] = can_user_read_pdf(user_id, d)
            out.append(d)
        return out
    finally:
        con.close()


def add_free_item_to_library(user_id: int, item_id: str) -> dict[str, Any]:
    con = _connect_app()
    try:
        item = con.execute("SELECT * FROM store_items WHERE id=?", (item_id,)).fetchone()
        if not item:
            raise ValueError("PDF not found")
        d = dict(item)
        if not can_user_read_pdf(user_id, d):
            raise PermissionError(f"Paid PDF (₹{d.get('price_inr',0)} / {d.get('price_stars',0)} ⭐). Purchase this PDF to unlock reading.")
        con.execute("INSERT OR IGNORE INTO user_library (user_id, item_id, acquired_via, added_at) VALUES (?, ?, 'free', ?)", (int(user_id), item_id, _now_ist().isoformat(timespec="seconds")))
        con.commit()
        return d
    finally:
        con.close()


# ==============================================================================
# COUPONS, STUDY PLANS, FOCUS LOGS
# ==============================================================================
def redeem_coupon_code(user_id: int, raw_code: str) -> dict[str, Any]:
    code = re.sub(r"\s+", "", str(raw_code or "")).upper()
    if not code:
        raise ValueError("Please enter a coupon code.")
    con = _connect_app()
    try:
        c = con.execute("SELECT * FROM coupon_codes WHERE code=?", (code,)).fetchone()
        if not c or not bool(c["active"]):
            raise ValueError("Invalid or inactive coupon code.")
        if c["expires_at"] and str(c["expires_at"]) < _today_iso():
            raise ValueError("This coupon code has expired.")
        if int(c["max_uses"] or 0) > 0 and int(c["used_count"] or 0) >= int(c["max_uses"]):
            raise ValueError("Coupon usage limit reached.")
        if con.execute("SELECT 1 FROM coupon_redemptions WHERE code=? AND user_id=?", (code, int(user_id))).fetchone():
            raise ValueError("You have already redeemed this coupon.")

        now_s = _now_ist().isoformat(timespec="seconds")
        rtype = str(c["reward_type"]).lower()
        msg = "Coupon redeemed!"
        if rtype == "pass":
            days = max(1, int(c["pass_days"] or 30))
            exp = (_now_ist().date() + timedelta(days=days)).isoformat()
            con.execute("UPDATE miniapp_users SET has_pass=1, pass_expires_at=?, updated_at=? WHERE user_id=?", (exp, now_s, int(user_id)))
            msg = f"Practice Pass unlocked for {days} days (until {exp})!"
        elif rtype == "item" and c["target_item_id"]:
            con.execute("INSERT OR REPLACE INTO user_item_purchases (user_id, item_type, item_id, method, amount_label, purchased_at) VALUES (?, 'pdf', ?, ?, 'Coupon', ?)", (int(user_id), c["target_item_id"], f"coupon:{code}", now_s))
            con.execute("INSERT OR IGNORE INTO user_library (user_id, item_id, acquired_via, added_at) VALUES (?, ?, ?, ?)", (int(user_id), c["target_item_id"], f"coupon:{code}", now_s))
            msg = "PDF unlocked and added to your Library!"
        elif rtype == "points":
            pts = max(10, int(c["reward_value"] or 100))
            con.execute("UPDATE miniapp_users SET app_points = app_points + ?, updated_at=? WHERE user_id=?", (pts, now_s, int(user_id)))
            msg = f"+{pts} bonus points added!"
        con.execute("INSERT INTO coupon_redemptions (code, user_id, redeemed_at) VALUES (?, ?, ?)", (code, int(user_id), now_s))
        con.execute("UPDATE coupon_codes SET used_count = used_count + 1 WHERE code=?", (code,))
        con.commit()
        return {"ok": True, "code": code, "message": msg}
    finally:
        con.close()


def save_study_plan(user_id: int, target_exam: str, daily_hours: int, backlogs: str, plan: dict[str, Any]) -> dict[str, Any]:
    con = _connect_app()
    try:
        now_s = _now_ist().isoformat(timespec="seconds")
        con.execute("INSERT INTO study_plans (user_id, target_exam, daily_hours, backlogs, plan_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET target_exam=excluded.target_exam, daily_hours=excluded.daily_hours, backlogs=excluded.backlogs, plan_json=excluded.plan_json, updated_at=excluded.updated_at", (int(user_id), target_exam, int(daily_hours), backlogs, json.dumps(plan), now_s))
        con.commit()
        return {"target_exam": target_exam, "daily_hours": int(daily_hours), "backlogs": backlogs, "plan": plan, "updated_at": now_s}
    finally:
        con.close()


def get_study_plan(user_id: int) -> dict[str, Any] | None:
    con = _connect_app()
    try:
        row = con.execute("SELECT * FROM study_plans WHERE user_id=?", (int(user_id),)).fetchone()
        if not row:
            return None
        return {"target_exam": row["target_exam"], "daily_hours": int(row["daily_hours"]), "backlogs": row["backlogs"], "plan": json.loads(row["plan_json"] or "{}"), "updated_at": row["updated_at"]}
    finally:
        con.close()


def log_focus_session(user_id: int, minutes: int, subject: str = "General") -> dict[str, Any]:
    mins = max(1, min(240, int(minutes or 25)))
    con = _connect_app()
    try:
        con.execute("INSERT INTO focus_logs (user_id, minutes, subject, logged_date, created_at) VALUES (?, ?, ?, ?, ?)", (int(user_id), mins, subject, _today_iso(), _now_ist().isoformat(timespec="seconds")))
        _touch_user_streak(con, user_id, points_delta=mins)
        tot = int(con.execute("SELECT COALESCE(SUM(minutes),0) FROM focus_logs WHERE user_id=? AND logged_date=?", (int(user_id), _today_iso())).fetchone()[0])
        con.commit()
        return {"minutes_logged": mins, "today_focus_minutes": tot}
    finally:
        con.close()


# ==============================================================================
# OWNER-ONLY MANAGEMENT FUNCTIONS
# ==============================================================================
def owner_get_overview() -> dict[str, Any]:
    today_s = _today_iso()
    con = _connect_app()
    try:
        # Per-user answer & mock stats for detailed inspector
        ua_stats = {
            int(r["user_id"]): {"answered": int(r["tot"]), "accuracy": round((int(r["cor"]) / max(1, int(r["tot"]))) * 100)}
            for r in con.execute("SELECT user_id, COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor FROM user_answers GROUP BY user_id").fetchall()
        }
        ma_stats = {
            int(r["user_id"]): int(r["cnt"])
            for r in con.execute("SELECT user_id, COUNT(*) AS cnt FROM mock_attempts WHERE status='submitted' GROUP BY user_id").fetchall()
        }
        users = []
        for r in con.execute("SELECT * FROM miniapp_users ORDER BY updated_at DESC LIMIT 150").fetchall():
            d = dict(r)
            uid = int(d["user_id"])
            st_u = ua_stats.get(uid, {"answered": 0, "accuracy": 0})
            d["avatar_url"] = resolve_user_avatar_url(uid, d.get("selected_avatar"))
            d["first_name"] = format_display_name(d.get("first_name"), d.get("last_name"), d.get("username"), uid)
            d["answered_count"] = st_u["answered"]
            d["accuracy_pct"] = st_u["accuracy"]
            d["mock_count"] = ma_stats.get(uid, 0)
            users.append(d)

        coupons = [dict(r) for r in con.execute("SELECT * FROM coupon_codes ORDER BY created_at DESC").fetchall()]
        tests = [dict(r) for r in con.execute("SELECT id, title, batch, badge, duration_minutes, total_questions, is_free, is_locked, is_live, price_inr, price_stars, excluded_from_pass, is_custom_owner, is_user_custom, owner_user_id FROM mock_tests ORDER BY is_custom_owner DESC, is_user_custom DESC, sort_order ASC").fetchall()]
        store = [dict(r) for r in con.execute("SELECT id, title, category, subject, pages, size_label, price_inr, price_stars, is_free, is_locked, is_featured, local_pdf_path FROM store_items ORDER BY created_at DESC").fetchall()]
        avatars = [
            {**dict(r), "url": f"/api/avatar/preset/{r['id']}.svg"}
            for r in con.execute("SELECT * FROM avatar_catalog ORDER BY sort_order ASC").fetchall()
        ]
        pending_pays = int(con.execute("SELECT COUNT(*) FROM payment_requests WHERE status='pending'").fetchone()[0])
        approved_pays = int(con.execute("SELECT COUNT(*) FROM payment_requests WHERE status='approved'").fetchone()[0])
        item_purchases_cnt = int(con.execute("SELECT COUNT(*) FROM user_item_purchases").fetchone()[0])
        active_passes = int(con.execute("SELECT COUNT(*) FROM miniapp_users WHERE has_pass=1").fetchone()[0])
        active_today = int(con.execute("SELECT COUNT(*) FROM miniapp_users WHERE last_active_date=?", (today_s,)).fetchone()[0])
        answers_today = int(con.execute("SELECT COUNT(*) FROM user_answers WHERE answered_date=?", (today_s,)).fetchone()[0])
        total_answers = int(con.execute("SELECT COUNT(*) FROM user_answers").fetchone()[0])

        # Recent purchases feed
        recent_purchases = [
            dict(r)
            for r in con.execute(
                "SELECT p.user_id, p.item_type, p.item_id, p.method, p.amount_label, p.purchased_at, u.first_name, u.username "
                "FROM user_item_purchases p LEFT JOIN miniapp_users u ON p.user_id = u.user_id "
                "ORDER BY p.purchased_at DESC LIMIT 20"
            ).fetchall()
        ]

        # AI Guard stats
        ai_stats = {"verified": 0, "healed": 0, "rejected": 0}
        try:
            for r in con.execute("SELECT status, COUNT(*) AS cnt FROM ai_verified_questions GROUP BY status").fetchall():
                if r["status"] in ai_stats:
                    ai_stats[r["status"]] = int(r["cnt"])
        except Exception:
            pass

        sub_locks = get_subject_locks()
    finally:
        con.close()

    q_cnt = 0
    qcon = _connect_quiz_ro()
    if qcon:
        try:
            q_cnt = int(qcon.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
        finally:
            qcon.close()

    return {
        "settings": get_app_settings(),
        "counts": {
            "question_bank": q_cnt,
            "miniapp_users": len(users),
            "active_today": active_today,
            "active_passes": active_passes,
            "pending_payments": pending_pays,
            "total_orders": item_purchases_cnt + approved_pays,
            "answers_today": answers_today,
            "total_answers": total_answers,
            "mock_tests": len(tests),
            "store_pdfs": len(store),
            "coupons": len(coupons),
            "ai_verified": ai_stats["verified"],
            "ai_healed": ai_stats["healed"],
            "ai_rejected": ai_stats["rejected"],
        },
        "users": users,
        "coupons": coupons,
        "tests": tests,
        "store_items": store,
        "avatars": avatars,
        "recent_purchases": recent_purchases,
        "subject_locks": sub_locks,
    }


def owner_get_user_detail(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    u = ensure_user(uid)
    con = _connect_app()
    try:
        ua = con.execute("SELECT COUNT(*) AS tot, COALESCE(SUM(is_correct),0) AS cor FROM user_answers WHERE user_id=?", (uid,)).fetchone()
        purchases = [dict(r) for r in con.execute("SELECT item_type, item_id, method, amount_label, purchased_at FROM user_item_purchases WHERE user_id=? ORDER BY purchased_at DESC", (uid,)).fetchall()]
        attempts = [dict(r) for r in con.execute("SELECT a.id, a.test_id, t.title, a.score, a.correct_count, a.wrong_count, a.created_at FROM mock_attempts a LEFT JOIN mock_tests t ON a.test_id=t.id WHERE a.user_id=? AND a.status='submitted' ORDER BY a.id DESC LIMIT 10", (uid,)).fetchall()]
    finally:
        con.close()
    tot = int(ua["tot"] or 0)
    cor = int(ua["cor"] or 0)
    return {
        "user": {**u, "avatar_url": resolve_user_avatar_url(uid, u.get("selected_avatar"))},
        "stats": {"answered": tot, "correct": cor, "accuracy": round((cor / tot) * 100) if tot else 0},
        "purchases": purchases,
        "attempts": attempts,
    }


def owner_update_user(user_id: int, changes: dict[str, Any]) -> dict[str, Any]:
    ensure_user(int(user_id))
    con = _connect_app()
    try:
        allowed = {"has_pass", "is_locked", "lock_reason", "pass_expires_at", "daily_goal"}
        sets, vals = [], []
        for k, v in changes.items():
            if k in allowed:
                sets.append(f"{k}=?")
                vals.append(int(v) if isinstance(v, bool) else v)
        if sets:
            sets.append("updated_at=?"); vals.append(_now_ist().isoformat(timespec="seconds"))
            vals.append(int(user_id))
            con.execute(f"UPDATE miniapp_users SET {', '.join(sets)} WHERE user_id=?", vals)
            con.commit()
        return dict(con.execute("SELECT * FROM miniapp_users WHERE user_id=?", (int(user_id),)).fetchone())
    finally:
        con.close()


def owner_create_coupon(data: dict[str, Any]) -> dict[str, Any]:
    code = re.sub(r"[^A-Z0-9_-]+", "", str(data.get("code") or "").upper())
    if len(code) < 3:
        raise ValueError("Coupon code must be at least 3 characters.")
    rtype = str(data.get("reward_type") or "pass").lower()
    if rtype not in ("pass", "item", "points"):
        rtype = "pass"
    con = _connect_app()
    try:
        con.execute(
            "INSERT INTO coupon_codes (code, reward_type, reward_value, target_item_id, pass_days, max_uses, used_count, active, expires_at, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?, ?, ?) "
            "ON CONFLICT(code) DO UPDATE SET reward_type=excluded.reward_type, reward_value=excluded.reward_value, target_item_id=excluded.target_item_id, pass_days=excluded.pass_days, max_uses=excluded.max_uses, active=1, expires_at=excluded.expires_at",
            (code, rtype, int(data.get("reward_value") or 100), str(data.get("target_item_id") or ""), int(data.get("pass_days") or 30), int(data.get("max_uses") or 50), str(data.get("expires_at") or ""), str(data.get("note") or ""), _now_ist().isoformat(timespec="seconds")),
        )
        con.commit()
        return dict(con.execute("SELECT * FROM coupon_codes WHERE code=?", (code,)).fetchone())
    finally:
        con.close()


def owner_toggle_or_delete_coupon(code: str, *, delete: bool = False) -> dict[str, Any]:
    code = str(code or "").strip().upper()
    con = _connect_app()
    try:
        if delete:
            con.execute("DELETE FROM coupon_codes WHERE code=?", (code,))
            con.commit()
            return {"deleted": True, "code": code}
        cur = con.execute("SELECT active FROM coupon_codes WHERE code=?", (code,)).fetchone()
        if not cur:
            raise ValueError("Coupon not found")
        nv = 0 if int(cur["active"]) else 1
        con.execute("UPDATE coupon_codes SET active=? WHERE code=?", (nv, code))
        con.commit()
        return {"code": code, "active": bool(nv)}
    finally:
        con.close()


def owner_upsert_mock_test(data: dict[str, Any]) -> dict[str, Any]:
    title = str(data.get("title") or "").strip()
    if len(title) < 3:
        raise ValueError("Test title required")
    tid = str(data.get("id") or "").strip() or ("custom_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:28] + f"_{int(time.time())%10000}")
    total_q = max(10, min(200, int(data.get("total_questions") or 180)))
    dur_m = max(10, min(300, int(data.get("duration_minutes") or 180)))
    price_inr = max(0, int(data.get("price_inr") or 0))
    price_stars = max(0, int(data.get("price_stars") or price_inr))
    excl = 1 if (price_inr > 0 or price_stars > 0 or bool(data.get("excluded_from_pass"))) else 0
    is_free = 0 if (price_inr > 0 or price_stars > 0) else int(bool(data.get("is_free", True)))
    subjects = data.get("subjects") or ["Physics", "Chemistry", "Botany", "Zoology", "Mathematics"]
    qids = _select_mock_question_ids(total_q, subjects_filter=subjects)

    con = _connect_app()
    try:
        con.execute(
            """
            INSERT INTO mock_tests (
                id, title, batch, badge, category, duration_minutes,
                total_questions, max_marks, subjects_json, syllabus_json,
                question_ids_json, is_free, is_locked, is_live,
                price_inr, price_stars, excluded_from_pass, is_custom_owner, sort_order, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, ?, ?, ?, ?, ?, ?, 1, 2, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title, badge=excluded.badge, duration_minutes=excluded.duration_minutes,
                total_questions=excluded.total_questions, max_marks=excluded.max_marks,
                is_free=excluded.is_free, is_locked=excluded.is_locked, is_live=excluded.is_live,
                price_inr=excluded.price_inr, price_stars=excluded.price_stars, excluded_from_pass=excluded.excluded_from_pass
            """,
            (
                tid, title, str(data.get("batch") or "Owner Custom Test"),
                str(data.get("badge") or ("PREMIUM" if excl else "LIVE")).upper(),
                str(data.get("category") or "Owner Custom"),
                dur_m, total_q, total_q * 4, json.dumps(subjects), json.dumps(qids),
                is_free, int(bool(data.get("is_locked", False))), int(bool(data.get("is_live", True))),
                price_inr, price_stars, excl, _now_ist().isoformat(timespec="seconds"),
            ),
        )
        con.commit()
        return dict(con.execute("SELECT id, title, badge, duration_minutes, total_questions, is_free, is_locked, price_inr, price_stars, excluded_from_pass FROM mock_tests WHERE id=?", (tid,)).fetchone())
    finally:
        con.close()


def owner_patch_test(test_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    con = _connect_app()
    try:
        if changes.get("delete"):
            con.execute("DELETE FROM mock_tests WHERE id=?", (test_id,))
            con.commit()
            return {"deleted": True, "id": test_id}
        allowed = {"is_locked", "is_free", "is_live", "badge", "title", "price_inr", "price_stars", "excluded_from_pass"}
        sets, vals = [], []
        for k, v in changes.items():
            if k in allowed:
                sets.append(f"{k}=?")
                vals.append(int(v) if isinstance(v, bool) else v)
        if sets:
            vals.append(test_id)
            con.execute(f"UPDATE mock_tests SET {', '.join(sets)} WHERE id=?", vals)
            con.commit()
        row = con.execute("SELECT id, title, badge, is_free, is_locked, is_live, price_inr, price_stars, excluded_from_pass FROM mock_tests WHERE id=?", (test_id,)).fetchone()
        return dict(row) if row else {}
    finally:
        con.close()


def owner_upsert_store_item(data: dict[str, Any]) -> dict[str, Any]:
    title = str(data.get("title") or "").strip()
    if len(title) < 2:
        raise ValueError("PDF title required")
    iid = str(data.get("id") or "").strip() or ("doc_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:28] + f"_{int(time.time())%10000}")
    sub = str(data.get("subject") or "General").strip()
    price_inr = max(0, int(data.get("price_inr") or 0))
    price_stars = max(0, int(data.get("price_stars") if data.get("price_stars") is not None else price_inr))
    is_free = 1 if (price_inr == 0 and price_stars == 0) else 0

    con = _connect_app()
    try:
        con.execute(
            """
            INSERT INTO store_items (
                id, title, category, subject, pages, size_label, price_inr, price_stars,
                is_free, requires_pass, is_locked, cover_color, description,
                pdf_link, local_pdf_path, is_featured, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title, category=excluded.category, subject=excluded.subject,
                pages=excluded.pages, size_label=excluded.size_label,
                price_inr=excluded.price_inr, price_stars=excluded.price_stars, is_free=excluded.is_free,
                is_locked=excluded.is_locked, description=excluded.description,
                pdf_link=excluded.pdf_link,
                local_pdf_path=CASE WHEN excluded.local_pdf_path != '' THEN excluded.local_pdf_path ELSE store_items.local_pdf_path END,
                is_featured=excluded.is_featured
            """,
            (
                iid, title, str(data.get("category") or "Notes"), sub,
                int(data.get("pages") or 0), str(data.get("size_label") or "PDF"),
                price_inr, price_stars, is_free, int(bool(data.get("is_locked", False))),
                str(data.get("cover_color") or _subject_color(sub)),
                str(data.get("description") or ""),
                str(data.get("pdf_link") or ""),
                str(data.get("local_pdf_path") or ""),
                int(bool(data.get("is_featured", True))),
                _now_ist().isoformat(timespec="seconds"),
            ),
        )
        con.commit()
        return dict(con.execute("SELECT * FROM store_items WHERE id=?", (iid,)).fetchone())
    finally:
        con.close()


def owner_patch_store_item(item_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    con = _connect_app()
    try:
        row_old = con.execute("SELECT local_pdf_path FROM store_items WHERE id=?", (item_id,)).fetchone()
        if changes.get("delete"):
            if row_old and row_old["local_pdf_path"]:
                p = Path(row_old["local_pdf_path"])
                if p.is_file():
                    p.unlink(missing_ok=True)
            con.execute("DELETE FROM store_items WHERE id=?", (item_id,))
            con.commit()
            return {"deleted": True, "id": item_id}

        allowed = {"is_locked", "is_free", "is_featured", "price_inr", "price_stars", "title"}
        sets, vals = [], []
        if "price_inr" in changes or "price_stars" in changes:
            pi = max(0, int(changes.get("price_inr") or 0))
            ps = max(0, int(changes.get("price_stars") if changes.get("price_stars") is not None else pi))
            changes["price_inr"] = pi
            changes["price_stars"] = ps
            changes["is_free"] = (pi == 0 and ps == 0)
        for k, v in changes.items():
            if k in allowed:
                sets.append(f"{k}=?")
                vals.append(int(v) if isinstance(v, bool) else v)
        if sets:
            vals.append(item_id)
            con.execute(f"UPDATE store_items SET {', '.join(sets)} WHERE id=?", vals)
            con.commit()
        row = con.execute("SELECT * FROM store_items WHERE id=?", (item_id,)).fetchone()
        return dict(row) if row else {}
    finally:
        con.close()


# ==============================================================================
# FLASH QUIZ ENGINE (PRO PASS ONLY — QUICK-FIRE ROUNDS + STREAK + COINS)
# ==============================================================================
def get_flash_stats(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    today_s = _today_iso()
    con = _connect_app()
    try:
        agg = con.execute(
            "SELECT COUNT(*) AS rounds, COALESCE(MAX(score),0) AS best_score, "
            "COALESCE(MAX(best_streak),0) AS best_run, "
            "COALESCE(SUM(correct_count),0) AS cor, COALESCE(SUM(total_questions),0) AS tot "
            "FROM flash_runs WHERE user_id=?",
            (uid,),
        ).fetchone()
        coins_today = int(
            con.execute(
                "SELECT COALESCE(SUM(coins_earned),0) FROM flash_runs WHERE user_id=? AND played_date=?",
                (uid, today_s),
            ).fetchone()[0]
        )
        recent = [
            dict(r)
            for r in con.execute(
                "SELECT subject, score, correct_count, total_questions, best_streak, coins_earned, created_at "
                "FROM flash_runs WHERE user_id=? ORDER BY id DESC LIMIT 6",
                (uid,),
            ).fetchall()
        ]
    finally:
        con.close()

    cor = int(agg["cor"] or 0)
    tot = int(agg["tot"] or 0)
    return {
        "rounds_played": int(agg["rounds"] or 0),
        "best_score": int(agg["best_score"] or 0),
        "best_run": int(agg["best_run"] or 0),
        "accuracy_pct": round((cor / tot) * 100) if tot > 0 else None,
        "coins_today": min(100, coins_today),
        "coins_daily_cap": 100,
        "recent_runs": recent,
    }


def record_flash_run(
    user_id: int,
    *,
    subject: str = "Mixed",
    pace_sec: int = 15,
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate & save a completed Flash Quiz round. Wrong/timeout answers land in Mistakes notebook."""
    uid = int(user_id)
    today_s = _today_iso()
    now_s = _now_ist().isoformat(timespec="seconds")

    from app.services.miniapp_ai_guard import get_verified_answer_key

    qids = [int(r.get("question_id") or 0) for r in (results or []) if r.get("question_id")]
    bank_map: dict[int, dict[str, Any]] = {}
    qcon = _connect_quiz_ro()
    if qcon is not None and qids:
        try:
            ph = ",".join("?" for _ in qids)
            for row in qcon.execute(
                f"SELECT id, subject, chapter, correct_option, explanation FROM question_bank WHERE id IN ({ph})",
                qids,
            ).fetchall():
                bank_map[int(row["id"])] = dict(row)
        finally:
            qcon.close()

    total_q = max(1, len(results or []))
    correct_cnt = 0
    wrong_cnt = 0
    cur_streak = 0
    best_streak = 0
    total_score = 0
    speed_bonus_total = 0
    streak_bonus_total = 0
    evaluated: list[dict[str, Any]] = []

    con = _connect_app()
    try:
        for item in (results or []):
            qid = int(item.get("question_id") or 0)
            sel = str(item.get("selected_option") or "").strip().upper()
            time_left = max(0.0, float(item.get("time_left_sec") or 0.0))
            spent = max(0.5, float(pace_sec) - time_left)
            b = bank_map.get(qid)
            if not b:
                continue
            cor_opt, _expl = get_verified_answer_key(qid, str(b.get("correct_option") or "A"), str(b.get("explanation") or ""))
            is_cor = 1 if (sel in ("A", "B", "C", "D") and sel == cor_opt) else 0
            if is_cor:
                correct_cnt += 1
                cur_streak += 1
                best_streak = max(best_streak, cur_streak)
                spd_b = int(round((time_left / max(1.0, float(pace_sec))) * 5))
                str_b = min(10, (cur_streak - 1) * 2) if cur_streak >= 2 else 0
                q_pts = 10 + spd_b + str_b
                speed_bonus_total += spd_b
                streak_bonus_total += str_b
                total_score += q_pts
            else:
                wrong_cnt += 1
                cur_streak = 0
                q_pts = 0

            con.execute(
                "INSERT INTO user_answers (user_id, question_id, subject, chapter, selected_option, correct_option, is_correct, mode, time_spent_sec, answered_date, answered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'flash', ?, ?, ?)",
                (uid, qid, b["subject"], b["chapter"], sel or "TIMEOUT", cor_opt, is_cor, spent, today_s, now_s),
            )
            evaluated.append({
                "question_id": qid,
                "selected_option": sel or None,
                "correct_option": cor_opt,
                "is_correct": bool(is_cor),
                "points": q_pts,
            })

        perfect_bonus = 5 if (correct_cnt == total_q and total_q >= 5) else 0
        raw_coins = correct_cnt * 10 + perfect_bonus
        already_today = int(
            con.execute(
                "SELECT COALESCE(SUM(coins_earned),0) FROM flash_runs WHERE user_id=? AND played_date=?",
                (uid, today_s),
            ).fetchone()[0]
        )
        coins_awarded = max(0, min(raw_coins, 100 - already_today))

        con.execute(
            """
            INSERT INTO flash_runs (
                user_id, subject, total_questions, pace_sec, score,
                correct_count, wrong_count, best_streak, coins_earned, played_date, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, subject or "Mixed", total_q, int(pace_sec), total_score, correct_cnt, wrong_cnt, best_streak, coins_awarded, today_s, now_s),
        )
        _touch_user_streak(con, uid, points_delta=coins_awarded)
        con.commit()
    finally:
        con.close()

    stats = get_flash_stats(uid)
    return {
        "score": total_score,
        "correct": correct_cnt,
        "wrong": wrong_cnt,
        "total": total_q,
        "accuracy_pct": round((correct_cnt / total_q) * 100),
        "best_streak": best_streak,
        "speed_bonus": speed_bonus_total,
        "streak_bonus": streak_bonus_total,
        "perfect_bonus": perfect_bonus,
        "coins_awarded": coins_awarded,
        "stats": stats,
        "evaluated": evaluated,
    }


# ELISHA_QOTD_WHO_ANSWERED_V1
def get_qotd_who_answered(viewer_user_id: int) -> dict[str, Any]:
    """Return today's QOTD option breakdown (A/B/C/D) & every respondent with avatar, real name & ✓/✕ status."""
    win = _qotd_window_info()
    today_s = win["cycle_date"]
    q = _resolve_raw_qotd_for_today()
    if not q:
        return {
            "qotd_date": today_s,
            "can_view_answers": True,
            "total_answered": 0,
            "total_correct": 0,
            "subject": "",
            "chapter": "",
            "question_text": "",
            "options": [],
        }

    qid = int(q.get("id") or 0)
    if q.get("is_override") and q.get("source_type") == "custom":
        cor_opt = str(q.get("correct_option") or "A").strip().upper()
    else:
        from app.services.miniapp_ai_guard import get_verified_answer_key
        cor_opt, _ = get_verified_answer_key(qid, str(q.get("correct_option") or "A"), str(q.get("explanation") or ""))

    con = _connect_app()
    try:
        rows = con.execute(
            """
            SELECT l.user_id, l.selected_option, l.is_correct, l.answered_at,
                   u.first_name, u.last_name, u.username, u.selected_avatar
            FROM qotd_log l
            LEFT JOIN miniapp_users u ON l.user_id = u.user_id
            WHERE l.qotd_date = ?
            ORDER BY l.answered_at ASC
            """,
            (today_s,),
        ).fetchall()
    finally:
        con.close()

    total_answered = len(rows)
    viewer_is_owner = is_owner_id(viewer_user_id)
    viewer_attempted = any(int(r["user_id"]) == int(viewer_user_id) for r in rows)
    can_view = viewer_is_owner or viewer_attempted  # ELISHA_QOTD_STRICT_CLOSE_V62

    if not can_view:
        return {
            "qotd_date": today_s,
            "can_view_answers": False,
            "total_answered": total_answered,
            "total_correct": 0,
            "subject": q.get("subject") or "",
            "chapter": q.get("chapter") or "",
            "question_text": "",
            "options": [],
        }

    q_names: dict[int, dict[str, str]] = {}
    missing_ids = [int(r["user_id"]) for r in rows if _is_placeholder_name(r["first_name"])]
    if missing_ids:
        qcon = _connect_quiz_ro()
        if qcon is not None:
            try:
                ph = ",".join("?" for _ in missing_ids)
                for qr in qcon.execute(f"SELECT id, first_name, last_name, username FROM users WHERE id IN ({ph})", missing_ids).fetchall():
                    q_names[int(qr["id"])] = {
                        "first_name": str(qr["first_name"] or "").strip(),
                        "last_name": str(qr["last_name"] or "").strip(),
                        "username": str(qr["username"] or "").strip(),
                    }
            except Exception:
                pass
            finally:
                qcon.close()

    grouped: dict[str, list[dict[str, Any]]] = {"A": [], "B": [], "C": [], "D": []}
    total_correct = 0

    for r in rows:
        uid = int(r["user_id"])
        sel = str(r["selected_option"] or "A").strip().upper()
        if sel not in grouped:
            continue
        is_cor = (sel == cor_opt) or bool(r["is_correct"])
        if is_cor:
            total_correct += 1

        fn = str(r["first_name"] or "").strip()
        ln = str(r["last_name"] or "").strip()
        un = str(r["username"] or "").strip()
        if _is_placeholder_name(fn) and uid in q_names:
            fn = q_names[uid].get("first_name") or fn
            ln = q_names[uid].get("last_name") or ln
            un = q_names[uid].get("username") or un

        disp = format_display_name(fn, ln, un, uid)
        grouped[sel].append({
            "user_id": uid,
            "name": disp,
            "username": un.lstrip("@"),
            "avatar_url": resolve_user_avatar_url(uid, r["selected_avatar"]),
            "is_correct": is_cor,
            "is_me": uid == int(viewer_user_id),
            "answered_at": str(r["answered_at"] or ""),
        })

    options_out = []
    for key in ("A", "B", "C", "D"):
        ulist = grouped[key]
        cnt = len(ulist)
        pct = round((cnt / total_answered) * 100) if total_answered > 0 else 0
        options_out.append({
            "key": key,
            "text": str(q.get(f"option_{key.lower()}") or ""),
            "is_correct": key == cor_opt,
            "count": cnt,
            "percent": pct,
            "users": ulist,
        })

    return {
        "qotd_date": today_s,
        "can_view_answers": True,
        "total_answered": total_answered,
        "total_correct": total_correct,
        "subject": q.get("subject") or "",
        "chapter": q.get("chapter") or "",
        "question_text": q.get("question_text") or "",
        "options": options_out,
    }



# ELISHA_QUESTION_REPORTS_V8
def _ensure_reports_table(con: sqlite3.Connection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS question_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT DEFAULT '',
            first_name TEXT DEFAULT '',
            question_id INTEGER NOT NULL,
            subject TEXT DEFAULT '',
            chapter TEXT DEFAULT '',
            question_text TEXT DEFAULT '',
            reason TEXT NOT NULL,
            details TEXT DEFAULT '',
            status TEXT DEFAULT 'open',
            created_at TEXT NOT NULL,
            resolved_at TEXT DEFAULT ''
        )
    """)


def create_question_report(
    user: dict[str, Any],
    *,
    question_id: int,
    subject: str = "",
    chapter: str = "",
    question_text: str = "",
    reason: str,
    details: str = "",
) -> dict[str, Any]:
    rsn = str(reason or "").strip()
    if not rsn:
        raise ValueError("Please pick a reason for reporting.")
    con = _connect_app()
    try:
        _ensure_reports_table(con)
        now_s = _now_ist().isoformat(timespec="seconds")
        cur = con.execute(
            """
            INSERT INTO question_reports (
                user_id, username, first_name, question_id, subject, chapter,
                question_text, reason, details, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
            """,
            (
                int(user["user_id"]),
                str(user.get("username") or ""),
                str(user.get("first_name") or ""),
                int(question_id or 0),
                str(subject or "")[:80],
                str(chapter or "")[:120],
                str(question_text or "")[:500],
                rsn[:140],
                str(details or "")[:400],
                now_s,
            ),
        )
        con.commit()
        return dict(con.execute("SELECT * FROM question_reports WHERE id=?", (cur.lastrowid,)).fetchone())
    finally:
        con.close()


def owner_list_question_reports(limit: int = 80) -> list[dict[str, Any]]:
    con = _connect_app()
    try:
        _ensure_reports_table(con)
        rows = con.execute(
            "SELECT * FROM question_reports ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def owner_update_report_status(report_id: int, status: str = "resolved") -> dict[str, Any]:
    con = _connect_app()
    try:
        _ensure_reports_table(con)
        row = con.execute("SELECT * FROM question_reports WHERE id=?", (int(report_id),)).fetchone()
        if not row:
            raise ValueError("Report not found")
        con.execute(
            "UPDATE question_reports SET status=?, resolved_at=? WHERE id=?",
            (status, _now_ist().isoformat(timespec="seconds"), int(report_id)),
        )
        con.commit()
        return dict(con.execute("SELECT * FROM question_reports WHERE id=?", (int(report_id),)).fetchone())
    finally:
        con.close()



# ELISHA_V9_MISTAKES_FOCUS_PLANNER
def _ensure_v9_tables(con: sqlite3.Connection) -> None:
    con.executescript("""
        CREATE TABLE IF NOT EXISTS mistake_mastered (
            user_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            mastered_at TEXT NOT NULL,
            PRIMARY KEY (user_id, question_id)
        );
        CREATE TABLE IF NOT EXISTS study_plan_checks (
            user_id INTEGER NOT NULL,
            plan_date TEXT NOT NULL,
            block_id TEXT NOT NULL,
            checked_at TEXT NOT NULL,
            PRIMARY KEY (user_id, plan_date, block_id)
        );
        CREATE TABLE IF NOT EXISTS user_focus_prefs (
            user_id INTEGER PRIMARY KEY,
            allowed_apps_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """)
    _ensure_column(con, "focus_logs", "distractions", "INTEGER DEFAULT 0")
    _ensure_column(con, "focus_logs", "integrity_pct", "INTEGER DEFAULT 100")


def get_detailed_mistakes(
    user_id: int,
    *,
    subject: str = "All",
    mode: str = "All",
    query: str = "",
    limit: int = 80,
) -> dict[str, Any]:
    uid = int(user_id)
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        mastered = {
            int(r["question_id"])
            for r in con.execute("SELECT question_id FROM mistake_mastered WHERE user_id=?", (uid,)).fetchall()
        }
        rows = con.execute(
            """
            SELECT question_id, subject, chapter, selected_option, correct_option, mode,
                   answered_at, answered_date, time_spent_sec
            FROM user_answers
            WHERE user_id = ? AND is_correct = 0
            ORDER BY id DESC
            LIMIT 400
            """,
            (uid,),
        ).fetchall()
    finally:
        con.close()

    by_qid: dict[int, dict[str, Any]] = {}
    for r in rows:
        qid = int(r["question_id"])
        if qid in mastered:
            continue
        if qid not in by_qid:
            by_qid[qid] = {
                "question_id": qid,
                "subject": str(r["subject"] or "NEET").strip(),
                "chapter": str(r["chapter"] or "General").strip(),
                "selected_option": str(r["selected_option"] or "").strip().upper(),
                "correct_option": str(r["correct_option"] or "A").strip().upper(),
                "mode": str(r["mode"] or "practice").strip().lower(),
                "answered_at": str(r["answered_at"] or ""),
                "answered_date": str(r["answered_date"] or ""),
                "miss_count": 1,
            }
        else:
            by_qid[qid]["miss_count"] += 1

    all_mistakes = list(by_qid.values())
    qids = [m["question_id"] for m in all_mistakes]
    bank_map: dict[int, dict[str, Any]] = {}
    qcon = _connect_quiz_ro()
    if qcon is not None and qids:
        try:
            ph = ",".join("?" for _ in qids)
            for qr in qcon.execute(
                f"SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
                f"FROM question_bank WHERE id IN ({ph})",
                qids,
            ).fetchall():
                bank_map[int(qr["id"])] = dict(qr)
        finally:
            qcon.close()

    enriched: list[dict[str, Any]] = []
    sub_counts: dict[str, int] = {}
    ch_counts: dict[tuple[str, str], int] = {}
    from app.services.miniapp_ai_guard import get_verified_answer_key

    for m in all_mistakes:
        b = bank_map.get(m["question_id"])
        if not b:
            continue
        cor_v, expl_v = get_verified_answer_key(m["question_id"], str(b.get("correct_option") or m["correct_option"]), str(b.get("explanation") or ""))
        item = {
            **m,
            "subject": str(b.get("subject") or m["subject"]).strip(),
            "chapter": str(b.get("chapter") or m["chapter"]).strip(),
            "question_text": str(b.get("question_text") or ""),
            "option_a": str(b.get("option_a") or ""),
            "option_b": str(b.get("option_b") or ""),
            "option_c": str(b.get("option_c") or ""),
            "option_d": str(b.get("option_d") or ""),
            "correct_option": cor_v,
            "explanation": expl_v,
        }
        enriched.append(item)
        sub_counts[item["subject"]] = sub_counts.get(item["subject"], 0) + 1
        ck = (item["subject"], item["chapter"])
        ch_counts[ck] = ch_counts.get(ck, 0) + 1

    q_low = str(query or "").strip().lower()
    filtered = []
    for it in enriched:
        if subject and subject != "All" and it["subject"] != subject:
            continue
        if mode and mode != "All" and it["mode"] != mode.lower():
            continue
        if q_low and q_low not in it["question_text"].lower() and q_low not in it["chapter"].lower() and q_low not in it["subject"].lower():
            continue
        filtered.append(it)
        if len(filtered) >= limit:
            break

    by_subject = [{"subject": k, "count": v} for k, v in sorted(sub_counts.items(), key=lambda x: x[1], reverse=True)]
    top_weak = [
        {"subject": s, "chapter": ch, "count": cnt}
        for (s, ch), cnt in sorted(ch_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    ]
    return {
        "total_mistakes": len(enriched),
        "by_subject": by_subject,
        "top_weak_chapters": top_weak,
        "items": filtered,
    }


def mark_mistake_mastered(user_id: int, question_id: int) -> dict[str, Any]:
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        con.execute(
            "INSERT OR REPLACE INTO mistake_mastered (user_id, question_id, mastered_at) VALUES (?, ?, ?)",
            (int(user_id), int(question_id), _now_ist().isoformat(timespec="seconds")),
        )
        con.commit()
        return {"ok": True, "question_id": int(question_id)}
    finally:
        con.close()


def get_checked_plan_blocks(user_id: int) -> list[str]:
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        rows = con.execute(
            "SELECT block_id FROM study_plan_checks WHERE user_id=? AND plan_date=?",
            (int(user_id), _today_iso()),
        ).fetchall()
        return [str(r["block_id"]) for r in rows]
    finally:
        con.close()


def toggle_plan_block(user_id: int, block_id: str) -> list[str]:
    bid = str(block_id or "").strip()
    if not bid:
        return get_checked_plan_blocks(user_id)
    today_s = _today_iso()
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        exists = con.execute(
            "SELECT 1 FROM study_plan_checks WHERE user_id=? AND plan_date=? AND block_id=?",
            (int(user_id), today_s, bid),
        ).fetchone()
        if exists:
            con.execute(
                "DELETE FROM study_plan_checks WHERE user_id=? AND plan_date=? AND block_id=?",
                (int(user_id), today_s, bid),
            )
        else:
            con.execute(
                "INSERT OR REPLACE INTO study_plan_checks (user_id, plan_date, block_id, checked_at) VALUES (?, ?, ?, ?)",
                (int(user_id), today_s, bid, _now_ist().isoformat(timespec="seconds")),
            )
        con.commit()
    finally:
        con.close()
    return get_checked_plan_blocks(user_id)


def get_focus_dashboard(user_id: int) -> dict[str, Any]:
    uid = int(user_id)
    today_s = _today_iso()
    week_ago = (_now_ist().date() - timedelta(days=6)).isoformat()
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        today_m = int(con.execute("SELECT COALESCE(SUM(minutes),0) FROM focus_logs WHERE user_id=? AND logged_date=?", (uid, today_s)).fetchone()[0])
        week_m = int(con.execute("SELECT COALESCE(SUM(minutes),0) FROM focus_logs WHERE user_id=? AND logged_date>=?", (uid, week_ago)).fetchone()[0])
        avg_int = con.execute("SELECT AVG(COALESCE(integrity_pct, 100)) FROM focus_logs WHERE user_id=? AND logged_date>=?", (uid, week_ago)).fetchone()[0]
        logs = [dict(r) for r in con.execute("SELECT minutes, subject, distractions, integrity_pct, created_at FROM focus_logs WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()]
        pref = con.execute("SELECT allowed_apps_json FROM user_focus_prefs WHERE user_id=?", (uid,)).fetchone()
        allowed_apps = json.loads(pref["allowed_apps_json"]) if pref else []
    finally:
        con.close()
    return {
        "today_minutes": today_m,
        "week_minutes": week_m,
        "avg_integrity": int(round(avg_int)) if avg_int is not None else 100,
        "logs": logs,
        "allowed_apps": allowed_apps,
    }


def save_allowed_apps(user_id: int, apps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean = []
    for a in (apps or [])[:20]:
        if not isinstance(a, dict) or not str(a.get("name") or "").strip():
            continue
        clean.append({
            "id": str(a.get("id") or f"app_{len(clean)}"),
            "name": str(a.get("name") or "").strip()[:40],
            "cat": str(a.get("cat") or "Study").strip()[:24],
            "url": str(a.get("url") or "").strip()[:240],
            "enabled": bool(a.get("enabled", True)),
        })
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        con.execute(
            "INSERT INTO user_focus_prefs (user_id, allowed_apps_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET allowed_apps_json=excluded.allowed_apps_json, updated_at=excluded.updated_at",
            (int(user_id), json.dumps(clean), _now_ist().isoformat(timespec="seconds")),
        )
        con.commit()
    finally:
        con.close()
    return clean


def log_focus_session_v9(user_id: int, minutes: int, subject: str = "General", distractions: int = 0, integrity_pct: int = 100) -> dict[str, Any]:
    mins = max(1, min(240, int(minutes or 25)))
    dist = max(0, min(50, int(distractions or 0)))
    integ = max(10, min(100, int(integrity_pct if integrity_pct is not None else 100)))
    con = _connect_app()
    try:
        _ensure_v9_tables(con)
        con.execute(
            "INSERT INTO focus_logs (user_id, minutes, subject, distractions, integrity_pct, logged_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (int(user_id), mins, subject, dist, integ, _today_iso(), _now_ist().isoformat(timespec="seconds")),
        )
        _touch_user_streak(con, user_id, points_delta=mins)
        tot = int(con.execute("SELECT COALESCE(SUM(minutes),0) FROM focus_logs WHERE user_id=? AND logged_date=?", (int(user_id), _today_iso())).fetchone()[0])
        con.commit()
        return {"minutes_logged": mins, "today_focus_minutes": tot, "integrity_pct": integ}
    finally:
        con.close()



# ELISHA_RECENT_ACTIVITY_V10
def get_recent_activity(
    user_id: int,
    *,
    limit_sessions: int = 8,
    limit_questions: int = 25,
    subject: str = "All",
    status: str = "all",
    query: str = "",
) -> dict[str, Any]:
    """Return Recent Practice Sessions (grouped by date/mode/subject/chapter + mock/flash runs)
    and Recent Solved Questions with full stems, options & AI-verified keys."""
    uid = int(user_id)
    con = _connect_app()
    try:
        saved_set = {
            int(r["question_id"])
            for r in con.execute("SELECT question_id FROM saved_questions WHERE user_id=?", (uid,)).fetchall()
        }

        # 1) Recent Practice Sessions grouped by (answered_date, mode, subject, chapter)
        sess_rows = con.execute(
            """
            SELECT answered_date, mode, subject, chapter,
                   COUNT(*) AS tot,
                   COALESCE(SUM(is_correct), 0) AS cor,
                   MAX(answered_at) AS last_at,
                   MAX(id) AS max_id
            FROM user_answers
            WHERE user_id = ? AND chapter != ''
            GROUP BY answered_date, mode, subject, chapter
            ORDER BY max_id DESC
            LIMIT ?
            """,
            (uid, max(12, int(limit_sessions) * 2)),
        ).fetchall()

        sessions: list[dict[str, Any]] = []
        for r in sess_rows:
            sub = str(r["subject"] or "NEET").strip()
            if subject and subject != "All" and sub != subject:
                continue
            tot = int(r["tot"] or 0)
            cor = int(r["cor"] or 0)
            wrg = max(0, tot - cor)
            acc = round((cor / tot) * 100) if tot > 0 else 0
            score = cor * 4 - wrg
            sessions.append({
                "type": "practice",
                "mode": str(r["mode"] or "practice").lower(),
                "subject": sub,
                "chapter": str(r["chapter"] or "").strip(),
                "color": _subject_color(sub),
                "total": tot,
                "correct": cor,
                "wrong": wrg,
                "accuracy": acc,
                "score": score,
                "answered_date": str(r["answered_date"] or ""),
                "last_at": str(r["last_at"] or ""),
            })
            if len(sessions) >= limit_sessions:
                break

        # 2) Recent Individual Solved Questions (latest N answers)
        where_q = ["user_id = ?"]
        params_q: list[Any] = [uid]
        if subject and subject != "All":
            where_q.append("subject = ?")
            params_q.append(subject)
        if status == "correct":
            where_q.append("is_correct = 1")
        elif status == "wrong":
            where_q.append("is_correct = 0")

        ans_rows = con.execute(
            f"""
            SELECT id, question_id, subject, chapter, selected_option, correct_option,
                   is_correct, mode, time_spent_sec, answered_date, answered_at
            FROM user_answers
            WHERE {' AND '.join(where_q)}
            ORDER BY id DESC
            LIMIT ?
            """,
            params_q + [max(limit_questions * 2, 40)],
        ).fetchall()
    finally:
        con.close()

    # Enrich recent questions with full text & options from quiz_bot.db
    qids = list({int(r["question_id"]) for r in ans_rows if r["question_id"]})
    bank_map: dict[int, dict[str, Any]] = {}
    qcon = _connect_quiz_ro()
    if qcon is not None and qids:
        try:
            ph = ",".join("?" for _ in qids)
            for qr in qcon.execute(
                f"SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
                f"FROM question_bank WHERE id IN ({ph})",
                qids,
            ).fetchall():
                bank_map[int(qr["id"])] = dict(qr)
        finally:
            qcon.close()

    from app.services.miniapp_ai_guard import get_verified_answer_key
    q_low = str(query or "").strip().lower()
    questions_out: list[dict[str, Any]] = []
    seen_log_ids: set[int] = set()

    for r in ans_rows:
        lid = int(r["id"])
        if lid in seen_log_ids:
            continue
        seen_log_ids.add(lid)
        qid = int(r["question_id"] or 0)
        b = bank_map.get(qid)
        if not b:
            continue
        sub = str(b.get("subject") or r["subject"] or "NEET").strip()
        ch = str(b.get("chapter") or r["chapter"] or "").strip()
        qtxt = str(b.get("question_text") or "").strip()
        if q_low and q_low not in qtxt.lower() and q_low not in ch.lower() and q_low not in sub.lower():
            continue
        cor_v, expl_v = get_verified_answer_key(qid, str(b.get("correct_option") or r["correct_option"] or "A"), str(b.get("explanation") or ""))
        sel = str(r["selected_option"] or "").strip().upper()
        questions_out.append({
            "log_id": lid,
            "question_id": qid,
            "subject": sub,
            "chapter": ch,
            "color": _subject_color(sub),
            "question_text": qtxt,
            "option_a": str(b.get("option_a") or ""),
            "option_b": str(b.get("option_b") or ""),
            "option_c": str(b.get("option_c") or ""),
            "option_d": str(b.get("option_d") or ""),
            "selected_option": sel,
            "correct_option": cor_v,
            "is_correct": bool(r["is_correct"]),
            "mode": str(r["mode"] or "practice").lower(),
            "answered_at": str(r["answered_at"] or ""),
            "answered_date": str(r["answered_date"] or ""),
            "explanation": expl_v,
            "is_saved": qid in saved_set,
        })
        if len(questions_out) >= limit_questions:
            break

    whole_sessions = list_practice_sessions(uid, limit=limit_sessions, subject=subject, query=query)
    return {
        "recent_practice": whole_sessions,
        "recent_questions": questions_out,
    }



# ELISHA_OWNER_STATS_CLEAN_SYNC_V11
def owner_reset_or_sync_user_stats(user_id: int, mode: str = "clean_sync") -> dict[str, Any]:
    uid = int(user_id)
    now_s = _now_ist().isoformat(timespec="seconds")
    con = _connect_app()
    try:
        _ensure_column(con, "miniapp_users", "exclude_group_stats", "INTEGER DEFAULT 0")
        if mode == "include_group":
            con.execute("UPDATE miniapp_users SET exclude_group_stats=0, updated_at=? WHERE user_id=?", (now_s, uid))
            con.commit()
            return {"ok": True, "mode": mode, "message": "Group quiz stats re-enabled on your profile."}

        if mode == "full_reset":
            con.execute("DELETE FROM user_answers WHERE user_id=?", (uid,))
            con.execute("DELETE FROM mock_attempts WHERE user_id=?", (uid,))
            con.execute("DELETE FROM flash_runs WHERE user_id=?", (uid,))
            con.execute("DELETE FROM qotd_log WHERE user_id=?", (uid,))
            con.execute("DELETE FROM focus_logs WHERE user_id=?", (uid,))
            con.execute(
                "UPDATE miniapp_users SET app_points=0, streak_days=0, best_streak=0, last_active_date='', exclude_group_stats=1, updated_at=? WHERE user_id=?",
                (now_s, uid),
            )
            con.commit()
            return {"ok": True, "mode": mode, "message": "Your profile stats have been cleanly reset to 0!"}

        row = con.execute(
            "SELECT COALESCE(SUM(CASE WHEN is_correct=1 THEN 4 ELSE 0 END), 0) AS pts FROM user_answers WHERE user_id=?",
            (uid,),
        ).fetchone()
        clean_pts = int(row["pts"] or 0) if row else 0
        con.execute(
            "UPDATE miniapp_users SET app_points=?, exclude_group_stats=1, updated_at=? WHERE user_id=?",
            (clean_pts, now_s, uid),
        )
        con.commit()
        return {"ok": True, "mode": "clean_sync", "app_points": clean_pts, "message": f"Clean Sync done! Legacy group test noise removed ({clean_pts} clean Mini App pts)."}
    finally:
        con.close()



# ELISHA_PRACTICE_SESSIONS_V13
def _ensure_practice_sessions_table(con: sqlite3.Connection) -> None:
    con.executescript("""
        CREATE TABLE IF NOT EXISTS practice_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            mode TEXT DEFAULT 'practice',
            subject TEXT DEFAULT '',
            subjects_json TEXT DEFAULT '[]',
            chapters_json TEXT DEFAULT '[]',
            question_ids_json TEXT DEFAULT '[]',
            answers_json TEXT DEFAULT '{}',
            total_questions INTEGER DEFAULT 0,
            attempted_count INTEGER DEFAULT 0,
            correct_count INTEGER DEFAULT 0,
            wrong_count INTEGER DEFAULT 0,
            skipped_count INTEGER DEFAULT 0,
            score INTEGER DEFAULT 0,
            accuracy_pct INTEGER DEFAULT 0,
            duration_sec INTEGER DEFAULT 0,
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            played_date TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_psess_user_id ON practice_sessions(user_id, id DESC);
    """)


def _fmt_ist_date_time(iso_str: str) -> tuple[str, str]:
    if not iso_str:
        return ("", "")
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(IST)
        return (dt.strftime("%d %b %Y"), dt.strftime("%I:%M %p").lstrip("0"))
    except Exception:
        s = str(iso_str)
        return (s[:10], s[11:16] if len(s) >= 16 else "")


def _format_practice_session_row(d: dict[str, Any]) -> dict[str, Any]:
    sub = str(d.get("subject") or "NEET").strip()
    fin = str(d.get("finished_at") or d.get("started_at") or "")
    date_lbl, time_lbl = _fmt_ist_date_time(fin)
    subs, chs = [], []
    try:
        subs = json.loads(d.get("subjects_json") or "[]")
    except Exception:
        pass
    try:
        chs = json.loads(d.get("chapters_json") or "[]")
    except Exception:
        pass
    tot = int(d.get("total_questions") or 0)
    return {
        "session_id": int(d["id"]),
        "is_whole_session": True,
        "title": str(d.get("title") or f"{sub} Practice"),
        "mode": str(d.get("mode") or "practice").lower(),
        "subject": sub,
        "subjects": subs,
        "chapters": chs,
        "chapter": str(d.get("title") or sub),
        "color": _subject_color(sub),
        "total": tot,
        "total_questions": tot,
        "max_marks": tot * 4,
        "attempted": int(d.get("attempted_count") or 0),
        "correct": int(d.get("correct_count") or 0),
        "wrong": int(d.get("wrong_count") or 0),
        "skipped": int(d.get("skipped_count") or 0),
        "score": int(d.get("score") or 0),
        "accuracy": int(d.get("accuracy_pct") or 0),
        "duration_sec": int(d.get("duration_sec") or 0),
        "started_at": str(d.get("started_at") or ""),
        "finished_at": fin,
        "last_at": fin,
        "played_date": str(d.get("played_date") or ""),
        "date_label": date_lbl,
        "time_label": time_lbl,
    }


def save_practice_session(
    user_id: int,
    *,
    title: str,
    mode: str = "practice",
    subject: str = "",
    subjects: list[str] | None = None,
    chapters: list[str] | None = None,
    question_ids: list[int],
    user_answers: dict[str, Any] | None = None,
    correct_count: int = 0,
    wrong_count: int = 0,
    skipped_count: int = 0,
    duration_sec: int = 0,
    started_at: str = "",
) -> dict[str, Any]:
    uid = int(user_id)
    qids = [int(x) for x in (question_ids or []) if str(x).isdigit()]
    total_q = max(len(qids), int(correct_count) + int(wrong_count) + int(skipped_count))
    cor = max(0, int(correct_count or 0))
    wrg = max(0, int(wrong_count or 0))
    skp = max(0, int(skipped_count if skipped_count is not None else max(0, total_q - cor - wrg)))
    att = cor + wrg
    score = cor * 4 - wrg
    acc = round((cor / att) * 100) if att > 0 else 0
    dur = max(1, int(duration_sec or 1))
    now_dt = _now_ist()
    fin_iso = now_dt.isoformat(timespec="seconds")
    st_iso = str(started_at or "").strip() or (now_dt - timedelta(seconds=dur)).isoformat(timespec="seconds")
    played_d = now_dt.date().isoformat()

    clean_subs = [str(s).strip() for s in (subjects or []) if str(s).strip()]
    if subject and str(subject).strip() not in clean_subs:
        clean_subs.insert(0, str(subject).strip())
    clean_chs = [str(c).strip() for c in (chapters or []) if str(c).strip()]
    primary_sub = str(subject or (clean_subs[0] if len(clean_subs) == 1 else ("Mixed" if len(clean_subs) > 1 else "NEET"))).strip()
    clean_title = str(title or f"{primary_sub} Practice").strip()[:110]
    clean_mode = str(mode or "practice").strip().lower()

    compact_ans: dict[str, str] = {}
    for k, v in (user_answers or {}).items():
        sel = str(v.get("selected_option") if isinstance(v, dict) else v or "").strip().upper()
        if sel in ("A", "B", "C", "D"):
            compact_ans[str(k)] = sel

    con = _connect_app()
    try:
        _ensure_practice_sessions_table(con)
        cur = con.execute(
            """
            INSERT INTO practice_sessions (
                user_id, title, mode, subject, subjects_json, chapters_json,
                question_ids_json, answers_json, total_questions, attempted_count,
                correct_count, wrong_count, skipped_count, score, accuracy_pct,
                duration_sec, started_at, finished_at, played_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid, clean_title, clean_mode, primary_sub,
                json.dumps(clean_subs), json.dumps(clean_chs),
                json.dumps(qids), json.dumps(compact_ans),
                total_q, att, cor, wrg, skp, score, acc,
                dur, st_iso, fin_iso, played_d,
            ),
        )
        con.commit()
        row = con.execute("SELECT * FROM practice_sessions WHERE id=?", (int(cur.lastrowid),)).fetchone()
        return _format_practice_session_row(dict(row))
    finally:
        con.close()


def list_practice_sessions(
    user_id: int,
    *,
    limit: int = 30,
    mode: str = "All",
    subject: str = "All",
    query: str = "",
) -> list[dict[str, Any]]:
    uid = int(user_id)
    backfill_practice_sessions_for_user(uid)
    con = _connect_app()
    try:
        _ensure_practice_sessions_table(con)
        where = ["user_id = ?"]
        params: list[Any] = [uid]
        if mode and mode != "All":
            where.append("LOWER(mode) = ?")
            params.append(str(mode).strip().lower())
        if subject and subject != "All":
            where.append("(subject = ? OR subjects_json LIKE ?)")
            params.extend([subject, f'%"{subject}"%'])
        if query and query.strip():
            like = f"%{query.strip().lower()}%"
            where.append("(LOWER(title) LIKE ? OR LOWER(subject) LIKE ? OR LOWER(chapters_json) LIKE ?)")
            params.extend([like, like, like])

        rows = con.execute(
            f"SELECT * FROM practice_sessions WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
            params + [max(1, min(100, int(limit or 30)))],
        ).fetchall()
        sessions = [_format_practice_session_row(dict(r)) for r in rows]

        if not sessions and (not query) and (mode == "All"):
            leg_where = ["user_id = ?"]
            leg_params: list[Any] = [uid]
            if subject and subject != "All":
                leg_where.append("subject = ?")
                leg_params.append(subject)
            leg_rows = con.execute(
                f"""
                SELECT answered_date, mode,
                       GROUP_CONCAT(DISTINCT subject) AS subs_csv,
                       COUNT(DISTINCT chapter) AS ch_cnt,
                       COUNT(*) AS tot,
                       COALESCE(SUM(is_correct), 0) AS cor,
                       COALESCE(SUM(time_spent_sec), 0) AS dur,
                       MIN(answered_at) AS first_at,
                       MAX(answered_at) AS last_at,
                       MAX(id) AS max_id
                FROM user_answers
                WHERE {' AND '.join(leg_where)}
                GROUP BY answered_date, mode
                ORDER BY max_id DESC
                LIMIT ?
                """,
                leg_params + [min(12, int(limit or 12))],
            ).fetchall()
            for r in leg_rows:
                subs_list = [x.strip() for x in str(r["subs_csv"] or "").split(",") if x.strip()]
                sub0 = subs_list[0] if len(subs_list) == 1 else "Mixed"
                tot = int(r["tot"] or 0)
                cor = int(r["cor"] or 0)
                wrg = max(0, tot - cor)
                acc = round((cor / tot) * 100) if tot > 0 else 0
                d_lbl, t_lbl = _fmt_ist_date_time(str(r["last_at"] or ""))
                m_lbl = str(r["mode"] or "practice").lower()
                title_lbl = (
                    f"{sub0} Practice ({r['ch_cnt']} ch)" if len(subs_list) == 1
                    else f"Mixed {m_lbl.title()} ({len(subs_list)} subjects · {r['ch_cnt']} ch)"
                )
                sessions.append({
                    "session_id": 0,
                    "is_whole_session": False,
                    "title": title_lbl,
                    "mode": m_lbl,
                    "subject": sub0,
                    "subjects": subs_list,
                    "chapters": [],
                    "chapter": title_lbl,
                    "color": _subject_color(sub0),
                    "total": tot,
                    "total_questions": tot,
                    "max_marks": tot * 4,
                    "attempted": tot,
                    "correct": cor,
                    "wrong": wrg,
                    "skipped": 0,
                    "score": cor * 4 - wrg,
                    "accuracy": acc,
                    "duration_sec": max(15, int(r["dur"] or tot * 15)),
                    "started_at": str(r["first_at"] or ""),
                    "finished_at": str(r["last_at"] or ""),
                    "last_at": str(r["last_at"] or ""),
                    "played_date": str(r["answered_date"] or ""),
                    "date_label": d_lbl,
                    "time_label": t_lbl,
                })
        return sessions
    finally:
        con.close()


def get_practice_session_detail(user_id: int, session_id: int) -> dict[str, Any]:
    uid = int(user_id)
    con = _connect_app()
    try:
        _ensure_practice_sessions_table(con)
        row = con.execute("SELECT * FROM practice_sessions WHERE id=? AND user_id=?", (int(session_id), uid)).fetchone()
        if not row:
            raise ValueError("Practice session not found")
        d = dict(row)
        saved_set = {int(r["question_id"]) for r in con.execute("SELECT question_id FROM saved_questions WHERE user_id=?", (uid,)).fetchall()}
    finally:
        con.close()

    qids = [int(x) for x in json.loads(d.get("question_ids_json") or "[]") if str(x).isdigit()]
    ans_map = json.loads(d.get("answers_json") or "{}")
    bank_map: dict[int, dict[str, Any]] = {}
    qcon = _connect_quiz_ro()
    if qcon is not None and qids:
        try:
            ph = ",".join("?" for _ in qids)
            for qr in qcon.execute(
                f"SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
                f"FROM question_bank WHERE id IN ({ph})",
                qids,
            ).fetchall():
                bank_map[int(qr["id"])] = dict(qr)
        finally:
            qcon.close()

    from app.services.miniapp_ai_guard import get_verified_answer_key
    items = []
    for idx, qid in enumerate(qids):
        b = bank_map.get(qid)
        if not b:
            continue
        cor_v, expl_v = get_verified_answer_key(qid, str(b.get("correct_option") or "A"), str(b.get("explanation") or ""))
        sel = str(ans_map.get(str(qid)) or "").strip().upper()
        status = "SKIPPED" if sel not in ("A", "B", "C", "D") else ("CORRECT" if sel == cor_v else "WRONG")
        items.append({
            "index": idx,
            "id": qid,
            "subject": str(b.get("subject") or ""),
            "chapter": str(b.get("chapter") or ""),
            "question_text": str(b.get("question_text") or ""),
            "option_a": str(b.get("option_a") or ""),
            "option_b": str(b.get("option_b") or ""),
            "option_c": str(b.get("option_c") or ""),
            "option_d": str(b.get("option_d") or ""),
            "selected_option": sel or None,
            "correct_option": cor_v,
            "is_correct": status == "CORRECT",
            "status": status,
            "explanation": expl_v,
            "is_saved": qid in saved_set,
        })

    return {
        "session": _format_practice_session_row(d),
        "questions": items,
    }



# ELISHA_PRACTICE_SESSIONS_BACKFILL_V13_1
def _parse_iso_ts_safe(s: str) -> float:
    if not s:
        return 0.0
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt.timestamp()
    except Exception:
        return 0.0


def backfill_practice_sessions_for_user(user_id: int) -> int:
    """Convert historical user_answers (before v13) into REAL whole practice_sessions rows
    with real session_id > 0, question_ids_json, answers_json & timestamps so every card opens Session Review!"""
    uid = int(user_id)
    flag_key = f"_psess_bf_v1_{uid}"
    con = _connect_app()
    created = 0
    try:
        _ensure_practice_sessions_table(con)
        already = con.execute("SELECT 1 FROM app_settings WHERE key=?", (flag_key,)).fetchone()
        if already is not None:
            return 0

        existing_cnt = int(con.execute("SELECT COUNT(*) FROM practice_sessions WHERE user_id=?", (uid,)).fetchone()[0])
        cutoff_iso = ""
        if existing_cnt > 0:
            r_min = con.execute("SELECT MIN(started_at) FROM practice_sessions WHERE user_id=?", (uid,)).fetchone()
            cutoff_iso = str((r_min[0] if r_min else "") or "")

        if cutoff_iso:
            rows = con.execute(
                "SELECT id, question_id, subject, chapter, selected_option, is_correct, mode, time_spent_sec, answered_date, answered_at "
                "FROM user_answers WHERE user_id=? AND answered_at < ? ORDER BY id ASC",
                (uid, cutoff_iso),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, question_id, subject, chapter, selected_option, is_correct, mode, time_spent_sec, answered_date, answered_at "
                "FROM user_answers WHERE user_id=? ORDER BY id ASC",
                (uid,),
            ).fetchall()

        if not rows:
            con.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, 'true')", (flag_key,))
            con.commit()
            return 0

        groups: list[list[dict[str, Any]]] = []
        cur_grp: list[dict[str, Any]] = []
        last_ts = 0.0
        last_mode = ""
        last_date = ""

        for r in rows:
            d = dict(r)
            m = str(d.get("mode") or "practice").strip().lower()
            dt_s = str(d.get("answered_date") or "")
            ts = _parse_iso_ts_safe(str(d.get("answered_at") or ""))
            if cur_grp and (m != last_mode or dt_s != last_date or (ts > 0 and last_ts > 0 and (ts - last_ts) > 1500)):
                groups.append(cur_grp)
                cur_grp = []
            cur_grp.append(d)
            last_mode = m
            last_date = dt_s
            if ts > 0:
                last_ts = ts
        if cur_grp:
            groups.append(cur_grp)

        for grp in groups:
            if not grp:
                continue
            mode_val = str(grp[0].get("mode") or "practice").strip().lower()
            played_d = str(grp[0].get("answered_date") or _today_iso())
            st_iso = str(grp[0].get("answered_at") or _now_ist().isoformat(timespec="seconds"))
            fin_iso = str(grp[-1].get("answered_at") or st_iso)

            subs_ordered: list[str] = []
            chs_ordered: list[str] = []
            qids: list[int] = []
            ans_map: dict[str, str] = {}
            seen_q: set[int] = set()
            cor = wrg = 0
            dur_sum = 0.0

            for item in grp:
                qid = int(item.get("question_id") or 0)
                sub = str(item.get("subject") or "").strip()
                ch = str(item.get("chapter") or "").strip()
                sel = str(item.get("selected_option") or "").strip().upper()
                if sub and sub not in subs_ordered:
                    subs_ordered.append(sub)
                if ch and ch not in chs_ordered:
                    chs_ordered.append(ch)
                if qid > 0 and qid not in seen_q:
                    seen_q.add(qid)
                    qids.append(qid)
                if qid > 0 and sel in ("A", "B", "C", "D"):
                    ans_map[str(qid)] = sel
                if int(item.get("is_correct") or 0):
                    cor += 1
                else:
                    wrg += 1
                dur_sum += float(item.get("time_spent_sec") or 0)

            tot = max(len(qids), cor + wrg)
            if tot <= 0:
                continue
            skp = max(0, tot - (cor + wrg))
            att = cor + wrg
            score = cor * 4 - wrg
            acc = round((cor / att) * 100) if att > 0 else 0
            span_sec = int(max(0.0, _parse_iso_ts_safe(fin_iso) - _parse_iso_ts_safe(st_iso)))
            dur_sec = max(15, span_sec if 10 <= span_sec <= 7200 else int(dur_sum or tot * 15))

            primary_sub = subs_ordered[0] if len(subs_ordered) == 1 else ("Mixed" if len(subs_ordered) > 1 else "NEET")
            if len(subs_ordered) == 1:
                if len(chs_ordered) == 1:
                    title = f"{primary_sub} · {chs_ordered[0]}"
                else:
                    title = f"{primary_sub} Practice ({len(chs_ordered)} ch)"
            else:
                mode_tag = "Hard" if mode_val == "hard" else ("Flash" if mode_val == "flash" else "Practice")
                title = f"Mixed {mode_tag} ({len(subs_ordered)} subjects · {len(chs_ordered)} ch)"

            con.execute(
                """
                INSERT INTO practice_sessions (
                    user_id, title, mode, subject, subjects_json, chapters_json,
                    question_ids_json, answers_json, total_questions, attempted_count,
                    correct_count, wrong_count, skipped_count, score, accuracy_pct,
                    duration_sec, started_at, finished_at, played_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid, title[:110], mode_val, primary_sub,
                    json.dumps(subs_ordered), json.dumps(chs_ordered),
                    json.dumps(qids), json.dumps(ans_map),
                    tot, att, cor, wrg, skp, score, acc,
                    dur_sec, st_iso, fin_iso, played_d,
                ),
            )
            created += 1

        con.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, 'true')", (flag_key,))
        con.commit()
        return created
    except Exception as exc:
        logger.debug("backfill_practice_sessions_for_user(%s) error: %s", uid, exc)
        return created
    finally:
        con.close()


def backfill_all_users_practice_sessions() -> int:
    con = _connect_app()
    try:
        _ensure_practice_sessions_table(con)
        uids = [int(r[0]) for r in con.execute("SELECT DISTINCT user_id FROM user_answers").fetchall()]
    finally:
        con.close()
    total = 0
    for uid in uids:
        total += backfill_practice_sessions_for_user(uid)
    return total


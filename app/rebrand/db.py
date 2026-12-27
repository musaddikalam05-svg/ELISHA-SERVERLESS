"""
db.py — SQLite storage for the rebrand bot. Schema is intentionally
minimal: just what the rebrand pipeline (+ this bot's own simple
owner-managed group allowlist) actually needs. No group-approval system,
no member/message tracking — this bot never watches groups for anything
except the exact topics an owner explicitly registers.
"""

import contextlib
import os
import sqlite3
import time

from app.rebrand import config
os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)

_conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=30)
_conn.row_factory = sqlite3.Row
_conn.execute("PRAGMA journal_mode=WAL")
_conn.execute("PRAGMA foreign_keys=ON")


@contextlib.contextmanager
def cursor():
    cur = _conn.cursor()
    try:
        yield cur
        _conn.commit()
    except Exception:
        _conn.rollback()
        raise
    finally:
        cur.close()


def init_db():
    with cursor() as cur:
        # ---- Rebrand core ----
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rebrand_source_topics (
                chat_id INTEGER,
                topic_id INTEGER,
                topic_name TEXT,
                added_by INTEGER,
                added_at REAL,
                PRIMARY KEY (chat_id, topic_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rebrand_target_topics (
                chat_id INTEGER,
                topic_id INTEGER,
                topic_name TEXT,
                added_by INTEGER,
                added_at REAL,
                PRIMARY KEY (chat_id, topic_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rebrand_dm_senders (
                user_id INTEGER PRIMARY KEY,
                first_name TEXT,
                username TEXT,
                added_by INTEGER,
                added_at REAL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rebrand_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                brand_handle TEXT,
                brand_link TEXT,
                dedication_name TEXT,
                extra_caption_lines TEXT,
                set_by INTEGER,
                set_at REAL
            )
        """)

        # ---- Simple owner-managed group allowlist (replaces Annie's
        # broader group-approval system, which this standalone bot
        # doesn't have — see handlers/group_allowlist.py) ----
        cur.execute("""
            CREATE TABLE IF NOT EXISTS allowed_groups (
                chat_id INTEGER PRIMARY KEY,
                chat_title TEXT,
                added_by INTEGER,
                added_at REAL
            )
        """)

        # ---- AI key stores (Groq DB layer + Gemini, both DM-addable) ----
        cur.execute("""
            CREATE TABLE IF NOT EXISTS groq_keys (
                api_key TEXT PRIMARY KEY,
                added_by INTEGER,
                added_at REAL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS gemini_keys (
                api_key TEXT PRIMARY KEY,
                added_by INTEGER,
                added_at REAL
            )
        """)


# --------------------------------------------------------------------------
# Rebrand source topics (group auto-rebrand: any PDF/photo posted in one of
# these registered topics gets auto-processed)
# --------------------------------------------------------------------------

def add_rebrand_source(chat_id: int, topic_id: int, topic_name: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute(
            "INSERT OR IGNORE INTO rebrand_source_topics (chat_id, topic_id, topic_name, added_by, added_at) VALUES (?, ?, ?, ?, ?)",
            (chat_id, topic_id, topic_name, added_by, time.time()),
        )
        return cur.rowcount > 0

def remove_rebrand_source(chat_id: int, topic_id: int) -> bool:
    with cursor() as cur:
        cur.execute("DELETE FROM rebrand_source_topics WHERE chat_id = ? AND topic_id = ?", (chat_id, topic_id))
        return cur.rowcount > 0

def is_rebrand_source(chat_id: int, topic_id: int) -> bool:
    if topic_id is None:
        return False
    with cursor() as cur:
        cur.execute("SELECT 1 FROM rebrand_source_topics WHERE chat_id = ? AND topic_id = ?", (chat_id, topic_id))
        return cur.fetchone() is not None

def get_rebrand_sources() -> list:
    with cursor() as cur:
        cur.execute("SELECT * FROM rebrand_source_topics ORDER BY added_at ASC")
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------
# Rebrand target topics (where the DM ask-first flow's topic picker offers
# to send a rebranded file to)
# --------------------------------------------------------------------------

def add_rebrand_target(chat_id: int, topic_id: int, topic_name: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute(
            "INSERT OR IGNORE INTO rebrand_target_topics (chat_id, topic_id, topic_name, added_by, added_at) VALUES (?, ?, ?, ?, ?)",
            (chat_id, topic_id, topic_name, added_by, time.time()),
        )
        return cur.rowcount > 0

def remove_rebrand_target(chat_id: int, topic_id: int) -> bool:
    with cursor() as cur:
        cur.execute("DELETE FROM rebrand_target_topics WHERE chat_id = ? AND topic_id = ?", (chat_id, topic_id))
        return cur.rowcount > 0

def is_rebrand_target(chat_id: int, topic_id: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM rebrand_target_topics WHERE chat_id = ? AND topic_id = ?", (chat_id, topic_id))
        return cur.fetchone() is not None

def get_rebrand_targets() -> list:
    with cursor() as cur:
        cur.execute("SELECT * FROM rebrand_target_topics ORDER BY added_at ASC")
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------
# Brand config (handle/link stamped into captions, plus optional extras)
# --------------------------------------------------------------------------

def set_rebrand_brand(handle: str, link: str, set_by: int):
    with cursor() as cur:
        cur.execute("""
            INSERT INTO rebrand_config (id, brand_handle, brand_link, set_by, set_at)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                brand_handle=excluded.brand_handle,
                brand_link=excluded.brand_link,
                set_by=excluded.set_by,
                set_at=excluded.set_at
        """, (handle, link, set_by, time.time()))

def get_rebrand_brand():
    with cursor() as cur:
        cur.execute("SELECT * FROM rebrand_config WHERE id = 1")
        row = cur.fetchone()
        return dict(row) if row else None

def set_rebrand_extra_caption_lines(text: str):
    with cursor() as cur:
        cur.execute("SELECT 1 FROM rebrand_config WHERE id = 1")
        if cur.fetchone():
            cur.execute("UPDATE rebrand_config SET extra_caption_lines = ? WHERE id = 1", (text,))
        else:
            cur.execute("INSERT INTO rebrand_config (id, extra_caption_lines) VALUES (1, ?)", (text,))


# --------------------------------------------------------------------------
# DM sender allowlist (rebrand-specific — who can DM this bot a PDF/photo
# and have it enter the ask-first rebrand flow)
# --------------------------------------------------------------------------

def add_rebrand_dm_sender(user_id: int, first_name: str, username: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute(
            "INSERT OR IGNORE INTO rebrand_dm_senders (user_id, first_name, username, added_by, added_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, first_name, username, added_by, time.time()),
        )
        return cur.rowcount > 0

def remove_rebrand_dm_sender(user_id: int) -> bool:
    with cursor() as cur:
        cur.execute("DELETE FROM rebrand_dm_senders WHERE user_id = ?", (user_id,))
        return cur.rowcount > 0

def is_rebrand_dm_sender(user_id: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM rebrand_dm_senders WHERE user_id = ?", (user_id,))
        return cur.fetchone() is not None

def get_rebrand_dm_senders() -> list:
    with cursor() as cur:
        cur.execute("SELECT * FROM rebrand_dm_senders ORDER BY added_at ASC")
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------
# Owner-managed group allowlist — simple numeric add/remove-by-ID, replacing
# Annie's whole-bot group-approval + member-tracking system (which this
# standalone bot deliberately doesn't have — see handlers/group_allowlist.py)
# --------------------------------------------------------------------------

def add_allowed_group(chat_id: int, chat_title: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM allowed_groups WHERE chat_id = ?", (chat_id,))
        if cur.fetchone() is not None:
            cur.execute(
                "UPDATE allowed_groups SET chat_title = ? WHERE chat_id = ?",
                (chat_title, chat_id),
            )
            return False
        cur.execute(
            "INSERT INTO allowed_groups (chat_id, chat_title, added_by, added_at) VALUES (?, ?, ?, ?)",
            (chat_id, chat_title, added_by, time.time()),
        )
        return True

def remove_allowed_group(chat_id: int) -> bool:
    with cursor() as cur:
        cur.execute("DELETE FROM allowed_groups WHERE chat_id = ?", (chat_id,))
        return cur.rowcount > 0

def is_allowed_group(chat_id: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM allowed_groups WHERE chat_id = ?", (chat_id,))
        return cur.fetchone() is not None

def get_allowed_groups() -> list:
    with cursor() as cur:
        cur.execute("SELECT * FROM allowed_groups ORDER BY added_at ASC")
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------
# Groq API keys added live via DM (/addgroqkey) — merged with config.py's
# .env layer by handlers/groq_keys.py's get_combined_keys().
# --------------------------------------------------------------------------

def add_groq_key(api_key: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM groq_keys WHERE api_key = ?", (api_key,))
        if cur.fetchone() is not None:
            return False
        cur.execute(
            "INSERT INTO groq_keys (api_key, added_by, added_at) VALUES (?, ?, ?)",
            (api_key, added_by, time.time()),
        )
        return True

def remove_groq_key(api_key: str) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM groq_keys WHERE api_key = ?", (api_key,))
        if cur.fetchone() is None:
            return False
        cur.execute("DELETE FROM groq_keys WHERE api_key = ?", (api_key,))
        return True

def get_groq_keys():
    with cursor() as cur:
        cur.execute("SELECT api_key, added_by, added_at FROM groq_keys ORDER BY added_at ASC")
        return cur.fetchall()


# --------------------------------------------------------------------------
# Gemini API keys added live via DM (/addgeminikey) — no .env layer exists
# for Gemini (see handlers/gemini_keys.py's module docstring).
# --------------------------------------------------------------------------

def add_gemini_key(api_key: str, added_by: int) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM gemini_keys WHERE api_key = ?", (api_key,))
        if cur.fetchone() is not None:
            return False
        cur.execute(
            "INSERT INTO gemini_keys (api_key, added_by, added_at) VALUES (?, ?, ?)",
            (api_key, added_by, time.time()),
        )
        return True

def remove_gemini_key(api_key: str) -> bool:
    with cursor() as cur:
        cur.execute("SELECT 1 FROM gemini_keys WHERE api_key = ?", (api_key,))
        if cur.fetchone() is None:
            return False
        cur.execute("DELETE FROM gemini_keys WHERE api_key = ?", (api_key,))
        return True

def get_gemini_keys():
    with cursor() as cur:
        cur.execute("SELECT api_key, added_by, added_at FROM gemini_keys ORDER BY added_at ASC")
        return cur.fetchall()

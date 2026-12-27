# -*- coding: utf-8 -*-
"""app/services/inline_whisper_history_pro.py — ELISHA Inline Whisper, Chat History, Name/Username History & /modes Pro (v77).

100% additive & zero-conflict module wired into `native_modes_pro.py`:
1. Pro Inline & Reply Whispers (Exact Reference Cards):
   - 🔥 Burn-after-reading whisper (one-time — wipes secret & edits card after target reads!)
   - 🎭 Anonymous whisper (`from... someone 👀` — hides sender completely!)
   - 🔒 Secret whisper (normal — `↩️ Whisper back` + `✍️ New whisper` buttons!)
   - 🎭🔥 Anonymous Burn-after-reading whisper
   - Accepts ANY natural inline syntax:
     * `@Elisha_m_bot hello @username` OR `@Elisha_m_bot @username hello`
     * `@Elisha_m_bot 123456789 hello` OR `@Elisha_m_bot hello 123456789`
     * `@Elisha_m_bot whisper/wh/burn/anon/aburn @username hello`
   - Works in Groups with REPLY too: `/whisper`, `/w`, `/bwh`, `/wburn`, `/anon`, `/awh`, `/aburn`!
2. Inline & Reply Name + Username History (reads `sangmata.db` directly!):
   - Inline: `@Elisha_m_bot name @user` | `uname @user` | `sg @user` | `nh 123456` | `whois @user`
   - Reply / Command: `/namehistory`, `/usernamehistory` (in groups), `/nh`, `/unh`, `/whois` (anywhere!)
   - Interactive live tabs: `[🪪 Names]` | `[🔖 Usernames]` | `[📋 Both]`
3. Inline & Reply Chat History (reads `chat_history_v34` directly!):
   - Inline: `@Elisha_m_bot history @user [24h|7d|30d|all]` | `chathistory @user` | `chat @user`
   - Reply / Command: `/ch` (plus existing `/chathistory`!)
   - Interactive live timeframe & page buttons: `[24h]` `[7d]` `[30d]` `[All]` `[◀]` `[▶]`
4. Preserves ALL existing Inline features (Ask Elisha AI, Yakeen Test Planner, Daily Series, Verified MCQs)
   and ALL 8 existing `/modes` toggles — adds a dedicated `🤫 Inline · Whisper · History` sub-panel on `/modes`!
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import re
import sqlite3
import time
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InputTextMessageContent,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CommandHandler,
    ContextTypes,
    filters,
)

from app.services import native_modes_store as store

logger = logging.getLogger("elisha.inline_whisper_history_pro")
HTML = ParseMode.HTML
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
SANGMATA_DB_PATH = ROOT_DIR / "sangmata.db"
WHISPER_DB_PATH = ROOT_DIR / "data" / "elisha_whisper_v2.db"
from app.services import whisper_channel_auth as _wch
from app.services import whisper_store as _wstore
MINIAPP_DB_PATH = ROOT_DIR / "data" / "elisha_miniapp_pro.db"

_EXTRA_MODE_DEFAULTS: dict[str, str] = {
    "inline_whisper_pro": "1",
    "inline_chat_history": "1",
    "inline_name_history": "1",
    "chat_history_owner_only": "1",   # Privacy-first default; 1-tap toggle in /modes!
    "name_history_owner_only": "0",   # Public SangMata lookup by default; 1-tap toggle in /modes!
    "reply_whisper_autodel": "1",     # Auto-delete `/whisper ...` cmd message in groups so secret stays hidden!
}

_SCHEMA_READY = False


def get_extra_bool(key: str) -> bool:
    val = store.get_mode_flag(key)
    if val in ("0", "1"):
        # Check if key actually exists in DB vs store's default "0"
        con = store._connect()
        try:
            r = con.execute("SELECT value FROM native_mode_settings WHERE key=?", (key,)).fetchone()
            if r is not None:
                return str(r["value"]).strip().lower() in ("1", "true", "yes", "on")
        finally:
            con.close()
    return _EXTRA_MODE_DEFAULTS.get(key, "0") in ("1", "true", "yes", "on")


def toggle_extra_bool(key: str) -> bool:
    nxt = not get_extra_bool(key)
    store.set_mode_flag(key, "1" if nxt else "0")
    return nxt


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _is_owner(uid: int | None) -> bool:
    return bool(uid and int(uid) in _get_owner_ids())


def _clean_display(raw: str, fallback: str = "User") -> str:
    s = unicodedata.normalize("NFKC", str(raw or "")).strip()
    return s[:48] if s else fallback


def _fmt_user_link(user_id: int | None, display: str, username: str = "", *, is_channel: bool = False) -> str:
    uid_i = int(user_id or 0)
    if is_channel or _wch.is_channel_id(uid_i):
        return _wch.format_channel_or_user_mention(uid_i, _clean_display(display, f"@{username}" if username else f"Channel {uid_i}"), username, is_channel=True)
    lbl = html.escape(_clean_display(display, f"@{username}" if username else "User"))
    if uid_i > 0:
        return f'<a href="tg://user?id={uid_i}">{lbl}</a>'
    if username:
        return f"@{html.escape(username.lstrip('@'))}"
    return lbl


# ==============================================================================
# 1. ADDITIVE SCHEMA UPGRADE FOR `inline_whispers` (100% BACKWARD COMPATIBLE!)
# ==============================================================================
def ensure_inline_whisper_schema() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    con = store._connect()
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(inline_whispers)").fetchall()}
        add_cols = [
            ("mode", "TEXT NOT NULL DEFAULT 'normal'"),
            ("sender_username", "TEXT NOT NULL DEFAULT ''"),
            ("target_user_id", "INTEGER NOT NULL DEFAULT 0"),
            ("target_label", "TEXT NOT NULL DEFAULT ''"),
            ("burned", "INTEGER NOT NULL DEFAULT 0"),
            ("opened_by", "TEXT NOT NULL DEFAULT ''"),
            ("created_ts", "REAL NOT NULL DEFAULT 0"),
            ("targets_json", "TEXT NOT NULL DEFAULT ''"),
            ("is_channel", "INTEGER NOT NULL DEFAULT 0"),
        ]
        for cname, cdef in add_cols:
            if cname not in cols:
                con.execute(f"ALTER TABLE inline_whispers ADD COLUMN {cname} {cdef}")
        con.commit()
        _SCHEMA_READY = True
    except Exception as exc:
        logger.debug("inline_whispers schema check note: %s", exc)
    finally:
        con.close()


def create_pro_whisper(
    *,
    sender_id: int,
    sender_name: str,
    sender_username: str,
    target_username: str,
    target_user_id: int,
    target_label: str,
    secret_text: str,
    mode: str = "normal",
    targets_list: list[dict[str, Any]] | None = None,
    is_channel: bool = False,
) -> str:
    ensure_inline_whisper_schema()
    wid = uuid.uuid4().hex[:10]
    now_ts = time.time()
    con = store._connect()
    try:
        # Keep DB ultra-lean on 512MB Render (prune whispers older than 14 days when table grows)
        cnt = con.execute("SELECT COUNT(*) FROM inline_whispers").fetchone()[0]
        if cnt and cnt > 4000:
            con.execute("DELETE FROM inline_whispers WHERE created_ts > 0 AND created_ts < ?", (now_ts - 14 * 86400,))

        con.execute(
            """
            INSERT INTO inline_whispers (
                wid, sender_id, sender_name, target_username, secret_text, peek_count, created_at,
                mode, sender_username, target_user_id, target_label, burned, opened_by, created_ts,
                targets_json, is_channel
            ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 0, '', ?, ?, ?)
            """,
            (
                wid,
                int(sender_id),
                _clean_display(sender_name, "User"),
                str(target_username or "").lstrip("@").lower(),
                str(secret_text or "")[:1200],
                datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
                str(mode or "normal"),
                str(sender_username or "").lstrip("@"),
                int(target_user_id or 0),
                _clean_display(target_label, f"@{target_username}" if target_username else f"User {target_user_id}"),
                now_ts,
                json.dumps(targets_list or [], ensure_ascii=False),
                1 if (is_channel or _wch.is_channel_id(target_user_id)) else 0,
            ),
        )
        con.commit()
    finally:
        con.close()
    return wid


def read_pro_whisper(wid: str) -> dict[str, Any] | None:
    ensure_inline_whisper_schema()
    con = store._connect()
    try:
        r = con.execute("SELECT * FROM inline_whispers WHERE wid=?", (str(wid),)).fetchone()
        return dict(r) if r else None
    finally:
        con.close()


def mark_pro_whisper_opened(wid: str, *, burn: bool = False, opener_label: str = "") -> None:
    ensure_inline_whisper_schema()
    con = store._connect()
    try:
        if burn:
            con.execute(
                "UPDATE inline_whispers SET peek_count = peek_count + 1, burned = 1, secret_text = '', opened_by = ? WHERE wid=?",
                (str(opener_label or "")[:64], str(wid)),
            )
        else:
            con.execute(
                "UPDATE inline_whispers SET peek_count = peek_count + 1, opened_by = ? WHERE wid=?",
                (str(opener_label or "")[:64], str(wid)),
            )
        con.commit()
    finally:
        con.close()


# ==============================================================================
# 2. MULTI-DB FAST USER RESOLVER (WHISPER DB + SANGMATA DB + CHAT HISTORY DB!)
# ==============================================================================
def resolve_user_record(token: str) -> dict[str, Any] | None:
    """Resolve `@username`, `user_id`, `-100channel_id`, `t.me/...` or partial name across ALL ELISHA DBs (<5ms)."""
    raw = _wch.normalize_target_token(str(token or "").strip())
    if not raw:
        return None

    is_ch_num = bool(_wch.CHANNEL_ID_RE.match(raw))
    is_num = is_ch_num or bool(_wch.USER_ID_RE.match(raw))
    uid_q = int(raw) if is_num else 0
    uname_q = raw.lstrip("@").lower() if not is_num else ""

    found: dict[str, Any] = {"user_id": uid_q, "username": uname_q, "full_name": "", "is_channel": is_ch_num}

    # Source 0: Channel directory (`wh_channels` in elisha_whisper_v2.db)
    try:
        ch_rec = _wstore.find_channel_by_id(uid_q) if is_ch_num else (_wstore.find_channel_by_username(uname_q) if uname_q else None)
        if ch_rec:
            found["user_id"] = int(ch_rec["channel_id"])
            if ch_rec.get("username"):
                found["username"] = str(ch_rec["username"]).lstrip("@").lower()
            if ch_rec.get("title"):
                found["full_name"] = str(ch_rec["title"]).strip()
            found["is_channel"] = True
            return found
    except Exception:
        pass
    if is_ch_num:
        found["full_name"] = f"Channel {uid_q}"
        return found

    def _merge(uid: int | None, uname: str | None, fname: str | None) -> None:
        if uid and int(uid) > 0 and not found["user_id"]:
            found["user_id"] = int(uid)
        if uname and not found["username"]:
            found["username"] = str(uname).lstrip("@").lower()
        if fname and str(fname).strip() and not found["full_name"]:
            found["full_name"] = str(fname).strip()

    # Source 1: sangmata.db (`sangmata_users` + historical usernames in `sangmata_history`)
    if SANGMATA_DB_PATH.is_file():
        try:
            con = sqlite3.connect(str(SANGMATA_DB_PATH), timeout=5.0)
            con.row_factory = sqlite3.Row
            if is_num:
                r = con.execute("SELECT user_id, first_name, last_name, username FROM sangmata_users WHERE user_id=?", (uid_q,)).fetchone()
            else:
                r = con.execute(
                    "SELECT user_id, first_name, last_name, username FROM sangmata_users WHERE LOWER(username)=? LIMIT 1",
                    (uname_q,),
                ).fetchone()
                if not r:
                    r = con.execute(
                        "SELECT user_id, first_name, last_name, username FROM sangmata_users WHERE LOWER(TRIM(first_name || ' ' || last_name)) LIKE ? LIMIT 1",
                        (f"%{uname_q}%",),
                    ).fetchone()
                if not r:
                    rh = con.execute(
                        "SELECT user_id FROM sangmata_history WHERE change_type='username' AND (LOWER(old_value)=? OR LOWER(new_value)=? OR LOWER(old_value)=? OR LOWER(new_value)=?) ORDER BY id DESC LIMIT 1",
                        (uname_q, uname_q, f"@{uname_q}", f"@{uname_q}"),
                    ).fetchone()
                    if rh:
                        r = con.execute("SELECT user_id, first_name, last_name, username FROM sangmata_users WHERE user_id=?", (int(rh["user_id"]),)).fetchone()
                        if not r:
                            _merge(int(rh["user_id"]), uname_q, "")
            if r:
                full = f"{r['first_name'] or ''} {r['last_name'] or ''}".strip()
                _merge(r["user_id"], r["username"], full)
            con.close()
        except Exception:
            pass

    # Source 2: data/whisper_dm_group.db (`wh_users`)
    if WHISPER_DB_PATH.is_file() and (not found["user_id"] or not found["full_name"]):
        try:
            con = sqlite3.connect(str(WHISPER_DB_PATH), timeout=5.0)
            con.row_factory = sqlite3.Row
            if is_num or found["user_id"]:
                r = con.execute("SELECT user_id, username, full_name FROM wh_users WHERE user_id=?", (found["user_id"] or uid_q,)).fetchone()
            else:
                r = con.execute("SELECT user_id, username, full_name FROM wh_users WHERE LOWER(username)=? LIMIT 1", (uname_q,)).fetchone()
                if not r:
                    r = con.execute("SELECT user_id, username, full_name FROM wh_users WHERE LOWER(first_name)=? OR LOWER(full_name) LIKE ? LIMIT 1", (uname_q, f"%{uname_q}%")).fetchone()
            if r:
                _merge(r["user_id"], r["username"], r["full_name"])
            con.close()
        except Exception:
            pass

    # Source 3: data/elisha_miniapp_pro.db (`v34_user_directory`)
    if MINIAPP_DB_PATH.is_file() and (not found["user_id"] or not found["full_name"]):
        try:
            con = sqlite3.connect(str(MINIAPP_DB_PATH), timeout=5.0)
            con.row_factory = sqlite3.Row
            if is_num or found["user_id"]:
                r = con.execute("SELECT user_id, username, full_name FROM v34_user_directory WHERE user_id=?", (found["user_id"] or uid_q,)).fetchone()
            else:
                r = con.execute("SELECT user_id, username, full_name FROM v34_user_directory WHERE LOWER(username)=? LIMIT 1", (uname_q,)).fetchone()
                if not r:
                    r = con.execute("SELECT user_id, username, full_name FROM v34_user_directory WHERE LOWER(full_name) LIKE ? LIMIT 1", (f"%{uname_q}%",)).fetchone()
            if r:
                _merge(r["user_id"], r["username"], r["full_name"])
            con.close()
        except Exception:
            pass

    if not found["user_id"] and not (raw.startswith("@") and re.fullmatch(r"[A-Za-z0-9_]{3,32}", uname_q)):
        if not is_num:
            return None

    if not found["full_name"]:
        found["full_name"] = f"@{found['username']}" if found["username"] else f"User {found['user_id']}"
    return found


# ==============================================================================
# 3. EXACT REFERENCE WHISPER CARD RENDERERS & PARSER
# ==============================================================================
def build_whisper_card(
    wid: str,
    *,
    mode: str,
    sender_id: int,
    sender_name: str,
    sender_username: str,
    target_user_id: int,
    target_username: str,
    target_label: str,
    burned: bool = False,
    is_channel: bool = False,
    targets_list: list[dict[str, Any]] | None = None,
) -> tuple[str, InlineKeyboardMarkup]:
    """Build Pro Whisper HTML card (Supports Users, Channels `-100...` / `@channel`, Multi-Target, Burn & Anon!)."""
    if targets_list and len(targets_list) > 1:
        t_html = ", ".join(
            _fmt_user_link(
                int(t.get("id") or 0),
                str(t.get("label") or ""),
                str(t.get("username") or ""),
                is_channel=bool(t.get("is_channel") or _wch.is_channel_id(t.get("id"))),
            )
            for t in targets_list[:5]
        )
    else:
        t_html = _fmt_user_link(
            target_user_id,
            target_label,
            target_username,
            is_channel=(is_channel or _wch.is_channel_id(target_user_id)),
        )
    s_html = html.escape(_clean_display(sender_name, "User"))
    back_query = f"@{sender_username.lstrip('@')} " if sender_username else f"{int(sender_id)} "

    is_burn = mode in ("burn", "anon_burn")
    is_anon = mode in ("anon", "anon_burn")

    if burned:
        hdr = "🎭 <b>Burned anonymous whisper</b>" if is_anon else "🔥 <b>Burned whisper</b>"
        from_line = "<i>from... someone 👀</i>" if is_anon else f"<i>from {s_html}</i>"
        text = (
            f"{hdr} ➜ {t_html}\n"
            f"{from_line}\n\n"
            "💨 <i>Read &amp; disappeared for good.</i>"
        )
        row_bottom = (
            [InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat="")]
            if is_anon
            else [
                InlineKeyboardButton("↩️ Whisper back", switch_inline_query_current_chat=back_query),
                InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat=""),
            ]
        )
        return text, InlineKeyboardMarkup([row_bottom])

    if mode == "burn":
        text = (
            f"🔥 <b>Burn-after-reading whisper ➜ {t_html}</b>\n"
            f"<i>from {s_html}</i>\n\n"
            "💨 <i>Disappears for good once it's read.</i>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔥 Open (one-time)", callback_data=f"nminl:wh:{wid}")],
            [
                InlineKeyboardButton("↩️ Whisper back", switch_inline_query_current_chat=back_query),
                InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat=""),
            ],
        ])
        return text, kb

    if mode == "anon":
        text = (
            f"🎭 <b>Anonymous whisper ➜ {t_html}</b>\n"
            "<i>from... someone 👀</i>\n\n"
            f"🔒 <i>Only {t_html} can open it.</i>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔒 Open whisper", callback_data=f"nminl:wh:{wid}")],
            [InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat="")],
        ])
        return text, kb

    if mode == "anon_burn":
        text = (
            f"🎭 <b>Anonymous burn whisper ➜ {t_html}</b>\n"
            "<i>from... someone 👀</i>\n\n"
            "💨 <i>Disappears for good once it's read.</i>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔥 Open (one-time)", callback_data=f"nminl:wh:{wid}")],
            [InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat="")],
        ])
        return text, kb

    # Normal Secret Whisper
    text = (
        f"🔒 <b>Secret whisper ➜ {t_html}</b>\n"
        f"<i>from {s_html}</i>\n\n"
        f"🔒 <i>Only {t_html} can open it.</i>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔒 Open whisper", callback_data=f"nminl:wh:{wid}")],
        [
            InlineKeyboardButton("↩️ Whisper back", switch_inline_query_current_chat=back_query),
            InlineKeyboardButton("✍️ New whisper", switch_inline_query_current_chat=""),
        ],
    ])
    return text, kb


def parse_inline_whisper_query(q_raw: str) -> tuple[str, str, str] | None:
    """Parse ANY natural inline whisper syntax -> `(preferred_mode, target_token, secret_text)` or None.
    Examples that ALL work:
      - `@musaddik hello bhai` -> ('burn', '@musaddik', 'hello bhai')
      - `hello bhai @musaddik` -> ('burn', '@musaddik', 'hello bhai')
      - `123456789 hello bhai` -> ('burn', '123456789', 'hello bhai')
      - `hello bhai 123456789` -> ('burn', '123456789', 'hello bhai')
      - `whisper @musaddik hello` / `wh @musaddik hello` -> ('normal', '@musaddik', 'hello')
      - `burn @musaddik hello` -> ('burn', '@musaddik', 'hello')
      - `anon @musaddik hello` -> ('anon', '@musaddik', 'hello')
      - `aburn @musaddik hello` -> ('anon_burn', '@musaddik', 'hello')
    """
    s = str(q_raw or "").strip()
    if not s:
        return None

    # Never steal explicit history/name/quiz/ask/series commands!
    low = s.lower()
    if re.match(r"^(?:history|chathistory|chat|ch|name|names|uname|username|sg|sangmata|nh|unh|whois|info|quiz|mcq|test|syllabus|yakeen|planner|series|udaan|khamosh|ask)\b", low):
        return None

    pref_mode = "default"
    rest = s

    m_cmd = re.match(r"^(whisper|wh|burn|bwh|anon|awh|aburn|anonburn)\s+(.+)$", s, re.I | re.S)
    if m_cmd:
        kw = m_cmd.group(1).lower()
        rest = m_cmd.group(2).strip()
        if kw in ("burn", "bwh"):
            pref_mode = "burn"
        elif kw in ("anon", "awh"):
            pref_mode = "anon"
        elif kw in ("aburn", "anonburn"):
            pref_mode = "anon_burn"
        else:
            pref_mode = "normal"

    _SINGLE_T = r"(?:@[A-Za-z0-9_]{3,32}|-100\d{5,15}|\d{5,15}|(?:https?://)?(?:www\.)?(?:t|telegram)\.(?:me|dog)/(?:c/\d{5,15}(?:/\d+)?|[A-Za-z][A-Za-z0-9_]{3,31}(?:/\d+)?))"
    _MULTI_T = rf"(?:{_SINGLE_T}(?:,{_SINGLE_T}){{0,4}})"

    # Pattern A: target(s) at START (`@username`, `-100channel_id`, `user_id`, `t.me/channel`, or comma-separated multi!)
    m_start = re.match(rf"^({_MULTI_T})\s+(.+)$", rest, re.I | re.S)
    if m_start:
        return pref_mode, m_start.group(1), m_start.group(2).strip()

    # Pattern B: target(s) at END (`secret @username` OR `secret -1001234567890` OR `secret 123456789`)
    m_end = re.match(rf"^(.+?)\s+({_MULTI_T})$", rest, re.I | re.S)
    if m_end:
        return pref_mode, m_end.group(2), m_end.group(1).strip()

    # Pattern C: explicit whisper keyword + bare username without `@` (`whisper musaddik hello`)
    if m_cmd:
        m_bare = re.match(r"^([A-Za-z][A-Za-z0-9_]{2,31})\s+(.+)$", rest, re.S)
        if m_bare:
            return pref_mode, "@" + m_bare.group(1), m_bare.group(2).strip()

    return None


# ==============================================================================
# 4. NAME & USERNAME HISTORY (SANGMATA DB) CARD BUILDER
# ==============================================================================
def fetch_sangmata_profile_history(user_id: int, limit: int = 20) -> dict[str, Any]:
    out: dict[str, Any] = {
        "user_id": int(user_id),
        "current_name": "",
        "current_username": "",
        "names": [],
        "usernames": [],
    }
    if not SANGMATA_DB_PATH.is_file():
        return out

    try:
        con = sqlite3.connect(str(SANGMATA_DB_PATH), timeout=10.0)
        con.row_factory = sqlite3.Row
        u = con.execute(
            "SELECT first_name, last_name, username FROM sangmata_users WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        if u:
            out["current_name"] = f"{u['first_name'] or ''} {u['last_name'] or ''}".strip()
            out["current_username"] = str(u["username"] or "").lstrip("@")

        for ctype, key in (("name", "names"), ("username", "usernames")):
            rows = con.execute(
                """
                SELECT old_value, new_value, created_at
                FROM sangmata_history
                WHERE user_id=? AND change_type=?
                ORDER BY id DESC LIMIT ?
                """,
                (int(user_id), ctype, int(limit)),
            ).fetchall()
            out[key] = [dict(r) for r in rows]
        con.close()
    except Exception as exc:
        logger.debug("Sangmata history lookup note: %s", exc)
    return out


def build_name_history_card(user_info: dict[str, Any], tab: str = "both") -> tuple[str, InlineKeyboardMarkup]:
    uid = int(user_info.get("user_id") or 0)
    data = fetch_sangmata_profile_history(uid, limit=18)
    cur_name = data["current_name"] or user_info.get("full_name") or f"User {uid}"
    cur_un = data["current_username"] or str(user_info.get("username") or "").lstrip("@")
    names = data["names"]
    unames = data["usernames"]

    u_line = f"@{html.escape(cur_un)}" if cur_un else "<i>No username</i>"
    header = (
        "🪪 <b>ELISHA NAME &amp; USERNAME HISTORY</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>User:</b> {_fmt_user_link(uid, cur_name, cur_un)}\n"
        f"• <b>Username:</b> {u_line}  |  <b>ID:</b> <code>{uid}</code>\n"
        f"• <b>Recorded Changes:</b> <code>{len(names)}</code> Names · <code>{len(unames)}</code> Usernames\n"
    )

    def _fmt_rows(rows: list[dict[str, Any]], label: str) -> str:
        if not rows:
            return f"<b>{label}:</b>\n<i>No changes recorded yet.</i>"
        lines = [f"<b>{label}:</b>"]
        for r in rows[:12]:
            ts = datetime.fromtimestamp(float(r["created_at"]), IST).strftime("%d %b %y, %I:%M %p")
            ov = html.escape(str(r["old_value"] or "-"))
            nv = html.escape(str(r["new_value"] or "-"))
            lines.append(f"• <code>{ts}</code>\n  <code>{ov}</code> ➜ <code>{nv}</code>")
        return "\n".join(lines)

    if tab == "names":
        body = _fmt_rows(names, "🪪 Name History")
    elif tab == "usernames":
        body = _fmt_rows(unames, "🔖 Username History")
    else:
        body = _fmt_rows(names[:7], "🪪 Recent Name Changes") + "\n\n" + _fmt_rows(unames[:7], "🔖 Recent Username Changes")

    full_txt = f"{header}\n<blockquote expandable>{body}</blockquote>"
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🪪 Names ✓" if tab == "names" else "🪪 Names", callback_data=f"nminl:nh:{uid}:names"),
            InlineKeyboardButton("🔖 Usernames ✓" if tab == "usernames" else "🔖 Usernames", callback_data=f"nminl:nh:{uid}:usernames"),
            InlineKeyboardButton("📋 Both ✓" if tab == "both" else "📋 Both", callback_data=f"nminl:nh:{uid}:both"),
        ],
    ])
    return full_txt, kb


# ==============================================================================
# 5. CHAT HISTORY INLINE CARD BUILDER (USES `chat_history_v34`)
# ==============================================================================
def build_inline_chat_history_card(uid: int, range_key: str = "24h", page: int = 1) -> tuple[str, InlineKeyboardMarkup]:
    from app.services import chat_history_v34 as ch

    rk = ch.normalize_range_key(range_key)
    data = ch.get_user_chat_history(int(uid), range_key=rk, page=max(1, int(page)), per_page=10)
    card_html = ch.format_chat_history_text_html(data)
    pg = int(data.get("page") or 1)
    tpg = int(data.get("total_pages") or 1)

    r_btns = []
    for key, lbl in (("24h", "24h"), ("7d", "7d"), ("30d", "30d"), ("all", "All")):
        r_btns.append(
            InlineKeyboardButton(
                f"• {lbl} •" if key == rk else lbl,
                callback_data=f"nminl:ch:{uid}:{key}:1",
            )
        )
    rows: list[list[InlineKeyboardButton]] = [r_btns]

    nav: list[InlineKeyboardButton] = []
    if pg > 1:
        nav.append(InlineKeyboardButton("◀ Prev", callback_data=f"nminl:ch:{uid}:{rk}:{pg - 1}"))
    if pg < tpg:
        nav.append(InlineKeyboardButton("Next ▶", callback_data=f"nminl:ch:{uid}:{rk}:{pg + 1}"))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("🪪 Name & Username History", callback_data=f"nminl:nh:{uid}:both"),
    ])
    return card_html, InlineKeyboardMarkup(rows)


# ==============================================================================
# 6. UNIFIED INLINE QUERY ENGINE (WHISPERS + HISTORY + ALL EXISTING ITEMS!)
# ==============================================================================

async def _resolve_whisper_targets_live(bot: Any, target_tok: str) -> list[dict[str, Any]]:
    """Resolve 1..5 comma-separated targets (`@user`, `@channel`, `user_id`, `-100channel_id`, `t.me/...`)."""
    raw_items = [x.strip() for x in str(target_tok or "").split(",") if x.strip()][:5]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_items:
        norm = _wch.normalize_target_token(item)
        if not norm:
            continue
        is_ch_id = bool(_wch.CHANNEL_ID_RE.match(norm))
        is_u_id = bool(_wch.USER_ID_RE.match(norm))
        rec = await asyncio.to_thread(resolve_user_record, norm)
        tid = int((rec or {}).get("user_id") or (int(norm) if (is_ch_id or is_u_id) else 0))
        tun = str((rec or {}).get("username") or (norm.lstrip("@") if norm.startswith("@") else "")).lstrip("@")
        tlbl = str((rec or {}).get("full_name") or "")
        is_ch = bool((rec or {}).get("is_channel") or is_ch_id)

        # Live Telegram lookup for Channel IDs (`-100...`) or unresolved `@username` (detects public channels too!)
        if bot is not None and (is_ch_id or (norm.startswith("@") and (not rec or not rec.get("user_id") or is_ch))):
            live = await _wch.resolve_chat_live(bot, tid if is_ch_id else norm)
            if live:
                if int(live.get("id") or 0) != 0:
                    tid = int(live["id"])
                if live.get("username"):
                    tun = str(live["username"]).lstrip("@")
                if live.get("title"):
                    tlbl = str(live["title"])
                is_ch = bool(live.get("is_channel") or _wch.is_channel_id(tid))

        if not tlbl:
            tlbl = f"@{tun}" if tun else (f"Channel {tid}" if is_ch else f"User {tid}")
        dedup_k = f"{tid}:{tun.lower()}"
        if dedup_k not in seen and (tid != 0 or tun):
            seen.add(dedup_k)
            out.append({"id": tid, "username": tun, "label": tlbl, "is_channel": is_ch})
    return out


async def handle_unified_inline_query(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    ensure_bot_un_fn: Any,
    build_mcq_card_fn: Any,
) -> None:
    iq = update.inline_query
    if not iq or not store.get_mode_bool("inline_mode"):
        return

    user = iq.from_user
    q_raw = (iq.query or "").strip()
    q_low = q_raw.lower()
    bot_un = await ensure_bot_un_fn(context.bot)
    results: list[InlineQueryResultArticle] = []
    used_whisper = False

    # ── A. PRO WHISPERS (Burn-After-Reading, Anonymous, Secret, Anon-Burn!) ──
    if get_extra_bool("inline_whisper_pro"):
        parsed_wh = parse_inline_whisper_query(q_raw)
        if parsed_wh:
            used_whisper = True
            pref_mode, target_tok, secret_msg = parsed_wh
            t_list = await _resolve_whisper_targets_live(context.bot, target_tok)
            if not t_list:
                t_list = [{"id": 0, "username": target_tok.lstrip("@"), "label": target_tok, "is_channel": False}]
            primary_t = t_list[0]
            t_uid = int(primary_t["id"])
            t_un = str(primary_t["username"])
            t_is_ch = bool(primary_t["is_channel"])
            t_lbl = (
                ", ".join(f"{'📢 ' if x['is_channel'] else ''}{x['label']}" for x in t_list[:3])
                if len(t_list) > 1
                else str(primary_t["label"])
            )
            badge = "📢 " if (t_is_ch and len(t_list) == 1) else ""

            s_name = " ".join(filter(None, [getattr(user, "first_name", ""), getattr(user, "last_name", "")])).strip() or "User"
            s_un = str(getattr(user, "username", "") or "")

            mode_order = [
                ("burn", f"🔥 Burn whisper ➜ {badge}{t_lbl}", "💨 Disappears for good once read · Supports Users & Channel IDs"),
                ("anon", f"🎭 Anonymous whisper ➜ {badge}{t_lbl}", "👀 Hides sender · Works for Users, @Channels & -100 Channel IDs"),
                ("normal", f"🔒 Secret whisper ➜ {badge}{t_lbl}", f"🤫 Private whisper with Whisper Back · Only {t_lbl} can open"),
                ("anon_burn", f"🎭🔥 Anonymous burn ➜ {badge}{t_lbl}", "👀 Hidden sender + disappears forever after reading"),
            ]
            if pref_mode in ("burn", "anon", "normal", "anon_burn"):
                mode_order.sort(key=lambda x: 0 if x[0] == pref_mode else 1)

            for m_key, r_title, r_desc in mode_order:
                wid = await asyncio.to_thread(
                    create_pro_whisper,
                    sender_id=int(user.id),
                    sender_name=s_name,
                    sender_username=s_un,
                    target_username=t_un,
                    target_user_id=t_uid,
                    target_label=str(primary_t["label"]),
                    secret_text=secret_msg,
                    mode=m_key,
                    targets_list=t_list,
                    is_channel=t_is_ch,
                )
                c_txt, c_kb = build_whisper_card(
                    wid,
                    mode=m_key,
                    sender_id=int(user.id),
                    sender_name=s_name,
                    sender_username=s_un,
                    target_user_id=t_uid,
                    target_username=t_un,
                    target_label=str(primary_t["label"]),
                    is_channel=t_is_ch,
                    targets_list=t_list,
                )
                results.append(
                    InlineQueryResultArticle(
                        id=f"wh_{m_key}_{wid}",
                        title=r_title[:64],
                        description=r_desc,
                        input_message_content=InputTextMessageContent(c_txt, parse_mode=HTML, disable_web_page_preview=True),
                        reply_markup=c_kb,
                    )
                )
        elif re.fullmatch(r"(?:(?:whisper|wh|burn|anon|aburn)\s+)?(?:@[A-Za-z0-9_]{3,32}|-100\d{5,15}|\d{5,15})(?:,(?:@[A-Za-z0-9_]{3,32}|-100\d{5,15}|\d{5,15}))*", q_raw, re.I):
            # User typed target only — show live hint card!
            results.append(
                InlineQueryResultArticle(
                    id="wh_hint_type",
                    title=f"✍️ Type your secret message after {q_raw}...",
                    description="Example: @username Hello secret! (Burn, Anonymous & Secret options appear automatically)",
                    input_message_content=InputTextMessageContent(
                        f"🤫 <b>Whisper Tip:</b> Type <code>@{html.escape(bot_un)} @username your secret message</code>!",
                        parse_mode=HTML,
                    ),
                )
            )

    # ── B. INLINE NAME & USERNAME HISTORY (`name @user` / `uname @user` / `sg @user` / `whois @user`) ──
    m_nh = re.match(r"^(?:name|names|uname|username|sg|sangmata|nh|unh|whois|info)\s+(.+)$", q_raw, re.I)
    if m_nh and get_extra_bool("inline_name_history"):
        allowed_nh = _is_owner(user.id) or (not get_extra_bool("name_history_owner_only"))
        if allowed_nh:
            target_q = m_nh.group(1).strip().split()[0]
            uinfo = await asyncio.to_thread(resolve_user_record, target_q)
            if uinfo and int(uinfo.get("user_id") or 0) > 0:
                nh_txt, nh_kb = await asyncio.to_thread(build_name_history_card, uinfo, "both")
                results.append(
                    InlineQueryResultArticle(
                        id=f"nh_{uinfo['user_id']}_{uuid.uuid4().hex[:5]}",
                        title=f"🪪 Name & Username History — {uinfo['full_name']}",
                        description=f"ID: {uinfo['user_id']} · Tap to send interactive SangMata history card",
                        input_message_content=InputTextMessageContent(nh_txt[:3900], parse_mode=HTML, disable_web_page_preview=True),
                        reply_markup=nh_kb,
                    )
                )
            else:
                results.append(
                    InlineQueryResultArticle(
                        id="nh_not_found",
                        title=f"🔍 No record found for '{target_q}'",
                        description="Try exact @username or numeric User ID (e.g. name 8949872235)",
                        input_message_content=InputTextMessageContent(
                            f"🪪 No recorded Name/Username history found for <code>{html.escape(target_q)}</code>.",
                            parse_mode=HTML,
                        ),
                    )
                )
        else:
            results.append(
                InlineQueryResultArticle(
                    id="nh_owner_only",
                    title="🔐 Name History is set to Owner Only",
                    description="Owner can enable public access from /modes -> Inline & History",
                    input_message_content=InputTextMessageContent("🔐 Name & Username History is currently Owner-only.", parse_mode=HTML),
                )
            )

    # ── C. INLINE CHAT HISTORY (`history @user [24h|7d|30d|all]` / `chathistory @user` / `chat @user`) ──
    m_ch = re.match(r"^(?:history|chathistory|chat|ch)\s+(\S+)(?:\s+(\S+))?$", q_raw, re.I)
    if m_ch and get_extra_bool("inline_chat_history"):
        allowed_ch = _is_owner(user.id) or (not get_extra_bool("chat_history_owner_only"))
        if allowed_ch:
            target_q = m_ch.group(1).strip()
            rk_arg = (m_ch.group(2) or "24h").strip()
            uinfo = await asyncio.to_thread(resolve_user_record, target_q)
            if uinfo and int(uinfo.get("user_id") or 0) > 0:
                try:
                    ch_txt, ch_kb = await asyncio.to_thread(build_inline_chat_history_card, int(uinfo["user_id"]), rk_arg, 1)
                    results.append(
                        InlineQueryResultArticle(
                            id=f"ch_{uinfo['user_id']}_{uuid.uuid4().hex[:5]}",
                            title=f"📜 Chat History — {uinfo['full_name']} ({rk_arg})",
                            description=f"ID: {uinfo['user_id']} · Tap to send interactive Chat Archive card",
                            input_message_content=InputTextMessageContent(ch_txt[:3900], parse_mode=HTML, disable_web_page_preview=True),
                            reply_markup=ch_kb,
                        )
                    )
                except Exception as exc:
                    logger.debug("Inline chat history build error: %s", exc)
            else:
                results.append(
                    InlineQueryResultArticle(
                        id="ch_not_found",
                        title=f"🔍 User '{target_q}' not found in Chat Archive",
                        description="Try exact @username or numeric User ID",
                        input_message_content=InputTextMessageContent(
                            f"📜 User <code>{html.escape(target_q)}</code> not found in Chat History archive.",
                            parse_mode=HTML,
                        ),
                    )
                )
        else:
            results.append(
                InlineQueryResultArticle(
                    id="ch_owner_only",
                    title="🔐 Chat History is Owner Only",
                    description="Owner can toggle public/owner access in /modes",
                    input_message_content=InputTextMessageContent("🔐 Chat History is Owner-only.", parse_mode=HTML),
                )
            )

    # ── D. EMPTY QUERY QUICK GUIDE CARD (keeps discovery effortless!) ──
    if not q_raw:
        guide_html = (
            f"⚡ <b>@{html.escape(bot_un)} INLINE SUITE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"• 🔥 <b>Whisper:</b> <code>@{html.escape(bot_un)} @user secret msg</code>\n"
            f"• 🪪 <b>Name History:</b> <code>@{html.escape(bot_un)} name @user</code>\n"
            f"• 📜 <b>Chat History:</b> <code>@{html.escape(bot_un)} history @user 7d</code>\n"
            f"• 🧠 <b>Ask AI:</b> <code>@{html.escape(bot_un)} ask your question</code>\n"
            f"• 🎯 <b>NEET/JEE MCQ:</b> <code>@{html.escape(bot_un)} quiz biology</code>"
        )
        results.append(
            InlineQueryResultArticle(
                id="elisha_inline_guide",
                title="✨ ELISHA Inline: Whisper · Name/Chat History · AI · MCQs",
                description="Type @user msg (Whisper) | name @user | history @user | ask ... | quiz ...",
                input_message_content=InputTextMessageContent(guide_html, parse_mode=HTML),
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("✍️ Try Whisper", switch_inline_query_current_chat="@"),
                    InlineKeyboardButton("🪪 Name History", switch_inline_query_current_chat="name @"),
                ]]),
            )
        )

    # ── E. EXISTING INLINE FEATURES (100% PRESERVED!) ──
    # 1) Ask Elisha AI
    skip_ai_prefixes = ("quiz", "mcq", "test", "series", "whisper", "wh ", "burn ", "anon ", "aburn ", "name ", "names ", "uname ", "username ", "sg ", "sangmata ", "nh ", "unh ", "history ", "chathistory ", "chat ", "ch ", "whois ", "info ")
    if q_raw and not used_whisper and not any(q_low.startswith(p) for p in skip_ai_prefixes):
        ask_q = re.sub(r"^ask\s+", "", q_raw, flags=re.I).strip()
        if len(ask_q) >= 3:
            tok_id = uuid.uuid4().hex[:8]
            ai_placeholder = (
                f"🧠 <b>Question:</b> {html.escape(ask_q[:280])}\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "⏳ <i>Tap button below to generate instant Elisha AI answer!</i>"
            )
            context.bot_data.setdefault("_nminl_asks", {})[tok_id] = ask_q[:500]
            results.append(
                InlineQueryResultArticle(
                    id=f"ask_{tok_id}",
                    title=f"⚡ Ask Elisha AI: {ask_q[:48]}",
                    description="Send interactive AI answer card into this chat",
                    input_message_content=InputTextMessageContent(ai_placeholder, parse_mode=HTML),
                    reply_markup=InlineKeyboardMarkup([
                        [InlineKeyboardButton("⚡ Generate Answer Now", callback_data=f"nminl:ask:{tok_id}")]
                    ]),
                )
            )

    # 2) Upcoming Test Planner Card
    if not q_raw or any(k in q_low for k in ("test", "syllabus", "yakeen", "planner")):
        try:
            from app.handlers import yakeen as _yk
            y_msg, y_dt = _yk.get_upcoming_yakeen_message()
            if y_msg:
                results.append(
                    InlineQueryResultArticle(
                        id="yakeen_next",
                        title="📅 Upcoming Yakeen 2.0 Test & Syllabus",
                        description=f"Next scheduled test ({y_dt})",
                        input_message_content=InputTextMessageContent(y_msg[:3800], parse_mode=HTML),
                    )
                )
        except Exception:
            pass

    # 3) Today's Daily Series Episode
    if not q_raw or any(k in q_low for k in ("series", "udaan", "khamosh", "episode", "motivation")):
        try:
            from app.services import daily_vichaar_library as _dvl
            ep, _ = _dvl.build_hybrid_book_vichaar_sync(slot="subah", ask_ai_fn=None)
            ep_html = _dvl.render_vichaar_card_html(json.dumps(ep), slot="subah")
            results.append(
                InlineQueryResultArticle(
                    id=f"series_{ep.get('day_num', 1)}",
                    title=f"🎬 Today's Series · {ep.get('series_name')} (Day {ep.get('day_num')}/{ep.get('total_days')})",
                    description=ep.get("title", "Daily Episode"),
                    input_message_content=InputTextMessageContent(ep_html[:3800], parse_mode=HTML),
                )
            )
        except Exception:
            pass

    # 4) Verified NEET/JEE Interactive MCQs
    if not used_whisper and not m_nh and not m_ch:
        topic_q = re.sub(r"^(?:quiz|mcq)\s*", "", q_raw, flags=re.I).strip() if q_low.startswith(("quiz", "mcq")) else (q_raw if len(q_raw) >= 3 else "")
        mcqs = await asyncio.to_thread(store.search_inline_mcqs, topic_q, 6)
        for m in mcqs:
            card_html, card_kb = build_mcq_card_fn(m, chosen_opt="")
            results.append(
                InlineQueryResultArticle(
                    id=f"mcq_{m['id']}",
                    title=f"🎯 [{m.get('subject', 'NEET')}] {str(m.get('question_text') or '')[:55]}",
                    description=f"Chapter: {m.get('chapter', 'Practice')} · Interactive 4-option MCQ",
                    input_message_content=InputTextMessageContent(card_html, parse_mode=HTML),
                    reply_markup=card_kb,
                )
            )

    # CRITICAL: cache_time=0 for personal whispers so every send gets a fresh unique wid!
    await iq.answer(results[:15], cache_time=(0 if used_whisper else 2), is_personal=True)


# ==============================================================================
# 7. UNIFIED INLINE CALLBACK HANDLER (`nminl:wh:`, `nminl:nh:`, `nminl:ch:`)
# ==============================================================================
async def handle_pro_inline_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    safe_edit_fn: Any,
) -> bool:
    """Handle upgraded `nminl:wh:`, `nminl:nh:`, `nminl:ch:` callbacks. Returns True if handled."""
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return False

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""

    # 1. Pro Whisper Open (Supports Burn-after-reading, Anonymous, Normal & Anon-Burn!)
    if act == "wh" and len(parts) >= 3:
        wid = parts[2]
        wh = await asyncio.to_thread(read_pro_whisper, wid)
        if not wh:
            await q.answer("💨 This whisper has expired or been deleted.", show_alert=True)
            return True

        mode = str(wh.get("mode") or "normal")
        is_burn = mode in ("burn", "anon_burn")
        is_anon = mode in ("anon", "anon_burn")
        burned = bool(int(wh.get("burned") or 0))
        sender_id = int(wh.get("sender_id") or 0)
        target_uid = int(wh.get("target_user_id") or 0)
        target_un = str(wh.get("target_username") or "").lstrip("@").lower()
        target_lbl = str(wh.get("target_label") or (f"@{target_un}" if target_un else "Target"))
        clicker_uid = int(user.id)
        clicker_un = str(getattr(user, "username", "") or "").lstrip("@").lower()

        # v103.0 Multi-Target + Channel ID (`-100...`) & Channel `@username` Authorization!
        t_list: list[dict[str, Any]] = []
        raw_tj = str(wh.get("targets_json") or "").strip()
        if raw_tj:
            try:
                parsed_tl = json.loads(raw_tj)
                if isinstance(parsed_tl, list):
                    t_list = [x for x in parsed_tl if isinstance(x, dict)]
            except Exception:
                t_list = []
        if not t_list:
            t_list = [{
                "id": target_uid,
                "username": target_un,
                "label": target_lbl,
                "is_channel": bool(int(wh.get("is_channel") or 0) or _wch.is_channel_id(target_uid)),
            }]

        cur_chat_id = int(getattr(getattr(q, "message", None), "chat_id", 0) or 0)
        is_target = False
        has_channel_target = False
        unverified_ch_ref = ""

        for t in t_list:
            t_id_i = int(t.get("id") or 0)
            t_un_s = str(t.get("username") or "").lstrip("@").lower()
            if t_id_i > 0 and clicker_uid == t_id_i:
                is_target = True
                break
            if t_un_s and clicker_un and clicker_un == t_un_s:
                is_target = True
                break

        # If not direct personal match, check Channel Ownership / Admin (live API + verified DB link!)
        if not is_target:
            for t in t_list:
                t_id_i = int(t.get("id") or 0)
                t_un_s = str(t.get("username") or "").lstrip("@").lower()
                if _wch.is_channel_id(t_id_i) or bool(t.get("is_channel")) or t_un_s:
                    auth_ok, confirmed_ch, ch_ref = await _wch.verify_user_owns_channel(
                        context.bot,
                        clicker_uid,
                        channel_id=t_id_i,
                        channel_username=t_un_s,
                        current_chat_id=cur_chat_id,
                    )
                    if confirmed_ch:
                        has_channel_target = True
                        if ch_ref and not unverified_ch_ref:
                            unverified_ch_ref = ch_ref
                    if auth_ok:
                        is_target = True
                        break

        is_sender = (clicker_uid == sender_id)
        if not is_target and not is_sender and not _is_owner(clicker_uid):
            if has_channel_target:
                ch_hint = unverified_ch_ref or target_lbl
                await q.answer(
                    f"📢 Channel whisper for {target_lbl}!\n"
                    f"Owner/Admin ho? Bot DM me bhejo:\n/linkchannel {ch_hint}\n(ya bot ko channel admin banao)",
                    show_alert=True,
                )
            else:
                await q.answer(f"🔒 Only {target_lbl} can open this whisper!", show_alert=True)
            return True

        if burned:
            await q.answer("💨 Disappeared for good — this one-time whisper was already read.", show_alert=True)
            return True

        secret = str(wh.get("secret_text") or "").strip()
        if not secret:
            await q.answer("💨 Whisper content is empty or already burned.", show_alert=True)
            return True

        # Sender preview on a Burn whisper does NOT burn it before the recipient reads!
        if is_burn and is_sender and not is_target:
            await q.answer(f"👁️ Preview (not burned yet):\n{secret[:165]}", show_alert=True)
            return True

        # Long secret (>185 chars): also deliver full text privately in DM so nothing gets truncated!
        dm_sent_note = ""
        if len(secret) > 185:
            try:
                hdr_dm = "🎭 <b>Anonymous Whisper (Full Text)</b>" if is_anon else f"🤫 <b>Whisper from {html.escape(str(wh.get('sender_name') or 'User'))}</b>"
                await context.bot.send_message(
                    chat_id=clicker_uid,
                    text=f"{hdr_dm}\n\n<blockquote>{html.escape(secret)}</blockquote>",
                    parse_mode=HTML,
                    protect_content=True,
                )
                dm_sent_note = "\n\n📩 Full message sent to your Bot DM!"
            except Exception:
                dm_sent_note = "\n(Start bot DM for full text)"

        if is_burn and is_target:
            pop_txt = f"🔥 {secret[:155]}{dm_sent_note}" if dm_sent_note else f"🔥 {secret[:190]}"
            await q.answer(pop_txt[:198], show_alert=True)
            opener = _clean_display(getattr(user, "first_name", ""), "User")
            await asyncio.to_thread(mark_pro_whisper_opened, wid, burn=True, opener_label=opener)
            burned_txt, burned_kb = build_whisper_card(
                wid,
                mode=mode,
                sender_id=sender_id,
                sender_name=str(wh.get("sender_name") or "User"),
                sender_username=str(wh.get("sender_username") or ""),
                target_user_id=target_uid,
                target_username=target_un,
                target_label=target_lbl,
                burned=True,
                is_channel=bool(int(wh.get("is_channel") or 0) or _wch.is_channel_id(target_uid)),
                targets_list=t_list,
            )
            await safe_edit_fn(q, context.bot, burned_txt, reply_markup=burned_kb)
            return True

        # Normal / Anonymous whisper (or Owner peek without burning)
        prefix_ico = "🎭 " if is_anon else "🤫 "
        pop_txt = f"{prefix_ico}{secret[:155]}{dm_sent_note}" if dm_sent_note else f"{prefix_ico}{secret[:192]}"
        await q.answer(pop_txt[:198], show_alert=True)
        if is_target:
            await asyncio.to_thread(mark_pro_whisper_opened, wid, burn=False, opener_label=_clean_display(getattr(user, "first_name", ""), "User"))
        return True

    # 2. Interactive Name & Username History Tab Switch (`nminl:nh:<uid>:<tab>`)
    if act == "nh" and len(parts) >= 4:
        if get_extra_bool("name_history_owner_only") and not _is_owner(user.id):
            await q.answer("🔐 Name History is Owner-only.", show_alert=True)
            return True
        uid = int(parts[2])
        tab = parts[3] if parts[3] in ("names", "usernames", "both") else "both"
        await q.answer()
        uinfo = await asyncio.to_thread(resolve_user_record, str(uid)) or {"user_id": uid, "username": "", "full_name": f"User {uid}"}
        txt, kb = await asyncio.to_thread(build_name_history_card, uinfo, tab)
        await safe_edit_fn(q, context.bot, txt[:3900], reply_markup=kb)
        return True

    # 3. Interactive Chat History Timeframe / Page Switch (`nminl:ch:<uid>:<rk>:<page>`)
    if act == "ch" and len(parts) >= 5:
        if get_extra_bool("chat_history_owner_only") and not _is_owner(user.id):
            await q.answer("🔐 Chat History is Owner-only.", show_alert=True)
            return True
        uid = int(parts[2])
        rk = parts[3]
        pg = max(1, int(parts[4]))
        await q.answer()
        txt, kb = await asyncio.to_thread(build_inline_chat_history_card, uid, rk, pg)
        await safe_edit_fn(q, context.bot, txt[:3900], reply_markup=kb)
        return True

    return False


# ==============================================================================
# 8. REPLY-BASED GROUP & DM COMMANDS (WHISPERS + NAME HISTORY + CHAT HISTORY)
# ==============================================================================
async def _reply_whisper_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE, *, mode: str) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return
    if not get_extra_bool("inline_whisper_pro"):
        return

    args = list(context.args or [])
    reply = getattr(msg, "reply_to_message", None)
    # Ignore fake forum topic creation reply header
    if reply and getattr(reply, "forum_topic_created", None) is not None:
        reply = None

    t_uid = 0
    t_un = ""
    t_lbl = ""
    secret_text = ""

    t_list: list[dict[str, Any]] = []
    t_is_ch = False
    rep_sender_chat = getattr(reply, "sender_chat", None) if reply else None

    if rep_sender_chat is not None and int(getattr(rep_sender_chat, "id", 0) or 0) < 0:
        # Replying to a Send-as-Channel / Linked Channel message!
        t_uid = int(rep_sender_chat.id)
        t_un = str(getattr(rep_sender_chat, "username", "") or "").lstrip("@")
        t_lbl = str(getattr(rep_sender_chat, "title", "") or (f"@{t_un}" if t_un else f"Channel {t_uid}"))
        t_is_ch = True
        await asyncio.to_thread(_wstore.upsert_channel, t_uid, t_un or None, t_lbl, str(getattr(rep_sender_chat, "type", "channel")))
        t_list = [{"id": t_uid, "username": t_un, "label": t_lbl, "is_channel": True}]
        secret_text = " ".join(args).strip()
    elif reply and getattr(reply, "from_user", None) and not reply.from_user.is_bot:
        tu = reply.from_user
        t_uid = int(tu.id)
        t_un = str(getattr(tu, "username", "") or "")
        t_lbl = " ".join(filter(None, [getattr(tu, "first_name", ""), getattr(tu, "last_name", "")])).strip() or (f"@{t_un}" if t_un else f"User {t_uid}")
        t_list = [{"id": t_uid, "username": t_un, "label": t_lbl, "is_channel": False}]
        secret_text = " ".join(args).strip()
    elif len(args) >= 2:
        t_tok = args[0].strip()
        secret_text = " ".join(args[1:]).strip()
        t_list = await _resolve_whisper_targets_live(context.bot, t_tok)
        if t_list:
            t_uid = int(t_list[0]["id"])
            t_un = str(t_list[0]["username"])
            t_lbl = str(t_list[0]["label"])
            t_is_ch = bool(t_list[0]["is_channel"])

    if not secret_text or not t_list:
        await msg.reply_text(
            "🤫 <b>Whisper Usage:</b>\n"
            "• Reply to anyone: <code>/whisper your secret message</code>\n"
            "• With @username or ID: <code>/whisper @user your secret message</code>\n"
            "• Inline anywhere: <code>@Elisha_m_bot @user secret</code> (or <code>burn</code> / <code>anon</code>)",
            parse_mode=HTML,
        )
        return

    s_name = " ".join(filter(None, [getattr(user, "first_name", ""), getattr(user, "last_name", "")])).strip() or "User"
    s_un = str(getattr(user, "username", "") or "")
    wid = await asyncio.to_thread(
        create_pro_whisper,
        sender_id=int(user.id),
        sender_name=s_name,
        sender_username=s_un,
        target_username=t_un,
        target_user_id=t_uid,
        target_label=t_lbl,
        secret_text=secret_text,
        mode=mode,
        targets_list=t_list,
        is_channel=t_is_ch,
    )
    c_txt, c_kb = build_whisper_card(
        wid,
        mode=mode,
        sender_id=int(user.id),
        sender_name=s_name,
        sender_username=s_un,
        target_user_id=t_uid,
        target_username=t_un,
        target_label=t_lbl,
        is_channel=t_is_ch,
        targets_list=t_list,
    )

    send_kw: dict[str, Any] = {
        "chat_id": chat.id,
        "text": c_txt,
        "parse_mode": HTML,
        "reply_markup": c_kb,
        "disable_web_page_preview": True,
    }
    tid = getattr(msg, "message_thread_id", None)
    if tid and getattr(msg, "is_topic_message", False):
        send_kw["message_thread_id"] = tid
    if reply:
        send_kw["reply_to_message_id"] = reply.message_id

    await context.bot.send_message(**send_kw)

    # Auto-delete sender's command message in groups so the secret text disappears immediately!
    if chat.type in ("group", "supergroup") and get_extra_bool("reply_whisper_autodel"):
        with contextlib.suppress(Exception):
            await msg.delete()


async def cmd_reply_whisper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_whisper_cmd(update, context, mode="normal")


async def cmd_reply_burn_whisper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_whisper_cmd(update, context, mode="burn")


async def cmd_reply_anon_whisper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_whisper_cmd(update, context, mode="anon")


async def cmd_reply_anon_burn_whisper(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _reply_whisper_cmd(update, context, mode="anon_burn")


def _extract_reply_or_arg_target(msg: Any, args: list[str], fallback_user: Any) -> tuple[dict[str, Any] | None, str]:
    """Resolve target from Reply (priority 1), Arg `@user`/ID (priority 2), or self (priority 3)."""
    reply = getattr(msg, "reply_to_message", None)
    if reply and getattr(reply, "forum_topic_created", None) is not None:
        reply = None

    if reply and getattr(reply, "from_user", None):
        u = reply.from_user
        full = " ".join(filter(None, [getattr(u, "first_name", ""), getattr(u, "last_name", "")])).strip() or f"User {u.id}"
        return {"user_id": int(u.id), "username": str(getattr(u, "username", "") or ""), "full_name": full}, (args[0] if args else "")

    if args:
        uinfo = resolve_user_record(args[0])
        if uinfo and int(uinfo.get("user_id") or 0) > 0:
            return uinfo, (args[1] if len(args) > 1 else "")
        return None, ""

    if fallback_user:
        full = " ".join(filter(None, [getattr(fallback_user, "first_name", ""), getattr(fallback_user, "last_name", "")])).strip() or f"User {fallback_user.id}"
        return {"user_id": int(fallback_user.id), "username": str(getattr(fallback_user, "username", "") or ""), "full_name": full}, ""
    return None, ""


async def cmd_name_username_history(update: Update, context: ContextTypes.DEFAULT_TYPE, *, default_tab: str = "both") -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not get_extra_bool("inline_name_history"):
        return
    if get_extra_bool("name_history_owner_only") and not _is_owner(user.id):
        return

    uinfo, _ = await asyncio.to_thread(_extract_reply_or_arg_target, msg, list(context.args or []), user)
    if not uinfo:
        await msg.reply_text("🪪 Reply to any user or pass <code>@username</code> / <code>USER_ID</code>.", parse_mode=HTML)
        return
    txt, kb = await asyncio.to_thread(build_name_history_card, uinfo, default_tab)
    await msg.reply_text(txt[:3900], parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def cmd_nh_both(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_name_username_history(update, context, default_tab="both")


async def cmd_nh_names(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_name_username_history(update, context, default_tab="names")


async def cmd_nh_usernames(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await cmd_name_username_history(update, context, default_tab="usernames")


async def cmd_ch_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Interactive Chat History via `/ch` (works with Reply OR `@username` / ID, respects `/modes` privacy toggle)."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not get_extra_bool("inline_chat_history"):
        return
    if get_extra_bool("chat_history_owner_only") and not _is_owner(user.id):
        await msg.reply_text("🔐 Chat History is currently Owner-only (toggleable in /modes).")
        return

    uinfo, rk_arg = await asyncio.to_thread(_extract_reply_or_arg_target, msg, list(context.args or []), None)
    if not uinfo:
        await msg.reply_text(
            "📜 <b>Chat History Usage:</b>\n"
            "• Reply to any message with <code>/ch</code> (or <code>/ch 7d</code>)\n"
            "• Or: <code>/ch @username 7d</code> · Inline: <code>@Elisha_m_bot history @username</code>",
            parse_mode=HTML,
        )
        return
    txt, kb = await asyncio.to_thread(build_inline_chat_history_card, int(uinfo["user_id"]), rk_arg or "24h", 1)
    await msg.reply_text(txt[:3900], parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


# ==============================================================================
# 9. `/modes` SUB-PANEL FOR INLINE, WHISPERS & HISTORY CONTROLS
# ==============================================================================
def render_inline_whisper_modes_panel() -> tuple[str, InlineKeyboardMarkup]:
    wh_on = get_extra_bool("inline_whisper_pro")
    ch_on = get_extra_bool("inline_chat_history")
    nh_on = get_extra_bool("inline_name_history")
    ch_own = get_extra_bool("chat_history_owner_only")
    nh_own = get_extra_bool("name_history_owner_only")
    ad_on = get_extra_bool("reply_whisper_autodel")

    text = (
        "🤫 <b>INLINE · WHISPER · HISTORY STUDIO (/modes)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• 🔥 <b>Whispers (Burn/Anon/Secret):</b> {'🟢 ON' if wh_on else '🔴 OFF'}\n"
        f"• 📜 <b>Chat History (Inline &amp; Reply):</b> {'🟢 ON' if ch_on else '🔴 OFF'}\n"
        f"• 🪪 <b>Name &amp; Username History:</b> {'🟢 ON' if nh_on else '🔴 OFF'}\n"
        f"• 🔐 <b>Chat History Access:</b> <code>{'Owner Only' if ch_own else 'Everyone'}</code>\n"
        f"• 🔐 <b>Name History Access:</b> <code>{'Owner Only' if nh_own else 'Everyone'}</code>\n"
        f"• 🗑️ <b>Auto-Delete Reply Whisper Cmd:</b> {'🟢 ON' if ad_on else '🔴 OFF'}\n\n"
        "<b>⚡ Quick Commands (Inline &amp; Group Reply):</b>\n"
        "• Inline Whisper: <code>@Elisha_m_bot @user secret</code>\n"
        "• Reply Whisper: <code>/whisper</code>\n"
        "• Name History: <code>@Elisha_m_bot name @user</code> · Reply <code>/nh</code> / <code>/namehistory</code>\n"
        "• Chat History: <code>@Elisha_m_bot history @user 7d</code> · Reply <code>/ch</code> / <code>/chathistory</code>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🔥 Whispers: {'ON' if wh_on else 'OFF'}", callback_data="nmmodes:inltog:inline_whisper_pro"),
            InlineKeyboardButton(f"🗑️ AutoDel Cmd: {'ON' if ad_on else 'OFF'}", callback_data="nmmodes:inltog:reply_whisper_autodel"),
        ],
        [
            InlineKeyboardButton(f"📜 Chat Hist: {'ON' if ch_on else 'OFF'}", callback_data="nmmodes:inltog:inline_chat_history"),
            InlineKeyboardButton(f"🪪 Name Hist: {'ON' if nh_on else 'OFF'}", callback_data="nmmodes:inltog:inline_name_history"),
        ],
        [
            InlineKeyboardButton(f"🔐 Chat: {'Owner' if ch_own else 'Public'}", callback_data="nmmodes:inltog:chat_history_owner_only"),
            InlineKeyboardButton(f"🔐 Name: {'Owner' if nh_own else 'Public'}", callback_data="nmmodes:inltog:name_history_owner_only"),
        ],
        [
            InlineKeyboardButton("✍️ Test Inline Now", switch_inline_query_current_chat=""),
            InlineKeyboardButton("◀ Back to /modes", callback_data="nmmodes:home"),
        ],
    ])
    return text, kb


def register_reply_whisper_and_history_handlers(app: Any, base_group: int) -> None:
    """Register non-conflicting Reply Whisper & Group Name/Chat History commands."""
    ensure_inline_whisper_schema()

    # Reply Whisper: ONLY `/whisper` slash command kept (extra /w, /bwh, /anon, /aburn removed; Inline @Elisha_m_bot stays ON!)
    app.add_handler(CommandHandler("whisper", cmd_reply_whisper), group=base_group)

    # Name & Username History with Reply (Groups for /namehistory & /usernamehistory so Private sangmata.py stays untouched;
    # and BOTH Group + DM for /nh, /unh, /whois!)
    app.add_handler(CommandHandler("namehistory", cmd_nh_names, filters=filters.ChatType.GROUPS), group=base_group)
    app.add_handler(CommandHandler("usernamehistory", cmd_nh_usernames, filters=filters.ChatType.GROUPS), group=base_group)
    app.add_handler(CommandHandler(["nh", "whois"], cmd_nh_both), group=base_group)
    app.add_handler(CommandHandler("unh", cmd_nh_usernames), group=base_group)

    # Quick Chat History with Reply (`/ch` — existing `/chathistory` stays 100% untouched!)
    app.add_handler(CommandHandler("ch", cmd_ch_reply), group=base_group)

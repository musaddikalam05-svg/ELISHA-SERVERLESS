# -*- coding: utf-8 -*-
"""ELISHA AI Voting Studio Pro (v19.0).

Ultra-advanced Telegram Group Voting & Election Engine powered by Groq AI + Pillow Animated GIFs:
  - 100% backward-compatible with existing `voting_system.db` (zero data loss!)
  - Anonymous Mode (privacy-sealed) & Non-Anonymous Mode (live Public Voter Roster + Who Voted)
  - Single-Choice & Multi-Choice Ballots, Lock/Allow Vote Change, Secret Ballot (hide counts till end)
  - Auto-Close Timers (5m..7d) + Target Vote Auto-Completion + Background Scheduler
  - Powered by Groq AI Multi-Key Pool:
      * AI Full Poll Architect (1-line topic -> Title + Smart HTML Caption + Emoji Options)
      * AI Smart Caption Rewriter (4 tones: Hype / Royal / Academic / Fun-Hinglish)
      * AI Live Race Commentary (mid-vote hype pulse)
      * AI Grand Winner Verdict & Analysis on Vote Completion
  - Dramatic Vote-Complete Reveal Animation:
      * Multi-stage live suspense countdown edit sequence in group
      * Pillow-rendered 24-frame HD Animated Trophy & Rising Bar-Chart GIF with Confetti
      * Frozen final poll card + Owner DM report + Advanced CSV Audit Export
"""
from __future__ import annotations

import asyncio
import contextlib
import csv
from datetime import datetime, timedelta
import html
import io
import json
import logging
import math
import os
from pathlib import Path
import random
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputFile,
    MessageEntity,
    Update,
)
from telegram.constants import ChatType
from telegram.error import BadRequest, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logger = logging.getLogger("elisha.voting_pro")

# ELISHA_AI_VOTING_STUDIO_PRO_V19
IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "voting_system.db"
PREFIX = "elvote:"
WIZARD_KEY = "elvote_pro_wizard"
PRIMARY_OWNER = 8949872235

OWNER_ONLY_ALERT = "🔒 Only 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 can use this button."

AI_TONES: Dict[str, Tuple[str, str]] = {
    "hype": ("🔥 Hype Community", "high-energy, exciting Telegram community announcement"),
    "royal": ("👑 Royal Prestige", "premium, prestigious, refined academic royalty vibe"),
    "academic": ("📚 NEET Academic", "sharp, motivating, disciplined NEET aspirant tone"),
    "fun": ("😎 Fun Hinglish", "warm, witty, natural Hinglish Indian student peer vibe"),
}
AI_TONE_ORDER = ["hype", "royal", "academic", "fun"]

TIMER_PRESETS: List[Tuple[str, int]] = [
    ("Off", 0),
    ("5m", 5),
    ("15m", 15),
    ("30m", 30),
    ("1h", 60),
    ("3h", 180),
    ("6h", 360),
    ("12h", 720),
    ("24h", 1440),
    ("3d", 4320),
]

TARGET_PRESETS = [0, 10, 25, 50, 100, 250, 500]

OPTION_MEDALS = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
OPTION_CIRCLES = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

# Live debounce state for high-concurrency group voting refreshes
_REFRESH_LOCKS: Dict[int, asyncio.Lock] = {}
_REFRESH_PENDING: Dict[int, bool] = {}
_LAST_REFRESH_TS: Dict[int, float] = {}
_COMPLETION_IN_PROGRESS: set[int] = set()
_SCHEDULER_STARTED = False


def _get_owner_ids() -> List[int]:
    ids: List[int] = [PRIMARY_OWNER]
    for mod_name in ("app.handlers.api_keys", "app.config.settings"):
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


def _owner_private(update: Update) -> bool:
    u = update.effective_user
    c = update.effective_chat
    return bool(u and c and _is_owner(u.id) and c.type == ChatType.PRIVATE)


# ==============================================================================
# DATABASE LAYER (ZERO-LOSS MIGRATION ON EXISTING voting_system.db)
# ==============================================================================
def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=30.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_voting_db() -> None:
    with _connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            chat_id INTEGER NOT NULL,
            message_thread_id INTEGER,
            message_id INTEGER,
            caption TEXT NOT NULL,
            caption_entities TEXT NOT NULL DEFAULT '[]',
            image_file_id TEXT,
            target INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'draft',
            unlocked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS campaign_options (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            label TEXT NOT NULL,
            style TEXT NOT NULL DEFAULT 'primary',
            position INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS campaign_votes (
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL,
            option_id INTEGER NOT NULL REFERENCES campaign_options(id) ON DELETE CASCADE,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (campaign_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS campaign_votes_multi (
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL,
            option_id INTEGER NOT NULL REFERENCES campaign_options(id) ON DELETE CASCADE,
            username TEXT NOT NULL DEFAULT '',
            full_name TEXT NOT NULL DEFAULT '',
            voted_at_ist TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (campaign_id, user_id, option_id)
        );
        CREATE INDEX IF NOT EXISTS idx_cvm_camp ON campaign_votes_multi(campaign_id);
        CREATE INDEX IF NOT EXISTS idx_cvm_opt ON campaign_votes_multi(campaign_id, option_id);
        """)

        cols = {r[1] for r in con.execute("PRAGMA table_info(campaigns)").fetchall()}
        migrations = [
            ("message_thread_id", "INTEGER"),
            ("caption_entities", "TEXT NOT NULL DEFAULT '[]'"),
            ("title", "TEXT NOT NULL DEFAULT ''"),
            ("is_anonymous", "INTEGER NOT NULL DEFAULT 1"),
            ("allow_multi", "INTEGER NOT NULL DEFAULT 0"),
            ("allow_change", "INTEGER NOT NULL DEFAULT 1"),
            ("hide_results_until_close", "INTEGER NOT NULL DEFAULT 0"),
            ("show_live_bars", "INTEGER NOT NULL DEFAULT 1"),
            ("auto_pin", "INTEGER NOT NULL DEFAULT 0"),
            ("ai_tone", "TEXT NOT NULL DEFAULT 'hype'"),
            ("ai_commentary", "TEXT NOT NULL DEFAULT ''"),
            ("timer_minutes", "INTEGER NOT NULL DEFAULT 0"),
            ("closes_at", "REAL"),
            ("reveal_anim", "INTEGER NOT NULL DEFAULT 1"),
            ("completion_triggered", "INTEGER NOT NULL DEFAULT 0"),
            ("closed_at", "TEXT DEFAULT ''"),
            ("winner_summary", "TEXT NOT NULL DEFAULT ''"),
            ("group_title", "TEXT NOT NULL DEFAULT ''"),
            # ELISHA_VOTING_OWNER_DM_AUDIT_V19_1
            ("owner_dm_live_alerts", "INTEGER NOT NULL DEFAULT 1"),
        ]
        for col_name, col_def in migrations:
            if col_name not in cols:
                con.execute(f"ALTER TABLE campaigns ADD COLUMN {col_name} {col_def}")

        # Safe one-time backfill from legacy campaign_votes into campaign_votes_multi
        con.execute("""
            INSERT OR IGNORE INTO campaign_votes_multi
            (campaign_id, user_id, option_id, username, full_name, voted_at_ist, updated_at)
            SELECT campaign_id, user_id, option_id, '', '', updated_at, updated_at
            FROM campaign_votes
        """)
        con.commit()


def _get_campaign(cid: int) -> Optional[Dict[str, Any]]:
    with _connect() as con:
        r = con.execute("SELECT * FROM campaigns WHERE id=?", (int(cid),)).fetchone()
        return dict(r) if r else None


def _update_campaign(cid: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [int(cid)]
    with _connect() as con:
        con.execute(f"UPDATE campaigns SET {cols} WHERE id=?", vals)
        con.commit()


def _get_options_with_counts(cid: int) -> List[Dict[str, Any]]:
    with _connect() as con:
        rows = con.execute(
            """
            SELECT o.id, o.campaign_id, o.label, o.style, o.position,
                   COUNT(v.user_id) AS votes
            FROM campaign_options o
            LEFT JOIN campaign_votes_multi v
                ON v.option_id = o.id AND v.campaign_id = o.campaign_id
            WHERE o.campaign_id = ?
            GROUP BY o.id
            ORDER BY o.position ASC, o.id ASC
            """,
            (int(cid),),
        ).fetchall()
        return [dict(r) for r in rows]


def _get_vote_totals(cid: int) -> Tuple[int, int]:
    """Return (total_ballots_cast, unique_voters_count)."""
    with _connect() as con:
        r = con.execute(
            """
            SELECT COUNT(*) AS ballots, COUNT(DISTINCT user_id) AS voters
            FROM campaign_votes_multi WHERE campaign_id=?
            """,
            (int(cid),),
        ).fetchone()
        return int(r["ballots"] or 0), int(r["voters"] or 0)


def _get_voters_by_option(cid: int) -> Dict[int, List[Dict[str, Any]]]:
    with _connect() as con:
        rows = con.execute(
            """
            SELECT option_id, user_id, username, full_name, voted_at_ist
            FROM campaign_votes_multi
            WHERE campaign_id=?
            ORDER BY updated_at DESC
            """,
            (int(cid),),
        ).fetchall()
    out: Dict[int, List[Dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(int(r["option_id"]), []).append(dict(r))
    return out


def _get_user_votes(cid: int, user_id: int) -> List[int]:
    with _connect() as con:
        rows = con.execute(
            "SELECT option_id FROM campaign_votes_multi WHERE campaign_id=? AND user_id=?",
            (int(cid), int(user_id)),
        ).fetchall()
        return [int(r["option_id"]) for r in rows]


def _cast_vote_sync(
    cid: int,
    option_id: int,
    user_id: int,
    username: str,
    full_name: str,
) -> Dict[str, Any]:
    """Thread-safe atomic vote casting supporting Single/Multi-Choice & Vote Change Lock."""
    c = _get_campaign(cid)
    if not c:
        return {"ok": False, "msg": "Campaign not found.", "alert": True}
    if c["status"] != "active":
        return {"ok": False, "msg": f"🔒 Voting is currently {c['status']}.", "alert": True}

    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    uname = str(username or "").strip().lstrip("@")
    fname = str(full_name or f"User {user_id}").strip()
    allow_multi = bool(c.get("allow_multi"))
    allow_change = bool(c.get("allow_change", 1))

    with _connect() as con:
        opt = con.execute(
            "SELECT id, label FROM campaign_options WHERE id=? AND campaign_id=?",
            (int(option_id), int(cid)),
        ).fetchone()
        if not opt:
            return {"ok": False, "msg": "Invalid option.", "alert": True}

        existing = [
            int(r["option_id"])
            for r in con.execute(
                "SELECT option_id FROM campaign_votes_multi WHERE campaign_id=? AND user_id=?",
                (int(cid), int(user_id)),
            ).fetchall()
        ]

        if allow_multi:
            if option_id in existing:
                if not allow_change:
                    return {"ok": False, "msg": "🔒 Votes are locked — you cannot unvote.", "alert": True}
                con.execute(
                    "DELETE FROM campaign_votes_multi WHERE campaign_id=? AND user_id=? AND option_id=?",
                    (int(cid), int(user_id), int(option_id)),
                )
                action_msg = f"↩️ Removed vote for: {opt['label'][:36]}"
            else:
                con.execute(
                    """
                    INSERT OR REPLACE INTO campaign_votes_multi
                    (campaign_id, user_id, option_id, username, full_name, voted_at_ist, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (int(cid), int(user_id), int(option_id), uname, fname, now_ist),
                )
                action_msg = f"✅ Added vote: {opt['label'][:36]}"
        else:
            if existing:
                if existing[0] == option_id:
                    if not allow_change:
                        return {"ok": False, "msg": "🔒 You already locked your vote!", "alert": True}
                    con.execute(
                        "DELETE FROM campaign_votes_multi WHERE campaign_id=? AND user_id=?",
                        (int(cid), int(user_id)),
                    )
                    con.execute(
                        "DELETE FROM campaign_votes WHERE campaign_id=? AND user_id=?",
                        (int(cid), int(user_id)),
                    )
                    action_msg = f"↩️ Retracted vote from: {opt['label'][:36]}"
                else:
                    if not allow_change:
                        return {"ok": False, "msg": "🔒 Vote is locked! You cannot change your choice.", "alert": True}
                    con.execute(
                        "DELETE FROM campaign_votes_multi WHERE campaign_id=? AND user_id=?",
                        (int(cid), int(user_id)),
                    )
                    con.execute(
                        """
                        INSERT INTO campaign_votes_multi
                        (campaign_id, user_id, option_id, username, full_name, voted_at_ist, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                        """,
                        (int(cid), int(user_id), int(option_id), uname, fname, now_ist),
                    )
                    con.execute(
                        """
                        INSERT INTO campaign_votes (campaign_id, user_id, option_id, updated_at)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                        ON CONFLICT(campaign_id, user_id) DO UPDATE SET
                            option_id=excluded.option_id, updated_at=CURRENT_TIMESTAMP
                        """,
                        (int(cid), int(user_id), int(option_id)),
                    )
                    action_msg = f"🔄 Switched vote to: {opt['label'][:36]}"
            else:
                con.execute(
                    """
                    INSERT INTO campaign_votes_multi
                    (campaign_id, user_id, option_id, username, full_name, voted_at_ist, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (int(cid), int(user_id), int(option_id), uname, fname, now_ist),
                )
                con.execute(
                    """
                    INSERT OR REPLACE INTO campaign_votes (campaign_id, user_id, option_id, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (int(cid), int(user_id), int(option_id)),
                )
                action_msg = f"✅ Voted: {opt['label'][:36]}"

        con.commit()

    ballots, voters = _get_vote_totals(cid)
    target = int(c.get("target") or 0)
    reached_target = bool(target > 0 and voters >= target and not int(c.get("completion_triggered") or 0))
    return {
        "ok": True,
        "msg": action_msg,
        "alert": False,
        "ballots": ballots,
        "voters": voters,
        "reached_target": reached_target,
        "option_label": str(opt["label"]),
        "is_anonymous": bool(c.get("is_anonymous", 1)),
        "owner_dm_live_alerts": bool(c.get("owner_dm_live_alerts", 1)),
        "title": str(c.get("title") or ""),
        "group_title": str(c.get("group_title") or ""),
        "target": target,
    }


def _list_known_groups_sync() -> List[Tuple[int, str]]:
    """Fetch approved/known groups from quiz_bot.db for 1-tap target selection."""
    out: Dict[int, str] = {}
    qdb = BASE_DIR / "quiz_bot.db"
    if qdb.exists():
        try:
            con = sqlite3.connect(qdb, timeout=10.0)
            con.row_factory = sqlite3.Row
            for tbl_sql in (
                "SELECT id AS gid, title FROM groups WHERE id < 0",
                "SELECT DISTINCT group_id AS gid, '' AS title FROM group_welcome_history WHERE group_id < 0",
            ):
                with contextlib.suppress(Exception):
                    for r in con.execute(tbl_sql).fetchall():
                        gid = int(r["gid"])
                        ttl = str(r["title"] or "").strip()
                        if gid not in out or (ttl and not out[gid]):
                            out[gid] = ttl or f"Group {gid}"
            con.close()
        except Exception:
            pass
    # Also include groups from existing voting campaigns
    with contextlib.suppress(Exception):
        with _connect() as vcon:
            for r in vcon.execute("SELECT DISTINCT chat_id, group_title FROM campaigns WHERE chat_id < 0").fetchall():
                gid = int(r["chat_id"])
                if gid not in out:
                    out[gid] = str(r["group_title"] or f"Group {gid}")
    return sorted(out.items(), key=lambda x: x[1].lower())[:16]


# ==============================================================================
# GROQ AI ENGINE (MULTI-KEY POOL + SMART FALLBACKS)
# ==============================================================================
def _get_groq_keys_sync() -> List[str]:
    keys: List[str] = []
    try:
        from app.services.ai_key_status_service import list_groq_keys
        for item in (list_groq_keys() or []):
            k = item.get("key") if isinstance(item, dict) else str(item)
            if k and k.startswith("gsk_") and k not in keys:
                keys.append(k)
    except Exception:
        pass
    try:
        from app.services.api_key_manager import get_api_keys
        for k in (get_api_keys("groq") or []):
            if k and k.startswith("gsk_") and k not in keys:
                keys.append(k)
    except Exception:
        pass
    for env_name in ("GROQ_API_KEY", "GROQ_API_KEYS"):
        raw = os.getenv(env_name, "").strip()
        for k in re.split(r"[\s,;]+", raw):
            if k and k.startswith("gsk_") and k not in keys:
                keys.append(k)
    return keys


def _groq_chat_sync(system_prompt: str, user_prompt: str, *, temperature: float = 0.75, max_tokens: int = 550) -> Optional[str]:
    keys = _get_groq_keys_sync()
    if not keys:
        return None
    import httpx

    models = ["llama-3.3-70b-versatile", "qwen/qwen3-32b", "llama-3.1-8b-instant"]
    headers_base = {"Content-Type": "application/json"}

    for model in models:
        for key in keys[:4]:
            try:
                resp = httpx.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={**headers_base, "Authorization": f"Bearer {key}"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                    timeout=18.0,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    txt = str(data["choices"][0]["message"]["content"] or "").strip()
                    # Strip any <think>...</think> tags if qwen3 outputs them
                    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
                    if txt:
                        return txt
                elif resp.status_code in (401, 403, 429):
                    continue
            except Exception as exc:
                logger.debug("voting AI try failed (%s): %s", model, exc)
                continue
    return None


def _sanitize_tg_html(raw: str) -> str:
    """Keep only Telegram-safe HTML tags; escape stray angle brackets."""
    txt = str(raw or "").strip()
    txt = re.sub(r"^```(?:html|json)?\s*|\s*```$", "", txt, flags=re.I | re.S).strip()
    # Replace markdown bold/italic if model slipped them in
    txt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", txt)
    # Remove unsupported tags like <p>, <br>, <div>, <ul>, <li>
    txt = re.sub(r"<br\s*/?>", "\n", txt, flags=re.I)
    txt = re.sub(r"</?(?:p|div|span|ul|ol|li|h[1-6])[^>]*>", "", txt, flags=re.I)
    return txt.strip()


def ai_generate_full_poll_sync(topic: str, tone_key: str = "hype") -> Dict[str, Any]:
    """Generate complete poll (title, smart Telegram HTML caption, 4 options) from a short topic."""
    tone_label, tone_desc = AI_TONES.get(tone_key, AI_TONES["hype"])
    sys_p = (
        "You are ELISHA AI Voting Studio Architect for an Indian Telegram study & community group. "
        "Return STRICT valid JSON only (no markdown fences) with keys: "
        '"title" (max 55 chars), '
        '"caption_html" (engaging Telegram HTML using ONLY <b>, <i>, <blockquote>, emojis; max 360 chars), '
        '"options" (array of 4 short punchy voting options, each starting with a fitting emoji, max 32 chars each).'
    )
    usr_p = f"Topic: {topic}\nTone: {tone_label} ({tone_desc})\nCreate an irresistible poll that gets maximum member votes!"
    raw = _groq_chat_sync(sys_p, usr_p, temperature=0.8, max_tokens=500)
    if raw:
        try:
            m = re.search(r"\{.*\}", raw, flags=re.S)
            obj = json.loads(m.group(0) if m else raw)
            title = str(obj.get("title") or topic).strip()[:60]
            cap = _sanitize_tg_html(str(obj.get("caption_html") or ""))[:600]
            opts = [str(x).strip()[:48] for x in (obj.get("options") or []) if str(x).strip()][:8]
            if cap and len(opts) >= 2:
                return {"title": title, "caption": cap, "options": opts, "ai_powered": True}
        except Exception:
            pass

    # Clean deterministic fallback if all keys cooling
    safe_t = html.escape(topic.strip()[:80])
    return {
        "title": topic.strip()[:55],
        "caption": (
            f"🗳️ <b>{safe_t}</b>\n\n"
            "<blockquote>✨ Your voice decides! Tap your choice below and watch live results roll in.</blockquote>"
        ),
        "options": ["🔥 Option A — Strongly Yes", "⚡ Option B — Yes with changes", "🤔 Option C — Maybe later", "❌ Option D — No"],
        "ai_powered": False,
    }


def ai_polish_caption_sync(title: str, current_caption: str, options: List[str], tone_key: str = "hype") -> str:
    tone_label, tone_desc = AI_TONES.get(tone_key, AI_TONES["hype"])
    sys_p = (
        "You are ELISHA AI Copywriter for Telegram polls. Rewrite the voting caption to be super engaging, "
        "crisp, and clean using ONLY Telegram HTML tags (<b>, <i>, <blockquote>). Max 380 characters. "
        "Do NOT list the options as bullet points (they are already inline buttons). Return ONLY the HTML text."
    )
    usr_p = (
        f"Title: {title}\nCurrent Caption: {current_caption}\n"
        f"Options: {', '.join(options)}\nTarget Tone: {tone_label} ({tone_desc})"
    )
    raw = _groq_chat_sync(sys_p, usr_p, temperature=0.82, max_tokens=300)
    if raw:
        cleaned = _sanitize_tg_html(raw)
        if cleaned:
            return cleaned[:600]
    safe = html.escape(current_caption or title or "Community Vote")
    return f"🗳️ <b>{safe}</b>\n\n<blockquote>⚡ Cast your vote below — every single vote shapes the final verdict!</blockquote>"


def ai_generate_live_commentary_sync(c: Dict[str, Any], options: List[Dict[str, Any]], total_voters: int) -> str:
    ranked = sorted(options, key=lambda x: (-int(x["votes"]), int(x["position"])))
    total_b = sum(int(x["votes"]) for x in ranked)
    summary_lines = [
        f"- {o['label']}: {o['votes']} votes ({round((o['votes'] / max(1, total_b)) * 100, 1)}%)"
        for o in ranked
    ]
    sys_p = (
        "You are ELISHA AI Live Election Commentator. Write a crisp, energetic 2-line Telegram HTML live update "
        "(ONLY <b>, <i>, <blockquote>, emojis, max 220 chars) hyping up the current race and nudging undecided members to vote!"
    )
    usr_p = f"Poll: {c.get('title') or c.get('caption')[:60]}\nTotal voters: {total_voters}\nStandings:\n" + "\n".join(summary_lines)
    raw = _groq_chat_sync(sys_p, usr_p, temperature=0.85, max_tokens=180)
    if raw:
        return _sanitize_tg_html(raw)[:320]
    if ranked and ranked[0]["votes"] > 0:
        lead = html.escape(ranked[0]["label"])
        return f"🎙️ <b>LIVE PULSE:</b> <b>{lead}</b> is currently leading the race with <b>{ranked[0]['votes']}</b> votes — jump in and shift the scoreboard! 🔥"
    return "🎙️ <b>LIVE PULSE:</b> The ballot box is wide open — cast the first vote and set the momentum! ⚡"


def ai_generate_winner_verdict_sync(c: Dict[str, Any], ranked: List[Dict[str, Any]], total_voters: int) -> str:
    total_b = sum(int(x["votes"]) for x in ranked)
    standings = "\n".join(
        f"{i}. {o['label']} -> {o['votes']} votes ({round((o['votes'] / max(1, total_b)) * 100, 1)}%)"
        for i, o in enumerate(ranked, 1)
    )
    tone_label, tone_desc = AI_TONES.get(str(c.get("ai_tone") or "hype"), AI_TONES["hype"])
    sys_p = (
        "You are ELISHA AI Grand Verdict Announcer. A Telegram group vote just finished! "
        "Write a celebratory, insightful 2-3 sentence Telegram HTML verdict (ONLY <b>, <i>, emojis; max 280 chars) "
        "declaring the champion, noting if it was a landslide, photo-finish, or tie, and thanking voters."
    )
    usr_p = (
        f"Poll: {c.get('title') or c.get('caption')[:80]}\nTone: {tone_label} ({tone_desc})\n"
        f"Total Voters: {total_voters} | Total Votes: {total_b}\nFinal Standings:\n{standings}"
    )
    raw = _groq_chat_sync(sys_p, usr_p, temperature=0.78, max_tokens=220)
    if raw:
        return _sanitize_tg_html(raw)[:360]
    if not ranked or total_b == 0:
        return "🗳️ Voting has officially closed! No ballots were cast this round — ready for the next showdown."
    top = ranked[0]
    pct = round((top["votes"] / max(1, total_b)) * 100, 1)
    if len(ranked) > 1 and ranked[0]["votes"] == ranked[1]["votes"]:
        return (
            f"🤝 <b>DRAMATIC TIE!</b> Both <b>{html.escape(ranked[0]['label'])}</b> and "
            f"<b>{html.escape(ranked[1]['label'])}</b> locked horns at <b>{top['votes']} votes</b> each! What a thriller! 🔥"
        )
    return (
        f"👑 <b>{html.escape(top['label'])}</b> claims the crown with <b>{top['votes']} votes ({pct}%)</b> "
        f"out of {total_voters} voters! Thank you everyone for making your voice count! ✨"
    )


# ==============================================================================
# PILLOW HD ANIMATED VOTE-COMPLETE TROPHY & BAR-CHART GIF GENERATOR
# ==============================================================================
def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont
    candidates = (
        [
            "/system/fonts/Roboto-Bold.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/system/fonts/Roboto-Regular.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _strip_non_bmp_for_pil(s: str) -> str:
    # Pillow built-in TrueType fonts render ASCII/Latin cleanly; keep crisp readable label
    clean = "".join(ch for ch in str(s or "") if ord(ch) < 0x10000 and ch not in "\ufe0f\u200d")
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean or "Option"


def render_winner_reveal_gif_sync(
    *,
    title: str,
    ranked_options: List[Dict[str, Any]],
    total_voters: int,
    is_anonymous: bool,
) -> bytes:
    """Render a smooth 24-frame HD animated GIF (760x500) showing:
      - Luxury midnight-indigo & gold card aesthetic
      - Rising animated vote bars (cubic ease-out) with ticking percentages
      - Pulsing Winner Gold Highlight + Animated Falling Celebration Confetti!
    """
    from PIL import Image, ImageDraw

    W, H = 760, 500
    FRAMES = 24
    shown = ranked_options[:5]
    total_votes = max(1, sum(int(o["votes"]) for o in ranked_options))
    top_votes = int(shown[0]["votes"]) if shown else 0
    is_tie = len(shown) > 1 and top_votes > 0 and int(shown[1]["votes"]) == top_votes

    f_badge = _load_font(17, bold=True)
    f_title = _load_font(28, bold=True)
    f_sub = _load_font(17, bold=False)
    f_opt = _load_font(20, bold=True)
    f_pct = _load_font(19, bold=True)
    f_win = _load_font(22, bold=True)
    f_foot = _load_font(14, bold=False)

    # Pre-generate deterministic confetti particles for smooth physics
    rng = random.Random(42 + total_voters)
    confetti_colors = [
        (255, 215, 70), (255, 110, 150), (90, 225, 255),
        (120, 255, 165), (205, 145, 255), (255, 175, 75),
    ]
    particles = [
        {
            "x0": rng.randint(25, W - 25),
            "y0": rng.randint(-120, 90),
            "vx": rng.uniform(-2.2, 2.2),
            "vy": rng.uniform(7.0, 15.0),
            "sz": rng.randint(5, 10),
            "col": rng.choice(confetti_colors),
        }
        for _ in range(42)
    ]

    bar_palettes = [
        (250, 198, 52),   # Rank 1 Gold
        (92, 168, 255),   # Rank 2 Sky Blue
        (168, 128, 255),  # Rank 3 Violet
        (68, 214, 172),   # Rank 4 Mint
        (255, 134, 134),  # Rank 5 Coral
    ]

    safe_title = _strip_non_bmp_for_pil(title)[:42]
    mode_tag = "ANONYMOUS BALLOT" if is_anonymous else "PUBLIC BALLOT"
    win_label = (
        "TIE FOR 1ST PLACE!"
        if is_tie
        else (f"CHAMPION: {_strip_non_bmp_for_pil(shown[0]['label'])[:30]}" if shown and top_votes > 0 else "VOTING CLOSED")
    )

    frames: List[Image.Image] = []
    durations: List[int] = []

    for f_idx in range(FRAMES):
        # Ease-out progress from frame 0..14, celebration hold frames 15..23
        t = min(1.0, f_idx / 14.0)
        ease = 1.0 - (1.0 - t) ** 3
        pulse = 0.5 + 0.5 * math.sin((f_idx / 3.0) * math.pi)

        img = Image.new("RGB", (W, H), (14, 18, 36))
        draw = ImageDraw.Draw(img)

        # Subtle vertical midnight gradient bands
        for y in range(0, H, 8):
            ratio = y / H
            r = int(14 + 14 * ratio)
            g = int(18 + 12 * ratio)
            b = int(36 + 26 * ratio)
            draw.rectangle([0, y, W, y + 8], fill=(r, g, b))

        # Outer glowing gold border frame
        border_col = (240, 190, 62) if f_idx >= 14 else (88, 114, 196)
        draw.rounded_rectangle([14, 14, W - 14, H - 14], radius=22, outline=border_col, width=3)

        # Top pill badge
        draw.rounded_rectangle([36, 30, 315, 62], radius=14, fill=(38, 46, 86), outline=(120, 145, 230), width=1)
        draw.text((52, 37), "ELISHA AI VOTING RESULT", fill=(255, 220, 110), font=f_badge)

        draw.rounded_rectangle([W - 220, 30, W - 36, 62], radius=14, fill=(30, 42, 72))
        draw.text((W - 204, 37), mode_tag, fill=(165, 200, 255), font=f_badge)

        # Title + Total voters
        draw.text((38, 76), safe_title, fill=(248, 250, 255), font=f_title)
        cur_voters_disp = int(round(total_voters * ease))
        draw.text(
            (38, 112),
            f"Total Voters: {cur_voters_disp:,}   |   Final Verified Tally",
            fill=(165, 180, 215),
            font=f_sub,
        )

        # Animated Bars
        start_y = 152
        row_h = 50
        bar_x0 = 40
        bar_w_max = W - 80

        for idx, opt in enumerate(shown):
            y = start_y + idx * row_h
            votes = int(opt["votes"])
            pct = (votes / total_votes) * 100.0 if total_votes else 0.0
            cur_pct = pct * ease
            cur_votes = int(round(votes * ease))
            col = bar_palettes[idx % len(bar_palettes)]

            # Background track
            draw.rounded_rectangle([bar_x0, y + 22, bar_x0 + bar_w_max, y + 40], radius=9, fill=(30, 38, 68))

            # Animated filled bar
            fill_w = max(12 if votes > 0 else 0, int((bar_w_max * cur_pct) / 100.0))
            if fill_w > 0:
                c_draw = col
                if idx == 0 and f_idx >= 14:
                    boost = int(20 * pulse)
                    c_draw = (min(255, col[0] + boost), min(255, col[1] + boost), min(255, col[2] + boost))
                draw.rounded_rectangle([bar_x0, y + 22, bar_x0 + fill_w, y + 40], radius=9, fill=c_draw)

            rank_prefix = f"#{idx + 1} "
            lbl_txt = rank_prefix + _strip_non_bmp_for_pil(opt["label"])[:36]
            draw.text((bar_x0 + 2, y - 2), lbl_txt, fill=(255, 240, 185) if idx == 0 else (232, 238, 252), font=f_opt)

            stat_txt = f"{cur_votes} ({cur_pct:.1f}%)"
            bbox = draw.textbbox((0, 0), stat_txt, font=f_pct)
            tw = bbox[2] - bbox[0]
            draw.text((bar_x0 + bar_w_max - tw, y - 1), stat_txt, fill=col, font=f_pct)

        # Bottom Winner Banner (pops in smoothly after frame 11!)
        ban_y0, ban_y1 = 412, 460
        if f_idx >= 11:
            glow_w = 3 if f_idx % 2 == 0 else 2
            draw.rounded_rectangle(
                [38, ban_y0, W - 38, ban_y1],
                radius=14,
                fill=(48, 39, 18),
                outline=(255, 210, 75),
                width=glow_w,
            )
            wb = draw.textbbox((0, 0), win_label, font=f_win)
            wtw = wb[2] - wb[0]
            draw.text(((W - wtw) // 2, ban_y0 + 11), win_label, fill=(255, 224, 105), font=f_win)
        else:
            draw.rounded_rectangle([38, ban_y0, W - 38, ban_y1], radius=14, fill=(26, 33, 58), outline=(74, 92, 150), width=1)
            msg_c = "COUNTING BALLOTS..."
            cb = draw.textbbox((0, 0), msg_c, font=f_win)
            draw.text(((W - (cb[2] - cb[0])) // 2, ban_y0 + 11), msg_c, fill=(160, 195, 255), font=f_win)

        # Falling celebration confetti during reveal phase (frames 13..23)
        if f_idx >= 13:
            step = f_idx - 12
            for pt in particles:
                px = int(pt["x0"] + pt["vx"] * step * 2.2) % W
                py = int(pt["y0"] + pt["vy"] * step * 2.4)
                if 16 < py < H - 16:
                    sz = pt["sz"]
                    draw.rectangle([px, py, px + sz, py + max(3, sz // 2)], fill=pt["col"])

        draw.text((40, H - 30), "Powered by ELISHA AI Voting Studio Pro", fill=(115, 130, 170), font=f_foot)

        # Quantize cleanly to 128-color palette for fast crisp Telegram GIF
        frames.append(img.convert("P", palette=Image.ADAPTIVE, colors=128))
        durations.append(75 if f_idx < 14 else (140 if f_idx < FRAMES - 1 else 1600))

    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    return buf.getvalue()


# ==============================================================================
# LIVE POST RENDERER (PROGRESS BARS + ANONYMOUS / PUBLIC BADGES + KEYBOARDS)
# ==============================================================================
def _progress_bar(pct: float, width: int = 10) -> str:
    filled = int(round((max(0.0, min(100.0, pct)) / 100.0) * width))
    return ("▓" * filled) + ("░" * (width - filled))


def _fmt_time_left(closes_at: Optional[float]) -> str:
    if not closes_at:
        return ""
    rem = int(float(closes_at) - time.time())
    if rem <= 0:
        return "Closing now…"
    days, rem = divmod(rem, 86400)
    hrs, rem = divmod(rem, 3600)
    mins = max(1, (rem + 59) // 60)
    if days:
        return f"{days}d {hrs}h left"
    if hrs:
        return f"{hrs}h {mins}m left"
    return f"{mins}m left"


def _build_group_post_html(cid: int) -> Tuple[str, InlineKeyboardMarkup]:
    c = _get_campaign(cid)
    assert c is not None
    options = _get_options_with_counts(cid)
    total_ballots, total_voters = _get_vote_totals(cid)
    status = str(c.get("status") or "active")
    is_anon = bool(c.get("is_anonymous", 1))
    allow_multi = bool(c.get("allow_multi", 0))
    allow_change = bool(c.get("allow_change", 1))
    secret_mode = bool(c.get("hide_results_until_close", 0)) and status == "active"
    show_bars = bool(c.get("show_live_bars", 1))
    target = int(c.get("target") or 0)

    # Header caption (preserve existing HTML if written as HTML, else safe escape)
    raw_cap = str(c.get("caption") or "").strip()
    if not re.search(r"<(?:b|i|u|s|code|pre|a|blockquote|tg-emoji)\b", raw_cap, re.I):
        body_html = html.escape(raw_cap)
    else:
        body_html = raw_cap

    # Status / Mode badge strip
    mode_chip = "🕵️ Anonymous" if is_anon else "👁️ Public"
    choice_chip = "☑️ Multi-Choice" if allow_multi else "🔘 Single-Choice"
    lock_chip = "" if allow_change else " · 🔒 Locked"
    status_banner = {
        "active": "🟢 LIVE VOTING",
        "paused": "⏸️ VOTING PAUSED",
        "completed": "🏆 VOTING COMPLETED",
        "closed": "🏁 VOTING CLOSED",
    }.get(status, status.upper())

    lines = [body_html, ""]
    lines.append("━━━━━━━━━━━━━━━━━━━━")

    # Live results block (or Secret Ballot shield)
    if secret_mode:
        lines.append("🔒 <b>Secret Ballot Active</b> — Live counts hidden until voting closes!")
    elif show_bars and options:
        display_opts = (
            sorted(options, key=lambda x: (-int(x["votes"]), int(x["position"])))
            if status in ("completed", "closed")
            else options
        )
        for idx, o in enumerate(display_opts):
            v = int(o["votes"])
            pct = (v / max(1, total_ballots)) * 100.0 if total_ballots else 0.0
            bar = _progress_bar(pct, 10)
            prefix = OPTION_MEDALS[idx] if (status in ("completed", "closed") and idx < len(OPTION_MEDALS)) else OPTION_CIRCLES[idx % len(OPTION_CIRCLES)]
            lines.append(f"{prefix} <b>{html.escape(o['label'])}</b>")
            lines.append(f"<code>{bar}</code> <b>{pct:.1f}%</b> ({v})")

    # Public recent voter preview for Non-Anonymous active polls
    if not is_anon and not secret_mode and total_voters > 0:
        vmap = _get_voters_by_option(cid)
        all_v = [v for lst in vmap.values() for v in lst][:5]
        if all_v:
            names = ", ".join(
                (f"@{html.escape(v['username'])}" if v.get("username") else html.escape(v.get("full_name") or str(v["user_id"])))
                for v in all_v
            )
            extra = f" +{total_voters - len(all_v)} more" if total_voters > len(all_v) else ""
            lines.append(f"\n👥 <i>Recent voters: {names}{extra}</i>")

    # Footer meta strip
    target_txt = f" / {target}" if target > 0 else ""
    timer_txt = f"  |  ⏱️ {_fmt_time_left(c.get('closes_at'))}" if (status == "active" and c.get("closes_at")) else ""
    lines.append("")
    lines.append(f"<b>{status_banner}</b>  |  🗳️ <b>{total_voters}{target_txt}</b> voters{timer_txt}")
    lines.append(f"<i>{mode_chip} · {choice_chip}{lock_chip}</i>")

    if status in ("completed", "closed") and c.get("winner_summary"):
        lines.append("")
        lines.append(f"<blockquote>🤖 <b>AI Verdict:</b> {c['winner_summary']}</blockquote>")

    full_text = "\n".join(lines)
    # Photo captions max 1024 chars; text messages max 4096 chars
    max_len = 1015 if c.get("image_file_id") else 4000
    if len(full_text) > max_len:
        # Compact fallback without bars if caption is huge
        compact = [
            body_html[:450],
            "━━━━━━━━━━━━━━━━━━━━",
            f"<b>{status_banner}</b>  |  🗳️ <b>{total_voters}{target_txt}</b> voters{timer_txt}",
            f"<i>{mode_chip} · {choice_chip}{lock_chip}</i>",
        ]
        full_text = "\n".join(compact)[:max_len]

    # Inline keyboard
    kb_rows: List[List[InlineKeyboardButton]] = []
    if status == "active":
        for o in options:
            v = int(o["votes"])
            if secret_mode:
                btn_lbl = f"{o['label']}"
            else:
                pct = int(round((v / max(1, total_ballots)) * 100)) if total_ballots else 0
                btn_lbl = f"{o['label']}  ·  {v} ({pct}%)"
            kb_rows.append([
                InlineKeyboardButton(btn_lbl[:64], callback_data=f"{PREFIX}vote:{cid}:{o['id']}")
            ])

        util_row: List[InlineKeyboardButton] = []
        if not is_anon and not secret_mode:
            util_row.append(InlineKeyboardButton(f"👥 Who Voted? ({total_voters})", callback_data=f"{PREFIX}who:{cid}"))
        util_row.append(InlineKeyboardButton("📊 My Vote", callback_data=f"{PREFIX}myvote:{cid}"))
        kb_rows.append(util_row)
    else:
        end_row: List[InlineKeyboardButton] = []
        if not is_anon:
            end_row.append(InlineKeyboardButton(f"👥 View All Voters ({total_voters})", callback_data=f"{PREFIX}who:{cid}"))
        end_row.append(InlineKeyboardButton("🏆 Final Breakdown", callback_data=f"{PREFIX}breakdown:{cid}"))
        kb_rows.append(end_row)

    return full_text, InlineKeyboardMarkup(kb_rows)


async def _refresh_group_post_now(bot, cid: int) -> bool:
    c = _get_campaign(cid)
    if not c or not c.get("message_id"):
        return False
    text, kb = _build_group_post_html(cid)
    try:
        if c.get("image_file_id"):
            await bot.edit_message_caption(
                chat_id=int(c["chat_id"]),
                message_id=int(c["message_id"]),
                caption=text[:1024],
                parse_mode="HTML",
                reply_markup=kb,
            )
        else:
            await bot.edit_message_text(
                chat_id=int(c["chat_id"]),
                message_id=int(c["message_id"]),
                text=text[:4096],
                parse_mode="HTML",
                reply_markup=kb,
            )
        return True
    except BadRequest as exc:
        if "not modified" in str(exc).lower():
            return True
        logger.debug("voting refresh BadRequest cid=%s: %s", cid, exc)
        return False
    except RetryAfter as ra:
        await asyncio.sleep(min(8.0, float(getattr(ra, "retry_after", 2.0) or 2.0) + 0.3))
        return False
    except Exception as exc:
        logger.debug("voting refresh error cid=%s: %s", cid, exc)
        return False


async def _debounced_refresh_group_post(bot, cid: int) -> None:
    """Coalesce rapid concurrent votes into smooth 1.4s-paced edits (zero FloodWait!)."""
    lock = _REFRESH_LOCKS.setdefault(cid, asyncio.Lock())
    if lock.locked():
        _REFRESH_PENDING[cid] = True
        return
    async with lock:
        while True:
            _REFRESH_PENDING[cid] = False
            elapsed = time.monotonic() - _LAST_REFRESH_TS.get(cid, 0.0)
            if elapsed < 1.4:
                await asyncio.sleep(1.4 - elapsed)
            await _refresh_group_post_now(bot, cid)
            _LAST_REFRESH_TS[cid] = time.monotonic()
            if not _REFRESH_PENDING.get(cid):
                break


# ==============================================================================
# DRAMATIC VOTE-COMPLETE ANIMATION SEQUENCE + AI WINNER VERDICT + OWNER REPORT
# ==============================================================================
async def trigger_vote_completion_reveal(
    bot,
    cid: int,
    *,
    reason: str = "completed",
    force_replay: bool = False,
) -> Dict[str, Any]:
    """Close campaign, play live dramatic suspense reveal + Pillow HD Animated GIF +
    AI Grand Winner Verdict, seal original poll post, and notify Owner in DM!"""
    if cid in _COMPLETION_IN_PROGRESS:
        return {"ok": False, "msg": "Reveal animation already running!"}

    c = _get_campaign(cid)
    if not c:
        return {"ok": False, "msg": "Campaign not found."}

    if not force_replay and int(c.get("completion_triggered") or 0):
        return {"ok": False, "msg": "Completion reveal already triggered."}

    _COMPLETION_IN_PROGRESS.add(cid)
    try:
        chat_id = int(c["chat_id"])
        thread_id = c.get("message_thread_id")
        is_anon = bool(c.get("is_anonymous", 1))
        play_anim = bool(c.get("reveal_anim", 1)) or force_replay
        options = _get_options_with_counts(cid)
        ranked = sorted(options, key=lambda x: (-int(x["votes"]), int(x["position"])))
        total_ballots, total_voters = _get_vote_totals(cid)

        # 1. Lock campaign immediately so no stray votes sneak in during animation
        if not force_replay:
            _update_campaign(
                cid,
                status="completed",
                completion_triggered=1,
                closed_at=datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            )

        # 2. Launch AI Winner Verdict + Pillow Animated GIF rendering concurrently!
        title_for_gif = str(c.get("title") or re.sub(r"<[^>]+>", "", str(c.get("caption") or ""))[:48] or f"Vote #{cid}")
        ai_task = asyncio.to_thread(ai_generate_winner_verdict_sync, c, ranked, total_voters)
        gif_task = (
            asyncio.to_thread(
                render_winner_reveal_gif_sync,
                title=title_for_gif,
                ranked_options=ranked,
                total_voters=total_voters,
                is_anonymous=is_anon,
            )
            if play_anim
            else None
        )

        # 3. Live Suspense Countdown Animation in Group while AI + GIF render in background!
        suspense_msg = None
        if play_anim:
            send_kw: Dict[str, Any] = {"chat_id": chat_id, "parse_mode": "HTML"}
            if thread_id:
                send_kw["message_thread_id"] = int(thread_id)
            if c.get("message_id"):
                send_kw["reply_to_message_id"] = int(c["message_id"])

            frames_txt = [
                f"🥁 <b>VOTING CLOSED!</b>\n<code>▓▓░░░░░░░░ 20%</code>\n<i>Sealing the ballot box &amp; verifying {total_voters} voters...</i>",
                f"📊 <b>COUNTING BALLOTS...</b>\n<code>▓▓▓▓▓▓░░░░ 65%</code>\n<i>Calculating exact margins &amp; AI insights...</i>",
                "✨ <b>UNLOCKING THE CHAMPION...</b>\n<code>▓▓▓▓▓▓▓▓▓▓ 100%</code>\n<i>3… 2… 1… 🏆</i>",
            ]
            with contextlib.suppress(Exception):
                suspense_msg = await bot.send_message(text=frames_txt[0], **send_kw)
            if suspense_msg:
                for frm in frames_txt[1:]:
                    await asyncio.sleep(1.1)
                    with contextlib.suppress(Exception):
                        await bot.edit_message_text(
                            chat_id=chat_id,
                            message_id=suspense_msg.message_id,
                            text=frm,
                            parse_mode="HTML",
                        )
                await asyncio.sleep(0.9)

        verdict_html = await ai_task
        gif_bytes = await gif_task if gif_task else None

        _update_campaign(cid, winner_summary=verdict_html, ai_commentary=verdict_html)

        # 4. Build Grand Winner Caption (with expandable podium + Public Voter Highlights if non-anonymous)
        podium_lines = []
        for idx, o in enumerate(ranked):
            v = int(o["votes"])
            pct = (v / max(1, total_ballots)) * 100.0 if total_ballots else 0.0
            m_icon = OPTION_MEDALS[idx] if idx < len(OPTION_MEDALS) else f"{idx + 1}."
            podium_lines.append(f"{m_icon} <b>{html.escape(o['label'])}</b> — <code>{v}</code> ({pct:.1f}%)")

        if not is_anon and total_voters > 0:
            vmap = _get_voters_by_option(cid)
            podium_lines.append("")
            podium_lines.append("<b>👁️ Public Voter Highlights:</b>")
            for o in ranked[:3]:
                vlst = vmap.get(int(o["id"]), [])
                if vlst:
                    tags = ", ".join(
                        (f"@{html.escape(v['username'])}" if v.get("username") else html.escape(v.get("full_name") or str(v["user_id"])))
                        for v in vlst[:6]
                    )
                    more = f" +{len(vlst) - 6}" if len(vlst) > 6 else ""
                    podium_lines.append(f"• {html.escape(o['label'][:20])}: {tags}{more}")

        trigger_lbl = {
            "target_reached": "🎯 Target Votes Reached!",
            "timer_expired": "⏱️ Timer Completed!",
            "manual": "👑 Closed by Admin",
            "replay": "🎬 Reveal Replay",
        }.get(reason, "🏁 Voting Finished")

        winner_caption = (
            f"🏆 <b>OFFICIAL VOTING RESULTS — {html.escape(title_for_gif)}</b>\n"
            f"<i>{trigger_lbl}  |  {'🕵️ Anonymous' if is_anon else '👁️ Public'}  |  🗳️ {total_voters} Voters</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"🤖 {verdict_html}\n\n"
            f"<blockquote expandable>{chr(10).join(podium_lines)}</blockquote>"
        )

        # Delete suspense placeholder right before dropping the Animated Trophy GIF!
        if suspense_msg:
            with contextlib.suppress(Exception):
                await bot.delete_message(chat_id=chat_id, message_id=suspense_msg.message_id)

        reveal_kb_row = []
        if not is_anon:
            reveal_kb_row.append(InlineKeyboardButton(f"👥 Full Voter List ({total_voters})", callback_data=f"{PREFIX}who:{cid}"))
        reveal_kb_row.append(InlineKeyboardButton("📊 Detailed Breakdown", callback_data=f"{PREFIX}breakdown:{cid}"))
        reveal_kb = InlineKeyboardMarkup([reveal_kb_row])
        with contextlib.suppress(Exception):
            from app.services.easy_buttons_pro import merge_easy_buttons
            reveal_kb = merge_easy_buttons("voting_winner_reveal", chat_id=int(chat_id), base_markup=reveal_kb, is_group=True) or reveal_kb

        send_final_kw: Dict[str, Any] = {
            "chat_id": chat_id,
            "parse_mode": "HTML",
            "reply_markup": reveal_kb,
        }
        if thread_id:
            send_final_kw["message_thread_id"] = int(thread_id)
        if c.get("message_id"):
            send_final_kw["reply_to_message_id"] = int(c["message_id"])

        if gif_bytes:
            _rev_sent = await bot.send_animation(
                animation=InputFile(io.BytesIO(gif_bytes), filename=f"elisha_vote_result_{cid}.gif"),
                caption=winner_caption[:1024],
                **send_final_kw,
            )
        else:
            _rev_sent = await bot.send_message(text=winner_caption[:4096], **send_final_kw)
        with contextlib.suppress(Exception):
            from app.services.easy_buttons_pro import capture_live_group_card
            capture_live_group_card("voting_winner_reveal", chat_id=int(chat_id), text=winner_caption, sent_message=_rev_sent, reply_markup=reveal_kb)

        # 5. Update & freeze original voting post
        await _refresh_group_post_now(bot, cid)

        # 6. Notify Owner in DM with 1-tap CSV export!
        if not force_replay:
            owner_note = (
                f"🏁 <b>VOTING COMPLETED — #{cid}</b>\n"
                f"📌 <b>{html.escape(title_for_gif)}</b>\n"
                f"⚡ <b>Reason:</b> {trigger_lbl}  |  🗳️ <b>{total_voters}</b> voters\n\n"
                f"🤖 {verdict_html}"
            )
            owner_kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("📥 Export CSV Report", callback_data=f"{PREFIX}csv:{cid}"),
                    InlineKeyboardButton("🎛️ Manage Poll", callback_data=f"{PREFIX}mgr:{cid}"),
                ]
            ])
            for oid in _get_owner_ids():
                with contextlib.suppress(Exception):
                    await bot.send_message(chat_id=oid, text=owner_note, parse_mode="HTML", reply_markup=owner_kb)

        return {"ok": True, "msg": "🏆 Reveal animation & AI winner verdict posted!"}
    finally:
        _COMPLETION_IN_PROGRESS.discard(cid)


# ==============================================================================
# ADVANCED CSV AUDIT REPORT (PRIVACY-AWARE FOR ANONYMOUS vs PUBLIC)
# ==============================================================================
def build_voting_csv_sync(cid: int) -> Tuple[bytes, str, int]:
    c = _get_campaign(cid)
    if not c:
        return b"", "empty.csv", 0
    is_anon = bool(c.get("is_anonymous", 1))
    options = _get_options_with_counts(cid)
    ranked = sorted(options, key=lambda x: (-int(x["votes"]), int(x["position"])))
    total_ballots, total_voters = _get_vote_totals(cid)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["=== ELISHA AI VOTING STUDIO PRO — AUDIT REPORT ==="])
    w.writerow(["Campaign ID", cid, "Title", c.get("title") or "", "Mode", "ANONYMOUS" if is_anon else "PUBLIC"])
    w.writerow(["Status", c.get("status"), "Total Voters", total_voters, "Total Ballots", total_ballots])
    w.writerow(["AI Verdict", re.sub(r"<[^>]+>", "", str(c.get("winner_summary") or ""))])
    w.writerow([])
    w.writerow(["=== SECTION 1: OPTION STANDINGS ==="])
    w.writerow(["Rank", "Option ID", "Option Label", "Votes", "Share %"])
    for idx, o in enumerate(ranked, 1):
        pct = round((int(o["votes"]) / max(1, total_ballots)) * 100.0, 2) if total_ballots else 0.0
        w.writerow([idx, o["id"], o["label"], o["votes"], f"{pct}%"])

    with _connect() as con:
        rows = con.execute(
            """
            SELECT v.user_id, v.username, v.full_name, o.label AS opt_label, v.voted_at_ist
            FROM campaign_votes_multi v
            JOIN campaign_options o ON o.id = v.option_id
            WHERE v.campaign_id = ?
            ORDER BY v.updated_at ASC
            """,
            (int(cid),),
        ).fetchall()

    w.writerow([])
    if is_anon:
        w.writerow(["=== SECTION 2: OWNER PRIVATE VOTER LEDGER (ANONYMOUS IN GROUP) ==="])
    else:
        w.writerow(["=== SECTION 2: PUBLIC VOTER LEDGER ==="])
    w.writerow(["User ID", "Username", "Full Name", "Option Chosen", "Voted At (IST)"])
    for r in rows:
        w.writerow([
            r["user_id"],
            f"@{r['username']}" if r["username"] else "",
            r["full_name"],
            r["opt_label"],
            r["voted_at_ist"],
        ])

    fname = f"elisha_voting_report_{cid}_{datetime.now(IST).strftime('%Y%m%d')}.csv"
    return buf.getvalue().encode("utf-8-sig"), fname, len(rows)


# ==============================================================================
# OWNER DM STUDIO UI (DRAFT BUILDER + MANAGE PANEL + CAMPAIGNS LIST)
# ==============================================================================
def _new_draft(owner_id: int) -> Dict[str, Any]:
    return {
        "step": "idle",
        "owner_id": int(owner_id),
        "title": "",
        "caption": "",
        "image_file_id": None,
        "options": [],
        "chat_id": None,
        "group_title": "",
        "thread_id": None,
        "is_anonymous": True,
        "allow_multi": False,
        "allow_change": True,
        "hide_results_until_close": False,
        "show_live_bars": True,
        "auto_pin": False,
        "ai_tone": "hype",
        "target": 0,
        "timer_minutes": 0,
        "reveal_anim": True,
        "owner_dm_live_alerts": True,
    }


def _get_draft(context: ContextTypes.DEFAULT_TYPE, owner_id: int) -> Dict[str, Any]:
    d = context.user_data.get(WIZARD_KEY)
    if not isinstance(d, dict):
        d = _new_draft(owner_id)
        context.user_data[WIZARD_KEY] = d
    return d


def _build_home_ui() -> Tuple[str, InlineKeyboardMarkup]:
    with _connect() as con:
        tot = con.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0]
        act = con.execute("SELECT COUNT(*) FROM campaigns WHERE status='active'").fetchone()[0]
        comp = con.execute("SELECT COUNT(*) FROM campaigns WHERE status IN ('completed', 'closed')").fetchone()[0]
        votes = con.execute("SELECT COUNT(*) FROM campaign_votes_multi").fetchone()[0]

    txt = (
        "🗳️ <b>ELISHA AI VOTING STUDIO PRO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Anonymous &amp; Public Elections · Groq AI Architect · Live Progress Bars · Animated Trophy GIF Reveal</i>\n\n"
        f"• <b>Active Polls:</b> <code>{act}</code>  |  <b>Completed:</b> <code>{comp}</code>  |  <b>Total:</b> <code>{tot}</code>\n"
        f"• <b>All-Time Votes Recorded:</b> <code>{votes:,}</code>\n\n"
        "Select an option below:"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🤖 AI Quick-Create Poll (1-Line Topic!)", callback_data=f"{PREFIX}new_ai")],
        [InlineKeyboardButton("✨ Custom Poll Studio (Full Control)", callback_data=f"{PREFIX}new_custom")],
        [InlineKeyboardButton(f"📋 Manage Campaigns ({tot})", callback_data=f"{PREFIX}list:0")],
    ])
    return txt, kb


def _build_draft_studio_ui(d: Dict[str, Any], flash: str = "") -> Tuple[str, InlineKeyboardMarkup]:
    tone_lbl = AI_TONES.get(d.get("ai_tone", "hype"), AI_TONES["hype"])[0]
    mode_lbl = "🕵️ Anonymous" if d["is_anonymous"] else "👁️ Public (Voters Visible)"
    choice_lbl = "☑️ Multi-Choice" if d["allow_multi"] else "🔘 Single-Choice"
    chg_lbl = "🔄 Allowed" if d["allow_change"] else "🔒 Locked"
    sec_lbl = "🔒 Hidden till End" if d["hide_results_until_close"] else "📊 Live Visible"
    dest_lbl = (
        f"{html.escape(d.get('group_title') or str(d['chat_id']))}"
        + (f" (Topic #{d['thread_id']})" if d.get("thread_id") else "")
        if d.get("chat_id")
        else "<i>Not selected</i>"
    )
    timer_m = int(d.get("timer_minutes") or 0)
    timer_lbl = next((lbl for lbl, m in TIMER_PRESETS if m == timer_m), f"{timer_m}m")
    tgt_lbl = f"{d['target']} voters" if int(d.get("target") or 0) > 0 else "Unlimited"

    opts_preview = (
        "\n".join(f"  {i}. {html.escape(o)}" for i, o in enumerate(d["options"], 1))
        if d["options"]
        else "  <i>None yet (need 2–10 options)</i>"
    )
    cap_preview = (
        (d["caption"][:240] + ("…" if len(d["caption"]) > 240 else ""))
        if d.get("caption")
        else "<i>Not set yet</i>"
    )
    if d.get("caption") and not re.search(r"<(?:b|i|blockquote)\b", d["caption"], re.I):
        cap_preview = html.escape(cap_preview)

    ready = bool(d.get("caption") and len(d.get("options") or []) >= 2 and d.get("chat_id"))

    txt = (
        "🎛️ <b>POLL DRAFT STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Title:</b> {html.escape(d['title']) if d.get('title') else '<i>Auto from caption</i>'}\n"
        f"• <b>Target Chat:</b> {dest_lbl}\n"
        f"• <b>Banner Photo:</b> {'🖼️ Attached' if d.get('image_file_id') else '⚪ None'}\n"
        f"• <b>Privacy:</b> {mode_lbl}\n"
        f"• <b>Ballot:</b> {choice_lbl}  |  <b>Change Vote:</b> {chg_lbl}\n"
        f"• <b>Results Visibility:</b> {sec_lbl}\n"
        f"• <b>Auto-Complete:</b> Target <code>{tgt_lbl}</code>  |  Timer <code>{timer_lbl}</code>\n"
        f"• <b>Reveal Animation:</b> {'🎬 Animated GIF + AI Verdict' if d['reveal_anim'] else '⚪ Plain'}  |  <b>Pin:</b> {'📌 ON' if d['auto_pin'] else '⚪ OFF'}\n"
        f"• <b>AI Tone:</b> {tone_lbl}\n\n"
        f"<b>Caption Preview:</b>\n<blockquote>{cap_preview}</blockquote>\n\n"
        f"<b>Options ({len(d['options'])}):</b>\n{opts_preview}"
    )
    if flash:
        txt += f"\n\n{flash}"

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🤖 AI Build From Topic", callback_data=f"{PREFIX}d_ask:ai_topic"),
            InlineKeyboardButton("✨ AI Polish Caption", callback_data=f"{PREFIX}d_ai_polish"),
        ],
        [
            InlineKeyboardButton("✍️ Set Caption", callback_data=f"{PREFIX}d_ask:caption"),
            InlineKeyboardButton("📋 Set Options (2–10)", callback_data=f"{PREFIX}d_ask:options"),
        ],
        [
            InlineKeyboardButton("🏘 Pick Group / Topic", callback_data=f"{PREFIX}d_pickgrp"),
            InlineKeyboardButton("🖼️ Photo" + (" ✓" if d.get("image_file_id") else ""), callback_data=f"{PREFIX}d_ask:photo"),
        ],
        [
            InlineKeyboardButton("🕵️ Mode: Anon" if d["is_anonymous"] else "👁️ Mode: Public", callback_data=f"{PREFIX}d_tog:is_anonymous"),
            InlineKeyboardButton("☑️ Multi" if d["allow_multi"] else "🔘 Single", callback_data=f"{PREFIX}d_tog:allow_multi"),
        ],
        [
            InlineKeyboardButton("🔄 Change: ON" if d["allow_change"] else "🔒 Vote Locked", callback_data=f"{PREFIX}d_tog:allow_change"),
            InlineKeyboardButton("🔒 Secret: ON" if d["hide_results_until_close"] else "📊 Live Bars: ON", callback_data=f"{PREFIX}d_tog:hide_results_until_close"),
        ],
        [
            InlineKeyboardButton(f"🎯 Target: {tgt_lbl}", callback_data=f"{PREFIX}d_cyc:target"),
            InlineKeyboardButton(f"⏱️ Timer: {timer_lbl}", callback_data=f"{PREFIX}d_cyc:timer"),
        ],
        [
            InlineKeyboardButton(f"🎨 Tone: {d['ai_tone'].title()}", callback_data=f"{PREFIX}d_cyc:tone"),
            InlineKeyboardButton("🎬 Reveal GIF: ON" if d["reveal_anim"] else "🎬 Reveal GIF: OFF", callback_data=f"{PREFIX}d_tog:reveal_anim"),
        ],
        [
            InlineKeyboardButton("📌 Auto-Pin: ON" if d["auto_pin"] else "📌 Auto-Pin: OFF", callback_data=f"{PREFIX}d_tog:auto_pin"),
            InlineKeyboardButton("🔔 Owner DM Feed: ON" if d.get("owner_dm_live_alerts", True) else "🔕 Owner DM Feed: OFF", callback_data=f"{PREFIX}d_tog:owner_dm_live_alerts"),
        ],
        [
            InlineKeyboardButton("🚀 PUBLISH POLL" if ready else "⚠️ Set Caption+Opts+Group", callback_data=f"{PREFIX}d_publish"),
        ],
        [InlineKeyboardButton("⬅️ Back to Voting Home", callback_data=f"{PREFIX}home")],
    ])
    return txt, kb


def _build_manage_ui(cid: int, flash: str = "") -> Tuple[str, InlineKeyboardMarkup]:
    c = _get_campaign(cid)
    if not c:
        return "⚠️ Campaign not found.", InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Home", callback_data=f"{PREFIX}home")]])
    options = _get_options_with_counts(cid)
    total_b, total_v = _get_vote_totals(cid)
    status = str(c.get("status") or "draft")
    is_anon = bool(c.get("is_anonymous", 1))
    title = str(c.get("title") or re.sub(r"<[^>]+>", "", str(c.get("caption") or ""))[:48] or f"Campaign #{cid}")

    lines = [
        f"🎛️ <b>MANAGE VOTING #{cid}</b>",
        f"📌 <b>{html.escape(title)}</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Status:</b> <code>{status.upper()}</code>  |  <b>Mode:</b> {'🕵️ Anonymous' if is_anon else '👁️ Public'}",
        f"• <b>Chat:</b> <code>{c['chat_id']}</code>" + (f" (Topic #{c['message_thread_id']})" if c.get("message_thread_id") else ""),
        f"• <b>Turnout:</b> <b>{total_v}</b> voters (<code>{total_b}</code> ballots)" + (f" / Target {c['target']}" if c.get("target") else ""),
    ]
    if status == "active" and c.get("closes_at"):
        lines.append(f"• <b>Auto-Close:</b> <code>{_fmt_time_left(c['closes_at'])}</code>")
    lines.append("")
    for idx, o in enumerate(sorted(options, key=lambda x: (-int(x["votes"]), int(x["position"])))):
        pct = (int(o["votes"]) / max(1, total_b)) * 100.0 if total_b else 0.0
        lines.append(f"{OPTION_MEDALS[idx] if idx < len(OPTION_MEDALS) else '•'} {html.escape(o['label'])}: <b>{o['votes']}</b> ({pct:.1f}%)")
    if flash:
        lines += ["", flash]

    rows: List[List[InlineKeyboardButton]] = []
    if status == "active":
        rows.append([
            InlineKeyboardButton("🏁 End & Play Reveal Animation", callback_data=f"{PREFIX}finish:{cid}"),
        ])
        rows.append([
            InlineKeyboardButton("🎙️ AI Live Commentary", callback_data=f"{PREFIX}ai_pulse:{cid}"),
            InlineKeyboardButton("⏸️ Pause", callback_data=f"{PREFIX}pause:{cid}"),
        ])
    elif status == "paused":
        rows.append([
            InlineKeyboardButton("▶️ Resume Voting", callback_data=f"{PREFIX}resume:{cid}"),
            InlineKeyboardButton("🏁 End & Reveal GIF", callback_data=f"{PREFIX}finish:{cid}"),
        ])
    else:
        rows.append([
            InlineKeyboardButton("🎬 Replay Winner Reveal GIF", callback_data=f"{PREFIX}replay:{cid}"),
        ])

    dm_feed_on = bool(c.get("owner_dm_live_alerts", 1))
    rows.append([
        InlineKeyboardButton("👥 Inspect Voters (Owner)", callback_data=f"{PREFIX}who_dm:{cid}"),
        InlineKeyboardButton("📥 Export CSV Audit", callback_data=f"{PREFIX}csv:{cid}"),
    ])
    rows.append([
        InlineKeyboardButton("🔔 Live DM Feed: ON" if dm_feed_on else "🔕 Live DM Feed: OFF", callback_data=f"{PREFIX}tog_dm:{cid}"),
    ])
    rows.append([
        InlineKeyboardButton("🔄 Refresh Post", callback_data=f"{PREFIX}refresh:{cid}"),
        InlineKeyboardButton("🗑 Delete Post", callback_data=f"{PREFIX}delete:{cid}"),
    ])
    rows.append([
        InlineKeyboardButton("📋 All Campaigns", callback_data=f"{PREFIX}list:0"),
        InlineKeyboardButton("🏠 Home", callback_data=f"{PREFIX}home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_campaign_list_ui(page: int = 0) -> Tuple[str, InlineKeyboardMarkup]:
    with _connect() as con:
        rows = con.execute("SELECT id, title, caption, status, is_anonymous FROM campaigns ORDER BY id DESC").fetchall()
    per = 8
    total_pages = max(1, (len(rows) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    chunk = rows[page * per : (page + 1) * per]

    kb: List[List[InlineKeyboardButton]] = []
    for r in chunk:
        st_ico = {"active": "🟢", "paused": "⏸️", "completed": "🏆", "closed": "🏁", "deleted": "🗑"}.get(r["status"], "⚪")
        m_ico = "🕵️" if r["is_anonymous"] else "👁️"
        ttl = str(r["title"] or re.sub(r"<[^>]+>", "", str(r["caption"] or ""))).strip()[:28] or f"Poll #{r['id']}"
        kb.append([InlineKeyboardButton(f"{st_ico}{m_ico} #{r['id']} · {ttl}", callback_data=f"{PREFIX}mgr:{r['id']}")])

    nav: List[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"{PREFIX}list:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"{PREFIX}list:{page + 1}"))
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("🏠 Back to Home", callback_data=f"{PREFIX}home")])

    txt = f"📋 <b>YOUR VOTING CAMPAIGNS</b> (Page {page + 1}/{total_pages})\nTap any campaign to manage, inspect, or export CSV:"
    return txt, InlineKeyboardMarkup(kb)


# ==============================================================================
# COMMAND, WIZARD TEXT/PHOTO INPUT & CALLBACK HANDLERS
# ==============================================================================
async def voting_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private(update):
        return
    init_voting_db()
    txt, kb = _build_home_ui()
    await update.effective_message.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def voting_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private(update):
        return
    d = context.user_data.get(WIZARD_KEY)
    if not isinstance(d, dict) or d.get("step", "idle") == "idle":
        return

    msg = update.effective_message
    step = str(d.get("step"))
    text = (msg.text or msg.caption or "").strip()

    if text.lower() in ("/cancel", "cancel"):
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d, "↩️ Input cancelled.")
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "ai_topic":
        if not text:
            await msg.reply_text("Please send a short topic or idea for the poll (or send `cancel`).")
            raise ApplicationHandlerStop
        wait_m = await msg.reply_text("🤖 <b>ELISHA AI Architect is crafting your smart caption &amp; options...</b>", parse_mode="HTML")
        built = await asyncio.to_thread(ai_generate_full_poll_sync, text, d.get("ai_tone", "hype"))
        d["title"] = built["title"]
        d["caption"] = built["caption"]
        d["options"] = built["options"]
        d["step"] = "idle"
        with contextlib.suppress(Exception):
            await wait_m.delete()
        note = "🤖 <b>AI Poll generated!</b> Pick a target group and tap <b>🚀 PUBLISH POLL</b> (or tweak anything below)." if built["ai_powered"] else "⚡ <b>Draft generated!</b> (AI keys cooling — feel free to edit)."
        txt, kb = _build_draft_studio_ui(d, note)
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "caption":
        if not text:
            await msg.reply_text("Please send caption text (or `cancel`).")
            raise ApplicationHandlerStop
        # Preserve Telegram formatting / Premium custom emojis via msg.text_html when available!
        cap_html = getattr(msg, "text_html", None) or getattr(msg, "caption_html", None) or html.escape(text)
        d["caption"] = cap_html
        if not d.get("title"):
            d["title"] = text.splitlines()[0][:55]
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d, "✅ <b>Caption saved!</b>")
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "options":
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) == 1 and "|" in lines[0]:
            lines = [p.strip() for p in lines[0].split("|") if p.strip()]
        if len(lines) < 2 or len(lines) > 10:
            await msg.reply_text("⚠️ Send between <b>2 and 10 options</b> (one per line, or separated by `|`).", parse_mode="HTML")
            raise ApplicationHandlerStop
        d["options"] = [x[:48] for x in lines]
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d, f"✅ <b>Saved {len(d['options'])} options!</b>")
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "photo":
        if msg.photo:
            d["image_file_id"] = msg.photo[-1].file_id
            d["step"] = "idle"
            txt, kb = _build_draft_studio_ui(d, "🖼️ <b>Banner photo attached!</b>")
            await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
            raise ApplicationHandlerStop
        if text.lower() in ("none", "clear", "remove", "skip"):
            d["image_file_id"] = None
            d["step"] = "idle"
            txt, kb = _build_draft_studio_ui(d, "⚪ <b>Banner photo removed.</b>")
            await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
            raise ApplicationHandlerStop
        await msg.reply_text("Send a photo, or type `remove` to clear banner photo.")
        raise ApplicationHandlerStop

    if step == "manual_dest":
        parts = text.replace("/", " ").split()
        try:
            gid = int(parts[0])
            tid = int(parts[1]) if len(parts) > 1 else None
        except Exception:
            await msg.reply_text("⚠️ Send `-100xxxxxxxxxx` or `-100xxxxxxxxxx 19` (chat_id + optional topic_id).", parse_mode="HTML")
            raise ApplicationHandlerStop
        d["chat_id"] = gid
        d["thread_id"] = tid
        d["group_title"] = f"Chat {gid}"
        with contextlib.suppress(Exception):
            ch = await context.bot.get_chat(gid)
            if getattr(ch, "title", None):
                d["group_title"] = str(ch.title)
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d, f"✅ <b>Target set:</b> {html.escape(d['group_title'])}")
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop

    if step == "topic_only":
        if text.lower() in ("0", "none", "general", "skip"):
            d["thread_id"] = None
        elif text.isdigit():
            d["thread_id"] = int(text)
        else:
            await msg.reply_text("⚠️ Send a numeric Topic ID (e.g. `19`) or `0` for General.", parse_mode="HTML")
            raise ApplicationHandlerStop
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d, f"✅ <b>Topic updated!</b>")
        await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)
        raise ApplicationHandlerStop


async def _publish_draft_to_group(bot, d: Dict[str, Any]) -> Tuple[bool, str, Optional[int]]:
    if not d.get("caption") or len(d.get("options") or []) < 2 or not d.get("chat_id"):
        return False, "Set Caption, at least 2 Options, and Target Group first!", None

    chat_id = int(d["chat_id"])
    thread_id = int(d["thread_id"]) if d.get("thread_id") else None
    timer_m = int(d.get("timer_minutes") or 0)
    closes_at = (time.time() + timer_m * 60.0) if timer_m > 0 else None
    title = str(d.get("title") or re.sub(r"<[^>]+>", "", str(d["caption"]))[:55]).strip()

    with _connect() as con:
        cur = con.execute(
            """
            INSERT INTO campaigns (
                owner_id, chat_id, message_thread_id, caption, image_file_id, target, status,
                title, is_anonymous, allow_multi, allow_change, hide_results_until_close,
                show_live_bars, auto_pin, ai_tone, timer_minutes, closes_at, reveal_anim, group_title, owner_dm_live_alerts
            ) VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(d["owner_id"]), chat_id, thread_id, str(d["caption"]), d.get("image_file_id"),
                int(d.get("target") or 0), title,
                1 if d["is_anonymous"] else 0,
                1 if d["allow_multi"] else 0,
                1 if d["allow_change"] else 0,
                1 if d["hide_results_until_close"] else 0,
                1 if d["show_live_bars"] else 0,
                1 if d["auto_pin"] else 0,
                str(d.get("ai_tone") or "hype"),
                timer_m, closes_at,
                1 if d["reveal_anim"] else 0,
                str(d.get("group_title") or ""),
                1 if d.get("owner_dm_live_alerts", True) else 0,
            ),
        )
        cid = int(cur.lastrowid)
        for pos, lbl in enumerate(d["options"], 1):
            con.execute(
                "INSERT INTO campaign_options (campaign_id, label, style, position) VALUES (?, ?, 'primary', ?)",
                (cid, str(lbl), pos),
            )
        con.commit()

    post_html, kb = _build_group_post_html(cid)
    with contextlib.suppress(Exception):
        from app.services.easy_buttons_pro import merge_easy_buttons
        kb = merge_easy_buttons("voting_live_poll", chat_id=int(chat_id), base_markup=kb, is_group=True) or kb
    send_kw: Dict[str, Any] = {"chat_id": chat_id, "parse_mode": "HTML", "reply_markup": kb}
    if thread_id:
        send_kw["message_thread_id"] = thread_id

    try:
        if d.get("image_file_id"):
            sent = await bot.send_photo(photo=d["image_file_id"], caption=post_html[:1024], **send_kw)
        else:
            sent = await bot.send_message(text=post_html[:4096], **send_kw)
    except Exception as exc:
        _update_campaign(cid, status="failed")
        return False, f"Failed to post in group: {exc}", cid

    _update_campaign(cid, message_id=int(sent.message_id))
    with contextlib.suppress(Exception):
        from app.services.easy_buttons_pro import capture_live_group_card
        capture_live_group_card("voting_live_poll", chat_id=int(chat_id), text=post_html, sent_message=sent, media_file_id=d.get("image_file_id"), reply_markup=kb)
    if d.get("auto_pin"):
        with contextlib.suppress(Exception):
            await bot.pin_chat_message(chat_id=chat_id, message_id=int(sent.message_id), disable_notification=False)

    return True, f"🚀 Poll #{cid} published live!", cid


async def _notify_owner_live_vote_dm(
    bot,
    *,
    cid: int,
    voter_id: int,
    username: str,
    full_name: str,
    res: Dict[str, Any],
) -> None:
    """Send real-time Owner-only DM alert showing who voted what (while group stays anonymous!)."""
    try:
        is_anon = bool(res.get("is_anonymous", True))
        mode_tag = "🕵️ Anonymous (Hidden in Group)" if is_anon else "👁️ Public Poll"
        title = str(res.get("title") or f"Poll #{cid}")[:50]
        grp = str(res.get("group_title") or "").strip()
        grp_line = f"🏘 <b>Group:</b> {html.escape(grp)}\n" if grp else ""
        uname_s = f"@{html.escape(username)}" if username else "<i>no username</i>"
        mention = f'<a href="tg://user?id={int(voter_id)}">{html.escape(full_name)}</a>'
        tgt = int(res.get("target") or 0)
        turnout = f"{res.get('voters', 0)}/{tgt}" if tgt > 0 else f"{res.get('voters', 0)}"
        now_t = datetime.now(IST).strftime("%I:%M:%S %p IST")

        note = (
            f"🗳️ <b>LIVE VOTE ALERT — #{cid}</b>\n"
            f"📌 <b>{html.escape(title)}</b>\n"
            f"{grp_line}"
            f"🔐 <i>{mode_tag}</i>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 <b>Voter:</b> {mention} ({uname_s})\n"
            f"🆔 <b>User ID:</b> <code>{int(voter_id)}</code>\n"
            f"⚡ <b>Action:</b> {html.escape(str(res.get('msg') or ''))}\n"
            f"📊 <b>Total Turnout:</b> <code>{turnout}</code> voters  ·  <i>{now_t}</i>"
        )
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("👥 All Voters", callback_data=f"{PREFIX}who_dm:{cid}"),
                InlineKeyboardButton("📥 CSV", callback_data=f"{PREFIX}csv:{cid}"),
            ],
            [
                InlineKeyboardButton("🔕 Mute Alerts for This Poll", callback_data=f"{PREFIX}tog_dm:{cid}"),
            ],
        ])
        for oid in _get_owner_ids():
            with contextlib.suppress(Exception):
                await bot.send_message(chat_id=oid, text=note, parse_mode="HTML", reply_markup=kb)
    except Exception as exc:
        logger.debug("owner live vote DM notify failed: %s", exc)


async def voting_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.data.startswith(PREFIX):
        return
    init_voting_db()
    user = query.from_user
    data = query.data[len(PREFIX):]
    parts = data.split(":")
    action = parts[0]

    # ==========================================================================
    # PUBLIC GROUP MEMBER ACTIONS (ANY MEMBER CAN VOTE / INSPECT PUBLIC BALLOTS)
    # ==========================================================================
    if action == "vote":
        try:
            cid = int(parts[1])
            oid = int(parts[2])
        except Exception:
            await query.answer("Invalid ballot.", show_alert=True)
            return
        full_name = " ".join(p for p in (user.first_name, user.last_name) if p).strip() or user.first_name or str(user.id)
        res = await asyncio.to_thread(
            _cast_vote_sync, cid, oid, int(user.id), str(user.username or ""), full_name
        )
        await query.answer(res["msg"], show_alert=bool(res["alert"]))
        if res["ok"]:
            if res.get("owner_dm_live_alerts", True):
                asyncio.create_task(
                    _notify_owner_live_vote_dm(
                        context.bot,
                        cid=cid,
                        voter_id=int(user.id),
                        username=str(user.username or ""),
                        full_name=full_name,
                        res=res,
                    )
                )
            if res.get("reached_target"):
                asyncio.create_task(trigger_vote_completion_reveal(context.bot, cid, reason="target_reached"))
            else:
                asyncio.create_task(_debounced_refresh_group_post(context.bot, cid))
        return

    if action == "myvote":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Poll not found.", show_alert=True)
            return
        u_opts = _get_user_votes(cid, int(user.id))
        if not u_opts:
            await query.answer("You haven't voted in this poll yet!", show_alert=True)
            return
        opt_map = {int(o["id"]): o["label"] for o in _get_options_with_counts(cid)}
        chosen = ", ".join(opt_map.get(oid, "?") for oid in u_opts)
        await query.answer(f"🗳️ Your choice: {chosen[:160]}", show_alert=True)
        return

    if action == "who":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Poll not found.", show_alert=True)
            return
        if bool(c.get("is_anonymous", 1)):
            await query.answer("🕵️ This poll is Anonymous — voter identities are private!", show_alert=True)
            return
        if bool(c.get("hide_results_until_close", 0)) and c["status"] == "active":
            await query.answer("🔒 Secret Ballot — voters will be revealed once voting closes!", show_alert=True)
            return
        options = _get_options_with_counts(cid)
        vmap = _get_voters_by_option(cid)
        lines = []
        for o in options:
            vlst = vmap.get(int(o["id"]), [])
            names = ", ".join(
                (f"@{v['username']}" if v.get("username") else (v.get("full_name") or str(v["user_id"])))
                for v in vlst[:4]
            )
            extra = f" +{len(vlst) - 4}" if len(vlst) > 4 else ""
            lines.append(f"{o['label'][:20]} ({len(vlst)}): {names or '—'}{extra}")
        alert_txt = "\n".join(lines)[:198]
        await query.answer(alert_txt or "No votes yet!", show_alert=True)
        return

    if action == "breakdown":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Poll not found.", show_alert=True)
            return
        opts = sorted(_get_options_with_counts(cid), key=lambda x: (-int(x["votes"]), int(x["position"])))
        tot = max(1, sum(int(o["votes"]) for o in opts))
        lines = [f"{i}. {o['label'][:22]}: {o['votes']} ({(o['votes']/tot)*100:.1f}%)" for i, o in enumerate(opts[:6], 1)]
        await query.answer("\n".join(lines)[:198] or "No votes.", show_alert=True)
        return

    # ==========================================================================
    # OWNER-ONLY STUDIO CONTROLS
    # ==========================================================================
    if not _is_owner(user.id if user else None):
        await query.answer(OWNER_ONLY_ALERT, show_alert=True)
        return

    if action == "home":
        await query.answer()
        txt, kb = _build_home_ui()
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "list":
        await query.answer()
        page = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        txt, kb = _build_campaign_list_ui(page)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "new_ai":
        await query.answer()
        d = _new_draft(user.id)
        d["step"] = "ai_topic"
        context.user_data[WIZARD_KEY] = d
        await query.edit_message_text(
            "🤖 <b>AI POLL ARCHITECT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
            "Send a <b>1-line topic or idea</b> right now (e.g. <i>Sunday NEET Mock Test timing</i> or <i>Next Physics revision chapter</i>).\n\n"
            "ELISHA AI will automatically write a catchy HTML caption + 4 emoji options for you!\n"
            "<i>Send `cancel` to go back.</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Cancel", callback_data=f"{PREFIX}home")]]),
        )
        return

    if action == "new_custom":
        await query.answer()
        d = _new_draft(user.id)
        context.user_data[WIZARD_KEY] = d
        txt, kb = _build_draft_studio_ui(d)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_open":
        await query.answer()
        d = _get_draft(context, user.id)
        d["step"] = "idle"
        txt, kb = _build_draft_studio_ui(d)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_ask":
        await query.answer()
        sub = parts[1]
        d = _get_draft(context, user.id)
        d["step"] = sub
        prompts = {
            "ai_topic": "🤖 Send a <b>1-line topic</b> and ELISHA AI will generate a full smart caption + 4 options!",
            "caption": "✍️ Send your <b>voting caption</b> (bold, quotes &amp; Telegram Premium emojis are preserved!).",
            "options": "📋 Send <b>2 to 10 voting options</b>, one per line (or separated by `|`).\nExample:\n<code>🔥 7:00 AM\n⚡ 10:00 AM\n🌙 8:00 PM</code>",
            "photo": "🖼️ Send a <b>banner photo</b> for your voting post (or type `remove` to clear).",
            "manual_dest": "🏘 Send target <b>Group Chat ID</b> (and optional Topic ID), e.g.:\n<code>-1004424008724 19</code>",
            "topic_only": "🧵 Send numeric <b>Topic / Thread ID</b> (e.g. `19`) or `0` for General Chat.",
        }
        await query.edit_message_text(
            prompts.get(sub, "Send value:"),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Draft", callback_data=f"{PREFIX}d_open")]]),
        )
        return

    if action == "d_ai_polish":
        d = _get_draft(context, user.id)
        if not d.get("caption") and not d.get("title"):
            await query.answer("Set a caption or topic first!", show_alert=True)
            return
        await query.answer("✨ AI polishing your caption...")
        polished = await asyncio.to_thread(
            ai_polish_caption_sync,
            d.get("title") or "",
            d.get("caption") or "",
            d.get("options") or [],
            d.get("ai_tone", "hype"),
        )
        d["caption"] = polished
        txt, kb = _build_draft_studio_ui(d, "✨ <b>Caption upgraded by Groq AI!</b>")
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_tog":
        field = parts[1]
        d = _get_draft(context, user.id)
        if field in ("is_anonymous", "allow_multi", "allow_change", "hide_results_until_close", "auto_pin", "reveal_anim", "owner_dm_live_alerts"):
            d[field] = not bool(d.get(field))
        await query.answer("Updated ✅")
        txt, kb = _build_draft_studio_ui(d)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_cyc":
        kind = parts[1]
        d = _get_draft(context, user.id)
        if kind == "target":
            cur = int(d.get("target") or 0)
            nxt = TARGET_PRESETS[(TARGET_PRESETS.index(cur) + 1) % len(TARGET_PRESETS)] if cur in TARGET_PRESETS else 25
            d["target"] = nxt
            await query.answer(f"Target: {nxt or 'Unlimited'}")
        elif kind == "timer":
            cur = int(d.get("timer_minutes") or 0)
            mins_list = [m for _, m in TIMER_PRESETS]
            nxt = mins_list[(mins_list.index(cur) + 1) % len(mins_list)] if cur in mins_list else 60
            d["timer_minutes"] = nxt
            lbl = next(l for l, m in TIMER_PRESETS if m == nxt)
            await query.answer(f"Auto-Close Timer: {lbl}")
        elif kind == "tone":
            cur = str(d.get("ai_tone") or "hype")
            nxt = AI_TONE_ORDER[(AI_TONE_ORDER.index(cur) + 1) % len(AI_TONE_ORDER)] if cur in AI_TONE_ORDER else "hype"
            d["ai_tone"] = nxt
            await query.answer(f"AI Tone: {AI_TONES[nxt][0]}")
        txt, kb = _build_draft_studio_ui(d)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_pickgrp":
        await query.answer()
        grps = await asyncio.to_thread(_list_known_groups_sync)
        kb = [
            [InlineKeyboardButton(f"🏘 {ttl[:38]}", callback_data=f"{PREFIX}d_setgrp:{gid}")]
            for gid, ttl in grps
        ]
        kb.append([
            InlineKeyboardButton("🧵 Set Topic ID", callback_data=f"{PREFIX}d_ask:topic_only"),
            InlineKeyboardButton("⌨️ Enter ID Manually", callback_data=f"{PREFIX}d_ask:manual_dest"),
        ])
        kb.append([InlineKeyboardButton("⬅️ Back to Draft", callback_data=f"{PREFIX}d_open")])
        await query.edit_message_text(
            "🏘 <b>SELECT TARGET GROUP</b>\nTap a group below (then optionally set a Topic ID):",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    if action == "d_setgrp":
        gid = int(parts[1])
        d = _get_draft(context, user.id)
        d["chat_id"] = gid
        grps = dict(await asyncio.to_thread(_list_known_groups_sync))
        d["group_title"] = grps.get(gid, f"Group {gid}")
        await query.answer(f"Selected: {d['group_title'][:32]}")
        txt, kb = _build_draft_studio_ui(d, f"🏘 <b>Group selected:</b> {html.escape(d['group_title'])}")
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "d_publish":
        d = _get_draft(context, user.id)
        ok, msg_txt, new_cid = await _publish_draft_to_group(context.bot, d)
        await query.answer(msg_txt[:180], show_alert=not ok)
        if ok and new_cid:
            context.user_data.pop(WIZARD_KEY, None)
            txt, kb = _build_manage_ui(new_cid, f"🚀 <b>Poll #{new_cid} is now LIVE in group!</b>")
            await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    # --- Campaign Management Actions ---
    if action in ("mgr", "manage"):
        await query.answer()
        cid = int(parts[1])
        txt, kb = _build_manage_ui(cid)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "pause":
        cid = int(parts[1])
        _update_campaign(cid, status="paused")
        await _refresh_group_post_now(context.bot, cid)
        await query.answer("⏸️ Voting paused.")
        txt, kb = _build_manage_ui(cid, "⏸️ <b>Voting paused.</b>")
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "resume":
        cid = int(parts[1])
        _update_campaign(cid, status="active")
        await _refresh_group_post_now(context.bot, cid)
        await query.answer("▶️ Voting resumed!")
        txt, kb = _build_manage_ui(cid, "▶️ <b>Voting resumed live!</b>")
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "finish":
        cid = int(parts[1])
        await query.answer("🎬 Launching Vote-Complete Reveal Animation + AI Verdict...")
        res = await trigger_vote_completion_reveal(context.bot, cid, reason="manual", force_replay=False)
        txt, kb = _build_manage_ui(cid, res["msg"])
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "replay":
        cid = int(parts[1])
        await query.answer("🎬 Replaying Animated Trophy GIF + AI Verdict...")
        res = await trigger_vote_completion_reveal(context.bot, cid, reason="replay", force_replay=True)
        txt, kb = _build_manage_ui(cid, res["msg"])
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "ai_pulse":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Not found.", show_alert=True)
            return
        await query.answer("🎙️ Generating AI Live Commentary...")
        opts = _get_options_with_counts(cid)
        _, total_v = _get_vote_totals(cid)
        pulse = await asyncio.to_thread(ai_generate_live_commentary_sync, c, opts, total_v)
        send_kw: Dict[str, Any] = {"chat_id": int(c["chat_id"]), "parse_mode": "HTML"}
        if c.get("message_thread_id"):
            send_kw["message_thread_id"] = int(c["message_thread_id"])
        if c.get("message_id"):
            send_kw["reply_to_message_id"] = int(c["message_id"])
        with contextlib.suppress(Exception):
            await context.bot.send_message(text=pulse, **send_kw)
        txt, kb = _build_manage_ui(cid, f"🎙️ <b>AI Live Commentary sent to group:</b>\n<blockquote>{pulse}</blockquote>")
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "tog_dm":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Campaign not found.", show_alert=True)
            return
        new_v = 0 if bool(c.get("owner_dm_live_alerts", 1)) else 1
        _update_campaign(cid, owner_dm_live_alerts=new_v)
        await query.answer("🔔 Live DM Vote Alerts: ON" if new_v else "🔕 Live DM Vote Alerts: OFF")
        txt, kb = _build_manage_ui(cid, "🔔 <b>Live DM vote alerts enabled.</b>" if new_v else "🔕 <b>Live DM vote alerts muted for this poll.</b>")
        with contextlib.suppress(BadRequest):
            await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "who_dm":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if not c:
            await query.answer("Campaign not found.", show_alert=True)
            return
        await query.answer()
        is_anon = bool(c.get("is_anonymous", 1))
        opts = _get_options_with_counts(cid)
        vmap = _get_voters_by_option(cid)
        hdr = (
            f"🕵️ <b>OWNER PRIVATE VOTER LEDGER — #{cid}</b>\n<i>(Group remains 100% Anonymous)</i>"
            if is_anon
            else f"👁️ <b>PUBLIC VOTER LEDGER — #{cid}</b>"
        )
        lines = [hdr, "━━━━━━━━━━━━━━━━━━━━"]
        for o in opts:
            vlst = vmap.get(int(o["id"]), [])
            lines.append(f"\n<b>{html.escape(o['label'])}</b> ({len(vlst)}):")
            if not vlst:
                lines.append("  <i>No votes yet</i>")
            else:
                for v in vlst[:15]:
                    tag = f"@{html.escape(v['username'])}" if v.get("username") else f"<code>{v['user_id']}</code>"
                    lines.append(f"  • {html.escape(v.get('full_name') or 'Member')} ({tag})")
                if len(vlst) > 15:
                    lines.append(f"  <i>...and {len(vlst) - 15} more (use CSV Export for full list)</i>")
        await query.edit_message_text(
            "\n".join(lines)[:4000],
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📥 Full Voter CSV", callback_data=f"{PREFIX}csv:{cid}")],
                [InlineKeyboardButton("⬅️ Back to Manage", callback_data=f"{PREFIX}mgr:{cid}")],
            ]),
        )
        return

    if action == "csv":
        cid = int(parts[1])
        await query.answer("📥 Building CSV Audit Report...")
        raw_b, fname, cnt = await asyncio.to_thread(build_voting_csv_sync, cid)
        await context.bot.send_document(
            chat_id=query.message.chat_id,
            document=InputFile(io.BytesIO(raw_b), filename=fname),
            caption=f"📥 <b>ELISHA Voting Audit CSV — Campaign #{cid}</b>\nBallot Rows: <code>{cnt:,}</code>",
            parse_mode="HTML",
        )
        return

    if action == "refresh":
        cid = int(parts[1])
        ok = await _refresh_group_post_now(context.bot, cid)
        await query.answer("🔄 Post refreshed!" if ok else "⚠️ Refresh failed.", show_alert=not ok)
        txt, kb = _build_manage_ui(cid)
        with contextlib.suppress(BadRequest):
            await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    if action == "delete":
        cid = int(parts[1])
        c = _get_campaign(cid)
        if c and c.get("message_id"):
            with contextlib.suppress(TelegramError):
                await context.bot.delete_message(chat_id=int(c["chat_id"]), message_id=int(c["message_id"]))
        _update_campaign(cid, status="deleted", message_id=None)
        await query.answer("🗑 Post deleted (history kept).")
        txt, kb = _build_campaign_list_ui(0)
        await query.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
        return

    await query.answer()


# ==============================================================================
# AUTO-CLOSE TIMER SCHEDULER LOOP (CHECKS EVERY 15s)
# ==============================================================================
async def _voting_timer_scheduler_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        now_ts = time.time()
        with _connect() as con:
            due = con.execute(
                """
                SELECT id FROM campaigns
                WHERE status='active'
                  AND closes_at IS NOT NULL
                  AND closes_at <= ?
                  AND COALESCE(completion_triggered, 0) = 0
                """,
                (now_ts,),
            ).fetchall()
        for r in due:
            cid = int(r["id"])
            if cid not in _COMPLETION_IN_PROGRESS:
                asyncio.create_task(trigger_vote_completion_reveal(context.bot, cid, reason="timer_expired"))
    except Exception as exc:
        logger.debug("voting timer tick error: %s", exc)


async def _voting_timer_fallback_loop(application: Application) -> None:
    while True:
        try:
            now_ts = time.time()
            with _connect() as con:
                due = con.execute(
                    """
                    SELECT id FROM campaigns
                    WHERE status='active'
                      AND closes_at IS NOT NULL
                      AND closes_at <= ?
                      AND COALESCE(completion_triggered, 0) = 0
                    """,
                    (now_ts,),
                ).fetchall()
            for r in due:
                cid = int(r["id"])
                if cid not in _COMPLETION_IN_PROGRESS:
                    asyncio.create_task(trigger_vote_completion_reveal(application.bot, cid, reason="timer_expired"))
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(15)


def register_voting_studio_pro(application: Application) -> None:
    global _SCHEDULER_STARTED
    init_voting_db()
    application.add_handler(CommandHandler("voting", voting_command, filters=filters.ChatType.PRIVATE))
    application.add_handler(CallbackQueryHandler(voting_callback, pattern=r"^elvote:"))
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO) & ~filters.COMMAND,
            voting_text_input,
        ),
        group=-9,
    )

    if not _SCHEDULER_STARTED:
        _SCHEDULER_STARTED = True
        jq = getattr(application, "job_queue", None)
        if jq is not None:
            with contextlib.suppress(Exception):
                jq.run_repeating(_voting_timer_scheduler_job, interval=15, first=15, name="elisha_voting_pro_timer")
        else:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(_voting_timer_fallback_loop(application))
            except RuntimeError:
                pass
    print("✅ ELISHA AI Voting Studio Pro (v19) registered (Anonymous/Public + AI + Animated Reveal GIF)!", flush=True)

"""ELISHA — Ultra-Pro /menu Command Center, Live Analytics, AI Quiz Studio & Native Poll Studio.

100% non-invasive standalone module:
- Uses dedicated callback prefix `mpro:` (zero overlap with existing `menu_*`, `quiz_*`, `ph:`, `odash:`, `scholars_*`).
- Dynamically picks free PTB handler groups so existing handlers are NEVER disturbed.
- Uses its own isolated SQLite table inside `data/menu_pro_studio.db` for Pro Polls & AI Quiz history.
- Reads ELISHA's SQLite DB strictly READ-ONLY for live dashboard telemetry.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import contextlib
import datetime as dt
import html
import json
import logging
import os
import platform
import re
import sqlite3
import time
import urllib.request
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Poll, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, RetryAfter, TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PollAnswerHandler,
    filters,
)

logger = logging.getLogger("elisha.menu_pro_studio")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
IST = ZoneInfo("Asia/Kolkata")
HTML = ParseMode.HTML
BOOT_TS = time.time()

BASE_DIR = Path(__file__).resolve().parents[2]
STUDIO_DB = str(BASE_DIR / "data" / "menu_pro_studio.db")
SCHOLARS_REG_PATH = BASE_DIR / "data" / "scholars_dm_recipients.json"
PROMO_DB_PATH = BASE_DIR / "data" / "promo_hub.db"

# Active wizard states: uid -> {"step": str, "ts": float, ...}
_WIZ: dict[int, dict[str, Any]] = {}
_WIZ_TTL = 20 * 60

# Active AI quiz draft per user: uid -> dict
_AI_DRAFT: dict[int, dict[str, Any]] = {}

# Active Poll Studio draft per user: uid -> dict
_POLL_DRAFT: dict[int, dict[str, Any]] = {}

# Active live quiz sessions for real-time leaderboard tracking:
# poll_id -> {"session_id": str, "correct_id": int, "q_index": int}
_ACTIVE_POLL_MAP: dict[str, dict[str, Any]] = {}
# session_id -> {"title": str, "chat_id": int, "thread_id": int|None, "total": int, "scores": {uid: {"name": str, "ok": int, "ans": int}}}
_LIVE_SESSIONS: dict[str, dict[str, Any]] = {}
# Stop flags for active batch poll launches: session_id -> bool
_BATCH_STOP: dict[str, bool] = {}

_SUBJECTS = [
    "Physics",
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
    "Botany",
    "Zoology",
    "Mathematics",
    "Mixed NEET",
]

_STYLES = [
    ("standard", "🎯 NEET Standard"),
    ("statement", "📋 Statement I & II"),
    ("assertion", "🧠 Assertion-Reason"),
    ("numerical", "🔢 Numerical / Concept"),
    ("pyq", "🔥 PYQ High-Yield"),
]

_QUICK_TEMPLATES = [
    {
        "id": "bio_rapid",
        "label": "🧬 Bio NCERT Rapid 15Q (15s)",
        "subject": "Botany",
        "topic": "Cell, Genetics, Plant Physiology & Ecology (NCERT Line-by-Line)",
        "count": 15,
        "timer": 15,
        "style": "standard",
    },
    {
        "id": "phy_num",
        "label": "⚡ Physics Concept & Num 10Q (45s)",
        "subject": "Physics",
        "topic": "Kinematics, Laws of Motion, Work Energy Power & Electrostatics",
        "count": 10,
        "timer": 45,
        "style": "numerical",
    },
    {
        "id": "chem_ar",
        "label": "🧪 Chem Assertion-Reason 10Q (30s)",
        "subject": "Organic Chemistry",
        "topic": "GOC, Hydrocarbons, Aldehydes, Biomolecules & Bonding",
        "count": 10,
        "timer": 30,
        "style": "assertion",
    },
    {
        "id": "neet_grand",
        "label": "🏆 NEET Mixed Grand Drill 20Q (30s)",
        "subject": "Mixed NEET",
        "topic": "High-Yield NEET PCB Mixed PYQ & NCERT",
        "count": 20,
        "timer": 30,
        "style": "pyq",
    },
]


# ==============================================================================
# ISOLATED STUDIO STORAGE (data/menu_pro_studio.db)
# ==============================================================================
_DB_READY = False


@contextlib.contextmanager
def _studio_db():
    global _DB_READY
    os.makedirs(os.path.dirname(STUDIO_DB), exist_ok=True)
    con = sqlite3.connect(STUDIO_DB, timeout=12, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        if not _DB_READY:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS pro_launches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    target_chat_id INTEGER NOT NULL,
                    target_title TEXT,
                    total_items INTEGER NOT NULL DEFAULT 1,
                    sent_items INTEGER NOT NULL DEFAULT 0,
                    created_by INTEGER NOT NULL,
                    ts REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pro_launches_ts ON pro_launches(ts DESC);
            """)
            _DB_READY = True
        yield con
    finally:
        con.close()


def _log_pro_launch(kind: str, title: str, chat_id: int, target_title: str, total: int, sent: int, uid: int) -> None:
    try:
        with _studio_db() as con:
            con.execute(
                "INSERT INTO pro_launches (kind, title, target_chat_id, target_title, total_items, sent_items, created_by, ts) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (kind, title[:120], int(chat_id), (target_title or str(chat_id))[:80], int(total), int(sent), int(uid), time.time()),
            )
    except Exception:
        pass


def _recent_pro_launches(limit: int = 8) -> list[dict[str, Any]]:
    try:
        with _studio_db() as con:
            return [dict(r) for r in con.execute("SELECT * FROM pro_launches ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
    except Exception:
        return []


# ==============================================================================
# READ-ONLY LIVE TELEMETRY COLLECTOR (ZERO IMPACT ON ELISHA'S MAIN DB!)
# ==============================================================================
def _find_elisha_db() -> Path | None:
    candidates: list[Path] = []
    try:
        from app.db.session import engine
        db_str = getattr(getattr(engine, "url", None), "database", None)
        if db_str:
            p = Path(db_str)
            candidates.append(p if p.is_absolute() else (BASE_DIR / p))
    except Exception:
        pass
    candidates.extend([
        BASE_DIR / "elisha.db",
        BASE_DIR / "bot.db",
        BASE_DIR / "app.db",
        BASE_DIR / "data" / "elisha.db",
        BASE_DIR / "data" / "bot.db",
    ])
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    return None


def _fmt_uptime(seconds: float) -> str:
    sec = max(0, int(seconds))
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, _ = divmod(rem, 60)
    if d > 0:
        return f"{d}d {h}h {m}m"
    if h > 0:
        return f"{h}h {m}m"
    return f"{m}m"


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


def _load_groq_keys() -> list[str]:
    keys: list[str] = []
    for env_name in ("GROQ_API_KEYS", "GROQ_API_KEY", "GROQ_KEY"):
        raw = os.getenv(env_name, "").strip()
        if raw:
            for k in re.split(r"[\s,;]+", raw):
                k = k.strip().strip('"').strip("'")
                if k and k not in keys:
                    keys.append(k)
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                kname, kval = line.split("=", 1)
                if kname.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_KEY"):
                    for k in re.split(r"[\s,;]+", kval.strip().strip('"').strip("'")):
                        if k and k not in keys:
                            keys.append(k)
        except Exception:
            pass
    return keys


def _is_telethon_live() -> bool:
    try:
        from app.services import chatautomation_userbot as cu
        for attr in ("get_client", "_get_client"):
            fn = getattr(cu, attr, None)
            if callable(fn):
                cli = fn()
                if cli is not None and getattr(cli, "is_connected", lambda: False)():
                    return True
        for attr in ("_CLIENT", "CLIENT", "client", "_client"):
            cli = getattr(cu, attr, None)
            if cli is not None and getattr(cli, "is_connected", lambda: False)():
                return True
    except Exception:
        pass
    return False


def collect_live_snapshot_sync() -> dict[str, Any]:
    """Collect rich live telemetry from ELISHA DB, Scholars registry, Promo Hub & Studio DB."""
    snap: dict[str, Any] = {
        "approved_groups": [],
        "groups_total": 0,
        "quizzes_saved": 0,
        "questions_total": 0,
        "runs_active": 0,
        "runs_scheduled": 0,
        "runs_completed": 0,
        "upcoming_runs": [],
        "scholars_dm_count": 0,
        "promo_campaigns_total": 0,
        "promo_campaigns_active": 0,
        "promo_taps": 0,
        "dm_invite_users": 0,
        "pro_launches_total": 0,
        "main_db_size": 0,
        "promo_db_size": 0,
        "groq_keys": len(_load_groq_keys()),
        "telethon_live": _is_telethon_live(),
        "uptime": _fmt_uptime(time.time() - BOOT_TS),
        "now_ist": dt.datetime.now(IST),
        "guards_silence": 0,
        "guards_emergency": 0,
        "guards_sticker": 0,
    }

    # 1. Main ELISHA SQLite DB (read-only)
    db_file = _find_elisha_db()
    if db_file:
        try:
            snap["main_db_size"] = db_file.stat().st_size
            con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=2.0)
            con.row_factory = sqlite3.Row
            cur = con.cursor()
            tbls = {r[0].lower(): r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

            # Groups
            gtbl = tbls.get("groups") or tbls.get("group")
            if gtbl:
                cols = {c[1].lower(): c[1] for c in cur.execute(f"PRAGMA table_info({gtbl})").fetchall()}
                id_c = cols.get("id") or cols.get("chat_id")
                t_c = cols.get("title") or cols.get("name")
                app_c = cols.get("is_approved")
                if id_c and t_c:
                    q = f"SELECT {id_c} AS gid, {t_c} AS title FROM {gtbl}" + (f" WHERE {app_c}=1" if app_c else "") + f" ORDER BY {t_c} ASC"
                    snap["approved_groups"] = [{"id": int(r["gid"]), "title": str(r["title"] or r["gid"])} for r in cur.execute(q).fetchall()]
                    snap["groups_total"] = cur.execute(f"SELECT COUNT(*) FROM {gtbl}").fetchone()[0]

            # Quizzes & Questions
            qtbl = tbls.get("quizzes") or tbls.get("quiz")
            if qtbl:
                snap["quizzes_saved"] = cur.execute(f"SELECT COUNT(*) FROM {qtbl}").fetchone()[0]
            qstbl = tbls.get("questions") or tbls.get("quiz_questions")
            if qstbl:
                snap["questions_total"] = cur.execute(f"SELECT COUNT(*) FROM {qstbl}").fetchone()[0]

            # Quiz Runs
            rtbl = tbls.get("quiz_runs") or tbls.get("quiz_run")
            if rtbl:
                rcols = {c[1].lower(): c[1] for c in cur.execute(f"PRAGMA table_info({rtbl})").fetchall()}
                st_c = rcols.get("status")
                if st_c:
                    for row in cur.execute(f"SELECT LOWER({st_c}) AS st, COUNT(*) AS cnt FROM {rtbl} GROUP BY LOWER({st_c})").fetchall():
                        st_v = str(row["st"] or "")
                        if st_v in ("running", "active", "in_progress", "live"):
                            snap["runs_active"] += int(row["cnt"])
                        elif st_v in ("scheduled", "pending"):
                            snap["runs_scheduled"] += int(row["cnt"])
                        elif st_v in ("completed", "finished", "done"):
                            snap["runs_completed"] += int(row["cnt"])
                    sch_c = rcols.get("scheduled_at")
                    ttl_c = rcols.get("title") or rcols.get("quiz_title")
                    if sch_c:
                        sel_t = f"{ttl_c} AS title" if ttl_c else "'Scheduled Quiz' AS title"
                        up_q = f"SELECT {sel_t}, {sch_c} AS sat FROM {rtbl} WHERE LOWER({st_c}) IN ('scheduled','pending') ORDER BY {sch_c} ASC LIMIT 5"
                        snap["upcoming_runs"] = [{"title": str(r["title"] or "Quiz"), "at": str(r["sat"] or "")} for r in cur.execute(up_q).fetchall()]

            con.close()
        except Exception:
            pass

    # 2. Scholars DM Recipients JSON
    try:
        if SCHOLARS_REG_PATH.exists():
            raw = json.loads(SCHOLARS_REG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                snap["scholars_dm_count"] = max(0, len([k for k in raw if str(k).isdigit() and int(k) not in OWNER_IDS]))
    except Exception:
        pass

    # 3. Promo Hub & DM Invite SQLite DB
    try:
        if PROMO_DB_PATH.exists():
            snap["promo_db_size"] = PROMO_DB_PATH.stat().st_size
            con = sqlite3.connect(f"file:{PROMO_DB_PATH}?mode=ro", uri=True, timeout=2.0)
            cur = con.cursor()
            ptbls = {r[0].lower() for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "campaigns" in ptbls:
                rows = cur.execute("SELECT data FROM campaigns").fetchall()
                snap["promo_campaigns_total"] = len(rows)
                snap["promo_campaigns_active"] = sum(1 for (d,) in rows if json.loads(d).get("enabled"))
            if "clicks" in ptbls:
                snap["promo_taps"] = cur.execute("SELECT COUNT(*) FROM clicks").fetchone()[0]
            if "promo_users" in ptbls:
                snap["dm_invite_users"] = cur.execute("SELECT COUNT(*) FROM promo_users").fetchone()[0]
            con.close()
    except Exception:
        pass

    # 4. Pro Studio launches count
    try:
        with _studio_db() as con:
            snap["pro_launches_total"] = con.execute("SELECT COUNT(*) FROM pro_launches").fetchone()[0]
    except Exception:
        pass

    # 5. Live RAM Guard counters (best-effort)
    try:
        from app.handlers import sticker_silence as ss
        snap["guards_sticker"] = len(getattr(ss, "_ACTIVE_GROUPS", set()) or set())
    except Exception:
        pass
    try:
        from app.handlers import total_silence as ts_mod
        snap["guards_silence"] = len(getattr(ts_mod, "_ACTIVE_GROUPS", set()) or set())
    except Exception:
        pass

    return snap


# ==============================================================================
# ULTRA-PRO /menu TEXT & KEYBOARD BUILDERS (100% COMPATIBLE WITH EXISTING CALLBACKS)
# ==============================================================================
def build_pro_menu_text(is_owner: bool, snap: dict[str, Any] | None = None) -> str:
    snap = snap or collect_live_snapshot_sync()
    now = snap["now_ist"]
    hr = now.hour
    greet = "Good Morning" if hr < 12 else ("Good Afternoon" if hr < 17 else "Good Evening")
    who = "Musaddik 👑" if is_owner else "Scholar"

    ag_n = len(snap["approved_groups"])
    tf_badge = "🟢 Live" if snap["telethon_live"] else "⚪ Standby"

    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━━━╮",
        "   👑 <b>ELISHA ULTRA PRO HUB</b>   ",
        "╰━━━━━━━━━━━━━━━━━━━━━━╯",
        f"✨ <i>{greet}, {who}</i>  •  <code>{now.strftime('%d %b, %I:%M %p IST')}</code>",
        "",
        "<blockquote>"
        f"🏘️ <b>Approved Groups:</b> <code>{ag_n}</code>  |  👥 <b>DM Scholars:</b> <code>{snap['scholars_dm_count']}</code>\n"
        f"📝 <b>Saved Quizzes:</b> <code>{snap['quizzes_saved']}</code>  |  🚀 <b>Live / Sched:</b> <code>{snap['runs_active']} / {snap['runs_scheduled']}</code>\n"
        f"📣 <b>Promo Campaigns:</b> <code>{snap['promo_campaigns_active']} active / {snap['promo_campaigns_total']}</code>  |  👆 <b>Taps:</b> <code>{snap['promo_taps']}</code>\n"
        f"⚡ <b>AI Keys:</b> <code>{snap['groq_keys']}</code>  |  🤖 <b>Userbot:</b> {tf_badge}  |  ⏱️ <b>Up:</b> <code>{snap['uptime']}</code>"
        "</blockquote>",
    ]

    if snap["upcoming_runs"]:
        nxt = snap["upcoming_runs"][0]
        lines.append(f"🔔 <b>Next Scheduled Quiz:</b> {html.escape(nxt['title'][:36])}")

    lines.append("\n<i>Select a studio or control deck below:</i>")
    return "\n".join(lines)


def build_pro_menu_keyboard(is_owner: bool = False) -> InlineKeyboardMarkup:
    """Ultra-Pro keyboard that preserves EVERY existing ELISHA callback_data untouched."""
    kb = [
        [
            InlineKeyboardButton("⚡ AI Quiz Studio Pro", callback_data="mpro:qstudio"),
            InlineKeyboardButton("📊 Poll Studio Pro", callback_data="mpro:pstudio"),
        ],
        [
            InlineKeyboardButton("✦ Create Quiz", callback_data="menu_quiz_generation"),
            InlineKeyboardButton("◈ Live Quiz", callback_data="menu_live_quiz"),
        ],
        [
            InlineKeyboardButton("📋 Quiz & Polls Hub", callback_data="menu_quiz_polls"),
            InlineKeyboardButton("🏆 Leaderboard & Stats", callback_data="menu_stats"),
        ],
        [
            InlineKeyboardButton("◷ Schedule & Reminders", callback_data="menu_scheduling"),
            InlineKeyboardButton("🔎 Live Info & Analytics", callback_data="mpro:intel"),
        ],
    ]

    if is_owner:
        kb.extend([
            [
                InlineKeyboardButton("📣 Promo Hub", callback_data="mpro:open_promo"),
                InlineKeyboardButton("📩 Scholars DM Pro", callback_data="mpro:open_scholars"),
            ],
            [
                InlineKeyboardButton("📢 Yakeen Announcer Pro", callback_data="ykpro:home"),
                InlineKeyboardButton("🕵️ DM Report PDF", callback_data="dmrep:p:0"),
            ],
            [
                InlineKeyboardButton("🎛️ Owner Cockpit", callback_data="mpro:open_owner_dash"),
                InlineKeyboardButton("🛡️ Guards & Silence", callback_data="mpro:guards"),
            ],
            [
                InlineKeyboardButton("➤ Send Message", callback_data="manual_message_start"),
                InlineKeyboardButton("⌫ Delete Messages", callback_data="delete_bot_message"),
            ],
            [
                InlineKeyboardButton("◉ Group Auto-Delete", callback_data="menu_group_mute"),
                InlineKeyboardButton("🔄 Refresh Live Info", callback_data="mpro:home"),
            ],
        ])
    else:
        kb.append([
            InlineKeyboardButton("🔄 Refresh Live Info", callback_data="mpro:home"),
        ])

    kb.append([
        InlineKeyboardButton("❓ Pro Command Guide", callback_data="mpro:guide"),
        InlineKeyboardButton("◆ Premium", callback_data="menu_premium"),
    ])
    return InlineKeyboardMarkup(kb)


def enhance_newquiz_keyboard(original_markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup:
    """Non-invasively prepend Ultra-Pro Studio launchers above existing /newquiz subject buttons."""
    pro_rows = [
        [
            InlineKeyboardButton("⚡ AI Quiz Studio Pro", callback_data="mpro:qstudio"),
            InlineKeyboardButton("📊 Poll Studio Pro", callback_data="mpro:pstudio"),
        ],
        [
            InlineKeyboardButton("🔥 NEET Quick Templates", callback_data="mpro:templates"),
            InlineKeyboardButton("🗂️ Quiz & Poll History", callback_data="mpro:runs"),
        ],
    ]
    existing = list(original_markup.inline_keyboard) if original_markup else []
    return InlineKeyboardMarkup(pro_rows + existing)


def build_newquiz_pro_header() -> str:
    snap = collect_live_snapshot_sync()
    return (
        "🎓 <b>ELISHA ADVANCED QUIZ &amp; POLL STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Saved Quizzes:</b> <code>{snap['quizzes_saved']}</code>  |  "
        f"🚀 <b>Live / Sched:</b> <code>{snap['runs_active']}/{snap['runs_scheduled']}</code>  |  "
        f"🏘️ <b>Groups Ready:</b> <code>{len(snap['approved_groups'])}</code>\n\n"
        "<blockquote>"
        "• Tap <b>⚡ AI Quiz Studio Pro</b> to auto-generate NEET MCQs with explanations &amp; live leaderboard.\n"
        "• Tap <b>📊 Poll Studio Pro</b> to build single/multi-choice Voting Polls or Batch Quiz Polls.\n"
        "• Or pick a <b>Subject</b> below for ELISHA's classic quiz creator."
        "</blockquote>"
    )


# ==============================================================================
# MULTI-FORMAT QUESTION & POLL PARSER
# ==============================================================================
def parse_poll_or_quiz_batch(raw_text: str) -> list[dict[str, Any]]:
    """Parse 1 or more polls/MCQs from flexible natural paste formats.

    Supported formats:
    1) Simple single poll:
       Question?
       Option A
       Option B
       Option C
       Option D
       Answer: 2 (or B)  [optional -> makes it a Quiz Poll!]
       Note: Explanation [optional]

    2) Multi-question batch:
       Q1: Question text?
       A) Opt 1
       B) Opt 2
       C) Opt 3
       D) Opt 4
       Answer: B
       Explanation: Because ...
    """
    text = (raw_text or "").strip()
    if not text:
        return []

    # Split into blocks if numbered Q1:/1. blocks exist
    blocks = re.split(r"\n(?=(?:Q\.?\s*\d+\s*[:.)\-]|\d+\s*[.)]\s+\S))", text, flags=re.I)
    if len(blocks) == 1 and "\n\n" in text:
        cand_blocks = [b.strip() for b in re.split(r"\n\s*\n+", text) if b.strip()]
        # Only split on blank lines if each block has >= 3 lines (multiple polls separated by blank line)
        if len(cand_blocks) > 1 and all(len([x for x in cb.splitlines() if x.strip()]) >= 3 for cb in cand_blocks):
            blocks = cand_blocks

    parsed: list[dict[str, Any]] = []
    letter_to_idx = {"a": 0, "b": 1, "c": 2, "d": 3, "e": 4, "f": 5}

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if len(lines) < 3:
            continue

        q_lines: list[str] = []
        opts: list[str] = []
        correct_idx: int | None = None
        explanation = ""
        in_opts = False

        for ln in lines:
            # Answer line
            m_ans = re.match(r"^(?:ans(?:wer)?|correct)\s*[:=\-]\s*(.+)$", ln, re.I)
            if m_ans:
                val = m_ans.group(1).strip().lower()
                if val and val[0] in letter_to_idx and (len(val) == 1 or val[1] in (")", ".", " ")):
                    correct_idx = letter_to_idx[val[0]]
                else:
                    m_num = re.match(r"^(\d+)", val)
                    if m_num:
                        correct_idx = max(0, int(m_num.group(1)) - 1)
                continue

            # Explanation / Note line
            m_exp = re.match(r"^(?:exp(?:lanation)?|note|hint|sol(?:ution)?)\s*[:=\-]\s*(.+)$", ln, re.I)
            if m_exp:
                explanation = m_exp.group(1).strip()
                continue

            # Explicit option line like A) / (A) / 1) / - Option
            m_opt = re.match(r"^(?:\(?([A-Fa-f])\)|([A-Fa-f])[.)]|-\s+|\*\s+)(.+)$", ln)
            if m_opt:
                in_opts = True
                opt_txt = m_opt.group(3).strip()
                if opt_txt:
                    opts.append(opt_txt[:100])
                continue

            if not q_lines and not in_opts:
                cleaned_q = re.sub(r"^(?:Q\.?\s*\d+\s*[:.)\-]|\d+\s*[.)])\s*", "", ln, flags=re.I).strip()
                q_lines.append(cleaned_q or ln)
            elif not in_opts and len(lines) <= 12 and not any(re.match(r"^(?:\(?[A-Da-d]\)|[A-Da-d][.)])", x) for x in lines[1:]):
                # Simple line-by-line poll (line 1 = question, rest = options)
                opts.append(ln[:100])
            elif in_opts:
                opts.append(ln[:100])
            else:
                q_lines.append(ln)

        question = " ".join(q_lines).strip()[:295]
        opts = [o for o in opts if o][:10]
        if not question or len(opts) < 2:
            continue

        if correct_idx is not None and not (0 <= correct_idx < len(opts)):
            correct_idx = 0

        parsed.append({
            "question": question,
            "options": opts,
            "correct_idx": correct_idx,
            "explanation": explanation[:195],
        })

    return parsed[:25]


# ==============================================================================
# GROQ AI NEET QUIZ GENERATOR (DIRECTLY USES ELISHA'S .env KEYS!)
# ==============================================================================
def generate_ai_quiz_blocking(subject: str, topic: str, count: int, style: str) -> tuple[list[dict[str, Any]], str | None]:
    keys = _load_groq_keys()
    if not keys:
        return [], "No GROQ_API_KEY found in ELISHA's .env."

    style_desc = {
        "standard": "standard crisp NEET NCERT-based single-correct MCQs",
        "statement": "NEET Statement I and Statement II format MCQs (e.g., Both Statement I and II are correct, etc.)",
        "assertion": "NEET Assertion (A) and Reason (R) format MCQs",
        "numerical": "conceptual and crisp numerical calculation NEET MCQs",
        "pyq": "high-yield previous-year NEET exam level conceptual MCQs",
    }.get(style, "NEET NCERT-based MCQs")

    sys_prompt = (
        "You are an expert NEET-UG exam paper setter. Generate strictly valid JSON ONLY (no markdown, no commentary).\n"
        'Return a JSON array of objects, each with keys: "q" (question string, max 240 chars), '
        '"o" (array of exactly 4 concise option strings, each max 90 chars), '
        '"a" (integer 0-3 index of the single correct option), '
        '"e" (crisp explanation max 170 chars).\n'
        "Ensure 100% factual NCERT accuracy. Never repeat questions."
    )
    user_prompt = (
        f"Subject: {subject}\nTopic: {topic}\nQuestion Style: {style_desc}\n"
        f"Generate exactly {count} high-quality NEET MCQs as a pure JSON array."
    )

    models = ["openai/gpt-oss-20b", "llama-3.3-70b-versatile"]
    raw = None
    for key in keys[:4]:
        for model in models:
            payload = json.dumps({
                "model": model,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.65,
                "max_tokens": 3600,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=payload,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "User-Agent": "ElishaQuizStudioPro/1.0",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=35) as resp:
                    body = json.loads(resp.read().decode("utf-8", errors="replace"))
                    txt = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                    if txt.strip():
                        raw = txt.strip()
                        break
            except Exception as exc:
                logger.debug("AI Quiz gen attempt (%s) failed: %s", model, exc)
                continue
        if raw:
            break

    if not raw:
        return [], "Groq AI didn't respond (rate limit / network). Try again in a few seconds."

    # Extract JSON array robustly
    m = re.search(r"\[.*\]", raw, re.S)
    if not m:
        return [], "AI returned unexpected format. Tap Regenerate."
    try:
        arr = json.loads(m.group(0))
    except Exception:
        return [], "Could not parse AI quiz JSON. Tap Regenerate."

    items: list[dict[str, Any]] = []
    for obj in arr:
        if not isinstance(obj, dict):
            continue
        q = str(obj.get("q") or obj.get("question") or "").strip()[:295]
        opts = [str(x).strip()[:100] for x in (obj.get("o") or obj.get("options") or []) if str(x).strip()]
        if not q or len(opts) < 2:
            continue
        try:
            ans = int(obj.get("a") if "a" in obj else obj.get("correct_idx", 0))
        except Exception:
            ans = 0
        if not (0 <= ans < len(opts)):
            ans = 0
        exp = str(obj.get("e") or obj.get("explanation") or "").strip()[:195]
        items.append({"question": q, "options": opts[:4], "correct_idx": ans, "explanation": exp})

    if not items:
        return [], "No valid MCQs produced. Try again."
    return items[:count], None


# ==============================================================================
# LIVE POLL & QUIZ BATCH LAUNCHER + REAL-TIME LEADERBOARD
# ==============================================================================
async def _launch_poll_batch_task(
    bot,
    owner_uid: int,
    *,
    kind: str,
    title: str,
    items: list[dict[str, Any]],
    chat_id: int,
    chat_title: str,
    thread_id: int | None = None,
    timer_sec: int = 30,
    is_anonymous: bool = False,
    allows_multiple: bool = False,
    auto_pin: bool = False,
) -> None:
    session_id = f"mpro_{int(time.time())}_{owner_uid}"
    _BATCH_STOP[session_id] = False
    is_quiz_session = any(it.get("correct_idx") is not None for it in items)

    if is_quiz_session and not is_anonymous:
        _LIVE_SESSIONS[session_id] = {
            "title": title,
            "chat_id": chat_id,
            "thread_id": thread_id,
            "total": len(items),
            "scores": {},
        }

    stop_kb = InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Live Batch", callback_data=f"mpro:stop:{session_id}")]])
    status_msg = await bot.send_message(
        chat_id=owner_uid,
        text=(
            f"🚀 <b>Launching {html.escape(title)}</b>\n"
            f"📍 <b>Target:</b> {html.escape(chat_title)}\n"
            f"📊 <b>Items:</b> 0 / {len(items)}  |  ⏱️ <b>Timer:</b> {timer_sec}s"
        ),
        parse_mode=HTML,
        reply_markup=stop_kb if len(items) > 1 else None,
    )

    # Send sleek announcement header in group for multi-question quizzes
    if len(items) > 1 and is_quiz_session:
        ann = (
            "🎓 <b>ELISHA LIVE QUIZ SESSION</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"📖 <b>{html.escape(title)}</b>\n"
            f"📝 <b>Questions:</b> <code>{len(items)}</code>  |  ⏱️ <b>Timer:</b> <code>{timer_sec}s / Q</code>\n"
            "<blockquote>⚡ Get ready! Polls are starting now — live leaderboard will post at the end.</blockquote>"
        )
        kw_a: dict[str, Any] = {"chat_id": chat_id, "text": ann, "parse_mode": HTML}
        if thread_id:
            kw_a["message_thread_id"] = thread_id
        with contextlib.suppress(Exception):
            ann_msg = await bot.send_message(**kw_a)
            if auto_pin:
                with contextlib.suppress(Exception):
                    await bot.pin_chat_message(chat_id=chat_id, message_id=ann_msg.message_id, disable_notification=True)
        await asyncio.sleep(2.5)

    sent_count = 0
    for idx, it in enumerate(items, start=1):
        if _BATCH_STOP.get(session_id):
            break
        q_prefix = f"[{idx}/{len(items)}] " if len(items) > 1 else ""
        q_text = (q_prefix + it["question"])[:300]
        c_idx = it.get("correct_idx")
        is_quiz = c_idx is not None

        kw: dict[str, Any] = {
            "chat_id": chat_id,
            "question": q_text,
            "options": it["options"],
            "is_anonymous": bool(is_anonymous),
        }
        if thread_id:
            kw["message_thread_id"] = thread_id

        if is_quiz:
            kw["type"] = Poll.QUIZ
            kw["correct_option_id"] = int(c_idx)
            if it.get("explanation"):
                kw["explanation"] = it["explanation"][:200]
            if 5 <= timer_sec <= 600:
                kw["open_period"] = int(timer_sec)
        else:
            kw["type"] = Poll.REGULAR
            kw["allows_multiple_answers"] = bool(allows_multiple)
            if 5 <= timer_sec <= 600:
                kw["open_period"] = int(timer_sec)

        try:
            sent_m = await bot.send_poll(**kw)
            sent_count += 1
            if is_quiz and not is_anonymous and getattr(sent_m, "poll", None):
                _ACTIVE_POLL_MAP[sent_m.poll.id] = {
                    "session_id": session_id,
                    "correct_id": int(c_idx),
                    "q_index": idx,
                }
            if len(items) == 1 and auto_pin:
                with contextlib.suppress(Exception):
                    await bot.pin_chat_message(chat_id=chat_id, message_id=sent_m.message_id, disable_notification=True)
        except RetryAfter as ra:
            await asyncio.sleep(min(int(getattr(ra, "retry_after", 4) or 4) + 1, 20))
            with contextlib.suppress(Exception):
                sent_m = await bot.send_poll(**kw)
                sent_count += 1
        except Exception as exc:
            logger.warning("mpro send_poll failed (%s): %s", chat_id, exc)
            if len(items) == 1:
                await bot.send_message(owner_uid, f"⚠️ Poll send failed: <code>{html.escape(str(exc)[:180])}</code>", parse_mode=HTML)
                break

        # Update owner DM progress
        if len(items) > 1 and (idx == len(items) or idx % 2 == 0 or idx == 1):
            with contextlib.suppress(Exception):
                await status_msg.edit_text(
                    f"🚀 <b>Running: {html.escape(title)}</b>\n"
                    f"📍 <b>Target:</b> {html.escape(chat_title)}\n"
                    f"📊 <b>Sent:</b> <code>{sent_count}/{len(items)}</code>  |  ⏱️ <b>Gap:</b> {timer_sec}s",
                    parse_mode=HTML,
                    reply_markup=stop_kb if idx < len(items) else None,
                )

        if idx < len(items) and not _BATCH_STOP.get(session_id):
            wait_s = max(5, int(timer_sec)) if is_quiz else 2
            for _ in range(wait_s):
                if _BATCH_STOP.get(session_id):
                    break
                await asyncio.sleep(1)

    _log_pro_launch(kind, title, chat_id, chat_title, len(items), sent_count, owner_uid)

    # Wait briefly for last poll answers & post live leaderboard for multi-question non-anonymous quizzes
    if len(items) > 1 and is_quiz_session and not is_anonymous and sent_count > 0:
        if not _BATCH_STOP.get(session_id):
            await asyncio.sleep(min(max(5, timer_sec), 35))
        sess = _LIVE_SESSIONS.pop(session_id, None)
        if sess:
            scores = sorted(sess["scores"].values(), key=lambda x: (-x["ok"], -x["ans"]))
            medals = ["🥇", "🥈", "🥉"]
            lb_lines = [
                "🏆 <b>ELISHA QUIZ LEADERBOARD</b>",
                "━━━━━━━━━━━━━━━━━━",
                f"📖 <b>{html.escape(title)}</b> ({sent_count} Qs)",
                "",
            ]
            if scores:
                for rank_i, sc in enumerate(scores[:15], start=1):
                    m_ic = medals[rank_i - 1] if rank_i <= 3 else f"{rank_i}."
                    acc = (sc["ok"] / sc["ans"] * 100.0) if sc["ans"] else 0.0
                    lb_lines.append(f"{m_ic} <b>{html.escape(sc['name'])}</b> — <code>{sc['ok']}/{sent_count}</code> ({acc:.0f}%)")
            else:
                lb_lines.append("<i>No votes recorded for this round.</i>")
            lb_lines.append("\n— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨")
            kw_lb: dict[str, Any] = {"chat_id": chat_id, "text": "\n".join(lb_lines), "parse_mode": HTML}
            if thread_id:
                kw_lb["message_thread_id"] = thread_id
            with contextlib.suppress(Exception):
                await bot.send_message(**kw_lb)

    stopped_txt = " (Stopped by Owner)" if _BATCH_STOP.pop(session_id, False) else ""
    with contextlib.suppress(Exception):
        await status_msg.edit_text(
            f"✅ <b>Finished: {html.escape(title)}{stopped_txt}</b>\n"
            f"📍 <b>Target:</b> {html.escape(chat_title)}\n"
            f"📊 <b>Delivered:</b> <code>{sent_count}/{len(items)}</code> polls",
            parse_mode=HTML,
        )


async def on_pro_poll_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Track non-anonymous poll answers for Pro Studio live quiz leaderboards."""
    pa = update.poll_answer
    if not pa or not pa.user:
        return
    info = _ACTIVE_POLL_MAP.get(pa.poll_id)
    if not info:
        return
    sess = _LIVE_SESSIONS.get(info["session_id"])
    if not sess:
        return
    uid = int(pa.user.id)
    rec = sess["scores"].setdefault(uid, {"name": pa.user.first_name or pa.user.username or "Scholar", "ok": 0, "ans": 0})
    rec["ans"] += 1
    if info["correct_id"] in (pa.option_ids or []):
        rec["ok"] += 1


# ==============================================================================
# SUB-DASHBOARD SCREENS (INTEL, QUIZ STUDIO, POLL STUDIO, TEMPLATES, GUARDS, GUIDE)
# ==============================================================================
def _scr_intel() -> tuple[str, InlineKeyboardMarkup]:
    snap = collect_live_snapshot_sync()
    up_lines = []
    for u in snap["upcoming_runs"][:4]:
        up_lines.append(f"• {html.escape(u['title'][:38])} — <code>{html.escape(u['at'][:16])}</code>")
    up_block = "\n".join(up_lines) if up_lines else "<i>No upcoming scheduled quizzes.</i>"

    text = (
        "🔎 <b>ELISHA LIVE TELEMETRY &amp; ANALYTICS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<b>🎓 Quiz &amp; Exam Engine</b>\n"
        f"• Saved Quizzes: <code>{snap['quizzes_saved']}</code>  |  Questions DB: <code>{snap['questions_total']}</code>\n"
        f"• Live Runs: <code>{snap['runs_active']}</code>  |  Scheduled: <code>{snap['runs_scheduled']}</code>  |  Completed: <code>{snap['runs_completed']}</code>\n"
        f"• Pro Studio Launches: <code>{snap['pro_launches_total']}</code>\n\n"
        "<b>👥 Audience &amp; Growth</b>\n"
        f"• Approved Groups: <code>{len(snap['approved_groups'])}</code> (Total tracked: <code>{snap['groups_total']}</code>)\n"
        f"• Scholars DM List: <code>{snap['scholars_dm_count']}</code>  |  DM Invite Users: <code>{snap['dm_invite_users']}</code>\n"
        f"• Promo Hub: <code>{snap['promo_campaigns_active']} active / {snap['promo_campaigns_total']}</code>  |  Taps: <code>{snap['promo_taps']}</code>\n\n"
        "<b>🩺 System Health</b>\n"
        f"• Uptime: <code>{snap['uptime']}</code>  |  Python: <code>{platform.python_version()}</code>\n"
        f"• Main DB: <code>{_fmt_bytes(snap['main_db_size'])}</code>  |  Promo DB: <code>{_fmt_bytes(snap['promo_db_size'])}</code>\n"
        f"• Groq AI Keys: <code>{snap['groq_keys']}</code>  |  Telethon: <code>{'Connected' if snap['telethon_live'] else 'Standby'}</code>\n\n"
        f"<b>📅 Upcoming Scheduled Quizzes</b>\n<blockquote>{up_block}</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🏘️ Approved Groups List", callback_data="mpro:groups"),
            InlineKeyboardButton("🗂️ Pro Launch History", callback_data="mpro:runs"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh Telemetry", callback_data="mpro:intel"),
            InlineKeyboardButton("⬅️ Main Menu", callback_data="mpro:home"),
        ],
    ])
    return text, kb


def _scr_groups() -> tuple[str, InlineKeyboardMarkup]:
    snap = collect_live_snapshot_sync()
    groups = snap["approved_groups"]
    lines = [
        f"🏘️ <b>APPROVED GROUPS DIRECTORY ({len(groups)})</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    if not groups:
        lines.append("<i>No approved groups found in DB yet.</i>")
    else:
        for i, g in enumerate(groups[:25], start=1):
            lines.append(f"{i}. <b>{html.escape(g['title'][:38])}</b>\n    └ ID: <code>{g['id']}</code>")
        if len(groups) > 25:
            lines.append(f"\n<i>+{len(groups) - 25} more groups…</i>")
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🎛️ Manage in Owner Cockpit", callback_data="mpro:open_owner_dash"),
        ],
        [
            InlineKeyboardButton("⬅️ Live Telemetry", callback_data="mpro:intel"),
            InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
        ],
    ])
    return "\n".join(lines), kb


def _scr_runs() -> tuple[str, InlineKeyboardMarkup]:
    rec = _recent_pro_launches(10)
    lines = [
        "🗂️ <b>PRO QUIZ &amp; POLL LAUNCH HISTORY</b>",
        "━━━━━━━━━━━━━━━━━━",
    ]
    if not rec:
        lines.append("<i>No Pro Studio launches yet — create one in AI Quiz Studio or Poll Studio!</i>")
    else:
        for r in rec:
            t_s = dt.datetime.fromtimestamp(r["ts"], IST).strftime("%d %b, %I:%M %p")
            badge = "⚡ AI Quiz" if r["kind"] == "ai_quiz" else "📊 Poll"
            lines.append(
                f"• {badge}: <b>{html.escape(r['title'][:34])}</b>\n"
                f"   └ {html.escape(r['target_title'] or '')[:26]} · <code>{r['sent_items']}/{r['total_items']}</code> · {t_s}"
            )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📋 Classic Quiz & Polls", callback_data="menu_quiz_polls"),
            InlineKeyboardButton("◷ Classic Schedules", callback_data="menu_scheduling"),
        ],
        [
            InlineKeyboardButton("⚡ AI Quiz Studio", callback_data="mpro:qstudio"),
            InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
        ],
    ])
    return "\n".join(lines), kb


def _scr_guards() -> tuple[str, InlineKeyboardMarkup]:
    snap = collect_live_snapshot_sync()
    text = (
        "🛡️ <b>ELISHA GUARDS &amp; MODERATION CENTER</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🔇 <b>Total Silence Active Groups:</b> <code>{snap['guards_silence']}</code>\n"
        f"🚫 <b>Sticker Silence Active Groups:</b> <code>{snap['guards_sticker']}</code>\n"
        "🔒 <b>Owner Mute &amp; Chup Guard:</b> <code>ACTIVE (Native UI Re-Mute ON)</code>\n\n"
        "<blockquote>"
        "<b>🗣️ Instant Owner AI Commands (in any group):</b>\n"
        "• <code>Elisha mute @user 10m spam</code>\n"
        "• <code>Elisha chup karo</code> (reply)\n"
        "• <code>Elisha total silence on / off</code>\n"
        "• <code>Elisha sticker band karo / chalu karo</code>\n"
        "• <code>Elisha emergency mute on / off</code>"
        "</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("◉ Group Auto-Delete", callback_data="menu_group_mute"),
            InlineKeyboardButton("🎛️ Full Owner Cockpit", callback_data="mpro:open_owner_dash"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh Status", callback_data="mpro:guards"),
            InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
        ],
    ])
    return text, kb


def _scr_guide() -> tuple[str, InlineKeyboardMarkup]:
    text = (
        "📖 <b>ELISHA PRO — MASTER COMMAND DIRECTORY</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<b>🎓 Quiz &amp; Poll Engines</b>\n"
        "• <code>/menu</code> — Ultra-Pro Live Command Center\n"
        "• <code>/newquiz</code> — Advanced Quiz &amp; Poll Creator\n"
        "• <code>/quizcard</code> — NEET Visual Question Card\n"
        "• <code>/profile</code> — Ultra-Luxury 10-Theme Profile Card\n\n"
        "<b>📣 Growth &amp; Broadcasts (Owner DM)</b>\n"
        "• <code>/promo</code> — Full Scheduled Promo Hub\n"
        "• <code>/blast</code> — Instant Multi-Group Promo Blast\n"
        "• <code>/scholars</code> — 100/Wave Scholars DM Pro + PDF Report\n"
        "• <code>/promostats</code> — DM Invite Analytics &amp; Mode Switch\n\n"
        "<b>🛡️ Moderation &amp; Owner AI</b>\n"
        "• <code>/mute</code>, <code>/chup</code>, <code>/unmute</code>, <code>/ban</code>, <code>/warn</code>\n"
        "• Natural Hinglish: <i>\"Elisha isko 15m mute karo\"</i>, <i>\"Elisha sticker band karo\"</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("❓ Classic Bot Help", callback_data="menu_help"),
            InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
        ]
    ])
    return text, kb


# ==============================================================================
# AI QUIZ STUDIO PRO SCREENS
# ==============================================================================
def _get_ai_draft(uid: int) -> dict[str, Any]:
    return _AI_DRAFT.setdefault(uid, {
        "subject": "Physics",
        "topic": "",
        "count": 10,
        "timer": 30,
        "style": "standard",
        "anonymous": False,
        "auto_pin": False,
        "items": [],
    })


def _scr_ai_studio(uid: int, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    d = _get_ai_draft(uid)
    st_lbl = dict(_STYLES).get(d["style"], d["style"])
    topic_disp = html.escape(d["topic"]) if d["topic"] else "<i>Not set — tap Set Chapter/Topic below</i>"
    gen_cnt = len(d.get("items") or [])

    lines = [
        "⚡ <b>AI QUIZ STUDIO PRO (GROQ NEET ENGINE)</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"📚 <b>Subject:</b> <code>{html.escape(d['subject'])}</code>",
        f"📌 <b>Chapter / Topic:</b> {topic_disp}",
        f"🧠 <b>Style:</b> {st_lbl}",
        f"📝 <b>Questions:</b> <code>{d['count']}</code>  |  ⏱️ <b>Timer:</b> <code>{d['timer']}s</code>",
        f"👤 <b>Mode:</b> <code>{'Anonymous' if d['anonymous'] else 'Public (Live Leaderboard)'}</code>  |  📌 <b>Pin:</b> <code>{'ON' if d['auto_pin'] else 'OFF'}</code>",
    ]
    if gen_cnt:
        lines.append(f"\n✅ <b>Ready Draft:</b> <code>{gen_cnt}</code> generated MCQs ready to preview or launch!")
    if note:
        lines.append(f"\n<blockquote>{note}</blockquote>")

    kb = [
        [
            InlineKeyboardButton(f"📚 Subject: {d['subject']}", callback_data="mpro:ai_subj"),
            InlineKeyboardButton("✏️ Set Chapter/Topic", callback_data="mpro:ai_topic"),
        ],
        [
            InlineKeyboardButton(f"📝 Qty: {d['count']}Q", callback_data="mpro:ai_cnt"),
            InlineKeyboardButton(f"⏱️ Timer: {d['timer']}s", callback_data="mpro:ai_tmr"),
            InlineKeyboardButton("🧠 Style", callback_data="mpro:ai_sty"),
        ],
        [
            InlineKeyboardButton(f"👤 {'Anon' if d['anonymous'] else 'Leaderboard'}", callback_data="mpro:ai_anon"),
            InlineKeyboardButton(f"📌 Pin: {'ON' if d['auto_pin'] else 'OFF'}", callback_data="mpro:ai_pin"),
        ],
        [
            InlineKeyboardButton("✨ Generate AI Quiz Now", callback_data="mpro:ai_gen"),
        ],
    ]
    if gen_cnt:
        kb.append([
            InlineKeyboardButton("👀 Preview Questions", callback_data="mpro:ai_prev"),
            InlineKeyboardButton("🚀 Launch to Group / DM", callback_data="mpro:ai_dest"),
        ])
    kb.append([
        InlineKeyboardButton("🔥 NEET Quick Templates", callback_data="mpro:templates"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def _scr_templates() -> tuple[str, InlineKeyboardMarkup]:
    lines = [
        "🔥 <b>ONE-TAP NEET QUICK QUIZ TEMPLATES</b>",
        "━━━━━━━━━━━━━━━━━━",
        "<i>Pick any high-yield preset to load &amp; auto-generate immediately:</i>",
    ]
    rows = [[InlineKeyboardButton(t["label"], callback_data=f"mpro:tpl:{t['id']}")] for t in _QUICK_TEMPLATES]
    rows.append([
        InlineKeyboardButton("⚡ Custom AI Studio", callback_data="mpro:qstudio"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


# ==============================================================================
# POLL STUDIO PRO SCREENS (SINGLE & BATCH VOTING / QUIZ POLLS)
# ==============================================================================
def _get_poll_draft(uid: int) -> dict[str, Any]:
    return _POLL_DRAFT.setdefault(uid, {
        "title": "Quick Poll",
        "items": [],
        "timer": 0,          # 0 = Open (no auto-close), or 15/30/45/60/300s
        "anonymous": False,
        "multiple": False,
        "auto_pin": False,
    })


def _scr_poll_studio(uid: int, note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    d = _get_poll_draft(uid)
    items = d.get("items") or []
    n_quiz = sum(1 for it in items if it.get("correct_idx") is not None)
    n_vote = len(items) - n_quiz
    tmr_lbl = f"{d['timer']}s" if d["timer"] else "Open"

    lines = [
        "📊 <b>PRO POLL &amp; BATCH QUIZ-POLL STUDIO</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"📦 <b>Loaded Polls:</b> <code>{len(items)}</code>  (Quiz: <code>{n_quiz}</code> · Voting: <code>{n_vote}</code>)",
        f"⏱️ <b>Timer:</b> <code>{tmr_lbl}</code>  |  👤 <b>Privacy:</b> <code>{'Anonymous' if d['anonymous'] else 'Public'}</code>",
        f"☑️ <b>Multi-Answer:</b> <code>{'ON' if d['multiple'] else 'OFF'}</code>  |  📌 <b>Auto-Pin:</b> <code>{'ON' if d['auto_pin'] else 'OFF'}</code>",
    ]
    if items:
        preview_q = html.escape(items[0]["question"][:75])
        lines.append(f"\n📌 <b>First Poll:</b> <i>{preview_q}</i> ({len(items[0]['options'])} options)")
    else:
        lines.append(
            "\n<blockquote>Tap <b>✏️ Paste Poll / Quiz Batch</b> to create 1 voting poll OR paste up to 25 MCQs in one shot!</blockquote>"
        )
    if note:
        lines.append(f"\n<i>{note}</i>")

    kb = [
        [InlineKeyboardButton("✏️ Paste Poll / Quiz Batch", callback_data="mpro:p_paste")],
        [
            InlineKeyboardButton(f"⏱️ Timer: {tmr_lbl}", callback_data="mpro:p_tmr"),
            InlineKeyboardButton(f"👤 {'Anon' if d['anonymous'] else 'Public'}", callback_data="mpro:p_anon"),
        ],
        [
            InlineKeyboardButton(f"☑️ Multi: {'ON' if d['multiple'] else 'OFF'}", callback_data="mpro:p_mul"),
            InlineKeyboardButton(f"📌 Pin: {'ON' if d['auto_pin'] else 'OFF'}", callback_data="mpro:p_pin"),
        ],
    ]
    if items:
        kb.append([
            InlineKeyboardButton("👀 Preview Polls", callback_data="mpro:p_prev"),
            InlineKeyboardButton("🚀 Launch to Group / DM", callback_data="mpro:p_dest"),
        ])
        kb.append([InlineKeyboardButton("🗑️ Clear Loaded Polls", callback_data="mpro:p_clear")])

    kb.append([
        InlineKeyboardButton("📋 Classic Polls Hub", callback_data="menu_quiz_polls"),
        InlineKeyboardButton("🏠 Main Menu", callback_data="mpro:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(kb)


def _scr_pick_destination(src_kind: str) -> tuple[str, InlineKeyboardMarkup]:
    snap = collect_live_snapshot_sync()
    groups = snap["approved_groups"]
    title = "AI Quiz" if src_kind == "ai" else "Poll Batch"
    lines = [
        f"🎯 <b>SELECT TARGET FOR {title.upper()}</b>",
        "━━━━━━━━━━━━━━━━━━",
        "<i>Choose an approved ELISHA group or launch directly in your DM to test:</i>",
    ]
    rows = []
    for g in groups[:18]:
        rows.append([InlineKeyboardButton(f"🏘️ {g['title'][:34]}", callback_data=f"mpro:go:{src_kind}:{g['id']}")])
    rows.append([InlineKeyboardButton("📩 Send to My DM (Test Preview)", callback_data=f"mpro:go:{src_kind}:dm")])
    back_cb = "mpro:qstudio" if src_kind == "ai" else "mpro:pstudio"
    rows.append([InlineKeyboardButton("⬅️ Back to Studio", callback_data=back_cb)])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


# ==============================================================================
# WIZARD MESSAGE HANDLER (ONLY INTERCEPTS WHEN USER IS IN AN ACTIVE mpro STEP!)
# ==============================================================================
async def on_mpro_wizard_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private":
        return
    w = _WIZ.get(user.id)
    if not w:
        return
    if time.time() - w["ts"] > _WIZ_TTL:
        _WIZ.pop(user.id, None)
        return

    text = (msg.text or msg.caption or "").strip()
    if text.startswith("/"):
        _WIZ.pop(user.id, None)
        if text.split()[0].lower().startswith("/cancel"):
            await msg.reply_text("❌ Studio input cancelled.")
            raise ApplicationHandlerStop
        return  # Let other commands execute normally

    step = w["step"]
    if step == "ai_topic":
        if not text:
            await msg.reply_text("⚠️ Please type a chapter or topic name (or /cancel).")
            raise ApplicationHandlerStop
        d = _get_ai_draft(user.id)
        d["topic"] = text[:120]
        _WIZ.pop(user.id, None)
        scr_t, scr_kb = _scr_ai_studio(user.id, f"✅ Topic set to <b>{html.escape(d['topic'])}</b> — tap Generate!")
        await msg.reply_text(scr_t, parse_mode=HTML, reply_markup=scr_kb)
        raise ApplicationHandlerStop

    if step == "poll_paste":
        parsed = parse_poll_or_quiz_batch(text)
        if not parsed:
            await msg.reply_text(
                "⚠️ Couldn't detect a valid poll (need a question + at least 2 options).\n\n"
                "<b>Quick Example:</b>\n"
                "<code>Which chapter next?\nElectrostatics\nOptics\nGenetics\nOrganic Chem</code>\n\n"
                "Try again or send /cancel.",
                parse_mode=HTML,
            )
            raise ApplicationHandlerStop
        d = _get_poll_draft(user.id)
        d["items"] = parsed
        d["title"] = parsed[0]["question"][:42] if len(parsed) == 1 else f"Pro Batch ({len(parsed)} Polls)"
        if any(it.get("correct_idx") is not None for it in parsed) and d["timer"] == 0:
            d["timer"] = 30  # Sensible default timer for quiz polls
        _WIZ.pop(user.id, None)
        scr_t, scr_kb = _scr_poll_studio(user.id, f"✅ Loaded <b>{len(parsed)}</b> poll(s) cleanly! Ready to preview or launch.")
        await msg.reply_text(scr_t, parse_mode=HTML, reply_markup=scr_kb)
        raise ApplicationHandlerStop


# ==============================================================================
# MASTER CALLBACK ROUTER (pattern="^mpro:")
# ==============================================================================
async def _safe_edit(q, text: str, kb: InlineKeyboardMarkup | None):
    try:
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            with contextlib.suppress(Exception):
                await q.message.reply_text(text, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def on_mpro_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    data = q.data or ""
    parts = data.split(":")
    act = parts[1] if len(parts) > 1 else ""
    uid = user.id
    is_owner = uid in OWNER_IDS

    # Owner-only actions guard
    if act in ("open_promo", "open_scholars", "open_owner_dash", "guards") and not is_owner:
        await q.answer("Owner only.", show_alert=True)
        return

    if act == "wcancel":
        _WIZ.pop(uid, None)
        await q.answer("Cancelled")
        with contextlib.suppress(Exception):
            await q.message.delete()
        return

    if act == "home":
        _WIZ.pop(uid, None)
        await q.answer("Refreshed ✨")
        snap = await asyncio.to_thread(collect_live_snapshot_sync)
        await _safe_edit(q, build_pro_menu_text(is_owner, snap), build_pro_menu_keyboard(is_owner))
        return

    if act == "intel":
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_intel)
        await _safe_edit(q, t, kb)
        return

    if act == "groups":
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_groups)
        await _safe_edit(q, t, kb)
        return

    if act == "runs":
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_runs)
        await _safe_edit(q, t, kb)
        return

    if act == "guards":
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_guards)
        await _safe_edit(q, t, kb)
        return

    if act == "guide":
        await q.answer()
        t, kb = _scr_guide()
        await _safe_edit(q, t, kb)
        return

    # ── Direct 1-Tap Bridges to Promo Hub, Scholars DM Pro & Owner Cockpit ────
    if act == "open_promo":
        await q.answer()
        try:
            from app.handlers import promo_hub as ph
            await ph._refresh_elisha_groups_async()
            t, kb = ph.scr_list()
            await _safe_edit(q, t, kb)
        except Exception as exc:
            await q.answer(f"Promo Hub unavailable: {exc}", show_alert=True)
        return

    if act == "open_scholars":
        await q.answer()
        try:
            from app.handlers import scholars_promo as sp
            recs = sp._read_recipients()
            if not recs:
                await q.answer("No registered Scholars DM recipients yet.", show_alert=True)
                return
            t, kb = sp._render_dm_control_panel(recs)
            await _safe_edit(q, t, kb)
        except Exception as exc:
            await q.answer(f"Scholars DM unavailable: {exc}", show_alert=True)
        return

    if act == "open_owner_dash":
        await q.answer()
        try:
            from app import owner_dashboard as od
            for fn_name in ("_render_home", "render_home", "build_home"):
                fn = getattr(od, fn_name, None)
                if callable(fn):
                    res = fn()
                    if asyncio.iscoroutine(res):
                        res = await res
                    if isinstance(res, tuple) and len(res) == 2:
                        await _safe_edit(q, res[0], res[1])
                        return
            await q.message.reply_text("🎛️ Owner Cockpit command: send <code>/owner</code> or <code>/dashboard</code> in DM.", parse_mode=HTML)
        except Exception as exc:
            await q.answer(f"Owner Cockpit bridge error: {exc}", show_alert=True)
        return

    # ── AI Quiz Studio Pro ────────────────────────────────────────────────────
    if act == "qstudio":
        await q.answer()
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "templates":
        await q.answer()
        t, kb = _scr_templates()
        await _safe_edit(q, t, kb)
        return

    if act == "tpl":
        tpl_id = parts[2] if len(parts) > 2 else ""
        tpl = next((x for x in _QUICK_TEMPLATES if x["id"] == tpl_id), None)
        if not tpl:
            await q.answer("Template not found.")
            return
        d = _get_ai_draft(uid)
        d.update({
            "subject": tpl["subject"],
            "topic": tpl["topic"],
            "count": tpl["count"],
            "timer": tpl["timer"],
            "style": tpl["style"],
            "items": [],
        })
        await q.answer("Template loaded! Generating via Groq AI…")
        await _safe_edit(
            q,
            f"⚡ <b>Generating {tpl['count']} NEET MCQs…</b>\n"
            f"📚 {html.escape(tpl['subject'])} — <i>{html.escape(tpl['topic'])}</i>\n\n"
            "<i>Please wait 5–12 seconds…</i>",
            None,
        )
        items, err = await asyncio.to_thread(generate_ai_quiz_blocking, d["subject"], d["topic"], d["count"], d["style"])
        if err:
            t, kb = _scr_ai_studio(uid, f"⚠️ {html.escape(err)}")
            await _safe_edit(q, t, kb)
            return
        d["items"] = items
        t, kb = _scr_ai_studio(uid, f"🎉 Generated <b>{len(items)}</b> NEET MCQs! Tap Preview or Launch.")
        await _safe_edit(q, t, kb)
        return

    if act == "ai_subj":
        d = _get_ai_draft(uid)
        idx = (_SUBJECTS.index(d["subject"]) + 1) % len(_SUBJECTS) if d["subject"] in _SUBJECTS else 0
        d["subject"] = _SUBJECTS[idx]
        await q.answer(f"Subject: {d['subject']}")
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_cnt":
        d = _get_ai_draft(uid)
        presets = [5, 10, 15, 20, 30]
        d["count"] = presets[(presets.index(d["count"]) + 1) % len(presets)] if d["count"] in presets else 10
        await q.answer(f"Questions: {d['count']}")
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_tmr":
        d = _get_ai_draft(uid)
        presets = [15, 20, 30, 45, 60]
        d["timer"] = presets[(presets.index(d["timer"]) + 1) % len(presets)] if d["timer"] in presets else 30
        await q.answer(f"Timer: {d['timer']}s")
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_sty":
        d = _get_ai_draft(uid)
        keys = [k for k, _ in _STYLES]
        d["style"] = keys[(keys.index(d["style"]) + 1) % len(keys)] if d["style"] in keys else "standard"
        await q.answer(f"Style: {dict(_STYLES)[d['style']]}")
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_anon":
        d = _get_ai_draft(uid)
        d["anonymous"] = not d["anonymous"]
        await q.answer("Anonymous" if d["anonymous"] else "Public Leaderboard")
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_pin":
        d = _get_ai_draft(uid)
        d["auto_pin"] = not d["auto_pin"]
        await q.answer("Auto-Pin " + ("ON" if d["auto_pin"] else "OFF"))
        t, kb = _scr_ai_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "ai_topic":
        await q.answer()
        _WIZ[uid] = {"step": "ai_topic", "ts": time.time()}
        await context.bot.send_message(
            chat_id=uid,
            text=(
                "✏️ <b>Enter Chapter or Topic for AI Quiz:</b>\n"
                "<i>Example:</i> <code>Electrostatics &amp; Capacitors</code> or <code>Human Reproduction NCERT</code>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel", callback_data="mpro:wcancel")]]),
        )
        return

    if act == "ai_gen":
        d = _get_ai_draft(uid)
        topic = d.get("topic") or f"High-Yield {d['subject']} NEET NCERT"
        d["topic"] = topic
        await q.answer("Generating via Groq AI…")
        await _safe_edit(
            q,
            f"⚡ <b>Generating {d['count']} {html.escape(d['subject'])} MCQs…</b>\n"
            f"📌 <i>{html.escape(topic)}</i>\n\n"
            "<i>Building accurate options &amp; explanations (5–12s)…</i>",
            None,
        )
        items, err = await asyncio.to_thread(generate_ai_quiz_blocking, d["subject"], topic, d["count"], d["style"])
        if err:
            t, kb = _scr_ai_studio(uid, f"⚠️ {html.escape(err)}")
            await _safe_edit(q, t, kb)
            return
        d["items"] = items
        t, kb = _scr_ai_studio(uid, f"🎉 <b>{len(items)} NEET MCQs ready!</b> Tap Preview or Launch.")
        await _safe_edit(q, t, kb)
        return

    if act == "ai_prev":
        d = _get_ai_draft(uid)
        items = d.get("items") or []
        if not items:
            await q.answer("Generate a quiz first.", show_alert=True)
            return
        await q.answer()
        lines = [f"👀 <b>AI QUIZ PREVIEW ({len(items)} Qs)</b>", "━━━━━━━━━━━━━━━━━━"]
        letters = "ABCD"
        for i, it in enumerate(items[:5], start=1):
            ans_l = letters[it["correct_idx"]] if it["correct_idx"] is not None and it["correct_idx"] < 4 else "?"
            lines.append(f"<b>Q{i}.</b> {html.escape(it['question'][:140])}\n   ✅ Ans: <b>{ans_l})</b> {html.escape(it['options'][it['correct_idx']][:70])}")
        if len(items) > 5:
            lines.append(f"\n<i>+{len(items) - 5} more questions ready to launch…</i>")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🚀 Launch to Group / DM", callback_data="mpro:ai_dest")],
            [
                InlineKeyboardButton("🔄 Regenerate", callback_data="mpro:ai_gen"),
                InlineKeyboardButton("⬅️ Back to Studio", callback_data="mpro:qstudio"),
            ],
        ])
        await _safe_edit(q, "\n".join(lines), kb)
        return

    if act == "ai_dest":
        d = _get_ai_draft(uid)
        if not d.get("items"):
            await q.answer("Generate a quiz first.", show_alert=True)
            return
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_pick_destination, "ai")
        await _safe_edit(q, t, kb)
        return

    # ── Poll Studio Pro ───────────────────────────────────────────────────────
    if act == "pstudio":
        await q.answer()
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_paste":
        await q.answer()
        _WIZ[uid] = {"step": "poll_paste", "ts": time.time()}
        await context.bot.send_message(
            chat_id=uid,
            text=(
                "✏️ <b>Paste 1 Poll OR a Batch of up to 25 Quiz Polls:</b>\n\n"
                "<b>Voting Poll Example:</b>\n"
                "<code>Tonight's NEET quiz subject?\nPhysics\nChemistry\nBiology\nMixed Grand Test</code>\n\n"
                "<b>Quiz Poll Example (add Answer &amp; Note):</b>\n"
                "<code>Q1: SI unit of electric flux?\nA) N m^2 / C\nB) N / C\nC) J / C\nD) V / m\nAnswer: A\nExplanation: Flux = E * A.</code>"
            ),
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("✖️ Cancel", callback_data="mpro:wcancel")]]),
        )
        return

    if act == "p_tmr":
        d = _get_poll_draft(uid)
        presets = [0, 15, 30, 45, 60, 300]
        d["timer"] = presets[(presets.index(d["timer"]) + 1) % len(presets)] if d["timer"] in presets else 30
        await q.answer(f"Timer: {d['timer']}s" if d["timer"] else "Timer: Open")
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_anon":
        d = _get_poll_draft(uid)
        d["anonymous"] = not d["anonymous"]
        await q.answer("Anonymous" if d["anonymous"] else "Public")
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_mul":
        d = _get_poll_draft(uid)
        d["multiple"] = not d["multiple"]
        await q.answer("Multiple answers " + ("ON" if d["multiple"] else "OFF"))
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_pin":
        d = _get_poll_draft(uid)
        d["auto_pin"] = not d["auto_pin"]
        await q.answer("Auto-Pin " + ("ON" if d["auto_pin"] else "OFF"))
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_clear":
        d = _get_poll_draft(uid)
        d["items"] = []
        await q.answer("Cleared!")
        t, kb = _scr_poll_studio(uid)
        await _safe_edit(q, t, kb)
        return

    if act == "p_prev":
        d = _get_poll_draft(uid)
        items = d.get("items") or []
        if not items:
            await q.answer("Paste a poll first.", show_alert=True)
            return
        await q.answer()
        lines = [f"👀 <b>POLL PREVIEW ({len(items)} item(s))</b>", "━━━━━━━━━━━━━━━━━━"]
        for i, it in enumerate(items[:6], start=1):
            kind = "🎯 Quiz" if it.get("correct_idx") is not None else "🗳️ Vote"
            lines.append(f"<b>{i}. [{kind}]</b> {html.escape(it['question'][:120])}\n   └ Options: {len(it['options'])}")
        if len(items) > 6:
            lines.append(f"\n<i>+{len(items) - 6} more polls…</i>")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🚀 Launch to Group / DM", callback_data="mpro:p_dest")],
            [InlineKeyboardButton("⬅️ Back to Poll Studio", callback_data="mpro:pstudio")],
        ])
        await _safe_edit(q, "\n".join(lines), kb)
        return

    if act == "p_dest":
        d = _get_poll_draft(uid)
        if not d.get("items"):
            await q.answer("Paste a poll first.", show_alert=True)
            return
        await q.answer()
        t, kb = await asyncio.to_thread(_scr_pick_destination, "poll")
        await _safe_edit(q, t, kb)
        return

    # ── Launch Execution (mpro:go:<ai|poll>:<chat_id|dm>) ─────────────────────
    if act == "go":
        src_kind = parts[2] if len(parts) > 2 else "ai"
        dest_raw = parts[3] if len(parts) > 3 else "dm"
        if dest_raw == "dm":
            target_cid = uid
            target_title = "Owner DM (Preview)"
        else:
            try:
                target_cid = int(dest_raw)
            except ValueError:
                await q.answer("Invalid target.", show_alert=True)
                return
            snap = await asyncio.to_thread(collect_live_snapshot_sync)
            gmap = {g["id"]: g["title"] for g in snap["approved_groups"]}
            target_title = gmap.get(target_cid, str(target_cid))

        if src_kind == "ai":
            d = _get_ai_draft(uid)
            items = list(d.get("items") or [])
            if not items:
                await q.answer("No AI quiz items loaded.", show_alert=True)
                return
            title = f"{d['subject']}: {d['topic']}"[:64]
            await q.answer("Launching AI Quiz! 🚀")
            context.application.create_task(
                _launch_poll_batch_task(
                    context.bot,
                    uid,
                    kind="ai_quiz",
                    title=title,
                    items=items,
                    chat_id=target_cid,
                    chat_title=target_title,
                    timer_sec=int(d.get("timer") or 30),
                    is_anonymous=bool(d.get("anonymous", False)),
                    auto_pin=bool(d.get("auto_pin", False)),
                )
            )
            return
        else:
            d = _get_poll_draft(uid)
            items = list(d.get("items") or [])
            if not items:
                await q.answer("No polls loaded.", show_alert=True)
                return
            await q.answer("Launching Poll(s)! 🚀")
            context.application.create_task(
                _launch_poll_batch_task(
                    context.bot,
                    uid,
                    kind="poll",
                    title=str(d.get("title") or "Pro Poll"),
                    items=items,
                    chat_id=target_cid,
                    chat_title=target_title,
                    timer_sec=int(d.get("timer") or 0),
                    is_anonymous=bool(d.get("anonymous", False)),
                    allows_multiple=bool(d.get("multiple", False)),
                    auto_pin=bool(d.get("auto_pin", False)),
                )
            )
            return

    if act == "stop":
        sid = parts[2] if len(parts) > 2 else ""
        if sid in _BATCH_STOP:
            _BATCH_STOP[sid] = True
            await q.answer("Stopping live batch after current poll…")
        else:
            await q.answer("Already finished.")
        return

    await q.answer()


# ==============================================================================
# SAFE NON-CONFLICTING INSTALLER FOR bot.py
# ==============================================================================
def _pick_free_group(app, preferred: int, step: int = 1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    wiz_grp = _pick_free_group(app, preferred=-22, step=-1)
    cb_grp = _pick_free_group(app, preferred=35, step=1)
    pa_grp = _pick_free_group(app, preferred=36, step=1)

    app.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_mpro_wizard_message),
        group=wiz_grp,
    )
    app.add_handler(CallbackQueryHandler(on_mpro_callback, pattern=r"^mpro:"), group=cb_grp)
    app.add_handler(PollAnswerHandler(on_pro_poll_answer), group=pa_grp)
    print(f"✅ ELISHA Ultra-Pro /menu & Quiz/Poll Studio registered (wiz={wiz_grp}, cb={cb_grp}, poll_ans={pa_grp})", flush=True)


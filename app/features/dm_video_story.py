# -*- coding: utf-8 -*-
"""ELISHA DM 7-Day Video Story Reels Engine (v99.1).

Replaces old text-only Subah & Raat series with a 7-Day Short-Reel Video Story system:
- Owner uploads either 1 LONG video (auto-edited & sliced into 7 crisp reel episodes via low-RAM FFmpeg)
  OR individual SHORT clips (Day 1..7) directly in DM via /videostory.
- Every episode carries a short, engaging BILINGUAL caption (Hinglish + English BOTH).
- Zero disk bloat & fast 724+ delivery: caches permanent Telegram `file_id` in isolated
  `data/dm_video_stories.db` (auto-synced by `sync_state.py`) and immediately cleans temp files.
- Smart New-User Catch-Up: on Day 2..7 broadcasts, any new user (or user who missed earlier days)
  automatically gets a `▶️ Shuru se dekhe (Day 1)` inline button right below the video to binge-watch
  from Day 1 -> Day 2 -> ... up to the latest published day!
- Strictly respects Sole Owner Lock via `app.config.owners.is_owner_user`.
"""
from __future__ import annotations

import asyncio
import gc
import html
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import get_owner_ids, is_owner_user
from app.services.ai_provider_router import ask_ai

logger = logging.getLogger("elisha.dm_video_story")

IST = timezone(timedelta(hours=5, minutes=30))
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
VS_DB_PATH = DATA_DIR / "dm_video_stories.db"
DM_DB_PATH = DATA_DIR / "dm_engagement.db"

_BOOT_TS = time.time()

VS_DEFAULT_SETTINGS: dict[str, str] = {
    "auto_enabled": "1",
    "auto_time": "21:00",            # 9:00 PM IST default
    "broadcast_scope": "dm_only",    # dm_only | all_known
    "reel_clip_mode": "auto_short",  # auto_short (<=45s) | short_60 (<=60s) | full_equal (exact 7-split)
    "short_auto_trim": "0",          # 0 = keep short clips as-is | 1 = auto-trim clips >45s
    "start_btn_mode": "new_only",    # new_only (new/missed users) | all_users (always show on Day 2..7)
    "total_days": "7",
}

REEL_MODE_LABELS: dict[str, tuple[str, int]] = {
    "auto_short": ("✂️ Short Reels (≤45s/day)", 45),
    "short_60": ("🎞️ Medium Reels (≤60s/day)", 60),
    "full_equal": ("🎬 Full Video (Equal 7 Parts)", 0),
}

_VS_BC_STATE: dict[str, Any] = {
    "running": False,
    "cancel": False,
    "task": None,
    "story_id": 0,
    "day_num": 0,
    "sent": 0,
    "blocked": 0,
    "failed": 0,
    "total": 0,
}
_VS_SCHED_STATE: dict[str, Any] = {
    "mode": "not_started",
    "last_tick_ts": 0.0,
    "ticks": 0,
    "last_error": "",
    "loop_task": None,
}
_VS_OWNER_STATE: dict[int, dict[str, Any]] = {}
_VS_AUTO_SENT_MEM: set[str] = set()
_VS_EDIT_LOCK = asyncio.Lock()

FALLBACK_DAY_CAPTIONS: list[tuple[str, str, str]] = [
    (
        "The Beginning",
        "Har badi kahani ek aise mod se shuru hoti hai jahan sab badal jaata hai. Aaj se shuru ho raha hai 7-day reel safar — bilkul miss mat karna!",
        "Every unforgettable story begins at a single turning point. Day 1 of our 7-day reel series starts right here — watch closely!",
    ),
    (
        "The First Twist",
        "Kal jo dekha woh sirf shuruaat thi... aaj kahani me pehla asli twist aane wala hai. Dekho aage kya hua!",
        "What you saw yesterday was only the surface. Today brings the very first twist that changes everything.",
    ),
    (
        "Deeper Into It",
        "Ab raaz dheere-dheere khulne lage hain aur tension badh rahi hai. Kya tumne yeh clue notice kiya?",
        "The mystery deepens and the stakes just got real. Watch carefully — did you catch that hidden detail?",
    ),
    (
        "The Turning Point",
        "Kahani ke beechon-beech ek aisa faisla jo sab kuch palat dega. Halfway mark par sabse zabardast scene!",
        "Right at the halfway mark, one unexpected move flips the entire story upside down. Don't blink!",
    ),
    (
        "Rising Tension",
        "Ab peeche hatne ka koi raasta nahi bacha. Har second ke saath kahani aur tez hoti ja rahi hai!",
        "There is no turning back now. With every passing second, the tension climbs closer to the edge.",
    ),
    (
        "Before The Finale",
        "Climax se theek pehle ka sabse bada jhatka! Kal hai grand finale — aaj ka part poora zaroor dekho.",
        "One last shock right before tomorrow's grand finale. Everything has been leading up to this moment.",
    ),
    (
        "Grand Finale",
        "7 din ka safar aaj apne zabardast anjaam par pahunch gaya! Kaisi lagi poori story? Reply karke zaroor batana!",
        "Seven days of suspense come together in today's grand finale. How did you like the ending? Reply and tell us!",
    ),
]


# ============================================================
# TIME, CLOUD SYNC & DB HELPERS
# ============================================================

def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist_str() -> str:
    return now_ist().strftime("%Y-%m-%d")


def format_ist_short_date(dt: datetime | None = None) -> str:
    return (dt or now_ist()).strftime("%a, %d %b")


def format_ist_12h(hm_or_dt: str | datetime | None = None) -> str:
    if isinstance(hm_or_dt, datetime):
        return hm_or_dt.strftime("%I:%M %p").lstrip("0")
    if isinstance(hm_or_dt, str) and ":" in hm_or_dt:
        try:
            parts = hm_or_dt.strip().split(":")
            hh = int(parts[0]) % 24
            mm = int(parts[1]) % 60
            ampm = "AM" if hh < 12 else "PM"
            h12 = hh % 12 or 12
            return f"{h12}:{mm:02d} {ampm}"
        except Exception:
            return hm_or_dt
    return now_ist().strftime("%I:%M %p").lstrip("0")


def normalize_hm_24h(raw: str, fallback: str = "21:00") -> str:
    s = (raw or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    return fallback


def parse_time_to_24h(text: str) -> str | None:
    s = (text or "").strip().upper()
    m12 = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", s)
    if m12:
        hh = int(m12.group(1))
        mm = int(m12.group(2) or 0)
        ap = m12.group(3)
        if not (1 <= hh <= 12 and 0 <= mm <= 59):
            return None
        hh = (0 if hh == 12 else hh) if ap == "AM" else (12 if hh == 12 else hh + 12)
        return f"{hh:02d}:{mm:02d}"
    m24 = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m24:
        hh, mm = int(m24.group(1)), int(m24.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            return f"{hh:02d}:{mm:02d}"
    return None


def _is_exact_minute_allowed(target_hm: str, now_dt: datetime) -> bool:
    if (time.time() - _BOOT_TS) < 45.0:
        return False
    return now_dt.strftime("%H:%M") == target_hm


def _trigger_cloud_sync_bg(reason: str = "dm_video_story") -> None:
    try:
        import sync_state as _ss
        if hasattr(_ss, "request_instant_sync"):
            _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect_vs() -> sqlite3.Connection:
    con = sqlite3.connect(str(VS_DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=NORMAL;")
    return con


def _connect_dm() -> sqlite3.Connection:
    con = sqlite3.connect(str(DM_DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    return con


def init_vs_db() -> None:
    VS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect_vs() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS vs_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS vs_stories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                premise TEXT DEFAULT '',
                total_days INTEGER DEFAULT 7,
                current_day INTEGER DEFAULT 0,
                status TEXT DEFAULT 'draft',
                source_mode TEXT DEFAULT 'long_split',
                created_ts REAL DEFAULT 0,
                started_date TEXT DEFAULT '',
                last_sent_date TEXT DEFAULT '',
                completed_ts REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS vs_episodes (
                story_id INTEGER NOT NULL,
                day_num INTEGER NOT NULL,
                file_id TEXT NOT NULL,
                duration_sec INTEGER DEFAULT 0,
                hook_title TEXT DEFAULT '',
                caption_hinglish TEXT NOT NULL,
                caption_english TEXT NOT NULL,
                status TEXT DEFAULT 'ready',
                sent_date TEXT DEFAULT '',
                sent_count INTEGER DEFAULT 0,
                blocked_count INTEGER DEFAULT 0,
                failed_count INTEGER DEFAULT 0,
                sent_ts REAL DEFAULT 0,
                PRIMARY KEY (story_id, day_num)
            );

            CREATE TABLE IF NOT EXISTS vs_deliveries (
                story_id INTEGER NOT NULL,
                day_num INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                message_id INTEGER DEFAULT 0,
                sent_ts REAL DEFAULT 0,
                via TEXT DEFAULT 'broadcast',
                PRIMARY KEY (story_id, day_num, user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_vs_del_story_user ON vs_deliveries(story_id, user_id, day_num);
            CREATE INDEX IF NOT EXISTS idx_vs_del_story_day ON vs_deliveries(story_id, day_num, status);
            """
        )
        for k, v in VS_DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO vs_settings(key, value) VALUES (?, ?)", (k, v))
        con.commit()


def cancel_legacy_subah_raat_once() -> None:
    """Idempotently disable old text Subah & Raat auto-series in dm_engagement.db once."""
    if not DM_DB_PATH.is_file():
        return
    try:
        with _connect_dm() as con:
            row = con.execute(
                "SELECT value FROM settings WHERE key='v99_subah_raat_cancelled'"
            ).fetchone()
            if row and str(row["value"]) == "1":
                return
            con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('auto_subah_enabled', '0')")
            con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('auto_sawaal_enabled', '0')")
            con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('v99_subah_raat_cancelled', '1')")
            con.commit()
        logger.info("Legacy Subah & Raat text series cancelled for Video Story Reels v99.1.")
    except Exception:
        logger.exception("Non-fatal warning cancelling legacy Subah & Raat settings")


def get_vs_setting(key: str) -> str:
    with _connect_vs() as con:
        row = con.execute("SELECT value FROM vs_settings WHERE key=?", (key,)).fetchone()
        if row:
            return str(row["value"])
    return VS_DEFAULT_SETTINGS.get(key, "")


def set_vs_setting(key: str, value: str) -> None:
    with _connect_vs() as con:
        con.execute("INSERT OR REPLACE INTO vs_settings(key, value) VALUES (?, ?)", (key, str(value)))
        con.commit()
    _trigger_cloud_sync_bg("vs_setting")


def get_vs_bool(key: str) -> bool:
    return get_vs_setting(key).strip().lower() in ("1", "true", "yes", "on")


# ============================================================
# STORY & EPISODE CRUD
# ============================================================

def create_story(title: str, premise: str = "", source_mode: str = "long_split", total_days: int = 7) -> int:
    with _connect_vs() as con:
        cur = con.execute(
            """
            INSERT INTO vs_stories(title, premise, total_days, current_day, status, source_mode, created_ts)
            VALUES (?, ?, ?, 0, 'draft', ?, ?)
            """,
            (title.strip()[:90] or "Untitled Story", premise.strip()[:400], int(total_days), source_mode, time.time()),
        )
        sid = int(cur.lastrowid)
        con.commit()
    _trigger_cloud_sync_bg("vs_create_story")
    return sid


def get_story(story_id: int) -> dict[str, Any] | None:
    with _connect_vs() as con:
        row = con.execute("SELECT * FROM vs_stories WHERE id=?", (int(story_id),)).fetchone()
        return dict(row) if row else None


def get_active_story() -> dict[str, Any] | None:
    with _connect_vs() as con:
        row = con.execute(
            "SELECT * FROM vs_stories WHERE status='active' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def list_stories(limit: int = 12) -> list[dict[str, Any]]:
    with _connect_vs() as con:
        rows = con.execute(
            """
            SELECT * FROM vs_stories
            ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'queued' THEN 1 WHEN 'draft' THEN 2 WHEN 'paused' THEN 3 ELSE 4 END, id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            ep_cnt = con.execute("SELECT COUNT(*) AS c FROM vs_episodes WHERE story_id=?", (d["id"],)).fetchone()
            d["episodes_ready"] = int(ep_cnt["c"] or 0) if ep_cnt else 0
            out.append(d)
        return out


def upsert_episode(
    story_id: int,
    day_num: int,
    file_id: str,
    caption_hinglish: str,
    caption_english: str,
    hook_title: str = "",
    duration_sec: int = 0,
) -> None:
    with _connect_vs() as con:
        existing = con.execute(
            "SELECT 1 FROM vs_episodes WHERE story_id=? AND day_num=?",
            (int(story_id), int(day_num)),
        ).fetchone()
        if existing:
            con.execute(
                """
                UPDATE vs_episodes
                SET file_id=?, duration_sec=?, hook_title=?, caption_hinglish=?, caption_english=?
                WHERE story_id=? AND day_num=?
                """,
                (
                    file_id,
                    int(duration_sec),
                    hook_title.strip()[:80],
                    caption_hinglish.strip()[:380],
                    caption_english.strip()[:380],
                    int(story_id),
                    int(day_num),
                ),
            )
        else:
            con.execute(
                """
                INSERT INTO vs_episodes(story_id, day_num, file_id, duration_sec, hook_title, caption_hinglish, caption_english, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'ready')
                """,
                (
                    int(story_id),
                    int(day_num),
                    file_id,
                    int(duration_sec),
                    hook_title.strip()[:80],
                    caption_hinglish.strip()[:380],
                    caption_english.strip()[:380],
                ),
            )
        con.commit()
    _trigger_cloud_sync_bg("vs_upsert_ep")


def update_episode_captions(story_id: int, day_num: int, hook_title: str, cap_hi: str, cap_en: str) -> None:
    with _connect_vs() as con:
        con.execute(
            """
            UPDATE vs_episodes
            SET hook_title=?, caption_hinglish=?, caption_english=?
            WHERE story_id=? AND day_num=?
            """,
            (hook_title.strip()[:80], cap_hi.strip()[:380], cap_en.strip()[:380], int(story_id), int(day_num)),
        )
        con.commit()
    _trigger_cloud_sync_bg("vs_edit_cap")


def get_episode(story_id: int, day_num: int) -> dict[str, Any] | None:
    with _connect_vs() as con:
        row = con.execute(
            "SELECT * FROM vs_episodes WHERE story_id=? AND day_num=?",
            (int(story_id), int(day_num)),
        ).fetchone()
        return dict(row) if row else None


def get_story_episodes(story_id: int) -> list[dict[str, Any]]:
    with _connect_vs() as con:
        rows = con.execute(
            "SELECT * FROM vs_episodes WHERE story_id=? ORDER BY day_num ASC",
            (int(story_id),),
        ).fetchall()
        return [dict(r) for r in rows]


def activate_story(story_id: int) -> None:
    with _connect_vs() as con:
        con.execute("UPDATE vs_stories SET status='queued' WHERE status='active' AND id<>?", (int(story_id),))
        con.execute("UPDATE vs_stories SET status='active' WHERE id=?", (int(story_id),))
        con.commit()
    _trigger_cloud_sync_bg("vs_activate")


def set_story_status(story_id: int, status: str) -> None:
    with _connect_vs() as con:
        con.execute("UPDATE vs_stories SET status=? WHERE id=?", (status, int(story_id)))
        con.commit()
    _trigger_cloud_sync_bg("vs_status")


def delete_story(story_id: int) -> None:
    with _connect_vs() as con:
        con.execute("DELETE FROM vs_deliveries WHERE story_id=?", (int(story_id),))
        con.execute("DELETE FROM vs_episodes WHERE story_id=?", (int(story_id),))
        con.execute("DELETE FROM vs_stories WHERE id=?", (int(story_id),))
        con.commit()
    _trigger_cloud_sync_bg("vs_delete")


# ============================================================
# BILINGUAL CAPTION GENERATOR (HINGLISH + ENGLISH BOTH)
# ============================================================

def _strip_devanagari(text: str) -> str:
    return re.sub(r"[\u0900-\u097F]+", "", text or "").strip()


def _extract_json_payload(raw: str) -> Any:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", s)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def _build_7day_fallback_captions(title: str, total_days: int = 7) -> list[dict[str, str]]:
    out = []
    for d in range(1, total_days + 1):
        idx = min(d - 1, len(FALLBACK_DAY_CAPTIONS) - 1)
        hk, hi, en = FALLBACK_DAY_CAPTIONS[idx]
        out.append({"day": d, "hook": hk, "hinglish": hi, "english": en})
    return out


async def generate_bilingual_7day_captions(
    title: str,
    premise: str = "",
    total_days: int = 7,
) -> list[dict[str, str]]:
    """Generate crisp, gripping 7-day reel captions in BOTH Hinglish & English."""
    prompt = (
        f"Create a {total_days}-day short video reel mini-series caption pack for Telegram DM.\n"
        f"Story Title: {title}\n"
        f"Story Theme/Details: {premise or 'An intriguing, high-retention 7-part mini video story with daily cliffhangers.'}\n\n"
        f"Return ONLY raw JSON array of {total_days} objects with exact keys:\n"
        '[{"day": 1, "hook": "2-4 word episode title", "hinglish": "1-2 short punchy Roman Hinglish lines (16-28 words)", "english": "1-2 short punchy English lines (16-28 words)"}]\n\n'
        "STRICT RULES:\n"
        "- Roman Hinglish ONLY (NO Devanagari script).\n"
        "- Short, thrilling, reel-style, curious hook — NO preachy gyaan, NO markdown (** or _).\n"
        "- Day 1 = strong opening hook; Days 2-6 = rising suspense/cliffhanger; Day 7 = satisfying finale.\n"
        "- Output ONLY valid JSON array."
    )

    def _call() -> str:
        res = ask_ai(
            prompt,
            system_prompt="You are a viral short-reel story copywriter fluent in natural Indian Roman Hinglish and crisp English. Output strictly valid JSON.",
            max_completion_tokens=1100,
            temperature=0.8,
        )
        return str(res[0] or "") if isinstance(res, tuple) else str(res or "")

    try:
        raw = await asyncio.wait_for(asyncio.to_thread(_call), timeout=22.0)
        parsed = _extract_json_payload(raw)
        if isinstance(parsed, dict):
            parsed = parsed.get("episodes") or parsed.get("days") or []
        if isinstance(parsed, list) and len(parsed) >= total_days:
            cleaned: list[dict[str, str]] = []
            for d in range(1, total_days + 1):
                item = parsed[d - 1] if isinstance(parsed[d - 1], dict) else {}
                fb = FALLBACK_DAY_CAPTIONS[min(d - 1, len(FALLBACK_DAY_CAPTIONS) - 1)]
                hk = _strip_devanagari(str(item.get("hook") or fb[0]))[:65] or fb[0]
                hi = _strip_devanagari(str(item.get("hinglish") or fb[1]))[:280] or fb[1]
                en = _strip_devanagari(str(item.get("english") or fb[2]))[:280] or fb[2]
                cleaned.append({"day": d, "hook": hk, "hinglish": hi, "english": en})
            return cleaned
    except Exception as exc:
        logger.warning("Bilingual caption AI fallback triggered: %s", exc)

    return _build_7day_fallback_captions(title, total_days)


def format_episode_caption_html(story: dict[str, Any], ep: dict[str, Any]) -> str:
    """Format short, punchy BILINGUAL (Hinglish + English) reel caption within Telegram 1024-char limit."""
    day = int(ep["day_num"])
    total = max(1, int(story.get("total_days") or 7))
    title = html.escape(str(story.get("title") or "ELISHA Story"))
    hook = html.escape(str(ep.get("hook_title") or "").strip())
    hi = html.escape(str(ep.get("caption_hinglish") or "").strip())
    en = html.escape(str(ep.get("caption_english") or "").strip())

    bar = "▰" * min(day, total) + "▱" * max(0, total - day)
    badge = "🏁 FINALE" if day >= total else f"Day {day}/{total}"
    hook_line = f" — <i>{hook}</i>" if hook else ""

    footer = (
        "🏁 <b>7-Day Story Complete!</b> Kaisi lagi story? Reply karke batao!"
        if day >= total
        else f"✨ <i>Kal aayega Day {day + 1}/{total} · Stay tuned!</i>"
    )

    caption = (
        f"🎬 <b>{title}</b> · <b>{badge}</b>{hook_line}\n"
        f"<code>{bar}</code>\n\n"
        f"🇮🇳 {hi}\n\n"
        f"🇬🇧 <i>{en}</i>\n\n"
        f"{footer}"
    )
    if len(caption) > 1000:
        caption = caption[:996] + "..."
    return caption


# ============================================================
# ULTRA-LOW-RAM FFMPEG VIDEO AUTO-EDITOR (RENDER 512MB SAFE!)
# ============================================================

def resolve_ffmpeg_exe() -> str | None:
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg  # type: ignore
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def probe_video_duration_sec(video_path: str, ffmpeg_exe: str) -> float:
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-i", video_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
        )
        stderr = proc.stderr.decode("utf-8", errors="ignore")
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
        if m:
            hh, mm, ss = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return hh * 3600.0 + mm * 60.0 + ss
    except Exception as exc:
        logger.warning("Duration probe failed: %s", exc)
    return 0.0


def compute_7day_segments(total_dur: float, total_days: int = 7, clip_mode: str = "auto_short") -> list[tuple[float, float]]:
    if total_dur <= 0:
        return [(0.0, 15.0)] * total_days
    _, max_cap = REEL_MODE_LABELS.get(clip_mode, ("", 45))
    slot_len = total_dur / float(total_days)
    segs: list[tuple[float, float]] = []
    for i in range(total_days):
        seg_start = i * slot_len
        if max_cap > 0 and slot_len > max_cap:
            if i == 0:
                start = 0.0
            elif i == total_days - 1:
                start = max(0.0, total_dur - max_cap)
            else:
                start = seg_start + max(0.0, (slot_len - max_cap) * 0.25)
            dur = float(max_cap)
        else:
            start = seg_start
            dur = max(3.0, slot_len)
        if start + dur > total_dur:
            dur = max(2.0, total_dur - start)
        segs.append((round(start, 2), round(dur, 2)))
    return segs


def _slice_single_clip_sync(
    ffmpeg_exe: str,
    src_path: str,
    out_path: str,
    start_sec: float,
    dur_sec: float,
    reencode: bool = True,
) -> bool:
    if reencode:
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-ss", f"{start_sec:.2f}",
            "-i", src_path,
            "-t", f"{dur_sec:.2f}",
            "-threads", "1",
            "-vf", "scale='min(720,iw)':-2:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "27",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "96k",
            "-movflags", "+faststart",
            out_path,
        ]
    else:
        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-ss", f"{start_sec:.2f}",
            "-i", src_path,
            "-t", f"{dur_sec:.2f}",
            "-c", "copy",
            "-movflags", "+faststart",
            out_path,
        ]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if proc.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 1024:
            return True
        if reencode:
            return _slice_single_clip_sync(ffmpeg_exe, src_path, out_path, start_sec, dur_sec, reencode=False)
    except Exception as exc:
        logger.warning("FFmpeg slice failed (reencode=%s): %s", reencode, exc)
        if reencode:
            return _slice_single_clip_sync(ffmpeg_exe, src_path, out_path, start_sec, dur_sec, reencode=False)
    return False


# ============================================================
# AUDIENCE POOL & PERSONALIZED "SHURU SE DEKHE" BUTTON
# ============================================================

def get_story_broadcast_targets(story_id: int, day_num: int, scope: str | None = None) -> list[int]:
    sc = scope or get_vs_setting("broadcast_scope") or "dm_only"
    owner_set = set(int(x) for x in get_owner_ids())
    if not DM_DB_PATH.is_file():
        return []

    already_sent: set[int] = set()
    with _connect_vs() as vcon:
        for r in vcon.execute(
            "SELECT user_id FROM vs_deliveries WHERE story_id=? AND day_num=?",
            (int(story_id), int(day_num)),
        ).fetchall():
            already_sent.add(int(r["user_id"]))

    source_clause = "1=1" if sc == "all_known" else "source IN ('live_dm', 'forensic_dm', 'miniapp')"
    with _connect_dm() as dcon:
        rows = dcon.execute(
            f"SELECT user_id FROM dm_contacts WHERE status='active' AND {source_clause} ORDER BY last_seen_ts DESC"
        ).fetchall()

    return [
        int(r["user_id"])
        for r in rows
        if int(r["user_id"]) not in owner_set and int(r["user_id"]) not in already_sent
    ]


def get_users_who_watched_all_prev_days(story_id: int, day_num: int) -> set[int]:
    if day_num <= 1:
        return set()
    with _connect_vs() as con:
        rows = con.execute(
            """
            SELECT user_id, COUNT(DISTINCT day_num) AS cnt
            FROM vs_deliveries
            WHERE story_id=? AND day_num < ? AND status='sent'
            GROUP BY user_id
            """,
            (int(story_id), int(day_num)),
        ).fetchall()
    return {int(r["user_id"]) for r in rows if int(r["cnt"] or 0) >= (day_num - 1)}


def _record_vs_delivery(
    story_id: int,
    day_num: int,
    user_id: int,
    status: str,
    message_id: int = 0,
    via: str = "broadcast",
) -> None:
    now_ts = time.time()
    with _connect_vs() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO vs_deliveries(story_id, day_num, user_id, status, message_id, sent_ts, via)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (int(story_id), int(day_num), int(user_id), status, int(message_id), now_ts, via),
        )
        con.commit()

    if DM_DB_PATH.is_file():
        try:
            with _connect_dm() as dcon:
                if status == "sent":
                    dcon.execute(
                        "UPDATE dm_contacts SET total_broadcasts=total_broadcasts+1, last_bot_msg_ts=?, status='active' WHERE user_id=?",
                        (now_ts, int(user_id)),
                    )
                elif status in ("blocked", "deactivated", "never_started"):
                    dcon.execute(
                        "UPDATE dm_contacts SET status=? WHERE user_id=?",
                        (status, int(user_id)),
                    )
                dcon.commit()
        except Exception:
            pass


def _update_episode_delivery_stats(story_id: int, day_num: int, ep_status: str) -> dict[str, int]:
    with _connect_vs() as con:
        row = con.execute(
            """
            SELECT
                SUM(CASE WHEN status='sent' AND via='broadcast' THEN 1 ELSE 0 END) AS sent_c,
                SUM(CASE WHEN status IN ('blocked','deactivated','never_started') AND via='broadcast' THEN 1 ELSE 0 END) AS blk_c,
                SUM(CASE WHEN status='failed' AND via='broadcast' THEN 1 ELSE 0 END) AS fail_c
            FROM vs_deliveries WHERE story_id=? AND day_num=?
            """,
            (int(story_id), int(day_num)),
        ).fetchone()
        sent_c = int(row["sent_c"] or 0)
        blk_c = int(row["blk_c"] or 0)
        fail_c = int(row["fail_c"] or 0)
        con.execute(
            """
            UPDATE vs_episodes
            SET status=?, sent_count=?, blocked_count=?, failed_count=?,
                sent_date=CASE WHEN ?='sent' THEN ? ELSE sent_date END,
                sent_ts=CASE WHEN ?='sent' THEN ? ELSE sent_ts END
            WHERE story_id=? AND day_num=?
            """,
            (ep_status, sent_c, blk_c, fail_c, ep_status, today_ist_str(), ep_status, time.time(), int(story_id), int(day_num)),
        )
        con.commit()
    return {"sent": sent_c, "blocked": blk_c, "failed": fail_c}


def _build_broadcast_reply_markup(story_id: int, day_num: int, is_new_or_missed: bool) -> InlineKeyboardMarkup | None:
    base = None
    if day_num > 1:
        mode = get_vs_setting("start_btn_mode") or "new_only"
        if mode == "all_users" or is_new_or_missed:
            base = InlineKeyboardMarkup(
                [[InlineKeyboardButton("▶️ Shuru se dekhe (Day 1) · Watch from Start", callback_data=f"vs:start:{story_id}")]]
            )
    try:
        from app.services.easy_buttons_pro import merge_easy_buttons
        return merge_easy_buttons("video_story_episode", chat_id=0, base_markup=base, is_group=False)
    except Exception:
        return base


def _build_catchup_nav_markup(story_id: int, viewing_day: int, max_published_day: int, total_days: int) -> InlineKeyboardMarkup | None:
    row: list[InlineKeyboardButton] = []
    if viewing_day > 1:
        row.append(InlineKeyboardButton(f"⏮️ Day {viewing_day - 1}", callback_data=f"vs:ep:{story_id}:{viewing_day - 1}"))
    if viewing_day < max_published_day:
        row.append(InlineKeyboardButton(f"⏭️ Next: Day {viewing_day + 1}/{total_days} ›", callback_data=f"vs:ep:{story_id}:{viewing_day + 1}"))
    return InlineKeyboardMarkup([row]) if row else None


# ============================================================
# VIDEO BROADCAST ENGINE (RATE-LIMIT SAFE & CRASH-SAFE)
# ============================================================

async def run_video_story_broadcast(
    bot: Any,
    story_id: int,
    day_num: int,
    *,
    scope: str | None = None,
    notify_chat_id: int | None = None,
    progress_msg_id: int | None = None,
    triggered_by: str = "manual",
) -> dict[str, int]:
    if _VS_BC_STATE["running"]:
        return {"already_running": 1}

    story = get_story(story_id)
    ep = get_episode(story_id, day_num)
    if not story or not ep:
        return {"error": 1}

    targets = get_story_broadcast_targets(story_id, day_num, scope=scope)
    watched_all_prev = get_users_who_watched_all_prev_days(story_id, day_num)
    caption_html = format_episode_caption_html(story, ep)
    file_id = str(ep["file_id"])
    total_days = int(story.get("total_days") or 7)

    _VS_BC_STATE.update(
        {
            "running": True,
            "cancel": False,
            "story_id": int(story_id),
            "day_num": int(day_num),
            "sent": 0,
            "blocked": 0,
            "failed": 0,
            "total": len(targets),
        }
    )
    _update_episode_delivery_stats(story_id, day_num, "sending")

    started_ts = time.time()
    last_edit_ts = 0.0

    async def _push_progress(done_now: int, final: bool = False) -> None:
        nonlocal last_edit_ts
        if not notify_chat_id or not progress_msg_id:
            return
        if not final and (time.time() - last_edit_ts) < 2.5:
            return
        last_edit_ts = time.time()
        pct = int((done_now / max(1, len(targets))) * 100)
        filled = int(pct / 10)
        bar = "█" * filled + "░" * (10 - filled)
        elapsed = int(time.time() - started_ts)
        txt = (
            f"🎬 <b>Broadcasting Video Story — Day {day_num}/{total_days}</b>\n"
            f"🎞️ <b>{html.escape(story['title'])}</b>\n"
            f"<code>[{bar}] {pct}%</code> ({done_now}/{len(targets)})\n\n"
            f"🟢 Delivered: <b>{_VS_BC_STATE['sent']}</b>\n"
            f"🚫 Blocked/Unreachable: <b>{_VS_BC_STATE['blocked']}</b>\n"
            f"⚠️ Failed: <b>{_VS_BC_STATE['failed']}</b>\n"
            f"⏱ Elapsed: <b>{elapsed}s</b>"
        )
        kb = None if final else InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="vs:admin:stop_bc")]])
        try:
            await bot.edit_message_text(
                chat_id=notify_chat_id,
                message_id=progress_msg_id,
                text=txt,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
        except Exception:
            pass

    try:
        for idx, uid in enumerate(targets, 1):
            if _VS_BC_STATE["cancel"]:
                break
            is_new_user = (day_num > 1) and (uid not in watched_all_prev)
            rm = _build_broadcast_reply_markup(story_id, day_num, is_new_user)

            attempts = 0
            while attempts < 2:
                attempts += 1
                try:
                    sent_m = await bot.send_video(
                        chat_id=uid,
                        video=file_id,
                        caption=caption_html,
                        parse_mode=ParseMode.HTML,
                        supports_streaming=True,
                        reply_markup=rm,
                    )
                    _record_vs_delivery(story_id, day_num, uid, "sent", getattr(sent_m, "message_id", 0), via="broadcast")
                    _VS_BC_STATE["sent"] += 1
                    break
                except RetryAfter as ra:
                    await asyncio.sleep(min(30.0, float(getattr(ra, "retry_after", 3)) + 1.0))
                except Forbidden as fb:
                    st_val = "deactivated" if "deactivated" in str(fb).lower() else "blocked"
                    _record_vs_delivery(story_id, day_num, uid, st_val, 0, via="broadcast")
                    _VS_BC_STATE["blocked"] += 1
                    break
                except BadRequest as br:
                    low = str(br).lower()
                    if any(k in low for k in ("chat not found", "user is deactivated", "initiate conversation", "can't initiate")):
                        _record_vs_delivery(story_id, day_num, uid, "never_started", 0, via="broadcast")
                        _VS_BC_STATE["blocked"] += 1
                    else:
                        _record_vs_delivery(story_id, day_num, uid, "failed", 0, via="broadcast")
                        _VS_BC_STATE["failed"] += 1
                    break
                except TelegramError:
                    if attempts >= 2:
                        _record_vs_delivery(story_id, day_num, uid, "failed", 0, via="broadcast")
                        _VS_BC_STATE["failed"] += 1
                    else:
                        await asyncio.sleep(1.5)
                except Exception:
                    _record_vs_delivery(story_id, day_num, uid, "failed", 0, via="broadcast")
                    _VS_BC_STATE["failed"] += 1
                    break

            await _push_progress(idx, final=False)
            await asyncio.sleep(0.055)

        final_ep_status = "ready" if _VS_BC_STATE["cancel"] else "sent"
        counts = _update_episode_delivery_stats(story_id, day_num, final_ep_status)

        story_completed = False
        next_activated_title = ""
        if not _VS_BC_STATE["cancel"]:
            tday = today_ist_str()
            with _connect_vs() as con:
                new_cur = max(int(story.get("current_day") or 0), int(day_num))
                started_d = story.get("started_date") or tday
                if new_cur >= total_days:
                    con.execute(
                        "UPDATE vs_stories SET current_day=?, started_date=?, last_sent_date=?, status='completed', completed_ts=? WHERE id=?",
                        (new_cur, started_d, tday, time.time(), int(story_id)),
                    )
                    story_completed = True
                    nxt = con.execute("SELECT id, title FROM vs_stories WHERE status='queued' ORDER BY id ASC LIMIT 1").fetchone()
                    if nxt:
                        con.execute("UPDATE vs_stories SET status='active' WHERE id=?", (int(nxt["id"]),))
                        next_activated_title = str(nxt["title"])
                else:
                    con.execute(
                        "UPDATE vs_stories SET current_day=?, started_date=?, last_sent_date=? WHERE id=?",
                        (new_cur, started_d, tday, int(story_id)),
                    )
                con.commit()

        await _push_progress(len(targets), final=True)
        elapsed = int(time.time() - started_ts)

        extra_note = ""
        if story_completed:
            if next_activated_title:
                extra_note = f"\n\n🏁 <b>Story Finished (7/7)!</b> Next queued story auto-activated: <b>{html.escape(next_activated_title)}</b>"
            else:
                extra_note = "\n\n🏁 <b>7-Day Story Complete!</b> Nayi story upload karne ke liye /videostory kholo."

        summary = (
            f"🎬 <b>{'Auto ' if triggered_by == 'auto' else ''}Video Story — Day {day_num}/{total_days} Sent!</b>\n"
            f"🎞️ <b>{html.escape(story['title'])}</b>\n"
            f"📅 {format_ist_short_date()} · {format_ist_12h()} IST\n\n"
            f"🟢 Delivered: <b>{counts['sent']}</b>\n"
            f"🚫 Blocked/Unreachable: <b>{counts['blocked']}</b>\n"
            f"⚠️ Failed: <b>{counts['failed']}</b>\n"
            f"⏱ Time: <b>{elapsed}s</b>{extra_note}\n\n"
            f"Use /videostory or /dmsent for studio controls."
        )
        for oid in get_owner_ids():
            try:
                await bot.send_message(chat_id=int(oid), text=summary, parse_mode=ParseMode.HTML)
            except Exception:
                pass

        _trigger_cloud_sync_bg("vs_broadcast_done")
        return counts
    finally:
        _VS_BC_STATE["running"] = False
        _VS_BC_STATE["cancel"] = False
        _VS_BC_STATE["task"] = None


# ============================================================
# STUDIO UI RENDERERS (OWNER-ONLY)
# ============================================================

def get_video_story_summary_for_dmsent() -> str:
    init_vs_db()
    auto_on = get_vs_bool("auto_enabled")
    auto_hm = normalize_hm_24h(get_vs_setting("auto_time") or "21:00", "21:00")
    act = get_active_story()
    if act:
        eps = get_story_episodes(int(act["id"]))
        cur_d = int(act.get("current_day") or 0)
        tot_d = int(act.get("total_days") or 7)
        st_line = f"<b>{html.escape(act['title'])}</b> (Day {cur_d}/{tot_d} sent · {len(eps)}/{tot_d} clips)"
    else:
        st_line = "<i>No active story — /videostory se video upload karo</i>"
    return (
        f"🎬 <b>7-Day Video Story Reels (ACTIVE MODE)</b>\n"
        f"• Story: {st_line}\n"
        f"• Auto-Daily: {'🟢 ON' if auto_on else '🔴 OFF'} at <code>{format_ist_12h(auto_hm)} IST</code> · Captions: <b>Hinglish + English</b>\n"
        f"• Old Text Subah &amp; Raat Series: <b>⛔ Cancelled</b>"
    )


def _render_vs_home() -> tuple[str, InlineKeyboardMarkup]:
    init_vs_db()
    auto_on = get_vs_bool("auto_enabled")
    auto_hm = normalize_hm_24h(get_vs_setting("auto_time") or "21:00", "21:00")
    scope = get_vs_setting("broadcast_scope") or "dm_only"
    rmode = get_vs_setting("reel_clip_mode") or "auto_short"
    rmode_lbl = REEL_MODE_LABELS.get(rmode, ("✂️ Short Reels", 45))[0]
    btn_mode = get_vs_setting("start_btn_mode") or "new_only"
    act = get_active_story()
    stories = list_stories(limit=8)

    bc_note = ""
    if _VS_BC_STATE["running"]:
        done_b = _VS_BC_STATE["sent"] + _VS_BC_STATE["blocked"] + _VS_BC_STATE["failed"]
        bc_note = f"\n🚀 <b>LIVE SENDING:</b> Day {_VS_BC_STATE['day_num']} ({done_b}/{_VS_BC_STATE['total']})\n"

    if act:
        eps = get_story_episodes(int(act["id"]))
        cur_d = int(act.get("current_day") or 0)
        tot_d = int(act.get("total_days") or 7)
        nxt_d = min(tot_d, cur_d + 1)
        nxt_ep = next((e for e in eps if int(e["day_num"]) == nxt_d), None)
        act_block = (
            f"🎬 <b>Active Story:</b> {html.escape(act['title'])} (#{act['id']})\n"
            f"• Progress: <b>Day {cur_d}/{tot_d} sent</b> · Ready Clips: <b>{len(eps)}/{tot_d}</b>\n"
            f"• Next Up: <b>Day {nxt_d}/{tot_d}</b> ({'✅ Ready' if nxt_ep else '⚠️ Upload clip'})\n"
            f"• Last Sent Date: <code>{act.get('last_sent_date') or 'Not started yet'}</code>"
        )
    else:
        act_block = "🎬 <b>Active Story:</b> <i>None yet! Niche button dabao aur apni long ya short video bhejo.</i>"

    ff_ok = "✅ Ready" if resolve_ffmpeg_exe() else "⚠️ Missing"
    text = (
        f"🎬 <b>ELISHA 7-Day Video Story Studio (v99.1)</b>\n"
        f"📅 <code>{format_ist_short_date()}</code> · <code>{format_ist_12h()} IST</code>{bc_note}\n"
        f"{act_block}\n\n"
        f"⚙️ <b>Engine Config</b>\n"
        f"• Auto-Daily Send: {'🟢 ON' if auto_on else '🔴 OFF'} at <b>{format_ist_12h(auto_hm)} IST</b>\n"
        f"• Long-Video Auto-Edit: <b>{rmode_lbl}</b> (FFmpeg: {ff_ok})\n"
        f"• New User Button: <b>{'Only New/Missed Users' if btn_mode == 'new_only' else 'All Users (Day 2-7)'}</b>\n"
        f"• Captions: <b>Hinglish + English (Both)</b> · Scope: <code>{scope}</code>\n"
        f"• Old Subah &amp; Raat Text Series: <b>⛔ Cancelled</b>\n"
        f"• Saved Stories: <b>{len(stories)}</b>"
    )

    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("📱 2 GB+ Video (Termux · 0 MB Render)", callback_data="vs:admin:termux_2gb")],
        [InlineKeyboardButton("🎞️ Quick Long Video (≤20 MB in DM)", callback_data="vs:admin:new_long")],
        [InlineKeyboardButton("📹 Upload Short Clips (Day 1 → 7)", callback_data="vs:admin:new_short")],
    ]
    if act:
        nxt_d = min(int(act["total_days"]), int(act["current_day"]) + 1)
        rows.append([
            InlineKeyboardButton(f"📂 Manage Active (#{act['id']})", callback_data=f"vs:admin:story:{act['id']}"),
            InlineKeyboardButton(f"🚀 Send Day {nxt_d} Now", callback_data=f"vs:admin:confirm_send:{act['id']}:{nxt_d}"),
        ])
    rows.append([
        InlineKeyboardButton(f"📚 All Stories ({len(stories)})", callback_data="vs:admin:list"),
        InlineKeyboardButton("⚙️ Schedule & Edit Settings", callback_data="vs:admin:settings"),
    ])
    rows.append([
        InlineKeyboardButton("⬅️ /dmsent Home", callback_data="dms:home"),
        InlineKeyboardButton("🔁 Refresh", callback_data="vs:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


def _render_story_detail(story_id: int) -> tuple[str, InlineKeyboardMarkup]:
    st = get_story(story_id)
    if not st:
        return "❌ Story not found.", InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="vs:home")]])
    eps = get_story_episodes(story_id)
    ep_map = {int(e["day_num"]): e for e in eps}
    tot = int(st.get("total_days") or 7)
    cur = int(st.get("current_day") or 0)
    nxt = min(tot, cur + 1)

    lines = []
    for d in range(1, tot + 1):
        e = ep_map.get(d)
        if e:
            ic = "✅" if e["status"] == "sent" else "🎬"
            dur = f"{int(e.get('duration_sec') or 0)}s" if e.get("duration_sec") else "clip"
            hk = html.escape((e.get("hook_title") or f"Day {d}")[:28])
            sent_info = f" · {e['sent_count']} sent" if e["status"] == "sent" else ""
            lines.append(f"{ic} <b>Day {d}:</b> {hk} ({dur}{sent_info})")
        else:
            lines.append(f"⬜ <b>Day {d}:</b> <i>Not uploaded yet</i>")

    text = (
        f"🎞️ <b>Story #{st['id']}: {html.escape(st['title'])}</b>\n"
        f"• Status: <b>{st['status'].upper()}</b> · Progress: <b>Day {cur}/{tot}</b>\n"
        f"• Mode: <code>{st.get('source_mode')}</code> · Last sent: <code>{st.get('last_sent_date') or 'Never'}</code>\n\n"
        + "\n".join(lines)
    )

    kb_rows: list[list[InlineKeyboardButton]] = []
    d_row1 = [InlineKeyboardButton(f"{'✅' if d in ep_map else '➕'} D{d}", callback_data=f"vs:admin:ep:{story_id}:{d}") for d in range(1, min(5, tot + 1))]
    d_row2 = [InlineKeyboardButton(f"{'✅' if d in ep_map else '➕'} D{d}", callback_data=f"vs:admin:ep:{story_id}:{d}") for d in range(5, tot + 1)]
    if d_row1:
        kb_rows.append(d_row1)
    if d_row2:
        kb_rows.append(d_row2)

    act_row: list[InlineKeyboardButton] = []
    if st["status"] != "active":
        act_row.append(InlineKeyboardButton("▶️ Activate Auto-Daily", callback_data=f"vs:admin:activate:{story_id}"))
    else:
        act_row.append(InlineKeyboardButton("⏸️ Pause Story", callback_data=f"vs:admin:pause:{story_id}"))
    if nxt in ep_map and cur < tot:
        act_row.append(InlineKeyboardButton(f"🚀 Broadcast Day {nxt}", callback_data=f"vs:admin:confirm_send:{story_id}:{nxt}"))
    kb_rows.append(act_row)

    kb_rows.append([
        InlineKeyboardButton("📹 Add Next Clip", callback_data=f"vs:admin:add_clip:{story_id}"),
        InlineKeyboardButton("✨ Regen 7 Captions", callback_data=f"vs:admin:regen_caps:{story_id}"),
    ])
    kb_rows.append([
        InlineKeyboardButton("✏️ Rename Story", callback_data=f"vs:admin:rename:{story_id}"),
        InlineKeyboardButton("🗑️ Delete Story", callback_data=f"vs:admin:del_confirm:{story_id}"),
    ])
    kb_rows.append([InlineKeyboardButton("⬅️ Video Story Studio", callback_data="vs:home")])
    return text, InlineKeyboardMarkup(kb_rows)


def _render_vs_settings() -> tuple[str, InlineKeyboardMarkup]:
    auto_on = get_vs_bool("auto_enabled")
    auto_hm = normalize_hm_24h(get_vs_setting("auto_time") or "21:00", "21:00")
    scope = get_vs_setting("broadcast_scope") or "dm_only"
    rmode = get_vs_setting("reel_clip_mode") or "auto_short"
    rmode_lbl = REEL_MODE_LABELS.get(rmode, ("✂️ Short Reels", 45))[0]
    trim_on = get_vs_bool("short_auto_trim")
    btn_mode = get_vs_setting("start_btn_mode") or "new_only"

    text = (
        f"⚙️ <b>Video Story Schedule &amp; Editor Settings</b>\n"
        f"🕒 Current IST: <code>{format_ist_12h()} IST</code>\n\n"
        f"• Auto-Daily Broadcast: {'🟢 ON' if auto_on else '🔴 OFF'} at <b>{format_ist_12h(auto_hm)} IST</b>\n"
        f"• Long-Video Auto-Edit Mode: <b>{rmode_lbl}</b>\n"
        f"• Short Clip Auto-Trim (&gt;45s): {'🟢 ON' if trim_on else '🔴 OFF (Keep as uploaded)'}\n"
        f"• 'Shuru se dekhe' Button: <b>{'Only New/Missed Users' if btn_mode == 'new_only' else 'Always on Day 2–7'}</b>\n"
        f"• Audience Scope: <code>{scope}</code>\n\n"
        f"<i>Long video bhejne par Elisha FFmpeg se 7 crisp short reels banakar Hinglish + English caption set kar deti hai.</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔴 Turn Auto OFF" if auto_on else "🟢 Turn Auto ON", callback_data="vs:admin:tog_auto"),
            InlineKeyboardButton(f"🎯 Scope: {scope}", callback_data="vs:admin:tog_scope"),
        ],
        [
            InlineKeyboardButton("🕗 8:00 PM", callback_data="vs:admin:time:20:00"),
            InlineKeyboardButton("🕘 9:00 PM", callback_data="vs:admin:time:21:00"),
            InlineKeyboardButton("🕙 10:00 PM", callback_data="vs:admin:time:22:00"),
        ],
        [
            InlineKeyboardButton("🌅 8:00 AM", callback_data="vs:admin:time:08:00"),
            InlineKeyboardButton("🕐 Custom IST Time", callback_data="vs:admin:custom_time"),
        ],
        [InlineKeyboardButton(f"✂️ Edit Mode: {rmode_lbl}", callback_data="vs:admin:cycle_rmode")],
        [
            InlineKeyboardButton(f"📹 Auto-Trim Short: {'ON' if trim_on else 'OFF'}", callback_data="vs:admin:tog_trim"),
            InlineKeyboardButton(f"▶️ Start Btn: {'New Only' if btn_mode == 'new_only' else 'All'}", callback_data="vs:admin:tog_startbtn"),
        ],
        [InlineKeyboardButton("⬅️ Back to Studio", callback_data="vs:home")],
    ])
    return text, kb


# ============================================================
# COMMANDS & CALLBACKS
# ============================================================

async def videostory_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    init_vs_db()
    _VS_OWNER_STATE.pop(user.id, None)
    t, kb = _render_vs_home()
    await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)


async def vs_public_user_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """PUBLIC callback for ALL DM users: `▶️ Shuru se dekhe (Day 1)` & Day-by-Day catch-up navigation."""
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user:
        return
    data = cq.data or ""
    init_vs_db()

    m_start = re.match(r"^vs:start:(\d+)$", data)
    m_ep = re.match(r"^vs:ep:(\d+):(\d+)$", data)
    if not m_start and not m_ep:
        return

    story_id = int(m_start.group(1) if m_start else m_ep.group(1))
    req_day = 1 if m_start else int(m_ep.group(2))

    story = get_story(story_id)
    if not story:
        await cq.answer("Yeh story ab available nahi hai.", show_alert=True)
        return

    max_pub = int(story.get("total_days") or 7) if is_owner_user(user.id) else max(1, int(story.get("current_day") or 0))
    if req_day < 1 or req_day > max_pub:
        await cq.answer(f"Day {req_day} abhi release nahi hua hai! Kal aayega ✨", show_alert=True)
        return

    ep = get_episode(story_id, req_day)
    if not ep:
        await cq.answer("Episode unavailable right now.", show_alert=True)
        return

    await cq.answer(f"🎬 Playing Day {req_day}/{story['total_days']}...")
    caption_html = format_episode_caption_html(story, ep)
    nav_kb = _build_catchup_nav_markup(story_id, req_day, max_pub, int(story.get("total_days") or 7))

    try:
        sent_m = await context.bot.send_video(
            chat_id=user.id,
            video=str(ep["file_id"]),
            caption=caption_html,
            parse_mode=ParseMode.HTML,
            supports_streaming=True,
            reply_markup=nav_kb,
        )
        _record_vs_delivery(story_id, req_day, user.id, "sent", getattr(sent_m, "message_id", 0), via="from_start")
    except Exception as exc:
        logger.warning("Failed sending catch-up episode to %s: %s", user.id, exc)
        try:
            await context.bot.send_message(chat_id=user.id, text="⚠️ Episode load karne me issue aaya, thodi der baad try karo.")
        except Exception:
            pass


async def vs_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not is_owner_user(user.id):
        if cq:
            await cq.answer("Owner only.", show_alert=True)
        return

    data = cq.data or ""
    init_vs_db()
    await cq.answer()

    async def _edit(text: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await cq.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
        except BadRequest as e:
            if "not modified" not in str(e).lower():
                raise

    if data == "vs:home":
        _VS_OWNER_STATE.pop(user.id, None)
        t, kb = _render_vs_home()
        await _edit(t, kb)
        return

    if data == "vs:admin:settings":
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:tog_auto":
        set_vs_setting("auto_enabled", "0" if get_vs_bool("auto_enabled") else "1")
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:tog_scope":
        cur = get_vs_setting("broadcast_scope") or "dm_only"
        set_vs_setting("broadcast_scope", "all_known" if cur == "dm_only" else "dm_only")
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:tog_trim":
        set_vs_setting("short_auto_trim", "0" if get_vs_bool("short_auto_trim") else "1")
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:tog_startbtn":
        cur = get_vs_setting("start_btn_mode") or "new_only"
        set_vs_setting("start_btn_mode", "all_users" if cur == "new_only" else "new_only")
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:cycle_rmode":
        order = list(REEL_MODE_LABELS.keys())
        cur = get_vs_setting("reel_clip_mode") or order[0]
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        set_vs_setting("reel_clip_mode", nxt)
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data.startswith("vs:admin:time:"):
        hm = normalize_hm_24h(data.split("vs:admin:time:", 1)[1], "21:00")
        set_vs_setting("auto_time", hm)
        _VS_AUTO_SENT_MEM.clear()
        t, kb = _render_vs_settings()
        await _edit(t, kb)
        return

    if data == "vs:admin:custom_time":
        _VS_OWNER_STATE[user.id] = {"mode": "custom_time", "ts": time.time()}
        await _edit(
            "🕐 <b>Set Custom Daily Video Story Time (IST)</b>\n\n"
            "Time bhejo jaise: <code>9:00 PM</code> ya <code>21:30</code> (ya <code>cancel</code>).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="vs:admin:settings")]]),
        )
        return

    if data == "vs:admin:new_long":
        _VS_OWNER_STATE[user.id] = {"mode": "upload_long", "ts": time.time()}
        rmode = get_vs_setting("reel_clip_mode") or "auto_short"
        rmode_lbl = REEL_MODE_LABELS.get(rmode, ("✂️ Short Reels", 45))[0]
        await _edit(
            "🎞️ <b>Upload Long Video → Auto-Edit 7-Day Short Reels</b>\n\n"
            "Ab apni <b>long video</b> mujhe yahan DM me bhejo!\n"
            "• Video ke <b>caption</b> me Story ka Title + chhota hint likh sakte ho (e.g. <code>The Midnight Train | ek ladke ki mystery raat</code>), ya bina caption ke bhej do.\n"
            f"• Edit Mode: <b>{rmode_lbl}</b>\n"
            "• Main khud FFmpeg se <b>7 crisp reel clips (Day 1–Day 7)</b> cut karungi aur sabke liye <b>Hinglish + English</b> short captions generate kar doongi!\n\n"
            "<i>⚡ Render 512MB RAM Protection: DM auto-cut sirf ≤20 MB videos ke liye hai. 20 MB se 2 GB+ videos ke liye Termux me <code>python3 termux_reel_uploader.py</code> chalao (0 MB Render load!).</i>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="vs:home")]]),
        )
        return

    if data == "vs:admin:termux_2gb":
        _VS_OWNER_STATE.pop(user.id, None)
        await _edit(
            "📱 <b>2 GB+ Long Video → 7-Day Reels (0 MB Render RAM!)</b>\n\n"
            "Badi video (20 MB – 2 GB+) Render par download ya edit <b>nahi</b> hogi, isliye Render 512 MB bilkul safe rahega!\n\n"
            "<b>Kaise use karein (Termux me 1 command):</b>\n"
            "<code>cd ~/ELISHA\ BOT &amp;&amp; python3 termux_reel_uploader.py</code>\n\n"
            "• <b>Mode 1:</b> Phone storage se seedha 2 GB/4 GB video pick karo\n"
            "• <b>Mode 2:</b> Telegram Saved Messages / DM se MTProto (up to 2 GB) download karo\n"
            "• Phone ka FFmpeg khud <b>7 crisp reels (≤45 MB each)</b> cut karke Telegram par upload karega aur sirf <b>1 KB file_id JSON</b> Render ko sync kar dega!\n"
            "• Hinglish + English captions yahan auto-generate ho jayenge ✨",
            InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to Studio", callback_data="vs:home")]]),
        )
        return

    if data == "vs:admin:new_short":
        _VS_OWNER_STATE[user.id] = {"mode": "new_short_title", "ts": time.time()}
        await _edit(
            "📹 <b>New 7-Day Story (Short Clips Mode)</b>\n\n"
            "Pehle Story ka <b>Title</b> (aur optional 1-line theme) bhejo.\n"
            "Example: <code>Hidden Island | 7 din ka survival thriller</code>\n\n"
            "<i>Uske baad aap Day 1 se Day 7 ke short videos ek-ek karke ya lagataar forward kar sakte ho!</i>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="vs:home")]]),
        )
        return

    if data == "vs:admin:list":
        stories = list_stories(limit=15)
        if not stories:
            await _edit("📚 Abhi koi Video Story saved nahi hai.", InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="vs:home")]]))
            return
        lines = []
        kb_rows: list[list[InlineKeyboardButton]] = []
        for s in stories:
            badge = {"active": "🟢", "queued": "🟡", "completed": "🏁", "paused": "⏸️"}.get(s["status"], "📝")
            lines.append(f"{badge} <b>#{s['id']} {html.escape(s['title'])}</b> — Day {s['current_day']}/{s['total_days']} ({s['episodes_ready']} clips)")
            kb_rows.append([InlineKeyboardButton(f"{badge} #{s['id']} {s['title'][:32]}", callback_data=f"vs:admin:story:{s['id']}")])
        kb_rows.append([InlineKeyboardButton("⬅️ Back to Studio", callback_data="vs:home")])
        await _edit("📚 <b>All 7-Day Video Stories</b>\n\n" + "\n".join(lines), InlineKeyboardMarkup(kb_rows))
        return

    if data == "vs:admin:stop_bc":
        _VS_BC_STATE["cancel"] = True
        await cq.answer("Stopping video broadcast...", show_alert=True)
        return

    m = re.match(r"^vs:admin:story:(\d+)$", data)
    if m:
        _VS_OWNER_STATE.pop(user.id, None)
        t, kb = _render_story_detail(int(m.group(1)))
        await _edit(t, kb)
        return

    m = re.match(r"^vs:admin:activate:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        activate_story(sid)
        t, kb = _render_story_detail(sid)
        await _edit(t, kb)
        return

    m = re.match(r"^vs:admin:pause:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        set_story_status(sid, "paused")
        t, kb = _render_story_detail(sid)
        await _edit(t, kb)
        return

    m = re.match(r"^vs:admin:del_confirm:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        st = get_story(sid)
        await _edit(
            f"🗑️ Delete Story <b>#{sid} ({html.escape(st['title'] if st else '')})</b>?\n<i>Iske saare 7 episodes &amp; delivery logs delete ho jayenge.</i>",
            InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Yes, Delete", callback_data=f"vs:admin:del_do:{sid}"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:story:{sid}"),
            ]]),
        )
        return

    m = re.match(r"^vs:admin:del_do:(\d+)$", data)
    if m:
        delete_story(int(m.group(1)))
        t, kb = _render_vs_home()
        await _edit(t, kb)
        return

    m = re.match(r"^vs:admin:rename:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        _VS_OWNER_STATE[user.id] = {"mode": "rename_story", "story_id": sid, "ts": time.time()}
        await _edit(
            f"✏️ <b>Rename Story #{sid}</b>\n\nNaya Title bhejo (ya <code>cancel</code>).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:story:{sid}")]]),
        )
        return

    m = re.match(r"^vs:admin:add_clip:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        eps = get_story_episodes(sid)
        used = {int(e["day_num"]) for e in eps}
        st = get_story(sid)
        tot = int(st["total_days"]) if st else 7
        next_empty = next((d for d in range(1, tot + 1) if d not in used), None)
        if next_empty is None:
            await cq.answer("All 7 days already uploaded! Tap a Day button to replace.", show_alert=True)
            return
        _VS_OWNER_STATE[user.id] = {"mode": "upload_short_clip", "story_id": sid, "day_num": next_empty, "ts": time.time()}
        await _edit(
            f"📹 <b>Upload Clip for Day {next_empty}/{tot}</b> (Story #{sid})\n\n"
            f"Short video bhejo — main ise Day {next_empty} me save karke agle day ke liye ready rahungi!\n"
            "<i>Done bolne ke liye <code>done</code> ya <code>cancel</code> likho.</i>",
            InlineKeyboardMarkup([[InlineKeyboardButton("✅ Done / Back", callback_data=f"vs:admin:story:{sid}")]]),
        )
        return

    m = re.match(r"^vs:admin:regen_caps:(\d+)$", data)
    if m:
        sid = int(m.group(1))
        st = get_story(sid)
        if not st:
            return
        await _edit("✨ <b>Generating fresh Hinglish + English captions for all 7 days...</b>", InlineKeyboardMarkup([]))
        caps = await generate_bilingual_7day_captions(st["title"], st.get("premise") or "", int(st.get("total_days") or 7))
        for c in caps:
            if get_episode(sid, int(c["day"])):
                update_episode_captions(sid, int(c["day"]), c["hook"], c["hinglish"], c["english"])
        t, kb = _render_story_detail(sid)
        await _edit(t, kb)
        return

    m = re.match(r"^vs:admin:ep:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        st = get_story(sid)
        ep = get_episode(sid, day_num)
        if not st:
            return
        if not ep:
            _VS_OWNER_STATE[user.id] = {"mode": "upload_short_clip", "story_id": sid, "day_num": day_num, "ts": time.time()}
            await _edit(
                f"📹 <b>Upload Video for Day {day_num}/{st['total_days']}</b>\n\nApni video bhejo (ya <code>cancel</code>).",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:story:{sid}")]]),
            )
            return
        cap_preview = format_episode_caption_html(st, ep)
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("👀 Send Preview Video", callback_data=f"vs:admin:prev_ep:{sid}:{day_num}"),
                InlineKeyboardButton("✏️ Edit Caption", callback_data=f"vs:admin:edit_cap:{sid}:{day_num}"),
            ],
            [
                InlineKeyboardButton("🔁 Replace Video", callback_data=f"vs:admin:repl_ep:{sid}:{day_num}"),
                InlineKeyboardButton(f"🚀 Broadcast Day {day_num}", callback_data=f"vs:admin:confirm_send:{sid}:{day_num}"),
            ],
            [InlineKeyboardButton("⬅️ Back to Story", callback_data=f"vs:admin:story:{sid}")],
        ])
        await _edit(
            f"🎬 <b>Story #{sid} · Day {day_num}/{st['total_days']}</b>\n"
            f"Status: <b>{ep['status'].upper()}</b> · Sent: <b>{ep['sent_count']}</b>\n\n"
            f"<b>Caption Preview:</b>\n━━━━━━━━━━━━━━\n{cap_preview}",
            kb,
        )
        return

    m = re.match(r"^vs:admin:prev_ep:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        st = get_story(sid)
        ep = get_episode(sid, day_num)
        if st and ep:
            rm = _build_broadcast_reply_markup(sid, day_num, is_new_or_missed=(day_num > 1))
            await context.bot.send_video(
                chat_id=user.id,
                video=str(ep["file_id"]),
                caption=format_episode_caption_html(st, ep),
                parse_mode=ParseMode.HTML,
                supports_streaming=True,
                reply_markup=rm,
            )
        return

    m = re.match(r"^vs:admin:repl_ep:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        _VS_OWNER_STATE[user.id] = {"mode": "replace_clip", "story_id": sid, "day_num": day_num, "ts": time.time()}
        await _edit(
            f"🔁 <b>Replace Video for Day {day_num}</b> (Story #{sid})\n\nNayi video bhejo (ya <code>cancel</code>).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:ep:{sid}:{day_num}")]]),
        )
        return

    m = re.match(r"^vs:admin:edit_cap:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        _VS_OWNER_STATE[user.id] = {"mode": "edit_caption", "story_id": sid, "day_num": day_num, "ts": time.time()}
        await _edit(
            f"✏️ <b>Edit Hinglish + English Caption (Day {day_num})</b>\n\n"
            "2 ya 3 lines bhejo (newline se alag):\n"
            "• Line 1: <b>Hinglish short caption</b>\n"
            "• Line 2: <b>English short caption</b>\n"
            "• Optional Line 3: <i>Short Hook Title</i>\n\n"
            "Cancel ke liye <code>cancel</code> likho.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:ep:{sid}:{day_num}")]]),
        )
        return

    m = re.match(r"^vs:admin:confirm_send:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        if _VS_BC_STATE["running"]:
            await cq.answer("Video broadcast already running!", show_alert=True)
            return
        st = get_story(sid)
        ep = get_episode(sid, day_num)
        if not st or not ep:
            await cq.answer("Episode clip not uploaded yet!", show_alert=True)
            return
        scope = get_vs_setting("broadcast_scope") or "dm_only"
        targets = get_story_broadcast_targets(sid, day_num, scope=scope)
        if not targets:
            await _edit(
                f"✅ <b>Day {day_num} already sent to all eligible DM users!</b>",
                InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data=f"vs:admin:story:{sid}")]]),
            )
            return
        await _edit(
            f"🚀 <b>Confirm Video Broadcast</b>\n\n"
            f"• Story: <b>{html.escape(st['title'])}</b>\n"
            f"• Episode: <b>Day {day_num}/{st['total_days']}</b>\n"
            f"• Eligible DM Users: <b>{len(targets)}</b> (Scope: <code>{scope}</code>)\n"
            f"• New User Button: <b>{'▶️ Shuru se dekhe (Day 1)' if day_num > 1 else 'Day 1 (Opening)'}</b>\n\n"
            f"Bhejna shuru karein?",
            InlineKeyboardMarkup([[
                InlineKeyboardButton(f"✅ Send to {len(targets)} Users", callback_data=f"vs:admin:do_send:{sid}:{day_num}"),
                InlineKeyboardButton("❌ Cancel", callback_data=f"vs:admin:story:{sid}"),
            ]]),
        )
        return

    m = re.match(r"^vs:admin:do_send:(\d+):(\d+)$", data)
    if m:
        sid, day_num = int(m.group(1)), int(m.group(2))
        if _VS_BC_STATE["running"]:
            await cq.answer("Broadcast already running!", show_alert=True)
            return
        st = get_story(sid)
        if st and st["status"] in ("draft", "queued", "paused"):
            activate_story(sid)
        await _edit(
            f"🚀 <b>Starting Day {day_num} Video Story Broadcast...</b>",
            InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="vs:admin:stop_bc")]]),
        )
        _VS_BC_STATE["task"] = asyncio.create_task(
            run_video_story_broadcast(
                context.bot,
                sid,
                day_num,
                scope=get_vs_setting("broadcast_scope") or "dm_only",
                notify_chat_id=cq.message.chat_id,
                progress_msg_id=cq.message.message_id,
                triggered_by="manual",
            )
        )
        return


# ============================================================
# OWNER DM UPLOAD & INPUT HANDLER (LONG VIDEO + SHORT CLIPS)
# ============================================================

def _extract_video_media(msg: Any) -> tuple[Any | None, int, int, str]:
    if getattr(msg, "video", None):
        v = msg.video
        return v, int(v.file_size or 0), int(v.duration or 0), str(v.file_name or "story_video.mp4")
    if getattr(msg, "document", None):
        d = msg.document
        mime = str(d.mime_type or "").lower()
        fname = str(d.file_name or "")
        if mime.startswith("video/") or fname.lower().endswith((".mp4", ".mov", ".mkv", ".webm", ".m4v")):
            return d, int(d.file_size or 0), 0, fname or "story_video.mp4"
    return None, 0, 0, ""


async def _process_long_video_upload(
    bot: Any,
    owner_chat_id: int,
    media_obj: Any,
    file_size: int,
    hint_caption: str,
    filename: str,
) -> None:
    ff = resolve_ffmpeg_exe()
    if not ff:
        await bot.send_message(
            chat_id=owner_chat_id,
            text="⚠️ <b>FFmpeg available nahi hai.</b> Short Clips mode use karo ya <code>imageio-ffmpeg</code> install karo.",
            parse_mode=ParseMode.HTML,
        )
        return

    if file_size > 20 * 1024 * 1024:
        await bot.send_message(
            chat_id=owner_chat_id,
            text=(
                "⚠️ <b>Video 20 MB se badi hai!</b>\n"
                "Telegram Bot API sirf 20 MB tak direct download allow karta hai.\n\n"
                "<b>2 Easy Options:</b>\n"
                "1️⃣ <b>Best (Up to 2 GB · 0 MB Render RAM):</b> Termux me chalao:\n"
                "<code>python3 termux_reel_uploader.py</code>\n"
                "Wahan phone se ya Telegram MTProto se 2 GB tak video local cut hokar seedha yahan 7-day story ban jayegi!\n"
                "2️⃣ Ya <b>📹 Short Clips Mode</b> me 7 short videos direct forward kar do."
            ),
            parse_mode=ParseMode.HTML,
        )
        return

    raw_cap = (hint_caption or "").strip()
    if "|" in raw_cap:
        parts = [p.strip() for p in raw_cap.split("|", 1)]
        title = parts[0][:85] or Path(filename).stem.replace("_", " ").title()[:80]
        premise = parts[1][:350]
    elif raw_cap:
        title = raw_cap.splitlines()[0][:85]
        premise = raw_cap[:350]
    else:
        stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip()
        title = (stem.title() if len(stem) >= 3 and not stem.isdigit() else f"ELISHA Reel Story ({format_ist_short_date()})")[:85]
        premise = ""

    total_days = int(get_vs_setting("total_days") or 7)
    clip_mode = get_vs_setting("reel_clip_mode") or "auto_short"
    status_m = await bot.send_message(
        chat_id=owner_chat_id,
        text=(
            f"🎬 <b>Auto-Editing Long Video → {total_days}-Day Short Reels...</b>\n"
            f"📌 Title: <b>{html.escape(title)}</b>\n"
            f"⏳ Step 1/3: Downloading video..."
        ),
        parse_mode=ParseMode.HTML,
    )

    tmp_dir = tempfile.mkdtemp(prefix="elisha_vs_")
    try:
        async with _VS_EDIT_LOCK:
            src_path = os.path.join(tmp_dir, "source.mp4")
            tg_file = await bot.get_file(media_obj.file_id)
            await tg_file.download_to_drive(custom_path=src_path)

            total_dur = await asyncio.to_thread(probe_video_duration_sec, src_path, ff)
            if total_dur < 14.0:
                await status_m.edit_text(
                    f"⚠️ Video sirf <b>{int(total_dur)}s</b> ki hai — 7 din me split karne ke liye kam se kam 21s+ long video bhejo (ya Short Clips mode use karo).",
                    parse_mode=ParseMode.HTML,
                )
                return

            segs = compute_7day_segments(total_dur, total_days=total_days, clip_mode=clip_mode)

            try:
                await status_m.edit_text(
                    f"🎬 <b>Auto-Editing Long Video → {total_days}-Day Short Reels...</b>\n"
                    f"📌 Title: <b>{html.escape(title)}</b> · Source: <b>{int(total_dur)}s</b>\n"
                    f"✨ Step 2/3: Generating Hinglish + English captions...",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass

            caps = await generate_bilingual_7day_captions(title, premise, total_days=total_days)
            story_id = create_story(title, premise=premise, source_mode="long_split", total_days=total_days)

            created_count = 0
            for idx, (st_s, dur_s) in enumerate(segs, 1):
                try:
                    await status_m.edit_text(
                        f"🎬 <b>Auto-Editing Long Video → {total_days}-Day Short Reels...</b>\n"
                        f"📌 Title: <b>{html.escape(title)}</b>\n"
                        f"✂️ Step 3/3: Cutting &amp; caching <b>Day {idx}/{total_days}</b> ({int(dur_s)}s reel)...",
                        parse_mode=ParseMode.HTML,
                    )
                except Exception:
                    pass

                out_clip = os.path.join(tmp_dir, f"day_{idx}.mp4")
                ok = await asyncio.to_thread(_slice_single_clip_sync, ff, src_path, out_clip, st_s, dur_s, True)
                if not ok:
                    continue

                cap_obj = caps[idx - 1]
                with open(out_clip, "rb") as vf:
                    sent_preview = await bot.send_video(
                        chat_id=owner_chat_id,
                        video=vf,
                        caption=f"🎞️ <b>[Cached] {html.escape(title)} · Day {idx}/{total_days}</b> ({int(dur_s)}s)",
                        parse_mode=ParseMode.HTML,
                        supports_streaming=True,
                        disable_notification=True,
                    )
                new_fid = sent_preview.video.file_id if getattr(sent_preview, "video", None) else ""
                if new_fid:
                    upsert_episode(
                        story_id,
                        idx,
                        new_fid,
                        cap_obj["hinglish"],
                        cap_obj["english"],
                        hook_title=cap_obj["hook"],
                        duration_sec=int(round(dur_s)),
                    )
                    created_count += 1
                try:
                    os.remove(out_clip)
                except OSError:
                    pass
                gc.collect()

            if created_count == 0:
                delete_story(story_id)
                await status_m.edit_text("❌ Video slice nahi ho payi — please standard MP4 format me bhejein.")
                return

            if not get_active_story():
                activate_story(story_id)

            t, kb = _render_story_detail(story_id)
            await status_m.edit_text(
                f"✅ <b>Done! {created_count}/{total_days} Short Reels Auto-Edited &amp; Cached!</b>\n\n{t}",
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
    except Exception as exc:
        logger.exception("Long video auto-edit error")
        try:
            await status_m.edit_text(f"❌ <b>Video Processing Error:</b>\n<code>{html.escape(str(exc)[:300])}</code>", parse_mode=ParseMode.HTML)
        except Exception:
            pass
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        gc.collect()


async def vs_owner_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not chat or chat.type != "private" or not msg or not is_owner_user(user.id):
        return

    st = _VS_OWNER_STATE.get(user.id)
    if not st:
        return
    if (time.time() - float(st.get("ts", 0))) > 900:
        _VS_OWNER_STATE.pop(user.id, None)
        return

    raw_text = (msg.text or "").strip()
    if raw_text.lower() in ("cancel", "done"):
        sid = st.get("story_id")
        _VS_OWNER_STATE.pop(user.id, None)
        if sid and raw_text.lower() == "done":
            t, kb = _render_story_detail(int(sid))
        else:
            t, kb = _render_vs_home()
        await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    mode = st.get("mode")

    if mode == "custom_time" and raw_text:
        hm = parse_time_to_24h(raw_text)
        if not hm:
            await msg.reply_text("⚠️ Invalid time. Example: <code>9:00 PM</code> or <code>21:30</code> (or <code>cancel</code>).", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()
        _VS_OWNER_STATE.pop(user.id, None)
        set_vs_setting("auto_time", hm)
        _VS_AUTO_SENT_MEM.clear()
        t, kb = _render_vs_settings()
        await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "rename_story" and raw_text:
        sid = int(st["story_id"])
        _VS_OWNER_STATE.pop(user.id, None)
        with _connect_vs() as con:
            con.execute("UPDATE vs_stories SET title=? WHERE id=?", (raw_text[:90], sid))
            con.commit()
        _trigger_cloud_sync_bg("vs_rename")
        t, kb = _render_story_detail(sid)
        await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "edit_caption" and raw_text:
        sid = int(st["story_id"])
        day_num = int(st["day_num"])
        lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
        if len(lines) < 2:
            await msg.reply_text("⚠️ Kam se kam 2 lines bhejo:\nLine 1 = Hinglish\nLine 2 = English\n(ya <code>cancel</code>)", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()
        _VS_OWNER_STATE.pop(user.id, None)
        ep = get_episode(sid, day_num)
        old_hk = ep["hook_title"] if ep else f"Day {day_num}"
        new_hk = lines[2][:65] if len(lines) >= 3 else old_hk
        update_episode_captions(sid, day_num, new_hk, lines[0], lines[1])
        t, kb = _render_story_detail(sid)
        await msg.reply_text(f"✅ <b>Day {day_num} Bilingual Caption Updated!</b>\n\n{t}", parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop()

    if mode == "new_short_title" and raw_text:
        if "|" in raw_text:
            parts = [p.strip() for p in raw_text.split("|", 1)]
            title, premise = parts[0][:85], parts[1][:350]
        else:
            title, premise = raw_text[:85], ""
        total_days = int(get_vs_setting("total_days") or 7)
        sid = create_story(title, premise=premise, source_mode="manual_clips", total_days=total_days)
        if not get_active_story():
            activate_story(sid)
        caps = await generate_bilingual_7day_captions(title, premise, total_days=total_days)
        _VS_OWNER_STATE[user.id] = {
            "mode": "upload_short_clip",
            "story_id": sid,
            "day_num": 1,
            "cached_caps": caps,
            "ts": time.time(),
        }
        await msg.reply_text(
            f"✅ <b>Story #{sid} Created:</b> {html.escape(title)}\n"
            f"✨ 7-Day Hinglish + English captions ready!\n\n"
            f"Ab <b>Day 1/{total_days}</b> ka short video bhejo (aap lagataar Day 1 se Day 7 videos forward kar sakte ho, ya <code>done</code> likh kar stop karo).",
            parse_mode=ParseMode.HTML,
        )
        raise ApplicationHandlerStop()

    if mode == "upload_long":
        media_obj, fsize, _dur, fname = _extract_video_media(msg)
        if not media_obj:
            await msg.reply_text("⚠️ Please ek <b>video</b> bhejo (ya <code>cancel</code> likho).", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()
        _VS_OWNER_STATE.pop(user.id, None)
        asyncio.create_task(
            _process_long_video_upload(context.bot, user.id, media_obj, fsize, msg.caption or "", fname)
        )
        raise ApplicationHandlerStop()

    if mode in ("upload_short_clip", "replace_clip"):
        media_obj, fsize, dur_s, fname = _extract_video_media(msg)
        if not media_obj:
            await msg.reply_text("⚠️ Video file bhejo (ya finish karne ke liye <code>done</code> likho).", parse_mode=ParseMode.HTML)
            raise ApplicationHandlerStop()

        sid = int(st["story_id"])
        day_num = int(st["day_num"])
        story = get_story(sid)
        tot = int(story["total_days"]) if story else 7
        file_id_to_save = str(media_obj.file_id)

        if get_vs_bool("short_auto_trim") and dur_s > 48 and fsize <= 20 * 1024 * 1024:
            ff = resolve_ffmpeg_exe()
            if ff:
                tmp_dir = tempfile.mkdtemp(prefix="elisha_trim_")
                try:
                    src_p = os.path.join(tmp_dir, "in.mp4")
                    out_p = os.path.join(tmp_dir, "out.mp4")
                    tg_f = await context.bot.get_file(file_id_to_save)
                    await tg_f.download_to_drive(custom_path=src_p)
                    ok = await asyncio.to_thread(_slice_single_clip_sync, ff, src_p, out_p, 0.0, 45.0, True)
                    if ok:
                        with open(out_p, "rb") as vf:
                            sm = await context.bot.send_video(
                                chat_id=user.id,
                                video=vf,
                                caption=f"✂️ Auto-trimmed Day {day_num} to 45s reel",
                                supports_streaming=True,
                                disable_notification=True,
                            )
                        if getattr(sm, "video", None):
                            file_id_to_save = sm.video.file_id
                            dur_s = 45
                except Exception:
                    pass
                finally:
                    shutil.rmtree(tmp_dir, ignore_errors=True)

        existing_ep = get_episode(sid, day_num)
        cached_caps = st.get("cached_caps") or []
        fb = FALLBACK_DAY_CAPTIONS[min(day_num - 1, len(FALLBACK_DAY_CAPTIONS) - 1)]
        if msg.caption and len([x for x in msg.caption.splitlines() if x.strip()]) >= 2:
            clines = [x.strip() for x in msg.caption.splitlines() if x.strip()]
            hk, hi, en = (clines[2] if len(clines) >= 3 else fb[0]), clines[0], clines[1]
        elif existing_ep and mode == "replace_clip":
            hk, hi, en = existing_ep["hook_title"], existing_ep["caption_hinglish"], existing_ep["caption_english"]
        elif len(cached_caps) >= day_num:
            c = cached_caps[day_num - 1]
            hk, hi, en = c["hook"], c["hinglish"], c["english"]
        else:
            hk, hi, en = fb[0], fb[1], fb[2]

        upsert_episode(sid, day_num, file_id_to_save, hi, en, hook_title=hk, duration_sec=dur_s)

        if mode == "replace_clip" or day_num >= tot:
            _VS_OWNER_STATE.pop(user.id, None)
            t, kb = _render_story_detail(sid)
            await msg.reply_text(f"✅ <b>Day {day_num}/{tot} Saved!</b>\n\n{t}", parse_mode=ParseMode.HTML, reply_markup=kb)
        else:
            nxt_day = day_num + 1
            st["day_num"] = nxt_day
            st["ts"] = time.time()
            await msg.reply_text(
                f"✅ <b>Day {day_num}/{tot} Saved!</b>\nAb <b>Day {nxt_day}/{tot}</b> ka clip bhejo (ya <code>done</code> likho).",
                parse_mode=ParseMode.HTML,
            )
        raise ApplicationHandlerStop()


# ============================================================
# AUTO-DAILY 7-DAY VIDEO STORY SCHEDULER
# ============================================================

async def _run_vs_scheduler_cycle(bot: Any) -> None:
    _VS_SCHED_STATE["last_tick_ts"] = time.time()
    _VS_SCHED_STATE["ticks"] = int(_VS_SCHED_STATE.get("ticks") or 0) + 1
    try:
        if _VS_BC_STATE["running"] or not get_vs_bool("auto_enabled"):
            return

        now = now_ist()
        tday = now.strftime("%Y-%m-%d")
        target_hm = normalize_hm_24h(get_vs_setting("auto_time") or "21:00", "21:00")
        if not _is_exact_minute_allowed(target_hm, now):
            return

        act = get_active_story()
        if not act:
            return
        sid = int(act["id"])
        if str(act.get("last_sent_date") or "") == tday:
            return

        tot = int(act.get("total_days") or 7)
        nxt_day = int(act.get("current_day") or 0) + 1
        if nxt_day > tot:
            return

        mem_key = f"{sid}:{nxt_day}:{tday}"
        if mem_key in _VS_AUTO_SENT_MEM:
            return

        ep = get_episode(sid, nxt_day)
        if not ep:
            _VS_AUTO_SENT_MEM.add(mem_key)
            for oid in get_owner_ids():
                try:
                    await bot.send_message(
                        chat_id=int(oid),
                        text=f"⚠️ <b>Video Story Reminder:</b> Active Story <b>{html.escape(act['title'])}</b> ka <b>Day {nxt_day}/{tot}</b> clip abhi uploaded nahi hai. /videostory se add karo!",
                        parse_mode=ParseMode.HTML,
                    )
                except Exception:
                    pass
            return

        _VS_AUTO_SENT_MEM.add(mem_key)
        _VS_BC_STATE["task"] = asyncio.create_task(
            run_video_story_broadcast(
                bot,
                sid,
                nxt_day,
                scope=get_vs_setting("broadcast_scope") or "dm_only",
                triggered_by="auto",
            )
        )
    except Exception as exc:
        _VS_SCHED_STATE["last_error"] = str(exc)[:120]
        logger.exception("Video Story scheduler cycle error")


async def _vs_scheduler_tick(context: ContextTypes.DEFAULT_TYPE) -> None:
    _VS_SCHED_STATE["mode"] = "job_queue"
    await _run_vs_scheduler_cycle(context.bot)


async def _vs_fallback_loop(bot: Any) -> None:
    _VS_SCHED_STATE["mode"] = "asyncio_loop"
    await asyncio.sleep(20)
    while True:
        try:
            await _run_vs_scheduler_cycle(bot)
        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("Video Story fallback loop error")
        await asyncio.sleep(20)




# ============================================================
# v99.1 ZERO-RENDER-RAM PRE-CUT IMPORT (TERMUX 2 GB+ BRIDGE)
# ============================================================

def verify_vs_import_hmac(raw_body: bytes, signature_hex: str) -> bool:
    import hashlib as _hl
    import hmac as _hm
    tok = (os.getenv("BOT_TOKEN") or "").strip()
    if not tok or not signature_hex:
        return False
    expected = _hm.new(tok.encode("utf-8"), raw_body, _hl.sha256).hexdigest()
    return _hm.compare_digest(expected, signature_hex.strip().lower())


async def import_precut_video_story(
    bot: Any | None,
    *,
    title: str,
    premise: str = "",
    episodes: list[dict[str, Any]],
    total_days: int = 7,
    source_mode: str = "termux_2gb",
    notify_owner: bool = True,
) -> dict[str, Any]:
    """Save 7 pre-sliced Telegram `file_id`s into dm_video_stories.db (0 video bytes on Render!)."""
    init_vs_db()
    clean_eps = [
        e for e in (episodes or [])
        if isinstance(e, dict) and str(e.get("file_id") or "").strip() and int(e.get("day") or 0) >= 1
    ]
    if not clean_eps:
        raise ValueError("No valid episodes with file_id provided.")

    t_clean = (title or "").strip()[:90] or f"ELISHA Reel Story ({format_ist_short_date()})"
    p_clean = (premise or "").strip()[:400]
    tot_d = max(1, min(14, int(total_days or len(clean_eps) or 7)))

    caps = await generate_bilingual_7day_captions(t_clean, p_clean, total_days=tot_d)
    story_id = create_story(t_clean, premise=p_clean, source_mode=source_mode[:40], total_days=tot_d)

    saved = 0
    for ep in clean_eps:
        d = int(ep["day"])
        fid = str(ep["file_id"]).strip()
        dur_s = int(ep.get("duration_sec") or 0)
        cap_obj = caps[min(d - 1, len(caps) - 1)]
        hk = str(ep.get("hook") or cap_obj["hook"])
        hi = str(ep.get("hinglish") or cap_obj["hinglish"])
        en = str(ep.get("english") or cap_obj["english"])
        upsert_episode(story_id, d, fid, hi, en, hook_title=hk, duration_sec=dur_s)
        saved += 1

    if not get_active_story():
        activate_story(story_id)

    _trigger_cloud_sync_bg("vs_termux_import")

    if notify_owner and bot is not None:
        t_panel, kb_panel = _render_story_detail(story_id)
        for oid in get_owner_ids():
            try:
                await bot.send_message(
                    chat_id=int(oid),
                    text=f"✅ <b>2 GB Termux Import Complete (0 MB Render RAM)!</b>\n\n{t_panel}",
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb_panel,
                )
            except Exception:
                pass

    return {"ok": True, "story_id": story_id, "episodes_saved": saved, "title": t_clean}


async def vsimport_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only fallback: `/vsimport <base64_payload>` to import pre-cut Termux file_ids."""
    import base64 as _b64

    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    raw_arg = " ".join(context.args or []).strip()
    if not raw_arg:
        await msg.reply_text(
            "📱 <b>Zero-RAM Termux Import</b>\n"
            "Termux me <code>python3 termux_reel_uploader.py</code> chalao — wo automatically Render par sync kar dega (ya fallback <code>/vsimport ...</code> code dega).",
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        if raw_arg.startswith("{"):
            data = json.loads(raw_arg)
        else:
            pad = "=" * (-len(raw_arg) % 4)
            data = json.loads(_b64.urlsafe_b64decode(raw_arg + pad).decode("utf-8"))
        res = await import_precut_video_story(
            context.bot,
            title=str(data.get("title") or ""),
            premise=str(data.get("premise") or ""),
            episodes=list(data.get("episodes") or []),
            total_days=int(data.get("total_days") or 7),
            source_mode=str(data.get("source_mode") or "termux_cmd"),
            notify_owner=False,
        )
        t_panel, kb_panel = _render_story_detail(int(res["story_id"]))
        await msg.reply_text(
            f"✅ <b>Imported {res['episodes_saved']} Clips (0 MB Render RAM)!</b>\n\n{t_panel}",
            parse_mode=ParseMode.HTML,
            reply_markup=kb_panel,
        )
    except Exception as exc:
        await msg.reply_text(f"❌ Invalid import payload: <code>{html.escape(str(exc)[:220])}</code>", parse_mode=ParseMode.HTML)


def register_dm_video_story(application: Application) -> None:
    init_vs_db()
    cancel_legacy_subah_raat_once()

    application.add_handler(
        CommandHandler(["videostory", "dmstory"], videostory_command, filters=filters.ChatType.PRIVATE),
        group=-5,
    )
    application.add_handler(
        CommandHandler("vsimport", vsimport_command, filters=filters.ChatType.PRIVATE),
        group=-5,
    )
    application.add_handler(
        CallbackQueryHandler(vs_public_user_callback, pattern=r"^vs:(?:start|ep):"),
        group=-5,
    )
    application.add_handler(
        CallbackQueryHandler(vs_admin_callback, pattern=r"^vs:(?:home|admin:)"),
        group=-5,
    )
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, vs_owner_input_handler),
        group=-4,
    )

    if getattr(application, "job_queue", None) is not None:
        application.job_queue.run_repeating(
            _vs_scheduler_tick,
            interval=20,
            first=20,
            name="elisha_dm_video_story_scheduler",
        )
        _VS_SCHED_STATE["mode"] = "job_queue"
    else:
        orig_pi = getattr(application, "post_init", None)

        async def _vs_post_init(app: Application) -> None:
            if callable(orig_pi):
                r = orig_pi(app)
                if asyncio.iscoroutine(r):
                    await r
            t = _VS_SCHED_STATE.get("loop_task")
            if t is None or t.done():
                _VS_SCHED_STATE["loop_task"] = asyncio.get_running_loop().create_task(_vs_fallback_loop(app.bot))

        try:
            application.post_init = _vs_post_init  # type: ignore[method-assign]
        except Exception:
            pass

    logger.info("ELISHA 7-Day Video Story Reels Engine (/videostory v99.1) registered successfully.")

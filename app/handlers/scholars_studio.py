"""ELISHA — Scholars Kingdom Smart Studio Pro (Owner DM Cockpit).

Upgrades /scholars with:
- Full Telegram Quote support (native Quote, Expandable Quote, HTML <blockquote> / <blockquote expandable>, Bold/Italic/Spoiler/Custom Emoji)
- One-Tap Member Sync Engine (Smart DM/DB Sync + Deep Group Members Sync + Live Passive DM Auto-Capture)
- Custom Photo / Default Poster / Text-Only media switching (Render-safe file_id + local cache)
- AI Smart Caption Engine (6 Presets + Vision-from-Photo + Quote-Styled Polish + Custom Prompt)
- Manual Caption + Custom CTA Button + Live Preview + Reusable Templates
- Single Group, Forum Topic, All-Groups Blast, and synced 100/Wave DM Broadcast Pro
- Full Live Analytics & Stats Dashboard (Audience Growth, Batch Engine, Lifetime History, PDF Fetch)
"""
from __future__ import annotations

import asyncio
import base64
import html as html_lib
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.config.owners import get_owner_ids as _elisha_get_owner_ids
from app.db.session import SessionLocal
from app.models.group import Group

logger = logging.getLogger("elisha.scholars_studio")

OWNER_IDS = _elisha_get_owner_ids()
IST = ZoneInfo("Asia/Kolkata")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DEFAULT_IMAGE_PATH = ROOT / "assets" / "scholars_kingdom.png"
CUSTOM_PHOTO_PATH = DATA_DIR / "scholars_custom_poster.jpg"
NO_PHOTO_SENTINEL = DATA_DIR / ".scholars_text_only_no_photo"

STUDIO_CONFIG_PATH = DATA_DIR / "scholars_studio_config.json"
STUDIO_STATS_PATH = DATA_DIR / "scholars_studio_stats.json"
REGISTRY_PATH = DATA_DIR / "scholars_dm_recipients.json"

DEFAULT_INVITE_URL = "https://t.me/+gzXGiAmYd0A0NzVl"
DEFAULT_BUTTON_TEXT = "✨ Take Me There"
DEFAULT_CAPTION = """👑 SCHOLAR'S KINGDOM

📚 A focused community for NEET aspirants.

📝 Daily quizzes & PYQs
📖 Notes & study material
💬 Doubt discussions
🎯 Daily targets
🏆 Focused NEET community

🔥 Serious preparation. Genuine students. One goal.

Join Scholars Kingdom and stay consistent! 🚀"""

PENDING_KEY = "scholars_studio_pending"
AI_DRAFT_KEY = "scholars_studio_ai_draft"
PENDING_TTL_SEC = 900  # 15 minutes

_SYSTEM_IGNORE_IDS = {777000, 1087968824, 136817688, 5443619563}
_SYNC_LOCK = asyncio.Lock()
_SEEN_DM_UIDS: set[int] = set()
_SEEN_DM_LOADED = False

_TG_HTML_TAG_RE = re.compile(
    r"</?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|a|blockquote|tg-spoiler|tg-emoji)(?:\s[^>]*)?>",
    re.I,
)
_FORMATTING_ENTITY_TYPES = {
    "bold",
    "italic",
    "underline",
    "strikethrough",
    "spoiler",
    "code",
    "pre",
    "text_link",
    "blockquote",
    "expandable_blockquote",
    "custom_emoji",
}

AI_STYLES: dict[str, tuple[str, str]] = {
    "hype": (
        "🔥 NEET Hype & Energy",
        "High-energy, exciting NEET aspirant community invite with crisp emojis, a sleek Telegram <blockquote> highlight box, and strong momentum.",
    ),
    "royal": (
        "💎 Premium Royal Pro",
        "Clean, authoritative, prestigious 'Scholar's Kingdom' brand tone — sleek spacing, <b>bold header</b>, classy <blockquote> highlight, serious academic energy.",
    ),
    "motivational": (
        "🎯 Motivational & Discipline",
        "Deeply inspiring NEET rank-focused tone emphasizing daily consistency, PYQs, discipline, with an inspiring <blockquote> quote.",
    ),
    "urgent": (
        "🚨 Urgent / FOMO Alert",
        "Action-driven alert emphasizing daily live quizzes, tests, notes, and not missing today's target, with a crisp <blockquote> summary.",
    ),
    "hinglish": (
        "🇮🇳 Natural Hinglish",
        "Warm, relatable contemporary Indian Hinglish (Latin script only, natural student vibe like a topper peer — never cheesy), with a neat <blockquote> highlight.",
    ),
    "short": (
        "⚡ Short & Punchy",
        "Ultra-crisp 4 to 6 short lines, instant hook, minimal fluff, high click-through CTA.",
    ),
}


# ==============================================================================
# TELEGRAM QUOTE & HTML FORMATTING ENGINE (UTF-16 SAFE)
# ==============================================================================
def has_telegram_html(text: str) -> bool:
    return bool(_TG_HTML_TAG_RE.search(str(text or "")))


def has_telegram_quote(text: str) -> bool:
    return bool(re.search(r"<blockquote(?:\s+expandable)?>", str(text or ""), re.I))


def visible_text_len(text: str) -> int:
    """Return Telegram visible character count (excluding HTML markup tags)."""
    s = str(text or "")
    if not has_telegram_html(s):
        return len(s)
    plain = re.sub(r"<[^>]+>", "", s)
    return len(html_lib.unescape(plain))


def strip_html_tags(text: str) -> str:
    return html_lib.unescape(re.sub(r"<[^>]+>", "", str(text or "")))


def _entity_open_close(ent: Any) -> tuple[str, str] | None:
    etype = str(getattr(ent, "type", "") or "").lower()
    if etype == "bold":
        return "<b>", "</b>"
    if etype == "italic":
        return "<i>", "</i>"
    if etype == "underline":
        return "<u>", "</u>"
    if etype == "strikethrough":
        return "<s>", "</s>"
    if etype == "spoiler":
        return "<tg-spoiler>", "</tg-spoiler>"
    if etype == "code":
        return "<code>", "</code>"
    if etype == "pre":
        lang = str(getattr(ent, "language", "") or "").strip()
        if lang:
            return f'<pre><code class="language-{html_escape(lang, quote=True)}">', "</code></pre>"
        return "<pre>", "</pre>"
    if etype == "text_link":
        url = str(getattr(ent, "url", "") or "").strip()
        if url:
            return f'<a href="{html_escape(url, quote=True)}">', "</a>"
        return None
    if etype == "blockquote":
        return "<blockquote>", "</blockquote>"
    if etype == "expandable_blockquote":
        return "<blockquote expandable>", "</blockquote>"
    if etype == "custom_emoji":
        eid = str(getattr(ent, "custom_emoji_id", "") or "").strip()
        if eid:
            return f'<tg-emoji emoji-id="{html_escape(eid, quote=True)}">', "</tg-emoji>"
        return None
    return None


def extract_telegram_formatted_text(text: str | None, entities: Sequence[Any] | None) -> str:
    """Preserve native Telegram formatting (Quotes, Expandable Quotes, Bold, Italic, Spoiler, Links, Custom Emoji)."""
    raw = str(text or "")
    if not raw:
        return ""

    fmt_entities = []
    for idx, ent in enumerate(entities or []):
        etype = str(getattr(ent, "type", "") or "").lower()
        if etype in _FORMATTING_ENTITY_TYPES:
            tags = _entity_open_close(ent)
            if tags is not None:
                off = int(getattr(ent, "offset", 0) or 0)
                length = int(getattr(ent, "length", 0) or 0)
                if length > 0:
                    fmt_entities.append((off, off + length, idx, tags[0], tags[1]))

    if not fmt_entities:
        return raw.strip()

    raw_u16 = raw.encode("utf-16-le")
    total_u16 = len(raw_u16) // 2

    def _slice_u16(a: int, b: int) -> str:
        a = max(0, min(total_u16, a))
        b = max(a, min(total_u16, b))
        return raw_u16[a * 2 : b * 2].decode("utf-16-le", errors="replace")

    opens: dict[int, list[tuple[int, int, str, str]]] = {}
    closes: dict[int, list[tuple[int, int, str, str]]] = {}
    points: set[int] = {0, total_u16}

    for start, end, idx, otag, ctag in fmt_entities:
        start = max(0, min(total_u16, start))
        end = max(start, min(total_u16, end))
        if end <= start:
            continue
        points.add(start)
        points.add(end)
        opens.setdefault(start, []).append((-end, idx, otag, ctag))
        closes.setdefault(end, []).append((start, -idx, otag, ctag))

    sorted_pts = sorted(points)
    out_parts: list[str] = []
    active_stack: list[tuple[int, int, str, str]] = []

    for i, pt in enumerate(sorted_pts):
        if pt in closes:
            ending_keys = {(s, -neg_idx) for s, neg_idx, _, _ in closes[pt]}
            reopen: list[tuple[int, int, str, str]] = []
            while active_stack and any((s, idx) in ending_keys for s, idx, _, _ in active_stack):
                top = active_stack.pop()
                out_parts.append(top[3])
                if (top[0], top[1]) not in ending_keys:
                    reopen.append(top)
            for item in reversed(reopen):
                out_parts.append(item[2])
                active_stack.append(item)

        if pt in opens:
            for neg_end, idx, otag, ctag in sorted(opens[pt]):
                out_parts.append(otag)
                active_stack.append((pt, idx, otag, ctag))

        if i + 1 < len(sorted_pts):
            seg = _slice_u16(pt, sorted_pts[i + 1])
            if seg:
                out_parts.append(html_escape(seg, quote=False))

    while active_stack:
        out_parts.append(active_stack.pop()[3])

    return "".join(out_parts).strip()


def sanitize_telegram_html(text: str) -> str:
    """Keep valid Telegram HTML tags intact while escaping bare ampersands."""
    s = str(text or "").strip()
    if not s:
        return s
    return re.sub(r"&(?!(?:amp|lt|gt|quot|#\d+|#x[0-9a-fA-F]+);)", "&amp;", s)


def safe_truncate_html(text: str, max_visible: int) -> str:
    """Truncate text to max_visible characters without breaking open HTML tags like <blockquote>."""
    s = str(text or "").strip()
    if visible_text_len(s) <= max_visible:
        return s
    if not has_telegram_html(s):
        return s[: max(1, max_visible - 3)].rstrip() + "..."

    token_re = re.compile(r"(<[^>]+>|&[a-zA-Z0-9#]+;|[^<&]+)")
    open_stack: list[str] = []
    out: list[str] = []
    vis = 0
    budget = max(1, max_visible - 3)

    for m in token_re.finditer(s):
        tok = m.group(0)
        if tok.startswith("<") and tok.endswith(">"):
            out.append(tok)
            m_tag = re.match(r"<\s*(/?)\s*([a-zA-Z0-9-]+)", tok)
            if m_tag:
                is_close, tname = bool(m_tag.group(1)), m_tag.group(2).lower()
                if is_close:
                    for k in range(len(open_stack) - 1, -1, -1):
                        if open_stack[k] == tname:
                            open_stack.pop(k)
                            break
                elif not tok.endswith("/>"):
                    open_stack.append(tname)
        elif tok.startswith("&") and tok.endswith(";"):
            if vis + 1 > budget:
                break
            out.append(tok)
            vis += 1
        else:
            rem = budget - vis
            if rem <= 0:
                break
            if len(tok) <= rem:
                out.append(tok)
                vis += len(tok)
            else:
                out.append(tok[:rem].rstrip())
                vis = budget
                break

    out.append("...")
    for tname in reversed(open_stack):
        out.append(f"</{tname}>")
    return "".join(out)


def wrap_caption_as_quote(caption: str, *, expandable: bool = False) -> str:
    """Wrap caption body in Telegram <blockquote> or <blockquote expandable>."""
    s = str(caption or "").strip()
    if not s:
        return s
    unwrapped = re.sub(r"</?blockquote(?:\s+expandable)?>", "", s, flags=re.I).strip()
    open_tag = "<blockquote expandable>" if expandable else "<blockquote>"
    lines = unwrapped.splitlines()
    if len(lines) >= 3 and lines[0].strip():
        header = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        return f"{header}\n\n{open_tag}{body}</blockquote>"
    return f"{open_tag}{unwrapped}</blockquote>"


# ==============================================================================
# JSON PERSISTENCE HELPERS
# ==============================================================================
def _atomic_write_json(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except Exception as exc:
        logger.warning("Failed writing %s: %s", path.name, exc)


def load_studio_config() -> dict[str, Any]:
    default: dict[str, Any] = {
        "media_mode": "default_poster",
        "custom_photo_file_id": "",
        "caption": DEFAULT_CAPTION,
        "caption_source": "default",
        "button_enabled": True,
        "button_text": DEFAULT_BUTTON_TEXT,
        "button_url": DEFAULT_INVITE_URL,
        "templates": [],
        "updated_at": "",
    }
    try:
        if STUDIO_CONFIG_PATH.exists():
            raw = json.loads(STUDIO_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = {**default, **raw}
                if not isinstance(merged.get("templates"), list):
                    merged["templates"] = []
                return merged
    except Exception as exc:
        logger.warning("Failed loading studio config: %s", exc)
    return default


def save_studio_config(cfg: dict[str, Any]) -> None:
    cfg["updated_at"] = datetime.now(IST).isoformat(timespec="seconds")
    _atomic_write_json(STUDIO_CONFIG_PATH, cfg)


def load_studio_stats() -> dict[str, Any]:
    default: dict[str, Any] = {
        "total_group_sends": 0,
        "total_group_failed": 0,
        "total_dm_campaigns": 0,
        "total_dm_targeted": 0,
        "total_ai_generations": 0,
        "ai_style_counts": {},
        "group_counts": {},
        "history": [],
        "last_broadcast_at": "",
        "last_broadcast_summary": "",
        "last_sync_at": "",
        "last_sync_summary": "",
    }
    try:
        if STUDIO_STATS_PATH.exists():
            raw = json.loads(STUDIO_STATS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = {**default, **raw}
                if not isinstance(merged.get("history"), list):
                    merged["history"] = []
                if not isinstance(merged.get("group_counts"), dict):
                    merged["group_counts"] = {}
                if not isinstance(merged.get("ai_style_counts"), dict):
                    merged["ai_style_counts"] = {}
                return merged
    except Exception as exc:
        logger.warning("Failed loading studio stats: %s", exc)
    return default


def save_studio_stats(stats: dict[str, Any]) -> None:
    stats["history"] = (stats.get("history") or [])[:30]
    _atomic_write_json(STUDIO_STATS_PATH, stats)


def _record_event(kind: str, summary: str, **meta: Any) -> None:
    st = load_studio_stats()
    now_str = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    st["last_broadcast_at"] = now_str
    st["last_broadcast_summary"] = summary
    entry = {"time": now_str, "kind": kind, "summary": summary, **meta}
    st["history"] = [entry] + list(st.get("history") or [])[:29]
    save_studio_stats(st)


def _record_group_send(
    group_id: int,
    title: str,
    ok: bool,
    topic_id: int | None = None,
    media_mode: str = "",
    caption_source: str = "",
) -> None:
    st = load_studio_stats()
    now_str = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    if ok:
        st["total_group_sends"] = int(st.get("total_group_sends") or 0) + 1
        gc = st.setdefault("group_counts", {})
        cur = gc.get(str(group_id)) or {"title": title, "count": 0, "last_at": ""}
        cur["title"] = title or cur.get("title") or str(group_id)
        cur["count"] = int(cur.get("count") or 0) + 1
        cur["last_at"] = now_str
        gc[str(group_id)] = cur
    else:
        st["total_group_failed"] = int(st.get("total_group_failed") or 0) + 1
    tag = f"Topic {topic_id}" if topic_id else "General"
    summary = f"{'✅' if ok else '❌'} Group: {title} ({tag})"
    st["last_broadcast_at"] = now_str
    st["last_broadcast_summary"] = summary
    st["history"] = [
        {
            "time": now_str,
            "kind": "group",
            "summary": summary,
            "ok": ok,
            "media": media_mode,
            "caption": caption_source,
        }
    ] + list(st.get("history") or [])[:29]
    save_studio_stats(st)


def _record_ai_gen(style_key: str) -> None:
    st = load_studio_stats()
    st["total_ai_generations"] = int(st.get("total_ai_generations") or 0) + 1
    sc = st.setdefault("ai_style_counts", {})
    sc[style_key] = int(sc.get(style_key) or 0) + 1
    save_studio_stats(st)


# ==============================================================================
# MEMBER SYNC ENGINE (SMART DM/DB SYNC + DEEP GROUP SYNC + LIVE AUTO-CAPTURE)
# ==============================================================================
def _is_valid_human_uid(uid: Any, *, bot_id: int | None = None) -> int | None:
    try:
        val = int(str(uid).strip())
    except (TypeError, ValueError):
        return None
    if val <= 10000 or val in _SYSTEM_IGNORE_IDS or val in OWNER_IDS:
        return None
    if bot_id is not None and val == int(bot_id):
        return None
    return val


def _load_registry_dict() -> dict[str, dict[str, Any]]:
    try:
        if REGISTRY_PATH.exists():
            raw = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    except Exception as exc:
        logger.warning("Failed reading scholars registry: %s", exc)
    return {}


def _save_registry_dict(reg: dict[str, dict[str, Any]]) -> None:
    global _SEEN_DM_UIDS, _SEEN_DM_LOADED
    _atomic_write_json(REGISTRY_PATH, reg)
    _SEEN_DM_UIDS = {int(k) for k in reg.keys() if str(k).isdigit()}
    _SEEN_DM_LOADED = True


def _merge_candidate(
    reg: dict[str, dict[str, Any]],
    uid: int,
    *,
    first_name: str = "",
    last_name: str = "",
    username: str = "",
    started_at: str = "",
    source: str = "sync",
) -> tuple[bool, bool]:
    """Merge a user into registry dict. Returns (added_new, enriched_existing)."""
    key = str(uid)
    clean_uname = str(username or "").strip().lstrip("@")
    clean_fn = str(first_name or "").strip()
    clean_ln = str(last_name or "").strip()
    clean_dt = str(started_at or "").strip()

    if key not in reg:
        reg[key] = {
            "first_name": clean_fn,
            "last_name": clean_ln,
            "username": clean_uname or None,
            "started_at": clean_dt or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": source,
        }
        return True, False

    cur = reg[key]
    enriched = False
    if clean_fn and not str(cur.get("first_name") or "").strip():
        cur["first_name"] = clean_fn
        enriched = True
    if clean_ln and not str(cur.get("last_name") or "").strip():
        cur["last_name"] = clean_ln
        enriched = True
    if clean_uname and not str(cur.get("username") or "").strip():
        cur["username"] = clean_uname
        enriched = True
    if clean_dt and not str(cur.get("started_at") or "").strip():
        cur["started_at"] = clean_dt
        enriched = True
    return False, enriched


def _collect_sqlite_files() -> list[Path]:
    found: dict[Path, Path] = {}
    for folder in (ROOT, DATA_DIR):
        if not folder.exists():
            continue
        for pat in ("*.db", "*.sqlite", "*.sqlite3"):
            for p in folder.glob(pat):
                if p.is_file() and p.stat().st_size > 0:
                    rp = p.resolve()
                    found[rp] = rp
    # Exclude huge question-bank DBs that contain zero user records
    return [
        p for p in sorted(found.values(), key=lambda x: x.name.lower())
        if "question_bank" not in p.name.lower()
    ]


def _scan_sqlite_sync(
    reg: dict[str, dict[str, Any]],
    *,
    include_groups: bool,
    bot_id: int | None = None,
) -> dict[str, Any]:
    """Schema-adaptive read-only scan across all ELISHA SQLite databases."""
    added_by_source: dict[str, int] = {}
    enriched_total = 0
    dbs_scanned = 0
    tables_scanned = 0

    def _bump(label: str, added: bool, enriched: bool) -> None:
        nonlocal enriched_total
        if added:
            added_by_source[label] = added_by_source.get(label, 0) + 1
        if enriched:
            enriched_total += 1

    # Always scan user-profile tables FIRST so we capture names/usernames before bare ID lists
    dm_table_hints = (
        "dm", "private", "promo", "scholar", "join_req", "countdown", "verify",
        "contact_owner", "whisper", "miniapp", "student", "subscriber", "invite",
        "start", "broadcast", "recipient", "session", "login", "account",
    )
    group_table_hints = (
        "group_welcome", "group_warning", "group_ai", "group_personal",
        "member_track", "ban_word", "approved_group", "poll_answer", "quiz_attempt",
        "quiz_score", "leaderboard", "tracker", "warning", "chup", "mute", "clear_message",
    )

    for db_path in _collect_sqlite_files():
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
            cur = con.cursor()
            tables = [
                r[0] for r in cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            ]
        except Exception as exc:
            logger.debug("Skipping DB %s: %s", db_path.name, exc)
            continue

        dbs_scanned += 1
        try:
            # Sort so 'users' and DM tables come before group/log tables
            def _tbl_priority(name: str) -> tuple[int, str]:
                low = name.lower()
                if low in ("users", "user", "dm_users", "miniapp_users"):
                    return (0, low)
                if any(h in low for h in dm_table_hints):
                    return (1, low)
                if "chat_history" in low or "message" in low:
                    return (2, low)
                if low == "groups":
                    return (4, low)
                return (3, low)

            for tbl in sorted(tables, key=_tbl_priority):
                low_tbl = tbl.lower()
                try:
                    col_rows = cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()
                    cols = [str(c[1]) for c in col_rows]
                    col_map = {c.lower(): c for c in cols}
                except Exception:
                    continue

                # Case A: groups.member_ids JSON array (Deep Sync only)
                if low_tbl == "groups" and "member_ids" in col_map:
                    if not include_groups:
                        continue
                    tables_scanned += 1
                    try:
                        for (raw_mids,) in cur.execute(f'SELECT "{col_map["member_ids"]}" FROM "{tbl}" WHERE "{col_map["member_ids"]}" IS NOT NULL'):
                            if not raw_mids:
                                continue
                            try:
                                parsed = json.loads(raw_mids) if isinstance(raw_mids, str) else raw_mids
                            except Exception:
                                parsed = re.findall(r"\b\d{5,15}\b", str(raw_mids))
                            if isinstance(parsed, list):
                                for item in parsed:
                                    uid = _is_valid_human_uid(item, bot_id=bot_id)
                                    if uid is not None:
                                        a, e = _merge_candidate(reg, uid, source="group_members")
                                        _bump("Groups member_ids", a, e)
                    except Exception:
                        pass
                    continue

                # Determine candidate user_id column
                uid_col = None
                for cand in ("user_id", "telegram_id", "tg_user_id", "tg_id", "sender_id", "member_id", "from_user_id"):
                    if cand in col_map:
                        uid_col = col_map[cand]
                        break
                if uid_col is None and low_tbl in ("users", "user", "dm_users", "miniapp_users", "students") and "id" in col_map:
                    uid_col = col_map["id"]
                if uid_col is None and any(h in low_tbl for h in ("dm", "private", "scholar", "recipient", "promo")) and "chat_id" in col_map:
                    uid_col = col_map["chat_id"]

                if uid_col is None:
                    continue

                is_users_tbl = low_tbl in ("users", "user", "dm_users", "miniapp_users", "students")
                is_dm_tbl = any(h in low_tbl for h in dm_table_hints)
                is_group_only_tbl = any(h in low_tbl for h in group_table_hints)
                has_chat_type = "chat_type" in col_map
                has_chat_id = "chat_id" in col_map

                # Decide whether to scan this table in Smart vs Deep mode
                where_parts: list[str] = [f'"{uid_col}" IS NOT NULL']
                if "is_bot" in col_map:
                    where_parts.append(f'COALESCE("{col_map["is_bot"]}", 0) = 0')

                source_tag = "dm_db"
                source_label = f"{db_path.name}:{tbl}"

                if is_users_tbl:
                    source_tag = "users_db"
                    source_label = f"DB users ({db_path.name})"
                elif is_dm_tbl:
                    source_tag = "dm_db"
                    source_label = f"DM tables ({db_path.name})"
                    if has_chat_type and not include_groups:
                        where_parts.append(f'LOWER(COALESCE("{col_map["chat_type"]}", \'private\')) = \'private\'')
                    elif has_chat_id and col_map["chat_id"] != uid_col and not include_groups:
                        where_parts.append(f'"{col_map["chat_id"]}" > 0')
                elif has_chat_type:
                    if not include_groups:
                        where_parts.append(f'LOWER("{col_map["chat_type"]}") = \'private\'')
                        source_tag = "dm_history"
                        source_label = f"Private history ({db_path.name})"
                    else:
                        source_tag = "group_history"
                        source_label = f"Chat history ({db_path.name})"
                elif has_chat_id and col_map["chat_id"] != uid_col:
                    if not include_groups:
                        where_parts.append(f'"{col_map["chat_id"]}" > 0')
                        source_tag = "dm_history"
                        source_label = f"Private logs ({db_path.name})"
                    else:
                        source_tag = "group_activity"
                        source_label = f"Group activity ({db_path.name})"
                elif is_group_only_tbl:
                    if not include_groups:
                        continue
                    source_tag = "group_activity"
                    source_label = f"Group records ({db_path.name})"
                else:
                    if not include_groups:
                        continue
                    source_tag = "other_db"

                fn_col = col_map.get("first_name") or col_map.get("full_name") or col_map.get("name") or col_map.get("sender_name")
                ln_col = col_map.get("last_name")
                un_col = col_map.get("username") or col_map.get("sender_username")
                dt_col = col_map.get("started_at") or col_map.get("created_at") or col_map.get("first_seen") or col_map.get("updated_at")

                sel_cols = [f'"{uid_col}"']
                sel_cols.append(f'"{fn_col}"' if fn_col else "NULL")
                sel_cols.append(f'"{ln_col}"' if ln_col else "NULL")
                sel_cols.append(f'"{un_col}"' if un_col else "NULL")
                sel_cols.append(f'"{dt_col}"' if dt_col else "NULL")

                sql = f'SELECT DISTINCT {", ".join(sel_cols)} FROM "{tbl}" WHERE {" AND ".join(where_parts)}'
                tables_scanned += 1
                try:
                    for uid_val, fn_val, ln_val, un_val, dt_val in cur.execute(sql):
                        uid = _is_valid_human_uid(uid_val, bot_id=bot_id)
                        if uid is None:
                            continue
                        a, e = _merge_candidate(
                            reg,
                            uid,
                            first_name=str(fn_val or ""),
                            last_name=str(ln_val or ""),
                            username=str(un_val or ""),
                            started_at=str(dt_val or ""),
                            source=source_tag,
                        )
                        _bump(source_label, a, e)
                except Exception:
                    continue
        finally:
            try:
                con.close()
            except Exception:
                pass

    # Also scan JSON caches in data/ (e.g., scholars_dm_profiles.json, dm_invite*, join_req*, etc.)
    if DATA_DIR.exists():
        for jp in sorted(DATA_DIR.glob("*.json")):
            low_n = jp.name.lower()
            if jp.resolve() == REGISTRY_PATH.resolve():
                continue
            if not any(k in low_n for k in ("profile", "dm", "recipient", "scholar", "invite", "promo", "verify", "countdown", "user")):
                continue
            if any(k in low_n for k in ("config", "stats", "state", "setting", "catalog")):
                continue
            try:
                raw = json.loads(jp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(raw, dict):
                for k, v in raw.items():
                    uid = _is_valid_human_uid(k, bot_id=bot_id)
                    if uid is not None and isinstance(v, dict):
                        if v.get("is_bot"):
                            continue
                        a, e = _merge_candidate(
                            reg,
                            uid,
                            first_name=str(v.get("first_name") or v.get("name") or ""),
                            last_name=str(v.get("last_name") or ""),
                            username=str(v.get("username") or ""),
                            started_at=str(v.get("started_at") or v.get("created_at") or ""),
                            source="json_cache",
                        )
                        _bump(f"JSON ({jp.name})", a, e)

    return {
        "added_by_source": added_by_source,
        "enriched": enriched_total,
        "dbs_scanned": dbs_scanned,
        "tables_scanned": tables_scanned,
    }


async def sync_scholars_members(
    bot=None,
    *,
    include_groups: bool = False,
    include_telethon_dialogs: bool = True,
) -> dict[str, Any]:
    """Sync all missing ELISHA members into data/scholars_dm_recipients.json cleanly."""
    from app.handlers import scholars_promo as sp

    async with _SYNC_LOCK:
        bot_id = int(getattr(bot, "id", 0) or 0) or None
        reg = _load_registry_dict()
        before_count = len([k for k in reg if _is_valid_human_uid(k, bot_id=bot_id) is not None])

        # 1. Scan all SQLite DBs & JSON caches in a worker thread
        scan_res = await asyncio.to_thread(
            _scan_sqlite_sync,
            reg,
            include_groups=include_groups,
            bot_id=bot_id,
        )

        # 2. Optional: Scan live Telethon private dialogs if userbot is connected
        telethon_added = 0
        if include_telethon_dialogs:
            try:
                client = sp._get_live_telethon_client()
                if client is not None and getattr(client, "is_connected", lambda: False)():
                    async for dialog in client.iter_dialogs(limit=1500):
                        if getattr(dialog, "is_user", False):
                            ent = getattr(dialog, "entity", None)
                            if ent is None or getattr(ent, "bot", False) or getattr(ent, "deleted", False):
                                continue
                            uid = _is_valid_human_uid(getattr(ent, "id", None), bot_id=bot_id)
                            if uid is None:
                                continue
                            a, e = _merge_candidate(
                                reg,
                                uid,
                                first_name=str(getattr(ent, "first_name", "") or ""),
                                last_name=str(getattr(ent, "last_name", "") or ""),
                                username=str(getattr(ent, "username", "") or ""),
                                source="telethon_dm",
                            )
                            if a:
                                telethon_added += 1
                            if e:
                                scan_res["enriched"] += 1
            except Exception as exc:
                logger.debug("Telethon dialog sync skipped: %s", exc)

        if telethon_added > 0:
            scan_res["added_by_source"]["Telethon Private Dialogs"] = telethon_added

        # Remove owner IDs / invalid system IDs if any slipped in earlier
        cleaned_reg = {
            k: v for k, v in reg.items()
            if _is_valid_human_uid(k, bot_id=bot_id) is not None and isinstance(v, dict)
        }
        after_count = len(cleaned_reg)
        added_total = max(0, after_count - before_count)

        if added_total > 0 or scan_res["enriched"] > 0 or len(cleaned_reg) != len(reg):
            _save_registry_dict(cleaned_reg)

        mode_label = "Deep Sync (+ Groups)" if include_groups else "Smart DM/DB Sync"
        summary = f"🔄 {mode_label}: {before_count} → {after_count} (+{added_total} new, {scan_res['enriched']} enriched)"
        st = load_studio_stats()
        st["last_sync_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
        st["last_sync_summary"] = summary
        save_studio_stats(st)
        _record_event("sync", summary, before=before_count, after=after_count, added=added_total)

        return {
            "before": before_count,
            "after": after_count,
            "added": added_total,
            "enriched": scan_res["enriched"],
            "added_by_source": scan_res["added_by_source"],
            "dbs_scanned": scan_res["dbs_scanned"],
            "tables_scanned": scan_res["tables_scanned"],
            "mode_label": mode_label,
        }


async def scholars_passive_dm_registry_capture(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Zero-overhead passive capture: auto-registers any private DM user into scholars_dm_recipients.json."""
    global _SEEN_DM_UIDS, _SEEN_DM_LOADED
    chat = update.effective_chat
    user = update.effective_user
    if not chat or chat.type != "private" or not user or getattr(user, "is_bot", False):
        return
    uid = _is_valid_human_uid(user.id, bot_id=getattr(context.bot, "id", None))
    if uid is None:
        return

    if not _SEEN_DM_LOADED:
        reg = _load_registry_dict()
        _SEEN_DM_UIDS = {int(k) for k in reg.keys() if str(k).isdigit()}
        _SEEN_DM_LOADED = True

    if uid in _SEEN_DM_UIDS:
        return

    async with _SYNC_LOCK:
        if uid in _SEEN_DM_UIDS:
            return
        reg = _load_registry_dict()
        _merge_candidate(
            reg,
            uid,
            first_name=str(getattr(user, "first_name", "") or ""),
            last_name=str(getattr(user, "last_name", "") or ""),
            username=str(getattr(user, "username", "") or ""),
            source="live_dm",
        )
        _save_registry_dict(reg)


# ==============================================================================
# SYNC WITH EXISTING scholars_promo.py (100/WAVE ENGINE + TELETHON)
# ==============================================================================
def build_cta_markup(cfg: dict[str, Any]) -> InlineKeyboardMarkup | None:
    if not cfg.get("button_enabled", True):
        return None
    try:
        from app.services.easy_buttons_pro import build_easy_buttons_markup
        eb = build_easy_buttons_markup("scholars_studio_cta", chat_id=0, is_group=True)
        if eb is not None:
            return eb
    except Exception:
        pass
    label = str(cfg.get("button_text") or DEFAULT_BUTTON_TEXT).strip() or DEFAULT_BUTTON_TEXT
    url = str(cfg.get("button_url") or DEFAULT_INVITE_URL).strip() or DEFAULT_INVITE_URL
    if not re.match(r"^https?://", url, re.I):
        url = DEFAULT_INVITE_URL
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, url=url)]])


async def ensure_custom_photo_on_disk(bot, cfg: dict[str, Any]) -> Path | None:
    """Ensure active photo exists on local disk (auto-downloads from file_id after Render restarts)."""
    mode = cfg.get("media_mode", "default_poster")
    if mode == "text_only":
        return None
    if mode == "custom_photo":
        if CUSTOM_PHOTO_PATH.exists() and CUSTOM_PHOTO_PATH.stat().st_size > 0:
            return CUSTOM_PHOTO_PATH
        fid = str(cfg.get("custom_photo_file_id") or "").strip()
        if fid and bot is not None:
            try:
                CUSTOM_PHOTO_PATH.parent.mkdir(parents=True, exist_ok=True)
                tg_file = await bot.get_file(fid)
                await tg_file.download_to_drive(custom_path=str(CUSTOM_PHOTO_PATH))
                if CUSTOM_PHOTO_PATH.exists() and CUSTOM_PHOTO_PATH.stat().st_size > 0:
                    return CUSTOM_PHOTO_PATH
            except Exception as exc:
                logger.warning("Could not restore custom photo from file_id: %s", exc)
        return DEFAULT_IMAGE_PATH if DEFAULT_IMAGE_PATH.exists() else None
    return DEFAULT_IMAGE_PATH if DEFAULT_IMAGE_PATH.exists() else None


def _active_caption_for_send(cfg: dict[str, Any]) -> str:
    cap = sanitize_telegram_html(str(cfg.get("caption") or DEFAULT_CAPTION).strip() or DEFAULT_CAPTION)
    max_vis = 4090 if cfg.get("media_mode") == "text_only" else 1020
    return safe_truncate_html(cap, max_vis)


async def sync_to_promo_module(bot=None) -> dict[str, Any]:
    """Push current Studio config into scholars_promo module globals before any DM/Group broadcast."""
    from app.handlers import scholars_promo as sp

    cfg = load_studio_config()
    mode = cfg.get("media_mode", "default_poster")
    caption = _active_caption_for_send(cfg)

    url = str(cfg.get("button_url") or DEFAULT_INVITE_URL).strip() or DEFAULT_INVITE_URL
    sp.PROMO_CAPTION = caption
    sp.INVITE_URL = url
    sp.PROMO_KEYBOARD = build_cta_markup(cfg)

    if mode == "text_only":
        if NO_PHOTO_SENTINEL.exists():
            try:
                NO_PHOTO_SENTINEL.unlink()
            except Exception:
                pass
        sp.IMAGE_PATH = NO_PHOTO_SENTINEL
    elif mode == "custom_photo":
        p = await ensure_custom_photo_on_disk(bot, cfg)
        sp.IMAGE_PATH = p if p is not None else NO_PHOTO_SENTINEL
    else:
        sp.IMAGE_PATH = DEFAULT_IMAGE_PATH

    return cfg


async def send_studio_post(
    bot,
    chat_id: int,
    cfg: dict[str, Any] | None = None,
    *,
    message_thread_id: int | None = None,
) -> None:
    """Send the active Studio post (Photo/Text + Caption with Telegram Quotes + CTA) cleanly."""
    cfg = cfg or load_studio_config()
    mode = cfg.get("media_mode", "default_poster")
    caption = _active_caption_for_send(cfg)
    markup = build_cta_markup(cfg)
    if int(chat_id) < 0:
        try:
            from app.services.easy_buttons_pro import is_group_preview_enabled, make_group_readonly_preview_button
            if is_group_preview_enabled("scholars_studio_cta", int(chat_id)):
                _sr = [list(r) for r in markup.inline_keyboard] if markup else []
                _sr.append([make_group_readonly_preview_button("scholars_studio_cta", int(chat_id))])
                markup = InlineKeyboardMarkup(_sr)
        except Exception:
            pass

    extra: dict[str, Any] = {}
    if message_thread_id is not None and int(message_thread_id) > 1:
        extra["message_thread_id"] = int(message_thread_id)

    use_html_initial = has_telegram_html(caption)

    async def _attempt_send(use_html: bool, send_caption: str) -> None:
        pm = {"parse_mode": "HTML"} if use_html else {}
        if mode == "custom_photo":
            fid = str(cfg.get("custom_photo_file_id") or "").strip()
            if fid:
                await bot.send_photo(chat_id=chat_id, photo=fid, caption=send_caption, reply_markup=markup, **pm, **extra)
                return
            p = await ensure_custom_photo_on_disk(bot, cfg)
            if p and p.exists():
                with p.open("rb") as fh:
                    await bot.send_photo(chat_id=chat_id, photo=fh, caption=send_caption, reply_markup=markup, **pm, **extra)
                return
        elif mode == "default_poster" and DEFAULT_IMAGE_PATH.exists():
            with DEFAULT_IMAGE_PATH.open("rb") as fh:
                await bot.send_photo(chat_id=chat_id, photo=fh, caption=send_caption, reply_markup=markup, **pm, **extra)
            return

        await bot.send_message(chat_id=chat_id, text=send_caption, reply_markup=markup, **pm, **extra)

    if int(chat_id) < 0:
        try:
            from app.services.easy_buttons_pro import capture_live_group_card
            _s_fid = str(cfg.get("custom_photo_file_id") or "") if mode == "custom_photo" else ""
            capture_live_group_card("scholars_studio_cta", chat_id=int(chat_id), text=caption, media_file_id=_s_fid, reply_markup=markup)
        except Exception:
            pass
    try:
        await _attempt_send(use_html_initial, caption)
    except BadRequest as exc:
        low = str(exc).lower()
        if "message thread not found" in low and "message_thread_id" in extra:
            extra.pop("message_thread_id", None)
            await _attempt_send(use_html_initial, caption)
        elif use_html_initial and ("parse" in low or "tag" in low or "entities" in low):
            await _attempt_send(False, strip_html_tags(caption))
        else:
            raise


# ==============================================================================
# AI SMART CAPTION ENGINE (GEMINI VISION + TEXT + TELEGRAM QUOTES)
# ==============================================================================
def _clean_ai_caption_output(raw: str) -> str:
    txt = str(raw or "").strip()
    txt = re.sub(r"^```(?:text|markdown|html)?\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*```$", "", txt)
    txt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", txt)
    txt = re.sub(r"__(.+?)__", r"<u>\1</u>", txt)
    txt = txt.strip().strip('"').strip("'").strip()
    txt = sanitize_telegram_html(txt)
    if visible_text_len(txt) > 950:
        txt = safe_truncate_html(txt, 950)
    return txt


async def generate_smart_ai_caption(
    *,
    bot=None,
    style_key: str = "hype",
    custom_instruction: str = "",
    base_caption: str = "",
    use_vision: bool = False,
    modifier: str = "",
) -> tuple[bool, str]:
    """Generate a high-converting Telegram caption using Gemini (with Vision & Telegram HTML Quote support)."""
    cfg = load_studio_config()
    style_label, style_desc = AI_STYLES.get(style_key, AI_STYLES["hype"])

    sys_prompt = (
        "You are an expert Telegram community growth copywriter for 'SCHOLAR'S KINGDOM', "
        "India's focused NEET aspirants study community (daily quizzes, PYQs, NCERT notes, doubt solving, targets, mock tests). "
        "Return ONLY the final ready-to-send Telegram caption — no intro, no explanations, no outer quotes, no markdown **asterisks**. "
        "You MAY use valid Telegram HTML tags cleanly: <b>bold</b>, <i>italic</i>, <blockquote>quote highlight</blockquote>, and <blockquote expandable>long details</blockquote>. "
        "Always close every HTML tag properly and escape stray '&' as '&amp;'. "
        "Keep it scannable with clean spacing, tasteful emojis, a strong hook, crisp value lines, and a clear call-to-action. "
        "Hard limit: strictly under 820 visible characters so it always fits inside a Telegram photo caption."
    )

    parts_prompt = [f"Target Style: {style_label} — {style_desc}"]
    if custom_instruction:
        parts_prompt.append(f"Owner's Custom Instruction / Topic:\n{custom_instruction}")
    elif base_caption:
        parts_prompt.append(f"Existing Caption to Upgrade / Rewrite:\n{base_caption}")
    else:
        parts_prompt.append(
            "Write a fresh, high-converting promotional caption inviting NEET aspirants to join SCHOLAR'S KINGDOM."
        )
    if modifier:
        parts_prompt.append(f"Extra Adjustment: {modifier}")
    if use_vision:
        parts_prompt.append(
            "IMPORTANT: Look carefully at the attached poster/photo (colors, text, theme, vibe) and craft a matching Telegram caption that complements the image."
        )
    user_prompt = "\n\n".join(parts_prompt)

    img_bytes: bytes | None = None
    if use_vision:
        img_path = await ensure_custom_photo_on_disk(bot, cfg)
        if img_path and img_path.exists():
            try:
                raw_b = img_path.read_bytes()
                if 0 < len(raw_b) <= 4_500_000:
                    img_bytes = raw_b
            except Exception:
                img_bytes = None

    def _call_gemini(with_img: bool) -> str:
        from app.services.gemini_ai import ask_gemini_contents

        parts: list[dict[str, Any]] = []
        if with_img and img_bytes:
            mime = "image/png" if (img_bytes[:4] == b"\x89PNG") else "image/jpeg"
            parts.append({
                "inline_data": {
                    "mime_type": mime,
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            })
        parts.append({"text": user_prompt})
        return ask_gemini_contents(
            [{"role": "user", "parts": parts}],
            system_prompt=sys_prompt,
            max_completion_tokens=700,
            temperature=0.72,
        )

    last_err = ""
    for attempt_img in ([True, False] if img_bytes else [False]):
        try:
            raw_out = await asyncio.to_thread(_call_gemini, attempt_img)
            cleaned = _clean_ai_caption_output(raw_out)
            if cleaned and visible_text_len(cleaned) >= 20:
                _record_ai_gen("vision" if (use_vision and attempt_img) else style_key)
                return True, cleaned
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            logger.warning("Scholars AI caption attempt (img=%s) failed: %s", attempt_img, last_err)

    return False, last_err or "AI generation failed. Check Gemini keys via /aikeystatus."


# ==============================================================================
# LIVE ANALYTICS & STATS ENGINE
# ==============================================================================
def _progress_bar(done: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return "░" * width + " 0%"
    ratio = max(0.0, min(1.0, done / total))
    filled = int(round(ratio * width))
    pct = int(round(ratio * 100))
    return f"{'█' * filled}{'░' * (width - filled)} {pct}%"


async def _get_approved_groups() -> list[Group]:
    async with SessionLocal() as session:
        res = await session.execute(
            select(Group).where(Group.is_approved.is_(True)).order_by(Group.title.asc())
        )
        return list(res.scalars().all())


def _collect_live_analytics() -> dict[str, Any]:
    from app.handlers import scholars_promo as sp

    recipients = sp._read_recipients()
    total_dm = len(recipients)
    now_utc = datetime.now(timezone.utc)
    new_24h = 0
    new_7d = 0
    new_30d = 0
    with_username = 0

    for r in recipients:
        if r.get("username"):
            with_username += 1
        raw_dt = r.get("started_at") or r.get("created_at") or r.get("updated_at") or r.get("first_seen")
        if raw_dt:
            try:
                dt = datetime.fromisoformat(str(raw_dt).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                delta = now_utc - dt
                if delta <= timedelta(hours=24):
                    new_24h += 1
                if delta <= timedelta(days=7):
                    new_7d += 1
                if delta <= timedelta(days=30):
                    new_30d += 1
            except Exception:
                pass

    batch_st = sp._load_batch_state()
    cursor = int(batch_st.get("cursor") or 0)
    if total_dm > 0 and cursor >= total_dm:
        cursor = 0
    tf_on = bool(batch_st.get("telethon_force", True))
    tf_live = sp._get_live_telethon_client() is not None

    profiles = sp._load_profile_cache()
    phones_found = sum(1 for v in profiles.values() if isinstance(v, dict) and v.get("phone"))

    pdf_files = sorted(
        sp.REPORT_DIR.glob("*.pdf"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ) if sp.REPORT_DIR.exists() else []

    st = load_studio_stats()
    cfg = load_studio_config()

    return {
        "total_dm": total_dm,
        "new_24h": new_24h,
        "new_7d": new_7d,
        "new_30d": new_30d,
        "with_username": with_username,
        "uname_pct": round((with_username / total_dm) * 100, 1) if total_dm else 0.0,
        "profiles_cached": len(profiles),
        "phones_found": phones_found,
        "cursor": cursor,
        "batch_size": sp.BATCH_SIZE,
        "telethon_on": tf_on,
        "telethon_live": tf_live,
        "last_campaign_id": int(batch_st.get("last_campaign_id") or 0),
        "pdf_count": len(pdf_files),
        "latest_pdf": pdf_files[0] if pdf_files else None,
        "studio_stats": st,
        "config": cfg,
    }


# ==============================================================================
# UI RENDERERS
# ==============================================================================
def _media_badge(cfg: dict[str, Any]) -> str:
    mode = cfg.get("media_mode", "default_poster")
    if mode == "custom_photo":
        return "🖼️ Custom Photo"
    if mode == "text_only":
        return "📝 Text Only"
    return "🏰 Default Poster"


def _caption_source_badge(cfg: dict[str, Any]) -> str:
    src = str(cfg.get("caption_source") or "default").lower()
    base = {
        "ai": "🤖 AI Smart",
        "manual": "✍️ Manual",
        "template": "💾 Template",
    }.get(src, "📌 Default")
    if has_telegram_quote(str(cfg.get("caption") or "")):
        return f"{base} · 💬 Quote"
    return base


async def render_studio_home() -> tuple[str, InlineKeyboardMarkup]:
    snap = _collect_live_analytics()
    groups = await _get_approved_groups()
    cfg = snap["config"]
    st = snap["studio_stats"]

    cap = str(cfg.get("caption") or DEFAULT_CAPTION).strip()
    vis_len = visible_text_len(cap)
    plain_lines = [ln.strip() for ln in strip_html_tags(cap).splitlines() if ln.strip()][:2]
    snippet = " / ".join(plain_lines)
    if len(snippet) > 95:
        snippet = snippet[:92] + "..."
    limit_max = 4096 if cfg.get("media_mode") == "text_only" else 1024
    len_flag = "⚠️" if vis_len > limit_max else "✅"

    if cfg.get("button_enabled", True):
        cta_str = f"{html_escape(str(cfg.get('button_text') or DEFAULT_BUTTON_TEXT))} (ON)"
    else:
        cta_str = "🔴 OFF"

    text = (
        "👑 <b>SCHOLARS KINGDOM — SMART STUDIO PRO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🎨 <b>Media:</b> {_media_badge(cfg)}\n"
        f"💬 <b>Caption:</b> {_caption_source_badge(cfg)} · {len_flag} <code>{vis_len}/{limit_max}</code> chars\n"
        f"<blockquote>{html_escape(snippet)}</blockquote>\n"
        f"🔗 <b>CTA Button:</b> <code>{cta_str}</code>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>DM Scholars:</b> <code>{snap['total_dm']}</code>  |  🏘️ <b>Groups:</b> <code>{len(groups)}</code>\n"
        f"📤 <b>Group Sends:</b> <code>{st.get('total_group_sends', 0)}</code>  |  📩 <b>DM Runs:</b> <code>{st.get('total_dm_campaigns', 0)}</code>  |  🤖 <b>AI:</b> <code>{st.get('total_ai_generations', 0)}</code>\n"
        f"📍 <b>DM Cursor:</b> <code>{snap['cursor']}/{snap['total_dm']}</code>  |  💾 <b>Templates:</b> <code>{len(cfg.get('templates') or [])}</code>\n\n"
        "<i>Native Telegram Quotes, Expandable Quotes, Bold/Italic/Custom Emoji &amp; HTML sab supported hai:</i>"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🖼️ Photo / Media", callback_data="scholars_studio:media"),
            InlineKeyboardButton("✍️ Manual Caption", callback_data="scholars_studio:manual_cap"),
        ],
        [
            InlineKeyboardButton("🤖 AI Smart Caption", callback_data="scholars_studio:ai_menu"),
            InlineKeyboardButton("👁️ Live Preview", callback_data="scholars_studio:preview"),
        ],
        [
            InlineKeyboardButton("🔗 CTA Button", callback_data="scholars_studio:cta_menu"),
            InlineKeyboardButton("💾 Templates", callback_data="scholars_studio:tpl_menu"),
        ],
        [
            InlineKeyboardButton(f"📢 Send to Groups ({len(groups)})", callback_data="scholars_studio:groups"),
            InlineKeyboardButton(f"📩 DM Broadcast ({snap['total_dm']})", callback_data="scholars_dm:start"),
        ],
        [
            InlineKeyboardButton("🔄 Sync Members", callback_data="scholars_studio:sync_menu"),
            InlineKeyboardButton("📊 Advanced Stats", callback_data="scholars_studio:stats"),
        ],
    ])
    return text, kb


def render_sync_panel(last_result: dict[str, Any] | None = None) -> tuple[str, InlineKeyboardMarkup]:
    snap = _collect_live_analytics()
    st = snap["studio_stats"]

    lines = [
        "🔄 <b>SCHOLARS MEMBER SYNC ENGINE</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"👥 <b>Current Counted Members:</b> <code>{snap['total_dm']}</code>",
        f"⚡ <b>Live DM Auto-Capture:</b> <code>🟢 ACTIVE</code> <i>(har naya DM user auto-add hota hai)</i>",
    ]
    if st.get("last_sync_at"):
        lines.append(f"🕒 <b>Last Sync:</b> <i>{html_escape(str(st.get('last_sync_at')))}</i>")
    if last_result:
        lines.append("")
        lines.append(f"<b>✅ {html_escape(str(last_result.get('mode_label', 'Sync')))} Complete!</b>")
        lines.append(
            f"• Count: <code>{last_result['before']}</code> → <code>{last_result['after']}</code> "
            f"(<b>+{last_result['added']}</b> new · <code>{last_result['enriched']}</code> enriched)"
        )
        lines.append(
            f"• Scanned: <code>{last_result['dbs_scanned']}</code> DBs · <code>{last_result['tables_scanned']}</code> tables"
        )
        src_map = last_result.get("added_by_source") or {}
        if src_map:
            lines.append("<b>Sources Found:</b>")
            for sname, cnt in sorted(src_map.items(), key=lambda kv: -int(kv[1]))[:8]:
                lines.append(f"  • {html_escape(sname)}: <code>+{cnt}</code>")
    else:
        lines.append("")
        lines.append("<b>Choose Sync Mode:</b>")
        lines.append("• <b>🔄 Smart Sync (DM + DB):</b> Saare SQLite DBs (`users`, DM logs, MiniApp, Forensics, JSON caches &amp; Telethon DMs) se missing members sync karta hai.")
        lines.append("• <b>🌐 Deep Sync (+ Groups):</b> Smart Sync + sabhi approved groups ke `member_ids` aur group activity members ko bhi add karta hai.")

    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔄 Smart Sync (DM + DB + Telethon)", callback_data="scholars_studio:sync_run:smart")],
        [InlineKeyboardButton("🌐 Deep Sync (+ All Group Members)", callback_data="scholars_studio:sync_run:deep")],
        [
            InlineKeyboardButton(f"📩 DM Broadcast ({snap['total_dm']})", callback_data="scholars_dm:start"),
            InlineKeyboardButton("⬅️ Studio", callback_data="scholars_studio:home"),
        ],
    ])
    return "\n".join(lines), kb


def render_media_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_studio_config()
    has_custom = bool(cfg.get("custom_photo_file_id")) or CUSTOM_PHOTO_PATH.exists()
    has_default = DEFAULT_IMAGE_PATH.exists()
    text = (
        "🖼️ <b>SCHOLARS MEDIA STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Active Mode:</b> {_media_badge(cfg)}\n"
        f"• <b>Default Poster:</b> {'✅ Ready' if has_default else '⚠️ Missing'}\n"
        f"• <b>Custom Photo:</b> {'✅ Saved' if has_custom else '— Not uploaded yet'}\n\n"
        "<i>Tip: Custom photo ke saath Telegram Quote/Bold formatted caption bhejoge toh 1-tap exact formatting save hogi!</i>"
    )
    rows = [
        [InlineKeyboardButton("📤 Upload New Custom Photo", callback_data="scholars_studio:ask_photo")],
        [
            InlineKeyboardButton("🏰 Use Default Poster", callback_data="scholars_studio:set_media:default_poster"),
            InlineKeyboardButton("📝 Text Only", callback_data="scholars_studio:set_media:text_only"),
        ],
    ]
    if has_custom:
        rows.insert(1, [InlineKeyboardButton("🖼️ Switch to Saved Custom Photo", callback_data="scholars_studio:set_media:custom_photo")])
    rows.append([
        InlineKeyboardButton("👁️ Preview", callback_data="scholars_studio:preview"),
        InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


def render_ai_menu() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_studio_config()
    has_photo = cfg.get("media_mode") != "text_only"
    text = (
        "🤖 <b>AI SMART CAPTION STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Active Media:</b> {_media_badge(cfg)}\n"
        f"• <b>Current Source:</b> {_caption_source_badge(cfg)}\n\n"
        "1-tap style choose karo, ya <b>👁️ AI Vision</b> se photo dekh kar caption banwao, ya <b>✍️ Custom Prompt</b> do:"
    )
    rows = [
        [
            InlineKeyboardButton("🔥 NEET Hype", callback_data="scholars_studio:ai_gen:hype"),
            InlineKeyboardButton("💎 Royal Pro", callback_data="scholars_studio:ai_gen:royal"),
        ],
        [
            InlineKeyboardButton("🎯 Motivational", callback_data="scholars_studio:ai_gen:motivational"),
            InlineKeyboardButton("🚨 Urgent Alert", callback_data="scholars_studio:ai_gen:urgent"),
        ],
        [
            InlineKeyboardButton("🇮🇳 Hinglish Vibe", callback_data="scholars_studio:ai_gen:hinglish"),
            InlineKeyboardButton("⚡ Short & Punchy", callback_data="scholars_studio:ai_gen:short"),
        ],
        [
            InlineKeyboardButton("✨ Polish Current Caption", callback_data="scholars_studio:ai_polish"),
            InlineKeyboardButton("✍️ Custom AI Prompt", callback_data="scholars_studio:ai_prompt"),
        ],
    ]
    if has_photo:
        rows.append([InlineKeyboardButton("👁️ AI Vision (Read Photo → Caption)", callback_data="scholars_studio:ai_vision")])
    rows.append([InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home")])
    return text, InlineKeyboardMarkup(rows)


def render_cta_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_studio_config()
    on = bool(cfg.get("button_enabled", True))
    label = str(cfg.get("button_text") or DEFAULT_BUTTON_TEXT)
    url = str(cfg.get("button_url") or DEFAULT_INVITE_URL)
    text = (
        "🔗 <b>CTA INLINE BUTTON SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {'🟢 ON' if on else '🔴 OFF'}\n"
        f"• <b>Label:</b> <code>{html_escape(label)}</code>\n"
        f"• <b>URL:</b> <code>{html_escape(url)}</code>\n"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"{'🔴 Turn OFF' if on else '🟢 Turn ON'}", callback_data="scholars_studio:cta_toggle"),
            InlineKeyboardButton("✏️ Edit Label | URL", callback_data="scholars_studio:cta_edit"),
        ],
        [InlineKeyboardButton("⚡ Create buttons easily (Visual Studio)", callback_data="ebtn:open:scholars_studio_cta:0")],
        [InlineKeyboardButton("🔄 Reset Default Button", callback_data="scholars_studio:cta_reset")],
        [InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home")],
    ])
    return text, kb


def render_templates_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_studio_config()
    tpls = cfg.get("templates") or []
    lines = [
        "💾 <b>SAVED SCHOLARS TEMPLATES</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"Total Saved: <code>{len(tpls)}/12</code>\n",
    ]
    rows: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton("➕ Save Current Setup as Template", callback_data="scholars_studio:tpl_save")]
    ]
    if not tpls:
        lines.append("<i>Abhi koi template save nahi hai. Apna current Photo + Caption + Button save karo 1-tap reuse ke liye.</i>")
    else:
        for idx, t in enumerate(tpls[:12]):
            name = str(t.get("name") or f"Template {idx + 1}")
            mm = t.get("media_mode", "default_poster")
            badge = "🖼️" if mm == "custom_photo" else ("📝" if mm == "text_only" else "🏰")
            lines.append(f"<b>{idx + 1}.</b> {badge} {html_escape(name)} <i>({t.get('saved_at', '')})</i>")
            rows.append([
                InlineKeyboardButton(f"📂 Load: {name[:24]}", callback_data=f"scholars_studio:tpl_load:{idx}"),
                InlineKeyboardButton("🗑️", callback_data=f"scholars_studio:tpl_del:{idx}"),
            ])
    rows.append([
        InlineKeyboardButton("🔄 Reset Draft to Default", callback_data="scholars_studio:reset_default"),
        InlineKeyboardButton("⬅️ Studio", callback_data="scholars_studio:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def render_groups_panel() -> tuple[str, InlineKeyboardMarkup]:
    groups = await _get_approved_groups()
    cfg = load_studio_config()
    st = load_studio_stats()
    gcounts = st.get("group_counts") or {}

    text = (
        "📢 <b>GROUP BROADCAST DISPATCH</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Active Draft:</b> {_media_badge(cfg)} · {_caption_source_badge(cfg)}\n"
        f"• <b>Approved Groups:</b> <code>{len(groups)}</code>\n\n"
        "<i>Single group tap karo, ya <b>🚀 All Groups</b> blast karo, ya kisi <b>Forum Topic ID</b> me bhejo:</i>"
    )
    rows: list[list[InlineKeyboardButton]] = []
    if len(groups) > 1:
        rows.append([InlineKeyboardButton(f"🚀 Send to ALL {len(groups)} Approved Groups", callback_data="scholars_studio:grp_all_confirm")])
    for g in groups:
        cnt = int((gcounts.get(str(g.id)) or {}).get("count") or 0)
        suffix = f" ({cnt}x)" if cnt > 0 else ""
        title = (g.title or str(g.id))[:32]
        rows.append([
            InlineKeyboardButton(f"📚 {title}{suffix}", callback_data=f"scholars_promo:{g.id}"),
            InlineKeyboardButton("🧵 Topic", callback_data=f"scholars_studio:grp_topic:{g.id}"),
        ])
    if not groups:
        text += "\n\n⚠️ <i>No approved groups found in DB.</i>"
    rows.append([
        InlineKeyboardButton("👁️ Preview", callback_data="scholars_studio:preview"),
        InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


async def render_stats_dashboard() -> tuple[str, InlineKeyboardMarkup]:
    snap = _collect_live_analytics()
    groups = await _get_approved_groups()
    st = snap["studio_stats"]

    tf_status = (
        "🟢 Connected" if (snap["telethon_on"] and snap["telethon_live"])
        else ("🟡 Standby" if snap["telethon_on"] else "🔴 OFF")
    )
    bar = _progress_bar(snap["cursor"], snap["total_dm"])

    gcounts = st.get("group_counts") or {}
    top_groups = sorted(
        gcounts.items(),
        key=lambda kv: int((kv[1] or {}).get("count") or 0),
        reverse=True,
    )[:5]
    top_g_lines = []
    for gid, info in top_groups:
        t = html_escape(str((info or {}).get("title") or gid)[:28])
        c = int((info or {}).get("count") or 0)
        la = html_escape(str((info or {}).get("last_at") or ""))
        top_g_lines.append(f"  • {t}: <b>{c}</b> sends <i>({la})</i>")

    ai_counts = st.get("ai_style_counts") or {}
    top_ai = ", ".join(f"{k}:{v}" for k, v in sorted(ai_counts.items(), key=lambda x: -int(x[1]))[:4]) or "None yet"

    last_line = st.get("last_broadcast_summary") or "No broadcasts recorded yet"
    last_time = st.get("last_broadcast_at") or "—"
    last_sync = st.get("last_sync_summary") or "Not synced yet"

    text = (
        "📊 <b>SCHOLARS KINGDOM — ADVANCED STATS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<b>👥 Audience &amp; Growth</b>\n"
        f"• Total DM Scholars: <code>{snap['total_dm']}</code>\n"
        f"• Growth: <code>+{snap['new_24h']}</code> (24h) · <code>+{snap['new_7d']}</code> (7d) · <code>+{snap['new_30d']}</code> (30d)\n"
        f"• With @username: <code>{snap['with_username']}</code> (<code>{snap['uname_pct']}%</code>)\n"
        f"• Profiles Cached: <code>{snap['profiles_cached']}</code> · Phones: <code>{snap['phones_found']}</code>\n"
        f"• Approved Groups: <code>{len(groups)}</code>\n"
        f"• Last Sync: <i>{html_escape(last_sync)}</i>\n\n"
        "<b>📦 DM Wave Engine</b>\n"
        f"• Cycle Progress: <code>{bar}</code> ({snap['cursor']}/{snap['total_dm']})\n"
        f"• Telethon Force: {tf_status}\n"
        f"• PDF Reports Saved: <code>{snap['pdf_count']}</code> (Campaign #{snap['last_campaign_id']})\n\n"
        "<b>🚀 Studio Performance</b>\n"
        f"• Group Sends: <code>{st.get('total_group_sends', 0)}</code> ok · <code>{st.get('total_group_failed', 0)}</code> fail\n"
        f"• DM Campaigns: <code>{st.get('total_dm_campaigns', 0)}</code> · Targeted: <code>{st.get('total_dm_targeted', 0)}</code>\n"
        f"• AI Captions Generated: <code>{st.get('total_ai_generations', 0)}</code> (<i>{html_escape(top_ai)}</i>)\n"
        f"• Last Action: {html_escape(last_line)}\n"
        f"  <i>({html_escape(last_time)})</i>"
    )
    if top_g_lines:
        text += "\n\n<b>🏆 Top Active Groups</b>\n" + "\n".join(top_g_lines)

    rows = [
        [
            InlineKeyboardButton("🔄 Sync Members", callback_data="scholars_studio:sync_menu"),
            InlineKeyboardButton("📜 Recent History", callback_data="scholars_studio:history"),
        ],
    ]
    if snap["latest_pdf"] is not None:
        rows.append([InlineKeyboardButton("📄 Send Latest Executive PDF", callback_data="scholars_studio:latest_pdf")])
    rows.append([
        InlineKeyboardButton("🔄 Refresh Stats", callback_data="scholars_studio:stats"),
        InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home"),
    ])
    return text, InlineKeyboardMarkup(rows)


def render_history_panel() -> tuple[str, InlineKeyboardMarkup]:
    st = load_studio_stats()
    hist = st.get("history") or []
    lines = [
        "📜 <b>RECENT SCHOLARS BROADCAST LOG</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if not hist:
        lines.append("<i>Abhi tak koi broadcast record nahi hua.</i>")
    else:
        for idx, item in enumerate(hist[:12], 1):
            t = html_escape(str(item.get("time") or ""))
            s = html_escape(str(item.get("summary") or ""))
            lines.append(f"<b>{idx}.</b> {s}\n    <i>{t}</i>")
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 Back to Stats", callback_data="scholars_studio:stats"),
            InlineKeyboardButton("⬅️ Studio", callback_data="scholars_studio:home"),
        ]
    ])
    return "\n".join(lines), kb


def _v66_turbo_panel_line(recipients: list[dict[str, Any]]) -> str:
    try:
        from app.services import scholars_dm_turbo as _sdt66
        sm = _sdt66.get_turbo_audience_summary(recipients)
        return (
            f"⚡ <b>Active DM Priority:</b> <code>{sm['confirmed_active']}</code> · "
            f"<b>Unprobed:</b> <code>{sm['unprobed']}</code> · "
            f"<b>⏭️ Smart-Skip Dead:</b> <code>{sm['smart_skip']}</code>\n"
        )
    except Exception:
        return ""


def render_dm_control_panel(recipients: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    """Upgraded DM Broadcast Pro panel (100% compatible with menu_pro_studio.py bridge)."""
    from app.handlers import scholars_promo as sp

    total = len(recipients)
    state = sp._load_batch_state()
    cursor = int(state.get("cursor") or 0)
    if cursor >= total:
        cursor = 0
    end_idx = min(total, cursor + sp.BATCH_SIZE)
    tf_on = bool(state.get("telethon_force", True))
    tf_live = sp._get_live_telethon_client() is not None
    cfg = load_studio_config()

    tf_status = (
        "🟢 ON (Connected)" if (tf_on and tf_live)
        else ("🟡 ON (Standby — Userbot Offline)" if tf_on else "🔴 OFF (Bot API Force Only)")
    )
    bar = _progress_bar(cursor, total)
    text = (
        "📩 <b>SCHOLARS DM BROADCAST PRO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🎨 <b>Active Post:</b> {_media_badge(cfg)} · {_caption_source_badge(cfg)}\n"
        f"👥 <b>Total Registered Members:</b> <code>{total}</code>\n"
        + _v66_turbo_panel_line(recipients)
        + f"📦 <b>Turbo Batch Size:</b> <code>{sp.BATCH_SIZE}</code> members/wave (28x Concurrent ⚡)\n"
        f"📍 <b>Next Batch:</b> <code>{cursor + 1}–{end_idx}</code> · <code>{bar}</code>\n"
        f"⚡ <b>Telethon Extra-Force:</b> {tf_status}\n"
        "📊 <b>Report:</b> Advanced Colourful Executive PDF (Charts &amp; Phones)\n\n"
        "<i>Choose 100-Member Batch, Full Auto-Wave, ya naye members sync karo:</i>"
    )

    rows = [
        [InlineKeyboardButton(f"⚡ Turbo Batch ({cursor + 1}–{end_idx})", callback_data="scholars_dm:run_batch")],
        [InlineKeyboardButton("⚡ Send Active DM Only (Super Fast ~15s)", callback_data="scholars_dm:run_active")],
        [InlineKeyboardButton(f"🚀 Turbo Send All {total} (28x Speed ⚡)", callback_data="scholars_dm:run_all")],
        [
            InlineKeyboardButton("🔄 Sync Members", callback_data="scholars_studio:sync_menu"),
            InlineKeyboardButton("👁️ Preview Post", callback_data="scholars_studio:preview"),
        ],
        [
            InlineKeyboardButton(f"⚡ Telethon Force: {'ON' if tf_on else 'OFF'}", callback_data="scholars_dm:toggle_force"),
            InlineKeyboardButton("♻️ Reset Skip Cache", callback_data="scholars_dm:reset_dead"),
        ],
    ]
    if cursor > 0:
        rows.append([InlineKeyboardButton(f"🔄 Reset Batch Cursor (0/{total})", callback_data="scholars_dm:reset_cursor")])
    rows.append([
        InlineKeyboardButton("🎨 Smart Studio", callback_data="scholars_studio:home"),
        InlineKeyboardButton("❌ Close", callback_data="scholars_dm:cancel"),
    ])
    return text, InlineKeyboardMarkup(rows)


# ==============================================================================
# SAFE EDIT & TRACKED DM BROADCAST LAUNCHER
# ==============================================================================
async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
    except BadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return
        await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


async def _run_tracked_dm_broadcast(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    target_slice: list[dict[str, Any]],
    *,
    use_telethon_force: bool,
    batch_label: str,
    advance_cursor_to: int,
    total_registry_count: int,
    active_only: bool = False,
) -> None:
    from app.handlers import scholars_promo as sp

    cfg = await sync_to_promo_module(context.bot)
    t0 = time.monotonic()

    st = load_studio_stats()
    st["total_dm_campaigns"] = int(st.get("total_dm_campaigns") or 0) + 1
    st["total_dm_targeted"] = int(st.get("total_dm_targeted") or 0) + len(target_slice)
    save_studio_stats(st)

    try:
        await sp._run_broadcast(
            message,
            context,
            target_slice,
            use_telethon_force=use_telethon_force,
            batch_label=batch_label,
            advance_cursor_to=advance_cursor_to,
            total_registry_count=total_registry_count,
            active_only=active_only,
        )
        elapsed = round(time.monotonic() - t0, 1)
        _record_event(
            "dm_broadcast",
            f"📩 DM Broadcast: {batch_label} ({elapsed}s)",
            targeted=len(target_slice),
            media=cfg.get("media_mode"),
            caption=cfg.get("caption_source"),
            elapsed_sec=elapsed,
        )
    except Exception as exc:
        logger.exception("Tracked DM broadcast failed: %s", exc)
        _record_event("dm_broadcast_err", f"❌ DM Broadcast error ({batch_label}): {type(exc).__name__}")


def _set_pending(context: ContextTypes.DEFAULT_TYPE, action: str, **extra: Any) -> None:
    context.user_data[PENDING_KEY] = {"action": action, "ts": time.time(), **extra}


def _get_pending(context: ContextTypes.DEFAULT_TYPE) -> dict[str, Any] | None:
    state = context.user_data.get(PENDING_KEY)
    if not isinstance(state, dict):
        return None
    if time.time() - float(state.get("ts") or 0) > PENDING_TTL_SEC:
        context.user_data.pop(PENDING_KEY, None)
        return None
    return state


def _clear_pending(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(PENDING_KEY, None)


# ==============================================================================
# COMMAND, CALLBACK & OWNER DM INPUT HANDLERS
# ==============================================================================
async def scholars_studio_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_user or update.effective_user.id not in OWNER_IDS:
        return
    message = update.effective_message
    chat = update.effective_chat
    if not message:
        return
    if not chat or chat.type != "private":
        await message.reply_text("⚠️ Please use /scholars in my DM.")
        return

    _clear_pending(context)
    await sync_to_promo_module(context.bot)
    text, kb = await render_studio_home()
    await message.reply_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)


async def scholars_studio_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from app.handlers import scholars_promo as sp

    query = update.callback_query
    user = update.effective_user
    if not query or not user or user.id not in OWNER_IDS:
        return

    data = query.data or ""

    # ── A. STUDIO CALLBACKS (scholars_studio:*) ──────────────────────────────
    if data.startswith("scholars_studio:"):
        parts = data.split(":")
        act = parts[1] if len(parts) > 1 else "home"

        if act == "home":
            _clear_pending(context)
            await query.answer()
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "cancel_input":
            _clear_pending(context)
            await query.answer("Cancelled.")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "sync_menu":
            _clear_pending(context)
            await query.answer()
            t, kb = render_sync_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "sync_run" and len(parts) >= 3:
            mode = parts[2]
            include_groups = mode == "deep"
            await query.answer("🔄 Syncing members from all DBs...")
            await _safe_edit(
                query,
                "⏳ <b>Syncing Scholars Members...</b>\n"
                f"<i>Mode: {'🌐 Deep Sync (+ All Group Members)' if include_groups else '🔄 Smart DM + DB + Telethon Sync'}</i>",
            )
            try:
                res = await sync_scholars_members(
                    context.bot,
                    include_groups=include_groups,
                    include_telethon_dialogs=True,
                )
                t, kb = render_sync_panel(last_result=res)
                await _safe_edit(query, t, kb)
            except Exception as exc:
                logger.exception("Scholars member sync failed: %s", exc)
                kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="scholars_studio:sync_menu")]])
                await _safe_edit(query, f"⚠️ <b>Sync Failed:</b> <code>{html_escape(str(exc)[:300])}</code>", kb)
            return

        if act == "media":
            _clear_pending(context)
            await query.answer()
            t, kb = render_media_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "set_media" and len(parts) >= 3:
            mode = parts[2]
            if mode not in ("default_poster", "custom_photo", "text_only"):
                await query.answer("Invalid media mode.", show_alert=True)
                return
            cfg = load_studio_config()
            cfg["media_mode"] = mode
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer(f"Switched to {_media_badge(cfg)}")
            t, kb = render_media_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "ask_photo":
            _set_pending(context, "photo")
            await query.answer()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:cancel_input")]])
            await _safe_edit(
                query,
                "📤 <b>Send Custom Photo Now</b>\n\n"
                "Apna poster/photo DM me bhejo.\n"
                "<i>Bonus: Photo ke saath Telegram Quote / Bold formatted caption bhejoge toh exact formatting 1-tap apply hogi!</i>",
                kb,
            )
            return

        if act == "use_photo_cap":
            saved_cap = str(context.user_data.pop("scholars_last_photo_caption", "") or "").strip()
            if not saved_cap:
                await query.answer("No attached caption found.", show_alert=True)
                return
            cfg = load_studio_config()
            cfg["caption"] = saved_cap
            cfg["caption_source"] = "manual"
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("✅ Photo caption applied (Quotes preserved)!")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "manual_cap":
            _set_pending(context, "manual_caption")
            await query.answer()
            cfg = load_studio_config()
            limit_max = 4096 if cfg.get("media_mode") == "text_only" else 1024
            kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("💬 Wrap in Quote", callback_data="scholars_studio:wrap_quote:normal"),
                    InlineKeyboardButton("🔽 Expandable Quote", callback_data="scholars_studio:wrap_quote:expandable"),
                ],
                [InlineKeyboardButton("🔄 Reset to Default Caption", callback_data="scholars_studio:reset_cap")],
                [InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:cancel_input")],
            ])
            await _safe_edit(
                query,
                "✍️ <b>MANUAL CAPTION EDITOR</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"Apna naya caption bhejo (Max visible: <code>{limit_max}</code> chars).\n\n"
                "<b>✅ Full Telegram Formatting Supported:</b>\n"
                "• Direct Telegram app <b>Quote</b> &amp; <b>Expandable Quote</b>\n"
                "• Bold, Italic, Spoiler, Links &amp; Custom Emoji\n"
                "• Ya raw HTML <code>&lt;blockquote&gt;...&lt;/blockquote&gt;</code>",
                kb,
            )
            return

        if act == "wrap_quote" and len(parts) >= 3:
            _clear_pending(context)
            exp = parts[2] == "expandable"
            cfg = load_studio_config()
            cfg["caption"] = wrap_caption_as_quote(str(cfg.get("caption") or DEFAULT_CAPTION), expandable=exp)
            cfg["caption_source"] = "manual"
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("💬 Wrapped in Expandable Quote!" if exp else "💬 Wrapped in Telegram Quote!")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "reset_cap":
            _clear_pending(context)
            cfg = load_studio_config()
            cfg["caption"] = DEFAULT_CAPTION
            cfg["caption_source"] = "default"
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("✅ Default caption restored!")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "ai_menu":
            _clear_pending(context)
            await query.answer()
            t, kb = render_ai_menu()
            await _safe_edit(query, t, kb)
            return

        if act == "ai_prompt":
            _set_pending(context, "ai_prompt")
            await query.answer()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:cancel_input")]])
            await _safe_edit(
                query,
                "✍️ <b>CUSTOM AI CAPTION PROMPT</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "Batao kis topic/style par caption chahiye — AI ready-to-send Telegram caption (Quote &amp; Bold ke saath) bana dega.\n\n"
                '<i>Example: "NEET 2027 drop-year students ke liye daily 100 PYQ challenge promo likho Hinglish me"</i>',
                kb,
            )
            return

        if act in ("ai_gen", "ai_polish", "ai_vision", "ai_refine"):
            await query.answer("🤖 Generating smart caption...")
            style_key = parts[2] if (act == "ai_gen" and len(parts) > 2) else "hype"
            cfg = load_studio_config()
            draft_meta = context.user_data.get(AI_DRAFT_KEY) or {}

            custom_instr = ""
            base_cap = ""
            use_vis = False
            modifier = ""

            if act == "ai_polish":
                style_key = "royal"
                base_cap = str(cfg.get("caption") or DEFAULT_CAPTION)
                modifier = "Polish, sharpen readability, use a sleek Telegram <blockquote> block for key highlights, keep all key facts intact."
            elif act == "ai_vision":
                style_key = "hype"
                use_vis = True
            elif act == "ai_refine":
                sub = parts[2] if len(parts) > 2 else "regen"
                style_key = str(draft_meta.get("style_key") or "hype")
                custom_instr = str(draft_meta.get("custom_instruction") or "")
                use_vis = bool(draft_meta.get("use_vision", False))
                prev_text = str(draft_meta.get("text") or "")
                if sub == "shorter":
                    base_cap = prev_text
                    modifier = "Make this noticeably shorter and punchier (under 420 visible characters) while keeping strong energy."
                elif sub == "hype":
                    base_cap = prev_text
                    modifier = "Boost excitement, curiosity, and CTA pull with a punchy <blockquote> block while staying natural and clean."
                elif sub == "trim":
                    base_cap = str(cfg.get("caption") or prev_text)
                    modifier = "Tighten cleanly to fit strictly under 880 visible characters while preserving formatting and core message."

            await _safe_edit(query, "⏳ <b>ELISHA AI is crafting your smart caption...</b>\n<i>Please wait 2–5 seconds.</i>")
            ok, out = await generate_smart_ai_caption(
                bot=context.bot,
                style_key=style_key,
                custom_instruction=custom_instr,
                base_caption=base_cap,
                use_vision=use_vis,
                modifier=modifier,
            )
            if not ok:
                kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back to AI Studio", callback_data="scholars_studio:ai_menu")]])
                await _safe_edit(query, f"⚠️ <b>AI Caption Failed</b>\n<code>{html_escape(out[:350])}</code>", kb)
                return

            context.user_data[AI_DRAFT_KEY] = {
                "text": out,
                "style_key": style_key,
                "custom_instruction": custom_instr,
                "use_vision": use_vis,
            }
            preview_body = out if has_telegram_html(out) else f"<blockquote>{html_escape(out)}</blockquote>"
            preview_msg = (
                "✨ <b>AI SMART CAPTION READY</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"{preview_body}\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"📏 Visible Length: <code>{visible_text_len(out)}/1024</code> chars"
            )
            kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Apply Caption", callback_data="scholars_studio:ai_apply"),
                    InlineKeyboardButton("🔄 Regenerate", callback_data="scholars_studio:ai_refine:regen"),
                ],
                [
                    InlineKeyboardButton("✂️ Shorter", callback_data="scholars_studio:ai_refine:shorter"),
                    InlineKeyboardButton("🔥 More Hype", callback_data="scholars_studio:ai_refine:hype"),
                ],
                [
                    InlineKeyboardButton("🤖 AI Styles", callback_data="scholars_studio:ai_menu"),
                    InlineKeyboardButton("❌ Discard", callback_data="scholars_studio:home"),
                ],
            ])
            try:
                await _safe_edit(query, preview_msg, kb)
            except Exception:
                safe_fallback = (
                    "✨ <b>AI SMART CAPTION READY</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"<blockquote>{html_escape(strip_html_tags(out))}</blockquote>\n"
                    f"📏 Visible Length: <code>{visible_text_len(out)}/1024</code> chars"
                )
                await _safe_edit(query, safe_fallback, kb)
            return

        if act == "ai_apply":
            draft = context.user_data.get(AI_DRAFT_KEY) or {}
            cap_text = str(draft.get("text") or "").strip()
            if not cap_text:
                await query.answer("No AI draft found. Generate again.", show_alert=True)
                return
            cfg = load_studio_config()
            cfg["caption"] = cap_text
            cfg["caption_source"] = "ai"
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("✅ AI Caption applied to Studio!")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "preview":
            await query.answer("👁️ Sending Live Preview...")
            cfg = await sync_to_promo_module(context.bot)
            try:
                await send_studio_post(context.bot, query.message.chat_id, cfg)
                await query.message.reply_text(
                    "👆 <b>Live Preview Sent!</b>\n<i>Members aur Groups ko bilkul aisa hi (Quotes + Formatting ke saath) dikhega.</i>",
                    parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton("📢 Send to Groups", callback_data="scholars_studio:groups"),
                            InlineKeyboardButton("📩 DM Broadcast", callback_data="scholars_dm:start"),
                        ],
                        [InlineKeyboardButton("⬅️ Back to Studio", callback_data="scholars_studio:home")],
                    ]),
                )
            except Exception as exc:
                await query.message.reply_text(f"⚠️ Preview failed: <code>{html_escape(str(exc))}</code>", parse_mode="HTML")
            return

        if act == "cta_menu":
            _clear_pending(context)
            await query.answer()
            t, kb = render_cta_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "cta_toggle":
            cfg = load_studio_config()
            cfg["button_enabled"] = not bool(cfg.get("button_enabled", True))
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer(f"CTA Button {'ON' if cfg['button_enabled'] else 'OFF'}")
            t, kb = render_cta_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "cta_edit":
            _set_pending(context, "cta_edit")
            await query.answer()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:cancel_input")]])
            await _safe_edit(
                query,
                "✏️ <b>EDIT CTA BUTTON</b>\n\n"
                "Is format me bhejo:\n"
                "<code>Button Text | https://t.me/...</code>\n\n"
                "<i>Example:</i>\n<code>🚀 Join Scholars Now | https://t.me/+gzXGiAmYd0A0NzVl</code>",
                kb,
            )
            return

        if act == "cta_reset":
            cfg = load_studio_config()
            cfg["button_enabled"] = True
            cfg["button_text"] = DEFAULT_BUTTON_TEXT
            cfg["button_url"] = DEFAULT_INVITE_URL
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("✅ Default CTA restored!")
            t, kb = render_cta_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "tpl_menu":
            _clear_pending(context)
            await query.answer()
            t, kb = render_templates_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "tpl_save":
            _set_pending(context, "tpl_save")
            await query.answer()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:cancel_input")]])
            await _safe_edit(
                query,
                "💾 <b>SAVE TEMPLATE</b>\n\n"
                "Is template ka chhota naam bhejo (e.g. <code>NEET Night Quiz Promo</code>):",
                kb,
            )
            return

        if act == "tpl_load" and len(parts) >= 3:
            try:
                idx = int(parts[2])
            except ValueError:
                return
            cfg = load_studio_config()
            tpls = cfg.get("templates") or []
            if not (0 <= idx < len(tpls)):
                await query.answer("Template not found.", show_alert=True)
                return
            tpl = tpls[idx]
            cfg["media_mode"] = tpl.get("media_mode", "default_poster")
            cfg["custom_photo_file_id"] = tpl.get("custom_photo_file_id", "")
            cfg["caption"] = tpl.get("caption", DEFAULT_CAPTION)
            cfg["caption_source"] = "template"
            cfg["button_enabled"] = bool(tpl.get("button_enabled", True))
            cfg["button_text"] = tpl.get("button_text", DEFAULT_BUTTON_TEXT)
            cfg["button_url"] = tpl.get("button_url", DEFAULT_INVITE_URL)
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer(f"📂 Loaded: {tpl.get('name', 'Template')}")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "tpl_del" and len(parts) >= 3:
            try:
                idx = int(parts[2])
            except ValueError:
                return
            cfg = load_studio_config()
            tpls = cfg.get("templates") or []
            if 0 <= idx < len(tpls):
                removed = tpls.pop(idx)
                cfg["templates"] = tpls
                save_studio_config(cfg)
                await query.answer(f"🗑️ Deleted: {removed.get('name', 'Template')}")
            t, kb = render_templates_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "reset_default":
            cfg = load_studio_config()
            cfg["media_mode"] = "default_poster"
            cfg["caption"] = DEFAULT_CAPTION
            cfg["caption_source"] = "default"
            cfg["button_enabled"] = True
            cfg["button_text"] = DEFAULT_BUTTON_TEXT
            cfg["button_url"] = DEFAULT_INVITE_URL
            save_studio_config(cfg)
            await sync_to_promo_module(context.bot)
            await query.answer("🔄 Draft reset to default!")
            t, kb = await render_studio_home()
            await _safe_edit(query, t, kb)
            return

        if act == "groups":
            _clear_pending(context)
            await query.answer()
            t, kb = await render_groups_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "grp_topic" and len(parts) >= 3:
            try:
                gid = int(parts[2])
            except ValueError:
                return
            _set_pending(context, "topic_send", group_id=gid)
            await query.answer()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:groups")]])
            await _safe_edit(
                query,
                "🧵 <b>SEND TO SPECIFIC FORUM TOPIC</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"Group ID: <code>{gid}</code>\n\n"
                "Topic ka numeric <code>message_thread_id</code> bhejo (ya General chat ke liye <code>0</code> bhejo):",
                kb,
            )
            return

        if act == "grp_all_confirm":
            groups = await _get_approved_groups()
            cfg = load_studio_config()
            await query.answer()
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton(f"✅ Confirm Send to {len(groups)} Groups", callback_data="scholars_studio:grp_all_run")],
                [InlineKeyboardButton("❌ Cancel", callback_data="scholars_studio:groups")],
            ])
            await _safe_edit(
                query,
                "🚀 <b>CONFIRM ALL-GROUPS BROADCAST</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Targets:</b> <code>{len(groups)}</code> approved groups\n"
                f"• <b>Media:</b> {_media_badge(cfg)}\n"
                f"• <b>Caption:</b> {_caption_source_badge(cfg)}\n\n"
                "<i>Confirm dabate hi sabhi approved groups me current Studio post send ho jayega.</i>",
                kb,
            )
            return

        if act == "grp_all_run":
            groups = await _get_approved_groups()
            cfg = await sync_to_promo_module(context.bot)
            await query.answer(f"🚀 Sending to {len(groups)} groups...")
            await _safe_edit(query, f"⏳ <b>Broadcasting to {len(groups)} approved groups...</b>")
            ok_n = 0
            fail_lines: list[str] = []
            for g in groups:
                try:
                    await send_studio_post(context.bot, g.id, cfg)
                    ok_n += 1
                    _record_group_send(g.id, g.title or str(g.id), True, None, cfg.get("media_mode", ""), cfg.get("caption_source", ""))
                except Exception as exc:
                    _record_group_send(g.id, g.title or str(g.id), False, None, cfg.get("media_mode", ""), cfg.get("caption_source", ""))
                    fail_lines.append(f"• {html_escape(g.title or str(g.id))}: <code>{html_escape(type(exc).__name__)}</code>")
                await asyncio.sleep(0.35)
            report = (
                "✅ <b>ALL-GROUPS BROADCAST COMPLETE</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Delivered:</b> <code>{ok_n}/{len(groups)}</code>\n"
                f"• <b>Failed:</b> <code>{len(fail_lines)}</code>"
            )
            if fail_lines:
                report += "\n\n<b>Errors:</b>\n" + "\n".join(fail_lines[:8])
            kb = InlineKeyboardMarkup([[
                InlineKeyboardButton("📊 View Stats", callback_data="scholars_studio:stats"),
                InlineKeyboardButton("⬅️ Studio", callback_data="scholars_studio:home"),
            ]])
            await _safe_edit(query, report, kb)
            return

        if act == "stats":
            _clear_pending(context)
            await query.answer()
            t, kb = await render_stats_dashboard()
            await _safe_edit(query, t, kb)
            return

        if act == "history":
            await query.answer()
            t, kb = render_history_panel()
            await _safe_edit(query, t, kb)
            return

        if act == "latest_pdf":
            snap = _collect_live_analytics()
            pdf = snap.get("latest_pdf")
            if not pdf or not Path(pdf).exists():
                await query.answer("No Executive PDF report saved yet.", show_alert=True)
                return
            await query.answer("📄 Uploading latest PDF...")
            try:
                with Path(pdf).open("rb") as fh:
                    await query.message.reply_document(
                        document=fh,
                        filename=Path(pdf).name,
                        caption=f"📊 <b>Latest Scholars Executive PDF</b>\n<code>{html_escape(Path(pdf).name)}</code>",
                        parse_mode="HTML",
                    )
            except Exception as exc:
                await query.message.reply_text(f"⚠️ Could not upload PDF: {exc}")
            return

        return

    # ── B. DM BROADCAST CONTROLS (scholars_dm:*) ─────────────────────────────
    if data.startswith("scholars_dm:"):
        action = data.split(":", 1)[1]

        if action == "stop":
            sp._STOP_REQUESTED = True
            await query.answer("Stopping broadcast after current in-flight sends...", show_alert=False)
            return

        if action == "cancel":
            await query.answer("Closed.")
            try:
                await query.edit_message_text("❌ Scholars DM panel closed.")
            except Exception:
                pass
            return

        recipients = sp._read_recipients()
        if not recipients:
            await query.answer("No registered DM recipients found — tap Sync Members!", show_alert=True)
            t, kb = render_sync_panel()
            await _safe_edit(query, t, kb)
            return

        if action == "start":
            await query.answer()
            txt, kb = render_dm_control_panel(recipients)
            await _safe_edit(query, txt, kb)
            return

        if action == "toggle_force":
            st = sp._load_batch_state()
            st["telethon_force"] = not bool(st.get("telethon_force", True))
            sp._save_batch_state(st)
            await query.answer("Telethon Extra-Force toggled!")
            txt, kb = render_dm_control_panel(recipients)
            await _safe_edit(query, txt, kb)
            return

        if action == "reset_dead":
            from app.services import scholars_dm_turbo as _sdt66
            cleared = _sdt66.clear_dead_cache()
            await query.answer(f"♻️ Cleared {cleared} cached dead peers!", show_alert=True)
            txt, kb = render_dm_control_panel(recipients)
            await _safe_edit(query, txt, kb)
            return

        if action == "reset_cursor":
            st = sp._load_batch_state()
            st["cursor"] = 0
            sp._save_batch_state(st)
            await query.answer("Batch cursor reset to 1!")
            txt, kb = render_dm_control_panel(recipients)
            await _safe_edit(query, txt, kb)
            return

        if action == "run_batch":
            st = sp._load_batch_state()
            cursor = int(st.get("cursor") or 0)
            if cursor >= len(recipients):
                cursor = 0
            end_idx = min(len(recipients), cursor + sp.BATCH_SIZE)
            batch_slice = recipients[cursor:end_idx]
            next_cursor = 0 if end_idx >= len(recipients) else end_idx
            await query.answer(f"Starting Batch {cursor + 1}–{end_idx}!")
            asyncio.create_task(
                _run_tracked_dm_broadcast(
                    query.message,
                    context,
                    batch_slice,
                    use_telethon_force=bool(st.get("telethon_force", True)),
                    batch_label=f"Batch {cursor + 1}–{end_idx} of {len(recipients)}",
                    advance_cursor_to=next_cursor,
                    total_registry_count=len(recipients),
                )
            )
            return

        if action == "run_active":
            st = sp._load_batch_state()
            await query.answer("⚡ Starting Active-DM-Only Super Fast Broadcast!")
            asyncio.create_task(
                _run_tracked_dm_broadcast(
                    query.message,
                    context,
                    recipients,
                    use_telethon_force=False,
                    batch_label="Active DM Only (Super Fast)",
                    advance_cursor_to=0,
                    total_registry_count=len(recipients),
                    active_only=True,
                )
            )
            return

        if action in ("run_all", "confirm"):
            st = sp._load_batch_state()
            await query.answer(f"Starting Full Broadcast ({len(recipients)} members in {sp.BATCH_SIZE}/wave)!")
            asyncio.create_task(
                _run_tracked_dm_broadcast(
                    query.message,
                    context,
                    recipients,
                    use_telethon_force=bool(st.get("telethon_force", True)),
                    batch_label=f"All 1–{len(recipients)} ({sp.BATCH_SIZE}/wave)",
                    advance_cursor_to=0,
                    total_registry_count=len(recipients),
                )
            )
            return

        return

    # ── C. SINGLE GROUP PROMO SEND (scholars_promo:<group_id>) ───────────────
    if not data.startswith("scholars_promo:"):
        return

    await query.answer()
    try:
        group_id = int(data.split(":", 1)[1])
    except ValueError:
        return

    async with SessionLocal() as session:
        res = await session.execute(select(Group).where(Group.id == group_id))
        group = res.scalar_one_or_none()

    if not group:
        await query.message.reply_text("⚠️ Group not found in approved list.")
        return

    cfg = await sync_to_promo_module(context.bot)
    try:
        await send_studio_post(context.bot, group.id, cfg)
        _record_group_send(group.id, group.title or str(group.id), True, None, cfg.get("media_mode", ""), cfg.get("caption_source", ""))
        await query.message.reply_text(
            f"✅ Scholars post sent to <b>{html_escape(group.title or str(group.id))}</b>.\n"
            f"<i>({_media_badge(cfg)} · {_caption_source_badge(cfg)})</i>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📢 More Groups", callback_data="scholars_studio:groups"),
                InlineKeyboardButton("📊 Stats", callback_data="scholars_studio:stats"),
            ]]),
        )
    except Exception as exc:
        _record_group_send(group.id, group.title or str(group.id), False, None, cfg.get("media_mode", ""), cfg.get("caption_source", ""))
        await query.message.reply_text(
            f"⚠️ Could not send post to {group.title}.\n\n{type(exc).__name__}: {exc}"
        )


async def scholars_studio_dm_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """High-priority Owner DM input catcher for Photo, Manual Caption (with Telegram Quotes!), AI Prompt, CTA, Templates & Topic ID."""
    user = update.effective_user
    message = update.effective_message
    chat = update.effective_chat
    if not user or not message or not chat or chat.type != "private":
        return
    if user.id not in OWNER_IDS:
        return

    pending = _get_pending(context)
    if not pending:
        return

    action = str(pending.get("action") or "")
    raw_text = (message.text or "").strip()

    if raw_text.lower() in ("cancel", "/cancel", "stop"):
        _clear_pending(context)
        t, kb = await render_studio_home()
        await message.reply_text("❌ Input cancelled.\n\n" + t, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
        raise ApplicationHandlerStop

    # 1. Custom Photo Upload
    if action == "photo":
        if not message.photo:
            await message.reply_text("⚠️ Please send a <b>Photo</b> (image) or type <code>cancel</code>.", parse_mode="HTML")
            raise ApplicationHandlerStop

        photo_obj = message.photo[-1]
        fid = photo_obj.file_id
        try:
            CUSTOM_PHOTO_PATH.parent.mkdir(parents=True, exist_ok=True)
            tg_file = await context.bot.get_file(fid)
            await tg_file.download_to_drive(custom_path=str(CUSTOM_PHOTO_PATH))
        except Exception as exc:
            logger.warning("Local custom photo cache download failed (file_id still saved): %s", exc)

        cfg = load_studio_config()
        cfg["media_mode"] = "custom_photo"
        cfg["custom_photo_file_id"] = fid
        save_studio_config(cfg)
        await sync_to_promo_module(context.bot)
        _clear_pending(context)

        attached_cap = extract_telegram_formatted_text(message.caption, message.caption_entities)
        if attached_cap:
            context.user_data["scholars_last_photo_caption"] = attached_cap
            q_note = " (Telegram Quotes detected!)" if has_telegram_quote(attached_cap) else ""
            kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✅ Use Attached Caption", callback_data="scholars_studio:use_photo_cap"),
                    InlineKeyboardButton("👁️ AI Vision Caption", callback_data="scholars_studio:ai_vision"),
                ],
                [InlineKeyboardButton("⬅️ Open Studio", callback_data="scholars_studio:home")],
            ])
            await message.reply_text(
                f"✅ <b>Custom Photo Saved!</b>\n\n"
                f"Photo ke saath aapka caption bhi mila{q_note} — kya wahi apply karna hai ya AI Vision se naya banwana hai?",
                parse_mode="HTML",
                reply_markup=kb,
            )
        else:
            t, kb = await render_studio_home()
            await message.reply_text("✅ <b>Custom Photo Saved!</b>\n\n" + t, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
        raise ApplicationHandlerStop

    # 2. Manual Caption Input
    if action == "manual_caption":
        formatted_cap = extract_telegram_formatted_text(message.text, message.entities)
        if not formatted_cap:
            await message.reply_text("⚠️ Text caption bhejo ya <code>cancel</code> likho.", parse_mode="HTML")
            raise ApplicationHandlerStop

        cfg = load_studio_config()
        cfg["caption"] = sanitize_telegram_html(formatted_cap)
        cfg["caption_source"] = "manual"
        save_studio_config(cfg)
        await sync_to_promo_module(context.bot)
        _clear_pending(context)

        vis_len = visible_text_len(cfg["caption"])
        if cfg.get("media_mode") != "text_only" and vis_len > 1024:
            kb = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton("✂️ AI Trim to Fit (<880)", callback_data="scholars_studio:ai_refine:trim"),
                    InlineKeyboardButton("📝 Switch to Text-Only", callback_data="scholars_studio:set_media:text_only"),
                ],
                [InlineKeyboardButton("⬅️ Studio Home", callback_data="scholars_studio:home")],
            ])
            await message.reply_text(
                f"⚠️ <b>Caption Saved ({vis_len} visible chars)</b> — Telegram photo caption limit <code>1024</code> chars hai.\n"
                "AI se crisp trim karwao ya Text-Only mode on kar lo:",
                parse_mode="HTML",
                reply_markup=kb,
            )
        else:
            q_badge = " (💬 Telegram Quotes Saved!)" if has_telegram_quote(cfg["caption"]) else ""
            t, kb = await render_studio_home()
            await message.reply_text(
                f"✅ <b>Manual Caption Updated!{q_badge}</b>\n\n" + t,
                reply_markup=kb,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        raise ApplicationHandlerStop

    # 3. Custom AI Prompt
    if action == "ai_prompt":
        if not raw_text:
            await message.reply_text("⚠️ Apna AI prompt text me bhejo ya <code>cancel</code> likho.", parse_mode="HTML")
            raise ApplicationHandlerStop
        _clear_pending(context)
        wait_msg = await message.reply_text("⏳ <b>ELISHA AI is writing your custom caption...</b>", parse_mode="HTML")
        ok, out = await generate_smart_ai_caption(
            bot=context.bot,
            style_key="custom",
            custom_instruction=raw_text,
            use_vision=(load_studio_config().get("media_mode") != "text_only"),
        )
        if not ok:
            await wait_msg.edit_text(
                f"⚠️ <b>AI Caption Failed</b>\n<code>{html_escape(out[:350])}</code>",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ AI Studio", callback_data="scholars_studio:ai_menu")]]),
            )
            raise ApplicationHandlerStop

        context.user_data[AI_DRAFT_KEY] = {
            "text": out,
            "style_key": "custom",
            "custom_instruction": raw_text,
            "use_vision": (load_studio_config().get("media_mode") != "text_only"),
        }
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Apply Caption", callback_data="scholars_studio:ai_apply"),
                InlineKeyboardButton("🔄 Regenerate", callback_data="scholars_studio:ai_refine:regen"),
            ],
            [
                InlineKeyboardButton("✂️ Shorter", callback_data="scholars_studio:ai_refine:shorter"),
                InlineKeyboardButton("🔥 More Hype", callback_data="scholars_studio:ai_refine:hype"),
            ],
            [InlineKeyboardButton("❌ Discard", callback_data="scholars_studio:home")],
        ])
        preview_body = out if has_telegram_html(out) else f"<blockquote>{html_escape(out)}</blockquote>"
        try:
            await wait_msg.edit_text(
                "✨ <b>CUSTOM AI CAPTION READY</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"{preview_body}\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"📏 Visible Length: <code>{visible_text_len(out)}/1024</code> chars",
                parse_mode="HTML",
                reply_markup=kb,
            )
        except Exception:
            await wait_msg.edit_text(
                "✨ <b>CUSTOM AI CAPTION READY</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<blockquote>{html_escape(strip_html_tags(out))}</blockquote>\n"
                f"📏 Visible Length: <code>{visible_text_len(out)}/1024</code> chars",
                parse_mode="HTML",
                reply_markup=kb,
            )
        raise ApplicationHandlerStop

    # 4. CTA Button Edit
    if action == "cta_edit":
        if "|" not in raw_text:
            await message.reply_text(
                "⚠️ Format: <code>Button Text | https://t.me/...</code>\nYa <code>cancel</code> likho.",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        label, url = [x.strip() for x in raw_text.split("|", 1)]
        if not label or not re.match(r"^https?://\S+$", url, re.I):
            await message.reply_text(
                "⚠️ Valid label aur <code>https://</code> link bhejo (e.g. <code>✨ Join Now | https://t.me/...</code>).",
                parse_mode="HTML",
            )
            raise ApplicationHandlerStop
        cfg = load_studio_config()
        cfg["button_enabled"] = True
        cfg["button_text"] = label[:60]
        cfg["button_url"] = url
        save_studio_config(cfg)
        await sync_to_promo_module(context.bot)
        _clear_pending(context)
        t, kb = render_cta_panel()
        await message.reply_text("✅ <b>CTA Button Updated!</b>\n\n" + t, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
        raise ApplicationHandlerStop

    # 5. Template Save
    if action == "tpl_save":
        name = raw_text[:40]
        if not name:
            await message.reply_text("⚠️ Template ka naam bhejo ya <code>cancel</code> likho.", parse_mode="HTML")
            raise ApplicationHandlerStop
        cfg = load_studio_config()
        tpls = list(cfg.get("templates") or [])
        tpls.insert(0, {
            "name": name,
            "media_mode": cfg.get("media_mode", "default_poster"),
            "custom_photo_file_id": cfg.get("custom_photo_file_id", ""),
            "caption": cfg.get("caption", DEFAULT_CAPTION),
            "button_enabled": bool(cfg.get("button_enabled", True)),
            "button_text": cfg.get("button_text", DEFAULT_BUTTON_TEXT),
            "button_url": cfg.get("button_url", DEFAULT_INVITE_URL),
            "saved_at": datetime.now(IST).strftime("%d %b %I:%M %p"),
        })
        cfg["templates"] = tpls[:12]
        save_studio_config(cfg)
        _clear_pending(context)
        t, kb = render_templates_panel()
        await message.reply_text(f"✅ <b>Template '{html_escape(name)}' Saved!</b>\n\n" + t, reply_markup=kb, parse_mode="HTML")
        raise ApplicationHandlerStop

    # 6. Forum Topic Specific Send
    if action == "topic_send":
        gid = int(pending.get("group_id") or 0)
        if not re.fullmatch(r"\d+", raw_text):
            await message.reply_text("⚠️ Valid numeric Topic ID bhejo (ya General ke liye <code>0</code>), ya <code>cancel</code> likho.", parse_mode="HTML")
            raise ApplicationHandlerStop
        tid = int(raw_text)
        _clear_pending(context)
        async with SessionLocal() as session:
            res = await session.execute(select(Group).where(Group.id == gid))
            group = res.scalar_one_or_none()
        gtitle = (group.title if group else None) or str(gid)
        cfg = await sync_to_promo_module(context.bot)
        try:
            await send_studio_post(context.bot, gid, cfg, message_thread_id=(tid if tid > 1 else None))
            _record_group_send(gid, gtitle, True, (tid if tid > 1 else None), cfg.get("media_mode", ""), cfg.get("caption_source", ""))
            where = f"Topic <code>{tid}</code>" if tid > 1 else "General"
            await message.reply_text(
                f"✅ Scholars post sent to <b>{html_escape(gtitle)}</b> ({where})!",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("📢 Groups", callback_data="scholars_studio:groups"),
                    InlineKeyboardButton("⬅️ Studio", callback_data="scholars_studio:home"),
                ]]),
            )
        except Exception as exc:
            _record_group_send(gid, gtitle, False, (tid if tid > 1 else None), cfg.get("media_mode", ""), cfg.get("caption_source", ""))
            await message.reply_text(f"⚠️ Topic send failed: <code>{html_escape(str(exc))}</code>", parse_mode="HTML")
        raise ApplicationHandlerStop

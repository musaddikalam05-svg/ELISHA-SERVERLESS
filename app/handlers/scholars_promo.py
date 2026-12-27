"""ELISHA — Scholars Kingdom DM Broadcast Pro (100-Member Wave Engine + Extra-Force + Advanced Colourful PDF)."""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from html import escape as html_escape
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError, TimedOut
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.models.group import Group

logger = logging.getLogger("elisha.scholars_promo")

OWNER_ID = int(os.getenv("OWNER_ID", "8949872235"))
OWNER_IDS = _elisha_get_owner_ids()
IST = ZoneInfo("Asia/Kolkata")

ROOT = Path(__file__).resolve().parents[2]
IMAGE_PATH = ROOT / "assets" / "scholars_kingdom.png"
REGISTRY_PATH = ROOT / "data" / "scholars_dm_recipients.json"
BATCH_STATE_PATH = ROOT / "data" / "scholars_dm_batch_state.json"
PROFILE_CACHE_PATH = ROOT / "data" / "scholars_dm_profiles.json"
REPORT_DIR = ROOT / "data" / "scholars_dm_reports"

BATCH_SIZE = 100
WAVE_CONCURRENCY = 16
WAVE_COOLDOWN_SEC = 2.0
TELETHON_PACE_SEC = 1.6

INVITE_URL = "https://t.me/+gzXGiAmYd0A0NzVl"

PROMO_CAPTION = """👑 SCHOLAR'S KINGDOM

📚 A focused community for NEET aspirants.

📝 Daily quizzes & PYQs
📖 Notes & study material
💬 Doubt discussions
🎯 Daily targets
🏆 Focused NEET community

🔥 Serious preparation. Genuine students. One goal.

Join Scholars Kingdom and stay consistent! 🚀"""

PROMO_KEYBOARD = InlineKeyboardMarkup([[
    InlineKeyboardButton(
        "✨ Take Me There",
        url=INVITE_URL,
    )
]])

# Runtime campaign lock & stop signal
_ACTIVE_BROADCAST_LOCK = asyncio.Lock()

# SCHOLARS_STUDIO_HTML_QUOTE_HELPERS_V2
def _promo_parse_mode(text: str | None) -> str | None:
    if not text:
        return None
    if re.search(r"</?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|a|blockquote|tg-spoiler|tg-emoji)(?:\s[^>]*)?>", str(text), re.I):
        return "HTML"
    return None

def _telethon_html_text(text: str | None) -> tuple[str, str | None]:
    s = str(text or "")
    if _promo_parse_mode(s) == "HTML":
        s_clean = re.sub(r"<blockquote\s+expandable>", "<blockquote>", s, flags=re.I)
        return s_clean, "html"
    return s, None

_STOP_REQUESTED = False


# ==============================================================================
# STATE & RECIPIENT STORAGE HELPERS
# ==============================================================================
def _read_recipients() -> list[dict[str, Any]]:
    """Return users explicitly recorded by private /start, sorted deterministically by ID."""
    try:
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return []
        recipients = []
        for key, value in data.items():
            if not isinstance(value, dict):
                continue
            try:
                user_id = int(key)
            except (TypeError, ValueError):
                continue
            if user_id in OWNER_IDS:
                continue
            recipients.append({
                **value,
                "id": user_id,
            })
        return sorted(recipients, key=lambda item: item["id"])
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return []


def _load_batch_state() -> dict[str, Any]:
    default = {"cursor": 0, "telethon_force": True, "last_campaign_id": 0}
    try:
        if BATCH_STATE_PATH.exists():
            raw = json.loads(BATCH_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {**default, **raw}
    except Exception:
        pass
    return default


def _save_batch_state(state: dict[str, Any]) -> None:
    try:
        BATCH_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = BATCH_STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
        os.replace(tmp, BATCH_STATE_PATH)
    except Exception as exc:
        logger.warning("Failed to save scholars batch state: %s", exc)


def _load_profile_cache() -> dict[str, dict[str, Any]]:
    try:
        if PROFILE_CACHE_PATH.exists():
            raw = json.loads(PROFILE_CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
    except Exception:
        pass
    return {}


def _save_profile_cache(cache: dict[str, dict[str, Any]]) -> None:
    try:
        PROFILE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PROFILE_CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, PROFILE_CACHE_PATH)
    except Exception as exc:
        logger.warning("Failed to save scholars profile cache: %s", exc)


def _display_name(recipient: dict[str, Any]) -> str:
    name = " ".join(filter(None, [
        str(recipient.get("first_name") or "").strip(),
        str(recipient.get("last_name") or "").strip(),
    ])).strip()
    return name or "Unknown"


def _user_label(recipient: dict[str, Any]) -> str:
    username = recipient.get("username")
    suffix = f" (@{username})" if username else ""
    return f"{_display_name(recipient)}{suffix} [ID: {recipient['id']}]"


def _format_phone(raw_phone: Any) -> str:
    if not raw_phone:
        return "Private"
    digits = re.sub(r"[^\d]", "", str(raw_phone))
    if not digits:
        return "Private"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+91 {digits[2:7]} {digits[7:]}"
    if len(digits) >= 7:
        return f"+{digits}"
    return "Private"


def _fmt_iso_date(iso_str: Any) -> str:
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).strftime("%d %b %y")
    except Exception:
        return ""


def _clean_error_text(exc: BaseException | str) -> tuple[str, str, bool]:
    """Return (category_code, clean_human_reason, is_hard_block).

    Deduplicates 'Forbidden: Forbidden: ...' and categorizes cleanly.
    """
    raw = str(exc or "").strip()
    cls_name = type(exc).__name__ if isinstance(exc, BaseException) else ""
    # Remove duplicate leading class prefixes like "Forbidden: Forbidden: "
    clean = re.sub(r"^(?:(?:Forbidden|BadRequest|TelegramError|TimedOut|NetworkError|RPCError)\s*:\s*)+", "", raw, flags=re.I).strip()
    low = (clean or raw).lower()

    if "blocked by the user" in low or "user_is_blocked" in low or "peer_id_invalid" in low and "blocked" in low:
        return "BLOCKED", "Blocked by user", True
    if "user is deactivated" in low or "input_user_deactivated" in low or "deleted" in low:
        return "DEACTIVATED", "Account deleted / deactivated", True
    if "can't send messages to bots" in low or "user_is_bot" in low:
        return "BOT_ACCOUNT", "Recipient is a bot account", True
    if "can't initiate conversation" in low or "cannot initiate" in low:
        return "NEVER_STARTED", "Never started bot (Bot API restriction)", False
    if "chat not found" in low or "user not found" in low or "peer_id_invalid" in low:
        return "CHAT_NOT_FOUND", "Chat not found (peer unavailable)", False
    if "privacy" in low or "peer_flood" in low:
        return "PRIVACY_LIMIT", "Telegram privacy / anti-spam restriction", False
    if "flood" in low or "too many requests" in low or "retry" in low:
        return "RATE_LIMITED", "Telegram rate limit (FloodWait)", False
    if "timed out" in low or "timeout" in low or "network" in low or "connect" in low:
        return "NETWORK", "Network timeout / connection issue", False
    if "forbidden" in low:
        return "FORBIDDEN", clean[:90] or "Access forbidden by Telegram", False

    prefix = f"{cls_name}: " if (cls_name and not clean.lower().startswith(cls_name.lower())) else ""
    return "OTHER_ERROR", (prefix + (clean or raw or "Unknown error"))[:100], False


# ==============================================================================
# OPTIONAL TELETHON USERBOT CLIENT BRIDGE (FOR EXTRA-FORCE + PROFILE/PHONE ENRICHMENT)
# ==============================================================================
def _get_live_telethon_client():
    """Safely probe Elisha's running Telethon client (if connected & authorized)."""
    try:
        from app.services import chatautomation_userbot as cu

        for attr in ("get_client", "_get_client"):
            fn = getattr(cu, attr, None)
            if callable(fn):
                cli = fn()
                if cli is not None and getattr(cli, "is_connected", lambda: False)():
                    return cli
        for attr in ("_CLIENT", "CLIENT", "client", "_client"):
            cli = getattr(cu, attr, None)
            if cli is not None and getattr(cli, "is_connected", lambda: False)():
                return cli
    except Exception:
        pass
    return None


def _read_local_db_profiles(user_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Best-effort read of extra user metadata (phone/bio/username/language) from local SQLite DB if available."""
    out: dict[int, dict[str, Any]] = {}
    if not user_ids:
        return out
    db_candidates = [
        ROOT / "elisha.db",
        ROOT / "bot.db",
        ROOT / "app.db",
        ROOT / "data" / "elisha.db",
        ROOT / "data" / "bot.db",
    ]
    db_file = next((p for p in db_candidates if p.exists() and p.is_file()), None)
    if not db_file:
        return out

    try:
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=2.0)
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        for tbl in tables:
            if "user" not in tbl.lower():
                continue
            cols_info = cur.execute(f"PRAGMA table_info({tbl})").fetchall()
            cols = {c[1].lower(): c[1] for c in cols_info}
            id_col = cols.get("telegram_id") or cols.get("user_id") or cols.get("id")
            if not id_col:
                continue
            pick_cols = [id_col]
            wanted = ("first_name", "last_name", "username", "phone", "phone_number", "language_code", "is_premium", "bio")
            actual_map = {}
            for w in wanted:
                if w in cols:
                    pick_cols.append(cols[w])
                    actual_map[w] = len(pick_cols) - 1
            if len(pick_cols) <= 1:
                continue
            # Query in chunks of 200
            for i in range(0, len(user_ids), 200):
                chunk = user_ids[i : i + 200]
                placeholders = ",".join("?" for _ in chunk)
                q = f"SELECT {', '.join(pick_cols)} FROM {tbl} WHERE {id_col} IN ({placeholders})"
                for row in cur.execute(q, chunk).fetchall():
                    uid = int(row[0])
                    entry = out.setdefault(uid, {})
                    for w, idx in actual_map.items():
                        val = row[idx]
                        if val is not None and str(val).strip() != "":
                            if w in ("phone", "phone_number"):
                                entry["phone"] = str(val).strip()
                            else:
                                entry[w] = val
        conn.close()
    except Exception:
        pass
    return out


def _describe_telethon_status(status_obj) -> str:
    if status_obj is None:
        return ""
    cname = type(status_obj).__name__
    if cname == "UserStatusOnline":
        return "Online"
    if cname == "UserStatusRecently":
        return "Recently"
    if cname == "UserStatusLastWeek":
        return "Last week"
    if cname == "UserStatusLastMonth":
        return "Last month"
    if cname == "UserStatusOffline":
        was = getattr(status_obj, "was_online", None)
        if isinstance(was, datetime):
            if was.tzinfo is None:
                was = was.replace(tzinfo=timezone.utc)
            return was.astimezone(IST).strftime("%d %b %I:%M%p")
        return "Offline"
    return ""


async def _enrich_profiles_telethon(recipients: list[dict[str, Any]], profile_cache: dict[str, dict[str, Any]]) -> None:
    """Fast batched profile/phone/premium/status enrichment via live Telethon client (100 users per RPC)."""
    client = _get_live_telethon_client()
    if client is None:
        return

    try:
        from telethon.tl.functions.users import GetUsersRequest
        from telethon.tl.types import InputPeerUser, User
    except Exception:
        return

    # Build InputEntity list where possible via cached Telethon session entities
    for i in range(0, len(recipients), 100):
        chunk = recipients[i : i + 100]
        resolved_inputs = []
        for r in chunk:
            uid = int(r["id"])
            uname = (r.get("username") or "").lstrip("@").strip()
            ent = None
            try:
                ent = await client.get_input_entity(uid)
            except Exception:
                if uname:
                    try:
                        ent = await client.get_input_entity(uname)
                    except Exception:
                        ent = None
            if ent is not None:
                resolved_inputs.append(ent)

        if not resolved_inputs:
            continue

        try:
            users = await client(GetUsersRequest(id=resolved_inputs))
            for u in users or []:
                if not isinstance(u, User):
                    continue
                uid_str = str(int(u.id))
                entry = profile_cache.setdefault(uid_str, {})
                if getattr(u, "first_name", None):
                    entry["first_name"] = u.first_name
                if getattr(u, "last_name", None):
                    entry["last_name"] = u.last_name
                if getattr(u, "username", None):
                    entry["username"] = u.username
                if getattr(u, "phone", None):
                    entry["phone"] = str(u.phone)
                entry["is_premium"] = bool(getattr(u, "premium", False))
                entry["is_verified"] = bool(getattr(u, "verified", False))
                entry["is_deleted"] = bool(getattr(u, "deleted", False))
                entry["is_mutual_contact"] = bool(getattr(u, "mutual_contact", False))
                if getattr(u, "lang_code", None):
                    entry["language_code"] = str(u.lang_code)
                st_str = _describe_telethon_status(getattr(u, "status", None))
                if st_str:
                    entry["last_seen"] = st_str
        except Exception as exc:
            logger.debug("Telethon batch profile enrich skipped: %s", exc)


async def _telethon_force_deliver(
    recipient: dict[str, Any],
    profile_cache: dict[str, dict[str, Any]],
    *,
    group_ids: list[int],
) -> tuple[bool, str, str]:
    """Extra-Force Stage 4: Attempt DM delivery via live Telethon Userbot when Bot API cannot initiate.

    Returns (success, error_category, human_detail).
    """
    client = _get_live_telethon_client()
    if client is None:
        return False, "NO_USERBOT", "Telethon userbot offline"

    uid = int(recipient["id"])
    uname = (recipient.get("username") or "").lstrip("@").strip()
    entity = None

    # 1. Try direct user_id
    try:
        entity = await client.get_entity(uid)
    except Exception:
        entity = None

    # 2. Try @username
    if entity is None and uname:
        try:
            entity = await client.get_entity(uname)
        except Exception:
            entity = None

    # 3. Try resolving peer from approved Scholars groups via Telethon
    if entity is None and group_ids:
        for gid in group_ids[:4]:
            try:
                async for p in client.iter_participants(gid, search=uname or str(recipient.get("first_name") or ""), limit=15):
                    if int(p.id) == uid:
                        entity = p
                        break
                if entity is not None:
                    break
            except Exception:
                continue

    if entity is None:
        return False, "CHAT_NOT_FOUND", "Peer unresolved via Bot API & Telethon"

    # Save enriched profile info (including phone if visible!)
    try:
        entry = profile_cache.setdefault(str(uid), {})
        if getattr(entity, "phone", None):
            entry["phone"] = str(entity.phone)
        if getattr(entity, "username", None):
            entry["username"] = entity.username
        if getattr(entity, "first_name", None):
            entry["first_name"] = entity.first_name
        if getattr(entity, "last_name", None):
            entry["last_name"] = entity.last_name
        entry["is_premium"] = bool(getattr(entity, "premium", False))
        st_str = _describe_telethon_status(getattr(entity, "status", None))
        if st_str:
            entry["last_seen"] = st_str
        if bool(getattr(entity, "deleted", False)):
            return False, "DEACTIVATED", "Account deleted / deactivated"
    except Exception:
        pass

    full_text = f"{PROMO_CAPTION}\n\n✨ Join here: {INVITE_URL}"
    try:
        if IMAGE_PATH.exists():
            await client.send_file(entity, str(IMAGE_PATH), caption=_telethon_html_text(full_text)[0], parse_mode=_telethon_html_text(full_text)[1])
        else:
            await client.send_message(entity, _telethon_html_text(full_text)[0], parse_mode=_telethon_html_text(full_text)[1])
        return True, "RECOVERED", "Delivered via Telethon Extra-Force"
    except Exception as exc:
        cname = type(exc).__name__
        if "FloodWait" in cname:
            wait_s = int(getattr(exc, "seconds", 5) or 5)
            if wait_s <= 25:
                await asyncio.sleep(wait_s + 1)
                try:
                    if IMAGE_PATH.exists():
                        await client.send_file(entity, str(IMAGE_PATH), caption=_telethon_html_text(full_text)[0], parse_mode=_telethon_html_text(full_text)[1])
                    else:
                        await client.send_message(entity, _telethon_html_text(full_text)[0], parse_mode=_telethon_html_text(full_text)[1])
                    return True, "RECOVERED", f"Delivered via Telethon (after {wait_s}s wait)"
                except Exception as exc2:
                    cat, detail, _ = _clean_error_text(exc2)
                    return False, cat, detail
        cat, detail, _ = _clean_error_text(exc)
        return False, cat, detail


# ==============================================================================
# ADVANCED COLOURFUL EXECUTIVE PDF GENERATOR (ZERO WORD-WRAP BUGS, ZERO TOFU BOXES!)
# ==============================================================================
_FONT_CACHE: tuple[str, str, str, set[int] | None] | None = None


def _init_pdf_fonts() -> tuple[str, str, str, set[int] | None]:
    """Register clean Unicode TTF fonts (Regular, Bold, Mono) + return supported glyph codepoints."""
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE

    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.pdfmetrics import registerFontFamily

    regular_candidates = [
        "/system/fonts/DroidSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/GoogleSans-Regular.ttf",
    ]
    bold_candidates = [
        "/system/fonts/DroidSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ]
    mono_candidates = [
        "/system/fonts/DroidSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ]

    reg_name, bold_name, mono_name = "Helvetica", "Helvetica-Bold", "Courier"
    supported_cps: set[int] | None = None

    reg_path = next((p for p in regular_candidates if os.path.isfile(p)), None)
    bold_path = next((p for p in bold_candidates if os.path.isfile(p)), None)
    mono_path = next((p for p in mono_candidates if os.path.isfile(p)), None)

    if reg_path:
        try:
            reg_font = TTFont("SKReg", reg_path)
            pdfmetrics.registerFont(reg_font)
            reg_name = "SKReg"
            # Read exact glyph cmap so we NEVER emit tofu boxes!
            try:
                cmap = getattr(reg_font.face, "charToGlyph", None)
                if isinstance(cmap, dict) and cmap:
                    supported_cps = set(cmap.keys())
            except Exception:
                supported_cps = None

            if bold_path:
                try:
                    pdfmetrics.registerFont(TTFont("SKBold", bold_path))
                    bold_name = "SKBold"
                except Exception:
                    bold_name = reg_name
            else:
                bold_name = reg_name

            registerFontFamily(
                "SKReg",
                normal=reg_name,
                bold=bold_name,
                italic=reg_name,
                boldItalic=bold_name,
            )
        except Exception as exc:
            logger.warning("TTF font registration fallback to Helvetica: %s", exc)
            reg_name, bold_name, supported_cps = "Helvetica", "Helvetica-Bold", None

    if mono_path:
        try:
            pdfmetrics.registerFont(TTFont("SKMono", mono_path))
            mono_name = "SKMono"
        except Exception:
            mono_name = "Courier"

    _FONT_CACHE = (reg_name, bold_name, mono_name, supported_cps)
    return _FONT_CACHE


def _pdf_safe_text(value: Any, supported_cps: set[int] | None, *, max_len: int = 40, fallback: str = "—") -> str:
    """Normalize fancy Unicode fonts (e.g. 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴 -> Musaddik), remove bidi/tofu glyphs, never break words."""
    if value is None:
        return fallback
    s = str(value).strip()
    if not s:
        return fallback

    # Convert mathematical bold/italic/script letters (like 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪) into clean readable Latin!
    s = unicodedata.normalize("NFKD", s)
    # Strip combining marks & control/format/bidi chars (prevents RTL layout corruption!)
    cleaned_chars = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat.startswith(("C", "Mn", "Me")):
            continue
        cp = ord(ch)
        if cp > 0xFFFF:
            # Skip astral emojis/symbols not supported by standard PDF TTF fonts
            continue
        if supported_cps is not None:
            if cp not in supported_cps:
                continue
        else:
            # WinAnsi / Helvetica safety
            if cp > 0x00FF and ch not in ("—", "–", "•", "…"):
                continue
        cleaned_chars.append(ch)

    out = re.sub(r"\s+", " ", "".join(cleaned_chars)).strip()
    if not out:
        return fallback
    if len(out) > max_len:
        out = out[: max_len - 3].rstrip(" .") + "..."
    return out


def _pdf_safe_name(raw_name: Any, uid: int, supported_cps: set[int] | None) -> str:
    txt = _pdf_safe_text(raw_name, supported_cps, max_len=28, fallback="")
    # Replace pure punctuation/dash noise like "------", "______", "✘" with clean readable label
    if not txt or not re.search(r"[A-Za-z0-9\u00C0-\u024F\u0900-\u097F]", txt):
        return f"Member #{str(uid)[-4:]}"
    return txt


def _pdf_safe_username(raw_uname: Any, supported_cps: set[int] | None) -> tuple[str, str]:
    """Return (display_handle, raw_handle_for_url) — never wraps mid-character!"""
    if not raw_uname:
        return "—", ""
    u = str(raw_uname).lstrip("@").strip()
    u = re.sub(r"\s+", "", u)
    if not u:
        return "—", ""
    disp = "@" + u
    disp = _pdf_safe_text(disp, supported_cps, max_len=22, fallback="—")
    return disp, u


def _build_pdf_report(
    path: Path,
    results: list[dict[str, Any]],
    total: int,
    sent_count: int,
    failed_count: int,
    *,
    meta: dict[str, Any] | None = None,
) -> None:
    """Build Advanced Level Colourful Executive Analytics PDF Report (ReportLab + Vector Charts)."""
    from xml.sax.saxutils import escape as xml_escape
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.charts.piecharts import Pie
    from reportlab.graphics.shapes import Circle, Drawing, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (
        KeepTogether,
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    meta = meta or {}
    reg_font, bold_font, mono_font, supported_cps = _init_pdf_fonts()
    generated = datetime.now(IST)

    # Rich Executive Colour Palette
    c_midnight = colors.HexColor("#0B1120")
    c_indigo = colors.HexColor("#1E1B4B")
    c_royal = colors.HexColor("#3730A3")
    c_electric = colors.HexColor("#4F46E5")
    c_cyan = colors.HexColor("#0891B2")
    c_cyan_lt = colors.HexColor("#ECFEFF")
    c_emerald = colors.HexColor("#059669")
    c_emerald_bg = colors.HexColor("#ECFDF5")
    c_violet = colors.HexColor("#7C3AED")
    c_violet_bg = colors.HexColor("#F5F3FF")
    c_amber = colors.HexColor("#D97706")
    c_amber_bg = colors.HexColor("#FFFBEB")
    c_gold = colors.HexColor("#F59E0B")
    c_crimson = colors.HexColor("#DC2626")
    c_crimson_bg = colors.HexColor("#FEF2F2")
    c_rose = colors.HexColor("#E11D48")
    c_slate_dark = colors.HexColor("#0F172A")
    c_slate = colors.HexColor("#334155")
    c_muted = colors.HexColor("#64748B")
    c_border = colors.HexColor("#CBD5E1")
    c_zebra = colors.HexColor("#F8FAFC")
    c_white = colors.white

    page_size = landscape(A4)  # 297 x 210 mm
    margin_x = 12 * mm
    usable_w = page_size[0] - 2 * margin_x  # ~273 mm

    # Compute rich analytics from results
    bot_direct_count = sum(1 for r in results if r.get("status") == "SENT" and r.get("channel") == "Bot API")
    recovered_count = sum(1 for r in results if r.get("status") == "RECOVERED" or (r.get("status") == "SENT" and r.get("channel") != "Bot API"))
    delivered_total = sent_count
    blocked_count = sum(1 for r in results if r.get("category") in ("BLOCKED", "DEACTIVATED", "BOT_ACCOUNT"))
    other_fail_count = max(0, failed_count - blocked_count)
    success_rate = (delivered_total / total * 100.0) if total else 0.0
    reachable_base = max(1, total - blocked_count)
    non_block_rate = (delivered_total / reachable_base * 100.0) if total else 0.0

    phones_found = sum(1 for r in results if r.get("phone") and r.get("phone") != "Private")
    premium_found = sum(1 for r in results if r.get("is_premium"))
    usernames_found = sum(1 for r in results if r.get("username"))
    total_attempts = sum(int(r.get("attempts") or 1) for r in results)
    latencies = [int(r["latency_ms"]) for r in results if r.get("latency_ms") is not None]
    avg_latency = int(sum(latencies) / len(latencies)) if latencies else 0

    elapsed_sec = float(meta.get("elapsed_sec") or 0.0)
    if elapsed_sec <= 0 and len(results) >= 2:
        elapsed_sec = max(1.0, len(results) * 0.15)
    throughput = (len(results) / elapsed_sec) if elapsed_sec > 0 else 0.0
    campaign_label = str(meta.get("campaign_label") or f"SK-{generated.strftime('%Y%m%d-%H%M')}")
    batch_label = str(meta.get("batch_label") or f"1-{total} ({BATCH_SIZE}/wave)")
    force_mode_label = str(meta.get("force_mode") or "Bot Multi-Pass + Telethon Force")

    # Two-pass numbered canvas for crisp headers, top gradient bar & "Page X of Y"
    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_chrome(num_pages)
                super().showPage()
            super().save()

        def _draw_chrome(self, page_count: int):
            self.saveState()
            w, h = page_size
            # Top 3-segment neon accent strip
            seg = w / 3.0
            self.setFillColor(c_electric)
            self.rect(0, h - 3.2 * mm, seg, 3.2 * mm, stroke=0, fill=1)
            self.setFillColor(c_cyan)
            self.rect(seg, h - 3.2 * mm, seg, 3.2 * mm, stroke=0, fill=1)
            self.setFillColor(c_gold)
            self.rect(2 * seg, h - 3.2 * mm, seg, 3.2 * mm, stroke=0, fill=1)

            # Footer divider & text
            self.setStrokeColor(c_border)
            self.setLineWidth(0.7)
            self.line(margin_x, 12.5 * mm, w - margin_x, 12.5 * mm)

            self.setFillColor(c_indigo)
            self.setFont(bold_font, 7.2)
            self.drawString(margin_x, 8.2 * mm, "ELISHA  x  SCHOLARS KINGDOM  |  ADVANCED DELIVERY ANALYTICS")

            self.setFillColor(c_muted)
            self.setFont(reg_font, 7.0)
            self.drawCentredString(
                w / 2.0,
                8.2 * mm,
                f"Campaign {campaign_label}  |  Generated {generated.strftime('%d %b %Y, %I:%M %p IST')}",
            )

            self.setFillColor(c_electric)
            self.setFont(bold_font, 7.5)
            self.drawRightString(w - margin_x, 8.2 * mm, f"Page {self._pageNumber} of {page_count}")
            self.restoreState()

    doc = SimpleDocTemplate(
        str(path),
        pagesize=page_size,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=11 * mm,
        bottomMargin=16 * mm,
        title=f"SCHOLARS KINGDOM | Advanced DM Analytics ({campaign_label})",
        author="ELISHA Analytics Pro",
        subject="Executive Telegram DM Delivery & Force-Recovery Report",
    )

    base = getSampleStyleSheet()
    st_title = ParagraphStyle("PTitle", parent=base["Normal"], fontName=bold_font, fontSize=20, leading=24, textColor=c_white)
    st_sub = ParagraphStyle("PSub", parent=base["Normal"], fontName=reg_font, fontSize=8.0, leading=11.0, textColor=colors.HexColor("#CBD5E1"))
    st_brand = ParagraphStyle("PBrand", parent=base["Normal"], fontName=bold_font, fontSize=15, leading=18, textColor=c_gold, alignment=1)
    st_tag = ParagraphStyle("PTag", parent=base["Normal"], fontName=bold_font, fontSize=7.2, leading=9.5, textColor=colors.HexColor("#67E8F9"), alignment=1)
    st_sec = ParagraphStyle("PSec", parent=base["Normal"], fontName=bold_font, fontSize=10.5, leading=13, textColor=c_indigo, spaceBefore=4, spaceAfter=4)
    st_kpi_lbl = ParagraphStyle("PKLbl", parent=base["Normal"], fontName=bold_font, fontSize=6.8, leading=8.5, textColor=c_muted, alignment=1)
    st_kpi_sub = ParagraphStyle("PKSub", parent=base["Normal"], fontName=reg_font, fontSize=6.5, leading=8.2, textColor=c_slate, alignment=1)
    st_th = ParagraphStyle("PTh", parent=base["Normal"], fontName=bold_font, fontSize=6.8, leading=8.5, textColor=c_white, splitLongWords=0)
    st_td = ParagraphStyle("PTd", parent=base["Normal"], fontName=reg_font, fontSize=6.7, leading=8.4, textColor=c_slate_dark, splitLongWords=0)
    st_td_bold = ParagraphStyle("PTdB", parent=st_td, fontName=bold_font, textColor=c_midnight)
    st_td_mono = ParagraphStyle("PTdM", parent=st_td, fontName=mono_font, fontSize=6.3, leading=8.2, textColor=c_slate)
    st_td_link = ParagraphStyle("PTdL", parent=st_td, fontName=reg_font, fontSize=6.4, leading=8.2, textColor=c_electric)
    st_td_muted = ParagraphStyle("PTdMu", parent=st_td, textColor=c_muted)
    st_note = ParagraphStyle("PNote", parent=base["Normal"], fontName=reg_font, fontSize=7.2, leading=9.6, textColor=c_slate)

    def _p(text: str, style=st_td) -> Paragraph:
        return Paragraph(text, style)

    story = []

    # ------------------------------------------------------------------
    # PAGE 1: EXECUTIVE ANALYTICS DASHBOARD
    # ------------------------------------------------------------------
    masthead = Table(
        [[
            [
                _p("SCHOLARS KINGDOM", st_title),
                _p("DIRECT MESSAGE DELIVERY &amp; EXTRA-FORCE ANALYTICS REPORT", ParagraphStyle("PS1", parent=st_sub, fontName=bold_font, textColor=colors.HexColor("#38BDF8"))),
                Spacer(1, 1.5 * mm),
                _p(
                    f"<b>Campaign:</b> {xml_escape(campaign_label)}  |  "
                    f"<b>Batch Scope:</b> {xml_escape(batch_label)}  |  "
                    f"<b>Generated:</b> {generated.strftime('%d %b %Y, %I:%M:%S %p IST')}",
                    st_sub,
                ),
                _p(
                    f"<b>Force Engine:</b> {xml_escape(force_mode_label)}  |  "
                    f"<b>Timezone:</b> India Standard Time (UTC+05:30)",
                    st_sub,
                ),
            ],
            [
                _p("ELISHA PRO", st_brand),
                Spacer(1, 1.5 * mm),
                _p("EXECUTIVE REPORT", st_tag),
                Spacer(1, 1.5 * mm),
                _p(f"<b>{success_rate:.1f}%</b> REACH", ParagraphStyle("PRch", parent=st_tag, fontSize=10.5, leading=12, textColor=colors.HexColor("#34D399"))),
            ],
        ]],
        colWidths=[usable_w - 54 * mm, 54 * mm],
    )
    masthead.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), c_midnight),
        ("BACKGROUND", (1, 0), (1, 0), c_indigo),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 11),
        ("RIGHTPADDING", (0, 0), (-1, -1), 11),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LINEBELOW", (0, 0), (-1, -1), 2.2, c_gold),
        ("LINEBEFORE", (1, 0), (1, 0), 1.0, c_cyan),
    ]))
    story.append(masthead)
    story.append(Spacer(1, 4.5 * mm))

    # 6 Colour-Coded KPI Cards
    def _kpi_card(title: str, big_val: str, sub: str, accent, bg):
        st_big = ParagraphStyle("PKV", parent=base["Normal"], fontName=bold_font, fontSize=15.5, leading=18.5, textColor=accent, alignment=1)
        t = Table(
            [
                [_p(title, st_kpi_lbl)],
                [_p(big_val, st_big)],
                [_p(sub, st_kpi_sub)],
            ],
            colWidths=[(usable_w - 15 * mm) / 6.0],
        )
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("LINEABOVE", (0, 0), (-1, 0), 2.8, accent),
            ("BOX", (0, 0), (-1, -1), 0.5, c_border),
            ("TOPPADDING", (0, 0), (-1, 0), 5),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    kpi_row = Table(
        [[
            _kpi_card("TOTAL TARGETS", f"{total}", f"{total_attempts} total tries", c_electric, colors.HexColor("#EEF2FF")),
            _kpi_card("DELIVERED", f"{delivered_total}", f"{success_rate:.1f}% overall rate", c_emerald, c_emerald_bg),
            _kpi_card("FORCE RECOVERED", f"{recovered_count}", f"{bot_direct_count} direct Bot API", c_violet, c_violet_bg),
            _kpi_card("BLOCKED / FAIL", f"{failed_count}", f"{blocked_count} hard blocked", c_rose, c_crimson_bg),
            _kpi_card("PHONES FOUND", f"{phones_found}", f"{usernames_found} @handles", c_cyan, c_cyan_lt),
            _kpi_card("SPEED & TIME", f"{throughput:.1f}/s", f"{elapsed_sec:.1f}s ({avg_latency}ms avg)", c_amber, c_amber_bg),
        ]],
        colWidths=[(usable_w) / 6.0] * 6,
    )
    kpi_row.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(kpi_row)
    story.append(Spacer(1, 5 * mm))

    # Vector Charts Row (Left: Donut Chart | Right: 100-Member Wave Performance Bar Chart)
    # Left Chart: Donut
    donut_w, chart_h = 128 * mm, 66 * mm
    d_donut = Drawing(donut_w, chart_h)
    d_donut.add(Rect(0, 0, donut_w, chart_h, fillColor=c_white, strokeColor=c_border, strokeWidth=0.6, rx=4, ry=4))
    d_donut.add(String(8, chart_h - 14, "DELIVERY OUTCOME DISTRIBUTION", fontName=bold_font, fontSize=8.5, fillColor=c_indigo))

    pie_vals = [bot_direct_count, recovered_count, blocked_count, other_fail_count]
    pie_labels = ["Bot API Direct", "Extra-Force Saved", "Blocked / Deleted", "Other Failures"]
    pie_colors = [c_emerald, c_violet, c_rose, c_amber]
    non_zero = [(v, l, col) for v, l, col in zip(pie_vals, pie_labels, pie_colors) if v > 0]
    if not non_zero:
        non_zero = [(1, "No Data", c_border)]

    pie = Pie()
    pie.x = 18
    pie.y = 14
    pie.width = 128
    pie.height = 128
    pie.data = [x[0] for x in non_zero]
    pie.labels = None
    pie.sideLabels = 0
    pie.startAngle = 90
    pie.strokeWidth = 0.8
    pie.strokeColor = c_white
    for idx, (_, _, col) in enumerate(non_zero):
        pie.slices[idx].fillColor = col
    d_donut.add(pie)

    # Donut hole + center metric
    cx, cy = pie.x + pie.width / 2.0, pie.y + pie.height / 2.0
    d_donut.add(Circle(cx, cy, 36, fillColor=c_white, strokeColor=c_white))
    d_donut.add(String(cx, cy + 4, f"{success_rate:.1f}%", textAnchor="middle", fontName=bold_font, fontSize=14, fillColor=c_midnight))
    d_donut.add(String(cx, cy - 9, "DELIVERED", textAnchor="middle", fontName=bold_font, fontSize=6.2, fillColor=c_muted))

    # Custom colour legend on right of donut
    lx = 166
    ly = chart_h - 46
    for v, l, col in zip(pie_vals, pie_labels, pie_colors):
        pct = (v / total * 100.0) if total else 0.0
        d_donut.add(Rect(lx, ly, 9, 9, fillColor=col, strokeWidth=0, rx=2, ry=2))
        d_donut.add(String(lx + 14, ly + 1.5, f"{l}", fontName=bold_font, fontSize=7.4, fillColor=c_slate_dark))
        d_donut.add(String(lx + 14, ly - 8.5, f"{v} users ({pct:.1f}%)", fontName=reg_font, fontSize=6.8, fillColor=c_muted))
        ly -= 28

    # Right Chart: 100-Member Wave Bar Chart
    bar_w = usable_w - donut_w - 4 * mm
    d_bar = Drawing(bar_w, chart_h)
    d_bar.add(Rect(0, 0, bar_w, chart_h, fillColor=c_white, strokeColor=c_border, strokeWidth=0.6, rx=4, ry=4))
    d_bar.add(String(10, chart_h - 14, "WAVE-BY-WAVE DELIVERY (100 MEMBERS / WAVE)", fontName=bold_font, fontSize=8.5, fillColor=c_indigo))

    wave_buckets: dict[int, list[int]] = {}
    for idx, r in enumerate(results):
        w_num = int(r.get("wave") or (idx // BATCH_SIZE + 1))
        b = wave_buckets.setdefault(w_num, [0, 0])  # [delivered, failed]
        if r.get("status") in ("SENT", "RECOVERED"):
            b[0] += 1
        else:
            b[1] += 1

    wave_keys = sorted(wave_buckets.keys())[:8] or [1]
    deliv_series = [wave_buckets.get(k, [0, 0])[0] for k in wave_keys]
    fail_series = [wave_buckets.get(k, [0, 0])[1] for k in wave_keys]
    max_y = max(max(deliv_series + fail_series + [10]), 10)
    step_y = max(5, ((max_y // 4) + 4) // 5 * 5)

    bc = VerticalBarChart()
    bc.x = 34
    bc.y = 24
    bc.width = bar_w - 50
    bc.height = chart_h - 54
    bc.data = [deliv_series, fail_series]
    bc.groupSpacing = 12
    bc.barSpacing = 2
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = max_y + step_y
    bc.valueAxis.valueStep = step_y
    bc.valueAxis.labels.fontName = reg_font
    bc.valueAxis.labels.fontSize = 6.8
    bc.valueAxis.labels.fillColor = c_muted
    bc.valueAxis.strokeColor = c_border
    bc.valueAxis.gridStrokeColor = colors.HexColor("#E2E8F0")
    bc.valueAxis.visibleGrid = 1
    bc.categoryAxis.categoryNames = [f"Wave {k}" for k in wave_keys]
    bc.categoryAxis.labels.fontName = bold_font
    bc.categoryAxis.labels.fontSize = 7.2
    bc.categoryAxis.labels.fillColor = c_slate
    bc.categoryAxis.strokeColor = c_border
    bc.bars[0].fillColor = c_emerald
    bc.bars[0].strokeColor = c_white
    bc.bars[1].fillColor = c_rose
    bc.bars[1].strokeColor = c_white
    d_bar.add(bc)

    # Bar legend
    d_bar.add(Rect(bar_w - 135, chart_h - 15, 8, 8, fillColor=c_emerald, strokeWidth=0, rx=1.5, ry=1.5))
    d_bar.add(String(bar_w - 123, chart_h - 13.5, "Delivered", fontName=bold_font, fontSize=7, fillColor=c_slate))
    d_bar.add(Rect(bar_w - 68, chart_h - 15, 8, 8, fillColor=c_rose, strokeWidth=0, rx=1.5, ry=1.5))
    d_bar.add(String(bar_w - 56, chart_h - 13.5, "Failed", fontName=bold_font, fontSize=7, fillColor=c_slate))

    charts_tbl = Table([[d_donut, Spacer(4 * mm, 1), d_bar]], colWidths=[donut_w, 4 * mm, bar_w])
    charts_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(charts_tbl)
    story.append(Spacer(1, 5 * mm))

    # Intelligence & Delivery Summary Strip on Page 1
    intel_rows = [
        [
            _p("AUDIENCE &amp; ENGINE INTELLIGENCE SUMMARY", st_th),
            _p("METRIC", st_th),
            _p("ENGINE DETAILS", st_th),
            _p("VALUE", st_th),
        ],
        [
            _p("Non-Blocked Reach Efficiency", st_td_bold),
            _p(f"<b>{non_block_rate:.1f}%</b> ({delivered_total} of {total - blocked_count} reachable)", st_td),
            _p("Batch / Wave Architecture", st_td_bold),
            _p(f"{BATCH_SIZE} members/wave (Concurrency {WAVE_CONCURRENCY}x)", st_td),
        ],
        [
            _p("Telegram Premium Accounts", st_td_bold),
            _p(f"{premium_found} detected", st_td),
            _p("Phone Numbers Exposed / Private", st_td_bold),
            _p(f"{phones_found} visible  |  {total - phones_found} hidden by Telegram privacy", st_td),
        ],
        [
            _p("Public @Usernames Available", st_td_bold),
            _p(f"{usernames_found} of {total} ({(usernames_found / total * 100.0 if total else 0):.1f}%)", st_td),
            _p("Media Optimization &amp; Force Passes", st_td_bold),
            _p(f"Cached file_id reuse  |  {total_attempts} total send attempts", st_td),
        ],
    ]
    intel_tbl = Table(intel_rows, colWidths=[64 * mm, 72 * mm, 64 * mm, usable_w - 200 * mm])
    intel_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_indigo),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [c_white, c_zebra]),
        ("BOX", (0, 0), (-1, -1), 0.6, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(intel_tbl)
    story.append(Spacer(1, 3 * mm))
    story.append(_p(
        "<b>Note:</b> Phone numbers are shown only where Telegram privacy settings or mutual contact records permit visibility; "
        "otherwise marked <i>Private</i>. <b>RECOVERED</b> indicates a recipient initially failed on Bot API but was successfully delivered via Extra-Force retry or Telethon fallback.",
        st_note,
    ))
    story.append(PageBreak())

    # ------------------------------------------------------------------
    # PAGE 2+: ULTRA-DETAILED 10-COLUMN RECIPIENT DELIVERY LEDGER
    # ------------------------------------------------------------------
    story.append(_p("RECIPIENT DELIVERY LEDGER (FULL AUDIT LOG)", st_sec))
    story.append(_p(
        f"Showing all <b>{len(results)}</b> processed recipients in IST (UTC+05:30). Click any blue @username to open profile directly.",
        st_note,
    ))
    story.append(Spacer(1, 2.5 * mm))

    col_w = [
        9 * mm,    # #
        32 * mm,   # Recipient Name
        34 * mm,   # Username
        22 * mm,   # Telegram ID
        28 * mm,   # Phone
        36 * mm,   # Account Info
        21 * mm,   # Status
        24 * mm,   # Channel & Tries
        23 * mm,   # Time (IST) & Speed
        usable_w - 229 * mm,  # Response / Details (~44mm)
    ]

    headers = [
        _p("#", st_th),
        _p("Recipient Name", st_th),
        _p("Username", st_th),
        _p("Telegram ID", st_th),
        _p("Phone", st_th),
        _p("Profile &amp; Activity", st_th),
        _p("Status", st_th),
        _p("Channel", st_th),
        _p("Time (IST)", st_th),
        _p("API Response / Reason", st_th),
    ]
    rows_data = [headers]
    row_bg_cmds: list[tuple] = []

    for idx, r in enumerate(results, start=1):
        uid = int(r.get("id") or 0)
        safe_name = xml_escape(_pdf_safe_name(r.get("name"), uid, supported_cps))
        disp_u, raw_u = _pdf_safe_username(r.get("username"), supported_cps)
        if raw_u:
            u_cell = _p(f'<a href="https://t.me/{xml_escape(raw_u)}" color="#4F46E5">{xml_escape(disp_u)}</a>', st_td_link)
        else:
            u_cell = _p("—", st_td_muted)

        phone_str = xml_escape(_pdf_safe_text(r.get("phone") or "Private", supported_cps, max_len=18, fallback="Private")).replace(" ", "&nbsp;")
        phone_style = st_td_bold if phone_str != "Private" else st_td_muted

        # Profile & Activity compact metadata
        prof_bits = []
        if r.get("is_premium"):
            prof_bits.append('<font color="#7C3AED"><b>Premium</b></font>')
        if r.get("last_seen"):
            prof_bits.append(f"Seen: {xml_escape(_pdf_safe_text(r.get('last_seen'), supported_cps, max_len=14, fallback=''))}")
        started = _fmt_iso_date(r.get("first_started_at"))
        if started:
            prof_bits.append(f"Start: {started}")
        if r.get("language_code"):
            prof_bits.append(f"Lang: {xml_escape(str(r['language_code']).upper()[:4])}")
        prof_cell = _p(" | ".join(prof_bits) if prof_bits else "Standard user", st_td_muted)

        status = str(r.get("status") or "FAILED").upper()
        cat = str(r.get("category") or "")
        if status == "RECOVERED":
            st_html = '<font color="#7C3AED"><b>RECOVERED</b></font>'
            row_bg_cmds.append(("BACKGROUND", (0, idx), (-1, idx), c_violet_bg))
        elif status == "SENT":
            st_html = '<font color="#059669"><b>SENT</b></font>'
            if idx % 2 == 0:
                row_bg_cmds.append(("BACKGROUND", (0, idx), (-1, idx), c_zebra))
        elif cat in ("BLOCKED", "DEACTIVATED"):
            st_html = f'<font color="#E11D48"><b>{cat}</b></font>'
            row_bg_cmds.append(("BACKGROUND", (0, idx), (-1, idx), c_crimson_bg))
        else:
            st_html = '<font color="#DC2626"><b>FAILED</b></font>'
            row_bg_cmds.append(("BACKGROUND", (0, idx), (-1, idx), c_amber_bg))

        ch_label = _pdf_safe_text(r.get("channel") or "Bot API", supported_cps, max_len=16, fallback="Bot API")
        tries = int(r.get("attempts") or 1)
        ch_cell = _p(f"{xml_escape(ch_label)} ({tries}x)", st_td)

        t_str = _pdf_safe_text(r.get("time_ist") or "—", supported_cps, max_len=18, fallback="—")
        lat = r.get("latency_ms")
        time_html = f"{xml_escape(t_str)}" + (f"<br/><font color='#64748B'>{int(lat)}ms</font>" if lat is not None else "")

        reason_raw = r.get("reason") or ("Accepted by Telegram" if status in ("SENT", "RECOVERED") else "Delivery failed")
        reason_clean = xml_escape(_pdf_safe_text(reason_raw, supported_cps, max_len=56, fallback="—"))
        reason_style = st_td_muted if status == "SENT" else st_td

        rows_data.append([
            _p(str(idx), st_td_muted),
            _p(safe_name, st_td_bold),
            u_cell,
            _p(str(uid), st_td_mono),
            _p(phone_str, phone_style),
            prof_cell,
            _p(st_html, st_td),
            ch_cell,
            _p(time_html, st_td),
            _p(reason_clean, reason_style),
        ])

    ledger = Table(rows_data, colWidths=col_w, repeatRows=1)
    ledger_style = [
        ("BACKGROUND", (0, 0), (-1, 0), c_midnight),
        ("LINEBELOW", (0, 0), (-1, 0), 1.6, c_cyan),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
        ("BOX", (0, 0), (-1, -1), 0.6, c_border),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, 0), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 5.5),
        ("TOPPADDING", (0, 1), (-1, -1), 3.4),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 3.4),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
    ] + row_bg_cmds
    ledger.setStyle(TableStyle(ledger_style))
    story.append(ledger)

    # ------------------------------------------------------------------
    # FINAL SECTION: FAILURE ANALYSIS & ACTIONABLE DIAGNOSTICS
    # ------------------------------------------------------------------
    failed_items = [r for r in results if r.get("status") not in ("SENT", "RECOVERED")]
    story.append(Spacer(1, 6 * mm))

    audit_blocks = [_p("FAILURE &amp; RECOVERY DIAGNOSTICS", st_sec)]
    if not failed_items:
        ok_box = Table(
            [[_p("<b>100% DELIVERY SUCCESS!</b> Every single recipient in this run received the broadcast with zero failures.", ParagraphStyle("POk", parent=st_note, textColor=c_emerald))]],
            colWidths=[usable_w],
        )
        ok_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_emerald_bg),
            ("BOX", (0, 0), (-1, -1), 0.8, c_emerald),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        audit_blocks.append(ok_box)
    else:
        reason_counts = Counter((r.get("category") or "OTHER", r.get("reason") or "Unknown") for r in failed_items)
        advice_map = {
            "BLOCKED": "User manually blocked Elisha — cannot be messaged until user unblocks.",
            "DEACTIVATED": "Deleted Telegram account — safe to prune from recipient list.",
            "NEVER_STARTED": "User never pressed /start on Bot API — enable Telethon Extra-Force or invite via group.",
            "CHAT_NOT_FOUND": "Bot has no active DM peer — enable Telethon Extra-Force to resolve via shared groups.",
            "RATE_LIMITED": "Temporary Telegram flood limit — re-run failed batch after 2 minutes.",
        }
        fa_rows = [[
            _p("Category", st_th),
            _p("Exact Reason", st_th),
            _p("Count", st_th),
            _p("Share", st_th),
            _p("Actionable Recommendation", st_th),
        ]]
        for (cat, rsn), cnt in reason_counts.most_common():
            share = cnt / len(failed_items) * 100.0
            fa_rows.append([
                _p(f"<b>{xml_escape(cat)}</b>", st_td),
                _p(xml_escape(_pdf_safe_text(rsn, supported_cps, max_len=55)), st_td),
                _p(f"<b>{cnt}</b>", st_td_bold),
                _p(f"{share:.1f}%", st_td),
                _p(xml_escape(advice_map.get(cat, "Inspect API log or retry on next wave.")), st_td_muted),
            ])
        fa_tbl = Table(fa_rows, colWidths=[30 * mm, 76 * mm, 16 * mm, 18 * mm, usable_w - 140 * mm])
        fa_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), c_rose),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [c_white, c_crimson_bg]),
            ("GRID", (0, 0), (-1, -1), 0.35, c_border),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        audit_blocks.append(fa_tbl)

    story.append(KeepTogether(audit_blocks))

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.build(story, canvasmaker=NumberedCanvas)


# ==============================================================================
# EXTRA-FORCE 100-MEMBER WAVE BROADCAST ENGINE
# ==============================================================================
def _progress_bar(done: int, total: int, width: int = 12) -> str:
    if total <= 0:
        return "░" * width
    filled = min(width, max(0, int(round((done / total) * width))))
    return "▓" * filled + "░" * (width - filled)


def _format_live_progress(
    *,
    total: int,
    processed: int,
    sent: int,
    recovered: int,
    blocked: int,
    failed: int,
    wave_idx: int,
    total_waves: int,
    stage_note: str,
    elapsed: float,
    done: bool = False,
) -> str:
    rem = max(0, total - processed)
    pct = (processed / total * 100.0) if total else 0.0
    spd = (processed / elapsed) if elapsed > 0.5 else 0.0
    title = "✅ <b>Scholars DM Completed</b>" if done else "📩 <b>Scholars DM in Progress</b>"
    return (
        f"{title}\n"
        f"<code>[{_progress_bar(processed, total)}] {pct:.0f}%</code>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total:</b> {total}\n"
        f"✅ <b>Delivered:</b> {sent}  <i>(⚡ Force Saved: {recovered})</i>\n"
        f"🚫 <b>Blocked:</b> {blocked}  |  ❌ <b>Other Fail:</b> {max(0, failed - blocked)}\n"
        f"⏳ <b>Remaining:</b> {rem}\n"
        f"📊 <b>Processed:</b> {processed}/{total}  (Wave {wave_idx}/{total_waves})\n"
        f"⚡ <b>Speed:</b> {spd:.1f} msg/s  |  ⏱️ {elapsed:.1f}s\n"
        f"<blockquote>{html_escape(stage_note)}</blockquote>"
    )


async def _bot_send_single_with_force(
    bot,
    user_id: int,
    *,
    photo_ref: dict[str, Any],
    photo_bytes: bytes | None,
    group_ids: list[int],
    profile_cache: dict[str, dict[str, Any]],
) -> tuple[bool, str, str, str, int, int]:
    """Send to one recipient via Bot API with automatic FloodWait + Peer Refresh + Text Fallback.

    Returns (ok, status_code, channel, reason_text, attempts, latency_ms).
    """
    t0 = time.monotonic()
    attempts = 0
    last_cat = "OTHER_ERROR"
    last_reason = "Unknown error"

    async def _try_send_photo(use_cached_id: bool) -> bool:
        nonlocal attempts, last_cat, last_reason
        attempts += 1
        media = photo_ref.get("file_id") if (use_cached_id and photo_ref.get("file_id")) else photo_bytes
        if media is not None:
            sent_msg = await bot.send_photo(
                chat_id=user_id,
                photo=media,
                caption=PROMO_CAPTION,
                reply_markup=PROMO_KEYBOARD,
                parse_mode=_promo_parse_mode(PROMO_CAPTION),
            )
            if not photo_ref.get("file_id") and getattr(sent_msg, "photo", None):
                photo_ref["file_id"] = sent_msg.photo[-1].file_id
            return True
        await bot.send_message(
            chat_id=user_id,
            text=PROMO_CAPTION,
            reply_markup=PROMO_KEYBOARD,
            parse_mode=_promo_parse_mode(PROMO_CAPTION),
        )
        return True

    # Stage 1: Primary Bot API send (auto-handles RetryAfter & transient network errors)
    for try_idx in range(3):
        try:
            await _try_send_photo(use_cached_id=(try_idx == 0))
            lat = int((time.monotonic() - t0) * 1000)
            ch = "Bot API" if attempts == 1 else "Bot Retry"
            st = "SENT" if attempts == 1 else "RECOVERED"
            return True, st, ch, "Accepted by Telegram", attempts, lat
        except RetryAfter as ra:
            wait_s = min(int(getattr(ra, "retry_after", 3) or 3) + 1, 30)
            await asyncio.sleep(wait_s)
            continue
        except (TimedOut, NetworkError) as exc:
            last_cat, last_reason, _ = _clean_error_text(exc)
            await asyncio.sleep(1.2 * (try_idx + 1))
            continue
        except (Forbidden, BadRequest, TelegramError) as exc:
            last_cat, last_reason, is_hard = _clean_error_text(exc)
            if is_hard:
                return False, last_cat, "Bot API", last_reason, attempts, int((time.monotonic() - t0) * 1000)
            break
        except Exception as exc:
            last_cat, last_reason, is_hard = _clean_error_text(exc)
            if is_hard:
                return False, last_cat, "Bot API", last_reason, attempts, int((time.monotonic() - t0) * 1000)
            break

    # Stage 2: Extra-Force Bot API Peer Warm + Fresh Photo / Text Fallback (for non-blocked failures)
    if last_cat in ("CHAT_NOT_FOUND", "OTHER_ERROR", "NETWORK", "FORBIDDEN"):
        try:
            chat_obj = await bot.get_chat(chat_id=user_id)
            if chat_obj is not None:
                ent = profile_cache.setdefault(str(user_id), {})
                if getattr(chat_obj, "first_name", None):
                    ent["first_name"] = chat_obj.first_name
                if getattr(chat_obj, "last_name", None):
                    ent["last_name"] = chat_obj.last_name
                if getattr(chat_obj, "username", None):
                    ent["username"] = chat_obj.username
                if getattr(chat_obj, "bio", None):
                    ent["bio"] = str(chat_obj.bio)[:120]
        except Exception:
            # Try refreshing membership from approved groups to get latest user metadata
            for gid in group_ids[:3]:
                try:
                    cm = await bot.get_chat_member(chat_id=gid, user_id=user_id)
                    if cm and getattr(cm, "user", None):
                        u = cm.user
                        ent = profile_cache.setdefault(str(user_id), {})
                        if u.first_name:
                            ent["first_name"] = u.first_name
                        if u.last_name:
                            ent["last_name"] = u.last_name
                        if u.username:
                            ent["username"] = u.username
                        if getattr(u, "language_code", None):
                            ent["language_code"] = u.language_code
                        if getattr(u, "is_premium", None):
                            ent["is_premium"] = bool(u.is_premium)
                        break
                except Exception:
                    continue

        # Retry with fresh photo bytes, then text+button, then plain text with link
        for fallback_mode in ("photo_raw", "text_btn", "text_plain"):
            try:
                attempts += 1
                if fallback_mode == "photo_raw" and photo_bytes is not None:
                    await bot.send_photo(chat_id=user_id, photo=photo_bytes, caption=PROMO_CAPTION, reply_markup=PROMO_KEYBOARD, parse_mode=_promo_parse_mode(PROMO_CAPTION))
                elif fallback_mode == "text_btn":
                    await bot.send_message(chat_id=user_id, text=PROMO_CAPTION, reply_markup=PROMO_KEYBOARD, parse_mode=_promo_parse_mode(PROMO_CAPTION))
                else:
                    await bot.send_message(chat_id=user_id, text=f"{PROMO_CAPTION}\n\n✨ Join: {INVITE_URL}", parse_mode=_promo_parse_mode(PROMO_CAPTION))
                lat = int((time.monotonic() - t0) * 1000)
                return True, "RECOVERED", "Bot Force", f"Delivered via {fallback_mode} fallback", attempts, lat
            except RetryAfter as ra:
                await asyncio.sleep(min(int(getattr(ra, "retry_after", 3) or 3) + 1, 20))
            except Exception as exc:
                last_cat, last_reason, is_hard = _clean_error_text(exc)
                if is_hard or last_cat in ("NEVER_STARTED", "CHAT_NOT_FOUND"):
                    break

    return False, last_cat, "Bot API", last_reason, attempts, int((time.monotonic() - t0) * 1000)


async def _run_broadcast(
    message,
    context: ContextTypes.DEFAULT_TYPE,
    recipients: list[dict[str, Any]],
    *,
    use_telethon_force: bool = True,
    batch_label: str = "",
    advance_cursor_to: int | None = None,
    total_registry_count: int | None = None,
) -> None:
    global _STOP_REQUESTED
    if _ACTIVE_BROADCAST_LOCK.locked():
        await message.reply_text('⚠️ A Scholars DM broadcast is already running — please wait for it to finish or stop it first.')
        return

    async with _ACTIVE_BROADCAST_LOCK:
        _STOP_REQUESTED = False
        t_start = time.monotonic()
        total = len(recipients)
        total_waves = max(1, (total + BATCH_SIZE - 1) // BATCH_SIZE)
        state = _load_batch_state()
        camp_num = int(state.get("last_campaign_id") or 0) + 1
        state["last_campaign_id"] = camp_num
        _save_batch_state(state)
        campaign_id = f"SK-{datetime.now(IST).strftime('%y%m%d')}-{camp_num:03d}"

        # Load approved group IDs for peer enrichment & Telethon group fallback
        group_ids: list[int] = []
        try:
            async with SessionLocal() as session:
                res = await session.execute(select(Group.id).where(Group.is_approved.is_(True)))
                group_ids = [int(x) for x in res.scalars().all()]
        except Exception:
            pass

        photo_bytes = IMAGE_PATH.read_bytes() if IMAGE_PATH.exists() else None
        photo_ref: dict[str, Any] = {"file_id": None}

        # Load & enrich metadata (local SQLite DB + cached profiles + Telethon batch lookup)
        profile_cache = _load_profile_cache()
        local_db_meta = await asyncio.to_thread(_read_local_db_profiles, [int(r["id"]) for r in recipients])
        for uid, info in local_db_meta.items():
            entry = profile_cache.setdefault(str(uid), {})
            for k, v in info.items():
                if v and not entry.get(k):
                    entry[k] = v

        stop_kb = InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="scholars_dm:stop")]])
        progress_msg = await message.reply_text(
            _format_live_progress(
                total=total,
                processed=0,
                sent=0,
                recovered=0,
                blocked=0,
                failed=0,
                wave_idx=1,
                total_waves=total_waves,
                stage_note="Warming profile metadata & photo cache...",
                elapsed=0.0,
            ),
            reply_markup=stop_kb,
            parse_mode="HTML",
        )

        # Fast batched Telethon profile/phone lookup (100 users per RPC, takes <1s)
        telethon_live = _get_live_telethon_client() is not None
        if telethon_live:
            await _enrich_profiles_telethon(recipients, profile_cache)

        results_by_id: dict[int, dict[str, Any]] = {}
        processed = 0
        sent_count = 0
        recovered_count = 0
        blocked_count = 0
        failed_count = 0
        last_edit_ts = 0.0

        async def _maybe_update_progress(wave_idx: int, note: str, *, force: bool = False):
            nonlocal last_edit_ts
            now = time.monotonic()
            if not force and (now - last_edit_ts) < 2.2:
                return
            last_edit_ts = now
            try:
                await progress_msg.edit_text(
                    _format_live_progress(
                        total=total,
                        processed=processed,
                        sent=sent_count,
                        recovered=recovered_count,
                        blocked=blocked_count,
                        failed=failed_count,
                        wave_idx=wave_idx,
                        total_waves=total_waves,
                        stage_note=note,
                        elapsed=now - t_start,
                    ),
                    reply_markup=stop_kb,
                    parse_mode="HTML",
                )
            except Exception:
                pass

        # Upload photo once via first available target (so remaining 99/wave reuse file_id!)
        sem = asyncio.Semaphore(WAVE_CONCURRENCY)

        for w_idx in range(total_waves):
            if _STOP_REQUESTED:
                break
            wave_num = w_idx + 1
            wave_slice = recipients[w_idx * BATCH_SIZE : (w_idx + 1) * BATCH_SIZE]
            await _maybe_update_progress(
                wave_num,
                f"Sending Wave {wave_num}/{total_waves} ({len(wave_slice)} members concurrently)...",
                force=True,
            )

            # Warm file_id sequentially on first member of Wave 1 so concurrent wave reuses file_id cleanly
            first_item = None
            rest_items = wave_slice
            if w_idx == 0 and wave_slice and photo_bytes is not None and not photo_ref.get("file_id"):
                first_item = wave_slice[0]
                rest_items = wave_slice[1:]

            async def _process_one(rec: dict[str, Any], wave_n: int):
                nonlocal processed, sent_count, recovered_count, blocked_count, failed_count
                if _STOP_REQUESTED:
                    return
                uid = int(rec["id"])
                async with sem:
                    ok, st_code, ch, rsn, tries, lat_ms = await _bot_send_single_with_force(
                        context.bot,
                        uid,
                        photo_ref=photo_ref,
                        photo_bytes=photo_bytes,
                        group_ids=group_ids,
                        profile_cache=profile_cache,
                    )

                pinfo = profile_cache.get(str(uid), {})
                merged_name = " ".join(filter(None, [
                    pinfo.get("first_name") or rec.get("first_name"),
                    pinfo.get("last_name") or rec.get("last_name"),
                ])).strip() or _display_name(rec)
                merged_uname = pinfo.get("username") or rec.get("username")
                phone_fmt = _format_phone(pinfo.get("phone") or rec.get("phone") or rec.get("phone_number"))

                now_str = datetime.now(IST).strftime("%I:%M:%S %p")
                if ok:
                    sent_count += 1
                    if st_code == "RECOVERED":
                        recovered_count += 1
                    row_status = st_code
                    row_cat = "OK"
                else:
                    failed_count += 1
                    row_cat = st_code
                    if st_code in ("BLOCKED", "DEACTIVATED", "BOT_ACCOUNT"):
                        blocked_count += 1
                    row_status = "FAILED"

                results_by_id[uid] = {
                    "id": uid,
                    "name": merged_name,
                    "username": merged_uname,
                    "phone": phone_fmt,
                    "is_premium": bool(pinfo.get("is_premium", False)),
                    "last_seen": pinfo.get("last_seen", ""),
                    "language_code": pinfo.get("language_code", ""),
                    "first_started_at": rec.get("first_started_at", ""),
                    "status": row_status,
                    "category": row_cat,
                    "channel": ch,
                    "attempts": tries,
                    "latency_ms": lat_ms,
                    "time_ist": now_str,
                    "reason": rsn,
                    "wave": wave_n,
                }
                processed += 1
                await _maybe_update_progress(wave_n, f"Wave {wave_n}/{total_waves} active ({processed}/{total})")

            if first_item is not None:
                await _process_one(first_item, wave_num)

            if rest_items and not _STOP_REQUESTED:
                await asyncio.gather(*(_process_one(r, wave_num) for r in rest_items))

            # Extra-Force Stage 3: Wave-end Bot API retry pass for non-blocked failures
            if not _STOP_REQUESTED:
                retry_candidates = [
                    r for r in wave_slice
                    if int(r["id"]) in results_by_id
                    and results_by_id[int(r["id"])]["status"] == "FAILED"
                    and results_by_id[int(r["id"])]["category"] not in ("BLOCKED", "DEACTIVATED", "BOT_ACCOUNT", "NEVER_STARTED")
                ]
                if retry_candidates:
                    await _maybe_update_progress(
                        wave_num,
                        f"⚡ Extra-Force Bot Retry Pass on {len(retry_candidates)} non-blocked targets...",
                        force=True,
                    )
                    await asyncio.sleep(2.0)
                    for rec in retry_candidates:
                        if _STOP_REQUESTED:
                            break
                        uid = int(rec["id"])
                        ok, _, _, rsn, tries2, lat2 = await _bot_send_single_with_force(
                            context.bot,
                            uid,
                            photo_ref=photo_ref,
                            photo_bytes=photo_bytes,
                            group_ids=group_ids,
                            profile_cache=profile_cache,
                        )
                        row = results_by_id[uid]
                        row["attempts"] = int(row.get("attempts") or 1) + tries2
                        if ok:
                            sent_count += 1
                            recovered_count += 1
                            failed_count = max(0, failed_count - 1)
                            row["status"] = "RECOVERED"
                            row["category"] = "OK"
                            row["channel"] = "Bot Force"
                            row["reason"] = "Delivered on Extra-Force Pass 2"
                            row["time_ist"] = datetime.now(IST).strftime("%I:%M:%S %p")
                            row["latency_ms"] = lat2

            if wave_num < total_waves and not _STOP_REQUESTED:
                await _maybe_update_progress(wave_num, f"Wave {wave_num} complete — cooling down {WAVE_COOLDOWN_SEC:.0f}s...", force=True)
                await asyncio.sleep(WAVE_COOLDOWN_SEC)

        # Extra-Force Stage 4: Telethon Userbot Fallback for remaining non-blocked failures (Chat not found / Never started)
        if use_telethon_force and telethon_live and not _STOP_REQUESTED:
            tf_targets = [
                r for r in recipients
                if int(r["id"]) in results_by_id
                and results_by_id[int(r["id"])]["status"] == "FAILED"
                and results_by_id[int(r["id"])]["category"] in ("CHAT_NOT_FOUND", "NEVER_STARTED", "FORBIDDEN", "OTHER_ERROR")
            ]
            if tf_targets:
                await _maybe_update_progress(
                    total_waves,
                    f"⚡ Telethon Extra-Force running on {len(tf_targets)} non-blocked targets...",
                    force=True,
                )
                for idx_t, rec in enumerate(tf_targets, start=1):
                    if _STOP_REQUESTED:
                        break
                    uid = int(rec["id"])
                    t_f0 = time.monotonic()
                    ok, cat_t, detail_t = await _telethon_force_deliver(rec, profile_cache, group_ids=group_ids)
                    row = results_by_id[uid]
                    row["attempts"] = int(row.get("attempts") or 1) + 1
                    pinfo = profile_cache.get(str(uid), {})
                    if pinfo.get("phone"):
                        row["phone"] = _format_phone(pinfo["phone"])
                    if pinfo.get("is_premium"):
                        row["is_premium"] = True
                    if pinfo.get("last_seen"):
                        row["last_seen"] = pinfo["last_seen"]

                    if ok:
                        sent_count += 1
                        recovered_count += 1
                        failed_count = max(0, failed_count - 1)
                        row["status"] = "RECOVERED"
                        row["category"] = "OK"
                        row["channel"] = "Telethon Force"
                        row["reason"] = detail_t
                        row["time_ist"] = datetime.now(IST).strftime("%I:%M:%S %p")
                        row["latency_ms"] = int((time.monotonic() - t_f0) * 1000)
                    else:
                        if cat_t in ("BLOCKED", "DEACTIVATED") and row["category"] not in ("BLOCKED", "DEACTIVATED"):
                            blocked_count += 1
                            row["category"] = cat_t
                        row["reason"] = detail_t

                    await _maybe_update_progress(
                        total_waves,
                        f"⚡ Telethon Extra-Force: {idx_t}/{len(tf_targets)} checked (Saved: {recovered_count})",
                    )
                    await asyncio.sleep(TELETHON_PACE_SEC)

        # Persist enriched profile cache + batch cursor
        _save_profile_cache(profile_cache)
        if advance_cursor_to is not None and not _STOP_REQUESTED:
            st_cur = _load_batch_state()
            st_cur["cursor"] = advance_cursor_to
            _save_batch_state(st_cur)

        # Ordered final results
        ordered_results = [results_by_id[int(r["id"])] for r in recipients if int(r["id"]) in results_by_id]
        elapsed_total = time.monotonic() - t_start

        # Build Advanced Level Colourful PDF Report
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        pdf_name = f"Scholars_DM_Analytics_{campaign_id}_{datetime.now(IST).strftime('%H%M%S')}.pdf"
        pdf_path = REPORT_DIR / pdf_name
        force_desc = (
            "Bot Multi-Pass + Telethon Extra-Force"
            if (use_telethon_force and telethon_live)
            else "Bot Multi-Pass Extra-Force"
        )
        await asyncio.to_thread(
            _build_pdf_report,
            pdf_path,
            ordered_results,
            len(ordered_results),
            sent_count,
            failed_count,
            meta={
                "campaign_label": campaign_id,
                "batch_label": batch_label or f"1-{len(ordered_results)} ({BATCH_SIZE}/wave)",
                "elapsed_sec": elapsed_total,
                "force_mode": force_desc,
            },
        )

        # Finalize progress card with Next 100 Batch button if applicable
        next_kb_rows = []
        if advance_cursor_to is not None and total_registry_count and advance_cursor_to < total_registry_count:
            next_end = min(total_registry_count, advance_cursor_to + BATCH_SIZE)
            next_kb_rows.append([
                InlineKeyboardButton(
                    f"➡️ Send Next 100 ({advance_cursor_to + 1}–{next_end})",
                    callback_data="scholars_dm:run_batch",
                )
            ])
        final_markup = InlineKeyboardMarkup(next_kb_rows) if next_kb_rows else None

        done_note = (
            "Broadcast stopped by Owner — partial Advanced PDF report attached below."
            if _STOP_REQUESTED
            else "Complete! Advanced Colourful PDF Analytics Report attached below."
        )
        try:
            await progress_msg.edit_text(
                _format_live_progress(
                    total=total,
                    processed=len(ordered_results),
                    sent=sent_count,
                    recovered=recovered_count,
                    blocked=blocked_count,
                    failed=failed_count,
                    wave_idx=total_waves,
                    total_waves=total_waves,
                    stage_note=done_note,
                    elapsed=elapsed_total,
                    done=True,
                ),
                reply_markup=final_markup,
                parse_mode="HTML",
            )
        except Exception:
            pass

        # Send the Advanced PDF report document
        try:
            rate = (sent_count / len(ordered_results) * 100.0) if ordered_results else 0.0
            with pdf_path.open("rb") as fh:
                await message.reply_document(
                    document=fh,
                    filename=pdf_name,
                    caption=(
                        f"📊 <b>SCHOLARS KINGDOM — ADVANCED DM REPORT</b>\n"
                        f"━━━━━━━━━━━━━━━━━━\n"
                        f"• <b>Campaign:</b> <code>{campaign_id}</code>\n"
                        f"• <b>Delivered:</b> <b>{sent_count}/{len(ordered_results)}</b> ({rate:.1f}%)\n"
                        f"• <b>Extra-Force Saved:</b> ⚡ <b>{recovered_count}</b>\n"
                        f"• <b>Blocked / Hard Fail:</b> {blocked_count}  |  <b>Other:</b> {max(0, failed_count - blocked_count)}\n"
                        f"• <b>Runtime:</b> {elapsed_total:.1f}s"
                    ),
                    parse_mode="HTML",
                )
        except Exception as exc:
            await message.reply_text(f"⚠️ Broadcast finished, but PDF upload failed: {type(exc).__name__}: {exc}")


# ==============================================================================
# COMMAND & CALLBACK HANDLERS (UPGRADED TO SCHOLARS SMART STUDIO PRO)
# ==============================================================================
async def scholars_promo_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    from app.handlers.scholars_studio import scholars_studio_command
    await scholars_studio_command(update, context)


def _render_dm_control_panel(recipients: list[dict[str, Any]]) -> tuple[str, InlineKeyboardMarkup]:
    from app.handlers.scholars_studio import render_dm_control_panel
    return render_dm_control_panel(recipients)


async def scholars_promo_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    from app.handlers.scholars_studio import scholars_studio_callback
    await scholars_studio_callback(update, context)


# ==============================================================================
# ELISHA_SCHOLARS_DM_TURBO_V66 (28x CONCURRENT + FILE_ID PREWARM + SMART-SKIP + ACTIVE-ONLY v67)
# ==============================================================================
BATCH_SIZE = 250
WAVE_CONCURRENCY = 28
WAVE_COOLDOWN_SEC = 0.25

if "_orig_run_broadcast_v66" not in globals():
    _orig_run_broadcast_v66 = _run_broadcast

    async def _run_broadcast(  # type: ignore[misc]
        message,
        context: ContextTypes.DEFAULT_TYPE,
        recipients: list[dict[str, Any]],
        *,
        use_telethon_force: bool = True,
        batch_label: str = "",
        advance_cursor_to: int | None = None,
        total_registry_count: int | None = None,
        active_only: bool = False,
    ) -> None:
        from app.services import scholars_dm_turbo as _sdt66
        import sys as _sys66
        await _sdt66.run_turbo_broadcast(
            _sys66.modules[__name__],
            message,
            context,
            recipients,
            use_telethon_force=use_telethon_force,
            batch_label=batch_label,
            advance_cursor_to=advance_cursor_to,
            total_registry_count=total_registry_count,
            active_only=active_only,
        )

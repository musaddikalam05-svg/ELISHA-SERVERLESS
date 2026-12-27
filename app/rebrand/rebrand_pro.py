"""app/rebrand/rebrand_pro.py — Advanced Rebrand Pro Mission Control + Smart Filename Engine + DM Forum Topic Manager (v2).

Features:
- /rebrand (and /REBRAND) Owner DM Control Panel
- 100% synced with /Fileuploadon and /Fileuploadoff (app/rebrand/data/file_upload_settings.json)
- Smart Filename Cleaner + Customizable Suffix (default: 『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』, editable to anything or OFF)
- Brand Handle & Link setup directly from DM (supports multi-word Unicode names + https://t.me/+... invite links)
- Target Topics & Watched Sources management (supports t.me/c/... links & chat_id topic_id)
- Built-in DM Forum Topic Name Checker & Live Renamer (💬 Forum Topics inside /rebrand):
  * Fetches live Forum Topics via Telethon (messages.GetForumTopicsRequest) + local DB fallback
  * Rename any topic (including General #1) directly from Owner DM via Bot API (with Telethon fallback)
  * Automatically syncs updated topic names into Rebrand Targets & local caches
- Live Diagnostics & Visible Error Reporting (ZERO silent failures in Owner DM)
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import asyncio
import html
import inspect
import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

from app.handlers.api_keys import OWNER_ID
from app.rebrand import config, db

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
BASE_PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(config.BASE_DIR) / "data"
UPLOAD_SETTING_PATH = DATA_DIR / "file_upload_settings.json"
PRO_CONFIG_PATH = DATA_DIR / "rebrand_pro_config.json"

_LOCK = threading.RLock()
_PENDING_TTL = 300
_TOPIC_CACHE: dict[int, dict[str, Any]] = {}
_TOPIC_CACHE_TTL = 45.0

DEFAULT_SUFFIX = "『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』"
SUFFIX_PRESETS: tuple[tuple[str, str], ...] = (
    ("『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』", "『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』"),
    ("𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", "𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"),
    ("• 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", "• 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"),
    ("By 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", "By 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"),
)

RENAME_EXTENSIONS = frozenset({
    ".pdf", ".zip", ".rar", ".7z", ".docx", ".doc", ".pptx", ".ppt",
    ".xlsx", ".epub", ".txt", ".mp4", ".mkv",
})


def _today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rbpro_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _default_pro_config() -> dict[str, Any]:
    return {
        "version": 2,
        "suffix_enabled": True,
        "filename_suffix": DEFAULT_SUFFIX,
        "previous_suffixes": [DEFAULT_SUFFIX, "𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"],
        "smart_clean_enabled": True,
        "dm_error_alerts": True,
        "saved_forum_groups": [],
        "stats": {
            "day_ist": _today_ist(),
            "processed_today": 0,
            "errors_today": 0,
        },
        "recent_errors": [],
        "last_success": None,
    }


def load_pro_config() -> dict[str, Any]:
    with _LOCK:
        cfg: dict[str, Any] | None = None
        try:
            if PRO_CONFIG_PATH.exists():
                raw = json.loads(PRO_CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg = raw
        except Exception:
            cfg = None

        if cfg is None:
            cfg = _default_pro_config()
            try:
                _write_json_atomic(PRO_CONFIG_PATH, cfg)
            except Exception:
                pass
            return cfg

        cfg.setdefault("version", 2)
        cfg.setdefault("suffix_enabled", True)
        cfg.setdefault("filename_suffix", DEFAULT_SUFFIX)
        cfg.setdefault("previous_suffixes", [DEFAULT_SUFFIX, "𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"])
        cfg.setdefault("smart_clean_enabled", True)
        cfg.setdefault("dm_error_alerts", True)
        cfg.setdefault("saved_forum_groups", [])
        cfg.setdefault("recent_errors", [])
        st = cfg.setdefault("stats", {})
        if st.get("day_ist") != _today_ist():
            cfg["stats"] = {"day_ist": _today_ist(), "processed_today": 0, "errors_today": 0}
        return cfg


def save_pro_config(cfg: dict[str, Any]) -> None:
    with _LOCK:
        _write_json_atomic(PRO_CONFIG_PATH, cfg)


def remember_forum_group(chat_id: int, title: str = "") -> None:
    cid = int(chat_id)
    with _LOCK:
        cfg = load_pro_config()
        saved = list(cfg.get("saved_forum_groups") or [])
        found = False
        for item in saved:
            if isinstance(item, dict) and int(item.get("chat_id", 0)) == cid:
                if title:
                    item["title"] = str(title)[:60]
                found = True
                break
        if not found:
            saved.append({"chat_id": cid, "title": str(title or f"Group {cid}")[:60]})
        cfg["saved_forum_groups"] = saved[-25:]
        try:
            save_pro_config(cfg)
        except Exception:
            pass


def is_uploads_enabled() -> bool:
    try:
        data = json.loads(UPLOAD_SETTING_PATH.read_text(encoding="utf-8"))
        return bool(data.get("enabled", True))
    except Exception:
        return True


def set_uploads_enabled(enabled: bool) -> None:
    _write_json_atomic(UPLOAD_SETTING_PATH, {"enabled": bool(enabled), "version": 1})


def record_rebrand_success(filename: str | None = None, kind: str = "file") -> None:
    with _LOCK:
        cfg = load_pro_config()
        st = cfg.setdefault("stats", {"day_ist": _today_ist(), "processed_today": 0, "errors_today": 0})
        st["processed_today"] = int(st.get("processed_today", 0)) + 1
        cfg["last_success"] = {
            "at": datetime.now(IST).strftime("%d %b %I:%M %p IST"),
            "kind": kind,
            "name": str(filename or kind)[:80],
        }
        try:
            save_pro_config(cfg)
        except Exception:
            pass


def record_rebrand_error(where: str, error: str) -> None:
    with _LOCK:
        cfg = load_pro_config()
        st = cfg.setdefault("stats", {"day_ist": _today_ist(), "processed_today": 0, "errors_today": 0})
        st["errors_today"] = int(st.get("errors_today", 0)) + 1
        errs = cfg.setdefault("recent_errors", [])
        errs.append({
            "at": datetime.now(IST).strftime("%d %b %I:%M:%S %p IST"),
            "where": str(where)[:40],
            "error": str(error)[:220],
        })
        cfg["recent_errors"] = errs[-8:]
        try:
            save_pro_config(cfg)
        except Exception:
            pass


def clear_rebrand_errors() -> None:
    with _LOCK:
        cfg = load_pro_config()
        cfg["recent_errors"] = []
        save_pro_config(cfg)


# ==============================================================================
# SMART FILENAME ENGINE v3 (MAIN BOOK TITLE + CUSTOM /rebrand SUFFIX ONLY)
# ==============================================================================
# ELISHA_SMART_FILENAME_ENGINE_V3
_URL_RE = re.compile(
    r"(?:https?://|ftp://|www\.|t\.me/|telegram\.me/|telegram\.dog/|bit\.ly/|tinyurl\.com/|youtu\.be/|drive\.google\.com/)"
    r"[^\s\)\]\}\»\』\】\"'<>]+",
    re.IGNORECASE,
)
_HANDLE_RE = re.compile(r"(?:^|[\s\(\[\{\-_|/])@[A-Za-z0-9_]{3,32}(?=$|[\s\)\]\}\-_|/.,])", re.IGNORECASE)
_BARE_DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|in|org|net|xyz|info|co\.in|org\.in|ac\.in|gov\.in|edu\.in|co|me|io|edu|"
    r"tk|ml|ga|cf|gq|site|online|club|store|live|pro|app|dev|link|click|top|vip|icu|"
    r"fun|tech|guru|today|world|blog|news|page|pages|space|website|blogspot|wordpress|pw)\b"
    r"(?:/[^\s\)\]\}\»\』\】]*)?",
    re.IGNORECASE,
)
_BRACKET_GROUP_RE = re.compile(r"([\(\[\{【『《«])([^\(\)\[\]\{\}【】『』《》«»]{0,140})([\)\]\}】』》»])")
_EMPTY_BRACKETS_RE = re.compile(r"[\(\[\{【『《«]\s*[\)\]\}】』》»]")
_STRAY_BRACKETS_RE = re.compile(r"[\(\)\[\]\{\}【】『』《》«»]")
_BAD_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_DUP_COUNTER_RE = re.compile(r"^\s*(?:copy\s*(?:of\s*)?|\d{1,2})\s*$", re.IGNORECASE)

_PROMO_PHRASES_RE = re.compile(
    r"\b(?:"
    r"downloaded\s+from|uploaded\s+by|shared\s+by|provided\s+by|brought\s+to\s+you\s+by|"
    r"scanned\s+by|compiled\s+by|rebranded\s+by|edited\s+by|powered\s+by|credit(?:s)?\s*(?:to|by)?|"
    r"courtesy\s*(?:of)?|join\s+(?:us|our|now|telegram|channel|group)|"
    r"telegram\s*(?:channel|group|bot|id|link)?|official\s+(?:channel|group|telegram)|"
    r"for\s+more\s+(?:pdfs?|books?|notes?|material|updates?)|"
    r"visit\s+(?:us|our|website|site)|click\s+here|tap\s+to\s+join|subscribe(?:\s+now)?|"
    r"free\s+(?:pdf\s+)?download|download\s+free|free\s+e?books?|"
    r"crack\s*jee|crack\s*neet|jee\s*books?\s*(?:free|pdf)|neet\s*books?\s*(?:free|pdf)|"
    r"pdf\s*drive|z[\-\s]?lib(?:rary)?|libgen|anna'?s?\s+archive|ocean\s*of\s*pdf|"
    r"watermark(?:ed|\s+removed)?|copy\s+of"
    r")\b",
    re.IGNORECASE,
)

_JUNK_INSIDE_BRACKET_RE = re.compile(
    r"(?:https?://|www\.|t\.me/|telegram|@|crackjee|crackneet|pdfdrive|z[\-\s]?lib|libgen|"
    r"download|upload|shared\s+by|join|channel|visit|official|watermark|free\s+pdf|"
    r"\.(?:com|in|org|net|xyz|info|co|me|io|tk|ml|site|online|guru|blogspot|wordpress)\b)",
    re.IGNORECASE,
)

_LEADING_JUNK_ID_RE = re.compile(r"^\s*(?:doc|file|img|pdf|vid|document)?[_\-\s]*\d{5,}[_\-\s]+", re.IGNORECASE)
_TRAILING_JUNK_NUM_RE = re.compile(r"(?:\s*\(\s*\d{1,2}\s*\)|\s+\-\s*copy(?:\s*\d*)?)\s*$", re.IGNORECASE)
_DANGLING_EDGE_WORDS_RE = re.compile(r"(?:^(?:join|by|from|via)\s+|\s+(?:join|by|from|via)$)", re.IGNORECASE)


def set_filename_suffix(new_suffix: str) -> str:
    clean = _BAD_FS_CHARS_RE.sub("", str(new_suffix or "")).strip()
    with _LOCK:
        cfg = load_pro_config()
        old_s = str(cfg.get("filename_suffix") or "").strip()
        prev = list(cfg.get("previous_suffixes") or [])
        for cand in (old_s, clean):
            if cand and cand not in prev:
                prev.append(cand)
        cfg["previous_suffixes"] = prev[-12:]
        if clean:
            cfg["filename_suffix"] = clean
            cfg["suffix_enabled"] = True
        else:
            cfg["suffix_enabled"] = False
        save_pro_config(cfg)
    return clean


def _dedupe_consecutive_words(text: str) -> str:
    words = text.split()
    out: list[str] = []
    for w in words:
        if out and out[-1].lower() == w.lower() and not w.isdigit():
            continue
        out.append(w)
    return " ".join(out)


def smart_clean_filename(
    filename: str,
    brand_handle: str = "",
    strip_foreign_fn: Callable[[str], str] | None = None,
) -> str:
    """Extract ONLY the clean main book title and append the configured /rebrand suffix."""
    if not filename:
        return filename

    cfg = load_pro_config()
    suffix_on = bool(cfg.get("suffix_enabled", True))
    suffix = str(cfg.get("filename_suffix") or "").strip()
    smart_on = bool(cfg.get("smart_clean_enabled", True))
    prev_suffixes = list(cfg.get("previous_suffixes") or [])

    raw = str(filename).strip()
    stem, ext = os.path.splitext(raw)
    while ext and stem.lower().endswith(ext.lower()):
        stem = stem[: -len(ext)].rstrip(" ._-")
    ext_low = ext.lower()

    known_tags = [suffix, DEFAULT_SUFFIX, "𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", "Musaddik", *prev_suffixes]
    for tag in sorted({t for t in known_tags if t}, key=len, reverse=True):
        stem = stem.replace(tag, " ")
        stem = re.sub(re.escape(tag), " ", stem, flags=re.IGNORECASE)

    if brand_handle:
        bh_plain = re.sub(r"[^\w\s']+", "", str(brand_handle)).strip()
        if len(bh_plain) >= 4:
            stem = re.sub(re.escape(bh_plain), " ", stem, flags=re.IGNORECASE)

    if smart_on:
        # Step 1: Remove bracketed junk/domain/promo/duplicate-counter blocks completely;
        #         cleanly unwrap meaningful book brackets (e.g. [Career_Point_Kota] -> Career Point Kota).
        def _clean_bracket(match: re.Match) -> str:
            inner = match.group(2).strip()
            inner_norm = inner.replace("_", " ").strip()
            if not inner_norm or _DUP_COUNTER_RE.match(inner_norm):
                return " "
            if _JUNK_INSIDE_BRACKET_RE.search(inner_norm):
                return " "
            return f" {inner} "

        for _ in range(3):
            new_stem = _BRACKET_GROUP_RE.sub(_clean_bracket, stem)
            if new_stem == stem:
                break
            stem = new_stem

        # Step 2: Strip URLs and @handles BEFORE replacing underscores (keeps @user_name intact!)
        stem = _URL_RE.sub(" ", stem)
        stem = _HANDLE_RE.sub(" ", stem)

        # Step 3: Replace underscores with spaces so bare domains like _crackneet.in_ match cleanly!
        stem = stem.replace("_", " ")
        stem = _BARE_DOMAIN_RE.sub(" ", stem)

        if callable(strip_foreign_fn):
            try:
                stripped = strip_foreign_fn(stem)
                if stripped and stripped.strip():
                    stem = stripped
            except Exception:
                pass

        stem = _PROMO_PHRASES_RE.sub(" ", stem)
        stem = _BAD_FS_CHARS_RE.sub(" ", stem)
        stem = _EMPTY_BRACKETS_RE.sub(" ", stem)
        stem = _STRAY_BRACKETS_RE.sub(" ", stem)
        stem = _LEADING_JUNK_ID_RE.sub("", stem)
        stem = _TRAILING_JUNK_NUM_RE.sub("", stem)

        stem = re.sub(r"\.{2,}", " ", stem)
        stem = re.sub(r"(?<!\d)(?<!\b[A-Za-z])\.(?!\d|[A-Za-z]\.)", " ", stem)
        stem = re.sub(r"[\|~`^]+", " ", stem)
        stem = re.sub(r"\s*[-–—]+\s*$", "", stem)
        stem = re.sub(r"^\s*[-–—]+\s*", "", stem)
        stem = re.sub(r"\s*[-–—]{2,}\s*", " - ", stem)
        stem = re.sub(r"\s{2,}", " ", stem).strip(" ._-•·,;:!+")
        for _ in range(2):
            stem = _DANGLING_EDGE_WORDS_RE.sub("", stem).strip(" ._-•·,;:!+")
        stem = _dedupe_consecutive_words(stem)
    else:
        if callable(strip_foreign_fn):
            try:
                stem = strip_foreign_fn(stem) or stem
            except Exception:
                pass
        stem = _BAD_FS_CHARS_RE.sub(" ", stem)
        stem = re.sub(r"[\s_]{2,}", " ", stem).strip(" _-")

    if not stem:
        stem = "Study Material"

    if suffix_on and suffix and (not ext_low or ext_low in RENAME_EXTENSIONS):
        max_stem_len = max(24, 180 - len(suffix) - len(ext) - 2)
        if len(stem) > max_stem_len:
            stem = stem[:max_stem_len].rstrip(" ._-")
        if not stem.endswith(suffix):
            stem = f"{stem} {suffix}"

    return f"{stem}{ext}" if ext else stem

# ==============================================================================
# SAFE DB INTROSPECTION HELPERS
# ==============================================================================
def _db_get_brand() -> dict[str, Any]:
    try:
        db.init_db()
        if hasattr(db, "get_rebrand_brand"):
            res = db.get_rebrand_brand()
            if isinstance(res, dict):
                return res
    except Exception:
        logger.debug("db.get_rebrand_brand failed", exc_info=True)
    return {}


def _db_set_brand(handle: str, link: str) -> tuple[bool, str]:
    handle = str(handle or "").strip()
    link = str(link or "").strip()
    if not handle:
        return False, "Brand handle cannot be empty."
    if link and not link.startswith(("http://", "https://", "t.me/")):
        link = "https://t.me/" + link.lstrip("@")
    elif link.startswith("t.me/"):
        link = "https://" + link
    if not link:
        link = "https://t.me/" + handle.lstrip("@")

    try:
        db.init_db()
        for fn_name in ("set_rebrand_brand", "save_rebrand_brand", "upsert_rebrand_brand"):
            fn = getattr(db, fn_name, None)
            if callable(fn):
                sig = inspect.signature(fn)
                if len(sig.parameters) >= 2:
                    fn(handle, link)
                    return True, f"Brand saved: {handle}"
    except Exception as exc:
        logger.debug("db set_rebrand_brand failed: %s", exc)

    try:
        with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                if "brand_handle" in cols and "brand_link" in cols:
                    if "id" in cols:
                        conn.execute(
                            f'INSERT OR REPLACE INTO "{tbl}" (id, brand_handle, brand_link) VALUES (1, ?, ?)',
                            (handle, link),
                        )
                    else:
                        conn.execute(f'DELETE FROM "{tbl}"')
                        conn.execute(
                            f'INSERT INTO "{tbl}" (brand_handle, brand_link) VALUES (?, ?)',
                            (handle, link),
                        )
                    conn.commit()
                    return True, f"Brand saved: {handle}"
    except Exception as exc:
        return False, f"DB error: {exc}"
    return False, "Brand table not found; use /rebrandbrand @Handle https://t.me/link"


def _db_get_targets() -> list[dict[str, Any]]:
    try:
        db.init_db()
        if hasattr(db, "get_rebrand_targets"):
            rows = db.get_rebrand_targets() or []
            return [dict(r) if not isinstance(r, dict) else r for r in rows]
    except Exception:
        logger.debug("db.get_rebrand_targets failed", exc_info=True)
    return []


def _db_add_target(chat_id: int, topic_id: int | None, topic_name: str) -> tuple[bool, str]:
    cid = int(chat_id)
    tid = int(topic_id) if (topic_id is not None and int(topic_id) > 0) else 0
    tname = str(topic_name or (f"Topic #{tid}" if tid else f"Chat {cid}")).strip()
    try:
        db.init_db()
        for fn_name in ("add_rebrand_target", "set_rebrand_target", "save_rebrand_target"):
            fn = getattr(db, fn_name, None)
            if callable(fn):
                params = list(inspect.signature(fn).parameters.keys())
                if len(params) >= 3:
                    fn(cid, tid, tname)
                elif len(params) == 2:
                    fn(cid, tid)
                remember_forum_group(cid)
                return True, f"Target added: {tname} ({cid} / #{tid})"
    except Exception as exc:
        logger.debug("db add_rebrand_target failed: %s", exc)

    try:
        with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                if "target" not in tbl.lower():
                    continue
                cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                if "chat_id" in cols and "topic_id" in cols:
                    if "topic_name" in cols:
                        conn.execute(
                            f'INSERT OR REPLACE INTO "{tbl}" (chat_id, topic_id, topic_name) VALUES (?, ?, ?)',
                            (cid, tid, tname),
                        )
                    else:
                        conn.execute(
                            f'INSERT OR REPLACE INTO "{tbl}" (chat_id, topic_id) VALUES (?, ?)',
                            (cid, tid),
                        )
                    conn.commit()
                    remember_forum_group(cid)
                    return True, f"Target added: {tname} ({cid} / #{tid})"
    except Exception as exc:
        return False, f"DB error: {exc}"
    return False, "Could not add target; run /rebrandtarget inside the target topic."


def _db_update_target_name_if_exists(chat_id: int, topic_id: int, new_name: str) -> bool:
    """Sync renamed forum topic name into Rebrand target label if that topic is a target."""
    cid = int(chat_id)
    tid = int(topic_id)
    updated = False
    try:
        if Path(config.DB_PATH).exists():
            with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
                tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                for tbl in tables:
                    if "target" not in tbl.lower():
                        continue
                    cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    if "chat_id" in cols and "topic_id" in cols and "topic_name" in cols:
                        cur = conn.execute(
                            f'UPDATE "{tbl}" SET topic_name=? WHERE chat_id=? AND topic_id=?',
                            (new_name, cid, tid),
                        )
                        if cur.rowcount and cur.rowcount > 0:
                            updated = True
                conn.commit()
    except Exception:
        logger.debug("Target name sync skipped", exc_info=True)
    return updated


def _db_remove_target(chat_id: int, topic_id: int | None) -> tuple[bool, str]:
    cid = int(chat_id)
    tid = int(topic_id) if topic_id else 0
    try:
        db.init_db()
        for fn_name in ("remove_rebrand_target", "delete_rebrand_target"):
            fn = getattr(db, fn_name, None)
            if callable(fn):
                params = list(inspect.signature(fn).parameters.keys())
                if len(params) >= 2:
                    fn(cid, tid)
                    if tid == 0:
                        try:
                            fn(cid, None)
                        except Exception:
                            pass
                    return True, f"Target removed ({cid} / #{tid})"
    except Exception:
        pass

    try:
        with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                if "target" not in tbl.lower():
                    continue
                cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                if "chat_id" in cols and "topic_id" in cols:
                    if tid == 0:
                        conn.execute(
                            f'DELETE FROM "{tbl}" WHERE chat_id=? AND (topic_id IS NULL OR topic_id=0)',
                            (cid,),
                        )
                    else:
                        conn.execute(
                            f'DELETE FROM "{tbl}" WHERE chat_id=? AND topic_id=?',
                            (cid, tid),
                        )
                    conn.commit()
                    return True, f"Target removed ({cid} / #{tid})"
    except Exception as exc:
        return False, f"DB error: {exc}"
    return False, "Target not found."


def _db_get_sources() -> list[dict[str, Any]]:
    try:
        db.init_db()
        for fn_name in ("get_rebrand_sources", "get_rebrand_watched", "list_rebrand_sources"):
            fn = getattr(db, fn_name, None)
            if callable(fn):
                rows = fn() or []
                return [dict(r) if not isinstance(r, dict) else r for r in rows]
    except Exception:
        pass

    try:
        if Path(config.DB_PATH).exists():
            with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
                conn.row_factory = sqlite3.Row
                tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                for tbl in tables:
                    if "source" in tbl.lower() or "watch" in tbl.lower():
                        cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                        if "chat_id" in cols:
                            rows = conn.execute(f'SELECT * FROM "{tbl}"').fetchall()
                            return [dict(r) for r in rows]
    except Exception:
        pass
    return []


def _db_remove_source(chat_id: int, topic_id: int | None) -> tuple[bool, str]:
    cid = int(chat_id)
    tid = int(topic_id) if topic_id else 0
    try:
        db.init_db()
        for fn_name in ("remove_rebrand_source", "delete_rebrand_source", "unwatch_rebrand_source"):
            fn = getattr(db, fn_name, None)
            if callable(fn):
                fn(cid, tid or None)
                return True, f"Unwatched ({cid} / #{tid})"
    except Exception:
        pass
    try:
        with sqlite3.connect(str(config.DB_PATH), timeout=10) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            for tbl in tables:
                if "source" in tbl.lower() or "watch" in tbl.lower():
                    cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    if "chat_id" in cols and "topic_id" in cols:
                        if tid == 0:
                            conn.execute(
                                f'DELETE FROM "{tbl}" WHERE chat_id=? AND (topic_id IS NULL OR topic_id=0)',
                                (cid,),
                            )
                        else:
                            conn.execute(
                                f'DELETE FROM "{tbl}" WHERE chat_id=? AND topic_id=?',
                                (cid, tid),
                            )
                        conn.commit()
                        return True, f"Unwatched ({cid} / #{tid})"
    except Exception as exc:
        return False, f"DB error: {exc}"
    return False, "Source not found."


def _parse_target_input(raw: str) -> tuple[int | None, int | None, str]:
    """Parse 'https://t.me/c/4424008724/179219 Physics' or '-1004424008724 179219 Physics'."""
    s = str(raw or "").strip()
    m = re.search(r"(?:https?://)?t\.me/c/(\d+)(?:/(\d+))?(?:/\d+)?", s)
    if m:
        cid = int("-100" + m.group(1))
        tid = int(m.group(2)) if m.group(2) else 0
        rest = (s[: m.start()] + " " + s[m.end() :]).strip()
        return cid, tid, rest

    parts = s.split()
    if parts and re.fullmatch(r"-\d+", parts[0]):
        cid = int(parts[0])
        if len(parts) >= 2 and parts[1].isdigit():
            tid = int(parts[1])
            label = " ".join(parts[2:]).strip()
            return cid, tid, label
        label = " ".join(parts[1:]).strip()
        return cid, 0, label

    return None, None, ""


# ==============================================================================
# LIVE FORUM TOPIC MANAGER (CHECK + RENAME FROM OWNER DM INSIDE /REBRAND)
# ==============================================================================
def _get_telethon_clients(context: ContextTypes.DEFAULT_TYPE) -> list[Any]:
    """Collect connected Telethon clients (personal userbot first, then rebrand MTProto)."""
    clients: list[Any] = []
    seen_ids: set[int] = set()

    def _add(cli: Any) -> None:
        if cli is None or id(cli) in seen_ids:
            return
        try:
            is_conn = getattr(cli, "is_connected", None)
            if callable(is_conn) and not is_conn():
                return
            seen_ids.add(id(cli))
            clients.append(cli)
        except Exception:
            pass

    try:
        from app.rebrand.handlers import mtproto_client
        if hasattr(mtproto_client, "get_personal_mtproto_client"):
            _add(mtproto_client.get_personal_mtproto_client(context))
        if hasattr(mtproto_client, "get_mtproto_client"):
            _add(mtproto_client.get_mtproto_client(context))
    except Exception:
        pass

    try:
        from app.services import chatautomation_userbot as cu
        for attr in ("get_client", "_get_client"):
            fn = getattr(cu, attr, None)
            if callable(fn):
                _add(fn())
        for attr in ("_CLIENT", "CLIENT", "client", "_client"):
            _add(getattr(cu, attr, None))
    except Exception:
        pass

    return clients


def _read_sendfile_topics(chat_id: int | None = None) -> tuple[dict[int, str], dict[int, dict[int, str]]]:
    """Read known groups and cached topic names from sendfile SQLite DB if present."""
    groups: dict[int, str] = {}
    topics_by_chat: dict[int, dict[int, str]] = {}
    try:
        from app.handlers import sendfile
        if hasattr(sendfile, "_db"):
            with sendfile._db() as conn:
                try:
                    for row in conn.execute("SELECT chat_id, thread_id, title FROM topic_names").fetchall():
                        cid, tid, title = int(row[0]), int(row[1]), str(row[2] or "").strip()
                        if chat_id is None or cid == int(chat_id):
                            groups.setdefault(cid, f"Group {cid}")
                            if title:
                                topics_by_chat.setdefault(cid, {})[tid] = title
                except Exception:
                    pass
                try:
                    for row in conn.execute("SELECT chat_id, thread_id, title FROM destinations").fetchall():
                        cid = int(row[0])
                        tid = int(row[1] or 0)
                        title = str(row[2] or "").strip()
                        if chat_id is None or cid == int(chat_id):
                            groups.setdefault(cid, f"Group {cid}")
                            if tid > 0 and title:
                                topics_by_chat.setdefault(cid, {}).setdefault(tid, title)
                except Exception:
                    pass
    except Exception:
        pass
    return groups, topics_by_chat


def _update_sendfile_topic_cache(chat_id: int, topic_id: int, new_name: str) -> None:
    try:
        from app.handlers import sendfile
        if hasattr(sendfile, "_db"):
            with sendfile._db() as conn:
                conn.execute(
                    "INSERT INTO topic_names(chat_id, thread_id, title) VALUES(?,?,?) "
                    "ON CONFLICT(chat_id, thread_id) DO UPDATE SET title=excluded.title",
                    (int(chat_id), int(topic_id), str(new_name)),
                )
                conn.execute(
                    "UPDATE destinations SET title=? WHERE chat_id=? AND thread_id=?",
                    (str(new_name), int(chat_id), int(topic_id)),
                )
                conn.commit()
    except Exception:
        pass


def _read_elisha_db_groups() -> dict[int, str]:
    """Best-effort read of known supergroups from Elisha's main SQLite DB."""
    out: dict[int, str] = {}
    candidates = [
        BASE_PROJECT_DIR / "elisha.db",
        BASE_PROJECT_DIR / "app" / "data" / "elisha.db",
        BASE_PROJECT_DIR / "data" / "elisha.db",
    ]
    for dbp in candidates:
        if not dbp.exists():
            continue
        try:
            with sqlite3.connect(str(dbp), timeout=5) as conn:
                tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                for tbl in ("groups", "group"):
                    if tbl not in tables:
                        continue
                    cols = [c[1] for c in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
                    id_col = "chat_id" if "chat_id" in cols else ("telegram_chat_id" if "telegram_chat_id" in cols else ("id" if "id" in cols else None))
                    title_col = "title" if "title" in cols else ("name" if "name" in cols else None)
                    if not id_col:
                        continue
                    sel = f'"{id_col}", "{title_col}"' if title_col else f'"{id_col}", ""'
                    for row in conn.execute(f'SELECT {sel} FROM "{tbl}" LIMIT 50').fetchall():
                        try:
                            cid = int(row[0])
                        except (TypeError, ValueError):
                            continue
                        if cid < -100000000000:
                            out[cid] = str(row[1] or f"Group {cid}")
        except Exception:
            continue
    return out


async def discover_forum_groups(context: ContextTypes.DEFAULT_TYPE) -> list[dict[str, Any]]:
    """Discover known supergroups across Rebrand DB, Sendfile DB, Elisha DB, and Saved Groups."""
    raw_groups: dict[int, str] = {}

    cfg = load_pro_config()
    for item in cfg.get("saved_forum_groups") or []:
        if isinstance(item, dict) and item.get("chat_id"):
            raw_groups[int(item["chat_id"])] = str(item.get("title") or f"Group {item['chat_id']}")

    for t in _db_get_targets():
        cid = int(t["chat_id"])
        raw_groups.setdefault(cid, f"Group {cid}")
    for s in _db_get_sources():
        cid = int(s["chat_id"])
        raw_groups.setdefault(cid, f"Group {cid}")

    sf_groups, _ = _read_sendfile_topics()
    for cid, title in sf_groups.items():
        if cid < -100000000000:
            raw_groups.setdefault(cid, title)

    for cid, title in _read_elisha_db_groups().items():
        raw_groups.setdefault(cid, title)

    verified: list[dict[str, Any]] = []
    for cid, fallback_title in list(raw_groups.items())[:25]:
        title = fallback_title
        is_forum = True
        try:
            chat_obj = await context.bot.get_chat(cid)
            title = str(getattr(chat_obj, "title", None) or fallback_title)
            is_forum = bool(getattr(chat_obj, "is_forum", False))
            if not is_forum:
                continue
        except Exception:
            # Keep if already configured as a target/source/saved group
            pass
        verified.append({"chat_id": cid, "title": title, "is_forum": is_forum})

    verified.sort(key=lambda x: x["title"].lower())
    return verified


async def fetch_forum_topics_live(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    *,
    force: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    """Fetch forum topics live via Telethon (messages.GetForumTopicsRequest), merged with local caches.

    Returns: (topics_list, source_badge)
    """
    cid = int(chat_id)
    now = time.time()
    cached = _TOPIC_CACHE.get(cid)
    if not force and cached and (now - cached["at"]) < _TOPIC_CACHE_TTL:
        return list(cached["topics"]), str(cached["source"])

    topics_map: dict[int, dict[str, Any]] = {}
    source_badge = "Cache"

    # 1. Try LIVE Telethon messages.GetForumTopicsRequest
    clients = _get_telethon_clients(context)
    for cli in clients:
        try:
            from telethon.tl.functions.messages import GetForumTopicsRequest
            peer = await cli.get_input_entity(cid)
            offset_date = None
            offset_id = 0
            offset_topic = 0
            fetched_any = False
            for _page_i in range(4):  # up to 400 topics
                res = await cli(
                    GetForumTopicsRequest(
                        peer=peer,
                        offset_date=offset_date,
                        offset_id=offset_id,
                        offset_topic=offset_topic,
                        limit=100,
                        q=None,
                    )
                )
                batch = list(getattr(res, "topics", None) or [])
                if not batch:
                    break
                fetched_any = True
                for tp in batch:
                    tid = int(getattr(tp, "id", 0) or 0)
                    title = str(getattr(tp, "title", "") or "").strip()
                    if tid <= 0 or not title:
                        continue
                    topics_map[tid] = {
                        "topic_id": tid,
                        "name": title,
                        "closed": bool(getattr(tp, "closed", False)),
                        "pinned": bool(getattr(tp, "pinned", False)),
                        "live": True,
                    }
                if len(batch) < 100:
                    break
                last_tp = batch[-1]
                offset_topic = int(getattr(last_tp, "id", 0) or 0)
                offset_id = int(getattr(last_tp, "top_message", 0) or 0)
                offset_date = getattr(last_tp, "date", None)
                if offset_topic <= 0:
                    break
            if fetched_any:
                source_badge = "Live MTProto ✅"
                break
        except Exception as exc:
            logger.debug("GetForumTopicsRequest via %s failed: %s", type(cli).__name__, exc)
            continue

    # 2. Merge local known topics (Rebrand Targets + Sendfile topic_names)
    target_ids: set[int] = set()
    for t in _db_get_targets():
        if int(t["chat_id"]) == cid:
            tid = int(t.get("topic_id") or 0)
            if tid > 0:
                target_ids.add(tid)
                topics_map.setdefault(tid, {
                    "topic_id": tid,
                    "name": str(t.get("topic_name") or f"Topic #{tid}"),
                    "closed": False,
                    "pinned": False,
                    "live": False,
                })

    _, sf_topics_by_chat = _read_sendfile_topics(cid)
    for tid, title in (sf_topics_by_chat.get(cid) or {}).items():
        topics_map.setdefault(tid, {
            "topic_id": tid,
            "name": title,
            "closed": False,
            "pinned": False,
            "live": False,
        })

    # Always include General topic #1 if group has topics so owner can rename General too
    if topics_map and 1 not in topics_map:
        topics_map[1] = {
            "topic_id": 1,
            "name": "General",
            "closed": False,
            "pinned": False,
            "live": False,
        }

    topics_list = list(topics_map.values())
    for tp in topics_list:
        tp["is_target"] = tp["topic_id"] in target_ids

    # Sort: General (#1) first, then pinned, then by topic_id ascending
    topics_list.sort(key=lambda x: (0 if x["topic_id"] == 1 else 1, 0 if x["pinned"] else 1, x["topic_id"]))

    _TOPIC_CACHE[cid] = {"at": now, "topics": topics_list, "source": source_badge}
    return topics_list, source_badge


async def rename_forum_topic_live(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    topic_id: int,
    new_name: str,
) -> tuple[bool, str]:
    """Rename an actual Telegram Forum Topic from Owner DM (Bot API primary + Telethon fallback)."""
    cid = int(chat_id)
    tid = int(topic_id)
    clean_name = str(new_name or "").strip()
    if not clean_name:
        return False, "Topic name cannot be empty."
    if len(clean_name) > 128:
        return False, "Telegram Forum Topic name can be at most 128 characters."

    bot_err = ""
    try:
        if tid == 1:
            await context.bot.edit_general_forum_topic(chat_id=cid, name=clean_name)
        else:
            await context.bot.edit_forum_topic(chat_id=cid, message_thread_id=tid, name=clean_name)
        _TOPIC_CACHE.pop(cid, None)
        synced = _db_update_target_name_if_exists(cid, tid, clean_name)
        _update_sendfile_topic_cache(cid, tid, clean_name)
        sync_note = " + Rebrand Target synced" if synced else ""
        return True, f"Topic #{tid} renamed to '{clean_name}' ✅{sync_note}"
    except Exception as exc:
        err_low = str(exc).lower()
        if "topic_not_modified" in err_low or "not modified" in err_low:
            _TOPIC_CACHE.pop(cid, None)
            _db_update_target_name_if_exists(cid, tid, clean_name)
            return True, f"Topic #{tid} pehle se '{clean_name}' hi hai ✅"
        bot_err = f"{type(exc).__name__}: {exc}"
        logger.warning("Bot API edit_forum_topic failed (%s/%s): %s", cid, tid, bot_err)

    # Telethon fallback (in case bot lacks Manage Topics but owner userbot has rights)
    for cli in _get_telethon_clients(context):
        try:
            from telethon.tl.functions.messages import EditForumTopicRequest
            peer = await cli.get_input_entity(cid)
            await cli(EditForumTopicRequest(peer=peer, topic_id=tid, title=clean_name))
            _TOPIC_CACHE.pop(cid, None)
            synced = _db_update_target_name_if_exists(cid, tid, clean_name)
            _update_sendfile_topic_cache(cid, tid, clean_name)
            sync_note = " + Rebrand Target synced" if synced else ""
            return True, f"Topic #{tid} renamed via MTProto to '{clean_name}' ✅{sync_note}"
        except Exception as exc2:
            logger.debug("Telethon EditForumTopicRequest failed: %s", exc2)

    record_rebrand_error("topic_rename", bot_err)
    if "not enough rights" in bot_err.lower() or "can_manage_topics" in bot_err.lower() or "administrator" in bot_err.lower():
        return False, "The bot does not have 'Manage Topics' admin permission in this group."
    return False, f"Rename fail hua: {bot_err[:140]}"


async def _render_forum_groups_view(context: ContextTypes.DEFAULT_TYPE) -> tuple[str, InlineKeyboardMarkup]:
    groups = await discover_forum_groups(context)
    lines = [
        "💬 <b>FORUM TOPIC MANAGER (DM CONTROL)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        "Group select karo jiske Forum Topics check ya rename karne hain:\n",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not groups:
        lines.append("<i>Abhi koi forum group detected nahi hua.</i>")
        lines.append("<i>Neeche <b>🔗 Open by Link / ID</b> tap karke kisi bhi topic ka link please enter.</i>")
    else:
        for idx, g in enumerate(groups[:12], start=1):
            cid = g["chat_id"]
            title = g["title"]
            lines.append(f"{idx}. 🏛 <b>{html.escape(title[:36])}</b> (<code>{cid}</code>)")
            btn_lbl = re.sub(r"\s+", " ", title).strip()[:26] or f"Group {idx}"
            rows.append([InlineKeyboardButton(f"💬 {btn_lbl}", callback_data=f"rbpro:ft_grp:{cid}:0")])

    rows.append([
        InlineKeyboardButton("🔗 Open by Link / ID", callback_data="rbpro:ft_link"),
        InlineKeyboardButton("🔄 Refresh", callback_data="rbpro:ft_groups"),
    ])
    rows.append([InlineKeyboardButton("⬅️ Back to /rebrand", callback_data="rbpro:home")])
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(rows)


async def _render_forum_topics_list_view(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    page: int = 0,
    *,
    force: bool = False,
    query_filter: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    cid = int(chat_id)
    try:
        chat_obj = await context.bot.get_chat(cid)
        g_title = str(getattr(chat_obj, "title", None) or f"Group {cid}")
    except Exception:
        g_title = f"Group {cid}"
    remember_forum_group(cid, g_title)

    topics, source_badge = await fetch_forum_topics_live(context, cid, force=force)
    q_low = query_filter.strip().lower()
    if q_low:
        filtered = [
            tp for tp in topics
            if q_low in tp["name"].lower() or q_low == str(tp["topic_id"])
        ]
    else:
        filtered = topics

    per_page = 8
    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = filtered[page * per_page : (page + 1) * per_page]

    lines = [
        f"💬 <b>FORUM TOPICS • {html.escape(g_title[:34])}</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"🆔 Group: <code>{cid}</code> • Source: <b>{html.escape(source_badge)}</b>",
        f"📊 Showing <b>{len(chunk)}</b> of <b>{total}</b> topics (Page {page + 1}/{total_pages})",
    ]
    if q_low:
        lines.append(f"🔍 Filter: <code>{html.escape(query_filter)}</code>")
    lines.append("")

    rows: list[list[InlineKeyboardButton]] = []
    if not chunk:
        lines.append("<i>Koi topic nahi mila. Neeche <b>✏️ Rename by Topic ID</b> ya <b>🔗 Link</b> use karo.</i>")
    else:
        for tp in chunk:
            tid = tp["topic_id"]
            name = tp["name"]
            badges = ""
            if tp.get("is_target"):
                badges += " 🎯"
            if tp.get("closed"):
                badges += " 🔒"
            if tp.get("pinned"):
                badges += " 📌"
            lines.append(f"• <code>#{tid}</code> — <b>{html.escape(name[:55])}</b>{badges}")
            btn_name = re.sub(r"\s+", " ", name).strip()[:24] or f"Topic {tid}"
            rows.append([
                InlineKeyboardButton(
                    f"✏️ #{tid} • {btn_name}",
                    callback_data=f"rbpro:ft_ren:{cid}:{tid}",
                )
            ])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"rbpro:ft_grp:{cid}:{page - 1}"))
    nav.append(InlineKeyboardButton("🔄 Live Reload", callback_data=f"rbpro:ft_reload:{cid}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"rbpro:ft_grp:{cid}:{page + 1}"))
    rows.append(nav)

    rows.append([
        InlineKeyboardButton("🔍 Search", callback_data=f"rbpro:ft_search:{cid}"),
        InlineKeyboardButton("✏️ Rename by ID", callback_data=f"rbpro:ft_byid:{cid}"),
    ])
    rows.append([
        InlineKeyboardButton("🔄 Sync Target Names", callback_data=f"rbpro:ft_sync:{cid}"),
        InlineKeyboardButton("🏛 All Groups", callback_data="rbpro:ft_groups"),
    ])
    rows.append([InlineKeyboardButton("⬅️ Back to /rebrand", callback_data="rbpro:home")])

    lines += [
        "",
        "<i>Kisi bhi topic button par tap karke uska live Telegram naam turant change karo 👆</i>",
    ]
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(rows)


# ==============================================================================
# LIVE DIAGNOSTICS & PRE-FLIGHT GUARD
# ==============================================================================
def get_rebrand_diagnostics() -> dict[str, Any]:
    cfg = load_pro_config()
    uploads_on = is_uploads_enabled()
    brand = _db_get_brand()
    targets = _db_get_targets()
    sources = _db_get_sources()

    sendfile_active = False
    try:
        from app.handlers import sendfile
        sendfile_active = sendfile._get_setting("collecting", "0") == "1"
    except Exception:
        pass

    mtproto_ok = False
    try:
        from app.rebrand.handlers import mtproto_client
        cl = getattr(mtproto_client, "_client", None) or getattr(mtproto_client, "client", None)
        if cl is not None and hasattr(cl, "is_connected"):
            mtproto_ok = bool(cl.is_connected())
    except Exception:
        pass

    problems: list[str] = []
    if not uploads_on:
        problems.append("🔴 Rebrand Uploads OFF hai (Tap ♻️ Uploads ON ya /Fileuploadon)")
    if not brand or not brand.get("brand_handle"):
        problems.append("🔴 Brand Handle set nahi hai (Tap ✨ Brand Setup ya /rebrandbrand)")
    if not targets:
        problems.append("🔴 Koi Target Topic set nahi hai (Tap 🎯 Targets → ➕ Add Target ya topic me /rebrandtarget)")
    if sendfile_active:
        problems.append("⚠️ /sendfile collector ON hai — DM files abhi Sendfile le raha hai")

    return {
        "uploads_on": uploads_on,
        "brand": brand,
        "targets": targets,
        "sources": sources,
        "sendfile_active": sendfile_active,
        "mtproto_ok": mtproto_ok,
        "problems": problems,
        "cfg": cfg,
    }


async def check_owner_dm_preflight(update: Update, kind: str = "file") -> bool:
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or chat.type != "private" or not user or (not _elisha_is_owner(user.id)) or not msg:
        return True

    brand = _db_get_brand()
    targets = _db_get_targets()
    missing: list[str] = []
    if not brand or not brand.get("brand_handle"):
        missing.append("• <b>Brand Handle</b> set nahi hai (e.g. <code>@ScholarsKingdom</code>)")
    if not targets:
        missing.append("• <b>Koi Target Topic</b> configured nahi hai")

    if not missing:
        return True

    record_rebrand_error(f"dm_{kind}", "Blocked: " + "; ".join(re.sub(r"<[^>]+>", "", m) for m in missing))
    await msg.reply_text(
        f"⚠️ <b>Rebrand {html.escape(kind.upper())} ruk gaya!</b>\n\n"
        + "\n".join(missing)
        + "\n\n<i>Neeche button tap karke 10 second me setup complete karo 👇</i>",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✨ Brand Setup", callback_data="rbpro:brand"),
                InlineKeyboardButton("🎯 Add Target", callback_data="rbpro:targets"),
            ],
            [InlineKeyboardButton("⚙️ Open /rebrand Panel", callback_data="rbpro:home")],
        ]),
    )
    return False


# ==============================================================================
# OWNER DM /REBRAND PRO CONTROL PANEL
# ==============================================================================
def _is_owner_private(update: Update) -> bool:
    u = update.effective_user
    c = update.effective_chat
    return bool(u and c and _elisha_is_owner(u.id) and c.type == "private")


def render_dashboard_html() -> str:
    d = get_rebrand_diagnostics()
    cfg = d["cfg"]
    uploads_on = d["uploads_on"]
    sfx_on = bool(cfg.get("suffix_enabled", True))
    sfx = str(cfg.get("filename_suffix") or DEFAULT_SUFFIX)
    smart_on = bool(cfg.get("smart_clean_enabled", True))
    brand = d["brand"]
    targets = d["targets"]
    sources = d["sources"]
    st = cfg.get("stats", {})
    errs = cfg.get("recent_errors") or []

    sample_out = smart_clean_filename("NEET_Physics_Ch01_@OtherBot.pdf")
    brand_str = (
        f"<code>{html.escape(str(brand.get('brand_handle')))}</code>"
        if brand.get("brand_handle")
        else "🔴 <i>Not Set</i>"
    )
    mt_str = "🟢 Connected (50MB+ OK)" if d["mtproto_ok"] else "🟡 Bot API (up to 50MB)"

    lines = [
        "♻️ <b>ELISHA REBRAND PRO • MISSION CONTROL</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"📤 <b>Rebrand Uploads:</b> {'🟢 ON' if uploads_on else '🔴 OFF'} <i>(synced with /Fileuploadon &amp; /Fileuploadoff)</i>",
        f"🏷 <b>Filename Suffix:</b> {'🟢 ON' if sfx_on else '🔴 OFF'} • <code>{html.escape(sfx)}</code>",
        f"🧹 <b>Smart Rename Clean:</b> {'🟢 ON' if smart_on else '🔴 OFF'}",
        f"📄 <b>Preview:</b> <code>{html.escape(sample_out)}</code>",
        "",
        f"✨ <b>Brand:</b> {brand_str}",
        f"🎯 <b>Target Topics:</b> <b>{len(targets)}</b>  •  👁 <b>Watched Sources:</b> <b>{len(sources)}</b>",
        f"⚡ <b>Transfer Engine:</b> {mt_str}",
        f"📊 <b>Today:</b> {st.get('processed_today', 0)} rebranded • {st.get('errors_today', 0)} errors",
    ]

    if d["problems"]:
        lines.append("")
        lines.append("🚨 <b>PROBLEMS DETECTED:</b>")
        for pr in d["problems"]:
            lines.append(f"   {pr}")
    elif errs:
        last_e = errs[-1]
        lines.append("")
        lines.append(f"⚠️ <b>Last Error ({last_e['at']}):</b> <i>{html.escape(last_e['error'][:90])}</i>")
    else:
        lines.append("")
        lines.append("✅ <b>System Status:</b> All ready! DM me PDF/Photo/ZIP please enter.")

    lines += [
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        "<i>Commands: /rebrand • /Fileuploadon • /Fileuploadoff • /rebrandtarget • /rebrandbrand</i>",
    ]
    return "\n".join(lines)[:4050]


def _dashboard_kb() -> InlineKeyboardMarkup:
    d = get_rebrand_diagnostics()
    cfg = d["cfg"]
    up_on = d["uploads_on"]
    sfx_on = bool(cfg.get("suffix_enabled", True))
    t_cnt = len(d["targets"])
    s_cnt = len(d["sources"])
    err_cnt = len(d["problems"]) + len(cfg.get("recent_errors") or [])

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"♻️ Uploads: {'ON ✅' if up_on else 'OFF 🔴'}",
                callback_data="rbpro:toggle_uploads",
            ),
            InlineKeyboardButton(
                f"🏷 Suffix: {'ON ✅' if sfx_on else 'OFF 🔴'}",
                callback_data="rbpro:toggle_suffix",
            ),
        ],
        [
            InlineKeyboardButton("✏️ Change Suffix", callback_data="rbpro:suffix"),
            InlineKeyboardButton("✨ Brand Setup", callback_data="rbpro:brand"),
        ],
        [
            InlineKeyboardButton(f"🎯 Targets ({t_cnt})", callback_data="rbpro:targets"),
            InlineKeyboardButton(f"👁 Watched ({s_cnt})", callback_data="rbpro:sources"),
        ],
        [
            InlineKeyboardButton("💬 Forum Topics (Check/Rename)", callback_data="rbpro:ft_groups"),
        ],
        [
            InlineKeyboardButton(
                f"🩺 Health & Errors{f' ({err_cnt})' if err_cnt else ''}",
                callback_data="rbpro:health",
            ),
            InlineKeyboardButton("🧪 Test Rename", callback_data="rbpro:test_rename"),
        ],
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="rbpro:home"),
            InlineKeyboardButton("❌ Close", callback_data="rbpro:close"),
        ],
    ])


def _render_suffix_view() -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_pro_config()
    sfx_on = bool(cfg.get("suffix_enabled", True))
    sfx = str(cfg.get("filename_suffix") or DEFAULT_SUFFIX)
    smart_on = bool(cfg.get("smart_clean_enabled", True))
    p1 = smart_clean_filename("Allen_Physics_Kinematics_@RandomChannel.pdf")
    p2 = smart_clean_filename("NEET_2026__Mock_Tests_[t.me_xyz].zip")

    text = (
        "🏷 <b>SMART FILENAME &amp; SUFFIX STUDIO</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔘 <b>Suffix Status:</b> {'🟢 ON' if sfx_on else '🔴 OFF'}\n"
        f"🔖 <b>Current Suffix:</b> <code>{html.escape(sfx)}</code>\n"
        f"🧹 <b>Smart Junk Cleaner:</b> {'🟢 ON' if smart_on else '🔴 OFF'}\n\n"
        "<b>Live Rename Preview:</b>\n"
        f"• <code>{html.escape(p1)}</code>\n"
        f"• <code>{html.escape(p2)}</code>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Preset tap karo ya ✏️ Custom Suffix par click karke apna naam/font bhejo:</i>"
    )
    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"🏷 Suffix: {'ON ✅' if sfx_on else 'OFF 🔴'}",
                callback_data="rbpro:toggle_suffix_view",
            ),
            InlineKeyboardButton(
                f"🧹 Smart Clean: {'ON ✅' if smart_on else 'OFF 🔴'}",
                callback_data="rbpro:toggle_smart_clean",
            ),
        ],
        [
            InlineKeyboardButton("『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』", callback_data="rbpro:sfx_preset:0"),
            InlineKeyboardButton("𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", callback_data="rbpro:sfx_preset:1"),
        ],
        [
            InlineKeyboardButton("• 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", callback_data="rbpro:sfx_preset:2"),
            InlineKeyboardButton("By 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴", callback_data="rbpro:sfx_preset:3"),
        ],
        [
            InlineKeyboardButton("✏️ Set Custom Suffix", callback_data="rbpro:sfx_custom"),
        ],
        [InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="rbpro:home")],
    ])
    return text, kb


def _render_brand_view() -> tuple[str, InlineKeyboardMarkup]:
    brand = _db_get_brand()
    handle = str(brand.get("brand_handle") or "").strip()
    link = str(brand.get("brand_link") or "").strip()
    text = (
        "✨ <b>REBRAND IDENTITY (CAPTION BRANDING)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏷 <b>Brand Handle:</b> {f'<code>{html.escape(handle)}</code>' if handle else '🔴 <i>Not Set</i>'}\n"
        f"🔗 <b>Brand Link:</b> {f'<code>{html.escape(link)}</code>' if link else '🔴 <i>Not Set</i>'}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Neeche button dabao aur apna Brand Name + Link DM me bhejo (e.g. <code>𝚂𝙲𝙷𝙾𝙻𝙰𝚁'𝚂 𝙺𝙸𝙽𝙶𝙳𝙾𝙼 https://t.me/+...</code>):</i>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Set / Change Brand", callback_data="rbpro:brand_edit")],
        [InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="rbpro:home")],
    ])
    return text, kb


def _render_targets_view() -> tuple[str, InlineKeyboardMarkup]:
    targets = _db_get_targets()
    lines = [
        "🎯 <b>REBRAND • TARGET TOPICS</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not targets:
        lines.append("🔴 <b>Abhi koi target topic configured nahi hai!</b>")
        lines.append("<i>Isi wajah se DM me file bhejne par picker nahi aa raha tha.</i>")
        lines.append("\n➕ <b>Add Target</b> tap karke topic link bhejo ya group ke topic me <code>/rebrandtarget</code> chalao.")
    else:
        for idx, t in enumerate(targets[:15], start=1):
            cid = int(t["chat_id"])
            tid = int(t.get("topic_id") or 0)
            name = str(t.get("topic_name") or (f"Topic #{tid}" if tid else f"Chat {cid}")).strip()
            clean_btn = re.sub(r"[^0-9A-Za-z_ .-]+", "", name).strip() or f"Target {idx}"
            lines.append(f"{idx}. 📌 <b>{html.escape(name[:35])}</b>\n   Chat: <code>{cid}</code> • Topic: <code>{tid or 'Main'}</code>")
            rows.append([
                InlineKeyboardButton(f"📌 {clean_btn[:20]}", callback_data="rbpro:noop"),
                InlineKeyboardButton("🗑 Del", callback_data=f"rbpro:tgt_del:{cid}:{tid}"),
            ])

    rows.append([InlineKeyboardButton("➕ Add Target Topic", callback_data="rbpro:tgt_add")])
    rows.append([InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="rbpro:home")])
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(rows)


def _render_sources_view() -> tuple[str, InlineKeyboardMarkup]:
    sources = _db_get_sources()
    lines = [
        "👁 <b>REBRAND • WATCHED SOURCE TOPICS</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not sources:
        lines.append("<i>Koi group source topic watched nahi hai.</i>")
        lines.append("<i>Kisi bhi group topic me <code>/rebrandwatch</code> chalao auto-rebrand ke liye.</i>")
    else:
        for idx, s in enumerate(sources[:15], start=1):
            cid = int(s["chat_id"])
            tid = int(s.get("topic_id") or 0)
            lines.append(f"{idx}. 👁 Chat <code>{cid}</code> • Topic <code>{tid or 'Main'}</code>")
            rows.append([
                InlineKeyboardButton(f"👁 {cid} #{tid}", callback_data="rbpro:noop"),
                InlineKeyboardButton("🗑 Unwatch", callback_data=f"rbpro:src_del:{cid}:{tid}"),
            ])
    rows.append([InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="rbpro:home")])
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(rows)


def _render_health_view() -> tuple[str, InlineKeyboardMarkup]:
    d = get_rebrand_diagnostics()
    cfg = d["cfg"]
    errs = cfg.get("recent_errors") or []
    last_ok = cfg.get("last_success")

    try:
        from app.services.ai_key_status_service import list_gemini_keys, list_groq_keys
        g_cnt = len(list_groq_keys())
        gem_cnt = len(list_gemini_keys())
    except Exception:
        g_cnt = gem_cnt = 0

    lines = [
        "🩺 <b>REBRAND • LIVE DIAGNOSTICS &amp; ERRORS</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"📤 <b>Uploads Toggle:</b> {'🟢 ON' if d['uploads_on'] else '🔴 OFF'}",
        f"✨ <b>Brand Handle:</b> {'🟢 Set' if d['brand'].get('brand_handle') else '🔴 Missing'}",
        f"🎯 <b>Targets Count:</b> {'🟢 ' + str(len(d['targets'])) if d['targets'] else '🔴 0 (Missing)'}",
        f"📦 <b>Sendfile Conflict:</b> {'⚠️ Collecting Active' if d['sendfile_active'] else '🟢 Clear'}",
        f"⚡ <b>MTProto Engine:</b> {'🟢 Connected' if d['mtproto_ok'] else '🟡 Bot API Fallback (up to 50MB)'}",
        f"🤖 <b>AI Caption Keys:</b> Groq {g_cnt} • Gemini {gem_cnt}",
    ]
    if last_ok:
        lines.append(f"✅ <b>Last Success:</b> {html.escape(last_ok['name'])} ({last_ok['at']})")

    if d["problems"]:
        lines.append("\n🚨 <b>Active Problems:</b>")
        for p in d["problems"]:
            lines.append(f"• {p}")

    if errs:
        lines.append("\n🧾 <b>Recent Runtime Errors:</b>")
        for e in errs[-5:]:
            lines.append(f"• <b>{e['at']}</b> [{html.escape(e['where'])}]:\n  <code>{html.escape(e['error'][:110])}</code>")
    else:
        lines.append("\n✅ <b>Recent Runtime Errors:</b> None")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🧹 Clear Errors", callback_data="rbpro:clear_errors"),
            InlineKeyboardButton("🔄 Recheck", callback_data="rbpro:health"),
        ],
        [InlineKeyboardButton("⬅️ Back to Dashboard", callback_data="rbpro:home")],
    ])
    return "\n".join(lines)[:4050], kb


async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    safe_txt = str(text or "")[:4050]
    try:
        await query.edit_message_text(text=safe_txt, parse_mode="HTML", reply_markup=kb)
    except Exception as exc:
        if "message is not modified" in str(exc).lower():
            return
        try:
            await query.message.reply_text(text=safe_txt, parse_mode="HTML", reply_markup=kb)
        except Exception:
            raise


async def rebrand_pro_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner_private(update):
        return
    context.user_data.pop("rbpro_pending", None)
    try:
        await update.effective_message.reply_text(
            render_dashboard_html(),
            parse_mode="HTML",
            reply_markup=_dashboard_kb(),
        )
    except Exception as exc:
        logger.exception("rebrand_pro_command failed")
        await update.effective_message.reply_text(
            f"⚠️ Rebrand panel error: {type(exc).__name__}: {str(exc)[:180]}"
        )


async def rebrand_pro_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data or not query.data.startswith("rbpro:"):
        return
    if not update.effective_user or (not _elisha_is_owner(update.effective_user.id)):
        await query.answer("⛔ Owner only.", show_alert=True)
        raise ApplicationHandlerStop

    try:
        parts = query.data.split(":")
        action = parts[1] if len(parts) > 1 else "home"

        if action == "noop":
            await query.answer()
            raise ApplicationHandlerStop

        if action == "close":
            context.user_data.pop("rbpro_pending", None)
            try:
                await query.message.delete()
            except Exception:
                await query.answer("Closed")
            raise ApplicationHandlerStop

        if action == "home":
            context.user_data.pop("rbpro_pending", None)
            await query.answer("🔄 Updated")
            await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action == "toggle_uploads":
            new_st = not is_uploads_enabled()
            set_uploads_enabled(new_st)
            await query.answer(f"♻️ Rebrand Uploads {'ON ✅' if new_st else 'OFF 🔒'}")
            await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action in ("toggle_suffix", "toggle_suffix_view"):
            cfg = load_pro_config()
            cfg["suffix_enabled"] = not bool(cfg.get("suffix_enabled", True))
            save_pro_config(cfg)
            await query.answer(f"🏷 Filename Suffix {'ON ✅' if cfg['suffix_enabled'] else 'OFF 🔴'}")
            if action == "toggle_suffix_view":
                txt, kb = _render_suffix_view()
                await _safe_edit(query, txt, kb)
            else:
                await _safe_edit(query, render_dashboard_html(), _dashboard_kb())
            raise ApplicationHandlerStop

        if action == "toggle_smart_clean":
            cfg = load_pro_config()
            cfg["smart_clean_enabled"] = not bool(cfg.get("smart_clean_enabled", True))
            save_pro_config(cfg)
            await query.answer(f"🧹 Smart Clean {'ON ✅' if cfg['smart_clean_enabled'] else 'OFF 🔴'}")
            txt, kb = _render_suffix_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "suffix":
            context.user_data.pop("rbpro_pending", None)
            await query.answer()
            txt, kb = _render_suffix_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "sfx_preset" and len(parts) >= 3:
            idx = int(parts[2])
            if 0 <= idx < len(SUFFIX_PRESETS):
                val = SUFFIX_PRESETS[idx][1]
                set_filename_suffix(val)
                await query.answer(f"Suffix set: {val} ✅")
            txt, kb = _render_suffix_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "sfx_custom":
            context.user_data["rbpro_pending"] = {
                "mode": "set_suffix",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "✏️ <b>SET CUSTOM FILENAME SUFFIX</b>\n\n"
                "File name ke last me jo naam/tag lagana hai woh DM me bhejo.\n"
                "Examples:\n"
                "• <code>『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』</code>\n"
                "• <code>𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴</code>\n"
                "• <code>[Scholars Kingdom]</code>\n"
                "<i>Suffix band karne ke liye <code>off</code> bhejo.</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="rbpro:suffix")]]),
            )
            raise ApplicationHandlerStop

        if action == "test_rename":
            context.user_data["rbpro_pending"] = {
                "mode": "test_rename",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "🧪 <b>TEST SMART FILENAME RENAME</b>\n\n"
                "Koi bhi sample filename bhejo (e.g. <code>Allen_Module_@OtherBot_Ch1.pdf</code>) — live result dikh jayega:",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="rbpro:home")]]),
            )
            raise ApplicationHandlerStop

        if action == "brand":
            context.user_data.pop("rbpro_pending", None)
            await query.answer()
            txt, kb = _render_brand_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "brand_edit":
            context.user_data["rbpro_pending"] = {
                "mode": "set_brand",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "✨ <b>SET REBRAND BRAND IDENTITY</b>\n\n"
                "DM me apna Brand Name/Handle aur Link bhejo:\n"
                "Example: <code>𝚂𝙲𝙷𝙾𝙻𝙰𝚁'𝚂 𝙺𝙸𝙽𝙶𝙳𝙾𝙼 https://t.me/+gzXGiAmYd0A0NzVl</code>\n"
                "<i>(Multi-word names &amp; invite links fully supported)</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="rbpro:brand")]]),
            )
            raise ApplicationHandlerStop

        if action == "targets":
            context.user_data.pop("rbpro_pending", None)
            await query.answer()
            txt, kb = _render_targets_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "tgt_add":
            context.user_data["rbpro_pending"] = {
                "mode": "add_target",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "➕ <b>ADD TARGET TOPIC</b>\n\n"
                "Us topic ke kisi message ka link + optional label DM me bhejo:\n"
                "• <code>https://t.me/c/4424008724/179219 Physics Notes</code>\n"
                "• Ya <code>-1004424008724 179219 Physics Notes</code>\n"
                "<i>(Ya direct group ke us topic me <code>/rebrandtarget</code> chala sakte ho.)</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="rbpro:targets")]]),
            )
            raise ApplicationHandlerStop

        if action == "tgt_del" and len(parts) >= 4:
            cid, tid = int(parts[2]), int(parts[3])
            ok, msg = _db_remove_target(cid, tid)
            await query.answer(msg if ok else f"⚠️ {msg}")
            txt, kb = _render_targets_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "sources":
            context.user_data.pop("rbpro_pending", None)
            await query.answer()
            txt, kb = _render_sources_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "src_del" and len(parts) >= 4:
            cid, tid = int(parts[2]), int(parts[3])
            ok, msg = _db_remove_source(cid, tid)
            await query.answer(msg if ok else f"⚠️ {msg}")
            txt, kb = _render_sources_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        # --- FORUM TOPIC MANAGER INSIDE /REBRAND ---
        if action == "ft_groups":
            context.user_data.pop("rbpro_pending", None)
            await query.answer("🔄 Loading groups...")
            txt, kb = await _render_forum_groups_view(context)
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "ft_grp" and len(parts) >= 4:
            context.user_data.pop("rbpro_pending", None)
            cid, pg = int(parts[2]), int(parts[3])
            await query.answer("🔄 Loading topics...")
            txt, kb = await _render_forum_topics_list_view(context, cid, page=pg, force=False)
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "ft_reload" and len(parts) >= 3:
            context.user_data.pop("rbpro_pending", None)
            cid = int(parts[2])
            await query.answer("🔄 Fetching live topics...")
            txt, kb = await _render_forum_topics_list_view(context, cid, page=0, force=True)
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "ft_sync" and len(parts) >= 3:
            cid = int(parts[2])
            await query.answer("🔄 Syncing live topic names...")
            topics, _ = await fetch_forum_topics_live(context, cid, force=True)
            synced_n = 0
            for tp in topics:
                if _db_update_target_name_if_exists(cid, tp["topic_id"], tp["name"]):
                    synced_n += 1
                _update_sendfile_topic_cache(cid, tp["topic_id"], tp["name"])
            txt, kb = await _render_forum_topics_list_view(context, cid, page=0, force=False)
            banner = f"✅ <b>Synced {synced_n} Rebrand target label(s)</b> with live Telegram topic names!\n\n"
            await _safe_edit(query, banner + txt, kb)
            raise ApplicationHandlerStop

        if action == "ft_ren" and len(parts) >= 4:
            cid, tid = int(parts[2]), int(parts[3])
            topics, _ = await fetch_forum_topics_live(context, cid, force=False)
            cur = next((tp["name"] for tp in topics if tp["topic_id"] == tid), f"Topic #{tid}")
            context.user_data["rbpro_pending"] = {
                "mode": "ft_rename",
                "chat_id": cid,
                "topic_id": tid,
                "old_name": cur,
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                f"✏️ <b>RENAME FORUM TOPIC #{tid}</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📌 <b>Current Name:</b> <code>{html.escape(cur)}</code>\n"
                f"🆔 <b>Group:</b> <code>{cid}</code> • <b>Topic ID:</b> <code>{tid}</code>\n\n"
                "Ab is topic ka <b>naya naam</b> DM me bhejo (1–128 characters).\n"
                "<i>(Direct Telegram group me change hoga + Rebrand target label bhi sync ho jayega!)</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"rbpro:ft_grp:{cid}:0")]]),
            )
            raise ApplicationHandlerStop

        if action == "ft_search" and len(parts) >= 3:
            cid = int(parts[2])
            context.user_data["rbpro_pending"] = {
                "mode": "ft_search",
                "chat_id": cid,
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "🔍 <b>SEARCH FORUM TOPIC</b>\n\n"
                "Topic ka naam (ya Topic ID number) DM me bhejo:",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"rbpro:ft_grp:{cid}:0")]]),
            )
            raise ApplicationHandlerStop

        if action == "ft_byid" and len(parts) >= 3:
            cid = int(parts[2])
            context.user_data["rbpro_pending"] = {
                "mode": "ft_byid",
                "chat_id": cid,
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "✏️ <b>RENAME BY TOPIC ID</b>\n\n"
                "DM me bhejo: <code>TOPIC_ID New Topic Name</code>\n"
                "Example: <code>179219 Physics Notes ⚡</code>\n"
                "<i>(General topic ke liye Topic ID <code>1</code> use karo)</i>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"rbpro:ft_grp:{cid}:0")]]),
            )
            raise ApplicationHandlerStop

        if action == "ft_link":
            context.user_data["rbpro_pending"] = {
                "mode": "ft_link",
                "msg_id": query.message.message_id,
                "expires": time.time() + _PENDING_TTL,
            }
            await query.answer()
            await _safe_edit(
                query,
                "🔗 <b>OPEN GROUP / RENAME BY LINK</b>\n\n"
                "Kisi bhi Forum Group ya Topic ka link / ID DM me bhejo:\n"
                "• <b>Poora group open karne ke liye:</b> <code>-1004424008724</code> ya <code>https://t.me/c/4424008724/1</code>\n"
                "• <b>Seedha kisi topic ko rename karne ke liye:</b>\n"
                "  <code>https://t.me/c/4424008724/179219 New Topic Name</code>",
                InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="rbpro:ft_groups")]]),
            )
            raise ApplicationHandlerStop

        if action == "health":
            context.user_data.pop("rbpro_pending", None)
            await query.answer("🩺 Checked")
            txt, kb = _render_health_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

        if action == "clear_errors":
            clear_rebrand_errors()
            await query.answer("🧹 Error log cleared ✅")
            txt, kb = _render_health_view()
            await _safe_edit(query, txt, kb)
            raise ApplicationHandlerStop

    except ApplicationHandlerStop:
        raise
    except Exception as exc:
        logger.exception("Rebrand Pro callback error for data=%r", query.data)
        record_rebrand_error("panel_cb", f"{type(exc).__name__}: {exc}")
        try:
            await query.answer(f"⚠️ Error: {type(exc).__name__}: {str(exc)[:110]}", show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop


async def rebrand_pro_pending_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_owner_private(update):
        return
    pending = context.user_data.get("rbpro_pending")
    if not isinstance(pending, dict):
        return
    if time.time() > float(pending.get("expires", 0) or 0):
        context.user_data.pop("rbpro_pending", None)
        return

    raw = str((update.effective_message.text or "")).strip()
    if not raw or raw.startswith("/"):
        return

    context.user_data.pop("rbpro_pending", None)
    mode = pending.get("mode")
    panel_msg_id = pending.get("msg_id")

    banner = ""
    render_txt = ""
    render_kb = _dashboard_kb()

    if mode == "set_suffix":
        if raw.lower() in ("off", "none", "clear", "remove", "0"):
            cfg = load_pro_config()
            cfg["suffix_enabled"] = False
            save_pro_config(cfg)
            banner = "✅ Filename suffix OFF kar diya gaya."
        else:
            saved = set_filename_suffix(raw)
            banner = f"✅ Filename suffix updated to: <code>{html.escape(saved)}</code>"
        render_txt, render_kb = _render_suffix_view()

    elif mode == "test_rename":
        res = smart_clean_filename(raw)
        banner = (
            "🧪 <b>RENAME TEST RESULT</b>\n"
            f"Before: <code>{html.escape(raw)}</code>\n"
            f"After:  <code>{html.escape(res)}</code>"
        )
        render_txt = render_dashboard_html()
        render_kb = _dashboard_kb()

    elif mode == "set_brand":
        url_m = re.search(r"(?:https?://\S+|(?:t\.me|telegram\.me|telegram\.dog)/\S+)", raw, re.IGNORECASE)
        existing_brand = _db_get_brand()
        if url_m:
            link = url_m.group(0).strip()
            handle_part = (raw[: url_m.start()] + " " + raw[url_m.end() :]).strip()
            handle = re.sub(r"\s+", " ", handle_part).strip(" |-–—:")
            if not handle:
                handle = str(existing_brand.get("brand_handle") or "").strip()
        else:
            handle = re.sub(r"\s+", " ", raw).strip(" |-–—:")
            link = str(existing_brand.get("brand_link") or "").strip()
            if not link and handle.startswith("@") and " " not in handle:
                link = f"https://t.me/{handle.lstrip('@')}"
        if not handle:
            ok, msg = False, "Brand name/handle missing hai. Format: Name https://t.me/..."
        elif not link:
            ok, msg = False, "Link missing hai. Saath me apna https://t.me/... link bhi please enter."
        else:
            ok, msg = _db_set_brand(handle, link)
        banner = f"{'✅' if ok else '❌'} {html.escape(msg)}"
        render_txt, render_kb = _render_brand_view()

    elif mode == "add_target":
        cid, tid, label = _parse_target_input(raw)
        if cid is None:
            banner = "⚠️ Valid <code>t.me/c/...</code> topic link ya <code>-100... topic_id Label</code> please enter."
        else:
            if not label:
                try:
                    cobj = await context.bot.get_chat(cid)
                    ctitle = getattr(cobj, "title", None) or f"Chat {cid}"
                    label = f"{ctitle} #{tid}" if tid else ctitle
                except Exception:
                    label = f"Topic #{tid}" if tid else f"Chat {cid}"
            ok, msg = _db_add_target(cid, tid, label)
            banner = f"{'✅' if ok else '❌'} {html.escape(msg)}"
        render_txt, render_kb = _render_targets_view()

    elif mode == "ft_rename":
        cid = int(pending["chat_id"])
        tid = int(pending["topic_id"])
        ok, msg = await rename_forum_topic_live(context, cid, tid, raw)
        banner = f"{'✅' if ok else '❌'} <b>{html.escape(msg)}</b>"
        render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=True)

    elif mode == "ft_search":
        cid = int(pending["chat_id"])
        render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=False, query_filter=raw)

    elif mode == "ft_byid":
        cid = int(pending["chat_id"])
        parts = raw.split(None, 1)
        if len(parts) < 2 or not parts[0].lstrip("#").isdigit():
            banner = "⚠️ Format galat hai. Aise bhejo: <code>179219 New Topic Name</code>"
            render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=False)
        else:
            tid = int(parts[0].lstrip("#"))
            ok, msg = await rename_forum_topic_live(context, cid, tid, parts[1].strip())
            banner = f"{'✅' if ok else '❌'} <b>{html.escape(msg)}</b>"
            render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=True)

    elif mode == "ft_link":
        cid, tid, new_name = _parse_target_input(raw)
        if cid is None:
            banner = "⚠️ Valid <code>https://t.me/c/...</code> link ya <code>-100...</code> Group ID please enter."
            render_txt, render_kb = await _render_forum_groups_view(context)
        elif tid and new_name:
            ok, msg = await rename_forum_topic_live(context, cid, tid, new_name)
            banner = f"{'✅' if ok else '❌'} <b>{html.escape(msg)}</b>"
            render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=True)
        else:
            render_txt, render_kb = await _render_forum_topics_list_view(context, cid, page=0, force=True)

    else:
        render_txt = render_dashboard_html()

    full_text = (f"{banner}\n\n{render_txt}" if banner else render_txt)[:4050]
    if panel_msg_id:
        try:
            await context.bot.edit_message_text(
                chat_id=update.effective_chat.id,
                message_id=panel_msg_id,
                text=full_text,
                parse_mode="HTML",
                reply_markup=render_kb,
            )
            try:
                await update.effective_message.delete()
            except Exception:
                pass
            raise ApplicationHandlerStop
        except ApplicationHandlerStop:
            raise
        except Exception:
            pass

    await update.effective_message.reply_text(full_text, parse_mode="HTML", reply_markup=render_kb)
    raise ApplicationHandlerStop


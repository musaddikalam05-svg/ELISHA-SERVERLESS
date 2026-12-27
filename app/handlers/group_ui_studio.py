"""ELISHA Group UI Studio V6.

Only messages actually observed being sent to Telegram groups/supergroups are
shown in the owner-only /UI dashboard. DM messages and old V1-V5 catalog rows
are deliberately excluded. Existing handler logic is not rewritten.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
import contextvars
import html
import json
import logging
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from telegram import (
    Bot, Chat, InlineKeyboardButton, InlineKeyboardMarkup, Message,
    MessageEntity, Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ApplicationHandlerStop, CallbackQueryHandler, CommandHandler,
    ContextTypes, MessageHandler, filters,
)

try:
    from app.handlers.api_keys import OWNER_ID
except Exception:
    OWNER_ID = 8949872235

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "elisha_group_ui_v6.sqlite3"
CATALOG_PATH = ROOT / "app" / "group_ui_catalog_v7.json"

# Notification-only dashboard. These exact call-sites send group-facing
# announcements/alerts; command prompts, setup replies and private messages
# are deliberately excluded.
# Full group-message editor. Every source-catalog call-site is available in
# the owner DM; runtime interception still fails closed for private chats.
CATEGORY_LABELS = {
    "quiz": "🔔 Quiz Messages",
    "moderation": "🛡️ Moderation Messages",
    "welcome": "👋 Welcome & Member Events",
    "leaderboard": "🏆 Leaderboard Messages",
    "study": "📚 Study & Announcement Messages",
    "ai": "🤖 AI & Doubt Solver Messages",
    "admin": "⚙️ Admin & Access Messages",
    "commands": "⌨️ Group Command Responses",
    "other": "📨 Other Group Messages",
}
CATEGORY_ORDER = ("quiz", "moderation", "welcome", "leaderboard", "study", "ai", "admin", "commands", "other")
CATEGORIES: tuple[tuple[str, str], ...] = tuple((slug, CATEGORY_LABELS[slug]) for slug in CATEGORY_ORDER)
# Source-defined message for the builder-based scheduled quiz alert. The live
# Telegram result is captured at runtime and becomes the exact current default.
SOURCE_DEFAULT_TEMPLATES = {
    "group_b53a58c42930eb44": (
        "🔔 𝗤𝗨𝗜𝗭 𝗔𝗟𝗘𝗥𝗧 🔔\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🏆 𝗚𝗥𝗢𝗨𝗣: {{group_title}}\n"
        "⚜️ Crafted with dedication, shared for a greater purpose.\n"
        "— 𓆩𝓜𝓾𝓼𝓪𝓭𝗱𝗶𝗸𓆪\n"
        "📖 𝗤𝗨𝗜𝗭: {{title}}\n"
        "{{subject_chapter_text}}\n"
        "📝 𝗤𝗨𝗘𝗦𝗧𝗜𝗢𝗡𝗦: {{total_questions}}\n"
        "⏱️ 𝗧𝗜𝗠𝗘: {{seconds_per_question}} SEC / QUESTION\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>🌸 ⏰ 𝗦𝗖𝗛𝗘𝗗𝗨𝗟𝗘𝗗: {{scheduled_text}} IST</blockquote>\n"
        "<blockquote>💗 🔥 𝗚𝗘𝗧 𝗥𝗘𝗔𝗗𝗬! QUIZ STARTS AUTOMATICALLY 🚀</blockquote>"
    ),
    "group_e03c37aa3c3c5684": (
        "🟡 <b>Content Review Required</b>\n\n"
        "👤 <b>User:</b> {{profile_name}}\n\n"
        "📍 <b>Group:</b> {{group_name}}\n\n"
        "💬 <b>Reason:</b>\n{{safe_review}}\n\n"
        "🔇 <b>Temporary Mute:</b> 30 minutes"
    ),
}
SOURCE_DEFAULT_TEMPLATES["group_autoquiz_alert_v1"] = SOURCE_DEFAULT_TEMPLATES["group_b53a58c42930eb44"]
PAGE_SIZE = 20


# Private /start welcome editor (kept separate from the group-message catalogue).
START_UI_PATH = ROOT / "data" / "elisha_start_ui.json"

def load_start_ui_config() -> dict[str, Any]:
    try:
        data = json.loads(START_UI_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}

def _save_start_ui_config(data: dict[str, Any]) -> None:
    START_UI_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = START_UI_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(START_UI_PATH)

GROUP_TYPES = {"group", "supergroup"}

_CATALOG: dict[str, dict[str, Any]] = {}
_SITE_TO_KEY: dict[str, str] = {}
_ORIGINAL_BOT_METHODS: dict[str, Any] = {}
_WRAPPERS_INSTALLED = False
_MESSAGE_CONTEXT_INSTALLED = False
_ACTIVE_KEY = contextvars.ContextVar("elisha_group_ui_active_key", default=None)
_ACTIVE_CHAT_TYPE = contextvars.ContextVar("elisha_group_ui_chat_type", default=None)
_ACTIVE_CHAT_ID = contextvars.ContextVar("elisha_group_ui_chat_id", default=None)
_ACTIVE_CHAT_TITLE = contextvars.ContextVar("elisha_group_ui_chat_title", default=None)
_SKIP_RUNTIME_OVERRIDE = contextvars.ContextVar("elisha_group_ui_skip_override", default=False)
_CHAT_TYPE_CACHE: dict[str, tuple[float, str, str | None]] = {}
_CHAT_CACHE_LOCK = threading.Lock()
_ITEM_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
_ITEM_CACHE_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_catalog() -> None:
    """Load every source-catalog message, grouped and ordered by category."""
    global _CATALOG, _SITE_TO_KEY
    try:
        rows = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        rows = []
    except Exception:
        logger.exception("Could not load group UI source catalog")
        rows = []
    catalog: dict[str, dict[str, Any]] = {}
    sites: dict[str, str] = {}
    valid = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("key") or not row.get("group_candidate", True):
            continue
        category = str(row.get("category") or "other").lower()
        if category not in CATEGORY_LABELS:
            category = "other"
        item = dict(row)
        item["category"] = category
        if item["key"] in SOURCE_DEFAULT_TEMPLATES:
            item["default_template"] = SOURCE_DEFAULT_TEMPLATES[item["key"]]
            item["template_kind"] = "dynamic"
            item["placeholder_help"] = {
                "group_title": "Current Telegram group title",
                "title": "Quiz title",
                "subject_chapter_text": "Generated subject and chapter section",
                "total_questions": "Number of quiz questions",
                "seconds_per_question": "Seconds allowed per question",
                "scheduled_text": "Scheduled start time",
                "profile_name": "Linked member name",
                "group_name": "Telegram group title",
                "safe_review": "HTML-escaped moderation reason",
            }
        valid.append(item)
    valid.sort(key=lambda x: (CATEGORY_ORDER.index(x["category"]), str(x.get("file") or ""), int(x.get("line") or 0), x["key"]))
    for item in valid:
        key = item["key"]
        catalog[key] = item
        start_line = int(item.get("line") or 1)
        end_line = int(item.get("end_line") or start_line)
        for line in range(start_line, max(start_line, end_line) + 1):
            sites[f"{item.get('file')}:{line}"] = key
    _CATALOG, _SITE_TO_KEY = catalog, sites


def _db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db_sync() -> None:
    with _db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS group_ui_items (
                item_key TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                source_file TEXT NOT NULL,
                source_line INTEGER NOT NULL,
                api_method TEXT NOT NULL,
                template_html TEXT,
                template_kind TEXT,
                placeholder_help_json TEXT,
                default_text_html TEXT,
                default_parse_mode TEXT,
                default_entities_json TEXT,
                default_buttons_json TEXT,
                default_media_type TEXT,
                default_media_file_id TEXT,
                custom_text_html TEXT,
                custom_buttons_json TEXT,
                buttons_set INTEGER NOT NULL DEFAULT 0,
                custom_media_type TEXT,
                custom_media_file_id TEXT,
                custom_caption_html TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                sequence_no INTEGER NOT NULL,
                observed_count INTEGER NOT NULL DEFAULT 1,
                group_chat_id INTEGER,
                group_chat_title TEXT,
                group_chat_type TEXT NOT NULL,
                poll_options_json TEXT
            )
        """)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(group_ui_items)")}
        if "poll_options_json" not in columns:
            conn.execute("ALTER TABLE group_ui_items ADD COLUMN poll_options_json TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_group_ui_category_seq ON group_ui_items(category, sequence_no)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_group_ui_seen ON group_ui_items(last_seen)")


def _seed_source_catalog_sync() -> None:
    """Pre-populate the dashboard from current group-scoped source handlers.

    The source catalogue is filtered by the installer. These rows are source
    defaults, not claims that Telegram history was fetched. Runtime observation
    enriches the same rows with the exact sent entities, buttons and media IDs.
    """
    now = _now()
    with _db() as conn:
        for key, catalog in _CATALOG.items():
            if not catalog.get("group_candidate"):
                continue
            row = conn.execute(
                "SELECT item_key FROM group_ui_items WHERE item_key=?", (key,)
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE group_ui_items SET category=?, title=?, source_file=?, source_line=?, api_method=? WHERE item_key=?",
                    (catalog.get("category", "other"), catalog.get("title", key),
                     catalog.get("file", ""), int(catalog.get("line") or 0),
                     catalog.get("method", ""), key),
                )
                source_default = catalog.get("default_template")
                if isinstance(source_default, str) and source_default:
                    visible_default = None if source_default.strip() == "{{original}}" else source_default
                    parse_mode = "HTML" if visible_default and ("<b>" in visible_default or "<blockquote>" in visible_default or "<tg-emoji" in visible_default) else None
                    conn.execute(
                        "UPDATE group_ui_items SET template_html=?, template_kind=?, placeholder_help_json=?, "
                        "default_text_html=CASE WHEN default_text_html='{{original}}' THEN NULL ELSE default_text_html END "
                        "WHERE item_key=?",
                        (source_default, catalog.get("template_kind", "dynamic"),
                         json.dumps(catalog.get("placeholder_help") or {}, ensure_ascii=False), key),
                    )
                    conn.execute(
                        "UPDATE group_ui_items SET default_text_html=?, default_parse_mode=? "
                        "WHERE item_key=? AND custom_text_html IS NULL AND custom_caption_html IS NULL "
                        "AND (default_text_html IS NULL OR default_text_html='')",
                        (visible_default, parse_mode, key),
                    )
                conn.execute(
                    "UPDATE group_ui_items SET category=?, title=?, sequence_no=? WHERE item_key=?",
                    (catalog.get("category", "other"), catalog.get("title", key),
                     int(catalog.get("line") or 0), key),
                )
                continue
            category = catalog.get("category", "other")
            seq = int(conn.execute(
                "SELECT COALESCE(MAX(sequence_no),0)+1 FROM group_ui_items WHERE category=?", (category,)
            ).fetchone()[0])
            template = catalog.get("default_template")
            if not isinstance(template, str):
                template = "{{original}}"
            conn.execute("""
                INSERT INTO group_ui_items (
                    item_key,category,title,source_file,source_line,api_method,template_html,
                    template_kind,placeholder_help_json,default_text_html,default_parse_mode,
                    default_buttons_json,first_seen,last_seen,sequence_no,observed_count,
                    group_chat_type
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                key, category, catalog.get("title") or key, catalog.get("file", ""),
                int(catalog.get("line") or 0), catalog.get("method", ""), template,
                catalog.get("template_kind", "dynamic"),
                json.dumps(catalog.get("placeholder_help") or {}, ensure_ascii=False),
                None if template.strip() == "{{original}}" else template,
                "HTML" if template != "{{original}}" else None, None, now, now, seq, 0, "source-candidate",
            ))
        # Stable sequence numbers: category order, then source file and line.
        for category in CATEGORY_ORDER:
            ordered = sorted(
                (item for item in _CATALOG.values() if item.get("category") == category),
                key=lambda item: (str(item.get("file") or ""), int(item.get("line") or 0), item["key"]),
            )
            for sequence, item in enumerate(ordered, 1):
                conn.execute(
                    "UPDATE group_ui_items SET category=?, title=?, sequence_no=? WHERE item_key=?",
                    (category, item.get("title") or item["key"], sequence, item["key"]),
                )


# ELISHA_GROUP_UI_TURBO_V95: O(1) filename->rel cache eliminates 20+ Path.resolve() syscalls per Telegram send!
_FILENAME_REL_CACHE_V95: dict[str, str | None] = {}
_CAPTURE_THROTTLE_V95: dict[str, float] = {}


def _callsite_key() -> str | None:
    if not _SITE_TO_KEY:
        return None
    frame = sys._getframe(1)
    depth = 0
    while frame and depth < 24:
        depth += 1
        filename = frame.f_code.co_filename
        rel = _FILENAME_REL_CACHE_V95.get(filename, '')
        if rel == '':
            try:
                rel = str(Path(filename).resolve().relative_to(ROOT))
            except Exception:
                rel = None
            if len(_FILENAME_REL_CACHE_V95) > 600:
                _FILENAME_REL_CACHE_V95.clear()
            _FILENAME_REL_CACHE_V95[filename] = rel
        if not rel or rel == "app/handlers/group_ui_studio.py":
            frame = frame.f_back
            continue
        key = _SITE_TO_KEY.get(f"{rel}:{frame.f_lineno}")
        if key:
            return key
        frame = frame.f_back
    return None


def _chat_id_for_method(method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    if kwargs.get("chat_id") is not None:
        return kwargs.get("chat_id")
    # PTB Bot method signatures: send_* uses chat_id at arg 0; edit_* uses
    # text/caption at arg 0 and chat_id at arg 1.
    if method.startswith("edit_"):
        return args[1] if len(args) > 1 else None
    return args[0] if args else None


async def _resolve_group_context(bot: Bot, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]):
    chat_type = _ACTIVE_CHAT_TYPE.get()
    chat_id = _ACTIVE_CHAT_ID.get()
    chat_title = _ACTIVE_CHAT_TITLE.get()
    if chat_type:
        return chat_type in GROUP_TYPES, chat_id, chat_type, chat_title
    raw_id = _chat_id_for_method(method, args, kwargs)
    if raw_id is None:
        return False, None, None, None
    key = str(raw_id)
    now = time.monotonic()
    with _CHAT_CACHE_LOCK:
        cached = _CHAT_TYPE_CACHE.get(key)
        if cached and cached[0] > now:
            return cached[1] in GROUP_TYPES, raw_id, cached[1], cached[2]
    try:
        chat = await bot.get_chat(raw_id)
        ctype = str(getattr(chat, "type", ""))
        title = getattr(chat, "title", None)
        with _CHAT_CACHE_LOCK:
            _CHAT_TYPE_CACHE[key] = (now + 600, ctype, title)
        return ctype in GROUP_TYPES, raw_id, ctype, title
    except Exception:
        # Fail closed: never accidentally expose or customize a DM/channel item.
        logger.debug("Group UI could not resolve chat type for %s", key, exc_info=True)
        return False, raw_id, None, None


def _markup_json(markup: Any) -> str | None:
    keyboard = getattr(markup, "inline_keyboard", None) if markup else None
    if not keyboard:
        return "[]"
    rows = []
    allowed = (
        "text", "url", "callback_data", "icon_custom_emoji_id", "style", "web_app",
        "login_url", "switch_inline_query", "switch_inline_query_current_chat",
        "switch_inline_query_chosen_chat", "callback_game", "pay", "copy_text",
    )
    for row in keyboard:
        saved = []
        for button in row:
            try:
                raw = button.to_dict()
            except Exception:
                raw = {"text": getattr(button, "text", "")}
            item = {name: raw[name] for name in allowed if name in raw and raw[name] is not None}
            if item.get("text"):
                saved.append(item)
        if saved:
            rows.append(saved)
    return json.dumps(rows, ensure_ascii=False) if rows else "[]"


def _utf16_index(text: str, offset: int) -> int:
    units = 0
    for i, ch in enumerate(text):
        if units >= offset:
            return i
        units += 2 if ord(ch) > 0xFFFF else 1
    return len(text)


def _message_html(message: Any, field: str = "text") -> tuple[str | None, str | None]:
    if message is None:
        return None, None
    raw = getattr(message, field, None)
    if not isinstance(raw, str):
        return None, None
    html_attr = "text_html" if field == "text" else "caption_html"
    try:
        rich = getattr(message, html_attr)
    except Exception:
        rich = None
    entities = getattr(message, "entities" if field == "text" else "caption_entities", None) or []
    custom = [e for e in entities if getattr(getattr(e, "type", None), "value", getattr(e, "type", None)) == "custom_emoji" and getattr(e, "custom_emoji_id", None)]
    if custom and (not rich or not all(f'emoji-id="{e.custom_emoji_id}"' in rich for e in custom)):
        rich = html.escape(raw)
        ranges = []
        for entity in custom:
            start = _utf16_index(raw, int(entity.offset))
            end = _utf16_index(raw, int(entity.offset + entity.length))
            if end > start:
                ranges.append((start, end, str(entity.custom_emoji_id)))
        for start, end, emoji_id in sorted(ranges, reverse=True):
            tag = f'<tg-emoji emoji-id="{html.escape(emoji_id, quote=True)}">{html.escape(raw[start:end])}</tg-emoji>'
            rich = rich[:start] + tag + rich[end:]
    if not rich:
        rich = raw
    entity_json = None
    if entities:
        packed = []
        for entity in entities:
            try:
                packed.append(entity.to_dict() if hasattr(entity, "to_dict") else dict(entity))
            except Exception:
                pass
        entity_json = json.dumps(packed, ensure_ascii=False) if packed else None
    return rich, entity_json


def _text_from_call(method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str | None:
    field = "question" if method == "send_poll" else "caption" if method in {
        "send_photo", "send_video", "send_animation", "send_document", "send_audio", "send_voice",
        "edit_message_caption",
    } else "text"
    if kwargs.get(field) is not None:
        return kwargs.get(field) if isinstance(kwargs.get(field), str) else None
    pos = 1 if method == "send_message" else 0
    if method in {"send_photo", "send_video", "send_animation", "send_document", "send_audio", "send_voice"}:
        pos = 2
    if method == "edit_message_caption":
        pos = 0
    if method == "send_poll":
        pos = 1
    if len(args) > pos and isinstance(args[pos], str):
        return args[pos]
    return None


def _media_field(method: str) -> tuple[str | None, int | None]:
    mapping = {
        "send_photo": ("photo", 1), "send_video": ("video", 1),
        "send_animation": ("animation", 1), "send_document": ("document", 1),
        "send_audio": ("audio", 1), "send_voice": ("voice", 1),
        "send_sticker": ("sticker", 1),
    }
    return mapping.get(method, (None, None))


def _media_result(method: str, result: Any) -> tuple[str | None, str | None]:
    attr = {
        "send_photo": "photo", "send_video": "video", "send_animation": "animation",
        "send_document": "document", "send_audio": "audio", "send_voice": "voice",
        "send_sticker": "sticker",
    }.get(method)
    if result is None:
        return None, None
    if not attr:
        for candidate in ("photo", "video", "animation", "document", "audio", "voice", "sticker"):
            value = getattr(result, candidate, None)
            if isinstance(value, (tuple, list)):
                value = value[-1] if value else None
            file_id = getattr(value, "file_id", None)
            if isinstance(file_id, str):
                return candidate, file_id
        return None, None
    value = getattr(result, attr, None)
    if isinstance(value, (tuple, list)):
        value = value[-1] if value else None
    file_id = getattr(value, "file_id", None)
    return (attr, file_id) if isinstance(file_id, str) else (None, None)


def _capture_group_item_sync(
    key: str, catalog: dict[str, Any], chat_id: Any, chat_type: str,
    chat_title: str | None, text_html: str | None, parse_mode: Any,
    entities_json: str | None, buttons_json: str | None,
    media_type: str | None, media_file_id: str | None,
    poll_options_json: str | None = None,
) -> None:
    _mono95 = time.monotonic()
    if (_mono95 - _CAPTURE_THROTTLE_V95.get(key, 0.0)) < 300.0:
        return
    _CAPTURE_THROTTLE_V95[key] = _mono95
    now = _now()
    pm = getattr(parse_mode, "value", parse_mode)
    with _db() as conn:
        row = conn.execute("SELECT * FROM group_ui_items WHERE item_key=?", (key,)).fetchone()
        if row is None:
            category = catalog.get("category", "other")
            seq = int(conn.execute(
                "SELECT COALESCE(MAX(sequence_no),0)+1 FROM group_ui_items WHERE category=?", (category,)
            ).fetchone()[0])
            conn.execute("""
                INSERT INTO group_ui_items (
                    item_key,category,title,source_file,source_line,api_method,template_html,template_kind,
                    placeholder_help_json,default_text_html,default_parse_mode,default_entities_json,
                    default_buttons_json,default_media_type,default_media_file_id,first_seen,last_seen,
                    sequence_no,observed_count,group_chat_id,group_chat_title,group_chat_type,poll_options_json
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                key, category, catalog.get("title", key),
                catalog.get("file", ""), int(catalog.get("line") or 0), catalog.get("method", ""),
                catalog.get("default_template"), catalog.get("template_kind"),
                json.dumps(catalog.get("placeholder_help") or {}, ensure_ascii=False),
                text_html, str(pm) if pm else None, entities_json, buttons_json,
                media_type, media_file_id, now, now, seq, 1, int(chat_id) if str(chat_id).lstrip("-").isdigit() else None,
                chat_title, chat_type, poll_options_json,
            ))
        else:
            updates: dict[str, Any] = {
                "last_seen": now,
                "observed_count": int(row["observed_count"] or 0) + 1,
                "group_chat_id": int(chat_id) if str(chat_id).lstrip("-").isdigit() else row["group_chat_id"],
                "group_chat_title": chat_title or row["group_chat_title"],
                "group_chat_type": chat_type,
            }
            # Keep the actual current bot default fresh until the owner overrides it.
            if not row["custom_text_html"] and not row["custom_caption_html"] and text_html is not None:
                updates["default_text_html"] = text_html
                updates["default_parse_mode"] = str(pm) if pm else None
                updates["default_entities_json"] = entities_json
            if not row["buttons_set"] and buttons_json is not None:
                updates["default_buttons_json"] = buttons_json
            if not row["custom_media_file_id"] and media_file_id:
                updates["default_media_type"] = media_type
                updates["default_media_file_id"] = media_file_id
            if poll_options_json is not None:
                updates["poll_options_json"] = poll_options_json
            assignments = ",".join(f"{name}=?" for name in updates)
            conn.execute(f"UPDATE group_ui_items SET {assignments} WHERE item_key=?", (*updates.values(), key))
    with _ITEM_CACHE_LOCK:
        _ITEM_CACHE.pop(key, None)


def _get_item_sync(key: str) -> dict[str, Any] | None:
    with _db() as conn:
        row = conn.execute("SELECT * FROM group_ui_items WHERE item_key=?", (key,)).fetchone()
        if not row:
            return None
        item = dict(row)
    catalog = _CATALOG.get(key)
    if catalog:
        item["title"] = _display_catalog_title(catalog, item.get("title", "Group message"))
        item["category"] = catalog.get("category", item.get("category", "other"))
    return item


def _get_cached_item_sync(key: str) -> dict[str, Any] | None:
    now = time.monotonic()
    with _ITEM_CACHE_LOCK:
        cached = _ITEM_CACHE.get(key)
        if cached and cached[0] > now:
            return dict(cached[1]) if cached[1] else None
    item = _get_item_sync(key)
    with _ITEM_CACHE_LOCK:
        _ITEM_CACHE[key] = (now + 60.0, dict(item) if item else None)
    return item


def _save_sync(key: str, **fields: Any) -> None:
    allowed = {"custom_text_html", "custom_buttons_json", "buttons_set", "custom_media_type", "custom_media_file_id", "custom_caption_html", "enabled"}
    values = {k: v for k, v in fields.items() if k in allowed}
    if not values:
        return
    with _db() as conn:
        assignments = ",".join(f"{name}=?" for name in values)
        conn.execute(f"UPDATE group_ui_items SET {assignments} WHERE item_key=?", (*values.values(), key))
    with _ITEM_CACHE_LOCK:
        _ITEM_CACHE.pop(key, None)


def _reset_sync(key: str) -> None:
    _save_sync(key, custom_text_html=None, custom_buttons_json=None, buttons_set=0,
               custom_media_type=None, custom_media_file_id=None, custom_caption_html=None, enabled=1)


def _list_categories_sync() -> dict[str, int]:
    counts = {slug: 0 for slug, _ in CATEGORIES}
    if not _CATALOG:
        return counts
    keys = tuple(_CATALOG)
    placeholders = ",".join("?" for _ in keys)
    with _db() as conn:
        rows = conn.execute(
            f"SELECT item_key FROM group_ui_items WHERE item_key IN ({placeholders})",
            keys,
        ).fetchall()
    for row in rows:
        item = _CATALOG.get(row["item_key"])
        if item:
            category = item.get("category")
            if category in counts:
                counts[category] += 1
    return counts


def _list_items_sync(category: str, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    keys = tuple(key for key, item in _CATALOG.items() if item.get("category") == category)
    if not keys:
        return [], 0
    placeholders = ",".join("?" for _ in keys)
    with _db() as conn:
        total = int(conn.execute(
            f"SELECT COUNT(*) FROM group_ui_items WHERE item_key IN ({placeholders})",
            keys,
        ).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM group_ui_items WHERE item_key IN ({placeholders}) "
            "ORDER BY sequence_no ASC LIMIT ? OFFSET ?",
            (*keys, PAGE_SIZE, offset),
        ).fetchall()
    items = [dict(row) for row in rows]
    for item in items:
        catalog = _CATALOG.get(item["item_key"], {})
        item["title"] = _display_catalog_title(catalog, item["title"])
        item["category"] = catalog.get("category", category)
    return items, total


def _display_catalog_title(catalog: dict[str, Any], fallback: str = "Group message") -> str:
    """Build a short, readable, stable title for every catalogued UI item."""
    raw = str(catalog.get("title") or "").strip()
    raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    raw = re.sub(r"\s+", " ", raw).strip(" ·|—–-:;,.\t")

    source = Path(str(catalog.get("file") or "")).stem
    source = re.sub(r"[_-]+", " ", source).strip().title()
    source = source or "Group Message"

    function = str(catalog.get("function") or "").strip()
    function = re.sub(r"^(?:async\s+)?(?:handle_|process_|send_|build_|_)+", "", function)
    function = re.sub(r"_(?:command|callback|message|handler)$", "", function)
    function_label = re.sub(r"[_-]+", " ", function).strip().title()

    # Keep already structured labels (for example "BAN · Member Banned")
    # and command labels, but normalize their whitespace and length.
    if raw and (" · " in raw or re.match(r"^/[A-Za-z0-9_]+", raw)):
        return raw[:68].rstrip()

    # Sentence-like source titles are shortened and anchored to their module,
    # so every row remains identifiable even when messages begin similarly.
    if raw and re.search(r"[A-Za-z0-9]", raw):
        words = raw.split()
        if len(words) > 7 or len(raw) > 58:
            detail = " ".join(words[:6]).rstrip(".,:;!?—- ")
            return f"{source} · {detail}"[:68].rstrip()
        return f"{source} · {raw}"[:68].rstrip()

    detail = function_label or "Group Message"
    return f"{source} · {detail}"[:68].rstrip()


def _search_items_sync(query: str, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    needle = query.casefold().strip()
    terms = [part for part in re.split(r"\s+", needle) if part]
    if not terms:
        return [], 0
    with _db() as conn:
        rows = conn.execute("SELECT * FROM group_ui_items").fetchall()
    found = []
    for row in rows:
        key = row["item_key"]
        catalog = _CATALOG.get(key)
        if not catalog:
            continue
        haystack = " ".join(
            str(value or "") for value in (
                catalog.get("title"), catalog.get("file"), catalog.get("function"),
                catalog.get("method"), catalog.get("category"),
                catalog.get("default_template"), catalog.get("key"),
                row["title"], row["template_html"], row["default_text_html"],
                row["custom_text_html"], row["custom_caption_html"],
            )
        ).casefold()
        if all(term in haystack for term in terms):
            item = dict(row)
            item["title"] = _display_catalog_title(catalog, item.get("title", "Group message"))
            item["category"] = catalog.get("category", item.get("category", "other"))
            found.append(item)
    category_rank = {slug: index for index, (slug, _label) in enumerate(CATEGORIES)}
    found.sort(key=lambda item: (category_rank.get(item.get("category"), 999), int(item.get("sequence_no") or 0), item.get("title", "").casefold()))
    total = len(found)
    return found[offset:offset + PAGE_SIZE], total


def _keyboard(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(rows)


def _home_keyboard(counts: dict[str, int]) -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(CATEGORIES), 2):
        pair = CATEGORIES[i:i + 2]
        rows.append([
            InlineKeyboardButton(f"{label} · {counts.get(slug, 0)}", callback_data=f"egui:cat:{slug}:0")
            for slug, label in pair
        ])
    rows.append([InlineKeyboardButton("💌 Private DM · /start Welcome", callback_data="egui:dmhome")])
    rows.append([InlineKeyboardButton("🔎 Search all group messages", callback_data="egui:search")])
    return _keyboard(rows)


def _items_keyboard(items: list[dict[str, Any]], category: str, page: int, total: int) -> InlineKeyboardMarkup:
    rows = []
    for item in items:
        number = int(item["sequence_no"])
        status = "🟢" if item["enabled"] else "⚫"
        title = str(item["title"] or item["source_file"]).replace("\n", " ")[:42]
        rows.append([InlineKeyboardButton(f"{number:03d} · {status} {title}", callback_data=f"egui:item:{item['item_key']}:{category}")])
    nav = []
    if page > 0:
        previous_data = f"egui:searchpage:{page-1}" if category == "search" else f"egui:cat:{category}:{page-1}"
        nav.append(InlineKeyboardButton("⬅️ Previous", callback_data=previous_data))
    if (page + 1) * PAGE_SIZE < total:
        next_data = f"egui:searchpage:{page+1}" if category == "search" else f"egui:cat:{category}:{page+1}"
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=next_data))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("🔎 Search messages", callback_data="egui:search")])
    back_label = "⬅️ Search home" if category == "search" else "⬅️ Group UI sections"
    back_data = "egui:searchhome" if category == "search" else "egui:home"
    rows.append([InlineKeyboardButton(back_label, callback_data=back_data)])
    return _keyboard(rows)


def _actions(item: dict[str, Any]) -> InlineKeyboardMarkup:
    key = item["item_key"]
    rows = [
        [InlineKeyboardButton("👁 Full Preview", callback_data=f"egui:act:{key}:preview")],
        [InlineKeyboardButton("✏️ Edit Text", callback_data=f"egui:act:{key}:text"), InlineKeyboardButton("🔘 Edit Buttons", callback_data=f"egui:act:{key}:buttons")],
    ]
    # Telegram can replace the media payload on send_* call-sites. Caption-edit
    # call-sites remain text/button editable, but cannot change media type safely.
    if item.get("api_method") in {"send_message", "reply_text", "reply_html", "reply_markdown", "reply_markdown_v2", "send_photo", "reply_photo", "send_video", "reply_video", "send_animation", "reply_animation", "send_document", "reply_document", "send_audio", "reply_audio", "send_voice", "reply_voice", "send_sticker", "reply_sticker"}:
        rows.append([InlineKeyboardButton("🖼 Edit Media", callback_data=f"egui:act:{key}:media"), InlineKeyboardButton("🟢/⚫ Enable", callback_data=f"egui:act:{key}:toggle")])
    else:
        rows.append([InlineKeyboardButton("🟢/⚫ Enable", callback_data=f"egui:act:{key}:toggle")])
    rows.extend([
        [InlineKeyboardButton("♻️ Reset to Current Default", callback_data=f"egui:act:{key}:reset")],
        [InlineKeyboardButton("⬅️ Back to list", callback_data=f"egui:cat:{item['category']}:0")],
    ])
    return _keyboard(rows)


def _active_default(item: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    text = item.get("custom_text_html") or item.get("custom_caption_html") or item.get("default_text_html") or item.get("template_html")
    caption = item.get("custom_caption_html")
    media_type = item.get("custom_media_type") or item.get("default_media_type")
    media_id = item.get("custom_media_file_id") or item.get("default_media_file_id")
    buttons = item.get("custom_buttons_json") if item.get("buttons_set") else item.get("default_buttons_json")
    return text, media_type, media_id


def _safe_preview_keyboard(raw: str | None) -> InlineKeyboardMarkup | None:
    try:
        source_rows = json.loads(raw or "[]")
    except Exception:
        return None
    rows = []
    for source_row in source_rows if isinstance(source_rows, list) else []:
        row = []
        for source in source_row if isinstance(source_row, list) else []:
            if not isinstance(source, dict) or not source.get("text"):
                continue
            button = {"text": str(source["text"])[:64]}
            if str(source.get("url", "")).startswith(("https://", "http://")):
                button["url"] = source["url"]
            elif source.get("copy_text"):
                button["copy_text"] = source["copy_text"]
            else:
                button["callback_data"] = "egui:preview_noop"
            for name in ("icon_custom_emoji_id", "style"):
                if source.get(name) is not None:
                    button[name] = source[name]
            try:
                row.append(InlineKeyboardButton.de_json(button, bot=None))
            except Exception:
                row.append(InlineKeyboardButton(text=button["text"], callback_data="egui:preview_noop"))
        if row:
            rows.append(row)
    return InlineKeyboardMarkup(rows) if rows else None


def _button_lines(raw: str | None) -> str:
    try:
        rows = json.loads(raw or "[]")
    except Exception:
        return ""
    lines = []
    for row in rows:
        values = []
        for button in row:
            label = str(button.get("text", ""))
            target = button.get("url") or ("callback:" + str(button.get("callback_data", "")))
            emoji = str(button.get("icon_custom_emoji_id", ""))
            style = str(button.get("style", ""))
            values.append(" | ".join([label, target, emoji, style]).rstrip(" |"))
        lines.append(" || ".join(values))
    return "\n".join(lines)


def _parse_button_rows(text: str) -> str:
    if text.strip().lower() == "none":
        return "[]"
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        row = []
        for raw_button in line.split(" || "):
            parts = [part.strip() for part in raw_button.split(" | ")]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                raise ValueError("Use Label | https://URL or Label | callback:DATA. Separate buttons in one row with ||.")
            button: dict[str, Any] = {"text": parts[0][:64]}
            if parts[1].startswith("callback:"):
                button["callback_data"] = parts[1][9:][:64]
            elif re.match(r"^https?://", parts[1], re.I):
                button["url"] = parts[1]
            else:
                raise ValueError("Button target must be https://, http:// or callback:DATA")
            if len(parts) > 2 and parts[2]:
                button["icon_custom_emoji_id"] = parts[2]
            if len(parts) > 3 and parts[3] in {"primary", "success", "danger"}:
                button["style"] = parts[3]
            row.append(button)
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False)


def _item_screen(item: dict[str, Any]) -> str:
    text, media_type, media_id = _active_default(item)
    buttons = item.get("custom_buttons_json") if item.get("buttons_set") else item.get("default_buttons_json")
    status = "Enabled" if item.get("enabled") else "Disabled"
    if text and text.strip() == "{{original}}":
        text = None
    preview = text or "<i>Exact Telegram message will appear after this call-site is next used in a group. The source template is dynamic and is not replaced with invented text.</i>"
    button_count = sum(len(row) for row in json.loads(buttons or "[]")) if buttons else 0
    return (
        f"<b>{int(item['sequence_no']):03d} · {html.escape(_display_catalog_title(_CATALOG.get(item['item_key'], {}), item.get('title', 'Group message')))}</b>\n"
        f"Section: {html.escape(CATEGORY_LABELS.get(item['category'], item['category']))}\n"
        f"Status: {status}\n"
        f"Group: {html.escape(item.get('group_chat_title') or 'Observed group')}\n"
        f"Seen: {int(item.get('observed_count') or 0)} times\n"
        f"Source: {html.escape(str(item.get('source_file') or ''))}:{int(item.get('source_line') or 0)} · {html.escape(str(item.get('api_method') or ''))}\n"
        f"Buttons: {button_count if item.get('default_buttons_json') is not None else 'captured on next group send'} · Media: {html.escape(media_type or 'captured on next group send')}\n\n"
        f"<b>Current message preview:</b>\n{preview[:1800]}"
        + ("\n\n<b>Poll options:</b>\n" + "\n".join(f"{i}. {html.escape(v)}" for i, v in enumerate(json.loads(item.get("poll_options_json") or "[]"), 1)) if item.get("poll_options_json") else "")
    )


class _PreviewHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tokens: list[tuple[str, str, str | None]] = []

    def handle_starttag(self, tag, attrs):
        self.tokens.append(("start", self.get_starttag_text(), tag))

    def handle_startendtag(self, tag, attrs):
        self.tokens.append(("empty", self.get_starttag_text(), tag))

    def handle_endtag(self, tag):
        self.tokens.append(("end", f"</{tag}>", tag))

    def handle_data(self, data):
        self.tokens.append(("data", data, None))

    def handle_entityref(self, name):
        self.tokens.append(("data", f"&{name};", None))

    def handle_charref(self, name):
        self.tokens.append(("data", f"&#{name};", None))


def _split_preview_text(text: str, parse_mode: Any, limit: int = 3900) -> list[str]:
    if len(text) <= 4096:
        return [text]
    mode = getattr(parse_mode, "value", parse_mode)
    if str(mode).upper() != "HTML":
        chunks, remaining = [], text
        while remaining:
            cut = remaining.rfind("\n", 0, limit)
            if cut < limit // 2:
                cut = min(limit, len(remaining))
            else:
                cut += 1
            chunks.append(remaining[:cut])
            remaining = remaining[cut:]
        return chunks
    parser = _PreviewHTMLParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        return [text[i:i + limit] for i in range(0, len(text), limit)]
    void_tags = {"br", "hr", "img", "input", "meta", "link"}
    chunks, current, stack = [], "", []
    for kind, raw, tag in parser.tokens:
        if len(current) + len(raw) > limit and current:
            current += "".join(f"</{name}>" for name, _ in reversed(stack))
            chunks.append(current)
            current = "".join(opening for _, opening in stack)
        current += raw
        if kind == "start" and tag and tag not in void_tags:
            stack.append((tag, raw))
        elif kind == "end" and tag:
            for index in range(len(stack) - 1, -1, -1):
                if stack[index][0] == tag:
                    stack = stack[:index]
                    break
    if current:
        current += "".join(f"</{name}>" for name, _ in reversed(stack))
        chunks.append(current)
    return chunks or [text]


async def _send_full_preview(message: Message, item: dict[str, Any]) -> None:
    text = item.get("custom_text_html") or item.get("custom_caption_html") or item.get("default_text_html") or ""
    if not text and item.get("template_html") and item.get("template_html") != "{{original}}":
        text = item.get("template_html")
    media_type = item.get("custom_media_type") or item.get("default_media_type")
    media_id = item.get("custom_media_file_id") or item.get("default_media_file_id")
    buttons_raw = item.get("custom_buttons_json") if item.get("buttons_set") else item.get("default_buttons_json")
    markup = _safe_preview_keyboard(buttons_raw)
    saved_mode = str(item.get("default_parse_mode") or "").upper()
    parse_mode = ParseMode.HTML if (item.get("custom_text_html") or item.get("custom_caption_html") or saved_mode == "HTML" or re.search(r"</?(?:b|i|u|s|code|pre|a|blockquote|tg-spoiler|tg-emoji)(?:\s|>)", text, re.I)) else None
    media_methods = {
        "photo": message.reply_photo, "video": message.reply_video,
        "animation": message.reply_animation, "document": message.reply_document,
        "audio": message.reply_audio, "voice": message.reply_voice,
        "sticker": message.reply_sticker,
    }
    sent_media = False
    if media_id and media_type in media_methods:
        kwargs: dict[str, Any] = {"reply_markup": markup}
        if text and media_type != "sticker" and len(text) <= 1024:
            kwargs["caption"] = text
            if parse_mode:
                kwargs["parse_mode"] = parse_mode
        try:
            await media_methods[media_type](media_id, **kwargs)
            sent_media = True
        except Exception:
            logger.exception("Group UI media preview failed")
            await message.reply_text("Media preview could not be rendered; showing text and buttons below.")
    if text and (not sent_media or len(text) > 1024 or media_type == "sticker"):
        # Full text is sent in Telegram-safe chunks; HTML is retained for chunks
        # that are short enough. Long source text is split at newline boundaries.
        chunks = _split_preview_text(text, parse_mode)
        for i, chunk in enumerate(chunks):
            await message.reply_text(
                chunk, parse_mode=parse_mode,
                reply_markup=markup if i == len(chunks) - 1 and not sent_media else None,
                disable_web_page_preview=True,
            )
    elif not text and not sent_media:
        await message.reply_text("No text or media has been captured for this group notification yet.")
    # Poll options are not editable after Telegram creates a poll, but display all
    # current options so the group preview is complete.
    if item.get("poll_options_json"):
        try:
            poll_options = json.loads(item["poll_options_json"])
        except Exception:
            poll_options = []
        if poll_options:
            await message.reply_text(
                "<b>Current poll options</b>\n" + "\n".join(f"{i}. {html.escape(str(value))}" for i, value in enumerate(poll_options, 1)),
                parse_mode=ParseMode.HTML,
            )
    # Always include a complete readable button map in the private preview.
    try:
        rows = json.loads(buttons_raw or "[]")
    except Exception:
        rows = []
    lines = ["<b>Original/current button layout</b>"]
    if not rows:
        lines.append("No inline buttons captured.")
    for row_no, row in enumerate(rows, 1):
        labels = []
        for button in row:
            label = html.escape(str(button.get("text", "")))
            target = button.get("url") or ("callback: " + str(button.get("callback_data", "")))
            labels.append(f"{label} <i>({html.escape(str(target))})</i>")
        lines.append(f"Row {row_no}: " + " · ".join(labels))
    await message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


def _replace_arg(args: tuple[Any, ...], pos: int, value: Any) -> tuple[Any, ...]:
    if len(args) <= pos:
        return args
    changed = list(args)
    changed[pos] = value
    return tuple(changed)



def _subject_chapter_placeholder_values(original: str) -> dict[str, str]:
    """Build independent subject headings and chapter lists for AutoQuiz UI."""
    keys = ("physics", "chemistry", "botany", "zoology", "mathematics")
    values = {}
    subject_names = {key: [] for key in keys}
    chapters = {key: [] for key in keys}

    current_key = None
    in_section = False

    for line in original.splitlines():
        if line.startswith("📖 𝗤𝗨𝗜𝗭:"):
            in_section = True
            continue

        if line.startswith("📝 𝗤𝗨𝗘𝗦𝗧𝗜𝗢𝗡𝗦:"):
            break

        if not in_section or not line.strip():
            continue

        chapter_match = re.match(r"^\s*\d+\.\s+(.+?)\s*$", line)
        if chapter_match:
            if current_key:
                chapters[current_key].append(chapter_match.group(1))
            continue

        name = line.strip()
        # Support both old and new heading formats.
        name = re.sub(r"^𝗦𝗨𝗕𝗝𝗘𝗖𝗧:\s*", "", name).strip()
        normalized = name.casefold()

        if "physics" in normalized:
            current_key = "physics"
        elif "chemistry" in normalized:
            current_key = "chemistry"
        elif normalized == "botany":
            current_key = "botany"
        elif normalized == "zoology":
            current_key = "zoology"
        else:
            current_key = None

        if current_key and name not in subject_names[current_key]:
            subject_names[current_key].append(name)

    for key in keys:
        subject_value = " / ".join(subject_names[key]).upper()
        chapter_value = "\n".join(
            f"{index}. {name}"
            for index, name in enumerate(chapters[key], 1)
        )
        values[f"subject_{key}_text"] = subject_value
        values[f"chapter_{key}_text"] = chapter_value

    return values


def _render_custom(template: str, source_template: str | None, original: str) -> str | None:
    if "{{original}}" in template:
        template = template.replace("{{original}}", original)

    if source_template:
        # First match the original HTML. This is essential for placeholders
        # inside attributes (for example tg://user?id={{target_id}}), which
        # were previously discarded when all HTML tags were stripped.
        raw_source = source_template
        raw_tokens = re.findall(r"\{\{(.+?)\}\}", raw_source)
        if raw_tokens:
            pieces = re.split(r"\{\{(.+?)\}\}", raw_source)
            pattern = "^" + "".join(
                re.escape(part) if i % 2 == 0 else "(.*?)"
                for i, part in enumerate(pieces)
            ) + "$"
            match = None
            for source_candidate, original_candidate in (
                (raw_source, original),
                (html.unescape(raw_source), html.unescape(original)),
            ):
                pieces = re.split(r"\{\{(.+?)\}\}", source_candidate)
                candidate_pattern = "^" + "".join(
                    re.escape(part) if i % 2 == 0 else "(.*?)"
                    for i, part in enumerate(pieces)
                ) + "$"
                try:
                    match = re.match(candidate_pattern, original_candidate, re.S)
                except re.error:
                    match = None
                if match:
                    break

            if match:
                for token, value in zip(raw_tokens, match.groups()):
                    template = template.replace("{{" + token + "}}", value)
            else:
                # Compatibility fallback for messages whose Telegram HTML
                # serialization differs from the source template. Compare
                # visible text, but never pretend hidden attribute tokens
                # were resolved if they were not actually captured.
                plain_source = html.unescape(re.sub(r"<[^>]+>", "", raw_source))
                plain_original = html.unescape(re.sub(r"<[^>]+>", "", original))
                source_lines = plain_source.splitlines()
                original_author = next(
                    (line for line in plain_original.splitlines()
                     if line.startswith("— 𓆩") and line.endswith("𓆪")),
                    None,
                )
                if original_author:
                    source_lines = [
                        original_author if line.startswith("— 𓆩") and line.endswith("𓆪")
                        else line
                        for line in source_lines
                    ]
                plain_source = "\n".join(source_lines)
                visible_tokens = re.findall(r"\{\{(.+?)\}\}", plain_source)
                if visible_tokens:
                    pieces = re.split(r"\{\{(.+?)\}\}", plain_source)
                    plain_pattern = "^" + "".join(
                        re.escape(part) if i % 2 == 0 else "(.*?)"
                        for i, part in enumerate(pieces)
                    ) + "$"
                    try:
                        plain_match = re.match(plain_pattern, plain_original, re.S)
                    except re.error:
                        plain_match = None
                    if plain_match:
                        for token, value in zip(visible_tokens, plain_match.groups()):
                            template = template.replace("{{" + token + "}}", html.escape(value))
                # If a custom placeholder remains, fail closed and preserve
                # the original Telegram notification rather than send broken UI.
                if any("{{" + token + "}}" in template for token in raw_tokens):
                    return None

    # Resolve independent subject and chapter placeholders.
    subject_values = _subject_chapter_placeholder_values(original)

    def replace_subject_token(match):
        return subject_values.get(match.group(1).lower(), "")

    template = re.sub(
        r"\{\{((?:subject|chapter)_(?:physics|chemistry|botany|zoology)_text)\}\}",
        replace_subject_token,
        template,
        flags=re.I,
    )

    # Hide empty sections when a subject is not configured.
    template = re.sub(r"<blockquote>\s*</blockquote>", "", template, flags=re.I)
    template = re.sub(r"<b>\s*</b>", "", template, flags=re.I)
    return None if re.search(r"\{\{.+?\}\}", template) else template


def _compact_scheduled_quiz_alert_spacing(value: str) -> str:
    """Remove vertical blank gaps from scheduled quiz alerts without changing wording or quote markup."""
    # A single newline is kept between every existing line. HTML blockquote
    # tags and premium emoji/text are left untouched.
    return re.sub(r"\n[ \t]*\n+", "\n", str(value))


def _apply_custom(method: str, args: tuple[Any, ...], kwargs: dict[str, Any], item: dict[str, Any]):
    args, kwargs = tuple(args), dict(kwargs)
    field = "question" if method == "send_poll" else "caption" if method in {
        "send_photo", "send_video", "send_animation", "send_document", "send_audio", "send_voice", "edit_message_caption",
    } else "text"
    original_text = _text_from_call(method, args, kwargs)
    custom_text = item.get("custom_text_html") or item.get("custom_caption_html")
    if custom_text and original_text is not None:
        rendered = _render_custom(custom_text, item.get("template_html"), original_text)
        if rendered is not None:
            if item.get("item_key") in {"group_b53a58c42930eb44", "group_autoquiz_alert_v1"}:
                rendered = _compact_scheduled_quiz_alert_spacing(rendered)
            if field in kwargs:
                kwargs[field] = rendered
            else:
                if method in {"send_message", "send_poll"}:
                    pos = 1
                elif method in {"send_photo", "send_video", "send_animation", "send_document", "send_audio", "send_voice"}:
                    pos = 2
                else:
                    pos = 0
                args = _replace_arg(args, pos, rendered)
            kwargs.pop("entities", None)
            kwargs.pop("caption_entities", None)
            if field == "question":
                kwargs.pop("question_entities", None)
                kwargs["question_parse_mode"] = ParseMode.HTML
            else:
                kwargs["parse_mode"] = ParseMode.HTML
    if item.get("buttons_set"):
        kwargs["reply_markup"] = _keyboard_from_json(item.get("custom_buttons_json"))
    media_type = item.get("custom_media_type")
    media_id = item.get("custom_media_file_id")
    if media_type and media_id:
        field_name, pos = _media_field(method)
        if field_name and media_type == field_name:
            if field_name in kwargs:
                kwargs[field_name] = media_id
            elif pos is not None:
                args = _replace_arg(args, pos, media_id)
        elif field_name and media_type != field_name:
            logger.warning("Group UI media type change is not applied for %s; keep the original Telegram media type", method)
        elif method == "send_message":
            # Convert a text notification into a media notification for future sends.
            caption = kwargs.pop("text", None)
            if caption is None and len(args) > 1:
                caption = args[1]
            chat_id = kwargs.pop("chat_id", args[0] if args else None)
            kwargs["chat_id"] = chat_id
            if caption and "caption" not in kwargs:
                kwargs["caption"] = caption
            kwargs.pop("entities", None)
            kwargs.pop("caption_entities", None)
            allowed = {
                "chat_id", "caption", "parse_mode", "disable_notification", "protect_content",
                "reply_to_message_id", "allow_sending_without_reply", "reply_parameters", "reply_markup",
                "message_thread_id", "business_connection_id", "message_effect_id", "allow_paid_broadcast",
                "direct_messages_topic_id", "suggested_post_parameters", "has_spoiler",
            }
            kwargs = {name: value for name, value in kwargs.items() if name in allowed}
            return (args, kwargs, "convert", media_type, media_id)
    return args, kwargs, None, None, None


def _keyboard_from_json(raw: str | None) -> InlineKeyboardMarkup | None:
    try:
        rows = json.loads(raw or "[]")
    except Exception:
        return None
    keyboard = []
    for row in rows if isinstance(rows, list) else []:
        buttons = []
        for item in row if isinstance(row, list) else []:
            if not isinstance(item, dict) or not item.get("text"):
                continue
            try:
                buttons.append(InlineKeyboardButton.de_json(item, bot=None))
            except Exception:
                allowed = {k: item[k] for k in ("text", "url", "callback_data", "icon_custom_emoji_id", "style") if item.get(k) is not None}
                try:
                    buttons.append(InlineKeyboardButton(**allowed))
                except Exception:
                    buttons.append(InlineKeyboardButton(text=str(item["text"]), callback_data="egui:invalid_button"))
        if buttons:
            keyboard.append(buttons)
    return InlineKeyboardMarkup(keyboard) if keyboard else None


async def _capture_after_send(key: str, catalog: dict[str, Any], chat_id: Any, chat_type: str, chat_title: str | None,
                              method: str, result: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    field = "caption" if method in {"send_photo", "send_video", "send_animation", "send_document", "send_audio", "send_voice", "edit_message_caption"} else "text"
    _tw_final = None
    try:
        if result is not None and getattr(result, "message_id", None) is not None:
            from app.services.global_typewriter_pro import get_animating_final_text
            _tw_final = get_animating_final_text(int(chat_id), int(result.message_id))
    except Exception:
        _tw_final = None
    if _tw_final is not None:
        text_html, entities_json = _tw_final, None
        captured_from_telegram_message = False
    else:
        text_html, entities_json = _message_html(result, field) if result is not None else (None, None)
        captured_from_telegram_message = bool(text_html and result is not None)
    if not text_html:
        fallback = _text_from_call(method, args, kwargs)
        text_html = fallback
    capture_parse_mode = ParseMode.HTML if captured_from_telegram_message else kwargs.get("parse_mode")
    buttons_json = _markup_json(kwargs.get("reply_markup"))
    media_type, media_id = _media_result(method, result)
    poll_options_json = None
    poll = getattr(result, "poll", None) if result is not None else None
    if poll is not None:
        options = [getattr(option, "text", "") for option in (getattr(poll, "options", None) or [])]
        poll_options_json = json.dumps(options, ensure_ascii=False)
    await asyncio.to_thread(
        _capture_group_item_sync, key, catalog, chat_id, chat_type, chat_title,
        text_html, capture_parse_mode, entities_json, buttons_json, media_type, media_id, poll_options_json,
    )


def _install_message_context() -> None:
    global _MESSAGE_CONTEXT_INSTALLED
    if _MESSAGE_CONTEXT_INSTALLED:
        return
    names = (
        "reply_text", "reply_html", "reply_markdown", "reply_markdown_v2", "reply_photo",
        "reply_video", "reply_animation", "reply_document", "reply_audio", "reply_voice",
        "reply_sticker", "reply_poll", "edit_text", "edit_caption", "edit_reply_markup",
    )
    for name in names:
        original = getattr(Message, name, None)
        if original is None or getattr(original, "_egui_wrapped", False):
            continue
        async def wrapper(self, *args, __original=original, __name=name, **kwargs):
            tokens = []
            try:
                requested_key = kwargs.pop("_egui_key", None)
                key = (requested_key if requested_key in _CATALOG
                       else (_ACTIVE_KEY.get() or _callsite_key()))
                if key:
                    tokens.append((_ACTIVE_KEY, _ACTIVE_KEY.set(key)))
                chat = getattr(self, "chat", None)
                if chat is not None:
                    tokens.append((_ACTIVE_CHAT_TYPE, _ACTIVE_CHAT_TYPE.set(str(getattr(chat, "type", "")))))
                    tokens.append((_ACTIVE_CHAT_ID, _ACTIVE_CHAT_ID.set(getattr(chat, "id", None))))
                    tokens.append((_ACTIVE_CHAT_TITLE, _ACTIVE_CHAT_TITLE.set(getattr(chat, "title", None))))
                return await __original(self, *args, **kwargs)
            finally:
                for var, token in reversed(tokens):
                    var.reset(token)
        wrapper._egui_wrapped = True
        wrapper.__name__ = getattr(original, "__name__", name)
        setattr(Message, name, wrapper)
    _MESSAGE_CONTEXT_INSTALLED = True


def _install_bot_interceptor() -> None:
    global _WRAPPERS_INSTALLED
    if _WRAPPERS_INSTALLED:
        return
    methods = (
        "send_message", "edit_message_text", "send_photo", "send_video", "send_animation",
        "send_document", "send_audio", "send_voice", "send_sticker", "send_poll",
        "edit_message_caption", "edit_message_reply_markup",
    )
    for method in methods:
        original = getattr(Bot, method, None)
        if original is None or getattr(original, "_egui_wrapped", False):
            continue
        _ORIGINAL_BOT_METHODS[method] = original
        async def wrapper(self, *args, __original=original, __method=method, **kwargs):
            if _SKIP_RUNTIME_OVERRIDE.get():
                return await __original(self, *args, **kwargs)
            original_args, original_kwargs = tuple(args), dict(kwargs)
            requested_key = kwargs.pop("_egui_key", None)
            key = (requested_key if requested_key in _CATALOG
                   else (_ACTIVE_KEY.get() or _callsite_key()))
            if key in {
                "group_b53a58c42930eb44",
                "group_autoquiz_alert_v1",
                "group_all_day_quiz_alert_v1",
            }:
                logger.warning(
                    "ELISHA_QUIZ_UI_INTERCEPTOR_REACHED key=%s method=%s",
                    key, __method,
                )
            if not key or key not in _CATALOG:
                return await __original(self, *args, **kwargs)
            is_group, chat_id, chat_type, chat_title = await _resolve_group_context(self, __method, args, kwargs)
            if not is_group:
                return await __original(self, *args, **kwargs)
            catalog = _CATALOG.get(key)
            if not catalog:
                return await __original(self, *args, **kwargs)
            item = await asyncio.to_thread(_get_cached_item_sync, key)
            if item and item.get("enabled"):
                try:
                    args, kwargs, conversion, media_type, media_id = _apply_custom(__method, args, kwargs, item)
                    if conversion == "convert":
                        media_method = getattr(self, "send_" + media_type, None)
                        if media_method is not None:
                            skip_token = _SKIP_RUNTIME_OVERRIDE.set(True)
                            try:
                                # Keep ExtBot rate-limiter behavior while preventing a second UI interception.
                                result = await media_method(**kwargs, **{media_type: media_id})
                            finally:
                                _SKIP_RUNTIME_OVERRIDE.reset(skip_token)
                            caption_html, entities_json = _message_html(result, "caption") if result is not None else (None, None)
                            await asyncio.to_thread(
                                _capture_group_item_sync, key, catalog, chat_id, chat_type, chat_title,
                                caption_html or kwargs.get("caption"), ParseMode.HTML if caption_html else kwargs.get("parse_mode"), entities_json,
                                _markup_json(kwargs.get("reply_markup")), media_type, media_id,
                            )
                            logger.warning("ELISHA_GROUP_UI_OVERRIDE_APPLIED key=%s method=%s converted_media=%s", key, __method, media_type)
                            return result
                    if args != original_args or kwargs != original_kwargs:
                        logger.warning("ELISHA_GROUP_UI_OVERRIDE_APPLIED key=%s method=%s", key, __method)
                except Exception:
                    logger.exception("ELISHA Group UI override preparation failed: %s", __method)
                    args, kwargs = original_args, original_kwargs
            try:
                result = await __original(self, *args, **kwargs)
            except BadRequest:
                if args != original_args or kwargs != original_kwargs:
                    logger.exception("Group UI override rejected; falling back to original message")
                    result = await __original(self, *original_args, **original_kwargs)
                else:
                    raise
            try:
                await _capture_after_send(key, catalog, chat_id, chat_type, chat_title, __method, result, original_args, original_kwargs)
            except Exception:
                logger.exception("Could not capture current group UI item: %s", key)
            return result
        wrapper._egui_wrapped = True
        wrapper.__name__ = getattr(original, "__name__", method)
        setattr(Bot, method, wrapper)
    _WRAPPERS_INSTALLED = True
    logger.info("ELISHA Group UI V6 runtime interceptor installed")


def _owner_private(update: Update) -> bool:
    user, chat = update.effective_user, update.effective_chat
    return bool(user and chat and _elisha_is_owner(user.id) and chat.type == "private")


async def ui_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private(update):
        return
    await asyncio.to_thread(_init_db_sync)
    counts = await asyncio.to_thread(_list_categories_sync)
    total = sum(counts.values())
    context.user_data.pop("egui_pending", None)
    await update.effective_message.reply_text(
        "<b>🌸 ELISHA · GROUP UI</b>\n\n"
        "Browse every catalogued group message by section, or use Global Search to find any item.\n"
        "Open an item to preview, edit text, buttons, media, enable/disable or reset it.\n"
        "Each list page shows 20 items.\n\n"
        f"Available group messages: <b>{total}</b>",
        parse_mode=ParseMode.HTML, reply_markup=_home_keyboard(counts),
    )


async def ui_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    if not (query.from_user and _elisha_is_owner(query.from_user.id) and query.message and query.message.chat.type == "private"):
        await query.answer("Owner-only control", show_alert=True)
        return
    await query.answer()
    data = query.data or ""
    try:
        if data == "egui:dmhome":
            cfg = load_start_ui_config()
            await query.edit_message_text(
                "<b>💌 PRIVATE DM · /START WELCOME</b>\\n\\n"
                "Edit the private welcome message and its three buttons.\\n\\n"
                "<b>Current text:</b>\\n<pre>" + html.escape(str(cfg.get("text") or "(Using built-in default)"))[:2500] + "</pre>",
                parse_mode=ParseMode.HTML,
                reply_markup=_keyboard([
                    [InlineKeyboardButton("✏️ Edit Welcome Text", callback_data="egui:dmtext")],
                    [InlineKeyboardButton("🔘 Edit Buttons", callback_data="egui:dmbuttons")],
                    [InlineKeyboardButton("♻️ Reset Defaults", callback_data="egui:dmreset")],
                    [InlineKeyboardButton("⬅️ UI Home", callback_data="egui:home")],
                ]),
            )
            return
        if data == "egui:dmreset":
            try:
                START_UI_PATH.unlink()
            except FileNotFoundError:
                pass
            await query.edit_message_text(
                "✅ Private /start welcome reset to built-in defaults.",
                reply_markup=_keyboard([[InlineKeyboardButton("⬅️ Private DM Editor", callback_data="egui:dmhome")]]),
            )
            return
        if data in {"egui:dmtext", "egui:dmbuttons"}:
            context.user_data["egui_pending"] = {"action": "dmtext" if data.endswith("dmtext") else "dmbuttons"}
            prompt = ("Send the new /start welcome text. HTML-style formatting is not required; plain text is saved.\\n"
                      if data.endswith("dmtext") else
                      "Send buttons using one button per line; use || for buttons in the same row.\\n"
                      "Format: Label | https://URL or Label | callback:DATA\\n"
                      "Default callback buttons: start_help_commands and contact_owner.\\n")
            await query.message.reply_text(prompt + "Send /uicancel to cancel.")
            return
        if data == "egui:home":
            counts = await asyncio.to_thread(_list_categories_sync)
            await query.edit_message_text(
                "<b>🌸 ELISHA · GROUP UI</b>\n\nBrowse all group messages or use Global Search:",
                parse_mode=ParseMode.HTML, reply_markup=_home_keyboard(counts),
            )
            return
        if data == "egui:search":
            context.user_data["egui_pending"] = {"action": "search"}
            await query.message.reply_text("🔎 Send a title, keyword, command, source filename or message text to search across all /UI items. Send /uicancel to cancel.")
            return
        if data == "egui:searchhome":
            counts = await asyncio.to_thread(_list_categories_sync)
            await query.edit_message_text(
                "<b>🌸 ELISHA · GROUP UI</b>\n\nBrowse all group messages or use Global Search:",
                parse_mode=ParseMode.HTML, reply_markup=_home_keyboard(counts),
            )
            return
        if data.startswith("egui:searchpage:"):
            page = max(0, int(data.rsplit(":", 1)[1]))
            search_query = str(context.user_data.get("egui_search_query") or "")
            items, total = await asyncio.to_thread(_search_items_sync, search_query, page * PAGE_SIZE)
            await query.edit_message_text(
                f"<b>🔎 Search results</b> · {total} match(es)\nQuery: <code>{html.escape(search_query)}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=_items_keyboard(items, "search", page, total),
            )
            return
        if data.startswith("egui:cat:"):
            _, _, category, page_raw = data.split(":", 3)
            page = max(0, int(page_raw))
            items, total = await asyncio.to_thread(_list_items_sync, category, page * PAGE_SIZE)
            if not total:
                await query.edit_message_text(
                    f"<b>{html.escape(CATEGORY_LABELS.get(category, category))}</b>\n\n"
                    "No source-defined group message was found in this section.\n"
                    "Runtime-observed group notifications will appear here when sent.\n\n"
                    "Past Telegram group history cannot be fetched by the Bot API.",
                    parse_mode=ParseMode.HTML,
                    reply_markup=_keyboard([[InlineKeyboardButton("⬅️ Sections", callback_data="egui:home")]]),
                )
            else:
                await query.edit_message_text(
                    f"<b>{html.escape(CATEGORY_LABELS.get(category, category))}</b>\n"
                    f"Meaningful titles · {total} group message(s) · 20 per page",
                    parse_mode=ParseMode.HTML,
                    reply_markup=_items_keyboard(items, category, page, total),
                )
            return
        if data.startswith("egui:item:"):
            _, _, key, category = data.split(":", 3)
            item = await asyncio.to_thread(_get_item_sync, key)
            if not item:
                await query.edit_message_text("This group message is no longer in the live catalogue. Use /UI again.")
                return
            await query.edit_message_text(_item_screen(item), parse_mode=ParseMode.HTML, reply_markup=_actions(item))
            return
        if data.startswith("egui:act:"):
            _, _, key, action = data.split(":", 3)
            item = await asyncio.to_thread(_get_item_sync, key)
            if not item:
                await query.message.reply_text("Group message not found.")
                return
            if action == "preview":
                await _send_full_preview(query.message, item)
                return
            if action == "text":
                context.user_data["egui_pending"] = {"action": "text", "key": key}
                tokens = json.loads(item.get("placeholder_help_json") or "{}")
                hint = "\n\nDynamic placeholders: " + ", ".join("{{" + str(k) + "}}" for k in tokens) if tokens else ""
                await query.message.reply_text(
                    "Send the replacement text with formatting/Premium Emoji.\n"
                    "For dynamic content, use {{original}} to retain the live generated message."
                    + hint + "\nSend /uicancel to cancel."
                )
                return
            if action == "buttons":
                context.user_data["egui_pending"] = {"action": "buttons", "key": key}
                raw = item.get("custom_buttons_json") if item.get("buttons_set") else item.get("default_buttons_json")
                _ui_easy_kb = None
                try:
                    from app.services.easy_buttons_pro import build_studio_webapp_url
                    from telegram import WebAppInfo as _UIWAI
                    _u_url = build_studio_webapp_url(user_id=query.from_user.id, slot_key=f"ui:{key}", chat_id=0, title=str(item.get("title") or key)[:48], allow_all_slots=False)
                    _ui_easy_kb = InlineKeyboardMarkup([[InlineKeyboardButton("⚡ Create buttons easily (Visual Studio)", web_app=_UIWAI(url=_u_url))]])
                except Exception:
                    _ui_easy_kb = None
                await query.message.reply_text(
                    "Edit current group buttons. Each line is one row; use || for multiple buttons in the same row.\n"
                    "Format: <code>Label | URL-or-callback:DATA | optional_custom_emoji_id | optional_style</code>\n"
                    "Example: <code>Open | https://example.com</code>\n"
                    "Send <code>none</code> to remove buttons.\n\nCurrent layout:\n<pre>" + html.escape(_button_lines(raw) or "No buttons captured") + "</pre>\nSend /uicancel to cancel.",
                    parse_mode=ParseMode.HTML,
                    reply_markup=_ui_easy_kb,
                )
                return
            if action == "media":
                context.user_data["egui_pending"] = {"action": "media", "key": key}
                await query.message.reply_text("Send photo, video, GIF/animation, document, audio, voice or sticker with an optional caption. Send /uicancel to cancel.")
                return
            if action == "toggle":
                await asyncio.to_thread(_save_sync, key, enabled=0 if item["enabled"] else 1)
                item = await asyncio.to_thread(_get_item_sync, key)
                await query.edit_message_text(_item_screen(item), parse_mode=ParseMode.HTML, reply_markup=_actions(item))
                return
            if action == "reset":
                await asyncio.to_thread(_reset_sync, key)
                item = await asyncio.to_thread(_get_item_sync, key)
                await query.edit_message_text(_item_screen(item) + "\n\n<i>Custom edits removed. Current live group defaults restored.</i>", parse_mode=ParseMode.HTML, reply_markup=_actions(item))
                return
    except Exception:
        logger.exception("ELISHA Group UI callback failed")
        try:
            await query.message.reply_text("Group UI action failed. Check ELISHA logs.")
        except Exception:
            pass


async def ui_input_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private(update):
        return
    pending = context.user_data.get("egui_pending")
    message = update.effective_message
    if not pending or message is None:
        return
    if message.text and message.text.strip().startswith("/"):
        context.user_data.pop("egui_pending", None)
        if message.text.strip().lower() in {"/cancel", "/uicancel"}:
            await message.reply_text("Cancelled. Use /UI to continue.")
            raise ApplicationHandlerStop
        return
    action = pending.get("action")
    if action == "search":
        if not message.text or not message.text.strip():
            await message.reply_text("Please send a word or phrase to search. Send /uicancel to cancel.")
            raise ApplicationHandlerStop
        query_text = message.text.strip()[:100]
        context.user_data.pop("egui_pending", None)
        context.user_data["egui_search_query"] = query_text
        items, total = await asyncio.to_thread(_search_items_sync, query_text, 0)
        if not total:
            await message.reply_text(
                f"No group UI messages found for: {html.escape(query_text)}",
                parse_mode=ParseMode.HTML,
                reply_markup=_keyboard([[InlineKeyboardButton("🔎 Search again", callback_data="egui:search"),
                                         InlineKeyboardButton("⬅️ UI home", callback_data="egui:home")]]),
            )
        else:
            await message.reply_text(
                f"<b>🔎 Search results</b> · {total} match(es)\nQuery: <code>{html.escape(query_text)}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=_items_keyboard(items, "search", 0, total),
            )
        raise ApplicationHandlerStop
    if action in {"dmtext", "dmbuttons"}:
        cfg = load_start_ui_config()
        if action == "dmtext":
            if not message.text:
                await message.reply_text("Please send welcome text.")
                raise ApplicationHandlerStop
            cfg["text"] = message.text
        else:
            if not message.text:
                await message.reply_text("Please send button layout as text.")
                raise ApplicationHandlerStop
            try:
                cfg["buttons"] = json.loads(_parse_button_rows(message.text))
            except Exception as exc:
                await message.reply_text(f"Button format error: {exc}")
                raise ApplicationHandlerStop
        await asyncio.to_thread(_save_start_ui_config, cfg)
        context.user_data.pop("egui_pending", None)
        await message.reply_text("✅ Private /start UI saved. It will apply to future /start messages.")
        raise ApplicationHandlerStop
    key = pending.get("key")
    item = await asyncio.to_thread(_get_item_sync, key)
    if not item:
        context.user_data.pop("egui_pending", None)
        await message.reply_text("Group UI item not found. Use /UI again.")
        raise ApplicationHandlerStop
    action = pending.get("action")
    try:
        if action == "text":
            if message.text is None:
                await message.reply_text("Please send a text message. Premium custom emoji can be included in that message.")
                raise ApplicationHandlerStop
            text_html, entity_json = _message_html(message, "text")
            if not text_html:
                text_html = html.escape(message.text)
            await asyncio.to_thread(_save_sync, key, custom_text_html=text_html, custom_caption_html=None,
                                    custom_media_type=None, custom_media_file_id=None)
            custom_count = sum(1 for e in (message.entities or []) if getattr(getattr(e, "type", None), "value", getattr(e, "type", None)) == "custom_emoji")
            logger.info("ELISHA_GROUP_UI_TEXT_SAVED key=%s chars=%s custom_emoji=%s", key, len(message.text), custom_count)
            suffix = f"\nPremium Emoji entities preserved: {custom_count}." if custom_count else ""
        elif action == "buttons":
            buttons = _parse_button_rows(message.text or "")
            await asyncio.to_thread(_save_sync, key, custom_buttons_json=buttons, buttons_set=1)
            suffix = "\nOriginal row layout has been replaced by the supplied layout."
        elif action == "media":
            media_type = media_id = None
            if message.photo:
                media_type, media_id = "photo", message.photo[-1].file_id
            elif message.video:
                media_type, media_id = "video", message.video.file_id
            elif message.animation:
                media_type, media_id = "animation", message.animation.file_id
            elif message.document:
                media_type, media_id = "document", message.document.file_id
            elif message.audio:
                media_type, media_id = "audio", message.audio.file_id
            elif message.voice:
                media_type, media_id = "voice", message.voice.file_id
            elif message.sticker:
                media_type, media_id = "sticker", message.sticker.file_id
            if not media_id:
                await message.reply_text("Unsupported media. Send photo, video, animation, document, audio, voice or sticker.")
                raise ApplicationHandlerStop
            current_type = item.get("default_media_type")
            if current_type and media_type != current_type:
                await message.reply_text(f"This group notification currently uses {current_type}. Send the same media type so Telegram can replace it safely.")
                raise ApplicationHandlerStop
            if not current_type and media_type == "sticker":
                await message.reply_text("A text notification can be converted to photo/video/animation/document/audio/voice, but not sticker because stickers cannot carry its text.")
                raise ApplicationHandlerStop
            caption_html = None
            if message.caption:
                caption_html, _ = _message_html(message, "caption")
            await asyncio.to_thread(_save_sync, key, custom_media_type=media_type,
                                    custom_media_file_id=media_id, custom_caption_html=caption_html)
            suffix = f"\nMedia saved: {media_type}."
        else:
            await message.reply_text("Unknown edit action. Use /UI again.")
            context.user_data.pop("egui_pending", None)
            raise ApplicationHandlerStop
        context.user_data.pop("egui_pending", None)
        await message.reply_text(f"Saved successfully.\nThis change applies only to this group notification.\nUse Preview to inspect it or /UI to continue.{suffix}")
    except ValueError as exc:
        await message.reply_text(str(exc))
    except ApplicationHandlerStop:
        raise
    except Exception:
        logger.exception("ELISHA Group UI save failed")
        await message.reply_text("Could not save this change. Check ELISHA logs.")
    finally:
        raise ApplicationHandlerStop


async def ui_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _owner_private(update):
        return
    context.user_data.pop("egui_pending", None)
    await update.effective_message.reply_text("Cancelled. Use /UI to continue.")


def register_group_ui_handlers(application) -> None:
    _load_catalog()
    _init_db_sync()
    _seed_source_catalog_sync()
    _install_message_context()
    _install_bot_interceptor()
    application.add_handler(CommandHandler("UI", ui_command, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids())))
    application.add_handler(CommandHandler("uicancel", ui_cancel, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids())))
    application.add_handler(CallbackQueryHandler(ui_callback, pattern=r"^egui:"))
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()) & filters.ALL & ~filters.COMMAND,
                       ui_input_message),
        group=-1000,
    )
    logger.info("ELISHA Group Notification UI registered; group message call-sites=%s", len(_CATALOG))


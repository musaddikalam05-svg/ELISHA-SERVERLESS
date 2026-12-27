# -*- coding: utf-8 -*-
"""ELISHA — Word -> Sticker / Emoji / Text / Link + Smart Auto Group Link Engine (v115.0).

Exact Behavior:
1. Custom Word Triggers (Sticker / Emoji / Text / Link):
   - Matches configured word(s) or phrase(s) ANYWHERE in a group message (text or caption),
     case-insensitive and boundary-safe (e.g. `cat` matches `"hey cat!"` but not `"education"`).
   - Replies directly with your configured Sticker, Emoji, Text, or Link (with clickable URLs!).
   - Bot Owner (`OWNER_ID` / `_elisha_is_owner`) is 100% EXEMPT from custom word triggers.
   - Per-(chat_id, rule_id) cooldown (adjustable in DM panel: 5s/10s/15s/30s/60s).
2. Smart Same-Group Link Auto-Reply (`auto_group_link_enabled`):
   - When someone in a group naturally asks for THIS group's link (e.g. "group link hai kya",
     "is group ka link do", "elisha group link bhejo", "gc link pls", "invite link send karo"),
     ELISHA strictly checks ONLY the current group (`chat.id`) — NEVER sends another group's link!
   - Live-verifies that ELISHA is an Admin with Add/Invite Users (`can_invite_users`) ON.
     If not Admin or Add Users is OFF -> stays 100% silent (zero error/spam).
   - Safely fetches THIS group's active link (`@username` -> existing `invite_link` ->
     `create_chat_invite_link` -> `export_chat_invite_link`) without revoking existing links.
   - Smartly ignores unrelated link asks (YouTube/PDF/notes/channel/other group links) & messages
     that already contain URLs.
3. Stored in `data/word_sticker_triggers.json` (100% backward compatible & covered by `/vault`) +
   instant `sync_state.request_instant_sync(...)` on every change!
4. Owner DM Control Center:
   - `/wordsticker` (or `/wstrigger`) — Full interactive panel
   - `/addwordsticker word1, word2 => 😂` (or reply to sticker)
   - `/addwordtext word1, word2 => Your text or https://t.me/...` (or `/addwordlink`)
"""
from __future__ import annotations

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
)

import asyncio
import contextlib
import html
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

ROOT = Path(__file__).resolve().parents[2]
STORE_FILE = ROOT / "data" / "word_sticker_triggers.json"
PREFIX = "wstrig:"
HTML = ParseMode.HTML
_COOLDOWN_CHOICES = (5, 10, 15, 30, 60)

# In-memory RAM cache (zero disk I/O on every group message!)
_CFG_CACHE: dict[str, Any] | None = None
_COMPILED_RULES: list[tuple[dict[str, Any], list[re.Pattern]]] = []
_COOLDOWN_MAP: dict[tuple[int, str], float] = {}  # (chat_id, rule_id) -> last_monotonic_ts
_GROUP_LINK_CD_MAP: dict[int, float] = {}          # chat_id -> last_monotonic_ts
_SEND_SEM = asyncio.Semaphore(12)
_GROUP_HANDLER_GRP: int | None = None
_UI_HANDLER_GRP: int | None = None

_URL_RE = re.compile(r"(?:https?://\S+|t\.me/\S+|telegram\.me/\S+|www\.\S+)", re.IGNORECASE)
_HAS_EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]")


# ==============================================================================
# SMART SAME-GROUP LINK INTENT DETECTOR (STRICT: ZERO FALSE TRIGGERS!)
# ==============================================================================
# Exclude messages asking for OTHER things/groups/channels or complaining about links
_GLINK_NEGATIVE_RE = re.compile(
    r"(?i)(?:"
    r"https?://|t\.me/|telegram\.me/|youtu\.be/|wa\.me/|bit\.ly/|www\."
    r"|(?<!\w)(?:"
    r"channel|chanel|chnl|yt|youtube|insta|instagram|reel|reels|whatsapp|wapp|wp|discord|facebook|fb|twitter"
    r"|pdf|notes?|lecture|lec|video|movie|song|music|audio|reel|book|books|ncert|module|dpp|sheet|sheets|syllabus"
    r"|quiz|test|mock|exam|form|poll|result|admit|website|site|web|app|apk|miniapp|mini\s*app|bot|game|ludo"
    r"|drive|gdrive|mega|terabox|download|promo|sponsor|paid|premium|profile|bio|account|dm|inbox"
    r"|dusre|doosre|dusra|doosra|other|another|alag|backup|purana|purane|old|naya|new"
    r"|physics|chem|chemistry|bio|biology|maths?|batch|pw|allen|unacademy|aakash|vedantu|yakeen|arjuna|prayas|lakshya|abhiyaan|neev"
    r"|girls|boys|private\s+group|secret\s+group|study\s+group|neet\s+group|jee\s+group|main\s+group"
    r")(?!\w)"
    r"|(?:koi\s+aur|kisi\s+aur|aur\s+koi)\s+(?:group|grp|gc)"
    r"|(?:link\s+(?:mat|mt|na|nahi|nhi|ban|delete|del|remove|block|band|allowed))"
    r"|(?:(?:mat|mt|don'?t|do\s+not|no)\s+(?:send|bhej\w*|share|post)\s+link)"
    r")"
)

# Standalone ultra-short direct asks like "group link", "gc link?", "is group ka link", "elisha group link"
_GLINK_SHORT_EXACT_RE = re.compile(
    r"^\s*"
    r"(?:(?:hey|hi|hii|hello|bro|bhai|yaar|yar|koi|plz|pls|please|elisha)\s+){0,2}"
    r"(?:(?:is|iss|ye|yeh|es|this|current|apne|hamare|humare)\s+)?"
    r"(?:(?:group|grp|gc|chat)\s+(?:ka|ki|ke|invite)?\s*(?:invite\s+)?link|invite\s+link|group\s+invite\s+link"
    r"|ग्रुप\s*(?:का\s*)?लिंक|इस\s*ग्रुप\s*(?:का\s*)?लिंक)"
    r"(?:\s+(?:pls|plz|please|do|de|dedo|de\s+do|dena|bhejo|bhej\s*do|send|share|hai\s*kya|h\s*kya|he\s*kya|hai|chahiye|chaiye|दो|भेजो|है\s*क्या))?"
    r"[\s?!.,🙏✨😊]*$",
    re.IGNORECASE,
)

# Natural sentence asks: must mention THIS group/invite + link AND a clear request/question cue
_GLINK_GROUP_TOKEN_RE = re.compile(
    r"(?i)(?:(?<!\w)(?:group|grp|gc|invite)(?!\w)|ग्रुप|इनवाइट)"
)
_GLINK_LINK_TOKEN_RE = re.compile(
    r"(?i)(?:(?<!\w)link(?!\w)|लिंक)"
)
_GLINK_INTENT_CUE_RE = re.compile(
    r"(?i)(?:"
    r"\?"
    r"|(?<!\w)(?:"
    r"hai\s*kya|h\s*kya|he\s*kya|kya|do|de\s*do|dedo|dena|de\s*na|dijiye|dijiyega"
    r"|bhej|bhejo|bhejna|bhej\s*do|bhejdo|bhej\s*de|bhejde|bhej\s*dena"
    r"|send|share|give|drop|post|provide|need|want|chahiye|chaiye|chahie|chaahiye"
    r"|milega|milegi|mil\s*sakta|mil\s*sakti|mil\s*jayega|mil\s*jaega|mil\s*jaye"
    r"|pls|plz|please|batao|bata\s*do|batado|batana|anyone|kisi\s+ke\s+paas|kiske\s+paas|elisha"
    r"|invite\s+karna|add\s+karna|join\s+karna|dost\s+ko\s+add|friend\s+ko\s+add"
    r")(?!\w)"
    r"|(?:है\s*क्या|भेजो|भेज\s*दो|दो|दे\s*दो|चाहिए|मिलेगा|मिलेगी)"
    r")"
)
# Ensure "group" and "link" appear reasonably close (not two unrelated clauses in a paragraph)
_GLINK_PROXIMITY_RE = re.compile(
    r"(?i)(?:"
    r"(?:(?:group|grp|gc|invite)(?!\w)|ग्रुप)(?:\s+\S+){0,5}\s+(?:link(?!\w)|लिंक)"
    r"|(?:link(?!\w)|लिंक)(?:\s+\S+){0,5}\s+(?:(?:group|grp|gc|invite)(?!\w)|ग्रुप)"
    r")"
)


def is_group_link_request(message_text: str) -> bool:
    """Return True ONLY when the message clearly asks for THIS group's invite link."""
    raw = str(message_text or "").strip()
    if not raw or len(raw) < 7 or len(raw) > 160:
        return False
    if raw.startswith("/"):
        return False
    # Never trigger on shared links, complaints, or requests for other groups/channels/notes/videos
    if _GLINK_NEGATIVE_RE.search(raw):
        return False

    # Fast path: crisp short asks like "group link", "gc link?", "is group ka link do"
    if _GLINK_SHORT_EXACT_RE.match(raw):
        return True

    # Natural sentence check: must have group/invite + link close together + question/request intent
    if (
        _GLINK_GROUP_TOKEN_RE.search(raw)
        and _GLINK_LINK_TOKEN_RE.search(raw)
        and _GLINK_PROXIMITY_RE.search(raw)
        and _GLINK_INTENT_CUE_RE.search(raw)
    ):
        return True
    return False


# ==============================================================================
# CONFIG STORE & RULE COMPILER (100% BACKWARD COMPATIBLE WITH v88 JSON!)
# ==============================================================================
def _request_vault_sync(reason: str = "word_sticker_triggers") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _default_store() -> dict[str, Any]:
    return {
        "version": 115,
        "enabled": True,
        "cooldown_seconds": 10,
        "auto_group_link_enabled": True,
        "auto_group_link_hits": 0,
        "rules": [],
    }


def _normalize_word(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip()).lower()


def _parse_words_input(raw: str) -> list[str]:
    parts = re.split(r"[,;\n|]+", str(raw or ""))
    out: list[str] = []
    seen: set[str] = set()
    for p in parts:
        w = _normalize_word(p)
        if w and len(w) <= 80 and w not in seen:
            seen.add(w)
            out.append(w)
    return out[:25]


def _compile_word_pattern(word: str) -> re.Pattern:
    """Match `word` anywhere in a sentence: boundary-safe for alphanumeric words, substring for pure emoji/symbols."""
    esc = re.escape(word)
    has_word_char = bool(re.search(r"\w", word))
    if has_word_char:
        esc = re.sub(r"\\ ", r"\\s+", esc)
        return re.compile(rf"(?<!\w){esc}(?!\w)", re.IGNORECASE)
    return re.compile(esc, re.IGNORECASE)


def _rule_reply_text(rule: dict[str, Any]) -> str:
    return str(rule.get("reply_text") or rule.get("emoji_text") or "").strip()


def _classify_text_kind(text: str, *, prefer_text: bool = False) -> str:
    s = str(text or "").strip()
    if _URL_RE.search(s):
        return "link"
    if not prefer_text and len(s) <= 16 and _HAS_EMOJI_RE.search(s) and not re.search(r"[A-Za-z0-9]", s):
        return "emoji"
    if not prefer_text and len(s) <= 12 and not re.search(r"\s", s) and _HAS_EMOJI_RE.search(s):
        return "emoji"
    return "text"


def _rebuild_compiled_cache(cfg: dict[str, Any]) -> None:
    global _COMPILED_RULES
    compiled: list[tuple[dict[str, Any], list[re.Pattern]]] = []
    for rule in cfg.get("rules") or []:
        if not isinstance(rule, dict):
            continue
        words = [_normalize_word(w) for w in (rule.get("words") or []) if _normalize_word(w)]
        if not words:
            continue
        if not rule.get("file_id") and not _rule_reply_text(rule):
            continue
        pats = [_compile_word_pattern(w) for w in words]
        compiled.append((rule, pats))
    _COMPILED_RULES = compiled


def _load_cfg() -> dict[str, Any]:
    global _CFG_CACHE
    if _CFG_CACHE is not None:
        return _CFG_CACHE
    cfg = _default_store()
    try:
        if STORE_FILE.is_file():
            raw = json.loads(STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg["enabled"] = bool(raw.get("enabled", True))
                cd = int(raw.get("cooldown_seconds", 10) or 10)
                cfg["cooldown_seconds"] = max(1, min(300, cd))
                cfg["auto_group_link_enabled"] = bool(raw.get("auto_group_link_enabled", True))
                cfg["auto_group_link_hits"] = int(raw.get("auto_group_link_hits", 0) or 0)
                rules = raw.get("rules")
                cfg["rules"] = [r for r in rules if isinstance(r, dict)] if isinstance(rules, list) else []
    except Exception:
        pass
    _CFG_CACHE = cfg
    _rebuild_compiled_cache(cfg)
    return cfg


def _save_cfg(cfg: dict[str, Any], *, reason: str = "word_sticker_triggers") -> None:
    global _CFG_CACHE
    cfg["version"] = 115
    _CFG_CACHE = cfg
    _rebuild_compiled_cache(cfg)
    try:
        STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STORE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STORE_FILE)
        _request_vault_sync(reason)
    except Exception:
        pass


def add_word_trigger_rule(
    words: list[str],
    *,
    kind: str,
    file_id: str = "",
    file_unique_id: str = "",
    emoji_text: str = "",
    reply_text: str = "",
    label: str = "",
) -> dict[str, Any]:
    cfg = _load_cfg()
    clean_words = sorted({_normalize_word(w) for w in words if _normalize_word(w)})
    final_kind = kind if kind in ("sticker", "emoji", "text", "link") else "text"
    txt_val = str(reply_text or emoji_text or "").strip()[:3500]
    default_lbl = (
        "Sticker"
        if final_kind == "sticker"
        else (" ".join(txt_val.split())[:32] or final_kind.title())
    )
    rule = {
        "id": uuid.uuid4().hex[:8],
        "words": clean_words,
        "kind": final_kind,
        "file_id": str(file_id or "").strip(),
        "file_unique_id": str(file_unique_id or "").strip(),
        "emoji_text": txt_val if final_kind == "emoji" else "",
        "reply_text": txt_val if final_kind in ("text", "link") else "",
        "label": str(label or default_lbl)[:36],
        "hits": 0,
    }
    cfg.setdefault("rules", []).append(rule)
    cfg["enabled"] = True
    _save_cfg(cfg, reason=f"wstrig_add_{final_kind}")
    return rule


def remove_word_trigger_rule(rule_id: str) -> bool:
    cfg = _load_cfg()
    rules = list(cfg.get("rules") or [])
    new_rules = [r for r in rules if str(r.get("id")) != str(rule_id)]
    if len(new_rules) == len(rules):
        return False
    cfg["rules"] = new_rules
    _save_cfg(cfg, reason="wstrig_remove")
    return True


def find_matching_rule(message_text: str) -> dict[str, Any] | None:
    """Fast regex match across all configured rules (returns first matching rule)."""
    if not message_text:
        return None
    _load_cfg()
    for rule, pats in _COMPILED_RULES:
        for pat in pats:
            if pat.search(message_text):
                return rule
    return None


# ==============================================================================
# OWNER DM CONTROL PANEL (`/wordsticker`, `/wstrigger`, `/addwordtext`, `/addwordlink`)
# ==============================================================================
async def _safe_edit(query, text: str, kb: InlineKeyboardMarkup) -> None:
    try:
        await query.edit_message_text(text, reply_markup=kb, parse_mode=HTML, disable_web_page_preview=True)
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower() and query.message:
            await query.message.reply_text(text, reply_markup=kb, parse_mode=HTML, disable_web_page_preview=True)


def _kind_icon(kind: str) -> str:
    return {
        "sticker": "🎭",
        "emoji": "😀",
        "link": "🔗",
        "text": "📝",
    }.get(str(kind or "").lower(), "📝")


def _render_home() -> tuple[str, InlineKeyboardMarkup]:
    cfg = _load_cfg()
    en = bool(cfg.get("enabled", True))
    cd = int(cfg.get("cooldown_seconds", 10))
    gl_en = bool(cfg.get("auto_group_link_enabled", True))
    gl_hits = int(cfg.get("auto_group_link_hits", 0) or 0)
    rules = cfg.get("rules") or []
    n_st = sum(1 for r in rules if r.get("kind") == "sticker")
    n_em = sum(1 for r in rules if r.get("kind") == "emoji")
    n_tl = sum(1 for r in rules if r.get("kind") in ("text", "link"))

    lines = [
        "🎯 <b>WORD → STICKER / EMOJI / TEXT / LINK AUTO-REPLY</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Status:</b> {'🟢 ON' if en else '🔴 OFF'}",
        f"• <b>⏱️ Cooldown:</b> <code>{cd}s</code> (per rule, per group)",
        f"• <b>🔗 Smart Group Link:</b> {'🟢 ON' if gl_en else '🔴 OFF'} (<code>{gl_hits}</code> sent · Current Group Only)",
        f"• <b>👑 Owner Exempt:</b> <code>YES (word rules never trigger for you)</code>",
        f"• <b>Active Rules:</b> <code>{len(rules)}</code> (🎭 Stickers: <b>{n_st}</b> · 😀 Emojis: <b>{n_em}</b> · 📝 Text/Links: <b>{n_tl}</b>)",
        f"• <b>☁️ Vault Sync:</b> <code>data/word_sticker_triggers.json ✅</code>",
        "",
        "<i>• Word Rules: Replies with your Sticker, Emoji, Text, or Link whenever a non-owner says a set word.</i>",
        "<i>• Smart Group Link: When anyone asks for the group link (e.g. \"group link hai kya\"), sends ONLY that group's link if ELISHA is Admin + Add Users is ON.</i>",
    ]

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"Status: {'🟢 ON' if en else '🔴 OFF'}", callback_data=f"{PREFIX}toggle"),
            InlineKeyboardButton(f"⏱️ Cooldown: {cd}s", callback_data=f"{PREFIX}cd"),
        ],
        [
            InlineKeyboardButton(
                f"🔗 Auto Group Link: {'🟢 ON' if gl_en else '🔴 OFF'}",
                callback_data=f"{PREFIX}gltoggle",
            ),
        ],
        [
            InlineKeyboardButton("➕ Add Word → Sticker / Emoji", callback_data=f"{PREFIX}add"),
        ],
        [
            InlineKeyboardButton("📝 Add Word → Text / Link", callback_data=f"{PREFIX}addtxt"),
        ],
        [
            InlineKeyboardButton("⚡ Easy Buttons (Reply Cards)", callback_data="ebtn:open:word_trigger_reply:0"),
        ],
        [
            InlineKeyboardButton(f"📋 Manage Rules ({len(rules)})", callback_data=f"{PREFIX}list:0"),
        ],
    ])
    return "\n".join(lines), kb


def _render_list(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    cfg = _load_cfg()
    rules = list(cfg.get("rules") or [])
    per_page = 6
    total_pages = max(1, (len(rules) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = rules[page * per_page : (page + 1) * per_page]

    lines = [
        f"📋 <b>AUTO-REPLY RULES ({len(rules)})</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not chunk:
        lines.append("<i>No rules added yet. Tap ➕ Add Word → Sticker / Emoji or 📝 Add Word → Text / Link!</i>")
    else:
        for idx, r in enumerate(chunk, start=page * per_page + 1):
            rid = str(r.get("id") or "")
            w_preview = ", ".join(r.get("words") or [])[:42]
            kind = str(r.get("kind") or "text")
            k_icon = _kind_icon(kind)
            lbl = str(r.get("label") or ("Sticker" if kind == "sticker" else _rule_reply_text(r)[:32]))
            hits = int(r.get("hits") or 0)
            lines.append(
                f"{idx}. <code>{html.escape(w_preview)}</code> → {k_icon} <b>{html.escape(lbl)}</b> (<code>{hits}</code> hits)"
            )
            short_w = (r.get("words") or ["rule"])[0][:14]
            rows.append([
                InlineKeyboardButton(f"👁 Preview #{idx}", callback_data=f"{PREFIX}prev:{rid}"),
                InlineKeyboardButton(f"❌ Delete '{short_w}'", callback_data=f"{PREFIX}del:{rid}:{page}"),
            ])

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"{PREFIX}list:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"{PREFIX}list:{page + 1}"))
    if nav:
        rows.append(nav)

    if rules:
        rows.append([InlineKeyboardButton("🗑️ Clear All Rules", callback_data=f"{PREFIX}clrall")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"{PREFIX}home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def wordsticker_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _elisha_is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("🔐 Please manage Word Auto-Reply triggers in Bot DM (<code>/wordsticker</code>).", parse_mode=HTML)
        return
    context.user_data.pop("wstrig_wizard", None)
    txt, kb = _render_home()
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def addwordsticker_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Fast 1-line Owner DM command:
    - Reply to a sticker: `/addwordsticker word1, word2`
    - Or emoji / text / link: `/addwordsticker word1, word2 => 😂` or `=> https://t.me/...`
    - Also wired as `/addwordtext` & `/addwordlink`!
    """
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _elisha_is_owner(user.id):
        return
    if chat.type != "private":
        return

    raw_full = (msg.text or "").strip()
    parts_cmd = raw_full.split(maxsplit=1)
    cmd_name = parts_cmd[0].lstrip("/").split("@")[0].lower() if parts_cmd else "addwordsticker"
    raw_arg = parts_cmd[1].strip() if len(parts_cmd) > 1 else ""
    prefer_text = cmd_name in ("addwordtext", "addwordlink")

    rep = getattr(msg, "reply_to_message", None)
    if rep and getattr(rep, "sticker", None) and not prefer_text:
        words = _parse_words_input(raw_arg)
        if not words:
            await msg.reply_text("Usage (replying to a sticker): <code>/addwordsticker word1, word2</code>", parse_mode=HTML)
            return
        st = rep.sticker
        rule = add_word_trigger_rule(
            words,
            kind="sticker",
            file_id=st.file_id,
            file_unique_id=st.file_unique_id,
            label=f"Sticker {st.emoji or ''}".strip(),
        )
        txt, kb = _render_home()
        await msg.reply_text(
            f"✅ <b>Saved Sticker Trigger!</b>\n"
            f"• <b>Words:</b> <code>{html.escape(', '.join(rule['words']))}</code>\n\n" + txt,
            parse_mode=HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
        return

    if "=>" in raw_arg:
        left, right = raw_arg.split("=>", 1)
        words = _parse_words_input(left)
        payload = right.strip()
        if words and payload:
            kind = _classify_text_kind(payload, prefer_text=prefer_text)
            rule = add_word_trigger_rule(
                words,
                kind=kind,
                emoji_text=payload if kind == "emoji" else "",
                reply_text=payload if kind in ("text", "link") else "",
                label=" ".join(payload.split())[:32],
            )
            txt, kb = _render_home()
            k_name = {"emoji": "Emoji", "link": "Link", "text": "Text"}.get(kind, "Text")
            await msg.reply_text(
                f"✅ <b>Saved {k_name} Auto-Reply!</b>\n"
                f"• <b>Words:</b> <code>{html.escape(', '.join(rule['words']))}</code>\n"
                f"• <b>Reply:</b> {html.escape(payload[:220])}\n\n" + txt,
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            return

    # Otherwise launch guided 2-step wizard
    mode = "text" if prefer_text else "sticker"
    context.user_data["wstrig_wizard"] = {"step": "words", "mode": mode}
    hdr = "📝 <b>ADD WORD → TEXT / LINK RULE (Step 1/2)</b>" if mode == "text" else "➕ <b>ADD WORD → STICKER / EMOJI RULE (Step 1/2)</b>"
    ex = "<code>notes, pdf, timetable</code>" if mode == "text" else "<code>chai, coffee, neend</code>"
    await msg.reply_text(
        f"{hdr}\n\n"
        f"Send the trigger <b>word(s) or phrase(s)</b> (separate multiple triggers with commas or new lines).\n"
        f"<i>Example:</i> {ex}",
        parse_mode=HTML,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}home")]]),
    )


async def wstrig_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not _elisha_is_owner(user.id):
        if q:
            await q.answer("🔒 Owner only.", show_alert=True)
        return

    data = q.data or ""
    if not data.startswith(PREFIX):
        return
    parts = data.split(":")
    act = parts[1] if len(parts) > 1 else "home"

    if act == "home":
        context.user_data.pop("wstrig_wizard", None)
        await q.answer()
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "toggle":
        cfg = _load_cfg()
        cfg["enabled"] = not bool(cfg.get("enabled", True))
        _save_cfg(cfg, reason="wstrig_toggle")
        await q.answer(f"Word Auto-Replies {'ON 🟢' if cfg['enabled'] else 'OFF 🔴'}")
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "gltoggle":
        cfg = _load_cfg()
        cfg["auto_group_link_enabled"] = not bool(cfg.get("auto_group_link_enabled", True))
        _save_cfg(cfg, reason="wstrig_glink_toggle")
        await q.answer(f"🔗 Smart Auto Group Link {'ON 🟢' if cfg['auto_group_link_enabled'] else 'OFF 🔴'}")
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "cd":
        cfg = _load_cfg()
        cur = int(cfg.get("cooldown_seconds", 10))
        nxt = _COOLDOWN_CHOICES[(_COOLDOWN_CHOICES.index(cur) + 1) % len(_COOLDOWN_CHOICES)] if cur in _COOLDOWN_CHOICES else 10
        cfg["cooldown_seconds"] = nxt
        _save_cfg(cfg, reason="wstrig_cooldown")
        await q.answer(f"⏱️ Cooldown set to {nxt}s")
        txt, kb = _render_home()
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "add":
        await q.answer()
        context.user_data["wstrig_wizard"] = {"step": "words", "mode": "sticker"}
        await _safe_edit(
            q,
            "➕ <b>ADD WORD → STICKER / EMOJI RULE (Step 1/2)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Send the <b>word(s) or phrase(s)</b> to listen for anywhere inside a sentence.\n\n"
            "• Single word: <code>cat</code>\n"
            "• Multiple words for the same reply: <code>cat, billi, meow</code>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}home")]]),
        )
        raise ApplicationHandlerStop

    if act == "addtxt":
        await q.answer()
        context.user_data["wstrig_wizard"] = {"step": "words", "mode": "text"}
        await _safe_edit(
            q,
            "📝 <b>ADD WORD → TEXT / LINK RULE (Step 1/2)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Send the <b>word(s) or phrase(s)</b> that should trigger your Text or Link reply.\n\n"
            "• Single word: <code>notes</code>\n"
            "• Multiple words: <code>notes, pdf, material, drive</code>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}home")]]),
        )
        raise ApplicationHandlerStop

    if act == "list":
        await q.answer()
        pg = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        txt, kb = _render_list(pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "prev" and len(parts) > 2:
        rid = parts[2]
        cfg = _load_cfg()
        rule = next((r for r in (cfg.get("rules") or []) if str(r.get("id")) == rid), None)
        if not rule:
            await q.answer("Rule not found.", show_alert=True)
            raise ApplicationHandlerStop
        await q.answer("Sending preview...")
        try:
            if rule.get("kind") == "sticker" and rule.get("file_id"):
                await context.bot.send_sticker(chat_id=int(user.id), sticker=rule["file_id"])
            else:
                rtxt = _rule_reply_text(rule)
                if rtxt:
                    await context.bot.send_message(
                        chat_id=int(user.id),
                        text=rtxt,
                        disable_web_page_preview=(rule.get("kind") != "link"),
                    )
        except Exception as exc:
            await context.bot.send_message(chat_id=int(user.id), text=f"⚠️ Preview failed: {str(exc)[:100]}")
        raise ApplicationHandlerStop

    if act == "del" and len(parts) > 2:
        rid = parts[2]
        pg = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        ok = remove_word_trigger_rule(rid)
        await q.answer("🗑️ Rule deleted!" if ok else "Already deleted.")
        txt, kb = _render_list(pg)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop

    if act == "clrall":
        cfg = _load_cfg()
        cfg["rules"] = []
        _save_cfg(cfg, reason="wstrig_clearall")
        await q.answer("🗑️ All rules cleared!", show_alert=True)
        txt, kb = _render_list(0)
        await _safe_edit(q, txt, kb)
        raise ApplicationHandlerStop


async def wstrig_dm_wizard_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or chat.type != "private" or not _elisha_is_owner(user.id):
        return
    wiz = context.user_data.get("wstrig_wizard")
    if not isinstance(wiz, dict):
        return

    step = wiz.get("step")
    mode = str(wiz.get("mode") or "sticker")

    if step == "words":
        raw_t = (msg.text or "").strip()
        if raw_t.lower() in ("cancel", "/cancel"):
            context.user_data.pop("wstrig_wizard", None)
            txt, kb = _render_home()
            await msg.reply_text("Cancelled.\n\n" + txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
            raise ApplicationHandlerStop
        words = _parse_words_input(raw_t)
        if not words:
            await msg.reply_text("⚠️ Please send at least one valid word or phrase (or tap Cancel).")
            raise ApplicationHandlerStop
        context.user_data["wstrig_wizard"] = {"step": "reply_item", "mode": mode, "words": words}
        if mode == "text":
            prompt_txt = (
                "📝 <b>ADD WORD → TEXT / LINK RULE (Step 2/2)</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Trigger Words:</b> <code>{html.escape(', '.join(words))}</code>\n\n"
                "Now send the <b>Text</b>, <b>Link</b>, or <b>Text + Link</b> that ELISHA should reply with!\n"
                "<i>(Multi-line messages &amp; clickable URLs up to 3500 chars supported.)</i>"
            )
        else:
            prompt_txt = (
                "🎭 <b>ADD WORD → STICKER / EMOJI / TEXT RULE (Step 2/2)</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Trigger Words:</b> <code>{html.escape(', '.join(words))}</code>\n\n"
                "Now send the <b>Sticker</b>, <b>Emoji</b>, or <b>Text / Link</b> that ELISHA should reply with!"
            )
        await msg.reply_text(
            prompt_txt,
            parse_mode=HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data=f"{PREFIX}home")]]),
        )
        raise ApplicationHandlerStop

    if step == "reply_item":
        words = list(wiz.get("words") or [])
        if msg.sticker:
            st = msg.sticker
            rule = add_word_trigger_rule(
                words,
                kind="sticker",
                file_id=st.file_id,
                file_unique_id=st.file_unique_id,
                label=f"Sticker {st.emoji or ''}".strip(),
            )
            context.user_data.pop("wstrig_wizard", None)
            txt, kb = _render_home()
            await msg.reply_text(
                f"✅ <b>Sticker Auto-Reply Saved &amp; Synced to Vault!</b>\n"
                f"• <b>Words:</b> <code>{html.escape(', '.join(rule['words']))}</code>\n"
                f"• <b>Reply:</b> 🎭 {html.escape(rule['label'])}\n\n" + txt,
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            raise ApplicationHandlerStop

        raw_t = (msg.text or "").strip()
        if raw_t.lower() in ("cancel", "/cancel"):
            context.user_data.pop("wstrig_wizard", None)
            txt, kb = _render_home()
            await msg.reply_text("Cancelled.\n\n" + txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
            raise ApplicationHandlerStop

        if raw_t:
            kind = _classify_text_kind(raw_t, prefer_text=(mode == "text"))
            rule = add_word_trigger_rule(
                words,
                kind=kind,
                emoji_text=raw_t if kind == "emoji" else "",
                reply_text=raw_t if kind in ("text", "link") else "",
                label=" ".join(raw_t.split())[:32],
            )
            context.user_data.pop("wstrig_wizard", None)
            txt, kb = _render_home()
            k_name = {"emoji": "Emoji", "link": "Link", "text": "Text"}.get(kind, "Text")
            k_icon = _kind_icon(kind)
            await msg.reply_text(
                f"✅ <b>{k_name} Auto-Reply Saved &amp; Synced to Vault!</b>\n"
                f"• <b>Words:</b> <code>{html.escape(', '.join(rule['words']))}</code>\n"
                f"• <b>Reply:</b> {k_icon} {html.escape(raw_t[:260])}\n\n" + txt,
                parse_mode=HTML,
                reply_markup=kb,
                disable_web_page_preview=True,
            )
            raise ApplicationHandlerStop

        await msg.reply_text("⚠️ Please send a <b>Sticker</b>, <b>Emoji</b>, or <b>Text / Link</b>.", parse_mode=HTML)
        raise ApplicationHandlerStop


# ==============================================================================
# ULTRA-FAST GROUP TRIGGER WATCHER + SMART SAME-GROUP LINK ENGINE
# ==============================================================================
async def _send_trigger_reply(bot, chat_id: int, reply_to_id: int, thread_id: int | None, rule: dict[str, Any]) -> None:
    async with _SEND_SEM:
        kw: dict[str, Any] = {
            "chat_id": int(chat_id),
            "reply_to_message_id": int(reply_to_id),
            "allow_sending_without_reply": False,
        }
        if thread_id is not None:
            kw["message_thread_id"] = int(thread_id)
        try:
            kind = str(rule.get("kind") or "text").lower()
            if kind == "sticker" and rule.get("file_id"):
                await bot.send_sticker(sticker=rule["file_id"], **kw)
            else:
                rtxt = _rule_reply_text(rule)
                if not rtxt:
                    return
                _wt_kb = None
                if kind in ("text", "link"):
                    try:
                        from app.services.easy_buttons_pro import build_easy_buttons_markup
                        _wt_kb = build_easy_buttons_markup("word_trigger_reply", chat_id=chat_id, is_group=True)
                    except Exception:
                        _wt_kb = None
                _wt_sent = await bot.send_message(
                    text=rtxt,
                    disable_web_page_preview=(kind != "link"),
                    reply_markup=_wt_kb,
                    **kw,
                )
                if kind in ("text", "link"):
                    try:
                        from app.services.easy_buttons_pro import capture_live_group_card
                        capture_live_group_card("word_trigger_reply", chat_id=int(chat_id), text=rtxt, sent_message=_wt_sent, reply_markup=_wt_kb)
                    except Exception:
                        pass
            rule["hits"] = int(rule.get("hits") or 0) + 1
        except Exception:
            pass


async def _resolve_current_group_link_if_allowed(bot, chat_id: int) -> tuple[str, str] | None:
    """Strictly check ONLY `chat_id`:
    1. Live-verify ELISHA is Admin (or Creator) AND `can_invite_users` (Add Users) is ON.
    2. Fetch ONLY THIS group's link (`@username` -> existing `invite_link` -> `create_chat_invite_link`
       -> `export_chat_invite_link`), never revoking existing links if one already exists!
    Returns `(group_title, invite_url)` or `None` (silent).
    """
    cid = int(chat_id)
    if cid >= 0:
        return None
    try:
        bot_id = int(getattr(bot, "id", 0) or 0)
        if bot_id <= 0:
            me_user = await bot.get_me()
            bot_id = int(getattr(me_user, "id", 0) or 0)
        if bot_id <= 0:
            return None

        member = await bot.get_chat_member(cid, bot_id)
        status = str(getattr(member, "status", "") or "").lower()
        if status == "creator":
            can_invite = True
        elif status == "administrator":
            can_invite = bool(getattr(member, "can_invite_users", False))
        else:
            can_invite = False

        if not can_invite:
            return None

        chat_full = await bot.get_chat(cid)
        # Ironclad guard: confirm returned Chat object is strictly THIS group!
        if int(getattr(chat_full, "id", 0) or 0) != cid:
            return None

        title = str(getattr(chat_full, "title", None) or "This Group").strip()
        link = ""

        uname = str(getattr(chat_full, "username", None) or "").strip().lstrip("@")
        if uname:
            link = f"https://t.me/{uname}"
        else:
            existing = str(getattr(chat_full, "invite_link", None) or "").strip()
            if existing.startswith("https://t.me/") or existing.startswith("http://t.me/"):
                link = existing
            else:
                # Try create_chat_invite_link first (never revokes primary link), fallback to export
                try:
                    created = await bot.create_chat_invite_link(chat_id=cid, name="ELISHA Group Link")
                    cand = str(getattr(created, "invite_link", "") or "").strip()
                    if cand.startswith("https://t.me/") or cand.startswith("http://t.me/"):
                        link = cand
                except Exception:
                    pass
                if not link:
                    with contextlib.suppress(Exception):
                        exp = await bot.export_chat_invite_link(chat_id=cid)
                        cand = str(exp or "").strip()
                        if cand.startswith("https://t.me/") or cand.startswith("http://t.me/"):
                            link = cand

        if not link:
            return None
        return title, link
    except Exception:
        return None


async def _send_smart_group_link_reply(bot, chat_id: int, reply_to_id: int, thread_id: int | None) -> None:
    async with _SEND_SEM:
        res = await _resolve_current_group_link_if_allowed(bot, chat_id)
        if not res:
            return
        title, link = res
        kw: dict[str, Any] = {
            "chat_id": int(chat_id),
            "reply_to_message_id": int(reply_to_id),
            "allow_sending_without_reply": False,
            "parse_mode": HTML,
            "disable_web_page_preview": True,
        }
        if thread_id is not None:
            kw["message_thread_id"] = int(thread_id)
        try:
            await bot.send_message(
                text=(
                    f"🔗 <b>{html.escape(title)}</b>\n"
                    f"👉 {html.escape(link)}"
                ),
                **kw,
            )
            cfg = _load_cfg()
            cfg["auto_group_link_hits"] = int(cfg.get("auto_group_link_hits", 0) or 0) + 1
        except Exception:
            pass


async def handle_word_sticker_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Group watcher:
    1) Custom Word -> Sticker / Emoji / Text / Link triggers (Owner 100% exempt, per-rule cooldown).
    2) Smart Same-Group Link Auto-Reply (checks ONLY current group, requires Admin + Add Users ON).
    """
    if update is None or getattr(update, "edited_message", None) is not None:
        return
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not msg or not chat or not user or chat.type not in ("group", "supergroup"):
        return
    if user.is_bot:
        return

    text_val = (getattr(msg, "text", None) or getattr(msg, "caption", None) or "").strip()
    if not text_val or text_val.startswith("/"):
        return

    cfg = _load_cfg()
    cid = int(chat.id)
    now = time.monotonic()
    thread_id = getattr(msg, "message_thread_id", None) if getattr(msg, "is_topic_message", False) else None
    is_owner = _elisha_is_owner(user.id)

    # ── 1. Custom Word -> Sticker / Emoji / Text / Link Rules (Owner 100% Exempt!) ──
    if (not is_owner) and cfg.get("enabled", True) and _COMPILED_RULES:
        matched = find_matching_rule(text_val)
        if matched is not None:
            rid = str(matched.get("id") or "")
            cd_sec = float(cfg.get("cooldown_seconds", 10) or 10)
            ckey = (cid, rid)
            if (now - _COOLDOWN_MAP.get(ckey, 0.0)) >= cd_sec:
                _COOLDOWN_MAP[ckey] = now
                if len(_COOLDOWN_MAP) > 1000:
                    cutoff = now - 300.0
                    for k in [kk for kk, v in _COOLDOWN_MAP.items() if v < cutoff]:
                        _COOLDOWN_MAP.pop(k, None)
                try:
                    context.application.create_task(
                        _send_trigger_reply(context.bot, cid, int(msg.message_id), thread_id, matched),
                        update=update,
                        name=f"wstrig-send-{cid}-{msg.message_id}",
                    )
                except Exception:
                    asyncio.create_task(_send_trigger_reply(context.bot, cid, int(msg.message_id), thread_id, matched))
            return

    # ── 2. Smart Same-Group Link Auto-Reply (Strictly THIS Group · Needs Admin + Add Users!) ──
    if cfg.get("auto_group_link_enabled", True) and is_group_link_request(text_val):
        gl_cd = max(15.0, float(cfg.get("cooldown_seconds", 10) or 10))
        if (now - _GROUP_LINK_CD_MAP.get(cid, 0.0)) < gl_cd:
            return
        _GROUP_LINK_CD_MAP[cid] = now
        if len(_GROUP_LINK_CD_MAP) > 500:
            cutoff = now - 600.0
            for k in [kk for kk, v in _GROUP_LINK_CD_MAP.items() if v < cutoff]:
                _GROUP_LINK_CD_MAP.pop(k, None)
        try:
            context.application.create_task(
                _send_smart_group_link_reply(context.bot, cid, int(msg.message_id), thread_id),
                update=update,
                name=f"wstrig-glink-{cid}-{msg.message_id}",
            )
        except Exception:
            asyncio.create_task(_send_smart_group_link_reply(context.bot, cid, int(msg.message_id), thread_id))


def _pick_free_group(application, preferred: int) -> int:
    existing = getattr(application, "handlers", {}) or {}
    g = int(preferred)
    while g in existing:
        g -= 1
    return g


def register_word_sticker_triggers(application) -> None:
    global _GROUP_HANDLER_GRP, _UI_HANDLER_GRP
    _load_cfg()
    ui_grp = _pick_free_group(application, preferred=-63)
    grp_watch = _pick_free_group(application, preferred=-192)
    _UI_HANDLER_GRP = ui_grp
    _GROUP_HANDLER_GRP = grp_watch

    application.add_handler(CommandHandler(["wordsticker", "wstrigger"], wordsticker_command), group=ui_grp)
    application.add_handler(
        CommandHandler(["addwordsticker", "addwordtext", "addwordlink"], addwordsticker_command),
        group=ui_grp,
    )
    application.add_handler(CallbackQueryHandler(wstrig_callback, pattern=rf"^{re.escape(PREFIX)}"), group=ui_grp)
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & (filters.TEXT | filters.Sticker.ALL)
            & ~filters.COMMAND
            & filters.User(_elisha_get_owner_ids()),
            wstrig_dm_wizard_input,
        ),
        group=ui_grp,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (filters.TEXT | filters.CAPTION) & ~filters.COMMAND,
            handle_word_sticker_group_message,
        ),
        group=grp_watch,
    )
    print(
        f"✅ ELISHA Word->Sticker/Text/Link + Smart Group Link v115 registered "
        f"(watch_grp={grp_watch}, ui_grp={ui_grp}, rules={len(_COMPILED_RULES)})",
        flush=True,
    )

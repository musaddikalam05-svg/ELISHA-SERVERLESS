# -*- coding: utf-8 -*-
"""ELISHA Global Premium Bot Look Engine (v102.3 — Smart 4-Color Buttons + Smart Quotes).

Fixes from v102.0:
1. TRUE 4-Color Smart Buttons (strips legacy forced `style="primary"` at `InlineKeyboardButton.to_dict()`!):
   - Transparent Normal (`None`) -> Back, Dashboard, Home, Refresh, neutral menu tiles (`Study Tracker`,
     `Leave Messages`, `Sticker Delete Mode`, `Auto Deletion`, `Warnings`, `General`, `Punishment`, `Duration`)
   - Success (`"success"`)       -> ON states (`🟢`, `· ON`), Allow, Save, Approve, Confirm, Unmute, Unban, Enable
   - Primary (`"primary"`)       -> Featured CTAs (`✨ Premium`, `🎛 Link Types`, `🚀 Open/Send`, `🎓 Study Safe`,
     `🧪 Preview`, `✏️ Edit`, `➕ Add`, `WebApp` launchers, `👑 Studio`)
   - Danger (`"danger"`)         -> Cancel, Stop, Close, OFF states (`🔴`, `· OFF`), Delete action, Ban, Kick, Mute, Clear, Reset
2. SMART Blockquotes (NO MORE expandable quotes everywhere!):
   - Keeps Title + Group ID / Subtitle cleanly ABOVE the quote (never dumps `-100...` + divider inside a collapsed box!)
   - Short & Medium cards (dashboards, settings, alerts, status) ALWAYS use open `<blockquote>` (100% readable immediately!)
   - `<blockquote expandable>` is ONLY used for truly huge walls of text (`>= 18` body lines OR `>= 950` visible chars)
     and NEVER on dashboards/settings/status cards!
   - Never prepends extra emoji when header already has an emoji or `<tg-emoji>`.
"""
from __future__ import annotations

import asyncio
import contextvars
import functools
import html
import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, filters

from app.config.owners import is_owner_user

logger = logging.getLogger("elisha.premium_ui_v102")

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT_DIR / "app" / "data" / "premium_ui_v102_config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "enabled": True,
    "quotes_enabled": True,
    "expandable_long_quotes": True,
    "buttons_4color_enabled": True,
    "button_emojis_enabled": True,
    "emoji_polish_enabled": True,
}

_CFG_CACHE: dict[str, Any] | None = None
_BYPASS_STYLE_CV: contextvars.ContextVar[bool] = contextvars.ContextVar("_elisha_pui_bypass", default=False)
_WRAPPED_CLASSES: set[type] = set()
_BTN_TODICT_WRAPPED = False


# ==============================================================================
# CONFIG PERSISTENCE (0ms RAM CACHE + ATOMIC JSON WRITE + CLOUD SYNC)
# ==============================================================================

def _load_cfg() -> dict[str, Any]:
    global _CFG_CACHE
    if _CFG_CACHE is not None:
        return _CFG_CACHE
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    _CFG_CACHE = cfg
    return cfg


def _save_cfg(cfg: dict[str, Any]) -> None:
    global _CFG_CACHE
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, DATA_PATH_OR(CONFIG_PATH))
    _CFG_CACHE = cfg
    try:
        import sync_state as _ss
        if hasattr(_ss, "request_instant_sync"):
            _ss.request_instant_sync("premium_ui_v102")
    except Exception:
        pass


def DATA_PATH_OR(p: Path) -> Path:
    return p


def get_premium_ui_config() -> dict[str, Any]:
    return dict(_load_cfg())


def update_premium_ui_config(**kwargs: Any) -> dict[str, Any]:
    cfg = dict(_load_cfg())
    cfg.update(kwargs)
    _save_cfg(cfg)
    return cfg


# ==============================================================================
# SMART BALANCED 4-COLOR BUTTON CLASSIFIER (v102.3)
# Semantic 4-Style Harmony:
#   - Transparent Normal (`None`) : Back, Dashboard, Home, Refresh, Switch, Pagination,
#                                   Config cyclers (Punishment/Duration/Scope/Limit), subtle menu items
#   - Success (`"success"`)       : ON states, Allow, Save, Approve, Unmute, Unban, Enable,
#                                   Positive/Community/Growth hubs (Study Tracker, Welcome, Checks & Bio, Permissions, Abhiyaan)
#   - Primary (`"primary"`)       : Key interactive CTAs & Studios (Quiz/Polls, AI, Link Types, Premium,
#                                   More Settings, Media, Commands, Triggers, Yakeen/NRTS batches, WebApp, Next, Preview, Edit)
#   - Danger (`"danger"`)         : OFF states, Cancel, Stop, Close, Delete/Clear/Reset, Ban/Kick/Mute,
#                                   Restriction/Block/Filter hubs (Banned Words, Blocks, Sticker Ban, Text Filter, @Admin, Moderation)
# ==============================================================================

_RE_QUIZ_OR_PAGE = re.compile(r"^(?:\(?[A-D1-4]\)?[.)]?|•?\s*\d+\s*/\s*\d+\s*•?)$", re.I)

# Always Transparent Normal (Navigation, Pagination, Refresh, Subtle Config Cyclers)
_RE_ALWAYS_TRANSPARENT = re.compile(
    r"(?i)(?:"
    r"◀️|⬅️|🏠|🔄|🔁|↺|↩️|"
    r"\b(?:back|prev|previous|dashboard|home|refresh|switch\s+group|default|skip|"
    r"all\s+groups|main\s+menu|muted\s+topics|pacing|vibe\s+preset|emoji\s+palette|"
    r"settings\s*&\s*utility|exam\s+target|leave\s+messages?|auto\s+delet(?:ion|e)|"
    r"warnings?\s*[·•x×]|general\s*[·•x×]|alphabets?|message\s+length|tag\s+limit|"
    r"forwards?|topic|log\s+channel|history|details|status|info)\b|"
    r"\b(?:punishment|duration|scope|mode|audience|delay|engine|chance)\s*:|"
    r"\blimit\s*\("
    r")"
)

# Explicit ON / OFF state markers
_RE_STATE_ON = re.compile(r"(?i)(?:🟢|(?:^|[:·•\s])on(?:\s*[·•\d]|$))")
_RE_STATE_OFF = re.compile(r"(?i)(?:🔴|(?:^|[:·•\s])off(?:\s*[·•\d]|$))")

# Danger (Red): Cancel, Stop, Close, OFF, Destructive actions & Restriction/Block/Alert hubs
_RE_DANGER = re.compile(
    r"(?i)(?:"
    r"🛑|❌|✖️|🗑️|🗑|🔨|👢|⛔|"
    r"\b(?:cancel|stop|close|turn\s+off|disable|ban\s+all|yes,?\s*delete|"
    r"delete\s+(?:story|all|now|user|msg|messages?)|deleting\s+messages?|"
    r"sticker\s+delete\s+mode|sticker\s+ban|banned\s+words?|text\s+filter|"
    r"blocks?|moderation|remove|clear\s+\w+|reset\s+\w+|revoke|reject|"
    r"demote|unapprove|leave\s+group|pause\s+\w+)\b|"
    r"@admin\b|"
    r"^(?:mute|ban|kick|warn|clear|reset|delete|stop|cancel|close)$"
    r")"
)

# Success (Green): Positive actions, Confirm/Save/Approve/Unmute & Growth/Protection-Check/Hero hubs
_RE_SUCCESS = re.compile(
    r"(?i)(?:"
    r"✅|💾|🔓|"
    r"\b(?:turn\s+on|enable|allow\s+all|approve|unmute|unban|unblock|unwarn|"
    r"activate|confirm|save|done|accept|verify|restore|grant|claim|send\s+to|"
    r"study\s+tracker|welcome\s+messages?|engagement|checks\s*&\s*bio\s*link|"
    r"permissions?|members?\s+management|abhiyaan)\b|"
    r"^(?:yes|allow|save|approve|unmute|unban|enable|done)$"
    r")"
)

# Primary (Blue): Interactive Studios, AI, Quizzes, Link Types, Batches, WebApp & Action CTAs
_RE_PRIMARY = re.compile(
    r"(?i)(?:"
    r"🚀|🎛|🧪|👑|✨|"
    r"\b(?:link\s+types|bio\s+link\s+types|study\s+safe|live\s+4-?color|preview|"
    r"premium|animated\s+burst|animated\s+reactions|more\s+settings|anti-?spam|"
    r"quiz\s*&\s*polls?|syllabus\s+lookups?|chatty\s+ai|tagging\s*&\s*broadcast|"
    r"media|channel\s+posts?|personal\s+commands?|magic\s+triggers?|"
    r"yakeen|nrts|rts|neet|jee|ncert|physics|chemistry|botany|zoology|"
    r"broadcast|send\s+day|open\s+|launch\s+|upgrade|practice\s+pass|get\s+the\s+pass|"
    r"upload\s+|add\s+|edit\s+|rename\s+|regen\s+|promote|manage\s+|schedule|"
    r"shuru\s+se\s+dekhe|watch\s+from\s+start|must\s+join\s+channel)\b|"
    r"^next\b|⏭️|➡️"
    r")"
)


def classify_button_style(btn: Any) -> str | None:
    """Smartly classify ANY inline button into a rich, balanced 4-color palette:
    - None       : Transparent Normal (Back, Dashboard, Refresh, Switch, Config cyclers, subtle options)
    - "success"  : Green (ON, Allow, Save, Approve, Unmute, Study Tracker, Welcome, Checks & Bio, Permissions)
    - "primary"  : Blue  (Quiz, AI, Link Types, Premium, More Settings, Media, Commands, Yakeen/NRTS, WebApp, CTAs)
    - "danger"   : Red   (OFF, Cancel, Stop, Close, Delete, Ban, Kick, Mute, Banned Words, Blocks, Text Filter, @Admin)
    """
    text = str(getattr(btn, "text", "") or "").strip()
    if not text:
        return None
    cb = str(getattr(btn, "callback_data", "") or "").strip().lower()

    # 1. Explicit live demo preview buttons
    if cb.startswith("pui:demo:"):
        tag = cb.rsplit(":", 1)[-1]
        return tag if tag in ("success", "primary", "danger") else None

    # 2. Quiz A/B/C/D options, pagination, noop -> Transparent Normal
    if _RE_QUIZ_OR_PAGE.match(text) or cb.endswith(":noop") or cb in ("noop", "ocm:noop", "srx:noop"):
        return None

    # 3. Link Types 20-category panel & presets
    if cb.startswith("ltr:open:") or cb in ("pui:open", "arx:open"):
        return "primary"
    if cb.startswith("ltr:tog:"):
        return "success" if text.startswith("✅") else None
    if cb.startswith("ltr:pre:"):
        if cb.endswith(":allow_all"):
            return "success"
        if cb.endswith(":ban_all"):
            return "danger"
        if cb.endswith(":study_safe"):
            return "primary"
        return None  # Default -> Transparent Normal

    # 4. Explicit ON / OFF state toggles (highest clarity!)
    if _RE_STATE_OFF.search(text):
        return "danger"
    if _RE_STATE_ON.search(text):
        return "success"
    if text.startswith(("⚪", "▫️")):
        return None

    # 5. Always Transparent Normal (Navigation: Back/Dashboard/Home/Refresh/Switch, Config cyclers, subtle items)
    if _RE_ALWAYS_TRANSPARENT.search(text):
        if not re.search(r"(?i)\b(?:turn\s+on|turn\s+off|enable\s+all|disable\s+all|allow\s+all|ban\s+all|yes,?\s*delete|delete\s+story|reset\s+stats|clear\s+words|stop\s+broadcast|cancel|close)\b", text):
            return None

    # 6. Danger (Red): Cancel, Stop, Close, Destructive actions & Block/Filter/Ban hubs
    if _RE_DANGER.search(text):
        return "danger"

    # 7. Success (Green): Positive actions, Save, Approve, Unmute, Growth/Checks/Permissions/Abhiyaan
    if _RE_SUCCESS.search(text):
        return "success"

    # 8. WebApp launchers -> Primary Blue
    if getattr(btn, "web_app", None) is not None:
        return "primary"

    # 9. Primary (Blue): Interactive Studios, Quizzes, Batches, CTAs, Media, Commands
    if _RE_PRIMARY.search(text):
        return "primary"

    # 10. URL buttons (links) -> Primary Blue
    if getattr(btn, "url", None):
        return "primary"

    # 11. Everything else -> Transparent Normal (style=None)
    return None


# ==============================================================================
# SMART 1-EMOJI-PER-BUTTON ENGINE (v102.3)
# Adds ONE context-accurate emoji to any button lacking a leading emoji or custom icon.
# Never duplicates emojis, never touches A/B/C/D quiz options or 1/5 pagination counters.
# ==============================================================================

_BTN_HAS_LEADING_EMOJI_RE = re.compile(
    r"^\s*(?:"
    r"[\U0001F1E6-\U0001F1FF]{2}|"            # Flag emojis
    r"[0-9#*]\ufe0f?\u20e3|"                 # Keycap emojis
    r"[\U0001F300-\U0001FAFF]|"              # Main emoji block
    r"[\u2300-\u23FF]|"                      # Technical symbols (⏰ ⏱️ ⏩ ⏭️ etc.)
    r"[\u2600-\u27BF]|"                      # Misc symbols & Dingbats (⚡ ✨ ✅ ❌ ✖️ ⚙️ ⚠️ ☀️ ❤️ ✏️ etc.)
    r"[\u2B00-\u2BFF]|"                      # Arrows & stars (⬅️ ➡️ ⭐ etc.)
    r"[\u25A0-\u25FF]|"                      # Geometric shapes (◀️ ▶️ ▫️ ▪️ etc.)
    r"[\u2190-\u21FF]|"                      # Arrows (↩️ ↪️ ↺ etc.)
    r"[☰☷≡•]"                               # Menu/trigram symbols
    r")"
)

# Ordered specific-to-general semantic emoji rules for buttons
_SMART_BTN_EMOJI_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    # Study Batches & NEET/JEE Exams
    (re.compile(r"(?i)\b(?:abhiyaan|700\+|topper|rank|leaderboard|richest)\b"), "🏆"),
    (re.compile(r"(?i)\b(?:yakeen)\b"), "🎯"),
    (re.compile(r"(?i)\b(?:nrts|rts|mock|cbt|test\s*series|exam\s*target)\b"), "📝"),
    (re.compile(r"(?i)\b(?:syllabus|ncert|notes|formula|chapter|book|library|pdf)\b"), "📚"),
    (re.compile(r"(?i)\b(?:physics)\b"), "⚛️"),
    (re.compile(r"(?i)\b(?:chem(?:istry)?|organic|inorganic)\b"), "🧪"),
    (re.compile(r"(?i)\b(?:botany|plant)\b"), "🌿"),
    (re.compile(r"(?i)\b(?:zoology|bio(?:logy)?)\b"), "🧬"),
    (re.compile(r"(?i)\b(?:math(?:s|ematics)?)\b"), "📐"),
    (re.compile(r"(?i)\b(?:flashcard|flash\s*quiz|quick\s*fire)\b"), "⚡"),
    (re.compile(r"(?i)\b(?:study\s*tracker|progress|stats|analytics|score|accuracy)\b"), "📈"),
    (re.compile(r"(?i)\b(?:quiz|poll|question|qotd|practice|mcq|drip)\b"), "📊"),
    (re.compile(r"(?i)\b(?:academy|mini\s*app|study\s*safe)\b"), "🎓"),
    # Navigation & Flow
    (re.compile(r"(?i)\b(?:back|return)\b"), "◀️"),
    (re.compile(r"(?i)\b(?:prev|previous)\b"), "⬅️"),
    (re.compile(r"(?i)\b(?:next|continue|forward)\b"), "➡️"),
    (re.compile(r"(?i)\b(?:dashboard|home|main\s*menu)\b"), "🏠"),
    (re.compile(r"(?i)\b(?:refresh|reload|sync|switch)\b"), "🔄"),
    (re.compile(r"(?i)\b(?:default|reset|restore)\b"), "↺"),
    # Moderation, Anti-Spam & Security
    (re.compile(r"(?i)\b(?:emergency\s*mute|total\s*silence|silence)\b"), "🚨"),
    (re.compile(r"(?i)\b(?:night\s*mode)\b"), "🌙"),
    (re.compile(r"(?i)\b(?:class\s*mode|day\s*mode)\b"), "☀️"),
    (re.compile(r"(?i)\b(?:bio\s*link|checks)\b"), "🧬"),
    (re.compile(r"(?i)\b(?:link\s*types|link\s*restrict|scam\s*link|links?)\b"), "🔗"),
    (re.compile(r"(?i)\b(?:flood|anti-?spam|shield|guard|protect|captcha)\b"), "🛡️"),
    (re.compile(r"(?i)\b(?:qr\s*code)\b"), "⬛"),
    (re.compile(r"(?i)\b(?:banned\s*words?|profanity|bad\s*words?|adult|text\s*filter)\b"), "🚫"),
    (re.compile(r"(?i)\b(?:unmute|unban|unblock|unwarn|unlock)\b"), "🔓"),
    (re.compile(r"(?i)\b(?:mute)\b"), "🔇"),
    (re.compile(r"(?i)\b(?:ban|block)\b"), "🔨"),
    (re.compile(r"(?i)\b(?:kick)\b"), "👢"),
    (re.compile(r"(?i)\b(?:warn)\b"), "⚠️"),
    (re.compile(r"(?i)\b(?:approve|verify|allow)\b"), "✅"),
    (re.compile(r"(?i)\b(?:moderation|admin|promote|demote)\b"), "🛡️"),
    (re.compile(r"(?i)\b(?:punishment|penalty)\b"), "⚖️"),
    (re.compile(r"(?i)\b(?:duration|timer|time|schedule|countdown|delay|cooldown|pacing)\b"), "⏱️"),
    # Actions: Save / Cancel / Delete / Edit / Add / Send
    (re.compile(r"(?i)\b(?:cancel|close|reject|no)\b"), "❌"),
    (re.compile(r"(?i)\b(?:stop|pause)\b"), "🛑"),
    (re.compile(r"(?i)\b(?:delete|deleting|remove|clear|trash|clean|wipe)\b"), "🗑️"),
    (re.compile(r"(?i)\b(?:save|confirm|done|accept|yes|apply)\b"), "✅"),
    (re.compile(r"(?i)\b(?:edit|rename|custom|customize)\b"), "✏️"),
    (re.compile(r"(?i)\b(?:add|create|new)\b"), "➕"),
    (re.compile(r"(?i)\b(?:upload|import)\b"), "📤"),
    (re.compile(r"(?i)\b(?:download|export|backup)\b"), "📥"),
    (re.compile(r"(?i)\b(?:send|broadcast|blast|launch|start|play|watch)\b"), "🚀"),
    (re.compile(r"(?i)\b(?:preview|view|inspect|show|see|check|find|search|lookup)\b"), "👀"),
    # Platforms & Link Categories
    (re.compile(r"(?i)\b(?:youtube)\b"), "▶️"),
    (re.compile(r"(?i)\b(?:instagram|photo|image|media)\b"), "🖼️"),
    (re.compile(r"(?i)\b(?:facebook|whatsapp|twitter|discord|tiktok|snap|linkedin|reddit|social)\b"), "🌐"),
    (re.compile(r"(?i)\b(?:telegram|tg\s*group|tg\s*bot|same\s*group|channel|group)\b"), "✈️"),
    (re.compile(r"(?i)\b(?:google|drive|github|website|url|domain)\b"), "🌐"),
    # Features, AI, Creative & Settings
    (re.compile(r"(?i)\b(?:elisha|ai|chatty|bot|engine|smart|doubt)\b"), "🤖"),
    (re.compile(r"(?i)\b(?:welcome)\b"), "👋"),
    (re.compile(r"(?i)\b(?:leave|bye)\b"), "🚪"),
    (re.compile(r"(?i)\b(?:sticker|pack|emoji|reaction|burst|vibe|magic)\b"), "✨"),
    (re.compile(r"(?i)\b(?:video|reel|story|day\s*\d+)\b"), "🎬"),
    (re.compile(r"(?i)\b(?:voice|audio|sound)\b"), "🎙️"),
    (re.compile(r"(?i)\b(?:font|alphabet|text|caption|quote)\b"), "🔤"),
    (re.compile(r"(?i)\b(?:whisper|secret|burn)\b"), "🕵️"),
    (re.compile(r"(?i)\b(?:premium|pro|pass|vip|crown|owner)\b"), "👑"),
    (re.compile(r"(?i)\b(?:store|shop|buy|pay|stars|coupon)\b"), "🛍️"),
    (re.compile(r"(?i)\b(?:member|user|profile|audience|engagement|tag|mention)\b"), "👥"),
    (re.compile(r"(?i)\b(?:permission|access|scope|role)\b"), "🔑"),
    (re.compile(r"(?i)\b(?:topic|forum|thread)\b"), "📌"),
    (re.compile(r"(?i)\b(?:log|history|report|inbox|dm)\b"), "📋"),
    (re.compile(r"(?i)\b(?:setting|config|utility|control|general|menu|option|studio|panel)\b"), "⚙️"),
    (re.compile(r"(?i)\b(?:help|guide|support|info|about)\b"), "ℹ️"),
)


def pick_smart_button_emoji(text: str, *, style: str | None = None, is_url: bool = False, is_webapp: bool = False) -> str:
    """Pick 1 contextually relevant emoji for a button label without leading emoji."""
    s = str(text or "").strip()
    if is_webapp:
        return "🚀"
    for pat, emo in _SMART_BTN_EMOJI_RULES:
        if pat.search(s):
            return emo
    if is_url:
        return "🔗"
    if style == "success":
        return "✅"
    if style == "danger":
        return "🔴"
    if style == "primary":
        return "✨"
    return "🔹"


def decorate_button_text_with_emoji(
    text: str,
    *,
    has_custom_icon: bool = False,
    style: str | None = None,
    is_url: bool = False,
    is_webapp: bool = False,
) -> str:
    """Add 1 smart emoji prefix ONLY if button lacks a leading emoji / custom icon and isn't a raw counter/option."""
    if not text or has_custom_icon:
        return text
    s = text.strip()
    if len(s) <= 1 or len(s) > 58:
        return text
    if _RE_QUIZ_OR_PAGE.match(s):
        return text
    if re.fullmatch(r"[\d\s.,:%+-/×x]+", s):
        return text
    if _BTN_HAS_LEADING_EMOJI_RE.match(s):
        return text
    emo = pick_smart_button_emoji(s, style=style, is_url=is_url, is_webapp=is_webapp)
    return f"{emo} {s}"


def install_button_todict_enforcer() -> None:
    """Wrap `InlineKeyboardButton.to_dict` so ALL 4 styles (including Transparent `style=None`)
    are enforced cleanly at JSON serialization time — even overriding older `style="primary"` patches!
    """
    global _BTN_TODICT_WRAPPED
    if _BTN_TODICT_WRAPPED:
        return
    orig_to_dict = getattr(InlineKeyboardButton, "to_dict", None)
    if orig_to_dict is None or getattr(orig_to_dict, "_elisha_pui102_1", False):
        _BTN_TODICT_WRAPPED = True
        return

    @functools.wraps(orig_to_dict)
    def _styled_to_dict(self, *args, **kwargs):
        d = orig_to_dict(self, *args, **kwargs)
        if not isinstance(d, dict) or _BYPASS_STYLE_CV.get():
            return d
        cfg = _load_cfg()
        if not cfg.get("enabled", True):
            return d
        st = None
        try:
            st = classify_button_style(self)
            if cfg.get("buttons_4color_enabled", True):
                if st in ("primary", "success", "danger"):
                    d["style"] = st
                else:
                    # Strip any legacy forced `"primary"` so Telegram renders true Transparent Normal!
                    d.pop("style", None)
            if cfg.get("button_emojis_enabled", True) and isinstance(d.get("text"), str):
                has_custom_ico = bool(d.get("icon_custom_emoji_id") or getattr(self, "icon_custom_emoji_id", None))
                d["text"] = decorate_button_text_with_emoji(
                    d["text"],
                    has_custom_icon=has_custom_ico,
                    style=st,
                    is_url=bool(d.get("url") or getattr(self, "url", None)),
                    is_webapp=bool(d.get("web_app") or getattr(self, "web_app", None)),
                )
        except Exception:
            pass
        return d

    _styled_to_dict._elisha_pui102_1 = True  # type: ignore[attr-defined]
    InlineKeyboardButton.to_dict = _styled_to_dict  # type: ignore[method-assign]
    _BTN_TODICT_WRAPPED = True


# ==============================================================================
# SMART PREMIUM BLOCKQUOTE & EMOJI FORMATTER (NO EXPANDABLE SPAM!)
# ==============================================================================

_TG_HTML_TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)(?:\s[^<>]*)?>")
_DIVIDER_RE = re.compile(r"^[\s━─═\-_*•·.=▬]+$")
_LEADING_EMOJI_RE = re.compile(r"^(?:<[^>]+>\s*)*[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_SKIP_RAW_RE = re.compile(r"(?i)^(?:/vsimport\s|https?://\S+$|\{[\s\S]*\}$|\[[\s\S]*\]$)")

# Cards that should NEVER collapse into `<blockquote expandable>` (dashboards, settings, status, alerts)
_NEVER_EXPANDABLE_RE = re.compile(
    r"(?i)(?:protections?\s+active|settings|anti-?spam|dashboard|link\s+restrictions|"
    r"banned\s+words|flood\s+protection|bio\s+link|checks\s*&|member\s+permissions|"
    r"moderation|warning\s+status|video\s+story|premium\s+bot\s+look|animated\s+big\s+reactions|"
    r"smart\s+ai\s+reactions|group\s+status)"
)

_HEADER_EMOJI_HINTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\b(?:error|failed|invalid|denied|blocked|forbidden)\b"), "⚠️"),
    (re.compile(r"(?i)\b(?:success|saved|updated|completed|done|ready|synced|enabled)\b"), "✅"),
    (re.compile(r"(?i)\b(?:setting|config|control|panel|dashboard|studio|menu)\b"), "⚙️"),
    (re.compile(r"(?i)\b(?:security|guard|shield|anti-?spam|mute|ban|warn|protect|approve)\b"), "🛡️"),
    (re.compile(r"(?i)\b(?:quiz|neet|jee|study|ncert|book|pdf|syllabus|rank|leaderboard|score)\b"), "📚"),
    (re.compile(r"(?i)\b(?:video|reel|story|voice|sticker|font)\b"), "✨"),
)


def is_html_balanced(fragment: str) -> bool:
    stack: list[str] = []
    for m in _TG_HTML_TAG_RE.finditer(fragment):
        is_close = bool(m.group(1))
        tag = m.group(2).lower()
        if tag in ("br", "hr"):
            continue
        if not is_close:
            stack.append(tag)
        else:
            if not stack or stack[-1] != tag:
                return False
            stack.pop()
    return len(stack) == 0


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").strip()


def _polish_header_emoji(header_line: str) -> str:
    if not header_line:
        return header_line
    # Never prepend emoji if header already has a Telegram custom emoji or standard emoji!
    if "<tg-emoji" in header_line[:90] or _LEADING_EMOJI_RE.search(header_line):
        return header_line
    plain = _strip_tags(header_line)
    if len(plain) < 3:
        return header_line
    for pat, emo in _HEADER_EMOJI_HINTS:
        if pat.search(plain):
            return f"{emo} {header_line}"
    return f"✨ {header_line}"


def _should_be_expandable(full_plain: str, body_lines: list[str], body_plain_len: int, allow_expandable: bool) -> bool:
    """Use `<blockquote expandable>` ONLY on genuinely huge walls of text, NEVER on dashboards/settings!"""
    if not allow_expandable:
        return False
    if _NEVER_EXPANDABLE_RE.search(full_plain[:360]):
        return False
    non_empty_body = [ln for ln in body_lines if ln.strip()]
    return (len(non_empty_body) >= 18) or (body_plain_len >= 950)


def _find_header_split_idx(lines: list[str]) -> int:
    """Keep Title + optional Group ID / italic breadcrumb + optional divider ABOVE the quote!"""
    # If there is an explicit divider within lines 1..4, split RIGHT AFTER that divider!
    for i in range(1, min(len(lines), 5)):
        if _DIVIDER_RE.match(lines[i]):
            return i + 1
    # Otherwise keep Line 0 + optional italic subtitle or pure numeric group ID line
    idx = 1
    while idx < min(len(lines), 3):
        ln = lines[idx].strip()
        plain = _strip_tags(ln)
        if (ln.startswith("<i>") and ln.endswith("</i>")) or re.fullmatch(r"-?\d{5,15}", plain):
            idx += 1
        else:
            break
    return idx


def format_premium_quote_text(
    text: str,
    parse_mode: Any,
    *,
    is_caption: bool = False,
    has_entities: bool = False,
    quotes_enabled: bool = True,
    expandable_long: bool = True,
    emoji_polish: bool = True,
) -> tuple[str, Any]:
    """Upgrade messages into clean open `<blockquote>` cards (and `<blockquote expandable>` ONLY on huge text!)."""
    if not text or not isinstance(text, str) or has_entities or not quotes_enabled:
        return text, parse_mode

    pm_str = str(getattr(parse_mode, "value", parse_mode) or "").strip().lower()
    if pm_str and pm_str != "html":
        return text, parse_mode

    stripped = text.strip()
    if not stripped or _SKIP_RAW_RE.match(stripped):
        return text, parse_mode

    low = stripped.lower()
    if "<blockquote" in low or "<pre" in low:
        return text, parse_mode

    max_limit = 1010 if is_caption else 4040
    if len(stripped) > (max_limit - 40):
        return text, parse_mode

    # Plain text (parse_mode=None) -> safe escaped HTML
    if pm_str == "":
        raw_lines = stripped.splitlines()
        non_empty = [ln for ln in raw_lines if ln.strip()]
        if len(non_empty) < 3 or len(stripped) < 60:
            return text, parse_mode
        escaped_lines = [html.escape(ln) for ln in raw_lines]
        split_idx = _find_header_split_idx(escaped_lines)
        header_lines = list(escaped_lines[:split_idx])
        while header_lines and _DIVIDER_RE.match(header_lines[-1]):
            header_lines.pop()
        if not header_lines:
            return text, parse_mode
        h0 = header_lines[0].strip()
        if emoji_polish:
            h0 = _polish_header_emoji(h0)
        header_lines[0] = f"<b>{h0}</b>"

        body_lines = list(escaped_lines[split_idx:])
        while body_lines and (not body_lines[0].strip() or _DIVIDER_RE.match(body_lines[0])):
            body_lines.pop(0)
        body_html = "\n".join(body_lines).strip()
        if not body_html or len(body_html) < 20:
            return text, parse_mode
        use_exp = _should_be_expandable(stripped, body_lines, len(body_html), expandable_long)
        q_open = "<blockquote expandable>" if use_exp else "<blockquote>"
        out = "\n".join(header_lines).strip() + f"\n{q_open}{body_html}</blockquote>"
        if len(out) <= max_limit and is_html_balanced(out):
            return out, "HTML"
        return text, parse_mode

    # HTML mode
    if not is_html_balanced(stripped):
        return text, parse_mode

    lines = stripped.splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    plain_full = _strip_tags(stripped)
    if len(non_empty) < 3 or len(plain_full) < 60:
        return text, parse_mode

    split_idx = _find_header_split_idx(lines)
    header_lines = list(lines[:split_idx])
    # Drop trailing pure divider line before quote so the quote's left accent bar replaces the redundant line cleanly
    while header_lines and (not header_lines[-1].strip() or _DIVIDER_RE.match(header_lines[-1])):
        header_lines.pop()

    body_lines = list(lines[split_idx:])
    while body_lines and (not body_lines[0].strip() or _DIVIDER_RE.match(body_lines[0])):
        body_lines.pop(0)

    if not header_lines or not body_lines:
        return text, parse_mode

    if emoji_polish:
        header_lines[0] = _polish_header_emoji(header_lines[0])

    header_part = "\n".join(header_lines).strip()
    body_part = "\n".join(body_lines).strip()
    body_plain = _strip_tags(body_part)
    if len(body_plain) < 18 or _DIVIDER_RE.match(body_plain):
        return text, parse_mode

    if not is_html_balanced(header_part) or not is_html_balanced(body_part):
        return text, parse_mode

    use_exp = _should_be_expandable(plain_full, body_lines, len(body_plain), expandable_long)
    q_open = "<blockquote expandable>" if use_exp else "<blockquote>"
    out = f"{header_part}\n{q_open}{body_part}</blockquote>"

    if len(out) > max_limit or not is_html_balanced(out):
        return text, parse_mode
    return out, parse_mode


# ==============================================================================
# GLOBAL BOT METHOD INTERCEPTOR (QUOTES + SAFE BADREQUEST FALLBACK)
# ==============================================================================

def _wrap_bot_method(cls: type, method_name: str, *, text_field: str | None, pos_idx: int | None, is_caption: bool) -> None:
    orig = getattr(cls, method_name, None)
    if orig is None or getattr(orig, "_elisha_pui_v102_1", False):
        return

    @functools.wraps(orig)
    async def _wrapped(self, *args, **kwargs):
        cfg = _load_cfg()
        if not cfg.get("enabled", True):
            return await orig(self, *args, **kwargs)

        new_args = list(args)
        new_kwargs = dict(kwargs)
        modified = False

        if text_field and cfg.get("quotes_enabled", True):
            ent_key = "caption_entities" if is_caption else "entities"
            has_ent = bool(new_kwargs.get(ent_key))
            pm = new_kwargs.get("parse_mode")
            txt_val = None
            from_pos = False

            if text_field in new_kwargs and isinstance(new_kwargs[text_field], str):
                txt_val = new_kwargs[text_field]
            elif pos_idx is not None and len(new_args) > pos_idx and isinstance(new_args[pos_idx], str):
                txt_val = new_args[pos_idx]
                from_pos = True

            if txt_val is not None:
                ntxt, npm = format_premium_quote_text(
                    txt_val,
                    pm,
                    is_caption=is_caption,
                    has_entities=has_ent,
                    quotes_enabled=True,
                    expandable_long=bool(cfg.get("expandable_long_quotes", True)),
                    emoji_polish=bool(cfg.get("emoji_polish_enabled", True)),
                )
                if ntxt != txt_val or npm != pm:
                    if from_pos and pos_idx is not None:
                        new_args[pos_idx] = ntxt
                    else:
                        new_kwargs[text_field] = ntxt
                    if npm is not None:
                        new_kwargs["parse_mode"] = npm
                    modified = True

        try:
            if modified:
                return await orig(self, *new_args, **new_kwargs)
            return await orig(self, *args, **kwargs)
        except BadRequest as exc:
            low = str(exc).lower()
            if "message is not modified" in low:
                raise
            # Safe automatic retry bypassing both quotes AND button styles if Telegram ever rejects!
            logger.debug("Premium UI v102.3 safe fallback on %s: %s", method_name, exc)
            tok = _BYPASS_STYLE_CV.set(True)
            try:
                return await orig(self, *args, **kwargs)
            finally:
                _BYPASS_STYLE_CV.reset(tok)

    _wrapped._elisha_pui_v102_1 = True  # type: ignore[attr-defined]
    setattr(cls, method_name, _wrapped)


def install_global_premium_ui(bot_cls: type = Bot) -> None:
    install_button_todict_enforcer()
    targets = [bot_cls]
    if Bot not in targets:
        targets.append(Bot)
    for cls in targets:
        if cls in _WRAPPED_CLASSES:
            continue
        _wrap_bot_method(cls, "send_message", text_field="text", pos_idx=1, is_caption=False)
        _wrap_bot_method(cls, "edit_message_text", text_field="text", pos_idx=0, is_caption=False)
        _wrap_bot_method(cls, "edit_message_caption", text_field="caption", pos_idx=None, is_caption=True)
        _wrap_bot_method(cls, "edit_message_reply_markup", text_field=None, pos_idx=None, is_caption=False)
        _wrap_bot_method(cls, "send_photo", text_field="caption", pos_idx=None, is_caption=True)
        _wrap_bot_method(cls, "send_video", text_field="caption", pos_idx=None, is_caption=True)
        _wrap_bot_method(cls, "send_document", text_field="caption", pos_idx=None, is_caption=True)
        _wrap_bot_method(cls, "send_animation", text_field="caption", pos_idx=None, is_caption=True)
        _WRAPPED_CLASSES.add(cls)


# ==============================================================================
# OWNER CONTROL PANEL (`/premiumui`, `pui:` CALLBACKS ON FREE group=-153)
# ==============================================================================

def build_premium_ui_panel() -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_premium_ui_config()
    en = bool(cfg.get("enabled", True))
    qt = bool(cfg.get("quotes_enabled", True))
    ex = bool(cfg.get("expandable_long_quotes", True))
    bt = bool(cfg.get("buttons_4color_enabled", True))
    be = bool(cfg.get("button_emojis_enabled", True))
    em = bool(cfg.get("emoji_polish_enabled", True))

    text = (
        "👑 <b>ELISHA PREMIUM BOT LOOK STUDIO (v102.3)</b>\n"
        "<i>Smart 4-Color Buttons · Smart Open Quotes · Animated Reactions</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"⚡ <b>Master Premium UI:</b> {'🟢 ON' if en else '🔴 OFF'}\n"
        f"💬 <b>Open Quotes (&lt;blockquote&gt;):</b> {'🟢 ON' if qt else '🔴 OFF'}\n"
        f"📂 <b>Expandable (Huge Text Only 18+ lines):</b> {'🟢 ON' if ex else '🔴 OFF'}\n"
        f"🎨 <b>4-Color Smart Buttons:</b> {'🟢 ON' if bt else '🔴 OFF'}\n"
        "   • Transparent Normal · Success (Green) · Primary (Blue) · Danger (Red)\n"
        f"🧩 <b>Smart Button Emojis (1/btn):</b> {'🟢 ON' if be else '🔴 OFF'}\n"
        f"✨ <b>Emoji Header Polish:</b> {'🟢 ON' if em else '🔴 OFF'}"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔴 Turn Master OFF" if en else "🟢 Turn Master ON", callback_data="pui:tog:enabled")],
        [
            InlineKeyboardButton(f"💬 Quotes: {'ON' if qt else 'OFF'}", callback_data="pui:tog:quotes_enabled"),
            InlineKeyboardButton(f"📂 Expandable: {'ON' if ex else 'OFF'}", callback_data="pui:tog:expandable_long_quotes"),
        ],
        [
            InlineKeyboardButton(f"🎨 4-Color Buttons: {'ON' if bt else 'OFF'}", callback_data="pui:tog:buttons_4color_enabled"),
            InlineKeyboardButton(f"🧩 Btn Emojis: {'ON' if be else 'OFF'}", callback_data="pui:tog:button_emojis_enabled"),
        ],
        [
            InlineKeyboardButton(f"✨ Header Emojis: {'ON' if em else 'OFF'}", callback_data="pui:tog:emoji_polish_enabled"),
        ],
        [
            InlineKeyboardButton("🧪 Live 4-Color Preview", callback_data="pui:preview"),
            InlineKeyboardButton("✨ Animated Reactions", callback_data="arx:open"),
        ],
        [InlineKeyboardButton("◀️ Back to /reactions Studio", callback_data="srx:home:0")],
    ])
    return text, kb


async def premiumui_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    txt, kb = build_premium_ui_panel()
    await msg.reply_text(txt, parse_mode="HTML", reply_markup=kb)


async def premium_ui_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not q.data or not q.data.startswith("pui:"):
        return
    if not is_owner_user(user.id):
        await q.answer("🔒 Owner-only control.", show_alert=True)
        return

    parts = q.data.split(":")
    act = parts[1] if len(parts) > 1 else ""

    if act == "demo":
        tag = parts[2] if len(parts) > 2 else "normal"
        await q.answer(f"Button style: {tag.upper()} ✨", show_alert=False)
        return

    if act == "preview":
        await q.answer("Sending live 4-color + open quote preview ✨")
        preview_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("◀️ Transparent Normal", callback_data="pui:demo:normal"),
                InlineKeyboardButton("✅ Success (Green)", callback_data="pui:demo:success"),
            ],
            [
                InlineKeyboardButton("🚀 Primary (Blue)", callback_data="pui:demo:primary"),
                InlineKeyboardButton("🛑 Danger (Red)", callback_data="pui:demo:danger"),
            ],
        ])
        sent = await context.bot.send_message(
            chat_id=q.message.chat_id,
            text=(
                "✨ <b>ELISHA Premium Look — Live Preview (v102.3)</b>\n"
                "<i>Smart 4-Color Buttons · Smart Open Quotes · Reactions</i>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "• <b>Transparent Normal:</b> Back, Dashboard &amp; clean menu tiles.\n"
                "• <b>Success (Green):</b> ON, Allow, Save, Approve, Unmute.\n"
                "• <b>Primary (Blue):</b> Key CTAs, Link Types, Studio, Open App.\n"
                "• <b>Danger (Red):</b> Cancel, Stop, OFF, Delete, Ban, Kick."
            ),
            parse_mode="HTML",
            reply_markup=preview_kb,
        )
        try:
            from app.services.animated_reactions_pro import send_animated_reaction
            asyncio.create_task(
                send_animated_reaction(context.bot, sent.chat_id, sent.message_id, cmd_name="start", prefer_premium=True)
            )
        except Exception:
            pass
        return

    if act == "open":
        await q.answer()
    elif act == "tog" and len(parts) >= 3:
        key = parts[2]
        if key in DEFAULT_CONFIG:
            cur = get_premium_ui_config()
            nv = not bool(cur.get(key, True))
            update_premium_ui_config(**{key: nv})
            await q.answer(f"{'🟢 ON' if nv else '🔴 OFF'}")
        else:
            await q.answer()
            return
    else:
        await q.answer()
        return

    txt, kb = build_premium_ui_panel()
    try:
        await q.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


def register_premium_ui_v102(application) -> None:
    _load_cfg()
    bot_cls = type(getattr(application, "bot", None)) if getattr(application, "bot", None) is not None else Bot
    install_global_premium_ui(bot_cls)
    application.add_handler(
        CommandHandler("premiumui", premiumui_command, filters=filters.ChatType.PRIVATE),
        group=-153,
    )
    application.add_handler(
        CallbackQueryHandler(premium_ui_callback, pattern=r"^pui:"),
        group=-153,
    )
    logger.info("Registered ELISHA Global Premium Bot Look Engine v102.3 (True 4-Color to_dict + Smart Quotes).")

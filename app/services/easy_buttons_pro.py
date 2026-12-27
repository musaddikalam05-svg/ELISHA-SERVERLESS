# -*- coding: utf-8 -*-
"""app/services/easy_buttons_pro.py — ELISHA Complete Card & Easy Button Studio Engine (v118.1).

Upgrades in v118.1:
  - Complete Card customization per slot: Message Text (rich HTML + Quotes / Expandable Quotes)
    + Media awareness + Colored Inline Buttons + Group Preview button toggle.
  - Automatic hydration of EXISTING content (built-in defaults, native Welcome/Leave/Quiet/Yakeen/
    Promo/Scholars/DM-Promo/UI configs, and group/global overrides) so the studio NEVER looks empty.
  - Scoped / Isolated Studio Views: opening Night Mode shows ONLY Night Mode ON/OFF; Total Silence
    shows ONLY Total Silence ON/OFF; Yakeen Pro shows ONLY Yakeen slots — no 64-slot clutter!
  - Group Preview (`?mode=preview`) safe for ALL group members with zero edit access.
  - 100% English labels, tips, and Quotes Guide. Main ELISHA Mini App (`app/miniapp/`) untouched!
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

try:
    from telegram import CopyTextButton  # PTB 21.7+ / 22.x
except Exception:  # pragma: no cover
    CopyTextButton = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parents[2]
STORE_FILE = ROOT / "data" / "easy_buttons_vault.json"
VALID_STYLES = ("primary", "success", "danger")
VALID_TYPES = ("url", "popup", "alert", "copy", "web_app")

CATEGORIES: list[tuple[str, str, str]] = [
    ("modes", "🌙 Modes & Silence", "Night Mode, Day/Class Mode, Quiet Mode, Total Silence & Emergency Mute"),
    ("yakeen", "🎯 Yakeen Pro & Batches", "Yakeen Announcements (below batch buttons), NRTS, Yakeen 2.0/3.0/4.0, Abhiyaan 700+"),
    ("welcome", "👋 Welcome, Leave & Join", "Welcome, Topic Welcome, Leave, Rules, Join Auto-DM & Captcha"),
    ("promo", "📢 Promo & Broadcasts", "Promo Hub, DM Promo, Scholars Studio, Manual & /sent Broadcasts"),
    ("quiz", "📝 Quizzes, Drip & Study", "Quiz Alerts, All-Day Quiz, Drip Practice, Study Tracker & Countdown"),
    ("dm", "🎬 DM Stories & Series", "/dmsent, Subah/Raat Series, 7-Day Video Stories & Countdown DM"),
    ("ui", "🎨 /start, /UI & Voting", "Private /start, /UI Templates, /app Card, Help Footer & Voting Studio"),
    ("triggers", "⚡ Triggers & Utility", "Word Auto-Reply, Tag Blast, First3, Shayari, Books, Richest & SendFile"),
]

# Sibling groups for isolated settings views (when opened from a specific setting, ONLY these tabs show!)
ISOLATED_SLOT_GROUPS: dict[str, list[str]] = {
    "night_mode_on": ["night_mode_on", "night_mode_off"],
    "night_mode_off": ["night_mode_on", "night_mode_off"],
    "day_mode_on": ["day_mode_on", "day_mode_off"],
    "day_mode_off": ["day_mode_on", "day_mode_off"],
    "quiet_mode_on": ["quiet_mode_on", "quiet_mode_off"],
    "quiet_mode_off": ["quiet_mode_on", "quiet_mode_off"],
    "total_silence_on": ["total_silence_on", "total_silence_off"],
    "total_silence_off": ["total_silence_on", "total_silence_off"],
    "emergency_mute_on": ["emergency_mute_on", "emergency_mute_off"],
    "emergency_mute_off": ["emergency_mute_on", "emergency_mute_off"],
    "yakeen_announcement": [
        "yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan",
    ],
    "yakeen_nrts": ["yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"],
    "yakeen_2": ["yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"],
    "yakeen_3": ["yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"],
    "yakeen_4": ["yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"],
    "yakeen_abhiyaan": ["yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan"],
    "welcome_msg": ["welcome_msg", "topic_welcome"],
    "topic_welcome": ["welcome_msg", "topic_welcome"],
    "leave_msg": ["leave_msg"],
    "joinreq_autodm": ["joinreq_autodm", "joinreq_approved_dm"],
    "joinreq_approved_dm": ["joinreq_autodm", "joinreq_approved_dm"],
    "video_story_episode": ["video_story_episode", "video_story_catchup"],
    "video_story_catchup": ["video_story_episode", "video_story_catchup"],
}

# Slots where Group Preview button is eligible by default (can be toggled ON/OFF per slot)
DEFAULT_GROUP_PREVIEW_SLOTS: set[str] = {
    "night_mode_on", "night_mode_off",
    "day_mode_on", "day_mode_off",
    "quiet_mode_on", "quiet_mode_off",
    "total_silence_on", "total_silence_off",
    "emergency_mute_on", "emergency_mute_off",
    "yakeen_announcement", "yakeen_cmd", "rts_cmd",
    "welcome_msg", "topic_welcome", "leave_msg", "rules_card",
    "daily_countdown_group", "quiz_alert_card",
    "study_tracker_group", "scholars_studio_cta", "scholars_promo_post",
    "first3_claim_card", "voting_live_poll", "voting_winner_reveal",
    "shayari_card", "word_trigger_reply",
}

SLOT_CATALOG: list[tuple[str, str, str, str, bool, str]] = [
    # ── 1. Modes & Silence (10 slots) ──
    ("night_mode_on", "Night Mode ON Card", "modes", "🌙", True, "Full message, banner & buttons when Night Mode turns ON"),
    ("night_mode_off", "Night Mode OFF Card", "modes", "🌅", True, "Full message, banner & buttons when Night Mode turns OFF"),
    ("day_mode_on", "Day / Class Mode ON Card", "modes", "☀️", True, "Full message, banner & buttons when Day/Class Mode turns ON"),
    ("day_mode_off", "Day / Class Mode OFF Card", "modes", "🌇", True, "Full message, banner & buttons when Day/Class Mode turns OFF"),
    ("quiet_mode_on", "Quiet Mode ON (Universal)", "modes", "🤫", True, "Universal fallback message & buttons for Quiet/Night/Day ON"),
    ("quiet_mode_off", "Quiet Mode OFF (Universal)", "modes", "🔔", True, "Universal fallback message & buttons for Quiet/Night/Day OFF"),
    ("total_silence_on", "Total Silence ON Notice", "modes", "🤐", True, "Full announcement & buttons when Total Silence turns ON"),
    ("total_silence_off", "Total Silence OFF Notice", "modes", "🔊", True, "Full announcement & buttons when Chat Reopens"),
    ("emergency_mute_on", "Emergency Mute ON Notice", "modes", "🚨", True, "Full announcement & buttons when Emergency Mute turns ON"),
    ("emergency_mute_off", "Emergency Mute OFF Notice", "modes", "✅", True, "Full announcement & buttons when Emergency Mute turns OFF"),

    # ── 2. Yakeen Pro & Batches (8 slots) ──
    ("yakeen_announcement", "Yakeen Announcement (All)", "yakeen", "📢", True, "Custom footer/note & extra buttons right below the 5 batch buttons"),
    ("yakeen_nrts", "Yakeen Pro · NRTS Extra", "yakeen", "🧪", True, "Extra buttons & note when NRTS batch is selected"),
    ("yakeen_2", "Yakeen Pro · Yakeen 2.0 Extra", "yakeen", "🔥", True, "Extra buttons & note when Yakeen 2.0 is selected"),
    ("yakeen_3", "Yakeen Pro · Yakeen 3.0 Extra", "yakeen", "⚡", True, "Extra buttons & note when Yakeen 3.0 is selected"),
    ("yakeen_4", "Yakeen Pro · Yakeen 4.0 Extra", "yakeen", "🚀", True, "Extra buttons & note when Yakeen 4.0 is selected"),
    ("yakeen_abhiyaan", "Yakeen Pro · Abhiyaan 700+", "yakeen", "🏆", True, "Extra buttons & note when Abhiyaan 700+ is selected"),
    ("yakeen_cmd", "/yakeen Command Card", "yakeen", "📘", True, "Extra buttons below /yakeen syllabus lookup card"),
    ("rts_cmd", "/rts Command Card", "yakeen", "🗓️", True, "Extra buttons below /rts & NRTS test planner card"),

    # ── 3. Welcome, Leave & Join (8 slots) ──
    ("welcome_msg", "Group Welcome Message", "welcome", "👋", True, "Full welcome message, media & buttons (synced with Welcome Studio)"),
    ("topic_welcome", "Topic Welcome Message", "welcome", "🗂️", True, "Message & buttons for Topic-specific Welcome"),
    ("leave_msg", "Goodbye / Leave Message", "welcome", "🚪", True, "Full leave message, media & buttons (synced with Leave Studio)"),
    ("rules_card", "/rules Group Card", "welcome", "📜", True, "Message & buttons for group /rules display"),
    ("bot_added_welcome", "Bot Added Welcome Card", "welcome", "🤖", True, "Message & buttons when ELISHA joins a new group"),
    ("joinreq_autodm", "Join Request Auto-DM", "welcome", "📩", True, "Message & extra buttons on instant Join-Request Auto-DM"),
    ("joinreq_approved_dm", "Join Approved Follow-Up DM", "welcome", "🎉", True, "Message & extra buttons on Join Approved welcome DM"),
    ("join_captcha_card", "Join Captcha Card", "welcome", "🛡️", True, "Extra buttons below Join Captcha verification prompt"),

    # ── 4. Promo & Broadcasts (8 slots) ──
    ("promo_hub_post", "Promo Hub Default Buttons", "promo", "📣", False, "Shared default buttons for /promo & /blast campaigns"),
    ("dm_promo_card", "/join & Auto DM Promo Card", "promo", "💌", False, "Full invite card text & buttons for Scholar's Kingdom DM"),
    ("scholars_promo_post", "Scholars Promo Group Post", "promo", "👑", False, "Post text & buttons for Scholars Promo group broadcast"),
    ("scholars_studio_cta", "Scholars Studio CTA & Caption", "promo", "✨", False, "Caption & multi-row colored buttons for Scholars Studio posts"),
    ("scholars_dm_broadcast", "Scholars DM Broadcast", "promo", "📨", False, "Extra buttons on Scholars Studio DM blasts"),
    ("manual_msg_broadcast", "Manual Message Broadcast", "promo", "📝", True, "Quick buttons attached to Manual Message posts"),
    ("sent_text_post", "/senttext Post Buttons", "promo", "📤", False, "Buttons attached to /senttext broadcasts"),
    ("sent_card_post", "/sentcard Post Buttons", "promo", "🃏", False, "Buttons attached to /sentcard broadcasts"),

    # ── 5. Quizzes, Drip & Study (10 slots) ──
    ("quiz_alert_card", "Quiz Alert Card", "quiz", "⏰", True, "Buttons & footer for Live/Scheduled Quiz Alert announcements"),
    ("allday_quiz_start", "All-Day Quiz Start Card", "quiz", "🚀", True, "Buttons below All-Day Quiz start card"),
    ("allday_quiz_summary", "All-Day Quiz Summary / PDF", "quiz", "📊", True, "Buttons below All-Day Quiz report & PDF"),
    ("drip_practice_card", "Drip Practice Card", "quiz", "💧", True, "Buttons below Drip Practice questions & pinned updates"),
    ("todayquiz_card", "/todayquiz Schedule Card", "quiz", "📅", True, "Buttons below /todayquiz daily timetable"),
    ("poll_announcement", "Poll Announcement Card", "quiz", "📌", True, "Buttons below Poll Announcement posts"),
    ("quizcard_banner", "/quizcard Banner", "quiz", "🎴", True, "Buttons below /quizcard posters"),
    ("study_tracker_group", "Study Tracker Group Reminder", "quiz", "📈", True, "Buttons below Study Tracker group reminders"),
    ("study_tracker_dm", "Study Tracker DM Card", "quiz", "🎯", False, "Buttons below Study Tracker private DM card"),
    ("daily_countdown_group", "Daily Countdown Group Poster", "quiz", "⏳", True, "Caption & buttons below Daily NEET Exam Countdown poster"),

    # ── 6. DM Stories & Series (6 slots) ──
    ("dmsent_broadcast", "/dmsent Broadcast Post", "dm", "📡", False, "Buttons below /dmsent owner DM broadcasts"),
    ("subah_series_card", "Subah Series Card", "dm", "🌅", False, "Buttons below Subah Series DM posts"),
    ("raat_series_card", "Raat Series Card", "dm", "🌌", False, "Buttons below Raat Series DM posts"),
    ("video_story_episode", "7-Day Video Story Episode", "dm", "🎬", False, "Buttons below daily 7-Day Video Story episodes"),
    ("video_story_catchup", "Video Story Catch-Up Card", "dm", "▶️", False, "Buttons below Catch-Up episode player"),
    ("countdown_dm_broadcast", "Countdown DM Broadcast", "dm", "🕰️", False, "Buttons below Daily Countdown DM broadcast"),

    # ── 7. /start, /UI & Voting (7 slots) ──
    ("private_start_ui", "Private /start Welcome UI", "ui", "🌟", False, "Welcome text & extra buttons on ELISHA's /start message"),
    ("group_ui_studio_override", "/UI Studio Universal Default", "ui", "🎨", True, "Default Easy Buttons for /UI templates"),
    ("miniapp_launch_card", "/app & /academy Launch Card", "ui", "📱", False, "Extra buttons on /app Mini App launch card"),
    ("contact_owner_card", "Contact Owner / PaySupport", "ui", "👑", False, "Buttons on Contact Owner & /paysupport card"),
    ("help_footer", "/help Center Footer", "ui", "📘", False, "Extra quick-link buttons on /help menu"),
    ("voting_live_poll", "Voting Live Poll Extra", "ui", "🗳️", True, "Extra buttons below active /voting polls"),
    ("voting_winner_reveal", "Voting Winner Reveal Card", "ui", "🏅", True, "Buttons below Voting Winner reveal GIF/card"),

    # ── 8. Triggers & Utility (7 slots) ──
    ("word_trigger_reply", "Word → Text/Link Auto-Reply", "triggers", "💬", True, "Buttons attached to /wordsticker Text/Link auto-replies"),
    ("tag_blast_header", "/aajao Tag Blast Header", "triggers", "📣", True, "Buttons on /aajao tag blast announcement"),
    ("first3_claim_card", "/first3 Claim Reward Card", "triggers", "🥇", True, "Buttons below First-3 quiz winner claim card"),
    ("shayari_card", "/shayari Daily Card", "triggers", "🌹", True, "Buttons below auto Shayari posts"),
    ("books_find_footer", "/find & /books Result Footer", "triggers", "📚", True, "Buttons below Book Hunter search results"),
    ("richest_footer", "/richest Leaderboard Footer", "triggers", "💎", True, "Buttons below /richest points leaderboard"),
    ("sendfile_post", "/sendfile Attachment Post", "triggers", "📎", True, "Buttons attached to /sendfile forwarded posts"),
]

SLOT_MAP: dict[str, dict[str, Any]] = {
    k: {
        "key": k,
        "label": lbl,
        "category": cat,
        "icon": icon,
        "per_group": pg,
        "desc": desc,
    }
    for k, lbl, cat, icon, pg, desc in SLOT_CATALOG
}

# Built-in default texts so EVERY slot displays its exact live existing message!
DEFAULT_SLOT_TEXTS: dict[str, str] = {
    "total_silence_on": (
        "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
        "🤐 <b>TOTAL SILENCE</b> 🤐\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴍᴇꜱꜱᴀɢᴇꜱ ʜɪᴅᴅᴇɴ\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>❝ The chat is now silent. ❞</blockquote>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "📍 <b>Scope</b>\n"
        "Applies across every topic.\n\n"
        "🧹 Messages from non-exempt members will be removed.\n\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    ),
    "total_silence_off": (
        "˚ ♡ ˚ ♡ ˚ ♡ ˚\n"
        "🔊 <b>CHAT REOPENED</b> 🔊\n"
        "ᴍᴏᴅᴇʀᴀᴛɪᴏɴ · ᴄʜᴀᴛ ʀᴇꜱᴛᴏʀᴇᴅ\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "<blockquote>❝ The silence is over. ❞</blockquote>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "💬 <b>Chat Restored</b>\n"
        "Everyone can chat again!\n\n"
        "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    ),
    "emergency_mute_on": (
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
        "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
        "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
        "<blockquote>Silence has fallen — study mode activated, not a peep till it's over! 🤫✨</blockquote>\n\n"
        "<blockquote>by {actor}</blockquote>\n\n"
        "<blockquote>— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨</blockquote>"
    ),
    "emergency_mute_off": (
        "｡ ❁ ˚ ✧ ˚ ❁ ｡\n"
        "🔊 𝓒𝓱𝓪𝓽'𝓼 𝓞𝓹𝓮𝓷 🔊\n"
        "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
        "｡ ❁ ˚ ✧ ˚ ❁ ｡\n\n"
        "<blockquote>🚀 the group is free to speak again~</blockquote>\n\n"
        "<blockquote>by {actor}</blockquote>\n\n"
        "<blockquote>— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨</blockquote>"
    ),
    "night_mode_on": (
        "✨────────────────────────✨\n"
        "✦ ⋆ ✧\n"
        "❓ <b>{ DOUBTS DISCUSSION }</b> is open! ✨\n"
        "<i>Got a question? Ask it there any time — that's what it's for!</i> ✨\n"
        "✨────────────────────────✨"
    ),
    "night_mode_off": (
        "🌅 <b>Good Morning! Night Mode is now OFF.</b>\n"
        "<blockquote>All topics are open for discussion. Have a productive study day! ✨</blockquote>"
    ),
    "day_mode_on": (
        "✨────────────────────────✨\n"
        "✦ ⋆ ✧\n"
        "❓ <b>{ DOUBTS DISCUSSION }</b> is open! ✨\n"
        "<i>Got a question? Ask it there any time — that's what it's for!</i> ✨\n"
        "✨────────────────────────✨"
    ),
    "day_mode_off": (
        "🌇 <b>Class Mode is now OFF!</b>\n"
        "<blockquote>The group is open again for everyone. Great job staying focused! ✨</blockquote>"
    ),
    "quiet_mode_on": (
        "🤫 <b>Quiet Mode is now ON.</b>\n"
        "<blockquote>Study hours are active ({start} – {end}). Please use exempt topics for doubts.</blockquote>"
    ),
    "quiet_mode_off": (
        "🔔 <b>Quiet Mode is now OFF.</b>\n"
        "<blockquote>Everyone can chat freely again!</blockquote>"
    ),
    "yakeen_announcement": "",
    "welcome_msg": (
        "👋 <b>Welcome to {group_name}, {first_name}!</b>\n"
        "<blockquote>We are glad to have you here. Please check the group rules and enjoy studying together! ✨</blockquote>"
    ),
    "leave_msg": (
        "👋 <b>Goodbye, {first_name}!</b>\n"
        "<blockquote>Wishing you all the best for your preparation ahead. ✨</blockquote>"
    ),
    "rules_card": (
        "📜 <b>Group Rules</b>\n"
        "<blockquote>1. Be respectful to all members\n2. No spam or unauthorized links\n3. Stay focused on study &amp; doubts</blockquote>"
    ),
    "quiz_alert_card": (
        "⏰ <b>UPCOMING LIVE QUIZ ALERT</b>\n"
        "<blockquote>Live quiz schedule, chapters, and countdown are generated automatically. Buttons configured here appear right below every Quiz Alert!</blockquote>"
    ),
    "daily_countdown_group": (
        "⏳ <b>DAILY NEET EXAM COUNTDOWN</b>\n"
        "<blockquote>Daily poster &amp; AI motivation caption are posted automatically. Buttons configured here appear right below the countdown poster!</blockquote>"
    ),
    "private_start_ui": (
        "👋 <b>Welcome, {{first_name}}!</b>\n\n"
        "🎓 Welcome to ELISHA Academy Pro.\n"
        "<blockquote>📝 Create &amp; run live quizzes · 🏆 Leaderboards · 📅 Study schedules</blockquote>"
    ),
}

# Built-in system buttons (preview preview indicator so user sees existing fixed buttons too!)
_YAKEEN_FIXED_BTNS: list[list[dict[str, str]]] = [
    [{"text": "NRTS", "style": "success", "batch_key": "nrts"}, {"text": "YAKEEN 2.0", "style": "success", "batch_key": "yakeen"}],
    [{"text": "YAKEEN 3.0", "style": "primary", "batch_key": "yakeen3"}, {"text": "YAKEEN 4.0", "style": "primary", "batch_key": "yakeen4"}],
    [{"text": "ABHIYAAN 700+", "style": "danger", "batch_key": "abhiyaan700"}],
]

BUILTIN_FIXED_BUTTONS: dict[str, list[list[dict[str, str]]]] = {
    "yakeen_announcement": _YAKEEN_FIXED_BTNS,
    "yakeen_nrts": _YAKEEN_FIXED_BTNS,
    "yakeen_2": _YAKEEN_FIXED_BTNS,
    "yakeen_3": _YAKEEN_FIXED_BTNS,
    "yakeen_4": _YAKEEN_FIXED_BTNS,
    "yakeen_abhiyaan": _YAKEEN_FIXED_BTNS,
}

EMOJI_PICKER_ITEMS: list[dict[str, str]] = [
    {"e": "🔥", "n": "fire hot trending"},
    {"e": "✨", "n": "sparkles magic star"},
    {"e": "📚", "n": "books study materials notes"},
    {"e": "🎯", "n": "target goal neet jee"},
    {"e": "🚀", "n": "rocket launch fast"},
    {"e": "👑", "n": "crown king queen owner"},
    {"e": "🏆", "n": "trophy winner top quiz"},
    {"e": "⚡", "n": "zap lightning fast easy"},
    {"e": "💎", "n": "gem diamond vip premium"},
    {"e": "🎓", "n": "graduation academy student"},
    {"e": "📝", "n": "memo notes quiz test"},
    {"e": "🔗", "n": "link url join"},
    {"e": "📢", "n": "announcement megaphone broadcast"},
    {"e": "🔔", "n": "bell notification alert"},
    {"e": "🌙", "n": "moon night mode"},
    {"e": "☀️", "n": "sun day class mode"},
    {"e": "🤫", "n": "shush quiet silence"},
    {"e": "🤐", "n": "zipper total silence"},
    {"e": "🚨", "n": "siren emergency mute"},
    {"e": "🛡️", "n": "shield guard protect"},
    {"e": "💬", "n": "chat message doubts discussion"},
    {"e": "📩", "n": "envelope dm inbox"},
    {"e": "🎬", "n": "clapper video story"},
    {"e": "⏳", "n": "hourglass countdown timer"},
    {"e": "📅", "n": "calendar schedule timetable"},
    {"e": "🎉", "n": "party celebrate welcome"},
    {"e": "❤️", "n": "heart love red"},
    {"e": "🩷", "n": "pink heart cute"},
    {"e": "🌟", "n": "glowing star shine"},
    {"e": "💡", "n": "bulb idea tip"},
    {"e": "👀", "n": "eyes watch look"},
    {"e": "📰", "n": "newspaper news update"},
    {"e": "😀", "n": "smile happy face"},
    {"e": "✈️", "n": "telegram paper plane send"},
    {"e": "🤖", "n": "robot bot ai elisha"},
    {"e": "🧠", "n": "brain smart ai"},
    {"e": "📌", "n": "pin important"},
    {"e": "🎁", "n": "gift reward bonus"},
    {"e": "🔒", "n": "lock private secret"},
    {"e": "🔓", "n": "unlock open free"},
    {"e": "✅", "n": "check yes done"},
    {"e": "❌", "n": "cross no cancel"},
    {"e": "🔴", "n": "red circle dot"},
    {"e": "🟢", "n": "green circle dot"},
    {"e": "🔵", "n": "blue circle dot"},
    {"e": "🟣", "n": "purple circle dot"},
    {"e": "🍕", "n": "pizza food snack"},
    {"e": "☕", "n": "coffee chai study"},
]

_CACHE: dict[str, Any] | None = None


def _request_vault_sync(reason: str = "easy_buttons") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _default_store() -> dict[str, Any]:
    return {
        "version": 1190,
        "slots": {},
        "custom_emojis": [],
        "live_snapshots": {},
    }


def _load_store() -> dict[str, Any]:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    data = _default_store()
    try:
        if STORE_FILE.is_file():
            raw = json.loads(STORE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if isinstance(raw.get("slots"), dict):
                    data["slots"] = raw["slots"]
                if isinstance(raw.get("custom_emojis"), list):
                    data["custom_emojis"] = raw["custom_emojis"][:40]
                if isinstance(raw.get("live_snapshots"), dict):
                    data["live_snapshots"] = raw["live_snapshots"]
    except Exception:
        pass
    _CACHE = data
    return data


def _save_store(data: dict[str, Any], *, reason: str = "easy_buttons") -> None:
    global _CACHE
    data["version"] = 1181
    _CACHE = data
    try:
        STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STORE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STORE_FILE)
        _request_vault_sync(reason)
    except Exception:
        pass


def make_storage_key(slot_key: str, chat_id: int = 0) -> str:
    sk = str(slot_key or "").strip()
    cid = int(chat_id or 0)
    if cid != 0 and not sk.startswith(("promo:", "ui:")):
        return f"{sk}::{cid}"
    return sk


def normalize_url(raw: str) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    if s.startswith("@") and len(s) > 1:
        return "https://t.me/" + s[1:]
    if re.match(r"^(?:https?://|tg://)", s, re.I):
        return s
    if re.match(r"^(?:t\.me/|telegram\.me/|www\.)", s, re.I) or "." in s.split("/", 1)[0]:
        return "https://" + s
    return s


def normalize_button_item(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    btype = str(raw.get("type") or "url").strip().lower()
    if btype == "link":
        btype = "url"
    elif btype == "webapp":
        btype = "web_app"
    if btype not in VALID_TYPES:
        btype = "url"

    text = str(raw.get("text") or raw.get("name") or "").strip()[:64]
    val = str(raw.get("value") or raw.get("url") or "").strip()
    if btype in ("url", "web_app"):
        val = normalize_url(val)
        if not val or not re.match(r"^(?:https?://|tg://)", val, re.I):
            return None
    elif btype in ("popup", "alert"):
        val = val[:195]
        if not val:
            return None
    elif btype == "copy":
        val = val[:256]
        if not val:
            return None

    if not text:
        text = "Button"

    style_raw = str(raw.get("style") or raw.get("color") or "").strip().lower()
    style_map = {
        "primary": "primary", "blue": "primary",
        "success": "success", "green": "success",
        "danger": "danger", "red": "danger",
    }
    style = style_map.get(style_raw, "")

    emoji = str(raw.get("emoji") or "").strip()[:8]
    ceid = str(raw.get("icon_custom_emoji_id") or "").strip()
    if ceid and not ceid.isdigit():
        ceid = ""

    out: dict[str, Any] = {
        "type": btype,
        "text": text,
        "value": val,
    }
    if style:
        out["style"] = style
    if emoji:
        out["emoji"] = emoji
    if ceid:
        out["icon_custom_emoji_id"] = ceid
    return out


def normalize_button_rows(raw_rows: Any) -> list[list[dict[str, Any]]]:
    if not isinstance(raw_rows, list):
        return []
    out: list[list[dict[str, Any]]] = []
    for row in raw_rows[:12]:
        if not isinstance(row, list):
            continue
        clean_row: list[dict[str, Any]] = []
        for item in row[:6]:
            b = normalize_button_item(item)
            if b is not None:
                clean_row.append(b)
        if clean_row:
            out.append(clean_row)
    return out


def _get_entry(slot_key: str, chat_id: int = 0, *, fallback_global: bool = True) -> dict[str, Any] | None:
    store = _load_store()
    slots = store.get("slots") or {}
    cid = int(chat_id or 0)
    if cid != 0:
        e = slots.get(make_storage_key(slot_key, cid))
        if isinstance(e, dict):
            return e
    if fallback_global or cid == 0:
        e = slots.get(make_storage_key(slot_key, 0))
        if isinstance(e, dict):
            return e
    return None


# ==============================================================================
# COMPLETE EXISTING CONTENT HYDRATION (Text + Media + Buttons + Fixed Preview!)
# ==============================================================================
def _hydrate_native_slot(slot_key: str, chat_id: int) -> dict[str, Any]:
    """Read existing live text, media summary, and buttons from ELISHA's native modules."""
    cid = int(chat_id or 0)
    res: dict[str, Any] = {
        "text": "",
        "rows": [],
        "media_note": "",
        "source": "default",
    }

    if slot_key in ("night_mode_on", "day_mode_on"):
        mode = "day" if slot_key == "day_mode_on" else "night"
        res["media_note"] = "Auto PNG Mode Banner Card (enabled by default)"
        with contextlib.suppress(Exception):
            from app.handlers.quiet_notif_custom import get_quiet_notif_cfg, DEFAULT_ON_CAPTION
            qc = get_quiet_notif_cfg(cid, mode)
            if qc.get("custom_msg"):
                res["text"] = str(qc["custom_msg"])
                res["source"] = "native"
            else:
                res["text"] = DEFAULT_ON_CAPTION
            if not qc.get("with_card", True):
                res["media_note"] = "Text-only mode (PNG Banner OFF)"
        with contextlib.suppress(Exception):
            from app.services.quiet_mode_service import get_cached_quiet_mode
            qcfg = get_cached_quiet_mode(cid) if cid else None
            if isinstance(qcfg, dict):
                pref = "day" if mode == "day" else "night"
                bt = (qcfg.get(f"{pref}_btn_text") or "").strip()
                bu = (qcfg.get(f"{pref}_btn_url") or "").strip()
                bs = (qcfg.get(f"{pref}_btn_style") or "").strip()
                if bu:
                    b = normalize_button_item({"type": "url", "text": bt or "💬 DOUBTS DISCUSSION", "value": bu, "style": bs})
                    if b:
                        res["rows"] = [[b]]
                        res["source"] = "native"

    elif slot_key in ("night_mode_off", "day_mode_off"):
        res["media_note"] = "Auto PNG Mode OFF Banner Card"

    elif slot_key == "welcome_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_welcome_cfg
            wc = get_welcome_cfg(cid)
            if (wc.get("welcome_text") or "").strip():
                res["text"] = str(wc["welcome_text"]).strip()
                res["source"] = "native"
            if wc.get("welcome_buttons"):
                res["rows"] = normalize_button_rows(wc["welcome_buttons"])
                res["source"] = "native"
            if wc.get("welcome_media") and wc["welcome_media"].get("file_id"):
                mtype = str(wc["welcome_media"].get("type") or "media").title()
                res["media_note"] = f"Custom Welcome {mtype} attached"

    elif slot_key == "leave_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_leave_cfg
            lc = get_leave_cfg(cid)
            if (lc.get("leave_text") or "").strip():
                res["text"] = str(lc["leave_text"]).strip()
                res["source"] = "native"
            if lc.get("leave_buttons"):
                res["rows"] = normalize_button_rows(lc["leave_buttons"])
                res["source"] = "native"
            if lc.get("leave_media") and lc["leave_media"].get("file_id"):
                mtype = str(lc["leave_media"].get("type") or "media").title()
                res["media_note"] = f"Custom Leave {mtype} attached"

    elif slot_key == "rules_card" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_welcome_cfg
            rt = (get_welcome_cfg(cid).get("rules_text") or "").strip()
            if rt:
                res["text"] = f"📜 <b>Group Rules</b>\n<blockquote>{rt}</blockquote>"
                res["source"] = "native"

    elif slot_key == "yakeen_announcement":
        with contextlib.suppress(Exception):
            from app.services.yakeen_announcement_scheduler import load_yakeen_config
            ykc = load_yakeen_config()
            ft = str(ykc.get("custom_footer") or "").strip()
            if ft:
                res["text"] = ft
                res["source"] = "native"

    elif slot_key == "scholars_studio_cta":
        with contextlib.suppress(Exception):
            from app.handlers.scholars_studio import load_studio_config, DEFAULT_CAPTION, DEFAULT_BUTTON_TEXT, DEFAULT_INVITE_URL
            sc = load_studio_config()
            res["text"] = str(sc.get("caption") or DEFAULT_CAPTION).strip()
            res["media_note"] = f"Poster Mode: {sc.get('media_mode', 'default_poster')}"
            b = normalize_button_item({
                "type": "url",
                "text": str(sc.get("button_text") or DEFAULT_BUTTON_TEXT),
                "value": str(sc.get("button_url") or DEFAULT_INVITE_URL),
                "style": "primary",
            })
            if b:
                res["rows"] = [[b]]
            res["source"] = "native"

    elif slot_key == "dm_promo_card":
        with contextlib.suppress(Exception):
            from app.handlers.dm_promo import PROMO_TEXT, BUTTON_TEXT, JOIN_LINK
            res["text"] = PROMO_TEXT
            b = normalize_button_item({"type": "url", "text": BUTTON_TEXT, "value": JOIN_LINK, "style": "success"})
            if b:
                res["rows"] = [[b]]
            res["source"] = "native"

    elif slot_key == "private_start_ui":
        with contextlib.suppress(Exception):
            from app.handlers.group_ui_studio import load_start_ui_config
            suc = load_start_ui_config()
            if (suc.get("text") or "").strip():
                res["text"] = str(suc["text"]).strip()
                res["source"] = "native"

    elif slot_key.startswith("promo:"):
        with contextlib.suppress(Exception):
            pcid = int(slot_key.split(":", 1)[1])
            from app.handlers import promo_hub as _ph
            camp = _ph.get_campaign(pcid)
            if camp:
                if camp.get("buttons"):
                    res["rows"] = normalize_button_rows(camp["buttons"])
                    res["source"] = "native"
                cres = camp.get("creatives") or []
                if cres and isinstance(cres[0], dict) and cres[0].get("text"):
                    res["text"] = str(cres[0]["text"])

    elif slot_key.startswith("ui:"):
        with contextlib.suppress(Exception):
            uikey = slot_key.split(":", 1)[1]
            from app.handlers import group_ui_studio as _gui
            it = _gui._get_item_sync(uikey)
            if it:
                res["text"] = str(it.get("custom_text") or it.get("default_text") or "")
                raw_b = it.get("custom_buttons_json") if it.get("buttons_set") else it.get("default_buttons_json")
                if raw_b:
                    parsed_b = json.loads(raw_b)
                    if isinstance(parsed_b, list):
                        res["rows"] = normalize_button_rows(parsed_b)
                res["source"] = "native"

    if not res["text"] and slot_key in DEFAULT_SLOT_TEXTS:
        res["text"] = DEFAULT_SLOT_TEXTS[slot_key]
    return res


def get_slot_full_state(slot_key: str, chat_id: int = 0) -> dict[str, Any]:
    """Return complete hydrated card state (text, default_text, rows, fixed_rows, media_note,
    group_preview_btn, source) — NEVER returns a confusing blank state!"""
    cid = int(chat_id or 0)
    native = _hydrate_native_slot(slot_key, cid)
    entry = _get_entry(slot_key, cid, fallback_global=True)
    exact_entry = _get_entry(slot_key, cid, fallback_global=False)

    custom_text = ""
    rows: list[list[dict[str, Any]]] = []
    group_preview_btn = slot_key in DEFAULT_GROUP_PREVIEW_SLOTS
    source = native["source"]

    if isinstance(entry, dict):
        if isinstance(entry.get("text"), str) and entry["text"].strip():
            custom_text = entry["text"].strip()
            source = "custom"
        if entry.get("rows"):
            rows = normalize_button_rows(entry["rows"])
            source = "custom"
        if "group_preview_btn" in entry:
            group_preview_btn = bool(entry["group_preview_btn"])

    effective_text = custom_text or native["text"] or DEFAULT_SLOT_TEXTS.get(slot_key, "")
    effective_rows = rows if rows else native["rows"]

    return {
        "slot": slot_key,
        "cid": cid,
        "text": effective_text,
        "custom_text_active": bool(custom_text),
        "default_text": native["text"] or DEFAULT_SLOT_TEXTS.get(slot_key, ""),
        "rows": effective_rows,
        "fixed_rows": BUILTIN_FIXED_BUTTONS.get(slot_key, []),
        "media_note": native["media_note"],
        "group_preview_btn": bool(group_preview_btn),
        "source": source,
        "has_exact_override": bool(exact_entry),
    }


def get_slot_custom_text(
    slot_key: str,
    chat_id: int = 0,
    *,
    default_text: str = "",
    vars_map: dict[str, Any] | None = None,
) -> str:
    """Return saved custom HTML message text for `(slot_key, chat_id)` (or `default_text`), substituting placeholders."""
    entry = _get_entry(slot_key, chat_id, fallback_global=True)
    txt = ""
    if isinstance(entry, dict) and isinstance(entry.get("text"), str) and entry["text"].strip():
        txt = entry["text"].strip()
    if not txt:
        txt = default_text
    if txt and vars_map:
        for k, v in vars_map.items():
            txt = txt.replace("{" + str(k) + "}", str(v)).replace("{{" + str(k) + "}}", str(v))
    return txt


def is_group_preview_enabled(slot_key: str, chat_id: int = 0) -> bool:
    entry = _get_entry(slot_key, chat_id, fallback_global=True)
    if isinstance(entry, dict) and "group_preview_btn" in entry:
        return bool(entry["group_preview_btn"])
    return slot_key in DEFAULT_GROUP_PREVIEW_SLOTS


def get_slot_rows(slot_key: str, chat_id: int = 0, *, fallback_global: bool = True) -> list[list[dict[str, Any]]]:
    entry = _get_entry(slot_key, chat_id, fallback_global=fallback_global)
    if isinstance(entry, dict) and entry.get("rows"):
        return normalize_button_rows(entry["rows"])
    return []


def get_slot_rows_exact(slot_key: str, chat_id: int = 0) -> list[list[dict[str, Any]]]:
    st = get_slot_full_state(slot_key, chat_id)
    return st["rows"]


def count_slot_buttons(slot_key: str, chat_id: int = 0) -> int:
    rows = get_slot_rows(slot_key, chat_id, fallback_global=True)
    return sum(len(r) for r in rows)


def get_all_configured_counts(chat_id: int = 0) -> dict[str, int]:
    out: dict[str, int] = {}
    for sk in SLOT_MAP:
        entry = _get_entry(sk, chat_id, fallback_global=True)
        if isinstance(entry, dict):
            n = sum(len(r) for r in normalize_button_rows(entry.get("rows") or []))
            if n > 0 or (isinstance(entry.get("text"), str) and entry["text"].strip()):
                out[sk] = max(1, n)
    return out


def remember_custom_emoji(emoji_id: str, emoji: str = "", name: str = "") -> None:
    ceid = str(emoji_id or "").strip()
    if not ceid.isdigit():
        return
    store = _load_store()
    lst = [x for x in (store.get("custom_emojis") or []) if isinstance(x, dict) and str(x.get("id")) != ceid]
    lst.insert(0, {"id": ceid, "emoji": (emoji or "✨")[:8], "name": (name or f"Custom #{ceid[-4:]}")[:24]})
    store["custom_emojis"] = lst[:30]
    _save_store(store, reason="easy_buttons_emoji")


def get_saved_custom_emojis() -> list[dict[str, str]]:
    store = _load_store()
    return [x for x in (store.get("custom_emojis") or []) if isinstance(x, dict) and str(x.get("id", "")).isdigit()]


def _sync_native_bridges(
    slot_key: str,
    chat_id: int,
    rows: list[list[dict[str, Any]]],
    text_val: str | None = None,
) -> None:
    cid = int(chat_id or 0)
    if slot_key == "welcome_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import update_welcome_cfg
            ch: dict[str, Any] = {"welcome_buttons": rows, "welcome_buttons_raw": rows_to_dm_source(rows)}
            if text_val is not None:
                ch["welcome_text"] = text_val
            update_welcome_cfg(cid, **ch)
    elif slot_key == "leave_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import update_leave_cfg
            ch = {"leave_buttons": rows, "leave_buttons_raw": rows_to_dm_source(rows)}
            if text_val is not None:
                ch["leave_text"] = text_val
            update_leave_cfg(cid, **ch)
    elif slot_key in ("night_mode_on", "day_mode_on") and cid != 0 and text_val is not None:
        with contextlib.suppress(Exception):
            from app.handlers.quiet_notif_custom import update_quiet_notif_cfg
            update_quiet_notif_cfg(cid, "day" if slot_key == "day_mode_on" else "night", custom_msg=(text_val or None))
    elif slot_key == "yakeen_announcement" and text_val is not None:
        with contextlib.suppress(Exception):
            from app.services.yakeen_announcement_scheduler import load_yakeen_config, save_yakeen_config
            ykc = load_yakeen_config()
            ykc["custom_footer"] = text_val[:400]
            save_yakeen_config(ykc)
    elif slot_key == "scholars_studio_cta" and text_val is not None:
        with contextlib.suppress(Exception):
            from app.handlers.scholars_studio import load_studio_config, save_studio_config
            sc = load_studio_config()
            if text_val.strip():
                sc["caption"] = text_val.strip()
            save_studio_config(sc)
    elif slot_key.startswith("promo:"):
        with contextlib.suppress(Exception):
            pcid = int(slot_key.split(":", 1)[1])
            from app.handlers import promo_hub as _ph
            _ph.set_fields(pcid, buttons=rows)
    elif slot_key.startswith("ui:"):
        with contextlib.suppress(Exception):
            uikey = slot_key.split(":", 1)[1]
            from app.handlers import group_ui_studio as _gui
            gui_rows = []
            for r_idx, r in enumerate(rows):
                gr = []
                for c_idx, b in enumerate(r):
                    it: dict[str, Any] = {"text": _display_button_text(b)}
                    if b["type"] in ("url", "web_app"):
                        it["url"] = b["value"]
                    elif b["type"] in ("popup", "alert", "copy"):
                        cb = f"ebpop:{slot_key}:0:{r_idx}:{c_idx}"
                        if len(cb.encode("utf-8")) > 64:
                            h = hashlib.sha1(f"{slot_key}:0".encode()).hexdigest()[:12]
                            cb = f"ebpop:#{h}:{r_idx}:{c_idx}"
                        it["callback_data"] = cb
                    if b.get("style"):
                        it["style"] = b["style"]
                    if b.get("icon_custom_emoji_id"):
                        it["icon_custom_emoji_id"] = b["icon_custom_emoji_id"]
                    gr.append(it)
                if gr:
                    gui_rows.append(gr)
            save_kw: dict[str, Any] = {
                "custom_buttons_json": json.dumps(gui_rows, ensure_ascii=False),
                "buttons_set": 1 if gui_rows else 0,
                "enabled": 1,
            }
            if text_val is not None and text_val.strip():
                save_kw["custom_text"] = text_val.strip()
            _gui._save_sync(uikey, **save_kw)


def save_slot_card(
    slot_key: str,
    *,
    chat_id: int = 0,
    rows_raw: Any = None,
    text: str | None = None,
    group_preview_btn: bool | None = None,
) -> dict[str, Any]:
    """Save complete card (Message Text + Buttons + Group Read-Only Preview toggle) & sync Vault + native bridges!"""
    store = _load_store()
    skey = make_storage_key(slot_key, chat_id)
    prev = store.setdefault("slots", {}).get(skey)
    if not isinstance(prev, dict):
        prev = {}

    if rows_raw is not None:
        clean_rows = normalize_button_rows(rows_raw)
    else:
        clean_rows = normalize_button_rows(prev.get("rows") or [])

    if text is not None:
        clean_text = str(text).strip()[:4000]
        # If text is identical to built-in default text, clear custom override so defaults stay clean
        def_txt = DEFAULT_SLOT_TEXTS.get(slot_key, "").strip()
        if clean_text and def_txt and clean_text == def_txt:
            clean_text = ""
    else:
        clean_text = str(prev.get("text") or "").strip()

    if group_preview_btn is not None:
        gpb = bool(group_preview_btn)
    elif "group_preview_btn" in prev:
        gpb = bool(prev["group_preview_btn"])
    else:
        gpb = slot_key in DEFAULT_GROUP_PREVIEW_SLOTS

    meta = SLOT_MAP.get(slot_key) or {}
    store["slots"][skey] = {
        "slot": slot_key,
        "chat_id": int(chat_id or 0),
        "label": meta.get("label") or slot_key,
        "text": clean_text,
        "rows": clean_rows,
        "group_preview_btn": gpb,
        "updated_ts": time.time(),
    }

    for r in clean_rows:
        for b in r:
            if b.get("icon_custom_emoji_id"):
                remember_custom_emoji(b["icon_custom_emoji_id"], b.get("emoji", ""), b.get("text", "")[:16])

    _save_store(store, reason=f"easy_card_{slot_key[:20]}")
    _sync_native_bridges(slot_key, chat_id, clean_rows, text_val=(clean_text if text is not None else None))
    return get_slot_full_state(slot_key, chat_id)


def save_slot_rows(slot_key: str, rows_raw: Any, *, chat_id: int = 0) -> list[list[dict[str, Any]]]:
    st = save_slot_card(slot_key, chat_id=chat_id, rows_raw=rows_raw)
    return st["rows"]


def clear_slot_rows(slot_key: str, *, chat_id: int = 0) -> None:
    save_slot_card(slot_key, chat_id=chat_id, rows_raw=[])


def reset_slot_all(slot_key: str, *, chat_id: int = 0) -> dict[str, Any]:
    store = _load_store()
    store.setdefault("slots", {}).pop(make_storage_key(slot_key, chat_id), None)
    _save_store(store, reason=f"easy_reset_{slot_key[:18]}")
    _sync_native_bridges(slot_key, chat_id, [], text_val="")
    return get_slot_full_state(slot_key, chat_id)


# ==============================================================================
# TELEGRAM KEYBOARD BUILDERS + PREVIEW GROUP PREVIEW BUTTON!
# ==============================================================================
def _display_button_text(b: dict[str, Any]) -> str:
    txt = str(b.get("text") or "Button").strip()
    em = str(b.get("emoji") or "").strip()
    if b.get("icon_custom_emoji_id"):
        return txt[:64]
    if em and not txt.startswith(em):
        return f"{em} {txt}"[:64]
    return txt[:64]


def _make_ptb_button(
    b: dict[str, Any],
    *,
    slot_key: str,
    chat_id: int,
    row_idx: int,
    col_idx: int,
    is_group: bool = True,
) -> InlineKeyboardButton | None:
    btype = b.get("type", "url")
    label = _display_button_text(b)
    val = str(b.get("value") or "").strip()
    kwargs: dict[str, Any] = {"text": label}

    if btype == "url":
        if not val:
            return None
        kwargs["url"] = val
    elif btype == "web_app":
        if not val:
            return None
        if is_group:
            kwargs["url"] = val
        else:
            kwargs["web_app"] = WebAppInfo(url=val)
    elif btype == "copy":
        if not val:
            return None
        if CopyTextButton is not None:
            kwargs["copy_text"] = CopyTextButton(text=val[:256])
        else:
            cb = f"ebpop:{slot_key}:{int(chat_id or 0)}:{row_idx}:{col_idx}"
            if len(cb.encode("utf-8")) > 64:
                h = hashlib.sha1(f"{slot_key}:{int(chat_id or 0)}".encode()).hexdigest()[:12]
                cb = f"ebpop:#{h}:{row_idx}:{col_idx}"
            kwargs["callback_data"] = cb
    elif btype in ("popup", "alert"):
        cb = f"ebpop:{slot_key}:{int(chat_id or 0)}:{row_idx}:{col_idx}"
        if len(cb.encode("utf-8")) > 64:
            h = hashlib.sha1(f"{slot_key}:{int(chat_id or 0)}".encode()).hexdigest()[:12]
            cb = f"ebpop:#{h}:{row_idx}:{col_idx}"
        kwargs["callback_data"] = cb
    else:
        return None

    if b.get("style") in VALID_STYLES:
        kwargs["style"] = b["style"]
    if b.get("icon_custom_emoji_id"):
        kwargs["icon_custom_emoji_id"] = str(b["icon_custom_emoji_id"])

    try:
        return InlineKeyboardButton(**kwargs)
    except TypeError:
        kwargs.pop("icon_custom_emoji_id", None)
        try:
            return InlineKeyboardButton(**kwargs)
        except TypeError:
            kwargs.pop("style", None)
            try:
                return InlineKeyboardButton(**kwargs)
            except Exception:
                return None
    except Exception:
        return None



_CACHED_BOT_USERNAME: str = ""


def set_cached_bot_username(username: str | None) -> None:
    global _CACHED_BOT_USERNAME
    un = str(username or "").strip().lstrip("@")
    if un:
        _CACHED_BOT_USERNAME = un


def get_cached_bot_username() -> str:
    if _CACHED_BOT_USERNAME:
        return _CACHED_BOT_USERNAME
    for env_k in ("BOT_USERNAME", "TELEGRAM_BOT_USERNAME"):
        v = str(os.environ.get(env_k) or "").strip().lstrip("@")
        if v:
            return v
    with contextlib.suppress(Exception):
        from app.services.join_request_autodm import _TURBO_BOT_USERNAME
        if _TURBO_BOT_USERNAME:
            return str(_TURBO_BOT_USERNAME).strip().lstrip("@")
    return "Elisha_m_bot"


def encode_preview_start_arg(slot_key: str, chat_id: int = 0) -> str:
    """Encode `(slot_key, chat_id)` into a <=64-char Telegram `/start` deep-link payload (`cprev_...`)."""
    sk = str(slot_key or "yakeen_announcement").strip()
    cid = int(chat_id or 0)
    cid_tok = f"m{abs(cid)}" if cid < 0 else str(cid)
    clean_sk = re.sub(r"[^A-Za-z0-9_-]", "_", sk)
    direct = f"cprev_{clean_sk}__{cid_tok}"
    if sk == clean_sk and len(direct) <= 64:
        return direct
    short_h = hashlib.sha1(f"{sk}|{cid}".encode("utf-8")).hexdigest()[:14]
    code = f"cprev_h_{short_h}"
    store = _load_store()
    pmap = store.setdefault("preview_codes", {})
    if isinstance(pmap, dict):
        pmap[short_h] = {"slot": sk, "cid": cid}
        if len(pmap) > 400:
            for old_k in list(pmap.keys())[:-300]:
                pmap.pop(old_k, None)
        _save_store(store, reason="preview_code")
    return code


def decode_preview_start_arg(arg: str) -> tuple[str, int] | None:
    """Decode `cprev_...` payload back to `(slot_key, chat_id)`."""
    raw = str(arg or "").strip()
    if not raw.startswith("cprev_"):
        return None
    body = raw[len("cprev_"):]
    if body.startswith("h_"):
        h = body[2:]
        store = _load_store()
        pmap = store.get("preview_codes") or {}
        rec = pmap.get(h) if isinstance(pmap, dict) else None
        if isinstance(rec, dict) and rec.get("slot"):
            return str(rec["slot"]), int(rec.get("cid") or 0)
        return None
    if "__" not in body:
        return (body, 0) if body else None
    sk, cid_tok = body.rsplit("__", 1)
    if not sk:
        return None
    try:
        if cid_tok.startswith("m") and cid_tok[1:].isdigit():
            return sk, -int(cid_tok[1:])
        if cid_tok.isdigit():
            return sk, int(cid_tok)
    except ValueError:
        return None
    return sk, 0


_YAKEEN_BATCH_META: list[tuple[str, str, str, str]] = [
    ("nrts", "NRTS", "yakeen_nrts", "get_upcoming_nrts_message"),
    ("yakeen", "YAKEEN 2.0", "yakeen_2", "get_upcoming_yakeen_message"),
    ("yakeen3", "YAKEEN 3.0", "yakeen_3", "get_upcoming_yakeen3_message"),
    ("yakeen4", "YAKEEN 4.0", "yakeen_4", "get_upcoming_yakeen4_message"),
    ("abhiyaan700", "ABHIYAAN 700+", "yakeen_abhiyaan", "get_upcoming_abhiyaan700_message"),
]

_YAKEEN_BATCH_SLOT_TO_KEY: dict[str, str] = {
    "yakeen_nrts": "nrts",
    "yakeen_2": "yakeen",
    "yakeen_3": "yakeen3",
    "yakeen_4": "yakeen4",
    "yakeen_abhiyaan": "abhiyaan700",
}


def get_yakeen_batch_previews(chat_id: int = 0) -> dict[str, dict[str, Any]]:
    """Build interactive preview payloads for all 5 Yakeen/NEET test batches using live upcoming test data."""
    cid = int(chat_id or 0)
    custom_footer = get_slot_custom_text("yakeen_announcement", cid, default_text="")
    base_extra_rows = get_slot_rows("yakeen_announcement", cid, fallback_global=True)
    out: dict[str, dict[str, Any]] = {}

    yas_mod = None
    with contextlib.suppress(Exception):
        from app.services import yakeen_announcement_scheduler as _yas
        yas_mod = _yas

    for bkey, blabel, extra_slot, getter_name in _YAKEEN_BATCH_META:
        live_html = ""
        if yas_mod is not None:
            with contextlib.suppress(Exception):
                getter = getattr(yas_mod, getter_name, None)
                if callable(getter):
                    raw_msg, _ = getter()
                    if raw_msg:
                        live_html = yas_mod.format_test_announcement_html(raw_msg, batch_label=blabel)

        if not live_html:
            live_html = (
                "╭━━━━━━━━━━━━━━━━━━━━━━╮\n"
                f"  🎯 <b>NEET TEST RADAR • {blabel}</b>\n"
                "╰━━━━━━━━━━━━━━━━━━━━━━╯\n"
                f"<blockquote>No upcoming {blabel} test is currently scheduled.\n"
                "Once a test is added in the planner, its syllabus &amp; countdown appear here.</blockquote>\n"
                "<i>Tap any batch button below to switch ↓</i>"
            )

        if custom_footer and custom_footer not in live_html:
            live_html = f"{live_html}\n\n{custom_footer}"

        batch_extra_rows = get_slot_rows(extra_slot, cid, fallback_global=True)
        out[bkey] = {
            "key": bkey,
            "label": blabel,
            "extra_slot": extra_slot,
            "html": live_html,
            "rows": list(base_extra_rows) + list(batch_extra_rows),
        }
    return out


def build_readonly_preview_url(slot_key: str, chat_id: int = 0) -> str:
    """Public PREVIEW preview link for ALL group members (zero edit/change capabilities!)."""
    base = get_public_base_url()
    params = {
        "mode": "preview",
        "slot": str(slot_key or "yakeen_announcement"),
        "cid": str(int(chat_id or 0)),
    }
    return f"{base}/button-studio?{urlencode(params)}"


def make_group_readonly_preview_button(slot_key: str, chat_id: int = 0) -> InlineKeyboardButton:
    bot_un = get_cached_bot_username()
    arg = encode_preview_start_arg(slot_key, chat_id)
    deep_url = f"https://t.me/{bot_un}?start={arg}"
    try:
        return InlineKeyboardButton("👁 Preview Card", url=deep_url, style="primary")
    except TypeError:
        return InlineKeyboardButton("👁 Preview Card", url=deep_url)


def build_easy_buttons_rows(
    slot_key: str,
    chat_id: int = 0,
    *,
    is_group: bool = True,
    fallback_global: bool = True,
    include_group_preview: bool = True,
) -> list[list[InlineKeyboardButton]]:
    rows = get_slot_rows(slot_key, chat_id, fallback_global=fallback_global)
    store = _load_store()
    slots = store.get("slots") or {}
    eff_cid = int(chat_id or 0) if (int(chat_id or 0) != 0 and make_storage_key(slot_key, chat_id) in slots) else 0

    ptb_rows: list[list[InlineKeyboardButton]] = []
    for r_idx, row in enumerate(rows):
        prow: list[InlineKeyboardButton] = []
        for c_idx, b in enumerate(row):
            btn = _make_ptb_button(
                b,
                slot_key=slot_key,
                chat_id=eff_cid,
                row_idx=r_idx,
                col_idx=c_idx,
                is_group=is_group,
            )
            if btn is not None:
                prow.append(btn)
        if prow:
            ptb_rows.append(prow)

    if is_group and include_group_preview and is_group_preview_enabled(slot_key, chat_id):
        ptb_rows.append([make_group_readonly_preview_button(slot_key, chat_id)])

    return ptb_rows


def build_easy_buttons_markup(
    slot_key: str,
    chat_id: int = 0,
    *,
    is_group: bool = True,
    fallback_global: bool = True,
    include_group_preview: bool = True,
) -> InlineKeyboardMarkup | None:
    rows = build_easy_buttons_rows(
        slot_key,
        chat_id,
        is_group=is_group,
        fallback_global=fallback_global,
        include_group_preview=include_group_preview,
    )
    return InlineKeyboardMarkup(rows) if rows else None


def merge_easy_buttons(
    slot_key: str | list[str] | tuple[str, ...],
    chat_id: int = 0,
    base_markup: InlineKeyboardMarkup | None = None,
    *,
    is_group: bool = True,
    prepend: bool = False,
    include_group_preview: bool = True,
    preview_slot: str | None = None,
) -> InlineKeyboardMarkup | None:
    keys = [slot_key] if isinstance(slot_key, str) else list(slot_key)
    extra_rows: list[list[InlineKeyboardButton]] = []
    eff_preview_slot: str | None = preview_slot
    for sk in keys:
        if sk:
            if eff_preview_slot is None:
                eff_preview_slot = sk
            extra_rows.extend(
                build_easy_buttons_rows(
                    sk,
                    chat_id,
                    is_group=is_group,
                    fallback_global=True,
                    include_group_preview=False,
                )
            )

    if is_group and include_group_preview and eff_preview_slot and is_group_preview_enabled(eff_preview_slot, chat_id):
        # Avoid duplicating preview button if base_markup already has one
        already_has_prev = False
        if base_markup is not None and getattr(base_markup, "inline_keyboard", None):
            for _r in base_markup.inline_keyboard:
                for _b in _r:
                    if "start=cprev_" in str(getattr(_b, "url", "") or ""):
                        already_has_prev = True
                        break
        if not already_has_prev:
            extra_rows.append([make_group_readonly_preview_button(eff_preview_slot, chat_id)])

    if not extra_rows:
        return base_markup

    base_rows: list[list[InlineKeyboardButton]] = []
    if base_markup is not None and getattr(base_markup, "inline_keyboard", None):
        base_rows = [list(r) for r in base_markup.inline_keyboard]

    combined = (extra_rows + base_rows) if prepend else (base_rows + extra_rows)
    return InlineKeyboardMarkup(combined) if combined else None


def lookup_popup_button(slot_ref: str, chat_id: int, row_idx: int, col_idx: int) -> dict[str, Any] | None:
    store = _load_store()
    slots = store.get("slots") or {}
    entry = None
    if slot_ref.startswith("#"):
        h = slot_ref[1:]
        for k, v in slots.items():
            if isinstance(v, dict):
                sk = str(v.get("slot") or k.split("::", 1)[0])
                cid = int(v.get("chat_id") or 0)
                if hashlib.sha1(f"{sk}:{cid}".encode()).hexdigest()[:12] == h:
                    entry = v
                    break
    else:
        entry = slots.get(make_storage_key(slot_ref, chat_id)) or slots.get(make_storage_key(slot_ref, 0))
    if not isinstance(entry, dict):
        return None
    rows = entry.get("rows") or []
    try:
        return rows[int(row_idx)][int(col_idx)]
    except (IndexError, TypeError, ValueError):
        return None


def rows_to_dm_source(rows: list[list[dict[str, Any]]]) -> str:
    lines: list[str] = []
    for row in rows:
        parts: list[str] = []
        for b in row:
            t = _display_button_text(b)
            bt = b.get("type", "url")
            v = b.get("value", "")
            if bt == "popup":
                rhs = f"popup: {v}"
            elif bt == "alert":
                rhs = f"alert: {v}"
            elif bt == "copy":
                rhs = f"copy: {v}"
            elif bt == "web_app":
                rhs = f"webapp: {v}"
            else:
                rhs = v
            st = b.get("style")
            color_lbl = {"primary": "blue", "success": "green", "danger": "red"}.get(str(st or ""), "")
            seg = f"{t} - {rhs}"
            if color_lbl:
                seg += f" | {color_lbl}"
            parts.append(seg)
        if parts:
            lines.append(" && ".join(parts))
    return "\n".join(lines)


def parse_easy_buttons_text(raw: str, entities: Any = None) -> tuple[list[list[dict[str, Any]]], list[str]]:
    text = str(raw or "").strip()
    if not text:
        return [], ["Empty button list."]

    rows: list[list[dict[str, Any]]] = []
    errors: list[str] = []

    for line_no, raw_line in enumerate(text.splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        segs = re.split(r"\s*(?:&&|\|\|)\s*", line)
        row_btns: list[dict[str, Any]] = []
        for seg in segs:
            seg = seg.strip()
            if not seg:
                continue

            style = ""
            m_col = re.search(r"\s*\|\s*(red|green|blue|primary|success|danger|default)\s*$", seg, re.I)
            if m_col:
                c_tok = m_col.group(1).lower()
                style = {"red": "danger", "danger": "danger", "green": "success", "success": "success", "blue": "primary", "primary": "primary"}.get(c_tok, "")
                seg = seg[: m_col.start()].strip()

            title, target = "", ""
            m_sep = re.search(r"\s+[-–—|]\s+|\s*\|\s*", seg)
            if m_sep:
                title = seg[: m_sep.start()].strip()
                target = seg[m_sep.end() :].strip()
            elif "-" in seg:
                m_t = re.search(r"\s*-\s*(?=(?:https?://|t\.me/|telegram\.me/|www\.|@|popup:|alert:|copy:|webapp:))", seg, re.I)
                if m_t:
                    title = seg[: m_t.start()].strip()
                    target = seg[m_t.end() :].strip()

            if not title or not target:
                errors.append(f"Line {line_no}: could not parse `{seg[:42]}`")
                continue

            low = target.lower()
            if low.startswith("popup:"):
                b = normalize_button_item({"type": "popup", "text": title, "value": target[6:].strip(), "style": style})
            elif low.startswith("alert:"):
                b = normalize_button_item({"type": "alert", "text": title, "value": target[6:].strip(), "style": style})
            elif low.startswith("copy:"):
                b = normalize_button_item({"type": "copy", "text": title, "value": target[5:].strip(), "style": style})
            elif low.startswith("webapp:"):
                b = normalize_button_item({"type": "web_app", "text": title, "value": target[7:].strip(), "style": style})
            else:
                b = normalize_button_item({"type": "url", "text": title, "value": target, "style": style})

            if b is None:
                errors.append(f"Line {line_no}: invalid link/value for `{title[:28]}`")
                continue
            row_btns.append(b)
        if row_btns:
            rows.append(row_btns)

    return rows, errors


def _signing_secret() -> bytes:
    tok = (os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "elisha-btn-studio-v118").strip()
    return hashlib.sha256(f"elisha_button_studio_v118:{tok}".encode("utf-8")).digest()


def sign_studio_token(user_id: int, slot_key: str, chat_id: int = 0, *, ttl_sec: int = 7 * 86400) -> str:
    exp = int(time.time()) + int(ttl_sec)
    payload = f"{int(user_id)}|{slot_key}|{int(chat_id or 0)}|{exp}"
    sig = hmac.new(_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{int(user_id)}.{exp}.{sig}"


def verify_studio_token(token: str, slot_key: str, chat_id: int = 0) -> int | None:
    try:
        parts = str(token or "").strip().split(".")
        if len(parts) != 3:
            return None
        uid = int(parts[0])
        exp = int(parts[1])
        sig = parts[2]
        if exp < int(time.time()):
            return None
        for sk_cand in (slot_key, "*"):
            for cid_cand in (int(chat_id or 0), 0):
                payload = f"{uid}|{sk_cand}|{cid_cand}|{exp}"
                expected = hmac.new(_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
                if hmac.compare_digest(sig, expected):
                    return uid
        return None
    except Exception:
        return None


def get_public_base_url() -> str:
    try:
        from app.handlers.miniapp_command import get_miniapp_url
        u = get_miniapp_url()
        if u and u.startswith("https://"):
            return u.rstrip("/")
    except Exception:
        pass
    for k in ("MINIAPP_URL", "RENDER_EXTERNAL_URL"):
        v = (os.environ.get(k) or "").strip()
        if v.startswith("https://"):
            return v.rstrip("/")
    return "https://app.elishaacademy.dpdns.org"


def build_studio_webapp_url(
    *,
    user_id: int,
    slot_key: str = "yakeen_announcement",
    chat_id: int = 0,
    title: str = "",
    allow_all_slots: bool = False,
    mode: str = "edit",
) -> str:
    base = get_public_base_url()
    tok = sign_studio_token(int(user_id), "*", 0)
    params = {
        "slot": str(slot_key or "yakeen_announcement"),
        "cid": str(int(chat_id or 0)),
        "tk": tok,
        "scope": "all" if allow_all_slots else "single",
        "mode": "preview" if str(mode).lower() == "preview" else "edit",
    }
    if title:
        params["title"] = str(title)[:60]
    return f"{base}/button-studio?{urlencode(params)}"


# ==============================================================================
# LIVE GROUP CARD SNAPSHOT & COMPLETE PREVIEW ENGINE (v119.0)
# Captures exact Image Card (file_id) + exact Text/Caption + ALL Buttons from
# every sent group card so Mini App Preview shows the 100% real group card!
# ==============================================================================
_IMAGE_GEN_SLOTS: set[str] = {
    "night_mode_on", "night_mode_off",
    "day_mode_on", "day_mode_off",
    "quiet_mode_on", "quiet_mode_off",
    "daily_countdown_group", "countdown_dm_broadcast",
    "scholars_studio_cta", "scholars_promo_post",
    "yakeen_cmd", "rts_cmd",
}


def extract_buttons_from_markup(markup: Any) -> list[list[dict[str, Any]]]:
    """Serialize any PTB InlineKeyboardMarkup into clean button dicts (excluding recursive cprev_ buttons)."""
    if markup is None:
        return []
    kb = getattr(markup, "inline_keyboard", None)
    if not kb:
        return []
    out: list[list[dict[str, Any]]] = []
    for row in kb:
        clean_row: list[dict[str, Any]] = []
        for btn in row:
            url = str(getattr(btn, "url", None) or "").strip()
            if "start=cprev_" in url:
                continue  # Never show recursive Preview Card button inside preview!
            txt = str(getattr(btn, "text", None) or "").strip()
            if not txt:
                continue
            cb = str(getattr(btn, "callback_data", None) or "").strip()
            style = str(getattr(btn, "style", None) or "").strip().lower()
            ceid = str(getattr(btn, "icon_custom_emoji_id", None) or "").strip()
            copy_obj = getattr(btn, "copy_text", None)
            webapp_obj = getattr(btn, "web_app", None)

            item: dict[str, Any] = {"text": txt[:64]}
            if url:
                item["type"] = "url"
                item["value"] = url
            elif webapp_obj is not None and getattr(webapp_obj, "url", None):
                item["type"] = "web_app"
                item["value"] = str(webapp_obj.url)
            elif copy_obj is not None and getattr(copy_obj, "text", None):
                item["type"] = "copy"
                item["value"] = str(copy_obj.text)
            elif cb.startswith("ebpop:"):
                # Resolve original popup/alert payload so preview shows the real popup text!
                parts = cb.split(":")
                b_orig = None
                with contextlib.suppress(Exception):
                    if len(parts) == 4 and parts[1].startswith("#"):
                        b_orig = lookup_popup_button(parts[1], 0, int(parts[2]), int(parts[3]))
                    elif len(parts) >= 5:
                        b_orig = lookup_popup_button(":".join(parts[1:-3]), int(parts[-3]), int(parts[-2]), int(parts[-1]))
                if isinstance(b_orig, dict):
                    item["type"] = b_orig.get("type", "popup")
                    item["value"] = str(b_orig.get("value") or "")
                else:
                    item["type"] = "popup"
                    item["value"] = txt
            elif cb.startswith("elisha_test_select_"):
                item["type"] = "batch"
                item["batch_key"] = cb.replace("elisha_test_select_", "", 1)
                item["value"] = cb
            else:
                item["type"] = "action"
                item["value"] = f"Interactive group button: {txt}"

            if style in VALID_STYLES:
                item["style"] = style
            if ceid and ceid.isdigit():
                item["icon_custom_emoji_id"] = ceid
            clean_row.append(item)
        if clean_row:
            out.append(clean_row)
    return out


def extract_media_from_message(sent_message: Any) -> tuple[str, str]:
    """Return `(file_id, media_kind)` from a sent PTB Message if it has photo/animation/video/document thumb."""
    if sent_message is None:
        return "", ""
    photos = getattr(sent_message, "photo", None)
    if photos:
        try:
            fid = str(photos[-1].file_id or "").strip()
            if fid:
                return fid, "photo"
        except Exception:
            pass
    anim = getattr(sent_message, "animation", None)
    if anim is not None:
        thumb = getattr(anim, "thumbnail", None) or getattr(anim, "thumb", None)
        if thumb is not None and getattr(thumb, "file_id", None):
            return str(thumb.file_id), "photo"
        if getattr(anim, "file_id", None):
            return str(anim.file_id), "animation"
    vid = getattr(sent_message, "video", None)
    if vid is not None:
        thumb = getattr(vid, "thumbnail", None) or getattr(vid, "thumb", None)
        if thumb is not None and getattr(thumb, "file_id", None):
            return str(thumb.file_id), "photo"
    return "", ""


def capture_live_group_card(
    slot_key: str,
    chat_id: int = 0,
    *,
    text: str | None = None,
    sent_message: Any = None,
    media_file_id: str | None = None,
    media_kind: str = "photo",
    reply_markup: Any = None,
    meta_vars: dict[str, Any] | None = None,
) -> None:
    """Capture the exact Image Card + Text/Caption + ALL Buttons from a sent group message."""
    try:
        sk = str(slot_key or "").strip()
        if not sk:
            return
        cid = int(chat_id or 0)
        fid = str(media_file_id or "").strip()
        mkind = str(media_kind or "photo").strip()
        if not fid and sent_message is not None:
            fid, mkind = extract_media_from_message(sent_message)

        eff_text = str(text or "").strip()
        if not eff_text and sent_message is not None:
            eff_text = str(
                getattr(sent_message, "caption_html", None)
                or getattr(sent_message, "text_html", None)
                or getattr(sent_message, "caption", None)
                or getattr(sent_message, "text", None)
                or ""
            ).strip()

        eff_rm = reply_markup if reply_markup is not None else getattr(sent_message, "reply_markup", None)
        btns = extract_buttons_from_markup(eff_rm)

        snap: dict[str, Any] = {
            "slot": sk,
            "chat_id": cid,
            "text": eff_text[:4000],
            "media_file_id": fid,
            "media_kind": mkind if fid else "",
            "buttons": btns,
            "meta_vars": dict(meta_vars) if isinstance(meta_vars, dict) else {},
            "updated_ts": time.time(),
        }

        store = _load_store()
        snaps = store.setdefault("live_snapshots", {})
        if not isinstance(snaps, dict):
            snaps = {}
            store["live_snapshots"] = snaps

        snaps[make_storage_key(sk, cid)] = snap
        # Also keep a global fallback snapshot if none exists or this is newer
        if cid != 0:
            snaps[make_storage_key(sk, 0)] = snap
        # Keep store compact (<= 220 snapshots)
        if len(snaps) > 220:
            ordered = sorted(snaps.items(), key=lambda kv: float((kv[1] or {}).get("updated_ts", 0)))
            for old_k, _ in ordered[:-160]:
                snaps.pop(old_k, None)
        _save_store(store, reason=f"snap_{sk[:18]}")
    except Exception:
        pass


def get_live_snapshot(slot_key: str, chat_id: int = 0) -> dict[str, Any] | None:
    store = _load_store()
    snaps = store.get("live_snapshots") or {}
    if not isinstance(snaps, dict):
        return None
    cid = int(chat_id or 0)
    if cid != 0:
        s = snaps.get(make_storage_key(slot_key, cid))
        if isinstance(s, dict):
            return s
    s0 = snaps.get(make_storage_key(slot_key, 0))
    return s0 if isinstance(s0, dict) else None


def resolve_preview_variables(
    text: str,
    slot_key: str,
    chat_id: int = 0,
    *,
    extra_vars: dict[str, Any] | None = None,
) -> str:
    """Resolve `{start}`, `{end}`, `{mode}`, `{group_name}`, `{first_name}`, `{actor}` cleanly for preview."""
    out = str(text or "")
    if not out:
        return out
    is_day = slot_key.startswith("day_mode")
    vmap: dict[str, str] = {
        "start": "9:00 AM" if is_day else "11:00 PM",
        "end": "5:00 PM" if is_day else "6:00 AM",
        "mode": "Class Mode" if is_day else "Night Mode",
        "group_name": "Scholar's Kingdom",
        "first_name": "Student",
        "full_name": "Student",
        "actor": "Group Admin",
    }
    snap = get_live_snapshot(slot_key, chat_id)
    if isinstance(snap, dict) and isinstance(snap.get("meta_vars"), dict):
        for k, v in snap["meta_vars"].items():
            if v:
                vmap[str(k)] = str(v)
    if isinstance(extra_vars, dict):
        for k, v in extra_vars.items():
            if v is not None and str(v).strip():
                vmap[str(k)] = str(v)
    for k, v in vmap.items():
        out = out.replace("{" + k + "}", v).replace("{{" + k + "}}", v)
    return out


def slot_has_image_card(slot_key: str, chat_id: int = 0) -> bool:
    """True when this slot can render a real image card via `/api/button-studio/media`."""
    sk = str(slot_key or "").strip()
    cid = int(chat_id or 0)
    snap = get_live_snapshot(sk, cid)
    if isinstance(snap, dict) and snap.get("media_file_id"):
        return True
    if sk in ("night_mode_on", "day_mode_on"):
        with contextlib.suppress(Exception):
            from app.handlers.quiet_notif_custom import get_quiet_notif_cfg
            if not get_quiet_notif_cfg(cid, "day" if sk == "day_mode_on" else "night").get("with_card", True):
                return False
        return True
    if sk in _IMAGE_GEN_SLOTS:
        return True
    if sk == "welcome_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_welcome_cfg
            m = get_welcome_cfg(cid).get("welcome_media")
            if isinstance(m, dict) and m.get("file_id") and m.get("type") in ("photo", "animation"):
                return True
    if sk == "leave_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_leave_cfg
            m = get_leave_cfg(cid).get("leave_media")
            if isinstance(m, dict) and m.get("file_id") and m.get("type") in ("photo", "animation"):
                return True
    return False

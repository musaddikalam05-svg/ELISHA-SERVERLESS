from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import os
from pathlib import Path

from html import escape as html_escape
import json
import re
import time
import unicodedata
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
from typing import Any

from sqlalchemy import text
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ForceReply
from telegram.constants import ChatType
from telegram.error import BadRequest, Forbidden
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatMemberHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.db.session import SessionLocal

OWNER_ID = 8949872235
TABLE_SQL = """
CREATE TABLE IF NOT EXISTS advanced_group_settings (
    chat_id INTEGER NOT NULL,
    setting_key TEXT NOT NULL,
    setting_value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, setting_key)
)
"""

DEFAULTS: dict[str, Any] = {
    "media_photo": True, "media_video": True, "media_voice": True,
    "media_audio": True, "media_document": True, "media_sticker": True,
    "media_gif": True, "media_round_video": True, "media_contact": True,
    "media_location": True, "media_poll": True,
    "alpha_arabic": True, "alpha_cyrillic": True, "alpha_cjk": True,
    "alpha_korean": True, "alpha_latin": True, "alpha_devanagari": True,
    "adult_filter": False, "adult_names": False,
    "adult_media": False, "adult_media_action": "ban", "adult_media_mute_mins": 360,
    "max_length": 0, "min_length": 0, "max_mentions": 0, "max_hashtags": 0,
    "forwards_allowed": True, "delete_joined": False, "delete_left": False,
    "delete_pinned": False, "delete_chat_photo": False, "delete_commands": False,
    "block_channel_posts": False, "remove_channel_autoposts": False,
    "need_username": False, "need_photo": False, "no_name_links": False,
    "bio_link_detector": False,
    "must_join_channel": "", "lock_general_topic": False,
    "banned_words": [], "banned_words_enabled": False,
    "blocked_ids": [], "custom_commands": {},
    "magic_triggers": {}, "admin_call": False, "admin_call_cooldown": 60,
    "log_channel": 0,
    "permission_messages": True, "permission_photos": True,
    "permission_videos": True, "permission_audio": True, "permission_voice": True,
    "permission_round_video": True, "permission_files": True, "permission_polls": False,
    "permission_stickers": True, "permission_links": False,
    "permission_invite": True, "permission_pin": False, "permission_change_info": False,
    "warn_limit": 5,
}

MEDIA_KEYS = [
    ("media_photo", "🖼 Photos"), ("media_video", "▶️ Videos"),
    ("media_voice", "🎙 Voice"), ("media_audio", "🎵 Audio"),
    ("media_document", "📎 Files"), ("media_sticker", "🎭 Stickers"),
    ("media_gif", "🎬 GIFs"), ("media_round_video", "⚪ Round videos"),
    ("media_contact", "＠ Contacts"), ("media_location", "📍 Location"),
    ("media_poll", "📊 Polls"),
]
ALPHA_KEYS = [
    ("alpha_arabic", "Arabic"), ("alpha_cyrillic", "Cyrillic"),
    ("alpha_cjk", "Chinese / Japanese"), ("alpha_korean", "Korean"),
    ("alpha_latin", "Latin (English letters)"), ("alpha_devanagari", "Devanagari (Hindi)"),
]
DELETE_KEYS = [
    ("delete_joined", "Joined messages"), ("delete_left", "Left messages"),
    ("delete_pinned", "Pinned messages"), ("delete_chat_photo", "Title/photo/other"),
    ("delete_commands", "Commands"),
]
PERMISSION_KEYS = [
    ("permission_messages", "💬 Messages"), ("permission_photos", "🖼 Photos"),
    ("permission_videos", "▶️ Videos"), ("permission_audio", "🎵 Audio"),
    ("permission_voice", "🎙 Voice"), ("permission_round_video", "⚪ Round videos"),
    ("permission_files", "📎 Files"), ("permission_polls", "📊 Polls"),
    ("permission_stickers", "🎭 Stickers / GIFs"), ("permission_links", "🔗 Link previews"),
    ("permission_invite", "➕ Invite users"), ("permission_pin", "📌 Pin messages"),
    ("permission_change_info", "📝 Change info"),
]

_TABLE_READY = False
_ADMIN_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}
_SETTINGS_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_SETTINGS_CACHE_TTL = 60.0



_ADV_PUNISHMENTS = ("mute", "ban", "kick", "delete")
_ADV_PUNISHMENT_LABELS = {
    "mute": "🔇 MUTE",
    "ban": "🔨 BAN",
    "kick": "👢 KICK",
    "delete": "🗑️ DELETE",
}
_ADV_DURATIONS = (10, 30, 60, 360, 720, 1440)
_ADV_STATE_FILE = Path(__file__).resolve().parents[2] / "more_settings_pun_dur.json"


def _adv_format_duration(mins: int) -> str:
    m = int(mins or 30)
    if m < 60:
        return f"{m}m"
    h, rem = divmod(m, 60)
    return f"{h}h" if rem == 0 else f"{h}h {rem}m"


def _adv_load_state() -> dict:
    import json
    try:
        data = json.loads(_ADV_STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _adv_save_state(data: dict) -> None:
    import json
    _ADV_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = _ADV_STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_ADV_STATE_FILE)
    try:
        import sync_state as _ss_adv
        _ss_adv.request_instant_sync("more_settings_blocks")
    except Exception:
        pass


def get_adv_punishment(group_id: int, key: str = "default") -> str:
    st = _adv_load_state()
    val = str(st.get(f"{int(group_id)}:{key}:pun", "mute")).lower()
    return val if val in _ADV_PUNISHMENTS else "mute"


def cycle_adv_punishment(group_id: int, key: str = "default") -> str:
    st = _adv_load_state()
    cur = get_adv_punishment(group_id, key)
    nxt = _ADV_PUNISHMENTS[(_ADV_PUNISHMENTS.index(cur) + 1) % len(_ADV_PUNISHMENTS)]
    st[f"{int(group_id)}:{key}:pun"] = nxt
    _adv_save_state(st)
    return nxt


def get_adv_duration(group_id: int, key: str = "default") -> int:
    st = _adv_load_state()
    try:
        v = int(st.get(f"{int(group_id)}:{key}:dur", 30))
        return v if v in _ADV_DURATIONS else 30
    except Exception:
        return 30


def cycle_adv_duration(group_id: int, key: str = "default") -> int:
    st = _adv_load_state()
    cur = get_adv_duration(group_id, key)
    nxt = _ADV_DURATIONS[(_ADV_DURATIONS.index(cur) + 1) % len(_ADV_DURATIONS)]
    st[f"{int(group_id)}:{key}:dur"] = nxt
    _adv_save_state(st)
    return nxt



def _adv_item_pd_row(group_id: int, item_key: str) -> list:
    from telegram import InlineKeyboardButton
    pun_lbl = _ADV_PUNISHMENT_LABELS.get(get_adv_punishment(group_id, item_key), "🔇 MUTE")
    dur_lbl = _adv_format_duration(get_adv_duration(group_id, item_key))
    safe_key = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(item_key))[:28] or "item"
    return [
        InlineKeyboardButton(
            f"⚖️ {pun_lbl}",
            callback_data=f"adv:{int(group_id)}:pun:{safe_key}",
        ),
        InlineKeyboardButton(
            f"⏱️ {dur_lbl}",
            callback_data=f"adv:{int(group_id)}:dur:{safe_key}",
        ),
    ]


_ADV_ITEM_PUNISHMENTS = ("off", "mute", "ban", "kick", "delete")
_ADV_ITEM_DURATIONS = (10, 30, 60, 360, 720, 1440)


def _adv_fmt_dur(mins: int) -> str:
    m = int(mins or 30)
    if m < 60:
        return f"{m}m"
    h, rem = divmod(m, 60)
    return f"{h}h" if rem == 0 else f"{h}h {rem}m"


def _adv_item_status_text(group_id: int, key: str) -> str:
    pun = get_adv_punishment(group_id, key)
    dur = _adv_fmt_dur(get_adv_duration(group_id, key))
    if pun == "off":
        return "Off"
    if pun == "mute":
        return f"Mute ({dur})"
    return pun.capitalize()


def _adv_cycle_item_pun(group_id: int, key: str) -> str:
    st = _adv_load_state()
    cur = str(st.get(f"{int(group_id)}:{key}:pun", "off")).lower()
    if cur not in _ADV_ITEM_PUNISHMENTS:
        cur = "off"
    nxt = _ADV_ITEM_PUNISHMENTS[(_ADV_ITEM_PUNISHMENTS.index(cur) + 1) % len(_ADV_ITEM_PUNISHMENTS)]
    st[f"{int(group_id)}:{key}:pun"] = nxt
    _adv_save_state(st)
    return nxt


def _adv_cycle_item_dur(group_id: int, key: str) -> int:
    return cycle_adv_duration(group_id, key)

def _adv_pun_dur_rows(group_id: int, key: str = "default") -> list:
    from telegram import InlineKeyboardButton
    pun_lbl = _ADV_PUNISHMENT_LABELS[get_adv_punishment(group_id, key)]
    dur_lbl = _adv_format_duration(get_adv_duration(group_id, key))
    return [
        [
            InlineKeyboardButton(
                f"⚖️ PUNISHMENT: {pun_lbl}",
                callback_data=f"adv:{int(group_id)}:pun:{key}",
            ),
            InlineKeyboardButton(
                f"⏱️ DURATION: {dur_lbl}",
                callback_data=f"adv:{int(group_id)}:dur:{key}",
            ),
        ]
    ]

async def _ensure() -> None:
    global _TABLE_READY
    if _TABLE_READY:
        return
    async with SessionLocal() as session:
        await session.execute(text(TABLE_SQL))
        await session.commit()
    _TABLE_READY = True


async def _all(chat_id: int) -> dict[str, Any]:
    cid = int(chat_id)
    now = time.monotonic()
    cached = _SETTINGS_CACHE.get(cid)
    if cached and now - cached[0] < _SETTINGS_CACHE_TTL:
        return cached[1]

    await _ensure()
    values = dict(DEFAULTS)
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT setting_key, setting_value FROM advanced_group_settings WHERE chat_id=:c"),
            {"c": cid},
        )
        for key, raw in result.fetchall():
            try:
                values[key] = json.loads(raw)
            except (TypeError, ValueError):
                pass
    _SETTINGS_CACHE[cid] = (now, values)
    return values


async def _get(chat_id: int, key: str) -> Any:
    values = await _all(chat_id)
    return values.get(key, DEFAULTS.get(key))


async def _set(chat_id: int, key: str, value: Any) -> None:
    await _ensure()
    cid = int(chat_id)
    raw = json.dumps(value, ensure_ascii=False)
    async with SessionLocal() as session:
        await session.execute(
            text("""INSERT INTO advanced_group_settings(chat_id,setting_key,setting_value,updated_at)
                    VALUES(:c,:k,:v,:t)
                    ON CONFLICT(chat_id,setting_key) DO UPDATE SET
                    setting_value=excluded.setting_value, updated_at=excluded.updated_at"""),
            {"c": cid, "k": key, "v": raw, "t": datetime.now(timezone.utc).isoformat()},
        )
        await session.commit()
    cached = _SETTINGS_CACHE.get(cid)
    if cached:
        cached[1][key] = value
        _SETTINGS_CACHE[cid] = (time.monotonic(), cached[1])


async def _get_bio_detector_state(chat_id: int) -> bool:
    """Read live per-group Bio Link Detector state from bio_link_detector."""
    try:
        from app.handlers.bio_link_detector import is_group_bio_detector_enabled
        return bool(await is_group_bio_detector_enabled(int(chat_id)))
    except Exception:
        return bool(await _get(chat_id, "bio_link_detector"))


async def _toggle_bio_detector_state(chat_id: int) -> bool:
    """Toggle per-group Bio Link Detector in bio_link_detector & sync caches."""
    cid = int(chat_id)
    try:
        from app.handlers.bio_link_detector import toggle_group_bio_detector
        new_state = bool(await toggle_group_bio_detector(cid))
    except Exception:
        old = bool(await _get(cid, "bio_link_detector"))
        new_state = not old

    await _set(cid, "bio_link_detector", new_state)
    try:
        from app.handlers.antispam_controls import _SETTINGS_CACHE as _AS_CACHE
        _AS_CACHE[(cid, "bio_link")] = (time.monotonic(), new_state)
    except Exception:
        pass
    return new_state


# ELISHA_SETTINGS_RBAC_V92
async def _is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> bool:
    user = update.effective_user
    if not user:
        return False
    from app.services.settings_rbac_pro import can_manage_group_settings
    return await can_manage_group_settings(context.bot, int(chat_id), int(user.id))


async def _is_group_privileged(context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int) -> bool | None:
    """Fast admin/creator check for message guard. Returns None if lookup fails."""
    if _elisha_is_owner(user_id):
        return True
    cid = int(chat_id)
    uid = int(user_id)

    # Reuse background admin cache from group_access when ready.
    try:
        from app.handlers.group_access import _ADMIN_CACHE_READY, _ADMIN_STATUS_CACHE
        if cid in _ADMIN_CACHE_READY:
            return _ADMIN_STATUS_CACHE.get((cid, uid)) in ("administrator", "creator")
    except Exception:
        pass

    now = time.monotonic()
    cached = _ADMIN_CACHE.get((cid, uid))
    if cached and now - cached[0] < 60.0:
        return cached[1]

    try:
        member = await context.bot.get_chat_member(cid, uid)
        is_priv = member.status in ("administrator", "creator")
        _ADMIN_CACHE[(cid, uid)] = (now, is_priv)
        return is_priv
    except Exception:
        return None


def _styled_btn(text_label: str, *, style: str | None = None, **kwargs) -> InlineKeyboardButton:
    if style in ("primary", "success", "danger"):
        try:
            return InlineKeyboardButton(text_label, style=style, **kwargs)
        except TypeError:
            pass
    return InlineKeyboardButton(text_label, **kwargs)


def _message_link(chat, message_id: int) -> str | None:
    username = getattr(chat, "username", None)
    if username:
        return f"https://t.me/{username}/{int(message_id)}"
    cid = str(chat.id)
    if cid.startswith("-100"):
        return f"https://t.me/c/{cid[4:]}/{int(message_id)}"
    return None


def _status(value: Any) -> str:
    return "ALLOWED ✅" if value else "BLOCKED 🚫"


def _onoff(value: Any) -> str:
    return "ON 🟢" if value else "OFF 🔴"


def _toggle_rows(
    chat_id: int,
    keys: list[tuple[str, str]],
    values: dict[str, Any],
    prefix: str = "toggle",
    use_onoff: bool = False,
) -> list[list[InlineKeyboardButton]]:
    fmt = _onoff if use_onoff else _status
    return [[InlineKeyboardButton(
        f"{label}: {fmt(values.get(key))}",
        callback_data=f"adv:{chat_id}:{prefix}:{key}",
    )] for key, label in keys]


def _home_keyboard(chat_id: int, *, is_bot_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🖼 MEDIA", callback_data=f"adv:{chat_id}:page:media"),
         InlineKeyboardButton("🔤 ALPHABETS", callback_data=f"adv:{chat_id}:page:alpha")],
        [InlineKeyboardButton("🔞 ADULT FILTER", callback_data=f"adv:{chat_id}:page:adult"),
         InlineKeyboardButton("📏 MESSAGE LENGTH", callback_data=f"adv:{chat_id}:page:length")],
        [InlineKeyboardButton("🔔 TAG LIMIT", callback_data=f"adv:{chat_id}:page:tags"),
         InlineKeyboardButton("↪️ FORWARDS", callback_data=f"adv:{chat_id}:page:forwards")],
        [InlineKeyboardButton("🗑 DELETING MESSAGES", callback_data=f"adv:{chat_id}:page:delete"),
         InlineKeyboardButton("📣 CHANNEL POSTS", callback_data=f"adv:{chat_id}:page:channel")],
        [InlineKeyboardButton("🔎 CHECKS & BIO LINK", callback_data=f"adv:{chat_id}:page:checks"),
         InlineKeyboardButton("☷ TOPIC", callback_data=f"adv:{chat_id}:page:topic")],
        [InlineKeyboardButton("🚫 BANNED WORDS", callback_data=f"adv:{chat_id}:page:words"),
         InlineKeyboardButton("🔐 BLOCKS", callback_data=f"adv:{chat_id}:page:blocks")],
        [InlineKeyboardButton("✈️ PERSONAL COMMANDS", callback_data=f"adv:{chat_id}:page:commands"),
         InlineKeyboardButton("🎭 MAGIC TRIGGERS", callback_data=f"adv:{chat_id}:page:magic")],
        [InlineKeyboardButton("🚨 @ADMIN", callback_data=f"adv:{chat_id}:page:admin"),
         InlineKeyboardButton("🧾 LOG CHANNEL", callback_data=f"adv:{chat_id}:page:log")],
        [InlineKeyboardButton("✍️ PERMISSIONS", callback_data=f"adv:{chat_id}:page:permissions"),
         InlineKeyboardButton("👥 MEMBERS MANAGEMENT", callback_data=f"adv:{chat_id}:page:members")],
        [InlineKeyboardButton("⚡ EASY BUTTONS STUDIO (64+ SLOTS)", callback_data=f"ebtn:hub:{chat_id}")],
        *([[InlineKeyboardButton("🚫 STICKER BAN", callback_data=f"stban:{chat_id}:open")]] if is_bot_owner else []),
        [InlineKeyboardButton("⬅️ BACK TO SETTINGS", callback_data=f"settings_group:{chat_id}")],
    ]
    return InlineKeyboardMarkup(rows)


async def _build_page(chat_id: int, page: str, *, is_bot_owner: bool = False) -> tuple[str, InlineKeyboardMarkup]:
    values = await _all(chat_id)
    title = {
        "home": "🎮 More Settings", "media": "🖼 Media", "alpha": "🔤 Alphabets",
        "adult": "🔞 Adult Content Filter", "length": "📏 Message Length", "tags": "🔔 Tag Limit",
        "forwards": "↪️ Forwards", "delete": "🗑 Deleting Messages",
        "channel": "📣 Channel Posts", "checks": "🔎 Checks & Bio Link", "topic": "☷ Topic",
        "words": "🚫 Banned Words", "blocks": "🔐 Blocks", "commands": "✈️ Personal Commands",
        "magic": "🎭 Magic Triggers", "admin": "🚨 @Admin", "log": "🧾 Log Channel",
        "permissions": "✍️ Permissions", "members": "👥 Members Management",
    }.get(page, "🎮 More Settings")

    rows: list[list[InlineKeyboardButton]] = []
    if page == "home":
        text_body = "Extra group protections & Bio Link Detector.\nAll changes are saved per group and work from DM or Group."
        markup = _home_keyboard(chat_id, is_bot_owner=is_bot_owner)
    elif page == "media":
        text_body, markup = _adv_build_item_selector_view(
            chat_id,
            "media",
            "🖼 Media",
            "Choose what members may or may not send. Admins are exempt.",
            MEDIA_KEYS,
        )
    elif page == "alpha":
        text_body, markup = _adv_build_item_selector_view(
            chat_id,
            "alpha",
            "🔤 Alphabets",
            "Select punishment for any user who send messages written in certain alphabets.",
            ALPHA_KEYS,
        )
    elif page == "adult":
        _am_act = str(values.get("adult_media_action") or "ban").lower()
        _am_act_lbl = {
            "ban": "🔨 BAN",
            "mute": "🔇 MUTE",
            "kick": "👢 KICK",
            "delete": "🗑️ DELETE ONLY",
        }.get(_am_act, "🔨 BAN")
        _am_dur = int(values.get("adult_media_mute_mins") or 360)
        _am_dur_lbl = f"{_am_dur}m" if _am_dur < 60 else (f"{_am_dur // 60}h" if _am_dur < 1440 else f"{_am_dur // 1440}d")
        text_body = (
            "AI Vision NSFW Photo/Media Ban + Adult Text/Name Filter.\n"
            "Scans Photos, Stickers, GIFs, Videos, Round Videos & Image Files (Admins & Approved members are exempt; NCERT/Bio study diagrams are safe)."
        )
        rows = [
            [InlineKeyboardButton(f"🔞 ADULT PHOTO/MEDIA BAN: {_onoff(values.get('adult_media', False))}", callback_data=f"adv:{chat_id}:toggle:adult_media")],
            [
                InlineKeyboardButton(f"⚖️ ACTION: {_am_act_lbl}", callback_data=f"adv:{chat_id}:adult_action:cycle"),
                InlineKeyboardButton(f"⏱️ MUTE: {_am_dur_lbl}", callback_data=f"adv:{chat_id}:adult_dur:cycle"),
            ],
            [InlineKeyboardButton(f"BLOCK ADULT TEXT/LINKS: {_onoff(values['adult_filter'])}", callback_data=f"adv:{chat_id}:toggle:adult_filter")],
            [InlineKeyboardButton(f"CHECK NAMES TOO: {_onoff(values['adult_names'])}", callback_data=f"adv:{chat_id}:toggle:adult_names")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "length":
        text_body = "Commands are exempt. Tap a button and send a number (0 = OFF)."
        rows = [
            [InlineKeyboardButton(f"MAX LENGTH: {values['max_length'] or 'OFF'}", callback_data=f"adv:{chat_id}:input:max_length"),
             InlineKeyboardButton(f"MIN LENGTH: {values['min_length'] or 'OFF'}", callback_data=f"adv:{chat_id}:input:min_length")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "tags":
        text_body = "Limit @mentions and #hashtags in a single message (0 = OFF)."
        rows = [
            [InlineKeyboardButton(f"MAX @MENTIONS: {values['max_mentions'] or 'OFF'}", callback_data=f"adv:{chat_id}:input:max_mentions")],
            [InlineKeyboardButton(f"MAX #HASHTAGS: {values['max_hashtags'] or 'OFF'}", callback_data=f"adv:{chat_id}:input:max_hashtags")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "forwards":
        text_body = "Control forwarded messages from regular members."
        rows = [
            [InlineKeyboardButton(f"FORWARDS: {_status(values['forwards_allowed'])}", callback_data=f"adv:{chat_id}:toggle:forwards_allowed")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "delete":
        text_body = "Automatically delete selected service messages and commands (ON = delete)."
        rows = _toggle_rows(chat_id, DELETE_KEYS, values, use_onoff=True)
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")])
        markup = InlineKeyboardMarkup(rows)
    elif page == "channel":
        text_body = "Control messages sent as a channel and automatic linked-channel posts."
        rows = [
            [InlineKeyboardButton(f"BLOCK CHANNEL POSTS: {_onoff(values['block_channel_posts'])}", callback_data=f"adv:{chat_id}:toggle:block_channel_posts")],
            [InlineKeyboardButton(f"REMOVE CHANNEL AUTO-POSTS: {_onoff(values['remove_channel_autoposts'])}", callback_data=f"adv:{chat_id}:toggle:remove_channel_autoposts")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "checks":
        # ELISHA_LINK_TYPES_V100
        from app.services.link_type_rules import count_allowed as _bio_ltr_count_v100
        _bio_allow_n, _bio_ban_n = _bio_ltr_count_v100(chat_id, "bio")
        bio_on = await _get_bio_detector_state(chat_id)
        ch_val = html_escape(str(values["must_join_channel"])) if values["must_join_channel"] else "NOT SET"
        text_body = (
            "Member profile checks & Bio Link Detector.\n"
            "Members failing an enabled check have their messages removed (Bio Link Detector auto-mutes only for banned bio link types).\n"
            f"Bio Link Types: <b>{_bio_allow_n} Allowed</b> · <b>{_bio_ban_n} Banned</b>"
        )
        rows = [
            [InlineKeyboardButton(f"🧬 BIO LINK DETECTOR: {_onoff(bio_on)}", callback_data=f"adv:{chat_id}:toggle:bio_link_detector")],
            [InlineKeyboardButton(f"🎛 BIO LINK TYPES (Allow/Ban) · {_bio_allow_n} Allowed", callback_data=f"ltr:open:bio:{chat_id}")],
            [InlineKeyboardButton(f"NEED @USERNAME: {_onoff(values['need_username'])}", callback_data=f"adv:{chat_id}:toggle:need_username")],
            [InlineKeyboardButton(f"NEED PROFILE PHOTO: {_onoff(values['need_photo'])}", callback_data=f"adv:{chat_id}:toggle:need_photo")],
            [InlineKeyboardButton(f"NO LINKS IN NAME: {_onoff(values['no_name_links'])}", callback_data=f"adv:{chat_id}:toggle:no_name_links")],
            [InlineKeyboardButton(f"📣 MUST JOIN CHANNEL: {ch_val}", callback_data=f"adv:{chat_id}:input:must_join_channel")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "topic":
        text_body = "For forum supergroups. Locks/unlocks the General topic using Telegram's General topic API."
        rows = [
            [InlineKeyboardButton(f"LOCK GENERAL TOPIC: {_onoff(values['lock_general_topic'])}", callback_data=f"adv:{chat_id}:toggle:lock_general_topic")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "words":
        words = values["banned_words"]
        listing = "\n".join(f"• {html_escape(str(w))}" for w in words[:30]) if words else "Nothing added yet."
        text_body = f"Per-group banned words/phrases:\n{listing}"
        rows = [
            [InlineKeyboardButton(f"BANNED WORDS: {_onoff(values['banned_words_enabled'])}", callback_data=f"adv:{chat_id}:toggle:banned_words_enabled")],
            [InlineKeyboardButton("➕ ADD WORDS", callback_data=f"adv:{chat_id}:input:add_words"),
             InlineKeyboardButton("🗑 CLEAR WORDS", callback_data=f"adv:{chat_id}:clear:banned_words")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "blocks":
        text_body, markup = _adv_blocks_menu_view(chat_id)
    elif page == "commands":
        cmds = values["custom_commands"]
        listing = "\n".join(f"• <code>/{html_escape(str(k))}</code>" for k in list(cmds.keys())[:30]) if cmds else "Nothing added yet."
        text_body = f"Custom group slash commands (<code>name | reply text</code>):\n{listing}"
        rows = [
            [InlineKeyboardButton("➕ ADD COMMAND", callback_data=f"adv:{chat_id}:input:add_command"),
             InlineKeyboardButton("🗑 CLEAR COMMANDS", callback_data=f"adv:{chat_id}:clear:custom_commands")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "magic":
        trigs = values["magic_triggers"]
        listing = "\n".join(f"• <code>{html_escape(str(k))}</code>" for k in list(trigs.keys())[:30]) if trigs else "Nothing added yet."
        text_body = f"Auto-reply triggers (<code>trigger | reply text</code>):\n{listing}"
        rows = [
            [InlineKeyboardButton("➕ ADD TRIGGER", callback_data=f"adv:{chat_id}:input:add_magic"),
             InlineKeyboardButton("🗑 CLEAR TRIGGERS", callback_data=f"adv:{chat_id}:clear:magic_triggers")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "admin":
        text_body = "Members can write <code>@admin</code> to ping group admins. Cooldown is per group."
        rows = [
            [InlineKeyboardButton(f"@ADMIN CALL: {_onoff(values['admin_call'])}", callback_data=f"adv:{chat_id}:toggle:admin_call")],
            [InlineKeyboardButton(f"COOLDOWN: {values['admin_call_cooldown']} SEC", callback_data=f"adv:{chat_id}:input:admin_call_cooldown")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "log":
        log_ch = values["log_channel"] or "Not set"
        text_body = f"Moderation log destination: <code>{html_escape(str(log_ch))}</code>\nSet a channel/group ID where ELISHA is admin."
        rows = [
            [InlineKeyboardButton("📣 SET CHANNEL", callback_data=f"adv:{chat_id}:input:log_channel")],
            [InlineKeyboardButton("🧪 SEND A TEST", callback_data=f"adv:{chat_id}:testlog")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    elif page == "permissions":
        text_body = "Default permissions for regular members. Requires bot's Restrict Members right."
        rows = _toggle_rows(chat_id, PERMISSION_KEYS, values, "perm")
        rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")])
        markup = InlineKeyboardMarkup(rows)
    elif page == "members":
        text_body = "Quick member moderation controls for this group."
        rows = [
            [InlineKeyboardButton("🔊 FREE EVERYONE SILENCED WITH /CHUP", callback_data=f"adv:{chat_id}:members:free")],
            [InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")],
        ]
        markup = InlineKeyboardMarkup(rows)
    else:
        text_body = "Choose a section below."
        markup = _home_keyboard(chat_id)

    return f"<b>{title}</b>\n\n{text_body}", markup


async def _render(query, chat_id: int, page: str) -> None:
    _u = getattr(query, 'from_user', None)
    _is_bo = bool(_u and _elisha_is_owner(_u.id))
    text_msg, markup = await _build_page(chat_id, page, is_bot_owner=_is_bo)
    try:
        await query.edit_message_text(text_msg, reply_markup=markup, parse_mode="HTML")
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def advanced_settings_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_admin(update, context, chat.id):
        return
    _u_cmd = update.effective_user
    text_msg, markup = await _build_page(chat.id, "home", is_bot_owner=bool(_u_cmd and _elisha_is_owner(_u_cmd.id)))
    await update.effective_message.reply_text(text_msg, reply_markup=markup, parse_mode="HTML")


async def _callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # [ADV_NEW_ACTIONS_HOOK]
    _q_adv = getattr(update, "callback_query", None)
    _d_adv = (getattr(_q_adv, "data", "") or "") if _q_adv else ""
    if _d_adv.startswith("adv:"):
        _p_adv = _d_adv.split(":")
        if len(_p_adv) >= 3 and _p_adv[2] in ("bview", "btog", "bpen", "bex", "brm", "brogue"):
            await _adv_blocks_cb(update, context)
            return
        if len(_p_adv) >= 3 and _p_adv[2] in ("isel", "ipun", "idur", "noop"):
            await _adv_item_selector_cb(update, context)
            return
    q = update.callback_query
    if not q:
        return
    m = re.fullmatch(r"adv:(-?\d+):([^:]+):?(.*)", q.data or "")
    if not m:
        return
    chat_id, action, arg = int(m.group(1)), m.group(2), m.group(3)
    from app.services.settings_rbac_pro import (
        NO_ACCESS_ALERT as _ADV_NO_ACCESS,
        adv_toggle_is_turning_on as _adv_is_on,
        enforce_toggle_lock as _adv_enforce_toggle,
    )
    # ELISHA_ROGUE_ADMIN_DM_DEMOTE_V120_1: Strict Bot-Owner-Only 1-tap Full Demote from DM Alert
    if action == "rogue_demote":
        clicker = q.from_user
        if not clicker or not _elisha_is_owner(clicker.id):
            await q.answer("🔒 Bot Owner only.", show_alert=True)
            return
        try:
            target_adm_id = int(arg)
        except (TypeError, ValueError):
            await q.answer("Invalid admin ID.", show_alert=True)
            return
        from app.services.telethon_resolver import neutralize_rogue_admin_via_telethon

        ok_fd, fd_detail = await neutralize_rogue_admin_via_telethon(
            chat_id,
            target_adm_id,
            mode="full_demote",
        )
        if ok_fd:
            await q.answer("✅ Admin fully demoted via Telethon!", show_alert=True)
            try:
                orig_html = (q.message.text_html if q.message and q.message.text_html else "")
                await q.edit_message_text(
                    orig_html + "\n\n✅ <b>Update:</b> Admin has now been <b>fully demoted</b> via Telethon.",
                    parse_mode="HTML",
                    reply_markup=None,
                )
            except Exception:
                pass
        else:
            await q.answer(f"⚠️ Full demote failed: {fd_detail[:160]}", show_alert=True)
        return

    # ELISHA_V111_1_ADULT_BIO_BUTTONS: Exact Bio-Link Detector 3-button flow (KICK / BAN / UNMUTE)
    if action in ("adult_kick", "adult_ban", "adult_unmute", "adult_unban"):
        clicker = q.from_user
        is_mod = False
        if clicker:
            is_mod = bool(await _is_group_privileged(context, chat_id, clicker.id))
            if not is_mod:
                is_mod = await _is_admin(update, context, chat_id)
        if not clicker or not is_mod:
            await q.answer("🔒 Only group admins or the bot owner can use these actions.", show_alert=True)
            return
        try:
            target_uid = int(arg)
        except (TypeError, ValueError):
            await q.answer("Invalid action.", show_alert=True)
            return

        base_txt = (q.message.text_html if q.message and q.message.text_html else "")
        target_name = "Member"
        try:
            cm = await context.bot.get_chat_member(chat_id, target_uid)
            if cm and cm.user and cm.user.full_name:
                target_name = cm.user.full_name
        except Exception:
            pass
        tlink = f'<a href="tg://user?id={target_uid}">{html_escape(target_name)}</a>'

        try:
            if action in ("adult_unmute", "adult_unban"):
                from telegram import ChatPermissions
                try:
                    await context.bot.unban_chat_member(chat_id, target_uid, only_if_banned=True)
                except Exception:
                    pass
                try:
                    await context.bot.restrict_chat_member(
                        chat_id=chat_id,
                        user_id=target_uid,
                        permissions=ChatPermissions(
                            can_send_messages=True, can_send_audios=True, can_send_documents=True,
                            can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                            can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                            can_add_web_page_previews=True,
                        ),
                    )
                except Exception:
                    pass
                try:
                    from app.handlers.ban_words import _clear_active_mute
                    await _clear_active_mute(chat_id, target_uid)
                except Exception:
                    pass
                result_line = "🔊 Member unmuted; messaging permission restored."
                announce = f"🔊 {tlink} was unmuted by an admin."
                toast = "🔊 Member unmuted!"
                act_lbl = "🔓 Unmuted by an admin"
            elif action == "adult_ban":
                await context.bot.ban_chat_member(chat_id, target_uid)
                result_line = "🔨 Member banned."
                announce = f"🚫 {tlink} was banned by an admin."
                toast = "🔨 Member banned!"
                act_lbl = "🚫 Banned by an admin"
            elif action == "adult_kick":
                await context.bot.ban_chat_member(chat_id, target_uid)
                await context.bot.unban_chat_member(chat_id, target_uid, only_if_banned=True)
                result_line = "👢 Member kicked from the group."
                announce = f"👢 {tlink} was kicked by an admin."
                toast = "👢 Member kicked!"
                act_lbl = "👢 Kicked by an admin"
            else:
                return

            await q.answer(toast, show_alert=True)
            if q.message:
                try:
                    await q.message.edit_text(
                        f"{base_txt}\n\n<b>Action Result:</b> {html_escape(result_line)}",
                        parse_mode="HTML",
                        reply_markup=None,
                    )
                except Exception:
                    pass
            send_kw: dict[str, Any] = {
                "chat_id": chat_id,
                "text": announce,
                "parse_mode": "HTML",
            }
            tid = getattr(q.message, "message_thread_id", None) if q.message else None
            if tid is not None:
                send_kw["message_thread_id"] = tid
            try:
                await context.bot.send_message(**send_kw)
            except Exception:
                send_kw.pop("message_thread_id", None)
                try:
                    await context.bot.send_message(**send_kw)
                except Exception:
                    pass
            try:
                from app.handlers.ban_words import _send_owner_mod_who_dm
                gtitle = str(getattr(getattr(q.message, "chat", None), "title", None) or chat_id)
                await _send_owner_mod_who_dm(
                    context.bot,
                    chat_id=chat_id,
                    group_title=gtitle,
                    action_label=act_lbl,
                    target_id=target_uid,
                    target_name=target_name,
                    admin_id=clicker.id,
                    source_label="Adult Media Guard",
                    thread_id=tid,
                )
            except Exception:
                pass
        except Exception as exc:
            await q.answer(f"❌ Failed: {str(exc)[:120]}", show_alert=True)
        return

    if not await _is_admin(update, context, chat_id):
        await q.answer(_ADV_NO_ACCESS, show_alert=True)
        return

    if action == "page":
        await q.answer()
        await _render(q, chat_id, arg or "home")
    elif action in ("toggle", "perm"):
        if arg == "bio_link_detector":
            cur_bio = await _get_bio_detector_state(chat_id)
            if not await _adv_enforce_toggle(context.bot, q, chat_id, "adv:bio_link_detector", "Bio Link Detector", turning_on=(not cur_bio)):
                return
            new_state = await _toggle_bio_detector_state(chat_id)
            await q.answer(
                f"🧬 Bio Link Detector {'ON 🟢' if new_state else 'OFF 🔴'} for this group.",
                show_alert=False,
            )
            await _render(q, chat_id, "checks")
            return

        old = await _get(chat_id, arg)
        new = not bool(old)
        _turning_on_adv = _adv_is_on(arg, new)
        _adv_lbl = arg.replace("_", " ").title()
        if not await _adv_enforce_toggle(context.bot, q, chat_id, f"adv:{arg}", _adv_lbl, turning_on=_turning_on_adv):
            return

        if arg == "lock_general_topic":
            try:
                if new:
                    await context.bot.close_general_forum_topic(chat_id=chat_id)
                else:
                    await context.bot.reopen_general_forum_topic(chat_id=chat_id)
            except Exception as exc:
                await q.answer(
                    f"Could not {'lock' if new else 'unlock'} General topic: {str(exc)[:140]}",
                    show_alert=True,
                )
                return

        await _set(chat_id, arg, new)
        if action == "perm":
            ok, err = await _apply_permissions(context, chat_id)
            if not ok:
                await q.answer(f"Saved, but Telegram rejected permission update: {err[:120]}", show_alert=True)
            else:
                await q.answer("✅ Permissions updated.")
        else:
            await q.answer("✅ Updated.")

        page = _page_for_key(arg)
        await _render(q, chat_id, page)

    elif action == "input":
        await q.answer()
        context.user_data["adv_pending"] = {
            "chat_id": chat_id,
            "key": arg,
            "origin_chat_id": q.message.chat_id if q.message else None,
        }
        prompts = {
            "max_length": "Send maximum message length (1–4096). Send 0 to disable.",
            "min_length": "Send minimum message length (0–4096). Send 0 to disable.",
            "max_mentions": "Send maximum @mentions per message (0 to disable).",
            "max_hashtags": "Send maximum #hashtags per message (0 to disable).",
            "must_join_channel": "Send required channel username (e.g. @channel) or numeric ID. Send 0 to clear.",
            "add_words": "Send banned words/phrases, one per line or comma-separated.",
            "add_ids": "Send numeric Telegram user IDs, one per line or comma-separated.",
            "add_command": "Send <code>command | reply text</code> (example: <code>rules | Please read the group rules</code>).",
            "add_magic": "Send <code>trigger | reply text</code> (example: <code>notes | Check pinned messages</code>).",
            "admin_call_cooldown": "Send @admin cooldown in seconds (10–3600).",
            "log_channel": "Send destination channel/group ID (numeric, e.g. -100...). Send 0 to clear.",
        }
        prompt_text = prompts.get(arg, "Send the value in your next message.")
        await q.message.reply_text(
            f"✏️ {prompt_text}\n\n<i>Send <code>cancel</code> to abort.</i>",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=True),
        )
    elif action == "clear":
        await _set(chat_id, arg, [] if arg in ("banned_words", "blocked_ids") else {})
        await q.answer("🗑️ Cleared.")
        clear_pages = {
            "banned_words": "words",
            "blocked_ids": "blocks",
            "custom_commands": "commands",
            "magic_triggers": "magic",
        }
        await _render(q, chat_id, clear_pages.get(arg, "home"))
    elif action == "testlog":
        target = int(await _get(chat_id, "log_channel") or 0)
        if not target:
            await q.answer("Set a log channel first.", show_alert=True)
        else:
            try:
                await context.bot.send_message(target, f"✅ ELISHA moderation log test from {chat_id}")
                await q.answer("✅ Test message sent to log channel.", show_alert=True)
            except Exception as exc:
                await q.answer(f"Could not send: {str(exc)[:150]}", show_alert=True)
    elif action == "members" and arg == "free":
        released = 0
        try:
            async with SessionLocal() as session:
                res = await session.execute(
                    text("DELETE FROM chup_locks WHERE chat_id = :c"),
                    {"c": int(chat_id)},
                )
                released = int(res.rowcount or 0)
                await session.commit()
        except Exception:
            released = -1

        try:
            from app.handlers import chup_lock as _cl_v117
            for item in list(getattr(_cl_v117, "_LOCKED", set())):
                if isinstance(item, tuple) and len(item) >= 1 and int(item[0]) == int(chat_id):
                    _cl_v117._LOCKED.discard(item)
                    if hasattr(_cl_v117, "_META"):
                        _cl_v117._META.pop(item, None)
                    if hasattr(_cl_v117, "_EXPIRIES"):
                        _cl_v117._EXPIRIES.pop(item, None)
        except Exception:
            pass

        if released >= 0:
            await q.answer(f"🔊 Released {released} /chup lock(s) for this group.", show_alert=True)
        else:
            await q.answer("Use /unmuteall inside the group to release /chup locks.", show_alert=True)
    elif action == "ac_handle":
        # arg format: "{target_msg_id}:{caller_id}"
        parts = arg.split(":", 1)
        target_msg_id = parts[0] if parts else "0"
        call_key = f"{chat_id}:{target_msg_id}"
        handler_user = q.from_user
        handler_name = html_escape(handler_user.full_name if handler_user else "Admin")
        handler_mention = (
            f'<a href="tg://user?id={handler_user.id}">{handler_name}</a>'
            if handler_user else handler_name
        )

        calls = context.application.bot_data.setdefault("adv_admin_calls", {})
        call_info = calls.get(call_key)
        if call_info and call_info.get("handled_by"):
            await q.answer(f"Already claimed by {call_info['handled_by']}.", show_alert=True)
            return

        if call_info is not None:
            call_info["handled_by"] = handler_user.full_name if handler_user else "Admin"
            base_html = call_info.get("dm_text", "")
            msg_url = call_info.get("msg_url")
            updated_html = f"{base_html}\n\n✅ <b>Handled by:</b> {handler_mention}"
            btn_rows = []
            if msg_url:
                btn_rows.append([_styled_btn("🔗 OPEN MESSAGE", url=msg_url, style="success")])
            btn_rows.append([_styled_btn("🗑️ DISMISS", callback_data=f"adv:{chat_id}:ac_dismiss:{target_msg_id}", style="primary")])
            updated_markup = InlineKeyboardMarkup(btn_rows)
            for adm_id, dm_mid in list(call_info.get("dm_messages", [])):
                try:
                    await context.bot.edit_message_text(
                        chat_id=adm_id,
                        message_id=dm_mid,
                        text=updated_html,
                        parse_mode="HTML",
                        reply_markup=updated_markup,
                    )
                except Exception:
                    pass
        else:
            try:
                cur_text = q.message.text_html if q.message else ""
                await q.edit_message_text(
                    f"{cur_text}\n\n✅ <b>Handled by:</b> {handler_mention}",
                    parse_mode="HTML",
                )
            except Exception:
                pass

        await q.answer("✅ Marked as handled by you!")
    elif action == "ac_dismiss":
        await q.answer("Dismissed.")
        try:
            if q.message:
                await q.message.delete()
        except Exception:
            pass
    elif action == "adult_action":
        _order = ("ban", "mute", "kick", "delete")
        _cur = str(await _get(chat_id, "adult_media_action") or "ban").lower()
        _nxt = _order[(_order.index(_cur) + 1) % len(_order)] if _cur in _order else "ban"
        await _set(chat_id, "adult_media_action", _nxt)
        await q.answer(f"⚖️ Adult Media Action: {_nxt.upper()}", show_alert=False)
        await _render(q, chat_id, "adult")
    elif action == "adult_dur":
        _durs = (30, 60, 360, 720, 1440, 4320)
        _cur_d = int(await _get(chat_id, "adult_media_mute_mins") or 360)
        _nxt_d = _durs[(_durs.index(_cur_d) + 1) % len(_durs)] if _cur_d in _durs else 360
        await _set(chat_id, "adult_media_mute_mins", _nxt_d)
        _dl = f"{_nxt_d}m" if _nxt_d < 60 else (f"{_nxt_d // 60}h" if _nxt_d < 1440 else f"{_nxt_d // 1440}d")
        await q.answer(f"⏱️ Adult Media Mute Duration: {_dl}", show_alert=False)
        await _render(q, chat_id, "adult")

    else:
        await q.answer()


def _page_for_key(key: str) -> str:
    if key.startswith("media_"): return "media"
    if key.startswith("alpha_"): return "alpha"
    if key.startswith("permission_"): return "permissions"
    if key in ("adult_filter", "adult_names", "adult_media", "adult_media_action", "adult_media_mute_mins"): return "adult"
    if key in ("max_length", "min_length"): return "length"
    if key in ("max_mentions", "max_hashtags"): return "tags"
    if key == "forwards_allowed": return "forwards"
    if key.startswith("delete_"): return "delete"
    if key.startswith("block_channel") or key.startswith("remove_channel"): return "channel"
    if key in ("need_username", "need_photo", "no_name_links", "must_join_channel", "bio_link_detector"): return "checks"
    if key == "lock_general_topic": return "topic"
    if key in ("banned_words_enabled", "add_words", "banned_words"): return "words"
    if key in ("add_ids", "blocked_ids"): return "blocks"
    if key in ("add_command", "custom_commands"): return "commands"
    if key in ("add_magic", "magic_triggers"): return "magic"
    if key in ("admin_call", "admin_call_cooldown"): return "admin"
    if key == "log_channel": return "log"
    return "home"


async def _apply_permissions(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> tuple[bool, str]:
    from telegram import ChatPermissions
    v = await _all(chat_id)
    try:
        await context.bot.set_chat_permissions(
            chat_id=chat_id,
            permissions=ChatPermissions(
                can_send_messages=bool(v["permission_messages"]),
                can_send_audios=bool(v["permission_audio"]),
                can_send_documents=bool(v["permission_files"]),
                can_send_photos=bool(v["permission_photos"]),
                can_send_videos=bool(v["permission_videos"]),
                can_send_video_notes=bool(v["permission_round_video"]),
                can_send_voice_notes=bool(v["permission_voice"]),
                can_send_polls=bool(v["permission_polls"]),
                can_send_other_messages=bool(v["permission_stickers"]),
                can_add_web_page_previews=bool(v["permission_links"]),
                can_invite_users=bool(v["permission_invite"]),
                can_pin_messages=bool(v["permission_pin"]),
                can_change_info=bool(v["permission_change_info"]),
            ),
        )
        return True, ""
    except Exception as exc:
        print(f"ADV_SETTINGS_PERMISSION_APPLY_FAILED chat={chat_id}: {exc}")
        return False, str(exc)


async def _log_delete(context, chat_id: int, message, reason: str) -> None:
    try:
        target = int(await _get(chat_id, "log_channel") or 0)
        if target:
            user = message.from_user
            who = html_escape(f"{user.full_name} ({user.id})") if user else "Unknown sender"
            body = html_escape((message.text or message.caption or "")[:700])
            await context.bot.send_message(
                target,
                f"🧹 <b>ELISHA moderation</b>\nGroup: <code>{chat_id}</code>\n"
                f"User: {who}\nReason: {html_escape(reason)}\n{body}",
                parse_mode="HTML",
            )
    except Exception:
        pass


def _script_flags(text_value: str) -> set[str]:
    found = set()
    for ch in text_value:
        name = unicodedata.name(ch, "")
        if "ARABIC" in name: found.add("alpha_arabic")
        elif "CYRILLIC" in name: found.add("alpha_cyrillic")
        elif any(x in name for x in ("CJK", "HIRAGANA", "KATAKANA", "IDEOGRAPH")): found.add("alpha_cjk")
        elif "HANGUL" in name: found.add("alpha_korean")
        elif "DEVANAGARI" in name: found.add("alpha_devanagari")
        elif "LATIN" in name: found.add("alpha_latin")
    return found


ADULT_TERMS = {
    "porn", "xxx", "nude", "nudes", "sexchat", "sex chat", "onlyfans",
    "adult video", "adult site", "18+", "nsfw",
}
URL_RE = re.compile(r"(https?://|www\.|t\.me/|telegram\.me/)", re.I)


async def advanced_group_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return

    v = await _all(chat.id)

    # Channel-authored messages and automatic linked-channel forwards.
    if message.sender_chat and message.sender_chat.id != chat.id:
        if (v["block_channel_posts"] or
                (v["remove_channel_autoposts"] and getattr(message, "is_automatic_forward", False))):
            try:
                await message.delete()
                await _log_delete(context, chat.id, message, "channel post blocked")
            except Exception:
                pass
        return
    if message.sender_chat and message.sender_chat.id == chat.id:
        return

    user = message.from_user
    if not user or user.is_bot:
        return

    text_value = (message.text or message.caption or "").strip()

    is_priv = await _is_group_privileged(context, chat.id, user.id)

    # ELISHA_APPROVE_SHIELD_V96_1: Approved members bypass advanced group blocks/restrictions
    if is_priv is False:
        try:
            from app.services.approved_members import is_approved_member as _is_appr_adv_v96
            if await _is_appr_adv_v96(chat.id, user.id):
                return
        except Exception:
            pass

    # Destructive moderation rules apply ONLY to confirmed non-admin members.
    if is_priv is False:
        reason = None

        # Block-list IDs are applied before other filters.
        if user.id in set(int(x) for x in v["blocked_ids"] if str(x).lstrip("-").isdigit()):
            try:
                await context.bot.ban_chat_member(chat.id, user.id)
                await message.delete()
            except Exception:
                pass
            return

        if v["adult_names"] and any(term in (user.full_name or "").casefold() for term in ADULT_TERMS):
            reason = "adult-looking display name"
        if reason is None and v["need_username"] and not user.username:
            reason = "username required"
        if reason is None and v["need_photo"]:
            try:
                photos = await context.bot.get_user_profile_photos(user.id, limit=1)
                if photos.total_count == 0:
                    reason = "profile photo required"
            except Exception:
                pass
        if reason is None and v["no_name_links"] and URL_RE.search(user.full_name or ""):
            reason = "links in display name"
        if reason is None and v["must_join_channel"]:
            try:
                channel_member = await context.bot.get_chat_member(v["must_join_channel"], user.id)
                if channel_member.status in ("left", "kicked"):
                    reason = "required channel membership"
            except Exception:
                pass

        if reason is None and getattr(message, "forward_origin", None) and not v["forwards_allowed"]:
            reason = "forwarded messages disabled"

        if reason is None:
            media_attr = None
            for attr, key in [
                ("photo", "media_photo"), ("video", "media_video"), ("voice", "media_voice"),
                ("audio", "media_audio"), ("document", "media_document"), ("sticker", "media_sticker"),
                ("animation", "media_gif"), ("video_note", "media_round_video"),
                ("contact", "media_contact"), ("location", "media_location"), ("poll", "media_poll"),
            ]:
                if getattr(message, attr, None):
                    media_attr = key
                    break
            if media_attr and not v.get(media_attr, True):
                reason = f"{media_attr.replace('media_', '')} not allowed"

        if reason is None and text_value.startswith("/") and v["delete_commands"]:
            reason = "commands disabled"

        if reason is None and text_value and not text_value.startswith("/"):
            if v["max_length"] and len(text_value) > int(v["max_length"]):
                reason = "message too long"
            elif v["min_length"] and len(text_value) < int(v["min_length"]):
                reason = "message too short"
            elif v["max_mentions"] and len(re.findall(r"(?<!\w)@[A-Za-z0-9_]{3,}", text_value)) > int(v["max_mentions"]):
                reason = "too many mentions"
            elif v["max_hashtags"] and len(re.findall(r"(?<!\w)#[\w]+", text_value)) > int(v["max_hashtags"]):
                reason = "too many hashtags"
            elif v["adult_filter"] and any(term in text_value.casefold() for term in ADULT_TERMS):
                reason = "adult text/link filter"
            elif v["banned_words_enabled"] and any(w.casefold() in text_value.casefold() for w in v["banned_words"] if w):
                reason = "banned word"
            else:
                for flag in _script_flags(text_value):
                    if not v.get(flag, True):
                        reason = f"{flag.replace('alpha_', '')} alphabet blocked"
                        break

        if reason:
            try:
                await message.delete()
                await _log_delete(context, chat.id, message, reason)
            except Exception:
                pass
            return

    # Interactive group features work for ALL users (including admins/owner testing).
    if v["admin_call"] and text_value and re.search(r"(?<!\w)@admin\b", text_value, re.I):
        now = datetime.now(timezone.utc).timestamp()
        key = f"adv_admin_call:{chat.id}"
        last = context.application.bot_data.get(key, 0)
        if now - last >= int(v["admin_call_cooldown"] or 60):
            context.application.bot_data[key] = now
            caller_name = html_escape(user.full_name or user.first_name or "Member")
            caller_link = f'<a href="tg://user?id={user.id}">{caller_name}</a>'

            # Extract matter text: text around @admin -> else replied message -> else default
            matter_raw = re.sub(r"(?<!\w)@admin\b", "", text_value, flags=re.I).strip(" :-–—\n\t")
            target_msg = message
            if not matter_raw and message.reply_to_message:
                rep = message.reply_to_message
                rep_text = (rep.text or rep.caption or "").strip()
                if rep_text:
                    matter_raw = rep_text
                    target_msg = rep
            if not matter_raw:
                matter_raw = "Needs an admin to take a look."
            matter_html = html_escape(matter_raw[:800])

            # 1) Group announcement message (exact format with blockquote)
            group_text = (
                "📣 <b>Admin call!</b> 🚨\n"
                f"🙋 {caller_link} needs the admins:\n\n"
                "📌 <b>The matter</b>\n"
                f"<blockquote>{matter_html}</blockquote>\n\n"
                "🔔 Admins have been pinged - please take a look 🌸"
            )
            try:
                await message.reply_text(group_text, parse_mode="HTML")
            except Exception:
                pass

            # 2) Send DM card to all group admins (+ owner)
            now_ist = datetime.now(IST)
            ist_time_str = now_ist.strftime("%-d %b, %-I:%M %p IST")
            group_title = html_escape(chat.title or str(chat.id))
            dm_text = (
                f"📢 <b>Admin call in {group_title} · {ist_time_str}</b>\n"
                f"👤 <b>From:</b> {caller_link} (<code>{user.id}</code>)\n\n"
                "📌 <b>The matter:</b>\n"
                f"<blockquote>{matter_html}</blockquote>"
            )
            msg_url = _message_link(chat, target_msg.message_id)
            row1 = []
            if msg_url:
                row1.append(_styled_btn("🔗 OPEN MESSAGE", url=msg_url, style="success"))
            row1.append(
                _styled_btn(
                    "🙋 I'LL HANDLE THIS",
                    callback_data=f"adv:{chat.id}:ac_handle:{target_msg.message_id}:{user.id}",
                    style="primary",
                )
            )
            dm_markup = InlineKeyboardMarkup([
                row1,
                [
                    _styled_btn(
                        "🟢 DISMISS",
                        callback_data=f"adv:{chat.id}:ac_dismiss:{target_msg.message_id}",
                        style="primary",
                    )
                ],
            ])

            admin_ids: set[int] = _elisha_get_owner_ids()
            try:
                admins = await context.bot.get_chat_administrators(chat.id)
                for a in admins:
                    if a.user and not a.user.is_bot:
                        admin_ids.add(int(a.user.id))
            except Exception:
                pass

            dm_sent: list[tuple[int, int]] = []
            for adm_id in admin_ids:
                try:
                    sent_dm = await context.bot.send_message(
                        chat_id=adm_id,
                        text=dm_text,
                        parse_mode="HTML",
                        reply_markup=dm_markup,
                    )
                    dm_sent.append((adm_id, sent_dm.message_id))
                except Exception:
                    pass

            if dm_sent:
                calls = context.application.bot_data.setdefault("adv_admin_calls", {})
                calls[f"{chat.id}:{target_msg.message_id}"] = {
                    "dm_text": dm_text,
                    "msg_url": msg_url,
                    "dm_messages": dm_sent,
                    "handled_by": None,
                }
                if len(calls) > 200:
                    for old_k in list(calls.keys())[:-100]:
                        calls.pop(old_k, None)

    if text_value.startswith("/"):
        command = text_value.split()[0].split("@")[0][1:].casefold()
        response = v["custom_commands"].get(command)
        if response:
            try:
                await message.reply_text(str(response)[:3500])
            except Exception:
                pass
    elif text_value:
        for trigger, response in v["magic_triggers"].items():
            if trigger and trigger.casefold() in text_value.casefold():
                try:
                    await message.reply_text(str(response)[:3500])
                except Exception:
                    pass
                break


_OTHER_SERVICE_ATTRS: tuple[str, ...] = (
    "new_chat_title",
    "new_chat_photo",
    "delete_chat_photo",
    "forum_topic_created",
    "forum_topic_edited",
    "forum_topic_closed",
    "forum_topic_reopened",
    "general_forum_topic_hidden",
    "general_forum_topic_unhidden",
    "video_chat_started",
    "video_chat_ended",
    "video_chat_scheduled",
    "video_chat_participants_invited",
    "message_auto_delete_timer_changed",
    "boost_added",
    "chat_background_set",
    "group_chat_created",
    "supergroup_chat_created",
    "channel_chat_created",
    "migrate_to_chat_id",
    "migrate_from_chat_id",
)


def _message_is_command(message) -> bool:
    txt = (getattr(message, "text", None) or getattr(message, "caption", None) or "").lstrip()
    if txt.startswith("/"):
        return True
    for ent in (getattr(message, "entities", None) or ()) + (getattr(message, "caption_entities", None) or ()):
        if getattr(ent, "type", "") == "bot_command" and getattr(ent, "offset", 1) == 0:
            return True
    return False


async def _delayed_delete_message(bot, chat_id: int, message_id: int, delay_sec: float = 2.0) -> None:
    try:
        if delay_sec > 0:
            await asyncio.sleep(delay_sec)
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


async def advanced_service_message_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """High-priority Deleting Messages enforcer (v111.0): Joined, Left, Pinned, Title/Photo/Topic/Other & Commands."""
    if getattr(update, "edited_message", None) and not getattr(update, "message", None):
        return
    message = update.message or update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return

    has_joined = bool(getattr(message, "new_chat_members", None))
    has_left = bool(getattr(message, "left_chat_member", None))
    has_pinned = bool(getattr(message, "pinned_message", None))
    has_other_svc = any(bool(getattr(message, attr, None)) for attr in _OTHER_SERVICE_ATTRS)
    is_cmd = _message_is_command(message)

    # 0ms fast-exit for regular messages (zero DB/cache hits!)
    if not (has_joined or has_left or has_pinned or has_other_svc or is_cmd):
        return

    v = await _all(chat.id)

    # 1. Service messages (Joined, Left, Pinned, Title/Photo/Topic/VideoChat/Boost/Other)
    svc_reason = None
    if has_joined and v.get("delete_joined"):
        svc_reason = "delete_joined"
    elif has_left and v.get("delete_left"):
        svc_reason = "delete_left"
    elif has_pinned and v.get("delete_pinned"):
        svc_reason = "delete_pinned"
    elif has_other_svc and v.get("delete_chat_photo"):
        svc_reason = "delete_chat_photo"

    if svc_reason:
        try:
            await message.delete()
        except Exception as exc:
            print(
                f"⚠️ ADV_DEL_MSG ({svc_reason}) failed chat={chat.id} msg={message.message_id}: {exc}",
                flush=True,
            )
        return

    # 2. Commands deletion (ON = delete /commands in group)
    if is_cmd and v.get("delete_commands"):
        user = getattr(message, "from_user", None)
        if not user or getattr(user, "is_bot", False):
            return
        is_priv = await _is_group_privileged(context, chat.id, user.id)
        if is_priv is True:
            context.application.create_task(
                _delayed_delete_message(context.bot, chat.id, message.message_id, delay_sec=2.0),
                update=update,
                name=f"adv-delcmd-{chat.id}-{message.message_id}",
            )
        else:
            try:
                await message.delete()
            except Exception as exc:
                print(
                    f"⚠️ ADV_DEL_CMD failed chat={chat.id} msg={message.message_id}: {exc}",
                    flush=True,
                )


async def advanced_adult_media_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """High-priority AI Vision Adult Photo/Media Ban guard (v111.0)."""
    if getattr(update, "edited_message", None) and not getattr(update, "message", None):
        return
    message = update.message or update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if message.sender_chat:
        return
    user = getattr(message, "from_user", None)
    if not user or getattr(user, "is_bot", False):
        return

    v = await _all(chat.id)
    if not v.get("adult_media", False):
        return

    is_priv = await _is_group_privileged(context, chat.id, user.id)
    if is_priv is not False:
        return

    try:
        from app.services.approved_members import is_approved_member as _is_appr_am
        if await _is_appr_am(chat.id, user.id):
            return
    except Exception:
        pass

    from app.services.adult_media_guard import schedule_adult_media_scan

    schedule_adult_media_scan(
        update,
        context,
        chat_id=chat.id,
        message=message,
        user=user,
        action=str(v.get("adult_media_action") or "ban"),
        mute_mins=int(v.get("adult_media_mute_mins") or 360),
        log_delete_fn=_log_delete,
    )


async def advanced_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pending = context.user_data.get("adv_pending")
    message = update.effective_message
    chat = update.effective_chat
    if not pending or not message or not message.text or not chat:
        return

    chat_id, key = int(pending["chat_id"]), pending["key"]
    origin_chat_id = pending.get("origin_chat_id")

    # Accept input either from the private DM where settings was opened or the target group.
    if chat.type != ChatType.PRIVATE and chat.id != chat_id:
        return
    if origin_chat_id is not None and chat.id != int(origin_chat_id) and chat.id != chat_id:
        return

    if not await _is_admin(update, context, chat_id):
        context.user_data.pop("adv_pending", None)
        return

    raw = message.text.strip()
    if raw.lower() in ("cancel", "/cancel"):
        context.user_data.pop("adv_pending", None)
        await message.reply_text("🙂‍↔️ Setting input cancelled.")
        raise ApplicationHandlerStop

    if raw.startswith("/"):
        return

    try:
        if key in ("max_length", "min_length", "max_mentions", "max_hashtags", "admin_call_cooldown"):
            number = int(raw)
            limits = {
                "max_length": (0, 4096),
                "min_length": (0, 4096),
                "max_mentions": (0, 100),
                "max_hashtags": (0, 100),
                "admin_call_cooldown": (10, 3600),
            }
            lo, hi = limits[key]
            if not lo <= number <= hi:
                raise ValueError
            await _set(chat_id, key, number)
        elif key == "must_join_channel":
            await _set(chat_id, key, "" if raw == "0" else raw)
        elif key == "log_channel":
            await _set(chat_id, key, 0 if raw == "0" else int(raw))
        elif key in ("add_words", "add_ids"):
            items = [x.strip() for x in re.split(r"[,;\n]+", raw) if x.strip()]
            target_key = "banned_words" if key == "add_words" else "blocked_ids"
            current = list(await _get(chat_id, target_key) or [])
            if key == "add_ids":
                items = [int(x) for x in items if x.lstrip("-").isdigit()]
                if not items:
                    raise ValueError
            await _set(chat_id, target_key, list(dict.fromkeys(current + items)))
        elif key in ("add_command", "add_magic"):
            if "|" not in raw:
                raise ValueError
            trigger, response = [x.strip() for x in raw.split("|", 1)]
            if not trigger or not response:
                raise ValueError
            target_key = "custom_commands" if key == "add_command" else "magic_triggers"
            current = dict(await _get(chat_id, target_key) or {})
            current[trigger.lstrip("/").casefold()] = response
            await _set(chat_id, target_key, current)
    except (ValueError, TypeError):
        await message.reply_text("❌ Invalid value. Please send a valid value or type <code>cancel</code>.", parse_mode="HTML")
        raise ApplicationHandlerStop

    context.user_data.pop("adv_pending", None)
    await message.reply_text("✅ Setting saved.")
    page = _page_for_key(key)
    text_msg, markup = await _build_page(chat_id, page)
    await message.reply_text(text_msg, reply_markup=markup, parse_mode="HTML")
    raise ApplicationHandlerStop


async def _member_join_blocklist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cm = update.chat_member
    if not cm or cm.new_chat_member.status not in ("member", "restricted"):
        return
    chat_id = cm.chat.id
    blocked = await _get(chat_id, "blocked_ids")
    if cm.new_chat_member.user.id in set(int(x) for x in blocked if str(x).lstrip("-").isdigit()):
        try:
            await context.bot.ban_chat_member(chat_id, cm.new_chat_member.user.id)
        except Exception:
            pass



from telegram import InlineKeyboardButton, InlineKeyboardMarkup

_ADV_DUR_STEPS = (10, 30, 60, 360, 720, 1440)
_ADV_PUN_OPTIONS = ("off", "warn", "kick", "mute", "ban", "delete")


def _adv_fmt_mins(mins: int) -> str:
    m = int(mins or 30)
    if m < 60:
        return f"{m}m"
    h, rem = divmod(m, 60)
    return f"{h}h" if rem == 0 else f"{h}h {rem}m"


def _adv_get_item_pun(group_id: int, key: str) -> str:
    st = _adv_load_state()
    val = str(st.get(f"{int(group_id)}:{key}:pun", "off")).lower()
    return val if val in _ADV_PUN_OPTIONS else "off"


def _adv_set_item_pun(group_id: int, key: str, pun: str) -> str:
    st = _adv_load_state()
    clean = pun.lower() if pun.lower() in _ADV_PUN_OPTIONS else "off"
    st[f"{int(group_id)}:{key}:pun"] = clean
    _adv_save_state(st)
    return clean


def _adv_get_item_dur(group_id: int, key: str) -> int:
    try:
        return int(get_adv_duration(group_id, key) or 30)
    except Exception:
        return 30


def _adv_cycle_item_dur_val(group_id: int, key: str) -> int:
    cur = _adv_get_item_dur(group_id, key)
    if cur not in _ADV_DUR_STEPS:
        cur = 30
    nxt = _ADV_DUR_STEPS[(_ADV_DUR_STEPS.index(cur) + 1) % len(_ADV_DUR_STEPS)]
    st = _adv_load_state()
    st[f"{int(group_id)}:{key}:dur"] = nxt
    _adv_save_state(st)
    return nxt


def _adv_get_selected_key(group_id: int, page: str, items: list[tuple[str, str]]) -> str:
    st = _adv_load_state()
    sel = st.get(f"{int(group_id)}:sel:{page}")
    valid = {k for k, _ in items}
    if sel in valid:
        return sel
    return items[0][0] if items else "item"


def _adv_set_selected_key(group_id: int, page: str, key: str) -> str:
    st = _adv_load_state()
    st[f"{int(group_id)}:sel:{page}"] = key
    _adv_save_state(st)
    return key


def _adv_format_item_status(group_id: int, key: str) -> str:
    pun = _adv_get_item_pun(group_id, key)
    if pun == "off":
        return "Off"
    if pun == "mute":
        return f"Mute ({_adv_fmt_mins(_adv_get_item_dur(group_id, key))})"
    if pun == "delete":
        return "Delete Messages"
    return pun.capitalize()


def _adv_build_item_selector_view(
    chat_id: int,
    page: str,
    header_title: str,
    subtitle: str,
    items: list[tuple[str, str]],
) -> tuple[str, InlineKeyboardMarkup]:
    selected = _adv_get_selected_key(chat_id, page, items)
    lines = [header_title, subtitle, ""]
    for key, label in items:
        clean_lbl = re.sub(r"^[^A-Za-z0-9]+\s*", "", label) or label
        lines.append(f"{label} (?)")
        lines.append(f"└ Status: {_adv_format_item_status(chat_id, key)}")
        lines.append("")

    rows: list[list[InlineKeyboardButton]] = []
    # 2-column item selector buttons with » SELECTED « highlight
    for idx in range(0, len(items), 2):
        row: list[InlineKeyboardButton] = []
        for k, lbl in items[idx : idx + 2]:
            short_lbl = re.sub(r"\s*\(.*?\)", "", lbl).strip().upper()
            txt = f"» {short_lbl} «" if k == selected else short_lbl
            row.append(InlineKeyboardButton(txt, callback_data=f"adv:{chat_id}:isel:{page}:{k}"[:64]))
        rows.append(row)

    # Divider row matching screenshot
    rows.append([InlineKeyboardButton("-----------", callback_data=f"adv:{chat_id}:noop:{page}")])

    cur_pun = _adv_get_item_pun(chat_id, selected)
    cur_dur = _adv_fmt_mins(_adv_get_item_dur(chat_id, selected))

    def _pbtn(code: str, title: str) -> InlineKeyboardButton:
        mark = "✅ " if cur_pun == code else ""
        return InlineKeyboardButton(f"{mark}{title}", callback_data=f"adv:{chat_id}:ipun:{page}:{selected}:{code}"[:64])

    rows.append([
        _pbtn("off", "❌ Off"),
        _pbtn("warn", "! Warn"),
        _pbtn("kick", "! Kick"),
    ])
    rows.append([
        _pbtn("mute", f"🔇 Mute ({cur_dur})"),
        _pbtn("ban", "🚫 Ban"),
    ])
    rows.append([
        _pbtn("delete", "🗑️ Delete Messages"),
    ])
    rows.append([
        InlineKeyboardButton(f"⏱️ Duration: {cur_dur}", callback_data=f"adv:{chat_id}:idur:{page}:{selected}"[:64]),
    ])
    rows.append([
        InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home"),
    ])
    return "\n".join(lines).strip(), InlineKeyboardMarkup(rows)


async def _adv_item_selector_cb(update, context):
    q = getattr(update, "callback_query", None)
    if not q:
        return
    data = getattr(q, "data", "") or ""
    if not data.startswith("adv:"):
        return
    if any(f":{x}:" in data for x in ("isel", "ipun", "idur", "noop")):
        print(f"[SEL_CB] hit data={data!r}", flush=True)
    parts = data.split(":")
    # Format: adv:<chat_id>:<action>:<page>:...
    if len(parts) < 4 or parts[2] not in ("isel", "ipun", "idur", "noop"):
        return
    try:
        gid = int(parts[1])
    except Exception:
        return
    from app.services.settings_rbac_pro import (
        NO_ACCESS_ALERT as _SEL_NO_ACCESS,
        enforce_toggle_lock as _sel_enforce_toggle,
    )
    if not await _is_admin(update, context, gid):
        try:
            await q.answer(_SEL_NO_ACCESS, show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop
    action = parts[2]
    page = parts[3]

    if action == "noop":
        try:
            await q.answer()
        except Exception:
            pass
        return

    items = ALPHA_KEYS if page == "alpha" else (MEDIA_KEYS if page == "media" else [])
    title = "🔤 Alphabets" if page == "alpha" else "🖼 Media"
    sub = (
        "Select punishment for any user who send messages written in certain alphabets."
        if page == "alpha"
        else "Choose what members may or may not send. Admins are exempt."
    )
    if not items:
        return

    if action == "isel" and len(parts) >= 5:
        _adv_set_selected_key(gid, page, ":".join(parts[4:]))
        try:
            await q.answer("Selected")
        except Exception:
            pass
    elif action == "ipun" and len(parts) >= 6:
        key = parts[4]
        pun = parts[5]
        _isel_turning_on = (str(pun).lower() != "off")
        if not await _sel_enforce_toggle(context.bot, q, gid, f"adv_item:{key}", key.replace("_", " ").title(), turning_on=_isel_turning_on):
            raise ApplicationHandlerStop
        _adv_set_selected_key(gid, page, key)
        _adv_set_item_pun(gid, key, pun)
        try:
            await q.answer(f"Punishment: {pun.upper()}")
        except Exception:
            pass
    elif action == "idur" and len(parts) >= 5:
        key = ":".join(parts[4:])
        _adv_set_selected_key(gid, page, key)
        new_m = _adv_cycle_item_dur_val(gid, key)
        try:
            await q.answer(f"Duration: {_adv_fmt_mins(new_m)}")
        except Exception:
            pass

    new_text, new_markup = _adv_build_item_selector_view(gid, page, title, sub, items)
    try:
        await q.edit_message_text(text=new_text, reply_markup=new_markup)
    except Exception:
        try:
            await q.edit_message_reply_markup(reply_markup=new_markup)
        except Exception:
            pass
    raise ApplicationHandlerStop


from telegram import InlineKeyboardButton, InlineKeyboardMarkup

_ADV_BLOCK_ITEMS = [
    ("blacklist", "👑 Blacklist", "Blacklist", "Block blacklisted users or entries from participating in the group."),
    ("join_block", "🧑 Join block", "Join block", "Restrict or block users when they join the group."),
    ("leave_block", "🚪 Leave block", "Leave block", "Take action or block users who leave the group."),
    ("join_leave_block", "🏃 Join-Leave block", "Join-Leave block", "Catch users who repeatedly join and leave the group."),
    ("multi_join_block", "👥 Multiple joins block", "Multiple joins block", "Block rapid or multiple joins in a short time."),
    ("block_bots", "🤖 Block adding bots", "Block adding bots", "If you enable this feature, users will not be able to add bots to the group.\nYou can also choose a penalty for users who try to do it."),
]

_ADV_BLOCK_PENALTIES = ("off", "warn", "kick", "mute", "ban")


def _adv_block_key(group_id: int, item_code: str) -> str:
    return f"blk:{int(group_id)}:{item_code}"


def _adv_get_block_state(group_id: int, item_code: str) -> tuple[bool, str, bool]:
    st = _adv_load_state()
    rec = st.get(_adv_block_key(group_id, item_code))
    if isinstance(rec, dict):
        active = bool(rec.get("active", False))
        pen = str(rec.get("penalty", "off")).lower()
        exempt_admin = bool(rec.get("exempt_admin", True))
    else:
        active = bool(st.get(f"{int(group_id)}:{item_code}:on", False))
        pen = str(st.get(f"{int(group_id)}:{item_code}:pun", "off")).lower()
        exempt_admin = bool(st.get(f"{int(group_id)}:{item_code}:ex_adm", True))
    if pen not in _ADV_BLOCK_PENALTIES:
        pen = "off"
    return active, pen, exempt_admin


_ADV_ROGUE_ADMIN_MODES = ("strip_add_admins", "full_demote", "off")
_ADV_ROGUE_ADMIN_LABELS = {
    "strip_add_admins": "Strip Add-Admins 🟢",
    "full_demote": "Full Demote 🔴",
    "off": "OFF ⚪",
}


def _adv_get_block_rogue_mode(group_id: int, item_code: str = "block_bots") -> str:
    st = _adv_load_state()
    rec = st.get(_adv_block_key(group_id, item_code))
    if isinstance(rec, dict) and rec.get("rogue_mode") in _ADV_ROGUE_ADMIN_MODES:
        return str(rec["rogue_mode"])
    raw = str(st.get(f"{int(group_id)}:{item_code}:rogue_mode", "strip_add_admins")).lower()
    return raw if raw in _ADV_ROGUE_ADMIN_MODES else "strip_add_admins"


def _adv_set_block_rogue_mode(group_id: int, item_code: str, mode: str) -> str:
    clean_m = str(mode or "strip_add_admins").lower()
    if clean_m not in _ADV_ROGUE_ADMIN_MODES:
        clean_m = "strip_add_admins"
    cur_a, cur_p, cur_e = _adv_get_block_state(group_id, item_code)
    cur_rm = _adv_get_block_remove_bot(group_id, item_code)
    st = _adv_load_state()
    st[_adv_block_key(group_id, item_code)] = {
        "active": cur_a,
        "penalty": cur_p,
        "exempt_admin": cur_e,
        "remove_bot": cur_rm,
        "rogue_mode": clean_m,
    }
    _adv_save_state(st)
    return clean_m


def _adv_set_block_state(
    group_id: int,
    item_code: str,
    *,
    active: bool | None = None,
    penalty: str | None = None,
    exempt_admin: bool | None = None,
) -> tuple[bool, str, bool]:
    cur_a, cur_p, cur_e = _adv_get_block_state(group_id, item_code)
    new_a = cur_a if active is None else bool(active)
    new_p = cur_p if penalty is None else (penalty.lower() if penalty.lower() in _ADV_BLOCK_PENALTIES else "off")
    new_e = cur_e if exempt_admin is None else bool(exempt_admin)
    st = _adv_load_state()
    cur_rm = _adv_get_block_remove_bot(group_id, item_code)
    cur_rg = _adv_get_block_rogue_mode(group_id, item_code)
    st[_adv_block_key(group_id, item_code)] = {
        "active": new_a,
        "penalty": new_p,
        "exempt_admin": new_e,
        "remove_bot": cur_rm,
        "rogue_mode": cur_rg,
    }
    _adv_save_state(st)
    return new_a, new_p, new_e


def _adv_get_block_remove_bot(group_id: int, item_code: str) -> bool:
    st = _adv_load_state()
    rec = st.get(_adv_block_key(group_id, item_code))
    if isinstance(rec, dict) and "remove_bot" in rec:
        return bool(rec.get("remove_bot", True))
    return bool(st.get(f"{int(group_id)}:{item_code}:rm_bot", True))


def _adv_set_block_remove_bot(group_id: int, item_code: str, val: bool) -> bool:
    cur_a, cur_p, cur_e = _adv_get_block_state(group_id, item_code)
    cur_rg = _adv_get_block_rogue_mode(group_id, item_code)
    st = _adv_load_state()
    st[_adv_block_key(group_id, item_code)] = {
        "active": cur_a,
        "penalty": cur_p,
        "exempt_admin": cur_e,
        "remove_bot": bool(val),
        "rogue_mode": cur_rg,
    }
    _adv_save_state(st)
    return bool(val)






# [ADV_INSTANT_BOT_BLOCK_START]
import logging as _adv_bb_logging
_ADV_BB_LOG = _adv_bb_logging.getLogger("elisha.block_bots")
_ADV_BOT_GUARD_DEDUP: dict[tuple[int, int], float] = {}
_ADV_BOT_GUARD_LOCKS: dict[tuple[int, int], asyncio.Lock] = {}


def _adv_bb_log(msg: str) -> None:
    print(f"[BLOCK_BOTS] {msg}", flush=True)
    try:
        _ADV_BB_LOG.warning("[BLOCK_BOTS] %s", msg)
    except Exception:
        pass


def _adv_get_bot_guard_lock(chat_id: int, bot_id: int) -> asyncio.Lock:
    key = (int(chat_id), int(bot_id))
    if len(_ADV_BOT_GUARD_LOCKS) > 1000:
        for dk in [k for k, lk in list(_ADV_BOT_GUARD_LOCKS.items()) if not lk.locked()][:500]:
            _ADV_BOT_GUARD_LOCKS.pop(dk, None)
    lock = _ADV_BOT_GUARD_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _ADV_BOT_GUARD_LOCKS[key] = lock
    return lock


async def _adv_elisha_ban_and_unban(bot, chat_id: int, bot_id: int) -> tuple[bool, str]:
    """Remove a bot cleanly via ELISHA Bot API (ban + unban so it is kicked out)."""
    try:
        await bot.ban_chat_member(chat_id, bot_id)
        try:
            await bot.unban_chat_member(chat_id, bot_id, only_if_banned=True)
        except Exception:
            pass
        return True, "elisha_removed"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


async def _adv_demote_and_remove_single_bot(
    context,
    chat_id: int,
    bot_obj,
    *,
    is_admin_hint: bool = False,
) -> tuple[bool, bool, str]:
    """Ultra-fast removal pipeline for unauthorized bots — including bots added directly as Admin!

    Flow:
      1. If the bot is known/detected to be an Admin:
           a) Immediately demote ("diss admin") via Owner's Telethon ID (`demote_bot_via_telethon`).
           b) Immediately remove via ELISHA Bot API (`ban_chat_member` + `unban_chat_member`).
           c) If Telegram propagation lags, retry ELISHA remove once after 0.2s.
           d) If ELISHA still cannot remove, fall back to `kick_bot_via_telethon`.
      2. If the bot joined as a normal member:
           a) Immediately remove via ELISHA Bot API (~50ms).
           b) If ELISHA fails (e.g. promoted to Admin in a race), immediately run Telethon Demote -> ELISHA Remove -> Telethon Kick fallback!

    Returns `(removed_ok: bool, was_demoted_via_telethon: bool, detail: str)`.
    """
    bid = int(bot_obj.id)
    b_un = str(getattr(bot_obj, "username", "") or "").strip().lstrip("@") or None

    # Check live admin status only if not already known from chat_member update
    bot_is_admin = bool(is_admin_hint)
    if not bot_is_admin:
        try:
            cm_b = await context.bot.get_chat_member(chat_id, bid)
            if str(getattr(cm_b, "status", "") or "").lower() in ("administrator", "creator"):
                bot_is_admin = True
        except Exception:
            pass

    # FAST PATH 1: Regular (non-admin) bot -> direct ELISHA removal first!
    if not bot_is_admin:
        ok, err = await _adv_elisha_ban_and_unban(context.bot, chat_id, bid)
        if ok:
            return True, False, "elisha_direct"
        _adv_bb_log(f"direct ELISHA remove failed for bot={bid} chat={chat_id} ({err}) -> escalating to Telethon demote!")

    # FAST PATH 2: Bot added/promoted as Admin -> Demote via Owner Telethon ID -> Remove via ELISHA!
    from app.services.telethon_resolver import demote_bot_via_telethon, kick_bot_via_telethon

    demoted, dem_detail = await demote_bot_via_telethon(chat_id, bid, bot_username=b_un)
    _adv_bb_log(f"telethon demote bot={bid} (@{b_un or '?'}) chat={chat_id} -> ok={demoted} ({dem_detail})")

    if demoted:
        # Immediately remove via ELISHA Bot API!
        ok1, err1 = await _adv_elisha_ban_and_unban(context.bot, chat_id, bid)
        if ok1:
            return True, True, "telethon_demote_then_elisha_remove"

        # Brief 0.2s retry in case Telegram supergroup shard needs a tick after EditAdminRequest
        await asyncio.sleep(0.2)
        ok2, err2 = await _adv_elisha_ban_and_unban(context.bot, chat_id, bid)
        if ok2:
            return True, True, "telethon_demote_then_elisha_remove_retry"

        _adv_bb_log(f"ELISHA remove after demote failed bot={bid} chat={chat_id} ({err2}) -> Telethon kick fallback!")
        ok_tk, tk_detail = await kick_bot_via_telethon(chat_id, bid, bot_username=b_un)
        if ok_tk:
            return True, True, "telethon_demote_and_kick"
        return False, True, f"demoted_but_remove_failed:{err2}|{tk_detail}"

    # Even if demote returned False (e.g. bot was already demoted by a race), try ELISHA + Telethon kick!
    ok_e, err_e = await _adv_elisha_ban_and_unban(context.bot, chat_id, bid)
    if ok_e:
        return True, False, "elisha_after_demote_noop"
    ok_tk2, tk_detail2 = await kick_bot_via_telethon(chat_id, bid, bot_username=b_un)
    if ok_tk2:
        return True, False, "telethon_kick_direct"
    return False, False, f"demote_failed:{dem_detail}|elisha:{err_e}|telethon_kick:{tk_detail2}"


async def _adv_apply_block_bots(
    context,
    chat_id: int,
    adder,
    added_bots: list,
    reply_msg=None,
    source: str = "msg",
    is_admin_bot: bool = False,
):
    # ELISHA_BLOCK_BOTS_PRO_V120:
    # - Bot Owner & Owner Telethon ID: always exempt
    # - Admins / Group Creator:
    #     * Exempt Admins ON  -> allowed (no bot removal, no penalty)
    #     * Exempt Admins OFF -> INSTANTLY demote via Owner's Telethon ID (if added as Admin)
    #                            and remove the bot via ELISHA! (NEVER warn/kick/mute/ban admins!)
    # - Regular Members:
    #     * Remove the added bot (with Telethon demote if somehow admin) + apply configured penalty!
    import time
    from telegram import ChatPermissions
    from app.services.telethon_resolver import get_telethon_owner_id_cached

    if not added_bots:
        return
    active, pen, exempt_admin = _adv_get_block_state(chat_id, "block_bots")
    rm_bot = _adv_get_block_remove_bot(chat_id, "block_bots")
    adder_id = getattr(adder, "id", None)
    bot_ids = [getattr(b, "id", None) for b in added_bots]
    _adv_bb_log(
        f"trigger src={source} chat={chat_id} adder={adder_id} bots={bot_ids} "
        f"is_admin_bot={is_admin_bot} active={active} pen={pen} exempt_admin={exempt_admin} remove_bot={rm_bot}"
    )

    if not active:
        _adv_bb_log(f"skip chat={chat_id}: Status is Off")
        return

    # 1. Bot Owner (and Owner's Telethon ID) is ALWAYS exempt
    tr_owner_id = get_telethon_owner_id_cached()
    if adder_id and (_elisha_is_owner(int(adder_id)) or (tr_owner_id and int(adder_id) == int(tr_owner_id))):
        _adv_bb_log(f"skip chat={chat_id}: adder={adder_id} is Bot/Telethon Owner (always exempt)")
        return

    # 2. Always determine whether the adder is a Group Admin / Creator / Anonymous Admin
    adder_is_admin = False
    adder_is_creator = False
    adder_role_verified = False
    if adder_id:
        if int(adder_id) == 1087968824:
            # Telegram GroupAnonymousBot (Anonymous Admin)
            adder_is_admin = True
            adder_role_verified = True
        else:
            try:
                mem = await context.bot.get_chat_member(chat_id, int(adder_id))
                st = str(getattr(mem, "status", "")).lower()
                adder_is_creator = st in ("creator", "owner")
                adder_is_admin = adder_is_creator or st == "administrator"
                adder_role_verified = True
            except Exception as _me:
                _adv_bb_log(f"admin check failed chat={chat_id} adder={adder_id}: {_me}")
                cached_adm = _ADMIN_CACHE.get((int(chat_id), int(adder_id)))
                if cached_adm and cached_adm[1]:
                    adder_is_admin = True
                    adder_role_verified = True

    # If Exempt Admins is ON and adder is Admin/Creator -> skip completely!
    if adder_is_admin and exempt_admin:
        _adv_bb_log(f"skip chat={chat_id}: adder={adder_id} is admin/creator and Exempt Admins is ON")
        return

    # 3. Serialize per-(chat_id, bot_id) & dedup ONLY after successful removal
    now = time.monotonic()
    if len(_ADV_BOT_GUARD_DEDUP) > 500:
        for dk in [k for k, ts in _ADV_BOT_GUARD_DEDUP.items() if now - ts > 60.0]:
            _ADV_BOT_GUARD_DEDUP.pop(dk, None)

    removed_bots = []
    demoted_any = False
    failed_details = []
    processed_bots = []

    for b in added_bots:
        k = (int(chat_id), int(b.id))
        lock = _adv_get_bot_guard_lock(chat_id, b.id)
        async with lock:
            now_in = time.monotonic()
            if now_in - _ADV_BOT_GUARD_DEDUP.get(k, 0.0) < 12.0:
                continue
            processed_bots.append(b)
            if rm_bot:
                ok_rm, was_dem, detail = await _adv_demote_and_remove_single_bot(
                    context,
                    chat_id,
                    b,
                    is_admin_hint=is_admin_bot,
                )
                if ok_rm:
                    _ADV_BOT_GUARD_DEDUP[k] = time.monotonic()
                    removed_bots.append(b)
                    if was_dem:
                        demoted_any = True
                    _adv_bb_log(
                        f"SUCCESS bot={b.id} chat={chat_id} mode={detail} "
                        f"demoted={was_dem} adder_is_admin={adder_is_admin}"
                    )
                else:
                    failed_details.append(f"{getattr(b, 'username', None) or b.id}: {detail}")
                    _adv_bb_log(f"FAILED bot={b.id} chat={chat_id}: {detail}")
            else:
                _ADV_BOT_GUARD_DEDUP[k] = time.monotonic()

    if not processed_bots:
        return

    bot_removed = bool(removed_bots)

    # ELISHA_ROGUE_ADMIN_COUNTERMEASURE_V120_1:
    # If Telethon could NOT demote the added Admin-Bot (e.g. ChatAdminRequiredError because another
    # promoted admin added it) -> immediately neutralize that rogue admin via Owner's Telethon ID
    # (strip `add_admins` or full demote), and alert ONLY the Bot Owner privately (NEVER other admins/creator)!
    if failed_details and rm_bot:
        rogue_mode = _adv_get_block_rogue_mode(chat_id, "block_bots")
        cm_ran = False
        cm_ok = False
        cm_detail = "skipped"
        can_neutralize_adder = (
            adder_is_admin
            and (not adder_is_creator)
            and bool(adder_id)
            and int(adder_id) != 1087968824
            and rogue_mode != "off"
        )
        if can_neutralize_adder:
            cm_ran = True
            try:
                from app.services.telethon_resolver import neutralize_rogue_admin_via_telethon

                adder_un = str(getattr(adder, "username", "") or "").strip().lstrip("@") or None
                cm_ok, cm_detail = await neutralize_rogue_admin_via_telethon(
                    chat_id,
                    int(adder_id),
                    admin_username=adder_un,
                    mode=rogue_mode,
                )
                _adv_bb_log(
                    f"ROGUE_ADMIN_COUNTERMEASURE chat={chat_id} rogue_admin={adder_id} "
                    f"mode={rogue_mode} ok={cm_ok} detail={cm_detail}"
                )
            except Exception as _cm_exc:
                cm_ok = False
                cm_detail = f"{type(_cm_exc).__name__}: {_cm_exc}"
                _adv_bb_log(f"ROGUE_ADMIN_COUNTERMEASURE_ERR chat={chat_id} rogue_admin={adder_id}: {cm_detail}")

        # STRICTLY OWNER-ONLY PRIVATE DM ALERT (NEVER sent to Group Creator or any other admin!)
        try:
            chat_title_str = str(chat_id)
            try:
                ch_obj = await context.bot.get_chat(chat_id)
                if getattr(ch_obj, "title", None):
                    chat_title_str = f"{html_escape(ch_obj.title)} (<code>{chat_id}</code>)"
            except Exception:
                chat_title_str = f"<code>{chat_id}</code>"

            if adder and adder_id:
                adm_name = html_escape(getattr(adder, "full_name", None) or getattr(adder, "first_name", None) or str(adder_id))
                adm_un_s = str(getattr(adder, "username", "") or "").strip().lstrip("@")
                adm_disp = f'<a href="tg://user?id={int(adder_id)}">{adm_name}</a>'
                if adm_un_s:
                    adm_disp += f" (@{html_escape(adm_un_s)})"
                adm_disp += f" · <code>{int(adder_id)}</code>"
            else:
                adm_disp = f"<code>{adder_id}</code>"

            def _fmt_bot_dm(b_obj) -> str:
                bn = html_escape(getattr(b_obj, "first_name", None) or str(getattr(b_obj, "id", "Bot")))
                bun = str(getattr(b_obj, "username", "") or "").strip().lstrip("@")
                bid_s = getattr(b_obj, "id", "?")
                return f"{bn} (@{html_escape(bun)} · <code>{bid_s}</code>)" if bun else f"{bn} (<code>{bid_s}</code>)"

            bots_disp = ", ".join(_fmt_bot_dm(b) for b in processed_bots)
            err_txt = html_escape("\n".join(failed_details)[:500])

            if cm_ran and cm_ok:
                if cm_detail == "stripped_add_admins_right":
                    cm_line = "✅ <b>Countermeasure:</b> Stripped <code>Add New Admins</code> right from this admin via Telethon."
                else:
                    cm_line = "✅ <b>Countermeasure:</b> Fully demoted this rogue admin via Telethon."
            elif cm_ran:
                cm_line = f"⚠️ <b>Countermeasure Failed:</b> <code>{html_escape(cm_detail[:220])}</code>"
            elif adder_is_creator:
                cm_line = "ℹ️ <b>Countermeasure:</b> Skipped (adder is Group Creator)."
            elif rogue_mode == "off":
                cm_line = "ℹ️ <b>Countermeasure:</b> Disabled (<code>OFF</code> in Block adding bots)."
            else:
                cm_line = "ℹ️ <b>Countermeasure:</b> Not applicable (non-admin / anonymous adder)."

            owner_dm_text = (
                "🚨 <b>OWNER-ONLY ALERT · Unauthorized Admin-Bot Detected</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"• <b>Group:</b> {chat_title_str}\n"
                f"• <b>Added By:</b> {adm_disp}\n"
                f"• <b>Bot Added:</b> {bots_disp}\n"
                f"• <b>Bot Demote Result:</b> <code>{err_txt}</code>\n"
                f"{cm_line}\n\n"
                "<blockquote>🔒 This alert was sent strictly to you (Bot Owner) only — no other admin or group creator was notified.</blockquote>"
            )

            dm_kb = None
            if can_neutralize_adder and cm_ok and cm_detail == "stripped_add_admins_right":
                dm_kb = InlineKeyboardMarkup([[
                    _styled_btn(
                        "⬇️ Full Demote This Admin",
                        callback_data=f"adv:{chat_id}:rogue_demote:{int(adder_id)}",
                        style="danger",
                    )
                ]])

            for oid in _elisha_get_owner_ids():
                await context.bot.send_message(
                    chat_id=oid,
                    text=owner_dm_text,
                    parse_mode="HTML",
                    reply_markup=dm_kb,
                )
        except Exception:
            pass

    # Format clean professional bot list (with @username if available)
    def _fmt_bot_item(b_obj) -> str:
        b_name = html_escape(getattr(b_obj, "first_name", None) or getattr(b_obj, "username", None) or str(getattr(b_obj, "id", "Bot")))
        b_un = str(getattr(b_obj, "username", "") or "").strip().lstrip("@")
        return f"{b_name} (<code>@{html_escape(b_un)}</code>)" if b_un else b_name

    bot_names = ", ".join(_fmt_bot_item(b) for b in (removed_bots or processed_bots))
    enforce_lbl = "Demoted &amp; Removed from group" if demoted_any else "Removed from group"

    # 5. If adder is an Admin / Creator -> NEVER apply Warn / Kick / Mute / Ban penalty! Only demote & remove the bot.
    if adder_is_admin:
        _adv_bb_log(
            f"admin_bot_only chat={chat_id} adder={adder_id} bot_removed={bot_removed} "
            f"demoted={demoted_any} (no penalty on admin)"
        )
        if bot_removed:
            notice = (
                "🛡️ <b>Security Guard · Unauthorized Bot Removed</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"▸ <b>Target:</b> {bot_names}\n"
                f"▸ <b>Enforcement:</b> {enforce_lbl}\n\n"
                "<blockquote>External bots (including admin bots) are restricted in this group. "
                "The bot has been demoted &amp; removed — admins are exempt from penalties.</blockquote>\n"
                "— <i>ELISHA Security</i>"
            )
            try:
                if reply_msg:
                    await reply_msg.reply_text(notice, parse_mode="HTML")
                else:
                    await context.bot.send_message(chat_id, notice, parse_mode="HTML")
            except Exception:
                pass
        return

    # 6. Regular Member ONLY -> Apply configured penalty (Warn / Kick / Mute / Ban)
    if (
        adder
        and adder_role_verified
        and pen != "off"
        and not getattr(adder, "is_bot", False)
    ):
        try:
            if pen == "ban":
                await context.bot.ban_chat_member(chat_id, adder.id)
                action_txt = "Banned"
            elif pen == "kick":
                await context.bot.ban_chat_member(chat_id, adder.id)
                await context.bot.unban_chat_member(chat_id, adder.id, only_if_banned=True)
                action_txt = "Kicked"
            elif pen == "mute":
                await context.bot.restrict_chat_member(
                    chat_id,
                    adder.id,
                    permissions=ChatPermissions(can_send_messages=False),
                )
                action_txt = "Permanently Muted"
            elif pen == "warn":
                action_txt = "Warned"
            else:
                action_txt = ""

            if action_txt:
                _adv_bb_log(f"applied penalty={action_txt} to member adder={adder.id} in chat={chat_id}")
                bot_status = f"{bot_names} ({'Demoted & Removed' if demoted_any else 'Removed'})" if bot_removed else bot_names
                notice = (
                    "🛡️ <b>Security Enforcement · Bot Guard</b>\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"▸ <b>Member:</b> {adder.mention_html()}\n"
                    f"▸ <b>Target:</b> {bot_status}\n"
                    f"▸ <b>Action:</b> {action_txt}\n\n"
                    "<blockquote>Adding unauthorized bots is strictly prohibited in this group. "
                    "Security enforcement has been applied automatically.</blockquote>\n"
                    "— <i>ELISHA Security</i>"
                )
                try:
                    if reply_msg:
                        await reply_msg.reply_text(notice, parse_mode="HTML")
                    else:
                        await context.bot.send_message(chat_id, notice, parse_mode="HTML")
                except Exception:
                    pass
        except Exception as _pen_e:
            _adv_bb_log(f"FAILED penalty={pen} on adder={adder.id} in chat={chat_id}: {_pen_e}")
    elif bot_removed:
        notice = (
            "🛡️ <b>Security Guard · Unauthorized Bot Removed</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"▸ <b>Target:</b> {bot_names}\n"
            f"▸ <b>Enforcement:</b> {enforce_lbl}\n\n"
            "<blockquote>External bots are restricted in this group and have been automatically removed.</blockquote>\n"
            "— <i>ELISHA Security</i>"
        )
        try:
            if reply_msg:
                await reply_msg.reply_text(notice, parse_mode="HTML")
            else:
                await context.bot.send_message(chat_id, notice, parse_mode="HTML")
        except Exception:
            pass


async def _adv_block_bots_enforce(update, context):
    msg = getattr(update, "effective_message", None)
    chat = getattr(update, "effective_chat", None)
    if not msg or not chat or getattr(chat, "type", "") not in ("group", "supergroup"):
        return
    new_members = getattr(msg, "new_chat_members", None) or []
    me_id = getattr(getattr(context, "bot", None), "id", None)
    added_bots = [m for m in new_members if getattr(m, "is_bot", False) and m.id != me_id]
    if not added_bots:
        return
    await _adv_apply_block_bots(
        context,
        chat.id,
        getattr(msg, "from_user", None),
        added_bots,
        reply_msg=msg,
        source="new_chat_members",
        is_admin_bot=False,
    )


async def _adv_block_bots_chat_member(update, context):
    cmu = getattr(update, "chat_member", None)
    if not cmu:
        return
    chat = getattr(cmu, "chat", None)
    if not chat or getattr(chat, "type", "") not in ("group", "supergroup"):
        return
    old_st = str(getattr(getattr(cmu, "old_chat_member", None), "status", "") or "").lower()
    new_m = getattr(cmu, "new_chat_member", None)
    new_st = str(getattr(new_m, "status", "") or "").lower()
    target = getattr(new_m, "user", None)
    me_id = getattr(getattr(context, "bot", None), "id", None)
    if not target or not getattr(target, "is_bot", False) or target.id == me_id:
        return

    # Catch ALL unauthorized bot additions & admin promotions:
    # 1) Direct join or add-as-admin: left/kicked -> member/restricted/administrator
    # 2) Existing bot promoted to admin: member/restricted -> administrator
    joined_fresh = old_st in ("left", "kicked") and new_st in ("member", "restricted", "administrator")
    promoted_to_admin = old_st in ("member", "restricted") and new_st == "administrator"
    if joined_fresh or promoted_to_admin:
        await _adv_apply_block_bots(
            context,
            chat.id,
            getattr(cmu, "from_user", None),
            [target],
            reply_msg=None,
            source="chat_member_admin" if new_st == "administrator" else "chat_member",
            is_admin_bot=(new_st == "administrator"),
        )
# [ADV_INSTANT_BOT_BLOCK_END]

def _adv_fmt_penalty(pen: str) -> str:
    mapping = {
        "off": "Off",
        "warn": "Warn",
        "kick": "Kick",
        "mute": "Mute",
        "ban": "Ban",
    }
    return mapping.get(str(pen).lower(), "Off")


def _adv_blocks_menu_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    text = "🔒 Blocks\nChoose a block rule to configure status and penalty."
    rows: list[list[InlineKeyboardButton]] = []
    for code, btn_lbl, _, _ in _ADV_BLOCK_ITEMS:
        rows.append([InlineKeyboardButton(btn_lbl, callback_data=f"adv:{chat_id}:bview:{code}")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:home")])
    return text, InlineKeyboardMarkup(rows)


def _adv_block_detail_view(chat_id: int, code: str) -> tuple[str, InlineKeyboardMarkup]:
    meta = next((x for x in _ADV_BLOCK_ITEMS if x[0] == code), None)
    if not meta:
        return _adv_blocks_menu_view(chat_id)
    _, btn_lbl, title, desc = meta
    active, pen, exempt_admin = _adv_get_block_state(chat_id, code)
    st_word = "Active" if active else "Off"
    ex_lbl = "ON 🟢" if exempt_admin else "OFF 🔴"
    rm_bot = _adv_get_block_remove_bot(chat_id, code) if code == "block_bots" else False
    rm_lbl = "ON 🟢" if rm_bot else "OFF 🔴"
    extra_line = f"\nRemove Bot: {rm_lbl}" if code == "block_bots" else ""
    rogue_mode = _adv_get_block_rogue_mode(chat_id, code) if code == "block_bots" else "off"
    rogue_lbl = _ADV_ROGUE_ADMIN_LABELS.get(rogue_mode, "Strip Add-Admins 🟢")
    if code == "block_bots":
        adm_note = (
            "Admins: Exempt (allowed)"
            if exempt_admin
            else "Admins: Bot demoted (Telethon) & removed by ELISHA"
        )
        demote_line = "\nAdmin-Bot Demote: ON 🟢 (Owner Telethon → ELISHA Remove)" if rm_bot else "\nAdmin-Bot Demote: OFF 🔴"
        rogue_line = f"\nRogue Admin Fallback: {rogue_lbl} (Alert: Owner Only)"
        body = (
            f"{btn_lbl}\n{desc}\n\n"
            f"Status: {st_word} (Member Penalty: {_adv_fmt_penalty(pen)})\n"
            f"Exempt Admins: {ex_lbl}{extra_line}{demote_line}{rogue_line}\n"
            f"{adm_note}"
        )
    else:
        body = (
            f"{btn_lbl}\n{desc}\n\n"
            f"Status: {st_word} (Penalty: {_adv_fmt_penalty(pen)})\n"
            f"Exempt Admins: {ex_lbl}{extra_line}"
        )

    off_mark = "✓ " if not active else ""
    on_mark = "✓ " if active else ""

    def _p_btn(pcode: str, plbl: str) -> InlineKeyboardButton:
        mark = "✅ " if pen == pcode else ""
        return InlineKeyboardButton(f"{mark}{plbl}", callback_data=f"adv:{chat_id}:bpen:{code}:{pcode}")

    rows = [
        [
            InlineKeyboardButton(f"{off_mark}Turn off", callback_data=f"adv:{chat_id}:btog:{code}:0"),
            InlineKeyboardButton(f"{on_mark}Turn on", callback_data=f"adv:{chat_id}:btog:{code}:1"),
        ],
        [
            InlineKeyboardButton(f"🛡️ Exempt Admins: {ex_lbl}", callback_data=f"adv:{chat_id}:bex:{code}"),
        ],
        *(
            [
                [InlineKeyboardButton(f"🤖 Remove Bot: {rm_lbl}", callback_data=f"adv:{chat_id}:brm:{code}")],
                [InlineKeyboardButton(f"⚡ Rogue Admin: {rogue_lbl}", callback_data=f"adv:{chat_id}:brogue:{code}")],
            ]
            if code == "block_bots"
            else []
        ),
        [
            _p_btn("off", "❌ Off"),
            _p_btn("warn", "! Warn"),
        ],
        [
            _p_btn("kick", "! Kick"),
            _p_btn("mute", "🔇 Mute"),
            _p_btn("ban", "🚫 Ban"),
        ],
        [
            InlineKeyboardButton("⬅️ Back", callback_data=f"adv:{chat_id}:page:blocks"),
        ],
    ]
    return body, InlineKeyboardMarkup(rows)


async def _adv_blocks_cb(update, context):
    q = getattr(update, "callback_query", None)
    if not q:
        return
    data = getattr(q, "data", "") or ""
    if not data.startswith("adv:"):
        return
    parts = data.split(":")
    if len(parts) < 4 or parts[2] not in ("bview", "btog", "bpen", "bex", "brm", "brogue"):
        return
    try:
        gid = int(parts[1])
    except Exception:
        return
    from app.services.settings_rbac_pro import (
        NO_ACCESS_ALERT as _BLK_NO_ACCESS,
        enforce_parent_lock as _blk_enforce_parent,
        enforce_toggle_lock as _blk_enforce_toggle,
    )
    if not await _is_admin(update, context, gid):
        try:
            await q.answer(_BLK_NO_ACCESS, show_alert=True)
        except Exception:
            pass
        raise ApplicationHandlerStop
    act = parts[2]
    code = parts[3]
    _blk_title = next((x[2] for x in _ADV_BLOCK_ITEMS if x[0] == code), code.replace("_", " ").title())

    if act == "bview":
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer()
        except Exception:
            pass
    elif act == "btog" and len(parts) >= 5:
        on_flag = parts[4] == "1"
        if not await _blk_enforce_toggle(context.bot, q, gid, f"block:{code}", _blk_title, turning_on=on_flag):
            raise ApplicationHandlerStop
        _adv_set_block_state(gid, code, active=on_flag)
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer("Turned on" if on_flag else "Turned off")
        except Exception:
            pass
    elif act == "bpen" and len(parts) >= 5:
        pen = parts[4]
        if not await _blk_enforce_parent(context.bot, q, gid, f"block:{code}", _blk_title):
            raise ApplicationHandlerStop
        _adv_set_block_state(gid, code, penalty=pen)
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer(f"Penalty: {_adv_fmt_penalty(pen)}")
        except Exception:
            pass
    elif act == "bex":
        if not await _blk_enforce_parent(context.bot, q, gid, f"block:{code}", _blk_title):
            raise ApplicationHandlerStop
        _, _, cur_ex = _adv_get_block_state(gid, code)
        nxt_ex = not cur_ex
        _adv_set_block_state(gid, code, exempt_admin=nxt_ex)
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer(f"Exempt Admins: {'ON' if nxt_ex else 'OFF'}")
        except Exception:
            pass
    elif act == "brm":
        if not await _blk_enforce_parent(context.bot, q, gid, f"block:{code}", _blk_title):
            raise ApplicationHandlerStop
        nxt_rm = not _adv_get_block_remove_bot(gid, code)
        _adv_set_block_remove_bot(gid, code, nxt_rm)
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer(f"Remove Bot: {'ON' if nxt_rm else 'OFF'}")
        except Exception:
            pass
    elif act == "brogue":
        if not await _blk_enforce_parent(context.bot, q, gid, f"block:{code}", _blk_title):
            raise ApplicationHandlerStop
        cur_rg = _adv_get_block_rogue_mode(gid, code)
        idx_rg = _ADV_ROGUE_ADMIN_MODES.index(cur_rg) if cur_rg in _ADV_ROGUE_ADMIN_MODES else 0
        nxt_rg = _ADV_ROGUE_ADMIN_MODES[(idx_rg + 1) % len(_ADV_ROGUE_ADMIN_MODES)]
        _adv_set_block_rogue_mode(gid, code, nxt_rg)
        txt, mk = _adv_block_detail_view(gid, code)
        try:
            await q.answer(f"Rogue Admin Fallback: {_ADV_ROGUE_ADMIN_LABELS.get(nxt_rg, nxt_rg)}")
        except Exception:
            pass
    else:
        return

    try:
        await q.edit_message_text(text=txt, reply_markup=mk)
    except Exception:
        try:
            await q.edit_message_reply_markup(reply_markup=mk)
        except Exception:
            pass
    raise ApplicationHandlerStop

def register_advanced_group_settings(application) -> None:
    from app.handlers.sticker_ban_manager import register_sticker_ban_manager
    register_sticker_ban_manager(application)
    application.add_handler(CallbackQueryHandler(_callback, pattern=r"^adv:-?\d+:"), group=-5)
    from app.services.link_type_rules import link_type_rules_callback as _ltr_cb_v100
    application.add_handler(CallbackQueryHandler(_ltr_cb_v100, pattern=r"^ltr:"), group=-151)
    # ELISHA_V111_DELETING_MESSAGES: High-priority (-142) catches ALL service updates & /commands before any Stop
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.ALL, advanced_service_message_guard), group=-142)
    # ELISHA_V111_1_ADULT_MEDIA_BAN: High-priority (-141) Ultra-Fast AI Vision NSFW guard (Photos + Videos + GIFs + Stickers + Docs)
    application.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS & (
                filters.PHOTO
                | filters.Sticker.ALL
                | filters.ANIMATION
                | filters.VIDEO
                | filters.VIDEO_NOTE
                | filters.Document.IMAGE
                | filters.Document.VIDEO
                | filters.Document.MimeType("application/octet-stream")
            ),
            advanced_adult_media_guard,
        ),
        group=-141,
    )
    application.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.ALL, advanced_group_guard), group=-27)
    application.add_handler(
        MessageHandler((filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & filters.TEXT, advanced_input_handler),
        group=-8,
    )
    application.add_handler(ChatMemberHandler(_member_join_blocklist, ChatMemberHandler.CHAT_MEMBER), group=-25)


async def _adv_pun_dur_cb(update, context):
    q = getattr(update, "callback_query", None)
    if not q:
        return
    data = getattr(q, "data", "") or ""
    if not data.startswith("adv:"):
        return
    parts = data.split(":")
    kind = "pun" if ":pun:" in data else ("dur" if ":dur:" in data else "")
    if not kind or len(parts) < 4:
        return
    try:
        m = re.search(r"-?\d+", data)
        gid = int(m.group(0)) if m else 0
        mkey = parts[-1] or "arabic"
    except Exception:
        gid, mkey = 0, "arabic"

    if kind == "pun":
        nxt = _adv_cycle_item_pun(gid, mkey)
        toast = f"Punishment: {nxt.upper()}"
    else:
        nxt = _adv_cycle_item_dur(gid, mkey)
        toast = f"Duration: {_adv_fmt_dur(nxt)}"

    try:
        await q.answer(toast, show_alert=False)
    except Exception:
        pass

    try:
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        msg = q.message
        rm = getattr(msg, "reply_markup", None)
        rows = [list(r) for r in (getattr(rm, "inline_keyboard", None) or [])]
        pun_val = str(_adv_load_state().get(f"{gid}:{mkey}:pun", "off")).lower()
        pun_lbl = "OFF" if pun_val == "off" else _ADV_PUNISHMENT_LABELS.get(pun_val, pun_val.upper())
        dur_lbl = _adv_fmt_dur(get_adv_duration(gid, mkey))
        pun_cd = f"adv:{gid}:pun:{mkey}"
        dur_cd = f"adv:{gid}:dur:{mkey}"
        new_rows = []
        for r in rows:
            new_r = []
            for btn in r:
                cd = getattr(btn, "callback_data", "") or ""
                if cd == pun_cd:
                    new_r.append(InlineKeyboardButton(f"⚖️ {pun_lbl}", callback_data=pun_cd))
                elif cd == dur_cd:
                    new_r.append(InlineKeyboardButton(f"⏱️ {dur_lbl}", callback_data=dur_cd))
                else:
                    new_r.append(btn)
            new_rows.append(new_r)
        await q.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(new_rows))
    except Exception:
        pass


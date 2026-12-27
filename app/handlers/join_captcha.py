"""Advanced Join Captcha, DM Join-Request Verification, Auto-Approve & Welcome DM.

All settings are persisted per group in SQLite.
Supports:
- In-group Join Captcha (soft-mute until solved; Click / Numbers / Math modes)
- DM Join-Request Captcha (ChatJoinRequest -> DM challenge -> immediate or delayed approval)
- Welcome DM & Auto-Approve + Welcome DM with delivery/error reporting
- Max wrong attempts & re-request cooldown in minutes
- Custom Join Welcome (text/photo with full Telegram HTML styling preserved)
- Full /cancel and off/reset to default support
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
from datetime import datetime, timezone
from html import escape as html_escape
import json
import logging
import random
import time
from typing import Any

from sqlalchemy import select, text
from telegram import (
    ChatPermissions,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ChatType
from telegram.error import BadRequest, Forbidden
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.db.session import SessionLocal
from app.models.group import Group

OWNER_ID = 8949872235
logger = logging.getLogger(__name__)

DEFAULT_JOIN_CONFIRM = (
    "✅ <b>Verification Complete!</b>\n\n"
    "You have been approved to join <b>{group}</b>. Welcome aboard!"
)
DEFAULT_JOIN_CONFIRM_DELAY = (
    "✅ <b>Verification Complete!</b>\n\n"
    "Your join request for <b>{group}</b> will be approved automatically in <b>{delay} seconds</b>."
)
DEFAULT_WELCOME_DM = (
    "👋 Welcome to <b>{group}</b>, {name}!\n\n"
    "Please follow the group rules and enjoy your stay."
)

DEFAULTS: dict[str, Any] = {
    "captcha_enabled": False,
    "join_req_captcha": False,
    "join_delay": 0,
    "join_confirm": "",
    "join_confirm_delay": "",
    "captcha_mode": "numbers",   # click | numbers | math
    "join_welcome_html": "",
    "join_welcome_photo_id": "",
    "welcome_dm_enabled": False,
    "auto_approve_welcome_dm": False,
    "welcome_dm_text": "",
    "max_attempts": 3,
    "cooldown_minutes": 10,
}

_TABLES_READY = False
_TABLES_LOCK = asyncio.Lock()
_CFG_CACHE: dict[int, tuple[float, dict[str, Any]]] = {}
_CFG_CACHE_TTL = 15.0


async def ensure_join_captcha_tables() -> None:
    global _TABLES_READY
    if _TABLES_READY:
        return
    async with _TABLES_LOCK:
        if _TABLES_READY:
            return
        async with SessionLocal() as session:
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS join_captcha_settings (
                    chat_id BIGINT PRIMARY KEY,
                    captcha_enabled INTEGER NOT NULL DEFAULT 0,
                    join_req_captcha INTEGER NOT NULL DEFAULT 0,
                    join_delay INTEGER NOT NULL DEFAULT 0,
                    join_confirm TEXT NOT NULL DEFAULT '',
                    join_confirm_delay TEXT NOT NULL DEFAULT '',
                    captcha_mode TEXT NOT NULL DEFAULT 'numbers',
                    join_welcome_html TEXT NOT NULL DEFAULT '',
                    join_welcome_photo_id TEXT NOT NULL DEFAULT '',
                    welcome_dm_enabled INTEGER NOT NULL DEFAULT 0,
                    auto_approve_welcome_dm INTEGER NOT NULL DEFAULT 0,
                    welcome_dm_text TEXT NOT NULL DEFAULT '',
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    cooldown_minutes INTEGER NOT NULL DEFAULT 10,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS join_captcha_pending (
                    chat_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    prompt_message_id INTEGER,
                    expected_answer TEXT NOT NULL,
                    attempts_left INTEGER NOT NULL DEFAULT 3,
                    is_join_request INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, user_id, is_join_request)
                )
            """))
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS join_captcha_cooldowns (
                    chat_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                )
            """))
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS join_captcha_stats (
                    chat_id BIGINT PRIMARY KEY,
                    delivered INTEGER NOT NULL DEFAULT 0,
                    couldnt_dm INTEGER NOT NULL DEFAULT 0,
                    errors INTEGER NOT NULL DEFAULT 0,
                    approved INTEGER NOT NULL DEFAULT 0,
                    declined INTEGER NOT NULL DEFAULT 0,
                    recent_issues TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            await session.commit()
        _TABLES_READY = True


def _row_to_cfg(row) -> dict[str, Any]:
    mode = str(row["captcha_mode"] or "numbers")
    if mode not in ("click", "numbers", "math"):
        mode = "numbers"
    return {
        "captcha_enabled": bool(row["captcha_enabled"]),
        "join_req_captcha": bool(row["join_req_captcha"]),
        "join_delay": max(0, int(row["join_delay"] or 0)),
        "join_confirm": str(row["join_confirm"] or ""),
        "join_confirm_delay": str(row["join_confirm_delay"] or ""),
        "captcha_mode": mode,
        "join_welcome_html": str(row["join_welcome_html"] or ""),
        "join_welcome_photo_id": str(row["join_welcome_photo_id"] or ""),
        "welcome_dm_enabled": bool(row["welcome_dm_enabled"]),
        "auto_approve_welcome_dm": bool(row["auto_approve_welcome_dm"]),
        "welcome_dm_text": str(row["welcome_dm_text"] or ""),
        "max_attempts": max(1, int(row["max_attempts"] or 3)),
        "cooldown_minutes": max(0, int(row["cooldown_minutes"] or 0)),
    }


async def get_join_captcha_config(chat_id: int) -> dict[str, Any]:
    cid = int(chat_id)
    now = time.monotonic()
    cached = _CFG_CACHE.get(cid)
    if cached and now - cached[0] < _CFG_CACHE_TTL:
        return dict(cached[1])
    await ensure_join_captcha_tables()
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT * FROM join_captcha_settings WHERE chat_id=:c"),
            {"c": cid},
        )
        row = res.mappings().first()
    cfg = _row_to_cfg(row) if row else dict(DEFAULTS)
    _CFG_CACHE[cid] = (now, cfg)
    return dict(cfg)


async def update_join_captcha_config(chat_id: int, **fields) -> dict[str, Any]:
    await ensure_join_captcha_tables()
    cid = int(chat_id)
    cfg = await get_join_captcha_config(cid)
    for k, v in fields.items():
        if k in DEFAULTS:
            cfg[k] = v

    async with SessionLocal() as session:
        await session.execute(
            text("""
                INSERT INTO join_captcha_settings (
                    chat_id, captcha_enabled, join_req_captcha, join_delay,
                    join_confirm, join_confirm_delay, captcha_mode,
                    join_welcome_html, join_welcome_photo_id,
                    welcome_dm_enabled, auto_approve_welcome_dm, welcome_dm_text,
                    max_attempts, cooldown_minutes, updated_at
                ) VALUES (
                    :chat_id, :captcha_enabled, :join_req_captcha, :join_delay,
                    :join_confirm, :join_confirm_delay, :captcha_mode,
                    :join_welcome_html, :join_welcome_photo_id,
                    :welcome_dm_enabled, :auto_approve_welcome_dm, :welcome_dm_text,
                    :max_attempts, :cooldown_minutes, CURRENT_TIMESTAMP
                )
                ON CONFLICT(chat_id) DO UPDATE SET
                    captcha_enabled=excluded.captcha_enabled,
                    join_req_captcha=excluded.join_req_captcha,
                    join_delay=excluded.join_delay,
                    join_confirm=excluded.join_confirm,
                    join_confirm_delay=excluded.join_confirm_delay,
                    captcha_mode=excluded.captcha_mode,
                    join_welcome_html=excluded.join_welcome_html,
                    join_welcome_photo_id=excluded.join_welcome_photo_id,
                    welcome_dm_enabled=excluded.welcome_dm_enabled,
                    auto_approve_welcome_dm=excluded.auto_approve_welcome_dm,
                    welcome_dm_text=excluded.welcome_dm_text,
                    max_attempts=excluded.max_attempts,
                    cooldown_minutes=excluded.cooldown_minutes,
                    updated_at=CURRENT_TIMESTAMP
            """),
            {
                "chat_id": cid,
                "captcha_enabled": int(bool(cfg["captcha_enabled"])),
                "join_req_captcha": int(bool(cfg["join_req_captcha"])),
                "join_delay": int(cfg["join_delay"]),
                "join_confirm": str(cfg["join_confirm"]),
                "join_confirm_delay": str(cfg["join_confirm_delay"]),
                "captcha_mode": str(cfg["captcha_mode"]),
                "join_welcome_html": str(cfg["join_welcome_html"]),
                "join_welcome_photo_id": str(cfg["join_welcome_photo_id"]),
                "welcome_dm_enabled": int(bool(cfg["welcome_dm_enabled"])),
                "auto_approve_welcome_dm": int(bool(cfg["auto_approve_welcome_dm"])),
                "welcome_dm_text": str(cfg["welcome_dm_text"]),
                "max_attempts": int(cfg["max_attempts"]),
                "cooldown_minutes": int(cfg["cooldown_minutes"]),
            },
        )
        await session.commit()
    _CFG_CACHE[cid] = (time.monotonic(), dict(cfg))
    return cfg


async def get_join_captcha_summary_label(chat_id: int) -> str:
    cfg = await get_join_captcha_config(chat_id)
    active = cfg["captcha_enabled"] or cfg["join_req_captcha"] or cfg["welcome_dm_enabled"] or cfg["auto_approve_welcome_dm"]
    return "🔒 Join Captcha · 🟢 ON" if active else "🔒 Join Captcha · 🔴 OFF"


async def _record_stat(chat_id: int, field: str, issue: str | None = None) -> None:
    await ensure_join_captcha_tables()
    cid = int(chat_id)
    if field not in ("delivered", "couldnt_dm", "errors", "approved", "declined"):
        return
    async with SessionLocal() as session:
        await session.execute(
            text("INSERT OR IGNORE INTO join_captcha_stats (chat_id) VALUES (:c)"),
            {"c": cid},
        )
        if issue:
            res = await session.execute(
                text("SELECT recent_issues FROM join_captcha_stats WHERE chat_id=:c"),
                {"c": cid},
            )
            raw = res.scalar_one_or_none() or "[]"
            try:
                issues = json.loads(raw)
                if not isinstance(issues, list):
                    issues = []
            except Exception:
                issues = []
            ts = datetime.now(timezone.utc).strftime("%d %b %H:%M UTC")
            issues.append(f"[{ts}] {issue[:160]}")
            issues = issues[-8:]
            await session.execute(
                text(
                    f"UPDATE join_captcha_stats SET {field} = {field} + 1, "
                    "recent_issues = :issues, updated_at = CURRENT_TIMESTAMP WHERE chat_id = :c"
                ),
                {"c": cid, "issues": json.dumps(issues, ensure_ascii=False)},
            )
        else:
            await session.execute(
                text(
                    f"UPDATE join_captcha_stats SET {field} = {field} + 1, "
                    "updated_at = CURRENT_TIMESTAMP WHERE chat_id = :c"
                ),
                {"c": cid},
            )
        await session.commit()


async def _get_report_text(chat_id: int) -> str:
    await ensure_join_captcha_tables()
    cid = int(chat_id)
    cfg = await get_join_captcha_config(cid)
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT * FROM join_captcha_stats WHERE chat_id=:c"),
            {"c": cid},
        )
        row = res.mappings().first()

    delivered = int(row["delivered"]) if row else 0
    couldnt_dm = int(row["couldnt_dm"]) if row else 0
    errors = int(row["errors"]) if row else 0
    approved = int(row["approved"]) if row else 0
    declined = int(row["declined"]) if row else 0
    try:
        issues = json.loads(row["recent_issues"]) if row else []
    except Exception:
        issues = []

    issues_block = (
        "\n".join(f"• {html_escape(str(item))}" for item in issues[-5:])
        if issues
        else "None recorded."
    )
    return (
        "📊 <b>DM Welcome &amp; Join-Captcha Report</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        f"• Welcome DM: <b>{'ON 🟢' if cfg['welcome_dm_enabled'] else 'OFF 🔴'}</b>\n"
        f"• Auto-Approve + Welcome DM: <b>{'ON 🟢' if cfg['auto_approve_welcome_dm'] else 'OFF 🔴'}</b>\n"
        f"• Join-Request Captcha: <b>{'ON 🟢' if cfg['join_req_captcha'] else 'OFF 🔴'}</b>\n\n"
        f"📬 <b>Delivered DMs:</b> {delivered}\n"
        f"🚫 <b>Couldn't DM (blocked/not started):</b> {couldnt_dm}\n"
        f"⚠️ <b>Errors:</b> {errors}\n"
        f"✅ <b>Approved:</b> {approved}\n"
        f"❌ <b>Declined:</b> {declined}\n\n"
        f"<b>Latest problems:</b>\n{issues_block}"
    )


def _dot(val: bool) -> str:
    return "🟢" if val else "⚪"


async def build_join_captcha_panel(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = await get_join_captcha_config(chat_id)
    mode = cfg["captcha_mode"]
    delay_txt = f"{cfg['join_delay']}s" if cfg["join_delay"] > 0 else "0s (Immediate)"
    cd_txt = f"{cfg['cooldown_minutes']}m" if cfg["cooldown_minutes"] > 0 else "OFF"
    confirm_state = "ON" if cfg["join_confirm"] else "DEFAULT"
    confirm_delay_state = "ON" if cfg["join_confirm_delay"] else "DEFAULT"
    jw_state = "CUSTOM" if (cfg["join_welcome_html"] or cfg["join_welcome_photo_id"]) else "DEFAULT"

    text_body = (
        "🔒 <b>Join Captcha</b>\n"
        "<i>Anti-Spam › Join Captcha</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "▸ <b>/unmuteunverified</b> — Unmutes everyone currently stuck on an unsolved join captcha, all at once.\n"
        f"▸ <b>/setjoindelay</b> — Approval delay after DM captcha: <code>{delay_txt}</code>\n"
        f"▸ <b>/setjoinconfirm</b> — Immediate approval message: <code>{confirm_state}</code>\n"
        f"▸ <b>/setjoinconfirmdelay</b> — Delayed approval message (<code>{{delay}}</code>): <code>{confirm_delay_state}</code>\n"
        f"▸ <b>/setjoinwelcome</b> — Custom DM join-welcome text/photo: <code>{jw_state}</code>\n"
        f"▸ <b>/setdmwelcome</b> — Welcome DM text (<code>{{name}}</code>, <code>{{group}}</code>)\n"
        "▸ <b>/dmwelcomereport</b> — Delivery &amp; approval status report\n"
        f"▸ <b>/setjoinattempts</b> — Max wrong DM-captcha attempts: <code>{cfg['max_attempts']}</code>\n"
        f"▸ <b>/setjoincooldown</b> — Re-request cooldown after auto-decline: <code>{cd_txt}</code>\n\n"
        f"<i>Active challenge mode: <b>{mode.upper()}</b></i>"
    )

    keyboard = [
        [InlineKeyboardButton(f"{_dot(cfg['captcha_enabled'])} JOIN CAPTCHA", callback_data=f"jc:{chat_id}:toggle:captcha_enabled")],
        [InlineKeyboardButton("🔓 UNMUTE EVERYONE STUCK ON CAPTCHA", callback_data=f"jc:{chat_id}:unmute_stuck")],
        [
            InlineKeyboardButton(f"{_dot(cfg['join_req_captcha'])} TOGGLEJOINREQCAPTCHA", callback_data=f"jc:{chat_id}:toggle:join_req_captcha"),
            InlineKeyboardButton(f"⏳ SETJOINDELAY ({cfg['join_delay']}s)", callback_data=f"jc:{chat_id}:input:join_delay"),
        ],
        [
            InlineKeyboardButton(f"{'🟢' if cfg['join_confirm'] else '⚪'} SETJOINCONFIRM", callback_data=f"jc:{chat_id}:input:join_confirm"),
            InlineKeyboardButton(f"{'🟢' if cfg['join_confirm_delay'] else '⚪'} SETJOINCONFIRMDELAY", callback_data=f"jc:{chat_id}:input:join_confirm_delay"),
        ],
        [
            InlineKeyboardButton(f"{_dot(mode == 'click')} TOGGLEJOINCLICK", callback_data=f"jc:{chat_id}:mode:click"),
            InlineKeyboardButton(f"{_dot(mode == 'numbers')} TOGGLEJOINNUMBERS", callback_data=f"jc:{chat_id}:mode:numbers"),
        ],
        [
            InlineKeyboardButton(f"{_dot(mode == 'math')} TOGGLEJOINMATH", callback_data=f"jc:{chat_id}:mode:math"),
            InlineKeyboardButton("📝 SETJOINWELCOME", callback_data=f"jc:{chat_id}:input:join_welcome"),
        ],
        [InlineKeyboardButton(f"{_dot(cfg['welcome_dm_enabled'])} WELCOME DM", callback_data=f"jc:{chat_id}:toggle:welcome_dm_enabled")],
        [InlineKeyboardButton(f"{_dot(cfg['auto_approve_welcome_dm'])} AUTO-APPROVE + WELCOME DM", callback_data=f"jc:{chat_id}:toggle:auto_approve_welcome_dm")],
        [
            InlineKeyboardButton("💬 WELCOME DM TEXT", callback_data=f"jc:{chat_id}:input:welcome_dm_text"),
            InlineKeyboardButton("📊 DM WELCOME REPORT", callback_data=f"jc:{chat_id}:report"),
        ],
        [
            InlineKeyboardButton(f"🔢 SETJOINATTEMPTS ({cfg['max_attempts']})", callback_data=f"jc:{chat_id}:input:max_attempts"),
            InlineKeyboardButton(f"⏳ SETJOINCOOLDOWN ({cd_txt})", callback_data=f"jc:{chat_id}:input:cooldown_minutes"),
        ],
        [
            InlineKeyboardButton("⬅️ BACK", callback_data=f"settings_antispam:{chat_id}"),
            InlineKeyboardButton("🏠 DASHBOARD", callback_data=f"settings_group:{chat_id}"),
        ],
    ]
    return text_body, InlineKeyboardMarkup(keyboard)


def _generate_challenge(mode: str, chat_id: int, user_id: int, is_join_req: bool) -> tuple[str, str, InlineKeyboardMarkup]:
    """Generate (prompt_instruction_html, expected_answer, reply_markup)."""
    tag = "r" if is_join_req else "g"
    if mode == "click":
        prompt = "🤖 <b>Human Verification:</b> Tap the button below to verify."
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "✅ I am Human — Verify",
                callback_data=f"jc:{chat_id}:solve:{tag}:{user_id}:ok",
            )
        ]])
        return prompt, "ok", kb

    if mode == "math":
        a = random.randint(2, 15)
        b = random.randint(2, 12)
        ans = a + b
        wrong_set = set()
        while len(wrong_set) < 3:
            cand = ans + random.choice([-4, -3, -2, -1, 1, 2, 3, 4, 5])
            if cand > 0 and cand != ans:
                wrong_set.add(cand)
        options = [ans] + list(wrong_set)
        random.shuffle(options)
        prompt = f"🧮 <b>Math Captcha:</b> What is <code>{a} + {b}</code>? Tap the correct answer below."
        btns = [
            InlineKeyboardButton(str(opt), callback_data=f"jc:{chat_id}:solve:{tag}:{user_id}:{opt}")
            for opt in options
        ]
        return prompt, str(ans), InlineKeyboardMarkup([btns[:2], btns[2:]])

    # Default: numbers mode (4-digit verification code)
    code = str(random.randint(1000, 9999))
    wrongs = set()
    while len(wrongs) < 3:
        cand = str(random.randint(1000, 9999))
        if cand != code:
            wrongs.add(cand)
    options = [code] + list(wrongs)
    random.shuffle(options)
    prompt = f"🔢 <b>Number Captcha:</b> Tap the matching code <b><code>{code}</code></b> below to verify."
    btns = [
        InlineKeyboardButton(opt, callback_data=f"jc:{chat_id}:solve:{tag}:{user_id}:{opt}")
        for opt in options
    ]
    return prompt, code, InlineKeyboardMarkup([btns[:2], btns[2:]])


async def _unmute_all_stuck(bot, chat_id: int) -> int:
    await ensure_join_captcha_tables()
    cid = int(chat_id)
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT user_id, prompt_message_id FROM join_captcha_pending WHERE chat_id=:c AND is_join_request=0"),
            {"c": cid},
        )
        rows = res.fetchall()
        await session.execute(
            text("DELETE FROM join_captcha_pending WHERE chat_id=:c AND is_join_request=0"),
            {"c": cid},
        )
        await session.commit()

    unmuted = 0
    full_perms = ChatPermissions(
        can_send_messages=True,
        can_send_audios=True,
        can_send_documents=True,
        can_send_photos=True,
        can_send_videos=True,
        can_send_video_notes=True,
        can_send_voice_notes=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
    )
    for uid, prompt_mid in rows:
        try:
            await bot.restrict_chat_member(chat_id=cid, user_id=int(uid), permissions=full_perms)
            unmuted += 1
        except Exception:
            pass
        if prompt_mid:
            try:
                await bot.delete_message(chat_id=cid, message_id=int(prompt_mid))
            except Exception:
                pass
    return unmuted


async def _send_welcome_dm(bot, chat_id: int, group_title: str, user, cfg: dict[str, Any]) -> None:
    template = cfg["welcome_dm_text"].strip() or DEFAULT_WELCOME_DM
    safe_name = html_escape(user.full_name or user.first_name or "there")
    safe_group = html_escape(group_title or "the group")
    body = template.replace("{name}", safe_name).replace("{group}", safe_group)
    try:
        await bot.send_message(chat_id=user.id, text=body, parse_mode="HTML")
        await _record_stat(chat_id, "delivered")
    except Forbidden:
        await _record_stat(chat_id, "couldnt_dm", f"Could not DM {user.id} (bot blocked or not started)")
    except Exception as exc:
        await _record_stat(chat_id, "errors", f"Welcome DM error for {user.id}: {type(exc).__name__}")


async def _is_authorized_manager(update: Update, context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> bool:
    user = update.effective_user
    if not user:
        return False
    if _elisha_is_owner(user.id):
        return True
    try:
        m = await context.bot.get_chat_member(chat_id, user.id)
        return m.status in ("administrator", "creator")
    except Exception:
        return False


# =========================================================================
# CALLBACK HANDLER (jc:{chat_id}:...)
# =========================================================================
async def join_captcha_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not (q.data or "").startswith("jc:"):
        return

    parts = (q.data or "").split(":")
    if len(parts) < 3:
        return
    try:
        chat_id = int(parts[1])
    except ValueError:
        return
    action = parts[2]

    # 1. CAPTCHA SOLVE BUTTON (public for the verifying user)
    if action == "solve" and len(parts) >= 6:
        tag = parts[3]  # "g" (in-group) or "r" (join request DM)
        try:
            target_uid = int(parts[4])
        except ValueError:
            await q.answer("Invalid verification button.", show_alert=True)
            return
        picked = parts[5]
        clicker = q.from_user
        if not clicker or clicker.id != target_uid:
            await q.answer("⛔ This verification button is not for you.", show_alert=True)
            return

        is_req = 1 if tag == "r" else 0
        await ensure_join_captcha_tables()
        async with SessionLocal() as session:
            res = await session.execute(
                text(
                    "SELECT prompt_message_id, expected_answer, attempts_left "
                    "FROM join_captcha_pending WHERE chat_id=:c AND user_id=:u AND is_join_request=:r"
                ),
                {"c": chat_id, "u": target_uid, "r": is_req},
            )
            row = res.mappings().first()

        if not row:
            await q.answer("This verification session has already expired or been completed.", show_alert=True)
            return

        expected = str(row["expected_answer"])
        attempts_left = int(row["attempts_left"] or 1)
        cfg = await get_join_captcha_config(chat_id)

        if picked == expected:
            async with SessionLocal() as session:
                await session.execute(
                    text("DELETE FROM join_captcha_pending WHERE chat_id=:c AND user_id=:u AND is_join_request=:r"),
                    {"c": chat_id, "u": target_uid, "r": is_req},
                )
                await session.commit()

            if is_req == 0:
                full_perms = ChatPermissions(
                    can_send_messages=True,
                    can_send_audios=True,
                    can_send_documents=True,
                    can_send_photos=True,
                    can_send_videos=True,
                    can_send_video_notes=True,
                    can_send_voice_notes=True,
                    can_send_polls=True,
                    can_send_other_messages=True,
                    can_add_web_page_previews=True,
                )
                try:
                    await context.bot.restrict_chat_member(chat_id=chat_id, user_id=target_uid, permissions=full_perms)
                except Exception:
                    pass
                await q.answer("✅ Verification complete! You can chat now.", show_alert=True)
                try:
                    if q.message:
                        await q.message.delete()
                except Exception:
                    pass
                return

            # Join-Request DM approval flow
            group_title = str(chat_id)
            try:
                ch = await context.bot.get_chat(chat_id)
                group_title = ch.title or group_title
            except Exception:
                pass

            delay = int(cfg["join_delay"] or 0)
            if delay > 0:
                confirm_tpl = cfg["join_confirm_delay"].strip() or DEFAULT_JOIN_CONFIRM_DELAY
                confirm_msg = (
                    confirm_tpl
                    .replace("{delay}", str(delay))
                    .replace("{group}", html_escape(group_title))
                )
                await q.answer(f"✅ Verified! Approval in {delay}s.")
                try:
                    await q.edit_message_text(confirm_msg, parse_mode="HTML")
                except Exception:
                    await context.bot.send_message(target_uid, confirm_msg, parse_mode="HTML")

                async def _delayed_approve():
                    await asyncio.sleep(delay)
                    try:
                        await context.bot.approve_chat_join_request(chat_id=chat_id, user_id=target_uid)
                        await _record_stat(chat_id, "approved")
                        if cfg["welcome_dm_enabled"]:
                            await _send_welcome_dm(context.bot, chat_id, group_title, clicker, cfg)
                    except Exception as exc:
                        await _record_stat(chat_id, "errors", f"Delayed approve failed for {target_uid}: {type(exc).__name__}")

                context.application.create_task(_delayed_approve())
            else:
                try:
                    await context.bot.approve_chat_join_request(chat_id=chat_id, user_id=target_uid)
                    await _record_stat(chat_id, "approved")
                except Exception as exc:
                    await _record_stat(chat_id, "errors", f"Immediate approve failed for {target_uid}: {type(exc).__name__}")
                confirm_tpl = cfg["join_confirm"].strip() or DEFAULT_JOIN_CONFIRM
                confirm_msg = confirm_tpl.replace("{group}", html_escape(group_title))
                await q.answer("✅ Verified & Approved!")
                try:
                    await q.edit_message_text(confirm_msg, parse_mode="HTML")
                except Exception:
                    await context.bot.send_message(target_uid, confirm_msg, parse_mode="HTML")
                if cfg["welcome_dm_enabled"]:
                    await _send_welcome_dm(context.bot, chat_id, group_title, clicker, cfg)
            return

        # Wrong answer
        attempts_left -= 1
        if attempts_left <= 0:
            async with SessionLocal() as session:
                await session.execute(
                    text("DELETE FROM join_captcha_pending WHERE chat_id=:c AND user_id=:u AND is_join_request=:r"),
                    {"c": chat_id, "u": target_uid, "r": is_req},
                )
                if is_req == 1 and cfg["cooldown_minutes"] > 0:
                    expires_at = time.time() + int(cfg["cooldown_minutes"]) * 60
                    await session.execute(
                        text(
                            "INSERT INTO join_captcha_cooldowns (chat_id, user_id, expires_at) "
                            "VALUES (:c, :u, :e) ON CONFLICT(chat_id, user_id) DO UPDATE SET expires_at=excluded.expires_at"
                        ),
                        {"c": chat_id, "u": target_uid, "e": expires_at},
                    )
                await session.commit()

            if is_req == 1:
                try:
                    await context.bot.decline_chat_join_request(chat_id=chat_id, user_id=target_uid)
                    await _record_stat(chat_id, "declined")
                except Exception:
                    pass
                cd_note = (
                    f" Please wait {cfg['cooldown_minutes']} minute(s) before requesting again."
                    if cfg["cooldown_minutes"] > 0
                    else ""
                )
                await q.answer("❌ Too many wrong attempts. Join request declined.", show_alert=True)
                try:
                    await q.edit_message_text(
                        f"❌ <b>Verification Failed</b>\n\nYour join request was declined due to too many wrong attempts.{cd_note}",
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
            else:
                await q.answer("❌ Verification failed. Please ask an admin to unmute you.", show_alert=True)
                try:
                    if q.message:
                        await q.message.delete()
                except Exception:
                    pass
            return

        async with SessionLocal() as session:
            await session.execute(
                text(
                    "UPDATE join_captcha_pending SET attempts_left=:a "
                    "WHERE chat_id=:c AND user_id=:u AND is_join_request=:r"
                ),
                {"a": attempts_left, "c": chat_id, "u": target_uid, "r": is_req},
            )
            await session.commit()
        await q.answer(f"❌ Wrong answer! {attempts_left} attempt(s) remaining.", show_alert=True)
        return

    # 2. OWNER / ADMIN SETTINGS ACTIONS
    if not await _is_authorized_manager(update, context, chat_id):
        await q.answer("🔒 Only the bot owner or group admins can manage Join Captcha.", show_alert=True)
        return

    if action == "open":
        await q.answer()
        txt, kb = await build_join_captcha_panel(chat_id)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except BadRequest as exc:
            if "Message is not modified" not in str(exc):
                raise
        return

    if action == "toggle" and len(parts) >= 4:
        field = parts[3]
        if field not in ("captcha_enabled", "join_req_captcha", "welcome_dm_enabled", "auto_approve_welcome_dm"):
            await q.answer("Invalid option.", show_alert=True)
            return
        cfg = await get_join_captcha_config(chat_id)
        new_val = not bool(cfg[field])
        await update_join_captcha_config(chat_id, **{field: new_val})
        await q.answer(f"✅ Updated: {'ON 🟢' if new_val else 'OFF 🔴'}")
        txt, kb = await build_join_captcha_panel(chat_id)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except BadRequest:
            pass
        return

    if action == "mode" and len(parts) >= 4:
        new_mode = parts[3]
        if new_mode not in ("click", "numbers", "math"):
            await q.answer("Invalid captcha mode.", show_alert=True)
            return
        await update_join_captcha_config(chat_id, captcha_mode=new_mode)
        await q.answer(f"✅ Captcha mode set to {new_mode.upper()}.")
        txt, kb = await build_join_captcha_panel(chat_id)
        try:
            await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        except BadRequest:
            pass
        return

    if action == "unmute_stuck":
        count = await _unmute_all_stuck(context.bot, chat_id)
        await q.answer(f"🔓 Unmuted {count} unverified member(s) stuck on captcha.", show_alert=True)
        return

    if action == "report":
        await q.answer()
        rep = await _get_report_text(chat_id)
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("⬅️ Back to Join Captcha", callback_data=f"jc:{chat_id}:open"),
        ]])
        await q.edit_message_text(rep, reply_markup=kb, parse_mode="HTML")
        return

    if action == "pick_jw" and len(parts) >= 3:
        pending_jw = context.user_data.pop("jc_pending_jw_payload", None)
        if not isinstance(pending_jw, dict):
            await q.answer("Expired. Please run /setjoinwelcome again.", show_alert=True)
            return
        await update_join_captcha_config(
            chat_id,
            join_welcome_html=pending_jw.get("html", ""),
            join_welcome_photo_id=pending_jw.get("photo_id", ""),
        )
        await q.answer("✅ Join welcome saved!")
        txt, kb = await build_join_captcha_panel(chat_id)
        await q.edit_message_text(txt, reply_markup=kb, parse_mode="HTML")
        return

    if action == "input" and len(parts) >= 4:
        field = parts[3]
        await q.answer()
        context.user_data["jc_pending_input"] = {
            "chat_id": chat_id,
            "field": field,
            "origin_chat_id": q.message.chat_id if q.message else None,
        }
        prompts = {
            "join_delay": (
                "⏳ <b>Set Join Approval Delay</b>\n\n"
                "Send delay in seconds (<code>0</code> for immediate approval, up to <code>3600</code>).\n"
                "Send <code>off</code> to reset to default (0s) or <code>/cancel</code> to abort."
            ),
            "join_confirm": (
                "📝 <b>Set Immediate Join Confirm Message</b>\n\n"
                "Send the message shown when a user solves the DM join captcha with no delay.\n"
                "You can use <code>{group}</code> and Telegram HTML styling.\n"
                "Send <code>off</code> or <code>reset</code> to restore default, or <code>/cancel</code> to abort."
            ),
            "join_confirm_delay": (
                "⏳ <b>Set Delayed Join Confirm Message</b>\n\n"
                "Send the message shown when a user solves the DM join captcha with a delay set.\n"
                "Use <code>{delay}</code> for seconds and <code>{group}</code> for group name.\n"
                "Send <code>off</code> or <code>reset</code> to restore default, or <code>/cancel</code> to abort."
            ),
            "join_welcome": (
                "📝 <b>Set DM Join-Welcome Message</b>\n\n"
                "Send your custom join-welcome text (or a photo with caption) — full Telegram formatting (bold, italic, underline, blockquotes) is preserved.\n"
                "Send <code>off</code> or <code>reset</code> to clear back to default, or <code>/cancel</code> to abort."
            ),
            "welcome_dm_text": (
                "💬 <b>Set Welcome DM Text</b>\n\n"
                "Send the Welcome DM text. Supports <code>{name}</code>, <code>{group}</code>, and Telegram HTML.\n"
                "Send <code>off</code> or <code>reset</code> to restore default, or <code>/cancel</code> to abort."
            ),
            "max_attempts": (
                "🔢 <b>Set Max DM-Captcha Attempts</b>\n\n"
                "Send how many wrong answers are allowed before auto-decline (<code>1</code>–<code>10</code>).\n"
                "Send <code>off</code> to reset to default (3), or <code>/cancel</code> to abort."
            ),
            "cooldown_minutes": (
                "⏳ <b>Set Re-Request Cooldown (Minutes)</b>\n\n"
                "Send cooldown in minutes after auto-decline (<code>0</code> disables cooldown, up to <code>1440</code>).\n"
                "Send <code>off</code> to disable, or <code>/cancel</code> to abort."
            ),
        }
        await q.message.reply_text(
            prompts.get(field, "Send the new value (or <code>/cancel</code> / <code>off</code>)."),
            parse_mode="HTML",
            reply_markup=ForceReply(selective=True),
        )
        return


# =========================================================================
# INPUT RECEIVER (DM & Group)
# =========================================================================
async def join_captcha_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pending = context.user_data.get("jc_pending_input")
    message = update.effective_message
    chat = update.effective_chat
    if not pending or not message or not chat:
        return

    chat_id = int(pending["chat_id"])
    field = pending["field"]
    origin_chat_id = pending.get("origin_chat_id")
    if origin_chat_id is not None and chat.id != int(origin_chat_id) and chat.id != chat_id:
        return
    if not await _is_authorized_manager(update, context, chat_id):
        context.user_data.pop("jc_pending_input", None)
        return

    raw_text = (message.text or message.caption or "").strip()
    if raw_text.lower() in ("/cancel", "cancel"):
        context.user_data.pop("jc_pending_input", None)
        await message.reply_text("🙂‍↔️ Join Captcha input cancelled.")
        raise ApplicationHandlerStop

    is_reset = raw_text.lower() in ("off", "reset", "default", "clear")

    try:
        if field == "join_delay":
            val = 0 if is_reset else int(raw_text)
            if not 0 <= val <= 3600:
                raise ValueError
            await update_join_captcha_config(chat_id, join_delay=val)
            msg = f"✅ Join approval delay set to <code>{val}s</code>."
        elif field == "join_confirm":
            val = "" if is_reset else (message.text_html or raw_text)
            await update_join_captcha_config(chat_id, join_confirm=val)
            msg = "✅ Immediate join confirmation reset to default." if not val else "✅ Immediate join confirmation message saved."
        elif field == "join_confirm_delay":
            val = "" if is_reset else (message.text_html or raw_text)
            await update_join_captcha_config(chat_id, join_confirm_delay=val)
            msg = "✅ Delayed join confirmation reset to default." if not val else "✅ Delayed join confirmation message saved."
        elif field == "join_welcome":
            if is_reset:
                await update_join_captcha_config(chat_id, join_welcome_html="", join_welcome_photo_id="")
                msg = "✅ DM join-welcome cleared back to default."
            else:
                photo_id = message.photo[-1].file_id if message.photo else ""
                html_val = (message.caption_html if message.photo else message.text_html) or raw_text
                await update_join_captcha_config(chat_id, join_welcome_html=html_val, join_welcome_photo_id=photo_id)
                msg = "✅ DM join-welcome message saved with full formatting."
        elif field == "welcome_dm_text":
            val = "" if is_reset else (message.text_html or raw_text)
            await update_join_captcha_config(chat_id, welcome_dm_text=val)
            msg = "✅ Welcome DM text reset to default." if not val else "✅ Welcome DM text saved."
        elif field == "max_attempts":
            val = 3 if is_reset else int(raw_text)
            if not 1 <= val <= 10:
                raise ValueError
            await update_join_captcha_config(chat_id, max_attempts=val)
            msg = f"✅ Max wrong attempts set to <code>{val}</code>."
        elif field == "cooldown_minutes":
            val = 0 if is_reset else int(raw_text)
            if not 0 <= val <= 1440:
                raise ValueError
            await update_join_captcha_config(chat_id, cooldown_minutes=val)
            msg = f"✅ Re-request cooldown set to <code>{val} minute(s)</code>."
        else:
            context.user_data.pop("jc_pending_input", None)
            return
    except (ValueError, TypeError):
        await message.reply_text("❌ Invalid value. Please send a valid value, <code>off</code> to reset, or <code>/cancel</code>.", parse_mode="HTML")
        raise ApplicationHandlerStop

    context.user_data.pop("jc_pending_input", None)
    await message.reply_text(msg, parse_mode="HTML")
    txt, kb = await build_join_captcha_panel(chat_id)
    await message.reply_text(txt, reply_markup=kb, parse_mode="HTML")
    raise ApplicationHandlerStop


# =========================================================================
# JOIN REQUEST HANDLER (DM Captcha + Auto-Approve + Welcome DM)
# =========================================================================
async def handle_chat_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    req = update.chat_join_request
    if not req or not req.from_user or req.from_user.is_bot:
        return
    chat = req.chat
    user = req.from_user
    cfg = await get_join_captcha_config(chat.id)

    if not cfg["join_req_captcha"] and not cfg["auto_approve_welcome_dm"]:
        return

    await ensure_join_captcha_tables()

    # Check re-request cooldown
    async with SessionLocal() as session:
        res = await session.execute(
            text("SELECT expires_at FROM join_captcha_cooldowns WHERE chat_id=:c AND user_id=:u"),
            {"c": chat.id, "u": user.id},
        )
        cd_exp = res.scalar_one_or_none()
    if cd_exp is not None and time.time() < float(cd_exp):
        rem_min = max(1, int((float(cd_exp) - time.time() + 59) // 60))
        try:
            await context.bot.decline_chat_join_request(chat_id=chat.id, user_id=user.id)
            await _record_stat(chat.id, "declined", f"Cooldown active for {user.id} ({rem_min}m left)")
        except Exception:
            pass
        try:
            await context.bot.send_message(
                chat_id=user.id,
                text=(
                    f"⏳ <b>Cooldown Active</b>\n\n"
                    f"Please wait <b>{rem_min} minute(s)</b> before requesting to join <b>{html_escape(chat.title or 'the group')}</b> again."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass
        return

    # Mode A: DM Join-Request Captcha
    if cfg["join_req_captcha"]:
        prompt_instr, expected, kb = _generate_challenge(cfg["captcha_mode"], chat.id, user.id, True)
        header = (
            cfg["join_welcome_html"].strip()
            if cfg["join_welcome_html"].strip()
            else f"🔒 <b>Join Verification — {html_escape(chat.title or 'Group')}</b>"
        )
        full_text = f"{header}\n\n{prompt_instr}"
        try:
            if cfg["join_welcome_photo_id"]:
                sent = await context.bot.send_photo(
                    chat_id=user.id,
                    photo=cfg["join_welcome_photo_id"],
                    caption=full_text[:1024],
                    parse_mode="HTML",
                    reply_markup=kb,
                )
            else:
                sent = await context.bot.send_message(
                    chat_id=user.id,
                    text=full_text[:4096],
                    parse_mode="HTML",
                    reply_markup=kb,
                )
            async with SessionLocal() as session:
                await session.execute(
                    text("""
                        INSERT INTO join_captcha_pending
                            (chat_id, user_id, prompt_message_id, expected_answer, attempts_left, is_join_request, created_at)
                        VALUES (:c, :u, :m, :ans, :att, 1, :ts)
                        ON CONFLICT(chat_id, user_id, is_join_request) DO UPDATE SET
                            prompt_message_id=excluded.prompt_message_id,
                            expected_answer=excluded.expected_answer,
                            attempts_left=excluded.attempts_left,
                            created_at=excluded.created_at
                    """),
                    {
                        "c": chat.id,
                        "u": user.id,
                        "m": sent.message_id,
                        "ans": expected,
                        "att": cfg["max_attempts"],
                        "ts": time.time(),
                    },
                )
                await session.commit()
        except Forbidden:
            await _record_stat(chat.id, "couldnt_dm", f"Could not send DM captcha to {user.id}")
        except Exception as exc:
            await _record_stat(chat.id, "errors", f"DM captcha send failed for {user.id}: {type(exc).__name__}")
        return

    # Mode B: Auto-Approve + Welcome DM
    if cfg["auto_approve_welcome_dm"]:
        try:
            await context.bot.approve_chat_join_request(chat_id=chat.id, user_id=user.id)
            await _record_stat(chat.id, "approved")
        except Exception as exc:
            await _record_stat(chat.id, "errors", f"Auto-approve failed for {user.id}: {type(exc).__name__}")
            return
        await _send_welcome_dm(context.bot, chat.id, chat.title or "the group", user, cfg)


# =========================================================================
# IN-GROUP NEW MEMBER JOIN CAPTCHA + WELCOME DM
# =========================================================================
async def _trigger_ingroup_join(context: ContextTypes.DEFAULT_TYPE, chat, user) -> None:
    if not chat or not user or user.is_bot or _elisha_is_owner(user.id):
        return
    cfg = await get_join_captcha_config(chat.id)
    if not cfg["captcha_enabled"] and not cfg["welcome_dm_enabled"]:
        return

    # Deduplicate when both ChatMemberHandler and NEW_CHAT_MEMBERS fire
    dedup = context.application.bot_data.setdefault("jc_join_dedup", {})
    dkey = (chat.id, user.id)
    now = time.monotonic()
    if now - dedup.get(dkey, 0.0) < 15.0:
        return
    dedup[dkey] = now

    if cfg["welcome_dm_enabled"] and not cfg["captcha_enabled"]:
        await _send_welcome_dm(context.bot, chat.id, chat.title or "the group", user, cfg)
        return

    if cfg["captcha_enabled"]:
        try:
            await context.bot.restrict_chat_member(
                chat_id=chat.id,
                user_id=user.id,
                permissions=ChatPermissions(can_send_messages=False),
            )
        except Exception:
            return

        prompt_instr, expected, kb = _generate_challenge(cfg["captcha_mode"], chat.id, user.id, False)
        name = html_escape(user.full_name or user.first_name or "Member")
        mention = f'<a href="tg://user?id={user.id}">{name}</a>'
        msg_text = (
            f"🔒 <b>Welcome, {mention}!</b>\n\n"
            f"{prompt_instr}\n"
            "<i>You are temporarily muted until you complete verification.</i>"
        )
        try:
            sent = await context.bot.send_message(
                chat_id=chat.id,
                text=msg_text,
                parse_mode="HTML",
                reply_markup=kb,
            )
            await ensure_join_captcha_tables()
            async with SessionLocal() as session:
                await session.execute(
                    text("""
                        INSERT INTO join_captcha_pending
                            (chat_id, user_id, prompt_message_id, expected_answer, attempts_left, is_join_request, created_at)
                        VALUES (:c, :u, :m, :ans, :att, 0, :ts)
                        ON CONFLICT(chat_id, user_id, is_join_request) DO UPDATE SET
                            prompt_message_id=excluded.prompt_message_id,
                            expected_answer=excluded.expected_answer,
                            attempts_left=excluded.attempts_left,
                            created_at=excluded.created_at
                    """),
                    {
                        "c": chat.id,
                        "u": user.id,
                        "m": sent.message_id,
                        "ans": expected,
                        "att": cfg["max_attempts"],
                        "ts": time.time(),
                    },
                )
                await session.commit()
        except Exception:
            pass

        if cfg["welcome_dm_enabled"]:
            await _send_welcome_dm(context.bot, chat.id, chat.title or "the group", user, cfg)


async def handle_new_members_captcha(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    for member in (msg.new_chat_members or []):
        await _trigger_ingroup_join(context, chat, member)


async def handle_chat_member_captcha(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cm = update.chat_member
    if not cm or not cm.chat or cm.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    old_s = getattr(cm.old_chat_member, "status", None)
    new_s = getattr(cm.new_chat_member, "status", None)
    if old_s in ("left", "kicked") and new_s == "member":
        await _trigger_ingroup_join(context, cm.chat, cm.new_chat_member.user)


# =========================================================================
# SLASH COMMANDS (All 9 commands)
# =========================================================================
async def unmuteunverified_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    count = await _unmute_all_stuck(context.bot, chat.id)
    await msg.reply_text(
        f"🔓 <b>Unmuted {count} unverified member(s)</b> who were stuck on join captcha.",
        parse_mode="HTML",
    )


async def setjoindelay_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    arg = " ".join(context.args or []).strip()
    if not arg:
        cfg = await get_join_captcha_config(chat.id)
        await msg.reply_text(
            f"⏳ Current join approval delay: <code>{cfg['join_delay']}s</code>.\n"
            "Usage: <code>/setjoindelay 30</code> or <code>/setjoindelay off</code>.",
            parse_mode="HTML",
        )
        return
    if arg.lower() in ("off", "reset", "0"):
        val = 0
    else:
        try:
            val = int(arg)
            if not 0 <= val <= 3600:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Send a number of seconds between 0 and 3600 (or <code>off</code>).", parse_mode="HTML")
            return
    await update_join_captcha_config(chat.id, join_delay=val)
    await msg.reply_text(f"✅ Join approval delay set to <code>{val}s</code>.", parse_mode="HTML")


async def setjoinconfirm_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    raw = (msg.text_html or msg.text or "").split(None, 1)
    arg = raw[1].strip() if len(raw) > 1 else ""
    if not arg:
        await msg.reply_text("Usage: <code>/setjoinconfirm Your message</code> or <code>/setjoinconfirm off</code>.", parse_mode="HTML")
        return
    val = "" if arg.lower() in ("off", "reset", "default") else arg
    await update_join_captcha_config(chat.id, join_confirm=val)
    await msg.reply_text("✅ Immediate join confirmation reset to default." if not val else "✅ Immediate join confirmation message updated.")


async def setjoinconfirmdelay_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    raw = (msg.text_html or msg.text or "").split(None, 1)
    arg = raw[1].strip() if len(raw) > 1 else ""
    if not arg:
        await msg.reply_text(
            "Usage: <code>/setjoinconfirmdelay Approved in {delay}s!</code> or <code>/setjoinconfirmdelay off</code>.",
            parse_mode="HTML",
        )
        return
    val = "" if arg.lower() in ("off", "reset", "default") else arg
    await update_join_captcha_config(chat.id, join_confirm_delay=val)
    await msg.reply_text("✅ Delayed join confirmation reset to default." if not val else "✅ Delayed join confirmation message updated.")


async def setjoinwelcome_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """DM-only picker: send join-welcome text (or reply to a photo) and pick target group."""
    chat = update.effective_chat
    msg = update.effective_message
    user = update.effective_user
    if not chat or not msg or not user or (not _elisha_is_owner(user.id)):
        return
    if chat.type != ChatType.PRIVATE:
        await msg.reply_text("📩 Please use <code>/setjoinwelcome</code> in my private DM.", parse_mode="HTML")
        return

    raw = (msg.text_html or msg.text or "").split(None, 1)
    text_html = raw[1].strip() if len(raw) > 1 else ""
    photo_id = ""
    if msg.reply_to_message and msg.reply_to_message.photo:
        photo_id = msg.reply_to_message.photo[-1].file_id
        if not text_html and msg.reply_to_message.caption_html:
            text_html = msg.reply_to_message.caption_html.strip()

    if text_html.lower() in ("off", "reset", "default"):
        text_html = ""
        photo_id = ""

    context.user_data["jc_pending_jw_payload"] = {"html": text_html, "photo_id": photo_id}

    async with SessionLocal() as session:
        res = await session.execute(select(Group).order_by(Group.title.asc()))
        groups = list(res.scalars().all())

    if not groups:
        await msg.reply_text("No groups found in database.")
        return

    kb = [[InlineKeyboardButton(f"📍 {g.title or g.id}", callback_data=f"jc:{g.id}:pick_jw")] for g in groups[:30]]
    action_desc = "clear join-welcome back to default" if (not text_html and not photo_id) else "save this custom join-welcome"
    await msg.reply_text(
        f"📝 <b>Select a group</b> to {action_desc}:",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode="HTML",
    )


async def setdmwelcome_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    raw = (msg.text_html or msg.text or "").split(None, 1)
    arg = raw[1].strip() if len(raw) > 1 else ""
    if not arg:
        await msg.reply_text(
            "Usage: <code>/setdmwelcome Welcome {name} to {group}!</code> or <code>/setdmwelcome reset</code>.",
            parse_mode="HTML",
        )
        return
    val = "" if arg.lower() in ("reset", "off", "default") else arg
    await update_join_captcha_config(chat.id, welcome_dm_text=val)
    await msg.reply_text("✅ Welcome DM text reset to default." if not val else "✅ Welcome DM text saved.")


async def dmwelcomereport_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    rep = await _get_report_text(chat.id)
    await msg.reply_text(rep, parse_mode="HTML")


async def setjoinattempts_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    arg = " ".join(context.args or []).strip()
    if not arg:
        cfg = await get_join_captcha_config(chat.id)
        await msg.reply_text(
            f"🔢 Current max wrong attempts: <code>{cfg['max_attempts']}</code>.\n"
            "Usage: <code>/setjoinattempts 3</code> or <code>/setjoinattempts off</code>.",
            parse_mode="HTML",
        )
        return
    val = 3 if arg.lower() in ("off", "reset", "default") else None
    if val is None:
        try:
            val = int(arg)
            if not 1 <= val <= 10:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Send a number between 1 and 10 (or <code>off</code>).", parse_mode="HTML")
            return
    await update_join_captcha_config(chat.id, max_attempts=val)
    await msg.reply_text(f"✅ Max wrong DM-captcha attempts set to <code>{val}</code>.", parse_mode="HTML")


async def setjoincooldown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if not chat or not msg or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return
    if not await _is_authorized_manager(update, context, chat.id):
        return
    arg = " ".join(context.args or []).strip()
    if not arg:
        cfg = await get_join_captcha_config(chat.id)
        await msg.reply_text(
            f"⏳ Current re-request cooldown: <code>{cfg['cooldown_minutes']} minute(s)</code>.\n"
            "Usage: <code>/setjoincooldown 10</code> or <code>/setjoincooldown 0</code>.",
            parse_mode="HTML",
        )
        return
    val = 0 if arg.lower() in ("off", "reset", "0") else None
    if val is None:
        try:
            val = int(arg)
            if not 0 <= val <= 1440:
                raise ValueError
        except ValueError:
            await msg.reply_text("❌ Send minutes between 0 and 1440 (or <code>off</code>).", parse_mode="HTML")
            return
    await update_join_captcha_config(chat.id, cooldown_minutes=val)
    await msg.reply_text(f"✅ Re-request cooldown set to <code>{val} minute(s)</code>.", parse_mode="HTML")


def register_join_captcha_handlers(application) -> None:
    application.add_handler(CallbackQueryHandler(join_captcha_callback, pattern=r"^jc:-?\d+:"), group=-7)
    application.add_handler(ChatJoinRequestHandler(handle_chat_join_request), group=-17)
    application.add_handler(ChatMemberHandler(handle_chat_member_captcha, ChatMemberHandler.CHAT_MEMBER), group=-16)
    application.add_handler(
        MessageHandler(filters.ChatType.GROUPS & filters.StatusUpdate.NEW_CHAT_MEMBERS, handle_new_members_captcha),
        group=-16,
    )
    application.add_handler(
        MessageHandler(
            (filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & (filters.TEXT | filters.PHOTO),
            join_captcha_input_handler,
        ),
        group=-7,
    )
    for cmd, fn in (
        ("unmuteunverified", unmuteunverified_command),
        ("setjoindelay", setjoindelay_command),
        ("setjoinconfirm", setjoinconfirm_command),
        ("setjoinconfirmdelay", setjoinconfirmdelay_command),
        ("setjoinwelcome", setjoinwelcome_command),
        ("setdmwelcome", setdmwelcome_command),
        ("dmwelcomereport", dmwelcomereport_command),
        ("setjoinattempts", setjoinattempts_command),
        ("setjoincooldown", setjoincooldown_command),
    ):
        application.add_handler(CommandHandler(cmd, fn), group=-15)


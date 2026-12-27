"""
ELISHA BOT — Command + Auto-Mention + Protected DM Whisper System
Works smoothly in Groups & DMs WITHOUT inline mode.

Commands:
- /wh <target> <message>       -> Anonymous secret with automatic mention + DM button
- /burn <target> <message>     -> Burn-after-read (wipes DB + 20s DM auto-delete)
- /twh <target> <message>      -> 10-minute timed secret (auto-expires if unread)
- /pin <target> <1234> <msg>   -> PIN-locked secret with DM keypad
- Or REPLY to any message:
    /wh <message> | /burn <message> | /twh <message> | /pin 1234 <message>
- /wh_help, /wh_cancel, /wh_unblock

Zero-Conflict Safety:
- Only intercepts `/start wh_<id>` in private chat (group=-260)
- Callback namespace strictly `^wdg:` (group=-258)
- DM state handler only stops propagation when whisper reply/edit is active (group=-255)
- Passive user indexer never stops propagation (group=-252)
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
import secrets
import time
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services import whisper_store as store
from app.services import whisper_channel_auth as wch
from app.config.owners import is_owner_user as _is_bot_owner

logger = logging.getLogger("elisha.whisper_dm_group")

# Tunable settings
BURN_DM_SECONDS = 20
TIMED_SECONDS = 600          # 10 minutes
EDIT_COOLDOWN_SEC = 2.0
MAX_TARGETS = 5
MAX_MSG_CHARS = 3500
AUTO_DELETE_CMD_MSG = True   # v103.0: True Anonymous in groups (auto-deletes sender's command msg)

# User state keys
REPLY_STATE = "wdg_reply_state"
EDIT_STATE = "wdg_edit_state"
PIN_BUF = "wdg_pin_buf"

# Handler groups (isolated from existing ELISHA groups)
GRP_START_WH = -260
GRP_CB = -258
GRP_DM_STATE = -255
GRP_INDEXER = -252
GRP_CMDS = 58

_LAST_EDIT: Dict[str, float] = {}
_SEEN_TS: Dict[int, float] = {}

_PIN_RE = re.compile(r"^#?(\d{4,6})$")


# ---------------------------------------------------------------------------
# Mention & Target Resolution
# ---------------------------------------------------------------------------
def _clean_label(raw: str) -> str:
    return unicodedata.normalize("NFKC", raw).strip() or "Secret User"


def _format_mentions(targets: List[Dict[str, Any]]) -> str:
    rendered: List[str] = []
    for t in targets:
        ttype = str(t.get("type") or "")
        if ttype == "channel" or (ttype == "id" and wch.is_channel_id(t.get("val"))):
            cid = int(t["val"]) if wch.ANY_ID_RE.match(str(t.get("val", ""))) else 0
            uname = str(t.get("username") or (t["val"] if not cid else "")).lstrip("@")
            lbl = _clean_label(str(t.get("label") or (f"@{uname}" if uname else f"Channel {cid}")))
            rendered.append(wch.format_channel_or_user_mention(cid, lbl, uname, is_channel=True))
        elif ttype == "id":
            name = html.escape(_clean_label(str(t.get("label") or "User")))
            rendered.append(f'<a href="tg://user?id={t["val"]}">{name}</a>')
        else:
            rendered.append(f"@{html.escape(str(t['val']).lstrip('@'))}")
    return ", ".join(rendered)


def _is_target(user, targets: List[Dict[str, Any]]) -> bool:
    uname = user.username.lower() if user.username else None
    for t in targets:
        if t.get("type") == "id" and not wch.is_channel_id(t.get("val")) and user.id == int(t["val"]):
            return True
        if t.get("type") == "username" and uname and uname == str(t["val"]).lstrip("@").lower():
            return True
    return False


async def _is_target_async(
    bot: Any,
    user: Any,
    targets: List[Dict[str, Any]],
    *,
    current_chat_id: int = 0,
) -> Tuple[bool, bool, str]:
    """Async target check supporting BOTH Users AND Channels (`-100...` & `@channel`).
    Returns `(is_target, has_channel_target, unverified_channel_ref)`.
    """
    if _is_target(user, targets):
        return True, False, ""

    has_ch = False
    unver_ref = ""
    for t in targets:
        ttype = str(t.get("type") or "")
        val = t.get("val")
        cid = int(val) if (ttype in ("channel", "id") and wch.is_channel_id(val)) else 0
        uname = str(t.get("username") or (val if ttype == "username" else "")).lstrip("@").lower()
        if cid < 0 or ttype == "channel" or uname:
            auth_ok, confirmed_ch, ref = await wch.verify_user_owns_channel(
                bot,
                int(user.id),
                channel_id=cid,
                channel_username=uname,
                current_chat_id=current_chat_id,
            )
            if confirmed_ch:
                has_ch = True
                if ref and not unver_ref:
                    unver_ref = ref
            if auth_ok:
                return True, True, ref
    return False, has_ch, unver_ref


def _parse_single_target(token: str) -> Optional[Dict[str, Any]]:
    tok = wch.normalize_target_token(token.strip())
    if not tok:
        return None

    # Channel ID (`-100...`)
    if wch.CHANNEL_ID_RE.match(tok):
        cid = int(tok)
        ch = store.find_channel_by_id(cid)
        lbl = ch["title"] if ch and ch.get("title") else f"Channel {cid}"
        un = (ch.get("username") or "") if ch else ""
        return {"type": "channel", "val": cid, "username": un, "label": lbl}

    if tok.startswith("@") and len(tok) > 1:
        uname = tok[1:].lower()
        if not re.match(r"^[a-z0-9_]{3,32}$", uname):
            return None
        ch = store.find_channel_by_username(uname)
        if ch:
            return {
                "type": "channel",
                "val": int(ch["channel_id"]),
                "username": uname,
                "label": ch.get("title") or f"@{uname}",
            }
        cached = store.find_by_username(uname)
        if cached:
            return {
                "type": "id",
                "val": cached["user_id"],
                "label": f"{cached['full_name']} (@{uname})",
            }
        return {"type": "username", "val": uname, "label": f"@{uname}"}

    if tok.isdigit() and len(tok) >= 5:
        uid = int(tok)
        cached = store.find_by_id(uid)
        lbl = cached["full_name"] if cached else f"User {uid}"
        return {"type": "id", "val": uid, "label": lbl}

    matches = store.search_by_name(tok, limit=1)
    if matches:
        m = matches[0]
        lbl = m["full_name"] + (f" (@{m['username']})" if m.get("username") else "")
        return {"type": "id", "val": m["user_id"], "label": lbl}

    return None


async def _enrich_channel_targets(bot: Any, targets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Live-resolve channel titles/IDs via `bot.get_chat` so Channel ID & `@channel` cards look crisp."""
    out: List[Dict[str, Any]] = []
    for t in targets:
        ttype = str(t.get("type") or "")
        if ttype == "channel":
            live = await wch.resolve_chat_live(bot, t["val"])
            if live:
                t = dict(t)
                if int(live.get("id") or 0) < 0:
                    t["val"] = int(live["id"])
                if live.get("username"):
                    t["username"] = str(live["username"]).lstrip("@")
                if live.get("title"):
                    t["label"] = str(live["title"])
        elif ttype == "username":
            live = await wch.resolve_chat_live(bot, "@" + str(t["val"]).lstrip("@"))
            if live and live.get("is_channel"):
                t = {
                    "type": "channel",
                    "val": int(live["id"]),
                    "username": str(live.get("username") or t["val"]).lstrip("@"),
                    "label": str(live.get("title") or f"@{t['val']}"),
                }
        out.append(t)
    return out


def _resolve_targets_and_body(
    msg: Message,
    args: List[str],
    *,
    expect_pin: bool = False,
) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str], Optional[str], Optional[str]]:
    """
    Returns: (targets, pin_code, secret_body, error_hint)
    Supports:
    1) Reply to user's message: `/wh <msg>` or `/pin 1234 <msg>` (or `/pin @user 1234 <msg>`)
    2) Explicit target: `/wh @user <msg>` or `/wh @u1,@u2 <msg>` or `/wh 12345 <msg>` or `/wh Name <msg>`
    """
    if not args:
        return None, None, None, "⚠️ Message likhein! Example: <code>/wh @username Aapka secret</code>"

    pin_code: Optional[str] = None
    work_args = list(args)

    # Check if replying to a Send-as-Channel message OR a normal user (ignoring forum topic root)
    rep_msg = msg.reply_to_message
    if rep_msg and getattr(rep_msg, "forum_topic_created", None) is not None:
        rep_msg = None
    replied_channel = None
    replied_user = None
    if rep_msg is not None:
        sc = getattr(rep_msg, "sender_chat", None)
        if sc is not None and int(getattr(sc, "id", 0) or 0) < 0:
            replied_channel = sc
        elif rep_msg.from_user and not rep_msg.from_user.is_bot:
            replied_user = rep_msg.from_user

    # If PIN mode, check if first arg is PIN or target
    if expect_pin:
        m0 = _PIN_RE.match(work_args[0])
        if m0:
            pin_code = m0.group(1)
            work_args.pop(0)
        elif (replied_user or replied_channel) and len(work_args) >= 2:
            m1 = _PIN_RE.match(work_args[1])
            if m1:
                pin_code = m1.group(1)
        if not work_args:
            return None, None, None, "⚠️ PIN ke baad secret message bhi likhein! Example: <code>/pin @user 4242 Secret</code>"

    targets: List[Dict[str, Any]] = []
    body: str = ""

    if replied_channel:
        cid = int(replied_channel.id)
        cun = str(getattr(replied_channel, "username", "") or "").lstrip("@")
        ctitle = _clean_label(str(getattr(replied_channel, "title", "") or (f"@{cun}" if cun else f"Channel {cid}")))
        store.upsert_channel(cid, cun or None, ctitle, str(getattr(replied_channel, "type", "channel")))
        targets = [{"type": "channel", "val": cid, "username": cun, "label": ctitle}]
        body = " ".join(work_args).strip()
    elif replied_user:
        # User replied to target's message -> entire remaining text is the secret
        # (unless they explicitly started with @u1,@u2 to add extra targets)
        first_tok = work_args[0]
        if "," in first_tok and len(work_args) >= 2:
            extra = []
            for item in first_tok.split(",")[:MAX_TARGETS]:
                t = _parse_single_target(item)
                if t:
                    extra.append(t)
            if extra:
                targets = extra
                body = " ".join(work_args[1:]).strip()
        if not targets:
            fname = _clean_label(replied_user.first_name or "")
            lname = _clean_label(replied_user.last_name or "")
            full = f"{fname} {lname}".strip() or f"User {replied_user.id}"
            if replied_user.username:
                full = f"{full} (@{replied_user.username})"
            targets = [{"type": "id", "val": replied_user.id, "label": full}]
            body = " ".join(work_args).strip()
    else:
        # Not replying -> first token is target (@user, @u1,@u2, UserID, or Name)
        if len(work_args) < 2:
            return (
                None,
                None,
                None,
                "⚠️ Target aur message dono likhein!\n"
                "• Reply karke: <code>/wh Aapka secret message</code>\n"
                "• Ya mention se: <code>/wh @username Aapka secret message</code>",
            )

        target_tok = work_args[0]
        rest_args = work_args[1:]

        if expect_pin and not pin_code and rest_args:
            mp = _PIN_RE.match(rest_args[0])
            if mp:
                pin_code = mp.group(1)
                rest_args = rest_args[1:]

        body = " ".join(rest_args).strip()

        raw_list = [x.strip() for x in target_tok.split(",") if x.strip()][:MAX_TARGETS]
        seen = set()
        for item in raw_list:
            parsed = _parse_single_target(item)
            if not parsed:
                return (
                    None,
                    None,
                    None,
                    f"❌ Target <code>{html.escape(item)}</code> resolve nahi ho paya.\n"
                    "User ka message reply karein, ya <code>@username</code> / User ID use karein.",
                )
            k = (parsed["type"], str(parsed["val"]).lower())
            if k not in seen:
                seen.add(k)
                targets.append(parsed)

    if expect_pin and not pin_code:
        return None, None, None, "🔐 4–6 digit PIN zaroori hai! Example: <code>/pin @username 4242 Secret msg</code>"

    if not body:
        return None, None, None, "⚠️ Secret message khali nahi ho sakta."

    return targets, pin_code, body[:MAX_MSG_CHARS], None


# ---------------------------------------------------------------------------
# Group Card Renderer & Sync
# ---------------------------------------------------------------------------
def _render_card(w: Dict[str, Any], bot_username: str) -> Tuple[str, Optional[InlineKeyboardMarkup]]:
    mentions = _format_mentions(w["targets"])
    status = w["status"]
    mode = w["mode"]
    peeks = int(w.get("peek_count", 0))
    peek_line = f"\n🛡️ <i>Unauthorized peeks blocked: {peeks}</i>" if peeks > 0 else ""

    if status == "burned":
        return (
            f"🔥 <b>Secret Message Burned</b>\n"
            f"👤 To: {mentions}\n"
            f"💨 <i>Opened &amp; permanently wiped.</i>{peek_line}",
            None,
        )

    if status == "revoked":
        return (
            f"🚫 <b>Secret Message Revoked</b>\n"
            f"👤 To: {mentions}\n"
            f"🗑️ <i>Unsent by sender.</i>",
            None,
        )

    if status == "expired":
        return (
            f"⏳ <b>Secret Message Expired</b>\n"
            f"👤 To: {mentions}\n"
            f"🔒 <i>Time limit ended before opening.</i>{peek_line}",
            None,
        )

    title_map = {
        "normal": "🕵️ <b>Anonymous Secret Message</b>",
        "anon": "🎭 <b>True Anonymous Secret Message</b>",
        "burn": "🔥 <b>Burn-After-Reading Secret</b>",
        "anon_burn": "🎭🔥 <b>True Anonymous Burn Secret</b>",
        "timed": "⏳ <b>Timed Secret Message (10m)</b>",
        "pin": "🔐 <b>PIN-Locked Anonymous Secret</b>",
    }
    header = title_map.get(mode, title_map["normal"])

    seen_by = w.get("seen_by") or []
    if seen_by:
        total = len(w["targets"])
        cnt_txt = f" ({len(seen_by)}/{total})" if total > 1 else ""
        state_line = f"👀 Status: <b>Seen{cnt_txt}</b> • {html.escape(w.get('seen_at') or 'now')}"
        btn_label = "📩 Open Again in DM"
    else:
        state_line = "🔐 Status: <i>Locked — Only mentioned user can open</i>"
        if mode in ("burn", "anon_burn"):
            btn_label = "🔥 Open in DM (1-Time Burn)"
        elif mode == "pin":
            btn_label = "🔐 Open in DM (PIN Required)"
        else:
            btn_label = "📩 Open Secret in DM"

    card_text = f"{header}\n👤 To: {mentions}\n{state_line}{peek_line}"

    # Direct deep-link button (no popup, opens bot DM straightaway)
    url = f"https://t.me/{bot_username}?start=wh_{w['wid']}"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(btn_label, url=url)],
        [InlineKeyboardButton("🛡️ Peek Check", callback_data=f"wdg:peek:{w['wid']}")],
    ])
    return card_text, kb


async def _sync_group_card(
    context: ContextTypes.DEFAULT_TYPE,
    w: Dict[str, Any],
    *,
    force: bool = False,
) -> None:
    chat_id = w.get("chat_id")
    msg_id = w.get("card_message_id")
    if not chat_id or not msg_id:
        return

    now = time.time()
    if not force:
        last = _LAST_EDIT.get(w["wid"], 0.0)
        if now - last < EDIT_COOLDOWN_SEC:
            return
    _LAST_EDIT[w["wid"]] = now

    bot_uname = context.bot.username or "bot"
    text, kb = _render_card(w, bot_uname)
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=msg_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except TelegramError:
        pass


# ---------------------------------------------------------------------------
# Command Creation Flow (/wh, /burn, /twh, /pin)
# ---------------------------------------------------------------------------
async def _create_whisper_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    mode: str,
    expect_pin: bool = False,
) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or user.is_bot:
        return

    await asyncio.to_thread(
        store.upsert_user, user.id, user.username, user.first_name, user.last_name
    )

    targets, pin_code, body, err = await asyncio.to_thread(
        _resolve_targets_and_body, msg, context.args or [], expect_pin=expect_pin
    )

    if err or not targets or not body:
        await msg.reply_text(err or "⚠️ Invalid format.", parse_mode=ParseMode.HTML)
        return

    targets = await _enrich_channel_targets(context.bot, targets)
    wid = secrets.token_urlsafe(7)
    now = time.time()
    secret_obj: Dict[str, Any] = {
        "wid": wid,
        "sender_id": user.id,
        "chat_id": msg.chat_id,
        "card_message_id": None,
        "targets": targets,
        "text": body,
        "mode": mode,
        "pin_hash": store.hash_pin(wid, pin_code) if pin_code else None,
        "created_at": now,
        "expires_at": (now + TIMED_SECONDS) if mode == "timed" else None,
        "seen_by": [],
        "seen_at": None,
        "peek_count": 0,
        "status": "active",
    }

    bot_uname = context.bot.username or "bot"
    card_text, kb = _render_card(secret_obj, bot_uname)

    # Reply to target's message if the command was sent as a reply
    reply_to_id = msg.reply_to_message.message_id if msg.reply_to_message else None
    sent_card = await msg.reply_text(
        card_text,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        reply_to_message_id=reply_to_id,
        disable_web_page_preview=True,
    )

    secret_obj["card_message_id"] = sent_card.message_id
    await asyncio.to_thread(store.save_secret, secret_obj)

    if AUTO_DELETE_CMD_MSG and msg.chat.type != "private":
        try:
            await msg.delete()
        except TelegramError:
            pass

    if mode == "timed" and context.job_queue:
        context.job_queue.run_once(
            _expire_secret_job, when=TIMED_SECONDS, data=wid, name=f"wdg_exp_{wid}"
        )


async def cmd_wh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _create_whisper_command(update, context, mode="normal", expect_pin=False)


async def cmd_burn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _create_whisper_command(update, context, mode="burn", expect_pin=False)


async def cmd_twh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _create_whisper_command(update, context, mode="timed", expect_pin=False)


async def cmd_pin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _create_whisper_command(update, context, mode="pin", expect_pin=True)


# ---------------------------------------------------------------------------
# Timed Secret Expiry & Recovery
# ---------------------------------------------------------------------------
async def _expire_secret_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    wid = str(context.job.data)
    w = await asyncio.to_thread(store.get_secret, wid)
    if not w or w["status"] != "active" or w["seen_by"]:
        return
    w["status"] = "expired"
    await asyncio.to_thread(store.update_secret, wid, status="expired")
    await _sync_group_card(context, w, force=True)


async def _recover_timed_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    active_timed = await asyncio.to_thread(store.list_active_timed_secrets)
    now = time.time()
    for w in active_timed:
        if w["seen_by"]:
            continue
        rem = float(w["expires_at"] or 0) - now
        if rem <= 0:
            w["status"] = "expired"
            await asyncio.to_thread(store.update_secret, w["wid"], status="expired")
            await _sync_group_card(context, w, force=True)
        elif context.job_queue:
            context.job_queue.run_once(
                _expire_secret_job, when=rem, data=w["wid"], name=f"wdg_exp_{w['wid']}"
            )


# ---------------------------------------------------------------------------
# DM Delivery + Auto-Delete + PIN Keypad + Sender Control
# ---------------------------------------------------------------------------
async def _delete_dm_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id, msg_id = context.job.data
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
    except TelegramError:
        pass


def _pin_keypad(wid: str, buf: str) -> InlineKeyboardMarkup:
    dots = "●" * len(buf) + "○" * max(0, 4 - len(buf))
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"PIN: {dots}", callback_data=f"wdg:noop:{wid}")],
        [
            InlineKeyboardButton("1", callback_data=f"wdg:pin:{wid}:1"),
            InlineKeyboardButton("2", callback_data=f"wdg:pin:{wid}:2"),
            InlineKeyboardButton("3", callback_data=f"wdg:pin:{wid}:3"),
        ],
        [
            InlineKeyboardButton("4", callback_data=f"wdg:pin:{wid}:4"),
            InlineKeyboardButton("5", callback_data=f"wdg:pin:{wid}:5"),
            InlineKeyboardButton("6", callback_data=f"wdg:pin:{wid}:6"),
        ],
        [
            InlineKeyboardButton("7", callback_data=f"wdg:pin:{wid}:7"),
            InlineKeyboardButton("8", callback_data=f"wdg:pin:{wid}:8"),
            InlineKeyboardButton("9", callback_data=f"wdg:pin:{wid}:9"),
        ],
        [
            InlineKeyboardButton("⌫ Clear", callback_data=f"wdg:pin:{wid}:C"),
            InlineKeyboardButton("0", callback_data=f"wdg:pin:{wid}:0"),
            InlineKeyboardButton("✅ Unlock", callback_data=f"wdg:pin:{wid}:OK"),
        ],
    ])


async def _deliver_secret_dm(
    chat_id: int,
    user,
    w: Dict[str, Any],
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    wid = w["wid"]
    safe_body = html.escape(w["text"])

    if w["mode"] in ("burn", "anon_burn"):
        head = (
            f"🔥 <b>Burn-After-Reading Secret</b>\n"
            f"<i>Ye message {BURN_DM_SECONDS}s mein yahan se bhi auto-delete ho jayega.</i>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🚫 Block Sender", callback_data=f"wdg:block:{wid}")]
        ])
    else:
        head_map = {
            "normal": "🕵️ <b>Anonymous Secret Message</b>",
            "anon": "🎭 <b>True Anonymous Secret Message</b>",
            "timed": "⏳ <b>Timed Anonymous Secret</b>",
            "pin": "🔓 <b>PIN-Unlocked Anonymous Secret</b>",
        }
        head = head_map.get(w["mode"], head_map["normal"])
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("↩️ Reply Anonymously", callback_data=f"wdg:reply:{wid}"),
                InlineKeyboardButton("🚫 Block Sender", callback_data=f"wdg:block:{wid}"),
            ]
        ])

    dm_msg = await context.bot.send_message(
        chat_id=chat_id,
        text=f"{head}\n\n<blockquote>{safe_body}</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
        protect_content=True,
    )

    if user.id not in w["seen_by"]:
        w["seen_by"].append(user.id)
    w["seen_at"] = datetime.now().strftime("%I:%M %p")

    if w["mode"] in ("burn", "anon_burn"):
        w["status"] = "burned"
        await asyncio.to_thread(store.burn_secret_payload, wid, w["seen_by"], w["seen_at"])
        if context.job_queue:
            context.job_queue.run_once(
                _delete_dm_job,
                when=BURN_DM_SECONDS,
                data=(dm_msg.chat_id, dm_msg.message_id),
                name=f"wdg_del_{dm_msg.chat_id}_{dm_msg.message_id}",
            )
    else:
        await asyncio.to_thread(
            store.update_secret, wid, seen_by=w["seen_by"], seen_at=w["seen_at"]
        )

    await _sync_group_card(context, w, force=True)


async def _start_wh_deeplink(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Only handles `/start wh_<wid>` in DM; leaves normal `/start` completely alone."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not context.matches:
        return

    wid = context.matches[0].group(1)
    await asyncio.to_thread(
        store.upsert_user, user.id, user.username, user.first_name, user.last_name
    )

    w = await asyncio.to_thread(store.get_secret, wid)
    if not w:
        await msg.reply_text("💨 Ye secret message exist nahi karta ya delete ho chuka hai.")
        raise ApplicationHandlerStop

    is_target, has_ch, ch_ref = await _is_target_async(
        context.bot, user, w["targets"], current_chat_id=int(w.get("chat_id") or 0)
    )
    is_sender = (user.id == w["sender_id"])
    is_bot_own = _is_bot_owner(user.id)

    if not (is_target or is_sender or is_bot_own):
        w["peek_count"] = await asyncio.to_thread(store.increment_peek, wid)
        await _sync_group_card(context, w, force=False)
        if has_ch:
            hint_ref = html.escape(ch_ref or "-100...")
            await msg.reply_text(
                f"📢 <b>Channel Whisper Locked</b>\n\n"
                f"Ye whisper channel <code>{hint_ref}</code> ke owner/admins ke liye hai.\n"
                f"Agar ye aapka channel hai toh 1 step me verify karein:\n"
                f"• <code>/linkchannel {hint_ref}</code>\n"
                f"<i>(Ya @{(context.bot.username or 'Elisha_m_bot')} ko us channel me admin banakar dobara Open dabao!)</i>",
                parse_mode=ParseMode.HTML,
            )
        else:
            await msg.reply_text("🚫 Access Denied: Ye secret message sirf mentioned user ke liye hai.")
        raise ApplicationHandlerStop

    if is_target and await asyncio.to_thread(store.is_blocked, user.id, w["sender_id"]):
        await msg.reply_text("🚫 Ye message ek blocked anonymous sender ki taraf se hai (/wh_unblock).")
        raise ApplicationHandlerStop

    # Sender control panel
    if is_sender and not is_target:
        rows = []
        if w["status"] == "active":
            act_row = [InlineKeyboardButton("🗑️ Revoke (Unsend)", callback_data=f"wdg:revoke:{wid}")]
            if not w["seen_by"]:
                act_row.append(InlineKeyboardButton("✏️ Edit Text", callback_data=f"wdg:edit:{wid}"))
            rows.append(act_row)
        kb = InlineKeyboardMarkup(rows) if rows else None
        body_prev = (
            f"<blockquote>{html.escape(w['text'])}</blockquote>"
            if w["text"]
            else "<i>(Secret wiped/burned)</i>"
        )
        await msg.reply_text(
            f"📤 <b>Sender Control Panel</b>\n"
            f"• Status: <b>{w['status'].upper()}</b> ({w['mode']})\n"
            f"• Seen: <b>{len(w['seen_by'])}/{len(w['targets'])}</b>\n"
            f"• 🛡️ Peeks blocked: <b>{w['peek_count']}</b>\n\n"
            f"{body_prev}",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        raise ApplicationHandlerStop

    # Expiry check
    if (
        w["status"] == "active"
        and w["expires_at"]
        and time.time() > float(w["expires_at"])
        and not w["seen_by"]
    ):
        w["status"] = "expired"
        await asyncio.to_thread(store.update_secret, wid, status="expired")
        await _sync_group_card(context, w, force=True)

    if w["status"] != "active":
        await msg.reply_text(f"⏳ Ye secret ab <b>{w['status']}</b> hai.", parse_mode=ParseMode.HTML)
        raise ApplicationHandlerStop

    if w["mode"] == "pin" and w.get("pin_hash"):
        bufs = context.user_data.setdefault(PIN_BUF, {})
        bufs[wid] = ""
        await msg.reply_text(
            "🔐 <b>PIN-Locked Anonymous Secret</b>\nKeypad se PIN enter karke ✅ Unlock dabayein:",
            parse_mode=ParseMode.HTML,
            reply_markup=_pin_keypad(wid, ""),
        )
        raise ApplicationHandlerStop

    await _deliver_secret_dm(msg.chat_id, user, w, context)
    raise ApplicationHandlerStop


# ---------------------------------------------------------------------------
# Callback Handler (^wdg:)
# ---------------------------------------------------------------------------
async def _wdg_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.data:
        return
    user = query.from_user
    parts = query.data.split(":")
    if len(parts) < 3 or parts[0] != "wdg":
        return

    action = parts[1]
    wid = parts[2]

    if action == "noop":
        await query.answer()
        raise ApplicationHandlerStop

    if action == "chver":
        ch_ch = await asyncio.to_thread(store.get_channel_verify_challenge, user.id)
        if not ch_ch:
            await query.answer("Koi active channel verification nahi hai. /linkchannel use karo.", show_alert=True)
            raise ApplicationHandlerStop
        ref = ch_ch["channel_ref"]
        code = ch_ch["code"]
        wch.invalidate_channel_auth_cache()
        live = await wch.resolve_chat_live(context.bot, ref)
        cid = int((live or {}).get("id") or ch_ch.get("channel_id") or 0)
        cun = str((live or {}).get("username") or ch_ch.get("channel_username") or "").lstrip("@")
        ctitle = str((live or {}).get("title") or ch_ch.get("channel_title") or ref)
        cdesc = str((live or {}).get("description") or "")

        verified = False
        via = "bio_code"
        if cid < 0:
            try:
                m = await context.bot.get_chat_member(cid, user.id)
                if str(getattr(m, "status", "")).lower() in ("creator", "administrator"):
                    verified = True
                    via = "telegram_api"
            except Exception:
                pass
        if not verified and code and code in cdesc:
            verified = True
            via = "bio_code"

        if verified and cid < 0:
            await asyncio.to_thread(
                store.link_channel_owner,
                cid,
                user.id,
                channel_username=cun,
                channel_title=ctitle,
                role="creator",
                verified_via=via,
            )
            await asyncio.to_thread(store.clear_channel_verify_challenge, user.id)
            wch.invalidate_channel_auth_cache(cid, user.id)
            await query.answer("✅ Channel verified!", show_alert=True)
            await query.edit_message_text(
                f"✅ <b>Channel Verified &amp; Linked!</b>\n\n"
                f"• <b>Channel:</b> {html.escape(ctitle)}\n"
                f"• <b>ID:</b> <code>{cid}</code>" + (f" (@{html.escape(cun)})" if cun else "") + "\n"
                f"• Ab aap apne channel ke saare whispers (normal, burn &amp; anonymous) seedha open kar sakte ho!\n"
                f"<i>(Agar bio me code dala tha toh ab hata sakte ho.)</i>",
                parse_mode=ParseMode.HTML,
            )
        else:
            await query.answer(
                f"❌ Code '{code}' abhi channel bio/description me nahi mila! Bio save karke 2 sec baad dobara tap karo.",
                show_alert=True,
            )
        raise ApplicationHandlerStop

    if action == "chunl":
        try:
            cid = int(wid)
        except ValueError:
            await query.answer("Invalid ID", show_alert=True)
            raise ApplicationHandlerStop
        n = await asyncio.to_thread(store.unlink_channel_owner, cid, user.id)
        wch.invalidate_channel_auth_cache(cid, user.id)
        await query.answer("✅ Unlinked!" if n else "Not found", show_alert=False)
        chans = await asyncio.to_thread(store.list_user_linked_channels, user.id)
        if not chans:
            await query.edit_message_text("📢 Ab koi channel linked nahi hai. Link karne ke liye <code>/linkchannel -100...</code> bhejo.", parse_mode=ParseMode.HTML)
        else:
            txt, kb = _render_my_channels(chans)
            await query.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        raise ApplicationHandlerStop

    if action == "peek":
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w:
            await query.answer("Expired", show_alert=False)
            raise ApplicationHandlerStop
        ok_t, has_ch, ch_ref = await _is_target_async(
            context.bot, user, w["targets"], current_chat_id=int(w.get("chat_id") or 0)
        )
        if not (ok_t or user.id == w["sender_id"] or _is_bot_owner(user.id)):
            w["peek_count"] = await asyncio.to_thread(store.increment_peek, wid)
            if has_ch:
                await query.answer(
                    f"📢 Channel whisper! Owner ho? DM me /linkchannel {ch_ref} bhejo.",
                    show_alert=True,
                )
            else:
                await query.answer("🔒 Sirf mentioned user hi open kar sakta hai.", show_alert=False)
            await _sync_group_card(context, w, force=False)
        else:
            url = f"https://t.me/{context.bot.username}?start=wh_{wid}"
            await query.answer(url=url)
        raise ApplicationHandlerStop

    if action == "pin" and len(parts) >= 4:
        key = parts[3]
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w or w["status"] != "active":
            await query.answer("Unavailable", show_alert=False)
            raise ApplicationHandlerStop

        bufs = context.user_data.setdefault(PIN_BUF, {})
        cur = bufs.get(wid, "")

        if key == "C":
            cur = ""
            bufs[wid] = ""
            await query.answer("Cleared")
            try:
                await query.edit_message_reply_markup(reply_markup=_pin_keypad(wid, ""))
            except TelegramError:
                pass
            raise ApplicationHandlerStop

        if key == "OK":
            if store.verify_pin(wid, cur, w.get("pin_hash")):
                bufs.pop(wid, None)
                await query.answer("Unlocked!")
                try:
                    await query.edit_message_text("✅ PIN verified!")
                except TelegramError:
                    pass
                await _deliver_secret_dm(query.message.chat_id, user, w, context)
            else:
                bufs[wid] = ""
                await query.answer("❌ Wrong PIN!", show_alert=False)
                try:
                    await query.edit_message_reply_markup(reply_markup=_pin_keypad(wid, ""))
                except TelegramError:
                    pass
            raise ApplicationHandlerStop

        if key.isdigit() and len(cur) < 6:
            cur += key
            bufs[wid] = cur
            await query.answer()
            try:
                await query.edit_message_reply_markup(reply_markup=_pin_keypad(wid, cur))
            except TelegramError:
                pass
        raise ApplicationHandlerStop

    if action == "revoke":
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w or user.id != w["sender_id"]:
            await query.answer("Denied", show_alert=False)
            raise ApplicationHandlerStop
        if w["status"] != "active":
            await query.answer("Already closed", show_alert=False)
            raise ApplicationHandlerStop
        w["status"] = "revoked"
        await asyncio.to_thread(store.update_secret, wid, status="revoked", text="")
        await _sync_group_card(context, w, force=True)
        await query.edit_message_text("🗑️ Secret message revoke (unsend) kar diya gaya.")
        raise ApplicationHandlerStop

    if action == "edit":
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w or user.id != w["sender_id"] or w["status"] != "active" or w["seen_by"]:
            await query.answer("Edit not allowed", show_alert=False)
            raise ApplicationHandlerStop
        context.user_data[EDIT_STATE] = {"wid": wid}
        context.user_data.pop(REPLY_STATE, None)
        await query.answer()
        await query.message.reply_text(
            "✏️ Naya secret message bhejein:",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Cancel", callback_data=f"wdg:cancel:{wid}")]
            ]),
        )
        raise ApplicationHandlerStop

    if action == "reply":
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w:
            await query.answer("Expired", show_alert=False)
            raise ApplicationHandlerStop
        to_id = w["sender_id"] if user.id != w["sender_id"] else (int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else None)
        if not to_id:
            await query.answer("Unavailable", show_alert=False)
            raise ApplicationHandlerStop
        if await asyncio.to_thread(store.is_blocked, to_id, user.id) or await asyncio.to_thread(
            store.is_blocked, user.id, to_id
        ):
            await query.answer("Blocked", show_alert=False)
            raise ApplicationHandlerStop
        context.user_data[REPLY_STATE] = {"wid": wid, "to_id": to_id}
        context.user_data.pop(EDIT_STATE, None)
        await query.answer()
        await query.message.reply_text(
            "✍️ Anonymous reply bhejein (Text, Photo, Sticker, Voice, Video):",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Cancel", callback_data=f"wdg:cancel:{wid}")]
            ]),
        )
        raise ApplicationHandlerStop

    if action == "cancel":
        context.user_data.pop(REPLY_STATE, None)
        context.user_data.pop(EDIT_STATE, None)
        await query.answer("Cancelled")
        try:
            await query.edit_message_text("❌ Cancelled.")
        except TelegramError:
            pass
        raise ApplicationHandlerStop

    if action == "block":
        w = await asyncio.to_thread(store.get_secret, wid)
        if not w:
            await query.answer("Expired", show_alert=False)
            raise ApplicationHandlerStop
        target_id = int(parts[3]) if len(parts) >= 4 and parts[3].isdigit() else w["sender_id"]
        if target_id != user.id:
            await asyncio.to_thread(store.block_sender, user.id, target_id)
        await query.answer("🚫 Blocked silently.", show_alert=False)
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass
        raise ApplicationHandlerStop


# ---------------------------------------------------------------------------
# DM State Relay (Only Active When Whisper Edit/Reply Mode Is Open)
# ---------------------------------------------------------------------------
async def _wdg_dm_state(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    ed = context.user_data.get(EDIT_STATE)
    if ed:
        if not msg.text:
            await msg.reply_text("⚠️ Sirf text message bhejein.")
            raise ApplicationHandlerStop
        wid = ed["wid"]
        w = await asyncio.to_thread(store.get_secret, wid)
        context.user_data.pop(EDIT_STATE, None)
        if not w or w["sender_id"] != user.id or w["status"] != "active" or w["seen_by"]:
            await msg.reply_text("⚠️ Edit ab possible nahi hai.")
            raise ApplicationHandlerStop
        await asyncio.to_thread(store.update_secret, wid, text=msg.text[:MAX_MSG_CHARS])
        await msg.reply_text("✅ Secret update ho gaya!")
        raise ApplicationHandlerStop

    rep = context.user_data.get(REPLY_STATE)
    if not rep:
        return  # Let normal ELISHA DM handlers run untouched

    wid = rep["wid"]
    to_id = int(rep["to_id"])
    if await asyncio.to_thread(store.is_blocked, to_id, user.id):
        context.user_data.pop(REPLY_STATE, None)
        await msg.reply_text("🚫 Ye user anonymous replies accept nahi kar raha.")
        raise ApplicationHandlerStop

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("↩️ Reply Back", callback_data=f"wdg:reply:{wid}:{user.id}"),
            InlineKeyboardButton("🚫 Block", callback_data=f"wdg:block:{wid}:{user.id}"),
        ]
    ])
    try:
        await context.bot.send_message(chat_id=to_id, text="📩 <b>Anonymous Reply:</b>", parse_mode=ParseMode.HTML)
        await msg.copy(chat_id=to_id, reply_markup=kb, protect_content=True)
        context.user_data.pop(REPLY_STATE, None)
        await msg.reply_text("✅ Anonymous reply deliver ho gaya!")
    except TelegramError:
        context.user_data.pop(REPLY_STATE, None)
        await msg.reply_text("⚠️ Deliver nahi ho paya.")
    raise ApplicationHandlerStop


# ---------------------------------------------------------------------------
# Passive User Indexer + Info Commands
# ---------------------------------------------------------------------------
async def _wdg_indexer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    now = time.time()
    cands = []
    if update.effective_user and not update.effective_user.is_bot:
        cands.append(update.effective_user)
    if (
        update.message
        and update.message.reply_to_message
        and update.message.reply_to_message.from_user
        and not update.message.reply_to_message.from_user.is_bot
    ):
        cands.append(update.message.reply_to_message.from_user)

    for u in cands:
        if now - _SEEN_TS.get(u.id, 0.0) >= 600:
            _SEEN_TS[u.id] = now
            await asyncio.to_thread(
                store.upsert_user, u.id, u.username, u.first_name, u.last_name
            )

    # v103.0: Passively index Send-as-Channel & Channel posts (`sender_chat` / `chat`)
    msg_obj = update.effective_message
    ch_cands = []
    if msg_obj is not None:
        for sc in (
            getattr(msg_obj, "sender_chat", None),
            getattr(getattr(msg_obj, "reply_to_message", None), "sender_chat", None),
        ):
            if sc is not None and int(getattr(sc, "id", 0) or 0) < 0:
                ch_cands.append(sc)
    eff_c = update.effective_chat
    if eff_c is not None and str(getattr(eff_c, "type", "")).lower() == "channel":
        ch_cands.append(eff_c)
    for sc in ch_cands:
        scid = int(sc.id)
        if now - _SEEN_TS.get(scid, 0.0) >= 600:
            _SEEN_TS[scid] = now
            await asyncio.to_thread(
                store.upsert_channel,
                scid,
                getattr(sc, "username", None),
                getattr(sc, "title", None),
                str(getattr(sc, "type", "channel")),
            )


async def cmd_wh_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    st = await asyncio.to_thread(store.get_user_stats, user.id)
    await msg.reply_text(
        f"🕵️ <b>ELISHA Advanced Whisper Pro (Users + Channels + True Anonymous)</b>\n\n"
        f"• Reply karke (Send-as-Channel bhi!): <code>/wh secret</code> | <code>/anon secret</code> | <code>/burn secret</code>\n"
        f"• Channel ID / @channel par: <code>/wh -1001234567890 secret</code> | <code>/anon @channel secret</code>\n"
        f"• Multi-target (Users + Channels): <code>/wh @u1,-100ch secret</code>\n"
        f"• 100% True Anonymous DM→Group/Channel (no via-tag):\n"
        f"  <code>/sendanon -100chat_id @target secret</code> | <code>/sendaburn</code> | <code>/sendpin</code>\n"
        f"• Inline (Users + Channel IDs): <code>@Elisha_m_bot -100... secret</code> | <code>@Elisha_m_bot anon @channel secret</code>\n"
        f"• Channel Owner Verify (open karne ke liye): <code>/linkchannel -100...</code> · <code>/mychannels</code>\n\n"
        f"📊 Sent: <b>{st['sent']}</b> • Active: <b>{st['active']}</b> • "
        f"Blocked: <b>{st['blocked']}</b> • Indexed: <b>{st['indexed']}</b>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_wh_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(REPLY_STATE, None)
    context.user_data.pop(EDIT_STATE, None)
    if update.effective_message:
        await update.effective_message.reply_text("❌ Whisper state cleared.")


async def cmd_wh_unblock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user or not update.effective_message:
        return
    n = await asyncio.to_thread(store.unblock_all, user.id)
    await update.effective_message.reply_text(f"✅ {n} blocked sender(s) unblock ho gaye.")




# ---------------------------------------------------------------------------
# DM-to-Group Secret Sender (/sendwh, /sendburn, /sendpin)
# ---------------------------------------------------------------------------
async def _resolve_group_chat_id(token: str, context: ContextTypes.DEFAULT_TYPE) -> Optional[int]:
    """Resolve destination Group OR Channel ID (`-100...`, `@username`, or `t.me/...`)."""
    t = wch.normalize_target_token(token.strip())
    if re.match(r"^-100\d{5,}$", t):
        return int(t)
    if t.startswith("@") and len(t) > 1:
        try:
            chat = await context.bot.get_chat(t)
            if chat and str(chat.type).lower() in ("group", "supergroup", "channel"):
                if str(chat.type).lower() == "channel":
                    await asyncio.to_thread(store.upsert_channel, int(chat.id), getattr(chat, "username", None), getattr(chat, "title", None), "channel")
                return int(chat.id)
        except TelegramError:
            return None
    return None


async def _dm_to_group_cmd(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    mode: str,
    expect_pin: bool = False,
) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or user.is_bot:
        return

    if msg.chat.type != "private":
        await msg.reply_text("ℹ️ Ye command bot ke DM mein use karein.")
        return

    args = context.args or []
    min_args = 4 if expect_pin else 3
    if len(args) < min_args:
        hint = (
            "📤 <b>DM se Group ya Channel me 100% True Anonymous Secret Bhejein</b>\n\n"
            "• <code>/sendanon -100channel_id @user Aapka secret</code> (Zero via-tag!)\n"
            "• <code>/sendanon @mychannel -100target_ch Secret for channel</code>\n"
            "• <code>/sendaburn @mychannel @user 1-Time Anon Burn</code>\n"
            "• <code>/sendwh -100chat_id @user Secret</code>\n"
            "• <code>/sendburn @chat @user Burn secret</code>\n"
            "• <code>/sendpin @chat @user 4242 PIN secret</code>"
        )
        await msg.reply_text(hint, parse_mode=ParseMode.HTML)
        return

    group_chat_id = await _resolve_group_chat_id(args[0], context)
    if not group_chat_id:
        await msg.reply_text(
            "❌ Group/Channel ID (<code>-100...</code>) ya <code>@username</code> invalid hai ya bot wahan admin/member nahi hai.",
            parse_mode=ParseMode.HTML,
        )
        return

    await asyncio.to_thread(
        store.upsert_user, user.id, user.username, user.first_name, user.last_name
    )

    pin_code: Optional[str] = None
    idx = 1
    if expect_pin:
        mp = _PIN_RE.match(args[idx])
        if mp:
            pin_code = mp.group(1)
            idx += 1

    if idx >= len(args):
        await msg.reply_text("⚠️ Target (@username / UserID / Name) likhein.")
        return

    target_tok = args[idx]
    body = " ".join(args[idx + 1:]).strip()

    if expect_pin and not pin_code:
        await msg.reply_text("🔐 4–6 digit PIN zaroori hai. Example: <code>/sendpin @grp @user 4242 Secret</code>", parse_mode=ParseMode.HTML)
        return
    if not body:
        await msg.reply_text("⚠️ Secret message khali nahi ho sakta.")
        return

    targets: List[Dict[str, Any]] = []
    seen = set()
    for item in [x.strip() for x in target_tok.split(",") if x.strip()][:MAX_TARGETS]:
        parsed = await asyncio.to_thread(_parse_single_target, item)
        if not parsed:
            await msg.reply_text(f"❌ Target <code>{html.escape(item)}</code> resolve nahi ho paya.", parse_mode=ParseMode.HTML)
            return
        k = (parsed["type"], str(parsed["val"]).lower())
        if k not in seen:
            seen.add(k)
            targets.append(parsed)

    targets = await _enrich_channel_targets(context.bot, targets)
    wid = secrets.token_urlsafe(7)
    now = time.time()
    secret_obj: Dict[str, Any] = {
        "wid": wid,
        "sender_id": user.id,
        "chat_id": group_chat_id,
        "card_message_id": None,
        "targets": targets,
        "text": body[:MAX_MSG_CHARS],
        "mode": mode,
        "pin_hash": store.hash_pin(wid, pin_code) if pin_code else None,
        "created_at": now,
        "expires_at": (now + TIMED_SECONDS) if mode == "timed" else None,
        "seen_by": [],
        "seen_at": None,
        "peek_count": 0,
        "status": "active",
    }

    bot_uname = context.bot.username or "bot"
    card_text, kb = _render_card(secret_obj, bot_uname)

    try:
        sent_card = await context.bot.send_message(
            chat_id=group_chat_id,
            text=card_text,
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    except TelegramError as exc:
        await msg.reply_text(f"❌ Group mein card post nahi ho paya: <code>{html.escape(str(exc))}</code>", parse_mode=ParseMode.HTML)
        return

    secret_obj["card_message_id"] = sent_card.message_id
    await asyncio.to_thread(store.save_secret, secret_obj)

    if mode == "timed" and context.job_queue:
        context.job_queue.run_once(
            _expire_secret_job, when=TIMED_SECONDS, data=wid, name=f"wdg_exp_{wid}"
        )

    await msg.reply_text("✅ Secret card Group/Channel mein 100% Anonymous post ho gaya (zero via-tag, message DM mein safe hai).")


async def cmd_sendwh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _dm_to_group_cmd(update, context, mode="normal", expect_pin=False)


async def cmd_sendburn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _dm_to_group_cmd(update, context, mode="burn", expect_pin=False)


async def cmd_sendpin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _dm_to_group_cmd(update, context, mode="pin", expect_pin=True)




async def cmd_sendanon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _dm_to_group_cmd(update, context, mode="anon", expect_pin=False)


async def cmd_sendaburn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _dm_to_group_cmd(update, context, mode="anon_burn", expect_pin=False)


def _render_my_channels(chans: List[Dict[str, Any]]) -> Tuple[str, InlineKeyboardMarkup]:
    lines = ["📢 <b>Your Verified Channels (Whisper Access)</b>\n"]
    rows: List[List[InlineKeyboardButton]] = []
    for c in chans:
        cid = int(c["channel_id"])
        un = str(c.get("channel_username") or "").lstrip("@")
        ttl = html.escape(str(c.get("channel_title") or f"Channel {cid}"))
        un_txt = f" (@{html.escape(un)})" if un else ""
        lines.append(f"• <b>{ttl}</b>{un_txt} — <code>{cid}</code>")
        rows.append([InlineKeyboardButton(f"🗑️ Unlink {str(c.get('channel_title') or cid)[:24]}", callback_data=f"wdg:chunl:{cid}")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def cmd_linkchannel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Link & verify ownership of a Channel (`-100...` or `@channel`) so you can open channel whispers!"""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or user.is_bot:
        return
    if msg.chat.type != "private":
        await msg.reply_text("📩 Please use <code>/linkchannel -100...</code> or <code>/linkchannel @channel</code> in Bot DM.", parse_mode=ParseMode.HTML)
        return

    args = context.args or []
    if not args:
        await msg.reply_text(
            "📢 <b>Link Your Channel for Whispers</b>\n\n"
            "Apne channel ka <code>-100...</code> ID ya <code>@username</code> bhejo:\n"
            "• <code>/linkchannel @yourchannel</code>\n"
            "• <code>/linkchannel -1001234567890</code>\n\n"
            "• Agar bot aapke channel me admin hai -> <b>1 second me auto-verify!</b>\n"
            "• Agar bot channel me nahi hai (personal public channel) -> <b>5-sec Bio Code</b> se bina admin banaye verify ho jayega!",
            parse_mode=ParseMode.HTML,
        )
        return

    ref = wch.normalize_target_token(args[0])
    if not (wch.CHANNEL_ID_RE.match(ref) or (ref.startswith("@") and len(ref) >= 4)):
        await msg.reply_text("❌ Valid Channel ID (<code>-100...</code>) ya <code>@channelusername</code> bhejo.", parse_mode=ParseMode.HTML)
        return

    wch.invalidate_channel_auth_cache()
    live = await wch.resolve_chat_live(context.bot, ref)
    if not live or int(live.get("id") or 0) >= 0:
        await msg.reply_text(
            "❌ Ye channel Telegram API se nahi mila.\n"
            "• Private channel (<code>-100...</code>) ke liye pehle bot ko channel me add/admin banao.\n"
            "• Public channel ke liye exact <code>@channelusername</code> bhejo.",
            parse_mode=ParseMode.HTML,
        )
        return

    cid = int(live["id"])
    cun = str(live.get("username") or "").lstrip("@")
    ctitle = str(live.get("title") or ref)

    # Layer 1: Instant Telegram Admin/Creator check
    try:
        m = await context.bot.get_chat_member(cid, user.id)
        st = str(getattr(m, "status", "") or "").lower()
        if st in ("creator", "administrator"):
            await asyncio.to_thread(
                store.link_channel_owner,
                cid,
                user.id,
                channel_username=cun,
                channel_title=ctitle,
                role=st,
                verified_via="telegram_api",
            )
            wch.invalidate_channel_auth_cache(cid, user.id)
            await msg.reply_text(
                f"✅ <b>Channel Instant Verified!</b>\n\n"
                f"• <b>Channel:</b> {html.escape(ctitle)}\n"
                f"• <b>ID:</b> <code>{cid}</code>" + (f" (@{html.escape(cun)})" if cun else "") + "\n"
                f"• Ab aap is channel par aaye saare whispers (Normal, Burn &amp; Anonymous) open kar sakte ho!",
                parse_mode=ParseMode.HTML,
            )
            return
    except Exception:
        pass

    # Layer 2: Bot is NOT admin in this channel -> 5-second Zero-Admin Bio Code Challenge!
    code = f"ELISHA-{secrets.token_hex(2).upper()}"
    await asyncio.to_thread(
        store.save_channel_verify_challenge,
        user.id,
        channel_ref=ref,
        channel_id=cid,
        channel_username=cun,
        channel_title=ctitle,
        code=code,
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Verify Channel Now", callback_data=f"wdg:chver:{cid}")],
    ])
    await msg.reply_text(
        f"🔐 <b>Verify Ownership of {html.escape(ctitle)}</b> (<code>{cid}</code>)\n\n"
        f"Bot abhi is channel me admin nahi hai, isliye 5-second quick verify karo:\n"
        f"1️⃣ Apne channel ke <b>Description / Bio</b> me temporarily ye code paste karo:\n"
        f"   <code>{code}</code>\n"
        f"2️⃣ Save karke niche <b>✅ Verify Channel Now</b> dabao!\n"
        f"<i>(Verify hote hi code bio se hata dena — ya seedha bot ko channel me admin bana kar button dabao.)</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def cmd_mychannels(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or msg.chat.type != "private":
        return
    chans = await asyncio.to_thread(store.list_user_linked_channels, user.id)
    if not chans:
        await msg.reply_text(
            "📢 Abhi koi channel linked nahi hai.\nLink karne ke liye bhejo: <code>/linkchannel @yourchannel</code> ya <code>/linkchannel -100...</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    txt, kb = _render_my_channels(chans)
    await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)


async def cmd_unlinkchannel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or msg.chat.type != "private":
        return
    args = context.args or []
    if not args:
        await msg.reply_text("Usage: <code>/unlinkchannel -1001234567890</code> (ya <code>/mychannels</code> dekho)", parse_mode=ParseMode.HTML)
        return
    ref = wch.normalize_target_token(args[0])
    cid = int(ref) if wch.CHANNEL_ID_RE.match(ref) else 0
    if not cid and ref.startswith("@"):
        ch = await asyncio.to_thread(store.find_channel_by_username, ref)
        cid = int(ch["channel_id"]) if ch else 0
    if not cid:
        await msg.reply_text("❌ Channel ID nahi mila. <code>/mychannels</code> se direct Unlink button dabao.", parse_mode=ParseMode.HTML)
        return
    n = await asyncio.to_thread(store.unlink_channel_owner, cid, user.id)
    wch.invalidate_channel_auth_cache(cid, user.id)
    await msg.reply_text("✅ Channel unlinked!" if n else "ℹ️ Ye channel aapke account se linked nahi tha.")


def register_whisper_dm_group(application: Application) -> None:
    store.init_whisper_db()

    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"^/start(?:@\w+)?\s+wh_([A-Za-z0-9_-]+)$"),
            _start_wh_deeplink,
        ),
        group=GRP_START_WH,
    )
    application.add_handler(
        CallbackQueryHandler(_wdg_callback, pattern=r"^wdg:"),
        group=GRP_CB,
    )
    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, _wdg_dm_state),
        group=GRP_DM_STATE,
    )
    application.add_handler(
        MessageHandler(filters.ALL, _wdg_indexer),
        group=GRP_INDEXER,
    )

    # v117.0: All extra whisper slash commands (/wh, /burn, /twh, /pin, /sendwh, /linkchannel, etc.)
    # removed per owner request — ONLY `/whisper` & Inline `@Elisha_m_bot` remain active.
    # Callbacks & deep-links above stay registered so previously posted whisper cards still open cleanly.

    if application.job_queue:
        application.job_queue.run_once(_recover_timed_job, when=5, name="wdg_recover_timed")

    logger.info("ELISHA Whisper DM+Group module registered (zero-conflict).")

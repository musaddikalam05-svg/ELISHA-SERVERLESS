"""app/handlers/id_swipe_pro.py — Owner-Only /swipe Account & Name History Migration Handler (v58.1).

STRICT SILENCE RULE:
- Non-owners receive ZERO response (no error message, no reply, no callback toast).

Supported Owner Syntaxes (Group, Forum Topic, or DM):
1. Reply to NEW account's message and pass OLD ID:
     /swipe <old_userid>
     /swipe @oldusername
     /swipe <old_userid> --now
2. Direct (Group or DM — Old ID first, New ID second):
     /swipe <old_userid> <new_userid>
     /swipe <old_userid> @newuser
     /swipe @olduser @newuser
   (Tip: Preview Card also includes a 1-tap `🔁 Swap Old ↔ New` button so you can flip direction anytime!)
3. DM Usage & Audit Log:
     /swipe
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import re
import time
import uuid
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationHandlerStop,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.services import id_swipe_service as svc

logger = logging.getLogger("elisha.id_swipe_handler")
HTML = ParseMode.HTML

_SWIPE_CMD_RE = re.compile(r"^/(?:swipe|idswipe)(?:@[A-Za-z0-9_]+)?(?:\s+(.*))?$", re.IGNORECASE | re.DOTALL)
_PENDING_SWIPES: dict[str, dict[str, Any]] = {}
_PENDING_TTL_SEC = 10 * 60


def _is_strict_owner(user_id: int | None) -> bool:
    if not user_id:
        return False
    try:
        from app.config.owners import get_owner_ids
        if int(user_id) in {int(x) for x in get_owner_ids()}:
            return True
    except Exception:
        pass
    env_owner = os.getenv("OWNER_ID", "8949872235").strip()
    return env_owner.isdigit() and int(user_id) == int(env_owner)


def _extract_reply_user_id(reply_msg: Any) -> int | None:
    if reply_msg is None:
        return None
    fwd_orig = getattr(reply_msg, "forward_origin", None)
    if fwd_orig is not None:
        su = getattr(fwd_orig, "sender_user", None)
        if su is not None and getattr(su, "id", None):
            return int(su.id)
    fwd_from = getattr(reply_msg, "forward_from", None)
    if fwd_from is not None and getattr(fwd_from, "id", None):
        return int(fwd_from.id)
    fu = getattr(reply_msg, "from_user", None)
    if fu is not None and getattr(fu, "id", None):
        return int(fu.id)
    return None


def _extract_reply_user_meta(reply_msg: Any) -> dict[str, str]:
    if reply_msg is None:
        return {}
    u = None
    fwd_orig = getattr(reply_msg, "forward_origin", None)
    if fwd_orig is not None:
        u = getattr(fwd_orig, "sender_user", None)
    if u is None:
        u = getattr(reply_msg, "forward_from", None) or getattr(reply_msg, "from_user", None)
    if u is None:
        return {}
    return {
        "first_name": str(getattr(u, "first_name", "") or "").strip(),
        "last_name": str(getattr(u, "last_name", "") or "").strip(),
        "username": str(getattr(u, "username", "") or "").strip().lstrip("@"),
    }


async def _resolve_token_to_uid(bot: Any, token: str) -> int | None:
    s = str(token or "").strip()
    if not s:
        return None
    if re.fullmatch(r"\d{5,16}", s):
        return int(s)
    if s.startswith("@") and len(s) >= 3:
        uid = await asyncio.to_thread(svc.resolve_username_to_id, s)
        if uid:
            return uid
        try:
            chat_obj = await bot.get_chat(s)
            if chat_obj and getattr(chat_obj, "id", None) and int(chat_obj.id) > 0:
                return int(chat_obj.id)
        except Exception:
            pass
    return None


async def _fetch_tg_user_meta(bot: Any, user_id: int) -> dict[str, str]:
    try:
        ch = await bot.get_chat(int(user_id))
        if ch:
            return {
                "first_name": str(getattr(ch, "first_name", "") or "").strip(),
                "last_name": str(getattr(ch, "last_name", "") or "").strip(),
                "username": str(getattr(ch, "username", "") or "").strip().lstrip("@"),
            }
    except Exception:
        pass
    return {}


def _fmt_user_line(snap: dict[str, Any], live_meta: dict[str, str] | None = None) -> str:
    lm = live_meta or {}
    name = " ".join(x for x in (lm.get("first_name", ""), lm.get("last_name", "")) if x).strip() or snap.get("name") or "Deleted / Unknown"
    un = (lm.get("username") or snap.get("username") or "").lstrip("@")
    un_s = f" (@{html.escape(un)})" if un else ""
    return f"<b>{html.escape(name)}</b>{un_s} [<code>{snap['user_id']}</code>]"


def _render_preview_card(prev: dict[str, Any], new_meta: dict[str, str], token: str) -> tuple[str, InlineKeyboardMarkup]:
    op = prev["old_profile"]
    np = prev["new_profile"]
    top_dbs = "\n".join(
        f"• <code>{html.escape(db)}</code>: <b>{cnt:,}</b> rows"
        for db, cnt in prev["dbs_touched"][:10]
    ) or "• <i>No SQLite rows found for Old ID</i>"
    more_dbs = f"\n• <i>+{len(prev['dbs_touched']) - 10} more DBs</i>" if len(prev["dbs_touched"]) > 10 else ""

    reverse_hint = ""
    if prev["total_rows"] == 0 and np.get("exists_anywhere"):
        reverse_hint = "\n⚠️ <b>Notice:</b> Old ID me 0 records mile lekin New ID me data hai — neeche <b>🔁 Swap Old ↔ New</b> tap kar sakte ho!"

    merge_note = (
        "\n🔀 <b>Smart Merge Active:</b> New ID pehle se DB me hai — points/balance/streaks/messages <b>ADD</b> honge, kuch bhi overwrite nahi hoga."
        if (np.get("exists_anywhere") and prev["total_rows"] > 0)
        else ""
    )

    text = (
        "🔄 <b>ELISHA ID SWIPE PRO — PREVIEW</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📤 <b>Old ID (From):</b> {_fmt_user_line(op)}\n"
        f"📥 <b>New ID (To):</b> {_fmt_user_line(np, new_meta)}\n\n"
        "<blockquote>"
        f"💰 <b>Old Points:</b> <code>{op['bonus_points']:,}</code> (Bot) · <code>{op['miniapp_points']:,}</code> (App)\n"
        f"📝 <b>Old Quizzes:</b> <code>{op['quiz_attempts']}</code> runs · <code>{op['drip_answers']}</code> drip · <code>{op['allday_answers']}</code> all-day\n"
        f"👁️ <b>Sangmata History:</b> <code>{op['sangmata_history']}</code> records + Old Name Bridge\n"
        f"💬 <b>Activity:</b> <code>{op['messages_count']:,}</code> msgs · <b>Pass:</b> {'✅ YES' if op['miniapp_pass'] else 'No'}"
        "</blockquote>\n"
        f"🗄️ <b>Total Records to Move:</b> <code>{prev['total_rows']:,}</code> rows + <code>{prev['json_hits']}</code> JSON stores\n"
        f"{top_dbs}{more_dbs}{reverse_hint}{merge_note}"
    )

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Confirm Swipe Now", callback_data=f"idswipe:go:{token}"),
            InlineKeyboardButton("🔁 Swap Old ↔ New", callback_data=f"idswipe:swap:{token}"),
        ],
        [
            InlineKeyboardButton("✖️ Cancel", callback_data=f"idswipe:cancel:{token}"),
        ],
    ])
    return text, kb


def _render_result_card(res: dict[str, Any]) -> str:
    after = res["after_new"]
    db_lines = "\n".join(
        f"• <code>{html.escape(d['db'])}</code>: <b>{d['rows']:,}</b> rows"
        for d in res["dbs"][:12]
    ) or "• <i>0 DB rows moved</i>"
    more_d = f"\n• <i>+{len(res['dbs']) - 12} more DBs</i>" if len(res["dbs"]) > 12 else ""
    json_line = f"\n📁 <b>JSON &amp; Avatars Updated:</b> <code>{len(res['jsons'])}</code>" if res["jsons"] else ""
    err_line = (
        "\n\n⚠️ <b>Partial Warnings:</b>\n" + "\n".join(f"• <code>{html.escape(e)}</code>" for e in res["errors"][:5])
        if res["errors"]
        else ""
    )

    return (
        "✅ <b>ID SWIPE COMPLETE!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📤 <code>{res['old_id']}</code>  ➡️  📥 <code>{res['new_id']}</code>\n"
        f"📦 <b>Total Migrated:</b> <code>{res['total_rows']:,}</code> DB rows across <b>{len(res['dbs'])}</b> DBs{json_line}\n\n"
        "<blockquote>"
        f"👤 <b>New Account Now Has:</b> {_fmt_user_line(after)}\n"
        f"💰 <b>Points:</b> <code>{after['bonus_points']:,}</code> (Bot) · <code>{after['miniapp_points']:,}</code> (App)\n"
        f"📝 <b>Quizzes:</b> <code>{after['quiz_attempts']}</code> runs · <code>{after['drip_answers']}</code> drip · <code>{after['allday_answers']}</code> all-day\n"
        f"👁️ <b>Sangmata Name History:</b> <code>{after['sangmata_history']}</code> records\n"
        f"💬 <b>Messages:</b> <code>{after['messages_count']:,}</code> · <b>App Pass:</b> {'✅ YES' if after['miniapp_pass'] else 'No'}"
        "</blockquote>\n"
        f"{db_lines}{more_d}\n\n"
        "☁️ <i>Cloud Vault sync queued automatically.</i>"
        f"{err_line}"
    )


async def _refresh_live_caches() -> None:
    with contextlib.suppress(Exception):
        from app.handlers.personal_mute import warm_personal_mute_cache
        await warm_personal_mute_cache()


def _parse_ordered_targets(msg: Any, rest: str) -> list[tuple[str, Any]]:
    """Return targets in the EXACT order they appeared in `msg.text`: ('uid', int) or ('token', str)."""
    cmd_text = msg.text or ""
    # Find offset where `rest` starts inside `cmd_text`
    m_cmd = re.match(r"^/(?:swipe|idswipe)(?:@[A-Za-z0-9_]+)?\s*", cmd_text, re.I)
    base_off = m_cmd.end() if m_cmd else 0

    found: list[tuple[int, str, Any]] = []
    covered_ranges: list[tuple[int, int]] = []

    for ent in (getattr(msg, "entities", None) or []):
        etype = str(getattr(ent, "type", "")).lower()
        off = int(getattr(ent, "offset", 0))
        length = int(getattr(ent, "length", 0))
        if off < base_off:
            continue
        if etype == "text_mention" and getattr(ent, "user", None) is not None:
            found.append((off, "uid", int(ent.user.id)))
            covered_ranges.append((off, off + length))

    for mt in re.finditer(r"@[A-Za-z0-9_]{3,}|\b\d{5,16}\b", cmd_text):
        if mt.start() < base_off:
            continue
        if any(a <= mt.start() < b for a, b in covered_ranges):
            continue
        found.append((mt.start(), "token", mt.group(0)))

    found.sort(key=lambda x: x[0])
    return [(k, v) for _, k, v in found]


async def on_swipe_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return

    # STRICT OWNER-ONLY: Zero response for anyone else!
    if not _is_strict_owner(user.id):
        return

    m = _SWIPE_CMD_RE.match(msg.text.strip())
    if not m:
        return

    rest = (m.group(1) or "").strip()
    instant_mode = False
    if re.search(r"(?:^|\s)--(?:now|force|yes)(?=\s|$)", rest, re.I):
        instant_mode = True
        rest = re.sub(r"(?:^|\s)--(?:now|force|yes)(?=\s|$)", " ", rest, flags=re.I).strip()

    ordered_items = _parse_ordered_targets(msg, rest)

    old_id: int | None = None
    new_id: int | None = None
    reply_meta: dict[str, str] = {}

    if msg.reply_to_message is not None:
        # REPLY MODE (v58.1): Reply to NEW account's message + pass OLD ID -> /swipe <old_userid>
        new_id = _extract_reply_user_id(msg.reply_to_message)
        reply_meta = _extract_reply_user_meta(msg.reply_to_message)
        if ordered_items:
            kind, val = ordered_items[0]
            old_id = val if kind == "uid" else await _resolve_token_to_uid(context.bot, str(val))
    else:
        # DIRECT MODE (Group or DM):
        # Supports BOTH:
        #   - `/swipe <old_id> <new_id>` or `/swipe <old_id> @newuser`
        #   - `/swipe @new_mention <old_id>` -> Preview card shows 1-tap `🔁 Swap Old ↔ New` if reversed!
        resolved_list: list[int] = []
        for kind, val in ordered_items:
            uid = val if kind == "uid" else await _resolve_token_to_uid(context.bot, str(val))
            if uid and uid not in resolved_list:
                resolved_list.append(uid)
        if len(resolved_list) >= 2:
            old_id, new_id = resolved_list[0], resolved_list[1]

    if not old_id or not new_id:
        recent = await asyncio.to_thread(svc.read_recent_swipes, 4)
        rec_block = ""
        if recent:
            rec_lines = [
                f"• <code>{r['old_id']}</code> → <code>{r['new_id']}</code> ({r['total_rows']:,} rows · {html.escape(str(r.get('ts_ist', '')))})"
                for r in recent
            ]
            rec_block = "\n\n🕒 <b>Recent Swipes:</b>\n" + "\n".join(rec_lines)

        help_txt = (
            "🔄 <b>ELISHA ID SWIPE PRO v58.1 (Owner Only)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Purane/deleted account ka poora data + Sangmata name history + Mini App points/pass NEW ID me move karo:\n\n"
            "<b>1. NEW Account ke message par Reply karke (Best):</b>\n"
            "• <code>/swipe &lt;old_userid&gt;</code>\n"
            "• <code>/swipe @oldusername</code>\n\n"
            "<b>2. Direct Group ya DM se:</b>\n"
            "• <code>/swipe &lt;old_userid&gt; &lt;new_userid&gt;</code>\n"
            "• <code>/swipe &lt;old_userid&gt; @newuser</code>\n"
            "• <i>Preview me</i> <b>🔁 Swap Old ↔ New</b> <i>button bhi milega!</i>\n"
            "• <i>Direct bina confirm ke:</i> end me <code>--now</code> lagao"
            f"{rec_block}"
        )
        await msg.reply_text(help_txt, parse_mode=HTML)
        raise ApplicationHandlerStop

    if old_id == new_id:
        await msg.reply_text("⚠️ Old User ID aur New User ID same hain.", parse_mode=HTML)
        raise ApplicationHandlerStop

    new_meta = await _fetch_tg_user_meta(context.bot, new_id)
    for k, v in reply_meta.items():
        if v and not new_meta.get(k):
            new_meta[k] = v

    if instant_mode:
        wait_m = await msg.reply_text(
            f"⏳ <b>Swiping ALL data &amp; name history:</b> <code>{old_id}</code> ➡️ <code>{new_id}</code>…",
            parse_mode=HTML,
        )
        res = await asyncio.to_thread(svc.execute_id_swipe, old_id, new_id, owner_id=int(user.id), new_tg_meta=new_meta)
        await _refresh_live_caches()
        await wait_m.edit_text(_render_result_card(res), parse_mode=HTML)
        raise ApplicationHandlerStop

    prev = await asyncio.to_thread(svc.preview_id_swipe, old_id, new_id)
    now_t = time.time()
    for k in list(_PENDING_SWIPES.keys()):
        if now_t - _PENDING_SWIPES[k]["ts"] > _PENDING_TTL_SEC:
            _PENDING_SWIPES.pop(k, None)

    tok = uuid.uuid4().hex[:10]
    _PENDING_SWIPES[tok] = {
        "old_id": old_id,
        "new_id": new_id,
        "owner_id": int(user.id),
        "new_meta": new_meta,
        "ts": now_t,
    }
    txt, kb = _render_preview_card(prev, new_meta, tok)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb)
    raise ApplicationHandlerStop


async def on_swipe_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user:
        return

    # STRICT OWNER-ONLY: Silent ignore for non-owners (zero alert, zero response!)
    if not _is_strict_owner(user.id):
        return

    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    tok = parts[2] if len(parts) > 2 else ""

    if act == "cancel":
        _PENDING_SWIPES.pop(tok, None)
        await q.answer("Cancelled")
        with contextlib.suppress(Exception):
            await q.edit_message_text("✖️ <b>ID Swipe cancelled.</b>", parse_mode=HTML)
        return

    if act == "swap":
        entry = _PENDING_SWIPES.get(tok)
        if not entry:
            await q.answer("Swipe session expired. Run /swipe again.", show_alert=True)
            return
        entry["old_id"], entry["new_id"] = int(entry["new_id"]), int(entry["old_id"])
        entry["new_meta"] = await _fetch_tg_user_meta(context.bot, int(entry["new_id"]))
        entry["ts"] = time.time()
        await q.answer("🔁 Swapped Old ↔ New!")
        prev = await asyncio.to_thread(svc.preview_id_swipe, int(entry["old_id"]), int(entry["new_id"]))
        txt, kb = _render_preview_card(prev, entry["new_meta"], tok)
        with contextlib.suppress(Exception):
            await q.edit_message_text(txt, parse_mode=HTML, reply_markup=kb)
        return

    if act == "go":
        entry = _PENDING_SWIPES.pop(tok, None)
        if not entry:
            await q.answer("Swipe session expired. Run /swipe again.", show_alert=True)
            return
        await q.answer("🔄 Swiping all DBs & name history...")
        with contextlib.suppress(Exception):
            await q.edit_message_text(
                f"⏳ <b>Swiping complete data &amp; name history:</b> <code>{entry['old_id']}</code> ➡️ <code>{entry['new_id']}</code>…",
                parse_mode=HTML,
            )
        try:
            res = await asyncio.to_thread(
                svc.execute_id_swipe,
                int(entry["old_id"]),
                int(entry["new_id"]),
                owner_id=int(user.id),
                new_tg_meta=entry.get("new_meta") or {},
            )
            await _refresh_live_caches()
            with contextlib.suppress(Exception):
                await q.edit_message_text(_render_result_card(res), parse_mode=HTML)
        except Exception as exc:
            with contextlib.suppress(Exception):
                await q.edit_message_text(f"❌ <b>ID Swipe error:</b> <code>{html.escape(str(exc)[:220])}</code>", parse_mode=HTML)
        return

    await q.answer()


def _pick_free_group(app, preferred: int, step: int = -1) -> int:
    existing = getattr(app, "handlers", {}) or {}
    g = preferred
    while g in existing:
        g += step
    return g


def install(app) -> None:
    cmd_grp = _pick_free_group(app, preferred=-35, step=-1)
    cb_grp = _pick_free_group(app, preferred=53, step=1)
    app.add_handler(
        MessageHandler(
            filters.TEXT & filters.Regex(r"(?is)^/(?:swipe|idswipe)(?:@[A-Za-z0-9_]+)?(?:\s+|$)"),
            on_swipe_command,
        ),
        group=cmd_grp,
    )
    app.add_handler(CallbackQueryHandler(on_swipe_callback, pattern=r"^idswipe:"), group=cb_grp)
    print(f"✅ ELISHA ID Swipe Pro v58.1 registered (/swipe, /idswipe — Reply-New + Old-ID, cmd={cmd_grp}, cb={cb_grp})", flush=True)

# -*- coding: utf-8 -*-
"""app/services/guard_multi_approver.py — ELISHA Multi-Approver Auto-DM & Guard Mode Engine (v85.1 — Pure English).

Handles BOTH join-request verification pipelines seamlessly:
1. Global Auto-DM Human Verification (`join_request_autodm.py` — `jr_adm:approve:` / `jr_adm:decline:`):
   - Sends the exact same `👋 New Join Request Auto-DM` & `🛡 Human Verification Completed` card
     (with ✅ Approve / ❌ Decline buttons) to Bot Owner(s) AND every `/autodmapprove` user!
   - When ANY authorized account (Owner or Approver) taps Approve or Decline, EVERY account's DM
     card updates live (buttons removed) showing exact WHO approved or declined!
2. Guard Mode Mini App / DM Check (`native_modes_pro.py` — `nmgrd:app:` / `nmgrd:rej:`):
   - Identical multi-account delivery & live cross-DM Approve/Reject sync!
3. 100% Clean Professional English across ALL alerts, commands, DMs, and status updates (zero Hinglish).
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import os
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import CommandHandler, ContextTypes

from app.services import native_modes_store as store

logger = logging.getLogger("elisha.guard_multi_approver")
HTML = ParseMode.HTML
IST = ZoneInfo("Asia/Kolkata")

_SCHEMA_READY = False
_DECISION_LOCKS: dict[tuple[str, int, int], asyncio.Lock] = {}


def _get_decision_lock(kind: str, chat_id: int, user_id: int) -> asyncio.Lock:
    key = (str(kind), int(chat_id), int(user_id))
    lk = _DECISION_LOCKS.get(key)
    if lk is None:
        if len(_DECISION_LOCKS) > 600:
            for k in list(_DECISION_LOCKS.keys())[:200]:
                if not _DECISION_LOCKS[k].locked():
                    _DECISION_LOCKS.pop(k, None)
        lk = asyncio.Lock()
        _DECISION_LOCKS[key] = lk
    return lk


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _is_owner(uid: int | None) -> bool:
    return bool(uid and int(uid) in _get_owner_ids())


def _now_ist_time() -> str:
    return datetime.now(IST).strftime("%I:%M %p IST")


def _now_ist_full() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


# ==============================================================================
# 1. SQLITE PERSISTENCE (APPROVERS + GUARD ALERTS + AUTODM ALERTS & DECISIONS)
# ==============================================================================
def ensure_multi_approver_schema() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    con = store._connect()
    try:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS guard_approvers (
                user_id INTEGER PRIMARY KEY,
                display_name TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                added_by INTEGER NOT NULL DEFAULT 0,
                added_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS guard_alert_messages (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                approver_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (chat_id, user_id, approver_id)
            );

            CREATE TABLE IF NOT EXISTS autodm_verify_alerts (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                approver_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                base_html TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (chat_id, user_id, approver_id)
            );

            CREATE TABLE IF NOT EXISTS autodm_verify_decisions (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT '',
                actor_label TEXT NOT NULL DEFAULT '',
                decided_at TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (chat_id, user_id)
            );
            """
        )
        con.commit()
        _SCHEMA_READY = True
    finally:
        con.close()


def add_guard_approver(
    user_id: int,
    *,
    display_name: str = "",
    username: str = "",
    added_by: int = 0,
) -> dict[str, Any]:
    ensure_multi_approver_schema()
    uid = int(user_id)
    dname = str(display_name or f"User {uid}").strip()[:80]
    uname = str(username or "").strip().lstrip("@")[:64]
    now_s = _now_ist_full()
    con = store._connect()
    try:
        con.execute(
            """
            INSERT INTO guard_approvers (user_id, display_name, username, added_by, added_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE guard_approvers.display_name END,
                username = CASE WHEN excluded.username != '' THEN excluded.username ELSE guard_approvers.username END,
                added_by = excluded.added_by,
                added_at = excluded.added_at
            """,
            (uid, dname, uname, int(added_by or 0), now_s),
        )
        con.commit()
    finally:
        con.close()
    store._trigger_vault_sync("guard_approver_add")
    return {"user_id": uid, "display_name": dname, "username": uname, "added_at": now_s}


def remove_guard_approver(user_id: int) -> bool:
    ensure_multi_approver_schema()
    uid = int(user_id)
    con = store._connect()
    try:
        cur = con.execute("DELETE FROM guard_approvers WHERE user_id = ?", (uid,))
        con.commit()
        removed = bool(cur.rowcount)
    finally:
        con.close()
    if removed:
        store._trigger_vault_sync("guard_approver_remove")
    return removed


def clear_all_guard_approvers() -> int:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        cur = con.execute("DELETE FROM guard_approvers")
        con.commit()
        cnt = int(cur.rowcount or 0)
    finally:
        con.close()
    if cnt > 0:
        store._trigger_vault_sync("guard_approver_clear")
    return cnt


def list_guard_approvers() -> list[dict[str, Any]]:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        rows = con.execute("SELECT user_id, display_name, username, added_by, added_at FROM guard_approvers ORDER BY rowid ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def is_guard_approver(user_id: int | None) -> bool:
    if not user_id:
        return False
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        r = con.execute("SELECT 1 FROM guard_approvers WHERE user_id = ?", (int(user_id),)).fetchone()
        return r is not None
    finally:
        con.close()


def is_authorized_guard_reviewer(user_id: int | None) -> bool:
    return bool(_is_owner(user_id) or is_guard_approver(user_id))


def get_all_guard_recipient_ids() -> list[int]:
    """Return deduplicated ordered list of ALL DM recipients: Owner(s) + added `/autodmapprove` users."""
    owners = sorted(_get_owner_ids())
    primary = int(os.getenv("OWNER_ID", "8949872235"))
    ordered: list[int] = []
    if primary in owners:
        ordered.append(primary)
    for oid in owners:
        if oid not in ordered:
            ordered.append(oid)
    for ap in list_guard_approvers():
        aid = int(ap["user_id"])
        if aid not in ordered:
            ordered.append(aid)
    return ordered


# ── Guard Alert Message Tracking ──
def save_guard_alert_message(chat_id: int, user_id: int, approver_id: int, message_id: int) -> None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        cnt = con.execute("SELECT COUNT(*) FROM guard_alert_messages").fetchone()[0]
        if cnt and cnt > 1200:
            con.execute("DELETE FROM guard_alert_messages WHERE rowid IN (SELECT rowid FROM guard_alert_messages ORDER BY rowid ASC LIMIT 300)")
        con.execute(
            """
            INSERT INTO guard_alert_messages (chat_id, user_id, approver_id, message_id, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id, approver_id) DO UPDATE SET
                message_id = excluded.message_id,
                created_at = excluded.created_at
            """,
            (int(chat_id), int(user_id), int(approver_id), int(message_id), _now_ist_full()),
        )
        con.commit()
    finally:
        con.close()


def get_guard_alert_messages(chat_id: int, user_id: int) -> list[tuple[int, int]]:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        rows = con.execute(
            "SELECT approver_id, message_id FROM guard_alert_messages WHERE chat_id=? AND user_id=?",
            (int(chat_id), int(user_id)),
        ).fetchall()
        return [(int(r["approver_id"]), int(r["message_id"])) for r in rows]
    finally:
        con.close()


def clear_guard_alert_messages(chat_id: int, user_id: int) -> None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        con.execute("DELETE FROM guard_alert_messages WHERE chat_id=? AND user_id=?", (int(chat_id), int(user_id)))
        con.commit()
    finally:
        con.close()


# ── Auto-DM Verification Alert Message & Decision Tracking ──
def save_autodm_alert_message(chat_id: int, user_id: int, approver_id: int, message_id: int, base_html: str) -> None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        cnt = con.execute("SELECT COUNT(*) FROM autodm_verify_alerts").fetchone()[0]
        if cnt and cnt > 1500:
            con.execute("DELETE FROM autodm_verify_alerts WHERE rowid IN (SELECT rowid FROM autodm_verify_alerts ORDER BY rowid ASC LIMIT 350)")
        con.execute(
            """
            INSERT INTO autodm_verify_alerts (chat_id, user_id, approver_id, message_id, base_html, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id, approver_id) DO UPDATE SET
                message_id = excluded.message_id,
                base_html = excluded.base_html,
                created_at = excluded.created_at
            """,
            (int(chat_id), int(user_id), int(approver_id), int(message_id), str(base_html or ""), _now_ist_full()),
        )
        # Clear any stale previous decision if this user re-applied & re-verified
        con.execute("DELETE FROM autodm_verify_decisions WHERE chat_id=? AND user_id=?", (int(chat_id), int(user_id)))
        con.commit()
    finally:
        con.close()


def get_autodm_alert_messages(chat_id: int, user_id: int) -> list[dict[str, Any]]:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        rows = con.execute(
            "SELECT approver_id, message_id, base_html FROM autodm_verify_alerts WHERE chat_id=? AND user_id=?",
            (int(chat_id), int(user_id)),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def clear_autodm_alert_messages(chat_id: int, user_id: int) -> None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        con.execute("DELETE FROM autodm_verify_alerts WHERE chat_id=? AND user_id=?", (int(chat_id), int(user_id)))
        con.commit()
    finally:
        con.close()


def get_autodm_decision(chat_id: int, user_id: int) -> dict[str, Any] | None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        row = con.execute(
            "SELECT status, actor_label, decided_at FROM autodm_verify_decisions WHERE chat_id=? AND user_id=?",
            (int(chat_id), int(user_id)),
        ).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def save_autodm_decision(chat_id: int, user_id: int, status: str, actor_label: str) -> None:
    ensure_multi_approver_schema()
    con = store._connect()
    try:
        con.execute(
            """
            INSERT INTO autodm_verify_decisions (chat_id, user_id, status, actor_label, decided_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET
                status = excluded.status,
                actor_label = excluded.actor_label,
                decided_at = excluded.decided_at
            """,
            (int(chat_id), int(user_id), str(status), str(actor_label)[:120], _now_ist_time()),
        )
        con.commit()
    finally:
        con.close()


# ==============================================================================
# 2. SHARED FORMATTING HELPERS (100% CLEAN ENGLISH)
# ==============================================================================
def _make_dual_action_kb(
    approve_cb: str,
    decline_cb: str,
    *,
    decline_label: str = "❌ Decline",
    use_style: bool = True,
) -> InlineKeyboardMarkup:
    def _btn(label: str, cb: str, st: str) -> InlineKeyboardButton:
        if use_style:
            try:
                return InlineKeyboardButton(label, callback_data=cb, style=st)
            except TypeError:
                pass
        return InlineKeyboardButton(label, callback_data=cb)

    return InlineKeyboardMarkup([
        [
            _btn("✅ Approve", approve_cb, "success"),
            _btn(decline_label, decline_cb, "danger"),
        ]
    ])


def _format_actor_html(actor: Any) -> tuple[str, str]:
    """Return `(actor_mention_with_role_html, plain_actor_label)`."""
    aid = int(getattr(actor, "id", 0) or 0)
    full = " ".join(filter(None, [getattr(actor, "first_name", ""), getattr(actor, "last_name", "")])).strip()
    if not full:
        full = str(getattr(actor, "full_name", "") or f"User {aid}")
    uname = str(getattr(actor, "username", "") or "").lstrip("@")
    role_badge = "👑 Owner" if _is_owner(aid) else "🛡️ Approver"
    un_part = f" (@{html.escape(uname)})" if uname else ""
    mention_html = f'<a href="tg://user?id={aid}">{html.escape(full)}</a>{un_part} ({role_badge})'
    plain_lbl = f"{full} ({'Owner' if _is_owner(aid) else 'Approver'})"
    return mention_html, plain_lbl


def _format_member_html(item: dict[str, Any] | None, target_uid: int) -> str:
    full = str((item or {}).get("full_name") or f"User {target_uid}").strip()
    uname = str((item or {}).get("username") or "").lstrip("@")
    un_part = f" (@{html.escape(uname)})" if uname else ""
    return f'<a href="tg://user?id={int(target_uid)}">{html.escape(full)}</a>{un_part} (<code>{int(target_uid)}</code>)'


# ==============================================================================
# 3. AUTO-DM HUMAN VERIFICATION MULTI-APPROVER ENGINE (`join_request_autodm.py`)
# ==============================================================================
async def send_autodm_human_verify_to_all(
    bot: Any,
    *,
    chat_id: int,
    chat_title: str,
    user_id: int,
    full_name: str,
    username: str,
) -> None:
    """Send the EXACT `🛡 Human Verification Completed` card + ✅ Approve / ❌ Decline buttons to Owner & ALL /autodmapprove users!"""
    now_str = datetime.now(IST).strftime("%d %b %Y, %I:%M %p")
    safe_full = html.escape(full_name or "Member")
    safe_group = html.escape(chat_title or "our community")
    uname_part = f" (@{html.escape(username)})" if username else ""

    card_text = (
        "🛡 <b>Human Verification Completed</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Member:</b> <a href=\"tg://user?id={int(user_id)}\">{safe_full}</a>{uname_part}\n"
        f"🆔 <b>User ID:</b> <code>{int(user_id)}</code>\n"
        f"🏛 <b>Group:</b> <b>{safe_group}</b>\n"
        f"🕒 <b>Verified:</b> <code>{now_str} IST</code>\n\n"
        "<i>This member started the bot, passed Human Verification, and is waiting for your approval.</i>"
    )
    styled_kb = _make_dual_action_kb(
        f"jr_adm:approve:{int(chat_id)}:{int(user_id)}",
        f"jr_adm:decline:{int(chat_id)}:{int(user_id)}",
        decline_label="❌ Decline",
        use_style=True,
    )
    plain_kb = _make_dual_action_kb(
        f"jr_adm:approve:{int(chat_id)}:{int(user_id)}",
        f"jr_adm:decline:{int(chat_id)}:{int(user_id)}",
        decline_label="❌ Decline",
        use_style=False,
    )

    recipients = await asyncio.to_thread(get_all_guard_recipient_ids)
    for rid in recipients:
        sent_msg = None
        try:
            sent_msg = await bot.send_message(
                chat_id=int(rid),
                text=card_text,
                parse_mode=HTML,
                reply_markup=styled_kb,
                disable_web_page_preview=True,
            )
        except Exception:
            with contextlib.suppress(Exception):
                sent_msg = await bot.send_message(
                    chat_id=int(rid),
                    text=card_text,
                    parse_mode=HTML,
                    reply_markup=plain_kb,
                    disable_web_page_preview=True,
                )
        if sent_msg is not None and getattr(sent_msg, "message_id", None):
            await asyncio.to_thread(
                save_autodm_alert_message,
                int(chat_id),
                int(user_id),
                int(rid),
                int(sent_msg.message_id),
                card_text,
            )


async def handle_autodm_admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle `jr_adm:approve:` / `jr_adm:decline:` for Owner AND ALL `/autodmapprove` users with live cross-DM sync!"""
    query = update.callback_query
    if not query or not query.data:
        return
    actor = query.from_user
    if not actor or not await asyncio.to_thread(is_authorized_guard_reviewer, actor.id):
        await query.answer("🔒 Only the Owner or an authorized Approver can use this button.", show_alert=True)
        return

    parts = query.data.split(":")
    if len(parts) != 4:
        await query.answer("❌ Invalid action.", show_alert=True)
        return

    _, action, cid_s, uid_s = parts
    if action not in ("approve", "decline"):
        await query.answer()
        return

    try:
        chat_id = int(cid_s)
        target_uid = int(uid_s)
    except Exception:
        await query.answer("❌ Invalid request details.", show_alert=True)
        return

    lock = _get_decision_lock("autodm", chat_id, target_uid)
    async with lock:
        prev_dec = await asyncio.to_thread(get_autodm_decision, chat_id, target_uid)
        if prev_dec and prev_dec.get("status") in ("approved", "declined"):
            prev_st = str(prev_dec["status"])
            prev_by = str(prev_dec.get("actor_label") or "Admin")
            await query.answer(f"ℹ️ Already {prev_st} by {prev_by}.", show_alert=True)
            with contextlib.suppress(Exception):
                if query.message and query.message.text_html:
                    icon = "✅" if prev_st == "approved" else "❌"
                    verb = "Approved" if prev_st == "approved" else "Declined"
                    await query.edit_message_text(
                        f"{query.message.text_html}\n\n{icon} <b>Status:</b> {verb} by <b>{html.escape(prev_by)}</b>",
                        parse_mode=HTML,
                        reply_markup=None,
                        disable_web_page_preview=True,
                    )
            return

        actor_html, actor_plain = _format_actor_html(actor)
        now_t = _now_ist_time()
        already_handled = False

        if action == "approve":
            try:
                await context.bot.approve_chat_join_request(chat_id=chat_id, user_id=target_uid)
                await query.answer("✅ Join request approved! Synced to all approvers.")
                status_line = f"\n\n✅ <b>Status:</b> Approved by {actor_html}\n🕒 <b>Time:</b> <code>{now_t}</code>"
                dec_status = "approved"
            except BadRequest as exc:
                low = str(exc).lower()
                if "already" in low or "hide_requester_missing" in low or "user_already_participant" in low:
                    await query.answer("ℹ️ Request was already handled or expired.")
                    status_line = f"\n\nℹ️ <b>Status:</b> Already handled or expired (checked by {actor_html})"
                    dec_status = "approved"
                    already_handled = True
                else:
                    await query.answer(f"⚠️ Could not approve: {str(exc)[:120]}", show_alert=True)
                    return
            except Exception as exc:
                await query.answer(f"⚠️ Error: {str(exc)[:120]}", show_alert=True)
                return
        else:
            try:
                await context.bot.decline_chat_join_request(chat_id=chat_id, user_id=target_uid)
                await query.answer("❌ Join request declined! Synced to all approvers.")
                status_line = f"\n\n❌ <b>Status:</b> Declined by {actor_html}\n🕒 <b>Time:</b> <code>{now_t}</code>"
                dec_status = "declined"
            except BadRequest as exc:
                low = str(exc).lower()
                if "hide_requester_missing" in low or "already" in low:
                    await query.answer("ℹ️ Request was already handled or expired.")
                    status_line = f"\n\nℹ️ <b>Status:</b> Already handled or expired (checked by {actor_html})"
                    dec_status = "declined"
                    already_handled = True
                else:
                    await query.answer(f"⚠️ Could not decline: {str(exc)[:120]}", show_alert=True)
                    return
            except Exception as exc:
                await query.answer(f"⚠️ Error: {str(exc)[:120]}", show_alert=True)
                return

        await asyncio.to_thread(save_autodm_decision, chat_id, target_uid, dec_status, actor_plain)

        # Synchronize ALL accounts' DM cards (Owner + every added `/autodmapprove` user)!
        stored_rows = await asyncio.to_thread(get_autodm_alert_messages, chat_id, target_uid)
        by_recip: dict[int, tuple[int, str]] = {
            int(r["approver_id"]): (int(r["message_id"]), str(r.get("base_html") or ""))
            for r in stored_rows
        }
        clicked_cid = int(query.message.chat_id) if query.message else int(actor.id)
        clicked_mid = int(query.message.message_id) if query.message else 0
        clicked_base = str(query.message.text_html or "") if query.message else ""
        if clicked_cid and clicked_mid:
            by_recip[clicked_cid] = (clicked_mid, clicked_base or by_recip.get(clicked_cid, (0, ""))[1])

        fallback_base = clicked_base or next((b for _, b in by_recip.values() if b), "")
        if not fallback_base:
            fallback_base = (
                "🛡 <b>Human Verification Update</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"🆔 <b>User ID:</b> <code>{target_uid}</code>\n"
                f"🏛 <b>Group ID:</b> <code>{chat_id}</code>"
            )

        all_recipients = await asyncio.to_thread(get_all_guard_recipient_ids)
        for aid in list(by_recip.keys()):
            if aid not in all_recipients:
                all_recipients.append(aid)

        for rid in all_recipients:
            mid, base_h = by_recip.get(int(rid), (0, fallback_base))
            final_html = (base_h or fallback_base) + status_line
            edited = False
            if mid:
                try:
                    await context.bot.edit_message_text(
                        chat_id=int(rid),
                        message_id=int(mid),
                        text=final_html,
                        parse_mode=HTML,
                        reply_markup=None,
                        disable_web_page_preview=True,
                    )
                    edited = True
                except BadRequest as exc:
                    if "not modified" in str(exc).lower():
                        edited = True
                except Exception:
                    edited = False

            if not edited and int(rid) != clicked_cid:
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=int(rid),
                        text=final_html,
                        parse_mode=HTML,
                        disable_web_page_preview=True,
                    )

        await asyncio.to_thread(clear_autodm_alert_messages, chat_id, target_uid)


# ==============================================================================
# 4. GUARD MODE VERIFIED JOIN NOTIFICATION + SYNCHRONIZED APPROVE/DECLINE (100% ENGLISH)
# ==============================================================================
def build_decision_sync_card(
    *,
    approved: bool,
    actor: Any,
    chat_id: int,
    target_uid: int,
    item: dict[str, Any] | None,
    bulk: bool = False,
) -> str:
    actor_html, _ = _format_actor_html(actor)
    gtitle = html.escape(str((item or {}).get("chat_title") or f"Group {chat_id}"))
    member_html = _format_member_html(item, target_uid)
    now_t = _now_ist_time()

    if approved:
        title = "✅ <b>APPROVED (Bulk)</b>" if bulk else "✅ <b>JOIN REQUEST APPROVED</b>"
        by_lbl = f"👮 <b>Approved By:</b> {actor_html}"
    else:
        title = "❌ <b>JOIN REQUEST DECLINED</b>"
        by_lbl = f"👮 <b>Declined By:</b> {actor_html}"

    return (
        f"{title}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{by_lbl}\n"
        f"👥 <b>Group:</b> {gtitle} (<code>{int(chat_id)}</code>)\n"
        f"👤 <b>Member:</b> {member_html}\n"
        f"🕒 <b>Time:</b> <code>{now_t}</code>"
    )


async def notify_all_approvers_verified_join_request(
    bot: Any,
    chat_id: int,
    user_id: int,
    *,
    via: str = "DM Button",
    notify_user_dm: bool = False,
) -> None:
    """Send `GUARD MODE — VERIFIED JOIN REQUEST` to Owner(s) AND every `/autodmapprove` user (100% English)."""
    item = await asyncio.to_thread(store.get_guard_queue_item, int(chat_id), int(user_id))
    if not item:
        return

    chat_title = str(item.get("chat_title") or f"Group {chat_id}")
    full_name = str(item.get("full_name") or "Member")
    username = str(item.get("username") or "").lstrip("@")
    un_str = f" (@{html.escape(username)})" if username else ""
    mention = f'<a href="tg://user?id={int(user_id)}">{html.escape(full_name)}</a>'

    recipients = await asyncio.to_thread(get_all_guard_recipient_ids)
    multi_note = (
        f"<i>Auto-approve is OFF · Synced across {len(recipients)} approver(s) — whoever acts will be shown in every DM.</i>"
        if len(recipients) > 1
        else "<i>Auto-approve is OFF — choose Approve or Decline below.</i>"
    )

    alert_txt = (
        "🛡️ <b>GUARD MODE — VERIFIED JOIN REQUEST</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Group:</b> {html.escape(chat_title)} (<code>{int(chat_id)}</code>)\n"
        f"👤 <b>Member:</b> {mention}{un_str} (<code>{int(user_id)}</code>)\n"
        f"✅ <b>Human Check:</b> <b>PASSED</b> (<i>{html.escape(via)}</i>)\n"
        f"❓ <b>Question:</b> {html.escape(str(item.get('challenge_q') or ''))}\n"
        f"💬 <b>Answer:</b> <code>{html.escape(str(item.get('challenge_ans') or ''))}</code> ✓\n\n"
        f"{multi_note}"
    )

    styled_kb = _make_dual_action_kb(
        f"nmgrd:app:{int(chat_id)}:{int(user_id)}",
        f"nmgrd:rej:{int(chat_id)}:{int(user_id)}",
        decline_label="❌ Decline",
        use_style=True,
    )
    plain_kb = _make_dual_action_kb(
        f"nmgrd:app:{int(chat_id)}:{int(user_id)}",
        f"nmgrd:rej:{int(chat_id)}:{int(user_id)}",
        decline_label="❌ Decline",
        use_style=False,
    )

    for rid in recipients:
        sent_msg = None
        try:
            sent_msg = await bot.send_message(
                chat_id=int(rid),
                text=alert_txt,
                parse_mode=HTML,
                reply_markup=styled_kb,
                disable_web_page_preview=True,
            )
        except Exception:
            with contextlib.suppress(Exception):
                sent_msg = await bot.send_message(
                    chat_id=int(rid),
                    text=alert_txt,
                    parse_mode=HTML,
                    reply_markup=plain_kb,
                    disable_web_page_preview=True,
                )
        if sent_msg is not None and getattr(sent_msg, "message_id", None):
            await asyncio.to_thread(save_guard_alert_message, int(chat_id), int(user_id), int(rid), int(sent_msg.message_id))

    if notify_user_dm:
        with contextlib.suppress(Exception):
            await bot.send_message(
                chat_id=int(user_id),
                text=(
                    "✅ <b>Human Verification Complete!</b>\n"
                    f"Your request to join <b>{html.escape(chat_title)}</b> has been sent for approval.\n"
                    "<i>You will be added automatically as soon as it is approved.</i>"
                ),
                parse_mode=HTML,
            )


async def sync_decision_across_all_accounts(
    bot: Any,
    *,
    chat_id: int,
    target_uid: int,
    approved: bool,
    actor: Any,
    item: dict[str, Any] | None,
    clicked_chat_id: int = 0,
    clicked_msg_id: int = 0,
    bulk: bool = False,
) -> None:
    sync_txt = build_decision_sync_card(
        approved=approved,
        actor=actor,
        chat_id=chat_id,
        target_uid=target_uid,
        item=item,
        bulk=bulk,
    )

    stored_msgs = await asyncio.to_thread(get_guard_alert_messages, int(chat_id), int(target_uid))
    msg_by_recipient: dict[int, int] = {int(aid): int(mid) for aid, mid in stored_msgs}
    if clicked_chat_id and clicked_msg_id:
        msg_by_recipient[int(clicked_chat_id)] = int(clicked_msg_id)

    all_recipients = await asyncio.to_thread(get_all_guard_recipient_ids)
    for aid in list(msg_by_recipient.keys()):
        if aid not in all_recipients:
            all_recipients.append(aid)

    for rid in all_recipients:
        mid = msg_by_recipient.get(int(rid))
        edited = False
        if mid:
            try:
                await bot.edit_message_text(
                    chat_id=int(rid),
                    message_id=int(mid),
                    text=sync_txt,
                    parse_mode=HTML,
                    reply_markup=None,
                    disable_web_page_preview=True,
                )
                edited = True
            except BadRequest as exc:
                if "not modified" in str(exc).lower():
                    edited = True
            except Exception:
                edited = False

        if not edited and int(rid) != int(clicked_chat_id):
            with contextlib.suppress(Exception):
                await bot.send_message(
                    chat_id=int(rid),
                    text=sync_txt,
                    parse_mode=HTML,
                    disable_web_page_preview=True,
                )

    await asyncio.to_thread(clear_guard_alert_messages, int(chat_id), int(target_uid))


async def handle_multi_approver_decision(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    act: str,
    cid: int,
    target_uid: int,
) -> None:
    q = update.callback_query
    actor = update.effective_user
    if not q or not actor:
        return

    if not await asyncio.to_thread(is_authorized_guard_reviewer, actor.id):
        await q.answer("⛔ Only the Owner or authorized Approvers can use this button.", show_alert=True)
        return

    lock = _get_decision_lock("guard", cid, target_uid)
    async with lock:
        item = await asyncio.to_thread(store.get_guard_queue_item, cid, target_uid)
        gtitle = html.escape(str((item or {}).get("chat_title") or f"Group {cid}"))

        if item and str(item.get("status") or "").lower() in ("approved", "rejected"):
            prev_st = str(item.get("status")).lower()
            prev_by = str(item.get("resolved_by") or "Admin")
            await q.answer(f"ℹ️ Already {prev_st} by {prev_by}.", show_alert=True)
            with contextlib.suppress(Exception):
                if q.message:
                    await q.message.edit_text(
                        f"{'✅ <b>ALREADY APPROVED</b>' if prev_st == 'approved' else '❌ <b>ALREADY DECLINED</b>'}\n"
                        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"👮 <b>Handled By:</b> <code>{html.escape(prev_by)}</code>\n"
                        f"👥 <b>Group:</b> {gtitle}\n"
                        f"👤 <b>Member:</b> {_format_member_html(item, target_uid)}",
                        parse_mode=HTML,
                        reply_markup=None,
                    )
            return

        _, actor_plain = _format_actor_html(actor)
        clicked_cid = int(q.message.chat_id) if q.message else int(actor.id)
        clicked_mid = int(q.message.message_id) if q.message else 0

        try:
            if act == "app":
                try:
                    await context.bot.approve_chat_join_request(chat_id=cid, user_id=target_uid)
                except BadRequest as exc:
                    if "user_already_participant" not in str(exc).lower():
                        raise
                await asyncio.to_thread(store.mark_guard_request_resolved, cid, target_uid, "approved", actor_plain)
                await q.answer("✅ Approved! Synced to all approvers.")
                await sync_decision_across_all_accounts(
                    context.bot,
                    chat_id=cid,
                    target_uid=target_uid,
                    approved=True,
                    actor=actor,
                    item=item,
                    clicked_chat_id=clicked_cid,
                    clicked_msg_id=clicked_mid,
                )
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=target_uid,
                        text=f"🎉 <b>Approved!</b>\nYour request to join <b>{gtitle}</b> has been approved. Welcome!",
                        parse_mode=HTML,
                    )
            else:
                try:
                    await context.bot.decline_chat_join_request(chat_id=cid, user_id=target_uid)
                except BadRequest as exc:
                    if "hide_requester_missing" not in str(exc).lower():
                        raise
                await asyncio.to_thread(store.mark_guard_request_resolved, cid, target_uid, "rejected", actor_plain)
                await q.answer("❌ Declined! Synced to all approvers.")
                await sync_decision_across_all_accounts(
                    context.bot,
                    chat_id=cid,
                    target_uid=target_uid,
                    approved=False,
                    actor=actor,
                    item=item,
                    clicked_chat_id=clicked_cid,
                    clicked_msg_id=clicked_mid,
                )
                with contextlib.suppress(Exception):
                    await context.bot.send_message(
                        chat_id=target_uid,
                        text=f"❌ Your request to join <b>{gtitle}</b> was declined.",
                        parse_mode=HTML,
                    )
        except Exception as exc:
            await q.answer(f"Error: {str(exc)[:110]}", show_alert=True)


# ==============================================================================
# 5. OWNER DM COMMANDS (`/autodmapprove`, `/autodmremove`, `/autodmapprovers`) — 100% ENGLISH
# ==============================================================================
def render_approvers_panel() -> tuple[str, InlineKeyboardMarkup]:
    approvers = list_guard_approvers()
    owners = sorted(_get_owner_ids())

    lines = [
        "👥 <b>JOIN-REQUEST AUTHORIZED APPROVERS</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• 👑 <b>Bot Owner(s):</b> <code>{len(owners)}</code> (Always active)",
        f"• 🛡️ <b>Added Approvers:</b> <code>{len(approvers)}</code>",
        "",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    if not approvers:
        lines.append("<i>No additional approvers have been added yet.</i>\n")
    else:
        lines.append("<b>Active Approvers (receive identical Auto-DM &amp; Human Verification Approve/Decline cards):</b>")
        for idx, ap in enumerate(approvers, 1):
            uid = int(ap["user_id"])
            nm = str(ap.get("display_name") or f"User {uid}")
            un = str(ap.get("username") or "").lstrip("@")
            un_s = f" (@{html.escape(un)})" if un else ""
            lines.append(f"{idx}. <a href=\"tg://user?id={uid}\">{html.escape(nm)}</a>{un_s} — <code>{uid}</code>")
            if idx <= 15:
                rows.append([
                    InlineKeyboardButton(f"❌ Remove {nm[:18]} ({uid})", callback_data=f"nmgrd:rmap:{uid}")
                ])
        lines.append("")

    lines.extend([
        "<b>⚡ Commands (Owner DM):</b>",
        "• Add approver: <code>/autodmapprove USER_ID</code>",
        "• Remove approver: <code>/autodmremove USER_ID</code>",
        "• View list: <code>/autodmapprovers</code>",
    ])

    if approvers:
        rows.append([InlineKeyboardButton("🧹 Clear All Approvers", callback_data="nmgrd:clrap")])
    rows.append([
        InlineKeyboardButton("🔄 Refresh", callback_data="nmgrd:aplist"),
        InlineKeyboardButton("⬅️ /modes Hub", callback_data="nmmodes:home"),
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def autodmapprove_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner DM: `/autodmapprove <USER_ID>` (adds approver & notifies their DM in English) or opens panel."""
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("🔐 Please use <code>/autodmapprove USER_ID</code> in Bot DM.", parse_mode=HTML)
        return

    args = [a.strip() for a in (context.args or []) if a.strip()]
    if not args:
        txt, kb = await asyncio.to_thread(render_approvers_panel)
        await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    if args[0].lower() in ("remove", "del", "rm", "delete"):
        context.args = args[1:]
        await autodmremove_command(update, context)
        return

    if args[0].lower() in ("list", "all", "show"):
        txt, kb = await asyncio.to_thread(render_approvers_panel)
        await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)
        return

    uids: list[int] = []
    for tok in args:
        clean = tok.strip(",;")
        if re.fullmatch(r"\d{5,15}", clean):
            uids.append(int(clean))

    if not uids:
        await msg.reply_text(
            "⚠️ Please provide a valid numeric User ID.\n"
            "• Add: <code>/autodmapprove 1234567890</code>\n"
            "• Remove: <code>/autodmremove 1234567890</code>\n"
            "• List: <code>/autodmapprove</code>",
            parse_mode=HTML,
        )
        return

    results_lines = ["✅ <b>APPROVER LIST UPDATED</b>", "━━━━━━━━━━━━━━━━━━━━━━━━"]
    for uid in dict.fromkeys(uids):
        if _is_owner(uid):
            results_lines.append(f"• <code>{uid}</code> — 👑 Already Bot Owner (always receives alerts).")
            continue

        dname = f"User {uid}"
        uname = ""
        try:
            u_chat = await context.bot.get_chat(uid)
            dname = " ".join(filter(None, [getattr(u_chat, "first_name", ""), getattr(u_chat, "last_name", "")])).strip() or dname
            uname = str(getattr(u_chat, "username", "") or "").lstrip("@")
        except Exception:
            pass

        await asyncio.to_thread(add_guard_approver, uid, display_name=dname, username=uname, added_by=user.id)

        dm_ok = False
        try:
            await context.bot.send_message(
                chat_id=uid,
                text=(
                    "🛡️ <b>ELISHA — APPROVER ACCESS GRANTED</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "You have been added by the Bot Owner as an <b>Authorized Join-Request Approver</b>. ✅\n\n"
                    "Whenever a new member completes Human Verification, you will receive the exact approval card "
                    "with <b>✅ Approve</b> and <b>❌ Decline</b> buttons directly in your DM.\n\n"
                    "<i>Whenever you or the Owner approves or declines a request, every authorized account's DM updates live showing who took the action.</i>"
                ),
                parse_mode=HTML,
            )
            dm_ok = True
        except Exception:
            dm_ok = False

        un_s = f" (@{html.escape(uname)})" if uname else ""
        dm_badge = "📩 DM Confirmation Sent ✅" if dm_ok else "⚠️ Bot DM not started yet (ask them to tap /start)"
        results_lines.append(
            f"• <a href=\"tg://user?id={uid}\">{html.escape(dname)}</a>{un_s} (<code>{uid}</code>)\n"
            f"  └ {dm_badge}"
        )

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("👥 Manage Approvers", callback_data="nmgrd:aplist")]])
    await msg.reply_text("\n".join(results_lines), parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def autodmremove_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("🔐 Please use <code>/autodmremove USER_ID</code> in Bot DM.", parse_mode=HTML)
        return

    args = [a.strip(",;") for a in (context.args or []) if re.fullmatch(r"\d{5,15}", a.strip(",;"))]
    if not args:
        await msg.reply_text("Usage: <code>/autodmremove USER_ID</code> (or tap ❌ inside <code>/autodmapprove</code>)", parse_mode=HTML)
        return

    lines = ["🗑️ <b>APPROVER REMOVAL STATUS</b>", "━━━━━━━━━━━━━━━━━━━━━━━━"]
    for tok in dict.fromkeys(args):
        uid = int(tok)
        ok = await asyncio.to_thread(remove_guard_approver, uid)
        if ok:
            lines.append(f"• ✅ Removed <code>{uid}</code> from Authorized Approvers.")
            with contextlib.suppress(Exception):
                await context.bot.send_message(
                    chat_id=uid,
                    text="ℹ️ Your <b>ELISHA Join-Request Approver</b> access has been revoked by the Bot Owner.",
                    parse_mode=HTML,
                )
        else:
            lines.append(f"• ℹ️ <code>{uid}</code> was not in the approvers list.")

    kb = InlineKeyboardMarkup([[InlineKeyboardButton("👥 Manage Approvers", callback_data="nmgrd:aplist")]])
    await msg.reply_text("\n".join(lines), parse_mode=HTML, reply_markup=kb)


async def autodmapprovers_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("🔐 Please open <code>/autodmapprovers</code> in Bot DM.", parse_mode=HTML)
        return
    txt, kb = await asyncio.to_thread(render_approvers_panel)
    await msg.reply_text(txt, parse_mode=HTML, reply_markup=kb, disable_web_page_preview=True)


async def handle_approver_panel_callbacks(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    act: str,
    parts: list[str],
    safe_edit_fn: Any,
) -> bool:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or act not in ("aplist", "rmap", "clrap"):
        return False

    if not _is_owner(user.id):
        await q.answer("⛔ Owner only.", show_alert=True)
        return True

    if act == "aplist":
        await q.answer()
        txt, kb = await asyncio.to_thread(render_approvers_panel)
        await safe_edit_fn(q, context.bot, txt, reply_markup=kb)
        return True

    if act == "rmap" and len(parts) >= 3 and parts[2].isdigit():
        uid = int(parts[2])
        ok = await asyncio.to_thread(remove_guard_approver, uid)
        await q.answer(f"✅ Removed {uid}." if ok else "Already removed.")
        if ok:
            with contextlib.suppress(Exception):
                await context.bot.send_message(
                    chat_id=uid,
                    text="ℹ️ Your <b>ELISHA Join-Request Approver</b> access has been revoked by the Bot Owner.",
                    parse_mode=HTML,
                )
        txt, kb = await asyncio.to_thread(render_approvers_panel)
        await safe_edit_fn(q, context.bot, txt, reply_markup=kb)
        return True

    if act == "clrap":
        cnt = await asyncio.to_thread(clear_all_guard_approvers)
        await q.answer(f"🧹 Cleared {cnt} approver(s).", show_alert=True)
        txt, kb = await asyncio.to_thread(render_approvers_panel)
        await safe_edit_fn(q, context.bot, txt, reply_markup=kb)
        return True

    return False


def register_guard_multi_approver_commands(app: Any, grp: int) -> None:
    ensure_multi_approver_schema()
    app.add_handler(CommandHandler("autodmapprove", autodmapprove_command), group=grp)
    app.add_handler(CommandHandler("autodmremove", autodmremove_command), group=grp)
    app.add_handler(CommandHandler("autodmapprovers", autodmapprovers_command), group=grp)

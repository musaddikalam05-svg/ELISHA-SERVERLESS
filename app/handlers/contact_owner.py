"""Owner-mediated, one-message contact requests with optional Telegram Stars."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)

OWNER_ID = 8949872235
STATE_FILE = Path(__file__).resolve().parents[2] / "data" / "contact_owner_requests.json"
_STATE_LOCK = asyncio.Lock()
DELETE_AFTER_SECONDS = 300


def _now():
    return datetime.now(timezone.utc).isoformat()


async def _load_state():
    try:
        raw = await asyncio.to_thread(STATE_FILE.read_text, encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, dict):
            data.setdefault("requests", {})
            data.setdefault("permissions", {})
            data.setdefault("deletions", {})
            return data
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        pass
    return {"requests": {}, "permissions": {}, "deletions": {}}


async def _save_state(data):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".json.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    await asyncio.to_thread(tmp.write_text, payload, encoding="utf-8")
    await asyncio.to_thread(tmp.replace, STATE_FILE)


def _user_details(user):
    name = escape(user.full_name or "Unknown")
    username = f"@{escape(user.username)}" if user.username else "Not set"
    return (
        f"👤 Name: <a href=\"tg://user?id={user.id}\">{name}</a>\n"
        f"🆔 ID: <code>{user.id}</code>\n"
        f"🔗 Username: {username}"
    )


async def _notify_owner(context, request_id, user, method):
    text = (
        "📩 <b>CONTACT OWNER REQUEST</b>\n\n"
        f"{_user_details(user)}\n"
        f"\n💳 Method: <b>{escape(method)}</b>\n"
        "Choose whether to allow one message:"
    )
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Allow Once", callback_data=f"co:decision:allow:{request_id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"co:decision:reject:{request_id}"),
        ]
    ])
    await context.bot.send_message(
        chat_id=OWNER_ID,
        text=text,
        parse_mode="HTML",
        reply_markup=keyboard,
        disable_web_page_preview=True,
    )


async def contact_owner_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🆓 Request Permission (Free)", callback_data="co:free")],
        [InlineKeyboardButton("⭐ Send 1 Star", callback_data="co:star")],
        [InlineKeyboardButton("❌ Cancel", callback_data="co:cancel")],
    ])
    await query.message.reply_text(
        "👑 <b>Contact Owner</b>\n\n"
        "Choose a free permission request or send 1 Telegram Star.\n"
        "Both options require owner approval. Approval allows exactly one message.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def contact_owner_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    await query.answer("Contact request cancelled.")
    try:
        await query.message.edit_text("❎ <b>Contact Owner request cancelled.</b>", parse_mode="HTML")
    except Exception as exc:
        print(f"CONTACT_OWNER_CANCEL_EDIT_ERROR: {type(exc).__name__}: {exc}")


async def contact_owner_request_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    user = query.from_user
    if _elisha_is_owner(user.id):
        await query.answer("You are the bot owner.", show_alert=True)
        return

    action = query.data.split(":", 1)[1]
    async with _STATE_LOCK:
        state = await _load_state()
        existing = next((
            item for item in state["requests"].values()
            if item.get("user_id") == user.id and item.get("status") in ("pending", "awaiting_payment")
        ), None)
        if existing:
            await query.answer("Your request is already pending.", show_alert=True)
            return

        request_id = uuid.uuid4().hex[:12]
        state["requests"][request_id] = {
            "request_id": request_id,
            "user_id": user.id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "username": user.username,
            "method": "Free request" if action == "free" else "1 Telegram Star",
            "status": "pending" if action == "free" else "awaiting_payment",
            "created_at": _now(),
        }
        await _save_state(state)

    if action == "free":
        try:
            await _notify_owner(context, request_id, user, "Free request")
        except Exception as exc:
            async with _STATE_LOCK:
                state = await _load_state()
                if request_id in state["requests"]:
                    state["requests"][request_id]["status"] = "notify_failed"
                    await _save_state(state)
            await query.answer("Could not notify the owner. Please try later.", show_alert=True)
            print(f"CONTACT_OWNER_NOTIFY_ERROR: {type(exc).__name__}: {exc}")
            return
        await query.answer("Request sent to the owner.")
        await query.message.reply_text("✅ Your free request has been sent. Wait for the owner's decision.")
        return

    try:
        await context.bot.send_invoice(
            chat_id=user.id,
            title="Contact Owner Request",
            description="Request permission to send one message to the bot owner. Approval is still required.",
            payload=f"contact_owner_star:{request_id}",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice("Contact request", 1)],
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("Pay ⭐ 1", pay=True)],
                [InlineKeyboardButton("❌ Cancel", callback_data=f"co:cancel_payment:{request_id}")],
            ]),
        )
        await query.answer("Star payment invoice sent.")
    except Exception as exc:
        async with _STATE_LOCK:
            state = await _load_state()
            state["requests"].pop(request_id, None)
            await _save_state(state)
        await query.answer("Could not create the Stars invoice. Try again later.", show_alert=True)
        print(f"CONTACT_OWNER_INVOICE_ERROR: {type(exc).__name__}: {exc}")


async def contact_owner_cancel_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    try:
        request_id = query.data.split(":", 2)[2]
    except (AttributeError, IndexError):
        await query.answer("Invalid cancellation request.", show_alert=True)
        return

    async with _STATE_LOCK:
        state = await _load_state()
        item = state["requests"].get(request_id)
        if not item or item.get("user_id") != query.from_user.id:
            await query.answer("This invoice does not belong to you.", show_alert=True)
            return
        if item.get("status") != "awaiting_payment":
            await query.answer("This payment request is no longer active.", show_alert=True)
            return
        item["status"] = "cancelled"
        item["cancelled_at"] = _now()
        await _save_state(state)

    await query.answer("Payment request cancelled.")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception as exc:
        print(f"CONTACT_OWNER_INVOICE_CANCEL_EDIT_ERROR: {type(exc).__name__}: {exc}")
    try:
        await query.message.reply_text("❌ Your 1 Star contact request was cancelled. No payment was taken.")
    except Exception as exc:
        print(f"CONTACT_OWNER_INVOICE_CANCEL_NOTICE_ERROR: {type(exc).__name__}: {exc}")


async def contact_owner_precheckout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    if query is None:
        return
    payload = query.invoice_payload or ""
    request_id = payload.removeprefix("contact_owner_star:") if payload.startswith("contact_owner_star:") else ""
    async with _STATE_LOCK:
        state = await _load_state()
        item = state["requests"].get(request_id)
        valid = bool(
            item
            and item.get("status") == "awaiting_payment"
            and item.get("user_id") == query.from_user.id
            and query.currency == "XTR"
            and query.total_amount == 1
        )
    if valid:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="This contact request invoice is invalid or expired.")


async def contact_owner_successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    payment = getattr(message, "successful_payment", None) if message else None
    if not payment or not user:
        return
    payload = payment.invoice_payload or ""
    if not payload.startswith("contact_owner_star:"):
        return
    request_id = payload.split(":", 1)[1]
    async with _STATE_LOCK:
        state = await _load_state()
        item = state["requests"].get(request_id)
        if not item or item.get("user_id") != user.id or item.get("status") != "awaiting_payment":
            return
        if payment.currency != "XTR" or payment.total_amount != 1:
            return
        item["status"] = "pending"
        item["paid"] = True
        item["telegram_payment_charge_id"] = payment.telegram_payment_charge_id
        item["paid_at"] = _now()
        await _save_state(state)
    try:
        await _notify_owner(context, request_id, user, "1 Telegram Star paid")
        await message.reply_text("⭐ Payment received. Your request is now with the owner for approval.")
    except Exception as exc:
        print(f"CONTACT_OWNER_PAID_NOTIFY_ERROR: {type(exc).__name__}: {exc}")
        await message.reply_text("⭐ Payment received, but owner notification failed. Please contact bot support.")


async def contact_owner_decision_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    if (not _elisha_is_owner(query.from_user.id)):
        await query.answer("Only the bot owner can decide this request.", show_alert=True)
        return
    try:
        _, _, decision, request_id = query.data.split(":", 3)
    except ValueError:
        await query.answer("Invalid request.", show_alert=True)
        return

    refund_charge_id = None
    async with _STATE_LOCK:
        state = await _load_state()
        item = state["requests"].get(request_id)
        if not item or item.get("status") != "pending":
            await query.answer("This request is no longer pending.", show_alert=True)
            return
        if decision == "allow":
            item["status"] = "approved"
            state["permissions"][str(item["user_id"])] = {
                "request_id": request_id,
                "granted_at": _now(),
                "used": False,
                "processing": False,
            }
        elif decision == "reject":
            item["status"] = "rejected"
            refund_charge_id = item.get("telegram_payment_charge_id") if item.get("paid") else None
        else:
            await query.answer("Invalid decision.", show_alert=True)
            return
        await _save_state(state)
        target_user_id = item["user_id"]

    await query.answer("Permission granted." if decision == "allow" else "Request rejected.")
    refund_succeeded = False
    if decision == "reject" and refund_charge_id:
        try:
            await context.bot.refund_star_payment(
                user_id=target_user_id,
                telegram_payment_charge_id=refund_charge_id,
            )
            refund_succeeded = True
        except Exception as exc:
            print(f"CONTACT_OWNER_STAR_REFUND_ERROR: {type(exc).__name__}: {exc}")

    try:
        if decision == "allow":
            await context.bot.send_message(
                chat_id=target_user_id,
                text="✅ Owner approved your request. Send exactly one message to this bot now. It will be delivered to the owner and deleted from both chats after 5 minutes.",
            )
        else:
            rejection_text = "❌ Your contact request was rejected by the owner."
            if refund_charge_id:
                rejection_text += (
                    " Your 1 Star was refunded."
                    if refund_succeeded
                    else " Your Star refund could not be completed automatically; please use /paysupport."
                )
            await context.bot.send_message(chat_id=target_user_id, text=rejection_text)
    except Exception as exc:
        print(f"CONTACT_OWNER_DECISION_NOTIFY_ERROR: {type(exc).__name__}: {exc}")
    try:
        await query.edit_message_reply_markup(reply_markup=None)
    except Exception:
        pass


async def _run_deletion_record(application, deletion_id, record):
    delay = max(0, float(record.get("delete_at", time.time())) - time.time())
    await asyncio.sleep(delay)
    for target in record.get("targets", []):
        try:
            await application.bot.delete_message(
                chat_id=target["chat_id"],
                message_id=target["message_id"],
            )
        except Exception as exc:
            print(
                "CONTACT_OWNER_AUTO_DELETE_ERROR "
                f"chat={target.get('chat_id')} msg={target.get('message_id')}: "
                f"{type(exc).__name__}: {exc}"
            )
    async with _STATE_LOCK:
        state = await _load_state()
        state.get("deletions", {}).pop(deletion_id, None)
        await _save_state(state)


def _schedule_deletion(application, deletion_id, record):
    application.create_task(
        _run_deletion_record(application, deletion_id, record),
        name=f"contact-owner-delete-{deletion_id}",
    )


async def recover_contact_owner_deletions(application):
    """Resume five-minute cleanup timers after a bot restart."""
    async with _STATE_LOCK:
        state = await _load_state()
        pending = list(state.get("deletions", {}).items())
    for deletion_id, record in pending:
        _schedule_deletion(application, deletion_id, record)


async def contact_owner_one_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    if not message or not user or user.is_bot or _elisha_is_owner(user.id):
        return

    async with _STATE_LOCK:
        state = await _load_state()
        permission = state["permissions"].get(str(user.id))
        if not permission or permission.get("used") or permission.get("processing"):
            return
        permission["processing"] = True
        await _save_state(state)

    owner_ids = []
    try:
        info = await context.bot.send_message(
            chat_id=OWNER_ID,
            text=("📨 <b>APPROVED CONTACT MESSAGE</b>\n\n" + _user_details(user) + "\n\n⏳ This message and its details will be deleted in 5 minutes."),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        owner_ids.append(info.message_id)
        copied = await context.bot.copy_message(
            chat_id=OWNER_ID,
            from_chat_id=message.chat_id,
            message_id=message.message_id,
        )
        owner_ids.append(copied.message_id)
        async with _STATE_LOCK:
            state = await _load_state()
            current = state["permissions"].get(str(user.id))
            if current and current.get("request_id") == permission.get("request_id"):
                current["processing"] = False
                current["used"] = True
                current["used_at"] = _now()
                await _save_state(state)
        deletion_id = uuid.uuid4().hex[:12]
        deletion_record = {
            "delete_at": time.time() + DELETE_AFTER_SECONDS,
            "targets": ([{"chat_id": OWNER_ID, "message_id": mid} for mid in owner_ids]
                        + [{"chat_id": message.chat_id, "message_id": message.message_id}]),
        }
        async with _STATE_LOCK:
            state = await _load_state()
            state.setdefault("deletions", {})[deletion_id] = deletion_record
            await _save_state(state)
        _schedule_deletion(context.application, deletion_id, deletion_record)
        await message.reply_text("✅ Your one-time message was delivered to the owner. This contact permission is now used.")
    except Exception as exc:
        async with _STATE_LOCK:
            state = await _load_state()
            current = state["permissions"].get(str(user.id))
            if current and current.get("request_id") == permission.get("request_id") and not current.get("used"):
                current["processing"] = False
                await _save_state(state)
        for message_id in owner_ids:
            try:
                await context.bot.delete_message(chat_id=OWNER_ID, message_id=message_id)
            except Exception:
                pass
        print(f"CONTACT_OWNER_RELAY_ERROR: {type(exc).__name__}: {exc}")
        await message.reply_text("⚠️ Message delivery failed. Your one-time permission is still available; please try again.")



async def contact_owner_pay_support(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Forward a Telegram Stars payment-support request to the bot owner."""
    user = update.effective_user
    message = update.effective_message
    if not user or not message:
        return
    details = " ".join(context.args or []).strip() or "No details supplied; please follow up with the user."
    try:
        await context.bot.send_message(
            chat_id=OWNER_ID,
            text=(
                "🧾 <b>PAYMENT SUPPORT REQUEST</b>\n\n"
                f"{_user_details(user)}\n\n"
                f"📝 Issue: {escape(details[:1500])}"
            ),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        await message.reply_text("Your payment-support request has been sent to the bot owner.")
    except Exception as exc:
        print(f"CONTACT_OWNER_PAY_SUPPORT_ERROR: {type(exc).__name__}: {exc}")
        await message.reply_text("Could not send your support request right now. Please try again later.")

def register_contact_owner_handlers(application):
    application.add_handler(CommandHandler("paysupport", contact_owner_pay_support, filters=filters.ChatType.PRIVATE))
    application.add_handler(CallbackQueryHandler(contact_owner_menu_callback, pattern=r"^contact_owner$"))
    application.add_handler(CallbackQueryHandler(contact_owner_request_callback, pattern=r"^co:(?:free|star)$"))
    application.add_handler(CallbackQueryHandler(contact_owner_cancel_callback, pattern=r"^co:cancel$"))
    application.add_handler(CallbackQueryHandler(contact_owner_cancel_payment_callback, pattern=r"^co:cancel_payment:[a-f0-9]{12}$"))
    application.add_handler(CallbackQueryHandler(contact_owner_decision_callback, pattern=r"^co:decision:(?:allow|reject):[a-f0-9]{12}$"))
    application.add_handler(PreCheckoutQueryHandler(contact_owner_precheckout))
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.SUCCESSFUL_PAYMENT, contact_owner_successful_payment), group=-15)
    application.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.ALL & ~filters.COMMAND, contact_owner_one_message_handler), group=-15)


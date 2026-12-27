"""REBRAND_INTEGRATION_V1: integrated into ELISHA's existing Application."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import json
import logging
import os
from pathlib import Path

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    CallbackQueryHandler, CommandHandler, MessageHandler,
    ContextTypes, filters,
)
from app.handlers.api_keys import OWNER_ID
from app.rebrand import config
Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
from app.rebrand import db
from app.rebrand.handlers import rebrand, groqkeys, geminikeys, mtproto_client

log = logging.getLogger(__name__)
GROUP = 5
SETTING = Path(config.BASE_DIR) / "data" / "file_upload_settings.json"


# REBRAND_ROUTING_FIX_V1
def _sendfile_collection_active(update):
    """Keep the existing Sendfile collector's active mode working."""
    user = update.effective_user
    chat = update.effective_chat

    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        return False

    try:
        from app.handlers import sendfile
        return sendfile._get_setting("collecting", "0") == "1"
    except Exception:
        log.exception("Could not check Sendfile collection mode")
        # Fail safe: do not interrupt existing Sendfile behavior.
        return True



def uploads_enabled():
    try:
        data = json.loads(SETTING.read_text())
        return bool(data.get("enabled", True))
    except (OSError, ValueError, TypeError):
        return True


def save_uploads(enabled):
    SETTING.parent.mkdir(parents=True, exist_ok=True)
    temp = SETTING.with_suffix(".tmp")
    temp.write_text(json.dumps({"enabled": bool(enabled), "version": 1}) + "\n")
    os.replace(temp, SETTING)


async def upload_control(update, context, enabled):
    user, chat, msg = (
        update.effective_user, update.effective_chat, update.effective_message
    )
    # Owner-only command: unauthorized users receive no response.
    if not user or (not _elisha_is_owner(user.id)) or not chat or chat.type != "private":
        return
    try:
        save_uploads(enabled)
    except OSError:
        log.exception("Unable to save Rebrand upload setting")
        await msg.reply_text("❌ Setting was not saved due to a storage error.")
        return
    state = "ON ✅" if enabled else "OFF 🔒"
    await msg.reply_text(
        f"♻️ Rebrand PDF/photo uploads: {state}\n"
        "💾 This setting will remain saved after a restart.\n"
        "ELISHA No impact on quiz-file uploads."
    )


async def fileuploadon_command(update, context):
    await upload_control(update, context, True)


async def fileuploadoff_command(update, context):
    await upload_control(update, context, False)


# REBRAND_PRO_GATES_V1
async def _run_rebrand_gate(update, context, kind, handler_fn):
    from app.rebrand.rebrand_pro import check_owner_dm_preflight, record_rebrand_error
    if not uploads_enabled():
        return
    if not await check_owner_dm_preflight(update, kind=kind):
        return
    try:
        await handler_fn(update, context)
    except Exception as exc:
        log.exception("Rebrand %s handler failed", kind)
        record_rebrand_error(kind, f"{type(exc).__name__}: {exc}")
        chat = update.effective_chat
        user = update.effective_user
        msg = update.effective_message
        if chat and chat.type == "private" and user and _elisha_is_owner(user.id) and msg:
            import html as _h
            try:
                await msg.reply_text(
                    f"❌ <b>Rebrand {kind.upper()} Error:</b>\n"
                    f"<code>{_h.escape(type(exc).__name__)}: {_h.escape(str(exc)[:220])}</code>\n\n"
                    "<i>Send /rebrand to view full diagnostics.</i>",
                    parse_mode="HTML",
                )
            except Exception:
                pass


async def photo_gate(update, context):
    if _sendfile_collection_active(update):
        log.info("REBRAND_ROUTING_FIX_V1: Sendfile collection has priority for photo")
        return
    log.warning(
        "REBRAND_DIAG photo_gate received chat_type=%s chat_id=%s user_id=%s enabled=%s",
        getattr(update.effective_chat, "type", None),
        getattr(update.effective_chat, "id", None),
        getattr(update.effective_user, "id", None),
        uploads_enabled(),
    )
    await _run_rebrand_gate(update, context, "photo", rebrand.handle_incoming_photo)


async def pdf_gate(update, context):
    if _sendfile_collection_active(update):
        log.info("REBRAND_ROUTING_FIX_V1: Sendfile collection has priority for PDF")
        return
    msg = update.effective_message
    log.warning(
        "REBRAND_DIAG pdf_gate received chat_type=%s chat_id=%s user_id=%s is_document=%s enabled=%s",
        getattr(update.effective_chat, "type", None),
        getattr(update.effective_chat, "id", None),
        getattr(update.effective_user, "id", None),
        bool(msg and msg.document),
        uploads_enabled(),
    )
    await _run_rebrand_gate(update, context, "pdf", rebrand.handle_incoming_pdf)


async def zip_gate(update, context):
    if _sendfile_collection_active(update):
        log.info("ZIP rebranding skipped: Sendfile collection has priority")
        return
    log.warning(
        "REBRAND_DIAG zip_gate received chat_type=%s chat_id=%s user_id=%s enabled=%s",
        getattr(update.effective_chat, "type", None),
        getattr(update.effective_chat, "id", None),
        getattr(update.effective_user, "id", None),
        uploads_enabled(),
    )
    await _run_rebrand_gate(update, context, "zip", rebrand.handle_incoming_zip)






async def rebrand_post_init(application):
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db.init_db()
    await mtproto_client.start_mtproto_client(application)


async def rebrand_post_shutdown(application):
    await mtproto_client.stop_mtproto_client(application)





# GENERIC_SOURCE_ROUTING_V1
# GENERIC_DM_PICKER_V1
_generic_dm_pending = {}


def _generic_clean(text):
    if not text:
        return ""
    try:
        return rebrand._strip_foreign_marks(text).strip()
    except Exception:
        log.exception("Generic routing: caption cleanup failed")
        return text.strip()


async def generic_dm_pick_callback(update, context):
    query = update.callback_query
    user = update.effective_user
    parts = (query.data or "").split(":")
    if len(parts) != 4:
        await query.answer("Invalid selection.", show_alert=True)
        return

    _, token, chat_id, topic_id = parts
    pending = _generic_dm_pending.get(token)
    if not pending:
        await query.answer("This picker expired.", show_alert=True)
        return

    if not user or (user.id != pending["user_id"] and (not _elisha_is_owner(user.id))):
        await query.answer("This picker is not yours.", show_alert=True)
        return

    target_chat = int(chat_id)
    target_topic = int(topic_id) or None
    try:
        targets = db.get_rebrand_targets()
        if not any(
            int(t["chat_id"]) == target_chat
            and (int(t["topic_id"]) or None) == target_topic
            for t in targets
        ):
            await query.answer("Target is no longer configured.", show_alert=True)
            return

        await query.answer("Sending…")
        kwargs = {
            "chat_id": target_chat,
            "from_chat_id": pending["source_chat_id"],
            "message_id": pending["source_message_id"],
        }
        if target_topic is not None:
            kwargs["message_thread_id"] = target_topic

        caption = pending.get("caption")
        if caption is not None:
            kwargs["caption"] = caption
            kwargs["parse_mode"] = None

        await context.bot.copy_message(**kwargs)
        _generic_dm_pending.pop(token, None)
        try:
            await query.edit_message_text("✅ Message sent to the selected topic.")
        except Exception:
            pass
    except Exception:
        log.exception("Generic DM picker transfer failed")
        await query.edit_message_text("❌ Couldn't send the message. Check bot permissions.")


async def generic_source_gate(update, context):
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if not msg or not chat:
        return

    # Do not interfere with existing photo/PDF handlers in groups.
    is_pdf = bool(
        msg.document and (
            msg.document.mime_type == "application/pdf"
            or (msg.document.file_name or "").lower().endswith(".pdf")
        )
    )
    if chat.type in ("group", "supergroup"):
        # GENERIC_GROUP_ROUTING_OFF_V1: DM picker remains enabled.
        return
    # DM picker is intentionally restricted to the owner.
    if chat.type != "private" or not user or (not _elisha_is_owner(user.id)):
        return
    if msg.text is not None and msg.text.startswith("/"):
        return

    # Existing photo/PDF DM flow remains responsible for those types.
    if msg.photo or is_pdf:
        return

    targets = db.get_rebrand_targets()
    if not targets:
        await msg.reply_text("❌ No target topics configured.")
        return

    import uuid
    token = uuid.uuid4().hex[:12]
    caption = msg.caption
    if caption is not None:
        caption = _generic_clean(caption)

    _generic_dm_pending[token] = {
        "user_id": user.id,
        "source_chat_id": chat.id,
        "source_message_id": msg.message_id,
        "caption": caption,
    }

    rows = []
    for target in targets:
        label = target.get("topic_name") or f"topic {target['topic_id']}"
        rows.append([InlineKeyboardButton(
            f"📤 {label}",
            callback_data=f"rgpick:{token}:{target['chat_id']}:{target['topic_id']}",
        )])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"rgpickcancel:{token}")])

    await msg.reply_text(
        "Choose a destination topic:",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def generic_dm_cancel_callback(update, context):
    query = update.callback_query
    parts = (query.data or "").split(":")
    token = parts[1] if len(parts) == 2 else ""
    pending = _generic_dm_pending.get(token)

    if pending and update.effective_user and (
        update.effective_user.id == pending["user_id"]
        or _elisha_is_owner(update.effective_user.id)
    ):
        _generic_dm_pending.pop(token, None)

    await query.answer("Cancelled.")
    try:
        await query.edit_message_text("❌ Cancelled.")
    except Exception:
        pass

def register_rebrand_handlers(application):
    if application.bot_data.get("rebrand_integration_v1"):
        raise RuntimeError("Rebrand handlers already registered")

    commands = [
        ("rebrandwatch", rebrand.rebrand_watch_command),
        ("rebrandunwatch", rebrand.rebrand_unwatch_command),
        ("rebrandtarget", rebrand.rebrand_target_command),
        ("rebrandtargets", rebrand.rebrand_targets_command),
        ("rebrandbrand", rebrand.rebrand_brand_command),
        ("setrebrandnotes", rebrand.set_rebrand_notes_command),
        ("allowrebrand", rebrand.allow_rebrand_command),
        ("revokerebrand", rebrand.revoke_rebrand_command),
        ("addgroqkey", groqkeys.add_groq_key_command),
        ("removegroqkey", groqkeys.remove_groq_key_command),
        ("groqkeys", groqkeys.groq_keys_command),
        ("addgeminikey", geminikeys.add_gemini_key_command),
        ("removegeminikey", geminikeys.remove_gemini_key_command),
        ("geminikeys", geminikeys.gemini_keys_command),
        ("fileuploadon", fileuploadon_command),
        ("Fileuploadon", fileuploadon_command),
        ("fileuploadoff", fileuploadoff_command),
        ("Fileuploadoff", fileuploadoff_command),
    ]
    for name, callback in commands:
        application.add_handler(CommandHandler(name, callback), group=GROUP)

    callbacks = [
        (r"^rgpick:", generic_dm_pick_callback),
        (r"^rgpickcancel:", generic_dm_cancel_callback),
        (r"^rbjob:", rebrand.rebrand_transfer_control_callback),
        (r"^rbrevoke:", rebrand.rebrand_revoke_callback),
        (r"^rbpick:", rebrand.rebrand_pick_target_callback),
        (r"^rbmethod:", rebrand.rebrand_pick_method_callback),
        (r"^rbpickcancel:", rebrand.rebrand_pick_cancel_callback),
        (r"^rbbatch:", rebrand.rebrand_batch_mode_callback),
        (r"^rbbatchmethod:", rebrand.rebrand_batch_method_callback),
        (r"^rbbatchpick:", rebrand.rebrand_batch_pick_callback),
        (r"^gqk:pg:", groqkeys.groq_keys_page_callback),
        (r"^gmk:pg:", geminikeys.gemini_keys_page_callback),
    ]
    cancel = getattr(
        rebrand, "rebrand_batch_pick_cancel_callback",
        rebrand.rebrand_pick_cancel_callback
    )
    callbacks.append((r"^rbbatchpickcancel:", cancel))
    for pattern, callback in callbacks:
        application.add_handler(
            CallbackQueryHandler(callback, pattern=pattern), group=GROUP
        )

    chats = filters.ChatType.GROUPS | filters.ChatType.PRIVATE
    application.add_handler(
        MessageHandler(filters.PHOTO & chats, photo_gate), group=GROUP - 1
    )
    application.add_handler(
        MessageHandler(filters.Document.PDF & chats, pdf_gate), group=GROUP - 1
    )
    application.add_handler(
        MessageHandler(filters.Document.ZIP & chats, zip_gate), group=GROUP - 1
    )
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
            rebrand.handle_pending_caption_text
        ), group=GROUP
    )

    # Generic source-topic routing; existing photo/PDF handlers remain intact.
    application.add_handler(
        MessageHandler(
            (filters.TEXT | filters.ANIMATION | filters.Sticker.ALL
             | filters.VIDEO | filters.VIDEO_NOTE | filters.AUDIO
             | filters.VOICE | filters.Document.ALL)
            & filters.ChatType.GROUPS,
            generic_source_gate,
        ),
        group=GROUP - 1,
    )

    # GENERIC_DM_TEXT_PICKER_V1_DISABLED:
    # Ordinary DM text must not trigger a destination picker.
        # REBRAND_PRO_HANDLERS_V1
    from app.rebrand.rebrand_pro import (
        rebrand_pro_command,
        rebrand_pro_callback,
        rebrand_pro_pending_input,
    )
    for _rb_cmd in ("rebrand", "REBRAND", "Rebrand"):
        application.add_handler(
            CommandHandler(_rb_cmd, rebrand_pro_command, filters=filters.ChatType.PRIVATE),
            group=-120,
        )
    application.add_handler(
        CallbackQueryHandler(rebrand_pro_callback, pattern=r"^rbpro:"),
        group=-120,
    )
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND,
            rebrand_pro_pending_input,
        ),
        group=-120,
    )
    application.bot_data["rebrand_integration_v1"] = True


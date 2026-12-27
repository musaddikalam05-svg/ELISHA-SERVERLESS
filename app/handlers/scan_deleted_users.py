from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import secrets
import time

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

OWNER_ID = 8949872235
TTL = 900
MAX_TARGETS = 500
STORE_KEY = "deleted_user_scan_sessions"


async def _scan(chat_id, bot=None):
    from app.services.telethon_resolver import _get_client

    client = _get_client()
    if client is None:
        raise RuntimeError("Telethon client unavailable.")

    if not client.is_connected():
        await client.connect()

    if not await client.is_user_authorized():
        raise RuntimeError("Telethon session is not authorized.")

    entity = await client.get_entity(int(chat_id))

    deleted = set()
    normal = 0
    bots = 0
    scanned = 0

    async for user in client.iter_participants(entity):
        scanned += 1

        if getattr(user, "deleted", False):
            deleted.add(int(user.id))
        elif getattr(user, "bot", False):
            bots += 1
        else:
            normal += 1

    if scanned == 0:
        raise RuntimeError("Zero participants returned; scan rejected.")

    admin_report = {
        "available": False,
        "owner": None,
        "admins": [],
        "full_power": [],
    }

    if bot is not None:
        try:
            members = await bot.get_chat_administrators(int(chat_id))
            admin_report["available"] = True

            permission_fields = (
                ("can_manage_chat", "Manage Group"),
                ("can_delete_messages", "Delete Messages"),
                ("can_restrict_members", "Ban/Restrict Users"),
                ("can_promote_members", "Add/Promote Admins"),
                ("can_change_info", "Change Group Info"),
                ("can_invite_users", "Invite Users"),
                ("can_pin_messages", "Pin Messages"),
                ("can_manage_topics", "Manage Topics"),
                ("can_manage_video_chats", "Manage Video Chats"),
            )

            core_permissions = (
                "can_manage_chat",
                "can_delete_messages",
                "can_restrict_members",
                "can_promote_members",
                "can_change_info",
                "can_invite_users",
                "can_pin_messages",
            )

            for member in members:
                user = member.user
                status = getattr(member, "status", "")

                entry = {
                    "id": int(user.id),
                    "name": " ".join(
                        x for x in (
                            getattr(user, "first_name", ""),
                            getattr(user, "last_name", ""),
                        ) if x
                    ) or "Unknown",
                    "username": (
                        f"@{user.username}"
                        if getattr(user, "username", None)
                        else "No username"
                    ),
                    "is_anonymous": bool(getattr(member, "is_anonymous", False)),
                    "permissions": {},
                    "full_power": False,
                }

                if status == "creator":
                    admin_report["owner"] = entry
                    continue

                for field, _label in permission_fields:
                    value = getattr(member, field, None)
                    if value is not None:
                        entry["permissions"][field] = bool(value)

                # Unknown permissions never count as full power.
                entry["full_power"] = all(
                    entry["permissions"].get(field) is True
                    for field, _label in permission_fields
                )

                admin_report["admins"].append(entry)

                if entry["full_power"]:
                    admin_report["full_power"].append(entry)

        except Exception as exc:
            admin_report = {
                "available": False,
                "owner": None,
                "admins": [],
                "full_power": [],
                "error": type(exc).__name__,
            }

    return {
        "chat_id": int(chat_id),
        "scanned": scanned,
        "deleted": deleted,
        "normal": normal,
        "bots": bots,
        "admin_report": admin_report,
    }


def _report(data, token=None):
    text = (
        "╔══════════════════════════╗\n"
        "║   🔍 DELETED USER SCAN   ║\n"
        "╚══════════════════════════╝\n\n"
        f"👥 Total Members Scanned: {data['scanned']}\n"
        f"🗑 Deleted Accounts: {len(data['deleted'])}\n"
        f"✅ Normal Accounts: {data['normal']}\n"
        f"🤖 Bot Accounts: {data['bots']}\n"
    )

    report = data.get("admin_report", {})

    if not report.get("available"):
        text += (
            "\n⚠️ ADMIN DETAILS UNAVAILABLE\n"
            "Admin counts could not be verified.\n"
        )
    else:
        admins = report.get("admins", [])
        anonymous_count = sum(
            1 for admin in admins
            if admin.get("is_anonymous", False)
        )

        text += (
            "\n👑 Group Owner: Hidden\n"
            f"🛡 Total Admins (excluding owner): {len(admins)}\n"
            f"🕶 Anonymous Admins: {anonymous_count}\n"
        )

    if token and data["deleted"]:
        text += "\n⚠️ No members have been banned."
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🗑 REVIEW DELETED ACCOUNTS",
                callback_data=f"dscan:kick:{token}",
            )],
            [InlineKeyboardButton(
                "❌ CANCEL",
                callback_data=f"dscan:cancel:{token}",
            )],
        ])
        return text, keyboard

    return text, None


async def scan_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.effective_message
    control_chat = update.effective_chat

    # Unauthorized users receive no response.
    if user is None or (not _elisha_is_owner(user.id)):
        return

    # This command is now DM-only.
    if not control_chat or control_chat.type != "private":
        if message:
            await message.reply_text(
                '⚠️ Use /scandeleteusers -100GROUP_ID in Owner DM.'
            )
        return

    if not message:
        return

    if len(context.args) != 1:
        await message.reply_text(
            "Usage:\n/scandeleteusers -100GROUP_ID\n\n"
            "Target group ka numeric chat ID dein."
        )
        return

    try:
        target_chat_id = int(context.args[0])
    except (TypeError, ValueError):
        await message.reply_text(
            "❌ Invalid group ID. Numeric Telegram chat ID dein."
        )
        return

    status = await message.reply_text('🔍 Scanning target group...')

    try:
        target_chat = await context.bot.get_chat(target_chat_id)

        if target_chat.type not in ("group", "supergroup"):
            await status.edit_text(
                '❌ The provided ID does not belong to a Telegram group/supergroup.'
            )
            return

        data = await _scan(target_chat_id, context.bot)

    except Exception as exc:
        await status.edit_text(
            f"❌ Scan failed. No users were kicked.\n"
            f"{type(exc).__name__}: {str(exc)[:250]}"
        )
        return

    if len(data["deleted"]) > MAX_TARGETS:
        await status.edit_text(
            _report(data)[0] + "\n\n⛔ Safety limit exceeded."
        )
        return

    if not data["deleted"]:
        text, _ = _report(data)
        await status.edit_text(text)
        return

    token = secrets.token_hex(4)
    store = context.bot_data.setdefault(STORE_KEY, {})

    now = time.time()
    for old_token, old_record in list(store.items()):
        if old_record.get("expires", 0) < now:
            store.pop(old_token, None)

    store[token] = {
        **data,
        "chat_id": target_chat_id,
        "control_chat_id": control_chat.id,
        "expires": now + TTL,
        "processing": False,
    }

    text, keyboard = _report(data, token)
    await status.edit_text(text, reply_markup=keyboard)

async def scan_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    user = update.effective_user

    if not query:
        return

    # Only the configured bot owner can operate this feature.
    if user is None or (not _elisha_is_owner(user.id)):
        return

    await query.answer()

    parts = (query.data or "").split(":")
    if len(parts) != 3 or parts[0] != "dscan":
        return

    action, token = parts[1], parts[2]
    store = context.bot_data.setdefault(STORE_KEY, {})
    record = store.get(token)

    if not record or record["expires"] < time.time():
        store.pop(token, None)
        await query.edit_message_text(
            "⌛ Scan expired. Run /scandeleteusers again."
        )
        return

    if not query.message:
        return

    control_chat_id = record.get("control_chat_id", record["chat_id"])
    if query.message.chat_id != control_chat_id:
        await query.edit_message_text("⛔ Control-message mismatch.")
        return

    if action == "cancel":
        store.pop(token, None)
        await query.edit_message_text(
            "❌ Cancelled. No accounts were banned."
        )
        return

    if action not in ("kick", "confirm"):
        return

    if record.get("processing", False):
        await query.edit_message_text(
            "⏳ This scan is already being processed."
        )
        return

    record["processing"] = True

    try:
        if action == "kick":
            # First stage: verify the same deleted accounts in a fresh scan.
            fresh = await _scan(record["chat_id"], context.bot)

            if not fresh["admin_report"].get("available"):
                raise RuntimeError(
                    "Admin information unavailable; verification stopped."
                )

            candidates = set(record["deleted"]) & set(fresh["deleted"])

            admin_report = fresh["admin_report"]
            protected_ids = {
                int(admin["id"])
                for admin in admin_report.get("admins", [])
            }

            owner = admin_report.get("owner")
            if owner:
                protected_ids.add(int(owner["id"]))

            candidates -= protected_ids

            if not candidates:
                store.pop(token, None)
                await query.edit_message_text(
                    "🔍 Fresh verification complete.\n\n"
                    "No eligible accounts were found in both scans.\n"
                    "🛡️ No kicks were issued."
                )
                return

            # Save candidates and require a separate owner confirmation.
            record["confirmed_candidates"] = candidates
            record["processing"] = False
            record["expires"] = time.time() + TTL

            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    f"✅ CONFIRM KICK ({len(candidates)})",
                    callback_data=f"dscan:confirm:{token}",
                )],
                [InlineKeyboardButton(
                    "❌ CANCEL",
                    callback_data=f"dscan:cancel:{token}",
                )],
            ])

            await query.edit_message_text(
                "🔍 Fresh verification complete.\n\n"
                f"Original scan: {record['scanned']}\n"
                f"Fresh scan: {fresh['scanned']}\n"
                f"Eligible deleted accounts: {len(candidates)}\n\n"
                "⚠️ Confirm only if you want to attempt kicking "
                "these verified deleted accounts.\n"
                "No bans have been issued yet.",
                reply_markup=keyboard,
            )
            return

        # Second stage: owner explicitly confirms the ban operation.
        candidates = set(record.get("confirmed_candidates", set()))

        if not candidates:
            store.pop(token, None)
            await query.edit_message_text(
                "⌛ No confirmed candidates remain. Run a new scan."
            )
            return

        chat = await context.bot.get_chat(record["chat_id"])

        # This implementation intentionally supports supergroups only.
        if chat.type != "supergroup":
            raise RuntimeError(
                "Kick operation requires a Telegram supergroup."
            )

        bot_member = await context.bot.get_chat_member(
            record["chat_id"],
            context.bot.id,
        )

        if (
            getattr(bot_member, "status", None) != "administrator"
            or getattr(bot_member, "can_restrict_members", False) is not True
        ):
            raise RuntimeError(
                "Bot must be a supergroup admin with Ban/Restrict Users permission."
            )

        # Verify the candidates one more time immediately before kicking.
        fresh = await _scan(record["chat_id"], context.bot)

        if not fresh["admin_report"].get("available"):
            raise RuntimeError(
                "Admin information unavailable; no kicks attempted."
            )

        still_deleted = candidates & set(fresh["deleted"])

        admin_report = fresh["admin_report"]
        protected_ids = {
            int(admin["id"])
            for admin in admin_report.get("admins", [])
        }

        owner = admin_report.get("owner")
        if owner:
            protected_ids.add(int(owner["id"]))

        still_deleted -= protected_ids

        if not still_deleted:
            store.pop(token, None)
            await query.edit_message_text(
                "🔍 Final verification complete.\n\n"
                "No eligible accounts remain marked deleted.\n"
                "🛡️ No kicks were issued."
            )
            return

        succeeded = 0
        failed = 0
        unresolved_bans = 0
        concurrency = asyncio.Semaphore(4)
        counter_lock = asyncio.Lock()

        async def api_call_with_retry(method, **kwargs):
            for attempt in range(4):
                try:
                    return await method(**kwargs)
                except Exception as exc:
                    delay = getattr(exc, "retry_after", None)
                    if delay is None or attempt >= 3:
                        raise
                    if hasattr(delay, "total_seconds"):
                        delay = delay.total_seconds()
                    await asyncio.sleep(float(delay) + 0.5)

        async def process_one(target_id):
            nonlocal succeeded, failed, unresolved_bans

            async with concurrency:
                banned = False
                kick_success = False
                kick_failed = False
                unban_unresolved = False

                try:
                    await api_call_with_retry(
                        context.bot.ban_chat_member,
                        chat_id=record["chat_id"],
                        user_id=target_id,
                    )
                    banned = True

                    try:
                        await api_call_with_retry(
                            context.bot.unban_chat_member,
                            chat_id=record["chat_id"],
                            user_id=target_id,
                            only_if_banned=True,
                        )
                        kick_success = True
                    except Exception:
                        try:
                            await api_call_with_retry(
                                context.bot.unban_chat_member,
                                chat_id=record["chat_id"],
                                user_id=target_id,
                                only_if_banned=True,
                            )
                            kick_success = True
                        except Exception:
                            kick_failed = True
                            unban_unresolved = True

                except Exception:
                    kick_failed = True

                async with counter_lock:
                    if kick_success:
                        succeeded += 1
                    if kick_failed:
                        failed += 1
                    if banned and unban_unresolved:
                        unresolved_bans += 1

        await asyncio.gather(
            *(process_one(target_id) for target_id in still_deleted)
        )

        store.pop(token, None)

        await query.edit_message_text(
            "🛡️ KICK OPERATION FINISHED\n\n"
            f"Eligible accounts reverified: {len(still_deleted)}\n"
            f"✅ Successful kicks: {succeeded}\n"
            f"❌ Failed operations: {failed}\n"
            f"⚠️ Unban recovery unresolved: {unresolved_bans}\n\n"
            "An unresolved unban means the account may still be banned. "
            "Check those accounts manually."
        )

    except Exception as exc:
        store.pop(token, None)
        await query.edit_message_text(
            "❌ Ban operation stopped.\n"
            "No further kicks were attempted after the error.\n\n"
            f"Reason: {type(exc).__name__}: {str(exc)[:250]}"
        )

def register_deleted_scan(application):
    application.add_handler(
        CommandHandler(
            "scandeleteusers",
            scan_command,
        )
    )
    application.add_handler(
        CallbackQueryHandler(
            scan_callback,
            pattern=r"^dscan:(kick|confirm|cancel):[0-9a-f]{8}$",
        )
    )


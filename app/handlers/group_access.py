from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from html import escape
import json
from pathlib import Path
import asyncio
import os
import re
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from telegram import MessageEntity, Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import ApplicationHandlerStop, ContextTypes
from telegram.error import BadRequest, RetryAfter, TimedOut, NetworkError
from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.group_topic_mute import GroupTopicMute
from app.models.emergency_mute_setting import EmergencyMuteSetting
from app.services.group_service import GroupService
from app.services.emergency_mute_service import (
    GROUP_WIDE_THREAD_ID,
    get_all_exempt_topics,
    get_group_emergency_state,
    set_group_emergency_mute,
    toggle_exempt_topic,
)
from app.models.group import Group
from app.services.group_mute_permission import (
    can_manage_group_mute,
    can_manage_group_moderation,
)

async def _stop_group_background_runtime(chat_id: int) -> None:
    """Stop background workers belonging only to the removed group."""
    try:
        from app.services.drip_engine import stop_drip_runtime
        stop_drip_runtime(int(chat_id))
    except Exception as exc:
        print(f"Drip runtime cleanup failed for {chat_id}: {exc}")

    try:
        from app.handlers.all_day_quiz import stop_group_all_day_quizzes
        await stop_group_all_day_quizzes(int(chat_id))
    except Exception as exc:
        print(f"All-Day runtime cleanup failed for {chat_id}: {exc}")


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()

AUTOLEAVE_SETTINGS_FILE = Path(__file__).resolve().parents[2] / "autoleave_settings.json"


def _autoleave_is_enabled() -> bool:
    try:
        settings = json.loads(AUTOLEAVE_SETTINGS_FILE.read_text())
        return settings.get("enabled") is True
    except (OSError, ValueError, AttributeError):
        return False


def _save_autoleave_setting(enabled: bool) -> None:
    AUTOLEAVE_SETTINGS_FILE.write_text(json.dumps({"enabled": enabled}, indent=2))


async def autoleave_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if user.id not in OWNER_IDS:
        await message.reply_text("Only the bot owner can use this command.")
        return

    args = context.args or []
    if not args:
        state = "ON" if _autoleave_is_enabled() else "OFF"
        await message.reply_text(
            f"Auto-leave is {state}.\nUse /autoleave on or /autoleave off."
        )
        return

    option = args[0].lower()
    if option not in ("on", "off"):
        await message.reply_text("Use /autoleave on or /autoleave off.")
        return

    enabled = option == "on"
    try:
        _save_autoleave_setting(enabled)
    except OSError as exc:
        print(f"Auto-leave setting save failed: {exc}")
        await message.reply_text("Could not save the setting. Check the bot logs.")
        return

    await message.reply_text(
        "Auto-leave enabled." if enabled else "Auto-leave disabled."
    )

# Group-access notifications are sent directly to the owner DM.
IST = ZoneInfo("Asia/Kolkata")

# Short-lived cache to avoid Telegram API lookup on every message.
_MEMBER_STATUS_CACHE = {}

# Fast whole-group mute topic-state cache.
_TOPIC_MUTE_CACHE = {}
_TOPIC_MUTE_LOCKS = {}
_TOPIC_MUTE_GENERATION = {}
# Topics exempted via /Excepexamtopic: set of (chat_id, thread_id).
_EXEMPT_TOPICS_CACHE = set()
_MEMBER_CACHE_TTL = 60.0

# Background-maintained admin role cache. The message handler only reads these
# in-memory structures; it never calls Telegram or the database for mute checks.
_ADMIN_STATUS_CACHE = {}          # (chat_id, user_id) -> "administrator"/"creator"
_ADMIN_CACHE_READY = set()        # groups with a successful full admin scan
_ADMIN_CACHE_LAST_SCAN = {}       # chat_id -> loop.time()
_ADMIN_CACHE_GENERATION = {}      # protects scans racing with chat-member updates
_ADMIN_CACHE_REFRESH_INTERVAL = 300.0
_MUTE_CACHE_REFRESH_INTERVAL = 30.0
_SPAM_MEMBER_STATUS_INFLIGHT = {}



def invalidate_topic_mute_cache(chat_id: int) -> None:
    """Legacy compatibility hook; keep last-known state until refreshed.

    Mutating handlers must call ``await refresh_topic_mute_cache()`` after
    committing their database transaction. Keeping the old entry avoids a
    cache-miss database lookup (or a fail-open gap) in the message path.
    """
    # Intentionally do not evict the in-memory snapshot here.
    return


def _normalize_mute_until(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


async def refresh_topic_mute_cache():
    """Refresh group-wide Emergency/Whole-Group mute states and /Excepexamtopic exemptions."""
    async with SessionLocal() as session:
        topic_result = await session.execute(select(GroupTopicMute))
        topics = list(topic_result.scalars().all())
        emergency_result = await session.execute(select(EmergencyMuteSetting))
        emergency_rows = list(emergency_result.scalars().all())

    exempt_topics = await get_all_exempt_topics()

    emergency_settings = {
        (int(row.chat_id), int(row.thread_id)): row
        for row in emergency_rows
    }
    topic_map = {
        (int(row.chat_id), int(row.thread_id)): row
        for row in topics
    }

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    now_mono = asyncio.get_running_loop().time()
    refreshed = {}
    emergency_chats = set()

    all_keys = set(topic_map.keys()) | set(emergency_settings.keys())
    for key in all_keys:
        topic = topic_map.get(key)
        setting = emergency_settings.get(key)
        mute_until = _normalize_mute_until(topic.mute_until) if topic is not None else None
        active = mute_until is not None and now_utc < mute_until
        emergency_enabled = bool(setting is not None and setting.enabled)
        admins_exempt = bool(setting.admins_exempt) if setting is not None else True

        if emergency_enabled or active:
            emergency_chats.add(key[0])

        refreshed[key] = {
            "time": now_mono,
            "active": active,
            "mute_until": mute_until,
            "emergency_enabled": emergency_enabled,
            "admins_exempt": admins_exempt,
        }

    # Ensure every active chat also has a group-wide (chat_id, 0) entry
    # so default-all topic muting works seamlessly even for legacy DB rows.
    chats_present = {k[0] for k in all_keys}
    for cid in chats_present:
        gw_key = (cid, GROUP_WIDE_THREAD_ID)
        if gw_key not in refreshed:
            chat_entries = [v for k, v in refreshed.items() if k[0] == cid]
            any_em = any(v["emergency_enabled"] for v in chat_entries)
            any_act = any(v["active"] for v in chat_entries)
            valid_untils = [v["mute_until"] for v in chat_entries if v["mute_until"] is not None]
            refreshed[gw_key] = {
                "time": now_mono,
                "active": any_act,
                "mute_until": max(valid_untils) if valid_untils else None,
                "emergency_enabled": any_em,
                "admins_exempt": all(v["admins_exempt"] for v in chat_entries) if chat_entries else True,
            }

    # Atomic in-memory swap on the event loop.
    _TOPIC_MUTE_CACHE.clear()
    _TOPIC_MUTE_CACHE.update(refreshed)
    _EXEMPT_TOPICS_CACHE.clear()
    _EXEMPT_TOPICS_CACHE.update(exempt_topics)

    # Drop admin-cache entries for groups no longer using Emergency Mute.
    for chat_id in list(_ADMIN_CACHE_READY):
        if chat_id not in emergency_chats:
            _ADMIN_CACHE_READY.discard(chat_id)
            _ADMIN_CACHE_LAST_SCAN.pop(chat_id, None)
            for key in [key for key in _ADMIN_STATUS_CACHE if key[0] == chat_id]:
                _ADMIN_STATUS_CACHE.pop(key, None)

    return emergency_chats


async def refresh_admin_status_cache(bot, chat_id: int) -> bool:
    """Refresh one group's admin roles in the background, without message waits."""
    loop = asyncio.get_running_loop()
    generation = _ADMIN_CACHE_GENERATION.get(chat_id, 0)
    try:
        admins = await bot.get_chat_administrators(chat_id=chat_id)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        print(
            f"MUTE_ADMIN_CACHE_SCAN_FAILED chat={chat_id} error={exc!r}",
            flush=True,
        )
        return False

    # A member-update event arrived while the scan was in flight. Don't let an
    # older API snapshot overwrite that newer event; the worker will retry.
    if _ADMIN_CACHE_GENERATION.get(chat_id, 0) != generation:
        return False

    for key in [key for key in _ADMIN_STATUS_CACHE if key[0] == chat_id]:
        _ADMIN_STATUS_CACHE.pop(key, None)
    for member in admins:
        status = getattr(member, "status", None)
        if status in ("administrator", "creator"):
            _ADMIN_STATUS_CACHE[(chat_id, member.user.id)] = status

    _ADMIN_CACHE_READY.add(chat_id)
    _ADMIN_CACHE_LAST_SCAN[chat_id] = loop.time()
    print(
        f"MUTE_ADMIN_CACHE_READY chat={chat_id} admins={len(admins)}",
        flush=True,
    )
    return True


_PERSONAL_MUTE_PERMISSION_FIELDS = (
    "can_send_messages",
    "can_send_audios",
    "can_send_documents",
    "can_send_photos",
    "can_send_videos",
    "can_send_video_notes",
    "can_send_voice_notes",
    "can_send_polls",
    "can_send_other_messages",
    "can_add_web_page_previews",
    "can_change_info",
    "can_invite_users",
    "can_pin_messages",
    "can_manage_topics",
)


async def _ensure_personal_mute_owner_override_table(session) -> None:
    # Additive, isolated table: existing mute records and other tables remain untouched.
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS personal_mute_owner_permission_overrides (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            permissions_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (chat_id, user_id)
        )
    """))


async def _handle_personal_mute_permission_update(member_update, context) -> None:
    chat = member_update.chat
    changed_member = member_update.new_chat_member
    target_id = changed_member.user.id
    actor_id = getattr(member_update.from_user, "id", None)

    # Temporary diagnostics: identify why the owner exception is not matching.
    old_member = member_update.old_chat_member
    print(
        "PERSONAL_MUTE_ACTOR_TRACE "
        f"chat={chat.id} user={target_id} actor={actor_id} "
        f"owner={OWNER_ID} bot={context.bot.id} "
        f"old_status={getattr(old_member, 'status', None)} "
        f"new_status={getattr(changed_member, 'status', None)} "
        f"old_send={getattr(old_member, 'can_send_messages', None)} "
        f"new_send={getattr(changed_member, 'can_send_messages', None)}",
        flush=True,
    )

    # If a user was banned/kicked (even by Elisha or another admin), clean stale mute rows immediately!
    if str(getattr(changed_member, "status", "") or "").lower() in ("kicked", "banned"):
        try:
            async with SessionLocal() as _bs:
                await _bs.execute(
                    text("DELETE FROM group_personal_mutes WHERE chat_id = :c AND user_id = :u"),
                    {"c": chat.id, "u": target_id},
                )
                await _bs.execute(
                    text("DELETE FROM personal_mute_owner_permission_overrides WHERE chat_id = :c AND user_id = :u"),
                    {"c": chat.id, "u": target_id},
                )
                await _bs.execute(
                    text("DELETE FROM group_spam_restrictions WHERE chat_id = :c AND user_id = :u"),
                    {"c": chat.id, "u": target_id},
                )
                await _bs.commit()
        except Exception:
            pass
        return

    # Ignore Telegram updates caused by Elisha itself.
    if actor_id == context.bot.id:
        return

    async with SessionLocal() as session:
        mute_row = (await session.execute(
            text("""
                SELECT native_lock
                FROM group_personal_mutes
                WHERE chat_id = :chat_id AND user_id = :user_id
            """),
            {"chat_id": chat.id, "user_id": target_id},
        )).first()

        if mute_row is None or not bool(mute_row[0]):
            return

        await _ensure_personal_mute_owner_override_table(session)
        existing = (await session.execute(
            text("""
                SELECT permissions_json
                FROM personal_mute_owner_permission_overrides
                WHERE chat_id = :chat_id AND user_id = :user_id
            """),
            {"chat_id": chat.id, "user_id": target_id},
        )).first()

        try:
            overrides = json.loads(existing[0]) if existing else {}
            if not isinstance(overrides, dict):
                overrides = {}
        except (TypeError, ValueError):
            overrides = {}

        if _elisha_is_owner(actor_id):
            old_member = member_update.old_chat_member

            # Owner fully unrestricted the member: end native personal mute
            # completely, remove its override metadata, and refresh the live cache.
            # Telegram normally reports this transition as status="member".
            fully_unrestricted = changed_member.status == "member"
            if not fully_unrestricted and changed_member.status == "restricted":
                fully_unrestricted = all(
                    bool(getattr(changed_member, field, False))
                    for field in _PERSONAL_MUTE_PERMISSION_FIELDS
                )

            if fully_unrestricted:
                await session.execute(
                    text("""
                        DELETE FROM group_personal_mutes
                        WHERE chat_id = :chat_id AND user_id = :user_id
                    """),
                    {"chat_id": chat.id, "user_id": target_id},
                )
                await session.execute(
                    text("""
                        DELETE FROM personal_mute_owner_permission_overrides
                        WHERE chat_id = :chat_id AND user_id = :user_id
                    """),
                    {"chat_id": chat.id, "user_id": target_id},
                )
                await session.commit()
                try:
                    from app.handlers.personal_mute import _refresh_personal_mute_cache_key
                    await _refresh_personal_mute_cache_key(chat.id, target_id)
                except Exception as cache_exc:
                    print(
                        f"PERSONAL_MUTE_OWNER_UNRESTRICT_CACHE_REFRESH_FAILED "
                        f"chat={chat.id} user={target_id} error={cache_exc!r}",
                        flush=True,
                    )
                print(
                    f"PERSONAL_MUTE_OWNER_FULLY_UNRESTRICTED chat={chat.id} "
                    f"user={target_id} record_deleted=1",
                    flush=True,
                )
                return

            # Partial owner permission changes are saved individually.
            if changed_member.status == "member":
                for field in _PERSONAL_MUTE_PERMISSION_FIELDS:
                    overrides[field] = True
            else:
                for field in _PERSONAL_MUTE_PERMISSION_FIELDS:
                    old_value = getattr(old_member, field, False)
                    new_value = getattr(changed_member, field, False)
                    if bool(old_value) != bool(new_value):
                        if bool(new_value):
                            overrides[field] = True
                        else:
                            overrides.pop(field, None)

            if overrides:
                await session.execute(
                    text("""
                        INSERT INTO personal_mute_owner_permission_overrides
                            (chat_id, user_id, permissions_json, updated_at)
                        VALUES (:chat_id, :user_id, :permissions_json, CURRENT_TIMESTAMP)
                        ON CONFLICT(chat_id, user_id) DO UPDATE SET
                            permissions_json = excluded.permissions_json,
                            updated_at = CURRENT_TIMESTAMP
                    """),
                    {
                        "chat_id": chat.id,
                        "user_id": target_id,
                        "permissions_json": json.dumps(overrides, separators=(",", ":")),
                    },
                )
            else:
                await session.execute(
                    text("""
                        DELETE FROM personal_mute_owner_permission_overrides
                        WHERE chat_id = :chat_id AND user_id = :user_id
                    """),
                    {"chat_id": chat.id, "user_id": target_id},
                )
            await session.commit()
            print(
                f"PERSONAL_MUTE_OWNER_OVERRIDE_SAVED chat={chat.id} "
                f"user={target_id} permissions={sorted(overrides)}",
                flush=True,
            )
            return

        # An ordinary admin's attempt to loosen a native personal mute is
        # immediately reversed, while permissions explicitly allowed by the
        # bot owner remain allowed. Keep the personal-mute DB row intact.
        if changed_member.status not in ("member", "restricted"):
            return

        permissions = {
            field: bool(overrides.get(field, False))
            for field in _PERSONAL_MUTE_PERMISSION_FIELDS
        }

    try:
        await context.bot.restrict_chat_member(
            chat_id=chat.id,
            user_id=target_id,
            permissions=ChatPermissions(**permissions),
        )
        print(
            f"PERSONAL_MUTE_ADMIN_UNRESTRICT_REVERSED chat={chat.id} "
            f"user={target_id} owner_allowed={sorted(k for k, v in permissions.items() if v)}",
            flush=True,
        )
    except Exception as exc:
        print(
            f"PERSONAL_MUTE_RESTRICT_REAPPLY_FAILED chat={chat.id} "
            f"user={target_id} error={type(exc).__name__}: {exc}",
            flush=True,
        )


async def handle_chat_member_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Keep cached admin roles current and enforce owner-aware personal mutes."""
    member_update = update.chat_member
    if member_update is None:
        return

    chat = member_update.chat
    if chat.type not in ("group", "supergroup"):
        return

    try:
        await _handle_personal_mute_permission_update(member_update, context)
    except Exception as exc:
        print(
            f"PERSONAL_MUTE_MEMBER_UPDATE_FAILED chat={chat.id} "
            f"error={type(exc).__name__}: {exc}",
            flush=True,
        )

    user_id = member_update.new_chat_member.user.id
    status = member_update.new_chat_member.status
    _ADMIN_CACHE_GENERATION[chat.id] = (
        _ADMIN_CACHE_GENERATION.get(chat.id, 0) + 1
    )

    key = (chat.id, user_id)
    if status in ("administrator", "creator"):
        _ADMIN_STATUS_CACHE[key] = status
    else:
        _ADMIN_STATUS_CACHE.pop(key, None)


async def _mute_cache_refresh_worker(application):
    """Periodically refresh mute settings and admin IDs away from message handling."""
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(_MUTE_CACHE_REFRESH_INTERVAL)
        try:
            emergency_chats = await refresh_topic_mute_cache()
            now = loop.time()
            due = [
                chat_id for chat_id in emergency_chats
                if (
                    chat_id not in _ADMIN_CACHE_READY
                    or now - _ADMIN_CACHE_LAST_SCAN.get(chat_id, 0.0)
                    >= _ADMIN_CACHE_REFRESH_INTERVAL
                )
            ]
            if due:
                semaphore = asyncio.Semaphore(100)

                async def scan_one(chat_id):
                    async with semaphore:
                        await refresh_admin_status_cache(application.bot, chat_id)

                await asyncio.gather(
                    *(scan_one(chat_id) for chat_id in due),
                    return_exceptions=True,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"MUTE_CACHE_REFRESH_FAILED error={exc!r}", flush=True)


async def start_mute_cache_worker(application):
    """Warm mute/admin caches before polling, then keep them refreshed."""
    existing = application.bot_data.get("mute_cache_worker")
    if existing and not existing.done():
        return

    emergency_chats = await refresh_topic_mute_cache()
    if emergency_chats:
        semaphore = asyncio.Semaphore(100)

        async def scan_one(chat_id):
            async with semaphore:
                await refresh_admin_status_cache(application.bot, chat_id)

        await asyncio.gather(
            *(scan_one(chat_id) for chat_id in emergency_chats),
            return_exceptions=True,
        )

    application.bot_data["mute_cache_worker"] = asyncio.create_task(
        _mute_cache_refresh_worker(application),
        name="mute-cache-background-refresh",
    )
    print(
        f"MUTE_CACHE started topics={len(_TOPIC_MUTE_CACHE)} "
        f"emergency_groups={len(emergency_chats)}",
        flush=True,
    )


async def stop_mute_cache_worker(application):
    task = application.bot_data.pop("mute_cache_worker", None)
    if task is None:
        return
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    print("MUTE_CACHE stopped", flush=True)

# ============================================================
# WHOLE-GROUP MUTE SPAM RESTRICTION
# ============================================================

GROUP_SPAM_THRESHOLD = 3
GROUP_SPAM_WINDOW_SECONDS = 15
GROUP_SPAM_RESTRICTION_SECONDS = 30 * 60

_GROUP_SPAM_TRACKER = {}

_SPAM_MEMBER_STATUS_CACHE = {}
_SPAM_MEMBER_STATUS_CACHE_TTL = 30.0

async def _restore_group_spam_permissions(
    bot,
    chat_id: int,
    user_id: int,
    saved_permissions: str,
):
    """Restore permissions saved before the temporary mute."""

    try:
        # Ban-Shield: NEVER call restrict_chat_member on banned (kicked) or left users!
        cm_now = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        if str(getattr(cm_now, "status", "") or "").lower() in ("kicked", "banned", "left"):
            return True

        permissions = json.loads(saved_permissions)
        chat_permissions = ChatPermissions(**permissions)

        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            permissions=chat_permissions,
        )

        return True

    except Exception as exc:
        print(
            f"⚠️ SPAM PERMISSION RESTORE FAILED "
            f"chat={chat_id} user={user_id}: {exc!r}",
            flush=True,
        )
        return False


async def _safe_callback_answer(query, *args, **kwargs):
    # Stray Yakeen callback alert removed by Owner Phase V2
    try:
        await query.answer(*args, **kwargs)
    except BadRequest as exc:
        error_text = str(exc).lower()
        if "query is too old" in error_text or "query id is invalid" in error_text:
            print("ℹ️ Expired callback answer ignored.", flush=True)
            return
        raise


async def handle_group_spam_unmute_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle the UNMUTE button for a temporary group spam mute."""

    query = update.callback_query

    if query is None:
        return

    data = query.data or ""

    if not data.startswith("group_spam_unmute:"):
        return

    try:
        payload = data.split(":", 1)[1]
        chat_id_text, user_id_text = payload.split(":", 1)
        chat_id = int(chat_id_text)
        user_id = int(user_id_text)
    except (ValueError, IndexError):
        await _safe_callback_answer(query, 
            "🙂‍↔️ Invalid request.",
            show_alert=True,
        )
        return

    # Bot owner can always unmute. Other users must be
    # administrators or the creator of the target group.
    if (not _elisha_is_owner(query.from_user.id)):
        try:
            member = await context.bot.get_chat_member(
                chat_id,
                query.from_user.id,
            )
            if member.status not in ("administrator", "creator"):
                await _safe_callback_answer(query, 
                    "⛔ Group admins only.",
                    show_alert=True,
                )
                return
        except Exception as exc:
            print(
                f"⚠️ Could not verify unmute admin: {exc}",
                flush=True,
            )
            await _safe_callback_answer(query, 
                "🙂‍↔️ Could not verify admin permissions.",
                show_alert=True,
            )
            return

    await _safe_callback_answer(query)

    async with SessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    user_name,
                    reason,
                    saved_permissions
                FROM group_spam_restrictions
                WHERE chat_id = :chat_id
                  AND user_id = :user_id
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
            },
        )

        row = result.mappings().first()

    if row is None:
        print(
            "ℹ️ Unmute callback: restriction already ended.",
            flush=True,
        )

        try:
            await query.edit_message_reply_markup(
                reply_markup=None,
            )
        except Exception:
            pass

        return

    restored = await _restore_group_spam_permissions(
        context.bot,
        chat_id,
        user_id,
        row["saved_permissions"],
    )

    if not restored:
        print(
            "⚠️ Unmute callback: could not restore permissions.",
            flush=True,
        )
        return

    async with SessionLocal() as session:
        await session.execute(
            text(
                """
                DELETE FROM group_spam_restrictions
                WHERE chat_id = :chat_id
                  AND user_id = :user_id
                """
            ),
            {
                "chat_id": chat_id,
                "user_id": user_id,
            },
        )

        await session.commit()

    # Replace the original card with the manual-unmute confirmation.
    user_name = row["user_name"] or "User"
    reason = row["reason"] or "Spamming during group mute"

    confirmation = (
        "╭━━━━━━━━━━━━━━━━━━━━━━╮\n"
        "│   🔓 MUTE REMOVED\n"
        "╰━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"👤 𝗨𝘀𝗲𝗿: "
        f"<a href=\"tg://user?id={user_id}\">"
        f"{escape(user_name)}</a>\n\n"
        "⚠️ 𝗥𝗲𝗮𝘀𝗼𝗻\n"
        f"{escape(reason)}\n\n"
        "🛠️ 𝗔𝗰𝘁𝗶𝗼𝗻\n"
        "Mute removed manually"
    )

    try:
        await query.edit_message_text(
            confirmation,
            parse_mode="HTML",
        )
    except Exception as exc:
        print(
            f"⚠️ Could not update UNMUTE notification: {exc}",
            flush=True,
        )


async def _group_spam_expiry_worker(application):
    """Silently restore expired temporary mutes."""

    while True:
        try:
            now = datetime.now(
                timezone.utc
            ).replace(tzinfo=None)

            async with SessionLocal() as session:
                result = await session.execute(
                    text(
                        """
                        SELECT
                            chat_id,
                            user_id,
                            saved_permissions
                        FROM group_spam_restrictions
                        WHERE restricted_until <= :now
                        """
                    ),
                    {"now": now},
                )

                rows = result.mappings().all()

            for row in rows:
                restored = await _restore_group_spam_permissions(
                    application.bot,
                    int(row["chat_id"]),
                    int(row["user_id"]),
                    row["saved_permissions"],
                )

                if not restored:
                    continue

                async with SessionLocal() as session:
                    await session.execute(
                        text(
                            """
                            DELETE FROM group_spam_restrictions
                            WHERE chat_id = :chat_id
                              AND user_id = :user_id
                            """
                        ),
                        {
                            "chat_id": int(row["chat_id"]),
                            "user_id": int(row["user_id"]),
                        },
                    )

                    await session.commit()

                # IMPORTANT:
                # Automatic expiry is intentionally silent.
                # No Telegram message is sent here.

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            print(
                f"⚠️ SPAM EXPIRY WORKER ERROR: {exc!r}",
                flush=True,
            )

        await asyncio.sleep(10)



async def _get_spam_member_status(bot, chat_id: int, user_id: int):
    loop = asyncio.get_running_loop()
    now = loop.time()
    key = (chat_id, user_id)

    cached = _SPAM_MEMBER_STATUS_CACHE.get(key)
    if cached is not None:
        status, cached_at = cached
        if now - cached_at < _SPAM_MEMBER_STATUS_CACHE_TTL:
            return status

    # Reuse an in-flight lookup for this same member.
    task = _SPAM_MEMBER_STATUS_INFLIGHT.get(key)
    if task is None:
        async def fetch_status():
            try:
                member = await bot.get_chat_member(
                    chat_id=chat_id,
                    user_id=user_id,
                )
                status = member.status
                _SPAM_MEMBER_STATUS_CACHE[key] = (
                    status,
                    loop.time(),
                )
                return status
            except asyncio.CancelledError:
                raise
            except Exception:
                return None

        task = asyncio.create_task(fetch_status())
        _SPAM_MEMBER_STATUS_INFLIGHT[key] = task

    try:
        return await task
    finally:
        if _SPAM_MEMBER_STATUS_INFLIGHT.get(key) is task and task.done():
            _SPAM_MEMBER_STATUS_INFLIGHT.pop(key, None)




async def _get_elisha_invite_link(bot, chat_id: int):
    """Generate an invite link when ELISHA has admin rights."""
    try:
        member = await bot.get_chat_member(
            chat_id=chat_id,
            user_id=bot.id,
        )

        if member.status not in ("administrator", "creator"):
            return None

        try:
            invite = await bot.create_chat_invite_link(
                chat_id=chat_id,
                name="ELISHA",
            )
            return invite.invite_link
        except Exception:
            try:
                return await bot.export_chat_invite_link(chat_id)
            except Exception:
                return None

    except Exception:
        return None


def _mention_entity(text, user, entities):
    """Add a native Telegram text_mention entity."""
    if not user:
        return text

    start = sum(len(x.encode("utf-16-le")) // 2 for x in text.splitlines(True)[:-1])

    # Find the last line's UTF-16 offset.
    line_start = text.rfind("\n") + 1
    offset = len(text[:line_start].encode("utf-16-le")) // 2

    name = user.full_name or "Unknown"

    entities.append(
        MessageEntity(
            type="text_mention",
            offset=offset,
            length=len(name.encode("utf-16-le")) // 2,
            user=user,
        )
    )
    return text


# Saved group invite links for the owner's Rejoin button.
ELISHA_REJOIN_LINKS_FILE = Path(__file__).resolve().parents[2] / "elisha_rejoin_links.json"


def _load_elisha_rejoin_links():
    try:
        return json.loads(ELISHA_REJOIN_LINKS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_elisha_rejoin_link(chat_id, link):
    data = _load_elisha_rejoin_links()
    data[str(chat_id)] = link
    ELISHA_REJOIN_LINKS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


# Owner manual invite-link submission state.
_PENDING_REJOIN_LINKS = {}


def _is_telegram_invite_link(value):
    value = (value or "").strip()
    return (
        value.startswith("https://t.me/")
        or value.startswith("https://telegram.me/")
        or value.startswith("http://t.me/")
    )


async def _get_elisha_admins(bot, chat_id: int):
    """Get owner/admin users for the owner report."""
    try:
        admins = await bot.get_chat_administrators(chat_id)

        owner_users = []
        admin_users = []

        for item in admins:
            if item.status == "creator":
                owner_users.append(item.user)
            else:
                admin_users.append(item.user)

        return owner_users, admin_users

    except Exception:
        return [], []


def _add_mention_line(lines, entities, user):
    """Append a clickable native Telegram mention line."""
    name = user.full_name or "Unknown"
    username = (
        f"@{user.username}"
        if user.username
        else "No username"
    )

    current = "".join(lines)

    # Entity offset must be relative to the complete message.
    offset = len(current.encode("utf-16-le")) // 2

    line = f"• {name} — {username}\n"
    name_offset = offset + len("• ".encode("utf-16-le")) // 2

    entities.append(
        MessageEntity(
            type="text_mention",
            offset=name_offset,
            length=len(name.encode("utf-16-le")) // 2,
            user=user,
        )
    )

    lines.append(line)


async def _send_elisha_group_report(
    context: ContextTypes.DEFAULT_TYPE,
    chat,
    added_by=None,
    *,
    title="👋 I was just added to a new group!",
):
    """Send ELISHA's complete group status using native Telegram mentions."""
    bot = context.bot

    try:
        bot_member = await bot.get_chat_member(
            chat_id=chat.id,
            user_id=bot.id,
        )
        is_admin = bot_member.status in ("administrator", "creator")
    except Exception:
        is_admin = False

    owner_users, admin_users = await _get_elisha_admins(
        bot,
        chat.id,
    )

    invite_link = None

    if is_admin:
        invite_link = await _get_elisha_invite_link(
            bot,
            chat.id,
        )
        if invite_link:
            try:
                _save_elisha_rejoin_link(chat.id, invite_link)
            except Exception as exc:
                print(f"Could not save ELISHA rejoin link: {exc}")

    lines = []
    entities = []

    lines.append(f"{title}\n\n")
    lines.append(f"📌 Group: {chat.title or 'Unknown'}\n")
    lines.append(f"🆔 Chat ID: {chat.id}\n\n")

    if added_by is not None:
        lines.append("👤 Added by:\n")
        _add_mention_line(lines, entities, added_by)
        lines.append(f"• User ID: {added_by.id}\n\n")

    lines.append("👑 Owner:\n")
    if owner_users:
        for user in owner_users:
            _add_mention_line(lines, entities, user)
    else:
        lines.append("• Unknown\n")
    lines.append("\n")

    lines.append("🛡️ Admins:\n")
    if admin_users:
        for user in admin_users:
            _add_mention_line(lines, entities, user)
    else:
        lines.append("• No other admins\n")
    lines.append("\n")

    lines.append("🤖 ELISHA Status: Fully Active\n")
    lines.append("🔐 Owner Approval: Not Required\n")
    lines.append("⚡ Features: Enabled Automatically\n\n")

    lines.append("🔗 Group Link:\n")
    if invite_link:
        lines.append(f"{invite_link}\n\n")
    elif is_admin:
        lines.append("⚠️ Could not generate an invite link.\n\n")
    else:
        lines.append("⚠️ Need admin rights to generate link.\n\n")

    lines.append("💗 ELISHA • Personal Bot\n")
    lines.append(
        "I’m configured to run in my owner’s groups "
        "and trusted spaces."
    )

    text = "".join(lines)

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🚪 Leave Group",
                callback_data=f"elisha_leave_group:{chat.id}",
            )
        ]
    ])

    try:
        await bot.send_message(
            chat_id=OWNER_ID,
            text=text,
            entities=entities,
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        print(
            f"⚠️ Could not send ELISHA group report: {exc}"
        )


async def handle_my_chat_member(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    member_update = update.my_chat_member

    if member_update is None:
        return

    chat = member_update.chat
    new_status = member_update.new_chat_member.status
    old_status = member_update.old_chat_member.status

    # Optional personal-bot protection for newly joined groups/channels.
    if (
        chat.type in ("group", "supergroup", "channel")
        and old_status in ("left", "kicked")
        and new_status in ("member", "administrator")
        and _autoleave_is_enabled()
    ):
        from html import escape as html_escape

        def user_mention(user, fallback="Unknown"):
            if not user:
                return html_escape(fallback)
            name = html_escape(getattr(user, "full_name", None) or fallback)
            return f'<a href="tg://user?id={user.id}">{name}</a>'

        actor = member_update.from_user
        actor_name = getattr(actor, "full_name", None) or "Unavailable"
        actor_username = (
            f"@{actor.username}" if actor and actor.username else "Unavailable"
        )
        actor_id = str(actor.id) if actor else "Unavailable"
        actor_mention = user_mention(actor, "Unavailable")

        admin_lines = []
        creator_line = "Unavailable"
        admin_count = "Unavailable"

        try:
            admins = await context.bot.get_chat_administrators(chat_id=chat.id)
            admin_count = str(len(admins))

            for admin in admins:
                u = admin.user
                username = f"@{u.username}" if u.username else "No username"
                entry = (
                    f"• {user_mention(u)} ({html_escape(username)})"
                    f" — ID: <code>{u.id}</code>, role: "
                    f"{html_escape(admin.status)}"
                )
                admin_lines.append(entry)

                if admin.status == "creator":
                    creator_line = (
                        f"{user_mention(u)} ({html_escape(username)})"
                        f" — ID: <code>{u.id}</code>"
                    )

        except Exception as exc:
            admin_lines.append(
                f"Admin list unavailable: {html_escape(str(exc)[:300])}"
            )

        title = html_escape(getattr(chat, "title", None) or "Unknown")
        now_text = datetime.now(IST).strftime("%d %b %Y, %I:%M:%S %p IST")

        try:
            await context.bot.send_message(
                chat_id=chat.id,
                text=(
                    "This is a personal bot. Please don't add me to "
                    "groups or channels. I'm leaving now."
                ),
            )
        except Exception as exc:
            print(f"Auto-leave warning failed for {chat.id}: {exc}")

        leave_status = "SUCCESS"
        leave_error = ""

        try:
            await context.bot.leave_chat(chat_id=chat.id)
            print(f"Auto-left chat {chat.id} ({chat.type})")
            await _stop_group_background_runtime(chat.id)
        except Exception as exc:
            leave_status = "FAILED"
            leave_error = str(exc)

        admin_text = "\n".join(admin_lines) if admin_lines else "Unavailable"
        report = (
            "🚪 <b>ELISHA AUTO-LEAVE REPORT</b>\n\n"
            f"📌 Chat: {title}\n"
            f"🏷️ Type: {html_escape(chat.type)}\n"
            f"🆔 Chat ID: <code>{chat.id}</code>\n"
            f"🕒 Time: {now_text}\n\n"
            "👤 <b>ADDED BY</b>\n"
            f"Name: {actor_mention}\n"
            f"Username: {html_escape(actor_username)}\n"
            f"User ID: <code>{actor_id}</code>\n\n"
            "👑 <b>CHAT CREATOR / OWNER</b>\n"
            f"{creator_line}\n\n"
            f"🛡️ Total admins: {admin_count}\n"
            "📋 <b>ADMIN DETAILS</b>\n"
            f"{admin_text}\n\n"
            f"🤖 Bot status on update: {html_escape(new_status)}\n"
            f"🚪 Leave status: {leave_status}"
        )

        if leave_error:
            report += f"\n⚠️ Leave error: {html_escape(leave_error[:300])}"

        if len(report) > 3900:
            report = report[:3600] + "\n\n(Admin list truncated to fit Telegram message limit.)"

        for owner_id in OWNER_IDS:
            try:
                await context.bot.send_message(
                    chat_id=owner_id,
                    text=report,
                    parse_mode="HTML",
                )
            except Exception as exc:
                print(f"Could not DM auto-leave report to owner {owner_id}: {exc}")

        return

    # Preserve the existing group registration logic.
    if chat.type not in ("group", "supergroup"):
        return

    # ========================================================
    # ACTIVE GROUP — NO APPROVAL REQUIRED
    # ========================================================
    if new_status in ("member", "administrator"):
        try:
            async with SessionLocal() as session:
                group_service = GroupService(session)

                group = await group_service.register_group(
                    group_id=chat.id,
                    title=chat.title or "Unknown",
                    chat_type=chat.type,
                )

                await group_service.set_bot_admin_status(
                    chat.id,
                    new_status == "administrator",
                )

                # ELISHA personal-bot mode:
                # every group becomes active immediately.
                group.is_approved = True
                await session.commit()

        except Exception as exc:
            try:
                await context.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(
                        "⚠️ <b>ELISHA Group Registration Error</b>\n\n"
                        f"📌 Group: {escape(chat.title or 'Unknown')}\n"
                        f"🆔 Chat ID: <code>{chat.id}</code>\n\n"
                        f"Error: {escape(str(exc))}"
                    ),
                    parse_mode="HTML",
                )
            except Exception:
                pass

            return

    # ========================================================
    # BOT LEFT / KICKED
    # ========================================================
    elif new_status in ("left", "kicked"):
        try:
            async with SessionLocal() as session:
                group_service = GroupService(session)

                group = await group_service.get_group(chat.id)

                if group is not None:
                    group.is_bot_admin = False
                    group.is_approved = False
                    await session.commit()

        except Exception as exc:
            print(
                f"⚠️ Could not update removed ELISHA status: {exc}"
            )

        await _stop_group_background_runtime(chat.id)
        return

    # ========================================================
    # FIRST ADDITION TO GROUP
    # ========================================================
    if (
        old_status in ("left", "kicked")
        and new_status in ("member", "administrator")
    ):
        await _send_elisha_group_report(
            context,
            chat,
            member_update.from_user,
            title="👋 I was just added to a new group!",
        )
        return

    # ========================================================
    # BOT PROMOTED TO ADMIN
    # ========================================================
    if (
        old_status == "member"
        and new_status == "administrator"
    ):
        await _send_elisha_group_report(
            context,
            chat,
            None,
            title="👑 ELISHA was promoted to Admin!",
        )
        return

    # ========================================================
    # BOT ADMIN RIGHTS REMOVED
    # ========================================================
    if (
        old_status == "administrator"
        and new_status == "member"
    ):
        try:
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=(
                    "⚠️ <b>ELISHA Admin Rights Removed</b>\n\n"
                    f"📌 Group: {escape(chat.title or 'Unknown')}\n"
                    f"🆔 Chat ID: <code>{chat.id}</code>\n\n"
                    "🔐 Bot admin: No\n"
                    "🔗 Invite-link generation is unavailable "
                    "until ELISHA becomes admin again."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass

        return


async def handle_group_access_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if (not _elisha_is_owner(query.from_user.id)):
        return

    await query.answer()

    data = query.data or ""

    if ":" not in data:
        return

    action, group_id_text = data.split(":", 1)

    try:
        group_id = int(group_id_text)
    except ValueError:
        await query.edit_message_text(
            "🙂‍↔️ Invalid group ID."
        )
        return

    # ========================================================
    # REJOIN GROUP — show saved link or explain missing permissions
    # ========================================================
    if action == "elisha_rejoin_group":
        saved_link = _load_elisha_rejoin_links().get(str(group_id))

        if saved_link:
            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "🔗 Open Group Invite",
                    url=saved_link,
                )
            ]])
            await query.edit_message_reply_markup(reply_markup=keyboard)
            await query.answer("Tap Open Group Invite to rejoin.", show_alert=True)
        else:
            _PENDING_REJOIN_LINKS[OWNER_ID] = group_id
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=(
                    "🔄 <b>Rejoin Group</b>\\n\\n"
                    "Please send the invite link for this group in this chat.\\n"
                    "I’ll create a Join Group button for you.\\n\\n"
                    f"🆔 Group ID: <code>{group_id}</code>"
                ),
                parse_mode="HTML",
            )
            await query.answer("Send the group invite link in this DM.")
        return

    # ========================================================
    # LEAVE GROUP
    # ========================================================
    if action == "elisha_leave_group":
        try:
            chat = await context.bot.get_chat(group_id)
            group_name = chat.title or "Unknown Group"

            goodbye = (
                "👋 <b>I’m heading out now!</b>\n\n"
                "🤖 I’m <b>ELISHA</b>, a personal bot "
                "configured to run in my owner’s groups "
                "and trusted spaces.\n\n"
                "Thank you for having me here. 💗\n"
                "Keep studying and keep cracking NEET! 📚🔥\n\n"
                "— <b>ELISHA • Personal Bot</b>"
            )

            try:
                await context.bot.send_message(
                    chat_id=group_id,
                    text=goodbye,
                    parse_mode="HTML",
                )
            except Exception as exc:
                print(
                    f"⚠️ Could not send ELISHA goodbye: {exc}"
                )

            await context.bot.leave_chat(group_id)
            await _stop_group_background_runtime(group_id)

            try:
                async with SessionLocal() as session:
                    group_service = GroupService(session)
                    group = await group_service.get_group(group_id)

                    if group is not None:
                        group.is_bot_admin = False
                        group.is_approved = False
                        await session.commit()

            except Exception as exc:
                print(
                    f"⚠️ Could not update left group: {exc}"
                )

            confirmation = (
                "🚪 <b>ELISHA Left Group Successfully</b>\n\n"
                f"📌 Group: {escape(group_name)}\n"
                f"🆔 Chat ID: <code>{group_id}</code>\n\n"
                "🤖 ELISHA has successfully left the group.\n"
                "🔐 Personal-bot mode remains active.\n\n"
                "— <b>ELISHA</b>"
            )

            # Always show a Rejoin button after leaving.
            saved_link = _load_elisha_rejoin_links().get(str(group_id))

            if saved_link:
                rejoin_keyboard = InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "🔄 Rejoin Group",
                        url=saved_link,
                    )
                ]])
            else:
                rejoin_keyboard = InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "🔄 Rejoin Group",
                        callback_data=f"elisha_rejoin_group:{group_id}",
                    )
                ]])

            # Keep the original group report unchanged.
            # Send a separate Leave confirmation with the Rejoin button.
            try:
                await context.bot.send_message(
                    chat_id=OWNER_ID,
                    text=confirmation,
                    parse_mode="HTML",
                    reply_markup=rejoin_keyboard,
                )
            except Exception as exc:
                print(f"Could not send ELISHA leave confirmation: {exc}")

        except Exception as exc:
            try:
                await query.edit_message_text(
                    "🙂‍↔️ <b>Could not leave the group.</b>\n\n"
                    f"Error: {escape(str(exc))}",
                    parse_mode="HTML",
                )
            except Exception:
                pass


# ============================================================
# USER MENU ACCESS CONTROL
# ============================================================

# Permanent menu permissions.
MENU_ACCESS_FILE = Path(__file__).resolve().parents[2] / "menu_access.json"


def _load_approved_users():
    try:
        data = json.loads(MENU_ACCESS_FILE.read_text())
        return {
            OWNER_ID,
            *(int(uid) for uid in data.get("approved_users", [])),
        }
    except FileNotFoundError:
        return {OWNER_ID}
    except (ValueError, TypeError, json.JSONDecodeError, OSError) as exc:
        print(f"MENU_ACCESS_LOAD_ERROR: {exc}")
        return {OWNER_ID}


def _save_approved_users():
    MENU_ACCESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = MENU_ACCESS_FILE.with_suffix(".json.tmp")
    temporary.write_text(json.dumps({
        "approved_users": sorted(APPROVED_USERS - {OWNER_ID})
    }, indent=2))
    temporary.replace(MENU_ACCESS_FILE)


APPROVED_USERS = _load_approved_users()
PENDING_MENU_REQUESTS = set()


def has_menu_access(user_id: int) -> bool:
    return _elisha_is_owner(user_id) or user_id in APPROVED_USERS



async def request_menu_access(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    """Allow only the owner and permanently authorized users."""
    user = update.effective_user

    if user is None:
        return False

    if has_menu_access(user.id):
        return True

    message = update.effective_message
    if message is not None:
        await message.reply_text(
            "🔒 Menu access is restricted. "
            "Please contact the bot owner."
        )

    return False


async def handle_user_access_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Handle owner approval/rejection of menu access."""

    query = update.callback_query

    if query is None:
        return

    if (not _elisha_is_owner(query.from_user.id)):
        return

    await query.answer()

    data = query.data or ""

    if ":" not in data:
        return

    action, user_id_text = data.split(":", 1)

    try:
        user_id = int(user_id_text)
    except ValueError:
        await query.edit_message_text(
            "🙂‍↔️ Invalid user ID."
        )
        return

    PENDING_MENU_REQUESTS.discard(user_id)

    if action == "user_approve":
        APPROVED_USERS.add(user_id)
        _save_approved_users()

        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "╭━━━━━━━━━━━━━━━━━━━━━━╮\n"
                "│       ✦ <b>ELISHA</b>\n"
                "│         QUIZ BOT\n"
                "╰━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
                "🔓 <b>ACCESS GRANTED</b>\n\n"
                "Welcome to Elisha. 🎓\n\n"
                "Your access has been approved successfully.\n\n"
                "╭──────────────────────╮\n"
                "│  ⚡ <b>QUIZ CREATOR</b>\n"
                "│  🎮 <b>LIVE QUIZ</b>\n"
                "│  🏆 <b>PERFORMANCE</b>\n"
                "│  ⏱ <b>SCHEDULE</b>\n"
                "╰──────────────────────╯\n\n"
                "✨ <i>You're all set to begin.</i>"
            ),
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "📚  OPEN ELISHA  →",
                        callback_data="start_open_menu",
                    )
                ]
            ]),
        )

        await query.edit_message_text(
            "✅ User Approved\n\n"
            f"🆔 User ID: {user_id}\n\n"
            "The user has been notified and can now use /menu."
        )

    elif action == "user_reject":
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "🚫 Access Request Rejected\n\n"
                "Your request to access the Quiz Bot "
                "was not approved by the owner."
            ),
        )

        await query.edit_message_text(
            "🚫 User Rejected\n\n"
            f"🆔 User ID: {user_id}\n\n"
            "The user has been notified."
        )

# ============================================================
# OWNER GROUP MESSAGE MUTE CONTROL
# ============================================================

async def owner_mute_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Enable whole-group mute and synchronize Emergency Mute."""

    user = update.effective_user

    if user is None:
        return

    requested_group_id = None
    if context.args:
        try:
            requested_group_id = int(context.args[0])
        except ValueError:
            requested_group_id = None

    if requested_group_id is None or not can_manage_group_mute(
        user.id,
        requested_group_id,
    ):
        if update.effective_message:
            await update.effective_message.reply_text(
                "⛔ You don't have permission to manage group mute."
            )
        return

    if not context.args:
        await update.effective_message.reply_text(
            "🙂‍↔️ Please provide a group ID.\n\n"
            "Example:\n"
            "/mutegroup -1001234567890"
        )
        return

    try:
        group_id = int(context.args[0])
    except ValueError:
        await update.effective_message.reply_text(
            "🙂‍↔️ Invalid group ID."
        )
        return

    async with SessionLocal() as session:
        group_service = GroupService(session)
        group = await group_service.get_group(group_id)

        if group is None:
            await update.effective_message.reply_text(
                "🙂‍↔️ Group not found in the bot database.\n\n"
                f"🆔 {group_id}"
            )
            return

        try:
            bot_member = await context.bot.get_chat_member(
                chat_id=group_id,
                user_id=context.bot.id,
            )
        except Exception as exc:
            await update.effective_message.reply_text(
                "🙂‍↔️ Could not access this group.\n\n"
                f"Error: {exc}"
            )
            return

        if bot_member.status != "administrator":
            await update.effective_message.reply_text(
                "🙂‍↔️ Bot is not an administrator in this group."
            )
            return

        if not bot_member.can_delete_messages:
            await update.effective_message.reply_text(
                "🙂‍↔️ Bot does not have permission to delete messages."
            )
            return

        await group_service.set_mute(
            group_id,
            True,
        )

        group_title = group.title

    # Keep Emergency Mute synchronized with whole-group mute.
    await set_group_emergency_mute(
        group_id,
        enabled=True,
        muted_by=user.id,
    )
    await refresh_topic_mute_cache()
    await refresh_admin_status_cache(context.bot, group_id)

    await update.effective_message.reply_text(
        (
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
            "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
            "Silence has fallen — study mode activated, not a peep till it's over! 🤫✨\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}\n\n"
            "by ✘\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    )


async def owner_unmute_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Disable whole-group mute and synchronize Emergency Mute."""

    user = update.effective_user

    if user is None:
        return

    requested_group_id = None
    if context.args:
        try:
            requested_group_id = int(context.args[0])
        except ValueError:
            requested_group_id = None

    if requested_group_id is None or not can_manage_group_mute(
        user.id,
        requested_group_id,
    ):
        if update.effective_message:
            await update.effective_message.reply_text(
                "⛔ You don't have permission to manage group mute."
            )
        return

    if not context.args:
        await update.effective_message.reply_text(
            "🙂‍↔️ Please provide a group ID.\n\n"
            "Example:\n"
            "/unmutegroup -1001234567890"
        )
        return

    try:
        group_id = int(context.args[0])
    except ValueError:
        await update.effective_message.reply_text(
            "🙂‍↔️ Invalid group ID."
        )
        return

    async with SessionLocal() as session:
        group_service = GroupService(session)
        group = await group_service.get_group(group_id)

        if group is None:
            await update.effective_message.reply_text(
                "🙂‍↔️ Group not found in the bot database.\n\n"
                f"🆔 {group_id}"
            )
            return

        await group_service.set_mute(
            group_id,
            False,
        )

        group_title = group.title

    # Keep Emergency Mute synchronized with whole-group mute.
    await set_group_emergency_mute(
        group_id,
        enabled=False,
    )
    await refresh_topic_mute_cache()

    await update.effective_message.reply_text(
        (
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
            "🔊 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔊\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏғғ\n"
            "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
            "The silence is over — the group is free to speak again! 🌸💬✨\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}\n\n"
            "by ✘\n\n"
            "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )
    )


# ============================================================
# GROUP ADMIN/OWNER: Elisha MUTE WHOLE GROUP
# ============================================================

async def handle_excepexamtopic_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Exempt (or re-include) the current forum topic or General from Emergency Mute."""
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    user = message.from_user
    sender_chat = message.sender_chat

    actor_id = user.id if user is not None else None
    sender_chat_id = sender_chat.id if sender_chat is not None else None

    if not await can_manage_group_moderation(
        context.bot,
        chat.id,
        actor_id,
        sender_chat_id=sender_chat_id,
    ):
        await message.reply_text(
            "⛔ You don't have permission to manage Emergency Mute topic exemptions."
        )
        return

    thread_id = message.message_thread_id or 1
    is_exempt = await toggle_exempt_topic(
        chat.id,
        thread_id,
        actor_id=actor_id,
    )
    await refresh_topic_mute_cache()

    topic_label = "General topic" if thread_id == 1 else f"this forum topic (#{thread_id})"

    if is_exempt:
        await message.reply_text(
            f"🛡️ <b>Exempted from Emergency Mute</b>\n\n"
            f"📌 {topic_label.capitalize()} will stay <b>unmuted</b> even when "
            f"Emergency Mute or <code>Elisha mute whole group</code> is ON.\n\n"
            f"<i>Run /Excepexamtopic here again to remove this exemption.</i>",
            parse_mode="HTML",
        )
    else:
        await message.reply_text(
            f"🔇 <b>Exemption Removed</b>\n\n"
            f"📌 {topic_label.capitalize()} will now be <b>muted</b> whenever "
            f"Emergency Mute or <code>Elisha mute whole group</code> is ON.",
            parse_mode="HTML",
        )


async def handle_elisha_group_mute_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Activate or clear whole-group mute for all saved forum topics."""
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    text_value = (message.text or "").strip()

    timed_match = re.fullmatch(
        r"Elisha\s+mute\s+whole\s+group\s+till\s+"
        r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)",
        text_value,
        re.IGNORECASE,
    )

    mute_command = text_value.lower() == "elisha mute whole group"
    unmute_command = text_value.lower() == "elisha unmute whole group"

    if not (mute_command or timed_match or unmute_command):
        return

    user = message.from_user
    sender_chat = message.sender_chat

    actor_id = user.id if user is not None else None
    sender_chat_id = (
        sender_chat.id
        if sender_chat is not None
        else None
    )

    if not await can_manage_group_moderation(
        context.bot,
        chat.id,
        actor_id,
        sender_chat_id=sender_chat_id,
    ):
        return

    mute_until = None

    if timed_match:
        hour = int(timed_match.group(1))
        minute = int(timed_match.group(2) or 0)
        am_pm = timed_match.group(3).upper()

        if hour < 1 or hour > 12 or minute > 59:
            await message.reply_text("🙂‍↔️ Invalid time.")
            return

        if am_pm == "PM" and hour != 12:
            hour += 12
        elif am_pm == "AM" and hour == 12:
            hour = 0

        now = datetime.now(IST)
        target = datetime.combine(
            now.date(),
            time(hour, minute),
            tzinfo=IST,
        )

        if target <= now:
            target += timedelta(days=1)

        mute_until = target.astimezone(timezone.utc).replace(tzinfo=None)

    if unmute_command:
        _has_topics, is_currently_muted, _admins_exempt = await get_group_emergency_state(chat.id)
        if not is_currently_muted:
            await message.reply_text(
                "☆ ✻ ⋆⁺\n"
                "🔊🌸 the group is already open~ 🌸🔊\n\n"
                "💌 Emergency Mute is already OFF right now, hehe!\n\n"
                "☆ ✻ ⋆⁺"
            )
            return

        await set_group_emergency_mute(
            chat.id,
            enabled=False,
        )
        await refresh_topic_mute_cache()

        actor_name = (
            user.full_name if user is not None
            else (sender_chat.title if sender_chat is not None else "an admin")
        )
        mention_prefix = (
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n"
            "🔊 𝓒𝓱𝓪𝓽'𝓼 𝓞𝓹𝓮𝓷 🔊\n"
            "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴀʟʟ ᴄʟᴇᴀʀ\n"
            "｡ ❁ ˚ ✧ ˚ ❁ ｡\n\n"
        )
        quote_text = "🚀 the group is free to speak again~"
        unmute_text = (
            mention_prefix
            + quote_text + "\n\n"
            + "by " + actor_name + "\n\n"
            + "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        )

        quote_offset = len(mention_prefix.encode("utf-16-le")) // 2
        credit_text = "by " + actor_name
        credit_offset = len(
            (mention_prefix + quote_text + "\n\n").encode("utf-16-le")
        ) // 2
        credit_prefix = mention_prefix + quote_text + "\n\nby "

        signature_text = "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
        signature_offset = len(
            (mention_prefix + quote_text + "\n\n"
             + credit_text + "\n\n").encode("utf-16-le")
        ) // 2

        mention_entities = [
            MessageEntity(
                type=MessageEntity.BLOCKQUOTE,
                offset=quote_offset,
                length=len(quote_text.encode("utf-16-le")) // 2,
            ),
            MessageEntity(
                type=MessageEntity.BLOCKQUOTE,
                offset=credit_offset,
                length=len(credit_text.encode("utf-16-le")) // 2,
            ),
            MessageEntity(
                type=MessageEntity.BLOCKQUOTE,
                offset=signature_offset,
                length=len(signature_text.encode("utf-16-le")) // 2,
            ),
        ]

        if user is not None:
            mention_entities.append(
                MessageEntity(
                    type=MessageEntity.TEXT_MENTION,
                    offset=len(credit_prefix.encode("utf-16-le")) // 2,
                    length=len(actor_name.encode("utf-16-le")) // 2,
                    user=user,
                )
            )

        await context.bot.send_message(
            chat_id=chat.id,
            message_thread_id=message.message_thread_id,
            text=unmute_text,
            entities=mention_entities,
        )
        return

    # Mute all topics & General by default (except /Excepexamtopic topics).
    activation_until = mute_until if mute_until is not None else datetime.max
    await set_group_emergency_mute(
        chat.id,
        enabled=True,
        mute_until=activation_until,
        muted_by=actor_id,
    )
    await refresh_topic_mute_cache()
    await refresh_admin_status_cache(context.bot, chat.id)

    actor_name = (
        user.full_name if user is not None
        else (sender_chat.title if sender_chat is not None else "an admin")
    )

    header = (
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n"
        "🔇 𝓠𝓾𝓲𝓮𝓽 𝓜𝓸𝓭𝓮 🔇\n"
        "ǫᴜɪᴇᴛ ᴍᴏᴅᴇ · ᴏɴ\n"
        "·˚ ✦ ˚· ☾ ·˚ ✦ ˚·\n\n"
    )

    quote_text = (
        "Silence has fallen — study mode activated, "
        "not a peep till it's over! 🤫✨"
    )

    mute_text = header + quote_text + "\n\n"
    mention_entities = [
        MessageEntity(
            type=MessageEntity.BLOCKQUOTE,
            offset=len(header.encode("utf-16-le")) // 2,
            length=len(quote_text.encode("utf-16-le")) // 2,
        )
    ]

    if mute_until is not None:
        display_time = mute_until.replace(
            tzinfo=timezone.utc
        ).astimezone(IST).strftime("%-I:%M %p")

        timed_text = f"⏳ Reopening at: {display_time} IST"
        timed_offset = len(mute_text.encode("utf-16-le")) // 2

        mute_text += timed_text + "\n\n"
        mention_entities.append(
            MessageEntity(
                type=MessageEntity.BLOCKQUOTE,
                offset=timed_offset,
                length=len(timed_text.encode("utf-16-le")) // 2,
            )
        )

    credit_text = "by " + actor_name
    credit_offset = len(mute_text.encode("utf-16-le")) // 2
    credit_prefix = mute_text + "by "
    mute_text += credit_text + "\n\n"

    signature_text = "— 𝓔𝓵𝓲𝓼𝓱𝓪 ✨"
    signature_offset = len(mute_text.encode("utf-16-le")) // 2
    mute_text += signature_text

    mention_entities.append(
        MessageEntity(
            type=MessageEntity.BLOCKQUOTE,
            offset=credit_offset,
            length=len(credit_text.encode("utf-16-le")) // 2,
        )
    )
    mention_entities.append(
        MessageEntity(
            type=MessageEntity.BLOCKQUOTE,
            offset=signature_offset,
            length=len(signature_text.encode("utf-16-le")) // 2,
        )
    )

    if user is not None:
        mention_entities.append(
            MessageEntity(
                type=MessageEntity.TEXT_MENTION,
                offset=len(credit_prefix.encode("utf-16-le")) // 2,
                length=len(actor_name.encode("utf-16-le")) // 2,
                user=user,
            )
        )

    await message.reply_text(mute_text, entities=mention_entities)

async def _timed_group_delete(message):
    """Delete a message, ignoring the expected already-missing race."""
    started = asyncio.get_running_loop().time()
    try:
        await message.delete()
    except BadRequest as exc:
        if "message to delete not found" in str(exc).lower():
            return
        raise
    finally:
        elapsed = asyncio.get_running_loop().time() - started
        if elapsed >= 0.5:
            print(
                f"GROUP_TIMING stage=message_delete "
                f"seconds={elapsed:.3f}",
                flush=True,
            )


async def _get_topic_mute_state(chat_id: int, thread_id: int):
    """Return cached topic state, coalescing concurrent DB refreshes."""
    key = (chat_id, thread_id)
    loop = asyncio.get_running_loop()

    def cache_is_fresh(entry):
        return (
            entry is not None
            and loop.time() - entry["time"] < 60.0
        )

    cached = _TOPIC_MUTE_CACHE.get(key)
    if cache_is_fresh(cached):
        return cached

    lock = _TOPIC_MUTE_LOCKS.setdefault(key, asyncio.Lock())

    try:
        async with lock:
            cached = _TOPIC_MUTE_CACHE.get(key)
            if cache_is_fresh(cached):
                return cached

            generation = _TOPIC_MUTE_GENERATION.get(key, 0)

            async with SessionLocal() as session:
                topic_result = await session.execute(
                    select(GroupTopicMute).where(
                        GroupTopicMute.chat_id == chat_id,
                        GroupTopicMute.thread_id == thread_id,
                    )
                )
                topic_mute = topic_result.scalar_one_or_none()

                emergency_result = await session.execute(
                    select(EmergencyMuteSetting).where(
                        EmergencyMuteSetting.chat_id == chat_id,
                        EmergencyMuteSetting.thread_id == thread_id,
                    )
                )
                emergency_setting = emergency_result.scalar_one_or_none()

            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            mute_until_value = (
                topic_mute.mute_until if topic_mute is not None else None
            )

            if isinstance(mute_until_value, str):
                mute_until_value = datetime.fromisoformat(
                    mute_until_value.replace("Z", "+00:00")
                )

            if (
                mute_until_value is not None
                and mute_until_value.tzinfo is not None
            ):
                mute_until_value = mute_until_value.astimezone(
                    timezone.utc
                ).replace(tzinfo=None)

            state = {
                "time": loop.time(),
                "active": (
                    mute_until_value is not None
                    and now_utc < mute_until_value
                ),
                "mute_until": mute_until_value,
                "emergency_enabled": bool(
                    emergency_setting is not None
                    and emergency_setting.enabled
                    and topic_mute is not None
                ),
                "admins_exempt": bool(
                    emergency_setting is not None
                    and emergency_setting.admins_exempt
                ),
            }

            # Do not cache stale results if settings changed during the query.
            if _TOPIC_MUTE_GENERATION.get(key, 0) == generation:
                _TOPIC_MUTE_CACHE[key] = state

            return state
    finally:
        if not lock.locked() and _TOPIC_MUTE_LOCKS.get(key) is lock:
            _TOPIC_MUTE_LOCKS.pop(key, None)


# Bounded batch deletion: at most 100 IDs per Telegram request.
# Fast bounded deletion pipeline. Telegram accepts up to 100 IDs per call;
# batches of 20 reduce queue latency while keeping each request compact.
_GROUP_DELETE_BATCH_SIZE = 100
_GROUP_DELETE_QUEUE_MAXSIZE = 5000
_GROUP_DELETE_BATCH_WINDOW = 0.15
_GROUP_DELETE_WORKER_COUNT = 3


async def start_group_delete_workers(application):
    """Start the bounded Bot API queue and optional personal Telethon lane."""
    existing = application.bot_data.get("group_delete_workers")
    if existing and any(not task.done() for task in existing):
        return

    # Bot API only: do not initialize or use the personal Telethon account.
    personal_client = None
    print("GROUP_DELETE_PERSONAL_DISABLED: Bot API only", flush=True)

    application.bot_data["personal_delete_client"] = personal_client

    queue = asyncio.Queue(maxsize=_GROUP_DELETE_QUEUE_MAXSIZE)
    application.bot_data["group_delete_queue"] = queue
    application.bot_data["group_delete_workers"] = [
        asyncio.create_task(
            _group_delete_batch_worker(application, queue, worker_id),
            name=f"group-delete-batch-{worker_id}",
        )
        for worker_id in range(_GROUP_DELETE_WORKER_COUNT)
    ]

    print(
        "GROUP_DELETE_BATCH started "
        f"workers={_GROUP_DELETE_WORKER_COUNT} "
        f"batch_size={_GROUP_DELETE_BATCH_SIZE} "
        f"queue_limit={_GROUP_DELETE_QUEUE_MAXSIZE} "
        f"personal_lane={'ON' if personal_client else 'OFF'}",
        flush=True,
    )


async def stop_group_delete_workers(application):
    """Drain queued deletions, then disconnect the personal client."""
    workers = application.bot_data.pop("group_delete_workers", [])
    queue = application.bot_data.get("group_delete_queue")

    if workers and queue is not None:
        # Sentinels follow the queued messages, so workers drain before exit.
        for _ in workers:
            await queue.put(None)

        await asyncio.gather(*workers, return_exceptions=True)
        application.bot_data.pop("group_delete_queue", None)
        print("GROUP_DELETE_BATCH stopped cleanly", flush=True)

    client = application.bot_data.pop("personal_delete_client", None)
    application.bot_data.pop("personal_delete_entity_cache", None)

    if client is not None:
        try:
            await client.disconnect()
            print("GROUP_DELETE_PERSONAL disconnected", flush=True)
        except Exception as exc:
            print(
                f"GROUP_DELETE_PERSONAL disconnect warning: {exc!r}",
                flush=True,
            )


async def _resolve_personal_delete_entity(application, client, chat_id):
    """Resolve and cache a chat entity for the personal Telethon session."""
    cache = application.bot_data.setdefault(
        "personal_delete_entity_cache", {}
    )

    if chat_id in cache:
        return cache[chat_id]

    try:
        entity = await client.get_input_entity(chat_id)
        cache[chat_id] = entity
        return entity
    except Exception:
        pass

    # A newly-created session might not have this group's access hash cached.
    # Search dialogs only when direct resolution fails.
    async for dialog in client.iter_dialogs():
        if dialog.id == chat_id:
            entity = await client.get_input_entity(dialog.entity)
            cache[chat_id] = entity
            return entity

    raise ValueError(
        f"Personal account cannot resolve chat_id={chat_id}"
    )


async def _delete_group_batch_personal(application, client, chat_id, items):
    """Delete this lane's distinct IDs; fall back to Bot API if needed."""
    if not items:
        return

    ids = [message_id for message_id, _user_id in items]
    started = asyncio.get_running_loop().time()

    try:
        entity = await _resolve_personal_delete_entity(
            application, client, chat_id
        )
        await client.delete_messages(entity, ids)

        print(
            f"GROUP_DELETE_PERSONAL_OK chat={chat_id} count={len(ids)}",
            flush=True,
        )
        return

    except asyncio.CancelledError:
        raise

    except Exception as exc:
        print(
            f"GROUP_DELETE_PERSONAL_FAILED chat={chat_id} "
            f"count={len(ids)} error={exc!r}; using bot fallback",
            flush=True,
        )

        # The personal request may have reached Telegram before a network
        # error. Retrying through Bot API is intentional: deleting an already
        # deleted message is generally harmless, while losing the queue item
        # would leave the message undeleted.
        await _delete_group_batch(application, chat_id, items)

    finally:
        elapsed = asyncio.get_running_loop().time() - started
        if elapsed >= 0.25:
            print(
                f"GROUP_TIMING stage=personal_delete chat={chat_id} "
                f"count={len(ids)} seconds={elapsed:.3f}",
                flush=True,
            )


async def _delete_group_batch(application, chat_id, items):
    """Delete a Bot API batch, retrying rate limits and transient errors."""
    if not items:
        return

    ids = [message_id for message_id, _user_id in items]
    started = asyncio.get_running_loop().time()

    try:
        for attempt in range(3):
            try:
                await application.bot.delete_messages(
                    chat_id=chat_id,
                    message_ids=ids,
                )
                return

            except asyncio.CancelledError:
                raise

            except RetryAfter as exc:
                wait = max(0.1, float(exc.retry_after)) + 0.05
                print(
                    f"GROUP_DELETE_RATE_LIMIT chat={chat_id} "
                    f"count={len(ids)} wait={wait:.2f}s "
                    f"attempt={attempt + 1}",
                    flush=True,
                )
                if attempt >= 2:
                    raise
                await asyncio.sleep(wait)

            except (TimedOut, NetworkError):
                if attempt >= 2:
                    raise
                await asyncio.sleep(0.10 * (attempt + 1))

    except asyncio.CancelledError:
        raise

    except Exception as exc:
        print(
            f"GROUP_DELETE_BATCH_FAILED chat={chat_id} "
            f"count={len(ids)} error={exc!r}",
            flush=True,
        )

    finally:
        elapsed = asyncio.get_running_loop().time() - started
        if elapsed >= 0.25:
            print(
                f"GROUP_TIMING stage=batch_delete chat={chat_id} "
                f"count={len(ids)} seconds={elapsed:.3f}",
                flush=True,
            )


async def _group_delete_batch_worker(application, queue, worker_id):
    """Use personal deletion normally; switch to Bot API for large backlogs."""
    loop = asyncio.get_running_loop()
    bot_backlog_mode = False

    while True:
        batch = []
        stop_after_batch = False

        try:
            first = await queue.get()
        except asyncio.CancelledError:
            raise

        if first is None:
            queue.task_done()
            break

        batch.append(first)

        # Switch to Bot API when more than 5 messages are queued, including this item.
        if bot_backlog_mode or len(batch) + queue.qsize() > 5:
            bot_backlog_mode = True

            # Snapshot and collect all currently waiting items immediately.
            drain_count = queue.qsize()
            for _ in range(drain_count):
                try:
                    item = queue.get_nowait()
                except asyncio.QueueEmpty:
                    break

                if item is None:
                    queue.task_done()
                    stop_after_batch = True
                    break

                batch.append(item)

        else:
            # Normal-load batching: allow a short window to combine arrivals.
            deadline = loop.time() + _GROUP_DELETE_BATCH_WINDOW

            while len(batch) < _GROUP_DELETE_BATCH_SIZE:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break

                try:
                    item = await asyncio.wait_for(
                        queue.get(), timeout=remaining
                    )
                except asyncio.TimeoutError:
                    break

                if item is None:
                    queue.task_done()
                    stop_after_batch = True
                    break

                batch.append(item)

            # If a large backlog formed during the collection window,
            # switch immediately to Bot API and drain the waiting queue.
            if len(batch) + queue.qsize() > 5:
                bot_backlog_mode = True
                drain_count = queue.qsize()

                for _ in range(drain_count):
                    try:
                        item = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break

                    if item is None:
                        queue.task_done()
                        stop_after_batch = True
                        break

                    batch.append(item)

        grouped = {}
        for chat_id, message_id, user_id in batch:
            grouped.setdefault(chat_id, []).append(
                (message_id, user_id)
            )

        pending = queue.qsize()
        mode = "BOT_BACKLOG" if bot_backlog_mode else "PERSONAL"

        print(
            f"GROUP_DELETE_BATCH_READY worker={worker_id} "
            f"batch_size={len(batch)} pending={pending} "
            f"chats={len(grouped)} mode={mode}",
            flush=True,
        )

        try:
            personal_client = application.bot_data.get(
                "personal_delete_client"
            )

            if bot_backlog_mode:
                # Bot account only. Telegram accepts at most 100 IDs
                # per delete request, so split each chat into chunks of 100.
                semaphore = asyncio.Semaphore(100)
                jobs = []

                async def delete_chunk(chat_id, chunk):
                    async with semaphore:
                        await _delete_group_batch(
                            application, chat_id, chunk
                        )

                for chat_id, items in grouped.items():
                    for start in range(0, len(items), 100):
                        chunk = items[start:start + 100]
                        jobs.append(delete_chunk(chat_id, chunk))

                if jobs:
                    await asyncio.gather(*jobs)

            else:
                # Normal load: personal account handles the whole batch.
                for chat_id, items in grouped.items():
                    if personal_client is not None:
                        await _delete_group_batch_personal(
                            application,
                            personal_client,
                            chat_id,
                            items,
                        )
                    else:
                        # Safe fallback if the personal session is unavailable.
                        await _delete_group_batch(
                            application, chat_id, items
                        )

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            print(
                f"GROUP_DELETE_WORKER_FAILED worker={worker_id} "
                f"error={exc!r}",
                flush=True,
            )

        finally:
            for _ in batch:
                queue.task_done()

        # Stay on Bot API while backlog items remain. Return to normal
        # personal-account routing once the queue has caught up.
        if bot_backlog_mode and queue.qsize() == 0:
            bot_backlog_mode = False

        if stop_after_batch:
            break



async def handle_riya89_bot_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Delete only messages sent by @Riya89_bot in groups."""
    message = update.effective_message
    chat = update.effective_chat
    user = message.from_user if message else None

    if message is None or chat is None or user is None:
        return
    if chat.type not in ("group", "supergroup"):
        return
    if not user.is_bot or (user.username or "").casefold() != "riya89_bot":
        return

    try:
        await message.delete()
    except Exception:
        logger = context.application.logger if hasattr(context.application, "logger") else None
        if logger:
            logger.warning("Could not delete @Riya89_bot message in chat %s", chat.id, exc_info=True)


_EMERGENCY_DELETE_SEMAPHORE = asyncio.Semaphore(20)


async def _delete_emergency_mute_message(bot, chat_id: int, message_id: int, thread_id) -> None:
    async with _EMERGENCY_DELETE_SEMAPHORE:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            err = str(exc).lower()
            if (
                "message to delete not found" not in err
                and "message can't be deleted" not in err
                and "chat_admin_required" not in err
                and "chat_write_forbidden" not in err
            ):
                print(
                    f"EMERGENCY_MUTE_DELETE_FAILED chat={chat_id}/{thread_id} "
                    f"message={message_id} error={exc!r}",
                    flush=True,
                )


async def handle_muted_group_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Fast auto-delete for messages, stickers & media during Emergency/Whole-Group Mute."""
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in ("group", "supergroup"):
        return

    # Leave anonymous-admin sender_chat messages untouched.
    if message.sender_chat is not None:
        return

    user = message.from_user
    if user is None or user.is_bot or int(user.id) in OWNER_IDS:
        return

    chat_id = int(chat.id)
    thread_id = message.message_thread_id or 1

    # Exempt topics (/Excepexamtopic) remain unmuted even when Emergency Mute is ON.
    if (chat_id, int(thread_id)) in _EXEMPT_TOPICS_CACHE:
        return

    # Pure in-memory lookup: group-wide (thread_id=0) covers all topics & General by default.
    topic_state = _TOPIC_MUTE_CACHE.get((chat_id, GROUP_WIDE_THREAD_ID))
    if topic_state is None:
        topic_state = _TOPIC_MUTE_CACHE.get((chat_id, int(thread_id)))
    if topic_state is None:
        return

    topic_active = topic_state["active"]
    mute_until_value = topic_state.get("mute_until")
    if mute_until_value is not None:
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        topic_active = topic_active and now_utc < mute_until_value

    emergency_enabled = topic_state["emergency_enabled"]
    admins_exempt = topic_state["admins_exempt"]

    if not topic_active and not emergency_enabled:
        return

    # ELISHA_APPROVE_SHIELD_V96_1: Honor /approve toggles for Emergency Mute & General Mute!
    try:
        from app.services.approved_members import get_member_permissions as _get_appr_perms_v96
        _ap96 = await _get_appr_perms_v96(chat_id, int(user.id))
        _em_ok = (not emergency_enabled) or bool(_ap96.get("emergency_mute"))
        _gm_ok = (not topic_active) or bool(_ap96.get("general_mute"))
        if _em_ok and _gm_ok:
            return
    except Exception:
        pass

    # ELISHA_QUIET_CMD_BYPASS_FIX_V90: Exempt /Excepexamtopic ONLY for admins/creator/owner (never regular members!)
    txt_val = (message.text or "").strip().lower()
    cached_status = _ADMIN_STATUS_CACHE.get((chat_id, int(user.id)))
    if txt_val.startswith("/excepexamtopic") and (
        int(user.id) in OWNER_IDS
        or cached_status in ("creator", "administrator")
    ):
        return

    if emergency_enabled:
        if int(user.id) in OWNER_IDS or int(user.id) == 8426068937:
            return

        # Fail open if admin snapshot isn't ready yet.
        if chat_id not in _ADMIN_CACHE_READY:
            return

        status = cached_status
        if status == "creator":
            return
        if admins_exempt and status == "administrator":
            return

    try:
        context.application.create_task(
            _delete_emergency_mute_message(
                context.bot,
                chat_id,
                int(message.message_id),
                thread_id,
            ),
            update=update,
            name=f"emergency-mute-delete-{chat_id}-{message.message_id}",
        )
    except Exception as exc:
        print(
            f"EMERGENCY_MUTE_TASK_FAILED chat={chat_id} "
            f"message={message.message_id} error={exc!r}",
            flush=True,
        )
        return

    raise ApplicationHandlerStop

async def _selector_saved_groups():
    async with SessionLocal() as session:
        result = await session.execute(select(Group).order_by(Group.title.asc()))
        return [(int(g.id), g.title or str(g.id)) for g in result.scalars().all()]


async def _selector_live_groups(bot):
    """Return only saved groups where Telegram confirms bot membership."""
    saved_groups = await _selector_saved_groups()
    bot_id = (await bot.get_me()).id
    live_groups = []

    for gid, title in saved_groups:
        try:
            member = await bot.get_chat_member(gid, bot_id)
            status = getattr(member, "status", None)

            if status in ("creator", "administrator", "member"):
                live_groups.append((gid, title))
            elif (
                status == "restricted"
                and getattr(member, "is_member", False)
            ):
                live_groups.append((gid, title))

        except Exception:
            # Telegram API error: do not show an unverified group.
            continue

    return live_groups

def _selector_keyboard(groups, action):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(title[:60], callback_data=f"{action}:{gid}")]
        for gid, title in groups
    ])

def _leave_confirm_keyboard(gid):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚠️ Confirm leave",
                              callback_data=f"leavegroup_confirm:{gid}")],
        [InlineKeyboardButton("Cancel", callback_data="leavegroup_cancel")],
    ])

async def _scan_admins_for_group(message, context, gid):
    try:
        chat = await context.bot.get_chat(gid)
        admins = await context.bot.get_chat_administrators(gid)
    except Exception as exc:
        await message.reply_text(f"🙂‍↔️ Scan failed: {str(exc)[:400]}")
        return

    lines = [f"👥 Admin scan: {chat.title or gid}",
             f"Group ID: {gid}", f"Admins found: {len(admins)}", ""]
    for i, admin in enumerate(admins, 1):
        u = admin.user
        name = " ".join(x for x in [u.first_name, u.last_name] if x) or "Unknown"
        username = f"@{u.username}" if u.username else "None"
        lines.append(
            f"{i}. {name}\n   ID: {u.id}\n   Username: {username}\n"
            f"   Status: {getattr(admin, 'status', 'admin')}\n"
            f"   Anonymous admin: {'Yes' if getattr(admin, 'is_anonymous', False) else 'No'}"
        )
    output = "\n".join(lines)
    for i in range(0, len(output), 3500):
        await message.reply_text(output[i:i+3500])
    await message.reply_text(
        "ℹ️ Admins only, not all members. Telegram may not reveal an "
        "anonymous admin's personal identity."
    )

async def group_selector_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query, user = update.callback_query, update.effective_user
    if query is None:
        return
    if not user or (not _elisha_is_owner(user.id)):
        return
    if not update.effective_chat or update.effective_chat.type != "private":
        await query.answer("Use this in bot DM.", show_alert=True)
        return

    data = query.data or ""
    if data == "leavegroup_cancel":
        await query.answer("Cancelled.")
        await query.edit_message_text("✅ Leave cancelled.")
        return
    try:
        action, raw_gid = data.split(":", 1)
        gid = int(raw_gid)
    except (ValueError, TypeError):
        await query.answer("Invalid selection.", show_alert=True)
        return

    if action == "scanadmins_group":
        await query.answer("Scanning…")
        await _scan_admins_for_group(query.message, context, gid)
        return

    if action == "leavegroup_select":
        try:
            chat = await context.bot.get_chat(gid)
        except Exception as exc:
            await query.answer("Could not access group.", show_alert=True)
            await query.edit_message_text(f"🙂‍↔️ {str(exc)[:250]}")
            return
        await query.answer()
        await query.edit_message_text(
            f"⚠️ Confirm bot leave?\nGroup: {chat.title or gid}\nID: {gid}",
            reply_markup=_leave_confirm_keyboard(gid),
        )
        return

    if action == "leavegroup_confirm":
        await query.answer("Processing…")
        try:
            chat = await context.bot.get_chat(gid)
            await context.bot.leave_chat(gid)
            await _stop_group_background_runtime(gid)
            async with SessionLocal() as session:
                group_service = GroupService(session)
                group = await group_service.get_group(gid)

                if group is not None:
                    group.is_bot_admin = False
                    group.is_approved = False
                    await session.commit()
            await query.edit_message_text(
                f"✅ Bot left group: {chat.title or gid}\nID: {gid}"
            )
        except Exception as exc:
            await query.edit_message_text(f"🙂‍↔️ Leave failed: {str(exc)[:400]}")
        return

    await query.answer("Unknown action.", show_alert=True)


async def scan_admins_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user, message = update.effective_user, update.effective_message
    if not user or (not _elisha_is_owner(user.id)):
        return
    if not update.effective_chat or update.effective_chat.type != "private":
        await message.reply_text("Use this command in bot DM.")
        return

    if context.args:
        try:
            gid = int(context.args[0])
        except ValueError:
            await message.reply_text("🙂‍↔️ Invalid group ID.")
            return
        await _scan_admins_for_group(message, context, gid)
        return

    try:
        groups = await _selector_saved_groups()
    except Exception as exc:
        await message.reply_text(f"🙂‍↔️ Could not load saved groups: {str(exc)[:250]}")
        return
    if not groups:
        await message.reply_text("No saved groups. Use /scanadmins GROUP_ID.")
        return
    await message.reply_text(
        "👥 Select a saved group to scan admins:",
        reply_markup=_selector_keyboard(groups, "scanadmins_group"),
    )

async def owner_leave_group(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message, user = update.effective_message, update.effective_user
    if message is None or user is None:
        return
    if (not _elisha_is_owner(user.id)):
        return
    if not update.effective_chat or update.effective_chat.type != "private":
        await message.reply_text("Use this command in bot DM.")
        return

    if context.args:
        try:
            gid = int(context.args[0])
        except ValueError:
            await message.reply_text("🙂‍↔️ Invalid group ID.")
            return
        try:
            chat = await context.bot.get_chat(gid)
        except Exception as exc:
            await message.reply_text(f"🙂‍↔️ Could not access group: {str(exc)[:250]}")
            return
        await message.reply_text(
            f"⚠️ Confirm bot leave?\nGroup: {chat.title or gid}\nID: {gid}",
            reply_markup=_leave_confirm_keyboard(gid),
        )
        return

    try:
        groups = await _selector_live_groups(context.bot)
    except Exception as exc:
        await message.reply_text(f"🙂‍↔️ Could not verify groups: {str(exc)[:250]}")
        return
    if not groups:
        await message.reply_text(
            "No groups found where ELISHA is currently a member."
        )
        return
    await message.reply_text(
        "⚠️ Select a group. Leaving requires confirmation:",
        reply_markup=_selector_keyboard(groups, "leavegroup_select"),
    )


async def handle_manual_rejoin_link(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Receive an owner-provided Telegram invite link for Rejoin."""
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or (not _elisha_is_owner(user.id)):
        return

    group_id = _PENDING_REJOIN_LINKS.get(user.id)
    if group_id is None:
        return

    link = (message.text or "").strip()
    if not _is_telegram_invite_link(link):
        await message.reply_text(
            "⚠️ Please send a valid Telegram invite link, such as https://t.me/+..."
        )
        return

    _save_elisha_rejoin_link(group_id, link)
    _PENDING_REJOIN_LINKS.pop(user.id, None)

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("🔗 Join Group", url=link)
    ]])

    await message.reply_text(
        "✅ <b>Invite link saved!</b>\\n\\n"
        f"🆔 Group ID: <code>{group_id}</code>\\n"
        "Tap below to open the invite link.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


# ============================================================
# PERMANENT MENU ACCESS MANAGEMENT
# ============================================================

MENU_ACCESS_PAGE_SIZE = 10


def _build_menu_access_page(page: int = 0):
    members = sorted(APPROVED_USERS - {OWNER_ID})
    total = len(members)
    pages = max(1, (total + MENU_ACCESS_PAGE_SIZE - 1)
                // MENU_ACCESS_PAGE_SIZE)
    page = max(0, min(page, pages - 1))

    selected = members[
        page * MENU_ACCESS_PAGE_SIZE:
        (page + 1) * MENU_ACCESS_PAGE_SIZE
    ]

    lines = [
        "🔐 <b>ELISHA MENU ACCESS</b>",
        "",
        f"👑 Owner: <code>{OWNER_ID}</code>",
        f"👥 Authorized members: <b>{total}</b>",
        f"📄 Page: {page + 1}/{pages}",
        "",
    ]
    keyboard = []

    if not selected:
        lines.append("No additional members have access.")
    else:
        for uid in selected:
            lines.append(
                f'👤 <a href="tg://user?id={uid}">User {uid}</a>'
                f' — <code>{uid}</code>'
            )
            keyboard.append([
                InlineKeyboardButton(
                    f"❌ Revoke {uid}",
                    callback_data=f"menuaccess_revoke:{uid}:{page}",
                )
            ])

    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(
            "⬅️ Previous",
            callback_data=f"menuaccess_page:{page - 1}",
        ))
    if page + 1 < pages:
        navigation.append(InlineKeyboardButton(
            "Next ➡️",
            callback_data=f"menuaccess_page:{page + 1}",
        ))

    if navigation:
        keyboard.append(navigation)

    return "\n".join(lines), InlineKeyboardMarkup(keyboard)


async def menuaccess_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return
    if (not _elisha_is_owner(user.id)):
        await message.reply_text("⛔ Owner only.")
        return

    if len(context.args) != 1:
        await message.reply_text(
            "Usage: /Menuaccess USER_ID\n"
            "Example: /Menuaccess 123456789"
        )
        return

    try:
        user_id = int(context.args[0])
        if user_id <= 0:
            raise ValueError
    except ValueError:
        await message.reply_text("Please provide a valid Telegram user ID.")
        return

    if _elisha_is_owner(user_id):
        await message.reply_text("👑 Owner already has permanent access.")
        return

    if user_id in APPROVED_USERS:
        await message.reply_text("✅ This user already has menu access.")
        return

    APPROVED_USERS.add(user_id)
    _save_approved_users()

    await message.reply_text(
        "✅ <b>Menu access granted</b>\n\n"
        f'👤 <a href="tg://user?id={user_id}">User {user_id}</a>\n'
        f"🆔 <code>{user_id}</code>\n"
        "💾 Access saved permanently.",
        parse_mode="HTML",
    )


async def menustatus_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None:
        return
    if (not _elisha_is_owner(user.id)):
        await message.reply_text("⛔ Owner only.")
        return

    text, markup = _build_menu_access_page()
    await message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=markup,
    )


async def menu_access_admin_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if (not _elisha_is_owner(query.from_user.id)):
        await query.answer("⛔ Owner only.", show_alert=True)
        return

    await query.answer()
    data = query.data or ""

    try:
        if data.startswith("menuaccess_page:"):
            page = int(data.split(":", 1)[1])

        elif data.startswith("menuaccess_revoke:"):
            _, uid_text, page_text = data.split(":")
            user_id = int(uid_text)
            page = int(page_text)

            if _elisha_is_owner(user_id):
                await query.answer(
                    "Owner access cannot be revoked.",
                    show_alert=True,
                )
                return

            if user_id in APPROVED_USERS:
                APPROVED_USERS.discard(user_id)
                _save_approved_users()

                try:
                    await context.bot.send_message(
                        chat_id=user_id,
                        text="🔒 Your Elisha menu access has been revoked.",
                    )
                except Exception:
                    pass
        else:
            return

    except (ValueError, TypeError):
        await query.edit_message_text("Invalid access action.")
        return

    text, markup = _build_menu_access_page(page)
    await query.edit_message_text(
        text,
        parse_mode="HTML",
        reply_markup=markup,
    )


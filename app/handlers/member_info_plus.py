"""Owner-protected, live-updating Member Info Plus panels.

Custom roles are display labels only. They never grant Telegram admin rights or
bypass command-level authorization.
"""
from __future__ import annotations
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)

import os
import asyncio
import html
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "quiz_bot.db"
_TABLES_READY = False
_ACTIVITY_PENDING: dict[tuple[int, int], list[Any]] = {}
_ACTIVITY_WORKER_TASK = None
_ACTIVITY_FLUSH_LOCK = asyncio.Lock()
_ACTIVITY_FLUSH_SECONDS = 5.0

# Keys are compact because callback_data is limited to 64 bytes.
ROLE_OPTIONS: dict[str, str] = {
    "owner": "👑 Owner (display only)",
    "admin": "🛡️ Administrator (display only)",
    "moderator": "🔧 Moderator",
    "mentor": "📚 Mentor",
    "teacher": "🎓 Teacher",
    "expert": "🧠 Subject Expert",
    "quizmgr": "📝 Quiz Manager",
    "analytics": "📊 Analytics Manager",
    "junior": "👮 Junior Moderator",
    "intern": "🆕 Intern",
    "vip": "⭐ VIP",
    "custom": "🎯 Custom Role",
}

# Preserve recognition of role names assigned by the previous implementation.
LEGACY_ROLE_KEYS = {
    "Annie's Intern": "intern",
    "Moderator": "moderator",
    "VIP Member": "vip",
    "Trusted Member": "custom",
    "Helper": "junior",
}

PANEL_LABELS = {
    "role": "🏷️ Role Management",
    "activity": "📊 Activity Details",
    "warnings": "⚠️ Warning Details",
    "history": "📝 Identity History",
    "permissions": "🔐 Telegram Permissions",
}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def _flush_activity_batch_sync(batch: list[tuple[int, int, int, str, str]]) -> None:
    if not batch:
        return
    with _connect() as conn:
        conn.executemany(
            """INSERT INTO member_activity
                   (chat_id, user_id, message_count, first_seen_at, last_active_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(chat_id, user_id) DO UPDATE SET
                   message_count = member_activity.message_count + excluded.message_count,
                   last_active_at = excluded.last_active_at""",
            batch,
        )


async def flush_member_activity() -> None:
    async with _ACTIVITY_FLUSH_LOCK:
        if not _ACTIVITY_PENDING:
            return
        batch = [
            (chat_id, user_id, values[0], values[1], values[2])
            for (chat_id, user_id), values in _ACTIVITY_PENDING.items()
        ]
        _ACTIVITY_PENDING.clear()
        try:
            await asyncio.to_thread(_flush_activity_batch_sync, batch)
        except Exception as exc:
            for chat_id, user_id, count, first_seen, last_active in batch:
                key = (chat_id, user_id)
                current = _ACTIVITY_PENDING.get(key)
                if current is None:
                    _ACTIVITY_PENDING[key] = [count, first_seen, last_active]
                else:
                    current[0] += count
                    current[1] = min(current[1], first_seen)
                    current[2] = max(current[2], last_active)
            print(f"MEMBER ACTIVITY batch flush failed: {type(exc).__name__}: {exc}", flush=True)


async def _member_activity_worker() -> None:
    while True:
        await asyncio.sleep(_ACTIVITY_FLUSH_SECONDS)
        await flush_member_activity()


async def start_member_activity_worker() -> None:
    global _ACTIVITY_WORKER_TASK
    ensure_plus_tables()
    if _ACTIVITY_WORKER_TASK is None or _ACTIVITY_WORKER_TASK.done():
        _ACTIVITY_WORKER_TASK = asyncio.create_task(
            _member_activity_worker(),
            name="member-activity-batch-writer",
        )


async def stop_member_activity_worker() -> None:
    global _ACTIVITY_WORKER_TASK
    task = _ACTIVITY_WORKER_TASK
    _ACTIVITY_WORKER_TASK = None
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    await flush_member_activity()


def ensure_plus_tables() -> None:
    """Create additive tables once per process; preserve all existing records."""
    global _TABLES_READY
    if _TABLES_READY:
        return
    with _connect() as conn:
        # WAL allows activity writes and read-only /info lookups to coexist better.
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            # Existing DB activity may temporarily prevent changing journal mode.
            pass
        conn.execute(
            """CREATE TABLE IF NOT EXISTS member_custom_roles (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role_name TEXT NOT NULL,
                assigned_by INTEGER,
                assigned_at TEXT NOT NULL,
                PRIMARY KEY (chat_id, user_id)
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS member_activity (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                first_seen_at TEXT NOT NULL,
                last_active_at TEXT NOT NULL,
                PRIMARY KEY (chat_id, user_id)
            )"""
        )
    _TABLES_READY = True


def get_member_snapshot(chat_id: int, user_id: int) -> dict[str, Any]:
    ensure_plus_tables()
    with _connect() as conn:
        role = conn.execute(
            "SELECT role_name FROM member_custom_roles WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        activity = conn.execute(
            """SELECT message_count, first_seen_at, last_active_at
               FROM member_activity WHERE chat_id = ? AND user_id = ?""",
            (chat_id, user_id),
        ).fetchone()
    pending = _ACTIVITY_PENDING.get((int(chat_id), int(user_id)))
    return {
        "role": role["role_name"] if role else None,
        "message_count": (activity["message_count"] if activity else 0) + (pending[0] if pending else 0),
        "first_seen_at": (activity["first_seen_at"] if activity else None) or (pending[1] if pending else None),
        "last_active_at": (pending[2] if pending else None) or (activity["last_active_at"] if activity else None),
    }


async def track_member_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Aggregate activity in memory; one batched DB write every few seconds."""
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if (
        message is None or chat is None or user is None
        or chat.type not in ("group", "supergroup") or user.is_bot
    ):
        return

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    key = (int(chat.id), int(user.id))
    pending = _ACTIVITY_PENDING.get(key)
    if pending is None:
        _ACTIVITY_PENDING[key] = [1, now, now]
    else:
        pending[0] += 1
        pending[2] = now

    # Bound memory under unusual traffic; trigger a flush without blocking this handler.
    if len(_ACTIVITY_PENDING) >= 5000:
        context.application.create_task(
            flush_member_activity(),
            name="member-activity-overflow-flush",
        )


def _card_cache(context: ContextTypes.DEFAULT_TYPE) -> dict:
    return context.bot_data.setdefault("_member_info_plus_cards", {})


def _cache_key(chat_id: int, message_id: int) -> str:
    return f"{chat_id}:{message_id}"


def remember_info_card(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_id: int,
    text: str,
    keyboard: InlineKeyboardMarkup,
    target_id: int,
) -> None:
    """Keep original card in process memory so panels can return without reposting."""
    cache = _card_cache(context)
    cache[_cache_key(chat_id, message_id)] = {
        "text": text,
        "keyboard": keyboard,
        "target_id": target_id,
        "panel": None,
    }
    # Keep memory bounded on busy groups where /info is used frequently.
    while len(cache) > 200:
        cache.pop(next(iter(cache)))


def _get_card(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_id: int) -> dict | None:
    return _card_cache(context).get(_cache_key(chat_id, message_id))


def _role_keyboard(chat_id: int, user_id: int, current_role: str | None) -> InlineKeyboardMarkup:
    keys = list(ROLE_OPTIONS.items())
    selected_key = LEGACY_ROLE_KEYS.get(current_role or "")
    if selected_key is None:
        selected_key = next(
            (key for key, label in ROLE_OPTIONS.items() if label == current_role),
            None,
        )
    rows = []
    for i in range(0, len(keys), 2):
        row = []
        for key, label in keys[i:i + 2]:
            selected = selected_key == key
            row.append(InlineKeyboardButton(
                f"{'🟢 ☑️' if selected else '⚪ ⬜'} {label}",
                callback_data=f"mplus:setrole:{chat_id}:{user_id}:{key}",
                style="primary",
            ))
        rows.append(row)
    rows.append([
        InlineKeyboardButton(
            "🔴 Remove role" if current_role else "⚪ No role assigned",
            callback_data=f"mplus:setrole:{chat_id}:{user_id}:remove",
            style="danger",
        ),
    ])
    rows.append([
        InlineKeyboardButton(
            "🏷️ Role (tap to close)",
            callback_data=f"mplus:role:{chat_id}:{user_id}",
            style="primary",
        ),
    ])
    rows.append([
        InlineKeyboardButton("↩️ Back to Info", callback_data=f"mplus:back:{chat_id}:{user_id}"),
        InlineKeyboardButton("✖️ Close panel", callback_data=f"mplus:close:{chat_id}:{user_id}"),
    ])
    return InlineKeyboardMarkup(rows)


def _panel_keyboard(chat_id: int, user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("↩️ Back to Info", callback_data=f"mplus:back:{chat_id}:{user_id}"),
        InlineKeyboardButton("✖️ Close panel", callback_data=f"mplus:close:{chat_id}:{user_id}"),
    ]])


def _role_panel_text(user_id: int, role: str | None) -> str:
    shown = html.escape(role or "⚪ No role assigned")
    return (
        "╭─── ✦ 🏷️ ROLE MANAGEMENT ✦ ───╮\n\n"
        f"👤 <b>Member ID:</b> <code>{user_id}</code>\n"
        f"🎯 <b>Current role:</b> {shown}\n\n"
        "Tap a role to assign it. The green check marks the active role.\n"
        "<blockquote>ℹ️ Roles are display labels only. They do not grant Telegram admin rights or bot permissions.</blockquote>\n"
        "╰────────────────────╯"
    )


async def _edit_panel(query, text: str, markup: InlineKeyboardMarkup) -> None:
    """Edit the existing message; treat duplicate edits as a harmless no-op."""
    try:
        await query.edit_message_text(
            text=text,
            parse_mode="HTML",
            reply_markup=markup,
            disable_web_page_preview=True,
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise



# Only these Telegram member permissions are supported by this panel.
# Do not add admin rights here: those require separate promotion controls.
_PERMISSION_FIELDS = (
    ("can_send_messages", "Messages"),
    ("can_send_audios", "Audio"),
    ("can_send_documents", "Documents"),
    ("can_send_photos", "Photos"),
    ("can_send_videos", "Videos"),
    ("can_send_video_notes", "Video notes"),
    ("can_send_voice_notes", "Voice notes"),
    ("can_send_polls", "Polls"),
    ("can_send_other_messages", "Stickers and other media"),
    ("can_add_web_page_previews", "Web page previews"),
    ("can_change_info", "Change group info"),
    ("can_invite_users", "Invite users"),
    ("can_pin_messages", "Pin messages"),
    ("can_manage_topics", "Manage topics"),
    ("can_react_to_messages", "React to messages"),
    ("can_edit_tag", "Edit own tag"),
)


def _read_member_permission_values(member, default_permissions=None):
    """Read known permission values without guessing missing values."""
    status = getattr(member, "status", None)

    if status == "restricted":
        permission_source = member
    elif status == "member":
        permission_source = default_permissions
        if permission_source is None:
            return None
    else:
        return None

    values = {}
    for field, _label in _PERMISSION_FIELDS:
        value = getattr(permission_source, field, None)
        if type(value) is not bool:
            return None
        values[field] = value
    return values


def _permissions_keyboard(chat_id, user_id, values):
    rows = []
    for index in range(0, len(_PERMISSION_FIELDS), 2):
        row = []
        for field, label in _PERMISSION_FIELDS[index:index + 2]:
            enabled = values[field]
            row.append(InlineKeyboardButton(
                f"{'🟢' if enabled else '🔴'} {label}: {'ON' if enabled else 'OFF'}",
                callback_data=f"mplus:permflip:{chat_id}:{user_id}:p{next(i for i, (name, _) in enumerate(_PERMISSION_FIELDS) if name == field)}",
                style="primary" if enabled else "danger",
            ))
        rows.append(row)

    rows.append([
        InlineKeyboardButton(
            "↩️ Back to Info",
            callback_data=f"mplus:back:{chat_id}:{user_id}",
        ),
        InlineKeyboardButton(
            "✖️ Close panel",
            callback_data=f"mplus:close:{chat_id}:{user_id}",
        ),
    ])
    return InlineKeyboardMarkup(rows)


def _permission_restriction_record_exists(chat_id: int, user_id: int) -> bool:
    """Block changes while either existing moderation record is present."""
    tables = ("group_personal_mutes", "group_spam_restrictions")
    with _connect() as conn:
        for table in tables:
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if exists is None:
                continue
            row = conn.execute(
                f'SELECT 1 FROM "{table}" WHERE chat_id=? AND user_id=? LIMIT 1',
                (chat_id, user_id),
            ).fetchone()
            if row is not None:
                return True
    return False


async def _toggle_restricted_permission(
    context, chat_id: int, user_id: int, field: str
) -> tuple[bool, str]:
    """Toggle a permission safely without bypassing group defaults or moderation records."""
    allowed_fields = {name for name, _label in _PERMISSION_FIELDS}
    if field not in allowed_fields:
        return False, "Unknown permission."

    if _permission_restriction_record_exists(chat_id, user_id):
        return False, (
            "🔒 Blocked: this member has an active personal-mute or spam-restriction "
            "record. Use the normal moderation controls first."
        )

    bot = context.bot
    me = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    if (
        getattr(me, "status", None) != "administrator"
        or not bool(getattr(me, "can_restrict_members", False))
    ):
        return False, "🔒 The bot needs administrator permission to restrict members."

    member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    status = getattr(member, "status", None)

    if status in ("creator", "administrator"):
        return False, "Admins and the group owner cannot be changed through this panel."

    try:
        chat = await bot.get_chat(chat_id=chat_id)
        defaults = getattr(chat, "permissions", None)

        if status == "member":
            # A normal member inherits group defaults. Do not create an
            # individual override when the group itself has this permission OFF.
            if defaults is None:
                return False, "⚠️ Group defaults could not be verified. No change made."

            group_value = getattr(defaults, field, None)
            if type(group_value) is not bool:
                return False, "⚠️ This group permission cannot be verified. No change made."
            if group_value is False:
                label = dict(_PERMISSION_FIELDS).get(field, field)
                return False, (
                    f"🔒 {label} is disabled in the group's default permissions. "
                    "No change was made."
                )

            values = _read_member_permission_values(member, defaults)

        elif status == "restricted":
            # For restricted members, preserve their existing individual values.
            values = _read_member_permission_values(member)
        else:
            return False, "This member's status does not support safe permission changes."

        if values is None:
            return False, (
                "⚠️ Telegram did not provide every permission value. No changes were made."
            )

        values[field] = not values[field]
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            permissions=ChatPermissions(**values),
        )

        # Verify by reading the state back from Telegram.
        fresh = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        fresh_status = getattr(fresh, "status", None)

        if fresh_status == "restricted":
            fresh_values = _read_member_permission_values(fresh)
        elif fresh_status == "member":
            fresh_chat = await bot.get_chat(chat_id=chat_id)
            fresh_values = _read_member_permission_values(
                fresh, getattr(fresh_chat, "permissions", None)
            )
        else:
            fresh_values = None

        if fresh_values is None or fresh_values.get(field) is not values[field]:
            return False, (
                "⚠️ Telegram did not confirm the requested permission state. "
                "Refresh the panel before trying again."
            )

        return True, "✅ Permission updated and verified."

    except TelegramError as exc:
        print(
            f"INFO PERMISSION TOGGLE FAILED chat={chat_id} user={user_id} "
            f"field={field}: {type(exc).__name__}: {exc}",
            flush=True,
        )
        return False, (
            "🔒 Telegram rejected the permission change. No success was reported. "
            "Check group permissions and bot rights."
        )

async def _render_panel(
    query, context: ContextTypes.DEFAULT_TYPE, chat_id: int, user_id: int, action: str
) -> None:
    snapshot = get_member_snapshot(chat_id, user_id)
    card = _get_card(context, chat_id, query.message.message_id)
    if card is None:
        # A keyboard can outlive the process cache after a restart; fail safely.
        await _edit_panel(
            query,
            "⚠️ <b>This panel has expired.</b>\n\nRun /info again to refresh it.",
            InlineKeyboardMarkup([]),
        )
        return

    if action == "role":
        if card.get("panel") == "role":
            card["panel"] = None
            await _edit_panel(query, card["text"], card["keyboard"])
        else:
            card["panel"] = "role"
            await _edit_panel(query, _role_panel_text(user_id, snapshot["role"]), _role_keyboard(chat_id, user_id, snapshot["role"]))
        return

    panel_markup = _panel_keyboard(chat_id, user_id)

    if action == "activity":
        first = html.escape(str(snapshot["first_seen_at"] or "Not recorded yet"))
        last = html.escape(str(snapshot["last_active_at"] or "Not recorded yet"))
        text = (
            "╭─── ✦ 📊 ACTIVITY DETAILS ✦ ───╮\n\n"
            f"👤 <b>Member ID:</b> <code>{user_id}</code>\n"
            f"💬 <b>Tracked messages:</b> <code>{snapshot['message_count']}</code>\n"
            f"🟢 <b>First tracked:</b> <code>{first}</code>\n"
            f"🕒 <b>Last active:</b> <code>{last}</code>\n\n"
            "<i>Only messages seen after activity tracking was enabled are counted.</i>\n"
            "╰────────────────────╯"
        )
    elif action == "warnings":
        from app.handlers.warnings import _ensure_warning_table, _get_warning_count
        await _ensure_warning_table()
        count = await _get_warning_count(chat_id, user_id)
        text = (
            "╭─── ✦ ⚠️ WARNING DETAILS ✦ ───╮\n\n"
            f"👤 <b>Member ID:</b> <code>{user_id}</code>\n"
            f"⚠️ <b>Warnings:</b> <code>{count}/5</code>\n\n"
            "🟡 Warning status is informational here; use the dedicated moderation controls to change warnings.\n"
            "╰────────────────────╯"
        )
    elif action == "history":
        from app.handlers.info import _get_sangmata_history, _format_timestamp
        names = _get_sangmata_history(user_id, "name")
        usernames = _get_sangmata_history(user_id, "username")
        combined = sorted(names + usernames, key=lambda row: str(row.get("created_at") or ""), reverse=True)
        latest = _format_timestamp(combined[0].get("created_at")) if combined else "No recorded identity changes"
        text = (
            "╭─── ✦ 📝 IDENTITY HISTORY ✦ ───╮\n\n"
            f"👤 <b>Member ID:</b> <code>{user_id}</code>\n"
            f"📝 <b>Name records:</b> <code>{len(names)}</code>\n"
            f"🔗 <b>Username records:</b> <code>{len(usernames)}</code>\n"
            f"🕒 <b>Latest change:</b> <code>{html.escape(str(latest))}</code>\n\n"
            "╰────────────────────╯"
        )
    elif action == "permissions":
        member = await context.bot.get_chat_member(chat_id, user_id)
        status = getattr(member, "status", "unknown")
        perms = []
        panel_markup = _panel_keyboard(chat_id, user_id)

        if status in ("creator", "administrator"):
            for field, label in (
                ("can_delete_messages", "Delete messages"),
                ("can_restrict_members", "Restrict members"),
                ("can_pin_messages", "Pin messages"),
                ("can_manage_topics", "Manage topics"),
                ("can_promote_members", "Promote members"),
                ("can_change_info", "Change group info"),
            ):
                value = getattr(member, field, None)
                if value is not None:
                    perms.append(
                        f"{'🟢' if value else '🔴'} {label}: "
                        f"{'Enabled' if value else 'Disabled'}"
                    )
            perms.append("ℹ️ Admin rights are displayed only; this panel does not edit them.")

        elif status == "restricted":
            perms.append("🛡️ Member is restricted by Telegram.")
            values = _read_member_permission_values(member)
            if values is None:
                perms.append(
                    "⚠️ Telegram did not provide every permission value; toggles are disabled."
                )
            else:
                panel_markup = _permissions_keyboard(chat_id, user_id, values)
                perms.append("👇 Tap a permission button to toggle it.")

        elif status == "member":
            chat = await context.bot.get_chat(chat_id)
            defaults = getattr(chat, "permissions", None)
            values = _read_member_permission_values(member, defaults)
            if values is None:
                perms.append(
                    "⚠️ Group defaults do not expose every permission as true/false. "
                    "Toggles are disabled to avoid guessing."
                )
            else:
                panel_markup = _permissions_keyboard(chat_id, user_id, values)
                perms.append(
                    "👤 These are the group's default permissions for a normal member."
                )
                perms.append(
                    "⚠️ Toggling applies an individual restriction to this member."
                )
                perms.append("👇 Tap a permission button to toggle it.")

        else:
            perms.append(
                "⚠️ This member's status does not support safe permission toggles."
            )

        text = (
            "╭─── ✦ 🔐 TELEGRAM PERMISSIONS ✦ ───╮\n\n"
            f"👤 <b>Member ID:</b> <code>{user_id}</code>\n"
            f"📌 <b>Telegram status:</b> <code>{html.escape(str(status))}</code>\n\n"
            + "\n".join(perms)
            + "\n\n<blockquote>Display roles do not change Telegram permissions. "
            "Existing personal-mute or spam-restriction records block toggles.</blockquote>\n"
            "╰────────────────────╯"
        )
    else:
        await query.answer("Unknown panel.", show_alert=True)
        return

    card["panel"] = action
    await _edit_panel(query, text, panel_markup)


async def member_info_plus_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if query is None or not query.data:
        return

    try:
        parts = query.data.split(":")
        if len(parts) not in (4, 5) or parts[0] != "mplus":
            raise ValueError("Invalid callback")
        action = parts[1]
        chat_id = int(parts[2])
        user_id = int(parts[3])
        role_key = parts[4] if len(parts) == 5 else None
    except (ValueError, TypeError):
        await query.answer("Invalid button.", show_alert=True)
        return

    if query.message is None or query.message.chat_id != chat_id:
        await query.answer("This button belongs to another chat.", show_alert=True)
        return

    actor = query.from_user
    if actor is None or (not _elisha_is_owner(actor.id)):
        await query.answer("🚫 Owner-only control.", show_alert=True)
        return

    if action not in {"role", "setrole", "activity", "warnings", "history", "permissions", "permflip", "back", "close"}:
        await query.answer("Unknown action.", show_alert=True)
        return

    # Permission toggles answer with a result after validation.
    if action != "permflip":
        await query.answer()
    try:
        ensure_plus_tables()
        card = _get_card(context, chat_id, query.message.message_id)

        if action == "permflip":
            # A permission mutation is valid only for the member cached by this
            # exact /info card; stale or forged callback targets fail closed.
            if (
                card is None
                or card.get("target_id") != user_id
                or card.get("panel") != "permissions"
            ):
                await query.answer(
                    "This permission panel expired or its target could not be verified. Run /info again.",
                    show_alert=True,
                )
                return

            if role_key is None:
                await query.answer("Missing permission field.", show_alert=True)
                return

            permission_fields = [field for field, _label in _PERMISSION_FIELDS]
            if not role_key.startswith("p") or not role_key[1:].isdigit():
                await query.answer(
                    "Invalid permission button. Run /info again.",
                    show_alert=True,
                )
                return

            permission_index = int(role_key[1:])
            if not 0 <= permission_index < len(permission_fields):
                await query.answer(
                    "Invalid permission button. Run /info again.",
                    show_alert=True,
                )
                return

            permission_field = permission_fields[permission_index]
            ok, result = await _toggle_restricted_permission(
                context, chat_id, user_id, permission_field
            )
            if not ok:
                await query.answer(result, show_alert=True)
                return

            await query.answer(result)
            await _render_panel(query, context, chat_id, user_id, "permissions")
            return

        if action in {"back", "close"}:
            if card is None:
                await _edit_panel(
                    query,
                    "⚠️ <b>This panel has expired.</b>\n\nRun /info again to refresh it.",
                    InlineKeyboardMarkup([]),
                )
                return
            card["panel"] = None
            await _edit_panel(query, card["text"], card["keyboard"])
            return

        if action == "setrole":
            if role_key == "remove":
                with _connect() as conn:
                    conn.execute(
                        "DELETE FROM member_custom_roles WHERE chat_id = ? AND user_id = ?",
                        (chat_id, user_id),
                    )
            else:
                role_name = ROLE_OPTIONS.get(role_key or "")
                if role_name is None:
                    await _edit_panel(
                        query,
                        "⚠️ <b>Unknown role selection.</b>\n\nRun /info again to refresh this panel.",
                        InlineKeyboardMarkup([]),
                    )
                    return
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                with _connect() as conn:
                    conn.execute(
                        """INSERT INTO member_custom_roles
                               (chat_id, user_id, role_name, assigned_by, assigned_at)
                           VALUES (?, ?, ?, ?, ?)
                           ON CONFLICT(chat_id, user_id) DO UPDATE SET
                               role_name = excluded.role_name,
                               assigned_by = excluded.assigned_by,
                               assigned_at = excluded.assigned_at""",
                        (chat_id, user_id, role_name, actor.id, now),
                    )
            if card is None:
                await _edit_panel(
                    query,
                    "✅ Role saved. Run /info again to refresh the card.",
                    InlineKeyboardMarkup([]),
                )
                return
            card["panel"] = "role"
            snapshot = get_member_snapshot(chat_id, user_id)
            await _edit_panel(
                query,
                _role_panel_text(user_id, snapshot["role"]),
                _role_keyboard(chat_id, user_id, snapshot["role"]),
            )
            return

        await _render_panel(query, context, chat_id, user_id, action)

    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            print(f"MEMBER INFO callback BadRequest: {exc}", flush=True)
            try:
                await query.answer("Telegram could not update this panel. Try again.", show_alert=True)
            except TelegramError:
                pass
    except Exception as exc:
        print(f"MEMBER INFO callback failed: {type(exc).__name__}: {exc}", flush=True)
        try:
            await query.answer("Action failed. Please try again.", show_alert=True)
        except TelegramError:
            pass


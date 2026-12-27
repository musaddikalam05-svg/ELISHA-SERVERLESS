from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import sqlite3
from pathlib import Path
from html import escape
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.group import Group
from app.models.user import User
from app.models.quiz import Quiz
from app.models.quiz_run import QuizRun
from app.models.quiz_attempt import QuizAttempt
from app.services.bot_message_tracker import track_bot_message


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"


def _get_poll_announcement_thread_id(group_id: int):
    """Return the saved poll announcement topic ID, if configured."""
    try:
        with sqlite3.connect(DB_PATH, timeout=30) as db:
            columns = {
                row[1]
                for row in db.execute(
                    "PRAGMA table_info(groups)"
                ).fetchall()
            }

            if "poll_announcement_thread_id" not in columns:
                return None

            row = db.execute(
                """
                SELECT poll_announcement_thread_id
                FROM groups
                WHERE id = ?
                """,
                (group_id,),
            ).fetchone()

            return row[0] if row else None
    except Exception:
        return None


async def _bot_is_in_group(context, group_id: int) -> bool:
    """Return True when the bot is currently present in the group."""
    try:
        member = await asyncio.wait_for(
            context.bot.get_chat_member(
                chat_id=group_id,
                user_id=context.bot.id,
            ),
            timeout=3,
        )
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


async def _get_current_approved_groups(context):
    """Return approved groups where the bot is currently a member."""
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(Group.is_approved.is_(True))
            .order_by(Group.title.asc())
        )
        groups = list(result.scalars().all())

    if not groups:
        return []

    checks = await asyncio.gather(
        *(_bot_is_in_group(context, group.id) for group in groups),
        return_exceptions=True,
    )

    return [
        group
        for group, is_member in zip(groups, checks)
        if is_member is True
    ]

MANUAL_GROUP = 1
MANUAL_MESSAGE = 2
MANUAL_GIF = 15
MANUAL_STICKER = 16
MANUAL_POLL_GROUP = 3
MANUAL_POLL_QUESTION = 4
MANUAL_POLL_OPTION_COUNT = 17
MANUAL_POLL_OPTIONS = 5
MANUAL_POLL_CONFIRM = 6
MANUAL_MENTION_GROUP = 7
MANUAL_MENTION_USER_ID = 8
MANUAL_MENTION_NAME = 9
MANUAL_MENTION_MESSAGE = 10
MANUAL_MENTION_CONFIRM = 11
MANUAL_MENTION_ALL_GROUP = 12

MANUAL_MENTION_MODE = 18
MANUAL_MENTION_SINGLE_USER = 19
MANUAL_MENTION_MULTI_USER = 20
MANUAL_MENTION_MULTI_MESSAGE = 21
MANUAL_MENTION_MULTI_CONFIRM = 22
MANUAL_MENTION_ALL_MESSAGE = 13
MANUAL_MENTION_ALL_CONFIRM = 14



async def manual_poll_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    groups = await _get_current_approved_groups(context)

    if not groups:
        await query.edit_message_text(
            "📊 Send Normal Poll\n\n"
            "🙂‍↔️ No approved groups available."
        )
        return ConversationHandler.END

    keyboard = [
        [
            InlineKeyboardButton(
                f"👥 {group.title}",
                callback_data=f"poll_group:{group.id}",
            )
        ]
        for group in groups
    ]

    keyboard.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="poll_cancel")
    ])

    await query.edit_message_text(
        "📊 <b>Send Normal Poll</b>\n\n"
        "🔒 Owner-only\n\n"
        "Select the group:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return MANUAL_POLL_GROUP


async def manual_poll_group_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "poll_cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Poll cancelled.")
        return ConversationHandler.END

    try:
        group_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("🙂‍↔️ Invalid group.", show_alert=True)
        return MANUAL_POLL_GROUP

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = result.scalar_one_or_none()

    if group is None:
        await query.answer("🙂‍↔️ Group not found.", show_alert=True)
        return MANUAL_POLL_GROUP

    if not group.is_approved:
        await query.answer("🙂‍↔️ This group is no longer approved.", show_alert=True)
        return MANUAL_POLL_GROUP

    if not await _bot_is_in_group(context, group.id):
        await query.answer(
            "🙂‍↔️ The bot is no longer a member of this group.",
            show_alert=True,
        )
        return MANUAL_POLL_GROUP

    context.user_data["manual_poll_group_id"] = group.id
    context.user_data["manual_poll_group_title"] = group.title

    await query.answer()
    await query.edit_message_text(
        "📊 <b>Send Normal Poll</b>\n\n"
        f"👥 Group: {group.title}\n\n"
        "✍️ Send the poll question.",
        parse_mode="HTML",
    )

    return MANUAL_POLL_QUESTION


async def manual_poll_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_POLL_QUESTION

    question = (message.text or "").strip()

    if not question:
        await message.reply_text("⚠️ Please send a poll question.")
        return MANUAL_POLL_QUESTION

    context.user_data["manual_poll_question"] = question

    keyboard = []
    row = []

    for count in range(2, 11):
        row.append(
            InlineKeyboardButton(
                f"{count}️⃣ {count} Options",
                callback_data=f"manual_poll_count:{count}",
            )
        )
        if len(row) == 3:
            keyboard.append(row)
            row = []

    if row:
        keyboard.append(row)

    keyboard.append([
        InlineKeyboardButton(
            "🙂‍↔️ Cancel",
            callback_data="poll_cancel",
        )
    ])

    await message.reply_text(
        "📊 <b>Poll question saved.</b>\n\n"
        "How many options do you want?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return MANUAL_POLL_OPTION_COUNT


async def manual_poll_option_count(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "poll_cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Poll cancelled.")
        return ConversationHandler.END

    try:
        count = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("🙂‍↔️ Invalid option count.", show_alert=True)
        return MANUAL_POLL_OPTION_COUNT

    if count < 2 or count > 10:
        await query.answer("🙂‍↔️ Options must be between 2 and 10.", show_alert=True)
        return MANUAL_POLL_OPTION_COUNT

    context.user_data["manual_poll_option_count"] = count

    await query.answer()
    await query.edit_message_text(
        "📊 <b>Send Normal Poll</b>\n\n"
        f"🔢 Options: {count}\n\n"
        f"✍️ Send exactly {count} options, one per line.\n\n"
        "Example:\n"
        + "\n".join(
            f"Option {chr(65+i)}"
            for i in range(count)
        ),
        parse_mode="HTML",
    )

    return MANUAL_POLL_OPTIONS


async def manual_poll_options(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_POLL_OPTIONS

    options = [
        line.strip()
        for line in (message.text or "").splitlines()
        if line.strip()
    ]

    expected = context.user_data.get("manual_poll_option_count", 4)

    if len(options) != expected:
        await message.reply_text(
            f"⚠️ Please send exactly {expected} options.\n"
            f"Received: {len(options)}"
        )
        return MANUAL_POLL_OPTIONS

    context.user_data["manual_poll_options"] = options

    question = context.user_data.get("manual_poll_question", "")
    group_title = context.user_data.get("manual_poll_group_title", "Unknown")

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📤 Send Poll",
                callback_data="poll_confirm",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="poll_cancel",
            ),
        ]
    ])

    options_text = "\n".join(
        f"{chr(65+i)}) {option}"
        for i, option in enumerate(options)
    )

    await message.reply_text(
        "📊 Poll Preview\n\n"
        f"👥 {group_title}\n\n"
        "──────────────\n"
        f"❓ {question}\n\n"
        f"{options_text}\n"
        "──────────────\n\n"
        "🗳️ Normal Poll\n"
        "👤 Anonymous: OFF\n\n"
        "Send this poll?",
        reply_markup=keyboard,
    )

    return MANUAL_POLL_CONFIRM


async def manual_poll_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "poll_cancel":
        await query.answer()
        for key in (
            "manual_poll_group_id",
            "manual_poll_group_title",
            "manual_poll_question",
            "manual_poll_options",
            "manual_poll_option_count",
        ):
            context.user_data.pop(key, None)

        await query.edit_message_text("🙂‍↔️ Poll cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("manual_poll_group_id")
    group_title = context.user_data.get("manual_poll_group_title", "Unknown")
    question = context.user_data.get("manual_poll_question")
    options = context.user_data.get("manual_poll_options")

    if not group_id or not question or not options or not (2 <= len(options) <= 10):
        await query.answer(
            "🙂‍↔️ Poll session expired.",
            show_alert=True,
        )
        return ConversationHandler.END

    await query.answer()

    try:
        # Send the manual poll to the saved poll announcement topic.
        thread_id = _get_poll_announcement_thread_id(group_id)

        poll_kwargs = {
            "chat_id": group_id,
            "question": question,
            "options": options,
            "is_anonymous": False,
            "allows_multiple_answers": False,
        }

        if thread_id is not None:
            poll_kwargs["message_thread_id"] = int(thread_id)

        sent_poll = await context.bot.send_poll(**poll_kwargs)

        await track_bot_message(sent_poll)

        for key in (
            "manual_poll_group_id",
            "manual_poll_group_title",
            "manual_poll_question",
            "manual_poll_options",
            "manual_poll_option_count",
        ):
            context.user_data.pop(key, None)

        await query.edit_message_text(
            "✅ Poll sent successfully!\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}"
        )

    except Exception as exc:
        await query.edit_message_text(
            "🙂‍↔️ Failed to send poll.\n\n"
            f"{exc}"
        )

    return ConversationHandler.END


async def manual_mention_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    groups = await _get_current_approved_groups(context)

    if not groups:
        await query.edit_message_text(
            "📢 <b>Mention User</b>\n\n"
            "🙂‍↔️ No approved groups available.",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    keyboard = [
        [
            InlineKeyboardButton(
                f"👥 {group.title}",
                callback_data=f"mention_group:{group.id}",
            )
        ]
        for group in groups
    ]

    keyboard.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="mention_cancel")
    ])

    await query.edit_message_text(
        "📢 <b>Mention User</b>\n\n"
        "Select the group:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_GROUP


async def manual_mention_group_select(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "mention_cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Mention cancelled.")
        return ConversationHandler.END

    try:
        group_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("🙂‍↔️ Invalid group.", show_alert=True)
        return MANUAL_MENTION_GROUP

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = result.scalar_one_or_none()

    if group is None or not group.is_approved:
        await query.answer(
            "🙂‍↔️ Group is no longer available.",
            show_alert=True,
        )
        return MANUAL_MENTION_GROUP

    if not await _bot_is_in_group(context, group.id):
        await query.answer(
            "🙂‍↔️ Bot is no longer in this group.",
            show_alert=True,
        )
        return MANUAL_MENTION_GROUP

    context.user_data["mention_group_id"] = group.id
    context.user_data["mention_group_title"] = group.title

    await query.answer()
    await query.edit_message_text(
        "📢 <b>Mention User</b>\n\n"
        f"👥 Group: {escape(group.title)}\n\n"
        "Select mode:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "👤 Select 1 User",
                callback_data="mention_mode:single",
            )],
            [InlineKeyboardButton(
                "👥 Select Multiple Users",
                callback_data="mention_mode:multiple",
            )],
            [InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="mention_mode:cancel",
            )],
        ]),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_MODE


async def _get_tracked_group_users(context, group_id):
    async with SessionLocal() as session:
        group = await session.get(Group, group_id)

        if group is None:
            return []

        try:
            import json
            member_ids = json.loads(group.member_ids or "[]")
        except (TypeError, ValueError):
            member_ids = []

        member_ids = [int(x) for x in member_ids if str(x).isdigit()]

        if not member_ids:
            return []

        result = await session.execute(
            select(User)
            .where(User.id.in_(member_ids))
            .order_by(User.first_name.asc(), User.last_name.asc())
        )

        return list(result.scalars().all())


def _member_button_label(user):
    name = " ".join(
        x for x in [user.first_name, user.last_name] if x
    ).strip() or "Unknown User"

    if user.username:
        name += f" @{user.username}"

    return f"👤 {name[:32]} | 🆔 {user.id}"


async def _show_mention_mode(query, context):
    await query.edit_message_text(
        "📢 <b>Mention User</b>\n\n"
        f"👥 Group: {escape(context.user_data.get('mention_group_title', 'Unknown'))}\n\n"
        "Select mode:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "👤 Select 1 User",
                callback_data="mention_mode:single",
            )],
            [InlineKeyboardButton(
                "👥 Select Multiple Users",
                callback_data="mention_mode:multiple",
            )],
            [InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="mention_mode:cancel",
            )],
        ]),
        parse_mode="HTML",
    )
    return MANUAL_MENTION_MODE


async def manual_mention_mode_select(update, context):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        return ConversationHandler.END

    if query.data == "mention_mode:cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Mention cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("mention_group_id")
    users = await _get_tracked_group_users(context, group_id)

    if not users:
        await query.answer(
            "🙂‍↔️ No tracked members available.",
            show_alert=True,
        )
        return MANUAL_MENTION_MODE

    await query.answer()

    if query.data == "mention_mode:single":
        keyboard = [
            [InlineKeyboardButton(
                _member_button_label(user),
                callback_data=f"mention_user:{user.id}",
            )]
            for user in users
        ]
        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="mention_users_back",
            )
        ])

        await query.edit_message_text(
            "👤 <b>Select 1 User</b>\n\nChoose a member:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return MANUAL_MENTION_SINGLE_USER

    context.user_data["mention_selected_users"] = []

    keyboard = [
        [InlineKeyboardButton(
            f"☐ {_member_button_label(user)[2:]}",
            callback_data=f"mention_multi:{user.id}",
        )]
        for user in users
    ]

    keyboard.append([
        InlineKeyboardButton(
            "🔄 Refresh Members",
            callback_data="mention_multi:refresh",
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "✅ Done (0)",
            callback_data="mention_multi:done",
        ),
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="mention_multi:back",
        ),
    ])

    await query.edit_message_text(
        "👥 <b>Select Multiple Users</b>\n\n"
        "Tap users to select them:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_MULTI_USER


async def manual_mention_single_user_select(update, context):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        return ConversationHandler.END

    if query.data == "mention_users_back":
        await query.answer()
        return await _show_mention_mode(query, context)

    user_id = int(query.data.split(":", 1)[1])

    users = await _get_tracked_group_users(
        context,
        context.user_data.get("mention_group_id"),
    )
    user = next((u for u in users if u.id == user_id), None)

    if user is None:
        await query.answer("🙂‍↔️ User unavailable.", show_alert=True)
        return MANUAL_MENTION_SINGLE_USER

    name = " ".join(
        x for x in [user.first_name, user.last_name] if x
    ).strip() or "Unknown User"

    context.user_data["mention_user_id"] = user.id
    context.user_data["mention_user_name"] = name

    await query.answer()
    await query.edit_message_text(
        "✍️ <b>Send the message</b>\n\n"
        f"👤 {escape(name)}\n\n"
        "Type your message:",
        parse_mode="HTML",
    )

    return MANUAL_MENTION_MESSAGE


async def _refresh_live_group_members(group_id: int):
    """Fetch live Telegram participants using the existing Telethon session."""
    import json
    from app.services.telethon_resolver import _get_client

    client = _get_client()
    if client is None:
        raise RuntimeError(
            "Telethon client unavailable; check TG_API_ID/TG_API_HASH."
        )

    if not client.is_connected():
        await client.connect()

    if not await client.is_user_authorized():
        raise RuntimeError("Existing Telethon session is not authorized.")

    entity = await client.get_entity(int(group_id))
    live_users = {}

    # Do not update the database until iteration completes successfully.
    async for person in client.iter_participants(entity):
        if getattr(person, "bot", False):
            continue
        if getattr(person, "deleted", False):
            continue

        user_id = int(person.id)
        live_users[user_id] = {
            "id": user_id,
            "username": getattr(person, "username", None),
            "first_name": getattr(person, "first_name", None),
            "last_name": getattr(person, "last_name", None),
        }

    if not live_users:
        raise RuntimeError(
            "Telegram returned zero participants; existing list preserved."
        )

    from app.repositories.user_repository import UserRepository

    async with SessionLocal() as session:
        group_result = await session.execute(
            select(Group).where(Group.id == int(group_id))
        )
        group = group_result.scalar_one_or_none()
        if group is None:
            raise RuntimeError("Group is not present in the database.")

        repo = UserRepository(session)
        for person in live_users.values():
            await repo.get_or_create(
                person["id"],
                username=person["username"],
                first_name=person["first_name"],
                last_name=person["last_name"],
            )

        group.member_ids = json.dumps(list(live_users.keys()))
        await session.commit()

    return len(live_users)


async def manual_mention_multi_select(update, context):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        return ConversationHandler.END

    data = query.data
    selected = context.user_data.setdefault(
        "mention_selected_users", []
    )

    if data == "mention_multi:back":
        context.user_data.pop("mention_selected_users", None)
        await query.answer()
        return await _show_mention_mode(query, context)

    if data == "mention_multi:refresh":
        group_id = context.user_data.get("mention_group_id")

        try:
            count = await _refresh_live_group_members(group_id)
        except Exception as exc:
            print(
                "⚠️ LIVE MEMBER REFRESH FAILED:",
                repr(exc),
                flush=True,
            )
            await query.answer(
                "Refresh failed; old member list preserved.",
                show_alert=True,
            )
            return MANUAL_MENTION_MULTI_USER

        users = await _get_tracked_group_users(context, group_id)

        available_ids = {user.id for user in users}
        selected[:] = [
            uid for uid in selected if uid in available_ids
        ]

        keyboard = []
        for user in users:
            marker = "☑" if user.id in selected else "☐"
            label = _member_button_label(user)
            keyboard.append([
                InlineKeyboardButton(
                    f"{marker} {label[2:]}",
                    callback_data=f"mention_multi:{user.id}",
                )
            ])

        keyboard.append([
            InlineKeyboardButton(
                "🔄 Refresh Members",
                callback_data="mention_multi:refresh",
            )
        ])
        keyboard.append([
            InlineKeyboardButton(
                f"✅ Done ({len(selected)})",
                callback_data="mention_multi:done",
            ),
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data="mention_multi:back",
            ),
        ])

        await query.answer(f"Live members refreshed: {count}")
        await query.edit_message_text(
            "👥 <b>Select Multiple Users</b>\n\n"
            f"Live participants: <b>{len(users)}</b>\n"
            f"Selected: <b>{len(selected)}</b>\n\n"
            "Tap users to select them:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        return MANUAL_MENTION_MULTI_USER

    if data == "mention_multi:done":
        if not selected:
            await query.answer(
                "⚠️ Select at least one user.",
                show_alert=True,
            )
            return MANUAL_MENTION_MULTI_USER

        users = await _get_tracked_group_users(
            context,
            context.user_data.get("mention_group_id"),
        )

        chosen = [u for u in users if u.id in selected]

        context.user_data["mention_selected_users"] = [
            {
                "id": u.id,
                "name": (
                    " ".join(
                        x for x in [u.first_name, u.last_name] if x
                    ).strip()
                    or "Unknown User"
                ),
            }
            for u in chosen
        ]

        await query.answer()
        await query.edit_message_text(
            f"✍️ <b>Send the message</b>\n\n"
            f"👥 Selected: <b>{len(chosen)}</b> users\n\n"
            "Type your message:",
            parse_mode="HTML",
        )

        return MANUAL_MENTION_MULTI_MESSAGE

    user_id = int(data.split(":", 1)[1])

    if user_id in selected:
        selected.remove(user_id)
        status = "Removed"
    else:
        selected.append(user_id)
        status = "Selected"

    users = await _get_tracked_group_users(
        context,
        context.user_data.get("mention_group_id"),
    )

    keyboard = []

    for user in users:
        marker = "☑" if user.id in selected else "☐"
        label = _member_button_label(user)

        keyboard.append([
            InlineKeyboardButton(
                f"{marker} {label[2:]}",
                callback_data=f"mention_multi:{user.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔄 Refresh Members",
            callback_data="mention_multi:refresh",
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            f"✅ Done ({len(selected)})",
            callback_data="mention_multi:done",
        ),
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="mention_multi:back",
        ),
    ])

    await query.answer(status)
    await query.edit_message_reply_markup(
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

    return MANUAL_MENTION_MULTI_USER


async def manual_mention_multi_message(update, context):
    message = update.effective_message

    if (
        message is None
        or update.effective_user is None
        or update.effective_user.id not in OWNER_IDS
    ):
        return MANUAL_MENTION_MULTI_MESSAGE

    text = (message.text or "").strip()

    if not text:
        await message.reply_text("⚠️ Send a text message.")
        return MANUAL_MENTION_MULTI_MESSAGE

    context.user_data["mention_multi_message"] = text

    users = context.user_data.get(
        "mention_selected_users",
        [],
    )

    from app.utils.telegram import user_mention

    mentions = " ".join(
        user_mention(u["id"], u["name"])
        for u in users
    )

    await message.reply_text(
        "📢 <b>Mention Preview</b>\n\n"
        f"👥 Users: <b>{len(users)}</b>\n\n"
        f"{mentions} {escape(text)}",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Send",
                    callback_data="mention_multi_confirm",
                ),
                InlineKeyboardButton(
                    "🙂‍↔️ Cancel",
                    callback_data="mention_multi_cancel",
                ),
            ]
        ]),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_MULTI_CONFIRM


async def manual_mention_multi_confirm(update, context):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        return ConversationHandler.END

    if query.data == "mention_multi_cancel":
        await query.answer()
        await query.edit_message_text(
            "🙂‍↔️ Multiple mention cancelled."
        )
        return ConversationHandler.END

    group_id = context.user_data.get("mention_group_id")
    users = context.user_data.get(
        "mention_selected_users",
        [],
    )
    text = context.user_data.get("mention_multi_message")

    if not group_id or not users or not text:
        await query.answer(
            "🙂‍↔️ Session expired.",
            show_alert=True,
        )
        return ConversationHandler.END

    from app.utils.telegram import user_mention

    mentions = " ".join(
        user_mention(u["id"], u["name"])
        for u in users
    )

    try:
        sent = await context.bot.send_message(
            chat_id=group_id,
            text=f"{mentions} {text}",
            parse_mode="HTML",
        )

        try:
            await track_bot_message(sent)
        except Exception:
            pass

        for key in (
            "mention_group_id",
            "mention_group_title",
            "mention_selected_users",
            "mention_multi_message",
        ):
            context.user_data.pop(key, None)

        await query.answer()
        await query.edit_message_text(
            "✅ <b>Mention sent successfully.</b>\n\n"
            f"👥 Users: <b>{len(users)}</b>",
            parse_mode="HTML",
        )

    except Exception as e:
        await query.edit_message_text(
            "🙂‍↔️ Failed to send mention.\n\n"
            f"{escape(str(e))}",
            parse_mode="HTML",
        )

    return ConversationHandler.END


async def manual_mention_user_id(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_MENTION_USER_ID

    text = (message.text or "").strip()

    try:
        user_id = int(text)
        if user_id <= 0:
            raise ValueError
    except ValueError:
        await message.reply_text(
            "⚠️ Invalid User ID.\n\n"
            "Please send a numeric Telegram User ID."
        )
        return MANUAL_MENTION_USER_ID

    context.user_data["mention_user_id"] = user_id

    await message.reply_text(
        "👤 User ID saved.\n\n"
        "Now send the user's name."
    )

    return MANUAL_MENTION_NAME


async def manual_mention_name(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_MENTION_NAME

    name = (message.text or "").strip()

    if not name:
        await message.reply_text("⚠️ Please send the user's name.")
        return MANUAL_MENTION_NAME

    context.user_data["mention_user_name"] = name

    await message.reply_text(
        "✍️ Name saved.\n\n"
        "Now send the message you want to send with the mention."
    )

    return MANUAL_MENTION_MESSAGE


async def manual_mention_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_MENTION_MESSAGE

    text = (message.text or "").strip()

    if not text:
        await message.reply_text("⚠️ Please send a message.")
        return MANUAL_MENTION_MESSAGE

    context.user_data["mention_message"] = text

    user_id = context.user_data["mention_user_id"]
    name = context.user_data["mention_user_name"]
    group_title = context.user_data.get("mention_group_title", "Unknown")

    from app.utils.telegram import user_mention

    mention = user_mention(user_id, name)

    await message.reply_text(
        "📢 <b>Mention Preview</b>\n\n"
        f"👥 Group: {group_title}\n"
        f"🆔 User ID: {user_id}\n\n"
        f"💬 {mention} {text}\n\n"
        "Send it?",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Send",
                    callback_data="mention_confirm",
                ),
                InlineKeyboardButton(
                    "🙂‍↔️ Cancel",
                    callback_data="mention_cancel",
                ),
            ]
        ]),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_CONFIRM


async def manual_mention_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "mention_cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Mention cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("mention_group_id")
    user_id = context.user_data.get("mention_user_id")
    name = context.user_data.get("mention_user_name")
    text = context.user_data.get("mention_message")

    if not group_id or not user_id or not name or not text:
        await query.answer(
            "🙂‍↔️ Mention session expired.",
            show_alert=True,
        )
        return ConversationHandler.END

    from app.utils.telegram import emoji_user_mention

    try:
        mention = emoji_user_mention(
            user_id,
            "🎁",
        )

        await context.bot.send_message(
            chat_id=group_id,
            text=f"{mention} {escape(text)}".strip(),
            parse_mode="HTML",
        )

        await query.answer("✅ Mention sent!")
        await query.edit_message_text(
            "✅ <b>Mention sent successfully!</b>\n\n"
            f"👤 {name}\n"
            f"🆔 {user_id}\n"
            f"👥 {context.user_data.get('mention_group_title', 'Unknown')}",
            parse_mode="HTML",
        )

    except Exception as exc:
        await query.answer("🙂‍↔️ Failed to send.", show_alert=True)
        await query.edit_message_text(
            "🙂‍↔️ <b>Failed to send mention.</b>\n\n"
            f"{exc}",
            parse_mode="HTML",
        )

    for key in (
        "mention_group_id",
        "mention_group_title",
        "mention_user_id",
        "mention_user_name",
        "mention_message",
    ):
        context.user_data.pop(key, None)

    return ConversationHandler.END



async def manual_mention_all_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    groups = await _get_current_approved_groups(context)

    if not groups:
        await query.edit_message_text(
            "📢 <b>Mention Participants</b>\n\n"
            "🙂‍↔️ No approved groups available.",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    keyboard = [
        [
            InlineKeyboardButton(
                f"👥 {group.title}",
                callback_data=f"mentionall_group:{group.id}",
            )
        ]
        for group in groups
    ]

    keyboard.append([
        InlineKeyboardButton(
            "🙂‍↔️ Cancel",
            callback_data="mentionall_cancel",
        )
    ])

    await query.edit_message_text(
        "📢 <b>Mention Participants</b>\n\n"
        "Select the group:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return MANUAL_MENTION_ALL_GROUP


async def manual_mention_all_group_select(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    if query.data == "mentionall_cancel":
        await query.edit_message_text("🙂‍↔️ Mention cancelled.")
        return ConversationHandler.END

    try:
        group_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.edit_message_text("🙂‍↔️ Invalid group.")
        return ConversationHandler.END

    async with SessionLocal() as session:
        group = await session.get(Group, group_id)

    if group is None:
        await query.edit_message_text("🙂‍↔️ Group not found.")
        return ConversationHandler.END

    if not group.is_approved:
        await query.edit_message_text("🙂‍↔️ This group is no longer approved.")
        return ConversationHandler.END

    if not await _bot_is_in_group(context, group.id):
        await query.edit_message_text(
            "🙂‍↔️ The bot is no longer a member of this group."
        )
        return ConversationHandler.END

    context.user_data["mentionall_group_id"] = group.id
    context.user_data["mentionall_group_title"] = group.title

    await query.edit_message_text(
        "📢 <b>Mention Participants</b>\n\n"
        f"👥 Group: <b>{group.title}</b>\n\n"
        "💬 Send the message you want to attach to the mentions:",
        parse_mode="HTML",
    )

    return MANUAL_MENTION_ALL_MESSAGE


async def manual_mention_all_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message
    user = update.effective_user

    if message is None or user is None or user.id not in OWNER_IDS:
        return MANUAL_MENTION_ALL_MESSAGE

    text = (message.text or "").strip()

    if not text:
        await message.reply_text("⚠️ Please send a message.")
        return MANUAL_MENTION_ALL_MESSAGE

    group_id = context.user_data.get("mentionall_group_id")
    group_title = context.user_data.get(
        "mentionall_group_title",
        "Unknown",
    )

    if not group_id:
        await message.reply_text("🙂‍↔️ Mention session expired.")
        return ConversationHandler.END

    async with SessionLocal() as session:
        group = await session.get(Group, group_id)

        if group is None:
            await message.reply_text("🙂‍↔️ Group not found.")
            return MANUAL_MENTION_ALL_MESSAGE

        # Candidate IDs come from users previously observed by the bot
        # and users who previously participated in quizzes.
        try:
            import json
            tracked_ids = json.loads(group.member_ids or "[]")
        except (TypeError, ValueError):
            tracked_ids = []

        quiz_result = await session.execute(
            select(User.id)
            .join(QuizAttempt, QuizAttempt.user_id == User.id)
            .join(QuizRun, QuizRun.id == QuizAttempt.quiz_run_id)
            .join(Quiz, Quiz.id == QuizRun.quiz_id)
            .where(Quiz.target_chat_id == group_id)
            .distinct()
        )

        quiz_ids = [row.id for row in quiz_result.all()]

        member_ids = list(dict.fromkeys(tracked_ids + quiz_ids))

        if not member_ids:
            await message.reply_text(
                "🙂‍↔️ No members have been recorded for this group yet."
            )
            return MANUAL_MENTION_ALL_MESSAGE

    # IMPORTANT:
    # Do NOT use old names stored in our database.
    # Verify membership and fetch the latest Telegram profile for every user.
    from app.utils.telegram import user_mention

    mentions = []
    active_member_ids = []

    for user_id in member_ids:
        try:
            member = await context.bot.get_chat_member(
                chat_id=group_id,
                user_id=int(user_id),
            )
        except Exception:
            # If Telegram cannot verify the user, don't mention them.
            continue

        if member.status not in (
            "member",
            "administrator",
            "creator",
            "restricted",
        ):
            # left / kicked / unknown statuses are excluded.
            continue

        telegram_user = member.user

        if telegram_user is None or telegram_user.is_bot:
            continue

        name = " ".join(
            part
            for part in (
                telegram_user.first_name,
                telegram_user.last_name,
            )
            if part
        ).strip()

        if not name:
            name = str(telegram_user.id)

        from app.utils.telegram import emoji_user_mention

        emoji_pool = (
            "🎁", "🔮", "🎲", "🛼", "😕", "💅",
            "🧙‍♀️", "🧊", "🫂", "🌸", "✨", "✨",
            "🦋", "🌙", "⭐", "🍀", "🪄", "🐼",
            "🐱", "🦊", "🐻", "🌻", "🍭", "🎧",
        )

        emoji = emoji_pool[len(mentions) % len(emoji_pool)]

        mentions.append(
            emoji_user_mention(
                telegram_user.id,
                emoji,
            )
        )
        active_member_ids.append(telegram_user.id)

    if not mentions:
        await message.reply_text(
            "🙂‍↔️ No current members could be verified in this group."
        )
        return MANUAL_MENTION_ALL_MESSAGE

    # Keep the preview short. The actual mentions are sent in chunks
    # during the confirmation step.
    preview = (
        "📢 <b>Mention Participants Preview</b>\n\n"
        f"👥 Group: <b>{group_title}</b>\n"
        f"👤 Current Participants: <b>{len(mentions)}</b>\n\n"
        f"💬 {escape(text)}\n\n"
        "All current participants will be mentioned in separate messages.\n\n"
        "Send it?"
    )

    context.user_data["mentionall_message"] = text
    context.user_data["mentionall_mentions"] = mentions
    context.user_data["mentionall_count"] = len(mentions)

    await message.reply_text(
        preview,
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Send",
                    callback_data="mentionall_confirm",
                ),
                InlineKeyboardButton(
                    "🙂‍↔️ Cancel",
                    callback_data="mentionall_cancel",
                ),
            ]
        ]),
    )

    return MANUAL_MENTION_ALL_CONFIRM

async def manual_mention_all_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    if query.data == "mentionall_cancel":
        await query.edit_message_text("🙂‍↔️ Mention cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("mentionall_group_id")
    group_title = context.user_data.get(
        "mentionall_group_title",
        "Unknown",
    )
    mention_text = context.user_data.get("mentionall_mentions")
    text = context.user_data.get("mentionall_message")
    count = context.user_data.get("mentionall_count", 0)

    if not group_id or not mention_text or not text:
        await query.edit_message_text("🙂‍↔️ Mention session expired.")
        return ConversationHandler.END

    try:
        # Keep each complete clickable mention intact.
        # Maximum 35 participants per message.
        mentions = mention_text if isinstance(mention_text, list) else [mention_text]
        parts = [
            mentions[i:i + 35]
            for i in range(0, len(mentions), 35)
        ]

        total_parts = len(parts)

        for part_number, part_mentions in enumerate(parts, start=1):
            part_text = " ".join(part_mentions)

            if total_parts == 1:
                message_text = part_text
            else:
                message_text = (
                    f"📢 <b>Part {part_number}/{total_parts}</b>\n\n"
                    f"{part_text}"
                )

            # Send the owner's message only with the first mention part.
            if part_number == 1:
                message_text += f"\n\n💬 {text}"

            await context.bot.send_message(
                chat_id=group_id,
                text=message_text,
                parse_mode="HTML",
            )

        await query.edit_message_text(
            "✅ <b>Participants mentioned successfully!</b>\n\n"
            f"👥 {group_title}\n"
            f"👤 Participants: {count}\n"
            f"📦 Parts sent: {total_parts}",
            parse_mode="HTML",
        )

    except Exception as exc:
        await query.edit_message_text(
            "🙂‍↔️ <b>Failed to send mentions.</b>\n\n"
            f"{exc}",
            parse_mode="HTML",
        )

    for key in (
        "mentionall_group_id",
        "mentionall_group_title",
        "mentionall_message",
        "mentionall_mentions",
        "mentionall_count",
    ):
        context.user_data.pop(key, None)

    return ConversationHandler.END


async def manual_message_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    await query.answer()

    groups = await _get_current_approved_groups(context)

    if not groups:
        await query.edit_message_text(
            "📢 Send Message\n\n"
            "🙂‍↔️ No approved groups available."
        )
        return ConversationHandler.END

    keyboard = []

    for group in groups:
        keyboard.append([
            InlineKeyboardButton(
                f"👥 {group.title}",
                callback_data=f"manual_group:{group.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "📊 Send Normal Poll",
            callback_data="manual_poll_start",
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "📢 Mention User",
            callback_data="manual_mention_start",
        )
    ])
    keyboard.append([
        InlineKeyboardButton(
            "📢 Mention Participants",
            callback_data="manual_mention_all_start",
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "🙂‍↔️ Cancel",
            callback_data="manual_cancel",
        )
    ])

    await query.edit_message_text(
        "📢 Send Message\n\n"
        "🔒 Owner-only\n\n"
        "Select the group where you want to send the message:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )

    return MANUAL_GROUP


async def manual_group_select(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "manual_cancel":
        await query.answer()
        await query.edit_message_text("🙂‍↔️ Cancelled.")
        return ConversationHandler.END

    try:
        group_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("🙂‍↔️ Invalid group.", show_alert=True)
        return MANUAL_GROUP

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = result.scalar_one_or_none()

    if group is None:
        await query.answer("🙂‍↔️ Group not found.", show_alert=True)
        return MANUAL_GROUP

    # Re-check approval and current bot membership because this may be an old button.
    if not group.is_approved:
        await query.answer(
            "🙂‍↔️ This group is no longer approved.",
            show_alert=True,
        )
        return MANUAL_GROUP

    if not await _bot_is_in_group(context, group.id):
        await query.answer(
            "🙂‍↔️ The bot is no longer a member of this group.",
            show_alert=True,
        )
        return MANUAL_GROUP

    context.user_data["manual_group_id"] = group.id
    context.user_data["manual_group_title"] = group.title

    await query.answer()

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✉️ Send Text Message",
                callback_data="manual_text_mode",
            )
        ],
        [
            InlineKeyboardButton(
                "🎬 Send GIF",
                callback_data="manual_gif_mode",
            ),
            InlineKeyboardButton(
                "🎭 Send Sticker",
                callback_data="manual_sticker_mode",
            )
        ],
        [
            InlineKeyboardButton(
                "📊 Send Normal Poll",
                callback_data="manual_poll_selected",
            )
        ],
        [
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="manual_cancel",
            )
        ],
    ])

    await query.edit_message_text(
        "📢 <b>Send Message</b>\n\n"
        f"👥 Group: {group.title}\n"
        f"🆔 {group.id}\n\n"
        "What do you want to send?",
        reply_markup=keyboard,
        parse_mode="HTML",
    )

    return MANUAL_MESSAGE



async def manual_poll_from_selected_group(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")

    if not group_id:
        await query.answer("🙂‍↔️ Group session expired.", show_alert=True)
        return ConversationHandler.END

    context.user_data["manual_poll_group_id"] = group_id
    context.user_data["manual_poll_group_title"] = group_title

    await query.answer()
    await query.edit_message_text(
        "📊 <b>Send Normal Poll</b>\n\n"
        f"👥 Group: {group_title}\n"
        f"🆔 {group_id}\n\n"
        "✍️ Send the poll question.",
        parse_mode="HTML",
    )

    return MANUAL_POLL_QUESTION

async def manual_message_receive(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message

    if message is None or update.effective_user is None:
        return MANUAL_MESSAGE

    if update.effective_user.id not in OWNER_IDS:
        return MANUAL_MESSAGE

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")

    if not group_id:
        return ConversationHandler.END

    text = message.text

    if not text or not text.strip():
        await message.reply_text(
            "⚠️ Please send a text message."
        )
        return MANUAL_MESSAGE

    context.user_data["manual_message_text"] = text.strip()
    context.user_data["manual_arena_button"] = False

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⚡ Add Arena Button",
                callback_data="manual_arena_toggle",
            )
        ],
        [
            InlineKeyboardButton(
                "📤 Send",
                callback_data="manual_confirm",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="manual_cancel",
            ),
        ],
    ])

    await message.reply_text(
        "📢 Message Preview\\n\\n"
        f"👥 {group_title}\\n\\n"
        "──────────────\\n"
        f"{text.strip()}\\n"
        "──────────────\\n\\n"
        "⚡ Arena Button: 🙂‍↔️ OFF\\n\\n"
        "Send this message to the group?",
        reply_markup=keyboard,
    )

    return MANUAL_MESSAGE



async def manual_text_mode(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    group_title = context.user_data.get("manual_group_title", "Unknown")
    await query.answer()
    await query.edit_message_text(
        "📢 <b>Send Message</b>\n\n"
        f"👥 Group: {group_title}\n\n"
        "✍️ Now send the message you want me to post.",
        parse_mode="HTML",
    )

    return MANUAL_MESSAGE

async def manual_gif_mode(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    group_title = context.user_data.get("manual_group_title", "Unknown")

    await query.answer()
    await query.edit_message_text(
        "🎬 <b>Send GIF</b>\n\n"
        f"👥 Group: {group_title}\n\n"
        "📤 Now send the GIF you want me to post.",
        parse_mode="HTML",
    )

    return MANUAL_GIF


async def manual_sticker_mode(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    group_title = context.user_data.get("manual_group_title", "Unknown")

    await query.answer()
    await query.edit_message_text(
        "🎭 <b>Send Sticker</b>\n\n"
        f"👥 Group: {group_title}\n\n"
        "📤 Now send the sticker you want me to post.",
        parse_mode="HTML",
    )

    return MANUAL_STICKER


async def manual_gif_receive(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message

    if message is None or update.effective_user is None:
        return MANUAL_GIF

    if update.effective_user.id not in OWNER_IDS:
        return MANUAL_GIF

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")

    if not group_id:
        return ConversationHandler.END

    if not message.animation:
        await message.reply_text("⚠️ Please send a GIF.")
        return MANUAL_GIF

    context.user_data["manual_gif_file_id"] = message.animation.file_id

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📤 Send GIF",
                callback_data="manual_gif_confirm",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="manual_cancel",
            ),
        ]
    ])

    await message.reply_text(
        "🎬 <b>GIF Preview</b>\n\n"
        f"👥 {group_title}\n\n"
        "──────────────\n"
        "🎬 GIF ready to send\n"
        "──────────────\n\n"
        "Send this GIF to the group?",
        reply_markup=keyboard,
        parse_mode="HTML",
    )

    return MANUAL_GIF


async def manual_gif_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "manual_cancel":
        await query.answer()
        for key in (
            "manual_group_id",
            "manual_group_title",
            "manual_gif_file_id",
        ):
            context.user_data.pop(key, None)
        await query.edit_message_text("🙂‍↔️ GIF cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")
    file_id = context.user_data.get("manual_gif_file_id")

    if not group_id or not file_id:
        await query.answer("🙂‍↔️ GIF session expired.", show_alert=True)
        return ConversationHandler.END

    await query.answer()

    try:
        sent_message = await context.bot.send_animation(
            chat_id=group_id,
            animation=file_id,
        )

        await track_bot_message(sent_message)

        for key in (
            "manual_group_id",
            "manual_group_title",
            "manual_gif_file_id",
        ):
            context.user_data.pop(key, None)

        await query.edit_message_text(
            "✅ GIF sent successfully!\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}"
        )

    except Exception as exc:
        await query.edit_message_text(
            "🙂‍↔️ Failed to send GIF.\n\n"
            f"{exc}"
        )

    return ConversationHandler.END


async def manual_sticker_receive(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.effective_message

    if message is None or update.effective_user is None:
        return MANUAL_STICKER

    if update.effective_user.id not in OWNER_IDS:
        return MANUAL_STICKER

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")

    if not group_id:
        return ConversationHandler.END

    if not message.sticker:
        await message.reply_text("⚠️ Please send a sticker.")
        return MANUAL_STICKER

    context.user_data["manual_sticker_file_id"] = message.sticker.file_id

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📤 Send Sticker",
                callback_data="manual_sticker_confirm",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="manual_cancel",
            ),
        ]
    ])

    await message.reply_text(
        "🎭 <b>Sticker Preview</b>\n\n"
        f"👥 {group_title}\n\n"
        "──────────────\n"
        "🎭 Sticker ready to send\n"
        "──────────────\n\n"
        "Send this sticker to the group?",
        reply_markup=keyboard,
        parse_mode="HTML",
    )

    return MANUAL_STICKER


async def manual_sticker_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "manual_cancel":
        await query.answer()
        for key in (
            "manual_group_id",
            "manual_group_title",
            "manual_sticker_file_id",
        ):
            context.user_data.pop(key, None)
        await query.edit_message_text("🙂‍↔️ Sticker cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")
    file_id = context.user_data.get("manual_sticker_file_id")

    if not group_id or not file_id:
        await query.answer("🙂‍↔️ Sticker session expired.", show_alert=True)
        return ConversationHandler.END

    await query.answer()

    try:
        sent_message = await context.bot.send_sticker(
            chat_id=group_id,
            sticker=file_id,
        )

        await track_bot_message(sent_message)

        for key in (
            "manual_group_id",
            "manual_group_title",
            "manual_sticker_file_id",
        ):
            context.user_data.pop(key, None)

        await query.edit_message_text(
            "✅ Sticker sent successfully!\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}"
        )

    except Exception as exc:
        await query.edit_message_text(
            "🙂‍↔️ Failed to send sticker.\n\n"
            f"{exc}"
        )

    return ConversationHandler.END


async def manual_arena_toggle(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return MANUAL_MESSAGE

    enabled = not context.user_data.get("manual_arena_button", False)
    context.user_data["manual_arena_button"] = enabled

    text = context.user_data.get("manual_message_text", "")
    group_title = context.user_data.get("manual_group_title", "Unknown")

    arena_status = "✅ ON" if enabled else "🙂‍↔️ OFF"
    toggle_text = (
        "➖ Remove Arena Button"
        if enabled
        else "⚡ Add Arena Button"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                toggle_text,
                callback_data="manual_arena_toggle",
            )
        ],
        [
            InlineKeyboardButton(
                "📤 Send",
                callback_data="manual_confirm",
            ),
            InlineKeyboardButton(
                "🙂‍↔️ Cancel",
                callback_data="manual_cancel",
            ),
        ],
    ])

    await query.answer()
    await query.edit_message_text(
        "📢 Message Preview\\n\\n"
        f"👥 {group_title}\\n\\n"
        "──────────────\\n"
        f"{text}\\n"
        "──────────────\\n\\n"
        f"⚡ Arena Button: {arena_status}\\n\\n"
        "Send this message to the group?",
        reply_markup=keyboard,
    )

    return MANUAL_MESSAGE


async def manual_confirm(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if query is None or query.from_user.id not in OWNER_IDS:
        if query:
            pass  # Unauthorized callback: remain silent.
        return ConversationHandler.END

    if query.data == "manual_cancel":
        await query.answer()
        context.user_data.pop("manual_group_id", None)
        context.user_data.pop("manual_group_title", None)
        context.user_data.pop("manual_message_text", None)
        context.user_data.pop("manual_arena_button", None)
        await query.edit_message_text("🙂‍↔️ Message cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("manual_group_id")
    group_title = context.user_data.get("manual_group_title", "Unknown")
    text = context.user_data.get("manual_message_text")

    if not group_id or not text:
        await query.answer(
            "🙂‍↔️ Message session expired.",
            show_alert=True,
        )
        return ConversationHandler.END

    await query.answer()

    try:
        reply_markup = None

        if context.user_data.get("manual_arena_button", False):
            reply_markup = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⚡ Enter the Arena ⚡",
                        url="https://t.me/+gzXGiAmYd0A0NzVl",
                    )
                ]
            ])

        sent_message = await context.bot.send_message(
            chat_id=group_id,
            text=text,
            reply_markup=reply_markup,
        )

        await track_bot_message(sent_message)

        context.user_data.pop("manual_group_id", None)
        context.user_data.pop("manual_group_title", None)
        context.user_data.pop("manual_message_text", None)
        context.user_data.pop("manual_arena_button", None)

        await query.edit_message_text(
            "✅ Message sent successfully!\n\n"
            f"👥 {group_title}\n"
            f"🆔 {group_id}"
        )

    except Exception as exc:
        await query.edit_message_text(
            "🙂‍↔️ Failed to send message.\n\n"
            f"{exc}"
        )


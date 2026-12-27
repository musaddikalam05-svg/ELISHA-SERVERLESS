from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import json
from html import escape

from sqlalchemy import select, or_, func
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
)

from app.db.session import SessionLocal
from app.models.group import Group
from app.models.user import User
from app.handlers.personal_mute import (
    OWNER_ID,
    _bot_can_delete,
    _save_mute,
    _target_member,
)


DM_GROUP = 1
DM_SEARCH = 2
DM_MEMBER = 3
DM_DURATION = 4


async def _is_group_admin(bot, chat_id: int, user_id: int) -> bool:
    if _elisha_is_owner(user_id):
        return True

    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


async def _bot_is_available(bot, chat_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, bot.id)
        return member.status in ("member", "administrator", "creator")
    except Exception:
        return False


async def _available_groups(update, context):
    user = update.effective_user

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group)
            .where(Group.is_approved.is_(True))
            .order_by(Group.title.asc())
        )
        groups = list(result.scalars().all())

    checks = await asyncio.gather(
        *(
            _is_group_admin(context.bot, group.id, user.id)
            for group in groups
        ),
        return_exceptions=True,
    )

    available = []

    for group, is_admin in zip(groups, checks):
        if is_admin is not True:
            continue

        if not await _bot_is_available(context.bot, group.id):
            continue

        if not await _bot_can_delete(context.bot, group.id):
            continue

        available.append(group)

    return available


async def personal_mute_dm_start(update, context):
    user = update.effective_user
    chat = update.effective_chat

    if not user or not chat or chat.type != "private":
        return ConversationHandler.END

    groups = await _available_groups(update, context)

    if not groups:
        await update.effective_message.reply_text(
            "🙂‍↔️ No groups found where you are an admin "
            "and I have Delete Messages permission."
        )
        return ConversationHandler.END

    keyboard = [
        [
            InlineKeyboardButton(
                f"👥 {group.title[:45]}",
                callback_data=f"pmd_group:{group.id}",
            )
        ]
        for group in groups
    ]

    keyboard.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="pmd_cancel")
    ])

    await update.effective_message.reply_text(
        "🔇 <b>Personal Mute</b>\n\n"
        "Select a group:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return DM_GROUP



async def _is_current_group_member(bot, group_id: int, user_id: int):
    try:
        member = await bot.get_chat_member(group_id, user_id)
        return member.status in (
            "member",
            "restricted",
            "administrator",
            "creator",
        )
    except Exception:
        return False


async def _get_tracked_members(
    bot,
    group_id: int,
    page: int = 0,
):
    page_size = 100

    async with SessionLocal() as session:
        group_result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = group_result.scalar_one_or_none()

        if group is None:
            return [], 0

        try:
            member_ids = [
                int(member_id)
                for member_id in json.loads(group.member_ids or "[]")
            ]
        except (TypeError, ValueError):
            member_ids = []

        if not member_ids:
            return [], 0

        result = await session.execute(
            select(User)
            .where(User.id.in_(member_ids))
            .order_by(User.first_name.asc(), User.id.asc())
        )

        users = list(result.scalars().all())

    # Only verify members needed for this page.
    total_pages = max(
        1,
        (len(users) + page_size - 1) // page_size,
    )

    page = max(0, min(page, total_pages - 1))

    start_index = page * page_size
    candidates = users[start_index:start_index + page_size]

    current_users = []

    # Verify in small batches to avoid Telegram API bursts.
    batch_size = 20

    for batch_start in range(0, len(candidates), batch_size):
        batch = candidates[
            batch_start:batch_start + batch_size
        ]

        checks = await asyncio.gather(
            *(
                _is_current_group_member(
                    bot,
                    group_id,
                    user.id,
                )
                for user in batch
            ),
            return_exceptions=True,
        )

        current_users.extend(
            user
            for user, is_present in zip(batch, checks)
            if is_present is True
        )

    return current_users, total_pages


def _member_keyboard(users, page: int, total_pages: int):
    keyboard = []

    for member in users:
        name = member.first_name or "Unknown"
        label = f"{name} @{member.username}" if member.username else name

        keyboard.append([
            InlineKeyboardButton(
                label[:60],
                callback_data=f"pmd_user:{member.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔍 Search Member",
            callback_data="pmd_search",
        )
    ])

    navigation = []

    if page > 0:
        navigation.append(
            InlineKeyboardButton(
                "⬅️ Previous",
                callback_data=f"pmd_page:{page - 1}",
            )
        )

    if page + 1 < total_pages:
        navigation.append(
            InlineKeyboardButton(
                "Next ➡️",
                callback_data=f"pmd_page:{page + 1}",
            )
        )

    if navigation:
        keyboard.append(navigation)

    keyboard.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="pmd_cancel")
    ])

    return InlineKeyboardMarkup(keyboard)


async def _show_member_page(query, context, page: int = 0):
    group_id = context.user_data.get("pmd_group_id")

    if not group_id:
        await query.edit_message_text("🙂‍↔️ Session expired.")
        return ConversationHandler.END

    users, total_pages = await _get_tracked_members(
        context.bot,
        group_id,
        page,
    )

    if not users:
        await query.edit_message_text(
            "🙂‍↔️ No tracked members found for this group."
        )
        return ConversationHandler.END

    markup = _member_keyboard(users, page, total_pages)

    await query.edit_message_text(
        f"👥 <b>Select Member</b>\n\n"
        f"📄 Page {page + 1}/{total_pages}\n"
        "Select a member or use search:",
        reply_markup=markup,
        parse_mode="HTML",
    )

    return DM_MEMBER


async def personal_mute_dm_page(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "pmd_cancel":
        await query.edit_message_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    try:
        page = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Invalid page.", show_alert=True)
        return DM_MEMBER

    return await _show_member_page(query, context, page)


async def personal_mute_dm_search_prompt(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "pmd_cancel":
        await query.edit_message_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    await query.edit_message_text(
        "🔍 <b>Search Member</b>\n\n"
        "Send the member's name or username.\n"
        "Example: <code>Rahul</code> or <code>@rahul</code>\n\n"
        "Send /cancel to stop.",
        parse_mode="HTML",
    )

    return DM_SEARCH


async def personal_mute_dm_group(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "pmd_cancel":
        await query.edit_message_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    try:
        group_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Invalid group.", show_alert=True)
        return DM_GROUP

    if not await _is_group_admin(
        context.bot,
        group_id,
        query.from_user.id,
    ):
        await query.answer("You are not a group admin.", show_alert=True)
        return ConversationHandler.END

    if not await _bot_can_delete(context.bot, group_id):
        await query.answer(
            "I need Delete Messages permission.",
            show_alert=True,
        )
        return ConversationHandler.END

    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = result.scalar_one_or_none()

    if group is None:
        await query.edit_message_text("🙂‍↔️ Group not found.")
        return ConversationHandler.END

    context.user_data["pmd_group_id"] = group_id
    context.user_data["pmd_group_title"] = group.title

    return await _show_member_page(query, context, page=0)


async def personal_mute_dm_search(update, context):
    message = update.effective_message

    if not message or not message.text:
        return DM_SEARCH

    text = message.text.strip()

    if text.lower() == "/cancel":
        await message.reply_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    group_id = context.user_data.get("pmd_group_id")

    if not group_id:
        await message.reply_text("🙂‍↔️ Session expired. Use /personalmute again.")
        return ConversationHandler.END

    search = text.lstrip("@").strip().lower()

    async with SessionLocal() as session:
        group_result = await session.execute(
            select(Group).where(Group.id == group_id)
        )
        group = group_result.scalar_one_or_none()

        if group is None:
            await message.reply_text("🙂‍↔️ Group not found.")
            return ConversationHandler.END

        try:
            member_ids = json.loads(group.member_ids or "[]")
            member_ids = [int(member_id) for member_id in member_ids]
        except (TypeError, ValueError):
            member_ids = []

        if not member_ids:
            await message.reply_text(
                "🙂‍↔️ No tracked members found for this group."
            )
            return DM_SEARCH

        conditions = [
            func.lower(User.username).contains(search),
            func.lower(User.first_name).contains(search),
            func.lower(User.last_name).contains(search),
        ]

        result = await session.execute(
            select(User)
            .where(
                User.id.in_(member_ids),
                or_(*conditions),
            )
            .order_by(User.first_name.asc())
            .limit(20)
        )

        users = list(result.scalars().all())

    checks = await asyncio.gather(
        *(
            _is_current_group_member(context.bot, group_id, user.id)
            for user in users
        ),
        return_exceptions=True,
    )

    users = [
        user
        for user, is_present in zip(users, checks)
        if is_present is True
    ]

    if not users:
        await message.reply_text(
            "🙂‍↔️ No matching active member found.\n"
            "Try another name or username."
        )
        return DM_SEARCH

    keyboard = []

    for member in users:
        name = member.first_name or "Unknown"
        if member.username:
            label = f"{name} @{member.username}"
        else:
            label = name

        keyboard.append([
            InlineKeyboardButton(
                label[:60],
                callback_data=f"pmd_user:{member.id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="pmd_cancel")
    ])

    await message.reply_text(
        "👤 <b>Select member:</b>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return DM_MEMBER


async def personal_mute_dm_member(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "pmd_cancel":
        await query.edit_message_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    try:
        target_id = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Invalid member.", show_alert=True)
        return DM_MEMBER

    group_id = context.user_data.get("pmd_group_id")

    if not group_id:
        await query.edit_message_text("🙂‍↔️ Session expired.")
        return ConversationHandler.END

    target_member = await _target_member(
        context.bot,
        group_id,
        target_id,
    )

    if target_member is None:
        await query.edit_message_text("🙂‍↔️ Member not found in this group.")
        return ConversationHandler.END

    if _elisha_is_owner(target_id):
        await query.answer("This user is protected.", show_alert=True)
        return DM_MEMBER

    if target_member.status == "creator":
        await query.answer(
            "The group owner cannot be muted.",
            show_alert=True,
        )
        return DM_MEMBER

    if target_member.status not in (
        "member",
        "restricted",
        "administrator",
    ):
        await query.answer("This is not an active member.", show_alert=True)
        return DM_MEMBER

    context.user_data["pmd_target_id"] = target_id
    context.user_data["pmd_target_name"] = (
        target_member.user.first_name or "User"
    )

    keyboard = [
        [
            InlineKeyboardButton("10 min", callback_data="pmd_duration:600"),
            InlineKeyboardButton("30 min", callback_data="pmd_duration:1800"),
        ],
        [
            InlineKeyboardButton("1 hour", callback_data="pmd_duration:3600"),
            InlineKeyboardButton("6 hours", callback_data="pmd_duration:21600"),
        ],
        [
            InlineKeyboardButton("1 day", callback_data="pmd_duration:86400"),
            InlineKeyboardButton("Permanent", callback_data="pmd_duration:0"),
        ],
        [
            InlineKeyboardButton("🙂‍↔️ Cancel", callback_data="pmd_cancel")
        ],
    ]

    await query.edit_message_text(
        f"🔇 <b>Mute member</b>\n\n"
        f"👤 {escape(context.user_data['pmd_target_name'])}\n\n"
        "Select auto-delete duration:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="HTML",
    )

    return DM_DURATION


async def personal_mute_dm_duration(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "pmd_cancel":
        await query.edit_message_text("🙂‍↔️ Personal mute cancelled.")
        return ConversationHandler.END

    try:
        seconds = int(query.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await query.answer("Invalid duration.", show_alert=True)
        return DM_DURATION

    group_id = context.user_data.get("pmd_group_id")
    target_id = context.user_data.get("pmd_target_id")
    target_name = context.user_data.get("pmd_target_name", "User")

    if not group_id or not target_id:
        await query.edit_message_text("🙂‍↔️ Session expired.")
        return ConversationHandler.END

    if not await _is_group_admin(
        context.bot,
        group_id,
        query.from_user.id,
    ):
        await query.edit_message_text("🙂‍↔️ You are no longer a group admin.")
        return ConversationHandler.END

    if not await _bot_can_delete(context.bot, group_id):
        await query.edit_message_text(
            "🙂‍↔️ I no longer have Delete Messages permission."
        )
        return ConversationHandler.END

    await _save_mute(
        group_id,
        target_id,
        query.from_user.id,
        seconds,
    )

    duration = "Permanent"

    if seconds:
        if seconds % 86400 == 0:
            duration = f"{seconds // 86400} day(s)"
        elif seconds % 3600 == 0:
            duration = f"{seconds // 3600} hour(s)"
        else:
            duration = f"{seconds // 60} minute(s)"

    await query.edit_message_text(
        "✅ <b>Personal mute enabled</b>\n\n"
        f"👤 {escape(target_name)}\n"
        f"👥 Group ID: <code>{group_id}</code>\n"
        f"⏰ Duration: {duration}\n\n"
        "🔇 Mode: Silent auto-delete\n"
        "📩 No group announcement was sent.",
        parse_mode="HTML",
    )

    context.user_data.pop("pmd_group_id", None)
    context.user_data.pop("pmd_group_title", None)
    context.user_data.pop("pmd_target_id", None)
    context.user_data.pop("pmd_target_name", None)

    return ConversationHandler.END


async def personal_mute_dm_cancel(update, context):
    await update.effective_message.reply_text(
        "🙂‍↔️ Personal mute cancelled."
    )

    for key in (
        "pmd_group_id",
        "pmd_group_title",
        "pmd_target_id",
        "pmd_target_name",
    ):
        context.user_data.pop(key, None)

    return ConversationHandler.END

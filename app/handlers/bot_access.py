from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.db.session import SessionLocal
from app.repositories.group_repository import GroupRepository
from app.services.quiz_manager_access_service import QuizManagerAccessService


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


async def _get_current_bot_groups(context, groups):
    current_groups = []

    async with SessionLocal() as session:
        repo = GroupRepository(session)

        for group in groups:
            try:
                member = await context.bot.get_chat_member(
                    group.id,
                    context.bot.id,
                )

                if member.status in {"member", "administrator", "creator"}:
                    current_groups.append(group)
                else:
                    # Bot has left or was kicked; skip this stale group.
                    continue

            except Exception:
                # Group is deleted, inaccessible, or bot is no longer present.
                continue

    return current_groups


def _admin_name(admin) -> str:
    user = admin.user
    name = user.full_name or "Unknown"
    username = f"@{user.username}" if user.username else "No username"
    return f"{name} ({username})"


async def botaccess_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.effective_user is None or update.effective_chat is None:
        return

    if (not _elisha_is_owner(update.effective_user.id)):
        return

    if update.effective_chat.type != "private":
        await update.effective_message.reply_text(
            "📩 Please use /botaccess in the bot's private chat."
        )
        return

    async with SessionLocal() as session:
        repo = GroupRepository(session)
        groups = await _get_current_bot_groups(context, await repo.list_approved())

    if not groups:
        await update.effective_message.reply_text(
            "🙂‍↔️ No approved groups found."
        )
        return

    keyboard = []

    for group in groups:
        status = "🤖" if group.is_bot_admin else "⚠️"
        title = group.title or str(group.id)

        keyboard.append(
            [
                InlineKeyboardButton(
                    f"{status} {title}",
                    callback_data=f"ba_group:{group.id}",
                )
            ]
        )

    await update.effective_message.reply_text(
        "🔐 Quiz Manager Access\n\n"
        "Step 1: Select a group.\n"
        "Then I will show that group's current Telegram admins.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def botaccess_callback(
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

    if data.startswith("ba_group:"):
        group_id = int(data.split(":", 1)[1])

        try:
            admins = await context.bot.get_chat_administrators(group_id)
        except Exception as exc:
            await query.edit_message_text(
                f"🙂‍↔️ Could not fetch group admins.\n\n{exc}"
            )
            return

        if not admins:
            await query.edit_message_text(
                "🙂‍↔️ No Telegram admins found in this group."
            )
            return

        async with SessionLocal() as session:
            access_service = QuizManagerAccessService(session)
            access_rows = await access_service.list_for_group(group_id)

        access_map = {
            row.user_id: row.enabled
            for row in access_rows
        }

        keyboard = []

        for admin in admins:
            user_id = admin.user.id
            enabled = access_map.get(user_id, False)
            status = "✅" if enabled else "🙂‍↔️"

            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"{status} {_admin_name(admin)}",
                        callback_data=f"ba_admin:{group_id}:{user_id}",
                    )
                ]
            )

        keyboard.append(
            [
                InlineKeyboardButton(
                    "🔙 Back to Groups",
                    callback_data="ba_back_groups",
                )
            ]
        )

        await query.edit_message_text(
            "👥 Select a Telegram group admin:\n\n"
            "✅ = Quiz access ON\n"
            "🙂‍↔️ = Quiz access OFF\n\n"
            "New admins do not get access automatically.",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data == "ba_back_groups":
        async with SessionLocal() as session:
            repo = GroupRepository(session)
            groups = await _get_current_bot_groups(context, await repo.list_approved())

        keyboard = [
            [
                InlineKeyboardButton(
                    f"{'🤖' if group.is_bot_admin else '⚠️'} {group.title or group.id}",
                    callback_data=f"ba_group:{group.id}",
                )
            ]
            for group in groups
        ]

        await query.edit_message_text(
            "🔐 Select a group:",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data.startswith("ba_admin:"):
        _, group_id_text, user_id_text = data.split(":", 2)
        group_id = int(group_id_text)
        user_id = int(user_id_text)

        async with SessionLocal() as session:
            access_service = QuizManagerAccessService(session)
            enabled = await access_service.is_enabled(user_id, group_id)

        new_status = "ON" if enabled else "OFF"
        button_text = "🔴 Turn OFF access" if enabled else "🟢 Turn ON access"

        keyboard = [
            [
                InlineKeyboardButton(
                    button_text,
                    callback_data=f"ba_toggle:{group_id}:{user_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔙 Back to Admins",
                    callback_data=f"ba_group:{group_id}",
                )
            ],
        ]

        await query.edit_message_text(
            f"👤 User ID: `{user_id}`\n\n"
            f"Current quiz access: **{new_status}**",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    if data.startswith("ba_toggle:"):
        _, group_id_text, user_id_text = data.split(":", 2)
        group_id = int(group_id_text)
        user_id = int(user_id_text)

        async with SessionLocal() as session:
            access_service = QuizManagerAccessService(session)
            current = await access_service.is_enabled(user_id, group_id)
            await access_service.set_access(
                user_id=user_id,
                group_id=group_id,
                enabled=not current,
            )

        await query.answer(
            "✅ Access updated.",
            show_alert=False,
        )

        await query.edit_message_text(
            f"✅ Quiz access {'enabled' if not current else 'disabled'}.\n\n"
            f"User ID: `{user_id}`\n"
            f"Group ID: `{group_id}`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "🔙 Back to Admins",
                            callback_data=f"ba_group:{group_id}",
                        )
                    ]
                ]
            ),
        )


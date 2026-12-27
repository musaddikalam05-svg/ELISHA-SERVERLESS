from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from html import escape
from telegram import Update
from telegram.ext import ContextTypes
from sqlalchemy import select, func, text
from types import SimpleNamespace

from app.db.session import SessionLocal
from app.models.user import User
from app.models.quiz import Quiz
from app.models.quiz_run import QuizRun
from app.models.quiz_attempt import QuizAttempt


def _display_name(user):
    name = " ".join(
        part.strip()
        for part in (user.first_name, user.last_name)
        if part and part.strip()
    )
    if name:
        return name
    if user.username:
        return f"@{user.username}"
    return f"User {user.id}"


def _clickable_name(user):
    name = escape(_display_name(user))
    return f'<a href="tg://user?id={int(user.id)}">{name}</a>'


async def richest_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if message is None or chat is None:
        return

    if chat.type not in ("group", "supergroup"):
        await message.reply_text(
            "🙂‍↔️ /richest can only be used inside a group."
        )
        return

    # Normal completed quiz points for this group.
    async with SessionLocal() as session:
        quiz_result = await session.execute(
            select(
                QuizAttempt.user_id,
                func.coalesce(func.sum(QuizAttempt.score), 0).label("points"),
            )
            .join(QuizRun, QuizRun.id == QuizAttempt.quiz_run_id)
            .join(Quiz, Quiz.id == QuizRun.quiz_id)
            .where(
                func.coalesce(QuizRun.target_chat_id, Quiz.target_chat_id) == chat.id,
                QuizRun.status == "finished",
            )
            .group_by(QuizAttempt.user_id)
        )
        totals = {
            int(row.user_id): int(row.points or 0)
            for row in quiz_result.all()
        }

        # Drip Practice points for this group only.
        # LEFT JOIN ensures answers are counted only when their poll belongs
        # to this chat, never another group's Drip Practice session.
        try:
            drip_result = await session.execute(
                text("""
                    SELECT a.user_id, COALESCE(SUM(a.points), 0) AS points
                    FROM drip_poll_answers AS a
                    JOIN drip_poll_tracking AS t
                      ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                    WHERE t.chat_id = :chat_id
                    GROUP BY a.user_id
                """),
                {"chat_id": chat.id},
            )
            for row in drip_result.mappings().all():
                user_id = int(row["user_id"])
                totals[user_id] = totals.get(user_id, 0) + int(row["points"] or 0)
        except Exception as exc:
            # A bot may not have created Drip tables yet.
            if "no such table" not in str(exc).lower():
                raise

        # All-Day Quiz points for this group only.
        # Join by poll_id so another group's answers are never counted.
        try:
            all_day_result = await session.execute(
                text("""
                    SELECT a.user_id, COALESCE(SUM(a.points), 0) AS points
                    FROM all_day_quiz_answers AS a
                    JOIN all_day_quiz_poll_tracking AS t
                      ON CAST(t.poll_id AS TEXT) = CAST(a.poll_id AS TEXT)
                    WHERE t.chat_id = :chat_id
                    GROUP BY a.user_id
                """),
                {"chat_id": chat.id},
            )
            for row in all_day_result.mappings().all():
                user_id = int(row["user_id"])
                totals[user_id] = (
                    totals.get(user_id, 0) + int(row["points"] or 0)
                )
        except Exception as exc:
            # Older databases may not have initialized All-Day Quiz tables.
            if "no such table" not in str(exc).lower():
                raise

        # Include the owner even if they have no score history in this group.
        totals.setdefault(8949872235, 0)

        if not totals:
            await message.reply_text(
                "🏆 RICHEST MEMBERS\n\n"
                "No quiz or Drip Practice scores are available for this group yet."
            )
            return

        user_ids = list(totals)
        users_result = await session.execute(
            select(User).where(User.id.in_(user_ids))
        )
        users = {user.id: user for user in users_result.scalars().all()}

    owner_id = 8949872235

    # Fetch missing names from Telegram when the database profile is incomplete.
    display_users = dict(users)
    lookup_ids = set(user_ids)
    lookup_ids.add(owner_id)

    for user_id in lookup_ids:
        profile = display_users.get(user_id)
        has_name = bool(
            profile
            and (
                getattr(profile, "first_name", None)
                or getattr(profile, "last_name", None)
                or getattr(profile, "username", None)
            )
        )
        if has_name:
            continue

        try:
            member = await context.bot.get_chat_member(chat.id, user_id)
            tg_user = member.user
            display_users[user_id] = SimpleNamespace(
                id=tg_user.id,
                first_name=tg_user.first_name,
                last_name=tg_user.last_name,
                username=tg_user.username,
            )
        except Exception:
            # Keep the existing profile or use the ID fallback if lookup fails.
            pass

    ranked = []
    for user_id, points in totals.items():
        if _elisha_eq_owner(user_id, owner_id):
            continue

        profile = display_users.get(user_id)
        if profile is None:
            profile = SimpleNamespace(
                id=user_id,
                first_name=None,
                last_name=None,
                username=None,
            )
        ranked.append((profile, points))

    ranked.sort(key=lambda item: (-item[1], item[0].id))
    owner = display_users.get(owner_id)

    if not ranked and owner is None:
        await message.reply_text("No matching user profiles were found.")
        return

    lines = []

    if owner is not None:
        lines.extend([
            f"👑 {_clickable_name(owner)} — ∞ points",
            "",
        ])

    lines.extend([
        "🏆 RICHEST MEMBERS",
        "━━━━━━━━━━━━━━━━━━",
        "📊 Group Quiz + Drip Practice + All-Day Quiz · All-time",
        "",
    ])

    # Show every member with recorded points, numbered from 1.
    medals = ("🥇", "🥈", "🥉")

    for rank, (user, points) in enumerate(ranked, start=1):
        prefix = medals[rank - 1] if rank <= 3 else f"{rank}."
        lines.append(
            f"{prefix} {_clickable_name(user)} — {points:,} points"
        )

    # Split safely within Telegram's message-size limit.
    chunks = []
    current = ""
    for line in lines:
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > 3900:
            chunks.append(current)
            current = line
        else:
            current = candidate

    if current:
        chunks.append(current)

    for chunk in chunks:
        await message.reply_text(chunk, parse_mode="HTML")

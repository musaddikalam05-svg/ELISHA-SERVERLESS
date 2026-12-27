from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID


DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"
MAX_SECRET_LENGTH = 180


def get_secret_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS secret_messages (
            token TEXT PRIMARY KEY,
            target_user_id INTEGER NOT NULL,
            target_name TEXT NOT NULL,
            secret_text TEXT NOT NULL,
            group_id INTEGER NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # ------------------------------------------------------------
    # LIVE TRACKING COLUMNS
    # ------------------------------------------------------------

    columns = {
        "owner_message_id": "INTEGER",
        "total_clicks": "INTEGER NOT NULL DEFAULT 0",
    }

    existing = {
        row["name"]
        for row in conn.execute(
            "PRAGMA table_info(secret_messages)"
        ).fetchall()
    }

    for column, definition in columns.items():
        if column not in existing:
            conn.execute(
                f"ALTER TABLE secret_messages "
                f"ADD COLUMN {column} {definition}"
            )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS secret_clicks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            clicked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    conn.commit()

    return conn


def get_user_name(user) -> str:
    if not user:
        return "Unknown User"

    name = user.first_name or ""

    if user.last_name:
        name += f" {user.last_name}"

    name = name.strip()

    if name:
        return name

    if user.username:
        return f"@{user.username}"

    return f"User {user.id}"


def build_dashboard(token: str) -> str:
    conn = get_secret_db()

    try:
        row = conn.execute(
            """
            SELECT
                target_name,
                total_clicks
            FROM secret_messages
            WHERE token = ?
            """,
            (token,),
        ).fetchone()

        if not row:
            return "🔐 Secret no longer exists."

        clicks = conn.execute(
            """
            SELECT
                user_id,
                user_name,
                COUNT(*) AS tries
            FROM secret_clicks
            WHERE token = ?
            GROUP BY user_id, user_name
            ORDER BY tries DESC, MAX(id) DESC
            """,
            (token,),
        ).fetchall()

        latest = conn.execute(
            """
            SELECT
                user_id,
                user_name,
                COUNT(*) AS attempts,
                MAX(id) AS latest_id,
                MAX(clicked_at) AS clicked_at
            FROM secret_clicks
            WHERE token = ?
            GROUP BY user_id, user_name
            ORDER BY latest_id DESC
            LIMIT 5
            """,
            (token,),
        ).fetchall()

    finally:
        conn.close()

    lines = [
        "🔐 SECRET LIVE TRACKER",
        "",
        f"🎯 Target: {row['target_name']}",
        f"👆 Total clicks: {row['total_clicks']}",
        f"👥 Unique clickers: {len(clicks)}",
        "",
        "👥 ALL CLICKERS",
    ]

    if clicks:
        for item in clicks:
            lines.append(
                f"• {item['user_name']} — {item['tries']}×"
            )
    else:
        lines.append("• No clicks yet")

    lines.extend(
        [
            "",
            "Latest",
        ]
    )

    if latest:
        # SQLite CURRENT_TIMESTAMP is UTC.
        # Compare as timezone-aware UTC timestamps so relative
        # times do not get shifted by the local timezone offset.
        now = datetime.now(timezone.utc)

        for item in latest:
            try:
                clicked = datetime.strptime(
                    item["clicked_at"],
                    "%Y-%m-%d %H:%M:%S",
                ).replace(tzinfo=timezone.utc)

                seconds = max(
                    0,
                    int((now - clicked).total_seconds()),
                )

                if seconds < 60:
                    ago = "just now"
                elif seconds < 3600:
                    ago = f"{seconds // 60} min ago"
                else:
                    ago = f"{seconds // 3600} hr ago"

            except Exception:
                ago = item["clicked_at"]

            if item["attempts"] == 1:
                lines.append(
                    f"• {item['user_name']} — {ago}"
                )
            else:
                lines.append(
                    f"• {item['user_name']} — "
                    f"{item['attempts']} attempts • {ago}"
                )

    else:
        lines.append("• No attempts yet")

    return "\n".join(lines)


async def update_owner_dashboard(
    context: ContextTypes.DEFAULT_TYPE,
    token: str,
):
    conn = get_secret_db()

    try:
        row = conn.execute(
            """
            SELECT owner_message_id
            FROM secret_messages
            WHERE token = ?
            """,
            (token,),
        ).fetchone()
    finally:
        conn.close()

    if not row or not row["owner_message_id"]:
        return

    try:
        text = build_dashboard(token)

        await context.bot.edit_message_text(
            chat_id=OWNER_ID,
            message_id=row["owner_message_id"],
            text=text,
        )

    except Exception as exc:
        # Dashboard update failure must never break the click/reveal flow.
        print(f"[SECRET] Dashboard update failed: {exc}")


async def secret_command(update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat

    # ------------------------------------------------------------
    # OWNER DM ONLY
    # ------------------------------------------------------------

    if not user or (not _elisha_is_owner(user.id)):
        return

    if not chat or chat.type != "private":
        return

    raw = " ".join(context.args).strip()

    if "|" not in raw:
        await update.effective_message.reply_text(
            "🔐 Secret Message\n\n"
            "Use:\n"
            "/secret <GROUP_ID> <USER_ID> | <MESSAGE>\n\n"
            "Example:\n"
            "/secret -1001234567890 123456789 | "
            "You have a little secret 💌"
        )
        return

    target_part, secret_text = raw.split("|", 1)

    target_part = target_part.strip()
    secret_text = secret_text.strip()

    if not secret_text:
        await update.effective_message.reply_text(
            "🙂‍↔️ Secret message cannot be empty."
        )
        return

    if len(secret_text) > MAX_SECRET_LENGTH:
        await update.effective_message.reply_text(
            f"🙂‍↔️ Secret is too long.\n"
            f"Maximum: {MAX_SECRET_LENGTH} characters."
        )
        return

    parts = target_part.split()

    if len(parts) < 2:
        await update.effective_message.reply_text(
            "🙂‍↔️ Invalid format.\n\n"
            "Use:\n"
            "/secret <GROUP_ID> <USER_ID> | <MESSAGE>"
        )
        return

    try:
        group_id = int(parts[0])
        target_user_id = int(parts[1])
    except ValueError:
        await update.effective_message.reply_text(
            "🙂‍↔️ GROUP_ID and USER_ID must be numbers."
        )
        return

    # ------------------------------------------------------------
    # GET TARGET NAME
    # ------------------------------------------------------------

    target_name = f"User {target_user_id}"

    try:
        target = await context.bot.get_chat(target_user_id)

        if target.first_name:
            target_name = target.first_name

        if target.last_name:
            target_name += f" {target.last_name}"

    except Exception:
        pass

    token = secrets.token_urlsafe(16)

    conn = get_secret_db()

    try:
        conn.execute(
            """
            INSERT INTO secret_messages (
                token,
                target_user_id,
                target_name,
                secret_text,
                group_id,
                created_by
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                token,
                target_user_id,
                target_name,
                secret_text,
                group_id,
                user.id,
            ),
        )

        conn.commit()

    finally:
        conn.close()

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "💌 Tap to reveal",
                    callback_data=f"secret:{token}",
                )
            ]
        ]
    )

    # ------------------------------------------------------------
    # SEND SECRET CARD TO GROUP
    # ------------------------------------------------------------

    try:
        await context.bot.send_message(
            chat_id=group_id,
            text=(
                "💌 𝘚𝘰𝘮𝘦𝘰𝘯𝘦 𝘭𝘦𝘧𝘵 𝘢 𝘭𝘪𝘵𝘵𝘭𝘦 𝘴𝘦𝘤𝘳𝘦𝘵\n"
                "𝘏𝘦𝘳𝘦~ (𝘰𝘯𝘭𝘺 𝘴𝘩𝘦 𝘤𝘢𝘯 𝘰𝘱𝘦𝘯 𝘪𝘵)"
            ),
            reply_markup=keyboard,
        )

    except Exception as exc:

        conn = get_secret_db()

        try:
            conn.execute(
                "DELETE FROM secret_messages WHERE token = ?",
                (token,),
            )
            conn.commit()
        finally:
            conn.close()

        print(f"[SECRET] Group send failed: {exc}")

        await update.effective_message.reply_text(
            '⚠️ Failed to send secret message.\n\n'
            'check:\n'
            "• The bot is in the group\n"
            "• The bot has permission to send messages\n"
            "• GROUP_ID is correct"
        )

        return

    # ------------------------------------------------------------
    # CREATE LIVE OWNER DASHBOARD
    # ------------------------------------------------------------

    dashboard_text = build_dashboard(token)

    try:
        dashboard_message = await context.bot.send_message(
            chat_id=OWNER_ID,
            text=dashboard_text,
        )

        conn = get_secret_db()

        try:
            conn.execute(
                """
                UPDATE secret_messages
                SET owner_message_id = ?
                WHERE token = ?
                """,
                (
                    dashboard_message.message_id,
                    token,
                ),
            )
            conn.commit()

        finally:
            conn.close()

    except Exception as exc:
        print(f"[SECRET] Owner dashboard creation failed: {exc}")

    await update.effective_message.reply_text(
        "✅ Secret sent successfully.\n\n"
        f"👤 Target: {target_name}\n"
        f"🆔 User ID: {target_user_id}\n"
        f"👥 Group ID: {group_id}\n\n"
        "📊 Live click tracker created in your DM."
    )


async def secret_callback(
    update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if not query:
        return

    data = query.data or ""

    if not data.startswith("secret:"):
        return

    token = data.split(":", 1)[1].strip()

    # ------------------------------------------------------------
    # LOAD SECRET
    # ------------------------------------------------------------

    conn = get_secret_db()

    try:
        row = conn.execute(
            """
            SELECT
                target_user_id,
                target_name,
                secret_text
            FROM secret_messages
            WHERE token = ?
            """,
            (token,),
        ).fetchone()

        if row is None:
            await query.answer(
                "🚫 This secret is no longer available.",
                show_alert=True,
            )
            return

        # --------------------------------------------------------
        # RECORD EVERY CLICK
        # --------------------------------------------------------

        clicker_name = get_user_name(query.from_user)

        conn.execute(
            """
            INSERT INTO secret_clicks (
                token,
                user_id,
                user_name
            )
            VALUES (?, ?, ?)
            """,
            (
                token,
                query.from_user.id,
                clicker_name,
            ),
        )

        conn.execute(
            """
            UPDATE secret_messages
            SET total_clicks = total_clicks + 1
            WHERE token = ?
            """,
            (token,),
        )

        conn.commit()

    finally:
        conn.close()

    # ------------------------------------------------------------
    # UPDATE OWNER DM LIVE
    # ------------------------------------------------------------

    await update_owner_dashboard(
        context,
        token,
    )

    # ------------------------------------------------------------
    # ONLY TARGET CAN REVEAL
    # ------------------------------------------------------------

    if query.from_user.id != row["target_user_id"]:

        await query.answer(
            "🚫 Not for you~\n"
            "💌 Want to see it? Try again... 👀",
            show_alert=True,
        )

        return

    # ------------------------------------------------------------
    # TARGET USER
    # ------------------------------------------------------------

    reveal_text = (
        f'{row["target_name"]} ✨\n\n'
        f'💌 {row["secret_text"]}'
    )

    await query.answer(
        reveal_text[:200],
        show_alert=True,
    )

    # Target successfully revealed the secret.
    # Delete only the group card; keep tracker/database history intact.
    try:
        await query.message.delete()
        print(
            "[SECRET] Card deleted after reveal | "
            f"target={row['target_user_id']} "
            f"token={token}"
        )
    except Exception as exc:
        print(f"[SECRET] Card delete failed: {exc}")

    print(
        "[SECRET] Revealed | "
        f"target={row['target_user_id']} "
        f"token={token}"
    )


from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import sqlite3
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from app.handlers.api_keys import OWNER_ID


DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"
MAX_CLAIMS = 3


def get_claim_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS first3_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            message_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            claimed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(group_id, message_id, user_id)
        )
        """
    )

    conn.commit()
    return conn


def get_user_name(user) -> str:
    if not user:
        return "Unknown User"

    name = " ".join(
        part for part in [user.first_name, user.last_name]
        if part
    ).strip()

    if name:
        return name

    if user.username:
        return f"@{user.username}"

    return f"User {user.id}"


async def first3_callback(
    update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query

    if not query:
        return

    data = query.data or ""

    if not data.startswith("first3:"):
        return

    try:
        group_id, message_id = map(
            int,
            data.split(":", 1)[1].split(":"),
        )
    except (ValueError, TypeError):
        await query.answer(
            "⚠️ Invalid claim button.",
            show_alert=True,
        )
        return

    conn = get_claim_db()

    try:
        existing = conn.execute(
            """
            SELECT id
            FROM first3_claims
            WHERE group_id = ?
              AND message_id = ?
              AND user_id = ?
            """,
            (
                group_id,
                message_id,
                query.from_user.id,
            ),
        ).fetchone()

        if existing:
            await query.answer(
                "🎁 You already claimed your spot!",
                show_alert=True,
            )
            return

        total = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM first3_claims
            WHERE group_id = ?
              AND message_id = ?
            """,
            (
                group_id,
                message_id,
            ),
        ).fetchone()["total"]

        if total >= MAX_CLAIMS:
            await query.answer(
                "🔒 Sorry~ all 3 spots are already taken.",
                show_alert=True,
            )
            return

        user_name = get_user_name(query.from_user)
        position = total + 1

        try:
            conn.execute(
                """
                INSERT INTO first3_claims (
                    group_id,
                    message_id,
                    user_id,
                    user_name
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    group_id,
                    message_id,
                    query.from_user.id,
                    user_name,
                ),
            )
            conn.commit()

        except sqlite3.IntegrityError:
            await query.answer(
                "🎁 You already claimed your spot!",
                show_alert=True,
            )
            return

        await query.answer(
            f"🎉 Spot #{position} claimed!\n"
            "You made it into the first 3! 🎁",
            show_alert=True,
        )

        # --------------------------------------------------------
        # 🎁 AUTOMATIC DM SURPRISE
        # --------------------------------------------------------

        surprise_text = (
            "🎉 𝑪𝑶𝑵𝑮𝑹𝑨𝑻𝑼𝑳𝑨𝑻𝑰𝑶𝑵𝑺! 🎁\n\n"
            f"✨ 𝒀𝒐𝒖 𝒎𝒂𝒅𝒆 𝒊𝒕 𝒊𝒏𝒕𝒐 𝑺𝑷𝑶𝑻 #{position}!\n\n"
            "💌 𝑯𝒆𝒓𝒆’𝒔 𝒚𝒐𝒖𝒓 𝒍𝒊𝒕𝒕𝒍𝒆 𝒔𝒖𝒓𝒑𝒓𝒊𝒔𝒆…\n\n"
            "𝑻𝒉𝒂𝒏𝒌 𝒚𝒐𝒖 𝒇𝒐𝒓 𝒃𝒆𝒊𝒏𝒈 𝒐𝒏𝒆 𝒐𝒇 "
            "𝒕𝒉𝒆 𝒇𝒊𝒓𝒔𝒕 𝒕𝒉𝒓𝒆𝒆! 👀🎁\n\n"
            "✨ 𝑬𝒏𝒋𝒐𝒚 𝒚𝒐𝒖𝒓 𝒔𝒖𝒓𝒑𝒓𝒊𝒔𝒆! ✨"
        )

        try:
            await context.bot.send_message(
                chat_id=query.from_user.id,
                text=surprise_text,
            )
            print(
                "[FIRST3] Surprise DM sent | "
                f"user={query.from_user.id} "
                f"position={position}"
            )
        except Exception as exc:
            print(
                "[FIRST3] Surprise DM failed | "
                f"user={query.from_user.id} "
                f"error={exc}"
            )

        print(
            "[FIRST3] Claimed | "
            f"position={position} "
            f"user={query.from_user.id} "
            f"name={user_name} "
            f"group={group_id} "
            f"message={message_id}"
        )

        if position == MAX_CLAIMS:
            try:
                await query.edit_message_reply_markup(
                    reply_markup=InlineKeyboardMarkup(
                        [
                            [
                                InlineKeyboardButton(
                                    "🔒 𝑨𝑳𝑳 𝟑 𝑺𝑷𝑶𝑻𝑺 𝑪𝑳𝑨𝑰𝑴𝑬𝑫",
                                    callback_data="first3:closed",
                                )
                            ]
                        ]
                    )
                )
            except Exception as exc:
                print(
                    f"[FIRST3] Button update failed: {exc}"
                )

    finally:
        conn.close()


async def first3_command(
    update,
    context: ContextTypes.DEFAULT_TYPE,
):
    """Owner-only: /first3 <GROUP_ID>"""

    print(
        "[FIRST3] COMMAND RECEIVED | "
        f"user={update.effective_user.id if update.effective_user else 'unknown'} "
        f"args={context.args}",
        flush=True,
    )

    if not update.effective_user:
        return

    if (not _elisha_is_owner(update.effective_user.id)):
        return

    if not context.args:
        await update.effective_message.reply_text(
            "Usage:\n/first3 <GROUP_ID>"
        )
        return

    try:
        group_id = int(context.args[0])
    except ValueError:
        await update.effective_message.reply_text(
            "🙂‍↔️ Invalid Group ID."
        )
        return

    message_text = """🎁 𝑨 𝑳𝑰𝑻𝑻𝑳𝑬 𝑺𝑼𝑹𝑷𝑹𝑰𝑺𝑬 𝑰𝑺 𝑾𝑨𝑰𝑻𝑰𝑵𝑮… ✨

𝑺𝑶𝑴𝑬𝑻𝑯𝑰𝑵𝑮 𝑺𝑷𝑬𝑪𝑰𝑨𝑳 𝑰𝑺 𝑾𝑨𝑰𝑻𝑰𝑵𝑮 𝑭𝑶𝑹 𝑻𝑯𝑬 𝑭𝑨𝑺𝑻𝑬𝑺𝑻 𝑶𝑵𝑬𝑺. 👀

𝑻𝑯𝑰𝑺 𝑰𝑺𝑵’𝑻 𝑱𝑼𝑺𝑻 𝑨𝑵𝑶𝑻𝑯𝑬𝑹 𝑷𝑶𝑺𝑻. 𝑻𝑯𝑬𝑹𝑬’𝑺 𝑨 𝑳𝑰𝑻𝑻𝑳𝑬 𝑺𝑼𝑹𝑷𝑹𝑰𝑺𝑬 𝑯𝑰𝑫𝑫𝑬𝑵 𝑩𝑬𝑯𝑰𝑵𝑫 𝑻𝑯𝑰𝑺 𝑩𝑼𝑻𝑻𝑶𝑵. 🎁

𝑩𝑼𝑻 𝑯𝑬𝑹𝑬’𝑺 𝑻𝑯𝑬 𝑻𝑾𝑰𝑺𝑻…

⏳ 𝑶𝑵𝑳𝒀 𝑻𝑯𝑬 𝑭𝑰𝑹𝑺𝑻 𝟑 𝑷𝑬𝑶𝑷𝑳𝑬 𝑾𝑯𝑶 𝑪𝑳𝑨𝑰𝑴 𝑰𝑻 𝑾𝑰𝑳𝑳 𝑮𝑬𝑻 𝑻𝑯𝑬 𝑺𝑼𝑹𝑷𝑹𝑰𝑺𝑬. 🥇🥈🥉

𝑶𝑵𝑪𝑬 𝑻𝑯𝑶𝑺𝑬 𝟑 𝑺𝑷𝑶𝑻𝑺 𝑨𝑹𝑬 𝑮𝑶𝑵𝑬, 𝑻𝑯𝑬 𝑪𝑳𝑨𝑰𝑴 𝑾𝑰𝑳𝑳 𝑪𝑳𝑶𝑺𝑬. 🔒

𝑫𝑶𝑵’𝑻 𝑾𝑨𝑰𝑻 𝑭𝑶𝑹 𝑺𝑶𝑴𝑬𝑶𝑵𝑬 𝑬𝑳𝑺𝑬 𝑻𝑶 𝑮𝑹𝑨𝑩 𝑰𝑻.

𝑻𝑨𝑷 𝑩𝑬𝑳𝑶𝑾 𝑨𝑵𝑫 𝑺𝑬𝑬 𝑰𝑭 𝒀𝑶𝑼’𝑹𝑬 𝑭𝑨𝑺𝑻 𝑬𝑵𝑶𝑼𝑮𝑯. 👀✨"""

    # Send first, so Telegram gives us the real message ID.
    sent = await context.bot.send_message(
        chat_id=group_id,
        text=message_text,
    )

    # Now attach a callback containing the real message ID.
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🎁 𝑻𝑨𝑷 𝑻𝑶 𝑪𝑳𝑨𝑰𝑴",
                    callback_data=(
                        f"first3:{group_id}:{sent.message_id}"
                    ),
                )
            ]
        ]
    )

    try:
        from app.services.easy_buttons_pro import merge_easy_buttons, capture_live_group_card
        keyboard = merge_easy_buttons("first3_claim_card", chat_id=int(group_id), base_markup=keyboard, is_group=True) or keyboard
        capture_live_group_card("first3_claim_card", chat_id=int(group_id), text=message_text, sent_message=sent, reply_markup=keyboard)
    except Exception:
        pass
    await context.bot.edit_message_reply_markup(
        chat_id=group_id,
        message_id=sent.message_id,
        reply_markup=keyboard,
    )

    await update.effective_message.reply_text(
        "✅ First-3 surprise sent!\n\n"
        f"👥 Group: {group_id}\n"
        f"🆔 Message ID: {sent.message_id}\n"
        "🎁 Limit: 3 people"
    )

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
from telegram import Update
from telegram.ext import ContextTypes
from sqlalchemy import text
from app.db.session import SessionLocal

OWNER_ID = 8949872235
MAX_AMOUNT = 1_000_000_000


async def _process(update: Update, context: ContextTypes.DEFAULT_TYPE, action: str):
    message = update.effective_message
    actor = update.effective_user
    chat = update.effective_chat

    if not message or not actor or not chat:
        return
    if (not _elisha_is_owner(actor.id)):
        await message.reply_text("🙂‍↔️ Only the bot owner can use this command.")
        return
    if chat.type not in ("group", "supergroup"):
        await message.reply_text("Use this command in a group by replying to a member.")
        return

    replied = message.reply_to_message
    if not replied or not replied.from_user:
        await message.reply_text(f"Reply to a member's message with /{action} AMOUNT.")
        return

    target = replied.from_user
    if target.is_bot or _elisha_is_owner(target.id):
        await message.reply_text("🙂‍↔️ This member cannot receive or lose bonus points.")
        return

    args = context.args or []
    if len(args) != 1 or not args[0].isdigit():
        await message.reply_text(f"Usage: reply to a member's message with /{action} 500")
        return

    amount = int(args[0])
    if not 1 <= amount <= MAX_AMOUNT:
        await message.reply_text(f"Amount must be between 1 and {MAX_AMOUNT:,}.")
        return

    async with SessionLocal() as session:
        async with session.begin():
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS bonus_points (
                    chat_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    balance INTEGER NOT NULL DEFAULT 0 CHECK(balance >= 0),
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(chat_id, user_id)
                )
            """))
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS bonus_points_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    actor_id INTEGER NOT NULL,
                    target_user_id INTEGER NOT NULL,
                    action TEXT NOT NULL CHECK(action IN ('give','take')),
                    amount INTEGER NOT NULL CHECK(amount > 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))

            result = await session.execute(text("""
                SELECT balance FROM bonus_points
                WHERE chat_id=:chat_id AND user_id=:user_id
            """), {"chat_id": chat.id, "user_id": target.id})
            row = result.first()
            current = int(row[0]) if row else 0

            if action == "take" and current < amount:
                await message.reply_text(
                    f"🙂‍↔️ Insufficient bonus balance: {current:,} points."
                )
                return

            new_balance = current + amount if action == "give" else current - amount

            await session.execute(text("""
                INSERT INTO bonus_points(chat_id,user_id,balance,updated_at)
                VALUES(:chat_id,:user_id,:balance,CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id,user_id) DO UPDATE SET
                    balance=excluded.balance, updated_at=CURRENT_TIMESTAMP
            """), {"chat_id": chat.id, "user_id": target.id, "balance": new_balance})

            await session.execute(text("""
                INSERT INTO bonus_points_transactions
                    (chat_id,actor_id,target_user_id,action,amount)
                VALUES(:chat_id,:actor_id,:target_user_id,:action,:amount)
            """), {
                "chat_id": chat.id, "actor_id": actor.id,
                "target_user_id": target.id, "action": action, "amount": amount
            })

            # Ensure leaderboard can display members who have no previous quiz score.
            await session.execute(text("""
                INSERT INTO users(
                    id, username, first_name, last_name, created_at, updated_at
                )
                VALUES(
                    :id, :username, :first_name, :last_name,
                    CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                ON CONFLICT(id) DO UPDATE SET
                    username = COALESCE(excluded.username, users.username),
                    first_name = COALESCE(excluded.first_name, users.first_name),
                    last_name = COALESCE(excluded.last_name, users.last_name),
                    updated_at = CURRENT_TIMESTAMP
            """), {
                "id": target.id, "username": target.username,
                "first_name": target.first_name, "last_name": target.last_name
            })

    name = target.full_name or str(target.id)
    verb = "added to" if action == "give" else "deducted from"
    await message.reply_text(
        f"✅ {amount:,} bonus points {verb} {name}.\n"
        f"Current bonus balance: {new_balance:,}"
    )


async def give_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _process(update, context, "give")


async def take_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _process(update, context, "take")

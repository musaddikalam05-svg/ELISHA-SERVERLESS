from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio

import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"

# Keep the latest 5000 indexed messages per chat/topic.
MAX_CLEAR_INDEX_MESSAGES = 5000


_CLEAR_TABLE_READY = False
_CLEAR_PRUNE_COUNTER: dict[tuple[int, int], int] = {}


def _db():
    global _CLEAR_TABLE_READY

    # Wait for the main bot DB connection to release a temporary lock.
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")

    # The table is created only once per bot process, not on every message.
    if not _CLEAR_TABLE_READY:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clear_message_index (
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                thread_id INTEGER NOT NULL DEFAULT 0,
                sender_id INTEGER,
                sender_is_bot INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (chat_id, message_id)
            )
        """)
        columns = {
            row[1] for row in
            conn.execute("PRAGMA table_info(clear_message_index)")
        }
        if "created_at" not in columns:
            conn.execute(
                "ALTER TABLE clear_message_index "
                "ADD COLUMN created_at INTEGER NOT NULL DEFAULT 0"
            )
        conn.commit()
        _CLEAR_TABLE_READY = True

    return conn


def _thread_id(message) -> int:
    return int(getattr(message, "message_thread_id", None) or 0)


def _save_clear_message(chat_id, message_id, thread_id,
                        sender_id, sender_is_bot, created_at):
    """Save the index atomically and retry temporary SQLite write locks."""
    import time

    delays = (0.25, 0.75, 1.5, 2.5)
    last_error = None

    for attempt in range(len(delays) + 1):
        conn = None
        try:
            conn = _db()

            conn.execute(
                """
                INSERT OR REPLACE INTO clear_message_index
                (chat_id, message_id, thread_id, sender_id,
                 sender_is_bot, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (chat_id, message_id, thread_id,
                 sender_id, sender_is_bot, created_at),
            )

            _pkey = (int(chat_id), int(thread_id))
            _pcnt = _CLEAR_PRUNE_COUNTER.get(_pkey, 0) + 1
            _CLEAR_PRUNE_COUNTER[_pkey] = _pcnt
            if _pcnt % 200 == 0:
                conn.execute(
                    """
                    DELETE FROM clear_message_index
                    WHERE chat_id = ?
                      AND thread_id = ?
                      AND message_id NOT IN (
                          SELECT message_id
                          FROM clear_message_index
                          WHERE chat_id = ?
                            AND thread_id = ?
                          ORDER BY message_id DESC
                          LIMIT ?
                      )
                    """,
                    (chat_id, thread_id, chat_id, thread_id,
                     MAX_CLEAR_INDEX_MESSAGES),
                )

            # Insert and cleanup commit together.
            conn.commit()
            return

        except sqlite3.OperationalError as exc:
            last_error = exc

            if conn is not None:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass

            text = str(exc).lower()
            is_lock = "locked" in text or "busy" in text

            if not is_lock or attempt >= len(delays):
                raise

            time.sleep(delays[attempt])

        finally:
            if conn is not None:
                conn.close()

    if last_error is not None:
        raise last_error


async def track_clear_message(update, context):
    """Track group messages without blocking the bot event loop."""
    message = update.effective_message
    if message is None or message.chat is None:
        return

    if message.chat.type not in ("group", "supergroup"):
        return

    user = message.from_user
    sender_chat = getattr(message, "sender_chat", None)

    # Anonymous admin messages may use the group's sender_chat identity.
    if sender_chat is not None and sender_chat.id == message.chat.id:
        sender_id = message.chat.id
        sender_is_bot = 0
    elif user is not None:
        sender_id = user.id
        sender_is_bot = 1 if user.is_bot else 0
    else:
        return

    created_at = int(
        message.date.replace(tzinfo=timezone.utc).timestamp()
        if message.date and message.date.timestamp() > 0
        else datetime.now(timezone.utc).timestamp()
    )

    async def _bg_save():
        try:
            await asyncio.to_thread(
                _save_clear_message,
                message.chat.id,
                message.message_id,
                _thread_id(message),
                sender_id,
                sender_is_bot,
                created_at,
            )
        except Exception:
            pass

    asyncio.create_task(_bg_save())


async def delete_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Delete the command sender's indexed human messages from the last 1–3 days."""
    if len(context.args) != 1 or context.args[0].lower() not in ('1d', '2d', '3d'):
        if update.effective_message:
            await update.effective_message.reply_text(
                "ℹ️ Usage: <code>/delete 1d</code>, <code>/delete 2d</code>, or <code>/delete 3d</code>",
                parse_mode="HTML",
            )
        return
    days = {"1d": 1, "2d": 2, "3d": 3}[context.args[0].lower()]
    await _clear_execute(update, context, date_days=days)


async def clear_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Delete eligible human messages from the replied-to message through /clear."""
    # Date-based /clear modes are intentionally removed. Use /delete 1d|2d|3d.
    if context.args:
        return
    await _clear_execute(update, context, date_days=None)


async def _clear_execute(update, context, date_days=None):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if (
        message is None or chat is None or user is None
        or chat.type not in ("group", "supergroup")
    ):
        return

    # ELISHA_CLEAR_ALL_ADMINS_V98: Allow Bot Owner, Group Creator & Group Admins in ALL groups!
    if not _elisha_is_owner(user.id):
        try:
            member = await context.bot.get_chat_member(chat.id, user.id)
        except Exception as exc:
            print(f"/clear permission check failed: {exc}")
            return
        _st98 = str(getattr(getattr(member, "status", ""), "value", getattr(member, "status", ""))).lower().rsplit(".", 1)[-1]
        if _st98 not in ("administrator", "creator", "owner"):
            return

    thread_id = _thread_id(message)
    is_forum = bool(getattr(chat, "is_forum", False))

    if date_days is not None:
        cutoff = int(
            (datetime.now(timezone.utc) - timedelta(days=date_days)).timestamp()
        )
        conn = _db()
        try:
            rows = conn.execute(
                """
                SELECT message_id
                FROM clear_message_index
                WHERE chat_id = ?
                  AND thread_id = ?
                  AND sender_id = ?
                  AND sender_is_bot = 0
                  AND created_at >= ?
                  AND message_id != ?
                ORDER BY message_id ASC
                """,
                (chat.id, thread_id, user.id, cutoff, message.message_id),
            ).fetchall()
        finally:
            conn.close()

        ids = [int(row[0]) for row in rows]
        ids.append(int(message.message_id))
    else:
        target = message.reply_to_message
        if target is None:
            return

        target_thread_id = _thread_id(target)
        if is_forum:
            if thread_id <= 0 and target_thread_id > 0:
                thread_id = target_thread_id
            if (
                target_thread_id > 0 and thread_id > 0
                and target_thread_id != thread_id
            ):
                print(
                    f"/clear aborted: topic mismatch; command={thread_id}, "
                    f"target={target_thread_id}"
                )
                return

        if is_forum:
            # Keep forum deletion scoped to the exact topic using the
            # Bot-API-maintained topic index. Never scan the whole forum
            # without reliable topic metadata.
            conn = _db()
            try:
                rows = conn.execute(
                    """
                    SELECT message_id
                    FROM clear_message_index
                    WHERE chat_id = ?
                      AND thread_id = ?
                      AND message_id >= ?
                      AND message_id <= ?
                      AND sender_is_bot = 0
                    ORDER BY message_id ASC
                    """,
                    (
                        chat.id, thread_id,
                        int(target.message_id), int(message.message_id),
                    ),
                ).fetchall()
            finally:
                conn.close()
            ids = [int(row[0]) for row in rows]
        else:
            # Normal groups: the rolling index may not contain messages
            # sent before tracking was installed or while the bot was
            # offline. Scan Telegram history so the whole replied range is
            # covered, not just the replied-to message.
            try:
                from app.services.telethon_resolver import _get_client

                client = _get_client()
                if client is None:
                    raise RuntimeError("Telethon session is not configured")
                if not client.is_connected():
                    await client.connect()
                if not await client.is_user_authorized():
                    raise RuntimeError("Telethon session is not authorized")

                ids = []
                sender_cache = {}
                async for item in client.iter_messages(
                    chat.id,
                    min_id=int(target.message_id) - 1,
                    max_id=int(message.message_id),
                    reverse=True,
                    limit=MAX_CLEAR_INDEX_MESSAGES,
                ):
                    sender_id = getattr(item, "sender_id", None)
                    if sender_id is None:
                        continue
                    if sender_id not in sender_cache:
                        try:
                            sender_cache[sender_id] = await item.get_sender()
                        except Exception:
                            sender_cache[sender_id] = None
                    sender = sender_cache[sender_id]
                    if sender is None:
                        continue
                    if bool(getattr(sender, "bot", False)):
                        continue
                    ids.append(int(item.id))

            except Exception as exc:
                # Fall back to the fast index rather than silently doing
                # nothing; the report/log will make incomplete coverage clear.
                print(f"/clear Telethon range scan failed: {exc!r}")
                conn = _db()
                try:
                    rows = conn.execute(
                        """
                        SELECT message_id
                        FROM clear_message_index
                        WHERE chat_id = ? AND thread_id = ?
                          AND message_id >= ? AND message_id <= ?
                          AND sender_is_bot = 0
                        ORDER BY message_id ASC
                        """,
                        (chat.id, thread_id, int(target.message_id),
                         int(message.message_id)),
                    ).fetchall()
                finally:
                    conn.close()
                ids = [int(row[0]) for row in rows]

        # Include the replied-to message if it is human-authored, even if
        # it predates the rolling index. Never add a bot-authored target.
        target_user = getattr(target, "from_user", None)
        target_sender_chat = getattr(target, "sender_chat", None)
        target_is_human = (
            (target_user is not None and not target_user.is_bot)
            or (
                target_sender_chat is not None
                and target_sender_chat.id == chat.id
            )
        )
        if target_is_human and int(target.message_id) not in ids:
            ids.insert(0, int(target.message_id))

        # The invoking /clear command is human-authored and should be removed.
        ids.append(int(message.message_id))

        print(
            f"/clear indexed range: chat={chat.id}, topic={thread_id}, "
            f"start={target.message_id}, end={message.message_id}, "
            f"selected={len(ids)}"
        )

    # Delete concurrently; Bot API still processes each message individually.
    processed = 0
    failed = 0
    stale_ids = []
    unique_ids = list(dict.fromkeys(ids))[-MAX_CLEAR_INDEX_MESSAGES:]
    semaphore = asyncio.Semaphore(16)

    async def delete_one(msg_id):
        async with semaphore:
            try:
                await context.bot.delete_message(
                    chat_id=chat.id,
                    message_id=msg_id,
                )
                return msg_id, "deleted", None
            except Exception as exc:
                error = str(exc)
                if "message to delete not found" in error.lower():
                    return msg_id, "stale", error
                print(
                    f"/clear failed: chat={chat.id}, "
                    f"message={msg_id}, error={error}"
                )
                return msg_id, "failed", error

    results = await asyncio.gather(
        *(delete_one(msg_id) for msg_id in unique_ids)
    )

    deleted_ids = []
    for msg_id, status, error in results:
        if status == "deleted":
            processed += 1
            deleted_ids.append(msg_id)
        elif status == "stale":
            # Already absent: remove the obsolete index entry.
            stale_ids.append(msg_id)
        else:
            failed += 1

    # Remove only confirmed-deleted and already-absent IDs from the index.
    cleanup_ids = deleted_ids + stale_ids
    if cleanup_ids:
        conn = _db()
        try:
            conn.executemany(
                """
                DELETE FROM clear_message_index
                WHERE chat_id = ? AND message_id = ?
                """,
                [(chat.id, msg_id) for msg_id in cleanup_ids],
            )
            conn.commit()
        except Exception as exc:
            print(f"/clear index cleanup failed: {exc}")
        finally:
            conn.close()

    if processed or failed:
        try:
            actor = update.effective_user
            actor_name = actor.full_name if actor else "Unknown"

            report_text = (
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                "🧹 CLEAR COMPLETE 🧹\n"
                "✼ ✧ ₊\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬\n"
                f"👤 Cleared by: {actor_name}\n"
                f"🗑️ Messages deleted: {processed}\n"
                f"📍 Scope: {'Current Topic' if is_forum else 'Group'}\n"
                f"⚠️ Failed: {failed}\n"
                "▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬"
            )

            name_offset = report_text.index(actor_name)
            name_entity = None
            if actor:
                from telegram import MessageEntity
                name_entity = MessageEntity(
                    type=MessageEntity.TEXT_MENTION,
                    offset=len(report_text[:name_offset].encode("utf-16-le")) // 2,
                    length=len(actor_name.encode("utf-16-le")) // 2,
                    user=actor,
                )

            notice = await context.bot.send_message(
                chat_id=chat.id,
                message_thread_id=thread_id or None,
                text=report_text,
                entities=[name_entity] if name_entity else None,
            )

            async def remove_notice():
                await asyncio.sleep(5)
                try:
                    await context.bot.delete_message(
                        chat_id=chat.id,
                        message_id=notice.message_id,
                    )
                except Exception as exc:
                    print(f"/clear notice cleanup failed: {exc}")

            context.application.create_task(remove_notice())
        except Exception as exc:
            print(f"/clear notice failed: {exc}")

"""Forum-topic scoped scheduled auto-deletion protection."""
from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from telegram import Update
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import ContextTypes

from app.db.session import SessionLocal

logger = logging.getLogger(__name__)
_ready = False
_lock = asyncio.Lock()
_worker_task = None
_cleanup_tasks = {}
_cleanup_locks = {}
_threshold_cooldowns = {}

CREATE_SETTINGS = """
CREATE TABLE IF NOT EXISTS topic_auto_delete_settings (
    chat_id INTEGER NOT NULL,
    thread_id INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    interval_minutes INTEGER NOT NULL DEFAULT 15,
    last_run_at TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, thread_id)
)
"""
CREATE_MESSAGES = """
CREATE TABLE IF NOT EXISTS topic_auto_delete_messages (
    chat_id INTEGER NOT NULL,
    thread_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (chat_id, thread_id, message_id)
)
"""
CREATE_RECOVERY_TOPICS = """
CREATE TABLE IF NOT EXISTS topic_auto_delete_recovery_topics (
    chat_id INTEGER NOT NULL,
    thread_id INTEGER NOT NULL,
    enabled_after_message_id INTEGER NOT NULL DEFAULT 0,
    last_scanned_message_id INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chat_id, thread_id)
)
"""
VALID_INTERVALS = (5, 10, 15, 20, 30, 60)
VALID_THRESHOLDS = (100, 200, 500)
CREATE_OPTIONS = """
CREATE TABLE IF NOT EXISTS topic_auto_delete_options (
    chat_id INTEGER PRIMARY KEY,
    threshold_count INTEGER NOT NULL DEFAULT 500,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

async def get_cleanup_threshold(chat_id: int) -> int:
    await ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT threshold_count FROM topic_auto_delete_options WHERE chat_id=:c"),
            {"c": int(chat_id)},
        )
        row = result.first()
    return int(row[0]) if row else 500

async def set_cleanup_threshold(chat_id: int, threshold: int):
    if int(threshold) not in VALID_THRESHOLDS:
        raise ValueError("Unsupported cleanup threshold")
    await ensure_tables()
    async with SessionLocal() as session:
        await session.execute(
            text("""INSERT INTO topic_auto_delete_options(chat_id, threshold_count)
                VALUES (:c, :n) ON CONFLICT(chat_id) DO UPDATE SET
                threshold_count=excluded.threshold_count, updated_at=CURRENT_TIMESTAMP"""),
            {"c": int(chat_id), "n": int(threshold)},
        )
        await session.commit()

async def _get_mtproto():
    from app.services.telethon_resolver import _get_client
    client = _get_client()
    if client is None:
        raise RuntimeError("MTProto user session is not configured")
    if not client.is_connected():
        await client.connect()
    if not await client.is_user_authorized():
        raise RuntimeError("MTProto user session is not authorized")
    return client

async def _bulk_delete_ids(bot, chat_id, message_ids):
    """Delete only through the Telegram Bot API; never use the user session."""
    deleted = []
    failed = []
    ids = list(dict.fromkeys(int(x) for x in message_ids))
    for offset in range(0, len(ids), 100):
        batch = ids[offset:offset + 100]
        try:
            await bot.delete_messages(chat_id=int(chat_id), message_ids=batch)
            deleted.extend(batch)
        except (BadRequest, Forbidden, TelegramError) as batch_error:
            # A mixed batch may contain messages outside Telegram's 48-hour
            # Bot API deletion window. Retry individually so eligible messages
            # are still deleted and old/inaccessible ones are reported.
            logger.warning(
                "Bot API bulk delete batch failed chat=%s count=%s error=%s; retrying individually",
                chat_id, len(batch), batch_error,
            )
            for message_id in batch:
                try:
                    await bot.delete_message(chat_id=int(chat_id), message_id=message_id)
                    deleted.append(message_id)
                except (BadRequest, Forbidden, TelegramError) as exc:
                    failed.append(message_id)
                    logger.warning(
                        "Bot API could not delete message chat=%s message=%s reason=%s",
                        chat_id, message_id, exc,
                    )
        await asyncio.sleep(0)
    logger.info(
        "Bot API topic deletion result chat=%s deleted=%s failed=%s",
        chat_id, len(deleted), len(failed),
    )
    return deleted

async def _delete_topic_history(application, chat_id: int, thread_id: int):
    """Close one topic, bulk-delete its history in background, then reopen it."""
    key = (int(chat_id), int(thread_id))
    lock = _cleanup_locks.setdefault(key, asyncio.Lock())
    async with lock:
        enabled, _ = await get_topic_setting(*key)
        master, _ = await get_topic_setting(key[0], 0)
        if not enabled or not master:
            return 0
        closed = False
        try:
            await application.bot.close_forum_topic(chat_id=key[0], message_thread_id=key[1])
            closed = True
            client = await _get_mtproto()
            entity = await client.get_entity(key[0])
            ids = []
            async for msg in client.iter_messages(entity, reply_to=key[1], limit=None):
                if getattr(msg, "action", None) is None:
                    ids.append(int(msg.id))
            deleted = await _bulk_delete_ids(application.bot, key[0], ids)
            async with SessionLocal() as session:
                await session.execute(
                    text("DELETE FROM topic_auto_delete_messages WHERE chat_id=:c AND thread_id=:t"),
                    {"c": key[0], "t": key[1]},
                )
                await session.execute(
                    text("UPDATE topic_auto_delete_settings SET last_run_at=:n WHERE chat_id=:c AND thread_id=:t"),
                    {"n": datetime.now(timezone.utc).isoformat(), "c": key[0], "t": key[1]},
                )
                await session.commit()
            logger.info("Threshold cleanup completed chat=%s topic=%s deleted=%s", *key, len(deleted))
            return len(deleted)
        finally:
            if closed:
                try:
                    await application.bot.reopen_forum_topic(chat_id=key[0], message_thread_id=key[1])
                except Exception:
                    logger.exception("Could not reopen topic after cleanup chat=%s topic=%s", *key)

async def _delete_tracked_topic_background(bot, chat_id: int, thread_id: int):
    key = (int(chat_id), int(thread_id))
    lock = _cleanup_locks.setdefault(key, asyncio.Lock())
    async with lock:
        enabled, _ = await get_topic_setting(*key)
        master, _ = await get_topic_setting(key[0], 0)
        if not enabled or not master:
            return
        async with SessionLocal() as session:
            result = await session.execute(
                text("SELECT message_id FROM topic_auto_delete_messages WHERE chat_id=:c AND thread_id=:t ORDER BY message_id"),
                {"c": key[0], "t": key[1]},
            )
            ids = [int(r[0]) for r in result.fetchall()]
        if not ids:
            return
        completed = await _bulk_delete_ids(bot, key[0], ids)
        if completed:
            async with SessionLocal() as session:
                for mid in completed:
                    await session.execute(
                        text("DELETE FROM topic_auto_delete_messages WHERE chat_id=:c AND thread_id=:t AND message_id=:m"),
                        {"c": key[0], "t": key[1], "m": mid},
                    )
                await session.commit()

def _schedule_cleanup(coro, key):
    existing = _cleanup_tasks.get(key)
    if existing and not existing.done():
        coro.close()
        return False
    task = asyncio.create_task(coro, name=f"topic-auto-delete-{key[0]}-{key[1]}")
    _cleanup_tasks[key] = task
    def _finished(done):
        _cleanup_tasks.pop(key, None)
        try:
            done.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Background topic cleanup failed for %s", key)
    task.add_done_callback(_finished)
    return True


async def ensure_tables():
    global _ready
    if _ready:
        return
    async with _lock:
        if _ready:
            return
        async with SessionLocal() as session:
            await session.execute(text(CREATE_SETTINGS))
            await session.execute(text(CREATE_MESSAGES))
            await session.execute(text(CREATE_RECOVERY_TOPICS))
            await session.execute(text(CREATE_OPTIONS))
            await session.commit()
        _ready = True


_TOPIC_SETTING_CACHE: dict[tuple[int, int], tuple[float, bool, int]] = {}
_TOPIC_SETTING_TTL = 60.0


async def get_topic_setting(chat_id: int, thread_id: int):
    import time as _t
    _key = (int(chat_id), int(thread_id))
    _now = _t.monotonic()
    _hit = _TOPIC_SETTING_CACHE.get(_key)
    if _hit is not None and (_now - _hit[0]) < _TOPIC_SETTING_TTL:
        return (_hit[1], _hit[2])
    await ensure_tables()
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT enabled, interval_minutes FROM topic_auto_delete_settings "
                 "WHERE chat_id=:c AND thread_id=:t"),
            {"c": _key[0], "t": _key[1]},
        )
        row = result.first()
    res = (bool(row[0]), int(row[1])) if row else (False, 15)
    _TOPIC_SETTING_CACHE[_key] = (_now, res[0], res[1])
    return res


async def set_topic_enabled(chat_id: int, thread_id: int, enabled: bool, baseline_message_id: int | None = None):
    _TOPIC_SETTING_CACHE.pop((int(chat_id), int(thread_id)), None)
    await ensure_tables()
    now = datetime.now(timezone.utc).isoformat()
    async with SessionLocal() as session:
        await session.execute(
            text("""INSERT INTO topic_auto_delete_settings
                (chat_id, thread_id, enabled, interval_minutes, last_run_at)
                VALUES (:c, :t, :e, 15, :now)
                ON CONFLICT(chat_id, thread_id) DO UPDATE SET
                enabled=excluded.enabled, last_run_at=excluded.last_run_at,
                updated_at=CURRENT_TIMESTAMP"""),
            {"c": int(chat_id), "t": int(thread_id), "e": int(enabled), "now": now},
        )
        if not enabled:
            await session.execute(
                text("DELETE FROM topic_auto_delete_messages WHERE chat_id=:c AND thread_id=:t"),
                {"c": int(chat_id), "t": int(thread_id)},
            )
        elif baseline_message_id is not None and int(thread_id) > 0:
            # Start recovery strictly after the /antispam command that enabled this topic.
            baseline = max(0, int(baseline_message_id))
            await session.execute(
                text("""INSERT INTO topic_auto_delete_recovery_topics
                    (chat_id, thread_id, enabled_after_message_id, last_scanned_message_id)
                    VALUES (:c, :t, :b, :b)
                    ON CONFLICT(chat_id, thread_id) DO UPDATE SET
                    enabled_after_message_id=excluded.enabled_after_message_id,
                    last_scanned_message_id=excluded.last_scanned_message_id,
                    updated_at=CURRENT_TIMESTAMP"""),
                {"c": int(chat_id), "t": int(thread_id), "b": baseline},
            )
        await session.commit()


async def set_topic_interval(chat_id: int, thread_id: int, minutes: int):
    _TOPIC_SETTING_CACHE.pop((int(chat_id), int(thread_id)), None)
    if minutes not in VALID_INTERVALS:
        raise ValueError("Unsupported interval")
    await ensure_tables()
    now = datetime.now(timezone.utc).isoformat()
    async with SessionLocal() as session:
        await session.execute(
            text("""INSERT INTO topic_auto_delete_settings
                (chat_id, thread_id, enabled, interval_minutes, last_run_at)
                VALUES (:c, :t, 0, :m, :now)
                ON CONFLICT(chat_id, thread_id) DO UPDATE SET
                interval_minutes=excluded.interval_minutes,
                updated_at=CURRENT_TIMESTAMP"""),
            {"c": int(chat_id), "t": int(thread_id), "m": int(minutes), "now": now},
        )
        await session.commit()


async def _is_admin(bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return getattr(member, "status", None) in ("creator", "administrator")
    except Exception:
        logger.exception("Auto-deletion admin verification failed")
        return False


async def antispam_topic_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not chat or chat.type not in ("group", "supergroup"):
        return
    thread_id = getattr(message, "message_thread_id", None)
    if not thread_id:
        await message.reply_text('⚠️ Use /antispam inside a Forum Topic.')
        return
    if not user or not await _is_admin(context.bot, chat.id, user.id):
        await message.reply_text('🔒 Only group administrators can manage protection for this topic.')
        return
    enabled, interval = await get_topic_setting(chat.id, thread_id)
    global_enabled, global_interval = await get_topic_setting(chat.id, 0)
    if not enabled:
        interval = global_interval
    await set_topic_interval(chat.id, thread_id, interval)
    await set_topic_enabled(chat.id, thread_id, not enabled, baseline_message_id=message.message_id if not enabled else None)
    status = "ON 🟢" if not enabled else "OFF 🔴"
    await message.reply_text(
        f"🛡️ **Topic Auto Deletion: {status}**\n"
        f"⏱️ Interval: **{interval} minutes**\n"
        "Only messages in this topic are included.\n"
        + ("Global master switch is OFF; enable it in Settings → Anti-Spam → Auto Deletion." if not global_enabled else "Global protection is active."),
        parse_mode="Markdown",
    )


async def track_topic_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    chat = update.effective_chat
    if not message or not chat or chat.type not in ("group", "supergroup"):
        return
    thread_id = getattr(message, "message_thread_id", None)
    if not thread_id or (message.text or "").lstrip().startswith("/"):
        return
    enabled, _ = await get_topic_setting(chat.id, thread_id)
    global_enabled, _ = await get_topic_setting(chat.id, 0)
    if not enabled or not global_enabled:
        return
    await ensure_tables()
    async with SessionLocal() as session:
        await session.execute(
            text("""INSERT OR IGNORE INTO topic_auto_delete_messages
                (chat_id, thread_id, message_id, created_at)
                VALUES (:c, :t, :m, :now)"""),
            {
                "c": int(chat.id), "t": int(thread_id), "m": int(message.message_id),
                "now": datetime.now(timezone.utc).isoformat(),
            },
        )
        await session.commit()


async def _delete_due_topics(application):
    await ensure_tables()
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT chat_id, thread_id, interval_minutes, last_run_at FROM topic_auto_delete_settings WHERE enabled=1 AND thread_id<>0")
        )
        settings = result.fetchall()

    for chat_id, thread_id, interval, last_run in settings:
        master, _ = await get_topic_setting(int(chat_id), 0)
        if not master:
            continue
        try:
            last = datetime.fromisoformat(last_run)
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
        except Exception:
            last = now
        if (now - last).total_seconds() < int(interval) * 60:
            continue
        key = (int(chat_id), int(thread_id))
        if _schedule_cleanup(_delete_tracked_topic_background(application.bot, *key), key):
            async with SessionLocal() as session:
                await session.execute(
                    text("UPDATE topic_auto_delete_settings SET last_run_at=:n WHERE chat_id=:c AND thread_id=:t"),
                    {"n": now.isoformat(), "c": key[0], "t": key[1]},
                )
                await session.commit()

async def _check_thresholds(application):
    threshold_cache = {}
    async with SessionLocal() as session:
        result = await session.execute(
            text("""SELECT s.chat_id, s.thread_id, COUNT(m.message_id)
                FROM topic_auto_delete_settings s
                JOIN topic_auto_delete_settings g ON g.chat_id=s.chat_id AND g.thread_id=0 AND g.enabled=1
                LEFT JOIN topic_auto_delete_messages m ON m.chat_id=s.chat_id AND m.thread_id=s.thread_id
                WHERE s.thread_id<>0 AND s.enabled=1
                GROUP BY s.chat_id, s.thread_id""")
        )
        rows = result.fetchall()
    for chat_id, thread_id, count in rows:
        chat_id, thread_id, count = int(chat_id), int(thread_id), int(count)
        threshold = threshold_cache.setdefault(chat_id, await get_cleanup_threshold(chat_id))
        key = (chat_id, thread_id)
        cooldown_until = _threshold_cooldowns.get(key, 0.0)
        if count > threshold and key not in _cleanup_tasks and time.monotonic() >= cooldown_until:
            _threshold_cooldowns[key] = time.monotonic() + 30.0
            _schedule_cleanup(_delete_topic_history(application, chat_id, thread_id), key)


async def _worker(application):
    while True:
        try:
            await _delete_due_topics(application)
            await _check_thresholds(application)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Topic auto-deletion worker failed; it will retry")
        await asyncio.sleep(5)


async def start_topic_auto_delete_worker(application):
    global _worker_task
    if not (_worker_task and not _worker_task.done()):
        await ensure_tables()
        _worker_task = asyncio.create_task(_worker(application), name="topic-auto-delete-worker")
    try:
        from app.services.topic_auto_delete_recovery import start_topic_auto_delete_recovery_worker
        await start_topic_auto_delete_recovery_worker(application)
    except Exception:
        logger.exception("Could not start MTProto topic recovery worker")


async def stop_topic_auto_delete_worker(application=None):
    global _worker_task
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    _worker_task = None
    try:
        from app.services.topic_auto_delete_recovery import stop_topic_auto_delete_recovery_worker
        await stop_topic_auto_delete_recovery_worker()
    except Exception:
        logger.exception("Could not stop MTProto topic recovery worker")


async def topic_auto_delete_settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    logger.info("Auto Deletion callback received: %s from user %s", query.data, query.from_user.id)
    # ELISHA_SETTINGS_RBAC_V92
    parts = (query.data or "").split(":")
    try:
        chat_id = int(parts[1])
        action = parts[2]
    except (ValueError, IndexError):
        await query.answer("Invalid Auto Deletion setting.", show_alert=True)
        return
    from app.services.settings_rbac_pro import (
        NO_ACCESS_ALERT as _TAD_NO_ACCESS,
        can_manage_group_settings as _tad_can_manage,
        enforce_toggle_lock as _tad_enforce_toggle,
    )
    if not await _tad_can_manage(context.bot, chat_id, query.from_user.id):
        await query.answer(_TAD_NO_ACCESS, show_alert=True)
        return

    if action == "open":
        enabled, interval = await get_topic_setting(chat_id, 0)
        # Global master status is stored separately in group-level control row.
        await ensure_tables()
        async with SessionLocal() as session:
            result = await session.execute(
                text("SELECT enabled, interval_minutes FROM topic_auto_delete_settings "
                     "WHERE chat_id=:c AND thread_id=0"),
                {"c": chat_id},
            )
            row = result.first()
        enabled, interval = (bool(row[0]), int(row[1])) if row else (False, 15)
        threshold = await get_cleanup_threshold(chat_id)
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard = [
            [InlineKeyboardButton(
                f"🌐 Global Auto Deletion · {'🟢 ON' if enabled else '🔴 OFF'}",
                callback_data=f"topic_autodelete:{chat_id}:toggle",
            )],
            [InlineKeyboardButton("⏱ Change interval", callback_data=f"topic_autodelete:{chat_id}:interval")],
            [InlineKeyboardButton(f"📦 Cleanup threshold · {threshold}", callback_data=f"topic_autodelete:{chat_id}:threshold")],
            [InlineKeyboardButton("🗑️ Delete Now", callback_data=f"topic_autodelete:{chat_id}:delete_now")],
            [InlineKeyboardButton("ℹ️ Topic control: use /antispam inside a topic", callback_data=f"topic_autodelete:{chat_id}:info")],
            [InlineKeyboardButton("⬅️ Back to Anti-Spam", callback_data=f"topic_autodelete:{chat_id}:back")],
        ]
        await query.edit_message_text(
            f"🧹 <b>Auto Deletion</b>\n\nGlobal: <b>{'ON 🟢' if enabled else 'OFF 🔴'}</b>\n"
            f"Default interval: <b>{interval} minutes</b>\n"
        f"Auto-close cleanup threshold: <b>{await get_cleanup_threshold(chat_id)} messages</b>\n\n"
            "Only tracked messages in protected forum topics are deleted.",
            reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML",
        )
        await query.answer()
        return

    if action == "toggle":
        await ensure_tables()
        async with SessionLocal() as session:
            result = await session.execute(
                text("SELECT enabled, interval_minutes FROM topic_auto_delete_settings "
                     "WHERE chat_id=:c AND thread_id=0"), {"c": chat_id}
            )
            row = result.first()
            enabled = not (bool(row[0]) if row else False)
            if not await _tad_enforce_toggle(context.bot, query, chat_id, "topic_autodelete:global", "Global Auto Deletion", turning_on=enabled):
                return
            interval = int(row[1]) if row else 15
            now = datetime.now(timezone.utc).isoformat()
            await session.execute(
                text("""INSERT INTO topic_auto_delete_settings
                    (chat_id, thread_id, enabled, interval_minutes, last_run_at)
                    VALUES (:c, 0, :e, :m, :now)
                    ON CONFLICT(chat_id, thread_id) DO UPDATE SET
                    enabled=excluded.enabled, updated_at=CURRENT_TIMESTAMP"""),
                {"c": chat_id, "e": int(enabled), "m": interval, "now": now},
            )
            # Turning the master switch off discards pending batches and resets
            # each topic's timer so re-enabling never triggers a stale batch.
            if not enabled:
                await session.execute(
                    text("DELETE FROM topic_auto_delete_messages WHERE chat_id=:c"),
                    {"c": chat_id},
                )
            await session.execute(
                text("UPDATE topic_auto_delete_settings SET last_run_at=:now "
                     "WHERE chat_id=:c AND thread_id<>0"),
                {"now": now, "c": chat_id},
            )
            await session.commit()
        await query.answer(f"Global Auto Deletion {'ON' if enabled else 'OFF'}")
        await topic_auto_delete_settings_callback(update, context) if False else None
        # Re-open same screen with current status.
        await _render_settings(query, chat_id)
        return

    if action == "threshold":
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        current = await get_cleanup_threshold(chat_id)
        keyboard = [[InlineKeyboardButton(f"{'✓ ' if n == current else ''}{n} messages", callback_data=f"topic_autodelete:{chat_id}:threshold_set:{n}")] for n in VALID_THRESHOLDS]
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f"topic_autodelete:{chat_id}:open")])
        await query.edit_message_text('📦 <b>Automatic topic cleanup threshold</b>\n\nOnce the threshold is exceeded, the selected protected topic temporarily locks hoga, messages bulk-delete honge, phir topic reopen hoga.', reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
        await query.answer()
        return

    if action == "threshold_set" and len(parts) == 4:
        threshold = int(parts[3])
        if threshold not in VALID_THRESHOLDS:
            await query.answer("Invalid threshold.", show_alert=True)
            return
        await set_cleanup_threshold(chat_id, threshold)
        await query.answer(f"Threshold set to {threshold} messages")
        await _render_settings(query, chat_id)
        return

    if action == "interval":
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        _, current_interval = await get_topic_setting(chat_id, 0)
        keyboard = [
            [InlineKeyboardButton(f"{'✓ ' if m == current_interval else ''}{m} minutes", callback_data=f"topic_autodelete:{chat_id}:set:{m}")]
            for m in VALID_INTERVALS
        ]
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f"topic_autodelete:{chat_id}:open")])
        await query.edit_message_text("⏱ <b>Choose default deletion interval</b>", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
        await query.answer()
        return

    if action == "set" and len(parts) == 4:
        minutes = int(parts[3])
        if minutes not in VALID_INTERVALS:
            await query.answer("Invalid interval.", show_alert=True)
            return
        await ensure_tables()
        async with SessionLocal() as session:
            now = datetime.now(timezone.utc).isoformat()
            await session.execute(
                text("""INSERT INTO topic_auto_delete_settings
                    (chat_id, thread_id, enabled, interval_minutes, last_run_at)
                    VALUES (:c, 0, 0, :m, :now)
                    ON CONFLICT(chat_id, thread_id) DO UPDATE SET
                    interval_minutes=excluded.interval_minutes, updated_at=CURRENT_TIMESTAMP"""),
                {"c": chat_id, "m": minutes, "now": now},
            )
            # Apply the chosen default interval to existing protected topics too.
            await session.execute(
                text("UPDATE topic_auto_delete_settings SET interval_minutes=:m, updated_at=CURRENT_TIMESTAMP "
                     "WHERE chat_id=:c AND thread_id<>0"),
                {"c": chat_id, "m": minutes},
            )
            await session.commit()
        await query.answer(f"Interval set to {minutes} minutes.")
        await _render_settings(query, chat_id)
        return


    if action == "delete_now":
        await ensure_tables()
        async with SessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT s.thread_id, COUNT(m.message_id)
                    FROM topic_auto_delete_settings s
                    LEFT JOIN topic_auto_delete_messages m
                      ON m.chat_id=s.chat_id AND m.thread_id=s.thread_id
                    WHERE s.chat_id=:c AND s.thread_id<>0 AND s.enabled=1
                    GROUP BY s.thread_id
                    ORDER BY s.thread_id
                """),
                {"c": chat_id},
            )
            topics = result.fetchall()

        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        if not topics:
            keyboard = [[
                InlineKeyboardButton(
                    "⬅️ Back",
                    callback_data=f"topic_autodelete:{chat_id}:open",
                )
            ]]
            await query.edit_message_text(
                "🗑️ <b>Delete Now</b>\n\n"
                "No enabled protected topics found.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="HTML",
            )
            await query.answer()
            return

        keyboard = [
            [
                InlineKeyboardButton(
                    f"Topic #{int(thread_id)} · {int(count)} messages",
                    callback_data=(
                        f"topic_autodelete:{chat_id}:delete_confirm:{int(thread_id)}"
                    ),
                )
            ]
            for thread_id, count in topics
        ]
        keyboard.append([
            InlineKeyboardButton(
                "⬅️ Back",
                callback_data=f"topic_autodelete:{chat_id}:open",
            )
        ])

        await query.edit_message_text(
            "🗑️ <b>Delete Now</b>\n\n"
            "Select a protected topic.\n"
            "Only messages tracked for that topic will be considered.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        await query.answer()
        return

    if action in ("delete_confirm", "delete_execute") and len(parts) == 4:
        try:
            thread_id = int(parts[3])
        except ValueError:
            await query.answer("Invalid topic.", show_alert=True)
            return

        if thread_id <= 0:
            await query.answer("Invalid topic.", show_alert=True)
            return

        await ensure_tables()

        async with SessionLocal() as session:
            setting_result = await session.execute(
                text("""
                    SELECT enabled
                    FROM topic_auto_delete_settings
                    WHERE chat_id=:c AND thread_id=:t
                """),
                {"c": chat_id, "t": thread_id},
            )
            topic_setting = setting_result.first()

            master_result = await session.execute(
                text("""
                    SELECT enabled
                    FROM topic_auto_delete_settings
                    WHERE chat_id=:c AND thread_id=0
                """),
                {"c": chat_id},
            )
            master_setting = master_result.first()

            count_result = await session.execute(
                text("""
                    SELECT COUNT(*)
                    FROM topic_auto_delete_messages
                    WHERE chat_id=:c AND thread_id=:t
                """),
                {"c": chat_id, "t": thread_id},
            )
            message_count = int(count_result.scalar() or 0)

        if (
            not topic_setting
            or not bool(topic_setting[0])
            or not master_setting
            or not bool(master_setting[0])
        ):
            await query.answer(
                "This topic or global protection is OFF.",
                show_alert=True,
            )
            return

        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        if action == "delete_confirm":
            keyboard = [
                [
                    InlineKeyboardButton(
                        "✅ Confirm Delete",
                        callback_data=(
                            f"topic_autodelete:{chat_id}:delete_execute:{thread_id}"
                        ),
                    )
                ],
                [
                    InlineKeyboardButton(
                        "❌ Cancel",
                        callback_data=f"topic_autodelete:{chat_id}:delete_now",
                    )
                ],
            ]

            await query.edit_message_text(
                f"⚠️ <b>Confirm immediate deletion</b>\n\n"
                f"Topic: <b>#{thread_id}</b>\n"
                f"Tracked messages: <b>{message_count}</b>\n\n"
                "Only this topic's tracked messages will be deleted.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="HTML",
            )
            await query.answer()
            return

        # Re-check protection immediately before deleting.
        async with SessionLocal() as session:
            result = await session.execute(
                text("""
                    SELECT message_id
                    FROM topic_auto_delete_messages
                    WHERE chat_id=:c AND thread_id=:t
                    ORDER BY message_id
                """),
                {"c": chat_id, "t": thread_id},
            )
            message_ids = [int(row[0]) for row in result.fetchall()]

        key = (int(chat_id), int(thread_id))
        started = _schedule_cleanup(_delete_tracked_topic_background(context.bot, *key), key)
        keyboard = [[InlineKeyboardButton(
            "⬅️ Back to Auto Deletion",
            callback_data=f"topic_autodelete:{chat_id}:open",
        )]]
        await query.edit_message_text(
            f"🗑️ <b>Background deletion {'started' if started else 'already running'}</b>\n\n"
            f"Topic: <b>#{thread_id}</b>\n"
            f"Tracked messages: <b>{len(message_ids)}</b>\n\n"
            'Deletion will continue in the background without pausing regular bot updates.',
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML",
        )
        await query.answer()
        return

    if action == "info":
        await query.answer("Use /antispam inside the forum topic to toggle that topic.", show_alert=True)
        return
    if action == "back":
        # Return to the existing Anti-Spam panel through its existing callback.
        await query.answer()
        await query.edit_message_text("⬅️ Open Settings → Anti-Spam again to view all controls.")
        return
    await query.answer("Unknown Auto Deletion action.", show_alert=True)


async def _render_settings(query, chat_id):
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    async with SessionLocal() as session:
        result = await session.execute(
            text("SELECT enabled, interval_minutes FROM topic_auto_delete_settings "
                 "WHERE chat_id=:c AND thread_id=0"), {"c": chat_id}
        )
        row = result.first()
    enabled, interval = (bool(row[0]), int(row[1])) if row else (False, 15)
    threshold = await get_cleanup_threshold(chat_id)
    keyboard = [
        [InlineKeyboardButton(f"🌐 Global Auto Deletion · {'🟢 ON' if enabled else '🔴 OFF'}", callback_data=f"topic_autodelete:{chat_id}:toggle")],
        [InlineKeyboardButton("⏱ Change interval", callback_data=f"topic_autodelete:{chat_id}:interval")],
        [InlineKeyboardButton(f"📦 Cleanup threshold · {threshold}", callback_data=f"topic_autodelete:{chat_id}:threshold")],
        [InlineKeyboardButton("🗑️ Delete Now", callback_data=f"topic_autodelete:{chat_id}:delete_now")],
        [InlineKeyboardButton("ℹ️ Topic control: use /antispam inside a topic", callback_data=f"topic_autodelete:{chat_id}:info")],
        [InlineKeyboardButton("⬅️ Back to Anti-Spam", callback_data=f"settings_antispam:{chat_id}")],
    ]
    await query.edit_message_text(
        f"🧹 <b>Auto Deletion</b>\n\nGlobal: <b>{'ON 🟢' if enabled else 'OFF 🔴'}</b>\n"
        f"Default interval: <b>{interval} minutes</b>\n"
        f"Auto-close cleanup threshold: <b>{threshold} messages</b>\n\n"
        "Protected topics are cleaned in the background.",
        reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML",
    )


"""MTProto topic-only history recovery for Forum Topic Auto Deletion.

The worker reuses ELISHA's existing authorized user-session singleton and
queries each enabled forum topic with Telethon's reply_to filter. It only
queues missed messages in the existing Auto Deletion table; the existing
worker performs deletion and honors the configured interval.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.telethon_resolver import _get_client

logger = logging.getLogger(__name__)

_TASK = None
_POLL_SECONDS = 12
_BATCH_SIZE = 400


def _is_recoverable_user_message(message):
    # Match the existing Bot API tracker: skip service messages and slash
    # commands, but include ordinary text, media, stickers, and other content.
    if getattr(message, "action", None) is not None:
        return False
    raw_text = (getattr(message, "message", None) or "").lstrip()
    return not raw_text.startswith("/")


async def _active_topics():
    async with SessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT s.chat_id, s.thread_id, COALESCE(master.enabled, 0)
                FROM topic_auto_delete_settings AS s
                LEFT JOIN topic_auto_delete_settings AS master
                  ON master.chat_id=s.chat_id AND master.thread_id=0
                WHERE s.thread_id<>0 AND s.enabled=1
                ORDER BY s.chat_id, s.thread_id
            """)
        )
        rows = result.fetchall()

    grouped = {}
    for chat_id, thread_id, global_enabled in rows:
        entry = grouped.setdefault(int(chat_id), {
            "global_enabled": bool(global_enabled),
            "topics": [],
        })
        entry["topics"].append(int(thread_id))
        entry["global_enabled"] = bool(global_enabled)
    return grouped


async def _latest_topic_message_id(client, entity, thread_id):
    # Telethon maps reply_to to Telegram's topic/replies history endpoint.
    async for message in client.iter_messages(
        entity,
        reply_to=int(thread_id),
        limit=1,
    ):
        return int(message.id)
    return int(thread_id)


async def _get_or_initialize_topic_state(client, entity, chat_id, thread_id):
    async with SessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT enabled_after_message_id, last_scanned_message_id
                FROM topic_auto_delete_recovery_topics
                WHERE chat_id=:c AND thread_id=:t
            """),
            {"c": int(chat_id), "t": int(thread_id)},
        )
        row = result.first()

    if row:
        return max(int(row[0]), int(row[1]))

    # Existing protected topics on first install get a safe baseline at the
    # current topic tail. This prevents deleting old history retroactively.
    latest_id = await _latest_topic_message_id(client, entity, thread_id)
    async with SessionLocal() as session:
        await session.execute(
            text("""
                INSERT OR IGNORE INTO topic_auto_delete_recovery_topics
                    (chat_id, thread_id, enabled_after_message_id,
                     last_scanned_message_id)
                VALUES (:c, :t, :m, :m)
            """),
            {"c": int(chat_id), "t": int(thread_id), "m": latest_id},
        )
        await session.commit()
    return latest_id


async def _set_topic_checkpoint(chat_id, thread_id, message_id):
    async with SessionLocal() as session:
        await session.execute(
            text("""
                UPDATE topic_auto_delete_recovery_topics
                SET last_scanned_message_id=MAX(last_scanned_message_id, :m),
                    updated_at=CURRENT_TIMESTAMP
                WHERE chat_id=:c AND thread_id=:t
            """),
            {
                "c": int(chat_id),
                "t": int(thread_id),
                "m": int(message_id),
            },
        )
        await session.commit()


async def request_full_rescan(chat_id: int) -> int:
    """Rewind active protected topics to the start of topic history.

    The background recovery worker re-reads all available topic history in
    bounded batches. Existing queue rows are kept; the table primary key
    prevents duplicate message entries.
    """
    async with SessionLocal() as session:
        # Topics without a recovery row are explicitly included in a manual
        # full-history scan, starting at Telegram message ID zero.
        await session.execute(
            text("""
                INSERT OR IGNORE INTO topic_auto_delete_recovery_topics
                    (chat_id, thread_id, enabled_after_message_id, last_scanned_message_id)
                SELECT chat_id, thread_id, 0, 0
                FROM topic_auto_delete_settings
                WHERE chat_id=:c AND thread_id<>0 AND enabled=1
            """),
            {"c": int(chat_id)},
        )
        result = await session.execute(
            text("""
                UPDATE topic_auto_delete_recovery_topics
                SET enabled_after_message_id=0,
                    last_scanned_message_id=0,
                    updated_at=CURRENT_TIMESTAMP
                WHERE chat_id=:c
                  AND thread_id IN (
                    SELECT thread_id FROM topic_auto_delete_settings
                    WHERE chat_id=:c AND thread_id<>0 AND enabled=1
                  )
            """),
            {"c": int(chat_id)},
        )
        await session.commit()
        count = int(result.rowcount or 0)
        logger.info(
            "Manual Auto Deletion full-history scan reset: chat=%s topics=%s",
            chat_id, count,
        )
        return count


async def _scan_topic(client, entity, chat_id, thread_id, global_enabled):
    cursor = await _get_or_initialize_topic_state(
        client, entity, chat_id, thread_id
    )

    # If global protection is OFF, advance only this topic's checkpoint so
    # messages sent while protection is off are never deleted after re-enable.
    if not global_enabled:
        latest_id = await _latest_topic_message_id(client, entity, thread_id)
        if latest_id > cursor:
            await _set_topic_checkpoint(chat_id, thread_id, latest_id)
        return 0

    messages = []
    async for message in client.iter_messages(
        entity,
        reply_to=int(thread_id),
        min_id=int(cursor),
        reverse=True,
        limit=_BATCH_SIZE,
    ):
        messages.append(message)

    queued = 0
    last_seen = cursor

    for message in messages:
        message_id = int(message.id)
        if message_id <= cursor:
            continue

        # Checkpoint and queue insertion are committed together. If a
        # connection/database error occurs, the current message is retried.
        async with SessionLocal() as session:
            if _is_recoverable_user_message(message):
                await session.execute(
                    text("""
                        INSERT OR IGNORE INTO topic_auto_delete_messages
                            (chat_id, thread_id, message_id, created_at)
                        VALUES (:c, :t, :m, :now)
                    """),
                    {
                        "c": int(chat_id),
                        "t": int(thread_id),
                        "m": message_id,
                        "now": datetime.now(timezone.utc).isoformat(),
                    },
                )
                queued += 1

            await session.execute(
                text("""
                    UPDATE topic_auto_delete_recovery_topics
                    SET last_scanned_message_id=MAX(last_scanned_message_id, :m),
                        updated_at=CURRENT_TIMESTAMP
                    WHERE chat_id=:c AND thread_id=:t
                """),
                {
                    "c": int(chat_id),
                    "t": int(thread_id),
                    "m": message_id,
                },
            )
            await session.commit()

        last_seen = message_id

    # When fewer than a full batch was returned, the topic's visible history
    # has been caught up. This also advances across deleted-message ID gaps.
    if len(messages) < _BATCH_SIZE:
        latest_id = await _latest_topic_message_id(client, entity, thread_id)
        if latest_id > last_seen:
            await _set_topic_checkpoint(chat_id, thread_id, latest_id)

    if messages:
        logger.info(
            "MTProto topic recovery: chat=%s topic=%s scanned=%s queued=%s checkpoint=%s",
            chat_id, thread_id, len(messages), queued, last_seen,
        )
    return queued


async def _worker():
    client = _get_client()
    if client is None:
        logger.error(
            "MTProto Auto Deletion recovery unavailable: TG_API_ID/TG_API_HASH missing"
        )
        return

    while True:
        try:
            if not client.is_connected():
                await client.connect()
            if not await client.is_user_authorized():
                logger.error(
                    "MTProto Auto Deletion recovery waiting: user session is not authorized"
                )
                await asyncio.sleep(30)
                continue

            chats = await _active_topics()
            for chat_id, config in chats.items():
                try:
                    entity = await client.get_entity(int(chat_id))
                    for thread_id in config["topics"]:
                        try:
                            queued = await _scan_topic(
                                client,
                                entity,
                                chat_id,
                                thread_id,
                                config["global_enabled"],
                            )
                            if queued:
                                logger.info(
                                    "MTProto recovery queued %s missed messages "
                                    "for chat=%s topic=%s",
                                    queued, chat_id, thread_id,
                                )
                        except asyncio.CancelledError:
                            raise
                        except Exception:
                            logger.exception(
                                "MTProto topic recovery failed for chat=%s topic=%s; "
                                "checkpoint will retry",
                                chat_id, thread_id,
                            )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception(
                        "MTProto Auto Deletion could not access chat %s; will retry",
                        chat_id,
                    )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("MTProto Auto Deletion recovery worker error; reconnecting")

        await asyncio.sleep(_POLL_SECONDS)


async def start_topic_auto_delete_recovery_worker(application=None):
    global _TASK
    if _TASK and not _TASK.done():
        return
    _TASK = asyncio.create_task(
        _worker(),
        name="topic-auto-delete-mtproto-recovery",
    )
    logger.info("MTProto topic-only Auto Deletion recovery worker started")


async def stop_topic_auto_delete_recovery_worker():
    global _TASK
    if _TASK and not _TASK.done():
        _TASK.cancel()
        try:
            await _TASK
        except asyncio.CancelledError:
            pass
    _TASK = None
    logger.info("MTProto topic-only Auto Deletion recovery worker stopped")

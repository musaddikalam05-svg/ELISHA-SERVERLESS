import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient, events, utils

from scan_group_pdfs import (
    DB_PATH,
    CHAT_ID,
    get_filename,
    get_thread_id,
    init_db,
)

ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger(__name__)

load_dotenv(ROOT / ".env.rebranding", override=False)

SCAN_SESSION_NAME = os.getenv("TG_SCAN_SESSION_NAME", "scanbooks")
SESSION_PATH = Path(SCAN_SESSION_NAME)

if not SESSION_PATH.is_absolute():
    SESSION_PATH = ROOT / SESSION_PATH

# ELISHA_PDF_MONITOR_SYNC_V3
VERIFY_INTERVAL_SECONDS = 60 * 60

_client = None
_monitor_task = None
_stop_event = None


def _message_link(message_id: int) -> str:
    return f"https://t.me/c/{str(CHAT_ID)[4:]}/{message_id}"


def _index_pdf(message) -> bool:
    filename = get_filename(message)
    if not filename:
        return False

    message_date = None
    if getattr(message, "date", None):
        message_date = message.date.astimezone(timezone.utc).isoformat()

    with sqlite3.connect(DB_PATH, timeout=30) as db:
        db.execute("PRAGMA busy_timeout=30000")
        db.execute(
            """
            INSERT INTO indexed_pdfs
                (chat_id, message_id, thread_id, filename,
                 message_date, message_link)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                thread_id=excluded.thread_id,
                filename=excluded.filename,
                message_date=excluded.message_date,
                message_link=excluded.message_link
            """,
            (
                CHAT_ID,
                message.id,
                get_thread_id(message),
                filename,
                message_date,
                _message_link(message.id),
            ),
        )
    try:
        from app.services.book_hunter_ai import invalidate_group_library_cache
        invalidate_group_library_cache()
    except Exception:
        pass
    return True


def _remove_indexed_message(message_id: int) -> int:
    with sqlite3.connect(DB_PATH, timeout=30) as db:
        db.execute("PRAGMA busy_timeout=30000")
        cursor = db.execute(
            """
            DELETE FROM indexed_pdfs
            WHERE chat_id = ? AND message_id = ?
            """,
            (CHAT_ID, message_id),
        )
        rc = cursor.rowcount
        if rc:
            try:
                from app.services.book_hunter_ai import invalidate_group_library_cache
                invalidate_group_library_cache()
            except Exception:
                pass
        return rc


async def _verify_indexed_pdfs(client):
    """
    Verify only indexed PDF message IDs.
    Remove missing messages only after two successful, target-chat-scoped
    lookups return None. API errors never count as missing confirmations.
    """
    with sqlite3.connect(DB_PATH, timeout=30) as db:
        db.execute("PRAGMA busy_timeout=30000")
        db.execute("""
            CREATE TABLE IF NOT EXISTS pdf_monitor_missing (
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                missing_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (chat_id, message_id)
            )
        """)
        rows = db.execute(
            """
            SELECT message_id
            FROM indexed_pdfs
            WHERE chat_id = ?
            ORDER BY message_id
            """,
            (CHAT_ID,),
        ).fetchall()

    checked = removed = inconclusive = 0

    for (message_id,) in rows:
        try:
            message = await client.get_messages(CHAT_ID, ids=message_id)
            checked += 1

            with sqlite3.connect(DB_PATH, timeout=30) as db:
                db.execute("PRAGMA busy_timeout=30000")

                if message is None:
                    db.execute(
                        """
                        INSERT INTO pdf_monitor_missing
                            (chat_id, message_id, missing_count)
                        VALUES (?, ?, 1)
                        ON CONFLICT(chat_id, message_id)
                        DO UPDATE SET missing_count =
                            pdf_monitor_missing.missing_count + 1
                        """,
                        (CHAT_ID, message_id),
                    )
                    count = db.execute(
                        """
                        SELECT missing_count FROM pdf_monitor_missing
                        WHERE chat_id = ? AND message_id = ?
                        """,
                        (CHAT_ID, message_id),
                    ).fetchone()[0]

                    if count >= 2:
                        cursor = db.execute(
                            """
                            DELETE FROM indexed_pdfs
                            WHERE chat_id = ? AND message_id = ?
                            """,
                            (CHAT_ID, message_id),
                        )
                        removed += cursor.rowcount
                        db.execute(
                            """
                            DELETE FROM pdf_monitor_missing
                            WHERE chat_id = ? AND message_id = ?
                            """,
                            (CHAT_ID, message_id),
                        )
                elif getattr(message, "id", None) == message_id:
                    db.execute(
                        """
                        DELETE FROM pdf_monitor_missing
                        WHERE chat_id = ? AND message_id = ?
                        """,
                        (CHAT_ID, message_id),
                    )
                    if not get_filename(message):
                        cursor = db.execute(
                            """
                            DELETE FROM indexed_pdfs
                            WHERE chat_id = ? AND message_id = ?
                            """,
                            (CHAT_ID, message_id),
                        )
                        removed += cursor.rowcount
                else:
                    inconclusive += 1

            await asyncio.sleep(0.15)

        except asyncio.CancelledError:
            raise
        except Exception:
            inconclusive += 1
            logger.warning(
                "PDF verification inconclusive for message %s",
                message_id,
                exc_info=True,
            )
            await asyncio.sleep(1)

    logger.info(
        "PDF index verification finished: checked=%s, removed=%s, inconclusive=%s",
        checked, removed, inconclusive,
    )


async def _monitor_loop():
    global _client

    retry_delay = 5
    max_retry_delay = 300

    while _stop_event is not None and not _stop_event.is_set():
        client = None

        try:
            api_id = os.getenv("TG_API_ID")
            api_hash = os.getenv("TG_API_HASH")

            if not api_id or not api_hash:
                raise RuntimeError(
                    "TG_API_ID/TG_API_HASH missing from .env.rebranding"
                )

            init_db()

            client = TelegramClient(
                str(SESSION_PATH),
                int(api_id),
                api_hash,
            )
            _client = client

            await client.connect()

            if not await client.is_user_authorized():
                raise RuntimeError(
                    "scanbooks Telethon session is not authorized"
                )

            chat = await client.get_entity(CHAT_ID)
            if utils.get_peer_id(chat) != CHAT_ID:
                raise RuntimeError("Unexpected PDF monitoring chat ID")

            @client.on(events.NewMessage(chats=chat))
            async def on_new_message(event):
                try:
                    if _index_pdf(event.message):
                        logger.info(
                            "Indexed new PDF: message_id=%s",
                            event.message.id,
                        )
                except Exception:
                    logger.exception(
                        "Failed to index PDF message %s",
                        event.message.id,
                    )

            @client.on(events.MessageDeleted)
            async def on_deleted_messages(event):
                event_chat_id = getattr(event, "chat_id", None)
                if event_chat_id != CHAT_ID:
                    return

                for message_id in getattr(event, "deleted_ids", []):
                    try:
                        removed = _remove_indexed_message(message_id)
                        if removed:
                            logger.info(
                                "Removed deleted PDF from index: message_id=%s",
                                message_id,
                            )
                    except Exception:
                        logger.exception(
                            "Failed to remove deleted message %s",
                            message_id,
                        )

            logger.info(
                "Real-time PDF monitor connected to target group: %s",
                getattr(chat, "title", "Unknown"),
            )
            retry_delay = 5

            await _verify_indexed_pdfs(client)

            while (
                _stop_event is not None
                and not _stop_event.is_set()
                and client.is_connected()
            ):
                try:
                    await asyncio.wait_for(
                        _stop_event.wait(),
                        timeout=VERIFY_INTERVAL_SECONDS,
                    )
                except asyncio.TimeoutError:
                    await _verify_indexed_pdfs(client)

            if (
                _stop_event is not None
                and not _stop_event.is_set()
            ):
                raise ConnectionError(
                    "Telethon connection ended; reconnecting"
                )

        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "PDF monitor connection/operation failed; retrying in %s seconds",
                retry_delay,
            )
        finally:
            if client is not None:
                try:
                    await client.disconnect()
                except Exception:
                    logger.exception("Error disconnecting PDF monitor client")
            _client = None

        if _stop_event is None or _stop_event.is_set():
            break

        try:
            await asyncio.wait_for(
                _stop_event.wait(),
                timeout=retry_delay,
            )
        except asyncio.TimeoutError:
            pass

        retry_delay = min(retry_delay * 2, max_retry_delay)

    logger.info("PDF real-time monitor stopped")




async def start_pdf_realtime_monitor(application):
    # ELISHA_RENDER_PDFMON_GATE_V72: skip idle scanbooks Telethon monitor on 512MB Render
    if (os.environ.get("ELISHA_RENDER_MANAGED") == "1" or os.environ.get("RENDER")) and os.environ.get("ENABLE_PDF_MONITOR_ON_RENDER", "0") != "1":
        logger.info("Render 512MB mode: skipped idle PDF realtime monitor (~25MB RAM saved).")
        return
    global _monitor_task, _stop_event

    if _monitor_task is not None and not _monitor_task.done():
        logger.info("Real-time PDF monitor is already running")
        return

    _stop_event = asyncio.Event()
    _monitor_task = application.create_task(
        _monitor_loop(),
        name="pdf_realtime_monitor",
    )
    application.bot_data["pdf_realtime_monitor_task"] = _monitor_task
    logger.info("Real-time PDF monitor task created")


async def stop_pdf_realtime_monitor(application):
    global _monitor_task, _stop_event

    if _stop_event is not None:
        _stop_event.set()

    task = _monitor_task
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("PDF monitor shutdown failed")

    _monitor_task = None
    _stop_event = None
    application.bot_data["pdf_realtime_monitor_task"] = None

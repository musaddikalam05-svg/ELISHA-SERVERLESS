import asyncio
import os
import sqlite3
from pathlib import Path
from datetime import timezone

from dotenv import load_dotenv
from telethon import TelegramClient, utils
from telethon.tl.types import MessageMediaDocument, DocumentAttributeFilename

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env.rebranding", override=False)

API_ID = os.getenv("TG_API_ID")
API_HASH = os.getenv("TG_API_HASH")
SESSION_NAME = os.getenv("TG_SCAN_SESSION_NAME", "scanbooks")
CHAT_ID = -1004424008724

SESSION_PATH = Path(SESSION_NAME)
if not SESSION_PATH.is_absolute():
    SESSION_PATH = ROOT / SESSION_PATH

DB_PATH = ROOT / "pdf_index.db"


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS indexed_pdfs (
                chat_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                thread_id INTEGER,
                filename TEXT NOT NULL,
                message_date TEXT,
                message_link TEXT NOT NULL,
                PRIMARY KEY (chat_id, message_id)
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_indexed_pdfs_filename
            ON indexed_pdfs(filename COLLATE NOCASE)
        """)
        db.commit()


def get_filename(message):
    document = getattr(message, "document", None)
    if not document:
        return None

    if document.mime_type != "application/pdf":
        return None

    for attr in document.attributes:
        if isinstance(attr, DocumentAttributeFilename):
            return attr.file_name

    return f"document_{message.id}.pdf"


def get_thread_id(message):
    reply = getattr(message, "reply_to", None)
    if not reply:
        return None

    top_id = getattr(reply, "reply_to_top_id", None)
    if top_id:
        return top_id

    # A direct reply to a topic's starter message.
    if getattr(reply, "forum_topic", False):
        return getattr(reply, "reply_to_msg_id", None)

    return None




async def main():
    if not API_ID or not API_HASH:
        raise RuntimeError(
            "TG_API_ID/TG_API_HASH missing from .env.rebranding"
        )

    init_db()
    client = TelegramClient(
        str(SESSION_PATH), int(API_ID), API_HASH
    )

    scanned = 0
    found = 0

    try:
        await client.connect()

        if not await client.is_user_authorized():
            raise RuntimeError("Telethon session is not authorized.")

        chat = await client.get_entity(CHAT_ID)
        resolved_id = utils.get_peer_id(chat)

        if resolved_id != CHAT_ID:
            raise RuntimeError(f"Unexpected chat ID: {resolved_id}")

        print("Group access: OK")
        print("Group:", getattr(chat, "title", "Unknown"))
        print("Mode: failure-safe historical scan")
        print("Index DB:", DB_PATH.name, flush=True)

        with sqlite3.connect(DB_PATH, timeout=60) as db:
            db.execute("PRAGMA busy_timeout=60000")

            # Temporary staging tables: existing index stays untouched
            # until Telegram message iteration completes successfully.
            db.execute("DROP TABLE IF EXISTS temp.scan_stage")
            db.execute("""
                CREATE TEMP TABLE scan_stage (
                    chat_id INTEGER NOT NULL,
                    message_id INTEGER PRIMARY KEY,
                    thread_id INTEGER,
                    filename TEXT NOT NULL,
                    message_date TEXT,
                    message_link TEXT NOT NULL
                )
            """)

            batch = []

            async for message in client.iter_messages(
                chat, reverse=True
            ):
                scanned += 1
                filename = get_filename(message)

                if filename:
                    found += 1
                    thread_id = get_thread_id(message)
                    date = (
                        message.date.astimezone(timezone.utc).isoformat()
                        if message.date else None
                    )
                    internal_chat_id = str(abs(CHAT_ID))[3:]
                    link = (
                        f"https://t.me/c/{internal_chat_id}/"
                        f"{message.id}"
                    )
                    batch.append((
                        CHAT_ID, message.id, thread_id,
                        filename, date, link,
                    ))

                if len(batch) >= 200:
                    db.executemany("""
                        INSERT OR REPLACE INTO scan_stage
                        (chat_id, message_id, thread_id, filename,
                         message_date, message_link)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, batch)
                    batch.clear()

                if scanned % 500 == 0:
                    print(
                        f"Scanned: {scanned} | PDFs found: {found}",
                        flush=True,
                    )

            if batch:
                db.executemany("""
                    INSERT OR REPLACE INTO scan_stage
                    (chat_id, message_id, thread_id, filename,
                     message_date, message_link)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, batch)

            # Reaching here means Telegram iteration completed normally.
            # Finish any staging-table transaction before beginning the
            # atomic reconciliation transaction.
            db.commit()
            db.execute("BEGIN IMMEDIATE")

            previous_count = db.execute(
                "SELECT COUNT(*) FROM indexed_pdfs WHERE chat_id=?",
                (CHAT_ID,),
            ).fetchone()[0]

            new_count = db.execute("""
                SELECT COUNT(*)
                FROM scan_stage AS s
                LEFT JOIN indexed_pdfs AS i
                  ON i.chat_id=s.chat_id AND i.message_id=s.message_id
                WHERE s.chat_id=? AND i.message_id IS NULL
            """, (CHAT_ID,)).fetchone()[0]

            removed_count = db.execute("""
                SELECT COUNT(*)
                FROM indexed_pdfs AS i
                WHERE i.chat_id=?
                  AND NOT EXISTS (
                    SELECT 1 FROM scan_stage AS s
                    WHERE s.chat_id=i.chat_id
                      AND s.message_id=i.message_id
                  )
            """, (CHAT_ID,)).fetchone()[0]

            db.execute("""
                DELETE FROM indexed_pdfs
                WHERE chat_id=?
                  AND NOT EXISTS (
                    SELECT 1 FROM scan_stage AS s
                    WHERE s.chat_id=indexed_pdfs.chat_id
                      AND s.message_id=indexed_pdfs.message_id
                  )
            """, (CHAT_ID,))

            db.execute("""
                INSERT INTO indexed_pdfs
                (chat_id, message_id, thread_id, filename,
                 message_date, message_link)
                SELECT chat_id, message_id, thread_id, filename,
                       message_date, message_link
                FROM scan_stage
                WHERE chat_id=?
                ON CONFLICT(chat_id, message_id) DO UPDATE SET
                    thread_id=excluded.thread_id,
                    filename=excluded.filename,
                    message_date=excluded.message_date,
                    message_link=excluded.message_link
            """, (CHAT_ID,))

            final_count = db.execute(
                "SELECT COUNT(*) FROM indexed_pdfs WHERE chat_id=?",
                (CHAT_ID,),
            ).fetchone()[0]

            db.commit()
            db.execute("DROP TABLE IF EXISTS temp.scan_stage")

        print("\nSCAN_REPORT_BEGIN")
        print("Messages scanned:", scanned)
        print("Previous indexed PDFs:", previous_count)
        print("PDF messages found:", found)
        print("New PDFs added:", new_count)
        print("Deleted/unavailable PDFs removed:", removed_count)
        print("Final indexed PDFs:", final_count)
        print("SCAN_REPORT_END", flush=True)

    except BaseException:
        # Do not reconcile or delete old entries if scanning fails.
        raise
    finally:
        if client.is_connected():
            await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import asyncio
import logging
import os
import sys
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

ROOT = Path(__file__).resolve().parents[2]
TARGET_CHAT_ID = -1004424008724
SCANNER = ROOT / "scan_group_pdfs.py"
LOG_FILE = ROOT / "scanbooks.log"
def _scan_log_path(process):
    return ROOT / f"scanbooks_{process.pid}.log"

logger = logging.getLogger(__name__)


async def _watch_scan(process, application, chat_id, thread_id):
    try:
        return_code = await process.wait()
        log_path = _scan_log_path(process)

        if return_code == 0:
            report = []
            try:
                log_text = log_path.read_text(
                    encoding="utf-8", errors="replace"
                )
                start = log_text.rfind("SCAN_REPORT_BEGIN")
                end = log_text.rfind("SCAN_REPORT_END")
                if start >= 0 and end > start:
                    report = [
                        line.strip()
                        for line in log_text[
                            start + len("SCAN_REPORT_BEGIN"):end
                        ].splitlines()
                        if line.strip()
                    ]
            except OSError:
                logger.exception("Could not read scan report")

            if report:
                labels = {
                    "Messages scanned:": "📨 Messages scanned:",
                    "Previous indexed PDFs:": "📚 Previous indexed PDFs:",
                    "PDF messages found:": "🔎 PDFs found in group:",
                    "New PDFs added:": "🆕 New PDFs added:",
                    "Deleted/unavailable PDFs removed:": "🗑️ Deleted/unavailable PDFs removed:",
                    "Final indexed PDFs:": "📖 Final indexed PDFs:",
                }
                formatted = []
                for line in report:
                    for source, label in labels.items():
                        if line.startswith(source):
                            line = label + line[len(source):]
                            break
                    formatted.append(line)
                text = (
                    "✅ PDF scan complete!\\n\\n"
                    + "\\n".join(formatted)
                    + "\\n\\n📚 Index: pdf_index.db"
                )
            else:
                text = (
                    "⚠️ Scan process completed, but detailed report "
                    f"was not found in {log_path.name}. Check that log."
                )
        else:
            text = (
                f"⚠️ PDF scan failed (exit code {return_code}).\\n"
                f"Check {log_path.name} for details."
            )

        await application.bot.send_message(
            chat_id=chat_id,
            message_thread_id=thread_id,
            text=text,
        )
    except Exception:
        logger.exception("Could not report scanbooks completion")


async def scanbooks_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not chat or not user:
        return

    if chat.id != TARGET_CHAT_ID:
        return

    # Use the configured bot owner ID.
    from app.handlers.api_keys import OWNER_ID

    if (not _elisha_is_owner(user.id)):
        return

    running = context.application.bot_data.get("scanbooks_process")
    if running is not None and running.returncode is None:
        await message.reply_text('⏳ A PDF scan is already in progress.')
        return

    if not SCANNER.is_file():
        await message.reply_text('⚠️ scan_group_pdfs.py was not found.')
        return

    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            str(SCANNER),
            cwd=str(ROOT),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=os.environ.copy(),
        )
        log_path = _scan_log_path(process)
        log_handle = open(log_path, "wb")
        async def _save_process_output():
            try:
                while True:
                    chunk = await process.stdout.read(65536)
                    if not chunk:
                        break
                    log_handle.write(chunk)
                    log_handle.flush()
            finally:
                log_handle.close()
        output_task = context.application.create_task(
            _save_process_output(),
            name=f"scanbooks_log_{process.pid}",
        )
        async def _watch_after_output():
            await output_task
            await _watch_scan(
                process, context.application, chat.id, thread_id
            )

        context.application.bot_data["scanbooks_process"] = process

        thread_id = getattr(message, "message_thread_id", None)

        await message.reply_text(
            "🔎 Historical PDF scan started!\n"
            "📚 Scanning accessible past messages in the group.\n"
            "⏳ Scan complete hone par yahin status milega."
        )

        context.application.create_task(
            _watch_after_output(),
            name="scanbooks_completion",
        )

    except Exception:
        logger.exception("Could not start scanbooks")
        await message.reply_text(
            '⚠️ Scan failed to start. Please check Termux logs.'
        )


# Daily automatic full PDF scan schedule (Asia/Kolkata).
SCANBOOKS_TIMES = (
    (6, 0),
    (7, 38),
    (9, 16),
    (10, 54),
    (12, 32),
    (14, 10),
    (15, 48),
    (17, 26),
    (19, 4),
    (20, 42),
    (22, 20),
    (0, 0),
)


async def _automatic_scanbooks_loop(application):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from app.handlers.api_keys import OWNER_ID

    tz = ZoneInfo("Asia/Kolkata")

    while True:
        now = datetime.now(tz)
        candidates = []

        for hour, minute in SCANBOOKS_TIMES:
            candidate = now.replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            if candidate <= now:
                candidate += timedelta(days=1)
            candidates.append(candidate)

        next_run = min(candidates)
        wait_seconds = max(1, (next_run - now).total_seconds())

        logger.info(
            "Next automatic PDF scan: %s",
            next_run.isoformat(),
        )
        await asyncio.sleep(wait_seconds)

        current = application.bot_data.get("scanbooks_process")
        if current is not None and current.returncode is None:
            try:
                await application.bot.send_message(
                    chat_id=OWNER_ID,
                    text=(
                        "⏭️ Automatic PDF scan skipped: "
                        "another scan is still running."
                    ),
                )
            except Exception:
                logger.exception("Could not report skipped automatic scan")
            continue

        if not SCANNER.is_file():
            logger.error("Automatic scan skipped: scanner file missing")
            continue

        try:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                str(SCANNER),
                cwd=str(ROOT),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=os.environ.copy(),
            )
            auto_log_handle = open(_scan_log_path(process), "wb")
            async def _save_auto_output():
                try:
                    while True:
                        chunk = await process.stdout.read(65536)
                        if not chunk:
                            break
                        auto_log_handle.write(chunk)
                        auto_log_handle.flush()
                finally:
                    auto_log_handle.close()
            output_task = application.create_task(
                _save_auto_output(),
                name=f"scanbooks_log_{process.pid}",
            )

            application.bot_data["scanbooks_process"] = process
            application.bot_data["scanbooks_started_at"] = (
                datetime.now(tz).isoformat()
            )

            await application.bot.send_message(
                chat_id=OWNER_ID,
                text=(
                    "🔎 ELISHA automatic PDF scan started.\n"
                    f"🕒 Scheduled time: {next_run.strftime('%d %b %Y, %I:%M %p IST')}\n"
                    '📩 A detailed report will be delivered once the scan completes.'
                ),
            )

            async def _watch_auto_after_output():
                await output_task
                await _watch_scan(process, application, OWNER_ID, None)
            application.create_task(
                _watch_auto_after_output(),
                name="automatic_scanbooks_completion",
            )

        except Exception:
            logger.exception("Could not start automatic PDF scan")
            try:
                await application.bot.send_message(
                    chat_id=OWNER_ID,
                    text='❌ Automatic PDF scan could not be started. Please check the logs.',
                )
            except Exception:
                logger.exception("Could not report automatic scan startup failure")


async def start_scanbooks_scheduler(application):
    task = application.bot_data.get("scanbooks_scheduler_task")
    if task is not None and not task.done():
        logger.info("Automatic PDF scan scheduler already running")
        return

    task = asyncio.create_task(
        _automatic_scanbooks_loop(application),
        name="scanbooks_daily_scheduler",
    )
    application.bot_data["scanbooks_scheduler_task"] = task
    logger.info("Automatic PDF scan scheduler started (12 daily times, IST)")


async def stop_scanbooks_scheduler(application):
    task = application.bot_data.get("scanbooks_scheduler_task")
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    application.bot_data["scanbooks_scheduler_task"] = None

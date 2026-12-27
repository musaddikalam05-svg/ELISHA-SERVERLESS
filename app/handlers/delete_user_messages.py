from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import sqlite3
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()
DB_PATH = Path(__file__).resolve().parents[2] / "quiz_bot.db"

# One deletion job at a time across the bot; duplicate calls for the same chat are ignored.
_DELETE_MY_MESSAGES_LOCK = None
_DELETE_MY_MESSAGES_ACTIVE_CHATS = set()


def _thread_id(message) -> int:
    return int(getattr(message, "message_thread_id", None) or 0)


async def delete_user_messages_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if message is None or chat is None or user is None:
        return

    if chat.type not in ("group", "supergroup"):
        return

    # Only bot owner or group admins can use this command.
    if (not _elisha_is_owner(user.id)):
        try:
            member = await context.bot.get_chat_member(
                chat_id=chat.id,
                user_id=user.id,
            )
        except Exception as exc:
            print(f"⚠️ /deluser admin check failed: {exc}")
            return

        if member.status not in ("administrator", "creator"):
            await context.bot.send_message(chat_id=chat.id, text=
                '⛔ Only group admins or the bot owner can use /deluser.'
            )
            return

    # Usage: /deluser USER_ID
    if not context.args or len(context.args) != 1:
        await context.bot.send_message(chat_id=chat.id, text=
            "⚠️ Usage:\n"
            "/deluser USER_ID\n\n"
            "Example:\n"
            "/deluser 8949872235"
        )
        return

    try:
        target_user_id = int(context.args[0])
    except ValueError:
        await context.bot.send_message(chat_id=chat.id, text='⚠️ User ID must be numeric.')
        return

    current_thread = _thread_id(message)

    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA busy_timeout = 15000")

    try:
        rows = conn.execute(
            """
            SELECT message_id, sender_id, sender_is_bot
            FROM clear_message_index
            WHERE chat_id = ?
              AND thread_id = ?
              AND sender_id = ?
              AND sender_is_bot = 0
            ORDER BY message_id ASC
            """,
            (
                chat.id,
                current_thread,
                target_user_id,
            ),
        ).fetchall()
    finally:
        conn.close()

    # Never delete the /deluser command itself.
    ids = [
        int(row[0])
        for row in rows
        if int(row[0]) != message.message_id
    ]

    if not ids:
        await context.bot.send_message(chat_id=chat.id, text=
            f"ℹ️ User `{target_user_id}` ke current topic mein "
            "no indexed messages were found.",
            parse_mode="Markdown",
        )
        return

    deleted = 0
    failed = 0

    for batch_start in range(0, len(ids), 100):
        batch = ids[batch_start:batch_start + 100]

        try:
            await context.bot.delete_messages(
                chat_id=chat.id,
                message_ids=batch,
            )
            deleted += len(batch)

        except Exception as batch_exc:
            print(
                f"⚠️ /deluser batch failed "
                f"chat={chat.id} thread={current_thread} "
                f"user={target_user_id}: {batch_exc}"
            )

            for msg_id in batch:
                try:
                    await context.bot.delete_message(
                        chat_id=chat.id,
                        message_id=msg_id,
                    )
                    deleted += 1

                except Exception as exc:
                    error_text = str(exc).lower()

                    if (
                        "message to delete not found" in error_text
                        or "message_id_invalid" in error_text
                        or "message not found" in error_text
                    ):
                        continue

                    failed += 1
                    print(
                        f"⚠️ /deluser failed "
                        f"chat={chat.id} thread={current_thread} "
                        f"user={target_user_id} message={msg_id}: {exc}"
                    )

    if deleted:
        result = await context.bot.send_message(chat_id=chat.id, text=
            "🗑️ <b>User messages deleted</b>\n\n"
            f"👤 User ID: <code>{target_user_id}</code>\n"
            f"📍 Current topic only\n"
            f"🗑️ Deleted: <b>{deleted}</b>"
            + (
                f"\n⚠️ Failed: <b>{failed}</b>"
                if failed
                else ""
            ),
            parse_mode="HTML",
        )
    else:
        result = await context.bot.send_message(chat_id=chat.id, text=
            f"ℹ️ User <code>{target_user_id}</code> ka koi message "
            "could not be deleted.",
            parse_mode="HTML",
        )

    # Remove the confirmation message after 5 seconds.
    import asyncio

    async def _remove_result():
        await asyncio.sleep(5)
        try:
            await context.bot.delete_message(
                chat_id=chat.id,
                message_id=result.message_id,
            )
        except Exception:
            pass

    context.application.create_task(_remove_result())



async def delete_my_messages_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """
    Delete the invoking user's own messages from the entire group/forum.

    First successful run scans the preceding 30 days. Later runs scan only
    messages newer than the last completed scan checkpoint. The checkpoint
    and failed-delete retry queue persist across bot restarts.
    """
    import asyncio
    import html
    import json
    import os
    from datetime import datetime, timezone, timedelta
    from pathlib import Path
    from telethon.errors import FloodWaitError
    from app.services.telethon_resolver import _get_client

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if (
        message is None
        or chat is None
        or user is None
        or chat.type not in ("group", "supergroup")
    ):
        return

    # Any group member may run this command. The target is always the
    # invoking Telegram user; the authenticated Telethon operator account
    # performs the scan/deletion and must have Telegram delete permissions.
    async def temporary_report(text):
        try:
            result = await context.bot.send_message(
                chat_id=chat.id,
                text=text,
                parse_mode="HTML",
            )
            async def remove_report():
                await asyncio.sleep(15)
                try:
                    await context.bot.delete_message(
                        chat_id=chat.id,
                        message_id=result.message_id,
                    )
                except Exception:
                    pass
            context.application.create_task(remove_report())
        except Exception as exc:
            print(
                "/del_my_own_msg report failed:",
                type(exc).__name__,
                repr(exc),
                flush=True,
            )

    status_message = None

    async def start_live_status(text):
        nonlocal status_message
        try:
            kwargs = {
                "chat_id": chat.id,
                "text": text,
                "disable_notification": True,
            }
            thread_id = getattr(message, "message_thread_id", None)
            if thread_id is not None:
                kwargs["message_thread_id"] = thread_id
            status_message = await context.bot.send_message(**kwargs)
        except Exception as exc:
            print(
                "/del_my_own_msg status send failed:",
                type(exc).__name__,
                repr(exc),
                flush=True,
            )

    async def update_live_status(text):
        if status_message is None:
            return
        try:
            await context.bot.edit_message_text(
                chat_id=chat.id,
                message_id=status_message.message_id,
                text=text,
            )
        except Exception:
            pass

    async def finish_live_status(text):
        if status_message is None:
            await start_live_status(text)
        else:
            await update_live_status(text)
        if status_message is not None:
            await asyncio.sleep(5)
            try:
                await context.bot.delete_message(
                    chat_id=chat.id,
                    message_id=status_message.message_id,
                )
            except Exception:
                pass

    global _DELETE_MY_MESSAGES_LOCK
    if _DELETE_MY_MESSAGES_LOCK is None:
        _DELETE_MY_MESSAGES_LOCK = asyncio.Lock()

    active_key = (int(chat.id), int(user.id))
    if active_key in _DELETE_MY_MESSAGES_ACTIVE_CHATS:
        await temporary_report(
            "⏳ <b>Delete operation already running in this chat.</b>\n"
            'Duplicate request ignored.'
        )
        return
    if _DELETE_MY_MESSAGES_LOCK.locked():
        await temporary_report(
            "⏳ <b>Another delete operation is running.</b>\n"
            'Please wait; duplicate job was not started.'
        )
        return

    _DELETE_MY_MESSAGES_ACTIVE_CHATS.add(active_key)
    await _DELETE_MY_MESSAGES_LOCK.acquire()

    try:
        # Persistent state is stored separately from the bot's main database.
        project_root = Path(__file__).resolve().parents[2]
        state_path = project_root / "app" / "data" / "del_my_own_msg_state.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)

        def load_state():
            try:
                with state_path.open("r", encoding="utf-8") as handle:
                    data = json.load(handle)
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                return {}
            except Exception as exc:
                raise RuntimeError(
                    f"Persistent scan state could not be read: {type(exc).__name__}"
                ) from exc

        def save_state(data):
            temp_path = state_path.with_suffix(".json.tmp")
            with temp_path.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, state_path)

        try:
            all_state = load_state()
        except Exception as exc:
            await temporary_report(
                "⚠️ <b>Scan state unavailable.</b>\n"
                f"{html.escape(str(exc))}\nNo deletion was attempted."
            )
            return

        # Each caller gets an independent first-30-day scan and checkpoint
        # within each group. No member can inherit another member's progress.
        chat_key = f"{int(chat.id)}:{int(user.id)}"
        chat_state = all_state.get(chat_key, {})
        if not isinstance(chat_state, dict):
            chat_state = {}

        last_message_id = int(chat_state.get("last_message_id", 0) or 0)
        initial_done = bool(chat_state.get("initial_scan_complete", False))
        pending_ids = {
            int(value)
            for value in chat_state.get("pending_ids", [])
            if str(value).isdigit()
        }

        await start_live_status(
            "🔎 First run: scanning the last 30 days…"
            if not initial_done
            else "🔎 Scanning only messages since the previous completed scan…"
        )

        client = _get_client()
        if client is None:
            await temporary_report(
                "⚠️ <b>Telethon configuration unavailable.</b>\n"
                'Please verify TG_API_ID/TG_API_HASH configuration. No deletion performed.'
            )
            return

        try:
            if not client.is_connected():
                await client.connect()

            # connect()/disconnect() does not log the account out. This handler
            # deliberately never calls log_out() or disconnect().
            if not await client.is_user_authorized():
                await temporary_report(
                    "⚠️ <b>Telethon session is not authorized.</b>\n"
                    'Session file preserved; no automatic logout/login was performed. '
                    'Manual session authorization check.'
                )
                return

            me = await client.get_me()
            if me is None or (not _elisha_is_owner(getattr(me, "id", None))):
                await temporary_report(
                    "🛡️ <b>Telegram account identity mismatch.</b>\n"
                    'Deletion cancelled for safety.'
                )
                return
            peer = await client.get_input_entity(chat.id)
        except Exception as exc:
            print(
                "/del_my_own_msg Telethon setup failed:",
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )
            await temporary_report(
                "⚠️ <b>Telethon connection/chat verification failed.</b>\n"
                f"{html.escape(type(exc).__name__)}. No messages deleted."
            )
            return

        command_message_id = int(message.message_id)
        scan_max_id = command_message_id + 1
        first_run_cutoff = datetime.now(timezone.utc) - timedelta(days=30)

        scanned = 0
        sender_id_matches = 0
        new_eligible_ids = []
        reached_initial_cutoff = False
        scan_error = None

        try:
            iter_kwargs = {
                "limit": None,
                "max_id": scan_max_id,
                "wait_time": 0.1,
            }
            if initial_done and last_message_id > 0:
                # Telethon min_id is exclusive: only messages newer than
                # the last successful high-water message ID are returned.
                iter_kwargs["min_id"] = last_message_id

            async for item in client.iter_messages(peer, **iter_kwargs):
                scanned += 1
                if scanned % 300 == 0:
                    await update_live_status(
                        f"🔎 Scanning… {scanned:,} checked | "
                        f"{len(new_eligible_ids) + len(pending_ids):,} own messages queued"
                    )

                item_date = getattr(item, "date", None)
                if item_date is None:
                    continue
                if item_date.tzinfo is None:
                    item_date = item_date.replace(tzinfo=timezone.utc)
                else:
                    item_date = item_date.astimezone(timezone.utc)

                if not initial_done and item_date < first_run_cutoff:
                    reached_initial_cutoff = True
                    break

                msg_id = getattr(item, "id", None)
                if msg_id is None:
                    continue
                msg_id = int(msg_id)

                # Exclude this command and any message at/beyond the captured
                # upper boundary. Sender matching prevents deleting others.
                if msg_id == command_message_id:
                    continue
                if getattr(item, "sender_id", None) == user.id:
                    sender_id_matches += 1
                    new_eligible_ids.append(msg_id)

        except Exception as exc:
            scan_error = exc
            print(
                "/del_my_own_msg history scan failed:",
                f"chat={chat.id}, scanned={scanned}, "
                f"error={type(exc).__name__}: {exc}",
                flush=True,
            )

        if scan_error is not None:
            await temporary_report(
                "⚠️ <b>History scan incomplete — deletion cancelled.</b>\n"
                f"Messages scanned: <b>{scanned}</b>\n"
                "Checkpoint was not advanced, so the next attempt can rescan this range."
            )
            return

        ids_to_delete = sorted(pending_ids | set(new_eligible_ids))
        deleted = 0
        failed_ids = set()
        missing_or_unavailable = 0
        batch_count = 0
        batch_size = 100

        await update_live_status(
            f"🧹 Scan complete: {scanned:,} checked | "
            f"{len(ids_to_delete):,} own messages queued | deleting…"
        )

        async def _fetch_existing_ids(ids):
            """Return IDs still visible in history after a delete attempt."""
            result = await client.get_messages(peer, ids=list(ids))
            if result is None:
                return set()
            if not isinstance(result, (list, tuple)):
                result = [result]
            existing = set()
            for item in result:
                if item is None or item.__class__.__name__ == "MessageEmpty":
                    continue
                item_id = getattr(item, "id", None)
                if item_id is not None:
                    existing.add(int(item_id))
            return existing

        async def _delete_batch(batch):
            """Delete a batch, then verify; return (deleted_count, failed_ids, missing_count)."""
            batch = [int(value) for value in batch]
            last_error = None

            try:
                await client.delete_messages(peer, batch, revoke=True)
            except FloodWaitError as exc:
                wait_seconds = max(1, int(getattr(exc, "seconds", 1)))
                print(
                    "/del_my_own_msg FloodWait:",
                    f"seconds={wait_seconds}, batch_size={len(batch)}",
                    flush=True,
                )
                await asyncio.sleep(wait_seconds + 1)
                try:
                    await client.delete_messages(peer, batch, revoke=True)
                except Exception as retry_exc:
                    last_error = retry_exc
            except Exception as exc:
                last_error = exc

            # Verify whether Telegram actually removed each message.
            try:
                remaining = await _fetch_existing_ids(batch)
            except Exception as verify_exc:
                remaining = set(batch)
                if last_error is None:
                    last_error = verify_exc

            gone = set(batch) - remaining
            missing_count = 0
            failed = set()

            # Retry only messages that remain visible. This avoids falsely
            # counting a successful RPC call as proof of deletion.
            for msg_id in sorted(remaining):
                try:
                    await client.delete_messages(peer, [msg_id], revoke=True)
                except FloodWaitError as exc:
                    wait_seconds = max(1, int(getattr(exc, "seconds", 1)))
                    await asyncio.sleep(wait_seconds + 1)
                    try:
                        await client.delete_messages(peer, [msg_id], revoke=True)
                    except Exception as retry_exc:
                        print(
                            "/del_my_own_msg single retry failed:",
                            f"id={msg_id}, {type(retry_exc).__name__}: {retry_exc}",
                            flush=True,
                        )
                except Exception as exc:
                    print(
                        "/del_my_own_msg single delete failed:",
                        f"id={msg_id}, {type(exc).__name__}: {exc}",
                        flush=True,
                    )

            # Final verification for every ID not already confirmed gone.
            if remaining:
                try:
                    still_present = await _fetch_existing_ids(sorted(remaining))
                    newly_gone = remaining - still_present
                    gone.update(newly_gone)
                    failed.update(still_present)
                except Exception as verify_exc:
                    failed.update(remaining)
                    print(
                        "/del_my_own_msg final verification failed:",
                        f"{type(verify_exc).__name__}: {verify_exc}",
                        flush=True,
                    )

            return len(gone), failed, missing_count

        for offset in range(0, len(ids_to_delete), batch_size):
            batch = ids_to_delete[offset:offset + batch_size]
            batch_count += 1
            batch_deleted, batch_failed, batch_missing = await _delete_batch(batch)
            deleted += batch_deleted
            failed_ids.update(batch_failed)
            missing_or_unavailable += batch_missing

            await update_live_status(
                f"🗑️ Verified deleted: {deleted:,}/{len(ids_to_delete):,} | "
                f"Pending: {len(failed_ids):,}"
            )

        # Commit the high-water checkpoint only after a complete history scan.
        # Failed IDs remain queued and are retried on the next command.
        new_state = {
            "last_message_id": max(last_message_id, command_message_id),
            "initial_scan_complete": True,
            "last_successful_scan_at": datetime.now(timezone.utc).isoformat(),
            "pending_ids": sorted(failed_ids),
        }
        all_state[chat_key] = new_state
        try:
            save_state(all_state)
        except Exception as exc:
            # Deletion may have happened, but do not claim a durable checkpoint.
            await temporary_report(
                "⚠️ <b>Messages processed, but checkpoint could not be saved.</b>\n"
                f"{html.escape(type(exc).__name__)}. Next scan may overlap; no history is skipped."
            )
            return

        if not initial_done:
            range_label = "Initial 30-day history"
        else:
            range_label = "Since previous successful scan"

        scan_state = (
            "30-day boundary reached"
            if (not initial_done and reached_initial_cutoff)
            else "Available history exhausted"
        )
        print(
            "/del_my_own_msg scan finished:",
            f"chat={chat.id}, scanned={scanned}, "
            f"own_matches={sender_id_matches}, deleted={deleted}, "
            f"pending={len(failed_ids)}, checkpoint={command_message_id}",
            flush=True,
        )

        final_line = (
            f"✅ Done | Scanned: {scanned:,} | "
            f"Own messages: {sender_id_matches:,} | "
            f"Deleted: {deleted:,} | Pending retry: {len(failed_ids)}"
        )
        await finish_live_status(final_line)

        report = (
            "🧹 <b>DELETE MY OWN MESSAGES — COMPLETE</b>\n\n"
            f"👤 Requested by: {html.escape(user.full_name)}\n"
            f"📍 Scope: <b>Entire group — General + all forum topics</b>\n"
            f"🕒 Scan range: <b>{html.escape(range_label)}</b>\n"
            f"🔎 Messages scanned: <b>{scanned:,}</b>\n"
            f"👤 Own messages found: <b>{sender_id_matches:,}</b>\n"
            f"🗑️ Delete requests accepted: <b>{deleted:,}</b>\n"
            f"ℹ️ Missing/unavailable: <b>{missing_or_unavailable:,}</b>\n"
            f"⏳ Pending retry: <b>{len(failed_ids):,}</b>\n"
            f"📦 Delete batches: <b>{batch_count:,}</b>\n"
            f"📚 Scan status: <b>{html.escape(scan_state)}</b>\n\n"
            "<i>Next command scans only messages newer than this completed "
            "scan checkpoint. Failed deletions remain queued for retry.</i>"
        )
        await temporary_report(report)

    finally:
        _DELETE_MY_MESSAGES_ACTIVE_CHATS.discard(active_key)
        if _DELETE_MY_MESSAGES_LOCK.locked():
            _DELETE_MY_MESSAGES_LOCK.release()


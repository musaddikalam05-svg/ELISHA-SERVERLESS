"""
handlers/rebrand.py — PDF & Photo rebranding pipeline (w/ AI captions,
albums, deep links, and brand config). Includes bulk-forward detection,
strict sequential queueing, live terminal progress, natural sorting, a
DM sender allowlist, and fast parallel MTProto transfers for files over
the Bot API's 20MB/50MB limits.

Ported from Annie's handlers/rebrand.py, scoped down to core rebranding
only: the group auto-rebrand path, the DM ask-first flow, bulk-forward
batching/dedup, and the sender allowlist. NOT included (deliberately,
per this bot's own scope): in-PDF watermark stripping, the /promo photo
broadcaster, and the /broadcast custom-message dispatcher — those are
separate features bolted onto the same file in Annie, not part of "core
rebranding." The rebrand-specific sender allowlist here
(/allowrebrand) is a simple owner-managed numeric add/remove, not
Annie's tap-a-name-from-a-list picker — that picker depends on Annie's
whole-bot group-approval/member-tracking system, which this standalone
bot doesn't have.
"""

import logging
import os
import re
import shutil
import tempfile
import time
import uuid
import collections
import html
import asyncio
import httpx
import base64
import math

from telegram import Update, InputFile, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, ApplicationHandlerStop
from telegram.error import BadRequest

from telethon import utils
from telethon.helpers import generate_random_long
from telethon.errors import FileMigrateError
from telethon.tl.functions.upload import GetFileRequest, SaveBigFilePartRequest, SaveFilePartRequest
from telethon.tl.types import DocumentAttributeFilename, InputFile as TlInputFile, InputFileBig, InputDocumentFileLocation

from app.rebrand import config
from app.services.gemini_ai import ask_gemini_contents
from app.rebrand import db
from app.rebrand.handlers import mtproto_client

logger = logging.getLogger(__name__)

def _ask_rebrand_groq(
    prompt: str,
    image_paths: list[str] | None = None,
    max_completion_tokens: int = 250,
    model: str | None = None,
) -> str:
    """Use Rebrand's configured Groq keys + rotation for Rebrand AI calls only."""
    from groq import Groq
    from app.rebrand.handlers import groq_keys

    keys = groq_keys.get_combined_keys()
    if not keys:
        raise RuntimeError("No Groq API keys configured for Rebrand")

    rot = getattr(_ask_rebrand_groq, "_rot", None)
    if rot is None:
        rot = groq_keys.RotationState()
        _ask_rebrand_groq._rot = rot

    base_model = (
        model
        or os.getenv("REBRAND_GROQ_MODEL")
        or getattr(config, "GROQ_MODEL", "")
        or os.getenv("GROQ_MODEL", "")
        or "llama-3.3-70b-versatile"
    ).strip()
    vision_model = (
        os.getenv("REBRAND_GROQ_VISION_MODEL")
        or "meta-llama/llama-4-scout-17b-16e-instruct"
    ).strip()

    encoded_images = []
    for img_path in (image_paths or [])[:3]:
        try:
            with open(img_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            if b64:
                encoded_images.append(f"data:image/jpeg;base64,{b64}")
        except Exception:
            logger.warning("_ask_rebrand_groq: could not read image %s", img_path)

    attempts = []
    if encoded_images:
        attempts.append((vision_model, True))
        attempts.append((base_model, False))
    else:
        attempts.append((base_model, False))

    last_err = None
    for m_name, include_imgs in attempts:
        if include_imgs:
            content = [{"type": "text", "text": prompt}]
            for url in encoded_images:
                content.append({"type": "image_url", "image_url": {"url": url}})
        else:
            content = prompt

        ordered_keys = rot.order_keys(keys)
        for api_key in ordered_keys:
            try:
                client = Groq(api_key=api_key, timeout=30.0)
                # REBRAND_GROQ_TELEMETRY_V6
                _hdrs = None
                if hasattr(client.chat.completions, "with_raw_response"):
                    _raw = client.chat.completions.with_raw_response.create(
                        model=m_name,
                        messages=[{"role": "user", "content": content}],
                        max_tokens=max_completion_tokens,
                        temperature=0.3,
                    )
                    _hdrs = dict(getattr(_raw, "headers", None) or {})
                    resp = _raw.parse()
                else:
                    resp = client.chat.completions.create(
                        model=m_name,
                        messages=[{"role": "user", "content": content}],
                        max_tokens=max_completion_tokens,
                        temperature=0.3,
                    )
                try:
                    from app.services.ai_key_status_service import record_key_telemetry as _rkt
                    _u = getattr(resp, "usage", None)
                    _tok = int(getattr(_u, "total_tokens", 0) or 0)
                    _rkt("groq", 1, api_key, model=m_name, ok=True, status_code=200, headers=_hdrs, tokens_used=_tok, source="call")
                except Exception:
                    pass
                rot.record_success(api_key)
                msg_content = resp.choices[0].message.content if resp.choices else ""
                if isinstance(msg_content, list):
                    txt = "".join(
                        item.get("text", "") if isinstance(item, dict) else str(item)
                        for item in msg_content
                    )
                else:
                    txt = str(msg_content or "")
                if txt.strip():
                    return txt.strip()
            except Exception as e:
                last_err = e
                rot.record_failure(api_key, rate_limited=("429" in str(e) or "rate" in str(e).lower()))
                continue

    raise RuntimeError(f"Groq Rebrand call failed: {last_err}")


# Global lock to force files to be sent strictly in the exact order requested!
_send_lock = asyncio.Lock()

# ----------------------------------------------------------------------
# STRICT ARRIVAL-ORDER TICKETING
# ----------------------------------------------------------------------
# _send_lock above only guarantees sends never overlap each other — it
# says nothing about WHICH send goes first. Every group-facing handler
# (photo / pdf / album) does real async work — download, then an AI
# caption call — before it ever reaches _send_lock, and that work can
# take wildly different amounts of time per file (a 2MB PDF vs. a 200MB
# one, a slow vs. fast Gemini/Groq response). Whichever file's prep
# happens to finish first grabs the lock first, so a file sent SECOND
# can post BEFORE a file sent FIRST if it just happens to be smaller or
# its AI call comes back quicker. That's the out-of-order-posting bug.
#
# Fix: hand out a strictly increasing ticket number the INSTANT a file
# is seen (before any download/AI work starts), then make every handler
# wait its turn — not just for the lock, but for every ticket smaller
# than its own to have already been sent — before it's allowed to
# upload. This turns "first come, first served" into an actual
# guarantee instead of a race that usually happens to work out.
_next_ticket = 0
_next_ticket_to_send = 0
_ticket_lock = asyncio.Lock()
_ticket_ready = asyncio.Condition()


async def _take_ticket() -> int:
    """Call this the moment a file/album is first seen, before any
    download or AI work — NOT right before sending. Returns this file's
    place in line."""
    global _next_ticket
    async with _ticket_lock:
        ticket = _next_ticket
        _next_ticket += 1
        return ticket


async def _wait_for_turn(ticket: int):
    """Blocks until every ticket before this one has called
    _release_turn(). Use as: `async with _send_lock` still guards the
    actual send from overlapping; this just decides WHO gets to queue
    for that lock next, in order."""
    async with _ticket_ready:
        await _ticket_ready.wait_for(lambda: _next_ticket_to_send == ticket)


async def _release_turn():
    """Call this in a `finally`, exactly once, after a ticket's send
    attempt is fully done (success OR failure) — otherwise every ticket
    behind it waits forever."""
    global _next_ticket_to_send
    async with _ticket_ready:
        _next_ticket_to_send += 1
        _ticket_ready.notify_all()

# Tracks active downloads per user to perfectly batch concurrent forwarded files!
_active_downloads = collections.defaultdict(int)

# Memory to track the last 500 processed files/photos to prevent duplicates
_recently_processed_files = collections.deque(maxlen=500)

# Media Group Buffers for Auto-Grouping Albums
_media_groups = collections.defaultdict(list)
_media_group_tasks = {}


# ----------------------------------------------------------------------
# TRANSFER CONTROLS AND DM STATUS
# ----------------------------------------------------------------------
class TransferCancelled(Exception):
    """A user requested cancellation at a safe transfer checkpoint."""


_active_transfer_jobs = {}


def _transfer_keyboard(job_id, paused=False):
    if paused:
        row = [
            InlineKeyboardButton("▶️ Resume", callback_data=f"rbjob:resume:{job_id}"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"rbjob:cancel:{job_id}"),
        ]
    else:
        row = [
            InlineKeyboardButton("⏸️ Pause", callback_data=f"rbjob:pause:{job_id}"),
            InlineKeyboardButton("❌ Cancel", callback_data=f"rbjob:cancel:{job_id}"),
        ]
    return InlineKeyboardMarkup([row])


async def _transfer_checkpoint(control):
    if not control:
        return
    if control.get("cancelled"):
        raise TransferCancelled("Transfer cancelled by user.")
    await control["resume_event"].wait()
    if control.get("cancelled"):
        raise TransferCancelled("Transfer cancelled by user.")


async def _transfer_status(context, job, text, force=False):
    if not job or not job.get("status_message_id"):
        return
    now = time.monotonic()
    async with job["status_lock"]:
        if not force and now - job.get("last_status_edit", 0) < 1.2:
            job["pending_status"] = text
            return
        job["last_status_edit"] = now
        try:
            await context.bot.edit_message_text(
                chat_id=job["chat_id"],
                message_id=job["status_message_id"],
                text=text,
                reply_markup=_transfer_keyboard(
                    job["id"], job.get("paused", False)
                ),
            )
        except BadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                logger.debug("Transfer status edit failed: %s", exc)
        except Exception:
            logger.debug("Transfer status update failed.", exc_info=True)


def _transfer_progress_callback(context, job, phase):
    def callback(current, total):
        if not job:
            return

        total = max(int(total or 0), 1)
        current = max(0, min(int(current or 0), total))
        now = time.monotonic()

        # Estimate speed from actual transfer progress.
        previous = job.get("eta_sample")
        if not previous or previous.get("phase") != phase:
            job["eta_sample"] = {
                "phase": phase, "bytes": current, "time": now
            }
            speed = 0.0
        else:
            elapsed = now - previous["time"]
            delta = current - previous["bytes"]
            speed = delta / elapsed if elapsed > 0 and delta >= 0 else 0.0

            if elapsed >= 1.0 or current >= total:
                job["eta_sample"] = {
                    "phase": phase, "bytes": current, "time": now
                }

        job["progress"] = (phase, current, total)

        if current >= total:
            speed_text = "Complete"
            eta_text = "0 sec"
        elif speed > 0:
            speed_text = f"{speed / (1024 * 1024):.2f} MB/s"
            eta = max(0, int((total - current) / speed))
            eta_text = f"~{eta} sec"
        else:
            speed_text = "Calculating..."
            eta_text = "Calculating..."

        now = time.monotonic()
        if current < total and now - job.get("last_progress_schedule", 0) < 1.2:
            return

        job["last_progress_schedule"] = now

        async def update():
            try:
                await _transfer_checkpoint(job)

                if _active_transfer_jobs.get(job.get("id")) is not job:
                    return

                percent = current * 100 / total
                done_mb = current / (1024 * 1024)
                total_mb = total / (1024 * 1024)

                filled = min(16, int(percent / 6.25))
                bar = "█" * filled + "░" * (16 - filled)
                label = "📥 DOWNLOADING" if phase == "download" else "📤 UPLOADING"

                filename = job.get("filename") or "Current file"
                text = (
                    f"╭━━━ ELISHA REBRAND ━━━╮\n"
                    f"┃ {label}\n"
                    f"┃ {filename}\n"
                    f"┃ {bar} {percent:.1f}%\n"
                    f"┃ 📦 {done_mb:.1f} / {total_mb:.1f} MB\n"
                    f"┃ ⚡ Speed: {speed_text}\n"
                    f"┃ ⏳ ETA: {eta_text}\n"
                    f"╰━━━━━━━━━━━━━━━━━━━━━╯"
                )

                await _transfer_status(context, job, text)
            except (TransferCancelled, asyncio.CancelledError):
                return
            except Exception:
                logger.debug("Transfer progress update failed.", exc_info=True)

        try:
            asyncio.get_running_loop().create_task(update())
        except RuntimeError:
            pass

    return callback


# ----------------------------------------------------------------------
# FAST MTPROTO CHUNK ENGINE (PARALLEL TRANSFERS)
# ----------------------------------------------------------------------
async def _resolve_download_sender(client, dc_id):
    """Large files are often stored on a media DC (e.g. DC2) that's
    different from the client's main/auth DC. A plain GetFileRequest sent
    over the main connection fails with FileMigrateError(dc_id) in that
    case — this is exactly the "file is currently stored in DC N" error.

    Mirrors what Telethon's own download_file/_DirectDownloadIter does
    internally (telethon/client/downloads.py): if the document's home DC
    differs from our session's DC, borrow a pooled connection authorized
    for that DC via client._borrow_exported_sender. Otherwise just reuse
    the client's normal sender — no need to export anything.

    Returns (sender, is_exported) — is_exported tells the caller whether
    this sender needs to be returned to the pool afterwards.
    """
    if dc_id and client.session.dc_id != dc_id:
        sender = await client._borrow_exported_sender(dc_id)
        return sender, True
    return client._sender, False


async def fast_download(client, media, out_path, progress_callback=None, control=None):
    """Downloads a file using parallel MTProto chunk requests.

    Handles cross-DC files: large media (e.g. big PDFs) is frequently
    stored on a different Telegram data center than the one our MTProto
    session is authorized against. We resolve the correct DC/sender once
    up front via _resolve_download_sender, then reuse that single sender
    for every parallel chunk — rather than letting each chunk request
    fail individually against the wrong DC.
    """
    # 1. Unpack the actual document from the media wrapper
    document = getattr(media, 'document', media)
    size = getattr(document, 'size', 0)
    
    # 2. Safely and explicitly construct the exact TLObject required
    if hasattr(document, 'id') and hasattr(document, 'access_hash'):
        location = InputDocumentFileLocation(
            id=document.id,
            access_hash=document.access_hash,
            file_reference=getattr(document, 'file_reference', b''),
            thumb_size=""
        )
    else:
        location = utils.get_input_location(document)

    if not location:
        raise ValueError("Could not extract a valid MTProto file location.")

    # Resolve once, up front, which connection can actually serve this file.
    # dc_id lives on the document itself when present (Telethon populates it
    # for documents/photos); fall back to None and let the first request's
    # FileMigrateError (handled below) tell us if we guessed wrong.
    dc_id = getattr(document, 'dc_id', None)
    sender, is_exported = await _resolve_download_sender(client, dc_id)

    with open(out_path, "wb") as f:
        if size > 0:
            f.seek(size - 1)
            f.write(b"\0")

    chunk_size = 512 * 1024  # 512 KB chunks
    total_parts = math.ceil(size / chunk_size) if size else 1
    downloaded = 0
    sender_lock = asyncio.Lock()
    progress_lock = asyncio.Lock()

    async def _download_part(part_index):
        nonlocal downloaded, sender, is_exported
        offset = part_index * chunk_size

        # Telegram API STRICTLY requires 'limit' to be a multiple of 4096 (4KB). 
        # We must request the full chunk size even on the last chunk, and Telegram will safely return the remainder.
        limit = chunk_size 

        request = GetFileRequest(location=location, offset=offset, limit=limit)
        # CHUNK TIMEOUT: without this, a chunk request against a connection
        # that's silently gone dead (e.g. the phone's network drops mid-
        # transfer, matching this project's own Termux "Network is
        # unreachable" incidents) can hang indefinitely inside
        # asyncio.gather below. Because fast_download runs on the bot's
        # SAME shared event loop as python-telegram-bot's own polling
        # loop, a chunk stuck forever here can starve completely unrelated
        # updates (a DM sticker, a group message) from ever being handed
        # to their handlers for as long as the hang lasts — the bot looks
        # alive (its own reconnect logging keeps scrolling) while
        # incoming updates silently pile up ungrabbed. 60s is generous for
        # one 512KB chunk on any real connection; a genuinely dead
        # connection fails fast and predictably instead of hanging the
        # whole process.
        result = None
        last_error = None
        for attempt in range(1, 4):
            await _transfer_checkpoint(control)
            try:
                result = await asyncio.wait_for(
                    client._call(sender, request), timeout=60
                )
                break
            except FileMigrateError as exc:
                last_error = exc
                async with sender_lock:
                    if is_exported:
                        await client._return_exported_sender(sender)
                    sender, is_exported = await _resolve_download_sender(
                        client, exc.new_dc
                    )
                if attempt == 3:
                    raise
            except (asyncio.CancelledError, TransferCancelled):
                raise
            except Exception as exc:
                last_error = exc
                if attempt == 3:
                    raise
                await asyncio.sleep(attempt)
        if result is None:
            raise last_error or RuntimeError("Download chunk failed.")
        await _transfer_checkpoint(control)

        with open(out_path, "r+b") as f:
            f.seek(offset)
            f.write(result.bytes)
            
        async with progress_lock:
            downloaded += len(result.bytes)
            current_downloaded = downloaded
        if progress_callback and size:
            progress_callback(current_downloaded, size)

    try:
        tasks = [_download_part(i) for i in range(total_parts)]
        sem = asyncio.Semaphore(4)  # 4 Parallel workers

        async def _sem_worker(task):
            async with sem:
                await task

        await asyncio.gather(*[_sem_worker(t) for t in tasks])
    finally:
        if is_exported:
            # Return the exported DC connection to Telethon's pool instead of
            # leaking it — mirrors what download_media does internally.
            await client._return_exported_sender(sender)

    return out_path

async def fast_upload(client, file_path, progress_callback=None, control=None):
    """Uploads a file in parallel chunks over MTProto."""
    file_size = os.path.getsize(file_path)
    is_big = file_size > 10 * 1024 * 1024
    chunk_size = 512 * 1024
    total_parts = math.ceil(file_size / chunk_size)
    file_id = generate_random_long()
    uploaded = 0
    progress_lock = asyncio.Lock()

    async def _upload_part(part_index):
        nonlocal uploaded
        offset = part_index * chunk_size
        with open(file_path, "rb") as f:
            f.seek(offset)
            chunk_data = f.read(chunk_size)

        request = (
            SaveBigFilePartRequest(
                file_id=file_id, file_part=part_index,
                file_total_parts=total_parts, bytes=chunk_data
            ) if is_big else
            SaveFilePartRequest(
                file_id=file_id, file_part=part_index, bytes=chunk_data
            )
        )
        last_error = None
        for attempt in range(1, 4):
            await _transfer_checkpoint(control)
            try:
                ok = await asyncio.wait_for(client(request), timeout=60)
                if ok is False:
                    raise RuntimeError(f"Telegram rejected upload part {part_index}.")
                break
            except (asyncio.CancelledError, TransferCancelled):
                raise
            except Exception as exc:
                last_error = exc
                if attempt == 3:
                    raise
                await asyncio.sleep(attempt)
        else:
            raise last_error or RuntimeError("Upload chunk failed.")

        await _transfer_checkpoint(control)
        async with progress_lock:
            uploaded += len(chunk_data)
            current_uploaded = uploaded
        if progress_callback:
            progress_callback(current_uploaded, file_size)

    tasks = [_upload_part(i) for i in range(total_parts)]
    sem = asyncio.Semaphore(4)  # 4 Parallel workers

    async def _sem_worker(task):
        async with sem:
            await task

    await asyncio.gather(*[_sem_worker(t) for t in tasks])

    if is_big:
        return InputFileBig(id=file_id, parts=total_parts, name=os.path.basename(file_path))
    return TlInputFile(id=file_id, parts=total_parts, name=os.path.basename(file_path), md5_checksum="")

# ----------------------------------------------------------------------
# DM BATCH QUEUEING & TOPIC PICKER STATE
# ----------------------------------------------------------------------
_pending_dm_picks = {}

_dm_batch_queues = collections.defaultdict(list)
_pending_dm_batches = {}

def _stash_pending_pick(kind: str, tmp_paths: list, new_filename: str, new_caption: str, mtproto_caption: str, used_mtproto: bool, chat_id: int, message_ids: list, brand_handle: str, brand_link: str) -> str:
    pick_id = uuid.uuid4().hex[:12]
    _pending_dm_picks[pick_id] = {
        "kind": kind,
        "tmp_paths": tmp_paths,
        "tmp_dir": os.path.dirname(tmp_paths[0]) if tmp_paths else "",
        "new_filename": new_filename,
        "new_caption": new_caption,
        "mtproto_caption": mtproto_caption,
        "custom_text": None,
        "used_mtproto": used_mtproto,
        "chat_id": chat_id,
        "message_ids": message_ids,
        "brand_handle": brand_handle,
        "brand_link": brand_link,
        "created_ts": time.time(),
    }
    return pick_id

def _enqueue_for_dm_batch(context: ContextTypes.DEFAULT_TYPE, user_id: int, chat_id: int, pick_id: str = None):
    """Queues incoming DM files and debounces by 3 seconds to catch bulk forwards."""
    if pick_id:
        _dm_batch_queues[user_id].append(pick_id)
    
    for job in context.job_queue.get_jobs_by_name(f"rb_batch_{user_id}"):
        job.schedule_removal()
        
    context.job_queue.run_once(
        _finalize_dm_batch, when=3.0,
        data={"user_id": user_id, "chat_id": chat_id}, name=f"rb_batch_{user_id}"
    )

async def _finalize_dm_batch(context: ContextTypes.DEFAULT_TYPE):
    """Fires 3 seconds after the LAST file arrives in DM to ask for a bulk route."""
    job = context.job
    user_id = job.data["user_id"]
    chat_id = job.data["chat_id"]
    
    # Wait until all active downloads for this user are completely finished!
    if _active_downloads.get(user_id, 0) > 0:
        context.job_queue.run_once(
            _finalize_dm_batch, when=3.0,
            data=job.data, name=f"rb_batch_{user_id}"
        )
        return

    pick_ids = _dm_batch_queues.pop(user_id, [])
    # Filter out anything that was manually cancelled or lost
    pick_ids = [pid for pid in pick_ids if pid in _pending_dm_picks]
    
    if not pick_ids: return

    # --- STRICT ARRIVAL-ORDER SORTING ---
    # Sort by each pick's lowest Telegram message_id, since that's a
    # strictly increasing id assigned in the exact order you forwarded
    # things — this is what makes "photo, pdf, photo, pdf, ..." come
    # back out in the same order, regardless of which file happened to
    # finish downloading/AI-captioning first (that race is why the old
    # by-filename natural sort could interleave/scramble a mixed batch:
    # photos have no filename at all, so they always sorted as "" and
    # clumped together instead of staying next to the pdf they came
    # with). created_ts is kept only as a last-resort tiebreaker for the
    # pathological case of two picks sharing a message_id.
    def _arrival_sort_key(pid):
        pending = _pending_dm_picks[pid]
        msg_ids = pending.get("message_ids") or []
        return (min(msg_ids) if msg_ids else float("inf"), pending.get("created_ts", 0))

    pick_ids.sort(key=_arrival_sort_key)
    
    targets = db.get_rebrand_targets()
    
    if len(pick_ids) == 1:
        pid = pick_ids[0]
        pending = _pending_dm_picks.get(pid)

        if pending["kind"] in ("pdf", "zip", "zip_pending_download", "zip_server_copied"):
            icon = "📦" if "zip" in pending["kind"] else "📄"
            msg = f"{icon} Got it — \"{pending['new_filename']}\". Which topic should this go to?\n💡 Send text now (before picking) to add it above the branding."
        elif pending["kind"] == "photo":
            msg = "🖼️ Got it — which topic should this poster go to?\n💡 Send text now (before picking) to add it above the branding."
        else:
            msg = f"🖼️ Got an album of {len(pending['tmp_paths'])} photos! Which topic should this go to?\n💡 Send text now (before picking) to add it above the branding."
            
        # ELISHA_SMART_FILENAME_ENGINE_V3
        supported = pending["kind"] in ("pdf", "pdf_pending_download", "zip", "zip_pending_download", "photo")
        _preview_name = pending.get("new_filename") or ""
        _name_line = f"📄 Cleaned Name: {_preview_name}\n\n" if _preview_name else ""
        await context.bot.send_message(
            chat_id=chat_id,
            text=(
                f"{_name_line}"
                "Choose how to transfer this file, then select the destination topic.\n"
                "• 📥 Rebrand & Rename = Clean book title + your /rebrand suffix\n"
                "• ⚡ Direct Copy = Instant copy (Telegram keeps original filename)\n"
                "💡 Send text now before picking to add it above the branding."
            ) if supported else msg,
            reply_markup=_pick_method_keyboard(pid) if supported else _pick_target_keyboard(pid, targets),
        )
    else:
        batch_id = uuid.uuid4().hex[:12]
        _pending_dm_batches[batch_id] = pick_ids
        
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📚 All in ONE Topic", callback_data=f"rbbatch:same:{batch_id}")],
            [InlineKeyboardButton("🔀 Different Topics", callback_data=f"rbbatch:diff:{batch_id}")],
            [InlineKeyboardButton("❌ Cancel All", callback_data=f"rbbatch:cancel:{batch_id}")]
        ])
        
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"📥 <b>Received & Sorted {len(pick_ids)} files/albums in bulk!</b>\n\nShould they all go to the SAME topic, or do you want to route them to DIFFERENT topics?",
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard
        )

def _final_caption(pending: dict, is_mtproto: bool = False):
    base = pending['mtproto_caption'] if is_mtproto else pending['new_caption']
    # base can still be None/empty in edge cases (e.g. a photo with no
    # caption content) — don't let that turn into the literal text "None"
    # if the sender also typed custom_text alongside the file; just send
    # their custom text alone in that case.
    if pending.get("custom_text"):
        if base:
            return f"{pending['custom_text']}\n\n{base}"
        return pending["custom_text"]
    return base

# ----------------------------------------------------------------------
# HTML SAFETY NET
# ----------------------------------------------------------------------
_ALLOWED_HTML_TAGS = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del", "code", "pre", "a", "tg-spoiler", "blockquote"}
_TAG_RE = re.compile(r"</?([a-zA-Z][a-zA-Z0-9-]*)\b[^>]*>")

def _is_balanced_telegram_html(text: str) -> bool:
    stack = []
    for match in _TAG_RE.finditer(text):
        tag = match.group(1).lower()
        is_closing = match.group(0).startswith("</")
        if tag not in _ALLOWED_HTML_TAGS:
            return False
        if is_closing:
            if not stack or stack[-1] != tag:
                return False
            stack.pop()
        else:
            if not match.group(0).endswith("/>"):
                stack.append(tag)
    return not stack

def _make_html_safe(text):
    # None/empty passes straight through — a normal "no caption" case for
    # some non-PDF media, not a bug.
    if not text:
        return text
    if "<" not in text:
        return text
    if _is_balanced_telegram_html(text):
        return text
    return _TAG_RE.sub("", text)

def _pick_target_keyboard(pick_id: str, targets: list) -> InlineKeyboardMarkup:
    rows = []
    for t in targets:
        label = t["topic_name"] or f"topic {t['topic_id']}"
        rows.append([InlineKeyboardButton(f"📤 {label}", callback_data=f"rbpick:{pick_id}:{t['chat_id']}:{t['topic_id']}")])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"rbpickcancel:{pick_id}")])
    return InlineKeyboardMarkup(rows)

def _pick_method_keyboard(pick_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📥 Rebrand & Rename (Upload)", callback_data=f"rbmethod:{pick_id}:upload")],
        [InlineKeyboardButton("⚡ Direct Copy (Keeps Old Name)", callback_data=f"rbmethod:{pick_id}:copy")],
        [InlineKeyboardButton("❌ Cancel", callback_data=f"rbpickcancel:{pick_id}")],
    ])

def _pick_batch_method_keyboard(batch_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📥 Rebrand & Rename All (Upload)", callback_data=f"rbbatchmethod:{batch_id}:upload")],
        [InlineKeyboardButton("⚡ Direct Copy All (Keeps Names)", callback_data=f"rbbatchmethod:{batch_id}:copy")],
        [InlineKeyboardButton("❌ Cancel All", callback_data=f"rbbatch:cancel:{batch_id}")],
    ])

def _pick_batch_target_keyboard(batch_id: str, targets: list) -> InlineKeyboardMarkup:
    rows = []
    for t in targets:
        label = t["topic_name"] or f"topic {t['topic_id']}"
        rows.append([InlineKeyboardButton(f"📤 {label}", callback_data=f"rbbatchpick:{batch_id}:{t['chat_id']}:{t['topic_id']}")])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data=f"rbbatchpickcancel:{batch_id}")])
    return InlineKeyboardMarkup(rows)


# ----------------------------------------------------------------------
# STRIPPING REGEX & DEEP LINK CONVERTER
#
# IMPORTANT — do NOT extend this by adding more hardcoded foreign brand
# names (the old approach: NEXRIL / Edu Mirai / IRA / etc.). That list
# only ever covers names someone remembered to add, and misses every
# other source channel's name/handle/link — which is exactly the bug
# that let "SEVEN_BOOK_STORE" and other outside brands survive into
# rebranded captions untouched (they weren't @handles or t.me links,
# just plain text, so the old regex never matched them).
#
# Instead, the caption pipeline below (_build_clean_caption) DISCARDS
# the entire original caption/text rather than trying to "clean" it —
# it never re-uses any of the source's wording, so there's nothing of
# theirs left to leak. What IS kept from the original message is
# passed through _strip_foreign_marks() first, which removes anything
# link-shaped or handle-shaped (any @handle, any t.me/telegram.me URL,
# any bare domain-looking token) — a structural filter, not a name
# list, so it catches brands this bot has never seen before too.
# ----------------------------------------------------------------------
_A_TAG_RE = re.compile(r'<a[^>]*href="[^"]*"[^>]*>.*?</a>', re.IGNORECASE)
_ANY_LINK_RE = re.compile(r"(?:https?://)?(?:t\.me|telegram\.me)/\S+|(?:https?://)\S+", re.IGNORECASE)
_ANY_HANDLE_RE = re.compile(r"@\w{3,}")
_HANDLE_OR_LINK_RE = re.compile(
    r"(?:https?://)?(?:t\.me|telegram\.me)/\S+|(?:https?://)\S+|@\w{3,}",
    re.IGNORECASE,
)

def _is_owner(user_id: int) -> bool:
    return user_id in config.OWNER_IDS

def _strip_foreign_marks(text: str) -> str:
    """Structural strip of anything link- or handle-shaped, regardless of
    which brand it belongs to. Used only on fragments we still want to
    partially reuse (e.g. filenames) — the main caption path below does
    not reuse foreign text at all, so this is a second line of defense,
    not the primary fix."""
    if not text:
        return text
    text = _ANY_LINK_RE.sub("", text)
    text = _ANY_HANDLE_RE.sub("", text)
    return text

def _strip_and_rebrand_html(html_text: str, brand_handle: str) -> str:
    """Legacy helper, kept only so nothing else importing it breaks.
    Prefer _build_clean_caption() for anything new — see module note
    above for why "strip the old brand out" is the wrong shape of fix."""
    html_text = _A_TAG_RE.sub("", html_text)
    html_text = _ANY_LINK_RE.sub("", html_text)
    html_text = _ANY_HANDLE_RE.sub("", html_text)
    return html_text.strip() or brand_handle

def _clean_filename(filename: str, brand_handle: str) -> str:
    """Smart filename cleaner with live customizable suffix via /rebrand."""
    if not filename:
        return filename
    try:
        from app.rebrand.rebrand_pro import smart_clean_filename
        return smart_clean_filename(filename, brand_handle, _strip_foreign_marks)
    except Exception:
        cleaned = _strip_foreign_marks(filename).strip()
        cleaned = re.sub(r"[\s_]{2,}", " ", cleaned).strip(" _-")
        return cleaned or filename

def _build_clean_caption(brand_handle: str, content_kind: str = "Study Material") -> str:
    """Builds a caption FROM SCRATCH using only our own brand — never
    reuses a single word of the source message's original caption. This
    is the real fix for foreign-brand leakage: earlier code tried to
    detect-and-strip the other side's name out of their own text, which
    only works for names it already knows about. Not reusing their text
    at all means there is nothing left for a new/unknown source brand to
    leak through.

    content_kind swaps the banner's label ("PDF Notes", "Poster", "Photo
    Album"...) so the flashy header still reads naturally per file type
    instead of always saying the generic "Study Material"."""
    return _default_brand_caption(brand_handle, content_kind)


# Content-kind -> (leading icon, one-word drop-tag) — a small per-type
# accent so a PDF, a poster, and an album each get a label that fits
# their own shape rather than one generic icon for everything. Falls
# back to the "Study Material" entry for any kind not listed here (a
# future content_kind value degrades gracefully instead of KeyError'ing).
_DROP_KIND_STYLE = {
    "PDF Notes": ("📄", "Notes Drop"),
    "Poster": ("🖼️", "Poster Drop"),
    "Photo Album": ("🖇️", "Album Drop"),
    "Study Material": ("📦", "Fresh Drop"),
}


def _default_brand_caption(brand_handle: str, content_kind: str = "Study Material") -> str:
    """Return no top banner or DROP line.
    The existing bottom brand/link block is assembled by the callers.
    """
    return ""

def _build_extra_notes_block(brand: dict) -> str:
    extra_lines = brand.get("extra_caption_lines")
    if extra_lines:
        return f"\n\n{extra_lines.strip()}"
    return ""

def _make_tg_deep_link(link: str) -> str:
    if not link:
        return ""
    link = link.strip()
    if link.startswith("https://t.me/+"):
        return f"tg://join?invite={link[14:]}"
    if link.startswith("https://t.me/joinchat/"):
        return f"tg://join?invite={link[22:]}"
    if link.startswith("https://t.me/"):
        domain = link[13:].split('?')[0].split('/')[0]
        if domain:
            return f"tg://resolve?domain={domain}"
    return link

# ----------------------------------------------------------------------
# AI AUTO-DESCRIPTION GENERATOR
# ----------------------------------------------------------------------
def _ensure_quoted(text: str) -> str:
    """Guarantees the AI description block is wrapped in a single pair
    of double quotes — one opening quote before the first bullet, one
    closing quote after the last — regardless of whether the model
    added its own. Strips any quote marks the model DID add (including
    smart quotes " ") first, so multi-line bullet output never ends up
    with a stray quote mark stuck mid-block on some inner line, only
    ever at the very start and very end of the whole thing."""
    text = text.strip()
    quote_chars = '"\u201c\u201d'
    text = text.strip(quote_chars).strip()
    if not text:
        return text
    lines = text.split("\n")
    lines[0] = '"' + lines[0].lstrip(quote_chars).lstrip()
    lines[-1] = lines[-1].rstrip(quote_chars).rstrip() + '"'
    return "\n".join(lines)



async def _search_book_info_online(filename: str) -> str:
    """Look up public book metadata using the Google Books API."""
    import difflib

    clean = re.sub(r"[._\-]+", " ", filename or "").strip()
    clean = re.sub(
        r"\.(pdf|zip|epub|mobi|djvu)$", "", clean, flags=re.I
    )
    clean = re.sub(
        r"\b(copy|final|latest|compressed|download)\b",
        " ",
        clean,
        flags=re.I,
    )
    clean = re.sub(r"\s+", " ", clean).strip()

    if len(clean) < 3:
        return ""

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(8.0),
            follow_redirects=True,
        ) as client:
            response = await client.get(
                "https://www.googleapis.com/books/v1/volumes",
                params={
                    "q": clean,
                    "maxResults": 5,
                    "printType": "books",
                },
            )
            response.raise_for_status()
            data = response.json()

        items = data.get("items") or []
        if not items:
            return ""

        # Prefer a title that resembles the filename instead of blindly
        # accepting an unrelated first search result.
        def normalise(value):
            value = re.sub(r"[^a-z0-9 ]", " ", (value or "").lower())
            return re.sub(r"\s+", " ", value).strip()

        filename_norm = normalise(clean)
        best = None
        best_score = 0.0

        for item in items:
            info = item.get("volumeInfo") or {}
            title = info.get("title", "")
            if not title:
                continue

            title_norm = normalise(title)
            score = difflib.SequenceMatcher(
                None, filename_norm, title_norm
            ).ratio()

            if title_norm and (
                title_norm in filename_norm
                or filename_norm in title_norm
            ):
                score = max(score, 0.72)

            if score > best_score:
                best_score = score
                best = info

        if not best or best_score < 0.40:
            logger.info(
                "No sufficiently close Google Books match for %r",
                clean,
            )
            return ""

        def plain(value):
            value = re.sub(r"<[^>]+>", " ", str(value or ""))
            value = html.unescape(value)
            return re.sub(r"\s+", " ", value).strip()

        def short(value, limit=240):
            value = plain(value)
            if len(value) > limit:
                value = value[:limit].rsplit(" ", 1)[0].rstrip() + "…"
            return value

        lines = []

        title = short(best.get("title"), 150)
        if title:
            lines.append(f"📖 Title: {title}")

        authors = best.get("authors") or []
        if authors:
            lines.append(f"✍️ Author: {short(', '.join(authors), 120)}")

        publisher = short(best.get("publisher"), 100)
        if publisher:
            lines.append(f"🏢 Publisher: {publisher}")

        published = short(best.get("publishedDate"), 40)
        if published:
            lines.append(f"📅 Published: {published}")

        categories = best.get("categories") or []
        if categories:
            lines.append(f"📚 Subject: {short(', '.join(categories), 140)}")

        page_count = best.get("pageCount")
        description = short(best.get("description"), 260)

        if description:
            lines.append(f"📝 Overview: {description}")
        elif page_count:
            lines.append(f"📄 Pages: {page_count}")

        if len(lines) < 3:
            return ""

        # Return no more than six factual lines.
        return "\n".join(lines[:6])

    except Exception:
        logger.warning(
            "Online Google Books lookup failed for %r.",
            filename,
            exc_info=True,
        )
        return ""


async def _generate_ai_caption(filename: str, original_caption: str, image_paths: list = None, book_info: bool = False) -> str:

    if book_info:
        online_info = await _search_book_info_online(filename)
        if online_info:
            return online_info
    # BOOK_INFO_FROM_FILENAME_V3
    if book_info:
        prompt = (
            "Format a PDF book title using ONLY its filename. Never inspect "
            "or describe PDF contents. Clean underscores, hyphens, version "
            "markers and messy spacing. Make the known book name readable "
            "and professional. Return the book name as the first line in "
            "this format: ➥ <CLEAN BOOK NAME> 📚✨. Add subject, volume, "
            "class or chapter on separate lines ONLY when clearly supported "
            "by the filename. Never guess missing information. If details "
            "are sparse, return the best cleaned-up filename as the title. "
            "Do not use quotation marks, intro text or explanations."
        )
    else:
        prompt = (
            "Describe this study material as 3-4 short, punchy feature bullet points "
            "(NOT a paragraph). Each bullet must be on its own line, start with a "
            "relevant emoji, and be no more than one short sentence. Use lots of "
            "emojis overall — at least one per bullet, more where it fits naturally. "
        )
    # Deliberately do NOT pass the source's original caption text into
    # this prompt. Earlier code stripped HTML tags only and fed the rest
    # in as "Original text: '...'" — the model would then happily repeat
    # any group/channel name, handle, or promo line sitting in that text
    # right back out in its own "enhanced" description (this is how
    # foreign brand names like "SEVEN_BOOK_STORE" ended up in generated
    # captions even after _strip_and_rebrand_html had run on the
    # caption elsewhere). Describing just the filename keeps the AI
    # from ever seeing — and therefore ever repeating — someone else's
    # branding.
    clean_filename = re.sub(r"[._-]+", " ", filename or "").strip()
    if book_info:
        prompt += (
            f"Filename: '{clean_filename}'. Use this filename as the sole "
            "source. Return only the formatted title and supported metadata lines."
        )
    else:
        if clean_filename:
            prompt += f"The file is named: '{clean_filename}'. Base the bullets on that and on what you see. "
        prompt += (
            "Reply with ONLY the bullet lines, nothing else — no intro line, no "
            "closing line, no numbering. Do not invent or include any group name, "
            "channel name, handle, or brand — just describe the material."
        )

    try:
        text = await asyncio.to_thread(
            _ask_rebrand_groq,
            prompt,
            image_paths,
            250,
        )
        text = text.strip()
        if text:
            return text.strip().strip('"').strip("'") if book_info else _ensure_quoted(text)
    except Exception as e:
        logger.warning(f"_generate_ai_caption: unexpected error, falling back to no AI caption: {e}")
    # BOOK_INFO_FILENAME_FALLBACK_V1
    # Keep PDF uploads useful even when both AI providers fail.
    if book_info:
        fallback = re.sub(r"(?i)\.pdf$", "", filename or "").strip()
        fallback = re.sub(r"[._-]+", " ", fallback)
        fallback = re.sub(r"\s+", " ", fallback).strip(" -_.")

        # Remove only common filename noise, never infer missing metadata.
        fallback = re.sub(
            r"(?i)\b(final|new|latest|copy|compressed|download)\b",
            " ",
            fallback,
        )
        fallback = re.sub(r"\s+", " ", fallback).strip(" -_.")

        if fallback:
            return "➥ " + fallback.upper() + " 📚✨"

    # CAPTION_FILENAME_FALLBACK_V1
    fallback = re.sub(r"(?i)\.(pdf|zip|rar|epub|docx?|pptx?|xlsx?)$", "", filename or "")
    fallback = re.sub(r"[._-]+", " ", fallback)
    fallback = re.sub(r"\s+", " ", fallback).strip(" -_.")
    fallback = re.sub(
        r"(?i)\b(final|new|latest|copy|compressed|download)\b",
        " ", fallback,
    )
    fallback = re.sub(r"\s+", " ", fallback).strip(" -_.")
    if fallback:
        return (
            "📚 " + fallback + "\n"
            "✨ Study material\n"
            "📖 Open the file to explore its contents."
        )

    return "" 


async def _build_expandable_book_caption(filename: str) -> str:
    """Create an expandable caption with a safe filename fallback."""
    description = ""
    try:
        description = await _generate_ai_caption(
            filename or "Study Material", "", book_info=False
        )
    except Exception:
        logger.warning("Expandable caption generation failed.", exc_info=True)

    if not description:
        clean = (filename or "").rsplit("/", 1)[-1]
        for suffix in (".pdf", ".zip", ".rar", ".epub", ".doc", ".docx"):
            if clean.lower().endswith(suffix):
                clean = clean[:-len(suffix)]
                break
        clean = clean.replace("_", " ").replace("-", " ").strip()
        description = (
            (f"📖 File: {clean}\n" if clean else "")
            + "📚 Study resource\n"
            + "✨ Open the file to review its contents."
        )

    return (
        "\n\n<blockquote expandable>"
        + html.escape(description.strip())
        + "</blockquote>"
    )


async def _classify_image_content_kind(image_path: str) -> str:
    """Looks at a lone incoming photo and returns which _DROP_KIND_STYLE
    label actually fits it, instead of the old behavior of hardcoding
    every standalone photo as "Poster" — a book/notes cover image (like
    the one on a PDF's title page, screenshotted or forwarded on its
    own) was getting labelled "Poster Drop" even though it's clearly
    study material, not a promotional poster. One short Gemini vision
    call, asked to pick from a fixed small set of labels so the result
    always maps onto an existing _DROP_KIND_STYLE key — any answer
    outside that set (or any failure) falls back to "Poster", which
    keeps today's behavior as the safe default rather than introducing
    a new unhandled label."""
    allowed = ("Poster", "PDF Notes", "Study Material")
    prompt = (
        "Look at this image. Reply with EXACTLY ONE of these words and nothing else: "
        "Poster, PDF Notes, Study Material. "
        "Use 'PDF Notes' if this looks like a book cover, notes cover page, title page, "
        "or the front page of a PDF/document. "
        "Use 'Poster' only if this is a promotional/announcement graphic or event poster "
        "with no book/notes/document look to it. "
        "Use 'Study Material' if you're unsure or it's something else study-related."
    )
    try:
        answer = await asyncio.to_thread(
            _ask_rebrand_groq,
            prompt,
            [image_path],
            80,
        )
        for label in allowed:
            if label.lower() in answer.lower():
                return label
    except Exception as e:
        logger.warning(f"_classify_image_content_kind: unexpected error, defaulting to Poster: {e}")
    return "Poster"


# ----------------------------------------------------------------------
# MEDIA GROUP AUTO-ASSEMBLER
# ----------------------------------------------------------------------
async def _process_media_group(media_group_id: str, context: ContextTypes.DEFAULT_TYPE, user_id: int, ticket=None):
    _active_downloads[user_id] += 1
    ticket_released = False

    def _release_ticket_if_needed():
        nonlocal ticket_released
        if ticket is not None and not ticket_released:
            ticket_released = True
            asyncio.create_task(_release_turn())

    try:
        await asyncio.sleep(5.0)  
        updates = _media_groups.pop(media_group_id, [])
        _media_group_tasks.pop(media_group_id, None)

        if not updates:
            _release_ticket_if_needed()
            return

        updates.sort(key=lambda u: u.effective_message.message_id)
        first_msg = updates[0].effective_message
        chat = updates[0].effective_chat

        brand = db.get_rebrand_brand()
        targets = db.get_rebrand_targets()

        if not brand or not brand.get("brand_handle"):
            _release_ticket_if_needed()
            return await first_msg.reply_text("⚠️ An album arrived but no brand is configured yet. Run /rebrandbrand first.")
        if not targets:
            _release_ticket_if_needed()
            return await first_msg.reply_text("⚠️ An album arrived but no target topics are configured yet. Run /rebrandtarget first.")

        brand_handle, brand_link = brand["brand_handle"], brand["brand_link"]

        original_caption = next((u.effective_message.caption_html for u in updates if u.effective_message.caption_html), "")
        
        # Keep album details in a separate, one-line normal quote block.
        # The AI description remains in its own expandable quote block.
        base_caption = (
            f"<blockquote>🖼️ Image: Photo Album · {len(updates)} photos</blockquote>"
        )

        tmp_dir = tempfile.mkdtemp(prefix=f"rebrand_album_{media_group_id}_")
        tmp_paths = []
        message_ids = []

        print(f"\n[{time.strftime('%H:%M:%S')}] 📸 New Album detected ({len(updates)} items). Downloading...")
        for u in updates:
            msg = u.effective_message
            message_ids.append(msg.message_id)
            if msg.photo:
                unique_id = msg.photo[-1].file_unique_id
                _recently_processed_files.append(unique_id)
                path = os.path.join(tmp_dir, f"{unique_id}.jpg")
                try:
                    f = await context.bot.get_file(msg.photo[-1].file_id, read_timeout=600, connect_timeout=600)
                    await f.download_to_drive(custom_path=path)
                    tmp_paths.append(path)
                except Exception:
                    pass

        if not tmp_paths:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            _release_ticket_if_needed()
            return

        print(f"[{time.strftime('%H:%M:%S')}] ✅ Album downloaded. Generating AI Description...")
        ai_desc = await _generate_ai_caption("Study Image Album", original_caption, image_paths=tmp_paths)
        if ai_desc:
            safe_ai_desc = html.escape(ai_desc)
            # "🔎 What's inside:" heading removed per owner's request —
            # the description itself still shows, just as a bare
            # blockquote with no label line above it.
            base_caption = f"{base_caption}\n\n<blockquote expandable>{safe_ai_desc}</blockquote>"

        extra_notes = _build_extra_notes_block(brand)
        # NOTE: the caption's <a href> must use the plain https://t.me/...
        # link, NOT _make_tg_deep_link()'s tg:// conversion — Telegram
        # does not reliably linkify tg:// scheme URLs inside message/
        # caption text (only inside inline keyboard button URLs), so
        # using the tg:// form here renders as unclickable plain text.
        album_caption = _make_html_safe(
            base_caption.strip() + extra_notes
            + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n💎 <a href="{brand_link}"><b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
        )

        if chat.type == "private":
            _release_ticket_if_needed()
            pick_id = _stash_pending_pick(
                kind="album", tmp_paths=tmp_paths, new_filename=None,
                new_caption=album_caption, mtproto_caption=album_caption, used_mtproto=False,
                chat_id=chat.id, message_ids=message_ids, 
                brand_handle=brand_handle, brand_link=brand_link
            )
            _enqueue_for_dm_batch(context, user_id, chat.id, pick_id)
            return

        sent_count = 0
        try:
            # Wait our numbered turn before competing for _send_lock — a
            # small/fast album must never jump ahead of a bigger one
            # that arrived earlier and is still downloading/AI-captioning.
            await _wait_for_turn(ticket)
            async with _send_lock: 
                for target in targets:
                    target_label = target["topic_name"] or f"topic {target['topic_id']}"
                    print(f"[{time.strftime('%H:%M:%S')}] ⬆️ Uploading Album to {target_label}...")
                    try:
                        files = [open(p, "rb") for p in tmp_paths]
                        media_group = []
                        for i, f in enumerate(files):
                            cap = album_caption if i == 0 else None
                            pm = ParseMode.HTML if i == 0 else None
                            media_group.append(InputMediaPhoto(media=f, caption=cap, parse_mode=pm))
                        
                        await context.bot.send_media_group(
                            chat_id=target["chat_id"],
                            message_thread_id=target["topic_id"] or None,
                            media=media_group,
                            read_timeout=600,
                            write_timeout=600,
                            connect_timeout=600
                        )
                        sent_count += 1
                        print(f"[{time.strftime('%H:%M:%S')}] ✅ Album uploaded to {target_label}!")
                        for f in files:
                            f.close()
                    except Exception:
                        for f in files:
                            if not f.closed: f.close()
        finally:
            _release_ticket_if_needed()
            shutil.rmtree(tmp_dir, ignore_errors=True)
    finally:
        if chat.type == "private":
            _active_downloads[user_id] -= 1
            if _active_downloads[user_id] < 0: _active_downloads[user_id] = 0
            _enqueue_for_dm_batch(context, user_id, chat.id, None)

# ----------------------------------------------------------------------
# SETUP COMMANDS
# ----------------------------------------------------------------------

async def rebrand_watch_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    chat = update.effective_chat
    if chat.type == "private":
        return await update.effective_message.reply_text("⚠️ Run /rebrandwatch inside the GROUP topic you want watched — not in DM.")

    thread_id = update.effective_message.message_thread_id
    if not thread_id:
        return await update.effective_message.reply_text(
            "⚠️ This looks like General, not a specific topic.\n\n"
            "Open the topic you want watched for incoming PDFs, then run /rebrandwatch there."
        )

    topic_name = None
    reply = update.effective_message.reply_to_message
    if reply and reply.forum_topic_created:
        topic_name = reply.forum_topic_created.name

    added = db.add_rebrand_source(chat.id, thread_id, topic_name, user.id)
    label = f'"{topic_name}"' if topic_name else "this topic"
    if added:
        await update.effective_message.reply_text(f"✅ {label} is now watched — any PDF or poster forwarded here gets auto-rebranded.")
    else:
        await update.effective_message.reply_text(f"ℹ️ {label} was already being watched.")


async def rebrand_unwatch_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    chat = update.effective_chat
    thread_id = update.effective_message.message_thread_id
    if chat.type == "private" or not thread_id:
        return await update.effective_message.reply_text("⚠️ Run /rebrandunwatch inside the specific topic you want to stop watching.")

    if db.remove_rebrand_source(chat.id, thread_id):
        await update.effective_message.reply_text("✅ No longer watching this topic.")
    else:
        await update.effective_message.reply_text("ℹ️ This topic wasn't being watched.")


async def rebrand_target_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    chat = update.effective_chat
    if chat.type == "private":
        return await update.effective_message.reply_text("⚠️ Run /rebrandtarget inside the GROUP topic you want as a destination — not in DM.")

    # thread_id is None/0 when this command is run in General (a forum
    # group's default chat has no real topic, so Telegram never sets
    # message_thread_id there) — General used to be flatly rejected
    # here ("This looks like General, not a specific topic"), with no
    # way to ever add it as a destination even though the send loops
    # elsewhere in this file (the PDF/photo/album group-send loops)
    # already special-case topic_id == 0 as "General" via
    # `target_topic_id or None` right before the actual Telegram API
    # call. So General was fully supported on the SENDING side and only
    # blocked on the CONFIGURING side — this is the fix: treat a missing
    # thread_id as General (topic_id 0) and
    # register it as a normal target, instead of refusing outright.
    thread_id = update.effective_message.message_thread_id or 0

    topic_name = None
    if thread_id:
        reply = update.effective_message.reply_to_message
        if reply and reply.forum_topic_created:
            topic_name = reply.forum_topic_created.name
    else:
        topic_name = "General"
    label = f'"{topic_name}"' if topic_name else "this topic"

    if db.is_rebrand_target(chat.id, thread_id):
        db.remove_rebrand_target(chat.id, thread_id)
        await update.effective_message.reply_text(f"➖ {label} removed from the rebrand target list.")
    else:
        db.add_rebrand_target(chat.id, thread_id, topic_name, user.id)
        await update.effective_message.reply_text(f"➕ {label} added as a rebrand target — cleaned items will post here too.")


async def rebrand_targets_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    sources = db.get_rebrand_sources()
    targets = db.get_rebrand_targets()
    brand = db.get_rebrand_brand()

    lines = ["📋 <b>Rebrand configuration</b>\n"]

    lines.append("<b>Watched (source) topics:</b>")
    if sources:
        for s in sources:
            name = s["topic_name"] or f"topic {s['topic_id']}"
            lines.append(f"  • {name} — chat {s['chat_id']}")
    else:
        lines.append("  (none set — run /rebrandwatch inside a topic)")

    lines.append("\n<b>Target topics:</b>")
    if targets:
        for t in targets:
            name = t["topic_name"] or f"topic {t['topic_id']}"
            lines.append(f"  • {name} — chat {t['chat_id']}")
    else:
        lines.append("  (none set — run /rebrandtarget inside a topic)")

    lines.append("\n<b>Brand:</b>")
    if brand and brand.get("brand_handle"):
        lines.append(f"  {brand['brand_handle']} / {brand['brand_link']}")
    else:
        lines.append("  (not set — run /rebrandbrand Academic Corner ✨ https://t.me/YourInviteLink)")

    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def rebrand_brand_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    if len(context.args) < 2:
        return await update.effective_message.reply_text(
            "Usage: /rebrandbrand Academic Corner ✨ https://t.me/+YourInviteLink"
        )

    raw_text = " ".join(context.args)
    url_match = re.search(r'https?://[^\s\)]+', raw_text)
    
    if url_match:
        link = url_match.group(0)
        handle_parts = [word for word in context.args if "http" not in word]
        handle = " ".join(handle_parts)
    else:
        link = None
        handle = raw_text

    handle = handle.replace("[", "").replace("]", "").strip("\"' ")

    db.set_rebrand_brand(handle, link, user.id)
    await update.effective_message.reply_text(f"✅ Brand set: {handle} / {link}\n\nThis will replace every stripped handle/link from now on.")


async def set_rebrand_notes_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    html_text = update.effective_message.text_html or ""
    clean_html = html_text.split(" ", 1)[1].strip() if " " in html_text else ""
    
    clean_html = clean_html.replace("&lt;blockquote&gt;", "<blockquote>").replace("&lt;/blockquote&gt;", "</blockquote>")
    clean_html = clean_html.replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>")
    clean_html = clean_html.replace("&lt;i&gt;", "<i>").replace("&lt;/i&gt;", "</i>")

    db.set_rebrand_extra_caption_lines(clean_html or None)
    
    if clean_html:
        try:
            await update.effective_message.reply_text(
                f"✅ <b>Notes successfully updated!</b>\nHere is exactly how it will look on your files:\n\n{clean_html}",
                parse_mode="HTML"
            )
        except Exception:
            await update.effective_message.reply_text(f"✅ Extra caption lines set:\n\n{clean_html}")
    else:
        await update.effective_message.reply_text("✅ Extra caption lines cleared.")


# ----------------------------------------------------------------------
# AUTO-HANDLER — PHOTOS / POSTERS
# ----------------------------------------------------------------------

async def handle_incoming_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # FILEUPLOAD_TOGGLE_GUARD_V1
    from app.rebrand.integration import uploads_enabled
    if not uploads_enabled():
        logger.info("Photo rebranding skipped: file uploads are disabled.")
        return

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    
    if not message or not message.photo:
        return

    is_dm = (chat.type == "private")
    if is_dm:
        _active_downloads[user.id] += 1

    # Ticket taken up front, before any filtering/dedupe/download/AI
    # work, so arrival order is captured accurately. For a media group
    # (album), only the FIRST photo of that group takes a ticket — all
    # of the album's photos are sent together as one unit once
    # _process_media_group fires, so they only need one place in line.
    # Any ticket taken but not ultimately used to send (filtered out,
    # duplicate, mid-processing error) MUST be released via
    # _release_ticket_if_needed(), or everything queued behind it hangs
    # forever waiting for a turn that never comes.
    ticket = None
    if not is_dm and not (message.media_group_id and message.media_group_id in _media_groups):
        ticket = await _take_ticket()

    ticket_released = False

    def _release_ticket_if_needed():
        nonlocal ticket_released
        if ticket is not None and not ticket_released:
            ticket_released = True
            asyncio.create_task(_release_turn())

    try:
        thread_id = message.message_thread_id
        
        if is_dm:
            if not user or not (_is_owner(user.id) or db.is_rebrand_dm_sender(user.id)):
                return
        else:
            if not db.is_rebrand_source(chat.id, thread_id):
                _release_ticket_if_needed()
                return

        if message.media_group_id:
            mg_id = message.media_group_id
            _media_groups[mg_id].append(update)
            if mg_id not in _media_group_tasks:
                _media_group_tasks[mg_id] = asyncio.create_task(
                    _process_media_group(mg_id, context, user.id, ticket)
                )
            elif ticket is not None:
                # Second-or-later photo of an album we already started
                # tracking (and already ticketed) — nothing new to queue.
                _release_ticket_if_needed()
            return

        file_unique_id = message.photo[-1].file_unique_id
        if file_unique_id in _recently_processed_files:
            logger.info(f"Duplicate photo detected ({file_unique_id}). Deleting and skipping.")
            try: await message.delete()
            except Exception: pass
            _release_ticket_if_needed()
            return  

        brand = db.get_rebrand_brand()
        if not brand or not brand.get("brand_handle"):
            if not is_dm: await message.reply_text("⚠️ A photo arrived here but no brand is configured yet. Run /rebrandbrand first.")
            _release_ticket_if_needed()
            return

        targets = db.get_rebrand_targets()
        if not targets:
            if not is_dm: await message.reply_text("⚠️ A photo arrived here but no target topics are configured yet. Run /rebrandtarget first.")
            _release_ticket_if_needed()
            return

        brand_handle, brand_link = brand["brand_handle"], brand["brand_link"]

        original_caption = message.caption_html or ""
        # Caption is built fresh from our own brand, never reused from
        # the source message's text — see _build_clean_caption's
        # docstring for why. original_caption is still handed to the AI
        # describer below, but only as a hint about the file, never as
        # text that gets echoed back out.
        #
        # content_kind is no longer hardcoded to "Poster" here — see
        # _classify_image_content_kind's docstring for why a lone photo
        # needs its own look-and-decide step (a book/notes cover image
        # was previously always mislabelled "Poster Drop"). Determined
        # just below, once the image is actually downloaded and there's
        # something to look at.

        tmp_dir = tempfile.mkdtemp(prefix="rebrand_photo_")
        tmp_path = os.path.join(tmp_dir, f"src_{file_unique_id}.jpg")

        print(f"\n[{time.strftime('%H:%M:%S')}] 📸 New Photo/Poster detected. Downloading...")
        try:
            photo_file = await context.bot.get_file(message.photo[-1].file_id, read_timeout=600, connect_timeout=600)
            await photo_file.download_to_drive(custom_path=tmp_path)
        except Exception as e:
            logger.error(f"Failed to download poster image: {e}")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            await message.reply_text(f"⚠️ Couldn't download this poster image: {e}")
            _release_ticket_if_needed()
            return
        print(f"[{time.strftime('%H:%M:%S')}] ✅ Photo downloaded. Generating AI Description...")

        content_kind = await _classify_image_content_kind(tmp_path)
        # One-line image details, separate from the expandable AI caption.
        base_caption = (
            f"<blockquote>🖼️ Image: {html.escape(content_kind)}</blockquote>"
        )

        ai_desc = await _generate_ai_caption(f"Study {content_kind}", original_caption, image_paths=[tmp_path])
        if ai_desc:
            safe_ai_desc = html.escape(ai_desc)
            # "🔎 What's inside:" heading removed per owner's request —
            # the description itself still shows, just as a bare
            # blockquote with no label line above it.
            base_caption = f"{base_caption}\n\n<blockquote expandable>{safe_ai_desc}</blockquote>"

        extra_notes = _build_extra_notes_block(brand)
        new_caption = base_caption.strip() + extra_notes

        deep_link = _make_tg_deep_link(brand_link)
        button_markup = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"🚀 Join {brand_handle} 🚀", url=deep_link)],
        ])

        if is_dm:
            _recently_processed_files.append(file_unique_id)
            pick_id = _stash_pending_pick(
                kind="photo", tmp_paths=[tmp_path], new_filename=None,
                new_caption=new_caption, mtproto_caption=new_caption, used_mtproto=False,
                chat_id=chat.id, message_ids=[message.message_id], 
                brand_handle=brand_handle, brand_link=brand_link
            )
            _pending_dm_picks[pick_id]["source_chat_id"] = chat.id
            _pending_dm_picks[pick_id]["source_message_id"] = message.message_id
            _enqueue_for_dm_batch(context, user.id, chat.id, pick_id)
            return

        sent_count = 0
        failed = []
        try:
            # Wait for our numbered turn BEFORE competing for _send_lock,
            # so a fast photo can never queue for the lock ahead of a
            # slower one that arrived earlier.
            await _wait_for_turn(ticket)
            async with _send_lock: 
                for target in targets:
                    target_label = target["topic_name"] or f"topic {target['topic_id']}"
                    print(f"[{time.strftime('%H:%M:%S')}] ⬆️ Uploading Photo to {target_label}...")
                    try:
                        with open(tmp_path, "rb") as f:
                            await context.bot.send_photo(
                                chat_id=target["chat_id"],
                                message_thread_id=target["topic_id"] or None,
                                photo=InputFile(f),
                                caption=new_caption or None,
                                parse_mode=ParseMode.HTML if new_caption else None,
                                reply_markup=button_markup,
                                read_timeout=600,
                                write_timeout=600,
                                connect_timeout=600
                            )
                        sent_count += 1
                        print(f"[{time.strftime('%H:%M:%S')}] ✅ Photo uploaded to {target_label}!")
                    except Exception as e:
                        logger.error(f"Failed to post rebranded poster to {target_label}: {e}")
                        failed.append(target_label)
        finally:
            _release_ticket_if_needed()
            shutil.rmtree(tmp_dir, ignore_errors=True)

        if sent_count > 0:
            _recently_processed_files.append(file_unique_id)
            
    finally:
        if is_dm:
            _active_downloads[user.id] -= 1
            if _active_downloads[user.id] < 0: _active_downloads[user.id] = 0
            _enqueue_for_dm_batch(context, user.id, chat.id, None)


# ----------------------------------------------------------------------
# AUTO-HANDLER — PDFs
# ----------------------------------------------------------------------

async def _find_personal_session_pdf_message(mtproto, peer, filename, file_size, sender_id=None, source_date=None):
    """Find the original DM upload in the personal account's bot dialog.

    Bot API message IDs in a private bot chat are not interchangeable with
    Telethon's message IDs. Match the document metadata instead, preferring
    the candidate whose timestamp is closest to the Bot API source message.
    """
    me = await mtproto.get_me()
    expected_sender = int(sender_id or me.id)
    expected_name = os.path.basename(filename or "")
    expected_size = int(file_size or 0)

    candidates = []
    async for candidate in mtproto.iter_messages(peer, limit=100):
        doc = getattr(candidate, "document", None)
        if not doc or int(getattr(candidate, "sender_id", 0) or 0) != expected_sender:
            continue
        if expected_size and int(getattr(doc, "size", 0) or 0) != expected_size:
            continue

        candidate_name = None
        for attr in getattr(doc, "attributes", ()):
            attr_name = getattr(attr, "file_name", None)
            if attr_name:
                candidate_name = attr_name
                break
        if expected_name and os.path.basename(candidate_name or "") != expected_name:
            continue

        delta = 0.0
        if source_date is not None and getattr(candidate, "date", None):
            delta = abs(candidate.date.timestamp() - float(source_date))
        candidates.append((delta, candidate))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0])
    # If a source timestamp was supplied, reject a metadata-only match that
    # is far away in time; it may be a different file with the same name/size.
    if source_date is not None and candidates[0][0] > 15 * 60:
        return None
    return candidates[0][1]


async def _download_pdf_source(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_id: int, file_id: str, file_unique_id: str, tmp_dir: str, control=None, progress_callback=None, mtproto_peer_id=None, source_filename=None, source_file_size=None, source_sender_id=None, source_message_date=None):
    """Shared download step (Bot API, falling back to fast MTProto for
    files over the 20MB Bot API limit) used by BOTH the group/live-source
    PDF path and the DM ask-first path below. Returns (tmp_path,
    used_mtproto) on success, or raises — callers are responsible for
    cleaning up tmp_dir on failure and messaging the user."""
    tmp_path = os.path.join(tmp_dir, f"src_{file_unique_id}.pdf")

    def download_progress(current, total):
        # THROTTLED: without this, a large file at 512KB/chunk with 4
        # parallel workers can fire this print() hundreds of times a
        # second — each one a synchronous, blocking call on the SAME
        # event loop python-telegram-bot's own polling loop shares.
        # On a slow terminal (e.g. Termux on Android), print()'s
        # flush can itself stall briefly; stacked up across hundreds
        # of calls per second that adds real, cumulative delay to
        # every other coroutine waiting on this loop, including the
        # handoff of an unrelated incoming update (a DM sticker, a
        # group message) to its handler. Printing at most 4x/second
        # keeps the visible progress bar smooth to a human while
        # removing that cost almost entirely.
        total = total or 1
        now = time.monotonic()
        is_done = current >= total
        if not is_done and now - download_progress._last < 0.25:
            return
        download_progress._last = now
        print(f"   ⬇️ Downloading via MTProto: {current * 100 / total:.1f}% ({current//1048576} MB / {total//1048576} MB)   ", end='\r')
    download_progress._last = 0.0

    used_mtproto = False
    try:
        print(f"[{time.strftime('%H:%M:%S')}] ⬇️ Downloading (Standard API)...")
        tg_file = await context.bot.get_file(file_id, read_timeout=600, connect_timeout=600)
        await tg_file.download_to_drive(custom_path=tmp_path)
        print(f"[{time.strftime('%H:%M:%S')}] ✅ Download complete.")
    except BadRequest as e:
        # Source retrieval is performed by the authorized personal user
        # session. Final upload below deliberately uses get_mtproto_client(),
        # which is authenticated as ELISHA BOT.
        mtproto = mtproto_client.get_personal_mtproto_client(context)
        if mtproto is None:
            logger.error(f"PDF too large for the normal Bot API (20MB limit) and personal download session isn't configured: {e}")
            raise RuntimeError("This PDF is too large for the normal Bot API (20MB limit) and large-file support isn't configured in .env.")
        try:
            print(f"[{time.strftime('%H:%M:%S')}] ⬇️ File > 20MB. Falling back to FAST MTProto Download...")
            # Bot API and Telethon message IDs are not interchangeable in
            # this private bot conversation. Resolve the DM upload by its
            # document metadata and timestamp instead of reusing Bot API ID.
            source_peer = mtproto_peer_id if mtproto_peer_id is not None else chat_id
            if mtproto_peer_id is not None:
                telethon_msg = await _find_personal_session_pdf_message(
                    mtproto,
                    source_peer,
                    filename=source_filename,
                    file_size=source_file_size,
                    sender_id=source_sender_id,
                    source_date=source_message_date,
                )
            else:
                telethon_msg = await mtproto.get_messages(source_peer, ids=message_id)

            if not telethon_msg or not telethon_msg.media:
                raise RuntimeError(
                    "Could not match the original PDF in the personal-session "
                    f"chat (peer={source_peer}, Bot API message_id={message_id}, "
                    f"filename={source_filename!r}, size={source_file_size}). "
                    "No matching document was found in the recent chat history."
                )

            await fast_download(
                mtproto,
                telethon_msg.media,
                tmp_path,
                progress_callback=progress_callback or download_progress,
                control=control,
            )
            print()
            used_mtproto = True
            print(f"[{time.strftime('%H:%M:%S')}] ✅ Download complete via Fast MTProto.")
        except Exception as e2:
            logger.error(f"MTProto download also failed: {e2}")
            raise RuntimeError(f"Couldn't download this large PDF: {e2}")
    except Exception as e:
        logger.error(f"Failed to download PDF: {e}")
        raise RuntimeError(f"Couldn't download this PDF: {e}")

    return tmp_path, used_mtproto


async def handle_incoming_pdf(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # FILEUPLOAD_TOGGLE_GUARD_V1
    from app.rebrand.integration import uploads_enabled
    if not uploads_enabled():
        logger.info("PDF rebranding skipped: file uploads are disabled.")
        return

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    
    if not message or not message.document:
        return

    is_dm = (chat.type == "private")

    thread_id = message.message_thread_id

    # Ticket taken up front, before any filtering/dedupe/download/AI
    # work, exactly like handle_incoming_photo — see the comment there
    # and on _take_ticket for why this has to happen this early. DM PDFs
    # don't need a ticket: they go through the ask-first picker flow,
    # not the immediate group send path below.
    ticket = await _take_ticket() if not is_dm else None
    ticket_released = False

    def _release_ticket_if_needed():
        nonlocal ticket_released
        if ticket is not None and not ticket_released:
            ticket_released = True
            asyncio.create_task(_release_turn())

    if is_dm:
        if not user or not (_is_owner(user.id) or db.is_rebrand_dm_sender(user.id)):
            return
    else:
        if not db.is_rebrand_source(chat.id, thread_id):
            _release_ticket_if_needed()
            return

    file_unique_id = message.document.file_unique_id
    if file_unique_id in _recently_processed_files:
        logger.info(f"Duplicate PDF detected ({file_unique_id}). Deleting and skipping.")
        try: await message.delete()
        except Exception: pass
        _release_ticket_if_needed()
        return

    brand = db.get_rebrand_brand()
    if not brand or not brand.get("brand_handle"):
        logger.warning(f"PDF landed in rebrand source (chat {chat.id}, topic {thread_id}) but no brand is set — skipping.")
        if not is_dm: await message.reply_text("⚠️ A PDF arrived here but no brand is configured yet. Run /rebrandbrand first.")
        _release_ticket_if_needed()
        return

    targets = db.get_rebrand_targets()
    if not targets:
        logger.warning(f"PDF landed in rebrand source (chat {chat.id}, topic {thread_id}) but no targets are configured — skipping.")
        if not is_dm: await message.reply_text("⚠️ A PDF arrived here but no target topics are configured yet. Run /rebrandtarget first.")
        _release_ticket_if_needed()
        return

    brand_handle, brand_link = brand["brand_handle"], brand["brand_link"]
    original_filename = message.document.file_name or "document.pdf"
    new_filename = _clean_filename(original_filename, brand_handle)
    file_size = message.document.file_size or 0

    if is_dm:
        # ASK-FIRST FLOW: no download happens here at all. We stash just
        # the Telegram file reference (file_id/file_unique_id/message_id)
        # and show the topic picker immediately — the actual download,
        # AI-caption generation, and rebranding happen in
        # _download_and_prepare_pdf_pick(), called from _execute_upload()
        # only once the owner/sender has actually tapped a target topic.
        # This is what makes the picker appear instantly instead of only
        # after however long the download itself takes. Everything else
        # (dedupe marking, batching for bulk forwards, cancel handling)
        # is unchanged — it just now runs before any bytes are fetched.
        print(f"\n[{time.strftime('%H:%M:%S')}] 📥 New PDF queued (not yet downloaded): {original_filename} ({file_size / (1024*1024):.2f} MB)")
        _recently_processed_files.append(file_unique_id)
        pick_id = _stash_pending_pick(
            kind="pdf_pending_download", tmp_paths=[], new_filename=new_filename,
            new_caption=None, mtproto_caption=None, used_mtproto=False,
            chat_id=chat.id, message_ids=[message.message_id],
            brand_handle=brand_handle, brand_link=brand_link
        )
        # tmp_dir is already "" from _stash_pending_pick (tmp_paths=[]) —
        # nothing exists on disk yet to clean up until the deferred
        # download in _download_and_prepare_pdf_pick actually runs.
        _pending_dm_picks[pick_id]["source_chat_id"] = chat.id
        _pending_dm_picks[pick_id]["source_message_id"] = message.message_id
        _pending_dm_picks[pick_id]["file_id"] = message.document.file_id
        _pending_dm_picks[pick_id]["file_unique_id"] = file_unique_id
        _pending_dm_picks[pick_id]["source_filename"] = original_filename
        _pending_dm_picks[pick_id]["source_file_size"] = file_size
        _pending_dm_picks[pick_id]["source_sender_id"] = user.id
        _pending_dm_picks[pick_id]["source_message_date"] = message.date.timestamp() if message.date else None
        _pending_dm_picks[pick_id]["original_caption"] = message.caption_html or ""
        _enqueue_for_dm_batch(context, user.id, chat.id, pick_id)
        return

    # Group/live-source path is unchanged: this only fires from an
    # already-approved rebrand-source topic, not from an arbitrary DM, so
    # there's no "which topic?" question to ask — the destination(s) are
    # whatever /rebrandtarget already configured. Downloading immediately
    # here is fine; the ask-first change above is specifically about the
    # DM flow where a human is waiting on a picker.
    original_caption = message.caption_html or ""
    # Fresh brand-only caption every time — see _build_clean_caption's
    # docstring. original_caption still informs the AI describer below
    # as a filename/context hint only, never reused verbatim.
    print(f"\n[{time.strftime('%H:%M:%S')}] 📥 New PDF detected: {original_filename} ({file_size / (1024*1024):.2f} MB)")

    # Every PDF now gets the full branded caption regardless of size —
    # the old "small PDFs go out caption-free" behavior (see the retired
    # _NO_CAPTION_MAX_BYTES constant above) has been removed per the
    # owner's explicit request: every file should carry the description
    # and join link, no exceptions for small files.
    base_caption = _build_clean_caption(brand_handle, "PDF Notes")

    # BOOK_INFO_FROM_FILENAME_V2: metadata is derived from the filename only.
    try:
        book_info = await _generate_ai_caption(
            new_filename, "", book_info=True
        )
    except Exception:
        logger.warning("Filename Book Info generation failed.", exc_info=True)
        book_info = ""

    if book_info:
        base_caption += "\n\n📚 <b>Book Info</b>\n" + "<blockquote>" + html.escape(book_info.strip()) + "</blockquote>"

    base_caption += await _build_expandable_book_caption(new_filename)
    extra_notes = _build_extra_notes_block(brand)
    # NOTE: use the plain https://t.me/... link in the caption's <a href>,
    # not _make_tg_deep_link()'s tg:// conversion — tg:// links don't
    # linkify reliably inside caption text (only inside button URLs).
    final_caption = _make_html_safe(
        base_caption.strip() + extra_notes
        + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n💎 <a href="{brand_link}"><b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
    )

    tmp_dir = tempfile.mkdtemp(prefix="rebrand_")
    try:
        tmp_path, used_mtproto = await _download_pdf_source(
            context, chat.id, message.message_id, message.document.file_id, file_unique_id, tmp_dir
        )
    except RuntimeError as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        await message.reply_text(f"⚠️ {e}")
        _release_ticket_if_needed()
        return

    def upload_progress(current, total):
        # Same throttling reasoning as download_progress above.
        total = total or 1
        now = time.monotonic()
        is_done = current >= total
        if not is_done and now - upload_progress._last < 0.25:
            return
        upload_progress._last = now
        print(f"   ⬆️ Uploading via MTProto: {current * 100 / total:.1f}% ({current//1048576} MB / {total//1048576} MB)   ", end='\r')
    upload_progress._last = 0.0

    print(f"[{time.strftime('%H:%M:%S')}] ⚙️ Rebranding complete. Waiting in Queue to upload...")
    sent_count = 0
    failed = []
    try:
        # Wait our numbered turn before competing for _send_lock — this
        # is the actual ordering fix: a small/fast PDF (or one whose AI
        # caption call happened to return quickly) must never overtake
        # a bigger/slower PDF that was sent to the bot earlier.
        await _wait_for_turn(ticket)
        async with _send_lock:
            for target in targets:
                target_label = target["topic_name"] or f"topic {target['topic_id']}"
                print(f"[{time.strftime('%H:%M:%S')}] ⬆️ Uploading {new_filename} to {target_label}...")
                try:
                    if used_mtproto:
                        mtproto = mtproto_client.get_mtproto_client(context)

                        # FAST UPLOAD
                        input_file = await fast_upload(mtproto, tmp_path, progress_callback=upload_progress)

                        await mtproto.send_file(
                            target["chat_id"],
                            input_file,
                            caption=final_caption,
                            attributes=[DocumentAttributeFilename(new_filename)],
                            reply_to=target["topic_id"] or None,
                            force_document=True,
                            parse_mode="html"
                        )
                        print()
                    else:
                        with open(tmp_path, "rb") as f:
                            await context.bot.send_document(
                                chat_id=target["chat_id"],
                                message_thread_id=target["topic_id"] or None,
                                document=InputFile(f, filename=new_filename),
                                caption=final_caption,
                                parse_mode=ParseMode.HTML,
                                read_timeout=600,
                                write_timeout=600,
                                connect_timeout=600
                            )
                    sent_count += 1
                    print(f"[{time.strftime('%H:%M:%S')}] ✅ Upload complete.")
                except Exception as e:
                    logger.error(f"Failed to post rebranded PDF to {target_label}: {e}")
                    failed.append(target_label)
    finally:
        _release_ticket_if_needed()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    if sent_count > 0:
        _recently_processed_files.append(file_unique_id)

    if failed:
        for owner_id in config.OWNER_IDS:
            try:
                await context.bot.send_message(
                    owner_id,
                    f"⚠️ Rebranded '{new_filename}' but failed to post to: {', '.join(failed)}",
                )
            except Exception:
                pass



async def _download_zip_source(
    context, chat_id, message_id, file_id, file_unique_id,
    tmp_dir, control=None, progress_callback=None
):
    """Download a ZIP with Bot API and MTProto large-file fallback."""
    tmp_path = os.path.join(tmp_dir, f"src_{file_unique_id}.zip")

    try:
        tg_file = await context.bot.get_file(
            file_id, read_timeout=600, connect_timeout=600
        )
        await tg_file.download_to_drive(custom_path=tmp_path)
        return tmp_path, False

    except BadRequest as exc:
        mtproto = mtproto_client.get_mtproto_client(context)
        if mtproto is None:
            raise RuntimeError(
                "This ZIP exceeds the Bot API download limit and "
                "MTProto large-file support is not configured."
            ) from exc

        try:
            telethon_msg = await mtproto.get_messages(chat_id, ids=message_id)
            if not telethon_msg or not telethon_msg.media:
                raise RuntimeError("Could not fetch the ZIP through MTProto.")

            await fast_download(
                mtproto,
                telethon_msg.media,
                tmp_path,
                progress_callback=progress_callback,
                control=control,
            )
            return tmp_path, True
        except Exception as exc2:
            raise RuntimeError(f"Couldn't download this large ZIP: {exc2}") from exc2

    except Exception as exc:
        raise RuntimeError(f"Couldn't download this ZIP: {exc}") from exc


async def _download_and_prepare_zip_pick(
    context, pending, control=None, progress_callback=None
):
    """Prepare a deferred DM ZIP after its destination topic is selected."""
    tmp_dir = tempfile.mkdtemp(prefix="rebrand_zip_")
    try:
        tmp_path, used_mtproto = await _download_zip_source(
            context,
            pending["source_chat_id"],
            pending["source_message_id"],
            pending["file_id"],
            pending["file_unique_id"],
            tmp_dir,
            control=control,
            progress_callback=progress_callback,
            mtproto_peer_id=context.bot.id,
        )
    except BaseException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    brand_handle = pending["brand_handle"]
    brand = db.get_rebrand_brand() or {}
    base_caption = _build_clean_caption(brand_handle, "Study Material")
    extra_notes = _build_extra_notes_block(brand)

    final_caption = _make_html_safe(
        base_caption.strip()
        + extra_notes
        + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n'
          f'💎 <a href="{pending["brand_link"]}">'
          f'<b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
    )

    pending["kind"] = "zip"
    pending["tmp_paths"] = [tmp_path]
    pending["tmp_dir"] = tmp_dir
    pending["new_caption"] = final_caption
    pending["mtproto_caption"] = final_caption
    pending["used_mtproto"] = used_mtproto


async def handle_incoming_zip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Rebrand ZIP documents in watched source topics or authorized DMs."""
    from app.rebrand.integration import uploads_enabled

    if not uploads_enabled():
        return

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if not message or not message.document or not chat:
        return

    is_dm = chat.type == "private"
    thread_id = message.message_thread_id

    if is_dm:
        if not user or not (_is_owner(user.id) or db.is_rebrand_dm_sender(user.id)):
            return
    elif not db.is_rebrand_source(chat.id, thread_id):
        return

    file_unique_id = message.document.file_unique_id
    if file_unique_id in _recently_processed_files:
        logger.info("Duplicate ZIP detected (%s); skipping.", file_unique_id)
        return

    brand = db.get_rebrand_brand()
    if not brand or not brand.get("brand_handle"):
        if not is_dm:
            await message.reply_text(
                "⚠️ A ZIP arrived here but no brand is configured. Run /rebrandbrand first."
            )
        return

    targets = db.get_rebrand_targets()
    if not targets:
        if not is_dm:
            await message.reply_text(
                "⚠️ A ZIP arrived here but no targets are configured. Run /rebrandtarget first."
            )
        return

    brand_handle, brand_link = brand["brand_handle"], brand["brand_link"]
    original_filename = message.document.file_name or "archive.zip"
    if not original_filename.lower().endswith(".zip"):
        original_filename += ".zip"
    new_filename = _clean_filename(original_filename, brand_handle)
    if not new_filename.lower().endswith(".zip"):
        new_filename += ".zip"

    if is_dm:
        _recently_processed_files.append(file_unique_id)
        pick_id = _stash_pending_pick(
            kind="zip_pending_download",
            tmp_paths=[],
            new_filename=new_filename,
            new_caption=None,
            mtproto_caption=None,
            used_mtproto=False,
            chat_id=chat.id,
            message_ids=[message.message_id],
            brand_handle=brand_handle,
            brand_link=brand_link,
        )
        pending = _pending_dm_picks[pick_id]
        pending["source_chat_id"] = chat.id
        pending["source_message_id"] = message.message_id
        pending["file_id"] = message.document.file_id
        pending["file_unique_id"] = file_unique_id
        pending["original_caption"] = message.caption_html or ""
        _enqueue_for_dm_batch(context, user.id, chat.id, pick_id)
        return

    ticket = await _take_ticket()
    sent_count = 0
    failed = []

    base_caption = _build_clean_caption(brand_handle, "PDF Notes")
    try:
        book_info = await _generate_ai_caption(
            new_filename, "", book_info=True
        )
    except Exception:
        logger.warning("ZIP Book Info generation failed.", exc_info=True)
        book_info = ""

    if book_info:
        base_caption += (
            "\n\n📚 <b>Book Info</b>\n"
            "<blockquote>" + html.escape(book_info.strip()) + "</blockquote>"
        )

    base_caption += await _build_expandable_book_caption(new_filename)
    extra_notes = _build_extra_notes_block(brand)
    final_caption = _make_html_safe(
        base_caption.strip()
        + extra_notes
        + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n'
          f'💎 <a href="{brand_link}">'
          f'<b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
    )

    try:
        await _wait_for_turn(ticket)
        async with _send_lock:
            for target in targets:
                label = target.get("topic_name") or f"topic {target['topic_id']}"
                try:
                    await context.bot.copy_message(
                        chat_id=target["chat_id"],
                        from_chat_id=chat.id,
                        message_id=message.message_id,
                        message_thread_id=target.get("topic_id") or None,
                        caption=final_caption,
                        parse_mode=ParseMode.HTML,
                        read_timeout=30,
                        write_timeout=30,
                        connect_timeout=15,
                        pool_timeout=15,
                    )
                    sent_count += 1
                except Exception:
                    logger.exception("ZIP direct-copy failed for %s", label)
                    failed.append(label)
    except Exception as exc:
        logger.exception("ZIP direct-copy failed.")
        try:
            await message.reply_text(f"⚠️ ZIP copy failed: {str(exc)[:350]}")
        except Exception:
            pass
    finally:
        try:
            await _wait_for_turn(ticket)
        finally:
            await _release_turn()

    if sent_count:
        _recently_processed_files.append(file_unique_id)

    if failed:
        for owner_id in config.OWNER_IDS:
            try:
                await context.bot.send_message(
                    owner_id,
                    f"⚠️ Rebranded '{new_filename}' but failed to post to: {', '.join(failed)}",
                )
            except Exception:
                pass


# ----------------------------------------------------------------------
# DM BULK & SINGLE TOPIC PICKER CALLBACKS
# ----------------------------------------------------------------------

async def _download_and_prepare_pdf_pick(context: ContextTypes.DEFAULT_TYPE, pending: dict, control=None, progress_callback=None):
    """Deferred counterpart of what handle_incoming_pdf used to do inline
    before the ask-first flow existed: downloads the PDF (Bot API, falling
    back to fast MTProto for files >20MB — see _download_pdf_source),
    generates the AI caption, and builds the final rebranded caption —
    all AFTER the owner/sender has already picked a target topic, rather
    than before showing them the picker at all.

    Mutates `pending` in place: fills in tmp_paths/tmp_dir/new_caption/
    mtproto_caption/used_mtproto and flips kind back to "pdf" so the rest
    of _execute_upload (and anything else that inspects pending["kind"])
    behaves exactly as it did for the old eager-download flow. Any
    caller of this must have already removed `pending` from
    _pending_dm_picks (or otherwise be its sole owner) — this does not
    re-stash it under a new pick_id, it just fills in the SAME dict.

    Raises RuntimeError on download failure — caller (rebrand_pick_target_
    callback / rebrand_batch_pick_callback) is expected to catch this,
    show the error, and NOT proceed to try uploading a pending dict that
    was never actually downloaded."""
    tmp_dir = tempfile.mkdtemp(prefix="rebrand_")
    try:
        tmp_path, used_mtproto = await _download_pdf_source(
            context,
            pending["source_chat_id"],
            pending["source_message_id"],
            pending["file_id"],
            pending["file_unique_id"],
            tmp_dir,
            control=control,
            progress_callback=progress_callback,
            mtproto_peer_id=context.bot.id,
            source_filename=pending.get("source_filename"),
            source_file_size=pending.get("source_file_size"),
            source_sender_id=pending.get("source_sender_id"),
            source_message_date=pending.get("source_message_date"),
        )
    except BaseException:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    brand_handle = pending["brand_handle"]
    original_caption = pending.get("original_caption") or ""
    downloaded_size = os.path.getsize(tmp_path)

    # Every PDF now gets the full branded caption regardless of size —
    # see the matching change in handle_incoming_pdf above for why
    # _NO_CAPTION_MAX_BYTES is no longer consulted here.
    # Fresh brand-only caption every time — see _build_clean_caption's
    # docstring. original_caption still informs the AI describer below
    # as a filename/context hint only, never reused verbatim.
    base_caption = _build_clean_caption(brand_handle, "PDF Notes")

    # BOOK_INFO_FROM_FILENAME_V2: metadata is derived from the filename only.
    try:
        book_info = await _generate_ai_caption(
            pending.get("new_filename") or pending.get("original_filename") or "",
            "", book_info=True
        )
    except Exception:
        logger.warning("Filename Book Info generation failed.", exc_info=True)
        book_info = ""

    if book_info:
        base_caption += "\n\n📚 <b>Book Info</b>\n" + "<blockquote>" + html.escape(book_info.strip()) + "</blockquote>"

    base_caption += await _build_expandable_book_caption(pending.get("new_filename") or pending.get("original_filename") or "")
    brand = db.get_rebrand_brand() or {}
    extra_notes = _build_extra_notes_block(brand)
    # NOTE: caption <a href> must stay https://t.me/..., not the tg://
    # form — tg:// links aren't linkified inside caption text, only
    # inside inline keyboard button URLs (see _execute_upload's button
    # construction, which correctly keeps using _make_tg_deep_link()).
    final_caption = _make_html_safe(
        base_caption.strip() + extra_notes
        + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n💎 <a href="{pending["brand_link"]}"><b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
    )

    pending["kind"] = "pdf"
    pending["tmp_paths"] = [tmp_path]
    pending["tmp_dir"] = tmp_dir
    pending["new_caption"] = final_caption
    pending["mtproto_caption"] = final_caption
    pending["used_mtproto"] = used_mtproto



async def _execute_upload(context: ContextTypes.DEFAULT_TYPE, pending: dict, target_chat_id: int, target_topic_id: int):
    """Execute one queued upload with DM progress and safe controls."""
    job_id = uuid.uuid4().hex[:10]
    owner_chat_id = pending.get("chat_id")

    job = {
        "id": job_id,
        "chat_id": owner_chat_id,
        "status_message_id": None,
        "resume_event": asyncio.Event(),
        "cancelled": False,
        "paused": False,
        "status_lock": asyncio.Lock(),
        "last_status_edit": 0.0,
        "last_progress_schedule": 0.0,
        "progress": None,
    }
    job["resume_event"].set()
    _active_transfer_jobs[job_id] = job

    async def stage(text):
        await _transfer_checkpoint(job)
        await _transfer_status(context, job, text, force=True)

    try:
        if owner_chat_id:
            try:
                status = await context.bot.send_message(
                    chat_id=owner_chat_id,
                    text="⏳ Preparing transfer…",
                    reply_markup=_transfer_keyboard(job_id),
                )
                job["status_message_id"] = status.message_id
            except Exception:
                logger.warning(
                    "Could not create transfer status DM.", exc_info=True
                )

        if pending["kind"] == "zip_pending_download" and pending.get("transfer_mode", "copy") == "upload":
            await stage("📥 Downloading ZIP for upload…")
            await _download_and_prepare_zip_pick(
                context, pending, control=job,
                progress_callback=_transfer_progress_callback(context, job, "download"),
            )

        if pending["kind"] == "zip_pending_download":
            await stage("📦 Preparing ZIP branding…")
            brand_handle = pending["brand_handle"]
            brand = db.get_rebrand_brand() or {}

            base_caption = _build_clean_caption(brand_handle, "PDF Notes")
            try:
                book_info = await _generate_ai_caption(
                    pending.get("new_filename", "archive.zip"),
                    "",
                    book_info=True,
                )
            except Exception:
                logger.warning("ZIP Book Info generation failed.", exc_info=True)
                book_info = ""

            if book_info:
                base_caption += (
                    "\n\n📚 <b>Book Info</b>\n"
                    "<blockquote>" + html.escape(book_info.strip()) + "</blockquote>"
                )

            base_caption += await _build_expandable_book_caption(pending.get("new_filename", "archive.zip"))
            extra_notes = _build_extra_notes_block(brand)
            final_caption = _make_html_safe(
                base_caption.strip()
                + extra_notes
                + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n'
                  f'💎 <a href="{pending["brand_link"]}">'
                  f'<b>{html.escape(brand_handle)}</b></a> · Tap to join 🚀'
            )

            pending["new_caption"] = final_caption
            pending["mtproto_caption"] = final_caption

            await stage("📨 Copying ZIP directly on Telegram…")
            await context.bot.copy_message(
                chat_id=target_chat_id,
                from_chat_id=pending["source_chat_id"],
                message_id=pending["source_message_id"],
                message_thread_id=target_topic_id or None,
                caption=_make_html_safe(_final_caption(pending)),
                parse_mode=ParseMode.HTML,
                read_timeout=30,
                write_timeout=30,
                connect_timeout=15,
                pool_timeout=15,
            )
            pending["kind"] = "zip_server_copied"
            pending["tmp_paths"] = []
            pending["tmp_dir"] = ""

        # PDF_SERVER_SIDE_COPY_V2
        # Copy the original Telegram message without downloading its PDF.
        if pending["kind"] == "pdf_pending_download" and pending.get("transfer_mode", "copy") != "upload":
            await stage("📚 Preparing PDF caption…")

            filename = (
                pending.get("new_filename")
                or pending.get("original_filename")
                or "document.pdf"
            )
            brand_handle = pending["brand_handle"]

            base_caption = _build_clean_caption(
                brand_handle, "PDF Notes"
            )

            try:
                book_info = await _generate_ai_caption(
                    filename, "", book_info=True
                )
            except Exception:
                logger.warning(
                    "Filename Book Info generation failed.",
                    exc_info=True,
                )
                book_info = ""

            if book_info:
                base_caption += (
                    "\n\n📚 <b>Book Info</b>\n"
                    "<blockquote>"
                    + html.escape(book_info.strip())
                    + "</blockquote>"
                )

            base_caption += await _build_expandable_book_caption(filename)
            brand = db.get_rebrand_brand() or {}
            extra_notes = _build_extra_notes_block(brand)
            final_caption = _make_html_safe(
                base_caption.strip()
                + extra_notes
                + f'\n\n┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈\n'
                  f'💎 <a href="{pending["brand_link"]}">'
                  f'<b>{html.escape(brand_handle)}</b></a>'
                  f' · Tap to join 🚀'
            )

            await stage("📨 Copying PDF directly on Telegram…")

            try:
                await context.bot.copy_message(
                    chat_id=target_chat_id,
                    from_chat_id=pending["source_chat_id"],
                    message_id=pending["source_message_id"],
                    message_thread_id=target_topic_id,
                    caption=final_caption or None,
                    parse_mode=ParseMode.HTML if final_caption else None,
                    read_timeout=30,
                    write_timeout=30,
                    connect_timeout=15,
                    pool_timeout=15,
                )

            except Exception as copy_error:
                # A network timeout can happen after Telegram accepted
                # the copy. Never blindly upload again in that case.
                from telegram.error import NetworkError, TimedOut

                if isinstance(copy_error, (NetworkError, TimedOut)):
                    logger.exception(
                        "PDF server-side copy outcome may be ambiguous."
                    )
                    raise RuntimeError(
                        "Telegram copy result is uncertain. "
                        "Check the destination topic before retrying; "
                        "automatic fallback was skipped to prevent duplicates."
                    ) from copy_error

                # Definite Telegram/API rejection: use the existing
                # download-and-upload pipeline as a fallback.
                logger.warning(
                    "Telegram server-side copy rejected; "
                    "falling back to the existing PDF pipeline.",
                    exc_info=True,
                )
                await stage("📥 Copy unavailable; downloading PDF fallback…")
                await _download_and_prepare_pdf_pick(
                    context,
                    pending,
                    control=job,
                    progress_callback=_transfer_progress_callback(
                        context, job, "download"
                    ),
                )
            else:
                pending["kind"] = "pdf_server_copied"
                pending["tmp_paths"] = []
                pending["tmp_dir"] = ""
                pending["new_caption"] = final_caption
                pending["mtproto_caption"] = final_caption
                logger.info(
                    "PDF copied server-side to chat=%s topic=%s",
                    target_chat_id,
                    target_topic_id,
                )
        if pending["kind"] == "pdf_pending_download":
            await stage("📥 Downloading source PDF…")
            await _download_and_prepare_pdf_pick(
                context,
                pending,
                control=job,
                progress_callback=_transfer_progress_callback(
                    context, job, "download"
                ),
            )

        await _transfer_checkpoint(job)

        tmp_paths = pending["tmp_paths"]
        tmp_path = tmp_paths[0] if tmp_paths else None

        new_caption = _make_html_safe(
            _final_caption(pending, is_mtproto=False)
        )
        mtproto_caption = _make_html_safe(
            _final_caption(pending, is_mtproto=True)
        )

        deep_link = _make_tg_deep_link(pending["brand_link"])
        button_markup = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                f"✨ Join {pending['brand_handle']} ✨",
                url=deep_link,
            )],
        ])

        if pending["kind"] == "pdf":
            new_filename = pending["new_filename"]

            if pending["used_mtproto"]:
                mtproto = mtproto_client.get_mtproto_client(context)
                if mtproto is None:
                    raise RuntimeError("MTProto client is unavailable.")

                await stage("📤 Uploading PDF chunks…")
                input_file = await fast_upload(
                    mtproto,
                    tmp_path,
                    progress_callback=_transfer_progress_callback(
                        context, job, "upload"
                    ),
                    control=job,
                )

                await _transfer_checkpoint(job)

                # Do not retry final sends automatically: a timeout may
                # occur after Telegram has already accepted the file.
                await stage("📨 Sending uploaded PDF to destination…")
                # TEMP: ELISHA PRODUCTION SEND CHECK
                try:
                    me = await mtproto.get_me()
                    entity = await mtproto.get_entity(target_chat_id)
                    print("\n===== ELISHA PRODUCTION SEND CHECK =====", flush=True)
                    print("SESSION ID:", me.id, flush=True)
                    print("IS BOT:", me.bot, flush=True)
                    print("TARGET ID:", entity.id, flush=True)
                    print("TARGET TYPE:", type(entity).__name__, flush=True)
                    print("TARGET TITLE:", getattr(entity, "title", None), flush=True)
                    print("IS SUPERGROUP:", getattr(entity, "megagroup", None), flush=True)
                    print("IS BROADCAST:", getattr(entity, "broadcast", None), flush=True)
                    try:
                        permissions = await mtproto.get_permissions(entity, me)
                        print("IS ADMIN:", getattr(permissions, "is_admin", None), flush=True)
                    except Exception as perm_error:
                        print("PERMISSION CHECK ERROR:", repr(perm_error), flush=True)
                    print("TARGET CHAT ID:", target_chat_id, flush=True)
                    print("TOPIC ID:", target_topic_id, flush=True)
                    print("========================================", flush=True)
                except Exception as diag_error:
                    print("PRODUCTION DIAGNOSTIC ERROR:", repr(diag_error), flush=True)

                await mtproto.send_file(
                    target_chat_id,
                    input_file,
                    caption=mtproto_caption or None,
                    attributes=[DocumentAttributeFilename(new_filename)],
                    reply_to=target_topic_id,
                    force_document=True,
                    parse_mode="html",
                )

            else:
                await stage("📤 Sending PDF via Telegram Bot API…")
                with open(tmp_path, "rb") as f:
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        message_thread_id=target_topic_id,
                        document=InputFile(f, filename=new_filename),
                        caption=new_caption or None,
                        parse_mode=ParseMode.HTML if new_caption else None,
                        read_timeout=600,
                        write_timeout=600,
                        connect_timeout=600,
                    )

        elif pending["kind"] == "zip":
            new_filename = pending["new_filename"]
            if pending["used_mtproto"]:
                mtproto = mtproto_client.get_mtproto_client(context)
                if mtproto is None:
                    raise RuntimeError("MTProto client is unavailable.")
                await stage("📤 Uploading ZIP via MTProto…")
                input_file = await fast_upload(
                    mtproto,
                    tmp_path,
                    progress_callback=_transfer_progress_callback(
                        context, job, "upload"
                    ),
                    control=job,
                )
                await _transfer_checkpoint(job)
                await mtproto.send_file(
                    target_chat_id,
                    input_file,
                    caption=mtproto_caption or None,
                    attributes=[DocumentAttributeFilename(new_filename)],
                    reply_to=target_topic_id,
                    force_document=True,
                    parse_mode="html",
                )
            else:
                await stage("📤 Sending ZIP via Telegram Bot API…")
                with open(tmp_path, "rb") as f:
                    await context.bot.send_document(
                        chat_id=target_chat_id,
                        message_thread_id=target_topic_id,
                        document=InputFile(f, filename=new_filename),
                        caption=new_caption or None,
                        parse_mode=ParseMode.HTML if new_caption else None,
                        read_timeout=600,
                        write_timeout=600,
                        connect_timeout=600,
                    )

        elif pending["kind"] in ("pdf_server_copied", "zip_server_copied", "photo_server_copied"):
            pass  # Already copied by Telegram; do not send again.

        elif pending["kind"] == "photo" and pending.get("transfer_mode", "copy") == "copy":
            await stage("📨 Copying photo directly on Telegram…")
            await context.bot.copy_message(
                chat_id=target_chat_id,
                from_chat_id=pending["source_chat_id"],
                message_id=pending["source_message_id"],
                message_thread_id=target_topic_id or None,
                caption=new_caption or None,
                parse_mode=ParseMode.HTML if new_caption else None,
                reply_markup=button_markup,
                read_timeout=30, write_timeout=30,
                connect_timeout=15, pool_timeout=15,
            )
            pending["kind"] = "photo_server_copied"

        elif pending["kind"] == "photo":
            await stage("📤 Sending photo…")
            with open(tmp_path, "rb") as f:
                await context.bot.send_photo(
                    chat_id=target_chat_id,
                    message_thread_id=target_topic_id,
                    photo=InputFile(f),
                    caption=new_caption or None,
                    parse_mode=ParseMode.HTML if new_caption else None,
                    reply_markup=button_markup,
                    read_timeout=600,
                    write_timeout=600,
                    connect_timeout=600,
                )

        elif pending["kind"] == "album":
            await stage("📤 Sending photo album…")
            files = [open(path, "rb") for path in tmp_paths]
            try:
                media_group = []
                for i, f in enumerate(files):
                    media_group.append(InputMediaPhoto(
                        media=f,
                        caption=mtproto_caption if i == 0 else None,
                        parse_mode=ParseMode.HTML if i == 0 else None,
                    ))

                await context.bot.send_media_group(
                    chat_id=target_chat_id,
                    message_thread_id=target_topic_id,
                    media=media_group,
                    read_timeout=600,
                    write_timeout=600,
                    connect_timeout=600,
                )
            finally:
                for f in files:
                    f.close()

        else:
            raise RuntimeError(
                f"Unsupported upload type: {pending.get('kind')}"
            )

        await _transfer_status(
            context, job, "✅ Transfer completed successfully.", force=True
        )

    except TransferCancelled:
        await _transfer_status(
            context,
            job,
            "❌ Transfer cancelled. Temporary files will be cleaned up.",
            force=True,
        )
        raise

    except Exception as exc:
        logger.exception("Rebrand transfer failed.")
        await _transfer_status(
            context,
            job,
            f"⚠️ Transfer failed: {str(exc)[:500]}\n"
            "If the final send timed out, check the destination before retrying.",
            force=True,
        )
        raise

    finally:
        shutil.rmtree(pending.get("tmp_dir", ""), ignore_errors=True)
        _active_transfer_jobs.pop(job_id, None)


async def rebrand_transfer_control_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    user = update.effective_user

    try:
        _, action, job_id = query.data.split(":", 2)
    except ValueError:
        await query.answer("Invalid transfer control.", show_alert=True)
        return

    job = _active_transfer_jobs.get(job_id)
    if not job:
        await query.answer("This transfer is no longer active.", show_alert=True)
        return

    if user.id != job.get("chat_id") and not _is_owner(user.id):
        await query.answer("This isn't your transfer.", show_alert=True)
        return

    if action == "pause":
        job["paused"] = True
        job["resume_event"].clear()
        await query.answer("Pausing at the next safe checkpoint.")
        await _transfer_status(
            context, job, "⏸️ Transfer paused at a safe checkpoint.", force=True
        )

    elif action == "resume":
        job["paused"] = False
        job["resume_event"].set()
        await query.answer("Transfer resumed.")
        await _transfer_status(
            context, job, "▶️ Transfer resumed.", force=True
        )

    elif action == "cancel":
        job["cancelled"] = True
        job["resume_event"].set()
        await query.answer("Cancellation requested.")
        await _transfer_status(
            context,
            job,
            "❌ Cancellation requested; waiting for a safe checkpoint.",
            force=True,
        )

    else:
        await query.answer("Unknown control.", show_alert=True)


async def rebrand_pick_target_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback for a SINGLE file upload"""
    query = update.callback_query
    user = update.effective_user

    _, pick_id, target_chat_id_str, target_topic_id_str = query.data.split(":")
    
    pending = _pending_dm_picks.pop(pick_id, None)

    if pending is None:
        await query.answer("This picker expired or was already used.", show_alert=True)
        return

    if user.id != pending["chat_id"] and not _is_owner(user.id):
        _pending_dm_picks[pick_id] = pending 
        await query.answer("This isn't your file to route.", show_alert=True)
        return

    await query.answer("Queued for sending...")
    target_chat_id, target_topic_id = int(target_chat_id_str), int(target_topic_id_str)
    target_topic_id = target_topic_id or None  

    targets = db.get_rebrand_targets()
    target_label = next(
        (t["topic_name"] or f"topic {t['topic_id']}" for t in targets
         if t["chat_id"] == target_chat_id and t["topic_id"] == target_topic_id),
        f"topic {target_topic_id}",
    )
    
    try:
        async with _send_lock:
            print(f"\n[{time.strftime('%H:%M:%S')}] 🚀 Executing DM Upload for {pending['kind']} to {target_label}...")
            await _execute_upload(context, pending, target_chat_id, target_topic_id)
            print(f"[{time.strftime('%H:%M:%S')}] ✅ Upload complete.")
            
        await query.edit_message_text(f"✅ Sent to {target_label}.")

        if _is_owner(user.id):
            for mid in pending["message_ids"]:
                try: await context.bot.delete_message(pending["chat_id"], mid)
                except Exception: pass
                
    except Exception as e:
        logger.error(f"Failed to post DM-picked file to chat {target_chat_id}: {e}")
        await query.edit_message_text(f"⚠️ Couldn't send it there: {e}")

async def rebrand_pick_method_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    _, pick_id, mode = query.data.split(":")
    pending = _pending_dm_picks.get(pick_id)
    if not pending:
        return await query.answer("This picker expired.", show_alert=True)
    if user.id != pending["chat_id"] and not _is_owner(user.id):
        return await query.answer("This isn't your file to route.", show_alert=True)
    if mode not in ("copy", "upload"):
        return await query.answer("Unknown transfer method.", show_alert=True)
    pending["transfer_mode"] = mode
    targets = db.get_rebrand_targets()
    await query.answer()
    await query.edit_message_text(
        "📍 Choose the destination topic for this file:",
        reply_markup=_pick_target_keyboard(pick_id, targets),
    )


async def rebrand_batch_method_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    _, batch_id, mode = query.data.split(":")
    pick_ids = _pending_dm_batches.get(batch_id)
    if not pick_ids:
        return await query.answer("This batch expired.", show_alert=True)
    valid = [ _pending_dm_picks[pid] for pid in pick_ids if pid in _pending_dm_picks ]
    if not valid:
        _pending_dm_batches.pop(batch_id, None)
        return await query.answer("This batch expired.", show_alert=True)
    if user.id != valid[0]["chat_id"] and not _is_owner(user.id):
        return await query.answer("This isn't your batch.", show_alert=True)
    if mode not in ("copy", "upload"):
        return await query.answer("Unknown transfer method.", show_alert=True)
    for pending in valid:
        if pending.get("kind") in ("pdf", "pdf_pending_download", "zip", "zip_pending_download", "photo"):
            pending["transfer_mode"] = mode
    targets = db.get_rebrand_targets()
    await query.answer()
    await query.edit_message_text(
        f"📍 <b>Which topic should ALL {len(pick_ids)} files go to?</b>\n\n"
        f"💡 <i>Send any custom text now before picking the topic.</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=_pick_batch_target_keyboard(batch_id, targets),
    )


async def rebrand_batch_mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback when user selects 'All in ONE Topic' or 'Different Topics' for a bulk forward."""
    query = update.callback_query
    action, batch_id = query.data.split(":")[1:3]
    
    pick_ids = _pending_dm_batches.get(batch_id)
    if not pick_ids:
        return await query.answer("This bulk batch expired.", show_alert=True)
        
    if action == "cancel":
        _pending_dm_batches.pop(batch_id, None)
        for pid in pick_ids:
            pending = _pending_dm_picks.pop(pid, None)
            if pending: shutil.rmtree(pending["tmp_dir"], ignore_errors=True)
        await query.answer("Cancelled bulk upload.")
        await query.edit_message_text("❌ Bulk upload cancelled.")
        
    elif action == "diff":
        _pending_dm_batches.pop(batch_id, None)
        await query.answer()
        await query.edit_message_text("🔀 Okay, asking individually...")
        targets = db.get_rebrand_targets()
        
        for pid in pick_ids:
            pending = _pending_dm_picks.get(pid)
            if not pending: continue
            
            if pending["kind"] in ("pdf", "zip", "zip_pending_download", "zip_server_copied"):
                icon = "📦" if "zip" in pending["kind"] else "📄"
                msg = f"{icon} Got it — \"{pending['new_filename']}\". Which topic should this go to?\n💡 Send text now (before picking) to add it above the branding."
            elif pending["kind"] == "photo":
                msg = "🖼️ Got it — which topic should this poster go to?\n💡 Send text now (before picking) to add it above the branding."
            else:
                msg = f"🖼️ Got an album of {len(pending['tmp_paths'])} photos! Which topic should this go to?\n💡 Send text now (before picking) to add it above the branding."
                
            supported = pending["kind"] in ("pdf", "pdf_pending_download", "zip", "zip_pending_download", "photo")
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=("Choose transfer method, then select the destination topic.\n"
                      "💡 Send text now before picking to add it above the branding.") if supported else msg,
                reply_markup=_pick_method_keyboard(pid) if supported else _pick_target_keyboard(pid, targets),
            )
            
    elif action == "same":
        await query.answer()
        targets = db.get_rebrand_targets()
        await query.edit_message_text(
            f"📍 <b>Choose transfer method for all {len(pick_ids)} files</b>\n\n"
            f"💡 <i>Albums will keep their existing upload flow. Next, choose one destination topic for the batch.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=_pick_batch_method_keyboard(batch_id)
        )

async def rebrand_batch_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Callback when user actually picks the target topic for the entire batch."""
    query = update.callback_query
    user = update.effective_user
    
    if query.data.startswith("rbbatchpickcancel:"):
        batch_id = query.data.split(":")[1]
        pick_ids = _pending_dm_batches.pop(batch_id, [])
        for pid in pick_ids:
            pending = _pending_dm_picks.pop(pid, None)
            if pending: shutil.rmtree(pending["tmp_dir"], ignore_errors=True)
        await query.answer("Cancelled bulk upload.")
        await query.edit_message_text("❌ Cancelled bulk upload.")
        return

    _, batch_id, target_chat_id_str, target_topic_id_str = query.data.split(":")
    pick_ids = _pending_dm_batches.pop(batch_id, None)
    
    if not pick_ids:
        return await query.answer("This batch expired or was already sent.", show_alert=True)
        
    await query.answer("Queued for bulk sending...")
    target_chat_id, target_topic_id = int(target_chat_id_str), int(target_topic_id_str)
    target_topic_id = target_topic_id or None
    
    targets = db.get_rebrand_targets()
    target_label = next(
        (t["topic_name"] or f"topic {t['topic_id']}" for t in targets
         if t["chat_id"] == target_chat_id and t["topic_id"] == target_topic_id),
        f"topic {target_topic_id}",
    )
    
    await query.edit_message_text(f"🚀 Processing bulk upload of {len(pick_ids)} files to {target_label}...")
    
    sent_count = 0
    try:
        async with _send_lock:
            for i, pid in enumerate(pick_ids, 1):
                pending = _pending_dm_picks.pop(pid, None)
                if not pending: continue
                
                print(f"\n[{time.strftime('%H:%M:%S')}] 🚀 Bulk Upload {i}/{len(pick_ids)}: Routing to {target_label}...")
                try: await query.edit_message_text(f"🚀 Uploading {i}/{len(pick_ids)} to {target_label}...")
                except Exception: pass
                
                await _execute_upload(context, pending, target_chat_id, target_topic_id)
                
                if _is_owner(user.id):
                    for mid in pending["message_ids"]:
                        try: await context.bot.delete_message(pending["chat_id"], mid)
                        except Exception: pass
                
                sent_count += 1
                print(f"[{time.strftime('%H:%M:%S')}] ✅ Item {i} Complete.")
                
        await query.edit_message_text(f"✅ Successfully sent all {sent_count} files/albums in perfect sequence to {target_label}!")
    except Exception as e:
        logger.error(f"Bulk upload failed halfway: {e}")
        await query.edit_message_text(f"⚠️ Bulk upload stopped due to an error: {e}")

async def rebrand_pick_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user

    pick_id = query.data.split(":", 1)[1]
    pending = _pending_dm_picks.pop(pick_id, None)

    if pending is None:
        await query.answer("Already handled.", show_alert=True)
        return

    if user.id != pending["chat_id"] and not _is_owner(user.id):
        _pending_dm_picks[pick_id] = pending
        await query.answer("This isn't your file to cancel.", show_alert=True)
        return

    shutil.rmtree(pending["tmp_dir"], ignore_errors=True)
    await query.answer("Cancelled.")
    await query.edit_message_text("❌ Cancelled — nothing was sent.")


# ----------------------------------------------------------------------
# DM SENDER ALLOWLIST — simple owner-managed add/remove by numeric user ID
#
# Annie's own /allowrebrand is a tap-a-name-from-a-list picker, but that
# depends on Annie's whole-bot member-tracking tables (chat_settings /
# user_stats — see db.get_known_chats/get_chat_members), which are
# populated by broad, unrelated features this standalone bot doesn't
# have. Rather than port that whole tracking system just to reuse one
# picker UI, this is a plain "owner adds/removes a user ID by hand"
# flow — simpler, and this bot has no other use for member tracking
# anyway.
# ----------------------------------------------------------------------

async def allow_rebrand_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    if not context.args:
        return await update.effective_message.reply_text(
            "Usage: /allowrebrand <user_id>\n\n"
            "Find someone's numeric user ID by forwarding one of their "
            "messages to @userinfobot, or asking them to send you the "
            "output of @userinfobot's /start in their own DM."
        )

    try:
        target_id = int(context.args[0])
    except ValueError:
        return await update.effective_message.reply_text("⚠️ That doesn't look like a numeric user ID.")

    if db.is_rebrand_dm_sender(target_id):
        return await update.effective_message.reply_text("ℹ️ That user is already allowed to DM PDFs/photos for rebranding.")

    db.add_rebrand_dm_sender(target_id, first_name=None, username=None, added_by=user.id)
    await update.effective_message.reply_text(
        f"✅ <code>{target_id}</code> can now DM this bot a PDF/photo to rebrand.",
        parse_mode=ParseMode.HTML,
    )


async def revoke_rebrand_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    senders = db.get_rebrand_dm_senders()
    if not senders:
        return await update.effective_message.reply_text("Nobody's currently allowed to DM PDFs/photos for rebranding.")

    if context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            return await update.effective_message.reply_text("⚠️ That doesn't look like a numeric user ID.")
        if db.remove_rebrand_dm_sender(target_id):
            return await update.effective_message.reply_text(f"➖ <code>{target_id}</code> removed.", parse_mode=ParseMode.HTML)
        return await update.effective_message.reply_text("ℹ️ That user wasn't on the list.")

    lines = ["👥 <b>Allowed to DM PDFs/photos for rebranding</b>\n"]
    for s in senders:
        lines.append(f"• <code>{s['user_id']}</code>")
    lines.append("\nRun /revokerebrand &lt;user_id&gt; or tap below to remove one.")

    buttons = [
        [InlineKeyboardButton(f"❌ Remove {s['user_id']}", callback_data=f"rbrevoke:{s['user_id']}")]
        for s in senders
    ]
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(buttons)
    )


async def rebrand_revoke_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not user or not _is_owner(user.id):
        return

    target_user_id = int(query.data.split(":", 1)[1])
    db.remove_rebrand_dm_sender(target_user_id)
    await query.answer("Removed.")

    senders = db.get_rebrand_dm_senders()
    if not senders:
        await query.edit_message_text("Nobody's currently allowed to DM PDFs/photos for rebranding.")
        return

    lines = ["👥 <b>Allowed to DM PDFs/photos for rebranding</b>\n"]
    for s in senders:
        lines.append(f"• <code>{s['user_id']}</code>")
    buttons = [
        [InlineKeyboardButton(f"❌ Remove {s['user_id']}", callback_data=f"rbrevoke:{s['user_id']}")]
        for s in senders
    ]
    await query.edit_message_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(buttons)
    )


# ----------------------------------------------------------------------
# CUSTOM CAPTION TEXT 
# ----------------------------------------------------------------------

async def handle_pending_caption_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if not message or not message.text or not user:
        return

    mine = [
        (pick_id, pending) for pick_id, pending in _pending_dm_picks.items()
        if pending["chat_id"] == user.id
    ]
    if not mine:
        return  

    html_text = message.text_html.strip() if message.text_html else ""
    
    custom_text = html_text.replace("&lt;blockquote&gt;", "<blockquote>").replace("&lt;/blockquote&gt;", "</blockquote>")
    custom_text = custom_text.replace("&lt;b&gt;", "<b>").replace("&lt;/b&gt;", "</b>")
    custom_text = custom_text.replace("&lt;i&gt;", "<i>").replace("&lt;/i&gt;", "</i>")

    if not custom_text:
        return

    for pick_id, pending in mine:
        pending["custom_text"] = custom_text

    count = len(mine)
    plural = "file" if count == 1 else "files/albums"
    await message.reply_text(
        f"✅ Added that formatted text to {count} pending {plural} — it'll show above the "
        f"branding once you pick a topic for each."
    )


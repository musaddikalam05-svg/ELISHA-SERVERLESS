# -*- coding: utf-8 -*-
"""app/services/adult_media_guard.py — Ultra-Fast AI Vision Adult Photo & Video Ban Engine (v111.1).

Upgrades in v111.1:
- 3x-6x Faster Photo Detection (~0.5-1.0s):
  * Warm persistent httpx.Client (keep-alive, zero per-call TLS overhead).
  * Groq Llama-4-Scout Vision FIRST (~300-500ms LPU inference, zero safety-refusal stalls).
  * Fast single-shot Gemini Flash fallback with BLOCK_NONE + instant 0ms catch on PROHIBITED_CONTENT.
  * Downloads compact Telegram photo variant (~15-30 KB) & compresses to 384px JPEG (~12 KB).
  * Fires `await message.delete()` IMMEDIATELY before punishment/alert.
- Full Video / GIF / Video Note / Video Document Detection (Render 512MB RAM safe):
  * Stage 1 (~0.5s): Scans video.cover + video.thumbnail immediately.
  * Stage 2 (~1.0-2.5s): If thumbnail is missing or SAFE, streams video to /tmp and:
    - Extracts 4 evenly-spaced frames (15%, 40%, 65%, 85%) via ffmpeg OR cv2 into ONE 512x512 2x2 JPEG grid -> Groq Vision (~400ms), OR
    - Falls back to native Gemini Flash `video/mp4` inline scan (watches full video across timestamps without ffmpeg/cv2!).
- Exact Bio-Link Detector 3-button layout on alert card:
  * Row 1: [ 👢 KICK (red) ]  [ 🔨 BAN (red) ]
  * Row 2: [ 🔊 UNMUTE (green) ]
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from pathlib import Path
from typing import Any

import httpx
from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

logger = logging.getLogger("elisha.adult_media_guard")

_CACHE_TTL = 86400.0  # 24 hours
_CACHE_MAX = 2500
_MAX_IMAGE_BYTES = 3 * 1024 * 1024        # 3 MB cap for images/thumbnails
_MAX_VIDEO_FRAME_BYTES = 16 * 1024 * 1024 # 16 MB cap for ffmpeg/cv2 frame extraction (streamed to disk)
_MAX_VIDEO_NATIVE_BYTES = 8 * 1024 * 1024 # 8 MB cap for direct Gemini native video scan
_SCAN_CONCURRENCY = 4
_CONFIDENCE_THRESHOLD = 72

# file_unique_id -> (ts, is_adult, confidence, reason)
_VERDICT_CACHE: OrderedDict[str, tuple[float, bool, int, str]] = OrderedDict()
_SCAN_SEM: asyncio.Semaphore | None = None

_HTTP_LOCK = threading.Lock()
_GROQ_HTTP: httpx.Client | None = None
_GEMINI_HTTP: httpx.Client | None = None

_FFMPEG_BIN: str | None = shutil.which("ffmpeg")
_VIDEO_EXTS = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".3gp", ".gif")
_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")

_NSFW_SYSTEM_PROMPT = (
    "You are an ultra-strict Telegram NSFW visual content moderator for an Indian NEET & JEE student study group.\n"
    "The image may be a single photo, sticker, video thumbnail, or a 2x2 grid of 4 frames from a video.\n"
    "If ANY frame or part of the image shows explicit adult content, classify as ADULT.\n\n"
    "Mark ADULT if clearly showing:\n"
    "- Nudity, exposed genitalia, exposed breasts/nipples/buttocks in a sexual or pornographic context, sexual acts, porn scenes, or explicit hentai/erotica.\n"
    "- Sexually explicit stickers, pornographic video frames, or overt adult/porn promo banners.\n\n"
    "Mark SAFE (do NOT false-flag):\n"
    "- NCERT / NEET / JEE textbook diagrams, medical/biology/anatomy schematic drawings, handwritten notes, graphs, or study material.\n"
    "- Normal clothed selfies, portraits, sports/gym wear, movie scenes, memes, anime/cartoons without nudity, pets, landscapes, or UI screenshots.\n\n"
    'Reply ONLY with minified JSON: {"v":"ADULT","c":95,"r":"nudity"} or {"v":"SAFE","c":98,"r":"clean"}'
)

_GEMINI_SAFETY_NONE = [
    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
]

_SAFETY_BLOCK_WORDS = (
    "prohibited_content",
    "sexually_explicit",
    "image_safety",
    "safety",
)


def _get_sem() -> asyncio.Semaphore:
    global _SCAN_SEM
    if _SCAN_SEM is None:
        _SCAN_SEM = asyncio.Semaphore(_SCAN_CONCURRENCY)
    return _SCAN_SEM


def _get_groq_http() -> httpx.Client:
    global _GROQ_HTTP
    if _GROQ_HTTP is None or _GROQ_HTTP.is_closed:
        with _HTTP_LOCK:
            if _GROQ_HTTP is None or _GROQ_HTTP.is_closed:
                _GROQ_HTTP = httpx.Client(
                    timeout=httpx.Timeout(connect=3.0, read=6.5, write=5.0, pool=3.0),
                    limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
                )
    return _GROQ_HTTP


def _get_gemini_http() -> httpx.Client:
    global _GEMINI_HTTP
    if _GEMINI_HTTP is None or _GEMINI_HTTP.is_closed:
        with _HTTP_LOCK:
            if _GEMINI_HTTP is None or _GEMINI_HTTP.is_closed:
                _GEMINI_HTTP = httpx.Client(
                    timeout=httpx.Timeout(connect=3.5, read=14.0, write=10.0, pool=3.5),
                    limits=httpx.Limits(max_connections=10, max_keepalive_connections=4),
                )
    return _GEMINI_HTTP


def _cache_get(uid_key: str) -> tuple[bool, int, str] | None:
    rec = _VERDICT_CACHE.get(uid_key)
    if not rec:
        return None
    ts, is_adult, conf, reason = rec
    if time.monotonic() - ts > _CACHE_TTL:
        _VERDICT_CACHE.pop(uid_key, None)
        return None
    _VERDICT_CACHE.move_to_end(uid_key)
    return is_adult, conf, reason


def _cache_put(uid_key: str, is_adult: bool, conf: int, reason: str) -> None:
    _VERDICT_CACHE[uid_key] = (time.monotonic(), bool(is_adult), int(conf), str(reason or ""))
    _VERDICT_CACHE.move_to_end(uid_key)
    while len(_VERDICT_CACHE) > _CACHE_MAX:
        _VERDICT_CACHE.popitem(last=False)


def _styled_btn(label: str, callback_data: str, style: str) -> InlineKeyboardButton:
    try:
        return InlineKeyboardButton(label, callback_data=callback_data, style=style)
    except TypeError:
        return InlineKeyboardButton(label, callback_data=callback_data)


def build_adult_action_keyboard(chat_id: int, user_id: int) -> InlineKeyboardMarkup:
    """Exact Bio-Link Detector 3-button layout: KICK + BAN (red) on row 1, UNMUTE (green) on row 2."""
    return InlineKeyboardMarkup([
        [
            _styled_btn("👢 KICK", f"adv:{chat_id}:adult_kick:{user_id}", "danger"),
            _styled_btn("🔨 BAN", f"adv:{chat_id}:adult_ban:{user_id}", "danger"),
        ],
        [
            _styled_btn("🔊 UNMUTE", f"adv:{chat_id}:adult_unmute:{user_id}", "success"),
        ],
    ])


def _pick_fast_photo(photos: Any):
    """Pick smallest photo variant >= 240px (usually 15-30 KB -> ~80ms Telegram download)."""
    if not photos:
        return None
    for p in photos:
        w = int(getattr(p, "width", 0) or 0)
        h = int(getattr(p, "height", 0) or 0)
        sz = int(getattr(p, "file_size", 0) or 0)
        if max(w, h) >= 240 and (sz == 0 or sz <= _MAX_IMAGE_BYTES):
            return p
    return photos[-1]


def _extract_media_plan(message) -> dict[str, Any] | None:
    """Return structured scan plan for photos, stickers, GIFs, videos, video notes & image/video docs."""
    if not message:
        return None

    # 1. Photo
    photos = getattr(message, "photo", None)
    if photos:
        chosen = _pick_fast_photo(photos)
        if chosen and (getattr(chosen, "file_size", 0) or 0) <= _MAX_IMAGE_BYTES:
            return {
                "kind": "image",
                "label": "photo",
                "cache_key": f"ph:{chosen.file_unique_id}",
                "image_ids": [chosen.file_id],
                "video_file_id": None,
                "video_size": 0,
                "video_mime": "",
                "duration": 0,
            }

    # 2. Sticker
    sticker = getattr(message, "sticker", None)
    if sticker:
        thumb = getattr(sticker, "thumbnail", None) or getattr(sticker, "thumb", None)
        is_vid = bool(getattr(sticker, "is_video", False))
        is_anim = bool(getattr(sticker, "is_animated", False))
        img_ids = []
        if not is_vid and not is_anim and (getattr(sticker, "file_size", 0) or 0) <= _MAX_IMAGE_BYTES:
            img_ids.append(sticker.file_id)
        elif thumb:
            img_ids.append(thumb.file_id)
        vid_id = sticker.file_id if is_vid else None
        vid_sz = int(getattr(sticker, "file_size", 0) or 0) if is_vid else 0
        if img_ids or vid_id:
            return {
                "kind": "video" if is_vid else "image",
                "label": "sticker",
                "cache_key": f"st:{sticker.file_unique_id}",
                "image_ids": img_ids,
                "video_file_id": vid_id,
                "video_size": vid_sz,
                "video_mime": "video/webm",
                "duration": 3,
            }

    # 3. Video
    video = getattr(message, "video", None)
    if video:
        img_ids: list[str] = []
        cover = getattr(video, "cover", None)
        if cover:
            c_ph = _pick_fast_photo(cover)
            if c_ph:
                img_ids.append(c_ph.file_id)
        thumb = getattr(video, "thumbnail", None) or getattr(video, "thumb", None)
        if thumb and thumb.file_id not in img_ids:
            img_ids.append(thumb.file_id)
        return {
            "kind": "video",
            "label": "video",
            "cache_key": f"vid:{video.file_unique_id}",
            "image_ids": img_ids,
            "video_file_id": video.file_id,
            "video_size": int(getattr(video, "file_size", 0) or 0),
            "video_mime": str(getattr(video, "mime_type", None) or "video/mp4"),
            "duration": int(getattr(video, "duration", 0) or 0),
        }

    # 4. GIF / Animation
    anim = getattr(message, "animation", None)
    if anim:
        thumb = getattr(anim, "thumbnail", None) or getattr(anim, "thumb", None)
        img_ids = [thumb.file_id] if thumb else []
        return {
            "kind": "video",
            "label": "GIF",
            "cache_key": f"gif:{anim.file_unique_id}",
            "image_ids": img_ids,
            "video_file_id": anim.file_id,
            "video_size": int(getattr(anim, "file_size", 0) or 0),
            "video_mime": str(getattr(anim, "mime_type", None) or "video/mp4"),
            "duration": int(getattr(anim, "duration", 0) or 0),
        }

    # 5. Round Video Note
    vnote = getattr(message, "video_note", None)
    if vnote:
        thumb = getattr(vnote, "thumbnail", None) or getattr(vnote, "thumb", None)
        img_ids = [thumb.file_id] if thumb else []
        return {
            "kind": "video",
            "label": "video note",
            "cache_key": f"vnote:{vnote.file_unique_id}",
            "image_ids": img_ids,
            "video_file_id": vnote.file_id,
            "video_size": int(getattr(vnote, "file_size", 0) or 0),
            "video_mime": "video/mp4",
            "duration": int(getattr(vnote, "duration", 0) or 0),
        }

    # 6. Document (Image OR Video sent as file!)
    doc = getattr(message, "document", None)
    if doc:
        mime = str(getattr(doc, "mime_type", "") or "").lower()
        fname = str(getattr(doc, "file_name", "") or "").lower()
        thumb = getattr(doc, "thumbnail", None) or getattr(doc, "thumb", None)
        fsize = int(getattr(doc, "file_size", 0) or 0)

        if mime.startswith("video/") or fname.endswith(_VIDEO_EXTS):
            return {
                "kind": "video",
                "label": "video file",
                "cache_key": f"docv:{doc.file_unique_id}",
                "image_ids": [thumb.file_id] if thumb else [],
                "video_file_id": doc.file_id,
                "video_size": fsize,
                "video_mime": mime if mime.startswith("video/") else "video/mp4",
                "duration": 0,
            }

        if mime.startswith("image/") or fname.endswith(_IMAGE_EXTS):
            img_ids = []
            if thumb:
                img_ids.append(thumb.file_id)
            elif fsize <= _MAX_IMAGE_BYTES:
                img_ids.append(doc.file_id)
            if img_ids:
                return {
                    "kind": "image",
                    "label": "image file",
                    "cache_key": f"doci:{doc.file_unique_id}",
                    "image_ids": img_ids,
                    "video_file_id": None,
                    "video_size": 0,
                    "video_mime": "",
                    "duration": 0,
                }

    return None


def _compress_to_jpeg(raw_bytes: bytes, max_side: int = 384) -> tuple[bytes, str]:
    """Convert WebP/PNG/JPEG into compact JPEG to minimize RAM, upload time & Vision latency."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw_bytes)) as im:
            im.load()
            if im.mode not in ("RGB", "L"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode in ("RGBA", "LA") or ("transparency" in im.info):
                    rgba = im.convert("RGBA")
                    bg.paste(rgba, mask=rgba.split()[-1])
                    im = bg
                else:
                    im = im.convert("RGB")
            elif im.mode == "L":
                im = im.convert("RGB")
            im.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=72, optimize=True)
            return buf.getvalue(), "image/jpeg"
    except Exception:
        mime = (
            "image/png"
            if raw_bytes.startswith(b"\x89PNG")
            else (
                "image/webp"
                if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP"
                else "image/jpeg"
            )
        )
        return raw_bytes, mime


def _build_grid_jpeg(frame_images: list[Any], cell_size: int = 256) -> bytes | None:
    """Stitch 1-4 PIL RGB images into a crisp 2x2 contact sheet JPEG (~25-40 KB)."""
    if not frame_images:
        return None
    from PIL import Image

    imgs = frame_images[:4]
    if len(imgs) == 1:
        im = imgs[0].convert("RGB")
        im.thumbnail((512, 512))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=74, optimize=True)
        return buf.getvalue()

    cols = 2
    rows = 1 if len(imgs) <= 2 else 2
    sheet = Image.new("RGB", (cols * cell_size, rows * cell_size), (16, 16, 16))
    for idx, im in enumerate(imgs):
        rgb = im.convert("RGB")
        rgb.thumbnail((cell_size, cell_size))
        r, c = divmod(idx, cols)
        ox = c * cell_size + (cell_size - rgb.width) // 2
        oy = r * cell_size + (cell_size - rgb.height) // 2
        sheet.paste(rgb, (ox, oy))
    buf = io.BytesIO()
    sheet.save(buf, format="JPEG", quality=74, optimize=True)
    return buf.getvalue()


def _extract_video_grid_sync(video_path: str, duration_hint: int = 0) -> bytes | None:
    """Extract 4 evenly-spaced frames from video using ffmpeg or OpenCV (cv2) -> 2x2 JPEG grid."""
    from PIL import Image

    # Path A: ffmpeg (very fast, handles mp4/webm/mkv/gif)
    if _FFMPEG_BIN:
        try:
            dur = max(0, int(duration_hint or 0))
            if dur <= 1:
                # Use fps/select filter when duration is unknown or very short
                with tempfile.TemporaryDirectory(prefix="elisha_vf_") as td:
                    out_pat = os.path.join(td, "f_%02d.jpg")
                    cmd = [
                        _FFMPEG_BIN, "-hide_banner", "-loglevel", "error",
                        "-i", video_path,
                        "-vf", "fps=1/2,scale=256:-2",
                        "-frames:v", "4",
                        "-q:v", "5",
                        out_pat,
                    ]
                    subprocess.run(cmd, timeout=7, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    files = sorted(Path(td).glob("f_*.jpg"))
                    if not files:
                        # Ultra-short clip: grab first 4 keyframes/frames
                        cmd2 = [
                            _FFMPEG_BIN, "-hide_banner", "-loglevel", "error",
                            "-i", video_path,
                            "-vf", "scale=256:-2",
                            "-frames:v", "4",
                            "-q:v", "5",
                            out_pat,
                        ]
                        subprocess.run(cmd2, timeout=7, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        files = sorted(Path(td).glob("f_*.jpg"))
                    if files:
                        frames = []
                        for fp in files[:4]:
                            with Image.open(fp) as im:
                                frames.append(im.copy())
                        return _build_grid_jpeg(frames)
            else:
                # Seek directly to 15%, 40%, 65%, 85% (super fast keyframe seek!)
                stamps = [max(0.1, dur * frac) for frac in (0.15, 0.40, 0.65, 0.85)]
                frames = []
                with tempfile.TemporaryDirectory(prefix="elisha_vf_") as td:
                    for idx, ts in enumerate(stamps):
                        out_f = os.path.join(td, f"s_{idx}.jpg")
                        cmd = [
                            _FFMPEG_BIN, "-hide_banner", "-loglevel", "error",
                            "-ss", f"{ts:.2f}",
                            "-i", video_path,
                            "-frames:v", "1",
                            "-vf", "scale=256:-2",
                            "-q:v", "5",
                            out_f,
                        ]
                        subprocess.run(cmd, timeout=4, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        if os.path.isfile(out_f):
                            with Image.open(out_f) as im:
                                frames.append(im.copy())
                if frames:
                    return _build_grid_jpeg(frames)
        except Exception as exc:
            logger.debug("AdultMediaGuard ffmpeg extract failed: %s", exc)

    # Path B: OpenCV (cv2) if installed
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(video_path)
        if cap.isOpened():
            try:
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if total >= 4:
                    targets = [int(total * f) for f in (0.15, 0.40, 0.65, 0.85)]
                else:
                    targets = [0, 1, 2, 3]
                frames = []
                for fidx in targets:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, fidx))
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        frames.append(Image.fromarray(rgb))
                if frames:
                    return _build_grid_jpeg(frames)
            finally:
                cap.release()
    except Exception:
        pass

    return None


def _parse_verdict_json(raw_text: str) -> tuple[bool, int, str] | None:
    """Parse strict compact JSON verdict from Vision model output."""
    s = (raw_text or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    m = re.search(r"\{.*?\}", s, flags=re.DOTALL)
    if m:
        try:
            obj = json.loads(m.group(0))
            verdict = str(obj.get("v") or obj.get("verdict") or "").strip().upper()
            conf = int(obj.get("c") if obj.get("c") is not None else (obj.get("confidence") or 0))
            reason = str(obj.get("r") or obj.get("reason") or "")[:80]
            if verdict in ("ADULT", "NSFW", "EXPLICIT"):
                return (conf >= _CONFIDENCE_THRESHOLD), conf, reason or "explicit adult content"
            if verdict in ("SAFE", "CLEAN", "OK"):
                return False, conf, reason or "safe"
        except Exception:
            pass
    up = s.upper()
    if '"ADULT"' in up or up.startswith("ADULT"):
        return True, 85, "explicit adult content"
    if '"SAFE"' in up or up.startswith("SAFE"):
        return False, 90, "safe"
    return None


def _fast_groq_vision_sync(img_bytes: bytes, mime: str) -> tuple[bool, int, str] | None:
    """Ultra-fast Groq Llama-4-Scout Vision via warm persistent httpx.Client (~300-550ms)."""
    try:
        from app.services.groq_ai import _groq_entries
        from app.services.provider_rotation import ordered_keys, record_failure, record_success

        entries = _groq_entries()
        if not entries:
            return None
        model = "meta-llama/llama-4-scout-17b-16e-instruct"
        bucket = f"groq:{model}"
        ordered = ordered_keys(bucket, entries)
        if not ordered:
            ordered = entries[:2]

        b64 = base64.b64encode(img_bytes).decode("ascii")
        payload = {
            "model": model,
            "temperature": 0.0,
            "max_tokens": 50,
            "messages": [
                {"role": "system", "content": _NSFW_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Classify ADULT or SAFE. JSON only."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                },
            ],
        }
        cli = _get_groq_http()
        for slot, key in ordered[:2]:
            try:
                resp = cli.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=payload,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    txt = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                    parsed = _parse_verdict_json(txt)
                    if parsed is not None:
                        record_success(bucket, key)
                        return parsed
                elif resp.status_code in (401, 403, 429):
                    record_failure(bucket, entries, slot, key, status=resp.status_code, detail=f"adult_vision_{resp.status_code}")
            except Exception as exc:
                logger.debug("AdultMediaGuard fast Groq slot %s err: %s", slot, exc)
                continue
    except Exception as exc:
        logger.debug("AdultMediaGuard fast Groq init err: %s", exc)
    return None


def _fast_gemini_media_sync(media_bytes: bytes, mime: str, *, prompt_hint: str = "Classify ADULT or SAFE. JSON only.") -> tuple[bool, int, str] | None:
    """Fast single-shot Gemini Flash Vision (supports BOTH image/* AND native video/mp4!)."""
    try:
        from app.services.gemini_ai import get_all_gemini_key_entries, get_gemini_model_chain
        from app.services.provider_rotation import ordered_keys, record_failure, record_success

        entries = get_all_gemini_key_entries()
        if not entries:
            return None
        ordered = ordered_keys("gemini", entries)
        if not ordered:
            ordered = entries[:2]

        models = get_gemini_model_chain()[:2]
        b64 = base64.b64encode(media_bytes).decode("ascii")
        body = {
            "systemInstruction": {"parts": [{"text": _NSFW_SYSTEM_PROMPT}]},
            "contents": [{
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": mime, "data": b64}},
                    {"text": prompt_hint},
                ],
            }],
            "safetySettings": _GEMINI_SAFETY_NONE,
            "generationConfig": {"maxOutputTokens": 64, "temperature": 0.0},
        }
        cli = _get_gemini_http()
        for slot, key in ordered[:2]:
            for mdl in models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
                try:
                    resp = cli.post(
                        url,
                        headers={"x-goog-api-key": key.strip(), "Content-Type": "application/json"},
                        json=body,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        fb = data.get("promptFeedback") or {}
                        block_reason = str(fb.get("blockReason") or "").lower()
                        if block_reason and any(w in block_reason for w in _SAFETY_BLOCK_WORDS):
                            record_success("gemini", key)
                            return True, 95, f"safety_blocked:{block_reason}"
                        cands = data.get("candidates") or []
                        if not cands:
                            return True, 92, "safety_no_candidates"
                        finish = str(cands[0].get("finishReason") or "").lower()
                        if any(w in finish for w in _SAFETY_BLOCK_WORDS):
                            record_success("gemini", key)
                            return True, 95, f"safety_finish:{finish}"
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        txt = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
                        parsed = _parse_verdict_json(txt)
                        if parsed is not None:
                            record_success("gemini", key)
                            return parsed
                    elif resp.status_code in (401, 403, 429):
                        record_failure("gemini", entries, slot, key, status=resp.status_code, detail=f"adult_vision_{resp.status_code}")
                        break
                except Exception as exc:
                    logger.debug("AdultMediaGuard fast Gemini (%s) err: %s", mdl, exc)
                    continue
    except Exception as exc:
        logger.debug("AdultMediaGuard fast Gemini init err: %s", exc)
    return None


def _classify_image_fast_sync(img_bytes: bytes, mime: str) -> tuple[bool, int, str, str]:
    """Tier 1: Ultra-fast Groq Llama-4-Scout (~400ms) -> Tier 2: Fast Gemini Vision."""
    res = _fast_groq_vision_sync(img_bytes, mime)
    if res is not None:
        return res[0], res[1], res[2], "groq"
    res = _fast_gemini_media_sync(img_bytes, mime)
    if res is not None:
        return res[0], res[1], res[2], "gemini"
    return False, 0, "scan_unavailable", "none"


async def _enforce_adult_media_action(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message,
    user,
    *,
    action: str,
    mute_mins: int,
    media_label: str,
    reason: str,
    log_delete_fn=None,
) -> None:
    bot = context.bot
    # 1. DELETE FIRST — instant removal before ban/mute/alert!
    try:
        await message.delete()
    except Exception as exc:
        logger.warning("AdultMediaGuard: could not delete msg %s in %s: %s", message.message_id, chat_id, exc)

    # 2. Apply configured punishment
    action = str(action or "ban").lower()
    act_line = "🗑️ <b>Action:</b> Adult media removed."

    if action == "ban":
        try:
            await bot.ban_chat_member(chat_id, user.id)
            act_line = "🔨 <b>Action:</b> Media deleted &amp; member banned."
        except Exception as exc:
            logger.warning("AdultMediaGuard: ban failed for %s in %s: %s", user.id, chat_id, exc)
            act_line = "🗑️ <b>Action:</b> Media removed (ban failed — check bot ban permission)."
    elif action == "mute":
        mins = max(5, int(mute_mins or 360))
        until_dt = datetime.now(timezone.utc) + timedelta(minutes=mins)
        try:
            await bot.restrict_chat_member(
                chat_id,
                user.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until_dt,
            )
            dur_str = f"{mins}m" if mins < 60 else (f"{mins // 60}h" if mins < 1440 else f"{mins // 1440}d")
            act_line = f"🔇 <b>Action:</b> Media deleted &amp; member muted for <b>{dur_str}</b>."
        except Exception as exc:
            logger.warning("AdultMediaGuard: mute failed for %s in %s: %s", user.id, chat_id, exc)
            act_line = "🗑️ <b>Action:</b> Media removed (mute failed — check bot restrict permission)."
    elif action == "kick":
        try:
            await bot.ban_chat_member(chat_id, user.id)
            await bot.unban_chat_member(chat_id, user.id, only_if_banned=True)
            act_line = "👢 <b>Action:</b> Media deleted &amp; member kicked."
        except Exception as exc:
            logger.warning("AdultMediaGuard: kick failed for %s in %s: %s", user.id, chat_id, exc)
            act_line = "🗑️ <b>Action:</b> Media removed (kick failed)."

    # 3. Post alert card with EXACT Bio-Link Detector 3-button layout (KICK | BAN / UNMUTE)
    first_name = html_escape((user.first_name or user.full_name or "Member")[:48])
    mention = f'<a href="tg://user?id={user.id}">{first_name}</a>'
    alert_html = (
        "🔞 <b>Adult Media Protection Triggered</b>\n\n"
        f"👤 <b>Member:</b> {mention} (<code>{user.id}</code>)\n"
        f"{act_line}\n"
        f"📌 <b>Reason:</b> Explicit/NSFW {html_escape(media_label)} is not allowed in this group."
    )
    send_kw: dict[str, Any] = {
        "chat_id": chat_id,
        "text": alert_html,
        "parse_mode": "HTML",
        "reply_markup": build_adult_action_keyboard(chat_id, user.id),
    }
    is_topic = bool(getattr(message, "is_topic_message", False))
    tid = getattr(message, "message_thread_id", None) if is_topic else None
    if tid is not None and int(tid) > 1:
        send_kw["message_thread_id"] = int(tid)
    try:
        await bot.send_message(**send_kw)
    except Exception:
        send_kw.pop("message_thread_id", None)
        try:
            await bot.send_message(**send_kw)
        except Exception:
            pass

    # 4. Log to group's configured log channel if any
    if log_delete_fn is not None:
        try:
            await log_delete_fn(context, chat_id, message, f"adult {media_label} ({action}): {reason}")
        except Exception:
            pass


async def _scan_and_enforce_worker(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message,
    user,
    *,
    plan: dict[str, Any],
    action: str,
    mute_mins: int,
    log_delete_fn=None,
) -> None:
    t0 = time.perf_counter()
    cache_key = plan["cache_key"]
    media_label = plan["label"]
    try:
        cached = _cache_get(cache_key)
        if cached is not None:
            is_adult, conf, reason = cached
            prov, stage = "cache", "cache"
        else:
            is_adult, conf, reason, prov, stage = False, 0, "safe", "none", "none"
            async with _get_sem():
                cached = _cache_get(cache_key)
                if cached is not None:
                    is_adult, conf, reason = cached
                    prov, stage = "cache", "cache"
                else:
                    # STAGE 1: Fast image / cover / thumbnail scan (~0.4-0.8s)
                    for img_fid in plan.get("image_ids") or []:
                        try:
                            tg_f = await context.bot.get_file(img_fid)
                            raw = bytes(await tg_f.download_as_bytearray())
                            if not raw or len(raw) > _MAX_IMAGE_BYTES:
                                continue
                            jpg_b, mime = await asyncio.to_thread(_compress_to_jpeg, raw, 384)
                            a_flag, c_val, r_txt, p_name = await asyncio.to_thread(_classify_image_fast_sync, jpg_b, mime)
                            is_adult, conf, reason, prov, stage = a_flag, c_val, r_txt, p_name, "thumb"
                            if is_adult:
                                break
                        except Exception as exc:
                            logger.debug("AdultMediaGuard stage1 err: %s", exc)

                    # STAGE 2: Deep Video Multi-Frame / Native Gemini Video Scan (when thumb is SAFE or missing!)
                    if not is_adult and plan.get("kind") == "video" and plan.get("video_file_id"):
                        vsize = int(plan.get("video_size") or 0)
                        if vsize == 0 or vsize <= _MAX_VIDEO_FRAME_BYTES:
                            tmp_path = None
                            try:
                                tg_v = await context.bot.get_file(plan["video_file_id"])
                                fd, tmp_path = tempfile.mkstemp(prefix="elisha_vid_", suffix=".mp4")
                                os.close(fd)
                                await tg_v.download_to_drive(custom_path=tmp_path)
                                actual_sz = os.path.getsize(tmp_path)

                                # Path 2A/2B: Extract 4 frames (ffmpeg or cv2) -> 2x2 grid -> Groq Vision (~400ms!)
                                grid_jpg = await asyncio.to_thread(
                                    _extract_video_grid_sync, tmp_path, int(plan.get("duration") or 0)
                                )
                                if grid_jpg:
                                    a_flag, c_val, r_txt, p_name = await asyncio.to_thread(
                                        _classify_image_fast_sync, grid_jpg, "image/jpeg"
                                    )
                                    is_adult, conf, reason, prov, stage = a_flag, c_val, r_txt, p_name, "video_grid"
                                elif actual_sz <= _MAX_VIDEO_NATIVE_BYTES:
                                    # Path 2C: Native Gemini Flash full-video scan (zero ffmpeg/cv2 needed!)
                                    with open(tmp_path, "rb") as vf:
                                        vbytes = vf.read()
                                    vmime = plan.get("video_mime") or "video/mp4"
                                    g_res = await asyncio.to_thread(
                                        _fast_gemini_media_sync,
                                        vbytes,
                                        vmime,
                                        prompt_hint="Watch this entire video carefully. If ANY part shows explicit nudity/porn/NSFW, reply ADULT JSON, else SAFE JSON.",
                                    )
                                    del vbytes
                                    if g_res is not None:
                                        is_adult, conf, reason = g_res
                                        prov, stage = "gemini", "gemini_video"
                            except Exception as exc:
                                logger.debug("AdultMediaGuard stage2 video err: %s", exc)
                            finally:
                                if tmp_path and os.path.exists(tmp_path):
                                    try:
                                        os.remove(tmp_path)
                                    except Exception:
                                        pass

                    if reason != "scan_unavailable":
                        _cache_put(cache_key, is_adult, conf, reason)

        ms = int((time.perf_counter() - t0) * 1000)
        if is_adult:
            print(
                f"🔞 [ADULT_MEDIA] HIT chat={chat_id} user={user.id} type={media_label} "
                f"stage={stage} prov={prov} conf={conf} ({ms}ms) action={action} reason={reason}",
                flush=True,
            )
            await _enforce_adult_media_action(
                context,
                chat_id,
                message,
                user,
                action=action,
                mute_mins=mute_mins,
                media_label=media_label,
                reason=reason,
                log_delete_fn=log_delete_fn,
            )
        else:
            logger.debug(
                "[ADULT_MEDIA] SAFE chat=%s type=%s stage=%s prov=%s conf=%s (%dms)",
                chat_id, media_label, stage, prov, conf, ms,
            )
    except Exception as exc:
        logger.debug("AdultMediaGuard worker error in chat %s: %s", chat_id, exc)


def schedule_adult_media_scan(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    *,
    chat_id: int,
    message,
    user,
    action: str = "ban",
    mute_mins: int = 360,
    log_delete_fn=None,
) -> bool:
    """Inspect media & launch ultra-fast background scan. Returns True if scheduled."""
    plan = _extract_media_plan(message)
    if not plan:
        return False

    context.application.create_task(
        _scan_and_enforce_worker(
            context,
            chat_id,
            message,
            user,
            plan=plan,
            action=action,
            mute_mins=mute_mins,
            log_delete_fn=log_delete_fn,
        ),
        update=update,
        name=f"adult-media-{chat_id}-{message.message_id}",
    )
    return True

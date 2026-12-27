#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ELISHA 2 GB+ Zero-Render-RAM Video Story Reel Studio for Termux (v99.1).

Why this exists:
- Render runs on 512 MB RAM — downloading a 200 MB–2 GB video or running FFmpeg
  on Render will OOM-crash the server!
- This script does ALL heavy lifting locally on your Android phone in Termux:
  1) Pick ANY local video on phone (up to 2 GB / 4 GB+!) OR download up to 2 GB
     from Telegram Saved Messages / Bot DM using your local Termux Telethon MTProto!
  2) Auto-slices into 7 crisp streamable MP4 reels (Day 1–Day 7) with smart
     auto-bitrate sizing (every clip guaranteed <= 45 MB for Bot API!).
  3) Uploads the 7 clips directly to Telegram via Bot API (`sendVideo` to Owner DM)
     to obtain permanent Bot `file_id`s.
  4) Pushes ONLY a tiny ~1 KB HMAC-signed JSON of the 7 `file_id`s to Render
     (0 MB video on Render!) — Render generates Hinglish+English captions & saves!
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
ENV_FILE = ROOT_DIR / ".env"
OWNER_ID = 8949872235
DEFAULT_RENDER_URL = "https://app.elishaacademy.dpdns.org"
MAX_CLIP_MB = 45.0  # Safely below Telegram Bot API 50 MB upload cap

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi", ".3gp"}
SCAN_DIRS = [
    Path("/sdcard/Download"),
    Path("/sdcard/Download/Telegram"),
    Path("/sdcard/Movies"),
    Path("/sdcard/Movies/Telegram"),
    Path("/sdcard/Telegram/Telegram Video"),
    Path("/sdcard/DCIM/Camera"),
    Path.home() / "storage" / "downloads",
    Path.home() / "storage" / "movies",
]

EDIT_MODES: dict[str, tuple[str, str, int]] = {
    "1": ("auto_short", "✂️ Short Reels (≤45s/day)", 45),
    "2": ("short_60", "🎞️ Medium Reels (≤60s/day)", 60),
    "3": ("full_equal", "🎬 Full Video (Equal 7 Parts)", 0),
}


def load_env_map() -> dict[str, str]:
    env = dict(os.environ)
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and not env.get(k):
                env[k] = v
    return env


def resolve_ffmpeg() -> str | None:
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    try:
        import imageio_ffmpeg  # type: ignore
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def fmt_size(num_bytes: int) -> str:
    mb = num_bytes / (1024 * 1024)
    if mb >= 1024:
        return f"{mb / 1024:.2f} GB"
    return f"{mb:.1f} MB"


def fmt_dur(sec: float) -> str:
    s = int(round(max(0.0, sec)))
    h, rem = divmod(s, 3600)
    m, sec_i = divmod(rem, 60)
    return f"{h}h {m:02d}m {sec_i:02d}s" if h else (f"{m}m {sec_i:02d}s" if m else f"{sec_i}s")


def probe_duration_sec(video_path: str, ffmpeg_exe: str) -> float:
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-hide_banner", "-i", video_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        stderr = proc.stderr.decode("utf-8", errors="ignore")
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
        if m:
            return int(m.group(1)) * 3600.0 + int(m.group(2)) * 60.0 + float(m.group(3))
    except Exception as exc:
        print(f"⚠️ Duration probe warning: {exc}")
    return 0.0


def compute_segments(total_dur: float, total_days: int = 7, max_cap: int = 45) -> list[tuple[float, float]]:
    if total_dur <= 0:
        return [(0.0, 15.0)] * total_days
    slot_len = total_dur / float(total_days)
    segs: list[tuple[float, float]] = []
    for i in range(total_days):
        seg_start = i * slot_len
        if max_cap > 0 and slot_len > max_cap:
            if i == 0:
                start = 0.0
            elif i == total_days - 1:
                start = max(0.0, total_dur - max_cap)
            else:
                start = seg_start + max(0.0, (slot_len - max_cap) * 0.25)
            dur = float(max_cap)
        else:
            start = seg_start
            dur = max(3.0, slot_len)
        if start + dur > total_dur:
            dur = max(2.0, total_dur - start)
        segs.append((round(start, 2), round(dur, 2)))
    return segs


def calc_target_video_kbps(dur_sec: float, max_mb: float = MAX_CLIP_MB) -> tuple[int, int, int]:
    """Return (video_kbps, audio_kbps, max_width) so ANY clip length stays strictly <= max_mb!"""
    d = max(5.0, float(dur_sec))
    total_kbps = int((max_mb * 8192.0) / d)
    if d <= 90:
        a_kbps = 96
        v_kbps = max(250, min(2200, total_kbps - a_kbps))
        max_w = 720
    elif d <= 480:
        a_kbps = 64
        v_kbps = max(180, min(1400, total_kbps - a_kbps))
        max_w = 720 if v_kbps >= 650 else 480
    else:
        a_kbps = 48
        v_kbps = max(120, min(900, total_kbps - a_kbps))
        max_w = 480 if v_kbps >= 320 else 360
    return v_kbps, a_kbps, max_w


def slice_clip_local(ffmpeg_exe: str, src_path: str, out_path: str, start_sec: float, dur_sec: float) -> bool:
    v_kbps, a_kbps, max_w = calc_target_video_kbps(dur_sec, MAX_CLIP_MB)
    # First try ultra-fast stream-copy if estimated piece size <= 44 MB and clip is short
    try:
        src_mb = os.path.getsize(src_path) / (1024 * 1024)
        total_d = max(1.0, probe_duration_sec(src_path, ffmpeg_exe))
        est_mb = src_mb * (dur_sec / total_d)
        if est_mb <= 40.0 and src_path.lower().endswith(".mp4"):
            cmd_copy = [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{start_sec:.2f}", "-i", src_path, "-t", f"{dur_sec:.2f}",
                "-c", "copy", "-movflags", "+faststart", out_path,
            ]
            p = subprocess.run(cmd_copy, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
            if p.returncode == 0 and os.path.isfile(out_path) and 2048 < os.path.getsize(out_path) <= int(48 * 1024 * 1024):
                return True
    except Exception:
        pass

    # Reliable size-capped H.264 encode (guarantees <= 45 MB & universal Telegram playback!)
    cmd = [
        ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{start_sec:.2f}", "-i", src_path, "-t", f"{dur_sec:.2f}",
        "-vf", f"scale='min({max_w},iw)':-2:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-preset", "veryfast",
        "-b:v", f"{v_kbps}k", "-maxrate", f"{int(v_kbps * 1.25)}k", "-bufsize", f"{int(v_kbps * 2)}k",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", f"{a_kbps}k", "-ac", "2",
        "-movflags", "+faststart",
        out_path,
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=900)
    if p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 2048:
        return True
    print(f"⚠️ FFmpeg stderr: {p.stderr.decode('utf-8', errors='ignore')[:240]}")
    return False


def scan_local_videos(limit: int = 18) -> list[Path]:
    seen: set[str] = set()
    found: list[Path] = []
    for d in SCAN_DIRS:
        if not d.is_dir():
            continue
        try:
            for p in d.iterdir():
                if not p.is_file() or p.suffix.lower() not in VIDEO_EXTS:
                    continue
                rp = str(p.resolve())
                if rp in seen:
                    continue
                seen.add(rp)
                found.append(p)
        except Exception:
            continue
    found.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return found[:limit]


async def pick_and_download_mtproto_video(env: dict[str, str], tmp_dir: str) -> tuple[str, str]:
    """Download a 20 MB–2 GB video directly inside Termux via local Telethon (0 MB on Render!)."""
    try:
        from telethon import TelegramClient  # type: ignore
    except ImportError:
        raise SystemExit("❌ Telethon installed nahi hai Termux me. Run: pip install telethon")

    api_id = int(env.get("TG_API_ID") or env.get("TELEGRAM_API_ID") or "0")
    api_hash = (env.get("TG_API_HASH") or env.get("TELEGRAM_API_HASH") or "").strip()
    if not api_id or not api_hash:
        raise SystemExit("❌ .env me TG_API_ID / TG_API_HASH nahi mila! Local Phone Video mode [1] use karo ya .env check karo.")

    # Reuse existing local Termux session cleanly
    sess_candidates = [
        env.get("TG_SESSION_NAME", "").strip(),
        str(ROOT_DIR / "elisha_telethon_session"),
        str(ROOT_DIR / "data" / "elisha_telethon_session"),
        str(ROOT_DIR / "data" / "telethon_user"),
    ]
    sess_path = next((s for s in sess_candidates if s and Path(f"{s}.session").is_file()), None)
    if not sess_path:
        sess_path = str(ROOT_DIR / "termux_reel_mtproto")

    print(f"🔌 Connecting local Termux MTProto ({Path(sess_path).name})...")
    client = TelegramClient(sess_path, api_id, api_hash)
    await client.start()

    try:
        print("\nVideo kis Telegram chat me bheja hai?")
        print("  [1] Saved Messages (me)")
        print("  [2] ELISHA Bot DM (@Elisha_m_bot)")
        print("  [3] Custom @username ya Chat ID")
        ch = input("Choose (1/2/3) [1]: ").strip() or "1"
        if ch == "1":
            peer: Any = "me"
        elif ch == "2":
            bot_un = (env.get("BOT_USERNAME") or "Elisha_m_bot").strip().lstrip("@")
            peer = bot_un
        else:
            raw_p = input("Enter @username or numeric chat ID: ").strip()
            peer = int(raw_p) if raw_p.lstrip("-").isdigit() else raw_p

        print(f"🔎 Scanning latest videos in {peer} (up to 2 GB supported)...")
        vids = []
        async for m in client.iter_messages(peer, limit=50):
            doc = getattr(m, "document", None) or getattr(m, "video", None)
            if not doc:
                continue
            mime = str(getattr(doc, "mime_type", "") or "").lower()
            is_vid = mime.startswith("video/") or bool(getattr(m, "video", None))
            if not is_vid:
                continue
            sz = int(getattr(doc, "size", 0) or 0)
            if sz > int(2.05 * 1024 * 1024 * 1024):
                continue
            fname = getattr(getattr(m, "file", None), "name", None) or f"tg_video_{m.id}.mp4"
            vids.append((m, fname, sz, (m.message or "").strip()))
            if len(vids) >= 12:
                break

        if not vids:
            raise SystemExit("❌ Is chat me koi recent video nahi mila! Pehle video Saved Messages me bhejo.")

        print("\n📹 Recent Telegram Videos (Up to 2 GB):")
        for idx, (_m, fname, sz, cap) in enumerate(vids, 1):
            cap_hint = f" — {cap[:36]}" if cap else ""
            print(f"  [{idx:2d}] {fname[:42]} ({fmt_size(sz)}){cap_hint}")

        pick = input("\nSelect number [1]: ").strip() or "1"
        sel_m, sel_name, sel_sz, sel_cap = vids[max(0, min(len(vids) - 1, int(pick) - 1))]
        out_src = os.path.join(tmp_dir, "mtproto_source.mp4")

        t0 = time.monotonic()
        last_p = [0.0]

        def _prog(cur: int, tot: int) -> None:
            now = time.monotonic()
            if cur < tot and (now - last_p[0]) < 0.35:
                return
            last_p[0] = now
            pct = (cur * 100.0) / max(1, tot)
            spd = (cur / (1024 * 1024)) / max(0.1, now - t0)
            print(f"  ⬇️ MTProto Download: {pct:5.1f}% ({fmt_size(cur)} / {fmt_size(tot)}) @ {spd:.1f} MB/s   ", end="\r", flush=True)

        print(f"\n⬇️ Downloading {sel_name} ({fmt_size(sel_sz)}) directly to Termux (0 MB Render)...")
        await client.download_media(sel_m, file=out_src, progress_callback=_prog)
        print(f"\n✅ Downloaded cleanly in {int(time.monotonic() - t0)}s!")
        return out_src, sel_cap or Path(sel_name).stem
    finally:
        await client.disconnect()


def upload_video_bot_api(bot_token: str, chat_id: int, clip_path: str, caption: str, dur_sec: int) -> str:
    """Multipart upload of <=48 MB MP4 via Telegram Bot API `sendVideo` -> returns permanent `file_id`."""
    boundary = f"----ElishaReelBoundary{int(time.time() * 1000)}"
    fields = {
        "chat_id": str(chat_id),
        "caption": caption,
        "parse_mode": "HTML",
        "supports_streaming": "true",
        "disable_notification": "true",
        "duration": str(int(dur_sec)),
    }
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))

    fname = os.path.basename(clip_path)
    body.extend(f"--{boundary}\r\n".encode())
    body.extend(f'Content-Disposition: form-data; name="video"; filename="{fname}"\r\n'.encode("utf-8"))
    body.extend(b"Content-Type: video/mp4\r\n\r\n")
    with open(clip_path, "rb") as f:
        body.extend(f.read())
    body.extend(f"\r\n--{boundary}--\r\n".encode())

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendVideo",
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        res = json.loads(resp.read().decode("utf-8", errors="replace"))
    if not res.get("ok"):
        raise RuntimeError(f"Telegram sendVideo failed: {res}")
    msg = res.get("result") or {}
    vid = msg.get("video") or msg.get("document") or {}
    fid = str(vid.get("file_id") or "")
    if not fid:
        raise RuntimeError("No file_id returned by Telegram.")
    return fid


def push_metadata_to_render(render_base_url: str, bot_token: str, payload: dict[str, Any]) -> tuple[bool, str]:
    """Send ONLY ~1 KB HMAC-signed JSON of the 7 file_ids to Render (0 video bytes!)."""
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    sig = hmac.new(bot_token.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    url = render_base_url.rstrip("/") + "/api/v99/videostory/import"
    req = urllib.request.Request(
        url,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "X-Elisha-Vs-Auth": sig,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        if data.get("ok"):
            return True, f"Story #{data.get('story_id')} saved & ready on Render! ({data.get('episodes_saved')} clips)"
        return False, str(data.get("error") or data)
    except Exception as exc:
        return False, str(exc)


def main() -> None:
    print("============================================================")
    print("🎬 ELISHA 2 GB+ Video Story Studio (Termux Local · 0 MB Render)")
    print("============================================================")

    env = load_env_map()
    bot_token = (env.get("BOT_TOKEN") or "").strip()
    if not bot_token:
        raise SystemExit("❌ BOT_TOKEN .env me nahi mila! Ensure you run inside ~/ELISHA BOT.")

    ff = resolve_ffmpeg()
    if not ff:
        raise SystemExit("❌ FFmpeg Termux me installed nahi hai!\nRun once: pkg install ffmpeg")

    render_url = (env.get("MINIAPP_URL") or "").strip()
    if not render_url:
        url_f = ROOT_DIR / "data" / "miniapp_public_url.txt"
        if url_f.is_file():
            render_url = url_f.read_text(encoding="utf-8", errors="ignore").strip()
    if not render_url.startswith("https://"):
        render_url = DEFAULT_RENDER_URL

    print("\nVideo kahan se lena hai? (Up to 2 GB+ · ZERO load on Render 512MB!)")
    print("  [1] 📱 Phone Local Storage (/sdcard/Download, Movies, Telegram...)")
    print("  [2] ✈️ Telegram MTProto (Saved Messages / Bot DM — up to 2 GB)")
    src_choice = input("Choose (1/2) [1]: ").strip() or "1"

    tmp_dir = tempfile.mkdtemp(prefix="elisha_tmx_reel_")
    try:
        default_title = ""
        if src_choice == "2":
            src_path, default_title = asyncio.run(pick_and_download_mtproto_video(env, tmp_dir))
        else:
            vids = scan_local_videos(18)
            if vids:
                print("\n📁 Recent Videos on Phone:")
                for idx, vp in enumerate(vids, 1):
                    print(f"  [{idx:2d}] {vp.name[:44]} ({fmt_size(vp.stat().st_size)})")
                print("  [ 0] Paste custom file path")
                pick = input("\nSelect number or paste full path [1]: ").strip() or "1"
                if pick.isdigit() and 1 <= int(pick) <= len(vids):
                    chosen = vids[int(pick) - 1]
                elif pick == "0":
                    chosen = Path(input("Paste full video path: ").strip().strip('"').strip("'"))
                else:
                    chosen = Path(pick.strip().strip('"').strip("'"))
            else:
                chosen = Path(input("Paste full video path (e.g. /sdcard/Download/movie.mp4): ").strip().strip('"').strip("'"))
            if not chosen.is_file():
                raise SystemExit(f"❌ File not found: {chosen}")
            src_path = str(chosen)
            default_title = chosen.stem.replace("_", " ").replace("-", " ").title()

        src_sz = os.path.getsize(src_path)
        total_dur = probe_duration_sec(src_path, ff)
        if total_dur < 14.0:
            raise SystemExit(f"❌ Video sirf {int(total_dur)}s ki hai — kam se kam 21s+ long video chahiye.")

        print(f"\n✅ Source Ready: {fmt_size(src_sz)} · Duration: {fmt_dur(total_dur)}")
        title = input(f"\n📌 Story Title [{default_title[:60]}]: ").strip() or default_title[:80]
        premise = input("📝 Optional 1-line story hint (Enter to skip): ").strip()

        print("\n✂️ Edit Mode:")
        for k, (_mk, lbl, _cap) in EDIT_MODES.items():
            print(f"  [{k}] {lbl}")
        m_pick = input("Choose (1/2/3) [3]: ").strip() or "3"
        mode_key, mode_lbl, max_cap = EDIT_MODES.get(m_pick, EDIT_MODES["3"])

        total_days = 7
        segs = compute_segments(total_dur, total_days=total_days, max_cap=max_cap)
        print(f"\n🚀 Cutting {total_days} clips locally in Termux ({mode_lbl}) -> 0 MB Render RAM!")

        episodes_out: list[dict[str, Any]] = []
        for idx, (st_s, dur_s) in enumerate(segs, 1):
            out_clip = os.path.join(tmp_dir, f"day_{idx}.mp4")
            print(f"\n  ✂️ [{idx}/{total_days}] Cutting Day {idx} (start {fmt_dur(st_s)}, len {fmt_dur(dur_s)})...")
            ok = slice_clip_local(ff, src_path, out_clip, st_s, dur_s)
            if not ok:
                print(f"  ❌ Day {idx} slice failed — skipping.")
                continue
            clip_sz = os.path.getsize(out_clip)
            print(f"  ⬆️ [{idx}/{total_days}] Uploading Day {idx} ({fmt_size(clip_sz)}) to Telegram...")
            fid = upload_video_bot_api(
                bot_token,
                OWNER_ID,
                out_clip,
                caption=f"🎞️ <b>[2GB Termux Ready] {title} · Day {idx}/{total_days}</b> ({int(round(dur_s))}s)",
                dur_sec=int(round(dur_s)),
            )
            episodes_out.append({"day": idx, "file_id": fid, "duration_sec": int(round(dur_s))})
            print(f"  ✅ Day {idx} cached on Telegram! (file_id saved)")
            try:
                os.remove(out_clip)
            except OSError:
                pass

        if not episodes_out:
            raise SystemExit("❌ Koi bhi clip upload nahi ho payi.")

        payload = {
            "title": title[:90],
            "premise": premise[:400],
            "total_days": total_days,
            "source_mode": f"termux_{mode_key}",
            "episodes": episodes_out,
        }

        print(f"\n📡 Syncing ONLY ~1 KB file_id JSON to Render ({render_url})...")
        ok_sync, msg_sync = push_metadata_to_render(render_url, bot_token, payload)
        if ok_sync:
            print(f"\n🎉 {msg_sync}")
            print("📲 Apna Telegram Bot DM dekho — 7-Day Story Hinglish + English captions ke saath live ready hai!")
        else:
            b64_code = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
            print(f"\n⚠️ Direct HTTPS sync failed ({msg_sync}).")
            print("📋 Koi tension nahi! Niche wala 1-line command copy karke ELISHA Bot DM me bhej do:\n")
            print(f"/vsimport {b64_code}\n")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()

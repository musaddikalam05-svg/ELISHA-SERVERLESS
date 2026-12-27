# -*- coding: utf-8 -*-
"""app/services/animated_sticker_engine.py — ELISHA Pure Floating Hollow Neon Tube Sticker Engine (v73).

Matches the iconic transparent glowing hollow neon sign aesthetic:
- ZERO rectangular box/card, ZERO watermark clutter, ZERO boxy tofu characters (`□□□`)!
- 100% transparent background (`512x512` RGBA -> streaming VP9 `.webm` with `yuva420p` alpha)
- Morphological Hollow Glass Tube extraction:
  * Deep translucent neon-tinted dark glass interior core
  * Multi-stage optical bloom (Far atmospheric halo + Mid saturated neon + Tight edge glow)
  * Crisp white-hot incandescent inner filament line
- Real Moving Neon Effects (30 frames @ 15 FPS = 2.00s seamless infinite loop, Zero-Buffer Streaming Pipe):
  * Smooth breathing neon luminosity + authentic subtle electric neon flicker
  * Traveling white-hot plasma light wave flowing right along the glass tube outlines
  * Smooth floating levitation in transparent chat space
- 8 Neon Themes (Default: Hot Pink / Magenta):
  `pink` (default), `cyan`, `fire`/`red`, `gold`, `green`, `purple`, `ice`/`white`, `rgb` (color-shifting!)
- Reply-to-Photo mode: wraps a glowing animated neon aura & rim around the floating photo + optional neon text.
"""
from __future__ import annotations

import colorsys
import gc
import hashlib
import io
import logging
import math
import shutil
import subprocess
import tempfile
import textwrap
import unicodedata
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

logger = logging.getLogger("elisha.animated_sticker_engine")
ROOT_DIR = Path(__file__).resolve().parents[2]

# Brush / chunky bold TrueType fonts bundled inside ELISHA repo
_NEON_BRUSH_FONTS = (
    ROOT_DIR / "app" / "assets" / "fonts" / "Kalam-Bold.ttf",
    ROOT_DIR / "profile_fonts" / "Roboto-Bold.ttf",
    ROOT_DIR / "app" / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
)
_DEVANAGARI_FONTS = (
    ROOT_DIR / "assets" / "pdf_fonts" / "NotoSansDevanagari-Regular.ttf",
    ROOT_DIR / "app" / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
)

THEMES: dict[str, dict[str, Any]] = {
    "pink": {
        "label": "💗 Hot Pink Neon",
        "glow": (255, 20, 147),      # Iconic electric hot pink / magenta
        "deep": (220, 0, 118),
        "hot": (255, 115, 200),
        "core": (28, 6, 26),         # Deep dark plum translucent interior
        "filament": (255, 246, 253),
        "rgb_cycle": False,
    },
    "cyan": {
        "label": "💎 Electric Cyan Neon",
        "glow": (0, 232, 255),
        "deep": (0, 145, 235),
        "hot": (125, 248, 255),
        "core": (5, 22, 34),
        "filament": (244, 254, 255),
        "rgb_cycle": False,
    },
    "fire": {
        "label": "🔥 Laser Fire Neon",
        "glow": (255, 58, 32),
        "deep": (225, 18, 12),
        "hot": (255, 152, 72),
        "core": (34, 8, 6),
        "filament": (255, 248, 235),
        "rgb_cycle": False,
    },
    "gold": {
        "label": "👑 Liquid Gold Neon",
        "glow": (255, 198, 24),
        "deep": (224, 132, 0),
        "hot": (255, 232, 120),
        "core": (32, 22, 4),
        "filament": (255, 253, 240),
        "rgb_cycle": False,
    },
    "green": {
        "label": "💚 Cyber Emerald Neon",
        "glow": (18, 255, 128),
        "deep": (0, 196, 86),
        "hot": (132, 255, 186),
        "core": (5, 30, 16),
        "filament": (244, 255, 248),
        "rgb_cycle": False,
    },
    "purple": {
        "label": "💜 Ultraviolet Neon",
        "glow": (186, 56, 255),
        "deep": (130, 20, 235),
        "hot": (224, 146, 255),
        "core": (22, 6, 36),
        "filament": (251, 245, 255),
        "rgb_cycle": False,
    },
    "ice": {
        "label": "❄️ Arctic White-Blue Neon",
        "glow": (150, 220, 255),
        "deep": (64, 165, 255),
        "hot": (222, 244, 255),
        "core": (10, 18, 32),
        "filament": (255, 255, 255),
        "rgb_cycle": False,
    },
    "rgb": {
        "label": "🌈 Color-Shifting RGB Neon",
        "glow": (255, 20, 147),
        "deep": (210, 0, 125),
        "hot": (255, 130, 210),
        "core": (20, 8, 28),
        "filament": (255, 250, 255),
        "rgb_cycle": True,
    },
}

THEME_ALIASES: dict[str, str] = {
    "pink": "pink", "magenta": "pink", "rose": "pink", "love": "pink", "neon": "pink", "hot": "pink",
    "cyan": "cyan", "blue": "cyan", "aqua": "cyan", "cyber": "cyan", "glass": "cyan",
    "fire": "fire", "red": "fire", "flame": "fire", "lit": "fire", "crimson": "fire",
    "gold": "gold", "yellow": "gold", "vip": "gold", "royal": "gold", "king": "gold",
    "green": "green", "toxic": "green", "emerald": "green", "lime": "green",
    "purple": "purple", "violet": "purple", "uv": "purple", "grape": "purple",
    "ice": "ice", "white": "ice", "snow": "ice", "silver": "ice",
    "rgb": "rgb", "rainbow": "rgb", "holo": "rgb", "color": "rgb", "disco": "rgb",
}


def resolve_ffmpeg_executable() -> str | None:
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg  # type: ignore
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass
    return None


def _read_cgroup_working_set_mb() -> float:
    try:
        cur_p = Path("/sys/fs/cgroup/memory.current")
        stat_p = Path("/sys/fs/cgroup/memory.stat")
        if cur_p.is_file():
            cur_b = int(cur_p.read_text(encoding="utf-8").strip())
            inact = 0
            if stat_p.is_file():
                for ln in stat_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.startswith("inactive_file "):
                        inact = int(ln.split()[1])
                        break
            return max(0.0, (cur_b - inact) / (1024 * 1024))
    except Exception:
        pass
    return 0.0


def _free_glibc_heap() -> None:
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def _sanitize_text_no_tofu(raw: str) -> str:
    """Convert fancy Unicode Mathematical/Script letters (like 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴) to clean renderable characters
    and strip unsupported decorative symbols so ZERO tofu boxes (`□□□`) ever render!
    """
    out: list[str] = []
    for ch in str(raw or ""):
        cp = ord(ch)
        if 0x1D400 <= cp <= 0x1D7FF or 0xFF01 <= cp <= 0xFF5E:
            out.append(unicodedata.normalize("NFKD", ch))
        elif cp == 0x200D or (0xFE00 <= cp <= 0xFE0F):
            continue
        elif 0x0020 <= cp <= 0x024F or 0x0900 <= cp <= 0x097F:
            out.append(ch)
        elif ch in "\n\t":
            out.append(" ")
        elif unicodedata.category(ch).startswith(("L", "N", "P")):
            norm = unicodedata.normalize("NFKD", ch)
            ascii_part = "".join(c for c in norm if 0x0020 <= ord(c) <= 0x024F)
            if ascii_part:
                out.append(ascii_part)
    cleaned = " ".join("".join(out).split()).strip()
    return cleaned[:90] or "HELLO"


def _has_devanagari(s: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in s)


def _load_neon_font(size: int, text_sample: str = "") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = _DEVANAGARI_FONTS if _has_devanagari(text_sample) else _NEON_BRUSH_FONTS
    for p in cands:
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), max(16, int(size)))
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=max(24, int(size)))
    except TypeError:
        return ImageFont.load_default()


def _tint_alpha(alpha_l: Image.Image, rgb: tuple[int, int, int], gain: float = 1.0) -> Image.Image:
    if abs(gain - 1.0) > 0.01:
        a = alpha_l.point(lambda v: min(255, int(v * gain)))
    else:
        a = alpha_l
    out = Image.new("RGBA", alpha_l.size, (*rgb, 0))
    out.putalpha(a)
    return out


def _build_hollow_neon_text_masks(text: str, seed_val: int) -> dict[str, Any]:
    """Render pure transparent floating Hollow Neon Tube masks ONCE (reused across all 30 frames!)."""
    W, H = 512, 512
    clean = _sanitize_text_no_tofu(text)
    n = len(clean)

    # Generous 70px transparent aura margin on all 4 sides so wide neon bloom NEVER clips at canvas edges!
    max_w, max_h = 376, 356
    probe = ImageDraw.Draw(Image.new("L", (10, 10)))

    if n <= 2:
        cand_sizes = [256, 220, 188, 156, 130, 108]
    elif n <= 6:
        cand_sizes = [148, 130, 114, 100, 88, 76, 66, 56]
    elif n <= 16:
        cand_sizes = [104, 92, 80, 70, 60, 52, 44, 38]
    else:
        cand_sizes = [74, 64, 56, 48, 42, 36, 32]

    chosen_font = None
    chosen_lines = [clean]
    chosen_lh = 70
    chosen_pad = 6

    for sz in cand_sizes:
        f = _load_neon_font(sz, text_sample=clean)
        pad = max(3, min(14, int(sz * 0.085)))
        if n <= 8 and " " not in clean:
            lines = [clean]
        else:
            avg_c = max(10.0, probe.textlength("M", font=f) * 0.72)
            ww = max(4, int(max_w / avg_c))
            lines = textwrap.wrap(clean, width=ww, break_long_words=True) or [clean]
        if len(lines) > 4:
            continue
        widths, heights = [], []
        for ln in lines:
            bb = probe.textbbox((0, 0), ln, font=f, stroke_width=pad)
            widths.append(bb[2] - bb[0])
            heights.append(bb[3] - bb[1])
        lh = int(max(heights) * 1.18)
        if max(widths) <= max_w and (lh * len(lines)) <= max_h:
            chosen_font = f
            chosen_lines = lines
            chosen_lh = lh
            chosen_pad = pad
            break

    if chosen_font is None:
        chosen_font = _load_neon_font(34, text_sample=clean)
        chosen_pad = 3
        chosen_lines = textwrap.wrap(clean, width=14, break_long_words=True)[:4]
        chosen_lh = 44

    # 1. Draw chunky solid letter silhouette mask
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    tot_h = chosen_lh * len(chosen_lines)
    y = (H - tot_h) / 2.0
    for ln in chosen_lines:
        bb = md.textbbox((0, 0), ln, font=chosen_font, stroke_width=chosen_pad)
        tw = bb[2] - bb[0]
        th = bb[3] - bb[1]
        x = (W - tw) / 2.0 - bb[0]
        yy = y + (chosen_lh - th) / 2.0 - bb[1]
        md.text((x, yy), ln, font=chosen_font, fill=255, stroke_width=chosen_pad, stroke_fill=255)
        y += chosen_lh

    # 2. Stylish organic neon-sign tilt (-7.5° for short bold words/letters, -4.5° for longer phrases)
    tilt_deg = -7.5 if len(chosen_lines) == 1 and n <= 8 else (-4.5 if len(chosen_lines) <= 2 else -2.5)
    mask = mask.rotate(tilt_deg, resample=Image.Resampling.BICUBIC, expand=False)

    # 3. Extract Hollow Neon Glass Tube Ring & White-Hot Inner Filament via morphological erosion
    fsz = getattr(chosen_font, "size", 64)
    erode_k = 11 if fsz >= 130 else (9 if fsz >= 80 else (7 if fsz >= 50 else 5))
    inner_m = mask.filter(ImageFilter.MinFilter(erode_k))
    outer_m = mask.filter(ImageFilter.MaxFilter(3))
    tube_ring = ImageChops.subtract(outer_m, inner_m)

    fil_in_k = 5 if fsz >= 70 else 3
    filament = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask.filter(ImageFilter.MinFilter(fil_in_k)))

    # 4. Pre-compute ALL Gaussian blur optical halation layers ONCE! (Makes 30-frame loop ~15x faster!)
    return {
        "kind": "text",
        "mask": mask,
        "tube_ring": tube_ring,
        "halo_far": tube_ring.filter(ImageFilter.GaussianBlur(28)),
        "halo_mid": tube_ring.filter(ImageFilter.GaussianBlur(12)),
        "halo_tight": tube_ring.filter(ImageFilter.GaussianBlur(4.2)),
        "tube_soft": tube_ring.filter(ImageFilter.GaussianBlur(0.8)),
        "fil_soft": filament.filter(ImageFilter.GaussianBlur(0.65)),
    }


def _build_neon_photo_layers(photo_bytes: bytes, caption_text: str) -> dict[str, Any]:
    """Floating transparent rounded photo wrapped in pure glowing neon glass tube outline (NO boxy card!)."""
    W, H = 512, 512
    src = Image.open(io.BytesIO(photo_bytes)).convert("RGBA")
    max_side = 376
    scale = min(max_side / max(1, src.width), max_side / max(1, src.height))
    nw = max(140, int(round(src.width * scale)))
    nh = max(140, int(round(src.height * scale)))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)

    cx, cy = (W - nw) // 2, (H - nh) // 2
    rect = (cx, cy, cx + nw, cy + nh)
    rad = 44

    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle(rect, radius=rad, fill=255)

    photo_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    photo_layer.paste(resized, (cx, cy), resized)
    clipped = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    clipped.paste(photo_layer, (0, 0), mask)

    # Optional neon caption overlaid cleanly at bottom of photo
    if caption_text.strip():
        clean_cap = _sanitize_text_no_tofu(caption_text)[:44]
        f = _load_neon_font(38 if len(clean_cap) <= 14 else 28, text_sample=clean_cap)
        d = ImageDraw.Draw(clipped)
        lines = textwrap.wrap(clean_cap, width=16)[:2]
        lh = int(getattr(f, "size", 32) * 1.18)
        y = cy + nh - (len(lines) * lh) - 18
        for ln in lines:
            tw = d.textlength(ln, font=f)
            x = cx + (nw - tw) / 2
            d.text((x, y), ln, font=f, fill=(255, 255, 255, 255), stroke_width=5, stroke_fill=(12, 6, 20, 240))
            y += lh

    tube_ring = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)), mask.filter(ImageFilter.MinFilter(7)))
    filament = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask.filter(ImageFilter.MinFilter(3)))

    return {
        "kind": "photo",
        "photo_layer": clipped,
        "mask": mask,
        "tube_ring": tube_ring,
        "halo_far": tube_ring.filter(ImageFilter.GaussianBlur(26)),
        "halo_mid": tube_ring.filter(ImageFilter.GaussianBlur(11)),
        "halo_tight": tube_ring.filter(ImageFilter.GaussianBlur(4.0)),
        "tube_soft": tube_ring.filter(ImageFilter.GaussianBlur(0.8)),
        "fil_soft": filament.filter(ImageFilter.GaussianBlur(0.6)),
    }


def _theme_colors_at_phase(theme_key: str, phase: float) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    th = THEMES.get(theme_key, THEMES["pink"])
    if not th.get("rgb_cycle"):
        return th["glow"], th["deep"], th["hot"], th["core"], th["filament"]

    # Smooth 360° vivid neon hue cycle (starts on Hot Pink hue ~0.91 -> Cyan -> Violet -> Pink!)
    hue = (0.91 + phase) % 1.0
    r, g, b = colorsys.hsv_to_rgb(hue, 0.92, 1.0)
    glow = (int(r * 255), int(g * 255), int(b * 255))
    deep = (int(r * 215), int(g * 175), int(b * 215))
    hot = (min(255, int(r * 255 + 85)), min(255, int(g * 255 + 85)), min(255, int(b * 255 + 85)))
    core = (int(r * 34), int(g * 26), int(b * 38))
    return glow, deep, hot, core, (255, 250, 255)


def _compose_neon_frame(
    layers: dict[str, Any],
    *,
    theme_key: str,
    phase: float,
) -> Image.Image:
    """Compose one ultra-realistic glowing hollow neon tube frame (~14ms/frame, 100% seamless loop!)."""
    W, H = 512, 512
    glow_rgb, deep_rgb, hot_rgb, core_rgb, fil_rgb = _theme_colors_at_phase(theme_key, phase)

    # 1. Realistic neon gas breathing + subtle authentic electric tube flicker near phase=0.68
    breath = 0.88 + 0.24 * (0.5 + 0.5 * math.sin(phase * 2.0 * math.pi))
    flicker = 1.0
    if 0.66 <= phase < 0.70:
        flicker = 0.62  # Crisp 1-frame realistic neon sign electric dip
    elif 0.70 <= phase < 0.75:
        flicker = 1.24  # Instant bright neon surge right after flicker!
    intensity = breath * flicker

    # Smooth floating levitation in transparent Telegram chat
    bob = int(round(math.sin(phase * 2.0 * math.pi) * 6.0))

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # 2. Multi-stage physical neon halation (Far bloom -> Mid vivid glow -> Core -> Tight glow -> Filament!)
    canvas.alpha_composite(_tint_alpha(layers["halo_far"], deep_rgb, 0.95 * intensity))
    canvas.alpha_composite(_tint_alpha(layers["halo_mid"], glow_rgb, 1.15 * intensity))
    canvas.alpha_composite(_tint_alpha(layers["halo_mid"], glow_rgb, 0.65 * intensity))

    if layers["kind"] == "photo":
        canvas.alpha_composite(layers["photo_layer"])
    else:
        # Deep translucent dark glass interior (exact match to reference sticker!)
        canvas.alpha_composite(_tint_alpha(layers["mask"], core_rgb, 0.78))

    canvas.alpha_composite(_tint_alpha(layers["halo_tight"], hot_rgb, 1.25 * intensity))
    canvas.alpha_composite(_tint_alpha(layers["tube_soft"], hot_rgb, 0.98 * min(1.2, intensity)))
    canvas.alpha_composite(_tint_alpha(layers["fil_soft"], fil_rgb, min(1.35, 1.08 * intensity)))

    # 3. Traveling white-hot electric plasma wave gliding strictly ALONG the neon glass tube outline!
    wave_band = Image.new("L", (W, H), 0)
    wd = ImageDraw.Draw(wave_band)
    wx = -160 + phase * 840.0
    wd.polygon([(wx, 0), (wx + 66, 0), (wx - 110, H), (wx - 176, H)], fill=255)
    wave_band = wave_band.filter(ImageFilter.GaussianBlur(14))
    plasma_alpha = ImageChops.multiply(layers["tube_ring"], wave_band)
    canvas.alpha_composite(_tint_alpha(plasma_alpha, (255, 255, 255), 0.95))

    if bob != 0:
        shifted = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        shifted.alpha_composite(canvas, (0, bob))
        canvas.close()
        return shifted
    return canvas


def _stream_encode_to_webm(
    layers: dict[str, Any],
    *,
    theme_key: str,
    fps: int = 15,
    num_frames: int = 30,
) -> bytes | None:
    """Zero-Buffer Streaming VP9 Encoder (1 MB/frame into 1-thread FFmpeg -> <45 MB RAM on Render 512MB!)."""
    ff = resolve_ffmpeg_executable()
    if not ff:
        return None

    _free_glibc_heap()
    ws_mb = _read_cgroup_working_set_mb()
    if ws_mb > 435.0:
        logger.warning("Skipping FFmpeg VP9 due to tight RAM (%.1f MB); serving HD Neon WebP.", ws_mb)
        return None

    with tempfile.TemporaryDirectory(prefix="elisha_neon_webm_") as td:
        out_path = Path(td) / "neon_sticker.webm"
        cmd = [
            ff,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-threads", "1",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgba",
            "-s", "512x512",
            "-r", str(fps),
            "-i", "pipe:0",
            "-c:v", "libvpx-vp9",
            "-pix_fmt", "yuva420p",
            "-auto-alt-ref", "0",
            "-lag-in-frames", "0",
            "-row-mt", "0",
            "-threads", "1",
            "-b:v", "420k",
            "-crf", "33",
            "-deadline", "realtime",
            "-cpu-used", "6",
            "-an",
            "-f", "webm",
            str(out_path),
        ]
        proc = None
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert proc.stdin is not None
            for idx in range(num_frames):
                ph = idx / float(num_frames)
                fr = _compose_neon_frame(layers, theme_key=theme_key, phase=ph)
                proc.stdin.write(fr.tobytes())
                fr.close()
            proc.stdin.close()
            _, err_b = proc.communicate(timeout=28)
            if proc.returncode == 0 and out_path.is_file():
                data = out_path.read_bytes()
                if 1024 < len(data) <= 254 * 1024:
                    return data
            elif err_b:
                logger.warning("FFmpeg Neon WebM stderr: %s", err_b.decode("utf-8", errors="ignore")[:180])
        except Exception as exc:
            logger.warning("FFmpeg Neon WebM failed: %s", exc)
            if proc is not None and proc.poll() is None:
                try:
                    proc.kill()
                    proc.wait(timeout=3)
                except Exception:
                    pass
        finally:
            _free_glibc_heap()
    return None


def generate_realistic_sticker(
    text: str,
    *,
    author_name: str = "",
    author_handle: str = "",
    avatar_bytes: bytes | None = None,
    photo_bytes: bytes | None = None,
    theme: str = "pink",
    animated: bool = True,
) -> tuple[bytes, str, str]:
    """Generate a Pure Floating Hollow Neon Tube Moving Sticker (`.webm`) or HD Static fallback (`.webp`).

    Returns `(file_bytes, filename, format_tag)` where `format_tag` is `'webm'` or `'webp'`.
    """
    theme_key = THEME_ALIASES.get(str(theme or "pink").strip().lower(), "pink")
    seed_val = int(hashlib.md5(f"{text}|{theme_key}".encode("utf-8")).hexdigest()[:6], 16)

    if photo_bytes:
        layers = _build_neon_photo_layers(photo_bytes, caption_text=text)
    else:
        layers = _build_hollow_neon_text_masks(text, seed_val=seed_val)

    try:
        if animated and resolve_ffmpeg_executable() is not None:
            webm_bytes = _stream_encode_to_webm(layers, theme_key=theme_key, fps=15, num_frames=30)
            if webm_bytes:
                return webm_bytes, "elisha_neon_moving.webm", "webm"

        hero = _compose_neon_frame(layers, theme_key=theme_key, phase=0.20)
        buf = io.BytesIO()
        hero.save(buf, format="WEBP", quality=92, method=6)
        hero.close()
        return buf.getvalue(), "elisha_neon_sticker.webp", "webp"
    finally:
        for v in layers.values():
            if isinstance(v, Image.Image):
                try:
                    v.close()
                except Exception:
                    pass
        _free_glibc_heap()

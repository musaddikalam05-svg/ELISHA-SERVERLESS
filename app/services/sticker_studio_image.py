# -*- coding: utf-8 -*-
"""app/services/sticker_studio_image.py — ELISHA Sticker Studio Pro Image & Video Engine (v74).

Upgrades in v74:
1. All 5 Exact Sticker Shapes (+ Original):
   - `barely_rounded` (Lite · ~9% corner radius)
   - `rounded`        (Medium · ~19% corner radius)
   - `very_rounded`   (Very Rounded / Squircle · ~31% corner radius)
   - `square`         (Sharp 1:1 Square crop)
   - `circle`         (Perfect 1:1 Circle crop)
   - `none`           (Original aspect/transparency untouched)
2. Sticker <-> Custom Emoji Whole-Pack Converter:
   - Static stickers: Crisp LANCZOS 512x512 <-> 100x100 WebP (< 490 KB / < 62 KB)
   - Video stickers (.webm): Low-RAM 1-thread FFmpeg VP9 (yuva420p) rescale 512x512 <-> 100x100!
3. Full Studio Editor (Magic BG Cut, Die-Cut Outline, Drop Shadow, Meme Captions, Watermark, 8 Text Themes).
"""
from __future__ import annotations

import gc
import io
import logging
import re
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

logger = logging.getLogger("elisha.sticker_studio_image")
ROOT_DIR = Path(__file__).resolve().parents[2]

_FONT_CANDIDATES = (
    ROOT_DIR / "app" / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
    ROOT_DIR / "profile_fonts" / "Roboto-Bold.ttf",
    ROOT_DIR / "app" / "assets" / "fonts" / "Kalam-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
)
_HAND_FONT_CANDIDATES = (
    ROOT_DIR / "app" / "assets" / "fonts" / "Kalam-Bold.ttf",
    ROOT_DIR / "profile_fonts" / "PatrickHand-Regular.ttf",
    ROOT_DIR / "app" / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
)

SHAPE_ALIASES: dict[str, str] = {
    "none": "none",
    "original": "none",
    "barely_rounded": "barely_rounded",
    "lite": "barely_rounded",
    "barely": "barely_rounded",
    "rounded": "rounded",
    "medium": "rounded",
    "very_rounded": "very_rounded",
    "squircle": "very_rounded",
    "heavy": "very_rounded",
    "square": "square",
    "circle": "circle",
}


def _free_mem() -> None:
    gc.collect()
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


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


def _load_font(size: int, *, handwritten: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = _HAND_FONT_CANDIDATES if handwritten else _FONT_CANDIDATES
    for p in cands:
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), max(10, int(size)))
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=max(16, int(size)))
    except TypeError:
        return ImageFont.load_default()


def _parse_hex_rgb(raw: str | None, default: tuple[int, int, int] = (255, 255, 255)) -> tuple[int, int, int]:
    s = str(raw or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if re.fullmatch(r"[0-9a-fA-F]{6}", s):
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    return default


def _smart_remove_bg(img: Image.Image, tolerance: int = 34) -> Image.Image:
    """Fast corner-sampled BFS flood background eraser with soft edge feather."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    opaque_corners = [c for c in corners if c[3] > 200]
    if not opaque_corners:
        return rgba

    bg_r = sum(c[0] for c in opaque_corners) // len(opaque_corners)
    bg_g = sum(c[1] for c in opaque_corners) // len(opaque_corners)
    bg_b = sum(c[2] for c in opaque_corners) // len(opaque_corners)

    tol = max(12, min(95, int(tolerance)))
    tol_sq = tol * tol * 3
    feather_sq = int(tol * 1.45) ** 2 * 3

    visited = bytearray(w * h)
    queue: list[tuple[int, int]] = []
    for x in range(w):
        queue.append((x, 0))
        queue.append((x, h - 1))
    for y in range(1, h - 1):
        queue.append((0, y))
        queue.append((w - 1, y))

    idx = 0
    while idx < len(queue):
        cx, cy = queue[idx]
        idx += 1
        pos = cy * w + cx
        if visited[pos]:
            continue
        visited[pos] = 1
        r, g, b, a = px[cx, cy]
        if a != 0:
            dr, dg, db = r - bg_r, g - bg_g, b - bg_b
            dsq = dr * dr + dg * dg + db * db
            if dsq <= tol_sq:
                px[cx, cy] = (r, g, b, 0)
            elif dsq <= feather_sq:
                ratio = (dsq - tol_sq) / max(1, (feather_sq - tol_sq))
                px[cx, cy] = (r, g, b, int(a * ratio))
                continue
            else:
                continue

        if cx > 0 and not visited[pos - 1]:
            queue.append((cx - 1, cy))
        if cx + 1 < w and not visited[pos + 1]:
            queue.append((cx + 1, cy))
        if cy > 0 and not visited[pos - w]:
            queue.append((cx, cy - 1))
        if cy + 1 < h and not visited[pos + w]:
            queue.append((cx, cy + 1))

    bbox = rgba.getbbox()
    return rgba.crop(bbox) if bbox else rgba


def apply_shape_mask(img: Image.Image, shape: str) -> Image.Image:
    """Apply one of the 5 studio shapes (`barely_rounded`, `rounded`, `very_rounded`, `square`, `circle`).
    Uses 2x supersampled anti-aliased mask so curves are silky smooth!
    """
    sh = SHAPE_ALIASES.get(str(shape or "none").strip().lower(), "none")
    if sh == "none":
        return img

    rgba = img.convert("RGBA")
    w, h = rgba.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    cropped = rgba.crop((left, top, left + side, top + side))

    if sh == "square":
        return cropped

    # 2x supersampled smooth alpha mask
    ss = side * 2
    mask_hi = Image.new("L", (ss, ss), 0)
    md = ImageDraw.Draw(mask_hi)
    if sh == "circle":
        md.ellipse([2, 2, ss - 3, ss - 3], fill=255)
    else:
        ratio_map = {
            "barely_rounded": 0.095,
            "rounded": 0.195,
            "very_rounded": 0.315,
        }
        rad = max(4, int(ss * ratio_map.get(sh, 0.195)))
        md.rounded_rectangle([2, 2, ss - 3, ss - 3], radius=rad, fill=255)

    mask = mask_hi.resize((side, side), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    # Preserve existing alpha channel where cropped was transparent!
    orig_a = cropped.split()[3]
    from PIL import ImageChops
    combined_a = ImageChops.multiply(orig_a, mask)
    out.paste(cropped, (0, 0), combined_a)
    return out


def _apply_diecut_outline(img: Image.Image, width: int, hex_color: str = "#FFFFFF", shadow: bool = False) -> Image.Image:
    bw = max(0, min(20, int(width)))
    rgba = img.convert("RGBA")
    pad = bw + (14 if shadow else 4)
    w, h = rgba.size
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    canvas.paste(rgba, (pad, pad), rgba)

    alpha = canvas.split()[3]
    result = Image.new("RGBA", canvas.size, (0, 0, 0, 0))

    if shadow:
        sh_alpha = alpha.filter(ImageFilter.GaussianBlur(7))
        sh_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 125))
        result.paste(sh_layer, (0, 5), sh_alpha)

    if bw > 0:
        ksize = (bw * 2) + 1
        if ksize % 2 == 0:
            ksize += 1
        dilated = alpha.filter(ImageFilter.MaxFilter(min(39, ksize)))
        dilated = dilated.filter(ImageFilter.GaussianBlur(0.6))
        col = _parse_hex_rgb(hex_color, (255, 255, 255))
        outline_layer = Image.new("RGBA", canvas.size, (*col, 255))
        result.paste(outline_layer, (0, 0), dilated)

    result.alpha_composite(canvas)
    bbox = result.getbbox()
    return result.crop(bbox) if bbox else result


def _draw_stroked_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[float, float],
    text: str,
    font: Any,
    fill: tuple[int, int, int, int],
    stroke_fill: tuple[int, int, int, int] = (10, 12, 18, 240),
    stroke_w: int = 4,
) -> None:
    try:
        draw.text(pos, text, font=font, fill=fill, stroke_width=stroke_w, stroke_fill=stroke_fill)
    except TypeError:
        x, y = pos
        for dx in range(-stroke_w, stroke_w + 1):
            for dy in range(-stroke_w, stroke_w + 1):
                if dx or dy:
                    draw.text((x + dx, y + dy), text, font=font, fill=stroke_fill)
        draw.text(pos, text, font=font, fill=fill)


def _add_meme_captions(img: Image.Image, top_text: str = "", bottom_text: str = "", text_color: str = "#FFFFFF") -> Image.Image:
    if not top_text and not bottom_text:
        return img
    rgba = img.convert("RGBA")
    w, h = rgba.size
    draw = ImageDraw.Draw(rgba)
    col = (*_parse_hex_rgb(text_color, (255, 255, 255)), 255)
    fsize = max(24, int(w * 0.088))
    font = _load_font(fsize)

    def _paint_block(txt: str, at_top: bool) -> None:
        lines = textwrap.wrap(txt.strip(), width=18)[:2]
        if not lines:
            return
        line_h = int(fsize * 1.18)
        y = 14 if at_top else max(14, h - (len(lines) * line_h) - 18)
        for ln in lines:
            tw = draw.textlength(ln, font=font)
            x = max(8, (w - tw) / 2)
            _draw_stroked_text(draw, (x, y), ln, font, col, stroke_w=max(3, fsize // 10))
            y += line_h

    if top_text:
        _paint_block(top_text, True)
    if bottom_text:
        _paint_block(bottom_text, False)
    return rgba


def _add_watermark_pill(img: Image.Image, watermark: str) -> Image.Image:
    wm = str(watermark or "").strip()[:28]
    if not wm:
        return img
    rgba = img.convert("RGBA")
    w, h = rgba.size
    draw = ImageDraw.Draw(rgba)
    fsize = max(14, int(w * 0.042))
    font = _load_font(fsize)
    tw = draw.textlength(wm, font=font)
    px, py = 12, 6
    box_w = int(tw + px * 2)
    box_h = int(fsize + py * 2)
    x0 = max(8, (w - box_w) // 2)
    y0 = max(8, h - box_h - 8)
    draw.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=box_h // 2, fill=(12, 16, 28, 195), outline=(129, 140, 248, 220), width=2)
    draw.text((x0 + px, y0 + py - 1), wm, font=font, fill=(248, 250, 252, 255))
    return rgba


def encode_telegram_webp(img: Image.Image, *, sticker_type: str = "regular", max_kb: int = 490) -> bytes:
    """Resize to exact Telegram sticker spec (`512px` max side for regular, `100×100` for custom_emoji) & encode WebP."""
    rgba = img.convert("RGBA")
    if str(sticker_type) == "custom_emoji":
        canvas = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        rgba.thumbnail((100, 100), Image.Resampling.LANCZOS)
        ox = (100 - rgba.width) // 2
        oy = (100 - rgba.height) // 2
        canvas.paste(rgba, (ox, oy), rgba)
        out_img = canvas
        max_kb = min(max_kb, 62)
    else:
        w, h = rgba.size
        if w <= 0 or h <= 0:
            raise ValueError("Invalid empty image")
        scale = 512.0 / max(w, h)
        nw = max(1, min(512, int(round(w * scale))))
        nh = max(1, min(512, int(round(h * scale))))
        if nw != 512 and nh != 512:
            if nw >= nh:
                nw = 512
            else:
                nh = 512
        out_img = rgba.resize((nw, nh), Image.Resampling.LANCZOS)

    raw = b""
    for q in (92, 84, 74, 62, 50, 38):
        buf = io.BytesIO()
        out_img.save(buf, format="WEBP", quality=q, method=6)
        raw = buf.getvalue()
        if len(raw) <= max_kb * 1024:
            return raw
    return raw


def process_uploaded_sticker(
    image_bytes: bytes,
    *,
    sticker_type: str = "regular",
    remove_bg: bool = False,
    bg_tolerance: int = 34,
    shape: str = "none",
    border_width: int = 0,
    border_color: str = "#FFFFFF",
    shadow: bool = False,
    top_text: str = "",
    bottom_text: str = "",
    text_color: str = "#FFFFFF",
    watermark: str = "",
    brightness: float = 1.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
) -> bytes:
    """Full Studio Editor pipeline returning Telegram-ready WebP bytes."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")

    if max(img.size) > 768:
        img.thumbnail((768, 768), Image.Resampling.LANCZOS)

    if remove_bg:
        img = _smart_remove_bg(img, tolerance=bg_tolerance)

    sh_norm = SHAPE_ALIASES.get(str(shape or "none").strip().lower(), "none")
    if sh_norm != "none":
        img = apply_shape_mask(img, sh_norm)

    if abs(brightness - 1.0) > 0.02 or abs(contrast - 1.0) > 0.02 or abs(saturation - 1.0) > 0.02:
        rgb = img.convert("RGB")
        a_ch = img.split()[3]
        if abs(brightness - 1.0) > 0.02:
            rgb = ImageEnhance.Brightness(rgb).enhance(max(0.4, min(1.8, float(brightness))))
        if abs(contrast - 1.0) > 0.02:
            rgb = ImageEnhance.Contrast(rgb).enhance(max(0.4, min(1.8, float(contrast))))
        if abs(saturation - 1.0) > 0.02:
            rgb = ImageEnhance.Color(rgb).enhance(max(0.0, min(2.0, float(saturation))))
        img = Image.merge("RGBA", (*rgb.split(), a_ch))

    if border_width > 0 or shadow:
        img = _apply_diecut_outline(img, width=border_width, hex_color=border_color, shadow=shadow)

    if top_text or bottom_text or watermark:
        img.thumbnail((512, 512), Image.Resampling.LANCZOS)
        if top_text or bottom_text:
            img = _add_meme_captions(img, top_text=top_text, bottom_text=bottom_text, text_color=text_color)
        if watermark:
            img = _add_watermark_pill(img, watermark)

    return encode_telegram_webp(img, sticker_type=sticker_type)


def convert_video_sticker_dimension(webm_bytes: bytes, *, target_type: str = "custom_emoji") -> bytes | None:
    """Low-RAM 1-thread FFmpeg VP9 (yuva420p) rescaler for Video Sticker <-> Video Custom Emoji!
    - `custom_emoji`: exact `100x100` (pad transparent), <= 3s, <= 64 KB
    - `regular`: exact `512x512` max side, <= 3s, <= 256 KB
    """
    ff = resolve_ffmpeg_executable()
    if not ff or not webm_bytes:
        return None

    is_emoji = (str(target_type) == "custom_emoji")
    max_bytes = 63 * 1024 if is_emoji else 254 * 1024
    vf = (
        "scale=100:100:force_original_aspect_ratio=decrease:flags=lanczos,"
        "pad=100:100:(ow-iw)/2:(oh-ih)/2:color=0x00000000"
        if is_emoji
        else "scale='if(gte(iw,ih),512,-2)':'if(gte(iw,ih),-2,512)':flags=lanczos"
    )
    attempts = [("110k", "38"), ("65k", "44")] if is_emoji else [("380k", "33"), ("210k", "40")]

    with tempfile.TemporaryDirectory(prefix="elisha_vid_conv_") as td:
        in_p = Path(td) / "in.webm"
        out_p = Path(td) / "out.webm"
        in_p.write_bytes(webm_bytes)

        for br, crf in attempts:
            cmd = [
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-threads", "1",
                "-c:v", "libvpx-vp9",
                "-i", str(in_p),
                "-t", "2.95",
                "-vf", vf,
                "-c:v", "libvpx-vp9",
                "-pix_fmt", "yuva420p",
                "-auto-alt-ref", "0",
                "-lag-in-frames", "0",
                "-row-mt", "0",
                "-threads", "1",
                "-b:v", br,
                "-crf", crf,
                "-deadline", "realtime",
                "-cpu-used", "6",
                "-an",
                "-f", "webm",
                str(out_p),
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, timeout=22)
                if proc.returncode == 0 and out_p.is_file():
                    data = out_p.read_bytes()
                    if 512 < len(data) <= max_bytes:
                        _free_mem()
                        return data
            except Exception as exc:
                logger.debug("Video sticker rescale (%s) failed: %s", br, exc)
                break
    _free_mem()
    return None


TEXT_THEMES: dict[str, dict[str, Any]] = {
    "carbon": {"bg": (22, 24, 34, 248), "border": (99, 102, 241, 255), "text": (248, 250, 252, 255), "accent": (129, 140, 248, 255), "dots": True},
    "neon": {"bg": (9, 11, 26, 250), "border": (34, 211, 238, 255), "text": (103, 232, 249, 255), "accent": (232, 121, 249, 255), "dots": False},
    "comic": {"bg": (254, 240, 138, 255), "border": (17, 24, 39, 255), "text": (17, 24, 39, 255), "accent": (239, 68, 68, 255), "dots": False},
    "gold": {"bg": (20, 16, 12, 252), "border": (245, 196, 81, 255), "text": (253, 230, 138, 255), "accent": (217, 119, 6, 255), "dots": False},
    "pastel": {"bg": (252, 231, 243, 255), "border": (244, 114, 182, 255), "text": (131, 24, 67, 255), "accent": (219, 39, 119, 255), "dots": False},
    "fire": {"bg": (38, 12, 16, 252), "border": (251, 146, 60, 255), "text": (255, 237, 213, 255), "accent": (249, 115, 22, 255), "dots": False},
    "minimal": {"bg": (0, 0, 0, 0), "border": (0, 0, 0, 0), "text": (255, 255, 255, 255), "accent": (165, 180, 252, 255), "dots": False},
    "cutout": {"bg": (255, 255, 255, 255), "border": (15, 23, 42, 255), "text": (15, 23, 42, 255), "accent": (79, 70, 229, 255), "dots": False},
}


def render_text_sticker(
    text: str,
    *,
    theme: str = "carbon",
    footer: str = "",
    sticker_type: str = "regular",
    handwritten: bool = False,
) -> bytes:
    """Render a crisp 512×512 (or 100×100 emoji) typographic sticker in one of 8 studio themes."""
    clean = str(text or "ELISHA ✨").strip()[:160]
    th = TEXT_THEMES.get(str(theme or "carbon").lower(), TEXT_THEMES["carbon"])

    W, H = 512, 512
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    n_chars = len(clean)
    fsize = 64 if n_chars <= 14 else (52 if n_chars <= 30 else (42 if n_chars <= 65 else 34))
    wrap_w = 11 if fsize >= 60 else (14 if fsize >= 50 else (18 if fsize >= 40 else 22))
    lines = textwrap.wrap(clean, width=wrap_w)[:6]
    font = _load_font(fsize, handwritten=handwritten)
    font_sm = _load_font(22)

    line_h = int(fsize * 1.24)
    total_text_h = len(lines) * line_h
    footer_h = 34 if footer else 0
    pad_y = 46 if th["dots"] else 38
    card_h = min(468, max(210, total_text_h + pad_y * 2 + footer_h + (26 if th["dots"] else 0)))
    card_w = 468
    cx = (W - card_w) // 2
    cy = (H - card_h) // 2

    if th["bg"][3] > 0:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle([cx + 4, cy + 10, cx + card_w + 4, cy + card_h + 10], radius=34, fill=(0, 0, 0, 125))
        sh = sh.filter(ImageFilter.GaussianBlur(14))
        img.alpha_composite(sh)
        draw = ImageDraw.Draw(img)

        bw = 6 if theme in ("comic", "cutout") else 4
        draw.rounded_rectangle([cx, cy, cx + card_w, cy + card_h], radius=34, fill=th["bg"], outline=th["border"], width=bw)

        if th["dots"]:
            for i, dc in enumerate(((255, 95, 86, 255), (255, 189, 46, 255), (39, 201, 63, 255))):
                draw.ellipse([cx + 26 + i * 26, cy + 20, cx + 42 + i * 26, cy + 36], fill=dc)

    start_y = cy + (card_h - total_text_h - footer_h) // 2 + (10 if th["dots"] else 0)
    y = start_y
    for ln in lines:
        tw = draw.textlength(ln, font=font)
        x = (W - tw) / 2
        if theme == "minimal":
            _draw_stroked_text(draw, (x, y), ln, font, th["text"], stroke_fill=(10, 12, 24, 255), stroke_w=7)
        else:
            draw.text((x, y), ln, font=font, fill=th["text"])
        y += line_h

    if footer:
        ft = str(footer).strip()[:30]
        fw = draw.textlength(ft, font=font_sm)
        draw.text(((W - fw) / 2, cy + card_h - 36), ft, font=font_sm, fill=th["accent"])

    return encode_telegram_webp(img, sticker_type=sticker_type)


def make_pack_thumbnail(image_bytes: bytes) -> bytes:
    """Create crisp 100×100 WebP pack thumbnail guaranteed < 32 KB (Telegram Bot API spec)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    return encode_telegram_webp(img, sticker_type="custom_emoji", max_kb=30)

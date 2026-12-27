"""app/services/daily_countdown_renderer.py — Ultra-HD Daily Exam Countdown Poster Engine.

Renders crisp 1080x1080 aesthetic countdown posters with:
  - 4 selectable HD themes:
      1) `desk`     — Warm Sunlit Study Desk (wooden flip-board, cream parchment, ECG heartbeat, focus card)
      2) `midnight` — Midnight Neon Executive (dark obsidian glass, glowing flip tiles, neon cyan/coral)
      3) `sunrise`  — Sunrise Golden Hour (warm dawn amber/rose gradient, ivory flip tiles, soft gold)
      4) `emerald`  — Emerald Medical Pro (deep surgical teal/emerald glass, crisp mint tiles)
  - 3D Flip-Calendar digit tiles with metallic binder rings, horizontal split seam & soft drop shadows
  - Vector ECG heartbeat line + heart emblem (zero broken emoji boxes on Termux fonts)
  - Dynamic journey progress bar ("Loading A Future Doctor...")
  - Daily rotating curated motivational quote + Today's Focus mini-checklist strip
  - True RGB-base RGBA compositing for razor-sharp contrast & fast LRU caching
"""
from __future__ import annotations

from collections import OrderedDict
import glob
import io
import os
from datetime import date
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ==============================================================================
# CURATED DAILY QUOTES (auto-rotates deterministically by day-of-year)
# ==============================================================================
DAILY_POSTER_QUOTES: tuple[str, ...] = (
    "Discipline today, a Doctor tomorrow.",
    "Small daily steps create extraordinary ranks.",
    "Your future stethoscope is waiting for your focus today.",
    "Consistency beats intensity when exams draw near.",
    "Every NCERT line revised today is +4 marks earned.",
    "One more chapter, one step closer to the white coat.",
    "Stay calm, solve PYQs, and trust your preparation.",
    "Hard work in silence builds the loudest results.",
    "Good students study; great doctors stay consistent.",
    "Make today count — your future self is watching.",
    "Focus on progress, not perfection. Keep moving.",
    "Winners are built on ordinary days like today.",
    "Revise deeply, practice daily, conquer confidently.",
    "Dream big, study smart, stay unstoppable.",
    "The pain of discipline fades; the pride of selection stays.",
    "Every hour on the desk brings your dream college closer.",
    "Protect your focus — today's effort shapes your rank.",
    "Turn pressure into power, one question at a time.",
    "Patience, practice, and persistence win NEET.",
    "Show up today even when it feels tough.",
)

THEME_LABELS: dict[str, str] = {
    "desk": "🪵 Warm Study Desk",
    "midnight": "🌌 Midnight Neon",
    "sunrise": "🌅 Sunrise Gold",
    "emerald": "🩺 Emerald Medical",
}

THEMES: dict[str, dict[str, Any]] = {
    "desk": {
        "name": "Warm Study Desk",
        "bg_top": (246, 232, 214),
        "bg_mid": (236, 214, 188),
        "bg_bot": (212, 180, 146),
        "glow_tl": (255, 224, 178, 125),
        "glow_br": (218, 152, 98, 90),
        "title_top": (122, 82, 54),
        "title_main": (21, 46, 72),
        "subtitle": (106, 76, 56),
        "accent": (196, 114, 62),
        "heart": (196, 74, 86),
        "line_col": (120, 86, 62, 150),
        "board_bg": (118, 78, 48, 255),
        "board_border": (84, 52, 30, 255),
        "board_hi": (152, 108, 72, 180),
        "ring_col": (42, 34, 30, 255),
        "ring_hi": (180, 162, 145, 230),
        "tile_bg": (252, 249, 242, 255),
        "tile_bot": (240, 234, 222, 255),
        "tile_border": (205, 192, 174, 255),
        "tile_seam": (165, 148, 128, 140),
        "digit_fg": (18, 56, 78, 255),
        "pill_bg": (252, 246, 236, 245),
        "pill_border": (176, 134, 98, 180),
        "pill_fg": (56, 36, 24, 255),
        "quote_fg": (62, 40, 28, 255),
        "panel_bg": (255, 250, 242, 215),
        "panel_border": (186, 148, 114, 165),
        "panel_title": (26, 58, 84, 255),
        "panel_text": (68, 48, 34, 245),
        "prog_track": (156, 122, 92, 70),
        "prog_fill": (28, 88, 118, 245),
        "footer_fg": (82, 54, 36, 220),
        "shadow_alpha": 78,
        "dark": False,
    },
    "midnight": {
        "name": "Midnight Neon",
        "bg_top": (14, 16, 34),
        "bg_mid": (24, 20, 48),
        "bg_bot": (11, 15, 28),
        "glow_tl": (244, 92, 146, 82),
        "glow_br": (56, 189, 248, 76),
        "title_top": (196, 186, 228),
        "title_main": (255, 255, 255),
        "subtitle": (178, 174, 212),
        "accent": (56, 189, 248),
        "heart": (255, 102, 140),
        "line_col": (164, 158, 210, 120),
        "board_bg": (32, 30, 58, 235),
        "board_border": (98, 114, 186, 135),
        "board_hi": (140, 165, 255, 90),
        "ring_col": (18, 20, 38, 255),
        "ring_hi": (132, 204, 255, 230),
        "tile_bg": (22, 26, 48, 255),
        "tile_bot": (16, 19, 38, 255),
        "tile_border": (86, 184, 255, 145),
        "tile_seam": (0, 0, 0, 175),
        "digit_fg": (122, 224, 255, 255),
        "pill_bg": (252, 209, 98, 255),
        "pill_border": (255, 232, 164, 220),
        "pill_fg": (22, 16, 8, 255),
        "quote_fg": (240, 236, 252, 245),
        "panel_bg": (255, 255, 255, 16),
        "panel_border": (255, 255, 255, 48),
        "panel_title": (255, 136, 178, 255),
        "panel_text": (228, 226, 246, 240),
        "prog_track": (255, 255, 255, 28),
        "prog_fill": (244, 114, 162, 245),
        "footer_fg": (182, 178, 214, 210),
        "shadow_alpha": 115,
        "dark": True,
    },
    "sunrise": {
        "name": "Sunrise Gold",
        "bg_top": (42, 20, 38),
        "bg_mid": (78, 34, 52),
        "bg_bot": (34, 18, 34),
        "glow_tl": (251, 146, 60, 108),
        "glow_br": (244, 114, 182, 82),
        "title_top": (254, 215, 170),
        "title_main": (255, 250, 242),
        "subtitle": (253, 198, 164),
        "accent": (251, 191, 36),
        "heart": (255, 118, 138),
        "line_col": (253, 186, 116, 135),
        "board_bg": (58, 26, 44, 240),
        "board_border": (251, 146, 60, 145),
        "board_hi": (254, 215, 170, 95),
        "ring_col": (34, 16, 28, 255),
        "ring_hi": (253, 210, 132, 230),
        "tile_bg": (255, 248, 238, 255),
        "tile_bot": (244, 232, 216, 255),
        "tile_border": (251, 184, 110, 215),
        "tile_seam": (168, 128, 102, 140),
        "digit_fg": (88, 26, 42, 255),
        "pill_bg": (251, 191, 36, 255),
        "pill_border": (254, 240, 138, 220),
        "pill_fg": (36, 16, 10, 255),
        "quote_fg": (255, 244, 230, 245),
        "panel_bg": (255, 246, 236, 22),
        "panel_border": (253, 186, 116, 80),
        "panel_title": (253, 206, 124, 255),
        "panel_text": (252, 236, 224, 242),
        "prog_track": (255, 255, 255, 32),
        "prog_fill": (251, 146, 60, 245),
        "footer_fg": (242, 204, 182, 210),
        "shadow_alpha": 105,
        "dark": True,
    },
    "emerald": {
        "name": "Emerald Medical",
        "bg_top": (10, 26, 28),
        "bg_mid": (14, 42, 42),
        "bg_bot": (9, 20, 26),
        "glow_tl": (52, 211, 153, 86),
        "glow_br": (45, 212, 191, 72),
        "title_top": (167, 243, 208),
        "title_main": (255, 255, 255),
        "subtitle": (153, 226, 204),
        "accent": (52, 211, 153),
        "heart": (74, 222, 160),
        "line_col": (110, 231, 183, 125),
        "board_bg": (16, 48, 46, 240),
        "board_border": (52, 211, 153, 135),
        "board_hi": (167, 243, 208, 85),
        "ring_col": (8, 24, 24, 255),
        "ring_hi": (110, 231, 183, 230),
        "tile_bg": (236, 253, 245, 255),
        "tile_bot": (218, 244, 232, 255),
        "tile_border": (52, 211, 153, 195),
        "tile_seam": (110, 168, 144, 145),
        "digit_fg": (10, 62, 54, 255),
        "pill_bg": (52, 211, 153, 255),
        "pill_border": (167, 243, 208, 220),
        "pill_fg": (8, 28, 22, 255),
        "quote_fg": (236, 253, 245, 245),
        "panel_bg": (255, 255, 255, 16),
        "panel_border": (52, 211, 153, 72),
        "panel_title": (110, 231, 183, 255),
        "panel_text": (222, 248, 238, 240),
        "prog_track": (255, 255, 255, 28),
        "prog_fill": (52, 211, 153, 245),
        "footer_fg": (167, 228, 208, 210),
        "shadow_alpha": 110,
        "dark": True,
    },
}

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_PNG_CACHE: OrderedDict[tuple[Any, ...], bytes] = OrderedDict()
_PNG_CACHE_MAX = 48


def _find_font_path(style: str = "regular") -> str | None:
    if style == "bold":
        cands = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/system/fonts/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
            "/usr/share/fonts/GoogleSans-Regular.ttf",
        ]
    elif style == "italic":
        cands = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSerif-Italic.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Oblique.ttf",
            "/system/fonts/Roboto-Italic.ttf",
            "/usr/share/fonts/opentype/urw-base35/C059-Italic.otf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Italic.otf",
        ]
    elif style == "serif_bold":
        cands = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf",
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/opentype/urw-base35/C059-Bold.otf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
        ]
    else:
        cands = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/system/fonts/Roboto-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/GoogleSans-Regular.ttf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf",
        ]
    for p in cands:
        if os.path.isfile(p):
            return p
    for pat in (
        "/data/data/com.termux/files/usr/share/fonts/**/*.ttf",
        "/system/fonts/*.ttf",
        "/usr/share/fonts/**/*.ttf",
        "/usr/share/fonts/**/*.otf",
    ):
        found = sorted(glob.glob(pat, recursive=True))
        if found:
            return found[0]
    return None


def _get_font(size: int, style: str = "regular") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (style, int(size))
    if key not in _FONT_CACHE:
        fp = _find_font_path(style)
        if fp:
            try:
                _FONT_CACHE[key] = ImageFont.truetype(fp, size)
            except Exception:
                _FONT_CACHE[key] = ImageFont.load_default()
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _tw(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    b = draw.textbbox((0, 0), text, font=font)
    return float(b[2] - b[0])


def _th(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    b = draw.textbbox((0, 0), text, font=font)
    return float(b[3] - b[1])


def _center_text(draw: ImageDraw.ImageDraw, cx: float, y: float, text: str, font, fill) -> None:
    w = _tw(draw, text, font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)


def _truncate(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> str:
    if _tw(draw, text, font) <= max_w:
        return text
    s = text
    while len(s) > 4 and _tw(draw, s.rstrip() + "...", font) > max_w:
        s = s[:-1]
    return s.rstrip() + "..."


def _make_bg_rgb(w: int, h: int, th: dict[str, Any]) -> Image.Image:
    c1, c2, c3 = th["bg_top"], th["bg_mid"], th["bg_bot"]
    col = Image.new("RGBA", (1, h))
    px = col.load()
    mid = h // 2
    for y in range(h):
        if y <= mid:
            t = y / max(1, mid)
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
        else:
            t = (y - mid) / max(1, h - mid)
            r = int(c2[0] + (c3[0] - c2[0]) * t)
            g = int(c2[1] + (c3[1] - c2[1]) * t)
            b = int(c2[2] + (c3[2] - c2[2]) * t)
        px[0, y] = (r, g, b, 255)
    bg = col.resize((w, h), Image.Resampling.BILINEAR)

    sw, sh = w // 4, h // 4
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-sw * 0.22, -sh * 0.16, sw * 0.72, sh * 0.48), fill=th["glow_tl"])
    gd.ellipse((sw * 0.34, sh * 0.52, sw * 1.24, sh * 1.18), fill=th["glow_br"])
    glow = glow.filter(ImageFilter.GaussianBlur(radius=34)).resize((w, h), Image.Resampling.BILINEAR)
    return Image.alpha_composite(bg, glow).convert("RGB")


def _draw_ecg_heart_divider(draw: ImageDraw.ImageDraw, cx: int, cy: int, th: dict[str, Any]) -> None:
    """Draw a sleek medical ECG heartbeat line with a center vector heart."""
    lc = th["line_col"]
    hc = (*th["heart"], 240)
    # Left straight line -> ECG pulse -> gap for heart -> ECG pulse -> right straight line
    left_pts = [
        (cx - 290, cy), (cx - 108, cy),
        (cx - 94, cy - 10), (cx - 84, cy + 8),
        (cx - 72, cy - 28), (cx - 58, cy + 20),
        (cx - 46, cy - 6), (cx - 34, cy),
    ]
    right_pts = [
        (cx + 34, cy), (cx + 46, cy - 6),
        (cx + 58, cy + 20), (cx + 72, cy - 28),
        (cx + 84, cy + 8), (cx + 94, cy - 10),
        (cx + 108, cy), (cx + 290, cy),
    ]
    draw.line(left_pts, fill=lc, width=3, joint="curve")
    draw.line(right_pts, fill=lc, width=3, joint="curve")

    # Vector heart at center (cx, cy)
    r = 8
    draw.ellipse((cx - 15, cy - 11, cx - 15 + 2 * r, cy - 11 + 2 * r), fill=hc)
    draw.ellipse((cx - 1, cy - 11, cx - 1 + 2 * r, cy - 11 + 2 * r), fill=hc)
    draw.polygon([(cx - 15, cy - 2), (cx + 15, cy - 2), (cx, cy + 14)], fill=hc)


def _draw_checkmark(draw: ImageDraw.ImageDraw, x: int, y: int, accent: tuple[int, int, int]) -> None:
    draw.rounded_rectangle((x, y, x + 22, y + 22), radius=5, outline=(*accent, 230), width=2)
    draw.line([(x + 5, y + 11), (x + 9, y + 16), (x + 17, y + 6)], fill=(*accent, 255), width=3)


def get_daily_poster_quote(today: date, custom_quote: str = "") -> str:
    cq = (custom_quote or "").strip()
    if cq:
        return cq
    idx = today.toordinal() % len(DAILY_POSTER_QUOTES)
    return DAILY_POSTER_QUOTES[idx]


def render_countdown_poster_png(
    *,
    exam_name: str,
    target_date: date,
    today: date,
    start_date: date | None = None,
    theme_key: str = "desk",
    custom_quote: str = "",
    group_brand: str = "ELISHA STUDY TRACKER",
) -> bytes:
    """Render a 1080x1080 HD Daily Countdown Poster PNG."""
    tkey = theme_key if theme_key in THEMES else "desk"
    days_left = max(0, (target_date - today).days)
    quote_txt = get_daily_poster_quote(today, custom_quote)
    s_date = start_date or date.fromordinal(target_date.toordinal() - 365)
    total_span = max(1, (target_date - s_date).days)
    elapsed = max(0, min(total_span, (today - s_date).days))
    pct = int(round((elapsed / total_span) * 100))

    cache_key = (
        "cd_poster_v1",
        tkey,
        exam_name,
        target_date.isoformat(),
        today.isoformat(),
        pct,
        quote_txt,
        group_brand,
    )
    if cache_key in _PNG_CACHE:
        _PNG_CACHE.move_to_end(cache_key)
        return _PNG_CACHE[cache_key]

    th = THEMES[tkey]
    W = H = 1080
    CX = W // 2
    PAD = 64

    img = _make_bg_rgb(W, H, th)
    draw = ImageDraw.Draw(img, "RGBA")

    # Fonts
    f_top_sub = _get_font(34, "italic")
    f_exam = _get_font(96, "bold")
    f_tagline = _get_font(21, "bold")
    f_digit = _get_font(168, "bold")
    f_pill = _get_font(30, "bold")
    f_quote = _get_font(34, "italic")
    f_card_h = _get_font(23, "bold")
    f_card_b = _get_font(22, "regular")
    f_meta = _get_font(22, "bold")
    f_foot = _get_font(19, "bold")

    # Subtle outer double-frame border for luxury print-poster feel
    frame_col = (255, 255, 255, 34) if th["dark"] else (120, 84, 56, 48)
    draw.rounded_rectangle((26, 26, W - 26, H - 26), radius=34, outline=frame_col, width=2)

    # 1. Top Header ("Countdown to" + HUGE EXAM NAME)
    _center_text(draw, CX, 56, "Countdown to", f_top_sub, (*th["title_top"], 245))
    exam_clean = (exam_name or "NEET 2027").strip().upper()
    # Shrink headline font slightly if exam title is long
    cur_ef = f_exam
    if _tw(draw, exam_clean, cur_ef) > W - 140:
        cur_ef = _get_font(74, "bold")
    if _tw(draw, exam_clean, cur_ef) > W - 140:
        cur_ef = _get_font(58, "bold")
    _center_text(draw, CX, 102, _truncate(draw, exam_clean, cur_ef, W - 130), cur_ef, (*th["title_main"], 255))

    _center_text(
        draw,
        CX,
        214,
        "SAME EFFORTS.   A BRIGHTER TOMORROW.",
        f_tagline,
        (*th["subtitle"], 225),
    )

    # 2. Medical ECG Heartbeat Divider
    _draw_ecg_heart_divider(draw, CX, 270, th)

    # 3. 3D Wooden / Glass Flip-Calendar Board
    digits_str = f"{days_left:03d}" if days_left < 1000 else str(days_left)
    n_tiles = len(digits_str)
    TILE_W = 204 if n_tiles <= 3 else 166
    TILE_H = 248 if n_tiles <= 3 else 224
    TILE_GAP = 26 if n_tiles <= 3 else 18
    total_tiles_w = n_tiles * TILE_W + (n_tiles - 1) * TILE_GAP
    BOARD_W = total_tiles_w + 88
    BOARD_H = TILE_H + 88
    BX1 = CX - BOARD_W // 2
    BY1 = 314
    BX2 = BX1 + BOARD_W
    BY2 = BY1 + BOARD_H

    # Board soft drop shadow
    draw.rounded_rectangle((BX1 + 10, BY1 + 16, BX2 + 10, BY2 + 16), radius=34, fill=(0, 0, 0, th["shadow_alpha"]))
    # Board body + top bevel highlight
    draw.rounded_rectangle((BX1, BY1, BX2, BY2), radius=32, fill=th["board_bg"], outline=th["board_border"], width=3)
    draw.line([(BX1 + 32, BY1 + 4), (BX2 - 32, BY1 + 4)], fill=th["board_hi"], width=3)

    # Draw each Flip Tile
    start_tx = CX - total_tiles_w // 2
    ty = BY1 + 44
    d_font = f_digit if n_tiles <= 3 else _get_font(140, "bold")
    for idx, ch in enumerate(digits_str):
        tx = start_tx + idx * (TILE_W + TILE_GAP)
        # Tile drop shadow
        draw.rounded_rectangle((tx + 5, ty + 9, tx + TILE_W + 5, ty + TILE_H + 9), radius=22, fill=(0, 0, 0, th["shadow_alpha"] // 2 + 25))
        # Tile upper & lower half (subtle 3D flip contrast)
        draw.rounded_rectangle((tx, ty, tx + TILE_W, ty + TILE_H), radius=20, fill=th["tile_bg"], outline=th["tile_border"], width=2)
        mid_y = ty + TILE_H // 2
        draw.rounded_rectangle((tx + 2, mid_y, tx + TILE_W - 2, ty + TILE_H - 2), radius=18, fill=th["tile_bot"])
        # Flip split seam line + tiny hinge notches
        draw.line([(tx + 4, mid_y), (tx + TILE_W - 4, mid_y)], fill=th["tile_seam"], width=3)
        draw.rectangle((tx + 2, mid_y - 7, tx + 10, mid_y + 7), fill=th["board_bg"])
        draw.rectangle((tx + TILE_W - 10, mid_y - 7, tx + TILE_W - 2, mid_y + 7), fill=th["board_bg"])

        # Top metallic binder ring
        rx = tx + TILE_W // 2
        draw.ellipse((rx - 13, ty + 10, rx + 13, ty + 32), fill=th["board_bg"])
        draw.rounded_rectangle((rx - 9, ty - 22, rx + 9, ty + 24), radius=8, fill=th["ring_col"], outline=th["ring_hi"], width=2)
        draw.line([(rx - 3, ty - 16), (rx - 3, ty + 16)], fill=th["ring_hi"], width=2)

        # Crisp Centered Digit
        bbox = draw.textbbox((0, 0), ch, font=d_font)
        dw = bbox[2] - bbox[0]
        dh = bbox[3] - bbox[1]
        dx = tx + (TILE_W - dw) / 2 - bbox[0]
        dy = ty + (TILE_H - dh) / 2 - bbox[1] + 6
        draw.text((dx, dy), ch, font=d_font, fill=th["digit_fg"])

    # 4. "DAYS LEFT" / "EXAM DAY!" Ribbon Pill Overlapping Board Bottom
    if days_left == 0:
        pill_lbl = "EXAM DAY  ·  ALL THE BEST!"
    elif days_left == 1:
        pill_lbl = "1  DAY  LEFT"
    else:
        pill_lbl = "D A Y S   L E F T"
    pw = max(360, int(_tw(draw, pill_lbl, f_pill) + 74))
    ph = 56
    px1 = CX - pw // 2
    py1 = BY2 - 26
    draw.rounded_rectangle((px1 + 3, py1 + 6, px1 + pw + 3, py1 + ph + 6), radius=28, fill=(0, 0, 0, th["shadow_alpha"] // 2 + 15))
    draw.rounded_rectangle((px1, py1, px1 + pw, py1 + ph), radius=28, fill=th["pill_bg"], outline=th["pill_border"], width=2)
    _center_text(draw, CX, py1 + 10, pill_lbl, f_pill, th["pill_fg"])

    # 5. Daily Rotating Inspirational Quote
    q_line = f'"{_truncate(draw, quote_txt, f_quote, W - 140)}"'
    _center_text(draw, CX, py1 + 78, q_line, f_quote, th["quote_fg"])

    # 6. Dual Lower Glass Cards (Left: Journey Progress & Target Date · Right: Today's Focus Checklist)
    CARDS_Y = py1 + 144
    CARDS_H = 196
    COL_GAP = 24
    COL_W = (W - 2 * PAD - COL_GAP) // 2

    # --- Left Card: Target Date + Journey Progress ---
    lx1, ly1 = PAD, CARDS_Y
    draw.rounded_rectangle((lx1, ly1, lx1 + COL_W, ly1 + CARDS_H), radius=24, fill=th["panel_bg"], outline=th["panel_border"], width=2)
    draw.text((lx1 + 26, ly1 + 22), "TARGET MISSION", font=f_card_h, fill=th["panel_title"])
    draw.text((lx1 + 26, ly1 + 56), target_date.strftime("%d %B %Y (%a)"), font=_get_font(25, "bold"), fill=th["quote_fg"])
    draw.text((lx1 + 26, ly1 + 92), f"Today: {today.strftime('%d %b %Y')}  ·  {pct}% journey", font=f_card_b, fill=th["panel_text"])

    # Progress bar inside Left Card
    pb_x1, pb_x2 = lx1 + 26, lx1 + COL_W - 26
    pb_y = ly1 + 136
    pb_w = pb_x2 - pb_x1
    draw.rounded_rectangle((pb_x1, pb_y, pb_x2, pb_y + 18), radius=9, fill=th["prog_track"])
    fill_w = max(18, int(pb_w * max(0.04, min(1.0, pct / 100.0))))
    draw.rounded_rectangle((pb_x1, pb_y, pb_x1 + fill_w, pb_y + 18), radius=9, fill=th["prog_fill"])
    draw.text((lx1 + 26, ly1 + 162), "Loading a future Doctor...", font=_get_font(19, "italic"), fill=th["panel_text"])

    # --- Right Card: Today's Focus Checklist ---
    rx1, ry1 = PAD + COL_W + COL_GAP, CARDS_Y
    draw.rounded_rectangle((rx1, ry1, rx1 + COL_W, ry1 + CARDS_H), radius=24, fill=th["panel_bg"], outline=th["panel_border"], width=2)
    draw.text((rx1 + 26, ry1 + 20), "TODAY'S FOCUS", font=f_card_h, fill=th["panel_title"])
    checklist = [
        "Revise NCERT & Key Notes",
        "Solve Daily PYQs & MCQs",
        "Analyze Mistakes & Weak Areas",
        "Stay Calm, Positive & Consistent",
    ]
    for ci, item in enumerate(checklist):
        iy = ry1 + 56 + ci * 33
        _draw_checkmark(draw, rx1 + 26, iy, th["accent"])
        draw.text((rx1 + 58, iy - 1), item, font=_get_font(21, "regular"), fill=th["panel_text"])

    # 7. Crisp Footer Strip
    FOOT_Y = H - 64
    draw.line([(PAD, FOOT_Y - 14), (W - PAD, FOOT_Y - 14)], fill=frame_col, width=2)
    foot_txt = f"DISCIPLINE   ·   DETERMINATION   ·   A BRIGHTER TOMORROW   |   {group_brand.upper()}"
    _center_text(draw, CX, FOOT_Y, _truncate(draw, foot_txt, f_foot, W - 2 * PAD), f_foot, th["footer_fg"])

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()

    _PNG_CACHE[cache_key] = data
    if len(_PNG_CACHE) > _PNG_CACHE_MAX:
        _PNG_CACHE.popitem(last=False)
    return data

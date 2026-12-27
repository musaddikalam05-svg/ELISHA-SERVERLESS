# -*- coding: utf-8 -*-
"""ELISHA Luxury Editorial PNG Card Renderer for /books (v5.0 — Pure English).

Features:
  - 2x supersampled Pillow rendering (LANCZOS downsample) for razor-sharp curves & circles.
  - 5 curated luxury editorial dark themes that adapt seamlessly to subject filters:
      * All / NCERT -> Aurora Cyan-Magenta
      * Physics     -> Midnight Sapphire
      * Chemistry   -> Emerald Obsidian
      * Biology     -> Velvet Iris
      * PYQ / Mod   -> Pure Graphite
  - Minimal original ELISHA 4-point spark emblem + clean frosted hairline book rows.
  - Zero broken Unicode/tofu boxes (`□`) across every filename.
"""
from __future__ import annotations

import io
import logging
import math
import os
from pathlib import Path
import re
from typing import Any
import unicodedata

from PIL import Image, ImageDraw, ImageFilter, ImageFont

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

_BOLD_FONT_CANDIDATES = (
    str(PROJECT_ROOT / "profile_fonts" / "Roboto-Bold.ttf"),
    "/system/fonts/DroidSans-Bold.ttf",
    "/system/fonts/Roboto-Bold.ttf",
    "/system/fonts/MiSansLatinVF.ttf",
    "/system/fonts/MiSansVF.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
    "/usr/share/fonts/GoogleSans-Regular.ttf",
)

_REG_FONT_CANDIDATES = (
    "/system/fonts/DroidSans.ttf",
    "/system/fonts/Roboto-Regular.ttf",
    "/system/fonts/MiSansLatinVF.ttf",
    "/system/fonts/MiSansVF.ttf",
    str(PROJECT_ROOT / "profile_fonts" / "Roboto-Bold.ttf"),
    "/usr/share/fonts/GoogleSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf",
)

_ITALIC_FONT_CANDIDATES = (
    "/system/fonts/NotoSerif-Italic.ttf",
    "/system/fonts/DroidSerif-Italic.ttf",
    "/system/fonts/Roboto-Italic.ttf",
    "/usr/share/fonts/opentype/urw-base35/C059-Italic.otf",
    "/usr/share/fonts/opentype/urw-base35/NimbusRoman-Italic.otf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Italic.otf",
    "/system/fonts/DroidSans.ttf",
    "/system/fonts/MiSansLatinVF.ttf",
    "/usr/share/fonts/GoogleSans-Regular.ttf",
)

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _find_first_font(paths: tuple[str, ...]) -> str | None:
    for p in paths:
        if p and os.path.isfile(p):
            return p
    return None


def _get_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (kind, int(size))
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    cands = (
        _BOLD_FONT_CANDIDATES
        if kind == "bold"
        else (_ITALIC_FONT_CANDIDATES if kind == "italic" else _REG_FONT_CANDIDATES)
    )
    path = _find_first_font(cands)
    if path:
        try:
            fnt = ImageFont.truetype(path, size=size)
            _FONT_CACHE[key] = fnt
            return fnt
        except Exception:
            pass
    fnt = ImageFont.load_default()
    _FONT_CACHE[key] = fnt
    return fnt


_SUBJECT_PILLS: dict[str, tuple[str, tuple[int, int, int, int], tuple[int, int, int, int], tuple[int, int, int]]] = {
    "chemistry": ("CHEMISTRY", (16, 56, 52, 190), (56, 224, 176, 215), (146, 250, 218)),
    "physics":   ("PHYSICS",   (16, 44, 78, 190), (88, 192, 255, 215), (166, 224, 255)),
    "biology":   ("BIOLOGY",   (66, 22, 62, 190), (244, 122, 212, 215), (255, 186, 236)),
    "maths":     ("MATHS",     (58, 42, 14, 190), (251, 191, 36, 215), (254, 226, 138)),
    "ncert":     ("NCERT",     (14, 44, 72, 190), (56, 189, 248, 215), (170, 228, 255)),
    "pyq":       ("PYQ / MOD", (44, 24, 70, 190), (178, 120, 255, 215), (222, 194, 255)),
    "other":     ("STUDY PDF", (28, 34, 62, 190), (148, 163, 224, 200), (206, 216, 252)),
}

_THEMES: dict[str, dict[str, Any]] = {
    "aurora_frost": {
        "bg_top": (15, 13, 28),
        "bg_bot": (9, 10, 21),
        "glow_tr": (217, 70, 239, 78),
        "glow_bl": (0, 212, 255, 58),
        "accent": (125, 228, 255),
        "accent_text": (12, 16, 34),
        "card_fill": (255, 255, 255, 14),
        "card_border": (195, 190, 255, 44),
        "title_col": (246, 248, 255),
        "sub_col": (166, 174, 208),
        "divider": (255, 255, 255, 30),
        "tagline": "your study shelf, elevated by AI",
    },
    "midnight_sapphire": {
        "bg_top": (12, 16, 30),
        "bg_bot": (8, 11, 22),
        "glow_tr": (38, 132, 255, 85),
        "glow_bl": (56, 189, 248, 36),
        "accent": (110, 210, 255),
        "accent_text": (10, 18, 34),
        "card_fill": (255, 255, 255, 13),
        "card_border": (175, 215, 255, 42),
        "title_col": (242, 246, 255),
        "sub_col": (152, 174, 206),
        "divider": (255, 255, 255, 28),
        "tagline": "curated knowledge, one tap away",
    },
    "emerald_obsidian": {
        "bg_top": (10, 22, 24),
        "bg_bot": (7, 14, 16),
        "glow_tr": (16, 185, 148, 82),
        "glow_bl": (14, 165, 233, 34),
        "accent": (110, 238, 200),
        "accent_text": (8, 26, 24),
        "card_fill": (255, 255, 255, 13),
        "card_border": (150, 240, 215, 40),
        "title_col": (240, 252, 249),
        "sub_col": (142, 182, 176),
        "divider": (255, 255, 255, 28),
        "tagline": "every chapter ready when you are",
    },
    "velvet_iris": {
        "bg_top": (17, 14, 30),
        "bg_bot": (11, 9, 20),
        "glow_tr": (139, 92, 246, 95),
        "glow_bl": (56, 189, 248, 32),
        "accent": (196, 168, 255),
        "accent_text": (22, 14, 42),
        "card_fill": (255, 255, 255, 13),
        "card_border": (205, 185, 255, 42),
        "title_col": (245, 243, 255),
        "sub_col": (168, 158, 200),
        "divider": (255, 255, 255, 28),
        "tagline": "read smart, stay ahead every day",
    },
    "pure_graphite": {
        "bg_top": (20, 22, 28),
        "bg_bot": (12, 13, 17),
        "glow_tr": (120, 150, 210, 62),
        "glow_bl": (140, 150, 175, 26),
        "accent": (236, 240, 248),
        "accent_text": (15, 17, 22),
        "card_fill": (255, 255, 255, 12),
        "card_border": (255, 255, 255, 34),
        "title_col": (246, 248, 252),
        "sub_col": (154, 160, 174),
        "divider": (255, 255, 255, 26),
        "tagline": "designed for focus, built for speed",
    },
}

_FILTER_TO_THEME = {
    "all": "aurora_frost",
    "ncert": "aurora_frost",
    "physics": "midnight_sapphire",
    "chemistry": "emerald_obsidian",
    "biology": "velvet_iris",
    "pyq": "pure_graphite",
    "maths": "midnight_sapphire",
}

_KNOWN_TAGS_RE = re.compile(
    r"(?:『[^』]{0,40}』|【[^】]{0,40}】|@\w{3,}|https?://\S+|www\.\S+|t\.me/\S+|"
    r"musaddik|elisha\s*bot|scholar'?s\s*kingdom)",
    re.IGNORECASE,
)


def _select_theme(subj_filter: str = "all", theme_name: str | None = None) -> dict[str, Any]:
    if theme_name and theme_name in _THEMES:
        return _THEMES[theme_name]
    key = _FILTER_TO_THEME.get((subj_filter or "all").strip().lower(), "aurora_frost")
    return _THEMES[key]


def _pick_subject_pill(subjects: set[str] | list[str] | None):
    if not subjects:
        return _SUBJECT_PILLS["other"]
    for key in ("physics", "chemistry", "biology", "maths", "ncert", "pyq"):
        if key in subjects:
            return _SUBJECT_PILLS[key]
    return _SUBJECT_PILLS["other"]


def sanitize_display_text(text: str) -> str:
    """Guarantee ZERO tofu boxes (`□`) by cleanly normalizing Unicode, suffixes, and symbols."""
    s = str(text or "").strip()
    s = re.sub(r"\.(?:pdf|zip|rar|docx|pptx|epub|txt)$", "", s, flags=re.IGNORECASE)
    s = _KNOWN_TAGS_RE.sub(" ", s)
    s = unicodedata.normalize("NFKD", s)
    s = re.sub(r"\bmusaddik\b", " ", s, flags=re.IGNORECASE)
    s = s.replace("_", " ")
    s = re.sub(r"\b([1-9])\s+0\b", r"\1.0", s)

    cleaned_chars: list[str] = []
    for ch in s:
        o = ord(ch)
        if 32 <= o <= 126:
            cleaned_chars.append(ch)
        elif ch in ("–", "—", "•", "·"):
            cleaned_chars.append("-")
        elif ch in ("‘", "’"):
            cleaned_chars.append("'")
        elif ch in ("“", "”"):
            cleaned_chars.append('"')
        else:
            cleaned_chars.append(" ")
    s = "".join(cleaned_chars)
    s = re.sub(r"\(\s*\)|\[\s*\]", " ", s)
    s = re.sub(r"\s*[-|]+\s*$", "", s)
    s = re.sub(r"^\s*[-|]+\s*", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ._-•,:")
    return s or "Study Material PDF"


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
                cur = w
            else:
                lines.append(w[:36] + "...")
                cur = ""
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)

    rejoined = " ".join(lines)
    if len(rejoined) < len(text) and lines:
        last = lines[-1]
        while last and draw.textlength(last + "...", font=font) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = (last + "...") if last else "..."
    return lines[:max_lines]


def _draw_spark_logo(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill, inner_fill=None) -> None:
    """Minimal original 4-point star/spark emblem for ELISHA."""
    pts = []
    inner_r = r * 0.28
    for i in range(8):
        ang = math.radians(i * 45 - 90)
        rad = r if i % 2 == 0 else inner_r
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
    draw.polygon(pts, fill=fill)
    if inner_fill:
        sx, sy, sr = cx + r * 0.72, cy - r * 0.62, r * 0.28
        spts = []
        for i in range(8):
            ang = math.radians(i * 45 - 90)
            rad = sr if i % 2 == 0 else sr * 0.30
            spts.append((sx + math.cos(ang) * rad, sy + math.sin(ang) * rad))
        draw.polygon(spts, fill=inner_fill)


def _create_atmospheric_canvas(width: int, height: int, theme: dict[str, Any], scale: int = 2) -> Image.Image:
    bt, bb = theme["bg_top"], theme["bg_bot"]
    grad = Image.new("RGBA", (1, height))
    gpx = grad.load()
    denom = max(1, height - 1)
    for y in range(height):
        t = y / denom
        gpx[0, y] = (
            int(bt[0] + (bb[0] - bt[0]) * t),
            int(bt[1] + (bb[1] - bt[1]) * t),
            int(bt[2] + (bb[2] - bt[2]) * t),
            255,
        )
    canvas = grad.resize((width, height), Image.BILINEAR)

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((width - 580 * scale, -260 * scale, width + 300 * scale, 560 * scale), fill=theme["glow_tr"])
    gd.ellipse((-260 * scale, height - 520 * scale, 480 * scale, height + 260 * scale), fill=theme["glow_bl"])
    glow = glow.filter(ImageFilter.GaussianBlur(radius=140 * scale))
    return Image.alpha_composite(canvas, glow)


def render_books_shelf_png(
    query: str,
    chunk: list[dict[str, Any]],
    *,
    total_matches: int,
    page: int,
    pages: int,
    subj_filter: str = "all",
    ai_matched_title: str = "",
    suggestions: list[str] | None = None,
    theme_name: str | None = None,
) -> bytes:
    """Render an ultra-clean 2x supersampled ELISHA Book Shelf PNG card."""
    S = 2
    W = 1080 * S
    PAD = 56 * S
    CARD_GAP = 16 * S

    theme = _select_theme(subj_filter, theme_name)
    acc = theme["accent"]
    acc_txt = theme["accent_text"]

    f_pill_top = _get_font("bold", 21 * S)
    f_head     = _get_font("bold", 62 * S)
    f_sub      = _get_font("regular", 26 * S)
    f_num      = _get_font("bold", 27 * S)
    f_title    = _get_font("regular", 27 * S)
    f_subj     = _get_font("bold", 18 * S)
    f_brand    = _get_font("bold", 34 * S)
    f_tag      = _get_font("italic", 25 * S)
    f_hint     = _get_font("regular", 22 * S)

    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    TITLE_MAX_W = W - PAD * 2 - (108 * S) - (196 * S)

    items: list[tuple[str, list[str], tuple, int]] = []
    for idx, row in enumerate(chunk, start=1):
        clean_t = sanitize_display_text(row.get("filename", ""))
        lines = _wrap_text(probe, clean_t, f_title, TITLE_MAX_W, max_lines=2)
        pill = _pick_subject_pill(row.get("subjects"))
        h = (98 if len(lines) == 1 else 118) * S
        items.append((str(idx), lines, pill, h))

    HEADER_H = 266 * S
    BODY_H = (sum(x[3] for x in items) + CARD_GAP * max(0, len(items) - 1)) if items else (196 * S)
    FOOTER_H = 164 * S
    H = HEADER_H + BODY_H + FOOTER_H

    canvas = _create_atmospheric_canvas(W, H, theme, scale=S)
    ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ui)

    pill_txt = "ELISHA  •  BOOK SHELF"
    pill_w = int(d.textlength(pill_txt, font=f_pill_top)) + 64 * S
    pill_h = 44 * S
    d.rounded_rectangle((PAD, 54 * S, PAD + pill_w, 54 * S + pill_h), radius=pill_h // 2, fill=acc + (255,))
    dot_r = 6 * S
    dot_cx, dot_cy = PAD + 26 * S, 54 * S + pill_h // 2
    d.ellipse((dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r), fill=acc_txt + (255,))
    pb = d.textbbox((0, 0), pill_txt, font=f_pill_top)
    d.text((PAD + 44 * S, 54 * S + (pill_h - (pb[3] - pb[1])) / 2 - pb[1]), pill_txt, font=f_pill_top, fill=acc_txt + (255,))

    _draw_spark_logo(d, W - PAD - 28 * S, 76 * S, 24 * S, fill=acc + (255,), inner_fill=acc + (175,))

    is_browse = not query or query.strip() in ("*", "all")
    headline_raw = (
        f"{subj_filter.title()} Vault" if (is_browse and subj_filter != "all")
        else ("Library Vault" if is_browse else sanitize_display_text(query))
    )
    headline = headline_raw
    while len(headline) > 4 and d.textlength(headline, font=f_head) > (W - PAD * 2 - 90 * S):
        headline = headline[:-1].rstrip()
    if headline != headline_raw:
        headline += "..."
    d.text((PAD, 124 * S), headline, font=f_head, fill=theme["title_col"] + (255,))

    book_word = "book" if total_matches == 1 else "books"
    meta_parts = [f"{total_matches:,} {book_word}"]
    if subj_filter and subj_filter.lower() != "all":
        meta_parts.append(subj_filter.title())
    if pages > 1:
        meta_parts.append(f"page {page + 1} of {pages}")
    if ai_matched_title and ai_matched_title.lower() != (query or "").lower():
        meta_parts.append(f"AI: {sanitize_display_text(ai_matched_title)[:32]}")
    d.text((PAD + 2 * S, 200 * S), "  •  ".join(meta_parts), font=f_sub, fill=theme["sub_col"] + (255,))

    y = HEADER_H
    if not items:
        d.rounded_rectangle(
            (PAD, y, W - PAD, y + 178 * S),
            radius=22 * S,
            fill=theme["card_fill"],
            outline=theme["card_border"],
            width=int(1.6 * S),
        )
        d.text((PAD + 36 * S, y + 44 * S), "No matching PDFs found in the Group Library.", font=f_title, fill=theme["title_col"] + (255,))
        sub_msg = (
            "Try: " + "  /  ".join(sanitize_display_text(s) for s in (suggestions or [])[:4])
            if suggestions
            else "Try a shorter title, author name, or switch subject filters below."
        )
        d.text((PAD + 36 * S, y + 98 * S), sub_msg[:74], font=f_sub, fill=acc + (235,) if suggestions else theme["sub_col"] + (255,))
    else:
        for num, lines, pill, ch in items:
            d.rounded_rectangle(
                (PAD, y, W - PAD, y + ch),
                radius=22 * S,
                fill=theme["card_fill"],
                outline=theme["card_border"],
                width=int(1.6 * S),
            )

            nr = 27 * S
            ncx = PAD + 52 * S
            ncy = y + ch // 2
            d.ellipse((ncx - nr, ncy - nr, ncx + nr, ncy + nr), fill=acc + (255,))
            nb = d.textbbox((0, 0), num, font=f_num)
            d.text(
                (ncx - (nb[2] - nb[0]) / 2 - nb[0], ncy - (nb[3] - nb[1]) / 2 - nb[1]),
                num,
                font=f_num,
                fill=acc_txt + (255,),
            )

            tx = PAD + 104 * S
            line_h = 34 * S
            total_th = len(lines) * line_h
            ty = y + (ch - total_th) / 2 - 2 * S
            for ln in lines:
                d.text((tx, ty), ln, font=f_title, fill=theme["title_col"] + (255,))
                ty += line_h

            slbl, s_bg, s_bd, s_tx = pill
            sw = max(124 * S, int(d.textlength(slbl, font=f_subj)) + 38 * S)
            sh = 40 * S
            sx1 = W - PAD - 24 * S - sw
            sy1 = y + (ch - sh) // 2
            d.rounded_rectangle(
                (sx1, sy1, sx1 + sw, sy1 + sh),
                radius=sh // 2,
                fill=s_bg,
                outline=s_bd,
                width=int(1.8 * S),
            )
            sb = d.textbbox((0, 0), slbl, font=f_subj)
            d.text(
                (sx1 + (sw - (sb[2] - sb[0])) / 2 - sb[0], sy1 + (sh - (sb[3] - sb[1])) / 2 - sb[1]),
                slbl,
                font=f_subj,
                fill=s_tx + (255,),
            )
            y += ch + CARD_GAP

    fy = H - FOOTER_H + 28 * S
    d.line([(PAD, fy), (W - PAD, fy)], fill=theme["divider"], width=int(1.5 * S))
    _draw_spark_logo(d, PAD + 18 * S, fy + 44 * S, 16 * S, fill=acc + (255,))
    d.text((PAD + 46 * S, fy + 24 * S), "elisha", font=f_brand, fill=theme["title_col"] + (255,))

    hint_txt = "tap a number below to open"
    hw = d.textlength(hint_txt, font=f_hint)
    d.text((W - PAD - hw, fy + 33 * S), hint_txt, font=f_hint, fill=theme["sub_col"] + (255,))
    d.text((PAD, fy + 82 * S), theme["tagline"], font=f_tag, fill=theme["sub_col"] + (225,))

    out = Image.alpha_composite(canvas, ui).convert("RGB")
    out = out.resize((W // S, H // S), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_books_hub_png(stats: dict[str, int]) -> bytes:
    """Render an ultra-clean 2x supersampled ELISHA Library Vault Dashboard PNG."""
    S = 2
    W = 1080 * S
    H = 780 * S
    PAD = 56 * S

    theme = _THEMES["aurora_frost"]
    acc = theme["accent"]
    acc_txt = theme["accent_text"]

    f_pill_top = _get_font("bold", 21 * S)
    f_head     = _get_font("bold", 56 * S)
    f_sub      = _get_font("regular", 25 * S)
    f_lbl      = _get_font("regular", 26 * S)
    f_cnt      = _get_font("bold", 24 * S)
    f_brand    = _get_font("bold", 34 * S)
    f_tag      = _get_font("italic", 25 * S)
    f_hint     = _get_font("regular", 22 * S)

    canvas = _create_atmospheric_canvas(W, H, theme, scale=S)
    ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ui)

    pill_txt = "ELISHA  •  LIBRARY VAULT"
    pill_w = int(d.textlength(pill_txt, font=f_pill_top)) + 64 * S
    pill_h = 44 * S
    d.rounded_rectangle((PAD, 54 * S, PAD + pill_w, 54 * S + pill_h), radius=pill_h // 2, fill=acc + (255,))
    dot_r = 6 * S
    d.ellipse((PAD + 26 * S - dot_r, 54 * S + pill_h // 2 - dot_r, PAD + 26 * S + dot_r, 54 * S + pill_h // 2 + dot_r), fill=acc_txt + (255,))
    pb = d.textbbox((0, 0), pill_txt, font=f_pill_top)
    d.text((PAD + 44 * S, 54 * S + (pill_h - (pb[3] - pb[1])) / 2 - pb[1]), pill_txt, font=f_pill_top, fill=acc_txt + (255,))

    _draw_spark_logo(d, W - PAD - 28 * S, 76 * S, 24 * S, fill=acc + (255,), inner_fill=acc + (175,))

    total = int(stats.get("total", 0) or 0)
    d.text((PAD, 124 * S), f"{total:,} books", font=f_head, fill=theme["title_col"] + (255,))
    d.text((PAD + 2 * S, 198 * S), "live synced group library  •  search with /books <title>", font=f_sub, fill=theme["sub_col"] + (255,))

    rows_data = [
        ("Physics", int(stats.get("physics", 0)), _SUBJECT_PILLS["physics"]),
        ("Chemistry", int(stats.get("chemistry", 0)), _SUBJECT_PILLS["chemistry"]),
        ("Biology", int(stats.get("biology", 0)), _SUBJECT_PILLS["biology"]),
        ("NCERT & Exemplar", int(stats.get("ncert", 0)), _SUBJECT_PILLS["ncert"]),
        ("Modules, PYQ & Tests", int(stats.get("pyq", 0)), _SUBJECT_PILLS["pyq"]),
    ]

    y = 258 * S
    denom = max(1, total)
    for label, count, pill in rows_data:
        slbl, s_bg, s_bd, s_tx = pill
        ch = 64 * S
        d.rounded_rectangle(
            (PAD, y, W - PAD, y + ch),
            radius=18 * S,
            fill=theme["card_fill"],
            outline=theme["card_border"],
            width=int(1.5 * S),
        )
        dr = 6 * S
        d.ellipse((PAD + 28 * S - dr, y + ch // 2 - dr, PAD + 28 * S + dr, y + ch // 2 + dr), fill=s_bd)
        d.text((PAD + 50 * S, y + 16 * S), label, font=f_lbl, fill=theme["title_col"] + (255,))

        c_str = f"{count:,}"
        cw = d.textlength(c_str, font=f_cnt)
        d.text((W - PAD - 26 * S - cw, y + 17 * S), c_str, font=f_cnt, fill=s_tx + (255,))

        bar_w = 210 * S
        bx2 = W - PAD - 110 * S
        bx1 = bx2 - bar_w
        by1, by2 = y + ch // 2 - 4 * S, y + ch // 2 + 4 * S
        d.rounded_rectangle((bx1, by1, bx2, by2), radius=4 * S, fill=(255, 255, 255, 24))
        fill_w = max(14 * S, int(bar_w * min(1.0, count / denom)))
        d.rounded_rectangle((bx1, by1, bx1 + fill_w, by2), radius=4 * S, fill=s_bd)

        y += ch + 13 * S

    fy = H - 136 * S
    d.line([(PAD, fy), (W - PAD, fy)], fill=theme["divider"], width=int(1.5 * S))
    _draw_spark_logo(d, PAD + 18 * S, fy + 44 * S, 16 * S, fill=acc + (255,))
    d.text((PAD + 46 * S, fy + 24 * S), "elisha", font=f_brand, fill=theme["title_col"] + (255,))
    hint_txt = "tap a subject below to browse"
    hw = d.textlength(hint_txt, font=f_hint)
    d.text((W - PAD - hw, fy + 33 * S), hint_txt, font=f_hint, fill=theme["sub_col"] + (255,))
    d.text((PAD, fy + 82 * S), theme["tagline"], font=f_tag, fill=theme["sub_col"] + (225,))

    out = Image.alpha_composite(canvas, ui).convert("RGB")
    out = out.resize((W // S, H // S), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ==============================================================================
# PUBLIC API 3: RENDER /find GLOBAL BOOK HUNTER LUXURY EDITORIAL PNG
# ==============================================================================
_SOURCE_PILLS: dict[str, tuple[str, tuple[int, int, int, int], tuple[int, int, int, int], tuple[int, int, int]]] = {
    "telegram": ("TELEGRAM", (16, 44, 78, 195), (88, 192, 255, 220), (166, 224, 255)),
    "web":      ("WEB PDF",  (16, 56, 52, 195), (56, 224, 176, 220), (146, 250, 218)),
    "archive":  ("ARCHIVE",  (44, 24, 70, 195), (178, 120, 255, 220), (222, 194, 255)),
    "vault":    ("VAULT",    (58, 42, 14, 195), (251, 191, 36, 220), (254, 226, 138)),
}


def _select_find_theme(src_filter: str = "all") -> dict[str, Any]:
    mapping = {
        "all": "aurora_frost",
        "telegram": "midnight_sapphire",
        "web": "emerald_obsidian",
        "archive": "velvet_iris",
        "vault": "pure_graphite",
    }
    key = mapping.get((src_filter or "all").strip().lower(), "aurora_frost")
    return _THEMES[key]


def render_find_hunter_png(
    book_title: str,
    chunk: list[dict[str, Any]],
    *,
    total_found: int,
    page: int,
    pages: int,
    src_filter: str = "all",
    author: str = "",
    from_image: bool = False,
    ai_used: bool = False,
) -> bytes:
    """Render a 2x supersampled luxury editorial PNG card matching /books for /find."""
    S = 2
    W = 1080 * S
    PAD = 56 * S
    CARD_GAP = 16 * S

    theme = _select_find_theme(src_filter)
    acc = theme["accent"]
    acc_txt = theme["accent_text"]

    f_pill_top = _get_font("bold", 21 * S)
    f_head     = _get_font("bold", 56 * S)
    f_sub      = _get_font("regular", 25 * S)
    f_num      = _get_font("bold", 27 * S)
    f_title    = _get_font("regular", 26 * S)
    f_meta     = _get_font("regular", 20 * S)
    f_subj     = _get_font("bold", 17 * S)
    f_brand    = _get_font("bold", 34 * S)
    f_tag      = _get_font("italic", 25 * S)
    f_hint     = _get_font("regular", 22 * S)

    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    TITLE_MAX_W = W - PAD * 2 - (104 * S) - (196 * S)

    items: list[tuple[str, list[str], str, tuple, int]] = []
    for idx, row in enumerate(chunk, start=1):
        clean_t = sanitize_display_text(row.get("title", ""))
        lines = _wrap_text(probe, clean_t, f_title, TITLE_MAX_W, max_lines=2)
        src_key = str(row.get("source") or "web").lower()
        pill = _SOURCE_PILLS.get(src_key, _SOURCE_PILLS["web"])

        info_bits: list[str] = []
        src_lbl = sanitize_display_text(row.get("source_label", ""))
        if src_lbl:
            info_bits.append(src_lbl[:34])
        sz = row.get("size_mb")
        if sz:
            info_bits.append(f"{float(sz):.1f} MB")
        info_bits.append("PDF file" if row.get("can_send_pdf") else "Source link")
        meta_line = "  •  ".join(info_bits)

        base_h = (92 if len(lines) == 1 else 112) + 26
        items.append((str(idx), lines, meta_line, pill, base_h * S))

    HEADER_H = 266 * S
    BODY_H = (sum(x[4] for x in items) + CARD_GAP * max(0, len(items) - 1)) if items else (196 * S)
    FOOTER_H = 164 * S
    H = HEADER_H + BODY_H + FOOTER_H

    canvas = _create_atmospheric_canvas(W, H, theme, scale=S)
    ui = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ui)

    mode_lbl = "VISION AI" if from_image else ("AI HUNTER" if ai_used else "BOOK HUNTER")
    pill_txt = f"ELISHA  •  {mode_lbl}"
    pill_w = int(d.textlength(pill_txt, font=f_pill_top)) + 64 * S
    pill_h = 44 * S
    d.rounded_rectangle((PAD, 54 * S, PAD + pill_w, 54 * S + pill_h), radius=pill_h // 2, fill=acc + (255,))
    dot_r = 6 * S
    dot_cx, dot_cy = PAD + 26 * S, 54 * S + pill_h // 2
    d.ellipse((dot_cx - dot_r, dot_cy - dot_r, dot_cx + dot_r, dot_cy + dot_r), fill=acc_txt + (255,))
    pb = d.textbbox((0, 0), pill_txt, font=f_pill_top)
    d.text((PAD + 44 * S, 54 * S + (pill_h - (pb[3] - pb[1])) / 2 - pb[1]), pill_txt, font=f_pill_top, fill=acc_txt + (255,))

    _draw_spark_logo(d, W - PAD - 28 * S, 76 * S, 24 * S, fill=acc + (255,), inner_fill=acc + (175,))

    headline_raw = sanitize_display_text(book_title)
    headline = headline_raw
    while len(headline) > 4 and d.textlength(headline, font=f_head) > (W - PAD * 2 - 90 * S):
        headline = headline[:-1].rstrip()
    if headline != headline_raw:
        headline += "..."
    d.text((PAD, 124 * S), headline, font=f_head, fill=theme["title_col"] + (255,))

    res_word = "result" if total_found == 1 else "results"
    meta_parts = [f"{total_found:,} {res_word}"]
    if author:
        meta_parts.append(sanitize_display_text(author)[:28])
    if src_filter and src_filter.lower() != "all":
        meta_parts.append(src_filter.title())
    if pages > 1:
        meta_parts.append(f"page {page + 1} of {pages}")
    d.text((PAD + 2 * S, 200 * S), "  •  ".join(meta_parts), font=f_sub, fill=theme["sub_col"] + (255,))

    y = HEADER_H
    if not items:
        d.rounded_rectangle(
            (PAD, y, W - PAD, y + 178 * S),
            radius=22 * S,
            fill=theme["card_fill"],
            outline=theme["card_border"],
            width=int(1.6 * S),
        )
        d.text((PAD + 36 * S, y + 44 * S), "No matching PDFs or sources found in this tab.", font=f_title, fill=theme["title_col"] + (255,))
        d.text((PAD + 36 * S, y + 98 * S), "Switch tabs below or try /find with exact book title & author.", font=f_sub, fill=theme["sub_col"] + (255,))
    else:
        for num, lines, meta_line, pill, ch in items:
            d.rounded_rectangle(
                (PAD, y, W - PAD, y + ch),
                radius=22 * S,
                fill=theme["card_fill"],
                outline=theme["card_border"],
                width=int(1.6 * S),
            )

            nr = 27 * S
            ncx = PAD + 52 * S
            ncy = y + ch // 2
            d.ellipse((ncx - nr, ncy - nr, ncx + nr, ncy + nr), fill=acc + (255,))
            nb = d.textbbox((0, 0), num, font=f_num)
            d.text(
                (ncx - (nb[2] - nb[0]) / 2 - nb[0], ncy - (nb[3] - nb[1]) / 2 - nb[1]),
                num,
                font=f_num,
                fill=acc_txt + (255,),
            )

            tx = PAD + 104 * S
            line_h = 33 * S
            total_th = len(lines) * line_h + 26 * S
            ty = y + (ch - total_th) / 2 - 2 * S
            for ln in lines:
                d.text((tx, ty), ln, font=f_title, fill=theme["title_col"] + (255,))
                ty += line_h
            d.text((tx, ty + 2 * S), meta_line[:68], font=f_meta, fill=theme["sub_col"] + (235,))

            slbl, s_bg, s_bd, s_tx = pill
            sw = max(124 * S, int(d.textlength(slbl, font=f_subj)) + 36 * S)
            sh = 38 * S
            sx1 = W - PAD - 24 * S - sw
            sy1 = y + (ch - sh) // 2
            d.rounded_rectangle(
                (sx1, sy1, sx1 + sw, sy1 + sh),
                radius=sh // 2,
                fill=s_bg,
                outline=s_bd,
                width=int(1.8 * S),
            )
            sb = d.textbbox((0, 0), slbl, font=f_subj)
            d.text(
                (sx1 + (sw - (sb[2] - sb[0])) / 2 - sb[0], sy1 + (sh - (sb[3] - sb[1])) / 2 - sb[1]),
                slbl,
                font=f_subj,
                fill=s_tx + (255,),
            )
            y += ch + CARD_GAP

    fy = H - FOOTER_H + 28 * S
    d.line([(PAD, fy), (W - PAD, fy)], fill=theme["divider"], width=int(1.5 * S))
    _draw_spark_logo(d, PAD + 18 * S, fy + 44 * S, 16 * S, fill=acc + (255,))
    d.text((PAD + 46 * S, fy + 24 * S), "elisha", font=f_brand, fill=theme["title_col"] + (255,))

    hint_txt = "tap a button below to get PDF or link"
    hw = d.textlength(hint_txt, font=f_hint)
    d.text((W - PAD - hw, fy + 33 * S), hint_txt, font=f_hint, fill=theme["sub_col"] + (255,))
    d.text((PAD, fy + 82 * S), theme["tagline"], font=f_tag, fill=theme["sub_col"] + (225,))

    out = Image.alpha_composite(canvas, ui).convert("RGB")
    out = out.resize((W // S, H // S), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()

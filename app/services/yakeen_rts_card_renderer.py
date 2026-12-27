"""app/services/yakeen_rts_card_renderer.py — HD Dark-Glassmorphic Card Renderer for /yakeen & /rts (v2).

Fixes in v2:
  - Uses true RGBA alpha-compositing on an RGB base (`ImageDraw.Draw(rgb_img, "RGBA")`) so dark glass
    panels, neon borders, and soft tints blend cleanly with 100% razor-sharp text contrast.
  - Removes all `< • • • ✦ • • • >` ornaments completely.
  - Crisp, high-contrast typography for Batch Title, Test Name, Date, Countdown Pill, and every
    Physics / Chemistry / Botany / Zoology card + Subject Spotlight checklist.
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
# COLOR THEMES (Per Batch + Per Subject)
# ==============================================================================
BATCH_THEMES: dict[str, dict[str, Any]] = {
    "yakeen2": {
        "badge": "ELISHA • TEST SERIES",
        "pill_bg": (244, 114, 152),
        "pill_fg": (20, 10, 24),
        "bg_top": (18, 13, 32),
        "bg_mid": (28, 17, 42),
        "bg_bot": (13, 16, 30),
        "glow_tl": (236, 72, 138, 66),
        "glow_br": (124, 92, 255, 58),
        "date_fg": (255, 136, 174),
        "accent": (244, 114, 152),
    },
    "yakeen3": {
        "badge": "ELISHA • YAKEEN 3.0",
        "pill_bg": (56, 189, 248),
        "pill_fg": (8, 18, 32),
        "bg_top": (11, 17, 34),
        "bg_mid": (17, 25, 48),
        "bg_bot": (10, 18, 32),
        "glow_tl": (56, 189, 248, 66),
        "glow_br": (139, 92, 246, 58),
        "date_fg": (112, 218, 255),
        "accent": (56, 189, 248),
    },
    "yakeen4": {
        "badge": "ELISHA • YAKEEN 4.0",
        "pill_bg": (52, 211, 153),
        "pill_fg": (8, 24, 18),
        "bg_top": (10, 22, 26),
        "bg_mid": (15, 34, 38),
        "bg_bot": (11, 18, 30),
        "glow_tl": (52, 211, 153, 62),
        "glow_br": (251, 191, 36, 46),
        "date_fg": (104, 236, 188),
        "accent": (52, 211, 153),
    },
    "abhiyaan700": {
        "badge": "ELISHA • ABHIYAAN 700+",
        "pill_bg": (251, 146, 60),
        "pill_fg": (26, 12, 6),
        "bg_top": (26, 12, 22),
        "bg_mid": (38, 17, 30),
        "bg_bot": (17, 13, 28),
        "glow_tl": (249, 115, 22, 68),
        "glow_br": (236, 72, 153, 56),
        "date_fg": (253, 186, 116),
        "accent": (251, 146, 60),
    },
    "rts": {
        "badge": "ELISHA • NRTS SERIES",
        "pill_bg": (96, 165, 250),
        "pill_fg": (8, 16, 32),
        "bg_top": (11, 19, 36),
        "bg_mid": (18, 30, 56),
        "bg_bot": (12, 16, 30),
        "glow_tl": (59, 130, 246, 72),
        "glow_br": (244, 114, 182, 52),
        "date_fg": (147, 197, 253),
        "accent": (96, 165, 250),
    },
}

SUBJECT_META: dict[str, dict[str, Any]] = {
    "PHYSICS": {
        "title": "Physics",
        "accent": (255, 107, 129),
        "badge_bg": (66, 24, 38, 230),
        "badge_border": (255, 107, 129, 190),
        "card_border": (255, 107, 129, 92),
    },
    "CHEMISTRY": {
        "title": "Chemistry",
        "accent": (88, 180, 255),
        "badge_bg": (20, 42, 72, 230),
        "badge_border": (88, 180, 255, 190),
        "card_border": (88, 180, 255, 92),
    },
    "BOTANY": {
        "title": "Botany",
        "accent": (72, 224, 138),
        "badge_bg": (18, 54, 38, 230),
        "badge_border": (72, 224, 138, 190),
        "card_border": (72, 224, 138, 92),
    },
    "ZOOLOGY": {
        "title": "Zoology",
        "accent": (198, 140, 255),
        "badge_bg": (48, 24, 72, 230),
        "badge_border": (198, 140, 255, 190),
        "card_border": (198, 140, 255, 92),
    },
}

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_PNG_CACHE: OrderedDict[tuple[Any, ...], bytes] = OrderedDict()
_PNG_CACHE_MAX = 64


def _find_font_path(bold: bool = False) -> str | None:
    if bold:
        candidates = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
            "/system/fonts/Roboto-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
            "/usr/share/fonts/GoogleSans-Bold.ttf",
            "/usr/share/fonts/GoogleSans-Regular.ttf",
        ]
    else:
        candidates = [
            "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/system/fonts/Roboto-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/GoogleSans-Regular.ttf",
            "/usr/share/fonts/opentype/urw-base35/NimbusSans-Regular.otf",
        ]
    for p in candidates:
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
            if bold:
                b_hits = [f for f in found if "bold" in os.path.basename(f).lower() and "italic" not in os.path.basename(f).lower()]
                if b_hits:
                    return b_hits[0]
            return found[0]
    return None


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = ("B" if bold else "R", int(size))
    if key not in _FONT_CACHE:
        fp = _find_font_path(bold=bold)
        if fp:
            try:
                _FONT_CACHE[key] = ImageFont.truetype(fp, size)
            except Exception:
                _FONT_CACHE[key] = ImageFont.load_default()
        else:
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _text_w(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[2] - bbox[0])


def _text_h(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    bbox = draw.textbbox((0, 0), text, font=font)
    return float(bbox[3] - bbox[1])


def _truncate_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: float) -> str:
    if _text_w(draw, text, font) <= max_w:
        return text
    s = text
    while len(s) > 4 and _text_w(draw, s.rstrip() + "...", font) > max_w:
        s = s[:-1]
    return s.rstrip(" ·,;-") + "..."


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font, max_w: float, max_lines: int = 2) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    idx = 0
    while idx < len(words):
        w = words[idx]
        cand = f"{cur} {w}".strip()
        if _text_w(draw, cand, font) <= max_w:
            cur = cand
            idx += 1
        else:
            if not cur:
                lines.append(_truncate_text(draw, w, font, max_w))
                idx += 1
            else:
                lines.append(cur)
                cur = ""
            if len(lines) == max_lines - 1:
                rest = " ".join(words[idx:])
                if rest:
                    lines.append(_truncate_text(draw, rest, font, max_w))
                return lines[:max_lines]
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


def _make_gradient_bg_rgb(
    w: int,
    h: int,
    theme: dict[str, Any],
    extra_glow: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    """Create dark gradient + soft neon glow and return as an RGB canvas.
    Using an RGB base with `ImageDraw.Draw(img, "RGBA")` guarantees TRUE alpha-blending
    for every translucent glass card & border in Pillow (no opaque white/solid-color overwrite!).
    """
    c1, c2, c3 = theme["bg_top"], theme["bg_mid"], theme["bg_bot"]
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

    sw, sh = max(1, w // 4), max(1, h // 4)
    glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    g_tl = extra_glow or theme["glow_tl"]
    g_br = theme["glow_br"]
    gd.ellipse((-sw * 0.20, -sh * 0.14, sw * 0.72, sh * 0.44), fill=g_tl)
    gd.ellipse((sw * 0.36, sh * 0.54, sw * 1.22, sh * 1.16), fill=g_br)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=34)).resize((w, h), Image.Resampling.BILINEAR)

    # Composite glow onto dark gradient and convert to RGB so subsequent RGBA draws alpha-blend properly!
    return Image.alpha_composite(bg, glow).convert("RGB")


def _draw_footer_emblem(draw: ImageDraw.ImageDraw, x: int, cy: int, accent: tuple[int, int, int]) -> None:
    draw.polygon([(x, cy - 11), (x + 15, cy), (x, cy + 11)], fill=(*accent, 245))
    draw.polygon([(x + 32, cy - 11), (x + 17, cy), (x + 32, cy + 11)], fill=(*accent, 210))
    draw.ellipse((x + 12, cy - 4, x + 20, cy + 4), fill=(255, 255, 255, 250))


def _countdown_label(days_left: int) -> tuple[str, tuple[int, int, int], tuple[int, int, int]]:
    if days_left <= 0:
        return "TEST TODAY!", (255, 86, 112), (255, 255, 255)
    if days_left == 1:
        return "1 DAY TO GO", (255, 174, 58), (24, 14, 6)
    return f"{days_left} DAYS TO GO", (252, 211, 102), (24, 18, 8)


def render_overview_card_png(
    *,
    batch_key: str,
    batch_title: str,
    test_name: str,
    test_subtitle: str,
    test_date: date,
    days_left: int,
    subjects: dict[str, list[str]],
) -> bytes:
    """Render the crisp 4-subject HD Dark-Glassmorphic Overview Card PNG."""
    cache_key = (
        "overview_v2",
        batch_key,
        batch_title,
        test_name,
        test_date.isoformat(),
        days_left,
        tuple((k, tuple(subjects.get(k) or ())) for k in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY")),
    )
    if cache_key in _PNG_CACHE:
        _PNG_CACHE.move_to_end(cache_key)
        return _PNG_CACHE[cache_key]

    theme = BATCH_THEMES.get(batch_key, BATCH_THEMES["yakeen2"])
    W = 1080
    PAD = 54
    CONTENT_W = W - 2 * PAD

    f_pill = _get_font(22, bold=True)
    f_title = _get_font(54, bold=True)
    f_sub = _get_font(25, bold=False)
    f_test = _get_font(44, bold=True)
    f_ttype = _get_font(25, bold=False)
    f_date = _get_font(29, bold=True)
    f_cd = _get_font(24, bold=True)
    f_subj = _get_font(35, bold=True)
    f_cnt = _get_font(20, bold=True)
    f_ch = _get_font(25, bold=False)
    f_foot_b = _get_font(28, bold=True)
    f_foot_r = _get_font(23, bold=False)

    subj_order = ["PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY"]
    total_chapters = sum(len(subjects.get(s) or []) for s in subj_order)

    HERO_Y = 232
    HERO_H = 216
    SUBJ_START_Y = HERO_Y + HERO_H + 28
    CARD_H = 176
    CARD_GAP = 22
    FOOTER_Y = SUBJ_START_Y + 4 * CARD_H + 3 * CARD_GAP + 30
    H = FOOTER_Y + 82

    img = _make_gradient_bg_rgb(W, H, theme)
    draw = ImageDraw.Draw(img, "RGBA")

    # 1. Top Pill Badge (left) + Total Chapters Pill (right) — NO decorative symbols!
    pill_text = theme["badge"]
    pill_w = int(_text_w(draw, pill_text, f_pill) + 66)
    pill_h = 46
    draw.rounded_rectangle((PAD, 46, PAD + pill_w, 46 + pill_h), radius=23, fill=(*theme["pill_bg"], 255))
    draw.ellipse((PAD + 18, 46 + 17, PAD + 30, 46 + 29), fill=(*theme["pill_fg"], 255))
    draw.text((PAD + 40, 46 + 10), pill_text, font=f_pill, fill=(*theme["pill_fg"], 255))

    tot_lbl = f"{total_chapters} TOTAL CHAPTERS"
    tot_w = int(_text_w(draw, tot_lbl, f_cnt) + 42)
    draw.rounded_rectangle(
        (W - PAD - tot_w, 48, W - PAD, 48 + 42),
        radius=21,
        fill=(255, 255, 255, 18),
        outline=(255, 255, 255, 58),
        width=2,
    )
    draw.text((W - PAD - tot_w + 21, 57), tot_lbl, font=f_cnt, fill=(235, 230, 248, 235))

    # 2. Batch Title & Subtitle
    draw.text((PAD, 112), _truncate_text(draw, batch_title, f_title, CONTENT_W), font=f_title, fill=(255, 255, 255, 255))
    draw.text(
        (PAD, 178),
        "Next upcoming test  ·  tap any subject button below for full checklist",
        font=f_sub,
        fill=(204, 198, 224, 225),
    )

    # 3. Hero Test Dark Glass Panel (true translucent dark slate!)
    hero_box = (PAD, HERO_Y, W - PAD, HERO_Y + HERO_H)
    draw.rounded_rectangle(hero_box, radius=28, fill=(255, 255, 255, 18), outline=(255, 255, 255, 48), width=2)
    draw.line([(PAD + 28, HERO_Y + 2), (W - PAD - 28, HERO_Y + 2)], fill=(255, 255, 255, 65), width=2)

    draw.text((PAD + 34, HERO_Y + 24), _truncate_text(draw, test_name, f_test, CONTENT_W - 68), font=f_test, fill=(255, 255, 255, 255))
    draw.text((PAD + 34, HERO_Y + 80), _truncate_text(draw, test_subtitle, f_ttype, CONTENT_W - 68), font=f_ttype, fill=(200, 194, 220, 220))

    date_str = test_date.strftime("%A, %d %B %Y")
    draw.text((PAD + 34, HERO_Y + 126), date_str, font=f_date, fill=(*theme["date_fg"], 255))

    # Countdown Pill (right-aligned)
    cd_txt, cd_bg, cd_fg = _countdown_label(days_left)
    cd_w = int(_text_w(draw, cd_txt, f_cd) + 44)
    cd_h = 46
    cd_x = W - PAD - 32 - cd_w
    cd_y = HERO_Y + 118
    draw.rounded_rectangle((cd_x, cd_y, cd_x + cd_w, cd_y + cd_h), radius=23, fill=(*cd_bg, 255))
    draw.text((cd_x + 22, cd_y + 9), cd_txt, font=f_cd, fill=(*cd_fg, 255))

    # Proportional 4-Subject Color Weightage Strip along bottom of Hero Card
    bar_x1 = PAD + 34
    bar_x2 = W - PAD - 34
    bar_y = HERO_Y + HERO_H - 22
    bar_w = bar_x2 - bar_x1
    draw.rounded_rectangle((bar_x1, bar_y, bar_x2, bar_y + 7), radius=3, fill=(255, 255, 255, 26))
    denom = max(1, total_chapters)
    cur_x = float(bar_x1)
    for idx_s, sk in enumerate(subj_order):
        cnt_s = len(subjects.get(sk) or [])
        if cnt_s <= 0:
            continue
        seg_w = (cnt_s / denom) * bar_w
        x_end = bar_x2 if idx_s == len(subj_order) - 1 else min(bar_x2, cur_x + seg_w - 5)
        if x_end > cur_x + 4:
            draw.rounded_rectangle((cur_x, bar_y, x_end, bar_y + 7), radius=3, fill=(*SUBJECT_META[sk]["accent"], 240))
        cur_x += seg_w

    # 4. Subject Cards (dark glass with crisp neon left accent bar & ultra-readable text)
    for i, sk in enumerate(subj_order):
        meta = SUBJECT_META[sk]
        chs = subjects.get(sk) or []
        cy = SUBJ_START_Y + i * (CARD_H + CARD_GAP)

        # Dark translucent card body + subtle neon border
        draw.rounded_rectangle(
            (PAD, cy, W - PAD, cy + CARD_H),
            radius=24,
            fill=(22, 19, 36, 205),
            outline=meta["card_border"],
            width=2,
        )
        # Soft translucent subject tint across entire card (subtle 8% alpha — never blocks text!)
        draw.rounded_rectangle(
            (PAD + 2, cy + 2, W - PAD - 2, cy + CARD_H - 2),
            radius=22,
            fill=(*meta["accent"], 16),
        )
        # Left vertical neon accent pill stripe (14px wide)
        draw.rounded_rectangle((PAD, cy, PAD + 14, cy + CARD_H), radius=7, fill=(*meta["accent"], 255))

        # Subject Title (bright neon color on dark card — super sharp!)
        draw.text((PAD + 38, cy + 22), meta["title"], font=f_subj, fill=(*meta["accent"], 255))

        # Chapter count badge pill (top right)
        cnt_lbl = f"{len(chs)} CHAPTER" if len(chs) == 1 else f"{len(chs)} CHAPTERS"
        b_w = int(_text_w(draw, cnt_lbl, f_cnt) + 38)
        b_h = 38
        b_x = W - PAD - 28 - b_w
        b_y = cy + 22
        draw.rounded_rectangle(
            (b_x, b_y, b_x + b_w, b_y + b_h),
            radius=19,
            fill=meta["badge_bg"],
            outline=meta["badge_border"],
            width=2,
        )
        draw.text((b_x + 19, b_y + 7), cnt_lbl, font=f_cnt, fill=(*meta["accent"], 255))

        # Chapters 2-line preview in crisp near-white
        ch_text = "  ·  ".join(chs) if chs else "Syllabus not listed for this test"
        wrapped = _wrap_lines(draw, ch_text, f_ch, CONTENT_W - 68, max_lines=2)
        for li, line_s in enumerate(wrapped):
            draw.text(
                (PAD + 38, cy + 80 + li * 37),
                line_s,
                font=f_ch,
                fill=(238, 235, 248, 245) if chs else (168, 162, 190, 200),
            )

    # 5. Footer
    draw.line([(PAD, FOOTER_Y - 12), (W - PAD, FOOTER_Y - 12)], fill=(255, 255, 255, 36), width=2)
    _draw_footer_emblem(draw, PAD, FOOTER_Y + 26, theme["accent"])
    draw.text((PAD + 44, FOOTER_Y + 10), "ELISHA PRO", font=f_foot_b, fill=(255, 255, 255, 250))
    right_hint = "tap a subject or switch batch below"
    rh_w = _text_w(draw, right_hint, f_foot_r)
    draw.text((W - PAD - rh_w, FOOTER_Y + 13), right_hint, font=f_foot_r, fill=(196, 190, 218, 215))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()

    _PNG_CACHE[cache_key] = data
    if len(_PNG_CACHE) > _PNG_CACHE_MAX:
        _PNG_CACHE.popitem(last=False)
    return data


def render_subject_detail_card_png(
    *,
    batch_key: str,
    batch_title: str,
    test_name: str,
    test_date: date,
    days_left: int,
    subject_key: str,
    chapters: list[str],
) -> bytes:
    """Render a Focused Subject Spotlight HD PNG Card with crisp numbered chapter rows."""
    sk = subject_key.upper()
    cache_key = ("detail_v2", batch_key, batch_title, test_name, test_date.isoformat(), days_left, sk, tuple(chapters))
    if cache_key in _PNG_CACHE:
        _PNG_CACHE.move_to_end(cache_key)
        return _PNG_CACHE[cache_key]

    theme = BATCH_THEMES.get(batch_key, BATCH_THEMES["yakeen2"])
    meta = SUBJECT_META.get(sk, SUBJECT_META["PHYSICS"])
    accent = meta["accent"]

    W = 1080
    PAD = 54
    CONTENT_W = W - 2 * PAD

    f_pill = _get_font(22, bold=True)
    f_title = _get_font(50, bold=True)
    f_sub = _get_font(25, bold=False)
    f_test = _get_font(38, bold=True)
    f_date = _get_font(27, bold=True)
    f_cd = _get_font(23, bold=True)
    f_num = _get_font(22, bold=True)
    f_ch = _get_font(27, bold=True)
    f_ch_sm = _get_font(23, bold=True)
    f_foot_b = _get_font(28, bold=True)
    f_foot_r = _get_font(23, bold=False)

    chs = chapters or ["No chapters listed for this subject."]
    use_two_cols = len(chs) >= 9
    rows_count = (len(chs) + 1) // 2 if use_two_cols else len(chs)
    ROW_H = 78 if use_two_cols else 84
    ROW_GAP = 14

    HEADER_BLOCK_Y = 204
    HEADER_BLOCK_H = 148
    LIST_START_Y = HEADER_BLOCK_Y + HEADER_BLOCK_H + 28
    FOOTER_Y = LIST_START_Y + rows_count * ROW_H + max(0, rows_count - 1) * ROW_GAP + 34
    H = max(860, FOOTER_Y + 84)

    img = _make_gradient_bg_rgb(W, H, theme, extra_glow=(*accent, 78))
    draw = ImageDraw.Draw(img, "RGBA")

    # 1. Top Pill Badge (NO decorative symbols!)
    pill_text = f"ELISHA • {sk} SYLLABUS"
    pill_w = int(_text_w(draw, pill_text, f_pill) + 64)
    draw.rounded_rectangle((PAD, 44, PAD + pill_w, 90), radius=23, fill=(*accent, 255))
    draw.ellipse((PAD + 18, 61, PAD + 30, 73), fill=(18, 14, 24, 255))
    draw.text((PAD + 40, 54), pill_text, font=f_pill, fill=(18, 14, 24, 255))

    # 2. Subject Spotlight Headline
    cnt_txt = f"{len(chapters)} Chapter" if len(chapters) == 1 else f"{len(chapters)} Chapters"
    draw.text((PAD, 108), f"{meta['title']}  ·  {cnt_txt}", font=f_title, fill=(255, 255, 255, 255))
    draw.text((PAD, 168), _truncate_text(draw, batch_title, f_sub, CONTENT_W), font=f_sub, fill=(204, 198, 224, 225))

    # 3. Compact Test Meta Glass Card
    draw.rounded_rectangle(
        (PAD, HEADER_BLOCK_Y, W - PAD, HEADER_BLOCK_Y + HEADER_BLOCK_H),
        radius=24,
        fill=(255, 255, 255, 18),
        outline=meta["card_border"],
        width=2,
    )
    draw.rounded_rectangle((PAD, HEADER_BLOCK_Y, PAD + 12, HEADER_BLOCK_Y + HEADER_BLOCK_H), radius=6, fill=(*accent, 255))
    draw.text((PAD + 34, HEADER_BLOCK_Y + 24), _truncate_text(draw, test_name, f_test, CONTENT_W - 60), font=f_test, fill=(255, 255, 255, 255))
    draw.text((PAD + 34, HEADER_BLOCK_Y + 86), test_date.strftime("%A, %d %B %Y"), font=f_date, fill=(*accent, 255))

    cd_txt, cd_bg, cd_fg = _countdown_label(days_left)
    cd_w = int(_text_w(draw, cd_txt, f_cd) + 42)
    cd_x = W - PAD - 28 - cd_w
    cd_y = HEADER_BLOCK_Y + 78
    draw.rounded_rectangle((cd_x, cd_y, cd_x + cd_w, cd_y + 44), radius=22, fill=(*cd_bg, 255))
    draw.text((cd_x + 21, cd_y + 8), cd_txt, font=f_cd, fill=(*cd_fg, 255))

    # 4. Numbered Chapter Glass Rows
    col_gap = 18
    col_w = (CONTENT_W - col_gap) // 2 if use_two_cols else CONTENT_W
    ch_font = f_ch_sm if use_two_cols else f_ch

    for idx, ch in enumerate(chs):
        if use_two_cols:
            col_i = idx % 2
            row_i = idx // 2
            x0 = PAD + col_i * (col_w + col_gap)
        else:
            row_i = idx
            x0 = PAD
        y0 = LIST_START_Y + row_i * (ROW_H + ROW_GAP)

        draw.rounded_rectangle(
            (x0, y0, x0 + col_w, y0 + ROW_H),
            radius=18,
            fill=(22, 20, 38, 210),
            outline=meta["card_border"],
            width=2,
        )
        draw.rounded_rectangle(
            (x0 + 2, y0 + 2, x0 + col_w - 2, y0 + ROW_H - 2),
            radius=16,
            fill=(*accent, 14),
        )
        num_s = f"{idx + 1:02d}"
        draw.rounded_rectangle(
            (x0 + 16, y0 + (ROW_H - 40) // 2, x0 + 64, y0 + (ROW_H + 40) // 2),
            radius=12,
            fill=meta["badge_bg"],
            outline=meta["badge_border"],
            width=1,
        )
        nw = _text_w(draw, num_s, f_num)
        draw.text((x0 + 40 - nw / 2, y0 + (ROW_H - 26) // 2), num_s, font=f_num, fill=(*accent, 255))

        avail_w = col_w - 94
        wrapped = _wrap_lines(draw, ch, ch_font, avail_w, max_lines=2)
        if len(wrapped) == 1:
            th = _text_h(draw, wrapped[0], ch_font)
            draw.text((x0 + 78, y0 + (ROW_H - th) / 2 - 2), wrapped[0], font=ch_font, fill=(246, 244, 254, 255))
        else:
            step = 26 if use_two_cols else 30
            start_ty = y0 + (ROW_H - step * 2) // 2 - 2
            for li, l_txt in enumerate(wrapped):
                draw.text((x0 + 78, start_ty + li * step), l_txt, font=ch_font, fill=(246, 244, 254, 255))

    # 5. Footer
    draw.line([(PAD, FOOTER_Y - 12), (W - PAD, FOOTER_Y - 12)], fill=(255, 255, 255, 36), width=2)
    _draw_footer_emblem(draw, PAD, FOOTER_Y + 26, accent)
    draw.text((PAD + 44, FOOTER_Y + 10), "ELISHA PRO", font=f_foot_b, fill=(255, 255, 255, 250))
    right_hint = "tap All Subjects or another subject below"
    rh_w = _text_w(draw, right_hint, f_foot_r)
    draw.text((W - PAD - rh_w, FOOTER_Y + 13), right_hint, font=f_foot_r, fill=(196, 190, 218, 215))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()

    _PNG_CACHE[cache_key] = data
    if len(_PNG_CACHE) > _PNG_CACHE_MAX:
        _PNG_CACHE.popitem(last=False)
    return data

"""ELISHA Class Mode & Night Mode PNG announcement card generator (V3)."""
from __future__ import annotations

import asyncio
import io
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT_DIR = Path(__file__).resolve().parents[2]
AVATAR_CANDIDATES = (
    ROOT_DIR / "assets" / "elisha_avatar.jpg",
    ROOT_DIR / "assets" / "elisha_avatar.png",
    ROOT_DIR / "assets" / "elisha_avatar.webp",
)


def _find_font(bold: bool = False, italic: bool = False, script: bool = False) -> str | None:
    search_dirs = [
        str(ROOT_DIR / "profile_fonts"),
        "/data/data/com.termux/files/usr/share/fonts/TTF",
        "/data/data/com.termux/files/usr/share/fonts/OTF",
        "/system/fonts",
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
        "/usr/share/fonts/truetype/noto",
    ]
    if script:
        tokens = ("satisfy", "dancing", "pacifico", "serif-italic", "georgia", "dejavuserif-italic", "dejavusans-oblique")
    elif bold:
        tokens = ("roboto-bold", "robotostatic-bold", "dejavusans-bold", "notosans-bold", "liberationsans-bold")
    elif italic:
        tokens = ("roboto-italic", "dejavusans-oblique", "dejavuserif-italic", "notosans-italic", "liberationsans-italic")
    else:
        tokens = ("roboto-regular", "robotostatic-regular", "dejavusans.ttf", "notosans-regular", "liberationsans-regular")

    found: dict[str, str] = {}
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        try:
            for fname in os.listdir(d):
                low = fname.lower()
                if low.endswith((".ttf", ".otf")) and low not in found:
                    found[low] = os.path.join(d, fname)
        except OSError:
            continue

    for tok in tokens:
        for name, path in found.items():
            if tok in name:
                return path
    for path in found.values():
        return path
    return None


def _load_font(size: int, *, bold: bool = False, italic: bool = False, script: bool = False):
    path = _find_font(bold=bold, italic=italic, script=script)
    if path:
        try:
            return ImageFont.truetype(path, int(size))
        except Exception:
            pass
    return ImageFont.load_default()


async def get_elisha_avatar_bytes(bot=None) -> bytes | None:
    """Load ELISHA avatar from local assets/ or auto-fetch from bot's Telegram DP."""
    for p in AVATAR_CANDIDATES:
        if p.is_file() and p.stat().st_size > 100:
            try:
                return p.read_bytes()
            except OSError:
                pass

    if bot is None:
        return None

    try:
        me = await bot.get_me()
        photos = await bot.get_user_profile_photos(user_id=me.id, limit=1)
        if photos.total_count and photos.photos:
            f = await bot.get_file(photos.photos[0][-1].file_id)
            raw = bytes(await f.download_as_bytearray())
            cache_path = ROOT_DIR / "assets" / "elisha_avatar.jpg"
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_bytes(raw)
            return raw
    except Exception:
        pass
    return None


def _draw_four_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill):
    ir = r * 0.27
    pts = [
        (cx, cy - r),
        (cx + ir, cy - ir),
        (cx + r, cy),
        (cx + ir, cy + ir),
        (cx, cy + r),
        (cx - ir, cy + ir),
        (cx - r, cy),
        (cx - ir, cy - ir),
    ]
    draw.polygon(pts, fill=fill)


def _draw_sparkle_cluster(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float, primary_fill, secondary_fill):
    """Draw a crisp 3-star sparkle cluster."""
    _draw_four_star(draw, cx, cy, 22 * scale, primary_fill)
    _draw_four_star(draw, cx + 25 * scale, cy - 17 * scale, 12.5 * scale, secondary_fill)
    _draw_four_star(draw, cx - 21 * scale, cy + 16 * scale, 10 * scale, secondary_fill)


def _draw_wing_bracket(draw: ImageDraw.ImageDraw, cx: float, cy: float, flip: bool, fill):
    """Draw decorative calligraphic 𓆩 / 𓆪 wing accent flanking the signature."""
    s = -1 if flip else 1
    pts = [
        (cx + s * 19, cy - 22),
        (cx + s * 3, cy - 8),
        (cx - s * 14, cy),
        (cx + s * 3, cy + 8),
        (cx + s * 19, cy + 22),
        (cx + s * 11, cy + 7),
        (cx - s * 3, cy),
        (cx + s * 11, cy - 7),
    ]
    draw.polygon(pts, fill=fill)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_mode_banner_png(
    *,
    mode: str,
    is_on: bool,
    start_text: str,
    end_text: str,
    admins_exempt: bool = True,
    avatar_bytes: bytes | None = None,
) -> io.BytesIO:
    """Render a full-bleed zoomed 1440x1160 ELISHA banner card (bright, vibrant themes)."""
    W, H = 1440, 1160

    if mode == "day" and is_on:
        # Bright Royal Ocean Blue -> Azure Cobalt (Crisp daytime focus, not dark)
        theme = {
            "bg_top": (30, 92, 178),
            "bg_mid": (24, 74, 150),
            "bg_bot": (18, 52, 112),
            "glow1": (56, 189, 248, 85),
            "glow2": (96, 165, 250, 70),
            "accent": (125, 211, 252),
            "accent2": (165, 243, 252),
            "accent_hex": "#7DD3FC",
            "accent2_hex": "#A5F3FC",
            "pill_bg": (20, 64, 130),
            "pill_border": (125, 211, 252),
            "pill_txt": (240, 249, 255),
            "box_bg": (18, 56, 116, 215),
            "box_border": (125, 211, 252, 165),
            "top_tag": "ELISHA · CLASS MODE",
            "title": "CLASS IN SESSION",
            "status_pill": "LIVE NOW",
            "subtitle_pre": "Chat is paused until ",
            "subtitle_hl": end_text,
            "body": (
                f"Class Mode is active. Chat stays quiet until {end_text} — "
                "full focus on your lecture. "
                + (
                    "Admins remain exempt during this window."
                    if admins_exempt
                    else "Admins are silenced too during this window."
                )
            ),
            "footer_right": "class mode: on",
            "badge": "book",
        }
    elif mode == "day" and not is_on:
        # Fresh Bright Emerald Teal -> Lagoon Mint (Refreshing & open)
        theme = {
            "bg_top": (15, 118, 110),
            "bg_mid": (13, 96, 92),
            "bg_bot": (10, 68, 70),
            "glow1": (52, 211, 153, 88),
            "glow2": (253, 224, 71, 58),
            "accent": (110, 231, 183),
            "accent2": (253, 224, 71),
            "accent_hex": "#6EE7B7",
            "accent2_hex": "#FDE047",
            "pill_bg": (11, 78, 74),
            "pill_border": (110, 231, 183),
            "pill_txt": (236, 253, 245),
            "box_bg": (10, 72, 72, 215),
            "box_border": (110, 231, 183, 165),
            "top_tag": "ELISHA · CLASS MODE",
            "title": "CLASS MODE OVER",
            "status_pill": "CHAT OPEN",
            "subtitle_pre": "Session ended at ",
            "subtitle_hl": end_text,
            "body": (
                f"Class hours ({start_text} – {end_text} IST) are over! "
                "Take a quick break, revise your notes, and jump back in — "
                "the group chat is open for everyone now."
            ),
            "footer_right": "class mode: off",
            "badge": "sun",
        }
    elif mode == "night" and is_on:
        # Rich Vibrant Twilight Indigo -> Amethyst Purple (Cozy night sky, not black)
        theme = {
            "bg_top": (67, 56, 168),
            "bg_mid": (55, 44, 142),
            "bg_bot": (38, 30, 102),
            "glow1": (167, 139, 250, 90),
            "glow2": (244, 114, 182, 68),
            "accent": (216, 180, 254),
            "accent2": (249, 168, 212),
            "accent_hex": "#D8B4FE",
            "accent2_hex": "#F9A8D4",
            "pill_bg": (48, 38, 126),
            "pill_border": (216, 180, 254),
            "pill_txt": (250, 245, 255),
            "box_bg": (42, 34, 112, 218),
            "box_border": (216, 180, 254, 165),
            "top_tag": "ELISHA · NIGHT MODE",
            "title": "NIGHT MODE",
            "status_pill": "ACTIVE",
            "subtitle_pre": "Quiet hours run until ",
            "subtitle_hl": end_text,
            "body": (
                f"Shhh... The group is resting until {end_text}. "
                "Sleep well, champ — tomorrow needs you at 100%. "
                + (
                    "Admins remain exempt during this window."
                    if admins_exempt
                    else "Admins are silenced too during this window."
                )
            ),
            "footer_right": "good night, future doctors",
            "badge": "moon",
        }
    else:
        # Warm Bright Sunrise Coral-Amber -> Sunset Rose (Energetic morning dawn)
        theme = {
            "bg_top": (194, 78, 42),
            "bg_mid": (158, 56, 62),
            "bg_bot": (108, 36, 68),
            "glow1": (251, 191, 36, 92),
            "glow2": (251, 146, 60, 78),
            "accent": (254, 240, 138),
            "accent2": (253, 186, 116),
            "accent_hex": "#FEF08A",
            "accent2_hex": "#FDBA74",
            "pill_bg": (132, 46, 42),
            "pill_border": (254, 240, 138),
            "pill_txt": (255, 251, 235),
            "box_bg": (118, 40, 56, 215),
            "box_border": (254, 240, 138, 165),
            "top_tag": "ELISHA · NIGHT MODE",
            "title": "GOOD MORNING",
            "status_pill": "CHAT OPEN",
            "subtitle_pre": "Quiet hours ended at ",
            "subtitle_hl": end_text,
            "body": (
                "A brand new day begins! Night Mode is now OFF — "
                "the chat is open and your NEET goals are waiting. "
                "Let's make today count!"
            ),
            "footer_right": "rise & shine, future doctors",
            "badge": "sun",
        }

    # 3-stop vibrant vertical gradient (edge-to-edge, ZERO outer margin)
    strip = Image.new("RGB", (1, H))
    spx = strip.load()
    mid_y = int(H * 0.48)
    for yy in range(H):
        if yy <= mid_y:
            t = yy / max(1, mid_y)
            c0, c1 = theme["bg_top"], theme["bg_mid"]
        else:
            t = (yy - mid_y) / max(1, H - 1 - mid_y)
            c0, c1 = theme["bg_mid"], theme["bg_bot"]
        spx[0, yy] = (
            int(c0[0] + (c1[0] - c0[0]) * t),
            int(c0[1] + (c1[1] - c0[1]) * t),
            int(c0[2] + (c1[2] - c0[2]) * t),
        )
    canvas = strip.resize((W, H), Image.Resampling.BILINEAR).convert("RGBA")

    # Ambient luminous radial glows
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-180, -140, 760, 640), fill=theme["glow1"])
    gd.ellipse((780, 480, 1620, 1240), fill=theme["glow2"])
    gd.ellipse((860, -160, 1600, 500), fill=theme["glow1"])
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    canvas = Image.alpha_composite(canvas, glow)

    # Subtle dot matrix across upper half
    dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dotd = ImageDraw.Draw(dots)
    for gx in range(28, W - 20, 48):
        for gy in range(24, 540, 48):
            alpha = max(0, int(36 * (1.0 - gy / 540.0)))
            if alpha > 4:
                dotd.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(255, 255, 255, alpha))
    canvas = Image.alpha_composite(canvas, dots)

    # Full-bleed top accent bar + subtle watermark + quote box
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)

    # Full-width top luminous accent bar (edge to edge)
    pd.rectangle((0, 0, W, 10), fill=theme["accent"] + (245,))
    pd.rectangle((0, H - 8, W, H), fill=theme["accent2"] + (220,))

    # Subtle decorative watermark on right side
    wm_col = (255, 255, 255, 28)
    if mode == "night":
        pd.ellipse((1060, 120, 1360, 420), fill=wm_col)
        pd.ellipse((1130, 96, 1405, 370), fill=(0, 0, 0, 0))
    else:
        pd.polygon([(1080, 220), (1220, 252), (1220, 404), (1080, 372)], fill=wm_col)
        pd.polygon([(1368, 220), (1232, 252), (1232, 404), (1368, 372)], fill=wm_col)

    # Large zoomed-in quote box (wide, minimal side margin = 44px)
    pd.rounded_rectangle(
        (44, 578, W - 44, 902),
        radius=34,
        fill=theme["box_bg"],
        outline=theme["box_border"],
        width=3,
    )
    pd.rounded_rectangle(
        (76, 616, 88, 864),
        radius=6,
        fill=theme["accent"] + (255,),
    )
    canvas = Image.alpha_composite(canvas, panel)

    # Top-left pill (with vector 4-point star — ZERO missing-glyph boxes!)
    draw_rgba = ImageDraw.Draw(canvas)
    f_pill = _load_font(30, bold=True)
    pill_txt = theme["top_tag"]
    pt_b = draw_rgba.textbbox((0, 0), pill_txt, font=f_pill)
    pill_h = 62
    pill_w = (pt_b[2] - pt_b[0]) + 92
    draw_rgba.rounded_rectangle(
        (44, 42, 44 + pill_w, 42 + pill_h),
        radius=31,
        fill=theme["pill_bg"] + (245,),
        outline=theme["pill_border"] + (235,),
        width=3,
    )
    _draw_four_star(draw_rgba, 44 + 34, 42 + pill_h // 2, 11, theme["accent"] + (255,))
    draw_rgba.text(
        (44 + 60, 42 + (pill_h - (pt_b[3] - pt_b[1])) // 2 - pt_b[1]),
        pill_txt,
        font=f_pill,
        fill=theme["pill_txt"] + (255,),
    )

    # Top-right ✨ sparkle cluster
    _draw_sparkle_cluster(
        draw_rgba,
        W - 86,
        74,
        1.35,
        theme["accent"] + (255,),
        theme["accent2"] + (255,),
    )

    # Large zoomed circular ELISHA avatar (diameter 316px!)
    av_size = 316
    av_cx, av_cy = 224, 330
    av_x, av_y = av_cx - av_size // 2, av_cy - av_size // 2

    av_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(av_glow).ellipse(
        (av_x - 22, av_y - 22, av_x + av_size + 22, av_y + av_size + 22),
        fill=theme["accent"] + (135,),
    )
    av_glow = av_glow.filter(ImageFilter.GaussianBlur(24))
    canvas = Image.alpha_composite(canvas, av_glow)

    ring_d = av_size + 22
    ring_ss = 4
    ring_grad = Image.new("RGBA", (ring_d * ring_ss, 1))
    rgpx = ring_grad.load()
    for xx in range(ring_d * ring_ss):
        t = xx / max(1, ring_d * ring_ss - 1)
        a1, a2 = theme["accent"], theme["accent2"]
        rgpx[xx, 0] = (
            int(a1[0] + (a2[0] - a1[0]) * t),
            int(a1[1] + (a2[1] - a1[1]) * t),
            int(a1[2] + (a2[2] - a1[2]) * t),
            255,
        )
    ring_grad = ring_grad.resize((ring_d * ring_ss, ring_d * ring_ss), Image.Resampling.BILINEAR)
    r_mask = Image.new("L", (ring_d * ring_ss, ring_d * ring_ss), 0)
    rmd = ImageDraw.Draw(r_mask)
    rmd.ellipse((0, 0, ring_d * ring_ss - 1, ring_d * ring_ss - 1), fill=255)
    pad = 8 * ring_ss
    rmd.ellipse((pad, pad, ring_d * ring_ss - 1 - pad, ring_d * ring_ss - 1 - pad), fill=0)
    ring_grad.putalpha(r_mask)
    canvas.alpha_composite(
        ring_grad.resize((ring_d, ring_d), Image.Resampling.LANCZOS),
        (av_cx - ring_d // 2, av_cy - ring_d // 2),
    )

    av_pasted = False
    if avatar_bytes:
        try:
            av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA")
            av = ImageOps.fit(av, (av_size, av_size), method=Image.Resampling.LANCZOS)
            mask = Image.new("L", (av_size * 4, av_size * 4), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, av_size * 4 - 1, av_size * 4 - 1), fill=255)
            av.putalpha(mask.resize((av_size, av_size), Image.Resampling.LANCZOS))
            canvas.alpha_composite(av, (av_x, av_y))
            av_pasted = True
        except Exception:
            av_pasted = False

    if not av_pasted:
        disc = Image.new("RGBA", (av_size * 4, av_size * 4), (0, 0, 0, 0))
        ImageDraw.Draw(disc).ellipse((0, 0, av_size * 4 - 1, av_size * 4 - 1), fill=theme["pill_bg"] + (255,))
        canvas.alpha_composite(disc.resize((av_size, av_size), Image.Resampling.LANCZOS), (av_x, av_y))

    # Circular mode badge at bottom-right of avatar
    bcx, bcy, br = av_cx + 114, av_cy + 112, 48
    badge_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(badge_layer)
    bd.ellipse((bcx - br - 7, bcy - br - 7, bcx + br + 7, bcy + br + 7), fill=theme["bg_bot"] + (255,))
    bd.ellipse((bcx - br, bcy - br, bcx + br, bcy + br), fill=theme["pill_bg"] + (255,), outline=theme["accent"] + (255,), width=4)
    if theme["badge"] == "moon":
        bd.ellipse((bcx - 21, bcy - 21, bcx + 21, bcy + 21), fill=theme["accent"] + (255,))
        bd.ellipse((bcx - 6, bcy - 26, bcx + 28, bcy + 12), fill=theme["pill_bg"] + (255,))
    elif theme["badge"] == "book":
        bd.rectangle((bcx - 22, bcy - 15, bcx - 3, bcy + 15), fill=theme["accent"] + (255,))
        bd.rectangle((bcx + 3, bcy - 15, bcx + 22, bcy + 15), fill=theme["accent2"] + (255,))
    else:
        bd.ellipse((bcx - 15, bcy - 15, bcx + 15, bcy + 15), fill=theme["accent"] + (255,))
        for ang in range(0, 360, 45):
            rad = math.radians(ang)
            bd.line(
                (bcx + 20 * math.cos(rad), bcy + 20 * math.sin(rad),
                 bcx + 29 * math.cos(rad), bcy + 29 * math.sin(rad)),
                fill=theme["accent2"] + (255,),
                width=4,
            )
    canvas = Image.alpha_composite(canvas, badge_layer)

    # Flatten to RGB for razor-sharp large typography
    img = canvas.convert("RGB")
    draw = ImageDraw.Draw(img)

    if not av_pasted:
        f_mono = _load_font(120, bold=True)
        mb = draw.textbbox((0, 0), "E", font=f_mono)
        draw.text(
            (av_cx - (mb[2] - mb[0]) // 2, av_cy - (mb[3] - mb[1]) // 2 - mb[1]),
            "E",
            font=f_mono,
            fill=theme["accent_hex"],
        )

    # Right-side Zoomed Title + Accent Bars + Status Pill + Subtitle
    tx = 446
    f_title = _load_font(88, bold=True)
    draw.text((tx, 168), theme["title"], font=f_title, fill="#FFFFFF")

    draw.rounded_rectangle((tx, 276, tx + 156, 287), radius=5, fill=theme["accent_hex"])
    draw.rounded_rectangle((tx + 170, 276, tx + 216, 287), radius=5, fill=theme["accent2_hex"])

    # Status pill (with vector star — ZERO missing-glyph boxes!)
    f_st = _load_font(30, bold=True)
    st_text = theme["status_pill"]
    stb = draw.textbbox((0, 0), st_text, font=f_st)
    st_h = 58
    st_w = (stb[2] - stb[0]) + 86
    draw.rounded_rectangle(
        (tx, 316, tx + st_w, 316 + st_h),
        radius=29,
        fill=theme["pill_bg"],
        outline=theme["accent_hex"],
        width=3,
    )
    _draw_four_star(draw, tx + 32, 316 + st_h // 2, 10, theme["accent_hex"])
    draw.text(
        (tx + 56, 316 + (st_h - (stb[3] - stb[1])) // 2 - stb[1]),
        st_text,
        font=f_st,
        fill=theme["accent_hex"],
    )

    f_sub = _load_font(44, bold=False)
    f_sub_b = _load_font(44, bold=True)
    draw.text((tx, 408), theme["subtitle_pre"], font=f_sub, fill="#F1F5F9")
    pre_w = draw.textbbox((0, 0), theme["subtitle_pre"], font=f_sub)[2]
    draw.text((tx + pre_w, 408), theme["subtitle_hl"], font=f_sub_b, fill=theme["accent2_hex"])

    # Center sparkle divider
    div_y = 532
    draw.line((54, div_y, W // 2 - 62, div_y), fill=theme["box_border"][:3], width=3)
    draw.line((W // 2 + 62, div_y, W - 54, div_y), fill=theme["box_border"][:3], width=3)
    _draw_four_star(draw, W // 2 - 32, div_y, 8, theme["accent2_hex"])
    _draw_four_star(draw, W // 2, div_y, 18, theme["accent_hex"])
    _draw_four_star(draw, W // 2 + 32, div_y, 8, theme["accent2_hex"])

    # Quote box body text (large, super readable on mobile!)
    f_body = _load_font(44, bold=False)
    body_lines = _wrap_text(draw, theme["body"], f_body, W - 188)
    line_h = 64
    total_body_h = len(body_lines) * line_h
    by = 578 + max(28, (324 - total_body_h) // 2)
    for line in body_lines:
        draw.text((116, by), line, font=f_body, fill="#FFFFFF")
        by += line_h

    # Footer separator line
    draw.line((44, 948, W - 44, 948), fill=theme["box_border"][:3], width=3)

    # Bottom-left: ✨ sparkle cluster + ELISHA
    _draw_sparkle_cluster(draw, 84, 1004, 1.15, theme["accent_hex"], theme["accent2_hex"])
    f_brand = _load_font(42, bold=True)
    draw.text((134, 980), "ELISHA", font=f_brand, fill="#FFFFFF")

    # Bottom-right: italic tagline
    f_tag = _load_font(36, italic=True)
    tag_b = draw.textbbox((0, 0), theme["footer_right"], font=f_tag)
    draw.text(
        (W - 44 - (tag_b[2] - tag_b[0]), 986),
        theme["footer_right"],
        font=f_tag,
        fill=theme["accent_hex"],
    )

    # Bottom-center signature: 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪
    sig_cy = 1084
    f_sig = _load_font(54, script=True)
    sig_name = "Musaddik"
    sb = draw.textbbox((0, 0), sig_name, font=f_sig)
    sw = sb[2] - sb[0]
    sh = sb[3] - sb[1]
    sig_x = (W - sw) // 2
    draw.text((sig_x, sig_cy - sh // 2 - sb[1]), sig_name, font=f_sig, fill="#FFFFFF")

    _draw_wing_bracket(draw, sig_x - 30, sig_cy, False, theme["accent_hex"])
    _draw_wing_bracket(draw, sig_x + sw + 30, sig_cy, True, theme["accent_hex"])
    for dx in (62, 84, 104):
        r = 5 if dx == 62 else (4 if dx == 84 else 3)
        draw.ellipse((sig_x - dx - r, sig_cy - r, sig_x - dx + r, sig_cy + r), fill=theme["accent2_hex"])
        draw.ellipse((sig_x + sw + dx - r, sig_cy - r, sig_x + sw + dx + r, sig_cy + r), fill=theme["accent2_hex"])

    buf = io.BytesIO()
    buf.name = f"elisha_{mode}_{'on' if is_on else 'off'}.png"
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    return buf


async def build_mode_banner_async(
    bot,
    *,
    mode: str,
    is_on: bool,
    start_text: str,
    end_text: str,
    admins_exempt: bool = True,
) -> io.BytesIO:
    avatar_bytes = await get_elisha_avatar_bytes(bot)
    return await asyncio.to_thread(
        render_mode_banner_png,
        mode=mode,
        is_on=is_on,
        start_text=start_text,
        end_text=end_text,
        admins_exempt=admins_exempt,
        avatar_bytes=avatar_bytes,
    )

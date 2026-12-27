"""app/services/neet_question_card.py — Ultra-HD Portrait NEET Question Card Engine v3 (ELISHA BOT).

Built to match reference portrait layout (1080px wide, 2x supersampled 2160px -> 1080px LANCZOS):
- Crisp, large, mobile-first typography (~46-50 chars/line) so cards look BIG and razor-sharp in Telegram!
- Tall portrait proportions (never tiny or wide-squished on mobile)
- Deep royal indigo header (ADVANCED + NEET white pill + Q# | Subject · Chapter) + gold/indigo progress stripe
- Soft lavender elevated Statement / Assertion-Reason cards with gold-to-indigo left accent bar
- Side-by-side 2-column Match-the-Column / List-I vs List-II table cards
- Pure white elevated A / B / C / D option cards with vibrant indigo circular badges
- Clean, bold, legible `Musaddik` branding (ultra-soft background watermark + crisp `< • • •  Musaddik  • • • >` footer)
- Smart Auto-Card trigger: ALWAYS card for Assertion-Reason, Statement, Match-the-Column, >300 chars, or >100-char options;
  short regular MCQs go directly as native Telegram Quiz Polls.
"""
from __future__ import annotations

import io
import os
import re
import struct
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
T = "/data/data/com.termux/files/usr/share/fonts/TTF"

S = 2           # 2x supersampling -> renders at 2160px wide, downsamples to 1080px HD LANCZOS
CARD_W = 1080   # Maximum Telegram mobile portrait clarity

FONT_MAP = {
    "xbold": [
        "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        ROOT / "profile_fonts/Roboto-Black.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "bold": [
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/system/fonts/DroidSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "semibold": [
        "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf",
        f"{T}/DejaVuSans.ttf",
        ROOT / "profile_fonts/Roboto-Medium.ttf",
        "/system/fonts/DroidSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "reg": [
        "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        f"{T}/DejaVuSans.ttf",
        ROOT / "profile_fonts/Roboto-Regular.ttf",
        "/system/fonts/DroidSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "math_bold": [
        f"{T}/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ],
    "math_reg": [
        f"{T}/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ],
    # Clean, bold, crystal-clear luxury serif for "Musaddik" brand signature (NEVER thin/illegible cursive!)
    "brand": [
        "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
        f"{T}/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
    ],
    "brand_wm": [
        "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
        f"{T}/DejaVuSans-Bold.ttf",
        ROOT / "profile_fonts/Roboto-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
}

_FONT_CACHE: dict[tuple[str, int], tuple[ImageFont.FreeTypeFont, str | None]] = {}
_CMAP_CACHE: dict[str, set[int]] = {}
_DM = ImageDraw.Draw(Image.new("L", (1, 1)))


def _read_cmap(path: str | None) -> set[int] | None:
    if not path or not os.path.isfile(path):
        return None
    if path in _CMAP_CACHE:
        return _CMAP_CACHE[path]
    cps: set[int] = set()
    try:
        data = Path(path).read_bytes()
        nt = struct.unpack_from(">H", data, 4)[0]
        co = None
        for i in range(nt):
            o = 12 + i * 16
            if data[o : o + 4] == b"cmap":
                co = struct.unpack_from(">I", data, o + 8)[0]
                break
        if co is None:
            return None
        nsub = struct.unpack_from(">H", data, co + 2)[0]
        for i in range(nsub):
            pid, eid, ro = struct.unpack_from(">HHI", data, co + 4 + i * 8)
            if pid not in (0, 3):
                continue
            so = co + ro
            fmt = struct.unpack_from(">H", data, so)[0]
            if fmt == 4:
                sx2 = struct.unpack_from(">H", data, so + 6)[0]
                eo = so + 14
                sto = eo + sx2 + 2
                for si in range(sx2 // 2):
                    ec = struct.unpack_from(">H", data, eo + si * 2)[0]
                    sc = struct.unpack_from(">H", data, sto + si * 2)[0]
                    if sc == 0xFFFF and ec == 0xFFFF:
                        break
                    if ec - sc <= 4096:
                        cps.update(range(sc, ec + 1))
    except Exception:
        return None
    if cps:
        _CMAP_CACHE[path] = cps
        return cps
    return None


def _F_pair(kind: str, sz: int) -> tuple[ImageFont.FreeTypeFont, str | None]:
    k = (kind, int(sz))
    if k not in _FONT_CACHE:
        for p in list(FONT_MAP.get(kind, [])) + list(FONT_MAP["reg"]):
            ps = str(p)
            if os.path.isfile(ps):
                try:
                    _FONT_CACHE[k] = (ImageFont.truetype(ps, int(sz)), ps)
                    break
                except Exception:
                    continue
        else:
            _FONT_CACHE[k] = (ImageFont.load_default(), None)
    return _FONT_CACHE[k]


def _F(kind: str, sz: int, text_sample: str = ""):
    ft, fp = _F_pair(kind, sz)
    if text_sample and fp:
        cm = _read_cmap(fp)
        if cm and any(ord(c) > 127 and ord(c) not in cm for c in text_sample if not c.isspace()):
            fb_kind = "math_bold" if "bold" in kind else "math_reg"
            ft2, _ = _F_pair(fb_kind, sz)
            return ft2
    return ft


def _tw(txt: str, font) -> int:
    if not txt:
        return 0
    bb = _DM.textbbox((0, 0), txt, font=font)
    return bb[2] - bb[0]


def _th(txt: str, font) -> int:
    bb = _DM.textbbox((0, 0), txt or "Ag", font=font)
    return bb[3] - bb[1]


def _clean_text(s: str) -> str:
    txt = str(s or "")
    txt = re.sub(r"<br\s*/?>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    txt = (
        txt.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    txt = re.sub(r"^(?:Q\s*\d+\s*/\s*\d+\s*[•·:\-]?|Q\s*[•·])\s*", "", txt, flags=re.I).strip()
    txt = unicodedata.normalize("NFC", txt)
    out = []
    for ch in txt:
        cp = ord(ch)
        if ch in ("\n", "\t"):
            out.append(ch)
            continue
        if cp > 0xFFFF:
            continue
        if unicodedata.category(ch).startswith("C"):
            continue
        out.append(ch)
    return "".join(out).strip()


# ==============================================================================
# SMART AUTO-CARD TRIGGER (ASSERTION-REASON / STATEMENT / MATCH COLUMN / >300)
# ==============================================================================
_AR_PATTERN = re.compile(
    r"(?:\bAssertion\s*(?:\([A-Z]\))?\s*[:\-]|\bReason\s*(?:\([A-Z]\))?\s*[:\-]|"
    r"\bAssertion\b.*\bReason\b)",
    re.I | re.S,
)
_AR_OPT_PATTERN = re.compile(
    r"(?:both\s*\(?A\)?\s*and\s*\(?R\)?|correct\s+explanation\s+of\s*\(?A\)?)",
    re.I,
)
_STMT_TRIGGER_PATTERN = re.compile(
    r"(?:\bStatement\s*[-–]?\s*(?:[IVX]+|\d+|[AB])\s*[:.\-]|"
    r"\bStatement\s*:\s*|"
    r"\bConsider\s+the\s+following\s+statements?\b|"
    r"\bRead\s+the\s+following\s+statements?\b|"
    r"\bGiven\s+below\s+are\s+(?:two|three|four|\d+)\s+statements?\b|"
    r"\bHow\s+many\s+of\s+the\s+above\s+statements?\b|"
    r"\bwhich\s+of\s+the\s+above\s+statements?\b)",
    re.I,
)
_STMT_OPT_PATTERN = re.compile(
    r"(?:both\s+statement\s*(?:I|1)\s*and\s*statement\s*(?:II|2)|"
    r"statement\s*(?:I|1)\s+is\s+(?:true|false|correct|incorrect))",
    re.I,
)
_MATCH_TRIGGER_PATTERN = re.compile(
    r"(?:\bMatch\s+(?:the\s+)?(?:Column|List|following|items|pairs)\b|"
    r"\bColumn\s*[-–]?\s*(?:I|1|A)\b.*\bColumn\s*[-–]?\s*(?:II|2|B)\b|"
    r"\bList\s*[-–]?\s*(?:I|1)\b.*\bList\s*[-–]?\s*(?:II|2)\b)",
    re.I | re.S,
)


def is_structured_card_question(question_text: str, options: list[str] | tuple[str, ...] = ()) -> bool:
    q = (question_text or "").strip()
    opts_joined = " | ".join(str(o or "") for o in (options or []))
    if _AR_PATTERN.search(q) or _AR_OPT_PATTERN.search(opts_joined):
        return True
    if _MATCH_TRIGGER_PATTERN.search(q):
        return True
    if _STMT_TRIGGER_PATTERN.search(q) or _STMT_OPT_PATTERN.search(opts_joined):
        return True
    return False


def should_use_question_card(poll_question_text: str, options: list[str] | tuple[str, ...]) -> bool:
    q = (poll_question_text or "").strip()
    if len(q) > 300:
        return True
    for opt in options or []:
        if len(str(opt or "").strip()) > 100:
            return True
    if is_structured_card_question(q, options):
        return True
    return False


# ==============================================================================
# INTELLIGENT QUESTION PARSER
# ==============================================================================
_STMT_SPLIT_RE = re.compile(
    r"(?:^|\n|\s+)(?=(?:Statement\s*[-–]?\s*(?:[IVX]+|\d+|[AB])\s*:|"
    r"Assertion\s*(?:\([A-Z]\))?\s*:|"
    r"Reason\s*(?:\([A-Z]\))?\s*:|"
    r"(?<!with\s)(?<!and\s)(?:List|Column)\s*[-–]?\s*(?:I{1,2}|[12AB])\s*:\s*\S))",
    re.I,
)
_STMT_HEAD_RE = re.compile(
    r"^((?:Statement\s*[-–]?\s*(?:[IVX]+|\d+|[AB])|"
    r"Assertion\s*(?:\([A-Z]\))?|"
    r"Reason\s*(?:\([A-Z]\))?|"
    r"List\s*[-–]?\s*(?:I{1,2}|[12])|"
    r"Column\s*[-–]?\s*(?:I{1,2}|[12AB]))\s*:)\s*(.*)$",
    re.I | re.S,
)


def _split_match_items(raw_col: str) -> list[str]:
    txt = (raw_col or "").strip()
    if not txt:
        return []
    parts = re.split(
        r"(?:\n+|(?<=\S)\s+(?=(?:\([A-Da-d]\)|\([ivxIVX]{1,4}\)|\([1-4]\)|[A-D]\.|[1-4]\.|[ivxIVX]{1,4}\.))|\s*;\s*)",
        txt,
    )
    return [" ".join(p.split()).strip(" ,;") for p in parts if p and p.strip(" ,;")]


def _parse_question_structure(q_text: str) -> dict:
    clean = re.sub(r"\r\n?", "\n", _clean_text(q_text))
    parts = [p.strip() for p in _STMT_SPLIT_RE.split(clean) if p.strip()]

    intro = ""
    stmts: list[tuple[str, str]] = []
    closing = ""

    for p in parts:
        m = _STMT_HEAD_RE.match(p)
        if m:
            lbl = re.sub(r"\s+", " ", m.group(1).strip()) + " "
            body = m.group(2).strip()
            if body:
                stmts.append((lbl, body))
            elif not stmts:
                intro = (intro + " " + lbl.strip()).strip()
        else:
            if not stmts:
                intro = (intro + ("\n" if intro else "") + p).strip()
            else:
                closing = (closing + " " + " ".join(p.split())).strip()

    if stmts and not closing:
        last_lbl, last_body = stmts[-1]
        m_cl = re.search(
            r"(?:(?<=[.?])\s+|\n+)((?:Choose|Select|Identify|Which|How many|In the light of|Given above|From the above)\b.+)$",
            last_body,
            re.I | re.S,
        )
        if m_cl:
            closing = " ".join(m_cl.group(1).split()).strip()
            stmts[-1] = (last_lbl, last_body[: m_cl.start()].strip())

    columns = None
    if len(stmts) == 2:
        l0, l1 = stmts[0][0].lower(), stmts[1][0].lower()
        if (l0.startswith("column") and l1.startswith("column")) or (l0.startswith("list") and l1.startswith("list")):
            left_items = _split_match_items(stmts[0][1])
            right_items = _split_match_items(stmts[1][1])
            if len(left_items) >= 2 and len(right_items) >= 2:
                columns = (
                    stmts[0][0].rstrip(": ").strip(),
                    left_items,
                    stmts[1][0].rstrip(": ").strip(),
                    right_items,
                )
                stmts = []

    stmts = [(lbl, " ".join(body.split())) for lbl, body in stmts]
    if len(stmts) == 1 and not intro and stmts[0][0].lower().startswith("statement:"):
        intro = ""

    return {
        "intro": " ".join(intro.split()) if "\n" not in intro else intro,
        "stmts": stmts,
        "columns": columns,
        "closing": closing,
    }


def _wrap_lines(text: str, font, max_w: int) -> list[str]:
    result: list[str] = []
    for para in (text or "").splitlines():
        words = para.split()
        if not words:
            continue
        cur = words[0]
        for w in words[1:]:
            cand = cur + " " + w
            if _tw(cand, font) <= max_w:
                cur = cand
            else:
                result.append(cur)
                cur = w
        result.append(cur)
    return result


def _wrap_bold_prefix(prefix: str, body: str, f_bold, f_reg, max_w: int) -> list[tuple[str, str]]:
    pw = _tw(prefix, f_bold)
    words = (body or "").split()
    if not words:
        return [(prefix.strip(), "")]
    first_words: list[str] = []
    idx = 0
    while idx < len(words):
        cand = " ".join(first_words + [words[idx]])
        if pw + _tw(cand, f_reg) <= max_w:
            first_words.append(words[idx])
            idx += 1
        else:
            break
    out: list[tuple[str, str]] = [(prefix, " ".join(first_words))]
    if idx < len(words):
        for ln in _wrap_lines(" ".join(words[idx:]), f_reg, max_w):
            out.append(("", ln))
    return out


def _make_h_grad(w: int, h: int, c1, c2) -> Image.Image:
    sw = min(max(2, w), 128)
    strip = Image.new("RGBA", (sw, 1))
    px = strip.load()
    for x in range(sw):
        t = x / max(1, sw - 1)
        px[x, 0] = (
            int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t),
            255,
        )
    return strip.resize((w, h), Image.Resampling.BILINEAR)


def _draw_soft_card(base: Image.Image, box, rad: int, fill_rgba, border_rgba, shadow_alpha: int = 26, blur: int = 18):
    x1, y1, x2, y2 = [int(v) for v in box]
    pad = blur * 2 + 16
    sx0, sy0 = max(0, x1 - pad), max(0, y1 - pad)
    sx1, sy1 = min(base.width, x2 + pad), min(base.height, y2 + pad)
    sw_p, sh_p = max(1, (sx1 - sx0) // 2), max(1, (sy1 - sy0) // 2)
    sh = Image.new("RGBA", (sw_p, sh_p), (0, 0, 0, 0))
    ImageDraw.Draw(sh, "RGBA").rounded_rectangle(
        [(x1 - sx0) // 2, (y1 - sy0 + 8) // 2, (x2 - sx0) // 2, (y2 - sy0 + 14) // 2],
        radius=max(2, rad // 2),
        fill=(34, 28, 82, shadow_alpha),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(2, blur // 2)))
    base.alpha_composite(sh.resize((sx1 - sx0, sy1 - sy0), Image.Resampling.BILINEAR), (sx0, sy0))

    ov = Image.new("RGBA", (x2 - x1 + 8, y2 - y1 + 8), (0, 0, 0, 0))
    ImageDraw.Draw(ov, "RGBA").rounded_rectangle(
        [4, 4, x2 - x1 + 4, y2 - y1 + 4],
        radius=rad,
        fill=fill_rgba,
        outline=border_rgba,
        width=3,
    )
    base.alpha_composite(ov, (x1 - 4, y1 - 4))


def _draw_tracked_center(d, cx: int, cy: int, text: str, font, fill_rgba, tracking: int = 2):
    """Draw cleanly tracked bold text centered at (cx, cy)."""
    widths = [_tw(ch, font) for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    bb = _DM.textbbox((0, 0), text, font=font)
    h = bb[3] - bb[1]
    cur_x = cx - total_w // 2
    ty = cy - h // 2 - bb[1]
    for ch, cw in zip(text, widths):
        cbb = _DM.textbbox((0, 0), ch, font=font)
        d.text((cur_x - cbb[0], ty), ch, font=font, fill=fill_rgba)
        cur_x += cw + tracking
    return total_w


def render_neet_question_card_bytes(
    question: str,
    options: list[str] | tuple[str, ...],
    *,
    q_num: int = 0,
    total_q: int = 0,
    subject: str = "",
    chapter: str = "",
    level: str = "ADVANCED",
    exam: str = "NEET",
) -> io.BytesIO:
    """Render Ultra-HD Portrait NEET Question Card PNG (1080px wide, big crisp mobile-ready typography)."""
    w = CARD_W * S  # 2160px at 2x
    pad_x = 104     # 52px at 1x -> sleek generous margins matching 53157.png
    content_w = w - 2 * pad_x

    all_text = str(question or "") + " " + " ".join(str(o or "") for o in (options or []))

    # BIG, crisp mobile-first typography (~44-50 chars/line, matching 53157.png portrait scale!)
    f_hdr_l = _F("xbold", 44)
    f_pill = _F("xbold", 34)
    f_hdr_r = _F("semibold", 36)
    f_stem = _F("semibold", 58, all_text)
    f_stmt_b = _F("bold", 56, all_text)
    f_stmt_r = _F("reg", 56, all_text)
    f_col_h = _F("xbold", 42)
    f_col_r = _F("semibold", 48, all_text)
    f_opt = _F("semibold", 52, all_text)
    f_badge = _F("xbold", 44)
    f_foot = _F("semibold", 38)
    f_wm = _F("brand_wm", 46)
    f_sig = _F("brand", 52)

    stem_lh = 78
    stmt_lh = 76
    col_lh = 66
    opt_lh = 68

    parsed = _parse_question_structure(question)
    intro = parsed["intro"]
    stmts = parsed["stmts"]
    columns = parsed["columns"]
    closing = parsed["closing"]

    clean_opts = [_clean_text(o) or "—" for o in (options or [])[:4]]
    while len(clean_opts) < 4:
        clean_opts.append("—")

    # ── STEP 1: DYNAMIC PORTRAIT HEIGHT MEASUREMENT ───────────────────────────
    hdr_h = 148
    stripe_h = 14
    y = hdr_h + stripe_h + 72

    intro_lines = _wrap_lines(intro, f_stem, content_w) if intro else []
    if intro_lines:
        y += len(intro_lines) * stem_lh + 42

    stmt_layouts = []
    stmt_pad_x_l = 64
    stmt_pad_x_r = 48
    stmt_pad_y = 40
    stmt_text_w = content_w - stmt_pad_x_l - stmt_pad_x_r
    for lbl, body in stmts:
        lines = _wrap_bold_prefix(lbl, body, f_stmt_b, f_stmt_r, stmt_text_w)
        box_h = stmt_pad_y * 2 + len(lines) * stmt_lh - 14
        stmt_layouts.append((lines, box_h))
        y += box_h + 36

    col_layout = None
    if columns:
        lt, l_items, rt, r_items = columns
        col_gap = 36
        col_w = (content_w - col_gap) // 2
        col_inner_w = col_w - 72
        n_rows = max(len(l_items), len(r_items))
        row_layouts = []
        table_body_h = 0
        for ri in range(n_rows):
            ll = _wrap_lines(l_items[ri] if ri < len(l_items) else "", f_col_r, col_inner_w) or [""]
            rl = _wrap_lines(r_items[ri] if ri < len(r_items) else "", f_col_r, col_inner_w) or [""]
            rh = max(len(ll), len(rl)) * col_lh + 34
            row_layouts.append((ll, rl, rh))
            table_body_h += rh
        col_hdr_h = 94
        col_total_h = col_hdr_h + table_body_h + 24
        col_layout = (lt, rt, col_w, col_gap, col_hdr_h, row_layouts, col_total_h)
        y += col_total_h + 40

    closing_lines = _wrap_lines(closing, f_stem, content_w) if closing else []
    if closing_lines:
        y += 10 + len(closing_lines) * stem_lh + 44
    else:
        y += 22

    opt_layouts = []
    opt_pad_y = 38
    opt_text_x_off = 172
    opt_text_w = content_w - opt_text_x_off - 48
    for idx, opt_txt in enumerate(clean_opts):
        olns = _wrap_lines(opt_txt, f_opt, opt_text_w) or ["—"]
        oh = max(152, opt_pad_y * 2 + len(olns) * opt_lh - 14)
        opt_layouts.append((chr(65 + idx), olns, oh))
        y += oh + 34

    footer_h = 216
    total_h = y + footer_h
    footer_start_y = y

    # Keep natural tight vertical rhythm (zero awkward blank gaps), with a subtle minimum height floor
    min_portrait_h = 1860  # 930px min height at 1080px wide -> big, sharp, balanced card with zero empty gaps
    extra_space = max(0, min_portrait_h - total_h)
    if extra_space > 0:
        pad_top_extra = int(extra_space * 0.28)
        pad_mid_extra = int(extra_space * 0.36)
        pad_bot_extra = extra_space - pad_top_extra - pad_mid_extra
        total_h = min_portrait_h
        footer_start_y += pad_top_extra + pad_mid_extra + pad_bot_extra
    else:
        pad_top_extra = pad_mid_extra = pad_bot_extra = 0

    # ── STEP 2: CLEAN CANVAS + ULTRA-SUBTLE MUSADDIK WATERMARK ────────────────
    img = Image.new("RGBA", (w, total_h), (247, 248, 253, 255))
    bg_strip = Image.new("RGBA", (1, 64))
    bpx = bg_strip.load()
    for yy in range(64):
        t = yy / 63.0
        bpx[0, yy] = (int(249 - 3 * t), int(250 - 3 * t), int(255 - 2 * t), 255)
    img.paste(bg_strip.resize((w, total_h), Image.Resampling.BILINEAR), (0, 0))

    # Ultra-soft background watermark (~5% opacity, clean bold Musaddik, strictly above footer)
    wm_layer = Image.new("RGBA", (w, total_h), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm_layer, "RGBA")
    wm_col = (68, 56, 138, 13)
    row_step = 440
    col_step = 760
    wm_max_y = max(hdr_h + 220, footer_start_y - 120)
    for r_i, wy in enumerate(range(hdr_h + 230, wm_max_y, row_step)):
        x_shift = (col_step // 2) if (r_i % 2 == 1) else 220
        for wx in range(x_shift, w - 80, col_step):
            _draw_tracked_center(wd, wx, wy, "MUSADDIK", f_wm, wm_col, tracking=8)
    img.alpha_composite(wm_layer)

    # ── STEP 3: ROYAL INDIGO HEADER BAR + GOLD-INDIGO PROGRESS STRIPE ─────────
    img.paste(_make_h_grad(w, hdr_h, (46, 35, 118), (82, 66, 170)), (0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    adv_y = (hdr_h - _th(level.upper(), f_hdr_l)) // 2 - 4
    d.text((pad_x, adv_y), level.upper(), font=f_hdr_l, fill=(255, 255, 255, 255))

    pill_x = pad_x + _tw(level.upper(), f_hdr_l) + 42
    pill_w = _tw(exam.upper(), f_pill) + 84
    pill_h = 68
    pill_y = (hdr_h - pill_h) // 2
    d.rounded_rectangle([pill_x, pill_y, pill_x + pill_w, pill_y + pill_h], radius=34, fill=(255, 255, 255, 255))
    eb = _DM.textbbox((0, 0), exam.upper(), font=f_pill)
    d.text(
        (pill_x + (pill_w - (eb[2] - eb[0])) // 2 - eb[0], pill_y + (pill_h - (eb[3] - eb[1])) // 2 - eb[1]),
        exam.upper(), font=f_pill, fill=(52, 40, 130, 255),
    )

    meta_parts = [_clean_text(p) for p in (subject, chapter) if _clean_text(p)]
    meta_str = " · ".join(meta_parts)
    if q_num and total_q:
        q_tag = f"Q{q_num}/{total_q}"
    elif q_num:
        q_tag = f"Q{q_num}"
    else:
        q_tag = "PRACTICE"
    right_txt = f"{q_tag}  |  {meta_str}" if meta_str else q_tag
    max_rw = w - pad_x - (pill_x + pill_w + 48)
    while _tw(right_txt, f_hdr_r) > max_rw and len(right_txt) > 12:
        right_txt = right_txt[:-2].rstrip() + "…"
    rb = _DM.textbbox((0, 0), right_txt, font=f_hdr_r)
    d.text(
        (w - pad_x - (rb[2] - rb[0]), (hdr_h - (rb[3] - rb[1])) // 2 - rb[1]),
        right_txt, font=f_hdr_r, fill=(236, 232, 255, 248),
    )

    d.rectangle([0, hdr_h, w, hdr_h + stripe_h], fill=(32, 22, 82, 255))
    prog_frac = max(0.18, min(1.0, (q_num / total_q) if (q_num and total_q) else 0.24))
    d.rectangle([0, hdr_h, int(w * prog_frac), hdr_h + stripe_h], fill=(224, 172, 48, 255))

    # ── STEP 4: QUESTION INTRO + LAVENDER STATEMENT / A-R / MATCH CARDS ───────
    cy = hdr_h + stripe_h + 72 + pad_top_extra
    for ln in intro_lines:
        d.text((pad_x, cy), ln, font=f_stem, fill=(24, 28, 46, 255))
        cy += stem_lh
    if intro_lines:
        cy += 42

    for lines, box_h in stmt_layouts:
        _draw_soft_card(
            img, (pad_x, cy, w - pad_x, cy + box_h),
            rad=34, fill_rgba=(245, 244, 252, 250), border_rgba=(216, 218, 242, 255),
            shadow_alpha=26, blur=18,
        )
        d = ImageDraw.Draw(img, "RGBA")
        bar_x1, bar_x2 = pad_x + 28, pad_x + 38
        bar_y1, bar_y2 = cy + 28, cy + box_h - 28
        split_y = bar_y1 + min(48, (bar_y2 - bar_y1) // 4)
        d.rounded_rectangle([bar_x1, bar_y1, bar_x2, bar_y2], radius=5, fill=(64, 52, 146, 255))
        d.rounded_rectangle([bar_x1, bar_y1, bar_x2, split_y], radius=5, fill=(224, 172, 48, 255))

        ty = cy + stmt_pad_y - 6
        for pref, rest in lines:
            lx = pad_x + stmt_pad_x_l
            if pref:
                d.text((lx, ty), pref, font=f_stmt_b, fill=(28, 24, 76, 255))
                lx += _tw(pref, f_stmt_b)
            if rest:
                d.text((lx, ty), rest, font=f_stmt_r, fill=(32, 36, 54, 255))
            ty += stmt_lh
        cy += box_h + 36

    if col_layout:
        lt, rt, col_w, col_gap, col_hdr_h, row_layouts, col_total_h = col_layout
        lx1, lx2 = pad_x, pad_x + col_w
        rx1, rx2 = lx2 + col_gap, w - pad_x
        for cx1, cx2, ctitle in ((lx1, lx2, lt), (rx1, rx2, rt)):
            _draw_soft_card(
                img, (cx1, cy, cx2, cy + col_total_h),
                rad=34, fill_rgba=(246, 245, 253, 250), border_rgba=(214, 218, 242, 255),
                shadow_alpha=24, blur=16,
            )
            d = ImageDraw.Draw(img, "RGBA")
            d.rounded_rectangle([cx1 + 5, cy + 5, cx2 - 5, cy + col_hdr_h], radius=29, fill=(232, 234, 250, 255))
            d.rectangle([cx1 + 5, cy + col_hdr_h - 20, cx2 - 5, cy + col_hdr_h], fill=(232, 234, 250, 255))
            d.line([(cx1 + 5, cy + col_hdr_h), (cx2 - 5, cy + col_hdr_h)], fill=(208, 212, 238, 255), width=3)
            d.rounded_rectangle([cx1 + 30, cy + 24, cx1 + 40, cy + col_hdr_h - 22], radius=5, fill=(224, 172, 48, 255))
            d.text((cx1 + 60, cy + 24), ctitle.upper(), font=f_col_h, fill=(46, 36, 118, 255))

        ry = cy + col_hdr_h + 18
        for r_idx, (ll, rl, rh) in enumerate(row_layouts):
            if r_idx > 0:
                d.line([(lx1 + 30, ry - 10), (lx2 - 30, ry - 10)], fill=(226, 229, 244, 255), width=2)
                d.line([(rx1 + 30, ry - 10), (rx2 - 30, ry - 10)], fill=(226, 229, 244, 255), width=2)
            lty = ry + 6
            for ln in ll:
                d.text((lx1 + 36, lty), ln, font=f_col_r, fill=(28, 32, 52, 255))
                lty += col_lh
            rty = ry + 6
            for ln in rl:
                d.text((rx1 + 36, rty), ln, font=f_col_r, fill=(28, 32, 52, 255))
                rty += col_lh
            ry += rh
        cy += col_total_h + 40

    if closing_lines:
        cy += 10
        for ln in closing_lines:
            d.text((pad_x, cy), ln, font=f_stem, fill=(24, 28, 46, 255))
            cy += stem_lh
        cy += 44 + pad_mid_extra
    else:
        cy += 22 + pad_mid_extra

    # ── STEP 5: PURE WHITE ELEVATED A / B / C / D OPTION CARDS ────────────────
    for letter, olns, oh in opt_layouts:
        _draw_soft_card(
            img, (pad_x, cy, w - pad_x, cy + oh),
            rad=34, fill_rgba=(255, 255, 255, 255), border_rgba=(214, 220, 238, 255),
            shadow_alpha=24, blur=16,
        )
        d = ImageDraw.Draw(img, "RGBA")
        br = 46
        bcx, bcy = pad_x + 84, cy + oh // 2
        d.ellipse([bcx - br, bcy - br, bcx + br, bcy + br], fill=(60, 48, 138, 255))
        lb = _DM.textbbox((0, 0), letter, font=f_badge)
        d.text(
            (bcx - (lb[2] - lb[0]) // 2 - lb[0], bcy - (lb[3] - lb[1]) // 2 - lb[1]),
            letter, font=f_badge, fill=(255, 255, 255, 255),
        )
        block_h = len(olns) * opt_lh - 16
        ty = cy + (oh - block_h) // 2 - 4
        for oln in olns:
            d.text((pad_x + opt_text_x_off, ty), oln, font=f_opt, fill=(26, 32, 50, 255))
            ty += opt_lh
        cy += oh + 34

    # ── STEP 6: CRISP FOOTER + CLEAN BOLD `Musaddik` BRAND SIGNATURE ──────────
    d = ImageDraw.Draw(img, "RGBA")
    foot_y = cy + 28 + pad_bot_extra
    ft_txt = "Pick your answer in the poll below"
    ft_w = _tw(ft_txt, f_foot)
    ft_x = (w - ft_w - 38) // 2
    d.text((ft_x, foot_y), ft_txt, font=f_foot, fill=(108, 114, 138, 255))

    # Crisp drawn vector down arrow ↓
    ax = ft_x + ft_w + 26
    d.line([(ax, foot_y + 9), (ax, foot_y + 39)], fill=(108, 114, 138, 255), width=4)
    d.line([(ax - 9, foot_y + 29), (ax, foot_y + 39), (ax + 9, foot_y + 29)], fill=(108, 114, 138, 255), width=4)

    # Clean, bold, crystal-clear signature matching 53157.png:  <  • • •   Musaddik   • • •  >
    sig_y = foot_y + 96
    sig_col = (56, 44, 132, 245)
    dot_col = (146, 140, 194, 210)
    sig_w = _draw_tracked_center(d, w // 2, sig_y, "Musaddik", f_sig, sig_col, tracking=4)

    half_sig = sig_w // 2 + 34
    for i, r_dot in enumerate((8, 7, 5)):
        off = half_sig + 22 + i * 36
        d.ellipse([w // 2 - off - r_dot, sig_y - r_dot, w // 2 - off + r_dot, sig_y + r_dot], fill=dot_col)
        d.ellipse([w // 2 + off - r_dot, sig_y - r_dot, w // 2 + off + r_dot, sig_y + r_dot], fill=dot_col)
    ch_off = half_sig + 136
    d.line([(w // 2 - ch_off + 14, sig_y - 16), (w // 2 - ch_off, sig_y), (w // 2 - ch_off + 14, sig_y + 16)], fill=sig_col, width=4)
    d.line([(w // 2 + ch_off - 14, sig_y - 16), (w // 2 + ch_off, sig_y), (w // 2 + ch_off - 14, sig_y + 16)], fill=sig_col, width=4)

    out_h = int(round(total_h / S))
    final_im = img.convert("RGB").resize((CARD_W, out_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    buf.name = f"elisha_neet_q{q_num or 1}.png"
    final_im.save(buf, format="PNG", compress_level=3)
    buf.seek(0)
    return buf

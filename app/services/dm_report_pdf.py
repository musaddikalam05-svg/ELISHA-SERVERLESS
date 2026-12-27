"""app/services/dm_report_pdf.py — Authentic Telegram Left/Right Chat Forensic PDF Generator (v114.1).

Visual Design (v114.1 — Telegram Chat Canvas):
  - Soft Telegram-style chat canvas background (`#EBF1F6`) behind messages so bubbles pop unmistakably!
  - TRUE LEFT / RIGHT DYNAMIC BUBBLES:
    * USER (Incoming) -> LEFT-aligned pure crisp white bubble (`#FFFFFF`) with emerald accent (`#10B981`),
      dynamic width (`40%–72%` based on text length) leaving a clean open gap on the RIGHT!
    * ELISHA AI (Outgoing) -> RIGHT-aligned Telegram mint-green bubble (`#E3F7DF`) with indigo/teal accent
      and double-tick read receipt (`✓✓`), dynamic width (`40%–72%`) leaving a clean open gap on the LEFT!
  - Full-color Twemoji PNGs inline (zero `☐` boxes, zero `[empty message]` bugs).
  - Visual Sticker & Photo previews embedded directly inside chat bubbles.
  - Exact Date + Time (`20 Dec 2026 • 08:34:17 PM IST`) on every bubble + Centered Telegram Date Pills.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gc
import io
import os
from pathlib import Path
import re
import unicodedata
import urllib.request
from typing import Any
from xml.sax.saxutils import escape as xml_escape
from zoneinfo import ZoneInfo

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

IST = ZoneInfo("Asia/Kolkata")
BASE_DIR = Path(__file__).resolve().parents[2]
EMOJI_CACHE_DIR = BASE_DIR / "data" / "dm_emoji_cache"
T_FONT_DIR = "/data/data/com.termux/files/usr/share/fonts/TTF"

_FONTS_REGISTERED = False
FONT_REG = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
FONT_ITAL = "Helvetica-Oblique"

_TWEMOJI_CDN_BASES = (
    "https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/72x72/{code}.png",
    "https://raw.githubusercontent.com/jdecked/twemoji/main/assets/72x72/{code}.png",
)
_EMOJI_MISS_MEM: set[str] = set()


def _ensure_fonts() -> None:
    global _FONTS_REGISTERED, FONT_REG, FONT_BOLD, FONT_ITAL
    if _FONTS_REGISTERED:
        return
    _FONTS_REGISTERED = True

    reg_candidates = [
        f"{T_FONT_DIR}/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/system/fonts/Roboto-Regular.ttf",
    ]
    bold_candidates = [
        f"{T_FONT_DIR}/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ]
    ital_candidates = [
        f"{T_FONT_DIR}/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Italic.ttf",
        "/system/fonts/Roboto-Italic.ttf",
    ]

    reg_p = next((p for p in reg_candidates if os.path.isfile(p)), None)
    bold_p = next((p for p in bold_candidates if os.path.isfile(p)), None)
    ital_p = next((p for p in ital_candidates if os.path.isfile(p)), None)

    try:
        if reg_p:
            pdfmetrics.registerFont(TTFont("ElishaSans", reg_p))
            FONT_REG = "ElishaSans"
        if bold_p:
            pdfmetrics.registerFont(TTFont("ElishaSans-Bold", bold_p))
            FONT_BOLD = "ElishaSans-Bold"
        if ital_p:
            pdfmetrics.registerFont(TTFont("ElishaSans-Italic", ital_p))
            FONT_ITAL = "ElishaSans-Italic"
        if reg_p and bold_p:
            pdfmetrics.registerFontFamily(
                "ElishaSans",
                normal=FONT_REG,
                bold=FONT_BOLD,
                italic=FONT_ITAL if ital_p else FONT_REG,
                boldItalic=FONT_BOLD,
            )
    except Exception:
        FONT_REG = "Helvetica"
        FONT_BOLD = "Helvetica-Bold"
        FONT_ITAL = "Helvetica-Oblique"


# ==============================================================================
# COLOR EMOJI ENGINE (TWEMOJI 72x72 LOCAL CACHE + INLINE <img/>)
# ==============================================================================
def _is_emoji_start(cp: int) -> bool:
    return (
        (0x1F000 <= cp <= 0x1FAFF)
        or (0x2600 <= cp <= 0x27BF)
        or (0x2300 <= cp <= 0x23FF)
        or (0x2B00 <= cp <= 0x2BFF)
        or cp in (0x00A9, 0x00AE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D, 0x3297, 0x3299)
    )


def _tokenize_text_and_emojis(text: str) -> list[tuple[bool, str]]:
    s = unicodedata.normalize("NFC", str(text or ""))
    tokens: list[tuple[bool, str]] = []
    text_buf: list[str] = []

    def _flush_text() -> None:
        if text_buf:
            tokens.append((False, "".join(text_buf)))
            text_buf.clear()

    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        cp = ord(ch)

        if 0x1F1E6 <= cp <= 0x1F1FF and (i + 1) < n and 0x1F1E6 <= ord(s[i + 1]) <= 0x1F1FF:
            _flush_text()
            tokens.append((True, s[i : i + 2]))
            i += 2
            continue

        if ch in "0123456789#*" and (i + 1) < n and (
            s[i + 1] == "\u20e3" or (s[i + 1] == "\ufe0f" and (i + 2) < n and s[i + 2] == "\u20e3")
        ):
            _flush_text()
            end = i + 2 if s[i + 1] == "\u20e3" else i + 3
            tokens.append((True, s[i:end]))
            i = end
            continue

        if _is_emoji_start(cp):
            if cp in (0x00A9, 0x00AE, 0x2122) and not ((i + 1) < n and s[i + 1] == "\ufe0f"):
                text_buf.append(ch)
                i += 1
                continue
            _flush_text()
            buf = [ch]
            i += 1
            while i < n:
                nxt = s[i]
                ncp = ord(nxt)
                if nxt in ("\ufe0f", "\u20e3") or (0x1F3FB <= ncp <= 0x1F3FF) or (0xE0020 <= ncp <= 0xE007F):
                    buf.append(nxt)
                    i += 1
                elif nxt == "\u200d" and (i + 1) < n:
                    buf.append(nxt)
                    buf.append(s[i + 1])
                    i += 2
                else:
                    break
            tokens.append((True, "".join(buf)))
            continue

        if cp in (0xFE0F, 0xFE0E, 0x200D):
            i += 1
            continue

        text_buf.append(ch)
        i += 1

    _flush_text()
    return tokens


def _emoji_to_twemoji_codes(cluster: str) -> list[str]:
    cps_full = [f"{ord(c):x}" for c in cluster]
    cps_no_vs = [f"{ord(c):x}" for c in cluster if ord(c) != 0xFE0F]
    cands: list[str] = []
    if "200d" in cps_full:
        c1, c2 = "-".join(cps_full), "-".join(cps_no_vs)
    else:
        c1, c2 = "-".join(cps_no_vs), "-".join(cps_full)
    if c1:
        cands.append(c1)
    if c2 and c2 not in cands:
        cands.append(c2)
    return cands


def _fetch_single_emoji_png(cluster: str) -> str | None:
    cands = _emoji_to_twemoji_codes(cluster)
    if not cands:
        return None
    EMOJI_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for code in cands:
        p = EMOJI_CACHE_DIR / f"{code}.png"
        if p.is_file() and p.stat().st_size > 100:
            return str(p)

    primary = cands[0]
    if primary in _EMOJI_MISS_MEM:
        return None

    for code in cands:
        for tpl in _TWEMOJI_CDN_BASES:
            url = tpl.format(code=code)
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "ElishaForensicPDF/114"})
                with urllib.request.urlopen(req, timeout=2.5) as resp:
                    raw = resp.read(200_000)
                if raw and raw[:8] == b"\x89PNG\r\n\x1a\n":
                    dst = EMOJI_CACHE_DIR / f"{code}.png"
                    tmp = dst.with_suffix(".tmp")
                    tmp.write_bytes(raw)
                    os.replace(tmp, dst)
                    return str(dst)
            except Exception:
                continue

    _EMOJI_MISS_MEM.add(primary)
    return None


def _warm_emoji_cache(texts: list[str]) -> dict[str, str]:
    unique_clusters: list[str] = []
    seen: set[str] = set()
    for t in texts:
        if not t:
            continue
        for is_em, tok in _tokenize_text_and_emojis(t):
            if is_em and tok not in seen:
                seen.add(tok)
                unique_clusters.append(tok)
                if len(unique_clusters) >= 120:
                    break
        if len(unique_clusters) >= 120:
            break

    emoji_map: dict[str, str] = {}
    if not unique_clusters:
        return emoji_map

    to_fetch: list[str] = []
    for cl in unique_clusters:
        hit = None
        for code in _emoji_to_twemoji_codes(cl):
            p = EMOJI_CACHE_DIR / f"{code}.png"
            if p.is_file() and p.stat().st_size > 100:
                hit = str(p)
                break
        if hit:
            emoji_map[cl] = hit
        elif _emoji_to_twemoji_codes(cl)[0] not in _EMOJI_MISS_MEM:
            to_fetch.append(cl)

    if to_fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [(cl, pool.submit(_fetch_single_emoji_png, cl)) for cl in to_fetch[:80]]
            for cl, fut in futs:
                try:
                    p = fut.result(timeout=4.0)
                    if p:
                        emoji_map[cl] = p
                except Exception:
                    pass

    return emoji_map


def _clean_plain_ascii_label(raw: str, fallback: str = "User") -> str:
    out: list[str] = []
    has_emoji = False
    for is_em, tok in _tokenize_text_and_emojis(raw):
        if is_em:
            has_emoji = True
            continue
        for ch in tok:
            cp = ord(ch)
            if cp <= 0xFFFF and not unicodedata.category(ch).startswith("C"):
                out.append(ch)
    cleaned = " ".join("".join(out).split()).strip()
    if cleaned:
        return cleaned
    return f"{fallback} [Emoji Name]" if has_emoji else fallback


def _rich_pdf_html(
    raw: str,
    *,
    emoji_map: dict[str, str],
    emoji_pt: float = 9.5,
    max_len: int = 3200,
    empty_fallback: str = "<i>[empty]</i>",
) -> str:
    txt = unicodedata.normalize("NFC", str(raw or ""))
    if len(txt) > max_len:
        txt = txt[:max_len].rstrip() + " … [truncated]"

    tokens = _tokenize_text_and_emojis(txt)
    parts: list[str] = []
    valign = round(-emoji_pt * 0.18, 2)

    for is_em, tok in tokens:
        if is_em:
            png_path = emoji_map.get(tok)
            if png_path and os.path.isfile(png_path):
                src_esc = xml_escape(png_path, {'"': "&quot;"})
                parts.append(
                    f'<img src="{src_esc}" width="{emoji_pt:.1f}" height="{emoji_pt:.1f}" valign="{valign}"/>'
                )
            else:
                first_name = unicodedata.name(tok[0], "").lower().replace("_", " ")
                short = first_name.split()[-1] if first_name else "emoji"
                parts.append(f'<font color="#6366F1">[{xml_escape(short[:14])}]</font>')
            continue

        safe_chars: list[str] = []
        for ch in tok:
            if ch in ("\n", "\t"):
                safe_chars.append(ch)
                continue
            cp = ord(ch)
            if cp > 0xFFFF:
                norm = unicodedata.normalize("NFKC", ch)
                if norm and all(ord(c) <= 0xFFFF for c in norm):
                    safe_chars.append(norm)
                continue
            if unicodedata.category(ch).startswith("C"):
                continue
            safe_chars.append(ch)

        seg = "".join(safe_chars)
        if not seg:
            continue
        esc = xml_escape(seg)
        esc = re.sub(r"(\S{46})", r"\1 ", esc)
        esc = esc.replace("\n", "<br/>")
        parts.append(esc)

    rendered = "".join(parts).strip()
    return rendered if rendered else empty_fallback


def _fmt_ts_full(ts: float | None) -> str:
    if not ts:
        return "Unknown"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    except Exception:
        return "Unknown"


def _fmt_ts_compact(ts: float | None) -> str:
    if not ts:
        return "--:--"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%d %b • %I:%M:%S %p IST")
    except Exception:
        return "--:--"


def _fmt_ts_date_banner(ts: float | None) -> str:
    if not ts:
        return "Unknown Date"
    try:
        return datetime.fromtimestamp(float(ts), tz=IST).strftime("%A, %d %B %Y")
    except Exception:
        return "Unknown Date"


def _fmt_latency(ms: int | None) -> str:
    if ms is None:
        return ""
    if ms < 1000:
        return f" • {ms}ms"
    return f" • {ms / 1000:.1f}s"


def _make_rl_image(img_path: str, *, max_w_mm: float, max_h_mm: float) -> RLImage | None:
    try:
        if not img_path or not os.path.isfile(img_path):
            return None
        with PILImage.open(img_path) as im:
            w_px, h_px = im.size
        if w_px <= 0 or h_px <= 0:
            return None
        ratio = min((max_w_mm * mm) / float(w_px), (max_h_mm * mm) / float(h_px))
        return RLImage(img_path, width=w_px * ratio, height=h_px * ratio)
    except Exception:
        return None


def _compute_telegram_bubble_width(usable_w: float, text: str, *, has_media: bool = False, has_quote: bool = False) -> float:
    """Dynamic Telegram-style bubble width: compact for short msgs, max 72% so LEFT/RIGHT sides stay unmistakably clear!"""
    if has_media:
        return usable_w * 0.64
    lines = str(text or "").splitlines() or [""]
    longest = max(len(ln) for ln in lines)
    total_len = len(str(text or ""))
    if has_quote:
        longest = max(longest, 38)

    if longest <= 18 and total_len <= 24:
        frac = 0.44
    elif longest <= 34 and total_len <= 55:
        frac = 0.54
    elif longest <= 52 and total_len <= 110:
        frac = 0.64
    else:
        frac = 0.72
    return usable_w * frac


class _NumberedCanvas(rl_canvas.Canvas):
    """Telegram-grade page chrome + soft chat wallpaper background + Page X of Y."""

    def __init__(self, *args, subject_label: str = "", generated_str: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._subject_label = subject_label
        self._generated_str = generated_str

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(num_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_count: int) -> None:
        w, h = A4
        page_num = self._pageNumber

        banner_h = 18 * mm
        self.saveState()

        # Top Royal Indigo Banner
        self.setFillColor(colors.HexColor("#1E1B4B"))
        self.rect(0, h - banner_h, w, banner_h, stroke=0, fill=1)

        # Gold accent bar under header
        self.setFillColor(colors.HexColor("#F59E0B"))
        self.rect(0, h - banner_h - 1.4 * mm, w, 1.4 * mm, stroke=0, fill=1)

        self.setFillColor(colors.white)
        self.setFont(FONT_BOLD, 11.2)
        self.drawString(12 * mm, h - 8.2 * mm, "ELISHA AI  •  TELEGRAM DM TRANSCRIPT")

        self.setFillColor(colors.HexColor("#C7D2FE"))
        self.setFont(FONT_REG, 7.8)
        self.drawString(12 * mm, h - 13.8 * mm, f"Subject: {self._subject_label[:62]}")

        self.setFillColor(colors.HexColor("#FDE68A"))
        self.setFont(FONT_BOLD, 8.0)
        self.drawRightString(w - 12 * mm, h - 8.2 * mm, "CONFIDENTIAL OWNER DOSSIER")

        self.setFillColor(colors.HexColor("#E0E7FF"))
        self.setFont(FONT_REG, 7.4)
        self.drawRightString(w - 12 * mm, h - 13.8 * mm, self._generated_str)

        # Footer Bar
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.6)
        self.line(12 * mm, 12.5 * mm, w - 12 * mm, 12.5 * mm)

        self.setFillColor(colors.HexColor("#64748B"))
        self.setFont(FONT_REG, 7.5)
        self.drawString(12 * mm, 8.2 * mm, "Generated by ELISHA Forensic Studio v114.1  •  Owner: Musaddik")

        self.setFillColor(colors.HexColor("#312E81"))
        self.setFont(FONT_BOLD, 7.8)
        self.drawRightString(w - 12 * mm, 8.2 * mm, f"Page {page_num} of {page_count}")
        self.restoreState()


def _chunk_long_message(text: str, chunk_chars: int = 1150) -> list[str]:
    raw = str(text or "")
    if len(raw) <= chunk_chars:
        return [raw]
    chunks: list[str] = []
    while len(raw) > chunk_chars:
        cut = raw.rfind("\n", 0, chunk_chars)
        if cut < chunk_chars // 3:
            cut = raw.rfind(" ", 0, chunk_chars)
        if cut < chunk_chars // 3:
            cut = chunk_chars
        chunks.append(raw[:cut].strip())
        raw = raw[cut:].strip()
    if raw:
        chunks.append(raw)
    return chunks or [""]


def build_dm_forensic_pdf_bytes(
    dossier: dict[str, Any],
    *,
    media_paths: dict[str, str] | None = None,
) -> io.BytesIO:
    """Render authentic Telegram Left/Right forensic DM transcript PDF with color emojis & visual stickers."""
    _ensure_fonts()
    media_paths = media_paths or {}

    user = dossier.get("user") or {}
    messages = dossier.get("messages") or []
    stats = dossier.get("stats") or {}

    uid = int(user.get("user_id") or 0)
    first_name = str(user.get("first_name") or "").strip()
    last_name = str(user.get("last_name") or "").strip()
    full_name = (" ".join(p for p in (first_name, last_name) if p)).strip() or f"User {uid}"
    username = str(user.get("username") or "").strip().lstrip("@")
    uname_disp = f"@{username}" if username else "Not set"
    lang_code = str(user.get("language_code") or "").strip().upper() or "N/A"
    prem_str = "Telegram Premium" if user.get("is_premium") else "Standard Account"

    first_seen = _fmt_ts_full(user.get("first_seen_ts"))
    last_seen = _fmt_ts_full(user.get("last_seen_ts"))
    gen_str = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    all_emoji_sources: list[str] = ["👤✨📅⚡🎯📦🎙️", full_name]
    for m in messages:
        all_emoji_sources.append(str(m.get("content") or ""))
        meta = m.get("_meta") if isinstance(m.get("_meta"), dict) else {}
        if meta.get("emoji"):
            all_emoji_sources.append(str(meta["emoji"]))
        if meta.get("reply_preview"):
            all_emoji_sources.append(str(meta["reply_preview"]))
    emoji_map = _warm_emoji_cache(all_emoji_sources)

    buf = io.BytesIO()
    page_w, _ = A4
    usable_w = page_w - 24 * mm
    header_subject = f"{_clean_plain_ascii_label(full_name, fallback=f'User {uid}')} ({uname_disp} • ID: {uid})"

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=23 * mm,
        bottomMargin=16 * mm,
        title=f"ELISHA DM Forensic Report - {uid}",
        author="ELISHA AI Forensic Studio v114.1",
    )

    st_sec_hdr = ParagraphStyle(
        "SecHdr", fontName=FONT_BOLD, fontSize=9.6, leading=13,
        textColor=colors.HexColor("#1E1B4B"), spaceBefore=3, spaceAfter=3.5,
    )
    st_prof_lbl = ParagraphStyle(
        "ProfLbl", fontName=FONT_BOLD, fontSize=7.9, leading=10.8,
        textColor=colors.HexColor("#475569"),
    )
    st_prof_val = ParagraphStyle(
        "ProfVal", fontName=FONT_REG, fontSize=8.4, leading=11.6,
        textColor=colors.HexColor("#0F172A"),
    )
    st_kpi_num = ParagraphStyle("KpiNum", fontName=FONT_BOLD, fontSize=12.4, leading=14.5, alignment=TA_CENTER)
    st_kpi_lbl = ParagraphStyle(
        "KpiLbl", fontName=FONT_BOLD, fontSize=6.7, leading=8.8, alignment=TA_CENTER,
        textColor=colors.HexColor("#475569"),
    )
    st_date_pill = ParagraphStyle(
        "DatePill", fontName=FONT_BOLD, fontSize=7.8, leading=10.2, alignment=TA_CENTER,
        textColor=colors.white,
    )
    st_user_name = ParagraphStyle(
        "UserName", fontName=FONT_BOLD, fontSize=7.9, leading=10.5,
        textColor=colors.HexColor("#047857"), alignment=TA_LEFT,
    )
    st_bot_name = ParagraphStyle(
        "BotName", fontName=FONT_BOLD, fontSize=7.9, leading=10.5,
        textColor=colors.HexColor("#4338CA"), alignment=TA_LEFT,
    )
    st_msg_body = ParagraphStyle(
        "MsgBody", fontName=FONT_REG, fontSize=9.0, leading=13.0,
        textColor=colors.HexColor("#111827"), alignment=TA_LEFT,
    )
    st_quote = ParagraphStyle(
        "ReplyQuote", fontName=FONT_ITAL, fontSize=7.5, leading=10.2,
        textColor=colors.HexColor("#475569"), alignment=TA_LEFT,
    )
    st_time_in = ParagraphStyle(
        "TimeIn", fontName=FONT_REG, fontSize=6.9, leading=9.0,
        textColor=colors.HexColor("#64748B"), alignment=TA_RIGHT,
    )
    st_time_out = ParagraphStyle(
        "TimeOut", fontName=FONT_REG, fontSize=6.9, leading=9.0,
        textColor=colors.HexColor("#15803D"), alignment=TA_RIGHT,
    )
    st_legend = ParagraphStyle(
        "Legend", fontName=FONT_BOLD, fontSize=7.6, leading=10.0,
        textColor=colors.HexColor("#334155"), alignment=TA_CENTER,
    )

    story: list[Any] = []

    # ── 1. SUBJECT PROFILE DOSSIER CARD ───────────────────────────────────────
    story.append(Paragraph("1. SUBJECT IDENTITY &amp; METADATA PROFILE", st_sec_hdr))

    rich_full_name = _rich_pdf_html(full_name, emoji_map=emoji_map, emoji_pt=9.5, max_len=120, empty_fallback=f"User {uid}")
    prof_data = [
        [
            Paragraph("Full Name", st_prof_lbl),
            Paragraph(f"<b>{rich_full_name}</b>", st_prof_val),
            Paragraph("Telegram User ID", st_prof_lbl),
            Paragraph(f"<b>{uid}</b>", st_prof_val),
        ],
        [
            Paragraph("Username", st_prof_lbl),
            Paragraph(xml_escape(uname_disp), st_prof_val),
            Paragraph("Account / Language", st_prof_lbl),
            Paragraph(xml_escape(f"{prem_str}  •  Lang: {lang_code}"), st_prof_val),
        ],
        [
            Paragraph("First DM Contact", st_prof_lbl),
            Paragraph(xml_escape(first_seen), st_prof_val),
            Paragraph("Last DM Activity", st_prof_lbl),
            Paragraph(xml_escape(last_seen), st_prof_val),
        ],
    ]
    c_lbl, c_val = usable_w * 0.18, usable_w * 0.32
    prof_tbl = Table(prof_data, colWidths=[c_lbl, c_val, c_lbl, c_val])
    prof_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2FF")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2FF")),
        ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#C7D2FE")),
        ("LINEBEFORE", (0, 0), (0, -1), 3.2, colors.HexColor("#4F46E5")),
        ("INNERGRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(prof_tbl)
    story.append(Spacer(1, 3.8 * mm))

    # ── 2. 6-METRIC KPI STRIP ─────────────────────────────────────────────────
    story.append(Paragraph("2. CONVERSATION ANALYTICS OVERVIEW", st_sec_hdr))

    avg_lat = stats.get("avg_latency_ms")
    lat_str = f"{avg_lat}ms" if (avg_lat is not None and avg_lat < 1000) else (f"{avg_lat / 1000:.1f}s" if avg_lat is not None else "N/A")

    kpis = [
        (str(stats.get("total_all", len(messages))), "TOTAL MSGS", "#EEF2FF", "#3730A3", "#818CF8"),
        (str(stats.get("in_count", 0)), "USER (LEFT)", "#FFFFFF", "#047857", "#10B981"),
        (str(stats.get("out_count", 0)), "ELISHA (RIGHT)", "#E3F7DF", "#15803D", "#22C55E"),
        (str(stats.get("media_count", 0)), "STICKERS / MEDIA", "#F0F9FF", "#0369A1", "#38BDF8"),
        (str(stats.get("cmd_count", 0)), "COMMANDS", "#FFFBEB", "#B45309", "#F59E0B"),
        (lat_str, "AVG REPLY", "#FFF1F2", "#BE123C", "#FB7185"),
    ]
    kpi_cells = []
    for num_txt, lbl_txt, _, fg_hex, _ in kpis:
        st_n = ParagraphStyle("kn", parent=st_kpi_num, textColor=colors.HexColor(fg_hex))
        kpi_cells.append([Paragraph(xml_escape(num_txt), st_n), Paragraph(xml_escape(lbl_txt), st_kpi_lbl)])

    kpi_tbl = Table([kpi_cells], colWidths=[usable_w / 6.0] * 6)
    kpi_style_cmds = [
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("INNERGRID", (0, 0), (-1, -1), 1.0, colors.HexColor("#E2E8F0")),
    ]
    for idx, (_, _, bg_hex, _, bd_hex) in enumerate(kpis):
        kpi_style_cmds.append(("BACKGROUND", (idx, 0), (idx, 0), colors.HexColor(bg_hex)))
        kpi_style_cmds.append(("LINEABOVE", (idx, 0), (idx, 0), 2.6, colors.HexColor(bd_hex)))
    kpi_tbl.setStyle(TableStyle(kpi_style_cmds))
    story.append(kpi_tbl)
    story.append(Spacer(1, 2.8 * mm))

    top_cmds = stats.get("top_commands") or []
    cmd_summary = ", ".join(f"{c} ({n})" for c, n in top_cmds) if top_cmds else "None"
    peak_hr = stats.get("peak_hour_ist")
    peak_disp = f"{peak_hr % 12 or 12}:00 {'AM' if peak_hr < 12 else 'PM'} IST" if peak_hr is not None else "N/A"
    type_bd = stats.get("type_breakdown") or []
    type_disp = ", ".join(f"{t}: {c}" for t, c in type_bd[:6]) if type_bd else "text"
    days_cnt = int(stats.get("active_days") or 0)

    beh_tbl = Table([[
        Paragraph(
            f"<b>Active Days:</b> {days_cnt}   |   "
            f"<b>Peak Hour:</b> {xml_escape(peak_disp)}   |   "
            f"<b>Top Commands:</b> {xml_escape(cmd_summary[:85])}   |   "
            f"<b>Types:</b> {xml_escape(type_disp[:95])}",
            st_prof_val,
        )
    ]], colWidths=[usable_w])
    beh_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBEB")),
        ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#FCD34D")),
        ("LINEBEFORE", (0, 0), (0, -1), 3.0, colors.HexColor("#F59E0B")),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(beh_tbl)
    story.append(Spacer(1, 4.2 * mm))

    # ── 3. TELEGRAM-STYLE LEFT / RIGHT CHAT TRANSCRIPT ────────────────────────
    shown_cnt = stats.get("shown_count", len(messages))
    total_all = stats.get("total_all", len(messages))
    in_shown = sum(1 for m in messages if str(m.get("direction") or "in").lower() == "in")
    out_shown = sum(1 for m in messages if str(m.get("direction") or "in").lower() == "out")
    scope_note = (
        f"{shown_cnt} of {total_all} msgs ({in_shown} User • {out_shown} ELISHA)"
        if shown_cnt < total_all
        else f"All {total_all} msgs ({in_shown} User • {out_shown} ELISHA)"
    )
    story.append(Paragraph(f"3. TELEGRAM CHAT TRANSCRIPT  —  {xml_escape(scope_note)}", st_sec_hdr))

    usr_icon = _rich_pdf_html("👤", emoji_map=emoji_map, emoji_pt=8.2, empty_fallback="USER")
    bot_icon = _rich_pdf_html("✨", emoji_map=emoji_map, emoji_pt=8.2, empty_fallback="ELISHA")
    cal_icon = _rich_pdf_html("📅", emoji_map=emoji_map, emoji_pt=8.2, empty_fallback="")
    zap_icon = _rich_pdf_html("⚡", emoji_map=emoji_map, emoji_pt=7.2, empty_fallback="")
    rich_name_short = _rich_pdf_html(full_name, emoji_map=emoji_map, emoji_pt=8.2, max_len=34, empty_fallback=f"User {uid}")

    # Compact Left / Right Chat Legend Bar
    legend_tbl = Table([[
        Paragraph(f"⬅ {usr_icon} <b>LEFT:</b> {rich_name_short} (Incoming)", ParagraphStyle("LL", parent=st_legend, alignment=TA_LEFT, textColor=colors.HexColor("#047857"))),
        Paragraph(f"<b>RIGHT:</b> {bot_icon} ELISHA AI (Replies) ➡", ParagraphStyle("LR", parent=st_legend, alignment=TA_RIGHT, textColor=colors.HexColor("#15803D"))),
    ]], colWidths=[usable_w * 0.5, usable_w * 0.5])
    legend_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#DCE8F2")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.7, colors.HexColor("#B8CCE0")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(legend_tbl)

    chat_bg = colors.HexColor("#E8EFF5")  # Soft Telegram Desktop light-chat wallpaper tint

    if not messages:
        empty_tbl = Table(
            [[Paragraph("<i>No DM messages have been recorded for this user yet.</i>", st_msg_body)]],
            colWidths=[usable_w],
        )
        empty_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), chat_bg),
            ("TOPPADDING", (0, 0), (-1, -1), 12),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ]))
        story.append(empty_tbl)
    else:
        day_counts: dict[str, int] = {}
        for m in messages:
            d_key = _fmt_ts_date_banner(float(m.get("created_ts") or 0))
            day_counts[d_key] = day_counts.get(d_key, 0) + 1

        last_date_str = ""
        inner_chat_w = usable_w - 8 * mm  # 4mm left + 4mm right padding inside chat canvas

        for msg in messages:
            ts_val = float(msg.get("created_ts") or 0)
            date_banner = _fmt_ts_date_banner(ts_val)
            if date_banner != last_date_str:
                last_date_str = date_banner
                d_cnt = day_counts.get(date_banner, 0)
                pill = Table(
                    [[Paragraph(f"{cal_icon}  {xml_escape(date_banner)}  •  {d_cnt} msg{'s' if d_cnt != 1 else ''}", st_date_pill)]],
                    colWidths=[inner_chat_w * 0.50],
                )
                pill.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#4B6584")),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ]))
                date_strip = Table([[pill]], colWidths=[usable_w])
                date_strip.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), chat_bg),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]))
                story.append(date_strip)

            direction = str(msg.get("direction") or "in").lower()
            is_user = direction == "in"
            mtype = str(msg.get("msg_type") or "text").lower()
            t_str = _fmt_ts_compact(ts_val)
            lat_txt = _fmt_latency(msg.get("latency_ms")) if not is_user else ""
            rep_id = msg.get("reply_to_message_id")
            mid = msg.get("message_id")
            meta: dict[str, Any] = msg.get("_meta") if isinstance(msg.get("_meta"), dict) else {}

            # Resolve visual sticker / photo preview if available
            img_fid = str(meta.get("thumb_file_id") or meta.get("file_id") or "").strip()
            if mtype == "sticker" and not meta.get("is_animated") and not meta.get("is_video") and meta.get("file_id"):
                img_fid = str(meta["file_id"]).strip()
            local_img = media_paths.get(img_fid) or media_paths.get(str(meta.get("file_id") or "")) or ""

            # Sender header label
            badge = f" <font color='#64748B' size='6.8'>[{xml_escape(mtype.upper())}]</font>" if mtype not in ("text", "text_edit") else ""
            if is_user:
                hdr_html = f"{usr_icon} {rich_name_short}{badge}"
                hdr_style = st_user_name
                bg_col = colors.white
                bd_col = colors.HexColor("#CFDCE8")
                accent_col = colors.HexColor("#10B981")
                quote_bg = colors.HexColor("#F1F5F9")
                time_style = st_time_in
            else:
                src_tag = str(meta.get("source") or "")
                elisha_lbl = "ELISHA AI (Owner)" if src_tag == "owner_reply" else ("ELISHA Series" if "series" in src_tag else "ELISHA AI")
                hdr_html = f"{bot_icon} {xml_escape(elisha_lbl)}{badge}"
                hdr_style = st_bot_name
                bg_col = colors.HexColor("#E3F7DF")  # Classic Telegram outgoing light green bubble!
                bd_col = colors.HexColor("#B7E4B0")
                accent_col = colors.HexColor("#22C55E")
                quote_bg = colors.HexColor("#CFEEC9")
                time_style = st_time_out

            raw_content = str(msg.get("content") or "")
            chunks = _chunk_long_message(raw_content, chunk_chars=1150)

            for c_idx, chunk in enumerate(chunks):
                bub_w = _compute_telegram_bubble_width(
                    inner_chat_w,
                    chunk,
                    has_media=bool(local_img and c_idx == 0),
                    has_quote=bool((rep_id or meta.get("reply_preview")) and c_idx == 0),
                )
                gap_w = max(12 * mm, inner_chat_w - bub_w)
                inner_rows: list[list[Any]] = []

                if c_idx == 0:
                    inner_rows.append([Paragraph(hdr_html, hdr_style)])
                    if rep_id or meta.get("reply_preview"):
                        rep_who = str(meta.get("reply_sender") or "Message")
                        rep_num = f" #{int(rep_id)}" if rep_id else ""
                        rep_snip = str(meta.get("reply_preview") or "").strip()
                        if rep_snip:
                            rep_rich = _rich_pdf_html(rep_snip, emoji_map=emoji_map, emoji_pt=7.5, max_len=95)
                            q_html = f"<b>{xml_escape(rep_who)}{xml_escape(rep_num)}</b><br/>{rep_rich}"
                        else:
                            q_html = f"<b>Replying to Message{xml_escape(rep_num)}</b>"
                        qtbl = Table([[Paragraph(q_html, st_quote)]], colWidths=[bub_w - 14])
                        qtbl.setStyle(TableStyle([
                            ("BACKGROUND", (0, 0), (-1, -1), quote_bg),
                            ("LINEBEFORE", (0, 0), (0, -1), 2.2, accent_col),
                            ("TOPPADDING", (0, 0), (-1, -1), 2),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ]))
                        inner_rows.append([qtbl])

                    if local_img:
                        if mtype == "sticker":
                            rl_im = _make_rl_image(local_img, max_w_mm=24, max_h_mm=24)
                            if rl_im is not None:
                                st_kind = (
                                    "VIDEO STICKER" if meta.get("is_video")
                                    else ("ANIMATED STICKER" if meta.get("is_animated") else "STICKER")
                                )
                                st_emo = str(meta.get("emoji") or "").strip()
                                st_set = str(meta.get("set_name") or meta.get("set") or "").strip()
                                st_lines = [f"<b>{st_kind}</b>"]
                                if st_emo:
                                    st_lines.append(f"Emoji: {_rich_pdf_html(st_emo, emoji_map=emoji_map, emoji_pt=10.0)}")
                                if st_set:
                                    st_lines.append(f"Pack: <b>{xml_escape(st_set[:34])}</b>")
                                st_card = Table(
                                    [[rl_im, Paragraph("<br/>".join(st_lines), st_msg_body)]],
                                    colWidths=[27 * mm, max(25 * mm, bub_w - 14 - 27 * mm)],
                                )
                                st_card.setStyle(TableStyle([
                                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                    ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                    ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                                ]))
                                inner_rows.append([st_card])
                        else:
                            rl_im = _make_rl_image(local_img, max_w_mm=48, max_h_mm=40)
                            if rl_im is not None:
                                inner_rows.append([rl_im])
                else:
                    inner_rows.append([Paragraph(f"<i>… continued ({c_idx + 1}/{len(chunks)})</i>", st_time_in)])

                skip_body_for_sticker = (
                    c_idx == 0
                    and mtype == "sticker"
                    and bool(local_img)
                    and chunk.strip().lower().startswith("[sticker")
                )
                if not skip_body_for_sticker:
                    body_html = _rich_pdf_html(chunk, emoji_map=emoji_map, emoji_pt=9.5, max_len=1250)
                    inner_rows.append([Paragraph(body_html, st_msg_body)])

                # Bottom-right Telegram Timestamp + Msg ID + Read Checkmark (`✓✓` for ELISHA)
                if c_idx == len(chunks) - 1:
                    foot_bits: list[str] = []
                    if mid:
                        foot_bits.append(f"#{int(mid)}")
                    if meta.get("edited"):
                        foot_bits.append("edited")
                    if mtype == "sticker" and not local_img:
                        st_set = str(meta.get("set_name") or meta.get("set") or "").strip()
                        if st_set:
                            foot_bits.append(f"Pack: {st_set[:24]}")
                    foot_bits.append(t_str)
                    foot_txt = xml_escape(" • ".join(foot_bits))
                    if not is_user:
                        lat_bit = f" {zap_icon}{xml_escape(lat_txt)}" if lat_txt else ""
                        foot_txt = f"{foot_txt}{lat_bit}  <b>✓✓</b>"
                    inner_rows.append([Paragraph(foot_txt, time_style)])

                bubble_tbl = Table(inner_rows, colWidths=[bub_w])
                b_styles = [
                    ("BACKGROUND", (0, 0), (-1, -1), bg_col),
                    ("BOX", (0, 0), (-1, -1), 0.65, bd_col),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ]
                if is_user:
                    b_styles.append(("LINEBEFORE", (0, 0), (0, -1), 3.0, accent_col))
                    row_cells = [bubble_tbl, ""]
                    row_widths = [bub_w, gap_w]
                else:
                    b_styles.append(("LINEAFTER", (-1, 0), (-1, -1), 3.0, accent_col))
                    row_cells = ["", bubble_tbl]
                    row_widths = [gap_w, bub_w]

                bubble_tbl.setStyle(TableStyle(b_styles))
                chat_row = Table([row_cells], colWidths=row_widths)
                chat_row.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), chat_bg),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]))

                # Wrap with 4mm chat wallpaper margins left & right
                padded_row = Table([[chat_row]], colWidths=[usable_w])
                padded_row.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, -1), chat_bg),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
                    ("TOPPADDING", (0, 0), (-1, -1), 2.2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
                ]))
                story.append(padded_row)

        # Bottom rounded edge cap of chat canvas
        end_cap = Table([[""]], colWidths=[usable_w])
        end_cap.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), chat_bg),
            ("LINEBELOW", (0, 0), (-1, -1), 0.7, colors.HexColor("#B8CCE0")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(end_cap)

    doc.build(
        story,
        canvasmaker=lambda *a, **kw: _NumberedCanvas(
            *a, subject_label=header_subject, generated_str=gen_str, **kw
        ),
    )
    buf.seek(0)
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", _clean_plain_ascii_label(full_name, str(uid))).strip("_")[:24] or str(uid)
    buf.name = f"ELISHA_DM_Report_{safe_slug}_{uid}.pdf"
    gc.collect()
    return buf

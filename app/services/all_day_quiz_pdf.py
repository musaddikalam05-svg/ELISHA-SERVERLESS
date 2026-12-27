# -*- coding: utf-8 -*-
"""app/services/all_day_quiz_pdf.py — ELISHA Branded Pro NEET/JEE All-Day Practice Paper PDF Booklet (v80).

6-Section Coaching-Grade Booklet (100% Pure ELISHA Branding):
  Cover Page  — Deep Navy editorial cover + 4 Stat Cards (Questions, Max Marks, Min Target, Q-Types)
  00 Syllabus — Subject-wise numbered chapter grid
  01 Guide    — Read This First + NEET Marking Scheme (+4/-1/0) + How To Use + Question-Type Breakdown
  01 Paper    — Clean framed Question Cards with Q-Type pill, +4/-1 chip & structured (A)-(D) options
  02 Score    — Printable Scorecard + Mistake Log table (First Attempt + 2-Day Retry)
  03 OMR Key  — Visual 4-column bubble-sheet OMR Answer Key (filled dark navy bubble = correct option)
  04 Solutions— Full Detailed Solutions (Correct Answer bar, Concept/Steps/Why Correct/Why Wrong/Remember)
  05 WeakSpot — Weak-Spot Finder grouping question numbers by pattern (Concept/Numerical/Statement/A-R)

Memory & Font Safety:
  - Uses bundled DejaVuSans*.ttf (zero square-box glyphs on Greek/math/arrows/superscripts)
  - NumberedCanvas for exact `PAGE X/Y` footers on every page
  - Pure ReportLab flowables (low RAM, 512MB Render safe)
"""
from __future__ import annotations

import gc
import html as _html
import math
import os
import re
from collections import OrderedDict
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "app" / "assets" / "fonts"

# ── Palette (Editorial Navy + Gold + Teal + Clean Tinted Callouts) ──
NAVY = colors.HexColor("#14213D")
NAVY_MID = colors.HexColor("#1E3156")
NAVY_SOFT = colors.HexColor("#2B4270")
GOLD = colors.HexColor("#E5B84B")
TEAL = colors.HexColor("#0F766E")
GREEN_INK = colors.HexColor("#15803D")
GREEN_BG = colors.HexColor("#ECFDF5")
RED_INK = colors.HexColor("#B91C1C")
RED_BG = colors.HexColor("#FEF2F2")
BLUE_INK = colors.HexColor("#1D4ED8")
BLUE_BG = colors.HexColor("#EFF6FF")
AMBER_INK = colors.HexColor("#B45309")
AMBER_BG = colors.HexColor("#FFFBEB")
PURPLE_INK = colors.HexColor("#6D28D9")
PURPLE_BG = colors.HexColor("#F5F3FF")
PALE = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")
INK = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
WHITE = colors.white

_FONT_REG = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_FONT_ITAL = "Helvetica-Oblique"
_FONTS_INIT = False


def _ensure_fonts() -> None:
    global _FONT_REG, _FONT_BOLD, _FONT_ITAL, _FONTS_INIT
    if _FONTS_INIT:
        return
    _FONTS_INIT = True
    reg_cands = (
        FONT_DIR / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf"),
    )
    bold_cands = (
        FONT_DIR / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    )
    ital_cands = (
        FONT_DIR / "DejaVuSans-Oblique.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
        Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans-Oblique.ttf"),
    )
    for p in reg_cands:
        if p.is_file():
            try:
                pdfmetrics.registerFont(TTFont("ElishaSans", str(p)))
                _FONT_REG = "ElishaSans"
                break
            except Exception:
                pass
    for p in bold_cands:
        if p.is_file():
            try:
                pdfmetrics.registerFont(TTFont("ElishaSans-Bold", str(p)))
                _FONT_BOLD = "ElishaSans-Bold"
                break
            except Exception:
                pass
    if _FONT_BOLD == "Helvetica-Bold" and _FONT_REG != "Helvetica":
        _FONT_BOLD = _FONT_REG
    for p in ital_cands:
        if p.is_file():
            try:
                pdfmetrics.registerFont(TTFont("ElishaSans-Italic", str(p)))
                _FONT_ITAL = "ElishaSans-Italic"
                break
            except Exception:
                pass
    if _FONT_ITAL == "Helvetica-Oblique" and _FONT_REG != "Helvetica":
        _FONT_ITAL = _FONT_REG


# ── Clean LaTeX -> Unicode Math Sanitizer (Zero `$` or `\times` leakage!) ──
_SUP_MAP = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_SUB_MAP = str.maketrans("0123456789+-=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ")

_MATH_SUBS: tuple[tuple[str, str], ...] = (
    (r"\\(?:displaystyle|textstyle|left|right|Bigl|Bigr|bigl|bigr|quad|qquad)(?![A-Za-z])", ""),
    (r"\\[,;:!]", " "),
    (r"\\times(?![A-Za-z])", "×"),
    (r"\\cdot(?![A-Za-z])", "·"),
    (r"\\div(?![A-Za-z])", "÷"),
    (r"\\pm(?![A-Za-z])", "±"),
    (r"\\approx(?![A-Za-z])", "≈"),
    (r"\\neq?(?![A-Za-z])", "≠"),
    (r"\\leq?(?![A-Za-z])", "≤"),
    (r"\\geq?(?![A-Za-z])", "≥"),
    (r"\\infty(?![A-Za-z])", "∞"),
    (r"\\(?:Rightarrow|implies)(?![A-Za-z])", "⇒"),
    (r"\\(?:rightarrow|to)(?![A-Za-z])", "→"),
    (r"\\propto(?![A-Za-z])", "∝"),
    (r"\\(?:circ|degree)(?![A-Za-z])", "°"),
    (r"\\Delta(?![A-Za-z])", "Δ"),
    (r"\\delta(?![A-Za-z])", "δ"),
    (r"\\alpha(?![A-Za-z])", "α"),
    (r"\\beta(?![A-Za-z])", "β"),
    (r"\\gamma(?![A-Za-z])", "γ"),
    (r"\\theta(?![A-Za-z])", "θ"),
    (r"\\lambda(?![A-Za-z])", "λ"),
    (r"\\mu(?![A-Za-z])", "μ"),
    (r"\\nu(?![A-Za-z])", "ν"),
    (r"\\pi(?![A-Za-z])", "π"),
    (r"\\rho(?![A-Za-z])", "ρ"),
    (r"\\sigma(?![A-Za-z])", "σ"),
    (r"\\omega(?![A-Za-z])", "ω"),
    (r"\\Omega(?![A-Za-z])", "Ω"),
    (r"\\phi(?![A-Za-z])", "φ"),
    (r"\\eta(?![A-Za-z])", "η"),
    (r"\\tau(?![A-Za-z])", "τ"),
    (r"\\varepsilon|\\epsilon(?![A-Za-z])", "ε"),
)


def _clean_math(raw: str) -> str:
    s = _html.unescape(str(raw or ""))
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?(?:b|i|u|code|strong|em|blockquote|tg-spoiler)>", "", s, flags=re.I)
    s = s.replace("$$", "").replace("$", "").replace(r"\(", "").replace(r"\)", "").replace(r"\[", "").replace(r"\]", "")
    # \frac{a}{b} -> (a)/(b)
    for _ in range(3):
        s = re.sub(r"\\(?:d|t)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"(\1)/(\2)", s)
        s = re.sub(r"\\sqrt\s*\{([^{}]+)\}", r"√(\1)", s)
        s = re.sub(r"\\(?:mathrm|text|mathbf|operatorname|unit|rm)\s*\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\{\s*\\(?:rm|bf|it)\s+([^{}]+?)\s*\}", r"\1", s)
    for pat, rep in _MATH_SUBS:
        s = re.sub(pat, rep, s)
    # Superscripts & subscripts
    s = re.sub(r"\^\{([0-9+\-=()nijk]+)\}", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"\^([0-9])", lambda m: m.group(1).translate(_SUP_MAP), s)
    s = re.sub(r"_\{([0-9+\-=()aeoxhklmnpst]+)\}", lambda m: m.group(1).translate(_SUB_MAP), s)
    s = re.sub(r"_([0-9])", lambda m: m.group(1).translate(_SUB_MAP), s)
    s = re.sub(r"\\([A-Za-z]+)", r"\1", s)
    # Strip emoji that DejaVuSans cannot render cleanly
    s = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u27BF\uFE0F\u200D]", "", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s.strip()


def _esc_para(raw: str) -> str:
    return escape(_clean_math(raw)).replace("\n", "<br/>")


# ── Question Type Auto-Classifier ──
def classify_question_type(item: dict[str, Any]) -> str:
    q = str(item.get("question") or item.get("question_text") or "")
    low = q.lower()
    if "assertion" in low and "reason" in low:
        return "Assertion Reason"
    if (
        "statement i" in low
        or "statement 1" in low
        or "given below are two statements" in low
        or "how many of the above statements" in low
        or "consider the following statements" in low
        or ("match list" in low and "list ii" in low)
    ):
        return "Statement Based"
    opts_joined = " ".join(str(x or "") for x in (item.get("options") or []))
    num_hits = len(re.findall(r"\b\d+(?:\.\d+)?\s*(?:m/s|m\b|cm|mm|kg|g\b|mol|k\b|°c|w\b|j\b|n\b|pa|gpa|v\b|a\b|hz|ω|s\b|%|ev|atm|bar|ml|l\b)", low + " " + opts_joined.lower()))
    if num_hits >= 2 or re.search(r"(?:calculate|find the value|what is the|magnitude of|ratio of).*\d", low):
        return "Numerical"
    return "Concept Direct"


_QTYPE_STYLE = {
    "Concept Direct": (BLUE_INK, BLUE_BG),
    "Numerical": (AMBER_INK, AMBER_BG),
    "Statement Based": (PURPLE_INK, PURPLE_BG),
    "Assertion Reason": (RED_INK, RED_BG),
}


# ── Custom Flowables (Q-Number Circle Badge + Visual OMR Key Grid) ──
class _QBadge(Flowable):
    def __init__(self, num: int, diameter: float = 7.2 * mm) -> None:
        super().__init__()
        self.num = int(num)
        self.diameter = diameter
        self.width = diameter
        self.height = diameter

    def draw(self) -> None:
        c = self.canv
        r = self.diameter / 2.0
        c.saveState()
        c.setFillColor(NAVY)
        c.circle(r, r, r, fill=1, stroke=0)
        c.setFillColor(WHITE)
        fs = 8.5 if self.num < 100 else 7.0
        c.setFont(_FONT_BOLD, fs)
        c.drawCentredString(r, r - fs * 0.34, str(self.num))
        c.restoreState()


class _OMRGridFlowable(Flowable):
    """Draw a razor-sharp 4-column visual OMR Answer Key sheet (like coaching exam booklets!)."""

    def __init__(self, entries: list[tuple[int, str]], total_width: float) -> None:
        super().__init__()
        self.entries = entries
        self.total_width = total_width
        self.n_cols = 4 if len(entries) >= 16 else max(1, min(4, math.ceil(len(entries) / 8)))
        self.rows_per_col = max(1, math.ceil(len(entries) / self.n_cols))
        self.header_h = 7.5 * mm
        self.row_h = 6.6 * mm
        self.width = total_width
        self.height = self.header_h + self.rows_per_col * self.row_h + 2 * mm

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        gap = 3.5 * mm
        col_w = (self.total_width - gap * (self.n_cols - 1)) / self.n_cols
        top_y = self.height

        for ci in range(self.n_cols):
            x0 = ci * (col_w + gap)
            chunk = self.entries[ci * self.rows_per_col : (ci + 1) * self.rows_per_col]
            if not chunk:
                continue

            # Column header pill
            hy = top_y - self.header_h
            c.setFillColor(NAVY)
            c.roundRect(x0, hy, col_w, self.header_h, 1.8 * mm, fill=1, stroke=0)
            c.setFillColor(WHITE)
            c.setFont(_FONT_BOLD, 7.5)
            q_w = col_w * 0.24
            opt_w = (col_w - q_w) / 4.0
            c.drawCentredString(x0 + q_w / 2.0, hy + 2.3 * mm, "Q")
            for oi, ltr in enumerate(("A", "B", "C", "D")):
                c.drawCentredString(x0 + q_w + (oi + 0.5) * opt_w, hy + 2.3 * mm, ltr)

            for ri, (qno, corr) in enumerate(chunk):
                ry = hy - (ri + 1) * self.row_h
                if ri % 2 == 0:
                    c.setFillColor(PALE)
                    c.rect(x0, ry, col_w, self.row_h, fill=1, stroke=0)
                c.setFillColor(INK)
                c.setFont(_FONT_BOLD, 7.5)
                c.drawCentredString(x0 + q_w / 2.0, ry + 2.1 * mm, str(qno))

                corr_u = str(corr or "").strip().upper()[:1]
                br = 2.25 * mm
                cy = ry + self.row_h / 2.0
                for oi, ltr in enumerate(("A", "B", "C", "D")):
                    cx = x0 + q_w + (oi + 0.5) * opt_w
                    if ltr == corr_u:
                        c.setFillColor(NAVY)
                        c.circle(cx, cy, br, fill=1, stroke=0)
                        c.setFillColor(WHITE)
                        c.setFont(_FONT_BOLD, 6.8)
                        c.drawCentredString(cx, cy - 2.3, ltr)
                    else:
                        c.setStrokeColor(BORDER)
                        c.setLineWidth(0.7)
                        c.setFillColor(WHITE)
                        c.circle(cx, cy, br, fill=1, stroke=1)
                        c.setFillColor(MUTED)
                        c.setFont(_FONT_REG, 6.5)
                        c.drawCentredString(cx, cy - 2.2, ltr)

        c.restoreState()


# ── Numbered Canvas for Exact `PAGE X/Y` & Pure ELISHA Header/Footer ──
class _ElishaNumberedCanvas(rl_canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for idx, state in enumerate(self._saved_page_states, start=1):
            self.__dict__.update(state)
            if idx > 1:
                self._draw_page_chrome(idx, num_pages)
            super().showPage()
        super().save()

    def _draw_page_chrome(self, page_num: int, total_pages: int) -> None:
        w, h = A4
        header_title = getattr(self, "_elisha_header_title", "ELISHA QUIZZES")
        self.saveState()
        # Top thin header strip (pure ELISHA branding)
        self.setFillColor(NAVY)
        self.rect(0, h - 11.5 * mm, w, 11.5 * mm, fill=1, stroke=0)
        self.setFillColor(GOLD)
        self.setFont(_FONT_BOLD, 7.8)
        self.drawString(16 * mm, h - 7.6 * mm, "ELISHA QUIZZES")
        self.setFillColor(colors.HexColor("#DCE6F3"))
        self.setFont(_FONT_REG, 7.5)
        self.drawRightString(w - 16 * mm, h - 7.6 * mm, header_title[:78])

        # Bottom crisp gold rule + footer
        self.setStrokeColor(GOLD)
        self.setLineWidth(0.9)
        self.line(16 * mm, 12.5 * mm, w - 16 * mm, 12.5 * mm)
        self.setFillColor(MUTED)
        self.setFont(_FONT_REG, 7.5)
        self.drawString(16 * mm, 7.8 * mm, "ELISHA  ·  Attempt · Analyse · Improve")
        self.setFont(_FONT_BOLD, 7.5)
        self.drawRightString(w - 16 * mm, 7.8 * mm, f"PAGE {page_num}/{total_pages}")
        self.restoreState()


def _draw_cover_page(c: rl_canvas.Canvas, doc: Any) -> None:
    c.saveState()
    w, h = A4
    # Deep Navy editorial background
    c.setFillColor(NAVY)
    c.rect(0, 0, w, h, fill=1, stroke=0)

    # Subtle geometric rings
    c.setStrokeColor(NAVY_SOFT)
    c.setLineWidth(1.0)
    for r in (36 * mm, 52 * mm, 68 * mm):
        c.circle(w - 6 * mm, h - 8 * mm, r, fill=0, stroke=1)
    c.setFillColor(NAVY_MID)
    c.circle(-12 * mm, 14 * mm, 62 * mm, fill=1, stroke=0)

    # Top ELISHA Brand Banner (100% Pure ELISHA!)
    c.setFillColor(GOLD)
    c.setFont(_FONT_BOLD, 10.5)
    c.drawString(18 * mm, h - 24 * mm, "E L I S H A")
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont(_FONT_BOLD, 8.5)
    c.drawString(18 * mm, h - 30.5 * mm, "ELISHA QUIZZES  ·  CURATED PRACTICE PAPER")

    # Gold pill bar
    c.setFillColor(GOLD)
    c.roundRect(18 * mm, h - 39 * mm, 36 * mm, 3.2 * mm, 1.5 * mm, fill=1, stroke=0)

    # Category Chips (MIXED / SUBJECT · NEET · PRACTICE SET)
    chips = [doc.subject_chip.upper()[:22], "NEET PATTERN", "PRACTICE SET"]
    cx = 18 * mm
    cy = h - 56 * mm
    for idx, chp in enumerate(chips):
        cw = c.stringWidth(chp, _FONT_BOLD, 7.5) + 9 * mm
        c.setFillColor(GOLD if idx == 0 else NAVY_SOFT)
        c.roundRect(cx, cy, cw, 7.2 * mm, 2 * mm, fill=1, stroke=0)
        c.setFillColor(NAVY if idx == 0 else WHITE)
        c.setFont(_FONT_BOLD, 7.5)
        c.drawCentredString(cx + cw / 2.0, cy + 2.3 * mm, chp)
        cx += cw + 3 * mm

    # Main Title (wrapped cleanly)
    c.setFillColor(WHITE)
    title_str = str(doc.title_for_cover or "ELISHA All-Day Practice Paper")
    words = title_str.split()
    tlines: list[str] = []
    cur = ""
    for wd in words:
        cand = (cur + " " + wd).strip()
        if c.stringWidth(cand, _FONT_BOLD, 21) > w - 36 * mm:
            if cur:
                tlines.append(cur)
            cur = wd
        else:
            cur = cand
    if cur:
        tlines.append(cur)

    y = h - 76 * mm
    c.setFont(_FONT_BOLD, 21)
    for tl in tlines[:4]:
        c.drawString(18 * mm, y, tl)
        y -= 9.5 * mm

    # Date & Syllabus hint
    c.setFillColor(colors.HexColor("#CBD5E1"))
    c.setFont(_FONT_REG, 10.5)
    c.drawString(18 * mm, y - 3 * mm, f"{doc.display_date}   ·   Syllabus covered: see page 2")

    # Accent divider + Tagline
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.4)
    c.line(18 * mm, y - 13 * mm, 66 * mm, y - 13 * mm)
    c.setFillColor(WHITE)
    c.setFont(_FONT_BOLD, 10)
    c.drawString(18 * mm, y - 22 * mm, "Attempt   ·   Analyse   ·   Improve")

    # 4 Stat Cards (Matching Reference Cover!)
    cards = [
        (str(doc.posted_count), "QUESTIONS"),
        (str(doc.posted_count * 4), "MAX MARKS"),
        (f"~{max(5, doc.posted_count)}", "MIN TARGET"),
        (str(doc.qtype_count), "Q-TYPES"),
    ]
    gap = 3.5 * mm
    cw = (w - 36 * mm - gap * 3) / 4.0
    card_y = 48 * mm
    cx = 18 * mm
    for val, lbl in cards:
        c.setFillColor(NAVY_MID)
        c.setStrokeColor(NAVY_SOFT)
        c.setLineWidth(0.8)
        c.roundRect(cx, card_y, cw, 23 * mm, 3 * mm, fill=1, stroke=1)
        c.setFillColor(WHITE)
        c.setFont(_FONT_BOLD, 17)
        c.drawCentredString(cx + cw / 2.0, card_y + 12.2 * mm, val)
        c.setFillColor(GOLD)
        c.setFont(_FONT_BOLD, 6.8)
        c.drawCentredString(cx + cw / 2.0, card_y + 4.8 * mm, lbl)
        cx += cw + gap

    # Pure ELISHA Presentation Footer
    c.setFillColor(GOLD)
    c.setFont(_FONT_BOLD, 7.5)
    c.drawString(18 * mm, 31 * mm, "PRESENTED BY ELISHA")
    c.setFillColor(WHITE)
    c.setFont(_FONT_BOLD, 11)
    c.drawString(18 * mm, 24.5 * mm, "ELISHA — Your Smart Study Companion")
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont(_FONT_REG, 7.2)
    c.drawString(18 * mm, 16 * mm, "AI-assisted question bank. Verify against NCERT before relying on it for the exam.")
    c.restoreState()


def _styles():
    _ensure_fonts()
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("SecNum", fontName=_FONT_BOLD, fontSize=8, leading=10, textColor=GOLD))
    s.add(ParagraphStyle("SecTitle", fontName=_FONT_BOLD, fontSize=16, leading=20, textColor=NAVY, spaceAfter=1.5 * mm))
    s.add(ParagraphStyle("SecSub", fontName=_FONT_REG, fontSize=9, leading=13, textColor=MUTED, spaceAfter=4 * mm))
    s.add(ParagraphStyle("SubHdr", fontName=_FONT_BOLD, fontSize=10, leading=13, textColor=WHITE))
    s.add(ParagraphStyle("BodyN", fontName=_FONT_REG, fontSize=9.2, leading=13.5, textColor=INK))
    s.add(ParagraphStyle("BodyMuted", fontName=_FONT_REG, fontSize=8.5, leading=12, textColor=SLATE))
    s.add(ParagraphStyle("BodyBold", fontName=_FONT_BOLD, fontSize=9.2, leading=13.5, textColor=NAVY))
    s.add(ParagraphStyle("QStem", fontName=_FONT_BOLD, fontSize=9.6, leading=13.8, textColor=INK))
    s.add(ParagraphStyle("QOpt", fontName=_FONT_REG, fontSize=9.0, leading=12.8, textColor=SLATE))
    s.add(ParagraphStyle("Chip", fontName=_FONT_BOLD, fontSize=7.2, leading=9, textColor=BLUE_INK))
    s.add(ParagraphStyle("SolAns", fontName=_FONT_BOLD, fontSize=9.2, leading=13, textColor=GREEN_INK))
    s.add(ParagraphStyle("SolLbl", fontName=_FONT_BOLD, fontSize=7.5, leading=10, textColor=NAVY_MID))
    s.add(ParagraphStyle("SolBody", fontName=_FONT_REG, fontSize=8.6, leading=12.4, textColor=INK))
    s.add(ParagraphStyle("TinyC", fontName=_FONT_REG, fontSize=7.8, leading=10.5, textColor=MUTED, alignment=TA_CENTER))
    return s


def _section_header(num_str: str, title: str, subtitle: str, styles) -> list[Any]:
    return [
        Paragraph(f"SECTION {num_str}", styles["SecNum"]),
        Paragraph(escape(title), styles["SecTitle"]),
        Paragraph(escape(subtitle), styles["SecSub"]),
        HRFlowable(width="100%", color=GOLD, thickness=1.1, spaceAfter=4 * mm),
    ]


def _parse_explanation_sections(raw_exp: str) -> list[tuple[str, str]]:
    """Parse structured explanation blocks if present, else return clean single EXPLANATION block."""
    clean = _clean_math(raw_exp)
    if not clean:
        return [("EXPLANATION", "Verify the NCERT concept and option logic for this question.")]

    tag_re = re.compile(
        r"^(GIVEN|TO FIND|CONCEPT|FORMULA|SOLUTION|STEP-BY-STEP|WHY THIS IS CORRECT|WHY THE OTHER OPTIONS ARE WRONG|REMEMBER|EXAM TIP|ANSWER|EXPLANATION)\s*[:\-]?\s*(.*)$",
        re.I,
    )
    sections: list[tuple[str, str]] = []
    cur_lbl = ""
    cur_lines: list[str] = []

    for ln in clean.splitlines():
        s = ln.strip()
        if not s:
            continue
        m = tag_re.match(s)
        if m:
            if cur_lbl and cur_lines:
                sections.append((cur_lbl, "\n".join(cur_lines)))
            cur_lbl = m.group(1).upper()
            cur_lines = [m.group(2).strip()] if m.group(2).strip() else []
        else:
            if not cur_lbl:
                cur_lbl = "EXPLANATION"
            cur_lines.append(s)

    if cur_lbl and cur_lines:
        sections.append((cur_lbl, "\n".join(cur_lines)))
    return sections or [("EXPLANATION", clean)]


def build_answer_key_pdf(
    output_dir: str,
    title: str,
    items: list[dict],
    started: str,
    finished: str,
    subjects: list | None = None,
    chapter_groups: dict | None = None,
    total_selected: int | None = None,
    posted_count: int | None = None,
    display_date: str | None = None,
    output_filename: str | None = None,
) -> str:
    """Build the full 6-section ELISHA-branded Practice Paper + Scorecard + OMR Key + Solutions + Weak-Spot PDF."""
    _ensure_fonts()
    styles = _styles()
    posted = len(items) if posted_count is None else int(posted_count)
    safe_fname = output_filename or "ELISHA_AllDay_Practice_Paper.pdf"
    if not safe_fname.lower().endswith(".pdf"):
        safe_fname += ".pdf"
    path = os.path.join(output_dir, safe_fname)

    # Classify every question by pattern for Overview + Question Cards + Weak-Spot Finder
    qtype_groups: OrderedDict[str, list[int]] = OrderedDict(
        [("Concept Direct", []), ("Numerical", []), ("Statement Based", []), ("Assertion Reason", [])]
    )
    item_qtypes: list[str] = []
    for idx, it in enumerate(items, 1):
        qt = classify_question_type(it)
        item_qtypes.append(qt)
        qtype_groups.setdefault(qt, []).append(idx)
    active_qtypes = [(k, v) for k, v in qtype_groups.items() if v]

    usable_w = A4[0] - 32 * mm  # ~178 mm
    doc = SimpleDocTemplate(
        path,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=17 * mm,
        title=f"ELISHA — {title}",
        author="ELISHA",
    )
    doc.title_for_cover = title
    doc.display_date = display_date or started or finished
    doc.posted_count = posted
    doc.qtype_count = max(1, len(active_qtypes))
    doc.subject_chip = (str(subjects[0]) if (subjects and len(subjects) == 1) else "MIXED")

    def _canvas_factory(*args, **kwargs):
        c = _ElishaNumberedCanvas(*args, **kwargs)
        c._elisha_header_title = title
        return c

    story: list[Any] = [Spacer(1, 1), PageBreak()]

    # ==========================================================================
    # PAGE 2 — SECTION 00: SYLLABUS
    # ==========================================================================
    groups = chapter_groups or {}
    total_chaps = sum(len(v) for v in groups.values()) if groups else len(subjects or [])
    total_subs = len(groups) if groups else len(subjects or [])
    story.extend(
        _section_header(
            "00",
            "SYLLABUS",
            f"{total_chaps} chapter(s)  ·  {max(1, total_subs)} subject(s)",
            styles,
        )
    )
    if groups:
        for sub, chaps in groups.items():
            hdr_t = Table(
                [[
                    Paragraph(f"<b>{escape(str(sub).upper())}</b>", styles["SubHdr"]),
                    Paragraph(
                        f"<font color='#E5B84B'><b>{len(chaps)} chapter{'s' if len(chaps) != 1 else ''}</b></font>",
                        ParagraphStyle("SubCnt", parent=styles["SubHdr"], alignment=TA_RIGHT, fontSize=8.5),
                    ),
                ]],
                colWidths=[usable_w * 0.72, usable_w * 0.28],
            )
            hdr_t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            # 2-column numbered chapter grid
            c_rows = []
            for ci in range(0, len(chaps), 2):
                left_c = Paragraph(f"<b>{ci + 1:02d}</b>  {escape(str(chaps[ci]))}", styles["BodyN"])
                right_c = (
                    Paragraph(f"<b>{ci + 2:02d}</b>  {escape(str(chaps[ci + 1]))}", styles["BodyN"])
                    if ci + 1 < len(chaps)
                    else Paragraph("", styles["BodyN"])
                )
                c_rows.append([left_c, right_c])
            body_t = Table(c_rows, colWidths=[usable_w * 0.5, usable_w * 0.5])
            body_t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), PALE),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, WHITE),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]))
            story.append(KeepTogether([hdr_t, body_t, Spacer(1, 4 * mm)]))
    elif subjects:
        for idx, sub in enumerate(subjects, 1):
            story.append(Paragraph(f"<b>{idx:02d}.</b>  {escape(str(sub))}", styles["BodyN"]))
    else:
        story.append(Paragraph("Selected NEET/JEE Practice Chapters", styles["BodyN"]))

    # ==========================================================================
    # PAGE 3 — READ THIS FIRST (INSTRUCTIONS + MARKING SCHEME + Q-TYPES)
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "00",
            "READ THIS FIRST",
            "Two minutes now saves marks later — attempt this paper in one sitting with a timer.",
            styles,
        )
    )
    m_cells = [[
        Paragraph(f"<b><font size='13' color='#14213D'>{posted}</font></b><br/><font size='7' color='#64748B'>QUESTIONS</font>", styles["TinyC"]),
        Paragraph(f"<b><font size='13' color='#14213D'>{posted * 4}</font></b><br/><font size='7' color='#64748B'>MAX MARKS</font>", styles["TinyC"]),
        Paragraph(f"<b><font size='13' color='#14213D'>~{max(5, posted)}</font></b><br/><font size='7' color='#64748B'>MIN TARGET</font>", styles["TinyC"]),
        Paragraph(f"<b><font size='13' color='#14213D'>{max(1, len(active_qtypes))}</font></b><br/><font size='7' color='#64748B'>Q-TYPES</font>", styles["TinyC"]),
    ]]
    mt = Table(m_cells, colWidths=[usable_w / 4.0] * 4, rowHeights=[15 * mm])
    mt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.extend([mt, Spacer(1, 4 * mm)])

    # Marking Scheme Strip
    ms_cells = [[
        Paragraph("<b><font size='12' color='#15803D'>+4</font></b><br/><font size='7' color='#15803D'>CORRECT ANSWER</font>", styles["TinyC"]),
        Paragraph("<b><font size='12' color='#B91C1C'>-1</font></b><br/><font size='7' color='#B91C1C'>WRONG ANSWER</font>", styles["TinyC"]),
        Paragraph("<b><font size='12' color='#475569'>0</font></b><br/><font size='7' color='#475569'>SKIPPED</font>", styles["TinyC"]),
    ]]
    mst = Table(ms_cells, colWidths=[usable_w / 3.0] * 3, rowHeights=[13 * mm])
    mst.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), GREEN_BG),
        ("BACKGROUND", (1, 0), (1, 0), RED_BG),
        ("BACKGROUND", (2, 0), (2, 0), PALE),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.6, WHITE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.extend([
        Paragraph("<b>MARKING SCHEME · NEET PATTERN</b>", styles["SolLbl"]),
        Spacer(1, 1.5 * mm),
        mst,
        Spacer(1, 5 * mm),
        Paragraph("<b>HOW TO USE THIS PAPER</b>", styles["SolLbl"]),
        Spacer(1, 1.5 * mm),
    ])

    tips = [
        ("1", "Go in order, with a timer.", "About one minute per question. Finish the paper in one sitting with your notes shut."),
        ("2", "Do not peek at the key.", "The OMR key and detailed solutions sit at the back of this booklet for a reason."),
        ("3", "Then analyse, don't just score.", "Fill the scorecard and log every miss as concept gap, silly slip, or guess."),
        ("4", "Use the weak-spot finder.", "It groups your misses by question pattern so you know exactly what to drill next."),
        ("5", "Retry only the wrong ones after two days.", "A question you got right by luck is not a question you truly know."),
    ]
    tip_rows = [
        [
            Paragraph(f"<b><font color='#14213D'>{n}</font></b>", styles["TinyC"]),
            Paragraph(f"<b>{escape(h)}</b> {escape(b)}", styles["BodyMuted"]),
        ]
        for n, h, b in tips
    ]
    tip_t = Table(tip_rows, colWidths=[10 * mm, usable_w - 10 * mm])
    tip_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), PALE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, BORDER),
    ]))
    story.extend([tip_t, Spacer(1, 5 * mm), Paragraph("<b>WHAT'S IN THIS PAPER</b>", styles["SolLbl"]), Spacer(1, 1.5 * mm)])

    qt_rows = [
        [Paragraph(f"<b>{escape(k)}</b>", styles["BodyN"]), Paragraph(f"<b>{len(v)}</b>", ParagraphStyle("Qr", parent=styles["BodyBold"], alignment=TA_RIGHT))]
        for k, v in active_qtypes
    ]
    if qt_rows:
        qtt = Table(qt_rows, colWidths=[usable_w * 0.78, usable_w * 0.22])
        qtt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), PALE),
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
            ("LINEBELOW", (0, 0), (-1, -2), 0.4, WHITE),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.extend([qtt, Spacer(1, 5 * mm)])

    quote_box = Table(
        [[Paragraph("<i>Notes padhna aadha kaam hai — asli taiyari tab hoti hai jab MCQ khud solve karo!</i>", styles["BodyBold"])]],
        colWidths=[usable_w],
    )
    quote_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
        ("LINEBEFORE", (0, 0), (0, 0), 3, GOLD),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(quote_box)

    # ==========================================================================
    # SECTION 01: QUESTION PAPER
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "01",
            "QUESTION PAPER",
            f"{posted} question(s)  ·  {posted * 4} marks  ·  attempt in order",
            styles,
        )
    )
    if not items:
        story.append(Paragraph("No questions were posted in this session.", styles["BodyN"]))

    for idx, item in enumerate(items, 1):
        qt = item_qtypes[idx - 1]
        qt_ink, qt_bg = _QTYPE_STYLE.get(qt, (BLUE_INK, BLUE_BG))
        chip_style = ParagraphStyle(f"Chip_{idx}", parent=styles["Chip"], textColor=qt_ink)

        q_head = Table(
            [[
                _QBadge(idx),
                Paragraph(f"<b>{escape(qt.upper())}</b>", chip_style),
                Paragraph("<font size='7.5' color='#64748B'><b>+4 / -1</b></font>", ParagraphStyle("Mk", parent=styles["Chip"], alignment=TA_RIGHT)),
            ]],
            colWidths=[10 * mm, usable_w - 28 * mm, 18 * mm],
        )
        q_head.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (1, 0), (1, 0), qt_bg),
            ("LEFTPADDING", (0, 0), (0, 0), 0),
            ("LEFTPADDING", (1, 0), (1, 0), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ]))

        q_stem = Paragraph(_esc_para(str(item.get("question") or "")), styles["QStem"])
        opts = [str(o or "") for o in (item.get("options") or [])[:4]]
        max_opt_len = max((len(_clean_math(o)) for o in opts), default=0)

        if len(opts) == 4 and max_opt_len <= 44:
            opt_rows = [
                [
                    Paragraph(f"<b>(A)</b> {_esc_para(opts[0])}", styles["QOpt"]),
                    Paragraph(f"<b>(B)</b> {_esc_para(opts[1])}", styles["QOpt"]),
                ],
                [
                    Paragraph(f"<b>(C)</b> {_esc_para(opts[2])}", styles["QOpt"]),
                    Paragraph(f"<b>(D)</b> {_esc_para(opts[3])}", styles["QOpt"]),
                ],
            ]
            opt_t = Table(opt_rows, colWidths=[usable_w * 0.5, usable_w * 0.5])
        else:
            opt_rows = [[Paragraph(f"<b>({chr(65 + oi)})</b> {_esc_para(ov)}", styles["QOpt"])] for oi, ov in enumerate(opts)]
            opt_t = Table(opt_rows, colWidths=[usable_w]) if opt_rows else Spacer(1, 1)

        if isinstance(opt_t, Table):
            opt_t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ]))

        card_block = [
            q_head,
            Spacer(1, 1.5 * mm),
            q_stem,
            Spacer(1, 1.5 * mm),
            opt_t,
            Spacer(1, 2 * mm),
            HRFlowable(width="100%", color=BORDER, thickness=0.5, spaceAfter=3.5 * mm),
        ]
        story.append(KeepTogether(card_block))

    # ==========================================================================
    # SECTION 02: SCORECARD & MISTAKE LOG
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "02",
            "SCORECARD & MISTAKE LOG",
            "Fill this in right after the paper, before you read the solutions.",
            styles,
        )
    )
    sc_hdr = ["ATTEMPT", "ATTEMPTED", "CORRECT", "WRONG", "SKIPPED", f"SCORE / {posted * 4}", "TIME"]
    sc_rows = [
        [Paragraph(f"<b><font color='#FFFFFF' size='7.5'>{h}</font></b>", styles["TinyC"]) for h in sc_hdr],
        [Paragraph("<b>First attempt</b>", styles["BodyMuted"]), "", "", "", "", "", ""],
        [Paragraph("<b>Retry (after 2 days)</b>", styles["BodyMuted"]), "", "", "", "", "", ""],
    ]
    sc_t = Table(sc_rows, colWidths=[38 * mm, 22 * mm, 22 * mm, 20 * mm, 20 * mm, 30 * mm, usable_w - 152 * mm], rowHeights=[8 * mm, 10 * mm, 10 * mm])
    sc_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("BACKGROUND", (0, 1), (-1, 1), PALE),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.extend([
        sc_t,
        Spacer(1, 2 * mm),
        Paragraph("<i>Score = 4 × correct − 1 × wrong. Skipped questions score 0.</i>", styles["BodyMuted"]),
        Spacer(1, 5 * mm),
        Paragraph("<b>MISTAKE LOG</b>", styles["SolLbl"]),
        Paragraph("Every wrong or lucky answer goes here. Track whether it was a concept gap, silly slip, or guess.", styles["BodyMuted"]),
        Spacer(1, 2 * mm),
    ])

    ml_rows = [[
        Paragraph("<b><font color='#FFFFFF' size='7.5'>Q NO.</font></b>", styles["TinyC"]),
        Paragraph("<b><font color='#FFFFFF' size='7.5'>WHAT WENT WRONG?</font></b>", styles["TinyC"]),
        Paragraph("<b><font color='#FFFFFF' size='7.5'>ONE-LINE FIX / CONCEPT TO REVISE</font></b>", styles["TinyC"]),
    ]]
    for _ in range(14):
        ml_rows.append([
            Paragraph("", styles["TinyC"]),
            Paragraph("☐ Concept gap   ☐ Silly slip   ☐ Guessed", ParagraphStyle("MlChk", parent=styles["BodyMuted"], fontSize=7.5)),
            Paragraph("", styles["BodyMuted"]),
        ])
    ml_t = Table(ml_rows, colWidths=[16 * mm, 68 * mm, usable_w - 84 * mm], rowHeights=[7.5 * mm] + [10.5 * mm] * 14)
    ml_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.45, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(ml_t)

    # ==========================================================================
    # SECTION 03: VISUAL OMR ANSWER KEY
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "03",
            "OMR ANSWER KEY",
            "Filled bubble = correct option. Check your attempt, then read the detailed solutions.",
            styles,
        )
    )
    omr_entries = [(idx, str(it.get("correct_option") or "A").strip().upper()[:1]) for idx, it in enumerate(items, 1)]
    # Auto-paginate OMR in sheets of 100 Qs so large papers never overflow
    for start_i in range(0, max(1, len(omr_entries)), 100):
        chunk = omr_entries[start_i : start_i + 100]
        if chunk:
            if start_i > 0:
                story.append(PageBreak())
            story.append(_OMRGridFlowable(chunk, usable_w))

    # ==========================================================================
    # SECTION 04: DETAILED SOLUTIONS
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "04",
            "DETAILED SOLUTIONS",
            "Concept, step-by-step logic, why the answer is right, and quick exam takeaways.",
            styles,
        )
    )
    for idx, item in enumerate(items, 1):
        qt = item_qtypes[idx - 1]
        qt_ink, qt_bg = _QTYPE_STYLE.get(qt, (BLUE_INK, BLUE_BG))
        chip_style = ParagraphStyle(f"SChip_{idx}", parent=styles["Chip"], textColor=qt_ink)

        opts = [str(o or "") for o in (item.get("options") or [])[:4]]
        corr = str(item.get("correct_option") or "A").strip().upper()[:1]
        corr_idx = ord(corr) - ord("A") if corr in ("A", "B", "C", "D") else 0
        corr_txt = opts[corr_idx] if 0 <= corr_idx < len(opts) else ""

        s_head = Table(
            [[_QBadge(idx), Paragraph(f"<b>{escape(qt.upper())}</b>", chip_style)]],
            colWidths=[10 * mm, usable_w - 10 * mm],
        )
        s_head.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (1, 0), (1, 0), qt_bg),
            ("LEFTPADDING", (0, 0), (0, 0), 0),
            ("LEFTPADDING", (1, 0), (1, 0), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ]))

        ans_bar = Table(
            [[Paragraph(f"<b>CORRECT ANSWER:  ({escape(corr)})</b>  {_esc_para(corr_txt)}", styles["SolAns"])]],
            colWidths=[usable_w],
        )
        ans_bar.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), GREEN_BG),
            ("LINEBEFORE", (0, 0), (0, 0), 3, GREEN_INK),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))

        sec_rows: list[Any] = [
            s_head,
            Spacer(1, 1.5 * mm),
            Paragraph(_esc_para(str(item.get("question") or "")), styles["QStem"]),
            Spacer(1, 1.5 * mm),
            ans_bar,
            Spacer(1, 1.5 * mm),
        ]

        for lbl, body in _parse_explanation_sections(str(item.get("explanation") or "")):
            bg = PALE
            bar_col = NAVY_SOFT
            if "WRONG" in lbl:
                bg, bar_col = RED_BG, RED_INK
            elif "REMEMBER" in lbl or "TIP" in lbl:
                bg, bar_col = BLUE_BG, BLUE_INK
            elif "CORRECT" in lbl or "ANSWER" in lbl:
                bg, bar_col = GREEN_BG, GREEN_INK

            box = Table(
                [[Paragraph(f"<b><font size='7.2' color='#1E3156'>{escape(lbl)}</font></b><br/>{_esc_para(body)}", styles["SolBody"])]],
                colWidths=[usable_w],
            )
            box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("LINEBEFORE", (0, 0), (0, 0), 2.5, bar_col),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]))
            sec_rows.extend([box, Spacer(1, 1.2 * mm)])

        sec_rows.append(Spacer(1, 3 * mm))
        # Use KeepTogether only if compact so ultra-long explanations never cause ReportLab LayoutError
        if len(str(item.get("explanation") or "")) < 1100:
            story.append(KeepTogether(sec_rows))
        else:
            story.extend(sec_rows)

    # ==========================================================================
    # SECTION 05: WEAK-SPOT FINDER
    # ==========================================================================
    story.append(PageBreak())
    story.extend(
        _section_header(
            "05",
            "WEAK-SPOT FINDER",
            "Got a question wrong? Find its number below and revise that pattern first.",
            styles,
        )
    )
    ws_rows = [[
        Paragraph("<b><font color='#FFFFFF' size='8'>QUESTION TYPE</font></b>", styles["TinyC"]),
        Paragraph("<b><font color='#FFFFFF' size='8'>QUESTIONS</font></b>", ParagraphStyle("Wsh", parent=styles["TinyC"], alignment=TA_LEFT)),
    ]]
    for qt_name, qnums in active_qtypes:
        qlist = ", ".join(f"Q{n}" for n in qnums)
        ws_rows.append([
            Paragraph(f"<b>{escape(qt_name)}</b> ({len(qnums)})", styles["BodyBold"]),
            Paragraph(escape(qlist), styles["BodyMuted"]),
        ])
    ws_t = Table(ws_rows, colWidths=[48 * mm, usable_w - 48 * mm])
    ws_t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PALE]),
        ("BOX", (0, 0), (-1, -1), 0.7, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.extend([ws_t, Spacer(1, 8 * mm)])

    end_card = Table(
        [[Paragraph(
            "<b>Aaj ke galat answers hi kal ke pakke marks hain. Revise, retry, repeat!</b><br/>"
            "<font size='8' color='#64748B'>Presented by <b>ELISHA</b>  ·  Attempt · Analyse · Improve</font>",
            ParagraphStyle("EndC", parent=styles["BodyN"], alignment=TA_CENTER, leading=15),
        )]],
        colWidths=[usable_w],
    )
    end_card.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
        ("BOX", (0, 0), (-1, -1), 0.8, GOLD),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(end_card)

    doc.build(story, onFirstPage=_draw_cover_page, canvasmaker=_canvas_factory)
    gc.collect()
    return path

# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v32.0 — Curated Practice Booklet PDF (Cover, Syllabus, Blueprint, Question Paper, Scorecard/Mistake Log, OMR Bubbles, Solutions, Weak-Spot Finder) + Protected Telegram DM."""
from __future__ import annotations

from datetime import datetime
import json
import math
import logging
import os
from pathlib import Path
import re
import secrets
import time
from typing import Any
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

_PDF_UNICODE_MAP: dict[str, str] = {
    "⁰": "^0", "¹": "^1", "²": "^2", "³": "^3", "⁴": "^4",
    "⁵": "^5", "⁶": "^6", "⁷": "^7", "⁸": "^8", "⁹": "^9",
    "⁺": "^+", "⁻": "^-", "⁼": "^=", "⁽": "^(", "⁾": "^)",
    "ⁿ": "^n", "ⁱ": "^i", "ʲ": "^j", "ᵏ": "^k",
    "₀": "_0", "₁": "_1", "₂": "_2", "₃": "_3", "₄": "_4",
    "₅": "_5", "₆": "_6", "₇": "_7", "₈": "_8", "₉": "_9",
    "₊": "_+", "₋": "_-", "₌": "_=", "₍": "_(", "₎": "_)",
    "√": "sqrt", "π": "pi", "θ": "theta", "α": "alpha", "β": "beta",
    "γ": "gamma", "δ": "delta", "Δ": "Delta", "λ": "lambda", "μ": "mu",
    "σ": "sigma", "ω": "omega", "Ω": "Ohm", "φ": "phi", "Φ": "Phi",
    "ε": "epsilon", "ρ": "rho", "τ": "tau", "η": "eta", "ν": "nu",
    "⊂": " subset ", "⊆": " subseteq ", "⊃": " supset ", "⊇": " supseteq ",
    "∈": " in ", "∉": " not-in ", "∪": " U ", "∩": " intersect ", "∅": " empty-set ",
    "⇒": " => ", "⇔": " <=> ", "→": " -> ", "←": " <- ", "⇌": " <=> ",
    "≠": " != ", "≤": " <= ", "≥": " >= ", "≈": " ~= ", "≡": " === ", "∝": " prop ",
    "±": "+/-", "×": " x ", "·": ".", "÷": "/", "∞": "infinity", "°": " deg",
    "∫": "Integral ", "∑": "Sum ", "∂": "d", "∀": "for-all ", "∃": "exists ",
    "ℝ": "R", "ℕ": "N", "ℤ": "Z", "ℚ": "Q", "ℂ": "C",
    "₹": "Rs.", "−": "-", "–": "-", "—": "-", "…": "...",
    "“": '"', "”": '"', "‘": "'", "’": "'", "•": "-", "✦": "*", "✨": "",
    "✅": "[OK]", "❌": "[X]", "⚪": "[-]", "📐": "", "⚡": "", "🌿": "", "🫀": "", "⚗️": "",
    "𝓜": "M", "𝓾": "u", "𝓼": "s", "𝓪": "a", "𝓭": "d", "𝓲": "i", "𝓴": "k",
}


def pdf_safe_text(text: Any) -> str:
    s = str(text or "")
    # Clean raw LaTeX first if present
    try:
        from app.services import ai_smart_guard_v27 as sg
        s = sg.clean_math_latex(s)
    except Exception:
        pass
    for k, v in _PDF_UNICODE_MAP.items():
        if k in s:
            s = s.replace(k, v)
    s = s.encode("ascii", "ignore").decode("ascii")
    s = "\n".join(re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in s.splitlines())
    return s.strip()


def _pdf_esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_lines(text: str, max_chars: int = 84) -> list[str]:
    out: list[str] = []
    for raw_para in pdf_safe_text(text).splitlines():
        para = raw_para.strip()
        if not para:
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            if not cur:
                cur = w
            elif len(cur) + 1 + len(w) <= max_chars:
                cur += " " + w
            else:
                out.append(cur)
                cur = w
        if cur:
            out.append(cur)
    return out or [""]


# ==============================================================================
# 1) SMART QUESTION CLASSIFIER & STRUCTURAL PARSER (Statement / Assertion-Reason / Column I-II)
# ==============================================================================
_CLOSING_PROMPT_RE = re.compile(
    r"(Choose\s+the\s+correct[\s\S]*$|Select\s+the\s+correct[\s\S]*$|Which\s+(?:of\s+the\s+above|statement|option)[\s\S]*$|How\s+many\s+of\s+the\s+above[\s\S]*$|In\s+the\s+light\s+of\s+the\s+above[\s\S]*$)",
    re.I,
)


def classify_question_type(text: str) -> str:
    s = str(text or "")
    low = s.lower()
    if re.search(r"\b(?:assertion|statement)\s*(?:\(a\))?\s*[:\-]", low) and re.search(r"\breason\s*(?:\(r\))?\s*[:\-]", low):
        return "Assertion Reason"
    if (
        (re.search(r"\b(?:column|list)\s*[-\s]*(?:i|1)\b", low) and re.search(r"\b(?:column|list)\s*[-\s]*(?:ii|2)\b", low))
        or (re.search(r"\bmatch\b", low) and re.search(r"(?:^|[\s|])1\.\s+", s) and re.search(r"(?:^|[\s|])A\.\s+", s))
    ):
        return "Match the Column"
    if re.search(r"\bstatement\s*[-\s]*(?:i|1)\s*[:\-]", low) and re.search(r"\bstatement\s*[-\s]*(?:ii|2)\s*[:\-]", low):
        return "Statement Based"
    if re.search(r"(?:^|\n)\s*I\.\s+.+(?:\n|\s+)II\.\s+", s):
        return "Statement Based"
    if re.search(r"\b(incorrect|not\s+true|not\s+correct|except|false\s+statement|wrong\s+statement|is\s+not\s+a)\b", low):
        return "Incorrect / Except"
    if re.search(r"\b(calculate|find\s+the\s+value|magnitude|percentage\s+error|how\s+much|velocity|radius|distance|mass\s+of)\b", low) and re.search(r"\d", low):
        return "Numerical"
    return "Concept Direct"


def _split_closing_prompt(body: str) -> tuple[str, str]:
    m = _CLOSING_PROMPT_RE.search(body)
    if m and m.start() > 10:
        return body[: m.start()].strip(), m.group(1).strip()
    return body.strip(), ""


_PDF_SERIES = (
    ("num",    (("1.", r"(?:^|[\s|;:])(\(1\)|1[.)])\s+"), ("2.", r"(?:^|[\s|;:])(\(2\)|2[.)])\s+"), ("3.", r"(?:^|[\s|;:])(\(3\)|3[.)])\s+"), ("4.", r"(?:^|[\s|;:])(\(4\)|4[.)])\s+"), ("5.", r"(?:^|[\s|;:])(\(5\)|5[.)])\s+"))),
    ("alpha",  (("A.", r"(?:^|[\s|;:])(\(A\)|A[.)])\s+"), ("B.", r"(?:^|[\s|;:])(\(B\)|B[.)])\s+"), ("C.", r"(?:^|[\s|;:])(\(C\)|C[.)])\s+"), ("D.", r"(?:^|[\s|;:])(\(D\)|D[.)])\s+"), ("E.", r"(?:^|[\s|;:])(\(E\)|E[.)])\s+"))),
    ("lalpha", (("a.", r"(?:^|[\s|;:])(\(a\)|a[.)])\s+"), ("b.", r"(?:^|[\s|;:])(\(b\)|b[.)])\s+"), ("c.", r"(?:^|[\s|;:])(\(c\)|c[.)])\s+"), ("d.", r"(?:^|[\s|;:])(\(d\)|d[.)])\s+"), ("e.", r"(?:^|[\s|;:])(\(e\)|e[.)])\s+"))),
    ("roman",  (("i.", r"(?:^|[\s|;:])(\(i\)|i[.)])\s+"), ("ii.", r"(?:^|[\s|;:])(\(ii\)|ii[.)])\s+"), ("iii.", r"(?:^|[\s|;:])(\(iii\)|iii[.)])\s+"), ("iv.", r"(?:^|[\s|;:])(\(iv\)|iv[.)])\s+"), ("v.", r"(?:^|[\s|;:])(\(v\)|v[.)])\s+"))),
    ("Uroman", (("I.", r"(?:^|[\s|;:])(\(I\)|I[.)])\s+"), ("II.", r"(?:^|[\s|;:])(\(II\)|II[.)])\s+"), ("III.", r"(?:^|[\s|;:])(\(III\)|III[.)])\s+"), ("IV.", r"(?:^|[\s|;:])(\(IV\)|IV[.)])\s+"), ("V.", r"(?:^|[\s|;:])(\(V\)|V[.)])\s+"))),
)


def _find_seq_hits_pdf(text: str, pats: tuple[tuple[str, str], ...], start_pos: int = 0) -> list[tuple[str, int, int]] | None:
    p0 = re.compile(pats[0][1])
    for m0 in p0.finditer(text, start_pos):
        hits = [(pats[0][0], m0.start(1), m0.end())]
        cursor = m0.end()
        for disp, pat in pats[1:]:
            pm = re.compile(pat).search(text, cursor)
            if not pm:
                break
            hits.append((disp, pm.start(1), pm.end()))
            cursor = pm.end()
        if len(hits) >= 2:
            return hits
    return None


def _extract_seq_pdf(text: str, hits: list[tuple[str, int, int]], end_lim: int) -> list[str]:
    out = []
    for i, (disp, _s, e) in enumerate(hits):
        lim = hits[i + 1][1] if i + 1 < len(hits) else end_lim
        val = text[e:lim].strip(" \t\r\n|;:")
        if val:
            out.append(f"{disp} {val}")
    return out


def parse_structured_question(raw_text: str) -> dict[str, Any]:
    text = pdf_safe_text(raw_text)

    # 1) Assertion / Statement + Reason
    m_ar = re.match(
        r"^([\s\S]*?)\b(Assertion(?:\s*\(A\))?|Statement(?:\s*\(A\))?)\s*[:\-]\s*([\s\S]+?)\b(Reason(?:\s*\(R\))?)\s*[:\-]\s*([\s\S]+)$",
        text,
        re.I,
    )
    if m_ar:
        is_as = m_ar.group(2).lower().startswith("assertion")
        lbl1 = "ASSERTION (A)" if is_as else "STATEMENT"
        lbl2 = "REASON (R)" if (is_as or "(r)" in m_ar.group(4).lower()) else "REASON"
        r_txt, closing = _split_closing_prompt(m_ar.group(5).strip())
        return {"kind": "assertion_reason", "intro": m_ar.group(1).strip(), "pairs": [(lbl1, m_ar.group(3).strip()), (lbl2, r_txt)], "closing": closing}

    # 2) Statement I / II / III / IV
    st_matches = list(re.finditer(r"\bStatement\s*[-\s]*(IV|III|II|I|1|2|3|4)\s*[:\-]\s*", text, re.I))
    if len(st_matches) >= 2:
        intro = text[: st_matches[0].start()].strip()
        pairs: list[tuple[str, str]] = []
        closing = ""
        roman_map = {"1": "I", "2": "II", "3": "III", "4": "IV", "I": "I", "II": "II", "III": "III", "IV": "IV"}
        for idx, m in enumerate(st_matches):
            lbl = f"STATEMENT {roman_map.get(m.group(1).upper(), m.group(1).upper())}"
            end = st_matches[idx + 1].start() if idx + 1 < len(st_matches) else len(text)
            chunk = text[m.end() : end].strip()
            if idx == len(st_matches) - 1:
                chunk, closing = _split_closing_prompt(chunk)
            pairs.append((lbl, chunk))
        return {"kind": "statement", "intro": intro, "pairs": pairs, "closing": closing}

    # 3) Explicit Column-I / Column-II (last valid pair!)
    c1_all = list(re.finditer(r"\b(Column|List)\s*[-\s]*(I|1)\b\s*[:\-]?", text, re.I))
    c2_all = list(re.finditer(r"\b(Column|List)\s*[-\s]*(II|2)\b\s*[:\-]?", text, re.I))
    for m1 in reversed(c1_all):
        for m2 in reversed(c2_all):
            if m2.start() <= m1.end():
                continue
            intro = text[: m1.start()].strip()
            between = text[m1.end() : m2.start()].strip()
            after_body, closing = _split_closing_prompt(text[m2.end() :].strip())
            l_items, r_items = [], []
            for _, sp in _PDF_SERIES:
                lh = _find_seq_hits_pdf(between, sp, 0)
                if lh and len(lh) >= 2:
                    l_items = _extract_seq_pdf(between, lh, len(between))
                    break
            for _, sp in _PDF_SERIES:
                rh = _find_seq_hits_pdf(after_body, sp, 0)
                if rh and len(rh) >= 2:
                    r_items = _extract_seq_pdf(after_body, rh, len(after_body))
                    break
            if len(l_items) >= 2 and len(r_items) >= 2:
                n = max(len(l_items), len(r_items))
                rows = [(l_items[i] if i < len(l_items) else "", r_items[i] if i < len(r_items) else "") for i in range(n)]
                w = m1.group(1).upper()
                return {"kind": "match_column", "intro": intro, "col1_title": f"{w} I", "col2_title": f"{w} II", "rows": rows, "closing": closing}

    # 4) Headerless Inline 2-Column Match (1. ... 2. ... 3. ... [|] A. ... B. ... C. ...)
    for l_name, l_pats in _PDF_SERIES:
        lh = _find_seq_hits_pdf(text, l_pats, 0)
        if not lh or len(lh) < 2:
            continue
        for r_name, r_pats in _PDF_SERIES:
            if r_name == l_name:
                continue
            rh = _find_seq_hits_pdf(text, r_pats, lh[-1][2])
            if not rh or len(rh) < 2 or abs(len(lh) - len(rh)) > 2:
                continue
            intro = text[: lh[0][1]].strip()
            if not (re.search(r"\bmatch\b", intro, re.I) or "|" in text[lh[-1][2] : rh[0][1]] or (len(lh) >= 3 and len(rh) >= 3)):
                continue
            l_items = _extract_seq_pdf(text, lh, rh[0][1])
            r_start = rh[0][1]
            r_tail, closing = _split_closing_prompt(text[r_start:])
            rh_rel = [(d, s - r_start, e - r_start) for (d, s, e) in rh if (s - r_start) < len(r_tail)]
            r_items = _extract_seq_pdf(r_tail, rh_rel, len(r_tail))
            if len(l_items) >= 2 and len(r_items) >= 2:
                n = max(len(l_items), len(r_items))
                rows = [(l_items[i] if i < len(l_items) else "", r_items[i] if i < len(r_items) else "") for i in range(n)]
                return {"kind": "match_column", "intro": intro, "col1_title": "COLUMN I", "col2_title": "COLUMN II", "rows": rows, "closing": closing}

    return {"kind": "plain", "text": text}


# ==============================================================================
# 2) CURATED PRACTICE BOOKLET PDF BUILDER (Pure-Python ISO-32000 PDF 1.4!)
# ==============================================================================
def _svg_circle_pdf_path(cx: float, cy: float, r: float) -> str:
    """Cubic Bezier circle approximation for crisp OMR bubbles in native PDF vector graphics."""
    k = 0.55228475 * r
    return (
        f"{cx + r:.2f} {cy:.2f} m "
        f"{cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} c "
        f"{cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} c "
        f"{cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} c "
        f"{cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {cx + r:.2f} {cy:.2f} c"
    )


def _rounded_rect_pdf(x: float, y: float, w: float, h: float, r: float) -> str:
    r = min(r, w / 2.0, h / 2.0)
    k = 0.55228475 * r
    return (
        f"{x + r:.2f} {y:.2f} m "
        f"{x + w - r:.2f} {y:.2f} l "
        f"{x + w - r + k:.2f} {y:.2f} {x + w:.2f} {y + r - k:.2f} {x + w:.2f} {y + r:.2f} c "
        f"{x + w:.2f} {y + h - r:.2f} l "
        f"{x + w:.2f} {y + h - r + k:.2f} {x + w - r + k:.2f} {y + h:.2f} {x + w - r:.2f} {y + h:.2f} c "
        f"{x + r:.2f} {y + h:.2f} l "
        f"{x + r - k:.2f} {y + h:.2f} {x:.2f} {y + h - r + k:.2f} {x:.2f} {y + h - r:.2f} c "
        f"{x:.2f} {y + r:.2f} l "
        f"{x:.2f} {y + r - k:.2f} {x + r - k:.2f} {y:.2f} {x + r:.2f} {y:.2f} c"
    )


def build_practice_report_pdf_bytes(
    *,
    student_name: str,
    title: str,
    exam_track: str,
    score: int,
    max_score: int,
    correct: int,
    wrong: int,
    skipped: int,
    accuracy_pct: float,
    time_taken_str: str,
    items: list[dict[str, Any]],
) -> bytes:
    """Build complete multi-section curated Practice Booklet PDF matching 5_6086782163892577219.pdf!"""
    now_date = datetime.now(IST).strftime("%d %b %Y")
    safe_name = pdf_safe_text(student_name) or "Scholar"
    safe_title = pdf_safe_text(title) or "Practice Set"
    safe_track = pdf_safe_text(exam_track).upper() or "NEET"

    # Analyze syllabus & question types across all items
    subj_chapters: dict[str, list[str]] = {}
    qtype_groups: dict[str, list[int]] = {}
    parsed_items: list[dict[str, Any]] = []

    for idx, it in enumerate(items[:180], start=1):
        subj = pdf_safe_text(it.get("subject") or "General") or "General"
        ch = pdf_safe_text(it.get("chapter") or "Mixed Practice") or "Mixed Practice"
        subj_chapters.setdefault(subj, [])
        if ch not in subj_chapters[subj]:
            subj_chapters[subj].append(ch)

        q_raw = str(it.get("text") or "")
        qtype = classify_question_type(q_raw)
        qtype_groups.setdefault(qtype, []).append(idx)
        parsed_q = parse_structured_question(q_raw)

        # Extract correct option letter (A/B/C/D)
        cor_lbl = pdf_safe_text(it.get("correct_label") or "")
        m_let = re.search(r"\(?([A-D])\)?", cor_lbl)
        cor_letter = m_let.group(1) if m_let else "A"

        parsed_items.append({
            "num": idx,
            "subject": subj,
            "chapter": ch,
            "qtype": qtype,
            "parsed": parsed_q,
            "options": [pdf_safe_text(o) for o in (it.get("options") or [])],
            "selected_label": pdf_safe_text(it.get("selected_label") or "Skipped"),
            "correct_label": cor_lbl,
            "correct_letter": cor_letter,
            "status": pdf_safe_text(it.get("status") or "skipped").upper(),
            "explanation": pdf_safe_text(it.get("explanation") or ""),
        })

    tot_q = len(parsed_items)
    tot_ch = sum(len(v) for v in subj_chapters.values())
    tot_subjs = len(subj_chapters)
    subj_banner = next(iter(subj_chapters.keys())).upper() if tot_subjs == 1 else f"ALL SUBJECTS ({tot_subjs})"
    qtypes_cnt = len(qtype_groups)

    page_w, page_h = 595.0, 842.0
    mx = 42.0
    content_w = page_w - 2 * mx
    bottom_y = 54.0

    # Colour palette (Editorial Maroon + Royal Indigo + Amber + Emerald — crisp print/mobile contrast!)
    COL_MAROON = (0.52, 0.11, 0.14)
    COL_INDIGO = (0.29, 0.27, 0.84)
    COL_AMBER  = (0.82, 0.48, 0.04)
    COL_TEAL   = (0.04, 0.52, 0.62)
    COL_PURPLE = (0.54, 0.20, 0.78)
    COL_GREEN  = (0.04, 0.55, 0.34)
    COL_INK    = (0.10, 0.13, 0.20)
    COL_MUTED  = (0.42, 0.47, 0.56)

    pages: list[list[str]] = []
    cur: list[str] = []
    y = 780.0

    def _start_page(running_header: bool = True) -> None:
        nonlocal cur, y
        if cur:
            pages.append(cur)
        cur = []
        if running_header:
            cur.append("0.96 0.97 0.99 rg 0 806 595 36 re f")
            cur.append("0.52 0.11 0.14 rg 0 804 595 2.2 re f")
            cur.append(f"BT /F2 9.5 Tf 0.52 0.11 0.14 rg {mx} 820 Td ({_pdf_esc('ELISHA ACADEMY')}) Tj ET")
            cur.append(f"BT /F1 9.0 Tf 0.40 0.45 0.54 rg 280 820 Td ({_pdf_esc(safe_title[:46])}) Tj ET")
            y = 782.0
        else:
            y = 800.0

    def _ensure(need: float) -> None:
        if y - need < bottom_y:
            _start_page(running_header=True)

    def _txt(x: float, yy: float, text: str, font: str = "F1", size: float = 10.0, rgb: tuple[float, float, float] = COL_INK) -> None:
        r, g, b = rgb
        cur.append(f"BT /{font} {size:.1f} Tf {r:.2f} {g:.2f} {b:.2f} rg {x:.1f} {yy:.1f} Td ({_pdf_esc(text)}) Tj ET")

    def _pill(x: float, yy: float, label: str, bg: tuple[float, float, float], fg: tuple[float, float, float] = (1, 1, 1), size: float = 7.8) -> float:
        pw = max(36.0, len(label) * (size * 0.62) + 14.0)
        ph = size + 7.0
        r, g, b = bg
        cur.append(f"{r:.2f} {g:.2f} {b:.2f} rg {_rounded_rect_pdf(x, yy - 3.5, pw, ph, ph / 2.0)} f")
        _txt(x + 7.0, yy + 0.5, label, font="F2", size=size, rgb=fg)
        return pw

    def _section_banner(sec_num: str, heading: str, sub: str) -> None:
        nonlocal y
        _ensure(52)
        cur.append(f"0.52 0.11 0.14 rg {_rounded_rect_pdf(mx, y - 24, 34, 24, 6)} f")
        _txt(mx + 9, y - 16, sec_num, font="F2", size=12, rgb=(1, 1, 1))
        _txt(mx + 44, y - 11, heading, font="F2", size=14.5, rgb=COL_INK)
        _txt(mx + 44, y - 24, sub[:86], font="F1", size=9.0, rgb=COL_MUTED)
        cur.append(f"0.86 0.89 0.94 RG 0.8 w {mx} {y - 31:.1f} m {page_w - mx} {y - 31:.1f} l S")
        y -= 44

    def _draw_structured_question_body(parsed: dict[str, Any], indent_x: float = mx) -> None:
        """Render Statement I/II/III pills, Assertion/Reason pills, or 2-column Side-by-Side Column I | Column II table!"""
        nonlocal y
        kind = parsed["kind"]

        if kind in ("statement", "assertion_reason"):
            if parsed.get("intro"):
                for ln in _wrap_lines(parsed["intro"], 84):
                    _ensure(14)
                    _txt(indent_x, y, ln, font="F2", size=9.8, rgb=COL_INK)
                    y -= 13.5
                y -= 2

            pill_palette = [COL_INDIGO, COL_AMBER, COL_TEAL, COL_PURPLE]
            for pi, (lbl, body_txt) in enumerate(parsed.get("pairs") or []):
                bg = pill_palette[pi % len(pill_palette)]
                # Wrap body cleanly on separate line right alongside/under colored pill!
                b_lines = _wrap_lines(body_txt, 66)
                _ensure(max(18, len(b_lines) * 13.5 + 8))
                pw = _pill(indent_x, y, lbl, bg=bg, fg=(1, 1, 1), size=7.6)
                tx = indent_x + pw + 8
                for li, bln in enumerate(b_lines):
                    if li > 0:
                        _ensure(14)
                    _txt(tx if li == 0 else indent_x + 8, y, bln, font="F1", size=9.7, rgb=COL_INK)
                    y -= 13.5
                y -= 3

            if parsed.get("closing"):
                for ln in _wrap_lines(parsed["closing"], 84):
                    _ensure(14)
                    _txt(indent_x, y, ln, font="F2", size=9.5, rgb=COL_MUTED)
                    y -= 13.0
            return

        if kind == "match_column":
            if parsed.get("intro"):
                for ln in _wrap_lines(parsed["intro"], 84):
                    _ensure(14)
                    _txt(indent_x, y, ln, font="F2", size=9.8, rgb=COL_INK)
                    y -= 13.5
                y -= 3

            tbl_w = page_w - mx - indent_x
            half_w = tbl_w / 2.0
            rows = parsed.get("rows") or []

            # Table Header Row: COLUMN I (Left) | COLUMN II (Right)
            _ensure(26)
            cur.append(f"0.29 0.27 0.84 rg {indent_x:.1f} {y - 16:.1f} {half_w:.1f} 19 re f")
            cur.append(f"0.82 0.48 0.04 rg {indent_x + half_w:.1f} {y - 16:.1f} {half_w:.1f} 19 re f")
            _txt(indent_x + 8, y - 10, parsed.get("col1_title", "COLUMN I"), font="F2", size=8.8, rgb=(1, 1, 1))
            _txt(indent_x + half_w + 8, y - 10, parsed.get("col2_title", "COLUMN II"), font="F2", size=8.8, rgb=(1, 1, 1))
            y -= 16

            # Side-by-side data rows
            for ri, (l_cell, r_cell) in enumerate(rows):
                l_lines = _wrap_lines(l_cell, 36)
                r_lines = _wrap_lines(r_cell, 36)
                n_ln = max(len(l_lines), len(r_lines), 1)
                row_h = n_ln * 12.2 + 8.0
                _ensure(row_h + 4)

                if ri % 2 == 1:
                    cur.append(f"0.96 0.97 0.99 rg {indent_x:.1f} {y - row_h:.1f} {tbl_w:.1f} {row_h:.1f} re f")
                cur.append(f"0.80 0.84 0.90 RG 0.6 w {indent_x:.1f} {y - row_h:.1f} {tbl_w:.1f} {row_h:.1f} re S")
                cur.append(f"0.80 0.84 0.90 RG 0.6 w {indent_x + half_w:.1f} {y:.1f} m {indent_x + half_w:.1f} {y - row_h:.1f} l S")

                for li, ll in enumerate(l_lines):
                    _txt(indent_x + 7, y - 12 - li * 12.0, ll, font="F1", size=9.0, rgb=COL_INK)
                for li, rl in enumerate(r_lines):
                    _txt(indent_x + half_w + 7, y - 12 - li * 12.0, rl, font="F1", size=9.0, rgb=COL_INK)
                y -= row_h

            y -= 6
            if parsed.get("closing"):
                for ln in _wrap_lines(parsed["closing"], 84):
                    _ensure(14)
                    _txt(indent_x, y, ln, font="F2", size=9.4, rgb=COL_MUTED)
                    y -= 13.0
            return

        # Plain question (also neatly splits Roman numerals I. / II. / III. onto separate lines!)
        plain = re.sub(r"(?<!\n)\s+(?=(?:I|II|III|IV)\.\s+)", "\n", parsed.get("text") or "")
        for ln in _wrap_lines(plain, 84):
            _ensure(14)
            _txt(indent_x, y, ln, font="F2", size=9.9, rgb=COL_INK)
            y -= 13.6

    # ==========================================================================
    # PAGE 1: COVER PAGE (Matching 5_6086782163892577219.pdf Page 1!)
    # ==========================================================================
    _start_page(running_header=False)
    cur.append("0.52 0.11 0.14 rg 0 718 595 124 re f")
    cur.append("0.82 0.48 0.04 rg 0 713 595 5 re f")
    _txt(mx, 792, "ELISHA ACADEMY", font="F2", size=24, rgb=(1, 1, 1))
    _txt(mx, 768, "CURATED PRACTICE PAPER  |  SCHOLAR'S KINGDOM EDITION", font="F2", size=10, rgb=(0.98, 0.88, 0.85))
    _txt(mx, 744, f"Candidate: {safe_name}   |   Date: {now_date}", font="F1", size=10.5, rgb=(1, 1, 1))

    # Subject & Exam track pills
    pw1 = _pill(mx, 672, subj_banner, bg=COL_INDIGO, size=9.0)
    _pill(mx + pw1 + 10, 672, safe_track, bg=COL_MAROON, size=9.0)

    _txt(mx, 622, "PRACTICE SET", font="F2", size=14, rgb=COL_MAROON)
    title_lines = _wrap_lines(safe_title, 34)[:2]
    ty = 584
    for tl in title_lines:
        _txt(mx, ty, tl, font="F2", size=24, rgb=COL_INK)
        ty -= 30

    _txt(mx, ty - 6, f"Syllabus covered: see page 2  ({tot_ch} chapter(s) across {tot_subjs} subject(s))", font="F1", size=10.5, rgb=COL_MUTED)
    _txt(mx, ty - 28, "Attempt   .   Analyse   .   Improve", font="F2", size=12, rgb=COL_INDIGO)

    # 4 Cover KPI Cards
    kpi_y = 418
    card_w = (content_w - 30) / 4.0
    kpis = [
        (str(tot_q), "QUESTIONS", COL_INDIGO),
        (str(max_score), "MAX MARKS", COL_MAROON),
        (f"~{max(5, tot_q)}", "MIN TARGET", COL_TEAL),
        (str(qtypes_cnt), "Q-TYPES", COL_AMBER),
    ]
    for ki, (val, lbl, col) in enumerate(kpis):
        kx = mx + ki * (card_w + 10)
        cur.append(f"0.96 0.97 0.99 rg {_rounded_rect_pdf(kx, kpi_y, card_w, 72, 10)} f")
        cur.append(f"0.84 0.87 0.93 RG 0.8 w {_rounded_rect_pdf(kx, kpi_y, card_w, 72, 10)} S")
        _txt(kx + 14, kpi_y + 38, val, font="F2", size=22, rgb=col)
        _txt(kx + 14, kpi_y + 16, lbl, font="F2", size=8.2, rgb=COL_MUTED)

    # Student Performance Box on Cover
    cur.append(f"0.93 0.98 0.96 rg {_rounded_rect_pdf(mx, 316, content_w, 68, 12)} f")
    cur.append(f"0.04 0.55 0.34 RG 0.9 w {_rounded_rect_pdf(mx, 316, content_w, 68, 12)} S")
    sc_sign = f"+{score}" if score > 0 else str(score)
    _txt(mx + 16, 356, f"YOUR ATTEMPT SUMMARY:  {sc_sign} / {max_score} Marks  ({accuracy_pct:.1f}% Accuracy)", font="F2", size=12.5, rgb=COL_GREEN)
    _txt(mx + 16, 334, f"Correct: {correct}   |   Wrong: {wrong}   |   Skipped: {skipped}   |   Time Taken: {time_taken_str}", font="F1", size=10.2, rgb=COL_INK)

    # Gratitude Footer on Cover
    cur.append(f"0.96 0.95 0.98 rg {_rounded_rect_pdf(mx, 108, content_w, 86, 12)} f")
    _txt(mx + 18, 166, "PRESENTED WITH GRATITUDE BY", font="F2", size=8.5, rgb=COL_MUTED)
    _txt(mx + 18, 144, "MUSADDIK  (ELISHA ACADEMY)", font="F2", size=14.5, rgb=COL_MAROON)
    _txt(mx + 18, 124, "A curated gift of learning for every student of ELISHA ACADEMY.", font="F1", size=9.6, rgb=COL_INK)
    _txt(mx, 78, "AI-assisted question bank. Verify against NCERT before relying on it for the exam.", font="F1", size=8.5, rgb=COL_MUTED)

    # ==========================================================================
    # PAGE 2: 00 SYLLABUS
    # ==========================================================================
    _start_page(running_header=True)
    _section_banner("00", "SYLLABUS", f"{tot_ch} chapter(s)  |  {tot_subjs} subject(s)")
    for subj, ch_list in subj_chapters.items():
        _ensure(32)
        _pill(mx, y, subj.upper(), bg=COL_INDIGO, size=8.5)
        y -= 20
        for ci, ch in enumerate(ch_list, start=1):
            _ensure(18)
            _txt(mx + 10, y, f"{ci:02d}   {ch}", font="F1", size=10.5, rgb=COL_INK)
            y -= 16
        y -= 8

    # ==========================================================================
    # PAGE 3: READ THIS FIRST + MARKING SCHEME + QUESTION TYPE BREAKDOWN
    # ==========================================================================
    _start_page(running_header=True)
    _txt(mx, y, "READ THIS FIRST", font="F2", size=18, rgb=COL_MAROON)
    _txt(mx, y - 16, "Two minutes now saves marks later. Attempt in one sitting with your notes shut.", font="F1", size=9.8, rgb=COL_MUTED)
    y -= 42

    # Marking Scheme 3 Boxes (+4, -1, 0)
    _txt(mx, y, f"MARKING SCHEME ({safe_track} PATTERN)", font="F2", size=9.5, rgb=COL_MUTED)
    y -= 12
    mw = (content_w - 20) / 3.0
    for mi, (val, lbl, bg, fg) in enumerate((
        ("+4", "CORRECT ANSWER", (0.91, 0.98, 0.94), COL_GREEN),
        ("-1", "WRONG ANSWER", (0.99, 0.93, 0.94), COL_MAROON),
        ("0", "SKIPPED", (0.95, 0.96, 0.98), COL_MUTED),
    )):
        bx = mx + mi * (mw + 10)
        cur.append(f"{bg[0]:.2f} {bg[1]:.2f} {bg[2]:.2f} rg {_rounded_rect_pdf(bx, y - 48, mw, 48, 8)} f")
        _txt(bx + 14, y - 24, val, font="F2", size=18, rgb=fg)
        _txt(bx + 14, y - 40, lbl, font="F2", size=8.0, rgb=COL_INK)
    y -= 68

    _txt(mx, y, "HOW TO USE THIS PAPER", font="F2", size=10.5, rgb=COL_INK)
    y -= 18
    steps = [
        ("1", "Go in order, with a timer.", "About one minute per question. Finish the paper in one sitting with your notes shut."),
        ("2", "Do not peek at the key.", "The OMR answer key and detailed solutions sit at the back of this booklet."),
        ("3", "Analyse, don't just score.", "Fill the scorecard and tag every miss as concept gap, silly slip, or guess."),
        ("4", "Use the weak-spot finder.", "See which question pattern (Statement, Assertion-Reason, Column Match) costs marks."),
        ("5", "Retry only the wrong ones after 2 days.", "A question you got right by luck is not a question you know."),
    ]
    for num, head, desc in steps:
        _ensure(34)
        cur.append(f"0.29 0.27 0.84 rg {_svg_circle_pdf_path(mx + 10, y + 2, 9)} f")
        _txt(mx + 7.2, y - 1.5, num, font="F2", size=9.5, rgb=(1, 1, 1))
        _txt(mx + 28, y + 3, head, font="F2", size=10.0, rgb=COL_INK)
        _txt(mx + 28, y - 10, desc, font="F1", size=9.0, rgb=COL_MUTED)
        y -= 30

    y -= 8
    _txt(mx, y, "WHAT'S IN THIS PAPER", font="F2", size=10.5, rgb=COL_INK)
    y -= 16
    for qt, qnums in sorted(qtype_groups.items(), key=lambda kv: -len(kv[1])):
        _ensure(18)
        cur.append(f"0.96 0.97 0.99 rg {_rounded_rect_pdf(mx, y - 4, content_w, 18, 4)} f")
        _txt(mx + 10, y + 1, qt, font="F2", size=9.5, rgb=COL_INK)
        _txt(page_w - mx - 46, y + 1, f"{len(qnums)} Qs", font="F2", size=9.5, rgb=COL_INDIGO)
        y -= 22

    y -= 12
    cur.append(f"0.98 0.95 0.95 rg {_rounded_rect_pdf(mx, y - 24, content_w, 30, 8)} f")
    _txt(mx + 14, y - 13, "Jo question aaj galat hua, wahi kal ke pakke marks hain.", font="F2", size=10.5, rgb=COL_MAROON)

    # ==========================================================================
    # SECTION 01: QUESTION PAPER (Statement / Assertion-Reason Pills + Side-by-Side Columns!)
    # ==========================================================================
    _start_page(running_header=True)
    _section_banner("01", "QUESTION PAPER", f"{tot_q} questions  |  {max_score} marks  |  Attempt in order")

    for it in parsed_items:
        _ensure(84)
        # Question Header Strip: Q# badge + Q-TYPE pill + +4/-1 tag
        cur.append(f"0.92 0.94 0.98 RG 0.6 w {mx} {y + 10:.1f} m {page_w - mx} {y + 10:.1f} l S")
        pw_num = _pill(mx, y - 6, f"Q{it['num']}", bg=COL_MAROON, size=8.2)
        qt_col = COL_INDIGO if "Statement" in it["qtype"] else (COL_AMBER if "Assertion" in it["qtype"] else (COL_TEAL if "Column" in it["qtype"] else COL_MUTED))
        _pill(mx + pw_num + 6, y - 6, it["qtype"].upper(), bg=qt_col, size=7.4)
        _txt(page_w - mx - 38, y - 5, "+4 / -1", font="F2", size=8.2, rgb=COL_MUTED)
        y -= 22

        _draw_structured_question_body(it["parsed"], indent_x=mx)
        y -= 2

        # Render 4 options cleanly (2x2 if short, else stacked)
        opts = it["options"]
        if opts:
            short_all = all(len(o) <= 34 for o in opts[:4])
            if short_all and len(opts) == 4:
                _ensure(32)
                _txt(mx + 6, y, f"(A) {opts[0]}", font="F1", size=9.4, rgb=COL_INK)
                _txt(mx + content_w / 2 + 6, y, f"(B) {opts[1]}", font="F1", size=9.4, rgb=COL_INK)
                y -= 14
                _txt(mx + 6, y, f"(C) {opts[2]}", font="F1", size=9.4, rgb=COL_INK)
                _txt(mx + content_w / 2 + 6, y, f"(D) {opts[3]}", font="F1", size=9.4, rgb=COL_INK)
                y -= 16
            else:
                for oi, opt in enumerate(opts[:4]):
                    for li, oln in enumerate(_wrap_lines(f"({'ABCD'[oi]}) {opt}", 82)):
                        _ensure(13)
                        _txt(mx + (6 if li == 0 else 22), y, oln, font="F1", size=9.3, rgb=COL_INK)
                        y -= 12.6
                y -= 4
        y -= 8

    # ==========================================================================
    # SECTION 02: SCORECARD & MISTAKE LOG
    # ==========================================================================
    _start_page(running_header=True)
    _section_banner("02", "SCORECARD & MISTAKE LOG", "Analyse every wrong or skipped question before reading solutions")

    # Scorecard Table (First attempt pre-filled + Retry row blank!)
    cols_x = [mx, mx + 125, mx + 190, mx + 255, mx + 315, mx + 375, mx + 445, page_w - mx]
    headers = ["ATTEMPT", "ATTEMPTED", "CORRECT", "WRONG", "SKIPPED", f"SCORE/{max_score}", "TIME"]
    cur.append(f"0.52 0.11 0.14 rg {mx} {y - 20:.1f} {content_w} 22 re f")
    for ci, h_lbl in enumerate(headers):
        _txt(cols_x[ci] + 5, y - 13, h_lbl, font="F2", size=7.6, rgb=(1, 1, 1))
    y -= 20

    sc_rows = [
        ("First attempt", str(correct + wrong), str(correct), str(wrong), str(skipped), str(score), time_taken_str),
        ("Retry (after 2 days)", "", "", "", "", "", ""),
    ]
    for r_vals in sc_rows:
        cur.append(f"0.82 0.85 0.91 RG 0.6 w {mx} {y - 24:.1f} {content_w} 24 re S")
        for ci, val in enumerate(r_vals):
            if ci > 0:
                cur.append(f"0.82 0.85 0.91 RG 0.5 w {cols_x[ci]} {y:.1f} m {cols_x[ci]} {y - 24:.1f} l S")
            _txt(cols_x[ci] + 6, y - 15, val, font="F2" if ci in (0, 5) else "F1", size=8.8, rgb=COL_INK)
        y -= 24

    y -= 14
    _txt(mx, y, "MISTAKE LOG (Tag every miss: Concept gap / Silly slip / Guessed)", font="F2", size=10.5, rgb=COL_INK)
    y -= 14
    cur.append(f"0.95 0.96 0.99 rg {mx} {y - 18:.1f} {content_w} 18 re f")
    _txt(mx + 6, y - 12, "Q NO.", font="F2", size=8.0, rgb=COL_MUTED)
    _txt(mx + 56, y - 12, "WHAT WENT WRONG?", font="F2", size=8.0, rgb=COL_MUTED)
    _txt(mx + 265, y - 12, "ONE-LINE FIX / CONCEPT TO REVISE", font="F2", size=8.0, rgb=COL_MUTED)
    y -= 18

    for _ in range(14):
        if y - 26 < bottom_y:
            break
        cur.append(f"0.85 0.88 0.93 RG 0.5 w {mx} {y - 26:.1f} {content_w} 26 re S")
        _txt(mx + 56, y - 16, "[ ] Concept gap   [ ] Silly slip   [ ] Guessed", font="F1", size=8.2, rgb=COL_MUTED)
        cur.append(f"0.85 0.88 0.93 RG 0.5 w {mx + 48} {y:.1f} m {mx + 48} {y - 26:.1f} l S")
        cur.append(f"0.85 0.88 0.93 RG 0.5 w {mx + 258} {y:.1f} m {mx + 258} {y - 26:.1f} l S")
        y -= 26

    # ==========================================================================
    # SECTION 03: VISUAL OMR ANSWER KEY (Filled Bubbles matching Page 10!)
    # ==========================================================================
    _start_page(running_header=True)
    _section_banner("03", "OMR ANSWER KEY", "Filled bubble = correct option. Check your attempt, then read the solutions.")

    # Draw 4-column OMR grid (5 questions per block column, 20 questions per horizontal tier!)
    block_w = (content_w - 24) / 4.0
    per_col = 5
    tier_size = per_col * 4

    for tier_start in range(0, tot_q, tier_size):
        tier_items = parsed_items[tier_start : tier_start + tier_size]
        rows_needed = min(per_col, max(1, math.ceil(len(tier_items) / 4.0)))
        tier_h = 22 + rows_needed * 24 + 14
        _ensure(tier_h)

        tier_top = y
        for col_i in range(4):
            col_slice = tier_items[col_i * per_col : (col_i + 1) * per_col]
            if not col_slice:
                continue
            bx = mx + col_i * (block_w + 8)
            # Maroon OMR Block Header
            cur.append(f"0.52 0.11 0.14 rg {_rounded_rect_pdf(bx, tier_top - 18, block_w, 18, 4)} f")
            _txt(bx + 7, tier_top - 12, "Q", font="F2", size=8.2, rgb=(1, 1, 1))
            for oi, let in enumerate("ABCD"):
                _txt(bx + 32 + oi * 22, tier_top - 12, let, font="F2", size=8.2, rgb=(1, 1, 1))

            ry = tier_top - 18
            for r_idx, it in enumerate(col_slice):
                if r_idx % 2 == 0:
                    cur.append(f"0.99 0.95 0.95 rg {bx:.1f} {ry - 22:.1f} {block_w:.1f} 22 re f")
                _txt(bx + 7, ry - 14, str(it["num"]), font="F2", size=8.8, rgb=COL_INK)
                for oi, let in enumerate("ABCD"):
                    cx = bx + 35.5 + oi * 22
                    cy = ry - 11.0
                    if let == it["correct_letter"]:
                        cur.append(f"0.52 0.11 0.14 rg {_svg_circle_pdf_path(cx, cy, 7.6)} f")
                        _txt(cx - 2.8, cy - 2.8, let, font="F2", size=7.8, rgb=(1, 1, 1))
                    else:
                        cur.append(f"0.78 0.80 0.86 RG 0.7 w {_svg_circle_pdf_path(cx, cy, 7.6)} S")
                        _txt(cx - 2.6, cy - 2.8, let, font="F1", size=7.4, rgb=(0.62, 0.65, 0.72))
                ry -= 22

        y = tier_top - tier_h

    # ==========================================================================
    # SECTION 04: DETAILED SOLUTIONS
    # ==========================================================================
    _start_page(running_header=True)
    _section_banner("04", "DETAILED SOLUTIONS", "Concept, why the right option is correct & step-by-step reasoning")

    for it in parsed_items:
        _ensure(92)
        cur.append(f"0.88 0.91 0.95 RG 0.6 w {mx} {y + 8:.1f} m {page_w - mx} {y + 8:.1f} l S")
        pw_n = _pill(mx, y - 6, f"Q{it['num']}", bg=COL_INDIGO, size=8.2)
        _pill(mx + pw_n + 6, y - 6, it["qtype"].upper(), bg=COL_MUTED, size=7.2)
        st_col = COL_GREEN if it["status"] in ("RIGHT", "CORRECT") else (COL_MAROON if it["status"] in ("WRONG", "INCORRECT") else COL_MUTED)
        _txt(page_w - mx - 135, y - 5, f"Your Attempt: {it['status']}", font="F2", size=8.2, rgb=st_col)
        y -= 22

        _draw_structured_question_body(it["parsed"], indent_x=mx)
        y -= 2

        # Correct Answer Highlight Banner
        _ensure(22)
        cur.append(f"0.91 0.98 0.94 rg {_rounded_rect_pdf(mx, y - 16, content_w, 20, 5)} f")
        _txt(mx + 8, y - 10, f"CORRECT ANSWER:  {it['correct_label'][:78]}", font="F2", size=9.2, rgb=COL_GREEN)
        y -= 24

        if it["selected_label"]:
            _ensure(14)
            _txt(mx + 4, y, f"Your Answer: {it['selected_label'][:80]}", font="F1", size=9.0, rgb=st_col)
            y -= 14

        if it["explanation"]:
            _ensure(32)
            from app.services import explanation_formatter_v33 as _ef33
            _ep = _ef33.parse_structured_explanation(it["explanation"])
            _cor_head = _ep.get("correct_heading") or "EXPLANATION"
            _txt(mx + 4, y, _cor_head.upper(), font="F2", size=8.6, rgb=COL_GREEN)
            y -= 13.5
            for _cl in (_ep.get("correct_lines") or [it["explanation"]]):
                for eln in _wrap_lines(_cl, 84):
                    _ensure(13)
                    _txt(mx + 6, y, eln, font="F1", size=9.2, rgb=COL_INK)
                    y -= 12.6
                y -= 2.0
            if _ep.get("incorrect_items"):
                y -= 3.0
                _ensure(24)
                _txt(mx + 4, y, "WHY OTHER OPTIONS ARE INCORRECT", font="F2", size=8.4, rgb=COL_MAROON)
                y -= 13.0
                for _olbl, _obody in _ep["incorrect_items"]:
                    _line_txt = f"- {_olbl}: {_obody}" if _olbl else f"- {_obody}"
                    for li, eln in enumerate(_wrap_lines(_line_txt, 82)):
                        _ensure(13)
                        _txt(mx + (6 if li == 0 else 16), y, eln, font="F2" if li == 0 and _olbl else "F1", size=9.0, rgb=COL_INK)
                        y -= 12.4
                    y -= 2.0
            if _ep.get("remember"):
                y -= 3.0
                _ensure(24)
                _txt(mx + 4, y, "REMEMBER:", font="F2", size=8.4, rgb=COL_AMBER)
                y -= 12.5
                for eln in _wrap_lines(_ep["remember"], 82):
                    _ensure(13)
                    _txt(mx + 6, y, eln, font="F1", size=9.0, rgb=COL_MUTED)
                    y -= 12.2
        y -= 10

    # ==========================================================================
    # SECTION 05: WEAK-SPOT FINDER
    # ==========================================================================
    _ensure(160)
    if y < 260:
        _start_page(running_header=True)
    _section_banner("05", "WEAK-SPOT FINDER", "Got a question wrong? Find its pattern below and revise that type first.")

    cur.append(f"0.52 0.11 0.14 rg {mx} {y - 18:.1f} {content_w} 18 re f")
    _txt(mx + 10, y - 12, "QUESTION TYPE", font="F2", size=8.5, rgb=(1, 1, 1))
    _txt(mx + 170, y - 12, "QUESTION NUMBERS", font="F2", size=8.5, rgb=(1, 1, 1))
    y -= 18

    for qi, (qt, qnums) in enumerate(sorted(qtype_groups.items(), key=lambda kv: -len(kv[1]))):
        qstr = ", ".join(f"Q{n}" for n in qnums)
        q_lines = _wrap_lines(qstr, 54)
        rh = max(20.0, len(q_lines) * 12.5 + 8.0)
        _ensure(rh + 4)
        if qi % 2 == 1:
            cur.append(f"0.96 0.97 0.99 rg {mx} {y - rh:.1f} {content_w} {rh:.1f} re f")
        cur.append(f"0.84 0.87 0.93 RG 0.5 w {mx} {y - rh:.1f} {content_w} {rh:.1f} re S")
        _txt(mx + 10, y - 13, qt, font="F2", size=9.2, rgb=COL_INK)
        for li, ql in enumerate(q_lines):
            _txt(mx + 170, y - 13 - li * 12.2, ql, font="F1", size=9.0, rgb=COL_INDIGO)
        y -= rh

    y -= 18
    _ensure(54)
    cur.append(f"0.98 0.95 0.96 rg {_rounded_rect_pdf(mx, y - 42, content_w, 46, 10)} f")
    _txt(mx + 14, y - 16, "Aaj ke galat answers hi kal ke pakke marks hain. Revise, retry, repeat!", font="F2", size=10.2, rgb=COL_MAROON)
    _txt(mx + 14, y - 32, "Presented with gratitude by Musaddik  |  ELISHA ACADEMY", font="F1", size=9.2, rgb=COL_MUTED)

    if cur:
        pages.append(cur)

    # Stamp consistent footer on all pages (page 2..N)
    total_pages = len(pages)
    for pi, pcmds in enumerate(pages, start=1):
        if pi >= 2:
            pcmds.append(f"0.88 0.90 0.95 RG 0.5 w {mx} 38 m {page_w - mx} 38 l S")
            pcmds.append(f"BT /F1 8.2 Tf 0.45 0.50 0.60 rg {mx} 24 Td ({_pdf_esc('Attempt . Analyse . Improve  |  ELISHA ACADEMY')}) Tj ET")
            pcmds.append(f"BT /F2 8.2 Tf 0.52 0.11 0.14 rg {page_w - mx - 58} 24 Td ({_pdf_esc(f'PAGE {pi}/{total_pages}')}) Tj ET")

    # Assemble binary PDF 1.4 with exact xref offsets
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    pages_obj_id = add_obj(b"")
    page_ids: list[int] = []

    for pcmds in pages:
        stream_bytes = "\n".join(pcmds).encode("ascii", "ignore")
        c_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream")
        p_id = add_obj(
            f"<< /Type /Page /Parent {pages_obj_id} 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >> >> "
            f"/Contents {c_id} 0 R >>".encode("ascii")
        )
        page_ids.append(p_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_obj_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_obj_id} 0 R >>".encode("ascii"))

    buf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(obj)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(buf)


# ==============================================================================
# 3) STORAGE + PROTECTED TELEGRAM DM SENDER (EXACT 54816.png CAPTION + protect_content=true!)
# ==============================================================================
def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    return Path(root) if root else Path(__file__).resolve().parents[2]


def _read_env_dict() -> dict[str, str]:
    merged: dict[str, str] = {}
    env_p = _repo_root() / ".env"
    if env_p.is_file():
        try:
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and v:
                    merged[k] = v
        except Exception:
            pass
    for k, v in os.environ.items():
        if v and (k not in merged or not merged[k]):
            merged[k] = v
    return merged


def _pdf_cache_dir() -> Path:
    d = _repo_root() / "data" / "generated_pdfs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _prune_old_pdfs(max_age_sec: int = 7200) -> None:
    try:
        now = time.time()
        for p in _pdf_cache_dir().glob("*.pdf"):
            if now - p.stat().st_mtime > max_age_sec:
                p.unlink(missing_ok=True)
    except Exception:
        pass


def save_temp_download_pdf(pdf_bytes: bytes, pretty_filename: str) -> tuple[str, str]:
    _prune_old_pdfs()
    tok = secrets.token_hex(12)
    safe_fn = re.sub(r"[^A-Za-z0-9._\- ]+", "_", pretty_filename or "ELISHA_Practice_Set.pdf").strip(" _")
    if not safe_fn.lower().endswith(".pdf"):
        safe_fn += ".pdf"
    p = _pdf_cache_dir() / f"{tok}__{safe_fn}"
    p.write_bytes(pdf_bytes)
    return tok, safe_fn


def load_temp_download_pdf(token: str) -> tuple[bytes, str] | None:
    clean_tok = re.sub(r"[^a-f0-9]", "", str(token or "").lower())
    if len(clean_tok) < 16:
        return None
    matches = list(_pdf_cache_dir().glob(f"{clean_tok}__*.pdf"))
    if not matches:
        return None
    p = matches[0]
    fname = p.name.split("__", 1)[1] if "__" in p.name else "ELISHA_Practice_Set.pdf"
    return p.read_bytes(), fname


def _esc_html(s: Any) -> str:
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_rich_dm_caption_html(
    *,
    title: str,
    total_q: int,
    max_score: int,
    score: int,
    accuracy_pct: float,
    correct: int,
    wrong: int,
    skipped: int,
    time_str: str,
    subj_chapters: dict[str, list[str]],
) -> str:
    """Exact rich Telegram HTML caption matching 54816.png with <blockquote> Syllabus & Inside This Paper!"""
    date_str = datetime.now(IST).strftime("%d %b %Y")
    sc_str = f"+{score}" if score > 0 else str(score)

    # Build Syllabus blockquote cleanly while staying strictly under Telegram's 1024-char caption limit!
    syl_lines: list[str] = []
    for subj, chs in subj_chapters.items():
        syl_lines.append(f"📘 <b>{_esc_html(subj)}</b>")
        for ch in chs[:4]:
            syl_lines.append(f"• {_esc_html(ch[:46])}")
        if len(chs) > 4:
            syl_lines.append(f"• +{len(chs) - 4} more chapter(s)")
    syl_block = "\n".join(syl_lines[:14]) if syl_lines else "• Curated Practice Chapters"

    caption = (
        f"📘 <b>{_esc_html(title)}</b>\n"
        f"<i>Results &amp; AI Solutions — ELISHA Academy Pro</i>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"📦 <b>Practice Set</b> · 📅 {date_str}\n"
        f"📝 <b>{total_q} question(s)</b> · 🎯 <b>{max_score} marks</b> · ⏱ ~{max(1, total_q)} min\n"
        f"📊 <b>Your Score:</b> {sc_str}/{max_score} ({accuracy_pct:.0f}% acc · {correct}✓ / {wrong}✗ / {skipped} skip · {_esc_html(time_str)})\n\n"
        f"📚 <b>Syllabus</b>\n"
        f"<blockquote>{syl_block}</blockquote>\n\n"
        f"📦 <b>Inside this paper</b>\n"
        f"<blockquote>Question paper · Scorecard &amp; Mistake Log · OMR key\n"
        f"Detailed Solutions · Weak-spot finder</blockquote>\n\n"
        f"<i>Attempt first, analyse deeply, retry your misses!</i>\n"
        f"✨ <b>ELISHA</b> · Presented with gratitude by 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"
    )
    if len(caption) > 1010:
        # Compact syllabus if too many subjects/chapters
        compact_syl = "\n".join(f"📘 <b>{_esc_html(s)}</b>: {len(c)} ch" for s, c in subj_chapters.items())
        caption = (
            f"📘 <b>{_esc_html(title)}</b>\n"
            f"<i>Results &amp; AI Solutions — ELISHA Academy Pro</i>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📦 <b>Practice Set</b> · 📅 {date_str}\n"
            f"📝 <b>{total_q} Qs</b> · 🎯 <b>{max_score} marks</b> · 📊 {sc_str}/{max_score} ({accuracy_pct:.0f}%)\n\n"
            f"📚 <b>Syllabus</b>\n<blockquote>{compact_syl}</blockquote>\n"
            f"📦 <b>Inside this paper</b>\n<blockquote>Question paper · Scorecard &amp; Mistake Log · OMR key · Detailed Solutions · Weak-spot finder</blockquote>\n"
            f"✨ <b>ELISHA</b> · Presented with gratitude by 𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴"
        )
    return caption[:1020]


def send_pdf_to_telegram_dm(
    chat_id: int,
    pdf_bytes: bytes,
    filename: str,
    caption_html: str,
    protect_content: bool = True,
) -> dict[str, Any]:
    uid = int(chat_id or 0)
    if uid <= 0 or uid >= 900_000_000_000:
        return {"sent": False, "reason": "web_user", "message": "Website account detected — tap Download PDF below!"}

    env = _read_env_dict()
    bot_token = env.get("BOT_TOKEN", "").strip()
    if not bot_token:
        return {"sent": False, "reason": "missing_token", "message": "BOT_TOKEN not configured — use Direct Download PDF!"}

    def _build_multipart(cap: str, use_html: bool) -> tuple[bytes, str]:
        boundary = f"----ElishaPdfV32{secrets.token_hex(8)}"
        body = bytearray()

        def _f(name: str, val: str) -> None:
            body.extend(f"--{boundary}\r\n".encode("utf-8"))
            body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
            body.extend(f"{val}\r\n".encode("utf-8"))

        _f("chat_id", str(uid))
        _f("caption", cap[:1020])
        if use_html:
            _f("parse_mode", "HTML")
        # STRICTLY PROTECTED: Prevents forwarding, saving, or sharing from Telegram DM!
        if protect_content:
            _f("protect_content", "true")

        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="document"; filename="{filename}"\r\n'.encode("utf-8"))
        body.extend(b"Content-Type: application/pdf\r\n\r\n")
        body.extend(pdf_bytes)
        body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        return bytes(body), boundary

    url = f"https://api.telegram.org/bot{bot_token}/sendDocument"
    last_err = ""
    cur_cap = caption_html
    use_html = True

    for attempt in range(2):
        data_bytes, bnd = _build_multipart(cur_cap, use_html)
        try:
            req = urllib.request.Request(
                url,
                data=data_bytes,
                headers={"Content-Type": f"multipart/form-data; boundary={bnd}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=24) as resp:
                raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if raw.get("ok"):
                    return {"sent": True, "reason": "ok", "message": "Protected Curated PDF sent to your Telegram DM!"}
                last_err = str(raw.get("description") or "Telegram API declined request")
        except urllib.error.HTTPError as he:
            try:
                err_body = he.read().decode("utf-8", errors="ignore")
                desc = str(json.loads(err_body).get("description") or err_body)
            except Exception:
                desc = str(he)

            if he.code == 403 or any(k in desc.lower() for k in ("blocked", "initiate", "chat not found")):
                return {
                    "sent": False,
                    "reason": "bot_not_started",
                    "message": "Telegram DM blocked hai — pehle Bot me /start dabayein, phir PDF DM me aayega!",
                }
            if he.code == 400 and "parse" in desc.lower() and attempt == 0:
                cur_cap = re.sub(r"<[^>]+>", "", cur_cap)
                use_html = False
                continue
            last_err = desc
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.5)

    return {"sent": False, "reason": "network_error", "message": f"Telegram DM busy ({last_err[:80]})."}


def generate_and_deliver_practice_pdf(user: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    uid = int(user.get("user_id") or user.get("id") or 0)
    student_name = str(user.get("first_name") or "Scholar")
    title = str(payload.get("title") or "Practice Set").strip()
    track = str(payload.get("exam_track") or "NEET").strip()
    items = list(payload.get("items") or [])
    if not items:
        raise ValueError("No questions available to export into PDF.")

    correct = int(payload.get("correct") or 0)
    wrong = int(payload.get("wrong") or 0)
    skipped = int(payload.get("skipped") or 0)
    score = int(payload.get("score") if payload.get("score") is not None else (correct * 4 - wrong))
    max_score = int(payload.get("max_score") or (len(items) * 4))
    acc = float(payload.get("accuracy_pct") or 0.0)
    time_str = str(payload.get("time_taken_str") or "00:00")

    pdf_bytes = build_practice_report_pdf_bytes(
        student_name=student_name,
        title=title,
        exam_track=track,
        score=score,
        max_score=max_score,
        correct=correct,
        wrong=wrong,
        skipped=skipped,
        accuracy_pct=acc,
        time_taken_str=time_str,
        items=items,
    )

    clean_fname = re.sub(r"[^A-Za-z0-9 \-]+", "", title).strip()[:36] or "ELISHA Practice Set"
    fname = f"{clean_fname} ({len(items)} Qs).pdf"
    dl_token, saved_name = save_temp_download_pdf(pdf_bytes, fname)
    size_kb = max(1, round(len(pdf_bytes) / 1024))

    subj_chapters: dict[str, list[str]] = {}
    for it in items:
        s = str(it.get("subject") or "General").strip() or "General"
        c = str(it.get("chapter") or "Practice").strip() or "Practice"
        subj_chapters.setdefault(s, [])
        if c not in subj_chapters[s]:
            subj_chapters[s].append(c)

    caption = build_rich_dm_caption_html(
        title=f"{title} ({len(items)} Qs)" if "qs" not in title.lower() else title,
        total_q=len(items),
        max_score=max_score,
        score=score,
        accuracy_pct=acc,
        correct=correct,
        wrong=wrong,
        skipped=skipped,
        time_str=time_str,
        subj_chapters=subj_chapters,
    )

    # Always send with protect_content=True so nobody can forward or share it!
    dm_res = send_pdf_to_telegram_dm(uid, pdf_bytes, saved_name, caption, protect_content=True)

    return {
        "ok": True,
        "dm_sent": bool(dm_res.get("sent")),
        "protected": True,
        "dm_reason": dm_res.get("reason", ""),
        "message": dm_res.get("message", ""),
        "size_kb": size_kb,
        "filename": saved_name,
        # Only expose direct download link for Website users (keep Telegram PDF strictly non-shareable!)
        "download_url": f"/api/v29/pdf/download/{dl_token}" if (not dm_res.get("sent") and uid >= 900_000_000_000) else "",
    }

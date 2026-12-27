"""ELISHA • MUSADDIK — Colourful JEE/NEET Quick Notes Booklet Generator (v5, Groq Multi-Pass).

Fixes & Upgrades:
- Uses Roboto-Bold / DejaVuSans-Bold everywhere (zero Helvetica-Bold Unicode '■' boxes).
- Converts all Unicode superscripts/subscripts & LaTeX into native ReportLab <sup>/<sub> tags.
- Merges orphaned/untitled Groq fragments into their parent section (zero "Section 4" dummy headers).
- Rejects duplicate-option MCQs automatically.
- Vibrant multi-color editorial design: rotating per-section accent palettes, colourful cover,
  tinted callout boxes, yellow marker highlights, and clean ELISHA • MUSADDIK header/footer (ZERO center watermark).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import httpx
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = Path(os.getenv("ELISHA_STUDY_PDF_DIR", str(ROOT / "generated_study_pdfs")))
FONT_DIR = ROOT / "profile_fonts"
MAX_TOPIC_LENGTH = 140
MAX_OUTPUT_TOKENS = int(os.getenv("ELISHA_STUDY_PDF_MAX_TOKENS", "7800"))

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODELS = (
    os.getenv("ELISHA_STUDY_PDF_GROQ_MODEL", "").strip() or "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
    "llama-3.1-8b-instant",
)

BRAND_NAME = "ELISHA • MUSADDIK"

# ============================================================
# VIBRANT MULTI-COLOR PALETTE
# ============================================================
NAVY = colors.HexColor("#0F172A")
INDIGO_DEEP = colors.HexColor("#1E1B4B")
NAVY_CARD = colors.HexColor("#1E293B")
INK = colors.HexColor("#1E293B")
PEN_BLUE = colors.HexColor("#2563EB")
TEAL = colors.HexColor("#0D9488")
TEAL_LIGHT = colors.HexColor("#14B8A6")
GOLD = colors.HexColor("#D97706")
GOLD_BRIGHT = colors.HexColor("#F59E0B")
CORAL = colors.HexColor("#E11D48")
GREEN = colors.HexColor("#059669")
PURPLE = colors.HexColor("#7C3AED")
ORANGE = colors.HexColor("#EA580C")
PINK = colors.HexColor("#DB2777")
CYAN = colors.HexColor("#0891B2")
MUTED = colors.HexColor("#64748B")
WHITE = colors.white

BG_PALE = colors.HexColor("#F8FAFC")
BG_TEAL = colors.HexColor("#CCFBF1")
BG_TEAL_SOFT = colors.HexColor("#F0FDFA")
BG_BLUE = colors.HexColor("#EFF6FF")
BG_INDIGO = colors.HexColor("#EEF2FF")
BG_YELLOW = colors.HexColor("#FEF9C3")
BG_AMBER = colors.HexColor("#FFFBEB")
BG_RED = colors.HexColor("#FFF1F2")
BG_GREEN = colors.HexColor("#ECFDF5")
BG_PURPLE = colors.HexColor("#F5F3FF")
BG_ORANGE = colors.HexColor("#FFF7ED")
BG_PINK = colors.HexColor("#FDF2F8")
BORDER_SOFT = colors.HexColor("#CBD5E1")

# Rotating vibrant section themes: (Primary, Soft Tint, Hex String)
SECTION_THEMES = [
    (TEAL, BG_TEAL_SOFT, "#0D9488"),
    (PEN_BLUE, BG_BLUE, "#2563EB"),
    (PURPLE, BG_PURPLE, "#7C3AED"),
    (ORANGE, BG_ORANGE, "#EA580C"),
    (PINK, BG_PINK, "#DB2777"),
    (GREEN, BG_GREEN, "#059669"),
    (CYAN, BG_TEAL_SOFT, "#0891B2"),
    (colors.HexColor("#4F46E5"), BG_INDIGO, "#4F46E5"),
]


_SUP_MAP = str.maketrans({
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁺": "+", "⁻": "-", "⁼": "=", "⁽": "(", "⁾": ")",
    "ⁿ": "n", "ⁱ": "i",
})
_SUB_MAP = str.maketrans({
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "₊": "+", "₋": "-", "₌": "=", "₍": "(", "₎": ")",
    "ₐ": "a", "ₑ": "e", "ₒ": "o", "ₓ": "x", "ₘ": "m",
})

def _clean_chem_math(raw: str) -> str:
    """Convert Unicode sup/sub & raw LaTeX/markdown into safe ReportLab XML with ZERO '■' glyphs."""
    txt = str(raw)
    # Strip LaTeX wrappers like $...$ and \text{...}
    txt = re.sub(r"\\text\{([^}]*)\}", r"\1", txt)
    txt = txt.replace("$", "")
    # Common LaTeX commands -> clean ASCII/Unicode supported by Roboto & DejaVu
    latex_map = {
        r"\times": " × ", r"\cdot": " · ", r"\div": " ÷ ",
        r"\rightarrow": " → ", r"\to": " → ", r"\leftarrow": " ← ",
        r"\rightleftharpoons": " ⇌ ", r"\leftrightarrow": " ↔ ",
        r"\Delta": "Δ", r"\Lambda": "Λ", r"\lambda": "λ",
        r"\kappa": "κ", r"\alpha": "α", r"\beta": "β",
        r"\gamma": "γ", r"\mu": "μ", r"\pi": "π", r"\Omega": "Ω",
        r"\eta": "η", r"\rho": "ρ", r"\sigma": "σ", r"\theta": "θ",
        r"\circ": "°", r"\degree": "°", r"\approx": "≈", r"\neq": "≠",
        r"\leq": "≤", r"\geq": "≥", r"\infty": "∞", r"\pm": "±",
        r"\partial": "∂", r"\sum": "Σ", r"\sqrt": "√",
        "⟶": " → ", "⟵": " ← ", "−": "-", "–": "-", "—": " - ",
        "~=": "≈", "->": " → ", "<-": " ← ", "<=>": " ⇌ ",
    }
    for src, dst in latex_map.items():
        txt = txt.replace(src, dst)

    # Escape XML entities BEFORE inserting ReportLab <sup>/<sub>/<font> tags
    esc = escape(txt)

    # Convert contiguous Unicode superscripts (e.g. Fe³⁺, SO₄²⁻, E⁰) -> <sup>...</sup>
    esc = re.sub(
        r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+)",
        lambda m: f"<sup>{m.group(1).translate(_SUP_MAP)}</sup>",
        esc,
    )
    # Convert contiguous Unicode subscripts (e.g. H₂O, SO₄) -> <sub>...</sub>
    esc = re.sub(
        r"([₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₘ]+)",
        lambda m: f"<sub>{m.group(1).translate(_SUB_MAP)}</sub>",
        esc,
    )

    # Convert LaTeX-style ^{...} and _{...} -> <sup>...</sup> and <sub>...</sub>
    esc = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", esc)
    esc = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", esc)
    # Convert simple ion/charge forms like Fe^3+, Cu^2+, Cl^-, 10^-5, H_2O, O_2
    esc = re.sub(r"\^(\-?\d+[+-]?|[+-])", r"<sup>\1</sup>", esc)
    esc = re.sub(r"(?<=[A-Za-z\)])_([A-Za-z0-9]{1,4})\b", r"<sub>\1</sub>", esc)

    # Clean markdown italics *word* (after **bold** is handled separately)
    esc = esc.replace("\\n", "<br/>").replace("\n", "<br/>")
    return esc


def _p(value: Any, highlight_bold: bool = True) -> str:
    if value is None:
        return "-"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    esc = _clean_chem_math(str(value))
    if highlight_bold:
        esc = re.sub(r"\*\*(.+?)\*\*", r'<font backColor="#FEF08A" color="#0F172A"><b> \1 </b></font>', esc)
    else:
        esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(r"(?<!\*)\*([^\*\n]{1,60})\*(?!\*)", r"<i>\1</i>", esc)
    return esc


# ============================================================
# GROQ MULTI-KEY ENGINE
# ============================================================

def _collect_groq_keys() -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()

    def _add(k: str | None) -> None:
        if not k:
            return
        v = str(k).strip()
        if v and v not in seen:
            seen.add(v)
            keys.append(v)

    try:
        from app.services.api_key_manager import get_api_keys
        for _slot, val in get_api_keys("groq"):
            _add(val)
    except Exception:
        pass

    try:
        from app.rebrand.handlers.groq_keys import get_combined_keys
        for val in get_combined_keys():
            _add(val)
    except Exception:
        pass

    for env_name in ("GROQ_API_KEYS", "GROQ_API_KEY"):
        for part in os.getenv(env_name, "").split(","):
            _add(part)

    return keys


def _strip_json(raw: str) -> str:
    txt = (raw or "").strip()
    txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*```$", "", txt)
    s = txt.find("{")
    e = txt.rfind("}")
    if s != -1 and e != -1 and e > s:
        txt = txt[s : e + 1]
    return txt.strip()


def _groq_json_sync(prompt: str, system_prompt: str, max_tokens: int = MAX_OUTPUT_TOKENS, timeout: int = 100) -> dict[str, Any]:
    keys = _collect_groq_keys()
    if not keys:
        raise RuntimeError("Groq API key missing. Add a Groq key via /addgroqkey or app/data/api_keys.json.")
    models = list(dict.fromkeys(m for m in DEFAULT_GROQ_MODELS if m))
    last_err = "Groq request failed"

    for model in models:
        for key in keys:
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            }
            try:
                resp = httpx.post(GROQ_API_URL, headers=headers, json=payload, timeout=timeout)
            except httpx.RequestError as exc:
                last_err = f"Groq network error ({type(exc).__name__})"
                continue

            if resp.status_code == 200:
                try:
                    content = resp.json()["choices"][0]["message"]["content"]
                    parsed = json.loads(_strip_json(str(content)))
                    if isinstance(parsed, dict):
                        return parsed
                except Exception as exc:
                    last_err = f"JSON parse error ({type(exc).__name__})"
                    continue

            status = resp.status_code
            try:
                msg = str(resp.json().get("error", {}).get("message", ""))[:180]
            except Exception:
                msg = ""
            last_err = f"HTTP {status}: {msg}" if msg else f"HTTP {status}"
            if status in (400, 404) and ("model" in msg.lower() or "json" in msg.lower()):
                break
            continue

    raise RuntimeError(f"Groq generation failed ({last_err})")


# ============================================================
# MULTI-PASS BOOKLET GENERATION + QUALITY SANITIZATION
# ============================================================

BOOKLET_SYS = (
    "You are India's top NEET UG / JEE faculty authoring an exhaustive, coaching-grade Quick Notes Booklet.\n"
    "STRICT ACCURACY RULES:\n"
    "1. Every fact, formula, and numerical calculation MUST be 100% NCERT-aligned and mathematically verified.\n"
    "2. Never create duplicate options in MCQs — all 4 options MUST be distinct, and the exact calculated answer MUST match the option letter in `answer`.\n"
    "3. Wrap critical keywords, values, laws, and exceptions in **double asterisks** so they get yellow-highlighted.\n"
    "4. Do NOT use raw LaTeX backslashes like \\times or \\text; write clean readable formulas like E° = E°_cathode - E°_anode, Fe^3+/Fe^2+, H_2O.\n"
    "5. Return ONLY valid JSON. Zero markdown fences."
)


def _valid_mcq(q: Any) -> dict[str, Any] | None:
    if not isinstance(q, dict):
        return None
    qtext = str(q.get("question") or "").strip()
    opts = q.get("options")
    ans = str(q.get("answer") or "").strip().upper()[:1]
    if not qtext or not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
        return None
    clean_opts = [re.sub(r"^\(?[A-Da-d][\)\.\:]\s*", "", str(o).strip()) for o in opts]
    # Reject empty or duplicate options
    if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
        return None
    return {
        "question": qtext,
        "options": clean_opts,
        "answer": ans,
        "solution": str(q.get("solution") or "Verify directly against NCERT.").strip(),
    }


def _merge_and_clean_sections(raw_sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge untitled/fragmented dicts into the previous section so 'Section 4' never appears."""
    merged: list[dict[str, Any]] = []
    for sec in raw_sections:
        if not isinstance(sec, dict):
            continue
        heading = str(sec.get("heading") or "").strip()
        is_dummy = (not heading) or bool(re.fullmatch(r"section\s*\d+", heading, flags=re.I))
        if is_dummy and merged:
            prev = merged[-1]
            for k in ("comparison_table", "worked_example", "must_know_card", "exam_trap", "ncert_line", "how_exams_ask", "mnemonic"):
                if sec.get(k) and not prev.get(k):
                    prev[k] = sec[k]
            for lk in ("core_rules", "key_points", "key_formulas", "practice_mcqs"):
                if isinstance(sec.get(lk), list) and sec[lk]:
                    prev.setdefault(lk, [])
                    if isinstance(prev[lk], list):
                        prev[lk].extend(sec[lk])
            continue
        if is_dummy:
            continue
        # Clean MCQs inside section
        if isinstance(sec.get("practice_mcqs"), list):
            sec["practice_mcqs"] = [m for m in (_valid_mcq(x) for x in sec["practice_mcqs"]) if m]
        merged.append(sec)
    return merged


def _generate_shortnotes_booklet(topic: str) -> dict[str, Any]:
    plan_prompt = (
        f"Create a complete NEET UG chapter outline for: {topic!r}.\n"
        "Break the ENTIRE chapter into 6 to 8 comprehensive, logically ordered subtopics so NOT A SINGLE NCERT concept is missed.\n"
        'Return JSON: {"title": "Clean Chapter Title", "subject": "Physics/Chemistry/Botany/Zoology", '
        '"subtitle": "Complete NEET UG Quick Notes Booklet", "subtopics": ["Subtopic 1", "Subtopic 2", ...]}'
    )
    plan = _groq_json_sync(plan_prompt, BOOKLET_SYS, max_tokens=1500)
    title = str(plan.get("title") or topic).strip()
    subject = str(plan.get("subject") or "NEET UG").strip()
    subtitle = str(plan.get("subtitle") or "Complete NEET UG Quick Notes Booklet").strip()
    subtopics = [str(x).strip() for x in (plan.get("subtopics") or []) if str(x).strip()][:8]
    if not subtopics:
        subtopics = [f"Core Concepts of {title}", f"Laws, Relations & Applications of {title}", f"Exceptions & Exam Traps in {title}"]

    raw_sections: list[dict[str, Any]] = []
    for i in range(0, len(subtopics), 2):
        chunk = subtopics[i : i + 2]
        sec_prompt = (
            f"Chapter: {title!r} ({subject})\n"
            f"Generate EXACTLY {len(chunk)} complete section objects in `sections`, one for EACH subtopic in: {json.dumps(chunk, ensure_ascii=False)}.\n"
            "CRITICAL: Every object in `sections` MUST have its exact `heading` from the list above. Do NOT split one subtopic across two objects.\n\n"
            "For EACH section include ALL of these fields:\n"
            "- `heading`: Exact subtopic title\n"
            "- `core_rules`: 4-5 crisp high-yield rules with **yellow-highlighted keywords**\n"
            "- `explanation`: 1 rich conceptual paragraph (4-6 sentences)\n"
            "- `key_points`: 5-8 detailed, exam-oriented bullet points with **highlighted facts/values**\n"
            "- `key_formulas`: 2-4 key formulas (`name`, `expression`) if relevant\n"
            "- `must_know_card`: Object (`title`, `equation_or_statement`, `conditions`, `rule_pattern`, `why_it_happens`, `exam_trap`, `exam_tip`)\n"
            "- `comparison_table`: Object (`title`, `columns`, `rows`)\n"
            "- `worked_example`: Object (`title`, `question`, `steps` [3-5 verified steps], `answer`)\n"
            "- `exam_trap`: 2-3 sentence warning about the biggest exam trap\n"
            "- `ncert_line`: Exact NCERT conceptual takeaway\n"
            "- `how_exams_ask`: How NEET/JEE frames questions from this subtopic\n"
            "- `mnemonic`: Easy memory trick\n"
            "- `practice_mcqs`: 4 high-yield NEET MCQs (`question`, `options` [4 DISTINCT strings], `answer` ['A'/'B'/'C'/'D'], `solution`)\n\n"
            'Return JSON: {"sections": [ ... ]}'
        )
        try:
            res = _groq_json_sync(sec_prompt, BOOKLET_SYS, max_tokens=7600)
            for s in res.get("sections") or []:
                if isinstance(s, dict):
                    raw_sections.append(s)
        except Exception:
            continue

    detailed_sections = _merge_and_clean_sections(raw_sections)

    test_prompt = (
        f"Chapter: {title!r} ({subject})\n"
        "Generate a MIXED FULL CHAPTER TEST of 12 high-yield NEET UG MCQs spanning the entire chapter "
        "(NCERT direct, Statement-based, Assertion-Reason, Numerical/Application).\n"
        "Verify every numerical answer carefully and ensure all 4 options are DISTINCT.\n"
        'Return JSON: {"full_chapter_test": [{"question": "...", "options": ["...", "...", "...", "..."], "answer": "A", "solution": "..."}]}'
    )
    full_test: list[dict[str, Any]] = []
    try:
        tres = _groq_json_sync(test_prompt, BOOKLET_SYS, max_tokens=5500)
        for q in tres.get("full_chapter_test") or []:
            vm = _valid_mcq(q)
            if vm:
                full_test.append(vm)
    except Exception:
        pass

    return {
        "title": title,
        "subject": subject,
        "subtitle": subtitle,
        "sections": detailed_sections,
        "full_chapter_test": full_test,
    }


def _generate_formulasheet(topic: str) -> dict[str, Any]:
    prompt = (
        f"Build a COMPLETE NEET UG MASTER FORMULA SHEET for: {topic!r}.\n"
        "Group into 5-8 `formula_groups`, each with `topic` and `formulas` (`name`, `expression`, `short_derivation`, `symbols`, `special_cases`, `priority` HIGH/IMPORTANT/STANDARD).\n"
        "Also include `important_constants` and `quick_tricks`.\n"
        'Return JSON: {"title": "...", "subject": "...", "subtitle": "Master Formula Sheet", "formula_groups": [...], "important_constants": [...], "quick_tricks": [...]}'
    )
    res = _groq_json_sync(prompt, BOOKLET_SYS, max_tokens=7500)
    res.setdefault("title", topic)
    res.setdefault("subject", "NEET UG")
    res.setdefault("subtitle", "Master Formula Sheet • Formulas & Short Derivations")
    return res


def generate_content(topic: str, kind: str, extra_context: str = "") -> dict[str, Any]:
    if kind == "formulasheet":
        return _generate_formulasheet(topic)
    return _generate_shortnotes_booklet(topic)


# ============================================================
# FONTS (FULL UNICODE BOLD + REGULAR — ZERO '■' BOXES)
# ============================================================

def _register_fonts() -> tuple[str, str, str]:
    reg = set(pdfmetrics.getRegisteredFontNames())

    def _try(name: str, paths: list[Path]) -> str | None:
        if name in reg:
            return name
        for p in paths:
            if p.is_file():
                try:
                    pdfmetrics.registerFont(TTFont(name, str(p)))
                    reg.add(name)
                    return name
                except Exception:
                    continue
        return None

    # Prefer DejaVuSans (full Greek + math + symbols) or Roboto
    clean_body = _try(
        "ElishaBookBody",
        [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/system/fonts/Roboto-Regular.ttf"),
        ],
    ) or "Helvetica"

    clean_bold = _try(
        "ElishaBookBold",
        [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/system/fonts/Roboto-Bold.ttf"),
            Path("/system/fonts/Roboto-Regular.ttf"),
        ],
    ) or clean_body

    hand_head = _try(
        "ElishaBookHand",
        [
            FONT_DIR / "Caveat-Bold.ttf",
            FONT_DIR / "PatrickHand-Regular.ttf",
            Path("/system/fonts/ComingSoon.ttf"),
        ],
    ) or clean_bold

    # Register font family so <b> and <i> inside Paragraphs use the Unicode font!
    try:
        pdfmetrics.registerFontFamily(
            clean_body,
            normal=clean_body,
            bold=clean_bold,
            italic=clean_body,
            boldItalic=clean_bold,
        )
    except Exception:
        pass

    return clean_body, clean_bold, hand_head


def _safe_filename(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    value = re.sub(r"_+", "_", value).strip("._-")
    return (value[:75] or "Study_Material")


def _styles() -> dict[str, ParagraphStyle]:
    body, bold, hand = _register_fonts()
    base = getSampleStyleSheet()

    def _mk(name: str, **kw) -> ParagraphStyle:
        return ParagraphStyle(name=name, parent=base["Normal"], **kw)

    return {
        "CoverBrand": _mk("CoverBrand", fontName=bold, fontSize=11.5, leading=15, textColor=GOLD_BRIGHT, alignment=TA_CENTER),
        "CoverKicker": _mk("CoverKicker", fontName=bold, fontSize=10, leading=14, textColor=TEAL_LIGHT, alignment=TA_CENTER),
        "CoverTitle": _mk("CoverTitle", fontName=hand, fontSize=34, leading=40, textColor=WHITE, alignment=TA_CENTER),
        "CoverSub": _mk("CoverSub", fontName=body, fontSize=11.5, leading=16, textColor=colors.HexColor("#E2E8F0"), alignment=TA_CENTER),
        "CoverStatNum": _mk("CoverStatNum", fontName=bold, fontSize=16, leading=20, textColor=WHITE, alignment=TA_CENTER),
        "CoverStatLbl": _mk("CoverStatLbl", fontName=bold, fontSize=7.4, leading=10, textColor=colors.HexColor("#FEF3C7"), alignment=TA_CENTER),
        "SecNum": _mk("SecNum", fontName=bold, fontSize=14, leading=18, textColor=WHITE, alignment=TA_CENTER),
        "SecTitle": _mk("SecTitle", fontName=bold, fontSize=12.5, leading=16.5, textColor=NAVY),
        "SubH": _mk("SubH", fontName=bold, fontSize=9.6, leading=13, textColor=TEAL, spaceBefore=6, spaceAfter=3, keepWithNext=True),
        "Body": _mk("Body", fontName=body, fontSize=9.4, leading=14.0, textColor=INK, spaceAfter=4),
        "Bullet": _mk("Bullet", fontName=body, fontSize=9.3, leading=13.6, leftIndent=11, firstLineIndent=-8, textColor=INK, spaceAfter=2.8),
        "Small": _mk("Small", fontName=body, fontSize=8.5, leading=12.0, textColor=INK, spaceAfter=2),
        "FormulaExpr": _mk("FormulaExpr", fontName=bold, fontSize=10.4, leading=14.5, textColor=PEN_BLUE),
        "BoxTitle": _mk("BoxTitle", fontName=bold, fontSize=9.1, leading=12.6, textColor=NAVY, spaceAfter=2.5),
        "QText": _mk("QText", fontName=body, fontSize=9.3, leading=13.4, textColor=INK, spaceAfter=2.5),
        "QOpt": _mk("QOpt", fontName=body, fontSize=8.8, leading=12.4, leftIndent=8, textColor=INK, spaceAfter=1.5),
        "TblHead": _mk("TblHead", fontName=bold, fontSize=8.4, leading=11.5, textColor=WHITE),
        "CenterBold": _mk("CenterBold", fontName=bold, fontSize=9.5, leading=13, textColor=NAVY, alignment=TA_CENTER),
        "_bold_font": bold,
    }


# ============================================================
# COLOURFUL PAGE DECORATION (ZERO CENTER WATERMARK)
# ============================================================

def _make_page_drawer(title: str, subject: str, badge: str, bold_font: str):
    short_title = (title[:44] + "...") if len(title) > 47 else title

    def _draw(canvas, doc):
        w, h = A4
        page = canvas.getPageNumber()
        if page == 1:
            # Vibrant Editorial Cover (Deep Indigo + Teal/Gold/Rose accents, ZERO center watermark)
            canvas.saveState()
            canvas.setFillColor(INDIGO_DEEP)
            canvas.rect(0, 0, w, h, stroke=0, fill=1)

            # Top decorative diagonal color accent band
            canvas.setFillColor(colors.HexColor("#312E81"))
            p = canvas.beginPath()
            p.moveTo(0, h)
            p.lineTo(w, h)
            p.lineTo(w, h - 68 * mm)
            p.lineTo(0, h - 42 * mm)
            p.close()
            canvas.drawPath(p, stroke=0, fill=1)

            # Bottom subtle color accent wedge
            canvas.setFillColor(colors.HexColor("#0F172A"))
            p2 = canvas.beginPath()
            p2.moveTo(0, 0)
            p2.lineTo(w, 0)
            p2.lineTo(w, 34 * mm)
            p2.lineTo(0, 52 * mm)
            p2.close()
            canvas.drawPath(p2, stroke=0, fill=1)

            # Concentric vibrant rings (outside text zone)
            canvas.setStrokeColor(TEAL)
            canvas.setLineWidth(1.2)
            canvas.circle(w - 14 * mm, h - 14 * mm, 42 * mm, stroke=1, fill=0)
            canvas.setStrokeColor(GOLD_BRIGHT)
            canvas.setLineWidth(0.9)
            canvas.circle(w - 14 * mm, h - 14 * mm, 54 * mm, stroke=1, fill=0)
            canvas.setStrokeColor(PINK)
            canvas.setLineWidth(1.0)
            canvas.circle(16 * mm, 18 * mm, 34 * mm, stroke=1, fill=0)

            # Left multi-color vertical ribbon (Teal + Gold + Rose)
            canvas.setFillColor(TEAL_LIGHT)
            canvas.rect(0, 0, 4.5 * mm, h, stroke=0, fill=1)
            canvas.setFillColor(GOLD_BRIGHT)
            canvas.rect(4.5 * mm, 0, 2.0 * mm, h, stroke=0, fill=1)
            canvas.setFillColor(CORAL)
            canvas.rect(6.5 * mm, 0, 1.2 * mm, h, stroke=0, fill=1)

            # Crisp inner border
            canvas.setStrokeColor(colors.HexColor("#4338CA"))
            canvas.setLineWidth(1.0)
            canvas.roundRect(14 * mm, 14 * mm, w - 26 * mm, h - 28 * mm, 7 * mm, stroke=1, fill=0)
            canvas.restoreState()
            return

        # Content pages: Crisp white with colourful top accent bar & footer (ZERO center watermark!)
        canvas.saveState()
        # Top dual-tone slim accent bar
        canvas.setFillColor(TEAL)
        canvas.rect(0, h - 2.6 * mm, w * 0.55, 2.6 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD_BRIGHT)
        canvas.rect(w * 0.55, h - 2.6 * mm, w * 0.25, 2.6 * mm, stroke=0, fill=1)
        canvas.setFillColor(CORAL)
        canvas.rect(w * 0.80, h - 2.6 * mm, w * 0.20, 2.6 * mm, stroke=0, fill=1)

        # Running Header
        canvas.setFillColor(INDIGO_DEEP)
        canvas.setFont(bold_font, 8.2)
        canvas.drawString(16 * mm, h - 11.8 * mm, BRAND_NAME)
        canvas.setFillColor(TEAL)
        canvas.setFont(bold_font, 8.2)
        canvas.drawCentredString(w / 2, h - 11.8 * mm, short_title)
        canvas.setFillColor(PURPLE)
        canvas.setFont(bold_font, 7.6)
        canvas.drawRightString(w - 16 * mm, h - 11.8 * mm, f"{subject.upper()} • {badge}")
        canvas.setStrokeColor(TEAL_LIGHT)
        canvas.setLineWidth(1.0)
        canvas.line(16 * mm, h - 14.2 * mm, w - 16 * mm, h - 14.2 * mm)

        # Running Footer
        canvas.setStrokeColor(GOLD_BRIGHT)
        canvas.setLineWidth(0.9)
        canvas.line(16 * mm, 13.5 * mm, w - 16 * mm, 13.5 * mm)
        canvas.setFillColor(INDIGO_DEEP)
        canvas.setFont(bold_font, 7.8)
        canvas.drawString(16 * mm, 8.8 * mm, f"{BRAND_NAME}  •  Quick Notes Booklet")
        canvas.setFillColor(TEAL)
        canvas.setFont(bold_font, 8.0)
        canvas.drawRightString(w - 16 * mm, 8.8 * mm, f"{subject} • Page {page}")
        canvas.restoreState()

    return _draw


# ============================================================
# COLOURFUL BOOKLET VISUAL COMPONENTS
# ============================================================

def _callout_box(label: str, body_html: str, *, border, bg, styles, title_color="#0F172A") -> Table:
    cell = [
        Paragraph(f'<font color="{title_color}"><b>{label}</b></font>', styles["BoxTitle"]),
        Paragraph(body_html, styles["Body"]),
    ]
    t = Table([[cell]], colWidths=[176 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.85, border),
        ("LINEBEFORE", (0, 0), (0, -1), 4.5, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _section_header_bar(num_str: str, heading: str, styles, accent=TEAL, soft_bg=BG_TEAL_SOFT) -> Table:
    t = Table(
        [[Paragraph(num_str, styles["SecNum"]), Paragraph(_p(heading.upper(), highlight_bold=False), styles["SecTitle"])]],
        colWidths=[14 * mm, 162 * mm],
    )
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), accent),
        ("BACKGROUND", (1, 0), (1, 0), soft_bg),
        ("LINEBELOW", (0, 0), (-1, 0), 2.0, accent),
        ("BOX", (0, 0), (-1, -1), 0.6, accent),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
        ("LEFTPADDING", (1, 0), (1, 0), 9),
    ]))
    return t


def _formula_grid(formulas: list[dict[str, Any]], styles) -> list:
    if not formulas:
        return []
    cards = []
    for f in formulas:
        if not isinstance(f, dict):
            continue
        cell = [
            Paragraph(f'<font color="#1E3A8A"><b>{_p(f.get("name", "Formula"), highlight_bold=False)}</b></font>', styles["Small"]),
            Paragraph(_p(f.get("expression", ""), highlight_bold=False), styles["FormulaExpr"]),
        ]
        cards.append(cell)
    if not cards:
        return []
    rows = []
    for i in range(0, len(cards), 2):
        left = cards[i]
        right = cards[i + 1] if i + 1 < len(cards) else ""
        rows.append([left, right])
    t = Table(rows, colWidths=[88 * mm, 88 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_BLUE),
        ("BOX", (0, 0), (-1, -1), 0.9, PEN_BLUE),
        ("LINEBEFORE", (0, 0), (0, -1), 4.0, PEN_BLUE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#93C5FD")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [Paragraph('<font color="#2563EB">KEY FORMULAS</font>', styles["SubH"]), t, Spacer(1, 5)]


def _must_know_card(card: dict[str, Any], styles) -> Table:
    bits = [
        Paragraph(f'<font color="#0D9488"><b>★ MUST-KNOW:</b></font> <b>{_p(card.get("title", "Core Process / Law"), highlight_bold=False)}</b>', styles["BoxTitle"]),
    ]
    if card.get("equation_or_statement"):
        bits.append(Paragraph(f'<font color="#0F766E"><b>{_p(card["equation_or_statement"], highlight_bold=False)}</b></font>', styles["FormulaExpr"]))
    for lbl, key, col in [
        ("CONDITIONS", "conditions", "#0369A1"),
        ("RULE / PATTERN", "rule_pattern", "#6D28D9"),
        ("WHY IT HAPPENS", "why_it_happens", "#0F766E"),
    ]:
        if card.get(key):
            bits.append(Paragraph(f'<font color="{col}"><b>{lbl}:</b></font> {_p(card[key])}', styles["Small"]))
    if card.get("exam_trap"):
        bits.append(Paragraph(f'<font color="#E11D48"><b>▲ EXAM TRAP:</b></font> {_p(card["exam_trap"])}', styles["Small"]))
    if card.get("exam_tip"):
        bits.append(Paragraph(f'<font color="#059669"><b>★ EXAM TIP:</b></font> {_p(card["exam_tip"])}', styles["Small"]))
    t = Table([[bits]], colWidths=[176 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_TEAL_SOFT),
        ("BOX", (0, 0), (-1, -1), 0.9, TEAL),
        ("LINEBEFORE", (0, 0), (0, -1), 4.5, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _worked_example_card(ex: dict[str, Any], styles) -> Table:
    bits = [
        Paragraph(f'<font color="#4F46E5"><b>WORKED EXAMPLE:</b></font> <b>{_p(ex.get("title", "Solved Problem"), highlight_bold=False)}</b>', styles["BoxTitle"]),
        Paragraph(f"<b>Q.</b> {_p(ex.get('question', ''))}", styles["Body"]),
    ]
    for si, step in enumerate(ex.get("steps") or [], 1):
        bits.append(Paragraph(f'<font color="#0D9488"><b>Step {si}:</b></font> {_p(step)}', styles["Small"]))
    if ex.get("answer"):
        bits.append(Paragraph(f'<font color="#059669"><b>✔ Answer:</b></font> <b>{_p(ex["answer"])}</b>', styles["Body"]))
    t = Table([[bits]], colWidths=[176 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BG_INDIGO),
        ("BOX", (0, 0), (-1, -1), 0.85, colors.HexColor("#4F46E5")),
        ("LINEBEFORE", (0, 0), (0, -1), 4.5, colors.HexColor("#4F46E5")),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _append_mcq_block(story: list, q: dict[str, Any], q_num: int, styles, accent_hex: str = "#0D9488") -> tuple[str, str]:
    opts = q.get("options") or ["", "", "", ""]
    clean_opts = [re.sub(r"^\(?[A-Da-d][\)\.\:]\s*", "", str(o).strip()) for o in opts[:4]]
    ans = str(q.get("answer") or "A").strip().upper()[:1]
    if ans not in {"A", "B", "C", "D"}:
        ans = "A"
    sol = str(q.get("solution") or "Verify against NCERT.").strip()

    block: list[Any] = [Paragraph(f'<font color="{accent_hex}"><b>Q{q_num}.</b></font> {_p(q.get("question", ""), highlight_bold=False)}', styles["QText"])]
    if all(len(o) <= 34 for o in clean_opts):
        ot = Table(
            [
                [Paragraph(f'<font color="{accent_hex}"><b>(A)</b></font> {_p(clean_opts[0], False)}', styles["QOpt"]), Paragraph(f'<font color="{accent_hex}"><b>(B)</b></font> {_p(clean_opts[1], False)}', styles["QOpt"])],
                [Paragraph(f'<font color="{accent_hex}"><b>(C)</b></font> {_p(clean_opts[2], False)}', styles["QOpt"]), Paragraph(f'<font color="{accent_hex}"><b>(D)</b></font> {_p(clean_opts[3], False)}', styles["QOpt"])],
            ],
            colWidths=[88 * mm, 88 * mm],
        )
        ot.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
        block.append(ot)
    else:
        for oi, ov in enumerate(clean_opts):
            block.append(Paragraph(f'<font color="{accent_hex}"><b>({"ABCD"[oi]})</b></font> {_p(ov, False)}', styles["QOpt"]))
    block.append(Spacer(1, 3.5))
    story.append(KeepTogether(block))
    return ans, sol


# ============================================================
# MAIN PDF RENDERER
# ============================================================

def render_pdf(data: dict[str, Any], topic: str, kind: str, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    bold_font = styles["_bold_font"]
    title = str(data.get("title") or topic)
    subject = str(data.get("subject") or "NEET UG")
    badge = "FORMULA SHEET" if kind == "formulasheet" else "QUICK NOTES"

    doc = BaseDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=17 * mm,
        title=f"{title} | {BRAND_NAME}",
        author=BRAND_NAME,
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    doc.addPageTemplates([PageTemplate(id="booklet", frames=frame, onPage=_make_page_drawer(title, subject, badge, bold_font))])

    sections = _merge_and_clean_sections(data.get("sections") or []) if kind != "formulasheet" else []
    full_test = data.get("full_chapter_test") or []

    n_sections = len(sections) + (2 if full_test else 1) if kind == "shortnotes" else len(data.get("formula_groups") or [])
    n_formulas = sum(len(s.get("key_formulas") or []) for s in sections) if kind == "shortnotes" else sum(len(g.get("formulas") or []) for g in (data.get("formula_groups") or []) if isinstance(g, dict))
    n_examples = sum(1 for s in sections if s.get("worked_example"))
    n_mcqs = sum(len(s.get("practice_mcqs") or []) for s in sections) + len(full_test)

    # ---- PAGE 1: COLOURFUL COVER WITH 4 VIBRANT STAT CARDS ----
    stat_tbl = Table(
        [
            [
                Paragraph(str(max(1, n_sections)), styles["CoverStatNum"]),
                Paragraph(str(n_formulas), styles["CoverStatNum"]),
                Paragraph(str(n_examples), styles["CoverStatNum"]),
                Paragraph(str(n_mcqs), styles["CoverStatNum"]),
            ],
            [
                Paragraph("SECTIONS", styles["CoverStatLbl"]),
                Paragraph("FORMULAS", styles["CoverStatLbl"]),
                Paragraph("EXAMPLES", styles["CoverStatLbl"]),
                Paragraph("PRACTICE MCQs", styles["CoverStatLbl"]),
            ],
        ],
        colWidths=[40 * mm] * 4,
    )
    stat_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), TEAL),
        ("BACKGROUND", (1, 0), (1, -1), PEN_BLUE),
        ("BACKGROUND", (2, 0), (2, -1), PURPLE),
        ("BACKGROUND", (3, 0), (3, -1), CORAL),
        ("BOX", (0, 0), (-1, -1), 1.0, GOLD_BRIGHT),
        ("LINEBEFORE", (1, 0), (1, -1), 1.2, INDIGO_DEEP),
        ("LINEBEFORE", (2, 0), (2, -1), 1.2, INDIGO_DEEP),
        ("LINEBEFORE", (3, 0), (3, -1), 1.2, INDIGO_DEEP),
        ("TOPPADDING", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
    ]))
    stat_tbl.hAlign = "CENTER"

    badge_pill = Table(
        [[Paragraph(f"{subject.upper()}  •  {badge}", ParagraphStyle("BP", fontName=bold_font, fontSize=9.5, textColor=NAVY, alignment=TA_CENTER))]],
        colWidths=[96 * mm],
    )
    badge_pill.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GOLD_BRIGHT), ("TOPPADDING", (0, 0), (-1, -1), 5.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5)]))
    badge_pill.hAlign = "CENTER"

    story: list[Any] = [
        Spacer(1, 30 * mm),
        Paragraph(BRAND_NAME, styles["CoverBrand"]),
        Spacer(1, 6 * mm),
        badge_pill,
        Spacer(1, 14 * mm),
        Paragraph(_p(title, highlight_bold=False), styles["CoverTitle"]),
        Spacer(1, 6 * mm),
        HRFlowable(width="52%", thickness=2.0, color=TEAL_LIGHT, hAlign="CENTER"),
        Spacer(1, 7 * mm),
        Paragraph(_p(data.get("subtitle", "Complete NEET UG Booklet"), highlight_bold=False), styles["CoverSub"]),
        Spacer(1, 20 * mm),
        stat_tbl,
        Spacer(1, 26 * mm),
        Paragraph(f"Crafted exclusively by {BRAND_NAME}  •  {datetime.now().strftime('%d %b %Y')}", styles["CoverSub"]),
        PageBreak(),
    ]

    if kind != "formulasheet":
        # IN THIS CHAPTER (Colourful 2-column index)
        toc_entries = [(f"{idx:02d}", str(s.get("heading")), SECTION_THEMES[(idx - 1) % len(SECTION_THEMES)][2]) for idx, s in enumerate(sections, 1)]
        next_num = len(toc_entries) + 1
        if full_test:
            toc_entries.append((f"{next_num:02d}", "Full Chapter Test (Mixed NEET Practice)", "#E11D48"))
            next_num += 1
        toc_entries.append((f"{next_num:02d}", "Answer Key & Quick Solutions", "#059669"))

        half = (len(toc_entries) + 1) // 2
        toc_rows = []
        for r in range(half):
            n1, t1, c1 = toc_entries[r]
            left = Paragraph(f'<font color="{c1}"><b>{n1}</b></font>  <b>{_p(t1, False)}</b>', styles["Small"])
            if r + half < len(toc_entries):
                n2, t2, c2 = toc_entries[r + half]
                right = Paragraph(f'<font color="{c2}"><b>{n2}</b></font>  <b>{_p(t2, False)}</b>', styles["Small"])
            else:
                right = ""
            toc_rows.append([left, right])

        toc_tbl = Table(toc_rows, colWidths=[88 * mm, 88 * mm])
        toc_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_INDIGO),
            ("BOX", (0, 0), (-1, -1), 0.9, colors.HexColor("#4F46E5")),
            ("LINEBEFORE", (0, 0), (0, -1), 4.5, colors.HexColor("#4F46E5")),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.extend([Paragraph('<font color="#4F46E5">IN THIS CHAPTER</font>', styles["SubH"]), toc_tbl, Spacer(1, 8)])

        all_ans_sols: list[tuple[int, str, str]] = []
        q_counter = 0

        for s_idx, sec in enumerate(sections, 1):
            accent, soft_bg, accent_hex = SECTION_THEMES[(s_idx - 1) % len(SECTION_THEMES)]
            heading_txt = str(sec.get("heading") or f"Topic {s_idx}")
            story.extend([_section_header_bar(f"{s_idx:02d}", heading_txt, styles, accent=accent, soft_bg=soft_bg), Spacer(1, 5)])

            core = sec.get("core_rules") or []
            if core:
                core_html = "<br/>".join(f'<font color="{accent_hex}"><b>•</b></font> {_p(pt)}' for pt in core)
                story.extend([_callout_box("★ CORE PRINCIPLES & RULES", core_html, border=accent, bg=soft_bg, styles=styles, title_color=accent_hex), Spacer(1, 5)])

            if sec.get("explanation"):
                story.append(Paragraph(_p(sec["explanation"]), styles["Body"]))

            story.extend(_formula_grid(sec.get("key_formulas") or [], styles))

            mk = sec.get("must_know_card")
            if isinstance(mk, dict) and (mk.get("title") or mk.get("equation_or_statement")):
                story.extend([KeepTogether([_must_know_card(mk, styles)]), Spacer(1, 5)])

            kps = sec.get("key_points") or []
            if kps:
                story.append(Paragraph(f'<font color="{accent_hex}">KEY POINTS</font>', styles["SubH"]))
                for kp in kps:
                    story.append(Paragraph(f'<font color="{accent_hex}"><b>•</b></font> {_p(kp)}', styles["Bullet"]))
                story.append(Spacer(1, 4))

            ct = sec.get("comparison_table")
            if isinstance(ct, dict) and ct.get("columns"):
                cols = ct["columns"]
                crows = [[Paragraph(_p(c, False), styles["TblHead"]) for c in cols]]
                for row in ct.get("rows") or []:
                    if isinstance(row, list):
                        padded = (row + [""] * len(cols))[: len(cols)]
                        crows.append([Paragraph(_p(cell), styles["Small"]) for cell in padded])
                if len(crows) > 1:
                    if ct.get("title"):
                        story.append(Paragraph(f'<font color="{accent_hex}">{_p(ct["title"], False)}</font>', styles["SubH"]))
                    ctbl = Table(crows, colWidths=[176 * mm / len(cols)] * len(cols), repeatRows=1)
                    ctbl.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), accent),
                        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_SOFT),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, soft_bg]),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ]))
                    story.extend([ctbl, Spacer(1, 5)])

            ex = sec.get("worked_example")
            if isinstance(ex, dict) and ex.get("question"):
                story.extend([KeepTogether([_worked_example_card(ex, styles)]), Spacer(1, 5)])

            if sec.get("exam_trap"):
                story.extend([KeepTogether([_callout_box("▲ EXAM TRAP", _p(sec["exam_trap"]), border=CORAL, bg=BG_RED, styles=styles, title_color="#E11D48")]), Spacer(1, 4.5)])
            if sec.get("ncert_line"):
                story.extend([KeepTogether([_callout_box("■ NCERT GOLDEN LINE", _p(sec["ncert_line"]), border=GOLD, bg=BG_AMBER, styles=styles, title_color="#B45309")]), Spacer(1, 4.5)])
            if sec.get("how_exams_ask"):
                story.extend([KeepTogether([_callout_box("◆ HOW EXAMS ASK THIS", _p(sec["how_exams_ask"]), border=PURPLE, bg=BG_PURPLE, styles=styles, title_color="#7C3AED")]), Spacer(1, 4.5)])
            if sec.get("mnemonic"):
                story.extend([KeepTogether([_callout_box("✦ MNEMONIC / MEMORY TRICK", _p(sec["mnemonic"]), border=GREEN, bg=BG_GREEN, styles=styles, title_color="#059669")]), Spacer(1, 5)])

            pmcqs = sec.get("practice_mcqs") or []
            if pmcqs:
                story.append(Paragraph(f'<font color="{accent_hex}">PRACTICE — {_p(heading_txt.upper()[:46], False)} (NCERT → NEET)</font>', styles["SubH"]))
                for q in pmcqs:
                    if isinstance(q, dict) and q.get("question"):
                        q_counter += 1
                        ans, sol = _append_mcq_block(story, q, q_counter, styles, accent_hex=accent_hex)
                        all_ans_sols.append((q_counter, ans, sol))
                story.append(Spacer(1, 5))

        sec_num = len(sections) + 1
        if full_test:
            story.append(PageBreak())
            story.extend([_section_header_bar(f"{sec_num:02d}", "FULL CHAPTER TEST (MIXED NEET PRACTICE)", styles, accent=CORAL, soft_bg=BG_RED), Spacer(1, 5)])
            story.extend([_callout_box("⏱ HOW TO USE THIS TEST", "Set a timer: <b>1 minute per question</b>. Mark guesses, then check the Quick Answer Key and Solutions below.", border=GOLD, bg=BG_AMBER, styles=styles, title_color="#B45309"), Spacer(1, 6)])
            for q in full_test:
                if isinstance(q, dict) and q.get("question"):
                    q_counter += 1
                    ans, sol = _append_mcq_block(story, q, q_counter, styles, accent_hex="#E11D48")
                    all_ans_sols.append((q_counter, ans, sol))
            sec_num += 1

        if all_ans_sols:
            story.append(PageBreak())
            story.extend([_section_header_bar(f"{sec_num:02d}", "ANSWER KEY & QUICK SOLUTIONS", styles, accent=GREEN, soft_bg=BG_GREEN), Spacer(1, 5)])
            story.append(Paragraph('<font color="#059669">QUICK ANSWER KEY</font>', styles["SubH"]))
            ak_rows = []
            cols = 5
            for i in range(0, len(all_ans_sols), cols):
                row = []
                for j in range(cols):
                    if i + j < len(all_ans_sols):
                        qn, qa, _ = all_ans_sols[i + j]
                        row.append(Paragraph(f"<b>{qn}.</b> <font color='#059669'><b>{qa}</b></font>", styles["CenterBold"]))
                    else:
                        row.append("")
                ak_rows.append(row)
            ak_tbl = Table(ak_rows, colWidths=[35.2 * mm] * cols)
            ak_tbl.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.45, BORDER_SOFT),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [WHITE, BG_GREEN]),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
            ]))
            story.extend([ak_tbl, Spacer(1, 7), Paragraph('<font color="#059669">QUICK SOLUTIONS</font>', styles["SubH"])])
            for qn, qa, qs in all_ans_sols:
                story.append(Paragraph(f'<font color="#059669"><b>{qn}. ({qa})</b></font> {_p(qs)}', styles["Small"]))

    else:
        for g_idx, grp in enumerate(data.get("formula_groups") or [], 1):
            if not isinstance(grp, dict):
                continue
            accent, soft_bg, _ = SECTION_THEMES[(g_idx - 1) % len(SECTION_THEMES)]
            story.extend([_section_header_bar(f"{g_idx:02d}", str(grp.get("topic", "Formulas")), styles, accent=accent, soft_bg=soft_bg), Spacer(1, 5)])
            for f in grp.get("formulas") or []:
                if not isinstance(f, dict):
                    continue
                pr = str(f.get("priority", "IMPORTANT")).upper()
                bcol, bg = (GOLD, BG_AMBER) if pr == "HIGH" else (PEN_BLUE, BG_BLUE)
                body_lines = [f"<b>{_p(f.get('expression', ''), False)}</b>"]
                if f.get("short_derivation"):
                    body_lines.append(f"<b>Derivation:</b> {_p(f['short_derivation'])}")
                if f.get("special_cases"):
                    body_lines.append(f"<b>Shortcut / Note:</b> {_p(f['special_cases'])}")
                story.extend([KeepTogether([_callout_box(f"{f.get('name', 'Formula')} [{pr}]", "<br/>".join(body_lines), border=bcol, bg=bg, styles=styles)]), Spacer(1, 4.5)])

    story.extend([Spacer(1, 8), HRFlowable(width="100%", thickness=1.4, color=TEAL), Spacer(1, 4)])
    story.append(Paragraph(f"{BRAND_NAME}  •  STUDY SMART • REVISE FAST • CRACK NEET UG", styles["CenterBold"]))

    doc.build(story)
    return out_path


def create_pdf(topic: str, kind: str) -> tuple[Path, dict[str, Any]]:
    topic = " ".join(topic.split()).strip()
    if not topic or len(topic) > MAX_TOPIC_LENGTH:
        raise ValueError(f"Topic must be between 1 and {MAX_TOPIC_LENGTH} characters.")
    if kind not in {"formulasheet", "shortnotes"}:
        raise ValueError("Unsupported PDF type.")
    data = generate_content(topic, kind)
    title = str(data.get("title") or topic)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    kind_label = "Formula_Sheet" if kind == "formulasheet" else "QuickNotes_Booklet"
    path = OUTPUT_DIR / f"NEET_{_safe_filename(kind_label)}_{_safe_filename(title)}_Elisha_Musaddik_{stamp}.pdf"
    render_pdf(data, topic, kind, path)
    return path, data


async def create_pdf_async(topic: str, kind: str) -> tuple[Path, dict[str, Any]]:
    return await asyncio.to_thread(create_pdf, topic, kind)

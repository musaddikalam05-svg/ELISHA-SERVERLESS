"""ELISHA • MUSADDIK — Pro NEET Practice Question Bank PDF Generator (v6).

Upgrades in v6:
1. 1,000+ Question Scalable Engine:
   - Removed the old 6-attempt cap (which capped output around 134-150 Qs).
   - Uses Elisha's unified AI router (`groq_chat_completion` with dual-model 20b <-> 120b,
     org-aware TPM cooldown, automatic Groq->Gemini->Cloudflare failover, & manual switch).
   - Dynamic chapter subtopic planner + 12 rotating NEET question angles for high uniqueness up to 2,000 Qs.
   - Safe optional instant reuse of verified matching chapter MCQs from local `question_bank`.
   - Live progress callback (`progress_cb`) for real-time Telegram progress bar.
2. Coaching-Grade Booklet PDF UI (ReportLab + Bundled DejaVuSans):
   - Zero '■' boxes on ions/Greek/math (uses bundled app/assets/fonts/DejaVuSans*.ttf first).
   - High-contrast Indigo/Gold/Teal Cover + 4 Stat Cards + Difficulty Mix table.
   - Clean framed Question Cards: colored Q-number pill + Level/Type tag + concept chip +
     smart 2x2 / stacked Option Boxes with bold colored (A)/(B)/(C)/(D) labels.
   - Auto-Paginated Visual OMR Answer Key (100 Qs per sheet: 1-100, 101-200, ..., 901-1000)
     so 1,000+ Q PDFs NEVER crash with ReportLab LayoutError.
   - Crisp Solution + Red Exam-Trap Callout Cards + Weak-Spot Concept Finder.
"""
from __future__ import annotations

import asyncio
import base64
import html as _html
import json
import zlib
import logging
import math
import os
import random
import re
import sqlite3
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import NextPageTemplate
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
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

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = Path(os.getenv("ELISHA_STUDY_PDF_DIR", str(ROOT / "generated_study_pdfs")))
BRAND_NAME = "ELISHA • MUSADDIK"

# Modern Coaching Booklet Palette
NAVY = colors.HexColor("#0B1220")
INDIGO_DEEP = colors.HexColor("#1E1B4B")
INDIGO_MID = colors.HexColor("#312E81")
INK = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
WHITE = colors.white

TEAL = colors.HexColor("#0D9488")
TEAL_LIGHT = colors.HexColor("#14B8A6")
GREEN = colors.HexColor("#059669")
BLUE = colors.HexColor("#2563EB")
CORAL = colors.HexColor("#E11D48")
GOLD = colors.HexColor("#D97706")
GOLD_BRIGHT = colors.HexColor("#F59E0B")
PURPLE = colors.HexColor("#7C3AED")

BG_PALE = colors.HexColor("#F8FAFC")
BG_CARD = colors.HexColor("#FFFFFF")
BG_OPT = colors.HexColor("#F8FAFC")
BG_GREEN = colors.HexColor("#ECFDF5")
BG_TEAL = colors.HexColor("#F0FDFA")
BG_BLUE = colors.HexColor("#EFF6FF")
BG_AMBER = colors.HexColor("#FFFBEB")
BG_RED = colors.HexColor("#FFF1F2")
BG_PURPLE = colors.HexColor("#F5F3FF")

BORDER_SOFT = colors.HexColor("#CBD5E1")
BORDER_LIGHT = colors.HexColor("#E2E8F0")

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

# 12 distinct NEET micro-angles rotated across batches so 1,000 Qs stay deeply varied
_FOCUS_ANGLES: tuple[str, ...] = (
    "Direct NCERT factual lines, definitions, and exact values",
    "Conceptual application and cause-effect relationships",
    "Exceptions, anomalies, and comparative trends",
    "Statement I & Statement II evaluation",
    "Assertion (A) & Reason (R) logic questions",
    "Incorrect / NOT true / EXCEPT identification",
    "Quantitative numericals, ratios, and formula derivations",
    "Match the Columns (include complete List-I & List-II in question)",
    "Sequence, pathway, chronological order, or hierarchy",
    "Diagram/graph/experimental setup interpretation (text-described)",
    "How many of the given statements (1 to 4) are correct?",
    "Multi-concept NEET topper trap & PYQ-inspired synthesis",
)


_HTML_TAG_RE = re.compile(
    r"</?(?:span|div|p|font|strong|em|b|i|u|small|big|mark|code|pre|section|article|header|footer|table|tr|td|th|thead|tbody|ul|ol|li|a|img|h[1-6]|center|blockquote|hr)\b[^>]*>",
    re.IGNORECASE,
)


def _strip_raw_html(raw: str) -> str:
    """Strip leaked HTML tags like <span>...</span> while preserving <sup>/<sub> & line breaks."""
    s = str(raw or "")
    # Preserve genuine HTML <sup>/<sub> before stripping tags
    s = re.sub(r"<\s*sup\b[^>]*>(.*?)<\s*/\s*sup\s*>", r"^{\1}", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<\s*sub\b[^>]*>(.*?)<\s*/\s*sub\s*>", r"_{\1}", s, flags=re.IGNORECASE | re.DOTALL)
    # Convert line-break / block-end tags into newlines
    s = re.sub(r"<\s*br\s*/?\s*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<\s*/\s*(?:p|div|li|tr)\s*>", "\n", s, flags=re.IGNORECASE)
    # Remove <span>, </span>, <p>, <div>, <b>, etc. (never touches math like x < 5)
    s = _HTML_TAG_RE.sub("", s)
    # Decode HTML entities (&nbsp;, &amp;, &deg;, etc.)
    s = _html.unescape(s).replace("\xa0", " ")
    # Collapse excessive blank lines & trailing spaces
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def _clean_option_text(raw_opt: Any, opt_idx: int) -> str:
    """Clean an option while NEVER stripping Assertion '(A)' from options like '(A) is correct but (R) is not correct'."""
    s = _strip_raw_html(str(raw_opt or "")).strip()
    letter = "ABCD"[opt_idx] if 0 <= opt_idx < 4 else ""
    if letter:
        # For option (A) specifically, preserve Assertion '(A) is ... / (A) and (R)...'
        if letter == "A" and re.match(
            r"^\(A\)\s+(?:is|are|was|were|and|alone|only|true|false|correct|incorrect)\b",
            s,
            flags=re.IGNORECASE,
        ):
            pass
        else:
            s = re.sub(rf"^\(?{letter}[\)\.\:]\s+", "", s, flags=re.IGNORECASE)
    # Repair already-corrupted A-R options in DB like 'is correct but (R) is not correct'
    if re.match(r"^is\s+(?:not\s+)?correct\s+but\s+\(R\)", s, flags=re.IGNORECASE):
        s = "(A) " + s
    return s.strip()


def _clean_chem_math(raw: str) -> str:
    """Convert raw HTML, Unicode sup/sub & LaTeX into clean ReportLab XML with ZERO missing-glyph boxes."""
    txt = _strip_raw_html(str(raw or ""))
    txt = re.sub(r"\\text\{([^}]*)\}", r"\1", txt)
    txt = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", txt)
    txt = re.sub(r"\\frac\{([^}]*)\}\{([^}]*)\}", r"(\1)/(\2)", txt)
    txt = txt.replace("$", "")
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

    esc = escape(txt)
    esc = re.sub(
        r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+)",
        lambda m: f"<sup>{m.group(1).translate(_SUP_MAP)}</sup>",
        esc,
    )
    esc = re.sub(
        r"([₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₘ]+)",
        lambda m: f"<sub>{m.group(1).translate(_SUB_MAP)}</sub>",
        esc,
    )
    esc = re.sub(r"\^\{([^}]+)\}", r"<sup>\1</sup>", esc)
    esc = re.sub(r"_\{([^}]+)\}", r"<sub>\1</sub>", esc)
    esc = re.sub(r"\^(\-?\d+[+-]?|[+-])", r"<sup>\1</sup>", esc)
    esc = re.sub(r"(?<=[A-Za-z\)])_([A-Za-z0-9]{1,4})\b", r"<sub>\1</sub>", esc)
    esc = esc.replace("\\n", "<br/>").replace("\n", "<br/>")
    return esc


def _p(value: Any) -> str:
    if value is None:
        return "-"
    esc = _clean_chem_math(str(value))
    esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(r"(?<!\*)\*([^\*\n]{1,60})\*(?!\*)", r"<i>\1</i>", esc)
    return esc


def _safe_filename(topic: str, count: int) -> str:
    clean_topic = re.sub(r"[^A-Za-z0-9 _-]+", "", str(topic or "")).strip()
    clean_topic = re.sub(r"\s+", "_", clean_topic)[:48] or "NEET_Questions"
    suffix = "『𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴』"
    try:
        from app.rebrand.rebrand_pro import load_pro_config
        cfg = load_pro_config()
        if cfg.get("suffix_enabled", True) and cfg.get("filename_suffix"):
            suffix = str(cfg["filename_suffix"]).strip()
    except Exception:
        pass
    return f"{clean_topic}_{count}Q {suffix}.pdf"


# ============================================================
# UNIFIED AI JSON ENGINE (USES GROQ DUAL-MODEL + AUTO GEMINI/CF FAILOVER)
# ============================================================
def _strip_json(raw: str) -> str:
    txt = (raw or "").strip()
    txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*```$", "", txt)
    s = txt.find("{")
    e = txt.rfind("}")
    if s != -1 and e != -1 and e > s:
        txt = txt[s : e + 1]
    return txt.strip()


def _ai_json_sync(prompt: str, system_prompt: str, max_tokens: int = 6000) -> dict[str, Any]:
    """Call Elisha's unified AI router (`groq_chat_completion` -> 20b/120b -> Gemini -> Cloudflare)."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]
    last_err: Exception | None = None

    # 1. Primary path: unified groq_chat_completion (supports Dual-Model 20b<->120b + Auto Gemini/CF Failover + Manual Switch)
    for attempt in range(2):
        try:
            from app.services.groq_ai import groq_chat_completion
            model_choice = "openai/gpt-oss-20b" if attempt == 0 else "openai/gpt-oss-120b"
            resp = groq_chat_completion(
                messages=messages,
                model=model_choice,
                temperature=0.35 if attempt == 0 else 0.25,
                max_completion_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            content = str(resp.choices[0].message.content or "").strip()
            parsed = json.loads(_strip_json(content))
            if isinstance(parsed, dict):
                return parsed
            last_err = ValueError("AI returned non-dict JSON")
        except Exception as exc:
            last_err = exc
            # Brief pause only on JSON parse glitch
            if attempt == 0:
                time.sleep(0.6)
            continue

    # 2. Secondary explicit fallback: ask_ai (Gemini -> Cloudflare -> Groq)
    try:
        from app.services.ai_provider_router import ask_ai
        raw = ask_ai(
            prompt,
            system_prompt=system_prompt + "\nReturn ONLY valid JSON object without markdown fences.",
            max_completion_tokens=max_tokens,
            temperature=0.3,
            provider_order=("gemini", "cloudflare", "groq"),
            raise_on_unavailable=True,
        )
        parsed = json.loads(_strip_json(raw))
        if isinstance(parsed, dict):
            return parsed
    except Exception as exc2:
        last_err = exc2

    raise RuntimeError(f"AI question batch failed ({type(last_err).__name__ if last_err else 'Unknown'}: {str(last_err)[:140]})")


# ============================================================
# OPTIONAL INSTANT REUSE FROM LOCAL QUESTION BANK (ZERO TOKENS!)
# ============================================================
def _load_existing_bank_questions(topic: str, limit: int) -> tuple[str, list[dict[str, Any]]]:
    """Best-effort fetch of already-verified chapter MCQs from local SQLite question_bank."""
    if limit <= 0:
        return "NEET UG", []
    db_candidates = [
        ROOT / "elisha.db",
        ROOT / "app" / "data" / "elisha.db",
        ROOT / "data" / "elisha.db",
    ]
    t_norm = re.sub(r"\s+", " ", str(topic or "")).strip().lower()
    if len(t_norm) < 3:
        return "NEET UG", []

    for db_path in db_candidates:
        if not db_path.is_file():
            continue
        try:
            with sqlite3.connect(str(db_path), timeout=4) as conn:
                conn.row_factory = sqlite3.Row
                cols = {r[1] for r in conn.execute("PRAGMA table_info(question_bank)").fetchall()}
                required = {"chapter", "question_text", "option_a", "option_b", "option_c", "option_d", "correct_option"}
                if not required.issubset(cols):
                    continue
                sel_cols = ["subject", "chapter", "question_text", "option_a", "option_b", "option_c", "option_d", "correct_option"]
                if "explanation" in cols:
                    sel_cols.append("explanation")
                if "difficulty" in cols:
                    sel_cols.append("difficulty")
                if "question_type" in cols:
                    sel_cols.append("question_type")

                rows = conn.execute(
                    f"SELECT {', '.join(sel_cols)} FROM question_bank "
                    "WHERE LOWER(chapter) = ? OR LOWER(chapter) LIKE ? "
                    "ORDER BY RANDOM() LIMIT ?",
                    (t_norm, f"%{t_norm}%", limit),
                ).fetchall()
                if not rows:
                    continue

                detected_subj = "NEET UG"
                out: list[dict[str, Any]] = []
                for r in rows:
                    rdict = dict(r)
                    subj = str(rdict.get("subject") or "").strip()
                    if detected_subj == "NEET UG" and subj:
                        detected_subj = subj
                    qtext = _strip_raw_html(rdict.get("question_text") or "")
                    opts = [
                        _clean_option_text(rdict.get(k), oi)
                        for oi, k in enumerate(("option_a", "option_b", "option_c", "option_d"))
                    ]
                    ans = str(rdict.get("correct_option") or "").strip().upper()[:1]
                    if not qtext or any(not o for o in opts) or len({o.lower() for o in opts}) < 4 or ans not in {"A", "B", "C", "D"}:
                        continue
                    diff = str(rdict.get("difficulty") or "medium").lower()
                    if diff == "hard":
                        rc, lvl = "R4", 4
                    elif diff == "medium":
                        rc, lvl = "R3", 3
                    else:
                        rc, lvl = "R2", 2
                    qtype = str(rdict.get("question_type") or "NCERT VERIFIED").upper()[:24]
                    expl = str(rdict.get("explanation") or "Verified against NCERT standard concepts.").strip()
                    out.append({
                        "round": rc,
                        "level": lvl,
                        "type": qtype,
                        "question": qtext,
                        "options": opts,
                        "answer": ans,
                        "solution": expl,
                        "trap": "Read every keyword and NCERT exception carefully before locking your OMR bubble.",
                        "concept": str(rdict.get("chapter") or topic).strip()[:65],
                    })
                if out:
                    return detected_subj, out
        except Exception:
            continue
    return "NEET UG", []


# ============================================================
# SCALABLE 1,000+ QUESTION GENERATION ENGINE
# ============================================================
def _split_rounds(total: int) -> tuple[int, int, int]:
    r4 = max(2, round(total * 0.15)) if total >= 12 else max(1, total // 5)
    r2 = round((total - r4) * 0.47)
    r3 = total - r2 - r4
    if r3 < 1 and r2 > 1:
        r2 -= 1
        r3 += 1
    return r2, r3, r4


_BOILERPLATE_WORDS = frozenset({
    "which", "following", "statement", "statements", "correct", "incorrect",
    "about", "given", "below", "true", "false", "choose", "option", "options",
    "answer", "above", "light", "assertion", "reason", "match", "list",
    "column", "from", "codes", "select", "identify", "among", "these", "with",
    "respect", "regarding", "find", "value", "calculate", "determine",
})


def _stem_fingerprint(qtext: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", " ", str(qtext or "").lower()).strip()
    return norm[:160]


def _stem_signature(qtext: str) -> tuple[set[str], tuple[str, ...]]:
    low = str(qtext or "").lower()
    toks = {w for w in re.findall(r"[a-z]{3,}", low) if w not in _BOILERPLATE_WORDS}
    nums = tuple(re.findall(r"\d+(?:\.\d+)?", low)[:8])
    return toks, nums


def _is_duplicate_stem(
    qtext: str,
    seen_fps: set[str],
    seen_sigs: list[tuple[set[str], tuple[str, ...]]],
) -> bool:
    fp = _stem_fingerprint(qtext)
    if not fp or fp in seen_fps:
        return True
    toks, nums = _stem_signature(qtext)
    if len(toks) >= 6:
        for old_toks, old_nums in seen_sigs[-180:]:
            if not old_toks:
                continue
            # Different numerical parameters in a numerical MCQ -> distinct question!
            if nums and old_nums and nums != old_nums:
                continue
            inter = len(toks & old_toks)
            if inter == 0:
                continue
            union = len(toks | old_toks)
            if union > 0 and (inter / union) >= 0.90:
                return True
    return False


def _plan_subtopics_sync(topic: str, target_count: int) -> tuple[str, list[str]]:
    """For large papers (count >= 40), ask AI for 10-16 distinct NCERT subtopics to maximize diversity."""
    if target_count < 40:
        return "NEET UG", [topic]
    n_sub = min(16, max(8, target_count // 50 + 6))
    sys_p = "You are a NEET UG curriculum planner. Return ONLY valid JSON."
    usr_p = (
        f"Break the NEET UG chapter/topic {topic!r} into {n_sub} distinct, non-overlapping NCERT subtopics.\n"
        'Return JSON: {"subject": "Physics/Physical Chemistry/Inorganic Chemistry/Organic Chemistry/Botany/Zoology", "subtopics": ["subtopic 1", "..."]}'
    )
    try:
        res = _ai_json_sync(usr_p, sys_p, max_tokens=900)
        subj = str(res.get("subject") or "NEET UG").strip()
        subs = [str(x).strip() for x in (res.get("subtopics") or []) if str(x).strip()]
        if len(subs) >= 3:
            return subj, subs[:16]
    except Exception:
        pass
    return "NEET UG", [topic]


def _generate_batch_sync(
    topic: str,
    subtopic: str,
    focus_angle: str,
    round_code: str,
    round_title: str,
    level_num: int,
    batch_count: int,
    avoid_stems: list[str],
    batch_seed: int,
) -> tuple[str, list[dict[str, Any]]]:
    system_prompt = (
        "You are an expert NEET UG question-bank author creating 100% NCERT-aligned, exam-ready MCQs.\n"
        "STRICT QUALITY RULES:\n"
        "1. Verify every fact & calculation so the EXACT answer appears in `options` and matches `answer` (A/B/C/D).\n"
        "2. All 4 options MUST be distinct and plausible.\n"
        "3. For MATCH THE COLUMNS, write BOTH List-I and List-II completely inside `question`.\n"
        "4. Never output raw LaTeX backslashes like \\times or \\text; write clean notation like Fe^3+, H_2O, ΔG°, 10^-5.\n"
        "5. Keep solutions concise, crystal-clear (1-3 sentences) and include a sharp 1-line `trap`.\n"
        "6. Return ONLY valid JSON. Zero markdown fences."
    )
    if level_num == 2:
        diff_desc = "NEET Standard — NCERT direct facts, definitions, exceptions, and clean applications."
    elif level_num == 3:
        diff_desc = "NEET Tough — Statement I/II, Assertion-Reason, look-alike options, and two-step thinking."
    else:
        diff_desc = "Rank Booster — multi-concept numericals, tricky exceptions, and topper-level analytical MCQs."

    avoid_note = ""
    if avoid_stems:
        avoid_note = "\nAvoid repeating any of these recent stems: " + " | ".join(s[:55] for s in avoid_stems[-14:])

    prompt = (
        f"Generate EXACTLY {batch_count} brand-new, unique NEET UG MCQs (Batch #{batch_seed}).\n"
        f"Chapter: {topic!r}\n"
        f"Focused Subtopic: {subtopic!r}\n"
        f"Primary Question Style Angle: {focus_angle}\n"
        f"Round: {round_code} — {round_title} (LEVEL {level_num})\n"
        f"Difficulty: {diff_desc}{avoid_note}\n\n"
        'Return JSON: {"subject": "Physics/Chemistry/Botany/Zoology", "questions": [{"type": "NCERT DIRECT", "question": "...", "options": ["...", "...", "...", "..."], "answer": "A", "solution": "...", "trap": "...", "concept": "..."}]}'
    )

    res = _ai_json_sync(prompt, system_prompt, max_tokens=6200)
    subject = str(res.get("subject") or "NEET UG").strip()
    clean: list[dict[str, Any]] = []
    for q in res.get("questions") or []:
        if not isinstance(q, dict):
            continue
        qtext = _strip_raw_html(q.get("question") or "")
        qtype = str(q.get("type") or "CONCEPTUAL").upper()[:24]
        opts = q.get("options")
        ans = str(q.get("answer") or "").strip().upper()[:1]
        if not qtext or not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
            continue
        if "MATCH" in qtype and not any(k in qtext.lower() for k in ("list-i", "column i", "list i", "column 1", "a.")):
            continue
        clean_opts = [_clean_option_text(o, oi) for oi, o in enumerate(opts)]
        if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
            continue
        if "DIAGRAM" in qtype:
            qtype = "CONCEPTUAL"
        clean_opts, ans = _shuffle_mcq_options(clean_opts, ans, qtype)
        clean.append({
            "round": round_code,
            "level": level_num,
            "type": qtype,
            "question": qtext,
            "options": clean_opts,
            "answer": ans,
            "solution": str(q.get("solution") or "Verify directly against NCERT.").strip(),
            "trap": str(q.get("trap") or "Read all 4 options carefully before marking.").strip(),
            "concept": str(q.get("concept") or subtopic or topic).strip()[:65],
        })
    return subject, clean


ProgressCallback = Callable[[int, int, str], Awaitable[None]]


# ELISHA_NCERT_DIAGRAM_FIB_V62
# ELISHA_DIAGRAM_GUARANTEE_V64
def _shuffle_mcq_options(opts: list[str], ans: str, qtype: str = "") -> tuple[list[str], str]:
    # Randomly shuffle 4 MCQ options and remap ans (A/B/C/D) cleanly.
    # Skips shuffling for fixed-order Assertion-Reason / Statement I-II / "All of the above".
    if not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
        return opts, ans
    low_joined = " ".join(o.lower() for o in opts)
    if any(k in low_joined for k in ("all of the above", "none of the above", "both (a) and (b)", "both a and b", "statement i", "assertion", "both (a) and (r)")):
        return opts, ans
    if "ASSERTION" in qtype.upper():
        return opts, ans
    correct_txt = opts["ABCD".index(ans)]
    shuffled = list(opts)
    random.shuffle(shuffled)
    new_ans = "ABCD"[shuffled.index(correct_txt)]
    return shuffled, new_ans


def _generate_dynamic_diagram_batch_sync(
    topic: str,
    need_count: int,
    avoid_stems: list[str],
    ncert_excerpt: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    # Layer 2 Universal NCERT Schematic Diagram Generator (Zero-Miss 5% Guarantee).
    # Every spec is render-tested via render_dynamic_diagram() before acceptance!
    from app.services.ncert_diagram_bank import render_dynamic_diagram

    system_prompt = (
        "You are an expert NEET UG NCERT author creating VISUAL DIAGRAM-BASED MCQs with clean parametric vector schematic specs.\n"
        "For EVERY question, you MUST include a `diagram_spec` JSON object using ONE of these 4 exact templates:\n"
        "1. `cycle`: {\"template\":\"cycle\", \"title\":\"NCERT Schematic — ...\", \"center\":\"Cycle Name\", \"nodes\":[{\"label\":\"Start\",\"badge\":\"\"}, {\"label\":\"?\",\"badge\":\"A\"}, {\"label\":\"Mid\",\"badge\":\"\"}, {\"label\":\"?\",\"badge\":\"B\"}]}\n"
        "   (3 to 5 nodes; use \"?\" with badge A/B/C/D for blinded nodes the student must identify!)\n"
        "2. `flowchart`: {\"template\":\"flowchart\", \"title\":\"NCERT Pathway — ...\", \"note\":\"short hint\", \"steps\":[{\"label\":\"Step 1\",\"sub\":\"detail\"}, {\"label\":\"?\",\"badge\":\"A\"}, {\"label\":\"Step 3\",\"sub\":\"\"}, {\"label\":\"?\",\"badge\":\"B\"}]}\n"
        "   (3 to 5 steps; label <= 16 chars; use \"?\" with badge A/B/C/D for blinded boxes!)\n"
        "3. `xy_graph`: {\"template\":\"xy_graph\", \"title\":\"NCERT Graph — ...\", \"xlabel\":\"X-axis\", \"ylabel\":\"Y-axis\", \"curves\":[{\"shape\":\"sigmoid\",\"badge\":\"A\"}, {\"shape\":\"exponential\",\"badge\":\"B\"}]}\n"
        "   (1 to 3 curves; shape MUST be one of: linear_up, linear_down, exponential, sigmoid, plateau, bell, hyperbola, parabola_down, flat)\n"
        "4. `layers`: {\"template\":\"layers\", \"style\":\"concentric\", \"title\":\"NCERT Cross-Section — ...\", \"layers\":[{\"badge\":\"A\"}, {\"badge\":\"B\"}, {\"badge\":\"C\"}, {\"badge\":\"D\"}]}\n"
        "   (3 to 5 layers; style = \"concentric\" or \"stacked\"; outer/top first!)\n"
        "STRICT RULES:\n"
        "- The question MUST ask students to identify or interpret the blinded labels A, B, (C, D) shown in the diagram!\n"
        "- Keep diagram labels ultra-short (<= 16 chars) and 100% NCERT-accurate.\n"
        "- Provide 4 distinct options (A/B/C/D), verified `answer`, crisp `solution`, and 1-line `trap`.\n"
        "- Return ONLY valid JSON with zero markdown fences."
    )
    ref_section = ""
    if ncert_excerpt:
        ref_section = f"\nUse these NCERT chapter lines to pick authentic pathways/cycles/structures:\n---\n{ncert_excerpt[:2200]}\n---\n"
    avoid_note = ""
    if avoid_stems:
        avoid_note = "\nAvoid repeating: " + " | ".join(s[:45] for s in avoid_stems[-8:])

    prompt = (
        f"Generate EXACTLY {need_count} unique NEET UG VISUAL DIAGRAM-BASED MCQs with `diagram_spec`.\n"
        f"Chapter: {topic!r}\n"
        f"Use varied templates across the {need_count} questions (mix flowchart, cycle, xy_graph, layers as appropriate for this chapter).{ref_section}{avoid_note}\n\n"
        'Return JSON: {"subject": "Physics/Chemistry/Botany/Zoology", "questions": [{"type": "DIAGRAM BASED", "diagram_spec": {...}, "question": "Study the given NCERT schematic diagram and identify A and B...", "options": ["...", "...", "...", "..."], "answer": "A", "solution": "...", "trap": "...", "concept": "..."}]}'
    )

    res = _ai_json_sync(prompt, system_prompt, max_tokens=5600)
    subject = str(res.get("subject") or "NEET UG").strip()
    clean: list[dict[str, Any]] = []
    for q in res.get("questions") or []:
        if not isinstance(q, dict):
            continue
        spec = q.get("diagram_spec")
        if not isinstance(spec, dict) or render_dynamic_diagram(spec) is None:
            continue
        qtext = _strip_raw_html(q.get("question") or "")
        opts = q.get("options")
        ans = str(q.get("answer") or "").strip().upper()[:1]
        if not qtext or not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
            continue
        clean_opts = [_clean_option_text(o, oi) for oi, o in enumerate(opts)]
        if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
            continue
        clean_opts, ans = _shuffle_mcq_options(clean_opts, ans, "DIAGRAM BASED")
        clean.append({
            "round": "R2",
            "level": 2,
            "type": "DIAGRAM BASED",
            "diagram_spec": spec,
            "question": qtext,
            "options": clean_opts,
            "answer": ans,
            "solution": str(q.get("solution") or "Verify labelled steps/features directly against NCERT.").strip(),
            "trap": str(q.get("trap") or "Trace the exact order/direction of labels A, B, C, D in the figure.").strip(),
            "concept": str(q.get("concept") or topic).strip()[:65],
        })
    return subject, clean


def _generate_fib_batch_sync(
    topic: str,
    round_code: str,
    round_title: str,
    level_num: int,
    fib_count: int,
    avoid_stems: list[str],
    ncert_excerpt: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    system_prompt = (
        "You are an expert NEET UG NCERT author creating 100% NCERT-line FILL IN THE BLANKS MCQs.\n"
        "STRICT RULES:\n"
        "1. Every question MUST be an exact NCERT factual statement with 1 or 2 clearly marked blanks using `________` (or `(i) ________ ... (ii) ________`).\n"
        "2. All 4 options (A/B/C/D) MUST be distinct, concise, and fill the exact blank(s) cleanly in order (separated by ` ; ` if 2 blanks).\n"
        "3. Start each stem with `Fill in the blank(s): ` and verify that `answer` (A/B/C/D) matches the scientifically accurate NCERT term(s).\n"
        "4. Never output raw LaTeX backslashes; write clean notation like H_2O, Fe^3+, CO_2, ΔG°.\n"
        "5. Return ONLY valid JSON with zero markdown fences."
    )
    ref_section = ""
    if ncert_excerpt:
        ref_section = f"\nUse these authentic NCERT chapter excerpts as primary source:\n---\n{ncert_excerpt[:2600]}\n---\n"
    avoid_note = ""
    if avoid_stems:
        avoid_note = "\nAvoid repeating: " + " | ".join(s[:50] for s in avoid_stems[-10:])

    prompt = (
        f"Generate EXACTLY {fib_count} unique NEET NCERT FILL IN THE BLANKS MCQs.\n"
        f"Chapter: {topic!r}\n"
        f"Round: {round_code} — {round_title} (LEVEL {level_num}){ref_section}{avoid_note}\n\n"
        'Return JSON: {"subject": "Physics/Chemistry/Botany/Zoology", "questions": [{"type": "FILL IN THE BLANKS", "question": "Fill in the blank(s): ... (i) ________ ... (ii) ________ ...", "options": ["term1 ; term2", "term3 ; term4", "term5 ; term6", "term7 ; term8"], "answer": "B", "solution": "...", "trap": "...", "concept": "..."}]}'
    )
    res = _ai_json_sync(prompt, system_prompt, max_tokens=4800)
    subject = str(res.get("subject") or "NEET UG").strip()
    clean: list[dict[str, Any]] = []
    for q in res.get("questions") or []:
        if not isinstance(q, dict):
            continue
        qtext = _strip_raw_html(q.get("question") or "")
        opts = q.get("options")
        ans = str(q.get("answer") or "").strip().upper()[:1]
        if not qtext or "___" not in qtext or not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
            continue
        clean_opts = [_clean_option_text(o, oi) for oi, o in enumerate(opts)]
        if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
            continue
        clean_opts, ans = _shuffle_mcq_options(clean_opts, ans, "FILL IN THE BLANKS")
        clean.append({
            "round": round_code,
            "level": level_num,
            "type": "FILL IN THE BLANKS",
            "question": qtext,
            "options": clean_opts,
            "answer": ans,
            "solution": str(q.get("solution") or "Direct NCERT factual line.").strip(),
            "trap": str(q.get("trap") or "Check exact NCERT terminology and order of blanks (i) & (ii).").strip(),
            "concept": str(q.get("concept") or topic).strip()[:65],
        })
    return subject, clean


def _build_diagram_flowable(q: dict[str, Any]):
    img_path = q.get("diagram_image_path")
    if img_path and Path(str(img_path)).is_file():
        try:
            from PIL import Image as PILImage
            with PILImage.open(str(img_path)) as im:
                iw, ih = im.size
            max_w, max_h = 152 * mm, 64 * mm
            scale = min(max_w / max(iw, 1), max_h / max(ih, 1))
            rl_img = RLImage(str(img_path), width=iw * scale, height=ih * scale)
            rl_img.hAlign = "CENTER"
            return rl_img
        except Exception:
            pass
    did = q.get("diagram_id")
    if did:
        try:
            from app.services.ncert_diagram_bank import render_diagram_drawing
            drw = render_diagram_drawing(str(did))
            if drw is not None:
                drw.hAlign = "CENTER"
                return drw
        except Exception:
            pass
    dspec = q.get("diagram_spec")
    if isinstance(dspec, dict):
        try:
            from app.services.ncert_diagram_bank import render_dynamic_diagram
            drw = render_dynamic_diagram(dspec)
            if drw is not None:
                drw.hAlign = "CENTER"
                return drw
        except Exception:
            pass
    return None


# ELISHA_MULTISTATEMENT_ROUNDWISE_V63
def _generate_multistatement_batch_sync(
    topic: str,
    round_code: str,
    round_title: str,
    level_num: int,
    ms_count: int,
    avoid_stems: list[str],
    ncert_excerpt: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    if round_code == "R2":
        style_guide = (
            "ROUND R2 (NEET Standard) — Generate NTA 'Statement I & Statement II' MCQs.\n"
            "Format EVERY question stem as:\n"
            "Given below are two statements:\n"
            "Statement I: <clear NCERT factual statement>\n"
            "Statement II: <second clear NCERT factual statement>\n"
            "In the light of the above statements, choose the correct answer from the options given below:\n"
            "Options MUST be the standard NTA 4 choices:\n"
            "1. Both Statement I and Statement II are correct\n"
            "2. Both Statement I and Statement II are incorrect\n"
            "3. Statement I is correct but Statement II is incorrect\n"
            "4. Statement I is incorrect but Statement II is correct"
        )
    elif round_code == "R3":
        style_guide = (
            "ROUND R3 (NEET Tough) — Generate 4-Statement Combination MCQs.\n"
            "Format EVERY question stem as:\n"
            "Consider the following statements regarding <concept>:\n"
            "(i) <statement 1>\n"
            "(ii) <statement 2>\n"
            "(iii) <statement 3>\n"
            "(iv) <statement 4>\n"
            "Which of the above statements are correct? (or incorrect)\n"
            "Options MUST list distinct subsets like: '(i) and (iii) only', '(ii) and (iv) only', '(i), (ii) and (iii) only', '(i), (iii) and (iv) only'."
        )
    else:
        style_guide = (
            "ROUND R4 (Rank Booster) — Generate NTA Topper-Level 4 or 5-Statement Count MCQs.\n"
            "Format EVERY question stem as:\n"
            "Read the following statements carefully:\n"
            "(i) <subtle NCERT fact or trap>\n"
            "(ii) <subtle NCERT fact or trap>\n"
            "(iii) <subtle NCERT fact or trap>\n"
            "(iv) <subtle NCERT fact or trap>\n"
            "(v) <subtle NCERT fact or trap>\n"
            "How many of the above statements are CORRECT? (or INCORRECT)\n"
            "Options MUST be distinct counts like: 'Only two', 'Only three', 'Only four', 'All five'."
        )

    system_prompt = (
        "You are an expert NTA NEET UG paper setter crafting 100% NCERT-accurate MULTI-STATEMENT MCQs.\n"
        f"{style_guide}\n"
        "STRICT VERIFICATION RULES:\n"
        "1. Verify EVERY single statement (i)-(v) or Statement I/II against NCERT before counting/picking `answer` (A/B/C/D).\n"
        "2. In `solution`, briefly mark EACH statement as Correct/Incorrect so the student sees exact proof.\n"
        "3. Never output raw LaTeX backslashes; use clean symbols like H_2O, CO_2, Fe^3+, ΔG°.\n"
        "4. All 4 options MUST be distinct. Return ONLY valid JSON with zero markdown fences."
    )
    ref_section = ""
    if ncert_excerpt:
        ref_section = f"\nPrimary NCERT chapter reference:\n---\n{ncert_excerpt[:2400]}\n---\n"
    avoid_note = ""
    if avoid_stems:
        avoid_note = "\nAvoid repeating: " + " | ".join(s[:48] for s in avoid_stems[-10:])

    prompt = (
        f"Generate EXACTLY {ms_count} unique NEET NCERT MULTI-STATEMENT MCQs.\n"
        f"Chapter: {topic!r}\n"
        f"Round: {round_code} — {round_title} (LEVEL {level_num}){ref_section}{avoid_note}\n\n"
        'Return JSON: {"subject": "Physics/Chemistry/Botany/Zoology", "questions": [{"type": "MULTI-STATEMENT", "question": "...", "options": ["...", "...", "...", "..."], "answer": "C", "solution": "(i) Correct... (ii) Incorrect...", "trap": "...", "concept": "..."}]}'
    )
    res = _ai_json_sync(prompt, system_prompt, max_tokens=5600)
    subject = str(res.get("subject") or "NEET UG").strip()
    clean: list[dict[str, Any]] = []
    for q in res.get("questions") or []:
        if not isinstance(q, dict):
            continue
        qtext = _strip_raw_html(q.get("question") or "")
        opts = q.get("options")
        ans = str(q.get("answer") or "").strip().upper()[:1]
        if not qtext or not isinstance(opts, list) or len(opts) != 4 or ans not in {"A", "B", "C", "D"}:
            continue
        low_q = qtext.lower()
        has_multi_markers = (
            ("statement i" in low_q and "statement ii" in low_q)
            or ("(i)" in low_q and "(ii)" in low_q)
            or ("a." in low_q and "b." in low_q and "c." in low_q)
        )
        if not has_multi_markers:
            continue
        clean_opts = [_clean_option_text(o, oi) for oi, o in enumerate(opts)]
        if any(not o for o in clean_opts) or len({o.lower() for o in clean_opts}) < 4:
            continue
        clean.append({
            "round": round_code,
            "level": level_num,
            "type": "MULTI-STATEMENT",
            "question": qtext,
            "options": clean_opts,
            "answer": ans,
            "solution": str(q.get("solution") or "Verify each statement individually against NCERT.").strip(),
            "trap": str(q.get("trap") or "Check subtle qualifier words like 'only', 'always', 'all', 'never' in each statement.").strip(),
            "concept": str(q.get("concept") or topic).strip()[:65],
        })
    return subject, clean


def _split_round_quota(total_q: int, r2_cap: int, r3_cap: int, r4_cap: int) -> dict[str, int]:
    if total_q <= 0:
        return {"R2": 0, "R3": 0, "R4": 0}
    caps = {"R2": max(0, r2_cap), "R3": max(0, r3_cap), "R4": max(0, r4_cap)}
    out = {"R2": 0, "R3": 0, "R4": 0}
    order = ["R2", "R3", "R4"]
    rem = total_q
    idx = 0
    while rem > 0 and any(out[k] < caps[k] for k in order):
        rk = order[idx % 3]
        if out[rk] < caps[rk]:
            out[rk] += 1
            rem -= 1
        idx += 1
    return out


async def generate_questions(
    topic: str,
    count: int,
    progress_cb: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Generate up to 2,000 unique NEET MCQs cleanly across R2/R3/R4 with zero artificial 150-Q ceiling."""
    r2_target, r3_target, r4_target = _split_rounds(count)
    round_targets = {"R2": r2_target, "R3": r3_target, "R4": r4_target}
    round_meta = {
        "R2": ("NEET Standard", 2),
        "R3": ("NEET Tough", 3),
        "R4": ("Rank Booster", 4),
    }

    buckets: dict[str, list[dict[str, Any]]] = {"R2": [], "R3": [], "R4": []}
    seen_fps: set[str] = set()
    seen_token_sets: list[set[str]] = []
    recent_stems: list[str] = []
    from app.services.ncert_diagram_bank import infer_explicit_subject as _infer_exp_subj, subject_compatible as _subj_compat
    _explicit_subject = _infer_exp_subj(topic)
    detected_subject = _explicit_subject or "NEET UG"

    async def _report(stage: str) -> None:
        if progress_cb is not None:
            done_now = sum(len(v) for v in buckets.values())
            try:
                await progress_cb(done_now, count, stage)
            except Exception:
                pass

    # 0A. Proportional NCERT Diagram-Based Questions (~8%, e.g. 8 per 100 Qs; auto-adjusts & balances across R2/R3/R4!)
    diagram_count_added = 0
    diagram_ideal_target = 0
    load_ncert_reference_excerpt = None
    ncert_excerpt = ""
    try:
        from app.services.ncert_diagram_bank import select_diagram_questions, load_ncert_reference_excerpt
        ncert_excerpt = load_ncert_reference_excerpt(topic) if callable(load_ncert_reference_excerpt) else ""
        diag_qs, diagram_ideal_target = select_diagram_questions(topic, count)
        min_diag_target = max(1, round(count * 0.05)) if count >= 10 else (1 if count >= 5 else 0)
        if len(diag_qs) < min_diag_target:
            need_dyn = min_diag_target - len(diag_qs)
            try:
                d_subj, dyn_qs = await asyncio.to_thread(
                    _generate_dynamic_diagram_batch_sync,
                    topic,
                    min(need_dyn + 1, 8),
                    [q["question"] for q in diag_qs],
                    ncert_excerpt,
                )
                if detected_subject == "NEET UG" and d_subj and d_subj != "NEET UG":
                    detected_subject = d_subj
                for dq_dyn in dyn_qs:
                    if len(diag_qs) >= min_diag_target:
                        break
                    diag_qs.append(dq_dyn)
            except Exception as _dyn_exc:
                logger.warning("Dynamic parametric diagram top-up skipped: %s", _dyn_exc)
        # Distribute verified diagrams round-wise (R2 -> R3 -> R4) so every round gets diagrams when >= 3 exist!
        diag_round_order = ["R2", "R3", "R4"]
        for d_idx, dq in enumerate(diag_qs):
            pref_rc = dq.get("round") if (len(diag_qs) < 3 and dq.get("round") in buckets) else diag_round_order[d_idx % 3]
            dest_rc = pref_rc if len(buckets[pref_rc]) < round_targets[pref_rc] else next(
                (k for k in ("R2", "R3", "R4") if len(buckets[k]) < round_targets[k]),
                None,
            )
            if dest_rc is None:
                break
            if _is_duplicate_stem(dq["question"], seen_fps, seen_token_sets):
                continue
            dq["round"] = dest_rc
            dq["level"] = round_meta[dest_rc][1]
            if detected_subject == "NEET UG" and dq.get("subject"):
                detected_subject = str(dq["subject"])
            seen_fps.add(_stem_fingerprint(dq["question"]))
            seen_token_sets.append(_stem_signature(dq["question"]))
            recent_stems.append(dq["question"][:65])
            buckets[dest_rc].append(dq)
            diagram_count_added += 1
        if diagram_count_added > 0:
            await _report(f"Added {diagram_count_added} verified NCERT Diagram-Based Qs across rounds...")
    except Exception as _dexc:
        logger.warning("NCERT diagram injection skipped: %s", _dexc)

    # 0B. Proportional NCERT Fill in the Blanks (~12% total, distributed across ALL 3 rounds: R2, R3, R4!)
    fib_count_added = 0
    fib_target = min(max(3 if count >= 15 else 1, round(count * 0.12)), max(1, count - diagram_count_added - 3)) if count >= 8 else 0
    if fib_target > 0:
        try:
            fib_plan = _split_round_quota(
                fib_target,
                round_targets["R2"] - len(buckets["R2"]),
                round_targets["R3"] - len(buckets["R3"]),
                round_targets["R4"] - len(buckets["R4"]),
            )
            for fib_rc in ("R2", "R3", "R4"):
                want_rc = fib_plan[fib_rc]
                if want_rc <= 0:
                    continue
                ftitle, flvl = round_meta[fib_rc]
                rem_rc = want_rc
                for _attempt in range(max(1, (want_rc + 9) // 10 + 1)):
                    if rem_rc <= 0 or len(buckets[fib_rc]) >= round_targets[fib_rc]:
                        break
                    chunk_n = min(10, rem_rc, round_targets[fib_rc] - len(buckets[fib_rc]))
                    f_subj, f_batch = await asyncio.to_thread(
                        _generate_fib_batch_sync,
                        topic, fib_rc, ftitle, flvl, chunk_n, list(recent_stems), ncert_excerpt,
                    )
                    if detected_subject == "NEET UG" and f_subj and f_subj != "NEET UG":
                        detected_subject = f_subj
                    got_any = 0
                    for fq in f_batch:
                        if rem_rc <= 0 or len(buckets[fib_rc]) >= round_targets[fib_rc]:
                            break
                        if _is_duplicate_stem(fq["question"], seen_fps, seen_token_sets):
                            continue
                        seen_fps.add(_stem_fingerprint(fq["question"]))
                        seen_token_sets.append(_stem_signature(fq["question"]))
                        recent_stems.append(fq["question"][:65])
                        buckets[fib_rc].append(fq)
                        fib_count_added += 1
                        rem_rc -= 1
                        got_any += 1
                    if got_any == 0:
                        break
            if fib_count_added > 0:
                await _report(f"Added {fib_count_added} NCERT Fill-in-the-Blanks Qs (R2/R3/R4)...")
        except Exception as _fexc:
            logger.warning("NCERT Fill-in-the-Blanks generation skipped: %s", _fexc)

    # 0C. Proportional Round-Wise Multi-Statement Questions (~18% total, EVERY round R2/R3/R4!)
    #     R2: Statement I/II | R3: 4-Statement (i)-(iv) | R4: 4-5 Statement "How many correct?"
    ms_count_added = 0
    ms_target = min(max(3 if count >= 12 else 1, round(count * 0.18)), max(1, count - diagram_count_added - fib_count_added - 2)) if count >= 6 else 0
    if ms_target > 0:
        try:
            ms_plan = _split_round_quota(
                ms_target,
                round_targets["R2"] - len(buckets["R2"]),
                round_targets["R3"] - len(buckets["R3"]),
                round_targets["R4"] - len(buckets["R4"]),
            )
            for ms_rc in ("R2", "R3", "R4"):
                want_rc = ms_plan[ms_rc]
                if want_rc <= 0:
                    continue
                mtitle, mlvl = round_meta[ms_rc]
                rem_rc = want_rc
                for _attempt in range(max(1, (want_rc + 7) // 8 + 1)):
                    if rem_rc <= 0 or len(buckets[ms_rc]) >= round_targets[ms_rc]:
                        break
                    chunk_n = min(8, rem_rc, round_targets[ms_rc] - len(buckets[ms_rc]))
                    m_subj, m_batch = await asyncio.to_thread(
                        _generate_multistatement_batch_sync,
                        topic, ms_rc, mtitle, mlvl, chunk_n, list(recent_stems), ncert_excerpt,
                    )
                    if detected_subject == "NEET UG" and m_subj and m_subj != "NEET UG":
                        detected_subject = m_subj
                    got_any = 0
                    for mq in m_batch:
                        if rem_rc <= 0 or len(buckets[ms_rc]) >= round_targets[ms_rc]:
                            break
                        if _is_duplicate_stem(mq["question"], seen_fps, seen_token_sets):
                            continue
                        seen_fps.add(_stem_fingerprint(mq["question"]))
                        seen_token_sets.append(_stem_signature(mq["question"]))
                        recent_stems.append(mq["question"][:65])
                        buckets[ms_rc].append(mq)
                        ms_count_added += 1
                        rem_rc -= 1
                        got_any += 1
                    if got_any == 0:
                        break
            if ms_count_added > 0:
                await _report(f"Added {ms_count_added} Round-Wise Multi-Statement Qs (R2/R3/R4)...")
        except Exception as _mexc:
            logger.warning("Multi-Statement generation skipped: %s", _mexc)

    # 1. Fast zero-token seed from local verified question_bank (up to 65% of each round if available)
    bank_subj, bank_qs = await asyncio.to_thread(_load_existing_bank_questions, topic, count)
    if _explicit_subject and bank_subj and bank_subj != 'NEET UG' and not _subj_compat(_explicit_subject, bank_subj):
        bank_qs = []
    if not _explicit_subject and bank_subj and bank_subj != "NEET UG":
        detected_subject = bank_subj
    for item in bank_qs:
        rc = item.get("round", "R2")
        if rc not in buckets:
            rc = "R2"
        # Fill requested round first; overflow into any round still needing questions
        dest_rc = rc if len(buckets[rc]) < round_targets[rc] else next(
            (k for k in ("R2", "R3", "R4") if len(buckets[k]) < round_targets[k]),
            None,
        )
        if dest_rc is None:
            break
        if _is_duplicate_stem(item["question"], seen_fps, seen_token_sets):
            continue
        item["round"] = dest_rc
        item["level"] = round_meta[dest_rc][1]
        seen_fps.add(_stem_fingerprint(item["question"]))
        seen_token_sets.append(_stem_signature(item["question"]))
        recent_stems.append(item["question"][:65])
        buckets[dest_rc].append(item)

    if sum(len(v) for v in buckets.values()) > 0:
        await _report("Loaded verified bank questions; generating remaining via AI...")

    # 2. Plan subtopics for large sets so 500-1000 Qs stay deeply varied
    still_needed = count - sum(len(v) for v in buckets.values())
    if still_needed > 0:
        plan_subj, subtopics = await asyncio.to_thread(_plan_subtopics_sync, topic, still_needed)
        if detected_subject == "NEET UG" and plan_subj and plan_subj != "NEET UG":
            detected_subject = plan_subj
    else:
        subtopics = [topic]

    # 3. Scalable multi-batch generation loop (with dynamic retry budget & concurrency = 2)
    batch_seed = 0
    for rcode in ("R2", "R3", "R4"):
        target = round_targets[rcode]
        rtitle, lvl = round_meta[rcode]
        collected = buckets[rcode]
        if len(collected) >= target:
            continue

        # Dynamic generous attempt budget proportional to target (e.g., for 450 Qs -> up to 110 batches)
        max_attempts = max(14, math.ceil((target - len(collected)) / 8) * 3 + 10)
        attempts = 0
        consecutive_failures = 0

        while len(collected) < target and attempts < max_attempts and consecutive_failures < 8:
            remaining = target - len(collected)
            # Launch up to 2 parallel batches when >= 25 questions remain for 2x faster 1000-Q generation
            n_parallel = 2 if (remaining >= 26 and consecutive_failures == 0) else 1
            tasks = []
            for p_i in range(n_parallel):
                attempts += 1
                batch_seed += 1
                chunk_size = min(16, max(4, remaining - p_i * 14))
                if chunk_size <= 0:
                    continue
                sub = subtopics[(batch_seed - 1) % len(subtopics)]
                angle = _FOCUS_ANGLES[(batch_seed - 1) % len(_FOCUS_ANGLES)]
                tasks.append(
                    asyncio.to_thread(
                        _generate_batch_sync,
                        topic,
                        sub,
                        angle,
                        rcode,
                        rtitle,
                        lvl,
                        chunk_size,
                        list(recent_stems),
                        batch_seed,
                    )
                )

            results = await asyncio.gather(*tasks, return_exceptions=True)
            added_this_wave = 0
            for res in results:
                if isinstance(res, Exception):
                    logger.warning("Q-PDF batch failed (round=%s): %s", rcode, res)
                    continue
                sub_name, batch = res
                if detected_subject == "NEET UG" and sub_name and sub_name != "NEET UG":
                    detected_subject = sub_name
                for item in batch:
                    if len(collected) >= target:
                        break
                    if _is_duplicate_stem(item["question"], seen_fps, seen_token_sets):
                        continue
                    seen_fps.add(_stem_fingerprint(item["question"]))
                    seen_token_sets.append(_stem_signature(item["question"]))
                    recent_stems.append(item["question"][:65])
                    if len(recent_stems) > 60:
                        recent_stems = recent_stems[-60:]
                    collected.append(item)
                    added_this_wave += 1

            if added_this_wave > 0:
                consecutive_failures = 0
                await _report(f"Generating {rcode} ({rtitle})...")
            else:
                consecutive_failures += 1
                await _report(f"Retrying {rcode} (switching AI key/provider)...")
                await asyncio.sleep(min(6.0, 1.5 * consecutive_failures))

    # Spread Diagram-Based & Fill-in-the-Blanks naturally throughout each round
    for _rc in ("R2", "R3", "R4"):
        _lst = buckets[_rc]
        _special = [q for q in _lst if q.get("diagram_id") or q.get("diagram_image_path") or q.get("diagram_spec") or q.get("type") in ("FILL IN THE BLANKS", "MULTI-STATEMENT")]
        _regular = [q for q in _lst if q not in _special]
        if _special and _regular:
            _merged: list[dict[str, Any]] = []
            _step = max(2, len(_regular) // (len(_special) + 1))
            _si = 0
            for _ri, _rq in enumerate(_regular):
                _merged.append(_rq)
                if (_ri + 1) % _step == 0 and _si < len(_special):
                    _merged.append(_special[_si])
                    _si += 1
            while _si < len(_special):
                _merged.append(_special[_si])
                _si += 1
            buckets[_rc] = _merged

    final_qs = (buckets["R2"] + buckets["R3"] + buckets["R4"])[:count]
    if not final_qs:
        raise RuntimeError("No valid questions could be generated. Check /aikeystatus.")

    return {
        "topic": topic,
        "subject": detected_subject,
        "questions": final_qs,
        "requested_count": count,
        "counts": {
            "R2": sum(1 for q in final_qs if q["round"] == "R2"),
            "R3": sum(1 for q in final_qs if q["round"] == "R3"),
            "R4": sum(1 for q in final_qs if q["round"] == "R4"),
            "DIAGRAM": sum(1 for q in final_qs if q.get("diagram_id") or q.get("diagram_image_path") or q.get("diagram_spec")),
            "FIB": sum(1 for q in final_qs if q.get("type") == "FILL IN THE BLANKS"),
            "MULTISTATEMENT": sum(1 for q in final_qs if "STATEMENT" in str(q.get("type") or "").upper()),
            "DIAGRAM_TARGET": diagram_ideal_target,
        },
    }


# ============================================================
# FONTS & PAGINATED OMR KEY GRID (SAFE FOR 1,000+ QUESTIONS!)
# ============================================================
def _register_fonts() -> tuple[str, str]:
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

    body = _try(
        "ElishaQBBodyV6",
        [
            ROOT / "app" / "assets" / "fonts" / "DejaVuSans.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/system/fonts/Roboto-Regular.ttf"),
        ],
    ) or "Helvetica"

    bold = _try(
        "ElishaQBBoldV6",
        [
            ROOT / "app" / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/system/fonts/Roboto-Bold.ttf"),
            Path("/system/fonts/Roboto-Regular.ttf"),
        ],
    ) or body

    try:
        pdfmetrics.registerFontFamily(body, normal=body, bold=bold, italic=body, boldItalic=bold)
    except Exception:
        pass
    return body, bold


class OMRKeyGrid(Flowable):
    """Colour-coded 5-column OMR Answer Key chunk (supports start_num for 1,000+ Q pagination!)."""

    def __init__(
        self,
        items: list[tuple[str, str]],
        bold_font: str,
        *,
        start_num: int = 1,
        cols: int = 5,
    ):
        super().__init__()
        self.items = items
        self.bold_font = bold_font
        self.start_num = int(start_num)
        self.cols = cols
        self.rows_per_col = max(1, math.ceil(len(items) / cols))
        self.row_h = 6.2 * mm
        self.header_h = 7.4 * mm
        self.col_w = 35.2 * mm
        self.width = self.cols * self.col_w
        self.height = self.header_h + self.rows_per_col * self.row_h + 2 * mm

    def draw(self):
        c = self.canv
        c.saveState()
        top_y = self.height - 1 * mm

        # Deep Indigo Header Band
        c.setFillColor(INDIGO_DEEP)
        c.rect(0, top_y - self.header_h, self.width, self.header_h, stroke=0, fill=1)
        c.setFillColor(GOLD_BRIGHT)
        c.setFont(self.bold_font, 7.6)
        for col in range(self.cols):
            x0 = col * self.col_w
            c.drawString(x0 + 2.2 * mm, top_y - 5.0 * mm, "Q#")
            c.setFillColor(WHITE)
            for idx, letter in enumerate("ABCD"):
                c.drawCentredString(x0 + (12.8 + idx * 5.2) * mm, top_y - 5.0 * mm, letter)
            c.setFillColor(GOLD_BRIGHT)

        round_bubble_col = {"R2": GREEN, "R3": BLUE, "R4": CORAL}

        for col in range(self.cols):
            x0 = col * self.col_w
            for r in range(self.rows_per_col):
                local_idx = col * self.rows_per_col + r
                if local_idx >= len(self.items):
                    continue
                q_num = self.start_num + local_idx
                y_top = top_y - self.header_h - r * self.row_h
                y_mid = y_top - self.row_h / 2

                if r % 2 == 1:
                    c.setFillColor(BG_PALE)
                    c.rect(x0, y_top - self.row_h, self.col_w, self.row_h, stroke=0, fill=1)

                ans, rcode = self.items[local_idx]
                bcol = round_bubble_col.get(rcode, TEAL)

                c.setFillColor(INK)
                c.setFont(self.bold_font, 6.8 if q_num >= 1000 else 7.2)
                c.drawString(x0 + 1.6 * mm, y_mid - 2.3, str(q_num))

                for idx, letter in enumerate("ABCD"):
                    bx = x0 + (12.8 + idx * 5.2) * mm
                    if letter == ans:
                        c.setFillColor(bcol)
                        c.setStrokeColor(bcol)
                        c.circle(bx, y_mid, 2.0 * mm, stroke=1, fill=1)
                        c.setFillColor(WHITE)
                        c.setFont(self.bold_font, 6.0)
                        c.drawCentredString(bx, y_mid - 2.0, letter)
                    else:
                        c.setFillColor(WHITE)
                        c.setStrokeColor(BORDER_SOFT)
                        c.setLineWidth(0.55)
                        c.circle(bx, y_mid, 1.85 * mm, stroke=1, fill=1)
                        c.setFillColor(MUTED)
                        c.setFont(self.bold_font, 5.5)
                        c.drawCentredString(bx, y_mid - 1.8, letter)

            if col > 0:
                c.setStrokeColor(BORDER_SOFT)
                c.setLineWidth(0.6)
                c.line(x0, top_y - self.header_h, x0, top_y - self.header_h - self.rows_per_col * self.row_h)

        c.setStrokeColor(INDIGO_DEEP)
        c.setLineWidth(1.0)
        c.rect(
            0,
            top_y - self.header_h - self.rows_per_col * self.row_h,
            self.width,
            self.header_h + self.rows_per_col * self.row_h,
            stroke=1,
            fill=0,
        )
        c.restoreState()


def _styles() -> dict[str, Any]:
    body, bold = _register_fonts()
    return {
        "_body_font": body,
        "_bold_font": bold,
        "CoverBrand": ParagraphStyle("CoverBrand", fontName=bold, fontSize=14, leading=18, textColor=GOLD_BRIGHT, alignment=TA_CENTER),
        "CoverKicker": ParagraphStyle("CoverKicker", fontName=bold, fontSize=10.5, leading=14, textColor=TEAL_LIGHT, alignment=TA_CENTER),
        "CoverChapter": ParagraphStyle("CoverChapter", fontName=bold, fontSize=24, leading=30, textColor=WHITE, alignment=TA_CENTER),
        "CoverSub": ParagraphStyle("CoverSub", fontName=bold, fontSize=10.5, leading=15, textColor=colors.HexColor("#CBD5E1"), alignment=TA_CENTER),
        "CoverTitle": ParagraphStyle("CoverTitle", fontName=bold, fontSize=13, leading=18, textColor=GOLD_BRIGHT, alignment=TA_CENTER),
        "SectionH": ParagraphStyle("SectionH", fontName=bold, fontSize=13.5, leading=17, textColor=INDIGO_DEEP, spaceBefore=6, spaceAfter=4),
        "RoundSub": ParagraphStyle("RoundSub", fontName=body, fontSize=8.8, leading=12.5, textColor=MUTED, spaceAfter=5),
        "Body": ParagraphStyle("Body", fontName=body, fontSize=9.2, leading=13.5, textColor=INK, spaceAfter=3),
        "Small": ParagraphStyle("Small", fontName=body, fontSize=8.4, leading=11.8, textColor=INK),
        "Muted": ParagraphStyle("Muted", fontName=body, fontSize=8.2, leading=11.5, textColor=SLATE),
        "TblHead": ParagraphStyle("TblHead", fontName=bold, fontSize=8.6, leading=11, textColor=WHITE, alignment=TA_CENTER),
        "CenterBold": ParagraphStyle("CenterBold", fontName=bold, fontSize=9.0, leading=11.5, textColor=INK, alignment=TA_CENTER),
        "StatNum": ParagraphStyle("StatNum", fontName=bold, fontSize=16.5, leading=20, textColor=WHITE, alignment=TA_CENTER),
        "StatLbl": ParagraphStyle("StatLbl", fontName=bold, fontSize=7.4, leading=10, textColor=colors.HexColor("#E2E8F0"), alignment=TA_CENTER),
        # Upgraded Question / Option / Solution Styles
        "QNumPill": ParagraphStyle("QNumPill", fontName=bold, fontSize=8.8, leading=11, textColor=WHITE, alignment=TA_CENTER),
        "QMetaLeft": ParagraphStyle("QMetaLeft", fontName=bold, fontSize=7.8, leading=10.5, textColor=INDIGO_DEEP, alignment=TA_LEFT),
        "QMetaRight": ParagraphStyle("QMetaRight", fontName=body, fontSize=7.4, leading=10, textColor=MUTED, alignment=TA_RIGHT),
        "QText": ParagraphStyle("QText", fontName=body, fontSize=9.8, leading=14.4, textColor=INK, spaceBefore=2, spaceAfter=4),
        "QOpt": ParagraphStyle("QOpt", fontName=body, fontSize=9.1, leading=13.0, textColor=INK),
        "SolHead": ParagraphStyle("SolHead", fontName=bold, fontSize=8.8, leading=11.5, textColor=INK),
        "SolAnsPill": ParagraphStyle("SolAnsPill", fontName=bold, fontSize=8.4, leading=11, textColor=WHITE, alignment=TA_CENTER),
        "SolBody": ParagraphStyle("SolBody", fontName=body, fontSize=8.9, leading=13.0, textColor=INK),
        "TrapBody": ParagraphStyle("TrapBody", fontName=body, fontSize=8.4, leading=11.8, textColor=colors.HexColor("#9F1239")),
    }



# Exact vector outlines for "𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪" (zero font dependency, infinite sharpness, zero ■ boxes)
_WATERMARK_VEC_B64 = "eNqVWsGypakJfpe7vn1LBEXnKbLIrqsXqdRUTaom6VRmkixSefeofPxHz+G/1VkiqICAiPzn7d9vP5WPKone3355+yl9tK7t/e373397++nr17e/fv/Xz3/8/vb+9euX/MFV6/uX9MHay7dv396/vv35n//Y8EVkoYXLQI6BlseyY4Q4121kDDTJ0QpA58ag185zgFsTDAzu0odIazb/17/87TFdRcqBPVfXLDwXK6nbYjW1uRqVhNWl5QGnptF0IJWyEy/eUjlBFopns+miEGSTrHMgl4YBpv6k3l+///bzH/70+y9jjTUQH0fRHiiDa5ET/cRQaWz7Z7L9S+K1IInyNrLLdOzgWI0lrlnnaZAwFKZcprqHMfhhVlqnmTW0BtXaJ71eC/Q+N8ya6jFwZ04LPQUiwYTCtS2lUIOIr1r8XOuUyySXWGZq3bFr9QzqlPgYYAlNDNg8DHBRk/GWBQqj3BwOZg+7lYM8VbOwmvQc6PF8w17OmobBT5gLmCc23msoupubb0bVFDvs4Bxo4WE5tl+7yWJH3F/I3GPCEfO9ykGeNNn8RC69mDzDuqMFCNFr+TN9dIU2u/E/RnjNzxREF/poi3rokI1ahyKmd0jH9KozfhBTNLtyntSkBOK0DLsDLD0DDOYWFT2IqzlF0QPWEk42ZGEn1i7vy2V45yQVDdmu2aROLvUQ16JKdTWYwedweiH4JzbnpTGwIouR3KOZw0wWVn3j4ce7DriUe4UxNzmIeemr8g6qxlMXTi5SY7K6+pgXG7G2hHj5b0oV2pFqNkWSM0a6WgzIPT6v1M0Kh0lAadTNUJtr0aIEJwkXEPMrFp9fzK2V9BzoHM53bHfqZI6XfD0pDof860EtyS49NwFcgjmHTpaV1/QR8cHsvNO/rBMAbLfqhKP5pCe17U5VrgEsFx5g9vnqvpUtQKfu3FuAjqcLW4hp7CdnA7gupvPl28tleEtu7SCvtdhJtwJtVpxtktB4hpi4AFz9leGvWnygwLzCBWhhqWeIIGoJgutD8gonKZwtTSwkqluabZaIr2Bj+s033JvyL2pcjwx9aDLtx56juJ9wVCP5OOxYle3+iCf3hnu/gb7h6CoU10o3CkrhCk0bsufiM5pdWZyvNU3348YNVyC7oEc2kz242khid4eKDDZWwMy2EvleFnkYjudhJZrZzfC4emKYYEhXovOSFn2SRI1Hhr8UgnNOUy8KP1nbpY9OuNzNz8YA47B6tEBvqeKwoJbEDZ6Voepk6Ybk+LRS64zsoWFCR3peOzSW2r0UNBWLSIdYT7AP7h651OEo1PQsBzlniOyuh4ERt8OLCljxYMMpI59x78vFXJ9iBtSwF7sdgeG6+xKyy/LyNpjbIxUtsXCYe2UZWUyZpC5eRqjhaHkPEzXAERw9VEtO8MLaq+9Dlhb6sVJTh6NjVT6pBbZcOxgne/TGGU8qJud4w7hpgt/BmVt7uxN8+IZFzEjyMRG5FrfQKzQfnM6NjNPhb+fAjVcB2UCsdb/4x0DV24t/MkcnNXx6xEOwMxIwU1z+kRgiYCeHzBbDSoZkNbv/A/arNORVPUtxckX4uM4IA6HzPbAiTu6iCWAuDgfTa890kFesVxvin6Zyf1B6Rct0bUeekzlD9tQPtx/UmN+gPUVWNRJYDJCDEfsVaY1TV8uSmFmPgRyHb8emi9qeltQf881FWry/gFyPs0YkW/q5C1xT+PvANfVuwSFbzWSsjVemvx4mb+a9GrLmV/hDFfaopuy6rkhJc2iZpRs2udOUZtl/cmktJZxgNL2mdlJbyMALbMCKil3sVBCWH5tZPYUKnfM15l7Izt3dsuCoi5uKD7QwhAHL9sYfMFsawqw+X+ySLvH+TKB3bRcvW2R3VXOs1H8kBn1WDJpK6XuSlK7qEHm8xQBr6IeX0yHg5tqwnsHupuFk1nwQi/u0G454vSPUNLBZnNXr5ZWh+yHdcRM9yU79JPf6DIm7dTLhSQMvdDt7RiUv4sQXYLI7hinkKVUkbMXzyqTQv3vjNRAGJsd2t7+xIkYYah4PLzMgbWEAGQHY8HXVmWYtAAXBpZZJUI5L8JS9fJI2JySIqV6yPJnf/5WjZyTAsS6zv/pdFeNJqKdyxzPFMp2QW7ILObObA1loSNd0CyQ9ti5YDuSCaRXxnYvD0eTeTnK2+4CvC8cHeuxZhpWLU8+sL128qO5e0esqufHiWYagy4en1LjEi+4wC0dTqTwuvRk7UNtf/rhM/s571xt4pxWL2mRcCGp2tb0aaKW+Kv70itL190IlMGsxdeXeIl7AONsVMbnB4xAO43CPJjuuqfMOH8FafpLRXK11py3k7y3TSvFqeSBRwXs5cNR5ieXdgOZOrW7HLJxvDYIbBDBSLo88yyFWfWXIUdGS6bJWhanUfY9n+/zUlr1kH/GeGzty41ZsU0YNM8inp0bs4kMCOAeQERZo0IFAvGKH7KTZDH+EDEgruDIi48uU8FpUKCM9JHyPBP5MO83jb7CT1rLpXPHV4Z4OOPZ0IN3TG6pi7r1d9c7T5+OzP2jJL5gl3HyrlhtPn5VQjj2d5pHGnj5rKHrn6bMio7un03Wbm6c/4B5Ndlxz2rJ5+lxc7lx9FnJS3YmJ6ubq881PN64+qzr5ztVp6nV39blTfrj6LEvVW4vorexu2Ivsvg4wdPYLF61KfHp707Rv82yjn9ozXvSht7d2OIrzBK/rVuOI3H1aYd7dfaqpb+4+4PSJw/fSDodvqGO5wzckUaHDNyQtl8O3dMrxIvO9gmY5f6k2aWQbRfKFnUIVS4hSqQeYI1eZyJk6ZtNPmdfapAXYKqDXmZVy3UhntX8u1PkCVz0+ihWOtCfB+hg8BXiW9lPV3N+Q6weJUZiylcnLDcamdBR3JJgsbtAMaxHx65UMzvXu0UbT5Xda9uNuvMPRF/IDKd1oFQnwKpjNfQU1z4hr3DQ5I4Bxx8C1Wr4pWsyN813N4jGRXfqCHywD8YrjYFmvNbw+tdY35U2RdX5qdgRyyCKlbnXGB9xDTRRUpoxSj8gsSIjDMC6qO22hxN5vsODaf7S8OL/W+DCSXXZFgbZFF5F3DZCJquItHKZvRYdHdIwo6sXHiMccFVu3sZ2NAfYuvWLFvmhH18FLi9BsmaC7i1rxu8X8A7rqtd07VOe8OxQK/5dDAeYWyezI0k1o/4Fxz+585m6H3HLb6jI5NtMex2B21oXxcWtgFhxTDdlqV7K61I+vswrzdrhERurISx9wcy4QsTkYbFzwUnLiir9ygT5gI0FZNHthYaRsk8v5hVe2PHF2+9y+COf3Hu+0hAqrFD3goMXkQuaEjQnvn7xaHlbnjoMB14heTmsXg/23X2DkiRuSQAt5rXljtjvhIRu5BubWSBlJuiNNkbZsxbImHQUF2NlkhBYihUXDDhn3cUd5WUJdZNqrpXNn/N3rAXPw/ftA5nydvzmTOIzbS6LJvBd3JmyhtZYnONwZSG2+EwZGcoWTQNJFJTQBfLkVAnlHIxpjQbKidpCfT2vTu0RjHjMKsq5Qfwu7dz5HtvswONs3W79tj53tnn1r91wNoVs/qME37aMXsoBya0T9rGl1dbjqo8N1tcDmRwvs6piVm37a2X+p/a6ddjZXlvxozZ29u4/OXUBhX+bCPZqCZ9sw961veLVklh9uhF2NrnzXB7stFrXBroZQuAVBI72XrWcUA7eyAIuW1NWz2h49q6vFVe9aXJ87YlfLrDxaZoMO212yl+bcU7CzmXf1++at3zfS26nmb//9H4zoYno="
_WATERMARK_VEC_CACHE: dict[str, Any] | None = None


def _get_watermark_vectors() -> dict[str, Any]:
    global _WATERMARK_VEC_CACHE
    if _WATERMARK_VEC_CACHE is None:
        raw = zlib.decompress(base64.b64decode(_WATERMARK_VEC_B64))
        _WATERMARK_VEC_CACHE = json.loads(raw.decode("ascii"))
    return _WATERMARK_VEC_CACHE


def _draw_center_watermark(canvas, w: float, h: float) -> None:
    """Draw soft, non-intrusive 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 vector watermark on the white center surface."""
    try:
        vec = _get_watermark_vectors()
        ops = vec["ops"]
        vw = float(vec["w"]) or 5.6
        target_w = 136 * mm
        scale = target_w / vw

        canvas.saveState()
        canvas.translate(w / 2.0, h / 2.0)
        canvas.rotate(28)
        canvas.scale(scale, scale)
        # Soft slate-indigo tint with low opacity — clearly visible on white/blank surface, never dark!
        canvas.setFillColor(colors.HexColor("#475569"))
        if hasattr(canvas, "setFillAlpha"):
            canvas.setFillAlpha(0.075)
        else:
            canvas.setFillColor(colors.HexColor("#EEF2F6"))

        path = canvas.beginPath()
        for op, pts in ops:
            if op == "moveTo":
                path.moveTo(pts[0][0], pts[0][1])
            elif op == "lineTo":
                path.lineTo(pts[0][0], pts[0][1])
            elif op == "curveTo":
                path.curveTo(pts[0][0], pts[0][1], pts[1][0], pts[1][1], pts[2][0], pts[2][1])
            elif op == "closePath":
                path.close()
        canvas.drawPath(path, stroke=0, fill=1)
        canvas.restoreState()
    except Exception:
        logger.debug("Watermark draw skipped", exc_info=True)


def _make_page_drawer(topic: str, subject: str, bold_font: str):
    short_topic = topic if len(topic) <= 38 else topic[:35] + "..."

    def _draw(canvas, doc):
        canvas.saveState()
        w, h = A4
        page = canvas.getPageNumber()

        if page == 1:
            # Premium Full-Bleed Deep Indigo Cover Page
            canvas.setFillColor(NAVY)
            canvas.rect(0, 0, w, h, stroke=0, fill=1)
            canvas.setFillColor(INDIGO_DEEP)
            canvas.rect(0, h * 0.22, w, h * 0.62, stroke=0, fill=1)
            # Top & Bottom vibrant accent bars
            canvas.setFillColor(TEAL_LIGHT)
            canvas.rect(0, h - 7 * mm, w, 7 * mm, stroke=0, fill=1)
            canvas.setFillColor(GOLD_BRIGHT)
            canvas.rect(0, 0, w, 6 * mm, stroke=0, fill=1)
            # Crisp inner border frame
            canvas.setStrokeColor(colors.HexColor("#334155"))
            canvas.setLineWidth(1.0)
            canvas.roundRect(12 * mm, 14 * mm, w - 24 * mm, h - 28 * mm, 6 * mm, stroke=1, fill=0)
            canvas.restoreState()
            return

        # Soft 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 Watermark on the White Center Surface (Pages 2+)
        _draw_center_watermark(canvas, w, h)

        # Clean Coaching Header Band (Pages 2+)
        canvas.setFillColor(INDIGO_DEEP)
        canvas.rect(0, h - 13.5 * mm, w, 13.5 * mm, stroke=0, fill=1)
        canvas.setFillColor(GOLD_BRIGHT)
        canvas.setFont(bold_font, 8.2)
        canvas.drawString(16 * mm, h - 8.8 * mm, BRAND_NAME)
        canvas.setFillColor(WHITE)
        canvas.setFont(bold_font, 8.2)
        canvas.drawCentredString(w / 2, h - 8.8 * mm, f"{short_topic}  •  NEET Question Bank")
        canvas.setFillColor(TEAL_LIGHT)
        canvas.setFont(bold_font, 7.8)
        canvas.drawRightString(w - 16 * mm, h - 8.8 * mm, subject.upper()[:24])
        canvas.setFillColor(TEAL_LIGHT)
        canvas.rect(0, h - 14.4 * mm, w, 0.9 * mm, stroke=0, fill=1)

        # Clean Footer
        canvas.setStrokeColor(BORDER_SOFT)
        canvas.setLineWidth(0.7)
        canvas.line(16 * mm, 13.2 * mm, w - 16 * mm, 13.2 * mm)
        canvas.setFillColor(MUTED)
        canvas.setFont(bold_font, 7.2)
        canvas.drawString(16 * mm, 8.6 * mm, f"NCERT Aligned Practice Booklet  |  Crafted by {BRAND_NAME}")
        canvas.setFillColor(INDIGO_DEEP)
        canvas.setFont(bold_font, 8.2)
        canvas.drawRightString(w - 16 * mm, 8.6 * mm, f"Page {page}")
        canvas.restoreState()

    return _draw


def _section_banner(title: str, subtitle: str, accent_color, bg_color, accent_hex: str, bold_font: str, styles: dict) -> Table:
    tbl = Table(
        [
            [Paragraph(f'<font color="{accent_hex}"><b>{title}</b></font>', ParagraphStyle("SB", fontName=bold_font, fontSize=12.4, leading=15.5, textColor=accent_color))],
            [Paragraph(subtitle, styles["Muted"])],
        ],
        colWidths=[178 * mm],
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg_color),
        ("LINEBEFORE", (0, 0), (0, -1), 5.0, accent_color),
        ("BOX", (0, 0), (-1, -1), 0.75, accent_color),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 6.5),
    ]))
    return tbl


def _build_question_card(idx: int, q: dict[str, Any], rcol, rbg, rhex: str, styles: dict) -> KeepTogether:
    """Premium framed Question Card: Q-Number Pill + Type/Concept Header + Stem + Smart Option Boxes."""
    lvl = q.get("level", 2)
    qtype = str(q.get("type") or "CONCEPTUAL")
    concept = str(q.get("concept") or "")[:34]
    opts = q["options"]

    # Header strip: [Q12] | LEVEL 2 • NCERT DIRECT | Concept
    hdr_tbl = Table(
        [[
            Paragraph(f"Q{idx}", styles["QNumPill"]),
            Paragraph(f'<font color="{rhex}"><b>LEVEL {lvl}  •  {_p(qtype)}</b></font>', styles["QMetaLeft"]),
            Paragraph(f"<i>{_p(concept)}</i>", styles["QMetaRight"]),
        ]],
        colWidths=[15 * mm, 102 * mm, 61 * mm],
    )
    hdr_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), rcol),
        ("BACKGROUND", (1, 0), (2, 0), rbg),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
        ("LEFTPADDING", (0, 0), (0, 0), 2),
        ("LEFTPADDING", (1, 0), (1, 0), 7),
        ("RIGHTPADDING", (2, 0), (2, 0), 6),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, rcol),
    ]))

    # Format stem (auto-break Statement I / Statement II / List-I / List-II cleanly if inline)
    q_raw = str(q["question"])
    q_raw = re.sub(r"\s+(Statement\s*II\s*:)", r"\n\1", q_raw)
    q_raw = re.sub(r"\s+(Reason\s*\(R\)\s*:)", r"\n\1", q_raw)
    q_raw = re.sub(r"\s+(List[\s-]*II\s*:)", r"\n\1", q_raw)
    q_raw = re.sub(r"\s+(Statement\s*I\s*:)", r"\n\1", q_raw)
    q_raw = re.sub(r"(?<!\n)\s+(\((?:i|ii|iii|iv|v)\)\s+)", r"\n\1", q_raw, flags=re.IGNORECASE)
    q_raw = re.sub(r"\s+(In the light of the above|Which of the above|How many of the above)", r"\n\1", q_raw, flags=re.IGNORECASE)
    # Highlight Fill-in-the-Blanks underscores crisply
    stem_html = _p(q_raw)
    if "___" in stem_html:
        stem_html = re.sub(r"_{3,}", '<font color="#1E1B4B"><b><u>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</u></b></font>', stem_html)
    stem_para = Paragraph(stem_html, styles["QText"])
    diag_flow = _build_diagram_flowable(q)

    # Smart Option Grid (2x2 clean option boxes when short/medium; stacked full-width boxes when long)
    if all(len(o) <= 38 and "\n" not in o for o in opts):
        opt_tbl = Table(
            [
                [
                    Paragraph(f'<font color="{rhex}"><b>(A)</b></font>  {_p(opts[0])}', styles["QOpt"]),
                    Paragraph(f'<font color="{rhex}"><b>(B)</b></font>  {_p(opts[1])}', styles["QOpt"]),
                ],
                [
                    Paragraph(f'<font color="{rhex}"><b>(C)</b></font>  {_p(opts[2])}', styles["QOpt"]),
                    Paragraph(f'<font color="{rhex}"><b>(D)</b></font>  {_p(opts[3])}', styles["QOpt"]),
                ],
            ],
            colWidths=[87 * mm, 87 * mm],
        )
        opt_tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.45, BORDER_LIGHT),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4.0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.0),
            ("LEFTPADDING", (0, 0), (-1, -1), 6.5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5.5),
        ]))
    else:
        opt_rows = [
            [Paragraph(f'<font color="{rhex}"><b>({"ABCD"[oi]})</b></font>  {_p(oval)}', styles["QOpt"])]
            for oi, oval in enumerate(opts)
        ]
        opt_tbl = Table(opt_rows, colWidths=[174 * mm])
        opt_tbl.setStyle(TableStyle([
            # Transparent option boxes so subtle page watermark stays visible cleanly
            ("BOX", (0, 0), (-1, -1), 0.45, BORDER_LIGHT),
            ("LINEBELOW", (0, 0), (-1, -2), 0.35, BORDER_LIGHT),
            ("TOPPADDING", (0, 0), (-1, -1), 3.6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
            ("LEFTPADDING", (0, 0), (-1, -1), 7.0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6.0),
        ]))

    # Outer sleek framed card container (auto-embeds NCERT Diagram cleanly between stem & options!)
    card_rows = [[hdr_tbl], [stem_para]]
    if diag_flow is not None:
        card_rows.append([diag_flow])
    card_rows.append([opt_tbl])
    last_row_idx = len(card_rows) - 1

    card = Table(card_rows, colWidths=[178 * mm])
    card_style = [
        ("BOX", (0, 0), (-1, -1), 0.65, BORDER_SOFT),
        ("LINEBEFORE", (0, 0), (0, -1), 2.8, rcol),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 0),
        ("TOPPADDING", (0, 0), (0, 0), 0),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("LEFTPADDING", (0, 1), (0, last_row_idx), 6),
        ("RIGHTPADDING", (0, 1), (0, last_row_idx), 6),
        ("TOPPADDING", (0, 1), (0, 1), 4),
        ("BOTTOMPADDING", (0, 1), (0, 1), 3),
        ("TOPPADDING", (0, last_row_idx), (0, last_row_idx), 1),
        ("BOTTOMPADDING", (0, last_row_idx), (0, last_row_idx), 6),
    ]
    if diag_flow is not None:
        card_style.extend([
            ("ALIGN", (0, 2), (0, 2), "CENTER"),
            ("TOPPADDING", (0, 2), (0, 2), 2),
            ("BOTTOMPADDING", (0, 2), (0, 2), 4),
        ])
    card.setStyle(TableStyle(card_style))
    return KeepTogether([card, Spacer(1, 5.5)])


def _build_solution_card(idx: int, q: dict[str, Any], rcol, rbg, rhex: str, styles: dict) -> KeepTogether:
    """Structured Solution Card: Q# + Green Answer Pill + Concept + Detailed Explanation + Exam Trap Strip."""
    ans = q["answer"]
    ans_idx = "ABCD".index(ans) if ans in "ABCD" else 0
    ans_text = q["options"][ans_idx] if ans_idx < len(q["options"]) else ""
    short_ans_txt = ans_text if len(ans_text) <= 44 else ans_text[:41] + "..."
    concept = str(q.get("concept") or "")[:36]

    top_strip = Table(
        [[
            Paragraph(f"Q{idx}", styles["QNumPill"]),
            Paragraph(f"✓ ANS: ({ans})", styles["SolAnsPill"]),
            Paragraph(f'<b>{_p(short_ans_txt)}</b>', styles["SolHead"]),
            Paragraph(f"<i>{_p(concept)}</i>", styles["QMetaRight"]),
        ]],
        colWidths=[14 * mm, 24 * mm, 88 * mm, 52 * mm],
    )
    top_strip.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), rcol),
        ("BACKGROUND", (1, 0), (1, 0), GREEN),
        ("BACKGROUND", (2, 0), (3, 0), BG_PALE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.0),
        ("LEFTPADDING", (0, 0), (1, 0), 2),
        ("LEFTPADDING", (2, 0), (2, 0), 6),
        ("RIGHTPADDING", (3, 0), (3, 0), 5),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, BORDER_LIGHT),
    ]))

    sol_para = Paragraph(f'<b>Solution:</b> {_p(q.get("solution"))}', styles["SolBody"])
    trap_txt = str(q.get("trap") or "").strip()
    rows = [[top_strip], [sol_para]]
    tstyle = [
        ("BOX", (0, 0), (-1, -1), 0.55, BORDER_SOFT),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 0),
        ("TOPPADDING", (0, 0), (0, 0), 0),
        ("BOTTOMPADDING", (0, 0), (0, 0), 0),
        ("LEFTPADDING", (0, 1), (0, 1), 7),
        ("RIGHTPADDING", (0, 1), (0, 1), 7),
        ("TOPPADDING", (0, 1), (0, 1), 4.5),
        ("BOTTOMPADDING", (0, 1), (0, 1), 4.5),
    ]
    if trap_txt:
        rows.append([Paragraph(f'<b>⚠ Exam Trap:</b> {_p(trap_txt)}', styles["TrapBody"])])
        tstyle += [
            ("BACKGROUND", (0, 2), (0, 2), BG_RED),
            ("LINEBEFORE", (0, 2), (0, 2), 3.0, CORAL),
            ("LEFTPADDING", (0, 2), (0, 2), 7),
            ("RIGHTPADDING", (0, 2), (0, 2), 7),
            ("TOPPADDING", (0, 2), (0, 2), 3.2),
            ("BOTTOMPADDING", (0, 2), (0, 2), 3.5),
        ]

    card = Table(rows, colWidths=[178 * mm])
    card.setStyle(TableStyle(tstyle))
    return KeepTogether([card, Spacer(1, 4.5)])


# ELISHA_NEON_CYBER_COVER_V65
def _wrap_cover_title(canvas, text: str, font_name: str, max_w: float) -> tuple[list[str], float]:
    clean = " ".join((text or "NEET PRACTICE").upper().split())
    for sz in range(36, 22, -1):
        if canvas.stringWidth(clean, font_name, float(sz)) <= max_w:
            return [clean], float(sz)
    words = clean.split()
    if len(words) >= 2:
        best_split = (clean, "")
        best_diff = 10**9
        for i in range(1, len(words)):
            l1 = " ".join(words[:i])
            l2 = " ".join(words[i:])
            diff = abs(len(l1) - len(l2))
            if diff < best_diff:
                best_diff = diff
                best_split = (l1, l2)
        lines = [best_split[0], best_split[1]]
        for sz in range(28, 16, -1):
            if all(canvas.stringWidth(ln, font_name, float(sz)) <= max_w for ln in lines):
                return lines, float(sz)
        return lines, 16.0
    return [clean[:34]], 20.0


def _make_neon_cyber_cover_drawer(
    topic: str,
    subject: str,
    total_q: int,
    bold_font: str,
    reg_font: str,
    diag_n: int = 0,
    ms_n: int = 0,
    fib_n: int = 0,
):
    date_str = datetime.now().strftime("%d %b %Y")
    max_marks = total_q * 4
    brand_txt = "ELISHA  •  MUSADDIK"
    subj_txt = (subject or "NEET UG").strip().upper()[:30]

    sub_tags = ["Complete NCERT Chapter Mastery"]
    sub_tags.append(f"{diag_n} Diagrams" if diag_n > 0 else "Diagrams")
    sub_tags.append(f"{ms_n} Multi-Statement" if ms_n > 0 else "Multi-Statement")
    sub_tags.append(f"{fib_n} Fill-Blanks" if fib_n > 0 else "Traps")
    hero_subline = "  •  ".join(sub_tags)

    def _draw_cover(canvas, doc) -> None:
        w, h = A4
        canvas.saveState()

        BG_DEEP = colors.HexColor("#060918")
        BG_CARD = colors.HexColor("#0E1530")
        BG_CARD2 = colors.HexColor("#131C3E")
        CYAN = colors.HexColor("#06B6D4")
        CYAN_BRT = colors.HexColor("#22D3EE")
        MAGENTA = colors.HexColor("#EC4899")
        PURPLE = colors.HexColor("#8B5CF6")
        BLUE_ELEC = colors.HexColor("#3B82F6")
        GOLD_C = colors.HexColor("#F59E0B")
        WHITE_C = colors.white
        TEXT_MUTED = colors.HexColor("#94A3B8")
        TEXT_SOFT = colors.HexColor("#CBD5E1")

        # 1. Deep Obsidian Canvas
        canvas.setFillColor(BG_DEEP)
        canvas.rect(0, 0, w, h, fill=1, stroke=0)

        # 2. Ambient Layered Geometric Glow Orbs
        canvas.setFillColor(colors.HexColor("#0D1B44"))
        canvas.circle(w - 40, h - 60, 230, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor("#16113A"))
        canvas.circle(45, 110, 210, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor("#09112B"))
        canvas.circle(w - 40, h - 60, 175, fill=1, stroke=0)

        # 3. Subtle Tech Dot-Matrix Grid (Top-Right & Bottom-Left)
        canvas.setFillColor(colors.HexColor("#1E2D59"))
        for row in range(8):
            for col in range(10):
                canvas.circle(w - 28 - col * 14, h - 36 - row * 14, 1.1, fill=1, stroke=0)
        for row in range(6):
            for col in range(10):
                canvas.circle(28 + col * 14, 42 + row * 14, 1.1, fill=1, stroke=0)

        # 4. Concentric Cyber Rings behind Hero Title
        for r_val, col_hex, lw in ((195, "#14244F", 0.7), (155, "#1B2859", 0.8), (118, "#251E54", 0.6)):
            canvas.setStrokeColor(colors.HexColor(col_hex))
            canvas.setLineWidth(lw)
            canvas.circle(w / 2, h * 0.57, r_val, fill=0, stroke=1)

        # 5. Top & Bottom Multi-Tone Neon Strips
        canvas.setFillColor(CYAN)
        canvas.rect(0, h - 8, w * 0.45, 8, fill=1, stroke=0)
        canvas.setFillColor(PURPLE)
        canvas.rect(w * 0.45, h - 8, w * 0.30, 8, fill=1, stroke=0)
        canvas.setFillColor(MAGENTA)
        canvas.rect(w * 0.75, h - 8, w * 0.25, 8, fill=1, stroke=0)

        canvas.setFillColor(MAGENTA)
        canvas.rect(0, 0, w * 0.35, 7, fill=1, stroke=0)
        canvas.setFillColor(PURPLE)
        canvas.rect(w * 0.35, 0, w * 0.30, 7, fill=1, stroke=0)
        canvas.setFillColor(CYAN)
        canvas.rect(w * 0.65, 0, w * 0.35, 7, fill=1, stroke=0)

        # 6. Outer Sleek Cyber Frame + Corner Brackets
        m = 16 * mm
        canvas.setStrokeColor(colors.HexColor("#1E2E5C"))
        canvas.setLineWidth(0.9)
        canvas.roundRect(m, m, w - 2 * m, h - 2 * m, 10, fill=0, stroke=1)

        bl = 22
        canvas.setStrokeColor(CYAN_BRT)
        canvas.setLineWidth(2.4)
        canvas.line(m, h - m - bl, m, h - m)
        canvas.line(m, h - m, m + bl, h - m)
        canvas.line(w - m - bl, h - m, w - m, h - m)
        canvas.line(w - m, h - m, w - m, h - m - bl)

        canvas.setStrokeColor(MAGENTA)
        canvas.line(m, m + bl, m, m)
        canvas.line(m, m, m + bl, m)
        canvas.line(w - m - bl, m, w - m, m)
        canvas.line(w - m, m, w - m, m + bl)

        # 7. Top Edition Pill + ELISHA • MUSADDIK Brand Lockup
        pill_w, pill_h = 250, 22
        canvas.setFillColor(BG_CARD)
        canvas.setStrokeColor(CYAN)
        canvas.setLineWidth(1.0)
        canvas.roundRect((w - pill_w) / 2, h - 94, pill_w, pill_h, 11, fill=1, stroke=1)
        canvas.setFillColor(CYAN_BRT)
        canvas.setFont(bold_font, 8.4)
        canvas.drawCentredString(w / 2, h - 86, "NEET UG 2027  •  MASTER PRACTICE EDITION")

        canvas.setFillColor(WHITE_C)
        canvas.setFont(bold_font, 21)
        canvas.drawCentredString(w / 2, h - 134, brand_txt)
        canvas.setFillColor(TEXT_MUTED)
        canvas.setFont(bold_font, 8.8)
        canvas.drawCentredString(w / 2, h - 153, "NEET UG MASTER PRACTICE QUESTION BANK")

        canvas.setStrokeColor(colors.HexColor("#273B75"))
        canvas.setLineWidth(0.8)
        canvas.line(w * 0.24, h - 171, w * 0.76, h - 171)
        canvas.setFillColor(MAGENTA)
        canvas.circle(w / 2, h - 171, 3.0, fill=1, stroke=0)

        # 8. Center Hero Block (Subject Pill + Dynamic 1-or-2 Line Chapter Title + Neon Bar)
        sub_w = max(112, canvas.stringWidth(subj_txt, bold_font, 10.2) + 34)
        canvas.setFillColor(colors.HexColor("#1E1245"))
        canvas.setStrokeColor(MAGENTA)
        canvas.setLineWidth(1.2)
        canvas.roundRect((w - sub_w) / 2, h - 246, sub_w, 24, 12, fill=1, stroke=1)
        canvas.setFillColor(colors.HexColor("#F9A8D4"))
        canvas.setFont(bold_font, 10.0)
        canvas.drawCentredString(w / 2, h - 237.5, subj_txt)

        title_lines, title_sz = _wrap_cover_title(canvas, topic, bold_font, w - 114)
        if len(title_lines) == 1:
            ty = h - 306
            canvas.setFont(bold_font, title_sz)
            canvas.setFillColor(colors.HexColor("#0E3A5D"))
            canvas.drawCentredString(w / 2 + 1.5, ty - 1.5, title_lines[0])
            canvas.setFillColor(WHITE_C)
            canvas.drawCentredString(w / 2, ty, title_lines[0])
            bar_y = h - 330
        else:
            ty1 = h - 292
            ty2 = ty1 - (title_sz + 7)
            canvas.setFont(bold_font, title_sz)
            for ty, ln in ((ty1, title_lines[0]), (ty2, title_lines[1])):
                canvas.setFillColor(colors.HexColor("#0E3A5D"))
                canvas.drawCentredString(w / 2 + 1.4, ty - 1.4, ln)
                canvas.setFillColor(WHITE_C)
                canvas.drawCentredString(w / 2, ty, ln)
            bar_y = ty2 - 20

        bar_w = 192
        canvas.setFillColor(CYAN_BRT)
        canvas.roundRect((w - bar_w) / 2, bar_y, bar_w * 0.58, 3.8, 2, fill=1, stroke=0)
        canvas.setFillColor(MAGENTA)
        canvas.roundRect((w - bar_w) / 2 + bar_w * 0.62, bar_y, bar_w * 0.38, 3.8, 2, fill=1, stroke=0)

        canvas.setFillColor(TEXT_SOFT)
        canvas.setFont(reg_font, 9.6)
        canvas.drawCentredString(w / 2, bar_y - 23, hero_subline)

        # 9. Four Glassmorphic Neon KPI Cards
        cards = [
            (str(total_q), "QUESTIONS", CYAN_BRT),
            (str(max_marks), "MAX MARKS", MAGENTA),
            ("3 ROUNDS", "R2 • R3 • R4", PURPLE),
            ("OMR + SOL", "FULL KEY", GOLD_C),
        ]
        gap = 10
        card_w = (w - 2 * m - 36 - 3 * gap) / 4.0
        card_h = 74
        start_x = m + 18
        card_y = h - 472
        for i, (big, small, accent) in enumerate(cards):
            cx = start_x + i * (card_w + gap)
            canvas.setFillColor(BG_CARD)
            canvas.setStrokeColor(colors.HexColor("#223263"))
            canvas.setLineWidth(0.9)
            canvas.roundRect(cx, card_y, card_w, card_h, 8, fill=1, stroke=1)
            canvas.setFillColor(accent)
            canvas.roundRect(cx + 8, card_y + card_h - 4, card_w - 16, 4, 2, fill=1, stroke=0)
            canvas.setFillColor(WHITE_C)
            canvas.setFont(bold_font, 16.2 if len(big) <= 5 else 13.0)
            canvas.drawCentredString(cx + card_w / 2, card_y + 37, big)
            canvas.setFillColor(accent)
            canvas.setFont(bold_font, 7.5)
            canvas.drawCentredString(cx + card_w / 2, card_y + 16, small)

        # 10. Feature Matrix Panel ("INSIDE THIS MASTER QUESTION BANK")
        box_x = m + 18
        box_w = w - 2 * m - 36
        box_h = 138
        box_y = card_y - 162
        canvas.setFillColor(BG_CARD2)
        canvas.setStrokeColor(colors.HexColor("#273A72"))
        canvas.setLineWidth(1.0)
        canvas.roundRect(box_x, box_y, box_w, box_h, 10, fill=1, stroke=1)

        canvas.setFillColor(CYAN_BRT)
        canvas.setFont(bold_font, 8.6)
        canvas.drawString(box_x + 18, box_y + box_h - 22, "INSIDE THIS MASTER QUESTION BANK")
        canvas.setStrokeColor(colors.HexColor("#23366B"))
        canvas.line(box_x + 18, box_y + box_h - 29, box_x + box_w - 18, box_y + box_h - 29)

        feats = [
            ("R2 • NEET Standard", "Direct NCERT facts, diagrams & core applications", CYAN_BRT),
            ("R3 • NEET Tough", "4-Statement combos, Assertion-Reason & 2-step traps", BLUE_ELEC),
            ("R4 • Rank Booster", "5-Statement NTA counts & multi-concept numericals", MAGENTA),
            ("OMR & Exam Traps", "Visual bubble key, full explanations & weak-spot index", GOLD_C),
        ]
        col_w = (box_w - 36) / 2.0
        for idx, (ft, fd, fc) in enumerate(feats):
            col = idx % 2
            row = idx // 2
            fx = box_x + 18 + col * (col_w + 6)
            fy = box_y + box_h - 54 - row * 46
            canvas.setFillColor(fc)
            canvas.circle(fx + 4, fy + 3, 3.6, fill=1, stroke=0)
            canvas.setFillColor(WHITE_C)
            canvas.setFont(bold_font, 9.4)
            canvas.drawString(fx + 14, fy, ft)
            canvas.setFillColor(TEXT_MUTED)
            canvas.setFont(reg_font, 7.6)
            canvas.drawString(fx + 14, fy - 13, fd)

        # 11. Bottom Motivation Pill + Signature Footer
        mot_w = 276
        canvas.setFillColor(colors.HexColor("#17143A"))
        canvas.setStrokeColor(PURPLE)
        canvas.setLineWidth(1.0)
        canvas.roundRect((w - mot_w) / 2, 122, mot_w, 30, 15, fill=1, stroke=1)
        canvas.setFillColor(GOLD_C)
        canvas.setFont(bold_font, 11.0)
        canvas.drawCentredString(w / 2, 133, "Attempt   •   Analyse   •   Dominate NEET")

        canvas.setFillColor(TEXT_MUTED)
        canvas.setFont(reg_font, 8.5)
        canvas.drawCentredString(w / 2, 84, f"Crafted with precision by ELISHA • MUSADDIK   |   {date_str}")

        canvas.restoreState()

    return _draw_cover


def build_pdf(data: dict[str, Any], topic: str, count: int, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    bold_font = styles["_bold_font"]
    questions = data["questions"]
    total_q = len(questions)
    subject = str(data.get("subject") or "NEET UG")
    counts = data.get("counts") or {
        "R2": sum(1 for q in questions if q.get("round") == "R2"),
        "R3": sum(1 for q in questions if q.get("round") == "R3"),
        "R4": sum(1 for q in questions if q.get("round") == "R4"),
    }
    max_marks = total_q * 4
    time_mins = max(10, round(total_q * 1.1))

    doc = BaseDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=16.5 * mm,
        title=f"{topic} | {total_q}Q Question Bank | {BRAND_NAME}",
        author=BRAND_NAME,
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    reg_font = styles.get("_reg_font") or "Helvetica"
    _cov_diag_n = sum(1 for q in questions if q.get("diagram_id") or q.get("diagram_image_path") or q.get("diagram_spec"))
    _cov_ms_n = sum(1 for q in questions if "STATEMENT" in str(q.get("type") or "").upper())
    _cov_fib_n = sum(1 for q in questions if q.get("type") == "FILL IN THE BLANKS")
    doc.addPageTemplates([
        PageTemplate(
            id="cover",
            frames=frame,
            onPage=_make_neon_cyber_cover_drawer(
                topic=topic,
                subject=subject,
                total_q=total_q,
                bold_font=bold_font,
                reg_font=reg_font,
                diag_n=_cov_diag_n,
                ms_n=_cov_ms_n,
                fib_n=_cov_fib_n,
            ),
        ),
        PageTemplate(id="qb", frames=frame, onPage=_make_page_drawer(topic, subject, bold_font)),
    ])

    story: list[Any] = []

    # ---- PAGE 1: FUTURISTIC NEON CYBER COVER (Drawn full-bleed on PageTemplate 'cover') ----
    story += [NextPageTemplate("qb"), Spacer(1, 1), PageBreak()]

    # ---- PAGE 2: PRACTICE GUIDE + 4 STAT CARDS + DIFFICULTY MIX ----
    story.append(_section_banner(
        f"{_p(topic)}  —  Practice Blueprint",
        "Structured 3-round NCERT practice booklet with OMR Answer Key, Detailed Solutions & Weak-Spot Analysis.",
        INDIGO_DEEP, BG_PURPLE, "#1E1B4B", bold_font, styles,
    ))
    story.append(Spacer(1, 7))

    stats_tbl = Table(
        [
            [
                Paragraph(str(total_q), styles["StatNum"]),
                Paragraph(str(max_marks), styles["StatNum"]),
                Paragraph(f"~{time_mins} min", styles["StatNum"]),
                Paragraph("3", styles["StatNum"]),
            ],
            [
                Paragraph("QUESTIONS", styles["StatLbl"]),
                Paragraph("MAX MARKS (+4/-1)", styles["StatLbl"]),
                Paragraph("TIME TARGET", styles["StatLbl"]),
                Paragraph("DIFFICULTY ROUNDS", styles["StatLbl"]),
            ],
        ],
        colWidths=[44.5 * mm] * 4,
    )
    stats_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), TEAL),
        ("BACKGROUND", (1, 0), (1, -1), BLUE),
        ("BACKGROUND", (2, 0), (2, -1), GOLD),
        ("BACKGROUND", (3, 0), (3, -1), PURPLE),
        ("LINEBEFORE", (1, 0), (1, -1), 1.8, WHITE),
        ("LINEBEFORE", (2, 0), (2, -1), 1.8, WHITE),
        ("LINEBEFORE", (3, 0), (3, -1), 1.8, WHITE),
        ("TOPPADDING", (0, 0), (-1, 0), 9),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
    ]))
    story.extend([stats_tbl, Spacer(1, 6)])
    diag_n = sum(1 for q in questions if q.get("diagram_id") or q.get("diagram_image_path") or q.get("diagram_spec"))
    fib_n = sum(1 for q in questions if q.get("type") == "FILL IN THE BLANKS")
    ms_n = sum(1 for q in questions if "STATEMENT" in str(q.get("type") or "").upper())
    if diag_n > 0 or fib_n > 0 or ms_n > 0:
        mix_parts = []
        if diag_n > 0:
            mix_parts.append(f"<b>Diagrams:</b> {diag_n}")
        if ms_n > 0:
            mix_parts.append(f"<b>Multi-Statement:</b> {ms_n}")
        if fib_n > 0:
            mix_parts.append(f"<b>Fill in the Blanks:</b> {fib_n}")
        other_n = max(0, total_q - diag_n - fib_n - ms_n)
        mix_parts.append(f"<b>MCQs:</b> {other_n}")
        mix_bar = Table(
            [[Paragraph("   •   ".join(mix_parts), ParagraphStyle("MixBar", fontName=bold_font, fontSize=8.0, textColor=INDIGO_DEEP, alignment=TA_CENTER))]],
            colWidths=[178 * mm],
        )
        mix_bar.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), BG_TEAL),
            ("BOX", (0, 0), (-1, -1), 0.5, TEAL),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ]))
        story.extend([mix_bar, Spacer(1, 8)])

    story.append(Paragraph("HOW TO USE THIS QUESTION BANK", styles["SectionH"]))
    for col_hex, rule in [
        ("#059669", "<b>Marking Scheme:</b> +4 for every correct answer, -1 for wrong, 0 for skipped."),
        ("#2563EB", "<b>Solve Round by Round:</b> Finish R2 → R3 → R4 with a strict timer (~1 min per question)."),
        ("#7C3AED", "<b>Check OMR Key First:</b> Score yourself on the Scorecard before opening Detailed Solutions."),
        ("#E11D48", "<b>Fix Every Trap:</b> Read the red Exam Trap strip on wrong questions and re-attempt after 48 hours."),
    ]:
        story.append(Paragraph(f'<font color="{col_hex}"><b>▸</b></font>  {rule}', styles["Body"]))

    story.append(Spacer(1, 8))
    story.append(Paragraph("DIFFICULTY MIX BREAKDOWN", styles["SectionH"]))
    mix_rows = [
        [Paragraph("Round", styles["TblHead"]), Paragraph("Focus & Question Types", styles["TblHead"]), Paragraph("Qs", styles["TblHead"])],
        [Paragraph('<font color="#059669"><b>R2 • NEET Standard</b></font>', styles["Small"]), Paragraph("Direct NCERT facts, exceptions, match-the-columns & direct concept applications.", styles["Small"]), Paragraph(f'<font color="#059669"><b>{counts.get("R2", 0)}</b></font>', styles["CenterBold"])],
        [Paragraph('<font color="#2563EB"><b>R3 • NEET Tough</b></font>', styles["Small"]), Paragraph("Statement I/II, Assertion-Reason, close distractor options & 2-step logic.", styles["Small"]), Paragraph(f'<font color="#2563EB"><b>{counts.get("R3", 0)}</b></font>', styles["CenterBold"])],
        [Paragraph('<font color="#E11D48"><b>R4 • Rank Booster</b></font>', styles["Small"]), Paragraph("Multi-concept numericals, tricky NCERT twists & topper-grade synthesis.", styles["Small"]), Paragraph(f'<font color="#E11D48"><b>{counts.get("R4", 0)}</b></font>', styles["CenterBold"])],
    ]
    mix_tbl = Table(mix_rows, colWidths=[40 * mm, 118 * mm, 20 * mm])
    mix_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO_DEEP),
        ("BACKGROUND", (0, 1), (-1, 1), BG_GREEN),
        ("BACKGROUND", (0, 2), (-1, 2), BG_BLUE),
        ("BACKGROUND", (0, 3), (-1, 3), BG_RED),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER_SOFT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([mix_tbl, PageBreak()])

    # ---- SECTION 1: FRAMED QUESTION CARDS BY ROUND ----
    round_meta = {
        "R2": ("ROUND 1  •  R2 NEET STANDARD", "Direct NCERT lines, high-yield facts, match-the-columns, and core applications.", GREEN, BG_GREEN, "#059669"),
        "R3": ("ROUND 2  •  R3 NEET TOUGH", "Statement I/II, Assertion-Reason, close distractors, and two-step conceptual reasoning.", BLUE, BG_BLUE, "#2563EB"),
        "R4": ("ROUND 3  •  R4 RANK BOOSTER", "Multi-concept numericals and topper-level analytical traps.", CORAL, BG_RED, "#E11D48"),
    }

    current_round = None
    for idx, q in enumerate(questions, 1):
        rc = q.get("round", "R2")
        rtitle, rdesc, rcol, rbg, rhex = round_meta.get(rc, round_meta["R2"])
        if rc != current_round:
            if current_round is not None:
                story.append(Spacer(1, 5))
            current_round = rc
            rcnt = counts.get(rc, 0)
            story.append(_section_banner(f"{rtitle}  ({rcnt} Questions)", rdesc, rcol, rbg, rhex, bold_font, styles))
            story.append(Spacer(1, 6))

        story.append(_build_question_card(idx, q, rcol, rbg, rhex, styles))

    # ---- SECTION 2: SCORECARD + MISTAKE LOG ----
    story.append(PageBreak())
    story.append(_section_banner(
        "PERFORMANCE SCORECARD & MISTAKE LOG",
        "Record your score immediately after solving: Score = (4 × Correct) - Wrong.",
        PURPLE, BG_PURPLE, "#7C3AED", bold_font, styles,
    ))
    story.append(Spacer(1, 7))
    sc_rows = [
        [Paragraph(h, styles["TblHead"]) for h in ("Round", "Total Qs", "Attempted", "Correct", "Wrong", "Score")],
        [Paragraph('<font color="#059669"><b>R2 NEET Standard</b></font>', styles["Small"]), Paragraph(str(counts.get("R2", 0)), styles["CenterBold"]), "", "", "", ""],
        [Paragraph('<font color="#2563EB"><b>R3 NEET Tough</b></font>', styles["Small"]), Paragraph(str(counts.get("R3", 0)), styles["CenterBold"]), "", "", "", ""],
        [Paragraph('<font color="#E11D48"><b>R4 Rank Booster</b></font>', styles["Small"]), Paragraph(str(counts.get("R4", 0)), styles["CenterBold"]), "", "", "", ""],
        [Paragraph("<b>TOTAL</b>", styles["Small"]), Paragraph(f"<b>{total_q}</b>", styles["CenterBold"]), "", "", "", Paragraph(f"<b>/ {max_marks}</b>", styles["CenterBold"])],
    ]
    sc_tbl = Table(sc_rows, colWidths=[46 * mm, 24 * mm, 27 * mm, 27 * mm, 27 * mm, 27 * mm])
    sc_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO_DEEP),
        ("BACKGROUND", (0, 4), (-1, 4), BG_AMBER),
        ("GRID", (0, 0), (-1, -1), 0.55, BORDER_SOFT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([sc_tbl, Spacer(1, 12)])

    story.append(Paragraph("MISTAKE LOG (TRACK YOUR TOP ERRORS)", styles["SectionH"]))
    ml_rows = [[Paragraph(h, styles["TblHead"]) for h in ("Q#", "Error Type (Concept / Silly / Formula / Memory)", "Correct Key Point to Revise")]]
    for _ in range(10):
        ml_rows.append(["", "", ""])
    ml_tbl = Table(ml_rows, colWidths=[16 * mm, 76 * mm, 86 * mm])
    ml_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, BG_PALE]),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_SOFT),
        ("TOPPADDING", (0, 0), (-1, -1), 7.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7.5),
    ]))
    story.append(ml_tbl)

    # ---- SECTION 3: AUTO-PAGINATED VISUAL OMR ANSWER KEY (100 Qs PER SHEET — ZERO OVERFLOW!) ----
    story.append(PageBreak())
    omr_items = [(q["answer"], q.get("round", "R2")) for q in questions]
    omr_chunk_size = 100  # 5 cols × 20 rows = ~133 mm height -> fits cleanly on EVERY A4 page!
    for chunk_start in range(0, len(omr_items), omr_chunk_size):
        chunk = omr_items[chunk_start : chunk_start + omr_chunk_size]
        q_from = chunk_start + 1
        q_to = chunk_start + len(chunk)
        if chunk_start > 0:
            story.append(PageBreak())
        story.append(_section_banner(
            f"VISUAL OMR ANSWER KEY  (Q{q_from} – Q{q_to})",
            "Bubble Legend:  Green = R2 Standard   •   Blue = R3 Tough   •   Rose = R4 Rank Booster",
            INDIGO_DEEP, BG_TEAL, "#1E1B4B", bold_font, styles,
        ))
        story.append(Spacer(1, 8))
        grid = OMRKeyGrid(chunk, bold_font=bold_font, start_num=q_from, cols=5)
        grid.hAlign = "CENTER"
        story.append(grid)

    # ---- SECTION 4: DETAILED SOLUTIONS + EXAM TRAPS ----
    story.append(PageBreak())
    story.append(_section_banner(
        f"DETAILED SOLUTIONS & EXAM TRAPS  ({total_q} Questions)",
        "Step-by-step NCERT explanations with highlighted red Exam Trap alerts for every question.",
        GREEN, BG_GREEN, "#059669", bold_font, styles,
    ))
    story.append(Spacer(1, 6))

    for idx, q in enumerate(questions, 1):
        rc = q.get("round", "R2")
        _, _, rcol, rbg, rhex = round_meta.get(rc, round_meta["R2"])
        story.append(_build_solution_card(idx, q, rcol, rbg, rhex, styles))

    # ---- SECTION 5: WEAK-SPOT CONCEPT FINDER ----
    story.append(PageBreak())
    story.append(_section_banner(
        "WEAK-SPOT CONCEPT FINDER",
        "Circle the questions you missed below — any concept with 2+ misses needs immediate NCERT revision.",
        PURPLE, BG_PURPLE, "#7C3AED", bold_font, styles,
    ))
    story.append(Spacer(1, 7))
    concept_map: dict[str, list[int]] = defaultdict(list)
    for idx, q in enumerate(questions, 1):
        c_key = str(q.get("concept") or topic).strip()[:50]
        concept_map[c_key].append(idx)

    ws_rows = [[Paragraph(h, styles["TblHead"]) for h in ("Concept / Subtopic", "Total Qs", "Question Numbers")]]
    for cname, qnums in sorted(concept_map.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:45]:
        shown = ", ".join(f"Q{n}" for n in qnums[:18])
        if len(qnums) > 18:
            shown += f" … (+{len(qnums) - 18} more)"
        ws_rows.append([
            Paragraph(f"<b>{_p(cname)}</b>", styles["Small"]),
            Paragraph(str(len(qnums)), styles["CenterBold"]),
            Paragraph(shown, styles["Small"]),
        ])

    ws_tbl = Table(ws_rows, colWidths=[66 * mm, 20 * mm, 92 * mm], repeatRows=1)
    ws_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, BG_PURPLE]),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_SOFT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.0),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(ws_tbl)

    doc.build(story)
    return out_path


async def create_question_pdf(
    topic: str,
    count: int,
    progress_cb: ProgressCallback | None = None,
) -> tuple[Path, dict[str, Any]]:
    data = await generate_questions(topic, count, progress_cb=progress_cb)
    if progress_cb is not None:
        try:
            await progress_cb(len(data["questions"]), count, "Rendering Coaching-Grade PDF...")
        except Exception:
            pass
    actual_n = len(data["questions"])
    out_path = OUTPUT_DIR / _safe_filename(topic, actual_n)
    await asyncio.to_thread(build_pdf, data, topic, actual_n, out_path)
    return out_path, data

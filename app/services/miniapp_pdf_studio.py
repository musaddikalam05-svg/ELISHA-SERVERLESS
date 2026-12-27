# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v8.0 — Advanced AI-Powered Colourful Practice Booklet PDF Studio.

Builds a multi-section, print-ready colourful NEET practice & solutions PDF booklet:
  Page 1      : Vibrant Cover Page (ELISHA + 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 signature + Live Session Score + 4 KPI tiles)
  Section 00  : Syllabus (Subjects & numbered chapters)
  Read First  : Marking Scheme (+4/-1/0), 5-Step Strategy, Question-Type Distribution Chart
  Section 01  : Question Paper (Coloured Type pills, line-by-line Statement / Assertion-Reason stems)
  Section 02  : Scorecard & Mistake Log (Pre-filled 1st attempt + Retry row + Mistake Log table)
  Section 03  : Colourful OMR Answer Key (4-column authentic bubble grid)
  Section 04  : AI Performance Analytics & Personal Coach Insight
  Section 05  : Detailed AI Solutions (Concept / Given-ToFind-Solution / Why Correct / Distractors / Remember)
  Section 06  : Weak-Spot Finder (Grouped by Question Type + Missed Q highlight + Closing Emblem)
"""
from __future__ import annotations

import asyncio
from datetime import datetime
import html
import io
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
from urllib import request as urllib_request
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
PDF_OUT_DIR = ROOT_DIR / "data" / "generated_practice_pdfs"

# Signature ELISHA Colour Palette (Rich Emerald-Teal + Royal Indigo + Warm Gold + Crimson)
C_DARK = colors.HexColor("#062C2B")
C_TEAL = colors.HexColor("#0D9488")
C_EMERALD = colors.HexColor("#10B981")
C_EMERALD_BG = colors.HexColor("#ECFDF5")
C_INDIGO = colors.HexColor("#4F46E5")
C_INDIGO_BG = colors.HexColor("#EEF2FF")
C_PURPLE = colors.HexColor("#7C3AED")
C_PURPLE_BG = colors.HexColor("#F5F3FF")
C_GOLD = colors.HexColor("#D97706")
C_GOLD_BRIGHT = colors.HexColor("#FACC15")
C_GOLD_BG = colors.HexColor("#FFFBEB")
C_CRIMSON = colors.HexColor("#DC2626")
C_CRIMSON_BG = colors.HexColor("#FEF2F2")
C_BLUE = colors.HexColor("#2563EB")
C_BLUE_BG = colors.HexColor("#EFF6FF")
C_SLATE = colors.HexColor("#0F172A")
C_MUTED = colors.HexColor("#475569")
C_LIGHT_MUTED = colors.HexColor("#64748B")
C_BORDER = colors.HexColor("#CBD5E1")
C_SOFT_BG = colors.HexColor("#F8FAFC")
C_WHITE = colors.white

QTYPE_PALETTE: dict[str, tuple[Any, Any]] = {
    "Statement Based": (C_INDIGO, C_INDIGO_BG),
    "Assertion Reason": (C_PURPLE, C_PURPLE_BG),
    "Concept Direct": (C_TEAL, C_EMERALD_BG),
    "Numerical": (C_BLUE, C_BLUE_BG),
    "Incorrect / Except": (C_CRIMSON, C_CRIMSON_BG),
}


def classify_question_type(q: dict[str, Any]) -> str:
    txt = str(q.get("question_text") or "")
    low = txt.lower()
    if "assertion" in low and "reason" in low:
        return "Assertion Reason"
    if (
        "statement i" in low
        or "statement 1" in low
        or "given below are two statements" in low
        or "given below are three statements" in low
        or bool(re.search(r"(?:^|\s)I\.\s+.+?\s+II\.\s+", txt))
    ):
        return "Statement Based"
    if any(k in low for k in ("incorrect", "not correct", "not a ", "not true", "except", "false statement", "wrong statement")):
        return "Incorrect / Except"
    opts = " ".join(str(q.get(f"option_{k}") or "") for k in ("a", "b", "c", "d"))
    if (
        re.search(r"\d+\s*(?:%|cm|mm|km|m/s|m\s*s|kg|mol|atm|ohm|volt|v|a|j|n|k|hz|ev|pa|s\b)", low + " " + opts.lower())
        or any(k in low for k in ("calculate", "magnitude", "percentage error", "value of", "ratio of", "velocity", "acceleration"))
    ):
        return "Numerical"
    return "Concept Direct"


def split_question_lines(text: str) -> list[str]:
    """Format Statement I/II/III, Assertion (A)/Reason (R), I./II./III. & Choose the correct... cleanly line-by-line."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return []
    # Insert newline markers before structured labels
    patterns = [
        r"(?=(?:Statement\s*(?:I{1,3}|IV|V|[1-4])\s*[:\-]))",
        r"(?=(?:Assertion(?:\s*\(\s*A\s*\)|\s+A)?\s*[:\-]))",
        r"(?=(?:Reason(?:\s*\(\s*R\s*\)|\s+R)?\s*[:\-]))",
        r"(?=(?:Choose\s+the\s+correct\s+(?:answer|option|statement)s?\.?))",
        r"(?=(?:In\s+the\s+light\s+of\s+the\s+above\s+statements))",
        r"(?<=[.;:?])\s+(?=(?:I{1,3}|IV)\.\s+[A-Z])",
        r"(?:^|\s+)(?=\((?:I{1,3}|IV|V|i{1,3}|iv|v|[1-5])\)\s+[A-Za-z0-9])",
    ]
    for pat in patterns:
        s = re.sub(pat, "\n", s, flags=re.I)
    # Also break right after "Given below are two/three statements:"
    s = re.sub(r"((?:Consider|Read|Given\s+below\s+are|Which\s+of\s+the\s+following)\s+[^:]{0,65}statements?\s*:)\s*", r"\1\n", s, flags=re.I)
    lines = [ln.strip() for ln in s.split("\n") if ln.strip()]
    return lines


def format_stem_pdf_html(text: str) -> str:
    lines = split_question_lines(text)
    out = []
    for ln in lines:
        esc_ln = html.escape(ln)
        esc_ln = re.sub(
            r"^((?:Statement\s*(?:I{1,3}|IV|V|[1-4])|Assertion(?:\s*\(\s*A\s*\)|\s+A)?|Reason(?:\s*\(\s*R\s*\)|\s+R)?)\s*[:\-])",
            r"<b>\1</b>",
            esc_ln,
            flags=re.I,
        )
        esc_ln = re.sub(r"^((?:I{1,3}|IV)\.)\s+", r"<b>\1</b> ", esc_ln)
        out.append(esc_ln)
    return "<br/>".join(out)


def _clean_pdf_text(s: str) -> str:
    """Sanitize characters unsupported by Helvetica/ReportLab built-in fonts cleanly."""
    t = str(s or "")
    repl = {
        "→": " -> ",
        "←": " <- ",
        "⇒": " => ",
        "×": " x ",
        "÷": " / ",
        "±": "+/-",
        "≈": "~",
        "≠": "!=",
        "≤": "<=",
        "≥": ">=",
        "°": " deg ",
        "µ": "u",
        "μ": "u",
        "π": "pi",
        "θ": "theta",
        "Δ": "Delta ",
        "λ": "lambda",
        "ω": "omega",
        "Ω": "Ohm",
        "α": "alpha",
        "β": "beta",
        "γ": "gamma",
        "√": "sqrt",
        "²": "^2",
        "³": "^3",
        "⁻¹": "^-1",
        "⁻²": "^-2",
        "–": "-",
        "—": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "✓": "OK",
        "✕": "X",
    }
    for k, v in repl.items():
        t = t.replace(k, v)
    return t.encode("latin-1", errors="ignore").decode("latin-1")


# ==============================================================================
# GROQ AI DETAILED SOLUTION ENRICHER (CACHED IN SQLITE FOR ZERO-LAG SPEED)
# ==============================================================================
def _get_groq_keys() -> list[str]:
    keys: list[str] = []
    for kname in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
        val = (os.environ.get(kname) or "").strip()
        if val:
            for part in re.split(r"[,;\s]+", val):
                p = part.strip().strip('"').strip("'")
                if p and p not in keys:
                    keys.append(p)
    env_p = ROOT_DIR / ".env"
    if env_p.is_file():
        try:
            for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                if k.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
                    for part in re.split(r"[,;\s]+", v.strip().strip('"').strip("'")):
                        p = part.strip()
                        if p and p not in keys:
                            keys.append(p)
        except Exception:
            pass
    return keys


def _groq_json_sync(system_prompt: str, user_prompt: str, max_tokens: int = 420, timeout_s: float = 9.0) -> dict[str, Any] | None:
    keys = _get_groq_keys()
    if not keys:
        return None
    model = (os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    payload = {
        "model": model,
        "temperature": 0.15,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    raw = json.dumps(payload).encode("utf-8")
    for key in keys[:2]:
        req = urllib_request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=raw,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "ELISHA-PDF-Studio/8.0",
            },
            method="POST",
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
            parsed = json.loads(txt)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


def _ensure_pdf_sol_cache_table() -> None:
    try:
        from app.services import miniapp_db as db
        con = db._connect_app()
        try:
            con.execute("""
                CREATE TABLE IF NOT EXISTS ai_pdf_solutions_cache (
                    question_id INTEGER PRIMARY KEY,
                    solution_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def _load_cached_pdf_solutions(qids: list[int]) -> dict[int, dict[str, Any]]:
    if not qids:
        return {}
    _ensure_pdf_sol_cache_table()
    try:
        from app.services import miniapp_db as db
        con = db._connect_app()
        try:
            ph = ",".join("?" for _ in qids)
            rows = con.execute(
                f"SELECT question_id, solution_json FROM ai_pdf_solutions_cache WHERE question_id IN ({ph})",
                [int(x) for x in qids],
            ).fetchall()
            out = {}
            for r in rows:
                try:
                    out[int(r["question_id"])] = json.loads(r["solution_json"])
                except Exception:
                    pass
            return out
        finally:
            con.close()
    except Exception:
        return {}


def _save_cached_pdf_solution(qid: int, sol: dict[str, Any]) -> None:
    if not qid:
        return
    _ensure_pdf_sol_cache_table()
    try:
        from app.services import miniapp_db as db
        con = db._connect_app()
        try:
            con.execute(
                "INSERT INTO ai_pdf_solutions_cache (question_id, solution_json, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(question_id) DO UPDATE SET solution_json=excluded.solution_json",
                (int(qid), json.dumps(sol, ensure_ascii=False), datetime.now(IST).isoformat(timespec="seconds")),
            )
            con.commit()
        finally:
            con.close()
    except Exception:
        pass


def _local_fallback_solution(q: dict[str, Any], qtype: str) -> dict[str, Any]:
    cor = str(q.get("correct_option") or "A").strip().upper()
    cor_txt = str(q.get(f"option_{cor.lower()}") or cor)
    expl = str(q.get("explanation") or "").strip()
    sub = str(q.get("subject") or "NEET")
    ch = str(q.get("chapter") or "Core Concept")

    distractors = []
    for k in ("A", "B", "C", "D"):
        if k != cor:
            otxt = str(q.get(f"option_{k.lower()}") or "")[:95]
            distractors.append(f"({k}) {otxt}: Does not satisfy the exact NCERT rule tested in {ch}.")

    return {
        "style": "numerical" if qtype == "Numerical" else "conceptual",
        "concept": f"{sub} - {ch}",
        "given": f"Refer to the quantities and conditions stated in the {ch} problem." if qtype == "Numerical" else "",
        "to_find": "Evaluate the target quantity using the standard NCERT relation." if qtype == "Numerical" else "",
        "solution_steps": [expl or f"Applying the core {ch} relation yields option ({cor}) {cor_txt}."] if qtype == "Numerical" else [],
        "why_correct": expl or f"Option ({cor}) {cor_txt} accurately follows the NCERT principle from {ch}.",
        "why_others_wrong": distractors,
        "remember": f"Revise high-yield NCERT statements and key formulas from {ch} before your next mock.",
        "answer": f"({cor}) {cor_txt}",
    }


async def enrich_questions_with_ai_solutions(
    questions: list[dict[str, Any]],
    *,
    max_live_ai: int = 20,
    timeout_budget_s: float = 18.0,
) -> dict[int, dict[str, Any]]:
    qids = [int(q["id"]) for q in questions if q.get("id")]
    cached = await asyncio.to_thread(_load_cached_pdf_solutions, qids)
    results: dict[int, dict[str, Any]] = dict(cached)

    missing = [q for q in questions if int(q.get("id") or 0) not in results]
    has_keys = bool(_get_groq_keys())

    if has_keys and missing:
        sem = asyncio.Semaphore(5)

        async def _gen_one(q: dict[str, Any]) -> tuple[int, dict[str, Any]]:
            qid = int(q.get("id") or 0)
            qtype = q.get("qtype") or classify_question_type(q)
            cor = str(q.get("correct_option") or "A").strip().upper()
            async with sem:
                if qtype == "Numerical":
                    sys_p = (
                        "You are an expert NEET Physics/Chemistry professor writing a crisp booklet solution. Reply JSON ONLY:\n"
                        '{"style":"numerical","given":"short comma-separated given values","to_find":"what to find",'
                        '"concept":"exact formula / principle","solution_steps":["step 1","step 2","step 3"],'
                        '"answer":"final value with unit","remember":"1-line high-yield exam tip"}'
                    )
                else:
                    sys_p = (
                        "You are an expert NEET NCERT faculty writing a crisp booklet solution. Reply JSON ONLY:\n"
                        '{"style":"conceptual","concept":"short NCERT concept",'
                        '"why_correct":"2-sentence crisp explanation of why the correct answer is right",'
                        '"why_others_wrong":["Option X text: why wrong","Option Y text: why wrong","Option Z text: why wrong"],'
                        '"remember":"1 crisp high-yield NCERT memory tip"}'
                    )
                usr_p = (
                    f"Type: {qtype} | Subject: {q.get('subject','')} | Chapter: {q.get('chapter','')}\n"
                    f"Question: {q.get('question_text','')}\n"
                    f"A) {q.get('option_a','')}\nB) {q.get('option_b','')}\nC) {q.get('option_c','')}\nD) {q.get('option_d','')}\n"
                    f"Verified Correct Option: {cor}\n"
                    f"Existing Note: {q.get('explanation') or 'None'}"
                )
                try:
                    ai_out = await asyncio.wait_for(
                        asyncio.to_thread(_groq_json_sync, sys_p, usr_p, 380, 7.5),
                        timeout=8.5,
                    )
                except Exception:
                    ai_out = None

                if isinstance(ai_out, dict) and (ai_out.get("why_correct") or ai_out.get("solution_steps")):
                    fb = _local_fallback_solution(q, qtype)
                    merged = {**fb, **ai_out}
                    await asyncio.to_thread(_save_cached_pdf_solution, qid, merged)
                    return qid, merged
                return qid, _local_fallback_solution(q, qtype)

        batch = missing[:max_live_ai]
        try:
            done = await asyncio.wait_for(asyncio.gather(*(_gen_one(q) for q in batch)), timeout=timeout_budget_s)
            for qid, sol in done:
                results[qid] = sol
        except asyncio.TimeoutError:
            pass

    for q in questions:
        qid = int(q.get("id") or 0)
        if qid not in results:
            results[qid] = _local_fallback_solution(q, q.get("qtype") or classify_question_type(q))
    return results


async def generate_ai_coach_brief(
    title: str,
    total_q: int,
    correct: int,
    wrong: int,
    skipped: int,
    weak_types: list[str],
) -> str:
    acc = round((correct / max(1, correct + wrong)) * 100) if (correct + wrong) > 0 else 0
    if _get_groq_keys():
        sys_p = (
            "You are ELISHA AI NEET Performance Coach. Write a crisp, motivating 3-sentence personalized study brief "
            'in JSON ONLY: {"brief": "3 concise sentences with actionable NEET revision advice"}'
        )
        usr_p = (
            f"Practice Paper: {title}\n"
            f"Total: {total_q} | Correct: {correct} | Wrong: {wrong} | Skipped: {skipped} | Accuracy: {acc}%\n"
            f"Weakest Question Patterns: {', '.join(weak_types) or 'Balanced'}"
        )
        try:
            res = await asyncio.wait_for(asyncio.to_thread(_groq_json_sync, sys_p, usr_p, 180, 6.0), timeout=6.5)
            if isinstance(res, dict) and res.get("brief"):
                return str(res["brief"]).strip()
        except Exception:
            pass

    if acc >= 85 and skipped <= total_q * 0.15:
        return (
            f"Strong command over {title} with {acc}% accuracy! Focus on the few missed questions in Section 05 "
            "and re-attempt only those after 48 hours to lock in full marks on exam day."
        )
    if weak_types:
        return (
            f"Your key mark-recovery zone in {title} is {', '.join(weak_types[:2])}. "
            "Review every wrong and skipped item in Section 05, note the core NCERT rule in your Mistake Log, "
            "and re-test yourself in 2 days to turn misses into guaranteed +4s."
        )
    return (
        f"Consistent analysis turns practice into rank improvement. Fill out the Mistake Log on Section 02, "
        f"study the AI solutions for all {wrong + skipped} missed/skipped questions, and retry this paper in 48 hours."
    )


# ==============================================================================
# CUSTOM VECTOR FLOWABLES (COLOURFUL COVER, BARS, OMR SHEET, 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 EMBLEM)
# ==============================================================================
class MusaddikSignatureEmblem(Flowable):
    """Crisp calligraphic vector signature emblem representing 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 (zero tofu boxes!)."""
    def __init__(self, width: float = 165 * mm, height: float = 20 * mm, dark_bg: bool = False):
        super().__init__()
        self.width = width
        self.height = height
        self.dark_bg = dark_bg

    def draw(self):
        c = self.canv
        cx = self.width / 2.0
        cy = self.height / 2.0
        text_col = C_GOLD_BRIGHT if self.dark_bg else C_DARK
        wing_col = C_GOLD_BRIGHT if self.dark_bg else C_TEAL

        c.saveState()
        # Draw graceful ornamental wings mimicking 𓆩 ... 𓆪
        c.setStrokeColor(wing_col)
        c.setLineWidth(1.8)
        # Left decorative wing
        p_l = c.beginPath()
        p_l.moveTo(cx - 56, cy + 5)
        p_l.curveTo(cx - 72, cy + 9, cx - 78, cy - 1, cx - 64, cy - 6)
        p_l.curveTo(cx - 58, cy - 8, cx - 53, cy - 3, cx - 56, cy + 1)
        c.drawPath(p_l, stroke=1, fill=0)
        # Right decorative wing
        p_r = c.beginPath()
        p_r.moveTo(cx + 56, cy + 5)
        p_r.curveTo(cx + 72, cy + 9, cx + 78, cy - 1, cx + 64, cy - 6)
        p_r.curveTo(cx + 58, cy - 8, cx + 53, cy - 3, cx + 56, cy + 1)
        c.drawPath(p_r, stroke=1, fill=0)

        # Small diamond accents
        c.setFillColor(wing_col)
        for dx in (-82, 82):
            c.circle(cx + dx, cy, 2.2, stroke=0, fill=1)

        # Elegant Bold-Italic Signature Name
        c.setFillColor(text_col)
        c.setFont("Times-BoldItalic", 20)
        c.drawCentredString(cx, cy - 6.5, "Musaddik")
        c.restoreState()


class CoverBannerCard(Flowable):
    """Vibrant Deep Emerald-Teal & Gold Cover Header Card for ELISHA."""
    def __init__(self, width: float, subject_label: str, title: str, date_str: str, subtitle: str):
        super().__init__()
        self.width = width
        self.height = 96 * mm
        self.subject_label = _clean_pdf_text(subject_label.upper())
        self.title = _clean_pdf_text(title)
        self.date_str = _clean_pdf_text(date_str)
        self.subtitle = _clean_pdf_text(subtitle)

    def draw(self):
        c = self.canv
        w, h = self.width, self.height
        c.saveState()

        # Rich deep emerald-teal backdrop with subtle decorative geometric glows
        c.setFillColor(C_DARK)
        c.roundRect(0, 0, w, h, 14, stroke=0, fill=1)

        c.setFillColor(colors.HexColor("#0D4A45"))
        c.circle(w - 18 * mm, h - 14 * mm, 42 * mm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#115E59"))
        c.circle(16 * mm, 12 * mm, 26 * mm, stroke=0, fill=1)

        # Top Gold accent strip
        c.setFillColor(C_GOLD_BRIGHT)
        c.roundRect(14 * mm, h - 10 * mm, 32 * mm, 2.4 * mm, 1.2 * mm, stroke=0, fill=1)

        # Brand Name: ELISHA
        c.setFillColor(C_GOLD_BRIGHT)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(14 * mm, h - 18 * mm, "ELISHA")
        c.setFillColor(colors.HexColor("#99F6E4"))
        c.setFont("Helvetica", 9.5)
        c.drawString(36 * mm, h - 18 * mm, "|  CURATED AI PRACTICE PAPER")

        # Pills: Subject + NEET + PRACTICE SET
        px = 14 * mm
        py = h - 32 * mm
        for pill_txt, bg_c, fg_c in (
            (self.subject_label[:20], C_EMERALD, C_WHITE),
            ("NEET PATTERN", C_INDIGO, C_WHITE),
            ("PRACTICE SET", C_GOLD_BRIGHT, C_DARK),
        ):
            tw = c.stringWidth(pill_txt, "Helvetica-Bold", 8.5) + 12
            c.setFillColor(bg_c)
            c.roundRect(px, py, tw, 17, 8, stroke=0, fill=1)
            c.setFillColor(fg_c)
            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(px + 6, py + 5.2, pill_txt)
            px += tw + 7

        # Main Paper Title (auto-wrap cleanly up to 2 lines)
        c.setFillColor(C_WHITE)
        title_size = 22 if len(self.title) <= 32 else 17.5
        c.setFont("Helvetica-Bold", title_size)
        words = self.title.split()
        line1, line2 = "", ""
        for wd in words:
            test = (line1 + " " + wd).strip()
            if c.stringWidth(test, "Helvetica-Bold", title_size) <= w - 28 * mm and not line2:
                line1 = test
            else:
                line2 = (line2 + " " + wd).strip()
        if line2:
            c.drawString(14 * mm, h - 49 * mm, line1)
            c.drawString(14 * mm, h - 59 * mm, line2[:48])
        else:
            c.drawString(14 * mm, h - 52 * mm, line1)

        # Date & Subtitle
        c.setFillColor(colors.HexColor("#CCFBF1"))
        c.setFont("Helvetica", 10.5)
        c.drawString(14 * mm, h - 71 * mm, f"{self.date_str}   |   {self.subtitle}")

        # Bottom Motto Pill: Attempt · Analyse · Improve
        c.setFillColor(colors.HexColor("#0F3D3A"))
        c.setStrokeColor(C_EMERALD)
        c.setLineWidth(0.8)
        c.roundRect(14 * mm, 10 * mm, 66 * mm, 19, 9.5, stroke=1, fill=1)
        c.setFillColor(C_GOLD_BRIGHT)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawCentredString(14 * mm + 33 * mm, 10 * mm + 6, "Attempt  -  Analyse  -  Improve")

        c.restoreState()


class SectionHeaderBanner(Flowable):
    """Crisp numbered section bar (00 SYLLABUS, 01 QUESTION PAPER, 02 SCORECARD, etc.)."""
    def __init__(self, width: float, num: str, title: str, subtitle: str, accent=C_INDIGO):
        super().__init__()
        self.width = width
        self.height = 19 * mm
        self.num = num
        self.title = _clean_pdf_text(title)
        self.subtitle = _clean_pdf_text(subtitle)
        self.accent = accent

    def draw(self):
        c = self.canv
        w, h = self.width, self.height
        c.saveState()
        c.setFillColor(C_SOFT_BG)
        c.setStrokeColor(C_BORDER)
        c.setLineWidth(0.7)
        c.roundRect(0, 0, w, h, 8, stroke=1, fill=1)
        # Left colour accent bar
        c.setFillColor(self.accent)
        c.roundRect(0, 0, 5, h, 2, stroke=0, fill=1)
        # Section Number Badge
        c.setFillColor(self.accent)
        c.roundRect(11, h - 14.5 * mm, 13 * mm, 10.5 * mm, 5, stroke=0, fill=1)
        c.setFillColor(C_WHITE)
        c.setFont("Helvetica-Bold", 12)
        c.drawCentredString(11 + 6.5 * mm, h - 10.8 * mm, self.num)
        # Title & Subtitle
        c.setFillColor(C_SLATE)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(28 * mm, h - 8.5 * mm, self.title)
        c.setFillColor(C_MUTED)
        c.setFont("Helvetica", 9)
        c.drawString(28 * mm, h - 14.2 * mm, self.subtitle[:95])
        c.restoreState()


class OMRBubbleSheetFlowable(Flowable):
    """Authentic 4-column colourful OMR Answer Key bubble grid."""
    def __init__(self, width: float, questions: list[dict[str, Any]], user_answers: dict[str, str]):
        super().__init__()
        self.width = width
        self.questions = questions
        self.user_answers = user_answers
        self.cols = 4 if len(questions) >= 12 else max(1, min(4, len(questions)))
        self.rows_per_col = (len(questions) + self.cols - 1) // self.cols
        self.row_h = 8.2 * mm
        self.header_h = 7.5 * mm
        self.height = self.header_h + self.rows_per_col * self.row_h + 6 * mm

    def draw(self):
        c = self.canv
        gap = 4 * mm
        col_w = (self.width - gap * (self.cols - 1)) / self.cols
        c.saveState()

        for col_idx in range(self.cols):
            x0 = col_idx * (col_w + gap)
            y_top = self.height - 2 * mm

            # Column header pill
            c.setFillColor(C_DARK)
            c.roundRect(x0, y_top - self.header_h, col_w, self.header_h, 4, stroke=0, fill=1)
            c.setFillColor(C_WHITE)
            c.setFont("Helvetica-Bold", 8.5)
            c.drawCentredString(x0 + 5.5 * mm, y_top - self.header_h + 2.3 * mm, "Q")
            bubble_area_x = x0 + 11 * mm
            step_x = (col_w - 13 * mm) / 4.0
            for oi, opt_l in enumerate(("A", "B", "C", "D")):
                c.drawCentredString(bubble_area_x + step_x * (oi + 0.5), y_top - self.header_h + 2.3 * mm, opt_l)

            for r_idx in range(self.rows_per_col):
                q_idx = col_idx * self.rows_per_col + r_idx
                if q_idx >= len(self.questions):
                    break
                q = self.questions[q_idx]
                cor = str(q.get("correct_option") or "A").strip().upper()
                u_sel = str(self.user_answers.get(str(q.get("id"))) or self.user_answers.get(str(q_idx)) or "").strip().upper()

                ry = y_top - self.header_h - (r_idx + 1) * self.row_h
                if r_idx % 2 == 0:
                    c.setFillColor(C_SOFT_BG)
                    c.rect(x0, ry, col_w, self.row_h, stroke=0, fill=1)

                c.setFillColor(C_SLATE)
                c.setFont("Helvetica-Bold", 8.5)
                c.drawCentredString(x0 + 5.5 * mm, ry + 2.6 * mm, str(q_idx + 1))

                for oi, opt_l in enumerate(("A", "B", "C", "D")):
                    bx = bubble_area_x + step_x * (oi + 0.5)
                    by = ry + self.row_h / 2.0
                    rad = 2.9 * mm
                    if opt_l == cor:
                        c.setFillColor(C_EMERALD)
                        c.setStrokeColor(C_EMERALD)
                        c.circle(bx, by, rad, stroke=1, fill=1)
                        c.setFillColor(C_WHITE)
                        c.setFont("Helvetica-Bold", 7.8)
                        c.drawCentredString(bx, by - 2.6, opt_l)
                    elif opt_l == u_sel and u_sel != cor:
                        c.setFillColor(C_CRIMSON_BG)
                        c.setStrokeColor(C_CRIMSON)
                        c.setLineWidth(1.0)
                        c.circle(bx, by, rad, stroke=1, fill=1)
                        c.setFillColor(C_CRIMSON)
                        c.setFont("Helvetica-Bold", 7.5)
                        c.drawCentredString(bx, by - 2.6, opt_l)
                    else:
                        c.setFillColor(C_WHITE)
                        c.setStrokeColor(C_BORDER)
                        c.setLineWidth(0.7)
                        c.circle(bx, by, rad, stroke=1, fill=1)
                        c.setFillColor(C_LIGHT_MUTED)
                        c.setFont("Helvetica", 7.5)
                        c.drawCentredString(bx, by - 2.5, opt_l)

        c.restoreState()


class DistributionBarChartFlowable(Flowable):
    """Colourful horizontal bar chart for Question Type Distribution (WHAT'S IN THIS PAPER)."""
    def __init__(self, width: float, counts: list[tuple[str, int]], total: int):
        super().__init__()
        self.width = width
        self.counts = counts
        self.total = max(1, total)
        self.row_h = 8.5 * mm
        self.height = len(counts) * self.row_h + 4 * mm

    def draw(self):
        c = self.canv
        label_w = 42 * mm
        val_w = 16 * mm
        bar_max_w = max(30 * mm, self.width - label_w - val_w - 6 * mm)
        c.saveState()
        for idx, (qtype, cnt) in enumerate(self.counts):
            y = self.height - (idx + 1) * self.row_h
            accent, _ = QTYPE_PALETTE.get(qtype, (C_TEAL, C_EMERALD_BG))
            c.setFillColor(C_SLATE)
            c.setFont("Helvetica-Bold", 9)
            c.drawString(2, y + 2.6 * mm, _clean_pdf_text(qtype))

            # Background track
            bx = label_w
            c.setFillColor(colors.HexColor("#E2E8F0"))
            c.roundRect(bx, y + 2.2 * mm, bar_max_w, 4.2 * mm, 2 * mm, stroke=0, fill=1)
            # Filled proportion
            fill_w = max(4 * mm, bar_max_w * (cnt / self.total))
            c.setFillColor(accent)
            c.roundRect(bx, y + 2.2 * mm, fill_w, 4.2 * mm, 2 * mm, stroke=0, fill=1)

            c.setFillColor(accent)
            c.setFont("Helvetica-Bold", 9.5)
            c.drawRightString(self.width - 2, y + 2.6 * mm, f"{cnt} Qs")
        c.restoreState()


class NumberedCanvas(rl_canvas.Canvas):
    """Adds clean ELISHA header & 'Attempt · Analyse · Improve | PAGE X / Y' footer on every page."""
    def __init__(self, *args, paper_title: str = "Practice Set", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._paper_title = _clean_pdf_text(paper_title)[:58]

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

    def _draw_chrome(self, page_count: int):
        pnum = self._pageNumber
        w, h = A4
        if pnum == 1:
            return  # Cover page stays full-bleed clean!
        self.saveState()
        # Top Header
        self.setStrokeColor(C_BORDER)
        self.setLineWidth(0.6)
        self.line(15 * mm, h - 13 * mm, w - 15 * mm, h - 13 * mm)
        self.setFillColor(C_TEAL)
        self.setFont("Helvetica-Bold", 9)
        self.drawString(15 * mm, h - 10.5 * mm, "ELISHA")
        self.setFillColor(C_LIGHT_MUTED)
        self.setFont("Helvetica", 8.5)
        self.drawRightString(w - 15 * mm, h - 10.5 * mm, self._paper_title)

        # Bottom Footer
        self.line(15 * mm, 13 * mm, w - 15 * mm, 13 * mm)
        self.setFillColor(C_LIGHT_MUTED)
        self.setFont("Helvetica-Oblique", 8.2)
        self.drawString(15 * mm, 8.5 * mm, "Attempt  -  Analyse  -  Improve   |   ELISHA Academy Pro")
        self.setFillColor(C_SLATE)
        self.setFont("Helvetica-Bold", 8.2)
        self.drawRightString(w - 15 * mm, 8.5 * mm, f"PAGE {pnum} / {page_count}")
        self.restoreState()


# ==============================================================================
# MAIN PDF BUILDER FUNCTION
# ==============================================================================
def build_practice_pdf_sync(
    *,
    paper_title: str,
    student_name: str,
    questions: list[dict[str, Any]],
    solutions_map: dict[int, dict[str, Any]],
    user_answers: dict[str, str],
    time_spent_sec: int,
    ai_coach_brief: str,
    out_path: Path,
) -> dict[str, Any]:
    now_ist = datetime.now(IST)
    date_str = now_ist.strftime("%d %b %Y")
    total_q = len(questions)
    max_marks = total_q * 4
    min_target = max(5, total_q)

    # Classify questions + group syllabus + compute user stats
    type_buckets: dict[str, list[int]] = {}
    missed_by_type: dict[str, list[int]] = {}
    syllabus_map: dict[str, dict[str, int]] = {}
    correct_cnt = wrong_cnt = skipped_cnt = 0
    missed_q_nums: list[int] = []

    for idx, q in enumerate(questions):
        qnum = idx + 1
        qt = q.get("qtype") or classify_question_type(q)
        q["qtype"] = qt
        type_buckets.setdefault(qt, []).append(qnum)

        sub = str(q.get("subject") or "General").strip()
        ch = str(q.get("chapter") or "Core Concepts").strip()
        syllabus_map.setdefault(sub, {})
        syllabus_map[sub][ch] = syllabus_map[sub].get(ch, 0) + 1

        cor = str(q.get("correct_option") or "A").strip().upper()
        u_sel = str(user_answers.get(str(q.get("id"))) or user_answers.get(str(idx)) or "").strip().upper()
        if u_sel not in ("A", "B", "C", "D"):
            skipped_cnt += 1
            missed_q_nums.append(qnum)
            missed_by_type.setdefault(qt, []).append(qnum)
        elif u_sel == cor:
            correct_cnt += 1
        else:
            wrong_cnt += 1
            missed_q_nums.append(qnum)
            missed_by_type.setdefault(qt, []).append(qnum)

    score = correct_cnt * 4 - wrong_cnt
    attempted_cnt = correct_cnt + wrong_cnt
    accuracy_pct = round((correct_cnt / attempted_cnt) * 100) if attempted_cnt > 0 else 0
    tm_m, tm_s = divmod(max(0, int(time_spent_sec or 0)), 60)
    time_fmt = f"{tm_m}:{tm_s:02d}"

    subjects_list = list(syllabus_map.keys())
    subject_pill = subjects_list[0] if len(subjects_list) == 1 else f"{len(subjects_list)} SUBJECTS MIX"
    total_chapters = sum(len(chs) for chs in syllabus_map.values())
    qtype_counts = sorted([(k, len(v)) for k, v in type_buckets.items()], key=lambda x: x[1], reverse=True)

    # Styles
    base_styles = getSampleStyleSheet()
    st_body = ParagraphStyle("EBody", parent=base_styles["Normal"], fontName="Helvetica", fontSize=9.6, leading=14, textColor=C_SLATE)
    st_muted = ParagraphStyle("EMuted", parent=st_body, fontSize=8.8, leading=12.5, textColor=C_MUTED)
    st_bold = ParagraphStyle("EBold", parent=st_body, fontName="Helvetica-Bold", fontSize=10, leading=14, textColor=C_SLATE)
    st_qstem = ParagraphStyle("EQStem", parent=st_body, fontName="Helvetica", fontSize=10.2, leading=14.8, textColor=C_SLATE)
    st_opt = ParagraphStyle("EOpt", parent=st_body, fontName="Helvetica", fontSize=9.4, leading=13, textColor=C_SLATE)
    st_sec_lbl = ParagraphStyle("ESecLbl", parent=st_body, fontName="Helvetica-Bold", fontSize=8.2, leading=11, textColor=C_INDIGO)
    st_center = ParagraphStyle("ECenter", parent=st_body, alignment=1)
    st_center_muted = ParagraphStyle("ECenterMuted", parent=st_muted, alignment=1)

    content_w = A4[0] - 30 * mm
    story: list[Any] = []

    # ==========================================================================
    # PAGE 1: VIBRANT COVER PAGE
    # ==========================================================================
    story.append(
        CoverBannerCard(
            content_w,
            subject_label=subject_pill,
            title=paper_title,
            date_str=date_str,
            subtitle=f"{total_chapters} chapter(s)  -  {len(subjects_list)} subject(s)  -  Syllabus on Page 2",
        )
    )
    story.append(Spacer(1, 8 * mm))

    # 4 Colourful KPI Tiles
    def _kpi_cell(val: str, lbl: str, accent, bg):
        p_val = Paragraph(f'<font color="{accent.hexval()}" size="20"><b>{html.escape(val)}</b></font>', st_center)
        p_lbl = Paragraph(f'<font color="#475569" size="7.8"><b>{html.escape(lbl)}</b></font>', st_center)
        t = Table([[p_val], [p_lbl]], colWidths=[(content_w - 9 * mm) / 4.0])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("BOX", (0, 0), (-1, -1), 1.0, accent),
            ("TOPPADDING", (0, 0), (-1, 0), 10),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
            ("ROUNDEDCORNERS", [8, 8, 8, 8]),
        ]))
        return t

    kpi_row = Table(
        [[
            _kpi_cell(str(total_q), "QUESTIONS", C_INDIGO, C_INDIGO_BG),
            _kpi_cell(str(max_marks), "MAX MARKS", C_EMERALD, C_EMERALD_BG),
            _kpi_cell(f"~{min_target}", "MIN TARGET", C_GOLD, C_GOLD_BG),
            _kpi_cell(str(len(type_buckets)), "Q-TYPES", C_PURPLE, C_PURPLE_BG),
        ]],
        colWidths=[content_w / 4.0] * 4,
    )
    kpi_row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story.append(kpi_row)
    story.append(Spacer(1, 7 * mm))

    # Student's Live Practice Session Summary Banner on Cover
    sess_banner = Table(
        [[
            Paragraph(
                f'<b>STUDENT PRACTICE SNAPSHOT</b>  -  {_clean_pdf_text(student_name)}<br/>'
                f'<font color="#0D9488"><b>Score: {score:+d} / {max_marks}</b></font>   |   '
                f'<b>Accuracy: {accuracy_pct}%</b>   |   '
                f'<font color="#10B981"><b>{correct_cnt} Correct</b></font>  -  '
                f'<font color="#DC2626"><b>{wrong_cnt} Wrong</b></font>  -  '
                f'<font color="#D97706"><b>{skipped_cnt} Skipped</b></font>   |   '
                f'Time: <b>{time_fmt}</b>',
                st_center,
            )
        ]],
        colWidths=[content_w],
    )
    sess_banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_SOFT_BG),
        ("BOX", (0, 0), (-1, -1), 1.0, C_TEAL),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(sess_banner)
    story.append(Spacer(1, 14 * mm))

    # Presented With Gratitude By 𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪 + ELISHA
    story.append(Paragraph('<font color="#64748B" size="8.5"><b>PRESENTED WITH GRATITUDE BY</b></font>', st_center))
    story.append(Spacer(1, 2 * mm))
    story.append(MusaddikSignatureEmblem(width=content_w, height=16 * mm, dark_bg=False))
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            'A free gift of learning for every student of <font color="#0D9488"><b>ELISHA</b></font>',
            st_center,
        )
    )
    story.append(Spacer(1, 10 * mm))
    story.append(
        Paragraph(
            '<font color="#64748B" size="8">AI-verified NEET practice booklet powered by ELISHA Academy Pro. '
            'Cross-verify critical facts with NCERT before the final exam.</font>',
            st_center_muted,
        )
    )
    story.append(PageBreak())

    # ==========================================================================
    # PAGE 2: SECTION 00 — SYLLABUS
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "00",
            "SYLLABUS",
            f"{total_chapters} chapter(s) across {len(subjects_list)} subject(s) covered in this paper",
            accent=C_TEAL,
        )
    )
    story.append(Spacer(1, 6 * mm))

    for sub_name, ch_dict in syllabus_map.items():
        sub_q_total = sum(ch_dict.values())
        rows_syl = [
            [
                Paragraph(f'<font color="#FFFFFF"><b>{_clean_pdf_text(sub_name.upper())}</b></font>', st_bold),
                Paragraph(f'<font color="#CCFBF1"><b>{len(ch_dict)} chapter(s)  |  {sub_q_total} Qs</b></font>', ParagraphStyle("RSub", parent=st_muted, alignment=2)),
            ]
        ]
        for ci, (ch_name, ch_cnt) in enumerate(ch_dict.items(), 1):
            rows_syl.append([
                Paragraph(f'<font color="#0D9488"><b>{ci:02d}</b></font>   {_clean_pdf_text(ch_name)}', st_body),
                Paragraph(f'<b>{ch_cnt} Qs</b>', ParagraphStyle("RCh", parent=st_muted, alignment=2)),
            ])
        t_syl = Table(rows_syl, colWidths=[content_w * 0.76, content_w * 0.24])
        t_syl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), C_DARK),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_SOFT_BG]),
            ("BOX", (0, 0), (-1, -1), 0.8, C_BORDER),
            ("LINEBELOW", (0, 1), (-1, -2), 0.4, C_BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        story.append(t_syl)
        story.append(Spacer(1, 5 * mm))

    story.append(PageBreak())

    # ==========================================================================
    # PAGE 3: READ THIS FIRST & PAPER BLUEPRINT
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "i",
            "READ THIS FIRST",
            "Two minutes now saves marks later — attempt in one sitting with your notes shut",
            accent=C_INDIGO,
        )
    )
    story.append(Spacer(1, 5 * mm))

    # Marking Scheme NEET Pattern
    ms_tbl = Table(
        [[
            Paragraph('<font color="#10B981" size="16"><b>+4</b></font><br/><font color="#065F46" size="8"><b>CORRECT ANSWER</b></font>', st_center),
            Paragraph('<font color="#DC2626" size="16"><b>-1</b></font><br/><font color="#991B1B" size="8"><b>WRONG ANSWER</b></font>', st_center),
            Paragraph('<font color="#475569" size="16"><b>0</b></font><br/><font color="#334155" size="8"><b>SKIPPED</b></font>', st_center),
        ]],
        colWidths=[content_w / 3.0] * 3,
    )
    ms_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), C_EMERALD_BG),
        ("BACKGROUND", (1, 0), (1, 0), C_CRIMSON_BG),
        ("BACKGROUND", (2, 0), (2, 0), C_SOFT_BG),
        ("BOX", (0, 0), (0, 0), 0.9, C_EMERALD),
        ("BOX", (1, 0), (1, 0), 0.9, C_CRIMSON),
        ("BOX", (2, 0), (2, 0), 0.9, C_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(ms_tbl)
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("<i>Blind guessing costs marks — build the exact discipline you need on NEET exam day.</i>", st_center_muted))
    story.append(Spacer(1, 5 * mm))

    # 5-Step How To Use This Paper
    story.append(Paragraph('<font color="#4F46E5"><b>HOW TO USE THIS PAPER</b></font>', st_bold))
    story.append(Spacer(1, 2.5 * mm))
    steps = [
        ("1", "Go in order, with a timer.", "Aim for ~1 minute per question. Finish in one sitting with your notes closed."),
        ("2", "Do not peek at the key.", "The OMR answer key and detailed AI solutions sit at the back for a reason."),
        ("3", "Analyse, don't just score.", "Fill the Scorecard & log every miss as Concept Gap, Silly Slip, or Guess."),
        ("4", "Use the Weak-Spot Finder.", "Section 06 groups your misses by question pattern so you know what to drill first."),
        ("5", "Retry only the missed ones after 2 days.", "A lucky guess is not mastery — turn every missed question into a guaranteed +4."),
    ]
    step_rows = []
    for num, head, desc in steps:
        step_rows.append([
            Paragraph(f'<font color="#FFFFFF"><b>{num}</b></font>', st_center),
            Paragraph(f'<b>{head}</b>  <font color="#475569">{desc}</font>', st_body),
        ])
    t_steps = Table(step_rows, colWidths=[10 * mm, content_w - 10 * mm])
    t_steps.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), C_INDIGO),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [C_WHITE, C_SOFT_BG]),
        ("BOX", (0, 0), (-1, -1), 0.7, C_BORDER),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, C_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (1, 0), (1, -1), 8),
    ]))
    story.append(t_steps)
    story.append(Spacer(1, 6 * mm))

    # What's In This Paper (Bar Chart)
    story.append(Paragraph('<font color="#0D9488"><b>WHAT\'S IN THIS PAPER (QUESTION TYPE DISTRIBUTION)</b></font>', st_bold))
    story.append(Spacer(1, 2.5 * mm))
    story.append(DistributionBarChartFlowable(content_w, qtype_counts, total_q))
    story.append(Spacer(1, 6 * mm))

    quote_box = Table(
        [[Paragraph('<font color="#065F46"><b>"Every question you miss today becomes guaranteed marks tomorrow."</b></font>', st_center)]],
        colWidths=[content_w],
    )
    quote_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_EMERALD_BG),
        ("BOX", (0, 0), (-1, -1), 0.9, C_EMERALD),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(quote_box)
    story.append(PageBreak())

    # ==========================================================================
    # SECTION 01: QUESTION PAPER (LINE-BY-LINE FORMATTED)
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "01",
            "QUESTION PAPER",
            f"{total_q} questions  -  {max_marks} marks  -  Attempt in order",
            accent=C_INDIGO,
        )
    )
    story.append(Spacer(1, 5 * mm))

    for idx, q in enumerate(questions):
        qnum = idx + 1
        qtype = q["qtype"]
        accent, soft_bg = QTYPE_PALETTE.get(qtype, (C_TEAL, C_EMERALD_BG))
        stem_html = format_stem_pdf_html(_clean_pdf_text(q.get("question_text") or ""))

        opts_txt = [
            f'<b>(A)</b> {html.escape(_clean_pdf_text(q.get("option_a") or ""))}',
            f'<b>(B)</b> {html.escape(_clean_pdf_text(q.get("option_b") or ""))}',
            f'<b>(C)</b> {html.escape(_clean_pdf_text(q.get("option_c") or ""))}',
            f'<b>(D)</b> {html.escape(_clean_pdf_text(q.get("option_d") or ""))}',
        ]
        # 2-column options if short, stacked if long
        max_opt_len = max(len(str(q.get(f"option_{k}") or "")) for k in ("a", "b", "c", "d"))
        if max_opt_len <= 42:
            opt_tbl = Table(
                [
                    [Paragraph(opts_txt[0], st_opt), Paragraph(opts_txt[1], st_opt)],
                    [Paragraph(opts_txt[2], st_opt), Paragraph(opts_txt[3], st_opt)],
                ],
                colWidths=[(content_w - 14) / 2.0] * 2,
            )
            opt_tbl.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        else:
            opt_tbl = Table([[Paragraph(o, st_opt)] for o in opts_txt], colWidths=[content_w - 14])
            opt_tbl.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))

        q_head = Table(
            [[
                Paragraph(
                    f'<font color="{accent.hexval()}"><b>Q{qnum}.</b></font>  '
                    f'<font color="{accent.hexval()}" size="7.8"><b>[{html.escape(qtype.upper())}]</b></font>  '
                    f'<font color="#64748B" size="7.8">{html.escape(_clean_pdf_text(q.get("chapter") or ""))}</font>',
                    st_body,
                ),
                Paragraph('<font color="#0D9488" size="8"><b>+4 / -1</b></font>', ParagraphStyle("MRight", parent=st_muted, alignment=2)),
            ]],
            colWidths=[content_w - 26 * mm, 20 * mm],
        )
        q_head.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))

        q_card = Table(
            [[q_head], [Paragraph(stem_html, st_qstem)], [opt_tbl]],
            colWidths=[content_w],
        )
        q_card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), C_WHITE),
            ("BOX", (0, 0), (-1, -1), 0.7, C_BORDER),
            ("LINEBEFORE", (0, 0), (0, -1), 3.0, accent),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(KeepTogether([q_card, Spacer(1, 3.8 * mm)]))

    story.append(PageBreak())

    # ==========================================================================
    # SECTION 02: SCORECARD & MISTAKE LOG
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "02",
            "SCORECARD & MISTAKE LOG",
            "Review your first attempt and log every mistake before retrying in 48 hours",
            accent=C_GOLD,
        )
    )
    story.append(Spacer(1, 5 * mm))

    sc_rows = [
        [
            Paragraph("<b>ATTEMPT</b>", st_bold),
            Paragraph("<b>ATTEMPTED</b>", st_center),
            Paragraph("<b>CORRECT</b>", st_center),
            Paragraph("<b>WRONG</b>", st_center),
            Paragraph("<b>SKIPPED</b>", st_center),
            Paragraph(f"<b>SCORE / {max_marks}</b>", st_center),
            Paragraph("<b>TIME</b>", st_center),
        ],
        [
            Paragraph("<b>First attempt (Mini App)</b>", st_body),
            Paragraph(f"<b>{attempted_cnt}</b>", st_center),
            Paragraph(f'<font color="#10B981"><b>{correct_cnt}</b></font>', st_center),
            Paragraph(f'<font color="#DC2626"><b>{wrong_cnt}</b></font>', st_center),
            Paragraph(f'<font color="#D97706"><b>{skipped_cnt}</b></font>', st_center),
            Paragraph(f'<font color="#4F46E5"><b>{score:+d} / {max_marks}</b></font>', st_center),
            Paragraph(f"<b>{time_fmt}</b>", st_center),
        ],
        [
            Paragraph("Retry (wrong ones, after 2 days)", st_muted),
            Paragraph("", st_center), Paragraph("", st_center), Paragraph("", st_center),
            Paragraph("", st_center), Paragraph("", st_center), Paragraph("", st_center),
        ],
    ]
    t_sc = Table(sc_rows, colWidths=[content_w * 0.28] + [content_w * 0.12] * 6)
    t_sc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), C_WHITE),
        ("BACKGROUND", (0, 1), (-1, 1), C_EMERALD_BG),
        ("BACKGROUND", (0, 2), (-1, 2), C_WHITE),
        ("GRID", (0, 0), (-1, -1), 0.6, C_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    # Make header text white cleanly
    for ci, lbl in enumerate(("ATTEMPT", "ATTEMPTED", "CORRECT", "WRONG", "SKIPPED", f"SCORE / {max_marks}", "TIME")):
        sc_rows[0][ci] = Paragraph(f'<font color="#FFFFFF" size="8"><b>{lbl}</b></font>', st_center if ci > 0 else st_body)
    t_sc = Table(sc_rows, colWidths=[content_w * 0.28] + [content_w * 0.12] * 6)
    t_sc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_DARK),
        ("BACKGROUND", (0, 1), (-1, 1), C_EMERALD_BG),
        ("BACKGROUND", (0, 2), (-1, 2), C_WHITE),
        ("GRID", (0, 0), (-1, -1), 0.6, C_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(t_sc)
    story.append(Spacer(1, 2.5 * mm))
    story.append(Paragraph("<i>Score = 4 x correct - 1 x wrong. Skipped questions score 0.</i>", st_muted))
    story.append(Spacer(1, 6 * mm))

    story.append(Paragraph('<font color="#D97706"><b>MISTAKE LOG</b></font>  -  <font color="#475569" size="8.8">Log every wrong or lucky answer to eliminate repeat errors.</font>', st_bold))
    story.append(Spacer(1, 2.5 * mm))

    ml_rows = [[
        Paragraph('<font color="#FFFFFF" size="8"><b>Q NO.</b></font>', st_center),
        Paragraph('<font color="#FFFFFF" size="8"><b>WHAT WENT WRONG?</b></font>', st_body),
        Paragraph('<font color="#FFFFFF" size="8"><b>ONE-LINE FIX / CONCEPT TO REVISE</b></font>', st_body),
    ]]
    prefill = missed_q_nums[:12]
    total_ml_rows = max(12, len(prefill))
    for i in range(total_ml_rows):
        q_lbl = f"Q{prefill[i]}" if i < len(prefill) else ""
        ml_rows.append([
            Paragraph(f'<font color="#DC2626"><b>{q_lbl}</b></font>', st_center),
            Paragraph('<font color="#475569" size="8">[ ] Concept gap   [ ] Silly slip   [ ] Guessed</font>', st_body),
            Paragraph("", st_body),
        ])
    t_ml = Table(ml_rows, colWidths=[16 * mm, 68 * mm, content_w - 84 * mm])
    t_ml.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_GOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_SOFT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t_ml)
    story.append(PageBreak())

    # ==========================================================================
    # SECTION 03: COLOURFUL OMR ANSWER KEY + SECTION 04: AI COACH ANALYTICS
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "03",
            "OMR ANSWER KEY",
            "Green filled bubble = Verified Correct Option  |  Red outlined bubble = Your wrong pick",
            accent=C_EMERALD,
        )
    )
    story.append(Spacer(1, 5 * mm))
    story.append(OMRBubbleSheetFlowable(content_w, questions, user_answers))
    story.append(Spacer(1, 8 * mm))

    story.append(
        SectionHeaderBanner(
            content_w,
            "04",
            "AI PERFORMANCE ANALYTICS & COACH BRIEF",
            "Personalized ELISHA AI strategy based on your session performance",
            accent=C_PURPLE,
        )
    )
    story.append(Spacer(1, 4 * mm))
    coach_card = Table(
        [[Paragraph(f'<font color="#5B21B6"><b>ELISHA AI COACH INSIGHT</b></font><br/><br/>{html.escape(_clean_pdf_text(ai_coach_brief))}', st_body)]],
        colWidths=[content_w],
    )
    coach_card.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_PURPLE_BG),
        ("BOX", (0, 0), (-1, -1), 1.0, C_PURPLE),
        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    story.append(coach_card)
    story.append(PageBreak())

    # ==========================================================================
    # SECTION 05: DETAILED AI SOLUTIONS
    # ==========================================================================
    story.append(
        SectionHeaderBanner(
            content_w,
            "05",
            "DETAILED AI SOLUTIONS",
            "Concept, why it is right, why other options are wrong & high-yield NCERT memory tips",
            accent=C_TEAL,
        )
    )
    story.append(Spacer(1, 5 * mm))

    for idx, q in enumerate(questions):
        qnum = idx + 1
        qid = int(q.get("id") or 0)
        qtype = q["qtype"]
        accent, _ = QTYPE_PALETTE.get(qtype, (C_TEAL, C_EMERALD_BG))
        cor = str(q.get("correct_option") or "A").strip().upper()
        cor_txt = _clean_pdf_text(str(q.get(f"option_{cor.lower()}") or ""))
        u_sel = str(user_answers.get(str(qid)) or user_answers.get(str(idx)) or "").strip().upper()

        if u_sel == cor:
            u_tag = '<font color="#10B981"><b>[YOUR PICK: CORRECT +4]</b></font>'
        elif u_sel in ("A", "B", "C", "D"):
            u_tag = f'<font color="#DC2626"><b>[YOU PICKED ({u_sel}) -1]</b></font>'
        else:
            u_tag = '<font color="#D97706"><b>[SKIPPED 0]</b></font>'

        sol = solutions_map.get(qid) or _local_fallback_solution(q, qtype)
        parts: list[Any] = []
        parts.append([
            Paragraph(
                f'<font color="{accent.hexval()}"><b>Q{qnum}.</b></font>  '
                f'<font color="{accent.hexval()}" size="7.8"><b>[{html.escape(qtype.upper())}]</b></font>  {u_tag}',
                st_body,
            )
        ])
        parts.append([Paragraph(format_stem_pdf_html(_clean_pdf_text(q.get("question_text") or "")), st_qstem)])
        parts.append([
            Paragraph(
                f'<font color="#065F46"><b>CORRECT ANSWER:  ({cor}) {html.escape(cor_txt)}</b></font>',
                ParagraphStyle("AnsBar", parent=st_bold, backColor=C_EMERALD_BG, borderPadding=5),
            )
        ])

        if sol.get("style") == "numerical" and sol.get("solution_steps"):
            if sol.get("given"):
                parts.append([Paragraph(f'<font color="#2563EB"><b>GIVEN:</b></font> {html.escape(_clean_pdf_text(str(sol["given"])))}', st_body)])
            if sol.get("to_find"):
                parts.append([Paragraph(f'<font color="#2563EB"><b>TO FIND:</b></font> {html.escape(_clean_pdf_text(str(sol["to_find"])))}', st_body)])
            if sol.get("concept"):
                parts.append([Paragraph(f'<font color="#4F46E5"><b>CONCEPT:</b></font> {html.escape(_clean_pdf_text(str(sol["concept"])))}', st_body)])
            steps_html = "<br/>".join(
                f"<b>{si}.</b> {html.escape(_clean_pdf_text(str(step)))}"
                for si, step in enumerate(sol.get("solution_steps") or [], 1)
            )
            parts.append([Paragraph(f'<font color="#0D9488"><b>SOLUTION:</b></font><br/>{steps_html}', st_body)])
        else:
            if sol.get("concept"):
                parts.append([Paragraph(f'<font color="#4F46E5"><b>CONCEPT:</b></font> {html.escape(_clean_pdf_text(str(sol["concept"])))}', st_body)])
            if sol.get("why_correct"):
                parts.append([Paragraph(f'<font color="#0D9488"><b>WHY THIS IS CORRECT:</b></font> {html.escape(_clean_pdf_text(str(sol["why_correct"])))}', st_body)])
            wrongs = sol.get("why_others_wrong") or []
            if wrongs:
                w_html = "<br/>".join(
                    f'<font color="#DC2626"><b>X</b></font>  {html.escape(_clean_pdf_text(str(w)))}'
                    for w in wrongs[:3]
                )
                parts.append([Paragraph(f'<font color="#DC2626"><b>WHY THE OTHER OPTIONS ARE WRONG:</b></font><br/>{w_html}', st_body)])

        if sol.get("remember"):
            parts.append([
                Paragraph(
                    f'<font color="#92400E"><b>REMEMBER:</b>  {html.escape(_clean_pdf_text(str(sol["remember"])))}</font>',
                    ParagraphStyle("RemBar", parent=st_body, backColor=C_GOLD_BG, borderPadding=5),
                )
            ])

        sol_card = Table(parts, colWidths=[content_w])
        sol_card.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), C_WHITE),
            ("BOX", (0, 0), (-1, -1), 0.7, C_BORDER),
            ("LINEBEFORE", (0, 0), (0, -1), 3.0, C_EMERALD),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.append(KeepTogether([sol_card, Spacer(1, 4 * mm)]))

    # ==========================================================================
    # SECTION 06: WEAK-SPOT FINDER + CLOSING SIGNATURE
    # ==========================================================================
    story.append(Spacer(1, 4 * mm))
    story.append(
        SectionHeaderBanner(
            content_w,
            "06",
            "WEAK-SPOT FINDER",
            "Questions grouped by pattern — drill your missed question types first",
            accent=C_CRIMSON,
        )
    )
    story.append(Spacer(1, 5 * mm))

    ws_rows = [[
        Paragraph('<font color="#FFFFFF" size="8.5"><b>QUESTION TYPE</b></font>', st_body),
        Paragraph('<font color="#FFFFFF" size="8.5"><b>ALL QUESTIONS</b></font>', st_body),
        Paragraph('<font color="#FFFFFF" size="8.5"><b>YOUR MISSES / SKIPS</b></font>', st_body),
    ]]
    for qtype, _cnt in qtype_counts:
        all_qs = ", ".join(f"Q{n}" for n in type_buckets.get(qtype, []))
        m_qs = ", ".join(f"Q{n}" for n in missed_by_type.get(qtype, [])) or "None (100%!)"
        accent, _ = QTYPE_PALETTE.get(qtype, (C_TEAL, C_EMERALD_BG))
        ws_rows.append([
            Paragraph(f'<font color="{accent.hexval()}"><b>{html.escape(qtype)}</b></font>', st_body),
            Paragraph(all_qs, st_body),
            Paragraph(f'<font color="{"#DC2626" if missed_by_type.get(qtype) else "#10B981"}"><b>{m_qs}</b></font>', st_body),
        ])
    t_ws = Table(ws_rows, colWidths=[content_w * 0.28, content_w * 0.38, content_w * 0.34])
    t_ws.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_DARK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [C_WHITE, C_SOFT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.6, C_BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(t_ws)
    story.append(Spacer(1, 8 * mm))

    # Closing Emblem Banner
    closing_box = Table(
        [
            [Paragraph('<font color="#FFFFFF" size="11"><b>Every mistake you review today becomes guaranteed NEET marks tomorrow.</b></font>', st_center)],
            [Paragraph('<font color="#CCFBF1" size="9">Revise  -  Retry  -  Repeat   |   ELISHA Academy Pro</font>', st_center)],
            [Paragraph('<font color="#FACC15" size="8.5"><b>PRESENTED WITH LOVE BY</b></font>', st_center)],
            [MusaddikSignatureEmblem(width=content_w - 16, height=15 * mm, dark_bg=True)],
        ],
        colWidths=[content_w],
    )
    closing_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), C_DARK),
        ("BOX", (0, 0), (-1, -1), 1.2, C_GOLD_BRIGHT),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(KeepTogether([closing_box]))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"ELISHA - {_clean_pdf_text(paper_title)}",
        author="Musaddik - ELISHA Academy Pro",
    )
    doc.build(story, canvasmaker=lambda *a, **kw: NumberedCanvas(*a, paper_title=paper_title, **kw))

    return {
        "path": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "total_questions": total_q,
        "max_marks": max_marks,
        "score": score,
        "accuracy_pct": accuracy_pct,
        "correct": correct_cnt,
        "wrong": wrong_cnt,
        "skipped": skipped_cnt,
        "time_fmt": time_fmt,
        "syllabus": syllabus_map,
        "date_str": date_str,
    }


def build_telegram_dm_caption(paper_title: str, meta: dict[str, Any]) -> str:
    syl_lines = []
    for sub, chs in (meta.get("syllabus") or {}).items():
        syl_lines.append(f"🧪 <b>{html.escape(sub)}</b>")
        for ch in list(chs.keys())[:6]:
            syl_lines.append(f"• {html.escape(ch)}")
    syl_block = "\n".join(syl_lines) or "• Mixed NEET Syllabus"

    return (
        f"📘 <b>{html.escape(paper_title)}</b>\n"
        f"<i>Results &amp; AI Solutions — ELISHA Academy Pro</i>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🗂 <b>Practice Set</b> · 📅 {meta['date_str']}\n"
        f"📝 <b>{meta['total_questions']} question(s)</b> · 🎯 <b>{meta['max_marks']} marks</b> · ⏱ ~{max(5, meta['total_questions'])} min\n"
        f"📊 <b>Your Score:</b> {meta['score']:+d}/{meta['max_marks']} ({meta['accuracy_pct']}% acc · "
        f"{meta['correct']}✓ / {meta['wrong']}✗ / {meta['skipped']} skip · {meta['time_fmt']})\n\n"
        f"📚 <b>Syllabus</b>\n"
        f"<blockquote>{syl_block}</blockquote>\n\n"
        "🗂 <b>Inside this paper</b>\n"
        "<blockquote>Question paper · Scorecard &amp; Mistake Log · OMR key\n"
        "AI Performance Coach · Detailed AI solutions · Weak-spot finder</blockquote>\n\n"
        "<i>Attempt first, analyse deeply, retry your misses!</i>\n"
        "✨ <b>ELISHA</b> · Presented with gratitude by <b>𓆩𝓜𝓾𝓼𝓪𝓭𝓭𝓲𝓴𓆪</b>"
    )


async def generate_and_send_practice_pdf_dm(
    bot,
    *,
    user_id: int,
    student_name: str,
    paper_title: str,
    question_ids: list[int],
    user_answers: dict[str, str],
    time_spent_sec: int,
) -> dict[str, Any]:
    from app.services import miniapp_db as db
    from app.services.miniapp_ai_guard import get_verified_answer_key, sanitize_question_dict

    if not question_ids:
        raise ValueError("No questions to include in PDF.")

    qcon = db._connect_quiz_ro()
    if qcon is None:
        raise RuntimeError("Question bank unavailable.")
    try:
        ph = ",".join("?" for _ in question_ids)
        rows = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation "
            f"FROM question_bank WHERE id IN ({ph})",
            [int(x) for x in question_ids],
        ).fetchall()
        by_id = {int(r["id"]): dict(r) for r in rows}
    finally:
        qcon.close()

    ordered_qs: list[dict[str, Any]] = []
    for qid in question_ids:
        raw = by_id.get(int(qid))
        if not raw:
            continue
        clean = sanitize_question_dict(raw)
        cor, expl = get_verified_answer_key(int(qid), str(clean.get("correct_option") or "A"), str(clean.get("explanation") or ""))
        clean["correct_option"] = cor
        clean["explanation"] = expl
        clean["qtype"] = classify_question_type(clean)
        ordered_qs.append(clean)

    if not ordered_qs:
        raise ValueError("Questions could not be loaded.")

    # Enrich detailed AI solutions + AI coach brief concurrently!
    correct_c = wrong_c = skipped_c = 0
    weak_counter: dict[str, int] = {}
    for idx, q in enumerate(ordered_qs):
        u_sel = str(user_answers.get(str(q["id"])) or user_answers.get(str(idx)) or "").strip().upper()
        if u_sel not in ("A", "B", "C", "D"):
            skipped_c += 1
            weak_counter[q["qtype"]] = weak_counter.get(q["qtype"], 0) + 1
        elif u_sel == q["correct_option"]:
            correct_c += 1
        else:
            wrong_c += 1
            weak_counter[q["qtype"]] = weak_counter.get(q["qtype"], 0) + 2

    weak_types = [k for k, _ in sorted(weak_counter.items(), key=lambda x: x[1], reverse=True)[:3]]

    solutions_map, coach_brief = await asyncio.gather(
        enrich_questions_with_ai_solutions(ordered_qs, max_live_ai=min(20, len(ordered_qs)), timeout_budget_s=18.0),
        generate_ai_coach_brief(paper_title, len(ordered_qs), correct_c, wrong_c, skipped_c, weak_types),
    )

    safe_slug = re.sub(r"[^A-Za-z0-9 _-]+", "", _clean_pdf_text(paper_title)).strip()[:48] or "ELISHA_Practice_Set"
    ts_tag = datetime.now(IST).strftime("%Y%m%d_%H%M%S")
    out_file = PDF_OUT_DIR / f"{safe_slug}_{int(user_id)}_{ts_tag}.pdf"

    meta = await asyncio.to_thread(
        build_practice_pdf_sync,
        paper_title=paper_title,
        student_name=student_name,
        questions=ordered_qs,
        solutions_map=solutions_map,
        user_answers=user_answers,
        time_spent_sec=time_spent_sec,
        ai_coach_brief=coach_brief,
        out_path=out_file,
    )

    caption = build_telegram_dm_caption(paper_title, meta)
    pretty_fname = f"{safe_slug}.pdf"

    sent_dm = False
    dm_note = "PDF ready!"
    if bot is not None:
        try:
            with out_file.open("rb") as fh:
                await bot.send_document(
                    chat_id=int(user_id),
                    document=fh,
                    filename=pretty_fname,
                    caption=caption,
                    parse_mode="HTML",
                )
            sent_dm = True
            dm_note = "Sent detailed AI PDF straight to your Telegram DM!"
        except Exception as exc:
            logger.warning("Failed sending practice PDF to DM %s: %s", user_id, exc)
            dm_note = "Could not DM you directly (please press /start in bot DM first) — download link ready below."

    return {
        "ok": True,
        "sent_dm": sent_dm,
        "message": dm_note,
        "filename": pretty_fname,
        "download_token": out_file.name,
        "size_kb": max(1, round(meta["size_bytes"] / 1024)),
        "meta": {k: v for k, v in meta.items() if k != "path"},
    }

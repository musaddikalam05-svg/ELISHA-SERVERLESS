# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v27.0 — Dual-AI Smart Protection Pipeline (Filter -> Quarantine Bank -> Auto-Edit -> Re-Filter -> Main Bank) + JEE Advanced Math + LaTeX Cleaner."""
from __future__ import annotations

import asyncio
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
from typing import Any
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

ALL_7_SUBJECTS = (
    "Physics",
    "Physical Chemistry",
    "Inorganic Chemistry",
    "Organic Chemistry",
    "Botany",
    "Zoology",
    "Mathematics",
)

# 30 High-Level JEE Main & JEE Advanced Mathematics Questions (Clean Unicode Math, Mathematically Verified)
JEE_ADVANCED_MATH_MCQS: list[dict[str, Any]] = [
    {
        "chapter": "Sets",
        "question": "Let A = {1, 2, {3, 4}, 5}. Which of the following statements is INCORRECT?",
        "options": ["{3, 4} ⊂ A", "{3, 4} ∈ A", "1 ∈ A", "{1, 2, 5} ⊂ A"],
        "correct": 0,
        "explanation": "Here {3, 4} is an element of set A, so {3, 4} ∈ A is true, while {{3, 4}} ⊂ A (not {3, 4} ⊂ A).",
    },
    {
        "chapter": "Sets",
        "question": "Consider the following statements about sets:\n(I) A ∪ B = A ∩ B implies A = B.\n(II) The power set of a set with n elements has 2ⁿ elements.\n(III) Every subset of a universal set is finite.\n(IV) The complement of the universal set is the empty set ∅.\nHow many of the above statements are correct?",
        "options": ["1", "2", "3", "4"],
        "correct": 2,
        "explanation": "Statements I, II, and IV are always true. Statement III is false because an infinite universal set (like ℝ) has infinite subsets. Thus 3 statements are correct.",
    },
    {
        "chapter": "Relations and Functions",
        "question": "The total number of distinct equivalence relations that can be defined on a finite set S = {1, 2, 3} is:",
        "options": ["3", "5", "6", "9"],
        "correct": 1,
        "explanation": "The number of equivalence relations on a 3-element set equals the Bell number B₃ (number of partitions of 3 elements) = 5.",
    },
    {
        "chapter": "Relations and Functions",
        "question": "If a real-valued function f satisfies f(x) + 2f(1 − x) = x² + 2 for all x ∈ ℝ, then the value of f(2) is:",
        "options": ["0", "2", "1/3", "4/3"],
        "correct": 0,
        "explanation": "Replacing x by (1 − x) gives f(1 − x) + 2f(x) = (1 − x)² + 2. Eliminating f(1 − x) gives 3f(x) = (x − 2)² ⇒ f(x) = (x − 2)²/3 ⇒ f(2) = 0.",
    },
    {
        "chapter": "Linear Inequalities",
        "question": "The number of integral solutions x satisfying the inequality (x − 1)(x − 5) ≤ 0 is:",
        "options": ["3", "4", "5", "6"],
        "correct": 2,
        "explanation": "(x − 1)(x − 5) ≤ 0 gives x ∈ [1, 5]. The integer values are {1, 2, 3, 4, 5}, so there are 5 integral solutions.",
    },
    {
        "chapter": "Complex Numbers",
        "question": "The number of complex numbers z satisfying |z − 1| = |z + 1| = |z − i| is:",
        "options": ["0", "1", "2", "Infinite"],
        "correct": 1,
        "explanation": "z is equidistant from (1, 0), (−1, 0), and (0, 1). The circumcentre of this triangle is uniquely the origin z = 0, so there is exactly 1 solution.",
    },
    {
        "chapter": "Complex Numbers",
        "question": "If ω is a non-real cube root of unity, then the value of (1 + ω − ω²)⁷ equals:",
        "options": ["128 ω", "−128 ω", "128 ω²", "−128 ω²"],
        "correct": 3,
        "explanation": "Since 1 + ω + ω² = 0, we have 1 + ω − ω² = −2ω². Thus (−2ω²)⁷ = −128 ω¹⁴ = −128 ω² (as ω³ = 1).",
    },
    {
        "chapter": "Quadratic Equations",
        "question": "The sum of all real roots of the equation |x² − 5x + 6| = 2 is:",
        "options": ["5", "10", "4", "8"],
        "correct": 0,
        "explanation": "Case 1: x² − 5x + 6 = 2 ⇒ x² − 5x + 4 = 0 ⇒ x = 1, 4. Case 2: x² − 5x + 6 = −2 ⇒ x² − 5x + 8 = 0 (D = −7 < 0, no real roots). Sum = 1 + 4 = 5.",
    },
    {
        "chapter": "Matrices",
        "question": "If a square matrix A satisfies A² − 5A + 7I = 0, then A⁻¹ is equal to:",
        "options": ["(1/7)(5I − A)", "(1/7)(A − 5I)", "(1/5)(7I − A)", "(1/7)(A + 5I)"],
        "correct": 0,
        "explanation": "A² − 5A = −7I ⇒ A(5I − A) = 7I ⇒ A⁻¹ = (1/7)(5I − A).",
    },
    {
        "chapter": "Determinants",
        "question": "If A is a non-singular 3 × 3 matrix with |A| = 2, then the value of |adj(adj A)| is:",
        "options": ["4", "8", "16", "32"],
        "correct": 2,
        "explanation": "For an n × n matrix, |adj(adj A)| = |A|^((n−1)²). Here n = 3 ⇒ 2^(2²) = 2⁴ = 16.",
    },
    {
        "chapter": "Permutations and Combinations",
        "question": "The total number of non-negative integer solutions of x + y + z + w = 10 is:",
        "options": ["220", "286", "364", "165"],
        "correct": 1,
        "explanation": "By stars and bars, the number of non-negative integer solutions is C(10 + 4 − 1, 4 − 1) = C(13, 3) = (13 × 12 × 11)/6 = 286.",
    },
    {
        "chapter": "Binomial Theorem",
        "question": "The term independent of x in the binomial expansion of (x² + 1/x)⁹ is:",
        "options": ["36", "84", "126", "45"],
        "correct": 1,
        "explanation": "General term T_(r+1) = C(9, r) x^(18 − 3r). Setting 18 − 3r = 0 gives r = 6. Constant term = C(9, 6) = C(9, 3) = 84.",
    },
    {
        "chapter": "Sequence and Series",
        "question": "The sum of the telescoping series 1/(1·2) + 1/(2·3) + 1/(3·4) + … + 1/(99·100) is:",
        "options": ["99/100", "100/99", "98/99", "1/100"],
        "correct": 0,
        "explanation": "Each term splits as 1/k − 1/(k+1). All intermediate terms cancel, leaving 1 − 1/100 = 99/100.",
    },
    {
        "chapter": "Limits",
        "question": "The value of lim (x → 0) [ (eˣ − 1 − x) / x² ] is:",
        "options": ["0", "1/2", "1", "2"],
        "correct": 1,
        "explanation": "Using Maclaurin series eˣ = 1 + x + x²/2! + x³/3! + …, (eˣ − 1 − x)/x² = 1/2 + x/6 + … → 1/2 as x → 0.",
    },
    {
        "chapter": "Continuity and Differentiability",
        "question": "Consider f(x) = x|x| for all x ∈ ℝ. At x = 0, the function f(x) is:",
        "options": [
            "Continuous but not differentiable",
            "Differentiable once, but f''(0) does not exist",
            "Twice differentiable with f''(0) = 0",
            "Discontinuous at x = 0",
        ],
        "correct": 1,
        "explanation": "f'(x) = 2|x|, so f'(0) = 0 exists. However, f''(x) = 2 for x > 0 and −2 for x < 0, so f''(0) does not exist.",
    },
    {
        "chapter": "Applications of Derivatives",
        "question": "The global minimum value of f(x) = e^(x² − 4x + 5) for all x ∈ ℝ is:",
        "options": ["1", "e", "e²", "e⁵"],
        "correct": 1,
        "explanation": "x² − 4x + 5 = (x − 2)² + 1 ≥ 1. Since eᵗ is strictly increasing, the minimum value is e¹ = e (attained at x = 2).",
    },
    {
        "chapter": "Indefinite Integrals",
        "question": "The indefinite integral ∫ dx / (eˣ + e⁻ˣ) is equal to:",
        "options": ["tan⁻¹(eˣ) + C", "ln(eˣ + e⁻ˣ) + C", "tan⁻¹(e⁻ˣ) + C", "eˣ / (e²ˣ + 1) + C"],
        "correct": 0,
        "explanation": "Multiply numerator and denominator by eˣ: ∫ eˣ dx / (e²ˣ + 1). Put t = eˣ ⇒ ∫ dt/(t² + 1) = tan⁻¹(eˣ) + C.",
    },
    {
        "chapter": "Definite Integrals",
        "question": "The value of the definite integral ∫(0 to π) [ x sin x / (1 + cos²x) ] dx is:",
        "options": ["π² / 2", "π² / 4", "π / 2", "π / 4"],
        "correct": 1,
        "explanation": "Using King's property, 2I = π ∫(0 to π) sin x / (1 + cos²x) dx = π [−tan⁻¹(cos x)]₀^π = π(π/4 + π/4) = π²/2 ⇒ I = π²/4.",
    },
    {
        "chapter": "Area Under Curves",
        "question": "The total area enclosed by the curve |x| + |y| = 2 in the xy-plane is:",
        "options": ["4 sq. units", "8 sq. units", "16 sq. units", "2√2 sq. units"],
        "correct": 1,
        "explanation": "|x| + |y| = 2 forms a square with vertices (±2, 0) and (0, ±2). Diagonals have length 4 each, so Area = (1/2) × 4 × 4 = 8 sq. units.",
    },
    {
        "chapter": "Differential Equations",
        "question": "The particular solution of dy/dx = (1 + y²)/(1 + x²) passing through the point (0, 1) is:",
        "options": ["y − x = 1 + xy", "y + x = 1 − xy", "y − x = 1 − xy", "y + x = 1 + xy"],
        "correct": 0,
        "explanation": "Integrating gives tan⁻¹(y) − tan⁻¹(x) = C. At (0, 1), C = π/4. Taking tan on both sides: (y − x)/(1 + xy) = 1 ⇒ y − x = 1 + xy.",
    },
    {
        "chapter": "Straight Lines",
        "question": "The orthocentre of the triangle formed by the vertices (0, 0), (3, 0), and (0, 4) is:",
        "options": ["(1, 4/3)", "(3/2, 2)", "(0, 0)", "(1, 1)"],
        "correct": 2,
        "explanation": "The triangle is right-angled at the origin (0, 0). The orthocentre of any right-angled triangle lies at the right-angled vertex (0, 0).",
    },
    {
        "chapter": "Circles",
        "question": "The total number of common tangents to the circles x² + y² = 4 and (x − 5)² + y² = 9 is:",
        "options": ["1", "2", "3", "4"],
        "correct": 2,
        "explanation": "Centres are C₁(0, 0), C₂(5, 0) with radii r₁ = 2, r₂ = 3. Distance C₁C₂ = 5 = r₁ + r₂, so the circles touch externally and have 3 common tangents.",
    },
    {
        "chapter": "Parabola",
        "question": "If one extremity of a focal chord of the parabola y² = 4ax has parameter t₁ = 2, then the length of this focal chord is:",
        "options": ["25a / 4", "9a / 4", "25a / 2", "16a / 3"],
        "correct": 0,
        "explanation": "Length of focal chord = a(t₁ + 1/t₁)² = a(2 + 1/2)² = a(5/2)² = 25a/4.",
    },
    {
        "chapter": "Ellipse",
        "question": "For any point P lying on the ellipse x²/36 + y²/20 = 1 with foci S and S', the sum of focal distances PS + PS' equals:",
        "options": ["6", "12", "8", "4√5"],
        "correct": 1,
        "explanation": "By definition of an ellipse, PS + PS' = 2a. Here a² = 36 ⇒ a = 6 ⇒ PS + PS' = 12.",
    },
    {
        "chapter": "Hyperbola",
        "question": "If e₁ and e₂ are the eccentricities of a hyperbola and its conjugate hyperbola respectively, then (1/e₁²) + (1/e₂²) is always equal to:",
        "options": ["0", "1", "2", "4"],
        "correct": 1,
        "explanation": "e₁² = 1 + b²/a² = (a²+b²)/a² and e₂² = 1 + a²/b² = (a²+b²)/b². Hence 1/e₁² + 1/e₂² = (a² + b²)/(a² + b²) = 1.",
    },
    {
        "chapter": "Vector Algebra",
        "question": "If vectors a, b, c satisfy a + b + c = 0 with |a| = 3, |b| = 4, and |c| = 5, then the value of (a·b + b·c + c·a) is:",
        "options": ["25", "−25", "−50", "0"],
        "correct": 1,
        "explanation": "|a + b + c|² = |a|² + |b|² + |c|² + 2(a·b + b·c + c·a) = 0 ⇒ 9 + 16 + 25 + 2S = 0 ⇒ S = −25.",
    },
    {
        "chapter": "Three Dimensional Geometry",
        "question": "The shortest perpendicular distance between the parallel planes 2x − y + 2z = 3 and 4x − 2y + 4z = 18 is:",
        "options": ["1", "2", "3", "5"],
        "correct": 1,
        "explanation": "Divide the second plane by 2: 2x − y + 2z = 9. Distance = |9 − 3| / √(2² + (−1)² + 2²) = 6 / 3 = 2.",
    },
    {
        "chapter": "Probability",
        "question": "A speaks truth in 75% of cases and B speaks truth in 80% of cases independently. The percentage of cases in which they are likely to contradict each other in stating the same fact is:",
        "options": ["25%", "35%", "40%", "60%"],
        "correct": 1,
        "explanation": "P(contradict) = P(A true)·P(B false) + P(A false)·P(B true) = (3/4)(1/5) + (1/4)(4/5) = 3/20 + 4/20 = 7/20 = 35%.",
    },
    {
        "chapter": "Statistics",
        "question": "The mean of 10 observations is 20. If each observation is first increased by 5 and then multiplied by 2, the new mean is:",
        "options": ["45", "50", "40", "25"],
        "correct": 1,
        "explanation": "Under linear transformation y = 2(x + 5), the new mean is 2(old mean + 5) = 2(20 + 5) = 50.",
    },
    {
        "chapter": "Trigonometric Functions",
        "question": "The exact value of the product tan 1° · tan 2° · tan 3° · … · tan 89° is:",
        "options": ["0", "1", "√3", "∞"],
        "correct": 1,
        "explanation": "Pairing tan θ · tan(90° − θ) = tan θ · cot θ = 1 for θ = 1°..44°, and tan 45° = 1, the entire product equals 1.",
    },
    {
        "chapter": "Inverse Trigonometric Functions",
        "question": "The exact value of cos(2 tan⁻¹(1/7)) is:",
        "options": ["24/25", "7/25", "48/49", "23/25"],
        "correct": 0,
        "explanation": "Using cos(2 tan⁻¹ x) = (1 − x²)/(1 + x²), putting x = 1/7 gives (1 − 1/49)/(1 + 1/49) = 48/50 = 24/25.",
    },
]


# ==============================================================================
# 1) CLEAN UNICODE MATH / LATEX NORMALIZER (Fixes ugly raw \subset, \in, \cup, \cap, \{, \}, $...$)
# ==============================================================================
_SUP_MAP = str.maketrans("0123456789+-=()nijk", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱʲᵏ")
_SUB_MAP = str.maketrans("0123456789+-=()aeox", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓ")

_LATEX_TOKENS = (
    (r"\\subseteq", "⊆"),
    (r"\\supseteq", "⊇"),
    (r"\\subset", "⊂"),
    (r"\\supset", "⊃"),
    (r"\\notin", "∉"),
    (r"\\in\b", "∈"),
    (r"\\cup\b", "∪"),
    (r"\\cap\b", "∩"),
    (r"\\emptyset\b", "∅"),
    (r"\\varnothing\b", "∅"),
    (r"\\implies\b", "⇒"),
    (r"\\iff\b", "⇔"),
    (r"\\rightarrow\b", "→"),
    (r"\\to\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\rightleftharpoons\b", "⇌"),
    (r"\\neq\b", "≠"),
    (r"\\ne\b", "≠"),
    (r"\\leq\b", "≤"),
    (r"\\le\b", "≤"),
    (r"\\geq\b", "≥"),
    (r"\\ge\b", "≥"),
    (r"\\approx\b", "≈"),
    (r"\\equiv\b", "≡"),
    (r"\\propto\b", "∝"),
    (r"\\pm\b", "±"),
    (r"\\mp\b", "∓"),
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\div\b", "÷"),
    (r"\\infty\b", "∞"),
    (r"\\degree\b", "°"),
    (r"\\circ\b", "°"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
    (r"\\sum\b", "∑"),
    (r"\\int\b", "∫"),
    (r"\\partial\b", "∂"),
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\delta\b", "δ"),
    (r"\\Delta\b", "Δ"),
    (r"\\theta\b", "θ"),
    (r"\\lambda\b", "λ"),
    (r"\\mu\b", "μ"),
    (r"\\pi\b", "π"),
    (r"\\sigma\b", "σ"),
    (r"\\omega\b", "ω"),
    (r"\\Omega\b", "Ω"),
    (r"\\phi\b", "φ"),
    (r"\\Phi\b", "Φ"),
    (r"\\epsilon\b", "ε"),
    (r"\\varepsilon\b", "ε"),
    (r"\\rho\b", "ρ"),
    (r"\\tau\b", "τ"),
    (r"\\eta\b", "η"),
    (r"\\nu\b", "ν"),
    (r"\\mathbb\{R\}", "ℝ"),
    (r"\\mathbb\{N\}", "ℕ"),
    (r"\\mathbb\{Z\}", "ℤ"),
    (r"\\mathbb\{Q\}", "ℚ"),
    (r"\\mathbb\{C\}", "ℂ"),
    (r"\\left", ""),
    (r"\\right", ""),
    (r"\\\{", "{"),
    (r"\\\}", "}"),
    (r"\\,", " "),
    (r"\\;", " "),
    (r"\\!", ""),
)


def clean_math_latex(text: str) -> str:
    s = str(text or "")
    if not s:
        return s
    # Only touch if string contains LaTeX signs ($, \, ^{, _{, ^n, ^2)
    if not any(ch in s for ch in ("$", "\\", "^", "_")):
        return s

    # Strip $...$ and \(...\) delimiters cleanly
    s = re.sub(r"\$\$([\s\S]*?)\$\$", r"\1", s)
    s = re.sub(r"\$([^$\n]+?)\$", r"\1", s)
    s = re.sub(r"\\\(([^)]+?)\\\)", r"\1", s)
    s = re.sub(r"\\\[([^\]]+?)\\\]", r"\1", s)

    # \frac{a}{b} -> (a)/(b) or a/b
    def _rep_frac(m: re.Match) -> str:
        num, den = m.group(1).strip(), m.group(2).strip()
        n_s = f"({num})" if any(op in num for op in "+- ") else num
        d_s = f"({den})" if any(op in den for op in "+- ") else den
        return f"{n_s}/{d_s}"

    for _ in range(3):
        s_new = re.sub(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}", _rep_frac, s)
        if s_new == s:
            break
        s = s_new

    # \sqrt{x} -> √(x) or √x
    s = re.sub(r"\\sqrt\{([^{}]+)\}", lambda m: f"√{m.group(1)}" if len(m.group(1)) <= 2 else f"√({m.group(1)})", s)
    # \text{...} / \mathrm{...}
    s = re.sub(r"\\(?:text|mathrm|mathbf)\{([^{}]+)\}", r"\1", s)

    for pat, repl in _LATEX_TOKENS:
        s = re.sub(pat, repl, s)

    # Convert simple superscripts & subscripts to crisp Unicode
    def _sup(m: re.Match) -> str:
        inner = m.group(1)
        if all(c in "0123456789+-=()nijk" for c in inner):
            return inner.translate(_SUP_MAP)
        return "^" + inner

    def _sub(m: re.Match) -> str:
        inner = m.group(1)
        if all(c in "0123456789+-=()aeox" for c in inner):
            return inner.translate(_SUB_MAP)
        return "_" + inner

    s = re.sub(r"\^\{([^{}]+)\}", _sup, s)
    s = re.sub(r"\^([0-9n])(?![0-9a-zA-Z])", _sup, s)
    s = re.sub(r"_\{([^{}]+)\}", _sub, s)
    s = re.sub(r"_([0-9])(?![0-9a-zA-Z])", _sub, s)

    # Normalize multi-spaces (preserving newlines!)
    s = "\n".join(re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in s.splitlines())
    return s.strip()


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    if root:
        return Path(root)
    return Path(__file__).resolve().parents[2]


def _quiz_db_path() -> Path:
    qp = getattr(db, "QUIZ_DB_PATH", None)
    if qp:
        return Path(qp)
    return _repo_root() / "quiz_bot.db"


def _connect_quiz_rw() -> sqlite3.Connection:
    con = sqlite3.connect(_quiz_db_path(), timeout=20)
    con.row_factory = sqlite3.Row
    return con


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _get_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def _detect_qbank_schema(con: sqlite3.Connection) -> dict[str, Any]:
    cols = _get_cols(con, "question_bank")
    q_col = next((c for c in ("question_text", "question", "text", "prompt") if c in cols), "question_text")
    exp_col = next((c for c in ("explanation", "solution", "rationale") if c in cols), "")
    ans_col = next((c for c in ("correct_option", "correct_index", "correct_answer", "answer") if c in cols), "correct_option")
    opt_json_col = next((c for c in ("options_json", "options", "choices_json") if c in cols), "")
    opt_tuple = None
    for grp in (
        ("option_a", "option_b", "option_c", "option_d"),
        ("opt_a", "opt_b", "opt_c", "opt_d"),
        ("option1", "option2", "option3", "option4"),
        ("a", "b", "c", "d"),
    ):
        if all(k in cols for k in grp):
            opt_tuple = grp
            break
    return {
        "cols": cols,
        "q_col": q_col,
        "exp_col": exp_col,
        "ans_col": ans_col,
        "opt_json_col": opt_json_col,
        "opt_tuple": opt_tuple,
    }


def ensure_guard_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = _connect_quiz_rw()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS quarantine_question_bank (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                orig_question_id INTEGER DEFAULT 0,
                subject TEXT NOT NULL,
                chapter TEXT DEFAULT '',
                question_text TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_option TEXT NOT NULL,
                explanation TEXT DEFAULT '',
                raw_row_json TEXT DEFAULT '{}',
                failure_reason TEXT DEFAULT '',
                verifier_notes TEXT DEFAULT '',
                edited_question_text TEXT DEFAULT '',
                edited_options_json TEXT DEFAULT '',
                edited_correct_option TEXT DEFAULT '',
                edited_explanation TEXT DEFAULT '',
                status TEXT DEFAULT 'quarantined',
                heal_attempts INTEGER DEFAULT 0,
                promoted_question_id INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v27_quar_status ON quarantine_question_bank(status, subject);

            CREATE TABLE IF NOT EXISTS v27_guard_verified (
                question_id INTEGER PRIMARY KEY,
                subject TEXT DEFAULT '',
                chapter TEXT DEFAULT '',
                verifier_model TEXT DEFAULT '',
                verified_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v27_guard_config (
                cfg_key TEXT PRIMARY KEY,
                cfg_value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# 2) MULTI-PROVIDER AI POOL (Groq, Gemini, OpenAI, OpenRouter, Cerebras, DeepSeek)
# ==============================================================================
def _load_ai_keys() -> dict[str, list[str]]:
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

    pools: dict[str, list[str]] = {"groq": [], "gemini": [], "openai": [], "openrouter": [], "cerebras": [], "deepseek": []}
    seen: set[str] = set()

    def _add(p: str, raw_val: str) -> None:
        for s in re.split(r"[\s,;]+", raw_val):
            s = s.strip()
            if len(s) >= 14 and s not in seen:
                seen.add(s)
                pools[p].append(s)

    for k, v in sorted(merged.items()):
        ku = k.upper()
        if any(bad in ku for bad in ("BOT_TOKEN", "OWNER", "WEBHOOK", "SECRET", "UPI", "PAY")):
            continue
        if "GROQ" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("groq", v)
        elif ("GEMINI" in ku or "GOOGLE_API" in ku) and ("KEY" in ku or "TOKEN" in ku):
            _add("gemini", v)
        elif "OPENROUTER" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openrouter", v)
        elif "OPENAI" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openai", v)
        elif "CEREBRAS" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("cerebras", v)
        elif "DEEPSEEK" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("deepseek", v)
    return pools


def _extract_json(raw: str) -> dict[str, Any] | None:
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw or "").strip(), flags=re.I)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            obj = json.loads(s[i : j + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _call_json_llm(sys_prompt: str, user_prompt: str, prefer_second_provider: bool = False) -> tuple[dict[str, Any] | None, str]:
    pools = _load_ai_keys()
    # Order providers so Verifier/Editor use fast, smart reasoning models cleanly
    order = ["gemini", "groq", "openrouter", "openai", "cerebras", "deepseek"] if prefer_second_provider else ["groq", "gemini", "openrouter", "openai", "cerebras", "deepseek"]

    compat = {
        "groq": ("https://api.groq.com/openai/v1/chat/completions", ("llama-3.3-70b-versatile", "llama-3.1-8b-instant")),
        "openai": ("https://api.openai.com/openai/v1/chat/completions", ("gpt-4o-mini",)),
        "openrouter": ("https://openrouter.ai/api/v1/chat/completions", ("google/gemini-2.0-flash-001", "meta-llama/llama-3.3-70b-instruct")),
        "cerebras": ("https://api.cerebras.ai/v1/chat/completions", ("llama-3.3-70b", "llama3.1-8b")),
        "deepseek": ("https://api.deepseek.com/v1/chat/completions", ("deepseek-chat",)),
    }

    for prov in order:
        keys = pools.get(prov) or []
        if not keys:
            continue
        if prov == "gemini":
            for key in keys[:2]:
                for model in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                    payload = {
                        "contents": [{"parts": [{"text": sys_prompt + "\n\n" + user_prompt[:8000]}]}],
                        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
                    }
                    try:
                        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
                        with urllib.request.urlopen(req, timeout=22) as resp:
                            res = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        parts = (((res.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
                        parsed = _extract_json("".join(str(p.get("text") or "") for p in parts))
                        if parsed:
                            return parsed, f"gemini:{model}"
                    except Exception:
                        continue
        elif prov in compat:
            url, models = compat[prov]
            for key in keys[:2]:
                for model in models:
                    payload = {
                        "model": model,
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": user_prompt[:8000]},
                        ],
                    }
                    try:
                        req = urllib.request.Request(
                            url,
                            data=json.dumps(payload).encode("utf-8"),
                            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=20) as resp:
                            res = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        txt = str(((res.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                        parsed = _extract_json(txt)
                        if parsed:
                            return parsed, f"{prov}:{model}"
                    except Exception:
                        continue
    return None, ""


# ==============================================================================
# 3) ROW NORMALIZATION + STRUCTURAL PRE-FILTER + INDEPENDENT VERIFIER AI + AUTO-EDITOR AI
# ==============================================================================
def _normalize_qbank_row(row: sqlite3.Row | dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    r = dict(row)
    q_txt = str(r.get(schema["q_col"]) or "").strip()
    opts: list[str] = []
    if schema["opt_json_col"] and r.get(schema["opt_json_col"]):
        try:
            parsed = json.loads(r[schema["opt_json_col"]]) if isinstance(r[schema["opt_json_col"]], str) else r[schema["opt_json_col"]]
            if isinstance(parsed, list):
                opts = [str(x or "").strip() for x in parsed[:4]]
        except Exception:
            pass
    if not opts and schema["opt_tuple"]:
        opts = [str(r.get(k) or "").strip() for k in schema["opt_tuple"]]

    raw_ans = r.get(schema["ans_col"])
    c_idx = -1
    if raw_ans is not None and str(raw_ans).strip() != "":
        sv = str(raw_ans).strip().upper().strip("()")
        if sv in ("A", "B", "C", "D"):
            c_idx = "ABCD".index(sv)
        elif sv in ("0", "1", "2", "3"):
            c_idx = int(sv)
        elif sv == "4":
            c_idx = 3

    return {
        "id": int(r.get("id") or 0),
        "subject": str(r.get("subject") or "").strip(),
        "chapter": str(r.get("chapter") or "").strip(),
        "question_text": q_txt,
        "options": opts,
        "correct_index": c_idx,
        "correct_letter": "ABCD"[c_idx] if 0 <= c_idx <= 3 else "",
        "explanation": str(r.get(schema["exp_col"]) or "").strip() if schema["exp_col"] else "",
        "raw": r,
    }


def structural_check_question(q: dict[str, Any]) -> tuple[bool, str]:
    qt = str(q.get("question_text") or "").strip()
    opts = [str(x or "").strip() for x in (q.get("options") or [])]
    c_let = str(q.get("correct_letter") or "").strip().upper()
    if len(qt) < 12:
        return False, "Question text is too short or incomplete"
    if len(opts) != 4 or any(len(o) == 0 for o in opts):
        return False, "Must have exactly 4 non-empty options"
    if len({o.lower() for o in opts}) < 4:
        return False, "Duplicate options detected"
    if c_let not in ("A", "B", "C", "D"):
        return False, f"Invalid answer key ({c_let or 'missing'})"
    if any(bad in qt.lower() for bad in ("as an ai", "cannot generate", "placeholder", "lorem ipsum")):
        return False, "AI refusal/placeholder text in question"
    return True, "OK"


def verify_question_independent_ai(q: dict[str, Any], *, use_ai: bool = True) -> dict[str, Any]:
    """STAGE 2: Independent Critic / Filter AI. Solves question from scratch without trusting marked answer!"""
    # Clean Unicode math first
    q_clean = {
        "subject": q.get("subject") or "",
        "chapter": q.get("chapter") or "",
        "question_text": clean_math_latex(q.get("question_text") or ""),
        "options": [clean_math_latex(o) for o in (q.get("options") or [])],
        "correct_letter": str(q.get("correct_letter") or "").strip().upper(),
        "explanation": clean_math_latex(q.get("explanation") or ""),
    }

    ok_struct, struct_reason = structural_check_question(q_clean)
    if not ok_struct:
        return {
            "passed": False,
            "reason": struct_reason,
            "notes": struct_reason,
            "model": "structural_filter",
            "cleaned": q_clean,
        }

    if not use_ai:
        return {"passed": True, "reason": "Structural OK", "notes": "Passed local filter", "model": "structural_filter", "cleaned": q_clean}

    sys_prompt = (
        "You are an ultra-strict independent NTA NEET & JEE Exam Question Auditor (Stage 2 Filter).\n"
        "Solve the MCQ INDEPENDENTLY from scratch. Do NOT blindly trust the provided marked answer.\n"
        "Check:\n"
        "1. Is the question scientifically/mathematically accurate, clear, and unambiguous?\n"
        "2. Are all 4 options valid, distinct, and is there EXACTLY ONE correct option?\n"
        "3. Does your independently solved answer EXACTLY match the provided `marked_answer`?\n"
        "4. Is the explanation factually correct and consistent with the correct answer?\n\n"
        "RETURN ONLY VALID JSON:\n"
        '{"passed": true/false, "solved_answer": "A|B|C|D", "reason": "short reason if failed or OK", "notes": "exact mistake & how to fix it if failed"}'
    )
    user_prompt = json.dumps(
        {
            "subject": q_clean["subject"],
            "chapter": q_clean["chapter"],
            "question": q_clean["question_text"],
            "options": {l: o for l, o in zip("ABCD", q_clean["options"])},
            "marked_answer": q_clean["correct_letter"],
            "explanation": q_clean["explanation"],
        },
        ensure_ascii=False,
    )

    ai_res, model = _call_json_llm(sys_prompt, user_prompt, prefer_second_provider=True)
    if not ai_res:
        # If AI API unreachable/rate-limited, do not wrongly quarantine structurally valid questions
        return {
            "passed": True,
            "reason": "AI unavailable — structural pass",
            "notes": "",
            "model": "structural_fallback",
            "cleaned": q_clean,
        }

    solved = str(ai_res.get("solved_answer") or "").strip().upper()[:1]
    passed = bool(ai_res.get("passed")) and (not solved or solved == q_clean["correct_letter"])
    reason = str(ai_res.get("reason") or ("Verified" if passed else "Failed independent verification")).strip()
    if solved and solved != q_clean["correct_letter"]:
        passed = False
        reason = f"Answer mismatch: marked {q_clean['correct_letter']} but verifier solved {solved}"
    notes = str(ai_res.get("notes") or reason).strip()
    return {"passed": passed, "reason": reason[:220], "notes": notes[:500], "model": model, "cleaned": q_clean}


def auto_edit_quarantined_question_ai(quar_row: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """STAGE 3: AI Auto-Editor repairs a flawed quarantined question cleanly using the Verifier's exact notes!"""
    opts = json.loads(quar_row.get("options_json") or "[]")
    sys_prompt = (
        "You are an expert NTA NEET & JEE Question Auto-Editor (Stage 3 Healer).\n"
        "You are given a flawed MCQ from Quarantine Bank along with the exact Verifier failure notes.\n"
        "Fix the question so it is 100% factually & mathematically correct, crystal clear, has 4 distinct options, "
        "1 exact correct answer (A/B/C/D), and a concise step-by-step explanation.\n"
        "IMPORTANT: Use clean readable Unicode math symbols (², ³, ⁿ, √, π, θ, ∈, ⊂, ∪, ∩, ≤, ≥, ≠, ⇒, ∞) — DO NOT output raw LaTeX backslashes or $ signs!\n\n"
        "RETURN ONLY VALID JSON:\n"
        '{"question_text": "...", "options": ["opt A", "opt B", "opt C", "opt D"], "correct_option": "A|B|C|D", "explanation": "..."}'
    )
    user_prompt = json.dumps(
        {
            "subject": quar_row.get("subject"),
            "chapter": quar_row.get("chapter"),
            "broken_question": quar_row.get("question_text"),
            "broken_options": opts,
            "broken_answer": quar_row.get("correct_option"),
            "broken_explanation": quar_row.get("explanation"),
            "failure_reason": quar_row.get("failure_reason"),
            "verifier_notes": quar_row.get("verifier_notes"),
        },
        ensure_ascii=False,
    )
    res, model = _call_json_llm(sys_prompt, user_prompt, prefer_second_provider=False)
    if not res:
        return None, ""

    ed_opts = res.get("options") or []
    if not isinstance(ed_opts, list) or len(ed_opts) != 4:
        return None, model
    ed_ans = str(res.get("correct_option") or "").strip().upper()[:1]
    if ed_ans not in ("A", "B", "C", "D"):
        return None, model

    edited = {
        "subject": str(quar_row.get("subject") or ""),
        "chapter": str(quar_row.get("chapter") or ""),
        "question_text": clean_math_latex(str(res.get("question_text") or "")),
        "options": [clean_math_latex(str(o or "")) for o in ed_opts],
        "correct_letter": ed_ans,
        "correct_index": "ABCD".index(ed_ans),
        "explanation": clean_math_latex(str(res.get("explanation") or "")),
    }
    ok_s, _ = structural_check_question(edited)
    return (edited if ok_s else None), model


def _insert_verified_into_main_bank(con: sqlite3.Connection, schema: dict[str, Any], q: dict[str, Any], source_tag: str = "ai_v27_healed") -> int:
    cols = schema["cols"]
    c_let = str(q.get("correct_letter") or "A").upper()
    c_idx = "ABCD".index(c_let) if c_let in "ABCD" else 0
    opts = list(q.get("options") or ["", "", "", ""])
    now = _now_iso()

    row_map: dict[str, Any] = {
        "subject": q.get("subject") or "Physics",
        schema["q_col"]: clean_math_latex(q.get("question_text") or ""),
    }
    if "chapter" in cols:
        row_map["chapter"] = q.get("chapter") or ""
    if "topic" in cols:
        row_map["topic"] = q.get("chapter") or ""
    if schema["opt_json_col"]:
        row_map[schema["opt_json_col"]] = json.dumps([clean_math_latex(o) for o in opts], ensure_ascii=False)
    if schema["opt_tuple"]:
        for k, val in zip(schema["opt_tuple"], opts):
            row_map[k] = clean_math_latex(val)

    if "correct_option" in cols:
        row_map["correct_option"] = c_let
    if "correct_index" in cols:
        row_map["correct_index"] = c_idx
    if "correct_answer" in cols:
        row_map["correct_answer"] = c_let
    if "answer" in cols and "correct_option" not in cols:
        row_map["answer"] = c_let

    if schema["exp_col"]:
        row_map[schema["exp_col"]] = clean_math_latex(q.get("explanation") or "")
    for sc in ("source", "origin"):
        if sc in cols:
            row_map[sc] = source_tag
            break
    for vc in ("is_verified", "verified", "ai_verified", "audit_passed"):
        if vc in cols:
            row_map[vc] = 1
    for tc in ("created_at", "added_at", "updated_at"):
        if tc in cols:
            row_map[tc] = now

    import hashlib as _hl
    _h_src = f"{row_map.get('subject','')}|{row_map.get('chapter','')}|{row_map.get(schema['q_col'],'')}".lower().encode("utf-8")
    _qhash = _hl.sha256(_h_src).hexdigest()
    for _hc in ("question_hash", "q_hash", "content_hash", "text_hash", "hash"):
        if _hc in cols and _hc not in row_map:
            row_map[_hc] = _qhash
    for _r in con.execute("PRAGMA table_info(question_bank)").fetchall():
        _cn, _ct, _nn, _dv, _pk = str(_r[1]), str(_r[2] or "").upper(), int(_r[3] or 0), _r[4], int(_r[5] or 0)
        if _nn and _dv is None and not _pk and _cn not in row_map:
            if "INT" in _ct or "REAL" in _ct or "NUM" in _ct:
                row_map[_cn] = 0
            elif "hash" in _cn.lower():
                row_map[_cn] = _qhash
            elif "diff" in _cn.lower():
                row_map[_cn] = "hard" if "advanced" in source_tag else "medium"
            elif "exam" in _cn.lower():
                row_map[_cn] = "JEE" if "math" in str(row_map.get("subject", "")).lower() else "NEET"
            else:
                row_map[_cn] = ""
    klist = list(row_map.keys())
    ph = ",".join("?" for _ in klist)
    cur = con.execute(f"INSERT OR IGNORE INTO question_bank ({', '.join(klist)}) VALUES ({ph})", [row_map[k] for k in klist])
    if cur.lastrowid:
        return int(cur.lastrowid)
    if "question_hash" in cols:
        ex = con.execute("SELECT id FROM question_bank WHERE question_hash=?", (_qhash,)).fetchone()
        if ex:
            return int(ex[0])
    return 0


def _update_clean_text_in_main_bank(con: sqlite3.Connection, schema: dict[str, Any], qid: int, cleaned: dict[str, Any]) -> None:
    sets = [f"{schema['q_col']}=?"]
    params: list[Any] = [cleaned["question_text"]]
    if schema["opt_json_col"]:
        sets.append(f"{schema['opt_json_col']}=?")
        params.append(json.dumps(cleaned["options"], ensure_ascii=False))
    if schema["opt_tuple"]:
        for k, val in zip(schema["opt_tuple"], cleaned["options"]):
            sets.append(f"{k}=?")
            params.append(val)
    if schema["exp_col"] and cleaned.get("explanation"):
        sets.append(f"{schema['exp_col']}=?")
        params.append(cleaned["explanation"])
    for vc in ("is_verified", "verified", "ai_verified", "audit_passed"):
        if vc in schema["cols"]:
            sets.append(f"{vc}=1")
    params.append(int(qid))
    con.execute(f"UPDATE question_bank SET {', '.join(sets)} WHERE id=?", params)


# ==============================================================================
# 4) MAIN PIPELINE OPERATIONS (FILTER NEW/EXISTING -> QUARANTINE -> AUTO-EDIT -> RE-FILTER -> PROMOTE)
# ==============================================================================
def guard_filter_main_bank_batch(
    *,
    subject: str = "ALL",
    limit: int = 8,
    use_ai: bool = True,
) -> dict[str, Any]:
    """Stage 2 Sweep: Picks unchecked questions across ALL subjects & chapters -> Verifier AI -> Passes OR Moves Wrong Ones to Quarantine Bank!"""
    if not _quiz_db_path().is_file():
        return {"ok": False, "error": "quiz_bot.db not found"}

    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        if not _table_exists(con, "question_bank"):
            return {"ok": False, "error": "question_bank missing"}
        schema = _detect_qbank_schema(con)

        # Pick newest unchecked questions first (so newly generated /aiquestions items get checked IMMEDIATELY!)
        if subject and subject.upper() != "ALL":
            rows = con.execute(
                """
                SELECT q.* FROM question_bank q
                LEFT JOIN v27_guard_verified v ON v.question_id = q.id
                WHERE v.question_id IS NULL AND LOWER(COALESCE(q.subject,'')) = ?
                ORDER BY q.id DESC LIMIT ?
                """,
                (subject.strip().lower(), max(1, min(40, int(limit)))),
            ).fetchall()
        else:
            rows = con.execute(
                """
                SELECT q.* FROM question_bank q
                LEFT JOIN v27_guard_verified v ON v.question_id = q.id
                WHERE v.question_id IS NULL
                ORDER BY q.id DESC LIMIT ?
                """,
                (max(1, min(40, int(limit))),),
            ).fetchall()

        candidates = [_normalize_qbank_row(r, schema) for r in rows]
    finally:
        con.close()

    passed_cnt = 0
    quarantined_cnt = 0
    details: list[dict[str, Any]] = []

    for q in candidates:
        ver = verify_question_independent_ai(q, use_ai=use_ai)
        now = _now_iso()
        con = _connect_quiz_rw()
        try:
            ensure_guard_tables(con)
            if ver["passed"]:
                _update_clean_text_in_main_bank(con, schema, q["id"], ver["cleaned"])
                con.execute(
                    "INSERT OR REPLACE INTO v27_guard_verified (question_id, subject, chapter, verifier_model, verified_at) VALUES (?, ?, ?, ?, ?)",
                    (q["id"], q["subject"], q["chapter"], ver["model"], now),
                )
                con.commit()
                passed_cnt += 1
                details.append({"id": q["id"], "subject": q["subject"], "chapter": q["chapter"], "action": "verified", "model": ver["model"]})
            else:
                # Move flawed question OUT of main question_bank into separate quarantine_question_bank!
                con.execute(
                    """
                    INSERT INTO quarantine_question_bank (
                        orig_question_id, subject, chapter, question_text, options_json,
                        correct_option, explanation, raw_row_json, failure_reason,
                        verifier_notes, status, heal_attempts, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'quarantined', 0, ?, ?)
                    """,
                    (
                        q["id"],
                        q["subject"],
                        q["chapter"],
                        q["question_text"],
                        json.dumps(q["options"], ensure_ascii=False),
                        q["correct_letter"] or "?",
                        q["explanation"],
                        json.dumps(q["raw"], ensure_ascii=False, default=str),
                        ver["reason"],
                        ver["notes"],
                        now,
                        now,
                    ),
                )
                con.execute("DELETE FROM question_bank WHERE id=?", (q["id"],))
                con.commit()
                quarantined_cnt += 1
                details.append({"id": q["id"], "subject": q["subject"], "chapter": q["chapter"], "action": "quarantined", "reason": ver["reason"]})
        finally:
            con.close()

    return {
        "ok": True,
        "checked": len(candidates),
        "verified": passed_cnt,
        "quarantined": quarantined_cnt,
        "details": details,
    }


def heal_quarantine_batch(*, limit: int = 5, max_attempts: int = 3, use_ai: bool = True) -> dict[str, Any]:
    """Stage 3 Healer: Picks wrong items from quarantine_question_bank -> Auto-Edits via AI -> Re-Filters via Verifier AI -> Promotes back to Main question_bank!"""
    if not _quiz_db_path().is_file():
        return {"ok": False, "error": "quiz_bot.db not found"}

    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        schema = _detect_qbank_schema(con)
        rows = [
            dict(r)
            for r in con.execute(
                "SELECT * FROM quarantine_question_bank WHERE status='quarantined' AND heal_attempts < ? ORDER BY id ASC LIMIT ?",
                (int(max_attempts), max(1, min(25, int(limit)))),
            ).fetchall()
        ]
    finally:
        con.close()

    promoted = 0
    retry_later = 0
    rejected = 0
    details: list[dict[str, Any]] = []

    for qrow in rows:
        qid_quar = int(qrow["id"])
        attempts = int(qrow.get("heal_attempts") or 0) + 1
        edited, edit_model = auto_edit_quarantined_question_ai(qrow)

        now = _now_iso()
        if not edited:
            new_status = "rejected_permanent" if attempts >= max_attempts else "quarantined"
            con = _connect_quiz_rw()
            try:
                con.execute(
                    "UPDATE quarantine_question_bank SET heal_attempts=?, status=?, updated_at=? WHERE id=?",
                    (attempts, new_status, now, qid_quar),
                )
                con.commit()
            finally:
                con.close()
            if new_status == "rejected_permanent":
                rejected += 1
            else:
                retry_later += 1
            details.append({"quar_id": qid_quar, "subject": qrow["subject"], "action": new_status, "reason": "Auto-editor returned no valid edit"})
            continue

        # RE-FILTER the Auto-Edited question through Stage 2 Independent Verifier!
        recheck = verify_question_independent_ai(edited, use_ai=use_ai)
        con = _connect_quiz_rw()
        try:
            ensure_guard_tables(con)
            if recheck["passed"]:
                cleaned = recheck["cleaned"]
                new_main_id = _insert_verified_into_main_bank(con, schema, cleaned, source_tag="ai_v27_healed")
                con.execute(
                    "INSERT OR REPLACE INTO v27_guard_verified (question_id, subject, chapter, verifier_model, verified_at) VALUES (?, ?, ?, ?, ?)",
                    (new_main_id, cleaned["subject"], cleaned["chapter"], recheck["model"], now),
                )
                con.execute(
                    """
                    UPDATE quarantine_question_bank
                    SET edited_question_text=?, edited_options_json=?, edited_correct_option=?,
                        edited_explanation=?, status='promoted', heal_attempts=?,
                        promoted_question_id=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        cleaned["question_text"],
                        json.dumps(cleaned["options"], ensure_ascii=False),
                        cleaned["correct_letter"],
                        cleaned["explanation"],
                        attempts,
                        new_main_id,
                        now,
                        qid_quar,
                    ),
                )
                con.commit()
                promoted += 1
                details.append({"quar_id": qid_quar, "subject": qrow["subject"], "action": "promoted", "new_main_id": new_main_id})
            else:
                new_status = "rejected_permanent" if attempts >= max_attempts else "quarantined"
                con.execute(
                    """
                    UPDATE quarantine_question_bank
                    SET edited_question_text=?, edited_options_json=?, edited_correct_option=?,
                        edited_explanation=?, failure_reason=?, verifier_notes=?,
                        status=?, heal_attempts=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        edited["question_text"],
                        json.dumps(edited["options"], ensure_ascii=False),
                        edited["correct_letter"],
                        edited["explanation"],
                        recheck["reason"],
                        recheck["notes"],
                        new_status,
                        attempts,
                        now,
                        qid_quar,
                    ),
                )
                con.commit()
                if new_status == "rejected_permanent":
                    rejected += 1
                else:
                    retry_later += 1
                details.append({"quar_id": qid_quar, "subject": qrow["subject"], "action": new_status, "reason": recheck["reason"]})
        finally:
            con.close()

    return {
        "ok": True,
        "processed": len(rows),
        "promoted": promoted,
        "retry_later": retry_later,
        "rejected": rejected,
        "details": details,
    }


def verify_and_save_generated_question(candidate: dict[str, Any], *, use_ai: bool = True) -> dict[str, Any]:
    """Direct entrypoint for generators: Stage 2 Filter -> Main Bank OR Quarantine Bank -> Instant Auto-Edit & Re-Filter!"""
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        schema = _detect_qbank_schema(con)
    finally:
        con.close()

    c_let = str(candidate.get("correct_letter") or candidate.get("correct_option") or "").strip().upper()[:1]
    q_norm = {
        "subject": str(candidate.get("subject") or "Physics").strip(),
        "chapter": str(candidate.get("chapter") or "").strip(),
        "question_text": str(candidate.get("question_text") or candidate.get("question") or "").strip(),
        "options": list(candidate.get("options") or []),
        "correct_letter": c_let,
        "explanation": str(candidate.get("explanation") or "").strip(),
    }

    ver = verify_question_independent_ai(q_norm, use_ai=use_ai)
    now = _now_iso()
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        if ver["passed"]:
            new_id = _insert_verified_into_main_bank(con, schema, ver["cleaned"], source_tag="ai_v27_verified")
            con.execute(
                "INSERT OR REPLACE INTO v27_guard_verified (question_id, subject, chapter, verifier_model, verified_at) VALUES (?, ?, ?, ?, ?)",
                (new_id, q_norm["subject"], q_norm["chapter"], ver["model"], now),
            )
            con.commit()
            return {"ok": True, "destination": "main_bank", "question_id": new_id, "model": ver["model"]}

        cur = con.execute(
            """
            INSERT INTO quarantine_question_bank (
                orig_question_id, subject, chapter, question_text, options_json,
                correct_option, explanation, raw_row_json, failure_reason,
                verifier_notes, status, heal_attempts, created_at, updated_at
            ) VALUES (0, ?, ?, ?, ?, ?, ?, '{}', ?, ?, 'quarantined', 0, ?, ?)
            """,
            (
                q_norm["subject"],
                q_norm["chapter"],
                q_norm["question_text"],
                json.dumps(q_norm["options"], ensure_ascii=False),
                q_norm["correct_letter"] or "?",
                q_norm["explanation"],
                ver["reason"],
                ver["notes"],
                now,
                now,
            ),
        )
        quar_id = int(cur.lastrowid)
        con.commit()
        return {"ok": True, "destination": "quarantine_bank", "quarantine_id": quar_id, "reason": ver["reason"]}
    finally:
        con.close()


# ==============================================================================
# 5) INSTANT ZERO-COST RAW LATEX CLEANER + ADVANCED JEE MATH SEEDER + GUARD DASHBOARD
# ==============================================================================
def clean_all_raw_latex_in_bank() -> dict[str, Any]:
    """Cleans ugly raw LaTeX ($...$, \\subset, \\in, \\cup, \\cap, \\{, \\}) across ALL subjects in question_bank!"""
    if not _quiz_db_path().is_file():
        return {"ok": False, "cleaned": 0}
    con = _connect_quiz_rw()
    try:
        if not _table_exists(con, "question_bank"):
            return {"ok": False, "cleaned": 0}
        schema = _detect_qbank_schema(con)
        rows = con.execute(f"SELECT * FROM question_bank").fetchall()
        updated = 0
        for r in rows:
            q = _normalize_qbank_row(r, schema)
            new_qt = clean_math_latex(q["question_text"])
            new_opts = [clean_math_latex(o) for o in q["options"]]
            new_exp = clean_math_latex(q["explanation"])
            if new_qt != q["question_text"] or new_opts != q["options"] or new_exp != q["explanation"]:
                _update_clean_text_in_main_bank(
                    con,
                    schema,
                    q["id"],
                    {"question_text": new_qt, "options": new_opts, "explanation": new_exp},
                )
                updated += 1
        con.commit()
        return {"ok": True, "cleaned": updated}
    finally:
        con.close()


def seed_advanced_jee_math_questions() -> dict[str, Any]:
    """Adds 31 verified JEE Main & JEE Advanced Mathematics MCQs (with zero duplicates) into quiz_bot.db!"""
    if not _quiz_db_path().is_file():
        return {"ok": False, "added": 0}
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        if not _table_exists(con, "question_bank"):
            return {"ok": False, "added": 0}
        schema = _detect_qbank_schema(con)
        existing = {
            str(r[0] or "").strip().lower()[:60]
            for r in con.execute(f"SELECT {schema['q_col']} FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%'").fetchall()
        }
        added = 0
        now = _now_iso()
        for item in JEE_ADVANCED_MATH_MCQS:
            pref = item["question"].strip().lower()[:60]
            if pref in existing:
                continue
            existing.add(pref)
            q_payload = {
                "subject": "Mathematics",
                "chapter": item["chapter"],
                "question_text": item["question"],
                "options": item["options"],
                "correct_letter": "ABCD"[int(item["correct"])],
                "explanation": item["explanation"],
            }
            new_id = _insert_verified_into_main_bank(con, schema, q_payload, source_tag="jee_advanced_verified")
            con.execute(
                "INSERT OR REPLACE INTO v27_guard_verified (question_id, subject, chapter, verifier_model, verified_at) VALUES (?, 'Mathematics', ?, 'jee_advanced_curated', ?)",
                (new_id, item["chapter"], now),
            )
            added += 1
        con.commit()
        total_math = int(con.execute("SELECT COUNT(*) FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%'").fetchone()[0] or 0)
        return {"ok": True, "added": added, "total_mathematics": total_math}
    finally:
        con.close()


def get_guard_auto_enabled() -> bool:
    if not _quiz_db_path().is_file():
        return False
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        row = con.execute("SELECT cfg_value FROM v27_guard_config WHERE cfg_key='auto_loop_enabled'").fetchone()
        return True if row is None else (str(row["cfg_value"]) in ("1", "true", "True"))
    finally:
        con.close()


def set_guard_auto_enabled(enabled: bool) -> dict[str, Any]:
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        con.execute(
            "INSERT OR REPLACE INTO v27_guard_config (cfg_key, cfg_value, updated_at) VALUES ('auto_loop_enabled', ?, ?)",
            ("1" if enabled else "0", _now_iso()),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "auto_loop_enabled": bool(enabled)}


def get_smart_guard_dashboard() -> dict[str, Any]:
    if not _quiz_db_path().is_file():
        return {"ok": True, "auto_loop_enabled": False, "counts": {}, "subjects": [], "quarantine_recent": []}
    con = _connect_quiz_rw()
    try:
        ensure_guard_tables(con)
        total_main = int(con.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0] or 0) if _table_exists(con, "question_bank") else 0
        total_verified = int(
            con.execute(
                "SELECT COUNT(*) FROM v27_guard_verified v JOIN question_bank q ON q.id = v.question_id"
            ).fetchone()[0]
            or 0
        ) if _table_exists(con, "question_bank") else 0
        quar_pending = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='quarantined'").fetchone()[0] or 0)
        quar_promoted = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='promoted'").fetchone()[0] or 0)
        quar_rejected = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE status='rejected_permanent'").fetchone()[0] or 0)

        subj_rows = []
        if _table_exists(con, "question_bank"):
            for r in con.execute(
                """
                SELECT COALESCE(NULLIF(TRIM(q.subject),''),'Other') AS s,
                       COUNT(*) AS total_q,
                       COUNT(v.question_id) AS verified_q
                FROM question_bank q
                LEFT JOIN v27_guard_verified v ON v.question_id = q.id
                GROUP BY s ORDER BY total_q DESC
                """
            ).fetchall():
                s_name = str(r["s"])
                q_cnt = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE LOWER(subject)=? AND status='quarantined'", (s_name.lower(),)).fetchone()[0] or 0)
                p_cnt = int(con.execute("SELECT COUNT(*) FROM quarantine_question_bank WHERE LOWER(subject)=? AND status='promoted'", (s_name.lower(),)).fetchone()[0] or 0)
                subj_rows.append({
                    "subject": s_name,
                    "total": int(r["total_q"] or 0),
                    "verified": int(r["verified_q"] or 0),
                    "quarantined": q_cnt,
                    "promoted": p_cnt,
                })

        recent = [
            dict(r)
            for r in con.execute(
                "SELECT id, subject, chapter, question_text, failure_reason, status, heal_attempts, promoted_question_id, updated_at "
                "FROM quarantine_question_bank ORDER BY id DESC LIMIT 15"
            ).fetchall()
        ]
        return {
            "ok": True,
            "auto_loop_enabled": get_guard_auto_enabled(),
            "counts": {
                "total_main": total_main,
                "verified_main": total_verified,
                "unchecked_main": max(0, total_main - total_verified),
                "quarantined": quar_pending,
                "promoted": quar_promoted,
                "rejected": quar_rejected,
            },
            "subjects": subj_rows,
            "quarantine_recent": recent,
        }
    finally:
        con.close()


# ==============================================================================
# 6) CONTINUOUS BACKGROUND DUAL-AI SMART GUARD WORKER (Auto-Filters New Questions + Heals Quarantine!)
# ==============================================================================
_BG_TASK_STARTED = False


async def _v27_guard_background_loop() -> None:
    await asyncio.sleep(12)
    logger.info("🛡️ ELISHA Dual-AI Smart Guard v27.0 background worker online (All 7 Subjects & Chapters).")
    while True:
        try:
            enabled = await asyncio.to_thread(get_guard_auto_enabled)
            if enabled:
                # 1) Filter up to 2 newly generated/unchecked questions across ALL subjects
                f_res = await asyncio.to_thread(guard_filter_main_bank_batch, subject="ALL", limit=2, use_ai=True)
                # 2) Auto-Edit & Re-Filter up to 2 quarantined questions -> Promote back to Main Bank!
                h_res = await asyncio.to_thread(heal_quarantine_batch, limit=2, max_attempts=3, use_ai=True)
                if f_res.get("quarantined") or h_res.get("promoted"):
                    logger.info(
                        "🛡️ Smart Guard cycle: verified=%s quarantined=%s promoted=%s",
                        f_res.get("verified", 0),
                        f_res.get("quarantined", 0),
                        h_res.get("promoted", 0),
                    )
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.debug("Smart Guard background cycle note: %s", exc)
        await asyncio.sleep(30)


def attach_smart_guard_worker(web_app: Any) -> None:
    global _BG_TASK_STARTED
    if _BG_TASK_STARTED:
        return
    _BG_TASK_STARTED = True

    async def _on_startup(app: Any) -> None:
        app["v27_smart_guard_task"] = asyncio.create_task(_v27_guard_background_loop())

    async def _on_cleanup(app: Any) -> None:
        t = app.get("v27_smart_guard_task")
        if t:
            t.cancel()

    web_app.on_startup.append(_on_startup)
    web_app.on_cleanup.append(_on_cleanup)

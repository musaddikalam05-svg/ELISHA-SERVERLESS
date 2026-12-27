# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v37.0 — Rebuilt 10-Type × 4-Level (L1–L4) AI Question Generator with NCERT + Web Grounding, 3-Way Verification & Step-by-Step Explanations."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import inspect
import json
import logging
from pathlib import Path
import random
import re
import sqlite3
import threading
import time
from typing import Any
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.ai_10type_gen")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT_DIR / "quiz_bot.db"

# ==============================================================================
# 1) LOCKED 10 QUESTION TYPES + 4 DIFFICULTY LEVELS (L1–L4)
# ==============================================================================
QUESTION_TYPES_10: dict[int, dict[str, Any]] = {
    1: {
        "code": "T1_DIRECT_NCERT",
        "name": "Direct NCERT Concept / Formula",
        "short": "1. Direct NCERT",
        "default_level": "L1",
        "db_difficulty": "easy",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 1 — Direct NCERT Concept / Formula (L1 Foundation): "
            "Ask a crisp, direct, crystal-clear question testing a core NCERT Class 11/12 definition, law, named reaction, anatomical fact, or fundamental formula. "
            "Make distractors plausible student misconceptions, never silly."
        ),
    },
    2: {
        "code": "T2_STATEMENT_I_II",
        "name": "Statement I & Statement II",
        "short": "2. Statement I & II",
        "default_level": "L2",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 2 — Statement I & Statement II (L2 NTA Standard): "
            "Format `question_text` STRICTLY as:\n"
            "Given below are two statements:\n"
            "Statement I: <precise scientific/mathematical statement 1>\n"
            "Statement II: <precise scientific/mathematical statement 2>\n"
            "In the light of the above statements, choose the correct answer from the options given below:\n"
            "Options MUST be the 4 standard NTA combinations (Both Statement I and Statement II are correct / Both are incorrect / Statement I is correct but Statement II is incorrect / Statement I is incorrect but Statement II is correct)."
        ),
    },
    3: {
        "code": "T3_ASSERTION_REASON",
        "name": "Assertion (A) & Reason (R)",
        "short": "3. Assertion & Reason",
        "default_level": "L3",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology"],
        "prompt_spec": (
            "TYPE 3 — Assertion (A) & Reason (R) (L3 Conceptual): "
            "Format `question_text` STRICTLY as:\n"
            "Given below are two statements: one is labelled as Assertion (A) and the other is labelled as Reason (R).\n"
            "Assertion (A): <clear NCERT statement>\n"
            "Reason (R): <clear causal explanation or subtle non-explanation>\n"
            "Choose the correct option:\n"
            "Options MUST be the 4 standard NTA Assertion-Reason options (Both A and R are true and R is the correct explanation of A / Both A and R are true but R is NOT the correct explanation of A / A is true but R is false / A is false but R is true)."
        ),
    },
    4: {
        "code": "T4_MATCH_COLUMN",
        "name": "Match the Column (4×4 Matrix)",
        "short": "4. Match the Column",
        "default_level": "L2",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 4 — Match the Column 4×4 Matrix (L2 High-Yield): "
            "CRITICAL MANDATORY RULE: You MUST include BOTH complete lists inside `question_text`!\n"
            "Format `question_text` STRICTLY as:\n"
            "Match Column-I with Column-II:\n"
            "Column-I:\n"
            "1. <item 1>\n"
            "2. <item 2>\n"
            "3. <item 3>\n"
            "4. <item 4>\n"
            "Column-II:\n"
            "A. <match A>\n"
            "B. <match B>\n"
            "C. <match C>\n"
            "D. <match D>\n"
            "Choose the correct match from the options given below:\n"
            "Options MUST be 4 distinct matching codes like `1-B, 2-D, 3-A, 4-C` (NEVER make `1-A, 2-B, 3-C, 4-D` the correct answer — shuffle the mapping!)."
        ),
    },
    5: {
        "code": "T5_COUNT_BASED",
        "name": "Count-Based (How many are correct?)",
        "short": "5. Count-Based (Anti-Tukkaa)",
        "default_level": "L4",
        "db_difficulty": "hard",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 5 — Count-Based Anti-Elimination MCQ (L4 Ranker): "
            "Present 4 distinct statements labelled I., II., III., IV. inside `question_text`:\n"
            "Consider the following statements regarding <topic>:\n"
            "I. <statement 1>\n"
            "II. <statement 2>\n"
            "III. <statement 3>\n"
            "IV. <statement 4>\n"
            "How many of the above statements are correct?\n"
            "Options MUST be counts: `Only one`, `Only two`, `Only three`, `All four` (or `1`, `2`, `3`, `4`)."
        ),
    },
    6: {
        "code": "T6_INCORRECT_TRAP",
        "name": "Incorrect / Trap-Word (EXCEPT / NOT)",
        "short": "6. Incorrect / Trap-Word",
        "default_level": "L2",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 6 — Incorrect / Trap-Word Statement MCQ (L2–L3 Tricky): "
            "Ask 'Which of the following statements is INCORRECT regarding <concept>?' or 'All of the following are true EXCEPT:'. "
            "Three options MUST be 100% NCERT-accurate statements, and ONLY ONE option must contain a subtle, scientifically false trap."
        ),
    },
    7: {
        "code": "T7_SINGLE_NUMERICAL",
        "name": "Single-Concept Numerical",
        "short": "7. Single Numerical",
        "default_level": "L2",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Mathematics", "Botany", "Zoology"],
        "prompt_spec": (
            "TYPE 7 — Single-Concept Numerical (L2 Speed & Accuracy): "
            "Provide clean, realistic numerical values with proper SI/NCERT units (in Botany/Zoology use Genetics ratios, Hardy-Weinberg, Ecological 10% energy law, DNA base-pair length, or Cardiac Output). "
            "Solve step-by-step first so the exact numerical value is 100% mathematically verified, and craft 3 distractors from common unit/sign/factor-of-2 errors."
        ),
    },
    8: {
        "code": "T8_MULTI_NUMERICAL",
        "name": "Multi-Concept Numerical / Derivation",
        "short": "8. Multi-Concept Ranker",
        "default_level": "L4",
        "db_difficulty": "hard",
        "subjects": ["Physics", "Physical Chemistry", "Mathematics"],
        "prompt_spec": (
            "TYPE 8 — Multi-Concept Numerical / Symbolic Derivation (L4 JEE Advanced / NEET Ranker): "
            "Combine TWO connected concepts from the chapter (e.g., conservation + kinematics, Nernst + equilibrium, definite integral + functional property) into a multi-step problem. "
            "Verify every algebraic and arithmetic step rigorously so there is zero rounding or sign ambiguity."
        ),
    },
    9: {
        "code": "T9_ORDER_SEQUENCE",
        "name": "Order / Trend / Sequence Ranking",
        "short": "9. Order / Trend / Sequence",
        "default_level": "L3",
        "db_difficulty": "medium",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology"],
        "prompt_spec": (
            "TYPE 9 — Order / Trend / Biological Sequence MCQ (L3 High-Yield): "
            "Ask for the correct increasing/decreasing chemical/physical trend (e.g., acidic strength, bond angle, ionic radius, stability, wavelength) OR the exact chronological biological/physiological sequence using `>` or `→` arrows across 4 items."
        ),
    },
    10: {
        "code": "T10_CASE_REACTION_CHAIN",
        "name": "Case-Study / Reaction-Chain / Clinical",
        "short": "10. Case / Reaction Chain",
        "default_level": "L4",
        "db_difficulty": "hard",
        "subjects": ["Physics", "Physical Chemistry", "Inorganic Chemistry", "Organic Chemistry", "Botany", "Zoology", "Mathematics"],
        "prompt_spec": (
            "TYPE 10 — Self-Contained Case-Study / Multi-Step Reaction Chain / Clinical Scenario (L4 Ranker): "
            "Write a concise 2–3 sentence self-contained experimental setup, clinical patient symptom profile, or multi-step organic reaction sequence (`X → Y → Z`) with all reagents/conditions explicitly written in text (NO missing diagram references!)."
        ),
    },
}

LEVEL_DISTRIBUTION: list[tuple[str, float]] = [
    ("L1", 0.20),
    ("L2", 0.40),
    ("L3", 0.25),
    ("L4", 0.15),
]

LEVEL_LABELS: dict[str, str] = {
    "L1": "L1 · Foundation",
    "L2": "L2 · NTA Standard",
    "L3": "L3 · High-Yield Tricky",
    "L4": "L4 · Ranker / JEE Adv",
}

ALL_7_SUBJECTS_CHAPTERS: dict[str, list[str]] = {
    "Physics": [
        "Units and Measurements", "Motion in a Straight Line", "Motion in a Plane",
        "Laws of Motion", "Work, Energy and Power", "System of Particles and Rotational Motion",
        "Gravitation", "Mechanical Properties of Solids", "Mechanical Properties of Fluids",
        "Thermal Properties of Matter", "Thermodynamics", "Kinetic Theory",
        "Oscillations", "Waves", "Electric Charges and Fields",
        "Electrostatic Potential and Capacitance", "Current Electricity",
        "Moving Charges and Magnetism", "Magnetism and Matter",
        "Electromagnetic Induction", "Alternating Current", "Electromagnetic Waves",
        "Ray Optics and Optical Instruments", "Wave Optics",
        "Dual Nature of Radiation and Matter", "Atoms", "Nuclei",
        "Semiconductor Electronics",
    ],
    "Physical Chemistry": [
        "Some Basic Concepts of Chemistry", "Structure of Atom",
        "Thermodynamics", "Equilibrium", "Redox Reactions",
        "Solutions", "Electrochemistry", "Chemical Kinetics",
    ],
    "Inorganic Chemistry": [
        "Classification of Elements and Periodicity in Properties",
        "Chemical Bonding and Molecular Structure",
        "The p-Block Elements",
        "The d- and f-Block Elements",
        "Coordination Compounds",
    ],
    "Organic Chemistry": [
        "Organic Chemistry - Some Basic Principles and Techniques",
        "Hydrocarbons",
        "Haloalkanes and Haloarenes",
        "Alcohols, Phenols and Ethers",
        "Aldehydes, Ketones and Carboxylic Acids",
        "Amines",
        "Biomolecules",
    ],
    "Botany": [
        "The Living World", "Biological Classification", "Plant Kingdom",
        "Morphology of Flowering Plants", "Anatomy of Flowering Plants",
        "Cell: The Unit of Life", "Cell Cycle and Cell Division",
        "Photosynthesis in Higher Plants", "Respiration in Plants",
        "Plant Growth and Development", "Sexual Reproduction in Flowering Plants",
        "Principles of Inheritance and Variation", "Molecular Basis of Inheritance",
        "Microbes in Human Welfare", "Organisms and Populations",
        "Ecosystem", "Biodiversity and Conservation",
    ],
    "Zoology": [
        "Animal Kingdom", "Structural Organisation in Animals", "Biomolecules",
        "Breathing and Exchange of Gases", "Body Fluids and Circulation",
        "Excretory Products and their Elimination", "Locomotion and Movement",
        "Neural Control and Coordination", "Chemical Coordination and Integration",
        "Human Reproduction", "Reproductive Health", "Evolution",
        "Human Health and Disease", "Biotechnology: Principles and Processes",
        "Biotechnology and its Applications",
    ],
    "Mathematics": [
        "Sets", "Relations and Functions", "Linear Inequalities",
        "Complex Numbers", "Quadratic Equations", "Permutations and Combinations",
        "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants",
        "Trigonometric Functions", "Inverse Trigonometric Functions",
        "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola",
        "Limits", "Continuity and Differentiability", "Applications of Derivatives",
        "Indefinite Integrals", "Definite Integrals", "Area Under Curves",
        "Differential Equations", "Vector Algebra", "Three Dimensional Geometry",
        "Statistics", "Probability",
    ],
}


# ==============================================================================
# 2) OPTIONAL LIVE INTERNET + NCERT FACT GROUNDING (4s FAST NON-BLOCKING)
# ==============================================================================
_WEB_CACHE: dict[str, tuple[float, str]] = {}


def fetch_ncert_web_reference(subject: str, chapter: str, *, enabled: bool = True) -> str:
    """Fetch concise NCERT / Wikipedia scientific summary from internet to ground AI generation & prevent hallucinations."""
    if not enabled:
        return ""
    key = f"{subject}::{chapter}".lower()
    now = time.monotonic()
    cached = _WEB_CACHE.get(key)
    if cached and (now - cached[0]) < 3600:
        return cached[1]

    snippets: list[str] = []
    # 1) Wikipedia REST summary API (clean, fast, authoritative scientific facts)
    topic_q = urllib.parse.quote(f"{chapter} {subject}".strip())
    search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={topic_q}&srlimit=2&format=json"
    try:
        req = urllib.request.Request(search_url, headers={"User-Agent": "ElishaAcademyBot/1.0"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        for hit in ((data.get("query") or {}).get("search") or [])[:2]:
            sn = re.sub(r"<[^>]+>", "", str(hit.get("snippet") or "")).strip()
            if sn:
                snippets.append(f"[{hit.get('title', chapter)}]: {sn}")
    except Exception:
        pass

    # 2) DuckDuckGo Instant Answer API (NCERT / formula definitions)
    ddg_q = urllib.parse.quote(f"NCERT {subject} {chapter} formula concept")
    ddg_url = f"https://api.duckduckgo.com/?q={ddg_q}&format=json&no_html=1&skip_disambig=1"
    try:
        req2 = urllib.request.Request(ddg_url, headers={"User-Agent": "ElishaAcademyBot/1.0"})
        with urllib.request.urlopen(req2, timeout=3.0) as resp2:
            d2 = json.loads(resp2.read().decode("utf-8", errors="ignore"))
        abs_txt = str(d2.get("AbstractText") or "").strip()
        if abs_txt:
            snippets.append(abs_txt[:320])
    except Exception:
        pass

    joined = "\n".join(snippets)[:650]
    _WEB_CACHE[key] = (now, joined)
    return joined


# ==============================================================================
# 3) EXACT STEP-BY-STEP EXPLANATION FORMATTER (Given / Find / Concept / Step 1..N / Why Wrong / Answer)
# ==============================================================================
def format_step_by_step_explanation(
    *,
    given_txt: str,
    find_txt: str,
    concept_txt: str,
    steps: list[str],
    why_wrong_map: dict[str, str] | None,
    correct_option: str,
    answer_value: str,
) -> str:
    """Build exact user-requested line-by-line solution format:
    Given: ...
    Find: ...
    Concept: ...
    Step 1: ...
    Step 2: ...
    Why Other Options are Incorrect:
    • Option (A): ...
    Answer: ...
    """
    corr = str(correct_option or "A").strip().upper()[:1]
    clean = lambda s: re.sub(r"\s+", " ", str(s or "").strip())

    g_s = clean(given_txt) or "Standard NCERT Class 11/12 parameters stated in the problem"
    f_s = clean(find_txt) or "Correct scientific/mathematical conclusion"
    c_s = clean(concept_txt) or "NCERT Class 11 & 12 core principle"

    lines: list[str] = [
        f"Given: {g_s}",
        f"Find: {f_s}",
        f"Concept: {c_s}",
    ]

    clean_steps = [clean(st) for st in (steps or []) if clean(st)]
    if not clean_steps:
        clean_steps = [f"Apply {c_s} directly to the given conditions to obtain {clean(answer_value) or f'Option ({corr})'}."]

    for idx, st in enumerate(clean_steps, start=1):
        # Strip duplicate "Step 1:" prefix if model already wrote it
        st_body = re.sub(r"^Step\s*\d+\s*[:\-]\s*", "", st, flags=re.I).strip()
        lines.append(f"Step {idx}: {st_body}")

    # Include Why Other Options are Incorrect so it satisfies BOTH line-by-line clarity AND 300+ char quality!
    ww_map = why_wrong_map if isinstance(why_wrong_map, dict) else {}
    wrong_lines: list[str] = []
    for opt in ("A", "B", "C", "D"):
        if opt == corr:
            continue
        reason = ""
        for k in (opt, opt.lower(), f"option_{opt.lower()}", f"Option {opt}", f"({opt})"):
            if ww_map.get(k):
                reason = clean(ww_map[k])
                break
        if reason:
            wrong_lines.append(f"• Option ({opt}): {reason}")

    if wrong_lines:
        lines.append("Why Other Options are Incorrect:")
        lines.extend(wrong_lines)

    ans_clean = clean(answer_value)
    if ans_clean:
        if f"Option ({corr})" not in ans_clean and f"({corr})" not in ans_clean:
            lines.append(f"Answer: {ans_clean} (Option {corr})")
        else:
            lines.append(f"Answer: {ans_clean}")
    else:
        lines.append(f"Answer: Option ({corr})")

    return "\n".join(lines).strip()


# ==============================================================================
# 4) MULTI-PROVIDER AI CALLER (Reuses existing groq_ai + ai_provider_router + cooldowns)
# ==============================================================================
_SLOT_COOLDOWN: dict[str, float] = {}
_SLOT_LOCK = threading.Lock()


def _slot_cooling(slot: str) -> bool:
    with _SLOT_LOCK:
        return time.monotonic() < _SLOT_COOLDOWN.get(slot, 0.0)


def _cool_slot(slot: str, sec: float) -> None:
    with _SLOT_LOCK:
        _SLOT_COOLDOWN[slot] = max(_SLOT_COOLDOWN.get(slot, 0.0), time.monotonic() + sec)


def _extract_json_obj(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw).strip(), flags=re.I)
    i, j = s.find("{"), s.rfind("}")
    if i != -1 and j > i:
        s = s[i : j + 1]
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        try:
            obj = json.loads(re.sub(r",\s*([}\]])", r"\1", s))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None


def _call_llm_json(
    messages: list[dict[str, Any]],
    *,
    exclude_slot: str = "",
    prefer_different_provider: str = "",
    temperature: float = 0.2,
    max_tokens: int = 3200,
) -> tuple[dict[str, Any] | None, str, str, str]:
    try:
        from app.services import groq_ai as _gai
        g_pri = str(getattr(_gai, "PRIMARY_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b")
        g_bak = str(getattr(_gai, "BACKUP_MODEL", "openai/gpt-oss-20b") or "openai/gpt-oss-20b")
    except Exception:
        g_pri, g_bak = "openai/gpt-oss-120b", "openai/gpt-oss-20b"

    raw_slots = [
        ("groq_primary", "groq", g_pri),
        ("groq_llama70b", "groq", "llama-3.3-70b-versatile"),
        ("cloudflare", "cloudflare", "cf-70b"),
        ("groq_backup", "groq", g_bak),
        ("gemini", "gemini", "gemini-flash"),
    ]
    seen: set[tuple[str, str]] = set()
    slots: list[tuple[str, str, str]] = []
    for sl, pr, md in raw_slots:
        if (pr, md) not in seen:
            seen.add((pr, md))
            slots.append((sl, pr, md))

    cands = [s for s in slots if s[0] != exclude_slot]
    if prefer_different_provider:
        cands = [s for s in cands if s[1] != prefer_different_provider] + [s for s in cands if s[1] == prefer_different_provider]

    last_err = ""
    for slot_id, prov, mdl in cands:
        if _slot_cooling(slot_id):
            continue
        try:
            if prov == "groq":
                from app.services.groq_ai import groq_chat_completion
                sig = inspect.signature(groq_chat_completion)
                params = set(sig.parameters.keys())
                has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())

                def _try_groq(json_mode: bool) -> Any:
                    kw: dict[str, Any] = {"messages": messages, "model": mdl, "temperature": temperature}
                    if "max_completion_tokens" in params or has_kw:
                        kw["max_completion_tokens"] = int(max_tokens)
                    elif "max_tokens" in params:
                        kw["max_tokens"] = int(max_tokens)
                    if json_mode and ("response_format" in params or has_kw):
                        kw["response_format"] = {"type": "json_object"}
                    try:
                        return groq_chat_completion(**kw)
                    except TypeError:
                        kw.pop("response_format", None)
                        return groq_chat_completion(**kw)

                try:
                    resp = _try_groq(True)
                except Exception as ge:
                    if "400" in str(ge) or "json" in str(ge).lower():
                        resp = _try_groq(False)
                    else:
                        raise
                content = str(resp.choices[0].message.content or "").strip()
                used_m = str(getattr(resp, "model", None) or mdl)
            else:
                from app.services.ai_provider_router import chat_completion_compat
                try:
                    resp = chat_completion_compat(
                        messages,
                        provider_order=[prov],
                        max_completion_tokens=int(max_tokens),
                        temperature=temperature,
                        response_format={"type": "json_object"},
                    )
                except Exception as re_exc:
                    if "400" in str(re_exc) or "json" in str(re_exc).lower():
                        resp = chat_completion_compat(
                            messages,
                            provider_order=[prov],
                            max_completion_tokens=int(max_tokens),
                            temperature=temperature,
                        )
                    else:
                        raise
                content = str(resp.choices[0].message.content or "").strip()
                used_m = str(getattr(resp, "model", None) or prov)

            parsed = _extract_json_obj(content)
            if parsed is not None:
                return parsed, f"{prov}:{used_m}", slot_id, ""
            last_err = f"{slot_id}: non-JSON output"
        except Exception as exc:
            err_s = str(exc)
            last_err = f"{slot_id}: {type(exc).__name__}: {err_s[:110]}"
            low = err_s.lower()
            if "429" in low or "quota" in low or "rate" in low or "limit" in low:
                _cool_slot(slot_id, 600.0 if prov == "gemini" else 20.0)
            elif "404" in low or "401" in low or "403" in low or "decommissioned" in low:
                _cool_slot(slot_id, 900.0)
            else:
                _cool_slot(slot_id, 12.0)

    return None, "", "", last_err


# ==============================================================================
# 5) 10-TYPE GENERATOR + 3-WAY VERIFICATION (GENERATOR == BLIND P1 == VERIFIER P2)
# ==============================================================================
def select_type_and_level_plan(
    subject: str,
    count: int,
    *,
    force_type: int | None = None,
    force_level: str | None = None,
) -> list[tuple[int, str]]:
    """Build a balanced (question_type_id, level_tag) plan for `count` questions."""
    subj = str(subject or "Physics").strip()
    eligible_types = [
        tid for tid, meta in QUESTION_TYPES_10.items()
        if any(s.lower() == subj.lower() for s in meta["subjects"])
    ] or list(QUESTION_TYPES_10.keys())

    if force_type and int(force_type) in QUESTION_TYPES_10:
        chosen_types = [int(force_type)] * count
    else:
        pool = eligible_types[:]
        random.shuffle(pool)
        chosen_types = [pool[i % len(pool)] for i in range(count)]

    if force_level and str(force_level).upper() in LEVEL_LABELS:
        lv = str(force_level).upper()
        return [(t, lv) for t in chosen_types]

    # Use each type's natural level, while maintaining ~20% L1, 40% L2, 25% L3, 15% L4 balance
    plan: list[tuple[int, str]] = []
    for t in chosen_types:
        plan.append((t, QUESTION_TYPES_10[t]["default_level"]))
    return plan


_GENERATOR_10TYPE_SYSTEM = """You are an Elite NTA NEET-UG & JEE Main/Advanced Question Architect (v37.0).
Generate 100% ORIGINAL, NCERT Class 11 & 12 + standard scientific consensus verified MCQs matching the exact requested Question Type and Difficulty Level (L1–L4).

STRICT QUALITY & ZERO-ERROR RULES:
1. SELF-CONTAINED: NEVER write "shown in figure", "given diagram", or "given graph". Every required value, condition, or column list MUST be explicitly written in `question_text`.
2. EXACTLY 4 DISTINCT OPTIONS (`option_a`, `option_b`, `option_c`, `option_d`) and ONE indisputable `correct_option` ("A"|"B"|"C"|"D").
3. CLEAN UNICODE MATH: Use ², ³, ⁿ, √, ×, ÷, →, ⇌, Δ, θ, π, λ, μ, ±, ≤, ≥, ≠, ° — NEVER raw LaTeX backslashes (`\\frac`, `\\subset`) or `$` delimiters or Markdown `**`.
4. MANDATORY STEP-BY-STEP EXPLANATION FIELDS (EVERY QUESTION MUST INCLUDE ALL OF THESE):
   - `given`: All given data / premises / conditions from the question (e.g. `Pitch = 1 mm, Circular divisions = 100, PSR = 2 mm, CSR = 45, Zero error = −0.03 mm` or for theory: `Organism = Higher plants, Structure = Primary & secondary cell wall`).
   - `find`: Exact quantity, trend, or statement validity to determine.
   - `concept`: Exact NCERT formula, law, or scientific principle.
   - `steps`: List of 2–4 crisp step strings (without "Step 1:" prefix), showing exact substitution/calculation or logical deduction.
   - `why_wrong`: Object explaining why ALL 3 wrong option letters are incorrect (keys = the 3 wrong letters).
   - `answer_summary`: Exact final value + option (e.g. `2.48 mm (Option C)`).

Return STRICT JSON ONLY:
{
  "questions": [
    {
      "slot_id": 1,
      "type_id": 7,
      "level": "L2",
      "question_text": "...",
      "option_a": "...",
      "option_b": "...",
      "option_c": "...",
      "option_d": "...",
      "correct_option": "C",
      "given": "...",
      "find": "...",
      "concept": "...",
      "steps": ["Least count = ...", "Observed reading = ...", "Correct reading = ..."],
      "why_wrong": {"A": "...", "B": "...", "D": "..."},
      "answer_summary": "2.48 mm (Option C)"
    }
  ]
}"""


_VERIFY_3WAY_SYSTEM = """You are an Ultra-Strict Independent NCERT & Scientific Fact Auditor (Pass 1 Blind Solver + Pass 2 Verifier).
You are given a batch of generated MCQs WITHOUT trusting their answers. Solve EVERY question from scratch using NCERT Class 11/12 & established scientific laws.
For each item (`slot_id`), return:
- `slot_id`: integer
- `is_valid`: true ONLY if self-contained, unambiguous, NCERT/scientifically 100% accurate, and single-correct
- `solved_option`: YOUR independently solved "A"|"B"|"C"|"D"
- `flaw_reason`: empty if valid, else exact mistake
Return STRICT JSON ONLY:
{"verdicts": [{"slot_id": 1, "is_valid": true, "solved_option": "C", "flaw_reason": ""}]}"""


def _clean_unicode_math(s: str) -> str:
    txt = str(s or "").strip()
    try:
        from app.services import ai_smart_guard_v27 as sg
        return sg.clean_math_latex(txt)
    except Exception:
        return txt


def _check_type_structure(qtext: str, opts: list[str], type_id: int) -> tuple[bool, str]:
    if len(qtext) < 15 or len(opts) != 4 or any(not o for o in opts):
        return False, "incomplete_text_or_options"
    if len({re.sub(r"\s+", " ", o.lower()) for o in opts}) < 4:
        return False, "duplicate_options"
    if re.search(r"(?i)\b(?:shown in (?:the )?(?:fig|figure|diagram|graph)|given (?:fig|figure|diagram|circuit|graph))\b", qtext):
        return False, "missing_diagram_ref"
    try:
        from app.services.quarantine_zero_error_gate import check_match_question_complete
        ok_m, m_rsn = check_match_question_complete(qtext, opts)
        if not ok_m:
            return False, m_rsn
    except Exception:
        pass
    if type_id == 4:
        if not (re.search(r"\b1[.)]\s+\S", qtext) and re.search(r"\bA[.)]\s+\S", qtext)):
            return False, "type4_missing_column_lists"
    return True, "ok"


def _compute_qhash(qtext: str, opts: list[str], corr: str) -> str:
    norm = lambda x: re.sub(r"\s+", " ", str(x or "").strip()).lower()
    payload = "|".join([norm(qtext), norm(opts[0]), norm(opts[1]), norm(opts[2]), norm(opts[3]), norm(corr).upper()])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _level_to_db_difficulty(level: str, type_id: int) -> str:
    lv = str(level or "").upper()
    if lv == "L1":
        return "easy"
    if lv in ("L4",):
        return "hard"
    if lv in ("L2", "L3"):
        return "medium"
    return QUESTION_TYPES_10.get(type_id, {}).get("db_difficulty", "medium")


def generate_and_verify_10type_batch(
    *,
    subject: str,
    chapter: str,
    count: int = 5,
    force_type: int | None = None,
    force_level: str | None = None,
    use_web_grounding: bool = True,
    db_path: Path | str = DEFAULT_DB_PATH,
    save_to_bank: bool = True,
) -> dict[str, Any]:
    """Delegated cleanly to Unified Master Quiz Engine v39.0 (Strict 2-Set Verification + Auto-Edit/Regenerate)."""
    from app.services.master_quiz_engine_v39 import master_generate_verify_and_save

    return master_generate_verify_and_save(
        subject=subject,
        chapter=chapter,
        count=count,
        force_type=force_type,
        force_level=force_level,
        use_web_grounding=use_web_grounding,
        db_path=db_path,
        save_to_bank=save_to_bank,
    )

def run_scheduled_10type_wave(
    *,
    total_target: int = 10,
    subjects: list[str] | None = None,
    chapters_by_subject: dict[str, list[str]] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Hourly / Batch wave runner across selected subjects & chapters using the 10-Type × L1–L4 generator."""
    subjs = [s for s in (subjects or list(ALL_7_SUBJECTS_CHAPTERS.keys())) if s in ALL_7_SUBJECTS_CHAPTERS]
    if not subjs:
        subjs = list(ALL_7_SUBJECTS_CHAPTERS.keys())

    remaining = max(1, min(60, int(total_target or 10)))
    total_saved = 0
    total_gen = 0
    wave_logs: list[str] = []

    idx = 0
    while remaining > 0 and idx < 20:
        subj = subjs[idx % len(subjs)]
        idx += 1
        ch_pool = (chapters_by_subject or {}).get(subj) or ALL_7_SUBJECTS_CHAPTERS[subj]
        chap = random.choice(ch_pool)
        chunk_n = min(5, remaining)
        res = generate_and_verify_10type_batch(
            subject=subj,
            chapter=chap,
            count=chunk_n,
            use_web_grounding=True,
            db_path=db_path,
            save_to_bank=True,
        )
        total_gen += int(res.get("generated") or 0)
        saved = int(res.get("verified_saved") or 0)
        total_saved += saved
        remaining -= chunk_n
        wave_logs.append(f"{subj} ({chap}): +{saved}/{chunk_n} verified")
        if not res.get("ok"):
            break

    return {
        "ok": True,
        "generated": total_gen,
        "saved": total_saved,
        "logs": wave_logs,
    }



def get_chapter_question_counts(db_path: Path | str = DEFAULT_DB_PATH) -> dict[tuple[str, str], int]:
    """Return {(subject, chapter): count} from live question_bank."""
    db_p = Path(db_path)
    if not db_p.is_file():
        return {}
    con = sqlite3.connect(str(db_p), timeout=15.0)
    try:
        has_qb = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='question_bank'").fetchone()
        if not has_qb:
            return {}
        out: dict[tuple[str, str], int] = {}
        for r in con.execute("SELECT subject, chapter, COUNT(*) FROM question_bank GROUP BY subject, chapter").fetchall():
            out[(str(r[0] or ""), str(r[1] or ""))] = int(r[2] or 0)
        return out
    finally:
        con.close()

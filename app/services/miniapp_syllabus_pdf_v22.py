# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v22.1 — Smart AI (Gemini Vision + Groq/OpenAI LLM) Syllabus PDF/Image/Text -> NTA Mock Test Builder."""
from __future__ import annotations

import base64
from datetime import datetime
import io
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
from typing import Any
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

NTA_SUBJECTS = ("Physics", "Chemistry", "Botany", "Zoology", "Mathematics")

_NOISE_PATTERNS = (
    r"physics\s*wallah",
    r"\bpw\s*web\b",
    r"\ballen\s*career\b",
    r"\baakash\s*byju",
    r"https?://\S+",
    r"smart\.link/\S+",
    r"^\s*library\s*[-:]",
    r"^\s*customer\s*$",
    r"^\s*p\s*$",
    r"^\s*w\s*$",
    r"^\s*p\s*w\s*$",
    r"you\s+can\s+access\s+the\s+test",
    r"batch\s+on\s+our",
    r"^\s*syllabus\s*$",
)

# Comprehensive NEET NCERT chapter hints (also splits generic "Biology" accurately into Botany vs Zoology!)
_SUBJECT_HINTS: dict[str, tuple[str, ...]] = {
    "Physics": (
        "basic maths", "mathematical tools", "calculus", "vector", "units and measurement",
        "units & measurement", "units and dimension", "motion in a straight line", "motion in a plane",
        "kinematics", "1d motion", "2d motion", "projectile", "relative motion", "laws of motion",
        "nlm", "friction", "circular motion", "work, energy", "work energy", "wpe", "centre of mass",
        "center of mass", "com", "system of particles", "rotational", "gravitation", "elasticity",
        "mechanical properties of solid", "mechanical properties of fluid", "fluid mechanics",
        "thermal properties", "calorimetry", "heat transfer", "ktg", "kinetic theory", "oscillation",
        "shm", "simple harmonic", "waves", "sound wave", "electrostatics", "electric charge",
        "electric field", "gauss law", "electrostatic potential", "capacitance", "capacitor",
        "current electricity", "moving charges", "magnetism", "emi", "electromagnetic induction",
        "alternating current", "electromagnetic waves", "em waves", "ray optics", "wave optics",
        "optical instrument", "dual nature", "photoelectric", "atoms", "nuclei", "semiconductor",
        "logic gate", "experimental physics",
    ),
    "Chemistry": (
        "some basic concept", "mole concept", "molar mass", "stoichiometry", "atomic structure",
        "structure of atom", "periodic", "classification of elements", "chemical bonding",
        "molecular structure", "states of matter", "thermodynamics", "thermochemistry",
        "chemical equilibrium", "ionic equilibrium", "equilibrium", "redox", "hydrogen",
        "s-block", "p-block", "d and f", "d- and f-", "organic chemistry", "goc", "isomerism",
        "iupac", "hydrocarbon", "solutions", "liquid solution", "electrochemistry",
        "chemical kinetics", "surface chemistry", "coordination", "haloalkane", "haloarene",
        "alcohol", "phenol", "ether", "aldehyde", "ketone", "carboxylic", "amine",
        "diazonium", "biomolecules", "polymer", "practical chemistry", "salt analysis", "purification",
    ),
    "Botany": (
        "the living world", "living world", "biological classification", "plant kingdom",
        "morphology of flowering", "anatomy of flowering", "cell - the unit", "cell: the unit",
        "cell the unit", "cell unit of life", "prokaryotic", "eukaryotic", "cell cycle",
        "cell division", "mitosis", "meiosis", "transport in plants", "mineral nutrition",
        "photosynthesis", "respiration in plants", "plant growth", "phytohormone",
        "sexual reproduction in flowering", "principles of inheritance", "genetics",
        "molecular basis of inheritance", "microbes in human", "organisms and populations",
        "ecosystem", "biodiversity", "environmental issues",
    ),
    "Mathematics": (
        "sets", "relations and functions", "trigonometr", "complex numbers", "quadratic",
        "matrices", "determinants", "permutation", "combination", "binomial", "sequence and series",
        "straight line", "circle", "conic", "parabola", "ellipse", "hyperbola", "3d geometry",
        "three dimensional", "limits", "continuity", "differentiability", "derivatives",
        "integrals", "integration", "differential equations", "vector algebra", "probability", "statistics",
    ),
    "Zoology": (
        "animal kingdom", "structural organization in animals", "structural organisation in animals",
        "animal tissue", "epithelium", "connective tissue", "muscular tissue", "nervous tissue",
        "cell junction", "frog", "cockroach", "earthworm", "digestion", "breathing and exchange",
        "respiratory", "body fluids", "circulation", "cardiac", "excretory", "locomotion",
        "movement", "neural control", "chemical coordination", "endocrine", "human reproduction",
        "reproductive health", "evolution", "human health and disease", "immunity",
        "biotechnology", "animal husbandry",
    ),
}

# NEET abbreviation expansions & NCERT chapter aliases for maximum DB matching
_ABBREV_EXPANSIONS: list[tuple[str, str]] = [
    (r"\bnlm\b", "Laws of Motion"),
    (r"\bwpe\b", "Work, Energy and Power"),
    (r"\bcom\b", "Centre of Mass and System of Particles"),
    (r"\bshm\b", "Oscillations (SHM)"),
    (r"\bktg\b", "Kinetic Theory of Gases"),
    (r"\bemi\b", "Electromagnetic Induction"),
    (r"\bgoc\b", "Organic Chemistry: Some Basic Principles and Techniques"),
    (r"\biupac\b", "IUPAC Nomenclature (Organic Chemistry)"),
]

_CHAPTER_ALIASES: list[tuple[str, str]] = [
    ("basic maths", "mathematical tools"),
    ("basic math", "mathematical tools"),
    ("calculus", "mathematical tools"),
    ("some basic concept of chemistry", "mole concept"),
    ("some basic concepts of chemistry", "mole concept"),
    ("mole concept", "some basic concepts of chemistry"),
    ("cell the unit of life", "cell unit of life"),
    ("structural organization in animals", "animal tissues"),
    ("structural organisation in animals", "animal tissues"),
    ("frog", "structural organization in animals"),
    ("cockroach", "structural organization in animals"),
    ("motion in a straight line", "kinematics"),
    ("1d motion", "motion in a straight line"),
    ("motion in a plane", "projectile"),
    ("2d motion", "motion in a plane"),
    ("units and measurements", "units and dimensions"),
    ("redox reaction", "redox reactions"),
    ("chemical equilibrium", "equilibrium"),
    ("ionic equilibrium", "equilibrium"),
    ("laws of motion", "newtons laws"),
    ("work energy and power", "work power energy"),
    ("centre of mass", "system of particles"),
    ("rotational motion", "system of particles"),
    ("atomic structure", "structure of atom"),
    ("periodic table", "classification of elements"),
    ("breathing and exchange", "respiration"),
    ("body fluids", "circulation"),
    ("genetics", "principles of inheritance"),
]


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().isoformat(timespec="seconds")


def _repo_root() -> Path:
    root = getattr(db, "ROOT_DIR", None)
    if root:
        return Path(root)
    return Path(__file__).resolve().parents[2]


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _get_table_info(con: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
    try:
        rows = con.execute(f"PRAGMA table_info({table})").fetchall()
        return [{"name": str(r[1]), "type": str(r[2] or "").upper(), "notnull": int(r[3] or 0), "pk": int(r[5] or 0)} for r in rows]
    except Exception:
        return []


def ensure_v22_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v22_auto_test_papers (
                test_id TEXT PRIMARY KEY,
                source_filename TEXT DEFAULT '',
                parsed_json TEXT NOT NULL,
                question_ids_json TEXT NOT NULL,
                matched_count INTEGER DEFAULT 0,
                backfill_count INTEGER DEFAULT 0,
                created_by INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mock_test_syllabus (
                test_id TEXT PRIMARY KEY,
                syllabus_type TEXT DEFAULT 'PART_SYLLABUS',
                summary_note TEXT DEFAULT '',
                syllabus_json TEXT NOT NULL,
                is_custom INTEGER DEFAULT 1,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v21_test_access_config (
                test_id TEXT PRIMARY KEY,
                is_locked INTEGER DEFAULT 0,
                price_inr INTEGER DEFAULT 0,
                price_stars INTEGER DEFAULT 0,
                allow_pass INTEGER DEFAULT 0,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            );
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


# ==============================================================================
# 1) AI KEY POOL LOADER (Reads .env + os.environ — Gemini, Groq, OpenAI, OpenRouter, Cerebras)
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
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and v:
                    merged[k] = v
        except Exception:
            pass
    for k, v in os.environ.items():
        if v and (k not in merged or not merged[k]):
            merged[k] = v

    pools: dict[str, list[str]] = {
        "gemini": [],
        "groq": [],
        "openai": [],
        "openrouter": [],
        "cerebras": [],
        "deepseek": [],
    }
    seen: set[str] = set()

    def _add(provider: str, raw_val: str) -> None:
        for part in re.split(r"[\s,;]+", raw_val):
            s = part.strip()
            if len(s) >= 14 and s not in seen:
                seen.add(s)
                pools[provider].append(s)

    for k, v in sorted(merged.items()):
        ku = k.upper()
        if any(bad in ku for bad in ("BOT_TOKEN", "OWNER", "WEBHOOK", "SECRET", "UPI", "PAY")):
            continue
        if ("GEMINI" in ku or "GOOGLE_API" in ku) and ("KEY" in ku or "TOKEN" in ku):
            _add("gemini", v)
        elif "GROQ" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("groq", v)
        elif "OPENROUTER" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openrouter", v)
        elif "OPENAI" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openai", v)
        elif "CEREBRAS" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("cerebras", v)
        elif "DEEPSEEK" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("deepseek", v)

    return pools


def get_ai_engine_status() -> dict[str, Any]:
    pools = _load_ai_keys()
    return {
        "ok": True,
        "vision_ready": len(pools["gemini"]) > 0,
        "llm_ready": any(len(v) > 0 for v in pools.values()),
        "providers": {k: len(v) for k, v in pools.items() if len(v) > 0},
    }


def _fetch_db_chapter_catalog() -> dict[str, list[str]]:
    """Fetch real distinct chapter names from quiz_bot.db so AI can map syllabus directly to DB chapters!"""
    catalog: dict[str, list[str]] = {s: [] for s in NTA_SUBJECTS}
    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        return catalog
    try:
        rows = qcon.execute(
            "SELECT subject, chapter, COUNT(*) AS cnt FROM question_bank "
            "WHERE chapter IS NOT NULL AND TRIM(chapter)!='' "
            "GROUP BY subject, chapter ORDER BY cnt DESC"
        ).fetchall()
        seen: dict[str, set[str]] = {s: set() for s in NTA_SUBJECTS}
        for r in rows:
            s_low = str(r["subject"] or "").lower()
            ch = str(r["chapter"] or "").strip()
            if not ch:
                continue
            if "physic" in s_low and "chem" not in s_low:
                sec = "Physics"
            elif "chem" in s_low or "organic" in s_low:
                sec = "Chemistry"
            elif "zoolog" in s_low:
                sec = "Zoology"
            elif "botan" in s_low:
                sec = "Botany"
            else:
                sec = _guess_subject_from_chapter(ch) or "Botany"
            lk = ch.lower()
            if lk not in seen[sec] and len(catalog[sec]) < 45:
                seen[sec].add(lk)
                catalog[sec].append(ch)
        return catalog
    except Exception:
        return catalog
    finally:
        qcon.close()


# ==============================================================================
# 2) SMART AI EXTRACTORS (Gemini Native PDF/Image Vision + Groq/OpenAI/OpenRouter LLM)
# ==============================================================================
def _build_ai_system_prompt(db_catalog: dict[str, list[str]]) -> str:
    cat_lines = []
    for s in NTA_SUBJECTS:
        chs = db_catalog.get(s) or []
        if chs:
            cat_lines.append(f"  {s}: {', '.join(chs[:35])}")
    cat_block = "\n".join(cat_lines) if cat_lines else "  (No chapter list available)"

    return (
        "You are an expert NEET UG Academic Syllabus Parser for ELISHA ACADEMY.\n"
        "Extract the EXACT test syllabus from the provided document/image/text and return ONLY valid JSON (no markdown fences, no commentary).\n\n"
        "STRICT RULES:\n"
        "1. NEVER return Full Syllabus unless the source explicitly says 'Full Syllabus' or lists nearly all Class 11 & 12 chapters.\n"
        "2. Strip ALL third-party coaching names, URLs, links, and footers (PW, Physics Wallah, Allen, Aakash, smart.link, etc.).\n"
        "3. Separate Biology chapters accurately into Botany vs Zoology using standard NCERT NEET classification.\n"
        "4. Expand NEET abbreviations clearly (e.g. NLM -> Laws of Motion, WPE -> Work, Energy and Power, COM -> Centre of Mass & System of Particles, GOC -> Organic Chemistry: Some Basic Principles & Techniques).\n"
        "5. Extract exact question counts & duration if mentioned (default 180 questions: 45 Physics, 45 Chemistry, 45 Botany, 45 Zoology; 180 minutes).\n"
        "6. Also map each syllabus chapter to the closest matching chapter names from our Question Bank Catalog below inside `db_matched_chapters`.\n\n"
        f"QUESTION BANK CHAPTER CATALOG:\n{cat_block}\n\n"
        "RETURN THIS EXACT JSON STRUCTURE:\n"
        "{\n"
        '  "title": "PRACTICE TEST-01",\n'
        '  "batch": "YAKEEN 2.0 2027",\n'
        '  "test_date": "19/07/2026",\n'
        '  "start_time": "10:00 AM",\n'
        '  "total_questions": 180,\n'
        '  "duration_minutes": 180,\n'
        '  "section_counts": {"Physics": 45, "Chemistry": 45, "Botany": 45, "Zoology": 45},\n'
        '  "sections": {\n'
        '    "Physics": ["Chapter 1 (Complete Chapter)"],\n'
        '    "Chemistry": ["Chapter 1: subtopics..."],\n'
        '    "Botany": ["Chapter 1"],\n'
        '    "Zoology": ["Chapter 1"]\n'
        "  },\n"
        '  "db_matched_chapters": {\n'
        '    "Physics": ["exact chapter name from catalog"],\n'
        '    "Chemistry": ["exact chapter name from catalog"],\n'
        '    "Botany": ["exact chapter name from catalog"],\n'
        '    "Zoology": ["exact chapter name from catalog"]\n'
        "  }\n"
        "}"
    )


def _extract_json_from_llm_text(raw: str) -> dict[str, Any] | None:
    s = str(raw or "").strip()
    if not s:
        return None
    # Remove ```json ... ``` wrappers if present
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # Find outermost { ... }
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(s[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 28) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _call_gemini_multimodal(
    keys: list[str],
    prompt: str,
    *,
    file_bytes: bytes | None = None,
    mime_type: str = "application/pdf",
    extracted_text: str = "",
) -> tuple[dict[str, Any] | None, str]:
    models = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash")
    parts: list[dict[str, Any]] = [{"text": prompt}]
    if file_bytes and len(file_bytes) <= 8 * 1024 * 1024:
        parts.append({
            "inline_data": {
                "mime_type": mime_type,
                "data": base64.b64encode(file_bytes).decode("ascii"),
            }
        })
    if extracted_text:
        parts.append({"text": f"\nADDITIONAL EXTRACTED TEXT:\n{extracted_text[:12000]}"})

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    for api_key in keys[:4]:
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            try:
                res = _http_post_json(url, body, {"Content-Type": "application/json"}, timeout=32)
                cands = res.get("candidates") or []
                if not cands:
                    continue
                c_parts = ((cands[0].get("content") or {}).get("parts")) or []
                txt = "".join(str(p.get("text") or "") for p in c_parts)
                parsed = _extract_json_from_llm_text(txt)
                if parsed and isinstance(parsed.get("sections"), dict):
                    mode = "✨ Gemini Vision AI" if file_bytes else "✨ Gemini Smart AI"
                    return parsed, f"{mode} ({model})"
            except urllib.error.HTTPError as he:
                logger.debug("Gemini %s HTTP %s", model, he.code)
                if he.code in (401, 403):
                    break  # Try next key
            except Exception as exc:
                logger.debug("Gemini %s err: %s", model, exc)
    return None, ""


def _call_openai_compat_llm(
    provider: str,
    keys: list[str],
    sys_prompt: str,
    user_text: str,
) -> tuple[dict[str, Any] | None, str]:
    endpoints = {
        "groq": ("https://api.groq.com/openai/v1/chat/completions", ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"), "⚡ Groq Smart AI"),
        "openai": ("https://api.openai.com/v1/chat/completions", ("gpt-4o-mini",), "🧠 OpenAI Smart AI"),
        "openrouter": ("https://openrouter.ai/api/v1/chat/completions", ("google/gemini-2.0-flash-001", "meta-llama/llama-3.3-70b-instruct"), "🌐 OpenRouter AI"),
        "cerebras": ("https://api.cerebras.ai/v1/chat/completions", ("llama-3.3-70b", "llama3.1-8b"), "🚀 Cerebras AI"),
        "deepseek": ("https://api.deepseek.com/v1/chat/completions", ("deepseek-chat",), "🔷 DeepSeek AI"),
    }
    if provider not in endpoints or not keys or not user_text.strip():
        return None, ""

    url, models, label = endpoints[provider]
    for api_key in keys[:4]:
        for model in models:
            payload = {
                "model": model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": f"Extract exact NEET test syllabus JSON from this text:\n\n{user_text[:12000]}"},
                ],
            }
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            }
            try:
                res = _http_post_json(url, payload, headers, timeout=25)
                choices = res.get("choices") or []
                if not choices:
                    continue
                content = str((choices[0].get("message") or {}).get("content") or "")
                parsed = _extract_json_from_llm_text(content)
                if parsed and isinstance(parsed.get("sections"), dict):
                    return parsed, f"{label} ({model})"
            except urllib.error.HTTPError as he:
                logger.debug("%s %s HTTP %s", provider, model, he.code)
                if he.code in (401, 403):
                    break
            except Exception as exc:
                logger.debug("%s %s err: %s", provider, model, exc)
    return None, ""


# ==============================================================================
# 3) 5-TIER LOCAL LAYOUT-AWARE PDF TEXT EXTRACTOR
# ==============================================================================
def extract_pdf_text_layout(pdf_bytes: bytes) -> str:
    if not pdf_bytes or len(pdf_bytes) < 20:
        return ""

    # Tier 1: pypdf / PyPDF2 layout mode or coordinate-sorted visitor
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(io.BytesIO(pdf_bytes))
            pages_txt: list[str] = []
            for page in reader.pages:
                txt = ""
                try:
                    txt = page.extract_text(extraction_mode="layout") or ""
                except TypeError:
                    chunks: list[tuple[float, float, str]] = []

                    def _visitor(text: str, cm: Any, tm: Any, font_dict: Any, font_size: Any) -> None:
                        t = (text or "").strip()
                        if t:
                            x = float(tm[4]) if tm and len(tm) > 4 else 0.0
                            y = float(tm[5]) if tm and len(tm) > 5 else 0.0
                            chunks.append((y, x, t))

                    try:
                        page.extract_text(visitor_text=_visitor)
                        if chunks:
                            chunks.sort(key=lambda c: (-round(c[0] / 5.0), c[1]))
                            lines: list[str] = []
                            cur_y = None
                            cur_parts: list[str] = []
                            for y, x, t in chunks:
                                gy = round(y / 5.0)
                                if cur_y is None or gy == cur_y:
                                    cur_parts.append(t)
                                    cur_y = gy
                                else:
                                    lines.append(" ".join(cur_parts))
                                    cur_parts = [t]
                                    cur_y = gy
                            if cur_parts:
                                lines.append(" ".join(cur_parts))
                            txt = "\n".join(lines)
                    except Exception:
                        txt = page.extract_text() or ""
                if not txt.strip():
                    txt = page.extract_text() or ""
                if txt.strip():
                    pages_txt.append(txt)
            joined = "\n".join(pages_txt).strip()
            if joined:
                return joined
        except Exception:
            pass

    # Tier 2: PyMuPDF (fitz) sorted visually
    try:
        import fitz  # type: ignore
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        out_pages = []
        for page in doc:
            blocks = page.get_text("blocks")
            blocks.sort(key=lambda b: (round(b[1] / 6.0), b[0]))
            out_pages.append("\n".join(str(b[4]).strip() for b in blocks if len(b) > 4 and str(b[4]).strip()))
        doc.close()
        joined = "\n".join(out_pages).strip()
        if joined:
            return joined
    except Exception:
        pass

    # Tier 3: pdfplumber
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            joined = "\n".join((p.extract_text(layout=True) or p.extract_text() or "") for p in pdf.pages).strip()
            if joined:
                return joined
    except Exception:
        pass

    # Tier 4: Termux poppler pdftotext
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=True) as tf:
            tf.write(pdf_bytes)
            tf.flush()
            out = subprocess.check_output(["pdftotext", "-layout", tf.name, "-"], text=True, stderr=subprocess.DEVNULL, timeout=8)
            if out.strip():
                return out.strip()
    except Exception:
        pass

    return ""


def _is_noise_line(line: str) -> bool:
    low = line.strip().lower()
    if not low:
        return True
    for pat in _NOISE_PATTERNS:
        if re.search(pat, low):
            return True
    return False


def _detect_subject_header(line: str) -> str | None:
    clean = re.sub(r"[^a-zA-Z\s]", "", line).strip().lower()
    if clean in ("physics", "phy", "physics syllabus"):
        return "Physics"
    if clean in ("chemistry", "chem", "chemistry syllabus", "physical chemistry", "organic chemistry", "inorganic chemistry"):
        return "Chemistry"
    if clean in ("botany", "bot", "botany syllabus"):
        return "Botany"
    if clean in ("zoology", "zoo", "zoology syllabus"):
        return "Zoology"
    if clean in ("mathematics", "maths", "math", "mathematics syllabus", "maths syllabus"):
        return "Mathematics"
    if clean in ("biology", "bio", "biology syllabus"):
        return "Biology"
    return None


def _guess_subject_from_chapter(text: str) -> str | None:
    low = text.lower()
    for subj, hints in _SUBJECT_HINTS.items():
        for h in hints:
            if h in low:
                return subj
    return None


def _clean_chapter_entry(raw: str) -> str:
    s = re.sub(r"^[\s•●▪◦\-\*\u2022\u25cf0-9\.\)]+", "", raw.strip())
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\bimiting\s+reagent\b", "Limiting reagent", s, flags=re.I)
    s = re.sub(r"\s*\(\s*Complete\s+Chapter\s*\)\s*", " (Complete Chapter)", s, flags=re.I)
    s = re.sub(r"([A-Za-z])\(Complete Chapter\)", r"\1 (Complete Chapter)", s)
    for pat, repl in _ABBREV_EXPANSIONS:
        s = re.sub(pat, repl, s, flags=re.I)
    return s.strip(" ,;-")


def _extract_primary_chapter_name(entry: str) -> str:
    s = re.sub(r"\s*\(Complete Chapter\)\s*", "", entry, flags=re.I).strip()
    if ":" in s:
        head = s.split(":", 1)[0].strip()
        if len(head) >= 4:
            return head
    if "," in s and len(s) > 48:
        head = s.split(",", 1)[0].strip()
        if len(head) >= 4:
            return head
    return s


def _parse_text_locally(raw_text: str, filename: str = "") -> dict[str, Any]:
    """High-accuracy local parser supporting multi-line headers, inline 'Physics: ...', Biology splitting, & broken order."""
    raw_lines = [re.sub(r"\s+", " ", ln).strip() for ln in str(raw_text or "").splitlines()]
    lines = [ln for ln in raw_lines if ln]

    title = ""
    batch = ""
    test_date = ""
    start_time = ""
    total_questions = 180
    duration_minutes = 180
    section_counts = {"Physics": 45, "Chemistry": 45, "Botany": 45, "Zoology": 45, "Mathematics": 0}

    full_joined = "\n".join(lines)
    m_date = re.search(r"(?:Test\s*Date|Date)\s*[:\-]?\s*([0-9]{1,2}[/\-][0-9]{1,2}[/\-][0-9]{2,4})", full_joined, re.I)
    if m_date:
        test_date = m_date.group(1).strip()
    m_time = re.search(r"start\s+at\s+([0-9]{1,2}:[0-9]{2}\s*(?:AM|PM))", full_joined, re.I)
    if m_time:
        start_time = m_time.group(1).strip().upper()
    m_tot = re.search(r"(?:contain|total)\s+(\d{2,3})\s+Questions?", full_joined, re.I)
    if m_tot:
        total_questions = max(4, min(300, int(m_tot.group(1))))
    m_dur = re.search(r"(\d{2,3})\s+Minutes?", full_joined, re.I)
    if m_dur:
        duration_minutes = max(10, min(360, int(m_dur.group(1))))
    for subj in NTA_SUBJECTS:
        m_sc = re.search(rf"{subj}\s*[-:]?\s*(\d{{1,3}})\b", full_joined, re.I)
        if m_sc:
            val = int(m_sc.group(1))
            if 5 <= val <= 100:
                section_counts[subj] = val

    header_lines: list[str] = []
    for ln in lines[:12]:
        if re.match(r"^\s*syllabus\s*$", ln, re.I) or _detect_subject_header(ln) or re.match(r"^(physics|chemistry|botany|zoology|biology|mathematics|maths)\s*[:\-]", ln, re.I):
            break
        if _is_noise_line(ln) or re.match(r"^note\s*:?$", ln, re.I) or re.match(r"^test\s*date", ln, re.I):
            continue
        header_lines.append(ln)

    for hl in header_lines:
        if not title and re.search(r"(practice\s*test|rank\s*booster|aits|mock\s*test|part\s*test|major\s*test|minor\s*test|grand\s*test|milestone|test\s*[-#]?\s*\d+)", hl, re.I):
            title = re.sub(r"\s*-\s*", "-", hl).strip()
        elif not batch and re.search(r"(yakeen|lakshya|arjuna|neet|dropper|batch|202[5-9])", hl, re.I):
            batch = hl.strip()

    if not title and header_lines:
        title = header_lines[0]
    if not title and filename:
        stem = Path(filename).stem
        stem = re.sub(r"\btest\s*syllabus\b.*", "", stem, flags=re.I)
        stem = re.sub(r"\(\d{6,8}\)", "", stem)
        title = re.sub(r"[\s_\-]+", " ", stem).strip() or "NEET Mock Test"
    title = re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", title)).strip()
    if not batch:
        batch = "ELISHA NEET 2027"

    sections: dict[str, list[str]] = {s: [] for s in NTA_SUBJECTS}
    note_idx = next((i for i, ln in enumerate(lines) if re.match(r"^note\s*:?", ln, re.I)), len(lines))
    body_lines = lines[:note_idx]
    headers_in_body = [ln for ln in body_lines if _detect_subject_header(ln) or re.match(r"^(physics|chemistry|botany|zoology|biology|mathematics|maths)\s*[:\-]", ln, re.I)]

    cur_subj: str | None = None
    for ln in body_lines:
        if _is_noise_line(ln) or re.match(r"^test\s*date", ln, re.I) or ln == title or ln == batch:
            continue

        # Support inline format like "Physics: Units and Measurements, Laws of Motion"
        m_inline = re.match(r"^(Physics|Chemistry|Botany|Zoology|Biology|Mathematics|Maths)\s*[:\-]\s*(.+)$", ln, re.I)
        if m_inline:
            s_raw = "Mathematics" if m_inline.group(1).lower().startswith("math") else m_inline.group(1).capitalize()
            rest = m_inline.group(2).strip()
            cur_subj = s_raw
            if s_raw == "Biology":
                for piece in [x.strip() for x in re.split(r"[,;•\n]+", rest) if x.strip()]:
                    g = _guess_subject_from_chapter(piece)
                    target = g if g in ("Botany", "Zoology") else "Botany"
                    sections[target].append(_clean_chapter_entry(piece))
            else:
                split_pat = r"[;•]+" if ":" in rest else r"[,;•]+"
                for piece in [x.strip() for x in re.split(split_pat, rest) if x.strip()]:
                    sections[s_raw].append(_clean_chapter_entry(piece))
            continue

        sh = _detect_subject_header(ln)
        if sh:
            cur_subj = sh
            continue

        is_bullet = bool(re.match(r"^[•●▪◦\-\*\u2022\u25cf]", ln))
        cleaned = _clean_chapter_entry(ln)
        if not cleaned or len(cleaned) < 2:
            continue

        target_subj = cur_subj
        if cur_subj is None or cur_subj == "Biology" or len(headers_in_body) <= 1:
            guessed = _guess_subject_from_chapter(cleaned)
            if guessed:
                target_subj = guessed
            elif cur_subj == "Biology":
                target_subj = "Botany"
        if target_subj not in NTA_SUBJECTS:
            continue

        if is_bullet or not sections[target_subj]:
            sections[target_subj].append(cleaned)
        else:
            prev = sections[target_subj][-1]
            if "(Complete Chapter)" in prev or "(Complete Chapter)" in cleaned:
                sections[target_subj].append(cleaned)
            elif len(cleaned) <= 14 and cleaned.isupper():
                sections[target_subj].append(cleaned)
            elif prev.endswith((",", ":", "-", "and", "of", "its")) or cleaned[0].islower():
                sections[target_subj][-1] = f"{prev} {cleaned}".strip()
            elif ":" in prev or prev.count(",") >= 2:
                sections[target_subj][-1] = f"{prev}, {cleaned}".strip()
            else:
                sections[target_subj].append(cleaned)

    for s in NTA_SUBJECTS:
        seen: set[str] = set()
        uniq: list[str] = []
        for item in sections[s]:
            k = item.lower().strip()
            if k and k not in seen:
                seen.add(k)
                uniq.append(item)
        sections[s] = uniq

    if sections.get("Mathematics") and not sections.get("Botany") and not sections.get("Zoology"):
        per_jee = max(1, total_questions // 3)
        section_counts = {"Physics": per_jee, "Chemistry": per_jee, "Botany": 0, "Zoology": 0, "Mathematics": total_questions - 2 * per_jee}
    if sum(section_counts.values()) > 0 and abs(sum(section_counts.values()) - total_questions) <= 20:
        total_questions = sum(section_counts.values())

    return {
        "title": title,
        "batch": batch,
        "test_date": test_date,
        "start_time": start_time,
        "total_questions": total_questions,
        "max_marks": total_questions * 4,
        "duration_minutes": duration_minutes,
        "section_counts": section_counts,
        "sections": sections,
        "db_matched_chapters": {s: [] for s in NTA_SUBJECTS},
        "source_filename": filename,
        "parser_engine": "⚡ Local Smart Parser",
    }


def _normalize_parsed_result(raw_obj: dict[str, Any], filename: str, engine_label: str) -> dict[str, Any]:
    title = re.sub(r"\s+", " ", str(raw_obj.get("title") or "").strip())
    if not title and filename:
        stem = re.sub(r"\btest\s*syllabus\b.*", "", Path(filename).stem, flags=re.I)
        stem = re.sub(r"\(\d{6,8}\)", "", stem)
        title = re.sub(r"[\s_\-]+", " ", stem).strip()
    title = title or "NEET Mock Test"
    batch = str(raw_obj.get("batch") or "ELISHA NEET 2027").strip()[:80]
    total_q = max(4, min(300, int(raw_obj.get("total_questions") or 180)))
    dur_m = max(10, min(360, int(raw_obj.get("duration_minutes") or 180)))

    raw_sc = raw_obj.get("section_counts") or {}
    sec_counts = {}
    for s in NTA_SUBJECTS:
        try:
            sec_counts[s] = max(0, int(raw_sc.get(s, 0) or 0))
        except Exception:
            sec_counts[s] = 0
    if sum(sec_counts.values()) == 0:
        base = total_q // 4
        rem = total_q % 4
        sec_counts = {s: base + (1 if i < rem else 0) for i, s in enumerate(NTA_SUBJECTS)}

    raw_secs = raw_obj.get("sections") or {}
    sections: dict[str, list[str]] = {s: [] for s in NTA_SUBJECTS}
    for s in NTA_SUBJECTS:
        arr = raw_secs.get(s) or []
        if isinstance(arr, str):
            arr = [x.strip() for x in re.split(r"[\n;]+", arr) if x.strip()]
        seen: set[str] = set()
        for item in arr:
            c = _clean_chapter_entry(str(item))
            if c and not _is_noise_line(c) and c.lower() not in seen:
                seen.add(c.lower())
                sections[s].append(c)

    raw_dbm = raw_obj.get("db_matched_chapters") or {}
    db_matched: dict[str, list[str]] = {s: [] for s in NTA_SUBJECTS}
    for s in NTA_SUBJECTS:
        arr = raw_dbm.get(s) or []
        if isinstance(arr, list):
            db_matched[s] = [str(x).strip() for x in arr if str(x).strip()]

    return {
        "title": title,
        "batch": batch,
        "test_date": str(raw_obj.get("test_date") or "").strip(),
        "start_time": str(raw_obj.get("start_time") or "").strip(),
        "total_questions": total_q,
        "max_marks": total_q * 4,
        "duration_minutes": dur_m,
        "section_counts": sec_counts,
        "sections": sections,
        "db_matched_chapters": db_matched,
        "source_filename": filename,
        "parser_engine": engine_label,
    }


def _count_extracted_chapters(parsed: dict[str, Any]) -> int:
    secs = parsed.get("sections") or {}
    return sum(len(secs.get(s) or []) for s in NTA_SUBJECTS)


def parse_syllabus_smart_ai(
    *,
    file_bytes: bytes | None = None,
    filename: str = "",
    mime_type: str = "application/pdf",
    pasted_text: str = "",
    use_ai: bool = True,
) -> dict[str, Any]:
    """Master Smart AI Syllabus Parser:
    1) Extracts local text if PDF (or uses pasted_text).
    2) If use_ai=True:
       - Tries Gemini Native Vision (direct PDF/Image bytes -> handles SCANNED PDFs & screenshots!)
       - Or tries Groq / OpenAI / OpenRouter / Cerebras / DeepSeek LLM with quiz_bot.db chapter catalog!
    3) Falls back cleanly to Local Smart Parser if AI unavailable.
    4) NEVER silently invents a fake Full Syllabus when extraction fails!
    """
    is_image = mime_type.startswith("image/") or filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    extracted_text = str(pasted_text or "").strip()

    if file_bytes and not is_image and not extracted_text:
        extracted_text = extract_pdf_text_layout(file_bytes)

    local_parsed = _parse_text_locally(extracted_text, filename=filename) if extracted_text else None
    ai_parsed_raw = None
    ai_engine = ""

    if use_ai:
        pools = _load_ai_keys()
        db_catalog = _fetch_db_chapter_catalog()
        sys_prompt = _build_ai_system_prompt(db_catalog)

        # Tier A: Gemini Multimodal Vision (works on SCANNED PDFs, Images, AND Text PDFs!)
        if pools["gemini"] and (file_bytes or extracted_text):
            ai_parsed_raw, ai_engine = _call_gemini_multimodal(
                pools["gemini"],
                sys_prompt,
                file_bytes=file_bytes if (is_image or file_bytes) else None,
                mime_type=mime_type if is_image else "application/pdf",
                extracted_text=extracted_text,
            )

        # Tier B: Fast OpenAI-compatible LLMs (Groq, OpenAI, OpenRouter, Cerebras, DeepSeek)
        if ai_parsed_raw is None and extracted_text:
            for prov in ("groq", "openai", "openrouter", "cerebras", "deepseek"):
                if pools[prov]:
                    ai_parsed_raw, ai_engine = _call_openai_compat_llm(prov, pools[prov], sys_prompt, extracted_text)
                    if ai_parsed_raw is not None:
                        break

    if ai_parsed_raw is not None:
        final_p = _normalize_parsed_result(ai_parsed_raw, filename, ai_engine)
        # Merge local date/title/chapters if AI missed any non-empty section
        if local_parsed:
            if not final_p["test_date"] and local_parsed["test_date"]:
                final_p["test_date"] = local_parsed["test_date"]
            for s in NTA_SUBJECTS:
                if not final_p["sections"][s] and local_parsed["sections"][s]:
                    final_p["sections"][s] = local_parsed["sections"][s]
        if _count_extracted_chapters(final_p) > 0:
            return final_p

    if local_parsed and _count_extracted_chapters(local_parsed) > 0:
        return local_parsed

    # ZERO SILENT FULL-SYLLABUS FALLBACK! Give Owner a crystal-clear actionable message.
    if is_image:
        raise ValueError(
            "Image syllabus read karne ke liye .env me GEMINI_API_KEY add karein, ya syllabus text paste karein."
        )
    if not extracted_text:
        raise ValueError(
            "Yeh PDF scanned/image-based hai (text layer empty). .env me GEMINI_API_KEY add karein taaki Vision AI scanned PDF read kar sake, ya syllabus text paste karein."
        )
    raise ValueError(
        "PDF se chapters identify nahi ho paye. Preview mode me chapters manually check karein ya AI key verify karein."
    )


def parse_syllabus_pdf(pdf_bytes: bytes, filename: str = "", use_ai: bool = True) -> dict[str, Any]:
    return parse_syllabus_smart_ai(file_bytes=pdf_bytes, filename=filename, mime_type="application/pdf", use_ai=use_ai)


# ==============================================================================
# 4) SMART SEMANTIC QUESTION BANK MATCHER (AI DB-Chapters + Fuzzy + Strict Mode!)
# ==============================================================================
def _norm_ch(s: str) -> str:
    s = re.sub(r"\(complete chapter\)", "", str(s or ""), flags=re.I)
    s = re.sub(r"[^a-z0-9\s]", " ", s.lower())
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _chapter_tokens(s: str) -> set[str]:
    stop = {"the", "of", "in", "and", "a", "an", "to", "for", "with", "its", "complete", "chapter", "unit", "part", "some", "basic"}
    return {w for w in _norm_ch(s).split() if len(w) >= 3 and w not in stop}


def _chapter_matches_syllabus(db_chapter: str, syllabus_entries: list[str], ai_db_chapters: list[str]) -> bool:
    if not db_chapter:
        return False
    db_n = _norm_ch(db_chapter)
    if not db_n:
        return False

    # 1) Direct AI-mapped DB chapter exact/substring hit!
    for adc in ai_db_chapters or []:
        an = _norm_ch(adc)
        if an and (db_n == an or db_n in an or an in db_n):
            return True

    if not syllabus_entries:
        return False
    db_toks = _chapter_tokens(db_chapter)

    for entry in syllabus_entries:
        prim = _extract_primary_chapter_name(entry)
        ent_n = _norm_ch(prim)
        full_n = _norm_ch(entry)
        if not ent_n:
            continue

        if db_n == ent_n or db_n in ent_n or ent_n in db_n or db_n in full_n:
            return True

        for a, b in _CHAPTER_ALIASES:
            if (a in ent_n or a in full_n) and b in db_n:
                return True
            if (b in ent_n or b in full_n) and a in db_n:
                return True

        ent_toks = _chapter_tokens(prim)
        if db_toks and ent_toks:
            inter = db_toks & ent_toks
            min_len = min(len(db_toks), len(ent_toks))
            if len(inter) >= 2 or (min_len == 1 and len(inter) == 1 and len(next(iter(inter))) >= 4):
                return True
    return False


def match_syllabus_in_question_bank(parsed: dict[str, Any], *, strict_syllabus: bool = False) -> dict[str, Any]:
    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        return {
            "bank_available": False,
            "strict_syllabus": strict_syllabus,
            "total_selected": 0,
            "total_matched": 0,
            "total_backfill": 0,
            "question_ids": [],
            "per_subject": {s: {"quota": int((parsed.get("section_counts") or {}).get(s, 45)), "available_matched": 0, "matched": 0, "backfill": 0, "selected": 0, "matched_chapters": []} for s in NTA_SUBJECTS},
        }

    section_sql = {
        "Physics": "LOWER(COALESCE(subject,'')) LIKE '%physic%' AND LOWER(COALESCE(subject,'')) NOT LIKE '%chem%'",
        "Chemistry": "(LOWER(COALESCE(subject,'')) LIKE '%chem%' OR LOWER(COALESCE(subject,'')) LIKE '%organic%')",
        "Botany": "LOWER(COALESCE(subject,'')) LIKE '%botan%'",
        "Zoology": "LOWER(COALESCE(subject,'')) LIKE '%zoolog%'",
        "Mathematics": "LOWER(COALESCE(subject,'')) LIKE '%math%'",
    }

    try:
        picked_ids: list[int] = []
        picked_set: set[int] = set()
        per_subject: dict[str, Any] = {}
        total_matched = 0
        total_backfill = 0

        for subj in NTA_SUBJECTS:
            quota = max(0, int((parsed.get("section_counts") or {}).get(subj, 45)))
            syl_entries = (parsed.get("sections") or {}).get(subj) or []
            ai_db_chs = (parsed.get("db_matched_chapters") or {}).get(subj) or []
            where_s = section_sql[subj]

            rows = qcon.execute(
                f"SELECT id, COALESCE(chapter,'') AS ch FROM question_bank WHERE ({where_s}) ORDER BY RANDOM()"
            ).fetchall()

            if len(rows) < quota and subj in ("Botany", "Zoology"):
                bio_rows = qcon.execute(
                    "SELECT id, COALESCE(chapter,'') AS ch FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%bio%' ORDER BY RANDOM()"
                ).fetchall()
                existing_rids = {int(r["id"]) for r in rows}
                rows = list(rows) + [br for br in bio_rows if int(br["id"]) not in existing_rids]

            matched_ids: list[int] = []
            matched_chapters: set[str] = set()
            fallback_ids: list[int] = []

            for r in rows:
                qid = int(r["id"])
                if qid in picked_set:
                    continue
                ch = str(r["ch"] or "").strip()
                if (syl_entries or ai_db_chs) and _chapter_matches_syllabus(ch, syl_entries, ai_db_chs):
                    matched_ids.append(qid)
                    if ch:
                        matched_chapters.add(ch)
                else:
                    fallback_ids.append(qid)

            chosen_matched = matched_ids[:quota]
            need_more = max(0, quota - len(chosen_matched))
            # If strict_syllabus=True, NEVER backfill from outside-syllabus chapters!
            chosen_backfill = [] if strict_syllabus else fallback_ids[:need_more]

            sec_chosen = chosen_matched + chosen_backfill
            for qid in sec_chosen:
                picked_set.add(qid)
                picked_ids.append(qid)

            total_matched += len(chosen_matched)
            total_backfill += len(chosen_backfill)
            per_subject[subj] = {
                "quota": quota,
                "available_matched": len(matched_ids),
                "matched": len(chosen_matched),
                "backfill": len(chosen_backfill),
                "selected": len(sec_chosen),
                "matched_chapters": sorted(matched_chapters)[:10],
            }

        return {
            "bank_available": True,
            "strict_syllabus": strict_syllabus,
            "total_selected": len(picked_ids),
            "total_matched": total_matched,
            "total_backfill": total_backfill,
            "question_ids": picked_ids,
            "per_subject": per_subject,
        }
    finally:
        qcon.close()


def preview_syllabus_smart(
    *,
    file_bytes: bytes | None = None,
    filename: str = "",
    mime_type: str = "application/pdf",
    pasted_text: str = "",
    use_ai: bool = True,
    strict_syllabus: bool = False,
) -> dict[str, Any]:
    parsed = parse_syllabus_smart_ai(
        file_bytes=file_bytes,
        filename=filename,
        mime_type=mime_type,
        pasted_text=pasted_text,
        use_ai=use_ai,
    )
    match_info = match_syllabus_in_question_bank(parsed, strict_syllabus=strict_syllabus)
    return {
        "ok": True,
        "parsed": parsed,
        "match_preview": {
            "bank_available": match_info["bank_available"],
            "strict_syllabus": strict_syllabus,
            "total_selected": match_info["total_selected"],
            "total_matched": match_info["total_matched"],
            "total_backfill": match_info["total_backfill"],
            "per_subject": match_info["per_subject"],
        },
    }


def preview_syllabus_pdf(pdf_bytes: bytes, filename: str = "") -> dict[str, Any]:
    return preview_syllabus_smart(file_bytes=pdf_bytes, filename=filename, mime_type="application/pdf", use_ai=True)


# ==============================================================================
# 5) AUTOMATIC MOCK TEST CREATION (Schema-Safe + Cache Invalidation + Zero Full-Syllabus Leak!)
# ==============================================================================
def _slugify_id(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
    return slug[:44] or f"mock_{int(_now_ist().timestamp())}"


def _invalidate_other_syllabus_caches() -> None:
    try:
        from app.services import miniapp_mock_syllabus as ms
        if hasattr(ms, "invalidate_syllabus_cache"):
            ms.invalidate_syllabus_cache()
    except Exception:
        pass


def create_mock_test_from_parsed(
    owner_id: int,
    parsed: dict[str, Any],
    *,
    is_locked: bool = False,
    price_inr: int = 0,
    price_stars: int = 0,
    allow_pass: bool = False,
    overwrite_existing: bool = True,
    strict_syllabus: bool = False,
) -> dict[str, Any]:
    title = re.sub(r"\s+", " ", str(parsed.get("title") or "").strip())
    if not title:
        raise ValueError("Mock test title cannot be empty.")

    raw_secs = parsed.get("sections") or {}
    sections_clean: dict[str, list[str]] = {}
    for s in NTA_SUBJECTS:
        vals = raw_secs.get(s) or []
        if isinstance(vals, str):
            vals = [x.strip() for x in re.split(r"[\n;]+", vals) if x.strip()]
        sections_clean[s] = [str(x).strip() for x in vals if str(x).strip()]

    if sum(len(v) for v in sections_clean.values()) == 0:
        raise ValueError("Syllabus chapters empty hain — test create nahi kiya gaya. Chapters add karein ya valid syllabus PDF/image/text upload karein.")

    batch = str(parsed.get("batch") or "ELISHA NEET 2027").strip()[:80]
    total_q = max(4, min(300, int(parsed.get("total_questions") or 180)))
    dur_m = max(10, min(360, int(parsed.get("duration_minutes") or 180)))
    p_inr = max(0, int(price_inr or 0))
    p_str = max(0, int(price_stars or 0))
    locked_bool = bool(is_locked) or p_inr > 0 or p_str > 0

    sec_counts = parsed.get("section_counts") or {}
    if not sec_counts or sum(int(sec_counts.get(s, 0) or 0) for s in NTA_SUBJECTS) == 0:
        base = total_q // 4
        rem = total_q % 4
        sec_counts = {s: base + (1 if i < rem else 0) for i, s in enumerate(NTA_SUBJECTS)}

    norm_parsed = {
        "title": title,
        "batch": batch,
        "test_date": str(parsed.get("test_date") or "").strip(),
        "start_time": str(parsed.get("start_time") or "").strip(),
        "total_questions": total_q,
        "max_marks": total_q * 4,
        "duration_minutes": dur_m,
        "section_counts": sec_counts,
        "sections": sections_clean,
        "db_matched_chapters": parsed.get("db_matched_chapters") or {s: [] for s in NTA_SUBJECTS},
        "source_filename": str(parsed.get("source_filename") or ""),
        "parser_engine": str(parsed.get("parser_engine") or "✨ Smart AI"),
    }

    match_info = match_syllabus_in_question_bank(norm_parsed, strict_syllabus=strict_syllabus)
    qids = match_info["question_ids"]

    # If strict_syllabus mode selected fewer than 180 Qs (and >= 4), set accurate test question count & max_marks!
    if strict_syllabus and len(qids) >= 4:
        total_q = len(qids)
        norm_parsed["total_questions"] = total_q
        norm_parsed["max_marks"] = total_q * 4
    max_m = total_q * 4
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_v22_tables(con)
        if not _table_exists(con, "mock_tests"):
            con.execute("""
                CREATE TABLE mock_tests (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    batch TEXT DEFAULT '',
                    badge TEXT DEFAULT 'LIVE',
                    total_questions INTEGER DEFAULT 180,
                    duration_minutes INTEGER DEFAULT 180,
                    max_marks INTEGER DEFAULT 720,
                    question_ids_json TEXT DEFAULT '[]',
                    is_locked INTEGER DEFAULT 0,
                    is_free INTEGER DEFAULT 1,
                    price_inr INTEGER DEFAULT 0,
                    price_stars INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT ''
                )
            """)

        tinfo = _get_table_info(con, "mock_tests")
        cols = {c["name"]: c for c in tinfo}
        id_col_info = cols.get("id") or {"name": "id", "type": "TEXT", "pk": 1}
        id_is_int = "INT" in id_col_info["type"]

        existing_row = con.execute("SELECT * FROM mock_tests WHERE LOWER(TRIM(title))=?", (title.lower(),)).fetchone()

        candidate_vals: dict[str, Any] = {
            "title": title,
            "batch": batch,
            "badge": "LIVE",
            "status": "LIVE",
            "total_questions": total_q,
            "question_count": total_q,
            "duration_minutes": dur_m,
            "duration_min": dur_m,
            "max_marks": max_m,
            "question_ids_json": json.dumps(qids),
            "questions_json": json.dumps(qids),
            "is_locked": 1 if locked_bool else 0,
            "is_free": 0 if locked_bool else 1,
            "price_inr": p_inr,
            "price_stars": p_str,
            "is_active": 1,
            "active": 1,
            "scheduled_at": norm_parsed["test_date"] or now[:10],
            "created_at": now,
            "updated_at": now,
        }

        updated_existing = False
        if existing_row and overwrite_existing:
            test_id = str(existing_row["id"])
            upd_cols = [k for k in candidate_vals if k in cols and k not in ("id", "created_at")]
            set_sql = ", ".join(f"{k}=?" for k in upd_cols)
            con.execute(f"UPDATE mock_tests SET {set_sql} WHERE id=?", [candidate_vals[k] for k in upd_cols] + [existing_row["id"]])
            updated_existing = True
        else:
            ins_cols = [k for k in candidate_vals if k in cols and k != "id"]
            ins_vals = [candidate_vals[k] for k in ins_cols]
            if not id_is_int and "id" in cols:
                base_slug = _slugify_id(title)
                slug = base_slug
                n = 2
                while con.execute("SELECT 1 FROM mock_tests WHERE id=?", (slug,)).fetchone():
                    slug = f"{base_slug}_{n}"
                    n += 1
                ins_cols.insert(0, "id")
                ins_vals.insert(0, slug)
                ph = ",".join("?" for _ in ins_cols)
                con.execute(f"INSERT INTO mock_tests ({', '.join(ins_cols)}) VALUES ({ph})", ins_vals)
                test_id = slug
            else:
                ph = ",".join("?" for _ in ins_cols)
                cur = con.execute(f"INSERT INTO mock_tests ({', '.join(ins_cols)}) VALUES ({ph})", ins_vals)
                test_id = str(cur.lastrowid)

        # Save syllabus into mock_test_syllabus (handle both v19 is_custom column and minimal schema)
        syl_payload = {s: [{"chapter": ch, "sub_branch": "", "count": 0} for ch in sections_clean[s]] for s in NTA_SUBJECTS}
        note_parts = [batch]
        if norm_parsed["test_date"]:
            note_parts.append(f"Date: {norm_parsed['test_date']}")
        note_parts.append(f"{total_q} Qs · Score upto {max_m} (+4/-1/0)")
        summary_note = " · ".join(p for p in note_parts if p)

        syl_cols = {c["name"] for c in _get_table_info(con, "mock_test_syllabus")}
        if "is_custom" in syl_cols:
            con.execute(
                """
                INSERT INTO mock_test_syllabus (test_id, syllabus_type, summary_note, syllabus_json, is_custom, updated_by, updated_at)
                VALUES (?, 'PART_SYLLABUS', ?, ?, 1, ?, ?)
                ON CONFLICT(test_id) DO UPDATE SET
                    syllabus_type=excluded.syllabus_type,
                    summary_note=excluded.summary_note,
                    syllabus_json=excluded.syllabus_json,
                    is_custom=1,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (test_id, summary_note, json.dumps(syl_payload, ensure_ascii=False), int(owner_id), now),
            )
        else:
            con.execute(
                """
                INSERT INTO mock_test_syllabus (test_id, syllabus_type, summary_note, syllabus_json, updated_by, updated_at)
                VALUES (?, 'PART_SYLLABUS', ?, ?, ?, ?)
                ON CONFLICT(test_id) DO UPDATE SET
                    syllabus_type=excluded.syllabus_type,
                    summary_note=excluded.summary_note,
                    syllabus_json=excluded.syllabus_json,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (test_id, summary_note, json.dumps(syl_payload, ensure_ascii=False), int(owner_id), now),
            )

        con.execute(
            """
            INSERT INTO v21_test_access_config (test_id, is_locked, price_inr, price_stars, allow_pass, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(test_id) DO UPDATE SET
                is_locked=excluded.is_locked,
                price_inr=excluded.price_inr,
                price_stars=excluded.price_stars,
                allow_pass=excluded.allow_pass,
                updated_by=excluded.updated_by,
                updated_at=excluded.updated_at
            """,
            (test_id, 1 if locked_bool else 0, p_inr, p_str, 1 if allow_pass else 0, int(owner_id), now),
        )

        con.execute(
            """
            INSERT INTO v22_auto_test_papers (
                test_id, source_filename, parsed_json, question_ids_json,
                matched_count, backfill_count, created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(test_id) DO UPDATE SET
                source_filename=excluded.source_filename,
                parsed_json=excluded.parsed_json,
                question_ids_json=excluded.question_ids_json,
                matched_count=excluded.matched_count,
                backfill_count=excluded.backfill_count,
                created_by=excluded.created_by,
                updated_at=excluded.updated_at
            """,
            (
                test_id,
                norm_parsed["source_filename"][:180],
                json.dumps(norm_parsed, ensure_ascii=False),
                json.dumps(qids),
                int(match_info["total_matched"]),
                int(match_info["total_backfill"]),
                int(owner_id),
                now,
                now,
            ),
        )
        con.commit()
    finally:
        con.close()

    _invalidate_other_syllabus_caches()

    return {
        "ok": True,
        "updated_existing": updated_existing,
        "test_id": test_id,
        "title": title,
        "batch": batch,
        "total_questions": total_q,
        "max_marks": max_m,
        "duration_minutes": dur_m,
        "is_locked": locked_bool,
        "price_inr": p_inr,
        "price_stars": p_str,
        "parser_engine": norm_parsed["parser_engine"],
        "sections": sections_clean,
        "match_stats": {
            "strict_syllabus": strict_syllabus,
            "total_selected": match_info["total_selected"],
            "total_matched": match_info["total_matched"],
            "total_backfill": match_info["total_backfill"],
            "per_subject": match_info["per_subject"],
        },
    }


def delete_mock_test_v22(owner_id: int, test_id: str) -> dict[str, Any]:
    tid = str(test_id or "").strip()
    if not tid:
        raise ValueError("test_id is required.")
    con = db._connect_app()
    try:
        ensure_v22_tables(con)
        if _table_exists(con, "mock_tests"):
            con.execute("DELETE FROM mock_tests WHERE CAST(id AS TEXT)=?", (tid,))
        con.execute("DELETE FROM mock_test_syllabus WHERE test_id=?", (tid,))
        con.execute("DELETE FROM v21_test_access_config WHERE test_id=?", (tid,))
        con.execute("DELETE FROM v22_auto_test_papers WHERE test_id=?", (tid,))
        con.commit()
    finally:
        con.close()
    _invalidate_other_syllabus_caches()
    return {"ok": True, "deleted_test_id": tid}

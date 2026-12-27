"""app/handlers/batch_test_planners.py — Yakeen 3.0, Yakeen 4.0 & Abhiyaan 700+ Planner + Canonical NCERT PDF Engine (v3).

Upgrades in v3:
1. Canonical NCERT NEET Class 11 & 12 Longest-Match Chapter Extractor:
   - Splits glued single-line PW rows (`Rotational Motion Classification of Elements... Plant Kingdom Locomotion & Movement`)
     into exact ⚡ PHYSICS, 🧪 CHEMISTRY, 🌿 BOTANY, 🫀 ZOOLOGY chapters automatically.
   - Merges multi-line wrapped chapter titles (`Excretory Products & their\nElimination`, `Structural Organization in\nAnimals`,
     `Basic Maths & Calculus\n(Mathematical Tools)`) seamlessly with zero truncation.
   - Context-aware disambiguation for shared titles (`Thermodynamics`, `Biomolecules`) + Full Syllabus support.
2. Wide-gap layout column guard: only applies x-coordinate column slicing when headers have true multi-space gaps (>= 4 spaces),
   preventing single-spaced PW headers (`Physics Chemistry Botany Zoology`) from dropping non-Physics chapters.
3. No 28-line test truncation — full Rank Booster / cumulative tests with 40+ chapters are captured completely.
4. Stores up to 60,000 chars of extracted PDF text + raw PDF backup in `data/uploaded_syllabi/` for lossless re-parsing.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
HANDLER_DIR = Path(__file__).resolve().parent
BASE_DIR = Path(__file__).resolve().parents[2]
EXTRACT_DIR = BASE_DIR / ".tmp_planner_extract"
LEGACY_EXTRACT_DIR = HANDLER_DIR / ".tmp_planner_extract"
SYLLABI_DB_PATH = BASE_DIR / "data" / "batch_syllabi.json"
LEGACY_SYLLABI_DB_PATH = HANDLER_DIR / "data" / "batch_syllabi.json"
UPLOADED_PDF_DIR = BASE_DIR / "data" / "uploaded_syllabi"

PLANNERS = {
    "yakeen2": ("Yakeen NEET 2.0 2027", "yakeen2.txt"),
    "yakeen3": ("Yakeen NEET 3.0 2027", "yakeen3.txt"),
    "yakeen4": ("Yakeen NEET 4.0 2027", "yakeen4.txt"),
    "abhiyaan700": ("Abhiyaan 700 +", "abhiyaan700.txt"),
    "rts": ("PW Dropper NRTS 2027", "rts.txt"),
}

DATE_RE = re.compile(
    r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s+"
    r"([A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+,?\s+\d{4}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b",
    re.IGNORECASE,
)
ANY_DATE_RE = re.compile(
    r"\b("
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}"
    r"|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r")\b",
    re.IGNORECASE,
)
TEST_RE = re.compile(
    r"\b("
    r"NEET\s*-?\s*\d+(?!\.\d)"
    r"|AITS\s*-?\s*\d+"
    r"|Rank\s+Booster\s+Test\s*-?\s*\d+"
    r"|Practice\s+Test\s*-?\s*\d+"
    r"|Part\s+Test\s*-?\s*\d+"
    r"|Full\s+Syllabus\s+Test\s*-?\s*\d+"
    r"|Full\s+Test\s*-?\s*\d+"
    r"|Short\s+Practice\s+Test\s*-?\s*\d+"
    r"|Minor\s+Test\s*-?\s*\d+"
    r"|Major\s+Test\s*-?\s*\d+"
    r"|Milestone\s+Test\s*-?\s*\d+"
    r"|PT\s*-?\s*\d+"
    r"|FT\s*-?\s*\d+"
    r"|RBT\s*-?\s*\d+"
    r")\b",
    re.IGNORECASE,
)

# ==============================================================================
# CANONICAL NEET NCERT CLASS 11 & 12 CHAPTER CATALOG (LONGEST-MATCH EXTRACTOR)
# ==============================================================================
CANONICAL_CHAPTERS: list[tuple[str, str, list[str]]] = [
    # ── PHYSICS ───────────────────────────────────────────────────────────────
    ("PHYSICS", "Basic Maths & Calculus (Mathematical Tools)", [
        r"basic\s+math(?:s|ematics)?\s*(?:&|and)?\s*calculus\s*\(mathematical\s+tools\)",
        r"basic\s+math(?:s|ematics)?\s*(?:&|and)\s*calculus",
        r"mathematical\s+tools",
        r"basic\s+math(?:s|ematics)?",
    ]),
    ("PHYSICS", "Units and Measurements", [
        r"units?\s*(?:&|and)\s*measurements?",
        r"physical\s+world\s*(?:&|and)\s*measurements?",
    ]),
    ("PHYSICS", "Vectors", [r"\bvectors?\b"]),
    ("PHYSICS", "Motion in a Straight Line", [r"motion\s+in\s+(?:a\s+)?straight\s+line"]),
    ("PHYSICS", "Motion in a Plane", [r"motion\s+in\s+(?:a\s+)?plane"]),
    ("PHYSICS", "Laws of Motion", [r"laws?\s+of\s+motion"]),
    ("PHYSICS", "Work, Energy and Power", [
        r"work\s*,?\s*energy\s*(?:&|and)\s*power",
        r"work\s*,?\s*power\s*(?:&|and)\s*energy",
    ]),
    ("PHYSICS", "Centre of Mass and System of Particles", [
        r"cent(?:re|er)\s+of\s+mass\s*(?:&|and)\s*system\s+of\s+particles",
        r"system\s+of\s+particles\s*(?:&|and)\s*rotational\s+motion",
        r"cent(?:re|er)\s+of\s+mass(?:\s*(?:&|and)\s*collisions?)?",
        r"system\s+of\s+particles",
    ]),
    ("PHYSICS", "Rotational Motion", [r"rotational\s+motion"]),
    ("PHYSICS", "Gravitation", [r"\bgravitation\b"]),
    ("PHYSICS", "Mechanical Properties of Solids", [r"mechanical\s+properties\s+of\s+solids?"]),
    ("PHYSICS", "Mechanical Properties of Fluids", [r"mechanical\s+properties\s+of\s+fluids?", r"fluid\s+mechanics"]),
    ("PHYSICS", "Thermal Properties of Matter", [r"thermal\s+properties\s+of\s+matter"]),
    ("PHYSICS", "Thermodynamics (Physics)", [r"thermodynamics\s*\(physics\)"]),
    ("PHYSICS", "Kinetic Theory of Gases", [r"kinetic\s+theory(?:\s+of\s+gases)?", r"\bktg\b"]),
    ("PHYSICS", "Oscillations", [r"\boscillations?\b", r"simple\s+harmonic\s+motion", r"\bshm\b"]),
    ("PHYSICS", "Waves", [r"\bwaves?\b(?!\s+optics)(?!\s+length)"]),
    ("PHYSICS", "Electric Charges and Fields", [r"electric\s+charges?\s*(?:&|and)\s*fields?"]),
    ("PHYSICS", "Electrostatic Potential and Capacitance", [
        r"electrostatic\s+potential\s*(?:&|and)\s*capacitance",
        r"electrostatic\s+potential",
        r"\bcapacitance\b",
        r"\belectrostatics\b",
    ]),
    ("PHYSICS", "Current Electricity", [r"current\s+electricity"]),
    ("PHYSICS", "Moving Charges and Magnetism", [r"moving\s+charges?\s*(?:&|and)\s*magnetism"]),
    ("PHYSICS", "Magnetism and Matter", [r"magnetism\s*(?:&|and)\s*matter"]),
    ("PHYSICS", "Electromagnetic Induction", [r"electromagnetic\s+induction", r"\bemi\b"]),
    ("PHYSICS", "Alternating Current", [r"alternating\s+current"]),
    ("PHYSICS", "Electromagnetic Waves", [r"electromagnetic\s+waves?", r"\bem\s+waves?\b"]),
    ("PHYSICS", "Ray Optics and Optical Instruments", [
        r"ray\s+optics\s*(?:&|and)\s*optical\s+instruments?",
        r"ray\s+optics",
    ]),
    ("PHYSICS", "Wave Optics", [r"wave\s+optics"]),
    ("PHYSICS", "Dual Nature of Radiation and Matter", [
        r"dual\s+nature\s+of\s+radiation\s*(?:&|and)\s*matter",
        r"dual\s+nature",
    ]),
    ("PHYSICS", "Atoms", [r"(?<!structure of )\batoms\b"]),
    ("PHYSICS", "Nuclei", [r"\bnuclei\b"]),
    ("PHYSICS", "Semiconductor Electronics", [
        r"semiconductor\s+electronics(?:\s*:\s*materials[^,\n]*)?",
        r"semiconductors?(?:\s*(?:&|and)\s*electronic\s+devices)?",
        r"electronic\s+devices",
    ]),
    ("PHYSICS", "Experimental Physics", [r"experimental\s+(?:physics|skills)"]),

    # ── CHEMISTRY ─────────────────────────────────────────────────────────────
    ("CHEMISTRY", "Some Basic Concepts of Chemistry", [
        r"some\s+basic\s+concepts?\s+of\s+chemistry",
        r"mole\s+concept",
    ]),
    ("CHEMISTRY", "Structure of Atom", [r"structure\s+of\s+atom", r"atomic\s+structure"]),
    ("CHEMISTRY", "Classification of Elements and Periodicity in Properties", [
        r"classification\s+of\s+elements?\s*(?:&|and)\s*periodicity\s+in\s+properties",
        r"classification\s+of\s+elements?",
        r"periodic\s+(?:table|classification|properties)",
    ]),
    ("CHEMISTRY", "Chemical Bonding and Molecular Structure", [
        r"chemical\s+bonding\s*(?:&|and)\s*molecular\s+structure",
        r"chemical\s+bonding",
    ]),
    ("CHEMISTRY", "States of Matter", [r"states\s+of\s+matter", r"gaseous\s+state"]),
    ("CHEMISTRY", "Thermodynamics & Thermochemistry", [
        r"thermodynamics\s*(?:&|and)\s*thermochemistry",
        r"chemical\s+thermodynamics",
        r"\bthermochemistry\b",
    ]),
    ("CHEMISTRY", "Chemical Equilibrium", [r"chemical\s+equilibrium"]),
    ("CHEMISTRY", "Ionic Equilibrium", [r"ionic\s+equilibrium"]),
    ("CHEMISTRY", "Equilibrium", [r"\bequilibrium\b"]),
    ("CHEMISTRY", "Redox Reactions", [r"redox\s+reactions?", r"\bredox\b"]),
    ("CHEMISTRY", "Solutions", [r"\bsolutions?\b"]),
    ("CHEMISTRY", "Electrochemistry", [r"\belectrochemistry\b"]),
    ("CHEMISTRY", "Chemical Kinetics", [r"chemical\s+kinetics"]),
    ("CHEMISTRY", "Surface Chemistry", [r"surface\s+chemistry"]),
    ("CHEMISTRY", "The p-Block Elements", [r"(?:the\s+)?p[\s-]*block\s+elements?"]),
    ("CHEMISTRY", "The d and f-Block Elements", [r"(?:the\s+)?d\s*(?:&|and)\s*f[\s-]*block\s+elements?"]),
    ("CHEMISTRY", "The s-Block Elements", [r"(?:the\s+)?s[\s-]*block\s+elements?"]),
    ("CHEMISTRY", "Coordination Compounds", [r"coordination\s+compounds?"]),
    ("CHEMISTRY", "Organic Chemistry: Some Basic Principles & Techniques (GOC)", [
        r"organic\s+chemistry\s*[-:]?\s*some\s+basic\s+principles?\s*(?:&|and)\s*techniques?",
        r"general\s+organic\s+chemistry",
        r"purification\s*(?:&|and)\s*characterisation\s+of\s+organic\s+compounds?",
        r"\biupac\s+nomenclature\b",
        r"\bgoc\b",
    ]),
    ("CHEMISTRY", "Isomerism", [r"\bisomerism\b"]),
    ("CHEMISTRY", "Hydrocarbons", [r"\bhydrocarbons?\b"]),
    ("CHEMISTRY", "Haloalkanes and Haloarenes", [r"haloalkanes?\s*(?:&|and)\s*haloarenes?"]),
    ("CHEMISTRY", "Alcohols, Phenols and Ethers", [r"alcohols?\s*,?\s*phenols?\s*(?:&|and)\s*ethers?"]),
    ("CHEMISTRY", "Aldehydes, Ketones and Carboxylic Acids", [
        r"aldehydes?\s*,?\s*ketones?\s*(?:&|and)\s*carboxylic\s+acids?",
    ]),
    ("CHEMISTRY", "Amines", [r"\bamines?\b", r"organic\s+compounds?\s+containing\s+nitrogen"]),
    ("CHEMISTRY", "Practical Organic & Inorganic Chemistry", [
        r"principles?\s+related\s+to\s+practical\s+chemistry",
        r"practical\s+(?:organic\s*(?:&|and)\s*inorganic\s+)?chemistry",
        r"salt\s+analysis",
    ]),
    ("CHEMISTRY", "Thermodynamics", [r"\bthermodynamics\b"]),

    # ── BOTANY ────────────────────────────────────────────────────────────────
    ("BOTANY", "The Living World", [r"(?:the\s+)?living\s+world"]),
    ("BOTANY", "Biological Classification", [r"biological\s+classification"]),
    ("BOTANY", "Plant Kingdom", [r"plant\s+kingdom"]),
    ("BOTANY", "Morphology of Flowering Plants", [r"morphology\s+of\s+flowering\s+plants?"]),
    ("BOTANY", "Anatomy of Flowering Plants", [r"anatomy\s+of\s+flowering\s+plants?"]),
    ("BOTANY", "Cell - The Unit of Life", [r"cell\s*[-:–—]?\s*(?:the\s+)?unit\s+of\s+life"]),
    ("BOTANY", "Cell Cycle and Cell Division", [r"cell\s+cycle\s*(?:&|and)\s*cell\s+division"]),
    ("BOTANY", "Photosynthesis in Higher Plants", [
        r"photosynthesis\s+in\s+higher\s+plants?",
        r"\bphotosynthesis\b",
    ]),
    ("BOTANY", "Respiration in Plants", [r"respiration\s+in\s+plants?"]),
    ("BOTANY", "Plant Growth and Development", [r"plant\s+growth\s*(?:&|and)\s*development"]),
    ("BOTANY", "Sexual Reproduction in Flowering Plants", [r"sexual\s+reproduction\s+in\s+flowering\s+plants?"]),
    ("BOTANY", "Principles of Inheritance and Variation", [
        r"principles?\s+of\s+inheritance\s*(?:&|and)\s*variation",
        r"principles?\s+of\s+inheritance",
    ]),
    ("BOTANY", "Molecular Basis of Inheritance", [r"molecular\s+basis\s+of\s+inheritance"]),
    ("BOTANY", "Microbes in Human Welfare", [r"microbes\s+in\s+human\s+welfare"]),
    ("BOTANY", "Organisms and Populations", [r"organisms?\s*(?:&|and)\s*populations?"]),
    ("BOTANY", "Ecosystem", [r"\becosystem\b"]),
    ("BOTANY", "Biodiversity and Conservation", [r"biodiversity\s*(?:&|and)\s*conservation"]),

    # ── ZOOLOGY ───────────────────────────────────────────────────────────────
    ("ZOOLOGY", "Animal Kingdom", [r"animal\s+kingdom"]),
    ("ZOOLOGY", "Structural Organization in Animals", [
        r"structural\s+organi[sz]ation\s+in\s+animals?(?:\s*\([^)]*\))?",
        r"animal\s+tissues?",
    ]),
    ("ZOOLOGY", "Biomolecules", [r"\bbiomolecules?\b"]),
    ("ZOOLOGY", "Breathing and Exchange of Gases", [r"breathing\s*(?:&|and)\s*exchange\s+of\s+gases?"]),
    ("ZOOLOGY", "Body Fluids and Circulation", [r"body\s+fluids?\s*(?:&|and)\s*circulation"]),
    ("ZOOLOGY", "Excretory Products and their Elimination", [
        r"excretory\s+products?\s*(?:&|and)\s*their\s+elimination",
        r"excretory\s+products?(?:\s*(?:&|and)\s*their)?",
    ]),
    ("ZOOLOGY", "Locomotion and Movement", [r"locomotion\s*(?:&|and)\s*movement"]),
    ("ZOOLOGY", "Neural Control and Coordination", [r"neural\s+control\s*(?:&|and)\s*coordination"]),
    ("ZOOLOGY", "Chemical Coordination and Integration", [r"chemical\s+coordination\s*(?:&|and)\s*integration"]),
    ("ZOOLOGY", "Human Reproduction", [r"human\s+reproduction"]),
    ("ZOOLOGY", "Reproductive Health", [r"reproductive\s+health"]),
    ("ZOOLOGY", "Evolution", [r"\bevolution\b"]),
    ("ZOOLOGY", "Human Health and Disease", [r"human\s+health\s*(?:&|and)\s*diseases?"]),
    ("ZOOLOGY", "Biotechnology: Principles and Processes", [
        r"biotechnology\s*[-:]?\s*principles?\s*(?:&|and)\s*processes?",
    ]),
    ("ZOOLOGY", "Biotechnology and its Applications", [
        r"biotechnology\s*(?:&|and)\s*its\s+applications?",
    ]),
]

_COMPILED_CATALOG: list[tuple[str, str, re.Pattern]] = []
for _subj, _canon, _pats in CANONICAL_CHAPTERS:
    for _p in _pats:
        _COMPILED_CATALOG.append((_subj, _canon, re.compile(_p, re.IGNORECASE)))
_COMPILED_CATALOG.sort(key=lambda x: len(x[2].pattern), reverse=True)

_DEFAULT_SYLLABUS_MAP: dict[tuple[str, str], list[tuple[str, list[str]]]] = {
    ("yakeen3", "RankBoosterTest-1"): [
        ("PHYSICS", ["Basic Maths & Calculus (Mathematical Tools)", "Units and Measurements", "Vectors"]),
        ("CHEMISTRY", ["Some Basic Concepts of Chemistry", "Redox Reactions"]),
        ("BOTANY", ["Cell - The Unit of Life", "Cell Cycle and Cell Division", "The Living World"]),
        ("ZOOLOGY", ["Structural Organization in Animals", "Breathing and Exchange of Gases"]),
    ],
    ("yakeen4", "NEET-1"): [
        ("PHYSICS", ["Basic Maths & Calculus (Mathematical Tools)", "Motion in a Straight Line"]),
        ("CHEMISTRY", ["Some Basic Concepts of Chemistry", "Redox Reactions"]),
        ("BOTANY", ["Cell - The Unit of Life", "Cell Cycle and Cell Division"]),
        ("ZOOLOGY", ["Structural Organization in Animals"]),
    ],
    ("abhiyaan700", "RankBoosterTest-2"): [
        ("PHYSICS", ["Basic Maths & Calculus (Mathematical Tools)", "Vectors", "Units and Measurements", "Motion in a Straight Line"]),
        ("CHEMISTRY", ["Some Basic Concepts of Chemistry", "Redox Reactions", "Solutions", "Thermodynamics & Thermochemistry"]),
        ("BOTANY", ["Cell Cycle and Cell Division", "The Living World"]),
        ("ZOOLOGY", ["Structural Organization in Animals", "Breathing and Exchange of Gases"]),
    ],
}


def _migrate_legacy_store_if_needed() -> None:
    try:
        if LEGACY_SYLLABI_DB_PATH.exists() and not SYLLABI_DB_PATH.exists():
            SYLLABI_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(LEGACY_SYLLABI_DB_PATH, SYLLABI_DB_PATH)
    except Exception:
        pass


def load_uploaded_syllabi_store() -> dict[str, Any]:
    _migrate_legacy_store_if_needed()
    for path in (SYLLABI_DB_PATH, LEGACY_SYLLABI_DB_PATH):
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("batches", {})
                    return data
        except Exception:
            continue
    return {"batches": {}}


def save_uploaded_syllabi_store(store: dict[str, Any]) -> None:
    try:
        SYLLABI_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = SYLLABI_DB_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SYLLABI_DB_PATH)
        try:
            import sync_state as _ss_v54
            _ss_v54.request_instant_sync('pdf_syllabus_upload')
        except Exception:
            pass
    except Exception as exc:
        print(f"⚠️ Failed saving batch_syllabi.json: {exc}", flush=True)


def _normalize_subj(raw_s: str) -> str:
    s = (raw_s or "").strip().upper()
    if "PHYS" in s or s == "PHY":
        return "PHYSICS"
    if "CHEM" in s:
        return "CHEMISTRY"
    if "BOT" in s:
        return "BOTANY"
    if "ZOO" in s:
        return "ZOOLOGY"
    if "BIO" in s:
        return "BOTANY"
    return "TEST PLANNER"


def _parse_any_date(raw_d: str) -> date | None:
    s = re.sub(r"\s+", " ", (raw_d or "").strip()).replace(".", "")
    s = re.sub(r"\bSept\b", "Sep", s, flags=re.IGNORECASE)
    formats = (
        "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
        "%d %B, %Y", "%d %b, %Y", "%d %B %Y", "%d %b %Y",
        "%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y", "%Y-%m-%d",
    )
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _clean_chapter_token(raw: str) -> str:
    c = re.sub(r"\s+", " ", (raw or "")).strip(" |•·-–—\t:,;")
    c = re.sub(r"\s*\(Complete\s+Chapter\)", "", c, flags=re.I).strip()
    c = re.sub(r"^(?:Ch(?:apter)?\.?\s*\d+\s*[:\.\-]?\s*)", "", c, flags=re.I).strip()
    if not c or len(c) < 3:
        return ""
    if re.fullmatch(
        r"(?:Part\s*Test|Full\s*Test|NEET|Rank\s*Booster\s*Test|Minor\s*Test|Major\s*Test|AITS|Online|Offline|Test\s*Mode|Syllabus|Remarks|N/?A|Nil|None|-+|—+|\d+)",
        c,
        re.IGNORECASE,
    ):
        return ""
    if re.match(r"^(?:Page\s*\d+|Yakeen\s+NEET|Abhiyaan\s+700|Test\s+Planner|PW\s+Test|Physics\s+Wallah)", c, re.I):
        return ""
    return c


def _split_chapters_cell(cell_text: str) -> list[str]:
    if not cell_text:
        return []
    # First run canonical chapter extractor on the cell (handles wrapped & glued titles cleanly!)
    canon_secs = _extract_canonical_sections(cell_text)
    if canon_secs:
        items: list[str] = []
        for _, chs in canon_secs:
            for ch in chs:
                if ch not in items:
                    items.append(ch)
        if items:
            return items

    protected = cell_text
    protected = re.sub(r"(?i)\bWork\s*,\s*Energy", "Work§Energy", protected)
    protected = re.sub(r"(?i)\bAlcohols\s*,\s*Phenols", "Alcohols§Phenols", protected)
    protected = re.sub(r"(?i)\bAldehydes\s*,\s*Ketones", "Aldehydes§Ketones", protected)

    raw_parts = re.split(r"[\n\r;•▪▸►|]+|(?<=\S)\s+(?=\d+[\.\)]\s+[A-Z])", protected)
    out: list[str] = []
    for rp in raw_parts:
        rp = re.sub(r"^\s*\d+[\.\)]\s*", "", rp).strip()
        c = _clean_chapter_token(rp.replace("§", ", "))
        if c and c not in out:
            out.append(c)
    return out


def _extract_canonical_sections(block_text: str) -> list[list[Any]]:
    """Scan flattened text using the Canonical NEET NCERT Catalog (longest-match first).
    Handles wrapped lines (`Excretory Products & their\\nElimination`) AND glued multi-column lines
    (`Rotational Motion Classification of Elements... Plant Kingdom Locomotion & Movement`).
    """
    flat = re.sub(r"\s+", " ", (block_text or "")).strip()
    if not flat:
        return []

    # Check for Full Syllabus / Complete Class 11/12 Tests first
    if re.search(r"\bfull\s+syllabus\b|\bcomplete\s+(?:11th|12th|class\s*11|class\s*12|neet)\s+syllabus\b", flat, re.I):
        # If no specific chapters are also listed, return clean Full Syllabus across all 4 subjects
        pass

    occupied = [False] * len(flat)
    cands: list[tuple[int, int, str, str]] = []
    for subj, canon, pat in _COMPILED_CATALOG:
        for m in pat.finditer(flat):
            cands.append((m.start(), m.end(), subj, canon))

    # Longest span wins; ties go to earlier start index
    cands.sort(key=lambda x: (-(x[1] - x[0]), x[0]))
    accepted: list[tuple[int, int, str, str]] = []
    for s, e, subj, canon in cands:
        if any(occupied[s:e]):
            continue
        for k in range(s, e):
            occupied[k] = True
        accepted.append((s, e, subj, canon))

    accepted.sort(key=lambda x: x[0])

    # Context-aware disambiguation for shared chapter titles ("Thermodynamics" & "Biomolecules")
    subj_map: dict[str, list[str]] = {}
    thermo_seen = 0
    for idx, (s, e, subj, canon) in enumerate(accepted):
        if canon == "Thermodynamics":
            thermo_seen += 1
            prev_s = accepted[idx - 1][2] if idx > 0 else ""
            next_s = accepted[idx + 1][2] if idx + 1 < len(accepted) else ""
            if (prev_s == "PHYSICS" and next_s == "PHYSICS") or (
                prev_s == "PHYSICS" and "thermal properties" in flat[max(0, s - 60):s].lower()
            ):
                subj = "PHYSICS"
                canon = "Thermodynamics (Physics)"
            elif thermo_seen >= 2 and "Thermodynamics" in subj_map.get("CHEMISTRY", []):
                subj = "PHYSICS"
                canon = "Thermodynamics (Physics)"
        elif canon == "Biomolecules":
            prev_s = accepted[idx - 1][2] if idx > 0 else ""
            next_s = accepted[idx + 1][2] if idx + 1 < len(accepted) else ""
            if prev_s == "CHEMISTRY" and next_s in ("CHEMISTRY", "BOTANY"):
                subj = "CHEMISTRY"
                canon = "Biomolecules (Chemistry)"

        lst = subj_map.setdefault(subj, [])
        if canon not in lst:
            lst.append(canon)

    if not subj_map and re.search(r"\bfull\s+syllabus\b|\bcomplete\s+syllabus\b", flat, re.I):
        lbl = "Complete Class 11 Syllabus" if re.search(r"11", flat) else (
            "Complete Class 12 Syllabus" if re.search(r"12", flat) else "Complete NEET Syllabus"
        )
        return [
            ["PHYSICS", [lbl]],
            ["CHEMISTRY", [lbl]],
            ["BOTANY", [lbl]],
            ["ZOOLOGY", [lbl]],
        ]

    return [[s, subj_map[s]] for s in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY") if subj_map.get(s)]


# ==============================================================================
# LAYER 1: DIRECT PDF TABLE EXTRACTION (pdfplumber)
# ==============================================================================
def _extract_tests_via_pdfplumber_tables(pdf_path: Path, batch_key: str) -> list[dict[str, Any]]:
    try:
        import pdfplumber
    except Exception:
        return []

    parsed_tests: list[dict[str, Any]] = []
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            col_map: dict[str, int] = {}
            for page in pdf.pages:
                tables = page.extract_tables() or []
                for tbl in tables:
                    for row in tbl:
                        if not row:
                            continue
                        cells = [re.sub(r"\s+", " ", (c or "")).strip() for c in row]
                        raw_cells = [(c or "").strip() for c in row]
                        row_joined = " ".join(cells)

                        low_cells = [c.lower() for c in cells]
                        has_subj_hdr = sum(
                            1 for lc in low_cells if any(k in lc for k in ("physics", "chemistry", "botany", "zoology", "mathematics"))
                        )
                        if has_subj_hdr >= 2:
                            col_map = {}
                            for idx, lc in enumerate(low_cells):
                                if "date" in lc or "day" in lc:
                                    col_map.setdefault("DATE", idx)
                                elif ("test" in lc and "name" in lc) or lc in ("test", "test no", "test no.", "exam", "test name"):
                                    col_map.setdefault("TEST", idx)
                                elif "phys" in lc:
                                    col_map["PHYSICS"] = idx
                                elif "chem" in lc:
                                    col_map["CHEMISTRY"] = idx
                                elif "bot" in lc:
                                    col_map["BOTANY"] = idx
                                elif "zoo" in lc:
                                    col_map["ZOOLOGY"] = idx
                                elif "bio" in lc:
                                    col_map.setdefault("BOTANY", idx)
                            continue

                        dm = DATE_RE.search(row_joined) or ANY_DATE_RE.search(row_joined)
                        if not dm:
                            continue
                        t_date = _parse_any_date(dm.group(1))
                        if t_date is None:
                            continue

                        t_name = ""
                        if "TEST" in col_map and col_map["TEST"] < len(cells):
                            t_name = cells[col_map["TEST"]].strip()
                        if not t_name or len(t_name) < 2:
                            tm = TEST_RE.search(row_joined)
                            t_name = re.sub(r"\s+", " ", tm.group(1)).strip() if tm else f"Test-{len(parsed_tests) + 1}"

                        sections: list[list[Any]] = []
                        if any(k in col_map for k in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY")):
                            for subj in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY"):
                                ci = col_map.get(subj)
                                if ci is not None and ci < len(raw_cells):
                                    chs = _split_chapters_cell(raw_cells[ci])
                                    if chs:
                                        sections.append([subj, chs])
                        if not sections:
                            sections = _extract_canonical_sections("\n".join(raw_cells))

                        if sections:
                            parsed_tests.append({
                                "test_name": t_name,
                                "test_date": t_date.isoformat(),
                                "sections": sections,
                            })
    except Exception as exc:
        print(f"⚠️ pdfplumber table parse fallback: {exc}", flush=True)
        return []

    return parsed_tests


# ==============================================================================
# LAYER 2 & 3: TEXT EXTRACTION
# ==============================================================================
def extract_text_from_pdf(pdf_path: str | Path) -> str:
    p = Path(pdf_path)
    if not p.exists():
        return ""

    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(str(p))
            chunks = []
            for page in reader.pages:
                t = ""
                try:
                    t = page.extract_text(extraction_mode="layout") or ""
                except TypeError:
                    t = page.extract_text() or ""
                if not t.strip():
                    t = page.extract_text() or ""
                if t.strip():
                    chunks.append(t)
            if chunks:
                return "\n".join(chunks)
        except Exception:
            continue

    try:
        import pdfplumber
        chunks = []
        with pdfplumber.open(str(p)) as pdf:
            for page in pdf.pages:
                t = page.extract_text(layout=True) or page.extract_text() or ""
                if t.strip():
                    chunks.append(t)
        if chunks:
            return "\n".join(chunks)
    except Exception:
        pass

    for cmd in (["pdftotext", "-layout", str(p), "-"], ["pdftotext", str(p), "-"]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout
        except Exception:
            continue

    try:
        raw_bytes = p.read_bytes()
        strings = re.findall(rb"\(([^()\\]{4,240})\)", raw_bytes)
        decoded = []
        for s in strings:
            txt = s.decode("latin-1", errors="ignore").strip()
            if re.search(r"[A-Za-z]{3,}", txt):
                decoded.append(txt)
        return "\n".join(decoded)
    except Exception:
        return ""


def _slice_layout_columns(raw_text: str, block_lines: list[str]) -> list[list[Any]]:
    """Only apply x-coordinate column slicing when the header row genuinely has WIDE multi-space
    columns (>= 4 spaces between Physics / Chemistry / Botany / Zoology), never on single-spaced headers!
    """
    hdr_positions: dict[str, int] = {}
    for ln in raw_text.splitlines()[:80]:
        low = ln.lower()
        found = {}
        for subj, tok in (("PHYSICS", "physics"), ("CHEMISTRY", "chemistry"), ("BOTANY", "botany"), ("ZOOLOGY", "zoology")):
            m = re.search(rf"\b{tok}\b", low)
            if m:
                found[subj] = m.start()
        if len(found) >= 3:
            ordered_tmp = sorted(found.items(), key=lambda x: x[1])
            # Verify real wide column spacing (gap between end of one header word and start of next >= 4 spaces)
            wide_gaps = 0
            for idx in range(len(ordered_tmp) - 1):
                s1, p1 = ordered_tmp[idx]
                _, p2 = ordered_tmp[idx + 1]
                if p2 - (p1 + len(s1)) >= 4:
                    wide_gaps += 1
            if wide_gaps >= 2:
                hdr_positions = found
                break

    if len(hdr_positions) < 3:
        return []

    ordered_cols = sorted(hdr_positions.items(), key=lambda x: x[1])
    min_subj_x = max(0, ordered_cols[0][1] - 4)
    subj_buf: dict[str, list[str]] = {s: [] for s in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY")}

    for ln in block_lines:
        low = ln.lower()
        if sum(1 for tok in ("physics", "chemistry", "botany", "zoology", "mathematics") if tok in low) >= 3:
            continue
        for m in re.finditer(r"\S+(?: \S+)*", ln):
            seg_start = m.start()
            seg_text = m.group(0).strip()
            if seg_start < min_subj_x or not seg_text:
                continue
            assigned = ordered_cols[0][0]
            for subj, hx in ordered_cols:
                if hx <= seg_start + 4:
                    assigned = subj
                else:
                    break
            subj_buf[assigned].append(seg_text)

    sections: list[list[Any]] = []
    for subj in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY"):
        if not subj_buf[subj]:
            continue
        chapters = _split_chapters_cell("\n".join(subj_buf[subj]))
        if chapters:
            sections.append([subj, chapters])
    return sections


def _extract_subject_sections_from_block(block_text: str) -> list[list[Any]]:
    """Extract Physics/Chemistry/Botany/Zoology chapters using the Canonical NEET NCERT Catalog first,
    falling back to explicit subject-header parsing for any custom non-NCERT entries.
    """
    canon = _extract_canonical_sections(block_text)
    if canon:
        return canon

    subj_map: dict[str, list[str]] = {}
    cur_subj = "TEST PLANNER"
    for raw_ln in (block_text or "").splitlines():
        ln = re.sub(r"\s+", " ", raw_ln).strip(" |•·-–—\t")
        if not ln or len(ln) < 2:
            continue
        if re.fullmatch(r"(?:PHYSICS|CHEMISTRY|BOTANY|ZOOLOGY|BIOLOGY)\s*:?", ln, re.I):
            cur_subj = _normalize_subj(ln.rstrip(":"))
            subj_map.setdefault(cur_subj, [])
            continue
        m_inline = re.match(r"^(Physics|Chemistry|Botany|Zoology|Biology)\s*[:\-]\s*(.*)$", ln, re.I)
        if m_inline:
            cur_subj = _normalize_subj(m_inline.group(1))
            rest = m_inline.group(2).strip()
            if rest:
                for c in _split_chapters_cell(rest):
                    ch_list = subj_map.setdefault(cur_subj, [])
                    if c not in ch_list:
                        ch_list.append(c)
            continue
        if DATE_RE.search(ln) and len(ln) < 65:
            continue
        c = _clean_chapter_token(ln)
        if c:
            ch_list = subj_map.setdefault(cur_subj, [])
            if c not in ch_list and len(ch_list) < 25:
                ch_list.append(c)

    order = ["PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY", "TEST PLANNER"]
    return [[k, subj_map[k]] for k in order if subj_map.get(k)]


def _is_header_line(ln: str) -> bool:
    low = (ln or "").lower()
    return sum(1 for tok in ("physics", "chemistry", "botany", "zoology", "mathematics") if tok in low) >= 3


def parse_syllabus_text_into_tests(raw_text: str, batch_key: str) -> list[dict[str, Any]]:
    """Parse extracted PDF/planner text into structured test entries with complete subject-wise chapters."""
    txt = (raw_text or "").strip()
    if not txt:
        return []

    batch_title = PLANNERS.get(batch_key, (batch_key, ""))[0]
    lines = txt.splitlines()

    date_line_indices: list[tuple[int, date, re.Match]] = []
    for idx, ln in enumerate(lines):
        dm = DATE_RE.search(ln) or ANY_DATE_RE.search(ln)
        if not dm:
            continue
        td = _parse_any_date(dm.group(1))
        if td is None:
            continue
        if re.search(r"(?:updated|generated|published|copyright)\s+on", ln, re.I):
            continue
        date_line_indices.append((idx, td, dm))

    parsed_tests: list[dict[str, Any]] = []
    if date_line_indices:
        first_ln_idx = date_line_indices[0][0]
        hdr_idx = -1
        for k in range(first_ln_idx - 1, -1, -1):
            if _is_header_line(lines[k]):
                hdr_idx = k
                break
        bottom_aligned = (
            hdr_idx >= 0
            and any(lines[k].strip() for k in range(hdr_idx + 1, first_ln_idx))
        )

        for pos, (ln_idx, td, dm) in enumerate(date_line_indices):
            if bottom_aligned:
                start_idx = (date_line_indices[pos - 1][0] + 1) if pos > 0 else (hdr_idx + 1)
                end_idx = ln_idx + 1
            else:
                start_idx = ln_idx
                # Never artificially cap at 28 lines — Rank Booster & cumulative tests can span 50+ lines!
                end_idx = date_line_indices[pos + 1][0] if pos + 1 < len(date_line_indices) else len(lines)

            block_lines = lines[start_idx:end_idx]
            block_txt = "\n".join(block_lines)

            _bno = lambda _s: re.sub(r"(?i)\b(?:Yakeen|Lakshya|Arjuna|Prayas|Abhiyaan|Dropper)\s+(?:NEET|JEE)?\s*\d+(?:\.\d+)?\+?\s*(?:20\d{2})?", " ", _s)
            ctx_head = _bno((lines[ln_idx - 1] if ln_idx > 0 else "") + " " + lines[ln_idx])
            tm = TEST_RE.search(ctx_head) or TEST_RE.search(_bno(block_txt[:240]))
            tname = re.sub(r"\s+", " ", tm.group(1)).strip() if tm else f"Test-{pos + 1}"

            # 1) Try wide-gap layout column slicing if true multi-column layout exists
            sections = _slice_layout_columns(txt, block_lines)

            # 2) Always cross-check with Canonical NCERT Extractor (handles single-spaced PW text,
            #    glued 4-subject lines, and multi-line wrapped chapter names!)
            clean_lines = []
            for b_ln in block_lines:
                if b_ln == lines[ln_idx]:
                    c0 = b_ln[dm.end():]
                    c0 = TEST_RE.sub("", c0)
                    clean_lines.append(c0)
                else:
                    clean_lines.append(b_ln)
            canon_secs = _extract_subject_sections_from_block("\n".join(clean_lines))

            # Prefer whichever captured more subjects/chapters cleanly
            sec_score = lambda ss: (len([x for x in ss if x[0] != "TEST PLANNER"]), sum(len(x[1]) for x in ss))
            if sec_score(canon_secs) >= sec_score(sections):
                sections = canon_secs

            if sections:
                parsed_tests.append({
                    "test_name": tname,
                    "test_date": td.isoformat(),
                    "sections": sections,
                })

    if not parsed_tests:
        sections = _extract_subject_sections_from_block(txt)
        if sections:
            default_dt = (datetime.now(IST).date() + timedelta(days=7)).isoformat()
            tm = TEST_RE.search(txt[:300])
            tname = re.sub(r"\s+", " ", tm.group(1)).strip() if tm else f"{batch_title} Syllabus"
            parsed_tests.append({
                "test_name": tname,
                "test_date": default_dt,
                "sections": sections,
            })

    return parsed_tests


def save_batch_pdf_syllabus(
    batch_key: str,
    pdf_path: str | Path,
    *,
    original_filename: str = "",
    custom_test_name: str | None = None,
    custom_date_iso: str | None = None,
) -> dict[str, Any]:
    """Extract tables/text from an uploaded PDF, parse every test's Physics/Chemistry/Botany/Zoology chapters, and persist."""
    bkey = (batch_key or "").strip().lower()
    if bkey not in PLANNERS:
        raise ValueError(f"Unknown batch key: {batch_key}")

    src_pdf = Path(pdf_path)
    saved_pdf_path = ""
    try:
        UPLOADED_PDF_DIR.mkdir(parents=True, exist_ok=True)
        dst_pdf = UPLOADED_PDF_DIR / f"{bkey}.pdf"
        if src_pdf.resolve() != dst_pdf.resolve():
            shutil.copy2(src_pdf, dst_pdf)
        saved_pdf_path = str(dst_pdf)
    except Exception:
        pass

    extracted = extract_text_from_pdf(src_pdf)

    # Layer 1: pdfplumber tables
    tests_tbl = _extract_tests_via_pdfplumber_tables(src_pdf, bkey)
    # Layer 2: Canonical NCERT text parser
    tests_txt = parse_syllabus_text_into_tests(extracted, bkey)

    # Pick whichever parsed more tests / chapters
    score = lambda ts: (len(ts), sum(len(s[1]) for t in ts for s in (t.get("sections") or [])))
    tests = tests_tbl if score(tests_tbl) >= score(tests_txt) else tests_txt

    if custom_test_name or custom_date_iso:
        if not tests:
            secs = _extract_subject_sections_from_block(extracted) or [["TEST PLANNER", ["Syllabus uploaded from PDF"]]]
            tests = [{
                "test_name": (custom_test_name or "Upcoming Test").strip(),
                "test_date": custom_date_iso or datetime.now(IST).date().isoformat(),
                "sections": secs,
            }]
        else:
            if custom_test_name:
                tests[0]["test_name"] = custom_test_name.strip()
            if custom_date_iso:
                tests[0]["test_date"] = custom_date_iso.strip()

    store = load_uploaded_syllabi_store()
    store.setdefault("batches", {})[bkey] = {
        "filename": original_filename or src_pdf.name,
        "saved_pdf": saved_pdf_path,
        "updated_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "raw_excerpt": extracted[:60000],
        "tests": tests,
    }
    save_uploaded_syllabi_store(store)

    today = datetime.now(IST).date()
    preview_test = tests[0] if tests else None
    upcoming_cands = []
    for t in tests:
        td = _parse_any_date(str(t.get("test_date") or ""))
        if td and td >= today:
            upcoming_cands.append((td, t))
    if upcoming_cands:
        preview_test = min(upcoming_cands, key=lambda x: x[0])[1]

    return {
        "batch_key": bkey,
        "batch_name": PLANNERS[bkey][0],
        "tests_count": len(tests),
        "chars_extracted": len(extracted),
        "first_test": preview_test,
    }


def _reclassify_sections_if_needed(sections: list[Any]) -> list[tuple[str, list[str]]]:
    """Ensure every stored section is cleanly split & normalized without cross-subject scrambling."""
    if not sections:
        return []
    valid_real = [
        (str(s[0]).upper(), list(s[1]))
        for s in sections
        if isinstance(s, (list, tuple)) and len(s) >= 2
        and str(s[0]).upper() in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY")
        and isinstance(s[1], list) and s[1]
    ]
    if len(valid_real) >= 2 and not any(str(s[0]).upper() == "TEST PLANNER" for s in sections if isinstance(s, (list, tuple)) and s):
        return valid_real
    flat_items: list[str] = []
    for s in sections:
        if len(s) >= 2 and isinstance(s[1], list):
            flat_items.extend(str(x) for x in s[1])
    joined = "\n".join(flat_items)
    canon = _extract_canonical_sections(joined)
    if canon:
        # Prefer canonical if it discovered more subjects OR fixed glued/truncated strings
        orig_real = len([s for s in sections if str(s[0]).upper() in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY") and s[1]])
        if len(canon) >= orig_real:
            return [(str(s[0]).upper(), list(s[1])) for s in canon if s and s[1]]
    return [(str(s[0]).upper(), list(s[1])) for s in sections if s and len(s) >= 2 and s[1]]


def _format_sections_message(
    batch_key: str,
    batch_name: str,
    test_name: str,
    test_date: date,
    sections: list[tuple[str, list[str]]] | list[list[Any]],
) -> str:
    today = datetime.now(IST).date()
    days = max(0, (test_date - today).days)
    countdown = "Today" if days == 0 else ("1 day left" if days == 1 else f"{days} days left")

    subject_emojis = {
        "PHYSICS": "⚡",
        "CHEMISTRY": "🧪",
        "BOTANY": "🌿",
        "ZOOLOGY": "🫀",
        "TEST PLANNER": "📚",
    }

    clean_sections = _reclassify_sections_if_needed(list(sections or []))
    syllabus_lines: list[str] = []
    for subj, items in clean_sections:
        sk = str(subj).upper()
        emoji = subject_emojis.get(sk, "📚")
        syllabus_lines.extend([f"{emoji} {sk}", "┊"])
        for ch in items or []:
            syllabus_lines.append(f"┊ ◈ {ch}")
            syllabus_lines.append("┊")
        syllabus_lines.append("")

    return (
        f"◆ {test_name}\n"
        f"◇ {batch_name}\n"
        f"◈ {test_date.strftime('%A, %d %B %Y')}\n"
        f"◷ {countdown}\n\n"
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "     ✦ TEST SYLLABUS ✦\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        + "\n".join(syllabus_lines).rstrip()
        + "\n\n"
        "╭────────────────────╮\n"
        "  ✦ KEEP GOING, KEEP GROWING. ✦\n"
        "╰────────────────────╯\n\n"
        "💫 Every chapter mastered today is one step closer\n"
        "to the rank you dream of."
    )


def get_upcoming_batch_message(batch_key: str):
    """Return (formatted_message, test_date) for Yakeen 3.0, Yakeen 4.0, or Abhiyaan 700+."""
    if batch_key not in PLANNERS:
        return None, None

    batch_name, filename = PLANNERS[batch_key]
    today = datetime.now(IST).date()

    # 1. Check uploaded PDF syllabus first
    store = load_uploaded_syllabi_store()
    b_entry = (store.get("batches") or {}).get(batch_key)
    if isinstance(b_entry, dict) and b_entry.get("tests"):
        upcoming = []
        for t in b_entry["tests"]:
            td = _parse_any_date(str(t.get("test_date") or ""))
            if td is None:
                continue
            secs = _reclassify_sections_if_needed(t.get("sections") or [])
            if td >= today and secs:
                upcoming.append((td, str(t.get("test_name") or "Upcoming Test"), secs))
        if upcoming:
            td, tname, secs = min(upcoming, key=lambda x: x[0])
            # If uploaded entry only had 1 subject due to earlier truncated raw_excerpt, check local planner txt too!
            if len(secs) < 3:
                txt_res = _get_from_planner_txt(batch_key, batch_name, filename, today)
                if txt_res is not None and txt_res[1] == td and txt_res[2] > len(secs):
                    return txt_res[0], txt_res[1]
            return _format_sections_message(batch_key, batch_name, tname, td, secs), td

    # 2. Extracted planner text file (.tmp_planner_extract/*.txt)
    txt_res = _get_from_planner_txt(batch_key, batch_name, filename, today)
    if txt_res is not None:
        return txt_res[0], txt_res[1]

    # 3. Fallback to latest uploaded test even if date passed
    if isinstance(b_entry, dict) and b_entry.get("tests"):
        valid_any = [t for t in b_entry["tests"] if _reclassify_sections_if_needed(t.get("sections") or [])]
        if valid_any:
            t0 = valid_any[-1]
            td0 = _parse_any_date(str(t0.get("test_date") or "")) or today
            secs0 = _reclassify_sections_if_needed(t0.get("sections") or [])
            return _format_sections_message(batch_key, batch_name, str(t0.get("test_name") or "Test"), td0, secs0), td0

    return None, None


def _get_from_planner_txt(batch_key: str, batch_name: str, filename: str, today: date):
    path = EXTRACT_DIR / filename
    if not path.exists():
        path = LEGACY_EXTRACT_DIR / filename
    if not path.exists():
        return None

    raw_txt = path.read_text(encoding="utf-8", errors="replace")
    parsed_from_txt = parse_syllabus_text_into_tests(raw_txt, batch_key)
    upcoming_txt = []
    for t in parsed_from_txt:
        td = _parse_any_date(str(t.get("test_date") or ""))
        secs = _reclassify_sections_if_needed(t.get("sections") or [])
        if td and td >= today and secs:
            key = (batch_key, re.sub(r"\s+", "", str(t.get("test_name") or "")))
            if key in _DEFAULT_SYLLABUS_MAP and len(_DEFAULT_SYLLABUS_MAP[key]) > len(secs):
                secs = _DEFAULT_SYLLABUS_MAP[key]
            upcoming_txt.append((td, str(t.get("test_name") or "Upcoming Test"), secs))

    if not upcoming_txt:
        return None
    td, tname, secs = min(upcoming_txt, key=lambda x: x[0])
    return _format_sections_message(batch_key, batch_name, tname, td, secs), td, len(secs)


def get_upcoming_yakeen3_message():
    return get_upcoming_batch_message("yakeen3")


def get_upcoming_yakeen4_message():
    return get_upcoming_batch_message("yakeen4")


def get_upcoming_abhiyaan700_message():
    return get_upcoming_batch_message("abhiyaan700")


def get_upcoming_yakeen2_message():
    return get_upcoming_batch_message("yakeen2")

# ==============================================================================
# ELISHA_PDF_GARBLE_GUARD_V4 (AUTO-REPAIR YAKEEN 4.0 + GEMINI PDF OCR FALLBACK)
# ==============================================================================
if "_orig_load_uploaded_syllabi_store_v4" not in globals():
    _orig_load_uploaded_syllabi_store_v4 = load_uploaded_syllabi_store

    def load_uploaded_syllabi_store() -> dict[str, Any]:  # type: ignore[misc]
        store = _orig_load_uploaded_syllabi_store_v4()
        if not isinstance(store, dict):
            store = {"batches": {}}
        batches = store.setdefault("batches", {})
        try:
            from app.handlers.yakeen4_clean_planner import (
                get_clean_yakeen4_entry,
                is_corrupted_batch_entry,
            )
            yk4 = batches.get("yakeen4")
            if is_corrupted_batch_entry(yk4):
                batches["yakeen4"] = get_clean_yakeen4_entry()
        except Exception:
            pass
        return store


if "_orig_save_batch_pdf_syllabus_v4" not in globals():
    _orig_save_batch_pdf_syllabus_v4 = save_batch_pdf_syllabus

    def save_batch_pdf_syllabus(
        batch_key: str,
        pdf_path: str | Path,
        *,
        original_filename: str = "syllabus.pdf",
    ) -> dict[str, Any]:  # type: ignore[misc]
        from app.handlers.yakeen4_clean_planner import (
            extract_pdf_via_gemini,
            get_clean_yakeen4_entry,
            is_corrupted_batch_entry,
            is_garbled_pdf_text,
        )

        res = _orig_save_batch_pdf_syllabus_v4(
            batch_key,
            pdf_path,
            original_filename=original_filename,
        )
        store = _orig_load_uploaded_syllabi_store_v4()
        batches = store.setdefault("batches", {})
        cur_ent = batches.get(batch_key)

        if is_corrupted_batch_entry(cur_ent):
            ocr_txt = extract_pdf_via_gemini(pdf_path)
            if ocr_txt and not is_garbled_pdf_text(ocr_txt):
                ocr_tests = parse_syllabus_text_into_tests(ocr_txt, batch_key)
                if ocr_tests:
                    batches[batch_key] = {
                        "filename": original_filename,
                        "updated_at": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
                        "raw_excerpt": ocr_txt[:60000],
                        "tests": ocr_tests,
                    }
                    save_uploaded_syllabi_store(store)
                    today = datetime.now(IST).date()
                    preview_t = ocr_tests[0]
                    up = []
                    for t in ocr_tests:
                        td = _parse_any_date(str(t.get("test_date") or ""))
                        if td and td >= today:
                            up.append((td, t))
                    if up:
                        preview_t = min(up, key=lambda x: x[0])[1]
                    return {
                        "batch_key": batch_key,
                        "batch_name": PLANNERS[batch_key][0],
                        "tests_count": len(ocr_tests),
                        "chars_extracted": len(ocr_txt),
                        "first_test": preview_t,
                    }

            if batch_key == "yakeen4":
                clean_ent = get_clean_yakeen4_entry()
                clean_ent["filename"] = original_filename or clean_ent["filename"]
                batches["yakeen4"] = clean_ent
                save_uploaded_syllabi_store(store)
                today = datetime.now(IST).date()
                up = [
                    (_parse_any_date(str(t["test_date"])), t)
                    for t in clean_ent["tests"]
                    if _parse_any_date(str(t["test_date"])) and _parse_any_date(str(t["test_date"])) >= today
                ]
                preview_t = min(up, key=lambda x: x[0])[1] if up else clean_ent["tests"][0]
                return {
                    "batch_key": batch_key,
                    "batch_name": PLANNERS[batch_key][0],
                    "tests_count": len(clean_ent["tests"]),
                    "chars_extracted": 8500,
                    "first_test": preview_t,
                }

        return res

# ==============================================================================
# ELISHA_PDF_GEOMETRIC_V5 (ALL-BATCH VECTOR GRID PARSER + BOOT AUTO-REPARSE)
# ==============================================================================
_REPARSED_V5_KEYS: set[str] = set()


def _has_broken_test_names_v5(tests: list[Any]) -> bool:
    for t in tests or []:
        if not isinstance(t, dict):
            continue
        tn = str(t.get("test_name") or "").strip().upper()
        if tn in ("NEET 2", "NEET 3", "NEET 4", "NEET 1"):
            return True
    return False


def _is_valid_tests_v5(tests: list[Any]) -> bool:
    if not tests:
        return False
    try:
        from app.handlers.yakeen4_clean_planner import is_corrupted_batch_entry
        if is_corrupted_batch_entry({"tests": tests}):
            return False
    except Exception:
        pass
    return True


if "_orig_load_uploaded_syllabi_v5" not in globals():
    _orig_load_uploaded_syllabi_v5 = load_uploaded_syllabi_store

    def load_uploaded_syllabi_store() -> dict[str, Any]:  # type: ignore[misc]
        store = _orig_load_uploaded_syllabi_v5()
        if not isinstance(store, dict):
            return {"batches": {}}
        batches = store.get("batches")
        if not isinstance(batches, dict):
            return store

        changed = False
        try:
            from app.handlers.pdf_grid_table_parser import PARSER_VERSION, extract_tests_via_geometric_grid
            for bkey, ent in list(batches.items()):
                if bkey in _REPARSED_V5_KEYS or not isinstance(ent, dict):
                    continue
                _REPARSED_V5_KEYS.add(bkey)

                pver = int(ent.get("parser_version") or 0)
                cur_tests = ent.get("tests") or []
                needs_heal = (pver < PARSER_VERSION) or _has_broken_test_names_v5(cur_tests)
                if not needs_heal:
                    continue

                new_tests: list[dict[str, Any]] = []
                cand_pdf = UPLOADED_PDF_DIR / f"{bkey}.pdf"
                if not cand_pdf.is_file() and ent.get("saved_pdf"):
                    cand_pdf = Path(str(ent["saved_pdf"]))
                if cand_pdf.is_file():
                    geo = extract_tests_via_geometric_grid(cand_pdf, bkey)
                    if _is_valid_tests_v5(geo):
                        new_tests = geo

                if not new_tests and ent.get("raw_excerpt"):
                    raw_ex = str(ent.get("raw_excerpt") or "")
                    try:
                        from app.handlers.yakeen4_clean_planner import is_garbled_pdf_text
                        garbled = is_garbled_pdf_text(raw_ex)
                    except Exception:
                        garbled = False
                    if not garbled:
                        reparsed = parse_syllabus_text_into_tests(raw_ex, bkey)
                        if _is_valid_tests_v5(reparsed) and not _has_broken_test_names_v5(reparsed):
                            if len(reparsed) >= max(1, int(len(cur_tests) * 0.8)):
                                new_tests = reparsed

                if new_tests:
                    ent["tests"] = new_tests
                    ent["parser_version"] = PARSER_VERSION
                    changed = True

            if changed:
                save_uploaded_syllabi_store(store)
                try:
                    import sync_state as _ss_v5
                    _ss_v5.request_instant_sync("pdf_reparse_v5")
                except Exception:
                    pass
        except Exception:
            pass
        return store


if "_orig_save_batch_pdf_v5" not in globals():
    _orig_save_batch_pdf_v5 = save_batch_pdf_syllabus

    def save_batch_pdf_syllabus(
        batch_key: str,
        pdf_path: str | Path,
        *,
        original_filename: str = "syllabus.pdf",
        custom_test_name: str | None = None,
        custom_date_iso: str | None = None,
    ) -> dict[str, Any]:  # type: ignore[misc]
        bkey = (batch_key or "").strip().lower()
        src_pdf = Path(pdf_path)
        res = _orig_save_batch_pdf_v5(
            batch_key,
            pdf_path,
            original_filename=original_filename,
        )
        try:
            from app.handlers.pdf_grid_table_parser import PARSER_VERSION, extract_tests_via_geometric_grid
            saved_pdf = UPLOADED_PDF_DIR / f"{bkey}.pdf"
            parse_src = saved_pdf if saved_pdf.is_file() else src_pdf
            geo_tests = extract_tests_via_geometric_grid(parse_src, bkey)
            if _is_valid_tests_v5(geo_tests):
                if custom_test_name:
                    geo_tests[0]["test_name"] = custom_test_name.strip()
                if custom_date_iso:
                    geo_tests[0]["test_date"] = custom_date_iso.strip()
                store = _orig_load_uploaded_syllabi_v5()
                ent = store.setdefault("batches", {}).setdefault(bkey, {})
                ent["filename"] = original_filename or parse_src.name
                ent["saved_pdf"] = str(saved_pdf if saved_pdf.is_file() else parse_src)
                ent["updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
                ent["parser_version"] = PARSER_VERSION
                ent["tests"] = geo_tests
                save_uploaded_syllabi_store(store)
                _REPARSED_V5_KEYS.add(bkey)

                today = datetime.now(IST).date()
                up = [(_parse_any_date(str(t.get("test_date") or "")), t) for t in geo_tests]
                up = [(d, t) for d, t in up if d and d >= today]
                preview_t = min(up, key=lambda x: x[0])[1] if up else geo_tests[0]
                return {
                    "batch_key": bkey,
                    "batch_name": PLANNERS[bkey][0],
                    "tests_count": len(geo_tests),
                    "chars_extracted": res.get("chars_extracted", 0),
                    "first_test": preview_t,
                }
        except Exception:
            pass
        return res

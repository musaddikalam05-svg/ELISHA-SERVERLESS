"""app/handlers/yakeen4_clean_planner.py — Yakeen NEET 4.0 2027 Clean Planner + Universal Garbled-PDF Guard.

Fixes two root issues permanently:
1. PW Canva/InDesign PDFs with broken ToUnicode CMap fonts (producing `012334ÿ6778` gibberish)
   are automatically detected and cleanly transcribed via Gemini Multimodal PDF OCR.
2. Verified built-in 21-test Yakeen NEET 4.0 2027 planner (Oct 2026 – Apr 2027) acts as an
   auto-repair & Render-safe fallback whenever yakeen4 data is missing or corrupted.
"""
from __future__ import annotations

import base64
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.yakeen4_clean_planner")

_NEET_VALID_WORDS_RE = re.compile(
    r"\b(?:physics|chemistry|botany|zoology|neet|aits|rank\s+booster|sunday|wednesday|"
    r"october|november|december|january|february|march|april|syllabus|motion|cell|living|"
    r"thermodynamics|equilibrium|kinetics|gravitation|optics|waves|biomolecules|genetics)\b",
    re.I,
)

# Verified 21-Test Schedule from official "Test Planner Yakeen NEET 4.0 2027.pdf"
YAKEEN4_BUILTIN_TESTS: list[dict[str, Any]] = [
    {
        "test_date": "2026-10-18",
        "test_name": "NEET-1",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Basic Maths & Calculus (Mathematical Tools)",
                "Motion in a Straight Line",
            ]],
            ["CHEMISTRY", [
                "Some Basic Concepts of Chemistry",
                "Redox Reactions",
            ]],
            ["BOTANY", [
                "Cell - The Unit of Life",
            ]],
            ["ZOOLOGY", [
                "Structural Organization in Animals",
            ]],
        ],
    },
    {
        "test_date": "2026-11-01",
        "test_name": "NEET-2",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Vectors",
                "Motion in a Plane",
            ]],
            ["CHEMISTRY", [
                "Solutions",
                "Thermodynamics",
            ]],
            ["BOTANY", [
                "Cell Cycle and Cell Division",
                "The Living World",
            ]],
            ["ZOOLOGY", [
                "Breathing and Exchange of Gases",
            ]],
        ],
    },
    {
        "test_date": "2026-11-22",
        "test_name": "Rank Booster Test-1",
        "type": "Rank Booster",
        "sections": [
            ["PHYSICS", [
                "Basic Maths & Calculus (Mathematical Tools)",
                "Motion in a Straight Line",
                "Vectors",
                "Motion in a Plane",
            ]],
            ["CHEMISTRY", [
                "Some Basic Concepts of Chemistry",
                "Redox Reactions",
                "Solutions",
                "Thermodynamics",
            ]],
            ["BOTANY", [
                "Cell - The Unit of Life",
                "Cell Cycle and Cell Division",
                "The Living World",
            ]],
            ["ZOOLOGY", [
                "Structural Organization in Animals",
                "Breathing and Exchange of Gases",
            ]],
        ],
    },
    {
        "test_date": "2026-12-13",
        "test_name": "NEET-3",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Laws of Motion",
                "Work, Energy and Power",
                "Centre of Mass and System of Particles",
                "Rotational Motion",
            ]],
            ["CHEMISTRY", [
                "Equilibrium",
                "Electrochemistry",
                "Chemical Kinetics",
            ]],
            ["BOTANY", [
                "Biological Classification",
                "Plant Kingdom",
            ]],
            ["ZOOLOGY", [
                "Body Fluids and Circulation",
                "Excretory Products & their Elimination",
                "Locomotion & Movement",
            ]],
        ],
    },
    {
        "test_date": "2026-12-20",
        "test_name": "NEET-4",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Gravitation",
                "Mechanical Properties of Solids",
                "Mechanical Properties of Fluids",
            ]],
            ["CHEMISTRY", [
                "Structure of Atom",
                "Classification of Elements and Periodicity in Properties",
            ]],
            ["BOTANY", [
                "Morphology of Flowering Plants",
                "Anatomy of Flowering Plants",
            ]],
            ["ZOOLOGY", [
                "Neural Control & Coordination",
            ]],
        ],
    },
    {
        "test_date": "2027-01-03",
        "test_name": "Rank Booster Test-2",
        "type": "Rank Booster",
        "sections": [
            ["PHYSICS", [
                "Basic Maths & Calculus (Mathematical Tools)",
                "Motion in a Straight Line",
                "Vectors",
                "Motion in a Plane",
                "Laws of Motion",
                "Work, Energy and Power",
                "Centre of Mass and System of Particles",
                "Rotational Motion",
                "Gravitation",
                "Mechanical Properties of Solids",
                "Mechanical Properties of Fluids",
            ]],
            ["CHEMISTRY", [
                "Some Basic Concepts of Chemistry",
                "Redox Reactions",
                "Solutions",
                "Thermodynamics",
                "Equilibrium",
                "Electrochemistry",
                "Chemical Kinetics",
                "Structure of Atom",
                "Classification of Elements and Periodicity in Properties",
            ]],
            ["BOTANY", [
                "Cell - The Unit of Life",
                "Cell Cycle and Cell Division",
                "The Living World",
                "Biological Classification",
                "Plant Kingdom",
                "Morphology of Flowering Plants",
                "Anatomy of Flowering Plants",
            ]],
            ["ZOOLOGY", [
                "Structural Organization in Animals",
                "Breathing and Exchange of Gases",
                "Body Fluids and Circulation",
                "Excretory Products & their Elimination",
                "Locomotion & Movement",
                "Neural Control & Coordination",
            ]],
        ],
    },
    {
        "test_date": "2027-01-17",
        "test_name": "NEET-5",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Thermal Properties of Matter",
                "Kinetic Theory of Gases",
                "Thermodynamics",
                "Oscillations",
                "Waves",
                "Electric Charges and Fields",
            ]],
            ["CHEMISTRY", [
                "Organic Chemistry: Some Basic Principles & Techniques (IUPAC Naming)",
            ]],
            ["BOTANY", [
                "Respiration in Plants",
                "Photosynthesis in Higher Plants",
                "Plant Growth and Development",
            ]],
            ["ZOOLOGY", [
                "Chemical Coordination & Integration",
                "Animal Kingdom",
            ]],
        ],
    },
    {
        "test_date": "2027-01-31",
        "test_name": "NEET-6",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Electrostatic Potential and Capacitance",
                "Current Electricity",
            ]],
            ["CHEMISTRY", [
                "Organic Chemistry: Some Basic Principles & Techniques (Isomerism)",
            ]],
            ["BOTANY", [
                "Sexual Reproduction in Flowering Plants",
            ]],
            ["ZOOLOGY", [
                "Biomolecules",
            ]],
        ],
    },
    {
        "test_date": "2027-02-14",
        "test_name": "Rank Booster Test-3",
        "type": "Rank Booster",
        "sections": [
            ["PHYSICS", [
                "Basic Maths & Calculus (Mathematical Tools)",
                "Motion in a Straight Line",
                "Vectors",
                "Motion in a Plane",
                "Laws of Motion",
                "Work, Energy and Power",
                "Centre of Mass and System of Particles",
                "Rotational Motion",
                "Gravitation",
                "Mechanical Properties of Solids",
                "Mechanical Properties of Fluids",
                "Thermal Properties of Matter",
                "Kinetic Theory of Gases",
                "Thermodynamics",
                "Oscillations",
                "Waves",
                "Electric Charges and Fields",
                "Electrostatic Potential and Capacitance",
                "Current Electricity",
            ]],
            ["CHEMISTRY", [
                "Some Basic Concepts of Chemistry",
                "Redox Reactions",
                "Solutions",
                "Thermodynamics",
                "Equilibrium",
                "Electrochemistry",
                "Chemical Kinetics",
                "Structure of Atom",
                "Classification of Elements and Periodicity in Properties",
                "Organic Chemistry: Some Basic Principles & Techniques (IUPAC Naming)",
                "Organic Chemistry: Some Basic Principles & Techniques (Isomerism)",
            ]],
            ["BOTANY", [
                "Cell - The Unit of Life",
                "Cell Cycle and Cell Division",
                "The Living World",
                "Biological Classification",
                "Plant Kingdom",
                "Morphology of Flowering Plants",
                "Anatomy of Flowering Plants",
                "Respiration in Plants",
                "Photosynthesis in Higher Plants",
                "Plant Growth and Development",
                "Sexual Reproduction in Flowering Plants",
            ]],
            ["ZOOLOGY", [
                "Structural Organization in Animals",
                "Breathing and Exchange of Gases",
                "Body Fluids and Circulation",
                "Excretory Products & their Elimination",
                "Locomotion & Movement",
                "Neural Control & Coordination",
                "Chemical Coordination & Integration",
                "Animal Kingdom",
                "Biomolecules",
            ]],
        ],
    },
    {
        "test_date": "2027-02-28",
        "test_name": "NEET-7",
        "type": "Part Test",
        "sections": [
            ["PHYSICS", [
                "Moving Charges and Magnetism",
                "Magnetism and Matter",
                "Electromagnetic Induction",
                "Alternating Current",
                "Electromagnetic Waves",
            ]],
            ["CHEMISTRY", [
                "Organic Chemistry: Some Basic Principles & Techniques (GOC)",
                "Hydrocarbons",
                "Haloalkanes and Haloarenes",
                "Alcohols, Phenols and Ethers",
            ]],
            ["BOTANY", [
                "Molecular Basis of Inheritance",
            ]],
            ["ZOOLOGY", [
                "Human Reproduction",
                "Reproductive Health",
            ]],
        ],
    },
    {
        "test_date": "2027-03-14",
        "test_name": "AITS-6",
        "type": "AITS",
        "sections": [
            ["PHYSICS", [
                "Electrostatic Potential and Capacitance",
                "Current Electricity",
            ]],
            ["CHEMISTRY", [
                "Organic Chemistry: Some Basic Principles & Techniques (GOC)",
                "Hydrocarbons",
                "Haloalkanes and Haloarenes",
            ]],
            ["BOTANY", [
                "Molecular Basis of Inheritance",
            ]],
            ["ZOOLOGY", [
                "Reproductive Health",
                "Biomolecules",
            ]],
        ],
    },
    {
        "test_date": "2027-03-21",
        "test_name": "AITS-7",
        "type": "AITS",
        "sections": [
            ["PHYSICS", [
                "Moving Charges and Magnetism",
                "Magnetism and Matter",
                "Electromagnetic Induction",
            ]],
            ["CHEMISTRY", [
                "Alcohols, Phenols and Ethers",
                "Aldehydes, Ketones and Carboxylic Acids",
                "Amines",
                "Biomolecules",
            ]],
            ["BOTANY", [
                "Principles of Inheritance and Variation",
            ]],
            ["ZOOLOGY", [
                "Human Health and Disease",
            ]],
        ],
    },
    {
        "test_date": "2027-03-24",
        "test_name": "NEET-8",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus"]],
            ["CHEMISTRY", ["Full Syllabus"]],
            ["BOTANY", ["Full Syllabus"]],
            ["ZOOLOGY", ["Full Syllabus"]],
        ],
    },
    {
        "test_date": "2027-03-28",
        "test_name": "AITS-8",
        "type": "AITS",
        "sections": [
            ["PHYSICS", [
                "Alternating Current",
                "Electromagnetic Waves",
                "Ray Optics and Optical Instruments",
                "Wave Optics",
            ]],
            ["CHEMISTRY", [
                "Purification and Analysis of Organic Compounds",
                "Classification of Elements and Periodicity in Properties",
                "Chemical Bonding and Molecular Structure",
            ]],
            ["BOTANY", [
                "Respiration in Plants",
                "Photosynthesis in Higher Plants",
                "Plant Growth and Development",
            ]],
            ["ZOOLOGY", [
                "Evolution",
            ]],
        ],
    },
    {
        "test_date": "2027-03-31",
        "test_name": "NEET-9",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus"]],
            ["CHEMISTRY", ["Full Syllabus"]],
            ["BOTANY", ["Full Syllabus"]],
            ["ZOOLOGY", ["Full Syllabus"]],
        ],
    },
    {
        "test_date": "2027-04-04",
        "test_name": "AITS-9",
        "type": "AITS",
        "sections": [
            ["PHYSICS", [
                "Dual Nature of Radiation and Matter",
                "Atoms",
                "Nuclei",
                "Semiconductor Electronics - Materials, Devices and Simple Circuits",
            ]],
            ["CHEMISTRY", [
                "Coordination Compounds",
                "The p-Block Elements",
                "The d- and f-Block Elements",
                "Salt Analysis",
            ]],
            ["BOTANY", [
                "Organisms and Populations",
                "Ecosystem",
                "Biodiversity and Conservation",
            ]],
            ["ZOOLOGY", [
                "Biotechnology - Principles and Processes",
                "Biotechnology and its Applications",
            ]],
        ],
    },
    {
        "test_date": "2027-04-11",
        "test_name": "AITS-10",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus (As per NTA)"]],
            ["CHEMISTRY", ["Full Syllabus (As per NTA)"]],
            ["BOTANY", ["Full Syllabus (As per NTA)"]],
            ["ZOOLOGY", ["Full Syllabus (As per NTA)"]],
        ],
    },
    {
        "test_date": "2027-04-18",
        "test_name": "AITS-11",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus (As per NTA)"]],
            ["CHEMISTRY", ["Full Syllabus (As per NTA)"]],
            ["BOTANY", ["Full Syllabus (As per NTA)"]],
            ["ZOOLOGY", ["Full Syllabus (As per NTA)"]],
        ],
    },
    {
        "test_date": "2027-04-21",
        "test_name": "AITS-12",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus (As per NTA)"]],
            ["CHEMISTRY", ["Full Syllabus (As per NTA)"]],
            ["BOTANY", ["Full Syllabus (As per NTA)"]],
            ["ZOOLOGY", ["Full Syllabus (As per NTA)"]],
        ],
    },
    {
        "test_date": "2027-04-25",
        "test_name": "AITS-13",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus (As per NTA)"]],
            ["CHEMISTRY", ["Full Syllabus (As per NTA)"]],
            ["BOTANY", ["Full Syllabus (As per NTA)"]],
            ["ZOOLOGY", ["Full Syllabus (As per NTA)"]],
        ],
    },
    {
        "test_date": "2027-04-28",
        "test_name": "AITS-14",
        "type": "Full Test",
        "sections": [
            ["PHYSICS", ["Full Syllabus (As per NTA)"]],
            ["CHEMISTRY", ["Full Syllabus (As per NTA)"]],
            ["BOTANY", ["Full Syllabus (As per NTA)"]],
            ["ZOOLOGY", ["Full Syllabus (As per NTA)"]],
        ],
    },
]


def is_garbled_pdf_text(text: str | None) -> bool:
    """Detect broken-font / missing-ToUnicode PDF gibberish like `012334ÿ6778`."""
    s = str(text or "").strip()
    if not s or len(s) < 25:
        return True

    bad_chars = s.count("ÿ") + s.count("\ufffd") + sum(1 for ch in s if ord(ch) < 32 and ch not in "\n\r\t")
    if bad_chars >= 4 and (bad_chars / max(1, len(s))) >= 0.015:
        return True

    non_ws = [ch for ch in s if not ch.isspace()]
    if not non_ws:
        return True

    ascii_letters = sum(1 for ch in non_ws if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))
    letter_ratio = ascii_letters / len(non_ws)
    neet_hits = len(_NEET_VALID_WORDS_RE.findall(s))

    if letter_ratio < 0.42 and neet_hits < 3:
        return True
    if len(s) >= 120 and neet_hits == 0:
        return True
    return False


def is_corrupted_batch_entry(ent: Any) -> bool:
    """Check if a stored batch dict in batch_syllabi.json has garbled text or invalid sections."""
    if not isinstance(ent, dict):
        return True
    tests = ent.get("tests") or []
    if not tests:
        return True

    chunks: list[str] = []
    real_subject_count = 0
    for t in tests:
        if not isinstance(t, dict):
            continue
        chunks.append(str(t.get("test_name") or ""))
        for sec in (t.get("sections") or []):
            if isinstance(sec, (list, tuple)) and len(sec) >= 2:
                sk = str(sec[0] or "").upper()
                if sk in ("PHYSICS", "CHEMISTRY", "BOTANY", "ZOOLOGY") and sec[1]:
                    real_subject_count += 1
                if isinstance(sec[1], list):
                    chunks.extend(str(x) for x in sec[1][:12])

    joined = "\n".join(chunks)
    if is_garbled_pdf_text(joined):
        return True
    if real_subject_count == 0:
        return True
    return False


def get_clean_yakeen4_entry() -> dict[str, Any]:
    return {
        "filename": "Test Planner Yakeen NEET 4.0 2027.pdf",
        "updated_at": "05 Dec 2026 (Verified 21-Test Planner)",
        "tests": [dict(t) for t in YAKEEN4_BUILTIN_TESTS],
    }


def extract_pdf_via_gemini(pdf_path: str | Path) -> str:
    """Use Gemini native PDF Vision OCR to transcribe broken-font PW syllabus PDFs cleanly."""
    p = Path(pdf_path)
    if not p.is_file():
        return ""
    raw = p.read_bytes()
    if not raw or len(raw) > 15_000_000:
        return ""

    b64 = base64.b64encode(raw).decode("ascii")
    prompt = (
        "This PDF is a NEET Test Series Planner table whose embedded fonts may be garbled for standard text extractors.\n"
        "Visually read EVERY row of the table from start to end and output clean plain text, ONE test block per row:\n"
        "Format each test EXACTLY like this:\n"
        "Date: Sunday, December 13, 2026 | Test: NEET-3\n"
        "PHYSICS: <comma-separated chapter names>\n"
        "CHEMISTRY: <comma-separated chapter names>\n"
        "BOTANY: <comma-separated chapter names>\n"
        "ZOOLOGY: <comma-separated chapter names>\n\n"
        "Rules: Include ALL tests from S.No. 1 to the last row. Keep exact dates, test names (NEET-1, Rank Booster Test-1, AITS-6, etc.), "
        "and exact NCERT chapter names. For Full Syllabus tests, write 'Full Syllabus' under each subject. Output plain text only."
    )

    from app.services.gemini_ai import ask_gemini_contents

    for mdl in ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"):
        try:
            out = ask_gemini_contents(
                [
                    {
                        "role": "user",
                        "parts": [
                            {"inline_data": {"mime_type": "application/pdf", "data": b64}},
                            {"text": prompt},
                        ],
                    }
                ],
                max_completion_tokens=4096,
                model=mdl,
                temperature=0.0,
            )
            if isinstance(out, str) and len(out.strip()) >= 80 and not is_garbled_pdf_text(out):
                logger.info("Gemini PDF OCR cleanly extracted %d chars from %s using %s", len(out), p.name, mdl)
                return out.strip()
        except Exception as exc:
            logger.warning("Gemini PDF OCR (%s) failed: %s", mdl, exc)
            continue
    return ""

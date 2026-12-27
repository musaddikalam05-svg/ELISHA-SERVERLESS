# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v19.0 — Mock Test Syllabus Engine (Auto-Detected + Owner Editable)."""
from __future__ import annotations

from datetime import datetime
import json
import logging
import re
import sqlite3
import time
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

_SYLLABUS_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}

NTA_SECTIONS = (
    ("Physics", "⚡", "#3b82f6"),
    ("Chemistry", "⚗️", "#f59e0b"),
    ("Botany", "🌿", "#10b981"),
    ("Zoology", "🫀", "#ec4899"),
)

# Curated NEET UG NCERT Chapter Order (used cleanly for progressive Part Tests & Full Syllabus fallback)
NEET_CANONICAL_CHAPTERS: dict[str, list[tuple[str, str]]] = {
    "Physics": [
        ("Units and Measurements", ""),
        ("Motion in a Straight Line", ""),
        ("Motion in a Plane", ""),
        ("Laws of Motion", ""),
        ("Work, Energy and Power", ""),
        ("System of Particles and Rotational Motion", ""),
        ("Gravitation", ""),
        ("Mechanical Properties of Solids", ""),
        ("Mechanical Properties of Fluids", ""),
        ("Thermal Properties of Matter", ""),
        ("Thermodynamics", ""),
        ("Kinetic Theory", ""),
        ("Oscillations", ""),
        ("Waves", ""),
        ("Electric Charges and Fields", ""),
        ("Electrostatic Potential and Capacitance", ""),
        ("Current Electricity", ""),
        ("Moving Charges and Magnetism", ""),
        ("Magnetism and Matter", ""),
        ("Electromagnetic Induction", ""),
        ("Alternating Current", ""),
        ("Electromagnetic Waves", ""),
        ("Ray Optics and Optical Instruments", ""),
        ("Wave Optics", ""),
        ("Dual Nature of Radiation and Matter", ""),
        ("Atoms", ""),
        ("Nuclei", ""),
        ("Semiconductor Electronics", ""),
    ],
    "Chemistry": [
        ("Some Basic Concepts of Chemistry", "Physical"),
        ("Structure of Atom", "Physical"),
        ("Classification of Elements and Periodicity", "Inorganic"),
        ("Chemical Bonding and Molecular Structure", "Inorganic"),
        ("Thermodynamics", "Physical"),
        ("Equilibrium", "Physical"),
        ("Redox Reactions", "Physical"),
        ("Organic Chemistry: Some Basic Principles & Techniques", "Organic"),
        ("Hydrocarbons", "Organic"),
        ("Solutions", "Physical"),
        ("Electrochemistry", "Physical"),
        ("Chemical Kinetics", "Physical"),
        ("p-Block Elements", "Inorganic"),
        ("d- and f-Block Elements", "Inorganic"),
        ("Coordination Compounds", "Inorganic"),
        ("Haloalkanes and Haloarenes", "Organic"),
        ("Alcohols, Phenols and Ethers", "Organic"),
        ("Aldehydes, Ketones and Carboxylic Acids", "Organic"),
        ("Amines", "Organic"),
        ("Biomolecules", "Organic"),
    ],
    "Botany": [
        ("The Living World", ""),
        ("Biological Classification", ""),
        ("Plant Kingdom", ""),
        ("Morphology of Flowering Plants", ""),
        ("Anatomy of Flowering Plants", ""),
        ("Cell: The Unit of Life", ""),
        ("Cell Cycle and Cell Division", ""),
        ("Photosynthesis in Higher Plants", ""),
        ("Respiration in Plants", ""),
        ("Plant Growth and Development", ""),
        ("Sexual Reproduction in Flowering Plants", ""),
        ("Principles of Inheritance and Variation", ""),
        ("Molecular Basis of Inheritance", ""),
        ("Microbes in Human Welfare", ""),
        ("Organisms and Populations", ""),
        ("Ecosystem", ""),
        ("Biodiversity and Conservation", ""),
    ],
    "Zoology": [
        ("Animal Kingdom", ""),
        ("Structural Organisation in Animals", ""),
        ("Biomolecules", ""),
        ("Breathing and Exchange of Gases", ""),
        ("Body Fluids and Circulation", ""),
        ("Excretory Products and their Elimination", ""),
        ("Locomotion and Movement", ""),
        ("Neural Control and Coordination", ""),
        ("Chemical Coordination and Integration", ""),
        ("Human Reproduction", ""),
        ("Reproductive Health", ""),
        ("Evolution", ""),
        ("Human Health and Disease", ""),
        ("Biotechnology: Principles and Processes", ""),
        ("Biotechnology and its Applications", ""),
    ],
}


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def invalidate_syllabus_cache() -> None:
    _SYLLABUS_CACHE["ts"] = 0.0
    _SYLLABUS_CACHE["data"] = None


def ensure_syllabus_table(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.execute("""
            CREATE TABLE IF NOT EXISTS mock_test_syllabus (
                test_id TEXT PRIMARY KEY,
                syllabus_json TEXT NOT NULL,
                summary_note TEXT DEFAULT '',
                syllabus_type TEXT DEFAULT 'CUSTOM',
                is_custom INTEGER DEFAULT 1,
                updated_by INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def _map_subject_to_nta_section(raw_subject: str) -> tuple[str, str]:
    """Map raw subject name -> (NTA Section, Optional Sub-branch)."""
    s = str(raw_subject or "").strip()
    low = s.lower()
    if "physic" in low and "chem" not in low:
        return ("Physics", "")
    if "physical chem" in low:
        return ("Chemistry", "Physical")
    if "organic" in low and "inorganic" not in low:
        return ("Chemistry", "Organic")
    if "inorganic" in low:
        return ("Chemistry", "Inorganic")
    if "chem" in low:
        return ("Chemistry", "")
    if "botan" in low:
        return ("Botany", "")
    if "zoolog" in low:
        return ("Zoology", "")
    if "bio" in low:
        return ("Botany", "Biology")
    return ("Physics", s)


def _fetch_live_bank_chapters_grouped() -> dict[str, list[dict[str, Any]]]:
    """Pull actual chapters available in quiz_bot.db grouped into the 4 NTA sections."""
    grouped: dict[str, list[dict[str, Any]]] = {sec: [] for sec, _, _ in NTA_SECTIONS}
    qcon = db._connect_quiz_ro()
    if qcon is None:
        return grouped
    try:
        rows = qcon.execute(
            "SELECT subject, chapter, COUNT(*) AS cnt "
            "FROM question_bank "
            "WHERE subject IS NOT NULL AND TRIM(subject)!='' "
            "AND chapter IS NOT NULL AND TRIM(chapter)!='' "
            "AND LOWER(TRIM(subject)) != 'mixed' "
            "GROUP BY subject, chapter ORDER BY cnt DESC"
        ).fetchall()
        seen: dict[str, set[str]] = {sec: set() for sec, _, _ in NTA_SECTIONS}
        for r in rows:
            sec, sub_b = _map_subject_to_nta_section(str(r["subject"]))
            ch = str(r["chapter"]).strip()
            k = ch.lower()
            if not ch or k in seen[sec]:
                continue
            seen[sec].add(k)
            grouped[sec].append({
                "chapter": ch,
                "sub_branch": sub_b,
                "bank_count": int(r["cnt"] or 0),
                "count": 0,
            })
    except Exception as exc:
        logger.debug("Live bank chapters fetch error: %s", exc)
    finally:
        qcon.close()
    return grouped


def _extract_chapters_from_qids(qids: list[int]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {sec: [] for sec, _, _ in NTA_SECTIONS}
    clean_ids = [int(x) for x in qids if str(x).isdigit()]
    if not clean_ids:
        return grouped
    qcon = db._connect_quiz_ro()
    if qcon is None:
        return grouped
    try:
        ph = ",".join("?" for _ in clean_ids)
        rows = qcon.execute(
            f"SELECT subject, chapter, COUNT(*) AS cnt FROM question_bank "
            f"WHERE id IN ({ph}) AND chapter IS NOT NULL AND TRIM(chapter)!='' "
            f"GROUP BY subject, chapter ORDER BY cnt DESC",
            clean_ids,
        ).fetchall()
        merged: dict[str, dict[str, dict[str, Any]]] = {sec: {} for sec, _, _ in NTA_SECTIONS}
        for r in rows:
            sec, sub_b = _map_subject_to_nta_section(str(r["subject"] or ""))
            ch = str(r["chapter"] or "").strip()
            if not ch:
                continue
            lk = ch.lower()
            if lk not in merged[sec]:
                merged[sec][lk] = {"chapter": ch, "sub_branch": sub_b, "count": int(r["cnt"] or 0)}
            else:
                merged[sec][lk]["count"] += int(r["cnt"] or 0)
        for sec in grouped:
            grouped[sec] = sorted(merged[sec].values(), key=lambda x: (-x["count"], x["chapter"]))
    except Exception as exc:
        logger.debug("Extract chapters from qids error: %s", exc)
    finally:
        qcon.close()
    return grouped


def _infer_default_syllabus_for_test(
    test_row: dict[str, Any],
    live_bank: dict[str, list[dict[str, Any]]],
) -> tuple[dict[str, list[dict[str, Any]]], str, str]:
    """Intelligently build a realistic NCERT NEET syllabus when no fixed Q-list or custom override exists."""
    title = str(test_row.get("title") or "")
    batch = str(test_row.get("batch") or "")
    t_low = f"{title} {batch}".lower()

    # Check if this is a numbered part test (e.g. NEET-1, NEET-2, NEET-3, Test-1, NRTS 01, NRTS 02)
    m_num = re.search(r"(?:neet|test|part|minor|major|nrts|rts|booster)[\s\-_#]*0?(\d+)", t_low)
    test_num = int(m_num.group(1)) if m_num else 0
    is_full = any(k in t_low for k in ("full syllabus", "grand", "fst", "all india", "aio", "mock full"))
    is_sprint = "sprint" in t_low or int(test_row.get("total_questions") or 180) <= 60

    sections: dict[str, list[dict[str, Any]]] = {}

    if is_full or (test_num == 0 and not is_sprint):
        # Full NEET UG NCERT Syllabus
        for sec, _, _ in NTA_SECTIONS:
            src = live_bank.get(sec) or []
            if len(src) >= 6:
                sections[sec] = [{"chapter": x["chapter"], "sub_branch": x.get("sub_branch", ""), "count": 0} for x in src[:16]]
            else:
                sections[sec] = [{"chapter": ch, "sub_branch": sb, "count": 0} for ch, sb in NEET_CANONICAL_CHAPTERS[sec][:14]]
        return (
            sections,
            "FULL_SYLLABUS",
            "Complete NEET UG NCERT Syllabus (Class 11 & 12) across Physics, Chemistry, Botany & Zoology.",
        )

    if is_sprint:
        for sec, _, _ in NTA_SECTIONS:
            src = live_bank.get(sec) or []
            if src:
                sections[sec] = [{"chapter": x["chapter"], "sub_branch": x.get("sub_branch", ""), "count": 0} for x in src[:4]]
            else:
                sections[sec] = [{"chapter": ch, "sub_branch": sb, "count": 0} for ch, sb in NEET_CANONICAL_CHAPTERS[sec][:3]]
        return (
            sections,
            "PART_SYLLABUS",
            "High-yield mixed speed sprint covering top-tested NCERT NEET chapters.",
        )

    # Progressive Part-Syllabus slice based on test number (1 -> initial chapters, 2 -> next block, etc.)
    idx_zero = max(0, test_num - 1)
    for sec, _, _ in NTA_SECTIONS:
        pool = live_bank.get(sec) or []
        if len(pool) >= 4:
            chunk_sz = min(4, max(2, len(pool) // 3))
            start = (idx_zero * chunk_sz) % len(pool)
            picked = [pool[(start + k) % len(pool)] for k in range(min(chunk_sz, len(pool)))]
            sections[sec] = [{"chapter": x["chapter"], "sub_branch": x.get("sub_branch", ""), "count": 0} for x in picked]
        else:
            canon = NEET_CANONICAL_CHAPTERS[sec]
            chunk_sz = 3
            start = (idx_zero * chunk_sz) % len(canon)
            picked = [canon[(start + k) % len(canon)] for k in range(chunk_sz)]
            sections[sec] = [{"chapter": ch, "sub_branch": sb, "count": 0} for ch, sb in picked]

    note = f"Part-Syllabus Test #{test_num} · NCERT high-weightage chapters (Owner can customize anytime)."
    return sections, "PART_SYLLABUS", note


def _parse_stored_test_metadata_chapters(test_row: dict[str, Any]) -> tuple[dict[str, list[dict[str, Any]]], list[int]]:
    """Inspect any existing JSON metadata columns on mock_tests without assuming fixed column names."""
    qids: list[int] = []
    for col in ("question_ids_json", "questions_json", "qids_json"):
        raw = test_row.get(col)
        if not raw:
            continue
        try:
            arr = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(arr, list) and arr:
                for item in arr:
                    if isinstance(item, dict) and item.get("id"):
                        qids.append(int(item["id"]))
                    elif str(item).isdigit():
                        qids.append(int(item))
                if qids:
                    break
        except Exception:
            pass

    if qids:
        return _extract_chapters_from_qids(qids), qids

    # Check explicit chapter/subject filter columns (e.g. Custom Tests!)
    grouped: dict[str, list[dict[str, Any]]] = {sec: [] for sec, _, _ in NTA_SECTIONS}
    raw_ch = test_row.get("chapters_json") or test_row.get("syllabus_json") or test_row.get("config_json")
    raw_sub = test_row.get("subjects_json") or test_row.get("subject") or ""
    if raw_ch:
        try:
            obj = json.loads(raw_ch) if isinstance(raw_ch, str) else raw_ch
            if isinstance(obj, dict):
                # Could be {"Physics": [...], ...} or {"chapters": [...], "subjects": [...]}
                if any(k in obj for k in ("Physics", "Chemistry", "Botany", "Zoology", "Mathematics")):
                    for sec, _, _ in NTA_SECTIONS:
                        for c in (obj.get(sec) or []):
                            if isinstance(c, dict) and c.get("chapter"):
                                grouped[sec].append({"chapter": str(c["chapter"]), "sub_branch": str(c.get("sub_branch") or ""), "count": int(c.get("count") or 0)})
                            elif isinstance(c, str) and c.strip():
                                grouped[sec].append({"chapter": c.strip(), "sub_branch": "", "count": 0})
                elif isinstance(obj.get("chapters"), list):
                    subs = obj.get("subjects") or []
                    sec_default = _map_subject_to_nta_section(subs[0] if subs else str(raw_sub))[0]
                    for c in obj["chapters"]:
                        if isinstance(c, str) and c.strip():
                            grouped[sec_default].append({"chapter": c.strip(), "sub_branch": "", "count": 0})
            elif isinstance(obj, list) and obj:
                sec_default = _map_subject_to_nta_section(str(raw_sub))[0]
                for c in obj:
                    if isinstance(c, str) and c.strip():
                        grouped[sec_default].append({"chapter": c.strip(), "sub_branch": "", "count": 0})
        except Exception:
            pass

    return grouped, qids


def _format_syllabus_payload(
    test_row: dict[str, Any],
    sec_map: dict[str, list[dict[str, Any]]],
    *,
    syllabus_type: str,
    summary_note: str,
    is_custom: bool,
    updated_at: str = "",
) -> dict[str, Any]:
    tot_q = int(test_row.get("total_questions") or 180)
    per_sec = max(1, round(tot_q / 4))
    sections_out = []
    total_chapters = 0
    active_sections = []

    for sec_name, ico, col in NTA_SECTIONS:
        chs = sec_map.get(sec_name) or []
        clean_chs = []
        seen = set()
        for item in chs:
            if isinstance(item, dict):
                ch_txt = str(item.get("chapter") or "").strip()
                sb = str(item.get("sub_branch") or "").strip()
                cnt = int(item.get("count") or 0)
            else:
                ch_txt = str(item or "").strip()
                sb = ""
                cnt = 0
            if not ch_txt or ch_txt.lower() in seen:
                continue
            seen.add(ch_txt.lower())
            clean_chs.append({"chapter": ch_txt, "sub_branch": sb, "count": cnt})
        if clean_chs:
            active_sections.append(sec_name)
        total_chapters += len(clean_chs)
        sections_out.append({
            "section": sec_name,
            "icon": ico,
            "color": col,
            "question_quota": sum(x["count"] for x in clean_chs) or per_sec,
            "chapter_count": len(clean_chs),
            "chapters": clean_chs,
        })

    preview_chapters = []
    for s in sections_out:
        if s["chapters"]:
            preview_chapters.append(s["chapters"][0]["chapter"])

    return {
        "test_id": str(test_row.get("id") or ""),
        "title": str(test_row.get("title") or "Mock Test"),
        "batch": str(test_row.get("batch") or ""),
        "badge": str(test_row.get("badge") or "PRACTICE"),
        "total_questions": tot_q,
        "duration_minutes": int(test_row.get("duration_minutes") or 180),
        "max_marks": int(test_row.get("max_marks") or tot_q * 4),
        "syllabus_type": syllabus_type,
        "summary_note": summary_note,
        "is_custom": is_custom,
        "total_chapters": total_chapters,
        "active_sections": active_sections,
        "preview_chapters": preview_chapters[:4],
        "sections": sections_out,
        "updated_at": updated_at,
    }


def _resolve_one_test_syllabus(
    con: sqlite3.Connection,
    test_row: dict[str, Any],
    live_bank: dict[str, list[dict[str, Any]]],
    custom_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    tid = str(test_row.get("id") or "")

    # 1) Owner Custom Saved Syllabus
    if tid in custom_map:
        c = custom_map[tid]
        try:
            parsed = json.loads(c.get("syllabus_json") or "{}")
            if isinstance(parsed, dict):
                return _format_syllabus_payload(
                    test_row,
                    parsed,
                    syllabus_type=str(c.get("syllabus_type") or "CUSTOM"),
                    summary_note=str(c.get("summary_note") or ""),
                    is_custom=True,
                    updated_at=str(c.get("updated_at") or ""),
                )
        except Exception:
            pass

    # 2) Stored question IDs / custom chapters on mock_tests row
    meta_sec, qids = _parse_stored_test_metadata_chapters(test_row)
    if any(meta_sec.values()):
        note = "Auto-extracted directly from this test's verified chapters."
        return _format_syllabus_payload(
            test_row,
            meta_sec,
            syllabus_type="CHAPTER_TEST" if sum(len(v) for v in meta_sec.values()) <= 16 else "FULL_SYLLABUS",
            summary_note=note,
            is_custom=False,
        )

    # 3) Check if any submitted/active mock_attempt for this test has stored question IDs
    try:
        att_cols = {r[1] for r in con.execute("PRAGMA table_info(mock_attempts)").fetchall()}
        qcol = next((c for c in ("question_ids_json", "questions_json") if c in att_cols), None)
        if qcol:
            arow = con.execute(
                f"SELECT {qcol} FROM mock_attempts WHERE test_id=? AND {qcol} IS NOT NULL AND {qcol} != '' ORDER BY id DESC LIMIT 1",
                (tid,),
            ).fetchone()
            if arow and arow[0]:
                arr = json.loads(arow[0])
                ids = [int(x["id"]) if isinstance(x, dict) and x.get("id") else int(x) for x in arr if (isinstance(x, dict) and x.get("id")) or str(x).isdigit()]
                att_sec = _extract_chapters_from_qids(ids)
                if any(att_sec.values()):
                    return _format_syllabus_payload(
                        test_row,
                        att_sec,
                        syllabus_type="FULL_SYLLABUS" if sum(len(v) for v in att_sec.values()) > 18 else "PART_SYLLABUS",
                        summary_note="Synced from verified NTA test paper chapters.",
                        is_custom=False,
                    )
    except Exception:
        pass

    # 4) Intelligent NCERT NEET Syllabus Mapping (Part-Syllabus vs Full-Syllabus)
    sec_map, s_type, note = _infer_default_syllabus_for_test(test_row, live_bank)
    return _format_syllabus_payload(test_row, sec_map, syllabus_type=s_type, summary_note=note, is_custom=False)


def get_all_mock_syllabi_summary() -> dict[str, Any]:
    now_t = time.time()
    if _SYLLABUS_CACHE["data"] is not None and (now_t - _SYLLABUS_CACHE["ts"]) < 60:
        return _SYLLABUS_CACHE["data"]

    live_bank = _fetch_live_bank_chapters_grouped()
    con = db._connect_app()
    by_id: dict[str, Any] = {}
    by_title: dict[str, Any] = {}
    try:
        ensure_syllabus_table(con)
        custom_map = {str(r["test_id"]): dict(r) for r in con.execute("SELECT * FROM mock_test_syllabus").fetchall()}
        has_mt = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mock_tests'").fetchone()
        if has_mt:
            rows = con.execute("SELECT * FROM mock_tests ORDER BY id ASC").fetchall()
            for r in rows:
                d = dict(r)
                payload = _resolve_one_test_syllabus(con, d, live_bank, custom_map)
                tid = payload["test_id"]
                tkey = payload["title"].strip().lower()
                compact = {
                    "test_id": tid,
                    "title": payload["title"],
                    "syllabus_type": payload["syllabus_type"],
                    "is_custom": payload["is_custom"],
                    "total_chapters": payload["total_chapters"],
                    "active_sections": payload["active_sections"],
                    "preview_chapters": payload["preview_chapters"],
                    "summary_note": payload["summary_note"],
                }
                by_id[tid] = compact
                by_title[tkey] = compact
    finally:
        con.close()

    res = {"ok": True, "by_id": by_id, "by_title": by_title, "count": len(by_id)}
    _SYLLABUS_CACHE["ts"] = now_t
    _SYLLABUS_CACHE["data"] = res
    return res


def get_mock_test_syllabus(test_id_or_title: str) -> dict[str, Any]:
    key = str(test_id_or_title or "").strip()
    if not key:
        raise ValueError("Missing test_id")
    live_bank = _fetch_live_bank_chapters_grouped()
    con = db._connect_app()
    try:
        ensure_syllabus_table(con)
        custom_map = {str(r["test_id"]): dict(r) for r in con.execute("SELECT * FROM mock_test_syllabus").fetchall()}
        row = con.execute("SELECT * FROM mock_tests WHERE CAST(id AS TEXT)=?", (key,)).fetchone()
        if not row:
            row = con.execute("SELECT * FROM mock_tests WHERE LOWER(TRIM(title))=?", (key.lower(),)).fetchone()
        if not row:
            raise ValueError(f"Mock test '{key}' not found")
        return _resolve_one_test_syllabus(con, dict(row), live_bank, custom_map)
    finally:
        con.close()


def save_owner_mock_syllabus(
    owner_id: int,
    test_id: str,
    *,
    sections_map: dict[str, list[Any]],
    summary_note: str = "",
    syllabus_type: str = "CUSTOM",
) -> dict[str, Any]:
    tid = str(test_id or "").strip()
    if not tid:
        raise ValueError("test_id is required")

    cleaned: dict[str, list[dict[str, Any]]] = {}
    for sec, _, _ in NTA_SECTIONS:
        raw_list = sections_map.get(sec) or []
        seen = set()
        out_list = []
        for item in raw_list:
            if isinstance(item, dict):
                ch = str(item.get("chapter") or "").strip()
                sb = str(item.get("sub_branch") or "").strip()
                cnt = int(item.get("count") or 0)
            else:
                ch = str(item or "").strip()
                sb = ""
                cnt = 0
            if not ch or ch.lower() in seen:
                continue
            seen.add(ch.lower())
            out_list.append({"chapter": ch[:120], "sub_branch": sb[:32], "count": cnt})
        cleaned[sec] = out_list

    s_type = str(syllabus_type or "CUSTOM").strip().upper()
    if s_type not in ("CUSTOM", "FULL_SYLLABUS", "PART_SYLLABUS", "CHAPTER_TEST"):
        s_type = "CUSTOM"

    con = db._connect_app()
    try:
        ensure_syllabus_table(con)
        con.execute(
            """
            INSERT INTO mock_test_syllabus (test_id, syllabus_json, summary_note, syllabus_type, is_custom, updated_by, updated_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            ON CONFLICT(test_id) DO UPDATE SET
                syllabus_json=excluded.syllabus_json,
                summary_note=excluded.summary_note,
                syllabus_type=excluded.syllabus_type,
                is_custom=1,
                updated_by=excluded.updated_by,
                updated_at=excluded.updated_at
            """,
            (tid, json.dumps(cleaned, ensure_ascii=False), str(summary_note or "").strip()[:260], s_type, int(owner_id), _now_iso()),
        )
        con.commit()
    finally:
        con.close()

    invalidate_syllabus_cache()
    return get_mock_test_syllabus(tid)


def reset_owner_mock_syllabus(test_id: str) -> dict[str, Any]:
    tid = str(test_id or "").strip()
    con = db._connect_app()
    try:
        ensure_syllabus_table(con)
        con.execute("DELETE FROM mock_test_syllabus WHERE test_id=?", (tid,))
        con.commit()
    finally:
        con.close()
    invalidate_syllabus_cache()
    return get_mock_test_syllabus(tid)


def get_syllabus_builder_catalog() -> dict[str, Any]:
    live = _fetch_live_bank_chapters_grouped()
    out_sections = []
    for sec, ico, col in NTA_SECTIONS:
        seen = set()
        chs = []
        # Include all live quiz_bot.db chapters first, then append any missing NCERT canonical chapters
        for x in live.get(sec) or []:
            k = x["chapter"].lower()
            if k not in seen:
                seen.add(k)
                chs.append({"chapter": x["chapter"], "sub_branch": x.get("sub_branch", ""), "bank_count": x.get("bank_count", 0)})
        for cname, sb in NEET_CANONICAL_CHAPTERS[sec]:
            if cname.lower() not in seen:
                seen.add(cname.lower())
                chs.append({"chapter": cname, "sub_branch": sb, "bank_count": 0})
        out_sections.append({"section": sec, "icon": ico, "color": col, "chapters": chs})
    return {"ok": True, "sections": out_sections}

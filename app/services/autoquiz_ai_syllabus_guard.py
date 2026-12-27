# -*- coding: utf-8 -*-
"""ELISHA AutoQuiz Weekly AI Syllabus Planner (v2.0) & Advanced AI Safety Guard.

Fixes Physics vs Physical Chemistry subject matching permanently and provides a
1-screen Weekly Subject Planner: select subjects for MON-SUN once, and chapters
auto-filter from upcoming Yakeen 2.0, Yakeen RTS (NRTS), and Yakeen 3.0 test syllabi
every week automatically.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime
from difflib import SequenceMatcher
import hashlib
import html
import json
import logging
import os
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any
from urllib import request as urllib_request
from zoneinfo import ZoneInfo

from sqlalchemy import text
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
BATCH_SYLLABI_FILE = ROOT_DIR / "app" / "handlers" / "data" / "batch_syllabi.json"

DAYS_ORDER = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
VALID_MODES = ("manual", "hybrid", "ai_full")
MODE_LABELS = {
    "manual": "✍️ Manual (Subject + Chapters)",
    "hybrid": "🗓 Weekly Auto-Syllabus (Your Subjects + Auto Chapters)",
    "ai_full": "🤖 Full AI (Auto Subjects + Auto Chapters)",
}
MODE_SHORT = {
    "manual": "Manual",
    "hybrid": "Weekly Auto",
    "ai_full": "Full AI",
}

BATCH_KEYS = ("yakeen2", "rts", "yakeen3")
BATCH_LABELS = {
    "yakeen2": "Yakeen 2.0",
    "rts": "Yakeen RTS",
    "yakeen3": "Yakeen 3.0",
}

CANONICAL_SUBJECTS = ("Physics", "Chemistry", "Botany", "Zoology", "Mathematics")
CHEM_BRANCH_SUBJECTS = ("Physical Chemistry", "Organic Chemistry", "Inorganic Chemistry")
VALID_OPTIONS = ("A", "B", "C", "D")

BALANCED_WEEK_PRESET: dict[str, list[str]] = {
    "MON": ["Physics", "Botany"],
    "TUE": ["Chemistry", "Zoology"],
    "WED": ["Physics", "Chemistry"],
    "THU": ["Botany", "Zoology"],
    "FRI": ["Physics", "Botany"],
    "SAT": ["Chemistry", "Zoology"],
    "SUN": ["Physics", "Chemistry", "Botany", "Zoology", "Mathematics"],
}

_SLOT_LOCKS: dict[str, asyncio.Lock] = {}
# Cache so daily scheduler auto-sync runs only once per (group, date, config_sig)
_DAILY_SYNC_CACHE: dict[str, str] = {}


def get_slot_lock(chat_id: int | str, slot: str) -> asyncio.Lock:
    key = f"{chat_id}:{slot}"
    lock = _SLOT_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _SLOT_LOCKS[key] = lock
    if len(_SLOT_LOCKS) > 256:
        for k in list(_SLOT_LOCKS.keys())[:128]:
            if not _SLOT_LOCKS[k].locked():
                _SLOT_LOCKS.pop(k, None)
    return lock


# ==============================================================================
# 1. STRICT SUBJECT BUCKETING & CHAPTER MATCHING (ZERO CROSS-CONTAMINATION!)
# ==============================================================================
def _norm_token(s: str) -> str:
    s = (s or "").lower().strip()
    s = s.replace("&", " and ")
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _chem_subbranch(raw: str) -> str | None:
    """Detect specific chemistry sub-branch. Checks inorganic BEFORE organic."""
    low = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if not low:
        return None
    if "inorganic" in low or low == "ioc":
        return "inorganic"
    if "organic" in low or low == "oc":
        return "organic"
    if ("physical" in low and "chem" in low) or low in ("pc", "phys chem", "physical chem"):
        return "physical"
    return None


def _norm_subject_bucket(raw: str) -> str | None:
    """Map subject string into strict canonical NEET bucket.
    CRITICAL: Always checks Chemistry/Organic/Inorganic BEFORE Physics so
    'Physical Chemistry' is NEVER misclassified as 'Physics'."""
    low = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if not low:
        return None
    # 1) Chemistry & all sub-branches FIRST
    if "chem" in low or "inorganic" in low or "organic" in low or low in ("pc", "oc", "ioc"):
        return "Chemistry"
    # 2) Botany / Zoology / Biology
    if "botan" in low:
        return "Botany"
    if "zool" in low:
        return "Zoology"
    if "bio" in low:
        return "Biology"
    # 3) Strictly Physics (never chemistry, never physiology)
    if re.search(r"\bphysics\b", low) or low in ("phy", "phys"):
        return "Physics"
    if "phys" in low and "chem" not in low and "physiolog" not in low:
        return "Physics"
    return raw.strip().title()


def _subject_matches(db_subject: str, selected_subject: str) -> bool:
    """Strict subject filter between question_bank.subject and user-selected subject."""
    s_db = re.sub(r"\s+", " ", (db_subject or "").strip().lower())
    s_sel = re.sub(r"\s+", " ", (selected_subject or "").strip().lower())
    if not s_db or not s_sel:
        return False

    b_db = _norm_subject_bucket(s_db)
    b_sel = _norm_subject_bucket(s_sel)

    # Hard block: Physics NEVER matches Chemistry (including Physical Chemistry)
    if b_sel == "Physics":
        return b_db == "Physics"
    if b_db == "Physics":
        return b_sel == "Physics"

    # Specific chemistry branch selected (Physical / Organic / Inorganic Chemistry)
    sel_branch = _chem_subbranch(s_sel)
    db_branch = _chem_subbranch(s_db)
    if sel_branch is not None:
        if b_db != "Chemistry":
            return False
        # If DB has sub-branches, match ONLY that exact sub-branch; generic "Chemistry" allowed only if no branch tag
        return db_branch == sel_branch

    # Generic "Chemistry" selected -> matches Chemistry + Physical/Organic/Inorganic Chemistry
    if b_sel == "Chemistry":
        return b_db == "Chemistry"

    # Biology -> matches Botany, Zoology, Biology
    if b_sel == "Biology":
        return b_db in ("Botany", "Zoology", "Biology")

    if b_sel in ("Botany", "Zoology"):
        return b_db == b_sel

    return s_db == s_sel or (b_db is not None and b_db == b_sel)


# Common NEET chapter aliases for cleaner syllabus -> question_bank mapping
_CHAPTER_SYNONYMS: dict[str, tuple[str, ...]] = {
    "basic maths": ("mathematical tools", "basic mathematics", "vectors", "calculus"),
    "some basic concept of chemistry": ("mole concept", "some basic concepts of chemistry"),
    "motion in a straight line": ("kinematics 1d", "motion in one dimension", "rectilinear motion"),
    "motion in a plane": ("kinematics 2d", "projectile motion", "motion in two dimension"),
    "structural organization in animals": ("animal tissues", "structural organisation in animals", "frog", "cockroach"),
    "cell the unit of life": ("cell unit of life", "cell structure"),
    "biological classification": ("five kingdom", "kingdom monera", "protista", "fungi"),
    "classification of elements": ("periodic table", "periodicity in properties"),
    "chemical bonding": ("chemical bonding and molecular structure",),
    "work energy and power": ("work power and energy", "work energy power"),
    "system of particles": ("rotational motion", "centre of mass", "center of mass"),
    "human reproduction": ("reproduction in humans",),
    "breathing and exchange of gases": ("respiratory system", "human respiration"),
    "body fluids and circulation": ("circulatory system", "blood and circulation"),
}


def _expand_chapter_aliases(ch: str) -> list[str]:
    norm = _norm_token(ch)
    out = [norm]
    for canon, alts in _CHAPTER_SYNONYMS.items():
        if canon in norm or any(a in norm for a in alts):
            out.append(canon)
            out.extend(alts)
    return list(dict.fromkeys(x for x in out if x))


def _chapter_similarity(syllabus_ch: str, bank_ch: str) -> float:
    b = _norm_token(bank_ch)
    if not b:
        return 0.0
    best = 0.0
    stop = {
        "the", "of", "in", "and", "to", "a", "an", "unit", "chapter",
        "complete", "part", "class", "neet", "ncert", "notes", "test",
    }
    tb = {w for w in b.split() if len(w) > 2 and w not in stop}

    for a in _expand_chapter_aliases(syllabus_ch):
        if a == b:
            return 1.0
        if a in b or b in a:
            shorter = min(len(a), len(b))
            longer = max(len(a), len(b))
            if shorter >= 5:
                best = max(best, 0.86 + 0.12 * (shorter / longer))
        ta = {w for w in a.split() if len(w) > 2 and w not in stop}
        if ta and tb:
            inter = len(ta & tb)
            if inter > 0:
                cov = inter / min(len(ta), len(tb))
                if inter >= 2:
                    cov = max(cov, 0.80)
                best = max(best, cov * 0.92)
        best = max(best, SequenceMatcher(None, a, b).ratio())
    return best


def _parse_iso_date(raw: Any) -> date | None:
    txt = str(raw or "").strip()
    if not txt:
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", txt)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%B %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(txt, fmt).date()
        except ValueError:
            continue
    return None


# ==============================================================================
# 2. UPCOMING SYLLABUS EXTRACTOR (YAKEEN 2.0, RTS / NRTS, YAKEEN 3.0)
# ==============================================================================
def _load_yakeen2_upcoming(today: date) -> list[dict[str, Any]]:
    try:
        from app.handlers import yakeen as yk
        tests = getattr(yk, "YAKEEN_TESTS", []) or []
    except Exception as exc:
        logger.warning("Could not load YAKEEN_TESTS: %s", exc)
        return []

    parsed: list[dict[str, Any]] = []
    for item in tests:
        if not isinstance(item, dict):
            continue
        d = _parse_iso_date(item.get("date"))
        if not d:
            continue
        subj_map = {
            "Physics": [str(x).strip() for x in (item.get("physics") or []) if str(x).strip()],
            "Chemistry": [str(x).strip() for x in (item.get("chemistry") or []) if str(x).strip()],
            "Botany": [str(x).strip() for x in (item.get("botany") or []) if str(x).strip()],
            "Zoology": [str(x).strip() for x in (item.get("zoology") or []) if str(x).strip()],
        }
        if not any(subj_map.values()):
            continue
        parsed.append({
            "batch": "yakeen2",
            "batch_label": "Yakeen 2.0",
            "date": d,
            "date_str": d.isoformat(),
            "name": str(item.get("name") or "Yakeen 2.0 Test"),
            "type": str(item.get("type") or "Test"),
            "subjects": subj_map,
        })

    parsed.sort(key=lambda x: x["date"])
    upcoming = [x for x in parsed if x["date"] >= today]
    return upcoming[:2] if upcoming else parsed[-1:]


def _load_rts_upcoming(today: date) -> list[dict[str, Any]]:
    try:
        from app.handlers import yakeen as yk
        tests = getattr(yk, "NRTS_TESTS", []) or []
        syllabus_map = getattr(yk, "NRTS_SYLLABUS", {}) or {}
    except Exception as exc:
        logger.warning("Could not load NRTS_TESTS/NRTS_SYLLABUS: %s", exc)
        return []

    parsed: list[dict[str, Any]] = []
    for item in tests:
        if not isinstance(item, dict):
            continue
        d_str = str(item.get("date") or "").strip()
        d = _parse_iso_date(d_str)
        if not d:
            continue
        syl = syllabus_map.get(d_str) or syllabus_map.get(d.isoformat()) or item
        if not isinstance(syl, dict):
            continue
        subj_map = {
            "Physics": [str(x).strip() for x in (syl.get("physics") or []) if str(x).strip()],
            "Chemistry": [str(x).strip() for x in (syl.get("chemistry") or []) if str(x).strip()],
            "Botany": [str(x).strip() for x in (syl.get("botany") or []) if str(x).strip()],
            "Zoology": [str(x).strip() for x in (syl.get("zoology") or []) if str(x).strip()],
        }
        if not any(subj_map.values()):
            continue
        parsed.append({
            "batch": "rts",
            "batch_label": "Yakeen RTS",
            "date": d,
            "date_str": d.isoformat(),
            "name": str(item.get("name") or "Yakeen RTS Test"),
            "type": str(item.get("type") or "Real Test"),
            "subjects": subj_map,
        })

    parsed.sort(key=lambda x: x["date"])
    upcoming = [x for x in parsed if x["date"] >= today]
    return upcoming[:2] if upcoming else parsed[-1:]


def _extract_yakeen3_subjects_from_test(test_obj: dict[str, Any], bank_catalog: dict[str, list[str]]) -> dict[str, list[str]]:
    """Extract subject->chapters from batch_syllabi.json cleanly (never dumps unknown lines into Physics)."""
    subj_map: dict[str, list[str]] = {s: [] for s in CANONICAL_SUBJECTS}

    for key_l, canon in (("physics", "Physics"), ("chemistry", "Chemistry"), ("botany", "Botany"), ("zoology", "Zoology")):
        vals = test_obj.get(key_l) or test_obj.get(canon)
        if isinstance(vals, list):
            subj_map[canon].extend(str(v).strip() for v in vals if str(v).strip())

    sections = test_obj.get("sections") or []
    raw_lines: list[str] = []
    if isinstance(sections, list):
        for sec in sections:
            if isinstance(sec, (list, tuple)) and len(sec) >= 2:
                sec_name = str(sec[0] or "").strip()
                lines = sec[1] if isinstance(sec[1], list) else [str(sec[1])]
                bucket = _norm_subject_bucket(sec_name)
                if bucket in CANONICAL_SUBJECTS:
                    for ln in lines:
                        txt = str(ln).strip()
                        if len(txt) >= 3:
                            subj_map[bucket].append(txt)
                else:
                    for ln in lines:
                        txt = str(ln).strip()
                        if txt:
                            raw_lines.append(txt)
            elif isinstance(sec, dict):
                for k, v in sec.items():
                    bucket = _norm_subject_bucket(str(k))
                    if bucket in CANONICAL_SUBJECTS and isinstance(v, list):
                        subj_map[bucket].extend(str(x).strip() for x in v if str(x).strip())

    if raw_lines and not any(subj_map.values()):
        blob = " \n ".join(raw_lines)
        blob_norm = _norm_token(blob)
        for db_sub, ch_list in bank_catalog.items():
            bucket = _norm_subject_bucket(db_sub)
            if bucket not in CANONICAL_SUBJECTS:
                continue
            for ch in ch_list:
                ch_norm = _norm_token(ch)
                if len(ch_norm) < 4:
                    continue
                if ch_norm in blob_norm:
                    if ch not in subj_map[bucket]:
                        subj_map[bucket].append(ch)
                else:
                    for ln in raw_lines:
                        if _chapter_similarity(ln, ch) >= 0.80:
                            if ch not in subj_map[bucket]:
                                subj_map[bucket].append(ch)
                            break

    return subj_map


def _load_yakeen3_upcoming(today: date, bank_catalog: dict[str, list[str]]) -> list[dict[str, Any]]:
    if not BATCH_SYLLABI_FILE.exists():
        return []
    try:
        data = json.loads(BATCH_SYLLABI_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read batch_syllabi.json: %s", exc)
        return []

    batches = data.get("batches") if isinstance(data, dict) else {}
    if not isinstance(batches, dict):
        return []

    y3 = batches.get("yakeen3") or batches.get("yakeen_3") or batches.get("yakeen3_0")
    if not isinstance(y3, dict):
        return []
    tests = y3.get("tests") or []
    if not isinstance(tests, list):
        return []

    parsed: list[dict[str, Any]] = []
    for t in tests:
        if not isinstance(t, dict):
            continue
        d = _parse_iso_date(t.get("test_date") or t.get("date"))
        if not d:
            continue
        subj_map = _extract_yakeen3_subjects_from_test(t, bank_catalog)
        if not any(subj_map.values()):
            continue
        parsed.append({
            "batch": "yakeen3",
            "batch_label": "Yakeen 3.0",
            "date": d,
            "date_str": d.isoformat(),
            "name": str(t.get("test_name") or t.get("name") or "Yakeen 3.0 Test"),
            "type": str(t.get("test_type") or t.get("type") or "Part Test"),
            "subjects": subj_map,
        })

    parsed.sort(key=lambda x: x["date"])
    upcoming = [x for x in parsed if x["date"] >= today]
    return upcoming[:2] if upcoming else parsed[-1:]


def get_upcoming_syllabus_tests(
    *,
    active_batches: list[str] | None = None,
    ref_date: date | None = None,
    bank_catalog: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Return sorted upcoming test records for Yakeen 2.0, RTS, and Yakeen 3.0."""
    today = ref_date or datetime.now(IST).date()
    batches = [b for b in (active_batches or list(BATCH_KEYS)) if b in BATCH_KEYS]
    if not batches:
        batches = list(BATCH_KEYS)

    catalog = bank_catalog or {}
    out: list[dict[str, Any]] = []
    if "yakeen2" in batches:
        out.extend(_load_yakeen2_upcoming(today))
    if "rts" in batches:
        out.extend(_load_rts_upcoming(today))
    if "yakeen3" in batches:
        out.extend(_load_yakeen3_upcoming(today, catalog))
    out.sort(key=lambda x: x["date"])
    return out


# ==============================================================================
# 3. GROQ / AI HELPER (SYLLABUS MATCHING + QUESTION VERIFICATION)
# ==============================================================================
def _legacy_get_groq_keys() -> list[str]:
    keys: list[str] = []
    for env_name in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            for part in re.split(r"[,;\s]+", val):
                p = part.strip().strip('"').strip("'")
                if p and p not in keys:
                    keys.append(p)
    env_file = ROOT_DIR / ".env"
    if env_file.is_file():
        try:
            for raw in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() in ("GROQ_API_KEY", "GROQ_API_KEYS", "GROQ_BACKUP_KEY"):
                    for part in re.split(r"[,;\s]+", v.strip().strip('"').strip("'")):
                        p = part.strip()
                        if p and p not in keys:
                            keys.append(p)
        except Exception:
            pass
    return keys


def _legacy_groq_json_call_sync(system_prompt: str, user_prompt: str, timeout_s: float = 8.0, max_tokens: int = 350) -> dict[str, Any] | None:
    keys = _get_groq_keys()
    if not keys:
        return None
    model = (os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile").strip()
    payload = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    raw_bytes = json.dumps(payload).encode("utf-8")
    for key in keys[:3]:
        req = urllib_request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=raw_bytes,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "ELISHA-AutoQuiz-AISyllabus/2.1",
            },
            method="POST",
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.I).strip()
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue
    return None


async def _fetch_bank_catalog(session_factory) -> dict[str, list[str]]:
    """Return {db_subject: [chapter1, chapter2, ...]} ordered by question count desc."""
    catalog: dict[str, list[str]] = {}
    if session_factory is None:
        return catalog
    try:
        async with session_factory() as session:
            rows = (
                await session.execute(
                    text(
                        "SELECT subject, chapter, COUNT(*) AS cnt "
                        "FROM question_bank "
                        "WHERE subject IS NOT NULL AND TRIM(subject) != '' "
                        "  AND chapter IS NOT NULL AND TRIM(chapter) != '' "
                        "GROUP BY subject, chapter "
                        "ORDER BY subject ASC, cnt DESC, chapter ASC"
                    )
                )
            ).all()
        for sub, ch, _cnt in rows:
            s = str(sub).strip()
            c = str(ch).strip()
            if s and c:
                catalog.setdefault(s, []).append(c)
    except Exception as exc:
        logger.warning("_fetch_bank_catalog failed: %s", exc)
    return catalog


async def _ai_map_syllabus_chapters(
    syllabus_chapters: list[str],
    candidate_bank_items: list[tuple[str, str]],
    max_pick: int = 4,
    *,
    selected_subject: str = "",
) -> list[dict[str, str]]:
    """Map upcoming syllabus chapters strictly to already subject-filtered DB items."""
    # Double-enforce strict subject boundary so cross-subject leakage is impossible
    if selected_subject:
        candidate_bank_items = [
            (s, c) for (s, c) in candidate_bank_items if _subject_matches(s, selected_subject)
        ]
    if not candidate_bank_items:
        return []
    if not syllabus_chapters:
        return [{"subject": s, "chapter": c} for s, c in candidate_bank_items[:max_pick]]

    # 1) High-precision deterministic scoring (prioritizes earlier/nearest upcoming chapters slightly)
    scored: list[tuple[float, str, str]] = []
    for db_sub, db_ch in candidate_bank_items:
        best = 0.0
        for idx, sc in enumerate(syllabus_chapters):
            sim = _chapter_similarity(sc, db_ch)
            # Slight priority boost for chapters from the nearest upcoming test
            bonus = 0.03 if idx < 5 else 0.0
            if sim >= 0.64:
                best = max(best, sim + bonus)
        if best >= 0.64:
            scored.append((best, db_sub, db_ch))
    scored.sort(key=lambda x: x[0], reverse=True)

    picked: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for _score, s, c in scored:
        key = (s.lower(), c.lower())
        if key not in seen:
            seen.add(key)
            picked.append({"subject": s, "chapter": c})
        if len(picked) >= max_pick:
            break

    if picked:
        return picked

    # 2) AI semantic fallback strictly inside the pre-filtered subject candidates
    try:
        bank_lines = [f"{i}: {s} | {c}" for i, (s, c) in enumerate(candidate_bank_items[:60])]
        sys_p = (
            f"You map NEET {selected_subject or 'subject'} upcoming test syllabus chapters to exact database chapter indices. "
            'Return JSON only: {"indices": [0, 2]} with up to 4 best matching indices from the provided list ONLY.'
        )
        usr_p = (
            "Upcoming Test Syllabus:\n- "
            + "\n- ".join(syllabus_chapters[:20])
            + "\n\nAvailable Question Bank Chapters:\n"
            + "\n".join(bank_lines)
        )
        ai_res = await asyncio.wait_for(
            asyncio.to_thread(_groq_json_call_sync, sys_p, usr_p, 7.0, 120),
            timeout=8.5,
        )
        if isinstance(ai_res, dict) and isinstance(ai_res.get("indices"), list):
            for idx in ai_res["indices"]:
                if isinstance(idx, int) and 0 <= idx < len(candidate_bank_items):
                    s, c = candidate_bank_items[idx]
                    key = (s.lower(), c.lower())
                    if key not in seen:
                        seen.add(key)
                        picked.append({"subject": s, "chapter": c})
                if len(picked) >= max_pick:
                    break
    except Exception as exc:
        logger.info("AI chapter semantic mapping skipped: %s", exc)

    if picked:
        return picked

    # 3) Safe fallback strictly inside this subject
    return [{"subject": s, "chapter": c} for s, c in candidate_bank_items[:max(1, min(2, max_pick))]]


# ==============================================================================
# 4. EFFECTIVE DAY ITEMS RESOLVER & AUTOMATIC WEEKLY SYNC
# ==============================================================================
async def resolve_effective_day_items(
    session_factory,
    gcfg: dict[str, Any],
    day: str,
    *,
    target_time: datetime | None = None,
    bank_catalog: dict[str, list[str]] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    mode = str(gcfg.get("syllabus_mode") or "manual").strip().lower()
    if mode not in VALID_MODES:
        mode = "manual"
    batches = list(gcfg.get("syllabus_batches") or BATCH_KEYS)

    raw_day = (gcfg.get("schedule") or {}).get(day)
    manual_items: list[dict[str, str]] = []
    if isinstance(raw_day, dict) and isinstance(raw_day.get("items"), list):
        manual_items = [
            {"subject": str(x["subject"]).strip(), "chapter": str(x["chapter"]).strip()}
            for x in raw_day["items"]
            if isinstance(x, dict) and x.get("subject") and x.get("chapter")
        ]

    if mode == "manual":
        return manual_items, {
            "mode": "manual",
            "source_note": "Manual Schedule",
            "upcoming_tests": [],
        }

    ref_date = (
        target_time.astimezone(IST).date()
        if (target_time and target_time.tzinfo)
        else (target_time.date() if target_time else datetime.now(IST).date())
    )
    catalog = bank_catalog if bank_catalog is not None else await _fetch_bank_catalog(session_factory)
    upcoming_tests = get_upcoming_syllabus_tests(
        active_batches=batches,
        ref_date=ref_date,
        bank_catalog=catalog,
    )

    syl_by_subj: dict[str, list[str]] = {s: [] for s in CANONICAL_SUBJECTS}
    test_names: list[str] = []
    for t in upcoming_tests:
        test_names.append(f"{t['batch_label']}: {t['name']} ({t['date_str']})")
        for s_name, chs in (t.get("subjects") or {}).items():
            b = _norm_subject_bucket(s_name)
            if b in syl_by_subj:
                for ch in chs:
                    if ch not in syl_by_subj[b]:
                        syl_by_subj[b].append(ch)

    if mode == "hybrid":
        day_subjects_map = gcfg.get("day_subjects") or {}
        chosen_subjects = [str(s).strip() for s in (day_subjects_map.get(day) or []) if str(s).strip()]
        if not chosen_subjects:
            return [], {
                "mode": "hybrid",
                "source_note": "OFF (No subjects selected for this day)",
                "upcoming_tests": test_names[:4],
                "chosen_subjects": [],
            }

        resolved: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        per_subj_limit = max(2, min(4, 6 // max(1, len(chosen_subjects))))

        for sub in chosen_subjects:
            bucket = _norm_subject_bucket(sub) or sub
            candidates: list[tuple[str, str]] = []
            for db_sub, chs in catalog.items():
                if _subject_matches(db_sub, sub):
                    for ch in chs:
                        candidates.append((db_sub, ch))

            if bucket == "Biology":
                syl_chs = syl_by_subj.get("Botany", []) + syl_by_subj.get("Zoology", [])
            else:
                syl_chs = list(syl_by_subj.get(bucket, []))

            mapped = await _ai_map_syllabus_chapters(
                syl_chs,
                candidates,
                max_pick=per_subj_limit,
                selected_subject=sub,
            )
            for m in mapped:
                k = (m["subject"].lower(), m["chapter"].lower())
                if k not in seen:
                    seen.add(k)
                    resolved.append(m)

        return resolved, {
            "mode": "hybrid",
            "source_note": f"Weekly Auto ({', '.join(chosen_subjects)})",
            "upcoming_tests": test_names[:4],
            "chosen_subjects": chosen_subjects,
        }

    # mode == "ai_full"
    day_idx = DAYS_ORDER.index(day) if day in DAYS_ORDER else 0
    target_subjects = BALANCED_WEEK_PRESET[DAYS_ORDER[day_idx]]

    resolved = []
    seen = set()
    per_subj_limit = 2 if len(target_subjects) >= 3 else 3
    for sub in target_subjects:
        candidates = []
        for db_sub, chs in catalog.items():
            if _subject_matches(db_sub, sub):
                for ch in chs:
                    candidates.append((db_sub, ch))
        syl_chs = list(syl_by_subj.get(sub, []))
        mapped = await _ai_map_syllabus_chapters(
            syl_chs,
            candidates,
            max_pick=per_subj_limit,
            selected_subject=sub,
        )
        for m in mapped:
            k = (m["subject"].lower(), m["chapter"].lower())
            if k not in seen:
                seen.add(k)
                resolved.append(m)

    return resolved, {
        "mode": "ai_full",
        "source_note": f"Full AI ({', '.join(target_subjects)})",
        "upcoming_tests": test_names[:4],
        "chosen_subjects": target_subjects,
    }


async def sync_days_into_schedule(
    session_factory,
    save_root_fn,
    gkey: str,
    gcfg: dict[str, Any],
    days: tuple[str, ...] | list[str] = DAYS_ORDER,
) -> dict[str, list[dict[str, str]]]:
    """Resolve and persist fresh upcoming-syllabus chapters into schedule[day]['items']."""
    catalog = await _fetch_bank_catalog(session_factory)
    synced: dict[str, list[dict[str, str]]] = {}
    for d in days:
        items, _ = await resolve_effective_day_items(
            session_factory, gcfg, d, bank_catalog=catalog
        )
        synced[d] = items

    def _mut(root):
        g = (root.get("groups") or {}).get(gkey)
        if not g:
            return
        sch = g.setdefault("schedule", {})
        for d, items in synced.items():
            sch[d] = {"items": items}

    await save_root_fn(_mut)
    return synced


async def ensure_weekly_auto_syllabus_synced_for_today(
    session_factory,
    get_config_fn,
    save_root_fn,
) -> None:
    """Runs once per day per group inside check_due_autoquiz_daily so weekly quizzes
    and morning alerts ALWAYS have fresh upcoming Yakeen 2.0 / RTS / 3.0 chapters."""
    try:
        root = await get_config_fn()
    except Exception:
        return
    groups = root.get("groups") or {}
    if not groups:
        return

    today_dt = datetime.now(IST)
    today_iso = today_dt.date().isoformat()
    today_day = DAYS_ORDER[today_dt.weekday()]

    catalog: dict[str, list[str]] | None = None
    updates: dict[str, list[dict[str, str]]] = {}

    for gkey, gcfg in groups.items():
        if not isinstance(gcfg, dict) or not gcfg.get("enabled"):
            continue
        mode = str(gcfg.get("syllabus_mode") or "manual").lower()
        if mode not in ("hybrid", "ai_full"):
            continue
        sig_payload = json.dumps(
            {
                "date": today_iso,
                "mode": mode,
                "batches": gcfg.get("syllabus_batches") or list(BATCH_KEYS),
                "subs": (gcfg.get("day_subjects") or {}).get(today_day) or [],
            },
            sort_keys=True,
        )
        sig = hashlib.md5(sig_payload.encode("utf-8")).hexdigest()
        if _DAILY_SYNC_CACHE.get(str(gkey)) == sig:
            continue

        if catalog is None:
            catalog = await _fetch_bank_catalog(session_factory)
        items, _ = await resolve_effective_day_items(
            session_factory,
            gcfg,
            today_day,
            target_time=today_dt,
            bank_catalog=catalog,
        )
        updates[str(gkey)] = items
        _DAILY_SYNC_CACHE[str(gkey)] = sig

    if updates:
        def _mut(r):
            grps = r.get("groups") or {}
            for gk, items in updates.items():
                g = grps.get(gk)
                if isinstance(g, dict):
                    g.setdefault("schedule", {})[today_day] = {"items": items}
        try:
            await save_root_fn(_mut)
        except Exception as exc:
            logger.warning("Daily auto-syllabus sync save failed: %s", exc)


# ==============================================================================
# 5. ADVANCED AI QUESTION & DELIVERY SAFETY GUARD
# ==============================================================================
def sanitize_question_for_telegram(q) -> Any:
    q_text = re.sub(r"\s+", " ", str(getattr(q, "question_text", "") or "")).strip()
    if len(q_text) > 295:
        q_text = q_text[:292].rstrip() + "..."
    setattr(q, "question_text", q_text)

    for attr in ("option_a", "option_b", "option_c", "option_d"):
        opt = re.sub(r"\s+", " ", str(getattr(q, attr, "") or "")).strip()
        opt = re.sub(r"^\(?[A-Da-d]\)?[\.\)\:\-]\s+", "", opt).strip()
        if len(opt) > 98:
            opt = opt[:95].rstrip() + "..."
        setattr(q, attr, opt)

    expl = re.sub(r"\s+", " ", str(getattr(q, "explanation", "") or "")).strip()
    if len(expl) > 3600:
        expl = expl[:3600].rstrip() + "..."
    setattr(q, "explanation", expl)

    ans = str(getattr(q, "correct_option", "") or "").strip().upper()
    if ans in ("1", "2", "3", "4"):
        ans = VALID_OPTIONS[int(ans) - 1]
    setattr(q, "correct_option", ans)
    return q


def strict_local_question_guard(q) -> tuple[bool, str]:
    q_text = str(getattr(q, "question_text", "") or "").strip()
    opts = [
        str(getattr(q, "option_a", "") or "").strip(),
        str(getattr(q, "option_b", "") or "").strip(),
        str(getattr(q, "option_c", "") or "").strip(),
        str(getattr(q, "option_d", "") or "").strip(),
    ]
    ans = str(getattr(q, "correct_option", "") or "").strip().upper()

    if len(q_text) < 8:
        return False, "Question text is too short or empty."
    if len(q_text) > 300:
        return False, "Question text exceeds Telegram 300-char poll limit."
    if any(not o for o in opts):
        return False, "One or more options (A-D) are empty."
    if any(len(o) > 100 for o in opts):
        return False, "An option exceeds Telegram 100-char poll limit."
    norm_opts = [re.sub(r"\s+", " ", o.lower()) for o in opts]
    if len(set(norm_opts)) < 4:
        return False, "Duplicate options detected among A-D."
    if ans not in VALID_OPTIONS:
        return False, f"Invalid correct_option: {ans!r}."
    bad_markers = (
        "figure shown",
        "given diagram",
        "as shown in fig",
        "refer to the figure",
        "see image",
        "above graph",
    )
    if not getattr(q, "image_file_id", None) and any(m in q_text.lower() for m in bad_markers):
        return False, "Question references a figure/diagram without an attached image."
    return True, "OK"


async def _legacy_ai_verify_and_heal_question(
    q,
    *,
    auto_heal: bool = True,
    strict_ai: bool = True,
) -> tuple[bool, str, bool]:
    sanitize_question_for_telegram(q)
    ok_local, reason_local = strict_local_question_guard(q)
    if not ok_local:
        return False, reason_local, False

    if not strict_ai:
        return True, "Local guard passed.", False

    q_text = str(getattr(q, "question_text", "") or "")
    opt_a = str(getattr(q, "option_a", "") or "")
    opt_b = str(getattr(q, "option_b", "") or "")
    opt_c = str(getattr(q, "option_c", "") or "")
    opt_d = str(getattr(q, "option_d", "") or "")
    marked = str(getattr(q, "correct_option", "") or "").upper()
    sub = str(getattr(q, "subject", "") or "")
    ch = str(getattr(q, "chapter", "") or "")

    sys_p = (
        "You are an expert NEET MCQ auditor. Verify factual correctness, clarity, and marked_answer (A/B/C/D). "
        'Reply JSON only: {"valid": true|false, "answer_correct": true|false, '
        '"correct_option": "A"|"B"|"C"|"D", "confidence": 0.0-1.0, "reason": "short reason"}'
    )
    usr_p = (
        f"Subject: {sub} | Chapter: {ch}\n"
        f"Question: {q_text}\n"
        f"A) {opt_a}\nB) {opt_b}\nC) {opt_c}\nD) {opt_d}\n"
        f"Marked Answer: {marked}"
    )
    try:
        verdict = await asyncio.wait_for(
            asyncio.to_thread(_groq_json_call_sync, sys_p, usr_p, 7.0, 180),
            timeout=8.5,
        )
    except Exception:
        verdict = None

    if not isinstance(verdict, dict):
        return True, "AI unavailable/timeout — local guard passed.", False

    if verdict.get("valid") is False:
        return False, str(verdict.get("reason") or "AI flagged ambiguous/corrupt MCQ."), False

    if verdict.get("answer_correct") is False:
        sugg = str(verdict.get("correct_option") or "").strip().upper()
        conf = float(verdict.get("confidence") or 0.0)
        rsn = str(verdict.get("reason") or "Marked answer mismatch.")
        if auto_heal and sugg in VALID_OPTIONS and sugg != marked and conf >= 0.85:
            setattr(q, "correct_option", sugg)
            return True, f"AI auto-healed answer {marked}->{sugg}: {rsn}", True
        return False, f"AI detected wrong marked answer ({marked} vs {sugg}): {rsn}", False

    return True, "AI verified OK.", False


async def guard_quiz_batch_before_save(
    session_factory,
    questions: list[Any],
    items: list[dict[str, str]],
    target_count: int,
    *,
    strict_ai: bool = True,
    auto_heal: bool = True,
) -> tuple[list[Any], dict[str, int]]:
    stats = {"checked": 0, "passed": 0, "healed": 0, "rejected": 0, "replaced": 0}
    safe_list: list[Any] = []
    seen_stems: set[str] = set()

    def _stem_key(q) -> str:
        return re.sub(r"[^a-z0-9]+", "", str(getattr(q, "question_text", "") or "").lower())[:140]

    sem = asyncio.Semaphore(4)

    async def _check_one(q):
        async with sem:
            return q, await ai_verify_and_heal_question(q, auto_heal=auto_heal, strict_ai=strict_ai)

    results = await asyncio.gather(*(_check_one(q) for q in questions))
    for q, (ok, _reason, healed) in results:
        stats["checked"] += 1
        sk = _stem_key(q)
        if not sk or sk in seen_stems:
            stats["rejected"] += 1
            continue
        if ok:
            seen_stems.add(sk)
            safe_list.append(q)
            stats["passed"] += 1
            if healed:
                stats["healed"] += 1
        else:
            stats["rejected"] += 1

    if len(safe_list) < target_count and items and session_factory is not None:
        needed = target_count - len(safe_list)
        try:
            async with session_factory() as session:
                for it in items:
                    if needed <= 0:
                        break
                    rows = (
                        await session.execute(
                            text(
                                "SELECT question_text, option_a, option_b, option_c, option_d, "
                                "       correct_option, explanation, subject, chapter, image_file_id "
                                "FROM question_bank "
                                "WHERE subject = :sub AND chapter = :ch "
                                "ORDER BY RANDOM() LIMIT :lim"
                            ),
                            {"sub": it["subject"], "ch": it["chapter"], "lim": max(8, needed * 3)},
                        )
                    ).mappings().all()
                    for r in rows:
                        if needed <= 0:
                            break
                        cand = SimpleNamespace(**dict(r))
                        sk = _stem_key(cand)
                        if not sk or sk in seen_stems:
                            continue
                        ok, _rsn, healed = await ai_verify_and_heal_question(
                            cand, auto_heal=auto_heal, strict_ai=strict_ai
                        )
                        if ok:
                            seen_stems.add(sk)
                            safe_list.append(cand)
                            stats["replaced"] += 1
                            if healed:
                                stats["healed"] += 1
                            needed -= 1
        except Exception as exc:
            logger.warning("Replacement fetch in guard_quiz_batch_before_save failed: %s", exc)

    return safe_list[:target_count], stats


# ==============================================================================
# 6. MANUAL CUSTOM ADD PARSER ("Subject - Chapter1, Chapter2")
# ==============================================================================
def parse_manual_subject_chapters(raw_text: str) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for line in (raw_text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"\s*(?:->|→|[-–—]|\||:)\s*", line, maxsplit=1)
        if len(parts) != 2:
            continue
        sub_raw, ch_raw = parts[0].strip(), parts[1].strip()
        if not sub_raw or not ch_raw:
            continue
        # Preserve exact Chemistry sub-branch if typed (e.g. Physical Chemistry)
        branch = _chem_subbranch(sub_raw)
        if branch == "physical":
            sub = "Physical Chemistry"
        elif branch == "organic":
            sub = "Organic Chemistry"
        elif branch == "inorganic":
            sub = "Inorganic Chemistry"
        else:
            sub = _norm_subject_bucket(sub_raw) or sub_raw.title()

        for ch in re.split(r"[,;]+", ch_raw):
            ch_clean = ch.strip()
            if len(ch_clean) < 2:
                continue
            k = (sub.lower(), ch_clean.lower())
            if k not in seen:
                seen.add(k)
                out.append({"subject": sub, "chapter": ch_clean})
    return out


# ==============================================================================
# 7. SUPER-SIMPLE 1-SCREEN WEEKLY SUBJECT PLANNER + MODE & GUARD UI
# ==============================================================================
def _build_weekly_planner_ui(gcfg: dict[str, Any], active_day: str = "MON", note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    if active_day not in DAYS_ORDER:
        active_day = "MON"
    mode = str(gcfg.get("syllabus_mode") or "hybrid").lower()
    batches = list(gcfg.get("syllabus_batches") or BATCH_KEYS)
    day_subs_map = gcfg.get("day_subjects") or {}
    sch_map = gcfg.get("schedule") or {}
    upcoming = get_upcoming_syllabus_tests(active_batches=batches)

    batch_str = " + ".join(BATCH_LABELS[b] for b in batches if b in BATCH_LABELS) or "All"
    lines = [
        "🗓 <b>WEEKLY AUTO-SYLLABUS PLANNER</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Mode:</b> {MODE_SHORT.get(mode, mode)} · <b>Sources:</b> {html.escape(batch_str)}",
    ]
    if upcoming:
        next_t = upcoming[0]
        lines.append(f"• <b>Next Test:</b> {html.escape(next_t['batch_label'])} — {html.escape(next_t['name'])} (<code>{next_t['date_str']}</code>)")
    lines.append("")

    # Compact MON-SUN overview
    for d in DAYS_ORDER:
        subs = day_subs_map.get(d) or []
        saved_items = ((sch_map.get(d) or {}).get("items") or []) if isinstance(sch_map.get(d), dict) else []
        pointer = "▸ " if d == active_day else "  "
        if subs:
            ch_cnt = len(saved_items)
            sub_txt = ", ".join(subs)
            lines.append(f"{pointer}<b>{d}:</b> {html.escape(sub_txt)} <i>({ch_cnt} auto ch)</i>")
        elif mode == "ai_full":
            lines.append(f"{pointer}<b>{d}:</b> 🤖 Full AI Auto")
        elif saved_items:
            lines.append(f"{pointer}<b>{d}:</b> ✍️ Manual ({len(saved_items)} ch)")
        else:
            lines.append(f"{pointer}<b>{d}:</b> OFF")

    cur_subs = [str(s) for s in (day_subs_map.get(active_day) or [])]
    cur_set = {s.lower() for s in cur_subs}
    cur_items = ((sch_map.get(active_day) or {}).get("items") or []) if isinstance(sch_map.get(active_day), dict) else []

    lines.append("\n━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"📌 <b>Editing {active_day}:</b> " + (html.escape(", ".join(cur_subs)) if cur_subs else "<b>OFF (Tap subjects below)</b>"))
    if cur_items:
        lines.append("✨ <b>Auto-Selected Chapters:</b>")
        for it in cur_items[:6]:
            if isinstance(it, dict) and it.get("subject") and it.get("chapter"):
                lines.append(f"  • <b>{html.escape(str(it['subject']))}</b> → {html.escape(str(it['chapter']))}")
        if len(cur_items) > 6:
            lines.append(f"  <i>+{len(cur_items) - 6} more chapters</i>")
    elif cur_subs:
        lines.append("<i>Chapters will auto-sync from upcoming syllabus.</i>")

    if note:
        lines.append(f"\n<i>{html.escape(note)}</i>")

    def _day_btn(d: str) -> InlineKeyboardButton:
        label = f"• {d} •" if d == active_day else d
        return InlineKeyboardButton(label, callback_data=f"aq:weekplan:{d}")

    def _sub_btn(sub: str, short_lbl: str | None = None) -> InlineKeyboardButton:
        mark = "✅ " if sub.lower() in cur_set else "⬜ "
        return InlineKeyboardButton(f"{mark}{short_lbl or sub}", callback_data=f"aq:wptog:{active_day}:{sub}")

    rows = [
        [_day_btn("MON"), _day_btn("TUE"), _day_btn("WED"), _day_btn("THU")],
        [_day_btn("FRI"), _day_btn("SAT"), _day_btn("SUN")],
        [_sub_btn("Physics"), _sub_btn("Chemistry")],
        [_sub_btn("Botany"), _sub_btn("Zoology")],
        [
            _sub_btn("Physical Chemistry", "Phys Chem"),
            _sub_btn("Organic Chemistry", "Org Chem"),
            _sub_btn("Inorganic Chemistry", "Inorg Chem"),
        ],
        [
            InlineKeyboardButton("⚡ Auto-Fill Full Week", callback_data=f"aq:wppreset:{active_day}"),
            InlineKeyboardButton("🔄 Sync All Chapters", callback_data=f"aq:wpsyncall:{active_day}"),
        ],
        [
            InlineKeyboardButton(f"🧹 Clear {active_day}", callback_data=f"aq:wpclear:{active_day}"),
            InlineKeyboardButton("🧠 Mode & Batches", callback_data="aq:aimode"),
        ],
        [
            InlineKeyboardButton("✍️ Manual Chapters", callback_data=f"aq:day:{active_day}"),
            InlineKeyboardButton("🔙 Main Panel", callback_data="aq:panel"),
        ],
    ]
    return "\n".join(lines)[:4000], InlineKeyboardMarkup(rows)


def _build_aimode_menu(gcfg: dict[str, Any]) -> tuple[str, InlineKeyboardMarkup]:
    mode = str(gcfg.get("syllabus_mode") or "manual")
    batches = list(gcfg.get("syllabus_batches") or BATCH_KEYS)
    upcoming = get_upcoming_syllabus_tests(active_batches=batches)

    lines = [
        "🧠 <b>AI SYLLABUS & MODE STUDIO</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Active Mode:</b> <b>{MODE_LABELS.get(mode, mode)}</b>",
        f"• <b>Syllabus Sources:</b> {', '.join(BATCH_LABELS[b] for b in batches if b in BATCH_LABELS) or 'None'}",
        "",
        "<b>3 Simple Modes:</b>",
        "1. <b>🗓 Weekly Auto-Syllabus (Recommended):</b> Set subjects for MON–SUN once; bot auto-picks upcoming chapters every week.",
        "2. <b>🤖 Full AI:</b> Bot auto-picks both subjects & chapters from upcoming tests.",
        "3. <b>✍️ Manual:</b> Full manual control of subjects + chapters.",
    ]
    if upcoming:
        lines.append("\n<b>📅 Upcoming Tests Detected:</b>")
        for t in upcoming[:4]:
            lines.append(f"• <b>{html.escape(t['batch_label'])}</b> — {html.escape(t['name'])} (<code>{t['date_str']}</code>)")

    def _m(mkey: str, label: str) -> InlineKeyboardButton:
        prefix = "✅ " if mode == mkey else ""
        return InlineKeyboardButton(f"{prefix}{label}", callback_data=f"aq:setmode:{mkey}")

    def _b(bkey: str) -> InlineKeyboardButton:
        on = bkey in batches
        return InlineKeyboardButton(f"{'✅' if on else '⬜'} {BATCH_LABELS[bkey]}", callback_data=f"aq:togglebatch:{bkey}")

    rows = [
        [_m("hybrid", "🗓 Weekly Auto-Syllabus (Best)")],
        [_m("ai_full", "🤖 Full AI Mode")],
        [_m("manual", "✍️ Complete Manual Mode")],
        [_b("yakeen2"), _b("rts"), _b("yakeen3")],
        [
            InlineKeyboardButton("🗓 Open Weekly Planner", callback_data="aq:weekplan:MON"),
            InlineKeyboardButton("📅 Upcoming Syllabus", callback_data="aq:upcoming"),
        ],
        [
            InlineKeyboardButton("⚡ Sync Week Now", callback_data="aq:aisyncall"),
            InlineKeyboardButton("🔙 Main Panel", callback_data="aq:panel"),
        ],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_guard_menu(gcfg: dict[str, Any]) -> tuple[str, InlineKeyboardMarkup]:
    strict_ai = bool(gcfg.get("ai_guard_strict", True))
    auto_heal = bool(gcfg.get("ai_auto_heal", True))
    lines = [
        "🛡 <b>AUTOQUIZ AI SAFETY GUARD</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>AI Pre-Send Verification:</b> {'🟢 ON (Strict)' if strict_ai else '🟡 Local Only'}",
        f"• <b>AI Auto-Heal Wrong Answer:</b> {'🟢 ON' if auto_heal else '🔴 OFF'}",
        "• <b>Strict Subject Isolation:</b> 🟢 Always ON (Physics never mixes with Physical Chemistry)",
        "• <b>Telegram Poll Limit Guard:</b> 🟢 Always ON (Q≤300, Opt≤100, 4 distinct opts)",
        "• <b>Anti-Duplicate & Slot Lock:</b> 🟢 Always ON (No double-fire or repeats)",
        "• <b>Auto-Replacement Pool:</b> 🟢 Always ON (Replaces flagged MCQs automatically)",
    ]
    rows = [
        [InlineKeyboardButton(
            f"{'🟢' if strict_ai else '🔴'} AI Question Verification: {'ON' if strict_ai else 'OFF'}",
            callback_data="aq:guardtoggle:strict",
        )],
        [InlineKeyboardButton(
            f"{'🟢' if auto_heal else '🔴'} AI Auto-Heal Answer: {'ON' if auto_heal else 'OFF'}",
            callback_data="aq:guardtoggle:heal",
        )],
        [InlineKeyboardButton("🔙 Main Panel", callback_data="aq:panel")],
    ]
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def handle_ai_syllabus_callback(
    *,
    data: str,
    query,
    context,
    gkey: str,
    gcfg: dict[str, Any],
    session_factory,
    safe_edit_fn,
    update_group_fn,
    save_root_fn,
    get_config_fn,
    get_active_group_fn,
    render_day_menu_fn,
) -> bool:
    # ---- 1-Screen Weekly Subject Planner ----
    if data == "aq:weekplan" or data.startswith("aq:weekplan:"):
        day = data.split(":", 2)[2] if ":" in data[3:] else DAYS_ORDER[datetime.now(IST).weekday()]
        txt, kb = _build_weekly_planner_ui(gcfg, active_day=day)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:wptog:"):
        parts = data.split(":", 3)
        if len(parts) == 4:
            day, sub = parts[2], parts[3]

            def _mut(root):
                g = (root.get("groups") or {}).get(gkey)
                if not g:
                    return
                ds = g.setdefault("day_subjects", {})
                cur = list(ds.get(day) or [])
                if any(x.lower() == sub.lower() for x in cur):
                    cur = [x for x in cur if x.lower() != sub.lower()]
                else:
                    # If generic "Chemistry" is picked, remove individual chem branches (and vice-versa)
                    if sub.lower() == "chemistry":
                        cur = [x for x in cur if _chem_subbranch(x) is None]
                    elif _chem_subbranch(sub) is not None:
                        cur = [x for x in cur if x.lower() != "chemistry"]
                    cur.append(sub)
                ds[day] = cur
                g["syllabus_mode"] = "hybrid"

            await save_root_fn(_mut)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            # Auto-sync just this day immediately so user sees exact filtered chapters live!
            await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=[day])
            _DAILY_SYNC_CACHE.pop(str(gkey), None)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            txt, kb = _build_weekly_planner_ui(gcfg, active_day=day, note=f"Updated {day} — chapters auto-synced!")
            await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:wpclear:"):
        day = data.split(":", 2)[2]

        def _mut(root):
            g = (root.get("groups") or {}).get(gkey)
            if not g:
                return
            g.setdefault("day_subjects", {})[day] = []
            g.setdefault("schedule", {})[day] = {"items": []}

        await save_root_fn(_mut)
        _DAILY_SYNC_CACHE.pop(str(gkey), None)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        txt, kb = _build_weekly_planner_ui(gcfg, active_day=day, note=f"{day} set to OFF.")
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:wppreset:"):
        day = data.split(":", 2)[2]
        await safe_edit_fn(query, "⚡ <b>Setting up Balanced NEET Week & auto-filtering chapters from upcoming syllabus...</b>")

        def _mut(root):
            g = (root.get("groups") or {}).get(gkey)
            if not g:
                return
            g["syllabus_mode"] = "hybrid"
            g["day_subjects"] = {d: list(subs) for d, subs in BALANCED_WEEK_PRESET.items()}

        await save_root_fn(_mut)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=DAYS_ORDER)
        _DAILY_SYNC_CACHE.pop(str(gkey), None)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        txt, kb = _build_weekly_planner_ui(gcfg, active_day=day, note="✅ Full week configured & chapters auto-synced!")
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:wpsyncall:"):
        day = data.split(":", 2)[2]
        await safe_edit_fn(query, "🔄 <b>Refreshing MON–SUN chapters from latest upcoming Yakeen 2.0 / RTS / 3.0 syllabus...</b>")
        await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=DAYS_ORDER)
        _DAILY_SYNC_CACHE.pop(str(gkey), None)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        txt, kb = _build_weekly_planner_ui(gcfg, active_day=day, note="✅ All 7 days refreshed with latest upcoming syllabus!")
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    # ---- Legacy hybsub redirect cleanly into 1-Screen Weekly Planner ----
    if data.startswith("aq:hybsub:"):
        day = data.split(":", 2)[2]
        txt, kb = _build_weekly_planner_ui(gcfg, active_day=day)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data == "aq:aimode":
        txt, kb = _build_aimode_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:setmode:"):
        new_mode = data.split(":", 2)[2]
        if new_mode in VALID_MODES:
            await update_group_fn(gkey, syllabus_mode=new_mode)
            _DAILY_SYNC_CACHE.pop(str(gkey), None)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            if new_mode in ("hybrid", "ai_full"):
                await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=DAYS_ORDER)
                root = await get_config_fn()
                _, gcfg = get_active_group_fn(root)
        txt, kb = _build_aimode_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:togglebatch:"):
        bkey = data.split(":", 2)[2]
        if bkey in BATCH_KEYS:
            cur = list(gcfg.get("syllabus_batches") or BATCH_KEYS)
            if bkey in cur:
                if len(cur) > 1:
                    cur.remove(bkey)
            else:
                cur.append(bkey)
            await update_group_fn(gkey, syllabus_batches=cur)
            _DAILY_SYNC_CACHE.pop(str(gkey), None)
            root = await get_config_fn()
            _, gcfg = get_active_group_fn(root)
            if str(gcfg.get("syllabus_mode") or "manual") in ("hybrid", "ai_full"):
                await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=DAYS_ORDER)
                root = await get_config_fn()
                _, gcfg = get_active_group_fn(root)
        txt, kb = _build_aimode_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data == "aq:upcoming":
        batches = list(gcfg.get("syllabus_batches") or BATCH_KEYS)
        catalog = await _fetch_bank_catalog(session_factory)
        tests = get_upcoming_syllabus_tests(active_batches=batches, bank_catalog=catalog)
        lines = ["📅 <b>UPCOMING TEST SYLLABUS (AI SOURCE)</b>", "━━━━━━━━━━━━━━━━━━━━"]
        if not tests:
            lines.append("No upcoming tests found in Yakeen 2.0 / RTS / Yakeen 3.0 data.")
        else:
            for t in tests[:4]:
                lines.append(f"\n📌 <b>{html.escape(t['batch_label'])} — {html.escape(t['name'])}</b> (<code>{t['date_str']}</code>)")
                for s in CANONICAL_SUBJECTS:
                    chs = (t.get("subjects") or {}).get(s) or []
                    if chs:
                        preview = ", ".join(chs[:4]) + ("..." if len(chs) > 4 else "")
                        lines.append(f"  • <b>{s}:</b> {html.escape(preview)}")
        await safe_edit_fn(
            query,
            "\n".join(lines)[:3900],
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="aq:aimode")]]),
        )
        return True

    if data == "aq:guard":
        txt, kb = _build_guard_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:guardtoggle:"):
        which = data.split(":", 2)[2]
        if which == "strict":
            await update_group_fn(gkey, ai_guard_strict=not bool(gcfg.get("ai_guard_strict", True)))
        elif which == "heal":
            await update_group_fn(gkey, ai_auto_heal=not bool(gcfg.get("ai_auto_heal", True)))
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        txt, kb = _build_guard_menu(gcfg)
        await safe_edit_fn(query, txt, reply_markup=kb)
        return True

    if data.startswith("aq:aisync:"):
        day = data.split(":", 2)[2]
        await safe_edit_fn(query, f"🧠 <b>Filtering {day} chapters from upcoming Yakeen 2.0 / RTS / 3.0 syllabus...</b>")
        resolved, meta = await resolve_effective_day_items(session_factory, gcfg, day)
        lines = [
            f"✨ <b>{day} AUTO SYLLABUS PREVIEW</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"• <b>Mode:</b> {html.escape(meta.get('source_note') or '')}",
        ]
        if meta.get("upcoming_tests"):
            lines.append("• <b>Upcoming Tests:</b> " + html.escape(" | ".join(meta["upcoming_tests"][:2])))
        lines.append("")
        if not resolved:
            lines.append("⚠️ No chapters matched. Open Weekly Planner to select subjects for this day.")
        else:
            for i, it in enumerate(resolved, 1):
                lines.append(f"{i}. <b>{html.escape(it['subject'])}</b> → {html.escape(it['chapter'])}")
        await safe_edit_fn(
            query,
            "\n".join(lines)[:3900],
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🗓 Open Weekly Planner", callback_data=f"aq:weekplan:{day}")],
                [InlineKeyboardButton(f"🔙 Back to {day}", callback_data=f"aq:day:{day}")],
            ]),
        )
        return True

    if data == "aq:aisyncall":
        await safe_edit_fn(query, "🧠 <b>Syncing full week (MON–SUN) with upcoming Yakeen 2.0 / RTS / 3.0 syllabus...</b>")
        synced = await sync_days_into_schedule(session_factory, save_root_fn, gkey, gcfg, days=DAYS_ORDER)
        _DAILY_SYNC_CACHE.pop(str(gkey), None)
        active_cnt = sum(1 for v in synced.values() if v)
        root = await get_config_fn()
        _, gcfg = get_active_group_fn(root)
        txt, kb = _build_aimode_menu(gcfg)
        await safe_edit_fn(query, f"✅ <b>Synced {active_cnt} active day(s) with upcoming syllabus!</b>\n\n" + txt, reply_markup=kb)
        return True

    if data.startswith("aq:manadd:"):
        day = data.split(":", 2)[2]
        context.user_data["aq_awaiting_input"] = {"field": "manual_add_item", "gkey": gkey, "day": day}
        await safe_edit_fn(
            query,
            f"✍️ <b>MANUAL ADD — {day}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send Subject + Chapter(s) in this format (multiple lines allowed):\n\n"
            "<code>Physics - Kinematics, Laws of Motion</code>\n"
            "<code>Physical Chemistry | Thermodynamics</code>\n"
            "<code>Botany - Cell - The Unit of Life</code>\n\n"
            "Send <code>cancel</code> to abort.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Cancel", callback_data=f"aq:day:{day}")]]),
        )
        return True

    return False


# ELISHA_UNIFIED_SYLLABUS_GUARD_V1
def _get_groq_keys() -> list[str]:
    try:
        from app.services.unified_ai_guard_core import get_unified_groq_keys
        keys = get_unified_groq_keys()
        if keys:
            return keys
    except Exception:
        pass
    return _legacy_get_groq_keys()


def _groq_json_call_sync(
    system_prompt: str,
    user_prompt: str,
    timeout_s: float = 8.0,
    max_tokens: int = 350,
):
    try:
        from app.services.unified_ai_guard_core import call_unified_guard_json, DEEP_PRIMARY_MODELS
        res, _prov = call_unified_guard_json(
            system_prompt,
            user_prompt,
            model_chain=DEEP_PRIMARY_MODELS,
            max_tokens=max(900, int(max_tokens)),
            temperature=0.05,
        )
        if res is not None:
            return res
    except Exception:
        pass
    return _legacy_groq_json_call_sync(system_prompt, user_prompt, timeout_s=timeout_s, max_tokens=max_tokens)


async def ai_verify_and_heal_question(q, *args, **kwargs):
    chash = ""
    qid = 0
    try:
        from app.services.unified_ai_guard_core import compute_content_hash, shared_cache_get
        qid = int(getattr(q, "id", 0) or 0)
        opts = [
            str(getattr(q, "option_a", "") or ""),
            str(getattr(q, "option_b", "") or ""),
            str(getattr(q, "option_c", "") or ""),
            str(getattr(q, "option_d", "") or ""),
        ]
        marked = str(getattr(q, "correct_option", "") or "").strip().upper()[:1]
        chash = compute_content_hash(
            str(getattr(q, "question_text", "") or ""),
            opts,
            marked,
            has_image=bool(getattr(q, "image_file_id", None)),
        )
        hit = shared_cache_get(qid, chash)
        if hit:
            v = str(hit.get("verdict") or "").lower()
            da = str(hit.get("derived_answer") or marked).strip().upper()[:1]
            if v in ("rejected", "deleted", "bad"):
                return False, str(hit.get("reason") or "shared_cache_rejected")
            if v in ("ok", "fixed", "healed"):
                if da in ("A", "B", "C", "D") and da != marked:
                    try:
                        setattr(q, "correct_option", da)
                    except Exception:
                        pass
                return True, str(hit.get("reason") or "shared_cache_ok")
    except Exception:
        chash = ""

    result = await _legacy_ai_verify_and_heal_question(q, *args, **kwargs)
    try:
        if chash:
            from app.services.unified_ai_guard_core import shared_cache_put
            ok = bool(result[0]) if isinstance(result, tuple) else bool(result)
            rsn = str(result[1]) if isinstance(result, tuple) and len(result) > 1 else ""
            final_ans = str(getattr(q, "correct_option", "") or "").strip().upper()[:1]
            shared_cache_put(
                qid,
                chash,
                "ok" if ok else "rejected",
                derived_answer=final_ans if ok else None,
                confidence=0.92,
                reason=rsn,
                source="syllabus_guard",
            )
    except Exception:
        pass
    return result

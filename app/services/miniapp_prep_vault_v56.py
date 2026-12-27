# -*- coding: utf-8 -*-
"""✨ ELISHA ACADEMY v57.0 — ELISHA Prep Vault Engine (Full Class 11 & 12 NCERT + Live `ncert_reference/` Parser + Live `quiz_bot.db` MCQ Counts).

100% isolated SQLite store (`data/elisha_prep_vault_v56.db`) synced automatically to Cloud Vault.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.services.prep_vault_ncert_data_v57 import (
    CONSTANTS_LIST,
    CURATED_NOTES_CHAPTERS as _BASE_CURATED_NOTES,
    ELEMENTS_LIST,
    FORMULA_CHAPTERS as _BASE_FORMULA_CHAPTERS,
    NAMED_REACTIONS as _BASE_NAMED_REACTIONS,
    SUBJECTS_META,
)
from app.services.prep_vault_ncert_extras_v57_1 import (
    EXTRA_CURATED_NOTES,
    EXTRA_FORMULA_ITEMS,
    EXTRA_NAMED_REACTIONS,
)
from app.services.prep_vault_v59_formulas import V59_EXTRA_FORMULAS
from app.services.prep_vault_v59_content import (
    V59_EXTRA_CONSTANTS,
    V59_EXTRA_NOTES,
    V59_EXTRA_REACTIONS,
    enrich_element_v59,
)
from app.services.prep_vault_v65_ncert_formulas import V65_NCERT_FORMULAS
from app.services.prep_vault_v65_ncert_notes_extras import (
    V65_EXTRA_CONSTANTS,
    V65_EXTRA_NOTES,
    V65_EXTRA_REACTIONS,
)
from app.services.prep_vault_v66_formulas_2x import V66_EXTRA_FORMULAS
from app.services.prep_vault_v66_content_2x import (
    V66_BONUS_FORMULAS,
    V66_EXTRA_CONSTANTS,
    V66_EXTRA_NOTES,
    V66_EXTRA_REACTIONS,
)
from app.services.prep_vault_v66_notes_boost_2x import V66_BOOST_NOTES

def _prioritize_key_first(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """ELISHA_PREP_VAULT_V66_2X: Put ★ Key / Most Important NCERT items FIRST inside every chapter/category!"""
    key_items = [x for x in items if x.get('key') or x.get('high_yield')]
    other_items = [x for x in items if not (x.get('key') or x.get('high_yield'))]
    return key_items + other_items

# Merge full 2X NCERT + High-Yield Exam Mega Pack (v57 + v57.1 + v59 + v65 + v66) — 100% instant local, zero live AI errors!
FORMULA_CHAPTERS = [
    dict(
        ch,
        items=_prioritize_key_first([
            dict(it, source=it.get('source') or 'NCERT')
            for it in (
                list(ch['items'])
                + list(EXTRA_FORMULA_ITEMS.get(ch['id'], []))
                + list(V59_EXTRA_FORMULAS.get(ch['id'], []))
                + list(V65_NCERT_FORMULAS.get(ch['id'], []))
                + list(V66_EXTRA_FORMULAS.get(ch['id'], []))
                + list(V66_BONUS_FORMULAS.get(ch['id'], []))
            )
        ]),
    )
    for ch in _BASE_FORMULA_CHAPTERS
]
CURATED_NOTES_CHAPTERS = _prioritize_key_first(
    list(_BASE_CURATED_NOTES) + list(EXTRA_CURATED_NOTES) + list(V59_EXTRA_NOTES)
    + list(V65_EXTRA_NOTES) + list(V66_EXTRA_NOTES) + list(V66_BOOST_NOTES)
)
NAMED_REACTIONS = _prioritize_key_first([
    dict(rx, source=rx.get('source') or 'NCERT')
    for rx in (
        list(_BASE_NAMED_REACTIONS) + list(EXTRA_NAMED_REACTIONS)
        + list(V59_EXTRA_REACTIONS) + list(V65_EXTRA_REACTIONS) + list(V66_EXTRA_REACTIONS)
    )
])
CONSTANTS_LIST = _prioritize_key_first([
    dict(c, source=c.get('source') or 'NCERT')
    for c in (
        list(CONSTANTS_LIST) + list(V59_EXTRA_CONSTANTS)
        + list(V65_EXTRA_CONSTANTS) + list(V66_EXTRA_CONSTANTS)
    )
])
from app.services.prep_vault_v67_elements_mpbp import enrich_element_v67
ELEMENTS_LIST = [enrich_element_v67(enrich_element_v59(e)) for e in ELEMENTS_LIST]

IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
VAULT_DB_PATH = DATA_DIR / "elisha_prep_vault_v56.db"
NCERT_REF_DIR = ROOT_DIR / "ncert_reference"
QUIZ_DB_PATH = ROOT_DIR / "quiz_bot.db"

_DB_LOCK = threading.RLock()
_SCHEMA_READY = False
_CATALOG_CACHE: dict[str, Any] | None = None
_CATALOG_TS = 0.0
_CATALOG_TTL = 300.0  # Refresh live MCQ counts & any newly uploaded ncert_reference/*.txt every 5 min


def _request_vault_sync(reason: str = "prep_vault_v57") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(VAULT_DB_PATH), timeout=12.0)
    con.row_factory = sqlite3.Row
    return con


def init_vault_db() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _DB_LOCK:
        if _SCHEMA_READY:
            return
        con = _connect()
        try:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS pv_user_state (
                    user_id INTEGER PRIMARY KEY,
                    learned_json TEXT NOT NULL DEFAULT '[]',
                    saved_json TEXT NOT NULL DEFAULT '[]',
                    continue_json TEXT NOT NULL DEFAULT '{}',
                    streak_days INTEGER NOT NULL DEFAULT 0,
                    last_study_date TEXT NOT NULL DEFAULT '',
                    total_reviews INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS pv_srs_cards (
                    user_id INTEGER NOT NULL,
                    card_id TEXT NOT NULL,
                    box INTEGER NOT NULL DEFAULT 0,
                    interval_days REAL NOT NULL DEFAULT 0,
                    due_ts REAL NOT NULL DEFAULT 0,
                    lapses INTEGER NOT NULL DEFAULT 0,
                    reps INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, card_id)
                );
                """
            )
            con.commit()
            _SCHEMA_READY = True
        finally:
            con.close()


def _today_ist_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def _update_streak_fields(streak: int, last_date: str) -> tuple[int, str]:
    today = _today_ist_str()
    if last_date == today:
        return max(1, streak), today
    try:
        prev = date.fromisoformat(last_date) if last_date else None
        cur = date.fromisoformat(today)
        if prev and (cur - prev).days == 1:
            return max(1, streak) + 1, today
    except Exception:
        pass
    return 1, today


def get_user_vault_state(user_id: int) -> dict[str, Any]:
    init_vault_db()
    uid = int(user_id)
    with _DB_LOCK:
        con = _connect()
        try:
            row = con.execute("SELECT * FROM pv_user_state WHERE user_id=?", (uid,)).fetchone()
            srs_rows = con.execute(
                "SELECT card_id, box, interval_days, due_ts, lapses, reps FROM pv_srs_cards WHERE user_id=?",
                (uid,),
            ).fetchall()
        finally:
            con.close()

    learned: list[str] = []
    saved: list[str] = []
    cont: dict[str, Any] = {}
    streak = 0
    last_date = ""
    total_reviews = 0
    if row:
        try: learned = list(json.loads(row["learned_json"] or "[]"))
        except Exception: learned = []
        try: saved = list(json.loads(row["saved_json"] or "[]"))
        except Exception: saved = []
        try: cont = dict(json.loads(row["continue_json"] or "{}"))
        except Exception: cont = {}
        streak = int(row["streak_days"] or 0)
        last_date = str(row["last_study_date"] or "")
        total_reviews = int(row["total_reviews"] or 0)

    if last_date:
        try:
            gap = (date.fromisoformat(_today_ist_str()) - date.fromisoformat(last_date)).days
            if gap > 1:
                streak = 0
        except Exception:
            pass

    srs_map: dict[str, dict[str, Any]] = {}
    for r in srs_rows:
        srs_map[str(r["card_id"])] = {
            "box": int(r["box"]),
            "interval_days": float(r["interval_days"]),
            "due_ts": float(r["due_ts"]),
            "lapses": int(r["lapses"]),
            "reps": int(r["reps"]),
        }

    return {
        "learned": learned,
        "saved": saved,
        "continue": cont,
        "streak_days": streak,
        "last_study_date": last_date,
        "total_reviews": total_reviews,
        "srs": srs_map,
    }


def toggle_user_vault_item(user_id: int, kind: str, item_id: str) -> dict[str, Any]:
    if kind not in ("learned", "saved") or not item_id:
        raise ValueError("Invalid toggle request")
    init_vault_db()
    uid = int(user_id)
    iid = str(item_id).strip()[:120]
    with _DB_LOCK:
        con = _connect()
        try:
            row = con.execute("SELECT * FROM pv_user_state WHERE user_id=?", (uid,)).fetchone()
            learned = json.loads(row["learned_json"] or "[]") if row else []
            saved = json.loads(row["saved_json"] or "[]") if row else []
            cont = row["continue_json"] if row else "{}"
            streak = int(row["streak_days"] or 0) if row else 0
            last_date = str(row["last_study_date"] or "") if row else ""
            total_rev = int(row["total_reviews"] or 0) if row else 0

            target_list = learned if kind == "learned" else saved
            if iid in target_list:
                target_list = [x for x in target_list if x != iid]
                active = False
            else:
                target_list.append(iid)
                active = True
                if kind == "learned":
                    streak, last_date = _update_streak_fields(streak, last_date)

            if kind == "learned": learned = target_list
            else: saved = target_list

            con.execute(
                """
                INSERT INTO pv_user_state (user_id, learned_json, saved_json, continue_json, streak_days, last_study_date, total_reviews, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    learned_json=excluded.learned_json,
                    saved_json=excluded.saved_json,
                    streak_days=excluded.streak_days,
                    last_study_date=excluded.last_study_date,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (uid, json.dumps(learned), json.dumps(saved), cont, streak, last_date, total_rev),
            )
            con.commit()
        finally:
            con.close()
    _request_vault_sync("prep_vault_toggle")
    state = get_user_vault_state(uid)
    state["toggled"] = {"kind": kind, "item_id": iid, "active": active}
    return state


def mark_items_learned_bulk(user_id: int, item_ids: list[str], mark_all: bool = True) -> dict[str, Any]:
    """Mark or unmark an entire chapter's items as learned in one fast DB write."""
    clean_ids = [str(x).strip()[:120] for x in (item_ids or []) if str(x).strip()]
    if not clean_ids:
        return get_user_vault_state(user_id)
    init_vault_db()
    uid = int(user_id)
    with _DB_LOCK:
        con = _connect()
        try:
            row = con.execute("SELECT * FROM pv_user_state WHERE user_id=?", (uid,)).fetchone()
            learned = list(json.loads(row["learned_json"] or "[]")) if row else []
            saved = row["saved_json"] if row else "[]"
            cont = row["continue_json"] if row else "{}"
            streak = int(row["streak_days"] or 0) if row else 0
            last_date = str(row["last_study_date"] or "") if row else ""
            total_rev = int(row["total_reviews"] or 0) if row else 0

            lset = set(learned)
            if mark_all:
                for iid in clean_ids:
                    if iid not in lset:
                        learned.append(iid)
                        lset.add(iid)
                streak, last_date = _update_streak_fields(streak, last_date)
            else:
                rm = set(clean_ids)
                learned = [x for x in learned if x not in rm]

            con.execute(
                """
                INSERT INTO pv_user_state (user_id, learned_json, saved_json, continue_json, streak_days, last_study_date, total_reviews, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    learned_json=excluded.learned_json,
                    streak_days=excluded.streak_days,
                    last_study_date=excluded.last_study_date,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (uid, json.dumps(learned), saved, cont, streak, last_date, total_rev),
            )
            con.commit()
        finally:
            con.close()
    _request_vault_sync("prep_vault_bulk")
    return get_user_vault_state(uid)


def update_user_continue(user_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    init_vault_db()
    uid = int(user_id)
    clean = {
        "module": str(payload.get("module") or "")[:40],
        "subject_id": str(payload.get("subject_id") or "")[:40],
        "chapter_id": str(payload.get("chapter_id") or "")[:80],
        "title": str(payload.get("title") or "")[:90],
        "subtitle": str(payload.get("subtitle") or "")[:90],
        "ts": int(time.time()),
    }
    with _DB_LOCK:
        con = _connect()
        try:
            con.execute(
                """
                INSERT INTO pv_user_state (user_id, continue_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    continue_json=excluded.continue_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (uid, json.dumps(clean)),
            )
            con.commit()
        finally:
            con.close()
    _request_vault_sync("prep_vault_continue")
    return get_user_vault_state(uid)


def record_srs_review(user_id: int, card_id: str, rating: str) -> dict[str, Any]:
    if rating not in ("again", "good", "easy") or not card_id:
        raise ValueError("Invalid SRS review")
    init_vault_db()
    uid = int(user_id)
    cid = str(card_id).strip()[:120]
    now = time.time()
    good_steps = [1.0, 3.0, 7.0, 14.0, 30.0]
    easy_steps = [3.0, 7.0, 14.0, 30.0, 45.0]

    with _DB_LOCK:
        con = _connect()
        try:
            cur = con.execute(
                "SELECT box, interval_days, lapses, reps FROM pv_srs_cards WHERE user_id=? AND card_id=?",
                (uid, cid),
            ).fetchone()
            box = int(cur["box"]) if cur else 0
            lapses = int(cur["lapses"]) if cur else 0
            reps = int(cur["reps"]) if cur else 0

            if rating == "again":
                new_box, interval_days, due_ts = 0, 0.007, now + 600.0
                lapses += 1
            elif rating == "good":
                idx = min(box, len(good_steps) - 1)
                interval_days = good_steps[idx]
                new_box = min(box + 1, len(good_steps))
                due_ts = now + interval_days * 86400.0
            else:
                idx = min(box, len(easy_steps) - 1)
                interval_days = easy_steps[idx]
                new_box = min(box + 2, len(easy_steps))
                due_ts = now + interval_days * 86400.0

            reps += 1
            con.execute(
                """
                INSERT INTO pv_srs_cards (user_id, card_id, box, interval_days, due_ts, lapses, reps, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, card_id) DO UPDATE SET
                    box=excluded.box, interval_days=excluded.interval_days, due_ts=excluded.due_ts,
                    lapses=excluded.lapses, reps=excluded.reps, updated_at=CURRENT_TIMESTAMP
                """,
                (uid, cid, new_box, interval_days, due_ts, lapses, reps),
            )
            urow = con.execute("SELECT streak_days, last_study_date, total_reviews FROM pv_user_state WHERE user_id=?", (uid,)).fetchone()
            st = int(urow["streak_days"] or 0) if urow else 0
            ld = str(urow["last_study_date"] or "") if urow else ""
            tr = (int(urow["total_reviews"] or 0) if urow else 0) + 1
            st, ld = _update_streak_fields(st, ld)
            con.execute(
                """
                INSERT INTO pv_user_state (user_id, streak_days, last_study_date, total_reviews, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    streak_days=excluded.streak_days, last_study_date=excluded.last_study_date,
                    total_reviews=excluded.total_reviews, updated_at=CURRENT_TIMESTAMP
                """,
                (uid, st, ld, tr),
            )
            con.commit()
        finally:
            con.close()
    _request_vault_sync("prep_vault_srs")
    return get_user_vault_state(uid)


# ==============================================================================
# LIVE `ncert_reference/` PARSER + LIVE `quiz_bot.db` MCQ COUNTER
# ==============================================================================
_STOP_WORDS = {"the", "of", "and", "in", "to", "a", "an", "for", "with", "its", "their", "unit", "some", "basic"}


def _norm_tokens(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    return {w for w in words if len(w) > 1 and w not in _STOP_WORDS}


def _fetch_live_mcq_counts() -> dict[str, int]:
    """Read live chapter MCQ counts from `quiz_bot.db` (non-fatal if absent)."""
    if not QUIZ_DB_PATH.is_file():
        return {}
    out: dict[str, int] = {}
    try:
        con = sqlite3.connect(str(QUIZ_DB_PATH), timeout=5.0)
        try:
            rows = con.execute(
                "SELECT chapter, COUNT(*) FROM question_bank WHERE chapter IS NOT NULL AND TRIM(chapter)!='' GROUP BY chapter"
            ).fetchall()
            for ch_name, cnt in rows:
                out[str(ch_name).strip()] = int(cnt or 0)
        finally:
            con.close()
    except Exception:
        return {}
    return out


def _match_mcq_count(chapter_name: str, live_map: dict[str, int]) -> int:
    if not live_map:
        return 0
    low = chapter_name.lower().strip()
    for k, v in live_map.items():
        if k.lower().strip() == low:
            return v
    toks = _norm_tokens(chapter_name)
    if not toks:
        return 0
    best_score, best_cnt = 0.0, 0
    for k, v in live_map.items():
        kt = _norm_tokens(k)
        if not kt:
            continue
        inter = len(toks & kt)
        if inter == 0:
            continue
        score = inter / max(len(toks), len(kt))
        if score > best_score and score >= 0.45:
            best_score = score
            best_cnt = v
    return best_cnt


def _clean_ncert_line(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").strip())
    s = re.sub(r"^\d+\.\d+(?:\.\d+)?\s+", "", s)
    return s.strip()


def _parse_single_ncert_txt(path: Path, subject_id: str, idx_num: int) -> dict[str, Any] | None:
    """Parse an uploaded NCERT `.txt` file (`ncert_reference/<subj>/*.txt`) into crisp high-yield notes."""
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return None
    if len(raw.strip()) < 200:
        return None

    nice_name = path.stem.replace("_", " ").strip().title()
    nice_name = re.sub(r"\b(Of|And|In|The|Its|Their)\b", lambda m: m.group(0).lower(), nice_name)
    nice_name = nice_name[0].upper() + nice_name[1:]

    # 1. Look for NCERT SUMMARY section if present (goldmine of official NCERT takeaways!)
    summary_bullets: list[str] = []
    m_sum = re.search(r"(?im)^\s*SUMMARY\s*$", raw)
    if m_sum:
        sum_block = raw[m_sum.end(): m_sum.end() + 6500]
        m_ex = re.search(r"(?im)^\s*EXERCISES?\s*$", sum_block)
        if m_ex:
            sum_block = sum_block[:m_ex.start()]
        sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", re.sub(r"\s+", " ", sum_block).strip())
        for s in sents:
            cs = _clean_ncert_line(s)
            if 42 <= len(cs) <= 260 and not re.search(r"(?i)^(figure|fig\.|table|ncert|reprint|rationalised|page|\d+\s*$)", cs):
                summary_bullets.append(cs)
            if len(summary_bullets) >= 12:
                break

    # 2. Extract high-yield NCERT factual / numerical / definition sentences from chapter body
    body_text = raw[:m_sum.start()] if m_sum else raw[:35000]
    body_clean = re.sub(r"\s+", " ", body_text)
    all_sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", body_clean)

    key_facts: list[str] = []
    seen_low: set[str] = set(b.lower()[:55] for b in summary_bullets)
    fact_re = re.compile(
        r"(?i)\b(called|known as|defined as|consists of|composed of|characterised by|occurs in|discovered by|proposed by|exception|only|always|never|largest|smallest|longest|highest|lowest|reduces|increases|converts|produces|contains|secretes|enzyme|hormone|chromosome|ATP|DNA|RNA|pH|mmHg|nm|μm|°C|K|mL|L/day)\b"
    )
    for s in all_sents:
        cs = _clean_ncert_line(s)
        if not (48 <= len(cs) <= 230):
            continue
        if re.search(r"(?i)(fig\.|figure\s+\d|table\s+\d|rationalised|reprint|not to be republished|chapter\s+\d|^\d+\.)", cs):
            continue
        if fact_re.search(cs):
            sig = cs.lower()[:55]
            if sig not in seen_low:
                seen_low.add(sig)
                key_facts.append(cs)
        if len(key_facts) >= 14:
            break

    sections: list[dict[str, Any]] = []
    if summary_bullets:
        sections.append({
            "title": "Official NCERT Summary Points",
            "high_yield": True,
            "bullets": summary_bullets[:10],
            "ncert": f"Extracted directly from your uploaded NCERT chapter ({path.name}).",
        })
    if key_facts:
        sections.append({
            "title": "High-Yield NCERT Lines & Facts",
            "high_yield": True,
            "bullets": key_facts[:12],
        })
    if not sections:
        return None

    # Auto-craft 2 sharp Q&A recall cards from the cleanest definition sentences
    qa_list: list[dict[str, str]] = []
    for idx_q, fact in enumerate((summary_bullets + key_facts)[:20]):
        m_def = re.match(r"^([A-Z][A-Za-z0-9\s\-]{2,48}?)\s+(?:is|are)\s+(?:a|an|the|called|known as|defined as)?\s*(.{28,180})$", fact)
        if m_def:
            term = m_def.group(1).strip()
            qa_list.append({
                "id": f"qa_ncert_{path.stem}_{len(qa_list)+1}",
                "q": f"NCERT Recall ({nice_name}): What is {term}?",
                "a": fact,
            })
        if len(qa_list) >= 3:
            break

    return {
        "id": f"ncert_{subject_id}_{path.stem}",
        "subject_id": subject_id,
        "num": idx_num,
        "name": nice_name,
        "high_yield": True,
        "source": "NCERT TXT",
        "summary": f"Loaded directly from uploaded NCERT ({path.stat().st_size // 1024} KB · {sum(len(s.get('bullets', [])) for s in sections)} points).",
        "sections": sections,
        "qa": qa_list,
    }


def _load_ncert_reference_notes() -> list[dict[str, Any]]:
    if not NCERT_REF_DIR.is_dir():
        return []
    folder_map = {
        "botany": "botany",
        "zoology": "zoology",
        "physics": "physics",
        "physical_chem": "physical_chem",
        "physical_chemistry": "physical_chem",
        "inorganic_chem": "inorganic_chem",
        "inorganic_chemistry": "inorganic_chem",
        "organic_chem": "organic_chem",
        "organic_chemistry": "organic_chem",
        "chemistry": "physical_chem",
    }
    parsed: list[dict[str, Any]] = []
    for sub_dir in sorted(NCERT_REF_DIR.iterdir()):
        if not sub_dir.is_dir():
            continue
        sid = folder_map.get(sub_dir.name.lower())
        if not sid:
            continue
        for idx, fp in enumerate(sorted(sub_dir.glob("*.txt")), 1):
            node = _parse_single_ncert_txt(fp, sid, idx)
            if node:
                parsed.append(node)
    return parsed


def _build_flashcards(notes_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for ch in FORMULA_CHAPTERS:
        for it in ch["items"]:
            cards.append({
                "id": f"fc_{it['id']}",
                "kind": "formula",
                "subject_id": ch["subject_id"],
                "chapter": ch["name"],
                "front": it["title"],
                "front_hint": f"{ch['name']} · {it['section']}",
                "back_latex": it["latex"],
                "back_sub": it["explanation"] + (f"\nTRAP: {it['trap']}" if it.get("trap") else ""),
            })
    for rx in NAMED_REACTIONS:
        cards.append({
            "id": f"fc_{rx['id']}",
            "kind": "qa",
            "subject_id": rx["subject_id"],
            "chapter": rx["chapter"],
            "front": f"{rx['name']} — Reagent & Product?",
            "front_hint": f"Named Reaction · {rx['chapter']}",
            "back_latex": rx["latex"],
            "back_sub": rx.get("trap") or rx.get("mechanism") or "",
        })
    for nc in notes_list:
        for qa in nc.get("qa", []):
            cards.append({
                "id": f"fc_{qa['id']}",
                "kind": "qa",
                "subject_id": nc["subject_id"],
                "chapter": nc["name"],
                "front": qa["q"],
                "front_hint": f"NCERT Q&A · {nc['name']}",
                "back_latex": "",
                "back_main": qa["a"],
                "back_sub": nc.get("name", ""),
            })
    return cards


def get_vault_catalog(force: bool = False) -> dict[str, Any]:
    global _CATALOG_CACHE, _CATALOG_TS
    now = time.monotonic()
    if not force and _CATALOG_CACHE is not None and (now - _CATALOG_TS) < _CATALOG_TTL:
        return _CATALOG_CACHE

    live_mcqs = _fetch_live_mcq_counts()
    formula_chapters = []
    for ch in FORMULA_CHAPTERS:
        c2 = dict(ch)
        c2["mcqs"] = _match_mcq_count(ch["name"], live_mcqs)
        formula_chapters.append(c2)

    # Merge curated high-yield notes (Important FIRST!) + LIVE uploaded `ncert_reference/` chapters!
    ncert_notes = _load_ncert_reference_notes()
    notes_chapters = _prioritize_key_first(list(CURATED_NOTES_CHAPTERS)) + ncert_notes
    for nc in notes_chapters:
        nc["mcqs"] = _match_mcq_count(nc["name"], live_mcqs)

    flashcards = _build_flashcards(notes_chapters)
    total_formulas = sum(len(ch["items"]) for ch in formula_chapters)
    total_note_points = sum(
        sum(len(s.get("bullets", [])) + (len(s["table"]["rows"]) if s.get("table") else 0) for s in nc.get("sections", []))
        + len(nc.get("qa", []))
        for nc in notes_chapters
    )

    _CATALOG_CACHE = {
        "version": "66.0",
        "brand": "ELISHA Prep Vault",
        "subjects": SUBJECTS_META,
        "formula_chapters": formula_chapters,
        "notes_chapters": notes_chapters,
        "named_reactions": NAMED_REACTIONS,
        "constants": CONSTANTS_LIST,
        "elements": ELEMENTS_LIST,
        "flashcards": flashcards,
        "counts": {
            "formulas": total_formulas,
            "formula_chapters": len(formula_chapters),
            "notes_chapters": len(notes_chapters),
            "note_points": total_note_points,
            "ncert_txt_loaded": len(ncert_notes),
            "reactions": len(NAMED_REACTIONS),
            "constants": len(CONSTANTS_LIST),
            "elements": len(ELEMENTS_LIST),
            "flashcards": len(flashcards),
        },
    }
    _CATALOG_TS = now
    return _CATALOG_CACHE


def invalidate_catalog_cache() -> None:
    global _CATALOG_CACHE, _CATALOG_TS
    _CATALOG_CACHE = None
    _CATALOG_TS = 0.0

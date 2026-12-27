# -*- coding: utf-8 -*-
"""✨ ELISHA ACADEMY v53.2 — All-Batch Test Planner Notification Hub & Editable App Updates News Engine.

Aggregates upcoming & all tests across ALL batches:
- Yakeen NEET 2.0 2027 (live DM-uploaded PDF priority -> built-in 30-test planner fallback)
- Yakeen NEET 3.0 2027 (DM-uploaded PDF -> planner txt)
- Yakeen NEET 4.0 2027 (DM-uploaded PDF / verified 21-test built-in planner)
- Abhiyaan 700+ NEET 2027 (DM-uploaded PDF -> planner txt)
- PW Dropper NRTS / RTS 2027 (built-in NRTS schedule)

Full CRUD App Updates & Release News (`data/miniapp_updates_news.json`) — Owner can Add, Edit & Delete ANY item.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.miniapp_notifications_v53")
IST = ZoneInfo("Asia/Kolkata")
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
NEWS_FILE = DATA_DIR / "miniapp_updates_news.json"

BATCH_CATALOG: list[dict[str, str]] = [
    {"key": "yakeen2", "short": "Yakeen 2.0", "title": "Yakeen NEET 2.0 2027", "dot": "🩷", "color": "#ec4899"},
    {"key": "yakeen3", "short": "Yakeen 3.0", "title": "Yakeen NEET 3.0 2027", "dot": "🩵", "color": "#0ea5e9"},
    {"key": "yakeen4", "short": "Yakeen 4.0", "title": "Yakeen NEET 4.0 2027", "dot": "💚", "color": "#10b981"},
    {"key": "abhiyaan700", "short": "Abhiyaan 700+", "title": "Abhiyaan 700+ NEET 2027", "dot": "🧡", "color": "#f59e0b"},
    {"key": "rts", "short": "RTS (NRTS)", "title": "PW Dropper NRTS 2027", "dot": "💙", "color": "#6366f1"},
]
BATCH_BY_KEY = {b["key"]: b for b in BATCH_CATALOG}

DEFAULT_APP_NEWS: list[dict[str, Any]] = [
    {
        "id": "v53_notif_hub",
        "version": "v53.2",
        "tag": "NEW FEATURE",
        "tag_color": "#0ea5e9",
        "date": "2026-12-05",
        "title": "🔔 Smart Notification Center, Big Test Planner & App News",
        "summary": "Top-right bell se ab sabhi batches (Yakeen 2.0, 3.0, 4.0, Abhiyaan 700+ & RTS) ke Upcoming & All Tests bade display me dekho, kisi bhi date ka syllabus search karo, aur App News pao.",
        "highlights": [
            "Date-wise Upcoming Alerts (Today, Tomorrow, Next 7 Days & 21 Days)",
            "All Tests & Upcoming Tests grouped cleanly by Test Name, Batch or Month",
            "Advanced Date Picker + Chapter/Test Search across all 5 batches",
            "Yakeen 2.0 (30-Test) & Yakeen 4.0 (21-Test) live syllabus sync",
        ],
    },
    {
        "id": "v52_ultra_ui",
        "version": "v52.0",
        "tag": "ULTRA UI",
        "tag_color": "#8b5cf6",
        "date": "2026-12-05",
        "title": "✨ ELISHA Academy Ultra Level Web Portal & Persistent Login",
        "summary": "Animated aurora login portal, 1-Tap Instant Start (zero Telegram required), 30-day persistent login token, aur smooth GPU-accelerated dashboard effects.",
        "highlights": [
            "Login once & stay signed in for 30 days (no repeated login prompts)",
            "1-Tap Instant Start creates a standalone web account in 1 second",
            "Optional Telegram Sync drawer neatly tucked inside the login card",
            "Tactile button ripples, frosted glass bars & smooth card transitions",
        ],
    },
    {
        "id": "v51_doubt_deep",
        "version": "v51.5",
        "tag": "AI UPGRADE",
        "tag_color": "#10b981",
        "date": "2026-12-04",
        "title": "🧠 Doubt Solver Deep Analysis Pro (3-Page Handwritten Notes)",
        "summary": "Upgraded multimodal Vision + high-reasoning solver with zero-shortcut step-by-step derivations, exponent sanity checks, and clean 3-page ruled notebook rendering.",
        "highlights": [
            "Direct multimodal image reading for graphs, exponents & reactions",
            "Step-by-step formula derivation + explicit arithmetic breakdown",
            "Clean English & Hinglish handwritten notebook cards (up to 3 pages)",
        ],
    },
]


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _today_ist() -> date:
    return datetime.now(IST).date()


def _parse_iso_or_any_date(raw: Any) -> date | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        pass
    try:
        from app.handlers import batch_test_planners as btp
        return btp._parse_any_date(s)
    except Exception:
        pass
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%B %d, %Y", "%d %B %Y", "%b %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None


def _normalize_sections_map(raw_sections: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"PHYSICS": [], "CHEMISTRY": [], "BOTANY": [], "ZOOLOGY": []}
    if isinstance(raw_sections, dict):
        for k, v in raw_sections.items():
            sk = str(k or "").strip().upper()
            if sk in out and isinstance(v, list):
                out[sk] = [str(x).strip() for x in v if str(x).strip()]
    elif isinstance(raw_sections, list):
        try:
            from app.handlers import batch_test_planners as btp
            cleaned = btp._reclassify_sections_if_needed(raw_sections)
        except Exception:
            cleaned = raw_sections
        for item in cleaned or []:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                sk = str(item[0] or "").strip().upper()
                vals = item[1] if isinstance(item[1], list) else []
                if sk in out:
                    for x in vals:
                        sx = str(x).strip()
                        if sx and sx not in out[sk]:
                            out[sk].append(sx)
                elif vals:
                    out.setdefault(sk, [])
                    for x in vals:
                        sx = str(x).strip()
                        if sx and sx not in out[sk]:
                            out[sk].append(sx)
    return out


def _infer_test_type(test_name: str, explicit_type: str = "") -> str:
    if explicit_type:
        return explicit_type
    low = (test_name or "").lower()
    if "full" in low:
        return "Full Syllabus"
    if "rank booster" in low or "rbt" in low:
        return "Rank Booster"
    if "aits" in low:
        return "AITS"
    if "nrts" in low or "rts" in low:
        return "NRTS"
    return "Part Test"


def _make_test_card(
    *,
    batch_key: str,
    test_name: str,
    test_date: date,
    sections: dict[str, list[str]],
    today: date,
    test_type: str = "",
    source: str = "builtin",
) -> dict[str, Any]:
    meta = BATCH_BY_KEY.get(batch_key) or {
        "key": batch_key,
        "short": batch_key.upper(),
        "title": batch_key.upper(),
        "dot": "📘",
        "color": "#0ea5e9",
    }
    days_left = (test_date - today).days
    if days_left < 0:
        status = "completed"
        countdown = f"{abs(days_left)}d ago"
    elif days_left == 0:
        status = "today"
        countdown = "TODAY"
    elif days_left == 1:
        status = "tomorrow"
        countdown = "Tomorrow"
    elif days_left <= 7:
        status = "soon"
        countdown = f"In {days_left} days"
    else:
        status = "upcoming"
        countdown = f"In {days_left} days"

    clean_secs = {k: v for k, v in sections.items() if v}
    total_ch = sum(len(v) for v in clean_secs.values())
    slug = re.sub(r"[^a-z0-9]+", "_", f"{batch_key}_{test_date.isoformat()}_{test_name}".lower()).strip("_")

    return {
        "id": slug[:72],
        "batch_key": batch_key,
        "batch_short": meta["short"],
        "batch_name": meta["title"],
        "batch_dot": meta["dot"],
        "batch_color": meta["color"],
        "test_name": str(test_name or "Upcoming Test").strip(),
        "test_date": test_date.isoformat(),
        "date_label": test_date.strftime("%A, %d %b %Y"),
        "month_key": test_date.strftime("%Y-%m"),
        "month_label": test_date.strftime("%B %Y"),
        "days_left": days_left,
        "status": status,
        "countdown": countdown,
        "test_type": _infer_test_type(test_name, test_type),
        "source": source,
        "sections": clean_secs,
        "subject_counts": {
            "PHYSICS": len(sections.get("PHYSICS") or []),
            "CHEMISTRY": len(sections.get("CHEMISTRY") or []),
            "BOTANY": len(sections.get("BOTANY") or []),
            "ZOOLOGY": len(sections.get("ZOOLOGY") or []),
        },
        "total_chapters": total_ch,
    }


def _load_batch_tests_for_key(batch_key: str, today: date) -> tuple[list[dict[str, Any]], str]:
    from app.handlers import batch_test_planners as btp

    store = btp.load_uploaded_syllabi_store().get("batches") or {}
    ent = store.get(batch_key)
    pdf_filename = str(ent.get("filename") or "") if isinstance(ent, dict) else ""

    if isinstance(ent, dict) and ent.get("tests"):
        cards: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        for t in ent.get("tests") or []:
            td = _parse_iso_or_any_date(t.get("test_date") or t.get("date"))
            if td is None:
                continue
            tname = str(t.get("test_name") or t.get("name") or "Test").strip()
            secs = _normalize_sections_map(t.get("sections"))
            if not any(secs.values()):
                secs = _normalize_sections_map({
                    "PHYSICS": t.get("physics") or [],
                    "CHEMISTRY": t.get("chemistry") or [],
                    "BOTANY": t.get("botany") or [],
                    "ZOOLOGY": t.get("zoology") or [],
                })
            dedupe = (td.isoformat(), tname.lower())
            if dedupe in seen_keys:
                continue
            seen_keys.add(dedupe)
            cards.append(_make_test_card(
                batch_key=batch_key,
                test_name=tname,
                test_date=td,
                sections=secs,
                today=today,
                test_type=str(t.get("type") or ""),
                source="uploaded_pdf",
            ))
        if cards:
            cards.sort(key=lambda c: (c["test_date"], c["test_name"]))
            return cards, pdf_filename

    if batch_key == "yakeen2":
        try:
            from app.handlers import yakeen as yk
            raw_tests = list(getattr(yk, "YAKEEN_TESTS", []) or [])
            cards = []
            for t in raw_tests:
                if not isinstance(t, dict):
                    continue
                td = _parse_iso_or_any_date(t.get("date"))
                if td is None:
                    continue
                secs = _normalize_sections_map({
                    "PHYSICS": t.get("physics") or [],
                    "CHEMISTRY": t.get("chemistry") or [],
                    "BOTANY": t.get("botany") or [],
                    "ZOOLOGY": t.get("zoology") or [],
                })
                cards.append(_make_test_card(
                    batch_key="yakeen2",
                    test_name=str(t.get("name") or "NEET Test"),
                    test_date=td,
                    sections=secs,
                    today=today,
                    test_type=str(t.get("type") or ""),
                    source="builtin",
                ))
            cards.sort(key=lambda c: (c["test_date"], c["test_name"]))
            return cards, pdf_filename
        except Exception as exc:
            logger.warning("Failed loading Yakeen 2.0 built-in tests: %s", exc)
            return [], pdf_filename

    if batch_key == "rts":
        try:
            from app.handlers import yakeen as yk
            nrts_tests = list(getattr(yk, "NRTS_TESTS", []) or [])
            nrts_syl = getattr(yk, "NRTS_SYLLABUS", {}) or {}
            cards = []
            for t in nrts_tests:
                if not isinstance(t, dict):
                    continue
                td = _parse_iso_or_any_date(t.get("date"))
                if td is None:
                    continue
                d_iso = td.isoformat()
                syl = nrts_syl.get(d_iso) or {}
                secs = _normalize_sections_map({
                    "PHYSICS": syl.get("physics") or t.get("physics") or [],
                    "CHEMISTRY": syl.get("chemistry") or t.get("chemistry") or [],
                    "BOTANY": syl.get("botany") or t.get("botany") or [],
                    "ZOOLOGY": syl.get("zoology") or t.get("zoology") or [],
                })
                cards.append(_make_test_card(
                    batch_key="rts",
                    test_name=str(t.get("name") or "NRTS Test").replace("Dropper ", ""),
                    test_date=td,
                    sections=secs,
                    today=today,
                    test_type=str(t.get("type") or "NRTS"),
                    source="builtin",
                ))
            cards.sort(key=lambda c: (c["test_date"], c["test_name"]))
            return cards, pdf_filename
        except Exception as exc:
            logger.warning("Failed loading RTS tests: %s", exc)
            return [], pdf_filename

    planner_info = btp.PLANNERS.get(batch_key)
    if planner_info:
        _, filename = planner_info
        path = btp.EXTRACT_DIR / filename
        if not path.exists():
            path = btp.LEGACY_EXTRACT_DIR / filename
        if path.exists():
            try:
                raw_txt = path.read_text(encoding="utf-8", errors="replace")
                parsed = btp.parse_syllabus_text_into_tests(raw_txt, batch_key)
                cards = []
                seen: set[tuple[str, str]] = set()
                for t in parsed:
                    td = _parse_iso_or_any_date(t.get("test_date"))
                    if td is None:
                        continue
                    tname = str(t.get("test_name") or "Test").strip()
                    secs = _normalize_sections_map(t.get("sections"))
                    if not any(secs.values()):
                        continue
                    dedupe = (td.isoformat(), tname.lower())
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    cards.append(_make_test_card(
                        batch_key=batch_key,
                        test_name=tname,
                        test_date=td,
                        sections=secs,
                        today=today,
                        source="planner_txt",
                    ))
                cards.sort(key=lambda c: (c["test_date"], c["test_name"]))
                return cards, pdf_filename
            except Exception as exc:
                logger.warning("Failed parsing planner txt for %s: %s", batch_key, exc)

    return [], pdf_filename


def _load_news_store() -> dict[str, Any]:
    """Unified seeded store so Owner can edit or delete BOTH custom and built-in items."""
    if NEWS_FILE.exists():
        try:
            raw = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("items"), list):
                return {"seeded": True, "items": [dict(x) for x in raw["items"] if isinstance(x, dict) and x.get("title")]}
            if isinstance(raw, list):
                custom = [dict(x) for x in raw if isinstance(x, dict) and x.get("title")]
                seen = {str(x.get("id") or "") for x in custom}
                merged = list(custom)
                for d in DEFAULT_APP_NEWS:
                    if d["id"] not in seen:
                        merged.append(dict(d))
                store = {"seeded": True, "items": merged}
                _atomic_write_json(NEWS_FILE, store)
                return store
        except Exception as exc:
            logger.warning("Failed reading app news store: %s", exc)
    return {"seeded": True, "items": [dict(x) for x in DEFAULT_APP_NEWS]}


def _save_news_store(items: list[dict[str, Any]]) -> None:
    _atomic_write_json(NEWS_FILE, {"seeded": True, "items": items[:40]})
    try:
        import sync_state as _ss_v54
        _ss_v54.request_instant_sync('app_news_update')
    except Exception:
        pass


def load_app_news() -> list[dict[str, Any]]:
    store = _load_news_store()
    items = list(store.get("items") or [])
    if not any(str(x.get('id') or '') == 'news_v58_prep_vault' for x in items):
        items.insert(0, {
            'id': 'news_v58_prep_vault',
            'version': 'v58.0',
            'tag': 'NEW',
            'date': _today_ist().isoformat(),
            'title': 'ELISHA Prep Vault — 7-in-1 NCERT Revision Studio',
            'summary': 'All 87 Class 11 & 12 NCERT chapters with real KaTeX formulas, High-Yield Notes, SRS Flashcards, Log/Antilog Calculator Tables, 42 Named Reactions & 118-Element Periodic Table.',
            'highlights': [
                '368+ KaTeX Formulas across Physics, Chemistry, Botany & Zoology',
                'Cinema Presentation Theater with blur-to-sharp active recall',
                'Redesigned Test Schedule & Isolated Single-Test Syllabus viewer',
            ],
        })
    items.sort(key=lambda x: str(x.get("date") or ""), reverse=True)
    return items[:40]


def add_app_news_item(
    *,
    title: str,
    summary: str,
    version: str = "",
    tag: str = "UPDATE",
    date_str: str = "",
    highlights: list[str] | None = None,
) -> dict[str, Any]:
    clean_title = str(title or "").strip()[:140]
    clean_summary = str(summary or "").strip()[:600]
    if not clean_title or not clean_summary:
        raise ValueError("Title and summary are required.")

    clean_date = str(date_str or "").strip()[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean_date):
        clean_date = _today_ist().isoformat()

    item = {
        "id": f"news_{int(time.time() * 1000)}",
        "version": str(version or "LIVE").strip()[:24],
        "tag": str(tag or "UPDATE").strip().upper()[:20],
        "tag_color": "#0ea5e9",
        "date": clean_date,
        "title": clean_title,
        "summary": clean_summary,
        "highlights": [str(h).strip()[:180] for h in (highlights or []) if str(h).strip()][:8],
        "is_custom": True,
    }

    items = _load_news_store()["items"]
    items.insert(0, item)
    _save_news_store(items)
    return item


def update_app_news_item(
    news_id: str,
    *,
    title: str,
    summary: str,
    version: str | None = None,
    tag: str | None = None,
    date_str: str | None = None,
    highlights: list[str] | None = None,
) -> dict[str, Any]:
    nid = str(news_id or "").strip()
    clean_title = str(title or "").strip()[:140]
    clean_summary = str(summary or "").strip()[:600]
    if not nid:
        raise ValueError("News ID is required.")
    if not clean_title or not clean_summary:
        raise ValueError("Title and summary are required.")

    items = _load_news_store()["items"]
    updated: dict[str, Any] | None = None
    for item in items:
        if str(item.get("id") or "") == nid:
            item["title"] = clean_title
            item["summary"] = clean_summary
            if version is not None:
                item["version"] = str(version).strip()[:24]
            if tag is not None:
                item["tag"] = str(tag).strip().upper()[:20] or "UPDATE"
            if date_str is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(date_str).strip()):
                item["date"] = str(date_str).strip()
            if highlights is not None:
                item["highlights"] = [str(h).strip()[:180] for h in highlights if str(h).strip()][:8]
            item["edited_at"] = datetime.now(IST).isoformat(timespec="seconds")
            updated = item
            break

    if updated is None:
        raise ValueError("News item not found.")

    _save_news_store(items)
    return updated


def delete_app_news_item(news_id: str) -> bool:
    nid = str(news_id or "").strip()
    if not nid:
        return False
    items = _load_news_store()["items"]
    next_list = [x for x in items if str(x.get("id") or "") != nid]
    if len(next_list) == len(items):
        return False
    _save_news_store(next_list)
    return True


def get_notifications_hub_payload(is_owner: bool = False) -> dict[str, Any]:
    today = _today_ist()
    all_tests: list[dict[str, Any]] = []
    batch_summaries: list[dict[str, Any]] = []

    for b in BATCH_CATALOG:
        bkey = b["key"]
        cards, pdf_fname = _load_batch_tests_for_key(bkey, today)
        all_tests.extend(cards)
        up = [c for c in cards if c["days_left"] >= 0]
        nxt = up[0] if up else None
        batch_summaries.append({
            **b,
            "total_tests": len(cards),
            "upcoming_tests": len(up),
            "pdf_filename": pdf_fname,
            "next_test_name": nxt["test_name"] if nxt else "",
            "next_test_date": nxt["test_date"] if nxt else "",
            "next_countdown": nxt["countdown"] if nxt else "",
        })

    all_tests.sort(key=lambda c: (c["test_date"], c["batch_key"], c["test_name"]))
    upcoming_tests = [c for c in all_tests if c["days_left"] >= 0]

    alerts = [c for c in upcoming_tests if c["days_left"] <= 21]
    if not alerts:
        seen_b: set[str] = set()
        for c in upcoming_tests:
            if c["batch_key"] not in seen_b:
                alerts.append(c)
                seen_b.add(c["batch_key"])

    imminent_count = sum(1 for c in upcoming_tests if c["days_left"] <= 7)
    news = load_app_news()

    return {
        "ok": True,
        "today": today.isoformat(),
        "today_label": today.strftime("%A, %d %B %Y"),
        "is_owner": bool(is_owner),
        "batches": batch_summaries,
        "alerts": alerts,
        "upcoming_tests": upcoming_tests,
        "all_tests": all_tests,
        "news": news,
        "badge_count": imminent_count + min(3, len(news)),
        "imminent_count": imminent_count,
    }

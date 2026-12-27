# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v65.0 — STRICT OWNER-ONLY Live Online AI Enrichment Engine (2nd Priority after NCERT).

Priority & Access Architecture:
1. NCERT Class 11 & 12 textbook content is ALWAYS 1st Priority (shown first, tagged `NCERT`).
2. Online AI (`app.services.ai_provider_router.ask_ai` -> Groq / Gemini / Cloudflare AI) is 2nd Priority:
   - STRICTLY OWNER-ONLY to add/generate or delete AI Online cards (non-owners get 403 PermissionError!).
   - Persists globally in SQLite (`data/prep_vault_v56.db` -> `vault_ai_items`) & triggers Cloud Vault sync,
     so ALL students immediately read & practise every AI Online card published by the Owner!
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.prep_vault_ai_v65")
ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "prep_vault_v56.db"


def _request_vault_sync(reason: str = "prep_vault_ai_v65") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=20.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL;")
    return con


def init_ai_vault_table() -> None:
    con = _connect()
    try:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS vault_ai_items (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                title TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_by INTEGER DEFAULT 0,
                created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_vai_kind_target ON vault_ai_items(kind, target_id);
            """
        )
        con.commit()
    finally:
        con.close()


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _extract_json_obj(raw: str) -> dict[str, Any] | None:
    s = str(raw or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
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


def _call_online_ai(prompt: str, system_prompt: str, max_tokens: int = 1200) -> dict[str, Any]:
    # ELISHA_PREP_VAULT_AI_FIX_V98: Try fast native JSON Groq first, then multi-provider router
    # using the EXACT parameter name `max_completion_tokens` (fixes TypeError -> 502 Bad Gateway!).
    errors: list[str] = []
    try:
        from app.services import miniapp_ai as _mai98
        direct = _mai98._groq_json_sync(system_prompt, prompt, max_tokens=max_tokens, timeout_s=22.0)
        if isinstance(direct, dict) and direct:
            return direct
    except Exception as exc:
        errors.append(f"groq_json: {type(exc).__name__}: {str(exc)[:100]}")

    try:
        from app.services.ai_provider_router import ask_ai
        raw = ask_ai(
            prompt,
            system_prompt=system_prompt,
            max_completion_tokens=max_tokens,
            temperature=0.25,
            raise_on_unavailable=True,
        )
        parsed = _extract_json_obj(raw)
        if parsed:
            return parsed
        errors.append("router: invalid JSON response")
    except Exception as exc:
        errors.append(f"router: {type(exc).__name__}: {str(exc)[:140]}")

    raise RuntimeError("AI Online fetch failed (" + " | ".join(errors) + "). Check /aikeystatus and try again.")


def load_all_ai_vault_items() -> dict[str, list[dict[str, Any]]]:
    init_ai_vault_table()
    out: dict[str, list[dict[str, Any]]] = {
        "formula": [],
        "note": [],
        "reaction": [],
        "constant": [],
    }
    con = _connect()
    try:
        rows = con.execute(
            "SELECT id, kind, subject_id, target_id, title, payload_json, created_at "
            "FROM vault_ai_items ORDER BY created_at ASC"
        ).fetchall()
        for r in rows:
            k = str(r["kind"] or "")
            if k not in out:
                continue
            try:
                payload = json.loads(r["payload_json"] or "{}")
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            payload["id"] = str(r["id"])
            payload["source"] = "AI Online"
            payload["ai_generated"] = True
            payload["_target_id"] = str(r["target_id"])
            payload["_subject_id"] = str(r["subject_id"])
            out[k].append(payload)
    finally:
        con.close()
    return out


def delete_ai_vault_item(item_id: str) -> bool:
    init_ai_vault_table()
    iid = str(item_id or "").strip()
    if not iid:
        return False
    con = _connect()
    try:
        cur = con.execute("DELETE FROM vault_ai_items WHERE id=?", (iid,))
        con.commit()
        ok = cur.rowcount > 0
    finally:
        con.close()
    if ok:
        _request_vault_sync("prep_vault_ai_delete")
    return ok


def generate_ai_vault_pack(
    *,
    user_id: int,
    is_owner: bool,
    kind: str,
    target_id: str = "",
    subject_id: str = "",
    chapter_name: str = "",
    topic_query: str = "",
    existing_titles: list[str] | None = None,
) -> dict[str, Any]:
    """STRICT OWNER-ONLY: Generate NCERT-aligned 2nd-priority AI Online items and persist globally."""
    if not bool(is_owner):
        raise PermissionError("Only the Bot Owner can add AI Online items to ELISHA Prep Vault.")

    init_ai_vault_table()

    k = str(kind or "").strip().lower()
    if k not in ("formula", "note", "reaction", "constant", "topic"):
        raise ValueError("Unsupported AI Vault generation kind.")

    existing_norm = {_norm(t) for t in (existing_titles or []) if t}
    skip_preview = ", ".join((existing_titles or [])[:18])
    sys_prompt = (
        "You are an expert NEET UG & JEE Main NCERT academic editor. "
        "STRICT PRIORITY RULE: 1st Priority is Class 11 & 12 NCERT textbook accuracy (definitions, values, reactions, units); "
        "2nd Priority is high-yield NEET/JEE exam shortcuts, traps & mnemonics. "
        "Output ONLY valid compact JSON matching the exact requested schema — zero markdown fences, zero extra commentary. "
        "Use valid KaTeX LaTeX strings (double-escaped backslashes in JSON, e.g. \\\\frac{a}{b})."
    )

    if k == "formula":
        if not target_id or not chapter_name:
            raise ValueError("Chapter selection required.")
        prompt = (
            f"Generate 4 NEW high-yield NEET/JEE formula/law cards for:\n"
            f"Subject: {subject_id} | Chapter: {chapter_name}\n"
            f"DO NOT duplicate any of these existing titles: [{skip_preview}]\n"
            'Return STRICT JSON ONLY:\n'
            '{"items":[{"title":"...","latex":"...","section":"AI Online Extras","explanation":"crisp 1-2 sentence NCERT explanation","vars":"symbol definitions","key":true,"trap":"optional exam trap","trick":"optional shortcut"}]}'
        )
        data = _call_online_ai(prompt, sys_prompt, max_tokens=1100)
        raw_items = data.get("items") if isinstance(data.get("items"), list) else []
        saved: list[dict[str, Any]] = []
        now = time.time()
        con = _connect()
        try:
            for it in raw_items[:5]:
                if not isinstance(it, dict):
                    continue
                title = str(it.get("title") or "").strip()[:120]
                latex = str(it.get("latex") or "").strip()[:420]
                exp = str(it.get("explanation") or "").strip()[:360]
                if len(title) < 4 or not latex or not exp or _norm(title) in existing_norm:
                    continue
                existing_norm.add(_norm(title))
                fid = "ai_f_" + hashlib.md5(f"{target_id}|{title}|{now}".encode()).hexdigest()[:10]
                obj = {
                    "id": fid,
                    "title": title,
                    "latex": latex,
                    "section": str(it.get("section") or "AI Online Extras").strip()[:48],
                    "explanation": exp,
                    "vars": str(it.get("vars") or "").strip()[:180],
                    "key": bool(it.get("key", False)),
                    "trap": str(it.get("trap") or "").strip()[:220],
                    "trick": str(it.get("trick") or "").strip()[:220],
                    "source": "AI Online",
                    "ai_generated": True,
                }
                con.execute(
                    "INSERT OR REPLACE INTO vault_ai_items (id, kind, subject_id, target_id, title, payload_json, created_by, created_at) "
                    "VALUES (?, 'formula', ?, ?, ?, ?, ?, ?)",
                    (fid, subject_id or "physics", target_id, title, json.dumps(obj, ensure_ascii=False), int(user_id), now),
                )
                saved.append(obj)
            con.commit()
        finally:
            con.close()
        if saved:
            _request_vault_sync("prep_vault_ai_formula")
        return {"ok": True, "kind": k, "added": len(saved), "items": saved}

    if k == "note":
        if not target_id or not chapter_name:
            raise ValueError("Note chapter required.")
        prompt = (
            f"Generate 1 rich NEW NCERT-priority + high-yield NEET/JEE revision note section for:\n"
            f"Subject: {subject_id} | Chapter: {chapter_name}\n"
            f"Avoid repeating existing section titles: [{skip_preview}]\n"
            'Return STRICT JSON ONLY:\n'
            '{"title":"Section Heading","bullets":["bullet 1","bullet 2","bullet 3","bullet 4","bullet 5"],"trap":"common exam trap","trick":"memory mnemonic or shortcut","ncert":"exact NCERT highlight line","qa":[{"q":"concise recall question","a":"crisp answer"},{"q":"second recall question","a":"crisp answer"}]}'
        )
        data = _call_online_ai(prompt, sys_prompt, max_tokens=1150)
        title = str(data.get("title") or "AI Online High-Yield Supplement").strip()[:110]
        bullets = [str(b).strip()[:280] for b in (data.get("bullets") or []) if str(b).strip()][:6]
        if len(bullets) < 2:
            raise RuntimeError("AI returned insufficient note points — please try again.")
        now = time.time()
        nid = "ai_n_" + hashlib.md5(f"{target_id}|{title}|{now}".encode()).hexdigest()[:10]
        qa_clean = []
        for idx, qitem in enumerate((data.get("qa") or [])[:3]):
            if isinstance(qitem, dict) and str(qitem.get("q") or "").strip() and str(qitem.get("a") or "").strip():
                qa_clean.append({
                    "id": f"{nid}_qa{idx}",
                    "q": str(qitem["q"]).strip()[:200],
                    "a": str(qitem["a"]).strip()[:320],
                })
        obj = {
            "id": nid,
            "title": title,
            "high_yield": True,
            "bullets": bullets,
            "trap": str(data.get("trap") or "").strip()[:240],
            "trick": str(data.get("trick") or "").strip()[:240],
            "ncert": str(data.get("ncert") or "").strip()[:260],
            "qa": qa_clean,
            "source": "AI Online",
            "ai_generated": True,
        }
        con = _connect()
        try:
            con.execute(
                "INSERT OR REPLACE INTO vault_ai_items (id, kind, subject_id, target_id, title, payload_json, created_by, created_at) "
                "VALUES (?, 'note', ?, ?, ?, ?, ?, ?)",
                (nid, subject_id or "physics", target_id, title, json.dumps(obj, ensure_ascii=False), int(user_id), now),
            )
            con.commit()
        finally:
            con.close()
        _request_vault_sync("prep_vault_ai_note")
        return {"ok": True, "kind": k, "added": 1, "items": [obj]}

    if k == "reaction":
        subj = subject_id if subject_id in ("organic_chem", "inorganic_chem") else "organic_chem"
        label = "Organic Chemistry" if subj == "organic_chem" else "Inorganic Chemistry"
        prompt = (
            f"Generate 4 NEW high-yield NEET/JEE Named Reactions for {label} (NCERT 1st priority, JEE/NEET extras 2nd).\n"
            f"DO NOT duplicate any of these: [{skip_preview}]\n"
            'Return STRICT JSON ONLY:\n'
            '{"items":[{"name":"Reaction Name","chapter":"NCERT Chapter","latex":"LaTeX equation","reagent":"key reagent","cond":"conditions","mechanism":"1-2 sentence mechanism/product rule","trap":"optional trap","trick":"optional trick","key":true}]}'
        )
        data = _call_online_ai(prompt, sys_prompt, max_tokens=1150)
        raw_items = data.get("items") if isinstance(data.get("items"), list) else []
        saved = []
        now = time.time()
        con = _connect()
        try:
            for it in raw_items[:5]:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or "").strip()[:110]
                latex = str(it.get("latex") or "").strip()[:420]
                mech = str(it.get("mechanism") or "").strip()[:340]
                if len(name) < 4 or not latex or not mech or _norm(name) in existing_norm:
                    continue
                existing_norm.add(_norm(name))
                rid = "ai_r_" + hashlib.md5(f"{subj}|{name}|{now}".encode()).hexdigest()[:10]
                obj = {
                    "id": rid,
                    "subject_id": subj,
                    "chapter": str(it.get("chapter") or label).strip()[:60],
                    "name": name,
                    "latex": latex,
                    "reagent": str(it.get("reagent") or "").strip()[:80],
                    "cond": str(it.get("cond") or "").strip()[:80],
                    "mechanism": mech,
                    "trap": str(it.get("trap") or "").strip()[:220],
                    "trick": str(it.get("trick") or "").strip()[:220],
                    "key": bool(it.get("key", False)),
                    "source": "AI Online",
                    "ai_generated": True,
                }
                con.execute(
                    "INSERT OR REPLACE INTO vault_ai_items (id, kind, subject_id, target_id, title, payload_json, created_by, created_at) "
                    "VALUES (?, 'reaction', ?, ?, ?, ?, ?, ?)",
                    (rid, subj, subj, name, json.dumps(obj, ensure_ascii=False), int(user_id), now),
                )
                saved.append(obj)
            con.commit()
        finally:
            con.close()
        if saved:
            _request_vault_sync("prep_vault_ai_reaction")
        return {"ok": True, "kind": k, "added": len(saved), "items": saved}

    if k == "constant":
        cat_name = target_id if target_id and target_id != "All" else "Fundamental constants"
        prompt = (
            f"Generate 4 NEW high-yield NEET/JEE Constants, Conversions, Dimensions or Benchmarks in category: {cat_name}.\n"
            f"DO NOT duplicate any of these: [{skip_preview}]\n"
            'Return STRICT JSON ONLY:\n'
            '{"items":[{"name":"Constant Name","cat":"' + cat_name + '","latex":"LaTeX value with SI units","copy":"numeric value","tip":"crisp 1-line exam usage tip"}]}'
        )
        data = _call_online_ai(prompt, sys_prompt, max_tokens=950)
        raw_items = data.get("items") if isinstance(data.get("items"), list) else []
        saved = []
        now = time.time()
        con = _connect()
        try:
            for it in raw_items[:5]:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or "").strip()[:110]
                latex = str(it.get("latex") or "").strip()[:360]
                if len(name) < 4 or not latex or _norm(name) in existing_norm:
                    continue
                existing_norm.add(_norm(name))
                cid = "ai_c_" + hashlib.md5(f"{cat_name}|{name}|{now}".encode()).hexdigest()[:10]
                obj = {
                    "id": cid,
                    "cat": str(it.get("cat") or cat_name).strip()[:60],
                    "name": name,
                    "latex": latex,
                    "copy": str(it.get("copy") or "").strip()[:40],
                    "tip": str(it.get("tip") or "").strip()[:220],
                    "source": "AI Online",
                    "ai_generated": True,
                }
                con.execute(
                    "INSERT OR REPLACE INTO vault_ai_items (id, kind, subject_id, target_id, title, payload_json, created_by, created_at) "
                    "VALUES (?, 'constant', 'constants', ?, ?, ?, ?, ?)",
                    (cid, obj["cat"], name, json.dumps(obj, ensure_ascii=False), int(user_id), now),
                )
                saved.append(obj)
            con.commit()
        finally:
            con.close()
        if saved:
            _request_vault_sync("prep_vault_ai_constant")
        return {"ok": True, "kind": k, "added": len(saved), "items": saved}

    tq = str(topic_query or "").strip()[:120]
    if len(tq) < 2:
        raise ValueError("Please enter a valid NEET/JEE topic (e.g. Doppler Effect, Lac Operon, Buffer Solutions).")
    prompt = (
        f"Build a crisp, ultra-high-yield NEET/JEE revision sheet for the topic: '{tq}'.\n"
        "STRICT PRIORITY: 1st Priority = Exact Class 11/12 NCERT textbook facts & equations; 2nd Priority = High-yield exam traps & shortcuts.\n"
        'Return STRICT JSON ONLY:\n'
        '{"topic":"Clean Title","subject":"Physics|Chemistry|Botany|Zoology","ncert_summary":"2-line NCERT core summary","formulas":[{"title":"...","latex":"...","note":"..."}],"points":["point 1","point 2","point 3","point 4"],"trap":"most common exam mistake","trick":"smart memory shortcut","qa":[{"q":"...","a":"..."}]}'
    )
    data = _call_online_ai(prompt, sys_prompt, max_tokens=1200)
    return {
        "ok": True,
        "kind": "topic",
        "sheet": {
            "topic": str(data.get("topic") or tq).strip()[:120],
            "subject": str(data.get("subject") or "NEET / JEE").strip()[:40],
            "ncert_summary": str(data.get("ncert_summary") or "").strip()[:400],
            "formulas": [
                {
                    "title": str(x.get("title") or "").strip()[:100],
                    "latex": str(x.get("latex") or "").strip()[:360],
                    "note": str(x.get("note") or "").strip()[:220],
                }
                for x in (data.get("formulas") or [])[:4]
                if isinstance(x, dict) and str(x.get("latex") or "").strip()
            ],
            "points": [str(p).strip()[:280] for p in (data.get("points") or []) if str(p).strip()][:6],
            "trap": str(data.get("trap") or "").strip()[:260],
            "trick": str(data.get("trick") or "").strip()[:260],
            "qa": [
                {"q": str(x.get("q") or "").strip()[:200], "a": str(x.get("a") or "").strip()[:300]}
                for x in (data.get("qa") or [])[:3]
                if isinstance(x, dict) and str(x.get("q") or "").strip()
            ],
        },
    }

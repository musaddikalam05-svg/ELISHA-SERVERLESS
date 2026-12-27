import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

DB_PATH = str(ROOT_DIR / "quiz_bot.db")
BATCH_SIZE = 5
ARCHIVE_LOG = ROOT_DIR / "qb_audit_batches" / "dropped_archive.jsonl"
FIX_LOG = ROOT_DIR / "qb_audit_batches" / "autofix_log.jsonl"
DEEP_SCAN_PATH = ROOT_DIR / "qb_audit_batches" / "deep_scan_ids.json"
CONFIG_PATH = ROOT_DIR / "qb_audit_batches" / "audit_config.json"

SYSTEM_PROMPT = (
    "You are a strict NEET UG NCERT subject expert & answer-key auditor. "
    "Independently solve every MCQ strictly per NCERT before judging. "
    "Never blindly trust the given Key or Exp. "
    "Output ONLY valid compact JSON, no markdown fences, no commentary."
)


def load_env(path=".env"):
    env = dict(os.environ)
    p = ROOT_DIR / path
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def get_audit_mode() -> str:
    try:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            mode = str(data.get("mode") or "").strip().lower()
            if mode in {"unified", "groq_gemini_cf", "cf_gemini", "gemini_cf", "cf_only", "gemini_only", "groq_only"}:
                return mode
    except Exception:
        pass
    return "unified"


def clean(val):
    return re.sub(r"\s+", " ", str(val or "")).strip()


def is_consistent(ans, exp, opts):
    ans = clean(ans).upper()
    if ans not in {"A", "B", "C", "D"}:
        return False
    exp = clean(exp)
    if len(exp.split()) < 4:
        return False
    exp_cf = exp.casefold()
    explicit = set(re.findall(
        r"(?:correct\s+(?:answer|option|choice)\s+is|option)\s*\(?([a-d])\)?(?:\s+is\s+correct)?",
        exp_cf,
    ))
    if len(explicit) == 1 and next(iter(explicit)).upper() != ans:
        return False
    return True


def call_cloudflare(account_id, api_token, model, prompt, timeout=75):
    if not account_id or not api_token:
        raise RuntimeError("Cloudflare credentials missing")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    payload = {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 2048,
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    res = data.get("result", data)
    if isinstance(res, dict):
        if "response" in res:
            out = res["response"]
            return json.dumps(out) if isinstance(out, (dict, list)) else str(out)
        choices = res.get("choices")
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message", {})
            return str(msg.get("content") or "")
    return str(res)


# ELISHA_UNIFIED_QBAUDIT_V1
def call_groq_deep(prompt):
    from app.services.unified_ai_guard_core import call_batch_groq_deep_raw
    raw, _mdl = call_batch_groq_deep_raw(prompt)
    return raw

def _sync_qbaudit_to_shared_cache(qid, row, verdict, ans, reason):
    try:
        from app.services.unified_ai_guard_core import compute_content_hash, shared_cache_put
        opts = [str(row[4] or ''), str(row[5] or ''), str(row[6] or ''), str(row[7] or '')]
        chash = compute_content_hash(str(row[3] or ''), opts, str(ans or row[8] or ''), has_image=False)
        shared_cache_put(int(qid), chash, verdict, derived_answer=ans, confidence=0.95, reason=reason, source='qbaudit')
    except Exception:
        pass

def call_gemini(prompt):
    from app.services.gemini_ai import ask_gemini_contents, get_all_gemini_key_entries

    if not get_all_gemini_key_entries():
        raise RuntimeError("No Gemini keys configured")
    contents = [{"role": "user", "parts": [{"text": prompt}]}]
    return ask_gemini_contents(
        contents,
        system_prompt=SYSTEM_PROMPT,
        max_completion_tokens=2048,
        temperature=0.1,
        response_mime_type="application/json",
    )


def parse_json_obj(raw):
    raw = (raw or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(raw[start : end + 1])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS qb_audit_progress (
            question_id INTEGER PRIMARY KEY,
            status TEXT NOT NULL,
            old_ans TEXT,
            new_ans TEXT,
            note TEXT,
            audited_at TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn


def build_prompt(rows):
    blocks = []
    for r in rows:
        qid, sub, ch, q, oa, ob, oc, od, ans, exp = r
        blocks.append(
            f"[ID:{qid}] ({clean(sub)} | {clean(ch)})\n"
            f"Q: {clean(q)}\n"
            f"A) {clean(oa)} | B) {clean(ob)} | C) {clean(oc)} | D) {clean(od)}\n"
            f"Key: {clean(ans).upper()} | Exp: {clean(exp)[:320]}"
        )
    return (
        "Audit each NEET UG MCQ strictly per NCERT:\n"
        "1) Independently solve each question (verify facts, reactions, calculations, and statement counts).\n"
        "2) If Key AND Exp are 100% accurate AND Exp does NOT mention a wrong option letter -> put ID in 'keep'.\n"
        "3) If the question & 4 options are valid, ONLY Key or Exp is wrong (or Exp mentions wrong option letter) -> "
        "put in 'fix' with true 'ans' ('A'|'B'|'C'|'D') and crisp accurate 1-2 sentence NCERT 'exp' matching that option.\n"
        "4) Put in 'drop' ONLY if question is broken, missing Column-I/II data, numerical answer matches NO option, "
        "or 0 / multiple options are correct.\n\n"
        + "\n---\n".join(blocks)
        + '\n\nReturn JSON ONLY: {"keep":[123],"fix":{"124":{"ans":"B","exp":"Concise NCERT explanation."}},"drop":{"125":"short reason"}}'
    )


def main():
    test_mode = "--test" in sys.argv
    env = load_env()
    account_id = env.get("CLOUDFLARE_ACCOUNT_ID", "")
    api_token = env.get("CLOUDFLARE_API_TOKEN", "")
    cf_model = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    timeout = min(int(float(env.get("ELISHA_CLOUDFLARE_TIMEOUT") or 75)), 75)

    ARCHIVE_LOG.parent.mkdir(parents=True, exist_ok=True)
    conn = init_db()
    cur = conn.cursor()

    priority_ids = set()
    if DEEP_SCAN_PATH.exists():
        try:
            ds = json.loads(DEEP_SCAN_PATH.read_text(encoding="utf-8"))
            priority_ids = set(ds.get("shuffle_text_bug") or [])
        except Exception:
            pass

    already_done = {
        r[0] for r in cur.execute("SELECT question_id FROM qb_audit_progress").fetchall()
    }
    all_rows = cur.execute("""
        SELECT id, subject, chapter, question_text,
               option_a, option_b, option_c, option_d,
               correct_option, explanation
        FROM question_bank
        ORDER BY id
    """).fetchall()

    pending = [r for r in all_rows if r[0] not in already_done]
    pending.sort(key=lambda r: (0 if r[0] in priority_ids else 1, r[0]))

    if test_mode:
        pending = pending[:10]

    gem_count = 0
    try:
        from app.services.gemini_ai import get_all_gemini_key_entries
        gem_count = len(get_all_gemini_key_entries())
    except Exception:
        pass

    print(
        f"🚀 AUDIT START | Pending: {len(pending)} (Done: {len(already_done)}) | "
        f"Mode: {get_audit_mode()} | CF: {'ON' if account_id and api_token else 'OFF'} | Gemini keys: {gem_count}",
        flush=True,
    )

    stats = {"kept": 0, "fixed": 0, "dropped": 0, "skipped": 0, "groq": 0, "cf": 0, "gem": 0}
    consec_fail = 0
    cf_consec_fail = 0
    cf_muted_until = 0.0
    total_batches = (len(pending) + BATCH_SIZE - 1) // BATCH_SIZE

    for b_idx in range(total_batches):
        batch = pending[b_idx * BATCH_SIZE : (b_idx + 1) * BATCH_SIZE]
        by_id = {r[0]: r for r in batch}
        prompt = build_prompt(batch)

        mode = get_audit_mode()
        if mode == "cf_only":
            providers = ["cf"]
        elif mode == "gemini_only":
            providers = ["gem"]
        elif mode == "groq_only":
            providers = ["groq"]
        elif mode == "gemini_cf":
            providers = ["gem", "cf"]
        elif mode == "cf_gemini":
            providers = ["cf", "gem"]
        else:
            providers = ["groq", "gem", "cf"]

        if "cf" in providers and len(providers) > 1 and time.time() < cf_muted_until:
            providers = [p for p in providers if p != "cf"]

        parsed = None
        used_provider = ""

        for prov in providers:
            attempts = 2 if len(providers) > 1 else 3
            for attempt in range(attempts):
                try:
                    if prov == "groq":
                        raw = call_groq_deep(prompt)
                    elif prov == "cf":
                        raw = call_cloudflare(account_id, api_token, cf_model, prompt, timeout=timeout)
                    else:
                        raw = call_gemini(prompt)
                    parsed = parse_json_obj(raw)
                    if parsed is not None:
                        used_provider = prov
                        break
                    print(f"⚠️ Batch {b_idx+1} [{prov.upper()}]: bad JSON (try {attempt+1})", flush=True)
                except Exception as e:
                    print(f"⚠️ Batch {b_idx+1} [{prov.upper()}]: {str(e)[:120]} (try {attempt+1})", flush=True)
                    time.sleep(2 * (attempt + 1))

            if parsed is not None:
                if prov == "cf":
                    cf_consec_fail = 0
                break
            elif prov == "cf":
                cf_consec_fail += 1
                if cf_consec_fail >= 4 and "gem" in providers:
                    cf_muted_until = time.time() + 1800
                    print("🔵 Cloudflare rate/limit hit — auto-switched to Gemini for 30m!", flush=True)

        if not parsed:
            stats["skipped"] += len(batch)
            consec_fail += 1
            print(f"⏭️ Batch {b_idx+1}/{total_batches} skipped (will retry)", flush=True)
            if consec_fail >= 5:
                print("🛑 5 consecutive batches failed across all engines. Stopping cleanly.", flush=True)
                break
            continue

        consec_fail = 0
        stats[used_provider] += 1

        keep_set = set()
        for x in (parsed.get("keep") or []):
            try:
                keep_set.add(int(x))
            except Exception:
                pass

        fixes = parsed.get("fix") if isinstance(parsed.get("fix"), dict) else {}
        drops = parsed.get("drop") if isinstance(parsed.get("drop"), dict) else {}
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        for qid, row in by_id.items():
            old_ans = clean(row[8]).upper()
            opts = {"A": row[4], "B": row[5], "C": row[6], "D": row[7]}
            fix_entry = fixes.get(str(qid)) or fixes.get(qid)
            drop_reason = drops.get(str(qid)) or drops.get(qid)

            if isinstance(fix_entry, dict):
                new_ans = clean(fix_entry.get("ans")).upper()
                new_exp = clean(fix_entry.get("exp"))
                if is_consistent(new_ans, new_exp, opts):
                    cur.execute(
                        "UPDATE question_bank SET correct_option = ?, explanation = ? WHERE id = ?",
                        (new_ans, new_exp, qid),
                    )
                    cur.execute(
                        "INSERT OR REPLACE INTO qb_audit_progress VALUES (?, 'fixed', ?, ?, ?, ?)",
                        (qid, old_ans, new_ans, f"autofixed:{used_provider}", now),
                    )
                    with FIX_LOG.open("a", encoding="utf-8") as f:
                        f.write(json.dumps({
                            "id": qid, "via": used_provider,
                            "old_ans": old_ans, "new_ans": new_ans, "new_exp": new_exp
                        }, ensure_ascii=False) + "\n")
                    _sync_qbaudit_to_shared_cache(qid, row, "ok", new_ans, f"autofixed:{used_provider}")
                    stats["fixed"] += 1
                    continue

            if drop_reason:
                with ARCHIVE_LOG.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({
                        "id": qid, "via": used_provider, "subject": row[1], "chapter": row[2],
                        "q": row[3], "A": row[4], "B": row[5], "C": row[6], "D": row[7],
                        "ans": old_ans, "exp": row[9], "reason": str(drop_reason),
                    }, ensure_ascii=False) + "\n")
                cur.execute("DELETE FROM question_bank WHERE id = ?", (qid,))
                cur.execute(
                    "INSERT OR REPLACE INTO qb_audit_progress VALUES (?, 'dropped', ?, '', ?, ?)",
                    (qid, old_ans, f"{used_provider}:{str(drop_reason)[:180]}", now),
                )
                _sync_qbaudit_to_shared_cache(qid, row, "rejected", None, str(drop_reason or "dropped"))
                stats["dropped"] += 1
                continue

            if qid in keep_set:
                cur.execute(
                    "INSERT OR REPLACE INTO qb_audit_progress VALUES (?, 'kept', ?, ?, ?, ?)",
                    (qid, old_ans, old_ans, f"verified:{used_provider}", now),
                )
                _sync_qbaudit_to_shared_cache(qid, row, "ok", old_ans, f"kept:{used_provider}")
                stats["kept"] += 1
            else:
                stats["skipped"] += 1

        conn.commit()
        tag = "CF" if used_provider == "cf" else "Gemini"
        print(
            f"✅ Batch {b_idx+1}/{total_batches} [{tag}] | "
            f"Kept:{stats['kept']} Fixed:{stats['fixed']} Drop:{stats['dropped']} | CF:{stats['cf']} Gem:{stats['gem']}",
            flush=True,
        )
        time.sleep(0.8)

    conn.close()
    print("🏁 Done!", stats, flush=True)


if __name__ == "__main__":
    main()

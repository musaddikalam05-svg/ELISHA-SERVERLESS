# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v61.0 — Upgraded 2-Channel Help & Support Engine.

Architecture:
1. Channel 1 — ELISHA Personal AI Assistant (`v61_ai_messages`):
   - Warm, helpful personal-assistant personality with full knowledge of ELISHA Academy (Prep Vault,
     Practice Pass, NTA CBT Mock Tests, Notification Hub, Library/Store, Zero-UTR AutoPay, Profile).
   - Strict Bilingual Support (`en` English & `hinglish` Hinglish).
   - NEVER auto-spams Owner or posts inside Owner Desk threads! When an issue genuinely needs the
     Owner (payment deduction, account lock, app bug), it sets `suggest_owner_desk=True` so the UI
     guides the member to the structured Contact Owner intake form.
2. Channel 2 — Direct Owner Ticket Desk (`v24_support_tickets` + `v24_support_messages`):
   - 100% separate from AI chat — bot NEVER replies inside Owner Desk tickets!
   - Mandatory Structured Pre-Contact Intake Gate: requires Category, Subject (>=6 chars),
     Reference/UTR (mandatory for Payment/Pass), and Detailed Description (>=20 chars).
   - Built-in Anti-Spam Guard: blocks trivial greetings ("hi", "hii", "hello", "help", "test"),
     enforces max 1 active Owner ticket per member, 30s follow-up cooldown, and max 3 consecutive
     follow-ups while waiting for Owner reply.
"""
from __future__ import annotations

from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
import urllib.request
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db
from app.services.miniapp_autopay_v24 import notify_owner_telegram

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

VALID_CATEGORIES = (
    "Payment / Scholar Pass",
    "Practice / Mock Test",
    "ELISHA Prep Vault",
    "PDF / Library",
    "Account / Login",
    "Bug Report",
    "Other",
)

OWNER_SUGGEST_KEYWORDS = (
    "deducted", "debited", "kat gaye", "kat gaya", "paise kat", "refund", "failed payment",
    "not unlocked", "still locked", "pass nahi mila", "pass not active", "utr", "double charge",
    "scam", "fraud", "500 error", "app crash", "broken", "account blocked", "account locked",
    "banned", "cannot login", "login nahi ho raha", "owner", "musaddik", "admin se baat",
)

TRIVIAL_SPAM_SET = {
    "hi", "hii", "hiii", "hiiii", "hey", "heyy", "hello", "helo", "namaste", "salam",
    "help", "help me", "plz", "please", "please help", "bro", "bhai", "sir", "owner",
    "test", "testing", "check", "ok", "okay", "hmm", "hi sir", "hello sir", "hi bro",
    "hii sir", "hello owner", "hi owner", "urgent", "problem", "issue",
}


def _now_ist() -> datetime:
    return datetime.now(IST)


def _now_iso() -> str:
    return _now_ist().strftime("%Y-%m-%d %H:%M:%S")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _esc_html(s: Any) -> str:
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _norm_lang(lang: Any) -> str:
    return "en" if str(lang or "").strip().lower() in ("en", "english") else "hinglish"


def _request_vault_sync(reason: str = "support_v61") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def ensure_support_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v24_support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                user_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                platform TEXT DEFAULT 'telegram',
                category TEXT DEFAULT 'General',
                status TEXT DEFAULT 'ai_open',
                priority TEXT DEFAULT 'NORMAL',
                ai_summary TEXT DEFAULT '',
                escalated_to_owner INTEGER DEFAULT 0,
                owner_notified_at TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v24_support_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER NOT NULL,
                sender TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v61_ai_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                sender TEXT NOT NULL,
                category TEXT DEFAULT 'General',
                lang TEXT DEFAULT 'hinglish',
                message TEXT NOT NULL,
                suggest_owner INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v24_sup_user ON v24_support_tickets(user_id, status);
            CREATE INDEX IF NOT EXISTS idx_v24_sup_msg ON v24_support_messages(ticket_id, id);
            CREATE INDEX IF NOT EXISTS idx_v61_ai_user ON v61_ai_messages(user_id, id);
        """)
        # Safe additive column migrations for structured Owner Desk tickets
        existing_cols = {
            str(r[1]).lower()
            for r in con.execute("PRAGMA table_info(v24_support_tickets)").fetchall()
        }
        migrations = (
            ("channel", "TEXT DEFAULT 'legacy'"),
            ("subject", "TEXT DEFAULT ''"),
            ("reference_info", "TEXT DEFAULT ''"),
            ("contact_info", "TEXT DEFAULT ''"),
            ("lang", "TEXT DEFAULT 'hinglish'"),
            ("details_verified", "INTEGER DEFAULT 0"),
        )
        for col, ddl in migrations:
            if col not in existing_cols:
                try:
                    con.execute(f"ALTER TABLE v24_support_tickets ADD COLUMN {col} {ddl}")
                except Exception:
                    pass
        if own:
            con.commit()
    finally:
        if own:
            con.close()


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
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and v:
                    merged[k] = v
        except Exception:
            pass
    for k, v in os.environ.items():
        if v and (k not in merged or not merged[k]):
            merged[k] = v

    pools: dict[str, list[str]] = {"groq": [], "gemini": [], "openai": [], "openrouter": [], "cerebras": [], "deepseek": []}
    seen: set[str] = set()

    def _add(p: str, raw_val: str) -> None:
        for s in re.split(r"[\s,;]+", raw_val):
            s = s.strip()
            if len(s) >= 14 and s not in seen:
                seen.add(s)
                pools[p].append(s)

    for k, v in sorted(merged.items()):
        ku = k.upper()
        if any(bad in ku for bad in ("BOT_TOKEN", "OWNER", "WEBHOOK", "SECRET", "UPI", "PAY")):
            continue
        if "GROQ" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("groq", v)
        elif ("GEMINI" in ku or "GOOGLE_API" in ku) and ("KEY" in ku or "TOKEN" in ku):
            _add("gemini", v)
        elif "OPENROUTER" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openrouter", v)
        elif "OPENAI" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("openai", v)
        elif "CEREBRAS" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("cerebras", v)
        elif "DEEPSEEK" in ku and ("KEY" in ku or "TOKEN" in ku):
            _add("deepseek", v)
    return pools


def _support_system_prompt(lang: str, user_name: str = "Scholar") -> str:
    lang_rule = (
        "LANGUAGE RULE: Reply strictly in clear, warm, natural ENGLISH (Indian English). Do NOT use Hindi/Hinglish words."
        if lang == "en"
        else "LANGUAGE RULE: Reply strictly in warm, friendly, natural HINGLISH (Roman Hindi + everyday English words). Use feminine personal-assistant grammar for ELISHA (e.g., 'main help kar sakti hoon', 'bata rahi hoon', never 'karunga'). Respectful 'Aap' tone."
    )
    return (
        f"You are ELISHA, the dedicated personal study & academy assistant for ✨ELISHA ACADEMY (NEET UG & JEE Prep Platform). "
        f"You are speaking with {user_name}.\n\n"
        "PERSONALITY:\n"
        "- Warm, sharp, calm, genuinely helpful — like a real personal concierge/assistant, NEVER a robotic ticket script.\n"
        "- Give concise, step-by-step, actionable answers (2–5 crisp lines or short bullets). Use **bold** sparingly for UI button names.\n"
        "- Never invent fake prices, fake URLs, or claim you modified someone's database/account.\n"
        f"- {lang_rule}\n\n"
        "COMPLETE LIVE PLATFORM KNOWLEDGE (✨ELISHA ACADEMY):\n"
        "- **ELISHA Prep Vault (Vault Tab — NEW):** 7-in-1 Class 11 & 12 NCERT Revision Suite with 477+ KaTeX Formulas (87 chapters), High-Yield Notes, 3D SRS Flashcards (Again/Good/Easy), 10 Log & Reference Tables (Log, Antilog, Trig, Powers, Calculus, Electrochem E°, pKa/Indicators, Solubility/Flame, Handy Values, SI/Greek), 80 Constants & Units, 80 Named Reactions, 118-Element 5-Mode Periodic Table, and Dark Cinema Presentation Mode.\n"
        "- **Practice Tab:** NEET & JEE track switcher, Chapter-wise MCQ picker, Custom Mix, Advanced Practice, Saved Questions & Resume Practice. Some subjects are Free (e.g., Botany) and Pass-gated subjects unlock with **Scholar Pass**.\n"
        "- **Tests Tab (NTA CBT):** Real NTA Computer-Based Test simulator (180 Qs, 720 marks, +4 / -1), View Syllabus, live timer, instant scorecard & question-by-question analysis.\n"
        "- **Notification Bell (Top-Right):** Upcoming Batch Test Schedule (Yakeen/Abhiyaan/NRTS), Alerts, Isolated Single-Test Syllabus viewer, and What's New.\n"
        "- **Store & Library:** Free PDFs use 'Save to Library', paid PDFs use Cart/Buy. Saved PDFs open inside Library with the Glass Watermark Reader.\n"
        "- **Payments & Scholar Pass:** Zero-UTR Automatic UPI QR & Telegram Stars unlock instantly (within ~15 seconds of payment). If money was deducted and item stays locked even after closing & reopening the Mini App, guide them to the **Contact Owner** tab with their Order ID / 12-digit UTR & amount.\n"
        "- **Profile & Web Login:** Change Profile Picture (DP), switch 5 themes (Dark, Light, Midnight, AMOLED, Paper), link Gmail for Website login, and tap the top-right Expand icon for Full Screen.\n\n"
        "OWNER HANDOFF RULE:\n"
        "- You CANNOT directly message the Owner yourself (Owner Desk is a separate tab so Owner never gets spammed).\n"
        "- Set `suggest_owner_desk: true` ONLY when the member truly needs human Owner intervention (money deducted / payment not unlocked, account locked / recovery, reproducible app bug, or explicit request to contact Owner). Otherwise `suggest_owner_desk: false`.\n\n"
        "RETURN ONLY VALID JSON:\n"
        '{"reply": "warm concise helpful answer", "suggest_owner_desk": false, "suggested_category": "Payment / Scholar Pass|Practice / Mock Test|ELISHA Prep Vault|PDF / Library|Account / Login|Bug Report|Other"}'
    )


def _extract_json(raw: str) -> dict[str, Any] | None:
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw or "").strip(), flags=re.I)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict) and obj.get("reply"):
            return obj
    except Exception:
        pass
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            obj = json.loads(s[i : j + 1])
            if isinstance(obj, dict) and obj.get("reply"):
                return obj
        except Exception:
            pass
    return None


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 16) -> dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _smart_fallback_assistant(user_msg: str, category: str, lang: str, user_name: str = "Scholar") -> dict[str, Any]:
    """Warm, context-aware bilingual personal-assistant fallback when external LLM keys are busy/offline."""
    low = user_msg.strip().lower()
    is_en = (lang == "en")
    fname = (user_name or "Scholar").split()[0]

    # 1. Warm greetings
    if re.fullmatch(r"(hi+|hey+|hello+|helo+|namaste|hlo+|good\s*(morning|afternoon|evening)|salam|yo+)[!.\s]*", low):
        if is_en:
            return {
                "reply": f"Hi {fname}! I'm **ELISHA**, your personal study assistant.\n\nTell me what you need help with — **Prep Vault**, **Practice / Scholar Pass**, **Mock Tests**, **PDF Library**, or **Payments** — and I'll guide you right away.",
                "suggest_owner_desk": False,
                "suggested_category": "Other",
            }
        return {
            "reply": f"Hii {fname}! Main **ELISHA** hoon, aapki personal study assistant.\n\nBataiye aaj kis cheez mein help chahiye — **Prep Vault**, **Practice / Scholar Pass**, **Mock Tests**, **PDF Library**, ya **Payment**? Main turant guide kar dungi.",
            "suggest_owner_desk": False,
            "suggested_category": "Other",
        }

    # 2. Payment deducted / refund / still locked
    if any(k in low for k in ("deduct", "debit", "kat gay", "paise kat", "refund", "utr", "still locked", "pass nahi", "not unlock", "payment fail")):
        if is_en:
            return {
                "reply": "I understand how stressful a payment issue can be. First, please **close and reopen** the Mini App once — Auto-Unlock usually activates within 15 seconds.\n\nIf it is still locked, switch to the **Contact Owner** tab above and submit your **Order ID / 12-digit UTR & amount** so Musaddik (Owner) can verify and unlock it on priority.",
                "suggest_owner_desk": True,
                "suggested_category": "Payment / Scholar Pass",
            }
        return {
            "reply": "Main samajh sakti hoon, payment atakna tension deta hai. Pehle ek baar Mini App **close karke reopen** kar lijiye — Zero-UTR Auto-Unlock usually 15 seconds mein activate ho jata hai.\n\nAgar phir bhi unlock nahi hua, toh upar **Contact Owner** tab mein apna **Order ID / 12-digit UTR aur amount** fill karke request bhej dijiye — Owner priority par check karke unlock kar denge.",
            "suggest_owner_desk": True,
            "suggested_category": "Payment / Scholar Pass",
        }

    # 3. Prep Vault / Formulas / Flashcards / Periodic Table / Log Tables
    if any(k in low for k in ("vault", "formula", "flashcard", "periodic", "log table", "antilog", "reaction", "constant", "present")):
        if is_en:
            return {
                "reply": "Open the **Vault** tab (marked **NEW**) to access **ELISHA Prep Vault**:\n• **477+ KaTeX Formulas** across all 87 Class 11–12 NCERT chapters\n• **3D SRS Flashcards** (tap **Play** on any subject or **Start session**)\n• **10 Reference Tables** (Log, Antilog, Trig, Calculus, E°, pKa) & **118-Element Periodic Table**\n• Tap **Present this chapter** inside any chapter for Dark Cinema Revision Mode.",
                "suggest_owner_desk": False,
                "suggested_category": "ELISHA Prep Vault",
            }
        return {
            "reply": "**Vault** tab (**NEW** badge) khol kar aap **ELISHA Prep Vault** use kar sakte hain:\n• **477+ KaTeX Formulas** (Class 11–12 NCERT ke sabhi 87 chapters)\n• **3D SRS Flashcards** (kisi bhi subject par **Play** ya upar **Start session** tap karein)\n• **10 Reference Tables** (Log, Antilog, Trig, Calculus, E°, pKa) aur **118 Elements Periodic Table**\n• Kisi bhi chapter mein **Present this chapter** se Dark Cinema Revision Mode chala sakte hain.",
            "suggest_owner_desk": False,
            "suggested_category": "ELISHA Prep Vault",
        }

    # 4. Practice Pass / Locked subjects
    if any(k in low for k in ("practice", "pass", "locked", "botany", "physics", "chemistry", "zoology", "custom mix", "upgrade", "price", "plan")):
        if is_en:
            return {
                "reply": "In the **Practice** tab, Free subjects open directly while **PASS ONLY** subjects (and Advanced Practice / full Custom Mix) unlock with **Scholar Pass**.\n\nTap the **Pass** button in the top bar to see current plans — payment via UPI QR or Telegram Stars unlocks all subjects automatically.",
                "suggest_owner_desk": False,
                "suggested_category": "Payment / Scholar Pass",
            }
        return {
            "reply": "**Practice** tab mein Free subjects seedha khulte hain, aur **PASS ONLY** subjects (jaise Physics, Chemistry, Zoology, Advanced Practice) **Scholar Pass** se unlock hote hain.\n\nTop bar mein **Pass** button par tap karke plans dekh sakte hain — UPI QR ya Telegram Stars se turant auto-unlock ho jata hai.",
            "suggest_owner_desk": False,
            "suggested_category": "Payment / Scholar Pass",
        }

    # 5. Mock Test / CBT / Syllabus / Schedule
    if any(k in low for k in ("mock", "cbt", "test", "syllabus", "schedule", "upcoming", "timer", "score")):
        if is_en:
            return {
                "reply": "For exams and test schedules:\n• Open **Tests** tab for full **NTA CBT Mock Tests** (180 Qs, +4 / −1, live timer & detailed analysis).\n• Tap the **Bell icon** in the top-right bar to see **Upcoming Batch Tests** and click **View Syllabus** on any test for its dedicated chapter breakdown.",
                "suggest_owner_desk": False,
                "suggested_category": "Practice / Mock Test",
            }
        return {
            "reply": "Tests aur Syllabus ke liye:\n• **Tests** tab mein real **NTA CBT Mock Tests** (180 Qs, +4 / −1, timer & full analysis) milte hain.\n• Top-right **Bell icon** par click karke **Upcoming Batch Tests** aur kisi bhi test ka alag se **View Syllabus** dekh sakte hain.",
            "suggest_owner_desk": False,
            "suggested_category": "Practice / Mock Test",
        }

    # 6. PDF / Store / Library
    if any(k in low for k in ("pdf", "book", "store", "library", "download", "note", "reader")):
        if is_en:
            return {
                "reply": "In the **Store** tab, tap **Save to Library** on free PDFs or unlock paid booklets via checkout. Every saved PDF appears in your **Library** tab and opens smoothly in the built-in Glass Reader.",
                "suggest_owner_desk": False,
                "suggested_category": "PDF / Library",
            }
        return {
            "reply": "**Store** tab mein free PDFs par **Save to Library** tap karein aur paid PDFs unlock hote hi aapki **Library** tab mein aa jate hain, jahan built-in Glass Reader mein smoothly open hote hain.",
            "suggest_owner_desk": False,
            "suggested_category": "PDF / Library",
        }

    # 7. Bug / Account / Direct Owner request
    if any(k in low for k in ("owner", "musaddik", "bug", "error", "crash", "not working", "kaam nahi", "nahi chal", "account", "login", "gmail", "password")):
        if is_en:
            return {
                "reply": "If you are facing a technical bug, login issue, or need to reach the Owner directly, please switch to the **Contact Owner** tab above and submit a quick structured request with exact details so Musaddik can look into it right away.",
                "suggest_owner_desk": True,
                "suggested_category": "Bug Report" if any(w in low for w in ("bug", "error", "crash")) else "Account / Login",
            }
        return {
            "reply": "Agar koi technical bug, login problem, ya direct Owner help chahiye, toh upar **Contact Owner** tab khol kar short details (topic + issue description) submit kar dijiye — Musaddik (Owner) directly aapke ticket par reply karenge.",
            "suggest_owner_desk": True,
            "suggested_category": "Bug Report" if any(w in low for w in ("bug", "error", "crash")) else "Account / Login",
        }

    # Default warm assistant prompt
    if is_en:
        return {
            "reply": f"I'm here to help, {fname}! Could you share a quick line about what you're looking for (e.g., **Prep Vault**, **Practice Pass**, **Mock Tests**, **PDF Library**, or **Account**)? If it needs the Owner personally, you can also submit a structured request in the **Contact Owner** tab.",
            "suggest_owner_desk": False,
            "suggested_category": category if category in VALID_CATEGORIES else "Other",
        }
    return {
        "reply": f"Ji {fname}, bataiye kya help chahiye? Aap **Prep Vault**, **Practice / Scholar Pass**, **Mock Tests**, **PDF Library**, ya **Account** ke baare mein kuch bhi pooch sakte hain. Agar baat Owner tak bhejni ho toh upar **Contact Owner** tab se details submit kar sakte hain.",
        "suggest_owner_desk": False,
        "suggested_category": category if category in VALID_CATEGORIES else "Other",
    }


def _call_ai_personal_assistant(
    history: list[dict[str, str]],
    category: str,
    latest_msg: str,
    lang: str,
    user_name: str,
) -> dict[str, Any]:
    keys = _load_ai_keys()
    sys_prompt = _support_system_prompt(lang, user_name=user_name)
    msgs = [{"role": "system", "content": sys_prompt}]
    for h in history[-8:]:
        role = "user" if h["sender"] == "user" else "assistant"
        msgs.append({"role": role, "content": str(h["message"] or "")[:700]})
    if not msgs or msgs[-1]["role"] != "user":
        msgs.append({"role": "user", "content": f"[Topic: {category}] {latest_msg}"})

    # 1. Groq (ultra-fast)
    for k in keys.get("groq", [])[:3]:
        for model in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
            try:
                res = _http_post_json(
                    "https://api.groq.com/openai/v1/chat/completions",
                    {"model": model, "messages": msgs, "temperature": 0.4, "max_tokens": 360, "response_format": {"type": "json_object"}},
                    {"Authorization": f"Bearer {k}", "Content-Type": "application/json"},
                    timeout=14,
                )
                txt = res["choices"][0]["message"]["content"]
                parsed = _extract_json(txt)
                if parsed:
                    return parsed
            except Exception:
                continue

    # 2. Gemini
    for k in keys.get("gemini", [])[:3]:
        try:
            convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in msgs[1:])
            res = _http_post_json(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={k}",
                {
                    "systemInstruction": {"parts": [{"text": sys_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": convo}]}],
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": 360},
                },
                {"Content-Type": "application/json"},
                timeout=14,
            )
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            parsed = _extract_json(txt)
            if parsed:
                return parsed
        except Exception:
            continue

    # 3. OpenRouter / OpenAI
    for prov, url, mdl in (
        ("openrouter", "https://openrouter.ai/api/v1/chat/completions", "google/gemini-2.0-flash-001"),
        ("openai", "https://api.openai.com/v1/chat/completions", "gpt-4o-mini"),
    ):
        for k in keys.get(prov, [])[:2]:
            try:
                res = _http_post_json(
                    url,
                    {"model": mdl, "messages": msgs, "temperature": 0.4, "max_tokens": 360},
                    {"Authorization": f"Bearer {k}", "Content-Type": "application/json"},
                    timeout=14,
                )
                txt = res["choices"][0]["message"]["content"]
                parsed = _extract_json(txt)
                if parsed:
                    return parsed
            except Exception:
                continue

    return _smart_fallback_assistant(latest_msg, category, lang, user_name=user_name)


def _send_structured_owner_alert(ticket: dict[str, Any], description: str) -> bool:
    prio = str(ticket.get("priority") or "NORMAL").upper()
    badge = "🔴 URGENT" if prio == "URGENT" else ("🟠 HIGH" if prio == "HIGH" else "🔵 NORMAL")
    uname = f" (@{ticket['username']})" if ticket.get("username") else ""
    ref_line = f"🔖 <b>Ref / UTR:</b> <code>{_esc_html(ticket.get('reference_info'))}</code>\n" if ticket.get("reference_info") else ""
    contact_line = f"📬 <b>Contact:</b> {_esc_html(ticket.get('contact_info'))}\n" if ticket.get("contact_info") else ""
    msg = (
        f"📩 <b>NEW OWNER SUPPORT TICKET ({badge})</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎫 <b>Ticket:</b> <code>#{ticket['id']}</code> · {_esc_html(ticket.get('category') or 'General')}\n"
        f"👤 <b>Member:</b> {_esc_html(ticket.get('user_name') or 'Scholar')}{_esc_html(uname)}\n"
        f"🆔 <b>User ID:</b> <code>{ticket['user_id']}</code> ({_esc_html(ticket.get('platform', 'telegram')).upper()})\n"
        f"📌 <b>Subject:</b> {_esc_html(ticket.get('subject') or 'Support Request')}\n"
        f"{ref_line}"
        f"{contact_line}"
        f"💬 <b>Details:</b>\n<blockquote>{_esc_html(description[:900])}</blockquote>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👉 Reply directly in <b>Owner Studio → Support Inbox</b>."
    )
    return notify_owner_telegram(msg)


def _notify_member_owner_replied(ticket: dict[str, Any], reply_text: str, resolved: bool) -> None:
    """Optionally ping Telegram member when Owner replies to their direct ticket (best-effort, non-blocking)."""
    try:
        uid = int(ticket.get("user_id") or 0)
        if uid <= 0 or uid >= 900_000_000_000:
            return
        bot_token = ""
        env_p = _repo_root() / ".env"
        if env_p.is_file():
            for raw in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if raw.strip().startswith("BOT_TOKEN="):
                    bot_token = raw.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        if not bot_token:
            bot_token = os.environ.get("BOT_TOKEN", "").strip()
        if not bot_token:
            return
        status_note = "\n\n✅ <i>Your support ticket has been marked as Resolved.</i>" if resolved else ""
        body_txt = (
            f"👑 <b>Owner Reply — Ticket #{ticket['id']}</b>\n"
            f"📌 <b>{_esc_html(ticket.get('subject') or ticket.get('category') or 'Support')}</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"{_esc_html(reply_text[:900])}{status_note}\n\n"
            f"<i>Open ✨ELISHA ACADEMY → Help &amp; Support → Contact Owner to view or reply.</i>"
        )
        _http_post_json(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            {"chat_id": uid, "text": body_txt, "parse_mode": "HTML"},
            {"Content-Type": "application/json"},
            timeout=8,
        )
    except Exception:
        pass


# ==============================================================================
# CHANNEL 1 & CHANNEL 2 UNIFIED SESSION API (v61)
# ==============================================================================
def get_support_hub_state(user: dict[str, Any]) -> dict[str, Any]:
    """Return completely isolated AI Assistant chat + Owner Direct Desk tickets."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    con = db._connect_app()
    try:
        ensure_support_tables(con)
        ai_msgs = [
            dict(r)
            for r in con.execute(
                "SELECT id, sender, category, lang, message, suggest_owner, created_at "
                "FROM v61_ai_messages WHERE user_id=? ORDER BY id ASC LIMIT 60",
                (uid,),
            ).fetchall()
        ]
        # Active Owner Desk ticket (strictly channel='owner_desk' OR escalated_to_owner=1)
        active_row = con.execute(
            """
            SELECT * FROM v24_support_tickets
            WHERE user_id=? AND (channel='owner_desk' OR escalated_to_owner=1) AND status != 'resolved'
            ORDER BY id DESC LIMIT 1
            """,
            (uid,),
        ).fetchone()
        active_ticket = dict(active_row) if active_row else None
        owner_msgs: list[dict[str, Any]] = []
        consecutive_user = 0
        if active_ticket:
            owner_msgs = [
                dict(r)
                for r in con.execute(
                    "SELECT id, ticket_id, sender, message, created_at FROM v24_support_messages "
                    "WHERE ticket_id=? AND sender != 'ai' ORDER BY id ASC LIMIT 80",
                    (active_ticket["id"],),
                ).fetchall()
            ]
            for m in reversed(owner_msgs):
                if m["sender"] == "owner":
                    break
                if m["sender"] == "user":
                    consecutive_user += 1

        past_rows = con.execute(
            """
            SELECT id, category, subject, priority, status, reference_info, created_at, updated_at
            FROM v24_support_tickets
            WHERE user_id=? AND (channel='owner_desk' OR escalated_to_owner=1) AND status='resolved'
            ORDER BY id DESC LIMIT 8
            """,
            (uid,),
        ).fetchall()
        past_tickets = [dict(r) for r in past_rows]

        return {
            "ok": True,
            "user_name": str(user.get("first_name") or "Scholar"),
            "default_contact": (
                f"@{user['username']}" if user.get("username")
                else str(user.get("email") or user.get("linked_email") or "")
            ),
            "ai_messages": ai_msgs,
            "owner_ticket": active_ticket,
            "owner_messages": owner_msgs,
            "owner_waiting_count": consecutive_user,
            "past_tickets": past_tickets,
        }
    finally:
        con.close()


def send_ai_assistant_message(
    user: dict[str, Any],
    *,
    message: str,
    category: str = "General",
    lang: str = "hinglish",
) -> dict[str, Any]:
    """Channel 1 ONLY: Chat with ELISHA Personal AI Assistant (NEVER creates or spams an Owner ticket!)."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    txt = str(message or "").strip()
    if not txt:
        raise ValueError("Please type a message.")
    if len(txt) > 1200:
        txt = txt[:1200]
    cat = str(category or "General").strip()[:40] or "General"
    lng = _norm_lang(lang)
    uname = str(user.get("first_name") or "Scholar")
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_support_tables(con)
        con.execute(
            "INSERT INTO v61_ai_messages (user_id, sender, category, lang, message, suggest_owner, created_at) "
            "VALUES (?, 'user', ?, ?, ?, 0, ?)",
            (uid, cat, lng, txt, now),
        )
        con.commit()
        history = [
            dict(r)
            for r in con.execute(
                "SELECT sender, message FROM v61_ai_messages WHERE user_id=? ORDER BY id DESC LIMIT 10",
                (uid,),
            ).fetchall()
        ]
        history.reverse()
    finally:
        con.close()

    ai_out = _call_ai_personal_assistant(history, cat, txt, lng, uname)
    reply_txt = str(ai_out.get("reply") or "").strip()
    if not reply_txt:
        reply_txt = _smart_fallback_assistant(txt, cat, lng, uname)["reply"]
    suggest_owner = bool(ai_out.get("suggest_owner_desk")) or any(k in txt.lower() for k in OWNER_SUGGEST_KEYWORDS)
    suggested_cat = str(ai_out.get("suggested_category") or cat)
    if suggested_cat not in VALID_CATEGORIES:
        suggested_cat = "Payment / Scholar Pass" if any(k in txt.lower() for k in ("pay", "upi", "utr", "pass", "refund")) else "Other"

    con = db._connect_app()
    try:
        ensure_support_tables(con)
        con.execute(
            "INSERT INTO v61_ai_messages (user_id, sender, category, lang, message, suggest_owner, created_at) "
            "VALUES (?, 'ai', ?, ?, ?, ?, ?)",
            (uid, suggested_cat, lng, reply_txt[:1800], 1 if suggest_owner else 0, _now_iso()),
        )
        con.commit()
    finally:
        con.close()

    state = get_support_hub_state(user)
    state["suggest_owner_desk"] = suggest_owner
    state["suggested_category"] = suggested_cat
    return state


def clear_ai_assistant_chat(user: dict[str, Any]) -> dict[str, Any]:
    uid = int(user.get("user_id") or user.get("id") or 0)
    con = db._connect_app()
    try:
        ensure_support_tables(con)
        con.execute("DELETE FROM v61_ai_messages WHERE user_id=?", (uid,))
        con.commit()
    finally:
        con.close()
    return get_support_hub_state(user)


# ==============================================================================
# CHANNEL 2: STRUCTURED OWNER DIRECT DESK (PRE-CONTACT VALIDATION + ANTI-SPAM!)
# ==============================================================================
def _validate_non_spam_text(raw: str, min_len: int, field_label: str, lang: str) -> str:
    txt = re.sub(r"\s+", " ", str(raw or "").strip())
    low = re.sub(r"[^a-z0-9\s]", "", txt.lower()).strip()
    is_en = (lang == "en")
    if len(txt) < min_len:
        msg = (
            f"{field_label} must be at least {min_len} characters so the Owner can understand your issue."
            if is_en
            else f"{field_label} kam se kam {min_len} characters ka likhein taaki Owner aapka issue samajh sakein."
        )
        raise ValueError(msg)
    if low in TRIVIAL_SPAM_SET or len(set(low.replace(" ", ""))) <= 2:
        msg = (
            f"Please enter real issue details in {field_label} instead of greetings like 'Hi' or 'Help'."
            if is_en
            else f"Please '{txt[:20]}' jaise greeting ki jagah apna asli issue {field_label} mein likhein."
        )
        raise ValueError(msg)
    return txt


def create_structured_owner_ticket(
    user: dict[str, Any],
    *,
    category: str,
    subject: str,
    description: str,
    priority: str = "NORMAL",
    reference_info: str = "",
    contact_info: str = "",
    lang: str = "hinglish",
) -> dict[str, Any]:
    """Create a verified, structured Owner Desk ticket (strictly blocks spam & duplicate tickets!)."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    lng = _norm_lang(lang)
    is_en = (lng == "en")

    cat = str(category or "").strip()
    if cat not in VALID_CATEGORIES:
        cat = "Other"

    prio = str(priority or "NORMAL").strip().upper()
    if prio not in ("NORMAL", "HIGH", "URGENT"):
        prio = "NORMAL"

    clean_sub = _validate_non_spam_text(subject, 6, "Subject", lng)[:120]
    clean_desc = _validate_non_spam_text(description, 20, "Issue Details", lng)[:1500]
    clean_ref = re.sub(r"\s+", " ", str(reference_info or "").strip())[:140]
    clean_contact = re.sub(r"\s+", " ", str(contact_info or "").strip())[:100]

    # Mandatory reference / UTR check for Payment / Scholar Pass!
    if cat == "Payment / Scholar Pass" and len(clean_ref) < 4:
        raise ValueError(
            "For Payment / Pass issues, please enter your Order ID, 12-digit UTR, or paid amount in the Reference field."
            if is_en
            else "Payment / Pass issue ke liye Reference field mein Order ID, 12-digit UTR, ya paid amount zaroor likhein."
        )

    platform = "web" if user.get("is_web_user") or uid >= 900_000_000_000 else "telegram"
    now = _now_iso()

    con = db._connect_app()
    try:
        ensure_support_tables(con)
        existing = con.execute(
            """
            SELECT id FROM v24_support_tickets
            WHERE user_id=? AND (channel='owner_desk' OR escalated_to_owner=1) AND status != 'resolved'
            ORDER BY id DESC LIMIT 1
            """,
            (uid,),
        ).fetchone()
        if existing:
            raise ValueError(
                f"You already have an open Owner Ticket (#{existing['id']}). Please continue inside that ticket."
                if is_en
                else f"Aapka ek Owner Ticket (#{existing['id']}) pehle se open hai. Please usi ticket mein continue karein."
            )

        summary = f"[{cat}] {clean_sub}" + (f" · Ref: {clean_ref}" if clean_ref else "")
        cur = con.execute(
            """
            INSERT INTO v24_support_tickets (
                user_id, user_name, username, platform, category,
                status, priority, ai_summary, escalated_to_owner, owner_notified_at,
                created_at, updated_at, channel, subject, reference_info, contact_info, lang, details_verified
            ) VALUES (?, ?, ?, ?, ?, 'escalated', ?, ?, 1, ?, ?, ?, 'owner_desk', ?, ?, ?, ?, 1)
            """,
            (
                uid,
                str(user.get("first_name") or "Scholar")[:60],
                str(user.get("username") or "")[:40],
                platform,
                cat,
                prio,
                summary[:220],
                now,
                now,
                now,
                clean_sub,
                clean_ref,
                clean_contact,
                lng,
            ),
        )
        tid = int(cur.lastrowid)
        con.execute(
            "INSERT INTO v24_support_messages (ticket_id, sender, message, created_at) VALUES (?, 'user', ?, ?)",
            (tid, clean_desc, now),
        )
        con.commit()
        ticket = dict(con.execute("SELECT * FROM v24_support_tickets WHERE id=?", (tid,)).fetchone())
    finally:
        con.close()

    notified = _send_structured_owner_alert(ticket, clean_desc)
    _request_vault_sync("support_owner_ticket_create")
    state = get_support_hub_state(user)
    state["notified_owner"] = notified
    return state


def send_owner_ticket_followup(
    user: dict[str, Any],
    *,
    ticket_id: int,
    message: str,
    lang: str = "hinglish",
) -> dict[str, Any]:
    """Send a follow-up inside an existing Owner Desk ticket (NO AI bot replies; anti-spam cooldown enforced!)."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    lng = _norm_lang(lang)
    is_en = (lng == "en")
    txt = str(message or "").strip()[:1200]
    if len(txt) < 3:
        raise ValueError("Please write a clear follow-up message." if is_en else "Please apna follow-up message likhein.")

    con = db._connect_app()
    try:
        ensure_support_tables(con)
        trow = con.execute(
            "SELECT * FROM v24_support_tickets WHERE id=? AND user_id=? AND status != 'resolved'",
            (int(ticket_id), uid),
        ).fetchone()
        if not trow:
            raise ValueError("Active Owner ticket not found." if is_en else "Active Owner ticket nahi mila.")

        msgs = [
            dict(r)
            for r in con.execute(
                "SELECT sender, created_at FROM v24_support_messages WHERE ticket_id=? AND sender != 'ai' ORDER BY id DESC LIMIT 10",
                (int(ticket_id),),
            ).fetchall()
        ]
        # 1. Max 3 consecutive member messages while waiting for Owner reply (anti-spam!)
        consec = 0
        for m in msgs:
            if m["sender"] == "owner":
                break
            if m["sender"] == "user":
                consec += 1
        if consec >= 3:
            raise ValueError(
                "You've already sent 3 details. Please wait for the Owner to reply before sending more."
                if is_en
                else "Aap 3 messages bhej chuke hain — spam rokne ke liye please Owner ke reply ka wait karein."
            )

        # 2. 25-second anti-flood cooldown between consecutive user messages
        if msgs and msgs[0]["sender"] == "user":
            try:
                last_dt = datetime.strptime(str(msgs[0]["created_at"]), "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
                elapsed = (_now_ist() - last_dt).total_seconds()
                if 0 <= elapsed < 25:
                    wait_s = int(25 - elapsed) + 1
                    raise ValueError(
                        f"Please wait {wait_s}s before sending another message."
                        if is_en
                        else f"Please agla message bhejne se pehle {wait_s} seconds ruk jaayein."
                    )
            except ValueError:
                raise
            except Exception:
                pass

        now = _now_iso()
        con.execute(
            "INSERT INTO v24_support_messages (ticket_id, sender, message, created_at) VALUES (?, 'user', ?, ?)",
            (int(ticket_id), txt, now),
        )
        con.execute(
            "UPDATE v24_support_tickets SET status='escalated', updated_at=? WHERE id=?",
            (now, int(ticket_id)),
        )
        con.commit()
    finally:
        con.close()

    _request_vault_sync("support_owner_followup")
    return get_support_hub_state(user)


def member_resolve_owner_ticket(user: dict[str, Any], ticket_id: int) -> dict[str, Any]:
    uid = int(user.get("user_id") or user.get("id") or 0)
    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_support_tables(con)
        row = con.execute("SELECT id FROM v24_support_tickets WHERE id=? AND user_id=?", (int(ticket_id), uid)).fetchone()
        if not row:
            raise ValueError("Ticket not found.")
        con.execute("UPDATE v24_support_tickets SET status='resolved', updated_at=? WHERE id=?", (now, int(ticket_id)))
        con.execute(
            "INSERT INTO v24_support_messages (ticket_id, sender, message, created_at) VALUES (?, 'system', ?, ?)",
            (int(ticket_id), "Ticket marked as resolved by member.", now),
        )
        con.commit()
    finally:
        con.close()
    _request_vault_sync("support_member_resolve")
    return get_support_hub_state(user)


# ==============================================================================
# LEGACY v24 WRAPPERS (100% BACKWARD COMPATIBLE!)
# ==============================================================================
def get_member_support_session(user: dict[str, Any]) -> dict[str, Any]:
    hub = get_support_hub_state(user)
    return {
        "ok": True,
        "ticket": hub["owner_ticket"],
        "messages": hub["ai_messages"],
        **hub,
    }


def send_member_support_message(
    user: dict[str, Any],
    *,
    message: str,
    category: str = "General",
    start_new: bool = False,
    lang: str = "hinglish",
) -> dict[str, Any]:
    if start_new:
        clear_ai_assistant_chat(user)
    return send_ai_assistant_message(user, message=message, category=category, lang=lang)


def manual_escalate_ticket(user: dict[str, Any], ticket_id: int, reason: str = "") -> dict[str, Any]:
    raise ValueError("Please use the Contact Owner tab and fill in the required issue details first.")


# ==============================================================================
# OWNER STUDIO SUPPORT DESK APIS (ONLY GENUINE OWNER DESK TICKETS!)
# ==============================================================================
def list_owner_support_tickets(status_filter: str = "all") -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_support_tables(con)
        sf = str(status_filter or "all").lower()
        base_where = "(channel='owner_desk' OR escalated_to_owner=1)"
        if sf == "escalated":
            rows = con.execute(
                f"SELECT * FROM v24_support_tickets WHERE {base_where} AND status='escalated' ORDER BY updated_at DESC LIMIT 60"
            ).fetchall()
        elif sf == "owner_replied":
            rows = con.execute(
                f"SELECT * FROM v24_support_tickets WHERE {base_where} AND status='owner_replied' ORDER BY updated_at DESC LIMIT 60"
            ).fetchall()
        elif sf == "resolved":
            rows = con.execute(
                f"SELECT * FROM v24_support_tickets WHERE {base_where} AND status='resolved' ORDER BY updated_at DESC LIMIT 60"
            ).fetchall()
        else:
            rows = con.execute(
                f"SELECT * FROM v24_support_tickets WHERE {base_where} "
                "ORDER BY CASE WHEN status='escalated' THEN 0 WHEN status='owner_replied' THEN 1 ELSE 2 END, updated_at DESC LIMIT 60"
            ).fetchall()

        tickets = []
        for r in rows:
            d = dict(r)
            msgs = [
                dict(m)
                for m in con.execute(
                    "SELECT * FROM v24_support_messages WHERE ticket_id=? AND sender != 'ai' ORDER BY id ASC LIMIT 40",
                    (d["id"],),
                ).fetchall()
            ]
            d["messages"] = msgs
            tickets.append(d)

        esc_cnt = int(
            con.execute(
                f"SELECT COUNT(*) FROM v24_support_tickets WHERE {base_where} AND status='escalated'"
            ).fetchone()[0]
            or 0
        )
        return {"ok": True, "escalated_count": esc_cnt, "tickets": tickets}
    finally:
        con.close()


def owner_reply_support_ticket(owner_id: int, ticket_id: int, reply_text: str, mark_resolved: bool = False) -> dict[str, Any]:
    txt = str(reply_text or "").strip()
    if not txt and not mark_resolved:
        raise ValueError("Reply message cannot be empty.")
    now = _now_iso()
    con = db._connect_app()
    try:
        ensure_support_tables(con)
        row = con.execute("SELECT * FROM v24_support_tickets WHERE id=?", (int(ticket_id),)).fetchone()
        if not row:
            raise ValueError("Ticket not found.")
        ticket = dict(row)
        if txt:
            con.execute(
                "INSERT INTO v24_support_messages (ticket_id, sender, message, created_at) VALUES (?, 'owner', ?, ?)",
                (int(ticket_id), txt[:1500], now),
            )
        new_status = "resolved" if mark_resolved else "owner_replied"
        con.execute("UPDATE v24_support_tickets SET status=?, updated_at=? WHERE id=?", (new_status, now, int(ticket_id)))
        con.commit()
    finally:
        con.close()

    if txt:
        _notify_member_owner_replied(ticket, txt, mark_resolved)
    _request_vault_sync("support_owner_reply")
    return {"ok": True, "ticket_id": int(ticket_id), "status": new_status}

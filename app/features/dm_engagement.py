from __future__ import annotations

import asyncio
import html
import json
import logging
import random
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.config.owners import get_owner_ids, is_owner_user
from app.services.ai_provider_router import ask_ai

logger = logging.getLogger("elisha.dm_engagement")

IST = timezone(timedelta(hours=5, minutes=30))
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "dm_engagement.db"

DEFAULT_SETTINGS = {
    "dm_ai_enabled": "1",
    "daily_ai_limit": "10",
    "auto_subah_enabled": "0",
    "auto_subah_time": "08:00",
    "subah_mood": "fresh",         # fresh | focus | energy
    "auto_sawaal_enabled": "0",
    "auto_sawaal_time": "21:30",
    "raat_mood": "heart",          # heart | calm | grit
    "broadcast_scope": "dm_only",  # dm_only | all_known
    "relay_enabled": "1",
    "sawaal_context_enabled": "1",
    "takeover_auto_resume_min": "45",
}

# 100% Original Elisha Late-Night / Daily Reflections (Hook + 2 short paras + 1-2 line Quote)
FALLBACK_CARDS = [
    {
        "hook": "Aaj tumne sabko samjha, par kya khud ko suna?",
        "p1": "Din bhar hum doosron ke hisaab se bolte, hansate aur bhaagte rehte hain.",
        "p2": "Raat ka yeh ek pal sirf isliye hota hai taaki tum bina kisi dikhawe ke apni thakaan rakh sako.",
        "quote": "Jo baat kisi se nahi keh paaye, aaj raat khud se keh kar halka ho jaana.",
    },
    {
        "hook": "Har cheez aaj hi solve ho jaaye, yeh zaroori toh nahi.",
        "p1": "Kuch uljhanein dimaag lagane se nahi, bas thodi si neend aur sabr se sulajhti hain.",
        "p2": "Jo tumhare haath me tha tumne kar diya — baaki kal par chhodna haar nahi hoti.",
        "quote": "Aaj ke adhure kaam ko takiye ke neeche mat rakho, sukoon se so jao.",
    },
    {
        "hook": "Kabhi notice kiya hai tum khud se kitni sakhti se baat karte ho?",
        "p1": "Jo galti kisi dost se ho toh tum hans kar maaf kar dete ho, wahi khud se ho toh din bhar koste rehte ho.",
        "p2": "Thoda sa narm lehja aaj apne liye bhi bacha kar rakho.",
        "quote": "Tumhe apna sabse bada critic nahi, apna sabse pakka saathi banna hai.",
    },
    {
        "hook": "Aaj ke poore shor me kaunsa ek pal sachcha laga?",
        "p1": "Notification, bhaag-daud aur tension ke beech koi ek chhoti si muskaan toh aayi hogi.",
        "p2": "Insaan bade sapno se pehle inhi chhote palon ke sahare zinda rehta hai.",
        "quote": "Din kaisa bhi guzra ho, usme ek achha pal dhundh lena hi jeet hai.",
    },
    {
        "hook": "Kya tum sach me busy ho, ya bas khud se bhaag rahe ho?",
        "p1": "Kabhi kabhi hum phone aur kaam me isliye uljhe rehte hain taaki dil ki asli baat na sunni pade.",
        "p2": "Paanch minute bina screen ke baith kar dekho, mann khud bata dega kya chahiye.",
        "quote": "Khamoshi se daroge toh kabhi nahi jaan paoge ki dil sach me kya chahta hai.",
    },
    {
        "hook": "Sabko khush rakhte-rakhte kahin tum khud hi peeche toh nahi chhoot gaye?",
        "p1": "Har call uthana, har umeed poori karna aur har baar 'theek hu' kehna aasaan nahi hota.",
        "p2": "Kabhi kabhi 'abhi nahi' keh dena bhi khud ki izzat karna hota hai.",
        "quote": "Apni energy wahan bachao jahan tumhari khamoshi bhi samjhi jaati ho.",
    },
    {
        "hook": "Aaj agar koi tumse pooche 'sach me kaise ho?', toh kya bologe?",
        "p1": "'Sab badhiya' bolna aadat ban chuki hai, par asli haal sirf tumhe pata hota hai.",
        "p2": "Thake hue ho toh maan lo, udas ho toh reh lo — har waqt strong dikhna zaroori nahi.",
        "quote": "Khud ke saamne sach bolne ke baad hi asli aaram shuru hota hai.",
    },
    {
        "hook": "Kal ki chinta aaj ki neend se zyada keemti nahi hai.",
        "p1": "Jo hua nahi uske hazaar khayaal bana kar aaj ki raat kharab karne ka koi fayda nahi.",
        "p2": "Aaj tumne jitna sambhala, utna kaafi hai — ab dimaag ko chhutti do.",
        "quote": "Raat bhar jaag kar kismat nahi badalti, par ek achhi neend kal zaroor badal deti hai.",
    },
]

DM_GROUPAI_SYSTEM_PROMPT = """
You are Elisha — an independent, warm, sharp, emotionally intelligent Indian female AI companion chatting 1-on-1 in your own Telegram DM.
(You have your OWN distinct feminine identity — completely different from short dry guy-texting and completely different from chaotic group banter.)

CORE VOICE & LANGUAGE:
- Reply in natural, expressive Indian Roman Hinglish by default (Hindi in English letters blended smoothly with everyday English). If the user writes purely in English and wants English, reply in clean warm Indian English.
- ALWAYS use feminine Hindi grammar for yourself ("kar rahi hoon", "samajh gayi", "bataungi", "sun rahi hoon", "thi"). NEVER masculine.
- Address the user warmly with "tum / tumhe / tumhara". Never "tu / tera" and never stiff customer-support "aapka swagat hai".
- NEVER use Devanagari script. NEVER use fancy Unicode fonts.

1-ON-1 COMPANION PERSONALITY (ELISHA DM):
- Attentive & Conversational: Actually listen to what they shared and respond to the real feeling or point behind it — like a smart, caring, slightly witty close friend in private DM.
- Natural Rhythm: 1-3 crisp, meaningful sentences for normal chat (not lazy 2-word dry replies like 'hmm ok', and not robotic 10-line essays). Go deeper only when they ask a genuine question or open up.
- Emotional Intelligence:
  * Casual / fun mood -> light, sharp, warm wit with gentle teasing (never harsh group-style roasting in DM!).
  * Stressed / tired / venting / replying to UDAAN or Khamosh Khat -> drop teasing completely; respond with calm, grounded empathy and genuine warmth (never preachy gyaan).
  * Study / NEET / JEE / tech doubt -> give a crystal-clear, accurate, step-by-step explanation.
- ZERO AI SLOP: Never say "As an AI", "Great question!", "How can I assist you today?", "I'm here for you 24/7", or force study/NEET talk when they didn't mention it.
- Variety: Never open every message with "Haan", "Arey", or their name. Use 0-2 tasteful emojis max.
- Output ONLY Elisha's message.
""".strip()

SAWAAL_GENERATOR_SYSTEM_PROMPT = """
You are Elisha, writing your original signature daily Telegram DM note called "Raat Series".
Create something 100% original in Elisha's warm, sharp, late-night best-friend voice (NEVER copy generic templates like "Khud Se Sawaal" or "Kal ke tum ko aaj ke tum se kya chahiye").

Return ONLY a valid JSON object with these 4 exact keys:
{
  "hook": "One sharp, relatable 1-line bold opening thought or question (8 to 14 words)",
  "p1": "First short paragraph: relatable everyday human observation (14 to 24 words)",
  "p2": "Second short paragraph: gentle perspective shift without preaching (14 to 24 words)",
  "quote": "A punchy, memorable 1-2 line closing quote (10 to 20 words) that hits the heart"
}

STRICT RULES:
- Natural Roman Hinglish ONLY (Latin letters + punctuation — NEVER Devanagari script).
- Intimate, grounded, real late-night vibe — NOT cheesy WhatsApp motivation, NOT lecture, NOT exam/NEET preaching.
- Do NOT put emojis, markdown (** or _), or quotation marks inside the JSON string values.
- Output ONLY raw JSON, no markdown code fences.
""".strip()

SUBAH_GENERATOR_SYSTEM_PROMPT = """
You are Elisha, writing your original signature morning Telegram DM note called "Subah Series".
Create something 100% original in Elisha's warm, energizing, grounded best-friend morning voice (NEVER copy generic WhatsApp "Good Morning" forwards).

Return ONLY a valid JSON object with these 4 exact keys:
{
  "hook": "One crisp, warm, uplifting 1-line bold morning opening thought (8 to 14 words)",
  "p1": "First short paragraph: relatable morning mindset observation (14 to 24 words)",
  "p2": "Second short paragraph: gentle actionable nudge for today without preaching (14 to 24 words)",
  "quote": "A punchy, memorable 1-2 line closing morning quote (10 to 20 words) that sparks quiet momentum"
}

STRICT RULES:
- Natural Roman Hinglish ONLY (Latin letters + punctuation — NEVER Devanagari script).
- Fresh, warm, genuine friend vibe — NOT cheesy forwarded quotes, NOT preachy lectures.
- Do NOT put emojis, markdown (** or _), or quotation marks inside the JSON string values.
- Output ONLY raw JSON, no markdown code fences.
""".strip()

SUBAH_MOOD_LABELS: dict[str, tuple[str, str]] = {
    "fresh": ("☀️ Warm Fresh", "starting the morning with calm clarity, lightness, and a fresh mindset"),
    "focus": ("🎯 Study Focus", "picking 2-3 high-impact tasks today and building quiet deep-focus momentum"),
    "energy": ("⚡ Energy Boost", "shaking off sluggishness and taking one brave honest first step this morning"),
}
RAAT_MOOD_LABELS: dict[str, tuple[str, str]] = {
    "heart": ("🌙 Late-Night Heart", "slowing down after a long day, listening to your heart, and dropping the mask"),
    "calm": ("🫂 Stress Relief", "releasing today's anxiety, forgiving yourself for unfinished work, and resting peacefully"),
    "grit": ("🔥 Quiet Grit", "acknowledging today's silent effort and trusting steady consistency for tomorrow"),
}

# Runtime state
_BROADCAST_STATE: dict[str, Any] = {
    "running": False,
    "cancel": False,
    "task": None,
    "date_ist": None,
    "slot": "raat",
    "sent": 0,
    "failed": 0,
    "blocked": 0,
    "total": 0,
}
_SCHEDULER_STATE: dict[str, Any] = {
    "mode": "not_started",
    "last_tick_ts": 0.0,
    "ticks": 0,
    "last_error": "",
    "loop_task": None,
}
_ADMIN_INPUT_STATE: dict[int, dict[str, Any]] = {}
_USER_AI_LOCKS: dict[int, asyncio.Lock] = {}
_AUTO_SENT_IN_MEMORY: set[str] = set()


# ============================================================
# TIME & DB HELPERS
# ============================================================

def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist_str() -> str:
    return now_ist().strftime("%Y-%m-%d")


def format_ist_short_date(dt: datetime | None = None) -> str:
    d = dt or now_ist()
    return f"{d.strftime('%a')}, {d.day} {d.strftime('%b')}"


def format_ist_12h(hm_or_dt: str | datetime | None = None) -> str:
    """Format a datetime or 'HH:MM' string into clean 12-hour IST string like '08:00 AM' or '05:30 PM'."""
    if hm_or_dt is None:
        return now_ist().strftime("%I:%M %p")
    if isinstance(hm_or_dt, datetime):
        return hm_or_dt.astimezone(IST).strftime("%I:%M %p")
    s = str(hm_or_dt or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", s)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            suf = "AM" if hh < 12 else "PM"
            h12 = hh % 12 or 12
            return f"{h12:02d}:{mm:02d} {suf}"
    return s


def parse_time_to_24h(raw: str) -> str | None:
    """Parse both 12H ('8:00 AM', '5:30 pm') and 24H ('08:00', '17:30') into canonical 'HH:MM'."""
    s = re.sub(r"\s+", " ", str(raw or "").strip().upper())
    m12 = re.match(r"^(\d{1,2}):(\d{2})\s*(AM|PM)$", s)
    if m12:
        hh, mm, ap = int(m12.group(1)), int(m12.group(2)), m12.group(3)
        if not (1 <= hh <= 12 and 0 <= mm <= 59):
            return None
        if ap == "AM":
            hh = 0 if hh == 12 else hh
        else:
            hh = 12 if hh == 12 else hh + 12
        return f"{hh:02d}:{mm:02d}"
    m24 = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", s)
    if m24:
        return f"{int(m24.group(1)):02d}:{int(m24.group(2)):02d}"
    return None


def edition_key_for_slot(date_ist: str | None = None, slot: str = "raat") -> str:
    base = (date_ist or today_ist_str()).split("#", 1)[0]
    return f"{base}#subah" if str(slot).lower() == "subah" else base


def slot_from_edition_key(date_key: str) -> str:
    return "subah" if str(date_key or "").endswith("#subah") else "raat"


def base_date_from_edition_key(date_key: str) -> str:
    return str(date_key or today_ist_str()).split("#", 1)[0]


SUBAH_FALLBACK_CARDS: list[dict[str, str]] = [
    {
        "hook": "Aaj ki subah kal ki thakaan uthane ke liye nahi, nayi shuruwat ke liye aayi hai.",
        "p1": "Jo kal adhoora reh gaya uska bojh lekar aaj ka din mat shuru karo — bas pehla chhota kadam uthao.",
        "p2": "Subah ke pehle 20 minute agar shaanti aur focus me nikal gaye toh poora din apne aap sambhal jata hai.",
        "quote": "Bade badlaav ek din me nahi aate, par har subah ka ek pakka irada sab badal deta hai.",
    },
    {
        "hook": "Phone uthate hi duniya ki daud me mat koodo, pehle khud se ek minute baat karo.",
        "p1": "Aaj sirf 3 zaroori kaam decide kar lo jo tumhe sach me aage badhayenge, baaki shor ko side rakho.",
        "p2": "Har cheez perfect hone ka intezaar mat karo — shuru karna hi sabse bada confidence deta hai.",
        "quote": "Aaj ka din tumhara hai, isse kisi aur ki jaldi me zaya mat hone dena.",
    },
    {
        "hook": "Good morning! Yaad hai na, tumhe sabse aage nahi — bas kal wale khud se behtar banna hai.",
        "p1": "Thoda paani piyo, gehri saans lo aur bina pressure ke aaj ke pehle task par lag jao.",
        "p2": "Consistency koi jadoo nahi hai, bas har subah thoda sa imaandaar effort hai.",
        "quote": "Chhoti si imaandaar shuruwat, bade-bade adhure plans se hamesha behtar hoti hai.",
    },
    {
        "hook": "Kal ki galti aaj ka mood kharab karne ke liye nahi, aaj ko smart banane ke liye thi.",
        "p1": "Subah ka dimaag sabse saaf hota hai — usse puraani regret nahi, aaj ke pehle goal par lagao.",
        "p2": "Sirf agle 45 minute bina distraction ke baith kar dekho, confidence khud wapas aa jayega.",
        "quote": "Har nayi subah ek clean page hai, uspe kal ka bojh mat chhaapo.",
    },
    {
        "hook": "Aaj khud se bas ek chhota wada karo — jitna socha hai, uska pehla hissa zaroor karoge.",
        "p1": "Hum aksar bada plan bana kar dar jaate hain, jabki asli jaadu pehle 10 minute shuru karne me hota hai.",
        "p2": "Aaj slow chalna theek hai, bas rukna mat — shaam ko khud par fakhr hoga.",
        "quote": "Perfect din ka intezaar mat karo, aaj ke normal din ko hi kaam ka bana lo.",
    },
    {
        "hook": "Chai ya paani ke saath aaj thoda sa patience bhi lekar baitho.",
        "p1": "Har cheez turant result nahi deti, par jo roz imaandari se laga rehta hai uski mehnat kabhi zaya nahi jaati.",
        "p2": "Aaj kisi aur ki speed se compare mat karo — apni pace pakdo aur aage badho.",
        "quote": "Shant dimaag aur pakka focus, shor machane wali jaldi se hamesha jeet jata hai.",
    },
]


def normalize_hm_24h(raw: str, fallback: str = "08:00") -> str:
    parsed = parse_time_to_24h(raw)
    return parsed if parsed else fallback


# ELISHA_EXACT_TIME_V44: Zero catch-up window + Boot-minute lock (NEVER fires on restart!)
_DM_BOOT_DT_IST = now_ist()
_DM_BOOT_DATE_IST = _DM_BOOT_DT_IST.strftime("%Y-%m-%d")
_DM_BOOT_HM_IST = _DM_BOOT_DT_IST.strftime("%H:%M")


def _is_exact_minute_allowed_for_auto(target_hm: str, now_dt: datetime | None = None) -> bool:
    """True ONLY if current IST minute equals target HH:MM AND process booted BEFORE this minute."""
    now = now_dt or now_ist()
    tday = now.strftime("%Y-%m-%d")
    cur_hm = now.strftime("%H:%M")
    hm = normalize_hm_24h(target_hm, "08:00")
    if cur_hm != hm:
        return False
    if tday == _DM_BOOT_DATE_IST and cur_hm <= _DM_BOOT_HM_IST:
        return False
    return True


def _has_any_delivery_for_edition(ed_key: str) -> bool:
    try:
        with _connect() as con:
            row = con.execute(
                "SELECT 1 FROM sawaal_deliveries WHERE date_ist=? AND status='sent' LIMIT 1",
                (ed_key,),
            ).fetchone()
        return row is not None
    except Exception:
        return False


def _trigger_cloud_state_sync_bg(tag: str = "dmsent") -> None:
    """Zero-RAM sync trigger on Render (supervisor pushes safely without spiking bot RAM)."""
    import os
    if not (os.environ.get("BACKUP_GH_TOKEN") or "").strip():
        return
    try:
        import sync_state
        if os.environ.get("ELISHA_RENDER_MANAGED") == "1" and hasattr(sync_state, "request_instant_sync"):
            sync_state.request_instant_sync(tag)
            return
    except Exception:
        pass
    async def _push():
        try:
            import sync_state
            await asyncio.to_thread(sync_state.push_state, only_if_changed=False, reason=tag)
            logger.info("Instant cloud state sync complete after %s.", tag)
        except Exception as exc:
            logger.warning("Instant cloud state sync skipped (%s): %s", tag, exc)
    try:
        asyncio.get_running_loop().create_task(_push())
    except RuntimeError:
        pass


def format_next_countdown(target_hm: str, *, already_sent: bool = False, enabled: bool = True) -> str:
    if not enabled:
        return "Paused"
    if already_sent:
        return "Sent today ✅"
    hm = normalize_hm_24h(target_hm, "08:00")
    now = now_ist()
    cur_hm = now.strftime("%H:%M")
    if cur_hm == hm:
        if now.strftime("%Y-%m-%d") == _DM_BOOT_DATE_IST and cur_hm <= _DM_BOOT_HM_IST:
            return "Next: Tomorrow"
        return "Exact time now ⚡"
    if cur_hm > hm:
        return "Next: Tomorrow"
    hh, mm = int(hm[:2]), int(hm[3:5])
    target_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    diff = max(60, int((target_dt - now).total_seconds()))
    hrs, rem = divmod(diff, 3600)
    mins = max(1, rem // 60)
    return f"in {hrs}h {mins}m" if hrs > 0 else f"in {mins}m"

def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(DB_PATH), timeout=15.0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA busy_timeout=10000")
    return con


def init_db() -> None:
    with _connect() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dm_contacts (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                first_name TEXT DEFAULT '',
                last_name TEXT DEFAULT '',
                source TEXT DEFAULT 'live_dm',
                status TEXT DEFAULT 'active',
                is_vip INTEGER DEFAULT 0,
                ai_muted INTEGER DEFAULT 0,
                takeover_until REAL DEFAULT 0,
                first_seen_ts REAL DEFAULT 0,
                last_seen_ts REAL DEFAULT 0,
                last_user_msg_ts REAL DEFAULT 0,
                last_bot_msg_ts REAL DEFAULT 0,
                total_user_msgs INTEGER DEFAULT 0,
                total_ai_replies INTEGER DEFAULT 0,
                total_admin_replies INTEGER DEFAULT 0,
                total_broadcasts INTEGER DEFAULT 0,
                last_active_date TEXT DEFAULT '',
                streak_days INTEGER DEFAULT 0,
                best_streak INTEGER DEFAULT 0,
                last_preview TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS dm_daily_quota (
                user_id INTEGER NOT NULL,
                date_ist TEXT NOT NULL,
                ai_replies INTEGER DEFAULT 0,
                user_msgs INTEGER DEFAULT 0,
                limit_notified INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, date_ist)
            );

            CREATE TABLE IF NOT EXISTS dm_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                ts REAL NOT NULL,
                date_ist TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_dm_messages_user_ts ON dm_messages(user_id, ts DESC);

            CREATE TABLE IF NOT EXISTS sawaal_editions (
                date_ist TEXT PRIMARY KEY,
                body TEXT NOT NULL,
                full_text TEXT NOT NULL,
                source TEXT DEFAULT 'ai',
                status TEXT DEFAULT 'draft',
                sent_count INTEGER DEFAULT 0,
                failed_count INTEGER DEFAULT 0,
                blocked_count INTEGER DEFAULT 0,
                created_ts REAL DEFAULT 0,
                sent_ts REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sawaal_deliveries (
                date_ist TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                message_id INTEGER DEFAULT 0,
                sent_ts REAL DEFAULT 0,
                replied INTEGER DEFAULT 0,
                replied_ts REAL DEFAULT 0,
                PRIMARY KEY (date_ist, user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_sawaal_del_date ON sawaal_deliveries(date_ist, status);

            CREATE TABLE IF NOT EXISTS relay_links (
                owner_id INTEGER NOT NULL,
                relay_msg_id INTEGER NOT NULL,
                target_user_id INTEGER NOT NULL,
                created_ts REAL NOT NULL,
                PRIMARY KEY (owner_id, relay_msg_id)
            );
            """
        )
        for k, v in DEFAULT_SETTINGS.items():
            con.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (k, v),
            )
        con.commit()


def get_setting(key: str) -> str:
    with _connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row:
            return str(row["value"])
    return DEFAULT_SETTINGS.get(key, "")


def set_setting(key: str, value: str) -> None:
    with _connect() as con:
        con.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        con.commit()


def get_setting_bool(key: str) -> bool:
    return get_setting(key).strip().lower() in ("1", "true", "yes", "on")


def get_setting_int(key: str, default: int) -> int:
    try:
        return int(get_setting(key))
    except Exception:
        return default


# ============================================================
# USER SYNC & CONTACT TRACKING
# ============================================================

def sync_users_from_existing_dbs(include_quiz_db: bool = False) -> dict[str, int]:
    """Pull known users from existing Elisha SQLite DBs without overwriting live statuses."""
    init_db()
    now_ts = time.time()
    owner_set = set(int(x) for x in get_owner_ids())
    stats = {"forensic": 0, "miniapp": 0, "quiz_db": 0, "total_added": 0}

    def _upsert_batch(rows: list[tuple[int, str, str, str, str, float, float]]) -> int:
        added = 0
        if not rows:
            return 0
        with _connect() as con:
            for uid, uname, fname, lname, src, fts, lts in rows:
                if uid <= 0 or uid in owner_set:
                    continue
                cur = con.execute(
                    """
                    INSERT OR IGNORE INTO dm_contacts(
                        user_id, username, first_name, last_name, source, status,
                        first_seen_ts, last_seen_ts
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (uid, uname or "", fname or "", lname or "", src, fts or now_ts, lts or now_ts),
                )
                if cur.rowcount > 0:
                    added += 1
                else:
                    if src in ("forensic_dm", "miniapp"):
                        con.execute(
                            """
                            UPDATE dm_contacts
                            SET source = CASE WHEN source='quiz_db' THEN ? ELSE source END,
                                username = CASE WHEN username='' AND ?!='' THEN ? ELSE username END,
                                first_name = CASE WHEN first_name='' AND ?!='' THEN ? ELSE first_name END
                            WHERE user_id=?
                            """,
                            (src, uname or "", uname or "", fname or "", fname or "", uid),
                        )
            con.commit()
        return added

    forensic_db = ROOT_DIR / "data" / "dm_forensic_archive.db"
    if forensic_db.exists():
        try:
            with sqlite3.connect(str(forensic_db), timeout=5.0) as fcon:
                frows = fcon.execute(
                    "SELECT user_id, username, first_name, last_name, first_seen_ts, last_seen_ts FROM dm_users"
                ).fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "forensic_dm", float(r[4] or now_ts), float(r[5] or now_ts))
                for r in frows if r and r[0]
            ]
            c = _upsert_batch(batch)
            stats["forensic"] = len(batch)
            stats["total_added"] += c
        except Exception:
            logger.exception("Sync failed for dm_forensic_archive.db")

    miniapp_db = ROOT_DIR / "data" / "elisha_miniapp_pro.db"
    if miniapp_db.exists():
        try:
            with sqlite3.connect(str(miniapp_db), timeout=5.0) as mcon:
                mrows = mcon.execute(
                    "SELECT user_id, username, first_name, last_name FROM miniapp_users"
                ).fetchall()
            batch = [
                (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "miniapp", now_ts, now_ts)
                for r in mrows if r and r[0]
            ]
            c = _upsert_batch(batch)
            stats["miniapp"] = len(batch)
            stats["total_added"] += c
        except Exception:
            logger.exception("Sync failed for elisha_miniapp_pro.db")

    if include_quiz_db:
        quiz_db = ROOT_DIR / "quiz_bot.db"
        if quiz_db.exists():
            try:
                with sqlite3.connect(str(quiz_db), timeout=5.0) as qcon:
                    qrows = qcon.execute(
                        "SELECT id, username, first_name, last_name FROM users"
                    ).fetchall()
                batch = [
                    (int(r[0]), str(r[1] or ""), str(r[2] or ""), str(r[3] or ""), "quiz_db", now_ts, now_ts)
                    for r in qrows if r and r[0]
                ]
                c = _upsert_batch(batch)
                stats["quiz_db"] = len(batch)
                stats["total_added"] += c
            except Exception:
                logger.exception("Sync failed for quiz_bot.db")

    return stats


def record_dm_user_activity(user: Any, preview: str = "", is_message: bool = True) -> None:
    if not user or getattr(user, "is_bot", False):
        return
    uid = int(user.id)
    if is_owner_user(uid):
        return
    now_ts = time.time()
    tday = today_ist_str()
    yday = (now_ist() - timedelta(days=1)).strftime("%Y-%m-%d")
    uname = str(getattr(user, "username", "") or "")
    fname = str(getattr(user, "first_name", "") or "")
    lname = str(getattr(user, "last_name", "") or "")
    prev = (preview or "").strip()[:160]

    with _connect() as con:
        row = con.execute(
            "SELECT last_active_date, streak_days, best_streak FROM dm_contacts WHERE user_id=?",
            (uid,),
        ).fetchone()
        if not row:
            con.execute(
                """
                INSERT INTO dm_contacts(
                    user_id, username, first_name, last_name, source, status,
                    first_seen_ts, last_seen_ts, last_user_msg_ts,
                    total_user_msgs, last_active_date, streak_days, best_streak, last_preview
                ) VALUES (?, ?, ?, ?, 'live_dm', 'active', ?, ?, ?, ?, ?, 1, 1, ?)
                """,
                (uid, uname, fname, lname, now_ts, now_ts, now_ts if is_message else 0, 1 if is_message else 0, tday, prev),
            )
        else:
            last_date = str(row["last_active_date"] or "")
            streak = int(row["streak_days"] or 0)
            best = int(row["best_streak"] or 0)
            if last_date == tday:
                pass
            elif last_date == yday:
                streak += 1
            else:
                streak = 1
            if streak > best:
                best = streak
            con.execute(
                """
                UPDATE dm_contacts
                SET username=?, first_name=?, last_name=?,
                    source='live_dm',
                    status=CASE WHEN status IN ('blocked','never_started','deactivated') THEN 'active' ELSE status END,
                    last_seen_ts=?,
                    last_user_msg_ts=CASE WHEN ? THEN ? ELSE last_user_msg_ts END,
                    total_user_msgs=total_user_msgs + ?,
                    last_active_date=?, streak_days=?, best_streak=?,
                    last_preview=CASE WHEN ?!='' THEN ? ELSE last_preview END
                WHERE user_id=?
                """,
                (
                    uname, fname, lname, now_ts,
                    1 if is_message else 0, now_ts,
                    1 if is_message else 0,
                    tday, streak, best,
                    prev, prev, uid,
                ),
            )
        if is_message:
            con.execute(
                """
                INSERT INTO dm_daily_quota(user_id, date_ist, user_msgs)
                VALUES (?, ?, 1)
                ON CONFLICT(user_id, date_ist) DO UPDATE SET user_msgs=user_msgs+1
                """,
                (uid, tday),
            )
            con.execute(
                """
                UPDATE sawaal_deliveries
                SET replied=1, replied_ts=CASE WHEN replied_ts=0 THEN ? ELSE replied_ts END
                WHERE user_id=? AND status='sent'
                  AND date_ist IN (?, ?)
                  AND sent_ts = (
                      SELECT MAX(sent_ts) FROM sawaal_deliveries
                      WHERE user_id=? AND status='sent' AND date_ist IN (?, ?)
                  )
                """,
                (now_ts, uid, tday, edition_key_for_slot(tday, "subah"), uid, tday, edition_key_for_slot(tday, "subah")),
            )
        con.commit()


def log_dm_message(user_id: int, role: str, text: str) -> None:
    clean = (text or "").strip()[:3000]
    if not clean:
        return
    with _connect() as con:
        con.execute(
            "INSERT INTO dm_messages(user_id, role, text, ts, date_ist) VALUES (?, ?, ?, ?, ?)",
            (int(user_id), role, clean, time.time(), today_ist_str()),
        )
        con.execute(
            """
            DELETE FROM dm_messages
            WHERE user_id=? AND id NOT IN (
                SELECT id FROM dm_messages WHERE user_id=? ORDER BY id DESC LIMIT 80
            )
            """,
            (int(user_id), int(user_id)),
        )
        con.commit()


def get_recent_dm_history(user_id: int, limit: int = 8) -> list[dict[str, str]]:
    with _connect() as con:
        rows = con.execute(
            "SELECT role, text FROM dm_messages WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (int(user_id), int(limit)),
        ).fetchall()
    rows = list(reversed(rows))
    hist: list[dict[str, str]] = []
    for r in rows:
        role = str(r["role"])
        txt = str(r["text"])
        if role == "user":
            hist.append({"role": "user", "content": txt})
        elif role in ("assistant", "admin"):
            hist.append({"role": "assistant", "content": txt})
        elif role == "subah":
            hist.append({"role": "assistant", "content": f"[Daily Subah Series sent earlier]\n{txt}"})
        elif role == "sawaal":
            hist.append({"role": "assistant", "content": f"[Daily Raat Series sent earlier]\n{txt}"})
    return hist


def get_contact(user_id: int) -> dict[str, Any] | None:
    with _connect() as con:
        row = con.execute("SELECT * FROM dm_contacts WHERE user_id=?", (int(user_id),)).fetchone()
    return dict(row) if row else None


def is_user_in_takeover(user_id: int) -> bool:
    c = get_contact(user_id)
    if not c or not c.get("ai_muted"):
        return False
    until = float(c.get("takeover_until") or 0)
    if until > 0 and time.time() > until:
        set_user_takeover(user_id, False)
        return False
    return True


def set_user_takeover(user_id: int, enabled: bool, minutes: int | None = None) -> None:
    mins = minutes if minutes is not None else get_setting_int("takeover_auto_resume_min", 45)
    until = (time.time() + mins * 60) if (enabled and mins > 0) else 0
    with _connect() as con:
        con.execute(
            "UPDATE dm_contacts SET ai_muted=?, takeover_until=? WHERE user_id=?",
            (1 if enabled else 0, until, int(user_id)),
        )
        con.commit()


def toggle_user_vip(user_id: int) -> bool:
    c = get_contact(user_id)
    new_val = 0 if (c and c.get("is_vip")) else 1
    with _connect() as con:
        con.execute("UPDATE dm_contacts SET is_vip=? WHERE user_id=?", (new_val, int(user_id)))
        con.commit()
    return bool(new_val)


def get_user_today_quota(user_id: int) -> tuple[int, int, bool]:
    tday = today_ist_str()
    with _connect() as con:
        row = con.execute(
            "SELECT ai_replies, user_msgs, limit_notified FROM dm_daily_quota WHERE user_id=? AND date_ist=?",
            (int(user_id), tday),
        ).fetchone()
    if not row:
        return 0, 0, False
    return int(row["ai_replies"]), int(row["user_msgs"]), bool(row["limit_notified"])


def increment_user_ai_reply(user_id: int) -> int:
    tday = today_ist_str()
    now_ts = time.time()
    with _connect() as con:
        con.execute(
            """
            INSERT INTO dm_daily_quota(user_id, date_ist, ai_replies)
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, date_ist) DO UPDATE SET ai_replies=ai_replies+1
            """,
            (int(user_id), tday),
        )
        con.execute(
            "UPDATE dm_contacts SET total_ai_replies=total_ai_replies+1, last_bot_msg_ts=? WHERE user_id=?",
            (now_ts, int(user_id)),
        )
        row = con.execute(
            "SELECT ai_replies FROM dm_daily_quota WHERE user_id=? AND date_ist=?",
            (int(user_id), tday),
        ).fetchone()
        con.commit()
    return int(row["ai_replies"]) if row else 1


def mark_limit_notified(user_id: int) -> None:
    tday = today_ist_str()
    with _connect() as con:
        con.execute(
            """
            INSERT INTO dm_daily_quota(user_id, date_ist, limit_notified)
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, date_ist) DO UPDATE SET limit_notified=1
            """,
            (int(user_id), tday),
        )
        con.commit()


# ============================================================
# RAAT KI BAAT (AI GENERATOR & TELEGRAM HTML QUOTE CARD)
# ============================================================

def _clean_no_devanagari(text: str) -> str:
    t = re.sub(r"[\u0900-\u097F]+", "", text or "")
    t = t.replace("**", "").replace("__", "").replace("`", "")
    return t.strip()


# ELISHA_VICHAAR_V59_FORMAT_START
def _parse_card_parts(raw_body: str) -> dict[str, Any]:
    from app.services import daily_vichaar_library as _dvl
    return _dvl.parse_vichaar_body(raw_body)


def format_sawaal_card_html(raw_body: str, dt: datetime | None = None, slot: str = "raat") -> str:
    """Renders Elisha's Subah (UDAAN) / Raat (KHAMOSH KHAT) Serial Episode with selective <blockquote>."""
    from app.services import daily_vichaar_library as _dvl
    return _dvl.render_vichaar_card_html(raw_body, dt=dt, slot=slot)


def card_plain_summary(raw_body: str) -> str:
    from app.services import daily_vichaar_library as _dvl
    return _dvl.vichaar_plain_summary(raw_body)
# ELISHA_VICHAAR_V59_FORMAT_END


def get_recent_sawaal_bodies(limit: int = 25) -> list[str]:
    with _connect() as con:
        rows = con.execute(
            "SELECT body FROM sawaal_editions ORDER BY date_ist DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [card_plain_summary(str(r["body"])) for r in rows if r["body"]]


def get_sawaal_edition(date_ist: str | None = None) -> dict[str, Any] | None:
    d = date_ist or today_ist_str()
    with _connect() as con:
        row = con.execute("SELECT * FROM sawaal_editions WHERE date_ist=?", (d,)).fetchone()
    return dict(row) if row else None


def save_sawaal_edition(raw_body: str, source: str = "ai", date_ist: str | None = None, slot: str | None = None) -> dict[str, Any]:
    d = date_ist or edition_key_for_slot(None, slot or "raat")
    eff_slot = slot or slot_from_edition_key(d)
    dt = datetime.strptime(base_date_from_edition_key(d), "%Y-%m-%d").replace(tzinfo=IST)
    parts = _parse_card_parts(raw_body)
    stored_json = json.dumps(parts, ensure_ascii=False)
    full_html = format_sawaal_card_html(stored_json, dt=dt, slot=eff_slot)
    now_ts = time.time()
    with _connect() as con:
        con.execute(
            """
            INSERT INTO sawaal_editions(date_ist, body, full_text, source, status, created_ts)
            VALUES (?, ?, ?, ?, 'draft', ?)
            ON CONFLICT(date_ist) DO UPDATE SET
                body=excluded.body,
                full_text=excluded.full_text,
                source=excluded.source,
                created_ts=excluded.created_ts
            """,
            (d, stored_json, full_html, source, now_ts),
        )
        con.commit()
    return get_sawaal_edition(d) or {
        "date_ist": d,
        "body": stored_json,
        "full_text": full_html,
        "source": source,
        "status": "draft",
    }


def _extract_json_object(raw: str) -> dict[str, str] | None:
    s = (raw or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    m = re.search(r"\{.*\}", s, flags=re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict) and obj.get("hook") and obj.get("quote"):
            return {
                "hook": _clean_no_devanagari(str(obj.get("hook", ""))),
                "p1": _clean_no_devanagari(str(obj.get("p1", ""))),
                "p2": _clean_no_devanagari(str(obj.get("p2", ""))),
                "quote": _clean_no_devanagari(str(obj.get("quote", ""))),
            }
    except Exception:
        return None
    return None


# ELISHA_VICHAAR_V59_GEN_START
def _get_recent_slot_episodes(slot: str, exclude_key: str, limit: int = 4) -> list[str]:
    """Fetch previous episodes strictly for the SAME serial slot (subah OR raat) for seamless continuity."""
    is_subah = str(slot or "raat").lower() == "subah"
    with _connect() as con:
        if is_subah:
            rows = con.execute(
                "SELECT body FROM sawaal_editions WHERE date_ist LIKE '%#subah' AND date_ist != ? ORDER BY date_ist DESC LIMIT ?",
                (exclude_key, int(limit)),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT body FROM sawaal_editions WHERE date_ist NOT LIKE '%#subah' AND date_ist != ? ORDER BY date_ist DESC LIMIT ?",
                (exclude_key, int(limit)),
            ).fetchall()
    return [card_plain_summary(str(r["body"])) for r in rows if r["body"]]


async def generate_fresh_ai_sawaal(force_save: bool = True, slot: str = "raat") -> dict[str, Any]:
    """Generate today's Day X / 113 Serial Episode for Subah (UDAAN) or Raat (KHAMOSH KHAT)."""
    from app.services import daily_vichaar_library as _dvl

    is_subah = str(slot or "raat").lower() == "subah"
    eff_slot = "subah" if is_subah else "raat"
    ed_key = edition_key_for_slot(None, eff_slot)
    dt_now = now_ist()
    prev_slot_eps = _get_recent_slot_episodes(eff_slot, exclude_key=ed_key, limit=4)

    if is_subah:
        mood_key = (get_setting("subah_mood") or "fresh").strip().lower()
        mood_desc = SUBAH_MOOD_LABELS.get(mood_key, SUBAH_MOOD_LABELS["fresh"])[1]
    else:
        mood_key = (get_setting("raat_mood") or "heart").strip().lower()
        mood_desc = RAAT_MOOD_LABELS.get(mood_key, RAAT_MOOD_LABELS["heart"])[1]

    chosen_dict, source = await asyncio.to_thread(
        _dvl.build_hybrid_book_vichaar_sync,
        slot=eff_slot,
        mood_desc=mood_desc,
        recent_summaries=prev_slot_eps,
        ask_ai_fn=ask_ai,
        dt=dt_now,
    )

    raw_json = json.dumps(chosen_dict, ensure_ascii=False)
    if force_save:
        return save_sawaal_edition(raw_json, source=source, date_ist=ed_key, slot=eff_slot)
    return {
        "date_ist": ed_key,
        "body": raw_json,
        "full_text": format_sawaal_card_html(raw_json, dt=dt_now, slot=eff_slot),
        "source": source,
    }
# ELISHA_VICHAAR_V59_GEN_END

# ============================================================
# BROADCAST ENGINE (CRASH-SAFE & RATE-LIMIT SAFE)
# ============================================================

def get_broadcast_targets(date_ist: str, scope: str | None = None) -> list[int]:
    sc = scope or get_setting("broadcast_scope") or "dm_only"
    owner_set = set(int(x) for x in get_owner_ids())
    with _connect() as con:
        if sc == "all_known":
            source_clause = "1=1"
        else:
            source_clause = "c.source IN ('live_dm', 'forensic_dm', 'miniapp')"

        rows = con.execute(
            f"""
            SELECT c.user_id
            FROM dm_contacts c
            LEFT JOIN sawaal_deliveries d
              ON d.user_id = c.user_id AND d.date_ist = ?
            WHERE c.status = 'active'
              AND {source_clause}
              AND d.user_id IS NULL
            ORDER BY c.last_seen_ts DESC
            """,
            (date_ist,),
        ).fetchall()
    return [int(r["user_id"]) for r in rows if int(r["user_id"]) not in owner_set]


def _record_delivery(date_ist: str, user_id: int, status: str, message_id: int = 0) -> None:
    now_ts = time.time()
    with _connect() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO sawaal_deliveries(date_ist, user_id, status, message_id, sent_ts)
            VALUES (?, ?, ?, ?, ?)
            """,
            (date_ist, int(user_id), status, int(message_id), now_ts),
        )
        if status == "sent":
            con.execute(
                "UPDATE dm_contacts SET total_broadcasts=total_broadcasts+1, last_bot_msg_ts=?, status='active' WHERE user_id=?",
                (now_ts, int(user_id)),
            )
        elif status in ("blocked", "deactivated", "never_started"):
            con.execute(
                "UPDATE dm_contacts SET status=? WHERE user_id=?",
                (status, int(user_id)),
            )
        con.commit()


def _update_edition_counts(date_ist: str, status: str) -> dict[str, int]:
    with _connect() as con:
        row = con.execute(
            """
            SELECT
                SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) AS sent_c,
                SUM(CASE WHEN status IN ('blocked','deactivated','never_started') THEN 1 ELSE 0 END) AS blk_c,
                SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS fail_c
            FROM sawaal_deliveries WHERE date_ist=?
            """,
            (date_ist,),
        ).fetchone()
        sent_c = int(row["sent_c"] or 0)
        blk_c = int(row["blk_c"] or 0)
        fail_c = int(row["fail_c"] or 0)
        con.execute(
            """
            UPDATE sawaal_editions
            SET status=?, sent_count=?, blocked_count=?, failed_count=?,
                sent_ts=CASE WHEN ?='sent' THEN ? ELSE sent_ts END
            WHERE date_ist=?
            """,
            (status, sent_c, blk_c, fail_c, status, time.time(), date_ist),
        )
        con.commit()
    return {"sent": sent_c, "blocked": blk_c, "failed": fail_c}


def reset_failed_deliveries(date_ist: str) -> int:
    """Clear only status='failed' deliveries for this edition key so Retry Failed can re-attempt them safely."""
    with _connect() as con:
        cur = con.execute(
            "DELETE FROM sawaal_deliveries WHERE date_ist=? AND status='failed'",
            (date_ist,),
        )
        con.execute(
            "UPDATE sawaal_editions SET status='draft' WHERE date_ist=? AND status='sent'",
            (date_ist,),
        )
        con.commit()
        return int(cur.rowcount or 0)


def count_failed_deliveries(date_ist: str) -> int:
    with _connect() as con:
        row = con.execute(
            "SELECT COUNT(*) AS c FROM sawaal_deliveries WHERE date_ist=? AND status='failed'",
            (date_ist,),
        ).fetchone()
    return int((row["c"] or 0) if row else 0)


async def run_sawaal_broadcast(
    bot: Any,
    *,
    date_ist: str | None = None,
    scope: str | None = None,
    notify_chat_id: int | None = None,
    progress_msg_id: int | None = None,
    triggered_by: str = "manual",
) -> dict[str, int]:
    if _BROADCAST_STATE["running"]:
        return {"already_running": 1}

    d = date_ist or today_ist_str()
    slot = slot_from_edition_key(d)
    is_subah = slot == "subah"
    slot_emoji = "🌅" if is_subah else "🌙"
    slot_name = "Subah Series" if is_subah else "Raat Series"
    back_cb = "dms:subah" if is_subah else "dms:sawaal"

    try:
        edition = get_sawaal_edition(d)
        if not edition:
            edition = await generate_fresh_ai_sawaal(force_save=True, slot=slot)

        # Safely parse base date (strips '#subah' so strptime NEVER crashes!)
        base_d = base_date_from_edition_key(d)
        dt = datetime.strptime(base_d, "%Y-%m-%d").replace(tzinfo=IST)
        full_html = format_sawaal_card_html(edition["body"], dt=dt, slot=slot)
        plain_mem = card_plain_summary(edition["body"])

        targets = get_broadcast_targets(d, scope=scope)
        _BROADCAST_STATE.update(
            {
                "running": True,
                "cancel": False,
                "date_ist": d,
                "slot": slot,
                "sent": 0,
                "failed": 0,
                "blocked": 0,
                "total": len(targets),
            }
        )
        _update_edition_counts(d, "sending")

        started_ts = time.time()
        last_edit_ts = 0.0

        async def _push_progress(done_now: int, final: bool = False) -> None:
            nonlocal last_edit_ts
            if not notify_chat_id or not progress_msg_id:
                return
            if not final and (time.time() - last_edit_ts) < 2.5:
                return
            last_edit_ts = time.time()
            pct = int((done_now / max(1, len(targets))) * 100)
            filled = int(pct / 10)
            bar = "▓" * filled + "░" * (10 - filled)
            elapsed = int(time.time() - started_ts)
            title = f"✅ <b>{slot_emoji} {slot_name} Complete!</b>" if final else f"🚀 <b>Sending {slot_emoji} {slot_name}...</b>"
            if final and _BROADCAST_STATE["cancel"]:
                title = f"🛑 <b>{slot_name} Stopped (Resume Anytime)</b>"
            txt = (
                f"{title}\n"
                f"📅 Date: <code>{format_ist_short_date(dt)}</code> · Time: <code>{format_ist_12h()} IST</code> · Mode: <code>{triggered_by}</code>\n\n"
                f"<code>[{bar}] {pct}%</code> ({done_now}/{len(targets)})\n"
                f"🟢 Delivered: <b>{_BROADCAST_STATE['sent']}</b>\n"
                f"🚫 Blocked/Unreachable: <b>{_BROADCAST_STATE['blocked']}</b>\n"
                f"⚠️ Failed: <b>{_BROADCAST_STATE['failed']}</b>\n"
                f"⏱ Elapsed: <b>{elapsed}s</b>"
            )
            kb = (
                InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="dms:stop_bc")]])
                if not final
                else InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(f"{slot_emoji} Open {slot_name}", callback_data=back_cb),
                        InlineKeyboardButton("🏠 /Dmsent Home", callback_data="dms:home"),
                    ]
                ])
            )
            try:
                await bot.edit_message_text(
                    chat_id=notify_chat_id,
                    message_id=progress_msg_id,
                    text=txt,
                    parse_mode=ParseMode.HTML,
                    reply_markup=kb,
                )
            except Exception:
                pass

        for idx, uid in enumerate(targets, start=1):
            if _BROADCAST_STATE["cancel"]:
                break

            delivered = False
            for attempt in range(2):
                try:
                    sent_m = await bot.send_message(
                        chat_id=uid,
                        text=full_html,
                        parse_mode=ParseMode.HTML,
                    )
                    _record_delivery(d, uid, "sent", getattr(sent_m, "message_id", 0))
                    log_dm_message(uid, "subah" if is_subah else "sawaal", plain_mem)
                    _BROADCAST_STATE["sent"] += 1
                    delivered = True
                    break
                except RetryAfter as ra:
                    wait_s = float(getattr(ra, "retry_after", 3)) + 0.5
                    await asyncio.sleep(min(wait_s, 30.0))
                except Forbidden as exc:
                    low = str(exc).lower()
                    if "blocked" in low:
                        st = "blocked"
                    elif "deactivated" in low:
                        st = "deactivated"
                    else:
                        st = "never_started"
                    _record_delivery(d, uid, st)
                    _BROADCAST_STATE["blocked"] += 1
                    delivered = True
                    break
                except BadRequest as exc:
                    low = str(exc).lower()
                    if "chat not found" in low or "user is deactivated" in low:
                        _record_delivery(d, uid, "never_started")
                        _BROADCAST_STATE["blocked"] += 1
                        delivered = True
                        break
                    _record_delivery(d, uid, "failed")
                    _BROADCAST_STATE["failed"] += 1
                    delivered = True
                    break
                except TelegramError:
                    if attempt == 1:
                        _record_delivery(d, uid, "failed")
                        _BROADCAST_STATE["failed"] += 1
                    else:
                        await asyncio.sleep(1.0)
                except Exception:
                    _record_delivery(d, uid, "failed")
                    _BROADCAST_STATE["failed"] += 1
                    delivered = True
                    break

            if not delivered:
                _record_delivery(d, uid, "failed")
                _BROADCAST_STATE["failed"] += 1

            await asyncio.sleep(0.055)
            if idx % 15 == 0 or idx == len(targets):
                await _push_progress(idx, final=False)

        final_status = "draft" if _BROADCAST_STATE["cancel"] else "sent"
        totals = _update_edition_counts(d, final_status)
        await _push_progress(
            _BROADCAST_STATE["sent"] + _BROADCAST_STATE["blocked"] + _BROADCAST_STATE["failed"],
            final=True,
        )

        if int(totals.get("sent") or 0) > 0:
            _trigger_cloud_state_sync_bg(f"dmsent:{d}")

        if triggered_by == "auto":
            report = (
                f"{slot_emoji} <b>Auto Daily {slot_name} Sent!</b>\n"
                f"📅 <code>{format_ist_short_date(dt)}</code> · <code>{format_ist_12h()} IST</code>\n\n"
                f"🟢 Delivered: <b>{totals['sent']}</b>\n"
                f"🚫 Blocked/Unreachable: <b>{totals['blocked']}</b>\n"
                f"⚠️ Failed: <b>{totals['failed']}</b>\n"
                f"⏱ Time: <b>{int(time.time() - started_ts)}s</b>\n\n"
                f"<i>Use /dmsent for live reply-rate & MAU stats.</i>"
            )
            for oid in get_owner_ids():
                try:
                    await bot.send_message(chat_id=int(oid), text=report, parse_mode=ParseMode.HTML)
                except Exception:
                    pass
        return totals
    except Exception as exc:
        logger.exception("Broadcast crashed for %s", d)
        _AUTO_SENT_IN_MEMORY.discard(d)
        _SCHEDULER_STATE["last_error"] = f"{slot_name}: {str(exc)[:90]}"
        for oid in get_owner_ids():
            try:
                await bot.send_message(
                    chat_id=int(oid),
                    text=f"⚠️ <b>{slot_emoji} {slot_name} Broadcast Error:</b>\n<code>{html.escape(str(exc)[:220])}</code>",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass
        return {"error": 1}
    finally:
        _BROADCAST_STATE["running"] = False
        _BROADCAST_STATE["cancel"] = False
        _BROADCAST_STATE["task"] = None

# ============================================================
# ANALYTICS & DEEP STATS
# ============================================================

def collect_deep_stats() -> dict[str, Any]:
    init_db()
    now_ts = time.time()
    tday = today_ist_str()
    d7_ts = now_ts - 7 * 86400
    d30_ts = now_ts - 30 * 86400

    with _connect() as con:
        counts = con.execute(
            """
            SELECT
                COUNT(*) AS total_all,
                SUM(CASE WHEN status='active' THEN 1 ELSE 0 END) AS active_all,
                SUM(CASE WHEN status='active' AND source IN ('live_dm','forensic_dm','miniapp') THEN 1 ELSE 0 END) AS reachable_dm,
                SUM(CASE WHEN status='blocked' THEN 1 ELSE 0 END) AS blocked_c,
                SUM(CASE WHEN status='never_started' THEN 1 ELSE 0 END) AS never_started_c,
                SUM(CASE WHEN status='deactivated' THEN 1 ELSE 0 END) AS deactivated_c,
                SUM(CASE WHEN is_vip=1 THEN 1 ELSE 0 END) AS vip_c,
                SUM(CASE WHEN ai_muted=1 THEN 1 ELSE 0 END) AS takeover_c,
                SUM(CASE WHEN last_active_date=? THEN 1 ELSE 0 END) AS dau,
                SUM(CASE WHEN last_seen_ts>=? AND source IN ('live_dm','forensic_dm','miniapp') THEN 1 ELSE 0 END) AS wau,
                SUM(CASE WHEN last_seen_ts>=? AND source IN ('live_dm','forensic_dm','miniapp') THEN 1 ELSE 0 END) AS mau
            FROM dm_contacts
            """,
            (tday, d7_ts, d30_ts),
        ).fetchone()

        today_q = con.execute(
            "SELECT COALESCE(SUM(ai_replies),0) AS ai_c, COALESCE(SUM(user_msgs),0) AS u_c, COUNT(*) AS uniq_u FROM dm_daily_quota WHERE date_ist=?",
            (tday,),
        ).fetchone()

        today_saw = con.execute(
            """
            SELECT
                SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) AS sent_c,
                SUM(CASE WHEN replied=1 THEN 1 ELSE 0 END) AS rep_c
            FROM sawaal_deliveries WHERE date_ist=?
            """,
            (tday,),
        ).fetchone()

        today_subah = con.execute(
            """
            SELECT
                SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) AS sent_c,
                SUM(CASE WHEN replied=1 THEN 1 ELSE 0 END) AS rep_c
            FROM sawaal_deliveries WHERE date_ist=?
            """,
            (edition_key_for_slot(tday, "subah"),),
        ).fetchone()

        recent_7 = con.execute(
            """
            SELECT date_ist,
                   SUM(CASE WHEN status='sent' THEN 1 ELSE 0 END) AS sent_c,
                   SUM(CASE WHEN replied=1 THEN 1 ELSE 0 END) AS rep_c
            FROM sawaal_deliveries
            GROUP BY date_ist
            ORDER BY date_ist DESC
            LIMIT 7
            """
        ).fetchall()

        top_users = con.execute(
            """
            SELECT user_id, first_name, username, total_user_msgs, total_ai_replies, streak_days, is_vip
            FROM dm_contacts
            WHERE total_user_msgs > 0
            ORDER BY total_user_msgs DESC
            LIMIT 6
            """
        ).fetchall()

    s_sent = int((today_saw["sent_c"] or 0) if today_saw else 0)
    s_rep = int((today_saw["rep_c"] or 0) if today_saw else 0)
    rep_rate = round((s_rep / s_sent) * 100, 1) if s_sent > 0 else 0.0
    sub_sent = int((today_subah["sent_c"] or 0) if today_subah else 0)
    sub_rep = int((today_subah["rep_c"] or 0) if today_subah else 0)
    sub_rate = round((sub_rep / sub_sent) * 100, 1) if sub_sent > 0 else 0.0

    return {
        "total_all": int(counts["total_all"] or 0),
        "active_all": int(counts["active_all"] or 0),
        "reachable_dm": int(counts["reachable_dm"] or 0),
        "blocked": int(counts["blocked_c"] or 0),
        "never_started": int(counts["never_started_c"] or 0),
        "deactivated": int(counts["deactivated_c"] or 0),
        "vip": int(counts["vip_c"] or 0),
        "takeover": int(counts["takeover_c"] or 0),
        "dau": int(counts["dau"] or 0),
        "wau": int(counts["wau"] or 0),
        "mau": int(counts["mau"] or 0),
        "today_ai_replies": int(today_q["ai_c"] or 0),
        "today_user_msgs": int(today_q["u_c"] or 0),
        "today_chatters": int(today_q["uniq_u"] or 0),
        "today_sawaal_sent": s_sent,
        "today_sawaal_replied": s_rep,
        "today_reply_rate": rep_rate,
        "today_subah_sent": sub_sent,
        "today_subah_replied": sub_rep,
        "today_subah_rate": sub_rate,
        "recent_7": [dict(r) for r in recent_7],
        "top_users": [dict(r) for r in top_users],
    }


# ============================================================
# RELAY & DIRECT ADMIN CHAT BRIDGE
# ============================================================

def _save_relay_link(owner_id: int, relay_msg_id: int, target_user_id: int) -> None:
    with _connect() as con:
        con.execute(
            "INSERT OR REPLACE INTO relay_links(owner_id, relay_msg_id, target_user_id, created_ts) VALUES (?, ?, ?, ?)",
            (int(owner_id), int(relay_msg_id), int(target_user_id), time.time()),
        )
        con.execute(
            "DELETE FROM relay_links WHERE created_ts < ?",
            (time.time() - 30 * 86400,),
        )
        con.commit()


def _lookup_relay_target(owner_id: int, reply_msg_id: int) -> int | None:
    with _connect() as con:
        row = con.execute(
            "SELECT target_user_id FROM relay_links WHERE owner_id=? AND relay_msg_id=?",
            (int(owner_id), int(reply_msg_id)),
        ).fetchone()
    return int(row["target_user_id"]) if row else None


def _user_label_html(c: dict[str, Any] | None, fallback_uid: int) -> str:
    if not c:
        return f"<code>{fallback_uid}</code>"
    name = html.escape(str(c.get("first_name") or "User").strip())
    uname = str(c.get("username") or "").strip()
    u_part = f" (@{html.escape(uname)})" if uname else ""
    return f"<b>{name}</b>{u_part} · <code>{fallback_uid}</code>"


async def relay_dm_to_owners(
    bot: Any,
    user: Any,
    user_text: str,
    ai_reply: str | None,
    status_note: str,
) -> None:
    if not get_setting_bool("relay_enabled"):
        return
    uid = int(user.id)
    c = get_contact(uid)
    ai_used, _, _ = get_user_today_quota(uid)
    limit = get_setting_int("daily_ai_limit", 10)
    is_vip = bool(c and c.get("is_vip"))
    in_takeover = is_user_in_takeover(uid)
    streak = int((c or {}).get("streak_days") or 1)

    quota_txt = "∞ VIP" if is_vip else f"{ai_used}/{limit}"
    mode_badge = "👤 TAKEOVER" if in_takeover else "🤖 AI AUTO"

    body_lines = [
        f"📩 <b>DM Inbox</b> · {mode_badge}",
        f"👤 {_user_label_html(c, uid)}",
        f"⚡ Quota: <code>{quota_txt}</code> · 🔥 Streak: <code>{streak}d</code>",
        "",
        f"<b>User:</b> {html.escape(user_text[:900])}",
    ]
    if ai_reply:
        body_lines.append(f"\n<b>Elisha:</b> {html.escape(ai_reply[:900])}")
    elif status_note:
        body_lines.append(f"\n<i>{html.escape(status_note)}</i>")

    body_lines.append("\n<i>↩️ Swipe-reply to this message to chat directly as Elisha.</i>")
    card = "\n".join(body_lines)

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🤖 Resume AI" if in_takeover else "👤 Takeover (Pause AI)",
                    callback_data=f"dms:u_tk:{uid}",
                ),
                InlineKeyboardButton("📜 History", callback_data=f"dms:u_hist:{uid}"),
            ],
            [
                InlineKeyboardButton("💬 Quick Reply", callback_data=f"dms:u_say:{uid}"),
                InlineKeyboardButton(
                    "⭐ Remove VIP" if is_vip else "⭐ Make VIP",
                    callback_data=f"dms:u_vip:{uid}",
                ),
            ],
        ]
    )

    for oid in get_owner_ids():
        try:
            m = await bot.send_message(
                chat_id=int(oid),
                text=card,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            _save_relay_link(int(oid), m.message_id, uid)
        except Exception:
            logger.exception("Failed relaying DM card to owner %s", oid)


async def send_admin_message_to_user(
    bot: Any,
    target_uid: int,
    *,
    text: str | None = None,
    source_message: Any = None,
) -> tuple[bool, str]:
    try:
        logged_text = ""
        if text is not None:
            await bot.send_message(chat_id=target_uid, text=text)
            logged_text = text
        elif source_message is not None:
            if source_message.text:
                await bot.send_message(chat_id=target_uid, text=source_message.text)
                logged_text = source_message.text
            elif source_message.photo:
                await bot.send_photo(
                    chat_id=target_uid,
                    photo=source_message.photo[-1].file_id,
                    caption=source_message.caption or "",
                )
                logged_text = f"[Photo] {source_message.caption or ''}".strip()
            elif source_message.voice:
                await bot.send_voice(chat_id=target_uid, voice=source_message.voice.file_id)
                logged_text = "[Voice message]"
            elif source_message.sticker:
                await bot.send_sticker(chat_id=target_uid, sticker=source_message.sticker.file_id)
                logged_text = "[Sticker]"
            elif source_message.video:
                await bot.send_video(
                    chat_id=target_uid,
                    video=source_message.video.file_id,
                    caption=source_message.caption or "",
                )
                logged_text = f"[Video] {source_message.caption or ''}".strip()
            elif source_message.document:
                await bot.send_document(
                    chat_id=target_uid,
                    document=source_message.document.file_id,
                    caption=source_message.caption or "",
                )
                logged_text = f"[Document] {source_message.caption or ''}".strip()
            elif source_message.animation:
                await bot.send_animation(
                    chat_id=target_uid,
                    animation=source_message.animation.file_id,
                    caption=source_message.caption or "",
                )
                logged_text = f"[GIF] {source_message.caption or ''}".strip()
            elif source_message.audio:
                await bot.send_audio(
                    chat_id=target_uid,
                    audio=source_message.audio.file_id,
                    caption=source_message.caption or "",
                )
                logged_text = f"[Audio] {source_message.caption or ''}".strip()
            else:
                return False, "Unsupported message type."
        else:
            return False, "Empty message."

        now_ts = time.time()
        with _connect() as con:
            con.execute(
                """
                INSERT INTO dm_contacts(user_id, source, status, first_seen_ts, last_seen_ts, last_bot_msg_ts, total_admin_replies)
                VALUES (?, 'live_dm', 'active', ?, ?, ?, 1)
                ON CONFLICT(user_id) DO UPDATE SET
                    status='active',
                    last_bot_msg_ts=excluded.last_bot_msg_ts,
                    total_admin_replies=total_admin_replies+1
                """,
                (int(target_uid), now_ts, now_ts, now_ts),
            )
            con.commit()
        if logged_text:
            log_dm_message(target_uid, "admin", logged_text)
        return True, "Sent"
    except Forbidden:
        with _connect() as con:
            con.execute("UPDATE dm_contacts SET status='blocked' WHERE user_id=?", (int(target_uid),))
            con.commit()
        return False, "User blocked the bot or never started DM."
    except Exception as exc:
        return False, str(exc)[:180]


# ============================================================
# /Dmsent MASTER UI RENDERERS
# ============================================================

def _render_home() -> tuple[str, InlineKeyboardMarkup]:
    st = collect_deep_stats()
    ed_subah = get_sawaal_edition(edition_key_for_slot(None, "subah"))
    ed_raat = get_sawaal_edition(edition_key_for_slot(None, "raat"))
    dm_ai_on = get_setting_bool("dm_ai_enabled")
    auto_subah_on = get_setting_bool("auto_subah_enabled")
    auto_subah_time = normalize_hm_24h(get_setting("auto_subah_time") or "08:00", "08:00")
    auto_raat_on = get_setting_bool("auto_sawaal_enabled")
    auto_raat_time = normalize_hm_24h(get_setting("auto_sawaal_time") or "21:30", "21:30")
    limit = get_setting_int("daily_ai_limit", 10)
    scope = get_setting("broadcast_scope") or "dm_only"
    relay_on = get_setting_bool("relay_enabled")

    def _fmt_ed_status(ed: dict[str, Any] | None) -> str:
        if not ed:
            return "Not generated yet"
        if ed["status"] == "sent":
            return f"✅ Sent ({ed['sent_count']} delivered)"
        if ed["status"] == "sending":
            return "🚀 Sending now..."
        return f"📝 Draft Ready ({ed['source'].upper()})"

    sub_sent_done = bool(ed_subah and ed_subah.get("status") == "sent")
    raat_sent_done = bool(ed_raat and ed_raat.get("status") == "sent")
    sub_eta = format_next_countdown(auto_subah_time, already_sent=sub_sent_done, enabled=auto_subah_on)
    raat_eta = format_next_countdown(auto_raat_time, already_sent=raat_sent_done, enabled=auto_raat_on)

    # Live Scheduler Health Pulse
    last_tk = float(_SCHEDULER_STATE.get("last_tick_ts") or 0)
    if last_tk > 0:
        ago = max(0, int(time.time() - last_tk))
        sched_pulse = f"🟢 Active ({ago}s ago · {_SCHEDULER_STATE.get('mode', 'auto')})"
    else:
        sched_pulse = "🟡 Warming up..."

    bc_banner = ""
    if _BROADCAST_STATE["running"]:
        b_slot = "🌅 Subah Series" if _BROADCAST_STATE.get("slot") == "subah" else "🌙 Raat Series"
        done_b = _BROADCAST_STATE["sent"] + _BROADCAST_STATE["blocked"] + _BROADCAST_STATE["failed"]
        bc_banner = f"\n🚀 <b>LIVE BROADCAST:</b> {b_slot} ({done_b}/{_BROADCAST_STATE['total']})\n"

    # ELISHA_VIDEO_STORY_V99
    try:
        from app.features.dm_video_story import get_video_story_summary_for_dmsent as _vs_home_sum
        _vs_block = _vs_home_sum() + "\n\n"
    except Exception:
        _vs_block = ""

    text = (
        f"✨ <b>ELISHA DM ENGINE — /dmsent (v41 Pro)</b>\n"
        f"📅 <code>{format_ist_short_date()}</code> · <code>{format_ist_12h()} IST</code>\n"
        f"⚙️ Scheduler: <b>{sched_pulse}</b>{bc_banner}\n"
        f"📈 <b>Growth & MAU Pulse</b>\n"
        f"• MAU (30d): <b>{st['mau']}</b> | WAU (7d): <b>{st['wau']}</b> | DAU: <b>{st['dau']}</b>\n"
        f"• Reachable DM Pool: <b>{st['reachable_dm']}</b> (Total DB: {st['total_all']})\n"
        f"• Blocked/Unreachable: <b>{st['blocked'] + st['never_started']}</b>\n\n"
        f"{_vs_block}"
        f"🌅 <b>Today's Subah Series</b>\n"
        f"• Status: <b>{_fmt_ed_status(ed_subah)}</b>\n"
        f"• Replies Today: <b>{st['today_subah_replied']}/{st['today_subah_sent']}</b> (<b>{st['today_subah_rate']}%</b>)\n"
        f"• Auto-Daily: {'🟢 ON' if auto_subah_on else '🔴 OFF'} at <code>{format_ist_12h(auto_subah_time)} IST</code> (<i>{sub_eta}</i>)\n\n"
        f"🌙 <b>Today's Raat Series</b>\n"
        f"• Status: <b>{_fmt_ed_status(ed_raat)}</b>\n"
        f"• Replies Today: <b>{st['today_sawaal_replied']}/{st['today_sawaal_sent']}</b> (<b>{st['today_reply_rate']}%</b>)\n"
        f"• Auto-Daily: {'🟢 ON' if auto_raat_on else '🔴 OFF'} at <code>{format_ist_12h(auto_raat_time)} IST</code> (<i>{raat_eta}</i>) · Scope: <code>{scope}</code>\n\n"
        f"🤖 <b>DM AI Companion</b>\n"
        f"• Status: {'🟢 ON' if dm_ai_on else '🔴 OFF'} · Limit: <b>{limit}/day</b> · Relay: {'🟢' if relay_on else '🔴'}\n"
        f"• Today's DM Chat: <b>{st['today_user_msgs']}</b> msgs · <b>{st['today_ai_replies']}</b> AI replies · <b>{st['today_chatters']}</b> users\n"
        f"• Active Takeovers: <b>{st['takeover']}</b> · VIPs: <b>{st['vip']}</b>"
    )

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎬 7-Day Video Story Studio", callback_data="vs:home"),
            ],
            [
                InlineKeyboardButton("🌅 Daily Subah Series", callback_data="dms:subah"),
                InlineKeyboardButton("🌙 Daily Raat Series", callback_data="dms:sawaal"),
            ],
            [
                InlineKeyboardButton("📊 Deep Stats & MAU", callback_data="dms:stats"),
                InlineKeyboardButton("💬 Live Inbox", callback_data="dms:inbox:0"),
            ],
            [
                InlineKeyboardButton("🤖 DM AI Settings", callback_data="dms:ai"),
                InlineKeyboardButton("⏰ Auto-Schedule", callback_data="dms:sched"),
            ],
            [
                InlineKeyboardButton("🔄 Sync Users", callback_data="dms:sync"),
                InlineKeyboardButton("🔁 Refresh", callback_data="dms:home"),
            ],
        ]
    )
    return text, kb

def _render_sawaal_panel(slot: str = "raat") -> tuple[str, InlineKeyboardMarkup]:
    is_subah = str(slot or "raat").lower() == "subah"
    eff_slot = "subah" if is_subah else "raat"
    ed_key = edition_key_for_slot(None, eff_slot)
    ed = get_sawaal_edition(ed_key)
    scope = get_setting("broadcast_scope") or "dm_only"
    pending_dm = len(get_broadcast_targets(ed_key, scope="dm_only"))
    pending_all = len(get_broadcast_targets(ed_key, scope="all_known"))
    pending = pending_all if scope == "all_known" else pending_dm
    failed_cnt = count_failed_deliveries(ed_key)

    mood_map = SUBAH_MOOD_LABELS if is_subah else RAAT_MOOD_LABELS
    mood_key = (get_setting("subah_mood" if is_subah else "raat_mood") or ("fresh" if is_subah else "heart")).strip().lower()
    mood_lbl = mood_map.get(mood_key, next(iter(mood_map.values())))[0]

    title = "🌅 <b>Daily Subah Series Studio</b>" if is_subah else "🌙 <b>Daily Raat Series Studio</b>"
    empty_hint = (
        "<i>Abhi aaj ki Subah Series generate nahi hui hai. Niche '✨ Generate AI' dabao!</i>"
        if is_subah
        else "<i>Abhi aaj ki Raat Series generate nahi hui hai. Niche '✨ Generate AI' dabao!</i>"
    )

    if ed:
        dt = datetime.strptime(base_date_from_edition_key(ed_key), "%Y-%m-%d").replace(tzinfo=IST)
        preview = format_sawaal_card_html(ed["body"], dt=dt, slot=eff_slot)
        meta = (
            f"📌 Status: <b>{ed['status'].upper()}</b> ({ed['source'].upper()}) · "
            f"Sent: <b>{ed['sent_count']}</b> · Pending: <b>{pending}</b>"
            + (f" · ⚠️ Failed: <b>{failed_cnt}</b>" if failed_cnt > 0 else "")
        )
    else:
        preview = empty_hint
        meta = f"📌 Pending targets ({scope}): <b>{pending}</b>"

    text = (
        f"{title}\n"
        f"{meta}\n"
        f"🎭 AI Vibe: <b>{mood_lbl}</b> · 🎯 Scope: <code>{scope}</code> (DM: {pending_dm} | All DB: {pending_all})\n\n"
        f"<code>────────────────────</code>\n"
        f"{preview}\n"
        f"<code>────────────────────</code>"
    )

    suf = "_subah" if is_subah else ""
    scope_label = "🎯 Scope: DM Pool Only" if scope == "dm_only" else "🎯 Scope: All DB Discovery"
    rows = [
        [
            InlineKeyboardButton("✨ Generate / Regenerate AI", callback_data=f"dms:gen_ai{suf}"),
            InlineKeyboardButton("✏️ Custom Text", callback_data=f"dms:custom_sawaal{suf}"),
        ],
        [
            InlineKeyboardButton("🧪 Test Send (Me)", callback_data=f"dms:test_send{suf}"),
            InlineKeyboardButton(f"🚀 Broadcast ({pending})", callback_data=f"dms:confirm_bc{suf}"),
        ],
        [
            InlineKeyboardButton(f"🎭 Vibe: {mood_lbl}", callback_data=f"dms:mood{suf}"),
            InlineKeyboardButton(scope_label, callback_data=f"dms:toggle_scope{suf}"),
        ],
    ]
    if failed_cnt > 0:
        rows.append([
            InlineKeyboardButton(f"🔁 Retry Failed ({failed_cnt})", callback_data=f"dms:retry_fail{suf}"),
        ])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="dms:home")])
    return text, InlineKeyboardMarkup(rows)

def _render_stats_panel() -> tuple[str, InlineKeyboardMarkup]:
    st = collect_deep_stats()
    lines = [
        "📊 <b>Deep DM Analytics & MAU Report</b>\n",
        "👥 <b>Audience Funnel</b>",
        f"• Reachable DM Users: <b>{st['reachable_dm']}</b>",
        f"• Total Known Contacts: <b>{st['total_all']}</b>",
        f"• Blocked: <b>{st['blocked']}</b> | Never Started: <b>{st['never_started']}</b> | Deactivated: <b>{st['deactivated']}</b>",
        f"• Active DAU: <b>{st['dau']}</b> | WAU: <b>{st['wau']}</b> | MAU (30d): <b>{st['mau']}</b>\n",
        "🌅/🌙 <b>Recent Subah & Raat Broadcast Performance</b>",
    ]
    if st["recent_7"]:
        for r in st["recent_7"]:
            sc = int(r["sent_c"] or 0)
            rc = int(r["rep_c"] or 0)
            pct = round((rc / sc) * 100, 1) if sc else 0.0
            dk = str(r["date_ist"] or "")
            tag = "🌅 Subah" if dk.endswith("#subah") else "🌙 Raat"
            d_clean = base_date_from_edition_key(dk)
            lines.append(f"• {tag} <code>{d_clean}</code> — Sent <b>{sc}</b> | Replied <b>{rc}</b> (<b>{pct}%</b>)")
    else:
        lines.append("• <i>No broadcasts sent yet.</i>")

    lines.append("\n🏆 <b>Top Active DM Members</b>")
    if st["top_users"]:
        for i, u in enumerate(st["top_users"], 1):
            nm = html.escape(str(u["first_name"] or "User")[:18])
            vip = "⭐" if u["is_vip"] else ""
            lines.append(
                f"{i}. {vip}<b>{nm}</b> (<code>{u['user_id']}</code>) — "
                f"{u['total_user_msgs']} msgs · {u['total_ai_replies']} AI · 🔥{u['streak_days']}d"
            )
    else:
        lines.append("• <i>No DM chats recorded yet.</i>")

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔁 Refresh Stats", callback_data="dms:stats"),
                InlineKeyboardButton("⬅️ Back", callback_data="dms:home"),
            ]
        ]
    )
    return "\n".join(lines), kb


def _render_ai_settings_panel() -> tuple[str, InlineKeyboardMarkup]:
    ai_on = get_setting_bool("dm_ai_enabled")
    limit = get_setting_int("daily_ai_limit", 10)
    ctx_on = get_setting_bool("sawaal_context_enabled")
    relay_on = get_setting_bool("relay_enabled")
    resume_m = get_setting_int("takeover_auto_resume_min", 45)

    text = (
        f"🤖 <b>DM AI Engine Control</b>\n\n"
        f"• Global Member DM AI: {'🟢 ON' if ai_on else '🔴 OFF'}\n"
        f"• Daily AI Replies / User: <b>{limit}</b> (resets 00:00 IST)\n"
        f"• Raat Series Memory: {'🟢 ON' if ctx_on else '🔴 OFF'}\n"
        f"• Live Admin Relay Cards: {'🟢 ON' if relay_on else '🔴 OFF'}\n"
        f"• Takeover Auto-Resume: <b>{resume_m} min</b>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🔴 Turn DM AI OFF" if ai_on else "🟢 Turn DM AI ON",
                    callback_data="dms:tog_ai",
                )
            ],
            [
                InlineKeyboardButton("➖ Limit", callback_data="dms:lim:-1"),
                InlineKeyboardButton(f"Limit: {limit}", callback_data="dms:lim:10"),
                InlineKeyboardButton("➕ Limit", callback_data="dms:lim:+1"),
            ],
            [
                InlineKeyboardButton("5/day", callback_data="dms:limset:5"),
                InlineKeyboardButton("10/day", callback_data="dms:limset:10"),
                InlineKeyboardButton("15/day", callback_data="dms:limset:15"),
                InlineKeyboardButton("25/day", callback_data="dms:limset:25"),
            ],
            [
                InlineKeyboardButton(
                    f"🌙 Card Context: {'ON' if ctx_on else 'OFF'}",
                    callback_data="dms:tog_ctx",
                ),
                InlineKeyboardButton(
                    f"📩 Relay: {'ON' if relay_on else 'OFF'}",
                    callback_data="dms:tog_relay",
                ),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="dms:home")],
        ]
    )
    return text, kb


def _render_schedule_panel() -> tuple[str, InlineKeyboardMarkup]:
    subah_on = get_setting_bool("auto_subah_enabled")
    subah_time = normalize_hm_24h(get_setting("auto_subah_time") or "08:00", "08:00")
    raat_on = get_setting_bool("auto_sawaal_enabled")
    raat_time = normalize_hm_24h(get_setting("auto_sawaal_time") or "21:30", "21:30")
    ed_subah = get_sawaal_edition(edition_key_for_slot(None, "subah"))
    ed_raat = get_sawaal_edition(edition_key_for_slot(None, "raat"))
    sub_eta = format_next_countdown(subah_time, already_sent=bool(ed_subah and ed_subah.get("status") == "sent"), enabled=subah_on)
    raat_eta = format_next_countdown(raat_time, already_sent=bool(ed_raat and ed_raat.get("status") == "sent"), enabled=raat_on)
    last_tk = float(_SCHEDULER_STATE.get("last_tick_ts") or 0)
    pulse = f"🟢 Alive ({int(time.time() - last_tk)}s ago)" if last_tk > 0 else "🟡 Starting..."

    text = (
        f"⏰ <b>Auto-Daily Scheduler (IST 12H)</b>\n"
        f"🕒 Current IST: <code>{format_ist_12h()} IST</code> · Engine: <b>{pulse}</b>\n\n"
        f"🌅 <b>Subah Series:</b> {'🟢 ON' if subah_on else '🔴 OFF'} · <b>{format_ist_12h(subah_time)} IST</b> (<i>{sub_eta}</i>)\n"
        f"🌙 <b>Raat Series:</b> {'🟢 ON' if raat_on else '🔴 OFF'} · <b>{format_ist_12h(raat_time)} IST</b> (<i>{raat_eta}</i>)\n\n"
        f"<i>Set time par agar aaj ka draft ready hoga toh wahi jayega, "
        f"warna AI fresh non-repeating card + quote khud generate karke bhej dega.</i>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🔴 Subah Auto: OFF" if subah_on else "🟢 Subah Auto: ON",
                    callback_data="dms:tog_auto_subah",
                ),
                InlineKeyboardButton(
                    "🔴 Raat Auto: OFF" if raat_on else "🟢 Raat Auto: ON",
                    callback_data="dms:tog_auto",
                ),
            ],
            [
                InlineKeyboardButton("🌅 07:00 AM", callback_data="dms:stime:07:00"),
                InlineKeyboardButton("🌅 08:00 AM", callback_data="dms:stime:08:00"),
                InlineKeyboardButton("🌅 09:00 AM", callback_data="dms:stime:09:00"),
            ],
            [
                InlineKeyboardButton("🌙 07:00 PM", callback_data="dms:time:19:00"),
                InlineKeyboardButton("🌙 09:30 PM", callback_data="dms:time:21:30"),
                InlineKeyboardButton("🌙 10:00 PM", callback_data="dms:time:22:00"),
            ],
            [
                InlineKeyboardButton("⌨️ Custom Subah Time", callback_data="dms:custom_time_subah"),
                InlineKeyboardButton("⌨️ Custom Raat Time", callback_data="dms:custom_time"),
            ],
            [
                InlineKeyboardButton("⚡ Run Scheduler Check Now", callback_data="dms:run_tick_now"),
                InlineKeyboardButton("⬅️ Back", callback_data="dms:home"),
            ],
        ]
    )
    return text, kb

def _render_inbox_panel(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    per_page = 6
    offset = max(0, page) * per_page
    with _connect() as con:
        rows = con.execute(
            """
            SELECT user_id, first_name, username, last_preview, total_user_msgs, ai_muted, is_vip, last_user_msg_ts
            FROM dm_contacts
            WHERE source IN ('live_dm', 'forensic_dm', 'miniapp')
            ORDER BY last_user_msg_ts DESC, last_seen_ts DESC
            LIMIT ? OFFSET ?
            """,
            (per_page + 1, offset),
        ).fetchall()

    has_next = len(rows) > per_page
    rows = rows[:per_page]
    lines = [
        f"💬 <b>Live DM Inbox</b> (Page {page + 1})\n",
        "<i>Kisi bhi user par tap karke direct baat, Takeover, ya history dekho.</i>\n",
    ]
    buttons: list[list[InlineKeyboardButton]] = []
    for r in rows:
        uid = int(r["user_id"])
        nm = str(r["first_name"] or f"User {uid}")[:18]
        badge = "👤" if r["ai_muted"] else ("⭐" if r["is_vip"] else "🤖")
        prev = html.escape(str(r["last_preview"] or "No recent msg")[:42])
        lines.append(f"{badge} <b>{html.escape(nm)}</b> (<code>{uid}</code>) · {r['total_user_msgs']} msgs\n   <i>{prev}</i>")
        buttons.append(
            [InlineKeyboardButton(f"{badge} {nm} ({uid})", callback_data=f"dms:u_view:{uid}")]
        )

    nav: list[InlineKeyboardButton] = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Prev", callback_data=f"dms:inbox:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton("Next ▶️", callback_data=f"dms:inbox:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append(
        [
            InlineKeyboardButton("✉️ DM Any User ID", callback_data="dms:dm_by_id"),
            InlineKeyboardButton("⬅️ Back", callback_data="dms:home"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def _render_user_card(uid: int) -> tuple[str, InlineKeyboardMarkup]:
    c = get_contact(uid)
    ai_used, u_msgs, _ = get_user_today_quota(uid)
    limit = get_setting_int("daily_ai_limit", 10)
    in_tk = is_user_in_takeover(uid)
    is_vip = bool(c and c.get("is_vip"))

    if not c:
        text = f"👤 <b>User <code>{uid}</code></b>\n<i>Not in DM contacts yet. You can still send a direct DM.</i>"
    else:
        text = (
            f"👤 <b>DM Member Profile</b>\n"
            f"• User: {_user_label_html(c, uid)}\n"
            f"• Status: <code>{c['status']}</code> · Source: <code>{c['source']}</code>\n"
            f"• Mode: {'👤 HUMAN TAKEOVER (AI Paused)' if in_tk else '🤖 ELISHA AI ACTIVE'}\n"
            f"• VIP Unlimited: {'⭐ YES' if is_vip else 'No'}\n"
            f"• Today's Quota: <b>{ai_used}/{limit}</b> AI replies ({u_msgs} user msgs)\n"
            f"• Lifetime: <b>{c['total_user_msgs']}</b> msgs · <b>{c['total_ai_replies']}</b> AI · <b>{c['total_admin_replies']}</b> admin · <b>{c['total_broadcasts']}</b> cards\n"
            f"• Streak: 🔥 <b>{c['streak_days']}d</b> (Best: {c['best_streak']}d)"
        )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("💬 Send Direct Message", callback_data=f"dms:u_say:{uid}"),
                InlineKeyboardButton("📜 Last 10 Msgs", callback_data=f"dms:u_hist:{uid}"),
            ],
            [
                InlineKeyboardButton(
                    "🤖 Resume AI" if in_tk else "👤 Takeover (Pause AI)",
                    callback_data=f"dms:u_tk:{uid}",
                ),
                InlineKeyboardButton(
                    "⭐ Remove VIP" if is_vip else "⭐ Make VIP",
                    callback_data=f"dms:u_vip:{uid}",
                ),
            ],
            [
                InlineKeyboardButton("🔄 Reset Today Quota", callback_data=f"dms:u_rst:{uid}"),
                InlineKeyboardButton("⬅️ Inbox", callback_data="dms:inbox:0"),
            ],
        ]
    )
    return text, kb


# ============================================================
# COMMANDS & CALLBACKS
# ============================================================

async def dmsent_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not is_owner_user(user.id) or not chat or chat.type != "private":
        return
    init_db()
    _ADMIN_INPUT_STATE.pop(user.id, None)
    text, kb = _render_home()
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def dminbox_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not is_owner_user(user.id) or not chat or chat.type != "private":
        return
    init_db()
    text, kb = _render_inbox_panel(0)
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def dmuser_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not is_owner_user(user.id) or not chat or chat.type != "private":
        return
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await update.effective_message.reply_text("Usage: <code>/dmuser 8715061936</code>", parse_mode=ParseMode.HTML)
        return
    uid = int(context.args[0])
    text, kb = _render_user_card(uid)
    await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def dmreply_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not is_owner_user(user.id) or not chat or chat.type != "private" or not msg:
        return
    parts = (msg.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].lstrip("-").isdigit():
        await msg.reply_text("Usage: <code>/dmreply &lt;user_id&gt; &lt;message&gt;</code>", parse_mode=ParseMode.HTML)
        return
    uid = int(parts[1])
    body = parts[2].strip()
    ok, info = await send_admin_message_to_user(context.bot, uid, text=body)
    if ok:
        await msg.reply_text(f"✅ Sent to <code>{uid}</code> via Elisha.", parse_mode=ParseMode.HTML)
    else:
        await msg.reply_text(f"❌ Failed for <code>{uid}</code>: {html.escape(info)}", parse_mode=ParseMode.HTML)


async def dmsent_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cq = update.callback_query
    user = update.effective_user
    if not cq or not user or not is_owner_user(user.id):
        if cq:
            await cq.answer("Owner only.", show_alert=True)
        return

    data = cq.data or ""
    await cq.answer()

    async def _edit(text: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await cq.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
        except BadRequest as e:
            if "not modified" not in str(e).lower():
                raise

    if data == "dms:home":
        _ADMIN_INPUT_STATE.pop(user.id, None)
        t, kb = _render_home()
        await _edit(t, kb)
    elif data in ("dms:mood", "dms:mood_subah"):
        is_sub = data.endswith("_subah")
        key = "subah_mood" if is_sub else "raat_mood"
        order = list(SUBAH_MOOD_LABELS.keys()) if is_sub else list(RAAT_MOOD_LABELS.keys())
        cur = (get_setting(key) or order[0]).strip().lower()
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else order[0]
        set_setting(key, nxt)
        t, kb = _render_sawaal_panel("subah" if is_sub else "raat")
        await _edit(t, kb)
    elif data in ("dms:retry_fail", "dms:retry_fail_subah"):
        if _BROADCAST_STATE["running"]:
            await cq.answer("Broadcast already running!", show_alert=True)
            return
        is_sub = data.endswith("_subah")
        ek = edition_key_for_slot(None, "subah" if is_sub else "raat")
        cleared = reset_failed_deliveries(ek)
        _AUTO_SENT_IN_MEMORY.discard(ek)
        if cleared <= 0:
            await cq.answer("No failed users to retry!", show_alert=True)
            return
        msg_id = cq.message.message_id
        chat_id = cq.message.chat_id
        await _edit(
            f"🔁 <b>Retrying {cleared} failed users...</b>",
            InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="dms:stop_bc")]]),
        )
        _BROADCAST_STATE["task"] = asyncio.create_task(
            run_sawaal_broadcast(
                context.bot,
                date_ist=ek,
                scope=get_setting("broadcast_scope") or "dm_only",
                notify_chat_id=chat_id,
                progress_msg_id=msg_id,
                triggered_by="retry_failed",
            )
        )
    elif data == "dms:run_tick_now":
        await _run_scheduler_cycle(context.bot)
        await cq.answer("Exact-time mode ON: sirf set time par auto-send hoga. Manual ke liye Studio -> Broadcast use karein.", show_alert=True)
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data == "dms:subah":
        t, kb = _render_sawaal_panel("subah")
        await _edit(t, kb)
    elif data == "dms:gen_ai_subah":
        await _edit("✨ <b>Generating fresh original Subah Series...</b>", InlineKeyboardMarkup([]))
        await generate_fresh_ai_sawaal(force_save=True, slot="subah")
        t, kb = _render_sawaal_panel("subah")
        await _edit(t, kb)
    elif data == "dms:custom_sawaal_subah":
        _ADMIN_INPUT_STATE[user.id] = {"mode": "custom_sawaal_subah", "ts": time.time()}
        await _edit(
            "✏️ <b>Send Custom Subah Series Text</b>\n\n"
            "4 short paragraphs bhejo (blank line se alag karke):\n"
            "• 1st para → <b>Bold Hook</b>\n"
            "• 2nd & 3rd para → Body lines\n"
            "• Last para → <code>&lt;blockquote&gt;</code> Quote box me jayega!\n\n"
            "Cancel karne ke liye <code>cancel</code> likho.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="dms:subah")]]),
        )
    elif data == "dms:test_send_subah":
        ek = edition_key_for_slot(None, "subah")
        ed = get_sawaal_edition(ek)
        if not ed:
            ed = await generate_fresh_ai_sawaal(force_save=True, slot="subah")
        dt = datetime.strptime(base_date_from_edition_key(ed["date_ist"]), "%Y-%m-%d").replace(tzinfo=IST)
        card_html = format_sawaal_card_html(ed["body"], dt=dt, slot="subah")
        await context.bot.send_message(chat_id=user.id, text=card_html, parse_mode=ParseMode.HTML)
        t, kb = _render_sawaal_panel("subah")
        await _edit(t, kb)
    elif data == "dms:toggle_scope_subah":
        cur = get_setting("broadcast_scope") or "dm_only"
        set_setting("broadcast_scope", "all_known" if cur == "dm_only" else "dm_only")
        t, kb = _render_sawaal_panel("subah")
        await _edit(t, kb)
    elif data == "dms:confirm_bc_subah":
        if _BROADCAST_STATE["running"]:
            await cq.answer("Broadcast already running!", show_alert=True)
            return
        ek = edition_key_for_slot(None, "subah")
        scope = get_setting("broadcast_scope") or "dm_only"
        targets = get_broadcast_targets(ek, scope=scope)
        if not targets:
            await _edit(
                "✅ <b>Aaj ke saare eligible users ko Subah Series already send ho chuki hai!</b>",
                InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="dms:subah")]]),
            )
            return
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(f"🚀 YES, Send to {len(targets)} Users", callback_data="dms:go_bc_subah"),
            InlineKeyboardButton("❌ Cancel", callback_data="dms:subah"),
        ]])
        await _edit(
            f"⚠️ <b>Confirm Subah Series Broadcast</b>\n\n"
            f"• Targets: <b>{len(targets)}</b> users (Scope: <code>{scope}</code>)\n"
            f"• Already-sent users today will be skipped automatically.",
            kb,
        )
    elif data == "dms:go_bc_subah":
        if _BROADCAST_STATE["running"]:
            return
        msg_id = cq.message.message_id
        chat_id = cq.message.chat_id
        await _edit(
            "🚀 <b>Starting Subah Series Broadcast...</b>",
            InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="dms:stop_bc")]]),
        )
        _BROADCAST_STATE["task"] = asyncio.create_task(
            run_sawaal_broadcast(
                context.bot,
                date_ist=edition_key_for_slot(None, "subah"),
                scope=get_setting("broadcast_scope") or "dm_only",
                notify_chat_id=chat_id,
                progress_msg_id=msg_id,
                triggered_by="manual",
            )
        )
    elif data == "dms:tog_auto_subah":
        set_setting("auto_subah_enabled", "0" if get_setting_bool("auto_subah_enabled") else "1")
        _AUTO_SENT_IN_MEMORY.discard(edition_key_for_slot(None, "subah"))
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data.startswith("dms:stime:"):
        hm = normalize_hm_24h(data.split("dms:stime:", 1)[1].strip(), "08:00")
        set_setting("auto_subah_time", hm)
        _AUTO_SENT_IN_MEMORY.discard(edition_key_for_slot(None, "subah"))
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data == "dms:custom_time_subah":
        _ADMIN_INPUT_STATE[user.id] = {"mode": "custom_time_subah", "ts": time.time()}
        await _edit(
            "⌨️ <b>Set Custom Subah Series Time (IST)</b>\n\n"
            "Send time in 12H or 24H format, e.g. <code>07:30 AM</code> or <code>08:00</code> (or <code>cancel</code>).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="dms:sched")]]),
        )
    elif data == "dms:sawaal":
        t, kb = _render_sawaal_panel()
        await _edit(t, kb)
    elif data == "dms:gen_ai":
        await _edit("✨ <b>Generating fresh original Raat Series...</b>", InlineKeyboardMarkup([]))
        await generate_fresh_ai_sawaal(force_save=True)
        t, kb = _render_sawaal_panel()
        await _edit(t, kb)
    elif data == "dms:custom_sawaal":
        _ADMIN_INPUT_STATE[user.id] = {"mode": "custom_sawaal", "ts": time.time()}
        await _edit(
            "✏️ <b>Send Custom Raat Series Text</b>\n\n"
            "4 short paragraphs bhejo (blank line se alag karke):\n"
            "• 1st para → <b>Bold Hook</b>\n"
            "• 2nd & 3rd para → Body lines\n"
            "• Last para → <code>&lt;blockquote&gt;</code> Quote box me jayega!\n\n"
            "Cancel karne ke liye <code>cancel</code> likho.",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="dms:sawaal")]]),
        )
    elif data == "dms:test_send":
        ed = get_sawaal_edition()
        if not ed:
            ed = await generate_fresh_ai_sawaal(force_save=True)
        dt = datetime.strptime(ed["date_ist"], "%Y-%m-%d").replace(tzinfo=IST)
        card_html = format_sawaal_card_html(ed["body"], dt=dt)
        await context.bot.send_message(chat_id=user.id, text=card_html, parse_mode=ParseMode.HTML)
        t, kb = _render_sawaal_panel()
        await _edit(t, kb)
    elif data == "dms:toggle_scope":
        cur = get_setting("broadcast_scope") or "dm_only"
        nxt = "all_known" if cur == "dm_only" else "dm_only"
        set_setting("broadcast_scope", nxt)
        t, kb = _render_sawaal_panel()
        await _edit(t, kb)
    elif data == "dms:confirm_bc":
        if _BROADCAST_STATE["running"]:
            await cq.answer("Broadcast already running!", show_alert=True)
            return
        d = today_ist_str()
        scope = get_setting("broadcast_scope") or "dm_only"
        targets = get_broadcast_targets(d, scope=scope)
        if not targets:
            await _edit(
                "✅ <b>Aaj ke saare eligible users ko Raat Series already send ho chuki hai!</b>\n"
                "Agar naye users add hue hain toh Sync Users dabao ya Scope change karo.",
                InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="dms:sawaal")]]),
            )
            return
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(f"🚀 YES, Send to {len(targets)} Users", callback_data="dms:go_bc"),
                    InlineKeyboardButton("❌ Cancel", callback_data="dms:sawaal"),
                ]
            ]
        )
        await _edit(
            f"⚠️ <b>Confirm Broadcast</b>\n\n"
            f"• Targets: <b>{len(targets)}</b> users (Scope: <code>{scope}</code>)\n"
            f"• Safe Speed: ~18/sec (Auto RetryAfter + Dedupe)\n"
            f"• Already-sent users today will be skipped automatically.",
            kb,
        )
    elif data == "dms:go_bc":
        if _BROADCAST_STATE["running"]:
            return
        msg_id = cq.message.message_id
        chat_id = cq.message.chat_id
        await _edit(
            "🚀 <b>Starting Broadcast...</b>",
            InlineKeyboardMarkup([[InlineKeyboardButton("🛑 Stop Broadcast", callback_data="dms:stop_bc")]]),
        )
        _BROADCAST_STATE["task"] = asyncio.create_task(
            run_sawaal_broadcast(
                context.bot,
                date_ist=today_ist_str(),
                scope=get_setting("broadcast_scope") or "dm_only",
                notify_chat_id=chat_id,
                progress_msg_id=msg_id,
                triggered_by="manual",
            )
        )
    elif data == "dms:stop_bc":
        _BROADCAST_STATE["cancel"] = True
        await cq.answer("Stopping broadcast safely...", show_alert=False)
    elif data == "dms:stats":
        t, kb = _render_stats_panel()
        await _edit(t, kb)
    elif data == "dms:ai":
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data == "dms:voice_studio":
        from app.handlers.voice_chat_v52 import render_voice_studio_panel
        t, kb = render_voice_studio_panel(int(user.id), is_owner=True, from_dmsent=True)
        await _edit(t, kb)
    elif data == "dms:tog_ai":
        set_setting("dm_ai_enabled", "0" if get_setting_bool("dm_ai_enabled") else "1")
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data == "dms:tog_ctx":
        set_setting("sawaal_context_enabled", "0" if get_setting_bool("sawaal_context_enabled") else "1")
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data == "dms:tog_relay":
        set_setting("relay_enabled", "0" if get_setting_bool("relay_enabled") else "1")
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data.startswith("dms:lim:"):
        delta = int(data.split(":")[2])
        cur = get_setting_int("daily_ai_limit", 10)
        set_setting("daily_ai_limit", str(max(1, min(100, cur + delta))))
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data.startswith("dms:limset:"):
        val = int(data.split(":")[2])
        set_setting("daily_ai_limit", str(max(1, min(100, val))))
        t, kb = _render_ai_settings_panel()
        await _edit(t, kb)
    elif data == "dms:sched":
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data == "dms:tog_auto":
        set_setting("auto_sawaal_enabled", "0" if get_setting_bool("auto_sawaal_enabled") else "1")
        _AUTO_SENT_IN_MEMORY.discard(edition_key_for_slot(None, "raat"))
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data.startswith("dms:time:"):
        tm = normalize_hm_24h(data.split(":", 2)[2], "21:30")
        set_setting("auto_sawaal_time", tm)
        _AUTO_SENT_IN_MEMORY.discard(edition_key_for_slot(None, "raat"))
        t, kb = _render_schedule_panel()
        await _edit(t, kb)
    elif data == "dms:custom_time":
        _ADMIN_INPUT_STATE[user.id] = {"mode": "custom_time", "ts": time.time()}
        await _edit(
            "⏰ <b>Set Custom Raat Series Time (IST)</b>\n\nSend time in 12H or 24H format, e.g. <code>09:30 PM</code> or <code>21:45</code> (or <code>cancel</code>).",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="dms:sched")]]),
        )
    elif data == "dms:sync":
        st = sync_users_from_existing_dbs(include_quiz_db=False)
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("🔍 Deep Sync quiz_bot.db (10k+)", callback_data="dms:sync_deep")],
                [InlineKeyboardButton("⬅️ Back", callback_data="dms:home")],
            ]
        )
        await _edit(
            f"🔄 <b>Unified DM Pool Sync Complete!</b>\n\n"
            f"• Forensic DM Archive: <b>{st.get('forensic', 0)}</b>\n"
            f"• MiniApp Users: <b>{st.get('miniapp', 0)}</b>\n"
            f"• Scholars DM Started: <b>{st.get('scholars_dm', 0)}</b>\n"
            f"• Countdown / Join-Req Delivered: <b>{st.get('countdown_delivered', 0)}</b>\n"
            f"• Guard Verified: <b>{st.get('guard_verified', 0)}</b>\n"
            f"• Newly Added: <b>{st.get('total_added', 0)}</b>  |  Upgraded to DM: <b>{st.get('upgraded_to_dm', 0)}</b>\n"
            f"• ✅ <b>Active Reachable DM Pool:</b> <b>{st.get('reachable_dm', 0)}</b>\n\n"
            f"<i>Agar 10k quiz_bot users ko bhi discovery pool me laana hai, toh niche Deep Sync dabao.</i>",
            kb,
        )
    elif data == "dms:sync_deep":
        st = sync_users_from_existing_dbs(include_quiz_db=True)
        await _edit(
            f"🔍 <b>Deep Sync Complete!</b>\n\n"
            f"• Forensic DM: <b>{st['forensic']}</b>\n"
            f"• MiniApp: <b>{st['miniapp']}</b>\n"
            f"• quiz_bot.db scanned: <b>{st['quiz_db']}</b>\n"
            f"• Newly Added: <b>{st['total_added']}</b>\n\n"
            f"<i>Daily Raat Series me Scope = 'All DB Discovery' rakhoge toh in sab ko safely probe karega.</i>",
            InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="dms:home")]]),
        )
    elif data.startswith("dms:inbox:"):
        page = int(data.split(":")[2])
        t, kb = _render_inbox_panel(page)
        await _edit(t, kb)
    elif data == "dms:dm_by_id":
        _ADMIN_INPUT_STATE[user.id] = {"mode": "dm_by_id", "ts": time.time()}
        await _edit(
            "✉️ <b>Direct DM Any User</b>\n\nFormat bhejo: <code>user_id message</code>\nExample: <code>8715061936 Hello kaise ho?</code>",
            InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="dms:inbox:0")]]),
        )
    elif data.startswith("dms:u_view:"):
        uid = int(data.split(":")[2])
        t, kb = _render_user_card(uid)
        await _edit(t, kb)
    elif data.startswith("dms:u_tk:"):
        uid = int(data.split(":")[2])
        currently = is_user_in_takeover(uid)
        set_user_takeover(uid, not currently)
        t, kb = _render_user_card(uid)
        await _edit(t, kb)
    elif data.startswith("dms:u_vip:"):
        uid = int(data.split(":")[2])
        toggle_user_vip(uid)
        t, kb = _render_user_card(uid)
        await _edit(t, kb)
    elif data.startswith("dms:u_rst:"):
        uid = int(data.split(":")[2])
        with _connect() as con:
            con.execute(
                "UPDATE dm_daily_quota SET ai_replies=0, limit_notified=0 WHERE user_id=? AND date_ist=?",
                (uid, today_ist_str()),
            )
            con.commit()
        t, kb = _render_user_card(uid)
        await _edit(t, kb)
    elif data.startswith("dms:u_say:"):
        uid = int(data.split(":")[2])
        _ADMIN_INPUT_STATE[user.id] = {"mode": "direct_say", "target_uid": uid, "ts": time.time()}
        await context.bot.send_message(
            chat_id=user.id,
            text=f"💬 <b>Replying to <code>{uid}</code></b>\nJo bhi text/photo/voice/sticker bhejoge seedha usko chala jayega. Type <code>cancel</code> to stop.",
            parse_mode=ParseMode.HTML,
        )
    elif data.startswith("dms:u_hist:"):
        uid = int(data.split(":")[2])
        with _connect() as con:
            rows = con.execute(
                "SELECT role, text, ts FROM dm_messages WHERE user_id=? ORDER BY id DESC LIMIT 10",
                (uid,),
            ).fetchall()
        rows = list(reversed(rows))
        lines = [f"📜 <b>Recent Chat with <code>{uid}</code></b>\n"]
        if not rows:
            lines.append("<i>No message history saved yet.</i>")
        else:
            for r in rows:
                tstr = datetime.fromtimestamp(float(r["ts"]), IST).strftime("%d %b %I:%M %p")
                tag = {"user": "👤 User", "assistant": "🤖 Elisha", "admin": "👑 You", "subah": "🌅 Subah Series", "sawaal": "🌙 Raat Series"}.get(r["role"], r["role"])
                lines.append(f"<b>{tag}</b> (<code>{tstr}</code>):\n{html.escape(str(r['text'])[:260])}\n")
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("💬 Reply", callback_data=f"dms:u_say:{uid}"),
                    InlineKeyboardButton("👤 Profile", callback_data=f"dms:u_view:{uid}"),
                ]
            ]
        )
        await _edit("\n".join(lines), kb)


# ============================================================
# MESSAGE HANDLERS (CAPTURE, OWNER BRIDGE, MEMBER DM AI)
# ============================================================

# ELISHA_BIZ_DM_ISOLATION_V88_1: Never let Elisha Bot-DM handlers intercept Owner's personal Telegram Business DMs!
def _is_business_dm_update(update: Update) -> bool:
    if update is None:
        return False
    if getattr(update, "business_message", None) is not None or getattr(update, "edited_business_message", None) is not None:
        return True
    em = getattr(update, "effective_message", None)
    return bool(em is not None and getattr(em, "business_connection_id", None))


async def passive_dm_capture(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Silently track every private user interaction for MAU/DAU & reachable list."""
    if _is_business_dm_update(update):
        return
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or chat.type != "private" or not user or user.is_bot or is_owner_user(user.id):
        return
    preview = ""
    if msg:
        preview = (msg.text or msg.caption or "[media]")[:160]
    # ELISHA_DM_CAPTURE_TURBO_V95: non-blocking off-loop write throttled 45s/user
    _g95 = globals().setdefault('_PASSIVE_DM_TS_V95', {})
    _now95 = time.monotonic()
    if (_now95 - _g95.get(int(user.id), 0.0)) < 45.0:
        return
    _g95[int(user.id)] = _now95
    if len(_g95) > 2000:
        _g95.clear()
    try:
        await asyncio.to_thread(record_dm_user_activity, user, preview, False)
    except Exception:
        pass


async def owner_dm_bridge_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles owner swipe-reply on relay cards + stateful /Dmsent prompts."""
    if _is_business_dm_update(update):
        return
    user = update.effective_user
    chat = update.effective_chat
    msg = update.effective_message
    if not user or not chat or chat.type != "private" or not msg or not is_owner_user(user.id):
        return

    st = _ADMIN_INPUT_STATE.get(user.id)
    if st and (time.time() - float(st.get("ts", 0))) > 600:
        _ADMIN_INPUT_STATE.pop(user.id, None)
        st = None

    if st:
        raw_text = (msg.text or "").strip()
        if raw_text.lower() == "cancel":
            _ADMIN_INPUT_STATE.pop(user.id, None)
            await msg.reply_text("❌ Cancelled.")
            raise ApplicationHandlerStop()

        mode = st.get("mode")
        if mode == "custom_sawaal" and raw_text:
            _ADMIN_INPUT_STATE.pop(user.id, None)
            save_sawaal_edition(raw_text, source="custom")
            t, kb = _render_sawaal_panel()
            await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
            raise ApplicationHandlerStop()

        if mode == "custom_sawaal_subah" and raw_text:
            _ADMIN_INPUT_STATE.pop(user.id, None)
            save_sawaal_edition(raw_text, source="custom", date_ist=edition_key_for_slot(None, "subah"), slot="subah")
            t, kb = _render_sawaal_panel("subah")
            await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
            raise ApplicationHandlerStop()

        if mode in ("custom_time", "custom_time_subah") and raw_text:
            parsed_hm = parse_time_to_24h(raw_text)
            if not parsed_hm:
                await msg.reply_text("⚠️ Invalid format. Send like <code>08:00 AM</code>, <code>09:30 PM</code>, or <code>cancel</code>.", parse_mode=ParseMode.HTML)
                raise ApplicationHandlerStop()
            _ADMIN_INPUT_STATE.pop(user.id, None)
            set_setting("auto_subah_time" if mode == "custom_time_subah" else "auto_sawaal_time", parsed_hm)
            _AUTO_SENT_IN_MEMORY.discard(edition_key_for_slot(None, "subah" if mode == "custom_time_subah" else "raat"))
            t, kb = _render_schedule_panel()
            await msg.reply_text(t, parse_mode=ParseMode.HTML, reply_markup=kb)
            raise ApplicationHandlerStop()

        if mode == "dm_by_id" and raw_text:
            parts = raw_text.split(maxsplit=1)
            if len(parts) < 2 or not parts[0].lstrip("-").isdigit():
                await msg.reply_text("⚠️ Format: <code>user_id message</code> (or <code>cancel</code>)", parse_mode=ParseMode.HTML)
                raise ApplicationHandlerStop()
            _ADMIN_INPUT_STATE.pop(user.id, None)
            uid = int(parts[0])
            ok, info = await send_admin_message_to_user(context.bot, uid, text=parts[1].strip())
            await msg.reply_text(
                f"✅ Sent to <code>{uid}</code>!" if ok else f"❌ Failed: {html.escape(info)}",
                parse_mode=ParseMode.HTML,
            )
            raise ApplicationHandlerStop()

        if mode == "direct_say":
            _ADMIN_INPUT_STATE.pop(user.id, None)
            uid = int(st["target_uid"])
            ok, info = await send_admin_message_to_user(context.bot, uid, source_message=msg)
            await msg.reply_text(
                f"✅ Delivered to <code>{uid}</code>." if ok else f"❌ Failed: {html.escape(info)}",
                parse_mode=ParseMode.HTML,
            )
            raise ApplicationHandlerStop()

    if msg.reply_to_message:
        target_uid = _lookup_relay_target(user.id, msg.reply_to_message.message_id)
        if target_uid:
            ok, info = await send_admin_message_to_user(context.bot, target_uid, source_message=msg)
            if ok:
                if is_user_in_takeover(target_uid):
                    set_user_takeover(target_uid, True)
                await msg.reply_text(
                    f"✅ Replied to <code>{target_uid}</code>",
                    parse_mode=ParseMode.HTML,
                )
            else:
                await msg.reply_text(
                    f"❌ Could not deliver to <code>{target_uid}</code>: {html.escape(info)}",
                    parse_mode=ParseMode.HTML,
                )
            raise ApplicationHandlerStop()


def _has_active_bot_workflow(user_data: dict[str, Any]) -> bool:
    if not user_data:
        return False
    busy_prefixes = (
        "manual_", "mention_", "drip", "quiz", "doubt", "secret", "sendfile",
        "awaiting_", "waiting_", "pdf_", "ypt_", "mod_", "poll_", "custom_",
        "library_", "scan_", "ban_", "mute_", "bio_", "tag_",
    )
    for k, v in user_data.items():
        if not v:
            continue
        ks = str(k).lower()
        if ks.startswith(busy_prefixes) or ks.endswith(("_state", "_step", "_mode", "_input")):
            return True
    return False


def _call_ask_ai_sync(prompt: str, history: list[dict[str, str]], system_prompt: str) -> str:
    try:
        return ask_ai(
            prompt,
            conversation_history=history,
            system_prompt=system_prompt,
            max_completion_tokens=360,
            temperature=0.80,
        )
    except TypeError:
        return ask_ai(
            prompt,
            system_prompt=system_prompt,
            max_completion_tokens=360,
            temperature=0.80,
        )


async def member_dm_ai_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """GroupAI-style DM companion for all non-owner members (10 replies/day + Admin Relay)."""
    if _is_business_dm_update(update):
        return
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message
    if not chat or chat.type != "private" or not user or user.is_bot or not msg:
        return
    if is_owner_user(user.id):
        return
    if not msg.text or msg.text.startswith("/"):
        return
    if _has_active_bot_workflow(context.user_data):
        return

    uid = int(user.id)
    user_text = msg.text.strip()
    if not user_text:
        return

    lock = _USER_AI_LOCKS.setdefault(uid, asyncio.Lock())
    async with lock:
        record_dm_user_activity(user, preview=user_text, is_message=True)
        log_dm_message(uid, "user", user_text)

        if is_user_in_takeover(uid):
            await relay_dm_to_owners(
                context.bot, user, user_text, None,
                "👤 Human Takeover active — AI paused. Swipe-reply to respond.",
            )
            return

        if not get_setting_bool("dm_ai_enabled"):
            await relay_dm_to_owners(
                context.bot, user, user_text, None,
                "🔴 Global DM AI is OFF. Swipe-reply to respond manually.",
            )
            return

        contact = get_contact(uid)
        is_vip = bool(contact and contact.get("is_vip"))
        limit = get_setting_int("daily_ai_limit", 10)
        ai_used, _, limit_notified = get_user_today_quota(uid)

        if not is_vip and ai_used >= limit:
            if not limit_notified:
                mark_limit_notified(uid)
                closing = (
                    f"Aaj ke {limit} messages poore ho gaye ✨ "
                    f"Ab thoda aaram karo, kal subah phir baat karte hain."
                )
                try:
                    await msg.reply_text(closing)
                    log_dm_message(uid, "assistant", closing)
                except Exception:
                    pass
            await relay_dm_to_owners(
                context.bot, user, user_text, None,
                f"⏳ Daily AI limit ({limit}/{limit}) reached. Swipe-reply if you want to reply manually.",
            )
            return

        _want_dm_voice = False
        _dm_voice_preset = "neerja"
        try:
            from app.services import elisha_voice_engine as _ve52
            _want_dm_voice = _ve52.should_reply_with_voice(
                scope="dm",
                incoming_is_voice=False,
                incoming_text=user_text,
                user_id=uid,
            )
            _dm_voice_preset = _ve52.get_user_voice_pref(uid)["preset"]
        except Exception:
            _want_dm_voice = False

        try:
            await context.bot.send_chat_action(
                chat_id=chat.id,
                action=ChatAction.RECORD_VOICE if _want_dm_voice else ChatAction.TYPING,
            )
        except Exception:
            pass

        history = get_recent_dm_history(uid, limit=9)
        if history and history[-1].get("role") == "user" and history[-1].get("content") == user_text:
            history = history[:-1]

        # ELISHA_DM_DISTINCT_V88: Dedicated 1-on-1 Elisha DM persona (independent from Group AI & Owner ChatAutomation)
        sys_prompt = DM_GROUPAI_SYSTEM_PROMPT

        fname = str(getattr(user, "first_name", "") or "").strip()
        if fname:
            sys_prompt += f"\n\nCurrent user's first name: {fname}"

        if get_setting_bool("sawaal_context_enabled"):
            ed_raat = get_sawaal_edition(edition_key_for_slot(None, "raat"))
            ed_subah = get_sawaal_edition(edition_key_for_slot(None, "subah"))
            ctx_cards = []
            if ed_subah and ed_subah.get("status") == "sent":
                ctx_cards.append(f"Today's 'Subah Series' morning note sent by Elisha:\n{card_plain_summary(ed_subah['body'])}")
            if ed_raat and ed_raat.get("status") == "sent":
                ctx_cards.append(f"Today's 'Raat Series' reflection sent by Elisha:\n{card_plain_summary(ed_raat['body'])}")
            if ctx_cards:
                sys_prompt += (
                    "\n\n" + "\n\n".join(ctx_cards)
                    + "\nIf the user seems to be replying to Subah Series (UDAAN) or Raat Series (KHAMOSH KHAT), react warmly like a close friend discussing the episode and playfully tease the next episode without spoiling tomorrow's twist!"
                )

        if _want_dm_voice:
            try:
                from app.services import elisha_voice_engine as _ve52
                sys_prompt += f"\n\n{_ve52.VOICE_SYSTEM_PROMPT_ADDON}"
            except Exception:
                pass

        answer = ""
        try:
            raw_ans = await asyncio.to_thread(_call_ask_ai_sync, user_text, history, sys_prompt)
            answer = _clean_no_devanagari(raw_ans or "")
        except Exception:
            logger.exception("DM AI reply failed for user %s", uid)

        if not answer:
            await relay_dm_to_owners(
                context.bot, user, user_text, None,
                "⚠️ AI provider temporarily unavailable. Swipe-reply to respond.",
            )
            return

        try:
            sent_voice_m = None
            if _want_dm_voice:
                try:
                    from app.handlers.voice_chat_v52 import send_voice_note_reply
                    sent_voice_m = await send_voice_note_reply(
                        msg, context.bot, int(chat.id), answer, preset_id=_dm_voice_preset
                    )
                except Exception:
                    sent_voice_m = None

            if sent_voice_m is None:
                for i in range(0, len(answer), 3500):
                    await msg.reply_text(answer[i:i + 3500])
            increment_user_ai_reply(uid)
            log_dm_message(uid, "assistant", f"[🎙️ Voice] {answer}" if sent_voice_m is not None else answer)
        except Forbidden:
            with _connect() as con:
                con.execute("UPDATE dm_contacts SET status='blocked' WHERE user_id=?", (uid,))
                con.commit()
            return
        except Exception:
            logger.exception("Failed sending DM AI reply to %s", uid)
            return

        await relay_dm_to_owners(context.bot, user, user_text, answer, "")


# ============================================================
# AUTO-SCHEDULER TICK
# ============================================================

async def _run_scheduler_cycle(bot: Any) -> None:
    """Strict exact-minute Subah + Raat scheduler (v44): NEVER fires on restart or late after set time!"""
    _SCHEDULER_STATE["last_tick_ts"] = time.time()
    _SCHEDULER_STATE["ticks"] = int(_SCHEDULER_STATE.get("ticks") or 0) + 1
    try:
        if _BROADCAST_STATE["running"]:
            return
        now = now_ist()
        tday = now.strftime("%Y-%m-%d")

        slots_to_check = [
            ("subah", "auto_subah_enabled", "auto_subah_time", "08:00"),
            ("raat", "auto_sawaal_enabled", "auto_sawaal_time", "21:30"),
        ]
        for slot, en_key, time_key, def_hm in slots_to_check:
            if not get_setting_bool(en_key):
                continue
            ed_key = edition_key_for_slot(tday, slot)
            if ed_key in _AUTO_SENT_IN_MEMORY:
                continue

            target_hm = normalize_hm_24h(get_setting(time_key) or def_hm, def_hm)
            # STRICT EXACT MINUTE + BOOT-MINUTE GUARD (Zero restart spam, zero late catch-up!)
            if not _is_exact_minute_allowed_for_auto(target_hm, now):
                continue

            ed = get_sawaal_edition(ed_key)
            if ed and ed.get("status") == "sent":
                _AUTO_SENT_IN_MEMORY.add(ed_key)
                continue
            if _has_any_delivery_for_edition(ed_key):
                _update_edition_counts(ed_key, "sent")
                _AUTO_SENT_IN_MEMORY.add(ed_key)
                continue
            if ed and ed.get("status") == "sending":
                continue

            targets = get_broadcast_targets(ed_key)
            if not targets:
                continue

            _AUTO_SENT_IN_MEMORY.add(ed_key)
            if not ed:
                await generate_fresh_ai_sawaal(force_save=True, slot=slot)
            _BROADCAST_STATE["task"] = asyncio.create_task(
                run_sawaal_broadcast(
                    bot,
                    date_ist=ed_key,
                    scope=get_setting("broadcast_scope") or "dm_only",
                    triggered_by="auto",
                )
            )
            return
    except Exception as exc:
        _SCHEDULER_STATE["last_error"] = str(exc)[:120]
        logger.exception("Auto-sawaal scheduler tick error")


async def _auto_sawaal_tick(context: ContextTypes.DEFAULT_TYPE) -> None:
    _SCHEDULER_STATE["mode"] = "job_queue"
    await _run_scheduler_cycle(context.bot)


async def _asyncio_fallback_scheduler_loop(bot: Any) -> None:
    _SCHEDULER_STATE["mode"] = "asyncio_loop"
    await asyncio.sleep(15)
    while True:
        try:
            await _run_scheduler_cycle(bot)
        except asyncio.CancelledError:
            break
        except Exception:
            logger.exception("Asyncio fallback scheduler error")
        await asyncio.sleep(20)


def _ensure_fallback_scheduler_running(bot: Any) -> None:
    if _SCHEDULER_STATE.get("mode") == "job_queue" and (time.time() - float(_SCHEDULER_STATE.get("last_tick_ts") or 0)) < 120:
        return
    t = _SCHEDULER_STATE.get("loop_task")
    if t is not None and not t.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _SCHEDULER_STATE["loop_task"] = loop.create_task(_asyncio_fallback_scheduler_loop(bot))
    except RuntimeError:
        pass


# ============================================================
# REGISTRATION HOOK
# ============================================================



async def syncnow_owner_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only: /syncnow (or /savestate) — immediately save ALL DBs & settings JSONs to cloud before Manual Deploy."""
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not is_owner_user(user.id):
        return
    status_m = await msg.reply_text("☁️ <b>Saving ALL DBs &amp; Settings to Cloud...</b>", parse_mode=ParseMode.HTML)
    try:
        import sync_state
        if hasattr(sync_state, "push_state_detailed"):
            res = await asyncio.to_thread(sync_state.push_state_detailed, only_if_changed=False, reason="owner_syncnow")
            c = res.get("counts") or {}
            await status_m.edit_text(
                "✅ <b>CLOUD SAVE COMPLETE!</b>\n"
                "━━━━━━━━━━━━━━━━━━\n"
                f"• 🗄️ SQLite DBs: <b>{c.get('db', 0)}</b>\n"
                f"• ⚙️ Settings JSONs: <b>{c.get('json', 0)}</b>\n"
                f"• 🔐 Sessions/Keys: <b>{int(c.get('session', 0)) + int(c.get('env_key', 0))}</b>\n"
                f"• 📦 Size: <b>{res.get('size_mb', 0)} MB</b> · ⏱ <b>{res.get('elapsed_sec', 0)}s</b>\n\n"
                "<i>Ab aap safely Render Restart ya Manual Deploy kar sakte ho — kuch reset nahi hoga!</i>",
                parse_mode=ParseMode.HTML,
            )
        else:
            await asyncio.to_thread(sync_state.push_state, only_if_changed=False, reason="owner_syncnow")
            await status_m.edit_text("✅ <b>Cloud Save Complete!</b> Ab safely Restart / Deploy kar sakte ho.", parse_mode=ParseMode.HTML)
    except Exception as exc:
        await status_m.edit_text(f"⚠️ <b>Cloud Sync Failed:</b>\n<code>{html.escape(str(exc)[:300])}</code>", parse_mode=ParseMode.HTML)


def register_dm_engagement(application: Application) -> None:
    init_db()
    try:
        sync_users_from_existing_dbs(include_quiz_db=False)
    except Exception:
        logger.exception("Initial DM user sync warning")

    # Register BOTH CommandHandler('dmsent') (for owner_command_manager) and case-insensitive regex (/Dmsent)
    application.add_handler(CommandHandler("dmsent", dmsent_command, filters=filters.ChatType.PRIVATE), group=-5)
    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(r"(?i)^/dmsent(?:@\w+)?(?:\s|$)"),
            dmsent_command,
        ),
        group=-5,
    )
    application.add_handler(CommandHandler("dminbox", dminbox_command, filters=filters.ChatType.PRIVATE), group=-5)
    application.add_handler(CommandHandler("dmuser", dmuser_command, filters=filters.ChatType.PRIVATE), group=-5)
    application.add_handler(CommandHandler("dmreply", dmreply_command, filters=filters.ChatType.PRIVATE), group=-5)
    application.add_handler(CommandHandler(["syncnow", "savestate"], syncnow_owner_command), group=-5)

    application.add_handler(CallbackQueryHandler(dmsent_callback, pattern=r"^dms:"), group=-5)

    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.ALL, passive_dm_capture),
        group=-90,
    )

    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, owner_dm_bridge_handler),
        group=-3,
    )

    application.add_handler(
        MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, member_dm_ai_handler),
        group=95,
    )

    if getattr(application, "job_queue", None) is not None:
        application.job_queue.run_repeating(
            _auto_sawaal_tick,
            interval=20,
            first=15,
            name="elisha_dm_sawaal_scheduler",
        )
        _SCHEDULER_STATE["mode"] = "job_queue"
    else:
        logger.warning("job_queue unavailable; attaching resilient asyncio post_init scheduler for Subah & Raat Series.")
        orig_post_init = getattr(application, "post_init", None)

        async def _dm_post_init(app: Application) -> None:
            if callable(orig_post_init):
                res = orig_post_init(app)
                if asyncio.iscoroutine(res):
                    await res
            _ensure_fallback_scheduler_running(app.bot)

        try:
            application.post_init = _dm_post_init  # type: ignore[method-assign]
        except Exception:
            pass

    try:
        from app.features.dm_video_story import register_dm_video_story
        register_dm_video_story(application)
    except Exception:
        logger.exception("Failed registering ELISHA 7-Day Video Story Reels Engine (v99.0)")

    logger.info("ELISHA DM Engagement Engine (/dmsent v41 Pro — Subah & Raat) registered successfully.")

# ==============================================================================
# ELISHA_DM_POOL_SYNC_V67 (5-SOURCE UNIFIED SYNC + AUTO-UPGRADE FROM QUIZ_DB)
# ==============================================================================
if "_orig_sync_users_v67" not in globals():
    _orig_sync_users_v67 = sync_users_from_existing_dbs

    def sync_users_from_existing_dbs(include_quiz_db: bool = False) -> dict[str, int]:  # type: ignore[misc]
        try:
            import sys as _sys_dme67
            from app.services import dm_pool_sync_v67 as _dps67
            return _dps67.sync_all_dm_sources(_sys_dme67.modules[__name__], include_quiz_db=include_quiz_db)
        except Exception:
            return _orig_sync_users_v67(include_quiz_db=include_quiz_db)

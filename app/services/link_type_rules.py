# -*- coding: utf-8 -*-
"""ELISHA Per-Group Link Type Allow/Ban Rules Engine (v100.1).

Supports TWO independent scopes per group chat:
- `chat`: Anti-Spam › Link Restrictions
  - Default: Same Group Link & ELISHA Bot Link = ✅ ALLOWED; other 18 categories = 🚫 BANNED
- `bio` : More Settings › Checks & Bio Link
  - Default: Same Group Link, ELISHA Bot Link, Website, Edu, Google/Drive & GitHub = ✅ ALLOWED;
    other TG groups/bots, Socials, Shorteners, Scam & Adult = 🚫 BANNED

Persists atomically to `app/data/link_type_rules.json` (auto cloud-synced by `sync_state.py`)
with 0ms in-memory caching. Respects Sole Owner (`8949872235`) + Group Settings RBAC locks.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT_DIR / "app" / "data" / "link_type_rules.json"
REJOIN_LINKS_PATH = ROOT_DIR / "elisha_rejoin_links.json"
MINIAPP_URL_PATH = ROOT_DIR / "data" / "miniapp_public_url.txt"

# 20 Clean, Distinct, Non-Overlapping Link Categories (10 rows x 2 buttons)
# Tuple: (key, short_btn_label, human_label, default_chat_allowed, default_bio_allowed, study_safe_allowed)
LINK_CATEGORIES: tuple[tuple[str, str, str, bool, bool, bool], ...] = (
    ("same_group",       "Same Group",      "Same group link",             True,  True,  True),
    ("elisha_bot",       "ELISHA Bot",      "ELISHA Bot / Academy link",   True,  True,  True),
    ("telegram_group",   "TG Group/Ch",     "Telegram group/channel link", False, False, False),
    ("telegram_bot",     "TG Bot",          "Telegram bot link",           False, False, False),
    ("youtube",          "YouTube",         "YouTube link",                False, False, True),
    ("instagram",        "Instagram",       "Instagram link",              False, False, False),
    ("facebook",         "Facebook",        "Facebook link",               False, False, False),
    ("whatsapp",         "WhatsApp",        "WhatsApp link",               False, False, False),
    ("twitter_x",        "X / Twitter",     "X / Twitter link",            False, False, False),
    ("discord",          "Discord",         "Discord invite/link",         False, False, False),
    ("tiktok_snap",      "TikTok / Snap",   "TikTok / Snapchat link",      False, False, False),
    ("linkedin_threads", "LinkedIn/Thrd",   "LinkedIn / Threads link",     False, False, False),
    ("reddit_pinterest", "Reddit/Pin/Quo",  "Reddit / Pinterest / Quora",  False, False, False),
    ("google_drive",     "Google / Drive",  "Google / Drive / Docs link",  False, True,  True),
    ("education",        "Edu / Study",     "Education / Study site link", False, True,  True),
    ("github_code",      "GitHub / Code",   "GitHub / Coding site link",   False, True,  True),
    ("shorteners",       "Shorteners",      "URL shortener / tracker",     False, False, False),
    ("scam_betting",     "Scam / Betting",  "Scam / Betting / Crypto link",False, False, False),
    ("adult",            "Adult / 18+",     "Adult / 18+ link",            False, False, False),
    ("website",          "Other Websites",  "Website link",                False, True,  False),
)

CAT_KEYS: tuple[str, ...] = tuple(c[0] for c in LINK_CATEGORIES)
CAT_BTN_LABEL: dict[str, str] = {c[0]: c[1] for c in LINK_CATEGORIES}
CAT_HUMAN_LABEL: dict[str, str] = {c[0]: c[2] for c in LINK_CATEGORIES}
SCAM_PRIORITY_CATS: frozenset[str] = frozenset({"scam_betting", "shorteners", "adult"})

DEFAULT_CHAT_RULES: dict[str, bool] = {c[0]: c[3] for c in LINK_CATEGORIES}
DEFAULT_BIO_RULES: dict[str, bool] = {c[0]: c[4] for c in LINK_CATEGORIES}
STUDY_SAFE_RULES: dict[str, bool] = {c[0]: c[5] for c in LINK_CATEGORIES}

_DOMAIN_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("adult", (
        "onlyfans.com", "fansly.com", "pornhub.com", "xvideos.com", "xnxx.com",
        "xnxx.tv", "xhamster.com", "redtube.com", "youporn.com", "chaturbate.com",
        "stripchat.com", "brazzers.com", "spankbang.com", "eporner.com",
        "cam4.com", "bongacams.com", "nhentai.net", "hanime.tv", "rule34.xxx",
    )),
    ("scam_betting", (
        "1xbet.com", "betway.com", "stake.com", "parimatch.com", "dafabet.com",
        "melbet.com", "dream11.com", "mpl.live", "zupee.com", "rummycircle.com",
        "jungleerummy.com", "winzo.com", "my11circle.com", "a23.com",
        "binance.com", "bybit.com", "okx.com", "kucoin.com",
    )),
    ("shorteners", (
        "bit.ly", "bitly.com", "tinyurl.com", "cutt.ly", "t.co", "rb.gy",
        "goo.gl", "ow.ly", "is.gd", "t.ly", "clck.ru", "shorturl.at",
        "rebrand.ly", "v.gd", "tiny.cc", "bl.ink", "s.id", "ln.run",
        "grabify.link", "iplogger.org", "iplogger.com", "2no.co", "yip.su",
        "shrinkme.io", "ouo.io", "gplinks.co", "droplink.co", "linkvertise.com",
        "adf.ly",
    )),
    ("youtube", (
        "youtube.com", "youtu.be", "youtube-nocookie.com", "yt.be",
        "music.youtube.com", "studio.youtube.com",
    )),
    ("instagram", ("instagram.com", "instagr.am", "ig.me")),
    ("facebook", ("facebook.com", "fb.com", "fb.watch", "fb.me", "messenger.com", "m.me")),
    ("whatsapp", ("wa.me", "whatsapp.com", "chat.whatsapp.com", "api.whatsapp.com", "whatsapp.net")),
    ("twitter_x", ("twitter.com", "x.com", "fxtwitter.com", "vxtwitter.com", "nitter.net")),
    ("discord", ("discord.gg", "discord.com", "discordapp.com", "discord.new", "dsc.gg", "discord.gift")),
    ("tiktok_snap", ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com", "snapchat.com", "t.snapchat.com")),
    ("linkedin_threads", ("linkedin.com", "lnkd.in", "threads.net", "threads.com")),
    ("reddit_pinterest", ("reddit.com", "redd.it", "pinterest.com", "pin.it", "quora.com", "qr.ae")),
    ("education", (
        "scholar.google.com", "scholar.google.co.in", "pw.live", "allen.in", "allen.ac.in",
        "unacademy.com", "ncert.nic.in", "nta.ac.in", "neet.nta.nic.in", "jeemain.nta.nic.in",
        "cbse.gov.in", "cbseacademic.nic.in", "vedantu.com", "toppr.com", "byjus.com",
        "khanacademy.org", "wikipedia.org", "wikimedia.org", "coursera.org", "edx.org",
        "udemy.com", "arxiv.org", "ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov",
        "britannica.com", "geeksforgeeks.org", "doubtnut.com", "sarthaks.com",
        "embibe.com", "aakash.ac.in", "motion.ac.in", "competishun.com",
        "testbook.com", "oliveboard.in",
    )),
    ("google_drive", (
        "drive.google.com", "docs.google.com", "forms.gle", "sheets.google.com",
        "slides.google.com", "sites.google.com", "meet.google.com", "classroom.google.com",
        "maps.google.com", "maps.app.goo.gl", "google.com", "google.co.in",
    )),
    ("github_code", (
        "github.com", "githubusercontent.com", "github.io", "gitlab.com",
        "bitbucket.org", "stackoverflow.com", "stackexchange.com", "replit.com",
        "codepen.io", "jsfiddle.net", "kaggle.com", "huggingface.co", "pypi.org",
        "npmjs.com", "docs.python.org",
    )),
)

_SCAM_KEYWORD_RE = re.compile(
    r"(?:free[-_ ]?(?:robux|nitro|spin|gift|money|crypto|airdrop|bonus|claim|reward)|"
    r"wallet[-_ ]?connect|seed[-_ ]?phrase|kyc[-_ ]?update|claim[-_ ]?now|"
    r"grabify|iplogger|telegram[-_ ]?hack|mod[-_ ]?apk|1xbet|betway|parimatch|rummy)",
    re.I,
)

# Captures full Telegram path: slug (1st segment), sub (2nd segment e.g. channel id in /c/<id>/...), query
_TG_URL_RE = re.compile(
    r"(?i)^(?:https?://|www\.)?(?:t|telegram|tx)\.(?:me|dog)(?:/([^/?#&\s]+)(?:/([^/?#&\s]+))?(?:/[^?#\s]*)?)?(?:\?([^#\s]*))?"
)

_URL_CANDIDATE_RE = re.compile(
    r"(?i)(?:"
    r"https?://[^\s<>\"')\]}]+|"
    r"www\.[^\s<>\"')\]}]+|"
    r"(?:t|telegram|tx)\.(?:me|dog)/[^\s<>\"')\]}]+|"
    r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|net|org|in|io|me|co|gg|xyz|site|online|live|app|dev|link|ly|to|"
    r"info|biz|edu|gov|ai|pro|store|tech|top|cloud|blog|club|fun|work|world|"
    r"website|tv|cc|social|media|news|shop|today|life|chat|academy|school|"
    r"digital|agency|support|services|team|zone|network|company|group|business|"
    r"finance|market|crypto|wiki|icu|pw|tk|ml|ga|cf|gq|gl|be|am|at|id|vc|su|"
    r"is|gd|gy|ru|it|ae|nic\.in|ac\.in|co\.in|edu\.in|gov\.in)"
    r"(?:/[^\s<>\"')\]}]*)?\b)"
)
_RAW_IP_URL_RE = re.compile(r"(?i)^(?:https?://)?\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?(?:/|$)")
_TG_INVITE_RE = re.compile(r"(?i)(?:joinchat/|\+)[a-zA-Z0-9_-]{5,}")

_CACHE: dict[str, Any] | None = None
_REJOIN_CACHE: tuple[float, dict[str, str]] = (0.0, {})
_MINIAPP_HOST_CACHE: tuple[float, set[str]] = (0.0, set())


def _load_store() -> dict[str, Any]:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    try:
        raw = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        _CACHE = raw if isinstance(raw, dict) else {}
    except Exception:
        _CACHE = {}
    return _CACHE


def _save_store(data: dict[str, Any]) -> None:
    global _CACHE
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, DATA_PATH)
    _CACHE = data
    try:
        import sync_state as _ss
        if hasattr(_ss, "request_instant_sync"):
            _ss.request_instant_sync("link_type_rules")
    except Exception:
        pass


def invalidate_cache() -> None:
    global _CACHE
    _CACHE = None


def _get_saved_group_invite_hash(chat_id: int) -> str:
    """Read saved invite hash for `chat_id` from elisha_rejoin_links.json (mtime-cached)."""
    global _REJOIN_CACHE
    try:
        mtime = REJOIN_LINKS_PATH.stat().st_mtime if REJOIN_LINKS_PATH.is_file() else 0.0
    except OSError:
        mtime = 0.0
    if mtime != _REJOIN_CACHE[0]:
        loaded: dict[str, str] = {}
        if mtime > 0:
            try:
                raw = json.loads(REJOIN_LINKS_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    loaded = {str(k): str(v) for k, v in raw.items() if isinstance(v, str)}
            except Exception:
                loaded = {}
        _REJOIN_CACHE = (mtime, loaded)
    inv_url = _REJOIN_CACHE[1].get(str(int(chat_id)), "")
    return _extract_invite_hash(inv_url)


def _extract_invite_hash(url: str) -> str:
    s = str(url or "").strip()
    if not s:
        return ""
    m = re.search(r"(?:t|telegram|tx)\.(?:me|dog)/(?:\+|joinchat/)([a-zA-Z0-9_-]{5,})", s, re.I)
    return m.group(1) if m else ""


def _get_elisha_miniapp_hosts() -> set[str]:
    global _MINIAPP_HOST_CACHE
    try:
        mtime = MINIAPP_URL_PATH.stat().st_mtime if MINIAPP_URL_PATH.is_file() else 0.0
    except OSError:
        mtime = 0.0
    if mtime != _MINIAPP_HOST_CACHE[0] or not _MINIAPP_HOST_CACHE[1]:
        hosts = {"app.elishaacademy.dpdns.org", "elishaacademy.dpdns.org"}
        for raw in (
            os.getenv("MINIAPP_URL", ""),
            os.getenv("CF_TUNNEL_HOSTNAME", ""),
            MINIAPP_URL_PATH.read_text(encoding="utf-8", errors="ignore").strip() if mtime > 0 else "",
        ):
            h = _extract_host(raw)
            if h and "." in h:
                hosts.add(h)
        _MINIAPP_HOST_CACHE = (mtime, hosts)
    return _MINIAPP_HOST_CACHE[1]


def _supergroup_internal_id(chat_id: int) -> str:
    s = str(int(chat_id))
    if s.startswith("-100") and len(s) > 4:
        return s[4:]
    return ""


def _norm_scope(scope: str) -> str:
    return "bio" if str(scope or "").strip().lower() == "bio" else "chat"


def _default_rules(scope: str) -> dict[str, bool]:
    return dict(DEFAULT_BIO_RULES if _norm_scope(scope) == "bio" else DEFAULT_CHAT_RULES)


def get_rules(chat_id: int, scope: str = "chat") -> dict[str, bool]:
    sc = _norm_scope(scope)
    base = _default_rules(sc)
    entry = _load_store().get(str(int(chat_id)))
    if isinstance(entry, dict) and isinstance(entry.get(sc), dict):
        for k in CAT_KEYS:
            if k in entry[sc]:
                base[k] = bool(entry[sc][k])
    return base


def count_allowed(chat_id: int, scope: str = "chat") -> tuple[int, int]:
    rules = get_rules(chat_id, scope)
    allowed = sum(1 for v in rules.values() if v)
    return allowed, len(CAT_KEYS) - allowed


def toggle_category(chat_id: int, scope: str, cat_key: str) -> bool:
    if cat_key not in CAT_BTN_LABEL:
        return False
    sc = _norm_scope(scope)
    gid = str(int(chat_id))
    rules = get_rules(chat_id, sc)
    new_val = not bool(rules.get(cat_key, False))
    rules[cat_key] = new_val
    store = dict(_load_store())
    entry = dict(store.get(gid) or {})
    entry[sc] = rules
    store[gid] = entry
    _save_store(store)
    return new_val


def apply_preset(chat_id: int, scope: str, preset: str) -> dict[str, bool]:
    sc = _norm_scope(scope)
    gid = str(int(chat_id))
    if preset == "allow_all":
        rules = {k: True for k in CAT_KEYS}
    elif preset == "ban_all":
        rules = {k: False for k in CAT_KEYS}
    elif preset == "study_safe":
        rules = dict(STUDY_SAFE_RULES)
    else:
        rules = _default_rules(sc)
    store = dict(_load_store())
    entry = dict(store.get(gid) or {})
    entry[sc] = rules
    store[gid] = entry
    _save_store(store)
    return rules


def _extract_host(raw_url: str) -> str:
    s = str(raw_url or "").strip().lower().rstrip(".,);!?]}>'\"")
    s = re.sub(r"^[a-z0-9+.-]+://", "", s)
    s = s.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "@" in s:
        s = s.split("@", 1)[-1]
    if ":" in s:
        s = s.split(":", 1)[0]
    if s.startswith("www."):
        s = s[4:]
    return s.strip(".")


def _host_matches(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def classify_url(
    raw_url: str,
    *,
    chat_id: int | None = None,
    chat_username: str | None = None,
    chat_invite_link: str | None = None,
    bot_username: str | None = None,
) -> str:
    """Classify a URL/domain into one of the 20 CAT_KEYS (with Same Group & ELISHA Bot detection)."""
    s = str(raw_url or "").strip().rstrip(".,);!?]}>'\"")
    if not s:
        return "website"

    # Build known ELISHA Bot usernames (dynamic + env + known canonical username)
    elisha_bot_names: set[str] = {"elisha_m_bot"}
    for bn in (bot_username, os.getenv("BOT_USERNAME", "")):
        b_clean = str(bn or "").strip().lstrip("@").lower()
        if b_clean:
            elisha_bot_names.add(b_clean)

    # Build known Same Group identifiers (internal ID, @username, invite hashes)
    internal_cid = _supergroup_internal_id(chat_id) if chat_id is not None else ""
    grp_uname = str(chat_username or "").strip().lstrip("@").lower()
    same_invite_hashes: set[str] = set()
    if chat_invite_link:
        h = _extract_invite_hash(chat_invite_link)
        if h:
            same_invite_hashes.add(h)
    if chat_id is not None:
        sh = _get_saved_group_invite_hash(chat_id)
        if sh:
            same_invite_hashes.add(sh)

    # 1) Telegram URLs (t.me / telegram.me / tx.me)
    m_tg = _TG_URL_RE.match(s)
    if m_tg:
        slug_orig = (m_tg.group(1) or "").strip()
        sub_orig = (m_tg.group(2) or "").strip()
        slug = slug_orig.lower()
        query = (m_tg.group(3) or "").strip().lower()

        # 1A. ELISHA Bot Link (t.me/Elisha_m_bot, t.me/Elisha_m_bot/academy, t.me/Elisha_m_bot?start=...)
        if slug and slug in elisha_bot_names:
            return "elisha_bot"

        # 1B. Same Group Link:
        #     - Private supergroup message/topic link: t.me/c/<internal_cid>/...
        #     - Public group username link: t.me/<chat_username>/...
        #     - Same group invite link: t.me/+<hash> or t.me/joinchat/<hash>
        if slug == "c" and internal_cid and sub_orig == internal_cid:
            return "same_group"
        if grp_uname and slug == grp_uname:
            return "same_group"
        if same_invite_hashes:
            url_hash = _extract_invite_hash(s)
            if url_hash and url_hash in same_invite_hashes:
                return "same_group"

        # 1C. Other Telegram Group/Channel vs Other Telegram Bot
        if slug.startswith("+") or slug in ("joinchat", "c", "addlist", "boost", "share"):
            return "telegram_group"
        if slug.endswith("bot") or "start=" in query or "startapp=" in query or "startattach=" in query:
            return "telegram_bot"
        return "telegram_group"

    # Bare invite link snippet check (without t.me prefix)
    if _TG_INVITE_RE.search(s) and ("t.me" in s.lower() or "telegram" in s.lower() or s.startswith("+") or "joinchat" in s.lower()):
        if same_invite_hashes:
            for sh in same_invite_hashes:
                if sh in s:
                    return "same_group"
        return "telegram_group"

    # 2) ELISHA Academy Mini App host check (e.g. https://app.elishaacademy.dpdns.org)
    host = _extract_host(s)
    if host and any(host == eh or host.endswith("." + eh) for eh in _get_elisha_miniapp_hosts()):
        return "elisha_bot"

    # 3) Scam/phishing keyword check
    if _SCAM_KEYWORD_RE.search(s):
        return "scam_betting"

    if _RAW_IP_URL_RE.match(s):
        return "website"

    if not host:
        return "website"

    if host == "goo.gl" and "/maps" in s.lower():
        return "google_drive"

    for cat_key, domains in _DOMAIN_RULES:
        if _host_matches(host, domains):
            return cat_key

    if host.endswith((".edu", ".edu.in", ".ac.in", ".nic.in")):
        return "education"

    return "website"


def _utf16_slice(text: str, offset: int, length: int) -> str:
    try:
        enc = text.encode("utf-16-le")
        start = max(0, int(offset) * 2)
        end = max(start, start + int(length) * 2)
        return enc[start:end].decode("utf-16-le", errors="ignore")
    except Exception:
        return text[offset:offset + length]


def extract_links_from_text(text: str, entities: list[Any] | None = None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    email_spans: list[str] = []

    def _add(tok: str) -> None:
        clean = str(tok or "").strip().rstrip(".,);!?]}>'\"")
        if not clean or clean.startswith("@"):
            return
        low = clean.lower()
        if low not in seen:
            seen.add(low)
            out.append(clean)

    raw_txt = str(text or "")
    if entities:
        for ent in entities:
            etype = str(getattr(ent, "type", "") or "").lower()
            if etype == "text_link":
                u = getattr(ent, "url", None)
                if u:
                    _add(str(u))
            elif etype == "url":
                _add(_utf16_slice(raw_txt, int(getattr(ent, "offset", 0) or 0), int(getattr(ent, "length", 0) or 0)))
            elif etype == "email":
                email_spans.append(_utf16_slice(raw_txt, int(getattr(ent, "offset", 0) or 0), int(getattr(ent, "length", 0) or 0)))

    scan_txt = raw_txt
    for em in email_spans:
        if em:
            scan_txt = scan_txt.replace(em, " ")
    scan_txt = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", " ", scan_txt)

    for m in _URL_CANDIDATE_RE.finditer(scan_txt):
        tok = m.group(0).rstrip(".,);!?]}>'\"")
        if re.fullmatch(r"\d+(?:\.\d+)+", tok):
            continue
        _add(tok)
    return out


def check_links_allowed(
    chat_id: int,
    text: str,
    entities: list[Any] | None = None,
    *,
    scope: str = "chat",
    fallback_scam_re: re.Pattern[str] | None = None,
    chat_username: str | None = None,
    chat_invite_link: str | None = None,
    bot_username: str | None = None,
) -> tuple[bool, str, str, bool]:
    """Check all links against group rules. Returns (blocked, cat_key, human_label, is_scam)."""
    links = extract_links_from_text(text, entities)
    rules = get_rules(chat_id, scope)

    if not links:
        if scope == "bio" and _TG_INVITE_RE.search(str(text or "")):
            sh = _get_saved_group_invite_hash(chat_id)
            is_same = bool(sh and sh in str(text or ""))
            cat = "same_group" if is_same else "telegram_group"
            if not rules.get(cat, False):
                return True, cat, CAT_HUMAN_LABEL[cat], False
        return False, "", "", False

    first_blocked: tuple[str, str, bool] | None = None
    for url_tok in links:
        cat = classify_url(
            url_tok,
            chat_id=chat_id,
            chat_username=chat_username,
            chat_invite_link=chat_invite_link,
            bot_username=bot_username,
        )
        # Never mark Same Group or ELISHA Bot as scam
        if cat in ("same_group", "elisha_bot"):
            if not rules.get(cat, True):
                if first_blocked is None:
                    first_blocked = (cat, CAT_HUMAN_LABEL[cat], False)
            continue

        is_scam = (cat in SCAM_PRIORITY_CATS) or bool(fallback_scam_re and fallback_scam_re.search(url_tok))
        if is_scam and cat not in ("scam_betting", "adult"):
            if fallback_scam_re and fallback_scam_re.search(url_tok) and not rules.get("scam_betting", False):
                return True, "scam_betting", CAT_HUMAN_LABEL["scam_betting"], True
        if not rules.get(cat, False):
            if is_scam:
                return True, cat, CAT_HUMAN_LABEL.get(cat, "Scam link"), True
            if first_blocked is None:
                first_blocked = (cat, CAT_HUMAN_LABEL.get(cat, "Unauthorized link"), False)

    if first_blocked is not None:
        return True, first_blocked[0], first_blocked[1], first_blocked[2]
    return False, "", "", False


def build_link_types_view(chat_id: int, scope: str = "chat") -> tuple[str, InlineKeyboardMarkup]:
    sc = _norm_scope(scope)
    rules = get_rules(chat_id, sc)
    allowed_n = sum(1 for v in rules.values() if v)
    banned_n = len(CAT_KEYS) - allowed_n

    title = (
        "🧬 <b>Bio Link Types (Allow / Ban)</b>\n<i>More Settings › Checks &amp; Bio Link › Link Types</i>"
        if sc == "bio"
        else "🔗 <b>Link Types (Allow / Ban)</b>\n<i>Anti-Spam › Link Restrictions › Link Types</i>"
    )
    hint = (
        "Tap any category to switch <b>ALLOW ✅</b> ↔ <b>BAN 🚫</b>.\n"
        "• <b>Same Group</b> &amp; <b>ELISHA Bot</b> are <b>ALLOWED ✅</b> by default.\n"
        "• <b>BAN 🚫</b> = Automatically blocked whenever the main guard is ON.\n"
        f"• <b>Status:</b> <code>{allowed_n} Allowed</code> · <code>{banned_n} Banned</code>"
    )
    text = f"{title}\n━━━━━━━━━━━━━━━━━━━━\n{hint}"

    rows: list[list[InlineKeyboardButton]] = []
    pair: list[InlineKeyboardButton] = []
    for key, btn_lbl, _hlbl, _dc, _db, _ds in LINK_CATEGORIES:
        mark = "✅" if rules.get(key, False) else "🚫"
        pair.append(InlineKeyboardButton(f"{mark} {btn_lbl}", callback_data=f"ltr:tog:{sc}:{chat_id}:{key}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    rows.append([
        InlineKeyboardButton("✅ Allow All", callback_data=f"ltr:pre:{sc}:{chat_id}:allow_all"),
        InlineKeyboardButton("🚫 Ban All", callback_data=f"ltr:pre:{sc}:{chat_id}:ban_all"),
    ])
    rows.append([
        InlineKeyboardButton("🎓 Study Safe", callback_data=f"ltr:pre:{sc}:{chat_id}:study_safe"),
        InlineKeyboardButton("↺ Default", callback_data=f"ltr:pre:{sc}:{chat_id}:default"),
    ])
    if sc == "bio":
        rows.append([InlineKeyboardButton("◀️ Back to Checks & Bio Link", callback_data=f"adv:{chat_id}:page:checks")])
    else:
        rows.append([
            InlineKeyboardButton("◀️ Back to Link Restrictions", callback_data=f"link_settings:{chat_id}:open"),
            InlineKeyboardButton("🏠 Dashboard", callback_data=f"settings_group:{chat_id}"),
        ])
    return text, InlineKeyboardMarkup(rows)


async def link_type_rules_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.data or not q.data.startswith("ltr:"):
        return
    parts = q.data.split(":")
    if len(parts) < 4:
        return
    action, sc = parts[1], _norm_scope(parts[2])
    try:
        chat_id = int(parts[3])
    except ValueError:
        await q.answer("Invalid group ID.", show_alert=True)
        return
    user = update.effective_user
    if not user:
        return

    from app.services.settings_rbac_pro import NO_ACCESS_ALERT, can_manage_group_settings, enforce_parent_lock

    if not await can_manage_group_settings(context.bot, chat_id, user.id):
        await q.answer(NO_ACCESS_ALERT, show_alert=True)
        return

    parent_key = "adv:bio_link_detector" if sc == "bio" else "antispam:links"
    parent_lbl = "Bio Link Detector" if sc == "bio" else "Link Restrictions"

    if action == "open":
        await q.answer()
    elif action == "tog" and len(parts) >= 5:
        if not await enforce_parent_lock(context.bot, q, chat_id, parent_key, parent_lbl):
            return
        cat_key = parts[4]
        new_allow = toggle_category(chat_id, sc, cat_key)
        await q.answer(f"{CAT_BTN_LABEL.get(cat_key, cat_key)}: {'✅ ALLOWED' if new_allow else '🚫 BANNED'}")
    elif action == "pre" and len(parts) >= 5:
        if not await enforce_parent_lock(context.bot, q, chat_id, parent_key, parent_lbl):
            return
        preset = parts[4]
        apply_preset(chat_id, sc, preset)
        p_names = {
            "allow_all": "✅ All 20 link types ALLOWED",
            "ban_all": "🚫 All 20 link types BANNED",
            "study_safe": "🎓 Study Safe preset applied (Same Group, ELISHA Bot, YT, Edu, Drive, GitHub allowed)",
            "default": "↺ Default link rules restored (Same Group & ELISHA Bot allowed)",
        }
        await q.answer(p_names.get(preset, "Preset applied!"))
    else:
        await q.answer()
        return

    txt, kb = build_link_types_view(chat_id, sc)
    try:
        await q.edit_message_text(txt, parse_mode="HTML", reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise

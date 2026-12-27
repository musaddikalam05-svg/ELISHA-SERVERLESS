"""
app/handlers/promo_core.py — pure logic for the ELISHA Promo Hub.

Zero telegram imports so every rule can be unit-tested offline.
Schedule maths and button parsing come from app/handlers/promo_recurring_core.py.
"""

from __future__ import annotations

import datetime as dt
import random
import re
from zoneinfo import ZoneInfo

from app.handlers import promo_recurring_core as rc

IST = ZoneInfo("Asia/Kolkata")

MAX_CREATIVES = 20
MAX_NAME = 40
MAX_JITTER_MIN = 120
DEFAULT_MIN_GAP_MIN = 20
ROTATIONS = ("sequential", "random")

DEFAULT_CAMPAIGN = {
    "name": "Untitled",
    "enabled": False,
    "creatives": [],              # [{text_html, media_type, media_file_id}]
    "buttons": [],                # rows, promo_recurring_core rich shape
    "targets": [],                # [{chat_id, thread_id}]
    "all_groups": False,          # True -> every approved ELISHA group, plus `targets`
    "all_channels": False,        # True -> every channel owner registered, plus `targets`
    "rotation": "sequential",
    "next_idx": 0,
    "last_idx": None,
    # schedule
    "hour": 18, "minute": 0,
    "repeat_unit": "day", "repeat_every": 1,
    "weekdays": rc.ALL_WEEKDAYS, "monthdays": rc.ALL_MONTHDAYS,
    "slot_start": None, "slot_end": None,
    "start_date": None, "end_date": None, "base_date": None,
    # behaviour
    "pin": False, "pin_notify": False,
    "delete_last": False,
    "delete_after_min": None,
    "silent": False,
    "heart": True,
    "protect": False,
    "preview": False,
    "jitter_min": 0,
    "max_sends": None,
    "skip_dead": False,
    "track": False,
    # bookkeeping
    "sent_rounds": 0,
    "next_due_ts": None,
    "last_sent_at": None,
    "last_error": None,
}


def new_campaign(name: str = "Untitled") -> dict:
    c = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULT_CAMPAIGN.items()}
    c["name"] = clean_name(name)
    c["base_date"] = dt.datetime.now(IST).date().isoformat()
    return c


def clean_name(name: str) -> str:
    n = " ".join((name or "").split())[:MAX_NAME]
    return n or "Untitled"


def merged(c: dict) -> dict:
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULT_CAMPAIGN.items()}
    out.update(c or {})
    return out


_SPIN_RE = re.compile(r"\{([^{}|]*(?:\|[^{}|]*)+)\}")
_COUNT_RE = re.compile(r"\{days_left:(\d{4}-\d{1,2}-\d{1,2})\}", re.I)
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def has_dynamic(text: str) -> bool:
    t = text or ""
    return bool(_SPIN_RE.search(t) or _COUNT_RE.search(t)
                or any(v in t for v in ("{group}", "{channel}", "{date}", "{day}", "{time}")))


def render_text(text_html: str, *, group: str = "", now: dt.datetime | None = None,
                rng: random.Random | None = None) -> str:
    rng = rng or random
    now = (now or dt.datetime.now(IST)).astimezone(IST)
    out = text_html or ""

    def _count(m):
        try:
            y, mo, d = (int(x) for x in m.group(1).split("-"))
            return str(max(0, (dt.date(y, mo, d) - now.date()).days))
        except ValueError:
            return m.group(0)

    out = _COUNT_RE.sub(_count, out)
    out = _SPIN_RE.sub(lambda m: rng.choice(m.group(1).split("|")), out)
    safe_group = (group or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (out.replace("{group}", safe_group).replace("{channel}", safe_group)
               .replace("{date}", f"{now.day} {now.strftime('%b %Y')}")
               .replace("{day}", _DAYS[now.weekday()])
               .replace("{time}", now.strftime("%I:%M %p").lstrip("0")))


def pick_creative(c: dict, rng: random.Random | None = None):
    rng = rng or random
    cr = c.get("creatives") or []
    if not cr:
        return None, None, c.get("next_idx", 0), c.get("last_idx")
    n = len(cr)
    if c.get("rotation") == "random" and n > 1:
        pool = [i for i in range(n) if i != c.get("last_idx")]
        idx = rng.choice(pool)
        return idx, cr[idx], c.get("next_idx", 0), idx
    idx = (c.get("next_idx") or 0) % n
    return idx, cr[idx], (idx + 1) % n, idx


def next_due(c: dict, after: dt.datetime, rng: random.Random | None = None):
    rng = rng or random
    nxt = rc.next_occurrence(rc.rec_cfg(c), after)
    if nxt is None:
        return None
    j = min(MAX_JITTER_MIN, max(0, int(c.get("jitter_min") or 0)))
    if j:
        nxt = nxt + dt.timedelta(seconds=rng.uniform(0, j * 60))
    return nxt


def gap_ok(last_promo_ts: float | None, now_ts: float, min_gap_min: float) -> bool:
    if not last_promo_ts or min_gap_min <= 0:
        return True
    return now_ts - last_promo_ts >= min_gap_min * 60


def dead_chat(last_human_ts: float | None, last_promo_ts: float | None, seen_any: bool) -> bool:
    if not seen_any or not last_promo_ts:
        return False
    return not last_human_ts or last_human_ts < last_promo_ts


def finished(c: dict) -> bool:
    mx = c.get("max_sends")
    return bool(mx) and (c.get("sent_rounds") or 0) >= mx


def is_sendable(c: dict) -> bool:
    return any((x.get("text_html") or "").strip() or x.get("media_file_id") for x in (c.get("creatives") or []))


def can_activate(c: dict):
    if not is_sendable(c):
        return "Add at least one creative (text or media) first."
    if not (c.get("targets") or c.get("all_groups") or c.get("all_channels")):
        return "Pick at least one group or channel first."
    if rc.next_occurrence(rc.rec_cfg(c), dt.datetime.now(IST)) is None:
        return "Nothing is due in the future — check the days, time slot and end date."
    return None


_URL_RE = re.compile(r"https?://[^\s<>\"']+|t\.me/[^\s<>\"']+", re.I)
_MENTION_RE = re.compile(r"(?<![\w/])@[A-Za-z0-9_]{4,}")
_TAG_RE = re.compile(r"<(/?)([a-zA-Z-]+)([^>]*)>")
_ALLOWED_TAGS = {"b", "i", "u", "s", "a", "code", "pre", "blockquote", "tg-spoiler", "tg-emoji"}


def must_keep(text_html: str) -> set:
    t = text_html or ""
    keep = {u.rstrip(".,);]").lower() for u in _URL_RE.findall(t)}
    keep |= {m.lower() for m in _MENTION_RE.findall(t)}
    return keep


def tags_balanced(h: str) -> bool:
    stack = []
    for m in _TAG_RE.finditer(h or ""):
        closing, name = m.group(1) == "/", m.group(2).lower()
        if name not in _ALLOWED_TAGS:
            return False
        if closing:
            if not stack or stack.pop() != name:
                return False
        else:
            stack.append(name)
    return not stack


def valid_variant(original_html: str, candidate_html: str) -> bool:
    cand = (candidate_html or "").strip()
    if not cand or cand == (original_html or "").strip():
        return False
    if not tags_balanced(cand):
        return False
    low = cand.lower()
    return all(k in low for k in must_keep(original_html))


def parse_variants(raw: str, max_n: int = 8) -> list[str]:
    parts = re.split(r"(?m)^\s*(?:-{3,}|={3,})\s*$", raw or "")
    out = []
    for p in parts:
        p = p.strip()
        p = re.sub(r"^(?:variant|version|option)\s*\d+\s*[:.\-]\s*", "", p, flags=re.I)
        if p:
            out.append(p)
    return out[:max_n]


def schedule_summary(c: dict) -> str:
    unit, every = rc.normalise_repeat(c.get("repeat_unit") or "day", c.get("repeat_every") or 1)
    base = rc.fmt_repeat(unit, every)
    first = rc.fmt_clock(c.get("hour") or 0, c.get("minute") or 0)
    return f"{base} · from {first}"


def pct(a: int, b: int) -> str:
    return f"{a * 100 // b}%" if b else "—"

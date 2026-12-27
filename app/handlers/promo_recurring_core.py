"""app/handlers/promo_recurring_core.py — Standalone schedule maths, button parser & HTML helpers for Promo Hub."""
from __future__ import annotations

import datetime as dt
import html
import re
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

ALL_WEEKDAYS = 0b1111111          # 127 (Mon=bit0 .. Sun=bit6)
ALL_MONTHDAYS = (1 << 31) - 1     # bit0=day 1 .. bit30=day 31
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAILY_CATCHUP_SECONDS = 4 * 3600
LATE_GRACE_SECONDS = 15 * 60
CLEAR = "__CLEAR__"

_VALID_STYLES = {
    "green": "success",
    "success": "success",
    "blue": "primary",
    "primary": "primary",
    "red": "danger",
    "danger": "danger",
}


# ------------------------------------------------------------------------------
# HTML / Custom-emoji / UTF-16 helpers
# ------------------------------------------------------------------------------
_CUSTOM_EMOJI_RE = re.compile(r'<tg-emoji\b[^>]*>(.*?)</tg-emoji>', re.I | re.S)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def has_custom_emoji(text: str) -> bool:
    return bool(re.search(r"<tg-emoji\b", text or "", re.I))


def strip_custom_emoji(text: str) -> str:
    return _CUSTOM_EMOJI_RE.sub(r"\1", text or "")


def plain_from_html(text: str) -> str:
    return html.unescape(_TAG_STRIP_RE.sub("", text or ""))


def u16len(text: str) -> int:
    return len((text or "").encode("utf-16-le")) // 2


# ------------------------------------------------------------------------------
# Repeat / Time / Date formatting & parsing
# ------------------------------------------------------------------------------
def normalise_repeat(unit: str | None, every: int | None) -> tuple[str, int]:
    u = (unit or "day").strip().lower().rstrip("s")
    try:
        n = max(1, int(every or 1))
    except (TypeError, ValueError):
        n = 1
    if u in ("m", "min", "minute"):
        total = max(5, n)
        if total % 10080 == 0:
            return "week", total // 10080
        if total % 1440 == 0:
            return "day", total // 1440
        if total % 60 == 0:
            return "hour", total // 60
        return "minute", total
    if u in ("h", "hr", "hour"):
        if n % 168 == 0:
            return "week", n // 168
        if n % 24 == 0:
            return "day", n // 24
        return "hour", n
    if u in ("d", "day"):
        if n % 7 == 0:
            return "week", n // 7
        return "day", n
    if u in ("w", "wk", "week"):
        return "week", n
    return "day", 1


def interval_minutes(unit: str | None, every: int | None) -> int:
    u, n = normalise_repeat(unit, every)
    mult = {"minute": 1, "hour": 60, "day": 1440, "week": 10080}.get(u, 1440)
    return n * mult


def fmt_minutes(minutes: int | None) -> str:
    if not minutes:
        return "off"
    m = int(minutes)
    if m % 10080 == 0:
        w = m // 10080
        return f"{w} week" + ("s" if w != 1 else "")
    if m % 1440 == 0:
        d = m // 1440
        return f"{d} day" + ("s" if d != 1 else "")
    if m % 60 == 0:
        h = m // 60
        return f"{h} hour" + ("s" if h != 1 else "")
    return f"{m} min"


def fmt_repeat(unit: str, every: int) -> str:
    u, n = normalise_repeat(unit, every)
    if u == "day" and n == 1:
        return "Daily"
    if u == "week" and n == 1:
        return "Weekly"
    if u == "hour" and n == 1:
        return "Every hour"
    return f"Every {n} {u}" + ("s" if n != 1 else "")


def fmt_clock(hour: int, minute: int) -> str:
    h = int(hour) % 24
    m = int(minute) % 60
    suf = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {suf}"


def fmt_dt(d: dt.datetime | None) -> str:
    if d is None:
        return "—"
    loc = d.astimezone(IST) if d.tzinfo else d.replace(tzinfo=IST)
    return f"{loc.day} {loc.strftime('%b')}, {fmt_clock(loc.hour, loc.minute)}"


def fmt_date(iso_str: str | None) -> str:
    if not iso_str:
        return "not set"
    try:
        d = dt.date.fromisoformat(str(iso_str))
        return f"{d.day} {d.strftime('%b %Y')}"
    except ValueError:
        return str(iso_str)


def fmt_slot(start_min: int | None, end_min: int | None) -> str:
    if start_min is None or end_min is None:
        return "Any time"
    return f"{fmt_clock(start_min // 60, start_min % 60)} – {fmt_clock(end_min // 60, end_min % 60)}"


def fmt_weekdays(mask: int) -> str:
    m = int(mask) & ALL_WEEKDAYS
    if m == ALL_WEEKDAYS or m == 0:
        return "Every day"
    if m == 0b0011111:
        return "Mon–Fri"
    if m == 0b1100000:
        return "Sat–Sun"
    return ", ".join(WEEKDAY_NAMES[i][:3] for i in range(7) if (m >> i) & 1)


def toggle_bit(mask: int, idx: int, default_all: int = ALL_WEEKDAYS) -> int:
    new_mask = (int(mask) ^ (1 << int(idx))) & default_all
    return new_mask if new_mask else default_all


def parse_clock(text: str) -> tuple[int, int] | None:
    s = (text or "").strip().lower()
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2) or 0)
    ap = m.group(3)
    if mm < 0 or mm > 59:
        return None
    if ap:
        if hh < 1 or hh > 12:
            return None
        if ap == "am":
            hh = 0 if hh == 12 else hh
        else:
            hh = 12 if hh == 12 else hh + 12
    elif hh < 0 or hh > 23:
        return None
    return hh, mm


def parse_interval(text: str) -> tuple[str | None, int | None, str | None]:
    s = (text or "").strip().lower()
    if s in ("daily", "everyday", "every day"):
        return "day", 1, None
    if s in ("weekly", "every week"):
        return "week", 1, None
    if s in ("hourly", "every hour"):
        return "hour", 1, None
    m = re.fullmatch(r"(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days|w|wk|wks|week|weeks)", s)
    if not m:
        return None, None, "Try formats like <code>30m</code>, <code>3h</code>, <code>2d</code>, or <code>1w</code>."
    val = int(m.group(1))
    raw_u = m.group(2)[0]
    umap = {"m": "minute", "h": "hour", "d": "day", "w": "week"}
    unit = umap[raw_u]
    if unit == "minute" and val < 5:
        return None, None, "Minimum repeat interval is <code>5m</code>."
    if val <= 0 or val > 10000:
        return None, None, "Please enter a reasonable positive number."
    u, n = normalise_repeat(unit, val)
    return u, n, None


def parse_slot(text: str):
    s = (text or "").strip().lower()
    if s in ("clear", "none", "off", "any", "reset", "0"):
        return CLEAR
    parts = re.split(r"\s*(?:-|to|–|—)\s*", s, maxsplit=1)
    if len(parts) != 2:
        return None
    c1, c2 = parse_clock(parts[0]), parse_clock(parts[1])
    if not c1 or not c2:
        return None
    m1 = c1[0] * 60 + c1[1]
    m2 = c2[0] * 60 + c2[1]
    if m2 <= m1:
        return None
    return (m1, m2)


def parse_date(text: str, today: dt.date | None = None):
    today = today or dt.datetime.now(IST).date()
    s = (text or "").strip().lower()
    if s in ("clear", "none", "off", "reset"):
        return CLEAR
    if s == "today":
        return today
    if s in ("tomorrow", "tmrw", "kal"):
        return today + dt.timedelta(days=1)
    # ISO YYYY-MM-DD
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        pass
    # Formats like "9 Nov", "9 Nov 2026", "Nov 9", "09/11/2026"
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    for fmt in ("%d %b", "%d %B", "%b %d", "%B %d"):
        try:
            parsed = dt.datetime.strptime(f"{s} {today.year}", f"{fmt} %Y").date()
            if parsed < today:
                parsed = parsed.replace(year=today.year + 1)
            return parsed
        except ValueError:
            pass
    return None


# ------------------------------------------------------------------------------
# Schedule Engine
# ------------------------------------------------------------------------------
def rec_cfg(c: dict) -> dict:
    return {
        "hour": int(c.get("hour", 18)),
        "minute": int(c.get("minute", 0)),
        "repeat_unit": c.get("repeat_unit", "day"),
        "repeat_every": int(c.get("repeat_every", 1) or 1),
        "weekdays": int(c.get("weekdays", ALL_WEEKDAYS) or ALL_WEEKDAYS),
        "monthdays": int(c.get("monthdays", ALL_MONTHDAYS) or ALL_MONTHDAYS),
        "slot_start": c.get("slot_start"),
        "slot_end": c.get("slot_end"),
        "start_date": c.get("start_date"),
        "end_date": c.get("end_date"),
        "base_date": c.get("base_date"),
    }


def _parse_iso_opt(val: str | None) -> dt.date | None:
    if not val:
        return None
    try:
        return dt.date.fromisoformat(str(val))
    except ValueError:
        return None


def next_occurrence(cfg: dict, after: dt.datetime) -> dt.datetime | None:
    """Compute the next tz-aware IST datetime strictly after `after`, honoring repeat, weekdays, slot & start/end dates."""
    now = after.astimezone(IST) if after.tzinfo else after.replace(tzinfo=IST)
    unit, every = normalise_repeat(cfg.get("repeat_unit"), cfg.get("repeat_every"))
    step_min = interval_minutes(unit, every)
    hour = int(cfg.get("hour", 18)) % 24
    minute = int(cfg.get("minute", 0)) % 60
    weekdays = int(cfg.get("weekdays", ALL_WEEKDAYS) or ALL_WEEKDAYS) & ALL_WEEKDAYS
    if not weekdays:
        weekdays = ALL_WEEKDAYS

    start_date = _parse_iso_opt(cfg.get("start_date"))
    end_date = _parse_iso_opt(cfg.get("end_date"))
    base_date = _parse_iso_opt(cfg.get("base_date")) or start_date or now.date()
    slot_start = cfg.get("slot_start")
    slot_end = cfg.get("slot_end")

    if end_date and now.date() > end_date:
        return None

    # Anchor search date
    search_start_date = max(now.date(), start_date) if start_date else now.date()

    # Case A: Sub-daily intervals (< 1440 min)
    if step_min < 1440:
        for day_offset in range(0, 400):
            d = search_start_date + dt.timedelta(days=day_offset)
            if end_date and d > end_date:
                return None
            if not ((weekdays >> d.weekday()) & 1):
                continue
            day_anchor = dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=IST)
            # Generate slots on day `d`
            # Walk back from day_anchor if slot_start is earlier than anchor
            cur = day_anchor
            while cur.date() == d and (cur - dt.timedelta(minutes=step_min)).date() == d:
                prev_c = cur - dt.timedelta(minutes=step_min)
                if slot_start is not None and (prev_c.hour * 60 + prev_c.minute) < slot_start:
                    break
                if slot_start is None and prev_c < day_anchor:
                    break
                cur = prev_c

            # Step forward across day `d`
            limit_dt = dt.datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=IST)
            while cur <= limit_dt:
                cur_min = cur.hour * 60 + cur.minute
                in_slot = True
                if slot_start is not None and slot_end is not None:
                    in_slot = (slot_start <= cur_min <= slot_end)
                if in_slot and cur > now:
                    return cur
                cur += dt.timedelta(minutes=step_min)
        return None

    # Case B: Daily / Multi-day / Weekly intervals (>= 1440 min)
    step_days = max(1, step_min // 1440)
    for day_offset in range(0, 740):
        d = search_start_date + dt.timedelta(days=day_offset)
        if end_date and d > end_date:
            return None
        if not ((weekdays >> d.weekday()) & 1):
            continue
        if step_days > 1:
            anchor_ref = start_date or base_date
            delta_days = (d - anchor_ref).days
            if delta_days < 0 or (delta_days % step_days != 0):
                continue
        cand = dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=IST)
        if cand > now:
            return cand
    return None


# ------------------------------------------------------------------------------
# Rich Inline Button Parser & Normalizer
# Format per line (&& separates buttons on the same row):
#   Label | https://t.me/... | green
#   Rules | popup:Be kind! && Code | copy:NEET2027
# ------------------------------------------------------------------------------
def normalise_buttons(rows) -> list[list[dict]]:
    if not rows or not isinstance(rows, list):
        return []
    out: list[list[dict]] = []
    for row in rows:
        if not isinstance(row, list):
            continue
        clean_row = []
        for b in row:
            if not isinstance(b, dict):
                continue
            text = str(b.get("text") or "").strip()
            kind = str(b.get("kind") or "url").strip().lower()
            value = str(b.get("value") or "").strip()
            if not text or not value or kind not in ("url", "popup", "copy"):
                continue
            style = _VALID_STYLES.get(str(b.get("style") or "").strip().lower())
            emoji = str(b.get("emoji") or "").strip() or None
            clean_row.append({
                "text": text[:64],
                "kind": kind,
                "value": value,
                "style": style,
                "emoji": emoji,
            })
        if clean_row:
            out.append(clean_row)
    return out


def button_count(rows) -> int:
    return sum(len(r) for r in normalise_buttons(rows))


def buttons_to_source(rows) -> str:
    norm = normalise_buttons(rows)
    if not norm:
        return ""
    rev_style = {"success": "green", "primary": "blue", "danger": "red"}
    lines = []
    for row in norm:
        parts = []
        for b in row:
            val = b["value"]
            if b["kind"] == "popup":
                val = f"popup:{val}"
            elif b["kind"] == "copy":
                val = f"copy:{val}"
            item = f"{b['text']} | {val}"
            if b.get("style"):
                item += f" | {rev_style.get(b['style'], b['style'])}"
            parts.append(item)
        lines.append(" && ".join(parts))
    return "\n".join(lines)


def _utf16_offset_map(text: str) -> dict[int, int]:
    """Map UTF-16 code unit offset -> Python str index."""
    m: dict[int, int] = {}
    u16 = 0
    for idx, ch in enumerate(text):
        m[u16] = idx
        u16 += len(ch.encode("utf-16-le")) // 2
    m[u16] = len(text)
    return m


def parse_buttons(text: str, entities=None) -> tuple[list[list[dict]], list[str]]:
    raw = (text or "").strip()
    if not raw:
        return [], ["Send at least one button line, e.g. <code>Join now | https://t.me/yourgroup | green</code>."]

    # Map starting character index -> custom_emoji_id from Telegram message entities
    emoji_by_char: dict[int, tuple[int, str]] = {}
    if entities:
        omap = _utf16_offset_map(text or "")
        for ent in entities:
            try:
                etype, off, length, ceid = ent
            except Exception:
                continue
            if str(etype) == "custom_emoji" and ceid:
                c_start = omap.get(int(off))
                c_end = omap.get(int(off) + int(length))
                if c_start is not None and c_end is not None:
                    emoji_by_char[c_start] = (c_end, str(ceid))

    rows: list[list[dict]] = []
    errs: list[str] = []
    cursor = 0
    src_full = text or ""

    for line_no, raw_line in enumerate(src_full.splitlines(), start=1):
        line_start = src_full.find(raw_line, cursor)
        if line_start < 0:
            line_start = cursor
        cursor = line_start + len(raw_line) + 1

        line = raw_line.strip()
        if not line:
            continue

        row_btns = []
        seg_cursor = line_start
        for raw_seg in raw_line.split("&&"):
            seg_pos = src_full.find(raw_seg, seg_cursor)
            if seg_pos < 0:
                seg_pos = seg_cursor
            seg_cursor = seg_pos + len(raw_seg) + 2

            seg = raw_seg.strip()
            if not seg:
                continue
            cols = [c.strip() for c in seg.split("|")]
            if len(cols) < 2:
                errs.append(f"Line {line_no}: missing <code>|</code> separator (use <code>Label | https://...</code>).")
                continue

            label = cols[0]
            target = cols[1]
            style = None
            if len(cols) >= 3 and cols[2]:
                style = _VALID_STYLES.get(cols[2].lower())
                if not style:
                    errs.append(f"Line {line_no}: unknown color <code>{html.escape(cols[2])}</code> (use green, blue, or red).")
                    continue

            # Detect leading Telegram custom emoji at the start of the button label
            ceid = None
            lead_idx = src_full.find(label, seg_pos) if label else -1
            if lead_idx in emoji_by_char:
                end_idx, ceid = emoji_by_char[lead_idx]
                stripped = src_full[end_idx : lead_idx + len(label)].strip()
                if stripped:
                    label = stripped

            if not label:
                errs.append(f"Line {line_no}: button label is empty.")
                continue

            low_t = target.lower()
            if low_t.startswith("popup:"):
                val = target[6:].strip()
                if not val:
                    errs.append(f"Line {line_no}: popup text is empty.")
                    continue
                row_btns.append({"text": label[:64], "kind": "popup", "value": val[:200], "style": style, "emoji": ceid})
            elif low_t.startswith("copy:"):
                val = target[5:].strip()
                if not val:
                    errs.append(f"Line {line_no}: copy text is empty.")
                    continue
                row_btns.append({"text": label[:64], "kind": "copy", "value": val[:256], "style": style, "emoji": ceid})
            else:
                url = target
                if url.startswith("@") and len(url) > 4:
                    url = "https://t.me/" + url[1:]
                elif url.lower().startswith("t.me/"):
                    url = "https://" + url
                if not re.match(r"^https?://\S+$", url, re.I) and not url.lower().startswith("tg://"):
                    errs.append(f"Line {line_no}: invalid link <code>{html.escape(target[:40])}</code>.")
                    continue
                row_btns.append({"text": label[:64], "kind": "url", "value": url, "style": style, "emoji": ceid})

        if row_btns:
            rows.append(row_btns)

    if not rows and not errs:
        errs.append("No valid buttons found.")
    return rows, errs

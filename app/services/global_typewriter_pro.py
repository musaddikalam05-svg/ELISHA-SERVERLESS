# -*- coding: utf-8 -*-
"""app/services/global_typewriter_pro.py — ELISHA Global Typewriter Animation Engine (v121.0).

Animates EVERY outgoing ELISHA message automatically (notifications, Quiet Mode, Night Mode,
Day/Class Mode, Total Silence, Group AI, Ban/Mute/Unmute/Kick, Bio Link alerts, Welcome,
Yakeen Announcements, Quizzes & Photo/Media Captions) without editing individual handlers!

Smart Dual-Mode Engine:
  - Short messages (<= char_threshold visible chars, default 45):
      Literally 1 character by 1 character (grapheme-safe for emojis, flags & Hindi matras).
  - Longer messages (> char_threshold visible chars):
      1 word by 1 word reveal (smoothly paced to avoid Telegram FloodWait on huge posts).
  - 100% HTML-Tag-Aware Slicer:
      Every intermediate frame auto-closes open tags (<b>, <i>, <a>, <blockquote>, <code>, etc.)
      and keeps <tg-emoji> and &amp; entities atomic — zero broken tags or BadRequest errors!
  - Non-Blocking & Conflict-Free:
      Immediately returns the real `Message` object so callers can pin, save `message_id`, or
      attach keyboards without delay. External `edit_message_text` / `delete_message` cancels
      any active animation cleanly; external `edit_message_reply_markup` updates final markup!
  - Owner Control Panel: `/anim` (alias `/typewriter`) in Owner DM.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import html as _html_mod
import json
import logging
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from app.config.owners import is_owner_user as _elisha_is_owner

logger = logging.getLogger("elisha.global_typewriter")

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "data" / "global_typewriter_config.json"

_SKIP_TYPEWRITER: contextvars.ContextVar[bool] = contextvars.ContextVar("elisha_skip_typewriter", default=False)

_HOOKS_INSTALLED = False
_ORIG_BOT_METHODS: dict[str, Any] = {}

_ACTIVE_ANIMS: dict[tuple[int, int], dict[str, Any]] = {}
_CHAT_ACTIVE_KEY: dict[int, tuple[int, int]] = {}
_CHAT_FLOOD_UNTIL: dict[int, float] = {}
_GLOBAL_ANIM_SEM = asyncio.Semaphore(10)

SPEED_PRESETS: dict[str, tuple[str, float]] = {
    "fast": ("⚡ Fast (0.09s)", 0.09),
    "smooth": ("✨ Smooth (0.14s)", 0.14),
    "cinematic": ("🐢 Cinematic (0.22s)", 0.22),
}
MODE_OPTIONS = ("auto", "char", "word")
MODE_LABELS = {
    "auto": "Auto (1-by-1 Char → 1-by-1 Word)",
    "char": "Always 1-by-1 Char",
    "word": "Always 1-by-1 Word",
}
SCOPE_OPTIONS = ("all", "groups", "dm")
SCOPE_LABELS = {
    "all": "All Chats (Groups + DM)",
    "groups": "Groups Only",
    "dm": "Private DM Only",
}
CURSOR_OPTIONS = ("▌", "▍", "✨", "")
THRESHOLD_OPTIONS = (30, 45, 60, 80)

_CFG_CACHE: dict[str, Any] | None = None


def _default_cfg() -> dict[str, Any]:
    env_off = os.environ.get("ELISHA_GLOBAL_ANIM", "1").strip().lower() in ("0", "false", "off", "no")
    return {
        "enabled": not env_off,
        "scope": "all",
        "mode": "auto",
        "speed": "smooth",
        "cursor": "▌",
        "char_threshold": 45,
        "captions_enabled": True,
        "max_edits_group": 22,
        "max_edits_dm": 30,
    }


def _request_vault_sync(reason: str = "global_typewriter") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def load_typewriter_config() -> dict[str, Any]:
    global _CFG_CACHE
    if _CFG_CACHE is not None:
        return _CFG_CACHE
    cfg = _default_cfg()
    try:
        if CONFIG_FILE.is_file():
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
    except Exception:
        pass
    _CFG_CACHE = cfg
    return cfg


def save_typewriter_config(cfg: dict[str, Any]) -> dict[str, Any]:
    global _CFG_CACHE
    _CFG_CACHE = dict(cfg)
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_CFG_CACHE, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, CONFIG_FILE)
        _request_vault_sync("global_typewriter_cfg")
    except Exception:
        pass
    return _CFG_CACHE


@contextlib.contextmanager
def skip_global_typewriter():
    tok = _SKIP_TYPEWRITER.set(True)
    try:
        yield
    finally:
        _SKIP_TYPEWRITER.reset(tok)


def is_message_animating(chat_id: int, message_id: int) -> bool:
    return (int(chat_id), int(message_id)) in _ACTIVE_ANIMS


def get_animating_final_text(chat_id: int, message_id: int) -> str | None:
    st = _ACTIVE_ANIMS.get((int(chat_id), int(message_id)))
    return str(st.get("final_text")) if isinstance(st, dict) and st.get("final_text") is not None else None


def split_graphemes(text: str) -> list[str]:
    """Split text into intact visual characters (keeps emojis, ZWJ, flags, Hindi matras together)."""
    s = str(text or "")
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        cp = ord(ch)
        if 0x1F1E6 <= cp <= 0x1F1FF and (i + 1) < n and 0x1F1E6 <= ord(s[i + 1]) <= 0x1F1FF:
            out.append(s[i : i + 2])
            i += 2
            continue
        buf = [ch]
        i += 1
        while i < n:
            nxt = s[i]
            ncp = ord(nxt)
            cat = unicodedata.category(nxt)
            if (
                cat in ("Mn", "Mc", "Me")
                or nxt in ("\ufe0f", "\ufe0e", "\u20e3")
                or (0x1F3FB <= ncp <= 0x1F3FF)
                or (0xE0020 <= ncp <= 0xE007F)
            ):
                buf.append(nxt)
                i += 1
            elif nxt == "\u200d" and (i + 1) < n:
                buf.append(nxt)
                buf.append(s[i + 1])
                i += 2
            else:
                break
        out.append("".join(buf))
    return out


_HTML_TOKEN_RE = re.compile(
    r"(<tg-emoji\b[^>]*>.*?</tg-emoji>|<[^>]+>|&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z]+);)",
    re.DOTALL,
)
_VOID_TAGS = {"br", "hr", "img"}


def _tokenize_html(html_text: str) -> list[tuple[str, str, str]]:
    tokens: list[tuple[str, str, str]] = []
    pos = 0
    s = str(html_text or "")
    for m in _HTML_TOKEN_RE.finditer(s):
        if m.start() > pos:
            chunk = s[pos : m.start()]
            for g in split_graphemes(chunk):
                tokens.append(("vis", g, g))
        tok = m.group(0)
        if tok.lower().startswith("<tg-emoji"):
            tokens.append(("vis", "✨", tok))
        elif tok.startswith("&") and tok.endswith(";"):
            tokens.append(("vis", _html_mod.unescape(tok) or " ", tok))
        elif tok.startswith("</"):
            tname = tok[2:-1].strip().split()[0].lower() if tok[2:-1].strip() else ""
            tokens.append(("close", tname, tok))
        elif tok.startswith("<") and tok.endswith(">"):
            inner = tok[1:-1].strip()
            tname = inner.split()[0].rstrip("/").lower() if inner else ""
            if tname and tname not in _VOID_TAGS and not inner.endswith("/"):
                tokens.append(("open", tname, tok))
            else:
                tokens.append(("raw", tname, tok))
        else:
            for g in split_graphemes(tok):
                tokens.append(("vis", g, g))
        pos = m.end()
    if pos < len(s):
        for g in split_graphemes(s[pos:]):
            tokens.append(("vis", g, g))
    return tokens


def _slice_html_tokens(
    tokens: list[tuple[str, str, str]],
    vis_limit: int,
    *,
    cursor: str = "▌",
    max_len: int = 4090,
) -> str:
    out: list[str] = []
    stack: list[str] = []
    seen_vis = 0
    for kind, val, raw in tokens:
        if kind == "open":
            if seen_vis >= vis_limit:
                break
            out.append(raw)
            stack.append(val)
        elif kind == "close":
            if stack and val in stack:
                while stack:
                    popped = stack.pop()
                    out.append(f"</{popped}>")
                    if popped == val:
                        break
            if seen_vis >= vis_limit:
                break
        elif kind == "raw":
            if seen_vis >= vis_limit:
                break
            out.append(raw)
        else:
            if seen_vis >= vis_limit:
                break
            out.append(raw)
            seen_vis += 1

    if cursor:
        out.append(cursor)
    while stack:
        out.append(f"</{stack.pop()}>")

    frame = "".join(out)
    if len(frame) > max_len:
        return ""
    return frame


def _compute_word_end_indices(vis_units: list[str]) -> list[int]:
    ends: list[int] = []
    n = len(vis_units)
    in_word = False
    for idx, ch in enumerate(vis_units, start=1):
        is_ws = (not ch.strip())
        if not is_ws:
            in_word = True
        elif in_word:
            ends.append(idx - 1)
            in_word = False
    if in_word:
        ends.append(n)
    return ends


def _sample_cut_indices(candidates: list[int], budget: int, *, exact_prefix: int = 10) -> list[int]:
    if len(candidates) <= budget:
        return candidates
    budget = max(2, int(budget))
    p1_n = min(exact_prefix, max(3, budget // 2))
    phase1 = candidates[:p1_n]
    rem = candidates[p1_n:]
    rem_slots = max(1, budget - len(phase1))
    phase2: list[int] = []
    if rem:
        for k in range(1, rem_slots + 1):
            frac = k / float(rem_slots)
            pos = min(len(rem) - 1, max(0, int(round(frac * (len(rem) - 1)))))
            val = rem[pos]
            if not phase2 or val > phase2[-1]:
                phase2.append(val)
    return phase1 + phase2


def _strip_markdown_for_preview(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\\([_*\[\]()~`>#+\-=|{}.!])", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = s.replace("```", "").replace("`", "").replace("**", "").replace("__", "").replace("~~", "")
    return s


def build_typewriter_plan(
    full_text: str,
    *,
    parse_mode: str | None = None,
    mode: str = "auto",
    char_threshold: int = 45,
    max_edits: int = 22,
    cursor: str = "▌",
    max_len: int = 4090,
) -> tuple[list[str], str | None, str]:
    raw = str(full_text or "")
    if not raw.strip():
        return [], parse_mode, "none"

    pm_low = str(parse_mode or "").strip().lower()
    is_html = pm_low == "html"
    is_md = "markdown" in pm_low

    if is_html:
        tokens = _tokenize_html(raw)
        vis_units = [val for kind, val, _ in tokens if kind == "vis"]
        frame_pm: str | None = "HTML"
    elif is_md:
        plain = _strip_markdown_for_preview(raw)
        tokens = []
        vis_units = split_graphemes(plain)
        frame_pm = None
    else:
        tokens = []
        vis_units = split_graphemes(raw)
        frame_pm = None

    non_ws_indices = [idx for idx, g in enumerate(vis_units, start=1) if g.strip()]
    total_non_ws = len(non_ws_indices)
    if total_non_ws < 2:
        return [], parse_mode, "none"

    eff_mode = str(mode or "auto").lower()
    if eff_mode == "auto":
        eff_mode = "char" if total_non_ws <= int(char_threshold) else "word"

    if eff_mode == "char":
        candidates = non_ws_indices[:-1]
        chosen = _sample_cut_indices(candidates, max_edits, exact_prefix=min(16, max_edits))
    else:
        word_ends = _compute_word_end_indices(vis_units)
        if len(word_ends) <= 1:
            candidates = non_ws_indices[:-1]
            chosen = _sample_cut_indices(candidates, max_edits, exact_prefix=10)
            eff_mode = "char"
        else:
            candidates = word_ends[:-1]
            chosen = _sample_cut_indices(candidates, max_edits, exact_prefix=min(12, max_edits))

    if not chosen:
        return [], parse_mode, "none"

    frames: list[str] = []
    last_frame = ""
    for cut in chosen:
        if is_html:
            fr = _slice_html_tokens(tokens, cut, cursor=cursor, max_len=max_len)
        else:
            body = "".join(vis_units[:cut])
            if len(body) + len(cursor) > max_len:
                body = body[: max_len - len(cursor)]
            fr = f"{body}{cursor}"
        if fr and fr != last_frame and fr != raw:
            frames.append(fr)
            last_frame = fr

    return frames, frame_pm, eff_mode


def cancel_active_animation(chat_id: int, message_id: int) -> None:
    key = (int(chat_id), int(message_id))
    st = _ACTIVE_ANIMS.pop(key, None)
    if isinstance(st, dict):
        st["cancelled"] = True
        task = st.get("task")
        if task is not None and not task.done():
            task.cancel()
        if _CHAT_ACTIVE_KEY.get(int(chat_id)) == key:
            _CHAT_ACTIVE_KEY.pop(int(chat_id), None)


def update_active_animation_markup(chat_id: int, message_id: int, reply_markup: Any) -> None:
    key = (int(chat_id), int(message_id))
    st = _ACTIVE_ANIMS.get(key)
    if isinstance(st, dict):
        st["reply_markup"] = reply_markup


async def _snap_existing_chat_animation(bot, chat_id: int) -> None:
    cid = int(chat_id)
    prev_key = _CHAT_ACTIVE_KEY.get(cid)
    if prev_key is None:
        return
    prev_st = _ACTIVE_ANIMS.pop(prev_key, None)
    _CHAT_ACTIVE_KEY.pop(cid, None)
    if not isinstance(prev_st, dict):
        return
    prev_st["cancelled"] = True
    t = prev_st.get("task")
    if t is not None and not t.done():
        t.cancel()
    asyncio.create_task(_deliver_final_state(bot, prev_st), name=f"tw-snap-{cid}-{prev_key[1]}")


async def _deliver_final_state(bot, state: dict[str, Any]) -> None:
    cid = int(state["chat_id"])
    mid = int(state["message_id"])
    is_caption = bool(state.get("is_caption"))
    final_text = state["final_text"]
    final_pm = state.get("final_parse_mode")
    final_entities = state.get("final_entities")
    rm = state.get("reply_markup")
    lpo = state.get("link_preview_options")
    dwpp = state.get("disable_web_page_preview")
    biz_id = state.get("business_connection_id")

    orig_edit_txt = _ORIG_BOT_METHODS.get("edit_message_text")
    orig_edit_cap = _ORIG_BOT_METHODS.get("edit_message_caption")

    kw: dict[str, Any] = {"chat_id": cid, "message_id": mid}
    if rm is not None:
        kw["reply_markup"] = rm
    if final_pm is not None:
        kw["parse_mode"] = final_pm
    if biz_id is not None:
        kw["business_connection_id"] = biz_id

    if is_caption:
        kw["caption"] = final_text
        if final_entities is not None:
            kw["caption_entities"] = final_entities
        fn = orig_edit_cap or bot.edit_message_caption
    else:
        kw["text"] = final_text
        if final_entities is not None:
            kw["entities"] = final_entities
        if lpo is not None:
            kw["link_preview_options"] = lpo
        elif dwpp is not None:
            kw["disable_web_page_preview"] = dwpp
        fn = orig_edit_txt or bot.edit_message_text

    tok = _SKIP_TYPEWRITER.set(True)
    try:
        try:
            await fn(bot, **kw) if fn in (orig_edit_txt, orig_edit_cap) else await fn(**kw)
        except RetryAfter as exc:
            wait_s = min(4.0, max(0.5, float(getattr(exc, "retry_after", 1.5) or 1.5)))
            _CHAT_FLOOD_UNTIL[cid] = time.monotonic() + max(30.0, wait_s + 15.0)
            await asyncio.sleep(wait_s)
            with contextlib.suppress(Exception):
                await fn(bot, **kw) if fn in (orig_edit_txt, orig_edit_cap) else await fn(**kw)
        except BadRequest as exc:
            low = str(exc).lower()
            if "message is not modified" in low or "message to edit not found" in low:
                return
            kw.pop("parse_mode", None)
            with contextlib.suppress(Exception):
                await fn(bot, **kw) if fn in (orig_edit_txt, orig_edit_cap) else await fn(**kw)
        except Exception:
            pass
    finally:
        _SKIP_TYPEWRITER.reset(tok)


async def _run_typewriter_task(bot, state: dict[str, Any], frames: list[str], frame_pm: str | None, delay: float) -> None:
    cid = int(state["chat_id"])
    mid = int(state["message_id"])
    key = (cid, mid)
    is_caption = bool(state.get("is_caption"))
    orig_edit_txt = _ORIG_BOT_METHODS.get("edit_message_text")
    orig_edit_cap = _ORIG_BOT_METHODS.get("edit_message_caption")
    fn = (orig_edit_cap or bot.edit_message_caption) if is_caption else (orig_edit_txt or bot.edit_message_text)
    use_unbound = fn in (orig_edit_txt, orig_edit_cap)

    try:
        async with _GLOBAL_ANIM_SEM:
            for fr in frames[1:]:
                if state.get("cancelled"):
                    return
                await asyncio.sleep(delay)
                if state.get("cancelled"):
                    return

                kw: dict[str, Any] = {"chat_id": cid, "message_id": mid}
                if state.get("reply_markup") is not None:
                    kw["reply_markup"] = state["reply_markup"]
                if frame_pm is not None:
                    kw["parse_mode"] = frame_pm
                if state.get("business_connection_id") is not None:
                    kw["business_connection_id"] = state["business_connection_id"]

                if is_caption:
                    kw["caption"] = fr
                else:
                    kw["text"] = fr
                    if state.get("link_preview_options") is not None:
                        kw["link_preview_options"] = state["link_preview_options"]
                    elif state.get("disable_web_page_preview") is not None:
                        kw["disable_web_page_preview"] = state["disable_web_page_preview"]

                tok = _SKIP_TYPEWRITER.set(True)
                try:
                    if use_unbound:
                        await fn(bot, **kw)
                    else:
                        await fn(**kw)
                except RetryAfter as exc:
                    wait_s = min(3.0, max(0.3, float(getattr(exc, "retry_after", 1.5) or 1.5)))
                    _CHAT_FLOOD_UNTIL[cid] = time.monotonic() + max(30.0, wait_s + 15.0)
                    await asyncio.sleep(wait_s)
                    break
                except BadRequest as exc:
                    low = str(exc).lower()
                    if "message is not modified" in low:
                        continue
                    if "message to edit not found" in low:
                        return
                    continue
                except (Forbidden, TelegramError):
                    break
                except Exception:
                    break
                finally:
                    _SKIP_TYPEWRITER.reset(tok)

            if state.get("cancelled"):
                return
            await asyncio.sleep(min(0.10, delay))
            if state.get("cancelled"):
                return
            await _deliver_final_state(bot, state)
    except asyncio.CancelledError:
        return
    finally:
        if _ACTIVE_ANIMS.get(key) is state:
            _ACTIVE_ANIMS.pop(key, None)
        if _CHAT_ACTIVE_KEY.get(cid) == key:
            _CHAT_ACTIVE_KEY.pop(cid, None)


def _should_animate_chat(chat_id: Any, cfg: dict[str, Any]) -> bool:
    if not cfg.get("enabled", True):
        return False
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return False
    scope = str(cfg.get("scope") or "all").lower()
    if scope == "groups" and cid >= 0:
        return False
    if scope == "dm" and cid < 0:
        return False
    if time.monotonic() < _CHAT_FLOOD_UNTIL.get(cid, 0.0):
        return False
    return True


def _text_looks_preanimated_or_status(txt: str) -> bool:
    s = str(txt or "").strip()
    if not s:
        return True
    if s.endswith(("▌", "▍", "▎")):
        return True
    return False


def _extract_arg(args: tuple, kwargs: dict, name: str, pos: int):
    if name in kwargs:
        return kwargs[name], True
    if len(args) > pos:
        return args[pos], False
    return None, False


def _replace_arg(args: tuple, kwargs: dict, name: str, pos: int, new_val: Any) -> tuple[tuple, dict]:
    if name in kwargs:
        nk = dict(kwargs)
        nk[name] = new_val
        return args, nk
    al = list(args)
    if len(al) > pos:
        al[pos] = new_val
        return tuple(al), dict(kwargs)
    nk = dict(kwargs)
    nk[name] = new_val
    return args, nk


def install_global_typewriter_hooks() -> bool:
    global _HOOKS_INSTALLED
    if _HOOKS_INSTALLED:
        return True

    for mname in (
        "send_message",
        "send_photo",
        "send_video",
        "send_animation",
        "send_document",
        "edit_message_text",
        "edit_message_caption",
        "edit_message_reply_markup",
        "delete_message",
    ):
        fn = getattr(Bot, mname, None)
        if fn is not None:
            _ORIG_BOT_METHODS[mname] = fn

    orig_send_msg = _ORIG_BOT_METHODS["send_message"]

    async def _tw_send_message(self, *args, **kwargs):
        if _SKIP_TYPEWRITER.get():
            return await orig_send_msg(self, *args, **kwargs)
        if kwargs.get("business_connection_id"):
            return await orig_send_msg(self, *args, **kwargs)

        cfg = load_typewriter_config()
        chat_id, _ = _extract_arg(args, kwargs, "chat_id", 0)
        text_val, _ = _extract_arg(args, kwargs, "text", 1)

        if not isinstance(text_val, str) or not _should_animate_chat(chat_id, cfg) or _text_looks_preanimated_or_status(text_val):
            return await orig_send_msg(self, *args, **kwargs)

        cid = int(chat_id)
        is_grp = cid < 0
        max_edits = int(cfg.get("max_edits_group", 22) if is_grp else cfg.get("max_edits_dm", 30))
        _, delay = SPEED_PRESETS.get(str(cfg.get("speed") or "smooth"), SPEED_PRESETS["smooth"])
        parse_mode = kwargs.get("parse_mode")

        frames, frame_pm, _eff_mode = build_typewriter_plan(
            text_val,
            parse_mode=parse_mode,
            mode=str(cfg.get("mode") or "auto"),
            char_threshold=int(cfg.get("char_threshold", 45)),
            max_edits=max_edits,
            cursor=str(cfg.get("cursor", "▌")),
            max_len=4090,
        )
        if not frames:
            return await orig_send_msg(self, *args, **kwargs)

        await _snap_existing_chat_animation(self, cid)

        f0_args, f0_kwargs = _replace_arg(args, kwargs, "text", 1, frames[0])
        f0_kwargs.pop("entities", None)
        if frame_pm is None:
            f0_kwargs.pop("parse_mode", None)
        else:
            f0_kwargs["parse_mode"] = frame_pm

        try:
            sent = await orig_send_msg(self, *f0_args, **f0_kwargs)
        except BadRequest:
            return await orig_send_msg(self, *args, **kwargs)

        if sent is None or getattr(sent, "message_id", None) is None:
            return sent

        mid = int(sent.message_id)
        key = (cid, mid)
        state = {
            "chat_id": cid,
            "message_id": mid,
            "is_caption": False,
            "final_text": text_val,
            "final_parse_mode": parse_mode,
            "final_entities": kwargs.get("entities"),
            "reply_markup": kwargs.get("reply_markup"),
            "link_preview_options": kwargs.get("link_preview_options"),
            "disable_web_page_preview": kwargs.get("disable_web_page_preview"),
            "business_connection_id": kwargs.get("business_connection_id"),
            "cancelled": False,
            "task": None,
        }
        _ACTIVE_ANIMS[key] = state
        _CHAT_ACTIVE_KEY[cid] = key
        state["task"] = asyncio.create_task(
            _run_typewriter_task(self, state, frames, frame_pm, delay),
            name=f"elisha-tw-{cid}-{mid}",
        )
        return sent

    Bot.send_message = _tw_send_message  # type: ignore[method-assign]

    for media_m in ("send_photo", "send_video", "send_animation", "send_document"):
        orig_media = _ORIG_BOT_METHODS.get(media_m)
        if orig_media is None:
            continue

        async def _tw_send_media(self, *args, __orig=orig_media, **kwargs):
            if _SKIP_TYPEWRITER.get() or kwargs.get("business_connection_id"):
                return await __orig(self, *args, **kwargs)
            cfg = load_typewriter_config()
            if not cfg.get("captions_enabled", True):
                return await __orig(self, *args, **kwargs)

            chat_id, _ = _extract_arg(args, kwargs, "chat_id", 0)
            cap_val = kwargs.get("caption")
            if not isinstance(cap_val, str) or not _should_animate_chat(chat_id, cfg) or _text_looks_preanimated_or_status(cap_val):
                return await __orig(self, *args, **kwargs)

            cid = int(chat_id)
            is_grp = cid < 0
            max_edits = int(cfg.get("max_edits_group", 22) if is_grp else cfg.get("max_edits_dm", 30))
            _, delay = SPEED_PRESETS.get(str(cfg.get("speed") or "smooth"), SPEED_PRESETS["smooth"])
            parse_mode = kwargs.get("parse_mode")

            frames, frame_pm, _ = build_typewriter_plan(
                cap_val,
                parse_mode=parse_mode,
                mode=str(cfg.get("mode") or "auto"),
                char_threshold=int(cfg.get("char_threshold", 45)),
                max_edits=min(max_edits, 18),
                cursor=str(cfg.get("cursor", "▌")),
                max_len=1018,
            )
            if not frames:
                return await __orig(self, *args, **kwargs)

            await _snap_existing_chat_animation(self, cid)

            f0_kwargs = dict(kwargs)
            f0_kwargs["caption"] = frames[0]
            f0_kwargs.pop("caption_entities", None)
            if frame_pm is None:
                f0_kwargs.pop("parse_mode", None)
            else:
                f0_kwargs["parse_mode"] = frame_pm

            try:
                sent = await __orig(self, *args, **f0_kwargs)
            except BadRequest:
                return await __orig(self, *args, **kwargs)

            if sent is None or getattr(sent, "message_id", None) is None:
                return sent

            mid = int(sent.message_id)
            key = (cid, mid)
            state = {
                "chat_id": cid,
                "message_id": mid,
                "is_caption": True,
                "final_text": cap_val,
                "final_parse_mode": parse_mode,
                "final_entities": kwargs.get("caption_entities"),
                "reply_markup": kwargs.get("reply_markup"),
                "business_connection_id": kwargs.get("business_connection_id"),
                "cancelled": False,
                "task": None,
            }
            _ACTIVE_ANIMS[key] = state
            _CHAT_ACTIVE_KEY[cid] = key
            state["task"] = asyncio.create_task(
                _run_typewriter_task(self, state, frames, frame_pm, delay),
                name=f"elisha-tw-cap-{cid}-{mid}",
            )
            return sent

        setattr(Bot, media_m, _tw_send_media)

    for cancel_m in ("edit_message_text", "edit_message_caption", "delete_message"):
        orig_cm = _ORIG_BOT_METHODS.get(cancel_m)
        if orig_cm is None:
            continue

        async def _tw_cancel_wrap(self, *args, __orig=orig_cm, __m=cancel_m, **kwargs):
            if not _SKIP_TYPEWRITER.get():
                cid = kwargs.get("chat_id")
                mid = kwargs.get("message_id")
                if __m == "delete_message":
                    if cid is None and len(args) > 0:
                        cid = args[0]
                    if mid is None and len(args) > 1:
                        mid = args[1]
                if cid is not None and mid is not None:
                    with contextlib.suppress(Exception):
                        cancel_active_animation(int(cid), int(mid))
            return await __orig(self, *args, **kwargs)

        setattr(Bot, cancel_m, _tw_cancel_wrap)

    orig_erm = _ORIG_BOT_METHODS.get("edit_message_reply_markup")
    if orig_erm is not None:
        async def _tw_erm_wrap(self, *args, **kwargs):
            if not _SKIP_TYPEWRITER.get():
                cid = kwargs.get("chat_id")
                mid = kwargs.get("message_id")
                if cid is not None and mid is not None and "reply_markup" in kwargs:
                    with contextlib.suppress(Exception):
                        update_active_animation_markup(int(cid), int(mid), kwargs.get("reply_markup"))
            return await orig_erm(self, *args, **kwargs)

        Bot.edit_message_reply_markup = _tw_erm_wrap  # type: ignore[method-assign]

    _HOOKS_INSTALLED = True
    print("✨ ELISHA Global Typewriter Engine v121.0 LIVE (1-by-1 Char for short · 1-by-1 Word for long · All Notifications & Captions!)", flush=True)
    return True


def _render_anim_panel(note: str = "") -> tuple[str, InlineKeyboardMarkup]:
    cfg = load_typewriter_config()
    en = bool(cfg.get("enabled", True))
    cap_en = bool(cfg.get("captions_enabled", True))
    mode = str(cfg.get("mode") or "auto")
    scope = str(cfg.get("scope") or "all")
    speed = str(cfg.get("speed") or "smooth")
    cursor = str(cfg.get("cursor", "▌"))
    thr = int(cfg.get("char_threshold", 45))

    sp_lbl = SPEED_PRESETS.get(speed, SPEED_PRESETS["smooth"])[0]
    cur_lbl = f"<code>{cursor}</code>" if cursor else "<code>None</code>"

    lines = [
        "⌨️ <b>ELISHA GLOBAL TYPEWRITER ANIMATION STUDIO (v121.0)</b>",
        "━━━━━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Global Status:</b> {'🟢 ON (Active Everywhere)' if en else '🔴 OFF'}",
        f"• <b>Typing Mode:</b> <code>{MODE_LABELS.get(mode, mode)}</code>",
        f"• <b>Short → Word Switch:</b> <code>≤ {thr} chars = 1-by-1 Char · &gt; {thr} = 1-by-1 Word</code>",
        f"• <b>Speed:</b> <code>{sp_lbl}</code>",
        f"• <b>Cursor:</b> {cur_lbl}",
        f"• <b>Photo/Banner Captions (Night/Day Mode):</b> {'🟢 ON' if cap_en else '🔴 OFF'}",
        f"• <b>Active Scope:</b> <code>{SCOPE_LABELS.get(scope, scope)}</code>",
        f"• <b>Running Animations Right Now:</b> <code>{len(_ACTIVE_ANIMS)}</code>",
        "",
        "<i>Covers Quiet Mode, Night Mode, Class Mode, Total Silence, Group AI, Ban/Mute/Unmute, Bio Link alerts, Welcome &amp; all notifications automatically.</i>",
    ]
    if note:
        lines.append(f"\n{note}")

    kb = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"Status: {'🟢 ON' if en else '🔴 OFF'}", callback_data="twanim:tog"),
            InlineKeyboardButton(f"🖼️ Captions: {'🟢 ON' if cap_en else '🔴 OFF'}", callback_data="twanim:cap"),
        ],
        [
            InlineKeyboardButton(f"🎛 Mode: {mode.upper()}", callback_data="twanim:mode"),
            InlineKeyboardButton(f"⚡ {sp_lbl}", callback_data="twanim:speed"),
        ],
        [
            InlineKeyboardButton(f"📏 Switch: {thr} chars", callback_data="twanim:thr"),
            InlineKeyboardButton(f"✏️ Cursor: {cursor or 'None'}", callback_data="twanim:cur"),
        ],
        [
            InlineKeyboardButton(f"🌐 Scope: {scope.upper()}", callback_data="twanim:scope"),
        ],
        [
            InlineKeyboardButton("🧪 Test 1-by-1 Char", callback_data="twanim:test_char"),
            InlineKeyboardButton("🧪 Test 1-by-1 Word", callback_data="twanim:test_word"),
        ],
    ])
    return "\n".join(lines), kb


async def anim_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or not chat or not _elisha_is_owner(user.id):
        return
    if chat.type != "private":
        await msg.reply_text("⌨️ Use <code>/anim</code> in my private DM to configure global typewriter animations.", parse_mode=ParseMode.HTML)
        return
    txt, kb = _render_anim_panel()
    with skip_global_typewriter():
        await msg.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)


async def anim_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = update.effective_user
    if not q or not user or not (q.data or "").startswith("twanim:"):
        return
    if not _elisha_is_owner(user.id):
        await q.answer("🔒 Bot Owner only.", show_alert=True)
        return

    act = q.data.split(":", 1)[1]
    cfg = load_typewriter_config()

    if act == "test_char":
        await q.answer("Running 1-by-1 Character animation…")
        await context.bot.send_message(
            chat_id=user.id,
            text="🔇 <b>Member muted by ELISHA!</b> ✨",
            parse_mode="HTML",
        )
        return

    if act == "test_word":
        await q.answer("Running 1-by-1 Word animation…")
        await context.bot.send_message(
            chat_id=user.id,
            text=(
                "🌙 <b>NIGHT MODE ACTIVATED</b> 🌙\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "<blockquote>Study hours are now active across the group. "
                "Please use the Doubts Discussion topic for urgent questions! ✨</blockquote>\n"
                "— <i>ELISHA Security</i>"
            ),
            parse_mode="HTML",
        )
        return

    if act == "tog":
        cfg["enabled"] = not bool(cfg.get("enabled", True))
        save_typewriter_config(cfg)
        await q.answer(f"Global Animation: {'ON' if cfg['enabled'] else 'OFF'}")
    elif act == "cap":
        cfg["captions_enabled"] = not bool(cfg.get("captions_enabled", True))
        save_typewriter_config(cfg)
        await q.answer(f"Photo Captions Animation: {'ON' if cfg['captions_enabled'] else 'OFF'}")
    elif act == "mode":
        cur = str(cfg.get("mode") or "auto")
        nxt = MODE_OPTIONS[(MODE_OPTIONS.index(cur) + 1) % len(MODE_OPTIONS)] if cur in MODE_OPTIONS else "auto"
        cfg["mode"] = nxt
        save_typewriter_config(cfg)
        await q.answer(f"Mode: {MODE_LABELS[nxt]}")
    elif act == "speed":
        order = list(SPEED_PRESETS.keys())
        cur = str(cfg.get("speed") or "smooth")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "smooth"
        cfg["speed"] = nxt
        save_typewriter_config(cfg)
        await q.answer(f"Speed: {SPEED_PRESETS[nxt][0]}")
    elif act == "thr":
        cur = int(cfg.get("char_threshold", 45))
        nxt = THRESHOLD_OPTIONS[(THRESHOLD_OPTIONS.index(cur) + 1) % len(THRESHOLD_OPTIONS)] if cur in THRESHOLD_OPTIONS else 45
        cfg["char_threshold"] = nxt
        save_typewriter_config(cfg)
        await q.answer(f"Char → Word switch at {nxt} chars")
    elif act == "cur":
        cur = str(cfg.get("cursor", "▌"))
        nxt = CURSOR_OPTIONS[(CURSOR_OPTIONS.index(cur) + 1) % len(CURSOR_OPTIONS)] if cur in CURSOR_OPTIONS else "▌"
        cfg["cursor"] = nxt
        save_typewriter_config(cfg)
        await q.answer(f"Cursor: {nxt or 'None'}")
    elif act == "scope":
        cur = str(cfg.get("scope") or "all")
        nxt = SCOPE_OPTIONS[(SCOPE_OPTIONS.index(cur) + 1) % len(SCOPE_OPTIONS)] if cur in SCOPE_OPTIONS else "all"
        cfg["scope"] = nxt
        save_typewriter_config(cfg)
        await q.answer(f"Scope: {SCOPE_LABELS[nxt]}")
    else:
        await q.answer()

    txt, kb = _render_anim_panel()
    with contextlib.suppress(Exception):
        await q.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb, disable_web_page_preview=True)


def install(app) -> None:
    install_global_typewriter_hooks()
    existing = getattr(app, "handlers", {}) or {}
    grp = -57
    while grp in existing:
        grp -= 1
    app.add_handler(CommandHandler(["anim", "typewriter"], anim_command), group=grp)
    app.add_handler(CallbackQueryHandler(anim_callback, pattern=r"^twanim:"), group=grp)
    print(f"⌨️ ELISHA Global Typewriter Panel registered (/anim, /typewriter · group={grp})", flush=True)

# -*- coding: utf-8 -*-
"""app/services/button_studio_webapp.py — Standalone ELISHA Complete Card & Button Studio (/button-studio v119.0).

Upgrades in v119.0:
  1. REAL IMAGE CARDS IN LIVE PREVIEW (`GET /api/button-studio/media`):
     - Displays the actual HD PNG Mode Banner (Night/Day/Quiet ON & OFF), Daily NEET Countdown Poster,
       Scholars Studio Poster, `/yakeen` & `/rts` HD Study Cards, Welcome/Leave Custom Photos, Voting Photos,
       and any live captured Telegram group photo seamlessly attached to the top of the Telegram bubble!
     - Tap-to-zoom fullscreen lightbox for crisp inspection on mobile.
  2. REAL LIVE TEXT + ZERO RAW `{start}` / `{end}` PLACEHOLDERS:
     - Automatically loads real group Quiet/Night/Day hours, real live snapshot text, real Yakeen syllabus,
       and real Daily Countdown caption so members & admins see the EXACT group card.
  3. ALL BUTTONS SHOWN (Native + Live Snapshot + Custom Easy Buttons):
     - Shows built-in/native buttons (like `💬 DOUBTS DISCUSSION`, Yakeen 5 batch buttons, Study Tracker
       open button, First-3 Claim button, Scholars CTA) AND all custom colored Easy Buttons cleanly.
     - Hides empty "No inline buttons" clutter in member preview.
  4. Main ELISHA Academy Mini App (`app/miniapp/`) stays 100% untouched.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import io
import json
import os
import time
import urllib.parse
from typing import Any

from aiohttp import web

from app.config.owners import is_owner_user as _elisha_is_owner
from app.services import easy_buttons_pro as ebp

# Bounded RAM media cache (<=20 entries, 120s TTL -> Render 512MB safe!)
_MEDIA_CACHE: dict[tuple[str, int, str], tuple[float, bytes, str]] = {}
_MEDIA_CACHE_TTL = 120.0


def _get_live_bot():
    try:
        from app import miniapp_server as _ms
        app_obj = getattr(_ms, "_BOT_APPLICATION", None)
        if app_obj is not None and getattr(app_obj, "bot", None) is not None:
            return app_obj.bot
    except Exception:
        pass
    return None


def _verify_tg_init_data(init_data: str) -> int | None:
    raw = str(init_data or "").strip()
    if not raw:
        return None
    bot_token = (os.environ.get("BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not bot_token:
        return None
    try:
        parsed = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
        recv_hash = parsed.pop("hash", "")
        if not recv_hash:
            return None
        data_check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
        calc = hmac.new(secret, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, recv_hash):
            return None
        user_obj = json.loads(parsed.get("user") or "{}")
        uid = int(user_obj.get("id") or 0)
        return uid if uid > 0 else None
    except Exception:
        return None


def _authorize_request(request: web.Request, *, slot: str, cid: int, body: dict | None = None) -> int | None:
    tk = str((body or {}).get("tk") or request.query.get("tk") or request.headers.get("X-Elisha-Token") or "").strip()
    if tk:
        uid = ebp.verify_studio_token(tk, slot, cid)
        if uid is not None:
            return uid
    init_data = str((body or {}).get("initData") or request.headers.get("X-Telegram-Init-Data") or "").strip()
    if init_data:
        uid = _verify_tg_init_data(init_data)
        if uid is not None and _elisha_is_owner(uid):
            return uid
    return None


def _build_peers_payload(slot: str, cid: int) -> list[dict]:
    peer_keys = ebp.ISOLATED_SLOT_GROUPS.get(slot)
    if not peer_keys:
        return []
    out = []
    for pk in peer_keys:
        m = ebp.SLOT_MAP.get(pk)
        if m:
            out.append({
                "key": pk,
                "label": m["label"],
                "icon": m["icon"],
                "cid": cid if m["per_group"] else 0,
            })
    return out


def _is_yakeen_slot(slot: str) -> bool:
    return slot in ("yakeen_announcement", "yakeen_nrts", "yakeen_2", "yakeen_3", "yakeen_4", "yakeen_abhiyaan")


def _default_batch_for_slot(slot: str) -> str:
    return ebp._YAKEEN_BATCH_SLOT_TO_KEY.get(slot, "yakeen")


async def _resolve_live_slot_context(slot: str, cid: int) -> dict[str, Any]:
    """Fetch real live group hours, native buttons, live countdown/RTS caption, and snapshot data."""
    res: dict[str, Any] = {
        "vars": {},
        "native_rows": [],
        "live_text": "",
        "has_media": ebp.slot_has_image_card(slot, cid),
    }

    # 1. Check live captured snapshot FIRST (exact 1:1 mirror of last group message!)
    snap = ebp.get_live_snapshot(slot, cid)
    if isinstance(snap, dict):
        if snap.get("text"):
            res["live_text"] = str(snap["text"])
        if snap.get("buttons"):
            res["native_rows"] = list(snap["buttons"])
        if snap.get("media_file_id"):
            res["has_media"] = True
        if isinstance(snap.get("meta_vars"), dict):
            res["vars"].update(snap["meta_vars"])

    # 2. Night / Day / Quiet Mode live hours + native Doubts button!
    if slot in ("night_mode_on", "night_mode_off", "day_mode_on", "day_mode_off", "quiet_mode_on", "quiet_mode_off"):
        mode = "day" if slot.startswith("day_mode") else "night"
        is_on = slot.endswith("_on")
        with contextlib.suppress(Exception):
            from app.services import quiet_mode_service as _qms
            qcfg = await _qms.get_group_quiet_mode(cid) if cid != 0 else None
            if isinstance(qcfg, dict):
                if mode == "day":
                    st_txt = _qms.format_minute(qcfg.get("day_start_minute", 540))
                    en_txt = _qms.format_minute(qcfg.get("day_end_minute", 1020))
                else:
                    st_txt = _qms.format_minute(qcfg.get("night_start_minute", 1380))
                    en_txt = _qms.format_minute(qcfg.get("night_end_minute", 360))
                res["vars"]["start"] = st_txt
                res["vars"]["end"] = en_txt
                res["vars"]["mode"] = "Class Mode" if mode == "day" else "Night Mode"
                if is_on and not res["native_rows"]:
                    bot = _get_live_bot()
                    if bot is not None and cid != 0:
                        nb_mk = await _qms._build_notification_button(bot, cid, mode, qcfg)
                        if nb_mk is not None:
                            res["native_rows"] = ebp.extract_buttons_from_markup(nb_mk)

    # 3. Daily Countdown live caption!
    elif slot in ("daily_countdown_group", "countdown_dm_broadcast") and not res["live_text"]:
        with contextlib.suppress(Exception):
            from app.handlers.daily_countdown_studio import get_countdown_cfg, _render_custom_caption
            from datetime import datetime
            from zoneinfo import ZoneInfo
            ccfg = get_countdown_cfg(cid if cid != 0 else -1004424008724)
            today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
            cap = _render_custom_caption(ccfg, today)
            if cap:
                res["live_text"] = cap

    # 4. Yakeen / RTS HD Card live caption!
    elif slot in ("yakeen_cmd", "rts_cmd") and not res["live_text"]:
        with contextlib.suppress(Exception):
            from app.handlers import yakeen_rts_studio as _yrs
            bkey = "nrts" if slot == "rts_cmd" else "yakeen"
            payload = _yrs.get_batch_payload(bkey)
            if payload:
                res["live_text"] = _yrs.build_studio_caption(payload, "all")
                if not res["native_rows"]:
                    kb = _yrs.build_studio_keyboard(bkey, "all", use_styles=True)
                    res["native_rows"] = ebp.extract_buttons_from_markup(kb)

    return res


def _merge_preview_button_rows(
    native_rows: list[list[dict[str, Any]]],
    custom_rows: list[list[dict[str, Any]]],
) -> list[list[dict[str, Any]]]:
    """Deduplicate native/snapshot rows & custom Easy Button rows so buttons never double up."""
    if not native_rows:
        return custom_rows
    if not custom_rows:
        return native_rows
    seen = {
        (str(b.get("text") or "").strip().lower(), str(b.get("value") or "").strip().lower())
        for r in native_rows
        for b in r
    }
    out = [list(r) for r in native_rows]
    for r in custom_rows:
        add_r = [
            b for b in r
            if (str(b.get("text") or "").strip().lower(), str(b.get("value") or "").strip().lower()) not in seen
        ]
        if add_r:
            out.append(add_r)
    return out


async def _download_telegram_file_bytes(file_id: str) -> tuple[bytes, str] | None:
    bot = _get_live_bot()
    if bot is None or not file_id:
        return None
    try:
        tg_file = await bot.get_file(file_id)
        raw = bytes(await tg_file.download_as_bytearray())
        if not raw:
            return None
        fpath = str(getattr(tg_file, "file_path", "") or "").lower()
        ctype = "image/png" if fpath.endswith(".png") else ("image/webp" if fpath.endswith(".webp") else ("image/gif" if fpath.endswith(".gif") else "image/jpeg"))
        return raw, ctype
    except Exception:
        return None


async def _generate_slot_image_bytes(slot: str, cid: int) -> tuple[bytes, str] | None:
    """Resolve the REAL HD image card for any ELISHA group card slot."""
    # 1. Live captured Telegram photo file_id (fastest, exact 1:1 with what was sent in group!)
    snap = ebp.get_live_snapshot(slot, cid)
    if isinstance(snap, dict) and snap.get("media_file_id"):
        dl = await _download_telegram_file_bytes(str(snap["media_file_id"]))
        if dl is not None:
            return dl

    # 2. Night Mode / Day Mode / Quiet Mode HD PNG Banner Card
    if slot in ("night_mode_on", "night_mode_off", "day_mode_on", "day_mode_off", "quiet_mode_on", "quiet_mode_off"):
        mode = "day" if slot.startswith("day_mode") else "night"
        is_on = slot.endswith("_on")
        with contextlib.suppress(Exception):
            from app.handlers.quiet_notif_custom import get_quiet_notif_cfg
            if is_on and not get_quiet_notif_cfg(cid, mode).get("with_card", True):
                return None
        try:
            from app.services import quiet_mode_service as _qms
            from app.services.mode_banner_card import build_mode_banner_async
            st_txt = "9:00 AM" if mode == "day" else "11:00 PM"
            en_txt = "5:00 PM" if mode == "day" else "6:00 AM"
            adm_ex = True
            if cid != 0:
                with contextlib.suppress(Exception):
                    qcfg = await _qms.get_group_quiet_mode(cid)
                    if mode == "day":
                        st_txt = _qms.format_minute(qcfg.get("day_start_minute", 540))
                        en_txt = _qms.format_minute(qcfg.get("day_end_minute", 1020))
                        adm_ex = bool(qcfg.get("day_admins_exempt", True))
                    else:
                        st_txt = _qms.format_minute(qcfg.get("night_start_minute", 1380))
                        en_txt = _qms.format_minute(qcfg.get("night_end_minute", 360))
                        adm_ex = bool(qcfg.get("night_admins_exempt", True))
            buf = await build_mode_banner_async(
                _get_live_bot(),
                mode=mode,
                is_on=is_on,
                start_text=st_txt,
                end_text=en_txt,
                admins_exempt=adm_ex,
            )
            data = buf.getvalue() if hasattr(buf, "getvalue") else bytes(buf)
            if data:
                return data, "image/png"
        except Exception:
            pass

    # 3. Daily NEET Countdown HD Poster PNG
    if slot in ("daily_countdown_group", "countdown_dm_broadcast"):
        try:
            from app.handlers.daily_countdown_studio import get_countdown_cfg, build_daily_poster_and_caption
            ccfg = get_countdown_cfg(cid if cid != 0 else -1004424008724)
            png_bytes, _cap = await build_daily_poster_and_caption(ccfg)
            if png_bytes:
                return bytes(png_bytes), "image/png"
        except Exception:
            pass

    # 4. Scholars Studio / Scholars Promo Poster
    if slot in ("scholars_studio_cta", "scholars_promo_post"):
        try:
            from app.handlers.scholars_studio import load_studio_config, DEFAULT_IMAGE_PATH, CUSTOM_PHOTO_PATH
            sc = load_studio_config()
            if sc.get("media_mode") == "custom_photo":
                if CUSTOM_PHOTO_PATH.is_file():
                    return CUSTOM_PHOTO_PATH.read_bytes(), "image/jpeg"
                fid = str(sc.get("custom_photo_file_id") or "").strip()
                if fid:
                    dl = await _download_telegram_file_bytes(fid)
                    if dl is not None:
                        return dl
            if sc.get("media_mode") != "text_only" and DEFAULT_IMAGE_PATH.is_file():
                return DEFAULT_IMAGE_PATH.read_bytes(), "image/png"
        except Exception:
            pass

    # 5. Yakeen / RTS HD Study Card PNG
    if slot in ("yakeen_cmd", "rts_cmd"):
        try:
            from app.handlers import yakeen_rts_studio as _yrs
            bkey = "nrts" if slot == "rts_cmd" else "yakeen"
            payload = _yrs.get_batch_payload(bkey)
            if payload:
                png_b = await asyncio.to_thread(_yrs._render_card_sync, payload, "all")
                if png_b:
                    return bytes(png_b), "image/png"
        except Exception:
            pass

    # 6. Welcome / Leave custom photo
    if slot == "welcome_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_welcome_cfg
            m = get_welcome_cfg(cid).get("welcome_media")
            if isinstance(m, dict) and m.get("file_id"):
                dl = await _download_telegram_file_bytes(str(m["file_id"]))
                if dl is not None:
                    return dl
    if slot == "leave_msg" and cid != 0:
        with contextlib.suppress(Exception):
            from app.services.welcome_custom_service import get_leave_cfg
            m = get_leave_cfg(cid).get("leave_media")
            if isinstance(m, dict) and m.get("file_id"):
                dl = await _download_telegram_file_bytes(str(m["file_id"]))
                if dl is not None:
                    return dl

    return None


async def handle_api_media(request: web.Request) -> web.Response:
    """Serve the live HD image card for any slot directly into the Telegram Mini App bubble!"""
    slot = str(request.query.get("slot") or "").strip()
    try:
        cid = int(request.query.get("cid") or "0")
    except ValueError:
        cid = 0
    if not slot:
        return web.Response(status=404, text="Missing slot")

    snap = ebp.get_live_snapshot(slot, cid)
    snap_v = str(int((snap or {}).get("updated_ts") or 0))
    ckey = (slot, cid, snap_v)
    now = time.monotonic()
    cached = _MEDIA_CACHE.get(ckey)
    if cached and (now - cached[0]) < _MEDIA_CACHE_TTL:
        return web.Response(
            body=cached[1],
            content_type=cached[2],
            headers={"Cache-Control": "public, max-age=60"},
        )

    result = await _generate_slot_image_bytes(slot, cid)
    if result is None:
        return web.Response(status=404, text="No image card for this slot")

    img_bytes, ctype = result
    if len(_MEDIA_CACHE) >= 20:
        oldest = min(_MEDIA_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _MEDIA_CACHE.pop(oldest, None)
    _MEDIA_CACHE[ckey] = (now, img_bytes, ctype)
    return web.Response(
        body=img_bytes,
        content_type=ctype,
        headers={"Cache-Control": "public, max-age=60"},
    )


async def handle_studio_page(request: web.Request) -> web.Response:
    return web.Response(
        text=_STUDIO_HTML,
        content_type="text/html",
        charset="utf-8",
        headers={"Cache-Control": "no-store"},
    )


async def handle_api_preview(request: web.Request) -> web.Response:
    """Public live preview endpoint: returns REAL image card URL + exact resolved text + ALL buttons!"""
    slot = str(request.query.get("slot") or "yakeen_announcement").strip()
    batch_q = str(request.query.get("batch") or "").strip().lower()
    try:
        cid = int(request.query.get("cid") or "0")
    except ValueError:
        cid = 0

    full = ebp.get_slot_full_state(slot, cid)
    live_ctx = await _resolve_live_slot_context(slot, cid)
    meta = ebp.SLOT_MAP.get(slot) or {
        "key": slot,
        "label": slot,
        "icon": "✨",
        "desc": "Live Telegram card preview",
    }

    batch_previews = {}
    active_batch = ""
    preview_text = ""
    preview_rows: list[list[dict[str, Any]]] = []

    if _is_yakeen_slot(slot):
        batch_previews = ebp.get_yakeen_batch_previews(cid)
        active_batch = batch_q if batch_q in batch_previews else _default_batch_for_slot(slot)
        bp = batch_previews.get(active_batch)
        if bp:
            preview_text = bp["html"]
            preview_rows = bp["rows"]
    else:
        raw_txt = live_ctx["live_text"] or full["text"]
        preview_text = ebp.resolve_preview_variables(raw_txt, slot, cid, extra_vars=live_ctx["vars"])
        preview_rows = _merge_preview_button_rows(live_ctx["native_rows"], full["rows"])

    snap = ebp.get_live_snapshot(slot, cid)
    media_v = int((snap or {}).get("updated_ts") or int(time.time() // 60))
    media_url = f"/api/button-studio/media?slot={urllib.parse.quote(slot)}&cid={cid}&v={media_v}" if live_ctx["has_media"] else ""

    return web.json_response({
        "ok": True,
        "slot": slot,
        "cid": cid,
        "meta": meta,
        "text": preview_text,
        "rows": preview_rows,
        "fixed_rows": full["fixed_rows"],
        "media_url": media_url,
        "media_note": full["media_note"],
        "source": full["source"],
        "active_batch": active_batch,
        "batch_previews": batch_previews,
    })


async def handle_api_load(request: web.Request) -> web.Response:
    slot = str(request.query.get("slot") or "yakeen_announcement").strip()
    scope = str(request.query.get("scope") or "single").strip().lower()
    try:
        cid = int(request.query.get("cid") or "0")
    except ValueError:
        cid = 0
    uid = _authorize_request(request, slot=slot, cid=cid)
    if uid is None:
        return web.json_response({"ok": False, "error": "Unauthorized. Open from ELISHA DM."}, status=403)

    full = ebp.get_slot_full_state(slot, cid)
    live_ctx = await _resolve_live_slot_context(slot, cid)
    meta = ebp.SLOT_MAP.get(slot) or {
        "key": slot,
        "label": str(request.query.get("title") or slot),
        "category": "ui",
        "icon": "✨",
        "per_group": cid != 0,
        "desc": "Complete message & inline button editor",
    }
    allow_all = scope == "all"
    counts = ebp.get_all_configured_counts(cid) if allow_all else {}

    batch_previews = {}
    active_batch = ""
    if _is_yakeen_slot(slot):
        batch_previews = ebp.get_yakeen_batch_previews(cid)
        active_batch = _default_batch_for_slot(slot)

    snap = ebp.get_live_snapshot(slot, cid)
    media_v = int((snap or {}).get("updated_ts") or int(time.time() // 60))
    media_url = f"/api/button-studio/media?slot={urllib.parse.quote(slot)}&cid={cid}&v={media_v}" if live_ctx["has_media"] else ""
    preview_text = ebp.resolve_preview_variables(
        live_ctx["live_text"] or full["text"],
        slot,
        cid,
        extra_vars=live_ctx["vars"],
    )

    return web.json_response({
        "ok": True,
        "can_edit": True,
        "allow_all_slots": allow_all,
        "user_id": uid,
        "slot": slot,
        "cid": cid,
        "meta": meta,
        "text": full["text"],
        "preview_text": preview_text,
        "custom_text_active": full["custom_text_active"],
        "default_text": full["default_text"],
        "rows": full["rows"],
        "native_rows": live_ctx["native_rows"],
        "fixed_rows": full["fixed_rows"],
        "media_url": media_url,
        "media_note": full["media_note"],
        "group_preview_btn": full["group_preview_btn"],
        "source": full["source"],
        "active_batch": active_batch,
        "batch_previews": batch_previews,
        "is_yakeen": _is_yakeen_slot(slot),
        "peers": _build_peers_payload(slot, cid),
        "categories": [{"id": c[0], "label": c[1], "desc": c[2]} for c in ebp.CATEGORIES] if allow_all else [],
        "catalog": [
            {
                "key": s[0],
                "label": s[1],
                "category": s[2],
                "icon": s[3],
                "per_group": s[4],
                "desc": s[5],
                "count": counts.get(s[0], 0),
            }
            for s in ebp.SLOT_CATALOG
        ] if allow_all else [],
        "emojis": ebp.EMOJI_PICKER_ITEMS,
        "custom_emojis": ebp.get_saved_custom_emojis(),
    })


async def handle_api_save(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON body."}, status=400)

    slot = str(body.get("slot") or "").strip()
    try:
        cid = int(body.get("cid") or 0)
    except (TypeError, ValueError):
        cid = 0
    if not slot:
        return web.json_response({"ok": False, "error": "Missing slot key."}, status=400)

    uid = _authorize_request(request, slot=slot, cid=cid, body=body)
    if uid is None:
        return web.json_response({"ok": False, "error": "Unauthorized. Open from ELISHA DM to save changes."}, status=403)

    rows_in = body.get("rows") if isinstance(body.get("rows"), list) else []
    text_in = body.get("text") if isinstance(body.get("text"), str) else None
    gpb_in = body.get("group_preview_btn") if isinstance(body.get("group_preview_btn"), bool) else None

    saved = ebp.save_slot_card(
        slot,
        chat_id=cid,
        rows_raw=rows_in,
        text=text_in,
        group_preview_btn=gpb_in,
    )
    btn_count = sum(len(r) for r in saved["rows"])
    counts = ebp.get_all_configured_counts(cid)
    batch_previews = ebp.get_yakeen_batch_previews(cid) if _is_yakeen_slot(slot) else {}
    live_ctx = await _resolve_live_slot_context(slot, cid)
    preview_text = ebp.resolve_preview_variables(saved["text"], slot, cid, extra_vars=live_ctx["vars"])
    return web.json_response({
        "ok": True,
        "slot": slot,
        "cid": cid,
        "text": saved["text"],
        "preview_text": preview_text,
        "custom_text_active": saved["custom_text_active"],
        "rows": saved["rows"],
        "group_preview_btn": saved["group_preview_btn"],
        "button_count": btn_count,
        "source": saved["source"],
        "batch_previews": batch_previews,
        "custom_emojis": ebp.get_saved_custom_emojis(),
        "counts": counts,
    })


async def handle_api_reset(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON body."}, status=400)

    slot = str(body.get("slot") or "").strip()
    try:
        cid = int(body.get("cid") or 0)
    except (TypeError, ValueError):
        cid = 0
    uid = _authorize_request(request, slot=slot, cid=cid, body=body)
    if uid is None:
        return web.json_response({"ok": False, "error": "Unauthorized token."}, status=403)

    fresh = ebp.reset_slot_all(slot, chat_id=cid)
    batch_previews = ebp.get_yakeen_batch_previews(cid) if _is_yakeen_slot(slot) else {}
    live_ctx = await _resolve_live_slot_context(slot, cid)
    preview_text = ebp.resolve_preview_variables(fresh["text"], slot, cid, extra_vars=live_ctx["vars"])
    return web.json_response({
        "ok": True,
        "slot": slot,
        "cid": cid,
        "text": fresh["text"],
        "preview_text": preview_text,
        "rows": fresh["rows"],
        "group_preview_btn": fresh["group_preview_btn"],
        "source": fresh["source"],
        "batch_previews": batch_previews,
    })


def register_button_studio_routes(app: web.Application) -> None:
    app.router.add_get("/button-studio", handle_studio_page)
    app.router.add_get("/button-studio/", handle_studio_page)
    app.router.add_get("/api/button-studio/media", handle_api_media)
    app.router.add_get("/api/button-studio/preview", handle_api_preview)
    app.router.add_get("/api/button-studio/load", handle_api_load)
    app.router.add_post("/api/button-studio/save", handle_api_save)
    app.router.add_post("/api/button-studio/reset", handle_api_reset)
    print("⚡ Standalone ELISHA Complete Card & Button Studio v119.0 mounted at /button-studio (+ live HD media cards)", flush=True)


_STUDIO_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover"/>
<title>ELISHA Complete Card &amp; Button Studio</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  :root{
    --glass:rgba(19,29,47,.72); --glass-strong:rgba(22,33,54,.95);
    --border:rgba(148,163,184,.18); --border-hi:rgba(148,163,184,.34);
    --text:#f1f5f9; --muted:#94a3b8;
    --blue-g:linear-gradient(135deg,#3b9eff,#1f74d6);
    --green-g:linear-gradient(135deg,#34c772,#229150);
    --red-g:linear-gradient(135deg,#f24b4b,#c72828);
    --def-g:linear-gradient(135deg,rgba(71,85,105,.78),rgba(51,65,85,.78));
  }
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent;}
  html,body{margin:0;padding:0;min-height:100%;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Inter,sans-serif;color:var(--text);background:radial-gradient(120% 90% at 15% 5%,#162441 0%,#0c1322 52%,#080d18 100%);overflow-x:hidden;}
  #orbsCanvas{position:fixed;inset:0;width:100%;height:100%;z-index:0;pointer-events:none;}
  .app{position:relative;z-index:1;max-width:540px;margin:0 auto;padding:12px 12px 104px;}
  .hidden{display:none !important;}

  .topbar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:11px 13px;border-radius:17px;background:var(--glass);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);border:1px solid var(--border);box-shadow:0 10px 28px rgba(0,0,0,.32);}
  .brand{display:flex;align-items:center;gap:10px;min-width:0;}
  .brand-ic{width:38px;height:38px;border-radius:12px;background:linear-gradient(135deg,rgba(59,158,255,.32),rgba(139,92,246,.32));border:1px solid rgba(255,255,255,.16);display:grid;place-items:center;font-size:19px;flex-shrink:0;}
  .brand-txt{min-width:0;}
  .brand-title{font-size:15px;font-weight:700;letter-spacing:.2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
  .brand-sub{font-size:11.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;}
  .top-actions{display:flex;gap:6px;flex-shrink:0;}
  .slot-switch-btn{padding:8px 11px;border-radius:11px;border:1px solid var(--border-hi);background:rgba(255,255,255,.09);color:var(--text);font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap;}
  .slot-switch-btn.primary{background:linear-gradient(135deg,rgba(59,158,255,.36),rgba(31,116,214,.36));border-color:rgba(96,165,250,.55);}
  .slot-switch-btn:active{transform:scale(.96);}

  .peer-tabs{display:flex;gap:7px;overflow-x:auto;margin-top:10px;padding-bottom:2px;}
  .peer-tab{padding:8px 12px;border-radius:11px;border:1px solid var(--border);background:rgba(15,23,42,.60);backdrop-filter:blur(12px);color:#cbd5e1;font-size:12px;font-weight:700;white-space:nowrap;cursor:pointer;}
  .peer-tab.active{background:rgba(59,158,255,.28);border-color:#60a5fa;color:#fff;}

  .card{margin-top:12px;padding:14px 13px 15px;border-radius:18px;background:var(--glass);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border:1px solid var(--border);box-shadow:0 14px 34px rgba(0,0,0,.32);}
  .card-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;}
  .card-title{font-size:12px;font-weight:800;color:#cbd5e1;text-transform:uppercase;letter-spacing:.65px;}
  .pill{font-size:10.5px;font-weight:700;padding:3px 9px;border-radius:999px;background:rgba(59,158,255,.18);color:#93c5fd;border:1px solid rgba(59,158,255,.32);white-space:nowrap;}
  .pill.src{background:rgba(46,173,99,.18);color:#86efac;border-color:rgba(46,173,99,.32);}
  .mini-chip{padding:5px 10px;border-radius:9px;border:1px solid var(--border);background:rgba(255,255,255,.07);color:#e2e8f0;font-size:11.5px;font-weight:600;cursor:pointer;}
  .mini-chip:active{transform:scale(.96);}

  /* Authentic Telegram Photo + Caption Message Bubble */
  .tg-msg-box{border-radius:16px 16px 16px 5px;background:#17212b;border:1px solid rgba(148,163,184,.2);overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,.32);}
  .tg-img-wrap{position:relative;width:100%;background:linear-gradient(110deg,#162235 25%,#1f314c 50%,#162235 75%);background-size:200% 100%;animation:shimmer 1.4s infinite linear;min-height:140px;}
  .tg-img-wrap.loaded{animation:none;background:#0d1522;min-height:0;}
  @keyframes shimmer{0%{background-position:200% 0;}100%{background-position:-200% 0;}}
  .tg-card-img{display:block;width:100%;height:auto;max-height:420px;object-fit:contain;cursor:zoom-in;background:#0d1522;}
  .tg-img-zoom-hint{position:absolute;right:8px;bottom:8px;padding:3px 8px;border-radius:999px;background:rgba(8,13,24,.72);color:#e2e8f0;font-size:10.5px;font-weight:600;pointer-events:none;border:1px solid rgba(255,255,255,.16);}

  .tg-bubble{padding:12px 14px;font-size:13.5px;line-height:1.48;color:#eaf2fb;word-break:break-word;white-space:pre-wrap;}
  .tg-bubble b,.tg-bubble strong{color:#fff;font-weight:700;}
  .tg-bubble u{text-decoration:underline;text-underline-offset:2px;}
  .tg-bubble i,.tg-bubble em{font-style:italic;}
  .tg-bubble code{background:rgba(148,163,184,.18);padding:1px 5px;border-radius:5px;font-family:ui-monospace,monospace;font-size:12.5px;color:#93c5fd;}
  .tg-bubble a{color:#6ab3f3;text-decoration:underline;}
  .tg-bubble .tg-spoiler{background:#334155;color:transparent;border-radius:4px;padding:0 3px;cursor:pointer;user-select:none;}
  .tg-bubble .tg-spoiler.rev{background:rgba(59,158,255,.18);color:#eaf2fb;}
  .tg-bubble blockquote{margin:5px 0;padding:7px 11px;border-left:3px solid #6ab3f3;border-radius:0 9px 9px 0;background:rgba(106,179,243,.13);color:#e4f0fb;white-space:pre-wrap;}
  .tg-bubble blockquote.exp{border-left-color:#a78bfa;background:rgba(139,92,246,.14);cursor:pointer;position:relative;}
  .tg-bubble blockquote.exp .bq-inner{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;}
  .tg-bubble blockquote.exp.open .bq-inner{display:block;-webkit-line-clamp:unset;overflow:visible;}
  .tg-bubble blockquote.exp::after{content:"▾ Tap to expand";display:block;font-size:10.5px;color:#c4b5fd;margin-top:4px;font-weight:700;}
  .tg-bubble blockquote.exp.open::after{content:"▴ Tap to collapse";}

  .preview-kb{display:flex;flex-direction:column;gap:6px;margin-top:8px;}
  .preview-row{display:flex;gap:6px;}
  .preview-btn{flex:1;min-width:0;padding:11px 8px;border-radius:10px;border:1px solid rgba(255,255,255,.14);text-align:center;font-size:13px;font-weight:700;color:#fff;text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer;transition:transform .11s,box-shadow .15s,filter .15s;box-shadow:0 3px 10px rgba(0,0,0,.22);}
  .preview-btn:active{transform:scale(.96);filter:brightness(1.1);}
  .preview-btn.batch-active{box-shadow:0 0 0 2px #fff,0 6px 16px rgba(59,158,255,.45);filter:brightness(1.08);}
  .c-default{background:var(--def-g);}
  .c-primary{background:var(--blue-g);}
  .c-success{background:var(--green-g);}
  .c-danger{background:var(--red-g);}

  /* Fullscreen Image Lightbox */
  .lightbox{position:fixed;inset:0;z-index:80;background:rgba(4,8,18,.92);backdrop-filter:blur(12px);display:none;align-items:center;justify-content:center;padding:14px;}
  .lightbox.open{display:flex;}
  .lightbox img{max-width:100%;max-height:92vh;border-radius:14px;box-shadow:0 18px 50px rgba(0,0,0,.6);}

  .fmt-bar{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:9px;}
  .fmt-btn{padding:6px 9px;border-radius:9px;border:1px solid var(--border);background:rgba(15,23,42,.74);color:#e2e8f0;font-size:12px;font-weight:700;cursor:pointer;}
  .fmt-btn:active{transform:scale(.95);background:rgba(59,158,255,.26);}
  .fmt-btn.q-btn{border-color:rgba(96,165,250,.4);color:#93c5fd;}
  .fmt-btn.eq-btn{border-color:rgba(168,85,247,.45);color:#d8b4fe;}
  .msg-area{width:100%;min-height:118px;padding:11px 12px;border-radius:12px;border:1px solid var(--border-hi);background:rgba(10,16,30,.78);color:var(--text);font-size:13.5px;line-height:1.45;font-family:inherit;resize:vertical;outline:none;}
  .msg-area:focus{border-color:#60a5fa;}

  .tips-box{margin-top:10px;border-radius:12px;border:1px solid rgba(96,165,250,.28);background:rgba(15,23,42,.66);overflow:hidden;}
  .tips-hdr{padding:9px 12px;display:flex;align-items:center;justify-content:space-between;cursor:pointer;font-size:12.5px;font-weight:700;color:#93c5fd;}
  .tips-body{display:none;padding:0 12px 12px;font-size:12px;line-height:1.5;color:#cbd5e1;}
  .tips-body.open{display:block;}
  .tip-row{margin-top:7px;padding:7px 9px;border-radius:9px;background:rgba(255,255,255,.04);border:1px solid var(--border);}
  .tip-code{display:block;margin-top:3px;font-family:ui-monospace,monospace;font-size:11.5px;color:#a5f3fc;word-break:break-all;}

  .fixed-note{font-size:11.5px;color:var(--muted);margin-bottom:8px;line-height:1.38;}
  .rows-wrap{display:flex;flex-direction:column;gap:8px;}
  .btn-row{display:flex;align-items:center;gap:7px;}
  .btn-row-items{display:flex;flex:1;gap:7px;min-width:0;}
  .tg-btn{flex:1;min-width:0;min-height:46px;padding:10px 10px;border-radius:11px;border:1px solid rgba(255,255,255,.16);color:#fff;font-size:13.5px;font-weight:700;display:flex;align-items:center;justify-content:center;gap:6px;cursor:pointer;position:relative;overflow:hidden;box-shadow:0 4px 14px rgba(0,0,0,.22);}
  .tg-btn:active{transform:scale(.97);}
  .tg-btn-txt{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  .tg-btn-tag{position:absolute;top:3px;right:5px;font-size:9px;opacity:.78;font-weight:700;}
  .add-col-btn{width:42px;height:46px;flex-shrink:0;border-radius:11px;border:none;background:rgba(255,255,255,.93);color:#1d6fd6;font-size:24px;font-weight:600;display:grid;place-items:center;cursor:pointer;}
  .row-mv{display:flex;flex-direction:column;gap:3px;}
  .mv-b{width:24px;height:21px;border-radius:6px;border:1px solid var(--border);background:rgba(255,255,255,.07);color:#cbd5e1;font-size:10px;cursor:pointer;display:grid;place-items:center;padding:0;}
  .mv-b:disabled{opacity:.25;}
  .add-row-wrap{display:flex;justify-content:center;margin-top:14px;}
  .add-row-btn{padding:11px 26px;border-radius:12px;border:none;background:rgba(255,255,255,.94);color:#1d74d8;font-size:14px;font-weight:700;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.25);}
  .empty-state{text-align:center;padding:16px 10px;color:var(--muted);font-size:12.5px;line-height:1.45;}

  .toggle-row{margin-top:12px;padding:11px 12px;border-radius:13px;background:rgba(15,23,42,.62);border:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:10px;}
  .toggle-txt{font-size:12.5px;line-height:1.35;}
  .toggle-txt small{display:block;color:var(--muted);font-size:11px;margin-top:2px;}
  .switch{width:46px;height:26px;border-radius:999px;background:#334155;border:none;position:relative;cursor:pointer;flex-shrink:0;transition:background .18s;}
  .switch.on{background:#2ead63;}
  .switch::after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:transform .18s;}
  .switch.on::after{transform:translateX(20px);}

  .save-bar{position:fixed;left:0;right:0;bottom:0;z-index:20;padding:10px 14px calc(10px + env(safe-area-inset-bottom,0px));background:linear-gradient(180deg,rgba(11,18,32,0) 0%,rgba(11,18,32,.95) 34%);}
  .save-inner{max-width:540px;margin:0 auto;}
  .save-btn{width:100%;height:50px;border-radius:13px;border:none;background:var(--green-g);color:#fff;font-size:15px;font-weight:800;letter-spacing:.7px;cursor:pointer;box-shadow:0 8px 24px rgba(46,173,99,.38);}
  .save-btn:disabled{opacity:.6;}

  .modal-bg{position:fixed;inset:0;z-index:40;background:rgba(4,8,18,.72);backdrop-filter:blur(10px);display:none;align-items:center;justify-content:center;padding:16px;}
  .modal-bg.open{display:flex;}
  .modal{width:100%;max-width:440px;max-height:90vh;overflow-y:auto;border-radius:20px;background:var(--glass-strong);border:1px solid var(--border-hi);box-shadow:0 24px 60px rgba(0,0,0,.55);padding:18px 16px 16px;}
  .modal-hdr{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;}
  .modal-title{font-size:18px;font-weight:700;}
  .modal-x{width:32px;height:32px;border-radius:10px;border:1px solid var(--border);background:rgba(255,255,255,.06);color:var(--text);font-size:18px;cursor:pointer;display:grid;place-items:center;}
  .field{margin-bottom:13px;}
  .field label{display:block;font-size:13px;font-weight:600;color:#cbd5e1;margin-bottom:6px;}
  .inp,.sel{width:100%;padding:11px 13px;border-radius:11px;border:1px solid var(--border-hi);background:rgba(15,23,42,.74);color:var(--text);font-size:14px;outline:none;}
  .sel option{background:#111c30;color:#f1f5f9;}
  .swatches{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin-top:7px;}
  .sw{padding:8px 4px;border-radius:10px;border:2px solid transparent;color:#fff;font-size:12px;font-weight:700;cursor:pointer;text-align:center;}
  .sw.active{border-color:#fff;box-shadow:0 0 0 2px rgba(96,165,250,.45);}
  .emoji-box{padding:11px;border-radius:13px;border:1px solid var(--border-hi);background:rgba(10,16,30,.58);}
  .emoji-search{width:100%;padding:9px 11px;border-radius:9px;border:1px solid var(--border);background:rgba(15,23,42,.72);color:var(--text);font-size:13px;outline:none;margin-bottom:10px;}
  .emoji-grid{display:flex;flex-wrap:wrap;gap:6px;max-height:126px;overflow-y:auto;}
  .em-chip{width:38px;height:38px;border-radius:10px;border:1px solid transparent;background:rgba(255,255,255,.07);font-size:20px;display:grid;place-items:center;cursor:pointer;}
  .em-chip.active{background:rgba(59,158,255,.28);border-color:#60a5fa;}
  .em-plus{background:var(--blue-g);color:#fff;font-size:22px;font-weight:700;}
  .ceid-row{display:none;margin-top:9px;gap:6px;}
  .ceid-row.show{display:flex;}
  .modal-actions{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:16px;}
  .btn-del{height:44px;border-radius:11px;border:none;background:var(--red-g);color:#fff;font-size:14.5px;font-weight:700;cursor:pointer;}
  .btn-ok{height:44px;border-radius:11px;border:none;background:var(--green-g);color:#fff;font-size:14.5px;font-weight:700;cursor:pointer;}

  .drawer-search{margin-bottom:10px;}
  .cat-tabs{display:flex;gap:6px;overflow-x:auto;padding-bottom:8px;margin-bottom:8px;}
  .cat-tab{padding:6px 11px;border-radius:999px;border:1px solid var(--border);background:rgba(255,255,255,.06);color:#cbd5e1;font-size:12px;font-weight:600;white-space:nowrap;cursor:pointer;}
  .cat-tab.active{background:rgba(59,158,255,.26);border-color:#60a5fa;color:#fff;}
  .slot-list{display:flex;flex-direction:column;gap:7px;max-height:54vh;overflow-y:auto;}
  .slot-item{padding:10px 12px;border-radius:12px;border:1px solid var(--border);background:rgba(15,23,42,.62);display:flex;align-items:center;justify-content:space-between;gap:8px;cursor:pointer;}
  .slot-item.active{border-color:#60a5fa;background:rgba(59,158,255,.16);}
  .slot-item-l{min-width:0;}
  .slot-item-t{font-size:13.5px;font-weight:700;}
  .slot-item-d{font-size:11px;color:var(--muted);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
  .slot-cnt{font-size:11px;font-weight:700;padding:3px 8px;border-radius:999px;background:rgba(46,173,99,.22);color:#86efac;white-space:nowrap;}
  .slot-cnt.zero{background:rgba(148,163,184,.14);color:#94a3b8;}

  .toast{position:fixed;top:16px;left:50%;transform:translateX(-50%) translateY(-80px);z-index:60;padding:10px 16px;border-radius:12px;background:rgba(15,23,42,.95);border:1px solid rgba(96,165,250,.48);color:#fff;font-size:13px;font-weight:600;box-shadow:0 12px 30px rgba(0,0,0,.45);transition:transform .22s ease;max-width:90vw;text-align:center;}
  .toast.show{transform:translateX(-50%) translateY(0);}
</style>
</head>
<body>
<canvas id="orbsCanvas"></canvas>

<div class="app">
  <div class="topbar">
    <div class="brand">
      <div class="brand-ic" id="slotIcon">⚡</div>
      <div class="brand-txt">
        <div class="brand-title" id="slotTitle">ELISHA Studio</div>
        <div class="brand-sub" id="slotSub">Loading…</div>
      </div>
    </div>
    <div class="top-actions">
      <button type="button" class="slot-switch-btn primary hidden" id="modeToggleBtn">✏️ Edit Card</button>
      <button type="button" class="slot-switch-btn hidden" id="openSlotsBtn">All 64 ▾</button>
    </div>
  </div>

  <div class="peer-tabs hidden" id="peerTabs"></div>

  <!-- COMPLETE TELEGRAM MESSAGE CARD: IMAGE CARD + TEXT/QUOTES + ALL BUTTONS -->
  <div class="card">
    <div class="card-head">
      <span class="card-title" id="previewHeading">👀 Live Card Preview</span>
      <span class="pill src hidden" id="sourcePill">Live</span>
    </div>
    <div class="tg-msg-box">
      <div class="tg-img-wrap hidden" id="liveImgWrap">
        <img id="liveCardImg" class="tg-card-img" alt="Card Banner"/>
        <span class="tg-img-zoom-hint">🔍 Tap to zoom</span>
      </div>
      <div class="tg-bubble" id="liveBubble">Loading live preview…</div>
    </div>
    <div class="preview-kb" id="livePreviewKb"></div>
  </div>

  <div class="card hidden" id="editorTextCard">
    <div class="card-head">
      <span class="card-title" id="textEditorHeading">📝 Message Text &amp; Quotes</span>
      <button type="button" class="mini-chip" id="resetTextBtn">↺ Default</button>
    </div>
    <div class="fmt-bar">
      <button type="button" class="fmt-btn" data-wrap="b"><b>B</b></button>
      <button type="button" class="fmt-btn" data-wrap="i"><i>I</i></button>
      <button type="button" class="fmt-btn" data-wrap="u"><u>U</u></button>
      <button type="button" class="fmt-btn" data-wrap="s"><s>S</s></button>
      <button type="button" class="fmt-btn" data-wrap="tg-spoiler">🙈 Spoiler</button>
      <button type="button" class="fmt-btn" data-wrap="code">&lt;/&gt; Code</button>
      <button type="button" class="fmt-btn" id="insLinkBtn">🔗 Link</button>
      <button type="button" class="fmt-btn q-btn" data-wrap="blockquote">❝ Quote</button>
      <button type="button" class="fmt-btn eq-btn" id="insExpQuoteBtn">📂 Expandable Quote</button>
    </div>
    <textarea class="msg-area" id="msgTextArea" placeholder="Write or edit the message text (HTML &amp; Quotes supported)…"></textarea>
    <div class="tips-box">
      <div class="tips-hdr" id="tipsToggle">
        <span>💡 How to Add Quotes &amp; Formatting (English Guide)</span>
        <span id="tipsArrow">▾</span>
      </div>
      <div class="tips-body" id="tipsBody">
        <div class="tip-row">
          <b>1. Normal Quote Box:</b> Select text and tap <b>❝ Quote</b>, or wrap with:
          <code class="tip-code">&lt;blockquote&gt;Your quoted line here&lt;/blockquote&gt;</code>
        </div>
        <div class="tip-row">
          <b>2. Expandable (Collapsible) Quote:</b> Great for long rules or notes! Tap <b>📂 Expandable Quote</b>, or wrap with:
          <code class="tip-code">&lt;blockquote expandable&gt;Long text that expands on tap...&lt;/blockquote&gt;</code>
        </div>
        <div class="tip-row">
          <b>3. Text Styles &amp; Links:</b>
          <code class="tip-code">&lt;b&gt;Bold&lt;/b&gt; · &lt;i&gt;Italic&lt;/i&gt; · &lt;u&gt;Underline&lt;/u&gt; · &lt;s&gt;Strike&lt;/s&gt; · &lt;tg-spoiler&gt;Hidden&lt;/tg-spoiler&gt; · &lt;a href="https://t.me/..."&gt;Click Here&lt;/a&gt;</code>
        </div>
        <div class="tip-row">
          <b>4. Smart Variables (auto-filled when sent):</b>
          <code class="tip-code">{first_name} · {group_name} · {start} · {end} · {actor}</code>
        </div>
      </div>
    </div>
  </div>

  <div class="card hidden" id="editorButtonsCard">
    <div class="card-head">
      <span class="card-title" id="btnCountLbl">🔘 Inline Buttons (0)</span>
      <div style="display:flex;gap:6px;">
        <button type="button" class="mini-chip" id="clearBtnsBtn">🗑 Clear</button>
        <button type="button" class="mini-chip" id="resetAllBtn">↺ Reset All</button>
      </div>
    </div>
    <div class="fixed-note hidden" id="fixedBtnsNote"></div>
    <div class="rows-wrap" id="rowsWrap"></div>
    <div class="add-row-wrap">
      <button type="button" class="add-row-btn" id="addRowBtn">Add row</button>
    </div>
    <div class="toggle-row">
      <div class="toggle-txt">
        <b>👁 Group Preview Button</b>
        <small>Adds a Preview button below group messages so members can open this full image + text + buttons card inside Telegram.</small>
      </div>
      <button type="button" class="switch" id="groupPrevSwitch" aria-label="Toggle Group Preview Button"></button>
    </div>
  </div>
</div>

<div class="save-bar hidden" id="saveBar">
  <div class="save-inner">
    <button type="button" class="save-btn" id="saveAllBtn">SAVE COMPLETE CARD</button>
  </div>
</div>

<div class="lightbox" id="imgLightbox">
  <img id="lightboxImg" alt="Full Card Preview"/>
</div>

<div class="modal-bg" id="btnModalBg">
  <div class="modal">
    <div class="modal-hdr">
      <div class="modal-title" id="modalTitle">Manage button</div>
      <button type="button" class="modal-x" id="closeModalBtn">✕</button>
    </div>
    <div class="field">
      <label for="fType">Type</label>
      <select class="sel" id="fType">
        <option value="url">Link</option>
        <option value="popup">Popup (Toast)</option>
        <option value="alert">Alert (Modal Popup)</option>
        <option value="copy">Copy Text</option>
        <option value="web_app">WebApp (Mini App Link)</option>
      </select>
    </div>
    <div class="field">
      <label for="fName">Name</label>
      <input class="inp" id="fName" maxlength="64" placeholder="e.g. STUDY MATERIALS"/>
    </div>
    <div class="field">
      <label for="fVal" id="fValLbl">Link</label>
      <input class="inp" id="fVal" maxlength="256" placeholder="https://t.me/yourgroup"/>
    </div>
    <div class="field">
      <label for="fColor">Background color</label>
      <select class="sel" id="fColor">
        <option value="">Default</option>
        <option value="primary">Blue</option>
        <option value="success">Green</option>
        <option value="danger">Red</option>
      </select>
      <div class="swatches" id="colorSwatches">
        <button type="button" class="sw c-default" data-c="">Default</button>
        <button type="button" class="sw c-primary" data-c="primary">Blue</button>
        <button type="button" class="sw c-success" data-c="success">Green</button>
        <button type="button" class="sw c-danger" data-c="danger">Red</button>
      </div>
    </div>
    <div class="field">
      <label>Set Premium emoji</label>
      <div class="emoji-box">
        <input class="emoji-search" id="emojiSearch" placeholder="Search (e.g. pizza or 🍕)"/>
        <div class="emoji-grid" id="emojiGrid"></div>
        <div class="ceid-row" id="ceidRow">
          <input class="inp" id="fCeid" placeholder="Telegram Premium custom_emoji_id (numeric)" style="padding:8px 10px;font-size:12.5px;"/>
          <button type="button" class="mini-chip" id="clearCeidBtn">✕</button>
        </div>
      </div>
    </div>
    <div class="modal-actions">
      <button type="button" class="btn-del" id="mDeleteBtn">Delete</button>
      <button type="button" class="btn-ok" id="mSaveBtn">Save</button>
    </div>
  </div>
</div>

<div class="modal-bg" id="slotsModalBg">
  <div class="modal">
    <div class="modal-hdr">
      <div class="modal-title">⚡ All 64 ELISHA Slots</div>
      <button type="button" class="modal-x" id="closeSlotsBtn">✕</button>
    </div>
    <input class="inp drawer-search" id="slotSearch" placeholder="Search Night Mode, Yakeen, Silence, Welcome…"/>
    <div class="cat-tabs" id="catTabs"></div>
    <div class="slot-list" id="slotList"></div>
  </div>
</div>

<div class="modal-bg" id="alertModalBg">
  <div class="modal" style="max-width:360px;text-align:center;">
    <div class="modal-title" style="margin-bottom:10px;" id="alertModalTitle">Notice</div>
    <div style="font-size:14px;line-height:1.5;color:#dbeafe;margin-bottom:16px;white-space:pre-wrap;" id="alertModalBody"></div>
    <button type="button" class="btn-ok" style="width:100%;" id="alertModalClose">OK</button>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
(() => {
  const canvas = document.getElementById("orbsCanvas");
  const ctx = canvas.getContext("2d");
  let W = 0, H = 0, orbs = [];
  const palette = [[59,158,255],[46,173,99],[168,85,247],[244,63,94],[56,189,248],[250,204,21]];
  function resize(){
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (!orbs.length){
      for (let i = 0; i < 24; i++){
        const c = palette[i % palette.length];
        const r = 10 + Math.random() * 34;
        orbs.push({
          x: Math.random() * W, y: Math.random() * H, r,
          vx: (Math.random() - .5) * .48, vy: (Math.random() - .5) * .48,
          a: .08 + Math.random() * .16, c, phase: Math.random() * Math.PI * 2
        });
      }
    }
  }
  function tick(ts){
    ctx.clearRect(0, 0, W, H);
    for (const o of orbs){
      o.x += o.vx; o.y += o.vy;
      if (o.x < -o.r) o.x = W + o.r;
      if (o.x > W + o.r) o.x = -o.r;
      if (o.y < -o.r) o.y = H + o.r;
      if (o.y > H + o.r) o.y = -o.r;
      const rad = o.r * (1 + Math.sin(ts * 0.0012 + o.phase) * 0.1);
      const g = ctx.createRadialGradient(o.x - rad*0.3, o.y - rad*0.3, rad*0.08, o.x, o.y, rad);
      g.addColorStop(0, `rgba(255,255,255,${(o.a * 1.15).toFixed(3)})`);
      g.addColorStop(0.35, `rgba(${o.c[0]},${o.c[1]},${o.c[2]},${o.a.toFixed(3)})`);
      g.addColorStop(1, `rgba(${o.c[0]},${o.c[1]},${o.c[2]},0)`);
      ctx.beginPath(); ctx.arc(o.x, o.y, rad, 0, Math.PI * 2);
      ctx.fillStyle = g; ctx.fill();
      ctx.strokeStyle = `rgba(255,255,255,${(o.a * 0.42).toFixed(3)})`;
      ctx.lineWidth = 0.8; ctx.stroke();
    }
    requestAnimationFrame(tick);
  }
  window.addEventListener("resize", resize);
  resize();
  requestAnimationFrame(tick);

  const tg = window.Telegram && window.Telegram.WebApp;
  if (tg){
    try{ tg.ready(); tg.expand(); tg.setHeaderColor("#0b1220"); tg.setBackgroundColor("#0b1220"); }catch(e){}
  }
  const qs = new URLSearchParams(location.search);
  const hasTk = Boolean((qs.get("tk") || "").trim());
  const startInPreview = (qs.get("mode") || "").toLowerCase() === "preview" || !hasTk;

  const state = {
    tk: (qs.get("tk") || "").trim(),
    canEdit: false,
    editing: !startInPreview,
    scope: (qs.get("scope") || "single").toLowerCase(),
    slot: qs.get("slot") || "yakeen_announcement",
    cid: parseInt(qs.get("cid") || "0", 10) || 0,
    titleHint: qs.get("title") || "",
    meta: {},
    text: "",
    previewText: "",
    defaultText: "",
    mediaUrl: "",
    source: "default",
    rows: [],
    nativeRows: [],
    fixedRows: [],
    isYakeen: false,
    activeBatch: "",
    batchPreviews: {},
    peers: [],
    groupPreviewBtn: true,
    allowAllSlots: false,
    categories: [],
    catalog: [],
    emojis: [],
    customEmojis: [],
    editPos: null,
    selEmoji: "",
    selCeid: "",
    activeCat: "all",
  };

  function haptic(kind){
    try{ tg && tg.HapticFeedback && tg.HapticFeedback.impactOccurred(kind || "light"); }catch(e){}
  }
  let toastTimer = null;
  function showToast(msg){
    const el = document.getElementById("toast");
    el.textContent = msg; el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2500);
  }
  function showAlertModal(title, body){
    document.getElementById("alertModalTitle").textContent = title || "Notice";
    document.getElementById("alertModalBody").textContent = body || "";
    document.getElementById("alertModalBg").classList.add("open");
  }
  document.getElementById("alertModalClose").onclick = () => document.getElementById("alertModalBg").classList.remove("open");
  document.getElementById("alertModalBg").onclick = e => { if (e.target.id === "alertModalBg") document.getElementById("alertModalBg").classList.remove("open"); };

  // Image Card Lightbox
  const liveImgWrap = document.getElementById("liveImgWrap");
  const liveCardImg = document.getElementById("liveCardImg");
  const imgLightbox = document.getElementById("imgLightbox");
  const lightboxImg = document.getElementById("lightboxImg");
  liveCardImg.onload = () => { liveImgWrap.classList.add("loaded"); };
  liveCardImg.onerror = () => { liveImgWrap.classList.add("hidden"); liveImgWrap.classList.remove("loaded"); };
  liveCardImg.onclick = () => {
    if (!liveCardImg.src) return;
    lightboxImg.src = liveCardImg.src;
    imgLightbox.classList.add("open");
    haptic();
  };
  imgLightbox.onclick = () => imgLightbox.classList.remove("open");

  function updateCardImage(url){
    if (url){
      liveImgWrap.classList.remove("hidden", "loaded");
      if (liveCardImg.getAttribute("src") !== url){
        liveCardImg.src = url;
      } else if (liveCardImg.complete && liveCardImg.naturalWidth > 0){
        liveImgWrap.classList.add("loaded");
      }
    } else {
      liveImgWrap.classList.add("hidden");
      liveImgWrap.classList.remove("loaded");
      liveCardImg.removeAttribute("src");
    }
  }

  function colorClass(st){
    if (st === "primary") return "c-primary";
    if (st === "success") return "c-success";
    if (st === "danger") return "c-danger";
    return "c-default";
  }
  function typeShort(t){ return {url:"", popup:"POP", alert:"ALT", copy:"CPY", web_app:"APP"}[t] || ""; }

  function renderTelegramHtml(raw){
    const s = String(raw || "");
    if (!s.trim()) return "";
    let esc = s
      .replace(/&(?!(?:amp|lt|gt|quot|apos|nbsp|#\d+|#x[0-9a-f]+);)/gi, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    esc = esc.replace(/&lt;blockquote\s+expandable\s*&gt;([\s\S]*?)&lt;\/blockquote&gt;/gi, (_m, inner) => {
      return `<blockquote class="exp" onclick="this.classList.toggle('open')"><div class="bq-inner">${inner}</div></blockquote>`;
    });
    esc = esc.replace(/&lt;blockquote&gt;/gi, "<blockquote>").replace(/&lt;\/blockquote&gt;/gi, "</blockquote>");
    esc = esc.replace(/&lt;(\/?)(b|strong|i|em|u|ins|s|strike|del|code|pre)&gt;/gi, "<$1$2>");
    esc = esc.replace(/&lt;tg-spoiler&gt;/gi, '<span class="tg-spoiler" onclick="this.classList.toggle(\'rev\')">');
    esc = esc.replace(/&lt;\/tg-spoiler&gt;/gi, "</span>");
    esc = esc.replace(/&lt;a\s+href=(?:&quot;|"|')((?:https?:\/\/|tg:\/\/)[^"'&]+)(?:&quot;|"|')&gt;/gi, '<a href="$1" target="_blank" rel="noopener">');
    esc = esc.replace(/&lt;\/a&gt;/gi, "</a>");
    esc = esc.replace(/&lt;tg-emoji[^&]*&gt;/gi, "").replace(/&lt;\/tg-emoji&gt;/gi, "");
    return esc;
  }

  function openExternalLink(url){
    if (!url) return;
    try{
      if (tg && /^https?:\/\/t\.me\//i.test(url) && typeof tg.openTelegramLink === "function"){
        tg.openTelegramLink(url); return;
      }
      if (tg && typeof tg.openLink === "function"){
        tg.openLink(url); return;
      }
    }catch(e){}
    window.open(url, "_blank", "noopener");
  }

  function syncEditorVisibility(){
    const showEdit = state.canEdit && state.editing;
    document.getElementById("editorTextCard").classList.toggle("hidden", !showEdit);
    document.getElementById("editorButtonsCard").classList.toggle("hidden", !showEdit);
    document.getElementById("saveBar").classList.toggle("hidden", !showEdit);
    document.getElementById("openSlotsBtn").classList.toggle("hidden", !(showEdit && state.allowAllSlots));
    document.getElementById("peerTabs").classList.toggle("hidden", !(showEdit && state.peers && state.peers.length > 1));

    const mtBtn = document.getElementById("modeToggleBtn");
    if (state.canEdit){
      mtBtn.classList.remove("hidden");
      mtBtn.textContent = showEdit ? "👀 Preview" : "✏️ Edit Card";
      mtBtn.classList.toggle("primary", !showEdit);
    } else {
      mtBtn.classList.add("hidden");
    }
    document.getElementById("slotSub").textContent = showEdit
      ? `Editing · ${state.slot}`
      : (state.isYakeen ? "Tap any batch button to switch live syllabus" : "Complete Live Group Card");
  }

  document.getElementById("modeToggleBtn").onclick = () => {
    if (!state.canEdit) return;
    state.editing = !state.editing;
    haptic();
    syncEditorVisibility();
    renderLivePreview();
  };

  function getActivePreviewData(){
    if (state.isYakeen && state.activeBatch && state.batchPreviews && state.batchPreviews[state.activeBatch]){
      const bp = state.batchPreviews[state.activeBatch];
      let html = bp.html || "";
      if (state.canEdit && state.editing && state.text && state.text.trim() && !html.includes(state.text.trim())){
        html = html + "\n\n" + state.text.trim();
      }
      const rows = (state.canEdit && state.editing) ? state.rows : (bp.rows || state.rows);
      return { html, rows, nativeRows: [] };
    }
    const html = (state.canEdit && state.editing) ? state.text : (state.previewText || state.text);
    return { html, rows: state.rows, nativeRows: state.nativeRows || [] };
  }

  function renderLivePreview(){
    updateCardImage(state.mediaUrl);

    const active = getActivePreviewData();
    const bubble = document.getElementById("liveBubble");
    const rendered = renderTelegramHtml(active.html);
    if (rendered){
      bubble.classList.remove("hidden");
      bubble.innerHTML = rendered;
    } else if (state.mediaUrl){
      bubble.classList.add("hidden");
    } else {
      bubble.classList.remove("hidden");
      bubble.innerHTML = "<i>(No message text set)</i>";
    }

    const pk = document.getElementById("livePreviewKb");
    pk.innerHTML = "";

    // 1. Fixed interactive buttons (e.g. Yakeen 5 batch selectors)
    (state.fixedRows || []).forEach(row => {
      const pr = document.createElement("div");
      pr.className = "preview-row";
      row.forEach(b => {
        const btn = document.createElement("button");
        btn.type = "button";
        const isActive = Boolean(b.batch_key && b.batch_key === state.activeBatch);
        btn.className = `preview-btn ${colorClass(b.style)}` + (isActive ? " batch-active" : "");
        btn.textContent = b.text || "Button";
        btn.onclick = async () => {
          haptic("medium");
          if (b.batch_key){
            if (state.batchPreviews && state.batchPreviews[b.batch_key]){
              state.activeBatch = b.batch_key;
              renderLivePreview();
              showToast(`Switched to ${b.text} ✨`);
            } else {
              try{
                const res = await fetch(`/api/button-studio/preview?slot=${encodeURIComponent(state.slot)}&cid=${state.cid}&batch=${encodeURIComponent(b.batch_key)}`);
                const d = await res.json();
                if (d.ok){
                  state.batchPreviews = d.batch_previews || state.batchPreviews;
                  state.activeBatch = d.active_batch || b.batch_key;
                  renderLivePreview();
                  showToast(`Switched to ${b.text} ✨`);
                }
              }catch(e){ showToast(`Could not load ${b.text}`); }
            }
          } else {
            showToast(`Button: ${b.text}`);
          }
        };
        pr.appendChild(btn);
      });
      pk.appendChild(pr);
    });

    // 2. Native / live-captured group buttons (e.g. 💬 DOUBTS DISCUSSION, Register, Tap to Claim)
    const seenKeys = new Set();
    const renderActionButton = (b, isEditableCustom, rIdx, cIdx) => {
      const label = (b.emoji ? b.emoji + " " : "") + (b.text || "Button");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `preview-btn ${colorClass(b.style)}`;
      btn.textContent = label;
      btn.onclick = () => {
        haptic();
        if (isEditableCustom && state.canEdit && state.editing && rIdx < state.rows.length && cIdx < state.rows[rIdx].length){
          openBtnModal(rIdx, cIdx, false);
          return;
        }
        if (b.type === "url" || b.type === "web_app"){
          openExternalLink(b.value);
        } else if (b.type === "copy"){
          if (navigator.clipboard) navigator.clipboard.writeText(b.value || "").catch(()=>{});
          showToast(`📋 Copied: ${b.value}`);
        } else if (b.type === "alert"){
          showAlertModal(b.text || "Notice", b.value || "");
        } else {
          showToast(b.value || b.text || "✨ ELISHA");
        }
      };
      return btn;
    };

    (active.nativeRows || []).forEach(row => {
      const pr = document.createElement("div");
      pr.className = "preview-row";
      row.forEach(b => {
        if (b.batch_key && state.isYakeen) return;
        seenKeys.add(`${(b.text||"").toLowerCase()}|${(b.value||"").toLowerCase()}`);
        pr.appendChild(renderActionButton(b, false, -1, -1));
      });
      if (pr.children.length) pk.appendChild(pr);
    });

    // 3. Custom Easy Buttons
    (active.rows || []).forEach((row, rIdx) => {
      const pr = document.createElement("div");
      pr.className = "preview-row";
      row.forEach((b, cIdx) => {
        const k = `${(b.text||"").toLowerCase()}|${(b.value||"").toLowerCase()}`;
        if (!state.editing && seenKeys.has(k)) return;
        pr.appendChild(renderActionButton(b, true, rIdx, cIdx));
      });
      if (pr.children.length) pk.appendChild(pr);
    });
  }

  function renderPeers(){
    const wrap = document.getElementById("peerTabs");
    wrap.innerHTML = "";
    if (!state.canEdit || !state.peers || state.peers.length < 2){
      wrap.classList.add("hidden");
      return;
    }
    wrap.classList.toggle("hidden", !state.editing);
    state.peers.forEach(p => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "peer-tab" + (p.key === state.slot ? " active" : "");
      b.textContent = `${p.icon} ${p.label}`;
      b.onclick = () => { if (p.key !== state.slot) loadSlot(p.key, p.cid); };
      wrap.appendChild(b);
    });
  }

  function renderGrid(){
    const wrap = document.getElementById("rowsWrap");
    wrap.innerHTML = "";
    const totalBtns = state.rows.reduce((a, r) => a + r.length, 0);
    document.getElementById("btnCountLbl").textContent = `🔘 Inline Buttons (${totalBtns} · ${state.rows.length} row${state.rows.length===1?"":"s"})`;

    const fn = document.getElementById("fixedBtnsNote");
    if (state.isYakeen){
      fn.classList.remove("hidden");
      fn.textContent = "The 5 batch selector buttons stay automatically on top (tap them above to switch live test syllabus). Any buttons you add below appear right underneath them.";
    } else {
      fn.classList.add("hidden");
    }

    if (!state.rows.length){
      wrap.innerHTML = `<div class="empty-state">No custom buttons added yet.<br/>Tap <b>Add row</b> below to create colorful buttons!</div>`;
    } else {
      state.rows.forEach((row, rIdx) => {
        const rEl = document.createElement("div");
        rEl.className = "btn-row";
        if (state.rows.length > 1){
          const mv = document.createElement("div");
          mv.className = "row-mv";
          const up = document.createElement("button");
          up.type = "button"; up.className = "mv-b"; up.textContent = "▲"; up.disabled = rIdx === 0;
          up.onclick = () => { [state.rows[rIdx-1], state.rows[rIdx]] = [state.rows[rIdx], state.rows[rIdx-1]]; haptic(); renderGrid(); };
          const dn = document.createElement("button");
          dn.type = "button"; dn.className = "mv-b"; dn.textContent = "▼"; dn.disabled = rIdx === state.rows.length - 1;
          dn.onclick = () => { [state.rows[rIdx+1], state.rows[rIdx]] = [state.rows[rIdx], state.rows[rIdx+1]]; haptic(); renderGrid(); };
          mv.append(up, dn);
          rEl.appendChild(mv);
        }
        const items = document.createElement("div");
        items.className = "btn-row-items";
        row.forEach((b, cIdx) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = `tg-btn ${colorClass(b.style)}`;
          const em = b.emoji ? `<span>${b.emoji}</span>` : (b.icon_custom_emoji_id ? `<span>✨</span>` : "");
          const tag = typeShort(b.type);
          btn.innerHTML = `${em}<span class="tg-btn-txt"></span>${tag ? `<span class="tg-btn-tag">${tag}</span>` : ""}`;
          btn.querySelector(".tg-btn-txt").textContent = b.text || "Button";
          btn.onclick = () => openBtnModal(rIdx, cIdx, false);
          items.appendChild(btn);
        });
        rEl.appendChild(items);
        if (row.length < 6){
          const plus = document.createElement("button");
          plus.type = "button"; plus.className = "add-col-btn"; plus.textContent = "+";
          plus.onclick = () => openBtnModal(rIdx, row.length, true);
          rEl.appendChild(plus);
        }
        wrap.appendChild(rEl);
      });
    }
    document.getElementById("groupPrevSwitch").classList.toggle("on", Boolean(state.groupPreviewBtn));
    renderLivePreview();
  }

  const msgArea = document.getElementById("msgTextArea");
  msgArea.oninput = () => { state.text = msgArea.value; state.previewText = msgArea.value; renderLivePreview(); };
  function wrapSelection(openTag, closeTag, fallbackText){
    const s = msgArea.selectionStart || 0;
    const e = msgArea.selectionEnd || 0;
    const val = msgArea.value;
    const sel = val.slice(s, e) || fallbackText;
    const next = val.slice(0, s) + openTag + sel + closeTag + val.slice(e);
    msgArea.value = next; state.text = next; state.previewText = next; msgArea.focus();
    const pos = s + openTag.length + sel.length + closeTag.length;
    msgArea.setSelectionRange(pos, pos);
    renderLivePreview(); haptic();
  }
  document.querySelectorAll(".fmt-btn[data-wrap]").forEach(btn => {
    btn.onclick = () => {
      const tag = btn.dataset.wrap;
      wrapSelection(`<${tag}>`, `</${tag}>`, tag === "blockquote" ? "Your quoted text here" : "text");
    };
  });
  document.getElementById("insExpQuoteBtn").onclick = () => wrapSelection("<blockquote expandable>", "</blockquote>", "Long note or details that expand when tapped...");
  document.getElementById("insLinkBtn").onclick = () => wrapSelection('<a href="https://t.me/YourLink">', "</a>", "Click Here");
  document.getElementById("tipsToggle").onclick = () => {
    const b = document.getElementById("tipsBody");
    document.getElementById("tipsArrow").textContent = b.classList.toggle("open") ? "▴" : "▾";
  };
  document.getElementById("resetTextBtn").onclick = () => {
    state.text = state.defaultText || ""; state.previewText = state.text; msgArea.value = state.text; renderLivePreview(); showToast("Default text restored — tap SAVE");
  };
  document.getElementById("groupPrevSwitch").onclick = () => {
    state.groupPreviewBtn = !state.groupPreviewBtn;
    document.getElementById("groupPrevSwitch").classList.toggle("on", state.groupPreviewBtn);
    haptic();
  };

  const fType = document.getElementById("fType");
  const fName = document.getElementById("fName");
  const fVal = document.getElementById("fVal");
  const fValLbl = document.getElementById("fValLbl");
  const fColor = document.getElementById("fColor");
  const fCeid = document.getElementById("fCeid");
  const ceidRow = document.getElementById("ceidRow");

  function syncValLabel(){
    const t = fType.value;
    if (t === "url"){ fValLbl.textContent = "Link"; fVal.placeholder = "https://t.me/c/4424008724/98"; }
    else if (t === "popup"){ fValLbl.textContent = "Popup Text (Toast)"; fVal.placeholder = "Short toast message…"; }
    else if (t === "alert"){ fValLbl.textContent = "Alert Text (Modal)"; fVal.placeholder = "Important notice or rule…"; }
    else if (t === "copy"){ fValLbl.textContent = "Text to Copy"; fVal.placeholder = "NEET2027"; }
    else { fValLbl.textContent = "WebApp HTTPS URL"; fVal.placeholder = "https://app.elishaacademy.dpdns.org"; }
  }
  fType.onchange = syncValLabel;
  function syncSwatches(){
    const c = fColor.value;
    document.querySelectorAll("#colorSwatches .sw").forEach(el => el.classList.toggle("active", el.dataset.c === c));
  }
  fColor.onchange = syncSwatches;
  document.querySelectorAll("#colorSwatches .sw").forEach(el => {
    el.onclick = () => { fColor.value = el.dataset.c; syncSwatches(); haptic(); };
  });

  function renderEmojiPicker(filterTxt){
    const grid = document.getElementById("emojiGrid");
    grid.innerHTML = "";
    const q = (filterTxt || "").trim().toLowerCase();
    const plus = document.createElement("button");
    plus.type = "button"; plus.className = "em-chip em-plus"; plus.textContent = "+";
    plus.onclick = () => { ceidRow.classList.toggle("show"); if (ceidRow.classList.contains("show")) fCeid.focus(); };
    grid.appendChild(plus);
    const clr = document.createElement("button");
    clr.type = "button"; clr.className = "em-chip" + (!state.selEmoji && !state.selCeid ? " active" : ""); clr.textContent = "∅";
    clr.onclick = () => { state.selEmoji = ""; state.selCeid = ""; fCeid.value = ""; renderEmojiPicker(q); haptic(); };
    grid.appendChild(clr);
    state.customEmojis.forEach(ce => {
      if (q && !(ce.name.toLowerCase().includes(q) || ce.emoji.includes(q) || ce.id.includes(q))) return;
      const b = document.createElement("button");
      b.type = "button"; b.className = "em-chip" + (state.selCeid === ce.id ? " active" : ""); b.textContent = ce.emoji || "✨";
      b.onclick = () => { state.selEmoji = ce.emoji || ""; state.selCeid = ce.id; fCeid.value = ce.id; ceidRow.classList.add("show"); renderEmojiPicker(q); haptic(); };
      grid.appendChild(b);
    });
    state.emojis.forEach(item => {
      if (q && !(item.n.includes(q) || item.e.includes(q))) return;
      const b = document.createElement("button");
      b.type = "button"; b.className = "em-chip" + (state.selEmoji === item.e && !state.selCeid ? " active" : ""); b.textContent = item.e;
      b.onclick = () => { state.selEmoji = item.e; state.selCeid = ""; fCeid.value = ""; renderEmojiPicker(q); haptic(); };
      grid.appendChild(b);
    });
  }
  document.getElementById("emojiSearch").oninput = e => renderEmojiPicker(e.target.value);
  fCeid.oninput = () => { state.selCeid = fCeid.value.trim(); };
  document.getElementById("clearCeidBtn").onclick = () => { fCeid.value = ""; state.selCeid = ""; renderEmojiPicker(document.getElementById("emojiSearch").value); };

  function openBtnModal(rIdx, cIdx, isNew){
    if (!state.canEdit) return;
    state.editPos = { r: rIdx, c: cIdx, isNew };
    const existing = (!isNew && state.rows[rIdx] && state.rows[rIdx][cIdx]) ? state.rows[rIdx][cIdx] : null;
    document.getElementById("modalTitle").textContent = isNew ? "Add button" : "Manage button";
    fType.value = existing ? (existing.type || "url") : "url";
    fName.value = existing ? (existing.text || "") : "";
    fVal.value = existing ? (existing.value || "") : "";
    fColor.value = existing ? (existing.style || "") : "primary";
    state.selEmoji = existing ? (existing.emoji || "") : "";
    state.selCeid = existing ? (existing.icon_custom_emoji_id || "") : "";
    fCeid.value = state.selCeid;
    ceidRow.classList.toggle("show", Boolean(state.selCeid));
    document.getElementById("emojiSearch").value = "";
    document.getElementById("mDeleteBtn").style.visibility = isNew ? "hidden" : "visible";
    syncValLabel(); syncSwatches(); renderEmojiPicker("");
    document.getElementById("btnModalBg").classList.add("open");
    haptic();
  }
  function closeBtnModal(){ document.getElementById("btnModalBg").classList.remove("open"); }
  document.getElementById("closeModalBtn").onclick = closeBtnModal;
  document.getElementById("btnModalBg").onclick = e => { if (e.target.id === "btnModalBg") closeBtnModal(); };

  document.getElementById("mSaveBtn").onclick = () => {
    const name = fName.value.trim();
    let val = fVal.value.trim();
    const type = fType.value;
    if (!name){ showToast("⚠️ Enter a button name"); fName.focus(); return; }
    if (!val){ showToast("⚠️ Enter a link or text value"); fVal.focus(); return; }
    if ((type === "url" || type === "web_app") && !/^(https?:\/\/|tg:\/\/|@)/i.test(val)){
      if (val.includes(".")) val = "https://" + val;
      else { showToast("⚠️ Enter a valid URL (https:// or t.me/...)"); fVal.focus(); return; }
    }
    const item = { type, text: name, value: val };
    if (fColor.value) item.style = fColor.value;
    if (state.selEmoji) item.emoji = state.selEmoji;
    const ceid = fCeid.value.trim();
    if (ceid && /^\d+$/.test(ceid)) item.icon_custom_emoji_id = ceid;

    const { r, c, isNew } = state.editPos;
    if (r >= state.rows.length) state.rows.push([item]);
    else if (isNew) state.rows[r].push(item);
    else state.rows[r][c] = item;
    haptic("medium"); closeBtnModal(); renderGrid();
  };
  document.getElementById("mDeleteBtn").onclick = () => {
    const { r, c, isNew } = state.editPos || {};
    if (!isNew && state.rows[r]){
      state.rows[r].splice(c, 1);
      if (!state.rows[r].length) state.rows.splice(r, 1);
      haptic("medium"); renderGrid();
    }
    closeBtnModal();
  };
  document.getElementById("addRowBtn").onclick = () => openBtnModal(state.rows.length, 0, true);
  document.getElementById("clearBtnsBtn").onclick = () => { state.rows = []; renderGrid(); showToast("Cleared — tap SAVE to apply"); };

  function renderSlotsDrawer(){
    const tabs = document.getElementById("catTabs");
    tabs.innerHTML = "";
    [{id:"all", label:"⚡ All (64)"}, ...state.categories].forEach(c => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cat-tab" + (state.activeCat === c.id ? " active" : "");
      b.textContent = c.label;
      b.onclick = () => { state.activeCat = c.id; renderSlotsDrawer(); };
      tabs.appendChild(b);
    });
    const q = (document.getElementById("slotSearch").value || "").trim().toLowerCase();
    const list = document.getElementById("slotList");
    list.innerHTML = "";
    state.catalog.forEach(s => {
      if (state.activeCat !== "all" && s.category !== state.activeCat) return;
      if (q && !(s.label.toLowerCase().includes(q) || s.key.toLowerCase().includes(q) || s.desc.toLowerCase().includes(q))) return;
      const it = document.createElement("div");
      it.className = "slot-item" + (s.key === state.slot ? " active" : "");
      it.innerHTML = `<div class="slot-item-l"><div class="slot-item-t">${s.icon} ${s.label}</div><div class="slot-item-d">${s.desc}</div></div><div class="slot-cnt ${s.count ? "" : "zero"}">${s.count ? "Active" : "Default"}</div>`;
      it.onclick = () => {
        document.getElementById("slotsModalBg").classList.remove("open");
        loadSlot(s.key, s.per_group ? state.cid : 0);
      };
      list.appendChild(it);
    });
  }
  document.getElementById("openSlotsBtn").onclick = () => { renderSlotsDrawer(); document.getElementById("slotsModalBg").classList.add("open"); };
  document.getElementById("closeSlotsBtn").onclick = () => document.getElementById("slotsModalBg").classList.remove("open");
  document.getElementById("slotsModalBg").onclick = e => { if (e.target.id === "slotsModalBg") document.getElementById("slotsModalBg").classList.remove("open"); };
  document.getElementById("slotSearch").oninput = renderSlotsDrawer;

  async function loadSlot(slotKey, cid){
    state.slot = slotKey;
    state.cid = cid;
    try{
      if (!state.tk){
        const res = await fetch(`/api/button-studio/preview?slot=${encodeURIComponent(slotKey)}&cid=${cid}`);
        const data = await res.json();
        if (!data.ok){ showToast("Preview unavailable"); return; }
        state.canEdit = false;
        state.editing = false;
        state.meta = data.meta || {};
        state.text = data.text || "";
        state.previewText = data.text || "";
        state.rows = data.rows || [];
        state.nativeRows = [];
        state.fixedRows = data.fixed_rows || [];
        state.mediaUrl = data.media_url || "";
        state.activeBatch = data.active_batch || "";
        state.batchPreviews = data.batch_previews || {};
        state.isYakeen = Object.keys(state.batchPreviews).length > 0;
        document.getElementById("slotIcon").textContent = state.meta.icon || "✨";
        document.getElementById("slotTitle").textContent = state.meta.label || slotKey;
        const sp = document.getElementById("sourcePill");
        sp.classList.remove("hidden");
        sp.textContent = state.isYakeen ? "Interactive" : (state.mediaUrl ? "HD Card" : "Live Card");
        syncEditorVisibility();
        renderLivePreview();
        return;
      }

      const url = `/api/button-studio/load?slot=${encodeURIComponent(slotKey)}&cid=${cid}&scope=${encodeURIComponent(state.scope)}&tk=${encodeURIComponent(state.tk)}&title=${encodeURIComponent(state.titleHint)}`;
      const res = await fetch(url, { headers: tg && tg.initData ? {"X-Telegram-Init-Data": tg.initData} : {} });
      const data = await res.json();
      if (!data.ok){
        state.tk = "";
        return loadSlot(slotKey, cid);
      }

      state.canEdit = true;
      state.meta = data.meta || {};
      state.text = data.text || "";
      state.previewText = data.preview_text || data.text || "";
      state.defaultText = data.default_text || "";
      state.rows = data.rows || [];
      state.nativeRows = data.native_rows || [];
      state.fixedRows = data.fixed_rows || [];
      state.mediaUrl = data.media_url || "";
      state.groupPreviewBtn = Boolean(data.group_preview_btn);
      state.source = data.source || "default";
      state.isYakeen = Boolean(data.is_yakeen);
      state.activeBatch = data.active_batch || "";
      state.batchPreviews = data.batch_previews || {};
      state.peers = data.peers || [];
      state.allowAllSlots = Boolean(data.allow_all_slots);
      state.categories = data.categories || [];
      state.catalog = data.catalog || [];
      state.emojis = data.emojis || [];
      state.customEmojis = data.custom_emojis || [];

      document.getElementById("slotIcon").textContent = state.meta.icon || "⚡";
      document.getElementById("slotTitle").textContent = state.meta.label || slotKey;
      document.getElementById("textEditorHeading").textContent = state.isYakeen
        ? "📝 Custom Footer Note & Quotes"
        : "📝 Message Text & Quotes";
      msgArea.placeholder = state.isYakeen
        ? "Optional custom footer shown below the live test syllabus (Quotes & HTML supported)…"
        : "Write or edit the complete message text (HTML & Quotes supported)…";

      const sp = document.getElementById("sourcePill");
      sp.classList.remove("hidden");
      sp.textContent = state.source === "custom" ? "✨ Custom Saved" : (state.mediaUrl ? "🖼️ HD Card" : "📌 Live Config");

      msgArea.value = state.text;
      renderPeers();
      syncEditorVisibility();
      renderGrid();
    }catch(err){
      showToast("⚠️ Connection error");
    }
  }

  document.getElementById("saveAllBtn").onclick = async () => {
    if (!state.canEdit) return;
    const btn = document.getElementById("saveAllBtn");
    btn.disabled = true; btn.textContent = "SAVING…";
    try{
      const res = await fetch("/api/button-studio/save", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(tg && tg.initData ? {"X-Telegram-Init-Data": tg.initData} : {}),
        },
        body: JSON.stringify({
          slot: state.slot,
          cid: state.cid,
          tk: state.tk,
          initData: tg ? tg.initData : "",
          text: msgArea.value,
          rows: state.rows,
          group_preview_btn: state.groupPreviewBtn,
        }),
      });
      const data = await res.json();
      if (!data.ok){ showToast("❌ " + (data.error || "Save failed")); }
      else {
        state.text = data.text || "";
        state.previewText = data.preview_text || data.text || "";
        state.rows = data.rows || [];
        state.groupPreviewBtn = Boolean(data.group_preview_btn);
        if (data.batch_previews && Object.keys(data.batch_previews).length) state.batchPreviews = data.batch_previews;
        state.customEmojis = data.custom_emojis || state.customEmojis;
        msgArea.value = state.text;
        document.getElementById("sourcePill").textContent = "✨ Custom Saved";
        if (data.counts) state.catalog.forEach(s => { s.count = data.counts[s.key] || 0; });
        renderGrid();
        haptic("heavy");
        showToast(`✅ Saved (${data.button_count} buttons) & synced!`);
      }
    }catch(err){
      showToast("⚠️ Network error while saving");
    }finally{
      btn.disabled = false; btn.textContent = "SAVE COMPLETE CARD";
    }
  };

  document.getElementById("resetAllBtn").onclick = async () => {
    if (!state.canEdit) return;
    try{
      const res = await fetch("/api/button-studio/reset", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({ slot: state.slot, cid: state.cid, tk: state.tk, initData: tg ? tg.initData : "" }),
      });
      const data = await res.json();
      if (data.ok){
        state.text = data.text || "";
        state.previewText = data.preview_text || data.text || "";
        state.rows = data.rows || [];
        state.groupPreviewBtn = Boolean(data.group_preview_btn);
        if (data.batch_previews && Object.keys(data.batch_previews).length) state.batchPreviews = data.batch_previews;
        msgArea.value = state.text;
        document.getElementById("sourcePill").textContent = "📄 Default";
        renderGrid();
        showToast("↺ Reset to default!");
      }
    }catch(err){
      showToast("⚠️ Reset failed");
    }
  };

  loadSlot(state.slot, state.cid);
})();
</script>
</body>
</html>
"""

# -*- coding: utf-8 -*-
"""ELISHA Academy Pro v3.0 — Async aiohttp Server (Avatars, PDF Upload & Viewer, Separate Paid Engine, Owner RBAC)."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import parse_qsl

from aiohttp import web

from app.services import miniapp_db as db
from app.services import miniapp_ai as ai
from app.services import miniapp_payments as pay
from app.services.miniapp_avatars import PRESET_BY_ID

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
MINIAPP_DIR = ROOT / "app" / "miniapp"
INDEX_FILE = MINIAPP_DIR / "index.html"

_BOT_APPLICATION: Any = None
_SYNC_TASK: asyncio.Task | None = None
_AVATAR_FETCH_LOCK = asyncio.Lock()

FALLBACK_BOT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
    '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#059669"/><stop offset="100%" stop-color="#4f46e5"/></linearGradient></defs>'
    '<rect width="120" height="120" rx="60" fill="url(#bg)"/>'
    '<text x="60" y="75" text-anchor="middle" font-family="sans-serif" font-size="54" font-weight="800" fill="#fff">E</text></svg>'
)


def _fallback_user_svg(letter: str = "S") -> str:
    ch = re.sub(r"[^A-Za-z0-9]", "", (letter or "S"))[:1].upper() or "S"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
        '<defs><linearGradient id="ug" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#0d9488"/><stop offset="100%" stop-color="#4f46e5"/></linearGradient></defs>'
        f'<rect width="120" height="120" rx="60" fill="url(#ug)"/>'
        f'<text x="60" y="74" text-anchor="middle" font-family="sans-serif" font-size="48" font-weight="800" fill="#fff">{ch}</text></svg>'
    )


def _get_bot_token() -> str:
    tok = (os.environ.get("BOT_TOKEN") or "").strip()
    if tok:
        return tok
    env_p = ROOT / ".env"
    if env_p.is_file():
        try:
            for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = line.strip()
                if s.startswith("BOT_TOKEN="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""


def verify_telegram_init_data(init_data: str) -> dict[str, Any] | None:
    if not init_data:
        return None
    token = _get_bot_token()
    if not token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        recv_hash = pairs.pop("hash", "")
        if not recv_hash:
            return None
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc_hash, recv_hash):
            return None
        user_raw = pairs.get("user")
        if not user_raw:
            return None
        u = json.loads(user_raw)
        if not isinstance(u, dict) or not u.get("id"):
            return None
        return u
    except Exception:
        return None


def _resolve_request_user(request: web.Request) -> dict[str, Any] | None:
    init_data = request.headers.get("X-Telegram-Init-Data", "").strip() or request.query.get("initData", "").strip()
    tg_user = verify_telegram_init_data(init_data)
    if tg_user is not None:
        return db.ensure_user(
            int(tg_user["id"]),
            username=str(tg_user.get("username") or ""),
            first_name=str(tg_user.get("first_name") or "Scholar"),
            last_name=str(tg_user.get("last_name") or ""),
            photo_url=str(tg_user.get("photo_url") or ""),
        )
    host = (request.remote or "").strip()
    if host in ("127.0.0.1", "::1", "localhost"):
        dev_uid = request.headers.get("X-Dev-User-Id", "").strip() or request.query.get("dev_uid", "").strip()
        if dev_uid.isdigit():
            uid = int(dev_uid)
            if db.is_owner_id(uid):
                ok_key = request.headers.get("X-Owner-Key", "").strip() or request.query.get("owner_key", "").strip()
                tok = _get_bot_token()
                if not ok_key or not tok or ok_key != tok[:16]:
                    return None
            return db.ensure_user(uid, first_name="Preview User")
    return None


def _require_user(request: web.Request, *, allow_during_maintenance: bool = False) -> dict[str, Any]:
    u = _resolve_request_user(request)
    if u is None:
        raise web.HTTPUnauthorized(
            text=json.dumps({"error": "Please open this Mini App from inside Telegram."}),
            content_type="application/json",
        )
    if not db.is_owner_id(u["user_id"]):
        if not allow_during_maintenance:
            st = db.get_app_settings()
            if bool(st.get("maintenance_mode")):
                m_msg = str(st.get("maintenance_message") or "The app is currently being updated. Please try again after some time.")
                raise web.HTTPServiceUnavailable(
                    text=json.dumps({"error": m_msg, "maintenance": True}),
                    content_type="application/json",
                )
        if bool(u.get("is_locked")):
            reason = u.get("lock_reason") or "Your account is currently restricted by the Owner."
            raise web.HTTPForbidden(text=json.dumps({"error": reason, "locked": True}), content_type="application/json")
    return u


def _require_owner(request: web.Request) -> dict[str, Any]:
    u = _require_user(request, allow_during_maintenance=True)
    if not db.is_owner_id(u["user_id"]):
        raise web.HTTPForbidden(text=json.dumps({"error": "Owner access required."}), content_type="application/json")
    return u


def _check_feature_lock(user: dict[str, Any], lock_key: str, label: str) -> None:
    if db.is_owner_id(user["user_id"]):
        return
    if db.get_app_settings().get(lock_key):
        raise web.HTTPForbidden(text=json.dumps({"error": f"{label} is currently locked by the Owner.", "feature_locked": True}), content_type="application/json")


def _json_ok(data: Any, status: int = 200) -> web.Response:
    return web.json_response(data, status=status)


# ==============================================================================
# REAL TELEGRAM BOT & USER AVATAR PROXY + 10 CUSTOM SVG AVATARS
# ==============================================================================
async def _download_telegram_avatar(target_user_id: int, cache_file: Path) -> bool:
    if _BOT_APPLICATION is None or not getattr(_BOT_APPLICATION, "bot", None):
        return False
    bot = _BOT_APPLICATION.bot
    try:
        async with _AVATAR_FETCH_LOCK:
            photos = await bot.get_user_profile_photos(user_id=int(target_user_id), limit=1)
            if not photos or not photos.photos or not photos.photos[0]:
                return False
            # Pick crisp medium/small size (~320px) for ultra-fast loading
            sizes = photos.photos[0]
            chosen = sizes[1] if len(sizes) > 1 else sizes[0]
            tg_file = await bot.get_file(chosen.file_id)
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            await tg_file.download_to_drive(custom_path=str(cache_file))
            return cache_file.is_file() and cache_file.stat().st_size > 100
    except Exception as exc:
        logger.debug("Avatar fetch failed for %s: %s", target_user_id, exc)
        return False


async def api_avatar_bot(request: web.Request) -> web.StreamResponse:
    cache_file = db.AVATAR_CACHE_DIR / "bot_avatar.jpg"
    fresh = cache_file.is_file() and (time.time() - cache_file.stat().st_mtime) < 3600
    if not fresh and _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
        try:
            me = await _BOT_APPLICATION.bot.get_me()
            if me and me.id:
                await _download_telegram_avatar(int(me.id), cache_file)
        except Exception:
            pass
    if cache_file.is_file() and cache_file.stat().st_size > 100:
        return web.FileResponse(cache_file, headers={"Cache-Control": "public, max-age=1800"})
    return web.Response(text=FALLBACK_BOT_SVG, content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=300"})


async def api_avatar_user(request: web.Request) -> web.StreamResponse:
    uid_s = request.match_info.get("user_id", "")
    if not uid_s.isdigit():
        return web.Response(text=_fallback_user_svg("S"), content_type="image/svg+xml")
    uid = int(uid_s)
    force_original = request.query.get("original") == "1"

    # Check if user equipped one of the 10 custom avatars
    letter = "S"
    con = db._connect_app()
    try:
        row = con.execute("SELECT first_name, selected_avatar FROM miniapp_users WHERE user_id=?", (uid,)).fetchone()
        if row:
            letter = str(row["first_name"] or "S")[:1]
            sel = str(row["selected_avatar"] or "original")
            if not force_original and sel == "custom_upload":
                try:
                    from app.services import miniapp_profile_gmail_v49 as pg49
                    c_blob = pg49.get_custom_avatar_blob(uid)
                    if c_blob is not None:
                        return web.Response(body=c_blob[0], content_type=c_blob[1], headers={"Cache-Control": "no-cache, must-revalidate"})
                except Exception:
                    pass
            if not force_original and sel != "original" and sel in PRESET_BY_ID:
                return web.Response(text=PRESET_BY_ID[sel]["svg"], content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=300"})
    finally:
        con.close()

    cache_file = db.AVATAR_CACHE_DIR / f"u_{uid}.jpg"
    neg_marker = db.AVATAR_CACHE_DIR / f"u_{uid}.none"
    if cache_file.is_file() and (time.time() - cache_file.stat().st_mtime) < 3600:
        return web.FileResponse(cache_file, headers={"Cache-Control": "public, max-age=1800"})
    if neg_marker.is_file() and (time.time() - neg_marker.stat().st_mtime) < 600:
        return web.Response(text=_fallback_user_svg(letter), content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=300"})

    ok = await _download_telegram_avatar(uid, cache_file)
    if ok:
        neg_marker.unlink(missing_ok=True)
        return web.FileResponse(cache_file, headers={"Cache-Control": "public, max-age=1800"})
    try:
        neg_marker.parent.mkdir(parents=True, exist_ok=True)
        neg_marker.write_text("0", encoding="utf-8")
    except Exception:
        pass
    return web.Response(text=_fallback_user_svg(letter), content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=300"})


async def api_avatar_preset(request: web.Request) -> web.Response:
    av_id = request.match_info.get("avatar_id", "").replace(".svg", "")
    av = PRESET_BY_ID.get(av_id)
    if not av:
        raise web.HTTPNotFound()
    return web.Response(text=av["svg"], content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# ==============================================================================
# STATIC FRONTEND ROUTES
# ==============================================================================
async def index_page(request: web.Request) -> web.StreamResponse:
    if not INDEX_FILE.exists():
        return web.Response(text="ELISHA Mini App UI not installed.", status=404)
    return web.FileResponse(INDEX_FILE, headers={"Cache-Control": "no-cache"})




# ELISHA_TURBO_SPEED_V18
import gzip as _gzip_v18
import hashlib as _hashlib_v18

_BUNDLE_CSS_ORDER = (
    "styles.css",
    "qotd_who.css",
    "practice_pro_v8.css",
    "v9_master.css",
    "recent_activity_v10.css",
    "v11_master.css",
    "v13_sessions.css",
    "splash_v14.css",
    "applock_v15.css",
    "checkout_v17.css",
    "animated_lock_v18_1.css",
    "lock_contrast_v18_3.css",
    "profile_pro_v18_5.css",
    "mock_syllabus_v19.css",
    "studio_v20_pro.css",
    "cbt_nta_v21.css",
    "syllabus_pdf_v22.css",
    "web_auth_v23.css",
    "autopay_support_v24.css",
    "neet_jee_math_v26.css",
    "smart_guard_math_v27.css",
    "practice_studio_v28.css",
    "ultra_ui_v29.css",
    "rich_qformat_v32.css",
    "chat_history_v34.css",
    "ai_10type_v37.css",
    "tunnel_switcher_v38.css",
    "shine_profile_v49.css",
    "font_studio_v51.css",
    "ultra_v52.css",
    "notif_hub_v53.css",
    "prep_vault_v56.css",
    "fullscreen.css",
    "extra_v2.css",
    "support_pro_v61.css",
    "qotd_pro_v62.css",
    "owner_studio_v62.css",
    "cbt_pro_ui_v63.css",
    "studio_polish_v64.css",
    "home_hero_motion_v67.css",
    "universal_fx_v60.css",
)

_RAM_ASSET_CACHE: dict[str, dict[str, Any]] = {}
_QOTD_BG_VERIFY_RUNNING: set[str] = set()


def _get_cached_css_bundle() -> dict[str, Any]:
    files = []
    sig_parts = []
    for name in _BUNDLE_CSS_ORDER:
        fp = MINIAPP_DIR / name
        if fp.is_file():
            st = fp.stat()
            files.append(fp)
            sig_parts.append(f"{name}:{st.st_mtime_ns}:{st.st_size}")
    sig = "|".join(sig_parts)
    cached = _RAM_ASSET_CACHE.get("__bundle_css__")
    if cached and cached.get("sig") == sig:
        return cached
    raw_bytes = "\n\n".join(fp.read_text(encoding="utf-8") for fp in files).encode("utf-8")
    etag = '"' + _hashlib_v18.md5(sig.encode("utf-8")).hexdigest()[:16] + '"'
    entry = {"sig": sig, "etag": etag, "raw": raw_bytes}
    _RAM_ASSET_CACHE["__bundle_css__"] = entry
    return entry


def _get_cached_single_file(fp: Path) -> dict[str, Any]:
    st = fp.stat()
    sig = f"{fp.name}:{st.st_mtime_ns}:{st.st_size}"
    cached = _RAM_ASSET_CACHE.get(fp.name)
    if cached and cached.get("sig") == sig:
        return cached
    raw_bytes = fp.read_bytes()
    etag = '"' + _hashlib_v18.md5(sig.encode("utf-8")).hexdigest()[:16] + '"'
    entry = {"sig": sig, "etag": etag, "raw": raw_bytes}
    _RAM_ASSET_CACHE[fp.name] = entry
    return entry


async def serve_turbo_bundle(request: web.Request, kind: str) -> web.StreamResponse:
    """Serve fast RAM-cached CSS bundle using native aiohttp gzip compression (100% Cloudflare HTTP/2 safe)."""
    entry = await asyncio.to_thread(_get_cached_css_bundle)
    headers = {"Cache-Control": "public, max-age=86400", "ETag": entry["etag"], "Vary": "Accept-Encoding"}
    if request.headers.get("If-None-Match", "") == entry["etag"]:
        return web.Response(status=304, headers=headers)
    resp = web.Response(body=entry["raw"], content_type="text/css", charset="utf-8", headers=headers)
    if "gzip" in (request.headers.get("Accept-Encoding") or "").lower():
        resp.enable_compression(web.ContentCoding.gzip)
    return resp


async def serve_fast_static_file(request: web.Request, target: Path) -> web.StreamResponse:
    """Serve individual JS/CSS assets from RAM with ETag + native aiohttp gzip compression.
    Keeping JS files isolated ensures one plugin can NEVER break another!"""
    entry = await asyncio.to_thread(_get_cached_single_file, target)
    headers = {"Cache-Control": "public, max-age=86400", "ETag": entry["etag"], "Vary": "Accept-Encoding"}
    if request.headers.get("If-None-Match", "") == entry["etag"]:
        return web.Response(status=304, headers=headers)
    ext = target.suffix.lower()
    ctype = "application/javascript" if ext == ".js" else ("text/css" if ext == ".css" else "application/octet-stream")
    if ext in (".js", ".css", ".html", ".svg", ".json"):
        resp = web.Response(body=entry["raw"], content_type=ctype, charset="utf-8", headers=headers)
        if len(entry["raw"]) > 512 and "gzip" in (request.headers.get("Accept-Encoding") or "").lower():
            resp.enable_compression(web.ContentCoding.gzip)
        return resp
    return web.FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


@web.middleware
async def instant_cloud_sync_middleware(request: web.Request, handler):
    """Triggers instant cloud state sync on EVERY successful Mini App write (settings, locks, passes, tests, store)."""
    resp = await handler(request)
    try:
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/"):
            status = int(getattr(resp, "status", 500) or 500)
            if 200 <= status < 400:
                import sync_state
                if hasattr(sync_state, "request_instant_sync"):
                    sync_state.request_instant_sync(f"miniapp:{request.path[:48]}")
    except Exception:
        pass
    return resp


@web.middleware
async def gzip_json_middleware(request: web.Request, handler):
    resp = await handler(request)
    try:
        if (
            isinstance(resp, web.Response)
            and not isinstance(resp, web.FileResponse)
            and resp.body
            and len(resp.body) > 1024
            and not resp.compression
            and "Content-Encoding" not in resp.headers
            and "gzip" in (request.headers.get("Accept-Encoding") or "").lower()
            and (
                (resp.content_type or "").startswith("application/json")
                or (resp.content_type or "").startswith("image/svg+xml")
            )
        ):
            resp.enable_compression(web.ContentCoding.gzip)
    except Exception:
        pass
    return resp


async def _bg_verify_qotd_silent(cycle_date: str, qid: int) -> None:
    if not qid or cycle_date in _QOTD_BG_VERIFY_RUNNING:
        return
    _QOTD_BG_VERIFY_RUNNING.add(cycle_date)
    try:
        from app.services.miniapp_ai_guard import verify_and_filter_questions
        qcon = db._connect_quiz_ro()
        if qcon is None:
            return
        try:
            raw_r = qcon.execute(
                "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id "
                "FROM question_bank WHERE id=?",
                (int(qid),),
            ).fetchone()
        finally:
            qcon.close()
        if not raw_r:
            return
        verified = await verify_and_filter_questions([dict(raw_r)], 1, max_live_ai_calls=1, timeout_budget_s=6.0)
        if verified:
            vq = verified[0]
            def _update_locked():
                con = db._connect_app()
                try:
                    con.execute(
                        "UPDATE qotd_overrides SET question_text=?, option_a=?, option_b=?, option_c=?, option_d=?, "
                        "correct_option=?, explanation=?, ai_verified=1 WHERE qotd_date=? AND question_id=?",
                        (
                            vq["question_text"], vq["option_a"], vq["option_b"], vq["option_c"], vq["option_d"],
                            vq["correct_option"], vq.get("explanation") or "", cycle_date, int(qid),
                        ),
                    )
                    con.commit()
                finally:
                    con.close()
            await asyncio.to_thread(_update_locked)
    except Exception:
        pass
    finally:
        _QOTD_BG_VERIFY_RUNNING.discard(cycle_date)


async def static_asset(request: web.Request) -> web.StreamResponse:
    fname = request.match_info.get("name", "")
    if fname == "bundle.css":
        return await serve_turbo_bundle(request, "css")
    if "/" in fname or "\\" in fname or ".." in fname:
        raise web.HTTPForbidden()
    target = MINIAPP_DIR / fname
    if not target.is_file():
        raise web.HTTPNotFound()
    return await serve_fast_static_file(request, target)


# ==============================================================================
# STUDENT & SHARED API ROUTES
# ==============================================================================

# ELISHA_RECENT_ACTIVITY_API_V10
async def api_recent_activity(request: web.Request) -> web.Response:
    user = _require_user(request)
    data = await asyncio.to_thread(
        db.get_recent_activity,
        int(user["user_id"]),
        limit_sessions=int(request.query.get("limit_sessions", "15") or 15),
        limit_questions=int(request.query.get("limit_questions", "50") or 50),
        subject=request.query.get("subject", "All"),
        status=request.query.get("status", "all"),
        query=request.query.get("q", ""),
    )
    return _json_ok(data)


async def api_bootstrap(request: web.Request) -> web.Response:
    user = _require_user(request, allow_during_maintenance=True)
    st = db.get_app_settings()
    if bool(st.get("maintenance_mode")) and not db.is_owner_id(user["user_id"]):
        return _json_ok({
            "maintenance": True,
            "maintenance_message": str(st.get("maintenance_message") or "The app is currently being updated. Please try again after some time."),
            "bot_avatar_url": "/api/avatar/bot",
            "user": {"user_id": user["user_id"], "is_owner": False},
            "settings": st,
        })
    try:
        from app.services import miniapp_security_audit as _sec
        asyncio.create_task(asyncio.to_thread(_sec.log_user_activity, int(user["user_id"]), category="app", action="app_open", title="Opened ✨ELISHA ACADEMY", details="Mini App session started"))
    except Exception:
        pass
    data = await asyncio.to_thread(db.get_dashboard_data, user)
    # Attach lock_status directly so frontend needs 0 extra startup requests!
    try:
        from app.services import miniapp_security_audit as _sec
        data["lock_status"] = await asyncio.to_thread(_sec.get_lock_status_for_user, int(user["user_id"]), include_secret=False)
    except Exception:
        pass
    # Non-blocking background AI verification for QOTD (NEVER delays startup!)
    if data.get("qotd") and data["qotd"].get("id") and not data["qotd"].get("ai_verified"):
        asyncio.create_task(_bg_verify_qotd_silent(str(data["qotd"].get("qotd_date") or ""), int(data["qotd"]["id"])))
    return _json_ok(data)


async def api_user_prefs(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    changes: dict[str, Any] = {}
    if "daily_goal" in body:
        changes["daily_goal"] = max(10, min(500, int(body["daily_goal"])))
    if "ui_scale" in body and body["ui_scale"] in ("normal", "large", "xlarge"):
        changes["ui_scale"] = body["ui_scale"]
    if "theme" in body and body["theme"] in db.VALID_THEMES:
        st = db.get_app_settings()
        if st.get("theme_policy", "user_choice") == "user_choice" or db.is_owner_id(user["user_id"]):
            changes["theme"] = body["theme"]
    if changes:
        con = db._connect_app()
        try:
            sets = ", ".join(f"{k}=?" for k in changes)
            con.execute(f"UPDATE miniapp_users SET {sets} WHERE user_id=?", list(changes.values()) + [int(user["user_id"])])
            con.commit()
        finally:
            con.close()
    return _json_ok({"ok": True, "updated": changes})


async def api_avatars_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    data = await asyncio.to_thread(db.get_avatars_for_user, int(user["user_id"]))
    return _json_ok(data)


async def api_avatars_equip(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        res = await asyncio.to_thread(db.equip_user_avatar, int(user["user_id"]), str(body.get("avatar_id") or "original"))
        return _json_ok(res)
    except PermissionError as exc:
        raise web.HTTPForbidden(text=json.dumps({"error": str(exc), "needs_payment": True}), content_type="application/json")
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_NAME_REPAIR_AND_QOTD_WHO_V1
_TG_NAME_FETCH_TRIED: dict[int, float] = {}


async def _repair_missing_names_via_telegram(user_ids: list[int], max_lookups: int = 8) -> int:
    """Fetch real Telegram first_name/last_name/username via bot.get_chat for any user stuck with placeholder/blank name."""
    if not user_ids or _BOT_APPLICATION is None or not getattr(_BOT_APPLICATION, "bot", None):
        return 0
    bot = _BOT_APPLICATION.bot
    now_ts = time.time()
    to_fetch: list[int] = []
    for uid in user_ids:
        iuid = int(uid)
        if iuid <= 0 or iuid in to_fetch:
            continue
        if now_ts - _TG_NAME_FETCH_TRIED.get(iuid, 0.0) < 600:
            continue
        to_fetch.append(iuid)
        if len(to_fetch) >= max_lookups:
            break

    if not to_fetch:
        return 0

    fixed = 0
    con = db._connect_app()
    try:
        now_s = db._now_ist().isoformat(timespec="seconds")
        for uid in to_fetch:
            _TG_NAME_FETCH_TRIED[uid] = now_ts
            try:
                chat = await asyncio.wait_for(bot.get_chat(uid), timeout=3.0)
                fn = str(getattr(chat, "first_name", "") or "").strip()
                ln = str(getattr(chat, "last_name", "") or "").strip()
                un = str(getattr(chat, "username", "") or "").strip().lstrip("@")
                if fn or un:
                    con.execute(
                        "UPDATE miniapp_users SET "
                        "first_name=CASE WHEN ?!='' THEN ? ELSE first_name END, "
                        "last_name=CASE WHEN ?!='' THEN ? ELSE last_name END, "
                        "username=CASE WHEN ?!='' THEN ? ELSE username END, "
                        "updated_at=? WHERE user_id=?",
                        (fn, fn, ln, ln, un, un, now_s, uid),
                    )
                    fixed += 1
            except Exception:
                continue
        if fixed:
            con.commit()
    finally:
        con.close()
    return fixed


async def api_qotd_who_answered(request: web.Request) -> web.Response:
    user = _require_user(request)
    await asyncio.to_thread(db.repair_scholar_names_from_quiz_db)
    data = await asyncio.to_thread(db.get_qotd_who_answered, int(user["user_id"]))
    if data.get("can_view_answers"):
        missing = [
            int(u["user_id"])
            for opt in (data.get("options") or [])
            for u in (opt.get("users") or [])
            if str(u.get("name") or "").startswith("User ") or str(u.get("name") or "").startswith("@")
        ]
        if missing:
            repaired = await _repair_missing_names_via_telegram(missing, max_lookups=6)
            if repaired:
                data = await asyncio.to_thread(db.get_qotd_who_answered, int(user["user_id"]))
    return _json_ok(data)


async def api_qotd_answer(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        res = await asyncio.to_thread(db.submit_qotd_answer, int(user["user_id"]), str(body.get("option") or ""))
        return _json_ok(res)
    except PermissionError as exc:
        raise web.HTTPForbidden(text=json.dumps({"error": str(exc), "window_closed": True}), content_type="application/json")
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


# ---- PRACTICE ----
async def api_practice_catalog(request: web.Request) -> web.Response:
    user = _require_user(request)
    cat = await asyncio.to_thread(db.get_practice_catalog, user)
    return _json_ok(cat)


async def api_practice_chapters(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_practice", "Practice")
    subject = request.query.get("subject", "").strip()
    if not subject:
        raise web.HTTPBadRequest(text=json.dumps({"error": "subject required"}), content_type="application/json")
    if not db.is_owner_id(user["user_id"]):
        lk = db.get_subject_locks().get(subject) or {}
        if lk.get("is_locked"):
            raise web.HTTPForbidden(text=json.dumps({"error": f"{subject} is temporarily disabled by the Owner."}), content_type="application/json")
        if lk.get("requires_pass") and not db.is_user_pass_active(user):
            raise web.HTTPForbidden(text=json.dumps({"error": f"{subject} requires Practice Pass.", "pay_target": "pass"}), content_type="application/json")
    chs = await asyncio.to_thread(db.get_chapters_for_subject, subject, int(user["user_id"]))
    return _json_ok({"subject": subject, "chapters": chs})


async def api_practice_hard_catalog(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_practice", "Practice")
    if not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        raise web.HTTPForbidden(
            text=json.dumps({"error": "Hard High-Yield Practice requires Practice Pass.", "pay_target": "pass"}),
            content_type="application/json",
        )
    cat = await asyncio.to_thread(db.get_hard_catalog, int(user["user_id"]))
    return _json_ok({"subjects": cat})


async def api_practice_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_practice", "Practice")
    body = await request.json()
    mode = str(body.get("mode") or "standard")
    subject = body.get("subject")
    req_limit = max(1, min(200, int(body.get("limit") or 25)))

    # Hard High-Yield Practice strictly requires Practice Pass!
    if mode == "hard" and not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        raise web.HTTPForbidden(
            text=json.dumps({"error": "Hard High-Yield Practice requires Practice Pass.", "pay_target": "pass"}),
            content_type="application/json",
        )

    if mode == "custom_mix":
        _check_feature_lock(user, "lock_custom_mix", "Custom Mix")
        if not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
            # If any subject is pass-gated, require Pass for Custom Mix too
            if any(v.get("requires_pass") for v in db.get_subject_locks().values()):
                raise web.HTTPForbidden(
                    text=json.dumps({"error": "Custom Mix requires Practice Pass.", "pay_target": "pass"}),
                    content_type="application/json",
                )

    if subject and not db.is_owner_id(user["user_id"]):
        lk = db.get_subject_locks().get(str(subject)) or {}
        if lk.get("is_locked"):
            raise web.HTTPForbidden(text=json.dumps({"error": f"{subject} is temporarily disabled by the Owner."}), content_type="application/json")
        if lk.get("requires_pass") and not db.is_user_pass_active(user):
            raise web.HTTPForbidden(text=json.dumps({"error": f"{subject} requires Practice Pass.", "pay_target": "pass"}), content_type="application/json")

    subjects_list = body.get("subjects") or []
    # For multi-subject / mixed mode, check Pass if any subject is pass-gated
    if (mode == "mixed_all" or len(subjects_list) > 1) and not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        if any(v.get("requires_pass") for v in db.get_subject_locks().values()):
            raise web.HTTPForbidden(
                text=json.dumps({"error": "Mixed Subject Practice requires Practice Pass.", "pay_target": "pass"}),
                content_type="application/json",
            )
    raw_qs = await asyncio.to_thread(
        db.fetch_practice_questions, int(user["user_id"]),
        subject=subject, subjects=subjects_list, chapters=body.get("chapters") or [], mode=mode, limit=min(240, max(req_limit + 20, req_limit * 2)),
    )
    from app.services.miniapp_ai_guard import verify_and_filter_questions
    verified_qs = await verify_and_filter_questions(raw_qs, req_limit, max_live_ai_calls=15, timeout_budget_s=8.5)
    # Hide correct_option until user answers
    safe_qs = [{k: v for k, v in q.items() if k != "correct_option"} for q in verified_qs]
    return _json_ok({"questions": safe_qs, "count": len(safe_qs), "ai_verified": True})



# ELISHA_PRACTICE_SESSIONS_API_V13
async def api_practice_session_save(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    saved = await asyncio.to_thread(
        db.save_practice_session,
        int(user["user_id"]),
        title=str(body.get("title") or "Practice Session"),
        mode=str(body.get("mode") or "practice"),
        subject=str(body.get("subject") or ""),
        subjects=body.get("subjects") or [],
        chapters=body.get("chapters") or [],
        question_ids=body.get("question_ids") or [],
        user_answers=body.get("user_answers") or {},
        correct_count=int(body.get("correct_count") or 0),
        wrong_count=int(body.get("wrong_count") or 0),
        skipped_count=int(body.get("skipped_count") or 0),
        duration_sec=int(body.get("duration_sec") or 1),
        started_at=str(body.get("started_at") or ""),
    )
    return _json_ok({"ok": True, "session": saved})


async def api_practice_sessions_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    items = await asyncio.to_thread(
        db.list_practice_sessions,
        int(user["user_id"]),
        limit=int(request.query.get("limit", "40") or 40),
        mode=request.query.get("mode", "All"),
        subject=request.query.get("subject", "All"),
        query=request.query.get("q", ""),
    )
    return _json_ok({"sessions": items, "count": len(items)})


async def api_practice_session_detail(request: web.Request) -> web.Response:
    user = _require_user(request)
    sid = int(request.match_info["session_id"])
    try:
        data = await asyncio.to_thread(db.get_practice_session_detail, int(user["user_id"]), sid)
        return _json_ok(data)
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_practice_answer(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    res = await asyncio.to_thread(
        db.record_practice_answer, int(user["user_id"]),
        question_id=int(body["question_id"]), selected_option=str(body["option"]),
        time_spent_sec=float(body.get("time_spent_sec") or 0), mode=str(body.get("mode") or "practice"),
    )
    return _json_ok(res)


async def api_bookmark_toggle(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    saved = await asyncio.to_thread(db.toggle_bookmark, int(user["user_id"]), int(body["question_id"]))
    return _json_ok({"saved": saved})



# ELISHA_PRACTICE_REPORT_AND_AI_PDF_V8
async def api_practice_report(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        rep = await asyncio.to_thread(
            db.create_question_report,
            user,
            question_id=int(body.get("question_id") or 0),
            subject=str(body.get("subject") or ""),
            chapter=str(body.get("chapter") or ""),
            question_text=str(body.get("question_text") or ""),
            reason=str(body.get("reason") or ""),
            details=str(body.get("details") or ""),
        )
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")

    if _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
        try:
            await _BOT_APPLICATION.bot.send_message(
                chat_id=int(db.PRIMARY_OWNER_ID),
                text=(
                    "⚑ <b>Question Reported in Practice</b>\n"
                    f"👤 {user.get('first_name', 'Student')} (<code>{user['user_id']}</code>)\n"
                    f"🆔 Q#{rep['question_id']} · {rep['subject']} · {rep['chapter']}\n"
                    f"⚠️ <b>Reason:</b> {rep['reason']}\n"
                    + (f"📝 <b>Note:</b> {rep['details']}\n" if rep.get("details") else "")
                    + "\nOpen <b>Owner Studio → ⚑ Reports</b> to AI Re-Audit, Block, or Resolve."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass
    return _json_ok({"ok": True, "report": rep})


async def api_practice_send_pdf_dm(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    qids = [int(x) for x in (body.get("question_ids") or []) if str(x).isdigit()]
    if not qids:
        raise web.HTTPBadRequest(text=json.dumps({"error": "No questions to generate PDF."}), content_type="application/json")
    from app.services.miniapp_pdf_studio import generate_and_send_practice_pdf_dm
    bot = getattr(_BOT_APPLICATION, "bot", None) if _BOT_APPLICATION is not None else None
    try:
        res = await generate_and_send_practice_pdf_dm(
            bot,
            user_id=int(user["user_id"]),
            student_name=str(user.get("first_name") or "Student"),
            paper_title=str(body.get("title") or "ELISHA Practice Set"),
            question_ids=qids[:100],
            user_answers=body.get("user_answers") or {},
            time_spent_sec=int(body.get("time_spent_sec") or 0),
        )
        return _json_ok(res)
    except Exception as exc:
        logger.exception("Practice AI PDF generation failed: %s", exc)
        raise web.HTTPInternalServerError(text=json.dumps({"error": f"PDF generation error: {exc}"}), content_type="application/json")


async def api_practice_pdf_download(request: web.Request) -> web.StreamResponse:
    user = _require_user(request)
    fname = request.match_info.get("filename", "")
    if "/" in fname or "\\" in fname or ".." in fname or not fname.endswith(".pdf"):
        raise web.HTTPForbidden()
    # Ensure user owns this generated PDF or is Owner
    if f"_{int(user['user_id'])}_" not in fname and not db.is_owner_id(user["user_id"]):
        raise web.HTTPForbidden()
    from app.services.miniapp_pdf_studio import PDF_OUT_DIR
    target = PDF_OUT_DIR / fname
    if not target.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(target, headers={"Content-Type": "application/pdf", "Content-Disposition": f'attachment; filename="{fname}"'})


async def api_owner_reports_get(request: web.Request) -> web.Response:
    _require_owner(request)
    reps = await asyncio.to_thread(db.owner_list_question_reports, 80)
    return _json_ok({"reports": reps})


async def api_owner_reports_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    rid = int(body["report_id"])
    act = str(body.get("action") or "resolve").lower()
    con = db._connect_app()
    try:
        db._ensure_reports_table(con)
        row = con.execute("SELECT * FROM question_reports WHERE id=?", (rid,)).fetchone()
    finally:
        con.close()
    if not row:
        raise web.HTTPNotFound(text=json.dumps({"error": "Report not found"}), content_type="application/json")

    qid = int(row["question_id"] or 0)
    if act == "reject_q" and qid > 0:
        from app.services.miniapp_ai_guard import _save_verdict
        await asyncio.to_thread(_save_verdict, qid, "rejected", "A", reason=f"Owner blocked via report #{rid}: {row['reason']}", ai_checked=True)
        await asyncio.to_thread(db.owner_update_report_status, rid, "resolved")
        return _json_ok({"ok": True, "message": f"Q#{qid} blocked from all practice & tests!"})

    if act == "ai_heal" and qid > 0:
        from app.services.miniapp_ai_guard import verify_and_filter_questions
        # Clear previous cache for this Q so Groq re-audits fresh
        def _del_cache():
            c2 = db._connect_app()
            try:
                c2.execute("DELETE FROM ai_verified_questions WHERE question_id=?", (qid,))
                c2.commit()
            finally:
                c2.close()
        await asyncio.to_thread(_del_cache)
        qcon = db._connect_quiz_ro()
        raw_r = None
        if qcon:
            try:
                raw_r = qcon.execute("SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id FROM question_bank WHERE id=?", (qid,)).fetchone()
            finally:
                qcon.close()
        if raw_r:
            checked = await verify_and_filter_questions([dict(raw_r)], 1, max_live_ai_calls=1, timeout_budget_s=9.0)
            await asyncio.to_thread(db.owner_update_report_status, rid, "resolved")
            if not checked:
                return _json_ok({"ok": True, "message": f"AI Guard flagged Q#{qid} as invalid & blocked it!"})
            if checked[0].get("ai_healed"):
                return _json_ok({"ok": True, "message": f"AI Guard auto-healed Q#{qid} to Option {checked[0]['correct_option']}!"})
            return _json_ok({"ok": True, "message": f"AI Guard verified Q#{qid} is accurate (Option {checked[0]['correct_option']})."})

    await asyncio.to_thread(db.owner_update_report_status, rid, "resolved")
    return _json_ok({"ok": True, "message": f"Report #{rid} marked resolved."})


async def api_ai_explain(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_ai_tutor", "AI Deep Explanations")
    body = await request.json()
    qid = int(body.get("question_id") or 0)
    if qid <= 0:
        q = await asyncio.to_thread(db._resolve_raw_qotd_for_today)
        if q:
            return _json_ok({
                "concept": f"{q.get('subject','NEET')} · {q.get('chapter','Daily Challenge')}",
                "why_correct": q.get("explanation") or f"Option {q.get('correct_option','A')} is the verified correct answer.",
                "why_others_wrong": [],
                "remember": "Review this high-yield concept carefully for NEET.",
                "ai_powered": bool(q.get("ai_verified")),
            })
    exp = await ai.explain_mcq_deep(qid)
    return _json_ok(exp)


# ---- MOCK TESTS ----

# ELISHA_MOCK_SYLLABUS_V19
async def api_tests_syllabus_all(request: web.Request) -> web.Response:
    _require_user(request)
    from app.services import miniapp_mock_syllabus as ms
    return _json_ok(await asyncio.to_thread(ms.get_all_mock_syllabi_summary))


async def api_tests_syllabus_one(request: web.Request) -> web.Response:
    _require_user(request)
    key = request.match_info["test_key"]
    from app.services import miniapp_mock_syllabus as ms
    try:
        return _json_ok(await asyncio.to_thread(ms.get_mock_test_syllabus, key))
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_tests_syllabus_catalog(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_mock_syllabus as ms
    return _json_ok(await asyncio.to_thread(ms.get_syllabus_builder_catalog))


async def api_owner_tests_syllabus_save(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_mock_syllabus as ms
    try:
        tid = str(body.get("test_id") or "").strip()
        if str(body.get("action") or "").lower() == "reset":
            syl = await asyncio.to_thread(ms.reset_owner_mock_syllabus, tid)
            return _json_ok({"ok": True, "syllabus": syl})
        syl = await asyncio.to_thread(
            ms.save_owner_mock_syllabus,
            int(owner["user_id"]),
            tid,
            sections_map=body.get("sections") or {},
            summary_note=str(body.get("summary_note") or ""),
            syllabus_type=str(body.get("syllabus_type") or "CUSTOM"),
        )
        return _json_ok({"ok": True, "syllabus": syl})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_STUDIO_V20_PRO
async def api_owner_v20_deck(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_v20_studio as v20
    return _json_ok(await asyncio.to_thread(v20.get_digital_deck_overview))


async def api_owner_v20_cmd(request: web.Request) -> web.Response:
    _require_owner(request)
    cmd_name = request.match_info["cmd_name"]
    from app.services import miniapp_v20_studio as v20
    try:
        return _json_ok(await asyncio.to_thread(v20.get_digital_command_telemetry, cmd_name))
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v20_pdfs_meta(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_v20_studio as v20
    return _json_ok(
        await asyncio.to_thread(
            v20.list_pdfs_v20,
            int(user.get("user_id") or 0),
            db.is_owner_id(user.get("user_id")),
        )
    )


async def api_owner_v20_pdf_rename(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_v20_studio as v20
    try:
        res = await asyncio.to_thread(
            v20.rename_pdf_v20,
            int(owner.get("user_id") or 0),
            pdf_id=body.get("pdf_id"),
            old_title=body.get("old_title"),
            new_title=str(body.get("new_title") or ""),
            new_subject=body.get("new_subject"),
            new_category=body.get("new_category"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_STORE_LIB_V20_1
async def api_v20_library_mutate(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_v20_studio as v20
    try:
        st = await asyncio.to_thread(
            v20.mutate_user_library,
            int(user.get("user_id") or 0),
            str(body.get("action") or "save"),
            pdf_key=str(body.get("pdf_key") or ""),
            pdf_title=str(body.get("pdf_title") or ""),
        )
        return _json_ok(st)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v20_cart_mutate(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_v20_studio as v20
    try:
        st = await asyncio.to_thread(
            v20.mutate_user_cart,
            int(user.get("user_id") or 0),
            str(body.get("action") or "add"),
            pdf_key=str(body.get("pdf_key") or ""),
            pdf_title=str(body.get("pdf_title") or ""),
            bulk_keys=body.get("bulk_keys") or [],
        )
        return _json_ok(st)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_NTA_CBT_V21
async def api_v21_cbt_dashboard(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_cbt_v21 as cbt
    return _json_ok(
        await asyncio.to_thread(
            cbt.get_cbt_dashboard,
            int(user.get("user_id") or 0),
            db.is_owner_id(user.get("user_id")),
        )
    )


async def api_v21_cbt_syllabus(request: web.Request) -> web.Response:
    _require_user(request)
    tid = request.match_info["test_id"]
    from app.services import miniapp_cbt_v21 as cbt
    return _json_ok(await asyncio.to_thread(cbt.get_cbt_syllabus, tid))


async def api_v21_cbt_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_cbt_v21 as cbt
    try:
        res = await asyncio.to_thread(
            cbt.start_or_resume_cbt_attempt,
            int(user.get("user_id") or 0),
            str(body.get("test_id") or ""),
            language=str(body.get("language") or "English"),
            force_new=bool(body.get("force_new")),
            is_owner=db.is_owner_id(user.get("user_id")),
        )
        return _json_ok(res)
    except PermissionError as exc:
        raise web.HTTPForbidden(text=json.dumps({"error": str(exc)}), content_type="application/json")
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v21_cbt_progress(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_cbt_v21 as cbt
    try:
        res = await asyncio.to_thread(
            cbt.save_cbt_progress,
            int(user.get("user_id") or 0),
            int(body.get("attempt_id") or 0),
            responses=body.get("responses") or {},
            statuses=body.get("statuses") or {},
            current_index=int(body.get("current_index") or 0),
            remaining_seconds=int(body.get("remaining_seconds") or 0),
            language=body.get("language"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v21_cbt_submit(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_cbt_v21 as cbt
    try:
        res = await asyncio.to_thread(
            cbt.submit_cbt_attempt,
            int(user.get("user_id") or 0),
            int(body.get("attempt_id") or 0),
            responses=body.get("responses") or {},
            statuses=body.get("statuses") or {},
            time_taken_seconds=body.get("time_taken_seconds"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v21_cbt_result(request: web.Request) -> web.Response:
    user = _require_user(request)
    att_id = int(request.match_info["attempt_id"])
    from app.services import miniapp_cbt_v21 as cbt
    try:
        res = await asyncio.to_thread(
            cbt.get_cbt_result,
            int(user.get("user_id") or 0),
            att_id,
            db.is_owner_id(user.get("user_id")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_NTA_CBT_V21_1_ACCESS
async def api_owner_v21_tests_access_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_cbt_v21 as cbt
    return _json_ok(await asyncio.to_thread(cbt.get_owner_tests_access_list))


async def api_owner_v21_tests_access_save(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_cbt_v21 as cbt
    try:
        res = await asyncio.to_thread(
            cbt.save_owner_test_access,
            int(owner.get("user_id") or 0),
            str(body.get("test_id") or ""),
            is_locked=bool(body.get("is_locked")),
            price_inr=int(body.get("price_inr") or 0),
            price_stars=int(body.get("price_stars") or 0),
            allow_pass=bool(body.get("allow_pass")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_SYLLABUS_PDF_AUTOTEST_V22_START
async def _read_v22_pdf_payload(request: web.Request) -> tuple[bytes, str, str, str, dict]:
    import base64 as _b64
    ctype = (request.content_type or "").lower()
    if "multipart" in ctype:
        reader = await request.multipart()
        file_bytes = b""
        filename = "syllabus.pdf"
        mime_type = "application/pdf"
        meta = {}
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name in ("file", "pdf", "image"):
                filename = part.filename or filename
                mime_type = part.headers.get("Content-Type", mime_type)
                file_bytes = await part.read(decode=False)
            elif part.name:
                meta[part.name] = (await part.text()).strip()
        return file_bytes, filename, mime_type, str(meta.get("pasted_text") or ""), meta

    body = await request.json()
    b64 = str(body.get("pdf_base64") or body.get("file_base64") or "").strip()
    if "," in b64[:80]:
        b64 = b64.split(",", 1)[1]
    file_bytes = _b64.b64decode(b64) if b64 else b""
    filename = str(body.get("filename") or "syllabus.pdf")
    mime_type = str(body.get("mime_type") or "application/pdf")
    pasted_text = str(body.get("pasted_text") or "")
    return file_bytes, filename, mime_type, pasted_text, body


async def api_owner_v22_ai_status(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_syllabus_pdf_v22 as sp
    return _json_ok(await asyncio.to_thread(sp.get_ai_engine_status))


async def api_owner_v22_syllabus_preview(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_syllabus_pdf_v22 as sp
    try:
        file_bytes, filename, mime_type, pasted_text, body = await _read_v22_pdf_payload(request)
        res = await asyncio.to_thread(
            sp.preview_syllabus_smart,
            file_bytes=file_bytes or None,
            filename=filename,
            mime_type=mime_type,
            pasted_text=pasted_text,
            use_ai=bool(body.get("use_ai", True)),
            strict_syllabus=bool(body.get("strict_syllabus", False)),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v22_syllabus_auto_create(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    from app.services import miniapp_syllabus_pdf_v22 as sp
    try:
        file_bytes, filename, mime_type, pasted_text, body = await _read_v22_pdf_payload(request)
        parsed = await asyncio.to_thread(
            sp.parse_syllabus_smart_ai,
            file_bytes=file_bytes or None,
            filename=filename,
            mime_type=mime_type,
            pasted_text=pasted_text,
            use_ai=bool(body.get("use_ai", True)),
        )
        created = await asyncio.to_thread(
            sp.create_mock_test_from_parsed,
            int(owner.get("user_id") or 0),
            parsed,
            is_locked=bool(body.get("is_locked")),
            price_inr=int(body.get("price_inr") or 0),
            price_stars=int(body.get("price_stars") or 0),
            allow_pass=bool(body.get("allow_pass")),
            overwrite_existing=bool(body.get("overwrite_existing", True)),
            strict_syllabus=bool(body.get("strict_syllabus", False)),
        )
        return _json_ok({"ok": True, "parsed": parsed, "created": created})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v22_syllabus_create(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_syllabus_pdf_v22 as sp
    try:
        created = await asyncio.to_thread(
            sp.create_mock_test_from_parsed,
            int(owner.get("user_id") or 0),
            body.get("parsed") or {},
            is_locked=bool(body.get("is_locked")),
            price_inr=int(body.get("price_inr") or 0),
            price_stars=int(body.get("price_stars") or 0),
            allow_pass=bool(body.get("allow_pass")),
            overwrite_existing=bool(body.get("overwrite_existing", True)),
            strict_syllabus=bool(body.get("strict_syllabus", False)),
        )
        return _json_ok(created)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v22_syllabus_delete(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_syllabus_pdf_v22 as sp
    try:
        res = await asyncio.to_thread(sp.delete_mock_test_v22, int(owner.get("user_id") or 0), str(body.get("test_id") or ""))
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_SYLLABUS_PDF_AUTOTEST_V22_END

async def api_tests_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    data = await asyncio.to_thread(db.list_mock_tests, user)
    return _json_ok(data)


async def api_tests_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_tests", "Mock Tests")
    body = await request.json()
    test_id = str(body.get("test_id") or "")
    con = db._connect_app()
    try:
        t = con.execute("SELECT * FROM mock_tests WHERE id=?", (test_id,)).fetchone()
    finally:
        con.close()
    if not t:
        raise web.HTTPNotFound(text=json.dumps({"error": "Mock test not found"}), content_type="application/json")
    ok, reason = db.can_user_access_test(user, dict(t))
    if not ok:
        if reason == "extra_paid":
            raise web.HTTPForbidden(
                text=json.dumps({"error": f"Paid Custom Test (₹{t['price_inr']} / {t['price_stars']} ⭐). Not included in Practice Pass.", "pay_target": "test", "target_id": test_id}),
                content_type="application/json",
            )
        if reason == "pass_required":
            raise web.HTTPForbidden(
                text=json.dumps({"error": "This mock test requires Practice Pass.", "pay_target": "pass"}),
                content_type="application/json",
            )
        raise web.HTTPForbidden(text=json.dumps({"error": "This test is currently locked by the Owner."}), content_type="application/json")
    session_data = await asyncio.to_thread(db.start_or_resume_mock_test, int(user["user_id"]), test_id)
    # Trigger background AI verification warm-up on this test's questions so review & grading are 100% AI-healed!
    try:
        from app.services.miniapp_ai_guard import verify_and_filter_questions
        qids = [int(q["id"]) for q in (session_data.get("questions") or [])]
        if qids:
            async def _warm_test_guard(ids_list):
                qcon = db._connect_quiz_ro()
                if qcon is None:
                    return
                try:
                    rows = qcon.execute(
                        f"SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id "
                        f"FROM question_bank WHERE id IN ({','.join('?' for _ in ids_list)})",
                        ids_list,
                    ).fetchall()
                finally:
                    qcon.close()
                await verify_and_filter_questions([dict(r) for r in rows], len(rows), max_live_ai_calls=24, timeout_budget_s=20.0)
            asyncio.create_task(_warm_test_guard(qids[:60]))
    except Exception:
        pass
    return _json_ok(session_data)


async def api_tests_builder_catalog(request: web.Request) -> web.Response:
    _require_user(request)
    st = db.get_app_settings()
    subs = await asyncio.to_thread(db.get_all_subjects_and_chapters_for_builder)
    return _json_ok({
        "subjects": subs,
        "price_inr": int(st.get("custom_test_price_inr") or 49),
        "price_stars": int(st.get("custom_test_price_stars") or 49),
    })


async def api_tests_custom_create(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        res = await asyncio.to_thread(
            db.create_user_custom_test,
            int(user["user_id"]),
            title=str(body.get("title") or ""),
            subjects=body.get("subjects") or [],
            chapters=body.get("chapters") or [],
            total_questions=int(body.get("total_questions") or 60),
            duration_minutes=int(body.get("duration_minutes") or 60),
        )
        return _json_ok({"ok": True, "test": res})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_tests_save(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    res = await asyncio.to_thread(db.save_mock_progress, int(body["attempt_id"]), int(user["user_id"]), body.get("answers") or {}, body.get("marked") or [], body.get("visited") or [0], body.get("time_map") or {})
    return _json_ok(res)


async def api_tests_submit(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    res = await asyncio.to_thread(db.submit_mock_attempt, int(body["attempt_id"]), int(user["user_id"]), answers=body.get("answers"), time_map=body.get("time_map"))
    return _json_ok(res)


async def api_tests_result(request: web.Request) -> web.Response:
    user = _require_user(request)
    res = await asyncio.to_thread(db.get_mock_attempt_result, int(request.match_info["attempt_id"]), int(user["user_id"]))
    return _json_ok(res)


# ---- OWNER-ONLY LEADERBOARD (COMPLETELY REMOVED FOR NORMAL MEMBERS!) ----
async def api_leaderboard(request: web.Request) -> web.Response:
    user = _require_owner(request)
    scope = request.query.get("scope", "weekly").strip().lower()
    if scope not in ("weekly", "all", "today"):
        scope = "weekly"
    data = await asyncio.to_thread(db.get_leaderboard, scope, int(user["user_id"]), 50)
    return _json_ok(data)


# ---- STORE, LIBRARY & BUILT-IN IN-APP PDF STREAMING ----
async def api_store_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    items = await asyncio.to_thread(
        db.get_store_items, int(user["user_id"]),
        category=request.query.get("category", "All"),
        subject=request.query.get("subject", "All"),
        query=request.query.get("q", ""),
        limit=60,
    )
    return _json_ok({"items": items})


async def api_library_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    items = await asyncio.to_thread(db.get_user_library, int(user["user_id"]), request.query.get("q", ""))
    return _json_ok({"items": items})


async def api_store_claim(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_store", "Store")
    body = await request.json()
    try:
        item = await asyncio.to_thread(db.add_free_item_to_library, int(user["user_id"]), str(body["item_id"]))
        return _json_ok({"ok": True, "item": item})
    except PermissionError as exc:
        raise web.HTTPForbidden(text=json.dumps({"error": str(exc), "pay_target": "pdf", "target_id": str(body["item_id"])}), content_type="application/json")
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_pdf_stream(request: web.Request) -> web.StreamResponse:
    """Streams uploaded PDF directly into the built-in in-app PDF.js viewer (NEVER DM!)."""
    user = _require_user(request)
    item_id = request.match_info.get("item_id", "")
    con = db._connect_app()
    try:
        row = con.execute("SELECT * FROM store_items WHERE id=?", (item_id,)).fetchone()
    finally:
        con.close()
    if not row:
        raise web.HTTPNotFound(text="PDF not found")
    d = dict(row)
    if not db.can_user_read_pdf(int(user["user_id"]), d):
        raise web.HTTPForbidden(text="Please purchase this PDF to read it.")
    fpath = db.resolve_local_pdf_path(d.get("local_pdf_path"), item_id)
    if fpath is None or not fpath.is_file():
        raise web.HTTPNotFound(text="PDF file not uploaded yet.")
    try:
        from app.services import miniapp_security_audit as _sec
        await asyncio.to_thread(_sec.log_user_activity, int(user["user_id"]), category="pdf", action="pdf_opened", title=f"Opened PDF: {d.get('title', item_id)}", details=str(d.get("subject") or "Library"))
    except Exception:
        pass
    return web.FileResponse(
        fpath,
        headers={
            "Content-Type": "application/pdf",
            "Content-Disposition": "inline",
            "Cache-Control": "private, max-age=600",
        },
    )


# ---- UNIFIED PAYMENTS (PASS + PDF + CUSTOM TEST + AVATAR) ----
async def api_payments_pass_plans(request: web.Request) -> web.Response:
    _require_user(request)
    plans = await asyncio.to_thread(pay.get_pass_plans)
    ps = await asyncio.to_thread(pay.get_payment_settings)
    return _json_ok({"plans": plans, "payment_settings": ps})


async def api_flash_stats(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        raise web.HTTPForbidden(
            text=json.dumps({"error": "Flash Quiz is a Practice Pass feature. Unlock Pro Pass to play!", "pay_target": "pass"}),
            content_type="application/json",
        )
    stats = await asyncio.to_thread(db.get_flash_stats, int(user["user_id"]))
    return _json_ok({"stats": stats})


async def api_flash_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        raise web.HTTPForbidden(
            text=json.dumps({"error": "Flash Quiz requires an active Practice Pass!", "pay_target": "pass"}),
            content_type="application/json",
        )
    body = await request.json()
    sub = str(body.get("subject") or "Mixed").strip()
    q_cnt = max(5, min(30, int(body.get("count") or 10)))
    pace = max(8, min(30, int(body.get("pace_sec") or 15)))

    raw_qs = await asyncio.to_thread(
        db.fetch_practice_questions,
        int(user["user_id"]),
        subject=None if sub == "Mixed" else sub,
        mode="mixed_all" if sub == "Mixed" else "standard",
        limit=min(80, q_cnt * 2 + 6),
    )
    from app.services.miniapp_ai_guard import verify_and_filter_questions
    verified = await verify_and_filter_questions(raw_qs, q_cnt, max_live_ai_calls=12, timeout_budget_s=7.5)
    # Return answer keys cleanly via server verification on finish; include correct_option for instant 60fps feedback
    return _json_ok({"questions": verified, "count": len(verified), "subject": sub, "pace_sec": pace})


async def api_flash_finish(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not db.is_owner_id(user["user_id"]) and not db.is_user_pass_active(user):
        raise web.HTTPForbidden(
            text=json.dumps({"error": "Flash Quiz requires Practice Pass.", "pay_target": "pass"}),
            content_type="application/json",
        )
    body = await request.json()
    res = await asyncio.to_thread(
        db.record_flash_run,
        int(user["user_id"]),
        subject=str(body.get("subject") or "Mixed"),
        pace_sec=int(body.get("pace_sec") or 15),
        results=body.get("results") or [],
    )
    return _json_ok(res)



# ELISHA_COLORFUL_QR_ROUTE_V17
async def api_payments_qr_svg(request: web.Request) -> web.Response:
    _require_user(request)
    tt = request.query.get("target_type", "pass")
    tid = request.query.get("target_id", "1m")
    try:
        svg_txt, _amt = await asyncio.to_thread(pay.generate_checkout_qr_svg, tt, tid)
        return web.Response(
            text=svg_txt,
            content_type="image/svg+xml",
            headers={"Cache-Control": "no-store"},
        )
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_payments_checkout(request: web.Request) -> web.Response:
    _require_user(request)
    tt = request.query.get("target_type", "pass")
    tid = request.query.get("target_id", "practice_pass")
    try:
        info = await asyncio.to_thread(pay.resolve_checkout_target, tt, tid)
        return _json_ok({"checkout": info})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_payments_stars_invoice(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    tt = str(body.get("target_type") or "pass").lower()
    tid = str(body.get("target_id") or "practice_pass")
    info = await asyncio.to_thread(pay.resolve_checkout_target, tt, tid)
    if not info.get("stars_enabled", True):
        raise web.HTTPForbidden(text=json.dumps({"error": "Telegram Stars payment is currently disabled."}), content_type="application/json")
    stars = max(1, int(info.get("price_stars") or 0))
    if _BOT_APPLICATION is None or not getattr(_BOT_APPLICATION, "bot", None):
        return _json_ok({"ok": False, "message": "Bot Stars payment engine unavailable."})
    try:
        from telegram import LabeledPrice
        payload = f"elisha_buy:{info['target_type']}:{info['target_id']}:{int(user['user_id'])}"
        url = await _BOT_APPLICATION.bot.create_invoice_link(
            title=info["title"][:32],
            description=info["subtitle"][:250],
            payload=payload[:120],
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label=info["title"][:28], amount=stars)],
        )
        return _json_ok({"ok": True, "invoice_url": url, "stars": stars})
    except Exception as exc:
        return _json_ok({"ok": False, "message": f"Stars invoice error: {exc}"})


async def api_payments_upi_submit(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        res = await asyncio.to_thread(
            pay.submit_upi_payment, user, str(body.get("utr_ref") or ""),
            str(body.get("target_type") or "pass"), str(body.get("target_id") or "practice_pass"),
        )
        if _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
            try:
                await _BOT_APPLICATION.bot.send_message(
                    chat_id=int(db.PRIMARY_OWNER_ID),
                    text=(
                        "💳 <b>New Mini App UPI Payment</b>\n"
                        f"👤 {user.get('first_name', 'Scholar')} (<code>{user['user_id']}</code>)\n"
                        f"🎯 Item: <b>{res['target_label']}</b> ({res['amount_label']})\n"
                        f"🧾 UTR: <code>{body.get('utr_ref', '')}</code>\n\n"
                        "Open <b>Owner Studio → 💳 Payments</b> to Approve with 1 tap."
                    ),
                    parse_mode="HTML",
                )
            except Exception:
                pass
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_coupon_redeem(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    try:
        return _json_ok(await asyncio.to_thread(db.redeem_coupon_code, int(user["user_id"]), str(body.get("code") or "")))
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


# ---- STUDY PLAN & FOCUS ----

# ELISHA_V9_MISTAKES_AND_FOCUS_APIS
async def api_mistakes_list(request: web.Request) -> web.Response:
    user = _require_user(request)
    data = await asyncio.to_thread(
        db.get_detailed_mistakes,
        int(user["user_id"]),
        subject=request.query.get("subject", "All"),
        mode=request.query.get("mode", "All"),
        query=request.query.get("q", ""),
        limit=80,
    )
    return _json_ok(data)


async def api_mistakes_master(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    res = await asyncio.to_thread(db.mark_mistake_mastered, int(user["user_id"]), int(body["question_id"]))
    return _json_ok(res)


async def api_study_plan_check(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    checked = await asyncio.to_thread(db.toggle_plan_block, int(user["user_id"]), str(body.get("block_id") or ""))
    return _json_ok({"ok": True, "checked_blocks": checked})


async def api_focus_dashboard(request: web.Request) -> web.Response:
    user = _require_user(request)
    data = await asyncio.to_thread(db.get_focus_dashboard, int(user["user_id"]))
    return _json_ok(data)


async def api_focus_allowed_apps(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    saved = await asyncio.to_thread(db.save_allowed_apps, int(user["user_id"]), body.get("allowed_apps") or [])
    return _json_ok({"ok": True, "allowed_apps": saved})


async def api_study_plan_get(request: web.Request) -> web.Response:
    user = _require_user(request)
    uid = int(user["user_id"])
    plan = await asyncio.to_thread(db.get_study_plan, uid)
    checked = await asyncio.to_thread(db.get_checked_plan_blocks, uid)
    return _json_ok({"study_plan": plan, "checked_blocks": checked})


async def api_study_plan_generate(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_ai_tutor", "AI Study Planner")
    body = await request.json()
    dash = await asyncio.to_thread(db.get_dashboard_data, user)
    res = await ai.generate_ai_study_timetable(
        int(user["user_id"]),
        target_exam=str(body.get("target_exam") or "NEET 2027"),
        daily_hours=int(body.get("daily_hours") or 8),
        wake_time=str(body.get("wake_time") or "06:00"),
        sleep_time=str(body.get("sleep_time") or "23:00"),
        coaching_slot=str(body.get("coaching_slot") or "None"),
        weak_subjects=body.get("weak_subjects") or [],
        backlogs=str(body.get("backlogs") or ""),
        daily_mcq_target=int(body.get("daily_mcq_target") or 120),
        focus_areas=dash.get("focus_areas") or [],
    )
    return _json_ok({"study_plan": res})


async def api_focus_log(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    return _json_ok(await asyncio.to_thread(db.log_focus_session_v9, int(user["user_id"]), int(body.get("minutes") or 25), str(body.get("subject") or "General"), int(body.get("distractions") or 0), int(body.get("integrity_pct") if body.get("integrity_pct") is not None else 100)))


# ==============================================================================
# OWNER-ONLY COMMAND STUDIO APIs (STRICT 403 FOR NORMAL MEMBERS)
# ==============================================================================

# ELISHA_APPLOCK_AND_ACTIVITY_AUDIT_V15
async def api_security_lock_status(request: web.Request) -> web.Response:
    user = _require_user(request, allow_during_maintenance=True)
    from app.services import miniapp_security_audit as sec
    st = await asyncio.to_thread(sec.get_lock_status_for_user, int(user["user_id"]), include_secret=False)
    return _json_ok({"ok": True, "lock": st})


async def api_security_lock_dismiss_prompt(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_security_audit as sec
    st = await asyncio.to_thread(sec.mark_lock_prompt_seen, int(user["user_id"]))
    return _json_ok({"ok": True, "lock": st})


async def api_security_lock_setup(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    try:
        st = await asyncio.to_thread(
            sec.setup_or_change_password,
            int(user["user_id"]),
            new_password=str(body.get("new_password") or ""),
            current_password=str(body.get("current_password") or ""),
            recovery_email=body.get("recovery_email"),
            enable=bool(body.get("enabled", True)),
        )
        return _json_ok({"ok": True, "lock": st})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_security_lock_toggle(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    try:
        st = await asyncio.to_thread(
            sec.toggle_user_lock,
            int(user["user_id"]),
            bool(body.get("enabled", False)),
            password=str(body.get("password") or ""),
        )
        return _json_ok({"ok": True, "lock": st})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_security_lock_email(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    try:
        st = await asyncio.to_thread(sec.update_recovery_email, int(user["user_id"]), str(body.get("recovery_email") or ""))
        return _json_ok({"ok": True, "lock": st})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_security_lock_verify(request: web.Request) -> web.Response:
    user = _require_user(request, allow_during_maintenance=True)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    res = await asyncio.to_thread(sec.verify_user_password, int(user["user_id"]), str(body.get("password") or ""))
    if not res.get("unlocked"):
        raise web.HTTPForbidden(text=json.dumps(res), content_type="application/json")
    return _json_ok(res)


async def api_security_lock_forgot(request: web.Request) -> web.Response:
    user = _require_user(request, allow_during_maintenance=True)
    from app.services import miniapp_security_audit as sec
    try:
        otp_info = await asyncio.to_thread(sec.create_forgot_otp, int(user["user_id"]))
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")

    sent_dm = False
    if _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
        try:
            await _BOT_APPLICATION.bot.send_message(
                chat_id=int(user["user_id"]),
                text=(
                    "🔑 <b>✨ELISHA ACADEMY — Password Recovery OTP</b>\n"
                    "━━━━━━━━━━━━━━━━━━━━\n"
                    f"Your 6-digit recovery OTP is: <code>{otp_info['otp_code']}</code>\n"
                    f"⏳ Valid for <b>{otp_info['expires_in_min']} minutes</b>.\n\n"
                    "Enter this code on the lock screen to set a new password.\n"
                    "<i>If you didn't request this, you can safely ignore this message.</i>"
                ),
                parse_mode="HTML",
            )
            sent_dm = True
        except Exception as exc:
            logger.warning("Could not send forgot-password OTP DM to %s: %s", user["user_id"], exc)

    if not sent_dm:
        raise web.HTTPBadRequest(
            text=json.dumps({"error": "Could not send OTP to your Telegram DM. Please send /start to the bot in DM first, or ask the Owner to reset your lock."}),
            content_type="application/json",
        )
    return _json_ok({
        "ok": True,
        "sent_dm": True,
        "masked_email": otp_info.get("masked_email") or "",
        "message": "6-digit OTP sent to your Telegram DM! Check the bot chat and enter it below.",
    })


async def api_security_lock_reset(request: web.Request) -> web.Response:
    user = _require_user(request, allow_during_maintenance=True)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    try:
        st = await asyncio.to_thread(
            sec.reset_password_with_otp,
            int(user["user_id"]),
            str(body.get("otp_code") or ""),
            str(body.get("new_password") or ""),
        )
        return _json_ok({"ok": True, "lock": st})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


# ---- STRICTLY OWNER-ONLY MEMBER PASSWORDS & ACTIVITY AUDIT (7d / 30d / All Time) ----
async def api_owner_member_locks_map(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_security_audit as sec
    mp = await asyncio.to_thread(sec.get_all_user_locks_map)
    return _json_ok({"ok": True, "locks": {str(k): v for k, v in mp.items()}})


async def api_owner_member_audit(request: web.Request) -> web.Response:
    _require_owner(request)
    uid = int(request.match_info["user_id"])
    rng = request.query.get("range", "30d").strip().lower()
    cat = request.query.get("category", "all").strip().lower()
    from app.services import miniapp_security_audit as sec
    data = await asyncio.to_thread(sec.get_member_detailed_audit, uid, range_key=rng, category=cat, limit=120)
    return _json_ok(data)


async def api_owner_member_lock_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_security_audit as sec
    try:
        res = await asyncio.to_thread(
            sec.owner_manage_user_lock,
            int(body["user_id"]),
            action=str(body.get("action") or ""),
            new_password=str(body.get("new_password") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_activity_feed(request: web.Request) -> web.Response:
    _require_owner(request)
    rng = request.query.get("range", "7d").strip().lower()
    cat = request.query.get("category", "all").strip().lower()
    q = request.query.get("q", "").strip()
    from app.services import miniapp_security_audit as sec
    data = await asyncio.to_thread(sec.get_global_activity_feed, range_key=rng, category=cat, query=q, limit=120)
    return _json_ok(data)


async def api_owner_overview(request: web.Request) -> web.Response:
    _require_owner(request)
    await asyncio.to_thread(db.repair_scholar_names_from_quiz_db)
    data = await asyncio.to_thread(db.owner_get_overview)
    _bad_uids = [
        int(u["user_id"]) for u in (data.get("users") or [])
        if str(u.get("first_name") or "").startswith("User ") or str(u.get("first_name") or "").startswith("@") or db._is_placeholder_name(u.get("first_name"))
    ]
    if _bad_uids:
        _rep = await _repair_missing_names_via_telegram(_bad_uids, max_lookups=8)
        if _rep:
            data = await asyncio.to_thread(db.owner_get_overview)
    data["payment_settings"] = await asyncio.to_thread(pay.get_payment_settings)
    data["payment_requests"] = await asyncio.to_thread(pay.list_payment_requests, 60)
    return _json_ok(data)


async def api_owner_settings(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    updated = await asyncio.to_thread(db.update_app_settings, body)
    return _json_ok({"ok": True, "settings": updated})


async def api_owner_subject_lock(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    res = await asyncio.to_thread(db.set_subject_lock, str(body["subject"]), is_locked=body.get("is_locked"), requires_pass=body.get("requires_pass"))
    return _json_ok({"ok": True, "lock": res})


async def api_owner_user_detail(request: web.Request) -> web.Response:
    _require_owner(request)
    uid = int(request.match_info["user_id"])
    return _json_ok(await asyncio.to_thread(db.owner_get_user_detail, uid))


async def api_owner_user_set_pass_days(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    uid = int(body["user_id"])
    days = int(body.get("days") or 0)
    if days <= 0:
        res = await asyncio.to_thread(db.owner_update_user, uid, {"has_pass": False, "pass_expires_at": ""})
        return _json_ok({"ok": True, "user": res, "message": "Practice Pass revoked."})
    exp = await asyncio.to_thread(pay.grant_practice_pass, uid, days)
    return _json_ok({"ok": True, "expires_at": exp, "message": f"Practice Pass set for {days} days (until {exp})!"})


async def api_owner_ai_guard_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    act = str(body.get("action") or "")
    if act == "clear_rejected":
        def _clr():
            con = db._connect_app()
            try:
                con.execute("DELETE FROM ai_verified_questions WHERE status='rejected'")
                con.commit()
            finally:
                con.close()
        await asyncio.to_thread(_clr)
        return _json_ok({"ok": True, "message": "Cleared rejected AI cache for fresh re-audit."})
    return _json_ok({"ok": True})


async def api_owner_user_update(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    res = await asyncio.to_thread(db.owner_update_user, int(body["user_id"]), body)
    return _json_ok({"ok": True, "user": res})


async def api_owner_grant_item(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    uid = int(body["user_id"])
    tt = str(body["target_type"])
    tid = str(body["target_id"])
    summary = await asyncio.to_thread(pay.fulfill_target_unlock, uid, tt, tid, method="owner_grant", amount_label="Owner")
    return _json_ok({"ok": True, "summary": summary})


async def api_owner_payments_update(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    ps = await asyncio.to_thread(pay.update_payment_settings, body)
    return _json_ok({"ok": True, "payment_settings": ps})


async def api_owner_payments_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    res = await asyncio.to_thread(pay.resolve_payment_request, int(body["request_id"]), str(body["action"]))
    if res.get("status") == "approved" and _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
        try:
            await _BOT_APPLICATION.bot.send_message(
                chat_id=int(res["user_id"]),
                text=f"🎉 <b>Payment Approved!</b>\nUnlocked: <b>{res.get('target_label', 'Access')}</b>\n{res.get('summary', '')}\n\nOpen ELISHA Academy Mini App to enjoy! ✨",
                parse_mode="HTML",
            )
        except Exception:
            pass
    return _json_ok(res)


async def api_owner_store_upload_pdf(request: web.Request) -> web.Response:
    """Direct PDF upload from Owner Studio -> saved locally for built-in in-app PDF viewer!"""
    _require_owner(request)
    reader = await request.multipart()
    fields: dict[str, str] = {}
    pdf_bytes = bytearray()
    orig_filename = "document.pdf"

    async for part in reader:
        if part.name == "file":
            orig_filename = str(part.filename or "document.pdf")
            while True:
                chunk = await part.read_chunk(size=128 * 1024)
                if not chunk:
                    break
                pdf_bytes.extend(chunk)
                if len(pdf_bytes) > 60 * 1024 * 1024:
                    raise web.HTTPRequestEntityTooLarge(max_size=60 * 1024 * 1024, actual_size=len(pdf_bytes))
        elif part.name:
            fields[part.name] = (await part.text()).strip()

    if len(pdf_bytes) < 64 or not bytes(pdf_bytes[:8]).startswith(b"%PDF"):
        raise web.HTTPBadRequest(text=json.dumps({"error": "Please select a valid .pdf file."}), content_type="application/json")

    title = fields.get("title") or re.sub(r"\.pdf$", "", orig_filename, flags=re.I).replace("_", " ").strip()
    iid = "doc_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:26] + f"_{int(time.time())%10000}"
    db.UPLOADED_PDF_DIR.mkdir(parents=True, exist_ok=True)
    save_path = db.UPLOADED_PDF_DIR / f"{iid}.pdf"
    save_path.write_bytes(bytes(pdf_bytes))

    # Fast lightweight page count estimation from PDF bytes
    pages_est = len(re.findall(rb"/Type\s*/Page\b", bytes(pdf_bytes)))
    size_mb = len(pdf_bytes) / (1024 * 1024)
    size_lbl = f"{size_mb:.1f} MB" if size_mb >= 1.0 else f"{max(1, int(len(pdf_bytes)/1024))} KB"

    price_inr = max(0, int(fields.get("price_inr") or 0))
    price_stars = max(0, int(fields.get("price_stars") if fields.get("price_stars") not in (None, "") else price_inr))

    item = await asyncio.to_thread(
        db.owner_upsert_store_item,
        {
            "id": iid,
            "title": title,
            "category": fields.get("category") or "Notes",
            "subject": fields.get("subject") or "General",
            "pages": pages_est,
            "size_label": size_lbl,
            "price_inr": price_inr,
            "price_stars": price_stars,
            "description": fields.get("description") or f"In-app PDF · {size_lbl}",
            "local_pdf_path": str(save_path),
            "is_featured": True,
        },
    )
    return _json_ok({"ok": True, "item": item})


async def api_owner_store_upsert(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    if body.get("patch_only") and body.get("id"):
        res = await asyncio.to_thread(db.owner_patch_store_item, str(body["id"]), body)
    else:
        res = await asyncio.to_thread(db.owner_upsert_store_item, body)
    return _json_ok({"ok": True, "item": res})


async def api_owner_store_clear_all(request: web.Request) -> web.Response:
    _require_owner(request)
    def _clear():
        con = db._connect_app()
        try:
            for r in con.execute("SELECT local_pdf_path FROM store_items").fetchall():
                if r["local_pdf_path"]:
                    Path(r["local_pdf_path"]).unlink(missing_ok=True)
            con.execute("DELETE FROM store_items")
            con.commit()
        finally:
            con.close()
    await asyncio.to_thread(_clear)
    return _json_ok({"ok": True})


async def api_owner_test_upsert(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    if body.get("patch_only") and body.get("id"):
        res = await asyncio.to_thread(db.owner_patch_test, str(body["id"]), body)
    else:
        res = await asyncio.to_thread(db.owner_upsert_mock_test, body)
    return _json_ok({"ok": True, "test": res})


async def api_owner_avatar_update(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    res = await asyncio.to_thread(
        db.owner_update_avatar_price,
        str(body["id"]),
        price_inr=int(body.get("price_inr") or 0),
        price_stars=int(body.get("price_stars") or 0),
        name=body.get("name"),
    )
    return _json_ok({"ok": True, "avatar": res})


async def api_owner_coupon_create(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    try:
        return _json_ok({"ok": True, "coupon": await asyncio.to_thread(db.owner_create_coupon, body)})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_coupon_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    return _json_ok({"ok": True, "result": await asyncio.to_thread(db.owner_toggle_or_delete_coupon, str(body["code"]), delete=bool(body.get("delete", False)))})


async def api_owner_qotd_get(request: web.Request) -> web.Response:
    _require_owner(request)
    return _json_ok(await asyncio.to_thread(db.owner_get_qotd_admin))


async def api_owner_qotd_search(request: web.Request) -> web.Response:
    _require_owner(request)
    items = await asyncio.to_thread(
        db.owner_search_question_bank,
        subject=request.query.get("subject", ""),
        chapter=request.query.get("chapter", ""),
        query=request.query.get("q", ""),
        limit=int(request.query.get("limit", "25") or 25),
    )
    return _json_ok({"items": items})


async def api_owner_qotd_set_bank(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    qid = int(body["question_id"])
    verify_ai = bool(body.get("verify_with_ai", True))
    reset_att = bool(body.get("reset_today_attempts", True))

    qcon = db._connect_quiz_ro()
    if qcon is None:
        raise web.HTTPBadRequest(text=json.dumps({"error": "Question bank unavailable"}), content_type="application/json")
    try:
        row = qcon.execute(
            "SELECT id, subject, chapter, question_text, option_a, option_b, option_c, option_d, correct_option, explanation, image_file_id "
            "FROM question_bank WHERE id=?",
            (qid,),
        ).fetchone()
    finally:
        qcon.close()
    if not row:
        raise web.HTTPNotFound(text=json.dumps({"error": "Question not found"}), content_type="application/json")

    q_dict = dict(row)
    ai_ok = False
    ai_note = "Selected manually from question bank."
    if verify_ai:
        from app.services.miniapp_ai_guard import verify_and_filter_questions
        checked = await verify_and_filter_questions([q_dict], 1, max_live_ai_calls=1, timeout_budget_s=8.0)
        if not checked:
            raise web.HTTPBadRequest(
                text=json.dumps({"error": "AI Guard flagged this question as invalid or missing a diagram. Pick another question or turn off AI Verify."}),
                content_type="application/json",
            )
        q_dict = checked[0]
        ai_ok = bool(q_dict.get("ai_verified", True))
        ai_note = "AI verified & auto-healed!" if q_dict.get("ai_healed") else "AI verified accurate!"

    saved = await asyncio.to_thread(
        db.owner_save_qotd_override, int(owner["user_id"]), q_dict,
        source_type="bank", ai_verified=ai_ok, reset_today_attempts=reset_att,
    )
    return _json_ok({"ok": True, "qotd": saved, "message": f"Today's QOTD updated! ({ai_note})"})


async def api_owner_qotd_ai_pick(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    sub = str(body.get("subject") or "").strip()
    reset_att = bool(body.get("reset_today_attempts", True))

    candidates = await asyncio.to_thread(
        db.fetch_practice_questions, int(owner["user_id"]),
        subject=(None if not sub or sub == "All" else sub),
        mode="mixed_all" if (not sub or sub == "All") else "standard",
        limit=16,
    )
    from app.services.miniapp_ai_guard import verify_and_filter_questions
    verified = await verify_and_filter_questions(candidates, 1, max_live_ai_calls=6, timeout_budget_s=9.0)
    if not verified:
        raise web.HTTPBadRequest(text=json.dumps({"error": "Could not find a verified question right now. Try again."}), content_type="application/json")

    picked = verified[0]
    saved = await asyncio.to_thread(
        db.owner_save_qotd_override, int(owner["user_id"]), picked,
        source_type="ai_pick", ai_verified=True, reset_today_attempts=reset_att,
    )
    return _json_ok({"ok": True, "qotd": saved, "message": f"AI picked & verified a fresh {saved['subject']} QOTD!"})


async def api_owner_qotd_set_custom(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    verify_ai = bool(body.get("verify_with_ai", False))
    reset_att = bool(body.get("reset_today_attempts", True))

    q_data = {
        "id": 0,
        "subject": str(body.get("subject") or "NEET").strip(),
        "chapter": str(body.get("chapter") or "Daily Challenge").strip(),
        "question_text": str(body.get("question_text") or "").strip(),
        "option_a": str(body.get("option_a") or "").strip(),
        "option_b": str(body.get("option_b") or "").strip(),
        "option_c": str(body.get("option_c") or "").strip(),
        "option_d": str(body.get("option_d") or "").strip(),
        "correct_option": str(body.get("correct_option") or "A").strip().upper(),
        "explanation": str(body.get("explanation") or "").strip(),
    }

    ai_ok = False
    ai_note = "Published manually."
    if verify_ai:
        from app.services.miniapp_ai_guard import _groq_audit_mcq_sync, local_hygiene_check, sanitize_question_dict
        q_data = sanitize_question_dict(q_data)
        ok_loc, rsn_loc = local_hygiene_check(q_data)
        if not ok_loc:
            raise web.HTTPBadRequest(text=json.dumps({"error": f"Question check failed: {rsn_loc}"}), content_type="application/json")
        verdict = await asyncio.to_thread(_groq_audit_mcq_sync, q_data, 7.5)
        if isinstance(verdict, dict):
            if verdict.get("valid") is False:
                raise web.HTTPBadRequest(text=json.dumps({"error": f"AI Audit flagged issue: {verdict.get('reason', 'Invalid MCQ')}"}), content_type="application/json")
            if verdict.get("answer_correct") is False and verdict.get("correct_option") in ("A", "B", "C", "D"):
                q_data["correct_option"] = str(verdict["correct_option"]).upper()
                ai_note = f"AI audited & corrected key to Option {q_data['correct_option']}!"
            else:
                ai_note = "AI audited & verified accurate!"
            if verdict.get("clean_explanation") and not q_data["explanation"]:
                q_data["explanation"] = str(verdict["clean_explanation"]).strip()
            ai_ok = True

    try:
        saved = await asyncio.to_thread(
            db.owner_save_qotd_override, int(owner["user_id"]), q_data,
            source_type="custom", ai_verified=ai_ok, reset_today_attempts=reset_att,
        )
        return _json_ok({"ok": True, "qotd": saved, "message": f"Custom QOTD published! ({ai_note})"})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_qotd_reset(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    q = await asyncio.to_thread(db.owner_clear_qotd_override, reset_today_attempts=bool(body.get("reset_today_attempts", False)))
    return _json_ok({"ok": True, "qotd": q, "message": "Reverted to automatic daily QOTD."})



# ELISHA_OWNER_LIVE_LINK_API_V1
async def _build_owner_link_payload(request: web.Request) -> dict[str, Any]:
    st = db.get_app_settings()
    short_name = re.sub(r"[^a-zA-Z0-9_]", "", str(st.get("miniapp_short_name") or "academy")) or "academy"
    custom_link = str(st.get("miniapp_custom_link") or "").strip()
    share_text = str(st.get("miniapp_share_text") or "🚀 Join ELISHA Academy Pro — AI-Powered NEET Practice, NTA Mock Tests & Flash Quiz!").strip()

    bot_username = "Elisha_m_bot"
    if _BOT_APPLICATION is not None and getattr(_BOT_APPLICATION, "bot", None):
        try:
            me = await _BOT_APPLICATION.bot.get_me()
            if me and getattr(me, "username", None):
                bot_username = str(me.username).lstrip("@")
        except Exception:
            pass

    # Detect live online server URL (saved tunnel/env URL first, else request origin)
    live_server_url = ""
    try:
        from app.handlers.miniapp_command import get_miniapp_url
        live_server_url = get_miniapp_url()
    except Exception:
        pass
    if not live_server_url:
        proto = request.headers.get("X-Forwarded-Proto") or request.scheme or "https"
        host = request.headers.get("X-Forwarded-Host") or request.host or ""
        if host:
            live_server_url = f"{proto}://{host}".rstrip("/")

    telegram_link = custom_link if custom_link.startswith(("https://", "http://")) else f"https://t.me/{bot_username}/{short_name}"
    direct_start_link = f"https://t.me/{bot_username}?startapp=home"

    return {
        "online": True,
        "bot_username": bot_username,
        "short_name": short_name,
        "custom_link": custom_link,
        "telegram_link": telegram_link,
        "direct_start_link": direct_start_link,
        "live_server_url": live_server_url,
        "share_text": share_text,
    }


async def api_owner_app_link_get(request: web.Request) -> web.Response:
    _require_owner(request)
    payload = await _build_owner_link_payload(request)
    return _json_ok(payload)


async def api_owner_app_link_save(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    changes: dict[str, Any] = {}
    if "short_name" in body:
        sn = re.sub(r"[^a-zA-Z0-9_]", "", str(body.get("short_name") or "").strip())
        if len(sn) >= 3:
            changes["miniapp_short_name"] = sn[:30]
    if "custom_link" in body:
        cl = str(body.get("custom_link") or "").strip()
        if cl and not cl.startswith(("https://", "http://")):
            raise web.HTTPBadRequest(text=json.dumps({"error": "Custom link must start with https://"}), content_type="application/json")
        changes["miniapp_custom_link"] = cl[:240]
    if "share_text" in body:
        changes["miniapp_share_text"] = str(body.get("share_text") or "").strip()[:300]
    if changes:
        await asyncio.to_thread(db.update_app_settings, changes)
    payload = await _build_owner_link_payload(request)
    return _json_ok(payload)



# ELISHA_OWNER_BOT_COMMAND_CENTER_V11
async def api_owner_reset_my_stats(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    mode = str(body.get("mode") or "clean_sync").strip().lower()
    res = await asyncio.to_thread(db.owner_reset_or_sync_user_stats, int(owner["user_id"]), mode)
    return _json_ok(res)


async def api_owner_bot_livequestions(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    sub_d = request.query.get("subject", "").strip()
    return _json_ok(await bs.get_live_questions_summary_async(sub_d))


async def api_owner_bot_qaudit_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await asyncio.to_thread(bs.get_qaudit_snapshot))


async def api_owner_bot_qaudit_run(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.start_qaudit_batch(int(body.get("batch_size") or 20), str(body.get("subject") or "All")))


async def api_owner_bot_aikeystatus_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await asyncio.to_thread(bs.get_ai_keys_status_snapshot))


async def api_owner_bot_aikeystatus_test(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.probe_all_native_keys())


async def api_owner_bot_aiquestions_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.get_ai_questions_status_async())


async def api_owner_bot_aiquestions_toggle(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await asyncio.to_thread(bs.set_ai_scheduler_enabled, bool(body.get("enabled", True))))


async def api_owner_bot_aiquestions_generate(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    try:
        res = await bs.generate_and_insert_ai_questions(
            subject=str(body.get("subject") or "Biology"),
            chapter=str(body.get("chapter") or "High-Yield NCERT"),
            count=int(body.get("count") or 10),
            difficulty=str(body.get("difficulty") or "hard"),
        )
        return _json_ok(res)
    except Exception as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")



# ELISHA_BOT_CENTER_NATIVE_V12
async def api_owner_bot_aikeystatus_clear_cd(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.clear_all_native_cooldowns())


async def api_owner_bot_aikeystatus_cycle_route(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.cycle_ai_route_mode())


async def api_owner_bot_aiquestions_settings(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.update_ai_questions_native_settings(body))


async def api_owner_bot_qaudit_native(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await asyncio.to_thread(bs.control_native_qba, str(body.get("action") or "")))


async def api_owner_bot_autoquiz_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    cid = request.query.get("chat_id", "").strip()
    return _json_ok(await bs.get_autoquiz_live_config(cid))



# ELISHA_AUTOQUIZ_V14_ENDPOINTS
async def api_owner_bot_autoquiz_catalog(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.get_autoquiz_library_catalog())


async def api_owner_bot_autoquiz_action(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    return _json_ok(await bs.run_autoquiz_action(body))


async def api_owner_bot_autoquiz_update(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import miniapp_bot_sync as bs
    try:
        return _json_ok(await bs.update_autoquiz_live_config(body, _BOT_APPLICATION))
    except Exception as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_sync_now(request: web.Request) -> web.Response:
    _require_owner(request)
    return _json_ok({"ok": True, "sync": await asyncio.to_thread(db.auto_sync_all_sources, force=True)})


# ---- LEGACY STATUS & AUTOQUIZ COMPATIBILITY ----
async def api_status(request: web.Request) -> web.Response:
    return _json_ok({"ok": True, "app": "ELISHA Academy Pro", "version": "3.0"})


async def api_autoquiz_get(request: web.Request) -> web.Response:
    _require_owner(request)
    try:
        from app.services import autoquiz_daily as aqd
        return _json_ok({"ok": True, "config": await aqd.get_config()})
    except Exception as exc:
        return _json_ok({"ok": False, "error": str(exc)}, status=500)


async def api_autoquiz_update(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    try:
        from app.services import autoquiz_daily as aqd
        if "global_enabled" in body:
            def _mut(root):
                root["global_enabled"] = bool(body["global_enabled"])
            return _json_ok({"ok": True, "config": await aqd.save_root_config(_mut)})
        return _json_ok({"ok": True})
    except Exception as exc:
        return _json_ok({"ok": False, "error": str(exc)}, status=500)


async def _periodic_auto_sync() -> None:
    await asyncio.sleep(3)
    while True:
        try:
            await asyncio.to_thread(db.auto_sync_all_sources, force=False)
        except Exception as exc:
            logger.warning("ELISHA MiniApp auto-sync error: %s", exc)
        await asyncio.sleep(900)



# ELISHA_WEB_AUTH_V23_START
def _set_web_auth_cookie(request: web.Request, resp: web.Response, raw_token: str) -> None:
    is_https = (
        request.scheme == "https"
        or request.headers.get("X-Forwarded-Proto", "").lower() == "https"
        or "dpdns.org" in (request.host or "")
    )
    resp.set_cookie(
        "elisha_web_session",
        raw_token,
        max_age=30 * 24 * 3600,
        httponly=True,
        samesite="Lax",
        secure=is_https,
        path="/",
    )


async def api_web_auth_config(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    return _json_ok(await asyncio.to_thread(wa.get_public_web_auth_config))


async def api_web_auth_me(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    tok = request.cookies.get("elisha_web_session") or request.headers.get("X-Elisha-Web-Token") or ""
    if not tok:
        return _json_ok({"ok": True, "authenticated": False, "user": None})
    from app.services import miniapp_profile_gmail_v49 as pg49
    user = await asyncio.to_thread(pg49.verify_linked_web_session, tok)
    if not user:
        user = await asyncio.to_thread(wa.verify_web_session, tok)
    if not user:
        return _json_ok({"ok": True, "authenticated": False, "user": None})
    resp = _json_ok({"ok": True, "authenticated": True, "user": user, "token": tok})
    _set_web_auth_cookie(request, resp, tok)
    return resp


async def api_web_auth_register(request: web.Request) -> web.Response:
    body = await request.json()
    from app.services import miniapp_web_auth_v23 as wa
    try:
        user, token = await asyncio.to_thread(
            wa.register_web_account,
            display_name=str(body.get("display_name") or ""),
            username=str(body.get("username") or ""),
            password=str(body.get("password") or ""),
            email=str(body.get("email") or ""),
            user_agent=request.headers.get("User-Agent", ""),
        )
        resp = _json_ok({"ok": True, "user": user, "token": token})
        _set_web_auth_cookie(request, resp, token)
        return resp
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_web_auth_login(request: web.Request) -> web.Response:
    body = await request.json()
    from app.services import miniapp_web_auth_v23 as wa
    try:
        user, token = await asyncio.to_thread(
            wa.login_web_account,
            identifier=str(body.get("identifier") or ""),
            password=str(body.get("password") or ""),
            user_agent=request.headers.get("User-Agent", ""),
        )
        resp = _json_ok({"ok": True, "user": user, "token": token})
        _set_web_auth_cookie(request, resp, token)
        return resp
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_web_auth_google(request: web.Request) -> web.Response:
    body = await request.json()
    from app.services import miniapp_web_auth_v23 as wa
    try:
        user, token = await asyncio.to_thread(
            wa.continue_with_google,
            credential=str(body.get("credential") or ""),
            user_agent=request.headers.get("User-Agent", ""),
        )
        resp = _json_ok({"ok": True, "user": user, "token": token})
        _set_web_auth_cookie(request, resp, token)
        return resp
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_web_auth_logout(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    tok = request.cookies.get("elisha_web_session") or request.headers.get("X-Elisha-Web-Token") or ""
    if tok:
        from app.services import miniapp_profile_gmail_v49 as pg49
        await asyncio.to_thread(pg49.revoke_linked_web_session, tok)
        await asyncio.to_thread(wa.revoke_web_session, tok)
    resp = _json_ok({"ok": True})
    resp.del_cookie("elisha_web_session", path="/")
    return resp


async def api_web_auth_avatar_upload(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    tok = request.cookies.get("elisha_web_session") or request.headers.get("X-Elisha-Web-Token") or ""
    user = await asyncio.to_thread(wa.verify_web_session, tok) if tok else None
    if not user:
        raise web.HTTPUnauthorized(text=json.dumps({"error": "Please sign in first."}), content_type="application/json")
    body = await request.json()
    try:
        res = await asyncio.to_thread(
            wa.save_web_user_avatar,
            int(user["user_id"]),
            str(body.get("image_base64") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_web_auth_avatar_delete(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    tok = request.cookies.get("elisha_web_session") or request.headers.get("X-Elisha-Web-Token") or ""
    user = await asyncio.to_thread(wa.verify_web_session, tok) if tok else None
    if not user:
        raise web.HTTPUnauthorized(text=json.dumps({"error": "Please sign in first."}), content_type="application/json")
    res = await asyncio.to_thread(wa.remove_web_user_avatar, int(user["user_id"]))
    return _json_ok(res)


async def api_web_auth_avatar_get(request: web.Request) -> web.Response:
    from app.services import miniapp_web_auth_v23 as wa
    uid_raw = str(request.match_info.get("uid") or "").strip()
    if not uid_raw.isdigit():
        raise web.HTTPNotFound()
    found = await asyncio.to_thread(wa.get_web_user_avatar_file, int(uid_raw))
    if not found:
        raise web.HTTPNotFound()
    raw_bytes, mime = found
    return web.Response(
        body=raw_bytes,
        content_type=mime,
        headers={"Cache-Control": "public, max-age=3600"},
    )


async def api_owner_v23_google_client_id(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_web_auth_v23 as wa
    try:
        res = await asyncio.to_thread(
            wa.save_google_client_id,
            int(owner.get("user_id") or 0),
            str(body.get("google_client_id") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


# Wrap _require_user cleanly with *args, **kwargs so Telegram Mini App stays 100% untouched!
if "_orig_require_user_v23" not in globals() and "_require_user" in globals():
    _orig_require_user_v23 = _require_user

    def _require_user(request: web.Request, *args, **kwargs) -> dict:  # type: ignore[misc]
        has_tg = bool(
            request.headers.get("X-Telegram-Init-Data")
            or request.query.get("initData")
            or request.headers.get("X-Dev-User-Id")
        )
        if has_tg:
            return _orig_require_user_v23(request, *args, **kwargs)
        try:
            from app.services import miniapp_web_auth_v23 as wa
            tok = request.cookies.get("elisha_web_session") or request.headers.get("X-Elisha-Web-Token") or ""
            if tok:
                from app.services import miniapp_profile_gmail_v49 as pg49
                linked_user = pg49.verify_linked_web_session(tok)
                if linked_user:
                    return linked_user
                web_user = wa.verify_web_session(tok)
                if web_user:
                    return web_user
        except Exception:
            pass
        return _orig_require_user_v23(request, *args, **kwargs)
# ELISHA_WEB_AUTH_V23_END



# ELISHA_AUTOPAY_SUPPORT_V24_START
async def api_v24_pay_config(request: web.Request) -> web.Response:
    _require_user(request)
    from app.services import miniapp_autopay_v24 as ap
    return _json_ok(await asyncio.to_thread(ap.get_autopay_config, False))


async def api_v24_pay_create_order(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(
            ap.create_payment_order,
            user,
            target_type=str(body.get("target_type") or "practice_pass"),
            target_id=str(body.get("target_id") or "practice_pass"),
            item_title=str(body.get("item_title") or "ELISHA Pass"),
            amount_inr=float(body.get("amount_inr") or 49),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_pay_auto_confirm(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    try:
        proto = request.headers.get("X-Forwarded-Proto") or request.scheme or "https"
        origin = f"{proto}://{request.host}" if request.host else ""
        res = await asyncio.to_thread(
            ap.auto_confirm_zero_utr_order,
            user,
            str(body.get("order_id") or ""),
            str(body.get("optional_utr") or ""),
            origin,
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_pay_razorpay_verify(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(
            ap.verify_razorpay_and_approve,
            int(user.get("user_id") or user.get("id") or 0),
            order_id=str(body.get("order_id") or ""),
            razorpay_order_id=str(body.get("razorpay_order_id") or ""),
            razorpay_payment_id=str(body.get("razorpay_payment_id") or ""),
            razorpay_signature=str(body.get("razorpay_signature") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_pay_status(request: web.Request) -> web.Response:
    user = _require_user(request)
    oid = str(request.match_info.get("order_id") or "")
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(ap.get_order_status, int(user.get("user_id") or user.get("id") or 0), oid)
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_pay_upi_webhook(request: web.Request) -> web.Response:
    body = await request.json()
    wkey = request.headers.get("X-UPI-Webhook-Key") or str(body.get("webhook_key") or "")
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(
            ap.process_android_upi_notification_webhook,
            wkey,
            raw_text=str(body.get("raw_text") or ""),
            amount_inr=float(body["amount_inr"]) if body.get("amount_inr") is not None else None,
            sender_note=str(body.get("sender_note") or ""),
        )
        return _json_ok(res)
    except PermissionError as exc:
        raise web.HTTPForbidden(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v24_autopay_config_get(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_autopay_v24 as ap
    return _json_ok(await asyncio.to_thread(ap.get_autopay_config, True))


async def api_owner_v24_autopay_config_save(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    res = await asyncio.to_thread(
        ap.save_autopay_config,
        int(owner.get("user_id") or 0),
        razorpay_key_id=body.get("razorpay_key_id"),
        razorpay_key_secret=body.get("razorpay_key_secret"),
        upi_id=body.get("upi_id"),
        upi_payee_name=body.get("upi_payee_name"),
        unique_paise_mode=body.get("unique_paise_mode"),
        instant_auto_approve=False,
        upi_watcher_enabled=body.get("upi_watcher_enabled"),
        regenerate_webhook_key=bool(body.get("regenerate_webhook_key")),
    )
    return _json_ok(res)


async def api_owner_v24_autopay_orders(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_autopay_v24 as ap
    return _json_ok(await asyncio.to_thread(ap.list_owner_autopay_orders, 30))


async def api_owner_v24_autopay_approve(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(ap.owner_approve_order, int(owner.get("user_id") or 0), str(body.get("order_id") or ""))
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v24_autopay_revoke(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(ap.owner_revoke_order, int(owner.get("user_id") or 0), str(body.get("order_id") or ""))
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_support_session(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_support_v24 as sup
    return _json_ok(await asyncio.to_thread(sup.get_member_support_session, user))


async def api_v24_support_send(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.send_member_support_message,
            user,
            message=str(body.get("message") or ""),
            category=str(body.get("category") or "General"),
            start_new=bool(body.get("start_new")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v24_support_escalate(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.manual_escalate_ticket,
            user,
            int(body.get("ticket_id") or 0),
            str(body.get("reason") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v24_support_tickets(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import miniapp_support_v24 as sup
    return _json_ok(await asyncio.to_thread(sup.list_owner_support_tickets, request.query.get("status", "all")))


async def api_owner_v24_support_reply(request: web.Request) -> web.Response:
    owner = _require_owner(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.owner_reply_support_ticket,
            int(owner.get("user_id") or 0),
            int(body.get("ticket_id") or 0),
            str(body.get("reply_text") or ""),
            bool(body.get("mark_resolved")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_AUTOPAY_SUPPORT_V24_END


# ELISHA_SUPPORT_PRO_V61_START
async def api_v61_support_hub(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_support_v24 as sup
    return _json_ok(await asyncio.to_thread(sup.get_support_hub_state, user))


async def api_v61_support_ai_send(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.send_ai_assistant_message,
            user,
            message=str(body.get("message") or ""),
            category=str(body.get("category") or "General"),
            lang=str(body.get("lang") or "hinglish"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v61_support_ai_clear(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_support_v24 as sup
    return _json_ok(await asyncio.to_thread(sup.clear_ai_assistant_chat, user))


async def api_v61_support_owner_create(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.create_structured_owner_ticket,
            user,
            category=str(body.get("category") or "Other"),
            subject=str(body.get("subject") or ""),
            description=str(body.get("description") or ""),
            priority=str(body.get("priority") or "NORMAL"),
            reference_info=str(body.get("reference_info") or ""),
            contact_info=str(body.get("contact_info") or ""),
            lang=str(body.get("lang") or "hinglish"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v61_support_owner_send(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.send_owner_ticket_followup,
            user,
            ticket_id=int(body.get("ticket_id") or 0),
            message=str(body.get("message") or ""),
            lang=str(body.get("lang") or "hinglish"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v61_support_owner_resolve(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_support_v24 as sup
    try:
        res = await asyncio.to_thread(
            sup.member_resolve_owner_ticket,
            user,
            int(body.get("ticket_id") or 0),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_SUPPORT_PRO_V61_END


# ELISHA_DYNAMIC_QR_V25_START
async def api_v24_pay_qr_svg(request: web.Request) -> web.Response:
    oid = str(request.match_info.get("order_id") or "")
    nonce = str(request.query.get("n") or "").strip()
    from app.services import miniapp_autopay_v24 as ap
    try:
        uid = None
        if not nonce:
            user = _require_user(request)
            uid = int(user.get("user_id") or user.get("id") or 0)
        svg = await asyncio.to_thread(ap.generate_order_qr_svg, uid, oid, nonce)
        return web.Response(
            text=svg,
            content_type="image/svg+xml",
            headers={"Cache-Control": "no-store, max-age=0"},
        )
    except ValueError as exc:
        raise web.HTTPNotFound(text=str(exc))

async def api_v24_pay_owner_tap(request: web.Request) -> web.Response:
    oid = str(request.query.get("oid") or "")
    act = str(request.query.get("act") or "")
    exp = str(request.query.get("exp") or "")
    sig = str(request.query.get("sig") or "")
    from app.services import miniapp_autopay_v24 as ap
    try:
        res = await asyncio.to_thread(ap.verify_and_execute_owner_tap, oid, act, exp, sig)
        is_ok = res.get("action") == "approved"
        title = "✅ Payment Approved & Unlocked!" if is_ok else "❌ Order Marked Not Received"
        col = "#10b981" if is_ok else "#ef4444"
        od = res.get("order") or {}
        sub = "Student screen will now play the unlock animation automatically within 2 seconds!" if is_ok else "Student has been notified that payment was not received."
        icon = "🎉" if is_ok else "🚫"
        html = (
            "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{title}</title></head><body style='margin:0;min-height:100vh;display:grid;place-items:center;background:#091326;color:#fff;font-family:system-ui,sans-serif;padding:20px'>"
            f"<div style='max-width:400px;width:100%;background:#111c33;border:2px solid {col};border-radius:20px;padding:26px;text-align:center'>"
            f"<div style='font-size:44px'>{icon}</div>"
            f"<h2 style='margin:10px 0 6px;color:{col}'>{title}</h2>"
            f"<p style='color:#cbd5e1;font-size:14px;line-height:1.5'>Order <b>{oid}</b> · ₹{od.get('payable_amount_inr','')} · {od.get('user_name','')}<br/>{sub}</p>"
            "</div></body></html>"
        )
        return web.Response(text=html, content_type="text/html")
    except Exception as exc:
        html = (
            "<!doctype html><html><body style='margin:0;min-height:100vh;display:grid;place-items:center;background:#091326;color:#fda4af;font-family:system-ui,sans-serif;padding:20px'>"
            f"<div style='max-width:380px;background:#111c33;border:1px solid #f43f5e;border-radius:16px;padding:22px;text-align:center'><h3>⚠️ Action Failed</h3><p>{str(exc)}</p></div></body></html>"
        )
        return web.Response(text=html, content_type="text/html", status=400)


# ELISHA_DYNAMIC_QR_V25_END


# ELISHA_NEET_JEE_MATH_V26_START
async def api_v26_math_overview(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_jee_math_v26 as jm
    return _json_ok(await asyncio.to_thread(jm.get_math_practice_overview, int(user.get("user_id") or user.get("id") or 0)))


async def api_v26_math_questions(request: web.Request) -> web.Response:
    _require_user(request)
    ch = str(request.query.get("chapter") or "ALL")
    lim = int(request.query.get("limit") or 20)
    from app.services import miniapp_jee_math_v26 as jm
    return _json_ok(await asyncio.to_thread(jm.get_math_practice_questions, ch, lim))


async def api_v26_math_answer(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_jee_math_v26 as jm
    return _json_ok(
        await asyncio.to_thread(
            jm.record_math_practice_answer,
            int(user.get("user_id") or user.get("id") or 0),
            int(body.get("question_id") or 0),
            str(body.get("chapter") or ""),
            bool(body.get("is_correct")),
        )
    )


async def api_v26_track_save(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_jee_math_v26 as jm
    return _json_ok(
        await asyncio.to_thread(
            jm.set_user_exam_track,
            int(user.get("user_id") or user.get("id") or 0),
            str(body.get("exam_track") or "NEET"),
        )
    )
# ELISHA_NEET_JEE_MATH_V26_END


# ELISHA_SMART_GUARD_V27_START
async def api_owner_v27_guard_status(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import ai_smart_guard_v27 as sg
    return _json_ok(await asyncio.to_thread(sg.get_smart_guard_dashboard))


async def api_owner_v27_guard_filter(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import ai_smart_guard_v27 as sg
    res = await asyncio.to_thread(
        sg.guard_filter_main_bank_batch,
        subject=str(body.get("subject") or "ALL"),
        limit=int(body.get("limit") or 8),
        use_ai=True,
    )
    return _json_ok(res)


async def api_owner_v27_guard_heal(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import ai_smart_guard_v27 as sg
    res = await asyncio.to_thread(
        sg.heal_quarantine_batch,
        limit=int(body.get("limit") or 5),
        max_attempts=3,
        use_ai=True,
    )
    return _json_ok(res)


async def api_owner_v27_guard_clean_latex(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import ai_smart_guard_v27 as sg
    return _json_ok(await asyncio.to_thread(sg.clean_all_raw_latex_in_bank))


async def api_owner_v27_guard_toggle(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import ai_smart_guard_v27 as sg
    return _json_ok(await asyncio.to_thread(sg.set_guard_auto_enabled, bool(body.get("enabled"))))
# ELISHA_SMART_GUARD_V27_END


# ELISHA_ULTRA_UI_PDF_V29_START
async def api_v29_pdf_practice_report(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_pdf_dm_fix_v29 as pdf29
    try:
        res = await asyncio.to_thread(pdf29.generate_and_deliver_practice_pdf, user, body)
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v29_pdf_download(request: web.Request) -> web.Response:
    tok = str(request.match_info.get("token") or "")
    from app.services import miniapp_pdf_dm_fix_v29 as pdf29
    found = await asyncio.to_thread(pdf29.load_temp_download_pdf, tok)
    if not found:
        raise web.HTTPNotFound(text="PDF link expired. Please regenerate from your result screen.")
    pdf_bytes, fname = found
    return web.Response(
        body=pdf_bytes,
        content_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "Cache-Control": "private, max-age=3600",
        },
    )
# ELISHA_ULTRA_UI_PDF_V29_END


# ELISHA_PRACTICE_STUDIO_V28_START
# ELISHA_PRACTICE_V28_LOCK_GUARD_V58_START
def _v58_lookup_subject_lock(locks: dict, subject: str) -> dict:
    if not subject or not isinstance(locks, dict):
        return {}
    if subject in locks:
        return locks[subject] or {}
    low = str(subject).strip().lower()
    for k, v in locks.items():
        if str(k).strip().lower() == low:
            return v or {}
    return {}


def _v58_enforce_practice_access(user: dict, selections: list | None = None, *, special_mode: str = "") -> None:
    """Strictly enforce Global Practice Lock + per-subject Free/Pass-Only/Disabled rules on v28/v31 endpoints."""
    _check_feature_lock(user, "lock_practice", "Practice")
    uid = int(user.get("user_id") or user.get("id") or 0)
    if db.is_owner_id(uid):
        return
    has_pass = bool(db.is_user_pass_active(user))
    locks = db.get_subject_locks() or {}
    any_pass_gated = any(bool((v or {}).get("requires_pass")) for v in locks.values())

    if special_mode:
        sm = str(special_mode).strip().lower()
        if sm == "advanced" and not has_pass:
            raise web.HTTPForbidden(
                text=json.dumps({"error": "Advanced Practice requires Scholar Pass.", "pay_target": "pass"}),
                content_type="application/json",
            )
        if sm == "ncert_figures" and not has_pass and any_pass_gated:
            raise web.HTTPForbidden(
                text=json.dumps({"error": "NCERT Figures Practice requires Scholar Pass.", "pay_target": "pass"}),
                content_type="application/json",
            )
        return

    chosen_subjects = []
    seen = set()
    for item in (selections or []):
        subj = str((item or {}).get("subject") or "").strip() if isinstance(item, dict) else ""
        if subj and subj.lower() not in seen:
            seen.add(subj.lower())
            chosen_subjects.append(subj)

    if len(chosen_subjects) > 1:
        _check_feature_lock(user, "lock_custom_mix", "Custom Mix")

    for subj in chosen_subjects:
        lk = _v58_lookup_subject_lock(locks, subj)
        if lk.get("is_locked"):
            raise web.HTTPForbidden(
                text=json.dumps({"error": f"{subj} is temporarily locked by the Owner."}),
                content_type="application/json",
            )
        if lk.get("requires_pass") and not has_pass:
            raise web.HTTPForbidden(
                text=json.dumps({"error": f"{subj} requires Scholar Pass.", "pay_target": "pass"}),
                content_type="application/json",
            )


def _v58_annotate_practice_catalog(user: dict, catalog: dict) -> dict:
    """Attach live `is_locked`, `requires_pass`, `can_access` flags to every subject in v28 Practice catalog."""
    uid = int(user.get("user_id") or user.get("id") or 0)
    is_own = bool(db.is_owner_id(uid))
    has_pass = is_own or bool(db.is_user_pass_active(user))
    locks = db.get_subject_locks() or {}
    any_pass_gated = any(bool((v or {}).get("requires_pass")) for v in locks.values())

    free_subjects = []
    for s in (catalog.get("subjects") or []):
        sname = str(s.get("subject") or "")
        lk = _v58_lookup_subject_lock(locks, sname)
        is_lk = bool(lk.get("is_locked", False))
        req_p = bool(lk.get("requires_pass", False))
        can_acc = is_own or (not is_lk and (not req_p or has_pass))
        s["is_locked"] = is_lk
        s["requires_pass"] = req_p
        s["can_access"] = can_acc
        if can_acc:
            free_subjects.append(sname)

    catalog["is_owner"] = is_own
    catalog["has_pass"] = has_pass
    catalog["advanced_locked"] = (not has_pass)
    catalog["ncert_figures_locked"] = (not has_pass and any_pass_gated)
    catalog["mix_locked"] = (not has_pass and len(free_subjects) <= 1 and any_pass_gated)
    return catalog
# ELISHA_PRACTICE_V28_LOCK_GUARD_V58_END


async def api_v28_practice_catalog(request: web.Request) -> web.Response:
    user = _require_user(request)
    _check_feature_lock(user, "lock_practice", "Practice")
    track = str(request.query.get("track") or "NEET")
    from app.services import miniapp_practice_v28 as pr
    cat = await asyncio.to_thread(pr.get_practice_catalog, int(user.get("user_id") or user.get("id") or 0), track)
    cat = await asyncio.to_thread(_v58_annotate_practice_catalog, user, cat)
    return _json_ok(cat)


async def api_v28_practice_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    _v58_enforce_practice_access(user, body.get("selections") or [])
    from app.services import miniapp_practice_v28 as pr
    try:
        res = await asyncio.to_thread(
            pr.start_custom_practice_set,
            int(user.get("user_id") or user.get("id") or 0),
            selections=body.get("selections") or [],
            count=int(body.get("count") or 20),
            track=str(body.get("track") or "NEET"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_special_start(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    _v58_enforce_practice_access(user, special_mode=str(body.get("mode") or "advanced"))
    from app.services import miniapp_practice_v28 as pr
    try:
        res = await asyncio.to_thread(
            pr.start_special_practice_mode,
            int(user.get("user_id") or user.get("id") or 0),
            mode=str(body.get("mode") or "advanced"),
            count=int(body.get("count") or 20),
            track=str(body.get("track") or "NEET"),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_save_question(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_practice_v28 as pr
    try:
        res = await asyncio.to_thread(
            pr.toggle_saved_question,
            int(user.get("user_id") or user.get("id") or 0),
            int(body.get("question_id") or 0),
            str(body.get("subject") or ""),
            str(body.get("chapter") or ""),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_flag_question(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_practice_v28 as pr
    try:
        res = await asyncio.to_thread(
            pr.flag_question_to_guard,
            int(user.get("user_id") or user.get("id") or 0),
            int(body.get("question_id") or 0),
            str(body.get("reason") or "Flagged in Practice"),
            details=str(body.get("details") or ""),
            username=str(user.get("username") or ""),
            first_name=str(user.get("first_name") or ""),
            is_owner=db.is_owner_id(user.get("user_id")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_pause(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_practice_v28 as pr
    return _json_ok(await asyncio.to_thread(pr.save_paused_practice_session, int(user.get("user_id") or user.get("id") or 0), body))


async def api_v28_practice_paused(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_practice_v28 as pr
    try:
        return _json_ok(await asyncio.to_thread(pr.load_paused_practice_session, int(user.get("user_id") or user.get("id") or 0)))
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_session_detail(request: web.Request) -> web.Response:
    user = _require_user(request)
    sid = int(request.match_info["session_id"])
    from app.services import miniapp_practice_v28 as pr
    try:
        return _json_ok(await asyncio.to_thread(pr.get_recent_session_detail, int(user.get("user_id") or user.get("id") or 0), sid))
    except ValueError as exc:
        raise web.HTTPNotFound(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v28_practice_finish(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_practice_v28 as pr
    res = await asyncio.to_thread(
        pr.finish_practice_session,
        int(user.get("user_id") or user.get("id") or 0),
        title=str(body.get("title") or ""),
        exam_track=str(body.get("exam_track") or "NEET"),
        total_questions=int(body.get("total_questions") or 0),
        correct_count=int(body.get("correct_count") or 0),
        wrong_count=int(body.get("wrong_count") or 0),
        skipped_count=int(body.get("skipped_count") or 0),
        time_taken_seconds=int(body.get("time_taken_seconds") or 0),
        timer_mode=str(body.get("timer_mode") or "off"),
        show_answers=str(body.get("show_answers") or "each"),
        chapters_count=int(body.get("chapters_count") or 0),
        review_items=body.get("review_items") or [],
        math_answers=body.get("math_answers") or [],
    )
    return _json_ok(res)
# ELISHA_PRACTICE_STUDIO_V28_END


# ELISHA_CHAT_HISTORY_V34_START
async def api_owner_v34_chathistory_users(request: web.Request) -> web.Response:
    _require_owner(request)
    q = str(request.query.get("q") or "")
    lim = int(request.query.get("limit") or 25)
    from app.services import chat_history_v34 as ch34
    users = await asyncio.to_thread(ch34.list_tracked_users, q, lim)
    return _json_ok({"ok": True, "users": users})


async def api_owner_v34_chathistory_view(request: web.Request) -> web.Response:
    _require_owner(request)
    uid = int(request.query.get("user_id") or 0)
    rk = str(request.query.get("range") or "24h")
    pid = int(request.query.get("partner_id") or 0)
    pg = int(request.query.get("page") or 1)
    from app.services import chat_history_v34 as ch34
    try:
        res = await asyncio.to_thread(
            ch34.get_user_chat_history,
            uid,
            range_key=rk,
            partner_user_id=pid or None,
            page=pg,
            per_page=20,
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_owner_v34_chathistory_png(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import chat_history_v34 as ch34
    is_sample = str(request.query.get("sample") or "").lower() in ("1", "true", "yes")
    if is_sample:
        data = ch34.build_sample_test_history()
    else:
        uid = int(request.query.get("user_id") or 0)
        rk = str(request.query.get("range") or "24h")
        pid = int(request.query.get("partner_id") or 0)
        try:
            data = await asyncio.to_thread(
                ch34.get_user_chat_history,
                uid,
                range_key=rk,
                partner_user_id=pid or None,
                page=1,
                per_page=14,
            )
        except ValueError as exc:
            raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
    png_bytes = await asyncio.to_thread(ch34.render_chat_card_png, data)
    return web.Response(
        body=png_bytes,
        content_type="image/png",
        headers={"Cache-Control": "no-store, max-age=0"},
    )


async def api_owner_v34_chathistory_delete(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import chat_history_v34 as ch34
    try:
        res = await asyncio.to_thread(
            ch34.delete_user_chat_history,
            int(body.get("user_id") or 0),
            range_key=str(body.get("range") or "24h"),
            partner_user_id=int(body.get("partner_id") or 0) or None,
            row_id=int(body.get("row_id") or 0) or None,
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_CHAT_HISTORY_V34_END


# ELISHA_AIQUESTIONS_10TYPE_V37_START
async def api_owner_v37_aiq_meta(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import ai_10type_generator_v37 as gen37
    from app.handlers import aiquestions_v37_bot as aiqb
    st = await asyncio.to_thread(aiqb._get_control_state)
    types_out = [
        {"id": tid, "name": m["name"], "short": m["short"], "default_level": m["default_level"]}
        for tid, m in gen37.QUESTION_TYPES_10.items()
    ]
    return _json_ok({
        "ok": True,
        "subjects": gen37.ALL_7_SUBJECTS_CHAPTERS,
        "types": types_out,
        "live_qb_count": st["total_qb"],
        "enabled": st["enabled"],
        "daily_target": st["daily_target"],
        "mix_mode": st["mix_mode"],
        "focus_subject": st["focus_subject"],
        "selected_subjects": st["selected_subjects"],
        "selected_chapters": st["selected_chapters"],
    })


async def api_owner_v37_aiq_config(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.handlers import aiquestions_v37_bot as aiqb
    await asyncio.to_thread(
        aiqb._save_control_state,
        enabled=bool(body["enabled"]) if "enabled" in body else None,
        daily_target=int(body["daily_target"]) if "daily_target" in body else None,
        mix_mode=str(body["mix_mode"]) if "mix_mode" in body else None,
        focus_subject=str(body["focus_subject"]) if "focus_subject" in body else None,
    )
    return _json_ok({"ok": True})


async def api_owner_v37_aiq_generate(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    import random as _rnd
    from app.services import ai_10type_generator_v37 as gen37
    from app.handlers import aiquestions_v37_bot as aiqb

    st = await asyncio.to_thread(aiqb._get_control_state)
    mix_mode = str(body.get("mix_mode") or st["mix_mode"] or "single").lower()
    subj = str(body.get("subject") or st["focus_subject"] or "Physics").strip()
    if subj not in gen37.ALL_7_SUBJECTS_CHAPTERS:
        subj = "Physics"
    chap = str(body.get("chapter") or "").strip()
    tid = int(body.get("type_id") or 0)
    lv = str(body.get("level") or "AUTO").upper()
    cnt = max(1, min(25, int(body.get("count") or 5)))

    if mix_mode == "mixed" and not chap:
        res = await asyncio.to_thread(
            gen37.run_scheduled_10type_wave,
            total_target=cnt,
            subjects=st["selected_subjects"],
            chapters_by_subject=st["selected_chapters"],
        )
        await asyncio.to_thread(aiqb._save_control_state, add_today_count=int(res.get("saved") or 0))
        return _json_ok(res)

    if not chap:
        custom_chs = (st["selected_chapters"] or {}).get(subj) or []
        chap = _rnd.choice(custom_chs or gen37.ALL_7_SUBJECTS_CHAPTERS[subj])

    res = await asyncio.to_thread(
        gen37.generate_and_verify_10type_batch,
        subject=subj,
        chapter=chap,
        count=cnt,
        force_type=tid if tid in gen37.QUESTION_TYPES_10 else None,
        force_level=lv if lv in gen37.LEVEL_LABELS else None,
        use_web_grounding=True,
        save_to_bank=True,
    )
    if not res.get("ok"):
        raise web.HTTPBadRequest(text=json.dumps({"error": res.get("error") or "Generation failed"}), content_type="application/json")
    await asyncio.to_thread(aiqb._save_control_state, add_today_count=int(res.get("verified_saved") or 0))
    return _json_ok(res)
# ELISHA_AIQUESTIONS_10TYPE_V37_END


# ELISHA_TUNNEL_SWITCHER_V38_START
async def api_owner_v38_tunnel_status(request: web.Request) -> web.Response:
    _require_owner(request)
    from app.services import tunnel_switcher_v38 as ts38
    return _json_ok(await asyncio.to_thread(ts38.get_tunnel_status))


async def api_owner_v38_tunnel_switch(request: web.Request) -> web.Response:
    _require_owner(request)
    body = await request.json()
    from app.services import tunnel_switcher_v38 as ts38
    try:
        res = await asyncio.to_thread(
            ts38.switch_tunnel_mode,
            str(body.get("mode") or "custom_domain"),
            custom_quick_url=str(body.get("quick_url") or ""),
            start_quick_process=bool(body.get("start_quick")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_TUNNEL_SWITCHER_V38_END




# ELISHA_PROFILE_GMAIL_V49_START
async def api_v49_profile_update(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_profile_gmail_v49 as pg49
    try:
        res = await asyncio.to_thread(
            pg49.update_user_profile,
            int(user["user_id"]),
            display_name=body.get("display_name"),
            avatar_base64=body.get("avatar_base64"),
            remove_avatar=bool(body.get("remove_avatar")),
        )
        return _json_ok(res)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v49_gmail_status(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_profile_gmail_v49 as pg49
    proto = request.headers.get("X-Forwarded-Proto") or request.scheme or "https"
    host = request.headers.get("Host") or ""
    fb_base = f"{proto}://{host}" if host and not host.startswith("127.0.0.1") else ""
    res = await asyncio.to_thread(pg49.get_gmail_link_status, int(user["user_id"]), fallback_base=fb_base)
    return _json_ok(res)


async def api_v49_gmail_code(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_profile_gmail_v49 as pg49
    proto = request.headers.get("X-Forwarded-Proto") or request.scheme or "https"
    host = request.headers.get("Host") or ""
    fb_base = f"{proto}://{host}" if host and not host.startswith("127.0.0.1") else ""
    try:
        res = await asyncio.to_thread(pg49.create_gmail_link_code, int(user["user_id"]), fallback_base=fb_base)
        return _json_ok(res)
    except Exception as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v49_gmail_complete(request: web.Request) -> web.Response:
    body = await request.json()
    from app.services import miniapp_profile_gmail_v49 as pg49
    try:
        user, token = await asyncio.to_thread(
            pg49.complete_gmail_link,
            code=str(body.get("code") or ""),
            gmail=str(body.get("gmail") or ""),
            google_credential=str(body.get("credential") or ""),
            user_agent=request.headers.get("User-Agent", ""),
        )
        resp = _json_ok({"ok": True, "user": user, "token": token})
        _set_web_auth_cookie(request, resp, token)
        return resp
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v49_gmail_login(request: web.Request) -> web.Response:
    body = await request.json()
    from app.services import miniapp_profile_gmail_v49 as pg49
    try:
        user, token = await asyncio.to_thread(
            pg49.login_via_linked_gmail,
            gmail=str(body.get("gmail") or ""),
            google_credential=str(body.get("credential") or ""),
            user_agent=request.headers.get("User-Agent", ""),
        )
        resp = _json_ok({"ok": True, "user": user, "token": token})
        _set_web_auth_cookie(request, resp, token)
        return resp
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")




# ELISHA_PREP_VAULT_V56_START
async def api_v56_vault_catalog(request: web.Request) -> web.Response:
    # ELISHA_VAULT_LOCK_CHECK_V62
    _vuser = _require_user(request)
    _check_feature_lock(_vuser, "lock_vault", "ELISHA Prep Vault")
    from app.services import miniapp_prep_vault_v56 as pv56
    data = dict(await asyncio.to_thread(pv56.get_vault_catalog, request.query.get("force") == "1"))
    data["is_owner"] = bool(db.is_owner_id(int(_vuser.get("user_id") or _vuser.get("id") or 0)))
    return _json_ok(data)


async def api_v56_vault_state(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_prep_vault_v56 as pv56
    data = await asyncio.to_thread(pv56.get_user_vault_state, int(user["user_id"]))
    return _json_ok(data)


async def api_v56_vault_toggle(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_prep_vault_v56 as pv56
    try:
        data = await asyncio.to_thread(
            pv56.toggle_user_vault_item,
            int(user["user_id"]),
            str(body.get("kind") or ""),
            str(body.get("item_id") or ""),
        )
        return _json_ok(data)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v56_vault_mark_bulk(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_prep_vault_v56 as pv56
    ids = body.get("item_ids") if isinstance(body, dict) else []
    mark_all = bool(body.get("mark_all", True)) if isinstance(body, dict) else True
    data = await asyncio.to_thread(pv56.mark_items_learned_bulk, int(user["user_id"]), list(ids or []), mark_all)
    return _json_ok(data)


async def api_v56_vault_continue(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_prep_vault_v56 as pv56
    data = await asyncio.to_thread(pv56.update_user_continue, int(user["user_id"]), body if isinstance(body, dict) else {})
    return _json_ok(data)


async def api_v56_vault_srs(request: web.Request) -> web.Response:
    user = _require_user(request)
    body = await request.json()
    from app.services import miniapp_prep_vault_v56 as pv56
    try:
        data = await asyncio.to_thread(
            pv56.record_srs_review,
            int(user["user_id"]),
            str(body.get("card_id") or ""),
            str(body.get("rating") or ""),
        )
        return _json_ok(data)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")
# ELISHA_PREP_VAULT_V56_END


# ELISHA_NOTIF_HUB_V53_START
def _v53_is_owner_user(user: dict | None) -> bool:
    if not isinstance(user, dict):
        return False
    if user.get("is_owner"):
        return True
    try:
        from app.config.owners import get_owner_ids as _get_oids
        oids = set(int(x) for x in _get_oids())
        for k in ("user_id", "telegram_user_id", "linked_tg_id", "tg_user_id"):
            val = user.get(k)
            if val is not None and int(val) in oids:
                return True
    except Exception:
        pass
    return False


async def api_v53_notifications_hub(request: web.Request) -> web.Response:
    from app.services import miniapp_notifications_v53 as nh53
    is_owner = False
    try:
        user = _require_user(request)
        is_owner = _v53_is_owner_user(user)
    except Exception:
        pass
    payload = await asyncio.to_thread(nh53.get_notifications_hub_payload, is_owner)
    return _json_ok(payload)


async def api_v53_notifications_news_add(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not _v53_is_owner_user(user):
        raise web.HTTPForbidden(text=json.dumps({"error": "Owner access required."}), content_type="application/json")
    body = await request.json()
    from app.services import miniapp_notifications_v53 as nh53
    try:
        item = await asyncio.to_thread(
            nh53.add_app_news_item,
            title=str(body.get("title") or ""),
            summary=str(body.get("summary") or ""),
            version=str(body.get("version") or ""),
            tag=str(body.get("tag") or "UPDATE"),
            date_str=str(body.get("date") or ""),
            highlights=body.get("highlights") if isinstance(body.get("highlights"), list) else [],
        )
        return _json_ok({"ok": True, "item": item})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v53_notifications_news_update(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not _v53_is_owner_user(user):
        raise web.HTTPForbidden(text=json.dumps({"error": "Owner access required."}), content_type="application/json")
    nid = str(request.match_info.get("news_id") or "").strip()
    body = await request.json()
    from app.services import miniapp_notifications_v53 as nh53
    try:
        item = await asyncio.to_thread(
            nh53.update_app_news_item,
            nid,
            title=str(body.get("title") or ""),
            summary=str(body.get("summary") or ""),
            version=str(body.get("version")) if "version" in body else None,
            tag=str(body.get("tag")) if "tag" in body else None,
            date_str=str(body.get("date")) if "date" in body else None,
            highlights=body.get("highlights") if isinstance(body.get("highlights"), list) else None,
        )
        return _json_ok({"ok": True, "item": item})
    except ValueError as exc:
        raise web.HTTPBadRequest(text=json.dumps({"error": str(exc)}), content_type="application/json")


async def api_v53_notifications_news_delete(request: web.Request) -> web.Response:
    user = _require_user(request)
    if not _v53_is_owner_user(user):
        raise web.HTTPForbidden(text=json.dumps({"error": "Owner access required."}), content_type="application/json")
    nid = str(request.match_info.get("news_id") or "").strip()
    from app.services import miniapp_notifications_v53 as nh53
    ok = await asyncio.to_thread(nh53.delete_app_news_item, nid)
    return _json_ok({"ok": bool(ok)})
# ELISHA_NOTIF_HUB_V53_END


async def api_v49_gmail_unlink(request: web.Request) -> web.Response:
    user = _require_user(request)
    from app.services import miniapp_profile_gmail_v49 as pg49
    res = await asyncio.to_thread(pg49.unlink_gmail, int(user["user_id"]))
    return _json_ok(res)
# ELISHA_PROFILE_GMAIL_V49_END

# ELISHA_FONT_STUDIO_V51_START
async def api_v51_fonts_render(request: web.Request) -> web.Response:
    from app.services import font_studio_v51 as fs51
    text = request.query.get("text", "ELISHA")
    try:
        page = int(request.query.get("page", "1") or 1)
    except ValueError:
        page = 1
    frame = request.query.get("frame", "none")
    category = request.query.get("category", "All")
    query = request.query.get("q", "")
    res = await asyncio.to_thread(
        fs51.render_font_page,
        text,
        page=page,
        per_page=20,
        frame_id=frame,
        category=category,
        query=query,
    )
    return _json_ok(res)
# ELISHA_FONT_STUDIO_V51_END



# ELISHA_VIDEO_STORY_2GB_IMPORT_V99_1_START
async def api_v99_videostory_import(request: web.Request) -> web.Response:
    """Owner-HMAC signed 1 KB metadata import from Termux 2 GB Reel Studio (0 video bytes on Render!)."""
    raw_body = await request.read()
    if len(raw_body) > 65536:
        raise web.HTTPRequestEntityTooLarge(max_size=65536, actual_size=len(raw_body))
    sig = str(request.headers.get("X-Elisha-Vs-Auth") or "")
    from app.features import dm_video_story as _dvs99

    if not _dvs99.verify_vs_import_hmac(raw_body, sig):
        raise web.HTTPForbidden(text=json.dumps({"ok": False, "error": "Invalid Owner HMAC signature"}), content_type="application/json")
    try:
        data = json.loads(raw_body.decode("utf-8"))
        bot_obj = getattr(_BOT_APPLICATION, "bot", None) if _BOT_APPLICATION is not None else None
        res = await _dvs99.import_precut_video_story(
            bot_obj,
            title=str(data.get("title") or ""),
            premise=str(data.get("premise") or ""),
            episodes=list(data.get("episodes") or []),
            total_days=int(data.get("total_days") or 7),
            source_mode=str(data.get("source_mode") or "termux_2gb"),
            notify_owner=True,
        )
        return _json_ok(res)
    except Exception as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)
# ELISHA_VIDEO_STORY_2GB_IMPORT_V99_1_END


def create_miniapp_web_app() -> web.Application:
    app = web.Application(client_max_size=64 * 1024 * 1024, middlewares=[instant_cloud_sync_middleware, gzip_json_middleware])
    # Static & Avatars
    app.router.add_get("/", index_page)
    app.router.add_get("/assets/{name}", static_asset)
    app.router.add_get("/api/avatar/bot", api_avatar_bot)
    app.router.add_get("/api/avatar/user/{user_id}", api_avatar_user)
    app.router.add_get("/api/avatar/preset/{avatar_id}", api_avatar_preset)
    # Health & Legacy
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/autoquiz", api_autoquiz_get)
    app.router.add_post("/api/autoquiz", api_autoquiz_update)
    # Student / Shared
    app.router.add_get("/api/bootstrap", api_bootstrap)
    app.router.add_get("/api/activity/recent", api_recent_activity)
    app.router.add_post("/api/user/prefs", api_user_prefs)
    app.router.add_get("/api/avatars", api_avatars_list)
    app.router.add_post("/api/avatars/equip", api_avatars_equip)
    app.router.add_post("/api/qotd/answer", api_qotd_answer)
    app.router.add_get("/api/qotd/who_answered", api_qotd_who_answered)
    app.router.add_get("/api/practice/catalog", api_practice_catalog)
    app.router.add_get("/api/practice/chapters", api_practice_chapters)
    app.router.add_get("/api/practice/hard_catalog", api_practice_hard_catalog)
    app.router.add_get("/api/tests/builder_catalog", api_tests_builder_catalog)
    app.router.add_post("/api/tests/custom_create", api_tests_custom_create)
    app.router.add_post("/api/practice/start", api_practice_start)
    app.router.add_post("/api/practice/answer", api_practice_answer)
    app.router.add_post("/api/practice/sessions/save", api_practice_session_save)
    app.router.add_get("/api/practice/sessions", api_practice_sessions_list)
    app.router.add_get("/api/practice/sessions/{session_id}", api_practice_session_detail)
    app.router.add_post("/api/practice/bookmark", api_bookmark_toggle)
    app.router.add_post("/api/practice/report", api_practice_report)
    app.router.add_post("/api/practice/send_pdf_dm", api_practice_send_pdf_dm)
    app.router.add_get("/api/practice/pdf_download/{filename}", api_practice_pdf_download)
    app.router.add_get("/api/owner/reports", api_owner_reports_get)
    app.router.add_post("/api/owner/reports/action", api_owner_reports_action)
    app.router.add_post("/api/ai/explain", api_ai_explain)
    app.router.add_get("/api/tests", api_tests_list)
    app.router.add_get("/api/owner/v38/tunnel/status", api_owner_v38_tunnel_status)
    app.router.add_post("/api/owner/v38/tunnel/switch", api_owner_v38_tunnel_switch)
    app.router.add_post("/api/owner/v37/aiquestions/config", api_owner_v37_aiq_config)
    app.router.add_get("/api/owner/v37/aiquestions/meta", api_owner_v37_aiq_meta)
    app.router.add_post("/api/owner/v37/aiquestions/generate", api_owner_v37_aiq_generate)
    app.router.add_get("/api/owner/v34/chathistory/users", api_owner_v34_chathistory_users)
    app.router.add_get("/api/owner/v34/chathistory/view", api_owner_v34_chathistory_view)
    app.router.add_get("/api/owner/v34/chathistory/card.png", api_owner_v34_chathistory_png)
    app.router.add_post("/api/owner/v34/chathistory/delete", api_owner_v34_chathistory_delete)
    app.router.add_post("/api/v28/practice/special_start", api_v28_practice_special_start)
    app.router.add_post("/api/v28/practice/save_question", api_v28_practice_save_question)
    app.router.add_post("/api/v28/practice/flag_question", api_v28_practice_flag_question)
    app.router.add_post("/api/v28/practice/pause", api_v28_practice_pause)
    app.router.add_get("/api/v28/practice/paused", api_v28_practice_paused)
    app.router.add_get("/api/v28/practice/session/{session_id}", api_v28_practice_session_detail)
    app.router.add_get("/api/v28/practice/catalog", api_v28_practice_catalog)
    app.router.add_post("/api/v28/practice/start", api_v28_practice_start)
    app.router.add_post("/api/v28/practice/finish", api_v28_practice_finish)
    app.router.add_post("/api/v29/pdf/practice_report", api_v29_pdf_practice_report)
    app.router.add_get("/api/v29/pdf/download/{token}", api_v29_pdf_download)
    app.router.add_get("/api/owner/v27/guard/status", api_owner_v27_guard_status)
    app.router.add_post("/api/owner/v27/guard/filter_batch", api_owner_v27_guard_filter)
    app.router.add_post("/api/owner/v27/guard/heal_batch", api_owner_v27_guard_heal)
    app.router.add_post("/api/owner/v27/guard/clean_latex", api_owner_v27_guard_clean_latex)
    app.router.add_post("/api/owner/v27/guard/toggle", api_owner_v27_guard_toggle)
    app.router.add_get("/api/v26/math/overview", api_v26_math_overview)
    app.router.add_get("/api/v26/math/questions", api_v26_math_questions)
    app.router.add_post("/api/v26/math/answer", api_v26_math_answer)
    app.router.add_post("/api/v26/track", api_v26_track_save)
    app.router.add_get("/api/v24/pay/config", api_v24_pay_config)
    app.router.add_get("/api/v24/pay/qr/{order_id}", api_v24_pay_qr_svg)
    app.router.add_get("/api/v24/pay/owner_tap", api_v24_pay_owner_tap)
    app.router.add_post("/api/v24/pay/create_order", api_v24_pay_create_order)
    app.router.add_post("/api/v24/pay/auto_confirm", api_v24_pay_auto_confirm)
    app.router.add_post("/api/v24/pay/razorpay_verify", api_v24_pay_razorpay_verify)
    app.router.add_get("/api/v24/pay/status/{order_id}", api_v24_pay_status)
    app.router.add_post("/api/v24/pay/upi_webhook", api_v24_pay_upi_webhook)
    app.router.add_get("/api/owner/v24/autopay/config", api_owner_v24_autopay_config_get)
    app.router.add_post("/api/owner/v24/autopay/config", api_owner_v24_autopay_config_save)
    app.router.add_get("/api/owner/v24/autopay/orders", api_owner_v24_autopay_orders)
    app.router.add_post("/api/owner/v24/autopay/revoke", api_owner_v24_autopay_revoke)
    app.router.add_post("/api/owner/v24/autopay/approve", api_owner_v24_autopay_approve)
    app.router.add_get("/api/v24/support/session", api_v24_support_session)
    app.router.add_post("/api/v24/support/send", api_v24_support_send)
    app.router.add_post("/api/v24/support/escalate", api_v24_support_escalate)
    app.router.add_get("/api/owner/v24/support/tickets", api_owner_v24_support_tickets)
    app.router.add_post("/api/owner/v24/support/reply", api_owner_v24_support_reply)
    app.router.add_get("/api/v61/support/hub", api_v61_support_hub)
    app.router.add_post("/api/v61/support/ai/send", api_v61_support_ai_send)
    app.router.add_post("/api/v61/support/ai/clear", api_v61_support_ai_clear)
    app.router.add_post("/api/v61/support/owner/create", api_v61_support_owner_create)
    app.router.add_post("/api/v61/support/owner/send", api_v61_support_owner_send)
    app.router.add_post("/api/v61/support/owner/resolve", api_v61_support_owner_resolve)
    app.router.add_post("/api/web_auth/avatar", api_web_auth_avatar_upload)
    app.router.add_delete("/api/web_auth/avatar", api_web_auth_avatar_delete)
    app.router.add_get("/api/web_auth/avatar/{uid}", api_web_auth_avatar_get)
    app.router.add_get("/api/web_auth/config", api_web_auth_config)
    app.router.add_get("/api/v56/vault/catalog", api_v56_vault_catalog)
    app.router.add_get("/api/v56/vault/state", api_v56_vault_state)
    app.router.add_post("/api/v56/vault/toggle", api_v56_vault_toggle)
    app.router.add_post("/api/v56/vault/mark_bulk", api_v56_vault_mark_bulk)
    app.router.add_post("/api/v56/vault/continue", api_v56_vault_continue)
    app.router.add_post("/api/v56/vault/srs", api_v56_vault_srs)
    app.router.add_get("/api/v53/notifications/hub", api_v53_notifications_hub)
    app.router.add_post("/api/v53/notifications/news", api_v53_notifications_news_add)
    app.router.add_delete("/api/v53/notifications/news/{news_id}", api_v53_notifications_news_delete)
    app.router.add_put("/api/v53/notifications/news/{news_id}", api_v53_notifications_news_update)
    app.router.add_post("/api/v53/notifications/news/{news_id}/edit", api_v53_notifications_news_update)
    app.router.add_post("/api/v53/notifications/news/{news_id}/delete", api_v53_notifications_news_delete)
    app.router.add_get("/api/web_auth/me", api_web_auth_me)
    app.router.add_post("/api/web_auth/register", api_web_auth_register)
    app.router.add_post("/api/web_auth/login", api_web_auth_login)
    app.router.add_post("/api/web_auth/google", api_web_auth_google)
    app.router.add_post("/api/web_auth/logout", api_web_auth_logout)
    app.router.add_post("/api/v49/profile/update", api_v49_profile_update)
    app.router.add_get("/api/v49/gmail/status", api_v49_gmail_status)
    app.router.add_post("/api/v49/gmail/code", api_v49_gmail_code)
    app.router.add_post("/api/v49/gmail/complete", api_v49_gmail_complete)
    app.router.add_post("/api/v49/gmail/login", api_v49_gmail_login)
    app.router.add_post("/api/v49/gmail/unlink", api_v49_gmail_unlink)
    app.router.add_get("/api/v51/fonts", api_v51_fonts_render)
    app.router.add_post("/api/owner/v23/web_auth/google_client_id", api_owner_v23_google_client_id)
    app.router.add_get("/api/owner/v22/syllabus_pdf/ai_status", api_owner_v22_ai_status)
    app.router.add_post("/api/owner/v22/syllabus_pdf/preview", api_owner_v22_syllabus_preview)
    app.router.add_post("/api/owner/v22/syllabus_pdf/auto_create", api_owner_v22_syllabus_auto_create)
    app.router.add_post("/api/owner/v22/syllabus_pdf/create", api_owner_v22_syllabus_create)
    app.router.add_post("/api/owner/v22/syllabus_pdf/delete", api_owner_v22_syllabus_delete)
    app.router.add_get("/api/owner/v21/tests/access", api_owner_v21_tests_access_get)
    app.router.add_post("/api/owner/v21/tests/access", api_owner_v21_tests_access_save)
    app.router.add_get("/api/v21/cbt/dashboard", api_v21_cbt_dashboard)
    app.router.add_get("/api/v21/cbt/syllabus/{test_id}", api_v21_cbt_syllabus)
    app.router.add_post("/api/v21/cbt/start", api_v21_cbt_start)
    app.router.add_post("/api/v21/cbt/progress", api_v21_cbt_progress)
    app.router.add_post("/api/v21/cbt/submit", api_v21_cbt_submit)
    app.router.add_get("/api/v21/cbt/result/{attempt_id}", api_v21_cbt_result)
    app.router.add_post("/api/v20/library", api_v20_library_mutate)
    app.router.add_post("/api/v20/cart", api_v20_cart_mutate)
    app.router.add_get("/api/owner/v20/deck", api_owner_v20_deck)
    app.router.add_get("/api/owner/v20/cmd/{cmd_name}", api_owner_v20_cmd)
    app.router.add_get("/api/v20/pdfs_meta", api_v20_pdfs_meta)
    app.router.add_post("/api/owner/v20/pdfs/rename", api_owner_v20_pdf_rename)
    app.router.add_get("/api/tests/syllabus", api_tests_syllabus_all)
    app.router.add_get("/api/tests/syllabus/{test_key}", api_tests_syllabus_one)
    app.router.add_get("/api/owner/tests/syllabus_catalog", api_owner_tests_syllabus_catalog)
    app.router.add_post("/api/owner/tests/syllabus", api_owner_tests_syllabus_save)
    app.router.add_post("/api/tests/start", api_tests_start)
    app.router.add_post("/api/tests/save", api_tests_save)
    app.router.add_post("/api/tests/submit", api_tests_submit)
    app.router.add_get("/api/tests/result/{attempt_id}", api_tests_result)
    app.router.add_get("/api/leaderboard", api_leaderboard)  # Strictly Owner-Only!
    app.router.add_get("/api/store", api_store_list)
    app.router.add_post("/api/store/claim", api_store_claim)
    app.router.add_get("/api/library", api_library_list)
    app.router.add_get("/api/pdf/file/{item_id}", api_pdf_stream)
    app.router.add_get("/api/payments/checkout", api_payments_checkout)
    app.router.add_get("/api/payments/qr_svg", api_payments_qr_svg)
    app.router.add_get("/api/payments/pass_plans", api_payments_pass_plans)
    app.router.add_get("/api/flash/stats", api_flash_stats)
    app.router.add_post("/api/flash/start", api_flash_start)
    app.router.add_post("/api/flash/finish", api_flash_finish)
    app.router.add_post("/api/payments/stars_invoice", api_payments_stars_invoice)
    app.router.add_post("/api/payments/upi_submit", api_payments_upi_submit)
    app.router.add_post("/api/coupons/redeem", api_coupon_redeem)
    app.router.add_get("/api/study/plan", api_study_plan_get)
    app.router.add_post("/api/study/plan", api_study_plan_generate)
    app.router.add_post("/api/study/focus", api_focus_log)
    app.router.add_get("/api/mistakes", api_mistakes_list)
    app.router.add_post("/api/mistakes/master", api_mistakes_master)
    app.router.add_post("/api/study/plan/check", api_study_plan_check)
    app.router.add_get("/api/study/focus/dashboard", api_focus_dashboard)
    app.router.add_post("/api/study/focus/allowed_apps", api_focus_allowed_apps)
    # Strict Owner-Only Command Studio
    app.router.add_get("/api/owner/overview", api_owner_overview)
    app.router.add_get("/api/security/lock/status", api_security_lock_status)
    app.router.add_post("/api/security/lock/dismiss_prompt", api_security_lock_dismiss_prompt)
    app.router.add_post("/api/security/lock/setup", api_security_lock_setup)
    app.router.add_post("/api/security/lock/toggle", api_security_lock_toggle)
    app.router.add_post("/api/security/lock/email", api_security_lock_email)
    app.router.add_post("/api/security/lock/verify", api_security_lock_verify)
    app.router.add_post("/api/security/lock/forgot", api_security_lock_forgot)
    app.router.add_post("/api/security/lock/reset", api_security_lock_reset)
    app.router.add_get("/api/owner/member_locks_map", api_owner_member_locks_map)
    app.router.add_get("/api/owner/member_audit/{user_id}", api_owner_member_audit)
    app.router.add_post("/api/owner/member_lock", api_owner_member_lock_action)
    app.router.add_get("/api/owner/activity_feed", api_owner_activity_feed)
    app.router.add_post("/api/owner/settings", api_owner_settings)
    app.router.add_post("/api/owner/subject_lock", api_owner_subject_lock)
    app.router.add_post("/api/owner/user", api_owner_user_update)
    app.router.add_get("/api/owner/user/{user_id}", api_owner_user_detail)
    app.router.add_post("/api/owner/user/pass_days", api_owner_user_set_pass_days)
    app.router.add_post("/api/owner/ai_guard", api_owner_ai_guard_action)
    app.router.add_post("/api/owner/grant_item", api_owner_grant_item)
    app.router.add_post("/api/owner/payments", api_owner_payments_update)
    app.router.add_post("/api/owner/payments/action", api_owner_payments_action)
    app.router.add_post("/api/owner/store/upload_pdf", api_owner_store_upload_pdf)
    app.router.add_post("/api/owner/store/upsert", api_owner_store_upsert)
    app.router.add_post("/api/owner/store/clear_all", api_owner_store_clear_all)
    app.router.add_post("/api/owner/tests/upsert", api_owner_test_upsert)
    app.router.add_post("/api/owner/avatars", api_owner_avatar_update)
    app.router.add_post("/api/owner/coupons/create", api_owner_coupon_create)
    app.router.add_post("/api/owner/coupons/action", api_owner_coupon_action)
    app.router.add_post("/api/owner/sync", api_owner_sync_now)
    app.router.add_post("/api/owner/reset_my_stats", api_owner_reset_my_stats)
    app.router.add_get("/api/owner/bot/livequestions", api_owner_bot_livequestions)
    app.router.add_get("/api/owner/bot/qaudit", api_owner_bot_qaudit_get)
    app.router.add_post("/api/owner/bot/qaudit/run", api_owner_bot_qaudit_run)
    app.router.add_get("/api/owner/bot/aikeystatus", api_owner_bot_aikeystatus_get)
    app.router.add_post("/api/owner/bot/aikeystatus/test", api_owner_bot_aikeystatus_test)
    app.router.add_post("/api/owner/bot/aikeystatus/clear_cooldowns", api_owner_bot_aikeystatus_clear_cd)
    app.router.add_post("/api/owner/bot/aikeystatus/cycle_route", api_owner_bot_aikeystatus_cycle_route)
    app.router.add_post("/api/owner/bot/aiquestions/settings", api_owner_bot_aiquestions_settings)
    app.router.add_post("/api/owner/bot/qaudit/native", api_owner_bot_qaudit_native)
    app.router.add_get("/api/owner/bot/aiquestions", api_owner_bot_aiquestions_get)
    app.router.add_post("/api/owner/bot/aiquestions/toggle", api_owner_bot_aiquestions_toggle)
    app.router.add_post("/api/owner/bot/aiquestions/generate", api_owner_bot_aiquestions_generate)
    app.router.add_get("/api/owner/bot/autoquiz", api_owner_bot_autoquiz_get)
    app.router.add_post("/api/owner/bot/autoquiz", api_owner_bot_autoquiz_update)
    app.router.add_get("/api/owner/bot/autoquiz/catalog", api_owner_bot_autoquiz_catalog)
    app.router.add_post("/api/owner/bot/autoquiz/action", api_owner_bot_autoquiz_action)
    app.router.add_get("/api/owner/app_link", api_owner_app_link_get)
    app.router.add_post("/api/owner/app_link", api_owner_app_link_save)
    app.router.add_get("/api/owner/qotd", api_owner_qotd_get)
    app.router.add_get("/api/owner/qotd/search", api_owner_qotd_search)
    app.router.add_post("/api/owner/qotd/set_bank", api_owner_qotd_set_bank)
    app.router.add_post("/api/owner/qotd/ai_pick", api_owner_qotd_ai_pick)
    app.router.add_post("/api/owner/qotd/set_custom", api_owner_qotd_set_custom)
    app.router.add_post("/api/owner/qotd/reset", api_owner_qotd_reset)
    app.router.add_post("/api/v99/videostory/import", api_v99_videostory_import)
    from app.services import ai_smart_guard_v27 as _sg27
    _sg27.attach_smart_guard_worker(app)
    try:
        from app.services import explanation_formatter_v33 as _ef33
        _ef33.install_telegram_autoquiz_blockquote_hook()
    except Exception:
        pass
    # ELISHA_EASY_BUTTON_STUDIO_V118 (Standalone /button-studio WebApp; main Mini App untouched!)
    try:
        from app.services.button_studio_webapp import register_button_studio_routes as _reg_ebtn_web_v118
        _reg_ebtn_web_v118(app)
    except Exception as _eb118_exc:
        print(f"⚠️ button_studio_webapp mount skipped: {_eb118_exc}", flush=True)
    return app


async def start_miniapp_server(application, host: str = "127.0.0.1", port: int = 8088):
    global _BOT_APPLICATION, _SYNC_TASK
    _BOT_APPLICATION = application
    if application.bot_data.get("miniapp_runner"):
        return
    await asyncio.to_thread(db.init_miniapp_db)
    app = create_miniapp_web_app()
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    application.bot_data["miniapp_runner"] = runner
    _SYNC_TASK = asyncio.create_task(_periodic_auto_sync(), name="elisha-miniapp-autosync")
    print(f"🚀 ELISHA Academy Pro v3.0 Mini App Server LIVE on http://{host}:{port}", flush=True)


async def stop_miniapp_server(application):
    global _SYNC_TASK
    if _SYNC_TASK is not None and not _SYNC_TASK.done():
        _SYNC_TASK.cancel()
        _SYNC_TASK = None
    runner = application.bot_data.pop("miniapp_runner", None)
    if runner:
        await runner.cleanup()

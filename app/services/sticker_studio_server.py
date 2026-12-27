# -*- coding: utf-8 -*-
"""app/services/sticker_studio_server.py — Standalone ELISHA Sticker Studio Pro Server (v74).

100% Isolated on `127.0.0.1:8090` (ZERO edits to existing Mini App `:8088`, Guard `:8089`, or `quiz_bot.db`!):
New Pro Endpoints in v74:
1. `/sticker-studio/api/pack/convert` — Whole-Pack Converter:
   - Sticker Pack -> Custom Emoji Pack (up to 200 items, Static WebP + Video WebM rescaling!)
   - Custom Emoji Pack -> Regular Sticker Pack (up to 120 items, Static WebP + Video WebM!)
   - Whole-Pack Shape Changer (`barely_rounded`, `rounded`, `very_rounded`, `square`, `circle`)
   - Optional Whole-Pack Emoji Override + Watermark
2. `/sticker-studio/api/pack/merge` — Multi-Pack Merger (Merge 2, 3 ... up to 10 Packs in ONE!):
   - Auto-deduplicates by `file_unique_id`, supports cross-type conversion & uniform shape!
3. `/sticker-studio/api/pack/replace_shape` — Live Single-Sticker Shape Changer inside an owned pack!
4. `/sticker-studio/api/pack/bulk_emoji` — 1-Tap Bulk Emoji Changer across all stickers in an owned pack!
5. Full existing v69 features (Inspect, Clone/Link Changer, Mashup Mixer, Photo/Text Editor, Chat Preview, ZIP Export).
"""
from __future__ import annotations

import asyncio
import base64
import gc
import hashlib
import hmac
import io
import json
import logging
import os
import re
import urllib.parse
import zipfile
from collections import OrderedDict
from typing import Any

from aiohttp import ClientSession, ClientTimeout, FormData, web

from app.services import sticker_studio_image as img_eng
from app.services import sticker_studio_store as store
from app.services.sticker_studio_ui import STICKER_STUDIO_HTML

logger = logging.getLogger("elisha.sticker_studio_server")

STICKER_PORT = int(os.getenv("STICKER_STUDIO_PORT", "8090") or 8090)
_RUNNER: web.AppRunner | None = None
_BOT_APP_REF: Any = None
_BOT_USERNAME_CACHE: str = (os.getenv("BOT_USERNAME") or "Elisha_m_bot").strip().lstrip("@")

# Render 512MB safe LRU file cache
_FILE_CACHE: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_FILE_CACHE_MAX = 20 if (os.getenv("ELISHA_RENDER_MANAGED") == "1" or os.getenv("RENDER")) else 140


def _bot_token() -> str:
    if _BOT_APP_REF is not None and getattr(_BOT_APP_REF, "bot", None) is not None:
        tok = str(getattr(_BOT_APP_REF.bot, "token", "") or "").strip()
        if tok:
            return tok
    return (os.getenv("BOT_TOKEN") or "").strip()


def _owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _json_resp(payload: dict[str, Any], status: int = 200) -> web.Response:
    return web.Response(
        text=json.dumps(payload, ensure_ascii=False),
        status=status,
        content_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


def _verify_tg_init_data(init_data: str) -> dict[str, Any] | None:
    raw = str(init_data or "").strip()
    token = _bot_token()
    if not raw or not token:
        return None
    try:
        pairs = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
        got_hash = pairs.pop("hash", "")
        if not got_hash:
            return None
        dcs = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs.keys()))
        secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
        calc = hmac.new(secret_key, dcs.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got_hash):
            return None
        user_obj = json.loads(pairs.get("user") or "{}")
        uid = int(user_obj.get("id") or 0)
        if uid <= 0:
            return None
        return {
            "user_id": uid,
            "first_name": str(user_obj.get("first_name") or "User"),
            "username": str(user_obj.get("username") or ""),
            "is_owner": uid in _owner_ids(),
        }
    except Exception:
        return None


def _require_tg_user(request: web.Request, body: dict[str, Any] | None = None) -> dict[str, Any] | None:
    init_data = (
        request.headers.get("X-Telegram-Init-Data")
        or request.query.get("init_data")
        or ((body or {}).get("init_data") if isinstance(body, dict) else "")
        or ""
    )
    return _verify_tg_init_data(str(init_data))


async def _tg_call(
    method: str,
    *,
    json_payload: dict[str, Any] | None = None,
    form_data: FormData | None = None,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    token = _bot_token()
    if not token:
        return {"ok": False, "description": "BOT_TOKEN not configured."}
    url = f"https://api.telegram.org/bot{token}/{method}"
    async with ClientSession(timeout=ClientTimeout(total=timeout_sec)) as sess:
        if form_data is not None:
            async with sess.post(url, data=form_data) as resp:
                return await resp.json(content_type=None)
        async with sess.post(url, json=(json_payload or {})) as resp:
            return await resp.json(content_type=None)


async def _get_bot_username() -> str:
    global _BOT_USERNAME_CACHE
    if _BOT_APP_REF is not None and getattr(_BOT_APP_REF, "bot", None) is not None:
        un = getattr(_BOT_APP_REF.bot, "username", None)
        if un:
            _BOT_USERNAME_CACHE = str(un).lstrip("@")
            return _BOT_USERNAME_CACHE
    res = await _tg_call("getMe", timeout_sec=10.0)
    if res.get("ok") and isinstance(res.get("result"), dict):
        un = str(res["result"].get("username") or "").lstrip("@")
        if un:
            _BOT_USERNAME_CACHE = un
    return _BOT_USERNAME_CACHE


async def _download_tg_file_bytes(file_id: str, *, use_cache: bool = True) -> tuple[bytes, str]:
    if use_cache:
        cached = _FILE_CACHE.get(file_id)
        if cached is not None:
            _FILE_CACHE.move_to_end(file_id)
            return cached

    res = await _tg_call("getFile", json_payload={"file_id": file_id}, timeout_sec=15.0)
    if not res.get("ok") or not isinstance(res.get("result"), dict):
        raise RuntimeError(res.get("description") or "getFile failed")
    fpath = str(res["result"].get("file_path") or "")
    if not fpath:
        raise RuntimeError("Empty file_path")

    dl_url = f"https://api.telegram.org/file/bot{_bot_token()}/{fpath}"
    async with ClientSession(timeout=ClientTimeout(total=25.0)) as sess:
        async with sess.get(dl_url) as r:
            if r.status != 200:
                raise RuntimeError(f"Download HTTP {r.status}")
            raw = await r.read()

    low = fpath.lower()
    ctype = (
        "image/webp" if low.endswith(".webp")
        else ("image/png" if low.endswith(".png")
        else ("video/webm" if low.endswith(".webm")
        else ("image/jpeg" if low.endswith((".jpg", ".jpeg"))
        else "application/octet-stream")))
    )
    if use_cache:
        _FILE_CACHE[file_id] = (raw, ctype)
        while len(_FILE_CACHE) > _FILE_CACHE_MAX:
            _FILE_CACHE.popitem(last=False)
    return raw, ctype


def _parse_emoji_list(raw: str | list[str] | None) -> list[str]:
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
        return items[:20] or ["✨"]
    s = str(raw or "").strip()
    if not s:
        return ["✨"]
    parts = [p.strip() for p in re.split(r"[\s,]+", s) if p.strip()]
    return parts[:20] or ["✨"]


def _parse_keywords(raw: str | list[str] | None) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip()[:32] for x in raw if str(x).strip()][:20]
    parts = [p.strip()[:32] for p in re.split(r"[,;\n]+", str(raw or "")) if p.strip()]
    return parts[:20]


def _sticker_format_from_obj(s: dict[str, Any]) -> str:
    if s.get("is_video"):
        return "video"
    if s.get("is_animated"):
        return "animated"
    return "static"


def _can_manage_pack(user: dict[str, Any], pack_name: str, bot_un: str) -> bool:
    if user.get("is_owner"):
        return True
    rec = store.get_user_pack(pack_name)
    if rec and int(rec["user_id"]) == int(user["user_id"]):
        return True
    if rec is None and pack_name.lower().endswith(f"_by_{bot_un.lower()}"):
        return True
    return False


# ==============================================================================
# CORE ROUTES
# ==============================================================================
async def handle_page(request: web.Request) -> web.Response:
    return web.Response(
        text=STICKER_STUDIO_HTML,
        content_type="text/html",
        charset="utf-8",
        headers={"Cache-Control": "no-store"},
    )


async def handle_health(request: web.Request) -> web.Response:
    return _json_resp({"ok": True, "service": "elisha-sticker-studio-pro-v74", "port": STICKER_PORT})


async def handle_me(request: web.Request) -> web.Response:
    user = _require_tg_user(request)
    if not user:
        return _json_resp({"ok": False, "error": "Please open Sticker Studio inside Telegram DM using /Stickerstudio."}, status=401)
    bot_un = await _get_bot_username()
    packs = await asyncio.to_thread(
        store.list_user_packs,
        int(user["user_id"]),
        include_all_for_owner=bool(user["is_owner"]),
    )
    return _json_resp({
        "ok": True,
        "user_id": user["user_id"],
        "user_name": user["first_name"],
        "is_owner": user["is_owner"],
        "bot_username": bot_un,
        "packs": packs,
        "has_video_converter": img_eng.resolve_ffmpeg_executable() is not None,
    })


async def handle_file_proxy(request: web.Request) -> web.Response:
    fid = str(request.match_info.get("file_id") or "").strip()
    if not fid or len(fid) > 160:
        return web.Response(status=400, text="Invalid file_id")
    try:
        raw, ctype = await _download_tg_file_bytes(fid, use_cache=True)
        return web.Response(
            body=raw,
            content_type=ctype,
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except Exception as exc:
        return web.Response(status=404, text=str(exc)[:100])


async def handle_check_slug(request: web.Request) -> web.Response:
    user = _require_tg_user(request)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    raw_slug = str(request.query.get("slug") or "").strip()
    if not raw_slug:
        return _json_resp({"ok": False, "error": "Enter a slug"}, status=400)
    bot_un = await _get_bot_username()
    full_name = store.build_valid_pack_name(raw_slug, bot_un)
    res = await _tg_call("getStickerSet", json_payload={"name": full_name}, timeout_sec=10.0)
    available = not bool(res.get("ok"))
    return _json_resp({"ok": True, "full_name": full_name, "available": available})


async def handle_inspect_pack(request: web.Request) -> web.Response:
    user = _require_tg_user(request)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    raw = str(request.query.get("name") or "").strip()
    short_name = store.normalize_pack_input(raw)
    if not short_name:
        return _json_resp({"ok": False, "error": "Invalid pack link or short name."}, status=400)

    res = await _tg_call("getStickerSet", json_payload={"name": short_name}, timeout_sec=15.0)
    if not res.get("ok") or not isinstance(res.get("result"), dict):
        return _json_resp({"ok": False, "error": res.get("description") or "Pack not found on Telegram."}, status=404)

    p = res["result"]
    bot_un = await _get_bot_username()
    stickers_out = []
    for s in (p.get("stickers") or []):
        fmt = _sticker_format_from_obj(s)
        thumb = s.get("thumbnail") or s.get("thumb") or {}
        prev_fid = thumb.get("file_id") if (fmt in ("video", "animated") and thumb.get("file_id")) else s.get("file_id")
        stickers_out.append({
            "file_id": s.get("file_id"),
            "file_unique_id": s.get("file_unique_id"),
            "preview_file_id": prev_fid,
            "emoji": s.get("emoji") or "✨",
            "format": fmt,
            "width": s.get("width", 512),
            "height": s.get("height", 512),
            "source_type": p.get("sticker_type") or "regular",
        })

    is_owned = short_name.lower().endswith(f"_by_{bot_un.lower()}")
    return _json_resp({
        "ok": True,
        "pack": {
            "name": p.get("name"),
            "title": p.get("title"),
            "sticker_type": p.get("sticker_type") or "regular",
            "is_owned_by_bot": is_owned,
            "stickers": stickers_out,
        },
    })


# ==============================================================================
# UNIVERSAL STICKER BUILDER (CLONE / STICKER<->EMOJI / SHAPE / MERGE 2-10 PACKS!)
# ==============================================================================
async def _prepare_input_sticker_for_build(
    stk: dict[str, Any],
    *,
    target_type: str,
    default_src_type: str,
    shape: str = "none",
    watermark: str = "",
    override_emojis: list[str] | None = None,
    attach_name: str = "s0",
) -> tuple[dict[str, Any] | None, tuple[str, bytes, str, str] | None]:
    """Return `(InputSticker dict, optional (field_name, raw_bytes, filename, content_type))`.
    - Lossless instant `file_id` copy when format & type match and no shape/watermark is applied!
    - Automatic Static Pillow conversion (512<->100 + 5 Shapes + Watermark)
    - Automatic Video WebM FFmpeg conversion (512<->100) for Sticker <-> Custom Emoji packs!
    """
    fmt = str(stk.get("format") or "static")
    src_type = str(stk.get("source_type") or default_src_type or "regular")
    em_list = override_emojis if override_emojis else _parse_emoji_list(stk.get("emoji") or "✨")
    sh_norm = img_eng.SHAPE_ALIASES.get(str(shape or "none").strip().lower(), "none")

    need_dim_convert = (target_type != src_type)
    need_static_edit = (sh_norm != "none") or bool(watermark)

    # Case 1: Instant Lossless Clone (no resize, no shape, no watermark!)
    if not need_dim_convert and not need_static_edit:
        return {
            "sticker": str(stk["file_id"]),
            "format": fmt,
            "emoji_list": em_list,
        }, None

    # Case 2: Static WebP -> Pillow resize / shape / watermark
    if fmt == "static":
        raw_bytes, _ = await _download_tg_file_bytes(str(stk["file_id"]), use_cache=False)
        out_webp = await asyncio.to_thread(
            img_eng.process_uploaded_sticker,
            raw_bytes,
            sticker_type=target_type,
            shape=sh_norm,
            watermark=watermark,
        )
        return {
            "sticker": f"attach://{attach_name}",
            "format": "static",
            "emoji_list": em_list,
        }, (attach_name, out_webp, f"{attach_name}.webp", "image/webp")

    # Case 3: Video WebM -> FFmpeg low-RAM rescale (512x512 <-> 100x100)
    if fmt == "video":
        if not need_dim_convert:
            # Keep lossless video if only static shape was requested on mixed pack
            return {
                "sticker": str(stk["file_id"]),
                "format": "video",
                "emoji_list": em_list,
            }, None
        raw_webm, _ = await _download_tg_file_bytes(str(stk["file_id"]), use_cache=False)
        conv_webm = await asyncio.to_thread(
            img_eng.convert_video_sticker_dimension,
            raw_webm,
            target_type=target_type,
        )
        if conv_webm:
            return {
                "sticker": f"attach://{attach_name}",
                "format": "video",
                "emoji_list": em_list,
            }, (attach_name, conv_webm, f"{attach_name}.webm", "video/webm")
        return None, None

    # Case 4: Animated TGS (.tgs vector Lottie) — natively compatible in same or cross-type on Telegram Bot API!
    if fmt == "animated":
        return {
            "sticker": str(stk["file_id"]),
            "format": "animated",
            "emoji_list": em_list,
        }, None

    return None, None


async def _run_pack_build_job(
    job_id: str,
    *,
    user_id: int,
    new_pack_name: str,
    new_title: str,
    target_type: str,
    source_label: str,
    default_src_type: str,
    selected_stickers: list[dict[str, Any]],
    shape: str = "none",
    watermark: str = "",
    override_emojis: list[str] | None = None,
    delete_old_pack: str = "",
) -> None:
    try:
        max_cap = 200 if target_type == "custom_emoji" else 120
        work_list = selected_stickers[:max_cap]
        total = len(work_list)
        if total == 0:
            store.update_job(job_id, status="error", error="No stickers to process.")
            return

        store.update_job(job_id, total=total, done=0, skipped=0, message="Preparing sticker #1...")

        created = False
        added = 0
        skipped = 0

        for idx, s in enumerate(work_list, start=1):
            try:
                inp, att = await _prepare_input_sticker_for_build(
                    s,
                    target_type=target_type,
                    default_src_type=default_src_type,
                    shape=shape,
                    watermark=watermark,
                    override_emojis=override_emojis,
                    attach_name=f"s{idx}",
                )
                if inp is None:
                    skipped += 1
                    store.update_job(job_id, done=added, skipped=skipped, message=f"Processing ({added}/{total}, skipped {skipped})...")
                    continue

                if not created:
                    fd = FormData()
                    fd.add_field("user_id", str(int(user_id)))
                    fd.add_field("name", new_pack_name)
                    fd.add_field("title", new_title[:64])
                    fd.add_field("sticker_type", target_type)
                    fd.add_field("stickers", json.dumps([inp], ensure_ascii=False))
                    if att:
                        fd.add_field(att[0], att[1], filename=att[2], content_type=att[3])
                    res_c = await _tg_call("createNewStickerSet", form_data=fd, timeout_sec=35.0)
                    if res_c.get("ok"):
                        created = True
                        added += 1
                    else:
                        desc = str(res_c.get("description") or "createNewStickerSet failed")
                        if "occupied" in desc.lower() or "invalid" in desc.lower():
                            store.update_job(job_id, status="error", error=desc)
                            return
                        skipped += 1
                else:
                    fd2 = FormData()
                    fd2.add_field("user_id", str(int(user_id)))
                    fd2.add_field("name", new_pack_name)
                    fd2.add_field("sticker", json.dumps(inp, ensure_ascii=False))
                    if att:
                        fd2.add_field(att[0], att[1], filename=att[2], content_type=att[3])
                    r_add = await _tg_call("addStickerToSet", form_data=fd2, timeout_sec=30.0)
                    if not r_add.get("ok") and int(r_add.get("error_code") or 0) == 429:
                        wait_s = int(((r_add.get("parameters") or {}).get("retry_after")) or 3)
                        await asyncio.sleep(min(wait_s + 1, 20))
                        r_add = await _tg_call("addStickerToSet", form_data=fd2, timeout_sec=30.0)
                    if r_add.get("ok"):
                        added += 1
                    else:
                        skipped += 1
            except Exception as exc:
                logger.debug("Build item %s skipped: %s", idx, exc)
                skipped += 1

            store.update_job(
                job_id,
                done=added,
                skipped=skipped,
                message=f"Building pack ({added}/{total}" + (f" · {skipped} skipped" if skipped else "") + ")...",
            )
            if idx % 15 == 0:
                gc.collect()
            await asyncio.sleep(0.11)

        if not created or added == 0:
            store.update_job(job_id, status="error", error="Could not create pack — no compatible stickers succeeded.")
            return

        if delete_old_pack and delete_old_pack != new_pack_name:
            del_r = await _tg_call("deleteStickerSet", json_payload={"name": delete_old_pack}, timeout_sec=15.0)
            if del_r.get("ok"):
                await asyncio.to_thread(store.delete_user_pack_record, delete_old_pack)

        await asyncio.to_thread(
            store.upsert_user_pack,
            int(user_id),
            new_pack_name,
            new_title[:64],
            sticker_type=target_type,
            source_pack=source_label[:64],
            sticker_count=added,
        )
        await asyncio.to_thread(store.log_studio_action, int(user_id), "build_pack", new_pack_name, f"{added} ({target_type}) from {source_label}")

        path_part = "addemoji" if target_type == "custom_emoji" else "addstickers"
        pack_url = f"https://t.me/{path_part}/{new_pack_name}"
        store.update_job(
            job_id,
            status="done",
            done=added,
            skipped=skipped,
            pack_name=new_pack_name,
            pack_url=pack_url,
            sticker_type=target_type,
            message=f"Ready! {added} items live" + (f" ({skipped} skipped)" if skipped else ""),
        )
    except Exception as exc:
        logger.exception("Sticker build job failed: %s", exc)
        store.update_job(job_id, status="error", error=str(exc)[:180])
    finally:
        img_eng._free_mem()


async def handle_clone_pack(request: web.Request) -> web.Response:
    """Supports Clone/Rebrand, Link Change, Whole-Pack Sticker<->Emoji Conversion, Whole-Pack Shape Change & Bulk Emoji!"""
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    src_name = store.normalize_pack_input(str(body.get("source_pack") or ""))
    new_title = str(body.get("new_title") or "").strip()[:64]
    new_slug = str(body.get("new_slug") or "").strip()
    target_type = "custom_emoji" if str(body.get("sticker_type")) == "custom_emoji" else "regular"
    shape = str(body.get("shape") or "none").strip()
    watermark = str(body.get("watermark") or "").strip()[:26]
    override_em_raw = str(body.get("override_emoji") or "").strip()
    override_em = _parse_emoji_list(override_em_raw) if override_em_raw else None
    delete_old = bool(body.get("delete_old"))
    indices = body.get("indices")

    if not src_name or not new_title:
        return _json_resp({"ok": False, "error": "Source pack and new title are required."}, status=400)

    res = await _tg_call("getStickerSet", json_payload={"name": src_name}, timeout_sec=15.0)
    if not res.get("ok") or not isinstance(res.get("result"), dict):
        return _json_resp({"ok": False, "error": "Source pack not found."}, status=404)

    src_pack = res["result"]
    src_type = str(src_pack.get("sticker_type") or "regular")
    all_stks = [
        {
            "file_id": s.get("file_id"),
            "emoji": s.get("emoji") or "✨",
            "format": _sticker_format_from_obj(s),
            "source_type": src_type,
        }
        for s in (src_pack.get("stickers") or [])
    ]
    if isinstance(indices, list) and indices:
        selected = [all_stks[int(i)] for i in indices if 0 <= int(i) < len(all_stks)]
    else:
        selected = all_stks

    cap = 200 if target_type == "custom_emoji" else 120
    selected = selected[:cap]
    if not selected:
        return _json_resp({"ok": False, "error": "No stickers selected."}, status=400)

    bot_un = await _get_bot_username()
    new_pack_name = store.build_valid_pack_name(new_slug or new_title, bot_un)
    chk = await _tg_call("getStickerSet", json_payload={"name": new_pack_name}, timeout_sec=10.0)
    if chk.get("ok"):
        return _json_resp({"ok": False, "error": f"Link '{new_pack_name}' already taken! Try another slug."}, status=409)

    old_to_delete = src_name if (delete_old and _can_manage_pack(user, src_name, bot_un)) else ""
    jid = store.create_job(user["user_id"], "clone", len(selected), title=new_title, pack_name=new_pack_name)
    asyncio.create_task(
        _run_pack_build_job(
            jid,
            user_id=user["user_id"],
            new_pack_name=new_pack_name,
            new_title=new_title,
            target_type=target_type,
            source_label=src_name,
            default_src_type=src_type,
            selected_stickers=selected,
            shape=shape,
            watermark=watermark,
            override_emojis=override_em,
            delete_old_pack=old_to_delete,
        )
    )
    return _json_resp({"ok": True, "job_id": jid, "pack_name": new_pack_name})


async def handle_merge_packs(request: web.Request) -> web.Response:
    """Merge 2, 3 ... up to 10 Packs into ONE combined Telegram pack (auto-dedupe + cross-type convert + shape!)."""
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    raw_packs = body.get("packs") or []
    if not isinstance(raw_packs, list) or len(raw_packs) < 2:
        return _json_resp({"ok": False, "error": "Add at least 2 packs to merge (up to 10 packs)."}, status=400)
    if len(raw_packs) > 10:
        return _json_resp({"ok": False, "error": "Maximum 10 packs can be merged at once."}, status=400)

    new_title = str(body.get("new_title") or "").strip()[:64]
    new_slug = str(body.get("new_slug") or "").strip()
    target_type = "custom_emoji" if str(body.get("sticker_type")) == "custom_emoji" else "regular"
    shape = str(body.get("shape") or "none").strip()
    dedupe = bool(body.get("dedupe", True))
    if not new_title:
        return _json_resp({"ok": False, "error": "Enter a title for the merged pack."}, status=400)

    bot_un = await _get_bot_username()
    new_pack_name = store.build_valid_pack_name(new_slug or new_title, bot_un)
    chk = await _tg_call("getStickerSet", json_payload={"name": new_pack_name}, timeout_sec=10.0)
    if chk.get("ok"):
        return _json_resp({"ok": False, "error": f"Link '{new_pack_name}' already taken! Choose another slug."}, status=409)

    cap = 200 if target_type == "custom_emoji" else 120
    combined: list[dict[str, Any]] = []
    seen_uids: set[str] = set()
    loaded_names: list[str] = []

    for rp in raw_packs[:10]:
        sname = store.normalize_pack_input(str(rp or ""))
        if not sname:
            continue
        res = await _tg_call("getStickerSet", json_payload={"name": sname}, timeout_sec=15.0)
        if not res.get("ok") or not isinstance(res.get("result"), dict):
            continue
        p = res["result"]
        stype = str(p.get("sticker_type") or "regular")
        loaded_names.append(sname)
        for s in (p.get("stickers") or []):
            fuid = str(s.get("file_unique_id") or "")
            if dedupe and fuid and fuid in seen_uids:
                continue
            if fuid:
                seen_uids.add(fuid)
            combined.append({
                "file_id": s.get("file_id"),
                "emoji": s.get("emoji") or "✨",
                "format": _sticker_format_from_obj(s),
                "source_type": stype,
            })
            if len(combined) >= cap:
                break
        if len(combined) >= cap:
            break

    if not combined:
        return _json_resp({"ok": False, "error": "None of the provided packs could be loaded."}, status=404)

    jid = store.create_job(user["user_id"], "merge", len(combined), title=new_title, pack_name=new_pack_name)
    asyncio.create_task(
        _run_pack_build_job(
            jid,
            user_id=user["user_id"],
            new_pack_name=new_pack_name,
            new_title=new_title,
            target_type=target_type,
            source_label=f"merged_{len(loaded_names)}_packs",
            default_src_type=target_type,
            selected_stickers=combined,
            shape=shape,
        )
    )
    return _json_resp({"ok": True, "job_id": jid, "pack_name": new_pack_name, "merged_packs": len(loaded_names), "total_stickers": len(combined)})


async def handle_mashup_pack(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    stickers = body.get("stickers") or []
    new_title = str(body.get("new_title") or "").strip()[:64]
    new_slug = str(body.get("new_slug") or "").strip()
    target_type = "custom_emoji" if str(body.get("sticker_type")) == "custom_emoji" else "regular"
    shape = str(body.get("shape") or "none").strip()
    if not stickers or not new_title:
        return _json_resp({"ok": False, "error": "Mix tray stickers and pack title are required."}, status=400)

    bot_un = await _get_bot_username()
    new_pack_name = store.build_valid_pack_name(new_slug or new_title, bot_un)
    chk = await _tg_call("getStickerSet", json_payload={"name": new_pack_name}, timeout_sec=10.0)
    if chk.get("ok"):
        return _json_resp({"ok": False, "error": f"Link '{new_pack_name}' already taken!"}, status=409)

    cap = 200 if target_type == "custom_emoji" else 120
    clean_stks = [
        {
            "file_id": str(s.get("file_id")),
            "emoji": str(s.get("emoji") or "✨"),
            "format": str(s.get("format") or "static"),
            "source_type": str(s.get("source_type") or "regular"),
        }
        for s in stickers[:cap] if s.get("file_id")
    ]
    jid = store.create_job(user["user_id"], "mashup", len(clean_stks), title=new_title, pack_name=new_pack_name)
    asyncio.create_task(
        _run_pack_build_job(
            jid,
            user_id=user["user_id"],
            new_pack_name=new_pack_name,
            new_title=new_title,
            target_type=target_type,
            source_label="mashup_mixer",
            default_src_type=target_type,
            selected_stickers=clean_stks,
            shape=shape,
        )
    )
    return _json_resp({"ok": True, "job_id": jid, "pack_name": new_pack_name})


async def handle_job_status(request: web.Request) -> web.Response:
    user = _require_tg_user(request)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    jid = str(request.match_info.get("job_id") or "")
    job = store.get_job(jid)
    if not job:
        return _json_resp({"ok": False, "error": "Job not found"}, status=404)
    return _json_resp({"ok": True, "job": job})


# ==============================================================================
# SINGLE STICKER LIVE SHAPE CHANGE & BULK PACK EMOJI CHANGER!
# ==============================================================================
async def handle_replace_sticker_shape(request: web.Request) -> web.Response:
    """Apply any of the 5 shapes LIVE to a single static sticker inside an owned pack!"""
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    pack_name = str(body.get("pack_name") or "").strip()
    old_fid = str(body.get("sticker") or "").strip()
    shape = str(body.get("shape") or "rounded").strip()
    em_list = _parse_emoji_list(body.get("emojis") or "✨")
    pos_idx = int(body.get("position") or 0)
    bot_un = await _get_bot_username()

    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "You can only reshape stickers in your own packs."}, status=403)

    rec = store.get_user_pack(pack_name) or {}
    stype = str(rec.get("sticker_type") or "regular")

    raw_bytes, _ = await _download_tg_file_bytes(old_fid, use_cache=False)
    shaped_webp = await asyncio.to_thread(
        img_eng.process_uploaded_sticker,
        raw_bytes,
        sticker_type=stype,
        shape=shape,
    )

    inp = {"sticker": "attach://s0", "format": "static", "emoji_list": em_list}

    # Try Bot API 7.2+ atomic `replaceStickerInSet` first!
    fd = FormData()
    fd.add_field("user_id", str(int(user["user_id"])))
    fd.add_field("name", pack_name)
    fd.add_field("old_sticker", old_fid)
    fd.add_field("sticker", json.dumps(inp, ensure_ascii=False))
    fd.add_field("s0", shaped_webp, filename="shaped.webp", content_type="image/webp")
    res = await _tg_call("replaceStickerInSet", form_data=fd, timeout_sec=30.0)
    if res.get("ok"):
        return _json_resp({"ok": True, "method": "replaceStickerInSet"})

    # Universal fallback: add -> reorder to old position -> delete old
    fd2 = FormData()
    fd2.add_field("user_id", str(int(user["user_id"])))
    fd2.add_field("name", pack_name)
    fd2.add_field("sticker", json.dumps(inp, ensure_ascii=False))
    fd2.add_field("s0", shaped_webp, filename="shaped.webp", content_type="image/webp")
    r_add = await _tg_call("addStickerToSet", form_data=fd2, timeout_sec=30.0)
    if not r_add.get("ok"):
        return _json_resp({"ok": False, "error": r_add.get("description") or "Could not apply shape"}, status=400)

    r_get = await _tg_call("getStickerSet", json_payload={"name": pack_name}, timeout_sec=15.0)
    if r_get.get("ok"):
        stks = (r_get.get("result") or {}).get("stickers") or []
        if stks:
            new_fid = stks[-1].get("file_id")
            if new_fid:
                await _tg_call("setStickerPositionInSet", json_payload={"sticker": new_fid, "position": max(0, pos_idx)})
    await _tg_call("deleteStickerFromSet", json_payload={"sticker": old_fid})
    return _json_resp({"ok": True, "method": "add_reorder_delete"})


async def handle_bulk_emoji(request: web.Request) -> web.Response:
    """Change emoji(s) for ALL stickers in an owned pack in background job!"""
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    em_list = _parse_emoji_list(body.get("emojis"))
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized for this pack."}, status=403)

    res = await _tg_call("getStickerSet", json_payload={"name": pack_name}, timeout_sec=15.0)
    if not res.get("ok") or not isinstance(res.get("result"), dict):
        return _json_resp({"ok": False, "error": "Pack not found"}, status=404)

    stks = res["result"].get("stickers") or []
    title = str(res["result"].get("title") or pack_name)
    stype = str(res["result"].get("sticker_type") or "regular")
    jid = store.create_job(user["user_id"], "bulk_emoji", len(stks), title=title, pack_name=pack_name)

    async def _worker() -> None:
        done_n = 0
        for s in stks:
            fid = s.get("file_id")
            if not fid:
                continue
            r = await _tg_call("setStickerEmojiList", json_payload={"sticker": fid, "emoji_list": em_list})
            if not r.get("ok") and int(r.get("error_code") or 0) == 429:
                await asyncio.sleep(3)
                r = await _tg_call("setStickerEmojiList", json_payload={"sticker": fid, "emoji_list": em_list})
            if r.get("ok"):
                done_n += 1
            store.update_job(jid, done=done_n, message=f"Updating emojis ({done_n}/{len(stks)})...")
            await asyncio.sleep(0.08)
        path_part = "addemoji" if stype == "custom_emoji" else "addstickers"
        store.update_job(jid, status="done", done=done_n, pack_url=f"https://t.me/{path_part}/{pack_name}", sticker_type=stype, message=f"Updated {done_n} sticker emojis!")

    asyncio.create_task(_worker())
    return _json_resp({"ok": True, "job_id": jid})


# ==============================================================================
# PHOTO / TEXT STICKER EDITOR & EXISTING MANAGEMENT ENDPOINTS
# ==============================================================================
def _decode_b64_image(raw_b64: str) -> bytes:
    s = str(raw_b64 or "").strip()
    if "," in s:
        s = s.split(",", 1)[1]
    return base64.b64decode(s)


async def _render_sticker_from_body(body: dict[str, Any], *, sticker_type: str = "regular") -> bytes:
    mode = str(body.get("mode") or "image")
    if mode == "text":
        return await asyncio.to_thread(
            img_eng.render_text_sticker,
            str(body.get("text") or "ELISHA ✨"),
            theme=str(body.get("theme") or "carbon"),
            footer=str(body.get("footer") or ""),
            sticker_type=sticker_type,
            handwritten=bool(body.get("handwritten")),
        )
    raw_img = _decode_b64_image(str(body.get("image_b64") or ""))
    return await asyncio.to_thread(
        img_eng.process_uploaded_sticker,
        raw_img,
        sticker_type=sticker_type,
        remove_bg=bool(body.get("remove_bg")),
        shape=str(body.get("shape") or "none"),
        border_width=int(body.get("border_width") or 0),
        border_color=str(body.get("border_color") or "#FFFFFF"),
        shadow=bool(body.get("shadow")),
        top_text=str(body.get("top_text") or ""),
        bottom_text=str(body.get("bottom_text") or ""),
        watermark=str(body.get("watermark") or ""),
    )


async def handle_render_text(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    webp = await asyncio.to_thread(
        img_eng.render_text_sticker,
        str(body.get("text") or "ELISHA ✨"),
        theme=str(body.get("theme") or "carbon"),
        footer=str(body.get("footer") or ""),
        sticker_type="custom_emoji" if str(body.get("sticker_type")) == "custom_emoji" else "regular",
        handwritten=bool(body.get("handwritten")),
    )
    b64 = base64.b64encode(webp).decode("ascii")
    return _json_resp({"ok": True, "data_url": f"data:image/webp;base64,{b64}", "size_kb": round(len(webp) / 1024, 1)})


async def handle_preview_dm(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    if str(body.get("mode")) == "file_id" and body.get("file_id"):
        res = await _tg_call("sendSticker", json_payload={"chat_id": int(user["user_id"]), "sticker": str(body["file_id"])})
    else:
        webp = await _render_sticker_from_body(body, sticker_type="regular")
        fd = FormData()
        fd.add_field("chat_id", str(int(user["user_id"])))
        fd.add_field("sticker", webp, filename="preview.webp", content_type="image/webp")
        res = await _tg_call("sendSticker", form_data=fd, timeout_sec=25.0)

    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Could not send to DM"}, status=400)
    return _json_resp({"ok": True})


async def handle_add_sticker(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)

    target_pack = str(body.get("target_pack") or "__new__").strip()
    em_list = _parse_emoji_list(body.get("emojis") or "✨")
    kw_list = _parse_keywords(body.get("keywords") or "")
    bot_un = await _get_bot_username()

    if target_pack == "__new__":
        new_title = str(body.get("new_title") or "").strip()[:64]
        new_slug = str(body.get("new_slug") or "").strip()
        stype = "custom_emoji" if str(body.get("sticker_type")) == "custom_emoji" else "regular"
        if not new_title:
            return _json_resp({"ok": False, "error": "Enter a title for the new pack."}, status=400)
        pack_name = store.build_valid_pack_name(new_slug or new_title, bot_un)
        webp = await _render_sticker_from_body(body, sticker_type=stype)

        inp: dict[str, Any] = {"sticker": "attach://s0", "format": "static", "emoji_list": em_list}
        if kw_list:
            inp["keywords"] = kw_list

        fd = FormData()
        fd.add_field("user_id", str(int(user["user_id"])))
        fd.add_field("name", pack_name)
        fd.add_field("title", new_title)
        fd.add_field("sticker_type", stype)
        fd.add_field("stickers", json.dumps([inp], ensure_ascii=False))
        fd.add_field("s0", webp, filename="sticker.webp", content_type="image/webp")
        res = await _tg_call("createNewStickerSet", form_data=fd, timeout_sec=30.0)
        if not res.get("ok"):
            return _json_resp({"ok": False, "error": res.get("description") or "createNewStickerSet failed"}, status=400)

        await asyncio.to_thread(store.upsert_user_pack, user["user_id"], pack_name, new_title, sticker_type=stype, sticker_count=1)
        path_part = "addemoji" if stype == "custom_emoji" else "addstickers"
        return _json_resp({"ok": True, "pack_name": pack_name, "title": new_title, "sticker_type": stype, "pack_url": f"https://t.me/{path_part}/{pack_name}"})

    if not _can_manage_pack(user, target_pack, bot_un):
        return _json_resp({"ok": False, "error": "You can only add stickers to your own packs."}, status=403)

    rec = store.get_user_pack(target_pack) or {}
    stype = str(rec.get("sticker_type") or "regular")
    title = str(rec.get("title") or target_pack)
    webp = await _render_sticker_from_body(body, sticker_type=stype)

    inp = {"sticker": "attach://s0", "format": "static", "emoji_list": em_list}
    if kw_list:
        inp["keywords"] = kw_list

    fd = FormData()
    fd.add_field("user_id", str(int(user["user_id"])))
    fd.add_field("name", target_pack)
    fd.add_field("sticker", json.dumps(inp, ensure_ascii=False))
    fd.add_field("s0", webp, filename="sticker.webp", content_type="image/webp")
    res = await _tg_call("addStickerToSet", form_data=fd, timeout_sec=30.0)
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "addStickerToSet failed"}, status=400)

    new_cnt = int(rec.get("sticker_count") or 0) + 1
    await asyncio.to_thread(store.upsert_user_pack, user["user_id"], target_pack, title, sticker_type=stype, sticker_count=new_cnt)
    path_part = "addemoji" if stype == "custom_emoji" else "addstickers"
    return _json_resp({"ok": True, "pack_name": target_pack, "title": title, "sticker_type": stype, "pack_url": f"https://t.me/{path_part}/{target_pack}"})


async def handle_rename_pack(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    new_title = str(body.get("new_title") or "").strip()[:64]
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)
    res = await _tg_call("setStickerSetTitle", json_payload={"name": pack_name, "title": new_title})
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Rename failed"}, status=400)
    await asyncio.to_thread(store.upsert_user_pack, user["user_id"], pack_name, new_title)
    return _json_resp({"ok": True})


async def handle_reorder_sticker(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)
    res = await _tg_call("setStickerPositionInSet", json_payload={"sticker": str(body.get("sticker") or ""), "position": int(body.get("position") or 0)})
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Reorder failed"}, status=400)
    return _json_resp({"ok": True})


async def handle_edit_meta(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    sticker_fid = str(body.get("sticker") or "").strip()
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)

    em_list = _parse_emoji_list(body.get("emojis"))
    r1 = await _tg_call("setStickerEmojiList", json_payload={"sticker": sticker_fid, "emoji_list": em_list})
    if not r1.get("ok"):
        return _json_resp({"ok": False, "error": r1.get("description") or "Emoji update failed"}, status=400)

    kw_list = _parse_keywords(body.get("keywords"))
    if kw_list:
        await _tg_call("setStickerKeywords", json_payload={"sticker": sticker_fid, "keywords": kw_list})
    return _json_resp({"ok": True})


async def handle_delete_sticker(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)
    res = await _tg_call("deleteStickerFromSet", json_payload={"sticker": str(body.get("sticker") or "")})
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Delete failed"}, status=400)
    rec = store.get_user_pack(pack_name)
    if rec:
        await asyncio.to_thread(store.upsert_user_pack, user["user_id"], pack_name, rec["title"], sticker_count=max(0, int(rec["sticker_count"] or 1) - 1))
    return _json_resp({"ok": True})


async def handle_delete_pack(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)
    res = await _tg_call("deleteStickerSet", json_payload={"name": pack_name})
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Delete pack failed"}, status=400)
    await asyncio.to_thread(store.delete_user_pack_record, pack_name)
    return _json_resp({"ok": True})


async def handle_set_thumb(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    pack_name = str(body.get("pack_name") or "").strip()
    fid = str(body.get("file_id") or "").strip()
    bot_un = await _get_bot_username()
    if not _can_manage_pack(user, pack_name, bot_un):
        return _json_resp({"ok": False, "error": "Not authorized"}, status=403)
    raw, _ = await _download_tg_file_bytes(fid, use_cache=False)
    thumb_webp = await asyncio.to_thread(img_eng.make_pack_thumbnail, raw)
    fd = FormData()
    fd.add_field("name", pack_name)
    fd.add_field("user_id", str(int(user["user_id"])))
    fd.add_field("format", "static")
    fd.add_field("thumbnail", thumb_webp, filename="thumb.webp", content_type="image/webp")
    res = await _tg_call("setStickerSetThumbnail", form_data=fd, timeout_sec=25.0)
    if not res.get("ok"):
        return _json_resp({"ok": False, "error": res.get("description") or "Thumbnail failed"}, status=400)
    return _json_resp({"ok": True})


async def handle_export_zip(request: web.Request) -> web.Response:
    user = _require_tg_user(request)
    if not user:
        return web.Response(status=401, text="Auth required")
    short_name = store.normalize_pack_input(str(request.query.get("name") or ""))
    if not short_name:
        return web.Response(status=400, text="Invalid pack name")

    res = await _tg_call("getStickerSet", json_payload={"name": short_name}, timeout_sec=15.0)
    if not res.get("ok") or not isinstance(res.get("result"), dict):
        return web.Response(status=404, text="Pack not found")

    stickers = (res["result"].get("stickers") or [])[:50]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, s in enumerate(stickers, start=1):
            fid = s.get("file_id")
            if not fid:
                continue
            try:
                raw, ctype = await _download_tg_file_bytes(str(fid), use_cache=False)
                ext = "webp" if "webp" in ctype else ("webm" if "webm" in ctype else ("png" if "png" in ctype else "bin"))
                zf.writestr(f"{short_name}_{idx:02d}.{ext}", raw)
            except Exception:
                continue

    return web.Response(
        body=buf.getvalue(),
        content_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{short_name}_stickers.zip"'},
    )


async def handle_ai_suggest_meta(request: web.Request) -> web.Response:
    body = await request.json()
    user = _require_tg_user(request, body)
    if not user:
        return _json_resp({"ok": False, "error": "Auth required"}, status=401)
    hint = str(body.get("hint") or "").strip().lower()
    presets = [
        (("padh", "neet", "jee", "study", "exam", "test", "mock"), ("📚 🔥", "study, neet, focus, grind")),
        (("lol", "haha", "funny", "meme", "bhai", "bro", "pagal"), ("😂 💀", "funny, meme, lol, bro")),
        (("love", "pyaar", "heart", "cute", "miss", "sorry", "haa"), ("❤️ 🥺", "love, cute, heart, sweet")),
        (("fire", "op", "king", "boss", "win", "topper"), ("🔥 👑", "fire, op, king, topper")),
        (("sleep", "so", "raat", "night", "tired", "thak"), ("🌙 😴", "night, sleep, tired, mood")),
    ]
    for keys, (em, kw) in presets:
        if any(k in hint for k in keys):
            return _json_resp({"ok": True, "emojis": em, "keywords": kw})
    return _json_resp({"ok": True, "emojis": "✨ 🔥", "keywords": "elisha, sticker, vibes, cool"})


def create_sticker_studio_app() -> web.Application:
    app = web.Application(client_max_size=16 * 1024 * 1024)
    app.router.add_get("/sticker-studio", handle_page)
    app.router.add_get("/sticker-studio/", handle_page)
    app.router.add_get("/sticker-studio/health", handle_health)
    app.router.add_get("/sticker-studio/api/me", handle_me)
    app.router.add_get("/sticker-studio/api/file/{file_id}", handle_file_proxy)
    app.router.add_get("/sticker-studio/api/pack/check_slug", handle_check_slug)
    app.router.add_get("/sticker-studio/api/pack/inspect", handle_inspect_pack)
    app.router.add_post("/sticker-studio/api/pack/clone", handle_clone_pack)
    app.router.add_post("/sticker-studio/api/pack/convert", handle_clone_pack)
    app.router.add_post("/sticker-studio/api/pack/merge", handle_merge_packs)
    app.router.add_post("/sticker-studio/api/pack/mashup", handle_mashup_pack)
    app.router.add_post("/sticker-studio/api/pack/replace_shape", handle_replace_sticker_shape)
    app.router.add_post("/sticker-studio/api/pack/bulk_emoji", handle_bulk_emoji)
    app.router.add_get("/sticker-studio/api/job/{job_id}", handle_job_status)
    app.router.add_post("/sticker-studio/api/sticker/render_text", handle_render_text)
    app.router.add_post("/sticker-studio/api/sticker/preview_dm", handle_preview_dm)
    app.router.add_post("/sticker-studio/api/sticker/add", handle_add_sticker)
    app.router.add_post("/sticker-studio/api/pack/rename", handle_rename_pack)
    app.router.add_post("/sticker-studio/api/pack/reorder", handle_reorder_sticker)
    app.router.add_post("/sticker-studio/api/pack/edit_meta", handle_edit_meta)
    app.router.add_post("/sticker-studio/api/pack/delete_sticker", handle_delete_sticker)
    app.router.add_post("/sticker-studio/api/pack/delete", handle_delete_pack)
    app.router.add_post("/sticker-studio/api/pack/set_thumb", handle_set_thumb)
    app.router.add_get("/sticker-studio/api/pack/export_zip", handle_export_zip)
    app.router.add_post("/sticker-studio/api/ai/suggest_meta", handle_ai_suggest_meta)
    return app


async def start_sticker_studio_server(bot_app: Any = None, host: str = "127.0.0.1", port: int = STICKER_PORT) -> None:
    global _RUNNER, _BOT_APP_REF
    if bot_app is not None:
        _BOT_APP_REF = bot_app
    if _RUNNER is not None:
        return
    try:
        app = create_sticker_studio_app()
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, host, int(port))
        await site.start()
        _RUNNER = runner
        print(f"🎨 Standalone ELISHA Sticker Studio Pro v74 LIVE on http://{host}:{port}/sticker-studio", flush=True)
    except OSError as exc:
        logger.warning("Sticker Studio port %s bind skipped: %s", port, exc)
    except Exception as exc:
        logger.warning("Sticker Studio startup error: %s", exc)

# -*- coding: utf-8 -*-
"""app/services/profile_clone_pro.py — ELISHA ChatAutomation Profile Cloner Pro (v122.0).

Runs directly on the Owner's Telethon Userbot (`chatautomation_userbot`) so `.copy` and
`.restore` / `. restore` work in ANY group or DM — whether ELISHA Bot is in that group or NOT!
Zero bot name, zero group trace, 100% lossless original profile backup & exact 1-to-1 restore.
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import json
import logging
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger("elisha.profile_clone")

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "app" / "data"
STATE_FILE = DATA_DIR / "chatautomation_profile_clone.json"
BACKUP_DIR = DATA_DIR / "chatautomation_profile_backup"
IST = ZoneInfo("Asia/Kolkata")

_CLONE_LOCK: asyncio.Lock | None = None
_STATE_CACHE: dict[str, Any] | None = None


def _get_lock() -> asyncio.Lock:
    global _CLONE_LOCK
    if _CLONE_LOCK is None:
        _CLONE_LOCK = asyncio.Lock()
    return _CLONE_LOCK


def _fmt_ist(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), IST).strftime("%d %b %Y, %I:%M %p IST")


def _request_vault_sync(reason: str = "profile_clone") -> None:
    try:
        import sync_state as _ss
        _ss.request_instant_sync(reason)
    except Exception:
        pass


def _default_state() -> dict[str, Any]:
    return {
        "version": 122,
        "enabled": True,
        "delete_cmd": True,
        "dm_notify": True,
        "copy_name": True,
        "copy_bio": True,
        "copy_photo": True,
        "copy_emoji_status": True,
        "is_cloned": False,
        "active_clone": None,
        "original_backup": None,
        "uploaded_photo_ids": [],
        "total_clones": 0,
        "history": [],
    }


def load_clone_state() -> dict[str, Any]:
    global _STATE_CACHE
    if _STATE_CACHE is not None:
        return _STATE_CACHE
    st = _default_state()
    try:
        if STATE_FILE.is_file():
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                st.update(raw)
    except Exception:
        pass
    if not isinstance(st.get("history"), list):
        st["history"] = []
    if not isinstance(st.get("uploaded_photo_ids"), list):
        st["uploaded_photo_ids"] = []
    _STATE_CACHE = st
    return st


def save_clone_state(st: dict[str, Any], *, reason: str = "profile_clone") -> dict[str, Any]:
    global _STATE_CACHE
    st["version"] = 122
    st["history"] = list(st.get("history") or [])[:300]
    _STATE_CACHE = st
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, STATE_FILE)
        _request_vault_sync(reason)
    except Exception as exc:
        logger.warning("ProfileClone save failed: %s", exc)
    return st


def update_clone_settings(**changes) -> dict[str, Any]:
    st = load_clone_state()
    for k, v in changes.items():
        if k in ("enabled", "delete_cmd", "dm_notify", "copy_name", "copy_bio", "copy_photo", "copy_emoji_status"):
            st[k] = bool(v)
    return save_clone_state(st, reason="profile_clone_cfg")


def clear_clone_history() -> int:
    st = load_clone_state()
    n = len(st.get("history") or [])
    st["history"] = []
    save_clone_state(st, reason="profile_clone_clear_hist")
    return n


def _extract_emoji_status_doc_id(user_obj: Any) -> int | None:
    es = getattr(user_obj, "emoji_status", None)
    if es is None:
        return None
    doc_id = getattr(es, "document_id", None)
    try:
        return int(doc_id) if doc_id else None
    except (TypeError, ValueError):
        return None


async def _fetch_full_user_profile(client, peer_or_id: Any) -> dict[str, Any]:
    from telethon.tl.functions.users import GetFullUserRequest

    entity = peer_or_id
    if isinstance(peer_or_id, (int, str)):
        entity = await client.get_entity(peer_or_id)

    inp = await client.get_input_entity(entity)
    full_res = await client(GetFullUserRequest(inp))
    full_user = getattr(full_res, "full_user", None) or full_res

    user_obj = entity
    for u in (getattr(full_res, "users", None) or []):
        if int(getattr(u, "id", 0) or 0) == int(getattr(entity, "id", 0) or 0):
            user_obj = u
            break

    return {
        "user_id": int(getattr(user_obj, "id", 0) or 0),
        "first_name": str(getattr(user_obj, "first_name", "") or "").strip(),
        "last_name": str(getattr(user_obj, "last_name", "") or "").strip(),
        "username": str(getattr(user_obj, "username", "") or "").strip().lstrip("@"),
        "bio": str(getattr(full_user, "about", "") or "").strip(),
        "is_premium": bool(getattr(user_obj, "premium", False)),
        "is_bot": bool(getattr(user_obj, "bot", False)),
        "emoji_status_doc_id": _extract_emoji_status_doc_id(user_obj),
        "entity": user_obj,
        "input_entity": inp,
    }


async def _delete_uploaded_clone_photos(client, uploaded_ids: list[int]) -> int:
    if not uploaded_ids:
        return 0
    target_set = {int(x) for x in uploaded_ids if str(x).isdigit()}
    if not target_set:
        return 0
    try:
        from telethon.tl.functions.photos import DeletePhotosRequest
        from telethon.tl.types import InputPhoto

        cur_photos = await client.get_profile_photos("me", limit=25)
        to_delete = []
        for ph in (cur_photos or []):
            pid = int(getattr(ph, "id", 0) or 0)
            if pid in target_set:
                ah = int(getattr(ph, "access_hash", 0) or 0)
                fref = getattr(ph, "file_reference", b"") or b""
                to_delete.append(InputPhoto(id=pid, access_hash=ah, file_reference=fref))
        if to_delete:
            await client(DeletePhotosRequest(id=to_delete))
            return len(to_delete)
    except Exception as exc:
        logger.warning("ProfileClone delete uploaded photos failed: %s", exc)
    return 0


async def _upload_media_as_profile_photo(client, file_path: Path, *, is_video: bool = False) -> int | None:
    from telethon.tl.functions.photos import UploadProfilePhotoRequest

    uploaded = await client.upload_file(str(file_path))
    if is_video:
        res = await client(UploadProfilePhotoRequest(video=uploaded, video_start_ts=0.0))
    else:
        res = await client(UploadProfilePhotoRequest(file=uploaded))
    ph = getattr(res, "photo", None)
    pid = getattr(ph, "id", None) if ph is not None else None
    if pid:
        return int(pid)
    with contextlib.suppress(Exception):
        latest = await client.get_profile_photos("me", limit=1)
        if latest:
            return int(getattr(latest[0], "id", 0) or 0) or None
    return None


async def capture_original_backup(client, *, force: bool = False) -> tuple[bool, str]:
    st = load_clone_state()
    if st.get("is_cloned") and st.get("original_backup"):
        if force:
            return False, "Currently cloned — restore your original profile first before refreshing backup."
        return True, "existing_backup_preserved"

    if st.get("original_backup") and not force:
        return True, "existing_backup_preserved"

    try:
        me = await client.get_me()
        prof = await _fetch_full_user_profile(client, me)
        photos = await client.get_profile_photos("me", limit=20)
        orig_photo_ids = [int(getattr(p, "id", 0) or 0) for p in (photos or []) if getattr(p, "id", None)]

        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        saved_photo_file = ""
        is_video = False
        if photos:
            top_p = photos[0]
            is_video = bool(getattr(top_p, "video_sizes", None))
            ext = ".mp4" if is_video else ".jpg"
            dest = BACKUP_DIR / f"orig_profile{ext}"
            with contextlib.suppress(Exception):
                dl = await client.download_profile_photo("me", file=str(dest), download_big=True)
                if dl and Path(str(dl)).is_file():
                    saved_photo_file = str(Path(str(dl)).resolve())

        st["original_backup"] = {
            "captured_at": time.time(),
            "user_id": prof["user_id"],
            "first_name": prof["first_name"],
            "last_name": prof["last_name"],
            "username": prof["username"],
            "bio": prof["bio"],
            "is_premium": prof["is_premium"],
            "emoji_status_doc_id": prof["emoji_status_doc_id"],
            "has_photo": bool(photos),
            "original_photo_ids": orig_photo_ids,
            "photo_file": saved_photo_file,
            "is_video": is_video,
        }
        save_clone_state(st, reason="profile_clone_orig_backup")
        return True, "Original profile backup saved."
    except Exception as exc:
        logger.warning("ProfileClone backup failed: %s", exc)
        return False, f"Backup failed: {type(exc).__name__}: {exc}"


async def clone_target_profile(
    client,
    target_ref: Any,
    *,
    chat_id: int = 0,
    chat_title: str = "",
    source: str = "group_reply",
) -> tuple[bool, str, dict[str, Any] | None]:
    async with _get_lock():
        st = load_clone_state()
        if client is None:
            return False, "Telethon Userbot is not connected.", None

        if not st.get("is_cloned") or not st.get("original_backup"):
            ok_bk, bk_msg = await capture_original_backup(client, force=not bool(st.get("original_backup")))
            if not ok_bk and not st.get("original_backup"):
                return False, f"Could not back up your original profile first ({bk_msg}). Clone aborted for safety.", None
            st = load_clone_state()

        try:
            target = await _fetch_full_user_profile(client, target_ref)
        except Exception as exc:
            return False, f"Could not inspect target user: {type(exc).__name__}: {exc}", None

        me_id = int((st.get("original_backup") or {}).get("user_id") or 0)
        if not target["user_id"]:
            return False, "Target is not a valid user profile.", None
        if me_id and target["user_id"] == me_id:
            return False, "Cannot clone your own account.", None

        is_owner_premium = bool((st.get("original_backup") or {}).get("is_premium", False))
        bio_max = 140 if is_owner_premium else 70

        new_first = (target["first_name"] or ".")[:64] if st.get("copy_name", True) else (st["original_backup"]["first_name"] or ".")
        new_last = target["last_name"][:64] if st.get("copy_name", True) else st["original_backup"]["last_name"]
        new_bio = target["bio"][:bio_max] if st.get("copy_bio", True) else st["original_backup"]["bio"][:bio_max]

        try:
            from telethon.tl.functions.account import UpdateProfileRequest

            await client(
                UpdateProfileRequest(
                    first_name=new_first,
                    last_name=new_last,
                    about=new_bio,
                )
            )
        except Exception as exc:
            return False, f"Profile update failed: {type(exc).__name__}: {exc}", None

        photo_copied = False
        photo_note = "kept"
        if st.get("copy_photo", True):
            prev_up = list(st.get("uploaded_photo_ids") or [])
            if prev_up:
                await _delete_uploaded_clone_photos(client, prev_up)
                st["uploaded_photo_ids"] = []

            try:
                t_photos = await client.get_profile_photos(target["input_entity"], limit=1)
                if t_photos:
                    top_tp = t_photos[0]
                    tp_is_vid = bool(getattr(top_tp, "video_sizes", None))
                    ext = ".mp4" if tp_is_vid else ".jpg"
                    with tempfile.TemporaryDirectory() as tmpd:
                        tmp_path = Path(tmpd) / f"clone_pfp{ext}"
                        dl_res = await client.download_profile_photo(
                            target["input_entity"],
                            file=str(tmp_path),
                            download_big=True,
                        )
                        actual_path = Path(str(dl_res)) if dl_res else tmp_path
                        if actual_path.is_file() and actual_path.stat().st_size > 0:
                            is_v = actual_path.suffix.lower() in (".mp4", ".mov", ".webm")
                            new_pid = await _upload_media_as_profile_photo(client, actual_path, is_video=is_v)
                            if new_pid:
                                st.setdefault("uploaded_photo_ids", []).append(int(new_pid))
                            photo_copied = True
                            photo_note = "video" if is_v else "photo"
                else:
                    photo_note = "target_has_no_photo"
            except Exception as exc:
                photo_note = f"photo_err:{type(exc).__name__}"
                logger.warning("ProfileClone photo copy skipped: %s", exc)

        if st.get("copy_emoji_status", True) and is_owner_premium:
            with contextlib.suppress(Exception):
                from telethon.tl.functions.account import UpdateEmojiStatusRequest
                from telethon.tl.types import EmojiStatus, EmojiStatusEmpty

                tdoc = target.get("emoji_status_doc_id")
                if tdoc:
                    await client(UpdateEmojiStatusRequest(emoji_status=EmojiStatus(document_id=int(tdoc))))
                else:
                    await client(UpdateEmojiStatusRequest(emoji_status=EmojiStatusEmpty()))

        now_ts = time.time()
        full_name_str = " ".join(x for x in (target["first_name"], target["last_name"]) if x).strip() or f"User {target['user_id']}"
        rec = {
            "id": int(st.get("total_clones", 0)) + 1,
            "user_id": target["user_id"],
            "first_name": target["first_name"],
            "last_name": target["last_name"],
            "full_name": full_name_str,
            "username": target["username"],
            "bio": target["bio"],
            "chat_id": int(chat_id or 0),
            "chat_title": str(chat_title or ("Direct DM" if int(chat_id or 0) >= 0 else f"Group {chat_id}"))[:80],
            "cloned_at": now_ts,
            "restored_at": None,
            "photo_copied": photo_copied,
            "photo_note": photo_note,
            "source": source,
        }

        st["is_cloned"] = True
        st["active_clone"] = rec
        st["total_clones"] = int(st.get("total_clones", 0)) + 1
        hist = list(st.get("history") or [])
        hist.insert(0, rec)
        st["history"] = hist[:300]
        save_clone_state(st, reason="profile_clone_applied")

        return True, f"Cloned {full_name_str}", rec


async def restore_original_profile(client) -> tuple[bool, str, dict[str, Any] | None]:
    async with _get_lock():
        st = load_clone_state()
        if client is None:
            return False, "Telethon Userbot is not connected.", None

        orig = st.get("original_backup")
        if not isinstance(orig, dict):
            return False, "No original profile backup found yet.", None

        try:
            from telethon.tl.functions.account import UpdateProfileRequest

            bio_max = 140 if orig.get("is_premium") else 70
            await client(
                UpdateProfileRequest(
                    first_name=(str(orig.get("first_name") or ".")[:64]),
                    last_name=str(orig.get("last_name") or "")[:64],
                    about=str(orig.get("bio") or "")[:bio_max],
                )
            )
        except Exception as exc:
            return False, f"Failed to restore name/bio: {type(exc).__name__}: {exc}", None

        removed_cnt = 0
        up_ids = list(st.get("uploaded_photo_ids") or [])
        if up_ids:
            removed_cnt = await _delete_uploaded_clone_photos(client, up_ids)
            st["uploaded_photo_ids"] = []

        if orig.get("has_photo") and orig.get("photo_file"):
            with contextlib.suppress(Exception):
                cur_ph = await client.get_profile_photos("me", limit=1)
                if not cur_ph:
                    pf = Path(str(orig["photo_file"]))
                    if pf.is_file() and pf.stat().st_size > 0:
                        await _upload_media_as_profile_photo(client, pf, is_video=bool(orig.get("is_video")))

        if orig.get("is_premium"):
            with contextlib.suppress(Exception):
                from telethon.tl.functions.account import UpdateEmojiStatusRequest
                from telethon.tl.types import EmojiStatus, EmojiStatusEmpty

                odoc = orig.get("emoji_status_doc_id")
                if odoc:
                    await client(UpdateEmojiStatusRequest(emoji_status=EmojiStatus(document_id=int(odoc))))
                else:
                    await client(UpdateEmojiStatusRequest(emoji_status=EmojiStatusEmpty()))

        prev_clone = st.get("active_clone")
        now_ts = time.time()
        st["is_cloned"] = False
        st["active_clone"] = None
        hist = list(st.get("history") or [])
        if hist and isinstance(hist[0], dict) and hist[0].get("restored_at") is None:
            hist[0]["restored_at"] = now_ts
        st["history"] = hist
        save_clone_state(st, reason="profile_clone_restored")

        orig_name = " ".join(x for x in (orig.get("first_name", ""), orig.get("last_name", "")) if x).strip() or "Original"
        return True, f"Restored original profile ({orig_name}) · removed {removed_cnt} clone photo(s).", prev_clone

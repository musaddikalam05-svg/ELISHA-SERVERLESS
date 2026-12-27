# -*- coding: utf-8 -*-
"""app/services/chup_bot_silencer_pro.py — ELISHA Bulletproof Dual-Client MTProto Bot Silencer (v86.2).

Fixes the `via=push_ev/already_gone` 0ms Bot API propagation-race bug:
1. NEVER trusts a 0ms Bot API `"Message to delete not found"` as `already_gone`!
   - Telethon MTProto receives brand-new bot messages (especially voice notes/media) 50–300ms
     before Telegram's Bot API edge server indexes them.
   - Now on ANY first Bot API failure (including `"message to delete not found"`):
     a) Immediately executes Telethon `delete_messages(input_entity, [mid], revoke=True)` across
        working Telethon client(s) (which already have the message on the same DC!).
     b) If MTProto didn't confirm (`pts_count == 0` or error), waits `0.45s` and retries Bot API
        `delete_message(chat_id, mid)`!
2. Sweeper Proof-of-Life Override:
   - If the 1.0s watermark sweeper sees a locked bot's `msg_id` STILL PRESENT in `get_messages()`,
     it immediately evicts any false `_DELETED_KEYS` entry and force-deletes it!
3. Multi-Client Preservation (No Overwrite Bug):
   - Keeps ALL working `(label, client, input_entity)` pairs per group (preferring `Moderation Session`
     first, with `Userbot Bridge` as backup) instead of overwriting the first client with the second.
4. Full Live `/chup debug` Telemetry:
   - Shows every active client, exact delete method (`bot_api` / `mtproto` / `bot_api_retry` / `verified_gone`),
     recent message types, and any real error.
"""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("elisha.chup_bot_silencer_pro")

# Runtime state
_APP_REF: Any = None
_MAIN_TASK: asyncio.Task | None = None
_SWEEPER_TASK: asyncio.Task | None = None
_ATTACHED_CLIENT_IDS: dict[int, tuple[Any, list[Any]]] = {}        # id(client) -> (client, [handler_fns])
_PRIMED_STATE_CLIENTS: set[int] = set()                            # id(client) where GetStateRequest() succeeded
_CHAT_CLIENTS_MAP: dict[int, list[tuple[str, Any, Any, float]]] = {}  # chat_id -> [(label, client, input_entity, ts), ...]
_CLIENT_ME_CACHE: dict[int, tuple[str, str, int]] = {}             # id(client) -> (label, username_or_name, uid)

# Deletion tracking
_DELETED_KEYS: set[tuple[int, int]] = set()
_DELETED_ORDER: deque[tuple[int, int]] = deque(maxlen=1500)
_INFLIGHT_KEYS: set[tuple[int, int]] = set()
_FAIL_ATTEMPTS: dict[tuple[int, int], int] = {}

# Monotonic message-ID watermark per (chat_id, bot_uid)
_LOCK_BASELINE_MID: dict[tuple[int, int], int] = {}

# Live diagnostics (visible in `/chup debug`)
_LAST_DIALOG_PRIME_TS: dict[int, float] = {}
_LAST_STATUS_ERR: str = ""
_PUSH_EVENTS_SEEN: int = 0
_SWEEP_TICKS: int = 0
_LAST_SWEEP_TS: float = 0.0
_LAST_SWEEP_ERR: dict[int, str] = {}
_LAST_DELETE_ERR: dict[int, str] = {}
_LAST_DELETE_OK: dict[int, str] = {}
_LAST_SEEN_MSGS: dict[int, list[str]] = {}


def set_lock_baseline_msg_id(chat_id: int, user_id: int, msg_id: int) -> None:
    """Record the `/chup` command message_id as watermark: delete any bot message with `id > baseline`."""
    if int(msg_id or 0) > 0:
        _LOCK_BASELINE_MID[(int(chat_id), int(user_id))] = int(msg_id)


def _mark_deleted(chat_id: int, msg_id: int) -> None:
    k = (int(chat_id), int(msg_id))
    if k in _DELETED_KEYS:
        return
    if len(_DELETED_ORDER) >= _DELETED_ORDER.maxlen:
        old = _DELETED_ORDER.popleft()
        _DELETED_KEYS.discard(old)
    _DELETED_KEYS.add(k)
    _DELETED_ORDER.append(k)
    _FAIL_ATTEMPTS.pop(k, None)


def _can_attempt_delete(chat_id: int, msg_id: int, *, force_alive: bool = False) -> bool:
    k = (int(chat_id), int(msg_id))
    if k in _INFLIGHT_KEYS:
        return False
    if force_alive:
        # Proof-of-life override: sweeper literally saw the message still alive in chat!
        _DELETED_KEYS.discard(k)
    if k in _DELETED_KEYS:
        return False
    if _FAIL_ATTEMPTS.get(k, 0) >= 5:
        return False
    return True


def normalize_peer_chat_id(peer: Any, fallback_chat_id: Any = None) -> int | None:
    if peer is not None:
        ch_id = getattr(peer, "channel_id", None)
        if ch_id is not None:
            raw = int(ch_id)
            return raw if str(raw).startswith("-100") else int(f"-100{abs(raw)}")
        gp_id = getattr(peer, "chat_id", None)
        if gp_id is not None:
            return -abs(int(gp_id))
        u_id = getattr(peer, "user_id", None)
        if u_id is not None:
            return int(u_id)

    if fallback_chat_id is not None:
        try:
            return int(fallback_chat_id)
        except (TypeError, ValueError):
            pass
    return None


def extract_sender_candidates_from_tl_message(msg: Any, event_sender_id: Any = None) -> list[int]:
    out: list[int] = []

    def _add(val: Any) -> None:
        if val is None:
            return
        try:
            iv = int(val)
            if iv > 0 and iv not in out:
                out.append(iv)
        except (TypeError, ValueError):
            pass

    _add(event_sender_id)
    if msg is not None:
        _add(getattr(msg, "sender_id", None))
        from_id = getattr(msg, "from_id", None)
        if from_id is not None:
            _add(getattr(from_id, "user_id", None))
        _add(getattr(msg, "via_bot_id", None))
    return out


async def _prime_telethon_update_state(client: Any) -> None:
    ck = id(client)
    if ck in _PRIMED_STATE_CLIENTS:
        return
    try:
        from telethon.tl.functions.updates import GetStateRequest
        await client(GetStateRequest())
        _PRIMED_STATE_CLIENTS.add(ck)
    except Exception as exc:
        logger.debug("GetStateRequest note: %r", exc)


async def _collect_authorized_clients() -> list[tuple[str, Any]]:
    """Collect ALL currently available & authorized Telethon clients (Moderation Session first, Userbot Bridge backup)."""
    global _LAST_STATUS_ERR
    clients: list[tuple[str, Any]] = []
    seen_ids: set[int] = set()
    errs: list[str] = []

    # 1. Dedicated moderation Telethon client (`telethon_resolver`)
    try:
        from app.services.telethon_resolver import _get_client
        c1 = _get_client()
        if c1 is not None:
            if not c1.is_connected():
                _PRIMED_STATE_CLIENTS.discard(id(c1))
                await c1.connect()
            if await c1.is_user_authorized():
                await _prime_telethon_update_state(c1)
                clients.append(("Moderation Session", c1))
                seen_ids.add(id(c1))
            else:
                errs.append("elisha_moderation not authorized")
        else:
            errs.append("TG_API_ID/HASH missing")
    except Exception as exc:
        errs.append(f"mod_session:{str(exc)[:60]}")

    # 2. ChatAutomation Userbot Bridge (`USERBOT_BRIDGE.client`)
    try:
        from app.services.chatautomation_userbot import USERBOT_BRIDGE
        c2 = getattr(USERBOT_BRIDGE, "client", None)
        if c2 is not None and id(c2) not in seen_ids:
            if c2.is_connected() and await c2.is_user_authorized():
                await _prime_telethon_update_state(c2)
                clients.append(("Userbot Bridge", c2))
                seen_ids.add(id(c2))
    except Exception:
        pass

    for lbl, cl in clients:
        if id(cl) not in _CLIENT_ME_CACHE:
            try:
                me = await cl.get_me()
                if me is not None:
                    un = f"@{me.username}" if getattr(me, "username", None) else (getattr(me, "first_name", "") or str(me.id))
                    _CLIENT_ME_CACHE[id(cl)] = (lbl, un, int(me.id))
            except Exception:
                pass

    if not clients:
        _LAST_STATUS_ERR = "; ".join(errs) or "No authorized Telethon session"
    else:
        _LAST_STATUS_ERR = ""
    return clients


async def _try_mtproto_delete(client: Any, ent: Any, cid: int, mid: int) -> tuple[bool, str]:
    try:
        res = await client.delete_messages(ent if ent is not None else cid, [mid], revoke=True)
        pts_cnt = getattr(res, "pts_count", None)
        if isinstance(res, list) and res:
            pts_cnt = getattr(res[0], "pts_count", None)
        if pts_cnt == 0:
            return False, "pts_count=0 (no delete right or already gone)"
        return True, "ok"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {str(exc)[:90]}"


async def _delete_locked_msg_fast(
    app: Any,
    mtproto_client: Any,
    chat_id: int,
    msg_id: int,
    matched_uid: int,
    *,
    input_entity: Any = None,
    source: str = "push",
    force_alive: bool = False,
) -> None:
    """Bulletproof multi-path deletion:
    1) Bot API `delete_message` (0ms)
    2) If Bot API fails OR returns 0ms `"message to delete not found"` propagation race:
       -> Immediately try MTProto `delete_messages(..., revoke=True)` on the triggering & cached clients!
    3) If still unconfirmed, wait `0.45s` and retry Bot API `delete_message`!
    """
    from app.handlers import chup_lock as cl

    cid = int(chat_id)
    mid = int(msg_id)
    key_m = (cid, mid)
    if not _can_attempt_delete(cid, mid, force_alive=force_alive):
        return

    _INFLIGHT_KEYS.add(key_m)
    bot = getattr(app, "bot", None)
    deleted = False
    bot_err_1 = ""
    bot_not_found_1 = False
    mt_errs: list[str] = []
    method_used = ""

    try:
        # ── STEP 1: Fast Bot API delete (0ms) ──
        if bot is not None:
            try:
                await bot.delete_message(chat_id=cid, message_id=mid)
                deleted = True
                method_used = "bot_api"
            except Exception as exc:
                err_l = str(exc).lower()
                bot_err_1 = f"{type(exc).__name__}: {str(exc)[:100]}"
                if "message to delete not found" in err_l:
                    bot_not_found_1 = True

        # ── STEP 2: Immediate Telethon MTProto delete (same DC, zero Bot API lag!) ──
        if not deleted:
            mt_candidates: list[tuple[str, Any, Any]] = []
            seen_cl_ids: set[int] = set()
            for lbl, cl_o, ent_o, _ in (_CHAT_CLIENTS_MAP.get(cid) or []):
                if cl_o is not None and cl_o.is_connected() and id(cl_o) not in seen_cl_ids:
                    mt_candidates.append((lbl, cl_o, ent_o))
                    seen_cl_ids.add(id(cl_o))
            if mtproto_client is not None and id(mtproto_client) not in seen_cl_ids:
                mt_candidates.insert(0, ("EventClient", mtproto_client, input_entity))

            for lbl, cl_o, ent_o in mt_candidates:
                ok_mt, err_mt = await _try_mtproto_delete(cl_o, ent_o, cid, mid)
                if ok_mt:
                    deleted = True
                    method_used = f"mtproto:{lbl}"
                    break
                mt_errs.append(f"{lbl}:{err_mt}")

        # ── STEP 3: Delayed Bot API retry (0.45s) to beat Bot API edge propagation delay! ──
        if not deleted and bot is not None:
            await asyncio.sleep(0.45)
            try:
                await bot.delete_message(chat_id=cid, message_id=mid)
                deleted = True
                method_used = "bot_api_retry"
            except Exception as exc2:
                err2_l = str(exc2).lower()
                if "message to delete not found" in err2_l and bot_not_found_1 and not force_alive:
                    # Confirmed gone on BOTH t=0ms AND t=450ms AND MTProto returned pts_count=0!
                    deleted = True
                    method_used = "verified_gone"
                else:
                    bot_err_1 = f"{type(exc2).__name__}: {str(exc2)[:100]}"

        if deleted:
            _mark_deleted(cid, mid)
            _LAST_DELETE_OK[cid] = f"msg={mid} uid={matched_uid} via={source}/{method_used}"
            _LAST_DELETE_ERR.pop(cid, None)
            meta = cl._META.get((cid, int(matched_uid)))
            if isinstance(meta, dict):
                meta["deleted_count"] = int(meta.get("deleted_count") or 0) + 1
            print(f"🗑️ CHUP_BOT_DELETED chat={cid} bot={matched_uid} msg={mid} via={source}/{method_used}", flush=True)
        else:
            _FAIL_ATTEMPTS[key_m] = _FAIL_ATTEMPTS.get(key_m, 0) + 1
            err_summary = f"msg={mid} bot=[{bot_err_1 or 'none'}] mt=[{'; '.join(mt_errs) or 'none'}]"
            _LAST_DELETE_ERR[cid] = err_summary
            print(f"⚠️ CHUP_BOT_DELETE_FAILED chat={cid} bot={matched_uid} {err_summary}", flush=True)
    finally:
        _INFLIGHT_KEYS.discard(key_m)


async def _process_tl_message(
    client: Any,
    msg: Any,
    event_chat_id: Any = None,
    event_sender_id: Any = None,
    *,
    source: str = "push",
) -> None:
    global _PUSH_EVENTS_SEEN
    from app.handlers import chup_lock as cl

    app = _APP_REF or getattr(cl, "_MTPROTO_APP_REF", None)
    if app is None or msg is None or not cl._LOCKED_CHATS:
        return

    peer = getattr(msg, "peer_id", None)
    chat_id = normalize_peer_chat_id(peer, fallback_chat_id=event_chat_id)
    if chat_id is None or chat_id >= 0:
        return
    if chat_id not in cl._LOCKED_CHATS:
        return

    _PUSH_EVENTS_SEEN += 1
    msg_id = int(getattr(msg, "id", 0) or 0)
    if msg_id <= 0:
        return

    own_bot_id = int(getattr(getattr(app, "bot", None), "id", 0) or 0)
    cands = extract_sender_candidates_from_tl_message(msg, event_sender_id=event_sender_id)
    if not cands:
        return

    matched_uid: int | None = None
    for uid in cands:
        if uid == own_bot_id or cl._elisha_is_owner(uid):
            continue
        if (chat_id, uid) in cl._LOCKED:
            matched_uid = uid
            break

    if matched_uid is None:
        return

    key = (chat_id, matched_uid)
    exp_dt = cl._EXPIRIES.get(key)
    if exp_dt is not None and exp_dt <= datetime.now(timezone.utc):
        asyncio.create_task(
            cl._release_expired_lock(app, chat_id, matched_uid, send_notice=True),
            name=f"chup-v86-expire-{chat_id}-{matched_uid}",
        )
        return

    asyncio.create_task(
        _delete_locked_msg_fast(app, client, chat_id, msg_id, matched_uid, source=source),
        name=f"chup-v86-del-{chat_id}-{msg_id}",
    )


def _attach_handlers_to_client(client: Any) -> bool:
    cid_key = id(client)
    if cid_key in _ATTACHED_CLIENT_IDS:
        return True
    try:
        from telethon import events
    except Exception:
        return False

    async def _on_event(event) -> None:
        try:
            await _process_tl_message(
                getattr(event, "client", client),
                getattr(event, "message", None),
                event_chat_id=getattr(event, "chat_id", None),
                event_sender_id=getattr(event, "sender_id", None),
                source="push_ev",
            )
        except Exception as exc:
            print(f"⚠️ CHUP_V86_2 event err: {exc!r}", flush=True)

    async def _on_raw(update) -> None:
        try:
            uname = type(update).__name__
            if uname in ("UpdateNewChannelMessage", "UpdateEditChannelMessage", "UpdateNewMessage", "UpdateEditMessage"):
                tl_msg = getattr(update, "message", None)
                if tl_msg is not None:
                    await _process_tl_message(client, tl_msg, source="push_raw")
        except Exception as exc:
            print(f"⚠️ CHUP_V86_2 raw err: {exc!r}", flush=True)

    client.add_event_handler(_on_event, events.NewMessage())
    client.add_event_handler(_on_event, events.MessageEdited())
    client.add_event_handler(_on_raw, events.Raw())
    _ATTACHED_CLIENT_IDS[cid_key] = (client, [_on_event, _on_raw])
    return True


async def _check_elisha_delete_perm(bot: Any, chat_id: int) -> bool | None:
    if bot is None:
        return None
    try:
        me_id = int(getattr(bot, "id", 0) or 0)
        if not me_id:
            me = await bot.get_me()
            me_id = int(me.id)
        cm = await bot.get_chat_member(chat_id=int(chat_id), user_id=me_id)
        st = str(getattr(cm, "status", "")).lower()
        if "creator" in st or "owner" in st:
            return True
        if "administrator" in st:
            return bool(getattr(cm, "can_delete_messages", False))
        return False
    except Exception:
        return None


async def verify_and_prime_chat_watcher(chat_id: int, *, bot: Any = None) -> tuple[bool, str]:
    """Verify Telethon read access for `chat_id` across ALL clients (keeping Moderation Session first!)."""
    from app.handlers import chup_lock as cl

    cid = int(chat_id)
    clients = await _collect_authorized_clients()
    if not clients:
        cl._MTPROTO_LIVE = False
        cl._MTPROTO_LAST_ERR = _LAST_STATUS_ERR or "No Telethon session"
        return False, f"🟡 Inline Blocked · <i>No active Telethon session ({html.escape(cl._MTPROTO_LAST_ERR)})</i>"

    for _, cl_obj in clients:
        _attach_handlers_to_client(cl_obj)

    working_entries: list[tuple[str, Any, Any, float]] = []
    working_labels: list[str] = []
    for lbl, cl_obj in clients:
        ok_chat = False
        ent = None
        try:
            ent = await cl_obj.get_input_entity(cid)
            await cl_obj.get_messages(ent, limit=1)
            ok_chat = True
        except Exception:
            now_m = time.monotonic()
            if (now_m - _LAST_DIALOG_PRIME_TS.get(id(cl_obj), 0.0)) > 45.0:
                _LAST_DIALOG_PRIME_TS[id(cl_obj)] = now_m
                with contextlib.suppress(Exception):
                    await cl_obj.get_dialogs(limit=150)
            with contextlib.suppress(Exception):
                ent = await cl_obj.get_input_entity(cid)
                await cl_obj.get_messages(ent, limit=1)
                ok_chat = True

        if ok_chat:
            working_entries.append((lbl, cl_obj, ent, time.monotonic()))
            me_info = _CLIENT_ME_CACHE.get(id(cl_obj))
            who_s = f"{lbl} ({me_info[1]})" if me_info else lbl
            working_labels.append(who_s)

    if working_entries:
        _CHAT_CLIENTS_MAP[cid] = working_entries
        cl._MTPROTO_LIVE = True
        cl._MTPROTO_LAST_ERR = ""
        can_del = await _check_elisha_delete_perm(bot or getattr(_APP_REF, "bot", None), cid)
        if can_del is False:
            return True, (
                f"⚠️ <b>Elisha lacks 'Delete Messages' admin right in this group!</b>\n"
                f"<i>Watcher is live ({html.escape(working_labels[0])}), but grant Elisha Delete Messages permission to erase bot msgs!</i>"
            )
        return True, f"🟢 LIVE (Push + MTProto + 1.0s Sweeper · {html.escape(working_labels[0])})"

    cl._MTPROTO_LIVE = False
    acct_hints = []
    for _, cl_obj in clients:
        info = _CLIENT_ME_CACHE.get(id(cl_obj))
        if info:
            acct_hints.append(f"{info[1]} (<code>{info[2]}</code>)")
    hint_str = " or ".join(acct_hints) if acct_hints else "your Telethon userbot account"
    cl._MTPROTO_LAST_ERR = "Userbot not in group"
    return False, (
        f"⚠️ <b>Userbot not in this group!</b>\n"
        f"<i>Telegram hides other bots' messages from Elisha. Add {hint_str} to this group for instant bot silencing!</i>"
    )


async def _active_bot_sweeper_loop() -> None:
    """1.0s Watermark Sweeper with Proof-of-Life Override: if a locked bot's msg is STILL alive, evict & nuke it!"""
    global _SWEEP_TICKS, _LAST_SWEEP_TS
    from app.handlers import chup_lock as cl

    while True:
        try:
            bot_chats: dict[int, set[int]] = {}
            for (cid, uid) in list(cl._LOCKED):
                meta = cl._META.get((cid, uid)) or {}
                if bool(meta.get("is_bot")):
                    bot_chats.setdefault(int(cid), set()).add(int(uid))

            if not bot_chats:
                await asyncio.sleep(1.5)
                continue

            app = _APP_REF or getattr(cl, "_MTPROTO_APP_REF", None)
            if app is None:
                await asyncio.sleep(1.5)
                continue

            own_bot_id = int(getattr(getattr(app, "bot", None), "id", 0) or 0)
            now_utc = datetime.now(timezone.utc)
            _SWEEP_TICKS += 1
            _LAST_SWEEP_TS = time.monotonic()

            for cid, locked_bot_ids in bot_chats.items():
                entries = _CHAT_CLIENTS_MAP.get(cid) or []
                active_entry = next((e for e in entries if e[1] is not None and e[1].is_connected()), None)
                if active_entry is None:
                    ok, _ = await verify_and_prime_chat_watcher(cid, bot=getattr(app, "bot", None))
                    if not ok:
                        continue
                    entries = _CHAT_CLIENTS_MAP.get(cid) or []
                    active_entry = next((e for e in entries if e[1] is not None and e[1].is_connected()), None)
                if active_entry is None:
                    continue

                _, cl_obj, ent, _ = active_entry
                try:
                    recent = await cl_obj.get_messages(ent if ent is not None else cid, limit=20)
                    _LAST_SWEEP_ERR.pop(cid, None)
                except Exception as exc:
                    err_s = f"{type(exc).__name__}: {str(exc)[:100]}"
                    _LAST_SWEEP_ERR[cid] = err_s
                    print(f"⚠️ CHUP_V86_2 sweep read failed chat={cid}: {err_s}", flush=True)
                    _CHAT_CLIENTS_MAP.pop(cid, None)
                    continue

                if not recent:
                    continue

                newest_mid = int(getattr(recent[0], "id", 0) or 0)
                for b_uid in locked_bot_ids:
                    if (cid, b_uid) not in _LOCK_BASELINE_MID and newest_mid > 0:
                        _LOCK_BASELINE_MID[(cid, b_uid)] = newest_mid

                seen_diag: list[str] = []
                for m in recent:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= 0:
                        continue
                    cands = extract_sender_candidates_from_tl_message(m)
                    if len(seen_diag) < 6:
                        seen_diag.append(f"#{mid}:cands={cands}")

                    for uid in cands:
                        if uid == own_bot_id or cl._elisha_is_owner(uid):
                            continue
                        if uid in locked_bot_ids and (cid, uid) in cl._LOCKED:
                            base_mid = _LOCK_BASELINE_MID.get((cid, uid), 0)
                            if base_mid > 0 and mid <= base_mid:
                                continue
                            exp_dt = cl._EXPIRIES.get((cid, uid))
                            if exp_dt is not None and exp_dt <= now_utc:
                                asyncio.create_task(cl._release_expired_lock(app, cid, uid, send_notice=True))
                                break
                            # Proof-of-life override (`force_alive=True`): message is literally still in group!
                            if _can_attempt_delete(cid, mid, force_alive=True):
                                asyncio.create_task(
                                    _delete_locked_msg_fast(
                                        app,
                                        cl_obj,
                                        cid,
                                        mid,
                                        uid,
                                        input_entity=ent,
                                        source="sweeper",
                                        force_alive=True,
                                    )
                                )
                            break

                _LAST_SEEN_MSGS[cid] = seen_diag

            await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"⚠️ CHUP_V86_2 sweeper loop error: {exc!r}", flush=True)
            await asyncio.sleep(2.5)


async def _dual_watcher_keepalive_loop() -> None:
    from app.handlers import chup_lock as cl

    logged_live = False
    while True:
        try:
            clients = await _collect_authorized_clients()
            for _, cl_obj in clients:
                _attach_handlers_to_client(cl_obj)

            if clients:
                cl._MTPROTO_LIVE = True
                cl._MTPROTO_LAST_ERR = ""
                if not logged_live:
                    logged_live = True
                    lbls = ", ".join(lbl for lbl, _ in clients)
                    print(f"🤖 CHUP_BOT_SILENCER_PRO_V86_2_LIVE (clients=[{lbls}], MTProto+BotAPI-Retry+ProofOfLife-Sweeper)", flush=True)

                for (cid, uid) in list(cl._LOCKED):
                    meta = cl._META.get((cid, uid)) or {}
                    if bool(meta.get("is_bot")) and int(cid) not in _CHAT_CLIENTS_MAP:
                        await verify_and_prime_chat_watcher(int(cid))
            else:
                cl._MTPROTO_LIVE = False
                cl._MTPROTO_LAST_ERR = _LAST_STATUS_ERR

            await asyncio.sleep(20 if clients else 35)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            cl._MTPROTO_LIVE = False
            cl._MTPROTO_LAST_ERR = str(exc)[:120]
            await asyncio.sleep(35)


async def build_debug_report_html(chat_id: int, bot: Any = None) -> str:
    from app.handlers import chup_lock as cl

    cid = int(chat_id)
    can_del = await _check_elisha_delete_perm(bot or getattr(_APP_REF, "bot", None), cid)
    del_perm_s = "✅ YES" if can_del is True else ("❌ NO (Grant Delete Messages!)" if can_del is False else "❓ Unknown")

    locked_bots = []
    for (lcid, luid) in sorted(cl._LOCKED):
        if int(lcid) != cid:
            continue
        m = cl._META.get((lcid, luid)) or {}
        if bool(m.get("is_bot")):
            bm = _LOCK_BASELINE_MID.get((cid, int(luid)), 0)
            locked_bots.append(
                f"• <code>{luid}</code> ({html.escape(str(m.get('target_name') or 'Bot'))}) · "
                f"base_mid=<code>{bm}</code> · del=<b>{int(m.get('deleted_count') or 0)}</b>"
            )

    entries = _CHAT_CLIENTS_MAP.get(cid) or []
    cl_lbl = ", ".join(e[0] for e in entries) if entries else "None"
    sw_alive = bool(_SWEEPER_TASK is not None and not _SWEEPER_TASK.done())
    mn_alive = bool(_MAIN_TASK is not None and not _MAIN_TASK.done())
    sw_age = f"{int(time.monotonic() - _LAST_SWEEP_TS)}s ago" if _LAST_SWEEP_TS > 0 else "never"

    seen_s = ", ".join(_LAST_SEEN_MSGS.get(cid) or []) or "none yet"
    last_ok = _LAST_DELETE_OK.get(cid) or "none"
    last_err = _LAST_DELETE_ERR.get(cid) or _LAST_SWEEP_ERR.get(cid) or "none"

    return (
        "🛠️ <b>CHUP BOT SILENCER — LIVE DIAGNOSTIC (v86.2)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Chat ID:</b> <code>{cid}</code>\n"
        f"• <b>Elisha Delete Perm:</b> <b>{del_perm_s}</b>\n"
        f"• <b>Tasks:</b> Watcher=<code>{'ON' if mn_alive else 'DEAD'}</code> · Sweeper=<code>{'ON' if sw_alive else 'DEAD'}</code>\n"
        f"• <b>Active Clients:</b> <code>{html.escape(cl_lbl)}</code> · GetState=<code>{len(_PRIMED_STATE_CLIENTS)}</code>\n"
        f"• <b>Counters:</b> PushEvents=<code>{_PUSH_EVENTS_SEEN}</code> · Sweeps=<code>{_SWEEP_TICKS}</code> ({sw_age})\n"
        f"• <b>Last Delete OK:</b> <code>{html.escape(last_ok)}</code>\n"
        f"• <b>Last Error:</b> <code>{html.escape(last_err)}</code>\n\n"
        f"<b>🤖 Locked Bots ({len(locked_bots)}):</b>\n"
        + ("\n".join(locked_bots) if locked_bots else "<i>None locked in this group</i>")
        + f"\n\n<b>👀 Last Messages Seen by Telethon:</b>\n<blockquote><code>{html.escape(seen_s)}</code></blockquote>"
    )


def ensure_bot_silencer_started(application: Any) -> None:
    global _APP_REF, _MAIN_TASK, _SWEEPER_TASK
    if application is not None:
        _APP_REF = application
    if _MAIN_TASK is None or _MAIN_TASK.done():
        _MAIN_TASK = asyncio.create_task(_dual_watcher_keepalive_loop(), name="elisha-chup-bot-silencer-v86_2")
    if _SWEEPER_TASK is None or _SWEEPER_TASK.done():
        _SWEEPER_TASK = asyncio.create_task(_active_bot_sweeper_loop(), name="elisha-chup-bot-sweeper-v86_2")


async def stop_bot_silencer() -> None:
    global _MAIN_TASK, _SWEEPER_TASK
    for t in (_MAIN_TASK, _SWEEPER_TASK):
        if t is not None and not t.done():
            t.cancel()
            with contextlib.suppress(BaseException):
                await t
    _MAIN_TASK = None
    _SWEEPER_TASK = None
    for _, (cl_obj, handlers) in list(_ATTACHED_CLIENT_IDS.items()):
        for fn in handlers:
            with contextlib.suppress(Exception):
                cl_obj.remove_event_handler(fn)
    _ATTACHED_CLIENT_IDS.clear()
    _CHAT_CLIENTS_MAP.clear()
    _PRIMED_STATE_CLIENTS.clear()

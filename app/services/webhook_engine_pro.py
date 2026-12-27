# -*- coding: utf-8 -*-
"""ELISHA Ultra-Fast Render Webhook Engine Pro (v107.0).

Eliminates Telegram long-polling lag (`+412ms` -> `~30-80ms`) on Render with ZERO extra dependencies:
- Native `aiohttp.web` listener on `127.0.0.1:8091` (proxied by `render_start.py` `/tg-webhook`)
- Zero `tornado` dependency (works out-of-the-box with existing `aiohttp`!)
- Full PTB v20-22 lifecycle parity (`initialize` -> `post_init` -> `start` -> `stop` -> `post_stop` -> `shutdown` -> `post_shutdown`)
- Deterministic HMAC secret token across rolling deploys (never calls `delete_webhook()` on SIGTERM -> zero-downtime Render deploys!)
- Automatic smart fallback: if running locally (Termux) or `ELISHA_WEBHOOK_MODE=0` or `set_webhook()` fails, seamlessly runs polling!
- 5-minute background webhook self-healing watchdog
- Owner-only `/webhookstatus` live telemetry command
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import html
import json
import logging
import os
import signal
import tempfile
import time
import traceback
from typing import Any

from aiohttp import web
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationHandlerStop, CommandHandler, ContextTypes

logger = logging.getLogger("elisha.webhook_engine_pro")

_STATE: dict[str, Any] = {
    "mode": "initializing",
    "webhook_url": "",
    "local_port": 8091,
    "started_ts": 0.0,
    "updates_received": 0,
    "join_requests_received": 0,
    "direct_fired_joinreqs": 0,
    "edge_blasted_joinreqs": 0,
    "invalid_secret_hits": 0,
    "last_update_ts": 0.0,
    "last_error": "",
    "watchdog_repairs": 0,
}


def _get_owner_ids() -> set[int]:
    try:
        from app.config.owners import get_owner_ids
        return {int(x) for x in get_owner_ids()}
    except Exception:
        return {int(os.getenv("OWNER_ID", "8949872235"))}


def _resolve_webhook_config(bot_token: str) -> tuple[bool, str, str, int]:
    """Return `(use_webhook, webhook_url, secret_token, local_port)`."""
    mode_env = (os.getenv("ELISHA_WEBHOOK_MODE") or "auto").strip().lower()
    if mode_env in ("0", "false", "off", "no", "polling"):
        return False, "", "", 8091

    local_port = int(os.getenv("ELISHA_WEBHOOK_LOCAL_PORT", "8091") or "8091")

    raw_base = (
        (os.getenv("TELEGRAM_WEBHOOK_URL") or "").strip()
        or (os.getenv("RENDER_EXTERNAL_URL") or "").strip()
    )
    if not raw_base and mode_env in ("1", "true", "on", "yes", "webhook"):
        cf_host = (os.getenv("CF_TUNNEL_HOSTNAME") or "").strip()
        if cf_host:
            raw_base = cf_host if cf_host.startswith("https://") else f"https://{cf_host}"

    if not raw_base or not raw_base.startswith("https://"):
        return False, "", "", local_port

    base = raw_base.rstrip("/")
    webhook_url = base if base.endswith("/tg-webhook") else f"{base}/tg-webhook"

    custom_secret = (os.getenv("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if custom_secret:
        secret = custom_secret[:256]
    else:
        secret = hashlib.sha256(f"elisha_wh_v107:{bot_token}".encode("utf-8")).hexdigest()[:48]

    return True, webhook_url, secret, local_port


async def cmd_webhookstatus(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or int(user.id) not in _get_owner_ids():
        return

    info_lines: list[str] = []
    try:
        wh_info = await context.bot.get_webhook_info()
        info_lines.append(f"<b>Telegram URL:</b> <code>{html.escape(wh_info.url or 'None (Polling)')}</code>")
        info_lines.append(f"<b>Pending Updates:</b> <code>{int(getattr(wh_info, 'pending_update_count', 0) or 0)}</code>")
        info_lines.append(f"<b>Max Connections:</b> <code>{int(getattr(wh_info, 'max_connections', 0) or 0)}</code>")
        if getattr(wh_info, "ip_address", None):
            info_lines.append(f"<b>Resolved IP:</b> <code>{html.escape(str(wh_info.ip_address))}</code>")
        if getattr(wh_info, "last_error_message", None):
            info_lines.append(f"<b>TG Last Error:</b> <code>{html.escape(str(wh_info.last_error_message)[:120])}</code>")
    except Exception as exc:
        info_lines.append(f"<b>TG Webhook Info Error:</b> <code>{html.escape(str(exc)[:100])}</code>")

    uptime_s = int(time.time() - float(_STATE["started_ts"] or time.time()))
    hrs, rem = divmod(max(0, uptime_s), 3600)
    mins, secs = divmod(rem, 60)
    last_ago = (
        f"{int(time.time() - float(_STATE['last_update_ts']))}s ago"
        if _STATE["last_update_ts"]
        else "—"
    )

    text = (
        "✦ <b>ELISHA · WEBHOOK ENGINE PRO (v109.0 · 5x Edge)</b>\n\n"
        "<blockquote>"
        f"<b>Active Mode:</b> <code>{html.escape(str(_STATE['mode']).upper())}</code>\n"
        f"<b>Local Port:</b> <code>127.0.0.1:{int(_STATE['local_port'])}</code>\n"
        f"<b>Uptime:</b> <code>{hrs}h {mins}m {secs}s</code>\n"
        f"<b>Updates Ingested:</b> <code>{int(_STATE['updates_received']):,}</code> (last: {last_ago})\n"
        f"<b>Join Requests:</b> <code>{int(_STATE['join_requests_received']):,}</code> "
        f"(Edge: <code>{int(_STATE.get('edge_blasted_joinreqs', 0)):,}</code> · "
        f"Direct: <code>{int(_STATE.get('direct_fired_joinreqs', 0)):,}</code>)\n"
        f"<b>Watchdog Repairs:</b> <code>{int(_STATE['watchdog_repairs'])}</code>"
        "</blockquote>\n"
        "<blockquote>" + "\n".join(info_lines) + "</blockquote>"
    )
    if _STATE["last_error"]:
        text += f"\n<i>Last Engine Note: {html.escape(str(_STATE['last_error'])[:110])}</i>"

    await msg.reply_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=True)
    raise ApplicationHandlerStop()


async def _run_webhook_async(
    application: Any,
    *,
    webhook_url: str,
    secret_token: str,
    local_port: int,
    allowed_updates: Any,
) -> None:
    _STATE["started_ts"] = time.time()
    _STATE["webhook_url"] = webhook_url
    _STATE["local_port"] = local_port

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _request_stop(sig_name: str) -> None:
        if not stop_event.is_set():
            print(f"🛑 ELISHA Webhook Engine received {sig_name} — shutting down cleanly...", flush=True)
            stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError, ValueError):
            loop.add_signal_handler(sig, _request_stop, sig.name)

    # ELISHA_EDGE_HANDOFF_V109: Pre-bind Edge result receiver + Direct-Fire fallback hook
    _direct_fire_fn = None
    _edge_register_fn = None
    with contextlib.suppress(Exception):
        from app.services.join_request_autodm import (
            fire_webhook_direct_joinreq_dm as _direct_fire_fn,
            register_edge_joinreq_result as _edge_register_fn,
        )

    async def _handle_webhook(request: web.Request) -> web.Response:
        hdr_sec = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if secret_token and not hmac.compare_digest(hdr_sec, secret_token):
            _STATE["invalid_secret_hits"] += 1
            return web.Response(status=403, text="forbidden")
        try:
            payload = await request.json()
        except Exception:
            return web.Response(status=400, text="bad json")

        # 0. ELISHA_CONFIRM_25S_V119: Live 25s follow-up edit on Join Dossier
        if isinstance(payload, dict) and isinstance(payload.get("elisha_edge_confirm"), dict):
            _c25_payload = payload["elisha_edge_confirm"]
            with contextlib.suppress(Exception):
                import asyncio as _asyncio_c25
                from app.services.joinreq_intel_pro import apply_edge_confirm_25s as _apply_c25
                _asyncio_c25.create_task(_apply_c25(_c25_payload, application.bot))
            return web.json_response({"ok": True, "handled": "confirm_25s"})

        # 1. EDGE HANDOFF / ZERO-WAIT DIRECT-FIRE
        if isinstance(payload, dict):
            jr_raw = payload.get("chat_join_request")
            if isinstance(jr_raw, dict):
                edge_hdr = request.headers.get("X-Elisha-Edge-Result", "")
                if edge_hdr and _edge_register_fn is not None:
                    with contextlib.suppress(Exception):
                        edge_res = json.loads(edge_hdr)
                        c_id = int((jr_raw.get("chat") or {}).get("id") or 0)
                        u_id = int((jr_raw.get("from") or {}).get("id") or 0)
                        if c_id and u_id and isinstance(edge_res, dict):
                            _edge_register_fn(c_id, u_id, edge_res)
                            _STATE["edge_blasted_joinreqs"] = int(_STATE.get("edge_blasted_joinreqs", 0)) + 1
                elif _direct_fire_fn is not None:
                    with contextlib.suppress(Exception):
                        if _direct_fire_fn(jr_raw, application.bot):
                            _STATE["direct_fired_joinreqs"] = int(_STATE.get("direct_fired_joinreqs", 0)) + 1

        # 2. Enqueue Update into PTB non-blockingly for logging, dossier & other handlers
        try:
            upd = Update.de_json(payload, application.bot)
            if upd is not None:
                _STATE["updates_received"] += 1
                _STATE["last_update_ts"] = time.time()
                if getattr(upd, "chat_join_request", None) is not None:
                    _STATE["join_requests_received"] += 1
                try:
                    application.update_queue.put_nowait(upd)
                except asyncio.QueueFull:
                    await application.update_queue.put(upd)
        except Exception as exc:
            _STATE["last_error"] = f"parse: {exc}"[:140]
            logger.exception("Webhook update parse error")
        return web.Response(status=200, text="ok")

    async def _handle_ping(request: web.Request) -> web.Response:
        return web.json_response(
            {
                "ok": True,
                "mode": _STATE["mode"],
                "updates": _STATE["updates_received"],
                "join_requests": _STATE["join_requests_received"],
            }
        )

    wh_app = web.Application(client_max_size=16 * 1024 * 1024)
    wh_app.router.add_post("/tg-webhook", _handle_webhook)
    wh_app.router.add_get("/tg-webhook-ping", _handle_ping)

    runner = web.AppRunner(wh_app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, host="127.0.0.1", port=local_port)
    await site.start()
    print(f"⚡ ELISHA Local Webhook Receiver listening on http://127.0.0.1:{local_port}/tg-webhook", flush=True)

    await application.initialize()
    if getattr(application, "post_init", None) is not None:
        await application.post_init(application)
    await application.start()

    # Warm RAM bot_username + persistent HTTP keep-alive blaster + export runtime config for render_start.py Edge Blaster
    _boot_un = ""
    _boot_tok = str(getattr(application.bot, "token", "") or "").strip()
    with contextlib.suppress(Exception):
        from app.services.join_request_autodm import set_turbo_bot_username
        _boot_un = str(getattr(application.bot, "username", "") or "").strip().lstrip("@")
        if _boot_un:
            set_turbo_bot_username(_boot_un)
    with contextlib.suppress(Exception):
        from app.services.joinreq_intel_pro import start_dm_blaster_keepalive
        if _boot_tok:
            start_dm_blaster_keepalive(_boot_tok)
    with contextlib.suppress(Exception):
        if _boot_tok:
            _edge_rt = os.path.join(tempfile.gettempdir(), "elisha_edge_runtime.json")
            _edge_tmp = _edge_rt + ".tmp"
            with open(_edge_tmp, "w", encoding="utf-8") as _ef:
                json.dump(
                    {
                        "bot_token": _boot_tok,
                        "bot_username": _boot_un,
                        "secret_token": secret_token,
                        "ts": time.time(),
                    },
                    _ef,
                )
            with contextlib.suppress(Exception):
                os.chmod(_edge_tmp, 0o600)
            os.replace(_edge_tmp, _edge_rt)

    external_wh = (os.getenv("ELISHA_EXTERNAL_WEBHOOK") or "").strip().lower() in ("1", "true", "yes", "on") or webhook_url.startswith("https://cloud.telegram.org/")
    webhook_active = False
    max_conns = max(10, min(100, int(os.getenv("ELISHA_WEBHOOK_MAX_CONNS", "64") or "64")))
    if external_wh:
        webhook_active = True
        _STATE["mode"] = "external_edge_webhook"
        _STATE["last_error"] = ""
        print("🌐 ELISHA External Edge Webhook Mode ON (Telegram Serverless manages webhook; local receiver active!)", flush=True)
    for attempt in ([] if external_wh else range(1, 4)):
        try:
            await application.bot.set_webhook(
                url=webhook_url,
                secret_token=secret_token,
                allowed_updates=allowed_updates,
                max_connections=max_conns,
                drop_pending_updates=False,
            )
            webhook_active = True
            _STATE["mode"] = "webhook"
            _STATE["last_error"] = ""
            print(
                f"🚀 ELISHA WEBHOOK LIVE: {webhook_url} (max_connections={max_conns}, secret=ON)",
                flush=True,
            )
            break
        except Exception as exc:
            _STATE["last_error"] = f"set_webhook try {attempt}: {exc}"[:140]
            print(f"⚠️ set_webhook attempt {attempt}/3 failed: {exc}", flush=True)
            if attempt < 3:
                await asyncio.sleep(2.0)

    fallback_polling = False
    watchdog_task: asyncio.Task | None = None

    if not webhook_active:
        print("⚠️ Falling back to Polling Mode seamlessly (zero downtime)...", flush=True)
        _STATE["mode"] = "polling_fallback"
        with contextlib.suppress(Exception):
            await application.bot.delete_webhook(drop_pending_updates=False)
        await application.updater.start_polling(allowed_updates=allowed_updates)
        fallback_polling = True
    else:
        async def _webhook_watchdog() -> None:
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=300.0)
                    break
                except asyncio.TimeoutError:
                    pass
                try:
                    info = await application.bot.get_webhook_info()
                    if str(getattr(info, "url", "") or "").strip() != webhook_url:
                        await application.bot.set_webhook(
                            url=webhook_url,
                            secret_token=secret_token,
                            allowed_updates=allowed_updates,
                            max_connections=max_conns,
                            drop_pending_updates=False,
                        )
                        _STATE["watchdog_repairs"] += 1
                        print(f"🔧 Webhook Watchdog repaired webhook -> {webhook_url}", flush=True)
                except Exception as exc:
                    _STATE["last_error"] = f"watchdog: {exc}"[:140]

        if not external_wh:
            watchdog_task = asyncio.create_task(_webhook_watchdog())

    await stop_event.wait()

    if watchdog_task is not None:
        watchdog_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await watchdog_task

    with contextlib.suppress(Exception):
        await runner.cleanup()

    if fallback_polling:
        with contextlib.suppress(Exception):
            await application.updater.stop()

    with contextlib.suppress(Exception):
        await application.stop()
    if getattr(application, "post_stop", None) is not None:
        with contextlib.suppress(Exception):
            await application.post_stop(application)
    with contextlib.suppress(Exception):
        await application.shutdown()
    if getattr(application, "post_shutdown", None) is not None:
        with contextlib.suppress(Exception):
            await application.post_shutdown(application)




_DEL_TRACE: dict[str, Any] = {
    "enabled": True,
    "chat_id": -1004424008724,
    "sent": 0,
    "max": 5,
}


def _elisha_delete_caller() -> str:
    frames = []
    for fr in traceback.extract_stack()[:-2]:
        fn = str(fr.filename or "").replace("\\", "/")
        if "webhook_engine_pro.py" in fn:
            continue
        if "/app/" in fn or fn.endswith("/bot.py") or fn == "bot.py":
            short = ("app/" + fn.split("/app/", 1)[-1]) if "/app/" in fn else fn.rsplit("/", 1)[-1]
            frames.append(f"{short}:{fr.lineno} ({fr.name})")
    return " -> ".join(frames[-4:]) if frames else "unknown (internal/ptb)"


async def _notify_delete_trace(bot: Any, kind: str, chat_id: Any, mid: Any, caller: str) -> None:
    try:
        owner_id = next(iter(_get_owner_ids()), 8949872235)
        msg = (
            f"🔍 <b>DELETE TRACE ({html.escape(kind)})</b>\n"
            f"<b>Chat:</b> <code>{html.escape(str(chat_id))}</code> | <b>Msg:</b> <code>{html.escape(str(mid))}</code>\n"
            f"<b>Caller:</b>\n<code>{html.escape(caller)}</code>"
        )
        await bot.send_message(chat_id=owner_id, text=msg, parse_mode=ParseMode.HTML)
    except Exception:
        pass


def _install_delete_tracer(application: Any) -> None:
    bot = getattr(application, "bot", None)
    if bot is None:
        return
    cls = type(bot)
    if getattr(cls, "_elisha_del_traced", False):
        return
    orig_one = cls.delete_message
    orig_many = getattr(cls, "delete_messages", None)

    async def _traced_delete_message(self, chat_id, message_id, *args, **kwargs):
        try:
            if _DEL_TRACE["enabled"] and int(chat_id) == int(_DEL_TRACE["chat_id"]):
                caller = _elisha_delete_caller()
                print(f"🔍 [DELETE_TRACE] one chat={chat_id} msg={message_id} caller={caller}", flush=True)
                if _DEL_TRACE["sent"] < _DEL_TRACE["max"]:
                    _DEL_TRACE["sent"] += 1
                    asyncio.create_task(_notify_delete_trace(self, "single", chat_id, message_id, caller))
        except Exception:
            pass
        return await orig_one(self, chat_id, message_id, *args, **kwargs)

    cls.delete_message = _traced_delete_message

    if orig_many is not None:
        async def _traced_delete_messages(self, chat_id, message_ids, *args, **kwargs):
            mids = list(message_ids)
            try:
                if _DEL_TRACE["enabled"] and int(chat_id) == int(_DEL_TRACE["chat_id"]):
                    caller = _elisha_delete_caller()
                    print(f"🔍 [DELETE_TRACE] batch chat={chat_id} count={len(mids)} caller={caller}", flush=True)
                    if _DEL_TRACE["sent"] < _DEL_TRACE["max"]:
                        _DEL_TRACE["sent"] += 1
                        asyncio.create_task(_notify_delete_trace(self, "batch", chat_id, str(mids[:5]), caller))
            except Exception:
                pass
            return await orig_many(self, chat_id, mids, *args, **kwargs)

        cls.delete_messages = _traced_delete_messages

    cls._elisha_del_traced = True


async def cmd_deletetrace(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or int(user.id) not in _get_owner_ids():
        return
    arg = (context.args[0].strip().lower() if context.args else "")
    if arg in ("off", "0", "stop"):
        _DEL_TRACE["enabled"] = False
    elif arg in ("on", "1", "reset", "start"):
        _DEL_TRACE["enabled"] = True
        _DEL_TRACE["sent"] = 0
    await msg.reply_text(
        f"🔍 Delete Tracer: <b>{'ON' if _DEL_TRACE['enabled'] else 'OFF'}</b> "
        f"(chat <code>{_DEL_TRACE['chat_id']}</code>, alerts {_DEL_TRACE['sent']}/{_DEL_TRACE['max']})",
        parse_mode=ParseMode.HTML,
    )
    raise ApplicationHandlerStop()


def run_elisha_hybrid_webhook_or_polling(
    application: Any,
    *,
    allowed_updates: Any = Update.ALL_TYPES,
) -> None:
    """Drop-in replacement for `application.run_polling(allowed_updates=Update.ALL_TYPES)`."""
    with contextlib.suppress(Exception):
        application.add_handler(CommandHandler("webhookstatus", cmd_webhookstatus), group=-998)
        application.add_handler(CommandHandler("deletetrace", cmd_deletetrace), group=-997)
        _install_delete_tracer(application)

    bot_token = str(getattr(getattr(application, "bot", None), "token", "") or "").strip()
    use_wh, wh_url, secret, local_port = _resolve_webhook_config(bot_token)

    if not use_wh:
        _STATE["mode"] = "polling"
        _STATE["started_ts"] = time.time()
        print("ℹ️ ELISHA starting in Polling Mode (no Render/Webhook HTTPS URL configured).", flush=True)
        application.run_polling(allowed_updates=allowed_updates)
        return

    print(f"⚡ ELISHA Hybrid Webhook Mode (v107.0) initializing -> {wh_url}", flush=True)
    asyncio.run(
        _run_webhook_async(
            application,
            webhook_url=wh_url,
            secret_token=secret,
            local_port=local_port,
            allowed_updates=allowed_updates,
        )
    )

# -*- coding: utf-8 -*-
"""app/services/guard_gate_server.py — 100% Standalone ELISHA Guard Mode Mini App Server (v64.2).

Completely isolated from `app/miniapp_server.py` and `app/miniapp/*` (zero shared routes, zero shared
middlewares, zero edits to existing ELISHA Academy Mini App, zero access to `quiz_bot.db`!):
- Runs on its own dedicated local port `127.0.0.1:8089` (override via `GUARD_MINIAPP_PORT`).
- Serves `/guard-gate` (and `/guard`) with a sleek standalone Telegram WebApp UI.
- Supports BOTH signed URL parameters (`?chat_id=...&user_id=...&sig=...`) AND Telegram `WebApp.initData`
  verification fallback (so it NEVER shows signature errors even when opened directly from BotFather Guard Mode!).
- STRICT OWNER-APPROVAL ONLY: Passing the human verification NEVER auto-approves the user!
  It marks the request `verified` and immediately notifies the Owner with `[✅ Approve]` and `[❌ Reject]` buttons.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import urllib.parse
from typing import Any

from aiohttp import web

from app.services import native_modes_store as nms

logger = logging.getLogger("elisha.guard_gate_standalone")

GUARD_PORT = int(os.getenv("GUARD_MINIAPP_PORT", "8089") or 8089)
_GUARD_RUNNER: web.AppRunner | None = None
_BOT_APP_REF: Any = None

_GUARD_GATE_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no" />
<title>ELISHA Guard Gate · Human Verification</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  *{box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif}
  body{
    margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:18px;
    background:radial-gradient(circle at top,#1e1b4b 0%,#0b1120 65%,#050814 100%);
    color:#f8fafc;
  }
  .card{
    width:100%;max-width:420px;background:rgba(15,23,42,.94);
    border:1px solid rgba(99,102,241,.38);border-radius:24px;padding:24px;
    box-shadow:0 24px 60px rgba(0,0,0,.65);
  }
  .badge{
    display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:999px;
    background:rgba(99,102,241,.2);color:#a5b4fc;font-size:12px;font-weight:800;letter-spacing:.3px;
  }
  h1{font-size:21px;margin:12px 0 6px;font-weight:900;line-height:1.25}
  p{font-size:13.5px;color:#94a3b8;line-height:1.5;margin:0 0 18px}
  .qbox{
    padding:15px 16px;border-radius:16px;background:rgba(30,41,59,.88);
    border:1px solid rgba(148,163,184,.2);font-size:15px;font-weight:800;margin-bottom:14px;
  }
  .opts{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  button{
    padding:13px 12px;border-radius:14px;border:1.5px solid rgba(99,102,241,.45);
    background:rgba(30,41,59,.96);color:#fff;font-size:14px;font-weight:800;
    cursor:pointer;transition:.15s;
  }
  button:hover:not(:disabled){background:#4f46e5;border-color:#818cf8;transform:translateY(-1px)}
  button:disabled{opacity:.6;cursor:not-allowed}
  .ok{
    padding:18px 16px;border-radius:16px;background:rgba(16,185,129,.16);
    border:1px solid rgba(16,185,129,.45);color:#6ee7b7;font-weight:800;text-align:center;line-height:1.5;
  }
  .wait{
    padding:18px 16px;border-radius:16px;background:rgba(245,158,11,.14);
    border:1px solid rgba(245,158,11,.45);color:#fcd34d;font-weight:800;text-align:center;line-height:1.5;
  }
  .rej{
    padding:18px 16px;border-radius:16px;background:rgba(244,63,94,.16);
    border:1px solid rgba(244,63,94,.45);color:#fda4af;font-weight:800;text-align:center;line-height:1.5;
  }
  .err{margin-top:12px;color:#fda4af;font-size:13px;font-weight:700;text-align:center;min-height:18px}
  .foot{margin-top:16px;text-align:center;font-size:11.5px;color:#64748b}
</style>
</head>
<body>
<div class="card">
  <span class="badge">🛡️ ELISHA GUARD GATE</span>
  <h1 id="g-title">Human Verification</h1>
  <p id="g-sub">Complete this quick 5-second check. After verification, your request will be sent to the Owner for manual approval.</p>
  <div id="stage">
    <div class="qbox" id="q-text">Loading verification check...</div>
    <div class="opts" id="opts"></div>
    <div class="err" id="err"></div>
  </div>
  <div class="foot">Standalone Guard Gate · Powered by Elisha ✨</div>
</div>
<script>
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) { tg.ready(); tg.expand(); }

const qs = new URLSearchParams(location.search);
let chat_id = qs.get("chat_id") || "";
let user_id = qs.get("user_id") || "";
let sig = qs.get("sig") || "";
const init_data = tg ? (tg.initData || "") : "";

function showState(cls, htmlText) {
  document.getElementById("stage").innerHTML = `<div class="${cls}">${htmlText}</div>`;
}

async function boot() {
  try {
    const url = `/guard-gate/api/info?chat_id=${encodeURIComponent(chat_id)}&user_id=${encodeURIComponent(user_id)}&sig=${encodeURIComponent(sig)}`;
    const r = await fetch(url, {
      cache: "no-store",
      headers: init_data ? {"X-Telegram-Init-Data": init_data} : {}
    });
    const d = await r.json();
    if (!d.ok) {
      document.getElementById("q-text").textContent = d.error || "No active verification request found.";
      return;
    }
    chat_id = String(d.chat_id || chat_id);
    user_id = String(d.user_id || user_id);
    sig = String(d.sig || sig);
    document.getElementById("g-title").textContent = d.chat_title || "Group Verification";

    if (d.status === "approved") {
      showState("ok", "✅ Approved by Owner!<br/>You can open the group now.");
      return;
    }
    if (d.status === "verified") {
      showState("wait", "✅ Human Check Passed!<br/>Your request has been sent to the Owner for approval. Please wait for confirmation.");
      return;
    }
    if (d.status === "rejected") {
      showState("rej", "❌ Your join request was declined by the Owner.");
      return;
    }

    document.getElementById("q-text").textContent = d.challenge_q || "Select the correct option:";
    const box = document.getElementById("opts");
    box.innerHTML = "";
    (d.options || []).forEach(opt => {
      const b = document.createElement("button");
      b.textContent = opt;
      b.onclick = () => submitAns(opt, b);
      box.appendChild(b);
    });
  } catch (e) {
    document.getElementById("q-text").textContent = "Connection error — please reopen from bot DM.";
  }
}

async function submitAns(answer, btnEl) {
  const errEl = document.getElementById("err");
  errEl.textContent = "";
  const allBtns = Array.from(document.querySelectorAll("#opts button"));
  allBtns.forEach(b => b.disabled = true);
  try {
    const r = await fetch("/guard-gate/api/verify", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(init_data ? {"X-Telegram-Init-Data": init_data} : {})
      },
      body: JSON.stringify({chat_id, user_id, sig, answer, init_data})
    });
    const d = await r.json();
    if (d.ok) {
      showState(
        "wait",
        "✅ Verification Complete!<br/>Aapka human check pass ho gaya hai. Request Owner ko approval ke liye bhej di gayi hai!"
      );
      setTimeout(() => { if (tg) tg.close(); }, 2200);
    } else {
      errEl.textContent = "❌ " + (d.error || "Wrong answer, try again!");
      allBtns.forEach(b => b.disabled = false);
    }
  } catch (e) {
    errEl.textContent = "❌ Network error, please try again.";
    allBtns.forEach(b => b.disabled = false);
  }
}

boot();
</script>
</body>
</html>"""


def _json_resp(payload: dict[str, Any], status: int = 200) -> web.Response:
    return web.Response(
        text=json.dumps(payload, ensure_ascii=False),
        status=status,
        content_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


def _extract_verified_tg_user_id(init_data: str) -> int:
    """Verify Telegram WebApp initData HMAC-SHA256 using BOT_TOKEN and return user.id (or 0)."""
    raw = str(init_data or "").strip()
    bot_token = (os.getenv("BOT_TOKEN") or "").strip()
    if not raw or not bot_token:
        return 0
    try:
        pairs = dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))
        got_hash = pairs.pop("hash", "")
        if not got_hash:
            return 0
        data_check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs.keys()))
        secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc_hash, got_hash):
            return 0
        user_obj = json.loads(pairs.get("user") or "{}")
        return int(user_obj.get("id") or 0)
    except Exception:
        return 0


async def _resolve_guard_item(chat_id_raw: Any, user_id_raw: Any, sig_raw: Any, init_data: str) -> tuple[dict[str, Any] | None, str]:
    sig = str(sig_raw or "").strip()
    try:
        cid = int(chat_id_raw or 0)
        uid = int(user_id_raw or 0)
    except (TypeError, ValueError):
        cid, uid = 0, 0

    if cid and uid and sig and nms.verify_guard_token(cid, uid, sig):
        item = await asyncio.to_thread(nms.get_guard_queue_item, cid, uid)
        if item:
            item["sig"] = sig
            return item, ""
        return None, "Join request not found or already expired."

    tg_uid = _extract_verified_tg_user_id(init_data)
    if tg_uid > 0:
        if cid:
            item = await asyncio.to_thread(nms.get_guard_queue_item, cid, tg_uid)
        else:
            item = await asyncio.to_thread(nms.get_latest_guard_item_for_user, tg_uid)
        if item:
            item["sig"] = nms.sign_guard_token(int(item["chat_id"]), int(item["user_id"]))
            return item, ""
        return None, "No pending join verification request found for your account."

    return None, "Invalid or expired verification link. Please open via bot DM."


async def handle_guard_page(request: web.Request) -> web.Response:
    return web.Response(
        text=_GUARD_GATE_HTML,
        content_type="text/html",
        charset="utf-8",
        headers={"Cache-Control": "no-store"},
    )


async def handle_guard_health(request: web.Request) -> web.Response:
    return _json_resp({"ok": True, "service": "elisha-guard-standalone", "port": GUARD_PORT})


async def handle_guard_info(request: web.Request) -> web.Response:
    init_data = request.headers.get("X-Telegram-Init-Data") or request.query.get("init_data") or ""
    item, err = await _resolve_guard_item(
        request.query.get("chat_id"),
        request.query.get("user_id"),
        request.query.get("sig"),
        init_data,
    )
    if not item:
        return _json_resp({"ok": False, "error": err}, status=403 if "Invalid" in err else 404)

    return _json_resp({
        "ok": True,
        "chat_id": int(item["chat_id"]),
        "user_id": int(item["user_id"]),
        "sig": str(item.get("sig") or ""),
        "chat_title": str(item.get("chat_title") or "Group"),
        "challenge_q": str(item.get("challenge_q") or ""),
        "options": list(item.get("options") or []),
        "status": str(item.get("status") or "pending"),
    })


async def handle_guard_verify(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _json_resp({"ok": False, "error": "Invalid JSON body."}, status=400)

    init_data = str(body.get("init_data") or request.headers.get("X-Telegram-Init-Data") or "")
    item, err = await _resolve_guard_item(
        body.get("chat_id"),
        body.get("user_id"),
        body.get("sig"),
        init_data,
    )
    if not item:
        return _json_resp({"ok": False, "error": err}, status=403 if "Invalid" in err else 404)

    cid = int(item["chat_id"])
    uid = int(item["user_id"])
    cur_status = str(item.get("status") or "pending")
    if cur_status == "approved":
        return _json_resp({"ok": True, "status": "approved", "awaiting_owner": False})
    if cur_status == "verified":
        return _json_resp({"ok": True, "status": "verified", "awaiting_owner": True})
    if cur_status == "rejected":
        return _json_resp({"ok": False, "error": "Your request was declined by the Owner."}, status=403)

    ans = str(body.get("answer") or "").strip()
    if ans != str(item.get("challenge_ans") or "").strip():
        return _json_resp({"ok": False, "error": "Wrong answer — please tap the correct option!"}, status=400)

    # STRICT RULE: DO NOT AUTO-APPROVE! Mark verified & notify Owner for Approve / Reject decision.
    await asyncio.to_thread(nms.mark_guard_request_resolved, cid, uid, "verified", "miniapp_verified")

    if _BOT_APP_REF is not None and getattr(_BOT_APP_REF, "bot", None) is not None:
        try:
            from app.handlers.native_modes_pro import notify_owner_verified_join_request
            asyncio.create_task(
                notify_owner_verified_join_request(
                    _BOT_APP_REF.bot,
                    cid,
                    uid,
                    via="Guard Mini App Gate",
                    notify_user_dm=True,
                )
            )
        except Exception as exc:
            logger.warning("Guard Mini App owner notify failed: %s", exc)

    return _json_resp({"ok": True, "status": "verified", "awaiting_owner": True})


def create_standalone_guard_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/guard-gate", handle_guard_page)
    app.router.add_get("/guard-gate/", handle_guard_page)
    app.router.add_get("/guard", handle_guard_page)
    app.router.add_get("/guard/", handle_guard_page)
    app.router.add_get("/guard-gate/health", handle_guard_health)
    app.router.add_get("/guard-gate/api/info", handle_guard_info)
    app.router.add_post("/guard-gate/api/verify", handle_guard_verify)
    app.router.add_get("/api/v64/guard/info", handle_guard_info)
    app.router.add_post("/api/v64/guard/verify", handle_guard_verify)
    return app


async def start_standalone_guard_server(bot_app: Any = None, host: str = "127.0.0.1", port: int = GUARD_PORT) -> None:
    global _GUARD_RUNNER, _BOT_APP_REF
    if bot_app is not None:
        _BOT_APP_REF = bot_app
    if _GUARD_RUNNER is not None:
        return
    try:
        app = create_standalone_guard_app()
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, host, int(port))
        await site.start()
        _GUARD_RUNNER = runner
        print(f"🛡️ Standalone ELISHA Guard Gate Mini App LIVE on http://{host}:{port}/guard-gate", flush=True)
    except OSError as exc:
        logger.warning("Standalone Guard Gate server port %s bind skipped: %s", port, exc)
    except Exception as exc:
        logger.warning("Standalone Guard Gate server startup error: %s", exc)

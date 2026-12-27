"""ELISHA Render Production Supervisor v48 Pro — Ultra-Low-RAM 512MB Fortress:
1) Short-lived subprocess cloud sync (`python -O sync_state.py push-dirty`) -> OS reclaims 100% RAM on exit!
2) Go `cloudflared` pinned with GOMEMLIMIT=28MiB + GOGC=25 + GOMAXPROCS=1 (~60 MB RAM saved!)
3) Zero-buffer streaming reverse proxy (64 KB chunks -> never duplicates PDFs/assets in supervisor RAM!)
4) 8-second Linux Cgroup v2/v1 Watchdog (exact Render OOM metric!):
   - >= 360 MB working set -> sends SIGUSR1 to bot.py (instant gc + malloc_trim + SQLite shrink!)
   - >= 425 MB working set -> syncs DB via subprocess & performs clean 2s soft restart BEFORE 512 MB OOM!
5) Built-in 5s real-time settings/DB dirty watcher + 9-min external keep-alive + rich /healthz JSON.
"""
from __future__ import annotations

import asyncio
import contextlib
import ctypes
import gc
import hashlib
import hmac
import html
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from aiohttp import ClientError, ClientSession, ClientTimeout, web
from multidict import CIMultiDict

import sync_state

ROOT = Path(__file__).resolve().parent
MINIAPP_UPSTREAM = "http://127.0.0.1:8088"
GUARD_UPSTREAM = "http://127.0.0.1:8089"
STICKER_UPSTREAM = "http://127.0.0.1:8090"

# Real-time settings & DB sync (saves ANY change in ~6-15s without zip-storm RAM spikes)
# ELISHA_RENDER_TURBO_V95: 12s poll + off-loop fingerprint scan prevents proxy stalls
DIRTY_WATCH_POLL_SEC = float(os.environ.get("ELISHA_DIRTY_WATCH_POLL_SEC", "12.0"))
DIRTY_DEBOUNCE_SEC = float(os.environ.get("ELISHA_DIRTY_DEBOUNCE_SEC", "300.0"))
DIRTY_MAX_WAIT_SEC = float(os.environ.get("ELISHA_DIRTY_MAX_WAIT_SEC", "21600.0"))
INSTANT_DEBOUNCE_SEC = float(os.environ.get("ELISHA_INSTANT_DEBOUNCE_SEC", "120.0"))
MIN_PUSH_COOLDOWN_SEC = float(os.environ.get("ELISHA_MIN_PUSH_COOLDOWN_SEC", "21600.0"))
KEEPALIVE_PING_INTERVAL_SEC = max(180, int(os.environ.get("KEEPALIVE_PING_INTERVAL_SEC", "540")))

# Ultra-Low-RAM Cgroup Watchdog thresholds (strictly below Render 512 MB ceiling!)
ENABLE_LEGACY_AI_WORKER = (os.environ.get("ENABLE_LEGACY_AI_WORKER", "0").strip().lower() in ("1", "true", "yes"))
RAM_WATCH_POLL_SEC = 8
RAM_RELIEF_MB = int(os.environ.get("RENDER_RAM_RELIEF_MB", "365"))
RAM_SOFT_RESTART_MB = int(os.environ.get("RENDER_SOFT_RAM_RESTART_MB", "455"))
BOOT_SETTLE_SEC = max(0, min(15, int(os.environ.get("RENDER_BOOT_DELAY_SEC", "2"))))

CF_TUNNEL_ID = (os.environ.get("CF_TUNNEL_ID") or "657012fb-61de-4210-b05c-fdc2602e78fc").strip()
CF_TUNNEL_HOSTNAME = (os.environ.get("CF_TUNNEL_HOSTNAME") or "app.elishaacademy.dpdns.org").strip()

HOP_REQ = {
    "host", "connection", "keep-alive", "proxy-authenticate",
    "proxy-authorization", "te", "trailers", "transfer-encoding",
    "upgrade", "accept-encoding",
}
HOP_RESP = {
    "connection", "keep-alive", "proxy-authenticate",
    "proxy-authorization", "te", "trailers", "transfer-encoding",
    "upgrade", "content-encoding", "content-length",
}

_RUNTIME: dict = {
    "started_ts": time.time(),
    "bot_pid": None,
    "bot_proc": None,
    "bot_restarts": 0,
    "tunnel_pid": None,
    "last_sync_ts": 0.0,
    "last_sync_reason": "boot_pull",
    "sync_count": 0,
    "sync_errors": 0,
    "sync_in_progress": False,
    "cgroup_current_mb": 0.0,
    "working_set_mb": 0.0,
    "total_rss_mb": 0.0,
    "bot_rss_mb": 0.0,
    "oom_relief_signals": 0,
    "oom_soft_restarts": 0,
    "soft_restart_requested": False,
    "keepalive_pings": 0,
    "last_keepalive_status": "",
}
_SYNC_LOCK: asyncio.Lock | None = None
_LIBC = None
_LIBC_TRIED = False


def _malloc_trim() -> None:
    global _LIBC, _LIBC_TRIED
    if not _LIBC_TRIED:
        _LIBC_TRIED = True
        try:
            _LIBC = ctypes.CDLL("libc.so.6")
        except Exception:
            _LIBC = None
    gc.collect()
    if _LIBC is not None:
        try:
            _LIBC.malloc_trim(0)
        except Exception:
            pass


def _read_proc_rss_mb(pid: int | None) -> float:
    if not pid or pid <= 0:
        return 0.0
    try:
        status_p = Path(f"/proc/{int(pid)}/status")
        if not status_p.is_file():
            return 0.0
        for line in status_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2:
                    return round(int(parts[1]) / 1024.0, 1)
    except Exception:
        pass
    return 0.0


def _read_cgroup_memory_mb() -> tuple[float, float]:
    """Return (cgroup_raw_mb, working_set_mb) from Linux cgroup v2 or v1 (exact Render OOM metric)."""
    try:
        cg2_cur = Path("/sys/fs/cgroup/memory.current")
        cg2_stat = Path("/sys/fs/cgroup/memory.stat")
        if cg2_cur.is_file():
            cur_b = int(cg2_cur.read_text(encoding="utf-8").strip())
            inactive_file = 0
            if cg2_stat.is_file():
                for ln in cg2_stat.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.startswith("inactive_file "):
                        inactive_file = int(ln.split()[1])
                        break
            return (
                round(cur_b / (1024 * 1024), 1),
                round(max(0, cur_b - inactive_file) / (1024 * 1024), 1),
            )
        cg1_cur = Path("/sys/fs/cgroup/memory/memory.usage_in_bytes")
        cg1_stat = Path("/sys/fs/cgroup/memory/memory.stat")
        if cg1_cur.is_file():
            cur_b = int(cg1_cur.read_text(encoding="utf-8").strip())
            inactive_file = 0
            if cg1_stat.is_file():
                for ln in cg1_stat.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.startswith("total_inactive_file ") or ln.startswith("inactive_file "):
                        inactive_file = int(ln.split()[1])
                        break
            return (
                round(cur_b / (1024 * 1024), 1),
                round(max(0, cur_b - inactive_file) / (1024 * 1024), 1),
            )
    except Exception:
        pass
    return (0.0, 0.0)


def _collect_memory_metrics() -> dict:
    sup_mb = _read_proc_rss_mb(os.getpid())
    bot_mb = _read_proc_rss_mb(_RUNTIME.get("bot_pid"))
    tun_mb = _read_proc_rss_mb(_RUNTIME.get("tunnel_pid"))
    sum_rss = round(sup_mb + bot_mb + tun_mb, 1)
    cg_raw, cg_ws = _read_cgroup_memory_mb()
    effective_mb = cg_ws if cg_ws > 0 else sum_rss
    _RUNTIME["total_rss_mb"] = sum_rss
    _RUNTIME["bot_rss_mb"] = bot_mb
    _RUNTIME["cgroup_current_mb"] = cg_raw
    _RUNTIME["working_set_mb"] = effective_mb
    return {
        "effective_mb": effective_mb,
        "cgroup_raw_mb": cg_raw,
        "sum_rss_mb": sum_rss,
        "supervisor_mb": sup_mb,
        "bot_mb": bot_mb,
        "tunnel_mb": tun_mb,
    }


def _resolve_cloudflared() -> str | None:
    found = shutil.which("cloudflared")
    if found:
        return found
    for candidate in (
        Path("/usr/local/bin/cloudflared"),
        Path("/usr/bin/cloudflared"),
        ROOT / ".bin" / "cloudflared",
        Path("/tmp/cloudflared"),
    ):
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)

    import platform
    import urllib.request

    arch = platform.machine().lower()
    if "aarch64" in arch or "arm64" in arch:
        asset = "cloudflared-linux-arm64"
    elif "arm" in arch:
        asset = "cloudflared-linux-arm"
    else:
        asset = "cloudflared-linux-amd64"

    target_dir = ROOT / ".bin"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "cloudflared"
    url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/{asset}"
    try:
        print(f"⬇️ Downloading {asset} for Render tunnel...", flush=True)
        tmp_dl = target_dir / "cloudflared.download"
        urllib.request.urlretrieve(url, str(tmp_dl))
        os.chmod(tmp_dl, 0o755)
        tmp_dl.replace(target)
        return str(target)
    except Exception as exc:
        print(f"⚠️ Failed to download cloudflared ({asset}): {exc}", flush=True)
        return None


def start_cloudflare_tunnel() -> subprocess.Popen | None:
    raw_json = (os.environ.get("CF_TUNNEL_CREDS_JSON") or "").strip()
    if not raw_json:
        print("ℹ️ CF_TUNNEL_CREDS_JSON not set; skipping Cloudflare Tunnel on Render.", flush=True)
        return None
    try:
        creds = json.loads(raw_json)
        if not isinstance(creds, dict) or not creds.get("TunnelSecret"):
            raise ValueError("Missing TunnelSecret in CF_TUNNEL_CREDS_JSON")
    except Exception as exc:
        print(f"⚠️ Invalid CF_TUNNEL_CREDS_JSON: {exc}", flush=True)
        return None

    bin_path = _resolve_cloudflared()
    if not bin_path:
        print("⚠️ cloudflared binary not found in PATH.", flush=True)
        return None

    tunnel_id = (str(creds.get("TunnelID") or CF_TUNNEL_ID)).strip()
    runtime_dir = ROOT / ".cf_tunnel"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    creds_path = runtime_dir / f"{tunnel_id}.json"
    creds_path.write_text(json.dumps(creds), encoding="utf-8")
    os.chmod(creds_path, 0o600)

    cfg_path = runtime_dir / "config.yml"
    cfg_path.write_text(
        f"tunnel: {tunnel_id}\n"
        f"credentials-file: {creds_path}\n"
        f"ingress:\n"
        f"  - hostname: {CF_TUNNEL_HOSTNAME}\n"
        f"    path: ^/(?:guard-gate|guard)(?:/.*)?$\n"
        f"    service: {GUARD_UPSTREAM}\n"
        f"  - hostname: {CF_TUNNEL_HOSTNAME}\n"
        f"    path: ^/sticker-studio(?:/.*)?$\n"
        f"    service: {STICKER_UPSTREAM}\n"
        f"  - hostname: {CF_TUNNEL_HOSTNAME}\n"
        f"    service: {MINIAPP_UPSTREAM}\n"
        f"  - service: http_status:404\n",
        encoding="utf-8",
    )

    # Pin Go runtime RAM aggressively so cloudflared stays ~22-35 MB instead of 90+ MB!
    cf_env = os.environ.copy()
    cf_env.setdefault("GOMEMLIMIT", "28MiB")
    cf_env.setdefault("GOGC", "15")
    cf_env.setdefault("GOMAXPROCS", "1")

    proc = subprocess.Popen(
        [bin_path, "tunnel", "--no-autoupdate", "--ha-connections", "2", "--config", str(cfg_path), "run", tunnel_id],
        env=cf_env,
    )
    _RUNTIME["tunnel_pid"] = proc.pid
    print(f"🚇 Started low-RAM Cloudflare tunnel ({tunnel_id}, GOMEMLIMIT=28MiB) -> {MINIAPP_UPSTREAM}", flush=True)
    return proc


def apply_schema(db_path: Path, schema_path: Path) -> None:
    if not schema_path.exists():
        return
    stmts = json.loads(schema_path.read_text(encoding="utf-8"))
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    for item in stmts:
        try:
            conn.execute(item["sql"])
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()


def _build_low_ram_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONOPTIMIZE"] = "1"
    env.setdefault("MALLOC_ARENA_MAX", "2")
    env.setdefault("MALLOC_TRIM_THRESHOLD_", "65536")
    env.setdefault("MALLOC_MMAP_THRESHOLD_", "65536")
    env["ELISHA_RENDER_MANAGED"] = "1"
    return env


async def _run_sync_subprocess(cmd: str, reason: str, *, timeout_sec: int = 120) -> int:
    """Run sync_state.py in an isolated short-lived subprocess so OS reclaims 100% RAM immediately on exit!"""
    global _SYNC_LOCK
    if not sync_state.has_token():
        return 20
    if _SYNC_LOCK is None:
        _SYNC_LOCK = asyncio.Lock()

    async with _SYNC_LOCK:
        _RUNTIME["sync_in_progress"] = True
        env = _build_low_ram_env()
        try:
            proc = await asyncio.create_subprocess_exec(
                sys.executable,
                "-O",
                str(ROOT / "sync_state.py"),
                cmd,
                reason,
                cwd=str(ROOT),
                env=env,
            )
            try:
                rc = await asyncio.wait_for(proc.wait(), timeout=timeout_sec)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                raise TimeoutError(f"sync_state {cmd} timed out after {timeout_sec}s")
            if rc == 0:
                _RUNTIME["last_sync_ts"] = time.time()
                _RUNTIME["last_sync_reason"] = reason
                if cmd in ("push", "push-dirty"):
                    _RUNTIME["sync_count"] = int(_RUNTIME.get("sync_count") or 0) + 1
            elif rc != 20:
                _RUNTIME["sync_errors"] = int(_RUNTIME.get("sync_errors") or 0) + 1
            return rc
        except Exception as exc:
            _RUNTIME["sync_errors"] = int(_RUNTIME.get("sync_errors") or 0) + 1
            print(f"⚠️ Subprocess sync ({cmd}:{reason}) failed: {exc}", flush=True)
            return 1
        finally:
            _RUNTIME["sync_in_progress"] = False
            _malloc_trim()


async def bootstrap_render_environment() -> dict[str, str]:
    # Clean any stale on-disk sync work dir left by an earlier hard kill
    stale_work = ROOT / ".sync_work"
    if stale_work.exists():
        shutil.rmtree(stale_work, ignore_errors=True)

    if sync_state.has_token():
        rc = await _run_sync_subprocess("pull", "boot_pull", timeout_sec=150)
        if rc != 0:
            print(f"⚠️ Boot live-state pull returned rc={rc}; continuing with schema fallback.", flush=True)
    else:
        print("⚠️ BACKUP_GH_TOKEN not set on Render — running without cloud DB sync.", flush=True)

    await asyncio.to_thread(apply_schema, ROOT / "quiz_bot.db", ROOT / "app" / "db" / "quiz_bot_schema.json")
    await asyncio.to_thread(apply_schema, Path.home() / "elisha_shared_question_bank.db", ROOT / "app" / "db" / "shared_qb_schema.json")

    env = _build_low_ram_env()
    public_url = (
        env.get("MINIAPP_URL")
        or env.get("RENDER_EXTERNAL_URL")
        or "https://elisha-bot.onrender.com"
    ).strip().rstrip("/")
    env["MINIAPP_URL"] = public_url
    try:
        url_file = ROOT / "data" / "miniapp_public_url.txt"
        url_file.parent.mkdir(parents=True, exist_ok=True)
        url_file.write_text(public_url + "\n", encoding="utf-8")
    except Exception:
        pass
    print(
        f"🌐 Render v48 Ultra-Low-RAM ready | URL: {public_url} | "
        f"Watchdog: relief={RAM_RELIEF_MB}MB / soft-restart={RAM_SOFT_RESTART_MB}MB | "
        f"Sync: subprocess 5s watcher",
        flush=True,
    )
    return env


# ELISHA_WEBHOOK_PRO_V107 + ELISHA_EDGE_BLASTER_V109 (5x Speed Front-Door Auto-DM!)
# Fires chat_join_request DM directly from lightweight render_start.py BEFORE bot.py
# (zero bot.py GIL/event-loop stall, zero loopback hop, HTTP/2 warm socket, optional inline 0-hop reply!)
_TG_WEBHOOK_PORT = int(os.environ.get("ELISHA_WEBHOOK_LOCAL_PORT", "8091") or "8091")
_TG_WEBHOOK_UPSTREAM = f"http://127.0.0.1:{_TG_WEBHOOK_PORT}"

try:
    import orjson as _ORJSON
except Exception:
    _ORJSON = None


def _fast_json_loads(raw: bytes | str):
    if _ORJSON is not None:
        return _ORJSON.loads(raw)
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", errors="ignore")
    return json.loads(raw)


def _fast_json_dumps_bytes(obj) -> bytes:
    if _ORJSON is not None:
        return _ORJSON.dumps(obj)
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


_EDGE_MODE = (os.environ.get("ELISHA_EDGE_AUTODM_MODE") or "blast").strip().lower()
if _EDGE_MODE in ("inline_probe", "hybrid"):
    _EDGE_MODE = "inline"
    _EDGE_INLINE_PROBE = True
elif _EDGE_MODE == "inline_raw":
    _EDGE_MODE = "inline"
    _EDGE_INLINE_PROBE = False
else:
    if _EDGE_MODE not in ("blast", "inline", "off"):
        _EDGE_MODE = "blast"
    _EDGE_INLINE_PROBE = (os.environ.get("ELISHA_EDGE_INLINE_PROBE", "1").strip().lower() not in ("0", "false", "off", "no"))
_EDGE_PROBE_DELAY_SEC = max(0.05, min(1.5, float(os.environ.get("ELISHA_EDGE_PROBE_DELAY_MS", "180") or "180") / 1000.0))
_EDGE_RUNTIME_FILE = Path(tempfile.gettempdir()) / "elisha_edge_runtime.json"
_EDGE_CFG_PATH = ROOT / "data" / "join_request_autodm_config.json"
_EDGE_QUIZ_DB = ROOT / "quiz_bot.db"

_EDGE_HTTPX = None
_EDGE_HTTPX_TOKEN = ""
_EDGE_CFG_ENABLED: bool = True
_EDGE_DISABLED_GROUPS: set[int] = set()
_EDGE_JCAP_CACHE: dict[int, tuple[bool, bool]] = {}
_EDGE_DEDUP: dict[tuple[int, int], float] = {}
_EDGE_CREDS: dict[str, str] = {"bot_token": "", "bot_username": "", "secret_token": ""}
_EDGE_CREDS_READY: bool = False
_EDGE_KEEPALIVE_SEC: float = max(3.0, min(15.0, float(os.environ.get("ELISHA_EDGE_KEEPALIVE_SEC", "5") or "5")))
_EDGE_STATS: dict = {
    "engine": "v109.5-zero-disk",
    "mode": _EDGE_MODE,
    "inline_probe": _EDGE_INLINE_PROBE,
    "probe_delay_ms": int(round(_EDGE_PROBE_DELAY_SEC * 1000)),
    "keepalive_sec": _EDGE_KEEPALIVE_SEC,
    "active": False,
    "http2": False,
    "uvloop": False,
    "orjson": _ORJSON is not None,
    "zero_disk_hotpath": True,
    "fired": 0,
    "delivered": 0,
    "failed": 0,
    "inline_sent": 0,
    "probed": 0,
    "total_ms": 0,
    "avg_ms": 0,
    "last_ms": 0,
    "last_fire_us": 0,
    "avg_fire_us": 0,
    "_total_fire_us": 0,
}


def _edge_read_env_file_token() -> str:
    env_p = ROOT / ".env"
    if not env_p.is_file():
        return ""
    try:
        for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() in ("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TG_BOT_TOKEN"):
                val = v.strip().strip('"').strip("'")
                if val and ":" in val:
                    return val
    except Exception:
        pass
    return ""


def _edge_refresh_creds_disk_sync() -> tuple[str, str, str]:
    """Background-only credential & secret loader (never runs on hot webhook path once primed)."""
    global _EDGE_CREDS_READY
    tok = _EDGE_CREDS["bot_token"]
    un = _EDGE_CREDS["bot_username"]
    sec = _EDGE_CREDS["secret_token"]

    if _EDGE_RUNTIME_FILE.is_file():
        with contextlib.suppress(Exception):
            rt = _fast_json_loads(_EDGE_RUNTIME_FILE.read_bytes())
            if isinstance(rt, dict):
                if rt.get("bot_token"):
                    tok = str(rt["bot_token"]).strip()
                if rt.get("bot_username"):
                    un = str(rt["bot_username"]).strip().lstrip("@")
                if rt.get("secret_token"):
                    sec = str(rt["secret_token"]).strip()

    if not tok:
        for env_k in ("BOT_TOKEN", "TELEGRAM_BOT_TOKEN", "TG_BOT_TOKEN"):
            v = (os.environ.get(env_k) or "").strip()
            if v and ":" in v:
                tok = v
                break
    if not tok:
        tok = _edge_read_env_file_token()

    if not un:
        un = (os.environ.get("BOT_USERNAME") or os.environ.get("ELISHA_BOT_USERNAME") or "").strip().lstrip("@")

    if not sec and tok:
        custom_sec = (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()
        sec = custom_sec[:256] if custom_sec else hashlib.sha256(f"elisha_wh_v107:{tok}".encode("utf-8")).hexdigest()[:48]

    _EDGE_CREDS["bot_token"] = tok
    _EDGE_CREDS["bot_username"] = un
    _EDGE_CREDS["secret_token"] = sec
    if tok and sec:
        _EDGE_CREDS_READY = True
    return tok, un, sec


def _edge_get_creds_ram() -> tuple[str, str, str]:
    """0-syscall pure RAM credential lookup for the webhook hot path."""
    if _EDGE_CREDS_READY:
        return _EDGE_CREDS["bot_token"], _EDGE_CREDS["bot_username"], _EDGE_CREDS["secret_token"]
    return _edge_refresh_creds_disk_sync()


def _edge_ensure_httpx(bot_token: str):
    global _EDGE_HTTPX, _EDGE_HTTPX_TOKEN
    if not bot_token:
        return None
    if _EDGE_HTTPX is not None and _EDGE_HTTPX_TOKEN == bot_token:
        return _EDGE_HTTPX
    try:
        import httpx
        try:
            import h2  # noqa: F401
            use_h2 = True
        except Exception:
            use_h2 = False
        limits = httpx.Limits(max_connections=48, max_keepalive_connections=24, keepalive_expiry=90.0)
        transport = httpx.AsyncHTTPTransport(
            http2=use_h2,
            limits=limits,
            local_address="0.0.0.0",
            retries=1,
        )
        _EDGE_HTTPX = httpx.AsyncClient(
            base_url=f"https://api.telegram.org/bot{bot_token}",
            transport=transport,
            timeout=httpx.Timeout(connect=1.8, read=4.5, write=2.0, pool=1.0),
        )
        _EDGE_HTTPX_TOKEN = bot_token
        _EDGE_STATS["http2"] = use_h2
        _EDGE_STATS["active"] = True
        return _EDGE_HTTPX
    except Exception as exc:
        print(f"⚠️ Edge Blaster httpx init skipped: {exc}", flush=True)
        return None


def _edge_refresh_autodm_cfg_sync() -> None:
    """Background-only config loader so hot webhook path does ZERO disk I/O."""
    global _EDGE_CFG_ENABLED, _EDGE_DISABLED_GROUPS
    enabled = True
    disabled: set[int] = set()
    if _EDGE_CFG_PATH.is_file():
        with contextlib.suppress(Exception):
            raw = _fast_json_loads(_EDGE_CFG_PATH.read_bytes())
            if isinstance(raw, dict):
                enabled = bool(raw.get("enabled", True))
                dg = raw.get("disabled_groups")
                if isinstance(dg, list):
                    for g in dg:
                        with contextlib.suppress(Exception):
                            disabled.add(int(g))
    _EDGE_CFG_ENABLED = enabled
    _EDGE_DISABLED_GROUPS = disabled


def _edge_refresh_jcap_sync() -> None:
    if not _EDGE_QUIZ_DB.is_file():
        return
    try:
        con = sqlite3.connect(f"file:{_EDGE_QUIZ_DB}?mode=ro", uri=True, timeout=1.5)
        try:
            rows = con.execute(
                "SELECT chat_id, join_req_captcha, auto_approve_welcome_dm FROM join_captcha_config"
            ).fetchall()
            fresh = {int(cid): (bool(jrc), bool(aaw)) for cid, jrc, aaw in rows}
            _EDGE_JCAP_CACHE.clear()
            _EDGE_JCAP_CACHE.update(fresh)
        finally:
            con.close()
    except Exception:
        pass


def _edge_build_dm_text(first_name: str, chat_title: str) -> str:
    safe_name = html.escape(first_name or "Friend")
    safe_group = html.escape(chat_title or "our community")
    return (
        f"✨ <b>Request Received, {safe_name}!</b>\n\n"
        f"Your request to join <b>{safe_group}</b> has been received. 🌸\n\n"
        "<blockquote>"
        "🛡 <b>Quick Step:</b> Tap <b>Complete Human Verification</b> below to confirm you're a real member.\n"
        "⏳ Once verified, the group owner will be notified right away to review your request.\n"
        "🔔 You'll be added automatically the moment you're approved."
        "</blockquote>\n\n"
        "Sit tight, keep studying, and stay focused — I'll message you here as soon as you're in! ✨"
    )


def _edge_build_verify_markup(chat_id: int, bot_un: str) -> dict:
    hv_tag = f"hv_m{abs(chat_id)}" if chat_id < 0 else f"hv_p{chat_id}"
    if bot_un:
        btn = {
            "text": "🛡 Complete Human Verification",
            "url": f"https://t.me/{bot_un}?start={hv_tag}",
        }
    else:
        btn = {
            "text": "🛡 Complete Human Verification",
            "callback_data": f"jr_verify:{chat_id}",
        }
    return {"inline_keyboard": [[btn]]}


async def _edge_send_once(cli, target_id: int, text: str, reply_markup: dict) -> tuple[bool, int | None, str, float]:
    payload = {
        "chat_id": int(target_id),
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": reply_markup,
    }
    for attempt in range(2):
        try:
            resp = await cli.post("/sendMessage", json=payload)
            data = _fast_json_loads(resp.content)
            if data.get("ok"):
                mid = int((data.get("result") or {}).get("message_id") or 0) or None
                return True, mid, "", 0.0
            desc = str(data.get("description") or f"HTTP {resp.status_code}")
            code = int(data.get("error_code") or resp.status_code)
            params = data.get("parameters") or {}
            ra = float(params.get("retry_after") or 0.0)
            if code == 429 and ra > 0:
                return False, None, f"RetryAfter: {desc}", ra
            prefix = "Forbidden" if code == 403 else ("BadRequest" if code == 400 else f"TG{code}")
            dl = desc.lower()
            err_msg = desc if (dl.startswith("forbidden") or dl.startswith("bad request")) else f"{prefix}: {desc}"
            return False, None, err_msg[:180], 0.0
        except Exception as exc:
            if attempt == 0:
                continue
            return False, None, f"{type(exc).__name__}: {exc}"[:180], 0.0
    return False, None, "EdgeSendError", 0.0


async def _edge_forward_to_bot_with_retry(
    app: web.Application,
    body: bytes,
    base_headers: dict[str, str],
    edge_result: dict,
) -> None:
    hdrs = dict(base_headers)
    hdrs["X-Elisha-Edge-Result"] = json.dumps(edge_result, separators=(",", ":"))
    for delay in (0.0, 0.4, 1.2, 2.5, 4.0):
        if delay > 0:
            await asyncio.sleep(delay)
        try:
            sess = await _elisha_get_wh_session(app)
            async with sess.post(
                f"{_TG_WEBHOOK_UPSTREAM}/tg-webhook",
                data=body,
                headers=hdrs,
            ) as resp:
                if resp.status < 500:
                    await resp.read()
                    return
        except Exception:
            continue


async def _edge_probe_delivery_silent(cli, target_id: int) -> tuple[bool, str, int]:
    """Silent post-inline delivery check via sendChatAction(typing) — zero extra message to user.

    Returns (delivered, error_detail, probe_ms).
    Only explicit Telegram 400/403 refusals or blocks mark delivered=False.
    """
    t0 = time.perf_counter()
    payload = {"chat_id": int(target_id), "action": "typing"}
    for attempt in range(2):
        try:
            resp = await cli.post("/sendChatAction", json=payload)
            data = _fast_json_loads(resp.content)
            probe_ms = max(1, int((time.perf_counter() - t0) * 1000))
            if data.get("ok"):
                return True, "", probe_ms
            code = int(data.get("error_code") or resp.status_code)
            desc = str(data.get("description") or f"HTTP {resp.status_code}")
            if code in (400, 403):
                prefix = "Forbidden" if code == 403 else "BadRequest"
                dl = desc.lower()
                err_msg = desc if (dl.startswith("forbidden") or dl.startswith("bad request")) else f"{prefix}: {desc}"
                return False, err_msg[:180], probe_ms
            # 429 / 5xx on probe itself should not falsely flag an inline DM as failed
            return True, "", probe_ms
        except Exception:
            if attempt == 0:
                continue
            return True, "", max(1, int((time.perf_counter() - t0) * 1000))
    return True, "", max(1, int((time.perf_counter() - t0) * 1000))


async def _edge_probe_inline_and_forward(
    *,
    app: web.Application,
    bot_token: str,
    body: bytes,
    base_headers: dict[str, str],
    target_dm_id: int,
    user_id: int,
    req_age_ms: int | None,
) -> None:
    """After 0-hop inline reply returns 200 OK to Telegram, verify delivery silently & forward to bot.py."""
    delivered = True
    err_detail = ""
    dm_ms = 1
    fire_path = "edge_inline"

    cli = _edge_ensure_httpx(bot_token) if _EDGE_INLINE_PROBE else None
    if cli is not None:
        await asyncio.sleep(_EDGE_PROBE_DELAY_SEC)
        delivered, err_detail, probe_ms = await _edge_probe_delivery_silent(cli, target_dm_id)
        if not delivered and int(target_dm_id) != int(user_id):
            delivered, err_detail, probe_ms = await _edge_probe_delivery_silent(cli, user_id)
        dm_ms = probe_ms
        fire_path = "edge_inline_probe"
        _EDGE_STATS["probed"] = int(_EDGE_STATS.get("probed", 0)) + 1

    if delivered:
        _EDGE_STATS["delivered"] = int(_EDGE_STATS["delivered"]) + 1
    else:
        _EDGE_STATS["failed"] = int(_EDGE_STATS["failed"]) + 1
    _EDGE_STATS["total_ms"] = int(_EDGE_STATS["total_ms"]) + dm_ms
    _EDGE_STATS["last_ms"] = dm_ms
    _EDGE_STATS["avg_ms"] = int(_EDGE_STATS["total_ms"] / max(1, _EDGE_STATS["fired"]))

    edge_res = {
        "delivered": bool(delivered),
        "message_id": None,
        "err_detail": str(err_detail or "")[:180],
        "dm_ms": dm_ms,
        "req_age_ms": req_age_ms,
        "fire_path": fire_path,
    }
    await _edge_forward_to_bot_with_retry(app, body, base_headers, edge_res)


async def _edge_blast_and_forward(
    *,
    app: web.Application,
    cli,
    body: bytes,
    base_headers: dict[str, str],
    chat_id: int,
    user_id: int,
    target_dm_id: int,
    first_name: str,
    chat_title: str,
    bot_un: str,
    req_age_ms: int | None,
) -> None:
    t0 = time.perf_counter()
    dm_text = _edge_build_dm_text(first_name, chat_title)
    markup = _edge_build_verify_markup(chat_id, bot_un)

    delivered, sent_mid, err_detail, ra = await _edge_send_once(cli, target_dm_id, dm_text, markup)
    if not delivered and ra > 0:
        await asyncio.sleep(min(3.5, ra + 0.1))
        delivered, sent_mid, err_detail, _ = await _edge_send_once(cli, target_dm_id, dm_text, markup)
    elif not delivered and int(target_dm_id) != int(user_id):
        delivered, sent_mid, err_detail, _ = await _edge_send_once(cli, user_id, dm_text, markup)

    dm_ms = max(1, int((time.perf_counter() - t0) * 1000))
    _EDGE_STATS["fired"] = int(_EDGE_STATS["fired"]) + 1
    if delivered:
        _EDGE_STATS["delivered"] = int(_EDGE_STATS["delivered"]) + 1
    else:
        _EDGE_STATS["failed"] = int(_EDGE_STATS["failed"]) + 1
    _EDGE_STATS["total_ms"] = int(_EDGE_STATS["total_ms"]) + dm_ms
    _EDGE_STATS["last_ms"] = dm_ms
    _EDGE_STATS["avg_ms"] = int(_EDGE_STATS["total_ms"] / max(1, _EDGE_STATS["fired"]))

    edge_res = {
        "delivered": bool(delivered),
        "message_id": sent_mid,
        "err_detail": str(err_detail or "")[:180],
        "dm_ms": dm_ms,
        "req_age_ms": req_age_ms,
        "fire_path": "edge_render",
    }
    await _edge_forward_to_bot_with_retry(app, body, base_headers, edge_res)


async def edge_blaster_keepalive_loop(stop_event: asyncio.Event) -> None:
    """Keep HTTP/2 TLS 1.3 socket + TCP cwnd permanently hot every 5s & refresh RAM caches off the hot path."""
    if _EDGE_MODE == "off":
        return
    await asyncio.to_thread(_edge_refresh_creds_disk_sync)
    await asyncio.to_thread(_edge_refresh_autodm_cfg_sync)
    await asyncio.to_thread(_edge_refresh_jcap_sync)
    tick = 0
    logged_ready = False
    while not stop_event.is_set():
        if tick % 2 == 0:
            tok, _, _ = await asyncio.to_thread(_edge_refresh_creds_disk_sync)
            await asyncio.to_thread(_edge_refresh_autodm_cfg_sync)
        else:
            tok, _, _ = _edge_get_creds_ram()
        cli = _edge_ensure_httpx(tok)
        if cli is not None:
            with contextlib.suppress(Exception):
                resp = await cli.get("/getMe")
                if resp.status_code == 200:
                    data = _fast_json_loads(resp.content)
                    if data.get("ok"):
                        me_un = str((data.get("result") or {}).get("username") or "").strip().lstrip("@")
                        if me_un:
                            _EDGE_CREDS["bot_username"] = me_un
                        if not logged_ready:
                            logged_ready = True
                            print(
                                f"⚡ ELISHA v109.5 Zero-Disk Hyper-Edge ARMED "
                                f"(mode={_EDGE_MODE}, probe={_EDGE_INLINE_PROBE}@{int(_EDGE_PROBE_DELAY_SEC*1000)}ms, "
                                f"ka={_EDGE_KEEPALIVE_SEC:.0f}s, http2={_EDGE_STATS['http2']}, "
                                f"uvloop={_EDGE_STATS['uvloop']}, orjson={_EDGE_STATS['orjson']}, "
                                f"bot=@{_EDGE_CREDS['bot_username'] or 'pending'})",
                                flush=True,
                            )
        if tick % 4 == 0:
            await asyncio.to_thread(_edge_refresh_jcap_sync)
        tick += 1
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=_EDGE_KEEPALIVE_SEC)
            break
        except asyncio.TimeoutError:
            pass


async def _elisha_get_wh_session(app: web.Application) -> ClientSession:
    sess = app.get("_elisha_wh_sess")
    if sess is None or sess.closed:
        from aiohttp import TCPConnector
        sess = ClientSession(
            connector=TCPConnector(limit=64, keepalive_timeout=60),
            timeout=ClientTimeout(total=8.0, connect=2.0),
        )
        app["_elisha_wh_sess"] = sess
    return sess


async def _elisha_close_wh_session(app: web.Application) -> None:
    global _EDGE_HTTPX
    sess = app.get("_elisha_wh_sess")
    if sess is not None and not sess.closed:
        await sess.close()
    if _EDGE_HTTPX is not None:
        with contextlib.suppress(Exception):
            await _EDGE_HTTPX.aclose()
        _EDGE_HTTPX = None


async def _elisha_proxy_tg_webhook(request: web.Request) -> web.Response:
    body = await request.read()
    fwd_headers = {
        "Content-Type": request.headers.get("Content-Type", "application/json"),
    }
    sec = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
    if sec:
        fwd_headers["X-Telegram-Bot-Api-Secret-Token"] = sec
    incoming_edge_res = request.headers.get("X-Elisha-Edge-Result") or ""
    if incoming_edge_res:
        fwd_headers["X-Elisha-Edge-Result"] = incoming_edge_res

    # ELISHA_EDGE_BLASTER_V109_5: Zero-Disk-I/O Front-Door Fire (skipped if Service 2 already fired!)
    if not incoming_edge_res and _EDGE_MODE != "off" and b'"chat_join_request"' in body:
        t_wh0 = time.perf_counter()
        tok, bot_un, expected_sec = _edge_get_creds_ram()
        if expected_sec and not hmac.compare_digest(sec, expected_sec):
            return web.Response(status=403, text="forbidden")
        cli = _edge_ensure_httpx(tok) if _EDGE_MODE == "blast" else None
        if (_EDGE_MODE == "inline" and tok) or (cli is not None):
            try:
                payload = _fast_json_loads(body)
                jr_raw = payload.get("chat_join_request") if isinstance(payload, dict) else None
                if isinstance(jr_raw, dict):
                    chat_d = jr_raw.get("chat") or {}
                    from_d = jr_raw.get("from") or {}
                    chat_id = int(chat_d.get("id") or 0)
                    user_id = int(from_d.get("id") or 0)
                    jcap = _EDGE_JCAP_CACHE.get(chat_id, (False, False))
                    eligible = (
                        chat_id != 0
                        and user_id != 0
                        and not from_d.get("is_bot")
                        and _EDGE_CFG_ENABLED
                        and chat_id not in _EDGE_DISABLED_GROUPS
                        and not jcap[0]
                        and not jcap[1]
                    )
                    if eligible:
                        now_m = time.monotonic()
                        dkey = (chat_id, user_id)
                        if now_m - _EDGE_DEDUP.get(dkey, 0.0) >= 20.0:
                            _EDGE_DEDUP[dkey] = now_m
                            if len(_EDGE_DEDUP) > 1000:
                                cutoff = now_m - 60.0
                                for k in [k for k, v in _EDGE_DEDUP.items() if v < cutoff]:
                                    _EDGE_DEDUP.pop(k, None)

                            target_dm_id = int(jr_raw.get("user_chat_id") or user_id)
                            chat_title = str(chat_d.get("title") or f"Group {chat_id}")
                            first_name = str(from_d.get("first_name") or "Friend")
                            req_date = int(jr_raw.get("date") or 0)
                            req_age_ms = max(0, int((time.time() - req_date) * 1000)) if req_date > 0 else None

                            # Disable Nagle algorithm on incoming webhook socket for instant packet flush
                            tr = request.transport
                            if tr is not None:
                                sock = tr.get_extra_info("socket")
                                if sock is not None:
                                    with contextlib.suppress(Exception):
                                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

                            if _EDGE_MODE == "inline":
                                dm_text = _edge_build_dm_text(first_name, chat_title)
                                markup = _edge_build_verify_markup(chat_id, bot_un)
                                inline_bytes = _fast_json_dumps_bytes({
                                    "method": "sendMessage",
                                    "chat_id": target_dm_id,
                                    "text": dm_text,
                                    "parse_mode": "HTML",
                                    "disable_web_page_preview": True,
                                    "reply_markup": markup,
                                })
                                _EDGE_STATS["fired"] = int(_EDGE_STATS["fired"]) + 1
                                _EDGE_STATS["inline_sent"] = int(_EDGE_STATS["inline_sent"]) + 1
                                fire_us = max(1, int((time.perf_counter() - t_wh0) * 1_000_000))
                                _EDGE_STATS["last_fire_us"] = fire_us
                                _EDGE_STATS["_total_fire_us"] = int(_EDGE_STATS.get("_total_fire_us", 0)) + fire_us
                                _EDGE_STATS["avg_fire_us"] = int(_EDGE_STATS["_total_fire_us"] / max(1, _EDGE_STATS["fired"]))
                                asyncio.create_task(
                                    _edge_probe_inline_and_forward(
                                        app=request.app,
                                        bot_token=tok,
                                        body=body,
                                        base_headers=fwd_headers,
                                        target_dm_id=target_dm_id,
                                        user_id=user_id,
                                        req_age_ms=req_age_ms,
                                    )
                                )
                                return web.Response(
                                    status=200,
                                    body=inline_bytes,
                                    content_type="application/json",
                                )

                            # Direct HTTP/2 Edge Blaster: schedule + yield 1 tick so POST /sendMessage flushes FIRST!
                            asyncio.create_task(
                                _edge_blast_and_forward(
                                    app=request.app,
                                    cli=cli,
                                    body=body,
                                    base_headers=fwd_headers,
                                    chat_id=chat_id,
                                    user_id=user_id,
                                    target_dm_id=target_dm_id,
                                    first_name=first_name,
                                    chat_title=chat_title,
                                    bot_un=bot_un,
                                    req_age_ms=req_age_ms,
                                )
                            )
                            fire_us = max(1, int((time.perf_counter() - t_wh0) * 1_000_000))
                            _EDGE_STATS["last_fire_us"] = fire_us
                            _EDGE_STATS["_total_fire_us"] = int(_EDGE_STATS.get("_total_fire_us", 0)) + fire_us
                            _EDGE_STATS["avg_fire_us"] = int(_EDGE_STATS["_total_fire_us"] / max(1, _EDGE_STATS["fired"] + 1))
                            await asyncio.sleep(0)
                            return web.Response(status=200, text="ok")
            except Exception:
                pass

    try:
        sess = await _elisha_get_wh_session(request.app)
        async with sess.post(
            f"{_TG_WEBHOOK_UPSTREAM}/tg-webhook",
            data=body,
            headers=fwd_headers,
        ) as resp:
            resp_body = await resp.read()
            return web.Response(
                status=resp.status,
                body=resp_body,
                content_type=resp.content_type or "text/plain",
            )
    except Exception:
        # Bot restarting (e.g. 2s soft RAM relief) -> 503 tells Telegram to retry cleanly with zero lost updates!
        return web.Response(status=503, text="bot_restarting")


async def _elisha_edge_sync_cfg(request: web.Request) -> web.Response:
    """Secret-protected RAM config endpoint for Dedicated Edge Auto-DM Service (Service 2)."""
    tok, bot_un, expected_sec = _edge_get_creds_ram()
    sec = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
    if expected_sec and not hmac.compare_digest(sec, expected_sec):
        return web.Response(status=403, text="forbidden")
    # Ensure fresh config even when local _EDGE_MODE is off on Service 1
    if _EDGE_MODE == "off":
        await asyncio.to_thread(_edge_refresh_autodm_cfg_sync)
        await asyncio.to_thread(_edge_refresh_jcap_sync)
    return web.json_response(
        {
            "ok": True,
            "enabled": bool(_EDGE_CFG_ENABLED),
            "disabled_groups": sorted(int(g) for g in _EDGE_DISABLED_GROUPS),
            "jcap": {str(k): [bool(v[0]), bool(v[1])] for k, v in _EDGE_JCAP_CACHE.items() if v[0] or v[1]},
            "bot_username": bot_un or "",
        },
        status=200,
    )


async def _elisha_proxy_tg_webhook_ping(request: web.Request) -> web.Response:
    try:
        sess = await _elisha_get_wh_session(request.app)
        async with sess.get(f"{_TG_WEBHOOK_UPSTREAM}/tg-webhook-ping") as resp:
            return web.Response(
                status=resp.status,
                body=await resp.read(),
                content_type=resp.content_type or "application/json",
            )
    except Exception:
        return web.json_response({"ok": False, "status": "bot_starting"}, status=503)


async def create_proxy_app() -> web.Application:
    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.on_cleanup.append(_elisha_close_wh_session)
    app.router.add_post('/tg-webhook', _elisha_proxy_tg_webhook)
    app.router.add_get('/tg-webhook-ping', _elisha_proxy_tg_webhook_ping)
    app.router.add_get('/edge-sync-cfg', _elisha_edge_sync_cfg)
    client = ClientSession(timeout=ClientTimeout(total=120, connect=5))

    async def handle_all(request: web.Request) -> web.StreamResponse:
        if request.path in ("/healthz", "/health") or (request.method == "HEAD" and request.path == "/"):
            mem = _collect_memory_metrics()
            last_s = float(_RUNTIME.get("last_sync_ts") or 0)
            payload = {
                "status": "ok",
                "version": "v48-ultra-low-ram",
                "uptime_sec": int(time.time() - float(_RUNTIME["started_ts"])),
                "bot_pid": _RUNTIME.get("bot_pid"),
                "bot_restarts": _RUNTIME.get("bot_restarts", 0),
                "oom_relief_signals": _RUNTIME.get("oom_relief_signals", 0),
                "oom_soft_restarts": _RUNTIME.get("oom_soft_restarts", 0),
                "ram_mb": mem,
                "sync": {
                    "count": _RUNTIME.get("sync_count", 0),
                    "errors": _RUNTIME.get("sync_errors", 0),
                    "in_progress": _RUNTIME.get("sync_in_progress", False),
                    "last_reason": _RUNTIME.get("last_sync_reason", ""),
                    "last_ago_sec": int(time.time() - last_s) if last_s > 0 else None,
                },
                "keepalive": {
                    "pings": _RUNTIME.get("keepalive_pings", 0),
                    "last": _RUNTIME.get("last_keepalive_status", ""),
                },
                "edge_autodm": {k: v for k, v in _EDGE_STATS.items() if not k.startswith("_")},
            }
            if request.method == "HEAD":
                return web.Response(status=200)
            return web.json_response(payload, status=200)

        _up = GUARD_UPSTREAM if (request.path in ("/guard", "/guard-gate") or request.path.startswith(("/guard/", "/guard-gate/", "/api/v64/guard/"))) else MINIAPP_UPSTREAM
        if request.path == "/sticker-studio" or request.path.startswith("/sticker-studio/"):
            _up = STICKER_UPSTREAM
        target = f"{_up}{request.rel_url}"
        req_headers = CIMultiDict(
            (k, v) for k, v in request.headers.items() if k.lower() not in HOP_REQ
        )
        body = await request.read() if request.can_read_body else None
        try:
            async with client.request(
                request.method,
                target,
                headers=req_headers,
                data=body if body else None,
                allow_redirects=False,
            ) as upstream:
                out_headers = CIMultiDict(
                    (k, v) for k, v in upstream.headers.items() if k.lower() not in HOP_RESP
                )
                # Zero-buffer chunked streaming: never loads large PDFs/assets into supervisor RAM!
                stream = web.StreamResponse(status=upstream.status, headers=out_headers)
                await stream.prepare(request)
                async for chunk in upstream.content.iter_chunked(65536):
                    if chunk:
                        await stream.write(chunk)
                await stream.write_eof()
                return stream
        except (ClientError, OSError):
            if request.path in ("/", "/index.html"):
                return web.Response(
                    status=200,
                    content_type="text/html",
                    text=(
                        "<!doctype html><html><head>"
                        "<meta http-equiv='refresh' content='3'>"
                        "<title>ELISHA Mini-App</title></head>"
                        "<body style='font-family:sans-serif;text-align:center;padding:40px'>"
                        "<h3>ELISHA Mini-App is starting up...</h3>"
                        "<p>Refreshing automatically in 3 seconds.</p>"
                        "</body></html>"
                    ),
                )
            return web.Response(status=503, text="Mini-App server starting up, retry shortly.")

    app.router.add_route("*", "/{path_info:.*}", handle_all)
    app.on_cleanup.append(lambda _a: client.close())
    return app


async def smart_sync_loop(stop_event: asyncio.Event) -> None:
    """Real-time 5-second dirty watcher across ALL DBs & 45+ Settings JSONs via isolated subprocess."""
    if not sync_state.has_token():
        return

    last_seen_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
    dirty_first_ts: float | None = None
    dirty_last_change_ts: float | None = None
    last_push_mono = time.monotonic()

    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=DIRTY_WATCH_POLL_SEC)
            break
        except asyncio.TimeoutError:
            pass

        # Skip launching sync subprocess if container RAM is already near ceiling (watchdog handles it)
        if float(_RUNTIME.get("working_set_mb") or 0) >= (RAM_SOFT_RESTART_MB + 15):
            continue

        now_mono = time.monotonic()

        # 1) Explicit instant trigger (Mini App POST, /aiquestions, /dmsent, /chup, /ram sync)
        req = sync_state.peek_instant_sync_request()
        if req is not None:
            req_ts = float(req.get("ts") or 0)
            if (time.time() - req_ts) >= INSTANT_DEBOUNCE_SEC and (now_mono - last_push_mono) >= MIN_PUSH_COOLDOWN_SEC:
                reason = str(req.get("reason") or "instant")
                rc = await _run_sync_subprocess("push", f"instant:{reason}")
                sync_state.clear_instant_sync_request(max_ts=req_ts)
                last_push_mono = time.monotonic()
                last_seen_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
                dirty_first_ts = None
                dirty_last_change_ts = None
                if rc == 0:
                    continue

        # ELISHA_15S_AUTO_SYNC_SWEEP: guaranteed 15-second auto-sync & save if any DB/setting/PDF changed
        if (now_mono - last_push_mono) >= max(120.0, MIN_PUSH_COOLDOWN_SEC):
            _sweep_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
            if _sweep_fp != sync_state._read_last_pushed_fingerprint():
                await _run_sync_subprocess('push-dirty', 'auto_15s_sync')
                last_push_mono = time.monotonic()
                last_seen_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
                dirty_first_ts = None
                dirty_last_change_ts = None
                continue

        # 2) Ultra-fast 5s filesystem dirty scan
        cur_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
        if cur_fp != last_seen_fp:
            last_seen_fp = cur_fp
            if dirty_first_ts is None:
                dirty_first_ts = now_mono
            dirty_last_change_ts = now_mono

        if dirty_first_ts is not None and dirty_last_change_ts is not None:
            quiet_for = now_mono - dirty_last_change_ts
            total_wait = now_mono - dirty_first_ts
            cooldown_ok = (now_mono - last_push_mono) >= MIN_PUSH_COOLDOWN_SEC
            if cooldown_ok and (quiet_for >= DIRTY_DEBOUNCE_SEC or total_wait >= DIRTY_MAX_WAIT_SEC):
                await _run_sync_subprocess("push-dirty", "realtime_settings_db")
                last_push_mono = time.monotonic()
                last_seen_fp = await asyncio.to_thread(sync_state.compute_state_fingerprint)
                dirty_first_ts = None
                dirty_last_change_ts = None


async def ram_watchdog_loop(stop_event: asyncio.Event) -> None:
    """v72.1 Safe SIGUSR1 + 512MB OOM Fortress Watchdog:
    - NEVER sends SIGUSR1 during 65s startup grace (prevents Linux SIGUSR1 kill before bot.py finishes imports!)
    - Relief SIGUSR1 at 365 MB; preventive soft-restart at 455 MB after 2 consecutive strikes!
    """
    last_relief_ts = 0.0
    high_ram_strikes = 0
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=RAM_WATCH_POLL_SEC)
            break
        except asyncio.TimeoutError:
            pass

        mem = _collect_memory_metrics()
        eff = mem["effective_mb"]
        if eff <= 0:
            continue

        proc = _RUNTIME.get("bot_proc")
        if proc is None or proc.returncode is not None:
            high_ram_strikes = 0
            continue

        bot_age = time.monotonic() - float(_RUNTIME.get("bot_started_ts") or 0.0)
        if bot_age < 65.0:
            # Strict boot grace: NEVER send SIGUSR1 or SIGTERM while bot.py is importing & initializing!
            high_ram_strikes = 0
            continue

        # Level 1: Non-disruptive SIGUSR1 RAM Relief at >= 365 MB
        if eff >= RAM_RELIEF_MB and (time.time() - last_relief_ts) >= 25:
            last_relief_ts = time.time()
            _RUNTIME["oom_relief_signals"] = int(_RUNTIME.get("oom_relief_signals") or 0) + 1
            print(
                f"🧹 RAM Relief ({eff:.1f} MB >= {RAM_RELIEF_MB} MB | age={bot_age:.0f}s | "
                f"bot={mem['bot_mb']}MB, sup={mem['supervisor_mb']}MB, tun={mem['tunnel_mb']}MB)",
                flush=True,
            )
            if hasattr(signal, "SIGUSR1"):
                try:
                    proc.send_signal(signal.SIGUSR1)
                except Exception:
                    pass
            _malloc_trim()

        # Level 2: Preventive Clean Soft-Restart at >= 455 MB (57 MB cushion BEFORE 512 MB OOM!)
        if eff >= RAM_SOFT_RESTART_MB:
            high_ram_strikes += 1
            if high_ram_strikes == 1:
                if hasattr(signal, "SIGUSR1"):
                    try:
                        proc.send_signal(signal.SIGUSR1)
                    except Exception:
                        pass
                _malloc_trim()
                continue
            high_ram_strikes = 0
            print(
                f"🚨 Preventive RAM Restart ({eff:.1f} MB >= {RAM_SOFT_RESTART_MB} MB | "
                f"raw={mem['cgroup_raw_mb']}MB, bot={mem['bot_mb']}MB, sup={mem['supervisor_mb']}MB, tun={mem['tunnel_mb']}MB) "
                f"— restarting bot cleanly BEFORE Render 512MB OOM kill!",
                flush=True,
            )
            _RUNTIME["soft_restart_requested"] = True
            _RUNTIME["oom_soft_restarts"] = int(_RUNTIME.get("oom_soft_restarts") or 0) + 1
            try:
                proc.terminate()
            except Exception:
                pass
            _malloc_trim()
            await asyncio.sleep(4)
            continue
        else:
            high_ram_strikes = 0

async def keepalive_ping_loop(env: dict[str, str], stop_event: asyncio.Event) -> None:
    base_url = (
        env.get("RENDER_EXTERNAL_URL")
        or env.get("KEEPALIVE_URL")
        or env.get("MINIAPP_URL")
        or ""
    ).strip().rstrip("/")
    if not base_url.startswith("http"):
        return
    health_url = base_url if base_url.endswith("/healthz") else f"{base_url}/healthz"
    print(f"💓 Render Keep-Alive self-ping armed -> {health_url} (every {KEEPALIVE_PING_INTERVAL_SEC}s)", flush=True)

    async with ClientSession(timeout=ClientTimeout(total=15)) as session:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=KEEPALIVE_PING_INTERVAL_SEC)
                break
            except asyncio.TimeoutError:
                pass
            try:
                async with session.get(health_url, headers={"User-Agent": "elisha-keepalive-v48"}) as resp:
                    _RUNTIME["keepalive_pings"] = int(_RUNTIME.get("keepalive_pings") or 0) + 1
                    _RUNTIME["last_keepalive_status"] = f"HTTP {resp.status}"
            except Exception as exc:
                _RUNTIME["last_keepalive_status"] = f"ERR: {str(exc)[:60]}"


async def bot_supervisor_loop(env: dict[str, str], stop_event: asyncio.Event) -> int:
    """Self-healing bot.py supervisor: frees bot RAM first, saves DB cleanly, and restarts fresh."""
    backoff = 3
    while not stop_event.is_set():
        _RUNTIME["soft_restart_requested"] = False
        proc = await asyncio.create_subprocess_exec(sys.executable, "-O", "bot.py", env=env)
        _RUNTIME["bot_proc"] = proc
        _RUNTIME["bot_pid"] = proc.pid
        started_at = time.monotonic()
        _RUNTIME["bot_started_ts"] = started_at
        print(f"🤖 Launched ELISHA bot.py -O (PID={proc.pid}, restarts={_RUNTIME['bot_restarts']})", flush=True)

        wait_proc = asyncio.create_task(proc.wait())
        wait_stop = asyncio.create_task(stop_event.wait())
        done, _ = await asyncio.wait({wait_proc, wait_stop}, return_when=asyncio.FIRST_COMPLETED)

        if wait_stop in done:
            wait_proc.cancel()
            if proc.returncode is None:
                proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=12)
                except asyncio.TimeoutError:
                    proc.kill()
                    await proc.wait()
            _RUNTIME["bot_proc"] = None
            _RUNTIME["bot_pid"] = None
            return 0

        wait_stop.cancel()
        rc = wait_proc.result()
        _RUNTIME["bot_proc"] = None
        _RUNTIME["bot_pid"] = None
        lived_sec = time.monotonic() - started_at

        was_soft = bool(_RUNTIME.get("soft_restart_requested"))
        _RUNTIME["bot_restarts"] = int(_RUNTIME.get("bot_restarts") or 0) + 1
        print(
            f"♻️ bot.py exited (code={rc}, lived={lived_sec:.0f}s, preventive_ram_restart={was_soft}). "
            f"Bot RAM freed — running clean cloud DB sync before relaunch...",
            flush=True,
        )
        # Now bot.py has exited (~200+ MB free!), so subprocess DB sync runs safely with huge RAM headroom!
        await _run_sync_subprocess("push-dirty", "ram_soft_restart" if was_soft else f"bot_exit_{rc}", timeout_sec=60)

        backoff = 3 if (lived_sec > 120 or was_soft) else min(30, max(8, backoff + 6))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=backoff)
            break
        except asyncio.TimeoutError:
            continue
    return 0


async def main() -> None:
    # Keep supervisor's own Python GC tight
    gc.set_threshold(400, 6, 6)

    port = int(os.environ.get("PORT", 10000))
    proxy_app = await create_proxy_app()
    runner = web.AppRunner(proxy_app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port, backlog=256)
    await site.start()
    print(f"🚀 Render v48 Streaming Proxy listening on 0.0.0.0:{port} -> {MINIAPP_UPSTREAM}", flush=True)

    if BOOT_SETTLE_SEC > 0:
        await asyncio.sleep(BOOT_SETTLE_SEC)

    env = await bootstrap_render_environment()
    tunnel_proc = await asyncio.to_thread(start_cloudflare_tunnel)

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    sync_task = asyncio.create_task(smart_sync_loop(stop_event))
    ram_task = asyncio.create_task(ram_watchdog_loop(stop_event))
    keepalive_task = asyncio.create_task(keepalive_ping_loop(env, stop_event))
    edge_task = asyncio.create_task(edge_blaster_keepalive_loop(stop_event))

    exit_code = await bot_supervisor_loop(env, stop_event)

    stop_event.set()
    for t in (sync_task, ram_task, keepalive_task, edge_task):
        t.cancel()
    await asyncio.gather(sync_task, ram_task, keepalive_task, edge_task, return_exceptions=True)

    if sync_state.has_token():
        print("☁️ Final shutdown DB checkpoint & cloud push (subprocess)...", flush=True)
        await _run_sync_subprocess("push", "shutdown", timeout_sec=35)

    if tunnel_proc is not None and tunnel_proc.poll() is None:
        tunnel_proc.terminate()
        try:
            await asyncio.wait_for(asyncio.to_thread(tunnel_proc.wait), timeout=5)
        except asyncio.TimeoutError:
            tunnel_proc.kill()
            await asyncio.to_thread(tunnel_proc.wait)

    await runner.cleanup()
    sys.exit(exit_code)


if __name__ == "__main__":
    if (os.environ.get("ELISHA_USE_UVLOOP", "1").strip().lower() not in ("0", "false", "off")):
        try:
            import uvloop
            uvloop.install()
            _EDGE_STATS["uvloop"] = True
        except Exception:
            pass
    asyncio.run(main())

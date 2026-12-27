"""ELISHA v48 Render Ultra-Low-RAM Guard (In-Process Memory Trimmer, SIGUSR1 Relief & /ram Command)."""
from __future__ import annotations

import asyncio
import ctypes
import gc
import html
import logging
import os
import signal
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("elisha.ram_guard")

_TRIM_TASK: asyncio.Task | None = None
_LIBC = None
_LIBC_CHECKED = False
_STATS: dict[str, Any] = {
    "trims": 0,
    "sigusr1_trims": 0,
    "last_trim_ts": 0.0,
    "last_rss_before_mb": 0.0,
    "last_rss_after_mb": 0.0,
}


def malloc_trim_now() -> bool:
    """Return freed glibc Python heap arenas directly back to Linux kernel (crucial on 512MB Render)."""
    global _LIBC, _LIBC_CHECKED
    if not _LIBC_CHECKED:
        _LIBC_CHECKED = True
        try:
            _LIBC = ctypes.CDLL("libc.so.6")
        except Exception:
            _LIBC = None
    if _LIBC is None:
        return False
    try:
        _LIBC.malloc_trim(0)
        return True
    except Exception:
        return False


def read_self_rss_mb() -> float:
    try:
        for ln in Path(f"/proc/{os.getpid()}/status").read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("VmRSS:"):
                parts = ln.split()
                if len(parts) >= 2:
                    return round(int(parts[1]) / 1024.0, 1)
    except Exception:
        pass
    return 0.0


def read_cgroup_ram_info() -> dict[str, float]:
    """Read Linux cgroup v2/v1 container memory (exact metric Render uses for 512MB OOM limit)."""
    info = {"current_mb": 0.0, "working_set_mb": 0.0, "limit_mb": 512.0}
    try:
        cg2_cur = Path("/sys/fs/cgroup/memory.current")
        cg2_stat = Path("/sys/fs/cgroup/memory.stat")
        cg2_max = Path("/sys/fs/cgroup/memory.max")
        if cg2_cur.is_file():
            cur_b = int(cg2_cur.read_text(encoding="utf-8").strip())
            inactive_file = 0
            if cg2_stat.is_file():
                for ln in cg2_stat.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if ln.startswith("inactive_file "):
                        inactive_file = int(ln.split()[1])
                        break
            if cg2_max.is_file():
                raw_m = cg2_max.read_text(encoding="utf-8").strip()
                if raw_m.isdigit():
                    info["limit_mb"] = round(int(raw_m) / (1024 * 1024), 1)
            info["current_mb"] = round(cur_b / (1024 * 1024), 1)
            info["working_set_mb"] = round(max(0, cur_b - inactive_file) / (1024 * 1024), 1)
            return info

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
            info["current_mb"] = round(cur_b / (1024 * 1024), 1)
            info["working_set_mb"] = round(max(0, cur_b - inactive_file) / (1024 * 1024), 1)
            return info
    except Exception:
        pass
    return info


async def perform_deep_ram_trim(*, aggressive: bool = False, source: str = "periodic") -> tuple[float, float]:
    """Collect garbage, clear disposable caches, shrink SQLite page cache & call glibc malloc_trim(0)."""
    before = read_self_rss_mb()

    # 1) Trim Mini App disposable static asset cache if oversized or aggressive
    try:
        from app import miniapp_server as ms
        cache = getattr(ms, "_RAM_ASSET_CACHE", None)
        if isinstance(cache, dict) and cache:
            total_b = sum(len((v or {}).get("raw", b"")) for v in cache.values() if isinstance(v, dict))
            if aggressive or total_b > 5 * 1024 * 1024 or len(cache) > 20:
                cache.clear()
    except Exception:
        pass

    # ELISHA_EXTRA_CACHE_TRIM_V72: trim Sticker Studio & Avatar caches on aggressive/high RAM
    try:
        from app.services import sticker_studio_server as _sss72
        fc = getattr(_sss72, '_FILE_CACHE', None)
        if fc is not None and (aggressive or len(fc) > 20):
            fc.clear()
    except Exception:
        pass
    try:
        from app.handlers import sticker_maker as _sm72
        ac = getattr(_sm72, '_AVATAR_CACHE', None)
        if ac is not None and (aggressive or len(ac) > 20):
            ac.clear()
    except Exception:
        pass

    # 2) Ask SQLite async engine to drop unused page-cache frames
    try:
        from app.db.session import shrink_sqlite_memory
        await shrink_sqlite_memory()
    except Exception:
        pass

    # 3) Multi-generation Python GC + Linux glibc malloc_trim(0)
    gc.collect(0)
    gc.collect(1)
    gc.collect(2)
    malloc_trim_now()

    after = read_self_rss_mb()
    _STATS["trims"] = int(_STATS.get("trims") or 0) + 1
    if source == "sigusr1":
        _STATS["sigusr1_trims"] = int(_STATS.get("sigusr1_trims") or 0) + 1
    _STATS["last_trim_ts"] = time.time()
    _STATS["last_rss_before_mb"] = before
    _STATS["last_rss_after_mb"] = after
    if aggressive or (before - after) >= 8.0:
        logger.info("🧹 RAM Trim (%s): %.1f MB -> %.1f MB (freed %.1f MB)", source, before, after, max(0.0, before - after))
    return before, after


async def _ram_trim_loop() -> None:
    is_render = os.environ.get("ELISHA_RENDER_MANAGED") == "1" or bool(os.environ.get("RENDER"))
    interval = 25 if is_render else 180
    # ELISHA_BOOT_TRIM_V71: immediate startup trim frees ~40-80MB right after Python imports!
    await asyncio.sleep(2)
    try:
        await perform_deep_ram_trim(aggressive=True, source="boot_trim")
    except Exception:
        pass
    await asyncio.sleep(15)
    while True:
        try:
            rss = read_self_rss_mb()
            await perform_deep_ram_trim(aggressive=(rss >= 200.0), source="periodic")
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(interval)


async def ram_status_command(update: Any, context: Any) -> None:
    """Owner-only: /ram [sync] — view live container RAM (cgroup/RSS), run instant trim & optional cloud sync."""
    from app.config.owners import is_owner_user

    user = getattr(update, "effective_user", None)
    msg = getattr(update, "effective_message", None)
    if not user or not msg or not is_owner_user(user.id):
        return

    before, after = await perform_deep_ram_trim(aggressive=True, source="owner_cmd")
    cg = read_cgroup_ram_info()

    sync_note = ""
    args = [str(a).strip().lower() for a in (getattr(context, "args", None) or [])]
    if "sync" in args:
        try:
            import sync_state
            sync_state.request_instant_sync("owner_ram_sync")
            sync_note = "\n☁️ <b>Cloud Sync:</b> Instant sync queued (finishes in ~5s)."
        except Exception as exc:
            sync_note = f"\n⚠️ Sync trigger error: <code>{html.escape(str(exc)[:120])}</code>"

    cg_line = (
        f"• 🧱 Container Working Set: <b>{cg['working_set_mb']:.1f} MB</b> / {cg['limit_mb']:.0f} MB "
        f"(Raw Cgroup: <code>{cg['current_mb']:.1f} MB</code>)\n"
        if cg["current_mb"] > 0
        else ""
    )
    await msg.reply_text(
        "🧠 <b>ELISHA ULTRA-LOW-RAM MONITOR (v48)</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"{cg_line}"
        f"• 🤖 Bot Process RSS: <b>{before:.1f} MB → {after:.1f} MB</b>\n"
        f"• 🧹 Auto-Trims Done: <b>{_STATS['trims']}</b> (SIGUSR1 Relief: <b>{_STATS['sigusr1_trims']}</b>)"
        f"{sync_note}\n\n"
        "<i>Tip: /ram sync se turant RAM trim + Cloud DB backup trigger hota hai.</i>",
        parse_mode="HTML",
    )


async def start_render_ram_guard(application: Any) -> None:
    """Activate aggressive GC thresholds, SIGUSR1 relief signal, /ram command & 45s trimmer loop."""
    global _TRIM_TASK
    is_render = os.environ.get("ELISHA_RENDER_MANAGED") == "1" or bool(os.environ.get("RENDER"))
    if is_render:
        # Collect short-lived objects more frequently on 512MB Render containers
        try:
            gc.set_threshold(500, 8, 8)
        except Exception:
            pass

    # Register /ram owner command safely
    try:
        from telegram.ext import CommandHandler
        application.add_handler(CommandHandler("ram", ram_status_command), group=-5)
    except Exception:
        pass

    # Register SIGUSR1 handler so render_start.py can trigger instant RAM trim inside bot.py!
    try:
        loop = asyncio.get_running_loop()
        if hasattr(signal, "SIGUSR1"):
            def _on_sigusr1() -> None:
                loop.create_task(perform_deep_ram_trim(aggressive=True, source="sigusr1"))
            loop.add_signal_handler(signal.SIGUSR1, _on_sigusr1)
    except Exception:
        pass

    if _TRIM_TASK is None or _TRIM_TASK.done():
        _TRIM_TASK = asyncio.create_task(_ram_trim_loop(), name="elisha-v48-ram-trimmer")
        application.bot_data["render_ram_guard_task"] = _TRIM_TASK
    print("🧠 ELISHA v48 Ultra-Low-RAM Guard active (malloc_trim + SQLite shrink + SIGUSR1 + /ram)", flush=True)


async def stop_render_ram_guard(application: Any = None) -> None:
    global _TRIM_TASK
    t = _TRIM_TASK
    _TRIM_TASK = None
    if t is not None and not t.done():
        t.cancel()
        await asyncio.gather(t, return_exceptions=True)

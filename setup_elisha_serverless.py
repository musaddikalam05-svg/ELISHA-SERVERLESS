#!/usr/bin/env python3
"""
Local Termux helper for ELISHA Telegram Serverless Auto-DM:
1. Reads BOT_TOKEN / TELEGRAM_WEBHOOK_SECRET / RENDER_EXTERNAL_URL from ~/ELISHA BOT/.env
   (ONLY computes the 48-char SHA-256 webhook secret locally; never writes BOT_TOKEN into tgcloud!)
2. Updates tgcloud/lib/config.js with mainBotBaseUrl & webhookSecret.
3. Safely patches ~/ELISHA BOT/app/services/webhook_engine_pro.py to support ELISHA_EXTERNAL_WEBHOOK=1
   so Render never overwrites Telegram Serverless's webhook on restart/watchdog.
"""
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

ELISHA_DIR = Path(os.path.expanduser("~/ELISHA BOT"))
CFG_JS = Path("tgcloud/lib/config.js")


def load_env_file(path: Path) -> dict:
    out = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k:
            out[k] = v
    return out


def patch_render_webhook_engine() -> None:
    target = ELISHA_DIR / "app" / "services" / "webhook_engine_pro.py"
    if not target.is_file():
        print("⚠️ Skipped Render patch (file not found):", target)
        return
    src = target.read_text(encoding="utf-8")
    if "ELISHA_EXTERNAL_WEBHOOK" in src:
        print("✅ Render webhook_engine_pro.py already supports ELISHA_EXTERNAL_WEBHOOK!")
        return

    anchor = '    webhook_active = False\n    max_conns = max(10, min(100, int(os.getenv("ELISHA_WEBHOOK_MAX_CONNS", "64") or "64")))'
    if anchor not in src:
        print("⚠️ Could not locate set_webhook anchor in webhook_engine_pro.py — please check manually.")
        return

    replacement = (
        '    external_wh = (os.getenv("ELISHA_EXTERNAL_WEBHOOK") or "").strip().lower() in ("1", "true", "yes", "on") or webhook_url.startswith("https://cloud.telegram.org/")\n'
        '    webhook_active = False\n'
        '    max_conns = max(10, min(100, int(os.getenv("ELISHA_WEBHOOK_MAX_CONNS", "64") or "64")))\n'
        '    if external_wh:\n'
        '        webhook_active = True\n'
        '        _STATE["mode"] = "external_edge_webhook"\n'
        '        _STATE["last_error"] = ""\n'
        '        print("🌐 ELISHA External Edge Webhook Mode ON (Telegram Serverless manages webhook; local receiver active!)", flush=True)'
    )

    old_loop = '    for attempt in range(1, 4):'
    new_loop = '    for attempt in ([] if external_wh else range(1, 4)):'
    old_wd = '        watchdog_task = asyncio.create_task(_webhook_watchdog())'
    new_wd = '        if not external_wh:\n            watchdog_task = asyncio.create_task(_webhook_watchdog())'

    if old_loop not in src or old_wd not in src:
        print("⚠️ Could not locate loop/watchdog anchors in webhook_engine_pro.py.")
        return

    bak = target.with_suffix(".py.pre_tgcloud.bak")
    shutil.copy2(target, bak)

    patched = src.replace(anchor, replacement, 1)
    patched = patched.replace(old_loop, new_loop, 1)
    patched = patched.replace(old_wd, new_wd, 1)

    compile(patched, str(target), "exec")
    target.write_text(patched, encoding="utf-8")
    print(f"✅ Patched {target} (backup saved: {bak.name})")


def main():
    if not CFG_JS.is_file():
        print("❌ Run this script inside ~/elisha-serverless after extracting the zip!")
        sys.exit(1)

    env_data = load_env_file(ELISHA_DIR / ".env")
    bot_token = (env_data.get("BOT_TOKEN") or env_data.get("TELEGRAM_BOT_TOKEN") or "").strip()
    custom_secret = (env_data.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    hf_token = (env_data.get("HF_TOKEN") or env_data.get("HF_READ_TOKEN") or "").strip()

    default_url = (
        env_data.get("MAIN_BOT_WEBHOOK_URL")
        or env_data.get("ELISHA_MAIN_BOT_URL")
        or env_data.get("RENDER_EXTERNAL_URL")
        or env_data.get("TELEGRAM_WEBHOOK_URL")
        or ""
    ).strip()

    if "workers.dev" in default_url or "cloud.telegram.org" in default_url:
        default_url = (env_data.get("RENDER_EXTERNAL_URL") or "").strip()

    if custom_secret:
        wh_secret = custom_secret[:256]
    elif bot_token:
        wh_secret = hashlib.sha256(f"elisha_wh_v107:{bot_token}".encode("utf-8")).hexdigest()[:48]
    else:
        wh_secret = ""

    print("=== ELISHA Telegram Serverless Config ===")
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        main_url = sys.argv[1].strip()
    else:
        prompt = f"Enter your Render ELISHA URL (e.g. https://xxxx.onrender.com) [{default_url}]: "
        entered = input(prompt).strip()
        main_url = entered or default_url

    main_url = main_url.rstrip("/")
    if main_url.endswith("/tg-webhook"):
        main_url = main_url[: -len("/tg-webhook")]

    if not main_url.startswith("https://"):
        print("❌ Invalid Render URL! Must start with https:// (e.g. https://elisha-bot.onrender.com)")
        sys.exit(1)

    if not wh_secret:
        wh_secret = input("Enter TELEGRAM_WEBHOOK_SECRET (or leave empty if none): ").strip()

    js = CFG_JS.read_text(encoding="utf-8")
    js = re.sub(r"mainBotBaseUrl:\s*'[^']*'", f"mainBotBaseUrl: '{main_url}'", js)
    js = re.sub(r"webhookSecret:\s*'[^']*'", f"webhookSecret: '{wh_secret}'", js)
    js = re.sub(r"hfToken:\s*'[^']*'", f"hfToken: '{hf_token}'", js)
    CFG_JS.write_text(js, encoding="utf-8")

    print(f"✅ Updated {CFG_JS}:")
    print(f"   mainBotBaseUrl = {main_url}")
    print(f"   webhookSecret  = {wh_secret[:6]}...({len(wh_secret)} chars)")
    print(f"   hfToken        = {'SET' if hf_token else 'empty'}")

    patch_render_webhook_engine()
    print("\nNext steps:")
    print("  1. Push patched ~/ELISHA BOT/app/services/webhook_engine_pro.py to GitHub")
    print("     & set ELISHA_EXTERNAL_WEBHOOK=1 on Render Environment (and ELISHA_EDGE_AUTODM_MODE=off)")
    print("  2. In ~/elisha-serverless run: tgcloud push")
    print("  3. In @Elisha_m_bot DM send: /tgedge sync  and  /tgedge")


if __name__ == "__main__":
    main()

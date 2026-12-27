#!/usr/bin/env python3
"""ELISHA Clean Telethon Session Repair & Anti-Revoke Tool (v105.0).

Safely rebuilds ONLY the active Telethon sessions ELISHA actually needs,
with clean distinct auth_keys (NEVER cloning .session files!), realistic
device metadata, gentle anti-flood spacing, and strict Termux vs Render isolation.

Usage (from ~/ELISHA BOT):
  python3 repair_sessions.py
"""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
from getpass import getpass
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient

ROOT = Path(__file__).resolve().parent

# Dead/temp/legacy sessions that bloat Telegram Devices & trigger revokes
JUNK_SESSIONS = [
    "message_delete_temp.session",
    "personal_delete_worker.session",
    "scanbooks_cleanup.session",
    "telethon_cleanup.session",
    "app/rebrand/data/mtproto_diagnostic.session",
    "elisha_quiz_reader.session",
]

# Bot-token sessions (auto-regenerate on Render from BOT_TOKEN — NO personal OTP needed!)
BOT_TOKEN_SESSIONS = [
    "app/rebrand/data/elisha_correct_sender_test.session",
]


def load_creds() -> tuple[int, str, str, str]:
    """Load API ID/HASH & active session names from both .env and .env.rebranding."""
    if (ROOT / ".env").is_file():
        load_dotenv(ROOT / ".env", override=False)
    if (ROOT / ".env.rebranding").is_file():
        load_dotenv(ROOT / ".env.rebranding", override=False)

    api_id_raw = (os.getenv("TELEGRAM_API_ID") or os.getenv("TG_API_ID") or "").strip()
    api_hash = (os.getenv("TELEGRAM_API_HASH") or os.getenv("TG_API_HASH") or "").strip()
    if not api_id_raw.isdigit() or not api_hash:
        raise SystemExit("❌ TELEGRAM_API_ID / TG_API_ID ya API_HASH .env / .env.rebranding me nahi mila!")

    resolver_sess = (os.getenv("TG_SESSION_NAME") or "elisha_moderation").strip()
    if not resolver_sess.endswith(".session"):
        resolver_sess += ".session"
    scan_sess = (os.getenv("TG_SCAN_SESSION_NAME") or "scanbooks").strip()
    if not scan_sess.endswith(".session"):
        scan_sess += ".session"

    return int(api_id_raw), api_hash, resolver_sess, scan_sess


def archive_junk_sessions() -> list[str]:
    archived: list[str] = []
    bak_dir = ROOT / "_old_dead_sessions"
    for rel in JUNK_SESSIONS:
        p = ROOT / rel
        if p.is_file():
            bak_dir.mkdir(exist_ok=True)
            dst = bak_dir / p.name
            shutil.move(str(p), str(dst))
            for ext in ("-journal", "-wal", "-shm"):
                side = Path(str(p) + ext)
                if side.is_file():
                    side.unlink(missing_ok=True)
            archived.append(rel)
    return archived


def reset_bot_token_sessions() -> list[str]:
    """Remove revoked bot-token session files so Render auto-regenerates them from BOT_TOKEN."""
    removed: list[str] = []
    for rel in BOT_TOKEN_SESSIONS:
        p = ROOT / rel
        if p.is_file():
            p.unlink(missing_ok=True)
            for ext in ("-journal", "-wal", "-shm"):
                Path(str(p) + ext).unlink(missing_ok=True)
            removed.append(rel)
    return removed


def build_active_targets(resolver_sess: str, scan_sess: str) -> list[dict[str, str]]:
    targets: list[dict[str, str]] = [
        {
            "key": "1",
            "rel": "app/data/chatautomation_userbot.session",
            "label": "Chat Automation & Userbot (Render Cloud)",
            "scope": "RENDER",
            "device": "ELISHA Render Userbot",
        },
        {
            "key": "2",
            "rel": resolver_sess,
            "label": f"Resolver / Moderation ({resolver_sess}) (Render Cloud)",
            "scope": "RENDER",
            "device": "ELISHA Render Resolver",
        },
        {
            "key": "3",
            "rel": scan_sess,
            "label": f"PDF Real-Time Monitor ({scan_sess}) (Render Cloud)",
            "scope": "RENDER",
            "device": "ELISHA Render PDFScan",
        },
        {
            "key": "4",
            "rel": "termux_reel_mtproto.session",
            "label": "Termux 2GB Reel Uploader (TERMUX ONLY — Never Synced!)",
            "scope": "TERMUX_ONLY",
            "device": "ELISHA Termux Uploader",
        },
    ]
    seen: set[str] = set()
    uniq: list[dict[str, str]] = []
    for t in targets:
        if t["rel"] not in seen:
            seen.add(t["rel"])
            uniq.append(t)
    for idx, t in enumerate(uniq, 1):
        t["key"] = str(idx)
    return uniq


async def authorize_one(
    target: dict[str, str],
    api_id: int,
    api_hash: str,
    phone_cached: str,
    force_fresh: bool = True,
) -> tuple[bool, str]:
    sp = ROOT / target["rel"]
    sp.parent.mkdir(parents=True, exist_ok=True)
    base = sp.with_suffix("")

    print("\n" + "=" * 56)
    print(f"🔐 [{target['key']}] {target['label']}")
    print(f"    File  : {target['rel']}")
    print(f"    Scope : {target['scope']}")
    print("=" * 56)

    if force_fresh and sp.is_file():
        bak_dir = ROOT / "_old_dead_sessions"
        bak_dir.mkdir(exist_ok=True)
        shutil.copy2(sp, bak_dir / f"{sp.name}.revoked_bak")
        sp.unlink(missing_ok=True)
        for ext in ("-journal", "-wal", "-shm"):
            Path(str(sp) + ext).unlink(missing_ok=True)
        print("🧹 Purani revoked session file clean kar di (fresh auth_key banega).")

    client = TelegramClient(
        str(base),
        api_id,
        api_hash,
        device_model=target["device"],
        system_version="Android 14" if target["scope"] == "TERMUX_ONLY" else "Linux 6.1",
        app_version="10.14.5",
        lang_code="en",
        system_lang_code="en-US",
    )

    try:
        await client.connect()
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"✅ Already authorized as: {me.first_name} (ID: {me.id})")
            return True, phone_cached

        if not phone_cached:
            phone_cached = input("📱 Apna Telegram phone number (+91...): ").strip()

        print(f"📨 Telegram app me OTP bhej raha hai ({phone_cached})...")
        await client.start(
            phone=lambda: phone_cached,
            code_callback=lambda: input("🔢 Telegram app me aaya OTP code dalo: ").strip(),
            password=lambda: getpass("🔑 2FA Password (agar laga hai, warna Enter): "),
        )
        me = await client.get_me()
        print(f"✅ SUCCESS! Logged in as {me.first_name} (ID: {me.id}) -> {target['rel']}")
        return True, phone_cached
    except Exception as exc:
        print(f"❌ Failed for {target['rel']}: {type(exc).__name__}: {exc}")
        return False, phone_cached
    finally:
        if client.is_connected():
            await client.disconnect()


async def main() -> None:
    print("🛡️  ELISHA CLEAN SESSION REPAIR & ANTI-REVOKE TOOL (v105.0)")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    api_id, api_hash, resolver_sess, scan_sess = load_creds()
    print(f"✅ Credentials loaded (API_ID={api_id})")

    archived = archive_junk_sessions()
    if archived:
        print(f"🧹 Archived {len(archived)} old/junk sessions -> _old_dead_sessions/:")
        for a in archived:
            print(f"   • {a}")

    reset_bots = reset_bot_token_sessions()
    if reset_bots:
        print("🤖 Cleared revoked Bot-Token session (Render auto-recreates from BOT_TOKEN — OTP nahi lagega):")
        for b in reset_bots:
            print(f"   • {b}")

    targets = build_active_targets(resolver_sess, scan_sess)
    print("\n📋 Active Sessions jo ELISHA use karta hai:")
    for t in targets:
        st = "exists" if (ROOT / t["rel"]).is_file() else "missing"
        print(f"  [{t['key']}] {t['label']}  ({st})")

    print("\n💡 Options:")
    print("  • Enter ya 'all' -> Sabhi active sessions fresh login karo (Recommended)")
    print("  • Ya numbers comma se do, jaise: 1,2,4  (ya sirf 4 for Termux uploader)")
    choice = input("\nKaunse sessions repair karne hain? [all]: ").strip().lower() or "all"

    if choice == "all":
        selected = targets
    else:
        wanted = {x.strip() for x in choice.split(",") if x.strip()}
        selected = [t for t in targets if t["key"] in wanted]
        if not selected:
            raise SystemExit("❌ Koi valid option select nahi hua.")

    phone_cached = ""
    ok_render = 0
    ok_termux = 0

    for idx, t in enumerate(selected):
        ok, phone_cached = await authorize_one(t, api_id, api_hash, phone_cached, force_fresh=True)
        if ok:
            if t["scope"] == "RENDER":
                ok_render += 1
            else:
                ok_termux += 1
        if idx < len(selected) - 1:
            print("\n⏳ 6 second anti-revoke cooldown...")
            await asyncio.sleep(6)

    print("\n" + "━" * 56)
    print(f"🎉 Repair Summary: Render={ok_render} | Termux-Only={ok_termux}")
    print("━" * 56)

    if ok_render > 0 and (ROOT / "sync_state.py").is_file():
        ans = input("\n☁️  Kya abhi fresh Render sessions ko cloud/Render par push karein (sync_state.py push)? [Y/n]: ").strip().lower()
        if ans in ("", "y", "yes"):
            print("▶ python3 sync_state.py push")
            res = subprocess.run([sys.executable, "sync_state.py", "push"], cwd=str(ROOT))
            if res.returncode == 0:
                print("\n✅ Render sessions safely pushed! (termux_reel_mtproto.session strictly Termux-only raha)")
                print("⚠️  IMPORTANT: Ab Render Dashboard me 1 baar 'Manual Deploy / Restart' kar do,")
                print("    aur Termux se kabhi bot.py ya Render sessions mat chalana — sirf termux_reel_uploader.py use karna!")
            else:
                print("⚠️ sync_state.py push non-zero return diya — logs check karo.")
    elif ok_termux > 0:
        print("✅ Termux-only session ready hai! Ab termux_reel_uploader.py bina Render conflict ke chalega.")


if __name__ == "__main__":
    asyncio.run(main())

"""ELISHA Live State Sync v54.2 Pro — Zero-Loss Cloud Vault (15s Fast Auto-Sync + Re-Entrant Lock).

Upgrades in v54.2:
1. Re-Entrant Thread + Cross-Process Lock (`RLock` + `fcntl.flock`):
   - Eliminates concurrent read/write races between `bot.py` (/vault) and `render_start.py` (15s subprocess)
   - Prevents SQLite error code=522 (SQLITE_IOERR_SHORT_READ) during overlapping syncs
2. Smart Rolling Backup Throttle (`BACKUP_ROTATE_INTERVAL_SEC`, default 600s = 10 min):
   - Every 15s dirty sync atomically updates `LIVE` with zero downtime (staging -> promote)
   - `BAK1 -> BAK2 -> BAK3` rotate at most once every 10 minutes so you keep true time-spaced restore points
3. Full State Coverage: ALL SQLite DBs (WAL-safe online backup), ALL mutable Settings JSONs,
   uploaded syllabus PDFs, Mini App library PDFs, web avatars, sessions & keys.
"""
from __future__ import annotations

import gc
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

BACKUP_REPO = (os.environ.get("BACKUP_GH_REPO") or "musaddikalam05-svg/elisha-bot-backup").strip()
RELEASE_TAG = (os.environ.get("BACKUP_RELEASE_TAG") or "live-state").strip()
ASSET_NAME = "elisha_live_state.zip"
ROLLING_BAK_NAMES = (
    "elisha_live_state.bak1.zip",
    "elisha_live_state.bak2.zip",
    "elisha_live_state.bak3.zip",
)
MAX_SINGLE_ASSET_BYTES = int(os.environ.get("SYNC_MAX_ASSET_MB", "25")) * 1024 * 1024
BACKUP_ROTATE_INTERVAL_SEC = int(os.environ.get("SYNC_BAK_ROTATE_SEC", "600"))

TRIGGER_FILE = DATA_DIR / ".sync_state_now"
LOCK_FILE = DATA_DIR / ".sync_state.lock"
FINGERPRINT_FILE = DATA_DIR / ".sync_state_last_fp.json"
IST = timezone(timedelta(hours=5, minutes=30))

_THREAD_LOCK = threading.RLock()
_LOCK_DEPTH = 0
_LOCK_FH: Any = None

SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "logs", "tmp",
    "temp_stickers", "generated_study_pdfs", "node_modules",
    "avatar_cache", "generated_pdfs", "generated_practice_pdfs",
    ".claude", "migrations", "ncert_reference", "tests", ".sync_work",
    "backups",
}
SKIP_SUBSTRINGS = (
    ".backup", ".bak", ".broken", ".damaged", ".pre371",
    ".disabled_", ".sync_tmp", ".aikey_tmp_", ".tmp", ".pre_repair",
)

STATIC_JSON_EXACT = {
    "app/db/quiz_bot_schema.json",
    "app/db/shared_qb_schema.json",
    "app/group_ui_catalog_v6.json",
    "app/group_ui_catalog_v7.json",
    "app/ui_message_catalog.json",
    "app/handlers/data/batch_syllabi.json",
}

SETTINGS_JSON_PREFIXES = (
    "data/",
    "app/data/",
    "app/handlers/",
    "app/rebrand/data/",
)

PERSISTENT_ASSET_PREFIXES: dict[str, tuple[str, ...]] = {
    "data/uploaded_syllabi/": (".pdf", ".txt", ".json"),
    "data/miniapp_pdfs/": (".pdf", ".json"),
    "data/web_avatars/": (".jpg", ".jpeg", ".png", ".webp"),
    "data/owner_uploads/": (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".json", ".txt"),
    "data/custom_assets/": (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".json", ".txt"),
}

ENV_EXACT = {".env", ".env.rebranding"}
KEY_NAMES = {
    ".whisper_secret.key",
    ".whisper_v2.key",
}


def get_token() -> str:
    for key in ("BACKUP_GH_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        val = (os.environ.get(key) or "").strip()
        if val:
            return val
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL).strip()
        if out:
            return out
    except Exception:
        pass
    raise RuntimeError("BACKUP_GH_TOKEN missing (and `gh auth token` unavailable).")


def has_token() -> bool:
    for key in ("BACKUP_GH_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        if (os.environ.get(key) or "").strip():
            return True
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL).strip()
        if out:
            return True
    except Exception:
        pass
    return False


def api_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "elisha-live-state-sync-v54-2",
    }


def request_instant_sync(reason: str = "db_write") -> bool:
    """Zero-RAM non-blocking trigger: tells render_start.py supervisor to sync within seconds."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "reason": str(reason or "db_write")[:80],
            "ts": time.time(),
            "ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
        }
        tmp = TRIGGER_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, TRIGGER_FILE)
        return True
    except Exception:
        return False


def peek_instant_sync_request() -> dict | None:
    if not TRIGGER_FILE.is_file():
        return None
    try:
        data = json.loads(TRIGGER_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    try:
        st = TRIGGER_FILE.stat()
        return {"reason": "manual_trigger", "ts": st.st_mtime}
    except Exception:
        return None


def clear_instant_sync_request(max_ts: float | None = None) -> None:
    try:
        if not TRIGGER_FILE.is_file():
            return
        if max_ts is not None:
            cur = peek_instant_sync_request()
            if cur and float(cur.get("ts") or 0) > (max_ts + 0.05):
                return
        TRIGGER_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def is_sqlite_file(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(16) == b"SQLite format 3\x00"
    except Exception:
        return False


def _unlink_sqlite_sidecars(db_path: Path) -> None:
    for suffix in ("-wal", "-shm", "-journal"):
        p = Path(str(db_path) + suffix)
        try:
            if p.exists():
                p.unlink(missing_ok=True)
        except Exception:
            pass


def _cleanup_stale_temps(max_age_sec: float = 600.0) -> None:
    """Remove abandoned .sync_work & /tmp media temp leftovers so Render disk never fills up."""
    now = time.time()
    work_root = ROOT / ".sync_work"
    if work_root.is_dir():
        for entry in work_root.iterdir():
            try:
                if (now - entry.stat().st_mtime) > max_age_sec:
                    if entry.is_dir():
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        entry.unlink(missing_ok=True)
            except Exception:
                pass
    tmp_dir = Path(tempfile.gettempdir())
    if tmp_dir.is_dir():
        for pat in ("elisha_vid_*", "elisha_vf_*"):
            for entry in tmp_dir.glob(pat):
                try:
                    if (now - entry.stat().st_mtime) > max_age_sec:
                        if entry.is_dir():
                            shutil.rmtree(entry, ignore_errors=True)
                        else:
                            entry.unlink(missing_ok=True)
                except Exception:
                    pass


def checkpoint_sqlite_wal(db_path: Path) -> None:
    if not db_path.is_file() or db_path.stat().st_size <= 0 or not is_sqlite_file(db_path):
        return
    wal_path = Path(str(db_path) + "-wal")
    if not wal_path.exists() or wal_path.stat().st_size == 0:
        return
    conn = None
    try:
        conn = sqlite3.connect(str(db_path), timeout=12.0)
        conn.execute("PRAGMA temp_store=MEMORY;")
        conn.execute("PRAGMA mmap_size=0;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _malloc_trim_libc() -> None:
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def safe_copy_file(src: Path, dst: Path) -> None:
    """Disk-I/O-safe SQLite online snapshot copy with retry + integrity verification (v54.3)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.stat().st_size > 0 and is_sqlite_file(src):
        checkpoint_sqlite_wal(src)
        last_exc: Exception | None = None
        for attempt in range(1, 4):
            src_conn = None
            dst_conn = None
            try:
                dst.unlink(missing_ok=True)
                _unlink_sqlite_sidecars(dst)

                src_conn = sqlite3.connect(str(src), timeout=20.0)
                src_conn.execute("PRAGMA busy_timeout=15000;")
                src_conn.execute("PRAGMA temp_store=MEMORY;")
                src_conn.execute("PRAGMA cache_size=-1000;")
                src_conn.execute("PRAGMA mmap_size=0;")
                src_conn.execute("PRAGMA query_only=ON;")

                dst_conn = sqlite3.connect(str(dst), timeout=20.0)
                dst_conn.execute("PRAGMA journal_mode=DELETE;")
                dst_conn.execute("PRAGMA synchronous=OFF;")
                dst_conn.execute("PRAGMA temp_store=MEMORY;")
                dst_conn.execute("PRAGMA cache_size=-1000;")
                dst_conn.execute("PRAGMA mmap_size=0;")

                with dst_conn:
                    src_conn.backup(dst_conn, pages=64, sleep=0.02)
                # Verify staged DB is readable before closing
                dst_conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
                return
            except Exception as exc:
                last_exc = exc
                if attempt < 3:
                    time.sleep(0.5 * attempt)
            finally:
                if dst_conn is not None:
                    try:
                        dst_conn.close()
                    except Exception:
                        pass
                if src_conn is not None:
                    try:
                        src_conn.close()
                    except Exception:
                        pass
                _unlink_sqlite_sidecars(dst)

        # Never silently upload a raw half-written WAL snapshot of critical quiz_bot.db!
        wal_active = Path(str(src) + "-wal").is_file() and Path(str(src) + "-wal").stat().st_size > 0
        if src.name == "quiz_bot.db" or wal_active:
            raise RuntimeError(f"SQLite online backup failed for {src.name}: {last_exc}")
    shutil.copy2(src, dst)


def _is_syncable_json(rel: str, fname: str) -> bool:
    if not fname.lower().endswith(".json"):
        return False
    if fname.startswith("."):
        return False
    if rel in STATIC_JSON_EXACT:
        return False
    if "/" not in rel:
        return True
    for pref in SETTINGS_JSON_PREFIXES:
        if rel.startswith(pref):
            return True
    return False


def _is_syncable_persistent_asset(rel: str, fname: str, full: Path) -> bool:
    if fname.startswith("."):
        return False
    low = fname.lower()
    for pref, exts in PERSISTENT_ASSET_PREFIXES.items():
        if rel.startswith(pref) and low.endswith(exts):
            try:
                sz = full.stat().st_size
                if 0 < sz <= MAX_SINGLE_ASSET_BYTES:
                    return True
            except OSError:
                return False
    return False


def collect_state_files() -> list[tuple[Path, str]]:
    items: list[tuple[Path, str]] = []
    seen: set[str] = set()

    home_qb = Path.home() / "elisha_shared_question_bank.db"
    if home_qb.is_file():
        items.append((home_qb, "__HOME__/elisha_shared_question_bank.db"))
        seen.add("__HOME__/elisha_shared_question_bank.db")

    for env_name in sorted(ENV_EXACT):
        p = ROOT / env_name
        if p.is_file():
            items.append((p, env_name))
            seen.add(env_name)

    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fname in sorted(filenames):
            low = fname.lower()
            if any(bad in low for bad in SKIP_SUBSTRINGS):
                continue
            if low.endswith(("-wal", "-shm", "-journal")):
                continue
            # ELISHA_SESSION_SHIELD_V105: Never sync Termux-only or temp/dead .session files to Render
            # (Sharing one auth_key across Termux India IP & Render cloud IP causes Telegram to revoke all sessions!)
            if low in {
                "termux_reel_mtproto.session",
                "message_delete_temp.session",
                "personal_delete_worker.session",
                "scanbooks_cleanup.session",
                "telethon_cleanup.session",
                "mtproto_diagnostic.session",
                "elisha_quiz_reader.session",
            }:
                continue
            full = Path(dirpath) / fname
            rel = full.relative_to(ROOT).as_posix()
            if rel in seen or rel in ENV_EXACT:
                continue
            if (
                low.endswith((".db", ".sqlite", ".sqlite3", ".session"))
                or fname in KEY_NAMES
                or _is_syncable_json(rel, fname)
                or _is_syncable_persistent_asset(rel, fname, full)
            ):
                items.append((full, rel))
                seen.add(rel)

    return items


# ELISHA_SYNC_TURBO_V95: volatile telemetry files never trigger unnecessary 21MB backup storms
_VOLATILE_FP_SKIP_V95 = {
    "app/data/ai_key_telemetry.json",
    "app/data/provider_rotation_state.json",
    "app/data/ai_provider_usage.json",
    "app/data/ai_question_daily_key.json",
}


def compute_state_fingerprint() -> str:
    h = hashlib.sha256()
    for src, arcname in collect_state_files():
        if arcname in _VOLATILE_FP_SKIP_V95:
            continue
        try:
            st = src.stat()
            h.update(f"{arcname}|{st.st_size}|{st.st_mtime_ns}\n".encode("utf-8"))
        except OSError:
            continue
        wal = Path(str(src) + "-wal")
        if wal.is_file():
            try:
                wst = wal.stat()
                h.update(f"{arcname}-wal|{wst.st_size}|{wst.st_mtime_ns}\n".encode("utf-8"))
            except OSError:
                pass
    return h.hexdigest()


def _read_last_pushed_fingerprint() -> str:
    try:
        if FINGERPRINT_FILE.is_file():
            d = json.loads(FINGERPRINT_FILE.read_text(encoding="utf-8"))
            return str(d.get("fp") or "")
    except Exception:
        pass
    return ""


def read_last_sync_info() -> dict[str, Any]:
    try:
        if FINGERPRINT_FILE.is_file():
            d = json.loads(FINGERPRINT_FILE.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
    except Exception:
        pass
    return {}


def _write_last_pushed_fingerprint(fp: str, reason: str = "") -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "fp": fp,
            "ts": time.time(),
            "ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            "reason": reason,
        }
        tmp = FINGERPRINT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, FINGERPRINT_FILE)
    except Exception:
        pass


def _acquire_file_lock():
    """Re-entrant thread + cross-process exclusive lock (zero same-process deadlock)."""
    global _LOCK_DEPTH, _LOCK_FH
    _THREAD_LOCK.acquire()
    try:
        if _LOCK_DEPTH == 0:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            fh = open(LOCK_FILE, "a+", encoding="utf-8")
            if fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            _LOCK_FH = fh
        _LOCK_DEPTH += 1
        return _LOCK_FH
    except Exception:
        _THREAD_LOCK.release()
        raise


def _release_file_lock(f=None) -> None:
    global _LOCK_DEPTH, _LOCK_FH
    try:
        if _LOCK_DEPTH > 0:
            _LOCK_DEPTH -= 1
        if _LOCK_DEPTH == 0 and _LOCK_FH is not None:
            fh = _LOCK_FH
            _LOCK_FH = None
            try:
                if fcntl is not None:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                fh.close()
            except Exception:
                pass
    finally:
        try:
            _THREAD_LOCK.release()
        except RuntimeError:
            pass


def get_or_create_release(token: str) -> dict:
    headers = api_headers(token)
    url = f"https://api.github.com/repos/{BACKUP_REPO}/releases/tags/{RELEASE_TAG}"
    r = requests.get(url, headers=headers, timeout=30)
    if r.status_code == 200:
        return r.json()
    if r.status_code != 404:
        raise RuntimeError(f"Release lookup failed ({r.status_code}): {r.text[:250]}")

    create_url = f"https://api.github.com/repos/{BACKUP_REPO}/releases"
    payload = {
        "tag_name": RELEASE_TAG,
        "name": "ELISHA Live State Sync",
        "body": "Private Termux <-> Render zero-loss state vault (DBs, ALL settings JSONs, uploaded PDFs, avatars, sessions & rolling backups).",
    }
    r2 = requests.post(create_url, headers=headers, json=payload, timeout=30)
    if r2.status_code not in (200, 201):
        raise RuntimeError(f"Release create failed ({r2.status_code}): {r2.text[:250]}")
    return r2.json()


def _rename_release_asset(headers: dict[str, str], asset_url: str, new_name: str) -> bool:
    try:
        r = requests.patch(asset_url, headers=headers, json={"name": new_name}, timeout=30)
        return r.status_code in (200, 201)
    except Exception:
        return False


def _delete_release_asset(headers: dict[str, str], asset_url: str) -> bool:
    try:
        r = requests.delete(asset_url, headers=headers, timeout=30)
        return r.status_code in (200, 204, 404)
    except Exception:
        return False


def _asset_age_sec(asset: dict[str, Any] | None) -> float:
    if not isinstance(asset, dict):
        return 1e9
    raw = str(asset.get("updated_at") or asset.get("created_at") or "")
    if not raw:
        return 1e9
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except Exception:
        return 1e9


def _atomic_upload_and_rotate(token: str, zip_path: Path) -> None:
    """Zero-downtime upload: upload staging zip first, then promote to LIVE.
    Rotates BAK1 -> BAK2 -> BAK3 at most once per BACKUP_ROTATE_INTERVAL_SEC (10 min)
    so fast 15s syncs keep true historical restore points instead of 4 identical backups!
    """
    rel = get_or_create_release(token)
    headers = api_headers(token)
    existing_assets = {str(a.get("name") or ""): a for a in rel.get("assets", [])}

    for name, a in list(existing_assets.items()):
        if name.startswith("elisha_live_state.staging."):
            _delete_release_asset(headers, a["url"])
            existing_assets.pop(name, None)

    staging_name = f"elisha_live_state.staging.{int(time.time())}.zip"
    upload_url = f"https://uploads.github.com/repos/{BACKUP_REPO}/releases/{rel['id']}/assets?name={staging_name}"
    up_headers = dict(headers)
    up_headers["Content-Type"] = "application/zip"
    with open(zip_path, "rb") as f:
        up_r = requests.post(upload_url, headers=up_headers, data=f, timeout=240)
    if up_r.status_code not in (200, 201):
        raise RuntimeError(f"Staging asset upload failed ({up_r.status_code}): {up_r.text[:250]}")
    staged_asset = up_r.json()
    staged_url = staged_asset["url"]

    bak1 = existing_assets.get(ROLLING_BAK_NAMES[0])
    should_rotate_bak = (bak1 is None) or (_asset_age_sec(bak1) >= BACKUP_ROTATE_INTERVAL_SEC)

    if ASSET_NAME in existing_assets:
        live_asset = existing_assets[ASSET_NAME]
        if should_rotate_bak:
            if ROLLING_BAK_NAMES[-1] in existing_assets:
                _delete_release_asset(headers, existing_assets[ROLLING_BAK_NAMES[-1]]["url"])
            for idx in range(len(ROLLING_BAK_NAMES) - 2, -1, -1):
                src_name = ROLLING_BAK_NAMES[idx]
                dst_name = ROLLING_BAK_NAMES[idx + 1]
                if src_name in existing_assets:
                    if not _rename_release_asset(headers, existing_assets[src_name]["url"], dst_name):
                        _delete_release_asset(headers, existing_assets[src_name]["url"])
            if not _rename_release_asset(headers, live_asset["url"], ROLLING_BAK_NAMES[0]):
                if not _delete_release_asset(headers, live_asset["url"]):
                    raise RuntimeError("Could not rotate or delete previous live asset.")
        else:
            if not _delete_release_asset(headers, live_asset["url"]):
                raise RuntimeError("Could not replace previous live asset.")

    if not _rename_release_asset(headers, staged_url, ASSET_NAME):
        direct_url = f"https://uploads.github.com/repos/{BACKUP_REPO}/releases/{rel['id']}/assets?name={ASSET_NAME}"
        with open(zip_path, "rb") as f:
            up2 = requests.post(direct_url, headers=up_headers, data=f, timeout=240)
        _delete_release_asset(headers, staged_url)
        if up2.status_code not in (200, 201):
            raise RuntimeError(f"Direct asset promotion failed ({up2.status_code}): {up2.text[:250]}")


def list_remote_snapshots() -> list[dict[str, Any]]:
    token = get_token()
    headers = api_headers(token)
    url = f"https://api.github.com/repos/{BACKUP_REPO}/releases/tags/{RELEASE_TAG}"
    r = requests.get(url, headers=headers, timeout=20)
    if r.status_code != 200:
        return []
    assets = r.json().get("assets", [])
    wanted = [ASSET_NAME, *ROLLING_BAK_NAMES]
    by_name = {str(a.get("name") or ""): a for a in assets}
    out: list[dict[str, Any]] = []
    for slot_idx, name in enumerate(wanted):
        a = by_name.get(name)
        if not a:
            continue
        updated_raw = str(a.get("updated_at") or a.get("created_at") or "")
        ist_str = updated_raw
        try:
            dt = datetime.fromisoformat(updated_raw.replace("Z", "+00:00")).astimezone(IST)
            ist_str = dt.strftime("%d %b %Y, %I:%M %p IST")
        except Exception:
            pass
        out.append({
            "slot": "live" if slot_idx == 0 else f"bak{slot_idx}",
            "name": name,
            "size_mb": round(int(a.get("size") or 0) / (1024 * 1024), 2),
            "updated_at": updated_raw,
            "updated_ist": ist_str,
        })
    return out


def push_state_detailed(*, only_if_changed: bool = False, reason: str = "manual") -> dict:
    token = get_token()
    lock_fh = _acquire_file_lock()
    try:
        fp_before = compute_state_fingerprint()
        if only_if_changed and fp_before == _read_last_pushed_fingerprint():
            return {"pushed": False, "skipped": True, "reason": "unchanged"}

        files = collect_state_files()
        if not files:
            raise RuntimeError("No state files found to push.")

        t0 = time.monotonic()
        _cleanup_stale_temps(max_age_sec=600.0)
        work_root = ROOT / ".sync_work"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="push_", dir=str(work_root)) as tmp:
            tmp_dir = Path(tmp)
            zip_path = tmp_dir / ASSET_NAME

            counts = {"db": 0, "json": 0, "pdf": 0, "media": 0, "session": 0, "env_key": 0}
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
                for db_idx, (src, arcname) in enumerate(files):
                    low = arcname.lower()
                    if low.endswith((".db", ".sqlite", ".sqlite3")):
                        stage_file = tmp_dir / f"snap_{db_idx}.sqlite"
                        try:
                            safe_copy_file(src, stage_file)
                            zf.write(stage_file, arcname)
                            counts["db"] += 1
                        finally:
                            stage_file.unlink(missing_ok=True)
                            _unlink_sqlite_sidecars(stage_file)
                    else:
                        zf.write(src, arcname)
                        if low.endswith(".json"):
                            counts["json"] += 1
                        elif low.endswith(".pdf"):
                            counts["pdf"] += 1
                        elif low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                            counts["media"] += 1
                        elif low == "termux_reel_mtproto.session":
                            continue
                        elif low.endswith(".session"):
                            counts["session"] += 1
                        else:
                            counts["env_key"] += 1

                meta = {
                    "version": "v54.3-vault-io-safe",
                    "pushed_ts": time.time(),
                    "pushed_ist": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
                    "host": "render" if os.environ.get("RENDER") or os.environ.get("ELISHA_RENDER_MANAGED") else "local",
                    "reason": reason,
                    "total_files": len(files),
                    "counts": counts,
                }
                zf.writestr("__sync_meta__.json", json.dumps(meta, indent=2))

            size_mb = round(zip_path.stat().st_size / (1024 * 1024), 2)
            last_err: Exception | None = None
            for attempt in range(1, 4):
                try:
                    _atomic_upload_and_rotate(token, zip_path)
                    last_err = None
                    break
                except Exception as exc:
                    last_err = exc
                    if attempt < 3:
                        time.sleep(2.0 * attempt)
            if last_err is not None:
                raise last_err

            fp_after = compute_state_fingerprint()
            _write_last_pushed_fingerprint(fp_after, reason=reason)
            elapsed = round(time.monotonic() - t0, 1)
            print(
                f"☁️ Vault Synced {len(files)} files ({counts['db']} DBs, {counts['json']} JSON, "
                f"{counts['pdf']} PDFs, {counts['media']} media, {counts['session']} sessions, "
                f"{counts['env_key']} keys) [{size_mb:.2f} MB] in {elapsed:.1f}s (reason={reason})",
                flush=True,
            )
            return {
                "pushed": True,
                "total": len(files),
                "counts": counts,
                "size_mb": size_mb,
                "elapsed_sec": elapsed,
                "reason": reason,
            }
    finally:
        _release_file_lock(lock_fh)
        gc.collect()
        _malloc_trim_libc()


def push_state(*, only_if_changed: bool = False, reason: str = "manual") -> bool:
    res = push_state_detailed(only_if_changed=only_if_changed, reason=reason)
    return bool(res.get("pushed"))


def pull_state(asset_name: str = ASSET_NAME) -> dict:
    token = get_token()
    lock_fh = _acquire_file_lock()
    try:
        headers = api_headers(token)
        url = f"https://api.github.com/repos/{BACKUP_REPO}/releases/tags/{RELEASE_TAG}"
        r = requests.get(url, headers=headers, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"Live state release not found ({r.status_code}): {r.text[:200]}")

        assets = r.json().get("assets", [])
        asset = next((a for a in assets if a.get("name") == asset_name), None)

        if not asset and asset_name == ASSET_NAME:
            staged = sorted(
                [a for a in assets if str(a.get("name") or "").startswith("elisha_live_state.staging.")],
                key=lambda x: str(x.get("updated_at") or ""),
                reverse=True,
            )
            if staged:
                asset = staged[0]
                print(f"⚠️ {ASSET_NAME} absent; auto-recovering from {asset['name']}", flush=True)
            else:
                for bak in ROLLING_BAK_NAMES:
                    cand = next((a for a in assets if a.get("name") == bak), None)
                    if cand:
                        asset = cand
                        print(f"⚠️ {ASSET_NAME} absent; auto-recovering from rolling backup {bak}", flush=True)
                        break

        if not asset:
            raise RuntimeError(f"Asset {asset_name} missing in release {RELEASE_TAG}.")

        dl_headers = dict(headers)
        dl_headers["Accept"] = "application/octet-stream"
        resp = requests.get(asset["url"], headers=dl_headers, allow_redirects=False, timeout=60)
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
            stream_resp = requests.get(resp.headers["Location"], stream=True, timeout=240)
        else:
            stream_resp = resp
        stream_resp.raise_for_status()

        meta: dict = {}
        work_root = ROOT / ".sync_work"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pull_", dir=str(work_root)) as tmp:
            zip_path = Path(tmp) / ASSET_NAME
            with open(zip_path, "wb") as f:
                for chunk in stream_resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

            restored = 0
            with zipfile.ZipFile(zip_path, "r") as zf:
                for member in zf.namelist():
                    if member.endswith("/") or member == "data/miniapp_public_url.txt":
                        continue
                    if member == "__sync_meta__.json":
                        try:
                            meta = json.loads(zf.read(member).decode("utf-8"))
                        except Exception:
                            pass
                        continue
                    if member.startswith("__HOME__/"):
                        dest = Path.home() / member[len("__HOME__/"):]
                    else:
                        dest = ROOT / member
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    tmp_dest = dest.with_name(dest.name + ".sync_tmp")
                    with zf.open(member) as src, open(tmp_dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)

                    is_db_member = member.lower().endswith((".db", ".sqlite", ".sqlite3"))
                    restored_inplace = False

                    # LIVE-SAFE RESTORE (v54.3): If destination SQLite DB already exists and is readable,
                    # restore IN-PLACE via SQLite Online Backup API so live bot.py WAL handles never break!
                    if is_db_member and dest.is_file() and dest.stat().st_size > 0 and is_sqlite_file(tmp_dest):
                        src_c = None
                        dst_c = None
                        try:
                            src_c = sqlite3.connect(str(tmp_dest), timeout=15.0)
                            src_c.execute("PRAGMA temp_store=MEMORY;")
                            src_c.execute("PRAGMA query_only=ON;")
                            dst_c = sqlite3.connect(str(dest), timeout=15.0)
                            dst_c.execute("PRAGMA busy_timeout=12000;")
                            dst_c.execute("PRAGMA temp_store=MEMORY;")
                            dst_c.execute("PRAGMA mmap_size=0;")
                            # Quick check that dest is openable (if corrupted/disk-IO-broken, fall back to atomic replace!)
                            dst_c.execute("SELECT count(*) FROM sqlite_master").fetchone()
                            with dst_c:
                                src_c.backup(dst_c, pages=128, sleep=0.01)
                            restored_inplace = True
                        except Exception:
                            restored_inplace = False
                        finally:
                            if dst_c is not None:
                                try:
                                    dst_c.close()
                                except Exception:
                                    pass
                            if src_c is not None:
                                try:
                                    src_c.close()
                                except Exception:
                                    pass

                    if restored_inplace:
                        tmp_dest.unlink(missing_ok=True)
                        _unlink_sqlite_sidecars(tmp_dest)
                    else:
                        if is_db_member:
                            _unlink_sqlite_sidecars(dest)
                        os.replace(tmp_dest, dest)
                        if is_db_member:
                            _unlink_sqlite_sidecars(dest)
                    restored += 1

            size_mb = zip_path.stat().st_size / (1024 * 1024)
            fp_now = compute_state_fingerprint()
            _write_last_pushed_fingerprint(fp_now, reason=f"pulled:{asset['name']}")
            meta_txt = f" | snapshot={meta.get('pushed_ist', 'legacy')} ({meta.get('reason', '-')})" if meta else ""
            print(
                f"✅ Vault Pulled & restored {restored} files ({size_mb:.2f} MB) from {BACKUP_REPO}/{asset['name']}{meta_txt}",
                flush=True,
            )
            meta["restored"] = restored
            meta["asset_name"] = asset["name"]
            meta["size_mb"] = round(size_mb, 2)
        return meta
    finally:
        _release_file_lock(lock_fh)
        gc.collect()
        _malloc_trim_libc()


import sync_guard
sync_guard.install_guards(globals())

if __name__ == "__main__":
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
    reason_arg = (sys.argv[2] if len(sys.argv) > 2 else "cli").strip() or "cli"
    if cmd == "push":
        push_state(only_if_changed=False, reason=reason_arg)
    elif cmd == "push-dirty":
        pushed = push_state(only_if_changed=True, reason=reason_arg)
        sys.exit(0 if pushed else 20)
    elif cmd == "pull":
        pull_state()
    elif cmd == "repair":
        res = sync_guard.repair_sqlite_db()
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 1)
    elif cmd == "pull-bak":
        idx = int(reason_arg) if reason_arg.isdigit() else 1
        idx = max(1, min(len(ROLLING_BAK_NAMES), idx))
        pull_state(asset_name=ROLLING_BAK_NAMES[idx - 1])
    elif cmd == "snapshots":
        snaps = list_remote_snapshots()
        print(f"Cloud Vault Snapshots ({BACKUP_REPO} @ {RELEASE_TAG}):")
        for s in snaps:
            print(f"  [{s['slot']}] {s['name']} — {s['size_mb']:.2f} MB — {s['updated_ist']}")
    elif cmd == "fp":
        print(compute_state_fingerprint())
    elif cmd == "list":
        files = collect_state_files()
        print(f"Total synced state files: {len(files)}")
        for _, rel in files:
            print(" ", rel)
    else:
        print("Usage: python sync_state.py [push|push-dirty|pull|repair|pull-bak <1|2|3>|snapshots|fp|list] [reason]")
        sys.exit(1)

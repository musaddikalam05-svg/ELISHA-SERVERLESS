"""ELISHA Sync Protection Guard v54.2 — Error-522 WAL-Safe Check, Tail-Pad Salvage Auto-Heal & Anti-Wipe."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import struct
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "quiz_bot.db"
MINIAPP_DB_PATH = ROOT / "data" / "elisha_miniapp_pro.db"
GUARD_STATE_FILE = ROOT / "data" / ".sync_guard_state.json"
LEGACY_GUARD_STATE_FILE = Path(tempfile.gettempdir()) / "elisha_sync_guard_state.json"

MIN_USERS = int(os.environ.get("SYNC_GUARD_MIN_USERS", "5000"))
MIN_QB = int(os.environ.get("SYNC_GUARD_MIN_QB", "1000"))
MIN_DB_MB = float(os.environ.get("SYNC_GUARD_MIN_DB_MB", "5.0"))
MIN_ZIP_MB = float(os.environ.get("SYNC_GUARD_MIN_ZIP_MB", "6.0"))


def _inspect_single_conn(db_path: Path) -> tuple[bool, str, dict[str, Any]]:
    size_mb = db_path.stat().st_size / (1024 * 1024)
    if size_mb < MIN_DB_MB:
        return False, f"quiz_bot.db too small ({size_mb:.2f} MB < {MIN_DB_MB} MB)", {"size_mb": round(size_mb, 2)}
    con = None
    try:
        con = sqlite3.connect(str(db_path), timeout=20.0)
        con.execute("PRAGMA busy_timeout=15000;")
        con.execute("PRAGMA mmap_size=0;")
        try:
            con.execute("PRAGMA wal_checkpoint(PASSIVE);")
        except Exception:
            pass
        chk = con.execute("PRAGMA quick_check(1);").fetchone()
        if not chk or str(chk[0]).lower() != "ok":
            return False, f"sqlite quick_check failed: {chk}", {"size_mb": round(size_mb, 2)}
        users = int(con.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        qb = int(con.execute("SELECT COUNT(*) FROM question_bank").fetchone()[0])
        info = {"users": users, "qb": qb, "size_mb": round(size_mb, 2)}
        if users < MIN_USERS or qb < MIN_QB:
            return False, f"row count below guard floor (users={users}, qb={qb})", info
        return True, f"healthy (users={users}, qb={qb}, {size_mb:.2f} MB)", info
    except Exception as exc:
        return False, f"sqlite inspect error: {exc}", {"size_mb": round(size_mb, 2)}
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def _inspect_via_online_snapshot(db_path: Path) -> tuple[bool, str, dict[str, Any]]:
    """Copy via SQLite online backup API to a temp file and verify (eliminates live-WAL error 522 false alarms)."""
    work_root = ROOT / ".sync_work"
    work_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="chk_", dir=str(work_root)) as td:
        snap = Path(td) / "snap.db"
        src_con = None
        dst_con = None
        try:
            src_con = sqlite3.connect(str(db_path), timeout=20.0)
            src_con.execute("PRAGMA busy_timeout=15000;")
            src_con.execute("PRAGMA mmap_size=0;")
            dst_con = sqlite3.connect(str(snap))
            dst_con.execute("PRAGMA mmap_size=0;")
            with dst_con:
                src_con.backup(dst_con, pages=64)
        except Exception as exc:
            return False, f"snapshot backup failed: {exc}", {}
        finally:
            for c in (dst_con, src_con):
                if c is not None:
                    try:
                        c.close()
                    except Exception:
                        pass
        return _inspect_single_conn(snap)


def _inspect_db(db_path: Path = DB_PATH) -> tuple[bool, str, dict[str, Any]]:
    """WAL-safe multi-attempt health check; falls back to online snapshot check on transient error 522/busy."""
    if not db_path.exists():
        return False, "quiz_bot.db missing", {}

    last_detail = ""
    last_info: dict[str, Any] = {}
    for attempt in range(2):
        ok, detail, info = _inspect_single_conn(db_path)
        if ok:
            return True, detail, info
        last_detail, last_info = detail, info
        if any(tok in detail.lower() for tok in ("522", "locked", "busy", "unable to get the page", "disk i/o")):
            time.sleep(0.35 * (attempt + 1))
            continue
        break

    snap_ok, snap_detail, snap_info = _inspect_via_online_snapshot(db_path)
    if snap_ok:
        return True, f"{snap_detail} [via-online-snapshot]", snap_info

    return False, last_detail or snap_detail, last_info or snap_info


def _make_padded_salvage_copy(src_db: Path, dst_copy: Path) -> Path:
    """Copy a truncated SQLite DB and zero-pad missing tail pages to match header page count
    so SQLite stops failing with error 522 (SQLITE_IOERR_SHORT_READ) on healthy tables!
    """
    shutil.copy2(src_db, dst_copy)
    try:
        hdr = dst_copy.read_bytes()[:32]
        if len(hdr) == 32 and hdr[:16] == b"SQLite format 3\x00":
            page_sz = struct.unpack(">H", hdr[16:18])[0]
            if page_sz == 1:
                page_sz = 65536
            declared_pages = struct.unpack(">I", hdr[28:32])[0]
            expected_bytes = page_sz * declared_pages
            cur_sz = dst_copy.stat().st_size
            # Pad missing tail up to 64 MB if truncated
            if page_sz >= 512 and expected_bytes > cur_sz and (expected_bytes - cur_sz) <= 64 * 1024 * 1024:
                with open(dst_copy, "ab") as f:
                    remaining = expected_bytes - cur_sz
                    chunk = b"\x00" * 65536
                    while remaining > 0:
                        w = min(remaining, len(chunk))
                        f.write(chunk[:w])
                        remaining -= w
    except Exception:
        pass
    return dst_copy


def repair_sqlite_db(db_path: Path = DB_PATH, *, enforce_floor: bool = True) -> dict[str, Any]:
    """Safely salvage and rebuild a SQLite DB hit by error 522 (SQLITE_IOERR_SHORT_READ) or page corruption.

    Tries:
      1) Online VACUUM INTO (heals broken freelist/WAL pages cleanly)
      2) Header-aware tail-pad + per-table row-by-row salvage into a brand-new SQLite file
    Only swaps the rebuilt DB in if `PRAGMA quick_check(1) == 'ok'` AND row floors pass!
    """
    if not db_path.is_file():
        return {"ok": False, "detail": f"{db_path.name} missing"}

    ok0, detail0, info0 = _inspect_db(db_path)
    if ok0:
        return {"ok": True, "repaired": False, "detail": detail0, "info": info0}

    work_root = ROOT / ".sync_work"
    work_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="repair_", dir=str(work_root)) as td:
        td_path = Path(td)
        rebuilt = td_path / f"rebuilt_{db_path.name}"
        method_used = ""

        # Method A: VACUUM INTO
        src_con = None
        try:
            src_con = sqlite3.connect(str(db_path), timeout=20.0)
            src_con.execute("PRAGMA busy_timeout=15000;")
            src_con.execute("PRAGMA mmap_size=0;")
            escaped = str(rebuilt).replace("'", "''")
            src_con.execute(f"VACUUM INTO '{escaped}'")
            method_used = "vacuum_into"
        except Exception:
            if rebuilt.exists():
                rebuilt.unlink(missing_ok=True)
        finally:
            if src_con is not None:
                try:
                    src_con.close()
                except Exception:
                    pass

        def _verify_candidate(cand: Path) -> tuple[bool, str, dict[str, Any]]:
            if not cand.is_file() or cand.stat().st_size <= 0:
                return False, "empty candidate", {}
            if enforce_floor:
                return _inspect_single_conn(cand)
            c = None
            try:
                c = sqlite3.connect(str(cand), timeout=15.0)
                chk = c.execute("PRAGMA quick_check(1);").fetchone()
                if not chk or str(chk[0]).lower() != "ok":
                    return False, f"quick_check={chk}", {}
                return True, "ok", {"size_mb": round(cand.stat().st_size / (1024 * 1024), 2)}
            except Exception as exc:
                return False, str(exc), {}
            finally:
                if c is not None:
                    try:
                        c.close()
                    except Exception:
                        pass

        cand_ok, cand_detail, cand_info = _verify_candidate(rebuilt)

        # Method B: Header-aware tail-pad + per-table row-by-row salvage (recovers past error-522 truncated pages!)
        if not cand_ok:
            if rebuilt.exists():
                rebuilt.unlink(missing_ok=True)
            method_used = "table_salvage"
            padded_src = _make_padded_salvage_copy(db_path, td_path / "salvage_src.db")
            src_con = None
            dst_con = None
            try:
                src_con = sqlite3.connect(str(padded_src), timeout=20.0)
                src_con.execute("PRAGMA busy_timeout=15000;")
                src_con.execute("PRAGMA mmap_size=0;")
                dst_con = sqlite3.connect(str(rebuilt))
                dst_con.execute("PRAGMA synchronous=OFF;")
                dst_con.execute("PRAGMA journal_mode=MEMORY;")

                schema_rows = src_con.execute(
                    "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
                    "ORDER BY CASE type WHEN 'table' THEN 1 WHEN 'index' THEN 2 WHEN 'trigger' THEN 3 ELSE 4 END"
                ).fetchall()

                table_names: list[str] = []
                deferred_sql: list[str] = []
                for obj_type, obj_name, obj_sql in schema_rows:
                    if obj_type == "table":
                        try:
                            dst_con.execute(obj_sql)
                            table_names.append(str(obj_name))
                        except Exception:
                            pass
                    else:
                        deferred_sql.append(str(obj_sql))
                dst_con.commit()

                for tname in table_names:
                    qt = '"' + tname.replace('"', '""') + '"'
                    try:
                        cols_info = src_con.execute(f"PRAGMA table_info({qt})").fetchall()
                        if not cols_info:
                            continue
                        col_names = [str(r[1]) for r in cols_info]
                        qcols = ", ".join('"' + c.replace('"', '""') + '"' for c in col_names)
                        placeholders = ", ".join("?" for _ in col_names)
                        ins_sql = f"INSERT OR IGNORE INTO {qt} ({qcols}) VALUES ({placeholders})"

                        cur = src_con.execute(f"SELECT {qcols} FROM {qt}")
                        batch: list[tuple[Any, ...]] = []
                        while True:
                            try:
                                row = cur.fetchone()
                            except sqlite3.DatabaseError:
                                break
                            if row is None:
                                break
                            batch.append(row)
                            if len(batch) >= 500:
                                dst_con.executemany(ins_sql, batch)
                                batch.clear()
                        if batch:
                            dst_con.executemany(ins_sql, batch)
                        dst_con.commit()
                    except Exception:
                        continue

                for sql_stmt in deferred_sql:
                    try:
                        dst_con.execute(sql_stmt)
                    except Exception:
                        pass
                dst_con.execute("PRAGMA journal_mode=WAL;")
                dst_con.commit()
            except Exception as exc:
                cand_detail = f"salvage error: {exc}"
            finally:
                for c in (dst_con, src_con):
                    if c is not None:
                        try:
                            c.close()
                        except Exception:
                            pass

            cand_ok, cand_detail, cand_info = _verify_candidate(rebuilt)

        if not cand_ok:
            return {"ok": False, "repaired": False, "detail": f"Repair could not pass guard: {cand_detail}"}

        bak_path = db_path.with_name(db_path.name + ".pre_repair_bak")
        try:
            shutil.copy2(db_path, bak_path)
        except Exception:
            pass
        for suf in ("-wal", "-shm", "-journal"):
            Path(str(db_path) + suf).unlink(missing_ok=True)
        tmp_swap = db_path.with_name(db_path.name + ".repair_tmp")
        shutil.copy2(rebuilt, tmp_swap)
        os.replace(tmp_swap, db_path)
        print(f"🛠️ AUTO-HEALED {db_path.name} via {method_used}: {cand_detail}", flush=True)
        return {"ok": True, "repaired": True, "method": method_used, "detail": cand_detail, "info": cand_info}


def _quick_check_sqlite(db_path: Path) -> bool:
    if not db_path.is_file() or db_path.stat().st_size <= 0:
        return False
    con = None
    try:
        con = sqlite3.connect(str(db_path), timeout=10)
        con.execute("PRAGMA busy_timeout=8000;")
        chk = con.execute("PRAGMA quick_check(1);").fetchone()
        return bool(chk and str(chk[0]).lower() == "ok")
    except Exception:
        return False
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def _read_guard_state() -> dict[str, Any]:
    for fp in (GUARD_STATE_FILE, LEGACY_GUARD_STATE_FILE):
        try:
            if fp.exists():
                return json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _write_guard_state(data: dict[str, Any]) -> None:
    for fp in (GUARD_STATE_FILE, LEGACY_GUARD_STATE_FILE):
        try:
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(json.dumps(data), encoding="utf-8")
        except Exception:
            pass


def _get_token(ns: dict[str, Any]) -> str:
    for env_key in ("BACKUP_GH_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = (os.environ.get(env_key) or "").strip()
        if val:
            return val
    fn = ns.get("get_token") or ns.get("_github_token") or ns.get("_get_token")
    if callable(fn):
        try:
            return str(fn() or "").strip()
        except Exception:
            pass
    return ""


def _get_remote_asset_info(ns: dict[str, Any], asset_name: str | None = None) -> dict[str, Any] | None:
    repo = str(ns.get("BACKUP_REPO") or "musaddikalam05-svg/elisha-bot-backup").strip()
    tag = str(ns.get("RELEASE_TAG") or "live-state").strip()
    target_name = str(asset_name or ns.get("ASSET_NAME") or "elisha_live_state.zip").strip()
    token = _get_token(ns)
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        r = requests.get(
            f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
            headers=headers,
            timeout=12,
        )
        if r.status_code != 200:
            return None
        for a in r.json().get("assets", []):
            if a.get("name") == target_name:
                return {
                    "updated_at": str(a.get("updated_at") or ""),
                    "size": int(a.get("size") or 0),
                }
    except Exception:
        return None
    return None


def install_guards(ns: dict[str, Any]) -> None:
    if ns.get("_ELISHA_SYNC_GUARD_INSTALLED"):
        return
    ns["_ELISHA_SYNC_GUARD_INSTALLED"] = True

    orig_push = ns.get("push_state_detailed")
    orig_pull = ns.get("pull_state")
    acq_lock = ns.get("_acquire_file_lock")
    rel_lock = ns.get("_release_file_lock")

    if callable(orig_push):
        def guarded_push_state_detailed(*args: Any, **kwargs: Any) -> dict[str, Any]:
            reason = str(kwargs.get("reason", "manual"))
            force = os.environ.get("FORCE_STATE_PUSH") == "1"

            lock_fh = acq_lock() if callable(acq_lock) else None
            try:
                if not force:
                    ok, detail, _ = _inspect_db(DB_PATH)
                    if not ok and any(tok in detail.lower() for tok in ("522", "unable to get the page", "malformed", "quick_check failed")):
                        print(f"⚠️ Detected SQLite issue ({detail}); attempting safe auto-heal...", flush=True)
                        rep = repair_sqlite_db(DB_PATH, enforce_floor=True)
                        if rep.get("ok"):
                            ok, detail = True, str(rep.get("detail") or "repaired")
                    if not ok:
                        print(f"🛡️ ANTI-WIPE BLOCKED push (reason={reason}): {detail}", flush=True)
                        return {"pushed": False, "skipped": True, "reason": f"anti_wipe_blocked:{detail}"}

                    reason_low = reason.lower()
                    is_shutdown = any(k in reason_low for k in ("shutdown", "exit", "sigterm", "stop"))
                    if is_shutdown:
                        remote = _get_remote_asset_info(ns)
                        state = _read_guard_state()
                        known_ts = str(state.get("remote_updated_at") or "")
                        if remote and known_ts and remote["updated_at"] > known_ts:
                            print(
                                f"🛡️ STALE-CONTAINER BLOCKED {reason} push: remote ({remote['updated_at']}) > local ({known_ts})",
                                flush=True,
                            )
                            return {"pushed": False, "skipped": True, "reason": "stale_shutdown_blocked"}

                res = orig_push(*args, **kwargs)
                if isinstance(res, dict) and res.get("pushed"):
                    remote = _get_remote_asset_info(ns)
                    ts = remote["updated_at"] if remote else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    sz = remote["size"] if remote else 0
                    _write_guard_state({"remote_updated_at": ts, "remote_size": sz})
                return res
            finally:
                if callable(rel_lock):
                    rel_lock(lock_fh)

        ns["push_state_detailed"] = guarded_push_state_detailed

    if callable(orig_pull):
        def guarded_pull_state(*args: Any, **kwargs: Any) -> dict[str, Any]:
            req_asset = kwargs.get("asset_name") or (args[0] if args else None)
            lock_fh = acq_lock() if callable(acq_lock) else None
            try:
                local_ok, local_detail, _ = _inspect_db(DB_PATH)
                local_mini_ok = _quick_check_sqlite(MINIAPP_DB_PATH)
                remote = _get_remote_asset_info(ns, asset_name=req_asset)
                if remote and remote["size"] < int(MIN_ZIP_MB * 1024 * 1024) and local_ok:
                    print(
                        f"🛡️ PULL-GUARD BLOCKED small remote zip ({remote['size'] / 1048576:.2f} MB) — keeping local DB ({local_detail})",
                        flush=True,
                    )
                    return {"restored": 0, "skipped": True, "reason": "remote_zip_too_small"}

                backup_tmp = Path(tempfile.gettempdir()) / "quiz_bot_pre_pull_guard.db"
                mini_backup_tmp = Path(tempfile.gettempdir()) / "miniapp_pre_pull_guard.db"
                if local_ok and DB_PATH.exists():
                    try:
                        shutil.copy2(DB_PATH, backup_tmp)
                    except Exception:
                        pass
                if local_mini_ok and MINIAPP_DB_PATH.exists():
                    try:
                        shutil.copy2(MINIAPP_DB_PATH, mini_backup_tmp)
                    except Exception:
                        pass

                try:
                    res = orig_pull(*args, **kwargs)
                    post_ok, post_detail, _ = _inspect_db(DB_PATH)
                    if not post_ok and backup_tmp.exists():
                        shutil.copy2(backup_tmp, DB_PATH)
                        if mini_backup_tmp.exists():
                            shutil.copy2(mini_backup_tmp, MINIAPP_DB_PATH)
                        print(
                            f"🛡️ PULL-GUARD ROLLED BACK bad remote DB ({post_detail}) — healthy local DB preserved!",
                            flush=True,
                        )
                        return {"restored": 0, "skipped": True, "reason": f"pull_rolled_back:{post_detail}"}
                    if local_mini_ok and MINIAPP_DB_PATH.exists() and not _quick_check_sqlite(MINIAPP_DB_PATH) and mini_backup_tmp.exists():
                        shutil.copy2(mini_backup_tmp, MINIAPP_DB_PATH)
                        print("🛡️ PULL-GUARD restored healthy local miniapp DB after corrupt remote copy.", flush=True)
                    if remote:
                        _write_guard_state({"remote_updated_at": remote["updated_at"], "remote_size": remote["size"]})
                    return res
                finally:
                    for tmpf in (backup_tmp, mini_backup_tmp):
                        try:
                            if tmpf.exists():
                                tmpf.unlink()
                        except Exception:
                            pass
            finally:
                if callable(rel_lock):
                    rel_lock(lock_fh)

        ns["pull_state"] = guarded_pull_state

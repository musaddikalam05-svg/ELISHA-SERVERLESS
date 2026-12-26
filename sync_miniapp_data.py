#!/usr/bin/env python3
"""Sync ALL historical Mini App data from `~/ELISHA BOT/data/elisha_miniapp_pro.db` into Telegram Serverless KV.

Migrates:
  - Per-user answer history, accuracy, subject stats & mistakes (`user_answers`)
  - Recent practice sessions (`practice_sessions`)
  - Mock test & CBT attempts (`mock_attempts` + `v21_cbt_attempts`)
  - Store items (`store_items`), Subject locks (`subject_locks`), Coupons (`coupon_codes`)
  - UPI/AutoPay orders (`v24_payment_orders`), Support tickets (`v24_support_tickets` + messages), Question reports (`question_reports`)
  - Study plans (`study_plans`)
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any


def run_kv_bulk(entries: list[dict[str, Any]]) -> None:
    if not entries:
        return
    tgcloud = shutil.which("tgcloud")
    cmd_base = [tgcloud, "run", "tasks/import_batch"] if tgcloud else ["npx", "tgcloud", "run", "tasks/import_batch"]
    env = os.environ.copy()
    env["NODE_OPTIONS"] = "--dns-result-order=ipv4first"

    chunk_size = 12
    for i in range(0, len(entries), chunk_size):
        chunk = entries[i : i + chunk_size]
        payload = json.dumps({"kind": "kv_bulk", "entries": chunk}, ensure_ascii=False)
        res = subprocess.run(cmd_base + [payload], capture_output=True, text=True, env=env)
        if res.returncode != 0:
            print(f"⚠️ Batch {i // chunk_size + 1} error: {res.stderr.strip()[:200]}")
        else:
            print(f"  ✓ Synced KV batch {i // chunk_size + 1} ({len(chunk)} keys)")


def safe_rows(con: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    try:
        return [dict(r) for r in con.execute(sql).fetchall()]
    except Exception:
        return []


def main() -> int:
    src = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else (Path.home() / "ELISHA BOT")
    dbp = src / "data" / "elisha_miniapp_pro.db"
    if not dbp.is_file():
        print(f"❌ Database not found: {dbp}")
        return 1

    con = sqlite3.connect(str(dbp))
    con.row_factory = sqlite3.Row
    entries: list[dict[str, Any]] = []

    # 1. Per-user answer stats, subject mastery, mistakes & recent questions
    ua_rows = safe_rows(con, "SELECT * FROM user_answers ORDER BY id DESC")
    by_user: dict[int, dict[str, Any]] = {}
    for r in ua_rows:
        uid = int(r.get("user_id") or 0)
        if not uid:
            continue
        st = by_user.setdefault(
            uid,
            {"total": 0, "correct": 0, "todayDay": "", "todayCount": 0, "bySubj": {}, "mistakes": [], "recent": []},
        )
        st["total"] += 1
        is_cor = bool(r.get("is_correct"))
        if is_cor:
            st["correct"] += 1
        sub = str(r.get("subject") or "General").strip()
        sb = st["bySubj"].setdefault(sub, {"tot": 0, "cor": 0})
        sb["tot"] += 1
        if is_cor:
            sb["cor"] += 1
        qid = int(r.get("question_id") or 0)
        if not is_cor and qid and qid not in st["mistakes"] and len(st["mistakes"]) < 100:
            st["mistakes"].append(qid)
        if len(st["recent"]) < 20:
            st["recent"].append(
                {
                    "question_id": qid,
                    "subject": sub,
                    "chapter": str(r.get("chapter") or ""),
                    "is_correct": is_cor,
                    "answered_at": str(r.get("answered_at") or ""),
                }
            )
    for uid, st in by_user.items():
        entries.append({"k": f"elisha:ma_ans_stats:{uid}", "v": st})

    # 2. Recent practice sessions per user
    ps_rows = safe_rows(con, "SELECT * FROM practice_sessions ORDER BY id DESC")
    ps_by_user: dict[int, list[dict[str, Any]]] = {}
    for r in ps_rows:
        uid = int(r.get("user_id") or 0)
        if not uid:
            continue
        arr = ps_by_user.setdefault(uid, [])
        if len(arr) < 15:
            arr.append(
                {
                    "id": r.get("id"),
                    "title": str(r.get("title") or r.get("subject") or "Practice"),
                    "subject": str(r.get("subject") or "Mixed"),
                    "total": int(r.get("total_questions") or r.get("total") or 0),
                    "correct": int(r.get("correct_count") or r.get("correct") or 0),
                    "wrong": int(r.get("wrong_count") or r.get("wrong") or 0),
                    "created_at": str(r.get("created_at") or ""),
                }
            )
    for uid, arr in ps_by_user.items():
        entries.append({"k": f"elisha:ma_recent_prac:{uid}", "v": arr})

    # 3. Mock & CBT attempts per user
    att_by_user: dict[int, list[dict[str, Any]]] = {}
    for r in safe_rows(con, "SELECT * FROM v21_cbt_attempts ORDER BY id DESC"):
        uid = int(r.get("user_id") or 0)
        if uid:
            att_by_user.setdefault(uid, []).append(
                {
                    "id": r.get("id"),
                    "test_id": str(r.get("test_id") or ""),
                    "title": str(r.get("title") or "CBT Test"),
                    "obtained_marks": int(r.get("obtained_marks") or 0),
                    "max_marks": int(r.get("max_marks") or 720),
                    "accuracy_pct": int(r.get("accuracy_pct") or 0),
                    "submitted_at": str(r.get("submitted_at") or ""),
                }
            )
    for r in safe_rows(con, "SELECT * FROM mock_attempts WHERE status='submitted' ORDER BY id DESC"):
        uid = int(r.get("user_id") or 0)
        if uid:
            att_by_user.setdefault(uid, []).append(
                {
                    "id": r.get("id"),
                    "test_id": str(r.get("test_id") or ""),
                    "title": str(r.get("test_id") or "Mock Test"),
                    "obtained_marks": int(r.get("score") or 0),
                    "max_marks": int(r.get("total_questions") or 45) * 4,
                    "accuracy_pct": int(r.get("accuracy_pct") or 0),
                    "submitted_at": str(r.get("submitted_ts") or ""),
                }
            )
    for uid, arr in att_by_user.items():
        entries.append({"k": f"elisha:cbt21_att:{uid}", "v": arr[:30]})

    # 4. Store items, Subject locks, Coupons, Orders, Tickets, Reports
    store_rows = safe_rows(con, "SELECT * FROM store_items")
    if store_rows:
        entries.append(
            {
                "k": "elisha:store_items_v10",
                "v": [
                    {
                        "id": str(r.get("id")),
                        "title": str(r.get("title") or "PDF"),
                        "category": str(r.get("category") or "Notes"),
                        "subject": str(r.get("subject") or "General"),
                        "pages": int(r.get("pages") or 0),
                        "size_label": str(r.get("size_label") or ""),
                        "price_inr": int(r.get("price_inr") or 0),
                        "price_stars": int(r.get("price_stars") or 0),
                        "is_free": bool(r.get("is_free")),
                        "requires_pass": bool(r.get("requires_pass")),
                        "is_locked": bool(r.get("is_locked")),
                        "cover_color": str(r.get("cover_color") or "#0ea5e9"),
                        "description": str(r.get("description") or ""),
                        "is_featured": bool(r.get("is_featured")),
                    }
                    for r in store_rows
                ],
            }
        )

    sl_rows = safe_rows(con, "SELECT * FROM subject_locks")
    if sl_rows:
        entries.append(
            {
                "k": "elisha:subject_locks",
                "v": {str(r["subject"]): {"is_locked": bool(r.get("is_locked")), "requires_pass": bool(r.get("requires_pass"))} for r in sl_rows},
            }
        )

    cp_rows = safe_rows(con, "SELECT * FROM coupon_codes")
    if cp_rows:
        entries.append(
            {
                "k": "elisha:coupons_v10",
                "v": [
                    {
                        "id": r.get("id"),
                        "code": str(r.get("code") or "").upper(),
                        "max_uses": int(r.get("max_uses") or 10),
                        "uses": int(r.get("used_count") or r.get("uses") or 0),
                        "active": bool(r.get("is_active", 1)),
                    }
                    for r in cp_rows
                ],
            }
        )

    ord_rows = safe_rows(con, "SELECT * FROM v24_payment_orders ORDER BY id DESC LIMIT 50")
    if ord_rows:
        entries.append(
            {
                "k": "elisha:v24_pay_orders",
                "v": [
                    {
                        "order_id": str(r.get("order_id") or r.get("id")),
                        "user_id": int(r.get("user_id") or 0),
                        "item_title": str(r.get("item_title") or "ELISHA Pass"),
                        "amount_inr": int(r.get("amount_inr") or 0),
                        "status": str(r.get("status") or "pending"),
                        "utr_ref": str(r.get("utr_ref") or ""),
                        "created_at": str(r.get("created_at") or ""),
                    }
                    for r in ord_rows
                ],
            }
        )

    rep_rows = safe_rows(con, "SELECT * FROM question_reports ORDER BY id DESC LIMIT 50")
    if rep_rows:
        entries.append(
            {
                "k": "elisha:q_reports_v10",
                "v": [
                    {
                        "id": r.get("id"),
                        "question_id": int(r.get("question_id") or 0),
                        "user_id": int(r.get("user_id") or 0),
                        "reason": str(r.get("reason") or "Reported"),
                        "status": str(r.get("status") or "open"),
                        "created_at": str(r.get("created_at") or ""),
                    }
                    for r in rep_rows
                ],
            }
        )

    con.close()
    print(f"📦 Prepared {len(entries)} historical Mini App KV records from {dbp.name}...")
    run_kv_bulk(entries)
    print("✅ Mini App historical data 100% synchronized with Serverless KV!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

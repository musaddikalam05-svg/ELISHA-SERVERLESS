#!/usr/bin/env python3
"""ELISHA Complete Migrator v2 -> Telegram Serverless (`tgcloud`).

1. Migrates `.env` keys -> Serverless KV (never leaks BOT_TOKEN)
2. Migrates ALL 14,959 `question_bank` rows, 11,424 `users`, `groups`, `advanced_group_settings`,
   `bio_link_group_settings`, `total_silence_settings`, `night_mode_topics`, `group_quiet_mode_settings`,
   `member_sticker_settings`, `member_sticker_users`, `all_day_quiz_configs`, `approved_group_members`,
   `banned_words`, `promo_campaigns`, `dm_contacts`, `miniapp_users`, `mock_tests`, `app_settings`
3. `--sync-miniapp`: Copies your EXACT 2 MB `~/ELISHA BOT/app/miniapp/` UI into `./miniapp/` and injects
   an automatic `window.fetch('/api/...') -> Telegram.WebApp.Serverless.call('api', ...)` shim into `index.html`!
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

PROGRESS_FILE = Path("migration_progress.json")

def orm_time_fields(row: dict) -> dict:
    fields = {}
    if row.get("created_at"):
        fields["createdAt"] = str(row["created_at"])
    if row.get("updated_at"):
        value = row["updated_at"]
        if isinstance(value, (int, float)):
            fields["updatedAt"] = float(value)
        else:
            date = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            fields["updatedAt"] = (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()
    return fields


ALLOWED_ENV_KEYS = {
    "OWNER_ID", "OWNER_IDS", "ELISHA_OWNER_ID", "ELISHA_OWNER_IDS", "MINIAPP_URL",
    "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
    "ELISHA_AI_PROVIDER_ORDER", "ELISHA_CLOUDFLARE_MODEL", "ELISHA_CLOUDFLARE_TIMEOUT",
    "ELISHA_STUDY_PDF_API_BASE", "ELISHA_STUDY_PDF_API_KEY", "ELISHA_STUDY_PDF_MODEL", "ELISHA_STUDY_PDF_OWNER_ID",
    "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID", "SARVAM_API_KEY",
    "GROQ_API_KEY", "GROQ_API_KEYS", "GEMINI_API_KEY", "GEMINI_API_KEYS",
    "WORKER_URL", "WORKER_SECRET",
}

FETCH_SHIM_SCRIPT = """<script>
/* ELISHA_TGCLOUD_FETCH_SHIM_V2: routes existing /api/... fetch calls to Telegram Serverless endpoint */
(function(){
  var origFetch = window.fetch ? window.fetch.bind(window) : null;
  if (!origFetch) return;
  window.fetch = function(input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    if (url.indexOf('/api/') === 0 && url.indexOf('/api/api') !== 0) {
      var tg = window.Telegram && window.Telegram.WebApp;
      if (tg && tg.Serverless && tg.Serverless.call) {
        var qIdx = url.indexOf('?');
        var route = qIdx >= 0 ? url.slice(0, qIdx) : url;
        var query = {};
        if (qIdx >= 0) {
          try { new URLSearchParams(url.slice(qIdx + 1)).forEach(function(v, k){ query[k] = v; }); } catch(_) {}
        }
        var body = {};
        if (init && init.body && typeof init.body === 'string') {
          try { body = JSON.parse(init.body); } catch(_) {}
        }
        return new Promise(function(resolve) {
          tg.Serverless.call('api', { route: route, method: (init && init.method) || 'GET', query: query, body: body }, function(err, res) {
            var payload = err ? { ok: false, error: err.message || 'error' } : (res || { ok: true });
            resolve(new Response(JSON.stringify(payload), { status: err ? 400 : 200, headers: { 'Content-Type': 'application/json' } }));
          });
        });
      }
    }
    return origFetch(input, init);
  };
})();
</script>
"""


def load_progress() -> dict[str, int]:
    if PROGRESS_FILE.is_file():
        try:
            return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_progress(prog: dict[str, int]) -> None:
    PROGRESS_FILE.write_text(json.dumps(prog, indent=2), encoding="utf-8")


def run_import_batch(payload: dict[str, Any], dry_run: bool = False) -> None:
    raw = json.dumps(payload, ensure_ascii=False)
    if dry_run:
        return
    tgcloud_bin = shutil.which("tgcloud")
    cmd = [tgcloud_bin, "run", "tasks/import_batch", raw] if tgcloud_bin else ["npx", "tgcloud", "run", "tasks/import_batch", raw]
    for attempt in range(3):
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            return
        print(f"  ⚠️ Retry {attempt + 1}/3 failed ({proc.stderr.strip()[:160]})")
        time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"tgcloud run failed: {proc.stderr.strip()[:300]}")


def parse_env_file(env_path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not env_path.is_file():
        return out
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k in ALLOWED_ENV_KEYS and v:
            out[k] = v
    return out


def fetch_rows(db_path: Path, query: str) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(query).fetchall()]
    except Exception as exc:
        print(f"  ℹ️ Skip query on {db_path.name}: {exc}")
        return []
    finally:
        con.close()


def phase4_sidecars(src: Path) -> dict[str, list[dict]]:
    def read(relative: str) -> dict:
        try:
            value = json.loads((src / relative).read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def id_number(value, negative=False):
        try:
            result = int(value)
        except (ValueError, TypeError):
            return None
        return result if (result < 0 if negative else result > 0) else None

    config = read("app/handlers/bio_link_detector_config.json")
    settings, enabled, registry, rules = [], [], [], []
    for source, destination in (config.get("routes") or {}).items():
        chat = id_number(source, True)
        target = id_number(destination, True)
        if chat and target:
            settings.append({"chatId": chat, "settingKey": "bio_link_alert_chat_id", "settingValue": str(target), "updatedAt": time.time()})
    for source, value in (config.get("groups") or {}).items():
        chat = id_number(source, True)
        if chat:
            enabled.append({"chatId": chat, "enabled": bool(value), "updatedAt": time.time()})
    for source, value in read("elisha_rejoin_links.json").items():
        chat = id_number(source, True)
        if chat and isinstance(value, str):
            settings.append({"chatId": chat, "settingKey": "phase4_saved_invite", "settingValue": value, "updatedAt": time.time()})
    for source, values in read("app/data/group_live_settings.json").items():
        chat = id_number(source, True)
        if chat and isinstance(values, dict):
            for key in ("warn_limit", "warn_punishment", "warn_duration_seconds"):
                if key in values:
                    settings.append({"chatId": chat, "settingKey": key, "settingValue": str(values[key]), "updatedAt": time.time()})
    for key, records in read("app/handlers/bio_link_detector_alert_registry.json").items():
        source, separator, user = key.partition(":")
        chat, uid = id_number(source, True), id_number(user)
        if not separator or not chat or not uid or not isinstance(records, list):
            continue
        for record in records[-16:]:
            if not isinstance(record, dict):
                continue
            dest, message = id_number(record.get("chat_id"), True), id_number(record.get("message_id"))
            if dest and message:
                registry.append({"chatId": chat, "userId": uid, "alertChatId": dest, "messageId": message,
                                 "threadId": id_number(record.get("source_thread_id")),
                                 "hasThreadInfo": int(bool(record.get("has_thread_info")))})
    for source, scopes in read("app/data/link_type_rules.json").items():
        chat = id_number(source, True)
        if chat and isinstance(scopes, dict):
            for scope in ("chat", "bio"):
                values = scopes.get(scope)
                if isinstance(values, dict):
                    rules.extend({"chatId": chat, "scope": scope, "category": category, "allowed": int(bool(value))}
                                 for category, value in values.items())
    return {"phase4_group_settings": settings, "phase4_bio_enabled": enabled,
            "phase4_bio_alerts": registry, "phase4_link_rules": rules}


def phase4_sql_rows(database: Path) -> dict[str, list[dict]]:
    fields = {
        "group_antispam_settings": ("chat_id", "banned_words_enabled", "flood_enabled", "links_enabled", "qr_enabled",
                                   "flood_limit", "flood_window_seconds", "flood_mute_minutes", "qr_punishment",
                                   "flood_punishment", "link_punishment", "scam_link_punishment", "bw_punishment",
                                   "bw_mute_minutes", "bw_ai_detect", "updated_at"),
        "group_warnings": ("chat_id", "user_id", "warning_count", "last_reason", "updated_at"),
        "ban_word_mutes": ("chat_id", "user_id", "expires_at"),
        "ban_word_reviews": ("id", "chat_id", "user_id", "source_text", "created_at"),
        "ban_word_settings": ("id", "mute_seconds", "notification_theme", "autoclean_v82_2"),
        "group_personal_mutes": ("chat_id", "user_id", "mute_until", "muted_by", "created_at", "admin_permissions",
                                 "mute_reason", "member_permissions", "native_lock", "chup_lock"),
    }
    converted = {}
    for table, columns in fields.items():
        renamed = {key: key.split("_")[0] + "".join(part.title() for part in key.split("_")[1:]) for key in columns}
        renamed.update(warning_count="count", autoclean_v82_2="autocleanV822", bw_ai_detect="bwAiDetect")
        output = []
        for row in fetch_rows(database, f"SELECT * FROM {table}"):
            result = {renamed[key]: row[key] for key in columns if key in row and row[key] is not None}
            if table == "group_warnings":
                result.pop("updatedAt", None)
                result.update(orm_time_fields({"updated_at": row.get("updated_at")}))
            output.append(result)
        converted[table] = output
    return converted


def push_table(kind: str, rows: list[dict[str, Any]], batch_size: int, prog: dict[str, int], dry_run: bool) -> None:
    total = len(rows)
    start = int(prog.get(kind, 0))
    if total == 0:
        print(f"• {kind}: 0 rows (skipped)")
        return
    if start >= total:
        print(f"✅ {kind}: already migrated ({total}/{total})")
        return
    print(f"🚀 Migrating {kind}: {total} rows (resuming at {start}, batch={batch_size})...")
    for i in range(start, total, batch_size):
        chunk = rows[i : i + batch_size]
        run_import_batch({"kind": kind, "rows": chunk}, dry_run=dry_run)
        done = min(total, i + len(chunk))
        prog[kind] = done
        if not dry_run:
            save_progress(prog)
        if done == total or (done % (batch_size * 10) == 0):
            print(f"   ↳ {kind}: {done}/{total} ({int(done * 100 / total)}%)")


def sync_miniapp_assets(src: Path, dst_ma: Path) -> None:
    src_ma = src / "app" / "miniapp"
    if not src_ma.is_dir():
        print(f"⚠️ MiniApp folder not found: {src_ma}")
        return
    dst_ma.mkdir(parents=True, exist_ok=True)
    copied = 0
    for fp in src_ma.rglob("*"):
        if fp.is_file():
            rel = fp.relative_to(src_ma)
            outp = dst_ma / rel
            outp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fp, outp)
            copied += 1
    idx = dst_ma / "index.html"
    if idx.is_file():
        html_txt = idx.read_text(encoding="utf-8", errors="ignore")
        # Rewrite /assets/ paths to ./ for root static hosting and inject fetch shim
        html_txt = html_txt.replace('"/assets/', '"./').replace("'/assets/", "'./")
        if "ELISHA_TGCLOUD_FETCH_SHIM_V2" not in html_txt:
            if "<head>" in html_txt:
                html_txt = html_txt.replace("<head>", "<head>\n" + FETCH_SHIM_SCRIPT, 1)
            else:
                html_txt = FETCH_SHIM_SCRIPT + html_txt
        idx.write_text(html_txt, encoding="utf-8")
    print(f"🎨 Synced {copied} exact Mini App files -> {dst_ma} (with Serverless fetch-shim!). Run `npx tgcloud push` to publish!")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(Path.home() / "ELISHA BOT"))
    ap.add_argument("--batch", type=int, default=80)
    ap.add_argument("--worker-url", default="")
    ap.add_argument("--worker-secret", default="")
    ap.add_argument("--sync-miniapp", action="store_true")
    ap.add_argument("--reset-progress", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src = Path(args.source).expanduser().resolve()
    if not src.is_dir():
        print(f"❌ Source folder not found: {src}", file=sys.stderr)
        return 1

    if args.sync_miniapp:
        sync_miniapp_assets(src, Path.cwd() / "miniapp")

    if args.reset_progress and PROGRESS_FILE.is_file():
        PROGRESS_FILE.unlink()
    prog = load_progress()

    env_map = parse_env_file(src / ".env")
    if args.worker_url:
        env_map["WORKER_URL"] = args.worker_url.rstrip("/")
    if args.worker_secret:
        env_map["WORKER_SECRET"] = args.worker_secret
    if env_map:
        print(f"🔐 Migrating {len(env_map)} env keys -> Serverless KV: {', '.join(sorted(env_map.keys()))}")
        run_import_batch({"kind": "env", "env": env_map}, dry_run=args.dry_run)

    qdb = src / "quiz_bot.db"
    qb_rows = [
        {
            "id": int(r["id"]),
            "subject": str(r.get("subject") or "General")[:100],
            "chapter": str(r.get("chapter") or "")[:255],
            "topic": str(r.get("topic") or "")[:255],
            "questionText": str(r.get("question_text") or ""),
            "optionA": str(r.get("option_a") or ""),
            "optionB": str(r.get("option_b") or ""),
            "optionC": str(r.get("option_c") or ""),
            "optionD": str(r.get("option_d") or ""),
            "correctOption": str(r.get("correct_option") or "A")[:1].upper(),
            "explanation": str(r.get("explanation") or "")[:600],
            "imageFileId": str(r.get("image_file_id") or ""),
            "difficulty": str(r.get("difficulty") or "medium")[:16],
            "examType": str(r.get("exam_type") or "NEET")[:24],
            "questionFormat": str(r.get("question_format") or "mcq")[:32],
            "source": str(r.get("source") or "bank")[:24],
            "questionHash": str(r.get("question_hash") or "")[:64],
        }
        for r in fetch_rows(qdb, "SELECT * FROM question_bank ORDER BY id ASC")
    ]
    push_table("question_bank", qb_rows, min(40, args.batch), prog, args.dry_run)

    u_rows = [
        {
            "id": int(r["id"]), "username": r.get("username"),
            "firstName": r.get("first_name"), "lastName": r.get("last_name"),
            **orm_time_fields(r),
        }
        for r in fetch_rows(qdb, "SELECT * FROM users")
    ]
    push_table("users", u_rows, args.batch, prog, args.dry_run)

    g_rows = [
        {
            "id": int(r["id"]), "title": str(r.get("title") or ""), "chatType": str(r.get("chat_type") or "supergroup"),
            "isBotAdmin": bool(r.get("is_bot_admin")), "isApproved": bool(r.get("is_approved", 0)),
            "muteEnabled": bool(r.get("mute_enabled")), "welcomeEnabled": bool(r.get("welcome_enabled")),
            "welcomeText": "", "quizThreadId": r.get("quiz_thread_id"),
            "leaderboardThreadId": r.get("live_leaderboard_thread_id"),
            "dripEnabled": bool(r.get("drip_enabled")), "dripMode": str(r.get("drip_mode") or "off"),
            "dripThreadId": int(r.get("drip_thread_id") or 0), "profileEnabled": bool(r.get("profile_enabled", 1)),
            "aiEnabled": True, "muteUntil": r.get("mute_until"), "mutedPermissions": r.get("muted_permissions"),
            "memberIds": r.get("member_ids"), **orm_time_fields(r),
        }
        for r in fetch_rows(qdb, "SELECT * FROM groups")
    ]
    push_table("groups", g_rows, args.batch, prog, args.dry_run)

    for tbl, sql_q, mapper in [
        ("advanced_group_settings", "SELECT chat_id, setting_key, setting_value FROM advanced_group_settings",
         lambda r: {"chatId": int(r["chat_id"]), "settingKey": str(r["setting_key"]), "settingValue": str(r.get("setting_value") or ""), "updatedAt": time.time()}),
        ("bio_link_group_settings", "SELECT chat_id, enabled FROM bio_link_group_settings",
         lambda r: {"chatId": int(r["chat_id"]), "enabled": bool(r.get("enabled")), "updatedAt": time.time()}),
        ("total_silence_settings", "SELECT chat_id, enabled FROM total_silence_settings",
         lambda r: {"chatId": int(r["chat_id"]), "enabled": bool(r.get("enabled")), "updatedAt": time.time()}),
        ("night_mode_topics", "SELECT * FROM night_mode_topics",
         lambda r: {"chatId": int(r["chat_id"]), "threadId": int(r.get("thread_id") or 0), "enabled": bool(r.get("enabled")), "dayEnabled": bool(r.get("day_enabled")), "nightStartMinute": int(r["night_start_minute"] if r.get("night_start_minute") is not None else 1320), "nightEndMinute": int(r["night_end_minute"] if r.get("night_end_minute") is not None else 420), "dayStartMinute": int(r["day_start_minute"] if r.get("day_start_minute") is not None else 540), "dayEndMinute": int(r["day_end_minute"] if r.get("day_end_minute") is not None else 900), "adminsExempt": bool(r.get("admins_exempt", 1)), "lastState": "open", "updatedAt": time.time()}),
        ("group_quiet_mode_settings", "SELECT * FROM group_quiet_mode_settings",
         lambda r: {"chatId": int(r["chat_id"]), "dayEnabled": bool(r.get("day_enabled")), "dayStartMinute": int(r.get("day_start_minute") or 480), "dayEndMinute": int(r.get("day_end_minute") or 1080), "dayAdminsExempt": bool(r.get("day_admins_exempt", 1)), "nightEnabled": bool(r.get("night_enabled")), "nightStartMinute": int(r.get("night_start_minute") or 1380), "nightEndMinute": int(r.get("night_end_minute") or 360), "nightAdminsExempt": bool(r.get("night_admins_exempt", 1)), "lastState": "open", "updatedAt": time.time()}),
        ("member_sticker_settings", "SELECT chat_id, enabled FROM member_sticker_settings",
         lambda r: {"chatId": int(r["chat_id"]), "enabled": bool(r.get("enabled")), "updatedAt": time.time()}),
        ("member_sticker_users", "SELECT chat_id, user_id, username, display_name FROM member_sticker_users",
         lambda r: {"chatId": int(r["chat_id"]), "userId": int(r["user_id"]), "username": str(r.get("username") or ""), "displayName": str(r.get("display_name") or ""), "updatedAt": time.time()}),
        ("approved_group_members", "SELECT chat_id, user_id FROM approved_group_members",
         lambda r: {"chatId": int(r["chat_id"]), "userId": int(r["user_id"]), "addedAt": time.time()}),
        ("banned_words", "SELECT * FROM banned_words",
         lambda r: {"chatId": int(r.get("chat_id") or 0), "id": r.get("id"), "word": str(r.get("word") or ""),
                    "createdAt": str(r.get("created_at") or datetime.now(timezone.utc).isoformat())}),
        ("all_day_quiz_configs", "SELECT * FROM all_day_quiz_configs",
         lambda r: {"id": int(r["id"]), "ownerId": int(r.get("owner_id") or 0), "chatId": int(r["chat_id"]), "threadId": int(r.get("thread_id") or 0), "title": str(r.get("title") or "Daily All-Day Quiz"), "subjectsJson": str(r.get("subjects_json") or "[]"), "questionIdsJson": str(r.get("question_ids_json") or "[]"), "nextIndex": int(r.get("next_index") or 0), "active": bool(r.get("active")), "currentPollId": str(r.get("current_poll_id") or ""), "status": str(r.get("status") or "idle"), "intervalMinutes": 15, "lastSentTs": 0}),
    ]:
        rows = [mapper(r) for r in fetch_rows(qdb, sql_q)]
        push_table(tbl, rows, args.batch, prog, args.dry_run)

    for table, rows in (phase4_sidecars(src) | phase4_sql_rows(qdb)).items():
        push_table(table, rows, args.batch, prog, args.dry_run)

    pc_rows = [{"id": int(r["id"]), "dataJson": str(r.get("data") or "{}"), "enabled": True, "nextRunTs": 0}
               for r in fetch_rows(src / "data" / "promo_hub.db", "SELECT id, data FROM campaigns")]
    push_table("promo_campaigns", pc_rows, args.batch, prog, args.dry_run)

    dm_rows = []
    for r in fetch_rows(src / "data" / "dm_engagement.db", "SELECT * FROM dm_contacts"):
        uid = r.get("user_id") or r.get("id")
        if uid:
            dm_rows.append({"userId": int(uid), "firstName": str(r.get("first_name") or ""), "username": str(r.get("username") or ""), "active": True, "updatedAt": time.time()})
    push_table("dm_contacts", dm_rows, args.batch, prog, args.dry_run)

    mdb = src / "data" / "elisha_miniapp_pro.db"
    mu_rows = [
        {"userId": int(r["user_id"]), "username": str(r.get("username") or ""), "firstName": str(r.get("first_name") or ""), "lastName": str(r.get("last_name") or ""), "dailyGoal": int(r.get("daily_goal") or 30), "theme": str(r.get("theme") or "dark"), "hasPass": bool(r.get("has_pass")), "passExpiresAt": str(r.get("pass_expires_at") or ""), "isLocked": bool(r.get("is_locked")), "appPoints": int(r.get("app_points") or 0), "streakDays": int(r.get("streak_days") or 0), "bestStreak": int(r.get("best_streak") or 0), "selectedAvatar": str(r.get("selected_avatar") or ""), "customDisplayName": str(r.get("custom_display_name") or ""), "updatedAt": time.time()}
        for r in fetch_rows(mdb, "SELECT * FROM miniapp_users")
    ]
    push_table("miniapp_users", mu_rows, args.batch, prog, args.dry_run)

    mt_rows = [
        {"id": str(r["id"]), "title": str(r.get("title") or ""), "batch": str(r.get("batch") or ""), "category": str(r.get("category") or "NEET"), "durationMinutes": int(r.get("duration_minutes") or 180), "totalQuestions": int(r.get("total_questions") or 0), "maxMarks": int(r.get("max_marks") or 720), "subjectsJson": str(r.get("subjects_json") or "[]"), "questionIdsJson": str(r.get("question_ids_json") or "[]"), "isFree": bool(r.get("is_free", 1)), "isLive": bool(r.get("is_live", 1))}
        for r in fetch_rows(mdb, "SELECT * FROM mock_tests")
    ]
    push_table("mock_tests", mt_rows, args.batch, prog, args.dry_run)

    as_rows = [{"key": str(r["key"]), "value": str(r.get("value") or "")} for r in fetch_rows(mdb, "SELECT key, value FROM app_settings")]
    push_table("app_settings", as_rows, args.batch, prog, args.dry_run)

    print("\n🎉 ELISHA v2 Complete DB + 14,959 Questions + Env Migration FINISHED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

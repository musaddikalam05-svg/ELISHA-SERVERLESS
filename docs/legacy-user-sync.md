# Startup and legacy user sync

## Startup changes

Ten scripts for inactive Owner, Prep Vault, syllabus and profile workspaces load on demand. Vault navigation stays in the static HTML. The Owner tests tab also loads the syllabus feature. The initial view paints a skeleton without waiting for bootstrap.

Bootstrap keeps the existing response keys. Saved-question counts use an indexed COUNT instead of loading every saved-question row. Question-bank totals are cached for 30 seconds. Featured-store data runs in the bootstrap Promise.all, and custom and stored test lookups run concurrently. Forced and regular concurrent bootstrap requests share one request. User snapshots require a matching Telegram account. Home and profile navigation reuse the four-second bootstrap cache.

No timing improvement has been measured in a live WebView. The existing primary keys and session-user index cover these queries. No schema change or migration is needed for this patch.

## Mapping and preservation

| Python data | Serverless destination | Preservation |
|---|---|---|
| miniapp_users, snake_case fields, ISO updated_at | miniapp_users, matching SQL columns | Source timestamp converted to epoch seconds. Atomic update only if newer. Missing fields are omitted. |
| Bot users, integer ID and score counters | users, id, points, correct_count, attempt_count | Same timestamp rule. Source rows without reliable timestamps are reported and skipped. |
| saved_questions | miniapp_saved_questions | User/question composite key. Existing row retained. |
| practice_sessions, JSON arrays and answer maps | miniapp_sessions, payload_json | Stable legacy_user_session ID. Source timestamp and user ownership checked. |
| user_answers | elisha:ma_ans_stats:userID | Aggregated answer/subject stats. Only fills absent live state. |
| study_plans.plan_json | elisha:study_plan:userID | Converts blocks to tasks. Only fills absent live state. |
| Old sync's elisha:ma_recent_prac:userID | Student recent-session API fallback | Summary-only history is visible when SQL history is absent. No missing question content is reconstructed. |

The older migrate_elisha_to_serverless.py stamps imported profiles with migration time. sync_miniapp_data.py writes practice summaries into KV and does not populate miniapp_sessions. Use the new script for these user records. This patch does not change those older, broader migration scripts.

Already migrated profiles whose timestamps are newer are preserved, even if they are sparse. Existing KV totals are preserved rather than added to a legacy snapshot, which could double-count answers. Inspect applied/preserved counts. Resolving overlapping snapshots requires event-level reconciliation and is outside this importer.

Legacy question IDs must refer to the same migrated question bank. Sessions cannot recover deleted or unmigrated questions. v55 planner snapshots are not exported from a source table because that service/table is absent from the Python reference supplied on main. Basic study_plans are supported. The route validates tracker payloads if a separate compatible snapshot is available.

## Termux commands

The new endpoint must be deployed to app8974448018 before a remote sync can work. This change has been pushed to GitHub only. No Cloud deployment or live data import was performed.

From the serverless-js checkout, verify the SQLite export locally first.

```bash
python3 sync_legacy_users_to_serverless.py --db "$HOME/ELISHA BOT/data/elisha_miniapp_pro.db" --dry-run
```

For authentication, save a fresh Owner Telegram WebApp.initData string in a local file, for example $HOME/elisha-owner-initdata.txt. This is the complete signed initData string, not initDataUnsafe, a bot token or an arbitrary JSON user object. The server verifies it. The script checks the Owner ID locally as an early error check.

```bash
python3 sync_legacy_users_to_serverless.py --db "$HOME/ELISHA BOT/data/elisha_miniapp_pro.db" --init-data-file "$HOME/elisha-owner-initdata.txt"
```

To include bot score records, add --bot-db with the actual bot SQLite path.

```bash
python3 sync_legacy_users_to_serverless.py --db "$HOME/ELISHA BOT/data/elisha_miniapp_pro.db" --bot-db "$HOME/ELISHA BOT/bot.db" --init-data-file "$HOME/elisha-owner-initdata.txt"
```

The importer reads SQLite in read-only mode, sends batches to https://app8974448018.tgcloud.ai/api/api, and stops on authentication or import failure. No additional API key or environment variable is needed. Refresh initData if it expires. Rerunning keeps equal/newer records and existing KV state. A record too large for the JSON batch is reported instead of silently dropped.

## Verification

- node tests/startup-speed.mjs
- node tests/legacy-import.mjs
- PYTHONPYCACHEPREFIX=/tmp/elisha_pycache python3 tests/legacy-export.py

Node tests cover bootstrap sharing, account-scoped snapshots, deferred feature loading, Owner and POST checks, payload bounds, timestamp guards, numeric IDs, partial profiles, existing stats, sessions and saved questions. The SQLite fixture verifies read-only export and mappings. Existing API payload suites check response-key compatibility. Browser timing, platform HTTP transport and live user imports remain unverified.

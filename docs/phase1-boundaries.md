### Sole approved deviation

The user explicitly approved /power ON/OFF in Owner DM as the only new feature. It is in tgcloud/lib/power.js. Configured Python-equivalent Owners can change it only in private chat. Default is ON. State is durable KV without expiry. /power reports the state. The command is handled before message guards, allowing recovery while OFF. Every update handler, Mini App endpoint and queued/cron task checks the switch before dispatch. OFF skips pending task invocations rather than rescheduling them. A task already executing can finish. No existing Python command text is reused as a claim of successful process shutdown.

The Owner menu includes this approved command. No other new feature is authorized by this phase.

### Reference and audit evidence

The reference is origin/main at a4882d0f436462242e02a64597974bfec8f50c2f. The requested git ls-tree -r --name-only main fails because no local main branch exists. The inventory uses the fetched, read-only origin/main ref instead. No local main branch was created or modified.

Phase 1 has 39 files and 7,681 source lines. The actual tree has 19 files under app/models/, including base/export modules, defining 18 tables. It has 11 files under app/repositories/, including its empty initializer, defining 10 repositories. docs/phase1-reference.json records every assigned file's source hash, line count, model declaration, repository method signature, literal command/callback registration, keyboard construction, message call, RBAC call and detected side-effect call. These static records do not prove runtime reachability. Python source is read using git show, never executed against a production database.

bot.py contains 112 literal command registrations and 131 callback registrations, including repeated conversation-state registrations and aliases. Root functions such as reactions_panel_command and reactions_panel_callback are defined without direct registration in that file. Defining a function is not evidence that its UI is live. Delegated registration functions require their own later-phase audits.

### Fixed core gaps

- Fallback Owners now match Python, including secondary Owner 8735384132. The old extra ID 8533254675 is removed from the fallback.
- OWNER_ID, ELISHA_OWNER_ID, OWNER_IDS and ELISHA_OWNER_IDS follow Python order. Explicit configured IDs replace the fallback rather than silently retaining extra privileged users. The migration allowlist carries both ELISHA aliases.
- Boolean rejection, integer conversion, primary-owner selection and same-or-owner checks have executable tests.
- All 113 snapshot tables and every field of the 18 ORM model tables are declared. The schema has 127 tables, including 14 pre-existing tables outside these two snapshots.
- Missing source index column sets and uniqueness constraints are declared.
- Group approval defaults to false, night-mode-topic defaults match the model, User nullable names are preserved, model defaults are applied, and aliases for warning_count and live_leaderboard_thread_id address the Python columns.
- All 10 repository classes have actual SQLite CRUD methods. They preserve null-row returns, explicit false/zero updates, ordering, response and attempt uniqueness, idempotent bot-message tracking, and atomic scheduled-run claims.
- Bank polls are tracked in the Python bank-poll table without inventing QuizRun IDs. Native run mappings use real run IDs and their source uniqueness constraints.
- Shared question-bank declarations now match source defaults, nullable fields and content uniqueness. Existing generation/import writers supply normalized SHA-256 content IDs matching ai_10type_generator_v37.py lines 650–653. This small dependency port is necessary to avoid breaking writers when the source constraint is added.
- The public question-count branch no longer shadows Owner-only /livequestions. Non-Owner /give and /livequestions are silent. Legacy inert announcement callbacks are acknowledged.
- New approval records carry the actual actor ID. Historical missing approver IDs are not fabricated.
- Batch 1 and Batch 2 code paths are preserved while power is ON.

### Exact runtime boundaries

| Python source location | Boundary | Serverless handling |
|---|---|---|
| app.py lines 17–38 | Process environment, local supervisor execution and port 7860 binding | Cloud owns process and HTTP lifecycle. No local Gradio listener or supervisor is simulated. |
| app/config/settings.py lines 8–11 | BOT_TOKEN validation for constructing a Python Telegram application | Bot credentials and identity are provided by the SDK. No bot token is copied into source or frontend. |
| app/config/owners.py lines 44–109 | File mtime, live .env reading and OS environment merging | Persistent Serverless configuration carries the same four owner keys and ordered parsing semantics. |
| app/db/session.py lines 14–39 | aiosqlite engine, file location, pool and connection configuration | SDK-managed SQLite replaces local connection/session ownership. |
| app/db/session.py lines 50–85 | Disk PRAGMAs and ATTACH of ~/elisha_shared_question_bank.db | Shared question-bank rows must be imported into the declared Cloud table. No filesystem attachment is available. |
| app/db/session.py lines 88–131 | Inode replacement checks, pool invalidation/disposal and process memory cleanup | The platform owns file handles and pools. No inode or malloc behavior is faked. |
| bot.py lines 1–7 and 423–444 | Unix signals and flock single-instance locking | SDK-managed event delivery has no application process to lock. |
| bot.py lines 1901–1952 | /restart writes a marker, kills a process or launches a supervisor | Requires an external process supervisor. No successful restart response is fabricated. |
| bot.py lines 2172–2200 and 4652–4655 | PTB application, HTTP pools and polling/webhook runner | SDK update handlers provide ingress. No polling process or local listener is launched. |
| bot.py lines 1759–1896 | Shutdown and Telethon disconnect lifecycle | Platform shutdown has no user shutdown hook. Telethon recovery needs the external worker. |
| ORM ForeignKey declarations in question.py, quiz.py, quiz_attempt.py, question_response.py, quiz_poll_mapping.py and quiz_run.py | SDK disables foreign keys and rejects FK schema declarations | No hidden FK declaration is injected. Native uniqueness and run-claim constraints are tested. Application-level referential-integrity reconciliation remains necessary before production migration. |

DateTime fields already represented as epoch seconds in the JS runtime retain that representation and use date adapters in repository writes. New DateTime fields use text timestamps. ORM defaults and on-update behavior are distinct from SQL server defaults. Raw SQL snapshot differences are recorded in docs/phase1-schema-drift.json, together with the relevant model default when present.

### Native gaps that remain TODO

These are ordinary migration gaps, not OS or MTProto excuses.

1. bot.py has delegated handler/conversation behavior whose current JS modules remain partial. Examples include the full qract/lnkact/fldact admin-action path registered at lines 4021–4026, personal-mute conversation state at lines 2454–2505, and complete native scheduled-quiz handoff at lines 2280–2449. The provider outbox/startup recovery at lines 447–504 and 1340–1756 also lacks a complete platform lifecycle equivalent. Command-name inventory alone does not establish these behaviors.
2. app/db/quiz_bot_schema.json still has incompatible legacy layouts and defaults. In particular, member_sticker_settings remains a group-wide JS table with a chat primary key, while Python uses (chat_id, user_id). The existing JS banned-word schema retains its group column/composite key while the snapshot uses global word uniqueness and an autoincrement ID. Legacy nullable approved_by records need source provenance before the required constraint can be tightened. These sources remain TODO.

The matrix therefore does not mark all Phase 1 sources DONE. Doing so would hide these known native gaps.

### Deployment and data migration

No deployment, schema migration, Telegram message or production DB operation was performed during verification. The declaration changes require a reviewed migration before deployment. Primary-key changes require copying/backfilling existing rows, not simply changing the JS declaration. Existing poll rows need IDs and native run provenance where applicable. Existing question-bank rows with empty content hashes need source-compatible backfill and duplicate review before unique-index creation. Alias columns require copying known legacy values into warning_count and live_leaderboard_thread_id. Unknown historical actor IDs must be imported from source records or retained as explicitly unresolved provenance.

The SQLite tests create a fresh in-memory database. They do not prove that a live database with old rows can already migrate safely.

# 30-phase Python-to-JS parity matrix

Reference commit a4882d0f436462242e02a64597974bfec8f50c2f. There is no local main branch. The read-only origin/main ref is the fetched main source.

Every Git tree entry is indexed once, including source, data, Mini App assets, scripts and operations files. Filenames do not imply that a data file was opened. No credentials or private database content are included.

DONE means the assigned scoped contract was audited and its scoped contract ported or its permitted OS boundary documented. TODO remains for incomplete parity. No file is marked DONE solely because it was indexed. Proposed later-phase JS destinations are planning assignments, not claims of behavioral equivalence. Counts are literal AST registrations, not unique commands, dynamic loop registrations or complete callback languages.

Total indexed 728; unmapped 0; Phase 1 files 39.

## Phase allocation

| Phase | Scope | Files |
|---|---|---|
| 1 | Core bootstrap, configuration, schema, models and repositories | 39 |
| 2 | Start, menus, help and access | 10 |
| 3 | Settings panels and interactive inputs | 21 |
| 4 | Anti-spam, warnings, links and moderation — DONE | 11 |
| 5 | Quiet hours, silence, personal and topic mutes | 14 |
| 6 | Membership, approvals, join verification and welcome | 14 |
| 7 | Reactions, stickers and emoji controls | 21 |
| 8 | Native quiz creation, attempts, answers and leaderboards | 22 |
| 9 | AI providers, key management and question generation | 25 |
| 10 | Question library and All-Day Quiz | 8 |
| 11 | Scheduled quizzes, daily autoquiz and drip practice | 16 |
| 12 | Yakeen, NRTS, announcements and QOTD | 19 |
| 13 | Profiles, points, bonuses and protection | 22 |
| 14 | Study tracker, reminders and accountability | 11 |
| 15 | Study PDFs, question papers, notes, formulas and fonts | 10 |
| 16 | File search, library scanning and book retrieval | 8 |
| 17 | PDF rebranding and rendering | 20 |
| 18 | DM communication, support, contact Owner and reports | 27 |
| 19 | Engagement, voting and secret messages | 18 |
| 20 | Video stories | 1 |
| 21 | Owner information, group management and deletion tools | 29 |
| 22 | MTProto, userbot automation and recovery | 13 |
| 23 | Cloud Vault, backups, restore and sync | 6 |
| 24 | Buttons, branding, fonts and voice interfaces | 10 |
| 25 | Mini App bootstrap, auth and startup | 10 |
| 26 | Mini App practice, mock tests and CBT | 10 |
| 27 | Mini App store, library, files and payments | 27 |
| 28 | Mini App study plans, tracker and profiles | 20 |
| 29 | Mini App Owner Studio and API integration | 6 |
| 30 | Deployment, operational scripts, tests and remaining assets | 260 |

## File matrix

| Phase | Python File | Mapped JS File(s) | Commands/Callbacks Count | Audit Status (TODO/DONE) | Gaps Fixed |
|---|---|---|---|---|---|
| 30 | `.claude/agents/bug-hunter.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.claude/agents/performance-engineer.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.claude/agents/qa-engineer.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.claude/agents/security-auditor.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.claude/agents/telegram-specialist.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.github/workflows/keepalive_render.yml` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `.gitignore` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 1 | `CLAUDE.md` | `AGENTS.md` | N/A | DONE | Source read and modeled in Phase 1 reference. |
| 30 | `README.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 9 | `ai_engine_guard.sh` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 30 | `ai_generation_supervisor.sh` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `alembic.ini` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 1 | `app.py` | `tgcloud.jsonc`, `tgcloud/handlers/message.js` | 0 / 0 | DONE | Managed runtime and exact OS boundary lines documented; no process/SQLite-file simulation. |
| 30 | `app/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 15 | `app/assets/fonts/DejaVuSans-Bold.ttf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 15 | `app/assets/fonts/DejaVuSans.ttf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 15 | `app/assets/fonts/Kalam-Bold.ttf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 15 | `app/assets/fonts/Kalam-Regular.ttf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 15 | `app/assets/fonts/Z003-MediumItalic.otf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/config/__init__.py` | `tgcloud/lib/config.js` | 0 / 0 | TODO | Not audited in this phase. |
| 1 | `app/config/owners.py` | `tgcloud/lib/config.js` | 0 / 0 | DONE | Secondary Owner corrected, four config keys and replacement precedence, bool rejection and equivalence helper. |
| 1 | `app/config/settings.py` | `tgcloud/lib/config.js` | 0 / 0 | DONE | Source read and modeled in Phase 1 reference. |
| 30 | `app/data/ai_key_telemetry.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 9 | `app/data/ai_provider_mode.json` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 9 | `app/data/ai_provider_usage.json` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 9 | `app/data/ai_question_daily_key.json` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 9 | `app/data/api_keys.json` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 22 | `app/data/chatautomation_cache.db` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 22 | `app/data/chatautomation_config.json` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 22 | `app/data/chatautomation_media_cache/ub_8812085402_65426.mp4` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 22 | `app/data/chatautomation_media_cache/ub_8812085402_65452.mp4` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/data/del_my_own_msg_state.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 3 | `app/data/dm_ai_settings.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/data/doubt_solver_config.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 3 | `app/data/group_ai_settings.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 3 | `app/data/group_live_settings.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 21 | `app/data/owner_nl_mod.db` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | N/A | TODO | Not audited in this phase. |
| 13 | `app/data/profile_card_themes.json` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 9 | `app/data/provider_rotation_state.json` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | N/A | TODO | Not audited in this phase. |
| 5 | `app/data/quiet_notif_custom.json` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | N/A | TODO | Not audited in this phase. |
| 8 | `app/data/quiz_reader_config.json` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `app/data/sangmata_pro_config.json` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 19 | `app/data/shayari_topics.json` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | N/A | TODO | Shayari content; engagement body parity stays open. |
| 7 | `app/data/smart_reactions.db` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | N/A | TODO | Not audited in this phase. |
| 7 | `app/data/sticker_ban_settings.json` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | N/A | TODO | Not audited in this phase. |
| 7 | `app/data/stickermaker_sources.json` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/db/__init__.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | TODO | Not audited in this phase. |
| 1 | `app/db/base.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Source read and modeled in Phase 1 reference. |
| 1 | `app/db/quiz_bot_schema.json` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | N/A | TODO | All 113 source tables and columns declared. Existing-table constraint/default drift needs reconciliation before DONE. |
| 1 | `app/db/session.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Managed runtime and exact OS boundary lines documented; no process/SQLite-file simulation. |
| 1 | `app/db/shared_qb_schema.json` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | N/A | DONE | Shared-bank defaults, nullable fields, unique content key and content hashing aligned; live backfill required before migration. |
| 30 | `app/features/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 19 | `app/features/dm_engagement.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 5 / 1 | TODO | Not audited in this phase. |
| 20 | `app/features/dm_video_story.py` | `tgcloud/lib/video_story.js` | 2 / 2 | TODO | Not audited in this phase. |
| 6 | `app/features/group_join_welcome.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/features/owner_phase_console.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 1 | TODO | Not audited in this phase. |
| 21 | `app/features/owner_phrase_engine.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `app/group_ui_catalog_v6.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 3 | `app/group_ui_catalog_v7.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/handlers/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/aajao.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_932331aaf75f2c83`, `group_78bc34284130225c`, `group_da97e5819e2e6b9b`, `group_eeefd02e530eeee9`. |
| 3 | `app/handlers/advanced_group_settings.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 2 | TODO | Not audited in this phase. |
| 9 | `app/handlers/ai_question_bank_admin.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 2 / 1 | TODO | Not audited in this phase. |
| 9 | `app/handlers/ai_question_controls.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 3 / 2 | TODO | Not audited in this phase. |
| 30 | `app/handlers/aiquestions_v37_bot.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 1 | TODO | Not audited in this phase. |
| 10 | `app/handlers/all_day_pro_controls.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 2 / 2 | TODO | Not audited in this phase. |
| 10 | `app/handlers/all_day_quiz.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_5a3f99e0955019d3`, `group_all_day_quiz_alert_v1`. |
| 4 | `app/handlers/antispam_controls.py` | `tgcloud/lib/phase4/antispam_controls.js` | 0 / 0 | DONE | SQLite controls, flood-limit input, QR and link enforcement, and three-button moderation actions. |
| 4 | `app/handlers/antispam_flood_pro.py` | `tgcloud/lib/phase4/antispam_flood_pro.js` | 0 / 0 | DONE | SQLite burst, album, lockout and alert tracking with batch deletion and topic routing. |
| 9 | `app/handlers/api_keys.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `app/handlers/approve_permissions.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `app/handlers/approved_members.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 4 | `app/handlers/ban_words.py` | `tgcloud/lib/phase4/ban_words.js` | 0 / 0 | DONE | Owner commands, manual and AI profanity detection, reviews, moderation alerts and one-time cleanup. |
| 30 | `app/handlers/batch_pdf_syllabus_upload.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/handlers/batch_test_planners.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 4 | `app/handlers/bio_link_detector.py` | `tgcloud/lib/phase4/bio_link_detector.js` | 0 / 0 | DONE | Profile checks, route and alert state, automatic mute and restore, dismiss cooldown and catalog-backed alert actions. |
| 4 | `app/handlers/bio_link_detector_alert_registry.json` | `tgcloud/lib/phase4/bio_link_detector.js`, `migrate_elisha_to_serverless.py` | N/A | DONE | Legacy JSON registry converts into SQLite with source-topic metadata. |
| 4 | `app/handlers/bio_link_detector_config.json` | `tgcloud/lib/phase4/bio_link_detector.js`, `migrate_elisha_to_serverless.py` | N/A | DONE | Legacy JSON group settings and alert destinations convert into SQLite. |
| 13 | `app/handlers/bonus_points.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_5b59a17f52a4fa53`, `group_fc91922170bb60c0`, `group_fa9ba07e3cd10db3`, `group_66c12b13a10eee83`, `group_0b6c8b68a8adf981`, `group_5c14e2313e9c0257`, `group_4a675a733493f309`, `group_8b7eeb983d1d2e14`. |
| 16 | `app/handlers/book_hunter_handler.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 2 / 1 | TODO | Not audited in this phase. |
| 2 | `app/handlers/bot_access.py` | `tgcloud/lib/bot_access.js` | 0 / 0 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `app/handlers/chat_history_bot_v34.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 3 / 1 | TODO | Not audited in this phase. |
| 22 | `app/handlers/chatautomation.py` | `tgcloud/lib/worker_client.js` | 4 / 1 | TODO | Not audited in this phase. |
| 5 | `app/handlers/chup_lock.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_1bb60cd204b3f854`, `group_314599e806712e50`, `group_424d02b8c167b246`, `group_47f41f9162623436`, `group_56b02c860ab3f1d0`, `group_58fd9e9a0feb9e74`, `group_5cc890da07c39b40`, `group_8734c29a8182d570`, `group_a04e306abffbb7ef`, `group_a5c2e540c80c182c`, `group_aa11fd306fabfc16`, `group_ec8b1810ba9b23d2`, `group_f066eceba4d041ab`. |
| 21 | `app/handlers/clear.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_787f314e589b7c3b`. |
| 23 | `app/handlers/cloud_vault_pro.py` | `tgcloud/lib/worker_client.js` | 2 / 1 | TODO | Not audited in this phase. |
| 18 | `app/handlers/contact_owner.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 1 / 5 | TODO | Not audited in this phase. |
| 11 | `app/handlers/daily_countdown_studio.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/handlers/data/batch_syllabi.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 5 | `app/handlers/daymode_custom.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_736c84053cf0206a`, `group_50e4ed858cf46596`, `group_16f292ddc476b820`, `group_1ddebe8c88b2b2fc`, `group_6a7c1c09565d9203`. |
| 21 | `app/handlers/delete_bot_message.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/delete_user_messages.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/deleteown.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 2 / 0 | TODO | Not audited in this phase. |
| 18 | `app/handlers/dm_promo.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 2 / 2 | TODO | Not audited in this phase. |
| 18 | `app/handlers/dm_report_studio.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 1 | TODO | Not audited in this phase. |
| 18 | `app/handlers/dm_start_rescuer_cmd.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/handlers/doubt_solver.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_d455c013a3497917`, `group_50a6a2b655798116`, `group_7586239598767ef5`, `group_d5a502cb4dd4d1a3`, `group_3faf87ff30f901c5`, `group_50284b1bde3d172f`, `group_da88bd8c2bb27e90`, `group_d443a8c521591c3d`, `group_7a47bdd88fd6ecfd`, `group_6db4fa99b874a9e0`, `group_7dad08123490cadc`, `group_e07955e81944b34d`, `group_2b1da6fc1398df6f`, `group_86bfd3d18f2a6988`, `group_5f91653e85de1d2b`, `group_385b5b87d46b6a3a`, `group_2eca45373efaffb8`, `group_0667e42ae032c268`, `group_2cf3a67ac9cbd190`, `group_eabc525b9148f829`, `group_b6cb8412411c45d8`, `group_0365c4641ffa8017`, `group_283a36e200cfeaae`, `group_6333f21e7ae1fdad`, `group_96a03367c2fdbe8c`. |
| 11 | `app/handlers/drip_config.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_54ef2581675faff5`. |
| 11 | `app/handlers/drip_explanation.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/handlers/drip_practice.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `app/handlers/easy_buttons_studio.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 2 / 3 | TODO | Not audited in this phase. |
| 19 | `app/handlers/first3_claim.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_e9466758d404c8de`, `group_399e87a60d80775e`, `group_162a0c9e949610be`, `group_2a3736d849777130`, `group_2ac724c7d72db081`, `group_1708bc16e70538c2`, `group_d0d78e4969511a34`. |
| 24 | `app/handlers/font_studio_bot_v51.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 1 / 1 | TODO | Not audited in this phase. |
| 9 | `app/handlers/groq_ai.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `app/handlers/group_access.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_51212664ed0ed61d`, `group_546680deecefe14e`, `group_5a28f901bec22b4a`, `group_fd91d9f3280d1efa`, `group_91d6124b8660b8fc`, `group_b279f293fa2a3642`, `group_638aea868666e2c3`, `group_fb6da4d1bc7292c4`, `group_ecca1386bba89394`, `group_b25fb9e9cbb85996`, `group_40ccfbf8db7688da`, `group_3a16ceba566b0924`, `group_a53c222b85c4f782`, `group_42cfe520fd33bba7`, `group_f2d73680593488d7`, `group_e3cf911b3c69e5a6`, `group_57906df8cc65bb9c`, `group_f542d5ec64cabe2c`, `group_57e6f690d2878b9d`, `group_0e4991633fbdaad9`, `group_5182faf9ace2d32b`, `group_dc4dabe97a218457`, `group_1f5413857792daab`, `group_c3f96ce5ba8c3c59`, `group_a73b8431371374d4`, `group_360313f61f939894`, `group_9f737a53b9af97c0`, `group_b5045f38f61495e0`, `group_88474b0e72bdcb06`, `group_969f5105463bcafd`, `group_3ff7b9b3ae3ec887`, `group_79db7852442a2280`, `group_c2ac5f5ec70b09bd`, `group_13fa2a5507f108ed`, `group_29c85a55420453e6`, `group_c30612ec95761256`, `group_420ec0b36245af31`, `group_ea7ba515c8f95ee8`, `group_25f06c08477f7536`, `group_06fd688c2c786c15`, `group_23001ea2d7dc87ea`, `group_83a17ae2c6d28290`, `group_78d84e630b61fca6`, `group_41d78c1caf6e9301`, `group_8fd7a150ecdfa665`, `group_e93e94f278dde9bd`, `group_ea1e74e683776a71`, `group_fb34be04fa4fee39`, `group_efeb10c8441589e2`, `group_ae87cb9080f3902c`, `group_81c2787a03af5622`, `group_2f4483494ac987ef`, `group_2fba1ade2d52061c`. |
| 9 | `app/handlers/group_ai.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Group AI bodies belong to the AI phase; not included in Phase 2 core closure. Group UI catalog handoff for this source file: `group_b0d3dcbc92d86de9`, `group_e6c4c97db150250a`, `group_aceed2477bda49c7`. |
| 3 | `app/handlers/group_ai_controls.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Settings/Group AI panel body parity stays open. |
| 30 | `app/handlers/group_pin.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_b577babedf36136f`, `group_603627d09d8d76d6`, `group_0980219ea382264e`. |
| 3 | `app/handlers/group_ui_studio.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 2 / 1 | TODO | Not audited in this phase. |
| 30 | `app/handlers/id_swipe_pro.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 1 | TODO | Not audited in this phase. |
| 21 | `app/handlers/info.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 2 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_92538dbeae9e3dd8`, `group_1e20b2ba1638b324`, `group_83ba2c2bad5017d3`, `group_b6626f30140b33ae`. |
| 6 | `app/handlers/join_captcha.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/handlers/kickme.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 0 | TODO | Not audited in this phase. |
| 10 | `app/handlers/library_quiz.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 16 | TODO | Not audited in this phase. |
| 18 | `app/handlers/manual_message.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/member_info_plus.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_8117393884eacc91`. |
| 7 | `app/handlers/member_sticker_controls.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/member_tracker.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 2 | `app/handlers/menu.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/handlers/message.js` | 0 / 0 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 3 | `app/handlers/menu_callbacks.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Monolithic delegated Settings bodies remain open here; quiz/study/broadcast bodies are tracked in Phases 8–21. Phase 2 menu entry seams are complete. |
| 2 | `app/handlers/menu_pro_studio.py` | `tgcloud/lib/menu_pro_studio.js`, `tgcloud/lib/menu_studio_views.js`, `tgcloud/lib/menu_studio_ai.js`, `tgcloud/lib/menu_studio_batch.js`, `tgcloud/tasks/menu_studio_tick.js` | 0 / 1 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 25 | `app/handlers/miniapp_command.py` | `miniapp/index.html`, `miniapp/app.js`, `tgcloud/endpoints/api.js` | 2 / 0 | TODO | Not audited in this phase. |
| 30 | `app/handlers/mod_dashboard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 4 | `app/handlers/moderation.py` | `tgcloud/lib/phase4/moderation.js` | 0 / 0 | DONE | Slash and natural-language commands, target resolution, Telegram permission checks and catalog-backed replies. |
| 5 | `app/handlers/mute_media_guard.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `app/handlers/native_modes_pro.py` | `tgcloud/lib/native_controls.js`, `tgcloud/lib/native_bot_firewall.js`, `tgcloud/handlers/message.js`, `tgcloud/handlers/callback_query.js`, `tgcloud/handlers/business_connection.js`, `tgcloud/handlers/business_message.js`, `tgcloud/handlers/deleted_business_messages.js`, `tgcloud/handlers/managed_bot.js` | 7 / 6 | TODO | Secretary/Bot-to-Bot/managed-bot controls and updates implemented; native thread/guest/inline bodies and downstream handoffs remain incomplete. |
| 5 | `app/handlers/nightmode.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_0615a7ffc56f7706`, `group_66abb3fdf0037f69`. |
| 21 | `app/handlers/numbered_tag.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/owner_ai_commands.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 1 | TODO | Not audited in this phase. |
| 21 | `app/handlers/owner_command_manager.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 6 / 1 | TODO | Not audited in this phase. |
| 6 | `app/handlers/owner_mute_guard.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/owner_nl_actions.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 0 | TODO | Not audited in this phase. |
| 30 | `app/handlers/pdf_grid_table_parser.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 16 | `app/handlers/pdf_search.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `app/handlers/permanent_blocklist.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 4 / 1 | TODO | Not audited in this phase. |
| 5 | `app/handlers/personal_mute.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_personal_mute_notice`, `group_personal_unmute_notice`. |
| 5 | `app/handlers/personal_mute_dm.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `app/handlers/poll_announcement.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/handlers/poll_answer.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/handlers/poll_option_photos.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/handlers/premium_pack_manager.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 1 | TODO | Not audited in this phase. |
| 15 | `app/handlers/premium_study_pdf.py` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/handlers/promo_core.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/handlers/promo_hub.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 3 / 2 | TODO | Not audited in this phase. |
| 30 | `app/handlers/promo_recurring_core.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/handlers/promote_admin.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 2 / 1 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_ea563242ad38b082`, `group_b1e19e87cccef924`, `group_ca43b9a2aca98b76`, `group_a3c85650c080a4ff`, `group_e0b2bbf0c642a9e2`, `group_97516102d1f0f275`, `group_fb0159955170d56d`, `group_539cc7bf3afcc488`, `group_aacbce071aca96e8`, `group_acf7972aa36c5404`, `group_b667c5c1dfa5f258`, `group_ecf70c6ea75b2f23`, `group_90d25e744fe1edd3`, `group_fbe99baa1559d320`, `group_b59b2a29126d3c67`, `group_7a27bb4e2fa4cd45`, `group_25fd65b42cd0030b`. |
| 15 | `app/handlers/questions_pdf.py` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | 1 / 0 | TODO | Not audited in this phase. |
| 5 | `app/handlers/quiet_notif_custom.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 1 / 1 | TODO | Not audited in this phase. |
| 8 | `app/handlers/quiz.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_b53a58c42930eb44`. |
| 8 | `app/handlers/quiz_reader.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/handlers/quizcard.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/handlers/reaction_lock.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 2 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_a363af00bba43a21`, `group_3e9f3f69f6550aaf`, `group_e1e4689bde65fea6`, `group_8780b6799332e3a5`, `group_614e805a72841ab6`, `group_1ad97097f5be5ffb`, `group_60a005632d53327c`. |
| 30 | `app/handlers/report_handler.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 1 | TODO | Not audited in this phase. |
| 13 | `app/handlers/richest.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 19 | `app/handlers/roast.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 3 / 0 | TODO | Roast engagement body parity stays open. |
| 13 | `app/handlers/sangmata.py` | `tgcloud/lib/phase6_studios.js` | 5 / 1 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_c0aa91557f379c21`, `group_89e2f1b009ba05e6`, `group_34c57dd1ea6f78a4`, `group_42518df321254c07`, `group_f9d9ecb62765419d`, `group_bb4346688e03cd8c`, `group_2149320a829e10fe`, `group_0d5c39f3388c86d3`, `group_a008ab8c13ae9e8a`, `group_77358cff1c5c72f4`, `group_35273b7ad56f9f7d`, `group_b87a245a97c0cbdd`. |
| 21 | `app/handlers/scan_deleted_users.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 1 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_d385752a41383eea`, `group_031899b2dda8f0c7`, `group_db41d987e886453a`, `group_2f20de98ab928b02`, `group_653b036ddaf6e76a`, `group_65c28d6efc358ee7`, `group_c51901102f36a07f`, `group_58d818d15e6cd4ca`, `group_09a329ab4acaabe9`. |
| 16 | `app/handlers/scanbooks.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/handlers/scholars_promo.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/handlers/scholars_studio.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 19 | `app/handlers/secret_message.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 0 | TODO | Not audited in this phase. |
| 16 | `app/handlers/sendfile.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 4 / 2 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_8488cbcf0218593b`. |
| 30 | `app/handlers/sent_commands.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 4 / 1 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_99ab61d83897e10b`, `group_11e70a243d48b83b`, `group_29ac09899ba54b16`, `group_d93b1bc72da967c8`, `group_286ad641df943074`. |
| 8 | `app/handlers/setliveleaderboard.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/handlers/setquiz.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `app/handlers/settings_live_actions.py` | `tgcloud/lib/deep_p1_settings_live.js`, `tgcloud/lib/settings_customizer.js`, `tgcloud/lib/settings_customizer_prompts.js`, `tgcloud/handlers/message.js`, `tgcloud/handlers/callback_query.js` | 2 / 1 | TODO | Welcome/leave cards, customizer inputs/media/buttons/topics/preview and silent toggle policy implemented; other live panels/inputs remain incomplete. |
| 19 | `app/handlers/shayari.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Shayari engagement body parity stays open. Group UI catalog handoff for this source file: `group_214ef2d2029d8177`, `group_732eaf0ea07a186c`. |
| 4 | `app/handlers/smart_moderation.py` | `tgcloud/lib/phase4/smart_moderation.js` | 0 / 0 | DONE | Alert decisions, temporary auto-delete and resolution actions. Registration matches the pinned bot, which enables callbacks only. |
| 7 | `app/handlers/smart_reactions_pro.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 4 / 1 | TODO | Not audited in this phase. The unregistered root reaction-panel error `group_c731925b7e7c2583` belongs to the reactions panel workflow. The recorded Python ref has no `app/handlers/text_sticker.py`. Its 10 v7 catalog entries are retained as historical records for the Phase 7 sticker workflow. |
| 2 | `app/handlers/start.py` | `tgcloud/lib/start_ui.js`, `tgcloud/lib/menu_pro.js`, `tgcloud/handlers/message.js` | 0 / 0 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 13 | `app/handlers/steal_protect.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_fe152b3956d91389`, `group_2b45135015cb1f21`, `group_875286c380ddbbbf`, `group_5d312ec1caec60f0`, `group_ae02b7ab5f8c8397`, `group_4e28c9c68727f556`, `group_7eb12bae2be2cb56`, `group_5f2d0f504af3d03f`. |
| 7 | `app/handlers/sticker_ban_manager.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 1 | TODO | Not audited in this phase. |
| 7 | `app/handlers/sticker_delete_mode.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/handlers/sticker_guard.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/handlers/sticker_maker.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 1 / 0 | TODO | Not audited in this phase. |
| 7 | `app/handlers/sticker_silence.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/handlers/sticker_studio_cmd.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 1 / 0 | TODO | Not audited in this phase. |
| 14 | `app/handlers/study_tracker.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 2 / 1 | TODO | Not audited in this phase. |
| 21 | `app/handlers/tag_blast_pro.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 3 / 1 | TODO | Not audited in this phase. |
| 21 | `app/handlers/tag_mention.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 2 / 1 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_ea91401865c27910`, `group_5bde4474931039b5`, `group_7fc6eba8b3f1475e`, `group_daf47dda592c7384`, `group_8e3cbce09d00bf94`, `group_59b18ca1e76a4b19`, `group_ddb6a9d239ef7fe6`, `group_127320010ec41fbb`, `group_c141bf078644e4f0`, `group_1ba80edd39d843d8`, `group_d55423fbeca11bd6`, `group_1c746d70f611480b`. |
| 21 | `app/handlers/tag_mention_config.json` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | N/A | TODO | Not audited in this phase. |
| 8 | `app/handlers/todayquiz.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 2 / 3 | TODO | Not audited in this phase. |
| 21 | `app/handlers/topic_auto_delete.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_caf31ca091dae26b`, `group_4493c11dff1d7e6b`, `group_ce1bbd4669014047`, `group_200087f8e94de9ba`, `group_117122777a5a8d6c`, `group_936fc3c0fe65171f`, `group_b5eb7c10b7575a2a`, `group_6c52fd249c88191e`. |
| 21 | `app/handlers/topic_cleanup.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 2 / 1 | TODO | Not audited in this phase. |
| 5 | `app/handlers/total_silence.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_a130d9fbc8e1db7c`. |
| 5 | `app/handlers/total_silence_commands.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_ef77493c59bbb1ba`, `group_total_silence_on`. |
| 24 | `app/handlers/voice_chat_v52.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 1 / 1 | TODO | Not audited in this phase. |
| 19 | `app/handlers/voting_system.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 0 | TODO | Not audited in this phase. |
| 4 | `app/handlers/warnings.py` | `tgcloud/lib/phase4/warnings.js` | 0 / 0 | DONE | Group-local strikes, escalation, reset, status and the Anti-Spam settings workflow. |
| 6 | `app/handlers/welcome.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_37f2eeb536c533df`, `group_205d9190c42a8efd`, `group_5b65de22a85976bd`. |
| 19 | `app/handlers/whisper_dm_group.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 1 | TODO | Not audited in this phase. |
| 7 | `app/handlers/word_sticker_triggers.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 2 / 1 | TODO | Not audited in this phase. |
| 12 | `app/handlers/yakeen.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_cf8384dca84e3d6a`, `group_a590720d1b12d1b7`, `group_8e9d22121cd4be02`, `group_bb68b38b0705a962`, `group_702da3c547432a81`, `group_79c5f05da94d7a1c`, `group_0d71319624562937`, `group_32e0587b8da0b608`, `group_76721d701785d182`, `group_8a1c35b16c8303e6`, `group_6c20996477d62c88`, `group_eefb2917b648fdfe`, `group_4a42107505ea953a`, `group_dea4ab02762cebbb`, `group_58f63cd723ad7a1f`, `group_bd5612750ebe6569`, `group_c8f9e0becbeb59c3`, `group_3c5794bd8462e0cf`, `group_343785b858a1e01c`. |
| 12 | `app/handlers/yakeen4_clean_planner.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `app/handlers/yakeen_announcement_pro.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 1 | TODO | Not audited in this phase. |
| 12 | `app/handlers/yakeen_rts_studio.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 1 | TODO | Not audited in this phase. |
| 14 | `app/handlers/ypt_list.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/keyboards/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/miniapp/ai_10type_v37.css` | `miniapp/ai_10type_v37.css` | N/A | TODO | Not audited in this phase. |
| 9 | `app/miniapp/ai_10type_v37.js` | `miniapp/ai_10type_v37.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/animated_lock_v18_1.css` | `miniapp/animated_lock_v18_1.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/app.js` | `miniapp/app.js` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/applock_v15.css` | `miniapp/applock_v15.css` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/applock_v15.js` | `miniapp/applock_v15.js` | N/A | TODO | Not audited in this phase. |
| 27 | `app/miniapp/autopay_support_v24.css` | `miniapp/autopay_support_v24.css` | N/A | TODO | Not audited in this phase. |
| 27 | `app/miniapp/autopay_support_v24.js` | `miniapp/autopay_support_v24.js` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/cbt_nta_v21.css` | `miniapp/cbt_nta_v21.css` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/cbt_nta_v21.js` | `miniapp/cbt_nta_v21.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/cbt_pro_ui_v63.css` | `miniapp/cbt_pro_ui_v63.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/chat_history_v34.css` | `miniapp/chat_history_v34.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/chat_history_v34.js` | `miniapp/chat_history_v34.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/checkout_v17.css` | `miniapp/checkout_v17.css` | N/A | TODO | Not audited in this phase. |
| 24 | `app/miniapp/font_studio_v51.css` | `miniapp/font_studio_v51.css` | N/A | TODO | Not audited in this phase. |
| 24 | `app/miniapp/font_studio_v51.js` | `miniapp/font_studio_v51.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/fullscreen_toggle_v39.js` | `miniapp/fullscreen_toggle_v39.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/home_hero_motion_v67.css` | `miniapp/home_hero_motion_v67.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/home_hero_motion_v67.js` | `miniapp/home_hero_motion_v67.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/index.html` | `miniapp/index.html` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/lock_contrast_v18_3.css` | `miniapp/lock_contrast_v18_3.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/lock_state_tagger_v18_4.js` | `miniapp/lock_state_tagger_v18_4.js` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/mock_syllabus_v19.css` | `miniapp/mock_syllabus_v19.css` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/mock_syllabus_v19.js` | `miniapp/mock_syllabus_v19.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/neet_jee_math_v26.css` | `miniapp/neet_jee_math_v26.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/neet_jee_math_v26.js` | `miniapp/neet_jee_math_v26.js` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/notif_hub_v53.css` | `miniapp/notif_hub_v53.css` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/notif_hub_v53.js` | `miniapp/notif_hub_v53.js` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/owner_bot_center_v11.js` | `miniapp/owner_bot_center_v11.js` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/owner_link.js` | `miniapp/owner_link.js` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/owner_reports.js` | `miniapp/owner_reports.js` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/owner_studio_v62.css` | `miniapp/owner_studio_v62.css` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/owner_studio_v62.js` | `miniapp/owner_studio_v62.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/practice_pro_v8.css` | `miniapp/practice_pro_v8.css` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/practice_studio_v28.css` | `miniapp/practice_studio_v28.css` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/practice_studio_v28.js` | `miniapp/practice_studio_v28.js` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/prep_vault_v56.css` | `miniapp/prep_vault_v56.css` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/prep_vault_v56.js` | `miniapp/prep_vault_v56.js` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/profile_pro_v18_5.css` | `miniapp/profile_pro_v18_5.css` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/profile_pro_v18_5.js` | `miniapp/profile_pro_v18_5.js` | N/A | TODO | Not audited in this phase. |
| 12 | `app/miniapp/qotd_pro_v62.css` | `miniapp/qotd_pro_v62.css` | N/A | TODO | Not audited in this phase. |
| 12 | `app/miniapp/qotd_pro_v62.js` | `miniapp/qotd_pro_v62.js` | N/A | TODO | Not audited in this phase. |
| 12 | `app/miniapp/qotd_who.css` | `miniapp/qotd_who.css` | N/A | TODO | Not audited in this phase. |
| 12 | `app/miniapp/qotd_who.js` | `miniapp/qotd_who.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/recent_activity_v10.css` | `miniapp/recent_activity_v10.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/rich_qformat_v32.css` | `miniapp/rich_qformat_v32.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/rich_qformat_v32.js` | `miniapp/rich_qformat_v32.js` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/shine_profile_v49.css` | `miniapp/shine_profile_v49.css` | N/A | TODO | Not audited in this phase. |
| 28 | `app/miniapp/shine_profile_v49.js` | `miniapp/shine_profile_v49.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/smart_guard_math_v27.css` | `miniapp/smart_guard_math_v27.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/smart_guard_math_v27.js` | `miniapp/smart_guard_math_v27.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/splash_v14.css` | `miniapp/splash_v14.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/studio_polish_v64.css` | `miniapp/studio_polish_v64.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/studio_polish_v64.js` | `miniapp/studio_polish_v64.js` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/studio_v20_pro.css` | `miniapp/studio_v20_pro.css` | N/A | TODO | Not audited in this phase. |
| 29 | `app/miniapp/studio_v20_pro.js` | `miniapp/studio_v20_pro.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/styles.css` | `miniapp/styles.css` | N/A | TODO | Not audited in this phase. |
| 27 | `app/miniapp/support_pro_v61.css` | `miniapp/support_pro_v61.css` | N/A | TODO | Not audited in this phase. |
| 27 | `app/miniapp/support_pro_v61.js` | `miniapp/support_pro_v61.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/svg_nav_icons.js` | `miniapp/svg_nav_icons.js` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/syllabus_pdf_v22.css` | `miniapp/syllabus_pdf_v22.css` | N/A | TODO | Not audited in this phase. |
| 26 | `app/miniapp/syllabus_pdf_v22.js` | `miniapp/syllabus_pdf_v22.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/tunnel_switcher_v38.css` | `miniapp/tunnel_switcher_v38.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/tunnel_switcher_v38.js` | `miniapp/tunnel_switcher_v38.js` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/turbo_boot_v18.js` | `miniapp/turbo_boot_v18.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/ultra_ui_v29.css` | `miniapp/ultra_ui_v29.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/ultra_ui_v29.js` | `miniapp/ultra_ui_v29.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/ultra_v52.css` | `miniapp/ultra_v52.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/ultra_v52.js` | `miniapp/ultra_v52.js` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/ultra_v52_boot.js` | `miniapp/ultra_v52_boot.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/universal_fx_v60.css` | `miniapp/universal_fx_v60.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/universal_fx_v60.js` | `miniapp/universal_fx_v60.js` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/v11_master.css` | `miniapp/v11_master.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/v13_sessions.css` | `miniapp/v13_sessions.css` | N/A | TODO | Not audited in this phase. |
| 30 | `app/miniapp/v9_master.css` | `miniapp/v9_master.css` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/web_auth_v23.css` | `miniapp/web_auth_v23.css` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp/web_auth_v23.js` | `miniapp/web_auth_v23.js` | N/A | TODO | Not audited in this phase. |
| 25 | `app/miniapp_server.py` | `miniapp/index.html`, `miniapp/app.js`, `tgcloud/endpoints/api.js` | 0 / 0 | TODO | Not audited in this phase. |
| 1 | `app/models/__init__.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/autoquiz_job.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/base.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/bot_message.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/emergency_mute_setting.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/group.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/group_ai_memory.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/group_personal_mute.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/group_topic_mute.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/group_welcome_history.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/night_mode_topic.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/question.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/question_response.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/quiz.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/quiz_attempt.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/quiz_manager_access.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/quiz_poll_mapping.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/quiz_run.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 1 | `app/models/user.py` | `tgcloud/schema.js`, `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | All model columns declared; repository operations tested. Timestamp representation adapters documented. |
| 30 | `app/neet_chapters.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/owner_dashboard.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 1 / 1 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/__init__.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/config.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/data/file_upload_settings.json` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 17 | `app/rebrand/data/rebrand.sqlite3` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 17 | `app/rebrand/data/rebrand_pro_config.json` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 17 | `app/rebrand/db.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/__init__.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/gemini_keys.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/geminikeys.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/groq_keys.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/groqkeys.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/key_rotation.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/mtproto_client.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/handlers/rebrand.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/integration.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 2 / 2 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_cc640f486ccc4ea3`, `group_de28a2e645a2ed0e`, `group_758a69986a0bc255`. |
| 17 | `app/rebrand/rebrand_pro.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/rebrand/utils.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 1 | `app/repositories/__init__.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/bot_message_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/group_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/question_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/question_response_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/quiz_attempt_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/quiz_manager_access_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/quiz_poll_mapping_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/quiz_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/quiz_run_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 1 | `app/repositories/user_repository.py` | `tgcloud/lib/core_repositories.js` | 0 / 0 | DONE | Python method signatures and SQL operations ported; real SQLite tests. |
| 30 | `app/services/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/adult_media_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/ai_10type_generator_v37.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/ai_generation_runner.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/ai_key_status_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/ai_profanity_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/ai_provider_router.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/ai_question_optimizer_v2.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/ai_question_scheduler.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/ai_smart_guard_v27.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 10 | `app/services/all_day_quiz_pdf.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 0 | TODO | Not audited in this phase. |
| 10 | `app/services/all_day_report_pro.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/animated_reactions_pro.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 1 / 1 | TODO | Not audited in this phase. |
| 7 | `app/services/animated_sticker_engine.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/api_key_manager.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `app/services/approved_members.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/autoquiz_ai_syllabus_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `app/services/autoquiz_alert_settings_ui.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/autoquiz_daily.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. Group UI catalog handoff for this source file: `group_autoquiz_alert_v1`. |
| 30 | `app/services/autoquiz_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/autoquiz_job_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/autoquiz_smart_picker.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 16 | `app/services/book_hunter_ai.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/books_card_renderer.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/bot_message_tracker.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/button_studio_webapp.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/chat_history_v34.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. The `v34_chat_messages` and `v34_user_directory` archive ingestion, import and read model belong here. Native inline recognizes the history route and enforces access without sourcing shared cards from the private DM inbox. |
| 22 | `app/services/chatautomation_ai.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 22 | `app/services/chatautomation_purge_pro.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 22 | `app/services/chatautomation_store.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 22 | `app/services/chatautomation_userbot.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 5 | `app/services/chup_bot_silencer_pro.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/countdown_dm_broadcast.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 1 / 1 | TODO | Not audited in this phase. |
| 11 | `app/services/daily_countdown_renderer.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/daily_vichaar_library.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `app/services/dm_ai_settings.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/dm_forensic_store.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/services/dm_forward_pro.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 2 / 1 | TODO | Not audited in this phase. |
| 30 | `app/services/dm_pool_sync_v67.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/services/dm_report_pdf.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/services/dm_start_rescuer.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/doubt_notebook_engine.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/doubt_solver_panel.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/doubt_solver_v2_engine.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/drip_answer_guard.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/drip_engine.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `app/services/easy_buttons_pro.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `app/services/elisha_test_announcement_image.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/elisha_voice_engine.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/emergency_mute_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/explanation_formatter_v33.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `app/services/font_studio_v51.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/gemini_ai.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `app/services/global_typewriter_pro.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 1 / 1 | TODO | Not audited in this phase. |
| 9 | `app/services/groq_ai.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/groq_telemetry.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/group_ai_memory.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Memory helper exists; integration with Group AI bodies stays in Phase 9. |
| 3 | `app/services/group_ai_settings.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 0 | TODO | Not audited in this phase. |
| 5 | `app/services/group_mute_permission.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/group_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/guard_gate_server.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/guard_multi_approver.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 3 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/handwritten_notebook_renderer.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 2 | `app/services/help_center_pro.py` | `tgcloud/lib/help_center.js` | 0 / 0 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `app/services/id_swipe_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/inline_doubt_solver.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 2 / 1 | TODO | Inline doubt-solver body parity stays open. |
| 19 | `app/services/inline_whisper_history_pro.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 6 / 0 | TODO | Not audited in this phase. |
| 6 | `app/services/join_request_autodm.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 4 / 4 | TODO | Not audited in this phase. |
| 6 | `app/services/join_verify_quiz.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/services/joinreq_intel_pro.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/services/library_ai_provider.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/library_autoguard_scanner.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 1 | TODO | Not audited in this phase. |
| 30 | `app/services/library_generation_dashboard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/library_generation_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/library_generation_worker.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 10 | `app/services/library_question_manager.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 2 | TODO | Not audited in this phase. |
| 4 | `app/services/link_type_rules.py` | `tgcloud/lib/phase4/link_type_rules.js` | 0 / 0 | DONE | Twenty categories, independent chat and bio rules, presets, SQLite persistence and Settings RBAC. |
| 30 | `app/services/live_quiz_ai_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/master_quiz_engine_v39.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_ai.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_ai_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 27 | `app/services/miniapp_autopay_v24.py` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_avatars.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_bot_sync.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_cbt_v21.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_db.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_jee_math_v26.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 26 | `app/services/miniapp_mock_syllabus.py` | `miniapp/app.js`, `tgcloud/lib/miniapp_student_api.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_notifications_v53.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_payments.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_pdf_dm_fix_v29.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_pdf_studio.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_practice_v28.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/miniapp_prep_vault_v56.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 13 | `app/services/miniapp_profile_gmail_v49.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_security_audit.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/services/miniapp_support_v24.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 26 | `app/services/miniapp_syllabus_pdf_v22.py` | `miniapp/app.js`, `tgcloud/lib/miniapp_student_api.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/miniapp_v20_studio.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 25 | `app/services/miniapp_web_auth_v23.py` | `miniapp/index.html`, `miniapp/app.js`, `tgcloud/endpoints/api.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/mode_banner_card.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 4 | `app/services/moderation_shield.py` | `tgcloud/lib/phase4/moderation_shield.js` | 0 / 0 | DONE | Ban and restriction guards, mute-state cleanup and member permissions restoration. |
| 3 | `app/services/native_modes_store.py` | `tgcloud/schema.js`, `tgcloud/lib/native_modes_settings.js`, `tgcloud/lib/native_controls.js`, `tgcloud/lib/native_bot_firewall.js` | 0 / 0 | TODO | Native flags, Secretary connection/deletion logs, trusted bots, managed bots and firewall state implemented; full source store contracts remain incomplete. |
| 30 | `app/services/ncert_diagram_bank.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/neet_question_card.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/services/owner_ai_sync.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/services/owner_mod_store.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `app/services/owner_mod_sync.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 16 | `app/services/pdf_realtime_monitor.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `app/services/pdf_unicode_support.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 13 | `app/services/points_wallet.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/poll_option_photo_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 15 | `app/services/premium_study_pdf.py` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | 0 / 0 | TODO | Not audited in this phase. |
| 2 | `app/services/premium_ui_engine_v102.py` | `tgcloud/lib/premium_ui_v102.js`, `tgcloud/lib/tg_api.js` | 1 / 1 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 28 | `app/services/prep_vault_ai_online_v65.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_ncert_data_v57.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_ncert_extras_v57_1.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v59_content.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v59_formulas.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v65_ncert_formulas.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v65_ncert_notes_extras.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v66_content_2x.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v66_formulas_2x.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v66_notes_boost_2x.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 28 | `app/services/prep_vault_v67_elements_mpbp.py` | `tgcloud/lib/miniapp_student_api.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 13 | `app/services/profile_card_themes.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 13 | `app/services/profile_clone_pro.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `app/services/provider_rotation.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/quarantine_zero_error_gate.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/question_bank_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/question_dedup_engine.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 15 | `app/services/question_paper_pdf.py` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/question_response_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 5 | `app/services/quiet_mode_service.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_activity_logger.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_alert_engine.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. The shared alert engine owns provider-driven motivation and its full quiz-card policy. Phase 3 owns alert Settings, live edits, and cleanup for its Serverless delivery paths. |
| 8 | `app/services/quiz_attempt_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_manager_access_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_poll_mapping_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_poll_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_run_pdf_report.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_run_poll_launcher.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `app/services/quiz_run_scheduler.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. The full Python job lifecycle, including regeneration and cancellable in-process workers, remains here. Phase 3 wires the saved preferences into the minute scheduler and group alert refresh. |
| 8 | `app/services/quiz_run_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 8 | `app/services/quiz_service.py` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/render_ram_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 1 / 0 | TODO | Not audited in this phase. |
| 13 | `app/services/sangmata_pro.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 18 | `app/services/scholars_dm_turbo.py` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 2 | `app/services/settings_rbac_pro.py` | `tgcloud/lib/settings_rbac.js`, `tgcloud/lib/advanced_block_gate.js` | 0 / 0 | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `app/services/smart_quiz_quality.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/smart_reactions_store.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/sticker_studio_image.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/sticker_studio_server.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/sticker_studio_store.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 7 | `app/services/sticker_studio_ui.py` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/telegram_quiz_poll_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 22 | `app/services/telethon_resolver.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 22 | `app/services/topic_auto_delete_recovery.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 5 | `app/services/total_silence_service.py` | `tgcloud/lib/moderation.js`, `tgcloud/lib/phase8_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/tunnel_switcher_v38.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/services/unified_ai_guard_core.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 19 | `app/services/voting_studio_pro.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 1 / 1 | TODO | Not audited in this phase. |
| 30 | `app/services/webhook_engine_pro.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 2 / 0 | TODO | Not audited in this phase. |
| 6 | `app/services/welcome_custom_service.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 19 | `app/services/whisper_channel_auth.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 0 | TODO | Not audited in this phase. Phase 3 native inline consumes verified links and performs live Bot API checks. Owner-facing channel linking, unlinking, and challenge commands remain here. |
| 19 | `app/services/whisper_store.py` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | 0 / 0 | TODO | Not audited in this phase. Phase 3 declares and consumes the `wh_channel_links` storage contract. Migration of populated legacy channel links and the interactive challenge workflow remain here. |
| 12 | `app/services/yakeen_announcement_scheduler.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `app/services/yakeen_owner_alert.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `app/services/yakeen_rts_card_renderer.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/ui_message_catalog.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `app/utils/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `app/utils/button_ui.py` | `tgcloud/lib/easy_buttons.js`, `tgcloud/lib/font_studio.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/utils/question_parser.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/utils/question_type_detector.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `app/utils/telegram.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `assets/elisha_avatar.jpg` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `assets/pdf_fonts/NotoSansDevanagari-Regular.ttf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 18 | `assets/scholars_kingdom.png` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 3 | `autoleave_settings.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 11 | `autoquiz_daily_config.json` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | N/A | TODO | Not audited in this phase. |
| 1 | `bot.py` | `tgcloud/schema.js`, `tgcloud/lib/config.js`, `tgcloud/lib/core_repositories.js`, `tgcloud/handlers/message.js`, `tgcloud/handlers/callback_query.js` | 112 / 131 | TODO | Core dispatch and /power gate wired. Delegated handler and startup parity remains open; see source-boundary section. |
| 30 | `bot_supervisor.sh` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 14 | `daily_accountability_scheduler.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 23 | `data/.sync_state.lock` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 23 | `data/.sync_state_last_fp.json` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 23 | `data/.sync_state_now` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 19 | `data/.whisper_secret.key` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 19 | `data/.whisper_v2.key` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/answer_guard_cache.db` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/autoquiz_alert_prefs.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/autoquiz_used_history.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/bot_avatar.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_1898961387.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_6201542083.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_7444436460.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_7871777046.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8314463017.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8432863303.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8641702042.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8733100826.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8735384132.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8812085402.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_8949872235.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_900000000001.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_900000000002.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_900000000003.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_900000000004.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_9153932105.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_9155914783.none` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 27 | `data/avatar_cache/u_9172209950.jpg` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/batch_syllabi.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 18 | `data/contact_owner_requests.json` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 11 | `data/countdown_dm_reports.db` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | N/A | TODO | Not audited in this phase. |
| 11 | `data/daily_countdown_settings.json` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | N/A | TODO | Not audited in this phase. |
| 19 | `data/dm_engagement.db` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/dm_forensic_archive.db` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 3 | `data/elisha_group_ui_v6.sqlite3` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/elisha_miniapp_pro.db` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 2 | `data/elisha_start_ui.json` | `tgcloud/lib/menu_pro.js` | N/A | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `data/elisha_ui_customizations.sqlite3` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/elisha_voice_prefs.db` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 19 | `data/elisha_whisper.db` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 19 | `data/elisha_whisper_v2.db` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 12 | `data/generated/elisha_nrts_announcement.png` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | N/A | TODO | Not audited in this phase. |
| 12 | `data/generated/elisha_yakeen_announcement.png` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_pdfs/c22165f24d868ae4c2132769__Physics mix _20 Qs_.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/All-Subjects Mix 10 Qs_8949872235_20261201_183729.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/All-Subjects Mix 10 Qs_8949872235_20261201_183743.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Botany 1 ch_8949872235_20261130_203249.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Botany 2 ch_8735384132_20261130_203906.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Hard 80 ch_8949872235_20261201_124515.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Hard 80 ch_8949872235_20261201_124526.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Mathematics 1 ch_8949872235_20261201_173923.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Mixed All Hard_8949872235_20261130_222724.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/generated_practice_pdfs/Mixed Hard 3 subjects  4 ch_8949872235_20261130_235520.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 2 | `data/menu_pro_studio.db` | `tgcloud/schema.js`, `tgcloud/lib/menu_telemetry.js` | N/A | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `data/miniapp_audit.jsonl` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/miniapp_pdfs/doc_electrochemistry_500q_5565.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `data/miniapp_public_url.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 21 | `data/owner_phase_sync.db` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/premium_pack_store.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 18 | `data/promo_hub.db` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 8 | `data/quiz_alert_state.json` | `tgcloud/lib/quiz_engine.js`, `tgcloud/lib/ui_clone_p5_quiz_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_batch_state.json` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `data/scholars_dm_profiles.json` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_recipients.json` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/PREMIUM_DESIGN_TEST.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/SCHOLARS_DESIGN_SAMPLE.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/Scholars_DM_Analytics_SK-261125-001_120908.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261014_163318.txt` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261014_163926.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261016_141626.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261017_181651.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261110_185227.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 18 | `data/scholars_dm_reports/scholars_dm_20261125_113536.pdf` | `tgcloud/lib/phase4_studios.js`, `tgcloud/lib/owner_studios.js` | N/A | TODO | Not audited in this phase. |
| 14 | `data/study_tracker.sqlite3` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | N/A | TODO | Not audited in this phase. |
| 3 | `data/tag_mention_settings.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/web_avatars/u_900000000001.jpg` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 12 | `data/yakeen_announcement_pro.json` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | N/A | TODO | Not audited in this phase. |
| 30 | `data/ypt_registrations.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `edge_autodm_service.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `elisha_neet_tracker/__init__.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `elisha_neet_tracker/neet_tracker.sqlite3` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | N/A | TODO | Not audited in this phase. |
| 14 | `elisha_neet_tracker/tracker.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 1 / 0 | TODO | Not audited in this phase. |
| 6 | `elisha_rejoin_links.json` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | N/A | TODO | Not audited in this phase. |
| 15 | `generated_study_pdfs/NEET_Formula_Sheet_Newton_s_Laws_of_Motion_Elisha_20261029_110508.pdf` | `tgcloud/lib/study_pdf.js`, `tgcloud/lib/miniapp_files.js` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Biology_Cell_Structure.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Cover_Font_FIXED.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Diagram_Final_QA.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Diagram_KeepTogether_QA.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Diagram_Render.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Diagram_Render_FIXED.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Math_Symbols.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Math_Symbols_FIXED.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Responsive_Layout.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Roboto_Math.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/TEST_Watermark_QA.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Cell_structure.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Cell_structure_0fb12251db.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Cell_structure_3bd4a57545.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Cell_structure_5d69234e5c.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Ecological_pyramid.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Mitochondrion.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Mitochondrion_604dff6b71.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Mitochondrion_72cbbe3e38.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Mitochondrion_c16377af13.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_Plant_cell_structure.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_qa/cell.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_qa/cell_structure.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_qa/mitochondrion.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/diagram_qa/regression_test.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/elisha_biology_diagram_test.png` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/elisha_pdf_image_test.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `generated_study_pdfs/unicode_test.pdf` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 12 | `info_announcements.db` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | N/A | TODO | Not audited in this phase. |
| 22 | `login_telethon.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `manage_groq_keys.py` | `tgcloud/lib/ai_client.js`, `tgcloud/lib/deep_p6_guard_vault.js` | 0 / 0 | TODO | Not audited in this phase. |
| 2 | `menu_access.json` | `tgcloud/lib/menu_pro.js` | N/A | DONE | Core contract verified across Phase 2 commits; downstream delegates and runtime boundaries are listed in the closure section. |
| 30 | `migrations/env.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/script.py.mako` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 13 | `migrations/versions/014c072e4ab9_add_group_profile_toggle.py` | `tgcloud/lib/phase6_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/2029433c1988_add_group_member_tracking.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 21 | `migrations/versions/2d9782fb6b48_add_personal_auto_delete_mutes.py` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/3a1f8c9d7e21_add_quiz_alert_message_id.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/4c2e7f91ab36_add_live_leaderboard_message_id.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/4dddc9a19533_add_muted_group_permissions.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `migrations/versions/5ae0479d7fc6_add_yakeen_announcement_settings.py` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/5c1757a93101_initial_schema.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/5f8a2d1c7b34_add_quiz_thread_ids.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/69678c68a814_add_quiz_groups_and_target_chat.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/712ecd3f0910_add_bot_messages.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `migrations/versions/7c91e4b2a6d8_add_scheduled_quiz_alert_state.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/8b72f1c4d901_add_night_mode_topics.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/9c83d5e1f204_add_day_mode_to_night_topics.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/a7b8c9d0e1f2_add_quiz_manager_access.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/a959c4d4ddee_add_mute_expiry.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/ace0f3d88647_add_quiz_poll_mappings.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/b7d8e9f0a1b2_add_dynamic_day_mode_times.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `migrations/versions/c1d2e3f4a5b6_add_dynamic_mode_settings.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `migrations/versions/d4e5f6a7b8c9_add_autoquiz_jobs.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 9 | `migrations/versions/e9c54329c1b4_add_group_ai_memory.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | Schema is declared; Group AI feature verification stays in Phase 9. |
| 30 | `migrations/versions/f1a7c9d2e4b6_add_question_image_file_id.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 6 | `migrations/versions/f2c7a91d4e6b_add_group_welcome.py` | `tgcloud/handlers/chat_member.js`, `tgcloud/handlers/chat_join_request.js`, `tgcloud/lib/join_verify.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `miniapp_tunnel.sh` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 3 | `more_settings_pun_dur.json` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/README.md` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/anatomy_of_flowering_plants.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/biodiversity_and_conservation.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/biological_classification.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/biomolecules.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/cell_cycle_and_cell_division.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/cell_the_unit_of_life.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/ecosystem.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/microbes_in_human_welfare.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/molecular_basis_of_inheritance.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/morphology_of_flowering_plants.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/organisms_and_populations.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/photosynthesis_in_higher_plants.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/plant_growth_and_development.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/plant_kingdom.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/principles_of_inheritance_and_variation.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/respiration_in_plants.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/sexual_reproduction_in_flowering_plants.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/botany/the_living_world.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/physics/thermal_properties_of_matter.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/animal_kingdom.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/biotechnology_and_its_applications.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/biotechnology_principles_and_processes.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/body_fluids_and_circulation.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/breathing_and_exchange_of_gases.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/chemical_coordination_and_integration.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/evolution.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/excretory_products_and_their_elimination.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/human_health_and_disease.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/human_reproduction.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/locomotion_and_movement.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/neural_control_and_coordination.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/reproductive_health.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `ncert_reference/zoology/structural_organisation_in_animals.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 21 | `owner_group_commands.json` | `tgcloud/lib/owner_tools.js`, `tgcloud/lib/owner_nl_engine.js` | N/A | TODO | Not audited in this phase. |
| 30 | `pdf_index.db` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/Allura-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/GreatVibes-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/NotoSansCherokee-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/NotoSansEgyptianHieroglyphs-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/NotoSansMath-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/PatrickHand-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/Roboto-Bold.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 13 | `profile_fonts/Satisfy-Regular.ttf` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 10 | `qb_auto_audit.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 0 | TODO | Not audited in this phase. |
| 10 | `qb_quarantine_gate.py` | `tgcloud/lib/deep_p2_library_pro.js`, `tgcloud/lib/deep_p3_quiz_deep.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `qgate.sh` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 7 | `reaction_lock_users.json` | `tgcloud/lib/smart_reactions.js`, `tgcloud/lib/phase12_studios.js` | N/A | TODO | Not audited in this phase. |
| 22 | `reauthorize_telethon.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 24 | `render_start.py` | `tgcloud/lib/menu_pro.js`, `tgcloud/lib/help_center.js` | 0 / 0 | TODO | OS image-rendering script belongs to branding/rendering; body parity stays open. |
| 30 | `repair_sessions.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `requirements-edge.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `requirements.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `requirements_exact_freeze.txt` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 13 | `sangmata.db` | `tgcloud/lib/phase6_studios.js` | N/A | TODO | Not audited in this phase. |
| 16 | `scan_group_pdfs.py` | `tgcloud/lib/deep_p10_rebrand_final.js` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `schedule_ypt_card.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `schedule_ypt_general.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `scripts/install_pdf_unicode_fix.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `scripts/migrate_study_tracker.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 17 | `scripts/test_pdf_unicode_fix.py` | `tgcloud/lib/deep_p10_rebrand_final.js`, `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `send_ypt_card_topic.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 16 | `sendfile.db` | `tgcloud/lib/deep_p10_rebrand_final.js` | N/A | TODO | Not audited in this phase. |
| 30 | `sync_guard.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 23 | `sync_state.py` | `tgcloud/lib/worker_client.js` | 0 / 0 | TODO | Not audited in this phase. |
| 23 | `sync_state.py.pre_guard_bak` | `tgcloud/lib/worker_client.js` | N/A | TODO | Not audited in this phase. |
| 30 | `termux_reel_uploader.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 30 | `termux_upi_watcher.sh` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |
| 30 | `tests/__init__.py` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | 0 / 0 | TODO | Not audited in this phase. |
| 3 | `tests/test_group_ai_settings.py` | `tgcloud/lib/settings_ui.js`, `tgcloud/lib/deep_p1_settings_live.js` | 0 / 0 | TODO | Not audited in this phase. |
| 14 | `tests/test_study_tracker_native_poll.py` | `tgcloud/lib/study_tracker.js`, `tgcloud/lib/miniapp_tracker.js` | 0 / 0 | TODO | Not audited in this phase. |
| 11 | `tools/requeue_drip_questions_35662_35688.py` | `tgcloud/lib/autoquiz_daily.js`, `tgcloud/lib/phase4_studios.js`, `tgcloud/tasks/scheduler_tick.js` | 0 / 0 | TODO | Not audited in this phase. |
| 27 | `tools/restore_drip_false_positive_questions.py` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | 0 / 0 | TODO | Not audited in this phase. |
| 27 | `tools/restore_drip_recent_false_positives.py` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | 0 / 0 | TODO | Not audited in this phase. |
| 27 | `tools/restore_drip_review_false_positives.py` | `tgcloud/lib/miniapp_files.js`, `tgcloud/lib/miniapp_payments.js` | 0 / 0 | TODO | Not audited in this phase. |
| 12 | `total_silence_announcement_ids.json` | `tgcloud/lib/yakeen_planner.js`, `tgcloud/lib/phase14_studios.js` | N/A | TODO | Not audited in this phase. |
| 19 | `voting_system.db` | `tgcloud/lib/phase13_studios.js`, `tgcloud/lib/settings_engagement.js` | N/A | TODO | Not audited in this phase. |
| 30 | `ypt_general_last_message.json` | `tgcloud.jsonc`, `docs/30-phase-parity-matrix.md` | N/A | TODO | Not audited in this phase. |

## Phase 1 boundaries and remaining work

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

## Phase 2 work in progress

Phase 2 remains TODO. This checkpoint contains verified partial changes, not a completed migration. The 17 original assignments plus the explicitly requested bot_access.py, premium_ui_engine_v102.py and settings_rbac_pro.py constitute 20 scoped files. AST inventory in docs/phase2-reference.json is not a substitute for completed behavioral audit.

Verified so far: source-derived help catalog/layouts (71 views), button classifier/emoji cases (163), quote formatter (66), Botaccess per-admin SQL persistence, role checks, three-tier lock helpers and group-memory queries. Phase 1 core regression suite passes. These checks do not establish complete router or studio parity.

Remaining: full menu_pro_studio.py wizard/poll/session port, menu_callbacks.py action and lock integration, source-accurate live menu telemetry, dripexp_ deep-link delivery, complete start animation/router integration tests, premium reaction preview dependency and the other mapped AI/roast/shayari/inline/render modules. No Phase 2 file has been marked DONE on partial evidence. No deployment or live migration has been run.

Confirmed timing boundary: app/handlers/start.py:25–27 configures 0.08–0.50-second animation delays; :143–219 implements the animation with asyncio sleeps. docs/tgcloud-sdk.md:619 specifies integer-second task delays. The draft start_animation_tick adapter preserves frame generation and final keyboard but uses one-second delays. Its timing is not 1:1 and its complete runtime behavior is not yet verified. Python filesystem JSON and SQLite persistence are being mapped to managed storage; Cloud Vault file-sync integration remains incomplete, not an MTProto limitation.

Checkpoint verification: 10 Phase 2 test groups (71 help views, 163 button cases, 66 quote cases), 8 Phase 1 regression groups, 14 JS syntax checks and git diff --check pass. No full studio, router or telemetry parity claim is made. Remaining work above is ordinary incomplete implementation, not a Serverless impossibility.

## Phase 2B checkpoint

Phase 2B is incomplete; Phase 2 remains open. This is not a DONE label for the three requested items.

- Launch persistence: `tgcloud/lib/menu_telemetry.js` ports menu_pro_studio.py:170–189 with exact pro_launches columns, 120/80-character truncation, Unix seconds, unlimited retained rows, newest-first reads and full count. Existing launch completion writes now include target_chat_id and created_by. No generic button tap counter was invented. Live snapshot/display parity remains outstanding.
- Lock integration: `tgcloud/lib/ui_clone_p1_settings.js` now checks three-tier toggle ownership for words/AI words/flood/links/QR and parent locks for their punishment/duration/limit changes before mutation. Other Settings families, pending message input and exact callback response parity remain TODO. Existing simplified panels are not claimed as completed ports.
- Start routing: `tgcloud/handlers/message.js` dispatches case-sensitive dripexp_ before lowercasing other payloads. `tgcloud/lib/drip_explanation.js` checks drip_poll_answers for the exact poll/user, silently ignores non-private delivery, serves only [DRIP_AI_V8] cached explanations, and uses Python's success/unavailable/error responses. Uncached AI generation in app/handlers/drip_explanation.py:130–208 remains Phase 11 downstream work; returning Python's unavailable response does not establish generation parity. Tracker entrypoint parity and comprehensive delegated-entrypoint tests remain TODO. YPT and tracker branches are preserved. Full studio workflows remain Phase 2C.

Verification: 12 Phase 2 groups (including 71 help views, 163 button cases and 66 quote cases), 8 Phase 1 groups, 9 Settings runtime groups, 5 changed/new runtime JS syntax checks, and git diff --check pass. No cloud deployment or live database migration. The documented whole-second animation timing boundary remains unchanged.

## Phase 2B-2 partial verification

Phase 2B is NOT closed. `menu_pro.js` now reads saved quizzes and active/scheduled runs from the native `quizzes`/`quiz_runs` tables through `menu_telemetry.js`, matching the status categories at menu_pro_studio.py:310–356 rather than counting All-Day Quiz configuration rows. The helper also exposes completed runs. This corrects data sources only; it does not establish verbatim display parity.

Verified: 13 Phase 2 groups (71 help views, 163 button cases, 66 quote cases retained), 8 Phase 1 groups, 9 Settings runtime groups, both modified JS syntax checks, and git diff --check. Broader Settings/message ownership guards, full live telemetry formatting, and delegated-entrypoint coverage remain TODO before Phase 2B closure. Phase 2C studio workflows were not started. No additional runtime boundary was claimed and no cloud deployment/live migration was performed.

## Phase 2B-3 gate enforcement checkpoint

Implemented before-mutation gates in `ui_clone_p1_settings.js` for Night/Class enable toggles, schedule/admin-exemption edits and custom prompts; Emergency Mute toggle/admin exemption; and Total Silence toggle. These use the existing source lock keys night_mode, class_mode, emergency_mute and total_silence and centralized denial messages. `deep_p1_settings_live.js` guards quiet-button edits and re-authorizes pending settings inputs; `phase4_studios.js` re-authorizes quiet-time text input before parsing or persistence. `settings_rbac.js` adds fresh-role pending-input authorization without callback alerts. Blocked pending inputs are consumed silently and cleared; handler business logic/UI was not rewritten.

Verification: 14 Phase 2 groups (71 help views, 163 button and 66 quote cases retained), 8 Phase 1 groups, 11 Settings runtime groups, 4 modified runtime JS syntax checks, git diff --check. Tests cover Owner bypass, lower-role locked-parent rejection, permission revocation, silent pending-input denial and member callback rejection. Callback body formatting is outside this checkpoint.

Broader Settings/message lock gate wiring remains TODO, not DONE: exhaustive advanced settings block/detail keys (advanced_group_settings.py:2546 onward), Chatty AI ownership gates, other delegated command consumers, and source-by-source pending-input parity still need completion. This checkpoint therefore does not close Phase 2B-3. No telemetry/deep-link/studio changes, main changes, deploy or live migration were performed.

## Phase 2B-3b partial gate checkpoint (ELISHA-SERVERLESS)

Reference: read-only origin/python-ref. Writable branch: main in ELISHA-SERVERLESS, starting a7f1a03. Advanced generic toggles and permission mutations now call enforceToggleLock with source adv:KEY ownership keys, title labels and reverse polarity; denied Advanced access uses NO_ACCESS_ALERT. Chatty text, personality and jump-in toggles call the corresponding chatty:ACTION lock before mutation. Inner business logic was retained.

Verification: 14 Phase 2 groups, 8 Phase 1 groups, 12 Settings runtime groups (including newly added Advanced/Chatty member no-mutation tests), both modified JS syntax checks and git diff --check passed. Existing source-derived 71 help/163 button/66 quote cases retained.

Overall lock-gate wiring remains TODO: Advanced block-detail callback family (block:CODE), complete delegated Group AI controls and remaining pending-command/input audit are incomplete. No claim of 100% closure. Downstream body parity remains in Phase 3+ rows. No telemetry, start-link or studio edits; no deploy or live migration. python-ref was not modified.

## Phase 2B-3c gate checkpoint

`advanced_block_gate.js` applies the source block-detail authorization matrix to bview/btog/bpen/bex/brm/brogue before downstream dispatch. Titles were extracted from origin/python-ref advanced_group_settings.py:_ADV_BLOCK_ITEMS, with block:CODE ownership keys and the shared NO_ACCESS_ALERT. View checks roles without requiring lock ownership; toggles enforce ownership; penalty/exemption/removal/rogue-mode edits enforce parent locks. This layer does not implement missing downstream block UI/body behavior. Advanced pending inputs now use fresh-role canApplySettingsInput rather than a cached role check.

Verification: 15 Phase 2 groups, 8 Phase 1 groups, 12 Settings runtime groups, three runtime JS syntax checks and git diff --check pass. Added gate tests exercise Owner/admin/member and locked-parent behavior. Overall gate wiring remains TODO because exhaustive delegated-control/input coverage has not been established; no fake DONE label. No telemetry, start-link or studio edits. python-ref unchanged; no deployment/live migration.

## Phase 2B-3d live delegate inventory and Group UI gate fix

`docs/live-gate-delegates.md`, reproducibly generated by `scripts/inventory_live_gate_delegates.py`, indexes 81 awaited handle*/tryConsume* call sites from the two root routers with module and line locations. It deliberately includes non-Settings calls. This is exhaustive for that syntactic call pattern only, not an exhaustive semantic audit of callback prefixes, commands, indirect calls or pending states; rows remain TODO.

Confirmed and repaired gate mismatch in `ui_clone_p4_help_ui.js`: Group UI callbacks now require Owner+private chat and deny with exact `Owner-only control` alert (origin/python-ref app/handlers/group_ui_studio.py:1459–1461); its pending consumer silently ignores non-Owner/non-private input (source :1617–1619). Downstream UI/business logic unchanged.

Verification: 15 Phase 2 groups, 8 Phase 1 groups, 13 Settings runtime groups, one modified runtime JS syntax check and git diff --check pass. New test checks Group UI callback denial and silent pending-input rejection. Broader Settings/message lock-gate wiring remains TODO: inventory classification and remaining source-by-source delegate/input review are not complete. No fake DONE closure. python-ref untouched; no telemetry/deep-link/studio work, deploy or live migration.

## Phase 2 main menu display verification

Main `/menu` text rendering now uses `menu_display.js`, directly compared with Python menu_pro_studio.py:416–445 for Owner/member and morning/afternoon/evening snapshots. It restores Saved Quizzes, taps, AI Keys, Userbot, uptime and next-quiz wording verbatim without locale-invented number grouping. Snapshot fixes: only approved groups are counted (no fallback to every group); Scholars uses the start registry; Groq keys are deduplicated across the three source environment keys. Promo clicks are read best-effort from the source-named clicks table; missing storage retains Python's zero fallback and requires downstream promo data migration. Uptime is the current isolate module lifetime, not a claim about persistent worker uptime.

Verification run once after coding: six Python-rendered menu display cases, six Python uptime cases, 15 Phase 2 groups, 8 Phase 1 groups, 13 Settings runtime groups, two JS syntax checks and git diff --check all pass. No new delegate inventory or Phase 3–30 audit was performed.

Phase 2 remains incomplete because Menu Pro Studio interactive wizard/templates/parser/AI-generation/batch-launch/session behavior still contains simplified paths. These are Phase 2 deliverables and are not reclassified as a runtime boundary. Phase 3–30 delegates remain assigned to their respective phases; whole-second animation and uncached Drip→Phase 11 boundaries remain documented. No phase-wide DONE claim is made. No deploy/live migration; python-ref untouched.

## Menu Pro Studio poll paste port

Ported `parse_poll_or_quiz_batch` (menu_pro_studio.py:539–641) to `menu_poll_parser.js` and replaced the existing pipe-only paste parser with it. Supports source numbered/blank-line batches, labeled/unlabeled options, answers, explanations, invalid-answer fallback, Unicode codepoint truncation and the 25-poll cap. Paste input now retains pending state after invalid input with Python's exact retry text, derives the source title and applies the 30-second quiz default. Existing Studio screen/callback bodies remain otherwise unchanged.

Verification run once after coding: six source-derived parser fixtures; six menu-display and six uptime cases; 15 Phase 2 groups; 8 Phase 1 groups; 13 Settings runtime groups; two modified/new JS syntax checks; git diff --check, all passed. No completed helpers or main-menu rendering were edited.

Phase 2 remains TODO because templates/preview/destination/full batch-session and callback/layout parity is not implemented. These remain in-scope Studio work, not a fabricated runtime boundary or downstream deferral. No phase-wide COMPLETE/DONE claim is made. Existing documented animation/Drip/downstream boundaries are unchanged; no deployment or live migration; python-ref untouched.


## Phase 2 core closure — DONE

Current authoritative scope follows the user's core-only Phase 2 clarification: /start, /help, /menu, Botaccess, shared RBAC/UI core and Menu Pro Studio. Ten core rows are DONE. The previous filename-based allocation also put Group AI, roast/shayari, the monolithic delegated Settings module and OS image rendering in Phase 2; those ten rows have been explicitly reassigned to Phases 3, 9, 19 and 24 and remain TODO. This is a scope correction, not a claim that those downstream bodies were migrated. Every original file remains indexed once (728 total; zero unmapped). Earlier checkpoint TODO sections are historical.

Menu Pro Studio now has a dedicated runtime module, replacing the removed ui_clone_p3_menu.js implementation. Implemented: all four source quick templates and auto-generation; source AI/Poll cards, preview truncation and buttons; all source preset/privacy/multiple/pin controls and toasts; twenty-minute topic/paste wizards with retry/cancel/expiry; approved-group and own-DM destinations; Groq key/model fallback with source prompts and validation; queued multi-poll sending without the old five-question/ten-send caps; SQLite session/score persistence, stop flags, progress, pinning, retry handling, launch logging, poll answers and final leaderboards. Source guide/directory/history/guard/intel panels and newquiz handoff helper exports are ported. The source has neither template CRUD/storage nor preview pagination/channel/topic-selection menus: its templates are four fixed constants, previews show the first five/six items, and destinations are approved groups plus DM. No invented CRUD or selection UI was added.

Downstream handoffs: Promo/Scholars → Phase 18 (the Scholars callback now opens its DM studio, rather than Promo); Owner Cockpit → Phase 21; classic newquiz creator/handoff helpers → Phase 8; Settings/menu_callbacks bodies → Phase 3 onward; animated-reaction preview → Phase 7; tracker deep-link target → Phase 14; uncached Drip generation → Phase 11. These body contracts remain open in their phases. Menu command/start/help/RBAC code was not re-audited in this Studio implementation pass.

Documented runtime adaptations: welcome animation uses whole-second task delays; Studio's 2.5-second announcement pause becomes 3 seconds. Batch gaps use one-second continuations so stop flags are checked before further sends. Task execution is at-most-once and queue/storage failures remain operational limits; no claim of exactly-once Telegram delivery is made. The isolated Python process/version and local main/promo SQLite file sizes have no Serverless equivalent: health fields honestly identify Python as not running and storage as managed SQLite. Groq keys are supplied through GROQ_API_KEYS, GROQ_API_KEY or GROQ_KEY; local .env file parsing and urllib's per-call OS timeout are replaced by SDK configuration/fetch and platform request limits. No Python version or DB-file size is fabricated.

Verification: one consolidated Studio test file with eight workflow groups, including four direct Python card/layout oracles; source-derived parser (6), main-menu rendering (6) and uptime (6) fixtures; existing Phase 2 (15 groups; 71 help views, 163 button cases, 66 quote cases retained), Phase 1 (8 groups) and Settings (13 groups) suites pass. SDK mock missing desc was corrected before the Studio suite passed; focused tests were rerun after subsequent fixes. Syntax checks and git diff --check passed. Network behavior is mocked; no live Telegram test, deployment or live schema migration was run. python-ref remains read-only.

Studio draft storage also uses SQLite (including legacy KV read fallback) to avoid the 64-KB KV ceiling on valid 25-poll Unicode batches. Persistence failures propagate instead of reporting a saved draft. An over-64-KB round-trip is included in the consolidated tests.

## Phase 3 Group AI state/callback integration checkpoint

Phase 3 remains TODO (21 assigned files). Implemented a SQLite-backed equivalent of group_ai_settings.py with the source JSON defaults/seed, legacy boolean normalization, personality priority/exclusivity, independent jump-in switches, master-text activation and atomic per-group patches. Chatty panels and callback toasts now read this state; the new panel is sent before the old one is deleted. /aion, /aioff and /aistatus use the source Owner-only/group-only gate and exact reply text. Natural Group AI and jump-in consumers read the same persisted modes instead of unrelated legacy settings. No live migration/deployment was run.

Verification run once after coding: 3 consolidated Phase 3 state/persistence groups, 8 Phase 1 groups, 15 Phase 2 groups, 8 Studio groups, 13 Settings runtime groups; syntax checks for all 5 modified/new runtime JS files and git diff --check pass. Tests exercise defaults/legacy normalization, durable SQLite writes, style exclusivity, independent flags, master-off preservation and invalid-mode errors. These checks do not establish complete Phase 3 panel/switcher/notification parity.

Still open: the remaining Settings main menu/switcher/pagination, exact group-toggle notifications, Advanced Settings bodies/inputs, Group UI catalogs/customizer, native modes/store, live action/warning/welcome/leave utilities, alert settings and their corresponding data files. No Phase 3 file is relabeled DONE on this partial implementation. python-ref and completed Phase 2 helper modules were not modified; the Phase 3 consumers reuse their lock helpers.

## Phase 3 picker/native-settings integration checkpoint

Phase 3 is still TODO. The live Settings picker now uses the shared live-role filter for every stored group, sorts through that helper and no longer truncates at 20 groups or clips titles; Python's menu_settings picker is unpaginated. Native mode flags now use a managed native_mode_settings table with the source defaults, boolean parsing, strings and IST timestamps. Native toggle callbacks persist through that store and use the source key: ON/OFF toast; legacy Whisper/History buttons retain their existing separate storage until their downstream implementation is ported. The inline update handler respects inline_mode OFF with the source silent return. setlive toggles now enforce setlive:FIELD ownership; live pending inputs require private chat; rules/notes posts escape stored text.

Verification after coding: 5 Phase 3 integration groups, 8 Phase 1 groups, 15 Phase 2 groups, 8 Studio groups, 13 Settings runtime groups, all 6 modified/new runtime JS syntax checks and git diff --check passed. A final legacy-toggle compatibility adjustment was syntax checked. Tests cover native defaults, durable values/timestamps, 25-group permission filtering and existing Group AI semantics. No claim that these tests cover all remaining Phase 3 flows.

Still open: complete main hub/subpanel layouts and switcher context/state handling, exact notification policies across all toggles, full Group UI/customizer save/reset/preview/media/catalog flows, native threads/guest/Secretary/managed-bot/shield handlers and runtime integration beyond inline_mode, and remaining settings_live_actions inputs/alert settings. These remain unfinished Phase 3 work, not invented Serverless boundaries. python-ref untouched. No deployment or live database migration occurred.


## Phase 3 Secretary, Bot-to-Bot and greeting-customizer implementation

Phase 3 remains **TODO**, not CLOSED. This implementation preserves the interrupted work and extends it; passing scoped tests is not evidence that all 21 Phase 3 rows have full parity.

Implemented targets: `tgcloud/lib/native_controls.js`, `native_bot_firewall.js`, `native_modes_settings.js`, `settings_customizer.js`, `settings_customizer_prompts.js`, `deep_p1_settings_live.js`, `settings_ui.js`, `schema.js`, and the message/callback/business/managed-bot update handlers. Secretary connections/deletion logs, Bot-to-Bot whitelist/counters, managed-bot records and greeting-customizer documents persist in managed SQLite. Legacy greeting KV data is read until first SQL save. Pending owner inputs use durable KV. Native callbacks support inline-message edits as well as ordinary message edits. The existing manual-approval and Owner Dossier handlers were not modified.

Source-covered behavior: Secretary away/deletion-alert controls and text input (native_modes_pro.py:1182–1262, 1404–1509, 1650–1676); Bot-to-Bot whitelist, duplicate suppression, human turn reset, turn-limit/cooldown and concise AI-provider handoff (1263–1403); managed-bot token/list/rotate/delete/update bodies (1079–1181, 1413–1447), and the source native hub layout. The provider adapter now accepts the source Bot-to-Bot system prompt. Managed-bot methods use the SDK's unwrapped Bot API results; Telegram account/capability availability is required, not simulated.

Greeting cards and customizers now have source layouts/prompts, SQL persistence, rich Telegram entities (including premium emoji/quotes), all advertised media types, multi-row URL/popup/alert buttons, saved-content views, previews and topic selection. The welcome/leave status and delete-last actions use the existing ownership-lock resolver, and blocked private input stays silent. Group notifications are not invented: source welcome_action/leave_action and customizer toggles (settings_live_actions.py:775–801, 1024–1036, 1227–1274) acknowledge privately and redraw their card without broadcasting to the group. Explicit announcements retain their source escaped group message and private confirmation. Emergency/Total Silence notification bodies stay assigned to Phase 5. Leave-media input supports the source-advertised media prompt; Python's media consumer itself only handles welcome_media (1660–1703), so this is a repaired advertised workflow, not a claim that Python has a leave-media consumer.

Still incomplete, and not runtime-boundary excuses: full Advanced Settings and Group UI/catalog customizer bodies; remaining live utility/engagement/quiz-alert panels and source inputs; native private/sidebar thread registry and streaming bodies, guest-chat bodies, and complete native/inline body integration. Legacy greeting event lifecycle/auto-deletion and Easy Buttons live-card capture remain to be reconciled against their Phase 6/24 source contracts. Source native Guard handoffs stay subject to the strict manual-approval lock, with Phase 6 bodies separate. Whisper/history UI bodies remain downstream Phase 19. No unimplemented feature is relabeled DONE. Previously documented whole-second animation timing and Phase 11 uncached Drip boundaries are unchanged. No deployment or live migration was run; origin/python-ref was not changed.

Verification for this implementation: all 15 changed/new JavaScript/test modules passed `node --check`; Phase 3 15 groups, Phase 1 8 groups, Phase 2 15 groups (71 help views / 163 button cases / 66 quotes), Studio 8 groups, Settings runtime 13 groups, 6 poll-parser fixtures, 6 menu-display fixtures, 6 uptime fixtures, and the Phase 1 Python migration-conversion check passed. The initial Phase 3 attempt exposed a missing `insert()` method in its local SQLite test adapter; after implementing a real SQL-backed adapter, only that affected suite was rerun and all 15 groups passed. Existing regression suites ran once. These are local mocked/runtime and in-memory SQLite checks, not deployment or live Telegram validation. The obsolete Phase 1 file-index test still targets `origin/main` as Python and historical index statuses; it is outside the runtime regression group and was not used as a parity-completion claim.

## Phase 3 catalog and native Settings checkpoint

Phase 3 remains open. The private /UI editor loads the 291 entries from the reference v7 catalog. Search, category pagination, owner-only inputs, saved button layouts, and reset use the Serverless catalog and managed SQLite. The group welcome send path supplies the reference catalog ID explicitly, and the private /start route reads the saved private overrides. The Serverless adapter takes explicit catalog IDs because Python module and line-number stack frames are unavailable in the JavaScript isolate. Catalog entries without a mapped JavaScript send site cannot capture or replace live messages yet.

The Settings editor now routes engagement and broadcast switches through the existing role and ownership locks. Ordinary toggles update the private card without publishing a notification. Rules and notes use the reference prompts and persist in SQLite. The AutoQuiz alert timing panel saves start time, cadence, interval, and delete-on-start preferences for the active group. The quiz scheduler does not yet consume all of these preferences.

Native thread commands and the sidebar registry use managed SQLite. Guest mentions, inline MCQs, and inline AI generation use their dedicated handlers. Telegram Serverless isolates lack timers for the source's subsecond draft pacing. The current implementation sends draft updates in sequence. Full catalog send-site coverage, remaining Settings and AutoQuiz behavior, and full native inline parity still need implementation and verification.

Local verification passed for 14 JavaScript syntax checks, 23 Phase 3 groups, 8 Phase 1 groups, 15 Phase 2 groups, 8 Studio groups, 13 Settings runtime groups, 6 poll-parser fixtures, 6 menu-display fixtures, 6 uptime fixtures, 3 startup tests, and the Python migration-conversion check. The working diff passed the whitespace check before this checkpoint entry was added.

### Phase 3 checkpoint follow-up

The catalog now covers the Group AI command and panel paths, welcome media, the group All-Day Quiz announcement, and both AutoQuiz and scheduled quiz alerts. The alert scheduler reads the saved IST start time, cadence and custom interval, and delete-on-start setting. It records alert sends for deduplication and replaces previous alerts. Native inline now offers the reference morning series, handles whisper aliases and multi-target cards, and enforces recipient checks before atomically consuming a burn whisper.

Full parity is still open. The catalog still has unmapped sends. The scheduled alert implementation does not reproduce the reference AI motivation, live-edit behavior following settings changes, or full cross-topic alert cleanup. Native inline channel ownership verification does not use the reference verified channel-link store. Inline chat history still depends on the existing Serverless DM inbox renderer and remains owner-only even when the legacy control permits public access. Those are implementation gaps, not Telegram Serverless platform boundaries.

All 13 touched JavaScript files passed syntax checking. The full regression pass passed Phase 1, Phase 2, Studio, Settings, fixture, startup, and migration checks and the whitespace check. The first Phase 3 run exposed a non-atomic comparison-and-swap mock. After correcting the mock, the targeted Phase 3 rerun passed all 26 groups.

## Phase 3/30 DONE

This closes the Phase 3-owned catalog, alert Settings, and native inline work. The earlier checkpoint entries record the state at those commits. Individual source rows that also cover downstream handlers retain their own audit status.

- **Catalog.** Phase 1 group reaction commands, the Phase 2 group-only Bot Access refusal, and the Phase 3 Group AI paths carry explicit catalog IDs. The other two Bot Access catalog candidates execute only in private chat and remain outside group overrides. Welcome and quiz send adapters use the same SQLite catalog. The later-phase rows list their catalog IDs and retain responsibility for their own send paths. The v7 snapshot also contains 10 sticker entries for a source file absent from the pinned Python tree. Phase 7 owns that catalog reconciliation and the root reaction-panel failure candidate.
- **Alert Settings.** Saved group settings refresh the target topic's alert in place. The scheduler records alerts per topic and removes alerts across topics at quiz start when configured. Managed tasks have minute-granularity cron scheduling, and the isolate has no Python in-process timers. Settings-triggered edits run in the request. The shared alert engine's provider-driven motivation remains in Phase 8. The full quiz job lifecycle remains in Phase 11.
- **Native inline.** Channel recipients authorize through durable verified links or the live Bot API, including the linked-chat creator fallback. Phase 19 owns the user-facing link and challenge commands and migration of populated link data. Phase 30 owns the separate group history archive, its ingestion and migration. Until connected, inline history reports that the archive is unavailable. Shared inline cards do not read the private inbox. The existing owner-only private history view stays available.

Verification passed for 8 JavaScript syntax checks, 30 Phase 3 groups, 8 Phase 1 groups, 15 Phase 2 groups, 8 Studio groups, 13 Settings runtime groups, 6 poll-parser fixtures, 6 menu-display fixtures, 6 uptime fixtures, 3 startup checks and 1 migration-conversion check. The full pass ran once. A targeted Phase 3 rerun passed after its new live-edit assertion was corrected to expect the persisted catalog override. The whitespace check passed. No deploy or live database migration was run.

## Phase 4/30 DONE

The nine runtime modules were ported from read-only `origin/python-ref` at `86e6aea`. SQLite stores group anti-spam controls, flood events and locks, warning strikes, ban-word data, scoped link rules, and bio-link alerts and cooldowns. The migration converter maps the source SQLite records and applicable link and bio JSON sidecars. The message and callback handlers route moderation commands, guards, action buttons and Settings into those modules.

- Telegram profile bios and username lookups beyond Bot API visibility use the existing MTProto worker. The isolate uses saved users and Bot API data where available. AI review and context checks use the Serverless provider configuration.
- The isolate has no Pillow or zbar native bindings. QR enforcement scans supported JPEG and PNG files and Telegram-provided thumbnails using JavaScript finder-pattern detection. Image formats requiring a native decoder depend on Telegram supplying a supported thumbnail.
- The one-time boot ban-list audit uses the existing Serverless minute scheduler and a durable completion marker. SQLite replaces the Python process caches and local JSON persistence. Cloud Vault backup and synchronization are assigned to Phase 23.
- The current reference registers Smart Moderation alert callbacks with automatic AI detection and auto-delete dispatch disabled. The port preserves that registration.

Verification passed for 23 JavaScript syntax checks, 12 Phase 4 workflow groups, 8 Phase 1 groups, 15 Phase 2 groups (71 help views, 163 button cases, 66 quotes), 30 Phase 3 groups, 8 Studio groups, 13 Settings runtime groups, 6 poll-parser fixtures, 6 menu-display fixtures, 6 uptime fixtures, 3 startup checks and 1 migration-conversion check. The first Phase 4 run found an earlier callback handler consuming Smart Moderation actions. A targeted rerun passed after correcting dispatch order. Verification used local SQLite and mocked Telegram calls.

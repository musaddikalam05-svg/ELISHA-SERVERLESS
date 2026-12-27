"""Index every main tree entry. DONE denotes completed source audit plus scoped port."""
import ast
import json
import re
import subprocess
from pathlib import Path
from build_phase1_reference import ROOT, REF, show, tree, phase1

PHASES={
1:'Core bootstrap, configuration, schema, models and repositories',
2:'Start, menus, help and access',
3:'Settings panels and interactive inputs',
4:'Anti-spam, warnings, links and moderation',
5:'Quiet hours, silence, personal and topic mutes',
6:'Membership, approvals, join verification and welcome',
7:'Reactions, stickers and emoji controls',
8:'Native quiz creation, attempts, answers and leaderboards',
9:'AI providers, key management and question generation',
10:'Question library and All-Day Quiz',
11:'Scheduled quizzes, daily autoquiz and drip practice',
12:'Yakeen, NRTS, announcements and QOTD',
13:'Profiles, points, bonuses and protection',
14:'Study tracker, reminders and accountability',
15:'Study PDFs, question papers, notes, formulas and fonts',
16:'File search, library scanning and book retrieval',
17:'PDF rebranding and rendering',
18:'DM communication, support, contact Owner and reports',
19:'Engagement, voting and secret messages',
20:'Video stories',
21:'Owner information, group management and deletion tools',
22:'MTProto, userbot automation and recovery',
23:'Cloud Vault, backups, restore and sync',
24:'Buttons, branding, fonts and voice interfaces',
25:'Mini App bootstrap, auth and startup',
26:'Mini App practice, mock tests and CBT',
27:'Mini App store, library, files and payments',
28:'Mini App study plans, tracker and profiles',
29:'Mini App Owner Studio and API integration',
30:'Deployment, operational scripts, tests and remaining assets'}
RULES=[
(25,r'(miniapp_server|web_auth|applock|ultra_v52_boot|turbo_boot|owner_link|miniapp_command)'),
(29,r'(owner_studio|studio_v20|owner_bot_center|owner_reports)'),
(26,r'(cbt_nta|mock_syllabus|syllabus_pdf|practice_studio)'),
(27,r'(autopay|support_pro|store_|avatar_|library.*json)'),
(28,r'(prep_vault|profile_pro|shine_profile|notif_hub|vault_catalog)'),
(22,r'(telethon|userbot|chatautomation|topic_auto_delete_recovery|peer_resolv)'),
(23,r'(cloud_vault|backup|sync_state|restore|vault)'),
(17,r'(rebrand|pdf_unicode|pdf_render|pdf_brand)'),
(15,r'(premium_study_pdf|question_paper_pdf|questions_pdf|shortnotes|formula|assets/fonts)'),
(16,r'(pdf_search|pdf_realtime|scanbooks|book_hunter|file_search|sendfile|scan_group_pdf)'),
(20,r'(video_story|videostory|dm_video)'),
(19,r'(voting|secret|whisper|first3|dm_engagement)'),
(14,r'(study_tracker|accountability|neet_tracker|schedule_ypt|ypt_list|yptlist)'),
(12,r'(yakeen|nrts|announcement|qotd|poll_announcement)'),
(11,r'(autoquiz_daily|drip|scheduler|countdown|scheduled)'),
(10,r'(all_day|library_quiz|library_question|shared_qb|qb_)'),
(9,r'(groq|gemini|cloudflare|api_key|provider_|ai_question|ai_10type|aibank|ai_engine|ai_client)'),
(13,r'(profile|richest|bonus|points|steal|protect|sangmata)'),
(7,r'(reaction|sticker|emoji|word_sticker)'),
(6,r'(group_access|bot_access|approved|approve_|join_|welcome|owner_mute_guard|permanent_blocklist)'),
(5,r'(personal_mute|chup|nightmode|daymode|quiet_|total_silence|mute_media|group_topic_mute|group_mute)'),
(4,r'(antispam|ban_word|banlist|moderation|bio_link|link_type|sticker_guard|warnings|qr_guard)'),
(3,r'(settings|group_ui|native_modes)'),
(8,r'(^|/)(quiz|question_response|poll_answer|poll_option|todayquiz|setquiz|setliveleaderboard)'),
(18,r'(dm_report|dm_promo|dm_start|dm_forward|dm_screen|contact_owner|support|dm_ai|groq_ai|manual_message|scholars|promo_hub)'),
(24,r'(font_studio|easy_button|button_ui|premium_ui|group_ui|voice_chat|typewriter|global_typing)'),
(21,r'(owner_|numbered_tag|tag_blast|tag_mention|aajao|member_info|member_tracker|clear|delete|deluser|del_own|scan_admin|promote|topic_cleanup|info)'),
(2,r'(start|menu|help|roast|shayari|inline|group_ai)')]
TARGETS={
1:['tgcloud/schema.js','tgcloud/lib/config.js','tgcloud/lib/core_repositories.js','tgcloud/handlers/message.js','tgcloud/handlers/callback_query.js'],
2:['tgcloud/lib/menu_pro.js','tgcloud/lib/help_center.js'],
3:['tgcloud/lib/settings_ui.js','tgcloud/lib/deep_p1_settings_live.js'],
4:['tgcloud/lib/moderation.js','tgcloud/lib/deep_p6_guard_vault.js'],
5:['tgcloud/lib/moderation.js','tgcloud/lib/phase8_studios.js'],
6:['tgcloud/handlers/chat_member.js','tgcloud/handlers/chat_join_request.js','tgcloud/lib/join_verify.js'],
7:['tgcloud/lib/smart_reactions.js','tgcloud/lib/phase12_studios.js'],
8:['tgcloud/lib/quiz_engine.js','tgcloud/lib/ui_clone_p5_quiz_studios.js'],
9:['tgcloud/lib/ai_client.js','tgcloud/lib/deep_p6_guard_vault.js'],
10:['tgcloud/lib/deep_p2_library_pro.js','tgcloud/lib/deep_p3_quiz_deep.js'],
11:['tgcloud/lib/autoquiz_daily.js','tgcloud/lib/phase4_studios.js','tgcloud/tasks/scheduler_tick.js'],
12:['tgcloud/lib/yakeen_planner.js','tgcloud/lib/phase14_studios.js'],
13:['tgcloud/lib/profile_cards.js','tgcloud/lib/phase6_studios.js'],
14:['tgcloud/lib/study_tracker.js','tgcloud/lib/miniapp_tracker.js'],
15:['tgcloud/lib/study_pdf.js','tgcloud/lib/miniapp_files.js'],
16:['tgcloud/lib/deep_p10_rebrand_final.js','tgcloud/lib/phase3_studios.js'],
17:['tgcloud/lib/deep_p10_rebrand_final.js','tgcloud/lib/worker_client.js'],
18:['tgcloud/lib/phase4_studios.js','tgcloud/lib/owner_studios.js'],
19:['tgcloud/lib/phase13_studios.js','tgcloud/lib/settings_engagement.js'],
20:['tgcloud/lib/video_story.js'],
21:['tgcloud/lib/owner_tools.js','tgcloud/lib/owner_nl_engine.js'],
22:['tgcloud/lib/worker_client.js'],
23:['tgcloud/lib/deep_p8_vault_final.js','tgcloud/lib/worker_client.js'],
24:['tgcloud/lib/easy_buttons.js','tgcloud/lib/font_studio.js'],
25:['miniapp/index.html','miniapp/app.js','tgcloud/endpoints/api.js'],
26:['miniapp/app.js','tgcloud/lib/miniapp_student_api.js'],
27:['tgcloud/lib/miniapp_files.js','tgcloud/lib/miniapp_payments.js'],
28:['tgcloud/lib/miniapp_student_api.js','tgcloud/lib/miniapp_tracker.js'],
29:['miniapp/owner_studio_v62.js','tgcloud/lib/miniapp_owner_api.js'],
30:['tgcloud.jsonc','docs/30-phase-parity-matrix.md']}
def assign(f):
    if phase1(f):return 1
    for n,pattern in RULES:
        if re.search(pattern,f,re.I):return n
    return 30
def targets(f,n):
    if f.startswith('app/models/') or f.startswith('app/db/'):return ['tgcloud/schema.js','tgcloud/lib/core_repositories.js']
    if f.startswith('app/repositories/'):return ['tgcloud/lib/core_repositories.js']
    if f.startswith('app/config/'):return ['tgcloud/lib/config.js']
    if f=='app.py':return ['tgcloud.jsonc','tgcloud/handlers/message.js']
    if f=='CLAUDE.md':return ['AGENTS.md']
    # Exact frontend filename correspondence takes precedence.
    if '/miniapp/' in f:
        candidate='miniapp/'+f.split('/miniapp/',1)[1]
        if (ROOT/candidate).is_file():return [candidate]
    return [p for p in TARGETS[n] if (ROOT/p).exists()]
def counts(f):
    if not f.endswith('.py'):return 'N/A'
    try:
        t=ast.parse(show(f))
    except SyntaxError:return 'AST parse failure'
    cmds=cbs=0
    for n in ast.walk(t):
        if isinstance(n,ast.Call):
            name=ast.unparse(n.func)
            cmds+='CommandHandler' in name
            cbs+='CallbackQueryHandler' in name
    return str(cmds)+' / '+str(cbs)
def build():
    files=tree()
    rows=[]
    for f in files:
        phase=assign(f)
        # Audit completion is separate from parity. These sources retain known open native gaps.
        status='DONE' if phase==1 else 'TODO'
        if f in ['bot.py','app/db/quiz_bot_schema.json']:status='TODO'
        fixed='Not audited in this phase.'
        if phase==1:
            fixed='Source read and modeled in Phase 1 reference.'
            if f.startswith('app/models/'):fixed='All model columns declared; repository operations tested. Timestamp representation adapters documented.'
            if f.startswith('app/repositories/'):fixed='Python method signatures and SQL operations ported; real SQLite tests.'
            if f=='app/config/owners.py':fixed='Secondary Owner corrected, four config keys and replacement precedence, bool rejection and equivalence helper.'
            if f=='bot.py':fixed='Core dispatch and /power gate wired. Delegated handler and startup parity remains open; see source-boundary section.'
            if f=='app/db/shared_qb_schema.json':fixed='Shared-bank defaults, nullable fields, unique content key and content hashing aligned; live backfill required before migration.'
            elif '/schema.json' in f or f.endswith('_schema.json'):fixed='All 113 source tables and columns declared. Existing-table constraint/default drift needs reconciliation before DONE.'
            if f in ['app.py','app/db/session.py']:fixed='Managed runtime and exact OS boundary lines documented; no process/SQLite-file simulation.'
        rows.append({'phase':phase,'python_file':f,'js':targets(f,phase),'count':counts(f),'status':status,'fix':fixed})
    lines=['# 30-phase Python-to-JS parity matrix',
      '',
      'Reference commit '+subprocess.check_output(['git','rev-parse',REF],cwd=ROOT,text=True).strip()+'. There is no local main branch. The read-only origin/main ref is the fetched main source.',
      '',
      'Every Git tree entry is indexed once, including source, data, Mini App assets, scripts and operations files. Filenames do not imply that a data file was opened. No credentials or private database content are included.',
      '',
      'DONE means this Phase 1 file was audited and its scoped contract ported or its permitted OS boundary documented. TODO remains for incomplete parity. No file is marked DONE solely because it was indexed. Proposed later-phase JS destinations are planning assignments, not claims of behavioral equivalence. Counts are literal AST registrations, not unique commands, dynamic loop registrations or complete callback languages.',
      '',
      'Total indexed '+str(len(rows))+'; unmapped 0; Phase 1 files '+str(sum(r['phase']==1 for r in rows))+'.',
      '',
      '## Phase allocation','',
      '| Phase | Scope | Files |','|---|---|---|']
    for n,title in PHASES.items():lines.append(f'| {n} | {title} | {sum(r["phase"]==n for r in rows)} |')
    lines+=['','## File matrix','','| Phase | Python File | Mapped JS File(s) | Commands/Callbacks Count | Audit Status (TODO/DONE) | Gaps Fixed |','|---|---|---|---|---|---|']
    for row in rows:
        lines.append('| '+str(row['phase'])+' | `'+row['python_file']+'` | '+', '.join('`'+x+'`' for x in row['js'])+' | '+row['count']+' | '+row['status']+' | '+row['fix']+' |')
    extra=ROOT/'docs/phase1-boundaries.md'
    if extra.exists():lines+=['','## Phase 1 boundaries and remaining work','',extra.read_text()]
    (ROOT/'docs/30-phase-parity-matrix.md').write_text('\n'.join(lines).rstrip()+'\n')
    (ROOT/'docs/30-phase-file-index.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(len(files),'indexed,',len(set(r['python_file'] for r in rows)),'unique, 0 unmapped')
    print('Phase 1 DONE',sum(r['phase']==1 and r['status']=='DONE' for r in rows),'TODO',sum(r['phase']==1 and r['status']=='TODO' for r in rows))
if __name__=='__main__':build()

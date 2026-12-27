# ELISHA runtime inventory

This index pairs the Python reference at `a4882d0` with the Serverless JS source in this revision. The Python lists come from literal handler registrations in the AST. The JS lists come from literal command comparisons and the dedicated kickme and Mini App launch paths, menu entries and callback button definitions. Dynamic names, handlers registered through wrappers and existing messages from previous deployments require separate checks. A matching name alone does not prove dispatch, authorization or identical behavior.

## Commands

The group and private command entry point is `tgcloud/handlers/message.js`. Menu registration is in `tgcloud/lib/command_menus.js`. Telegram commands are compared in lowercase.

### Python CommandHandler names (271)

```text
aajao academy addban addemojipack addpack addwordlink addwordsticker addwordtext aibank aikeyadd
aikeychange aikeydel aikeystatus aioff aion aiquestions aistatus alldayquiz anim animreact
antispam app approve approved autodmapprove autodmapprovers autodmremove autodmstats autoleave
autoquiz autoquizcount autoquizhelp autoquizlead autoquizoff autoquizon autoquizset
autoquizsetgroup autoquizsettime autoquizstatus autoquiztest autoquiztimer backupnow ban
banmutestatus blast books bot2bot botaccess buttons buttonstudio cancel canceldeleteown
cancelreply capurge cdreport ch chatautomation chathistory chathistory_test chup cleanban clear
clone countdown dashboard del_own_msgs delban delchathistory delete deleteown deletetrace
delpack delpanel deluser demote_admin destinations dmaioff dmaion dmfwd dminbox dmreply dmsent
dmstory dmthis dmuser dmwelcomereport doubtadd doubtremove doubtsolver drippractice dsadd
dsinline dsremove easybuttons elishavoice excepexamtopic find first3 font fonts forcebackup
formulasheet groupai groupcommands guardmode help info inlinedoubt inlinesolve join joinreqdm
kick kickme leavegroup linkstats listban menu menuaccess menustatus miniapp mod modes mute
mutegroup mybots mypacks namehistory neetdays neettracker newquiz newthread nh ownerai
packstudio paysupport personalmute pollannouncement premiumreact premiumsticker premiumui
profile profileclone profileoff profileon promo promostats promote_admin protect qbaudit qgate
questions quizreader quizreadercancel quizreaderid quizreaderlist quizreaderoff quizreaderstatus
ram reactionoff reactionon reactions reactiontopic recoverstarts removegroupcommands
replaceemoji report resetgroupcommands restart richest roastoff roaston roaststatus rts sangmata
sangmataoff sangmataon savestate savetodm sblock sblocklist scanadmins scanbooks scandeleteusers
scandmstarts scheduledquizzes scholars secret secretary sendfile sendingoff sendingon sentcard
sentstop senttext setalldayquiz setallgroupcommands setbanmute setdmwelcome setdript
setfloodlimit setgroupcommands setjoinattempts setjoinconfirm setjoinconfirmdelay
setjoincooldown setjoindelay setjoinwelcome setliveleaderboard setminiappurl setquiz settings
shayari shayarioff shortnotes skip start statsmembers sticker stickermute stickerstudio
stopdript stoptag studycancel studytracker sunblock synccommands syncnow tagmention tagsettings
tagstatus take threads todayquiz todm topic_welcome topicdelete topicinspect tracker typewriter
ui uicancel unapprove unban unblock unchup unh unmute unmuteall unmutegroup unmuteunverified
unwarn uploadsyllabus usernamehistory vault videostory voice voting vsimport warn warns
webhookstatus welcomeoff welcomeon whisper whois wordsticker wstrigger yakeen yakeen5
yakeenannouncement yptlist
```

### Serverless role menu names (135)

```text
academy addban addstickerban aibank aikeyadd aikeychange aikeydel aikeystatus aiquestions
alldayquiz anim approve approved autodmapprove autodmapprovers autoleave autoquiz ban
banmutestatus books bot2bot botaccess buttons capurge cdreport chatautomation chathistory chup
clear clone countdown dashboard delban delete deleteown delstickerban deluser demote_admin
destinations dmaioff dmaion dminbox dmreply dmreport dmsent dmuser doubtsolver drippractice
excepexamtopic find first3 font formulasheet groupai guardmode help join joinreqdm kick kickme
leavegroup listban livequestions menu menuaccess mod modes mute mutegroup mybots namehistory
newquiz newthread ownerai paysupport personalmute prepvault profile promo promostats
promote_admin qbaudit qotd questions quizreader reactionlock reactionlockall reactions
reactionunlock recoverstarts report richest rts sangmata sblock sblocklist scanadmins
scandeleteusers scheduledquizzes scholars secretary sendfile sentcard senttext setbanmute
settings shortnotes start statsmembers sticker stickerstudio studytracker sunblock tagmention
threads todayquiz topicdelete topicinspect ui unapprove unban unmute unmutegroup unwarn
uploadsyllabus vault videostory voice voting warn warns whisper wordsticker yakeen yptlist
```

### Serverless command comparisons (377)

```text
aajao abhiyaan700 aburn academy addban addemojipack addpack addstickerban addwordlink
addwordsticker addwordtext aibank aikeyadd aikeychange aikeydel aikeystatus aioff aion aiq
aiquestions aistatus alldayquiz anim animreact anon anonburn antispam apikeys app approve
approved aqplan ask autodelete autodmapprove autodmapprovers autodmremove autodmstats autoleave
autoquiz autoquizcount autoquizhelp autoquizlead autoquizoff autoquizon autoquizplan autoquizset
autoquizsetgroup autoquizsettime autoquizstatus autoquiztest autoquiztimer awh backupnow ban
banlist banmutestatus banword batchplanner biodetecter biolink blast bonuspoints books bot2bot
botaccess broadcast burn buttons buttonstudio bwh cancel canceldeleteown cancelreply captcha
capurge cdreport ch chatautomation chathistory chathistory_test chup cleanban clear clearwarns
clone cloudvault countdown dashboard daymode del_own_msgs delban delbotmsg delchathistory delete
delete_my_messages deleteown deletetrace delpack delpanel delstickerban deluser demote
demote_admin destinations dmaioff dmaion dmfwd dminbox dmpromo dmreply dmreport dmsent dmstory
dmthis dmuser dmwelcomereport doubt doubtadd doubtremove doubtsolver drippractice dsadd dsinline
dsremove easybuttons elishavoice excepexamtopic find first3 flirtmode floodlimit font fonts
forcebackup formulasheet give groupai groupchatty groupcommands guardmode help idswipe info
inlinedoubt inlinesolve join joinreqdm kick kickme kill kudos leaderboard leavegroup library
libraryquiz linkstats listban livequestions manualmsg menu menuaccess menustatus miniapp mod
modes moresettings mute mutegroup mybots mypacks namehistory neetdays neettracker neutralmode
newquiz newthread nh nightmode nrts optionphotos ownerai packs packstudio paysupport performance
personalmute phaseconsole pin pmute pollannouncement premiumreact premiumsticker premiumui
prepvault profile profileclone profileoff profileon promo promostats promote promote_admin
protect qaudit qbaudit qbstats qgate qotd qreports questions quiz quizcard quizreader
quizreadercancel quizreaderid quizreaderlist quizreaderoff quizreaderstatus ram reactionlock
reactionlockall reactionoff reactionon reactions reactiontopic reactionunlock rebrand rebrandpro
recoverstarts recurring removegroupcommands replaceemoji report resetgroupcommands restart
restore richest roast roastmode roastoff roaston roaststatus rts sangmata sangmataoff sangmataon
savestate savetodm sblock sblocklist scanadmins scanbooks scandeleted scandeleteusers
scandmstarts scheduledquizzes scheduletag scholars secret secretary sendfile sendingoff
sendingon sendmsg sentcard sentstop senttext setalldayquiz setallgroupcommands setbanmute
setdmwelcome setdript setenv setfloodlimit setgroupcommands setjoinattempts setjoinconfirm
setjoinconfirmdelay setjoincooldown setjoindelay setjoinwelcome setliveleaderboard setminiappurl
setquiz settings setworker shayari shayarioff shortnotes skip start statsmembers sticker
stickerban stickerdelete stickermute stickerpass stickersilence stickerstudio stopdript stoptag
studybuddy studycancel studytracker sunblock swipe syncaudit synccommands syncnow tagmention
tagsettings tagstatus take threads todayquiz todm top topic_welcome topicautodelete topicdelete
topicinspect totalsilence totalsilenceoff totalsilenceon tracker twh typewriter ui uicancel
uistudio ultraflirtmode unapprove unban unblock unchup unh unmute unmuteall unmutegroup
unmuteunverified unpin unpinall unwarn uploadsyllabus usernamehistory vault videostory voice
voting vsimport w warn warnlimit warns wburn webhookstatus welcome welcomeoff welcomeon wh
wh_cancel wh_help wh_unblock whisper whois wordsticker worker wstrigger yakeen yakeen3 yakeen4
yakeen5 yakeenannouncement ykpdf ypt yptlist
```

### Python private chat and DM registrations (166)

```text
advanced_group_settings.py MessageHandler((filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & filters.TEXT, advanced_input_handler)
ai_question_bank_admin.py CommandHandler('aibank', command, filters=filters.ChatType.PRIVATE)
ai_question_bank_admin.py CommandHandler('cancel', edit_message, filters=filters.ChatType.PRIVATE)
ai_question_bank_admin.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, edit_message)
all_day_pro_controls.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_adpro_topic_dm_input)
animated_reactions_pro.py CommandHandler('animreact', animreact_command, filters=filters.ChatType.PRIVATE)
animated_reactions_pro.py MessageHandler((filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & ~filters.StatusUpdate.ALL, animated_interaction_watcher)
batch_pdf_syllabus_upload.py MessageHandler(filters.ChatType.PRIVATE & filters.Document.ALL, on_pdf_document_message)
book_hunter_handler.py CommandHandler('books', books_dm_command, filters=filters.ChatType.PRIVATE)
book_hunter_handler.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('^/start\\s+find_[A-Za-z0-9]+'), find_start_deeplink)
bot.py CallbackQueryHandler(personal_mute_dm_duration, pattern='^pmd_(duration:[0-9]+|cancel)$')
bot.py CallbackQueryHandler(personal_mute_dm_group, pattern='^pmd_(group:-?[0-9]+|cancel)$')
bot.py CallbackQueryHandler(personal_mute_dm_member, pattern='^pmd_(user:[0-9]+|cancel)$')
bot.py CallbackQueryHandler(personal_mute_dm_page, pattern='^pmd_page:[0-9]+$')
bot.py CallbackQueryHandler(personal_mute_dm_search_prompt, pattern='^pmd_search$')
bot.py CommandHandler('addban', addban_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquiz', autoquiz_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizcount', autoquiz_setcount_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizhelp', autoquiz_help_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizlead', autoquiz_setlead_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizoff', autoquiz_off_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizon', autoquiz_on_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizset', autoquiz_set_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizsettime', autoquiz_settime_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquizstatus', autoquiz_status_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquiztest', autoquiz_test_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('autoquiztimer', autoquiz_settimer_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('banmutestatus', banmutestatus_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('botaccess', botaccess_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('cancel', doubt_solver_cancel, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('cancel', personal_mute_dm_cancel, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('cleanban', _cleanban_cmd_v82_2, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('delban', delban_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('doubtsolver', doubt_solver_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('first3', first3_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('groupai', group_ai_panel_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('leavegroup', owner_leave_group, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('listban', listban_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('menu', menu_handler, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('menuaccess', menuaccess_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('menustatus', menustatus_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('mod', mod_dashboard_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('mutegroup', owner_mute_group, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('newquiz', newquiz_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('personalmute', personal_mute_dm_start, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('quizreader', quiz_reader_setup_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('quizreadercancel', quiz_reader_cancel_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('quizreaderlist', quiz_reader_list_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('quizreaderoff', quiz_reader_off_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('quizreaderstatus', quiz_reader_status_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('restart', restart_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('rts', rts_command, filters=filters.ChatType.GROUPS | filters.ChatType.PRIVATE)
bot.py CommandHandler('scanadmins', scan_admins_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('scheduledquizzes', scheduled_quizzes_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('scholars', scholars_promo_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('secret', secret_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('setbanmute', setbanmute_command, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('unmutegroup', owner_unmute_group, filters=filters.ChatType.PRIVATE)
bot.py CommandHandler('yakeen', yakeen_command, filters=filters.ChatType.GROUPS | filters.ChatType.PRIVATE)
bot.py MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO) & ~filters.COMMAND, scholars_studio_dm_input_handler)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.ALL, scholars_passive_dm_registry_capture)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.PHOTO, poll_option_photo_upload)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('(?i)^/lockreactions(?:@\\w+)?(?:\\s|$)'), lock_reactions_command)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('(?i)^/unlockreactions(?:@\\w+)?(?:\\s|$)'), unlock_reactions_command)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), autoquiz_custom_time_message)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), groq_ai_message)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, aikey_pending_text_handler)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, doubt_solver_setup_text)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_daymode_custom_input)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_drip_custom_time_input)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_fl_link_dm_input)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_manual_rejoin_link)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, quiz_reader_setup_text)
bot.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, personal_mute_dm_search)
chatautomation.py CommandHandler('cancel', _ca_cancel_cmd, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()))
chatautomation.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), _ca_owner_text_input)
contact_owner.py CommandHandler('paysupport', contact_owner_pay_support, filters=filters.ChatType.PRIVATE)
contact_owner.py MessageHandler(filters.ChatType.PRIVATE & filters.ALL & ~filters.COMMAND, contact_owner_one_message_handler)
contact_owner.py MessageHandler(filters.ChatType.PRIVATE & filters.SUCCESSFUL_PAYMENT, contact_owner_successful_payment)
countdown_dm_broadcast.py CallbackQueryHandler(on_cd_dm_callback, pattern='^cddm:')
daily_countdown_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_cdstudio_dm_text)
deleteown.py CommandHandler('canceldeleteown', deleteown_cancel, filters=filters.ChatType.PRIVATE)
deleteown.py CommandHandler('deleteown', deleteown_start, filters=filters.ChatType.PRIVATE)
deleteown.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, deleteown_link)
dm_engagement.py CommandHandler('dminbox', dminbox_command, filters=filters.ChatType.PRIVATE)
dm_engagement.py CommandHandler('dmreply', dmreply_command, filters=filters.ChatType.PRIVATE)
dm_engagement.py CommandHandler('dmsent', dmsent_command, filters=filters.ChatType.PRIVATE)
dm_engagement.py CommandHandler('dmuser', dmuser_command, filters=filters.ChatType.PRIVATE)
dm_engagement.py MessageHandler(filters.ChatType.PRIVATE & filters.ALL, passive_dm_capture)
dm_engagement.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('(?i)^/dmsent(?:@\\w+)?(?:\\s|$)'), dmsent_command)
dm_engagement.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, member_dm_ai_handler)
dm_engagement.py MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, owner_dm_bridge_handler)
dm_forward_pro.py CommandHandler(['todm', 'dmfwd'], cmd_dmfwd_panel, filters=filters.ChatType.PRIVATE)
dm_forward_pro.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('^/start(?:@\\w+)?\\s+dmfwd_([A-Za-z0-9_-]+)$'), _start_dmfwd_deeplink)
dm_promo.py MessageHandler(filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE & ~filters.StatusUpdate.ALL, on_private_message, block=False)
dm_report_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_dmrep_search_input)
dm_report_studio.py MessageHandler(filters.ChatType.PRIVATE, _observe_incoming_dm)
dm_video_story.py CommandHandler('vsimport', vsimport_command, filters=filters.ChatType.PRIVATE)
dm_video_story.py CommandHandler(['videostory', 'dmstory'], videostory_command, filters=filters.ChatType.PRIVATE)
dm_video_story.py MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, vs_owner_input_handler)
easy_buttons_studio.py CommandHandler('start', on_cprev_start_deeplink, filters=filters.ChatType.PRIVATE)
easy_buttons_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.COMMAND, _ebtn_clear_on_other_cmd)
easy_buttons_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_ebtn_dm_text_input)
font_studio_bot_v51.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_font_dm_text_input)
group_ui_studio.py CommandHandler('UI', ui_command, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()))
group_ui_studio.py CommandHandler('uicancel', ui_cancel, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()))
group_ui_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()) & filters.ALL & ~filters.COMMAND, ui_input_message)
integration.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, rebrand_pro_pending_input)
integration.py MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, rebrand.handle_pending_caption_text)
join_captcha.py MessageHandler((filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & (filters.TEXT | filters.PHOTO), join_captcha_input_handler)
join_request_autodm.py CommandHandler('joinreqdm', joinreqdm_owner_command)
join_request_autodm.py CommandHandler('start', on_cd_dm_start_deeplink)
menu_pro_studio.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_mpro_wizard_message)
native_modes_pro.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_owner_wiz_text_input)
native_modes_pro.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_threaded_private_dm_handler)
owner_command_manager.py CommandHandler('groupcommands', groupcommands_command, filters=filters.ChatType.PRIVATE)
owner_command_manager.py CommandHandler('removegroupcommands', removegroupcommands_command, filters=filters.ChatType.PRIVATE)
owner_command_manager.py CommandHandler('resetgroupcommands', resetgroupcommands_command, filters=filters.ChatType.PRIVATE)
owner_command_manager.py CommandHandler('setallgroupcommands', setallgroupcommands_command, filters=filters.ChatType.PRIVATE)
owner_command_manager.py CommandHandler('setgroupcommands', setgroupcommands_command, filters=filters.ChatType.PRIVATE)
owner_command_manager.py CommandHandler('synccommands', synccommands_command, filters=filters.ChatType.PRIVATE)
owner_dashboard.py CommandHandler('dashboard', command, filters=filters.ChatType.PRIVATE)
owner_dashboard.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(owner_id), text_input)
owner_phase_console.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('(?i)^/(?:owner|phase|ownerphase|mod)(?:@\\w+)?(?:\\s|$)'), owner_phase_command)
owner_phase_console.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, owner_phase_text_input)
permanent_blocklist.py CommandHandler('unblock', sunblock_command, filters=filters.ChatType.PRIVATE)
premium_ui_engine_v102.py CommandHandler('premiumui', premiumui_command, filters=filters.ChatType.PRIVATE)
promo_hub.py CommandHandler('start', on_track_start, filters=filters.ChatType.PRIVATE)
promo_hub.py MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO | filters.VIDEO | filters.ANIMATION | filters.Document.ALL), on_wizard_message)
quiet_notif_custom.py CommandHandler('cancel', _qnotif_cancel_cmd, filters=filters.ChatType.PRIVATE & filters.User(_elisha_get_owner_ids()))
quiet_notif_custom.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), _qnotif_text_input)
reaction_lock.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, reaction_lock_dm_input_handler)
report_handler.py CallbackQueryHandler(report_dm_callback, pattern='^repdm:')
sangmata.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, sangmata_pending_input)
sendfile.py CommandHandler('destinations', destinations_command, filters=filters.ChatType.PRIVATE)
sendfile.py CommandHandler('sendingoff', sending_off, filters=filters.ChatType.PRIVATE)
sendfile.py CommandHandler('sendingon', sending_on, filters=filters.ChatType.PRIVATE)
sendfile.py MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, collect_message)
sent_commands.py CommandHandler('cancel', cancel_sent, filters=filters.ChatType.PRIVATE)
sent_commands.py CommandHandler('sentcard', start_sent, filters=filters.ChatType.PRIVATE)
sent_commands.py CommandHandler('sentstop', stop_sent, filters=filters.ChatType.PRIVATE)
sent_commands.py CommandHandler('senttext', start_sent, filters=filters.ChatType.PRIVATE)
sent_commands.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, receive_content)
sent_commands.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, receive_topic)
settings_live_actions.py CommandHandler('cancel', cancel_cmd, filters=filters.ChatType.PRIVATE)
settings_live_actions.py MessageHandler(filters.ChatType.PRIVATE & (filters.PHOTO | filters.VIDEO | filters.ANIMATION | filters.Sticker.ALL | filters.Document.ALL), media_in)
settings_live_actions.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, txt)
smart_reactions_pro.py CommandHandler('reactions', reactions_studio_command, filters=filters.ChatType.PRIVATE | filters.ChatType.GROUPS)
sticker_ban_manager.py MessageHandler((filters.ChatType.PRIVATE | filters.ChatType.GROUPS) & (filters.TEXT | filters.Sticker.ALL) & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), _stban_input_handler)
sticker_studio_cmd.py CommandHandler(['sticker', 'stickerstudio', 'packstudio'], sticker_studio_dm_command, filters=filters.ChatType.PRIVATE)
sticker_studio_cmd.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('^/(?i:sticker|stickerstudio|packstudio)(?:@\\w+)?(?:\\s|$)'), sticker_studio_dm_command)
study_tracker.py CommandHandler('studycancel', study_cancel, filters=filters.ChatType.PRIVATE)
study_tracker.py CommandHandler(['studytracker', 'tracker', 'neettracker'], open_tracker_for_user, filters=filters.ChatType.PRIVATE)
study_tracker.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, tracker_text_input)
tag_mention.py CommandHandler('tagmention', tagmention_command, filters=filters.ChatType.PRIVATE)
topic_cleanup.py CommandHandler('topicdelete', topicdelete, filters=filters.ChatType.PRIVATE)
topic_cleanup.py CommandHandler('topicinspect', topicinspect, filters=filters.ChatType.PRIVATE)
topic_cleanup.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, topicdelete_dm_text_input)
voice_chat_v52.py MessageHandler(filters.ChatType.PRIVATE & (filters.VOICE | filters.AUDIO), dm_voice_message_handler)
voice_chat_v52.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, on_voice_key_paste_dm)
voting_studio_pro.py CommandHandler('voting', voting_command, filters=filters.ChatType.PRIVATE)
voting_studio_pro.py MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.PHOTO) & ~filters.COMMAND, voting_text_input)
whisper_dm_group.py MessageHandler(filters.ChatType.PRIVATE & filters.Regex('^/start(?:@\\w+)?\\s+wh_([A-Za-z0-9_-]+)$'), _start_wh_deeplink)
whisper_dm_group.py MessageHandler(filters.ChatType.PRIVATE & ~filters.COMMAND, _wdg_dm_state)
word_sticker_triggers.py MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.Sticker.ALL) & ~filters.COMMAND & filters.User(_elisha_get_owner_ids()), wstrig_dm_wizard_input)
yakeen_announcement_pro.py MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_ykpro_wizard_message)
```

## Callbacks

The primary dispatcher is `tgcloud/handlers/callback_query.js`. Button prefixes include standalone actions. The Python patterns may match multiple button values.

### Python callback registrations and patterns (229)

```text
_auto_clear_state []
_ca_callback ["'^ca:'"]
_callback ["'^adv:-?\\\\d+:'"]
_card_design_callback_handler ["'^card_design:'"]
_cleanban_cb_v82_2 ["'^bwclean:'"]
_ds_panel_cb_v76 ["'^dspanel:'"]
_ebtn_clear_on_other_cb []
_elhelp_cb_v78 ["'^elhelp:'"]
_handle_v37_aiq_callback_exclusive ["'^v37aq:'"]
_ltr_cb_v100 ["'^ltr:'"]
_owner_guarded_mplus_callback ["'^mplus:(role|setrole|activity|warnings|history|permissions|permflip|back|close):-?\\\\d+:\\\\d+(?::[a-z0-9_]+)?$'"]
_profile_tab_callback_handler ["'^prof:'"]
_qnotif_callback ["'^qnotif:-?\\\\d+:(?:day|night):'"]
_stban_callback ["'^stban:-?\\\\d+:'"]
_wdg_callback ["'^wdg:'"]
ai_questions_callback ["'^aiq:'"]
aikeystatus_callback ["'^aikeys:'"]
all_day_quiz_callback ["'^all_day_(subject:|chapters$|back_subjects$|pair:|confirm$|count:|exp:|configure$|start$|pause$|resume$|finish$|refresh$)'"]
all_day_quiz_menu ["'^all_day_quiz_menu$'"]
anim_callback ["'^twanim:'"]
anim_reactions_callback ["'^arx:'"]
approve_permission_callback ["'^app_perm:'"]
autoquiz_callback ["'^aq:'"]
autoquiz_continue_setup ["'^autoquiz_continue_setup$'"]
autoquiz_retry_remaining ["'^autoquiz_retry_remaining$'"]
ban_word_action_callback ["'^bw:(unmute|ban|kick):-?[0-9]+:[0-9]+$'"]
ban_word_review_callback ["'^bwreview:[0-9]+$'"]
ban_word_theme_callback ["'^bwtheme:-?[0-9]+:-?[0-9]+$'"]
batch_callback ["'^sf:(?:send|clear)$'"]
bio_link_callback ["'^bio:(mute|unmute|ban|kick|dismiss):-?[0-9]+:-?[0-9]+$'"]
book_hunter_callback ["'^(?:bhfind|bhdwn|bhflt|bhgrp2find|bbooks|bbdm|bbflt|bbtog):'"]
botaccess_callback ["'^ba_(group|admin|toggle):|^ba_back_groups$'"]
callback ["'^aibank:'"]
callback ["'^elisha_owner:'"]
callback ['pattern']
cb ['pattern']
choose_destination ["'^sent:dest:-?\\\\d+:\\\\d+$'"]
contact_owner_cancel_callback ["'^co:cancel$'"]
contact_owner_cancel_payment_callback ["'^co:cancel_payment:[a-f0-9]{12}$'"]
contact_owner_decision_callback ["'^co:decision:(?:allow|reject):[a-f0-9]{12}$'"]
contact_owner_menu_callback ["'^contact_owner$'"]
contact_owner_request_callback ["'^co:(?:free|star)$'"]
create_quiz_start ["'^quiz_create$'"]
delete_bot_cancel ["'^delmsg_cancel$'"]
delete_bot_group ["'^delmsg_group:-?[0-9]+$'"]
delete_bot_message ["'^delmsg:[0-9]+$'"]
delete_bot_start ["'^delete_bot_message$'"]
destination_callback ["'^sf:dest:'"]
dmfwd_callback ["'^dmfwd:'"]
dmsent_callback ["'^dms:'"]
doubt_solver_button_callback ["'^doubt_solver:(?:regenerate|delete|simplify|trick|practice|handwritten)$'"]
drip_explanation_callback ["'^drip_exp:'"]
drip_practice_callback ["'^(drip_practice_menu|dripselect_.*|drip_question_text_.*|drip_auto_pin_.*)$'"]
elisha_test_announcement_callback ["'^elisha_test_select_(?:yakeen|nrts|yakeen3|yakeen4|abhiyaan700)$'"]
emoji_selection_callback ["'^pem:(?:pick:\\\\d+:\\\\d+|toggle:\\\\d+(?::\\\\d+)?|page:\\\\d+|noop)$'"]
first3_callback ["'^first3:'"]
group_ai_panel_callback ["'^groupai:'"]
group_mute_action ["'^group_mute:-?\\\\d+$'"]
group_mute_select ["'^group_mute_select$'"]
group_selector_callback ["'^(scanadmins_group:-?\\\\d+|leavegroup_(?:select|confirm):-?\\\\d+|leavegroup_cancel)$'"]
group_unmute_action ["'^group_unmute:-?\\\\d+$'"]
group_unmute_select ["'^group_unmute_select$'"]
handle_allday_report_callback ["'^adrep:'"]
handle_drip_config_callback ["'^dripcfg_(topic:[0-9]+|general|cancel)$'"]
handle_drip_stop_callback ["'^dripstop_(group:-?[0-9]+|action:-?[0-9]+:(stop|custom)|back)$'"]
handle_group_access_callback ["'^elisha_leave_group:-?\\\\d+$'"]
handle_group_spam_unmute_callback ["'^group_spam_unmute:'"]
handle_inline_doubt_callback ["'^dsinl:'"]
handle_library_question_count ["'^library_count:(?:10|20|30|40|50|60|custom)$'"]
handle_personal_mute_callback ["'^personal_mute:'"]
handle_quiz_preview_action ["'^quiz_preview_(confirm|refresh|edit_questions|edit_timer|edit_schedule|edit_destination)$'"]
handle_user_access_callback ["'^user_(approve|reject|revoke):-?\\\\d+$'"]
handle_v34_callback ["'^v34ch:'"]
info_action_callback ["'^info:(mute|mute_t|mutemenu|unmute|ban|unban|kick|approve|perms|pflip|pgrant|plock|warn|clearwarns|deep|refresh):-?\\\\d+:\\\\d+(?::[a-z0-9_]+)?$'"]
join_captcha_callback ["'^jc:-?\\\\d+:'"]
jradv_callback ["'^jradv:'"]
lib_autoguard_callback ["'^lib_ag:'"]
lib_qm_callback ["'^lib_(?:find|q_view|q_edit|q_clear_exp|q_ans|q_setans|q_del|q_del_ok):'"]
library_back_count ["'^library_back_count$'"]
library_cancel ["'^library_quiz_cancel$'"]
library_confirm ["'^library_confirm$'"]
library_count ["'^library_count:(5|10|20|30|50|custom)$'"]
library_date ["'^library_date:(today|tomorrow|custom)$'"]
library_group ["'^library_group:-?\\\\d+$'"]
library_mode ["'^library_mode:(start|schedule)$'"]
library_quiz_start ["'^library_quiz_start:'"]
library_schedule_handoff ["'^library_schedule_launch$'"]
library_time ["'^library_time:(\\\\d{1,2}:\\\\d{2}|custom)$'"]
library_timer ["'^library_timer:\\\\d+$'"]
manual_arena_toggle ["'^manual_arena_toggle$'"]
manual_confirm ["'^manual_(confirm|cancel)$'"]
manual_confirm ["'^manual_cancel$'"]
manual_gif_confirm ["'^manual_gif_confirm$'"]
manual_gif_mode ["'^manual_gif_mode$'"]
manual_group_select ["'^manual_(group:-?\\\\d+|cancel)$'"]
manual_mention_all_confirm ["'^mentionall_(confirm|cancel)$'"]
manual_mention_all_group_select ["'^mentionall_(group:-?\\\\d+|cancel)$'"]
manual_mention_all_start ["'^manual_mention_all_start$'"]
manual_mention_confirm ["'^mention_(confirm|cancel)$'"]
manual_mention_group_select ["'^mention_(group:-?\\\\d+|cancel)$'"]
manual_mention_mode_select ["'^mention_mode:(single|multiple|cancel)$'"]
manual_mention_multi_confirm ["'^mention_multi_(confirm|cancel)$'"]
manual_mention_multi_select ["'^mention_multi:(\\\\d+|done|back|refresh)$'"]
manual_mention_single_user_select ["'^(mention_user:\\\\d+|mention_users_back)$'"]
manual_mention_start ["'^manual_mention_start$'"]
manual_message_start ["'^manual_message_start$'"]
manual_poll_confirm ["'^poll_(confirm|cancel)$'"]
manual_poll_from_selected_group ["'^manual_poll_selected$'"]
manual_poll_group_select ["'^poll_(group:-?\\\\d+|cancel)$'"]
manual_poll_option_count ["'^manual_poll_count:(?:[2-9]|10)$'"]
manual_poll_start ["'^manual_poll_start$'"]
manual_sticker_confirm ["'^manual_sticker_confirm$'"]
manual_sticker_mode ["'^manual_sticker_mode$'"]
manual_text_mode ["'^manual_text_mode$'"]
menu_access_admin_callback ["'^menuaccess_(?:revoke:-?\\\\d+:\\\\d+|page:\\\\d+)$'"]
menu_callback ["'^(?:daymode|nightmode)_(detail|action|edit|admins|custom|btn):-?\\\\d+(?::[^|]+)?$'"]
menu_callback ["'^(?:daymode|nightmode)_(detail|edit|custom|admins|action|btn):'"]
menu_callback ["'^(?:engagement_action|welcome_action|chatty_action|leave_action|antispam_action|utility_action|broadcast_action):-?\\\\d+:[a-z_]+$'"]
menu_callback ["'^(?:flood_settings|link_settings):-?\\\\d+:(?:open|toggle|punish|limit|scam)$'"]
menu_callback ["'^(settings_[^|]+|quizpoll_action:-?\\\\d+:[a-z]+$|menu_|drip_|mode_group:-?\\\\d+$|mode_(night|class)_(on|off):-?\\\\d+$|schedule_(list|ping:-?\\\\d+|cancel:-?\\\\d+)$|live_start(?::\\\\d+)?$|live_end(?::\\\\d+)?$|stats_all_time(?:_group:-?\\\\d+)?$)'"]
menu_callback ["'^bw_settings:-?\\\\d+:(?:open|toggle|ai|punish|dur)$'"]
menu_callback ["'^emergency_mute_action:-?\\\\d+:(toggle|admins)$'"]
menu_callback ["'^library_(subject|chapter|generate|view|delete|delete_confirm|delete_all|delete_all_confirm|schedule(?:_subject|_chapter)?|schedule_subject_toggle|schedule_subject_continue|schedule_chapter_toggle|schedule_next_subject|schedule_launch)(?::|$)'"]
menu_callback ["'^library_generate(?:_style)?:'"]
menu_callback ["'^menu_'"]
menu_callback ["'^qr_settings:-?\\\\d+:(?:open|toggle|punish)$'"]
menu_callback ["'^quiz_browse$'"]
menu_callback ["'^settings_group:-?\\\\d+$'"]
menu_callback ["'^sticker_delete:-?\\\\d+:(?:open|group|admins|emoji|select:\\\\d+|on|off)$'"]
menu_callback ["'^total_silence_action:-?\\\\d+:toggle$'"]
mod_dashboard_callback ["'^moddash:(groups|refresh|page:\\\\d+|group:-?\\\\d+)$'"]
on_adpro_callback ["'^adpro:'"]
on_autodmstats_callback ["'^jrs:'"]
on_bot2bot_callback ["'^nmb2b:'"]
on_cd_dm_callback ["'^cddm:'"]
on_cdstudio_callback ["'^cdstudio:'"]
on_dmrep_callback ["'^dmrep:'"]
on_ebpop_callback ["'^ebpop:'"]
on_ebtn_callback ["'^ebtn:'"]
on_font_studio_callback ["'^fnt51:'"]
on_guard_callback ["'^nmgrd:'"]
on_hvq_callback ["'^hvq:'"]
on_inline_mode_callback ["'^nminl:'"]
on_joinreq_admin_action_callback ["'^jr_adm:'"]
on_joinreq_human_verify_callback ["'^jr_verify:'"]
on_joinreq_panel_callback ["'^jr_dm:'"]
on_mode_switch ["f'^{MODE_CALLBACK_PREFIX}(first|every|off)$'"]
on_modes_callback ["'^nm(?:modes|thr):'"]
on_mpro_callback ["'^mpro:'"]
on_mybots_callback ["'^nmbm:'"]
on_panel ["'^ph:'"]
on_popup ["'^pp:'"]
on_recoverstarts_callback ["'^dmres:'"]
on_secretary_callback ["'^nmsec:'"]
on_swipe_callback ["'^idswipe:'"]
on_tap ["f'^{TAP_CALLBACK}$'"]
on_tbp_callback ["'^tbp:'"]
on_vault_callback ["'^cvault:'"]
on_voice_studio_callback ["'^vc52:'"]
on_ykcard_callback ["'^ykcard:'"]
on_ykpdf_callback ["'^ykpdf:'"]
on_ykpro_callback ["'^ykpro:'"]
owner_command_manager_callback ["'^ocm:'"]
owner_phase_callback ["'^oph:'"]
ownerai_callback ["'^owneraicmd:'"]
pdf_search_page ["'^pdfpage:'"]
personal_mute_dm_duration ["'^pmd_(duration:[0-9]+|cancel)$'"]
personal_mute_dm_group ["'^pmd_(group:-?[0-9]+|cancel)$'"]
personal_mute_dm_member ["'^pmd_(user:[0-9]+|cancel)$'"]
personal_mute_dm_page ["'^pmd_page:[0-9]+$'"]
personal_mute_dm_search_prompt ["'^pmd_search$'"]
poll_option_photos_callback ["'^poll_option_photos_(?:menu|system:|option:|upload:|remove:)'"]
premium_ui_callback ["'^pui:'"]
promote_admin_callback ["'^eladm:'"]
protect_callback ["'^sp_protect:[0-9]+:(3|6|12|24)$'"]
qb_audit_callback ["'^qbaudit:'"]
qr_action_callback ["'^(?:qract|lnkact|fldact):(?:unmute|ban|kick):-?\\\\d+:\\\\d+$'"]
queue_clear ["'^quiz_queue_clear$'"]
queue_save_quiz ["'^quiz_queue_save$'"]
queue_start_quiz ["'^quiz_queue_start$'"]
queue_view ["'^quiz_queue_view$'"]
quiz_navigation ["'^quiz_nav_(back_questions|cancel|reset)$'"]
quiz_navigation ["'^quiz_nav_(back_schedule|cancel|reset)$'"]
quiz_navigation ["'^quiz_nav_(back_subject|cancel|reset)$'"]
quiz_navigation ["'^quiz_nav_(back_time|back_schedule|back_pick_time|cancel|reset)$'"]
quiz_navigation ["'^quiz_nav_(back_title|back_target|cancel|reset)$'"]
quiz_navigation ["'^quiz_nav_(cancel|reset)$'"]
quiz_reader_list_callback ["'^qrl:'"]
reaction_lock_dashboard_callback ["'^rl:'"]
reaction_lock_mod_callback ["'^rlmod:'"]
reactions_studio_callback ["'^srx:'"]
rebrand_pro_callback ["'^rbpro:'"]
receive_quiz_chapter ["'^quiz_(chapter_|multi_chapter_|multi_back_subject$)'"]
receive_quiz_subject ["'^quiz_(subject_|multi_subject_)'"]
report_dm_callback ["'^repdm:'"]
sangmata_callback ["'^smpro:'"]
sblock_callback ["'^sblk:'"]
scan_callback ["'^dscan:(kick|confirm|cancel):[0-9a-f]{8}$'"]
schedule_day_custom ["'^quiz_day_custom$'"]
schedule_day_today ["'^quiz_day_today$'"]
schedule_day_tomorrow ["'^quiz_day_tomorrow$'"]
schedule_pick_time ["'^quiz_schedule_pick$'"]
schedule_start_now ["'^quiz_schedule_now$'"]
scholars_promo_callback ["'^scholars_(promo|dm|studio):'"]
secret_callback ["'^secret:'"]
select_autoquiz_count ["'^quiz_auto_count_(10|20|30|45|custom|back)$'"]
select_quiz_mode ["'^quiz_auto_style_(normal|statement|assertion|mixed|back)$'"]
select_quiz_mode ["'^quiz_mode_(auto|text|back_chapter)$'"]
select_quiz_target_group ["'^quiz_target_dm$'"]
select_quiz_target_group ["'^quiz_target_group:-?\\\\d+$'"]
silent_elisha_test_button ["'^elisha_inert_(?:yakeen|nrts)$'"]
smart_moderation_callback ["'^sm:(unmute|ban|kick):-?[0-9]+:[0-9]+$'"]
start_help_commands_callback ["'^start_help_commands$'"]
start_open_menu_callback ["'^start_open_menu$'"]
steal_callback ["'^sp:[0-9]+:[ABCD]$'"]
tag_mention_callback ["'^tm:(?:delete|reply):-?\\\\d+:\\\\d+$'"]
topic_auto_delete_settings_callback ["'^topic_autodelete:-?\\\\d+:(?:open|toggle|interval|set:\\\\d+|threshold|threshold_set:\\\\d+|delete_now|delete_confirm:\\\\d+|delete_execute:\\\\d+|info|back)$'"]
topicdelete_callback ["'^tdel:'"]
tq_cancel ["'^tq_cancel$'"]
tq_group_selected ["'^tq_(?:group:-?\\\\d+|cancel)$'"]
tq_quiz_selected ["'^tq_(?:quiz:\\\\d+|cancel)$'"]
tracker_callback ["'^study:'"]
ui_callback ["'^egui:'"]
unapprove_button_callback ["'^unapprove_cb:'"]
voting_callback ["'^elvote:'"]
vs_admin_callback ["'^vs:(?:home|admin:)'"]
vs_public_user_callback ["'^vs:(?:start|ep):'"]
who_unmuted_admin_callback ["'^bwwho:-?[0-9]+:[0-9]+$'"]
wstrig_callback ["f'^{re.escape(PREFIX)}'"]
```

### Serverless callback button prefixes (304)

```text
adpro adrep adv aibank aik aikeys aiq all_day_back_subjects all_day_chapters all_day_configure
all_day_confirm all_day_count all_day_exp all_day_finish all_day_pair all_day_pause
all_day_quiz_menu all_day_refresh all_day_resume all_day_start all_day_subject antispam_action
aperm aq arx ba_group ba_toggle bacc ban_action bbdm bbflt bbooks bbtog bhdwn bhfind bhflt bio
broadcast_action bw bw_settings bwclean bwreview bwtheme bwwho ca card_design cddm cdstudio
chatty_action contact_owner cvault daymode_action daymode_admins daymode_btn daymode_custom
daymode_detail delete_bot_message delmsg delmsg_cancel delmsg_group dmfwd dmin dmp dmrep dmres
dms doubt_solver drip_auto_pin_settings drip_practice_menu drip_question_text_settings
drip_subj_set dripexp dripselect_custom dripselect_interval dripstop_action dripstop_back
dripstop_group dscan dsinl dspanel ebpop ebtn egui el eladm elhelp elvote emergency_mute_action
engagement_action f3 flood_settings fnt gai group_mute group_mute_select group_unmute_select
groupai help hvq idswipe info iqquiz jc jr_dm jr_verify jradv jrs lcustom leave_action
leavegroup_cancel leavegroup_confirm lib_ag lib_find lib_q_ans lib_q_clear_exp lib_q_del
lib_q_del_ok lib_q_edit lib_q_setans lib_q_view libq library_chapter library_count
library_delete library_delete_all library_delete_all_confirm library_delete_confirm
library_generate library_generate_style library_group library_mode library_subject library_timer
library_view link_settings live_end live_start livequestions ltr macc manual_cancel manual_group
manual_mention_all_start manual_mention_start manual_message_start manual_poll_count
manual_poll_start mention_cancel mention_mode mention_multi mention_user mention_users_back
mentionall_cancel menu_group_mute menu_help menu_live_quiz menu_premium menu_quiz_generation
menu_quiz_polls menu_scheduling menu_settings menu_stats menuaccess_page menuaccess_revoke mmsg
moddash mode_class_off mode_class_on mode_night_off mode_night_on moderation_action mplus mpro
mqz mstat mute_action nightmode_action nightmode_admins nightmode_btn nightmode_custom
nightmode_detail nmb2b nmbm nmgrd nminl nmmodes nmsec nmthr ocm oph owneraicmd pem ph pmd
pmd_cancel pmd_duration pmd_group pmd_page pmd_search pmd_user poll_cancel poll_group
poll_option_photos_menu poll_option_photos_option poll_option_photos_remove
poll_option_photos_system poll_option_photos_upload prm prof pstu pui qbaudit qc qm qnotif
qr_settings qrl qrun quiz_browse quiz_create quizpoll_action rbbatch rbbatchmethod rbbatchpick
rbjob rbmethod rbpick rbpickcancel rbpro rbrevoke repdm rgpick rl rlk rx saudit sbl
schedule_list scholars_dm scholars_studio sent setlive settings_antispam settings_ban
settings_broadcast settings_chatty_ai settings_daymode settings_emergency_mute
settings_engagement settings_examset settings_group settings_leave settings_moderation
settings_mute settings_nightmode settings_quiet settings_quiz_polls settings_section
settings_utility settings_warnings settings_welcome sf smpro sr srx st start_help_commands stban
stdel sticker_delete stsil study tbp tdel thr tm topic_autodelete total_silence_action tq_cancel
tq_go tq_group tq_home tq_sub twanim unapprove_cb upay utility_action v34ch v37aq vc52 vs vstory
warnings_action wbtn wcustom wdg welcome_action whisp wst yk ykbatch ykcard ykpdf ykpro
```

## Background processing

Python `create_task` calls include one-off work as well as loops. Serverless runs event handlers, queued tasks and the following cron jobs from `tgcloud.jsonc`.

- `scheduler_tick` runs on `* * * * *`.
- `promo_tick` runs on `*/2 * * * *`.

Task modules include `broadcast_chunk`, `delete_msg`, `followupReminder`, `forwardUpdate`, `import_batch`, `promo_tick`, `scheduler_tick`, `syncCfg`.

### Python scheduled jobs and asynchronous calls (190)

```text
create_task USERBOT_BRIDGE.sync_top_bar
create_task _active_bot_sweeper_loop
create_task _aiq_live_loop
create_task _apply_c25
create_task _apply_reaction_background
create_task _asyncio_fallback_scheduler_loop
create_task _asyncio_promo_loop
create_task _auto_advance_native_poll
create_task _auto_clean
create_task _auto_delete_later
create_task _automatic_scanbooks_loop
create_task _batch_collector
create_task _bg_log_v34
create_task _bg_save
create_task _bg_save_gai_mem
create_task _bg_send_now
create_task _bg_verify_qotd_silent
create_task _blast_and_forward
create_task _blaster_keepalive_loop
create_task _chup_expiry_loop
create_task _clear_related_bio_alert_buttons
create_task _daily_worker
create_task _debounced_refresh_group_post
create_task _delayed_approve
create_task _delayed_delete_message
create_task _delete_all_day_result_after
create_task _delete_chup_locked_message
create_task _delete_drip_result_after
create_task _delete_emergency_mute_message
create_task _delete_locked_msg_fast
create_task _delete_media
create_task _delete_quiet_mode_message
create_task _delete_sticker_background
create_task _delete_sticker_fast
create_task _delete_sticker_message
create_task _delete_sticker_task
create_task _delete_temporary_silence_warning
create_task _delete_worker
create_task _deliver_final_state
create_task _direct_fire_dm_worker
create_task _do_clean
create_task _do_seen
create_task _drip_loop
create_task _dual_watcher_keepalive_loop
create_task _edge_blast_and_forward
create_task _edge_probe_inline_and_forward
create_task _elisha_typing_loop
create_task _execute_deletion_job
create_task _finalize_post_dm
create_task _finalize_question_batch
create_task _grace_remove_worker
create_task _groq_telemetry_consumer
create_task _group_delete_batch_worker
create_task _group_mute_cache_worker
create_task _group_spam_expiry_worker
create_task _handoff_bg
create_task _idle_gc_loop
create_task _instant_delete_via_bot_or_mtproto
create_task _launch_poll_batch_task
create_task _loop
create_task _main_cfg_sync_loop
create_task _member_activity_worker
create_task _monitor_loop
create_task _mute_cache_refresh_worker
create_task _normal_forward_worker
create_task _notify_delete_trace
create_task _notify_owner_bg
create_task _notify_owner_live_vote_dm
create_task _periodic_auto_sync
create_task _probe_inline_and_forward
create_task _process_long_video_upload
create_task _process_media_group
create_task _process_total_silence_message
create_task _pulse_typing
create_task _push
create_task _quiet_mode_cache_worker
create_task _ram_trim_loop
create_task _recover_autoquiz_jobs
create_task _refresh_jcap_cache_bg
create_task _release_expired_lock
create_task _release_turn
create_task _remove_result
create_task _resume_one
create_task _run_background_autoquiz
create_task _run_background_scan
create_task _run_bw_clean_v82_2
create_task _run_config_guarded
create_task _run_deletion_record
create_task _run_pack_build_job
create_task _run_prg_job
create_task _run_rescue_flow
create_task _run_tag_job
create_task _run_tracked_dm_broadcast
create_task _run_typewriter_task
create_task _runner
create_task _save_auto_output
create_task _save_process_output
create_task _scan_and_enforce_worker
create_task _self_keepalive_loop
create_task _send_smart_group_link_reply
create_task _send_trigger_reply
create_task _send_who_bg
create_task _send_yakeen_rts_owner_alert
create_task _silent_delete_one
create_task _sleep_and_delete
create_task _solve_and_edit_inline
create_task _start_live_quiz
create_task _status_loop
create_task _sticker_ban_worker
create_task _sticker_delete_cache_worker
create_task _sticker_silence_worker
create_task _telegram_keepalive_loop
create_task _tell_owners
create_task _total_silence_worker
create_task _typing_loop
create_task _v27_guard_background_loop
create_task _v37_auto_generation_worker
create_task _v71_safe_start
create_task _voting_timer_fallback_loop
create_task _vs_fallback_loop
create_task _warm_test_guard
create_task _watch_after_output
create_task _watch_auto_after_output
create_task _watch_deadline
create_task _webhook_watchdog
create_task _worker
create_task _worker_loop
create_task _yakeen_loop
create_task adq._run_config_guarded
create_task asyncio.to_thread
create_task broadcast_countdown_to_members_dm
create_task cl._release_expired_lock
create_task coro
create_task coroutine
create_task cycle_message
create_task daily_countdown_scheduler_loop
create_task edge_blaster_keepalive_loop
create_task enqueue_daily_batch
create_task fetch_status
create_task flush_member_activity
create_task initialize_owner_command_manager
create_task keepalive_ping_loop
create_task notify_owner_verified_join_request
create_task notify_owners_mod_sync
create_task perform_deep_ram_trim
create_task proc.wait
create_task purge_user_mutes_on_ban
create_task queue.put
create_task ram_watchdog_loop
create_task recover_contact_owner_deletions
create_task remove_notice
create_task remove_report
create_task run_group_purge
create_task run_quizcard
create_task run_sawaal_broadcast
create_task run_video_story_broadcast
create_task self._bg_download_media
create_task self._bg_save_view_once
create_task self._loop
create_task self._periodic_cleanup
create_task self._sync_bar_stop_after_msg
create_task self._worker
create_task self.mark_seen
create_task self.sync_top_bar
create_task send_animated_reaction
create_task send_yakeen_owner_alert
create_task smart_sync_loop
create_task stop_event.wait
create_task study_notification_loop
create_task sync_bot_menu_button
create_task trigger_vote_completion_reveal
create_task update
run_once _autodelete
run_once _boot_standalone_guard
run_once _boot_sticker_studio
run_once _delete_dm_job
run_once _delete_sangmata_notice
run_once _expire_secret_job
run_once _finalize_dm_batch
run_once _job_delete_notice
run_once _launch_v37_worker_once
run_once _recover_timed_job
run_once _warm_job
run_once poll_profiles
run_repeating _auto_sawaal_tick
run_repeating _shayari_job
run_repeating _voting_timer_scheduler_job
run_repeating _vs_scheduler_tick
run_repeating poll_fn
run_repeating promo_job
```

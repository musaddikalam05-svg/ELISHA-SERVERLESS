import { consumeAlertTimingInput } from '../lib/autoquiz_alert_settings.js';
import { consumeGroupUiInput, getPrivateStartUi, handleGroupUiCommand, sendCatalogMessage } from '../lib/group_ui.js';
import { handleThreadCommand, handleThreadMessage } from '../lib/native_threads.js';
import { handleGuestMention } from '../lib/native_guest.js';
import {handleNativeBotTraffic} from '../lib/native_bot_firewall.js';
import { handleNativeControlCommand, consumeNativeOwnerInput, clearNativeOwnerInput } from '../lib/native_controls.js';
import { getGroupAiModes, setGroupAiMode, groupAiPersonality } from '../lib/group_ai_settings.js';
import { deliverDripStartDeepLink } from '../lib/drip_explanation.js';
import { recordPrivateStart, sendStartWelcome, buildYptStartReply, notifyYptRegistration, notifyPrivateStart } from '../lib/start_ui.js';
import { botAccessCommand } from '../lib/bot_access.js';
import { isPowerEnabled, handlePowerCommand } from '../lib/power.js';
import { startStudyPdf } from '../lib/study_pdf.js';
import { db, kv, tasks } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq, and } from 'sdk/db';
import {
  users,
  groups,
  totalSilenceSettings,
  bioLinkSettings,
  memberStickerSettings,
  memberStickerUsers,
  bannedStickers,
  chupLocks,
  approvedMembers,
  bannedWords,
  wordTriggers,
  allDayQuizConfigs,
  topicAutoDeleteSettings,
  topicAutoDeleteMessages,
  dmContacts,
  groupWarnings,
  quietModeSettings,
  whispers,
} from '../schema.js';
import {
  CONFIG,
  PRIMARY_OWNER_ID,
  canManageGroupSettings,
  escapeHtml,
  getEnv,
  getGroupSetting,
  parseBoolSetting,
  isChatAdmin,
  isOwner,
  notifyOwnerDm,
  nowSec,
  safeRun,
  safeSlice,
  sendTempReply,
  setEnvMap,
  setGroupSetting,
} from '../lib/config.js';
import { askElishaAi } from '../lib/ai_client.js';
import {
  getQbSummary,
  pickRandomQuestion,
  renderLeaderboard,
  renderRichestBoard,
  sendQuestionPoll,
} from '../lib/quiz_engine.js';
import { handleGroupEngagement } from '../lib/settings_engagement.js';
import { addWarning, checkGroupMessageGuards } from '../lib/moderation.js';
import {
  clearEasyBtnWizard,
  buildMarkupFromButtons,
  getSlotOverride,
  renderEasyButtonsHub,
  tryConsumeEasyBtnInput,
} from '../lib/easy_buttons.js';
import { buildHelpHomeView } from '../lib/help_center.js';
import { clearFontTextWizard, renderFontStudioView, tryConsumeFontTextWizard } from '../lib/font_studio.js';
import { renderYakeenTestView } from '../lib/yakeen_planner.js';
import { handleAutoQuizCommand } from '../lib/autoquiz_daily.js';
import {
  renderSmartReactionsGlobalHub,
  renderStickerBanManager,
  renderStickerSilencePanel,
  renderStickerStudioLauncher,
  renderTopicStickerDeletePanel,
} from '../lib/phase12_studios.js';
import { renderPremiumUiStudio } from '../lib/premium_ui_v102.js';
import { clearStudioWizards, consumeStudioInput } from '../lib/menu_pro_studio.js';
import { clearUiCloneP4Wizards, renderGroupUiCustomizer, tryConsumeUiCloneP4Wizard } from '../lib/ui_clone_p4_help_ui.js';
import { clearUiCloneP5Wizards, renderExactAllDayControlCenter, renderExactDripPracticeMenu, renderExactV37EngineHome, tryConsumeUiCloneP5Wizard } from '../lib/ui_clone_p5_quiz_studios.js';
import { handleJoinSettingsCommand, startMemberCaptchas, getReactionLockCfg, renderExactAutoDeletionPanel, renderExactInfoCard, renderExactJoinCaptchaPanel, renderExactReactionLockPanel, renderExactStickerBanPro } from '../lib/ui_clone_p6_mod_panels.js';
import { clearUiCloneP7Wizards, renderExactCountdownStudio, renderExactDmEngineV41, renderExactDmReportStudio, renderExactPromoHubHome, renderExactScholarsStudioPro, renderExactVideoStoryStudioV99, tryConsumeUiCloneP7Wizard } from '../lib/ui_clone_p7_broadcast.js';
import { addDoubtSolverTargetSlot, clearUiCloneP8Wizards, renderExactBatchPlanner, renderExactDoubtSolverPanel, renderExactNativeModesHub10, renderExactStudyTrackerPro, renderExactYakeenAnnouncerHome, tryConsumeUiCloneP8Wizard } from '../lib/ui_clone_p8_planners.js';
import { clearUiCloneP9Wizards, renderExactAnimReactionsPanel, renderExactChatAutomationPro, renderExactOcmPicker, renderExactSangmataDashboard, renderExactSrxGlobalHub, renderExactVoiceStudioV59, renderExactWordStickerPro, tryConsumeUiCloneP9Wizard } from '../lib/ui_clone_p9_advanced.js';
import { renderSyncAuditCard } from '../lib/ui_clone_p10_audit.js';
import { shouldJumpIn, saveCustomMsgCfg, sendCustomGreeting, clearDeepP1Wizards, renderApprovedMembersListCard, renderBotAccessGroupPicker, renderMenuAccessList, tryConsumeDeepP1Wizard } from '../lib/deep_p1_settings_live.js';
import { clearDeepP2Wizards, renderAutoGuardHome, renderBrowseLibraryHome, renderLiveQuestionsDashboard, tryConsumeDeepP2Wizard } from '../lib/deep_p2_library_pro.js';
import { renderAutoQuizWeekPlanner, renderReportsInbox } from '../lib/deep_p3_quiz_deep.js';
import { clearDeepP4Wizards, renderDeleteBotGroupPicker, renderManualMessageHome, tryConsumeDeepP4Wizard } from '../lib/deep_p4_manual_del.js';
import { isAuthorizedJoinStatsOrApprover, renderAutoDmRaceStats, renderGuardApproversPanel, renderInviteLinkStats, renderJoinReqAutoDmPanel } from '../lib/deep_p5_joinreq_intel.js';
import { addJoinReqApprover, removeJoinReqApprover } from '../lib/owner_tools.js';
import { clearDeepP6Wizards, renderAiQuestionControlsPanel, renderApiKeysOverview, renderCleanBanReport, renderCloudVaultDashboard, tryConsumeDeepP6Wizard } from '../lib/deep_p6_guard_vault.js';
import { deliverDmForwardDeepLink, executeGroupToDmForward, maybeHandleNaturalDmForward, openBooksHub, renderChatHistoryTabs, renderDmForwardControlPanel, renderInlineDoubtControlPanel, runBookHunterFind, runInlineSolveCommand } from '../lib/deep_p7_books_fwd_inline.js';
import { addBot2BotWhitelist, clearDeepP8Wizards, handleDeleteTraceCommand, renderBot2BotPanel, renderChatHistoryV34, renderMyBotsPanel, renderSecretaryPanel, renderTypewriterPanel, renderWebhookStatusCard, tryConsumeDeepP8Wizard } from '../lib/deep_p8_native_typewriter.js';
import { clearDeepP9Wizards, renderDmPromoStudio, renderPmdGroupPicker, renderThemedProfileCard, tryConsumeDeepP9Wizard } from '../lib/deep_p9_profile_sched_pmd.js';
import { clearDeepP10Wizards, renderPollOptionPhotosMenu, renderRebrandProHome, renderYakeenPdfHub, tryConsumeDeepP10Wizard } from '../lib/deep_p10_rebrand_final.js';
import {
  handleWhisperDmGroupCommand,
  openWhisperInDm,
  registerYptUser,
  renderWordStickerStudio,
  renderYakeenAnnouncerProStudio,
  renderYptListText,
  shouldSendDedupedWelcome,
  tryAutoReplySameGroupLink,
} from '../lib/phase14_studios.js';
import {
  clearPhase13Wizards,
  getTagMentionEnabled,
  maybeHandleTagMention,
  recordTopicAutoDeleteMessage,
  renderTagBlastSettings,
  renderTodayQuizStudio,
  renderTopicAutoDeletePanel,
  renderTopicCleanupStudio,
  renderTopicInspectReport,
  renderVoiceStudioPanel,
  renderVotingHub,
  setTagMentionEnabled,
  setTagStopFlag,
  tryConsumePhase13Wizard,
} from '../lib/phase13_studios.js';
import {
  addDestination,
  armScholarsCreative,
  clearPhase11Wizards,
  handleShayariCommand,
  listDestinations,
  renderScholarsDmStudio,
  renderSendfileStudio,
  renderSentDestinationPicker,
  tryConsumePhase11Wizard,
} from '../lib/phase11_studios.js';
import {
  handleFriendlyRoast,
  handleInteractiveReport,
  maybeRunQuizReaderOnMessage,
  renderQuizCardStudio,
  renderQuizReaderStudio,
  renderSangmataHistory,
  startDeletedUsersScan,
} from '../lib/phase10_studios.js';
import {
  managePremiumPack,
  sendPackAwareAnswer,
  clearPhase9Wizards,
  openPromoteAdminCommand,
  renderPremiumPacksPanel,
  runQuickGroupPromoBlast,
  tryConsumePhase9Wizard,
} from '../lib/phase9_studios.js';
import {
  canReleaseChupLock,
  canReleasePersonalMute,
  clearPhase8Wizards,
  removePersonalMute,
  renderOwnerAiPanel,
  renderPersonalMuteStudio,
  savePersonalMute,
  tryConsumePersonalMuteWizard,
} from '../lib/phase8_studios.js';
import {
  handleSuccessfulStarsPayment,
  renderModDashboardGroups,
  renderNativeModesHub,
  syncBotMenuButton,
  tryHandleNumberedTagCommand,
} from '../lib/phase7_studios.js';
import {
  renderJoinCaptchaPanel,
  renderLibraryQuizBuilder,
  renderMemberInfoPlusPanel,
  startIdSwipePreview,
  trackGroupMemberThrottled,
  tryHandleMemberStickerPhrase,
} from '../lib/phase6_studios.js';
import {
  clearPhase4Wizards,
  executeDeleteOwnByLink,
  renderCountdownStudio,
  renderDmReportStudio,
  renderDmRescuerPanel,
  renderDripPracticeStudio,
  sendDoubtSolvedAnswer,
  startDeleteOwnWizard,
  tryConsumePhase4Wizard,
} from '../lib/phase4_studios.js';
import {
  renderAiBankBrowser,
  renderAiQuestionsV37Studio,
  renderDmEngagementStudio,
  renderOwnerPhaseConsole,
  renderQbAuditStudio,
  runAajaoTagBlast,
} from '../lib/phase1_studios.js';
import { rememberTrackerMember, sendLatestTrackerMembers } from '../lib/study_tracker.js';
import { getCustomGroupCommandsText, resetCustomGroupCommands, setCustomGroupCommands, syncAll4TierMenus } from '../lib/command_menus.js';
import { clearVideoStoryWizard, renderVideoStoryStudio, tryConsumeVideoStoryUpload } from '../lib/video_story.js';
import { maybeReactToGroupMessage, renderSmartReactionsPanel } from '../lib/smart_reactions.js';
import { launchFirst3Claim, renderInteractivePromoHub } from '../lib/group_extras.js';
import { getUserThreads, handlePhase5Command, isSilentlyBlocked, recordYptUser } from '../lib/owner_tools.js';
import { approveMemberWithDefaults, buildApprovePermsPanel, getRealReplyUser } from '../lib/approve_perms.js';
import { tryHandleOwnerNlAction } from '../lib/owner_nl_engine.js';
import {
  clearOwnerStudioWizards,
  renderAiKeyStudio,
  renderAllDayQuizStudio,
  renderBotAccessStudio,
  renderChatAutomationDeck,
  renderDmInboxInteractive,
  renderGroupAiStudio,
  renderReactionLockStudio,
  tryConsumeOwnerStudioWizard,
} from '../lib/owner_studios.js';
import {
  buildExactStartView,
  buildProMenuView,
  getApprovedMenuUsers,
  grantMenuAccess,
  hasMenuAccess,
  renderOwnerCockpitView,
  YPT_STUDY_LINK,
} from '../lib/menu_pro.js';
import {
  renderDmSettingsGroupPicker,
  clearAdvSettingsWizard,
  lookupCustomGroupCommand,
  renderExactGroupSettingsPanel,
  tryConsumeAdvSettingsWizard,
} from '../lib/settings_ui.js';
import {
  setWorkerConfig,
  workerPing,
  workerProfileClone,
  workerProfileRestore,
  workerResolveEntity,
  workerScanDeleted,
  workerDemoteBot,
  workerTopicDelete,
} from '../lib/worker_client.js';

const ROASTS = [
  'Itna confidence sirf bina NCERT padhe mock test dene walon mein hota hai 😭',
  'Tumhara WiFi nahi, tumhara concentration buffering par atka hua hai ⚡',
  'Revision kal se pakka — yeh line pichle 47 din se chal rahi hai 👀',
];
const SHAYARIS = [
  'Raat lambi sahi, par subah aayegi zaroor,\nMehnat chupchap karo, rank shor machayegi zaroor. ✨',
  'Kitabon ki khushboo aur chai ka saath,\nSapne wahi sach hote hain jinpe ho khud ka haath. 🌙',
];

async function upsertUserAndGroup(msg) {
  const u = msg.from;
  const ts = nowSec();
  if (u && u.id && !u.is_bot) {
    await safeRun(
      db.run(
        `INSERT INTO users (id, username, first_name, last_name, updated_at)
         VALUES (:id, :un, :fn, :ln, :ts)
         ON CONFLICT(id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name, last_name=excluded.last_name, updated_at=:ts`,
        { ':id': u.id, ':un': u.username || '', ':fn': u.first_name || '', ':ln': u.last_name || '', ':ts': ts }
      )
    );
    if (msg.chat?.type === 'private') {
      await safeRun(
        db
          .insert(dmContacts)
          .values({ userId: u.id, firstName: u.first_name || '', username: u.username || '', active: true, updatedAt: ts })
          .onConflictDoUpdate({
            target: dmContacts.userId,
            set: { firstName: u.first_name || '', username: u.username || '', active: true, updatedAt: ts },
          })
      );
    }
  }
  if (msg.chat && (msg.chat.type === 'group' || msg.chat.type === 'supergroup')) {
    await safeRun(
      db
        .insert(groups)
        .values({ id: msg.chat.id, title: msg.chat.title || `Group ${msg.chat.id}`, chatType: msg.chat.type, updatedAt: ts })
        .onConflictDoUpdate({
          target: groups.id,
          set: { title: msg.chat.title || `Group ${msg.chat.id}`, updatedAt: ts },
        })
    );
  }
}

export default async function (msg) {
  if (await handlePowerCommand(msg)) return;
  if (!await isPowerEnabled()) return;
  if (!msg || !msg.chat) return;
  if (await handleNativeBotTraffic(msg)) return;
  const chatId = msg.chat.id;
  const isPrivate = msg.chat.type === 'private';
  const threadId = msg.message_thread_id || 0;
  const userId = msg.from?.id || 0;
  const text = (msg.text || msg.caption || '').trim();

  if (isPrivate && await consumeGroupUiInput(msg)) return;
  if (isPrivate && await consumeAlertTimingInput(msg)) return;
  if (await consumeNativeOwnerInput(msg)) return;
  if (await handleNativeControlCommand(msg)) return;

  // A silenced member must still be able to leave. Never act for anonymous senders.
  if (/^\/kickme(?:@(\w+))?(?:\s|$)/i.test(text)) {
    const target = text.match(/^\/kickme@(\w+)/i)?.[1];
    if ((target && target.toLowerCase() !== CONFIG.botUsername.toLowerCase()) ||
        !msg.text || !['group', 'supergroup'].includes(msg.chat.type) ||
        !userId || msg.sender_chat || msg.from.is_bot || await isOwner(userId)) return;
    const who = { chat_id: chatId, user_id: userId };
    const member = await api.getChatMember(who).catch(() => null);
    if (member?.status !== 'member' && !(member?.status === 'restricted' && member.is_member)) return;
    // Bound the ban even if Telegram rejects the follow-up unban.
    if (await api.banChatMember({ ...who, until_date: nowSec() + 60 })) {
      await api.unbanChatMember({ ...who, only_if_banned: true });
    }
    return;
  }

  if (!isPrivate && await checkGroupMessageGuards(msg)) return;

  if (!isPrivate && await handleGuestMention(msg)) return;
  await upsertUserAndGroup(msg);

  // Record group/topic message if Topic Auto-Delete is ON (File #124)
  if (!isPrivate) await recordTopicAutoDeleteMessage(msg).catch(() => {});

  // Throttled Group Member Tracker (O(1) 10-min cache — from member_tracker.py)
  if (!isPrivate) await trackGroupMemberThrottled(msg).catch(() => {});

  // Leave message if enabled in /settings -> Leave Messages
  if (!isPrivate && msg.left_chat_member && !msg.left_chat_member.is_bot) {
    const lmOn = parseBoolSetting(await getGroupSetting(chatId, 'leave_messages', await getGroupSetting(chatId, 'leave_enabled', '0')), false);
    if (lmOn && !await sendCustomGreeting(msg, 'leave', [msg.left_chat_member])) {
      const rawL = (await getGroupSetting(chatId, 'leave_text', '👋 {name} left {group}.')) || '👋 {name} left {group}.';
      const lTxt = rawL.replaceAll('{name}', escapeHtml(msg.left_chat_member.first_name || 'Member')).replaceAll('{group}', escapeHtml(msg.chat.title || 'the group'));
      await sendTempReply(chatId, lTxt, { threadId, deleteAfterSec: 30 });
    }
  }

  // Welcome new members if enabled
  if (!isPrivate && Array.isArray(msg.new_chat_members) && msg.new_chat_members.length) {
    const g = await db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null);
    if (g && g.welcomeEnabled) {
      const freshMembers = [];
      for (const m of msg.new_chat_members) { if (!m.is_bot && (await shouldSendDedupedWelcome(chatId, m.id))) freshMembers.push(m); }
      const names = freshMembers.map((m) => escapeHtml(m.first_name || 'Friend')).join(', ');
      if (names && !await sendCustomGreeting(msg, 'welcome', freshMembers)) {
        const ov = await getSlotOverride(chatId, 'welcome_card');
        const wText = (ov?.customText || g.welcomeText || '✨ Welcome <b>{name}</b> to <b>{group}</b>!')
          .replaceAll('{name}', names)
          .replaceAll('{group}', escapeHtml(msg.chat.title || 'the group'));
        let btns = [];
        try { btns = JSON.parse(ov?.buttonsJson || '[]'); } catch { btns = []; }
        const sent = await sendCatalogMessage(api, 'group_5b65de22a85976bd', msg.chat, 'sendMessage', {
          chat_id: chatId, text: wText, parse_mode: 'HTML', disable_web_page_preview: true,
          ...(threadId ? { message_thread_id: threadId } : {}),
          reply_markup: buildMarkupFromButtons(btns, 'welcome_card', chatId),
        }).catch(() => null);
        if (sent?.message_id) await tasks.enqueue('delete_msg', { chatId, messageId: sent.message_id }, { delay: 45 }).catch(() => {});
      }
    }
    // Group Join Captcha if enabled
    await startMemberCaptchas(msg);
  }

  // Track topic auto-delete messages
  if (!isPrivate && msg.message_id) {
    const tad = await db
      .select()
      .from(topicAutoDeleteSettings)
      .where(and(eq(topicAutoDeleteSettings.chatId, chatId), eq(topicAutoDeleteSettings.threadId, threadId)))
      .get().catch(() => null);
    if (tad && tad.enabled) {
      await safeRun(
        db
          .insert(topicAutoDeleteMessages)
          .values({ chatId, threadId, messageId: msg.message_id, createdAt: nowSec() })
          .onConflictDoUpdate({
            target: [topicAutoDeleteMessages.chatId, topicAutoDeleteMessages.threadId, topicAutoDeleteMessages.messageId],
            set: { createdAt: nowSec() },
          })
      );
    }
  }

  // Group Guards
  if (!isPrivate) {
    if (await handleGroupEngagement(msg)) return;
  }

  // Consume Owner Send-Message / DM-Reply wizard (supports text, photo, video, sticker!)
  if (isPrivate && !text.startsWith('/')) {
    if (await tryConsumeOwnerStudioWizard(msg)) return;
  }

  // Passive Quiz Reader listener for watched forum topics (handles polls & MCQ texts)
  if (!isPrivate) await maybeRunQuizReaderOnMessage(msg).catch(() => {});

  // Consume Phase 3 Menu Pro Studio DM wizards (AI Topic & Poll Batch Paste)
  if (await tryConsumeUiCloneP5Wizard(msg)) return;
  if (await tryConsumeUiCloneP4Wizard(msg)) return;
  if (await consumeStudioInput(msg)) return;

  // Consume Phase 13 DM wizards (Tag Mention Reply & Inline Voting Campaign Create)
  if (await tryConsumePhase13Wizard(msg)) return;

  // Consume Deep Phase 10 wizards (PDF Rebrand Single/Batch, Yakeen PDF Upload, Poll Option Photo)
  if (await tryConsumeDeepP10Wizard(msg)) return;

  // Consume Deep Phase 4 wizards (Manual Group Post, Normal Poll, DM Mention/Tag-All)
  if (await tryConsumeDeepP4Wizard(msg)) return;

  // Consume Deep Phase 1 wizards (Welcome/Leave Text/Media/Buttons, Rules, Notes, Announce, Quiet Btn)
  if (await tryConsumeDeepP9Wizard(msg)) return;
  if (await tryConsumeDeepP8Wizard(msg)) return;
  if (await tryConsumeDeepP6Wizard(msg)) return;
  if (await tryConsumeDeepP2Wizard(msg)) return;
  if (await tryConsumeDeepP1Wizard(msg)) return;

  // Consume Phase 7 Broadcast/Studio DM wizards (Scholars Media/Caption/CTA, Promo Rename, DM Report Search)
  if (await tryConsumeUiCloneP9Wizard(msg)) return;
  if (await tryConsumeUiCloneP8Wizard(msg)) return;
  if (await tryConsumeUiCloneP7Wizard(msg)) return;

  // Consume Phase 11 DM wizards (`/sendingon` file queue & `/senttext`/`/sentcard`)
  if (await tryConsumePhase11Wizard(msg)) return;

  // Consume Phase 9 photo/text wizards (Poll Option Photos, Quiet Notif, Promo Create)
  if (await tryConsumePhase9Wizard(msg)) return;

  // Consume Owner DM Video Story reel upload (even when video has no caption!)
  if (isPrivate && (msg.video || msg.document)) {
    if (await tryConsumeVideoStoryUpload(msg)) return;
  }

  if (!text) return;

  // Smart Silent Blocklist Pro (blocks DM & direct commands/bot replies ONLY — never normal group messages!)
  if (userId && (isPrivate || text.startsWith('/') || /\belisha\b/i.test(text) || msg.reply_to_message?.from?.is_bot)) {
    if (await isSilentlyBlocked(userId)) return;
  }

  if (isPrivate && (await handleThreadCommand(msg) || await handleThreadMessage(msg))) return;

  // Owner-only `/tag1`..`/tag100` numbered mention repeater (from numbered_tag.py)
  if (text.startsWith('/tag') && (await tryHandleNumberedTagCommand(msg))) return;

  // Slash command check
  const cmdMatch = text.match(/^\/([a-zA-Z0-9_]+)(?:@(\w+))?(?:\s+([\s\S]*))?$/);
  if (cmdMatch) {
    if (cmdMatch[2] && cmdMatch[2].toLowerCase() !== CONFIG.botUsername.toLowerCase()) return;
    const cmd = cmdMatch[1].toLowerCase();
    const arg = (cmdMatch[3] || '').trim();
    if (await handleGroupUiCommand(msg, cmd)) return;
    const owner = await isOwner(userId);
    if (['give','livequestions'].includes(cmd) && !owner) return;
    if (await startStudyPdf(msg,cmd,arg)) return;
    const admin = isPrivate ? owner : await isChatAdmin(chatId, userId);

    // Anti-Hijack: ANY slash command other than /buttons clears Easy Buttons wizard!
    if (isPrivate && !['buttons', 'buttonstudio', 'easybuttons', 'ui'].includes(cmd)) {
      await clearEasyBtnWizard(userId);
    }

    if (!isPrivate && admin && ['setdmwelcome', 'setjoinattempts', 'setjoindelay', 'setjoinwelcome', 'unmuteunverified', 'dmwelcomereport'].includes(cmd)) {
      await handleJoinSettingsCommand(msg, cmd, arg);
      return;
    }
    if (!isPrivate && admin && ['setjoinconfirm', 'setjoinconfirmdelay', 'setjoincooldown'].includes(cmd)) {
      await sendTempReply(chatId, 'Join requests require manual approval. Automatic confirmation and retry scheduling are disabled.', { threadId });
      return;
    }
    if (cmd === 'cancel' || cmd === 'uicancel') {
      await clearNativeOwnerInput(userId);
      await clearEasyBtnWizard(userId);
      await clearVideoStoryWizard(userId);
      await clearOwnerStudioWizards(userId);
      await clearAdvSettingsWizard(userId);
      await clearPhase4Wizards(userId);
      await clearFontTextWizard(userId);
      await clearPhase8Wizards(userId);
      await clearPhase9Wizards(userId);
      await clearPhase11Wizards(userId);
      await clearPhase13Wizards(userId);
      await clearStudioWizards(userId);
      await clearUiCloneP4Wizards(userId);
      await clearUiCloneP5Wizards(userId);
      await clearUiCloneP7Wizards(userId);
      await clearUiCloneP8Wizards(userId);
      await clearUiCloneP9Wizards(userId);
      await clearDeepP1Wizards(userId);
      await clearDeepP2Wizards(userId);
      await clearDeepP4Wizards(userId);
      await clearDeepP6Wizards(userId);
      await clearDeepP8Wizards(userId);
      await clearDeepP9Wizards(userId);
      await clearDeepP10Wizards(userId);
      await api.sendMessage({ chat_id: chatId, text: '✅ Active wizard cancelled.' });
      return;
    }

    // ── EXACT /start (Private DM only — 100% same as app/handlers/start.py + data/elisha_start_ui.json!) ──
    const launch = cmd;
    if (['miniapp', 'academy', 'app', 'qotd', 'prepvault'].includes(launch)) {
      const miniUrl = (await getEnv('MINIAPP_URL', '')).trim();
      if (!/^https:\/\//i.test(miniUrl)) {
        await sendTempReply(chatId, owner ? '⚠️ Set <code>/setminiappurl https://...</code> first.' : '⚠️ Academy is unavailable. Please contact the owner.', { threadId });
        return;
      }
      const section = ['qotd', 'prepvault'].includes(launch) ? launch : '';
      const title = section === 'qotd' ? 'Question of the Day' : section ? 'Prep Vault' : 'Academy Pro';
      const [base, ...hash] = miniUrl.split('#');
      const url = section ? base + (base.includes('?') ? '&' : '?') + 'section=' + section + (hash.length ? '#' + hash.join('#') : '') : miniUrl;
      // Telegram accepts inline web_app buttons in private chats only.
      const action = isPrivate ? { web_app: { url } } : { url: `https://t.me/${CONFIG.botUsername}?start=${launch}` };
      await api.sendMessage({
        chat_id: chatId,
        text: `🎓 <b>ELISHA Academy Pro · ${title}</b>`,
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
        reply_markup: { inline_keyboard: [[{ text: `🚀 Open ${title}`, ...action }]] },
      });
      return;
    }

    if (cmd === 'start') {
      if (!isPrivate) return;
      await recordPrivateStart(msg.from);
      const startPayload = arg.split(/\s+/)[0] || '';
      if (await deliverDripStartDeepLink(msg, startPayload)) return;
      const payload = startPayload.toLowerCase();

      if (payload.startsWith('dmfwd_') && payload.length > 7) {
        await deliverDmForwardDeepLink(msg, payload.slice(6));
        return;
      }
      if (payload.startsWith('wh_') && payload.length > 4) {
        await openWhisperInDm(msg, payload.slice(3));
        return;
      }
      if (payload === 'ypt_register') {
        const registered = await registerYptUser(msg.from);
        if (registered === true) {
          await recordYptUser(msg.from);
          await notifyYptRegistration(msg.from);
        }
        await api.sendMessage({ chat_id: chatId, text: buildYptStartReply(msg.from, registered, YPT_STUDY_LINK), parse_mode: 'HTML' });
        return;
      }
      if (payload === 'study_tracker' || payload === 'tracker' || payload.startsWith('study_tracker_')) {
        await rememberTrackerMember(msg.from);
        const sv = await renderExactStudyTrackerPro(userId, msg.from?.first_name || 'Student', owner);
        await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup });
        return;
      }

      if (!owner) await notifyPrivateStart(msg.from);
      const startView = await buildExactStartView(msg.from);
      const customStart = await getPrivateStartUi().catch(() => ({}));
      if (customStart.text) startView.text = customStart.text;
      if (customStart.buttons) startView.reply_markup = { inline_keyboard: customStart.buttons };
      await sendStartWelcome(msg, startView);
      return;
    }

    // ── EXACT /help (Interactive A-to-Z Help Center from help_center_pro.py!) ──
    if (cmd === 'help') {
      const hv = buildHelpHomeView(owner);
      await api.sendMessage({
        chat_id: chatId,
        text: hv.text,
        parse_mode: 'HTML',
        reply_markup: hv.reply_markup,
        disable_web_page_preview: true,
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    // ── EXACT /menu (ELISHA ULTRA PRO HUB from menu.py + menu_pro_studio.py!) ──
    if (cmd === 'menu') {
      if (!(await hasMenuAccess(userId))) {
        await api.sendMessage({ chat_id: chatId, text: '🔒 Menu access is restricted. Please contact the bot owner.' });
        return;
      }
      const mv = await buildProMenuView(owner);
      await api.sendMessage({
        chat_id: chatId,
        text: mv.text,
        parse_mode: 'HTML',
        reply_markup: mv.reply_markup,
        disable_web_page_preview: true,
      });
      return;
    }

    if (cmd === 'menuaccess' && owner && arg) {
      const tid = Number(arg.split(/\s+/)[0]);
      if (tid > 0) {
        await grantMenuAccess(tid);
        await api.sendMessage({ chat_id: chatId, text: `✅ Granted DM /menu access to <code>${tid}</code>.`, parse_mode: 'HTML' });
      }
      return;
    }
    if (cmd === 'menustatus' && owner) {
      const list = await getApprovedMenuUsers();
      await api.sendMessage({ chat_id: chatId, text: `🔐 <b>Approved /menu Users (${list.length}):</b>\n<code>${list.join(', ') || 'None'}</code>`, parse_mode: 'HTML' });
      return;
    }

    // ── EXACT /settings (Group & DM RBAC from menu_callbacks.py!) ──
    if (cmd === 'mod' && owner && isPrivate) {
      const mv = await renderModDashboardGroups(0);
      await api.sendMessage({ chat_id: chatId, text: mv.text, parse_mode: 'HTML', reply_markup: mv.reply_markup });
      return;
    }
    if (cmd === 'modes' && owner) {
      const nmv = await renderExactNativeModesHub10();
      await api.sendMessage({ chat_id: chatId, text: nmv.text, parse_mode: 'HTML', reply_markup: nmv.reply_markup });
      return;
    }
    if (cmd === 'settings' || cmd === 'moresettings' || cmd === 'mod') {
      if (isPrivate) {
        const dmView = await renderDmSettingsGroupPicker(userId);
        if (!dmView) return;
        await api.sendMessage({ chat_id: chatId, text: dmView.text, parse_mode: 'HTML', reply_markup: dmView.reply_markup });
        return;
      }
      if (!(await canManageGroupSettings(chatId, userId))) return;
      await safeRun(
        db.insert(groups)
          .values({ id: chatId, title: safeSlice(msg.chat.title || String(chatId), 120), isApproved: true, updatedAt: nowSec() })
          .onConflictDoUpdate({ target: groups.id, set: { title: safeSlice(msg.chat.title || String(chatId), 120), updatedAt: nowSec() } })
      );
      const gView = await renderExactGroupSettingsPanel(chatId, owner);
      await api.sendMessage({
        chat_id: chatId,
        text: gView.text,
        parse_mode: 'HTML',
        reply_markup: gView.reply_markup,
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    if (cmd === 'dashboard' && owner) {
      const v = await renderOwnerCockpitView();
      await api.sendMessage({ chat_id: chatId, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup });
      return;
    }

    if (cmd === 'setminiappurl' && owner) {
      if (!/^https:\/\/[^\s/?#]+\S*$/i.test(arg)) {
        await sendTempReply(chatId, 'Use <code>/setminiappurl https://...</code>', { threadId });
        return;
      }
      await setEnvMap({ MINIAPP_URL: arg.trim() });
      await api.sendMessage({ chat_id: chatId, text: `✅ MINIAPP_URL updated: <code>${escapeHtml(arg.trim())}</code>`, parse_mode: 'HTML' });
      return;
    }

    if (['buttons', 'buttonstudio', 'easybuttons', 'ui'].includes(cmd) && admin) {
      const v = await renderEasyButtonsHub(isPrivate ? 0 : chatId);
      await api.sendMessage({ chat_id: chatId, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup });
      return;
    }

    if (cmd === 'setworker' && owner) {
      const parts = arg.split(/\s+/).filter(Boolean);
      if (!parts.length) {
        await api.sendMessage({ chat_id: chatId, text: 'Usage: <code>/setworker https://your-railway.up.railway.app YOUR_SECRET</code>', parse_mode: 'HTML' });
        return;
      }
      await setWorkerConfig(parts[0], parts[1] || '');
      const ping = await workerPing();
      await api.sendMessage({
        chat_id: chatId,
        text: ping.ok
          ? `✅ <b>Railway Worker Linked!</b>\n• Telethon: <code>${ping.telethon_connected ? 'CONNECTED 🟢' : 'IDLE 🟡'}</code>`
          : `⚠️ Saved URL, ping failed: <code>${escapeHtml(ping.error || 'unknown')}</code>`,
        parse_mode: 'HTML',
      });
      return;
    }

    if (cmd === 'worker' && owner) {
      const ping = await workerPing();
      await api.sendMessage({ chat_id: chatId, text: `🚂 <b>RAILWAY 5% TELETHON WORKER</b>\n<pre>${escapeHtml(JSON.stringify(ping, null, 2))}</pre>`, parse_mode: 'HTML' });
      return;
    }

    if (cmd === 'setenv' && owner && isPrivate) {
      const eqIdx = arg.indexOf('=');
      if (eqIdx <= 0) {
        await api.sendMessage({ chat_id: chatId, text: 'Usage: <code>/setenv GROQ_API_KEY=gsk_...</code>', parse_mode: 'HTML' });
        return;
      }
      const k = arg.slice(0, eqIdx).trim();
      const v = arg.slice(eqIdx + 1).trim();
      await setEnvMap({ [k]: v });
      await api.sendMessage({ chat_id: chatId, text: `✅ Saved env key <code>${escapeHtml(k)}</code> in Serverless KV.`, parse_mode: 'HTML' });
      return;
    }

    if (cmd === 'todayquiz' && owner) {
      const tqv = await renderTodayQuizStudio(isPrivate ? 'group' : 'subject', isPrivate ? 0 : chatId);
      await api.sendMessage({ chat_id: chatId, text: tqv.text, parse_mode: 'HTML', reply_markup: tqv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (['quiz', 'newquiz'].includes(cmd)) {
      const q = await pickRandomQuestion({ subject: arg });
      if (!q) {
        await sendTempReply(chatId, '⚠️ Question Bank abhi empty hai.', { threadId });
        return;
      }
      await sendQuestionPoll(chatId, q, { threadId });
      return;
    }

    if (['qbstats', 'aibank'].includes(cmd)) {
      const s = await getQbSummary();
      const rows = s.bySubject.map((r) => `• <b>${escapeHtml(r.subject || 'Other')}:</b> <code>${r.cnt}</code>`).join('\n');
      await api.sendMessage({ chat_id: chatId, text: `📚 <b>ELISHA QUESTION BANK</b>\nTotal: <code>${s.total.toLocaleString('en-IN')}</code>\n━━━━━━━━━━━━━━━━━━\n${rows || 'No questions yet.'}`, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (cmd === 'leaderboard' || cmd === 'top') {
      const txt = await renderLeaderboard(chatId);
      await api.sendMessage({ chat_id: chatId, text: txt, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (cmd === 'richest') {
      const txt = await renderRichestBoard();
      await api.sendMessage({ chat_id: chatId, text: txt, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (cmd === 'info' || cmd === 'whois') {
      const target = getRealReplyUser(msg) || msg.from;
      const iv = await renderExactInfoCard(chatId, target, Boolean(owner || admin), isPrivate);
      await api.sendMessage({
        chat_id: chatId,
        text: iv.text,
        parse_mode: 'HTML',
        ...(iv.reply_markup ? { reply_markup: iv.reply_markup } : {}),
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    if (cmd === 'protect') {
      const until = nowSec() + 6 * 3600;
      await safeRun(db.update(users).set({ protectedUntil: until }).where(eq(users.id, userId)));
      await sendTempReply(chatId, '🛡️ <b>Shield Active!</b> Agle 6 ghante tak koi tumhare points steal nahi kar sakta.', { threadId });
      return;
    }

    if (cmd === 'give' && owner && msg.reply_to_message?.from?.id) {
      const amt = Math.max(1, Math.min(10000, Number(arg || 50)));
      const tu = msg.reply_to_message.from;
      await safeRun(db.run('UPDATE users SET points = points + :a WHERE id = :id', { ':a': amt, ':id': tu.id }));
      await sendTempReply(chatId, `🎁 Owner granted <code>+${amt} pts</code> to <b>${escapeHtml(tu.first_name || 'Student')}</b>!`, { threadId });
      return;
    }

    if (cmd === 'take' && msg.reply_to_message?.from?.id) {
      const victim = msg.reply_to_message.from;
      if (victim.id === userId || victim.is_bot) return;
      const vRow = await db.select().from(users).where(eq(users.id, victim.id)).get().catch(() => null);
      if (!vRow || vRow.points < 10) {
        await sendTempReply(chatId, '😅 Target ke paas steal karne layak points nahi hain.', { threadId });
        return;
      }
      if (vRow.protectedUntil > nowSec()) {
        await sendTempReply(chatId, `🛡️ <b>${escapeHtml(victim.first_name || 'User')}</b> shield se protected hai!`, { threadId });
        return;
      }
      const amt = Math.min(25, Math.max(5, Math.floor(vRow.points * 0.1)));
      await safeRun(db.update(users).set({ points: vRow.points - amt }).where(eq(users.id, victim.id)));
      await safeRun(db.run('UPDATE users SET points = points + :a WHERE id = :id', { ':a': amt, ':id': userId }));
      await sendTempReply(chatId, `💰 <b>${escapeHtml(msg.from?.first_name || 'User')}</b> ne <b>${escapeHtml(victim.first_name || 'Target')}</b> se <code>${amt} pts</code> steal kar liye!`, { threadId });
      return;
    }

    if (cmd === 'neetdays' || cmd === 'countdown') {
      const cv = owner && isPrivate ? await renderExactCountdownStudio(chatId) : await renderCountdownStudio(false);
      await api.sendMessage({
        chat_id: chatId,
        text: cv.text,
        parse_mode: 'HTML',
        ...(cv.reply_markup ? { reply_markup: cv.reply_markup } : {}),
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    // ── EXACT /yakeen, /yakeen5, /rts (Real 30-Test Yakeen NEET 2.0 2027 Planner!) ──
    if (cmd === 'yakeen' || cmd === 'yakeen5' || cmd === 'rts') {
      const yv = renderYakeenTestView(null);
      await api.sendMessage({
        chat_id: chatId,
        text: yv.text,
        parse_mode: 'HTML',
        reply_markup: yv.reply_markup,
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    // ── EXACT /font & /fonts (Unicode Font & Symbol Studio!) ──
    if (cmd === 'font' || cmd === 'fonts') {
      const sample = arg || msg.from?.first_name || 'ELISHA';
      const fv = await renderFontStudioView(userId, sample, 1, 'none');
      await api.sendMessage({
        chat_id: chatId,
        text: fv.text,
        parse_mode: 'HTML',
        reply_markup: fv.reply_markup,
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    // ── EXACT /studytracker, /tracker, /neettracker, /statsmembers ──
    if (cmd === 'studytracker' || cmd === 'tracker' || cmd === 'neettracker') {
      await rememberTrackerMember(msg.from);
      const mLog = arg.match(/^([0-9]+(?:\.[0-9]+)?)\s+([a-zA-Z]+)/);
      if (mLog) {
        await logStudyHours(userId, msg.from?.first_name || 'Student', mLog[2], Number(mLog[1]));
      }
      const sv = await renderExactStudyTrackerPro(userId, msg.from?.first_name || 'Student', owner);
      await api.sendMessage({
        chat_id: chatId,
        text: sv.text,
        parse_mode: 'HTML',
        reply_markup: sv.reply_markup,
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }
    if (cmd === 'statsmembers') {
      if (userId !== PRIMARY_OWNER_ID) {
        await sendTempReply(chatId, 'Owner only.', { threadId });
        return;
      }
      await sendLatestTrackerMembers(userId);
      return;
    }

    // ── EXACT /whisper & /secret (Secret Group Whisper Cards!) ──
    if (cmd === 'whisper' || cmd === 'secret') {
      let targetRef = '';
      let secretText = arg;
      if (msg.reply_to_message?.from?.id) {
        targetRef = msg.reply_to_message.from.username ? `@${msg.reply_to_message.from.username}` : String(msg.reply_to_message.from.id);
      } else if (arg.startsWith('@')) {
        const sp = arg.indexOf(' ');
        if (sp > 1) {
          targetRef = arg.slice(0, sp).trim();
          secretText = arg.slice(sp + 1).trim();
        }
      }
      if (!targetRef || !secretText) {
        await sendTempReply(chatId, 'Usage: Reply to someone with <code>/whisper secret msg</code> or <code>/whisper @user secret msg</code>', { threadId, deleteAfterSec: 12 });
        return;
      }
      if (!isPrivate) await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
      const wid = `w_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
      await safeRun(db.insert(whispers).values({ id: wid, senderId: userId, targetRef, secretText: secretText.slice(0, 195), createdAt: nowSec() }));
      await api.sendMessage({
        chat_id: chatId,
        text: `🤫 <b>Secret Whisper</b> for <b>${escapeHtml(targetRef)}</b>
<i>Only ${escapeHtml(targetRef)} &amp; sender can open this message!</i>`,
        parse_mode: 'HTML',
        reply_markup: { inline_keyboard: [[{ text: '🔐 Reveal Whisper', callback_data: `whisp:${wid}` }]] },
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }

    // ── EXACT /voting (Instant Group Poll Creator!) ──
    if (cmd === 'voting' && (owner || admin)) {
      if (!arg && owner) {
        const vv = await renderVotingHub();
        await api.sendMessage({ chat_id: chatId, text: vv.text, parse_mode: 'HTML', reply_markup: vv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
        return;
      }
      const parts = arg.split('|').map((x) => x.trim()).filter(Boolean);
      if (parts.length < 3) {
        await sendTempReply(chatId, '🗳️ Usage: <code>/voting Question? | Option 1 | Option 2 | Option 3</code>', { threadId, deleteAfterSec: 15 });
        return;
      }
      await api.sendPoll({
        chat_id: chatId,
        question: parts[0].slice(0, 295),
        options: parts.slice(1, 11).map((o) => ({ text: safeSlice(o, 98) })),
        is_anonymous: false,
        ...(threadId ? { message_thread_id: threadId } : {}),
      }).catch(() => {});
      return;
    }

    // ── EXACT /aajao & /report & /doubtsolver & /drippractice ──
    if (cmd === 'aajao' && (!isPrivate || owner)) {
      await runAajaoTagBlast(msg, arg, { owner, admin });
      return;
    }
    if (cmd === 'dmsent' && owner && isPrivate) {
      const dv = await renderExactDmEngineV41();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup });
      return;
    }
    if (cmd === 'aibank' && owner && isPrivate) {
      const av = await renderAiBankBrowser(0);
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }
    if (cmd === 'qbaudit' && owner) {
      const qv = await renderQbAuditStudio();
      await api.sendMessage({ chat_id: chatId, text: qv.text, parse_mode: 'HTML', reply_markup: qv.reply_markup });
      return;
    }
    if (cmd === 'aiquestions' && owner) {
      const iv = await renderExactV37EngineHome();
      await api.sendMessage({ chat_id: chatId, text: iv.text, parse_mode: 'HTML', reply_markup: iv.reply_markup });
      return;
    }
    if (cmd === 'phaseconsole' && owner && isPrivate) {
      const pv = await renderOwnerPhaseConsole();
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }
    if (cmd === 'report' && !isPrivate) {
      await handleInteractiveReport(msg, arg);
      return;
    }
    if ((cmd === 'doubtsolver' || cmd === 'dsadd' || cmd === 'dsremove') && admin) {
      const enable = cmd === 'dsremove' ? false : true;
      await setGroupSetting(chatId, 'doubt_solver_enabled', enable ? '1' : '0');
      await sendTempReply(chatId, `🧠 <b>Doubt Solver:</b> ${enable ? '🟢 ON (use /ask or "Elisha solve ...")' : '⚪ OFF'}`, { threadId });
      return;
    }
    if ((cmd === 'drippractice' || cmd === 'setdript' || cmd === 'stopdript') && admin && !isPrivate) {
      const modeVal = cmd === 'stopdript' ? 'off' : 'active';
      await safeRun(db.update(groups).set({ dripMode: modeVal }).where(eq(groups.id, chatId)));
      await sendTempReply(chatId, modeVal === 'active' ? '💧 <b>Drip Practice Active</b> in this topic!' : '🛑 <b>Drip Practice Stopped.</b>', { threadId });
      return;
    }

    if (cmd === 'roast') {
      const tName = msg.reply_to_message?.from?.first_name || msg.from?.first_name || 'Dost';
      await api.sendMessage({ chat_id: chatId, text: `🔥 <b>${escapeHtml(tName)}:</b> ${ROASTS[Math.floor(Math.random() * ROASTS.length)]}`, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (cmd === 'shayari') {
      await handleShayariCommand(msg, arg, { owner, admin });
      return;
    }

    if (cmd === 'alldayquiz' && owner && isPrivate) {
      const av = await renderExactAllDayControlCenter(userId);
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }
    if ((cmd === 'alldayquiz' || cmd === 'autoquiz') && (owner || admin)) {
      const av = await renderAllDayQuizStudio(0);
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }
    if (cmd === 'groupai' && owner) {
      const gv = await renderGroupAiStudio(isPrivate ? 0 : chatId);
      await sendCatalogMessage(api, 'group_bae318d4ff69c255', msg.chat, 'sendMessage', { chat_id: chatId, text: gv.text, parse_mode: 'HTML', reply_markup: gv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'chatautomation' && owner) {
      const cv = await renderExactChatAutomationPro();
      await api.sendMessage({ chat_id: chatId, text: cv.text, parse_mode: 'HTML', reply_markup: cv.reply_markup });
      return;
    }
    if (cmd === 'reactionlock' && owner) {
      const rv = !isPrivate ? await renderExactReactionLockPanel(chatId, msg.chat.title || 'Group') : await renderReactionLockStudio();
      await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', reply_markup: rv.reply_markup });
      return;
    }
    if (['autoquizon', 'autoquizoff', 'autoquizstatus', 'autoquiztest'].includes(cmd) && (owner || admin)) {
      await handleAutoQuizCommand(cmd, arg, msg);
      return;
    }
    if (['alldayquiz', 'setalldayquiz', 'autoquiz'].includes(cmd) && !isPrivate && admin) {
      const existing = await db.select().from(allDayQuizConfigs).where(eq(allDayQuizConfigs.chatId, chatId)).get().catch(() => null);
      if (cmd === 'autoquizstatus' || cmd === 'autoquiz') {
        await api.sendMessage({
          chat_id: chatId,
          text: `🧠 <b>ALL-DAY / AUTOQUIZ STATUS</b>\n• Active: ${existing?.active ? '🟢 ON' : '⚪ OFF'}\n• Interval: <code>${existing?.intervalMinutes || 15} min</code>\n• Posted Count: <code>${existing?.nextIndex || 0}</code>`,
          parse_mode: 'HTML',
          ...(threadId ? { message_thread_id: threadId } : {}),
        });
        return;
      }
      const sub = cmd === 'autoquizoff' ? 'off' : arg.toLowerCase();
      const enable = sub === 'off' || sub === 'stop' ? false : true;
      const mins = /^\d+$/.test(sub) ? Math.max(2, Math.min(180, Number(sub))) : existing?.intervalMinutes || 15;
      if (existing) {
        await safeRun(db.update(allDayQuizConfigs).set({ active: enable, threadId, intervalMinutes: mins }).where(eq(allDayQuizConfigs.id, existing.id)));
      } else {
        await safeRun(db.insert(allDayQuizConfigs).values({ chapterPairsJson: '[]', id: Math.abs(chatId) % 100000000, ownerId: userId, chatId, threadId, title: 'Daily All-Day Quiz', active: enable, intervalMinutes: mins, lastSentTs: 0 }));
      }
      const send = enable ? (payload) => sendCatalogMessage(api, 'group_all_day_quiz_alert_v1', msg.chat, 'sendMessage', payload) : api.sendMessage;
      await send({ chat_id: chatId, text: enable ? `🧠 <b>All-Day Quiz ON!</b> Every <code>${mins} min</code> new poll posted.` : '🛑 <b>All-Day Quiz OFF.</b>', parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (['aion','aioff','aistatus'].includes(cmd)) {
      if (!owner || isPrivate) return;
      if(cmd==='aistatus') {
        const modes=await getGroupAiModes(chatId);
        await sendCatalogMessage(api, 'group_0722ad24e48910eb', msg.chat, 'sendMessage', {chat_id:chatId,text:`Group AI status: ${modes.text?'ON ✅':'OFF 🔕'}\nActive Personality: ${groupAiPersonality(modes).toUpperCase()}`});
      } else {
        await setGroupAiMode(chatId,'text',cmd==='aion');
        await sendCatalogMessage(api, cmd === 'aion' ? 'group_2c5b75b7589d1d7f' : 'group_d0f7112f798a78fb', msg.chat, 'sendMessage', {chat_id:chatId,text:cmd==='aion'?'Group AI is ON ✅':'🔕 Group AI has been disabled.'});
      }
      return;
    }

    if ((cmd === 'welcome' || cmd === 'welcomeon' || cmd === 'welcomeoff') && !isPrivate && admin) {
      const wOn = cmd !== 'welcomeoff';
      await safeRun(db.update(groups).set({ welcomeEnabled: wOn }).where(eq(groups.id, chatId)));
      await sendTempReply(chatId, `👋 Welcome Messages: <b>${wOn ? '🟢 ON' : '🔴 OFF'}</b>`, { threadId });
      return;
    }

    if ((cmd === 'nightmode' || cmd === 'daymode') && !isPrivate && admin) {
      const turnNight = cmd === 'nightmode';
      await safeRun(
        db.insert(quietModeSettings).values({ chatId, nightEnabled: turnNight, updatedAt: nowSec() })
          .onConflictDoUpdate({ target: quietModeSettings.chatId, set: { nightEnabled: turnNight, updatedAt: nowSec() } })
      );
      await sendTempReply(chatId, turnNight ? '🌙 <b>Night Mode Enabled!</b>' : '☀️ <b>Day Mode Restored!</b>', { threadId });
      return;
    }

    if (cmd === 'setfloodlimit' && !isPrivate && admin) {
      const lim = Math.max(0, Math.min(30, Number(arg || 0)));
      await setGroupSetting(chatId, 'flood_limit', String(lim));
      await sendTempReply(chatId, lim ? `🌊 Anti-Flood limit set to <code>${lim} msgs / 8s</code>.` : '🌊 Anti-Flood disabled.', { threadId });
      return;
    }

    if (cmd === 'addwordsticker' && !isPrivate && admin && arg && msg.reply_to_message?.sticker?.file_id) {
      await safeRun(
        db.insert(wordTriggers).values({ chatId, triggerWord: arg.toLowerCase(), replyType: 'sticker', replyValue: msg.reply_to_message.sticker.file_id, updatedAt: nowSec() })
          .onConflictDoUpdate({ target: [wordTriggers.chatId, wordTriggers.triggerWord], set: { replyType: 'sticker', replyValue: msg.reply_to_message.sticker.file_id, updatedAt: nowSec() } })
      );
      await sendTempReply(chatId, `🎭 Saved word→sticker trigger for <code>${escapeHtml(arg.toLowerCase())}</code>!`, { threadId });
      return;
    }

    if (cmd === 'addwordtext' && !isPrivate && admin && arg.includes('|')) {
      const [w, ...rest] = arg.split('|');
      const key = w.trim().toLowerCase();
      const val = rest.join('|').trim();
      if (key && val) {
        await safeRun(
          db.insert(wordTriggers).values({ chatId, triggerWord: key, replyType: 'text', replyValue: val, updatedAt: nowSec() })
            .onConflictDoUpdate({ target: [wordTriggers.chatId, wordTriggers.triggerWord], set: { replyType: 'text', replyValue: val, updatedAt: nowSec() } })
        );
        await sendTempReply(chatId, `💬 Saved word→text trigger for <code>${escapeHtml(key)}</code>!`, { threadId });
      }
      return;
    }

    // Note: /sblock is Silent Blocklist Pro (Phase 5); /addstickerban & /delstickerban handle stickers.

    if (cmd === 'ask' || cmd === 'doubt') {
      if (!arg) {
        await sendTempReply(chatId, 'Usage: <code>/ask What is Lenz law?</code>', { threadId });
        return;
      }
      await sendDoubtSolvedAnswer(chatId, arg, msg.from?.first_name || 'Student', { threadId, replyTo: msg.message_id });
      return;
    }

    if (!isPrivate && admin && ['ban', 'unban', 'mute', 'unmute', 'kick', 'warn', 'unwarn', 'warns', 'chup', 'unchup', 'approve', 'unapprove'].includes(cmd)) {
      const targetUser = getRealReplyUser(msg);
      const targetId = targetUser?.id || (arg.split(/\s+/)[0]?.match(/^\d+$/) ? Number(arg.split(/\s+/)[0]) : 0);
      if (!targetId || (await isOwner(targetId))) return;
      const tName = escapeHtml(targetUser?.first_name || String(targetId));

      if (cmd === 'ban') {
        await api.banChatMember({ chat_id: chatId, user_id: targetId }).catch(() => {});
        await sendTempReply(chatId, `🔨 Banned <b>${tName}</b>.`, { threadId });
      } else if (cmd === 'unban') {
        await api.unbanChatMember({ chat_id: chatId, user_id: targetId, only_if_banned: true }).catch(() => {});
        await sendTempReply(chatId, `✅ Unbanned <b>${tName}</b>.`, { threadId });
      } else if (cmd === 'kick') {
        await api.banChatMember({ chat_id: chatId, user_id: targetId }).catch(() => {});
        await api.unbanChatMember({ chat_id: chatId, user_id: targetId, only_if_banned: true }).catch(() => {});
        await sendTempReply(chatId, `👢 Kicked <b>${tName}</b>.`, { threadId });
      } else if (cmd === 'mute') {
        await api.restrictChatMember({ chat_id: chatId, user_id: targetId, permissions: { can_send_messages: false } }).catch(() => {});
        if (owner) await savePersonalMute(chatId, targetId, { name: tName, durationSec: 0, mutedByOwner: true });
        await sendTempReply(chatId, `🔇 Muted <b>${tName}</b>${owner ? ' (🛡️ Owner Protected)' : ''}.`, { threadId });
      } else if (cmd === 'unmute') {
        const chk = await canReleasePersonalMute(chatId, userId, targetId, targetUser);
        if (!chk.allowed) {
          await sendTempReply(chatId, chk.reason, { threadId, deleteAfterSec: 18 });
          return;
        }
        await removePersonalMute(chatId, targetId);
        await api.restrictChatMember({
          chat_id: chatId,
          user_id: targetId,
          permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true },
        }).catch(() => {});
        await sendTempReply(chatId, `🔊 Unmuted <b>${tName}</b>.`, { threadId });
      } else if (cmd === 'warn') {
        const cnt = await addWarning(chatId, targetId, arg || 'Rule violation');
        const limit = Number(await getGroupSetting(chatId, 'warn_limit', '5')) || 5;
        await sendTempReply(chatId, `⚠️ Warned <b>${tName}</b> (<code>${cnt}/${limit}</code>).`, { threadId });
      } else if (cmd === 'unwarn') {
        await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, targetId))));
        await sendTempReply(chatId, `✅ Cleared warnings for <b>${tName}</b>.`, { threadId });
      } else if (cmd === 'warns') {
        const w = await db.select().from(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, targetId))).get().catch(() => null);
        await sendTempReply(chatId, `⚠️ <b>${tName}</b> has <code>${w?.count || 0}/${Number(await getGroupSetting(chatId, 'warn_limit', '5')) || 5}</code> warnings.`, { threadId });
      } else if (cmd === 'chup') {
        await safeRun(db.insert(chupLocks).values({ chatId, userId: targetId, untilTs: 0, lockedBy: userId }).onConflictDoUpdate({ target: [chupLocks.chatId, chupLocks.userId], set: { untilTs: 0, lockedBy: userId } }));
        await sendTempReply(chatId, `✨ <b>${tName}</b> ab silent mode (<code>/chup</code>) mein hai.`, { threadId });
      } else if (cmd === 'unchup') {
        const chk = await canReleaseChupLock(chatId, userId, targetId);
        if (!chk.allowed) {
          await sendTempReply(chatId, chk.reason, { threadId, deleteAfterSec: 18 });
          return;
        }
        await safeRun(db.delete(chupLocks).where(and(eq(chupLocks.chatId, chatId), eq(chupLocks.userId, targetId))));
        await sendTempReply(chatId, `✨ <b>${tName}</b> ka <code>/chup</code> lock hata diya.`, { threadId });
      } else if (cmd === 'approve') {
        const realRep = getRealReplyUser(msg);
        const effId = realRep?.id || targetId;
        const effName = realRep?.first_name || tName;
        const perms = await approveMemberWithDefaults(chatId, effId, userId);
        const panel = buildApprovePermsPanel(chatId, effId, effName, perms);
        await api.sendMessage({ chat_id: chatId, text: panel.text, parse_mode: 'HTML', reply_markup: panel.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      } else if (cmd === 'unapprove') {
        await safeRun(db.delete(approvedMembers).where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, targetId))));
        await sendTempReply(chatId, `🚫 Unapproved <b>${tName}</b>.`, { threadId });
      }
      return;
    }

    if (!isPrivate && admin && ['totalsilence', 'mutegroup', 'unmutegroup', 'biolink', 'biodetecter', 'stickerpass'].includes(cmd)) {
      const turnOn = cmd === 'unmutegroup' ? false : arg.toLowerCase() !== 'off';
      if (['totalsilence', 'mutegroup', 'unmutegroup'].includes(cmd)) {
        await safeRun(db.insert(totalSilenceSettings).values({ chatId, enabled: turnOn, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: turnOn, updatedAt: nowSec() } }));
        const slotKey = turnOn ? 'total_silence_on' : 'total_silence_off';
        const ov = await getSlotOverride(chatId, slotKey);
        const body = ov?.customText || (turnOn ? '🤐 <b>TOTAL SILENCE ON</b>\nNon-exempt members ke messages auto-remove honge. — 𝓔𝓵𝓲𝓼𝓱𝓪 ✨' : '🔓 <b>TOTAL SILENCE OFF</b>');
        let btns = [];
        try { btns = JSON.parse(ov?.buttonsJson || '[]'); } catch { btns = []; }
        await api.sendMessage({ chat_id: chatId, text: body, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}), ...(btns.length ? { reply_markup: buildMarkupFromButtons(btns, slotKey, chatId) } : {}) });
      } else if (cmd === 'biolink' || cmd === 'biodetecter') {
        await safeRun(db.insert(bioLinkSettings).values({ chatId, enabled: turnOn, updatedAt: nowSec() }).onConflictDoUpdate({ target: bioLinkSettings.chatId, set: { enabled: turnOn, updatedAt: nowSec() } }));
        await api.sendMessage({ chat_id: chatId, text: `🔗 <b>Bio-Link Pro:</b> ${turnOn ? '🟢 ON' : '🔴 OFF'}`, parse_mode: 'HTML' });
      } else if (cmd === 'stickerpass') {
        if (msg.reply_to_message?.from?.id) {
          const tu = msg.reply_to_message.from;
          await safeRun(db.insert(memberStickerUsers).values({ chatId, userId: tu.id, username: tu.username || '', displayName: tu.first_name || '', updatedAt: nowSec() }).onConflictDoUpdate({ target: [memberStickerUsers.chatId, memberStickerUsers.userId], set: { updatedAt: nowSec() } }));
          await api.sendMessage({ chat_id: chatId, text: `🎟 Granted Sticker Pass to <b>${escapeHtml(tu.first_name || 'Member')}</b>! ✨`, parse_mode: 'HTML' });
        } else {
          await safeRun(db.insert(memberStickerSettings).values({ chatId, enabled: turnOn, updatedAt: nowSec() }).onConflictDoUpdate({ target: memberStickerSettings.chatId, set: { enabled: turnOn, updatedAt: nowSec() } }));
          const ov = turnOn ? await getSlotOverride(chatId, 'sticker_pass_on') : null;
          const body = ov?.customText || (turnOn ? '🎟 <b>STICKER PASS IS NOW ACTIVE!</b> ✅\nStickers & GIFs disabled except Sticker Pass holders.' : '🎟 <b>Sticker Pass Guard:</b> 🔴 OFF');
          await api.sendMessage({ chat_id: chatId, text: body, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
        }
      }
      return;
    }

    if (!isPrivate && admin && (cmd === 'addban' || cmd === 'banword') && arg) {
      await safeRun(db.insert(bannedWords).values({ chatId, word: arg.toLowerCase(), createdAt: new Date().toISOString() }).onConflictDoUpdate({ target: [bannedWords.chatId, bannedWords.word], set: { word: arg.toLowerCase() } }));
      await setGroupSetting(chatId, 'banned_words_enabled', '1');
      await sendTempReply(chatId, `🚫 Added banned word: <code>${escapeHtml(arg.toLowerCase())}</code>`, { threadId });
      return;
    }
    if (!isPrivate && admin && cmd === 'delban' && arg) {
      await safeRun(db.delete(bannedWords).where(and(eq(bannedWords.chatId, chatId), eq(bannedWords.word, arg.toLowerCase()))));
      await sendTempReply(chatId, `✅ Removed banned word: <code>${escapeHtml(arg.toLowerCase())}</code>`, { threadId });
      return;
    }
    if (!isPrivate && admin && cmd === 'listban') {
      const rows = await db.select().from(bannedWords).where(eq(bannedWords.chatId, chatId)).all().catch(() => []);
      await sendTempReply(chatId, `🚫 <b>Banned Words (${rows.length}):</b> ${rows.map((r) => `<code>${escapeHtml(r.word)}</code>`).join(', ') || 'None'}`, { threadId, deleteAfterSec: 25 });
      return;
    }

    // Railway 5% Telethon Bridge Commands
    if (cmd === 'topicdelete' && owner && !isPrivate && !arg) {
      const tcv = await renderTopicCleanupStudio(chatId, threadId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: tcv.text, parse_mode: 'HTML', reply_markup: tcv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (['topicdelete', 'delete', 'capurge', 'clear'].includes(cmd) && owner && !isPrivate) {
      const a = arg.toLowerCase() || (cmd === 'clear' ? '1h' : 'all');
      let mode = 'all';
      let seconds = 86400;
      if (a === 'stop') mode = 'stop';
      else if (/^(\d+)d$/.test(a)) { mode = 'recent'; seconds = Number(a.slice(0, -1)) * 86400; }
      else if (/^(\d+)h$/.test(a)) { mode = 'recent'; seconds = Number(a.slice(0, -1)) * 3600; }
      const res = await workerTopicDelete({ chat_id: chatId, chat_title: msg.chat.title || String(chatId), topic_id: threadId || null, mode, seconds, label: a.toUpperCase(), async_run: true, notify_dm: true });
      await sendTempReply(chatId, res.ok ? `🧹 Railway Telethon Purge triggered (<code>${escapeHtml(a)}</code>).` : `⚠️ ${escapeHtml(res.error || 'failed')}`, { threadId, deleteAfterSec: 10 });
      return;
    }

    if ((cmd === 'scandeleted' || cmd === 'scandeleteusers') && owner && !isPrivate) {
      await startDeletedUsersScan(msg, arg.toLowerCase() === 'kick');
      return;
    }

    if ((cmd === 'clone' || cmd === 'profileclone') && owner && arg) {
      const res = await workerProfileClone(arg.replace(/^@/, ''));
      await api.sendMessage({ chat_id: chatId, text: res.ok ? `🎭 Cloned <b>${escapeHtml(res.full_name)}</b>!` : `⚠️ ${escapeHtml(res.error || 'failed')}`, parse_mode: 'HTML' });
      return;
    }
    if (cmd === 'restore' && owner) {
      const res = await workerProfileRestore();
      await api.sendMessage({ chat_id: chatId, text: res.ok ? `♻️ Restored <b>${escapeHtml(res.restored_name)}</b>!` : `⚠️ ${escapeHtml(res.error || 'failed')}`, parse_mode: 'HTML' });
      return;
    }

    if (cmd === 'approved' && !isPrivate && (owner || admin)) {
      const av = await renderApprovedMembersListCard(chatId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'menuaccess' && owner && isPrivate && !arg) {
      const mv = await renderMenuAccessList(0);
      await api.sendMessage({ chat_id: chatId, text: mv.text, parse_mode: 'HTML', reply_markup: mv.reply_markup });
      return;
    }

    if (cmd === 'livequestions' && owner) {
      const lv = await renderLiveQuestionsDashboard();
      await api.sendMessage({ chat_id: chatId, text: lv.text, parse_mode: 'HTML', reply_markup: lv.reply_markup });
      return;
    }
    if (cmd === 'qaudit' && owner && isPrivate) {
      const av = await renderAutoGuardHome();
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }
    if (cmd === 'library' && owner && isPrivate) {
      const bv = await renderBrowseLibraryHome();
      await api.sendMessage({ chat_id: chatId, text: bv.text, parse_mode: 'HTML', reply_markup: bv.reply_markup });
      return;
    }

    if ((cmd === 'autoquizplan' || cmd === 'aqplan') && owner && isPrivate) {
      const aqv = await renderAutoQuizWeekPlanner('MON');
      await api.sendMessage({ chat_id: chatId, text: aqv.text, parse_mode: 'HTML', reply_markup: aqv.reply_markup });
      return;
    }
    if (cmd === 'qreports' && owner && isPrivate) {
      const rv = await renderReportsInbox(0);
      await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', reply_markup: rv.reply_markup });
      return;
    }

    if ((cmd === 'sendmsg' || cmd === 'manualmsg') && owner && isPrivate) {
      const mv = await renderManualMessageHome();
      await api.sendMessage({ chat_id: chatId, text: mv.text, parse_mode: 'HTML', reply_markup: mv.reply_markup });
      return;
    }
    if (cmd === 'delbotmsg' && owner && isPrivate) {
      const dv = await renderDeleteBotGroupPicker();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup });
      return;
    }

    // ── DEEP PHASE 5: /joinreqdm, /autodmstats, /linkstats, /autodmapprove, /autodmremove, /autodmapprovers ──
    if (cmd === 'joinreqdm' && owner && isPrivate) {
      const jv = await renderJoinReqAutoDmPanel('mpro:home');
      await api.sendMessage({ chat_id: chatId, text: jv.text, parse_mode: 'HTML', reply_markup: jv.reply_markup });
      return;
    }
    if (cmd === 'autodmstats' && (await isAuthorizedJoinStatsOrApprover(userId))) {
      let hrs = 24;
      let scopeCid = isPrivate ? null : chatId;
      for (const tok of arg.toLowerCase().split(/\s+/).filter(Boolean)) {
        if (tok === 'all' || tok === 'total' || tok === 'alltime') hrs = 0;
        else if (tok === 'global') scopeCid = null;
        else if (/^\d+h$/.test(tok)) hrs = Math.max(1, Number(tok.slice(0, -1)));
        else if (/^\d+d$/.test(tok)) hrs = Math.max(24, Number(tok.slice(0, -1)) * 24);
      }
      const sv = await renderAutoDmRaceStats(hrs, scopeCid);
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'linkstats' && (await isAuthorizedJoinStatsOrApprover(userId))) {
      const lv = await renderInviteLinkStats(isPrivate ? 0 : chatId);
      await api.sendMessage({ chat_id: chatId, text: lv.text, parse_mode: 'HTML', reply_markup: lv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'autodmapprovers' && owner && isPrivate) {
      const pv = await renderGuardApproversPanel();
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }
    if ((cmd === 'autodmapprove' || cmd === 'autodmremove') && owner && isPrivate) {
      const tid = Number(arg.replace(/[^\d]/g, '') || 0);
      if (!tid) {
        const pv = await renderGuardApproversPanel(`⚠️ Usage: <code>/${cmd} USER_ID</code>`);
        await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
        return;
      }
      if (cmd === 'autodmapprove') await addJoinReqApprover(tid);
      else await removeJoinReqApprover(tid);
      const pv = await renderGuardApproversPanel(cmd === 'autodmapprove' ? `✅ Added approver <code>${tid}</code>!` : `❌ Removed approver <code>${tid}</code>!`);
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }

    // ── DEEP PHASE 6: /cloudvault, /cleanban, /banlist, /aiq ──
    if ((cmd === 'cloudvault' || cmd === 'vault') && owner && isPrivate) {
      const cv = await renderCloudVaultDashboard();
      await api.sendMessage({ chat_id: chatId, text: cv.text, parse_mode: 'HTML', reply_markup: cv.reply_markup });
      return;
    }
    if ((cmd === 'cleanban' || cmd === 'banlist') && owner && isPrivate) {
      const rv = await renderCleanBanReport();
      await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', ...(rv.reply_markup ? { reply_markup: rv.reply_markup } : {}) });
      return;
    }
    if (cmd === 'aiq' && owner && isPrivate) {
      const av = await renderAiQuestionControlsPanel();
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }

    // ── DEEP PHASE 7: Book Hunter Pro, DM Forward Pro, Inline Doubt Solver & /ch ──
    if (cmd === 'books') {
      await openBooksHub(chatId, threadId);
      return;
    }
    if (cmd === 'find') {
      if (!arg) {
        await openBooksHub(chatId, threadId);
      } else {
        await runBookHunterFind(chatId, arg, threadId);
      }
      return;
    }
    if (cmd === 'dmfwd' && owner && isPrivate) {
      const dv = await renderDmForwardControlPanel();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup });
      return;
    }
    if (['todm', 'savetodm', 'dmthis'].includes(cmd) && !isPrivate) {
      await executeGroupToDmForward(msg);
      return;
    }
    if ((cmd === 'dsinline' || cmd === 'inlinedoubt') && owner) {
      const iv = await renderInlineDoubtControlPanel();
      await api.sendMessage({ chat_id: chatId, text: iv.text, parse_mode: 'HTML', reply_markup: iv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'inlinesolve') {
      await runInlineSolveCommand(msg, arg);
      return;
    }
    if (cmd === 'ch' && (owner || admin)) {
      const repU = getRealReplyUser(msg);
      const tUid = repU?.id || (/^\d+$/.test(arg.trim()) ? Number(arg.trim()) : userId);
      const cv = await renderChatHistoryTabs(tUid, 'all', 1);
      await api.sendMessage({ chat_id: chatId, text: cv.text, parse_mode: 'HTML', reply_markup: cv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    // ── DEEP PHASE 8: /threads, /newthread, /mybots, /secretary, /bot2bot, /typewriter, /anim, /webhookstatus, /deletetrace, /chathistory ──
    if (cmd === 'mybots' && isPrivate && owner) {
      const mv = await renderMyBotsPanel();
      await api.sendMessage({ chat_id: chatId, text: mv.text, parse_mode: 'HTML', reply_markup: mv.reply_markup });
      return;
    }
    if (cmd === 'secretary' && isPrivate && owner) {
      const sv = await renderSecretaryPanel();
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup });
      return;
    }
    if (cmd === 'bot2bot' && owner) {
      const parts = arg.trim().split(/\s+/).filter(Boolean);
      if (parts[0]?.toLowerCase() === 'add' && parts[1]) {
        const added = await addBot2BotWhitelist(parts[1]);
        const bv = await renderBot2BotPanel(`✅ Added <code>${escapeHtml(added || parts[1])}</code> to Bot-to-Bot whitelist!`);
        await api.sendMessage({ chat_id: chatId, text: bv.text, parse_mode: 'HTML', reply_markup: bv.reply_markup });
        return;
      }
      const bv = await renderBot2BotPanel();
      await api.sendMessage({ chat_id: chatId, text: bv.text, parse_mode: 'HTML', reply_markup: bv.reply_markup });
      return;
    }
    if ((cmd === 'typewriter' || cmd === 'anim') && owner) {
      const twv = await renderTypewriterPanel();
      await api.sendMessage({ chat_id: chatId, text: twv.text, parse_mode: 'HTML', reply_markup: twv.reply_markup });
      return;
    }
    if (cmd === 'webhookstatus' && owner) {
      const wv = await renderWebhookStatusCard();
      await api.sendMessage({ chat_id: chatId, text: wv.text, parse_mode: 'HTML', reply_markup: wv.reply_markup });
      return;
    }
    if (cmd === 'deletetrace' && owner) {
      await handleDeleteTraceCommand(chatId, arg);
      return;
    }
    if (cmd === 'chathistory' && owner) {
      const repU = getRealReplyUser(msg);
      const tUid = repU?.id || (/^\d+$/.test(arg.trim()) ? Number(arg.trim()) : userId);
      const cv = await renderChatHistoryV34(tUid, '24h', 0, 1, false);
      await api.sendMessage({ chat_id: chatId, text: cv.text, parse_mode: 'HTML', reply_markup: cv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    // ── DEEP PHASE 9: 10-Theme /profile, /dmpromo & DM /personalmute Picker ──
    if (cmd === 'profile') {
      if (!isPrivate && !admin) {
        const group = await db.select().from(groups).where(eq(groups.id, chatId)).get();
        if (group?.profileEnabled === false) return;
      }
      const repU = getRealReplyUser(msg);
      const tUser = repU || msg.from;
      if (!tUser?.id) return;
      const pv = await renderThemedProfileCard(tUser.id, tUser.first_name || 'Scholar', 'overview');
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'dmpromo' && owner && isPrivate) {
      const dv = await renderDmPromoStudio();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup });
      return;
    }
    if ((cmd === 'personalmute' || cmd === 'pmute') && owner && isPrivate) {
      const pv = await renderPmdGroupPicker();
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }

    // ── DEEP PHASE 10 (FINAL 100% PARITY): /rebrand, /ykpdf, /optionphotos ──
    if ((cmd === 'rebrand' || cmd === 'rebrandpro') && owner && isPrivate) {
      const rv = await renderRebrandProHome();
      await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', reply_markup: rv.reply_markup });
      return;
    }
    if (cmd === 'ykpdf' && owner && isPrivate) {
      const yv = await renderYakeenPdfHub();
      await api.sendMessage({ chat_id: chatId, text: yv.text, parse_mode: 'HTML', reply_markup: yv.reply_markup });
      return;
    }
    if (cmd === 'optionphotos' && owner && isPrivate) {
      const ov = await renderPollOptionPhotosMenu(userId);
      await api.sendMessage({ chat_id: chatId, text: ov.text, parse_mode: 'HTML', reply_markup: ov.reply_markup });
      return;
    }

    if (cmd === 'syncaudit' && owner && isPrivate) {
      const av = await renderSyncAuditCard();
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }

    // ── UI CLONE PHASE 9: /animreact, DM /sangmata Dashboard & Interactive /setgroupcommands ──
    if (cmd === 'animreact' && owner && isPrivate) {
      const av = await renderExactAnimReactionsPanel();
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }
    if (cmd === 'sangmata' && owner && isPrivate && !arg) {
      const sv = await renderExactSangmataDashboard();
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup });
      return;
    }
    if (cmd === 'setgroupcommands' && owner && isPrivate && /^-?\d+$/.test(arg.trim())) {
      const ov = await renderExactOcmPicker(Number(arg.trim()), 0);
      await api.sendMessage({ chat_id: chatId, text: ov.text, parse_mode: 'HTML', reply_markup: ov.reply_markup });
      return;
    }

    if (['sangmata', 'namehistory', 'nh', 'unh', 'usernamehistory'].includes(cmd)) {
      const repU = getRealReplyUser(msg);
      const target = repU?.id || arg.replace(/^@/, '') || userId;
      const sv = await renderSangmataHistory(target, owner);
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', ...(sv.reply_markup ? { reply_markup: sv.reply_markup } : {}), ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    // ── PHASE 4: INTERACTIVE PROMO HUB, 7-DAY VIDEO STORY, 4-TIER MENUS, SMART REACTIONS, FIRST-3 & CAPTCHA ──
    if (cmd === 'scholars' && owner && isPrivate) {
      if (msg.reply_to_message?.message_id) {
        await armScholarsCreative(chatId, msg.reply_to_message.message_id);
      }
      const sv = await renderExactScholarsStudioPro(msg.reply_to_message ? '✅ Armed replied message as Wave Creative!' : '');
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup });
      return;
    }

    if (['promo', 'promostats'].includes(cmd) && owner) {
      const view = await renderExactPromoHubHome();
      await api.sendMessage({ chat_id: chatId, text: view.text, parse_mode: 'HTML', reply_markup: view.reply_markup });
      return;
    }

    if ((cmd === 'videostory' || cmd === 'dmstory') && owner && isPrivate) {
      const v = await renderExactVideoStoryStudioV99();
      await api.sendMessage({ chat_id: chatId, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup });
      return;
    }

    if (cmd === 'synccommands' && owner) {
      const rep = await syncAll4TierMenus();
      await api.sendMessage({
        chat_id: chatId,
        text: `🎛️ <b>ELISHA 4-TIER SLASH MENUS SYNCED!</b>\n━━━━━━━━━━━━━━━━━━\n${rep.join('\n')}`,
        parse_mode: 'HTML',
      });
      return;
    }
    if (cmd === 'setgroupcommands' && owner && !isPrivate) {
      const r = await setCustomGroupCommands(chatId, arg);
      await sendTempReply(chatId, r.ok ? `✅ Set <code>${r.count}</code> custom commands for this group.` : `⚠️ ${escapeHtml(r.error)}`, { threadId });
      return;
    }
    if ((cmd === 'resetgroupcommands' || cmd === 'removegroupcommands') && owner && !isPrivate) {
      await resetCustomGroupCommands(chatId);
      await sendTempReply(chatId, '♻️ Reset group slash commands back to ELISHA default 4-tier menu.', { threadId });
      return;
    }
    if (cmd === 'groupcommands' && owner && !isPrivate) {
      await api.sendMessage({ chat_id: chatId, text: await getCustomGroupCommandsText(chatId), parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if (['reactions', 'reactionon', 'reactionoff', 'reactiontopic'].includes(cmd) && !isPrivate && admin) {
      if (cmd === 'reactionon' || cmd === 'reactionoff') {
        const enabled = cmd === 'reactionon';
        await setGroupSetting(chatId, 'smart_reactions_enabled', enabled ? '1' : '0');
        const sent = await sendCatalogMessage(api, enabled ? 'group_38e78416c75492a4' : 'group_8582f82ad34960e1',
          msg.chat, 'sendMessage', {
            chat_id: chatId, text: enabled ? '👀 Group reactions enabled.' : '👀 Group reactions disabled.',
            ...(threadId ? { message_thread_id: threadId } : {}),
          }).catch(() => null);
        if (sent?.message_id) {
          await tasks.enqueue('delete_msg', { chatId, messageId: sent.message_id }, { delay: 15 }).catch(() => {});
        }
      } else if (cmd === 'reactiontopic') {
        const muteTopic = arg.toLowerCase() === 'off';
        await setGroupSetting(chatId, `smart_reactions_mute_topic_${threadId}`, muteTopic ? '1' : '0');
        await sendTempReply(chatId, `✨ Topic Reactions: <b>${muteTopic ? '🔇 Muted' : '🔊 Active'}</b>`, { threadId });
      } else {
        const rv = await renderSmartReactionsPanel(chatId, msg.chat.title || 'Group', threadId);
        await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', reply_markup: rv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      }
      return;
    }

    if (cmd === 'first3' && !isPrivate && admin) {
      await launchFirst3Claim(chatId, threadId, Number(arg || 25));
      return;
    }

    if ((cmd === 'topicautodelete' || cmd === 'autodelete') && !isPrivate && admin) {
      const off = arg.toLowerCase() === 'off' || arg === '0';
      const mins = off ? 15 : Math.max(1, Math.min(1440, Number(arg || 15)));
      await safeRun(
        db.insert(topicAutoDeleteSettings)
          .values({ chatId, threadId, enabled: !off, intervalMinutes: mins, updatedAt: nowSec() })
          .onConflictDoUpdate({
            target: [topicAutoDeleteSettings.chatId, topicAutoDeleteSettings.threadId],
            set: { enabled: !off, intervalMinutes: mins, updatedAt: nowSec() },
          })
      );
      await sendTempReply(chatId, off ? '🛑 Topic Auto-Delete turned OFF.' : `🧹 <b>Topic Auto-Delete ON!</b> Messages older than <code>${mins} min</code> will auto-clean.`, { threadId });
      return;
    }

    if (cmd === 'captcha' && !isPrivate && admin) {
      if (!arg) {
        const jv = await renderExactJoinCaptchaPanel(chatId, msg.chat.title || 'Group');
        await api.sendMessage({ chat_id: chatId, text: jv.text, parse_mode: 'HTML', reply_markup: jv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
        return;
      }
      const on = arg.toLowerCase() !== 'off';
      await setGroupSetting(chatId, 'join_captcha_enabled', on ? '1' : '0');
      await sendTempReply(chatId, `🛡️ Group Join Captcha: <b>${on ? '🟢 ON' : '⚪ OFF'}</b>`, { threadId });
      return;
    }
    if (cmd === 'swipe' || cmd === 'idswipe') {
      await startIdSwipePreview(msg, arg);
      return;
    }
    if (cmd === 'libraryquiz' && owner && isPrivate) {
      const lv = await renderLibraryQuizBuilder('group');
      await api.sendMessage({ chat_id: chatId, text: lv.text, parse_mode: 'HTML', reply_markup: lv.reply_markup });
      return;
    }

    // ── PHASE 9: Interactive Owner Promote/Demote Admin Studio (`eladm:`) + `/packs` + `/optionphotos` ──
    if (['promote_admin', 'promote', 'demote_admin', 'demote'].includes(cmd) && owner && !isPrivate) {
      await openPromoteAdminCommand(msg, arg, cmd === 'demote_admin' || cmd === 'demote');
      return;
    }
    if (owner && ['addpack', 'addemojipack', 'delpack', 'premiumreact', 'premiumsticker', 'replaceemoji'].includes(cmd)) {
      const result = await managePremiumPack(msg, cmd, arg);
      await api.sendMessage({ chat_id: chatId, text: result });
      return;
    }
    if (['packs', 'packstudio', 'mypacks'].includes(cmd) && owner) {
      const subArg = arg.trim();
      if (subArg.toLowerCase().startsWith('add')) {
        const pName = subArg.slice(3).trim() || msg.reply_to_message?.sticker?.set_name || '';
        const result = await managePremiumPack(msg, 'addpack', pName);
        await api.sendMessage({ chat_id: chatId, text: result });
      }
      const pv = await renderPremiumPacksPanel();
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }

    if (cmd === 'approved' && !isPrivate && admin) {
      const rows = await db.select().from(approvedMembers).where(eq(approvedMembers.chatId, chatId)).all().catch(() => []);
      const list = rows.slice(0, 30).map((r, i) => `${i + 1}. <code>${r.userId}</code>`).join('\n') || '<i>None</i>';
      await api.sendMessage({ chat_id: chatId, text: `✅ <b>APPROVED MEMBERS (${rows.length})</b>\n${list}`, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    if ((cmd === 'profileon' || cmd === 'profileoff') && !isPrivate && owner) {
      await safeRun(db.update(groups).set({ profileEnabled: cmd === 'profileon' }).where(eq(groups.id, chatId)));
      await sendTempReply(chatId, `👤 Member <code>/profile</code> cards: <b>${cmd === 'profileon' ? '🟢 ON' : '⚪ OFF'}</b>`, { threadId });
      return;
    }

    if ((cmd === 'setquiz' || cmd === 'setliveleaderboard' || cmd === 'topic_welcome' || cmd === 'excepexamtopic' || cmd === 'stickermute') && !isPrivate && admin) {
      if (cmd === 'setquiz') {
        await safeRun(db.update(groups).set({ quizThreadId: threadId }).where(eq(groups.id, chatId)));
        await sendTempReply(chatId, `🎯 Bound topic <code>${threadId || 'General'}</code> as Quiz destination.`, { threadId });
      } else if (cmd === 'setliveleaderboard') {
        await setGroupSetting(chatId, 'leaderboard_thread_id', String(threadId));
        await sendTempReply(chatId, `🏆 Bound topic <code>${threadId || 'General'}</code> for Live Leaderboards.`, { threadId });
      } else if (cmd === 'topic_welcome') {
        if(!owner)return;
        await saveCustomMsgCfg(chatId,'welcome',{threadId:threadId || null});
        await api.sendMessage({chat_id:chatId,text:`✅ <b>Welcome Topic set to ${threadId?`Topic <code>#${threadId}</code>`:'General'}!</b>`,parse_mode:'HTML'});
      } else if (cmd === 'excepexamtopic') {
        await setGroupSetting(chatId, `exempt_topic_${threadId}`, '1');
        await sendTempReply(chatId, `✅ Topic <code>${threadId || 'General'}</code> exempted from Night/Emergency Mute.`, { threadId });
      } else if (cmd === 'stickermute') {
        const smv = await renderTopicStickerDeletePanel(chatId, threadId, msg.chat.title || 'Group');
        await api.sendMessage({ chat_id: chatId, text: smv.text, parse_mode: 'HTML', reply_markup: smv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      }
      return;
    }

    if (cmd === 'botaccess') {
      await botAccessCommand(msg);
      return;
    }

    if (cmd === 'leavegroup' && owner) {
      const tid = Number(arg.split(/\s+/)[0] || (isPrivate ? 0 : chatId));
      if (!tid) {
        const bv = await renderBotAccessStudio();
        await api.sendMessage({ chat_id: chatId, text: bv.text, parse_mode: 'HTML', reply_markup: bv.reply_markup });
        return;
      }
      await api.sendMessage({
        chat_id: chatId,
        text: `🚪 <b>Confirm Leave Group</b>\nAre you sure ELISHA should leave <code>${tid}</code>?`,
        parse_mode: 'HTML',
        reply_markup: {
          inline_keyboard: [[
            { text: '✅ Yes, Leave Now', callback_data: `leavegroup_confirm:${tid}` },
            { text: '❌ Cancel', callback_data: 'leavegroup_cancel' },
          ]],
        },
      });
      return;
    }

    if (cmd === 'autoleave' && owner) {
      const val = arg.toLowerCase() === 'on' ? '1' : '0';
      await setEnvMap({ AUTO_LEAVE_UNAPPROVED: val });
      await api.sendMessage({ chat_id: chatId, text: `🚪 Auto-Leave Unapproved Groups: <b>${val === '1' ? '🟢 ON' : '⚪ OFF'}</b>`, parse_mode: 'HTML' });
      return;
    }

    if ((cmd === 'aikeystatus' || cmd === 'aistatus' || cmd === 'apikeys') && owner) {
      const av = await renderApiKeysOverview();
      await api.sendMessage({ chat_id: chatId, text: av.text, parse_mode: 'HTML', reply_markup: av.reply_markup });
      return;
    }

    if ((cmd === 'dmaion' || cmd === 'dmaioff') && owner) {
      await setEnvMap({ DM_AI_ENABLED: cmd === 'dmaion' ? '1' : '0' });
      await api.sendMessage({ chat_id: chatId, text: `💬 Private DM Auto-AI: <b>${cmd === 'dmaion' ? '🟢 ON' : '⚪ OFF'}</b>`, parse_mode: 'HTML' });
      return;
    }

    if (cmd === 'dminbox' && owner && isPrivate) {
      const iv = await renderDmInboxInteractive();
      await api.sendMessage({ chat_id: chatId, text: iv.text, parse_mode: 'HTML', reply_markup: iv.reply_markup });
      return;
    }

    if ((cmd === 'dmuser' || cmd === 'dmreply') && owner && arg) {
      const [tidStr, ...rest] = arg.split(/\s+/);
      const tid = Number(tidStr);
      const body = rest.join(' ').trim();
      if (tid > 0 && body) {
        try {
          await api.sendMessage({ chat_id: tid, text: body, parse_mode: 'HTML' });
          await api.sendMessage({ chat_id: chatId, text: `✅ Sent DM to <code>${tid}</code>.`, parse_mode: 'HTML' });
        } catch (e) {
          await api.sendMessage({ chat_id: chatId, text: `❌ DM failed: ${escapeHtml(e?.message || 'blocked')}`, parse_mode: 'HTML' });
        }
      }
      return;
    }

    if (cmd === 'blast' && owner && isPrivate) {
      if (!msg.reply_to_message) {
        await api.sendMessage({ chat_id: chatId, text: '🚀 Reply to any message/media in DM with <code>/blast</code> to post to all approved groups!', parse_mode: 'HTML' });
        return;
      }
      await runQuickGroupPromoBlast(chatId, chatId, msg.reply_to_message.message_id);
      return;
    }

    if (cmd === 'broadcast' && owner && isPrivate) {
      if (!msg.reply_to_message) {
        await api.sendMessage({ chat_id: chatId, text: 'Reply to the message or media with /broadcast to send it to active DM contacts.' });
        return;
      }
      await tasks.enqueue('broadcast_chunk', {
        fromChatId: chatId,
        messageId: msg.reply_to_message.message_id,
        offset: 0,
        sent: 0,
        failed: 0,
        ownerId: userId,
      });
      await api.sendMessage({ chat_id: chatId, text: '📢 <b>Serverless DM Broadcast Started!</b> Chunks of 20 users mein safely send hoga.', parse_mode: 'HTML' });
      return;
    }

    // ── PHASE 5 (Files 47-50): /pin, /unpin, /unpinall, Group AI Personality shortcuts & /leavegroup confirm ──
    if ((cmd === 'pin' || cmd === 'unpin' || cmd === 'unpinall') && !isPrivate && admin) {
      if (cmd === 'unpinall') {
        await api.unpinAllChatMessages({ chat_id: chatId }).catch(() => {});
        await sendTempReply(chatId, '📌 Unpinned all messages in this chat.', { threadId, deleteAfterSec: 10 });
      } else if (!msg.reply_to_message?.message_id) {
        await sendTempReply(chatId, `📌 Please reply to the message you want to ${cmd}.`, { threadId, deleteAfterSec: 10 });
      } else if (cmd === 'pin') {
        await api.pinChatMessage({ chat_id: chatId, message_id: msg.reply_to_message.message_id, disable_notification: arg.toLowerCase() !== 'loud' }).catch(() => {});
        await sendTempReply(chatId, '📌 Message pinned!', { threadId, deleteAfterSec: 8 });
      } else {
        await api.unpinChatMessage({ chat_id: chatId, message_id: msg.reply_to_message.message_id }).catch(() => {});
        await sendTempReply(chatId, '📌 Message unpinned!', { threadId, deleteAfterSec: 8 });
      }
      return;
    }

    if (['flirtmode', 'ultraflirtmode', 'roastmode', 'groupchatty', 'neutralmode'].includes(cmd) && !isPrivate && owner) {
      const modeVal = cmd === 'neutralmode' ? 'neutral' : cmd;
      await setGroupSetting(chatId, 'ai_personality', modeVal);
      await sendTempReply(chatId, `🎭 Group AI Personality switched to: <b>${modeVal.toUpperCase()}</b> ✨`, { threadId });
      return;
    }

    // ── PHASE 4 (Files 31-40) EXACT INTERACTIVE COMMANDS ──
    if (cmd === 'canceldeleteown' && owner) {
      await clearPhase4Wizards(userId);
      await api.sendMessage({ chat_id: chatId, text: '✅ Cancelled /deleteown mode.' });
      return;
    }
    if (cmd === 'deleteown' && owner) {
      if (arg) await executeDeleteOwnByLink(chatId, arg);
      else await startDeleteOwnWizard(userId, chatId);
      return;
    }
    if (cmd === 'deluser' && !isPrivate && (owner || admin)) {
      const rep = msg.reply_to_message;
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
      if (rep?.message_id) await api.deleteMessage({ chat_id: chatId, message_id: rep.message_id }).catch(() => {});
      const cnt = Math.max(1, Math.min(200, Number(arg || 20)));
      if (owner) {
        const res = await workerTopicDelete({ chat_id: chatId, chat_title: msg.chat.title || String(chatId), topic_id: threadId || null, mode: 'count', count: cnt, label: `DELUSER ${cnt}`, async_run: true, notify_dm: true });
        await sendTempReply(chatId, res.ok ? `🧹 Railway Telethon cleaning last <code>${cnt}</code> msgs...` : `🧹 Deleted replied message.`, { threadId, deleteAfterSec: 8 });
      }
      return;
    }
    if (cmd === 'dmreport' && owner && isPrivate) {
      const rv = await renderExactDmReportStudio(userId, 0);
      await api.sendMessage({ chat_id: chatId, text: rv.text, parse_mode: 'HTML', reply_markup: rv.reply_markup });
      return;
    }
    if ((cmd === 'recoverstarts' || cmd === 'scandmstarts') && owner && isPrivate) {
      const dv = await renderDmRescuerPanel();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup });
      return;
    }
    if (cmd === 'drippractice' && owner && isPrivate) {
      const drv = await renderExactDripPracticeMenu();
      await api.sendMessage({ chat_id: chatId, text: drv.text, parse_mode: 'HTML', reply_markup: drv.reply_markup });
      return;
    }

    // ── PHASE 8 (Files 71-80): /ownerai Studio & /personalmute DM Studio ──
    if (cmd === 'ownerai' && owner) {
      const ov = await renderOwnerAiPanel();
      await api.sendMessage({ chat_id: chatId, text: ov.text, parse_mode: 'HTML', reply_markup: ov.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'personalmute' && owner && isPrivate) {
      const pv = await renderPersonalMuteStudio(0);
      await api.sendMessage({ chat_id: chatId, text: pv.text, parse_mode: 'HTML', reply_markup: pv.reply_markup });
      return;
    }

    // ── PHASE 10 (Files 91-100): /quizcard Studio, /quizreader Studio & /roast ──
    if (cmd === 'quizcard' && owner) {
      const qcv = await renderQuizCardStudio('group');
      await api.sendMessage({ chat_id: chatId, text: qcv.text, parse_mode: 'HTML', reply_markup: qcv.reply_markup });
      return;
    }
    if (cmd === 'quizreader' && owner) {
      const qrv = await renderQuizReaderStudio(chatId, threadId, msg.chat.title || '');
      await api.sendMessage({ chat_id: chatId, text: qrv.text, parse_mode: 'HTML', reply_markup: qrv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'roast' && !isPrivate) {
      await handleFriendlyRoast(msg);
      return;
    }

    // ── PHASE 11 (Files 101-110): /destinations, /sendfile, /sendingon|off, /senttext, /sentcard, /sentstop ──
    if (cmd === 'destinations' && owner) {
      if (!isPrivate && arg.toLowerCase().startsWith('add')) {
        await addDestination(chatId, threadId, msg.chat.title || String(chatId));
        await sendTempReply(chatId, `📌 Bound <b>${escapeHtml(msg.chat.title || String(chatId))}</b> (Topic <code>${threadId || 'General'}</code>) as Sendfile destination!`, { threadId });
        return;
      }
      const list = await listDestinations();
      const lines = list.map((d, i) => `${i + 1}. <b>${escapeHtml(d.title)}</b> (<code>${d.chatId}</code> · Topic <code>${d.threadId || 'General'}</code>)`);
      await api.sendMessage({
        chat_id: chatId,
        text: `📌 <b>SAVED SENDFILE DESTINATIONS (${list.length})</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n') || '<i>None</i>'}\n\n<i>Run <code>/destinations add</code> inside any group/topic to bind it.</i>`,
        parse_mode: 'HTML',
        ...(threadId ? { message_thread_id: threadId } : {}),
      });
      return;
    }
    if ((cmd === 'sendfile' || cmd === 'sendingon' || cmd === 'sendingoff') && owner && isPrivate) {
      if (cmd === 'sendingon') await kv.set(`elisha:sf_sending_on:${userId}`, true, { ttl: 1800 }).catch(() => {});
      if (cmd === 'sendingoff') await clearPhase11Wizards(userId);
      const sfv = await renderSendfileStudio(userId);
      await api.sendMessage({ chat_id: chatId, text: sfv.text, parse_mode: 'HTML', reply_markup: sfv.reply_markup });
      return;
    }
    if ((cmd === 'senttext' || cmd === 'sentcard') && owner && isPrivate) {
      const sv = await renderSentDestinationPicker(cmd === 'sentcard' ? 'card' : 'text');
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup });
      return;
    }
    if (cmd === 'sentstop' && owner) {
      await clearPhase11Wizards(userId);
      await api.sendMessage({ chat_id: chatId, text: '⏹️ Stopped active /senttext / /sendfile session.' });
      return;
    }

    // ── PHASE 12 (Files 111-120): Sticker Silence v91, Topic Sticker Delete, Sticker Ban Manager & Sticker Studio ──
    if (cmd === 'stickersilence' && !isPrivate && (owner || admin)) {
      const sv = await renderStickerSilencePanel(chatId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'stickerdelete' && !isPrivate && (owner || admin)) {
      const sv = await renderTopicStickerDeletePanel(chatId, threadId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: sv.text, parse_mode: 'HTML', reply_markup: sv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'stickerban' && !isPrivate && (owner || admin)) {
      const sbv = await renderExactStickerBanPro(chatId, 'all', 0);
      await api.sendMessage({ chat_id: chatId, text: sbv.text, parse_mode: 'HTML', reply_markup: sbv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if ((cmd === 'sticker' || cmd === 'stickerstudio') && owner) {
      const stv = await renderStickerStudioLauncher();
      await api.sendMessage({ chat_id: chatId, text: stv.text, parse_mode: 'HTML', reply_markup: stv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'reactions' && isPrivate && owner) {
      const gv = await renderExactSrxGlobalHub(0);
      await api.sendMessage({ chat_id: chatId, text: gv.text, parse_mode: 'HTML', reply_markup: gv.reply_markup });
      return;
    }

    // ── PHASE 13 (Files 121-130) COMMANDS ──
    if ((cmd === 'tagsettings' || cmd === 'tagstatus') && owner) {
      const tbv = await renderTagBlastSettings();
      await api.sendMessage({ chat_id: chatId, text: tbv.text, parse_mode: 'HTML', reply_markup: tbv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'stoptag' && (owner || admin)) {
      await setTagStopFlag(chatId, true);
      await sendTempReply(chatId, '🛑 Stopped active Tag Blast in this chat.', { threadId, deleteAfterSec: 10 });
      return;
    }
    if (cmd === 'tagmention' && owner) {
      const low = arg.toLowerCase();
      if (low === 'on' || low === 'off') {
        await setTagMentionEnabled(low === 'on');
      }
      const cur = await getTagMentionEnabled();
      await api.sendMessage({ chat_id: chatId, text: `🔔 <b>Tag Mention AI (Musaddik alerts):</b> ${cur ? '🟢 ON' : '⚪ OFF'}\nToggle: <code>/tagmention on</code> · <code>/tagmention off</code>`, parse_mode: 'HTML' });
      return;
    }
    if (cmd === 'cancelreply' && owner) {
      await clearPhase13Wizards(userId);
      await api.sendMessage({ chat_id: chatId, text: '✅ Cancelled pending Tag Mention reply.' });
      return;
    }
    if (cmd === 'topicautodelete' && !isPrivate && admin) {
      const tadv = await renderExactAutoDeletionPanel(chatId, threadId);
      await api.sendMessage({ chat_id: chatId, text: tadv.text, parse_mode: 'HTML', reply_markup: tadv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'topicinspect' && !isPrivate && (owner || admin)) {
      const repTxt = await renderTopicInspectReport(chatId, threadId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: repTxt, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if ((cmd === 'totalsilenceon' || cmd === 'totalsilenceoff') && !isPrivate && (owner || admin)) {
      const on = cmd === 'totalsilenceon';
      await safeRun(db.insert(totalSilenceSettings).values({ chatId, enabled: on, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: on, updatedAt: nowSec() } }));
      await sendTempReply(chatId, on ? '🤐 <b>Total Silence ON!</b> Only Owner/Admins &amp; exempted members may speak.' : '🔊 <b>Total Silence OFF!</b> Chat reopened.', { threadId });
      return;
    }
    if (cmd === 'voice' || cmd === 'elishavoice') {
      const vv = await renderExactVoiceStudioV59(userId, owner);
      await api.sendMessage({ chat_id: chatId, text: vv.text, parse_mode: 'HTML', reply_markup: vv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'clearwarns' && !isPrivate && admin) {
      const tu = getRealReplyUser(msg);
      const tid = tu?.id || (arg.split(/\s+/)[0]?.match(/^\d+$/) ? Number(arg.split(/\s+/)[0]) : 0);
      if (tid) {
        await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, tid))));
        await sendTempReply(chatId, `🧹 Cleared all warnings for <code>${tid}</code>.`, { threadId });
      }
      return;
    }
    if (cmd === 'warnlimit' && !isPrivate && admin) {
      const lim = Math.max(2, Math.min(15, Number(arg || 5)));
      await setGroupSetting(chatId, 'warn_limit', String(lim));
      await sendTempReply(chatId, `⚠️ Group warning limit set to <code>${lim}</code>.`, { threadId });
      return;
    }

    if (cmd === 'premiumui' && owner && isPrivate) {
      const pu = await renderPremiumUiStudio();
      await api.sendMessage({ chat_id: chatId, text: pu.text, parse_mode: 'HTML', reply_markup: pu.reply_markup });
      return;
    }

    // ── PHASE 14 (Files 131-138 — FINAL PHASE) COMMANDS ──
    if (['wh', 'w', 'burn', 'bwh', 'wburn', 'anon', 'awh', 'aburn', 'anonburn', 'twh', 'wh_help', 'wh_cancel', 'wh_unblock'].includes(cmd)) {
      await handleWhisperDmGroupCommand(cmd, arg, msg);
      return;
    }
    if ((cmd === 'wordsticker' || cmd === 'wstrigger') && !isPrivate && (owner || admin)) {
      const wv = await renderExactWordStickerPro(chatId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: wv.text, parse_mode: 'HTML', reply_markup: wv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'yakeenannouncement' && owner && isPrivate) {
      const yv = await renderExactYakeenAnnouncerHome();
      await api.sendMessage({ chat_id: chatId, text: yv.text, parse_mode: 'HTML', reply_markup: yv.reply_markup });
      return;
    }
    if (cmd === 'yptlist' && owner) {
      const yptTxt = await renderYptListText();
      await api.sendMessage({ chat_id: chatId, text: yptTxt, parse_mode: 'HTML', ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'ypt') {
      const tot = await registerYptUser(msg.from);
      await sendTempReply(chatId, `✅ Registered for <b>ELISHA YPT Study Group</b>! Total registered scholars: <code>${tot || 1}</code> 🔥`, { threadId, deleteAfterSec: 15 });
      return;
    }

    if (cmd === 'uistudio' && (owner || admin)) {
      const uv = await renderGroupUiCustomizer(isPrivate ? 0 : chatId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: uv.text, parse_mode: 'HTML', reply_markup: uv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }

    // ── UI CLONE PHASE 8: Multi-Batch Planners, Doubt Solver Pro Control Center & /dsadd ──
    if (['rts', 'nrts', 'yakeen3', 'yakeen4', 'abhiyaan700', 'batchplanner'].includes(cmd)) {
      const bKey = cmd === 'nrts' || cmd === 'batchplanner' ? 'rts' : cmd;
      const bv = renderExactBatchPlanner(bKey, 'next');
      await api.sendMessage({ chat_id: chatId, text: bv.text, parse_mode: 'HTML', reply_markup: bv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'doubtsolver' && owner) {
      const dv = await renderExactDoubtSolverPanel();
      await api.sendMessage({ chat_id: chatId, text: dv.text, parse_mode: 'HTML', reply_markup: dv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if (cmd === 'dsadd' && !isPrivate && (owner || admin)) {
      await addDoubtSolverTargetSlot(chatId, threadId, msg.chat.title || String(chatId));
      await sendTempReply(chatId, `🧠 <b>Doubt Solver Active!</b> Added <b>${escapeHtml(msg.chat.title || String(chatId))}</b> (Topic <code>${threadId || 'General'}</code>).`, { threadId });
      return;
    }

    // ── UI CLONE PHASE 6: Exact Reaction Lock Pro v112.1 Commands ──
    if (cmd === 'reactionlock' && !isPrivate && owner) {
      const rlv = await renderExactReactionLockPanel(chatId, msg.chat.title || 'Group');
      await api.sendMessage({ chat_id: chatId, text: rlv.text, parse_mode: 'HTML', reply_markup: rlv.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
      return;
    }
    if ((cmd === 'reactionlockall' || cmd === 'reactionunlock') && !isPrivate && owner) {
      const c = await getReactionLockCfg(chatId);
      c.membersLocked = cmd === 'reactionlockall';
      if (cmd === 'reactionunlock') c.adminsLocked = false;
      await kv.set(`elisha:rl_v112_cfg:${chatId}`, c).catch(() => {});
      await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
      await sendTempReply(chatId, cmd === 'reactionlockall' ? '🔒 Reaction Lock ON (Silent Instant).' : '🔓 Reaction Lock OFF.', { threadId, deleteAfterSec: 4 });
      return;
    }

    // ── PHASE 5: Remaining 100% Curated Commands ──
    if (await handlePhase5Command(cmd, arg, msg, { owner, admin, isPrivate })) return;
    // ── Custom Group Personal Commands (`/settings -> More Settings -> Personal Commands`) ──
    if (!isPrivate) {
      const customReply = await lookupCustomGroupCommand(chatId, cmd);
      if (customReply) {
        await api.sendMessage({ chat_id: chatId, text: customReply, parse_mode: 'HTML', reply_to_message_id: msg.message_id, ...(threadId ? { message_thread_id: threadId } : {}) }).catch(() => {});
      }
    }
    return;
  }

  // More Settings & Easy Buttons Wizards
  if (await tryConsumePersonalMuteWizard(msg)) return;
  if (await tryConsumeFontTextWizard(msg)) return;
  if (await tryConsumePhase4Wizard(msg)) return;
  if (await tryConsumeAdvSettingsWizard(msg)) return;
  if (isPrivate) {
    const consumed = await tryConsumeEasyBtnInput(msg);
    if (consumed) return;
  }

  // Record non-owner private DM into Owner DM Inbox + check DM_AI_ENABLED
  if (isPrivate && !(await isOwner(userId))) {
    const inbox = (await kv.get('elisha:owner_dm_inbox').catch(() => null)) || [];
    inbox.unshift({ uid: userId, name: msg.from?.first_name || 'User', text: safeSlice(text, 200), ts: nowSec() });
    await kv.set('elisha:owner_dm_inbox', inbox.slice(0, 40)).catch(() => {});
    if ((await getEnv('DM_AI_ENABLED', '1')) === '0') return;
  }

  // Smart Organic Group Reactions (non-blocking)
  if (!isPrivate) {
    await maybeReactToGroupMessage(msg).catch(() => {});
  }

  // Exact `elisha pin` & `elisha unpin` for ALL Group Admins (from group_pin.py!)
  if (!isPrivate) {
    const lowPin = text.trim().toLowerCase();
    if (lowPin === 'elisha pin' || lowPin === 'elisha unpin') {
      if (!(await isChatAdmin(chatId, userId))) {
        await sendTempReply(chatId, '⛔ Only group admins can use this command.', { threadId, deleteAfterSec: 8 });
        return;
      }
      if (!msg.reply_to_message?.message_id) {
        await sendTempReply(chatId, '📌 Please reply to the message you want to pin/unpin.', { threadId, deleteAfterSec: 8 });
        return;
      }
      if (lowPin === 'elisha pin') {
        await api.pinChatMessage({ chat_id: chatId, message_id: msg.reply_to_message.message_id, disable_notification: true }).catch(() => {});
        await sendTempReply(chatId, '📌 Message pinned!', { threadId, deleteAfterSec: 6 });
      } else {
        await api.unpinChatMessage({ chat_id: chatId, message_id: msg.reply_to_message.message_id }).catch(() => {});
        await sendTempReply(chatId, '📌 Message unpinned!', { threadId, deleteAfterSec: 6 });
      }
      return;
    }
  }

  // Per-member Owner sticker control (`Elisha sticker off / on`)
  if (!isPrivate && (await tryHandleMemberStickerPhrase(msg))) return;

  // Owner Natural-Language Moderation & Action Engine (0ms fast Hinglish+English parser!)
  if (!isPrivate && (await tryHandleOwnerNlAction(msg))) return;

  // Natural Hinglish/English Group-to-DM Anonymous Forwarder (v104.1)
  if (!isPrivate && (await maybeHandleNaturalDmForward(msg))) return;

  // Smart Same-Group Invite Link Auto-Reply (File #133)
  if (!isPrivate && (await tryAutoReplySameGroupLink(msg))) return;

  // Tag Mention AI when someone mentions Musaddik in group (File #122)
  if (!isPrivate && (await maybeHandleTagMention(msg))) return;

  // Natural Group AI trigger (respects Group AI ON/OFF, Unicode NFKD normalization & 5 Personalities!)
  let groupPers = 'neutral';
  if (!isPrivate) {
    const modes=await getGroupAiModes(chatId);
    if (!modes.text) return;
    groupPers=groupAiPersonality(modes);
  }
  const normText = text.normalize('NFKD');
  const triggered = isPrivate || /\belisha\b/i.test(normText) || Boolean(msg.reply_to_message?.from?.is_bot) || await shouldJumpIn(msg);
  if (triggered && text.length >= 2) {
    await api.sendChatAction({ chat_id: chatId, action: 'typing', ...(threadId ? { message_thread_id: threadId } : {}) }).catch(() => {});
    const thTag = isPrivate ? (await getUserThreads(userId)).active : '';
    const aiMode = isPrivate && (await isOwner(userId)) ? 'dm_owner' : 'group';
    const res = await askElishaAi({ chatId, userName: msg.from?.first_name || 'Friend', prompt: text, mode: aiMode, threadTag: thTag, personality: groupPers });
    if (res && res.text) {
      await sendPackAwareAnswer(msg, {
        chat_id: chatId,
        text: res.text,
        reply_to_message_id: msg.message_id,
        ...(threadId ? { message_thread_id: threadId } : {}),
      }).catch(() => {});
    }
  }
}

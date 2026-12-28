import { protectUpdate } from '../lib/runtime_ready.js';
import { handleInlinePrivacyCallback } from '../lib/native_inline_privacy.js';
import { handleAlertTimingCallback } from '../lib/autoquiz_alert_settings.js';
import { handleGroupUiCallback } from '../lib/group_ui.js';
import { handleNativeInlineCallback } from '../lib/native_inline.js';
import { handleThreadCallback } from '../lib/native_threads.js';
import { handleNativeControlCallback } from '../lib/native_controls.js';
import { allowAdvancedBlockCallback } from '../lib/advanced_block_gate.js';
import { enforceToggleLock, advToggleIsTurningOn } from '../lib/settings_rbac.js';
import { isSettingsCallback, extractSettingsGroupId, getSettingsActorRole, getAccessibleSettingsGroups, NO_ACCESS_ALERT } from '../lib/settings_rbac.js';
import { GroupRepository } from '../lib/core_repositories.js';
import { botAccessCallback } from '../lib/bot_access.js';
import { isPowerEnabled } from '../lib/power.js';
import { handleStudyPdfCallback } from '../lib/study_pdf.js';
import { reviewPayment } from '../lib/miniapp_payments.js';
import { db, kv } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq } from 'sdk/db';
import {
  groups,
  totalSilenceSettings,
  bioLinkSettings,
  memberStickerSettings,
  allDayQuizConfigs,
  whispers,
  quietModeSettings,
  bannedWords,
  bannedStickers,
  wordTriggers,
  users,
} from '../schema.js';
import {
  PRIMARY_OWNER_ID,
  canManageGroupSettings,
  escapeHtml,
  getGroupSetting,
  getGroupSettingsMap,
  parseBoolSetting,
  isChatAdmin,
  isOwner,
  nowSec,
  safeRun,
  safeSlice,
  setGroupSetting,
} from '../lib/config.js';
import { getQbSummary, pickRandomQuestion, renderLeaderboard, renderRichestBoard, sendQuestionPoll } from '../lib/quiz_engine.js';
import { clearEasyBtnWizard, handleEasyButtonsCallback } from '../lib/easy_buttons.js';
import { handleHelpCallback } from '../lib/help_center.js';
import { handleFontCallback } from '../lib/font_studio.js';
import { handleYakeenCallback } from '../lib/yakeen_planner.js';
import { handleStudyTrackerCallback } from '../lib/study_tracker.js';
import { handleVideoStoryCallback } from '../lib/video_story.js';
import { renderSmartReactionsPanel } from '../lib/smart_reactions.js';
import { handleFirst3Callback, handlePromoCallback, renderInteractivePromoHub } from '../lib/group_extras.js';
import { handlePhase5Callback, isSilentlyBlocked, renderSilentBlocklistView } from '../lib/owner_tools.js';
import { handleApprovePermsCallback } from '../lib/approve_perms.js';
import { handlePhase1Callback } from '../lib/phase1_studios.js';
import { handlePhase4Callback, renderDripPracticeStudio } from '../lib/phase4_studios.js';
import { handlePhase6Callback } from '../lib/phase6_studios.js';
import { handlePhase7Callback } from '../lib/phase7_studios.js';
import { handlePhase8Callback } from '../lib/phase8_studios.js';
import { handlePhase9Callback } from '../lib/phase9_studios.js';
import { handlePhase10Callback } from '../lib/phase10_studios.js';
import { handlePhase11Callback } from '../lib/phase11_studios.js';
import { handlePhase12Callback } from '../lib/phase12_studios.js';
import { handlePhase13Callback } from '../lib/phase13_studios.js';
import { handlePhase14Callback, renderYakeenAnnouncerProStudio } from '../lib/phase14_studios.js';
import { handlePremiumUiCallback } from '../lib/premium_ui_v102.js';
import { handleUiCloneP1SettingsCallback } from '../lib/ui_clone_p1_settings.js';
import { handleDeepP1Callback, handleCustomizerPopup } from '../lib/deep_p1_settings_live.js';
import { handleDeepP2LibraryCallback } from '../lib/deep_p2_library_pro.js';
import { handleDeepP3QuizCallback } from '../lib/deep_p3_quiz_deep.js';
import { handleDeepP4ManualDelCallback } from '../lib/deep_p4_manual_del.js';
import { handleDeepP5JoinReqCallback } from '../lib/deep_p5_joinreq_intel.js';
import { handleDeepP6GuardVaultCallback } from '../lib/deep_p6_guard_vault.js';
import { handleDeepP7Callback } from '../lib/deep_p7_books_fwd_inline.js';
import { handleDeepP8Callback } from '../lib/deep_p8_native_typewriter.js';
import { handleDeepP9Callback } from '../lib/deep_p9_profile_sched_pmd.js';
import { handleDeepP10FinalCallback } from '../lib/deep_p10_rebrand_final.js';
import { handleLinkTypeRulesCallback } from '../lib/phase4/link_type_rules.js';
import { handleGuardAction, handleGuardSettings } from '../lib/phase4/antispam_controls.js';
import { handleBanWordsCallback } from '../lib/phase4/ban_words.js';
import { handleBioCallback } from '../lib/phase4/bio_link_detector.js';
import { handleSmartModerationCallback } from '../lib/phase4/smart_moderation.js';
import { handleWarningSettings } from '../lib/phase4/warnings.js';
import { renderExactAntiSpamHome } from '../lib/ui_clone_p1_settings.js';
import { handleStudioCallback } from '../lib/menu_pro_studio.js';
import { handleUiCloneP4Callback } from '../lib/ui_clone_p4_help_ui.js';
import { handleUiCloneP5QuizCallback } from '../lib/ui_clone_p5_quiz_studios.js';
import { handleMemberCaptcha, handleUiCloneP6ModCallback } from '../lib/ui_clone_p6_mod_panels.js';
import { handleUiCloneP7BroadcastCallback } from '../lib/ui_clone_p7_broadcast.js';
import { handleUiCloneP8PlannersCallback } from '../lib/ui_clone_p8_planners.js';
import { handleUiCloneP9AdvancedCallback } from '../lib/ui_clone_p9_advanced.js';
import { handleUiCloneP10AuditCallback } from '../lib/ui_clone_p10_audit.js';
import {
  handleOwnerStudiosCallback,
  renderAllDayQuizStudio,
  renderChatAutomationDeck,
  renderManualSendGroupPicker,
  renderPollStudioGroupPicker,
} from '../lib/owner_studios.js';
import { handleHvqCallback } from '../lib/join_verify.js';
import {
  buildProMenuView,
  hasMenuAccess,
  grantMenuAccess,
  renderGuardsSummaryView,
  renderGroupAutoDeleteMuteHub,
  renderMenuLibrarySubjectsView,
  renderMenuLiveIntelView,
  renderMenuLiveQuizView,
  renderMenuQuizGenerationView,
  renderMenuQuizPollsHubView,
  renderMenuStatsHubView,
  renderOwnerCockpitView,
  sendContactOwnerReply,
} from '../lib/menu_pro.js';
import {
  hydrateAdvSettings,
  renderDmSettingsGroupPicker,
  renderExactGroupSettingsPanel,
  renderMoreSettingsPage,
  applyLiveGroupPermissions,
  freeAllChupLockedUsers,
  LINK_TYPE_ITEMS,
  renderSettingsSubPanel,
  setAdvSettingsWizard,
} from '../lib/settings_ui.js';
import { workerPing, workerScanDeleted, workerTopicDelete } from '../lib/worker_client.js';

async function safeEdit(cq, text, reply_markup) {
  try {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text,
      parse_mode: 'HTML',
      reply_markup,
      disable_web_page_preview: true,
    });
  } catch {
    // unchanged
  }
}

const CYCLE_TABLES = {
  flood: [0, 5, 8, 12, 18],
  max_length: [0, 120, 250, 500, 1000],
  min_length: [0, 2, 5, 10],
  max_mentions: [0, 3, 5, 8],
  max_hashtags: [0, 3, 5, 8],
  warn_limit: [3, 5, 7, 10],
  admin_call_cooldown: [30, 60, 120, 300],
  adult_media_action: ['delete', 'mute', 'ban'],
};

async function handleUpdate (cq) {
  if (!await isPowerEnabled()) return;
  if (typeof cq.id !== 'string' || !cq.from?.id) return;
  if (typeof cq.data !== 'string' || !cq.data) { await acknowledge(cq); return; }
  const data = cq.data;
  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);

  if (await isSilentlyBlocked(uid)) { await acknowledge(cq); return; }
  if (cq.inline_message_id) {
    if (await handleNativeInlineCallback(cq) || await handleInlinePrivacyCallback(cq)) return;
    await acknowledge(cq);
    return;
  }
  if (!cq.message?.chat?.id || !cq.message.message_id || cq.message.date === 0) {
    await acknowledge(cq);
    return;
  }
  if (await handleStudyPdfCallback(cq)) return;
  if (await handleNativeControlCallback(cq)) return;
  if (await handleGroupUiCallback(cq)) return;
  if (await handleCustomizerPopup(cq)) return;
  if (!await allowAdvancedBlockCallback(cq)) return;
  if (await botAccessCallback(cq)) return;
  if (/^adv:-?\d+:(?:toggle|perm):bio_link_detector$/.test(data)) {
    const cid = Number(data.split(':')[1]);
    if (!await canManageGroupSettings(cid, uid)) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    const cur = await db.select().from(bioLinkSettings).where(eq(bioLinkSettings.chatId, cid)).get();
    const enabled = !cur?.enabled;
    if (!await enforceToggleLock(cq, cid, 'adv:bio_link_detector', 'Bio Link Detector', enabled)) return;
    const patch = { enabled, updatedAt: nowSec() };
    await db.insert(bioLinkSettings).values({ chatId: cid, ...patch }).onConflictDoUpdate({ target: bioLinkSettings.chatId, set: patch }).run();
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🧬 Bio Link Detector ${enabled ? 'ON 🟢' : 'OFF 🔴'} for this group.` }).catch(() => {});
    const panel = await renderMoreSettingsPage(cid, 'checks');
    await safeEdit(cq, panel.text, panel.reply_markup);
    return;
  }
  if (isSettingsCallback(data) && !owner) {
    const gid = extractSettingsGroupId(data);
    const allowed = gid !== null
      ? await getSettingsActorRole(gid, uid)
      : (await getAccessibleSettingsGroups(uid, await new GroupRepository().list_approved())).length > 0;
    if (!allowed) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
  }
  if (/^elisha_inert_(?:yakeen|nrts)$/.test(data)) {
    try { await api.answerCallbackQuery({callback_query_id:cq.id}); }
    catch (error) {
      if (!/too old|query id is invalid/i.test(String(error.message || error))) throw error;
    }
    return;
  }
  if (!data.startsWith('ebtn:')) {
    await clearEasyBtnWizard(uid);
  }

  if (data === 'start_open_menu') {
    if (['group','supergroup'].includes(cq.message?.chat?.type)) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: "Please use /start in the bot's private chat.", show_alert: true });
      return;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id });
    if (!(await hasMenuAccess(uid))) {
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔒 Menu access is restricted. Please contact the bot owner.' });
      return;
    }
    const view = await buildProMenuView(owner);
    await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id,
      text: '╭──────────────────────────╮\n│      ✦ <b>ELISHA</b> ✦          │\n│        <b>QUIZ BOT</b>          │\n│   <code>SMART • SIMPLE • FAST</code>   │\n╰──────────────────────────╯\n\n<b>Choose an option:</b>',
      parse_mode: 'HTML', reply_markup: view.reply_markup });
    return;
  }

  // 1. /start buttons: Contact Owner & Interactive Help Center
  if (data === 'contact_owner') {
    await sendContactOwnerReply(cq);
    return;
  }
  if (data === 'start_help_commands' || data.startsWith('elhelp:')) {
    await handleHelpCallback(cq);
    return;
  }
  if (data.startsWith('fnt:') || data.startsWith('fnt51:')) {
    await handleFontCallback(cq);
    return;
  }
  if (data === 'ykpro:home' && owner && cq.message?.chat?.type === 'private') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const yv = await renderYakeenAnnouncerProStudio();
    await safeEdit(cq, yv.text, yv.reply_markup);
    return;
  }
  if (data.startsWith('yk:') || data === 'ykpro:home') {
    await handleYakeenCallback(cq);
    return;
  }
  if (data.startsWith('st:') || data.startsWith('study:')) {
    await handleStudyTrackerCallback(cq);
    return;
  }
  if (data.startsWith('vs:')) {
    await handleVideoStoryCallback(cq);
    return;
  }
  if (data.startsWith('first3:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⚡ This old First-3 drop has closed — use /first3 for a fresh drop!', show_alert: true }).catch(() => {});
    return;
  }
  if (data === 'leavegroup_cancel' && owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
    await safeEdit(cq, '✅ Leave group cancelled.', undefined);
    return;
  }
  if (data.startsWith('leavegroup_confirm:') && owner) {
    const tid = Number(data.split(':')[1] || 0);
    if (tid) {
      await api.leaveChat({ chat_id: tid }).catch(() => {});
      await safeRun(db.delete(groups).where(eq(groups.id, tid)));
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Left group 🚪' }).catch(() => {});
    await safeEdit(cq, `🚪 Left group <code>${tid}</code> cleanly.`, undefined);
    return;
  }
  if (data.startsWith('f3:')) {
    await handleFirst3Callback(cq);
    return;
  }
  if (data.startsWith('cap:')) {
    await handleMemberCaptcha(cq);
    return;
  }
  if (await handleGuardAction(cq) || await handleBanWordsCallback(cq) ||
      await handleBioCallback(cq) || await handleSmartModerationCallback(cq)) return;
  if (await handlePhase9Callback(cq)) return;
  if (await handlePhase10Callback(cq)) return;
  if (await handlePhase11Callback(cq)) return;
  if (await handlePhase12Callback(cq)) return;
  if (data.startsWith('topic_autodelete:') && await handleUiCloneP6ModCallback(cq)) return;
  if (await handlePhase13Callback(cq)) return;
  if (await handlePremiumUiCallback(cq)) return;
  if (await handlePhase14Callback(cq)) return;
  if (data.startsWith('prm:')) {
    await handlePromoCallback(cq);
    return;
  }
  if (data === 'sbl:open' && owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderSilentBlocklistView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data.startsWith('sbl:') || data.startsWith('thr:')) {
    await handlePhase5Callback(cq);
    return;
  }
  if (data.startsWith('co:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Use /paysupport <details> to contact Owner.' }).catch(() => {});
    return;
  }
  if (data.startsWith('upay:')) {
    const [, decision, oid, tidStr] = data.split(':');
    const tid = Number(tidStr || 0);
    if (uid !== PRIMARY_OWNER_ID || !['ok', 'no'].includes(decision) || !oid || !tid) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Invalid payment action or owner.', show_alert: true });
      return;
    }
    const approve = decision === 'ok';
    const result = await reviewPayment(oid, tid, approve);
    if (!result.ok) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: result.error, show_alert: true });
      return;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: approve ? 'Payment approved ✅' : 'Rejected ❌' }).catch(() => {});
    await safeEdit(cq, `${approve ? '✅ APPROVED' : '❌ REJECTED'} Order <code>${escapeHtml(oid)}</code> (User <code>${tid}</code>).`, undefined);
    return;
  }
  if (data.startsWith('aperm:')) {
    await handleApprovePermsCallback(cq);
    return;
  }
  if (await handleDeepP10FinalCallback(cq)) return;
  if (await handleDeepP9Callback(cq)) return;
  if (await handleThreadCallback(cq)) return;
  if (await handleDeepP8Callback(cq)) return;
  if (await handleNativeInlineCallback(cq)) return;
  if (await handleInlinePrivacyCallback(cq)) return;
  if (await handleDeepP7Callback(cq)) return;
  if (await handleDeepP6GuardVaultCallback(cq)) return;
  if (await handleDeepP5JoinReqCallback(cq)) return;
  if (await handleDeepP4ManualDelCallback(cq)) return;
  if (await handleAlertTimingCallback(cq)) return;
  if (await handleDeepP3QuizCallback(cq)) return;
  if (await handleDeepP2LibraryCallback(cq)) return;
  if (await handleUiCloneP5QuizCallback(cq)) return;
  if (await handleUiCloneP6ModCallback(cq)) return;
  if (await handleUiCloneP7BroadcastCallback(cq)) return;
  if (await handleUiCloneP8PlannersCallback(cq)) return;
  if (await handleUiCloneP9AdvancedCallback(cq)) return;
  if (await handleUiCloneP10AuditCallback(cq)) return;
  if (await handleOwnerStudiosCallback(cq)) return;
  if (await handlePhase1Callback(cq)) return;
  if (await handlePhase4Callback(cq)) return;
  if (await handlePhase6Callback(cq)) return;
  if (await handlePhase7Callback(cq)) return;
  if (await handlePhase8Callback(cq)) return;
  if (data.startsWith('sr:')) {
    const [, act, cidStr, tidStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    if (!(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    if (act === 'tog') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'smart_reactions_enabled', '0'), false);
      await setGroupSetting(cid, 'smart_reactions_enabled', cur ? '0' : '1');
    } else if (act === 'top') {
      const cur = parseBoolSetting(await getGroupSetting(cid, `smart_reactions_mute_topic_${tid}`, '0'), false);
      await setGroupSetting(cid, `smart_reactions_mute_topic_${tid}`, cur ? '0' : '1');
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✨' }).catch(() => {});
    const rv = await renderSmartReactionsPanel(cid, cq.message?.chat?.title || 'Group', tid);
    await safeEdit(cq, rv.text, rv.reply_markup);
    return;
  }

  // 2. Join-Request Human Verification Quiz
  if (data.startsWith('hvq:')) {
    await handleHvqCallback(cq);
    return;
  }

  // 3. Easy Buttons & Popup Alerts
  if (data.startsWith('ebtn:') || data.startsWith('ebpop:')) {
    await handleEasyButtonsCallback(cq);
    return;
  }

  // 4. Inline Whisper (Normal, Anon & 1-Time Burn!)
  if (data.startsWith('whisp:')) {
    const wid = data.slice(6);
    const w = await db.select().from(whispers).where(eq(whispers.id, wid)).get().catch(() => null);
    if (!w) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔥 Whisper already burned or expired.', show_alert: true }).catch(() => {});
      return;
    }
    const uname = String(cq.from?.username || '').toLowerCase();
    const target = String(w.targetRef || '').replace(/^@/, '').toLowerCase();
    const isTarget = Boolean(target && (target === uname || target === String(uid)));
    const allowed = uid === w.senderId || isTarget;
    const isBurn = String(w.secretText || '').startsWith('🔥[BURN] ');
    const cleanText = isBurn ? String(w.secretText).slice(9) : String(w.secretText || '');
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: allowed ? safeSlice(isBurn ? `🔥 (Burned after reading)\n${cleanText}` : cleanText, 195) : '🔒 Yeh whisper tumhare liye nahi hai!',
      show_alert: true,
    }).catch(() => {});
    if (isTarget && isBurn) {
      await safeRun(db.delete(whispers).where(eq(whispers.id, wid)));
    }
    return;
  }

  // 4b. Inline Live Quiz Answer (`iqquiz:{qid}:{A|B|C|D}`)
  if (data.startsWith('iqquiz:')) {
    const [, qid, pick] = data.split(':');
    const rec = await kv.get(`iqquiz:${qid}`).catch(() => null);
    if (!rec) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Quiz expired.', show_alert: true }).catch(() => {});
      return;
    }
    const ok = String(pick).toUpperCase() === String(rec.corr).toUpperCase();
    const msgTxt = ok
      ? `✅ Correct! Option ${rec.corr}${rec.exp ? '\n' + rec.exp : ''}`
      : `❌ Wrong! Correct answer is Option ${rec.corr}${rec.exp ? '\n' + rec.exp : ''}`;
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: safeSlice(msgTxt, 195), show_alert: true }).catch(() => {});
    return;
  }

  // 5. Menu access approval by owner
  if (data.startsWith('macc:ok:') && owner) {
    const tid = Number(data.split(':')[2] || 0);
    if (tid > 0) {
      await grantMenuAccess(tid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Approved ✅' }).catch(() => {});
      await safeEdit(cq, `✅ Approved DM <code>/menu</code> access for <code>${tid}</code>.`, undefined);
      await api.sendMessage({ chat_id: tid, text: '✅ Your <code>/menu</code> access has been approved by the Owner! Send /menu now.', parse_mode: 'HTML' }).catch(() => {});
    }
    return;
  }

  if (await handleStudioCallback(cq)) return;

  // 6. EXACT `/menu` (`ELISHA ULTRA PRO HUB`) Callbacks!
  if (data === 'mpro:home' || data === 'el:home') {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed ✨' }).catch(() => {});
    const mv = await buildProMenuView(owner);
    await safeEdit(cq, mv.text, mv.reply_markup);
    return;
  }
  if (data === 'mpro:qstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuLibrarySubjectsView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_quiz_generation') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuQuizGenerationView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mqz:lib') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuLibrarySubjectsView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mqz:drip') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderDripPracticeStudio(0);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_live_quiz') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuLiveQuizView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_quiz_polls') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuQuizPollsHubView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data.startsWith('qrun:')) {
    const sub = data.slice(5);
    const q = await pickRandomQuestion({ subject: sub === 'ALL' ? '' : sub });
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: q ? 'Posting quiz poll...' : 'No question found' }).catch(() => {});
    if (q) await sendQuestionPoll(cq.message.chat.id, q);
    return;
  }
  if (data === 'mpro:pstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderPollStudioGroupPicker(0);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_scheduling') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderAllDayQuizStudio(0);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_stats') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuStatsHubView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mstat:richest') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const txt = await renderRichestBoard();
    await safeEdit(cq, txt, { inline_keyboard: [[{ text: '⬅️ Stats Hub', callback_data: 'menu_stats' }]] });
    return;
  }
  if (data === 'mstat:me') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const u = await db.select().from(users).where(eq(users.id, uid)).get().catch(() => null);
    const acc = u && u.attemptCount > 0 ? Math.round((u.correctCount / u.attemptCount) * 100) : 0;
    await safeEdit(
      cq,
      `🪪 <b>MY QUIZ PROFILE</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Name:</b> ${escapeHtml(cq.from?.first_name || 'Scholar')}\n• <b>Points:</b> <code>${u?.points || 0}</code> · <b>Bonus:</b> <code>${u?.bonusPoints || 0}</code>\n• <b>Accuracy:</b> <code>${acc}%</code> (${u?.correctCount || 0}/${u?.attemptCount || 0})`,
      { inline_keyboard: [[{ text: '⬅️ Stats Hub', callback_data: 'menu_stats' }]] }
    );
    return;
  }
  if (data === 'mpro:intel') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderMenuLiveIntelView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mpro:open_scholars') {
    if (!owner) return;
    await api.answerCallbackQuery({callback_query_id:cq.id});
    const recipients=await db.get('SELECT COUNT(*) AS n FROM scholars_dm_recipients');
    if(!Number(recipients?.n || 0)) {await api.answerCallbackQuery({callback_query_id:cq.id,text:'No registered Scholars DM recipients yet.',show_alert:true});return;}
    const {renderScholarsDmStudio}=await import('../lib/phase11_studios.js');
    const view=await renderScholarsDmStudio();await safeEdit(cq,view.text,view.reply_markup);return;
  }
  if (data === 'mpro:open_promo' || data === 'el:promo') {
    if (!owner) return;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderInteractivePromoHub();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mpro:open_owner_dash') {
    if (!owner) return;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderOwnerCockpitView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'menu_group_mute') {
    if (!owner) return;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderGroupAutoDeleteMuteHub();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mpro:guards') {
    if (!owner) return;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderGuardsSummaryView();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'mpro:guide') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await handleHelpCallback({ ...cq, data: 'elhelp:home' });
    return;
  }
  if (data === 'manual_message_start' && owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderManualSendGroupPicker();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data === 'delete_bot_message' && owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderChatAutomationDeck();
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (['dmrep:p:0', 'menu_premium'].includes(data)) {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const descMap = {
      'dmrep:p:0': '🕵️ <b>DM REPORT &amp; BROADCAST ARCHIVE</b>\n12,301 DM Scholars synced in Serverless DB.\n• <code>/dminbox</code> — Interactive DM Inbox &amp; 1-Tap Reply\n• <code>/videostory</code> — 7-Day DM Video Story Reels\n• Reply to any message with <code>/broadcast</code>',
      'menu_premium': '◆ <b>ELISHA ACADEMY PRO</b>\nLaunch the full Mini App via <code>/app</code> for 19,382+ NEET/JEE questions, 4X Local NCERT Prep Vault &amp; CBT NTA Mock Tests!',
    };
    await safeEdit(cq, descMap[data], { inline_keyboard: [[{ text: '📥 Open DM Inbox', callback_data: 'dmin:ref' }], [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]] });
    return;
  }

  // 7. EXACT `/settings` & `settings_group:{chatId}` & Sub-Sections!
  if (data === 'menu_settings' || data === 'el:groups') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderDmSettingsGroupPicker(uid);
    if (!v) return;
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }
  if (data.startsWith('settings_group:') || data.startsWith('el:grp:')) {
    const cid = Number(data.split(':').pop());
    if (!(await canManageGroupSettings(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin with Change Group Info required!', show_alert: true }).catch(() => {});
      return;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderExactGroupSettingsPanel(cid, owner);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }

  if (await handleUiCloneP4Callback(cq)) return;
  if (await handleLinkTypeRulesCallback(cq) || await handleWarningSettings(cq) ||
      await handleGuardSettings(cq, renderExactAntiSpamHome)) return;
  if (await handleDeepP1Callback(cq)) return;
  if (await handleUiCloneP1SettingsCallback(cq)) return;
  if (data.startsWith('settings_')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const cid = Number(parts[1] || 0);
    if (!cid || !(await canManageGroupSettings(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    const sec = prefix === 'settings_section' ? (parts[2] || 'utility') : prefix.replace('settings_', '');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const v = await renderSettingsSubPanel(sec, cid);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }

  // 8. EXACT `🎮 More Settings` (`adv:{chatId}:page|tog|cycle:...`)!
  if (data.startsWith('adv:')) {
    const parts = data.split(':');
    const cid = Number(parts[1] || 0);
    const act = parts[2];
    if (!cid || !(await canManageGroupSettings(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    if (['pun','dur'].includes(act)) {
      const key = parts[3];
      if (!Object.hasOwn(hydrateAdvSettings({}), key)) {
        await api.answerCallbackQuery({callback_query_id:cq.id,text:'Unknown restriction.',show_alert:true});
        return;
      }
      const raw = await getGroupSettingsMap(cid);
      const choices = act === 'pun' ? ['delete','warn','kick','mute','ban','off'] : [10,30,60,360,720,1440];
      const storeKey = (act === 'pun' ? 'pun_' : 'dur_') + key;
      const current = act === 'pun' ? raw[storeKey] || 'delete' : Number(raw[storeKey] || 30);
      const next = choices[(choices.indexOf(current)+1)%choices.length];
      await setGroupSetting(cid,storeKey,String(next));
      await api.answerCallbackQuery({callback_query_id:cq.id,text:String(next)});
      const page = key.startsWith('media_')?'media':key.startsWith('alpha_')?'alpha':key.startsWith('adult_')?'adult':key==='forwards_allowed'?'forwards':key==='lock_general_topic'?'topic':key.includes('channel')?'channel':'checks';
      const card = await renderMoreSettingsPage(cid,page);
      await safeEdit(cq,card.text,card.reply_markup);
      return;
    }
    if (act === 'page') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const v = await renderMoreSettingsPage(cid, parts[3] || 'home');
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'tog' && parts[3]) {
      const key = parts[3];
      const retPage = parts[4] || 'home';
      const curMap = hydrateAdvSettings(await getGroupSettingsMap(cid));
      const nextVal = !Boolean(curMap[key]);
      if (!await enforceToggleLock(cq, cid, `adv:${key}`, key.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase()), advToggleIsTurningOn(key, nextVal))) return;
      await setGroupSetting(cid, key, nextVal ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key}: ${nextVal ? 'ON' : 'OFF'}` }).catch(() => {});
      const v = retPage.startsWith('sub_')
        ? await renderSettingsSubPanel(retPage.slice(4), cid)
        : await renderMoreSettingsPage(cid, retPage);
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'cycle' && parts[3]) {
      const key = parts[3];
      const retPage = parts[4] || 'home';
      const dbKey = key === 'flood' ? 'flood_limit' : key;
      const curMap = hydrateAdvSettings(await getGroupSettingsMap(cid));
      const list = CYCLE_TABLES[key] || [0, 5, 10];
      const curVal = typeof list[0] === 'string' ? String(curMap[dbKey] || list[0]) : Number(curMap[dbKey] || 0);
      const idx = list.indexOf(curVal);
      const nextVal = list[(idx + 1) % list.length];
      await setGroupSetting(cid, dbKey, String(nextVal));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${dbKey} → ${nextVal || 'OFF'}` }).catch(() => {});
      const v = retPage.startsWith('sub_')
        ? await renderSettingsSubPanel(retPage.slice(4), cid)
        : await renderMoreSettingsPage(cid, retPage);
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'input' && parts[3]) {
      const field = parts[3];
      await setAdvSettingsWizard(uid, { chatId: cid, field });
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const prompts = {
        must_join_channel: 'Send required channel @username or numeric ID. Send 0 to clear.',
        add_words: '🚫 Send banned words separated by commas or new lines (e.g. <code>spam, scam, abuse</code>):',
        add_command: '✈️ Send custom command in format <code>cmdname | reply text</code>:',
        add_magic: '🎭 Send trigger in format <code>keyword | reply text</code>:',
        log_channel: '🧾 Send the Log Channel / Group numeric ID (e.g. <code>-1001234567890</code>):',
        leave_text: '📕 Send custom Leave Message text (use <code>{name}</code> and <code>{group}</code>):',
      };
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `${prompts[field] || 'Send value:'}\n<i>Send /cancel to abort.</i>`, parse_mode: 'HTML' }).catch(() => {});
      return;
    }
    if (act === 'clear' && parts[3]) {
      const target = parts[3];
      let backPg = 'home';
      if (target === 'banned_words') { await safeRun(db.delete(bannedWords).where(eq(bannedWords.chatId, cid))); backPg = 'words'; }
      else if (target === 'custom_commands') { await kv.set(`elisha:grp_custom_cmds:${cid}`, {}).catch(() => {}); backPg = 'commands'; }
      else if (target === 'magic_triggers') { await safeRun(db.delete(wordTriggers).where(eq(wordTriggers.chatId, cid))); backPg = 'magic'; }
      else if (target === 'banned_stickers') { await safeRun(db.delete(bannedStickers).where(eq(bannedStickers.chatId, cid))); backPg = 'stickers'; }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared 🗑' }).catch(() => {});
      const v = await renderMoreSettingsPage(cid, backPg);
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'perm' && parts[3]) {
      const key = parts[3];
      const curMap = hydrateAdvSettings(await getGroupSettingsMap(cid));
      curMap[key] = !Boolean(curMap[key]);
      if (!await enforceToggleLock(cq, cid, `adv:${key}`, key.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase()), advToggleIsTurningOn(key, curMap[key]))) return;
      if (!await applyLiveGroupPermissions(cid, curMap)) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Telegram could not update permissions. Check my admin rights.', show_alert: true });
        return;
      }
      await setGroupSetting(cid, key, curMap[key] ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key.replace('permission_', '').toUpperCase()}: ${curMap[key] ? 'ALLOWED' : 'BLOCKED'}` }).catch(() => {});
      const v = await renderMoreSettingsPage(cid, 'permissions');
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'preset' && parts[3] === 'studysafe') {
      for (const [k] of LINK_TYPE_ITEMS) {
        await setGroupSetting(cid, k, k === 'link_allow_youtube' ? '1' : '0');
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📚 Study-Safe Preset applied (YouTube ✅, Spam Links 🚫)!' }).catch(() => {});
      const v = await renderMoreSettingsPage(cid, 'linktypes');
      await safeEdit(cq, v.text, v.reply_markup);
      return;
    }
    if (act === 'testlog') {
      const curMap = hydrateAdvSettings(await getGroupSettingsMap(cid));
      if (!curMap.log_channel) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Set a Log Channel ID first!', show_alert: true }).catch(() => {});
        return;
      }
      try {
        await api.sendMessage({ chat_id: Number(curMap.log_channel), text: `🧪 <b>ELISHA Log Channel Test</b>\nLinked to Group <code>${cid}</code> ✅`, parse_mode: 'HTML' });
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Test log sent!', show_alert: true }).catch(() => {});
      } catch (e) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ Failed: ${safeSlice(e?.message || 'check admin rights', 120)}`, show_alert: true }).catch(() => {});
      }
      return;
    }
    if (act === 'members' && parts[3] === 'free') {
      await freeAllChupLockedUsers(cid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Freed everyone silenced with /chup!', show_alert: true }).catch(() => {});
      return;
    }
  }

  // 8b. Quiet Hours (`qm:tog|cyc:{chatId}:{night|day|ns|ne|ds|de}`)
  if (data.startsWith('qm:')) {
    const [, act, cidStr, field] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await canManageGroupSettings(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    const cur = (await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, cid)).get().catch(() => null)) || {
      chatId: cid, nightEnabled: false, nightStartMinute: 1380, nightEndMinute: 360, dayEnabled: false, dayStartMinute: 540, dayEndMinute: 1020,
    };
    const next = { ...cur, updatedAt: nowSec() };
    if (act === 'tog') {
      if (field === 'night') next.nightEnabled = !next.nightEnabled;
      if (field === 'day') next.dayEnabled = !next.dayEnabled;
    } else if (act === 'cyc') {
      const slots = { ns: [1320, 1350, 1380, 1410, 0], ne: [300, 330, 360, 390, 420], ds: [480, 540, 600, 660], de: [960, 1020, 1080, 1140] };
      const col = { ns: 'nightStartMinute', ne: 'nightEndMinute', ds: 'dayStartMinute', de: 'dayEndMinute' }[field];
      const arr = slots[field] || [540, 1020];
      if (col) next[col] = arr[(arr.indexOf(Number(next[col])) + 1) % arr.length];
    }
    await safeRun(db.insert(quietModeSettings).values(next).onConflictDoUpdate({ target: quietModeSettings.chatId, set: next }));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Quiet Hours updated 🕘' }).catch(() => {});
    const v = await renderSettingsSubPanel('quiet', cid);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }

  // 9. `el:*` Direct toggles & Railway worker triggers
  if (!data.startsWith('el:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'This button has expired. Reopen the menu.' }).catch(() => {});
    return;
  }
  const parts = data.split(':');
  const act = parts[1];

  if (act === 'qb') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const s = await getQbSummary();
    const lines = s.bySubject.map((r) => `• <b>${escapeHtml(r.subject || 'Other')}:</b> <code>${r.cnt}</code>`).join('\n');
    await safeEdit(cq, `📚 <b>ELISHA QUESTION BANK</b>\nTotal: <code>${s.total.toLocaleString('en-IN')}</code>\n━━━━━━━━━━━━━━━━━━\n${lines || 'Empty'}`, { inline_keyboard: [[{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]] });
    return;
  }

  if (act === 'worker' && owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Pinging Railway Worker...' }).catch(() => {});
    const ping = await workerPing();
    await safeEdit(cq, `🚂 <b>RAILWAY 5% TELETHON WORKER</b>\n━━━━━━━━━━━━━━━━━━\n<pre>${escapeHtml(JSON.stringify(ping, null, 2))}</pre>\n\nLink via <code>/setworker &lt;url&gt; &lt;secret&gt;</code>`, { inline_keyboard: [[{ text: '🔄 Re-Ping', callback_data: 'el:worker' }, { text: '⬅️ Cockpit', callback_data: 'mpro:open_owner_dash' }]] });
    return;
  }

  if (act === 'tog' && parts[2] && parts[3]) {
    const key = parts[2];
    const cid = Number(parts[3]);
    const retPage = parts[4] || '';
    if (!(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
      return;
    }
    if (key === 'silence') {
      const cur = await db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, cid)).get().catch(() => null);
      const next = !cur?.enabled;
      await safeRun(db.insert(totalSilenceSettings).values({ chatId: cid, enabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: next, updatedAt: nowSec() } }));
    } else if (key === 'biolink') {
      const cur = await db.select().from(bioLinkSettings).where(eq(bioLinkSettings.chatId, cid)).get().catch(() => null);
      const next = !cur?.enabled;
      await safeRun(db.insert(bioLinkSettings).values({ chatId: cid, enabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: bioLinkSettings.chatId, set: { enabled: next, updatedAt: nowSec() } }));
    } else if (key === 'sticker') {
      const cur = await db.select().from(memberStickerSettings).where(eq(memberStickerSettings.chatId, cid)).get().catch(() => null);
      const next = !cur?.enabled;
      await safeRun(db.insert(memberStickerSettings).values({ chatId: cid, enabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: memberStickerSettings.chatId, set: { enabled: next, updatedAt: nowSec() } }));
    } else if (key === 'ai') {
      const g = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
      const next = g ? !g.aiEnabled : false;
      await safeRun(db.insert(groups).values({ id: cid, title: g?.title || `Group ${cid}`, aiEnabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: groups.id, set: { aiEnabled: next, updatedAt: nowSec() } }));
    } else if (key === 'welcome') {
      const g = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
      const next = g ? !g.welcomeEnabled : true;
      await safeRun(db.insert(groups).values({ id: cid, title: g?.title || `Group ${cid}`, welcomeEnabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: groups.id, set: { welcomeEnabled: next, updatedAt: nowSec() } }));
    } else if (key === 'adq') {
      const cur = await db.select().from(allDayQuizConfigs).where(eq(allDayQuizConfigs.chatId, cid)).get().catch(() => null);
      if (cur) {
        await safeRun(db.update(allDayQuizConfigs).set({ active: !cur.active }).where(eq(allDayQuizConfigs.id, cur.id)));
      } else {
        await safeRun(db.insert(allDayQuizConfigs).values({ chapterPairsJson: '[]', id: Math.abs(cid) % 100000000, ownerId: uid, chatId: cid, active: true, intervalMinutes: 15 }));
      }
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
    let v;
    if (retPage === 'mutehub') v = await renderGroupAutoDeleteMuteHub();
    else if (retPage.startsWith('sub_')) v = await renderSettingsSubPanel(retPage.slice(4), cid);
    else if (retPage) v = await renderMoreSettingsPage(cid, retPage);
    else v = await renderExactGroupSettingsPanel(cid, owner);
    await safeEdit(cq, v.text, v.reply_markup);
    return;
  }

  if (act === 'purge' && parts[2] && parts[3] && owner) {
    const cid = Number(parts[3]);
    const res = await workerTopicDelete({ chat_id: cid, mode: 'recent', seconds: 86400, label: 'LAST 1D', async_run: true, notify_dm: true });
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: res.ok ? 'Purge started on Railway!' : (res.error || 'Worker offline'), show_alert: true }).catch(() => {});
    return;
  }

  if (act === 'ghosts' && parts[2] && owner) {
    const cid = Number(parts[2]);
    const res = await workerScanDeleted(cid, false);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: res.ok ? `Found ${res.found} deleted accounts` : (res.error || 'Worker offline'), show_alert: true }).catch(() => {});
    return;
  }
  await acknowledge(cq);
}

async function acknowledge(cq) {
  if (cq.id) await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
}

export default protectUpdate('callback_query', handleUpdate, acknowledge);

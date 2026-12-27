import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import {
  users,
  groups,
  approvedMembers,
  groupWarnings,
  chupLocks,
  bannedStickers,
  topicAutoDeleteSettings,
  topicAutoDeleteMessages,
} from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  getGroupSetting,
  getGroupSettingsMap,
  isChatAdmin,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  sendTempReply,
  setGroupSetting,
} from './config.js';
import { addWarning } from './moderation.js';
import { approveMemberWithDefaults, buildApprovePermsPanel } from './approve_perms.js';
import { isMemberStickerBlocked } from './phase6_studios.js';
import { savePersonalMute, removePersonalMute } from './phase8_studios.js';

const JC_CFG_KEY = (chatId) => `elisha:jc_v6_cfg:${chatId}`;
const RL_CFG_KEY = (chatId) => `elisha:rl_v112_cfg:${chatId}`;
const TAD_THRESH_KEY = (chatId) => `elisha:tad_thresh:${chatId}`;

const MPLUS_ROLES = [
  ['topper', '🏆 Topper'],
  ['mentor', '🧠 Mentor'],
  ['helper', '✨ Helper'],
  ['scholar', '🎓 Scholar Pro'],
  ['vip', '👑 VIP'],
  ['mod', '🛡️ Moderator'],
];

const PERM_MATRIX = [
  ['can_send_messages', '💬 Messages'],
  ['can_send_photos', '🖼 Photos'],
  ['can_send_videos', '▶️ Videos'],
  ['can_send_video_notes', 'Video notes'],
  ['can_send_voice_notes', 'Voice notes'],
  ['can_send_documents', 'Documents'],
  ['can_send_audios', 'Audio'],
  ['can_send_other_messages', '🎭 Stickers & GIFs'],
  ['can_add_web_page_previews', '🔗 Link Previews'],
  ['can_send_polls', '📊 Polls'],
];

const MUTE_DURATIONS = {
  '10m': [600, '10 Minutes'],
  '30m': [1800, '30 Minutes'],
  '1h': [3600, '1 Hour'],
  '6h': [21600, '6 Hours'],
  '24h': [86400, '24 Hours'],
  '7d': [604800, '7 Days'],
  perm: [0, 'Permanent'],
};

// ==============================================================================
// 1. EXACT `/info` & MEMBER INFO PLUS (`info:*`, `mplus:*`)
// ==============================================================================
export async function renderExactInfoCard(chatId, targetUser, viewerIsAdmin = false, isPrivate = false) {
  const tid = Number(targetUser?.id || 0);
  const [u, wRow, apRow, chupRow, stBlocked, tgMember] = await Promise.all([
    db.select().from(users).where(eq(users.id, tid)).get().catch(() => null),
    isPrivate ? null : db.select().from(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, tid))).get().catch(() => null),
    isPrivate ? null : db.select().from(approvedMembers).where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, tid))).get().catch(() => null),
    isPrivate ? null : db.select().from(chupLocks).where(and(eq(chupLocks.chatId, chatId), eq(chupLocks.userId, tid))).get().catch(() => null),
    isPrivate ? false : isMemberStickerBlocked(chatId, tid),
    isPrivate ? null : api.getChatMember({ chat_id: chatId, user_id: tid }).catch(() => null),
  ]);

  const status = String(tgMember?.status || 'member');
  const isMuted = Boolean((chupRow && (chupRow.untilTs === 0 || chupRow.untilTs > nowSec())) || (status === 'restricted' && tgMember?.can_send_messages === false));
  const warnLimit = isPrivate ? 5 : await getGroupSetting(chatId, 'warn_limit', '5');
  const isBanned = status === 'kicked';
  const isApproved = Boolean(apRow);

  const acc = u && u.attemptCount > 0 ? Math.round((u.correctCount / u.attemptCount) * 100) : 0;
  const displayName = escapeHtml(safeSlice(targetUser?.first_name || tgMember?.user?.first_name || u?.firstName || `User ${tid}`, 40));
  const unameRaw = targetUser?.username || tgMember?.user?.username || u?.username || '';
  const uname = unameRaw ? `@${escapeHtml(unameRaw)}` : 'None';
  const roleLine = u?.customRole ? `\n🏷️ <b>Custom Role:</b> <code>${escapeHtml(u.customRole)}</code>` : '';

  const statusLabel = {
    creator: '👑 Group Creator',
    administrator: '🛡️ Administrator',
    member: '👤 Member',
    restricted: isMuted ? '🔇 Muted / Restricted' : '⚠️ Restricted',
    left: '🚪 Left Group',
    kicked: '🚫 Banned',
  }[status] || '👤 Member';

  const text =
    '🪪 <b>ELISHA MEMBER INFO PLUS</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `👤 <b>User:</b> <a href="tg://user?id=${tid}">${displayName}</a>\n` +
    `🆔 <b>ID:</b> <code>${tid}</code>  ·  🔗 <b>Username:</b> ${uname}\n` +
    `📌 <b>Status:</b> ${statusLabel}${roleLine}\n\n` +
    `🏆 <b>Points:</b> <code>${u?.points || 0}</code> (Bonus: <code>${u?.bonusPoints || 0}</code>)  ·  🎯 <b>Accuracy:</b> <code>${acc}%</code>\n` +
    (!isPrivate
      ? `⚠️ <b>Warnings:</b> <code>${wRow?.count || 0}/${warnLimit}</code>  ·  🛡️ <b>Approved:</b> ${isApproved ? '✅ Yes' : '⚪ No'}\n` +
        `🔇 <b>Chup/Mute:</b> ${isMuted ? '🔴 Active' : '🟢 Free'}  ·  🎭 <b>Stickers:</b> ${stBlocked ? '🚫 Locked' : '✅ Allowed'}`
      : '');

  if (isPrivate || !viewerIsAdmin) {
    return { text, reply_markup: undefined };
  }

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: isMuted ? '🔊 Unmute' : '🔇 Mute', callback_data: `info:${isMuted ? 'unmute' : 'mute'}:${chatId}:${tid}` },
          { text: '⏱️ Timed Mute', callback_data: `info:mutemenu:${chatId}:${tid}` },
        ],
        [
          { text: isBanned ? '✅ Unban' : '🚫 Ban', callback_data: `info:${isBanned ? 'unban' : 'ban'}:${chatId}:${tid}` },
          { text: '👢 Kick', callback_data: `info:kick:${chatId}:${tid}` },
        ],
        [
          { text: '⚡ Permissions', callback_data: `info:perms:${chatId}:${tid}` },
          { text: isApproved ? '✅ Approved' : '🛡️ Approve', callback_data: `info:approve:${chatId}:${tid}` },
        ],
        [
          { text: '⚠️ Warn +1', callback_data: `info:warn:${chatId}:${tid}` },
          { text: '🧹 Clear Warns', callback_data: `info:clearwarns:${chatId}:${tid}` },
        ],
        [
          { text: '📊 Deep Intel', callback_data: `info:deep:${chatId}:${tid}` },
          { text: '🏷️ Custom Role', callback_data: `mplus:role:${chatId}:${tid}` },
        ],
        [{ text: '🔄 Refresh Live Profile', callback_data: `info:refresh:${chatId}:${tid}` }],
      ],
    },
  };
}

function renderTimedMuteMenu(chatId, targetId) {
  return {
    text:
      '⏱️ <b>TIMED CHUP MUTE DURATION</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `🆔 <b>Target User ID:</b> <code>${targetId}</code>\n\n` +
      'Select how long to mute this member (synced with <code>/chup</code> + Owner Mute Guard):',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⏱️ 10 Minutes', callback_data: `info:mute_t:${chatId}:${targetId}:10m` },
          { text: '⏱️ 30 Minutes', callback_data: `info:mute_t:${chatId}:${targetId}:30m` },
        ],
        [
          { text: '🕐 1 Hour', callback_data: `info:mute_t:${chatId}:${targetId}:1h` },
          { text: '🕕 6 Hours', callback_data: `info:mute_t:${chatId}:${targetId}:6h` },
        ],
        [
          { text: '📅 24 Hours', callback_data: `info:mute_t:${chatId}:${targetId}:24h` },
          { text: '📅 7 Days', callback_data: `info:mute_t:${chatId}:${targetId}:7d` },
        ],
        [
          { text: '♾️ Permanent Mute', callback_data: `info:mute_t:${chatId}:${targetId}:perm` },
          { text: '↩️ Back to User Info', callback_data: `info:refresh:${chatId}:${targetId}` },
        ],
      ],
    },
  };
}

async function renderMemberPermsMatrix(chatId, targetId, flash = '') {
  const m = await api.getChatMember({ chat_id: chatId, user_id: targetId }).catch(() => null);
  const status = String(m?.status || 'unknown');
  const uname = escapeHtml(safeSlice(m?.user?.first_name || `User ${targetId}`, 36));
  const isRestricted = status === 'restricted';

  const cur = {};
  for (const [k] of PERM_MATRIX) {
    cur[k] = isRestricted ? Boolean(m?.[k]) : status === 'member' || status === 'administrator' || status === 'creator';
  }

  const kb = [];
  for (let i = 0; i < PERM_MATRIX.length; i += 2) {
    kb.push(
      PERM_MATRIX.slice(i, i + 2).map(([k, lbl]) => ({
        text: `${cur[k] ? '🟢' : '🔴'} ${lbl}`,
        callback_data: `info:pflip:${chatId}:${targetId}:${k}`,
      }))
    );
  }
  kb.push([
    { text: '✅ Grant All', callback_data: `info:pgrant:${chatId}:${targetId}` },
    { text: '🔒 Lock All', callback_data: `info:plock:${chatId}:${targetId}` },
  ]);
  kb.push([{ text: '↩️ Back to User Info', callback_data: `info:refresh:${chatId}:${targetId}` }]);

  return {
    text:
      '🔐 <b>TELEGRAM PERMISSIONS MATRIX</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `👤 <b>User:</b> <a href="tg://user?id=${targetId}">${uname}</a> (<code>${targetId}</code>)\n` +
      `📌 <b>Status:</b> <code>${escapeHtml(status.toUpperCase())}</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Tap any switch to flip live Telegram member permissions:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderDeepIntelPanel(chatId, targetId) {
  const [u, wRow, smHist, stRec] = await Promise.all([
    db.select().from(users).where(eq(users.id, targetId)).get().catch(() => null),
    db.select().from(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, targetId))).get().catch(() => null),
    kv.get(`elisha:sm_hist:${targetId}`).catch(() => null),
    kv.get(`elisha:st_user:${targetId}`).catch(() => null),
  ]);
  const uname = escapeHtml(safeSlice(u?.firstName || `User ${targetId}`, 36));
  const acc = u && u.attemptCount > 0 ? `${Math.round((u.correctCount / u.attemptCount) * 100)}%` : 'N/A';
  const nameChanges = Array.isArray(smHist?.names) ? smHist.names.length : 0;
  const unChanges = Array.isArray(smHist?.usernames) ? smHist.usernames.length : 0;

  return {
    text:
      '📊 <b>DEEP FORENSIC ANALYTICS</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `👤 <b>User:</b> <a href="tg://user?id=${targetId}">${uname}</a> (<code>${targetId}</code>)\n\n` +
      '<b>🎓 Quiz &amp; Study Profile</b>\n' +
      '<blockquote>' +
      `• Points: <code>${u?.points || 0}</code> (Bonus: <code>${u?.bonusPoints || 0}</code>)\n` +
      `• Quiz Attempts: <code>${u?.attemptCount || 0}</code> · Correct: <code>${u?.correctCount || 0}</code> (<b>${acc}</b>)\n` +
      `• Study Tracker Lifetime: <code>${stRec?.totalHours || 0}h</code> · Streak: <code>${stRec?.streak || 0}d</code>` +
      '</blockquote>\n\n' +
      '<b>🕵️ SangMata &amp; Moderation Intel</b>\n' +
      '<blockquote>' +
      `• Recorded Name Changes: <code>${nameChanges}</code> · Username Changes: <code>${unChanges}</code>\n` +
      `• Group Warnings: <code>${wRow?.count || 0}/${warnLimit}</code>${wRow?.lastReason ? ` (Last: ${escapeHtml(safeSlice(wRow.lastReason, 40))})` : ''}` +
      '</blockquote>',
    reply_markup: {
      inline_keyboard: [[
        { text: '↩️ Back to User Info', callback_data: `info:refresh:${chatId}:${targetId}` },
        { text: '✖️ Close panel', callback_data: `mplus:close:${chatId}:${targetId}` },
      ]],
    },
  };
}

async function renderExactRoleManagementPanel(chatId, targetId) {
  const u = await db.select().from(users).where(eq(users.id, targetId)).get().catch(() => null);
  const curRole = String(u?.customRole || '');
  const kb = [];
  for (let i = 0; i < MPLUS_ROLES.length; i += 2) {
    kb.push(
      MPLUS_ROLES.slice(i, i + 2).map(([key, label]) => ({
        text: `${curRole === label ? '🟢 ☑️' : '⚪ ⬜'} ${label}`,
        callback_data: `mplus:setrole:${chatId}:${targetId}:${key}`,
      }))
    );
  }
  kb.push([{ text: curRole ? '🔴 Remove role' : '⚪ No role assigned', callback_data: `mplus:setrole:${chatId}:${targetId}:remove` }]);
  kb.push([
    { text: '↩️ Back to Info', callback_data: `mplus:back:${chatId}:${targetId}` },
    { text: '✖️ Close panel', callback_data: `mplus:close:${chatId}:${targetId}` },
  ]);

  return {
    text:
      '╭─── ✦ 🏷️ ROLE MANAGEMENT ✦ ───╮\n\n' +
      `👤 <b>Member ID:</b> <code>${targetId}</code>\n` +
      `🎯 <b>Current role:</b> ${escapeHtml(curRole || '⚪ No role assigned')}\n\n` +
      'Tap a role to assign it. The green check marks the active role.\n' +
      '<blockquote>ℹ️ Roles are display labels only. They do not grant Telegram admin rights or bot permissions.</blockquote>\n' +
      '╰────────────────────╯',
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 2. EXACT JOIN CAPTCHA PRO PANEL (`jc:{chatId}:open|toggle|mode|unmute_stuck|report`)
// ==============================================================================
const pendingKey = (id, user) => ['captcha', id, user].join(':');

async function releaseCaptcha(id, user, pending) {
  const target = { chat_id: id, user_id: user };
  const current = await api.getChatMember(target).catch(() => null);
  // A later moderator action takes precedence over the temporary challenge.
  if (!current || current.status !== 'restricted' || current.until_date !== pending.until) return false;
  const chat = await api.getChat({ chat_id: id }).catch(() => null);
  if (!chat?.permissions) return false;
  const ok = await api.restrictChatMember({ ...target, permissions: chat.permissions, use_independent_chat_permissions: true }).catch(() => false);
  if (ok) {
    await safeKvDel(pendingKey(id, user));
    await api.deleteMessage({ chat_id: id, message_id: pending.message }).catch(() => {});
  }
  return Boolean(ok);
}

export async function startMemberCaptchas(msg) {
  const id = msg.chat.id;
  const cfg = await getJcCfg(id);
  if (!cfg.captcha_enabled && !cfg.join_req_captcha) return;
  const delay = Number.isInteger(Number(cfg.join_delay)) && cfg.join_delay >= 60 && cfg.join_delay <= 600 ? Number(cfg.join_delay) : 180;
  for (const user of msg.new_chat_members || []) {
    if (user.is_bot || await isOwner(user.id)) continue;
    const target = { chat_id: id, user_id: user.id };
    const member = await api.getChatMember(target).catch(() => null);
    if (member?.status !== 'member') continue;
    if (!cfg.captcha_enabled && !await kv.get(pendingKey(id, 'requested:' + user.id))) continue;
    const a = 2 + Math.floor(Math.random() * 8), b = 1 + Math.floor(Math.random() * 7);
    const human = cfg.mode !== 'math' && cfg.mode !== 'numbers';
    const answer = human ? 0 : cfg.mode === 'math' ? a+b : a;
    const prompt = human ? 'Tap to verify' : cfg.mode === 'math' ? a + ' + ' + b + ' = ?' : 'Choose ' + a;
    const index = Math.floor(Math.random()*3);
    const buttons = (human ? [0] : [0,1,2].map(i => answer + i - index)).map(n => ({
      text: human ? '✅ I am human' : String(n), callback_data: ['cap', user.id, n].join(':'),
    }));
    const sent = await sendTempReply(id, '🛡️ ' + escapeHtml(user.first_name || 'Member') + ' · ' + prompt,
      { threadId: msg.message_thread_id, deleteAfterSec: delay, replyMarkup: { inline_keyboard: [buttons] } });
    if (!sent?.message_id) continue;
    const until = nowSec() + delay;
    const pending = { message: sent.message_id, until, answer, attempts: 0 };
    await kv.set(pendingKey(id, user.id), pending, { ttl: delay });
    const listKey = pendingKey(id, 'queue');
    const queue = (await kv.get(listKey) || []).filter(e => e.until > nowSec() && e.id !== user.id);
    await kv.set(listKey, [...queue.slice(-99), { id: user.id, until }], { ttl: 600 });
    const ok = await api.restrictChatMember({ ...target, permissions: { can_send_messages: false }, until_date: until }).catch(() => false);
    if (!ok) {
      await safeKvDel(pendingKey(id, user.id));
      await api.deleteMessage({ chat_id: id, message_id: sent.message_id }).catch(() => {});
    }
  }
}

export async function handleMemberCaptcha(cq) {
  const [, userRaw, answer] = cq.data.split(':');
  const id = cq.message?.chat?.id, user = Number(userRaw);
  const respond = text => api.answerCallbackQuery({ callback_query_id: cq.id, text, show_alert: true });
  if (!id || !user || cq.from?.id !== user) return respond('Only the joining member can answer.');
  const key = pendingKey(id, user);
  const pending = await kv.get(key);
  if (!pending || pending.message !== cq.message.message_id || pending.until <= nowSec()) return respond('This challenge expired. Ask an admin if still muted.');
  const cfg = await getJcCfg(id);
  if (pending.attempts >= cfg.max_attempts) return respond('No attempts left. Wait for the temporary mute to expire.');
  if (Number(answer) !== pending.answer) {
    await kv.compareAndSwap(key, pending, { ...pending, attempts: pending.attempts + 1 }, { ttl: Math.max(1, pending.until - nowSec()) });
    return respond('Incorrect answer.');
  }
  if (!await releaseCaptcha(id, user, pending)) return respond('Unable to lift the restriction. Please contact an admin.');
  if (cfg.welcome_dm_enabled) {
    const text = (cfg.welcome_text || 'Welcome {name} to {group}!')
      .replaceAll('{name}', () => cq.from.first_name || 'Member').replaceAll('{group}', () => cq.message.chat.title || 'the group');
    const sent = cfg.welcome_photo
      ? await api.sendPhoto({ chat_id: user, photo: cfg.welcome_photo, caption: text }).catch(() => null)
      : await api.sendMessage({ chat_id: user, text }).catch(() => null);
    await kv.incr(pendingKey(id, sent ? 'delivered' : 'failed'), 1);
  }
  return respond('✅ Verified!');
}

async function releasePendingCaptchas(id) {
  const queue = await kv.get(pendingKey(id, 'queue')) || [];
  let count = 0;
  for (const entry of queue) {
    const pending = await kv.get(pendingKey(id, entry.id));
    if (pending?.until > nowSec() && await releaseCaptcha(id, entry.id, pending)) count++;
  }
  return count;
}

export async function handleJoinSettingsCommand(msg, cmd, arg = '') {
  if (!['setdmwelcome','setjoinattempts','setjoindelay','setjoinwelcome','unmuteunverified','dmwelcomereport'].includes(cmd)) return false;
  const id = msg.chat.id;
  const reply = text => sendTempReply(id, text, { threadId: msg.message_thread_id, deleteAfterSec: 60 });
  if (msg.chat.type === 'private' || !await canManageGroupSettings(id, msg.from.id)) {
    await reply('Please use this command as an admin in the target group.');
    return true;
  }
  const cfg = await getJcCfg(id);
  if (cmd === 'unmuteunverified') {
    await reply('Released captcha locks: ' + await releasePendingCaptchas(id));
    return true;
  }
  if (cmd === 'dmwelcomereport') {
    const ok = await kv.get(pendingKey(id, 'delivered')) || 0;
    const failed = await kv.get(pendingKey(id, 'failed')) || 0;
    await reply('Welcome DMs after captcha · Delivered ' + ok + ' · Failed ' + failed + '\nJoin requests require manual approval.');
    return true;
  }
  if (cmd === 'setjoinattempts') {
    if (!/^(?:[1-9]|10)$/.test(arg)) { await reply('Usage: /setjoinattempts 1–10'); return true; }
    cfg.max_attempts = Number(arg);
  } else if (cmd === 'setjoindelay') {
    if (!/^\d+$/.test(arg) || Number(arg) < 60 || Number(arg) > 600) { await reply('Usage: /setjoindelay 60–600 seconds'); return true; }
    cfg.join_delay = Number(arg);
    await setGroupSetting(id, 'join_captcha_timeout', arg);
  } else {
    const photo = msg.reply_to_message?.photo?.at(-1)?.file_id;
    if (!arg && !photo) { await reply('Send text containing {name} or {group}, or reply to a photo. Use reset to clear.'); return true; }
    cfg.welcome_text = arg === 'reset' ? '' : arg.slice(0, 750);
    cfg.welcome_photo = arg === 'reset' ? '' : photo || '';
    cfg.welcome_dm_enabled = arg !== 'reset';
  }
  await kv.set(JC_CFG_KEY(id), cfg);
  await reply('Saved captcha settings.');
  return true;
}

async function getJcCfg(chatId) {
  const [saved, rawEn] = await Promise.all([
    kv.get(JC_CFG_KEY(chatId)).catch(() => null),
    getGroupSetting(chatId, 'join_captcha_enabled', '0'),
  ]);
  const def = {
    captcha_enabled: parseBoolSetting(rawEn, false),
    join_req_captcha: false,
    join_delay: 180,
    mode: 'click',
    welcome_dm_enabled: false,
    max_attempts: 3,
  };
  // Old panels could persist this flag. Never let saved state enable approval.
  return { ...def, ...(saved && typeof saved === 'object' ? saved : {}), captcha_enabled: def.captcha_enabled, auto_approve_welcome_dm: false };
}

export async function renderExactJoinCaptchaPanel(chatId, title = 'Group') {
  const cfg = await getJcCfg(chatId);
  const dot = (b) => (b ? '🟢' : '⚪');
  const mode = String(cfg.mode || 'click');

  const text =
    `🛡️ <b>Join Captcha — ${escapeHtml(safeSlice(title, 30))}</b>\n` +
    '<i>Anti-Spam › Join Captcha Pro</i>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `▸ <b>Challenge Mode:</b> <code>${mode.toUpperCase()}</code>  ·  <b>Delay:</b> <code>${cfg.join_delay}s</code>\n` +
    `▸ <b>Max Attempts:</b> <code>${cfg.max_attempts}</code>  ·  <b>Welcome DM:</b> ${cfg.welcome_dm_enabled ? '🟢 ON' : '⚪ OFF'}\n\n` +
    '🔒 <b>Join requests require manual approval.</b>\n' +
    '<i>New members are muted until they pass the verification button/challenge.</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [{ text: `${dot(cfg.captcha_enabled)} JOIN CAPTCHA`, callback_data: `jc:${chatId}:toggle:captcha_enabled` }],
        [{ text: '🔓 UNMUTE EVERYONE STUCK ON CAPTCHA', callback_data: `jc:${chatId}:unmute_stuck` }],
        [
          { text: `${dot(cfg.join_req_captcha)} TOGGLEJOINREQCAPTCHA`, callback_data: `jc:${chatId}:toggle:join_req_captcha` },
          { text: `⏳ SETJOINDELAY (${cfg.join_delay}s)`, callback_data: `jc:${chatId}:delay` },
        ],
        [
          { text: `${dot(mode === 'click')} TOGGLEJOINCLICK`, callback_data: `jc:${chatId}:mode:click` },
          { text: `${dot(mode === 'numbers')} TOGGLEJOINNUMBERS`, callback_data: `jc:${chatId}:mode:numbers` },
        ],
        [
          { text: `${dot(mode === 'math')} TOGGLEJOINMATH`, callback_data: `jc:${chatId}:mode:math` },
          { text: `${dot(cfg.welcome_dm_enabled)} WELCOME DM`, callback_data: `jc:${chatId}:toggle:welcome_dm_enabled` },
        ],
        [
          { text: '◀️ Back to Anti-Spam', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ==============================================================================
// 3. EXACT STICKER BAN MANAGER PRO v113.0 (`stban:{chatId}:open|tab|del|clear`)
// ==============================================================================
export async function renderExactStickerBanPro(chatId, tab = 'all', page = 0) {
  const rows = await db.select().from(bannedStickers).where(eq(bannedStickers.chatId, chatId)).all().catch(() => []);
  const classify = (r) => {
    const k = String(r.setOrId || '');
    if (k.startsWith('emoji:')) return 'emoji';
    if (k.length <= 22 && /^[a-zA-Z0-9_]+$/.test(k)) return 'pack';
    return 'single';
  };
  const filtered = tab === 'all' ? rows : rows.filter((r) => classify(r) === tab);
  const perPage = 6;
  const totalPages = Math.max(1, Math.ceil(filtered.length / perPage));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = filtered.slice(pg * perPage, (pg + 1) * perPage);

  const packsN = rows.filter((r) => classify(r) === 'pack').length;
  const singlesN = rows.filter((r) => classify(r) === 'single').length;
  const emojisN = rows.filter((r) => classify(r) === 'emoji').length;

  const kb = [
    [
      { text: `${tab === 'all' ? '✅ ' : ''}📋 All (${rows.length})`, callback_data: `stban:${chatId}:tab:all:0` },
      { text: `${tab === 'pack' ? '✅ ' : ''}📦 Packs (${packsN})`, callback_data: `stban:${chatId}:tab:pack:0` },
    ],
    [
      { text: `${tab === 'single' ? '✅ ' : ''}🎯 Singles (${singlesN})`, callback_data: `stban:${chatId}:tab:single:0` },
      { text: `${tab === 'emoji' ? '✅ ' : ''}😀 Emojis (${emojisN})`, callback_data: `stban:${chatId}:tab:emoji:0` },
    ],
  ];

  for (const r of slice) {
    kb.push([{ text: `❌ Remove ${safeSlice(r.setOrId, 28)}`, callback_data: `stban:${chatId}:del:${safeSlice(r.setOrId, 40)}` }]);
  }

  if (totalPages > 1) {
    const nav = [];
    if (pg > 0) nav.push({ text: '◀ Prev', callback_data: `stban:${chatId}:tab:${tab}:${pg - 1}` });
    nav.push({ text: `${pg + 1}/${totalPages}`, callback_data: `stban:${chatId}:noop` });
    if (pg + 1 < totalPages) nav.push({ text: 'Next ▶', callback_data: `stban:${chatId}:tab:${tab}:${pg + 1}` });
    kb.push(nav);
  }
  if (rows.length) {
    kb.push([{ text: '🧹 Clear All Banned Stickers', callback_data: `stban:${chatId}:clear` }]);
  }
  kb.push([
    { text: '⬅️ More Settings', callback_data: `adv:${chatId}:page:home` },
    { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
  ]);

  return {
    text:
      '🚫 <b>STICKER BAN MANAGER PRO (v113.0)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Total Banned:</b> <code>${rows.length}</code> (Packs: <code>${packsN}</code> · Singles: <code>${singlesN}</code> · Emojis: <code>${emojisN}</code>)\n\n` +
      '<i>Reply to any sticker in group with <code>/addstickerban</code> (or <code>/delstickerban</code>) for instant ban/unban.</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 4. EXACT REACTION LOCK PRO v112.1 (`rl:*`, `rlmod:*`)
// ==============================================================================
export async function getReactionLockCfg(chatId) {
  const s = await kv.get(RL_CFG_KEY(chatId)).catch(() => null);
  return s && typeof s === 'object'
    ? {
        membersLocked: Boolean(s.membersLocked),
        adminsLocked: Boolean(s.adminsLocked),
        silentMode: s.silentMode !== false,
        ownerDmAlerts: Boolean(s.ownerDmAlerts),
      }
    : { membersLocked: false, adminsLocked: false, silentMode: true, ownerDmAlerts: false };
}

export async function renderExactReactionLockPanel(chatId, title = 'Group') {
  const c = await getReactionLockCfg(chatId);
  const dot = (b) => (b ? '🟢 ON' : '🔴 OFF');
  return {
    text:
      `🔒 <b>REACTION LOCK PRO (v112.1 Silent Instant)</b>\n` +
      `🏘️ <b>${escapeHtml(safeSlice(title, 32))}</b> (<code>${chatId}</code>)\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Members Reaction Lock:</b> ${dot(c.membersLocked)}\n` +
      `• <b>Admins Reaction Lock:</b> ${dot(c.adminsLocked)}\n` +
      `• <b>Silent Instant Enforcement:</b> ${c.silentMode ? '🔕 ON (Zero Spam)' : '🔊 Notify'}\n` +
      `• <b>Owner DM Alerts:</b> ${dot(c.ownerDmAlerts)}\n\n` +
      '<i>Quick commands: <code>/reactionlockall</code> · <code>/reactionunlock</code></i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🔒 Members Lock: ${c.membersLocked ? 'ON' : 'OFF'}`, callback_data: `rl:tog:${chatId}:membersLocked` },
          { text: `👮 Admins Lock: ${c.adminsLocked ? 'ON' : 'OFF'}`, callback_data: `rl:tog:${chatId}:adminsLocked` },
        ],
        [
          { text: `🔕 Silent Mode: ${c.silentMode ? 'ON' : 'OFF'}`, callback_data: `rl:tog:${chatId}:silentMode` },
          { text: `🔔 DM Alerts: ${c.ownerDmAlerts ? 'ON' : 'OFF'}`, callback_data: `rl:tog:${chatId}:ownerDmAlerts` },
        ],
        [{ text: '🔓 Unlock All Reactions', callback_data: `rl:unlock:${chatId}` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 5. EXACT AUTO DELETION PANEL (`topic_autodelete:{chatId}:open|toggle|interval|threshold|delete_now|info|back`)
// ==============================================================================
export async function renderExactAutoDeletionPanel(chatId, threadId = 0) {
  const [row, threshRaw] = await Promise.all([
    db.select().from(topicAutoDeleteSettings).where(and(eq(topicAutoDeleteSettings.chatId, chatId), eq(topicAutoDeleteSettings.threadId, threadId))).get().catch(() => null),
    kv.get(TAD_THRESH_KEY(chatId)).catch(() => null),
  ]);
  const enabled = Boolean(row?.enabled);
  const interval = Number(row?.intervalMinutes || 15);
  const threshold = Number(threshRaw || 50);

  return {
    text:
      '🧹 <b>Auto Deletion</b>\n\n' +
      `Global: <b>${enabled ? 'ON 🟢' : 'OFF 🔴'}</b>\n` +
      `Default interval: <b>${interval} minutes</b>\n` +
      `Cleanup batch size: <b>${threshold} messages</b>\n\n` +
      'Only tracked messages in protected forum topics are deleted.',
    reply_markup: {
      inline_keyboard: [
        [{ text: `🌐 Global Auto Deletion · ${enabled ? '🟢 ON' : '🔴 OFF'}`, callback_data: `topic_autodelete:${chatId}:toggle:${threadId}` }],
        [{ text: '⏱ Change interval', callback_data: `topic_autodelete:${chatId}:interval:${threadId}` }],
        [{ text: `📦 Cleanup batch size · ${threshold}`, callback_data: `topic_autodelete:${chatId}:threshold:${threadId}` }],
        [{ text: '🗑️ Delete Now', callback_data: `topic_autodelete:${chatId}:delete_now:${threadId}` }],
        [{ text: 'ℹ️ Topic control: use /antispam inside a topic', callback_data: `topic_autodelete:${chatId}:info:${threadId}` }],
        [{ text: '⬅️ Back to Anti-Spam', callback_data: `settings_antispam:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 6. PHASE 6 MASTER CALLBACK ROUTER
// ==============================================================================
export async function handleUiCloneP6ModCallback(cq) {
  const data = String(cq.data || '');
  const isP6 =
    data.startsWith('info:') ||
    data.startsWith('mplus:') ||
    data.startsWith('jc:') ||
    data.startsWith('stban:') ||
    data.startsWith('rl:') ||
    data.startsWith('rlmod:') ||
    data.startsWith('topic_autodelete:');
  if (!isP6) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  // A. `/info` & Member Info Plus (`info:*` & `mplus:*`)
  if (data.startsWith('info:') || data.startsWith('mplus:')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const act = parts[1];
    const cid = Number(parts[2] || 0);
    const tid = Number(parts[3] || 0);
    if (!cid || !tid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin / Owner only!', show_alert: true }).catch(() => {});
      return true;
    }

    if (prefix === 'mplus') {
      if (act === 'close') {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
        return true;
      }
      if (act === 'back') {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit(await renderExactInfoCard(cid, { id: tid }, true, false));
        return true;
      }
      if (act === 'role') {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit(await renderExactRoleManagementPanel(cid, tid));
        return true;
      }
      if (act === 'setrole') {
        const key = parts[4] || 'remove';
        const hit = MPLUS_ROLES.find((r) => r[0] === key);
        const roleVal = key === 'remove' ? '' : (hit ? hit[1] : '');
        await safeRun(
          db.run(
            `INSERT INTO users (id, username, first_name, last_name, custom_role, updated_at)
             VALUES (:id, '', :fn, '', :cr, :ts)
             ON CONFLICT(id) DO UPDATE SET custom_role = :cr, updated_at = :ts`,
            { ':id': tid, ':fn': `User ${tid}`, ':cr': roleVal, ':ts': nowSec() }
          )
        );
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: roleVal ? `Role → ${roleVal}` : 'Role removed' }).catch(() => {});
        await edit(await renderExactRoleManagementPanel(cid, tid));
        return true;
      }
    }

    if (['mute_t','mute','kick','ban','warn','pflip','pgrant','plock'].includes(act) && await isOwner(tid)) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Protected Owner account!', show_alert: true });
      return true;
    }
    const denied = async () => {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Telegram rejected this action. Check bot permissions and member status.', show_alert: true });
      return true;
    };
    // Member moderation actions
    if (act === 'mutemenu') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(renderTimedMuteMenu(cid, tid));
      return true;
    }
    if (act === 'mute_t' && parts[4]) {
      const [sec, lbl] = MUTE_DURATIONS[parts[4]] || [3600, '1 Hour'];
      const until = sec > 0 ? nowSec() + sec : 0;
      if (!await api.restrictChatMember({
        chat_id: cid,
        user_id: tid,
        ...(until ? { until_date: until } : {}),
        permissions: { can_send_messages: false },
      }).catch(() => false)) return denied();
      await safeRun(
        db.insert(chupLocks)
          .values({ chatId: cid, userId: tid, lockedBy: uid, untilTs: until })
          .onConflictDoUpdate({ target: [chupLocks.chatId, chupLocks.userId], set: { lockedBy: uid, untilTs: until } })
      );
      if (owner) await savePersonalMute(cid, tid, { name: `User ${tid}`, durationSec: sec, mutedByOwner: true });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🔇 Muted for ${lbl}!` }).catch(() => {});
      await edit(await renderExactInfoCard(cid, { id: tid }, true, false));
      return true;
    }
    if (act === 'perms') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderMemberPermsMatrix(cid, tid));
      return true;
    }
    if (act === 'pflip' || act === 'pgrant' || act === 'plock') {
      if (await isOwner(tid)) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Protected Owner account!', show_alert: true }).catch(() => {});
        return true;
      }
      const m = await api.getChatMember({ chat_id: cid, user_id: tid }).catch(() => null);
      if (!m) return denied();
      const perms = {};
      for (const [k] of PERM_MATRIX) {
        if (act === 'pgrant') perms[k] = true;
        else if (act === 'plock') perms[k] = false;
        else {
          const curVal = m?.status === 'restricted' ? Boolean(m?.[k]) : true;
          perms[k] = k === parts[4] ? !curVal : curVal;
        }
      }
      if (!await api.restrictChatMember({ chat_id: cid, user_id: tid, permissions: perms, use_independent_chat_permissions: true }).catch(() => false)) return denied();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Permissions updated ⚡' }).catch(() => {});
      await edit(await renderMemberPermsMatrix(cid, tid, '✅ Live Telegram permissions updated!'));
      return true;
    }
    if (act === 'deep') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDeepIntelPanel(cid, tid));
      return true;
    }
    if (act === 'mute') {
      if (!await api.restrictChatMember({ chat_id: cid, user_id: tid, permissions: { can_send_messages: false } }).catch(() => false)) return denied();
      if (owner) await savePersonalMute(cid, tid, { name: `User ${tid}`, durationSec: 0, mutedByOwner: true });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔇 Muted!' }).catch(() => {});
    } else if (act === 'unmute') {
      if (!await api.restrictChatMember({ chat_id: cid, user_id: tid, permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true, can_send_polls: true } }).catch(() => false)) return denied();
      await removePersonalMute(cid, tid);
      await safeRun(db.delete(chupLocks).where(and(eq(chupLocks.chatId, cid), eq(chupLocks.userId, tid))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Unmuted!' }).catch(() => {});
    } else if (act === 'ban') {
      if (!await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => false)) return denied();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Banned!', show_alert: true }).catch(() => {});
    } else if (act === 'unban') {
      if (!await api.unbanChatMember({ chat_id: cid, user_id: tid, only_if_banned: true }).catch(() => false)) return denied();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Unbanned!' }).catch(() => {});
    } else if (act === 'kick') {
      if (!await api.banChatMember({ chat_id: cid, user_id: tid, until_date: nowSec() + 60 }).catch(() => false)) return denied();
      if (!await api.unbanChatMember({ chat_id: cid, user_id: tid, only_if_banned: true }).catch(() => false)) return denied();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '👢 Kicked!', show_alert: true }).catch(() => {});
    } else if (act === 'warn') {
      const cnt = await addWarning(cid, tid, 'Info panel warn');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⚠️ Warned (${cnt}/${await getGroupSetting(cid, 'warn_limit', '5')})` }).catch(() => {});
    } else if (act === 'clearwarns') {
      await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, cid), eq(groupWarnings.userId, tid))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Warnings cleared!' }).catch(() => {});
    } else if (act === 'approve') {
      const perms = await approveMemberWithDefaults(cid, tid, uid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🛡️ Approved!' }).catch(() => {});
      await edit(buildApprovePermsPanel(cid, tid, `User ${tid}`, perms));
      return true;
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    }
    await edit(await renderExactInfoCard(cid, { id: tid }, true, false));
    return true;
  }

  // B. Join Captcha Pro (`jc:{cid}:...`)
  if (data.startsWith('jc:')) {
    const parts = data.split(':');
    const cid = Number(parts[1] || 0);
    const act = parts[2] || 'open';
    if (!cid || !(await canManageGroupSettings(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    const cfg = await getJcCfg(cid);
    if (act === 'toggle' && !['captcha_enabled', 'join_req_captcha', 'welcome_dm_enabled'].includes(parts[3])) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Join requests require manual approval.', show_alert: true }).catch(() => {});
    } else if (act === 'toggle') {
      const k = parts[3];
      cfg[k] = !Boolean(cfg[k]);
      if (k === 'captcha_enabled') await setGroupSetting(cid, 'join_captcha_enabled', cfg[k] ? '1' : '0');
      await kv.set(JC_CFG_KEY(cid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${k}: ${cfg[k] ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'mode' && parts[3]) {
      cfg.mode = parts[3];
      await kv.set(JC_CFG_KEY(cid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Challenge mode → ${cfg.mode.toUpperCase()}` }).catch(() => {});
    } else if (act === 'delay') {
      const opts = [60, 120, 180, 300, 600];
      cfg.join_delay = opts[(opts.indexOf(Number(cfg.join_delay)) + 1) % opts.length];
      await setGroupSetting(cid, 'join_captcha_timeout', String(cfg.join_delay));
      await kv.set(JC_CFG_KEY(cid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Join Delay → ${cfg.join_delay}s` }).catch(() => {});
    } else if (act === 'unmute_stuck') {
      const count = await releasePendingCaptchas(cid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Released captcha locks: ' + count, show_alert: true });
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactJoinCaptchaPanel(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  // C. Sticker Ban Manager Pro v113.0 (`stban:{cid}:...`)
  if (data.startsWith('stban:')) {
    const parts = data.split(':');
    const cid = Number(parts[1] || 0);
    const act = parts[2] || 'open';
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'clear') {
      await safeRun(db.delete(bannedStickers).where(eq(bannedStickers.chatId, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared all banned stickers 🧹' }).catch(() => {});
      await edit(await renderExactStickerBanPro(cid, 'all', 0));
      return true;
    }
    if (act === 'del' && parts[3]) {
      const key = parts.slice(3).join(':');
      await safeRun(db.delete(bannedStickers).where(and(eq(bannedStickers.chatId, cid), eq(bannedStickers.setOrId, key))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Unbanned ${key} ✅` }).catch(() => {});
      await edit(await renderExactStickerBanPro(cid, 'all', 0));
      return true;
    }
    const tab = act === 'tab' ? (parts[3] || 'all') : 'all';
    const pg = act === 'tab' ? Number(parts[4] || 0) : 0;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactStickerBanPro(cid, tab, pg));
    return true;
  }

  // D. Reaction Lock Pro v112.1 (`rl:*`, `rlmod:*`)
  if (data.startsWith('rl:') || data.startsWith('rlmod:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    const cid = Number(parts[2] || 0);
    if (data.startsWith('rlmod:') && act === 'demote' && parts[3]) {
      const tid = Number(parts[3]);
      await api.promoteChatMember({ chat_id: cid, user_id: tid, can_manage_chat: false, can_delete_messages: false, can_restrict_members: false, can_pin_messages: false, can_invite_users: false }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⬇️ Admin demoted!', show_alert: true }).catch(() => {});
      return true;
    }
    const c = await getReactionLockCfg(cid);
    if (act === 'tog' && parts[3]) {
      c[parts[3]] = !Boolean(c[parts[3]]);
      await kv.set(RL_CFG_KEY(cid), c).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${parts[3]}: ${c[parts[3]] ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'unlock') {
      c.membersLocked = false;
      c.adminsLocked = false;
      await kv.set(RL_CFG_KEY(cid), c).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔓 All reaction locks cleared!', show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactReactionLockPanel(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  // E. Auto Deletion (`topic_autodelete:{cid}:...`)
  if (data.startsWith('topic_autodelete:')) {
    const parts = data.split(':');
    const cid = Number(parts[1] || 0);
    const act = parts[2] || 'open';
    const tid = Number(parts[3] || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'info') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Run /antispam or /topicautodelete inside any Forum Topic!', show_alert: true }).catch(() => {});
      return true;
    }
    const cur = (await db.select().from(topicAutoDeleteSettings).where(and(eq(topicAutoDeleteSettings.chatId, cid), eq(topicAutoDeleteSettings.threadId, tid))).get().catch(() => null)) || {
      chatId: cid, threadId: tid, enabled: false, intervalMinutes: 15, updatedAt: nowSec(),
    };
    if (act === 'toggle' || act === 'tog') {
      const nextOn = !Boolean(cur.enabled);
      await safeRun(db.insert(topicAutoDeleteSettings).values({ ...cur, enabled: nextOn }).onConflictDoUpdate({ target: [topicAutoDeleteSettings.chatId, topicAutoDeleteSettings.threadId], set: { enabled: nextOn } }));
      if (nextOn) await kv.set(`elisha:tad_on:${cid}:${tid}`, 1).catch(() => {});
      else await safeKvDel(`elisha:tad_on:${cid}:${tid}`);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto Deletion → ${nextOn ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'interval') {
      const opts = [5, 15, 30, 60, 360, 1440];
      const nxt = opts[(opts.indexOf(Number(cur.intervalMinutes)) + 1) % opts.length];
      await safeRun(db.insert(topicAutoDeleteSettings).values({ ...cur, intervalMinutes: nxt }).onConflictDoUpdate({ target: [topicAutoDeleteSettings.chatId, topicAutoDeleteSettings.threadId], set: { intervalMinutes: nxt } }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Interval → ${nxt} minutes` }).catch(() => {});
    } else if (act === 'threshold') {
      const opts = [25, 50, 100, 200, 500];
      const curT = Number((await kv.get(TAD_THRESH_KEY(cid)).catch(() => null)) || 50);
      const nxt = opts[(opts.indexOf(curT) + 1) % opts.length];
      await kv.set(TAD_THRESH_KEY(cid), nxt).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Cleanup batch size → ${nxt} msgs` }).catch(() => {});
    } else if (act === 'delete_now') {
      const due = await db.select().from(topicAutoDeleteMessages).where(and(eq(topicAutoDeleteMessages.chatId, cid), eq(topicAutoDeleteMessages.threadId, tid))).limit(30).all().catch(() => []);
      let del = 0;
      for (const m of due) {
        if (!await api.deleteMessage({ chat_id: m.chatId, message_id: m.messageId }).catch(() => false)) continue;
        await safeRun(db.delete(topicAutoDeleteMessages).where(and(eq(topicAutoDeleteMessages.chatId, m.chatId), eq(topicAutoDeleteMessages.threadId, m.threadId), eq(topicAutoDeleteMessages.messageId, m.messageId))));
        del += 1;
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted ${del} tracked message(s)!`, show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactAutoDeletionPanel(cid, tid));
    return true;
  }

  return false;
}

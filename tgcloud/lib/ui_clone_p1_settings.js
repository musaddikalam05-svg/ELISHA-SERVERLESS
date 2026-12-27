import { enforceToggleLock, enforceParentLock, NO_ACCESS_ALERT } from './settings_rbac.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, bannedWords, quietModeSettings, totalSilenceSettings, chupLocks } from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  formatMinuteClock,
  getGroupSetting,
  getGroupSettingsMap,
  nowSec,
  parseBoolSetting,
  safeRun,
  setGroupSetting,
} from './config.js';
import { hydrateAdvSettings, setAdvSettingsWizard } from './settings_ui.js';
import { startCustomQuietTimeWizard } from './phase4_studios.js';
import { renderJoinCaptchaPanel } from './phase6_studios.js';
import { renderTopicStickerDeletePanel } from './phase12_studios.js';
import { renderTopicAutoDeletePanel } from './phase13_studios.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { countAllowedLinks } from './ui_clone_p2_linktypes.js';

const PUNISH_CYCLE = ['delete', 'warn', 'mute', 'kick', 'ban'];
const PUNISH_LABELS = {
  delete: '🗑️ DELETE ONLY',
  warn: '⚠️ WARN',
  mute: '🔇 MUTE',
  kick: '👢 KICK',
  ban: '🔨 BAN',
};
const BW_DUR_CYCLE = [10, 30, 60, 360, 1440, 0];

function fmtDurMin(m) {
  const n = Number(m || 0);
  if (!n) return 'FOREVER';
  if (n < 60) return `${n}m`;
  if (n < 1440) return `${Math.round(n / 60)}h`;
  return `${Math.round(n / 1440)}d`;
}

async function getQuietRow(chatId) {
  const row = await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null);
  return row || {
    chatId,
    dayEnabled: false,
    dayStartMinute: 540,
    dayEndMinute: 1020,
    nightEnabled: false,
    nightStartMinute: 1380,
    nightEndMinute: 360,
    lastState: 'open',
    updatedAt: 0,
  };
}

async function saveQuietPatch(chatId, patch) {
  const cur = await getQuietRow(chatId);
  const next = { ...cur, ...patch, chatId, updatedAt: nowSec() };
  await safeRun(
    db.insert(quietModeSettings).values(next).onConflictDoUpdate({
      target: quietModeSettings.chatId,
      set: next,
    })
  );
  return next;
}

// ── 1. 🛡️ ANTI-SPAM HOME (Exact menu_callbacks.py `settings_antispam:`) ──
export async function renderExactAntiSpamHome(chatId) {
  const [advRaw, qm, bwRows, tsRow] = await Promise.all([
    getGroupSettingsMap(chatId),
    getQuietRow(chatId),
    db.select().from(bannedWords).where(eq(bannedWords.chatId, chatId)).all().catch(() => []),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
  ]);
  const adv = hydrateAdvSettings(advRaw);
  const wordsOn = Boolean(adv.banned_words_enabled);
  const floodOn = Number(adv.flood_limit || 0) >= 2;
  const linksOn = Boolean(adv.block_links);
  const qrOn = Boolean(adv.block_qr);
  const jcOn = parseBoolSetting(advRaw.join_captcha_enabled, false);
  const emOn = Boolean(adv.emergency_mute || tsRow?.enabled);

  const kb = [
    [{ text: `🚫 Banned Words · ${wordsOn ? '🟢 ON' : '🔴 OFF'} · ${bwRows.length}`, callback_data: `bw_settings:${chatId}:open` }],
    [{ text: `🌊 Flood Protection · ${floodOn ? '🟢 ON' : '🔴 OFF'}`, callback_data: `flood_settings:${chatId}:open` }],
    [{ text: `🔗 Link Restrictions · ${linksOn ? '🟢 ON' : '🔴 OFF'}`, callback_data: `link_settings:${chatId}:open` }],
    [
      { text: `⬛ QR Code Blocker · ${qrOn ? '🟢 ON' : '🔴 OFF'}`, callback_data: `qr_settings:${chatId}:open` },
      { text: `🌙 Night Mode · ${qm.nightEnabled ? 'ON' : 'OFF'}`, callback_data: `settings_nightmode:${chatId}` },
    ],
    [
      { text: `☀️ Class Mode · ${qm.dayEnabled ? 'ON' : 'OFF'}`, callback_data: `settings_daymode:${chatId}` },
      { text: `📢 Emergency Mute · ${emOn ? 'ON' : 'OFF'}`, callback_data: `settings_emergency_mute:${chatId}` },
    ],
    [
      { text: '⚠️ Warnings · ×1', callback_data: `antispam_action:${chatId}:warnings` },
      { text: '⚙️ General · ×4', callback_data: `antispam_action:${chatId}:general` },
    ],
    [{ text: '🧩 Sticker Delete Mode', callback_data: `sticker_delete:${chatId}:open` }],
    [{ text: '🧹 Auto Deletion', callback_data: `topic_autodelete:${chatId}:open:0` }],
    [{ text: `🛡️ Join Captcha · ${jcOn ? 'ON' : 'OFF'}`, callback_data: `jc:${chatId}:open` }],
    [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
  ];

  return {
    text:
      '🛡️ <b>Anti-Spam</b>\n\n' +
      '<i>Automatic protection — flood limits, link/word filtering, and quiet hours.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━',
    reply_markup: { inline_keyboard: kb },
  };
}

// ── 2. 🚫 BANNED WORDS SUB-PANEL (`bw_settings:`) ──
async function renderBwSettingsPanel(chatId) {
  const advRaw = await getGroupSettingsMap(chatId);
  const adv = hydrateAdvSettings(advRaw);
  const bOn = Boolean(adv.banned_words_enabled);
  const bAi = parseBoolSetting(advRaw.bw_ai_detect, true);
  const bPun = PUNISH_LABELS[advRaw.bw_punishment || 'mute'] || '🔇 MUTE';
  const bDur = fmtDurMin(advRaw.bw_mute_duration ?? 30);

  return {
    text: '🚫 <b>Banned Words</b>\n<i>Anti-Spam › Banned Words</i>\n━━━━━━━━━━━━━━━━━━━━',
    reply_markup: {
      inline_keyboard: [
        [{ text: `${bOn ? '🟢' : '⚪'} PROFANITY FILTER`, callback_data: `bw_settings:${chatId}:toggle` }],
        [{ text: `🤖 DISGUISED WORDS: ${bAi ? '🟢 ON' : '🔴 OFF'}`, callback_data: `bw_settings:${chatId}:ai` }],
        [{ text: `⚖️ FOUL PUNISHMENT: ${bPun}`, callback_data: `bw_settings:${chatId}:punish` }],
        [{ text: `⏱️ MUTE DURATION: ${bDur}`, callback_data: `bw_settings:${chatId}:dur` }],
        [
          { text: '◀️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 3. 🌊 FLOOD PROTECTION SUB-PANEL (`flood_settings:`) ──
async function renderFloodSettingsPanel(chatId) {
  const advRaw = await getGroupSettingsMap(chatId);
  const adv = hydrateAdvSettings(advRaw);
  const fLim = Number(adv.flood_limit || 0);
  const fOn = fLim >= 2;
  const fPun = PUNISH_LABELS[advRaw.flood_punishment || 'mute'] || '🔇 MUTE';

  return {
    text:
      '🌊 <b>Flood Protection</b>\n' +
      '<i>Anti-Spam › Flood Protection</i>\n' +
      '━━━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/setfloodlimit</b> — Sets how many rapid messages trigger flood action.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${fOn ? '🟢' : '⚪'} FLOOD PROTECTION`, callback_data: `flood_settings:${chatId}:toggle` },
          { text: `🔢 FLOOD MESSAGE LIMIT (${fLim || 5})`, callback_data: `flood_settings:${chatId}:limit` },
        ],
        [{ text: `⚖️ FLOOD PUNISHMENT: ${fPun}`, callback_data: `flood_settings:${chatId}:punish` }],
        [
          { text: '◀️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 4. 🔗 LINK RESTRICTIONS SUB-PANEL (`link_settings:`) ──
async function renderLinkSettingsPanel(chatId) {
  const advRaw = await getGroupSettingsMap(chatId);
  const adv = hydrateAdvSettings(advRaw);
  const lOn = Boolean(adv.block_links);
  const lPun = PUNISH_LABELS[advRaw.link_punishment || 'delete'] || '🗑️ DELETE ONLY';
  const sPun = PUNISH_LABELS[advRaw.scam_link_punishment || 'ban'] || '🔨 BAN';
  const { allowed, banned } = await countAllowedLinks(chatId, 'chat');

  return {
    text:
      '🔗 <b>Link Restrictions</b>\n' +
      '<i>Anti-Spam › Link Restrictions</i>\n' +
      '━━━━━━━━━━━━━━━━━━━━\n' +
      `Allowed types: <b>${allowed}</b> · Banned types: <b>${banned}</b>\n` +
      '<i>Tap Link Types to allow or ban specific platforms.</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: `${lOn ? '🟢' : '⚪'} LINK RESTRICTIONS`, callback_data: `link_settings:${chatId}:toggle` }],
        [{ text: `🎛 LINK TYPES (Allow/Ban) · ${allowed} Allowed`, callback_data: `ltr:open:chat:${chatId}` }],
        [{ text: `⚖️ LINK PUNISHMENT: ${lPun}`, callback_data: `link_settings:${chatId}:punish` }],
        [{ text: `⚖️ SCAM LINK PUNISHMENT: ${sPun}`, callback_data: `link_settings:${chatId}:scam` }],
        [
          { text: '◀️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 5. ⬛ QR CODE BLOCKER SUB-PANEL (`qr_settings:`) ──
async function renderQrSettingsPanel(chatId) {
  const advRaw = await getGroupSettingsMap(chatId);
  const adv = hydrateAdvSettings(advRaw);
  const qOn = Boolean(adv.block_qr);
  const qPun = PUNISH_LABELS[advRaw.qr_punishment || 'mute'] || '🔇 MUTE';

  return {
    text: '⬛ <b>QR Code Blocker</b>\n<i>Anti-Spam › QR Code Blocker</i>\n━━━━━━━━━━━━━━━━━━━━',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${qOn ? '🟢' : '⚪'} QR CODE BLOCKER`, callback_data: `qr_settings:${chatId}:toggle` },
          { text: `⚖️ QR PUNISHMENT: ${qPun}`, callback_data: `qr_settings:${chatId}:punish` },
        ],
        [
          { text: '◀️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 6. 🌙 NIGHT MODE & ☀️ CLASS MODE (Exact presets + Custom Time + Custom ON Notif + Easy Buttons!) ──
async function renderNightModePanel(chatId) {
  const [qm, admEx] = await Promise.all([
    getQuietRow(chatId),
    getGroupSetting(chatId, 'night_admins_exempt', '1'),
  ]);
  const adminsExempt = parseBoolSetting(admEx, true);
  return {
    text:
      '🌙 <b>Night Mode</b>\n' +
      '<i>Anti-Spam › Night Mode</i>\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      `🕘 <b>Current hours:</b> ${formatMinuteClock(qm.nightStartMinute)} – ${formatMinuteClock(qm.nightEndMinute)} IST\n` +
      `• <b>Status:</b> ${qm.nightEnabled ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Admins Exempt:</b> ${adminsExempt ? '🟢 YES' : '🔴 NO'}`,
    reply_markup: {
      inline_keyboard: [
        [{ text: qm.nightEnabled ? '🟢 NIGHT MODE' : '⚪ NIGHT MODE', callback_data: `nightmode_detail:${chatId}` }],
        [{ text: adminsExempt ? '🟢 ADMINS EXEMPT (NIGHT MODE)' : '⚪ ADMINS EXEMPT (NIGHT MODE)', callback_data: `nightmode_admins:${chatId}` }],
        [
          { text: '10 PM–6 AM', callback_data: `nightmode_action:${chatId}:22-6` },
          { text: '11 PM–6 AM', callback_data: `nightmode_action:${chatId}:23-6` },
        ],
        [
          { text: '12 AM–6 AM', callback_data: `nightmode_action:${chatId}:0-6` },
          { text: '11 PM–7 AM', callback_data: `nightmode_action:${chatId}:23-7` },
        ],
        [{ text: '10 PM–7 AM', callback_data: `nightmode_action:${chatId}:22-7` }],
        [{ text: '✏️ CUSTOM TIME...', callback_data: `nightmode_custom:${chatId}` }],
        [{ text: '🔘 ON NOTIFICATION BUTTON', callback_data: `nightmode_btn:${chatId}:open` }],
        [{ text: '📝 CUSTOM ON NOTIFICATION', callback_data: `qnotif:${chatId}:night:open` }],
        [
          { text: '⚡ Easy Buttons (Night ON)', callback_data: `ebtn:open:night_mode_on:${chatId}` },
          { text: '⚡ Easy Buttons (Night OFF)', callback_data: `ebtn:open:night_mode_off:${chatId}` },
        ],
        [
          { text: '⬅️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

async function renderDayModePanel(chatId) {
  const [qm, admEx] = await Promise.all([
    getQuietRow(chatId),
    getGroupSetting(chatId, 'day_admins_exempt', '1'),
  ]);
  const adminsExempt = parseBoolSetting(admEx, true);
  return {
    text:
      '☀️ <b>Class Mode</b>\n' +
      '<i>Anti-Spam › Class Mode</i>\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      `🕘 <b>Current hours:</b> ${formatMinuteClock(qm.dayStartMinute)} – ${formatMinuteClock(qm.dayEndMinute)} IST\n` +
      `• <b>Status:</b> ${qm.dayEnabled ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Admins Exempt:</b> ${adminsExempt ? '🟢 YES' : '🔴 NO'}`,
    reply_markup: {
      inline_keyboard: [
        [{ text: qm.dayEnabled ? '🟢 CLASS MODE' : '⚪ CLASS MODE', callback_data: `daymode_detail:${chatId}` }],
        [{ text: adminsExempt ? '🟢 ADMINS EXEMPT (CLASS MODE)' : '⚪ ADMINS EXEMPT (CLASS MODE)', callback_data: `daymode_admins:${chatId}` }],
        [
          { text: '8 AM–5 PM', callback_data: `daymode_action:${chatId}:8-17` },
          { text: '9 AM–5 PM', callback_data: `daymode_action:${chatId}:9-17` },
        ],
        [
          { text: '9 AM–6 PM', callback_data: `daymode_action:${chatId}:9-18` },
          { text: '10 AM–7 PM', callback_data: `daymode_action:${chatId}:10-19` },
        ],
        [{ text: '7 AM–3 PM', callback_data: `daymode_action:${chatId}:7-15` }],
        [{ text: '✏️ CUSTOM TIME...', callback_data: `daymode_custom:${chatId}` }],
        [{ text: '🔘 ON NOTIFICATION BUTTON', callback_data: `daymode_btn:${chatId}:open` }],
        [{ text: '📝 CUSTOM ON NOTIFICATION', callback_data: `qnotif:${chatId}:day:open` }],
        [
          { text: '⚡ Easy Buttons (Class ON)', callback_data: `ebtn:open:day_mode_on:${chatId}` },
          { text: '⚡ Easy Buttons (Class OFF)', callback_data: `ebtn:open:day_mode_off:${chatId}` },
        ],
        [
          { text: '⬅️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 7. 📢 EMERGENCY MUTE & TOTAL SILENCE (`settings_emergency_mute:`) ──
async function renderEmergencyMutePanel(chatId) {
  const [advRaw, tsRow] = await Promise.all([
    getGroupSettingsMap(chatId),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
  ]);
  const adv = hydrateAdvSettings(advRaw);
  const emOn = Boolean(adv.emergency_mute);
  const admEx = parseBoolSetting(advRaw.emergency_admins_exempt, true);
  const tsOn = Boolean(tsRow?.enabled);

  return {
    text:
      '📢 <b>Emergency Mute &amp; Total Silence</b>\n' +
      '<i>Anti-Spam › Emergency Mute</i>\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      `• <b>Emergency Mute:</b> ${emOn ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Total Silence:</b> ${tsOn ? '🔴 ON' : '⚪ OFF'}\n` +
      `• <b>Admins Exempt:</b> ${admEx ? '🟢 ON' : '⚪ OFF'}`,
    reply_markup: {
      inline_keyboard: [
        [{ text: emOn ? '🟢 Emergency Mute · ON' : '⚪ Emergency Mute · OFF', callback_data: `emergency_mute_action:${chatId}:toggle` }],
        [{ text: admEx ? '🟢 Admins Exempt · ON' : '⚪ Admins Exempt · OFF', callback_data: `emergency_mute_action:${chatId}:admins` }],
        [{ text: tsOn ? '🔴 TOTAL SILENCE · ON' : '⚪ TOTAL SILENCE · OFF', callback_data: `total_silence_action:${chatId}:toggle` }],
        [
          { text: '⚡ Silence Buttons', callback_data: `ebtn:open:total_silence_on:${chatId}` },
          { text: '⚡ Emergency Buttons', callback_data: `ebtn:open:emergency_mute_on:${chatId}` },
        ],
        [
          { text: '⬅️ BACK', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 8. 💬 CHATTY AI & PERSONALITY (`settings_chatty_ai:`) ──
async function renderExactChattyAiPanel(chatId) {
  const [g, raw] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    getGroupSettingsMap(chatId),
  ]);
  const textOn = g ? Boolean(g.aiEnabled) : true;
  const pers = String(raw.ai_personality || 'neutral');
  const jumpIn = parseBoolSetting(raw.ai_jumpin, false);
  const jumpNudge = parseBoolSetting(raw.ai_jumpinnudge, false);
  const jumpNudge2 = parseBoolSetting(raw.ai_jumpin_nudge, false);

  const activeLbl = {
    ultraflirtmode: '💘 UltraFlirt',
    flirtmode: '😘 FlirtMode',
    roastmode: '🔥 RoastMode',
    groupchatty: '🗣 GroupChatty',
  }[pers] || '🙂 Neutral';

  const st = (b) => (b ? '🟢' : '⚪');
  return {
    text:
      '💬 <b>Chatty AI &amp; Personality</b>\n\n' +
      `• Master Text AI: <b>${textOn ? '🟢 ON' : '🔴 OFF'}</b>\n` +
      `• Active Personality: <b>${activeLbl}</b>\n\n` +
      '<i>Choose 1 personality mode at a time. Jump-In &amp; Nudge switches control unprompted group replies independently.</i>\n' +
      '━━━━━━━━━━━━━━━━━━',
    reply_markup: {
      inline_keyboard: [
        [{ text: `💬 Text AI Master: ${textOn ? '🟢 ON' : '🔴 OFF'}`, callback_data: `chatty_action:${chatId}:text` }],
        [
          { text: `${st(pers === 'groupchatty')} GroupChatty`, callback_data: `chatty_action:${chatId}:groupchatty` },
          { text: `${st(pers === 'roastmode')} RoastMode`, callback_data: `chatty_action:${chatId}:roastmode` },
        ],
        [
          { text: `${st(pers === 'flirtmode')} FlirtMode`, callback_data: `chatty_action:${chatId}:flirtmode` },
          { text: `${st(pers === 'ultraflirtmode')} UltraFlirt`, callback_data: `chatty_action:${chatId}:ultraflirtmode` },
        ],
        [
          { text: `${st(jumpIn)} Jump-In`, callback_data: `chatty_action:${chatId}:jumpin` },
          { text: `${st(jumpNudge)} Jump-In Nudge`, callback_data: `chatty_action:${chatId}:jumpinnudge` },
        ],
        [{ text: `📂 Jump-In Nudge · ×2 ${st(jumpNudge2)}`, callback_data: `chatty_action:${chatId}:jumpin_nudge` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

// ── 9. 🔨 MODERATION + BAN & KICK + MUTE + WARNINGS (Exact menu_callbacks.py!) ──
function renderExactModerationPanel(chatId) {
  return {
    text:
      '🔨 <b>Moderation</b>\n\n' +
      '<i>Bans, mutes, warnings, and message cleanup.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      '⚠️ <b>WARNINGS</b>\n' +
      "▸ <b>/warn</b> — Reply to a member's message to issue a formal warning.\n\n" +
      '▸ <b>/unwarn</b> &amp; <b>/warns</b> — Remove or inspect member warnings.\n\n' +
      '▸ <b>/ban</b>, <b>/mute</b>, <b>/kick</b>, <b>/chup</b> — Instant moderation tools.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⛔ Ban & Kick · ×3', callback_data: `settings_ban:${chatId}` },
          { text: '🔇 Mute · ×3', callback_data: `settings_mute:${chatId}` },
        ],
        [
          { text: '⚠️ Warnings · ×3', callback_data: `settings_warnings:${chatId}` },
          { text: '🧹 Bulk Clear · ×2', callback_data: `moderation_action:${chatId}:purge` },
        ],
        [{ text: '🚩 /report', callback_data: `moderation_action:${chatId}:report` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

function renderExactBanKickPanel(chatId) {
  return {
    text:
      '⛔ <b>Ban &amp; Kick</b>\n\n' +
      '<i>Moderation › Ban &amp; Kick</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/ban</b> — Bans a user. Reply to a message or provide the user ID in the group.\n\n' +
      '▸ <b>/unban</b> — Reverses a ban. Reply to a message or provide the user ID in the group.\n\n' +
      '▸ <b>/kick</b> — Removes a user. They can rejoin the group later.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⛔ /ban', callback_data: `ban_action:${chatId}:ban` },
          { text: '✅ /unban', callback_data: `ban_action:${chatId}:unban` },
        ],
        [{ text: '👢 /kick', callback_data: `ban_action:${chatId}:kick` }],
        [
          { text: '⬅️ Back', callback_data: `settings_moderation:${chatId}` },
          { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

function renderExactMutePanel(chatId) {
  return {
    text:
      '🔇 <b>Mute</b>\n\n' +
      '<i>Moderation › Mute</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/mute</b> — Mutes a user. Reply/user_id in-group, or DM me for a group+member picker.\n\n' +
      '▸ <b>/unmute</b> — Reverses a mute. Reply/user_id in-group, or DM me for a group+member picker.\n\n' +
      '▸ <b>/unmuteall</b> — Unmutes everyone muted via /mute, warning auto-mute, or /chup.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔇 /mute', callback_data: `pmd:grp:${chatId}` },
          { text: '🔊 /unmute', callback_data: `pmd:grp:${chatId}` },
        ],
        [{ text: '🔊 Unmute everyone', callback_data: `mute_action:${chatId}:all` }],
        [
          { text: '⬅️ Back', callback_data: `settings_moderation:${chatId}` },
          { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

function renderExactWarningsPanel(chatId) {
  return {
    text:
      '⚠️ <b>Warnings</b>\n\n' +
      '<i>Moderation › Warnings</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/warn</b> — Issues a formal warning. Hitting the limit auto-escalates.\n\n' +
      '▸ <b>/unwarn</b> — Removes one warning from a user.\n\n' +
      "▸ <b>/warns</b> — Shows a user's current warning count.",
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⚠️ /warn', callback_data: `warnings_action:${chatId}:warn` },
          { text: '↩️ /unwarn', callback_data: `warnings_action:${chatId}:unwarn` },
        ],
        [{ text: '📋 /warns', callback_data: `warnings_action:${chatId}:warns` }],
        [
          { text: '⬅️ Back', callback_data: `settings_moderation:${chatId}` },
          { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// ── 10. 👋 WELCOME & 🚪 LEAVE MESSAGES (Exact menu_callbacks.py!) ──
async function renderExactWelcomePanel(chatId) {
  const g = await db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null);
  const wOn = Boolean(g?.welcomeEnabled);
  return {
    text:
      '👋 <b>Welcome Messages</b>\n\n' +
      "<i>What new members see when they join, and whether it's shown at all.</i>\n\n" +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/setwelcome</b> — Sets or edits the new-member welcome text.\n\n' +
      '▸ <b>/welcome</b> — Turns welcome messages back on.\n\n' +
      '▸ <b>/welcomeoff</b> — Silences welcome messages without deleting the saved text.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✏️ Welcome Message Text', callback_data: `welcome_action:${chatId}:text` },
          { text: `${wOn ? '🟢' : '⚪'} Welcome Greetings`, callback_data: `welcome_action:${chatId}:status` },
        ],
        [
          { text: '🟢 /welcome', callback_data: `welcome_action:${chatId}:on` },
          { text: '🔴 /welcomeoff', callback_data: `welcome_action:${chatId}:off` },
        ],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

async function renderExactLeavePanel(chatId) {
  const lOn = parseBoolSetting(await getGroupSetting(chatId, 'leave_enabled', '0'), false);
  return {
    text:
      '🚪 <b>Leave Messages</b>\n\n' +
      "<i>What the group sees when a member leaves, and whether it's shown at all.</i>\n\n" +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/setleave</b> — Sets or edits the member-departure goodbye text.\n\n' +
      '▸ <b>/leaveon</b> — Turns leave messages back on.\n\n' +
      '▸ <b>/leaveoff</b> — Silences leave messages without deleting the saved text.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✏️ Leave Message Text', callback_data: `leave_action:${chatId}:text` },
          { text: `${lOn ? '🟢' : '⚪'} Leave Messages`, callback_data: `leave_action:${chatId}:status` },
        ],
        [
          { text: '🟢 /leaveon', callback_data: `leave_action:${chatId}:on` },
          { text: '🔴 /leaveoff', callback_data: `leave_action:${chatId}:off` },
        ],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

// ── 11. ⚙️ SETTINGS & UTILITY, 📢 TAGGING & BROADCAST, 📊 QUIZ & POLLS, 🏆 ENGAGEMENT, SECTIONS ──
function renderExactUtilityPanel(chatId) {
  return {
    text:
      '⚙️ <b>Settings &amp; Utility</b>\n\n' +
      '<i>Rules, notes, pins, and other everyday group admin tools.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      "▸ <b>/settings</b> — Shows the group's full settings overview.\n" +
      '▸ <b>/pin</b> — Pins a message (reply to it).\n' +
      '▸ <b>/unpin</b> — Unpins a message.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📜 Rules · ×2', callback_data: `utility_action:${chatId}:rules` },
          { text: '👤 Member Actions · ×3', callback_data: `utility_action:${chatId}:members` },
        ],
        [
          { text: '📝 Notes · ×3', callback_data: `utility_action:${chatId}:notes` },
          { text: '⚙️ /settings', callback_data: `utility_action:${chatId}:settings` },
        ],
        [
          { text: '📌 /pin', callback_data: `utility_action:${chatId}:pin` },
          { text: '📌 /unpin', callback_data: `utility_action:${chatId}:unpin` },
        ],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

function renderExactQuizPollsPanel(chatId) {
  return {
    text:
      '📊 <b>Quiz &amp; Polls</b>\n\n' +
      '<i>Attendance and subject polls for quiz nights, plus non-voter nudges.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n\n' +
      '▸ <b>/quizpoll</b> — Posts a quiz-attendance poll.\n\n' +
      "▸ <b>/subjectpoll</b> — Posts a poll for the group to vote on tonight's quiz subject.\n\n" +
      '▸ <b>/endsubjectpoll</b> — Closes the subject poll and announces the winning subject.\n\n' +
      "▸ <b>/tonightsquiz</b> — Shows tonight's decided quiz subject/details.\n\n" +
      '▸ <b>/poll</b> — Quick generic poll. Type <code>/voting Question | Opt1 | Opt2</code>.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📥 Post quiz poll now', callback_data: `quizpoll_action:${chatId}:quiz` },
          { text: '📥 Post subject poll now', callback_data: `quizpoll_action:${chatId}:subject` },
        ],
        [
          { text: '🏁 Close subject poll', callback_data: `quizpoll_action:${chatId}:end` },
          { text: "🌟 View tonight's quiz", callback_data: `quizpoll_action:${chatId}:tonight` },
        ],
        [{ text: '📊 How to create a custom poll', callback_data: `quizpoll_action:${chatId}:custom` }],
        [{ text: '🔔 Send poll reminder now', callback_data: `quizpoll_action:${chatId}:reminder` }],
        [{ text: '🎯 Post winning subject quiz', callback_data: `quizpoll_action:${chatId}:adaptive` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` }],
      ],
    },
  };
}

async function renderExactSectionPanel(chatId, section) {
  if (section === 'neet') {
    const cur = (await getGroupSetting(chatId, 'exam_target', 'NEET')) || 'NEET';
    return {
      text: `🧬 <b>Exam Target: ${escapeHtml(cur)}</b>\n\nChoose the primary target exam for quizzes &amp; syllabus cards in this group:`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: `${cur === 'NEET' ? '🟢 ' : ''}NEET`, callback_data: `settings_examset:${chatId}:NEET` },
            { text: `${cur === 'JEE' ? '🟢 ' : ''}JEE`, callback_data: `settings_examset:${chatId}:JEE` },
            { text: `${cur === 'NEET + JEE' ? '🟢 ' : ''}NEET + JEE`, callback_data: `settings_examset:${chatId}:NEET + JEE` },
          ],
          [{ text: '◀️ Back to Settings', callback_data: `settings_group:${chatId}` }],
        ],
      },
    };
  }
  const map = {
    study: '📈 <b>Study Tracker</b>\n\nMembers can log daily Physics/Chemistry/Biology hours via <code>/tracker</code> &amp; view group ranks via <code>/studyboard</code>.',
    syllabus: '📚 <b>Syllabus Lookups</b>\n\nInstant NCERT &amp; batch planners active via <code>/yakeen</code>, <code>/rts</code>, <code>/books</code>, <code>/find</code>, and <code>/app</code>.',
    premium: '⭐ <b>Premium</b>\n\nGlobal Premium UI Engine v102.3 (4-Color Buttons + Smart Quotes) is ACTIVE. Customize via <code>/premiumui</code> or <code>/app</code>.',
  };
  return {
    text: map[section] || '⚙️ <b>Settings Section</b>',
    reply_markup: { inline_keyboard: [[{ text: '◀️ Back to Settings', callback_data: `settings_group:${chatId}` }]] },
  };
}

// ==============================================================================
// MASTER PHASE 1 CALLBACK ROUTER (EXACT `/settings` SUB-PANELS & LIVE ACTIONS!)
// ==============================================================================
const P1_PREFIXES = [
  'settings_antispam:', 'bw_settings:', 'flood_settings:', 'link_settings:', 'qr_settings:',
  'settings_nightmode:', 'nightmode_detail:', 'nightmode_admins:', 'nightmode_action:', 'nightmode_custom:',
  'settings_daymode:', 'daymode_detail:', 'daymode_admins:', 'daymode_action:', 'daymode_custom:',
  'settings_emergency_mute:', 'emergency_mute_action:', 'total_silence_action:',
  'settings_chatty_ai:', 'chatty_action:',
  'settings_moderation:', 'settings_ban:', 'settings_mute:', 'settings_warnings:',
  'moderation_action:', 'ban_action:', 'mute_action:', 'warnings_action:',
  'settings_welcome:', 'welcome_action:', 'settings_leave:', 'leave_action:',
  'settings_utility:', 'utility_action:',
  'settings_quiz_polls:', 'quizpoll_action:',
  'settings_section:', 'settings_examset:', 'antispam_action:', 'sticker_delete:',
];

export async function handleUiCloneP1SettingsCallback(cq) {
  const data = String(cq.data || '');
  if (!P1_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  const parts = data.split(':');
  const prefix = parts[0];
  const cid = Number(parts[1] || 0);
  if (!cid || !(await canManageGroupSettings(cid, uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: NO_ACCESS_ALERT, show_alert: true }).catch(() => {});
    return true;
  }

  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      reply_markup: v.reply_markup,
      disable_web_page_preview: true,
    }).catch(() => {});
  };

  // 1. Anti-Spam & sub-panels
  if (prefix === 'settings_antispam') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactAntiSpamHome(cid));
    return true;
  }
  if (prefix === 'bw_settings') {
    const act = parts[2] || 'open';
    if (['punish', 'dur'].includes(act) && !await enforceParentLock(cq, cid, 'antispam:words', 'Profanity Filter')) return true;
    const raw = await getGroupSettingsMap(cid);
    const adv = hydrateAdvSettings(raw);
    if (act === 'toggle') {
      const nxt = !Boolean(adv.banned_words_enabled);
      if (!await enforceToggleLock(cq, cid, 'antispam:words', 'Profanity Filter', nxt)) return true;
      await setGroupSetting(cid, 'banned_words_enabled', nxt ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Profanity Filter ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'ai') {
      const nxt = !parseBoolSetting(raw.bw_ai_detect, true);
      if (!await enforceToggleLock(cq, cid, 'antispam:bw_ai', 'AI Profanity Detect', nxt)) return true;
      await setGroupSetting(cid, 'bw_ai_detect', nxt ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🤖 Disguised Words ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'punish') {
      const cur = raw.bw_punishment || 'mute';
      const nxt = PUNISH_CYCLE[(PUNISH_CYCLE.indexOf(cur) + 1) % PUNISH_CYCLE.length];
      await setGroupSetting(cid, 'bw_punishment', nxt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Foul Punishment: ${PUNISH_LABELS[nxt]}` }).catch(() => {});
    } else if (act === 'dur') {
      const cur = Number(raw.bw_mute_duration ?? 30);
      const nxt = BW_DUR_CYCLE[(BW_DUR_CYCLE.indexOf(cur) + 1) % BW_DUR_CYCLE.length];
      await setGroupSetting(cid, 'bw_mute_duration', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Mute Duration: ${fmtDurMin(nxt)}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderBwSettingsPanel(cid));
    return true;
  }
  if (prefix === 'flood_settings') {
    const act = parts[2] || 'open';
    if (['punish', 'limit'].includes(act) && !await enforceParentLock(cq, cid, 'antispam:flood', 'Flood Protection')) return true;
    const raw = await getGroupSettingsMap(cid);
    const curLim = Number(hydrateAdvSettings(raw).flood_limit || 0);
    if (act === 'toggle') {
      const nxt = curLim >= 2 ? 0 : Number(raw.flood_previous_limit || 5);
      if (!await enforceToggleLock(cq, cid, 'antispam:flood', 'Flood Protection', Boolean(nxt))) return true;
      if (curLim >= 2) await setGroupSetting(cid, 'flood_previous_limit', String(curLim));
      await setGroupSetting(cid, 'flood_limit', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Flood Protection ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'limit') {
      const lims = [3, 5, 8, 12, 20];
      const nxt = lims[(lims.indexOf(curLim) + 1) % lims.length];
      await setGroupSetting(cid, 'flood_limit', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Flood Limit → ${nxt} msgs/10s` }).catch(() => {});
    } else if (act === 'punish') {
      const cur = raw.flood_punishment || 'mute';
      const nxt = PUNISH_CYCLE[(PUNISH_CYCLE.indexOf(cur) + 1) % PUNISH_CYCLE.length];
      await setGroupSetting(cid, 'flood_punishment', nxt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Flood Punishment: ${PUNISH_LABELS[nxt]}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderFloodSettingsPanel(cid));
    return true;
  }
  if (prefix === 'link_settings') {
    const act = parts[2] || 'open';
    if (['punish', 'scam'].includes(act) && !await enforceParentLock(cq, cid, 'antispam:links', 'Link Restrictions')) return true;
    const raw = await getGroupSettingsMap(cid);
    const adv = hydrateAdvSettings(raw);
    if (act === 'toggle') {
      const nxt = !Boolean(adv.block_links);
      if (!await enforceToggleLock(cq, cid, 'antispam:links', 'Link Restrictions', nxt)) return true;
      await setGroupSetting(cid, 'block_links', nxt ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Link Restrictions ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'punish' || act === 'scam') {
      const k = act === 'scam' ? 'scam_link_punishment' : 'link_punishment';
      const cur = raw[k] || (act === 'scam' ? 'ban' : 'delete');
      const nxt = PUNISH_CYCLE[(PUNISH_CYCLE.indexOf(cur) + 1) % PUNISH_CYCLE.length];
      await setGroupSetting(cid, k, nxt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Punishment: ${PUNISH_LABELS[nxt]}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderLinkSettingsPanel(cid));
    return true;
  }
  if (prefix === 'qr_settings') {
    const act = parts[2] || 'open';
    if (['punish'].includes(act) && !await enforceParentLock(cq, cid, 'antispam:qr', 'QR Code Blocker')) return true;
    const raw = await getGroupSettingsMap(cid);
    const adv = hydrateAdvSettings(raw);
    if (act === 'toggle') {
      const nxt = !Boolean(adv.block_qr);
      if (!await enforceToggleLock(cq, cid, 'antispam:qr', 'QR Code Blocker', nxt)) return true;
      await setGroupSetting(cid, 'block_qr', nxt ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `QR Code Blocker ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'punish') {
      const cur = raw.qr_punishment || 'mute';
      const nxt = PUNISH_CYCLE[(PUNISH_CYCLE.indexOf(cur) + 1) % PUNISH_CYCLE.length];
      await setGroupSetting(cid, 'qr_punishment', nxt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `QR Punishment: ${PUNISH_LABELS[nxt]}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderQrSettingsPanel(cid));
    return true;
  }

  // 2. Night Mode & Class Mode
  if (prefix === 'settings_nightmode' || prefix === 'nightmode_detail' || prefix === 'nightmode_admins' || prefix === 'nightmode_action' || prefix === 'nightmode_custom') {
    if (prefix === 'nightmode_custom') {
      if (!await enforceParentLock(cq, cid, 'night_mode', 'Night Mode')) return true;
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await startCustomQuietTimeWizard(uid, cq.message.chat.id, cid, 'night');
      return true;
    }
    if (prefix === 'nightmode_detail') {
      const qm = await getQuietRow(cid);
      if (!await enforceToggleLock(cq, cid, 'night_mode', 'Night Mode', !qm.nightEnabled)) return true;
      await saveQuietPatch(cid, { nightEnabled: !qm.nightEnabled });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Night Mode ${!qm.nightEnabled ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (prefix === 'nightmode_admins') {
      if (!await enforceParentLock(cq, cid, 'night_mode', 'Night Mode')) return true;
      const cur = parseBoolSetting(await getGroupSetting(cid, 'night_admins_exempt', '1'), true);
      await setGroupSetting(cid, 'night_admins_exempt', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Admins Exempt ${!cur ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (prefix === 'nightmode_action' && parts[2]) {
      if (!await enforceParentLock(cq, cid, 'night_mode', 'Night Mode')) return true;
      const [sh, eh] = parts[2].split('-').map(Number);
      await saveQuietPatch(cid, { nightStartMinute: sh * 60, nightEndMinute: eh * 60, nightEnabled: true });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Night Mode hours updated 🌙' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderNightModePanel(cid));
    return true;
  }
  if (prefix === 'settings_daymode' || prefix === 'daymode_detail' || prefix === 'daymode_admins' || prefix === 'daymode_action' || prefix === 'daymode_custom') {
    if (prefix === 'daymode_custom') {
      if (!await enforceParentLock(cq, cid, 'class_mode', 'Class Mode')) return true;
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await startCustomQuietTimeWizard(uid, cq.message.chat.id, cid, 'day');
      return true;
    }
    if (prefix === 'daymode_detail') {
      const qm = await getQuietRow(cid);
      if (!await enforceToggleLock(cq, cid, 'class_mode', 'Class Mode', !qm.dayEnabled)) return true;
      await saveQuietPatch(cid, { dayEnabled: !qm.dayEnabled });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Class Mode ${!qm.dayEnabled ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (prefix === 'daymode_admins') {
      if (!await enforceParentLock(cq, cid, 'class_mode', 'Class Mode')) return true;
      const cur = parseBoolSetting(await getGroupSetting(cid, 'day_admins_exempt', '1'), true);
      await setGroupSetting(cid, 'day_admins_exempt', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Admins Exempt ${!cur ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (prefix === 'daymode_action' && parts[2]) {
      if (!await enforceParentLock(cq, cid, 'class_mode', 'Class Mode')) return true;
      const [sh, eh] = parts[2].split('-').map(Number);
      await saveQuietPatch(cid, { dayStartMinute: sh * 60, dayEndMinute: eh * 60, dayEnabled: true });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Class Mode hours updated ☀️' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderDayModePanel(cid));
    return true;
  }

  // 3. Emergency Mute & Total Silence
  if (prefix === 'settings_emergency_mute' || prefix === 'emergency_mute_action' || prefix === 'total_silence_action') {
    if (prefix === 'emergency_mute_action') {
      const act = parts[2];
      if (act === 'toggle') {
        const cur = hydrateAdvSettings(await getGroupSettingsMap(cid)).emergency_mute;
        if (!await enforceToggleLock(cq, cid, 'emergency_mute', 'Emergency Mute', !cur)) return true;
        await setGroupSetting(cid, 'emergency_mute', cur ? '0' : '1');
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Emergency Mute ${!cur ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
      } else if (act === 'admins') {
        if (!await enforceParentLock(cq, cid, 'emergency_mute', 'Emergency Mute')) return true;
        const cur = parseBoolSetting(await getGroupSetting(cid, 'emergency_admins_exempt', '1'), true);
        await setGroupSetting(cid, 'emergency_admins_exempt', cur ? '0' : '1');
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Admins Exempt ${!cur ? 'ON' : 'OFF'}` }).catch(() => {});
      }
    } else if (prefix === 'total_silence_action') {
      const cur = await db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, cid)).get().catch(() => null);
      const nxt = !(cur && cur.enabled);
      if (!await enforceToggleLock(cq, cid, 'total_silence', 'Total Silence', nxt)) return true;
      await safeRun(db.insert(totalSilenceSettings).values({ chatId: cid, enabled: nxt, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: nxt, updatedAt: nowSec() } }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `TOTAL SILENCE ${nxt ? 'ON 🔴' : 'OFF ⚪'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderEmergencyMutePanel(cid));
    return true;
  }

  // 4. Sticker Delete & Anti-Spam misc actions
  if (prefix === 'sticker_delete') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderTopicStickerDeletePanel(cid, cq.message?.message_thread_id || 0, cq.message?.chat?.title || 'Group'));
    return true;
  }
  if (prefix === 'antispam_action') {
    const act = parts[2];
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (act === 'warnings') {
      await edit(renderExactWarningsPanel(cid));
    } else {
      await edit(await renderTopicAutoDeletePanel(cid, 0, cq.message?.chat?.title || 'Group'));
    }
    return true;
  }

  // 5. Chatty AI
  if (prefix === 'settings_chatty_ai' || prefix === 'chatty_action') {
    if (prefix === 'chatty_action' && parts[2]) {
      const act = parts[2];
      if (act === 'text') {
        const g = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
        const nxt = !(g ? Boolean(g.aiEnabled) : true);
        if (!await enforceToggleLock(cq, cid, 'chatty:text', 'Chatty AI (Text)', nxt)) return true;
        await safeRun(db.update(groups).set({ aiEnabled: nxt }).where(eq(groups.id, cid)));
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Master Text AI ${nxt ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
      } else if (['groupchatty', 'roastmode', 'flirtmode', 'ultraflirtmode'].includes(act)) {
        const cur = (await getGroupSetting(cid, 'ai_personality', 'neutral')) || 'neutral';
        const nxt = cur === act ? 'neutral' : act;
        if (!await enforceToggleLock(cq, cid, `chatty:${act}`, `Chatty AI (${act.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())})`, nxt === act)) return true;
        await setGroupSetting(cid, 'ai_personality', nxt);
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Personality → ${nxt.toUpperCase()}` }).catch(() => {});
      } else if (['jumpin', 'jumpinnudge', 'jumpin_nudge'].includes(act)) {
        const cur = parseBoolSetting(await getGroupSetting(cid, `ai_${act}`, '0'), false);
        if (!await enforceToggleLock(cq, cid, `chatty:${act}`, `Chatty AI (${act.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())})`, !cur)) return true;
        await setGroupSetting(cid, `ai_${act}`, cur ? '0' : '1');
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${act}: ${!cur ? 'ON 🟢' : 'OFF'}` }).catch(() => {});
      }
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactChattyAiPanel(cid));
    return true;
  }

  // 6. Moderation, Ban, Mute, Warnings
  if (prefix === 'settings_moderation') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactModerationPanel(cid));
    return true;
  }
  if (prefix === 'settings_ban') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactBanKickPanel(cid));
    return true;
  }
  if (prefix === 'settings_mute') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactMutePanel(cid));
    return true;
  }
  if (prefix === 'settings_warnings') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactWarningsPanel(cid));
    return true;
  }
  if (prefix === 'mute_action' && parts[2] === 'all') {
    await safeRun(db.delete(chupLocks).where(eq(chupLocks.chatId, cid)));
    await safeRun(db.insert(totalSilenceSettings).values({ chatId: cid, enabled: false, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: false, updatedAt: nowSec() } }));
    await api.setChatPermissions({ chat_id: cid, permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true } }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Unmuted everyone in group!', show_alert: true }).catch(() => {});
    return true;
  }
  if (['moderation_action', 'ban_action', 'warnings_action', 'utility_action', 'broadcast_action', 'engagement_action'].includes(prefix)) {
    const act = parts[2] || '';
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Run /${act || 'settings'} inside the group or DM studio!`, show_alert: false }).catch(() => {});
    return true;
  }

  // 7. Welcome & Leave Messages
  if (prefix === 'settings_welcome' || prefix === 'welcome_action') {
    const act = parts[2] || '';
    if (act === 'on' || act === 'off') {
      await safeRun(db.update(groups).set({ welcomeEnabled: act === 'on' }).where(eq(groups.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Welcome Messages ${act === 'on' ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'text') {
      await setAdvSettingsWizard(uid, cid, 'welcome_text', 'welcome');
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✏️ Send new Welcome Message text (use <code>{name}</code> for member name; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactWelcomePanel(cid));
    return true;
  }
  if (prefix === 'settings_leave' || prefix === 'leave_action') {
    const act = parts[2] || '';
    if (act === 'on' || act === 'off') {
      await setGroupSetting(cid, 'leave_enabled', act === 'on' ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Leave Messages ${act === 'on' ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else if (act === 'text') {
      await setAdvSettingsWizard(uid, cid, 'leave_text', 'leave');
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✏️ Send new Leave Message text (use <code>{name}</code>; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactLeavePanel(cid));
    return true;
  }

  // 8. Utility, Broadcast, Quiz & Polls, Engagement, Sections
  if (prefix === 'settings_utility') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactUtilityPanel(cid));
    return true;
  }
  if (prefix === 'settings_quiz_polls') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactQuizPollsPanel(cid));
    return true;
  }
  if (prefix === 'quizpoll_action') {
    const act = parts[2] || '';
    if (act === 'quiz') {
      const q = await pickRandomQuestion({});
      if (q) await sendQuestionPoll(cid, q, { prefixTag: '📊 QUIZ' });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: q ? '📥 Posted Quiz Poll to group!' : 'No question found', show_alert: true }).catch(() => {});
    } else {
      const key = 'subject_poll:' + cid;
      const state = await kv.get(key);
      const alert = text => api.answerCallbackQuery({ callback_query_id: cq.id, text, show_alert: true });
      if (act === 'subject') {
        if (state?.open) await alert('Close the current subject poll first.');
        else {
          const sent = await api.sendPoll({
            chat_id: cid, question: '📚 Vote for tonight’s quiz subject',
            options: ['Physics','Chemistry','Botany','Zoology','Mixed'].map(text => ({ text })), is_anonymous: false,
          }).catch(() => null);
          if (sent?.message_id) await kv.set(key, { open: true, message: sent.message_id }, { ttl: 86400 });
          await alert(sent?.message_id ? 'Posted subject poll.' : 'Telegram could not post this poll.');
        }
      } else if (act === 'custom') {
        await alert('Use /voting Question | Option 1 | Option 2 in the group.');
      } else if (!state) await alert('Post a subject poll first.');
      else if (act === 'end' && state.open) {
        const poll = await api.stopPoll({ chat_id: cid, message_id: state.message }).catch(() => null);
        if (!poll?.options?.length) await alert('Telegram could not close this poll.');
        else {
          const ranked = [...poll.options].sort((a,b) => b.voter_count - a.voter_count);
          const winner = ranked[0].voter_count > ranked[1]?.voter_count ? ranked[0].text : 'Mixed';
          await kv.set(key, { open: false, winner }, { ttl: 86400 });
          await api.sendMessage({ chat_id: cid, text: 'Tonight’s quiz: ' + winner });
          await alert('Poll closed. Subject: ' + winner);
        }
      } else if (act === 'reminder' && state.open) {
        const sent = await api.sendMessage({ chat_id: cid, text: 'Please vote for tonight’s quiz subject.', reply_to_message_id: state.message }).catch(() => null);
        await alert(sent ? 'Reminder posted.' : 'Could not send reminder.');
      } else if (act === 'adaptive' && state.winner) {
        const q = await pickRandomQuestion(state.winner === 'Mixed' ? {} : { subject: state.winner });
        if (q) await sendQuestionPoll(cid, q, { prefixTag: '📊 QUIZ' });
        await alert(q ? 'Quiz posted.' : 'No matching questions.');
      } else await alert(state.open ? 'Voting is still open.' : 'Tonight’s subject: ' + state.winner);
    }
    return true;
  }
  if (prefix === 'settings_section') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactSectionPanel(cid, parts[2] || 'study'));
    return true;
  }
  if (prefix === 'settings_examset') {
    const target = parts[2] || 'NEET';
    await setGroupSetting(cid, 'exam_target', target);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Exam target → ${target} 🧬` }).catch(() => {});
    await edit(await renderExactSectionPanel(cid, 'neet'));
    return true;
  }

  return false;
}

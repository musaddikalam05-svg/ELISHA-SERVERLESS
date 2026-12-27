import { getGroupAiModes } from './group_ai_settings.js';
import { canApplySettingsInput, enforceParentLock, enforceToggleLock } from './settings_rbac.js';
import { db, kv, tasks, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { groups, groupWarnings, approvedMembers, users } from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  getGroupSetting,
  getGroupSettingsMap,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  setGroupSetting,
} from './config.js';
import { getSlotOverride, buildMarkupFromButtons } from './easy_buttons.js';
import { getApprovedMenuUsers } from './menu_pro.js';

const LIVE_CFG_KEY = (gid) => `elisha:setlive_v1:${gid}`;
const WCUSTOM_KEY = (gid) => `elisha:wcustom_v1:${gid}`;
const LCUSTOM_KEY = (gid) => `elisha:lcustom_v1:${gid}`;
const QBTN_KEY = (gid, mode) => `elisha:qbtn_v1:${gid}:${mode}`;
const BA_ACCESS_KEY = (gid) => `elisha:ba_access_v1:${gid}`;
const DP1_WIZ_KEY = (uid) => `elisha:dp1_wiz:${uid}`;

export async function clearDeepP1Wizards(uid) {
  await safeKvDel(DP1_WIZ_KEY(uid));
}

// Same priority, minimum gaps and probabilities as group_ai.py.
export async function shouldJumpIn(msg) {
  const text = (msg.text || '').trim();
  if (!text || msg.from?.is_bot || msg.sender_chat || text.startsWith('/') || msg.forward_origin || msg.forward_date) return false;
  const raw = await getGroupSettingsMap(msg.chat.id);
  const modes=await getGroupAiModes(msg.chat.id);
  raw.ai_jumpin=modes.jumpin;raw.ai_jumpinnudge=modes.jumpinnudge;raw.ai_jumpin_nudge=modes.jumpin_nudge;
  const mode = parseBoolSetting(raw.ai_jumpin_nudge, false) ? [14, 660, 0.25]
    : parseBoolSetting(raw.ai_jumpinnudge, false) ? [10, 480, 0.35]
    : parseBoolSetting(raw.ai_jumpin, false) ? [6, 300, 0.45] : null;
  if (!mode) return false;
  const [gap, ttl, probability] = mode;
  const key = ['jumpin', msg.chat.id, msg.message_thread_id || 0].join(':');
  const count = await cache.incr(key, 1, { ttl: 3600 });
  if (count < gap || /https?:|www\.|t\.me\//i.test(text) || msg.entities?.some(e => ['url','text_link'].includes(e.type))) return false;
  const words = text.split(/\s+/).length;
  const question = (words >= 4 && /[?؟]/.test(text)) || (words >= 5 && /^(what|why|when|where|who|how|kya|kyun|kyu|kab|kaise|kaun|kahan|koi)\b/i.test(text));
  if ((!question && (words < 6 || text.length < 26)) || Math.random() > probability) return false;
  const userKey = ['jumpin_user', msg.chat.id, msg.from.id].join(':');
  if (await cache.get(userKey) || !await cache.add(key + ':cooldown', 1, { ttl })) return false;
  await cache.set(userKey, 1, { ttl: 300 });
  await cache.set(key, 0, { ttl: 3600 });
  return true;
}

export async function getLiveCfg(gid) {
  const s = await kv.get(LIVE_CFG_KEY(gid)).catch(() => null);
  const def = {
    eng_kudos: true,
    eng_performance: true,
    eng_kill: false,
    eng_pep: false,
    eng_matching: false,
    bc_autotag: false,
    bc_scheduled: false,
    bc_recurring: true,
    warn_limit: 5,
    warn_punishment: 'mute',
    warn_duration_seconds: 1800,
    raid_protection: false,
    rules_text: '',
    notes_text: '',
    study_tracker: true,
    syllabus_lookup: true,
    premium_enabled: false,
    exam_target: 'NEET',
  };
  const cfg = s && typeof s === 'object' ? { ...def, ...s } : def;
  const raw = await getGroupSettingsMap(gid);
  cfg.warn_limit = Number(raw.warn_limit || cfg.warn_limit);
  cfg.warn_punishment = raw.warn_punishment || cfg.warn_punishment;
  cfg.warn_duration_seconds = Number(raw.warn_duration_seconds ?? cfg.warn_duration_seconds);
  cfg.raid_protection = parseBoolSetting(raw.raid_protection, cfg.raid_protection);
  cfg.raid_epoch = Number(raw.raid_epoch ?? cfg.raid_epoch ?? 0);
  return cfg;
}

async function saveLiveCfg(gid, patch) {
  const cur = await getLiveCfg(gid);
  const next = { ...cur, ...patch };
  await kv.set(LIVE_CFG_KEY(gid), next);
  for (const [key, value] of Object.entries(patch)) {
    if (key.startsWith('warn_') || key.startsWith('raid_') || key.startsWith('eng_') || key.startsWith('bc_')) {
      await setGroupSetting(gid, key, typeof value === 'boolean' ? (value ? '1' : '0') : String(value));
    }
  }
  return next;
}

async function getCustomMsgCfg(gid, kind = 'welcome') {
  const key = kind === 'leave' ? LCUSTOM_KEY(gid) : WCUSTOM_KEY(gid);
  const s = await kv.get(key).catch(() => null);
  const def = { text: '', mediaFileId: '', mediaType: '', buttons: [], mode: 'always', delLast: false };
  return s && typeof s === 'object' ? { ...def, ...s } : def;
}

async function saveCustomMsgCfg(gid, kind, patch) {
  const key = kind === 'leave' ? LCUSTOM_KEY(gid) : WCUSTOM_KEY(gid);
  const cur = await getCustomMsgCfg(gid, kind);
  const next = { ...cur, ...patch };
  await kv.set(key, next).catch(() => {});
  return next;
}

// Return false for ordinary messages so the existing default card still runs.
export async function sendCustomGreeting(msg, kind, members) {
  const gid = msg.chat.id;
  const welcome = kind === 'welcome';
  const slot = welcome ? 'welcome_msg' : 'leave_msg';
  const [cfg, saved, override] = await Promise.all([
    getCustomMsgCfg(gid, kind), getGroupSetting(gid, kind + '_text'), getSlotOverride(gid, slot),
  ]);
  const recipients = [];
  for (const member of members) {
    if (welcome) {
      const key = ['welcome_seen', gid, member.id].join(':');
      const first = await kv.compareAndSwap(key, null, true).catch(() => null);
      if (cfg.mode === 'first' && first?.ok === false) continue;
    }
    recipients.push(escapeHtml(member.first_name || 'Member'));
  }
  if (!recipients.length) return true;
  const template = override?.customText || saved || cfg.text;
  if (!template && !cfg.mediaFileId && !cfg.buttons?.length && !cfg.delLast && cfg.mode !== 'first' && !override) return false;
  const names = recipients.join(', ');
  const text = (template || (welcome ? '✨ Welcome <b>{name}</b> to <b>{group}</b>!' : '👋 {name} left {group}.'))
    .replaceAll('{name}', () => names).replaceAll('{first_name}', () => names)
    .replaceAll('{group}', () => escapeHtml(msg.chat.title || 'the group'));
  let buttons = [];
  try { buttons = JSON.parse(override?.buttonsJson || '[]'); } catch { buttons = []; }
  const markup = buildMarkupFromButtons(buttons, slot, gid) || (cfg.buttons?.length ? { inline_keyboard: cfg.buttons } : undefined);
  const params = { chat_id: gid, parse_mode: 'HTML', ...(markup ? { reply_markup: markup } : {}),
    ...(msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {}) };
  let sent;
  if (cfg.mediaFileId && text.length <= 1024) {
    sent = cfg.mediaType === 'video'
      ? await api.sendVideo({ ...params, video: cfg.mediaFileId, caption: text }).catch(() => null)
      : await api.sendPhoto({ ...params, photo: cfg.mediaFileId, caption: text }).catch(() => null);
  }
  if (!sent) sent = await api.sendMessage({ ...params, text }).catch(() => null);
  if (!sent) return false;
  if (sent.message_id) {
    const key = ['last_greeting', kind, gid, msg.message_thread_id || 0].join(':');
    if (cfg.delLast) {
      const prev = await kv.get(key);
      if (prev) await api.deleteMessage({ chat_id: gid, message_id: prev }).catch(() => {});
      await kv.set(key, sent.message_id, { ttl: 86400 });
    }
    await tasks.enqueue('delete_msg', { chatId: gid, messageId: sent.message_id }, { delay: welcome ? 45 : 30 }).catch(() => {});
  }
  return true;
}

function fmtDurSec(sec) {
  const s = Number(sec || 0);
  if (!s) return 'Forever';
  if (s < 3600) return `${Math.round(s / 60)}m`;
  if (s < 86400) return `${Math.round(s / 3600)}h`;
  return `${Math.round(s / 86400)}d`;
}

// ── 1. WELCOME & LEAVE LIVE + CUSTOMIZERS (`wcustom:`, `lcustom:`) ──
export async function renderLiveWelcomeHome(gid) {
  const [g, wcfg] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    getCustomMsgCfg(gid, 'welcome'),
  ]);
  const on = Boolean(g?.welcomeEnabled);
  const alwaysLbl = wcfg.mode === 'always' ? '🟢 Always' : '⚪ Always';
  const firstLbl = wcfg.mode === 'first' ? '🟢 First join only' : '⚪ First join only';
  const delLbl = `🧹 Delete last welcome: ${wcfg.delLast ? '🟢 ON' : '⚪ OFF'}`;

  return {
    text:
      '👋 <b>Welcome Messages</b>\n\n' +
      `• <b>Status:</b> ${on ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Mode:</b> <code>${wcfg.mode === 'first' ? 'First join only' : 'Every join'}</code>\n` +
      `• <b>Custom Text:</b> ${wcfg.text ? '✅ Set' : '⚪ Default'} · <b>Media:</b> ${wcfg.mediaFileId ? '✅ Set' : '⚪ None'}\n\n` +
      '<i>Customize rich HTML text, photo/video media, buttons &amp; preview live:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✖️ Turn off', callback_data: `welcome_action:${gid}:off` },
          { text: '✔️ Turn on', callback_data: `welcome_action:${gid}:on` },
        ],
        [{ text: '✍🏻 Customize message', callback_data: `wcustom:${gid}:menu` }],
        [
          { text: alwaysLbl, callback_data: `wcustom:${gid}:mode_always` },
          { text: firstLbl, callback_data: `wcustom:${gid}:mode_first` },
        ],
        [{ text: delLbl, callback_data: `wcustom:${gid}:del_last` }],
        [{ text: '🔙 Back', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

export async function renderLiveLeaveHome(gid) {
  const [rawOn, lcfg] = await Promise.all([
    getGroupSettingsMap(gid),
    getCustomMsgCfg(gid, 'leave'),
  ]);
  const on = parseBoolSetting(rawOn.leave_messages ?? rawOn.leave_enabled, false);
  const delLbl = `🧹 Delete last leave: ${lcfg.delLast ? '🟢 ON' : '⚪ OFF'}`;

  return {
    text:
      '🚪 <b>Leave Messages</b>\n\n' +
      `• <b>Status:</b> ${on ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Custom Text:</b> ${lcfg.text ? '✅ Set' : '⚪ Default'} · <b>Media:</b> ${lcfg.mediaFileId ? '✅ Set' : '⚪ None'}\n\n` +
      '<i>Configure member-departure goodbye text, media &amp; buttons:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✖️ Turn off', callback_data: `leave_action:${gid}:off` },
          { text: '✔️ Turn on', callback_data: `leave_action:${gid}:on` },
        ],
        [{ text: '✍🏻 Customize message', callback_data: `lcustom:${gid}:menu` }],
        [{ text: delLbl, callback_data: `lcustom:${gid}:del_last` }],
        [{ text: '🔙 Back', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

async function renderCustomMsgBuilder(gid, kind = 'welcome') {
  const cfg = await getCustomMsgCfg(gid, kind);
  const pref = kind === 'leave' ? 'lcustom' : 'wcustom';
  const title = kind === 'leave' ? '🚪 <b>Leave Message</b>' : '💬 <b>Welcome Message</b>';
  const slot = kind === 'leave' ? 'leave_msg' : 'welcome_msg';
  const backCb = kind === 'leave' ? `settings_leave:${gid}` : `settings_welcome:${gid}`;

  return {
    text:
      `${title}\n\n` +
      `📄 Text ${cfg.text ? '✅' : '❌'}\n` +
      `📸 Media ${cfg.mediaFileId ? '✅' : '❌'}\n` +
      `🔡 Buttons ${cfg.buttons?.length ? '✅' : '❌'}\n\n` +
      '👉 Use the buttons below to choose what you want to set',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📄 Text', callback_data: `${pref}:${gid}:text` },
          { text: '👀 See', callback_data: `${pref}:${gid}:see_text` },
        ],
        [
          { text: '📸 Media', callback_data: `${pref}:${gid}:media` },
          { text: '👀 See', callback_data: `${pref}:${gid}:see_media` },
        ],
        [
          { text: '🔡 Buttons', callback_data: `${pref}:${gid}:buttons` },
          { text: '👀 See', callback_data: `${pref}:${gid}:see_buttons` },
        ],
        [{ text: '⚡ Create buttons easily (Visual Studio)', callback_data: `ebtn:open:${slot}:${gid}` }],
        [
          { text: '👀 Full preview', callback_data: `${pref}:${gid}:preview` },
          { text: '🗑 Reset', callback_data: `${pref}:${gid}:reset` },
        ],
        [{ text: '🔙 Back', callback_data: backCb }],
      ],
    },
  };
}

// ── 2. LIVE ENGAGEMENT, BROADCAST & UTILITY PANELS ──
export async function renderLiveEngagementPanel(gid) {
  const c = await getLiveCfg(gid);
  const b = (v) => (v ? '🟢' : '⚪');
  return {
    text:
      '🏆 <b>Engagement</b>\n\n' +
      '<i>Points, leaderboards, and playful mini-games that keep the group active.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 👍 Kudos: <b>${c.eng_kudos ? 'ON' : 'OFF'}</b>\n` +
      `• 📊 Performance: <b>${c.eng_performance ? 'ON' : 'OFF'}</b>\n` +
      `• 🔪 Kill Game: <b>${c.eng_kill ? 'ON' : 'OFF'}</b>\n` +
      `• 💬 Daily Pep Talk: <b>${c.eng_pep ? 'ON' : 'OFF'}</b>\n` +
      `• 🤝 Study-Buddy: <b>${c.eng_matching ? 'ON' : 'OFF'}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      '<i>Commands: /kudos, /performance, /kill, /studybuddy. Daily pep talk at 08:00 IST.</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${b(c.eng_kudos)} 👍 Kudos`, callback_data: `engagement_action:${gid}:kudos` },
          { text: `${b(c.eng_performance)} 📊 Performance`, callback_data: `engagement_action:${gid}:performance` },
        ],
        [
          { text: `${b(c.eng_kill)} 🔪 Kill Game`, callback_data: `engagement_action:${gid}:kill` },
          { text: `${b(c.eng_pep)} 💬 Daily Pep Talk`, callback_data: `engagement_action:${gid}:pep` },
        ],
        [{ text: `${b(c.eng_matching)} 🤝 Study-Buddy`, callback_data: `engagement_action:${gid}:matching` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

export async function renderLiveBroadcastPanel(gid) {
  const c = await getLiveCfg(gid);
  return {
    text:
      '📢 <b>Tagging &amp; Broadcast</b>\n\n' +
      '<i>Use /autotag, /scheduletag or /recurring HH:MM message (IST) in the group. Reply to a member for tags. Use off to cancel.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🔔 Daily Auto-Tag: <b>${c.bc_autotag ? '🟢 ON' : '⚪ OFF'}</b>\n` +
      `• 🗓️ Scheduled Tags: <b>${c.bc_scheduled ? '🟢 ON' : '⚪ OFF'}</b>\n` +
      `• 📌 Daily Recurring Msg: <b>${c.bc_recurring ? '🟢 ON' : '⚪ OFF'}</b>\n` +
      '━━━━━━━━━━━━━━━━━━',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🔔 Auto-Tag · ${c.bc_autotag ? 'ON' : 'OFF'}`, callback_data: `broadcast_action:${gid}:autotag` },
          { text: `🗓️ Scheduled · ${c.bc_scheduled ? 'ON' : 'OFF'}`, callback_data: `broadcast_action:${gid}:scheduled` },
        ],
        [{ text: `📌 Recurring Message · ${c.bc_recurring ? 'ON' : 'OFF'}`, callback_data: `broadcast_action:${gid}:recurring` }],
        [{ text: '📣 Send Announcement Now', callback_data: `broadcast_action:${gid}:announce` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

export async function renderLiveUtilityPanel(gid) {
  const c = await getLiveCfg(gid);
  return {
    text:
      '⚙️ <b>Settings &amp; Utility</b>\n\n' +
      '<i>Rules, notes, pins, and other everyday group admin tools.</i>\n\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 📜 Group Rules: ${c.rules_text ? '✅ Saved' : '⚪ Not set'}\n` +
      `• 📝 Group Notes: ${c.notes_text ? '✅ Saved' : '⚪ Not set'}\n` +
      '━━━━━━━━━━━━━━━━━━',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '✏️ Edit Rules', callback_data: `utility_action:${gid}:rules` },
          { text: '✏️ Edit Notes', callback_data: `utility_action:${gid}:notes` },
        ],
        [
          { text: '📤 Post Rules to Group', callback_data: `setlive:post_rules:${gid}` },
          { text: '📤 Post Notes to Group', callback_data: `setlive:post_notes:${gid}` },
        ],
        [
          { text: '👥 Member Tools', callback_data: `adv:${gid}:page:members` },
          { text: '🔐 Blocks & Guards', callback_data: `adv:${gid}:page:blocks` },
        ],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}


async function renderLiveSectionPanel(gid, section) {
  const [c, g] = await Promise.all([
    getLiveCfg(gid),
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
  ]);
  const title = escapeHtml(safeSlice(g?.title || `Group ${gid}`, 32));

  if (section === 'study') {
    const on = c.study_tracker !== false;
    return {
      text:
        `📈 <b>Study Tracker</b> — ${title}\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `Status: <b>${on ? '🟢 ENABLED' : '⚪ DISABLED'}</b>\n\n` +
        'Members can track their daily study hours, goals, and streaks.',
      reply_markup: {
        inline_keyboard: [
          [{ text: `${on ? '🔴 Disable' : '🟢 Enable'} Study Tracker`, callback_data: `setlive:tog:study_tracker:${gid}:study` }],
          [{ text: '⏳ Daily NEET Countdown Poster Studio', callback_data: `cdstudio:open:${gid}:${gid}` }],
          [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
        ],
      },
    };
  }
  if (section === 'syllabus') {
    const on = c.syllabus_lookup !== false;
    return {
      text:
        `📚 <b>Syllabus Lookups</b> — ${title}\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `Status: <b>${on ? '🟢 ENABLED' : '⚪ DISABLED'}</b>\n\n` +
        'Group members can look up NEET/NCERT chapters and syllabus details.',
      reply_markup: {
        inline_keyboard: [
          [{ text: `${on ? '🔴 Disable' : '🟢 Enable'} Syllabus Lookups`, callback_data: `setlive:tog:syllabus_lookup:${gid}:syllabus` }],
          [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
        ],
      },
    };
  }
  if (section === 'neet') {
    const cur = String((await getGroupSetting(gid, 'exam_target', c.exam_target || 'NEET')) || 'NEET').toUpperCase();
    const targets = ['NEET', 'JEE', 'BOARDS', 'GENERAL'];
    const row = targets.map((t) => ({ text: `${cur === t ? '✅ ' : ''}${t}`, callback_data: `setlive:exam:${t}:${gid}` }));
    return {
      text:
        `🧬 <b>Exam Target</b> — ${title}\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `Current Target: <b>${escapeHtml(cur)}</b>\n\n` +
        'Select the exam mode for this group:',
      reply_markup: {
        inline_keyboard: [row.slice(0, 2), row.slice(2), [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }]],
      },
    };
  }
  const on = Boolean(c.premium_enabled);
  return {
    text:
      `✨ <b>Premium Features</b> — ${title}\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `Group Premium Status: <b>${on ? '🌟 ACTIVE' : '⚪ STANDARD'}</b>\n\n` +
      'Toggle premium perks ON/OFF for this group via Owner override.',
    reply_markup: {
      inline_keyboard: [
        [{ text: on ? '⚪ Set Standard' : '🌟 Activate Premium', callback_data: `setlive:tog:premium_enabled:${gid}:premium` }],
        [{ text: '🏠 Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

// ── 3. ANTI-SPAM DEEP WARNINGS & GENERAL (`setlive:warn_*`, `setlive:raid|exempt_*`) ──
export async function renderAntiSpamWarningsLive(gid) {
  const c = await getLiveCfg(gid);
  const limit = Number(c.warn_limit || 5);
  const pun = String(c.warn_punishment || 'mute');
  const dur = Number(c.warn_duration_seconds ?? 1800);
  const punDisp = pun === 'off' ? 'Off' : pun === 'kick' ? 'Kick' : pun === 'ban' ? 'Ban' : `Mute (${fmtDurSec(dur)})`;

  return {
    text:
      '❗ <b>User warnings</b>\n' +
      'The warning system allows you to give <u>warnings to users</u> for incorrect behavior in the group, before actually punishing them.\n\n' +
      `<b>Punishment:</b> ${punDisp}\n` +
      `<b>Max Warns allowed:</b> ${limit}`,
    reply_markup: {
      inline_keyboard: [
        [{ text: '📄 Warned List', callback_data: `setlive:warn_list:${gid}` }],
        [
          { text: pun === 'off' ? '✖️ Off ✅' : '✖️ Off', callback_data: `setlive:warn_pun:off:${gid}` },
          { text: pun === 'kick' ? '❗ Kick ✅' : '❗ Kick', callback_data: `setlive:warn_pun:kick:${gid}` },
        ],
        [
          { text: pun === 'mute' ? '🔇 Mute ✅' : '🔇 Mute', callback_data: `setlive:warn_pun:mute:${gid}` },
          { text: pun === 'ban' ? '🚫 Ban ✅' : '🚫 Ban', callback_data: `setlive:warn_pun:ban:${gid}` },
        ],
        [
          { text: `🔢 Max Warns: ${limit}`, callback_data: `setlive:warn_lim:${gid}` },
          { text: `⏱️ Mute Dur: ${fmtDurSec(dur)}`, callback_data: `setlive:warn_dur:${gid}` },
        ],
        [
          { text: '🔙 BACK', callback_data: `settings_antispam:${gid}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${gid}` },
        ],
      ],
    },
  };
}

async function renderWarnedUsersList(gid) {
  const rows = await db.select().from(groupWarnings).where(eq(groupWarnings.chatId, gid)).all().catch(() => []);
  const active = rows.filter((r) => Number(r.count || 0) > 0);
  const lines = ['📄 <b>WARNED MEMBERS LIST</b>', '━━━━━━━━━━━━━━━━━━'];
  const kb = [];
  if (!active.length) {
    lines.push('<i>No warned users in this group.</i>');
  } else {
    for (const r of active.slice(0, 12)) {
      lines.push(`• <code>${r.userId}</code> — <b>${r.count}</b> warn(s)${r.lastReason ? ` <i>(${escapeHtml(safeSlice(r.lastReason, 30))})</i>` : ''}`);
      kb.push([{ text: `🧹 Clear Warns: ${r.userId} (${r.count})`, callback_data: `setlive:warn_clr:${gid}:${r.userId}` }]);
    }
  }
  kb.push([{ text: '🔙 Back to Warnings', callback_data: `antispam_action:${gid}:warnings` }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function renderAntiSpamGeneralLive(gid) {
  const [c, rawMap] = await Promise.all([getLiveCfg(gid), getGroupSettingsMap(gid)]);
  const exemptIds = Object.entries(rawMap)
    .filter(([k, v]) => k.startsWith('exempt_topic_') && String(v) === '1')
    .map(([k]) => k.replace('exempt_topic_', ''));
  const exemptStr = exemptIds.length ? exemptIds.map((t) => `#${t}`).join(', ') : 'None';

  return {
    text:
      '⚙️ <b>General</b>\n' +
      '<i>Anti-Spam › General</i>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `▸ <b>/raidprotection</b> — Raid Protection: <b>${c.raid_protection ? '🟢 ON' : '⚪ OFF'}</b>. Five joins within 10 seconds suppress newcomer messages for 2 minutes.\n\n` +
      '▸ <b>/exempttopic</b> — Exempts a forum topic from Night Mode / Class Mode / General Mute.\n\n' +
      `▸ <b>/exempttopics</b> — Currently exempt topics: <code>${escapeHtml(exemptStr)}</code>`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🚨 /RAIDPROTECTION · ${c.raid_protection ? 'ON' : 'OFF'}`, callback_data: `setlive:raid:${gid}` },
          { text: '🔓 /EXEMPTTOPIC', callback_data: `setlive:exempt_info:${gid}` },
        ],
        [{ text: `📋 /EXEMPTTOPICS (${exemptIds.length})`, callback_data: `setlive:exempt_list:${gid}` }],
        [
          { text: '🔙 BACK', callback_data: `settings_antispam:${gid}` },
          { text: '🏠 DASHBOARD', callback_data: `settings_group:${gid}` },
        ],
      ],
    },
  };
}

// ── 4. QUIET MODE CUSTOM ON-NOTIFICATION BUTTON (`nightmode_btn:`, `daymode_btn:`) ──
async function renderQuietBtnPanel(gid, mode = 'night') {
  const m = mode === 'day' ? 'day' : 'night';
  const pref = m === 'day' ? 'daymode_btn' : 'nightmode_btn';
  const backCb = m === 'day' ? `settings_daymode:${gid}` : `settings_nightmode:${gid}`;
  const title = m === 'day' ? '☀️ Class Mode' : '🌙 Night Mode';
  const saved = (await kv.get(QBTN_KEY(gid, m)).catch(() => null)) || { enabled: false, name: '💬 DOUBTS DISCUSSION', url: 'https://t.me/Elisha_m_bot' };

  return {
    text:
      `🔘 <b>${title} — ON NOTIFICATION BUTTON</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Status:</b> ${saved.enabled ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Button Text:</b> <code>${escapeHtml(saved.name || 'Not set')}</code>\n` +
      `• <b>Button URL:</b> <code>${escapeHtml(saved.url || 'Not set')}</code>`,
    reply_markup: {
      inline_keyboard: [
        [{ text: saved.enabled ? '🟢 Button ON' : '⚪ Button OFF', callback_data: `${pref}:${gid}:toggle` }],
        [
          { text: '✏️ Set Button Name', callback_data: `${pref}:${gid}:name` },
          { text: '🔗 Set Button URL', callback_data: `${pref}:${gid}:url` },
        ],
        [{ text: '⬅️ Back', callback_data: backCb }],
      ],
    },
  };
}

// ── 5. BOT ACCESS (`ba_*`), MENU ACCESS (`menuaccess_*`), APPROVED LIST (`unapprove_cb:`) & LEAVE GROUP ──
export async function renderBotAccessGroupPicker() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 12).map((g) => [
    { text: `🔑 ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `ba_group:${g.id}` },
  ]);
  kb.push([{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]);
  return {
    text: '🔑 <b>BOT ACCESS MANAGER (/botaccess)</b>\n━━━━━━━━━━━━━━━━━━\nSelect a group to grant or revoke Quiz Manager access for its admins:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderBotAccessGroupDetail(gid) {
  const [g, saved, admins] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    kv.get(BA_ACCESS_KEY(gid)).catch(() => null),
    api.getChatAdministrators({ chat_id: gid }).catch(() => []),
  ]);
  const allowed = new Set(Array.isArray(saved) ? saved.map(Number) : []);
  const humanAdmins = (Array.isArray(admins) ? admins : []).filter((a) => a.user && !a.user.is_bot);
  const kb = humanAdmins.slice(0, 12).map((a) => {
    const uid = Number(a.user.id);
    const nm = safeSlice(a.user.first_name || String(uid), 22);
    return [{ text: `${allowed.has(uid) ? '🟢' : '⚪'} ${nm} (${uid})`, callback_data: `ba_toggle:${gid}:${uid}` }];
  });
  kb.push([{ text: '⬅️ All Groups', callback_data: 'ba_group:0' }]);
  return {
    text:
      `🔑 <b>BOT ACCESS — ${escapeHtml(safeSlice(g?.title || String(gid), 32))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Authorized Admins:</b> <code>${allowed.size}/${humanAdmins.length}</code>\n` +
      '<i>Tap any admin below to toggle ELISHA Quiz/Menu access:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderMenuAccessList(page = 0) {
  const allUids = await getApprovedMenuUsers();
  const per = 8;
  const pages = Math.max(1, Math.ceil(allUids.length / per));
  const pg = Math.max(0, Math.min(pages - 1, Number(page || 0)));
  const slice = allUids.slice(pg * per, (pg + 1) * per);

  const lines = [
    `🔐 <b>APPROVED /menu USERS (${allUids.length})</b>`,
    '━━━━━━━━━━━━━━━━━━',
    ...slice.map((u, i) => `${pg * per + i + 1}. <code>${u}</code>`),
  ];
  if (!slice.length) lines.push('<i>No non-owner users have /menu access right now.</i>');

  const kb = slice.map((u) => [{ text: `❌ Revoke ${u}`, callback_data: `menuaccess_revoke:${u}:${pg}` }]);
  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Previous', callback_data: `menuaccess_page:${pg - 1}` });
  if (pg + 1 < pages) nav.push({ text: 'Next ➡️', callback_data: `menuaccess_page:${pg + 1}` });
  if (nav.length) kb.push(nav);
  kb.push([{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function renderApprovedMembersListCard(gid, title = 'Group') {
  const rows = await db.select().from(approvedMembers).where(eq(approvedMembers.chatId, gid)).all().catch(() => []);
  const safeGroup = escapeHtml(safeSlice(title, 34));
  if (!rows.length) {
    return {
      text: `🛡️ <b>APPROVED MEMBERS</b>\n👥 <b>Group:</b> ${safeGroup} (<code>${gid}</code>)\n━━━━━━━━━━━━━━━━━━\n<i>There are no approved members in this group.</i>`,
      reply_markup: { inline_keyboard: [[{ text: '✖️ Close', callback_data: `unapprove_cb:${gid}:close:0` }]] },
    };
  }
  const lines = ['🛡️ <b>APPROVED MEMBERS</b>', `👥 <b>Group:</b> ${safeGroup} (<code>${gid}</code>)`, '━━━━━━━━━━━━━━━━━━'];
  const kb = [];
  for (const r of rows.slice(0, 20)) {
    const u = await db.select().from(users).where(eq(users.id, r.userId)).get().catch(() => null);
    const nm = u?.firstName || `User ${r.userId}`;
    lines.push(`• <b>${escapeHtml(safeSlice(nm, 28))}</b> — <code>${r.userId}</code>`);
    kb.push([{ text: `🚫 Unapprove: ${safeSlice(nm, 26)}`, callback_data: `unapprove_cb:${gid}:${r.userId}:1` }]);
  }
  kb.push([{ text: '✖️ Close', callback_data: `unapprove_cb:${gid}:close:0` }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ── 6. CONSUME DEEP PHASE 1 WIZARDS (Welcome/Leave Text/Media/Buttons, Rules, Notes, Announce, Quiet Btn) ──
export async function tryConsumeDeepP1Wizard(msg) {
  if (!msg || !msg.from?.id || msg.chat?.type !== 'private') return false;
  const uid = msg.from.id;
  const wiz = await kv.get(DP1_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind || !wiz.gid) return false;

  const gid = Number(wiz.gid);
  const parent = wiz.kind.startsWith('qbtn_') ? (wiz.mode === 'day' ? ['class_mode', 'Class Mode'] : ['night_mode', 'Night Mode']) : [];
  if (!await canApplySettingsInput(gid, uid, ...parent)) { await clearDeepP1Wizards(uid); return true; }
  const raw = (msg.text || msg.caption || '').trim();
  if (raw.toLowerCase() === 'cancel' || raw.startsWith('/cancel')) {
    await clearDeepP1Wizards(uid);
    await api.sendMessage({ chat_id: msg.chat.id, text: '✅ Cancelled.' }).catch(() => {});
    return true;
  }

  // Media upload for Welcome / Leave
  if (wiz.kind === 'wcustom_media' || wiz.kind === 'lcustom_media') {
    const kind = wiz.kind.startsWith('l') ? 'leave' : 'welcome';
    const photoId = msg.photo?.length ? msg.photo[msg.photo.length - 1].file_id : '';
    const videoId = msg.video?.file_id || '';
    const fid = photoId || videoId;
    if (!fid) return false;
    await clearDeepP1Wizards(uid);
    await saveCustomMsgCfg(gid, kind, { mediaFileId: fid, mediaType: videoId ? 'video' : 'photo' });
    const v = await renderCustomMsgBuilder(gid, kind);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Media saved!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (!raw || raw.startsWith('/')) return false;
  await clearDeepP1Wizards(uid);

  if (wiz.kind === 'wcustom_text' || wiz.kind === 'lcustom_text') {
    const kind = wiz.kind.startsWith('l') ? 'leave' : 'welcome';
    await saveCustomMsgCfg(gid, kind, { text: raw.slice(0, 2000) });
    if (kind === 'welcome') await setGroupSetting(gid, 'welcome_text', raw.slice(0, 2000));
    else await setGroupSetting(gid, 'leave_text', raw.slice(0, 2000));
    const v = await renderCustomMsgBuilder(gid, kind);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved ${kind} text!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'wcustom_buttons' || wiz.kind === 'lcustom_buttons') {
    const kind = wiz.kind.startsWith('l') ? 'leave' : 'welcome';
    const btns = [];
    for (const ln of raw.split('\n').slice(0, 6)) {
      const sep = ln.includes(' - ') ? ' - ' : '|';
      const idx = ln.indexOf(sep);
      if (idx > 0) {
        const lbl = ln.slice(0, idx).trim().slice(0, 48);
        const url = ln.slice(idx + sep.length).trim();
        if (lbl && /^https?:\/\//i.test(url)) btns.push([{ text: lbl, url }]);
      }
    }
    await saveCustomMsgCfg(gid, kind, { buttons: btns });
    const v = await renderCustomMsgBuilder(gid, kind);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved ${btns.length} button(s)!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'edit_rules' || wiz.kind === 'edit_notes') {
    const field = wiz.kind === 'edit_rules' ? 'rules_text' : 'notes_text';
    await saveLiveCfg(gid, { [field]: raw.slice(0, 3000) });
    const v = await renderLiveUtilityPanel(gid);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved ${field === 'rules_text' ? 'Rules' : 'Notes'}!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'bc_announce') {
    try {
      await api.sendMessage({ chat_id: gid, text: `📣 <b>ANNOUNCEMENT</b>\n━━━━━━━━━━━━━━━━━━\n${raw}`, parse_mode: 'HTML' });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Announcement posted to group <code>${gid}</code>!`, parse_mode: 'HTML' }).catch(() => {});
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `⚠️ Failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  if (wiz.kind === 'qbtn_name' || wiz.kind === 'qbtn_url') {
    const mode = wiz.mode === 'day' ? 'day' : 'night';
    const cur = (await kv.get(QBTN_KEY(gid, mode)).catch(() => null)) || { enabled: true, name: '💬 DOUBTS DISCUSSION', url: 'https://t.me/Elisha_m_bot' };
    if (wiz.kind === 'qbtn_name') cur.name = raw.slice(0, 64);
    else if (/^https?:\/\//i.test(raw)) cur.url = raw.trim();
    cur.enabled = true;
    await kv.set(QBTN_KEY(gid, mode), cur).catch(() => {});
    const v = await renderQuietBtnPanel(gid, mode);
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Saved!\n\n${v.text}`, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ── 7. DEEP PHASE 1 CALLBACK ROUTER ──
const DP1_PREFIXES = [
  'wcustom:', 'lcustom:', 'setlive:', 'nightmode_btn:', 'daymode_btn:',
  'settings_welcome:', 'welcome_action:', 'settings_leave:', 'leave_action:',
  'settings_engagement:', 'engagement_action:', 'settings_broadcast:', 'broadcast_action:',
  'settings_utility:', 'utility_action:', 'antispam_action:', 'settings_section:',
  'ba_group:', 'ba_toggle:', 'ba_admin:', 'menuaccess_page:', 'menuaccess_revoke:',
  'unapprove_cb:', 'elisha_leave_group:', 'elisha_rejoin_group:', 'app_perm:',
];

export async function handleDeepP1Callback(cq) {
  const data = String(cq.data || '');
  if (!DP1_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const parts = data.split(':');
  const prefix = parts[0];

  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
      disable_web_page_preview: true,
    }).catch(() => {});
  };

  // Owner-only global controls (Bot Access, Menu Access, Leave/Rejoin Group)
  if (prefix === 'ba_group' || prefix === 'ba_toggle' || prefix === 'ba_admin') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const gid = Number(parts[1] || 0);
    if (prefix === 'ba_group') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(gid ? await renderBotAccessGroupDetail(gid) : await renderBotAccessGroupPicker());
      return true;
    }
    const targetAdmin = Number(parts[2] || 0);
    if (gid && targetAdmin) {
      const saved = (await kv.get(BA_ACCESS_KEY(gid)).catch(() => null)) || [];
      const set = new Set(saved.map(Number));
      if (set.has(targetAdmin)) set.delete(targetAdmin);
      else set.add(targetAdmin);
      await kv.set(BA_ACCESS_KEY(gid), [...set]).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: set.has(targetAdmin) ? '🟢 Access Granted' : '⚪ Access Revoked' }).catch(() => {});
      await edit(await renderBotAccessGroupDetail(gid));
    }
    return true;
  }

  if (prefix === 'menuaccess_page' || prefix === 'menuaccess_revoke') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (prefix === 'menuaccess_revoke') {
      const remUid = Number(parts[1] || 0);
      const pg = Number(parts[2] || 0);
      const list = (await getApprovedMenuUsers()).filter((x) => Number(x) !== remUid);
      await kv.set('elisha:menu_access_users', list).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ Revoked ${remUid}` }).catch(() => {});
      await edit(await renderMenuAccessList(pg));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderMenuAccessList(Number(parts[1] || 0)));
    }
    return true;
  }

  if (prefix === 'elisha_leave_group' || prefix === 'elisha_rejoin_group') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const gid = Number(parts[1] || 0);
    if (prefix === 'elisha_leave_group' && gid) {
      await api.leaveChat({ chat_id: gid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚪 Left group ${gid}!`, show_alert: true }).catch(() => {});
      await edit({ text: `🚪 <b>Left group <code>${gid}</code></b> successfully.` });
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Add ELISHA back to group using invite link!', show_alert: true }).catch(() => {});
    }
    return true;
  }

  // Group-scoped actions below
  const gid = prefix === 'setlive'
    ? Number(parts[parts.length - 1] || parts[2] || 0)
    : Number(parts[1] || 0);

  if (prefix === 'unapprove_cb') {
    const cg = Number(parts[1] || 0);
    if (!cg || !(await canManageGroupSettings(cg, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (parts[2] === 'close') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
      return true;
    }
    const tUid = Number(parts[2] || 0);
    if (tUid) {
      await safeRun(db.delete(approvedMembers).where(and(eq(approvedMembers.chatId, cg), eq(approvedMembers.userId, tUid))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚫 Unapproved ${tUid}` }).catch(() => {});
      await edit(await renderApprovedMembersListCard(cg, cq.message?.chat?.title || 'Group'));
    }
    return true;
  }

  if (prefix === 'app_perm') {
    // Alias for `aperm:` in approve_perms.js
    const cg = Number(parts[1] || 0);
    const tUid = Number(parts[2] || 0);
    const field = parts[3] || '';
    if (!cg || !(await canManageGroupSettings(cg, uid))) return true;
    const { toggleMemberApprovePerm, buildApprovePermsPanel } = await import('./approve_perms.js');
    const perms = await toggleMemberApprovePerm(cg, tUid, field);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated permission ✅' }).catch(() => {});
    await edit(buildApprovePermsPanel(cg, tUid, `User ${tUid}`, perms));
    return true;
  }

  // Check group admin access for all remaining settings panels
  const effGid = prefix === 'setlive' && parts[1] === 'tog' ? Number(parts[3] || 0) : prefix === 'setlive' && ['warn_clr'].includes(parts[1]) ? Number(parts[2] || 0) : gid;
  if (!effGid || !(await canManageGroupSettings(effGid, uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin with Change Group Info required!', show_alert: true }).catch(() => {});
    return true;
  }

  // Welcome / Leave home & live customizers (`wcustom:`, `lcustom:`)
  if (prefix === 'settings_welcome' || prefix === 'welcome_action') {
    const act = parts[2] || '';
    if (act === 'on' || act === 'off') {
      await safeRun(db.update(groups).set({ welcomeEnabled: act === 'on' }).where(eq(groups.id, effGid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Welcome ${act === 'on' ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderLiveWelcomeHome(effGid));
    return true;
  }

  if (prefix === 'settings_leave' || prefix === 'leave_action') {
    const act = parts[2] || '';
    if (act === 'on' || act === 'off') {
      await setGroupSetting(effGid, 'leave_messages', act === 'on' ? '1' : '0');
      await setGroupSetting(effGid, 'leave_enabled', act === 'on' ? '1' : '0');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Leave Messages ${act === 'on' ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderLiveLeaveHome(effGid));
    return true;
  }

  if (prefix === 'wcustom' || prefix === 'lcustom') {
    const kind = prefix === 'lcustom' ? 'leave' : 'welcome';
    const act = parts[2] || 'menu';
    const cur = await getCustomMsgCfg(effGid, kind);

    if (act === 'mode_always' || act === 'mode_first') {
      await saveCustomMsgCfg(effGid, kind, { mode: act === 'mode_first' ? 'first' : 'always' });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Mode updated ✅' }).catch(() => {});
      await edit(await renderLiveWelcomeHome(effGid));
      return true;
    }
    if (act === 'del_last') {
      await saveCustomMsgCfg(effGid, kind, { delLast: !cur.delLast });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Delete last → ${!cur.delLast ? 'ON' : 'OFF'}` }).catch(() => {});
      await edit(kind === 'leave' ? await renderLiveLeaveHome(effGid) : await renderLiveWelcomeHome(effGid));
      return true;
    }
    if (act === 'text' || act === 'media' || act === 'buttons') {
      await kv.set(DP1_WIZ_KEY(uid), { kind: `${prefix}_${act}`, gid: effGid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const promptMap = {
        text: `✏️ Send custom HTML <b>${kind} text</b> (Placeholders: <code>{first_name}</code>, <code>{group}</code>; type <code>cancel</code> to abort):`,
        media: `📸 Send a <b>Photo or Video</b> for the ${kind} message (type <code>cancel</code> to abort):`,
        buttons: `🔡 Send buttons (1 per line): <code>Button Label - https://example.com</code> (type <code>cancel</code> to abort):`,
      };
      await api.sendMessage({ chat_id: cq.message.chat.id, text: promptMap[act], parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'see_text' || act === 'see_media' || act === 'see_buttons') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      if (act === 'see_text') {
        await api.sendMessage({ chat_id: cq.message.chat.id, text: cur.text || '<i>No custom text set yet.</i>', parse_mode: 'HTML' }).catch(() => {});
      } else if (act === 'see_media') {
        if (cur.mediaFileId) {
          if (cur.mediaType === 'video') await api.sendVideo({ chat_id: cq.message.chat.id, video: cur.mediaFileId }).catch(() => {});
          else await api.sendPhoto({ chat_id: cq.message.chat.id, photo: cur.mediaFileId }).catch(() => {});
        } else {
          await api.sendMessage({ chat_id: cq.message.chat.id, text: '<i>No media set yet.</i>', parse_mode: 'HTML' }).catch(() => {});
        }
      } else {
        const bTxt = cur.buttons?.length ? JSON.stringify(cur.buttons) : 'No buttons set yet.';
        await api.sendMessage({ chat_id: cq.message.chat.id, text: `<code>${escapeHtml(safeSlice(bTxt, 800))}</code>`, parse_mode: 'HTML' }).catch(() => {});
      }
      return true;
    }
    if (act === 'preview') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Sending full preview 👀' }).catch(() => {});
      const previewTxt = (cur.text || `👋 Welcome to the group, <b>${escapeHtml(cq.from?.first_name || 'Scholar')}</b>!`)
        .replaceAll('{first_name}', escapeHtml(cq.from?.first_name || 'Scholar'))
        .replaceAll('{name}', escapeHtml(cq.from?.first_name || 'Scholar'))
        .replaceAll('{group}', 'Group');
      const rm = cur.buttons?.length ? { inline_keyboard: cur.buttons } : undefined;
      if (cur.mediaFileId && cur.mediaType === 'video') {
        await api.sendVideo({ chat_id: cq.message.chat.id, video: cur.mediaFileId, caption: previewTxt, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => {});
      } else if (cur.mediaFileId) {
        await api.sendPhoto({ chat_id: cq.message.chat.id, photo: cur.mediaFileId, caption: previewTxt, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => {});
      } else {
        await api.sendMessage({ chat_id: cq.message.chat.id, text: previewTxt, parse_mode: 'HTML', ...(rm ? { reply_markup: rm } : {}) }).catch(() => {});
      }
      return true;
    }
    if (act === 'reset') {
      await setGroupSetting(effGid, kind + '_text', '');
      await safeKvDel(kind === 'leave' ? LCUSTOM_KEY(effGid) : WCUSTOM_KEY(effGid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reset to default ✅' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderCustomMsgBuilder(effGid, kind));
    return true;
  }

  // Engagement live toggles
  if (prefix === 'settings_engagement' || prefix === 'engagement_action') {
    const act = parts[2];
    if (prefix === 'engagement_action' && act) {
      const k = `eng_${act}`;
      const cur = await getLiveCfg(effGid);
      if (Object.prototype.hasOwnProperty.call(cur, k)) {
        await saveLiveCfg(effGid, { [k]: !cur[k] });
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${act}: ${!cur[k] ? '🟢 ON' : '⚪ OFF'}` }).catch(() => {});
      }
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderLiveEngagementPanel(effGid));
    return true;
  }

  // Broadcast live toggles + DM Announce wizard
  if (prefix === 'settings_broadcast' || prefix === 'broadcast_action') {
    const act = parts[2];
    if (prefix === 'broadcast_action' && act) {
      if (act === 'announce') {
        await kv.set(DP1_WIZ_KEY(uid), { kind: 'bc_announce', gid: effGid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await api.sendMessage({ chat_id: cq.message.chat.id, text: `📣 Send your announcement text to post into group <code>${effGid}</code> (or <code>cancel</code>):`, parse_mode: 'HTML' }).catch(() => {});
        return true;
      }
      const k = `bc_${act}`;
      const cur = await getLiveCfg(effGid);
      if (Object.prototype.hasOwnProperty.call(cur, k)) {
        await saveLiveCfg(effGid, { [k]: !cur[k] });
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${act}: ${!cur[k] ? '🟢 ON' : '⚪ OFF'}` }).catch(() => {});
      }
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderLiveBroadcastPanel(effGid));
    return true;
  }

  // Utility live panel + Rules/Notes wizards
  if (prefix === 'settings_utility' || prefix === 'utility_action') {
    const act = parts[2];
    if (prefix === 'utility_action' && (act === 'rules' || act === 'notes')) {
      await kv.set(DP1_WIZ_KEY(uid), { kind: act === 'rules' ? 'edit_rules' : 'edit_notes', gid: effGid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `✏️ Send new HTML <b>${act === 'rules' ? 'Group Rules' : 'Group Notes'}</b> (or <code>cancel</code>):`, parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLiveUtilityPanel(effGid));
    return true;
  }

  // Anti-Spam › Warnings & General live panels
  if (prefix === 'antispam_action') {
    const act = parts[2];
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (act === 'warnings') await edit(await renderAntiSpamWarningsLive(effGid));
    else await edit(await renderAntiSpamGeneralLive(effGid));
    return true;
  }

  if (prefix === 'settings_section') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLiveSectionPanel(effGid, parts[2] || 'study'));
    return true;
  }

  // `setlive:*` live actions
  if (prefix === 'setlive') {
    const act = parts[1];
    const c = await getLiveCfg(effGid);
    if (act === 'tog' && parts[2]) {
      const fld = parts[2];
      const sec = parts[4] || 'study';
      if (!await enforceToggleLock(cq, effGid, `setlive:${fld}`, fld.replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase()), !Boolean(c[fld]))) return true;
      await saveLiveCfg(effGid, { [fld]: !Boolean(c[fld]) });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${fld} → ${!Boolean(c[fld]) ? 'ON 🟢' : 'OFF ⚪'}` }).catch(() => {});
      await edit(await renderLiveSectionPanel(effGid, sec));
      return true;
    }
    if (act === 'exam' && parts[2]) {
      const tgt = String(parts[2]).toUpperCase();
      await saveLiveCfg(effGid, { exam_target: tgt });
      await setGroupSetting(effGid, 'exam_target', tgt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Exam Target → ${tgt} 🧬` }).catch(() => {});
      await edit(await renderLiveSectionPanel(effGid, 'neet'));
      return true;
    }
    if (act === 'post_rules' || act === 'post_notes') {
      const txt = act === 'post_rules' ? c.rules_text : c.notes_text;
      if (!txt) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Set text first via Edit button!', show_alert: true }).catch(() => {});
        return true;
      }
      await api.sendMessage({
        chat_id: effGid,
        text: `${act === 'post_rules' ? '📜 <b>GROUP RULES</b>' : '📝 <b>GROUP NOTES</b>'}\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(txt).replaceAll('\"','&quot;').replaceAll("'",'&#x27;')}`,
        parse_mode: 'HTML',
      }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📤 Posted to group!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'warn_list') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderWarnedUsersList(effGid));
      return true;
    }
    if (act === 'warn_clr' && parts[3]) {
      const tUid = Number(parts[3]);
      await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, effGid), eq(groupWarnings.userId, tUid))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🧹 Cleared warns for ${tUid}` }).catch(() => {});
      await edit(await renderWarnedUsersList(effGid));
      return true;
    }
    if (act === 'warn_pun' && parts[2]) {
      await saveLiveCfg(effGid, { warn_punishment: parts[2] });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Punishment → ${parts[2].toUpperCase()}` }).catch(() => {});
      await edit(await renderAntiSpamWarningsLive(effGid));
      return true;
    }
    if (act === 'warn_lim') {
      const lims = [2, 3, 4, 5, 7, 10];
      const nxt = lims[(lims.indexOf(Number(c.warn_limit)) + 1) % lims.length];
      await saveLiveCfg(effGid, { warn_limit: nxt });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Max Warns → ${nxt}` }).catch(() => {});
      await edit(await renderAntiSpamWarningsLive(effGid));
      return true;
    }
    if (act === 'warn_dur') {
      const durs = [600, 1800, 3600, 21600, 86400, 0];
      const nxt = durs[(durs.indexOf(Number(c.warn_duration_seconds)) + 1) % durs.length];
      await saveLiveCfg(effGid, { warn_duration_seconds: nxt });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Mute Duration → ${fmtDurSec(nxt)}` }).catch(() => {});
      await edit(await renderAntiSpamWarningsLive(effGid));
      return true;
    }
    if (act === 'exempt_list') {
      const entries = Object.entries(await getGroupSettingsMap(effGid))
        .filter(([k,v]) => k.startsWith('exempt_topic_') && String(v) === '1')
        .map(([k]) => '#' + k.slice('exempt_topic_'.length));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: safeSlice('Exempt topics: ' + (entries.join(', ') || 'None'), 190), show_alert: true });
      return true;
    }
    if (act === 'raid') {
      await saveLiveCfg(effGid, { raid_protection: !c.raid_protection, raid_epoch: Math.max(Date.now(), c.raid_epoch + 1) });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Raid Protection → ${!c.raid_protection ? 'ON 🟢' : 'OFF 🔴'}` }).catch(() => {});
      await edit(await renderAntiSpamGeneralLive(effGid));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Run /excepexamtopic inside any Forum Topic to exempt it!', show_alert: true }).catch(() => {});
    return true;
  }

  // Quiet Mode Custom ON Button (`nightmode_btn:`, `daymode_btn:`)
  if (prefix === 'nightmode_btn' || prefix === 'daymode_btn') {
    const mode = prefix === 'daymode_btn' ? 'day' : 'night';
    if (parts[2] && parts[2] !== 'open' && !await enforceParentLock(cq, effGid, mode === 'day' ? 'class_mode' : 'night_mode', mode === 'day' ? 'Class Mode' : 'Night Mode')) return true;
    const act = parts[2] || 'open';
    if (act === 'toggle') {
      const cur = (await kv.get(QBTN_KEY(effGid, mode)).catch(() => null)) || { enabled: false, name: '💬 DOUBTS DISCUSSION', url: 'https://t.me/Elisha_m_bot' };
      cur.enabled = !cur.enabled;
      await kv.set(QBTN_KEY(effGid, mode), cur).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: cur.enabled ? '🟢 Button ON' : '⚪ Button OFF' }).catch(() => {});
    } else if (act === 'name' || act === 'url') {
      await kv.set(DP1_WIZ_KEY(uid), { kind: `qbtn_${act}`, gid: effGid, mode, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: act === 'name' ? '✏️ Send the button text (max 64 chars; or <code>cancel</code>):' : '🔗 Send the full <code>https://...</code> button URL (or <code>cancel</code>):',
        parse_mode: 'HTML',
      }).catch(() => {});
      return true;
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderQuietBtnPanel(effGid, mode));
    return true;
  }

  return false;
}

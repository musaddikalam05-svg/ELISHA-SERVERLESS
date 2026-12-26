import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isChatAdmin,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
  sendTempReply,
} from './config.js';
import { YAKEEN_TESTS, getUpcomingTestIndex, renderYakeenTestView } from './yakeen_planner.js';
import { logStudyHours, renderStudyBoardView, renderStudyHistoryView, undoLastStudyLog } from './study_tracker.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';

export const NRTS_TESTS = [{"date": "2026-07-26", "name": "Dropper NRTS 01 - 2027", "type": "Real Test"}, {"date": "2026-08-16", "name": "Dropper NRTS 02 - 2027", "type": "Real Test"}, {"date": "2026-09-06", "name": "Dropper NRTS 03 - 2027", "type": "Real Test"}, {"date": "2026-09-20", "name": "Dropper NRTS 04 - 2027", "type": "Real Test"}, {"date": "2026-09-27", "name": "Dropper NRTS 05 - 2027", "type": "Real Test"}, {"date": "2026-10-11", "name": "Dropper NRTS 06 - 2027", "type": "Real Test"}, {"date": "2026-11-01", "name": "Dropper NRTS 07 - 2027", "type": "Real Test"}, {"date": "2026-11-22", "name": "Dropper NRTS 08 - 2027", "type": "Real Test"}, {"date": "2026-11-29", "name": "Dropper NRTS 09 - 2027", "type": "Real Test"}, {"date": "2026-12-13", "name": "Dropper NRTS 10 - 2027", "type": "Real Test"}, {"date": "2026-12-27", "name": "Dropper NRTS 11 - 2027", "type": "Real Test"}, {"date": "2027-01-10", "name": "Dropper NRTS 12 - 2027", "type": "Real Test"}, {"date": "2027-01-31", "name": "Dropper NRTS 13 - 2027", "type": "Real Test"}, {"date": "2027-02-14", "name": "Dropper NRTS 14 - 2027", "type": "Real Test"}, {"date": "2027-02-21", "name": "Dropper NRTS 15 - 2027", "type": "Real Test"}, {"date": "2027-02-28", "name": "Dropper NRTS 16 - 2027", "type": "Real Test"}, {"date": "2027-03-07", "name": "Dropper NRTS 17 - 2027", "type": "Real Test"}, {"date": "2027-03-14", "name": "Dropper NRTS 18 - 2027", "type": "Real Test"}, {"date": "2027-03-28", "name": "Dropper NRTS 19 - 2027", "type": "Real Test"}, {"date": "2027-04-04", "name": "Dropper NRTS 20 - 2027", "type": "Real Test"}, {"date": "2027-04-11", "name": "Dropper NRTS 21 - 2027", "type": "Real Test"}];

const YKPRO_FULL_KEY = 'elisha:ykpro_v8_cfg';
const DSPANEL_KEY = 'elisha:dspanel_v8_cfg';
const NM_V8_KEY = 'elisha:nmmodes_v8_cfg';
const P8_WIZ_KEY = (uid) => `elisha:ui_p8_wiz:${uid}`;
const ST_USER_KEY = (uid) => `elisha:st_user:${uid}`;

const YK_TIME_PRESETS = ['07:00', '08:00', '09:00', '12:00', '17:00', '20:00', '21:00', '22:00'];
const YK_BATCHES = [
  ['auto', 'Auto (Next)'],
  ['yakeen2', '🩷 YAKEEN 2.0'],
  ['yakeen3', '🩵 YAKEEN 3.0'],
  ['yakeen4', '💚 YAKEEN 4.0'],
  ['abhiyaan700', '🧡 ABHIYAAN 700+'],
  ['rts', '💙 RTS / NRTS'],
];

export async function clearUiCloneP8Wizards(uid) {
  await safeKvDel(P8_WIZ_KEY(uid));
}

function fmt12h(hhmm) {
  const [hRaw, mRaw] = String(hhmm || '08:00').split(':').map(Number);
  const h = Number.isFinite(hRaw) ? hRaw : 8;
  const m = Number.isFinite(mRaw) ? mRaw : 0;
  const ap = h >= 12 ? 'PM' : 'AM';
  const h12 = h % 12 || 12;
  return `${h12}:${String(m).padStart(2, '0')} ${ap}`;
}

// ==============================================================================
// 1. EXACT YAKEEN ANNOUNCER PRO (`ykpro:*`, `/yakeenannouncement`)
// ==============================================================================
async function getYkProCfg() {
  const s = await kv.get(YKPRO_FULL_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        enabled: s.enabled !== false,
        times: Array.isArray(s.times) && s.times.length ? s.times : ['08:00', '21:00'],
        default_batch: String(s.default_batch || 'auto'),
        ui_theme: String(s.ui_theme || 'royal'),
        expandable_syllabus: s.expandable_syllabus !== false,
        auto_pin: Boolean(s.auto_pin),
        custom_footer: String(s.custom_footer || ''),
        last_sent_at: String(s.last_sent_at || 'Never'),
        last_sent_batch: String(s.last_sent_batch || '—'),
        last_sent_count: Number(s.last_sent_count || 0),
        disabled_groups: Array.isArray(s.disabled_groups) ? s.disabled_groups : [],
      }
    : {
        enabled: true,
        times: ['08:00', '21:00'],
        default_batch: 'auto',
        ui_theme: 'royal',
        expandable_syllabus: true,
        auto_pin: false,
        custom_footer: '',
        last_sent_at: 'Never',
        last_sent_batch: '—',
        last_sent_count: 0,
        disabled_groups: [],
      };
}

export async function renderExactYakeenAnnouncerHome(note = '') {
  const [cfg, grpRows] = await Promise.all([
    getYkProCfg(),
    db.select().from(groups).all().catch(() => []),
  ]);
  const approved = grpRows.filter((g) => g.isApproved !== false);
  const disSet = new Set((cfg.disabled_groups || []).map(Number));
  const activeGrps = approved.filter((g) => !disSet.has(Number(g.id)));

  const timesDisp = cfg.times.map(fmt12h).join(', ');
  const defObj = YK_BATCHES.find((b) => b[0] === cfg.default_batch) || YK_BATCHES[0];
  const themeLbl = cfg.ui_theme === 'royal' ? '👑 Royal Pro' : '📄 Classic';
  const expLbl = cfg.expandable_syllabus ? 'ON' : 'OFF';
  const pinLbl = cfg.auto_pin ? 'ON' : 'OFF';
  const stBadge = cfg.enabled ? '🟢 ACTIVE' : '🔴 PAUSED';

  const lines = [
    '╭━━━━━━━━━━━━━━━━━━━━━━╮',
    '  📢 <b>YAKEEN ANNOUNCER PRO</b>  ',
    '╰━━━━━━━━━━━━━━━━━━━━━━╯',
    `⚡ <b>Scheduler:</b> ${stBadge}  |  🎨 <b>UI:</b> ${themeLbl}`,
    '',
    '<blockquote>' +
      `⏰ <b>Daily Slots (IST):</b> <code>${escapeHtml(timesDisp)}</code>\n` +
      `🎯 <b>Default Batch:</b> <code>${escapeHtml(defObj[1])}</code>\n` +
      `🏘️ <b>Active Topics:</b> <code>${activeGrps.length}/${approved.length}</code>  |  📌 <b>Auto-Pin:</b> <code>${pinLbl}</code>\n` +
      `📦 <b>Last Broadcast:</b> <code>${escapeHtml(cfg.last_sent_at)}</code> (${escapeHtml(cfg.last_sent_batch)}, ${cfg.last_sent_count} grp)` +
      '</blockquote>',
  ];
  if (cfg.custom_footer) {
    lines.push(`✍️ <b>Custom Footer:</b> <i>${escapeHtml(safeSlice(cfg.custom_footer, 60))}</i>`);
  }
  if (note) lines.push(`\n${note}`);

  const kb = [
    [
      { text: '🚀 Send Now (All)', callback_data: 'ykpro:send_now' },
      { text: '🎯 Send Specific Batch', callback_data: 'ykpro:batch_pick' },
    ],
    [
      { text: '⏰ Schedule Times', callback_data: 'ykpro:times' },
      { text: `🏘️ Groups (${activeGrps.length}/${approved.length})`, callback_data: 'ykpro:groups' },
    ],
    [
      { text: '👀 Live Preview (DM)', callback_data: 'ykpro:preview' },
      { text: `🎯 Default: ${safeSlice(defObj[1], 14)}`, callback_data: 'ykpro:def_batch' },
    ],
    [
      { text: `⚡ Auto: ${cfg.enabled ? 'ON' : 'OFF'}`, callback_data: 'ykpro:tog_en' },
      { text: `📌 Auto-Pin: ${pinLbl}`, callback_data: 'ykpro:tog_pin' },
    ],
    [
      { text: `🎨 UI: ${themeLbl}`, callback_data: 'ykpro:tog_ui' },
      { text: `📂 Compact: ${expLbl}`, callback_data: 'ykpro:tog_exp' },
    ],
    [
      { text: '⚡ Easy Buttons (Below Card)', callback_data: 'ebtn:open:yakeen_announcement:0' },
      { text: '🎯 All Batch Buttons', callback_data: 'ebtn:cat:yakeen:0:0' },
    ],
    [
      { text: '📄 Upload Syllabus PDF', callback_data: 'ykpdf:hub' },
      { text: '✍️ Custom Footer', callback_data: 'ykpro:footer' },
      { text: '🔄 Refresh', callback_data: 'ykpro:home' },
    ],
    [{ text: '🏠 Back to Main Menu', callback_data: 'mpro:home' }],
  ];
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 2. EXACT MULTI-BATCH PLANNER (`/rts`, `/nrts`, `/yakeen3`, `/yakeen4`, `/abhiyaan700`, `ykbatch:*`)
// ==============================================================================
function getUpcomingNrtsIndex() {
  const today = getIstParts().dayKey;
  const idx = NRTS_TESTS.findIndex((t) => String(t.date || '') >= today);
  return idx >= 0 ? idx : Math.max(0, NRTS_TESTS.length - 1);
}

export function renderExactBatchPlanner(batchKey = 'rts', testIdx = null) {
  if (batchKey === 'yakeen2' || batchKey === 'yakeen') {
    const v = renderYakeenTestView(testIdx);
    const kb = [
      ...v.reply_markup.inline_keyboard,
      [
        { text: '💙 Switch to RTS / NRTS', callback_data: 'ykbatch:rts:next' },
        { text: '🧡 Abhiyaan 700+', callback_data: 'ykbatch:abhiyaan700:next' },
      ],
    ];
    return { text: v.text, reply_markup: { inline_keyboard: kb } };
  }

  const isRts = batchKey === 'rts' || batchKey === 'nrts';
  const metaMap = {
    rts: ['💙', 'PW Dropper NRTS 2027', 'Real Test Series (NRTS) · NEET Pattern'],
    yakeen3: ['🩵', 'Yakeen NEET 3.0 2027', 'Part & Full Syllabus · NEET Pattern'],
    yakeen4: ['💚', 'Yakeen NEET 4.0 2027', 'Clean Planner · NEET Pattern'],
    abhiyaan700: ['🧡', 'Abhiyaan 700+ NEET 2027', 'Rank Booster Series · NEET Pattern'],
  };
  const [dot, title, sub] = metaMap[isRts ? 'rts' : batchKey] || metaMap.rts;
  const list = isRts && NRTS_TESTS.length ? NRTS_TESTS : YAKEEN_TESTS;
  const total = list.length || 1;
  const idx = testIdx === null || testIdx === 'next' ? (isRts ? getUpcomingNrtsIndex() : getUpcomingTestIndex()) : Math.max(0, Math.min(total - 1, Number(testIdx || 0)));
  const t = list[idx] || { date: '2027-01-10', name: 'Upcoming NEET Test', type: 'Real Test' };
  const today = getIstParts().dayKey;
  const dLeft = Math.ceil((Date.parse(`${t.date}T00:00:00+05:30`) - Date.now()) / 86400000);
  const badge = t.date >= today ? `⏳ <b>${Math.max(0, dLeft)} day(s) left</b>` : '✅ <i>Completed</i>';

  const text =
    `${dot} <b>${escapeHtml(title)}</b>\n` +
    `<i>${escapeHtml(sub)}</i>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🧪 <b>Test #${idx + 1}/${total}:</b> <b>${escapeHtml(t.name)}</b> <i>(${escapeHtml(t.type || 'Test')})</i>\n` +
    `📅 <b>Date:</b> <code>${escapeHtml(t.date)}</code>  ·  ${badge}\n\n` +
    '<i>Tap subject buttons or arrows below to browse tests &amp; switch batches:</i>';

  const nav = [];
  if (idx > 0) nav.push({ text: '◀ Prev', callback_data: `ykbatch:${batchKey}:${idx - 1}` });
  nav.push({ text: '🎯 Upcoming', callback_data: `ykbatch:${batchKey}:next` });
  if (idx + 1 < total) nav.push({ text: 'Next ▶', callback_data: `ykbatch:${batchKey}:${idx + 1}` });

  const kb = [
    nav,
    [
      { text: '⚡ PHYSICS', callback_data: `ykcard:${idx}:physics` },
      { text: '🧪 CHEMISTRY', callback_data: `ykcard:${idx}:chemistry` },
    ],
    [
      { text: '🌿 BOTANY', callback_data: `ykcard:${idx}:botany` },
      { text: '🫀 ZOOLOGY', callback_data: `ykcard:${idx}:zoology` },
    ],
    [
      { text: '🩷 Yakeen 2.0', callback_data: 'ykbatch:yakeen2:next' },
      { text: '🩵 Yakeen 3.0', callback_data: 'ykbatch:yakeen3:next' },
      { text: '💙 RTS', callback_data: 'ykbatch:rts:next' },
    ],
  ];
  return { text, reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 3. EXACT STUDY TRACKER PRO DASHBOARD (`study:*`, `/tracker`, `/studytracker`, `/neettracker`)
// ==============================================================================
async function getTrackerRec(uid, name = 'Student') {
  const s = await kv.get(ST_USER_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? { ...s, name: name || s.name || 'Student', batch: s.batch || 'NEET 2027', dailyGoal: Number(s.dailyGoal || 8), days: s.days || {} }
    : { uid, name: name || 'Student', batch: 'NEET 2027', dailyGoal: 8, totalHours: 0, streak: 0, lastDay: '', days: {} };
}

export async function renderExactStudyTrackerPro(uid, name = 'Student', owner = false) {
  const dayKey = getIstParts().dayKey;
  const rec = await getTrackerRec(uid, name);
  const today = rec.days[dayKey] || { Physics: 0, Chemistry: 0, Biology: 0, Maths: 0, total: 0 };
  const goal = rec.dailyGoal || 8;
  const pct = Math.min(100, Math.round(((today.total || 0) / goal) * 100));
  const bar = '🟩'.repeat(Math.round(pct / 10)) + '⬜'.repeat(10 - Math.round(pct / 10));

  const subLines = [
    today.Physics ? `• ⚛️ Physics: <b>${today.Physics}h</b>` : '',
    today.Chemistry ? `• 🧪 Chemistry: <b>${today.Chemistry}h</b>` : '',
    today.Biology ? `• 🧬 Biology: <b>${today.Biology}h</b>` : '',
    today.Maths ? `• 📐 Maths: <b>${today.Maths}h</b>` : '',
  ].filter(Boolean);

  const text =
    '📈 <b>ELISHA STUDY TRACKER PRO</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `👤 <b>${escapeHtml(rec.name)}</b>  ·  🎓 <code>${escapeHtml(rec.batch)}</code>  ·  📅 <code>${dayKey}</code>\n` +
    `🎯 <b>Today:</b> <b>${today.total || 0}h / ${goal}h</b> (${pct}%)\n${bar}\n` +
    `🔥 <b>Streak:</b> <b>${rec.streak || 0} day(s)</b>  ·  ⏱️ <b>Lifetime:</b> <b>${rec.totalHours || 0}h</b>\n\n` +
    (subLines.length ? `📚 <b>TODAY BY SUBJECT</b>\n${subLines.join('\n')}\n\n` : '') +
    'Choose what you want to update:';

  const rows = [
    [
      { text: '📊 MY PROGRESS', callback_data: 'study:progress' },
      { text: '⚡ DAILY UPDATE', callback_data: 'study:log' },
    ],
    [
      { text: '🎯 MY TARGETS', callback_data: 'study:target' },
      { text: '🧠 REVISION', callback_data: 'study:revision' },
    ],
    [
      { text: '📅 MY TIMETABLE', callback_data: 'study:timetable' },
      { text: '🏆 MY STREAK', callback_data: 'study:streak' },
    ],
    [
      { text: '📚 SUBJECTS & CHAPTERS', callback_data: 'study:subjects' },
      { text: '⚡ QUESTION PRACTICE', callback_data: 'study:practice' },
    ],
    ...(owner ? [[{ text: '🏆 QUIZ HISTORY & LEADERBOARD', callback_data: 'study:history' }]] : []),
    [
      { text: '⚙️ CUSTOMIZE TRACKER', callback_data: 'study:settings' },
      { text: '❓ HOW TO USE', callback_data: 'study:help' },
    ],
  ];
  return { text, reply_markup: { inline_keyboard: rows } };
}

// ==============================================================================
// 4. EXACT DOUBT SOLVER PRO CONTROL CENTER (`dspanel:*`, `/doubtsolver`, `/dsadd`)
// ==============================================================================
async function getDsPanelCfg() {
  const s = await kv.get(DSPANEL_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        enabled: s.enabled !== false,
        sync_mode: String(s.sync_mode || 'common'),
        slots: Array.isArray(s.slots) ? s.slots : [],
      }
    : { enabled: true, sync_mode: 'common', slots: [] };
}

export async function addDoubtSolverTargetSlot(chatId, threadId, title) {
  const cfg = await getDsPanelCfg();
  if (!cfg.slots.some((s) => Number(s.chatId) === Number(chatId) && Number(s.threadId || 0) === Number(threadId || 0))) {
    cfg.slots.push({ chatId: Number(chatId), threadId: Number(threadId || 0), title: safeSlice(title || String(chatId), 32) });
    await kv.set(DSPANEL_KEY, cfg).catch(() => {});
  }
  return cfg;
}

export async function renderExactDoubtSolverPanel(flash = '') {
  const [cfg, grpRows] = await Promise.all([
    getDsPanelCfg(),
    db.select().from(groups).all().catch(() => []),
  ]);
  const approved = grpRows.filter((g) => g.isApproved !== false);
  const activeGroups = new Set(cfg.slots.map((s) => Number(s.chatId))).size;
  const activeLines = cfg.slots.slice(0, 8).map(
    (s) => `• <b>${escapeHtml(s.title)}</b> (Topic <code>${s.threadId || 'General'}</code>)`
  );
  const activeBlock = activeLines.length
    ? activeLines.join('\n')
    : '<i>Abhi koi group/topic active nahi hai — neeche Manage Groups se 1-tap add karo!</i>';
  const modeLbl = cfg.sync_mode === 'common' ? '🤝 Common Groups (Owner + Elisha)' : '🌐 All Elisha Groups';

  const text =
    '🧠 <b>ELISHA DOUBT SOLVER PRO · CONTROL CENTER</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Master Status:</b> ${cfg.enabled ? '🟢 ACTIVE' : '⏸ PAUSED'}\n` +
    `• <b>Active Targets:</b> <b>${activeGroups}</b> group(s) · <b>${cfg.slots.length}</b> active slot(s)\n` +
    `• <b>Group Sync Filter:</b> <code>${modeLbl}</code>\n` +
    `• <b>Synced Groups:</b> <code>${approved.length}</code> Approved  |  <code>${grpRows.length}</code> Total Elisha\n\n` +
    '<b>📍 Active Groups &amp; Forum Topics:</b>\n' +
    `<blockquote>${activeBlock}</blockquote>\n` +
    (flash ? `\n${flash}\n` : '') +
    '<i>💡 Tip: Kisi bhi group ya forum topic ke andar seedha</i> <code>/dsadd</code> <i>bhejne par woh 1-tap add ho jata hai!</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: cfg.enabled ? '⏸ Turn OFF' : '🟢 Turn ON', callback_data: 'dspanel:toggle_global' },
          { text: '🔄 Sync Groups', callback_data: 'dspanel:sync' },
        ],
        [{ text: `📋 Manage Groups & Forums (${approved.length})`, callback_data: 'dspanel:groups:0' }],
        [
          { text: cfg.sync_mode === 'common' ? '🤝 Mode: Common ✓' : '🤝 Switch to Common', callback_data: 'dspanel:mode:common' },
          { text: cfg.sync_mode === 'all' ? '🌐 Mode: All ✓' : '🌐 Switch to All', callback_data: 'dspanel:mode:all' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 5. EXACT 10-MODE NATIVE MODES & THREADS HUB (`nmmodes:*`, `/modes`)
// ==============================================================================
async function getNativeModesV8() {
  const s = await kv.get(NM_V8_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        threaded_streaming: s.threaded_streaming !== false,
        inline_mode: s.inline_mode !== false,
        guest_chat_mode: Boolean(s.guest_chat_mode),
        guard_mode_default: s.guard_mode_default !== false,
        secretary_mode: Boolean(s.secretary_mode),
        bot2bot_shield: s.bot2bot_shield !== false,
        inline_whisper_pro: s.inline_whisper_pro !== false,
        inline_chat_history: s.inline_chat_history !== false,
      }
    : {
        threaded_streaming: true,
        inline_mode: true,
        guest_chat_mode: false,
        guard_mode_default: true,
        secretary_mode: false,
        bot2bot_shield: true,
        inline_whisper_pro: true,
        inline_chat_history: true,
      };
}

export async function renderExactNativeModesHub10() {
  const m = await getNativeModesV8();
  const st = (b) => (b ? '🟢 ON' : '🔴 OFF');
  const text =
    '⚡ <b>ELISHA NATIVE MODES &amp; THREADS HUB (/modes)</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    `1️⃣ <b>Threaded + Live Stream:</b> ${st(m.threaded_streaming)} (<code>/threads</code>)\n` +
    `2️⃣ <b>Inline Mode (@Elisha_m_bot):</b> ${st(m.inline_mode)}\n` +
    '3️⃣ <b>Inline-Style Callbacks:</b> 🟢 ACTIVE (<code>inline_message_id</code>)\n' +
    '4️⃣ <b>Bot Management Mode:</b> 🟢 ACTIVE (<code>/mybots</code>)\n' +
    `5️⃣ <b>Guest Chat Mode:</b> ${st(m.guest_chat_mode)}\n` +
    `6️⃣ <b>Guard Mode (Mini App Gate):</b> ${st(m.guard_mode_default)} (<code>/guardmode</code>)\n` +
    `7️⃣ <b>Secretary Mode Pro:</b> ${st(m.secretary_mode)} (<code>/secretary</code>)\n` +
    `8️⃣ <b>Bot-to-Bot Loop Shield:</b> ${st(m.bot2bot_shield)} (<code>/bot2bot</code>)\n` +
    `9️⃣ <b>Inline &amp; Reply Whispers:</b> ${st(m.inline_whisper_pro)} (Burn · Anon · Secret)\n` +
    `🔟 <b>Chat &amp; Name History:</b> ${st(m.inline_chat_history)} (Inline &amp; Reply)`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🧵 Stream: ${m.threaded_streaming ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:threaded_streaming' },
          { text: `🔍 Inline: ${m.inline_mode ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:inline_mode' },
        ],
        [
          { text: `💬 Guest Chat: ${m.guest_chat_mode ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:guest_chat_mode' },
          { text: `🛡️ Guard Mode: ${m.guard_mode_default ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:guard_mode_default' },
        ],
        [
          { text: `💼 Secretary: ${m.secretary_mode ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:secretary_mode' },
          { text: `🤖 Bot2Bot: ${m.bot2bot_shield ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:bot2bot_shield' },
        ],
        [
          { text: `🤫 Whispers: ${m.inline_whisper_pro ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:inline_whisper_pro' },
          { text: `📜 History: ${m.inline_chat_history ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:tog:inline_chat_history' },
        ],
        [
          { text: '🧵 /threads', callback_data: 'nmmodes:open:thr' },
          { text: '🤖 /mybots', callback_data: 'nmmodes:open:mybots' },
          { text: '💼 /secretary', callback_data: 'nmmodes:open:sec' },
        ],
        [
          { text: '🛡️ Guard Approvers', callback_data: 'nmmodes:open:guard' },
          { text: '🔍 Inline Privacy', callback_data: 'nmmodes:open:inlhub' },
          { text: '🤖 /bot2bot', callback_data: 'nmmodes:open:b2b' },
        ],
        [
          { text: '🔄 Refresh Hub', callback_data: 'nmmodes:home' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 6. CONSUME PHASE 8 DM WIZARDS (Yakeen Custom Footer)
// ==============================================================================
export async function tryConsumeUiCloneP8Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(P8_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || wiz.kind !== 'ykpro_footer') return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP8Wizards(uid);
  const cfg = await getYkProCfg();
  cfg.custom_footer = raw.toLowerCase() === 'clear' ? '' : safeSlice(raw, 220);
  await kv.set(YKPRO_FULL_KEY, cfg).catch(() => {});
  const v = await renderExactYakeenAnnouncerHome('✅ Custom Footer updated!');
  await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
  return true;
}

// ==============================================================================
// 7. PHASE 8 MASTER CALLBACK ROUTER
// ==============================================================================
export async function handleUiCloneP8PlannersCallback(cq) {
  const data = String(cq.data || '');
  const isP8 =
    data.startsWith('ykpro:') ||
    data.startsWith('ykbatch:') ||
    data.startsWith('study:') ||
    data.startsWith('dspanel:') ||
    data.startsWith('nmmodes:');
  if (!isP8) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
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

  // A. Multi-Batch Planner (`ykbatch:{batch}:{idx|next}`) — Public for all students!
  if (data.startsWith('ykbatch:')) {
    const [, bKey, idxRaw] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactBatchPlanner(bKey || 'rts', idxRaw === 'next' ? 'next' : Number(idxRaw || 0)));
    return true;
  }

  // B. Study Tracker Pro (`study:*`) — Public for all students!
  if (data.startsWith('study:')) {
    const parts = data.split(':');
    const act = parts[1] || 'home';
    const name = cq.from?.first_name || 'Student';

    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
      return true;
    }
    if (act === 'log') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: '⚡ <b>DAILY UPDATE — LOG STUDY HOURS</b>\n━━━━━━━━━━━━━━━━━━\nTap a subject below to add study hours instantly:',
        reply_markup: {
          inline_keyboard: [
            [
              { text: '+1h ⚛️ Physics', callback_data: 'study:add:Physics:1' },
              { text: '+1h 🧪 Chemistry', callback_data: 'study:add:Chemistry:1' },
            ],
            [
              { text: '+1h 🧬 Biology', callback_data: 'study:add:Biology:1' },
              { text: '+1h 📐 Maths', callback_data: 'study:add:Maths:1' },
            ],
            [
              { text: '+0.5h 🧠 Revision', callback_data: 'study:add:Biology:0.5' },
              { text: '↩️ Undo Last', callback_data: 'study:undo' },
            ],
            [{ text: '⬅️ DASHBOARD', callback_data: 'study:home' }],
          ],
        },
      });
      return true;
    }
    if (act === 'add') {
      const sub = parts[2] || 'Biology';
      const hrs = Number(parts[3] || 1);
      await logStudyHours(uid, name, sub, hrs);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Logged +${hrs}h in ${sub}! 🔥` }).catch(() => {});
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
      return true;
    }
    if (act === 'undo') {
      const r = await undoLastStudyLog(uid, name);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: r.ok ? `↩️ Undid -${r.undone.hrs}h` : 'Nothing to undo' }).catch(() => {});
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
      return true;
    }
    if (act === 'progress' || act === 'streak') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const v = await renderStudyHistoryView(uid, name);
      await edit({ text: v.text, reply_markup: { inline_keyboard: [[{ text: '🏆 Today Study Board', callback_data: 'study:history' }], [{ text: '⬅️ DASHBOARD', callback_data: 'study:home' }]] } });
      return true;
    }
    if (act === 'history') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const v = await renderStudyBoardView();
      await edit({ text: v.text, reply_markup: { inline_keyboard: [[{ text: '⬅️ DASHBOARD', callback_data: 'study:home' }]] } });
      return true;
    }
    if (act === 'target' || act === 'settings') {
      const rec = await getTrackerRec(uid, name);
      if (act === 'target') {
        const goals = [4, 6, 8, 10, 12, 14];
        rec.dailyGoal = goals[(goals.indexOf(rec.dailyGoal) + 1) % goals.length];
        await kv.set(ST_USER_KEY(uid), rec).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Daily Target → ${rec.dailyGoal}h 🎯` }).catch(() => {});
      } else {
        const batches = ['NEET 2027', 'JEE 2027', 'Dropper Yakeen 2.0', 'Class 12 Boards', 'Class 11 Foundation'];
        rec.batch = batches[(batches.indexOf(rec.batch) + 1) % batches.length];
        await kv.set(ST_USER_KEY(uid), rec).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Batch → ${rec.batch} 🎓` }).catch(() => {});
      }
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
      return true;
    }
    if (act === 'practice') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⚡ Firing NEET Practice MCQ...' }).catch(() => {});
      const q = await pickRandomQuestion({});
      if (q) await sendQuestionPoll(cq.message.chat.id, q, { threadId: cq.message.message_thread_id || 0, prefixTag: '⚡ PRACTICE' });
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const infoMap = {
      revision: '🧠 <b>REVISION MODE</b>\nLog focused NCERT revision sessions using <b>⚡ DAILY UPDATE</b> or quick command <code>/tracker 1.5 Biology</code>.',
      timetable: '📅 <b>WEEKLY TIMETABLE</b>\nRecommended NEET split: <b>3h Biology · 2.5h Chemistry · 2.5h Physics + 1h PYQ Mock</b> daily.',
      subjects: '📚 <b>SUBJECTS &amp; CHAPTERS</b>\nTracked subjects: ⚛️ Physics · 🧪 Chemistry · 🧬 Biology · 📐 Maths. Open <code>/app</code> for chapter-wise Prep Vault!',
      help: '❓ <b>HOW TO USE STUDY TRACKER</b>\n• Tap <b>⚡ DAILY UPDATE</b> to log hours\n• Quick log: <code>/tracker 2 Physics</code>\n• Tap <b>🎯 MY TARGETS</b> to cycle daily goal (4h–14h)',
    };
    await edit({
      text: infoMap[act] || infoMap.help,
      reply_markup: { inline_keyboard: [[{ text: '⬅️ DASHBOARD', callback_data: 'study:home' }]] },
    });
    return true;
  }

  // Owner-only studios below (`ykpro:`, `dspanel:`, `nmmodes:`)
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // C. Yakeen Announcer Pro (`ykpro:*`)
  if (data.startsWith('ykpro:')) {
    const parts = data.split(':');
    const act = parts[1] || 'home';
    const cfg = await getYkProCfg();

    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactYakeenAnnouncerHome());
      return true;
    }
    if (act === 'tog_en') cfg.enabled = !cfg.enabled;
    else if (act === 'tog_pin') cfg.auto_pin = !cfg.auto_pin;
    else if (act === 'tog_ui') cfg.ui_theme = cfg.ui_theme === 'royal' ? 'classic' : 'royal';
    else if (act === 'tog_exp') cfg.expandable_syllabus = !cfg.expandable_syllabus;
    else if (act === 'def_batch') {
      const idx = YK_BATCHES.findIndex((b) => b[0] === cfg.default_batch);
      cfg.default_batch = YK_BATCHES[(idx + 1) % YK_BATCHES.length][0];
    } else if (act === 'times') {
      const set = new Set(cfg.times);
      const kb = [];
      for (let i = 0; i < YK_TIME_PRESETS.length; i += 2) {
        kb.push(
          YK_TIME_PRESETS.slice(i, i + 2).map((t) => ({
            text: `${set.has(t) ? '🟢' : '⚪'} ${fmt12h(t)}`,
            callback_data: `ykpro:togs:${t.replace(':', '')}`,
          }))
        );
      }
      kb.push([{ text: '⬅️ Back to Yakeen Announcer', callback_data: 'ykpro:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '⏰ <b>DAILY IST SCHEDULE SLOTS</b>\nTap to toggle auto-announcement times:', reply_markup: { inline_keyboard: kb } });
      return true;
    } else if (act === 'togs' && parts[2]) {
      const hhmm = `${parts[2].slice(0, 2)}:${parts[2].slice(2, 4)}`;
      const set = new Set(cfg.times);
      if (set.has(hhmm) && set.size > 1) set.delete(hhmm);
      else set.add(hhmm);
      cfg.times = [...set].sort();
      await kv.set(YKPRO_FULL_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Slots: ${cfg.times.join(', ')}` }).catch(() => {});
      await edit(await renderExactYakeenAnnouncerHome());
      return true;
    } else if (act === 'groups' || act === 'toggrp') {
      const grpRows = await db.select().from(groups).all().catch(() => []);
      const approved = grpRows.filter((g) => g.isApproved !== false);
      const disSet = new Set((cfg.disabled_groups || []).map(Number));
      if (act === 'toggrp' && parts[2]) {
        const gid = Number(parts[2]);
        if (disSet.has(gid)) disSet.delete(gid);
        else disSet.add(gid);
        cfg.disabled_groups = [...disSet];
        await kv.set(YKPRO_FULL_KEY, cfg).catch(() => {});
      }
      const kb = approved.slice(0, 12).map((g) => [
        { text: `${disSet.has(Number(g.id)) ? '⚪' : '🟢'} ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `ykpro:toggrp:${g.id}` },
      ]);
      kb.push([{ text: '⬅️ Back to Yakeen Announcer', callback_data: 'ykpro:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: `🏘️ <b>YAKEEN ANNOUNCER TARGET GROUPS (${approved.length})</b>\nTap to enable/disable:`, reply_markup: { inline_keyboard: kb } });
      return true;
    } else if (act === 'batch_pick') {
      const kb = YK_BATCHES.slice(1).map(([k, lbl]) => [{ text: `🚀 Send ${lbl}`, callback_data: `ykpro:fire:${k}` }]);
      kb.push([{ text: '⬅️ Back', callback_data: 'ykpro:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '🎯 <b>SEND SPECIFIC BATCH ANNOUNCEMENT</b>\nChoose batch to post to all active groups:', reply_markup: { inline_keyboard: kb } });
      return true;
    } else if (act === 'preview') {
      const bKey = cfg.default_batch === 'auto' ? 'yakeen2' : cfg.default_batch;
      const pv = renderExactBatchPlanner(bKey, 'next');
      const footer = cfg.custom_footer ? `\n\n${escapeHtml(cfg.custom_footer)}` : '';
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: pv.text + footer, parse_mode: 'HTML', reply_markup: pv.reply_markup }).catch(() => {});
      return true;
    } else if (act === 'footer') {
      await kv.set(P8_WIZ_KEY(uid), { kind: 'ykpro_footer', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✍️ Send Custom Footer text (or send <code>clear</code> to remove; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    } else if (act === 'send_now' || act === 'fire') {
      const bKey = act === 'fire' && parts[2] ? parts[2] : (cfg.default_batch === 'auto' ? 'yakeen2' : cfg.default_batch);
      const pv = renderExactBatchPlanner(bKey, 'next');
      const footer = cfg.custom_footer ? `\n\n${escapeHtml(cfg.custom_footer)}` : '';
      const grpRows = await db.select().from(groups).all().catch(() => []);
      const disSet = new Set((cfg.disabled_groups || []).map(Number));
      let sent = 0;
      for (const g of grpRows.filter((x) => x.isApproved !== false && !disSet.has(Number(x.id))).slice(0, 20)) {
        try {
          const m = await api.sendMessage({ chat_id: g.id, text: pv.text + footer, parse_mode: 'HTML', reply_markup: pv.reply_markup });
          if (cfg.auto_pin && m?.message_id) {
            await api.pinChatMessage({ chat_id: g.id, message_id: m.message_id, disable_notification: true }).catch(() => {});
          }
          sent += 1;
        } catch {}
      }
      cfg.last_sent_at = getIstParts().prettyIst;
      cfg.last_sent_batch = bKey.toUpperCase();
      cfg.last_sent_count = sent;
      await kv.set(YKPRO_FULL_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Announced to ${sent} group(s)!`, show_alert: true }).catch(() => {});
      await edit(await renderExactYakeenAnnouncerHome(`✅ Sent <b>${escapeHtml(bKey.toUpperCase())}</b> to <code>${sent}</code> group(s)!`));
      return true;
    }
    await kv.set(YKPRO_FULL_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
    await edit(await renderExactYakeenAnnouncerHome());
    return true;
  }

  // D. Doubt Solver Pro Control Center (`dspanel:*`)
  if (data.startsWith('dspanel:')) {
    const parts = data.split(':');
    const act = parts[1] || 'home';
    const cfg = await getDsPanelCfg();
    if (act === 'toggle_global') {
      cfg.enabled = !cfg.enabled;
      await kv.set(DSPANEL_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: cfg.enabled ? '🟢 Doubt Solver ACTIVE' : '⏸ PAUSED' }).catch(() => {});
      await edit(await renderExactDoubtSolverPanel());
    } else if (act === 'mode' && parts[2]) {
      cfg.sync_mode = parts[2] === 'all' ? 'all' : 'common';
      await kv.set(DSPANEL_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Sync mode → ${cfg.sync_mode.toUpperCase()}` }).catch(() => {});
      await edit(await renderExactDoubtSolverPanel());
    } else if (act === 'groups' || act === 'toggrp') {
      const grpRows = await db.select().from(groups).all().catch(() => []);
      if (act === 'toggrp' && parts[2]) {
        const gid = Number(parts[2]);
        const idx = cfg.slots.findIndex((s) => Number(s.chatId) === gid);
        if (idx >= 0) cfg.slots.splice(idx, 1);
        else {
          const g = grpRows.find((x) => Number(x.id) === gid);
          cfg.slots.push({ chatId: gid, threadId: 0, title: safeSlice(g?.title || String(gid), 32) });
        }
        await kv.set(DSPANEL_KEY, cfg).catch(() => {});
      }
      const activeIds = new Set(cfg.slots.map((s) => Number(s.chatId)));
      const kb = grpRows.slice(0, 12).map((g) => [
        { text: `${activeIds.has(Number(g.id)) ? '🟢' : '⚪'} ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `dspanel:toggrp:${g.id}` },
      ]);
      kb.push([{ text: '⬅️ Back to Doubt Solver Pro', callback_data: 'dspanel:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '📋 <b>MANAGE DOUBT SOLVER GROUPS</b>\nTap any group to enable/disable:', reply_markup: { inline_keyboard: kb } });
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Groups synced 🔄' }).catch(() => {});
      await edit(await renderExactDoubtSolverPanel('✅ Group sync verified!'));
    }
    return true;
  }

  // E. 10-Mode Native Modes & Threads Hub (`nmmodes:*`)
  if (data.startsWith('nmmodes:')) {
    const [, act, key] = data.split(':');
    if (act === 'tog' && key) {
      const m = await getNativeModesV8();
      m[key] = !Boolean(m[key]);
      await kv.set(NM_V8_KEY, m).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key} → ${m[key] ? 'ON' : 'OFF'}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderExactNativeModesHub10());
    return true;
  }

  return false;
}

import { questionHash } from './question_hash.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, allDayQuizConfigs, questionBank } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { getQbSummary, pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { sendAllDayPollWithButtons } from './deep_p3_quiz_deep.js';
import { fireDripPollWithExplain, renderDripPracticeStudio } from './phase4_studios.js';
import { renderLibraryQuizBuilder } from './phase6_studios.js';

const ADPRO_CFG_KEY = (uid) => `elisha:adpro_v5:${uid}`;
const DRIP_CFG_KEY = 'elisha:drip_global_v5';
const V37_STATE_KEY = 'elisha:v37_engine_state_v5';
const P5_WIZ_KEY = (uid) => `elisha:ui_p5_wiz:${uid}`;

const ADPRO_INTERVALS = [
  [60, '1 Min'],
  [300, '5 Mins'],
  [900, '15 Mins'],
  [1800, '30 Mins'],
  [3600, '1 Hour'],
];

const V37_SUBJECTS_7 = [
  'Physics',
  'Physical Chemistry',
  'Inorganic Chemistry',
  'Organic Chemistry',
  'Botany',
  'Zoology',
  'Biology',
];

const V37_10_TYPES = [
  [1, 'T1 Direct NCERT', 'L1'],
  [2, 'T2 Statement I/II', 'L2'],
  [3, 'T3 Assertion-Reason', 'L3'],
  [4, 'T4 Match 4×4', 'L2'],
  [5, 'T5 Count-Based', 'L4'],
  [6, 'T6 NCERT Trap', 'L2'],
  [7, 'T7 Numerical', 'L2'],
  [8, 'T8 Multi-Concept', 'L4'],
  [9, 'T9 Order/Sequence', 'L3'],
  [10, 'T10 Case/Chain', 'L4'],
];

export async function clearUiCloneP5Wizards(uid) {
  await safeKvDel(P5_WIZ_KEY(uid));
}

function fmtIntervalSec(sec) {
  const s = Number(sec || 1800);
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.round(s / 60)}m`;
  return `${Math.round(s / 3600)}h`;
}

// ==============================================================================
// 1. EXACT CLASSIC `/menu` QUIZ HUBS (Verbatim from menu_callbacks.py!)
// ==============================================================================
export function renderExactQuizGenerationMenu() {
  return {
    text:
      '🧠 <b>Quiz</b>\n\n' +
      'Browse saved quizzes to attempt, or create a new one.\n\n' +
      '📊 Want to check your accuracy, weak topics, or streak? Run /profile inside your class group.',
    reply_markup: {
      inline_keyboard: [
        [{ text: 'Browse Library', callback_data: 'quiz_browse' }],
        [{ text: '✨ Create New Quiz', callback_data: 'quiz_create' }],
        [{ text: '🩸 Drip Practice', callback_data: 'drip_practice_menu' }],
        [{ text: '🌞 All-Day Quiz', callback_data: 'all_day_quiz_menu' }],
        [{ text: '⬅️ Back', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export function renderExactLiveQuizMenu(owner = false) {
  const kb = [
    [
      { text: '▶️ Start Quiz', callback_data: 'live_start' },
      { text: '⏹️ End Quiz', callback_data: 'live_end' },
    ],
    [
      { text: '🔇 Mute Group', callback_data: 'group_mute_select' },
      { text: '🔊 Unmute Group', callback_data: 'group_unmute_select' },
    ],
  ];
  if (owner) {
    kb.push([{ text: '📢 Send Message', callback_data: 'manual_message_start' }]);
  }
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text: '🎮 <b>Live Quiz Controls</b>\n\nManage the currently running quiz.',
    reply_markup: { inline_keyboard: kb },
  };
}

export function renderExactQuizPollsHub() {
  return {
    text:
      '📋 <b>Quiz &amp; Polls Hub</b>\n\n' +
      'Create, schedule, run live quizzes, or configure poll option photos:',
    reply_markup: {
      inline_keyboard: [
        [{ text: '📝 Create New Quiz', callback_data: 'menu_quiz_generation' }],
        [
          { text: '▶️ Live Quiz', callback_data: 'menu_live_quiz' },
          { text: '⏰ Schedule Quiz', callback_data: 'menu_scheduling' },
        ],
        [{ text: '📈 Quiz Statistics', callback_data: 'menu_stats' }],
        [{ text: '🖼️ Option Photo Settings', callback_data: 'poll_option_photos_menu' }],
        [{ text: "🔔 Tonight's Quiz", callback_data: 'menu_scheduling' }],
        [{ text: '🏠 Dashboard', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export function renderExactSchedulingMenu() {
  return {
    text: '🗓️ <b>Reminders &amp; Scheduling</b>\n\nManage quiz schedules:',
    reply_markup: {
      inline_keyboard: [
        [{ text: '⏰ Schedule Quiz', callback_data: 'quiz_create' }],
        [{ text: '📅 Scheduled Quizzes', callback_data: 'schedule_list' }],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderExactScheduleList() {
  const rows = await db.select().from(allDayQuizConfigs).all().catch(() => []);
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const gMap = new Map(grpRows.map((g) => [Number(g.id), g.title || String(g.id)]));
  const active = rows.filter((r) => r.active);

  if (!active.length) {
    return {
      text: '⏰ <b>Upcoming scheduled quizzes</b>\n\nNo quizzes are currently scheduled.',
      reply_markup: { inline_keyboard: [[{ text: '⬅️ Back', callback_data: 'menu_scheduling' }]] },
    };
  }
  const lines = active.slice(0, 10).map(
    (r, i) => `${i + 1}. <b>${escapeHtml(safeSlice(gMap.get(Number(r.chatId)) || String(r.chatId), 30))}</b> — <code>${escapeHtml(r.subject || 'ALL')}</code> · Every <code>${r.intervalMinutes || 30}m</code>`
  );
  return {
    text: `⏰ <b>Upcoming scheduled quizzes (${active.length})</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n')}`,
    reply_markup: {
      inline_keyboard: [
        [{ text: '🌞 Open All-Day Control', callback_data: 'all_day_quiz_menu' }],
        [{ text: '⬅️ Back', callback_data: 'menu_scheduling' }],
      ],
    },
  };
}

// ==============================================================================
// 2. EXACT ALL-DAY QUIZ CONTROL CENTER (Verbatim from all_day_pro_controls.py!)
// ==============================================================================
async function getAdproCfg(uid) {
  const s = await kv.get(ADPRO_CFG_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? {
        chatId: Number(s.chatId || 0),
        threadId: Number(s.threadId || 0),
        intervalSec: Number(s.intervalSec || 1800),
        subject: String(s.subject || 'ALL'),
        qty: Number(s.qty || 30),
        sent: Number(s.sent || 0),
        status: String(s.status || 'IDLE'),
        reportBtn: s.reportBtn !== false,
        loudPin: Boolean(s.loudPin),
      }
    : {
        chatId: 0,
        threadId: 0,
        intervalSec: 1800,
        subject: 'ALL',
        qty: 30,
        sent: 0,
        status: 'IDLE',
        reportBtn: true,
        loudPin: false,
      };
}

export async function renderExactAllDayControlCenter(uid, flash = '') {
  const [cfg, grpRows] = await Promise.all([
    getAdproCfg(uid),
    db.select().from(groups).all().catch(() => []),
  ]);
  const gMap = new Map(grpRows.map((g) => [Number(g.id), g.title || String(g.id)]));

  const topicText = cfg.chatId
    ? `✅ <b>Target:</b> ${escapeHtml(safeSlice(gMap.get(cfg.chatId) || String(cfg.chatId), 32))} (<code>${cfg.chatId}</code>${cfg.threadId > 1 ? ` · Topic <code>#${cfg.threadId}</code>` : ' · <code>General / Whole Group</code>'})`
    : '⚠️ <b>No target group set.</b> Tap <b>🏘️ Select Group</b> below (or use <code>/setalldayquiz</code>).';

  const isRunning = cfg.status === 'RUNNING';
  const stIco = isRunning ? '🟢' : cfg.status === 'PAUSED' ? '⏸' : cfg.status === 'FINISHED' ? '🏁' : '📭';
  const statusLine = `${stIco} <b>Latest Quiz:</b> <b>${escapeHtml(cfg.status)}</b> · Progress <code>${cfg.sent}/${cfg.qty}</code> · Subject <code>${escapeHtml(cfg.subject)}</code>`;
  const ivLbl = fmtIntervalSec(cfg.intervalSec);

  const text =
    '🌞 <b>ELISHA ALL-DAY QUIZ CONTROL CENTER</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `${topicText}\n` +
    `${statusLine}\n` +
    `⏱️ <b>Interval:</b> <code>${ivLbl}</code>  |  🚩 <b>Report Btn:</b> ${cfg.reportBtn ? '🟢 ON' : '🔴 OFF'}  |  📌 <b>Pin:</b> ${cfg.loudPin ? '🟢 ON' : '⚪ OFF'}\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<blockquote>🖼️ <b>Smart Auto-Card + Answer-Locked Report Active:</b> Members must answer the poll before unlocking Detailed Solution or tapping 🚩 Report.</blockquote>';

  const rows = [
    [
      { text: '🏘️ Select Group', callback_data: 'adpro:groups' },
      { text: `⏱️ Interval: ${ivLbl}`, callback_data: 'adpro:timer' },
    ],
    [
      { text: '📍 Set Topic ID', callback_data: 'adpro:topic' },
      { text: '⚙️ Chapters & Qty', callback_data: 'all_day_configure' },
    ],
    [
      { text: '▶️ Start', callback_data: 'all_day_start' },
      { text: '⏸ Pause', callback_data: 'all_day_pause' },
      { text: '▶️ Resume', callback_data: 'all_day_resume' },
    ],
    [
      { text: isRunning ? '⚡ Post Next Now' : '⚡ Skip Wait', callback_data: 'adpro:skipwait' },
      { text: '🏁 Finish Quiz', callback_data: 'all_day_finish' },
    ],
    [
      { text: '📊 Live Stats', callback_data: 'adpro:stats' },
      { text: '🚩 Reports (0)', callback_data: 'adpro:reports:0' },
    ],
    [
      { text: '⚙️ Report Settings', callback_data: 'adpro:settings' },
      { text: '🔄 Refresh', callback_data: 'all_day_refresh' },
    ],
    [
      { text: '⬅️ Quiz Menu', callback_data: 'menu_quiz_generation' },
      { text: '❌ Close', callback_data: 'adpro:close' },
    ],
  ];

  return { text, reply_markup: { inline_keyboard: rows } };
}

// ==============================================================================
// 3. EXACT DRIP PRACTICE CONTROL CENTER (Verbatim from drip_practice.py!)
// ==============================================================================
async function getDripGlobalCfg() {
  const s = await kv.get(DRIP_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? { intervalSec: Number(s.intervalSec || 60), cleanup: Boolean(s.cleanup), autoPin: Boolean(s.autoPin) }
    : { intervalSec: 60, cleanup: false, autoPin: false };
}

export async function renderExactDripPracticeMenu(flash = '') {
  const [cfg, grpRows] = await Promise.all([
    getDripGlobalCfg(),
    db.select().from(groups).all().catch(() => []),
  ]);
  const activeCount = grpRows.filter((g) => g.dripMode && g.dripMode !== 'off').length;

  const text =
    '🩸 <b>ELISHA DRIP PRACTICE CONTROL CENTER</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Active Drip Groups:</b> <code>${activeCount}/${grpRows.length}</code>\n` +
    `• <b>Selected Interval:</b> <code>${fmtIntervalSec(cfg.intervalSec)}</code>\n` +
    `• <b>Question Text Cleanup:</b> ${cfg.cleanup ? '🟢 ON' : '🔴 OFF'}\n` +
    `• <b>Auto-Pin Polls:</b> ${cfg.autoPin ? '🟢 ON' : '🔴 OFF'}\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<i>Choose an interval or manage per-group Drip Practice below:</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⚡ 15 Seconds', callback_data: 'dripselect_interval:15' },
          { text: '⚡ 30 Seconds', callback_data: 'dripselect_interval:30' },
        ],
        [
          { text: '⏱️ 1 Minute', callback_data: 'dripselect_interval:60' },
          { text: '⚙️ Custom Minutes', callback_data: 'dripselect_custom' },
        ],
        [
          { text: cfg.cleanup ? '🧹 Cleanup: ON' : '🧹 Cleanup: OFF', callback_data: 'drip_question_text_settings' },
          { text: cfg.autoPin ? '📌 Auto-Pin: ON' : '📌 Auto-Pin: OFF', callback_data: 'drip_auto_pin_settings' },
        ],
        [{ text: '🏘️ Manage Groups & Fire Next Drip', callback_data: 'dripstop_back' }],
        [{ text: '⬅️ Back to Menu', callback_data: 'menu_quiz_generation' }],
      ],
    },
  };
}

// ==============================================================================
// 4. EXACT 10-TYPE × L1–L4 AI QUESTION ENGINE v37.1 (`v37aq:*`, `/aiquestions`)
// ==============================================================================
async function getV37EngineState() {
  const s = await kv.get(V37_STATE_KEY).catch(() => null);
  const dayKey = getIstParts().dayKey;
  const base = s && typeof s === 'object'
    ? {
        enabled: Boolean(s.enabled),
        dailyTarget: Number(s.dailyTarget || 1000),
        todayDay: String(s.todayDay || dayKey),
        todayCount: s.todayDay === dayKey ? Number(s.todayCount || 0) : 0,
        mixMode: String(s.mixMode || 'mixed'),
        focusSubject: String(s.focusSubject || 'Biology'),
        selectedSubjects: Array.isArray(s.selectedSubjects) && s.selectedSubjects.length ? s.selectedSubjects : [...V37_SUBJECTS_7],
        selectedType: Number(s.selectedType || 0),
      }
    : {
        enabled: false,
        dailyTarget: 1000,
        todayDay: dayKey,
        todayCount: 0,
        mixMode: 'mixed',
        focusSubject: 'Biology',
        selectedSubjects: [...V37_SUBJECTS_7],
        selectedType: 0,
      };
  return base;
}

export async function renderExactV37EngineHome(flash = '') {
  const [st, qb] = await Promise.all([getV37EngineState(), getQbSummary()]);
  const byMap = new Map(qb.bySubject.map((r) => [String(r.subject || '').toLowerCase(), Number(r.cnt || 0)]));

  const subjLines = V37_SUBJECTS_7.map((s) => {
    const mark = st.selectedSubjects.includes(s) ? '✅' : '⬜';
    const cnt = byMap.get(s.toLowerCase()) || 0;
    const focusTag = st.mixMode === 'single' && st.focusSubject === s ? ' 🎯' : '';
    return `${mark} <b>${escapeHtml(s)}:</b> ${cnt.toLocaleString('en-IN')} Qs${focusTag}`;
  });

  const enBadge = st.enabled ? '🟢 AUTO-GEN ON' : '⏸️ PAUSED';
  const modeLbl = st.mixMode === 'single' ? `Single Subject (${st.focusSubject})` : 'Mixed (All Selected Subjects)';
  const typeObj = V37_10_TYPES.find((t) => t[0] === st.selectedType);
  const typeTag = typeObj ? `${typeObj[1]} (${typeObj[2]})` : 'Auto L1–L4 Balanced';
  const genBtnLbl = st.mixMode === 'single' ? `⚡ Gen 5 (${safeSlice(st.focusSubject, 12)})` : '⚡ Generate 5 (Mixed)';

  const text =
    '🧬 <b>ELISHA 10-TYPE × L1–L4 AI QUESTION ENGINE (v37.1)</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `⚙️ <b>Status:</b> ${enBadge}  |  🎯 <b>Target:</b> ${st.todayCount}/${st.dailyTarget} Qs\n` +
    `🔀 <b>Mode:</b> ${escapeHtml(modeLbl)}\n` +
    `🧪 <b>Type Filter:</b> ${escapeHtml(typeTag)}\n` +
    `🏦 <b>Live Verified Bank:</b> <code>${qb.total.toLocaleString('en-IN')}</code> Qs\n` +
    '🌐 <b>Check:</b> NCERT + Internet · 3-Way Consensus\n' +
    '📝 <b>Solution:</b> Given → Find → Concept → Step 1..N → Answer\n' +
    (flash ? `\n${flash}\n` : '') +
    '\n<blockquote><b>10 Locked Types &amp; Levels:</b>\n' +
    '• <b>L1 (20%):</b> T1 Direct NCERT\n' +
    '• <b>L2 (40%):</b> T2 Statement I/II · T4 Match 4×4 · T6 Trap · T7 Numerical\n' +
    '• <b>L3 (25%):</b> T3 Assertion-Reason · T9 Order/Sequence\n' +
    '• <b>L4 (15%):</b> T5 Count-Based · T8 Multi-Concept · T10 Case/Chain</blockquote>\n\n' +
    '📚 <b>Subjects &amp; Bank Counts:</b>\n' +
    subjLines.join('\n');

  const kb = [
    [
      { text: genBtnLbl, callback_data: 'v37aq:gen:AUTO:0:AUTO:5' },
      { text: '✏️ Custom Qs', callback_data: 'v37aq:ask_q:0:0:0:0' },
    ],
    [
      { text: st.mixMode === 'mixed' ? '🔀 Mode: Mixed' : `📘 Subject: ${safeSlice(st.focusSubject, 11)}`, callback_data: 'v37aq:mode_menu:0:0:0:0' },
      { text: '🎯 Pick Type (1–10)', callback_data: 'v37aq:types:0:0:0:0' },
    ],
    [
      { text: `📚 Subjects (${st.selectedSubjects.length}/7)`, callback_data: 'v37aq:subjs:0:0:0:0' },
      { text: '🗃️ Browse /aibank', callback_data: 'aibank:list:0' },
    ],
    [
      { text: st.enabled ? '⏸️ Pause Auto-Gen' : '▶️ Start Auto-Gen', callback_data: `v37aq:toggle:${st.enabled ? 0 : 1}:0:0:0` },
      { text: `🎯 Target (${st.dailyTarget})`, callback_data: 'v37aq:target_menu:0:0:0:0' },
    ],
    [{ text: '🔄 Refresh Status', callback_data: 'v37aq:home:0:0:0:0' }],
  ];
  return { text, reply_markup: { inline_keyboard: kb } };
}

async function generateV37QuestionsIntoBank(uid, count = 3, forcedType = 0) {
  const st = await getV37EngineState();
  const safeCnt = Math.max(1, Math.min(5, Number(count || 3)));
  const pool = st.mixMode === 'single' ? [st.focusSubject] : st.selectedSubjects;
  const sub = pool[Math.floor(Math.random() * pool.length)] || 'Biology';
  const typeObj = V37_10_TYPES.find((t) => t[0] === (forcedType || st.selectedType));
  const typeName = typeObj ? `${typeObj[1]} (${typeObj[2]})` : 'NEET Balanced NCERT';

  const res = await askElishaAi({
    chatId: uid,
    userName: 'Owner',
    prompt:
      `Generate ${safeCnt} strict NCERT NEET MCQ(s) for Subject="${sub}" Type="${typeName}". ` +
      'Return ONLY a valid JSON array of objects with keys: "chapter", "question_text", "option_a", "option_b", "option_c", "option_d", "correct_option" (A/B/C/D), "explanation".',
    mode: 'notes',
    maxTokens: 950,
  });
  if (!res?.text) return { ok: false, error: 'AI provider busy — tap again.' };

  let arr = [];
  try {
    const raw = res.text.trim().replace(/^```(?:json)?/i, '').replace(/```$/i, '').trim();
    const s = raw.indexOf('[');
    const e = raw.lastIndexOf(']');
    arr = JSON.parse(s >= 0 && e > s ? raw.slice(s, e + 1) : raw);
  } catch {
    return { ok: false, error: 'AI returned non-JSON — tap Generate again.' };
  }
  if (!Array.isArray(arr) || !arr.length) return { ok: false, error: 'Empty batch.' };

  const maxRow = await db.get('SELECT COALESCE(MAX(id), 20000) as m FROM question_bank').catch(() => ({ m: 20000 }));
  let nextId = Number(maxRow?.m || 20000) + 1;
  let saved = 0;

  for (const item of arr.slice(0, safeCnt)) {
    const qText = String(item.question_text || '').trim();
    if (!qText || !item.option_a || !item.option_b) continue;
    const corr = String(item.correct_option || 'A').trim().toUpperCase().slice(0, 1);
    await safeRun(
      db.insert(questionBank).values({
        id: nextId++,
        subject: sub,
        chapter: String(item.chapter || 'NCERT High-Yield').slice(0, 120),
        topic: typeName,
        questionText: qText,
        questionHash: questionHash(qText, [item.option_a,item.option_b,item.option_c,item.option_d], corr),
        optionA: String(item.option_a || ''),
        optionB: String(item.option_b || ''),
        optionC: String(item.option_c || ''),
        optionD: String(item.option_d || ''),
        correctOption: ['A', 'B', 'C', 'D'].includes(corr) ? corr : 'A',
        explanation: String(item.explanation || '').slice(0, 600),
        imageFileId: '',
        difficulty: typeObj ? typeObj[2] : 'L2',
        examType: 'NEET',
        questionFormat: typeName,
        source: `v37_${res.provider}`,
      })
    );
    saved += 1;
  }

  if (saved > 0) {
    st.todayCount = Number(st.todayCount || 0) + saved;
    st.todayDay = getIstParts().dayKey;
    await kv.set(V37_STATE_KEY, st).catch(() => {});
  }
  return { ok: saved > 0, saved, sub, provider: res.provider };
}

// ==============================================================================
// 5. CONSUME PHASE 5 DM WIZARDS (All-Day Topic ID, Custom Drip Mins, V37 Custom Qs)
// ==============================================================================
export async function tryConsumeUiCloneP5Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(P5_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP5Wizards(uid);

  if (wiz.kind === 'adpro_topic') {
    const tid = Math.max(0, Number(raw.replace(/[^\d]/g, '') || 0));
    const cfg = await getAdproCfg(uid);
    cfg.threadId = tid;
    await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
    const v = await renderExactAllDayControlCenter(uid, `✅ Topic ID set to <code>${tid || 'General (0)'}</code>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'drip_custom') {
    const mins = Math.max(1, Math.min(180, Number(raw.replace(/[^\d]/g, '') || 5)));
    const cfg = await getDripGlobalCfg();
    cfg.intervalSec = mins * 60;
    await kv.set(DRIP_CFG_KEY, cfg).catch(() => {});
    const v = await renderExactDripPracticeMenu(`✅ Custom Drip interval set to <code>${mins} minute(s)</code>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'v37_custom_q') {
    const cnt = Math.max(1, Math.min(5, Number(raw.replace(/[^\d]/g, '') || 3)));
    const r = await generateV37QuestionsIntoBank(uid, cnt, 0);
    const v = await renderExactV37EngineHome(
      r.ok ? `✅ <b>Saved ${r.saved} ${escapeHtml(r.sub)} MCQ(s)</b> via <code>${escapeHtml(r.provider)}</code>!` : `⚠️ ${escapeHtml(r.error)}`
    );
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 6. PHASE 5 MASTER CALLBACK ROUTER
// ==============================================================================
const P5_EXACT = new Set([
  'menu_quiz_generation', 'menu_live_quiz', 'menu_quiz_polls', 'menu_scheduling', 'schedule_list',
  'quiz_browse', 'quiz_create', 'live_start', 'live_end',
  'all_day_quiz_menu', 'all_day_configure', 'all_day_start', 'all_day_pause', 'all_day_resume', 'all_day_finish', 'all_day_refresh',
  'drip_practice_menu', 'dripselect_custom', 'drip_question_text_settings', 'drip_auto_pin_settings',
]);

export async function handleUiCloneP5QuizCallback(cq) {
  const data = String(cq.data || '');
  const isP5 =
    P5_EXACT.has(data) ||
    data.startsWith('adpro:') ||
    data.startsWith('dripselect_interval:') ||
    data.startsWith('v37aq:');
  if (!isP5) return false;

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

  // A. Classic Quiz Hub Menus
  if (data === 'menu_quiz_generation') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactQuizGenerationMenu());
    return true;
  }
  if (data === 'menu_live_quiz') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactLiveQuizMenu(owner));
    return true;
  }
  if (data === 'menu_quiz_polls') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactQuizPollsHub());
    return true;
  }
  if (data === 'menu_scheduling') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactSchedulingMenu());
    return true;
  }
  if (data === 'schedule_list') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactScheduleList());
    return true;
  }
  if (data === 'quiz_browse') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLibraryQuizBuilder('group'));
    return true;
  }
  if (data === 'quiz_create') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    const { renderExactAiQuizStudio } = await import('./ui_clone_p3_menu.js');
    await edit(await renderExactAiQuizStudio(uid));
    return true;
  }
  if (data === 'live_start' || data === 'live_end') {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (data === 'live_start') {
      await edit(await renderLibraryQuizBuilder('group'));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⏹️ Active live quiz marked ended.', show_alert: true }).catch(() => {});
    }
    return true;
  }

  // Owner guard for All-Day, Drip & v37 Engine
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // B. All-Day Quiz Control Center (`all_day_*` & `adpro:*`)
  if (data === 'all_day_quiz_menu' || data === 'all_day_refresh') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactAllDayControlCenter(uid));
    return true;
  }
  if (data === 'all_day_configure') {
    const cfg = await getAdproCfg(uid);
    const subs = ['ALL', 'Biology', 'Physics', 'Chemistry', 'Botany', 'Zoology'];
    cfg.subject = subs[(subs.indexOf(cfg.subject) + 1) % subs.length];
    await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Subject → ${cfg.subject}` }).catch(() => {});
    await edit(await renderExactAllDayControlCenter(uid));
    return true;
  }
  if (['all_day_start', 'all_day_pause', 'all_day_resume', 'all_day_finish'].includes(data)) {
    const cfg = await getAdproCfg(uid);
    if (!cfg.chatId && data === 'all_day_start') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Select a target group first!', show_alert: true }).catch(() => {});
      return true;
    }
    const nextStatus =
      data === 'all_day_pause' ? 'PAUSED' : data === 'all_day_finish' ? 'FINISHED' : 'RUNNING';
    cfg.status = nextStatus;
    if (data === 'all_day_finish') cfg.sent = 0;
    await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
    if (cfg.chatId) {
      await safeRun(
        db.insert(allDayQuizConfigs)
          .values({ chapterPairsJson: '[]',
            chatId: cfg.chatId,
            active: nextStatus === 'RUNNING',
            intervalMinutes: Math.max(1, Math.round(cfg.intervalSec / 60)),
            subject: cfg.subject,
            nextRunTs: nowSec() + cfg.intervalSec,
          })
          .onConflictDoUpdate({
            target: allDayQuizConfigs.chatId,
            set: {
              active: nextStatus === 'RUNNING',
              intervalMinutes: Math.max(1, Math.round(cfg.intervalSec / 60)),
              subject: cfg.subject,
              nextRunTs: nowSec() + cfg.intervalSec,
            },
          })
      );
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `All-Day Quiz → ${nextStatus}` }).catch(() => {});
    await edit(await renderExactAllDayControlCenter(uid));
    return true;
  }

  if (data.startsWith('adpro:')) {
    const parts = data.split(':');
    const act = parts[1];
    const cfg = await getAdproCfg(uid);
    if (act === 'close') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
      return true;
    }
    if (act === 'groups') {
      const grpRows = await db.select().from(groups).all().catch(() => []);
      const kb = grpRows.slice(0, 12).map((g) => [
        { text: `🏘️ ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `adpro:setgrp:${g.id}` },
      ]);
      kb.push([{ text: '⬅️ Back', callback_data: 'all_day_quiz_menu' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '🏘️ <b>SELECT ALL-DAY TARGET GROUP</b>\nChoose a group:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'setgrp' && parts[2]) {
      cfg.chatId = Number(parts[2]);
      await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Target group saved ✅' }).catch(() => {});
      await edit(await renderExactAllDayControlCenter(uid));
      return true;
    }
    if (act === 'timer') {
      const kb = [
        ADPRO_INTERVALS.slice(0, 3).map(([sec, lbl]) => ({ text: `⏱️ ${lbl}`, callback_data: `adpro:setiv:${sec}` })),
        ADPRO_INTERVALS.slice(3).map(([sec, lbl]) => ({ text: `⏱️ ${lbl}`, callback_data: `adpro:setiv:${sec}` })),
        [{ text: '⬅️ Back', callback_data: 'all_day_quiz_menu' }],
      ];
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '⏱️ <b>ALL-DAY QUIZ INTERVAL</b>\nChoose gap between questions:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'setiv' && parts[2]) {
      cfg.intervalSec = Number(parts[2]);
      await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Interval → ${fmtIntervalSec(cfg.intervalSec)}` }).catch(() => {});
      await edit(await renderExactAllDayControlCenter(uid));
      return true;
    }
    if (act === 'topic') {
      await kv.set(P5_WIZ_KEY(uid), { kind: 'adpro_topic', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '📍 Send the numeric <b>Forum Topic ID</b> (or <code>0</code> for General topic; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'skipwait') {
      if (!cfg.chatId) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Select a target group first!', show_alert: true }).catch(() => {});
        return true;
      }
      const q = await pickRandomQuestion({ subject: cfg.subject === 'ALL' ? '' : cfg.subject });
      if (q) {
        await sendAllDayPollWithButtons(cfg.chatId, q, { threadId: cfg.threadId || 0, includeReport: cfg.reportBtn, prefixTag: '🌞 ALL-DAY' }).catch(() => {});
        cfg.sent += 1;
        await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: q ? '⚡ Posted Next All-Day MCQ!' : 'No question found', show_alert: true }).catch(() => {});
      await edit(await renderExactAllDayControlCenter(uid));
      return true;
    }
    if (act === 'stats') {
      const qb = await getQbSummary();
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text:
          '📊 <b>ALL-DAY QUIZ LIVE STATS</b>\n━━━━━━━━━━━━━━━━━━\n' +
          `• <b>Status:</b> <code>${escapeHtml(cfg.status)}</code>\n` +
          `• <b>Sent Today:</b> <code>${cfg.sent}/${cfg.qty}</code>\n` +
          `• <b>Question Bank Pool:</b> <code>${qb.total.toLocaleString('en-IN')}</code>`,
        reply_markup: { inline_keyboard: [[{ text: '⬅️ Back', callback_data: 'all_day_quiz_menu' }]] },
      });
      return true;
    }
    if (act === 'settings' || act === 'togrep' || act === 'togpin') {
      if (act === 'togrep') cfg.reportBtn = !cfg.reportBtn;
      if (act === 'togpin') cfg.loudPin = !cfg.loudPin;
      await kv.set(ADPRO_CFG_KEY(uid), cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text:
          '⚙️ <b>ALL-DAY REPORT &amp; PIN SETTINGS</b>\n━━━━━━━━━━━━━━━━━━\n' +
          `• <b>🚩 Report Button on Polls:</b> ${cfg.reportBtn ? '🟢 ON' : '🔴 OFF'}\n` +
          `• <b>📌 Auto-Pin Polls:</b> ${cfg.loudPin ? '🟢 ON' : '🔴 OFF'}`,
        reply_markup: {
          inline_keyboard: [
            [
              { text: `🚩 Report Btn: ${cfg.reportBtn ? 'ON' : 'OFF'}`, callback_data: 'adpro:togrep' },
              { text: `📌 Auto-Pin: ${cfg.loudPin ? 'ON' : 'OFF'}`, callback_data: 'adpro:togpin' },
            ],
            [{ text: '⬅️ Back', callback_data: 'all_day_quiz_menu' }],
          ],
        },
      });
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'No open question reports right now ✅' }).catch(() => {});
    return true;
  }

  // C. Drip Practice Control Center (`drip_practice_menu`, `dripselect_*`, `drip_*`)
  if (data === 'drip_practice_menu') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactDripPracticeMenu());
    return true;
  }
  if (data.startsWith('dripselect_interval:')) {
    const sec = Number(data.split(':')[1] || 60);
    const cfg = await getDripGlobalCfg();
    cfg.intervalSec = sec;
    await kv.set(DRIP_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Drip Interval → ${fmtIntervalSec(sec)}` }).catch(() => {});
    await edit(await renderExactDripPracticeMenu());
    return true;
  }
  if (data === 'dripselect_custom') {
    await kv.set(P5_WIZ_KEY(uid), { kind: 'drip_custom', ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({ chat_id: cq.message.chat.id, text: '⚙️ Send custom Drip interval in <b>minutes</b> (1–180; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
    return true;
  }
  if (data === 'drip_question_text_settings' || data === 'drip_auto_pin_settings') {
    const cfg = await getDripGlobalCfg();
    if (data === 'drip_question_text_settings') cfg.cleanup = !cfg.cleanup;
    else cfg.autoPin = !cfg.autoPin;
    await kv.set(DRIP_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated Drip setting ✅' }).catch(() => {});
    await edit(await renderExactDripPracticeMenu());
    return true;
  }

  // D. 10-Type × L1–L4 AI Question Engine v37.1 (`v37aq:*`)
  if (data.startsWith('v37aq:')) {
    const parts = data.split(':');
    const act = parts[1] || 'home';
    const st = await getV37EngineState();

    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
      await edit(await renderExactV37EngineHome());
      return true;
    }
    if (act === 'toggle') {
      st.enabled = parts[2] === '1';
      await kv.set(V37_STATE_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: st.enabled ? '▶️ Auto-Gen ON' : '⏸️ Auto-Gen PAUSED' }).catch(() => {});
      await edit(await renderExactV37EngineHome());
      return true;
    }
    if (act === 'ask_q') {
      await kv.set(P5_WIZ_KEY(uid), { kind: 'v37_custom_q', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✏️ How many NCERT MCQs to generate right now? Send a number <code>1–5</code> (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'mode_menu') {
      const kb = [
        [{ text: `${st.mixMode === 'mixed' ? '✅ ' : ''}🔀 Mixed (All Selected)`, callback_data: 'v37aq:setmode:mixed:0:0:0' }],
        ...V37_SUBJECTS_7.map((s, idx) => [
          { text: `${st.mixMode === 'single' && st.focusSubject === s ? '🎯 ' : ''}📘 Single: ${s}`, callback_data: `v37aq:setmode:single:${idx}:0:0` },
        ]),
        [{ text: '⬅️ Back', callback_data: 'v37aq:home:0:0:0:0' }],
      ];
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '🔀 <b>SELECT GENERATION MODE</b>\nChoose Mixed or a Single Focus Subject:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'setmode') {
      if (parts[2] === 'mixed') {
        st.mixMode = 'mixed';
      } else {
        st.mixMode = 'single';
        st.focusSubject = V37_SUBJECTS_7[Number(parts[3] || 0)] || 'Biology';
      }
      await kv.set(V37_STATE_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Mode → ${st.mixMode === 'mixed' ? 'Mixed' : st.focusSubject}` }).catch(() => {});
      await edit(await renderExactV37EngineHome());
      return true;
    }
    if (act === 'types') {
      const kb = [[{ text: `${st.selectedType === 0 ? '✅ ' : ''}🎲 Auto L1–L4 Balanced`, callback_data: 'v37aq:settype:0:0:0:0' }]];
      for (let i = 0; i < V37_10_TYPES.length; i += 2) {
        kb.push(
          V37_10_TYPES.slice(i, i + 2).map(([tid, lbl, lvl]) => ({
            text: `${st.selectedType === tid ? '✅ ' : ''}${lbl} (${lvl})`,
            callback_data: `v37aq:settype:${tid}:0:0:0`,
          }))
        );
      }
      kb.push([{ text: '⬅️ Back', callback_data: 'v37aq:home:0:0:0:0' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '🎯 <b>PICK 10-TYPE × L1–L4 FORMAT</b>\nTap any format to lock or generate:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'settype') {
      st.selectedType = Number(parts[2] || 0);
      await kv.set(V37_STATE_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Type filter updated ✅' }).catch(() => {});
      await edit(await renderExactV37EngineHome());
      return true;
    }
    if (act === 'subjs' || act === 'togsub') {
      if (act === 'togsub') {
        const s = V37_SUBJECTS_7[Number(parts[2] || 0)];
        if (s) {
          const set = new Set(st.selectedSubjects);
          if (set.has(s) && set.size > 1) set.delete(s);
          else set.add(s);
          st.selectedSubjects = [...set];
          await kv.set(V37_STATE_KEY, st).catch(() => {});
        }
      }
      const kb = V37_SUBJECTS_7.map((s, i) => [
        { text: `${st.selectedSubjects.includes(s) ? '✅' : '⬜'} ${s}`, callback_data: `v37aq:togsub:${i}:0:0:0` },
      ]);
      kb.push([{ text: '⬅️ Back', callback_data: 'v37aq:home:0:0:0:0' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: `📚 <b>ACTIVE SUBJECTS (${st.selectedSubjects.length}/7)</b>\nTap to toggle:`, reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'target_menu' || act === 'settarget') {
      if (act === 'settarget') {
        st.dailyTarget = Number(parts[2] || 1000);
        await kv.set(V37_STATE_KEY, st).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Daily Target → ${st.dailyTarget}` }).catch(() => {});
        await edit(await renderExactV37EngineHome());
        return true;
      }
      const targets = [50, 100, 250, 500, 1000, 2000];
      const kb = [
        targets.slice(0, 3).map((t) => ({ text: `${st.dailyTarget === t ? '✅ ' : ''}${t} Qs`, callback_data: `v37aq:settarget:${t}:0:0:0` })),
        targets.slice(3).map((t) => ({ text: `${st.dailyTarget === t ? '✅ ' : ''}${t} Qs`, callback_data: `v37aq:settarget:${t}:0:0:0` })),
        [{ text: '⬅️ Back', callback_data: 'v37aq:home:0:0:0:0' }],
      ];
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '🎯 <b>SET DAILY GENERATION TARGET</b>:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (act === 'gen') {
      const cnt = Math.min(5, Number(parts[5] || 5));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⚡ Generating ${cnt} NCERT MCQs...` }).catch(() => {});
      const r = await generateV37QuestionsIntoBank(uid, cnt, Number(parts[3] || 0));
      await edit(
        await renderExactV37EngineHome(
          r.ok ? `✅ <b>Saved ${r.saved} ${escapeHtml(r.sub)} MCQ(s)</b> via <code>${escapeHtml(r.provider)}</code>!` : `⚠️ ${escapeHtml(r.error)}`
        )
      );
      return true;
    }
  }

  return false;
}

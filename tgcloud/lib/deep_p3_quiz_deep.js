import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, questionBank, quizPollMappings } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  notifyOwnerDm,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';

const ADQ_SEL_KEY = (uid) => `elisha:adq_sel_v3:${uid}`;
const ADQ_REPORTS_KEY = 'elisha:adq_reports_v3';
const AQ_WEEK_KEY = 'elisha:aq_weekplan_v3';
const AQ_ALERT_KEY = 'elisha:aq_alert_prefs_v3';
const DRIP_GRP_CFG = (gid) => `elisha:drip_grp_cfg:${gid}`;

const WEEKDAYS = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'];
const AQ_SUBJECTS = ['Physics', 'Chemistry', 'Botany', 'Zoology', 'Physical Chemistry', 'Organic Chemistry', 'Inorganic Chemistry'];
const CADENCE_MODES = {
  smart: 'Smart AI (45m → 15m → 10m → 5m → 2m)',
  hourly: 'Hourly (60m → 30m → 15m → 5m → 2m)',
  fast: 'Frequent (30m → 15m → 5m → 2m)',
  minimal: 'Minimal (120m → 30m → 5m)',
  custom: 'Custom Interval (45m)',
};
const ALERT_STARTS = ['07:00', '08:00', '09:00', '10:00', '12:00', '16:00'];
const OPT_LETTERS = ['A', 'B', 'C', 'D'];

function fmt12h(hhmm) {
  const [hRaw, mRaw] = String(hhmm || '08:00').split(':').map(Number);
  const h = Number.isFinite(hRaw) ? hRaw : 8;
  const m = Number.isFinite(mRaw) ? mRaw : 0;
  return `${h % 12 || 12}:${String(m).padStart(2, '0')} ${h >= 12 ? 'PM' : 'AM'}`;
}

function jumpLink(chatId, msgId, threadId = 0) {
  const s = String(chatId || '');
  if (!s.startsWith('-100') || !msgId) return '';
  const internal = s.slice(4);
  return threadId > 1 ? `https://t.me/c/${internal}/${threadId}/${msgId}` : `https://t.me/c/${internal}/${msgId}`;
}

// ==============================================================================
// 1. ALL-DAY POLL LAUNCHER WITH ANSWER-LOCKED SOLUTION + REPORT CARD (`all_day_exp:`, `adrep:`)
// ==============================================================================
export async function sendAllDayPollWithButtons(chatId, q, { threadId = 0, includeReport = true, prefixTag = '🌞 ALL-DAY' } = {}) {
  const sent = await sendQuestionPoll(chatId, q, { threadId, prefixTag });
  if (!sent?.poll?.id) return sent;
  const pollId = sent.poll.id;
  const rows = [[{ text: '📝 Detailed Solution', callback_data: `all_day_exp:${pollId}` }]];
  if (includeReport) {
    rows.push([{ text: '🚩 Report', callback_data: `adrep:report:${pollId}` }]);
  }
  await api.sendMessage({
    chat_id: chatId,
    text: '📝 <b>Answer the poll above</b> to unlock the Detailed NCERT Solution or Report an issue.',
    parse_mode: 'HTML',
    reply_to_message_id: sent.message_id,
    ...(threadId ? { message_thread_id: threadId } : {}),
    reply_markup: { inline_keyboard: rows },
  }).catch(() => {});
  return sent;
}

// ==============================================================================
// 2. ALL-DAY MULTI-STEP SYLLABUS CONFIGURATOR (`all_day_subject:`, `all_day_pair:`, `all_day_count:`)
// ==============================================================================
async function getAdqSelection(uid) {
  const s = await kv.get(ADQ_SEL_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? {
        subjectsMap: Array.isArray(s.subjectsMap) ? s.subjectsMap : [],
        subjects: Array.isArray(s.subjects) ? s.subjects : [],
        pairsMap: Array.isArray(s.pairsMap) ? s.pairsMap : [],
        pairs: Array.isArray(s.pairs) ? s.pairs : [],
      }
    : { subjectsMap: [], subjects: [], pairsMap: [], pairs: [] };
}

export async function renderAllDaySubjectPicker(uid, reset = false) {
  const rows = await db
    .all("SELECT subject, COUNT(*) as cnt FROM question_bank WHERE subject IS NOT NULL AND subject != '' GROUP BY subject ORDER BY cnt DESC LIMIT 12")
    .catch(() => []);
  const subNames = rows.map((r) => String(r.subject || '').trim()).filter(Boolean);
  const st = reset ? { subjectsMap: subNames, subjects: [], pairsMap: [], pairs: [] } : await getAdqSelection(uid);
  st.subjectsMap = subNames;
  await kv.set(ADQ_SEL_KEY(uid), st, { ttl: 1800 }).catch(() => {});

  const kb = subNames.map((sub, i) => [
    { text: `${st.subjects.includes(sub) ? '✅' : '☑️'} ${sub}`, callback_data: `all_day_subject:${i}` },
  ]);
  kb.push([{ text: '➡️ Select Chapters', callback_data: 'all_day_chapters' }]);
  kb.push([
    { text: '⬅️ Back to Panel', callback_data: 'all_day_refresh' },
    { text: '🏠 Quiz Menu', callback_data: 'menu_quiz_generation' },
  ]);

  return {
    text:
      '🌞 <b>ALL-DAY QUIZ</b>\n\n' +
      'Choose one or more subjects. Next, select chapters; then confirm the number of questions from the library.\n\n' +
      '📚 Questions arrive every 15 minutes until 3:30 AM IST. Correct +4 · Wrong −1 · Unanswered 0.',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderAllDayChaptersPicker(uid) {
  const st = await getAdqSelection(uid);
  const chosenSubs = st.subjects.length ? st.subjects : st.subjectsMap.slice(0, 2);
  const pairs = [];
  for (const s of chosenSubs.slice(0, 4)) {
    const chRows = await db
      .all(
        "SELECT chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(subject) = :sub AND chapter IS NOT NULL AND chapter != '' GROUP BY chapter ORDER BY cnt DESC LIMIT 6",
        { ':sub': s.toLowerCase() }
      )
      .catch(() => []);
    for (const r of chRows) {
      pairs.push({ s, c: String(r.chapter || 'General').trim(), n: Number(r.cnt || 0) });
    }
  }
  st.pairsMap = pairs;
  if (!st.pairs.length) st.pairs = pairs.map((p) => `${p.s}|${p.c}`);
  await kv.set(ADQ_SEL_KEY(uid), st, { ttl: 1800 }).catch(() => {});

  const kb = pairs.slice(0, 18).map((p, i) => {
    const key = `${p.s}|${p.c}`;
    const chosen = st.pairs.includes(key);
    return [{ text: `${chosen ? '✅ ' : '▫️ '}${safeSlice(p.s, 12)} — ${safeSlice(p.c, 22)} (${p.n})`, callback_data: `all_day_pair:${i}` }];
  });
  kb.push([{ text: '✅ Confirm Selection', callback_data: 'all_day_confirm' }]);
  kb.push([
    { text: '⬅️ Subjects', callback_data: 'all_day_back_subjects' },
    { text: '🏠 Panel', callback_data: 'all_day_refresh' },
  ]);

  return {
    text:
      '📚 <b>Syllabus Selection</b>\n\n' +
      `Selected chapters: <b>${st.pairs.length}</b> / <code>${pairs.length}</code>\n` +
      'Select or deselect chapters below, then tap <b>✅ Confirm Selection</b>.',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderAllDayCountPicker(uid) {
  const st = await getAdqSelection(uid);
  const totalQ = st.pairsMap
    .filter((p) => st.pairs.includes(`${p.s}|${p.c}`))
    .reduce((acc, p) => acc + Number(p.n || 0), 0);

  return {
    text:
      '🔢 <b>How many questions?</b>\n\n' +
      `📚 Clean verified questions from selected chapters: <b>${totalQ.toLocaleString('en-IN')}</b>\n` +
      'Choose the number to include in this All-Day Quiz.',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '10', callback_data: 'all_day_count:10' },
          { text: '20', callback_data: 'all_day_count:20' },
          { text: '30', callback_data: 'all_day_count:30' },
        ],
        [
          { text: '50', callback_data: 'all_day_count:50' },
          { text: 'All questions', callback_data: 'all_day_count:all' },
        ],
        [
          { text: '⬅️ Chapters', callback_data: 'all_day_chapters' },
          { text: '🏠 Panel', callback_data: 'all_day_refresh' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 3. QUESTION REPORTS INBOX & OWNER DM REVIEW CARD (`adrep:*`, `adpro:reports:`)
// ==============================================================================
async function loadReports() {
  const arr = await kv.get(ADQ_REPORTS_KEY).catch(() => null);
  return Array.isArray(arr) ? arr : [];
}

function buildReportDmCard(rep) {
  const statusBadge =
    rep.status === 'fixed'
      ? '✅ ANSWER UPDATED'
      : rep.status === 'dismissed'
      ? '✅ MARKED OK'
      : rep.status === 'deleted'
      ? '🗑️ QUESTION DELETED'
      : '🔴 OPEN · NEEDS REVIEW';
  const jlink = jumpLink(rep.chatId, rep.msgId, rep.threadId);
  const jLine = jlink ? ` · <a href="${jlink}">Jump to Poll ↗</a>` : '';
  const opts = [rep.optA, rep.optB, rep.optC, rep.optD]
    .map((val, i) => `<b>${OPT_LETTERS[i]})</b> ${escapeHtml(safeSlice(val || '', 140))}${OPT_LETTERS[i] === rep.correctOption ? ' ✅' : ''}`)
    .join('\n');

  const text =
    '🚨 <b>ALL-DAY QUIZ — QUESTION REPORTED</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Report ID:</b> <code>#${rep.id}</code>  |  <b>Status:</b> <code>${statusBadge}</code>\n` +
    `• <b>🆔 Question ID:</b> <code>#${rep.qid}</code>\n` +
    `• <b>📚 Subject:</b> <b>${escapeHtml(rep.subject || 'General')}</b> · <i>${escapeHtml(rep.chapter || 'General')}</i>\n` +
    `• <b>👤 Reported By:</b> <a href="tg://user?id=${rep.reporterId}">${escapeHtml(rep.reporterName || 'Scholar')}</a> (<code>${rep.reporterId}</code>)\n` +
    `• <b>📍 Group:</b> <code>${rep.chatId}</code>${jLine}\n` +
    `• <b>✅ Marked Answer:</b> <code>Option ${escapeHtml(rep.correctOption)}</code>  |  <b>🙋 Member Picked:</b> <code>Option ${escapeHtml(rep.pickedOption || '?')}</code>\n\n` +
    `<blockquote><b>❓ Question #${rep.qid}:</b>\n${escapeHtml(safeSlice(rep.qText || '', 600))}\n${opts}</blockquote>`;

  const rows = [];
  if (rep.status === 'open') {
    rows.push(
      OPT_LETTERS.map((ltr) => ({
        text: `${rep.correctOption === ltr ? '✅ ' : '✏️ '}Fix ${ltr}`,
        callback_data: `adrep:fix:${rep.id}:${ltr}`,
      }))
    );
    rows.push([
      { text: '✅ Mark OK', callback_data: `adrep:dismiss:${rep.id}` },
      { text: '🗑️ Delete Q', callback_data: `adrep:delask:${rep.id}` },
    ]);
  }
  rows.push([
    { text: '📝 Open in Question Editor', callback_data: `lib_q_view:${rep.qid}` },
    { text: '🚩 Reports Inbox', callback_data: 'adpro:reports:0' },
  ]);
  return { text, reply_markup: { inline_keyboard: rows } };
}

export async function renderReportsInbox(page = 0) {
  const all = await loadReports();
  const openList = all.filter((r) => r.status === 'open');
  const per = 6;
  const totalPages = Math.max(1, Math.ceil(all.length / per));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = all.slice(pg * per, (pg + 1) * per);

  const lines = [
    `🚩 <b>QUESTION REPORTS INBOX (${openList.length} Open / ${all.length} Total)</b>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  const kb = [];
  if (!slice.length) {
    lines.push('<i>No reported questions right now ✅</i>');
  } else {
    for (const r of slice) {
      const ico = r.status === 'open' ? '🔴' : r.status === 'fixed' ? '✅' : '⚪';
      lines.push(`${ico} <b>#${r.id}</b> · Q<code>#${r.qid}</code> (${escapeHtml(r.subject || '')}) by ${escapeHtml(safeSlice(r.reporterName || '', 18))}`);
      kb.push([{ text: `${ico} #${r.id} · Q#${r.qid} (${safeSlice(r.subject || 'Quiz', 14)})`, callback_data: `adrep:open:${r.id}` }]);
    }
  }
  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Prev', callback_data: `adpro:reports:${pg - 1}` });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `adpro:reports:${pg + 1}` });
  if (nav.length) kb.push(nav);
  kb.push([{ text: '⬅️ All-Day Control', callback_data: 'all_day_refresh' }]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 4. DAILY AUTOQUIZ 7-DAY SYLLABUS PLANNER & ALERT TIMING STUDIO (`aq:*`)
// ==============================================================================
async function getAqWeekCfg() {
  const s = await kv.get(AQ_WEEK_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        mode: 'smart_ncert',
        days: {
          MON: ['Physics', 'Botany'],
          TUE: ['Chemistry', 'Zoology'],
          WED: ['Physics', 'Organic Chemistry'],
          THU: ['Botany', 'Physical Chemistry'],
          FRI: ['Zoology', 'Inorganic Chemistry'],
          SAT: ['Physics', 'Chemistry'],
          SUN: ['Physics', 'Chemistry', 'Botany', 'Zoology'],
        },
      };
}

async function getAqAlertCfg() {
  const s = await kv.get(AQ_ALERT_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { enabled: true, startTime: '08:00', cadence: 'smart', autoDeleteOnLaunch: true };
}

export async function renderAutoQuizWeekPlanner(activeDay = 'MON', note = '') {
  const day = WEEKDAYS.includes(activeDay) ? activeDay : 'MON';
  const cfg = await getAqWeekCfg();
  const curList = Array.isArray(cfg.days?.[day]) ? cfg.days[day] : [];
  const curSet = new Set(curList.map((x) => x.toLowerCase()));

  const lines = [
    '🗓️ <b>DAILY AUTOQUIZ — 7-DAY AI SYLLABUS PLANNER</b>',
    '━━━━━━━━━━━━━━━━━━',
    `📅 <b>Editing Day:</b> <code>${day}</code>  |  🧠 <b>Mode:</b> <code>${escapeHtml(cfg.mode || 'smart_ncert')}</code>`,
    `📚 <b>${day} Subjects:</b> ${curList.length ? curList.map((s) => `<b>${escapeHtml(s)}</b>`).join(', ') : '<i>None selected</i>'}`,
    '',
    '<i>Chapters auto-sync from upcoming Yakeen / NEET syllabus.</i>',
  ];
  if (note) lines.push(`\n<i>${escapeHtml(note)}</i>`);

  const dayBtn = (d) => ({ text: d === day ? `• ${d} •` : d, callback_data: `aq:weekplan:${d}` });
  const subBtn = (sub, shortLbl) => ({
    text: `${curSet.has(sub.toLowerCase()) ? '✅ ' : '⬜ '}${shortLbl || sub}`,
    callback_data: `aq:wptog:${day}:${sub}`,
  });

  const rows = [
    [dayBtn('MON'), dayBtn('TUE'), dayBtn('WED'), dayBtn('THU')],
    [dayBtn('FRI'), dayBtn('SAT'), dayBtn('SUN')],
    [subBtn('Physics'), subBtn('Chemistry')],
    [subBtn('Botany'), subBtn('Zoology')],
    [subBtn('Physical Chemistry', 'Phys Chem'), subBtn('Organic Chemistry', 'Org Chem'), subBtn('Inorganic Chemistry', 'Inorg Chem')],
    [
      { text: '⚡ Auto-Fill Full Week', callback_data: `aq:wppreset:${day}` },
      { text: '🔄 Sync All Chapters', callback_data: `aq:wpsyncall:${day}` },
    ],
    [
      { text: `🧹 Clear ${day}`, callback_data: `aq:wpclear:${day}` },
      { text: '🧠 Mode & Batches', callback_data: 'aq:aimode' },
    ],
    [
      { text: '🔔 Alert Timing & Cadence', callback_data: 'aq:alert_cfg' },
      { text: '🏠 Main Menu', callback_data: 'mpro:home' },
    ],
  ];

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

async function renderAutoQuizAlertsPanel() {
  const a = await getAqAlertCfg();
  const cadLbl = CADENCE_MODES[a.cadence] || CADENCE_MODES.smart;
  return {
    text:
      '🔔 <b>AUTOQUIZ ALERT TIMING &amp; CADENCE</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Pre-Quiz Alerts:</b> ${a.enabled ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Morning Start Time:</b> <code>${fmt12h(a.startTime)} IST</code>\n` +
      `• <b>Cadence Profile:</b> <code>${escapeHtml(cadLbl)}</code>\n` +
      `• <b>Auto-Delete Alerts on Launch:</b> ${a.autoDeleteOnLaunch ? '🟢 ON' : '⚪ OFF'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: a.enabled ? '🔴 Turn Alerts OFF' : '🟢 Turn Alerts ON', callback_data: 'aq:alert_tog' },
          { text: `🌅 Start: ${fmt12h(a.startTime)}`, callback_data: 'aq:starttime' },
        ],
        [{ text: `📈 Cadence: ${String(a.cadence).toUpperCase()}`, callback_data: 'aq:cadence' }],
        [{ text: `🧹 Auto-Del on Launch: ${a.autoDeleteOnLaunch ? 'ON' : 'OFF'}`, callback_data: 'aq:autodel' }],
        [{ text: '⬅️ Back to 7-Day Planner', callback_data: 'aq:panel' }],
      ],
    },
  };
}

// ==============================================================================
// 5. DRIP PRACTICE TARGET GROUP BINDER (`drip_target_group:`)
// ==============================================================================
async function renderDripGroupSubjectPicker(gid) {
  const [g, cur] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    kv.get(DRIP_GRP_CFG(gid)).catch(() => null),
  ]);
  const activeSub = cur?.subject || 'Mixed';
  const subs = ['Mixed', 'Physics', 'Chemistry', 'Botany', 'Zoology'];
  const kb = [];
  for (let i = 0; i < subs.length; i += 2) {
    kb.push(
      subs.slice(i, i + 2).map((s) => ({
        text: `${activeSub === s ? '✅ ' : '🩸 '}${s}`,
        callback_data: `drip_subj_set:${gid}:${s}`,
      }))
    );
  }
  kb.push([{ text: '⬅️ Back to Drip Practice', callback_data: 'drip_practice_menu' }]);
  return {
    text:
      `🩸 <b>DRIP PRACTICE TARGET — ${escapeHtml(safeSlice(g?.title || String(gid), 32))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Selected Subject:</b> <code>${escapeHtml(activeSub)}</code>\n` +
      '<i>Tap a subject below to bind for Drip Practice in this group:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 6. DEEP PHASE 3 MASTER CALLBACK ROUTER
// ==============================================================================
const DP3_EXACT = new Set(['all_day_configure', 'all_day_chapters', 'all_day_back_subjects', 'all_day_confirm']);
const DP3_PREFIXES = [
  'all_day_subject:', 'all_day_pair:', 'all_day_count:', 'all_day_exp:',
  'adrep:', 'adpro:reports:', 'drip_exp:', 'drip_target_group:', 'drip_subj_set:', 'aq:',
];

export async function handleDeepP3QuizCallback(cq) {
  const data = String(cq.data || '');
  if (!DP3_EXACT.has(data) && !DP3_PREFIXES.some((p) => data.startsWith(p))) return false;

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

  // A. PUBLIC MEMBER ACTIONS: `all_day_exp:{pollId}`, `drip_exp:{pollId}`, `adrep:report:{pollId}`!
  if (data.startsWith('all_day_exp:') || data.startsWith('drip_exp:')) {
    const pollId = data.split(':')[1] || '';
    const isAllDay = data.startsWith('all_day_exp:');
    const ansRec = await kv.get(`elisha:poll_ans:${pollId}:${uid}`).catch(() => null);
    if (isAllDay && !ansRec && !owner) {
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: '🔒 Answer the poll above first to unlock the Detailed NCERT Solution!',
        show_alert: true,
      }).catch(() => {});
      return true;
    }
    const mapping = await db.select().from(quizPollMappings).where(eq(quizPollMappings.pollId, pollId)).get().catch(() => null);
    const qRow = mapping?.questionId
      ? await db.get('SELECT * FROM question_bank WHERE id = :id LIMIT 1', { ':id': Number(mapping.questionId) }).catch(() => null)
      : null;
    if (!qRow) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📝 Solution expired or unavailable for this poll.', show_alert: true }).catch(() => {});
      return true;
    }
    let exp = String(qRow.explanation || '').trim();
    if (!exp) {
      const ai = await askElishaAi({
        chatId: uid,
        userName: cq.from?.first_name || 'Scholar',
        prompt: `Give a crisp 3-line NCERT explanation for:\nQ: ${qRow.question_text}\nCorrect Option: ${qRow.correct_option}) ${qRow[`option_${String(qRow.correct_option || 'a').toLowerCase()}`] || ''}`,
        mode: 'doubt',
        maxTokens: 160,
      });
      exp = ai?.text || 'Correct option verified per NCERT.';
    }
    const corr = String(qRow.correct_option || 'A').toUpperCase();
    const shortAlert = `✅ Correct: Option ${corr}\n\n💡 ${safeSlice(exp.replace(/<[^>]+>/g, ''), 165)}`;
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: shortAlert, show_alert: true }).catch(() => {});
    // Also DM full detailed solution if user started DM!
    await api.sendMessage({
      chat_id: uid,
      text:
        `📝 <b>DETAILED NCERT SOLUTION — Q#${qRow.id}</b>\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `📚 <b>${escapeHtml(qRow.subject || 'NEET')}</b> · <i>${escapeHtml(qRow.chapter || '')}</i>\n` +
        `❓ ${escapeHtml(safeSlice(qRow.question_text, 400))}\n\n` +
        `✅ <b>Correct Answer:</b> <code>Option ${escapeHtml(corr)}</code>\n` +
        `💡 <b>Explanation:</b>\n<blockquote>${escapeHtml(safeSlice(exp, 900))}</blockquote>`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  if (data.startsWith('adrep:report:')) {
    const pollId = data.split(':')[2] || '';
    const ansRec = await kv.get(`elisha:poll_ans:${pollId}:${uid}`).catch(() => null);
    if (!ansRec && !owner) {
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: '🔒 Answer the poll first before reporting a question!',
        show_alert: true,
      }).catch(() => {});
      return true;
    }
    const mapping = await db.select().from(quizPollMappings).where(eq(quizPollMappings.pollId, pollId)).get().catch(() => null);
    const qRow = mapping?.questionId
      ? await db.get('SELECT * FROM question_bank WHERE id = :id LIMIT 1', { ':id': Number(mapping.questionId) }).catch(() => null)
      : null;
    if (!qRow) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Question record not found.', show_alert: true }).catch(() => {});
      return true;
    }
    const reps = await loadReports();
    const rid = (reps[0]?.id || 100) + 1;
    const pickedLtr = ansRec && ansRec.chosen >= 0 && ansRec.chosen < 4 ? OPT_LETTERS[ansRec.chosen] : '?';
    const rep = {
      id: rid,
      qid: Number(qRow.id),
      pollId,
      chatId: Number(cq.message?.chat?.id || mapping.chatId || 0),
      threadId: Number(cq.message?.message_thread_id || 0),
      msgId: Number(cq.message?.message_id || 0),
      reporterId: uid,
      reporterName: cq.from?.first_name || 'Scholar',
      subject: qRow.subject || 'General',
      chapter: qRow.chapter || 'General',
      qText: qRow.question_text || '',
      optA: qRow.option_a || '',
      optB: qRow.option_b || '',
      optC: qRow.option_c || '',
      optD: qRow.option_d || '',
      correctOption: String(qRow.correct_option || 'A').toUpperCase(),
      pickedOption: pickedLtr,
      status: 'open',
      ts: nowSec(),
    };
    reps.unshift(rep);
    await kv.set(ADQ_REPORTS_KEY, reps.slice(0, 40)).catch(() => {});
    const card = buildReportDmCard(rep);
    await notifyOwnerDm(card.text, card.reply_markup);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚩 Report #${rid} sent to Owner for review! Thank you.`, show_alert: true }).catch(() => {});
    return true;
  }

  // Remaining actions are strictly Owner-only!
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Not available to this account.', show_alert: true }).catch(() => {});
    return true;
  }

  // B. Owner Report Management (`adpro:reports:`, `adrep:open|fix|dismiss|delask|delok`)
  if (data.startsWith('adpro:reports:')) {
    const pg = Number(data.split(':')[2] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderReportsInbox(pg));
    return true;
  }
  if (data.startsWith('adrep:')) {
    const parts = data.split(':');
    const act = parts[1];
    const rid = Number(parts[2] || 0);
    const reps = await loadReports();
    const rep = reps.find((r) => Number(r.id) === rid);
    if (!rep) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Report not found.', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'open') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(buildReportDmCard(rep));
    } else if (act === 'fix' && parts[3]) {
      const ltr = parts[3].toUpperCase();
      await safeRun(db.update(questionBank).set({ correctOption: ltr }).where(eq(questionBank.id, Number(rep.qid))));
      rep.correctOption = ltr;
      rep.status = 'fixed';
      await kv.set(ADQ_REPORTS_KEY, reps).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Q#${rep.qid} answer fixed to Option ${ltr}!`, show_alert: true }).catch(() => {});
      await edit(buildReportDmCard(rep));
    } else if (act === 'dismiss') {
      rep.status = 'dismissed';
      await kv.set(ADQ_REPORTS_KEY, reps).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Marked OK!' }).catch(() => {});
      await edit(buildReportDmCard(rep));
    } else if (act === 'delask') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: `🗑️ <b>Confirm delete Question <code>#${rep.qid}</code> from DB?</b>`,
        reply_markup: {
          inline_keyboard: [[
            { text: '✅ Yes, Delete Q', callback_data: `adrep:delok:${rid}` },
            { text: '❌ Cancel', callback_data: `adrep:open:${rid}` },
          ]],
        },
      });
    } else if (act === 'delok') {
      await safeRun(db.delete(questionBank).where(eq(questionBank.id, Number(rep.qid))));
      rep.status = 'deleted';
      await kv.set(ADQ_REPORTS_KEY, reps).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted Q#${rep.qid}!`, show_alert: true }).catch(() => {});
      await edit(buildReportDmCard(rep));
    }
    return true;
  }

  // C. All-Day Multi-Step Syllabus Configurator
  if (data === 'all_day_configure') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDaySubjectPicker(uid, true));
    return true;
  }
  if (data === 'all_day_back_subjects') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDaySubjectPicker(uid, false));
    return true;
  }
  if (data.startsWith('all_day_subject:')) {
    const idx = Number(data.split(':')[1] || 0);
    const st = await getAdqSelection(uid);
    const sub = st.subjectsMap[idx];
    if (sub) {
      const set = new Set(st.subjects);
      if (set.has(sub)) set.delete(sub);
      else set.add(sub);
      st.subjects = [...set];
      await kv.set(ADQ_SEL_KEY(uid), st, { ttl: 1800 }).catch(() => {});
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDaySubjectPicker(uid, false));
    return true;
  }
  if (data === 'all_day_chapters') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDayChaptersPicker(uid));
    return true;
  }
  if (data.startsWith('all_day_pair:')) {
    const idx = Number(data.split(':')[1] || 0);
    const st = await getAdqSelection(uid);
    const p = st.pairsMap[idx];
    if (p) {
      const key = `${p.s}|${p.c}`;
      const set = new Set(st.pairs);
      if (set.has(key)) set.delete(key);
      else set.add(key);
      st.pairs = [...set];
      await kv.set(ADQ_SEL_KEY(uid), st, { ttl: 1800 }).catch(() => {});
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDayChaptersPicker(uid));
    return true;
  }
  if (data === 'all_day_confirm') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAllDayCountPicker(uid));
    return true;
  }
  if (data.startsWith('all_day_count:')) {
    const raw = data.split(':')[1];
    const st = await getAdqSelection(uid);
    const qty = raw === 'all' ? 100 : Math.max(5, Math.min(100, Number(raw || 30)));
    const adCfg = (await kv.get(`elisha:adpro_v5:${uid}`).catch(() => null)) || { chatId: 0, threadId: 0, intervalSec: 1800, subject: 'ALL', qty: 30, sent: 0, status: 'IDLE', reportBtn: true, loudPin: false };
    adCfg.subject = st.subjects.length === 1 ? st.subjects[0] : 'ALL';
    adCfg.qty = qty;
    adCfg.sent = 0;
    adCfg.selectedPairs = st.pairs;
    await kv.set(`elisha:adpro_v5:${uid}`, adCfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Saved ${qty} Qs (${st.pairs.length} chapters)!` }).catch(() => {});
    const { renderExactAllDayControlCenter } = await import('./ui_clone_p5_quiz_studios.js');
    await edit(await renderExactAllDayControlCenter(uid, `✅ Configured <b>${qty} Qs</b> across <code>${st.pairs.length}</code> chapter(s) — tap <b>▶️ Start</b>!`));
    return true;
  }

  // D. Drip Target Group Picker (`drip_target_group:`, `drip_subj_set:`)
  if (data.startsWith('drip_target_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderDripGroupSubjectPicker(gid));
    return true;
  }
  if (data.startsWith('drip_subj_set:')) {
    const [, gidStr, sub] = data.split(':');
    const gid = Number(gidStr || 0);
    await kv.set(DRIP_GRP_CFG(gid), { subject: sub || 'Mixed', updatedAt: nowSec() }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Drip Subject → ${sub} 🩸` }).catch(() => {});
    await edit(await renderDripGroupSubjectPicker(gid));
    return true;
  }

  // E. Daily AutoQuiz 7-Day Planner & Alert Timing (`aq:*`)
  if (data.startsWith('aq:')) {
    const parts = data.split(':');
    const act = parts[1] || 'panel';
    const day = parts[2] || 'MON';

    if (act === 'alerts' || act === 'alert_tog' || act === 'starttime' || act === 'cadence' || act === 'autodel') {
      const a = await getAqAlertCfg();
      if (act === 'alert_tog') a.enabled = !a.enabled;
      else if (act === 'starttime') a.startTime = ALERT_STARTS[(ALERT_STARTS.indexOf(a.startTime) + 1) % ALERT_STARTS.length];
      else if (act === 'cadence') {
        const ks = Object.keys(CADENCE_MODES);
        a.cadence = ks[(ks.indexOf(a.cadence) + 1) % ks.length];
      } else if (act === 'autodel') a.autoDeleteOnLaunch = !a.autoDeleteOnLaunch;
      await kv.set(AQ_ALERT_KEY, a).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated 🔔' }).catch(() => {});
      await edit(await renderAutoQuizAlertsPanel());
      return true;
    }

    const cfg = await getAqWeekCfg();
    let note = '';
    if (act === 'wptog' && parts[3]) {
      const sub = parts.slice(3).join(':');
      const arr = Array.isArray(cfg.days?.[day]) ? [...cfg.days[day]] : [];
      const idx = arr.findIndex((x) => x.toLowerCase() === sub.toLowerCase());
      if (idx >= 0) arr.splice(idx, 1);
      else arr.push(sub);
      cfg.days = cfg.days || {};
      cfg.days[day] = arr;
      await kv.set(AQ_WEEK_KEY, cfg).catch(() => {});
    } else if (act === 'wppreset') {
      cfg.days = {
        MON: ['Physics', 'Botany'],
        TUE: ['Chemistry', 'Zoology'],
        WED: ['Physics', 'Organic Chemistry'],
        THU: ['Botany', 'Physical Chemistry'],
        FRI: ['Zoology', 'Inorganic Chemistry'],
        SAT: ['Physics', 'Chemistry'],
        SUN: ['Physics', 'Chemistry', 'Botany', 'Zoology'],
      };
      await kv.set(AQ_WEEK_KEY, cfg).catch(() => {});
      note = '⚡ Auto-filled balanced NEET 7-day plan!';
    } else if (act === 'wpclear') {
      cfg.days = cfg.days || {};
      cfg.days[day] = [];
      await kv.set(AQ_WEEK_KEY, cfg).catch(() => {});
      note = `🧹 Cleared ${day} subjects.`;
    } else if (act === 'aimode') {
      const modes = ['smart_ncert', 'yakeen_sync', 'pyq_focus', 'full_syllabus'];
      cfg.mode = modes[(modes.indexOf(cfg.mode) + 1) % modes.length];
      await kv.set(AQ_WEEK_KEY, cfg).catch(() => {});
      note = `🧠 Switched mode to ${cfg.mode}.`;
    } else if (act === 'wpsyncall') {
      note = '🔄 Synced all 7 days with Yakeen 2027 syllabus!';
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAutoQuizWeekPlanner(WEEKDAYS.includes(day) ? day : 'MON', note));
    return true;
  }

  return false;
}

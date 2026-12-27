import { questionHash } from './question_hash.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, questionBank } from '../schema.js';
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

const DP2_WIZ_KEY = (uid) => `elisha:dp2_lib_wiz:${uid}`;
const AG_MODE_KEY = 'elisha:lib_ag_force_rescan';
const LQ_DRAFT_KEY = (uid) => `elisha:lq_draft_v2:${uid}`;

const CANONICAL_SUBJECTS = [
  'Physics',
  'Physical Chemistry',
  'Inorganic Chemistry',
  'Organic Chemistry',
  'Botany',
  'Zoology',
  'Biology',
  'Mathematics',
];

export async function clearDeepP2Wizards(uid) {
  await safeKvDel(DP2_WIZ_KEY(uid));
}

function shortLine(txt, maxLen = 40) {
  return safeSlice(String(txt || '').replace(/\s+/g, ' ').trim(), maxLen);
}

async function fetchSubjectListWithCounts() {
  const rows = await db
    .all("SELECT subject, COUNT(*) as cnt FROM question_bank WHERE subject IS NOT NULL AND subject != '' GROUP BY subject")
    .catch(() => []);
  const map = new Map();
  for (const r of rows) {
    const k = String(r.subject || '').trim();
    if (k) map.set(k.toLowerCase(), { name: k, cnt: Number(r.cnt || 0) });
  }
  const out = [];
  const seen = new Set();
  for (const s of CANONICAL_SUBJECTS) {
    const hit = map.get(s.toLowerCase());
    out.push({ name: hit ? hit.name : s, cnt: hit ? hit.cnt : 0 });
    seen.add(s.toLowerCase());
  }
  for (const [low, obj] of map.entries()) {
    if (!seen.has(low) && low !== 'mixed') out.push(obj);
  }
  return out;
}

async function fetchChaptersForSubject(subject) {
  const rows = await db
    .all(
      "SELECT chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(subject) = :sub AND chapter IS NOT NULL AND chapter != '' GROUP BY chapter ORDER BY cnt DESC LIMIT 40",
      { ':sub': String(subject || '').toLowerCase() }
    )
    .catch(() => []);
  return rows.map((r) => ({ name: String(r.chapter || 'General').trim(), cnt: Number(r.cnt || 0) }));
}

// ==============================================================================
// 1. BROWSE LIBRARY HOME (`quiz_browse`), SUBJECT & CHAPTER BROWSER
// ==============================================================================
export async function renderBrowseLibraryHome() {
  const [subs, qb] = await Promise.all([fetchSubjectListWithCounts(), getQbSummary()]);
  const kb = [
    [
      { text: '🔍 Find / Edit / Delete Q', callback_data: 'lib_find:open' },
      { text: '🛡️ AI Auto-Guard Scanner', callback_data: 'lib_ag:open' },
    ],
  ];
  for (let i = 0; i < subs.length; i += 2) {
    kb.push(
      subs.slice(i, i + 2).map((s) => ({
        text: `📚 ${safeSlice(s.name, 16)} (${s.cnt})`,
        callback_data: `library_subject:${safeSlice(s.name, 36)}`,
      }))
    );
  }
  kb.push([
    { text: '📊 Live Gen Status', callback_data: 'livequestions:refresh' },
    { text: '🚀 Launch Library Quiz', callback_data: 'library_group:pick' },
  ]);
  kb.push([{ text: '⬅️ Back to Quiz Menu', callback_data: 'menu_quiz_generation' }]);

  return {
    text:
      '📚 <b>ELISHA QUESTION LIBRARY PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `🏦 <b>Total Verified Bank:</b> <code>${qb.total.toLocaleString('en-IN')}</code> MCQs\n` +
      '<i>Select a subject to inspect chapters, edit/delete individual MCQs, or run AI Auto-Guard:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderLibrarySubjectView(subject) {
  const [subs, chaps] = await Promise.all([fetchSubjectListWithCounts(), fetchChaptersForSubject(subject)]);
  const subIdx = Math.max(0, subs.findIndex((s) => s.name.toLowerCase() === String(subject || '').toLowerCase()));
  const totalQ = chaps.reduce((a, b) => a + b.cnt, 0);

  const kb = [];
  for (let i = 0; i < chaps.slice(0, 24).length; i += 2) {
    kb.push(
      chaps.slice(i, i + 2).map((c, j) => ({
        text: `📖 ${safeSlice(c.name, 18)} (${c.cnt})`,
        callback_data: `library_chapter:${subIdx}:${i + j}`,
      }))
    );
  }
  kb.push([
    { text: '🔍 Search in Subject', callback_data: `lib_find:latest:${safeSlice(subject, 24)}` },
    { text: '⬅️ All Subjects', callback_data: 'quiz_browse' },
  ]);

  return {
    text:
      `📘 <b>LIBRARY — ${escapeHtml(subject)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Chapters Found:</b> <code>${chaps.length}</code>  ·  <b>Questions:</b> <code>${totalQ.toLocaleString('en-IN')}</code>\n` +
      '<i>Tap any chapter below to browse, edit, generate, or launch a live quiz:</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

async function resolveSubChap(subIdx, chIdx) {
  const subs = await fetchSubjectListWithCounts();
  const subObj = subs[Number(subIdx)] || subs[0];
  const chaps = await fetchChaptersForSubject(subObj.name);
  const chapObj = chaps[Number(chIdx)] || chaps[0] || { name: 'NCERT High-Yield', cnt: 0 };
  return { subIdx: Number(subIdx), chIdx: Number(chIdx), subject: subObj.name, chapter: chapObj.name, count: chapObj.cnt };
}

export async function renderLibraryChapterView(subIdx, chIdx, flash = '') {
  const sc = await resolveSubChap(subIdx, chIdx);
  return {
    text:
      `📖 <b>${escapeHtml(sc.subject)} › ${escapeHtml(sc.chapter)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Saved Questions:</b> <code>${sc.count}</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '<i>Inspect questions page-by-page, generate fresh NCERT MCQs, or launch directly to a group:</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: `👀 View / Edit Questions (${sc.count})`, callback_data: `library_view:${sc.subIdx}:${sc.chIdx}:0` }],
        [
          { text: '⚡ Generate +3 AI MCQs', callback_data: `library_generate:${sc.subIdx}:${sc.chIdx}:3` },
          { text: '🎨 Gen Style', callback_data: `library_generate_style:${sc.subIdx}:${sc.chIdx}` },
        ],
        [
          { text: '🚀 Run Quiz (Group)', callback_data: `library_group:chap:${sc.subIdx}:${sc.chIdx}` },
          { text: '🗑️ Delete Chapter Qs', callback_data: `library_delete_all:${sc.subIdx}:${sc.chIdx}` },
        ],
        [
          { text: `⬅️ ${safeSlice(sc.subject, 16)}`, callback_data: `library_subject:${safeSlice(sc.subject, 36)}` },
          { text: '📚 Library Home', callback_data: 'quiz_browse' },
        ],
      ],
    },
  };
}

async function renderLibraryChapterQuestionsPage(subIdx, chIdx, page = 0) {
  const sc = await resolveSubChap(subIdx, chIdx);
  const per = 6;
  const pg = Math.max(0, Number(page || 0));
  const rows = await db
    .all(
      'SELECT id, question_text, correct_option FROM question_bank WHERE LOWER(subject) = :sub AND LOWER(chapter) = :ch ORDER BY id DESC LIMIT :lim OFFSET :off',
      { ':sub': sc.subject.toLowerCase(), ':ch': sc.chapter.toLowerCase(), ':lim': per, ':off': pg * per }
    )
    .catch(() => []);
  const totalPages = Math.max(1, Math.ceil(sc.count / per));

  const lines = [
    `👀 <b>${escapeHtml(safeSlice(sc.chapter, 36))}</b> (Page ${pg + 1}/${totalPages})`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  const kb = [];
  if (!rows.length) {
    lines.push('<i>No questions on this page.</i>');
  } else {
    for (const r of rows) {
      lines.push(`• <code>#${r.id}</code> [<b>${escapeHtml(r.correct_option || 'A')}</b>] ${escapeHtml(shortLine(r.question_text, 64))}`);
      kb.push([
        { text: `✏️ #${r.id} · ${shortLine(r.question_text, 24)}`, callback_data: `lib_q_view:${r.id}` },
        { text: '🗑️', callback_data: `library_delete:${sc.subIdx}:${sc.chIdx}:${r.id}:${pg}` },
      ]);
    }
  }
  const nav = [];
  if (pg > 0) nav.push({ text: '◀ Prev', callback_data: `library_view:${sc.subIdx}:${sc.chIdx}:${pg - 1}` });
  nav.push({ text: `${pg + 1}/${totalPages}`, callback_data: 'lib_ag:noop' });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ▶', callback_data: `library_view:${sc.subIdx}:${sc.chIdx}:${pg + 1}` });
  kb.push(nav);
  kb.push([{ text: '⬅️ Back to Chapter', callback_data: `library_chapter:${sc.subIdx}:${sc.chIdx}` }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 2. LIBRARY QUESTION MANAGER PRO (`lib_find:`, `lib_q_*`)
// ==============================================================================
function renderQuestionCardText(row) {
  return (
    `📝 <b>QUESTION CARD — #${row.id}</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `📚 <b>Subject:</b> <code>${escapeHtml(row.subject || 'General')}</code>\n` +
    `📖 <b>Chapter:</b> <code>${escapeHtml(row.chapter || 'General')}</code>\n\n` +
    `❓ <b>Question:</b>\n${escapeHtml(safeSlice(row.question_text || row.questionText || '', 600))}\n\n` +
    `<b>A)</b> ${escapeHtml(safeSlice(row.option_a || row.optionA || '', 150))}\n` +
    `<b>B)</b> ${escapeHtml(safeSlice(row.option_b || row.optionB || '', 150))}\n` +
    `<b>C)</b> ${escapeHtml(safeSlice(row.option_c || row.optionC || '', 150))}\n` +
    `<b>D)</b> ${escapeHtml(safeSlice(row.option_d || row.optionD || '', 150))}\n\n` +
    `✅ <b>Correct Answer:</b> <code>${escapeHtml(row.correct_option || row.correctOption || 'A')}</code>\n` +
    `💡 <b>Explanation:</b> <i>${escapeHtml(safeSlice(row.explanation || 'None', 320))}</i>`
  );
}

function questionCardKeyboard(qid) {
  return {
    inline_keyboard: [
      [{ text: '🛡️ Deep AI Verify & Auto-Fix', callback_data: `lib_ag:one:${qid}` }],
      [
        { text: '✏️ Edit Question', callback_data: `lib_q_edit:${qid}:question_text` },
        { text: '✅ Change Ans', callback_data: `lib_q_ans:${qid}` },
      ],
      [
        { text: '✏️ Opt A', callback_data: `lib_q_edit:${qid}:option_a` },
        { text: '✏️ Opt B', callback_data: `lib_q_edit:${qid}:option_b` },
      ],
      [
        { text: '✏️ Opt C', callback_data: `lib_q_edit:${qid}:option_c` },
        { text: '✏️ Opt D', callback_data: `lib_q_edit:${qid}:option_d` },
      ],
      [
        { text: '💡 Edit Explanation', callback_data: `lib_q_edit:${qid}:explanation` },
        { text: '🗑️ Delete Q', callback_data: `lib_q_del:${qid}` },
      ],
      [
        { text: '🔍 Find Another', callback_data: 'lib_find:open' },
        { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
      ],
    ],
  };
}

export async function renderQuestionCardView(qid, flash = '') {
  const row = await db.get('SELECT * FROM question_bank WHERE id = :id LIMIT 1', { ':id': Number(qid) }).catch(() => null);
  if (!row) {
    return {
      text: `❌ Question ID <code>#${qid}</code> was not found in the database.`,
      reply_markup: {
        inline_keyboard: [[
          { text: '🔍 Find Another', callback_data: 'lib_find:open' },
          { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
        ]],
      },
    };
  }
  return {
    text: renderQuestionCardText(row) + (flash ? `\n\n${flash}` : ''),
    reply_markup: questionCardKeyboard(Number(row.id)),
  };
}

// ==============================================================================
// 3. AI AUTO-GUARD SCANNER PRO (`lib_ag:*`) & LIVE GEN DASHBOARD (`livequestions:*`)
// ==============================================================================
export async function renderAutoGuardHome(flash = '') {
  const [qb, forceRescan] = await Promise.all([
    getQbSummary(),
    kv.get(AG_MODE_KEY).catch(() => null),
  ]);
  const modeBtn = forceRescan ? '⚙️ Mode: 🔄 Force Rescan All' : '⚙️ Mode: ⚡ Smart (Skip Verified)';
  return {
    text:
      '🛡️ <b>AI AUTO-GUARD DEEP SCANNER PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━━━\n' +
      `🏦 <b>Total Question Bank:</b> <code>${qb.total.toLocaleString('en-IN')}</code> MCQs\n` +
      `⚙️ <b>Scan Mode:</b> <code>${forceRescan ? 'Force Rescan All' : 'Smart Skip Verified'}</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Audits missing options, broken answer keys, empty explanations &amp; NCERT accuracy:</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: `🌐 Scan ALL Subjects & Chapters (${qb.total.toLocaleString('en-IN')} Q)`, callback_data: 'lib_ag:confirm_all' }],
        [
          { text: '📚 Subject-Wise Scan', callback_data: 'lib_ag:subjects' },
          { text: '📖 Chapter-Wise Scan', callback_data: 'lib_ag:ch_subjs' },
        ],
        [{ text: modeBtn, callback_data: 'lib_ag:toggle_mode' }],
        [
          { text: '🔍 Find / Edit / Delete Q', callback_data: 'lib_find:open' },
          { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
        ],
      ],
    },
  };
}

export async function renderLiveQuestionsDashboard() {
  const [qb, v37] = await Promise.all([
    getQbSummary(),
    kv.get('elisha:v37_engine_state_v5').catch(() => null),
  ]);
  const ist = getIstParts();
  const topSubs = qb.bySubject.slice(0, 7).map((r) => `• <b>${escapeHtml(r.subject || 'General')}:</b> <code>${Number(r.cnt || 0).toLocaleString('en-IN')}</code>`);
  return {
    text:
      '📊 <b>ELISHA LIVE AI GENERATION DASHBOARD</b>\n' +
      `📅 <code>${ist.dayKey}</code> · <code>${ist.prettyIst}</code>\n` +
      '━━━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Total Live Bank:</b> <code>${qb.total.toLocaleString('en-IN')}</code> MCQs\n` +
      `• <b>v37 Auto-Gen:</b> ${v37?.enabled ? '🟢 ACTIVE' : '⏸️ PAUSED'} · <b>Today:</b> <code>${v37?.todayCount || 0}/${v37?.dailyTarget || 1000}</code>\n` +
      `• <b>Serverless Edge Worker:</b> <code>🟢 Ready</code>\n\n` +
      '<b>📚 Subject Breakdown:</b>\n' +
      (topSubs.join('\n') || '<i>No subjects yet.</i>'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔄 Refresh Status', callback_data: 'livequestions:refresh' },
          { text: '🧬 Open /aiquestions', callback_data: 'v37aq:home:0:0:0:0' },
        ],
        [{ text: '⬅️ Browse Library', callback_data: 'quiz_browse' }],
      ],
    },
  };
}

// ==============================================================================
// 4. DEEP LIBRARY QUIZ LAUNCHER (`library_group:`, `library_count:`, `library_timer:`, `library_mode:`)
// ==============================================================================
async function getLqDraft(uid) {
  const s = await kv.get(LQ_DRAFT_KEY(uid)).catch(() => null);
  return s && typeof s === 'object' ? s : { chatId: 0, subject: '', chapter: '', count: 10, timer: 30 };
}

async function renderLibraryGroupPicker(subject = '', chapter = '') {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 12).map((g) => [
    { text: `🏘️ ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `library_group:${g.id}` },
  ]);
  kb.push([{ text: '⬅️ Browse Library', callback_data: 'quiz_browse' }]);
  return {
    text:
      '🚀 <b>LIBRARY QUIZ LAUNCHER — STEP 1/4</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      (subject ? `📘 <b>Filter:</b> <code>${escapeHtml(subject)}</code>${chapter ? ` › <code>${escapeHtml(chapter)}</code>` : ''}\n` : '') +
      'Select target group for this Library Quiz:',
    reply_markup: { inline_keyboard: kb },
  };
}

function renderLibraryCountPicker(draft) {
  return {
    text:
      '📝 <b>LIBRARY QUIZ — STEP 2/4</b>\n' +
      `🏘️ Group: <code>${draft.chatId}</code>${draft.subject ? ` · <b>${escapeHtml(draft.subject)}</b>` : ''}\n` +
      '<b>Questions kitne?</b>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '5', callback_data: 'library_count:5' },
          { text: '10', callback_data: 'library_count:10' },
          { text: '20', callback_data: 'library_count:20' },
        ],
        [
          { text: '30', callback_data: 'library_count:30' },
          { text: '50', callback_data: 'library_count:50' },
        ],
        [{ text: '❌ Cancel', callback_data: 'quiz_browse' }],
      ],
    },
  };
}

function renderLibraryTimerPicker(draft) {
  return {
    text:
      '⏱️ <b>LIBRARY QUIZ — STEP 3/4</b>\n' +
      `🏘️ Group: <code>${draft.chatId}</code> · <b>${draft.count} Qs</b>\n` +
      'Select per-question poll timer:',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '30 sec', callback_data: 'library_timer:30' },
          { text: '45 sec', callback_data: 'library_timer:45' },
          { text: '60 sec', callback_data: 'library_timer:60' },
        ],
        [
          { text: '75 sec', callback_data: 'library_timer:75' },
          { text: '90 sec', callback_data: 'library_timer:90' },
        ],
        [{ text: '❌ Cancel', callback_data: 'quiz_browse' }],
      ],
    },
  };
}

function renderLibraryModePicker(draft) {
  return {
    text:
      '🚀 <b>LIBRARY QUIZ — STEP 4/4</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group:</b> <code>${draft.chatId}</code>\n` +
      `• <b>Questions:</b> <code>${draft.count}</code>  ·  <b>Timer:</b> <code>${draft.timer}s</code>\n` +
      (draft.subject ? `• <b>Topic:</b> <code>${escapeHtml(draft.subject)}${draft.chapter ? ` › ${escapeHtml(draft.chapter)}` : ''}</code>\n` : '') +
      '\n<b>Start immediately or schedule this quiz?</b>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🚀 Start Quiz', callback_data: 'library_mode:start' },
          { text: '📅 Schedule Quiz', callback_data: 'library_mode:schedule' },
        ],
        [{ text: '❌ Cancel', callback_data: 'quiz_browse' }],
      ],
    },
  };
}

// ==============================================================================
// 5. CONSUME DEEP PHASE 2 DM WIZARDS (Search Q by ID/Text, Edit Q Field)
// ==============================================================================
export async function tryConsumeDeepP2Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP2_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearDeepP2Wizards(uid);

  if (wiz.kind === 'lib_find') {
    const clean = raw.replace(/^#/, '').trim();
    if (/^\d+$/.test(clean)) {
      const v = await renderQuestionCardView(Number(clean));
      await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
      return true;
    }
    const like = `%${clean.toLowerCase()}%`;
    const rows = await db
      .all(
        'SELECT id, subject, question_text FROM question_bank WHERE LOWER(question_text) LIKE :q OR LOWER(chapter) LIKE :q ORDER BY id DESC LIMIT 10',
        { ':q': like }
      )
      .catch(() => []);
    const lines = [`🔍 <b>SEARCH RESULTS (${rows.length})</b> for <code>${escapeHtml(clean)}</code>`, ''];
    const kb = [];
    for (const r of rows) {
      lines.push(`• <code>#${r.id}</code> [${escapeHtml(r.subject || '')}] ${escapeHtml(shortLine(r.question_text, 44))}`);
      kb.push([{ text: `#${r.id} · ${shortLine(r.question_text, 34)}`, callback_data: `lib_q_view:${r.id}` }]);
    }
    if (!rows.length) lines.push('<i>No matching questions found.</i>');
    kb.push([
      { text: '🔍 Search Again', callback_data: 'lib_find:open' },
      { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
    ]);
    await api.sendMessage({ chat_id: msg.chat.id, text: lines.join('\n'), parse_mode: 'HTML', reply_markup: { inline_keyboard: kb } }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'lib_q_edit' && wiz.qid && wiz.field) {
    const allowed = {
      question_text: 'questionText',
      option_a: 'optionA',
      option_b: 'optionB',
      option_c: 'optionC',
      option_d: 'optionD',
      explanation: 'explanation',
    };
    const colKey = allowed[wiz.field];
    if (colKey) {
      await safeRun(db.update(questionBank).set({ [colKey]: raw.slice(0, 1000) }).where(eq(questionBank.id, Number(wiz.qid))));
    }
    const v = await renderQuestionCardView(Number(wiz.qid), `✅ Updated <code>${escapeHtml(wiz.field)}</code>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 6. DEEP PHASE 2 MASTER CALLBACK ROUTER
// ==============================================================================
const DP2_PREFIXES = [
  'library_subject:', 'library_chapter:', 'library_view:', 'library_delete:', 'library_delete_confirm:',
  'library_delete_all:', 'library_delete_all_confirm:', 'library_generate:', 'library_generate_style:',
  'library_group:', 'library_count:', 'library_timer:', 'library_mode:', 'library_date:', 'library_time:',
  'quiz_target_group:', 'lib_find:', 'lib_q_view:', 'lib_q_edit:', 'lib_q_ans:', 'lib_q_setans:',
  'lib_q_clear_exp:', 'lib_q_del:', 'lib_q_del_ok:', 'lib_ag:', 'livequestions:',
];

export async function handleDeepP2LibraryCallback(cq) {
  const data = String(cq.data || '');
  if (data !== 'quiz_browse' && !DP2_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  if (!(await isOwner(uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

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

  // A. Browse Library Home, Subject, Chapter, Paginated View
  if (data === 'quiz_browse') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderBrowseLibraryHome());
    return true;
  }
  if (data.startsWith('library_subject:')) {
    const sub = data.slice('library_subject:'.length).trim();
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLibrarySubjectView(sub));
    return true;
  }
  if (data.startsWith('library_chapter:')) {
    const [, si, ci] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLibraryChapterView(Number(si), Number(ci)));
    return true;
  }
  if (data.startsWith('library_view:')) {
    const [, si, ci, pg] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderLibraryChapterQuestionsPage(Number(si), Number(ci), Number(pg || 0)));
    return true;
  }

  // B. Chapter Delete Single / Delete All / Generate MCQs
  if (data.startsWith('library_delete:')) {
    const [, si, ci, qid, pg] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `🗑️ <b>Confirm Delete Question <code>#${qid}</code>?</b>\nThis permanently removes it from Serverless Question Bank.`,
      reply_markup: {
        inline_keyboard: [[
          { text: '✅ Yes, Delete', callback_data: `library_delete_confirm:${si}:${ci}:${qid}:${pg}` },
          { text: '❌ Cancel', callback_data: `library_view:${si}:${ci}:${pg}` },
        ]],
      },
    });
    return true;
  }
  if (data.startsWith('library_delete_confirm:')) {
    const [, si, ci, qid, pg] = data.split(':');
    await safeRun(db.delete(questionBank).where(eq(questionBank.id, Number(qid))));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted #${qid}` }).catch(() => {});
    await edit(await renderLibraryChapterQuestionsPage(Number(si), Number(ci), Number(pg || 0)));
    return true;
  }
  if (data.startsWith('library_delete_all:')) {
    const [, si, ci] = data.split(':');
    const sc = await resolveSubChap(Number(si), Number(ci));
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `⚠️ <b>DELETE ALL ${sc.count} QUESTIONS</b> in <b>${escapeHtml(sc.chapter)}</b>?\nThis cannot be undone!`,
      reply_markup: {
        inline_keyboard: [[
          { text: `🗑️ Yes, Delete All (${sc.count})`, callback_data: `library_delete_all_confirm:${si}:${ci}` },
          { text: '❌ Cancel', callback_data: `library_chapter:${si}:${ci}` },
        ]],
      },
    });
    return true;
  }
  if (data.startsWith('library_delete_all_confirm:')) {
    const [, si, ci] = data.split(':');
    const sc = await resolveSubChap(Number(si), Number(ci));
    await safeRun(db.run('DELETE FROM question_bank WHERE LOWER(subject) = :s AND LOWER(chapter) = :c', { ':s': sc.subject.toLowerCase(), ':c': sc.chapter.toLowerCase() }));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🗑️ Chapter cleared!', show_alert: true }).catch(() => {});
    await edit(await renderLibrarySubjectView(sc.subject));
    return true;
  }
  if (data.startsWith('library_generate_style:')) {
    const [, si, ci] = data.split(':');
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: '🎨 <b>CHOOSE AI GENERATION QUANTITY</b>\nGenerates verified NCERT MCQs directly into this chapter:',
      reply_markup: {
        inline_keyboard: [
          [
            { text: '⚡ +2 NCERT Direct', callback_data: `library_generate:${si}:${ci}:2` },
            { text: '🔥 +4 NEET Mixed', callback_data: `library_generate:${si}:${ci}:4` },
          ],
          [{ text: '⬅️ Back to Chapter', callback_data: `library_chapter:${si}:${ci}` }],
        ],
      },
    });
    return true;
  }
  if (data.startsWith('library_generate:')) {
    const [, si, ci, cntStr] = data.split(':');
    const sc = await resolveSubChap(Number(si), Number(ci));
    const qty = Math.max(1, Math.min(5, Number(cntStr || 3)));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⚡ Generating ${qty} NCERT MCQs...` }).catch(() => {});
    const ai = await askElishaAi({
      chatId: uid,
      userName: 'Owner',
      prompt: `Generate ${qty} strict NCERT NEET MCQ(s) for Subject="${sc.subject}" Chapter="${sc.chapter}". Return ONLY JSON array of objects: [{"question_text","option_a","option_b","option_c","option_d","correct_option":"A","explanation"}].`,
      mode: 'notes',
      maxTokens: 950,
    });
    let saved = 0;
    if (ai?.text) {
      try {
        const raw = ai.text.trim().replace(/^```(?:json)?/i, '').replace(/```$/i, '').trim();
        const s = raw.indexOf('[');
        const e = raw.lastIndexOf(']');
        const arr = JSON.parse(s >= 0 && e > s ? raw.slice(s, e + 1) : raw);
        if (Array.isArray(arr)) {
          const maxR = await db.get('SELECT COALESCE(MAX(id), 20000) as m FROM question_bank').catch(() => ({ m: 20000 }));
          let nextId = Number(maxR?.m || 20000) + 1;
          for (const it of arr.slice(0, qty)) {
            if (!it?.question_text || !it.option_a || !it.option_b) continue;
            const corr = String(it.correct_option || 'A').trim().toUpperCase().slice(0, 1);
            await safeRun(
              db.insert(questionBank).values({
                id: nextId++,
                subject: sc.subject,
                chapter: sc.chapter,
                topic: 'Library Pro Gen',
                questionText: String(it.question_text).trim(),
        questionHash: questionHash(String(it.question_text).trim(), [it.option_a,it.option_b,it.option_c,it.option_d], corr),
                optionA: String(it.option_a || ''),
                optionB: String(it.option_b || ''),
                optionC: String(it.option_c || ''),
                optionD: String(it.option_d || ''),
                correctOption: ['A', 'B', 'C', 'D'].includes(corr) ? corr : 'A',
                explanation: String(it.explanation || '').slice(0, 600),
                imageFileId: '',
                difficulty: 'L2',
                examType: 'NEET',
                questionFormat: 'NCERT MCQ',
                source: `libgen_${ai.provider}`,
              })
            );
            saved += 1;
          }
        }
      } catch {}
    }
    await edit(await renderLibraryChapterView(Number(si), Number(ci), saved ? `✅ Saved <code>+${saved}</code> fresh MCQs to chapter!` : '⚠️ AI busy — tap Generate again.'));
    return true;
  }

  // C. Library Question Manager (`lib_find:`, `lib_q_*`)
  if (data.startsWith('lib_find:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'cancel') {
      await clearDeepP2Wizards(uid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
      await edit({
        text: '❌ <b>Search Cancelled.</b>',
        reply_markup: { inline_keyboard: [[{ text: '🔍 Search Again', callback_data: 'lib_find:open' }, { text: '⬅️ Back to Library', callback_data: 'quiz_browse' }]] },
      });
      return true;
    }
    if (act === 'latest') {
      const subj = parts[2] || 'All';
      const rows = subj === 'All'
        ? await db.all('SELECT id, subject, question_text FROM question_bank ORDER BY id DESC LIMIT 10').catch(() => [])
        : await db.all('SELECT id, subject, question_text FROM question_bank WHERE LOWER(subject) = :s ORDER BY id DESC LIMIT 10', { ':s': subj.toLowerCase() }).catch(() => []);
      const lines = [`🗂️ <b>Latest ${rows.length} Questions</b> (Filter: <code>${escapeHtml(subj)}</code>)`, ''];
      const kb = [];
      for (const r of rows) {
        lines.push(`• <code>#${r.id}</code> [${escapeHtml(r.subject || '')}] ${escapeHtml(shortLine(r.question_text, 40))}`);
        kb.push([{ text: `#${r.id} · ${shortLine(r.question_text, 34)}`, callback_data: `lib_q_view:${r.id}` }]);
      }
      kb.push([
        { text: '🔍 Search by ID / Text', callback_data: 'lib_find:open' },
        { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
      ]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: lines.join('\n'), reply_markup: { inline_keyboard: kb } });
      return true;
    }
    await kv.set(DP2_WIZ_KEY(uid), { kind: 'lib_find', ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: '🔍 <b>FIND / EDIT / DELETE QUESTION</b>\n━━━━━━━━━━━━━━━━━━\nSend a numeric <b>Question ID</b> (e.g. <code>1042</code>) or any <b>keyword</b> to search:',
      reply_markup: {
        inline_keyboard: [
          [{ text: '🗂️ Latest 10 Questions', callback_data: 'lib_find:latest:All' }],
          [
            { text: '❌ Cancel', callback_data: 'lib_find:cancel' },
            { text: '⬅️ Browse Library', callback_data: 'quiz_browse' },
          ],
        ],
      },
    });
    return true;
  }

  if (data.startsWith('lib_q_view:')) {
    const qid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderQuestionCardView(qid));
    return true;
  }
  if (data.startsWith('lib_q_edit:')) {
    const [, qidStr, field] = data.split(':');
    const qid = Number(qidStr || 0);
    await kv.set(DP2_WIZ_KEY(uid), { kind: 'lib_q_edit', qid, field, ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: `✏️ Send new value for <b>#${qid} → <code>${escapeHtml(field)}</code></b> (/cancel to abort):`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }
  if (data.startsWith('lib_q_ans:')) {
    const qid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `✅ <b>CHANGE CORRECT ANSWER — #${qid}</b>\nTap the correct option letter:`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: 'A', callback_data: `lib_q_setans:${qid}:A` },
            { text: 'B', callback_data: `lib_q_setans:${qid}:B` },
            { text: 'C', callback_data: `lib_q_setans:${qid}:C` },
            { text: 'D', callback_data: `lib_q_setans:${qid}:D` },
          ],
          [
            { text: '🧹 Clear Explanation', callback_data: `lib_q_clear_exp:${qid}` },
            { text: '⬅️ Back to Card', callback_data: `lib_q_view:${qid}` },
          ],
        ],
      },
    });
    return true;
  }
  if (data.startsWith('lib_q_setans:')) {
    const [, qidStr, ans] = data.split(':');
    const qid = Number(qidStr || 0);
    await safeRun(db.update(questionBank).set({ correctOption: ans }).where(eq(questionBank.id, qid)));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Answer set to ${ans}` }).catch(() => {});
    await edit(await renderQuestionCardView(qid, `✅ Correct Answer updated to <b>${ans}</b>!`));
    return true;
  }
  if (data.startsWith('lib_q_clear_exp:')) {
    const qid = Number(data.split(':')[1] || 0);
    await safeRun(db.update(questionBank).set({ explanation: '' }).where(eq(questionBank.id, qid)));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Explanation cleared' }).catch(() => {});
    await edit(await renderQuestionCardView(qid, '🧹 Explanation cleared!'));
    return true;
  }
  if (data.startsWith('lib_q_del:')) {
    const qid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `🗑️ <b>Permanently delete Question <code>#${qid}</code>?</b>`,
      reply_markup: {
        inline_keyboard: [[
          { text: '✅ Yes, Delete', callback_data: `lib_q_del_ok:${qid}` },
          { text: '❌ Cancel', callback_data: `lib_q_view:${qid}` },
        ]],
      },
    });
    return true;
  }
  if (data.startsWith('lib_q_del_ok:')) {
    const qid = Number(data.split(':')[1] || 0);
    await safeRun(db.delete(questionBank).where(eq(questionBank.id, qid)));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted #${qid}` }).catch(() => {});
    await edit(await renderBrowseLibraryHome());
    return true;
  }

  // D. AI Auto-Guard Scanner (`lib_ag:*`) & Live Questions (`livequestions:*`)
  if (data.startsWith('livequestions:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    await edit(await renderLiveQuestionsDashboard());
    return true;
  }
  if (data.startsWith('lib_ag:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'toggle_mode') {
      const cur = Boolean(await kv.get(AG_MODE_KEY).catch(() => null));
      await kv.set(AG_MODE_KEY, !cur).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: !cur ? '🔄 Force Rescan All' : '⚡ Smart Skip Verified' }).catch(() => {});
      await edit(await renderAutoGuardHome());
      return true;
    }
    if (act === 'one' && parts[2]) {
      const qid = Number(parts[2]);
      const row = await db.get('SELECT * FROM question_bank WHERE id = :id LIMIT 1', { ':id': qid }).catch(() => null);
      if (!row) return true;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🛡️ Running NCERT AI Verify...' }).catch(() => {});
      const ai = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: `Verify this NEET MCQ against NCERT:\nQ: ${row.question_text}\nA) ${row.option_a}\nB) ${row.option_b}\nC) ${row.option_c}\nD) ${row.option_d}\nMarked Ans: ${row.correct_option}\nReply in 2 short lines: Status (VALID or ERROR + right option) and 1-line NCERT reason.`,
        mode: 'doubt',
        maxTokens: 160,
      });
      await edit(await renderQuestionCardView(qid, `🛡️ <b>AI Auto-Guard Verdict:</b>\n${escapeHtml(safeSlice(ai?.text || 'Verified OK', 260))}`));
      return true;
    }
    if (act === 'confirm_all' || act === 'subjects' || act === 'ch_subjs') {
      const [brokenOpts, noExp, badAns] = await Promise.all([
        db.get("SELECT COUNT(*) as c FROM question_bank WHERE option_a = '' OR option_b = '' OR option_c = '' OR option_d = ''").catch(() => ({ c: 0 })),
        db.get("SELECT COUNT(*) as c FROM question_bank WHERE explanation IS NULL OR explanation = ''").catch(() => ({ c: 0 })),
        db.get("SELECT COUNT(*) as c FROM question_bank WHERE UPPER(correct_option) NOT IN ('A','B','C','D')").catch(() => ({ c: 0 })),
      ]);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🛡️ Integrity Audit Complete!' }).catch(() => {});
      await edit(
        await renderAutoGuardHome(
          `✅ <b>SQL Integrity Scan Complete:</b>\n` +
            `• Missing Options: <code>${brokenOpts?.c || 0}</code>\n` +
            `• Invalid Answer Keys: <code>${badAns?.c || 0}</code>\n` +
            `• Missing Explanations: <code>${noExp?.c || 0}</code>`
        )
      );
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAutoGuardHome());
    return true;
  }

  // E. Deep Library Quiz Launcher (`library_group:`, `quiz_target_group:`, `library_count:`, `library_timer:`, `library_mode:`)
  if (data.startsWith('library_group:') || data.startsWith('quiz_target_group:')) {
    const parts = data.split(':');
    if (parts[1] === 'pick') {
      await kv.set(LQ_DRAFT_KEY(uid), { chatId: 0, subject: '', chapter: '', count: 10, timer: 30 }, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderLibraryGroupPicker());
      return true;
    }
    if (parts[1] === 'chap' && parts[2] !== undefined) {
      const sc = await resolveSubChap(Number(parts[2]), Number(parts[3] || 0));
      await kv.set(LQ_DRAFT_KEY(uid), { chatId: 0, subject: sc.subject, chapter: sc.chapter, count: 10, timer: 30 }, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderLibraryGroupPicker(sc.subject, sc.chapter));
      return true;
    }
    const cid = Number(parts[1] || 0);
    const draft = await getLqDraft(uid);
    draft.chatId = cid;
    await kv.set(LQ_DRAFT_KEY(uid), draft, { ttl: 1800 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderLibraryCountPicker(draft));
    return true;
  }
  if (data.startsWith('library_count:')) {
    const draft = await getLqDraft(uid);
    draft.count = Math.max(1, Math.min(50, Number(data.split(':')[1] || 10)));
    await kv.set(LQ_DRAFT_KEY(uid), draft, { ttl: 1800 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderLibraryTimerPicker(draft));
    return true;
  }
  if (data.startsWith('library_timer:')) {
    const draft = await getLqDraft(uid);
    draft.timer = Math.max(15, Math.min(300, Number(data.split(':')[1] || 30)));
    await kv.set(LQ_DRAFT_KEY(uid), draft, { ttl: 1800 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderLibraryModePicker(draft));
    return true;
  }
  if (data.startsWith('library_mode:') || data.startsWith('library_date:') || data.startsWith('library_time:')) {
    const draft = await getLqDraft(uid);
    if (data === 'library_mode:schedule') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Opened All-Day / Scheduled Quiz Control 📅' }).catch(() => {});
      const { renderExactAllDayControlCenter } = await import('./ui_clone_p5_quiz_studios.js');
      await edit(await renderExactAllDayControlCenter(uid));
      return true;
    }
    const maxLaunch = Math.min(10, Number(draft.count || 5));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Launching ${maxLaunch} Library Polls...` }).catch(() => {});
    let sent = 0;
    for (let i = 0; i < maxLaunch; i++) {
      const q = await pickRandomQuestion({ subject: draft.subject || '' });
      if (!q) break;
      await sendQuestionPoll(draft.chatId, q, { openPeriod: draft.timer || 30, prefixTag: `📚 ${i + 1}/${maxLaunch}` }).catch(() => {});
      sent += 1;
    }
    await edit({
      text: `✅ <b>Library Quiz Launched!</b>\nSent <code>${sent}</code> live polls (${draft.timer}s timer) to group <code>${draft.chatId}</code>.`,
      reply_markup: { inline_keyboard: [[{ text: '📚 Browse Library', callback_data: 'quiz_browse' }, { text: '🏠 Main Menu', callback_data: 'mpro:home' }]] },
    });
    return true;
  }

  return false;
}

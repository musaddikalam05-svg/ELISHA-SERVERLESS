import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import {
  groups,
  allDayQuizConfigs,
  promoCampaigns,
  totalSilenceSettings,
  memberStickerSettings,
} from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { collectLiveMenuSnapshot } from './menu_pro.js';

const AI_DRAFT_KEY = (uid) => `elisha:mpro_ai_draft:${uid}`;
const POLL_DRAFT_KEY = (uid) => `elisha:mpro_poll_draft:${uid}`;
const MPRO_WIZ_KEY = (uid) => `elisha:mpro_wiz:${uid}`;
const MPRO_RUNS_KEY = 'elisha:mpro_launch_history';

const AI_SUBJECTS = ['Physics', 'Chemistry', 'Biology', 'Botany', 'Zoology', 'Mixed NEET'];
const AI_COUNTS = [5, 10, 15, 20];
const AI_TIMERS = [15, 30, 45, 60];
const AI_STYLES = [
  ['standard', 'Standard NEET MCQ'],
  ['assertion', 'Assertion-Reason'],
  ['statement', 'Statement I & II'],
  ['numerical', 'Numerical / Formula'],
];

export async function clearUiCloneP3Wizards(uid) {
  await safeKvDel(MPRO_WIZ_KEY(uid));
}

async function getAiDraft(uid) {
  const s = await kv.get(AI_DRAFT_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { subject: 'Physics', topic: '', count: 5, timer: 30, style: 'standard', anonymous: false, auto_pin: false, items: [] };
}

async function getPollDraft(uid) {
  const s = await kv.get(POLL_DRAFT_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { timer: 0, anonymous: false, multiple: false, auto_pin: false, items: [] };
}

async function logProLaunch(kind, title, targetTitle, sent, total) {
  const arr = (await kv.get(MPRO_RUNS_KEY).catch(() => null)) || [];
  arr.unshift({ kind, title: safeSlice(title, 48), targetTitle: safeSlice(targetTitle, 32), sent, total, ts: nowSec() });
  await kv.set(MPRO_RUNS_KEY, arr.slice(0, 20)).catch(() => {});
}

// ── 1. 🔎 LIVE TELEMETRY & ANALYTICS (`mpro:intel`, `mpro:groups`, `mpro:runs`) ──
export async function renderExactIntelScreen() {
  const snap = await collectLiveMenuSnapshot();
  const runs = (await kv.get(MPRO_RUNS_KEY).catch(() => null)) || [];

  const text =
    '🔎 <b>ELISHA LIVE TELEMETRY &amp; ANALYTICS</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    '<b>🎓 Quiz &amp; Exam Engine</b>\n' +
    `• Saved Quizzes: <code>${snap.quizzesSaved}</code>  |  Questions DB: <code>${snap.qbTotal.toLocaleString('en-IN')}</code>\n` +
    `• Live Runs: <code>${snap.runsActive}</code>  |  Scheduled: <code>${snap.runsScheduled}</code>\n` +
    `• Pro Studio Launches: <code>${runs.length}</code>\n\n` +
    '<b>👥 Audience &amp; Growth</b>\n' +
    `• Approved Groups: <code>${snap.approvedGroupsCount}</code> (Total tracked: <code>${snap.totalGroupsCount}</code>)\n` +
    `• Scholars DM List: <code>${snap.scholarsDmCount.toLocaleString('en-IN')}</code>\n` +
    `• Promo Hub: <code>${snap.promoActive} active / ${snap.promoTotal}</code>\n\n` +
    '<b>🩺 System Health</b>\n' +
    '• Core Runtime: <code>Telegram Serverless Edge 🟢</code>\n' +
    `• AI Keys: <code>${snap.aiKeys}</code>  |  Telethon (5%): <code>${snap.telethonLive ? 'Connected 🟢' : 'Standby ⚪'}</code>\n` +
    `• IST Clock: <code>${snap.ist.prettyIst}</code>`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🏘️ Approved Groups (${snap.approvedGroupsCount})`, callback_data: 'mpro:groups' },
          { text: `🗂️ Launch History (${runs.length})`, callback_data: 'mpro:runs' },
        ],
        [
          { text: '🔄 Refresh Telemetry', callback_data: 'mpro:intel' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

export async function renderExactGroupsDirectory() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const approved = grpRows.filter((g) => g.isApproved !== false);
  const lines = [`🏘️ <b>APPROVED GROUPS DIRECTORY (${approved.length})</b>`, '━━━━━━━━━━━━━━━━━━'];
  if (!approved.length) {
    lines.push('<i>No approved groups found in DB yet.</i>');
  } else {
    approved.slice(0, 25).forEach((g, i) => {
      lines.push(`${i + 1}. <b>${escapeHtml(safeSlice(g.title || String(g.id), 38))}</b>\n    └ ID: <code>${g.id}</code>`);
    });
    if (approved.length > 25) lines.push(`\n<i>+${approved.length - 25} more groups…</i>`);
  }
  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [{ text: '🎛️ Manage in Owner Cockpit', callback_data: 'mpro:open_owner_dash' }],
        [
          { text: '⬅️ Live Telemetry', callback_data: 'mpro:intel' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

export async function renderExactRunsHistory() {
  const rec = (await kv.get(MPRO_RUNS_KEY).catch(() => null)) || [];
  const lines = ['🗂️ <b>PRO QUIZ &amp; POLL LAUNCH HISTORY</b>', '━━━━━━━━━━━━━━━━━━'];
  if (!rec.length) {
    lines.push('<i>No Pro Studio launches yet — create one in AI Quiz Studio or Poll Studio!</i>');
  } else {
    for (const r of rec.slice(0, 10)) {
      const badge = r.kind === 'ai_quiz' ? '⚡ AI Quiz' : '📊 Poll';
      lines.push(`• ${badge}: <b>${escapeHtml(r.title)}</b>\n   └ ${escapeHtml(r.targetTitle || '')} · <code>${r.sent}/${r.total}</code>`);
    }
  }
  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📋 Classic Quiz & Polls', callback_data: 'menu_quiz_polls' },
          { text: '◷ Classic Schedules', callback_data: 'menu_scheduling' },
        ],
        [
          { text: '⚡ AI Quiz Studio', callback_data: 'mpro:qstudio' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

// ── 2. 🛡️ GUARDS & MODERATION CENTER (`mpro:guards`) ──
export async function renderExactGuardsCenter() {
  const [tsRows, stRows] = await Promise.all([
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.enabled, true)).all().catch(() => []),
    db.select().from(memberStickerSettings).where(eq(memberStickerSettings.enabled, true)).all().catch(() => []),
  ]);
  const text =
    '🛡️ <b>ELISHA GUARDS &amp; MODERATION CENTER</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🔇 <b>Total Silence Active Groups:</b> <code>${tsRows.length}</code>\n` +
    `🚫 <b>Sticker Controls Active:</b> <code>${stRows.length}</code>\n` +
    '🔒 <b>Owner Mute &amp; Chup Guard:</b> <code>ACTIVE (Native UI Re-Mute ON)</code>\n\n' +
    '<blockquote>' +
    '<b>🗣️ Instant Owner AI Commands (in any group):</b>\n' +
    '• <code>Elisha mute @user 10m spam</code>\n' +
    '• <code>Elisha chup karo</code> (reply)\n' +
    '• <code>Elisha total silence on / off</code>\n' +
    '• <code>Elisha sticker band karo / chalu karo</code>\n' +
    '• <code>Elisha emergency mute on / off</code>' +
    '</blockquote>';
  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '◉ Group Auto-Delete', callback_data: 'menu_group_mute' },
          { text: '🎛️ Full Owner Cockpit', callback_data: 'mpro:open_owner_dash' },
        ],
        [
          { text: '🔄 Refresh Status', callback_data: 'mpro:guards' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

// ── 3. 📖 PRO COMMAND DIRECTORY (`mpro:guide`) ──
export function renderExactProGuide() {
  const text =
    '📖 <b>ELISHA PRO — MASTER COMMAND DIRECTORY</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    '<b>🎓 Quiz &amp; Poll Engines</b>\n' +
    '• <code>/menu</code> — Ultra-Pro Live Command Center\n' +
    '• <code>/newquiz</code> — Advanced Quiz &amp; Poll Creator\n' +
    '• <code>/quizcard</code> — NEET Visual Question Card\n' +
    '• <code>/profile</code> — Ultra-Luxury Profile Card\n\n' +
    '<b>📣 Growth &amp; Broadcasts (Owner DM)</b>\n' +
    '• <code>/promo</code> — Full Scheduled Promo Hub\n' +
    '• <code>/blast</code> — Instant Multi-Group Promo Blast\n' +
    '• <code>/scholars</code> — Scholars DM Pro Wave Engine\n' +
    '• <code>/promostats</code> — DM Invite Analytics\n\n' +
    '<b>🛡️ Moderation &amp; Owner AI</b>\n' +
    '• <code>/mute</code>, <code>/chup</code>, <code>/unmute</code>, <code>/ban</code>, <code>/warn</code>\n' +
    '• Natural Hinglish: <i>"Elisha isko 15m mute karo"</i>, <i>"Elisha sticker band karo"</i>';
  return {
    text,
    reply_markup: {
      inline_keyboard: [[
        { text: '❓ Classic Bot Help', callback_data: 'menu_help' },
        { text: '🏠 Main Menu', callback_data: 'mpro:home' },
      ]],
    },
  };
}

// ── 4. ⚡ AI QUIZ STUDIO PRO (`mpro:qstudio`) ──
export async function renderExactAiQuizStudio(uid, note = '') {
  const d = await getAiDraft(uid);
  const stLbl = (AI_STYLES.find((x) => x[0] === d.style) || AI_STYLES[0])[1];
  const topicDisp = d.topic ? escapeHtml(d.topic) : '<i>Not set — tap Set Chapter/Topic below</i>';
  const genCnt = Array.isArray(d.items) ? d.items.length : 0;

  const lines = [
    '⚡ <b>AI QUIZ STUDIO PRO (GROQ NEET ENGINE)</b>',
    '━━━━━━━━━━━━━━━━━━',
    `📚 <b>Subject:</b> <code>${escapeHtml(d.subject)}</code>`,
    `📌 <b>Chapter / Topic:</b> ${topicDisp}`,
    `🧠 <b>Style:</b> ${escapeHtml(stLbl)}`,
    `📝 <b>Questions:</b> <code>${d.count}</code>  |  ⏱️ <b>Timer:</b> <code>${d.timer}s</code>`,
    `👤 <b>Mode:</b> <code>${d.anonymous ? 'Anonymous' : 'Public (Live Leaderboard)'}</code>  |  📌 <b>Pin:</b> <code>${d.auto_pin ? 'ON' : 'OFF'}</code>`,
  ];
  if (genCnt) lines.push(`\n✅ <b>Ready Draft:</b> <code>${genCnt}</code> generated MCQs ready to launch!`);
  if (note) lines.push(`\n<blockquote>${note}</blockquote>`);

  const kb = [
    [
      { text: `📚 Subject: ${d.subject}`, callback_data: 'mpro:ai_subj' },
      { text: '✏️ Set Chapter/Topic', callback_data: 'mpro:ai_topic' },
    ],
    [
      { text: `📝 Qty: ${d.count}Q`, callback_data: 'mpro:ai_cnt' },
      { text: `⏱️ Timer: ${d.timer}s`, callback_data: 'mpro:ai_tmr' },
      { text: '🧠 Style', callback_data: 'mpro:ai_sty' },
    ],
    [
      { text: `👤 ${d.anonymous ? 'Anon' : 'Leaderboard'}`, callback_data: 'mpro:ai_anon' },
      { text: `📌 Pin: ${d.auto_pin ? 'ON' : 'OFF'}`, callback_data: 'mpro:ai_pin' },
    ],
    [
      { text: '⚡ Generate AI MCQs Now', callback_data: 'mpro:ai_gen' },
      ...(genCnt ? [{ text: `🚀 Launch (${genCnt}Q)`, callback_data: 'mpro:dest:ai' }] : []),
    ],
    [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
  ];
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ── 5. 📊 PRO POLL & BATCH QUIZ-POLL STUDIO (`mpro:pstudio`) ──
export async function renderExactPollStudio(uid, note = '') {
  const d = await getPollDraft(uid);
  const items = Array.isArray(d.items) ? d.items : [];
  const nQuiz = items.filter((it) => typeof it.correct_idx === 'number').length;
  const nVote = items.length - nQuiz;
  const tmrLbl = d.timer ? `${d.timer}s` : 'Open';

  const lines = [
    '📊 <b>PRO POLL &amp; BATCH QUIZ-POLL STUDIO</b>',
    '━━━━━━━━━━━━━━━━━━',
    `📦 <b>Loaded Polls:</b> <code>${items.length}</code>  (Quiz: <code>${nQuiz}</code> · Voting: <code>${nVote}</code>)`,
    `⏱️ <b>Timer:</b> <code>${tmrLbl}</code>  |  👤 <b>Privacy:</b> <code>${d.anonymous ? 'Anonymous' : 'Public'}</code>`,
    `☑️ <b>Multi-Answer:</b> <code>${d.multiple ? 'ON' : 'OFF'}</code>  |  📌 <b>Auto-Pin:</b> <code>${d.auto_pin ? 'ON' : 'OFF'}</code>`,
  ];
  if (items.length) {
    lines.push(`\n📌 <b>First Poll:</b> <i>${escapeHtml(safeSlice(items[0].question, 75))}</i> (${items[0].options.length} options)`);
  } else {
    lines.push('\n<blockquote>Tap <b>✏️ Paste Poll / Quiz Batch</b> to create 1 voting poll OR paste up to 15 MCQs in one shot!</blockquote>');
  }
  if (note) lines.push(`\n<i>${note}</i>`);

  const kb = [
    [{ text: '✏️ Paste Poll / Quiz Batch', callback_data: 'mpro:p_paste' }],
    [
      { text: `⏱️ Timer: ${tmrLbl}`, callback_data: 'mpro:p_tmr' },
      { text: `👤 ${d.anonymous ? 'Anon' : 'Public'}`, callback_data: 'mpro:p_anon' },
    ],
    [
      { text: `☑️ Multi: ${d.multiple ? 'ON' : 'OFF'}`, callback_data: 'mpro:p_mul' },
      { text: `📌 Pin: ${d.auto_pin ? 'ON' : 'OFF'}`, callback_data: 'mpro:p_pin' },
    ],
    ...(items.length
      ? [[
          { text: `🚀 Launch ${items.length} Poll(s)`, callback_data: 'mpro:dest:poll' },
          { text: '🧹 Clear Batch', callback_data: 'mpro:p_clear' },
        ]]
      : []),
    [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
  ];
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

async function renderDestinationPicker(kind) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const approved = grpRows.filter((g) => g.isApproved !== false);
  const kb = approved.slice(0, 12).map((g) => [
    { text: `🚀 ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `mpro:fire:${kind}:${g.id}` },
  ]);
  kb.push([{ text: '⬅️ Back to Studio', callback_data: kind === 'ai' ? 'mpro:qstudio' : 'mpro:pstudio' }]);
  return {
    text: `🎯 <b>SELECT TARGET GROUP (${kind === 'ai' ? 'AI Quiz' : 'Poll Batch'})</b>\n━━━━━━━━━━━━━━━━━━\nTap a group to launch immediately:`,
    reply_markup: { inline_keyboard: kb },
  };
}

// ── 6. CONSUME PHASE 3 DM WIZARDS (AI Topic & Poll Batch Paste) ──
export async function tryConsumeUiCloneP3Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  const wiz = await kv.get(MPRO_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.step) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearUiCloneP3Wizards(uid);

  if (wiz.step === 'ai_topic') {
    const d = await getAiDraft(uid);
    d.topic = safeSlice(raw, 100);
    await kv.set(AI_DRAFT_KEY(uid), d, { ttl: 3600 }).catch(() => {});
    const v = await renderExactAiQuizStudio(uid, `✅ Topic set to <b>${escapeHtml(d.topic)}</b>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.step === 'p_paste') {
    const lines = raw.split('\n').map((l) => l.trim()).filter(Boolean);
    const parsed = [];
    for (const ln of lines.slice(0, 15)) {
      const parts = ln.split('|').map((x) => x.trim()).filter(Boolean);
      if (parts.length < 3) continue;
      const question = parts[0].slice(0, 290);
      let correctIdx = null;
      const options = parts.slice(1, 11).map((o, idx) => {
        if (o.startsWith('*')) {
          correctIdx = idx;
          return o.slice(1).trim().slice(0, 96);
        }
        return o.slice(0, 96);
      });
      parsed.push({ question, options, correct_idx: correctIdx });
    }
    const d = await getPollDraft(uid);
    d.items = parsed;
    await kv.set(POLL_DRAFT_KEY(uid), d, { ttl: 3600 }).catch(() => {});
    const v = await renderExactPollStudio(uid, parsed.length ? `✅ Loaded ${parsed.length} poll(s)!` : '⚠️ Format: Question? | Opt1 | *CorrectOpt | Opt3');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ── 7. PHASE 3 CALLBACK ROUTER (`mpro:intel|groups|runs|guards|guide|qstudio|pstudio|ai_*|p_*|dest|fire`) ──
export async function handleUiCloneP3MenuCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('mpro:')) return false;

  const parts = data.split(':');
  const act = parts[1] || '';
  const handled = [
    'intel', 'groups', 'runs', 'guards', 'guide',
    'qstudio', 'ai_subj', 'ai_topic', 'ai_cnt', 'ai_tmr', 'ai_sty', 'ai_anon', 'ai_pin', 'ai_gen',
    'pstudio', 'p_paste', 'p_tmr', 'p_anon', 'p_mul', 'p_pin', 'p_clear',
    'dest', 'fire',
  ];
  if (!handled.includes(act)) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  if (act === 'guards' && !owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only.', show_alert: true }).catch(() => {});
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

  if (act === 'intel') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactIntelScreen());
    return true;
  }
  if (act === 'groups') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactGroupsDirectory());
    return true;
  }
  if (act === 'runs') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactRunsHistory());
    return true;
  }
  if (act === 'guards') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactGuardsCenter());
    return true;
  }
  if (act === 'guide') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderExactProGuide());
    return true;
  }

  // AI Quiz Studio Pro
  if (act === 'qstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactAiQuizStudio(uid));
    return true;
  }
  if (act.startsWith('ai_')) {
    const d = await getAiDraft(uid);
    if (act === 'ai_topic') {
      await kv.set(MPRO_WIZ_KEY(uid), { step: 'ai_topic', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✏️ Send the <b>Chapter / Topic name</b> (e.g. <code>Electrochemistry</code> or <code>Human Reproduction</code>; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'ai_subj') d.subject = AI_SUBJECTS[(AI_SUBJECTS.indexOf(d.subject) + 1) % AI_SUBJECTS.length];
    else if (act === 'ai_cnt') d.count = AI_COUNTS[(AI_COUNTS.indexOf(Number(d.count)) + 1) % AI_COUNTS.length];
    else if (act === 'ai_tmr') d.timer = AI_TIMERS[(AI_TIMERS.indexOf(Number(d.timer)) + 1) % AI_TIMERS.length];
    else if (act === 'ai_sty') {
      const idx = AI_STYLES.findIndex((x) => x[0] === d.style);
      d.style = AI_STYLES[(idx + 1) % AI_STYLES.length][0];
    } else if (act === 'ai_anon') d.anonymous = !d.anonymous;
    else if (act === 'ai_pin') d.auto_pin = !d.auto_pin;
    else if (act === 'ai_gen') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⚡ Generating AI NEET MCQs...' }).catch(() => {});
      const qty = Math.min(5, Number(d.count || 5));
      const res = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: `Generate ${qty} NEET MCQs for Subject="${d.subject}" Topic="${d.topic || 'High-Yield NCERT'}" Style="${d.style}". Return ONLY a valid JSON array of objects: [{"question":"...","options":["A","B","C","D"],"correct_idx":0,"explanation":"..."}].`,
        mode: 'notes',
        maxTokens: 950,
      });
      let arr = [];
      try {
        const raw = (res?.text || '').trim().replace(/^```(?:json)?/i, '').replace(/```$/i, '').trim();
        const s = raw.indexOf('[');
        const e = raw.lastIndexOf(']');
        arr = JSON.parse(s >= 0 && e > s ? raw.slice(s, e + 1) : raw);
      } catch {
        arr = [];
      }
      d.items = Array.isArray(arr) ? arr.filter((x) => x && x.question && Array.isArray(x.options) && x.options.length >= 2) : [];
      await kv.set(AI_DRAFT_KEY(uid), d, { ttl: 3600 }).catch(() => {});
      await edit(await renderExactAiQuizStudio(uid, d.items.length ? `✅ Generated ${d.items.length} MCQs via ${res?.provider || 'AI'}!` : '⚠️ AI busy — tap Generate again.'));
      return true;
    }
    await kv.set(AI_DRAFT_KEY(uid), d, { ttl: 3600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactAiQuizStudio(uid));
    return true;
  }

  // Poll Studio Pro
  if (act === 'pstudio') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactPollStudio(uid));
    return true;
  }
  if (act.startsWith('p_')) {
    const d = await getPollDraft(uid);
    if (act === 'p_paste') {
      await kv.set(MPRO_WIZ_KEY(uid), { step: 'p_paste', ts: nowSec() }, { ttl: 600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: '✏️ <b>Paste 1 or more polls (1 per line):</b>\n<code>Question? | Option A | *Correct Option B | Option C | Option D</code>\n<i>(Prefix the correct option with * for Quiz Poll, or omit * for Voting Poll. /cancel to abort)</i>',
        parse_mode: 'HTML',
      }).catch(() => {});
      return true;
    }
    if (act === 'p_tmr') {
      const opts = [0, 15, 30, 60];
      d.timer = opts[(opts.indexOf(Number(d.timer)) + 1) % opts.length];
    } else if (act === 'p_anon') d.anonymous = !d.anonymous;
    else if (act === 'p_mul') d.multiple = !d.multiple;
    else if (act === 'p_pin') d.auto_pin = !d.auto_pin;
    else if (act === 'p_clear') d.items = [];
    await kv.set(POLL_DRAFT_KEY(uid), d, { ttl: 3600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactPollStudio(uid));
    return true;
  }

  // Destination picker & Launch
  if (act === 'dest') {
    const kind = parts[2] === 'ai' ? 'ai' : 'poll';
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderDestinationPicker(kind));
    return true;
  }
  if (act === 'fire') {
    const kind = parts[2] === 'ai' ? 'ai' : 'poll';
    const cid = Number(parts[3] || 0);
    if (!cid) return true;
    const d = kind === 'ai' ? await getAiDraft(uid) : await getPollDraft(uid);
    const items = Array.isArray(d.items) ? d.items : [];
    if (!items.length) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'No items loaded!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Launching ${items.length} poll(s)...` }).catch(() => {});
    let sent = 0;
    for (const it of items.slice(0, 10)) {
      const isQuiz = typeof it.correct_idx === 'number';
      try {
        const res = await api.sendPoll({
          chat_id: cid,
          question: String(it.question || 'Question').slice(0, 295),
          options: (it.options || []).slice(0, 10).map((o) => ({ text: String(o).slice(0, 96) })),
          is_anonymous: Boolean(d.anonymous),
          type: isQuiz ? 'quiz' : 'regular',
          ...(isQuiz ? { correct_option_id: Math.max(0, Math.min((it.options || []).length - 1, Number(it.correct_idx))) } : { allows_multiple_answers: Boolean(d.multiple) }),
          ...(isQuiz && it.explanation ? { explanation: String(it.explanation).slice(0, 195) } : {}),
          ...(d.timer ? { open_period: Math.max(5, Math.min(600, Number(d.timer))) } : {}),
        });
        if (d.auto_pin && res?.message_id && sent === 0) {
          await api.pinChatMessage({ chat_id: cid, message_id: res.message_id, disable_notification: true }).catch(() => {});
        }
        sent += 1;
      } catch {
        // skip
      }
    }
    const gRow = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
    await logProLaunch(kind === 'ai' ? 'ai_quiz' : 'poll', kind === 'ai' ? `${d.subject}: ${d.topic || 'NEET'}` : items[0].question, gRow?.title || String(cid), sent, items.length);
    await edit({
      text: `✅ <b>Launched ${sent}/${items.length} Poll(s)</b> into <b>${escapeHtml(gRow?.title || String(cid))}</b>!`,
      reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] },
    });
    return true;
  }

  return false;
}

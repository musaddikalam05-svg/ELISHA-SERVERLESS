import { canApplySettingsInput } from './settings_rbac.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, dmContacts, quietModeSettings } from '../schema.js';
import { escapeHtml, formatMinuteClock, getGroupSetting, getIstParts, isChatAdmin, isOwner, nowSec, parseBoolSetting, safeKvDel, safeRun, safeSlice, setGroupSetting } from './config.js';
import { askElishaAi } from './ai_client.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';

const CD_CFG_KEY = 'elisha:daily_countdown_v1';
const DELOWN_WIZ_KEY = (uid) => `elisha:delown_wiz:${uid}`;
const QM_WIZ_KEY = (uid) => `elisha:qm_time_wiz:${uid}`;
const DOUBT_CACHE_KEY = (chatId, msgId) => `elisha:ds_ctx:${chatId}:${msgId}`;

const CD_QUOTES = [
  'Har ek din ka consistency aapko white coat ke aur kareeb laata hai. 🩺✨',
  'Small daily NCERT revisions beat last-month panic every single time. 🔥',
  'Aaj ka 1 extra chapter = exam hall mein +4 guaranteed marks. 🚀',
  'Stay calm, solve PYQs, trust your daily process. 🏆',
];

export async function clearPhase4Wizards(uid) {
  await safeKvDel(DELOWN_WIZ_KEY(uid));
  await safeKvDel(QM_WIZ_KEY(uid));
}

// ==============================================================================
// 1. DAILY COUNTDOWN STUDIO (File #31: daily_countdown_studio.py)
// ==============================================================================
export async function loadCountdownCfg() {
  const saved = await kv.get(CD_CFG_KEY).catch(() => null);
  return saved && typeof saved === 'object'
    ? {
        enabled: Boolean(saved.enabled),
        postTime: String(saved.postTime || '07:00'),
        examName: String(saved.examName || 'NEET UG 2027'),
        targetDate: String(saved.targetDate || '2027-05-02'),
        lastSentDate: String(saved.lastSentDate || ''),
      }
    : {
        enabled: false,
        postTime: '07:00',
        examName: 'NEET UG 2027',
        targetDate: '2027-05-02',
        lastSentDate: '',
      };
}

export function formatCountdownCard(cfg) {
  const ist = getIstParts();
  const targetMs = Date.parse(`${cfg.targetDate}T00:00:00+05:30`);
  const days = Math.max(0, Math.ceil((targetMs - Date.now()) / 86400000));
  const totalSpan = 365;
  const elapsedPct = Math.max(0, Math.min(100, Math.round(((totalSpan - Math.min(totalSpan, days)) / totalSpan) * 100)));
  const filled = Math.round(elapsedPct / 10);
  const bar = '🟩'.repeat(filled) + '⬜'.repeat(10 - filled);
  const quote = CD_QUOTES[days % CD_QUOTES.length];

  return (
    `⏳ <b>${escapeHtml(cfg.examName)} COUNTDOWN</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🔥 <b>${days} Days Left!</b>\n` +
    `📅 <b>Target Date:</b> <code>${escapeHtml(cfg.targetDate)}</code>  ·  🕒 <code>${ist.dayKey}</code>\n` +
    `📊 <b>Prep Timeline:</b> ${bar} <b>${elapsedPct}%</b>\n\n` +
    `💡 <i>${escapeHtml(quote)}</i>`
  );
}

export async function renderCountdownStudio(owner = false) {
  const cfg = await loadCountdownCfg();
  const card = formatCountdownCard(cfg);
  if (!owner) {
    return { text: card, reply_markup: undefined };
  }
  return {
    text:
      `${card}\n\n` +
      `⚙️ <b>Studio Auto-Post:</b> ${cfg.enabled ? '🟢 ON' : '⚪ OFF'} at <code>${escapeHtml(cfg.postTime)} IST</code>`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `⏰ Auto-Post: ${cfg.enabled ? 'ON' : 'OFF'}`, callback_data: 'cdstudio:tog' },
          { text: `🕘 Time: ${cfg.postTime} IST`, callback_data: 'cdstudio:time' },
        ],
        [
          { text: `🎯 Exam: ${cfg.examName}`, callback_data: 'cdstudio:exam' },
          { text: '🚀 Post to All Groups', callback_data: 'cdstudio:sendnow' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function broadcastCountdownToGroups(cfg) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const card = formatCountdownCard(cfg);
  let sent = 0;
  for (const g of grpRows.slice(0, 20)) {
    if (g.isApproved === false) continue;
    try {
      await api.sendMessage({ chat_id: g.id, text: card, parse_mode: 'HTML' });
      sent += 1;
    } catch {
      // skip unreachable group
    }
  }
  return sent;
}

export async function tickDailyCountdown() {
  const cfg = await loadCountdownCfg();
  if (!cfg.enabled) return;
  const ist = getIstParts();
  const hhmm = `${String(ist.hour).padStart(2, '0')}:${String(ist.minute).padStart(2, '0')}`;
  if (hhmm !== cfg.postTime || cfg.lastSentDate === ist.dayKey) return;
  cfg.lastSentDate = ist.dayKey;
  await kv.set(CD_CFG_KEY, cfg).catch(() => {});
  await broadcastCountdownToGroups(cfg);
}

// ==============================================================================
// 2. TELEGRAM MESSAGE LINK PARSER FOR `/deleteown` (File #33 & #35: deleteown.py)
// ==============================================================================
export function parseTelegramMessageLink(text) {
  const m = String(text || '').match(/https?:\/\/t\.me\/[^\s<>]+/i);
  if (!m) return null;
  const url = m[0].replace(/[.,!?)\]}]+$/, '');
  const pathPart = url.replace(/^https?:\/\/t\.me\//i, '').split('?')[0];
  const parts = pathPart.split('/').filter(Boolean);
  if (!parts.length) return null;

  // Private supergroup/channel: t.me/c/<internal_id>/<msg_id> or t.me/c/<internal_id>/<topic>/<msg_id>
  if (parts[0] === 'c') {
    if (parts.length !== 3 && parts.length !== 4) return null;
    const internalId = parts[1];
    const msgId = parts[parts.length - 1];
    if (!/^\d+$/.test(internalId) || !/^\d+$/.test(msgId)) return null;
    return { chatId: Number(`-100${internalId}`), messageId: Number(msgId) };
  }

  // Public group/channel: t.me/<username>/<msg_id> or t.me/<username>/<topic>/<msg_id>
  const uname = parts[0];
  if (uname.startsWith('+') || uname === 'joinchat') return null;
  if (parts.length !== 2 && parts.length !== 3) return null;
  const msgId = parts[parts.length - 1];
  if (!/^[A-Za-z][A-Za-z0-9_]{3,}$/.test(uname) || !/^\d+$/.test(msgId)) return null;
  return { chatId: `@${uname}`, messageId: Number(msgId) };
}

export async function executeDeleteOwnByLink(ownerChatId, linkText) {
  const parsed = parseTelegramMessageLink(linkText);
  if (!parsed) {
    await api.sendMessage({
      chat_id: ownerChatId,
      text: '⚠️ Valid Telegram message link bhejo (e.g. <code>https://t.me/c/1234567890/456</code>).',
      parse_mode: 'HTML',
    }).catch(() => {});
    return false;
  }
  try {
    await api.deleteMessage({ chat_id: parsed.chatId, message_id: parsed.messageId });
    await api.sendMessage({
      chat_id: ownerChatId,
      text: `✅ Deleted message <code>#${parsed.messageId}</code> in <code>${escapeHtml(String(parsed.chatId))}</code>!`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  } catch (e) {
    await api.sendMessage({
      chat_id: ownerChatId,
      text: `❌ Could not delete <code>#${parsed.messageId}</code>: ${escapeHtml(e?.message || 'Permission or age limit')}`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return false;
  }
}

export async function startDeleteOwnWizard(uid, chatId) {
  await kv.set(DELOWN_WIZ_KEY(uid), { ts: nowSec() }, { ttl: 300 }).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text: '⌫ <b>DELETE BOT MESSAGE BY LINK</b>\nMessage link paste karo (e.g. <code>https://t.me/c/.../123</code>) — ELISHA turant delete kar dega!\n<i>Cancel karne ke liye /canceldeleteown bhejo.</i>',
    parse_mode: 'HTML',
  }).catch(() => {});
}

// ==============================================================================
// 3. CUSTOM QUIET HOURS TIME INPUT (File #32: daymode_custom.py)
// ==============================================================================
export async function startCustomQuietTimeWizard(uid, chatId, targetChatId, mode) {
  await kv.set(QM_WIZ_KEY(uid), { targetChatId, mode, ts: nowSec() }, { ttl: 300 }).catch(() => {});
  const label = mode === 'night' ? '🌙 Night Mode' : '☀️ Class Mode';
  await api.sendMessage({
    chat_id: chatId,
    text: `✏️ <b>Set Custom ${label} IST Time</b>\nFormat mein time bhejo: <code>23:00 - 06:00</code> (24-hour IST)\n<i>Cancel karne ke liye /cancel bhejo.</i>`,
    parse_mode: 'HTML',
  }).catch(() => {});
}

export async function tryConsumePhase4Wizard(msg) {
  if (!msg || !msg.from?.id) return false;
  const uid = msg.from.id;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;

  const dWiz = await kv.get(DELOWN_WIZ_KEY(uid)).catch(() => null);
  if (dWiz) {
    await safeKvDel(DELOWN_WIZ_KEY(uid));
    await executeDeleteOwnByLink(msg.chat.id, raw);
    return true;
  }

  const qWiz = await kv.get(QM_WIZ_KEY(uid)).catch(() => null);
  if (qWiz && qWiz.targetChatId) {
    if (!await canApplySettingsInput(qWiz.targetChatId, uid, qWiz.mode === 'night' ? 'night_mode' : 'class_mode', qWiz.mode === 'night' ? 'Night Mode' : 'Class Mode')) {
      await safeKvDel(QM_WIZ_KEY(uid));
      return true;
    }
    await safeKvDel(QM_WIZ_KEY(uid));
    const m = raw.match(/(\d{1,2}):(\d{2})\s*(?:-|to|se)\s*(\d{1,2}):(\d{2})/i);
    if (!m) {
      await api.sendMessage({ chat_id: msg.chat.id, text: '⚠️ Invalid format. Example: <code>23:00 - 06:00</code>', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    const sMin = Math.min(1439, Number(m[1]) * 60 + Number(m[2]));
    const eMin = Math.min(1439, Number(m[3]) * 60 + Number(m[4]));
    const cid = Number(qWiz.targetChatId);
    const cur = (await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, cid)).get().catch(() => null)) || {
      chatId: cid, nightEnabled: false, nightStartMinute: 1380, nightEndMinute: 360, dayEnabled: false, dayStartMinute: 540, dayEndMinute: 1020,
    };
    const next = { ...cur, updatedAt: nowSec() };
    if (qWiz.mode === 'night') {
      next.nightStartMinute = sMin;
      next.nightEndMinute = eMin;
      next.nightEnabled = true;
    } else {
      next.dayStartMinute = sMin;
      next.dayEndMinute = eMin;
      next.dayEnabled = true;
    }
    await safeRun(db.insert(quietModeSettings).values(next).onConflictDoUpdate({ target: quietModeSettings.chatId, set: next }));
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `✅ Saved custom ${qWiz.mode === 'night' ? '🌙 Night Mode' : '☀️ Class Mode'} IST window: <code>${formatMinuteClock(sMin)} – ${formatMinuteClock(eMin)}</code> (ON 🟢)`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 4. INTERACTIVE `/dmreport` STUDIO & `/recoverstarts` (Files #37 & #38)
// ==============================================================================
export async function renderDmReportStudio(page = 0) {
  const perPage = 6;
  const [dmRow, inbox] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    kv.get('elisha:owner_dm_inbox').catch(() => null),
  ]);
  const list = Array.isArray(inbox) ? inbox : [];
  const totalPages = Math.max(1, Math.ceil(list.length / perPage));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = list.slice(pg * perPage, (pg + 1) * perPage);

  const lines = slice.map(
    (m, i) => `${pg * perPage + i + 1}. <b>${escapeHtml(safeSlice(m.name || 'User', 22))}</b> (<code>${m.uid}</code>): ${escapeHtml(safeSlice(m.text || '', 65))}`
  );
  const kb = [];
  for (const m of slice.slice(0, 4)) {
    kb.push([{ text: `💬 Reply ${safeSlice(m.name || String(m.uid), 20)}`, callback_data: `dmin:rep:${m.uid}` }]);
  }
  const nav = [];
  if (pg > 0) nav.push({ text: '◀ Prev', callback_data: `dmrep:p:${pg - 1}` });
  nav.push({ text: `📄 ${pg + 1}/${totalPages}`, callback_data: 'dmrep:noop' });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ▶', callback_data: `dmrep:p:${pg + 1}` });
  kb.push(nav);
  kb.push([
    { text: '🔍 DM Rescuer', callback_data: 'dmres:home' },
    { text: '🧹 Clear Log', callback_data: 'dmrep:clear' },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);

  return {
    text:
      '🕵️ <b>ELISHA DM REPORT &amp; FORENSIC ARCHIVE</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 👥 <b>Active DM Scholars:</b> <code>${Number(dmRow?.c || 0).toLocaleString('en-IN')}</code>\n` +
      `• 📥 <b>Logged DM Messages:</b> <code>${list.length}</code>\n\n` +
      (lines.length ? lines.join('\n') : '<i>No incoming member DMs logged yet.</i>'),
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderDmRescuerPanel(flash = '') {
  const [actRow, totRow] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM dm_contacts').catch(() => ({ c: 0 })),
  ]);
  return {
    text:
      '📡 <b>ELISHA DM START RESCUER PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🟢 <b>Active Reachable DM Scholars:</b> <code>${Number(actRow?.c || 0).toLocaleString('en-IN')}</code>\n` +
      `• 🗂️ <b>Total Tracked Contacts:</b> <code>${Number(totRow?.c || 0).toLocaleString('en-IN')}</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Every /start or private DM user is automatically synced into Serverless dm_contacts.</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: '🔄 Recount & Verify Pool', callback_data: 'dmres:scan' }],
        [{ text: '🕵️ Open DM Report Studio', callback_data: 'dmrep:p:0' }],
      ],
    },
  };
}

// ==============================================================================
// 5. NEET PCBZ DOUBT SOLVER INTERACTIVE ACTIONS (File #39: doubt_solver.py)
// ==============================================================================
export function buildDoubtSolverMarkup() {
  return {
    inline_keyboard: [
      [
        { text: '💡 Simplify', callback_data: 'doubt_solver:simplify' },
        { text: '⚡ Memory Trick', callback_data: 'doubt_solver:trick' },
      ],
      [
        { text: '📝 Practice MCQ', callback_data: 'doubt_solver:practice' },
        { text: '🔄 Regenerate', callback_data: 'doubt_solver:regenerate' },
        { text: '🗑', callback_data: 'doubt_solver:delete' },
      ],
    ],
  };
}

export async function cacheDoubtContext(chatId, msgId, prompt) {
  await kv.set(DOUBT_CACHE_KEY(chatId, msgId), { prompt: String(prompt || '').slice(0, 600) }, { ttl: 86400 }).catch(() => {});
}

export async function sendDoubtSolvedAnswer(chatId, prompt, userName, { threadId = 0, replyTo = 0 } = {}) {
  const res = await askElishaAi({ chatId, userName, prompt, mode: 'doubt', maxTokens: 700 });
  if (!res || !res.text) {
    await api.sendMessage({ chat_id: chatId, text: '⚠️ AI keys busy — try again in a few seconds.', ...(threadId ? { message_thread_id: threadId } : {}) }).catch(() => {});
    return null;
  }
  const sent = await api.sendMessage({
    chat_id: chatId,
    text: `🧠 <b>ELISHA DOUBT SOLVER</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(res.text, 3700))}\n\n<i>— ✨ ELISHA (${escapeHtml(res.provider)})</i>`,
    parse_mode: 'HTML',
    reply_markup: buildDoubtSolverMarkup(),
    ...(replyTo ? { reply_to_message_id: replyTo } : {}),
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => null);
  if (sent?.message_id) await cacheDoubtContext(chatId, sent.message_id, prompt);
  return sent;
}

// ==============================================================================
// 6. DRIP PRACTICE PRO CONFIG & SCHEDULER (File #40: drip_config.py)
// ==============================================================================
export async function renderDripPracticeStudio(selectedChatId = 0) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  if (!selectedChatId) {
    const kb = grpRows.slice(0, 14).map((g) => [
      { text: `${g.dripMode && g.dripMode !== 'off' ? '💧 ON' : '⚪ OFF'} — ${safeSlice(g.title || g.id, 26)}`, callback_data: `dripstop_group:${g.id}` },
    ]);
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'menu_quiz_generation' }]);
    return {
      text: '💧 <b>ELISHA DRIP PRACTICE STUDIO</b>\n━━━━━━━━━━━━━━━━━━\nSelect a group to Start, Stop, Change Subject, or Fire Next Drip MCQ:',
      reply_markup: { inline_keyboard: kb },
    };
  }
  const g = grpRows.find((x) => Number(x.id) === Number(selectedChatId));
  const mode = String(g?.dripMode || 'off');
  const active = mode !== 'off';
  const sub = (await getGroupSetting(selectedChatId, 'drip_subject', 'ALL')) || 'ALL';
  const autoPin = parseBoolSetting(await getGroupSetting(selectedChatId, 'drip_autopin', '0'), false);
  return {
    text:
      `💧 <b>DRIP PRACTICE — ${escapeHtml(g?.title || String(selectedChatId))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Status:</b> ${active ? '🟢 ACTIVE (every 20 min)' : '⚪ STOPPED'}\n` +
      `• <b>Subject Filter:</b> <code>${escapeHtml(sub)}</code>\n` +
      `• <b>Auto-Pin Polls:</b> ${autoPin ? '📌 ON' : '⚪ OFF'}\n` +
      `• <b>Target Topic:</b> <code>${g?.quizThreadId || 'General'}</code>`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: active ? '⏹️ Stop Drip' : '▶️ Start Drip', callback_data: `dripstop_action:${selectedChatId}:${active ? 'stop' : 'start'}` },
          { text: `🧬 Subject: ${sub}`, callback_data: `dripstop_action:${selectedChatId}:sub` },
        ],
        [
          { text: `📌 Auto-Pin: ${autoPin ? 'ON' : 'OFF'}`, callback_data: `dripstop_action:${selectedChatId}:pin` },
          { text: '⚡ Send Next Drip Now', callback_data: `dripstop_action:${selectedChatId}:now` },
        ],
        [{ text: '⬅️ All Groups', callback_data: 'dripstop_back' }],
      ],
    },
  };
}

function cleanLatexPlain(str) {
  return String(str || '')
    .replace(/\\[\[\]()]/g, '')
    .replace(/\$\$|\$/g, '')
    .replace(/\\times/g, '×')
    .replace(/\\cdot/g, '·')
    .replace(/\\rightarrow/g, '→')
    .replace(/\\pm/g, '±')
    .replace(/\\leq/g, '≤')
    .replace(/\\geq/g, '≥')
    .replace(/\\(?:quad|qquad|,|;|:)/g, ' ')
    .trim();
}

export async function fireDripPollWithExplain(chatId, threadId = 0, subject = 'ALL') {
  const q = await pickRandomQuestion({ subject: subject === 'ALL' ? '' : subject });
  if (!q) return false;
  const sent = await sendQuestionPoll(chatId, q, { threadId, prefixTag: '💧 DRIP' }).catch(() => null);
  const autoPin = parseBoolSetting(await getGroupSetting(chatId, 'drip_autopin', '0'), false);
  if (autoPin && sent?.message_id) {
    await api.pinChatMessage({ chat_id: chatId, message_id: sent.message_id, disable_notification: true }).catch(() => {});
  }
  await api.sendMessage({
    chat_id: chatId,
    text: `💧 <b>Drip Question #${q.id}</b> · <i>${escapeHtml(q.subject || 'NEET')}</i>`,
    parse_mode: 'HTML',
    reply_markup: {
      inline_keyboard: [[
        { text: '💡 AI Explanation', callback_data: `dripexp:${q.id}` },
        { text: '⏭ Next Drip', callback_data: `dripstop_action:${chatId}:now` },
      ]],
    },
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
  return true;
}

export async function tickDripPractice() {
  const ist = getIstParts();
  if (ist.minute % 20 !== 0) return;
  const grpRows = await db.select().from(groups).all().catch(() => []);
  for (const g of grpRows) {
    if (!g.dripMode || g.dripMode === 'off') continue;
    const sub = (await getGroupSetting(g.id, 'drip_subject', 'ALL')) || 'ALL';
    await fireDripPollWithExplain(g.id, g.quizThreadId || 0, sub);
  }
}

// ==============================================================================
// 7. PHASE 4 CALLBACK ROUTER (`cdstudio:`, `dmrep:`, `dmres:`, `doubt_solver:`, `dripstop_`, `qm:custom:`)
// ==============================================================================
export async function handlePhase4Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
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

  // Cached AI Drip Explanation (`dripexp:{qid}` — from drip_explanation.py!)
  if (data.startsWith('dripexp:')) {
    const qid = Number(data.split(':')[1] || 0);
    if (!qid) return true;
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '💡 Loading explanation...' }).catch(() => {});
    const cacheKey = `elisha:drip_exp:${qid}`;
    let expText = await kv.get(cacheKey).catch(() => null);
    if (!expText) {
      const q = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': qid }).catch(() => null);
      if (!q) return true;
      if (q.explanation && String(q.explanation).trim().length > 25) {
        expText = cleanLatexPlain(q.explanation);
      } else {
        const ai = await askElishaAi({
          chatId: cq.message.chat.id,
          userName: cq.from?.first_name || 'Student',
          prompt: `Give a crisp 4-line NCERT explanation (no LaTeX) for why Option ${q.correct_option} is correct: ${q.question_text} | A) ${q.option_a} B) ${q.option_b} C) ${q.option_c} D) ${q.option_d}`,
          mode: 'doubt',
          maxTokens: 320,
        });
        expText = cleanLatexPlain(ai?.text || `Correct option is ${q.correct_option}.`);
      }
      await kv.set(cacheKey, expText, { ttl: 86400 * 30 }).catch(() => {});
    }
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: `💡 <b>EXPLANATION — Question #${qid}</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(expText, 1200))}`,
      parse_mode: 'HTML',
      ...(cq.message?.message_thread_id ? { message_thread_id: cq.message.message_thread_id } : {}),
    }).catch(() => {});
    return true;
  }

  // Daily Countdown Studio
  if (data.startsWith('cdstudio:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const act = data.split(':')[1];
    const cfg = await loadCountdownCfg();
    if (act === 'tog') {
      cfg.enabled = !cfg.enabled;
      await kv.set(CD_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Post → ${cfg.enabled ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'time') {
      const times = ['06:00', '07:00', '08:00', '09:00', '21:00'];
      cfg.postTime = times[(times.indexOf(cfg.postTime) + 1) % times.length];
      await kv.set(CD_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Post time → ${cfg.postTime} IST` }).catch(() => {});
    } else if (act === 'exam') {
      if (cfg.examName.includes('NEET')) {
        cfg.examName = 'JEE Main 2027';
        cfg.targetDate = '2027-01-22';
      } else {
        cfg.examName = 'NEET UG 2027';
        cfg.targetDate = '2027-05-02';
      }
      await kv.set(CD_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Exam → ${cfg.examName}` }).catch(() => {});
    } else if (act === 'sendnow') {
      const n = await broadcastCountdownToGroups(cfg);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Posted countdown to ${n} group(s)!`, show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderCountdownStudio(true));
    return true;
  }

  // Custom Quiet Time wizard trigger (`qm:custom:{chatId}:{night|day}`)
  if (data.startsWith('qm:custom:')) {
    const [, , cidStr, mode] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await startCustomQuietTimeWizard(uid, cq.message.chat.id, cid, mode || 'night');
    return true;
  }

  // DM Report Studio (`dmrep:*`)
  if (data.startsWith('dmrep:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    if (parts[1] === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (parts[1] === 'clear') {
      await kv.set('elisha:owner_dm_inbox', []).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'DM Inbox log cleared 🧹' }).catch(() => {});
      await edit(await renderDmReportStudio(0));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderDmReportStudio(Number(parts[2] || 0)));
    return true;
  }

  // DM Start Rescuer (`dmres:*`)
  if (data.startsWith('dmres:')) {
    if (!owner) return true;
    const act = data.split(':')[1];
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: act === 'scan' ? 'Pool verified ✅' : '' }).catch(() => {});
    await edit(await renderDmRescuerPanel(act === 'scan' ? '✅ Verified active Serverless DM pool!' : ''));
    return true;
  }

  // Doubt Solver Interactive Buttons (`doubt_solver:*`)
  if (data.startsWith('doubt_solver:')) {
    const act = data.split(':')[1];
    const cid = cq.message.chat.id;
    const mid = cq.message.message_id;
    if (act === 'delete') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cid, message_id: mid }).catch(() => {});
      return true;
    }
    const ctx = await kv.get(DOUBT_CACHE_KEY(cid, mid)).catch(() => null);
    const origPrompt = ctx?.prompt || cq.message.text?.slice(0, 200) || 'NEET NCERT Concept';
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧠 Thinking...' }).catch(() => {});

    if (act === 'practice') {
      const q = await pickRandomQuestion({});
      if (q) await sendQuestionPoll(cid, q, { threadId: cq.message.message_thread_id || 0, prefixTag: '📝 PRACTICE' });
      return true;
    }
    const followPrompt =
      act === 'simplify'
        ? `Explain this in super simple 5-line beginner-friendly Hinglish with 1 everyday example: ${origPrompt}`
        : act === 'trick'
        ? `Give a crisp 3-line NEET memory trick / mnemonic / shortcut formula to remember: ${origPrompt}`
        : `Give a fresh, clear step-by-step NCERT solution for: ${origPrompt}`;
    const res = await askElishaAi({ chatId: cid, userName: cq.from?.first_name || 'Student', prompt: followPrompt, mode: 'doubt', maxTokens: 550 });
    if (res?.text) {
      await api.editMessageText({
        chat_id: cid,
        message_id: mid,
        text: `🧠 <b>ELISHA DOUBT SOLVER (${act.toUpperCase()})</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(res.text, 3700))}\n\n<i>— ✨ ELISHA (${escapeHtml(res.provider)})</i>`,
        parse_mode: 'HTML',
        reply_markup: buildDoubtSolverMarkup(),
      }).catch(() => {});
    }
    return true;
  }

  // Drip Practice Studio (`dripstop_*`)
  if (data === 'dripstop_back' || data.startsWith('dripstop_group:') || data.startsWith('dripstop_action:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (data === 'dripstop_back') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDripPracticeStudio(0));
      return true;
    }
    if (data.startsWith('dripstop_group:')) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDripPracticeStudio(Number(data.split(':')[1])));
      return true;
    }
    const [, cidStr, act] = data.split(':');
    const cid = Number(cidStr || 0);
    if (act === 'start' || act === 'stop') {
      await safeRun(db.update(groups).set({ dripMode: act === 'start' ? 'active' : 'off' }).where(eq(groups.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: act === 'start' ? '💧 Drip Started!' : '⏹️ Drip Stopped' }).catch(() => {});
      await edit(await renderDripPracticeStudio(cid));
    } else if (act === 'sub') {
      const subs = ['ALL', 'Biology', 'Physics', 'Chemistry'];
      const cur = (await getGroupSetting(cid, 'drip_subject', 'ALL')) || 'ALL';
      const nxt = subs[(subs.indexOf(cur) + 1) % subs.length];
      await setGroupSetting(cid, 'drip_subject', nxt);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Subject → ${nxt}` }).catch(() => {});
      await edit(await renderDripPracticeStudio(cid));
    } else if (act === 'pin') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'drip_autopin', '0'), false);
      await setGroupSetting(cid, 'drip_autopin', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Pin → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
      await edit(await renderDripPracticeStudio(cid));
    } else if (act === 'now') {
      const sub = (await getGroupSetting(cid, 'drip_subject', 'ALL')) || 'ALL';
      const ok = await fireDripPollWithExplain(cid, cq.message?.message_thread_id || 0, sub);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: ok ? '💧 Sent Drip MCQ + Explain!' : 'No question found', show_alert: true }).catch(() => {});
    }
    return true;
  }

  return false;
}

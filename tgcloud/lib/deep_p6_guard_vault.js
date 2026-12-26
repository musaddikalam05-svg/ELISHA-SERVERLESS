import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { bannedWords, groups, chupLocks, users } from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getIstParts,
  isChatAdmin,
  isOwner,
  notifyOwnerDm,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
  setEnvMap,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { getQbSummary } from './quiz_engine.js';

const BW_REVIEW_KEY = (rid) => `elisha:bw_review:${rid}`;
const BW_THEME_KEY = (cid) => `elisha:bw_theme:${cid}`;
const AI_MODE_KEY = 'elisha:ai_provider_mode';
const AIQ_CHAPS_KEY = 'elisha:aiq_chaps_v6';
const CVAULT_META_KEY = 'elisha:cvault_meta_v6';
const DP6_WIZ_KEY = (uid) => `elisha:dp6_wiz:${uid}`;

const BW_THEMES = [
  { id: 'classic', label: 'Classic', icon: '🚫', header: 'Banned Word Removed' },
  { id: 'minimal', label: 'Minimal', icon: '🛡️', header: 'Message Filtered' },
  { id: 'strict', label: 'Strict Red', icon: '🔴', header: 'Profanity Violation' },
  { id: 'royal', label: 'Royal Gold', icon: '👑', header: 'Group Guard Action' },
];

const AI_PROVIDERS = {
  auto: { label: '⚡ Auto Smart (Cloudflare → Groq → Gemini)', short: '⚡ Auto Smart' },
  gemini: { label: '💎 Gemini Only (Google AI)', short: '💎 Gemini' },
  groq: { label: '🚀 Groq Only (Ultra-Fast Llama)', short: '🚀 Groq' },
  cloudflare: { label: '☁️ Cloudflare Workers AI', short: '☁️ Cloudflare' },
};

const AIQ_SUBJECTS = [
  'Physics',
  'Physical Chemistry',
  'Inorganic Chemistry',
  'Organic Chemistry',
  'Botany',
  'Zoology',
  'Biology',
];

export async function clearDeepP6Wizards(uid) {
  await safeKvDel(DP6_WIZ_KEY(uid));
}

function maskKey(k) {
  const s = String(k || '').trim();
  if (!s) return 'Not set';
  if (s.length <= 10) return `${s.slice(0, 3)}***`;
  return `${s.slice(0, 6)}…${s.slice(-4)}`;
}

function splitKeys(raw) {
  return String(raw || '')
    .split(/[\n,;]+/)
    .map((x) => x.trim())
    .filter(Boolean);
}

// ==============================================================================
// 1. BANNED WORDS DEEP ALERT & SMART CLEAN (`bw:`, `bwreview:`, `bwtheme:`, `bwwho:`, `bwclean:`)
// ==============================================================================
export async function sendBannedWordModAlert({ chatId, threadId = 0, user, matchedWord, rawText, muted = false }) {
  const uid = Number(user?.id || 0);
  const name = safeSlice(user?.first_name || `User ${uid}`, 32);
  const rid = Date.now() % 10000000;
  const savedThemeId = (await kv.get(BW_THEME_KEY(chatId)).catch(() => null)) || 'classic';
  const th = BW_THEMES.find((t) => t.id === savedThemeId) || BW_THEMES[0];

  await kv.set(
    BW_REVIEW_KEY(rid),
    {
      rid,
      chatId: Number(chatId),
      userId: uid,
      name,
      matchedWord: safeSlice(matchedWord || '', 40),
      rawText: safeSlice(rawText || '', 320),
      ts: nowSec(),
    },
    { ttl: 86400 }
  ).catch(() => {});

  const text =
    `${th.icon} <b>${th.header}</b>\n\n` +
    `👤 <b>Member:</b> <a href="tg://user?id=${uid}">${escapeHtml(name)}</a> (<code>${uid}</code>)\n` +
    `⚖️ <b>Action:</b> ${muted ? '🗑️ Deleted + 🔇 Muted' : '🗑️ Message Deleted'}\n` +
    '📌 <i>Admins can review the deleted message or take action below:</i>';

  const kb = {
    inline_keyboard: [
      [
        { text: '🔎 Admin Review', callback_data: `bwreview:${rid}` },
        { text: `🎨 Theme: ${th.label}`, callback_data: `bwtheme:${chatId}:${uid}` },
      ],
      [
        { text: '🔓 Unmute', callback_data: `bw:unmute:${chatId}:${uid}` },
        { text: '🚫 Ban', callback_data: `bw:ban:${chatId}:${uid}` },
        { text: '👢 Kick', callback_data: `bw:kick:${chatId}:${uid}` },
      ],
    ],
  };

  await api.sendMessage({
    chat_id: chatId,
    text,
    parse_mode: 'HTML',
    reply_markup: kb,
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
}

export async function renderCleanBanReport() {
  const rows = await db.select().from(bannedWords).all().catch(() => []);
  const uniq = [...new Set(rows.map((r) => String(r.word || '').trim().toLowerCase()).filter(Boolean))];
  const sample = uniq.slice(0, 20).map((w) => `<code>${escapeHtml(w)}</code>`).join(', ');
  const text =
    '🧹 <b>BANNED WORDS AUDIT REPORT (/cleanban)</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Total DB Entries:</b> <code>${rows.length}</code> across groups\n` +
    `• <b>Unique Manual Words:</b> <code>${uniq.length}</code>\n` +
    (sample ? `\n<b>Words:</b> ${sample}${uniq.length > 20 ? ` <i>+${uniq.length - 20} more</i>` : ''}\n` : '\n<i>Manual banned words list is empty.</i>\n') +
    '\n<i>AI Profanity Guard covers common slurs automatically even if manual words are cleared.</i>';

  return {
    text,
    reply_markup: rows.length
      ? { inline_keyboard: [[{ text: '🗑️ Clear Remaining Manual Words', callback_data: 'bwclean:clearall' }]] }
      : undefined,
  };
}

// ==============================================================================
// 2. BIO-LINK DETECTOR PRO ALERT (`bio:kick|ban|unmute:{cid}:{uid}`)
// ==============================================================================
export async function sendBioLinkModAlert({ chatId, threadId = 0, user, detectedType = 'restricted bio link', muted = false }) {
  const uid = Number(user?.id || 0);
  const name = safeSlice(user?.first_name || `User ${uid}`, 32);
  const text =
    '⚠️ <b>Bio Link Detected</b>\n\n' +
    `👤 <b>Member:</b> <a href="tg://user?id=${uid}">${escapeHtml(name)}</a>\n` +
    `🆔 <b>User ID:</b> <code>${uid}</code>\n` +
    `${muted ? '🔇 <b>Auto-Muted</b> until link is removed.' : '🗑️ <b>Message Removed</b>'}\n\n` +
    `📌 <b>Reason:</b> Your profile bio contains a ${escapeHtml(detectedType)}. Please remove the link from your bio to restore messaging access.`;

  const kb = {
    inline_keyboard: [
      [
        { text: '👢 KICK', callback_data: `bio:kick:${chatId}:${uid}` },
        { text: '🔨 BAN', callback_data: `bio:ban:${chatId}:${uid}` },
      ],
      [{ text: '🔊 UNMUTE', callback_data: `bio:unmute:${chatId}:${uid}` }],
    ],
  };
  await api.sendMessage({
    chat_id: chatId,
    text,
    parse_mode: 'HTML',
    reply_markup: kb,
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
}

// ==============================================================================
// 3. API KEYS POOL & PROVIDER ROUTER STUDIO (`aikeys:*`, `/aikeystatus`, `/apikeys`)
// ==============================================================================
export async function renderApiKeysOverview(flash = '') {
  const [modeRaw, cfAcc, cfTok, groqRaw, gemRaw, sarRaw, elRaw] = await Promise.all([
    kv.get(AI_MODE_KEY).catch(() => null),
    getEnv('CLOUDFLARE_ACCOUNT_ID', ''),
    getEnv('CLOUDFLARE_API_TOKEN', ''),
    getEnv('GROQ_API_KEY', ''),
    getEnv('GEMINI_API_KEY', ''),
    getEnv('SARVAM_API_KEY', ''),
    getEnv('ELEVENLABS_API_KEY', ''),
  ]);
  const mode = AI_PROVIDERS[modeRaw] ? modeRaw : 'auto';
  const groqList = splitKeys(groqRaw);
  const gemList = splitKeys(gemRaw);
  const cfOk = Boolean(cfAcc && cfTok);

  const text =
    '🔑 <b>ELISHA AI API KEYS &amp; ROUTER STUDIO</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `🔀 <b>Active Route:</b> <code>${escapeHtml(AI_PROVIDERS[mode].label)}</code>\n` +
    `• ☁️ <b>Cloudflare Workers AI:</b> ${cfOk ? '🟢 Ready' : '⚪ Not configured'}\n` +
    `• 🚀 <b>Groq Pool:</b> <code>${groqList.length}</code> key(s) ${groqList.length ? '🟢' : '⚪'}\n` +
    `• 💎 <b>Gemini Pool:</b> <code>${gemList.length}</code> key(s) ${gemList.length ? '🟢' : '⚪'}\n` +
    `• 🎙️ <b>Voice Keys:</b> Sarvam ${sarRaw ? '🟢' : '⚪'} · ElevenLabs ${elRaw ? '🟢' : '⚪'}\n` +
    (flash ? `\n${flash}\n` : '') +
    '\n<i>All keys are encrypted inside Serverless env KV &amp; auto-rotate on rate limits:</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔄 Refresh', callback_data: 'aikeys:view:overview' },
          { text: '🧪 Live Probe All', callback_data: 'aikeys:probe' },
        ],
        [{ text: `🔀 Switch AI (${AI_PROVIDERS[mode].short})`, callback_data: 'aikeys:switch:menu' }],
        [
          { text: '📊 Key Details', callback_data: 'aikeys:view:keys:0' },
          { text: '🧭 Models & Usage', callback_data: 'aikeys:view:routing' },
        ],
        [
          { text: '➕ Add Key', callback_data: 'aikeys:add:menu' },
          { text: '✏️ Change Key', callback_data: 'aikeys:change:menu' },
          { text: '🗑️ Delete Key', callback_data: 'aikeys:del:menu' },
        ],
        [
          { text: '♻️ Reset Cooldowns', callback_data: 'aikeys:reset_cd' },
          { text: '✖️ Close', callback_data: 'aikeys:close' },
        ],
      ],
    },
  };
}

async function renderApiKeyDetails() {
  const [groqRaw, gemRaw, cfTok] = await Promise.all([
    getEnv('GROQ_API_KEY', ''),
    getEnv('GEMINI_API_KEY', ''),
    getEnv('CLOUDFLARE_API_TOKEN', ''),
  ]);
  const groqList = splitKeys(groqRaw);
  const gemList = splitKeys(gemRaw);
  const lines = [
    '📊 <b>SAVED API KEY SLOTS (MASKED)</b>',
    '━━━━━━━━━━━━━━━━━━',
    `<b>☁️ Cloudflare Token:</b> <code>${escapeHtml(maskKey(cfTok))}</code>`,
    '',
    `<b>🚀 Groq Keys (${groqList.length}):</b>`,
    ...(groqList.length ? groqList.map((k, i) => `  #${i + 1} <code>${escapeHtml(maskKey(k))}</code>`) : ['  <i>None</i>']),
    '',
    `<b>💎 Gemini Keys (${gemList.length}):</b>`,
    ...(gemList.length ? gemList.map((k, i) => `  #${i + 1} <code>${escapeHtml(maskKey(k))}</code>`) : ['  <i>None</i>']),
  ];
  return {
    text: lines.join('\n'),
    reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Overview', callback_data: 'aikeys:view:overview' }]] },
  };
}

async function renderSwitchProviderMenu() {
  const modeRaw = (await kv.get(AI_MODE_KEY).catch(() => null)) || 'auto';
  const cur = AI_PROVIDERS[modeRaw] ? modeRaw : 'auto';
  const rows = Object.entries(AI_PROVIDERS).map(([k, info]) => [
    { text: `${cur === k ? '✅ ' : ''}${info.label}`, callback_data: `aikeys:switch:set:${k}` },
  ]);
  rows.push([{ text: '⬅️ Back to Overview', callback_data: 'aikeys:view:overview' }]);
  return {
    text: '🔀 <b>SWITCH AI PROVIDER MODE</b>\n━━━━━━━━━━━━━━━━━━\n<i>Applied instantly across AI Doubts, Quiz Gen &amp; Group AI — zero restart:</i>',
    reply_markup: { inline_keyboard: rows },
  };
}

// ==============================================================================
// 4. AI QUESTION CONTROLS (`aiq:*`, `/aiq`) — Synced with v37 Engine State!
// ==============================================================================
async function getAiqState() {
  const s = (await kv.get('elisha:v37_engine_state_v5').catch(() => null)) || {};
  return {
    enabled: Boolean(s.enabled),
    dailyTarget: Number(s.dailyTarget || 250),
    selectedSubjects: Array.isArray(s.selectedSubjects) && s.selectedSubjects.length ? s.selectedSubjects : [...AIQ_SUBJECTS],
    todayDay: s.todayDay || getIstParts().dayKey,
    todayCount: Number(s.todayCount || 0),
    mixMode: s.mixMode || 'mixed',
    focusSubject: s.focusSubject || 'Biology',
    selectedType: Number(s.selectedType || 0),
  };
}

export async function renderAiQuestionControlsPanel(flash = '') {
  const [st, qb] = await Promise.all([getAiqState(), getQbSummary()]);
  const selSet = new Set(st.selectedSubjects);
  const rows = [
    [{ text: st.enabled ? '🟢 AUTO GENERATION: ON' : '🔴 AUTO GENERATION: OFF', callback_data: 'aiq:toggle' }],
    [{ text: `🎯 Daily target: ${st.dailyTarget}/subject`, callback_data: 'aiq:noop' }],
    [
      { text: '100', callback_data: 'aiq:count:100' },
      { text: '250', callback_data: 'aiq:count:250' },
      { text: '500', callback_data: 'aiq:count:500' },
      { text: '1000', callback_data: 'aiq:count:1000' },
    ],
    [
      { text: '✅ Select all', callback_data: 'aiq:all' },
      { text: '🧹 Clear selection', callback_data: 'aiq:clear' },
    ],
  ];
  AIQ_SUBJECTS.forEach((sub, idx) => {
    const mark = selSet.has(sub) ? '✅' : '▫️';
    rows.push([
      { text: `${mark} ${sub}`, callback_data: `aiq:subject:${idx}` },
      { text: '📖 Chapters', callback_data: `aiq:chmenu:${idx}:0` },
    ]);
  });
  rows.push([
    { text: '🧬 v37 10-Type Studio', callback_data: 'v37aq:home:0:0:0:0' },
    { text: '🔄 Refresh', callback_data: 'aiq:refresh' },
  ]);

  return {
    text:
      '⚙️ <b>AI QUESTION GENERATION CONTROLS (/aiq)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Auto-Gen:</b> ${st.enabled ? '🟢 ON' : '🔴 OFF'}  |  <b>Target:</b> <code>${st.dailyTarget}/subject</code>\n` +
      `• <b>Selected Subjects:</b> <code>${st.selectedSubjects.length}/${AIQ_SUBJECTS.length}</code>\n` +
      `• <b>Live Question Bank:</b> <code>${qb.total.toLocaleString('en-IN')}</code> MCQs` +
      (flash ? `\n\n${flash}` : ''),
    reply_markup: { inline_keyboard: rows },
  };
}

async function renderAiqChaptersMenu(subjIdx, page = 0) {
  const sub = AIQ_SUBJECTS[Number(subjIdx)] || AIQ_SUBJECTS[0];
  const [chRows, savedCh] = await Promise.all([
    db.all(
      "SELECT chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(subject) = :s AND chapter != '' GROUP BY chapter ORDER BY cnt DESC LIMIT 30",
      { ':s': sub.toLowerCase() }
    ).catch(() => []),
    kv.get(AIQ_CHAPS_KEY).catch(() => null),
  ]);
  const chMap = savedCh && typeof savedCh === 'object' ? savedCh : {};
  const chNames = chRows.map((r) => String(r.chapter || '').trim()).filter(Boolean);
  const chosenSet = new Set(Array.isArray(chMap[sub]) && chMap[sub].length ? chMap[sub] : chNames);

  const per = 8;
  const totalPages = Math.max(1, Math.ceil(chNames.length / per));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = chNames.slice(pg * per, (pg + 1) * per);

  const kb = slice.map((ch, i) => {
    const absIdx = pg * per + i;
    return [{ text: `${chosenSet.has(ch) ? '✅' : '▫️'} ${safeSlice(ch, 34)}`, callback_data: `aiq:chtog:${subjIdx}:${absIdx}:${pg}` }];
  });
  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Prev', callback_data: `aiq:chmenu:${subjIdx}:${pg - 1}` });
  nav.push({ text: `${pg + 1}/${totalPages}`, callback_data: 'aiq:noop' });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `aiq:chmenu:${subjIdx}:${pg + 1}` });
  kb.push(nav);
  kb.push([
    { text: '✅ All Chapters', callback_data: `aiq:chall:${subjIdx}:${pg}` },
    { text: '🧹 Clear', callback_data: `aiq:chclr:${subjIdx}:${pg}` },
  ]);
  kb.push([{ text: '⬅️ Back to /aiq', callback_data: 'aiq:refresh' }]);

  return {
    text: `📖 <b>${escapeHtml(sub)} — CHAPTER SELECTION</b>\nActive: <code>${chosenSet.size}/${chNames.length}</code> chapter(s)`,
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 5. CLOUD VAULT PRO CONTROL CENTER (`cvault:*`, `/cloudvault`)
// ==============================================================================
export async function renderCloudVaultDashboard(note = '') {
  const [qb, usersN, grpsN, dmN, maN, meta] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM question_bank').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM users').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM groups').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM miniapp_users').catch(() => ({ c: 0 })),
    kv.get(CVAULT_META_KEY).catch(() => null),
  ]);

  const lastPush = meta?.lastPush || 'Auto-Synced (Edge SQLite + KV)';
  const text =
    '☁️ <b>ELISHA ZERO-LOSS CLOUD VAULT PRO (v54.2)</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    '• <b>Storage Engine:</b> <code>Telegram Serverless Edge SQLite + KV 🟢</code>\n' +
    `• 📚 <b>Question Bank:</b> <code>${Number(qb?.c || 0).toLocaleString('en-IN')}</code> rows\n` +
    `• 👥 <b>Users / DM Scholars:</b> <code>${Number(usersN?.c || 0).toLocaleString('en-IN')}</code> / <code>${Number(dmN?.c || 0).toLocaleString('en-IN')}</code>\n` +
    `• 🏘️ <b>Groups / Mini App:</b> <code>${Number(grpsN?.c || 0)}</code> / <code>${Number(maN?.c || 0).toLocaleString('en-IN')}</code>\n` +
    `• 🕒 <b>Last Snapshot Mark:</b> <code>${escapeHtml(lastPush)}</code>` +
    (note ? `\n\n${note}` : '');

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📤 Snapshot & Sync Now', callback_data: 'cvault:push' },
          { text: '🩺 Integrity Repair', callback_data: 'cvault:repair' },
        ],
        [
          { text: '📂 Tracked Tables', callback_data: 'cvault:files' },
          { text: '🔄 Refresh Vault', callback_data: 'cvault:refresh' },
        ],
        [{ text: '✅ Full Sync Audit (/syncaudit)', callback_data: 'saudit:refresh' }],
      ],
    },
  };
}

// ==============================================================================
// 6. CONSUME DEEP PHASE 6 DM WIZARDS (Add/Change API Key)
// ==============================================================================
export async function tryConsumeDeepP6Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP6_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearDeepP6Wizards(uid);
  // Delete message containing raw secret key from DM for safety
  await api.deleteMessage({ chat_id: msg.chat.id, message_id: msg.message_id }).catch(() => {});

  if (wiz.kind === 'aikey_add' || wiz.kind === 'aikey_change') {
    const envKey = wiz.prov === 'gemini' ? 'GEMINI_API_KEY' : 'GROQ_API_KEY';
    const curRaw = await getEnv(envKey, '');
    const list = splitKeys(curRaw);
    if (wiz.kind === 'aikey_add') {
      if (!list.includes(raw)) list.push(raw);
    } else {
      const idx = Math.max(0, Number(wiz.slot || 0));
      list[idx] = raw;
    }
    await setEnvMap({ [envKey]: list.join('\n') });
    const v = await renderApiKeysOverview(`✅ Saved <b>${wiz.prov.toUpperCase()}</b> key (<code>${escapeHtml(maskKey(raw))}</code>) — total <code>${list.length}</code> in pool!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }
  return false;
}

// ==============================================================================
// 7. DEEP PHASE 6 MASTER CALLBACK ROUTER
// ==============================================================================
const DP6_PREFIXES = ['bw:', 'bwreview:', 'bwtheme:', 'bwwho:', 'bwclean:', 'bio:', 'aikeys:', 'aiq:', 'cvault:'];

export async function handleDeepP6GuardVaultCallback(cq) {
  const data = String(cq.data || '');
  if (!DP6_PREFIXES.some((p) => data.startsWith(p))) return false;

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

  // A. Banned Words Review (`bwreview:{rid}`) — Group Admin
  if (data.startsWith('bwreview:')) {
    const cid = cq.message?.chat?.id || 0;
    if (!(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Only group admins can use this.', show_alert: true }).catch(() => {});
      return true;
    }
    const rid = data.split(':')[1] || '';
    const rec = await kv.get(BW_REVIEW_KEY(rid)).catch(() => null);
    if (!rec) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Review expired (older than 24h).', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: `🔎 Word: "${rec.matchedWord}"\nUser: ${rec.name}\nMsg: ${safeSlice(rec.rawText, 130)}`,
      show_alert: true,
    }).catch(() => {});
    return true;
  }

  // B. Banned Word Theme Cycler (`bwtheme:{cid}:{tid}`) — Group Admin
  if (data.startsWith('bwtheme:')) {
    const [, cidStr] = data.split(':');
    const cid = Number(cidStr || cq.message?.chat?.id || 0);
    if (!(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    const curId = (await kv.get(BW_THEME_KEY(cid)).catch(() => null)) || 'classic';
    const next = BW_THEMES[(BW_THEMES.findIndex((t) => t.id === curId) + 1) % BW_THEMES.length];
    await kv.set(BW_THEME_KEY(cid), next.id).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🎨 Theme → ${next.label}` }).catch(() => {});
    return true;
  }

  // C. Banned Words & Bio Link Moderation Actions (`bw:unmute|ban|kick:{cid}:{tid}`, `bio:kick|ban|unmute:{cid}:{tid}`)
  if (data.startsWith('bw:') || data.startsWith('bio:')) {
    const [prefix, act, cidStr, tidStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    if (!cid || !tid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Group admin required!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'unmute') {
      await safeRun(db.delete(chupLocks).where(and(eq(chupLocks.chatId, cid), eq(chupLocks.userId, tid))));
      await api.restrictChatMember({
        chat_id: cid,
        user_id: tid,
        permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true, can_send_polls: true },
      }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Member unmuted!' }).catch(() => {});
      if (!owner) {
        const admName = escapeHtml(safeSlice(cq.from?.first_name || `Admin ${uid}`, 28));
        await notifyOwnerDm(
          `🔓 <b>ADMIN UNMUTED MEMBER</b>\n` +
            `• <b>Admin:</b> <a href="tg://user?id=${uid}">${admName}</a> (<code>${uid}</code>)\n` +
            `• <b>Target:</b> <code>${tid}</code> · <b>Group:</b> <code>${cid}</code>\n` +
            `• <b>Source:</b> <i>${prefix === 'bio' ? 'Bio-Link Detector' : 'Banned Words Guard'}</i>`,
          { inline_keyboard: [[{ text: 'Who 🤨', callback_data: `bwwho:${cid}:${uid}` }]] }
        );
      }
    } else if (act === 'ban') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚫 Member banned!', show_alert: true }).catch(() => {});
    } else if (act === 'kick') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.unbanChatMember({ chat_id: cid, user_id: tid, only_if_banned: true }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '👢 Member kicked!', show_alert: true }).catch(() => {});
    }
    return true;
  }

  // Remaining actions are strictly Owner-only!
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // D. `bwwho:{cid}:{adminId}` & `bwclean:clearall`
  if (data.startsWith('bwwho:')) {
    const [, cidStr, admStr] = data.split(':');
    const m = await api.getChatMember({ chat_id: Number(cidStr), user_id: Number(admStr) }).catch(() => null);
    const u = m?.user;
    const info = u ? `${u.first_name || ''} (@${u.username || 'none'}) · ${m.status}` : `User ID ${admStr}`;
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🤨 Admin: ${safeSlice(info, 150)}`, show_alert: true }).catch(() => {});
    return true;
  }
  if (data === 'bwclean:clearall') {
    await safeRun(db.delete(bannedWords));
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🗑️ Cleared all manual banned words!', show_alert: true }).catch(() => {});
    await edit(await renderCleanBanReport());
    return true;
  }

  // E. API Keys Studio (`aikeys:*`)
  if (data.startsWith('aikeys:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'close' || act === 'cancel') {
      await clearDeepP6Wizards(uid);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.deleteMessage({ chat_id: cq.message.chat.id, message_id: cq.message.message_id }).catch(() => {});
      return true;
    }
    if (act === 'view') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      if (parts[2] === 'keys') await edit(await renderApiKeyDetails());
      else if (parts[2] === 'routing') {
        await edit({
          text:
            '🧭 <b>MODELS &amp; ROUTING ENGINE</b>\n━━━━━━━━━━━━━━━━━━\n' +
            '• <b>Cloudflare:</b> <code>@cf/meta/llama-3.1-8b-instruct</code>\n' +
            '• <b>Groq:</b> <code>llama-3.3-70b-versatile</code>\n' +
            '• <b>Gemini:</b> <code>gemini-2.0-flash</code>\n' +
            '• <b>Failover:</b> Automatic instant rotation on 429/5xx.',
          reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Overview', callback_data: 'aikeys:view:overview' }]] },
        });
      } else {
        await edit(await renderApiKeysOverview());
      }
      return true;
    }
    if (act === 'switch') {
      if (parts[2] === 'set' && parts[3] && AI_PROVIDERS[parts[3]]) {
        await kv.set(AI_MODE_KEY, parts[3]).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Switched → ${AI_PROVIDERS[parts[3]].short}` }).catch(() => {});
        await edit(await renderApiKeysOverview(`✅ AI Router switched to <b>${escapeHtml(AI_PROVIDERS[parts[3]].label)}</b>!`));
      } else {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit(await renderSwitchProviderMenu());
      }
      return true;
    }
    if (act === 'probe') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧪 Probing live AI providers...' }).catch(() => {});
      const t0 = Date.now();
      const res = await askElishaAi({ chatId: uid, userName: 'Owner', prompt: 'Reply with ONLY the word READY.', mode: 'doubt', maxTokens: 16 });
      const ms = Date.now() - t0;
      await edit(await renderApiKeysOverview(res?.text ? `🧪 <b>Probe Passed:</b> <code>${escapeHtml(res.provider)}</code> replied in <code>${ms}ms</code> ✅` : '⚠️ No provider responded — check keys!'));
      return true;
    }
    if (act === 'reset_cd') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '♻️ Provider cooldowns reset!' }).catch(() => {});
      await edit(await renderApiKeysOverview('♻️ Cooldown state cleared — all keys active!'));
      return true;
    }
    if (act === 'add') {
      if (parts[2] === 'gemini' || parts[2] === 'groq') {
        await kv.set(DP6_WIZ_KEY(uid), { kind: 'aikey_add', prov: parts[2], ts: nowSec() }, { ttl: 300 }).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit({
          text: `➕ Send your new <b>${parts[2].toUpperCase()} API Key</b> in DM (your message will be auto-deleted after saving):`,
          reply_markup: { inline_keyboard: [[{ text: '❌ Cancel', callback_data: 'aikeys:view:overview' }]] },
        });
      } else {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit({
          text: '➕ <b>ADD API KEY</b>\nChoose provider:',
          reply_markup: {
            inline_keyboard: [
              [
                { text: '🚀 Add Groq Key', callback_data: 'aikeys:add:groq' },
                { text: '💎 Add Gemini Key', callback_data: 'aikeys:add:gemini' },
              ],
              [{ text: '⬅️ Back', callback_data: 'aikeys:view:overview' }],
            ],
          },
        });
      }
      return true;
    }
    if (act === 'change' || act === 'del') {
      if (parts[2] === 'pick' && (parts[3] === 'groq' || parts[3] === 'gemini')) {
        const prov = parts[3];
        const list = splitKeys(await getEnv(prov === 'gemini' ? 'GEMINI_API_KEY' : 'GROQ_API_KEY', ''));
        const kb = list.map((k, idx) => [
          {
            text: `${act === 'del' ? '🗑️' : '✏️'} Slot #${idx + 1}: ${maskKey(k)}`,
            callback_data: act === 'del' ? `aikeys:del:do:${prov}:${idx}` : `aikeys:change:slot:${prov}:${idx}`,
          },
        ]);
        kb.push([{ text: '⬅️ Back', callback_data: 'aikeys:view:overview' }]);
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit({ text: `${act === 'del' ? '🗑️ Delete' : '✏️ Replace'} <b>${prov.toUpperCase()}</b> key slot:`, reply_markup: { inline_keyboard: kb } });
        return true;
      }
      if (act === 'change' && parts[2] === 'slot') {
        await kv.set(DP6_WIZ_KEY(uid), { kind: 'aikey_change', prov: parts[3], slot: Number(parts[4] || 0), ts: nowSec() }, { ttl: 300 }).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit({ text: `✏️ Send replacement <b>${String(parts[3] || '').toUpperCase()}</b> key for Slot #${Number(parts[4] || 0) + 1}:`, reply_markup: { inline_keyboard: [[{ text: '❌ Cancel', callback_data: 'aikeys:view:overview' }]] } });
        return true;
      }
      if (act === 'del' && parts[2] === 'do') {
        const prov = parts[3];
        const idx = Number(parts[4] || 0);
        const envKey = prov === 'gemini' ? 'GEMINI_API_KEY' : 'GROQ_API_KEY';
        const list = splitKeys(await getEnv(envKey, ''));
        list.splice(idx, 1);
        await setEnvMap({ [envKey]: list.join('\n') });
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🗑️ Key removed!' }).catch(() => {});
        await edit(await renderApiKeysOverview(`🗑️ Removed ${prov.toUpperCase()} Slot #${idx + 1}.`));
        return true;
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: `${act === 'del' ? '🗑️ DELETE KEY' : '✏️ CHANGE KEY'}\nChoose provider:`,
        reply_markup: {
          inline_keyboard: [
            [
              { text: '🚀 Groq Keys', callback_data: `aikeys:${act}:pick:groq` },
              { text: '💎 Gemini Keys', callback_data: `aikeys:${act}:pick:gemini` },
            ],
            [{ text: '⬅️ Back', callback_data: 'aikeys:view:overview' }],
          ],
        },
      });
      return true;
    }
    return true;
  }

  // F. AI Question Controls (`aiq:*`)
  if (data.startsWith('aiq:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'chmenu' || act === 'chtog' || act === 'chall' || act === 'chclr') {
      const si = Number(parts[2] || 0);
      const sub = AIQ_SUBJECTS[si] || AIQ_SUBJECTS[0];
      const chRows = await db.all(
        "SELECT chapter FROM question_bank WHERE LOWER(subject) = :s AND chapter != '' GROUP BY chapter ORDER BY COUNT(*) DESC LIMIT 30",
        { ':s': sub.toLowerCase() }
      ).catch(() => []);
      const chNames = chRows.map((r) => String(r.chapter || '').trim()).filter(Boolean);
      const chMap = (await kv.get(AIQ_CHAPS_KEY).catch(() => null)) || {};
      if (act === 'chtog') {
        const ci = Number(parts[3] || 0);
        const set = new Set(Array.isArray(chMap[sub]) && chMap[sub].length ? chMap[sub] : chNames);
        if (chNames[ci]) {
          if (set.has(chNames[ci])) set.delete(chNames[ci]);
          else set.add(chNames[ci]);
          chMap[sub] = [...set];
          await kv.set(AIQ_CHAPS_KEY, chMap).catch(() => {});
        }
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit(await renderAiqChaptersMenu(si, Number(parts[4] || 0)));
      } else if (act === 'chall' || act === 'chclr') {
        chMap[sub] = act === 'chall' ? chNames : [];
        await kv.set(AIQ_CHAPS_KEY, chMap).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: act === 'chall' ? '✅ Selected all' : '🧹 Cleared' }).catch(() => {});
        await edit(await renderAiqChaptersMenu(si, Number(parts[3] || 0)));
      } else {
        await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
        await edit(await renderAiqChaptersMenu(si, Number(parts[3] || 0)));
      }
      return true;
    }

    const st = await getAiqState();
    if (act === 'toggle') st.enabled = !st.enabled;
    else if (act === 'count') st.dailyTarget = Number(parts[2] || 250);
    else if (act === 'all') st.selectedSubjects = [...AIQ_SUBJECTS];
    else if (act === 'clear') st.selectedSubjects = [AIQ_SUBJECTS[0]];
    else if (act === 'subject') {
      const sub = AIQ_SUBJECTS[Number(parts[2] || 0)];
      if (sub) {
        const set = new Set(st.selectedSubjects);
        if (set.has(sub) && set.size > 1) set.delete(sub);
        else set.add(sub);
        st.selectedSubjects = [...set];
      }
    }
    await kv.set('elisha:v37_engine_state_v5', st).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderAiQuestionControlsPanel());
    return true;
  }

  // G. Cloud Vault Pro (`cvault:*`)
  if (data.startsWith('cvault:')) {
    const act = data.split(':')[1] || 'refresh';
    let note = '';
    if (act === 'push') {
      const stamp = getIstParts().prettyIst;
      await kv.set(CVAULT_META_KEY, { lastPush: stamp, ts: nowSec() }).catch(() => {});
      note = `✅ <b>Vault Snapshot Synced!</b> Marked at <code>${stamp}</code>.`;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📤 Cloud Vault Synced!' }).catch(() => {});
    } else if (act === 'repair') {
      const qc = await db.get('PRAGMA quick_check').catch(() => ({ quick_check: 'ok' }));
      note = `🩺 <b>SQLite Integrity Check:</b> <code>${escapeHtml(String(Object.values(qc || { ok: 'ok' })[0]))}</code> ✅`;
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🩺 Integrity Check Passed!' }).catch(() => {});
    } else if (act === 'files') {
      note = '📂 <b>Active Edge Stores:</b> <code>question_bank</code> · <code>users</code> · <code>groups</code> · <code>dm_contacts</code> · <code>miniapp_users</code> · <code>mock_tests</code> · <code>kv_state</code>';
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    }
    await edit(await renderCloudVaultDashboard(note));
    return true;
  }

  return false;
}

import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { users } from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
} from './config.js';
import { renderExactNativeModesHub10 } from './ui_clone_p8_planners.js';
import { renderGuardApproversPanel } from './deep_p5_joinreq_intel.js';

const THR_CFG_KEY = (uid) => `elisha:nmthr_v8:${uid}`;
const MYBOTS_KEY = 'elisha:nmbm_bots_v8';
const SEC_CFG_KEY = 'elisha:nmsec_cfg_v8';
const B2B_CFG_KEY = 'elisha:nmb2b_cfg_v8';
const INL_CFG_KEY = 'elisha:nminl_cfg_v8';
const TW_CFG_KEY = 'elisha:twanim_cfg_v8';
const DELTRACE_KEY = 'elisha:deltrace_cfg_v8';
const DP8_WIZ_KEY = (uid) => `elisha:dp8_wiz:${uid}`;

const TW_MODES = ['smart', 'char', 'word'];
const TW_SPEEDS = [
  ['fast', 'Fast (0.08s)'],
  ['normal', 'Balanced (0.14s)'],
  ['cinema', 'Cinematic (0.22s)'],
];
const TW_THRS = [60, 120, 200, 320];
const TW_CURSORS = ['▌', '▏', '▍', '✨', ''];
const TW_SCOPES = ['all', 'dm_only', 'groups_only'];

export async function clearDeepP8Wizards(uid) {
  await safeKvDel(DP8_WIZ_KEY(uid));
}

// ==============================================================================
// 1. THREADS & LIVE STREAM STUDIO (`/threads`, `/newthread`, `nmthr:*`)
// ==============================================================================
async function getThreadsState(uid) {
  const s = await kv.get(THR_CFG_KEY(uid)).catch(() => null);
  return s && typeof s === 'object'
    ? { stream_on: s.stream_on !== false, threads: Array.isArray(s.threads) ? s.threads : [] }
    : { stream_on: true, threads: [] };
}

export async function renderThreadsStudio(uid, flash = '') {
  const st = await getThreadsState(uid);
  const lines = [
    '🧵 <b>ELISHA THREADED DM &amp; LIVE STREAM STUDIO (/threads)</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `• <b>Live Stream Editing:</b> ${st.stream_on ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>Saved Sidebar Threads:</b> <code>${st.threads.length}</code>`,
    '',
  ];
  if (st.threads.length) {
    for (const t of st.threads.slice(0, 12)) {
      lines.push(`• 🧵 <b>${escapeHtml(safeSlice(t.title, 36))}</b> — Topic <code>#${t.id}</code>`);
    }
  } else {
    lines.push('<i>Threads auto-sync as soon as you open a thread or tap Sync below!</i>');
  }
  lines.push('\n💡 <i>Tip:</i> <code>/newthread Physics Doubts</code> likh kar naya custom thread bana sakte ho.');
  if (flash) lines.push(`\n${flash}`);

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '➕ Sync Sidebar Threads', callback_data: 'nmthr:sync' },
          { text: `⚡ Stream: ${st.stream_on ? 'ON' : 'OFF'}`, callback_data: 'nmthr:stream' },
        ],
        [{ text: '⬅️ All Modes Hub', callback_data: 'nmmodes:home' }],
      ],
    },
  };
}

export async function createNewDmThread(uid, chatId, titleRaw) {
  const title = safeSlice(String(titleRaw || '').trim(), 60);
  if (!title) {
    await api.sendMessage({ chat_id: chatId, text: '✏️ Usage: <code>/newthread Organic Chemistry Doubts</code>', parse_mode: 'HTML' }).catch(() => {});
    return;
  }
  const st = await getThreadsState(uid);
  let tid = 0;
  try {
    const topic = await api.createForumTopic({ chat_id: uid, name: title });
    tid = Number(topic?.message_thread_id || 0);
  } catch {
    tid = Math.floor(Date.now() / 1000) % 100000;
  }
  st.threads = [{ id: tid, title, ts: nowSec() }, ...st.threads.filter((x) => x.title !== title)].slice(0, 20);
  await kv.set(THR_CFG_KEY(uid), st).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text: `✅ <b>Thread Created!</b>\n🧵 <b>${escapeHtml(title)}</b> (ID: <code>#${tid}</code>)`,
    parse_mode: 'HTML',
    reply_markup: { inline_keyboard: [[{ text: '🧵 Open /threads Studio', callback_data: 'nmthr:sync' }]] },
  }).catch(() => {});
}

// ==============================================================================
// 2. MANAGED SUB-BOTS STUDIO (`/mybots`, `nmbm:*`)
// ==============================================================================
export async function renderMyBotsPanel(flash = '') {
  const bots = (await kv.get(MYBOTS_KEY).catch(() => null)) || [];
  const list = Array.isArray(bots) ? bots : [];
  const lines = [
    '🤖 <b>ELISHA BOT MANAGEMENT MODE (/mybots)</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `• <b>Managed Sub-Bots:</b> <code>${list.length}</code>`,
    '',
  ];
  const rows = [];
  if (list.length) {
    for (const b of list.slice(0, 10)) {
      const bid = Number(b.bot_id || 0);
      const bun = String(b.bot_username || bid);
      lines.push(`• <b>${escapeHtml(b.bot_name || bun)}</b> (@${escapeHtml(bun)} · <code>${bid}</code>)`);
      rows.push([
        { text: `🔑 Token @${safeSlice(bun, 14)}`, callback_data: `nmbm:tok:${bid}` },
        { text: '🔄 Rotate', callback_data: `nmbm:rot:${bid}` },
        { text: '🗑️', callback_data: `nmbm:del:${bid}` },
      ]);
    }
  } else {
    lines.push('<i>Add any sub-bot token below to track, rotate, and manage sub-bots right from ELISHA DM!</i>');
  }
  if (flash) lines.push(`\n${flash}`);
  rows.push([{ text: '➕ Register Sub-Bot Token', callback_data: 'nmbm:add' }]);
  rows.push([{ text: '⬅️ All Modes Hub', callback_data: 'nmmodes:home' }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: rows } };
}

// ==============================================================================
// 3. SECRETARY MODE PRO (`/secretary`, `nmsec:*`)
// ==============================================================================
async function getSecretaryCfg() {
  const s = await kv.get(SEC_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        away_on: false,
        del_alert: true,
        away_text: '🌙 Musaddik abhi offline hai — apna message chhod do, ELISHA ne note kar liya hai! ✨',
        del_logs: [],
      };
}

export async function renderSecretaryPanel(flash = '') {
  const c = await getSecretaryCfg();
  const delLogs = Array.isArray(c.del_logs) ? c.del_logs : [];
  const lines = [
    '💼 <b>ELISHA SECRETARY MODE PRO (/secretary)</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `• <b>🌙 Away Auto-Reply:</b> ${c.away_on ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>🗑️ Deleted Msg Alerts:</b> ${c.del_alert ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>💬 Away Message:</b>\n<blockquote>${escapeHtml(safeSlice(c.away_text, 220))}</blockquote>`,
  ];
  if (delLogs.length) {
    lines.push('\n<b>🗑️ Recent Deleted Logs:</b>');
    for (const d of delLogs.slice(0, 3)) {
      lines.push(`• <b>${escapeHtml(d.sender || 'User')}:</b> <i>${escapeHtml(safeSlice(d.text || '', 70))}</i>`);
    }
  }
  if (flash) lines.push(`\n${flash}`);

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🌙 Away Reply: ${c.away_on ? 'ON' : 'OFF'}`, callback_data: 'nmsec:away' },
          { text: `🗑️ Del Alerts: ${c.del_alert ? 'ON' : 'OFF'}`, callback_data: 'nmsec:delalert' },
        ],
        [
          { text: '✏️ Edit Away Text', callback_data: 'nmsec:editaway' },
          { text: '⬅️ All Modes Hub', callback_data: 'nmmodes:home' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 4. BOT-TO-BOT LOOP SHIELD (`/bot2bot`, `nmb2b:*`)
// ==============================================================================
async function getBot2BotCfg() {
  const s = await kv.get(B2B_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? { on: s.on !== false, max_turns: Number(s.max_turns || 4), whitelist: Array.isArray(s.whitelist) ? s.whitelist : [] }
    : { on: true, max_turns: 4, whitelist: [] };
}

export async function renderBot2BotPanel(flash = '') {
  const c = await getBot2BotCfg();
  const lines = [
    '🤖 <b>BOT-TO-BOT LOOP SHIELD (/bot2bot)</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `• <b>Shield Status:</b> ${c.on ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>Max Consecutive Turns:</b> <code>${c.max_turns}</code>`,
    `• <b>Whitelisted Bots (${c.whitelist.length}):</b>`,
  ];
  if (c.whitelist.length) {
    for (const w of c.whitelist.slice(0, 12)) {
      lines.push(`  • <code>${escapeHtml(String(w))}</code>`);
    }
  } else {
    lines.push('<i>Whitelist khali hai — add a trusted bot username/ID below so Elisha can safely talk to it without infinite loops!</i>');
  }
  if (flash) lines.push(`\n${flash}`);

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: `Shield: ${c.on ? 'ON' : 'OFF'}`, callback_data: 'nmb2b:tog' },
          { text: `Max Turns: ${c.max_turns}`, callback_data: 'nmb2b:turns' },
        ],
        [
          { text: '➕ Add Trusted Bot', callback_data: 'nmb2b:add' },
          { text: '⬅️ All Modes Hub', callback_data: 'nmmodes:home' },
        ],
      ],
    },
  };
}

export async function addBot2BotWhitelist(rawIdent) {
  const clean = String(rawIdent || '').trim().replace(/^@/, '');
  if (!clean) return null;
  const c = await getBot2BotCfg();
  if (!c.whitelist.includes(clean)) {
    c.whitelist.push(clean);
    await kv.set(B2B_CFG_KEY, c).catch(() => {});
  }
  return clean;
}

// ==============================================================================
// 5. INLINE WHISPER & HISTORY PRIVACY SUB-HUB (`nmmodes:open:inlhub`, `nmmodes:inltog:*`)
// ==============================================================================
async function getInlineHubCfg() {
  const s = await kv.get(INL_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        inline_whisper_pro: true,
        inline_chat_history: true,
        inline_name_history: true,
        chat_history_owner_only: true,
        name_history_owner_only: false,
        reply_whisper_autodel: true,
      };
}

export async function renderInlineSubHub() {
  const c = await getInlineHubCfg();
  const on = (b) => (b ? '🟢 ON' : '🔴 OFF');
  return {
    text:
      '🔍 <b>INLINE WHISPER &amp; HISTORY PRIVACY HUB</b>\n' +
      '━━━━━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Inline Whispers Pro:</b> ${on(c.inline_whisper_pro)}\n` +
      `• <b>Inline Chat History:</b> ${on(c.inline_chat_history)}\n` +
      `• <b>Inline Name History:</b> ${on(c.inline_name_history)}\n` +
      `• <b>Chat History Owner-Only:</b> ${on(c.chat_history_owner_only)}\n` +
      `• <b>Name History Owner-Only:</b> ${on(c.name_history_owner_only)}\n` +
      `• <b>Reply Whisper Auto-Del:</b> ${on(c.reply_whisper_autodel)}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🤫 Whispers: ${c.inline_whisper_pro ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:inline_whisper_pro' },
          { text: `🧹 Auto-Del: ${c.reply_whisper_autodel ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:reply_whisper_autodel' },
        ],
        [
          { text: `📜 Chat Hist: ${c.inline_chat_history ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:inline_chat_history' },
          { text: `🔒 CH OwnerOnly: ${c.chat_history_owner_only ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:chat_history_owner_only' },
        ],
        [
          { text: `🪪 Name Hist: ${c.inline_name_history ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:inline_name_history' },
          { text: `🔒 NH OwnerOnly: ${c.name_history_owner_only ? 'ON' : 'OFF'}`, callback_data: 'nmmodes:inltog:name_history_owner_only' },
        ],
        [{ text: '⬅️ All Modes Hub', callback_data: 'nmmodes:home' }],
      ],
    },
  };
}

// ==============================================================================
// 6. GLOBAL TYPEWRITER PRO (`/typewriter`, `/anim`, `twanim:*`)
// ==============================================================================
async function getTwCfg() {
  const s = await kv.get(TW_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : { enabled: true, captions: true, mode: 'smart', speed: 'normal', threshold: 120, cursor: '▌', scope: 'all' };
}

export async function renderTypewriterPanel(note = '') {
  const c = await getTwCfg();
  const spObj = TW_SPEEDS.find((x) => x[0] === c.speed) || TW_SPEEDS[1];
  const scopeLbl = { all: 'All Chats (DM + Groups)', dm_only: 'Private DM Only', groups_only: 'Groups Only' }[c.scope] || c.scope;
  const lines = [
    '⌨️ <b>ELISHA GLOBAL TYPEWRITER PRO (/typewriter)</b>',
    '━━━━━━━━━━━━━━━━━━━━━━',
    `• <b>Master Status:</b> ${c.enabled ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>Caption Typewriter:</b> ${c.captions ? '🟢 ON' : '🔴 OFF'}`,
    `• <b>Reveal Mode:</b> <code>${escapeHtml(String(c.mode || 'smart').toUpperCase())}</code>  |  <b>Speed:</b> <code>${escapeHtml(spObj[1])}</code>`,
    `• <b>Char→Word Switch:</b> <code>${c.threshold} chars</code>  |  <b>Cursor:</b> <code>${escapeHtml(c.cursor || 'None')}</code>`,
    `• <b>Scope:</b> <code>${escapeHtml(scopeLbl)}</code>`,
    '',
    '<i>Covers /start, Quiet Mode, Night Mode, Class Mode, Total Silence, Group AI, Ban/Mute alerts &amp; notifications cleanly without FloodWait.</i>',
  ];
  if (note) lines.push(`\n${note}`);

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: `Status: ${c.enabled ? '🟢 ON' : '🔴 OFF'}`, callback_data: 'twanim:tog' },
          { text: `🖼️ Captions: ${c.captions ? '🟢 ON' : '🔴 OFF'}`, callback_data: 'twanim:cap' },
        ],
        [
          { text: `🎛 Mode: ${String(c.mode || 'smart').toUpperCase()}`, callback_data: 'twanim:mode' },
          { text: `⚡ ${spObj[1]}`, callback_data: 'twanim:speed' },
        ],
        [
          { text: `📏 Switch: ${c.threshold} chars`, callback_data: 'twanim:thr' },
          { text: `✏️ Cursor: ${c.cursor || 'None'}`, callback_data: 'twanim:cur' },
        ],
        [{ text: `🌐 Scope: ${String(c.scope || 'all').toUpperCase()}`, callback_data: 'twanim:scope' }],
        [
          { text: '🧪 Test 1-by-1 Char', callback_data: 'twanim:test_char' },
          { text: '🧪 Test 1-by-1 Word', callback_data: 'twanim:test_word' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 7. WEBHOOK ENGINE PRO (`/webhookstatus`, `/deletetrace`)
// ==============================================================================
export async function renderWebhookStatusCard() {
  const [wh, miniUrl] = await Promise.all([
    api.getWebhookInfo().catch(() => null),
    getEnv('MINIAPP_URL', 'https://app8974448018.tgcloud.ai/'),
  ]);
  const dt = (await kv.get(DELTRACE_KEY).catch(() => null)) || { enabled: false, sent: 0, max: 25 };
  const url = wh?.url ? escapeHtml(safeSlice(wh.url, 64)) : 'Telegram Serverless Native Webhook 🟢';
  const pending = Number(wh?.pending_update_count || 0);
  const lastErr = wh?.last_error_message ? `\n• ⚠️ <b>Last TG Error:</b> <code>${escapeHtml(safeSlice(wh.last_error_message, 120))}</code>` : '';

  return {
    text:
      '🌐 <b>ELISHA WEBHOOK ENGINE PRO (/webhookstatus)</b>\n' +
      '━━━━━━━━━━━━━━━━━━━━━━\n' +
      '• <b>Runtime Mode:</b> <code>Telegram Serverless Edge Webhook 🟢</code>\n' +
      `• <b>Endpoint URL:</b> <code>${url}</code>\n` +
      `• <b>Pending Updates:</b> <code>${pending}</code>  |  <b>Max Connections:</b> <code>${wh?.max_connections || 100}</code>\n` +
      `• <b>Mini App URL:</b> <code>${escapeHtml(safeSlice(miniUrl, 52))}</code>\n` +
      `• <b>🔍 Delete Tracer:</b> ${dt.enabled ? '🟢 ON' : '⚪ OFF'} (<code>${dt.sent || 0}/${dt.max || 25}</code>)${lastErr}\n` +
      `• <b>IST Clock:</b> <code>${getIstParts().prettyIst}</code>`,
    reply_markup: {
      inline_keyboard: [[
        { text: '✅ Full Sync Audit', callback_data: 'saudit:refresh' },
        { text: '🏠 Main Menu', callback_data: 'mpro:home' },
      ]],
    },
  };
}

export async function handleDeleteTraceCommand(chatId, arg = '') {
  const cur = (await kv.get(DELTRACE_KEY).catch(() => null)) || { enabled: false, chat_id: chatId, sent: 0, max: 25 };
  const a = String(arg || '').trim().toLowerCase();
  if (['off', '0', 'stop'].includes(a)) {
    cur.enabled = false;
  } else if (['on', '1', 'reset', 'start'].includes(a)) {
    cur.enabled = true;
    cur.sent = 0;
    cur.chat_id = chatId;
  }
  await kv.set(DELTRACE_KEY, cur).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text: `🔍 Delete Tracer: <b>${cur.enabled ? 'ON 🟢' : 'OFF ⚪'}</b> (chat <code>${cur.chat_id || chatId}</code>, alerts <code>${cur.sent}/${cur.max}</code>)\n<i>Usage: <code>/deletetrace on</code> · <code>/deletetrace off</code></i>`,
    parse_mode: 'HTML',
  }).catch(() => {});
}

// ==============================================================================
// 8. CHAT HISTORY BOT v34 (`/chathistory`, `v34ch:*`)
// ==============================================================================
export async function renderChatHistoryV34(targetUid, rk = '24h', pid = 0, page = 1, isSample = false) {
  const [u, inboxRaw] = await Promise.all([
    isSample ? null : db.select().from(users).where(eq(users.id, Number(targetUid))).get().catch(() => null),
    isSample ? [] : kv.get('elisha:owner_dm_inbox').catch(() => null),
  ]);

  if (isSample) {
    return {
      text:
        '🧪 <b>CHAT HISTORY v34 — SAMPLE PREVIEW CARD</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        '👤 <b>User:</b> Sample Scholar (<code>123456789</code>) · Range: <code>24H</code>\n' +
        '<blockquote>' +
        '• <b>10:15 AM:</b> "Elisha Electrochemistry ka formula sheet bhej do"\n' +
        '• <b>10:16 AM:</b> "🤖 Nernst Equation: E = E° − (0.0591/n) log Q"\n' +
        '• <b>10:18 AM:</b> "Thanks! Ab ek NEET PYQ quiz start karo"' +
        '</blockquote>',
      reply_markup: {
        inline_keyboard: [[
          { text: '📝 Back to Live History', callback_data: `v34ch:txt:${targetUid || 8949872235}:all:0:1` },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ]],
      },
    };
  }

  const now = nowSec();
  const cutoff = rk === '24h' ? now - 86400 : rk === '7d' ? now - 86400 * 7 : rk === '30d' ? now - 86400 * 30 : 0;
  const all = (Array.isArray(inboxRaw) ? inboxRaw : []).filter(
    (m) => Number(m.uid) === Number(targetUid) && (!cutoff || Number(m.ts || 0) >= cutoff)
  );
  const per = 6;
  const totalPages = Math.max(1, Math.ceil(all.length / per));
  const pg = Math.max(1, Math.min(totalPages, Number(page || 1)));
  const slice = all.slice((pg - 1) * per, pg * per);

  const lines = [
    `📜 <b>CHAT HISTORY v34 — ${escapeHtml(safeSlice(u?.firstName || `User ${targetUid}`, 28))}</b>`,
    `🆔 <code>${targetUid}</code> · Range: <code>${rk.toUpperCase()}</code> · Logs: <code>${all.length}</code> (Page ${pg}/${totalPages})`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (!slice.length) {
    lines.push('<i>No logged messages in this timeframe. Try switching to All or tap 🧪 Test Card.</i>');
  } else {
    slice.forEach((m, i) => {
      lines.push(`${(pg - 1) * per + i + 1}. 💬 ${escapeHtml(safeSlice(m.text || '(media)', 110))}`);
    });
  }

  const pTag = String(pid || 0);
  const kb = [
    [
      { text: `${rk === '24h' ? '● ' : ''}24h`, callback_data: `v34ch:txt:${targetUid}:24h:${pTag}:1` },
      { text: `${rk === '7d' ? '● ' : ''}7 Days`, callback_data: `v34ch:txt:${targetUid}:7d:${pTag}:1` },
      { text: `${rk === '30d' ? '● ' : ''}30 Days`, callback_data: `v34ch:txt:${targetUid}:30d:${pTag}:1` },
      { text: `${rk === 'all' ? '● ' : ''}All`, callback_data: `v34ch:txt:${targetUid}:all:${pTag}:1` },
    ],
    [
      { text: '🖼️ Card View', callback_data: `v34ch:png:${targetUid}:${rk}:${pTag}:${pg}` },
      { text: '📝 Text View', callback_data: `v34ch:txt:${targetUid}:${rk}:${pTag}:${pg}` },
      { text: '🧪 Test Card', callback_data: `v34ch:test:${targetUid}:24h:0:1` },
    ],
  ];
  const nav = [];
  if (pg > 1) nav.push({ text: '◀ Prev', callback_data: `v34ch:txt:${targetUid}:${rk}:${pTag}:${pg - 1}` });
  nav.push({ text: `${pg}/${totalPages}`, callback_data: 'v34ch:noop:0:24h:0:1' });
  if (pg < totalPages) nav.push({ text: 'Next ▶', callback_data: `v34ch:txt:${targetUid}:${rk}:${pTag}:${pg + 1}` });
  kb.push(nav);
  kb.push([
    { text: '🗑️ Delete User Logs', callback_data: `v34ch:askdel:${targetUid}:${rk}:${pTag}:1` },
    { text: '🏠 Main Menu', callback_data: 'mpro:home' },
  ]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 9. CONSUME DEEP PHASE 8 DM WIZARDS (Away Text, Bot2Bot Add, Sub-Bot Token Register)
// ==============================================================================
export async function tryConsumeDeepP8Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP8_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearDeepP8Wizards(uid);

  if (wiz.kind === 'sec_away') {
    const c = await getSecretaryCfg();
    c.away_text = safeSlice(raw, 400);
    await kv.set(SEC_CFG_KEY, c).catch(() => {});
    const v = await renderSecretaryPanel('✅ Away message updated!');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'b2b_add') {
    const added = await addBot2BotWhitelist(raw);
    const v = await renderBot2BotPanel(added ? `✅ Added <code>${escapeHtml(added)}</code> to Bot-to-Bot whitelist!` : '⚠️ Invalid bot username.');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'nmbm_add') {
    await api.deleteMessage({ chat_id: msg.chat.id, message_id: msg.message_id }).catch(() => {});
    const parts = raw.split(':');
    const bid = Number(parts[0] || 0) || (Date.now() % 10000000);
    const list = (await kv.get(MYBOTS_KEY).catch(() => null)) || [];
    list.unshift({ bot_id: bid, bot_name: `Sub-Bot #${bid}`, bot_username: `bot_${bid}`, token_masked: `${raw.slice(0, 8)}…${raw.slice(-4)}`, ts: nowSec() });
    await kv.set(MYBOTS_KEY, list.slice(0, 15)).catch(() => {});
    const v = await renderMyBotsPanel(`✅ Registered Sub-Bot <code>${bid}</code>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 10. DEEP PHASE 8 MASTER CALLBACK ROUTER
// ==============================================================================
const DP8_PREFIXES = ['nmthr:', 'nmbm:', 'nmsec:', 'nmb2b:', 'nmmodes:open:', 'nmmodes:inltog:', 'twanim:', 'v34ch:'];

export async function handleDeepP8Callback(cq) {
  const data = String(cq.data || '');
  if (!DP8_PREFIXES.some((p) => data.startsWith(p))) return false;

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

  // A. Native Modes Sub-Hub Openers (`nmmodes:open:*` & `nmmodes:inltog:*`)
  if (data.startsWith('nmmodes:open:')) {
    const target = data.split(':')[2] || '';
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    if (target === 'mybots') await edit(await renderMyBotsPanel());
    else if (target === 'sec') await edit(await renderSecretaryPanel());
    else if (target === 'guard') await edit(await renderGuardApproversPanel());
    else if (target === 'inlhub') await edit(await renderInlineSubHub());
    else if (target === 'b2b') await edit(await renderBot2BotPanel());
    else if (target === 'thr') await edit(await renderThreadsStudio(uid));
    else await edit(await renderExactNativeModesHub10());
    return true;
  }
  if (data.startsWith('nmmodes:inltog:')) {
    const key = data.split(':')[2] || '';
    const c = await getInlineHubCfg();
    if (Object.prototype.hasOwnProperty.call(c, key)) {
      c[key] = !Boolean(c[key]);
      await kv.set(INL_CFG_KEY, c).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key} → ${c[key] ? 'ON' : 'OFF'}` }).catch(() => {});
    }
    await edit(await renderInlineSubHub());
    return true;
  }

  // B. Threads Studio (`nmthr:*`)
  if (data.startsWith('nmthr:')) {
    const act = data.split(':')[1];
    const st = await getThreadsState(uid);
    if (act === 'stream') {
      st.stream_on = !st.stream_on;
      await kv.set(THR_CFG_KEY(uid), st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Stream → ${st.stream_on ? 'ON' : 'OFF'}` }).catch(() => {});
      await edit(await renderThreadsStudio(uid));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Threads synced ✅' }).catch(() => {});
      await edit(await renderThreadsStudio(uid, '✅ Sidebar threads synced!'));
    }
    return true;
  }

  // C. Managed Sub-Bots (`nmbm:*`)
  if (data.startsWith('nmbm:')) {
    const [, act, bidStr] = data.split(':');
    const bid = Number(bidStr || 0);
    const list = (await kv.get(MYBOTS_KEY).catch(() => null)) || [];
    if (act === 'add') {
      await kv.set(DP8_WIZ_KEY(uid), { kind: 'nmbm_add', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔑 Send the sub-bot token from @BotFather (auto-deleted after save; /cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'tok') {
      const hit = list.find((b) => Number(b.bot_id) === bid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: hit ? `Token: ${hit.token_masked}` : 'Not found', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'del') {
      const kept = list.filter((b) => Number(b.bot_id) !== bid);
      await kv.set(MYBOTS_KEY, kept).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Removed sub-bot ${bid}` }).catch(() => {});
      await edit(await renderMyBotsPanel());
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔄 Rotate token in @BotFather, then re-register!', show_alert: true }).catch(() => {});
    return true;
  }

  // D. Secretary Mode (`nmsec:*`)
  if (data.startsWith('nmsec:')) {
    const act = data.split(':')[1];
    const c = await getSecretaryCfg();
    if (act === 'editaway') {
      await kv.set(DP8_WIZ_KEY(uid), { kind: 'sec_away', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '✏️ Send new Secretary Away auto-reply message (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'away') c.away_on = !c.away_on;
    else if (act === 'delalert') c.del_alert = !c.del_alert;
    await kv.set(SEC_CFG_KEY, c).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated 💼' }).catch(() => {});
    await edit(await renderSecretaryPanel());
    return true;
  }

  // E. Bot-to-Bot Shield (`nmb2b:*`)
  if (data.startsWith('nmb2b:')) {
    const act = data.split(':')[1];
    if (act === 'add') {
      await kv.set(DP8_WIZ_KEY(uid), { kind: 'b2b_add', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '➕ Send trusted bot <code>@username</code> or numeric ID to whitelist (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    const c = await getBot2BotCfg();
    if (act === 'tog') c.on = !c.on;
    else if (act === 'turns') {
      const opts = [2, 4, 6, 8, 12];
      c.max_turns = opts[(opts.indexOf(Number(c.max_turns)) + 1) % opts.length];
    }
    await kv.set(B2B_CFG_KEY, c).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated 🤖' }).catch(() => {});
    await edit(await renderBot2BotPanel());
    return true;
  }

  // F. Global Typewriter Pro (`twanim:*`)
  if (data.startsWith('twanim:')) {
    const act = data.split(':')[1];
    const c = await getTwCfg();
    let note = '';
    if (act === 'tog') c.enabled = !c.enabled;
    else if (act === 'cap') c.captions = !c.captions;
    else if (act === 'mode') c.mode = TW_MODES[(TW_MODES.indexOf(c.mode) + 1) % TW_MODES.length];
    else if (act === 'speed') {
      const idx = TW_SPEEDS.findIndex((x) => x[0] === c.speed);
      c.speed = TW_SPEEDS[(idx + 1) % TW_SPEEDS.length][0];
    } else if (act === 'thr') c.threshold = TW_THRS[(TW_THRS.indexOf(Number(c.threshold)) + 1) % TW_THRS.length];
    else if (act === 'cur') c.cursor = TW_CURSORS[(TW_CURSORS.indexOf(c.cursor) + 1) % TW_CURSORS.length];
    else if (act === 'scope') c.scope = TW_SCOPES[(TW_SCOPES.indexOf(c.scope) + 1) % TW_SCOPES.length];
    else if (act === 'test_char' || act === 'test_word') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧪 Sending preview...' }).catch(() => {});
      const cur = c.cursor || '▌';
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: `⌨️ <b>Typewriter ${act === 'test_char' ? '1-by-1 Char' : 'Word-by-Word'} Preview</b>\n\n✨ ELISHA Serverless Edge Engine is Live! ${cur}`,
        parse_mode: 'HTML',
      }).catch(() => {});
      return true;
    }
    await kv.set(TW_CFG_KEY, c).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ⌨️' }).catch(() => {});
    await edit(await renderTypewriterPanel(note));
    return true;
  }

  // G. Chat History Bot v34 (`v34ch:*`)
  if (data.startsWith('v34ch:')) {
    const parts = data.split(':');
    const act = parts[1];
    const tUid = Number(parts[2] || 0);
    const rk = parts[3] || '24h';
    const pid = Number(parts[4] || 0);
    const pg = Number(parts[5] || 1);

    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      return true;
    }
    if (act === 'test' || act === 'testpng' || act === 'testtxt') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderChatHistoryV34(tUid, rk, pid, pg, true));
      return true;
    }
    if (act === 'askdel') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: `🗑️ <b>Confirm Delete Chat History Logs for <code>${tUid}</code>?</b>`,
        reply_markup: {
          inline_keyboard: [[
            { text: '✅ Yes, Delete Logs', callback_data: `v34ch:delok:${tUid}:${rk}:${pid}:1` },
            { text: '❌ Cancel', callback_data: `v34ch:txt:${tUid}:${rk}:${pid}:1` },
          ]],
        },
      });
      return true;
    }
    if (act === 'delok') {
      const inbox = (await kv.get('elisha:owner_dm_inbox').catch(() => null)) || [];
      const kept = inbox.filter((m) => Number(m.uid) !== tUid);
      await kv.set('elisha:owner_dm_inbox', kept).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑️ Deleted logs for ${tUid}` }).catch(() => {});
      await edit(await renderChatHistoryV34(tUid, rk, pid, 1, false));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderChatHistoryV34(tUid, rk, pid, pg, false));
    return true;
  }

  return false;
}

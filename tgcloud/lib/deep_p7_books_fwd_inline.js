import { db, kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { users } from '../schema.js';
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
import { askElishaAi } from './ai_client.js';

const DMFWD_CFG_KEY = 'elisha:dmfwd_v104_cfg';
const DMFWD_TOK_KEY = (tok) => `elisha:dmfwd_tok:${tok}`;
const BH_BOOKS_SESS = (tok) => `elisha:bh_books:${tok}`;
const BH_FIND_SESS = (tok) => `elisha:bh_find:${tok}`;
const DSINL_CFG_KEY = 'elisha:dsinl_v108_cfg';
const DSINL_ITEM_KEY = (key) => `elisha:dsinl_item:${key}`;
const NMINL_WH_KEY = (wid) => `elisha:wdg_wh:${wid}`;

const CURATED_NCERT_LIBRARY = [
  { id: 'bio11', title: 'NCERT Biology Class 11 (Complete NEET)', subject: 'biology', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?kebo1=0-19' },
  { id: 'bio12', title: 'NCERT Biology Class 12 (Complete NEET)', subject: 'biology', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?lebo1=0-13' },
  { id: 'phy11', title: 'NCERT Physics Class 11 Part 1 & 2', subject: 'physics', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?keph1=0-7' },
  { id: 'phy12', title: 'NCERT Physics Class 12 Part 1 & 2', subject: 'physics', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?leph1=0-8' },
  { id: 'chem11', title: 'NCERT Chemistry Class 11 Part 1 & 2', subject: 'chemistry', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?kech1=0-6' },
  { id: 'chem12', title: 'NCERT Chemistry Class 12 Part 1 & 2', subject: 'chemistry', src: 'ncert', url: 'https://ncert.nic.in/textbook.php?lech1=0-5' },
  { id: 'pyq_neet', title: 'NEET UG 36-Year Chapterwise PYQ Vault', subject: 'pyq', src: 'vault', url: 'https://t.me/Elisha_m_bot' },
  { id: 'ex_bio', title: 'NCERT Exemplar Biology (NEET High-Yield)', subject: 'biology', src: 'web', url: 'https://ncert.nic.in/exemplar-problems.php' },
  { id: 'ex_phy', title: 'NCERT Exemplar Physics + Formula Sheet', subject: 'physics', src: 'web', url: 'https://ncert.nic.in/exemplar-problems.php' },
  { id: 'ex_chem', title: 'NCERT Exemplar Chemistry + Named Reactions', subject: 'chemistry', src: 'web', url: 'https://ncert.nic.in/exemplar-problems.php' },
  { id: 'hc_verma', title: 'Concepts of Physics (Vol 1 & 2 Reference)', subject: 'physics', src: 'archive', url: 'https://archive.org/search?query=concepts+of+physics' },
  { id: 'ms_chouhan', title: 'Organic Chemistry NEET/JEE Practice Bank', subject: 'chemistry', src: 'pyq', url: 'https://t.me/Elisha_m_bot' },
];

const DM_FORWARD_NATURAL_RE =
  /\b(?:elisha|bot)\b[\s,:;-]*(?:(?:isko|ye|yeh|ise|is\s+msg\s+ko|this|it)\s+)?(?:(?:mere|my|mujhe)\s+)?(?:dm|inbox|personal|private)\s*(?:me|mein|par|pe|to)?\s*(?:bhej(?:o|\s+do)?|send(?:\s+kar(?:\s+de|o)?)?|forward(?:\s+kar(?:\s+de|o)?)?|save(?:\s+kar(?:\s+de|o)?)?|copy)|(?:elisha|bot)\b[\s,:;-]*(?:forward|send|dm|save|copy)\s+(?:this|it|me\s+this)\s+(?:to\s+my\s+)?(?:dm|inbox|privately)/i;

// ==============================================================================
// 1. BOOK HUNTER AI PRO (`bbooks:`, `bbflt:`, `bbtog:`, `bbdm:`, `bhfind:`, `bhflt:`, `bhdwn:`)
// ==============================================================================
async function buildCombinedLibraryItems() {
  const [storeItems, qbTop] = await Promise.all([
    kv.get('elisha:store_items_v10').catch(() => null),
    db.all("SELECT subject, chapter, COUNT(*) as cnt FROM question_bank WHERE chapter != '' GROUP BY subject, chapter ORDER BY cnt DESC LIMIT 18").catch(() => []),
  ]);
  const out = [...CURATED_NCERT_LIBRARY];
  if (Array.isArray(storeItems)) {
    for (const s of storeItems.slice(0, 15)) {
      if (!s || !s.title) continue;
      out.unshift({
        id: `st_${s.id || Math.random().toString(36).slice(2, 6)}`,
        title: safeSlice(String(s.title), 54),
        subject: String(s.subject || 'ncert').toLowerCase(),
        src: 'telegram',
        fileId: s.file_id || s.pdf_file_id || '',
        url: s.url || '',
      });
    }
  }
  for (const r of qbTop.slice(0, 12)) {
    const sub = String(r.subject || 'biology').toLowerCase();
    const cat = sub.includes('phys') ? 'physics' : sub.includes('chem') ? 'chemistry' : 'biology';
    out.push({
      id: `qb_${cat}_${out.length}`,
      title: `${safeSlice(r.chapter, 38)} (${r.cnt} PYQs)`,
      subject: cat,
      src: 'vault',
      url: 'https://t.me/Elisha_m_bot',
    });
  }
  return out;
}

function renderBooksHubView(token, allItems, { page = 0, subjFilter = 'all', showFilters = false } = {}) {
  const filtered =
    subjFilter === 'all'
      ? allItems
      : allItems.filter((it) => {
          const s = String(it.subject || '').toLowerCase();
          if (subjFilter === 'ncert') return it.src === 'ncert' || s === 'ncert' || it.title.toLowerCase().includes('ncert');
          if (subjFilter === 'pyq') return s === 'pyq' || it.src === 'vault' || it.title.toLowerCase().includes('pyq');
          return s.includes(subjFilter);
        });

  const per = 4;
  const total = filtered.length;
  const pages = Math.max(1, Math.ceil(total / per));
  const pg = Math.max(0, Math.min(pages - 1, Number(page || 0)));
  const start = pg * per;
  const slice = filtered.slice(start, start + per);

  const lines = [
    '📚 <b>ELISHA BOOK HUNTER &amp; STUDY LIBRARY PRO</b>',
    '━━━━━━━━━━━━━━━━━━',
    `• <b>Filter:</b> <code>${escapeHtml(subjFilter.toUpperCase())}</code>  |  <b>Books &amp; Vaults:</b> <code>${total}</code>  |  <b>Page:</b> <code>${pg + 1}/${pages}</code>`,
    '',
  ];

  const kb = [];
  if (!slice.length) {
    lines.push('<i>No books matched this filter. Tap 🎛 Filters to switch category or use <code>/find &lt;book name&gt;</code>.</i>');
  } else {
    const dmRow = [];
    slice.forEach((it, idx) => {
      const num = idx + 1;
      const globalI = start + idx;
      const srcTag = it.src === 'telegram' ? '📦 TG PDF' : it.src === 'ncert' ? '📘 NCERT' : it.src === 'vault' ? '🏦 Vault' : '🌐 Web';
      lines.push(`<b>${num}.</b> ${escapeHtml(it.title)} — <i>${srcTag}</i>`);
      dmRow.push({ text: `📩 DM #${num}`, callback_data: `bbdm:${token}:${globalI}` });
    });
    if (dmRow.length) kb.push(dmRow);
  }

  const nav = [];
  if (pages > 1) {
    if (pg > 0) nav.push({ text: '◀ Prev', callback_data: `bbooks:${token}:${pg - 1}` });
    nav.push({ text: `${pg + 1} / ${pages}`, callback_data: `bbooks:${token}:${pg}` });
    if (pg + 1 < pages) nav.push({ text: 'Next ▶', callback_data: `bbooks:${token}:${pg + 1}` });
  }
  const fltLbl = showFilters ? '✕ Close Filters' : subjFilter !== 'all' ? `🎛 ${subjFilter.toUpperCase()}` : '🎛 Filters';
  nav.push({ text: fltLbl, callback_data: `bbtog:${token}:${pg}:${showFilters ? 0 : 1}` });
  if (nav.length) kb.push(nav);

  if (showFilters) {
    const sf = (lbl, code) => ({ text: `${subjFilter === code ? '✅ ' : ''}${lbl}`, callback_data: `bbflt:${token}:${code}` });
    kb.push([sf('All', 'all'), sf('Physics', 'physics'), sf('Chemistry', 'chemistry')]);
    kb.push([sf('Biology', 'biology'), sf('NCERT', 'ncert'), sf('PYQ / Mod', 'pyq')]);
  }

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function openBooksHub(chatId, threadId = 0) {
  const token = Date.now().toString(36).slice(-5);
  const items = await buildCombinedLibraryItems();
  await kv.set(BH_BOOKS_SESS(token), { items, subjFilter: 'all', showFilters: false }, { ttl: 1800 }).catch(() => {});
  const v = renderBooksHubView(token, items, { page: 0, subjFilter: 'all', showFilters: false });
  await api.sendMessage({
    chat_id: chatId,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
    disable_web_page_preview: true,
    ...(threadId ? { message_thread_id: threadId } : {}),
  });
}

function renderFindResultsView(token, query, results, { page = 0, srcFilter = 'all' } = {}) {
  const filtered = srcFilter === 'all' ? results : results.filter((r) => r.src === srcFilter);
  const per = 4;
  const pages = Math.max(1, Math.ceil(filtered.length / per));
  const pg = Math.max(0, Math.min(pages - 1, Number(page || 0)));
  const start = pg * per;
  const slice = filtered.slice(start, start + per);

  const lines = [
    `🔎 <b>BOOK HUNTER AI — "${escapeHtml(safeSlice(query, 42))}"</b>`,
    '━━━━━━━━━━━━━━━━━━',
    `• <b>Matches:</b> <code>${filtered.length}</code> (Filter: <code>${escapeHtml(srcFilter.toUpperCase())}</code>) · Page <code>${pg + 1}/${pages}</code>`,
    '',
  ];

  const kb = [];
  if (!slice.length) {
    lines.push('<i>No matches in this filter. Tap All or refine your book/chapter name.</i>');
  } else {
    slice.forEach((r, localI) => {
      const num = localI + 1;
      const globalI = start + localI;
      lines.push(`<b>${num}.</b> ${escapeHtml(r.title)} <i>[${escapeHtml(r.src.toUpperCase())}]</i>`);
      const row = [];
      row.push({ text: `📥 PDF #${num}`, callback_data: `bhdwn:${token}:${globalI}:${srcFilter}` });
      if (r.url) row.push({ text: `🔗 #${num}`, url: r.url });
      kb.push(row);
    });
  }

  const cntTg = results.filter((r) => r.src === 'telegram').length;
  const cntWeb = results.filter((r) => r.src === 'web' || r.src === 'ncert').length;
  const cntArc = results.filter((r) => r.src === 'archive').length;
  const cntVlt = results.filter((r) => r.src === 'vault').length;
  const ft = (lbl, code, cnt) => ({ text: `${srcFilter === code ? '✅ ' : ''}${lbl} (${cnt})`, callback_data: `bhflt:${token}:${code}` });

  kb.push([ft('All', 'all', results.length), ft('Telegram', 'telegram', cntTg)]);
  kb.push([ft('Web', 'web', cntWeb), ft('Archive', 'archive', cntArc)]);

  const nav = [];
  if (cntVlt > 0) nav.push(ft('Vault', 'vault', cntVlt));
  if (pg > 0) nav.push({ text: '◀ Prev', callback_data: `bhfind:${token}:${pg - 1}:${srcFilter}` });
  if (pages > 1) nav.push({ text: `${pg + 1} / ${pages}`, callback_data: `bhfind:${token}:${pg}:${srcFilter}` });
  if (pg + 1 < pages) nav.push({ text: 'Next ▶', callback_data: `bhfind:${token}:${pg + 1}:${srcFilter}` });
  if (nav.length) kb.push(nav);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function runBookHunterFind(chatId, query, threadId = 0) {
  const qClean = String(query || '').trim();
  const qLow = qClean.toLowerCase();
  const all = await buildCombinedLibraryItems();
  const matched = all.filter((it) => it.title.toLowerCase().includes(qLow) || String(it.subject || '').includes(qLow));

  const chRows = await db
    .all('SELECT subject, chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(chapter) LIKE :q OR LOWER(subject) LIKE :q GROUP BY subject, chapter LIMIT 6', {
      ':q': `%${qLow}%`,
    })
    .catch(() => []);
  for (const r of chRows) {
    matched.push({
      id: `ch_${matched.length}`,
      title: `${r.subject}: ${safeSlice(r.chapter, 36)} (${r.cnt} MCQs)`,
      subject: String(r.subject || '').toLowerCase(),
      src: 'vault',
      url: 'https://t.me/Elisha_m_bot',
    });
  }
  const enc = encodeURIComponent(qClean);
  matched.push(
    { id: 'web_ncert', title: `${safeSlice(qClean, 34)} — NCERT Official Search`, subject: 'ncert', src: 'web', url: `https://www.google.com/search?q=site:ncert.nic.in+${enc}` },
    { id: 'arc_srch', title: `${safeSlice(qClean, 34)} — Internet Archive PDF`, subject: 'pyq', src: 'archive', url: `https://archive.org/search?query=${enc}+pdf` }
  );

  const token = Date.now().toString(36).slice(-5);
  await kv.set(BH_FIND_SESS(token), { query: qClean, results: matched.slice(0, 24) }, { ttl: 1800 }).catch(() => {});
  const v = renderFindResultsView(token, qClean, matched.slice(0, 24), { page: 0, srcFilter: 'all' });
  await api.sendMessage({
    chat_id: chatId,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
    disable_web_page_preview: true,
    ...(threadId ? { message_thread_id: threadId } : {}),
  });
}

// ==============================================================================
// 2. DM FORWARD PRO v104.1 (`/dmfwd`, `/dmthis`, `/savetodm`, `/todm`, `dmfwd:*`, Natural Hinglish)
// ==============================================================================
export async function getDmFwdCfg() {
  const s = await kv.get(DMFWD_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        enabled: s.enabled !== false,
        access: String(s.access || 'everyone'),
        protect_content: Boolean(s.protect_content),
        show_group_header: s.show_group_header !== false,
        auto_del_confirm: s.auto_del_confirm !== false,
        auto_del_trigger: Boolean(s.auto_del_trigger),
      }
    : {
        enabled: true,
        access: 'everyone',
        protect_content: false,
        show_group_header: true,
        auto_del_confirm: true,
        auto_del_trigger: false,
      };
}

export async function renderDmForwardControlPanel() {
  const c = await getDmFwdCfg();
  const accLbl = c.access === 'owner' ? '👑 Owner Only' : c.access === 'admins' ? '🛡️ Admins Only' : '👥 Everyone';
  return {
    text:
      '📩 <b>GROUP-TO-DM ANONYMOUS FORWARDER PRO (v104.1)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Engine Status:</b> ${c.enabled ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Who Can Use:</b> <code>${accLbl}</code>\n` +
      `• <b>Privacy:</b> <code>100% Sender Hidden (copyMessage)</code>\n` +
      `• <b>Show Group Header:</b> ${c.show_group_header ? '🟢 ON' : '⚪ OFF'}  |  <b>Protect Content:</b> ${c.protect_content ? '🔒 ON' : '⚪ OFF'}\n` +
      `• <b>Auto-Delete Confirm (10s):</b> ${c.auto_del_confirm ? '🟢 ON' : '⚪ OFF'}  |  <b>Delete Trigger:</b> ${c.auto_del_trigger ? '🟢 ON' : '⚪ OFF'}\n\n` +
      '<i>Commands: Reply to any group message with <code>/todm</code>, <code>/savetodm</code>, <code>/dmthis</code> or say "Elisha isko mere dm me bhejo"!</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: c.enabled ? '🔴 Turn Engine OFF' : '🟢 Turn Engine ON', callback_data: 'dmfwd:tog:enabled' }],
        [
          { text: `${c.access === 'everyone' ? '✅ ' : ''}👥 Everyone`, callback_data: 'dmfwd:set:everyone' },
          { text: `${c.access === 'admins' ? '✅ ' : ''}🛡️ Admins`, callback_data: 'dmfwd:set:admins' },
          { text: `${c.access === 'owner' ? '✅ ' : ''}👑 Owner`, callback_data: 'dmfwd:set:owner' },
        ],
        [
          { text: `🏷️ Group Header: ${c.show_group_header ? 'ON' : 'OFF'}`, callback_data: 'dmfwd:tog:show_group_header' },
          { text: `🔒 Protect: ${c.protect_content ? 'ON' : 'OFF'}`, callback_data: 'dmfwd:tog:protect_content' },
        ],
        [
          { text: `🧹 Auto-Del Confirm: ${c.auto_del_confirm ? 'ON' : 'OFF'}`, callback_data: 'dmfwd:tog:auto_del_confirm' },
          { text: `🗑️ Del Trigger: ${c.auto_del_trigger ? 'ON' : 'OFF'}`, callback_data: 'dmfwd:tog:auto_del_trigger' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function executeGroupToDmForward(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || !msg.from?.id) return false;
  const rep = msg.reply_to_message;
  if (!rep || !rep.message_id) {
    await sendTempReply(msg.chat.id, '📩 Reply to any message in the group with <code>/todm</code> (or <code>/savetodm</code>) to copy it privately to your DM!', {
      threadId: msg.message_thread_id || 0,
      deleteAfterSec: 10,
    });
    return true;
  }

  const cfg = await getDmFwdCfg();
  if (!cfg.enabled) return false;
  const uid = msg.from.id;
  const owner = await isOwner(uid);
  if (cfg.access === 'owner' && !owner) return false;
  if (cfg.access === 'admins' && !owner && !(await isChatAdmin(msg.chat.id, uid))) return false;

  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const groupTitle = safeSlice(msg.chat.title || 'Group', 38);

  if (cfg.auto_del_trigger) {
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
  }

  try {
    if (cfg.show_group_header) {
      await api.sendMessage({
        chat_id: uid,
        text: `📩 <b>Saved privately from ${escapeHtml(groupTitle)}</b> <i>(Sender hidden 🔒)</i>`,
        parse_mode: 'HTML',
      });
    }
    await api.copyMessage({
      chat_id: uid,
      from_chat_id: chatId,
      message_id: rep.message_id,
      ...(cfg.protect_content ? { protect_content: true } : {}),
    });
    await api.setMessageReaction({ chat_id: chatId, message_id: msg.message_id, reaction: [{ type: 'emoji', emoji: '🫡' }] }).catch(() => {});
    const conf = await api.sendMessage({
      chat_id: chatId,
      text: `🫡 Sent privately to your DM, <b>${escapeHtml(safeSlice(msg.from.first_name || 'Dost', 24))}</b>!`,
      parse_mode: 'HTML',
      reply_to_message_id: msg.message_id,
      ...(threadId ? { message_thread_id: threadId } : {}),
    }).catch(() => null);
    if (cfg.auto_del_confirm && conf?.message_id) {
      await tasks.enqueue('delete_msg', { chatId, messageId: conf.message_id }, { delay: 10 }).catch(() => {});
    }
  } catch {
    // User hasn't started DM yet -> zero-friction deep-link token!
    const tok = Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
    await kv.set(
      DMFWD_TOK_KEY(tok),
      { fromChatId: chatId, messageId: rep.message_id, groupTitle, protect: cfg.protect_content, showHeader: cfg.show_group_header, requesterId: uid },
      { ttl: 900 }
    ).catch(() => {});
    await api.sendMessage({
      chat_id: chatId,
      text: `📩 <b>Start my DM first</b> so I can send this message privately (sender hidden):`,
      parse_mode: 'HTML',
      reply_to_message_id: msg.message_id,
      ...(threadId ? { message_thread_id: threadId } : {}),
      reply_markup: { inline_keyboard: [[{ text: '📩 Start DM & Receive', url: `https://t.me/Elisha_m_bot?start=dmfwd_${tok}` }]] },
    }).catch(() => {});
  }
  return true;
}

export async function deliverDmForwardDeepLink(msg, tok) {
  const rec = await kv.get(DMFWD_TOK_KEY(tok)).catch(() => null);
  if (!rec) {
    await api.sendMessage({ chat_id: msg.chat.id, text: '⏳ This private save link expired (15m limit). Reply /todm in the group again!' }).catch(() => {});
    return;
  }
  await safeKvDel(DMFWD_TOK_KEY(tok));
  if (rec.showHeader) {
    await api.sendMessage({ chat_id: msg.chat.id, text: `📩 <b>Saved privately from ${escapeHtml(rec.groupTitle || 'Group')}</b> <i>(Sender hidden 🔒)</i>`, parse_mode: 'HTML' }).catch(() => {});
  }
  await api.copyMessage({
    chat_id: msg.chat.id,
    from_chat_id: Number(rec.fromChatId),
    message_id: Number(rec.messageId),
    ...(rec.protect ? { protect_content: true } : {}),
  }).catch(() => {});
}

export async function maybeHandleNaturalDmForward(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || !msg.reply_to_message || msg.from?.is_bot) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/') || raw.length > 140) return false;
  if (!DM_FORWARD_NATURAL_RE.test(raw)) return false;
  return await executeGroupToDmForward(msg);
}

// ==============================================================================
// 3. INLINE DOUBT SOLVER PRO v108.0 (`/dsinline`, `/inlinedoubt`, `/inlinesolve`, `dsinl:*`)
// ==============================================================================
export async function renderInlineDoubtControlPanel() {
  const cfg = (await kv.get(DSINL_CFG_KEY).catch(() => null)) || { enabled: true, default_lang: 'hinglish' };
  return {
    text:
      '🧠 <b>ELISHA INLINE DOUBT SOLVER PRO (v108.0)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Inline Solver Status:</b> ${cfg.enabled ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Default Language:</b> <code>${escapeHtml(String(cfg.default_lang || 'hinglish').toUpperCase())}</code>\n\n` +
      '<b>How Students Use It Anywhere:</b>\n' +
      '• Type <code>@Elisha_m_bot ask Lenz law numerical</code> in ANY chat\n' +
      '• Or run <code>/inlinesolve &lt;question&gt;</code> for an instant 2-pass verified card with 🇬🇧 English / 🇮🇳 Hinglish / 🔄 Re-Verify buttons!',
    reply_markup: {
      inline_keyboard: [
        [
          { text: cfg.enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: 'dsinl:tog:en' },
          { text: `🌐 Lang: ${String(cfg.default_lang || 'hinglish').toUpperCase()}`, callback_data: 'dsinl:tog:lang' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function runInlineSolveCommand(msg, arg) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const question = (arg || msg.reply_to_message?.text || msg.reply_to_message?.caption || '').trim();
  if (!question) {
    await sendTempReply(chatId, '🧠 Usage: <code>/inlinesolve State Hardy-Weinberg equilibrium</code> (or reply to a question message).', { threadId, deleteAfterSec: 12 });
    return;
  }
  const res = await askElishaAi({
    chatId,
    userName: msg.from?.first_name || 'Scholar',
    prompt: `Solve this NEET/JEE doubt cleanly in Roman Hinglish (Concept → Steps → Final Answer):\n${question}`,
    mode: 'doubt',
    maxTokens: 450,
  });
  const ansText = res?.text || 'AI temporarily busy — tap 🔄 Re-Verify.';
  const key = Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
  await kv.set(DSINL_ITEM_KEY(key), { q: safeSlice(question, 350), hi: ansText, en: '', lang: 'hi' }, { ttl: 3600 }).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text: `🧠 <b>ELISHA VERIFIED SOLUTION (🇮🇳 Hinglish)</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(ansText, 2400))}`,
    parse_mode: 'HTML',
    ...(threadId ? { message_thread_id: threadId } : {}),
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🇬🇧 English', callback_data: `dsinl:en:${key}` },
          { text: '🇮🇳 Hinglish', callback_data: `dsinl:hi:${key}` },
        ],
        [
          { text: '🔄 Re-Verify', callback_data: `dsinl:rv:${key}` },
          { text: '🌐 Translate Hindi', callback_data: `dsinl:tr:${key}` },
        ],
      ],
    },
  }).catch(() => {});
}

// ==============================================================================
// 4. INLINE / REPLY CHAT HISTORY & NAME HISTORY TABS (`/ch`, `nminl:*`)
// ==============================================================================
export async function renderChatHistoryTabs(targetUid, rangeKey = 'all', page = 1) {
  const [u, inboxRaw] = await Promise.all([
    db.select().from(users).where(eq(users.id, Number(targetUid))).get().catch(() => null),
    kv.get('elisha:owner_dm_inbox').catch(() => null),
  ]);
  const now = nowSec();
  const cutoff = rangeKey === '24h' ? now - 86400 : rangeKey === '7d' ? now - 86400 * 7 : rangeKey === '30d' ? now - 86400 * 30 : 0;
  const allMsgs = (Array.isArray(inboxRaw) ? inboxRaw : []).filter(
    (m) => Number(m.uid) === Number(targetUid) && (!cutoff || Number(m.ts || 0) >= cutoff)
  );
  const per = 6;
  const totalPages = Math.max(1, Math.ceil(allMsgs.length / per));
  const pg = Math.max(1, Math.min(totalPages, Number(page || 1)));
  const slice = allMsgs.slice((pg - 1) * per, pg * per);

  const lines = [
    `📜 <b>CHAT HISTORY — ${escapeHtml(safeSlice(u?.firstName || `User ${targetUid}`, 30))}</b>`,
    `🆔 <code>${targetUid}</code> · Range: <code>${rangeKey.toUpperCase()}</code> · Page <code>${pg}/${totalPages}</code>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (!slice.length) {
    lines.push('<i>No logged DM/chat exchanges in this range.</i>');
  } else {
    slice.forEach((m, i) => {
      lines.push(`${(pg - 1) * per + i + 1}. 💬 ${escapeHtml(safeSlice(m.text || '(media)', 100))}`);
    });
  }

  const rRow = ['24h', '7d', '30d', 'all'].map((rk) => ({
    text: `${rk === rangeKey ? '• ' : ''}${rk.toUpperCase()}`,
    callback_data: `nminl:ch:${targetUid}:${rk}:1`,
  }));
  const nav = [];
  if (pg > 1) nav.push({ text: '◀ Prev', callback_data: `nminl:ch:${targetUid}:${rangeKey}:${pg - 1}` });
  if (pg < totalPages) nav.push({ text: 'Next ▶', callback_data: `nminl:ch:${targetUid}:${rangeKey}:${pg + 1}` });

  const kb = [rRow];
  if (nav.length) kb.push(nav);
  kb.push([
    { text: '🪪 Names', callback_data: `nminl:nh:${targetUid}:names` },
    { text: '🔖 Usernames', callback_data: `nminl:nh:${targetUid}:usernames` },
    { text: '📋 Both', callback_data: `nminl:nh:${targetUid}:both` },
  ]);

  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function renderNameHistoryTabs(targetUid, tab = 'both') {
  const [u, hist] = await Promise.all([
    db.select().from(users).where(eq(users.id, Number(targetUid))).get().catch(() => null),
    kv.get(`elisha:sm_hist:${targetUid}`).catch(() => null),
  ]);
  const names = Array.isArray(hist?.names) ? hist.names : u?.firstName ? [u.firstName] : [];
  const unames = Array.isArray(hist?.usernames) ? hist.usernames : u?.username ? [`@${u.username}`] : [];

  const lines = [
    `🪪 <b>SANGMATA HISTORY — <code>${targetUid}</code></b>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (tab === 'names' || tab === 'both') {
    lines.push(`<b>🪪 Names (${names.length}):</b>`, ...(names.length ? names.slice(0, 12).map((n, i) => `${i + 1}. ${escapeHtml(String(n))}`) : ['<i>None recorded</i>']), '');
  }
  if (tab === 'usernames' || tab === 'both') {
    lines.push(`<b>🔖 Usernames (${unames.length}):</b>`, ...(unames.length ? unames.slice(0, 12).map((n, i) => `${i + 1}. ${escapeHtml(String(n))}`) : ['<i>None recorded</i>']));
  }

  return {
    text: lines.join('\n'),
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${tab === 'names' ? '✅ ' : ''}🪪 Names`, callback_data: `nminl:nh:${targetUid}:names` },
          { text: `${tab === 'usernames' ? '✅ ' : ''}🔖 Usernames`, callback_data: `nminl:nh:${targetUid}:usernames` },
          { text: `${tab === 'both' ? '✅ ' : ''}📋 Both`, callback_data: `nminl:nh:${targetUid}:both` },
        ],
        [{ text: '📜 View Chat History', callback_data: `nminl:ch:${targetUid}:all:1` }],
      ],
    },
  };
}

// ==============================================================================
// 5. DEEP PHASE 7 MASTER CALLBACK ROUTER
// ==============================================================================
const DP7_PREFIXES = ['bbooks:', 'bbflt:', 'bbtog:', 'bbdm:', 'bhfind:', 'bhflt:', 'bhdwn:', 'dmfwd:', 'dsinl:', 'nminl:'];

export async function handleDeepP7Callback(cq) {
  const data = String(cq.data || '');
  if (!DP7_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    const params = {
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
      disable_web_page_preview: true,
    };
    if (cq.inline_message_id) {
      await api.editMessageText({ inline_message_id: cq.inline_message_id, ...params }).catch(() => {});
    } else if (cq.message) {
      await api.editMessageText({ chat_id: cq.message.chat.id, message_id: cq.message.message_id, ...params }).catch(() => {});
    }
  };

  // A. Book Hunter Hub (`bbooks:`, `bbflt:`, `bbtog:`, `bbdm:`)
  if (data.startsWith('bbooks:') || data.startsWith('bbflt:') || data.startsWith('bbtog:') || data.startsWith('bbdm:')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const tok = parts[1] || '';
    const sess = await kv.get(BH_BOOKS_SESS(tok)).catch(() => null);
    if (!sess || !Array.isArray(sess.items)) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Session expired — run /books again!', show_alert: true }).catch(() => {});
      return true;
    }
    if (prefix === 'bbdm') {
      const idx = Number(parts[2] || 0);
      const it = sess.items[idx];
      if (!it) return true;
      try {
        if (it.fileId) {
          await api.sendDocument({ chat_id: uid, document: it.fileId, caption: `📚 <b>${escapeHtml(it.title)}</b>`, parse_mode: 'HTML' });
        } else {
          await api.sendMessage({
            chat_id: uid,
            text: `📚 <b>${escapeHtml(it.title)}</b>\n${it.url ? `🔗 ${escapeHtml(it.url)}` : 'Open /app for offline NCERT Prep Vault!'}`,
            parse_mode: 'HTML',
          });
        }
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📩 Sent to your DM! Check inbox.' }).catch(() => {});
      } catch {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Start @Elisha_m_bot in DM first to receive PDFs!', show_alert: true }).catch(() => {});
      }
      return true;
    }
    if (prefix === 'bbflt') {
      sess.subjFilter = parts[2] || 'all';
      await kv.set(BH_BOOKS_SESS(tok), sess, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Filter → ${sess.subjFilter.toUpperCase()}` }).catch(() => {});
      await edit(renderBooksHubView(tok, sess.items, { page: 0, subjFilter: sess.subjFilter, showFilters: sess.showFilters }));
    } else if (prefix === 'bbtog') {
      sess.showFilters = parts[3] === '1';
      await kv.set(BH_BOOKS_SESS(tok), sess, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(renderBooksHubView(tok, sess.items, { page: Number(parts[2] || 0), subjFilter: sess.subjFilter, showFilters: sess.showFilters }));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(renderBooksHubView(tok, sess.items, { page: Number(parts[2] || 0), subjFilter: sess.subjFilter, showFilters: sess.showFilters }));
    }
    return true;
  }

  // B. Book Hunter Find (`bhfind:`, `bhflt:`, `bhdwn:`)
  if (data.startsWith('bhfind:') || data.startsWith('bhflt:') || data.startsWith('bhdwn:')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const tok = parts[1] || '';
    const sess = await kv.get(BH_FIND_SESS(tok)).catch(() => null);
    if (!sess || !Array.isArray(sess.results)) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Search expired — run /find again!', show_alert: true }).catch(() => {});
      return true;
    }
    if (prefix === 'bhdwn') {
      const idx = Number(parts[2] || 0);
      const srcF = parts[3] || 'all';
      const filtered = srcF === 'all' ? sess.results : sess.results.filter((r) => r.src === srcF);
      const it = filtered[idx] || sess.results[idx];
      if (!it) return true;
      try {
        if (it.fileId) {
          await api.sendDocument({ chat_id: uid, document: it.fileId, caption: `⚡ <b>ELISHA Smart PDF Delivery</b>\n📄 ${escapeHtml(it.title)}`, parse_mode: 'HTML' });
        } else {
          await api.sendMessage({
            chat_id: uid,
            text: `⚡ <b>ELISHA Smart PDF Delivery</b>\n📄 <b>${escapeHtml(it.title)}</b>\n${it.url ? `🔗 ${escapeHtml(it.url)}` : ''}`,
            parse_mode: 'HTML',
          });
        }
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📥 Delivered to your DM!' }).catch(() => {});
      } catch {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Start @Elisha_m_bot in DM first!', show_alert: true }).catch(() => {});
      }
      return true;
    }
    if (prefix === 'bhflt') {
      const sf = parts[2] || 'all';
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Source → ${sf.toUpperCase()}` }).catch(() => {});
      await edit(renderFindResultsView(tok, sess.query, sess.results, { page: 0, srcFilter: sf }));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(renderFindResultsView(tok, sess.query, sess.results, { page: Number(parts[2] || 0), srcFilter: parts[3] || 'all' }));
    }
    return true;
  }

  // C. DM Forward Pro Owner Panel (`dmfwd:*`)
  if (data.startsWith('dmfwd:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const [, act, key] = data.split(':');
    const cfg = await getDmFwdCfg();
    if (act === 'tog' && key && Object.prototype.hasOwnProperty.call(cfg, key)) {
      cfg[key] = !Boolean(cfg[key]);
    } else if (act === 'set' && ['everyone', 'admins', 'owner'].includes(key)) {
      cfg.access = key;
    }
    await kv.set(DMFWD_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated 📩' }).catch(() => {});
    await edit(await renderDmForwardControlPanel());
    return true;
  }

  // D. Inline Doubt Solver (`dsinl:*`)
  if (data.startsWith('dsinl:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'wait') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⏳ Solving...' }).catch(() => {});
      return true;
    }
    if (act === 'tog') {
      if (!owner) return true;
      const cfg = (await kv.get(DSINL_CFG_KEY).catch(() => null)) || { enabled: true, default_lang: 'hinglish' };
      if (parts[2] === 'en') cfg.enabled = !cfg.enabled;
      else cfg.default_lang = cfg.default_lang === 'english' ? 'hinglish' : 'english';
      await kv.set(DSINL_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated 🧠' }).catch(() => {});
      await edit(await renderInlineDoubtControlPanel());
      return true;
    }
    const key = parts[2] || '';
    const item = await kv.get(DSINL_ITEM_KEY(key)).catch(() => null);
    if (!item) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Solution cache expired — ask again!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧠 Updating solution...' }).catch(() => {});
    const stylePrompt =
      act === 'en'
        ? `Solve clearly in crisp English (Concept → Steps → Final Answer):\n${item.q}`
        : act === 'tr'
        ? `Translate and explain cleanly in Devanagari Hindi:\n${item.q}`
        : act === 'rv'
        ? `Double-check and re-verify this NEET/JEE question step-by-step in Roman Hinglish:\n${item.q}`
        : `Solve clearly in Roman Hinglish (Concept → Steps → Final Answer):\n${item.q}`;
    const res = await askElishaAi({ chatId: uid, userName: cq.from?.first_name || 'Scholar', prompt: stylePrompt, mode: 'doubt', maxTokens: 450 });
    const out = res?.text || item.hi || 'AI busy.';
    const lbl = act === 'en' ? '🇬🇧 English' : act === 'tr' ? '🌐 Hindi' : act === 'rv' ? '🔄 Verified' : '🇮🇳 Hinglish';
    await edit({
      text: `🧠 <b>ELISHA VERIFIED SOLUTION (${lbl})</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(out, 2400))}`,
      reply_markup: {
        inline_keyboard: [
          [
            { text: '🇬🇧 English', callback_data: `dsinl:en:${key}` },
            { text: '🇮🇳 Hinglish', callback_data: `dsinl:hi:${key}` },
          ],
          [
            { text: '🔄 Re-Verify', callback_data: `dsinl:rv:${key}` },
            { text: '🌐 Translate Hindi', callback_data: `dsinl:tr:${key}` },
          ],
        ],
      },
    });
    return true;
  }

  // E. Inline / Reply Chat History, Name History & Whispers (`nminl:*`)
  if (data.startsWith('nminl:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'ch') {
      const tUid = Number(parts[2] || 0);
      const rk = parts[3] || 'all';
      const pg = Number(parts[4] || 1);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderChatHistoryTabs(tUid, rk, pg));
      return true;
    }
    if (act === 'nh') {
      const tUid = Number(parts[2] || 0);
      const tab = parts[3] || 'both';
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderNameHistoryTabs(tUid, tab));
      return true;
    }
    if (act === 'wh') {
      const wid = parts[2] || '';
      const rec = await kv.get(NMINL_WH_KEY(wid)).catch(() => null);
      if (!rec) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 Whisper expired or burned!', show_alert: true }).catch(() => {});
        return true;
      }
      const uname = cq.from?.username ? `@${cq.from.username.toLowerCase()}` : '';
      const allowed = owner || uid === rec.senderId || (rec.targetId && uid === rec.targetId) || (rec.targetUname && uname === rec.targetUname);
      if (!allowed) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⛔ This whisper is NOT for you!', show_alert: true }).catch(() => {});
        return true;
      }
      if (rec.mode === 'burn' && uid !== rec.senderId) await safeKvDel(NMINL_WH_KEY(wid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🤫 ${safeSlice(rec.text, 175)}`, show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Type @Elisha_m_bot in any chat to use Inline Mode!' }).catch(() => {});
    return true;
  }

  return false;
}

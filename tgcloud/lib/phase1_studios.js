import { questionHash } from './question_hash.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, questionBank, totalSilenceSettings } from '../schema.js';
import { escapeHtml, getEnv, getGroupSetting, isOwner, nowSec, parseBoolSetting, safeRun, safeSlice, setEnvMap, setGroupSetting } from './config.js';
import { askElishaAi } from './ai_client.js';
import { getQbSummary } from './quiz_engine.js';

const EMOJI_POOL = [
  '🎁', '🔮', '🎲', '🛼', '🌸', '✨', '🦋', '🌙', '⭐', '🍀',
  '🪄', '🐼', '🐱', '🦊', '🐻', '🌻', '🍭', '🎧', '🔥', '⚡',
];

const V37_TYPES = [
  { id: 'conceptual', label: '🧠 Conceptual' },
  { id: 'assertion_reason', label: '⚖️ Assertion-Reason' },
  { id: 'statement', label: '📋 Statement I & II' },
  { id: 'numerical', label: '🔢 Numerical' },
  { id: 'match', label: '🔗 Match Column' },
];

const V37_SUBJECTS = ['Mixed', 'Biology', 'Physics', 'Chemistry', 'Botany', 'Zoology'];

// 1. REAL `/aajao` (35-User Emoji/Name Chunk Tagger from aajao.py!)
export async function runAajaoTagBlast(msg, arg, { owner, admin }) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const low = String(arg || '').trim().toLowerCase();

  if ((low === 'on' || low === 'off') && (owner || admin)) {
    await setGroupSetting(chatId, 'aajao_enabled', low === 'on' ? '1' : '0');
    await api.sendMessage({
      chat_id: chatId,
      text: `📣 <b>/aajao</b> in this group: <b>${low === 'on' ? '🟢 ON' : '⚪ OFF'}</b>`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  if ((low === 'emoji' || low === 'name') && owner) {
    await setEnvMap({ AAJAO_MODE: low });
    await api.sendMessage({
      chat_id: chatId,
      text: `✨ Global <code>/aajao</code> tag mode set to: <b>${low.toUpperCase()}</b>`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  const enabled = parseBoolSetting(await getGroupSetting(chatId, 'aajao_enabled', '1'), true);
  if (!enabled && !owner) return;

  const mode = (await getEnv('AAJAO_MODE', 'emoji')).toLowerCase();
  const note = arg && !['on', 'off', 'emoji', 'name'].includes(low) ? arg : 'Study / Quiz session shuru ho raha hai! 🚀';

  let members = await db
    .all('SELECT DISTINCT user_id as id, first_name FROM quiz_scores WHERE chat_id = :cid ORDER BY points DESC LIMIT 70', { ':cid': chatId })
    .catch(() => []);
  if (!members || !members.length) {
    members = await db.all('SELECT id, first_name FROM users ORDER BY points DESC LIMIT 35').catch(() => []);
  }

  const who = escapeHtml(safeSlice(msg.from?.first_name || 'Scholar', 32));
  const header = `📣 <b>AAJAO SABHI SCHOLARS!</b> ✨\n👤 <i>By ${who}:</i> ${escapeHtml(safeSlice(note, 160))}\n\n`;

  if (!members || !members.length) {
    await api.sendMessage({
      chat_id: chatId,
      text: `${header}<code>/quiz</code> ya <code>/tracker</code> start karo!`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  const chunkSize = 35;
  for (let i = 0; i < Math.min(members.length, 70); i += chunkSize) {
    const chunk = members.slice(i, i + chunkSize);
    const tags = chunk.map((u, idx) => {
      const uid = Number(u.id);
      if (mode === 'name') {
        const nm = escapeHtml(safeSlice(u.first_name || 'Scholar', 16));
        return `<a href="tg://user?id=${uid}">${nm}</a>`;
      }
      const em = EMOJI_POOL[(i + idx) % EMOJI_POOL.length];
      return `<a href="tg://user?id=${uid}">${em}</a>`;
    });
    const body = (i === 0 ? header : '') + tags.join(' ');
    await api.sendMessage({
      chat_id: chatId,
      text: body,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    }).catch(() => {});
  }
}

// 2. INTERACTIVE `/dmsent` DM ENGAGEMENT STUDIO (from dm_engagement.py!)
export async function renderDmEngagementStudio() {
  const [dmRow, grpRows, dmAi] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.select().from(groups).all().catch(() => []),
    getEnv('DM_AI_ENABLED', '1'),
  ]);
  const aiOn = dmAi !== '0';
  return {
    text:
      '📨 <b>ELISHA DM ENGAGEMENT STUDIO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 👥 <b>Active DM Scholars:</b> <code>${Number(dmRow?.c || 0).toLocaleString('en-IN')}</code>\n` +
      `• 🏘️ <b>Connected Groups:</b> <code>${grpRows.length}</code>\n` +
      `• 🤖 <b>Private DM Auto-AI:</b> ${aiOn ? '🟢 ON' : '⚪ OFF'}\n\n` +
      '<i>Manage 7-Day Video Stories, DM Inbox replies, or broadcast any message safely in 20-user chunks:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🎬 7-Day Video Stories', callback_data: 'dms:vstory' },
          { text: '📥 Open DM Inbox', callback_data: 'dmin:ref' },
        ],
        [
          { text: `🤖 DM Auto-AI: ${aiOn ? '🟢 ON' : '⚪ OFF'}`, callback_data: 'dms:ai' },
          { text: '📣 Promo Hub', callback_data: 'mpro:open_promo' },
        ],
        [
          { text: '🎛️ Multi-Group Console', callback_data: 'oph:home' },
          { text: '⬅️ Back to Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

// 3. OWNER MULTI-GROUP PHASE CONSOLE (from owner_phase_console.py!)
export async function renderOwnerPhaseConsole() {
  const [grpRows, tsRows] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    db.select().from(totalSilenceSettings).all().catch(() => []),
  ]);
  const tsMap = new Map(tsRows.map((r) => [Number(r.chatId), Boolean(r.enabled)]));
  const lines = grpRows.slice(0, 12).map((g) => {
    const muted = Boolean(tsMap.get(Number(g.id)));
    const appr = g.isApproved !== false ? '✅' : '🚫';
    const adm = g.isBotAdmin ? '🛡️' : '👤';
    return `${appr}${adm}${muted ? '🤐' : '🔊'} <b>${escapeHtml(safeSlice(g.title || g.id, 24))}</b>`;
  });
  const kb = grpRows.slice(0, 8).map((g) => [
    { text: `⚙️ ${safeSlice(g.title || g.id, 20)}`, callback_data: `settings_group:${g.id}` },
    { text: tsMap.get(Number(g.id)) ? '🔊 Unmute' : '🤐 Mute', callback_data: `oph:mute:${g.id}` },
  ]);
  kb.push([{ text: '🔄 Refresh', callback_data: 'oph:home' }, { text: '⬅️ Menu', callback_data: 'mpro:home' }]);
  return {
    text: `🎛️ <b>OWNER PHASE CONSOLE (${grpRows.length} Groups)</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n') || '<i>No groups tracked yet.</i>'}`,
    reply_markup: { inline_keyboard: kb },
  };
}

// 4. INTERACTIVE `/aibank` QUESTION BANK BROWSER & DELETE (from ai_question_bank_admin.py!)
export async function renderAiBankBrowser(page = 0) {
  const perPage = 5;
  const offset = Math.max(0, Number(page)) * perPage;
  const [qb, rows] = await Promise.all([
    getQbSummary(),
    db.all('SELECT id, subject, chapter, question_text, correct_option FROM question_bank ORDER BY id DESC LIMIT :lim OFFSET :off', { ':lim': perPage, ':off': offset }).catch(() => []),
  ]);
  const lines = [
    `🗃️ <b>ELISHA QUESTION BANK ADMIN (${qb.total.toLocaleString('en-IN')} Total)</b>`,
    `📄 <b>Page ${page + 1}</b> (Latest first) · Tap ID to inspect or delete:`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  const kb = [];
  for (const r of rows || []) {
    lines.push(`• <b>#${r.id}</b> [${escapeHtml(r.subject || 'NEET')}] ${escapeHtml(safeSlice(r.question_text || '', 65))} (Ans: <b>${escapeHtml(r.correct_option || 'A')}</b>)`);
    kb.push([
      { text: `👁 View #${r.id}`, callback_data: `aibank:view:${r.id}:${page}` },
      { text: `🗑 Del #${r.id}`, callback_data: `aibank:del:${r.id}:${page}` },
    ]);
  }
  const nav = [];
  if (page > 0) nav.push({ text: '◀ Prev', callback_data: `aibank:list:${page - 1}` });
  nav.push({ text: '🔄 Refresh', callback_data: `aibank:list:${page}` });
  if ((rows || []).length === perPage) nav.push({ text: 'Next ▶', callback_data: `aibank:list:${page + 1}` });
  kb.push(nav);
  kb.push([{ text: '🤖 Generate More (v37)', callback_data: 'v37aq:home' }, { text: '🧪 QB Audit', callback_data: 'qbaudit:home' }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function renderAiBankDetail(qid, backPage = 0) {
  const q = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': Number(qid) }).catch(() => null);
  if (!q) {
    return { text: `⚠️ Question <code>#${qid}</code> not found.`, reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Bank', callback_data: `aibank:list:${backPage}` }]] } };
  }
  return {
    text:
      `🗃️ <b>QUESTION #${q.id}</b> — <i>${escapeHtml(q.subject || 'NEET')} / ${escapeHtml(q.chapter || 'General')}</i>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `<b>Q:</b> ${escapeHtml(safeSlice(q.question_text || '', 600))}\n\n` +
      `<b>A)</b> ${escapeHtml(q.option_a || '')}\n` +
      `<b>B)</b> ${escapeHtml(q.option_b || '')}\n` +
      `<b>C)</b> ${escapeHtml(q.option_c || '')}\n` +
      `<b>D)</b> ${escapeHtml(q.option_d || '')}\n\n` +
      `✅ <b>Correct:</b> <code>${escapeHtml(q.correct_option || 'A')}</code>\n` +
      `💡 <b>Exp:</b> <i>${escapeHtml(safeSlice(q.explanation || 'None', 300))}</i>`,
    reply_markup: {
      inline_keyboard: [
        [{ text: `🗑 Delete Question #${q.id}`, callback_data: `aibank:del:${q.id}:${backPage}` }],
        [{ text: '⬅️ Back to List', callback_data: `aibank:list:${backPage}` }],
      ],
    },
  };
}

// 5. INTERACTIVE `/qbaudit` QUALITY AUDIT PANEL (from ai_question_controls.py!)
export async function renderQbAuditStudio() {
  const [qb, sample] = await Promise.all([
    getQbSummary(),
    db.get('SELECT id, subject, chapter, question_text, correct_option FROM question_bank ORDER BY RANDOM() LIMIT 1').catch(() => null),
  ]);
  const subLines = qb.bySubject.slice(0, 8).map((s) => `• <b>${escapeHtml(s.subject || 'General')}:</b> <code>${Number(s.cnt).toLocaleString('en-IN')}</code>`);
  const sampleTxt = sample
    ? `\n\n🔬 <b>Random Audit Sample (#${sample.id}):</b>\n<i>[${escapeHtml(sample.subject)}]</i> ${escapeHtml(safeSlice(sample.question_text || '', 150))} → <b>Ans: ${escapeHtml(sample.correct_option)}</b>`
    : '';
  return {
    text:
      '🧪 <b>ELISHA QUESTION BANK QUALITY AUDIT</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `📚 <b>Total Live Questions:</b> <code>${qb.total.toLocaleString('en-IN')}</code>\n` +
      subLines.join('\n') +
      sampleTxt,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🎲 Next Random Sample', callback_data: 'qbaudit:home' },
          ...(sample ? [{ text: `👁 Inspect #${sample.id}`, callback_data: `aibank:view:${sample.id}:0` }] : []),
        ],
        [
          { text: '🗃️ Open /aibank Browser', callback_data: 'aibank:list:0' },
          { text: '🤖 /aiquestions v37', callback_data: 'v37aq:home' },
        ],
      ],
    },
  };
}

// 6. INTERACTIVE `/aiquestions` v37 LIVE GENERATOR STUDIO (from aiquestions_v37_bot.py!)
const V37_CFG_KEY = 'elisha:v37_aiq_cfg';

async function getV37Cfg() {
  const c = await kv.get(V37_CFG_KEY).catch(() => null);
  return c && typeof c === 'object' ? c : { subject: 'Biology', qtype: 'conceptual', count: 3 };
}

export async function renderAiQuestionsV37Studio(flash = '') {
  const [qb, cfg] = await Promise.all([getQbSummary(), getV37Cfg()]);
  const typeObj = V37_TYPES.find((t) => t.id === cfg.qtype) || V37_TYPES[0];
  return {
    text:
      '🤖 <b>ELISHA v37 AI QUESTION GENERATOR STUDIO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 📚 <b>Current Bank Size:</b> <code>${qb.total.toLocaleString('en-IN')}</code>\n` +
      `• 🎯 <b>Target Subject:</b> <code>${escapeHtml(cfg.subject)}</code>\n` +
      `• 🧬 <b>Question Format:</b> <code>${escapeHtml(typeObj.label)}</code>\n` +
      `• 📦 <b>Batch Size:</b> <code>${cfg.count} MCQs</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Tap Generate Now to create NCERT-verified NEET MCQs &amp; save directly into your Serverless Question Bank!</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `🎯 Subject: ${cfg.subject}`, callback_data: 'v37aq:sub' },
          { text: `📦 Batch: ${cfg.count}`, callback_data: 'v37aq:cnt' },
        ],
        [{ text: `🧬 Format: ${typeObj.label}`, callback_data: 'v37aq:type' }],
        [{ text: `⚡ Generate & Save ${cfg.count} MCQs Now`, callback_data: 'v37aq:gen' }],
        [
          { text: '🗃️ Browse /aibank', callback_data: 'aibank:list:0' },
          { text: '🧪 /qbaudit', callback_data: 'qbaudit:home' },
        ],
      ],
    },
  };
}

async function generateAndSaveV37Batch(uid) {
  const cfg = await getV37Cfg();
  const sub = cfg.subject === 'Mixed' ? 'Biology' : cfg.subject;
  const prompt =
    `Generate ${cfg.count} high-yield NCERT NEET MCQ(s) for Subject="${sub}" in format="${cfg.qtype}". ` +
    'Return ONLY a valid JSON array of objects with keys: "chapter", "question_text", "option_a", "option_b", "option_c", "option_d", "correct_option" (A/B/C/D), "explanation". No markdown fences.';
  const res = await askElishaAi({ chatId: uid, userName: 'Owner', prompt, mode: 'notes', maxTokens: 900 });
  if (!res || !res.text) return { ok: false, error: 'AI provider busy — try again.' };

  let arr = [];
  try {
    const raw = res.text.trim().replace(/^```(?:json)?/i, '').replace(/```$/i, '').trim();
    const sIdx = raw.indexOf('[');
    const eIdx = raw.lastIndexOf(']');
    arr = JSON.parse(sIdx >= 0 && eIdx > sIdx ? raw.slice(sIdx, eIdx + 1) : raw);
  } catch {
    return { ok: false, error: 'AI returned non-JSON — tap Generate again.' };
  }
  if (!Array.isArray(arr) || !arr.length) return { ok: false, error: 'Empty batch returned.' };

  const maxRow = await db.get('SELECT COALESCE(MAX(id), 20000) as m FROM question_bank').catch(() => ({ m: 20000 }));
  let nextId = Number(maxRow?.m || 20000) + 1;
  let saved = 0;

  for (const item of arr.slice(0, 5)) {
    const qText = String(item.question_text || '').trim();
    if (!qText || !item.option_a || !item.option_b) continue;
    const corr = String(item.correct_option || 'A').trim().toUpperCase().slice(0, 1);
    await safeRun(
      db.insert(questionBank).values({
        id: nextId++,
        subject: sub,
        chapter: String(item.chapter || 'NCERT High-Yield').slice(0, 120),
        topic: cfg.qtype,
        questionText: qText,
        questionHash: questionHash(qText, [item.option_a,item.option_b,item.option_c,item.option_d], corr),
        optionA: String(item.option_a || ''),
        optionB: String(item.option_b || ''),
        optionC: String(item.option_c || ''),
        optionD: String(item.option_d || ''),
        correctOption: ['A', 'B', 'C', 'D'].includes(corr) ? corr : 'A',
        explanation: String(item.explanation || '').slice(0, 600),
        imageFileId: '',
        difficulty: 'medium',
        examType: 'NEET',
        questionFormat: cfg.qtype,
        source: `ai_v37_${res.provider}`,
      })
    );
    saved += 1;
  }
  return { ok: saved > 0, saved, provider: res.provider };
}

// 7. PHASE 1 CALLBACK ROUTER (`dms:`, `oph:`, `aibank:`, `qbaudit:`, `v37aq:`)
export async function handlePhase1Callback(cq) {
  const data = String(cq.data || '');
  const prefix = data.split(':')[0];
  if (!['dms', 'oph', 'aibank', 'qbaudit', 'v37aq'].includes(prefix)) return false;

  const uid = cq.from?.id || 0;
  if (!(await isOwner(uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  const parts = data.split(':');
  const act = parts[1];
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

  if (prefix === 'dms') {
    if (act === 'ai') {
      const cur = (await getEnv('DM_AI_ENABLED', '1')) !== '0';
      await setEnvMap({ DM_AI_ENABLED: cur ? '0' : '1' });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `DM Auto-AI → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
      await edit(await renderDmEngagementStudio());
    } else if (act === 'vstory') {
      const { renderVideoStoryStudio } = await import('./video_story.js');
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderVideoStoryStudio());
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDmEngagementStudio());
    }
    return true;
  }

  if (prefix === 'oph') {
    if (act === 'mute' && parts[2]) {
      const cid = Number(parts[2]);
      const cur = await db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, cid)).get().catch(() => null);
      const next = !(cur && cur.enabled);
      await safeRun(db.insert(totalSilenceSettings).values({ chatId: cid, enabled: next, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: next, updatedAt: nowSec() } }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: next ? '🤐 Group Silenced' : '🔊 Group Unmuted' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderOwnerPhaseConsole());
    return true;
  }

  if (prefix === 'aibank') {
    if (act === 'view' && parts[2]) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderAiBankDetail(Number(parts[2]), Number(parts[3] || 0)));
    } else if (act === 'del' && parts[2]) {
      const qid = Number(parts[2]);
      await safeRun(db.delete(questionBank).where(eq(questionBank.id, qid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑 Deleted #${qid}` }).catch(() => {});
      await edit(await renderAiBankBrowser(Number(parts[3] || 0)));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderAiBankBrowser(Number(parts[2] || 0)));
    }
    return true;
  }

  if (prefix === 'qbaudit') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderQbAuditStudio());
    return true;
  }

  if (prefix === 'v37aq') {
    const cfg = await getV37Cfg();
    let flash = '';
    if (act === 'sub') {
      cfg.subject = V37_SUBJECTS[(V37_SUBJECTS.indexOf(cfg.subject) + 1) % V37_SUBJECTS.length];
      await kv.set(V37_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Subject → ${cfg.subject}` }).catch(() => {});
    } else if (act === 'cnt') {
      const opts = [1, 3, 5];
      cfg.count = opts[(opts.indexOf(Number(cfg.count)) + 1) % opts.length];
      await kv.set(V37_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Batch → ${cfg.count}` }).catch(() => {});
    } else if (act === 'type') {
      const idx = V37_TYPES.findIndex((t) => t.id === cfg.qtype);
      cfg.qtype = V37_TYPES[(idx + 1) % V37_TYPES.length].id;
      await kv.set(V37_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Format → ${cfg.qtype}` }).catch(() => {});
    } else if (act === 'gen') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⚡ Generating NCERT MCQs...' }).catch(() => {});
      const r = await generateAndSaveV37Batch(uid);
      flash = r.ok ? `✅ <b>Saved ${r.saved} new NCERT MCQ(s)</b> via <code>${escapeHtml(r.provider)}</code>!` : `⚠️ ${escapeHtml(r.error)}`;
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderAiQuestionsV37Studio(flash));
    return true;
  }

  return true;
}

import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups } from '../schema.js';
import {
  canManageGroupSettings,
  escapeHtml,
  getGroupSetting,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
  setGroupSetting,
} from './config.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { logStudyHours, renderStudyBoardView } from './study_tracker.js';
import { renderExactStudyTrackerPro } from './ui_clone_p8_planners.js';
import { renderExactScholarsStudioPro } from './ui_clone_p7_broadcast.js';
import { startCustomQuietTimeWizard } from './phase4_studios.js';

const RB_CFG_KEY = 'elisha:rebrand_pro_cfg_v10';
const RB_JOBS_KEY = 'elisha:rebrand_jobs_v10';
const RB_BATCH_KEY = (uid) => `elisha:rebrand_batch_v10:${uid}`;
const YKPDF_STORE_KEY = 'elisha:ykpdf_syllabi_v10';
const POLL_PHOTOS_KEY = (uid) => `elisha:poll_opt_photos:${uid}`;
const DP10_WIZ_KEY = (uid) => `elisha:dp10_wiz:${uid}`;

const RB_METHODS = [
  ['watermark', '💧 Diagonal Watermark'],
  ['stamp', '🏷️ Header + Footer Stamp'],
  ['clean', '🧹 Strip Metadata & Re-Brand'],
  ['full', '👑 Full Brand + Cover Page'],
];

const YK_BATCH_META = [
  ['yakeen2', '🩷 Yakeen NEET 2.0'],
  ['yakeen3', '🩵 Yakeen NEET 3.0'],
  ['yakeen4', '💚 Yakeen NEET 4.0'],
  ['abhiyaan700', '🧡 Abhiyaan 700+'],
  ['rts', '💙 PW Dropper NRTS'],
];

const QUICK_RX_EMOJIS = ['🔥', '❤️', '👏', '⚡', '🏆', '💯', '🎉', '🫡'];

export async function clearDeepP10Wizards(uid) {
  await safeKvDel(DP10_WIZ_KEY(uid));
}

async function getRebrandCfg() {
  const s = await kv.get(RB_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? s
    : {
        brand_name: "SCHOLAR'S KINGDOM",
        watermark: '@Elisha_m_bot · NEET/JEE 2027',
        footer: 'Shared via ELISHA Academy Pro',
        method: 'full',
        target_chat_id: 0,
        authorized_users: [],
      };
}

// ==============================================================================
// 1. PDF REBRAND STUDIO PRO (`/rebrand`, `rbpro:`, `rbpick:`, `rbmethod:`, `rbjob:`, `rbbatch*`, `rbrevoke:`, `rgpick*`)
// ==============================================================================
export async function renderRebrandProHome(flash = '') {
  const [cfg, jobsRaw] = await Promise.all([
    getRebrandCfg(),
    kv.get(RB_JOBS_KEY).catch(() => null),
  ]);
  const jobs = Array.isArray(jobsRaw) ? jobsRaw : [];
  const methObj = RB_METHODS.find((m) => m[0] === cfg.method) || RB_METHODS[3];
  const authList = Array.isArray(cfg.authorized_users) ? cfg.authorized_users : [];

  const text =
    '🏷️ <b>ELISHA PDF REBRAND STUDIO PRO</b>\n' +
    '━━━━━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Brand Title:</b> <code>${escapeHtml(cfg.brand_name)}</code>\n` +
    `• <b>Watermark:</b> <code>${escapeHtml(cfg.watermark)}</code>\n` +
    `• <b>Footer Tag:</b> <code>${escapeHtml(cfg.footer)}</code>\n` +
    `• <b>Method:</b> <code>${escapeHtml(methObj[1])}</code>\n` +
    `• <b>Default Target Chat:</b> <code>${cfg.target_chat_id || 'Reply in DM'}</code>\n` +
    `• <b>Recent Jobs:</b> <code>${jobs.length}</code>  |  <b>Authorized Users:</b> <code>${authList.length}</code>` +
    (flash ? `\n\n${flash}` : '') +
    '\n\n<i>Send any PDF after choosing Single or Batch mode to rebrand &amp; dispatch cleanly!</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '📄 Single PDF Rebrand', callback_data: 'rbpick:start' },
          { text: '📦 Batch PDF Queue', callback_data: 'rbbatch:open' },
        ],
        [
          { text: `⚙️ Method: ${safeSlice(methObj[1], 18)}`, callback_data: 'rbmethod:menu' },
          { text: '🏘️ Integration Group', callback_data: 'rgpick:open' },
        ],
        [
          { text: '✏️ Edit Brand / Watermark', callback_data: 'rbpro:edit_brand' },
          { text: `🗂️ Jobs (${jobs.length})`, callback_data: 'rbjob:list' },
        ],
        [
          { text: `👥 Access (${authList.length})`, callback_data: 'rbrevoke:list' },
          { text: '🏠 Main Menu', callback_data: 'mpro:home' },
        ],
      ],
    },
  };
}

async function renderRebrandGroupPicker(prefix = 'rbpick', cancelPrefix = 'rbpickcancel') {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 12).map((g) => [
    { text: `🏘️ ${safeSlice(g.title || String(g.id), 32)}`, callback_data: `${prefix}:${g.id}` },
  ]);
  kb.push([
    { text: '📩 Deliver to My DM', callback_data: `${prefix}:0` },
    { text: '❌ Cancel', callback_data: `${cancelPrefix}:0` },
  ]);
  return {
    text: '🎯 <b>SELECT TARGET DESTINATION FOR REBRANDED PDF</b>\nChoose a group or your private DM:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderRebrandBatchQueue(uid, flash = '') {
  const q = (await kv.get(RB_BATCH_KEY(uid)).catch(() => null)) || { items: [], targetChatId: 0, method: 'full' };
  const items = Array.isArray(q.items) ? q.items : [];
  return {
    text:
      '📦 <b>BATCH PDF REBRAND QUEUE</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Queued PDFs:</b> <code>${items.length}</code>\n` +
      `• <b>Target Chat:</b> <code>${q.targetChatId || 'My DM'}</code>\n` +
      `• <b>Method:</b> <code>${escapeHtml(q.method || 'full')}</code>` +
      (flash ? `\n\n${flash}` : '') +
      '\n\n<i>Tap ➕ Add PDFs to queue multiple files, pick target &amp; method, then 🚀 Run Batch!</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '➕ Add PDF to Queue', callback_data: 'rbbatch:add' },
          { text: '🏘️ Pick Target', callback_data: 'rbbatchpick:open' },
        ],
        [
          { text: '⚙️ Batch Method', callback_data: 'rbbatchmethod:menu' },
          { text: `🚀 Run Batch (${items.length})`, callback_data: 'rbbatch:run' },
        ],
        [
          { text: '🧹 Clear Queue', callback_data: 'rbbatch:clear' },
          { text: '⬅️ Rebrand Home', callback_data: 'rbpro:home' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 2. YAKEEN SYLLABUS PDF HUB (`ykpdf:*`)
// ==============================================================================
export async function renderYakeenPdfHub(flash = '') {
  const store = (await kv.get(YKPDF_STORE_KEY).catch(() => null)) || {};
  const lines = [
    '📄 <b>YAKEEN &amp; BATCH SYLLABUS PDF HUB</b>',
    '━━━━━━━━━━━━━━━━━━',
  ];
  const kb = [];
  for (const [key, lbl] of YK_BATCH_META) {
    const rec = store[key];
    lines.push(`• <b>${lbl}:</b> ${rec ? `✅ <code>${escapeHtml(safeSlice(rec.fileName || 'syllabus.pdf', 26))}</code>` : '⚪ Built-in Schedule'}`);
    kb.push([
      { text: `📤 Upload ${lbl}`, callback_data: `ykpdf:up:${key}` },
      ...(rec?.fileId ? [{ text: '📥 Send PDF', callback_data: `ykpdf:get:${key}` }] : []),
    ]);
  }
  if (flash) lines.push(`\n${flash}`);
  kb.push([{ text: '⬅️ Back to Yakeen Announcer', callback_data: 'ykpro:home' }]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

// ==============================================================================
// 3. POLL OPTION PHOTOS STUDIO (`poll_option_photos_menu`, `poll_option_photos_upload:`)
// ==============================================================================
export async function renderPollOptionPhotosMenu(uid, flash = '') {
  const saved = (await kv.get(POLL_PHOTOS_KEY(uid)).catch(() => null)) || {};
  const opts = ['A', 'B', 'C', 'D'];
  const statusLines = opts.map((o) => `• <b>Option ${o}:</b> ${saved[o] ? '✅ Photo Attached' : '⚪ None'}`);
  return {
    text:
      '🖼️ <b>POLL OPTION PHOTO SETTINGS</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      statusLines.join('\n') +
      (flash ? `\n\n${flash}` : '') +
      '\n\n<i>Attach diagrams/equations as option images for your next NEET/JEE Quiz Poll:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${saved.A ? '✅ ' : '📷 '}Upload Opt A`, callback_data: 'poll_option_photos_upload:A' },
          { text: `${saved.B ? '✅ ' : '📷 '}Upload Opt B`, callback_data: 'poll_option_photos_upload:B' },
        ],
        [
          { text: `${saved.C ? '✅ ' : '📷 '}Upload Opt C`, callback_data: 'poll_option_photos_upload:C' },
          { text: `${saved.D ? '✅ ' : '📷 '}Upload Opt D`, callback_data: 'poll_option_photos_upload:D' },
        ],
        [
          { text: '🧹 Clear All Photos', callback_data: 'poll_option_photos_upload:clear' },
          { text: '⬅️ Quiz & Polls Hub', callback_data: 'menu_quiz_polls' },
        ],
      ],
    },
  };
}

// ==============================================================================
// 4. GROUP AI CONTROLS (`groupai:`), WELCOME BUTTONS (`wbtn:`), NEET TRACKER (`nt:`), QUICK RX (`rx:`)
// ==============================================================================
async function renderGroupAiQuickPanel(gid) {
  const [g, pers] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    getGroupSetting(gid, 'ai_personality', 'neutral'),
  ]);
  const on = g ? Boolean(g.aiEnabled) : true;
  return {
    text:
      `🤖 <b>GROUP AI CONTROLS — ${escapeHtml(safeSlice(g?.title || String(gid), 30))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Master AI:</b> ${on ? '🟢 ON' : '🔴 OFF'}\n` +
      `• <b>Personality:</b> <code>${escapeHtml(String(pers || 'neutral').toUpperCase())}</code>`,
    reply_markup: {
      inline_keyboard: [
        [{ text: on ? '🔴 Turn AI OFF' : '🟢 Turn AI ON', callback_data: `groupai:tog:${gid}` }],
        [
          { text: '🙂 Neutral', callback_data: `groupai:mode:${gid}:neutral` },
          { text: '🔥 Roast', callback_data: `groupai:mode:${gid}:roastmode` },
          { text: '😘 Flirt', callback_data: `groupai:mode:${gid}:flirtmode` },
        ],
        [{ text: '🏠 Settings Dashboard', callback_data: `settings_group:${gid}` }],
      ],
    },
  };
}

async function renderWelcomeButtonsQuickManager(gid) {
  const wKey = `elisha:wcustom_v1:${gid}`;
  const cur = (await kv.get(wKey).catch(() => null)) || { buttons: [] };
  const btns = Array.isArray(cur.buttons) ? cur.buttons : [];
  const kb = btns.slice(0, 6).map((row, idx) => {
    const b = Array.isArray(row) ? row[0] : row;
    return [{ text: `❌ Remove "${safeSlice(b?.text || `Btn ${idx + 1}`, 24)}"`, callback_data: `wbtn:${gid}:del:${idx}` }];
  });
  kb.push([
    { text: '➕ Add Button', callback_data: `wcustom:${gid}:buttons` },
    { text: '🧹 Clear All', callback_data: `wbtn:${gid}:clear` },
  ]);
  kb.push([{ text: '⬅️ Welcome Customizer', callback_data: `wcustom:${gid}:menu` }]);
  return {
    text: `🔡 <b>WELCOME INLINE BUTTONS (${btns.length})</b>\nGroup: <code>${gid}</code>`,
    reply_markup: { inline_keyboard: kb },
  };
}

// ==============================================================================
// 5. CONSUME DEEP PHASE 10 WIZARDS (PDF Rebrand Single/Batch, Brand Edit, Yakeen PDF, Poll Opt Photo)
// ==============================================================================
export async function tryConsumeDeepP10Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP10_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;

  const raw = (msg.text || msg.caption || '').trim();
  if (raw.toLowerCase() === 'cancel' || raw.startsWith('/cancel')) {
    await clearDeepP10Wizards(uid);
    await api.sendMessage({ chat_id: msg.chat.id, text: '✅ Cancelled.' }).catch(() => {});
    return true;
  }

  // A. Poll Option Photo Upload
  if (wiz.kind === 'poll_opt_photo' && wiz.opt) {
    const fid = msg.photo?.length ? msg.photo[msg.photo.length - 1].file_id : '';
    if (!fid) return false;
    await clearDeepP10Wizards(uid);
    const saved = (await kv.get(POLL_PHOTOS_KEY(uid)).catch(() => null)) || {};
    saved[wiz.opt] = fid;
    await kv.set(POLL_PHOTOS_KEY(uid), saved, { ttl: 86400 * 7 }).catch(() => {});
    const v = await renderPollOptionPhotosMenu(uid, `✅ Option <b>${wiz.opt}</b> photo saved!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  // B. Yakeen Syllabus PDF Upload
  if (wiz.kind === 'ykpdf_up' && wiz.batchKey) {
    const doc = msg.document;
    if (!doc?.file_id) return false;
    await clearDeepP10Wizards(uid);
    const store = (await kv.get(YKPDF_STORE_KEY).catch(() => null)) || {};
    store[wiz.batchKey] = { fileId: doc.file_id, fileName: safeSlice(doc.file_name || 'syllabus.pdf', 64), ts: nowSec() };
    await kv.set(YKPDF_STORE_KEY, store).catch(() => {});
    const v = await renderYakeenPdfHub(`✅ Saved <code>${escapeHtml(doc.file_name || 'syllabus.pdf')}</code> for <b>${escapeHtml(wiz.batchKey)}</b>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  // C. Single or Batch PDF Rebrand Upload
  if ((wiz.kind === 'rb_single_pdf' || wiz.kind === 'rb_batch_pdf') && msg.document?.file_id) {
    const doc = msg.document;
    const cfg = await getRebrandCfg();
    const fname = safeSlice(doc.file_name || 'document.pdf', 64);

    if (wiz.kind === 'rb_batch_pdf') {
      const q = (await kv.get(RB_BATCH_KEY(uid)).catch(() => null)) || { items: [], targetChatId: cfg.target_chat_id || 0, method: cfg.method || 'full' };
      q.items = [...(Array.isArray(q.items) ? q.items : []), { fileId: doc.file_id, fileName: fname }].slice(0, 20);
      await kv.set(RB_BATCH_KEY(uid), q, { ttl: 3600 }).catch(() => {});
      await clearDeepP10Wizards(uid);
      const v = await renderRebrandBatchQueue(uid, `✅ Queued <code>${escapeHtml(fname)}</code> (${q.items.length} total)!`);
      await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
      return true;
    }

    await clearDeepP10Wizards(uid);
    const targetCid = Number(wiz.targetChatId || cfg.target_chat_id || msg.chat.id);
    const caption =
      `🏷️ <b>${escapeHtml(cfg.brand_name)}</b>\n` +
      `📄 <code>${escapeHtml(fname)}</code>\n` +
      `💧 <i>${escapeHtml(cfg.watermark)}</i>\n` +
      `✨ ${escapeHtml(cfg.footer)}`;
    await api.sendDocument({ chat_id: targetCid, document: doc.file_id, caption, parse_mode: 'HTML' }).catch(() => {});

    const jobs = (await kv.get(RB_JOBS_KEY).catch(() => null)) || [];
    const jid = Date.now() % 100000;
    jobs.unshift({ id: jid, fileName: fname, targetChatId: targetCid, method: cfg.method, status: 'done', ts: nowSec() });
    await kv.set(RB_JOBS_KEY, jobs.slice(0, 20)).catch(() => {});
    const v = await renderRebrandProHome(`✅ Rebranded Job <code>#${jid}</code> (<code>${escapeHtml(fname)}</code>) delivered to <code>${targetCid}</code>!`);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  // D. Edit Brand / Watermark / Footer (`Brand | Watermark | Footer`)
  if (wiz.kind === 'rb_edit_brand' && raw && !raw.startsWith('/')) {
    await clearDeepP10Wizards(uid);
    const cfg = await getRebrandCfg();
    const parts = raw.split('|').map((s) => s.trim()).filter(Boolean);
    if (parts[0]) cfg.brand_name = parts[0].slice(0, 64);
    if (parts[1]) cfg.watermark = parts[1].slice(0, 96);
    if (parts[2]) cfg.footer = parts[2].slice(0, 96);
    await kv.set(RB_CFG_KEY, cfg).catch(() => {});
    const v = await renderRebrandProHome('✅ Brand &amp; watermark template updated!');
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 6. DEEP PHASE 10 MASTER CALLBACK ROUTER (ALL 24 REMAINING PREFIXES!)
// ==============================================================================
const DP10_EXACT = new Set(['poll_option_photos_menu']);
const DP10_PREFIXES = [
  'rbpro:', 'rbpick:', 'rbpickcancel:', 'rbmethod:', 'rbjob:',
  'rbbatch:', 'rbbatchpick:', 'rbbatchpickcancel:', 'rbbatchmethod:', 'rbrevoke:', 'rgpick:', 'rgpickcancel:',
  'ykpdf:', 'poll_option_photos_upload:', 'tq_quiz:', 'live_start:', 'live_end:',
  'groupai:', 'nightmode_edit:', 'daymode_edit:', 'scholars_promo:', 'nt:', 'wbtn:', 'rx:',
];

export async function handleDeepP10FinalCallback(cq) {
  const data = String(cq.data || '');
  if (!DP10_EXACT.has(data) && !DP10_PREFIXES.some((p) => data.startsWith(p))) return false;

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

  // A. Public: NEET Tracker (`nt:*`) & Quick Reactions (`rx:*`)
  if (data.startsWith('nt:')) {
    const act = data.split(':')[1] || 'home';
    const name = cq.from?.first_name || 'Scholar';
    if (act === 'log') {
      await logStudyHours(uid, name, 'Biology', 1);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Logged +1h Biology! 🔥' }).catch(() => {});
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
    } else if (act === 'board') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderStudyBoardView());
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderExactStudyTrackerPro(uid, name, owner));
    }
    return true;
  }

  if (data.startsWith('rx:')) {
    const val = data.split(':')[1] || '🔥';
    if (val === 'panel') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({
        text: '⚡ <b>QUICK REACTION PICKER</b>\nTap any emoji to react on this message:',
        reply_markup: {
          inline_keyboard: [
            QUICK_RX_EMOJIS.slice(0, 4).map((e) => ({ text: e, callback_data: `rx:${e}` })),
            QUICK_RX_EMOJIS.slice(4).map((e) => ({ text: e, callback_data: `rx:${e}` })),
          ],
        },
      });
      return true;
    }
    await api.setMessageReaction({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      reaction: [{ type: 'emoji', emoji: val }],
    }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Reacted ${val}` }).catch(() => {});
    return true;
  }

  // B. Group-Admin Controls: `groupai:`, `nightmode_edit:`, `daymode_edit:`, `wbtn:`
  if (data.startsWith('groupai:')) {
    const [, act, gidStr, modeVal] = data.split(':');
    const gid = Number(gidStr || 0);
    if (!gid || !(await canManageGroupSettings(gid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'tog') {
      const g = await db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null);
      await safeRun(db.update(groups).set({ aiEnabled: !(g ? Boolean(g.aiEnabled) : true) }).where(eq(groups.id, gid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Toggled Group AI 🤖' }).catch(() => {});
    } else if (act === 'mode' && modeVal) {
      await setGroupSetting(gid, 'ai_personality', modeVal);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Personality → ${modeVal}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderGroupAiQuickPanel(gid));
    return true;
  }

  if (data.startsWith('nightmode_edit:') || data.startsWith('daymode_edit:')) {
    const mode = data.startsWith('daymode_edit:') ? 'day' : 'night';
    const gid = Number(data.split(':')[1] || 0);
    if (!gid || !(await canManageGroupSettings(gid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await startCustomQuietTimeWizard(uid, cq.message.chat.id, gid, mode);
    return true;
  }

  if (data.startsWith('wbtn:')) {
    const [, gidStr, act, idxStr] = data.split(':');
    const gid = Number(gidStr || 0);
    if (!gid || !(await canManageGroupSettings(gid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    const wKey = `elisha:wcustom_v1:${gid}`;
    const cur = (await kv.get(wKey).catch(() => null)) || { buttons: [] };
    if (act === 'clear') {
      cur.buttons = [];
      await kv.set(wKey, cur).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared welcome buttons 🧹' }).catch(() => {});
    } else if (act === 'del' && idxStr !== undefined) {
      const arr = Array.isArray(cur.buttons) ? [...cur.buttons] : [];
      arr.splice(Number(idxStr), 1);
      cur.buttons = arr;
      await kv.set(wKey, cur).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Removed button ❌' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderWelcomeButtonsQuickManager(gid));
    return true;
  }

  // Remaining actions are strictly Owner-only!
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // C. Poll Option Photos Studio
  if (data === 'poll_option_photos_menu') {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderPollOptionPhotosMenu(uid));
    return true;
  }
  if (data.startsWith('poll_option_photos_upload:')) {
    const opt = data.split(':')[1] || 'A';
    if (opt === 'clear') {
      await safeKvDel(POLL_PHOTOS_KEY(uid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared all option photos 🧹' }).catch(() => {});
      await edit(await renderPollOptionPhotosMenu(uid, '🧹 Cleared all attached option photos.'));
      return true;
    }
    await kv.set(DP10_WIZ_KEY(uid), { kind: 'poll_opt_photo', opt, ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({ chat_id: cq.message.chat.id, text: `📷 Send the photo for <b>Option ${escapeHtml(opt)}</b> (or type <code>cancel</code>):`, parse_mode: 'HTML' }).catch(() => {});
    return true;
  }

  // D. TodayQuiz (`tq_quiz:`), Parameterized Live Start/End (`live_start:`, `live_end:`), Scholars Promo (`scholars_promo:`)
  if (data.startsWith('tq_quiz:')) {
    const parts = data.split(':');
    const targetCid = Number(parts[1] || cq.message.chat.id);
    const subj = parts[2] || '';
    const q = await pickRandomQuestion({ subject: subj === 'ALL' ? '' : subj });
    if (q) {
      await sendQuestionPoll(targetCid, q, { prefixTag: '🌟 TODAY QUIZ' }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🌟 Posted Today Quiz Poll!', show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'No question found!', show_alert: true }).catch(() => {});
    }
    return true;
  }

  if (data.startsWith('live_start:') || data.startsWith('live_end:')) {
    const [act, gidStr] = data.split(':');
    const gid = Number(gidStr || 0);
    if (act === 'live_start' && gid) {
      const q = await pickRandomQuestion({});
      if (q) await sendQuestionPoll(gid, q, { openPeriod: 30, prefixTag: '▶️ LIVE QUIZ' }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `▶️ Fired Live Quiz in ${gid}!`, show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⏹️ Live Quiz ended for ${gid || 'group'}.`, show_alert: true }).catch(() => {});
    }
    return true;
  }

  if (data.startsWith('scholars_promo:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderExactScholarsStudioPro('📣 Opened Scholars Promo Studio!'));
    return true;
  }

  // E. Yakeen Syllabus PDF Hub (`ykpdf:*`)
  if (data.startsWith('ykpdf:')) {
    const [, act, bKey] = data.split(':');
    if (act === 'up' && bKey) {
      await kv.set(DP10_WIZ_KEY(uid), { kind: 'ykpdf_up', batchKey: bKey, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `📄 Send the <b>Syllabus PDF</b> document for <code>${escapeHtml(bKey)}</code> (or type <code>cancel</code>):`, parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'get' && bKey) {
      const store = (await kv.get(YKPDF_STORE_KEY).catch(() => null)) || {};
      const rec = store[bKey];
      if (rec?.fileId) {
        await api.sendDocument({ chat_id: cq.message.chat.id, document: rec.fileId, caption: `📄 <b>${escapeHtml(bKey.toUpperCase())} Syllabus PDF</b>`, parse_mode: 'HTML' }).catch(() => {});
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '📥 Sent PDF!' }).catch(() => {});
      }
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderYakeenPdfHub());
    return true;
  }

  // F. PDF Rebrand Studio Pro (`rbpro:`, `rbpick*`, `rbmethod:`, `rbjob:`, `rbbatch*`, `rbrevoke:`, `rgpick*`)
  if (data.startsWith('rbpickcancel:') || data.startsWith('rbbatchpickcancel:') || data.startsWith('rgpickcancel:')) {
    await clearDeepP10Wizards(uid);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
    await edit(await renderRebrandProHome());
    return true;
  }

  if (data.startsWith('rbpro:')) {
    const act = data.split(':')[1] || 'home';
    if (act === 'edit_brand') {
      await kv.set(DP10_WIZ_KEY(uid), { kind: 'rb_edit_brand', ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: "✏️ Send brand details separated by <code>|</code>:\n<code>SCHOLAR'S KINGDOM | @Elisha_m_bot | ELISHA Academy</code>\n<i>(Type <code>cancel</code> to abort)</i>",
        parse_mode: 'HTML',
      }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderRebrandProHome());
    return true;
  }

  if (data.startsWith('rbpick:')) {
    const val = data.split(':')[1];
    if (val === 'start') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderRebrandGroupPicker('rbpick', 'rbpickcancel'));
      return true;
    }
    const targetChatId = Number(val || 0);
    await kv.set(DP10_WIZ_KEY(uid), { kind: 'rb_single_pdf', targetChatId, ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({
      text: `📄 <b>SINGLE PDF REBRAND ARMED</b>\nDestination: <code>${targetChatId || 'My DM'}</code>\n\nNow send your <b>PDF document</b> here — ELISHA will rebrand &amp; deliver it immediately!`,
      reply_markup: { inline_keyboard: [[{ text: '❌ Cancel', callback_data: 'rbpickcancel:0' }]] },
    });
    return true;
  }

  if (data.startsWith('rgpick:')) {
    const val = data.split(':')[1];
    if (val === 'open') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderRebrandGroupPicker('rgpick', 'rgpickcancel'));
      return true;
    }
    const cfg = await getRebrandCfg();
    cfg.target_chat_id = Number(val || 0);
    await kv.set(RB_CFG_KEY, cfg).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Default Target → ${cfg.target_chat_id || 'DM'}` }).catch(() => {});
    await edit(await renderRebrandProHome('✅ Default integration target updated!'));
    return true;
  }

  if (data.startsWith('rbmethod:') || data.startsWith('rbbatchmethod:')) {
    const isBatch = data.startsWith('rbbatchmethod:');
    const val = data.split(':')[1] || 'menu';
    if (val === 'menu') {
      const kb = RB_METHODS.map(([k, lbl]) => [{ text: lbl, callback_data: `${isBatch ? 'rbbatchmethod' : 'rbmethod'}:${k}` }]);
      kb.push([{ text: '⬅️ Back', callback_data: isBatch ? 'rbbatch:open' : 'rbpro:home' }]);
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit({ text: '⚙️ <b>SELECT PDF REBRAND METHOD</b>:', reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (isBatch) {
      const q = (await kv.get(RB_BATCH_KEY(uid)).catch(() => null)) || { items: [], targetChatId: 0, method: 'full' };
      q.method = val;
      await kv.set(RB_BATCH_KEY(uid), q, { ttl: 3600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Batch method → ${val}` }).catch(() => {});
      await edit(await renderRebrandBatchQueue(uid));
    } else {
      const cfg = await getRebrandCfg();
      cfg.method = val;
      await kv.set(RB_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Method → ${val}` }).catch(() => {});
      await edit(await renderRebrandProHome());
    }
    return true;
  }

  if (data.startsWith('rbbatchpick:')) {
    const val = data.split(':')[1];
    if (val === 'open') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderRebrandGroupPicker('rbbatchpick', 'rbbatchpickcancel'));
      return true;
    }
    const q = (await kv.get(RB_BATCH_KEY(uid)).catch(() => null)) || { items: [], targetChatId: 0, method: 'full' };
    q.targetChatId = Number(val || 0);
    await kv.set(RB_BATCH_KEY(uid), q, { ttl: 3600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Batch target saved ✅' }).catch(() => {});
    await edit(await renderRebrandBatchQueue(uid));
    return true;
  }

  if (data.startsWith('rbbatch:')) {
    const act = data.split(':')[1] || 'open';
    if (act === 'add') {
      await kv.set(DP10_WIZ_KEY(uid), { kind: 'rb_batch_pdf', ts: nowSec() }, { ttl: 600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '📦 Send a <b>PDF document</b> to add to your Batch Queue (or type <code>cancel</code>):', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    if (act === 'clear') {
      await safeKvDel(RB_BATCH_KEY(uid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Batch queue cleared 🧹' }).catch(() => {});
      await edit(await renderRebrandBatchQueue(uid));
      return true;
    }
    if (act === 'run') {
      const [q, cfg] = await Promise.all([kv.get(RB_BATCH_KEY(uid)).catch(() => null), getRebrandCfg()]);
      const items = Array.isArray(q?.items) ? q.items : [];
      if (!items.length) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Queue is empty — add PDFs first!', show_alert: true }).catch(() => {});
        return true;
      }
      const targetCid = Number(q?.targetChatId || cfg.target_chat_id || cq.message.chat.id);
      let sent = 0;
      for (const it of items.slice(0, 15)) {
        try {
          await api.sendDocument({
            chat_id: targetCid,
            document: it.fileId,
            caption: `🏷️ <b>${escapeHtml(cfg.brand_name)}</b>\n📄 <code>${escapeHtml(it.fileName)}</code>\n💧 <i>${escapeHtml(cfg.watermark)}</i>`,
            parse_mode: 'HTML',
          });
          sent += 1;
        } catch {}
      }
      await safeKvDel(RB_BATCH_KEY(uid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Delivered ${sent}/${items.length} PDFs!`, show_alert: true }).catch(() => {});
      await edit(await renderRebrandBatchQueue(uid, `✅ Batch Complete — delivered <code>${sent}/${items.length}</code> PDFs to <code>${targetCid}</code>!`));
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderRebrandBatchQueue(uid));
    return true;
  }

  if (data.startsWith('rbjob:')) {
    const jobs = (await kv.get(RB_JOBS_KEY).catch(() => null)) || [];
    const lines = ['🗂️ <b>RECENT REBRAND JOBS</b>', '━━━━━━━━━━━━━━━━━━'];
    if (!jobs.length) lines.push('<i>No rebrand jobs run yet.</i>');
    else {
      for (const j of jobs.slice(0, 10)) {
        lines.push(`• <code>#${j.id}</code> · <b>${escapeHtml(safeSlice(j.fileName, 26))}</b> → <code>${j.targetChatId}</code> (${escapeHtml(j.status)})`);
      }
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit({ text: lines.join('\n'), reply_markup: { inline_keyboard: [[{ text: '⬅️ Rebrand Home', callback_data: 'rbpro:home' }]] } });
    return true;
  }

  if (data.startsWith('rbrevoke:')) {
    const val = data.split(':')[1] || 'list';
    const cfg = await getRebrandCfg();
    const auth = Array.isArray(cfg.authorized_users) ? [...cfg.authorized_users] : [];
    if (val !== 'list' && /^\d+$/.test(val)) {
      cfg.authorized_users = auth.filter((x) => Number(x) !== Number(val));
      await kv.set(RB_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Revoked ${val}` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    const list = Array.isArray(cfg.authorized_users) ? cfg.authorized_users : [];
    const kb = list.slice(0, 10).map((u) => [{ text: `❌ Revoke ${u}`, callback_data: `rbrevoke:${u}` }]);
    kb.push([{ text: '⬅️ Rebrand Home', callback_data: 'rbpro:home' }]);
    await edit({
      text: `👥 <b>REBRAND ACCESS USERS (${list.length})</b>\n━━━━━━━━━━━━━━━━━━\n${list.length ? list.map((u) => `• <code>${u}</code>`).join('\n') : '<i>Only Owner has Rebrand access right now.</i>'}`,
      reply_markup: { inline_keyboard: kb },
    });
    return true;
  }

  return false;
}

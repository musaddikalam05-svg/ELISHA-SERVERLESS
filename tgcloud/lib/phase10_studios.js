import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, users } from '../schema.js';
import {
  escapeHtml,
  getGroupSetting,
  getIstParts,
  isOwner,
  notifyOwnerDm,
  nowSec,
  parseBoolSetting,
  safeSlice,
  sendTempReply,
  setGroupSetting,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { workerResolveEntity, workerScanDeleted } from './worker_client.js';
import { getRealReplyUser } from './approve_perms.js';

const QR_CFG_KEY = 'elisha:quiz_reader_cfg_v1';
const SM_HIST_KEY = (uid) => `elisha:sm_hist:${uid}`;
const DSCAN_KEY = (tok) => `elisha:dscan:${tok}`;

const FUNNY_ROASTS = [
  'NCERT kholne ka plan toh har Sunday banta hai, par phone ki battery usse pehle khatam ho jaati hai 😂📚',
  'Itna confidence toh Physics ke vector chapter mein bhi nahi tha jitna aapke "kal se pakka padhunga" mein hai 🔥😄',
  'Organic Chemistry ke reactions bhi dekh kar confuse ho jaate hain ki aap revision kar rahe ho ya guessing game 😅🧪',
  'Mock test mein -1 dekh kar jo inner peace aati hai, woh sirf asli legends samajh sakte hain 🏆😂',
  'Aapka study timetable NASA ke launch schedule se zyada baar reschedule ho chuka hai 🚀😜',
];

// ==============================================================================
// 1. LIVE SANGMATA PRO NAME & USERNAME HISTORY TRACKER (File #98: sangmata.py)
// ==============================================================================
export async function recordSangmataProfileChange(user) {
  if (!user || !user.id || user.is_bot) return;
  const uid = Number(user.id);
  const fullName = [user.first_name, user.last_name].filter(Boolean).join(' ').trim() || `User ${uid}`;
  const uname = String(user.username || '').trim();
  const ist = getIstParts().dayKey;

  const cur = (await kv.get(SM_HIST_KEY(uid)).catch(() => null)) || {
    lastName: '',
    lastUsername: '',
    names: [],
    usernames: [],
  };

  let changed = false;
  if (fullName && fullName !== cur.lastName) {
    cur.names = [{ val: safeSlice(fullName, 64), at: ist }, ...(cur.names || []).filter((x) => x.val !== fullName)].slice(0, 15);
    cur.lastName = fullName;
    changed = true;
  }
  if (uname !== cur.lastUsername) {
    if (uname || cur.lastUsername) {
      cur.usernames = [{ val: uname ? `@${uname}` : '(removed)', at: ist }, ...(cur.usernames || [])].slice(0, 15);
      changed = true;
    }
    cur.lastUsername = uname;
  }
  if (changed) {
    await kv.set(SM_HIST_KEY(uid), cur).catch(() => {});
  }
}

export async function renderSangmataHistory(targetRef, viewerIsOwner = false) {
  let tid = 0;
  const clean = String(targetRef || '').trim().replace(/^@/, '');
  if (/^\d+$/.test(clean)) {
    tid = Number(clean);
  } else if (clean) {
    const uRow = await db.get('SELECT id FROM users WHERE LOWER(username) = :u LIMIT 1', { ':u': clean.toLowerCase() }).catch(() => null);
    if (uRow) tid = Number(uRow.id);
  }

  const [teleRes, hist] = await Promise.all([
    workerResolveEntity(clean || tid, true).catch(() => null),
    tid ? kv.get(SM_HIST_KEY(tid)).catch(() => null) : null,
  ]);
  const resolvedId = tid || Number(teleRes?.id || 0);
  const finalHist = hist || (resolvedId ? await kv.get(SM_HIST_KEY(resolvedId)).catch(() => null) : null);

  const nameLines = (finalHist?.names || []).slice(0, 8).map((x, i) => `  ${i + 1}. ${escapeHtml(x.val)} (<code>${escapeHtml(x.at)}</code>)`);
  const unLines = (finalHist?.usernames || []).slice(0, 8).map((x, i) => `  ${i + 1}. ${escapeHtml(x.val)} (<code>${escapeHtml(x.at)}</code>)`);

  const curName = teleRes?.ok ? teleRes.full_name : finalHist?.lastName || `User ${resolvedId || clean}`;
  const curUname = teleRes?.ok ? (teleRes.username ? `@${teleRes.username}` : 'None') : finalHist?.lastUsername ? `@${finalHist.lastUsername}` : 'None';

  return {
    text:
      '🔎 <b>SANGMATA PRO — ENTITY &amp; HISTORY INTEL</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Current Name:</b> ${escapeHtml(safeSlice(curName, 48))}\n` +
      `• <b>Username:</b> ${escapeHtml(curUname)}  ·  <b>ID:</b> <code>${resolvedId || escapeHtml(clean)}</code>\n` +
      (teleRes?.ok && teleRes.bio ? `• <b>Bio:</b> <i>${escapeHtml(safeSlice(teleRes.bio, 140))}</i>\n` : '') +
      `\n📜 <b>Name History (${nameLines.length}):</b>\n${nameLines.length ? nameLines.join('\n') : '  <i>No recorded changes yet.</i>'}\n\n` +
      `🏷️ <b>Username History (${unLines.length}):</b>\n${unLines.length ? unLines.join('\n') : '  <i>No recorded changes yet.</i>'}`,
    reply_markup: viewerIsOwner
      ? { inline_keyboard: [[{ text: '🔄 Refresh Intel', callback_data: `smpro:ref:${resolvedId || 0}` }]] }
      : undefined,
  };
}

// ==============================================================================
// 2. QUIZ READER PRO STUDIO & LIVE TOPIC AUTO-SOLVER (File #92: quiz_reader.py)
// ==============================================================================
export async function loadQuizReaderCfg() {
  const saved = await kv.get(QR_CFG_KEY).catch(() => null);
  return saved && typeof saved === 'object'
    ? { enabled: Boolean(saved.enabled), topics: Array.isArray(saved.topics) ? saved.topics : [] }
    : { enabled: false, topics: [] };
}

export async function renderQuizReaderStudio(currentChatId = 0, currentThreadId = 0, currentTitle = '') {
  const cfg = await loadQuizReaderCfg();
  const lines = cfg.topics.slice(0, 10).map((t, i) => `${i + 1}. <b>${escapeHtml(safeSlice(t.title || String(t.chatId), 24))}</b> (Topic <code>${t.threadId || 'General'}</code>)`);
  const kb = [
    [{ text: cfg.enabled ? '🔴 Disable Quiz Reader' : '🟢 Enable Quiz Reader', callback_data: 'qrl:tog' }],
  ];
  if (currentChatId && currentChatId < 0) {
    kb.push([{ text: `➕ Bind Current Topic (${currentThreadId || 'General'})`, callback_data: `qrl:add:${currentChatId}:${currentThreadId}` }]);
  }
  if (cfg.topics.length) {
    kb.push([{ text: '🧹 Clear Bound Topics', callback_data: 'qrl:clear' }]);
  }
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);

  return {
    text:
      '📖 <b>ELISHA QUIZ READER PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Status:</b> ${cfg.enabled ? '🟢 ACTIVE' : '⚪ OFF'}\n` +
      `• <b>Watched Topics (${cfg.topics.length}):</b>\n${lines.length ? lines.join('\n') : '<i>None bound yet. Run /quizreader inside any forum topic to bind it!</i>'}\n\n` +
      '<i>Automatically reads MCQs / Quiz Polls in watched topics and DMs the verified answer to Owner.</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function maybeRunQuizReaderOnMessage(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private') return;
  const cfg = await loadQuizReaderCfg();
  if (!cfg.enabled || !cfg.topics.length) return;
  const cid = Number(msg.chat.id);
  const tid = Number(msg.message_thread_id || 0);
  const match = cfg.topics.find((t) => Number(t.chatId) === cid && Number(t.threadId || 0) === tid);
  if (!match) return;

  let qPrompt = '';
  if (msg.poll && msg.poll.question) {
    const opts = (msg.poll.options || []).map((o, i) => `${String.fromCharCode(65 + i)}) ${o.text}`).join(' | ');
    qPrompt = `${msg.poll.question}\nOptions: ${opts}`;
  } else {
    const raw = (msg.text || msg.caption || '').trim();
    if (raw.length > 25 && (/\b(?:A\)|\(A\)|1\.)/i.test(raw) || raw.includes('?'))) {
      qPrompt = raw.slice(0, 700);
    }
  }
  if (!qPrompt) return;

  const res = await askElishaAi({
    chatId: cid,
    userName: 'QuizReader',
    prompt: `Solve this NEET/JEE MCQ accurately in 3 crisp lines (State the exact correct option first, then 1-line NCERT reason):\n${qPrompt}`,
    mode: 'doubt',
    maxTokens: 260,
  });
  if (res?.text) {
    await notifyOwnerDm(
      `📖 <b>QUIZ READER ANSWER</b> (${escapeHtml(msg.chat.title || String(cid))})\n` +
        '━━━━━━━━━━━━━━━━━━\n' +
        `❓ <i>${escapeHtml(safeSlice(qPrompt, 240))}</i>\n\n` +
        `✅ ${escapeHtml(safeSlice(res.text, 900))}`
    );
  }
}

// ==============================================================================
// 3. INTERACTIVE `/quizcard` LAUNCHER STUDIO (File #93: quizcard.py)
// ==============================================================================
export async function renderQuizCardStudio(step = 'group', chatId = 0, subject = 'ALL') {
  if (step === 'group') {
    const grpRows = await db.select().from(groups).all().catch(() => []);
    const kb = grpRows.slice(0, 12).map((g) => [
      { text: `🎴 ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `qc:grp:${g.id}` },
    ]);
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
    return {
      text: '🎴 <b>ELISHA QUIZ CARD STUDIO</b>\n━━━━━━━━━━━━━━━━━━\nStep 1/3 — Select target group for Quiz Card + Live Run:',
      reply_markup: { inline_keyboard: kb },
    };
  }
  if (step === 'subject') {
    const subs = ['ALL', 'Biology', 'Botany', 'Zoology', 'Physics', 'Chemistry'];
    const kb = [];
    for (let i = 0; i < subs.length; i += 2) {
      kb.push(subs.slice(i, i + 2).map((s) => ({ text: `📘 ${s}`, callback_data: `qc:sub:${chatId}:${s}` })));
    }
    kb.push([{ text: '⬅️ Change Group', callback_data: 'qc:home' }]);
    return {
      text: `🎴 <b>QUIZ CARD — Group <code>${chatId}</code></b>\nStep 2/3 — Choose Subject:`,
      reply_markup: { inline_keyboard: kb },
    };
  }
  return {
    text: `🎴 <b>QUIZ CARD — Group <code>${chatId}</code> · ${escapeHtml(subject)}</b>\nStep 3/3 — Choose Question Count to post announcement card &amp; launch polls:`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⚡ 5 Qs', callback_data: `qc:go:${chatId}:${subject}:5` },
          { text: '🔥 10 Qs', callback_data: `qc:go:${chatId}:${subject}:10` },
        ],
        [{ text: '⬅️ Change Subject', callback_data: `qc:grp:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 4. INTERACTIVE `/report` WITH OWNER DM ACTION BUTTONS (File #95: report_handler.py)
// ==============================================================================
export async function handleInteractiveReport(msg, arg) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const reporterId = msg.from?.id || 0;
  const rep = msg.reply_to_message;
  const targetUser = getRealReplyUser(msg);
  const accused = targetUser
    ? `<a href="tg://user?id=${targetUser.id}">${escapeHtml(safeSlice(targetUser.first_name || 'User', 32))}</a> (<code>${targetUser.id}</code>)`
    : 'Unspecified';
  const targetMsgId = rep?.message_id || msg.message_id;
  const cidPlain = String(chatId).replace(/^-100/, '');
  const jumpUrl = chatId < 0 ? `https://t.me/c/${cidPlain}/${targetMsgId}` : '';

  const kb = [];
  if (jumpUrl) kb.push([{ text: '🔗 Jump to Reported Message', url: jumpUrl }]);
  kb.push([
    { text: '🗑 Delete Msg', callback_data: `repdm:${chatId}:del:${targetMsgId}:${targetUser?.id || 0}` },
    { text: '✅ Mark Handled', callback_data: `repdm:${chatId}:handle:${targetMsgId}:${reporterId}` },
    { text: '✖ Dismiss', callback_data: `repdm:${chatId}:dismiss:${targetMsgId}:0` },
  ]);

  await notifyOwnerDm(
    `🚨 <b>MEMBER REPORT</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group:</b> ${escapeHtml(msg.chat.title || String(chatId))} (<code>${chatId}</code>)\n` +
      `• <b>By:</b> ${escapeHtml(msg.from?.first_name || 'Member')} (<code>${reporterId}</code>)\n` +
      `• <b>Target:</b> ${accused}\n` +
      `• <b>Reason:</b> ${escapeHtml(safeSlice(arg || rep?.text || rep?.caption || 'Reported message', 220))}`,
    { inline_keyboard: kb }
  );
  await sendTempReply(chatId, '✅ Report sent to Group Admins &amp; Owner! Thank you for keeping the community clean.', { threadId, deleteAfterSec: 12 });
}

// ==============================================================================
// 5. FRIENDLY `/roast` COMMAND (File #97: roast.py)
// ==============================================================================
export async function handleFriendlyRoast(msg) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const rep = getRealReplyUser(msg);
  const target = rep || msg.from;
  if (!target) return;
  if (await isOwner(target.id)) {
    await sendTempReply(chatId, '👑 Boss ko roast nahi karte — full respect! ✨', { threadId, deleteAfterSec: 10 });
    return;
  }
  const line = FUNNY_ROASTS[Math.floor(Math.random() * FUNNY_ROASTS.length)];
  const name = escapeHtml(safeSlice(target.first_name || 'Dost', 30));
  await api.sendMessage({
    chat_id: chatId,
    text: `🔥 <b>${name}</b>: ${line}`,
    parse_mode: 'HTML',
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
}

// ==============================================================================
// 6. INTERACTIVE `/scandeleteusers` WITH CONFIRMATION CARD (File #99)
// ==============================================================================
export async function startDeletedUsersScan(msg, directKick = false) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const res = await workerScanDeleted(chatId, directKick);
  if (!res || !res.ok) {
    await api.sendMessage({
      chat_id: chatId,
      text: `⚠️ Deleted accounts scan failed: ${escapeHtml(res?.error || 'Railway Telethon Worker offline')}`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }
  if (directKick || !res.found) {
    await api.sendMessage({
      chat_id: chatId,
      text: `👻 <b>DELETED ACCOUNTS SCAN</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Found:</b> <code>${res.found || 0}</code>\n• <b>Removed:</b> <code>${res.kicked || 0}</code>`,
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  const tok = Date.now().toString(36).slice(-6);
  await kv.set(DSCAN_KEY(tok), { chatId, found: res.found }, { ttl: 900 }).catch(() => {});
  await api.sendMessage({
    chat_id: chatId,
    text:
      '👻 <b>DELETED ACCOUNTS SCAN REPORT</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Deleted / Ghost Accounts Found:</b> <code>${res.found}</code>\n` +
      '<i>Tap below to remove all deleted accounts cleanly via Railway 5% Telethon:</i>',
    parse_mode: 'HTML',
    reply_markup: {
      inline_keyboard: [[
        { text: `🧹 Remove All (${res.found})`, callback_data: `dscan:kick:${tok}` },
        { text: '❌ Cancel', callback_data: `dscan:cancel:${tok}` },
      ]],
    },
    ...(threadId ? { message_thread_id: threadId } : {}),
  });
}

// ==============================================================================
// 7. PHASE 10 CALLBACK ROUTER (`qrl:`, `qc:`, `repdm:`, `smpro:`, `dscan:`)
// ==============================================================================
export async function handlePhase10Callback(cq) {
  const data = String(cq.data || '');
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

  if (data.startsWith('qrl:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    const cfg = await loadQuizReaderCfg();
    if (act === 'tog') {
      cfg.enabled = !cfg.enabled;
      await kv.set(QR_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: cfg.enabled ? '🟢 Quiz Reader ON' : '⚪ OFF' }).catch(() => {});
    } else if (act === 'add') {
      const cid = Number(parts[2] || 0);
      const tid = Number(parts[3] || 0);
      if (cid && !cfg.topics.some((t) => Number(t.chatId) === cid && Number(t.threadId) === tid)) {
        cfg.topics.push({ chatId: cid, threadId: tid, title: cq.message?.chat?.title || String(cid) });
        cfg.enabled = true;
        await kv.set(QR_CFG_KEY, cfg).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Topic bound to Quiz Reader ✅' }).catch(() => {});
    } else if (act === 'clear') {
      cfg.topics = [];
      await kv.set(QR_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cleared watched topics 🧹' }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderQuizReaderStudio(cq.message?.chat?.id || 0, cq.message?.message_thread_id || 0));
    return true;
  }

  if (data.startsWith('qc:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderQuizCardStudio('group'));
    } else if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderQuizCardStudio('subject', Number(parts[2])));
    } else if (act === 'sub') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderQuizCardStudio('count', Number(parts[2]), parts[3] || 'ALL'));
    } else if (act === 'go') {
      const cid = Number(parts[2]);
      const sub = parts[3] === 'ALL' ? '' : parts[3];
      const cnt = Math.max(1, Math.min(10, Number(parts[4] || 5)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🎴 Launching ${cnt} Q Quiz Card...` }).catch(() => {});
      await api.sendMessage({
        chat_id: cid,
        text:
          `🎴 <b>ELISHA LIVE QUIZ CARD</b> ✨\n` +
          '━━━━━━━━━━━━━━━━━━\n' +
          `• <b>Subject:</b> <code>${escapeHtml(parts[3])}</code>\n` +
          `• <b>Questions:</b> <code>${cnt}</code> · <b>Marking:</b> <code>+4 / -1</code>\n` +
          '<i>Polls starting right now — attempt fast to top /leaderboard! 🚀</i>',
        parse_mode: 'HTML',
      }).catch(() => {});
      let sent = 0;
      for (let i = 0; i < cnt; i++) {
        const q = await pickRandomQuestion({ subject: sub });
        if (!q) break;
        await sendQuestionPoll(cid, q, { prefixTag: `🎴 ${i + 1}/${cnt}` }).catch(() => {});
        sent += 1;
      }
      await edit({
        text: `✅ <b>Quiz Card Posted!</b>\nSent announcement card + <code>${sent}</code> live polls to <code>${cid}</code>.`,
        reply_markup: { inline_keyboard: [[{ text: '🎴 Launch Another', callback_data: 'qc:home' }], [{ text: '⬅️ Menu', callback_data: 'mpro:home' }]] },
      });
    }
    return true;
  }

  if (data.startsWith('repdm:')) {
    if (!owner) return true;
    const [, cidStr, act, midStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const mid = Number(midStr || 0);
    if (act === 'del' && cid && mid) {
      await api.deleteMessage({ chat_id: cid, message_id: mid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🗑 Reported message deleted!' }).catch(() => {});
      await edit({ text: `🗑 <b>Report Actioned:</b> Deleted message <code>#${mid}</code> in <code>${cid}</code>.` });
    } else if (act === 'handle') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Marked handled' }).catch(() => {});
      await edit({ text: `✅ <b>Report Marked Handled</b> (Group <code>${cid}</code>, Msg <code>#${mid}</code>).` });
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Dismissed' }).catch(() => {});
      await edit({ text: `✖ <b>Report Dismissed</b> (Group <code>${cid}</code>).` });
    }
    return true;
  }

  if (data.startsWith('smpro:')) {
    if (!owner) return true;
    const tid = Number(data.split(':')[2] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    if (tid) await edit(await renderSangmataHistory(tid, true));
    return true;
  }

  if (data.startsWith('dscan:')) {
    if (!owner) return true;
    const [, act, tok] = data.split(':');
    const rec = await kv.get(DSCAN_KEY(tok)).catch(() => null);
    if (act === 'cancel' || !rec) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
      await edit({ text: '❌ Deleted accounts removal cancelled.' });
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Removing deleted accounts...' }).catch(() => {});
    const res = await workerScanDeleted(rec.chatId, true);
    await kv.set(DSCAN_KEY(tok), null, { ttl: 1 }).catch(() => {});
    await edit({
      text: res?.ok
        ? `✅ <b>GHOST CLEANUP COMPLETE!</b>\n• <b>Found:</b> <code>${res.found}</code>\n• <b>Removed:</b> <code>${res.kicked}</code>`
        : `⚠️ Cleanup error: ${escapeHtml(res?.error || 'failed')}`,
    });
    return true;
  }

  return false;
}

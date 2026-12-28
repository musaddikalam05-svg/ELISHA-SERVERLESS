import { sendCatalogMessage } from './group_ui.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, allDayQuizConfigs } from '../schema.js';
import { escapeHtml, getEnv, getGroupSetting, isOwner, nowSec, parseBoolSetting, safeKvDel, safeRun, safeSlice, setGroupSetting } from './config.js';
import { askElishaAi, rotateProviderOrder } from './ai_client.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { workerPing, workerProfileRestore, workerScanDeleted, workerTopicDelete } from './worker_client.js';

export const AI_PERSONALITIES = [
  { id: 'neutral', label: '🧠 Neutral Peer' },
  { id: 'groupchatty', label: '💬 Group Chatty' },
  { id: 'roastmode', label: '🔥 Roast Mode' },
  { id: 'flirtmode', label: '💫 Flirt Mode' },
  { id: 'ultraflirtmode', label: '✨ Ultra Flirt' },
];

const MANUAL_WIZ_KEY = (uid) => `elisha:manual_msg_wiz:${uid}`;
const DMREP_WIZ_KEY = (uid) => `elisha:dm_reply_wiz:${uid}`;

export async function clearOwnerStudioWizards(uid) {
  await safeKvDel(MANUAL_WIZ_KEY(uid));
  await safeKvDel(DMREP_WIZ_KEY(uid));
}

// ── 1. GROUP AI MULTI-GROUP & 5-PERSONALITY STUDIO (`/groupai`) ──
export async function renderGroupAiStudio(selectedChatId = 0) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  if (!selectedChatId) {
    const kb = grpRows.slice(0, 15).map((g) => [
      {
        text: `${g.aiEnabled ? '🟢' : '⚪'} ${safeSlice(g.title || g.id, 30)}`,
        callback_data: `gai:grp:${g.id}`,
      },
    ]);
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
    return {
      text: `💬 <b>ELISHA GROUP AI STUDIO (${grpRows.length} Groups)</b>\n━━━━━━━━━━━━━━━━━━\nSelect a group to toggle AI &amp; Personality:`,
      reply_markup: { inline_keyboard: kb },
    };
  }
  const g = grpRows.find((x) => Number(x.id) === Number(selectedChatId));
  const aiOn = g ? Boolean(g.aiEnabled) : true;
  const pers = (await getGroupSetting(selectedChatId, 'ai_personality', 'neutral')) || 'neutral';
  const doubtOn = parseBoolSetting(await getGroupSetting(selectedChatId, 'doubt_solver_enabled', '1'), true);
  const kb = [
    [
      { text: `🤖 Group AI: ${aiOn ? '🟢 ON' : '⚪ OFF'}`, callback_data: `gai:tog:${selectedChatId}` },
      { text: `🧠 Doubt Solver: ${doubtOn ? '🟢 ON' : '⚪ OFF'}`, callback_data: `gai:ds:${selectedChatId}` },
    ],
    ...AI_PERSONALITIES.map((p) => [
      { text: `${pers === p.id ? '✅ ' : ''}${p.label}`, callback_data: `gai:pers:${selectedChatId}:${p.id}` },
    ]),
    [{ text: '⬅️ All Groups', callback_data: 'gai:list' }],
  ];
  return {
    text:
      `💬 <b>GROUP AI — ${escapeHtml(g?.title || String(selectedChatId))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group AI:</b> ${aiOn ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Doubt Solver:</b> ${doubtOn ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Active Personality:</b> <code>${escapeHtml(pers.toUpperCase())}</code>`,
    reply_markup: { inline_keyboard: kb },
  };
}

// ── 2. ALL-DAY QUIZ PRO STUDIO (`/alldayquiz` / `/autoquiz`) ──
export async function renderAllDayQuizStudio(chatId = 0) {
  const [grpRows, cfgs] = await Promise.all([
    db.select().from(groups).all().catch(() => []),
    db.select().from(allDayQuizConfigs).all().catch(() => []),
  ]);
  if (!chatId) {
    const kb = grpRows.slice(0, 14).map((g) => {
      const c = cfgs.find((x) => Number(x.chatId) === Number(g.id));
      return [
        {
          text: `${c?.active ? '🟢' : '⚪'} ${safeSlice(g.title || g.id, 28)} (${c?.intervalMinutes || 15}m)`,
          callback_data: `adpro:grp:${g.id}`,
        },
      ];
    });
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
    return {
      text: `🧠 <b>ALL-DAY &amp; AUTOQUIZ PRO STUDIO</b>\n━━━━━━━━━━━━━━━━━━\nActive schedules: <code>${cfgs.filter((x) => x.active).length}/${cfgs.length}</code>\nSelect any group to Start, Pause, Change Timer/Subject, or Post Next Poll Now:`,
      reply_markup: { inline_keyboard: kb },
    };
  }
  const g = grpRows.find((x) => Number(x.id) === Number(chatId));
  const c = cfgs.find((x) => Number(x.chatId) === Number(chatId));
  const active = Boolean(c?.active);
  const mins = Number(c?.intervalMinutes || 15);
  let subs = [];
  try { subs = JSON.parse(c?.subjectsJson || '[]'); } catch { subs = []; }
  const subLabel = subs.length ? subs.join(', ') : 'ALL (Mixed NEET)';
  return {
    text:
      `🧠 <b>ALL-DAY QUIZ — ${escapeHtml(g?.title || String(chatId))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Status:</b> ${active ? '🟢 RUNNING' : '⏸ PAUSED'}\n` +
      `• <b>Interval:</b> <code>${mins} min</code>  ·  <b>Posted:</b> <code>Q#${c?.nextIndex || 0}</code>\n` +
      `• <b>Subjects:</b> <code>${escapeHtml(subLabel)}</code>`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: active ? '⏸ Pause Quiz' : '▶️ Start Quiz', callback_data: `adpro:tog:${chatId}` },
          { text: `⏱️ Timer: ${mins}m`, callback_data: `adpro:timer:${chatId}` },
        ],
        [
          { text: '🧬 Subject Cycle', callback_data: `adpro:sub:${chatId}` },
          { text: '⚡ Post Next Now', callback_data: `adpro:now:${chatId}` },
        ],
        [
          { text: '🔄 Refresh', callback_data: `adpro:grp:${chatId}` },
          { text: '⬅️ All Groups', callback_data: 'adpro:list' },
        ],
      ],
    },
  };
}

// ── 3. INTERACTIVE SEND MESSAGE (`manual_message_start`) & POLL STUDIO (`mpro:pstudio`) ──
export async function renderManualSendGroupPicker() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 16).map((g) => [
    { text: `➤ ${safeSlice(g.title || g.id, 32)}`, callback_data: `mmsg:pick:${g.id}` },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text: '➤ <b>SEND MESSAGE TO GROUP</b>\n━━━━━━━━━━━━━━━━━━\nSelect target group — then send text, photo, video, or sticker in DM and ELISHA will post it cleanly:',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderPollStudioGroupPicker(selectedChatId = 0) {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  if (!selectedChatId) {
    const kb = grpRows.slice(0, 15).map((g) => [
      { text: `📊 ${safeSlice(g.title || g.id, 32)}`, callback_data: `pstu:grp:${g.id}` },
    ]);
    kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
    return {
      text: '📊 <b>POLL STUDIO PRO</b>\n━━━━━━━━━━━━━━━━━━\nSelect a target group to fire an instant verified NEET/JEE Quiz Poll from your 19,382 bank:',
      reply_markup: { inline_keyboard: kb },
    };
  }
  const g = grpRows.find((x) => Number(x.id) === Number(selectedChatId));
  return {
    text: `📊 <b>POLL STUDIO — ${escapeHtml(g?.title || String(selectedChatId))}</b>\nTap a subject to launch a live quiz poll right into this group:`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🧬 Biology Poll', callback_data: `pstu:fire:${selectedChatId}:Biology` },
          { text: '⚛️ Physics Poll', callback_data: `pstu:fire:${selectedChatId}:Physics` },
        ],
        [
          { text: '🧪 Chemistry Poll', callback_data: `pstu:fire:${selectedChatId}:Chemistry` },
          { text: '🎲 Random NEET', callback_data: `pstu:fire:${selectedChatId}:ALL` },
        ],
        [{ text: '⬅️ Change Group', callback_data: 'mpro:pstudio' }],
      ],
    },
  };
}

// ── 4. INTERACTIVE /botaccess, /dminbox, /chatautomation, /aikeystatus, /reactionlock ──
export async function renderBotAccessStudio() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 12).map((g) => [
    { text: `${g.isApproved !== false ? '✅' : '🚫'} ${safeSlice(g.title || g.id, 22)}`, callback_data: `bacc:tog:${g.id}` },
    { text: '🚪 Leave', callback_data: `bacc:leave:${g.id}` },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text: `🔐 <b>BOT GROUP ACCESS MANAGER (${grpRows.length})</b>\n━━━━━━━━━━━━━━━━━━\nTap group name to Approve/Revoke or tap Leave to exit cleanly:`,
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderDmInboxInteractive() {
  const inbox = (await kv.get('elisha:owner_dm_inbox').catch(() => null)) || [];
  const lines = inbox.slice(0, 10).map((m, i) => `${i + 1}. <b>${escapeHtml(m.name)}</b> (<code>${m.uid}</code>): ${escapeHtml(safeSlice(m.text, 70))}`);
  const seen = new Set();
  const kb = [];
  for (const m of inbox) {
    if (seen.has(m.uid) || kb.length >= 6) continue;
    seen.add(m.uid);
    kb.push([{ text: `💬 Reply to ${safeSlice(m.name, 22)} (${m.uid})`, callback_data: `dmin:rep:${m.uid}` }]);
  }
  kb.push([{ text: '🔄 Refresh Inbox', callback_data: 'dmin:ref' }, { text: '⬅️ Menu', callback_data: 'mpro:home' }]);
  return {
    text: `📥 <b>OWNER DM INBOX (Last ${lines.length})</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n') || '<i>Inbox empty</i>'}\n\nTap any user below to reply directly as ELISHA:`,
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderChatAutomationDeck() {
  const [wk, grpRows] = await Promise.all([workerPing(), db.select().from(groups).all().catch(() => [])]);
  const kb = [
    [
      { text: '🔄 Ping Telethon', callback_data: 'ca:ping' },
      { text: '♻️ .restore Profile', callback_data: 'ca:restore' },
    ],
    ...grpRows.slice(0, 6).map((g) => [
      { text: `🧹 1d ${safeSlice(g.title || g.id, 18)}`, callback_data: `el:purge:1d:${g.id}` },
      { text: '👻 Ghosts', callback_data: `el:ghosts:${g.id}` },
    ]),
    [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
  ];
  return {
    text:
      '🚂 <b>CHATAUTOMATION PRO (5% RAILWAY TELETHON)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Telethon Userbot:</b> <code>${wk.telethon_connected ? '🟢 CONNECTED' : '🔴 OFFLINE'}</code>\n` +
      `• <b>Account:</b> ${wk.me ? `${escapeHtml(wk.me.first_name)} (@${escapeHtml(wk.me.username || '')})` : 'Standby'}\n` +
      '• <b>Live Userbot Commands (Any Chat):</b> <code>.copy</code> · <code>.restore</code> · <code>/delete 1d|all|stop</code>',
    reply_markup: { inline_keyboard: kb },
  };
}

export async function renderAiKeyStudio() {
  const keys = ['GROQ_API_KEY', 'CLOUDFLARE_API_TOKEN', 'GEMINI_API_KEY', 'SARVAM_API_KEY', 'ELEVENLABS_API_KEY'];
  const lines = [];
  for (const k of keys) {
    const v = await getEnv(k);
    lines.push(`• <code>${k}</code>: ${v ? '🟢 Configured' : '⚪ Empty'}`);
  }
  const order = await getEnv('ELISHA_AI_PROVIDER_ORDER', 'groq,cloudflare,gemini,study_pdf');
  const dmAi = (await getEnv('DM_AI_ENABLED', '1')) !== '0';
  return {
    text:
      '🧠 <b>ELISHA AI ENGINE &amp; KEY STUDIO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `${lines.join('\n')}\n\n` +
      `• <b>Priority Order:</b> <code>${escapeHtml(order)}</code>\n` +
      `• <b>DM Auto-AI:</b> ${dmAi ? '🟢 ON' : '⚪ OFF'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔄 Rotate Provider', callback_data: 'aik:rot' },
          { text: '⚡ Live Test AI', callback_data: 'aik:test' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function renderReactionLockStudio() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = [];
  for (const g of grpRows.slice(0, 12)) {
    const locked = parseBoolSetting(await getGroupSetting(g.id, 'reaction_lock', '0'), false);
    kb.push([{ text: `${locked ? '🔒 LOCKED' : '🔓 Open'} — ${safeSlice(g.title || g.id, 26)}`, callback_data: `rlk:tog:${g.id}` }]);
  }
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);
  return {
    text: '🔒 <b>REACTION LOCK PRO DASHBOARD</b>\n━━━━━━━━━━━━━━━━━━\nTap any group to toggle non-owner reaction lock live:',
    reply_markup: { inline_keyboard: kb },
  };
}

// ── 5. CONSUME DM WIZARDS (Send Message to Group & DM Inbox 1-Tap Reply!) ──
export async function tryConsumeOwnerStudioWizard(msg) {
  if (!msg || msg.chat?.type !== 'private') return false;
  const uid = msg.from?.id || 0;
  if (!(await isOwner(uid))) return false;

  const mWiz = await kv.get(MANUAL_WIZ_KEY(uid)).catch(() => null);
  if (mWiz && mWiz.targetChatId) {
    await safeKvDel(MANUAL_WIZ_KEY(uid));
    try {
      await api.copyMessage({ chat_id: Number(mWiz.targetChatId), from_chat_id: msg.chat.id, message_id: msg.message_id });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Posted cleanly to group <code>${mWiz.targetChatId}</code>!`, parse_mode: 'HTML' });
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `❌ Send failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' });
    }
    return true;
  }

  const rWiz = await kv.get(DMREP_WIZ_KEY(uid)).catch(() => null);
  if (rWiz && rWiz.targetUserId) {
    await safeKvDel(DMREP_WIZ_KEY(uid));
    try {
      await api.copyMessage({ chat_id: Number(rWiz.targetUserId), from_chat_id: msg.chat.id, message_id: msg.message_id });
      await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Reply sent to user <code>${rWiz.targetUserId}</code>!`, parse_mode: 'HTML' });
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `❌ DM failed: ${escapeHtml(e?.message || 'blocked')}`, parse_mode: 'HTML' });
    }
    return true;
  }

  return false;
}

// ── 6. CALLBACK ROUTER FOR ALL OWNER STUDIOS (`gai:`, `adpro:`, `mmsg:`, `pstu:`, `bacc:`, `dmin:`, `ca:`, `aik:`, `rlk:`) ──
export async function handleOwnerStudiosCallback(cq) {
  const data = String(cq.data || '');
  const prefix = data.split(':')[0];
  if (!['gai', 'adpro', 'mmsg', 'pstu', 'bacc', 'dmin', 'ca', 'aik', 'rlk'].includes(prefix)) return false;

  const uid = cq.from?.id || 0;
  if (!(await isOwner(uid))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  const parts = data.split(':');
  const act = parts[1];
  const edit = async (view) => {
    const chat = cq.message.chat;
    const params = {
      chat_id: chat.id, message_id: cq.message.message_id, text: view.text, parse_mode: 'HTML',
      reply_markup: view.reply_markup, disable_web_page_preview: true,
    };
    if (prefix === 'gai' && (act === 'list' || act === 'grp')) {
      const key = act === 'list' ? 'group_0a2f031ea74181a1' : 'group_8434d0940a30156d';
      await sendCatalogMessage(api, key, chat, 'editMessageText', params).catch(() => {});
    } else await api.editMessageText(params).catch(() => {});
  };

  if (prefix === 'gai') {
    if (act === 'list') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderGroupAiStudio(0));
    } else if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderGroupAiStudio(Number(parts[2])));
    } else if (act === 'tog') {
      const cid = Number(parts[2]);
      const g = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
      await safeRun(db.update(groups).set({ aiEnabled: g ? !g.aiEnabled : false }).where(eq(groups.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Toggled Group AI ✅' }).catch(() => {});
      await edit(await renderGroupAiStudio(cid));
    } else if (act === 'ds') {
      const cid = Number(parts[2]);
      const cur = parseBoolSetting(await getGroupSetting(cid, 'doubt_solver_enabled', '1'), true);
      await setGroupSetting(cid, 'doubt_solver_enabled', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Doubt Solver ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
      await edit(await renderGroupAiStudio(cid));
    } else if (act === 'pers') {
      const cid = Number(parts[2]);
      await setGroupSetting(cid, 'ai_personality', parts[3] || 'neutral');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Personality → ${(parts[3] || 'neutral').toUpperCase()}` }).catch(() => {});
      await edit(await renderGroupAiStudio(cid));
    }
    return true;
  }

  if (prefix === 'adpro') {
    if (act === 'list') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderAllDayQuizStudio(0));
    } else if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderAllDayQuizStudio(Number(parts[2])));
    } else if (act === 'tog' || act === 'timer' || act === 'sub') {
      const cid = Number(parts[2]);
      const c = await db.select().from(allDayQuizConfigs).where(eq(allDayQuizConfigs.chatId, cid)).get().catch(() => null);
      if (!c) {
        await safeRun(db.insert(allDayQuizConfigs).values({ chapterPairsJson: '[]', id: Math.abs(cid) % 100000000, ownerId: uid, chatId: cid, active: true, intervalMinutes: 15, lastSentTs: 0 }));
      } else if (act === 'tog') {
        await safeRun(db.update(allDayQuizConfigs).set({ active: !c.active }).where(eq(allDayQuizConfigs.id, c.id)));
      } else if (act === 'timer') {
        const ivs = [5, 10, 15, 30, 60];
        const next = ivs[(ivs.indexOf(Number(c.intervalMinutes)) + 1) % ivs.length];
        await safeRun(db.update(allDayQuizConfigs).set({ intervalMinutes: next }).where(eq(allDayQuizConfigs.id, c.id)));
      } else if (act === 'sub') {
        const sets = [[], ['Biology'], ['Physics'], ['Chemistry'], ['Physics', 'Chemistry', 'Biology']];
        let cur = '[]';
        try { cur = JSON.stringify(JSON.parse(c.subjectsJson || '[]')); } catch { cur = '[]'; }
        const idx = sets.findIndex((s) => JSON.stringify(s) === cur);
        const next = sets[(idx + 1) % sets.length];
        await safeRun(db.update(allDayQuizConfigs).set({ subjectsJson: JSON.stringify(next) }).where(eq(allDayQuizConfigs.id, c.id)));
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Updated ✅' }).catch(() => {});
      await edit(await renderAllDayQuizStudio(cid));
    } else if (act === 'now') {
      const cid = Number(parts[2]);
      const q = await pickRandomQuestion({});
      if (q) await sendQuestionPoll(cid, q, { prefixTag: '⚡ LIVE' });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: q ? '⚡ Posted quiz poll into group!' : 'No question found', show_alert: true }).catch(() => {});
    }
    return true;
  }

  if (prefix === 'mmsg' && act === 'pick') {
    const cid = Number(parts[2]);
    await kv.set(MANUAL_WIZ_KEY(uid), { targetChatId: cid }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: `➤ <b>Ready to send to Group <code>${cid}</code></b>\nAb apna message (text, photo, video, ya sticker) yahan bhej do — ELISHA seedha group mein post kar dega! (Cancel: <code>/cancel</code>)`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  if (prefix === 'pstu') {
    if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderPollStudioGroupPicker(Number(parts[2])));
    } else if (act === 'fire') {
      const cid = Number(parts[2]);
      const sub = parts[3] === 'ALL' ? '' : parts[3];
      const q = await pickRandomQuestion({ subject: sub });
      if (q) await sendQuestionPoll(cid, q, { prefixTag: '📊 POLL' });
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: q ? `📊 Sent ${parts[3]} quiz poll to group!` : 'No question found', show_alert: true }).catch(() => {});
    }
    return true;
  }

  if (prefix === 'bacc') {
    const cid = Number(parts[2]);
    if (act === 'tog') {
      const g = await db.select().from(groups).where(eq(groups.id, cid)).get().catch(() => null);
      if (g) await safeRun(db.update(groups).set({ isApproved: !g.isApproved }).where(eq(groups.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Access toggled ✅' }).catch(() => {});
    } else if (act === 'leave') {
      await api.leaveChat({ chat_id: cid }).catch(() => {});
      await safeRun(db.delete(groups).where(eq(groups.id, cid)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Left group ${cid} 🚪`, show_alert: true }).catch(() => {});
    }
    await edit(await renderBotAccessStudio());
    return true;
  }

  if (prefix === 'dmin') {
    if (act === 'ref') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
      await edit(await renderDmInboxInteractive());
    } else if (act === 'rep') {
      const tid = Number(parts[2]);
      await kv.set(DMREP_WIZ_KEY(uid), { targetUserId: tid }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: `💬 <b>Replying to User <code>${tid}</code></b>\nApna reply (text/media) yahan bhejo — ELISHA user ko DM kar dega! (Cancel: <code>/cancel</code>)`,
        parse_mode: 'HTML',
      }).catch(() => {});
    }
    return true;
  }

  if (prefix === 'ca') {
    if (act === 'ping') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Pinged Railway Telethon 🔄' }).catch(() => {});
      await edit(await renderChatAutomationDeck());
    } else if (act === 'restore') {
      const r = await workerProfileRestore();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: r.ok ? `♻️ Restored ${r.restored_name}` : (r.error || 'Failed'), show_alert: true }).catch(() => {});
    }
    return true;
  }

  if (prefix === 'aik') {
    if (act === 'rot') {
      const next = await rotateProviderOrder();
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Order → ${next}` }).catch(() => {});
      await edit(await renderAiKeyStudio());
    } else if (act === 'test') {
      const res = await askElishaAi({ chatId: uid, userName: 'Owner', prompt: 'Reply with OK in 3 words.', mode: 'group', maxTokens: 30 });
      await api.answerCallbackQuery({
        callback_query_id: cq.id,
        text: res ? `✅ ${res.provider}: ${safeSlice(res.text, 80)}` : '❌ All AI providers failed!',
        show_alert: true,
      }).catch(() => {});
    }
    return true;
  }

  if (prefix === 'rlk' && act === 'tog') {
    const cid = Number(parts[2]);
    const cur = parseBoolSetting(await getGroupSetting(cid, 'reaction_lock', '0'), false);
    await setGroupSetting(cid, 'reaction_lock', cur ? '0' : '1');
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: cur ? '🔓 Reactions Unlocked' : '🔒 Reactions Locked' }).catch(() => {});
    await edit(await renderReactionLockStudio());
    return true;
  }

  return true;
}

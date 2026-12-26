import { db, kv, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import {
  groups,
  topicAutoDeleteSettings,
  topicAutoDeleteMessages,
  totalSilenceSettings,
  quietModeSettings,
  groupWarnings,
} from '../schema.js';
import {
  escapeHtml,
  getEnv,
  getGroupSetting,
  getIstParts,
  isChatAdmin,
  isOwner,
  notifyOwnerDm,
  nowSec,
  parseBoolSetting,
  safeKvDel,
  safeRun,
  safeSlice,
  sendTempReply,
  setGroupSetting,
} from './config.js';
import { askElishaAi } from './ai_client.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { workerTopicDelete } from './worker_client.js';

const TBP_CFG_KEY = 'elisha:tag_blast_cfg_v1';
const TBP_STOP_KEY = (chatId) => `elisha:tag_stop:${chatId}`;
const TM_CFG_KEY = 'elisha:tag_mention_cfg_v1';
const TM_REPLY_WIZ = (uid) => `elisha:tm_reply_wiz:${uid}`;
const VOICE_CFG_KEY = (uid) => `elisha:vc52_cfg:${uid}`;
const ELVOTE_LIST_KEY = 'elisha:elvote_campaigns_v1';
const ELVOTE_WIZ_KEY = (uid) => `elisha:elvote_wiz:${uid}`;

const VOICE_MODES = ['text_only', 'sometimes', 'always', 'voice_only'];
const VOICE_PROFILES = [
  'Smiling Girl (Hinglish)',
  'Warm Companion (Hindi)',
  'Academic Mentor (English)',
  'Energetic NEET Coach',
];

export async function clearPhase13Wizards(uid) {
  await safeKvDel(TM_REPLY_WIZ(uid));
  await safeKvDel(ELVOTE_WIZ_KEY(uid));
}

// ==============================================================================
// 1. TAG BLAST PRO CONFIG & STOP FLAG (File #121: tag_blast_pro.py)
// ==============================================================================
export async function loadTagBlastCfg() {
  const s = await kv.get(TBP_CFG_KEY).catch(() => null);
  return s && typeof s === 'object'
    ? {
        enabled: s.enabled !== false,
        cap: Number(s.cap || 50),
        adminsAllowed: Boolean(s.adminsAllowed),
        speed: String(s.speed || 'normal'),
      }
    : { enabled: true, cap: 50, adminsAllowed: false, speed: 'normal' };
}

export async function setTagStopFlag(chatId, stop = true) {
  if (stop) await kv.set(TBP_STOP_KEY(chatId), 1, { ttl: 120 }).catch(() => {});
  else await safeKvDel(TBP_STOP_KEY(chatId));
}

export async function isTagStopped(chatId) {
  return Boolean(await kv.get(TBP_STOP_KEY(chatId)).catch(() => null));
}

export async function renderTagBlastSettings() {
  const c = await loadTagBlastCfg();
  return {
    text:
      '📣 <b>TAG BLAST PRO SETTINGS</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Engine Status:</b> ${c.enabled ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Max Tag Cap:</b> <code>${c.cap}</code> (<code>/tag1</code>..<code>/tag${c.cap}</code>)\n` +
      `• <b>Group Admins Allowed:</b> ${c.adminsAllowed ? '🟢 YES' : '🔒 Owner Only'}\n` +
      `• <b>Delivery Speed:</b> <code>${escapeHtml(c.speed.toUpperCase())}</code>\n\n` +
      '<i>Stop any active tag blast immediately with <code>/stoptag</code>.</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: c.enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: 'tbp:cfg:enabled' },
          { text: `🔢 Cap: ${c.cap}`, callback_data: 'tbp:cfg:cap' },
        ],
        [
          { text: `🛡️ Admins: ${c.adminsAllowed ? 'ON' : 'OFF'}`, callback_data: 'tbp:cfg:admins' },
          { text: `⚡ Speed: ${c.speed}`, callback_data: 'tbp:cfg:speed' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 2. TAG MENTION AI ENGINE (File #122: tag_mention.py)
// ==============================================================================
export async function getTagMentionEnabled() {
  const s = await kv.get(TM_CFG_KEY).catch(() => null);
  return Boolean(s && s.enabled);
}

export async function setTagMentionEnabled(val) {
  await kv.set(TM_CFG_KEY, { enabled: Boolean(val), updatedAt: nowSec() }).catch(() => {});
}

export async function maybeHandleTagMention(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || !msg.from || msg.from.is_bot) return false;
  if (await isOwner(msg.from.id)) return false;
  if (!(await getTagMentionEnabled())) return false;

  const raw = (msg.text || msg.caption || '').trim();
  if (!raw || raw.startsWith('/')) return false;

  const norm = raw.normalize('NFKD').toLowerCase();
  const mentionsOwner =
    /\bmusaddik\b/i.test(norm) ||
    /@akarta_ishvara\b/i.test(norm) ||
    (msg.reply_to_message?.from?.id && (await isOwner(msg.reply_to_message.from.id)));
  if (!mentionsOwner) return false;

  // Rate limit per group to prevent spam
  if (!(await cache.add(`tm_cool:${msg.chat.id}:${msg.from.id}`, 1, { ttl: 45 }).catch(() => false))) return false;

  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const senderName = msg.from.first_name || 'Dost';

  const res = await askElishaAi({
    chatId,
    userName: senderName,
    prompt: `A group member named ${senderName} just mentioned Musaddik (your owner) saying: "${raw.slice(0, 300)}". Reply politely and warmly in 1-2 crisp Roman Hinglish lines letting them know Musaddik is busy right now and you've alerted him.`,
    mode: 'group',
    maxTokens: 120,
  });

  if (res?.text) {
    await api.sendMessage({
      chat_id: chatId,
      text: escapeHtml(safeSlice(res.text, 500)),
      parse_mode: 'HTML',
      reply_to_message_id: msg.message_id,
      ...(threadId ? { message_thread_id: threadId } : {}),
    }).catch(() => {});
  }

  await notifyOwnerDm(
    `🔔 <b>YOU WERE MENTIONED IN ${escapeHtml(safeSlice(msg.chat.title || String(chatId), 34))}</b>\n` +
      `👤 <b>By:</b> ${escapeHtml(safeSlice(senderName, 32))} (<code>${msg.from.id}</code>)\n` +
      `💬 <i>${escapeHtml(safeSlice(raw, 260))}</i>`,
    {
      inline_keyboard: [[
        { text: '💬 Reply as ELISHA', callback_data: `tm:reply:${chatId}:${msg.message_id}` },
        { text: '🗑 Delete Msg', callback_data: `tm:delete:${chatId}:${msg.message_id}` },
      ]],
    }
  );
  return true;
}

// ==============================================================================
// 3. INTERACTIVE `/todayquiz` STUDIO (File #123: todayquiz.py)
// ==============================================================================
export async function renderTodayQuizStudio(step = 'group', chatId = 0, subject = 'ALL') {
  const ist = getIstParts();
  if (step === 'group') {
    const grpRows = await db.select().from(groups).all().catch(() => []);
    const kb = grpRows.slice(0, 12).map((g) => [
      { text: `📅 ${safeSlice(g.title || String(g.id), 30)}`, callback_data: `tq_group:${g.id}` },
    ]);
    kb.push([{ text: '❌ Cancel', callback_data: 'tq_cancel' }]);
    return {
      text: `📅 <b>TODAY'S QUIZ LAUNCHER (${ist.dayKey})</b>\n━━━━━━━━━━━━━━━━━━\nStep 1/3 — Select target group:`,
      reply_markup: { inline_keyboard: kb },
    };
  }
  if (step === 'subject') {
    const subs = ['ALL', 'Biology', 'Botany', 'Zoology', 'Physics', 'Chemistry'];
    const kb = [];
    for (let i = 0; i < subs.length; i += 2) {
      kb.push(subs.slice(i, i + 2).map((s) => ({ text: `📘 ${s}`, callback_data: `tq_sub:${chatId}:${s}` })));
    }
    kb.push([{ text: '⬅️ Back', callback_data: 'tq_home' }]);
    return {
      text: `📅 <b>TODAY'S QUIZ (${ist.dayKey})</b>\nGroup: <code>${chatId}</code>\nStep 2/3 — Choose Subject:`,
      reply_markup: { inline_keyboard: kb },
    };
  }
  return {
    text: `📅 <b>TODAY'S QUIZ (${ist.dayKey})</b>\nGroup: <code>${chatId}</code> · Subject: <b>${escapeHtml(subject)}</b>\nStep 3/3 — Launch Question Count:`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🚀 5 Qs', callback_data: `tq_go:${chatId}:${subject}:5` },
          { text: '🔥 10 Qs', callback_data: `tq_go:${chatId}:${subject}:10` },
        ],
        [{ text: '⬅️ Change Subject', callback_data: `tq_group:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 4. TOPIC AUTO-DELETE TRACKER & STUDIO (File #124: topic_auto_delete.py)
// ==============================================================================
export async function recordTopicAutoDeleteMessage(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || !msg.message_id) return;
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  // Fast KV cache check so non-enabled topics do 0 DB writes
  const enabledFlag = await kv.get(`elisha:tad_on:${chatId}:${threadId}`).catch(() => null);
  if (!enabledFlag) return;
  await safeRun(
    db.insert(topicAutoDeleteMessages)
      .values({ chatId, threadId, messageId: msg.message_id, createdAt: nowSec() })
      .onConflictDoUpdate({
        target: [topicAutoDeleteMessages.chatId, topicAutoDeleteMessages.threadId, topicAutoDeleteMessages.messageId],
        set: { createdAt: nowSec() },
      })
  );
}

export async function renderTopicAutoDeletePanel(chatId, threadId = 0, title = 'Group') {
  const row = await db
    .select()
    .from(topicAutoDeleteSettings)
    .where(and(eq(topicAutoDeleteSettings.chatId, chatId), eq(topicAutoDeleteSettings.threadId, threadId)))
    .get()
    .catch(() => null);
  const enabled = Boolean(row?.enabled);
  const interval = Number(row?.intervalMinutes || 15);
  const tracked = await db
    .get('SELECT COUNT(*) as c FROM topic_auto_delete_messages WHERE chat_id = :cid AND thread_id = :tid', { ':cid': chatId, ':tid': threadId })
    .catch(() => ({ c: 0 }));

  return {
    text:
      `⏱️ <b>TOPIC AUTO-DELETE PRO — ${escapeHtml(safeSlice(title, 30))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Topic ID:</b> <code>${threadId || 'General (0)'}</code>\n` +
      `• <b>Auto-Delete:</b> ${enabled ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Delete After:</b> <code>${interval} min</code>\n` +
      `• <b>Tracked Queue:</b> <code>${Number(tracked?.c || 0)}</code> msg(s)\n\n` +
      '<i>Swept automatically every minute by Serverless scheduler_tick!</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: enabled ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `topic_autodelete:${chatId}:tog:${threadId}` },
          { text: `⏱️ Interval: ${interval}m`, callback_data: `topic_autodelete:${chatId}:interval:${threadId}` },
        ],
        [
          { text: '🧹 Delete Queued Now', callback_data: `topic_autodelete:${chatId}:delete_now:${threadId}` },
        ],
        [{ text: '⬅️ Back to Anti-Spam', callback_data: `settings_antispam:${chatId}` }],
      ],
    },
  };
}

// ==============================================================================
// 5. TOPIC CLEANUP & TOPIC INSPECT (File #125: topic_cleanup.py)
// ==============================================================================
export async function renderTopicCleanupStudio(chatId, threadId = 0, title = 'Group') {
  return {
    text:
      `🧹 <b>TOPIC CLEANUP PRO — ${escapeHtml(safeSlice(title, 30))}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Chat ID:</b> <code>${chatId}</code>  ·  <b>Topic ID:</b> <code>${threadId || 'General (0)'}</code>\n` +
      '<i>Choose time window to purge via Railway 5% Telethon Worker:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🧹 Last 1 Hour', callback_data: `tdel:go:${chatId}:${threadId}:3600` },
          { text: '🧹 Last 6 Hours', callback_data: `tdel:go:${chatId}:${threadId}:21600` },
        ],
        [
          { text: '🧹 Last 24 Hours', callback_data: `tdel:go:${chatId}:${threadId}:86400` },
          { text: '🧹 Last 7 Days', callback_data: `tdel:go:${chatId}:${threadId}:604800` },
        ],
        [
          { text: '⚠️ Purge ALL in Topic', callback_data: `tdel:all:${chatId}:${threadId}` },
          { text: '🛑 Stop Active Purge', callback_data: `tdel:stop:${chatId}:${threadId}` },
        ],
      ],
    },
  };
}

export async function renderTopicInspectReport(chatId, threadId = 0, title = 'Group') {
  const [g, ts, qm, tad] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, chatId)).get().catch(() => null),
    db.select().from(totalSilenceSettings).where(eq(totalSilenceSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null),
    db.select().from(topicAutoDeleteSettings).where(and(eq(topicAutoDeleteSettings.chatId, chatId), eq(topicAutoDeleteSettings.threadId, threadId))).get().catch(() => null),
  ]);
  const exempt = parseBoolSetting(await getGroupSetting(chatId, `exempt_topic_${threadId}`, '0'), false);
  return (
    `☷ <b>TOPIC INSPECTOR PRO — ${escapeHtml(safeSlice(title, 32))}</b>\n` +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Chat ID:</b> <code>${chatId}</code>\n` +
    `• <b>Current Topic ID:</b> <code>${threadId || 'General (0)'}</code>\n` +
    `• <b>Quiz Topic Bound:</b> <code>${g?.quizThreadId || 'General (0)'}</code>\n` +
    `• <b>Total Silence:</b> ${ts?.enabled ? '🤐 ON' : '🔊 OFF'}  ·  <b>Exam Exempt:</b> ${exempt ? '✅ YES' : '⚪ NO'}\n` +
    `• <b>Night / Class Mode:</b> ${qm?.nightEnabled ? '🌙 ON' : '⚪ OFF'} / ${qm?.dayEnabled ? '☀️ ON' : '⚪ OFF'}\n` +
    `• <b>Topic Auto-Delete:</b> ${tad?.enabled ? `🟢 ON (${tad.intervalMinutes}m)` : '⚪ OFF'}`
  );
}

// ==============================================================================
// 6. VOICE CHAT v52 STUDIO (`/voice` & `/elishavoice` — File #128)
// ==============================================================================
export async function renderVoiceStudioPanel(uid, owner = false) {
  const saved = (await kv.get(VOICE_CFG_KEY(uid)).catch(() => null)) || { mode: 'text_only', voice: VOICE_PROFILES[0] };
  const [gKey, elKey, sarKey] = await Promise.all([
    getEnv('GEMINI_API_KEY', ''),
    getEnv('ELEVENLABS_API_KEY', ''),
    getEnv('SARVAM_API_KEY', ''),
  ]);
  return {
    text:
      '🎙️ <b>ELISHA VOICE STUDIO PRO (v59)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Reply Mode:</b> <code>${escapeHtml(String(saved.mode || 'text_only').toUpperCase())}</code>\n` +
      `• <b>Selected Voice:</b> <code>${escapeHtml(String(saved.voice || VOICE_PROFILES[0]))}</code>\n` +
      (owner
        ? `• <b>Voice Keys:</b> Google AI ${gKey ? '🟢' : '⚪'} · ElevenLabs ${elKey ? '🟢' : '⚪'} · Sarvam ${sarKey ? '🟢' : '⚪'}\n`
        : '') +
      '\n<i>Tap below to switch your preferred voice mode or persona:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '💬 Text Only', callback_data: `vc52:mode:${uid}:text_only` },
          { text: '✨ Sometimes', callback_data: `vc52:mode:${uid}:sometimes` },
        ],
        [
          { text: '🎙️ Always Voice', callback_data: `vc52:mode:${uid}:always` },
          { text: '🗣️ Voice Only', callback_data: `vc52:mode:${uid}:voice_only` },
        ],
        [{ text: '🎭 Cycle Voice Persona', callback_data: `vc52:voice:${uid}` }],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 7. INTERACTIVE VOTING CAMPAIGN SYSTEM (`elvote:` — File #129: voting_system.py)
// ==============================================================================
async function loadVoteCampaigns() {
  const arr = await kv.get(ELVOTE_LIST_KEY).catch(() => null);
  return Array.isArray(arr) ? arr : [];
}

export async function renderVotingHub() {
  const list = await loadVoteCampaigns();
  const lines = list.slice(0, 10).map((c) => {
    const total = Object.keys(c.votes || {}).length;
    return `• <b>#${c.id}</b> ${escapeHtml(safeSlice(c.question, 38))} (${c.closed ? '🔒 Closed' : '🟢 Open'} · <code>${total}</code> votes)`;
  });
  const kb = [
    [{ text: '➕ Create Inline Vote Campaign', callback_data: 'elvote:create' }],
    ...list.slice(0, 6).map((c) => [
      { text: `📊 #${c.id} ${safeSlice(c.question, 20)}`, callback_data: `elvote:manage:${c.id}` },
      { text: '🗑', callback_data: `elvote:delete:${c.id}` },
    ]),
    [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
  ];
  return {
    text:
      `🗳️ <b>ELISHA VOTING CAMPAIGN STUDIO (${list.length})</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      (lines.length ? lines.join('\n') : '<i>No voting campaigns created yet.</i>') +
      '\n\n<i>Tip: In any group, run <code>/voting Question? | Option 1 | Option 2</code> for an instant native Telegram poll, or tap ➕ below for an inline-button vote card!</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

export function renderLiveVoteCard(c) {
  const votes = c.votes || {};
  const counts = c.options.map((_, idx) => Object.values(votes).filter((v) => Number(v) === idx).length);
  const total = counts.reduce((a, b) => a + b, 0);
  const optLines = c.options.map((opt, idx) => {
    const pct = total > 0 ? Math.round((counts[idx] / total) * 100) : 0;
    return `${idx + 1}. <b>${escapeHtml(opt)}</b> — <code>${counts[idx]}</code> (${pct}%)`;
  });
  const kb = c.closed
    ? []
    : c.options.map((opt, idx) => [{ text: `${opt} (${counts[idx]})`, callback_data: `elvote:cast:${c.id}:${idx}` }]);
  return {
    text:
      `🗳️ <b>${escapeHtml(c.question)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      optLines.join('\n') +
      `\n\n👥 <b>Total Votes:</b> <code>${total}</code> · ${c.closed ? '🔒 <b>Voting Closed</b>' : '🟢 <i>Tap an option to vote!</i>'}`,
    reply_markup: kb.length ? { inline_keyboard: kb } : undefined,
  };
}

// ==============================================================================
// 8. CONSUME PHASE 13 WIZARDS (Tag Mention Reply & Voting Campaign Create)
// ==============================================================================
export async function tryConsumePhase13Wizard(msg) {
  if (!msg || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;

  // Tag Mention 1-tap Owner reply into group
  const tmWiz = await kv.get(TM_REPLY_WIZ(uid)).catch(() => null);
  if (tmWiz && tmWiz.chatId) {
    await safeKvDel(TM_REPLY_WIZ(uid));
    try {
      await api.sendMessage({
        chat_id: Number(tmWiz.chatId),
        text: raw,
        parse_mode: 'HTML',
        ...(tmWiz.replyTo ? { reply_to_message_id: Number(tmWiz.replyTo) } : {}),
      });
      await api.sendMessage({ chat_id: msg.chat.id, text: '✅ Reply sent into the group!' }).catch(() => {});
    } catch (e) {
      await api.sendMessage({ chat_id: msg.chat.id, text: `❌ Send failed: ${escapeHtml(e?.message || 'err')}`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  // Create Inline Voting Campaign wizard
  const vWiz = await kv.get(ELVOTE_WIZ_KEY(uid)).catch(() => null);
  if (vWiz) {
    await safeKvDel(ELVOTE_WIZ_KEY(uid));
    const parts = raw.split('|').map((x) => x.trim()).filter(Boolean);
    if (parts.length < 3) {
      await api.sendMessage({ chat_id: msg.chat.id, text: '⚠️ Use format: <code>Question? | Option 1 | Option 2 | Option 3</code>', parse_mode: 'HTML' }).catch(() => {});
      return true;
    }
    const list = await loadVoteCampaigns();
    const id = Date.now() % 100000;
    const camp = { id, question: parts[0].slice(0, 200), options: parts.slice(1, 7).map((o) => o.slice(0, 60)), votes: {}, closed: false, createdAt: nowSec() };
    list.unshift(camp);
    await kv.set(ELVOTE_LIST_KEY, list.slice(0, 25)).catch(() => {});
    const card = renderLiveVoteCard(camp);
    await api.sendMessage({ chat_id: msg.chat.id, text: card.text, parse_mode: 'HTML', reply_markup: card.reply_markup }).catch(() => {});
    const hub = await renderVotingHub();
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Created Campaign <b>#${id}</b>!\n\n${hub.text}`, parse_mode: 'HTML', reply_markup: hub.reply_markup }).catch(() => {});
    return true;
  }

  return false;
}

// ==============================================================================
// 9. PHASE 13 CALLBACK ROUTER (`tbp:`, `tm:`, `tq_`, `topic_autodelete:`, `tdel:`, `vc52:`, `elvote:`)
// ==============================================================================
export async function handlePhase13Callback(cq) {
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

  // Tag Blast Pro Settings (`tbp:cfg:*`)
  if (data.startsWith('tbp:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const key = data.split(':')[2];
    const c = await loadTagBlastCfg();
    if (key === 'enabled') c.enabled = !c.enabled;
    else if (key === 'admins') c.adminsAllowed = !c.adminsAllowed;
    else if (key === 'cap') {
      const caps = [20, 50, 100];
      c.cap = caps[(caps.indexOf(c.cap) + 1) % caps.length];
    } else if (key === 'speed') {
      const sp = ['slow', 'normal', 'fast'];
      c.speed = sp[(sp.indexOf(c.speed) + 1) % sp.length];
    }
    await kv.set(TBP_CFG_KEY, c).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Tag Blast config updated ✅' }).catch(() => {});
    await edit(await renderTagBlastSettings());
    return true;
  }

  // Tag Mention DM Actions (`tm:reply|delete:{cid}:{mid}`)
  if (data.startsWith('tm:')) {
    if (!owner) return true;
    const [, act, cidStr, midStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const mid = Number(midStr || 0);
    if (act === 'delete' && cid && mid) {
      await api.deleteMessage({ chat_id: cid, message_id: mid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🗑 Message deleted!' }).catch(() => {});
    } else if (act === 'reply' && cid) {
      await kv.set(TM_REPLY_WIZ(uid), { chatId: cid, replyTo: mid, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `💬 Send your reply for Group <code>${cid}</code> (or <code>/cancelreply</code>):`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  // TodayQuiz Studio (`tq_*`)
  if (data.startsWith('tq_')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (data === 'tq_cancel') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
      await edit({ text: '❌ TodayQuiz launcher closed.' });
      return true;
    }
    if (data === 'tq_home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderTodayQuizStudio('group'));
      return true;
    }
    if (data.startsWith('tq_group:')) {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderTodayQuizStudio('subject', Number(data.split(':')[1])));
      return true;
    }
    if (data.startsWith('tq_sub:')) {
      const [, cidStr, sub] = data.split(':');
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderTodayQuizStudio('count', Number(cidStr), sub || 'ALL'));
      return true;
    }
    if (data.startsWith('tq_go:')) {
      const [, cidStr, sub, cntStr] = data.split(':');
      const cid = Number(cidStr);
      const cnt = Math.max(1, Math.min(15, Number(cntStr || 5)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Launching Today's Quiz (${cnt} Qs)...` }).catch(() => {});
      await api.sendMessage({
        chat_id: cid,
        text: `📅 <b>TODAY'S SPECIAL QUIZ (${getIstParts().dayKey})</b>\n━━━━━━━━━━━━━━━━━━\n• <b>Subject:</b> <code>${escapeHtml(sub)}</code> · <b>Questions:</b> <code>${cnt}</code>\n<i>Get ready! 🚀</i>`,
        parse_mode: 'HTML',
      }).catch(() => {});
      let sent = 0;
      for (let i = 0; i < cnt; i++) {
        const q = await pickRandomQuestion({ subject: sub === 'ALL' ? '' : sub });
        if (!q) break;
        await sendQuestionPoll(cid, q, { prefixTag: `📅 ${i + 1}/${cnt}` }).catch(() => {});
        sent += 1;
      }
      await edit({ text: `✅ Launched Today's Quiz (<code>${sent}</code> polls) in <code>${cid}</code>!` });
      return true;
    }
    return true;
  }

  // Topic Auto-Delete Panel (`topic_autodelete:{cid}:{act}:{tid}`)
  if (data.startsWith('topic_autodelete:')) {
    const [, cidStr, act, tidStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    const cur = (await db.select().from(topicAutoDeleteSettings).where(and(eq(topicAutoDeleteSettings.chatId, cid), eq(topicAutoDeleteSettings.threadId, tid))).get().catch(() => null)) || {
      chatId: cid, threadId: tid, enabled: false, intervalMinutes: 15, lastRunAt: 0,
    };
    if (act === 'tog') {
      const nextOn = !Boolean(cur.enabled);
      await safeRun(db.insert(topicAutoDeleteSettings).values({ ...cur, enabled: nextOn }).onConflictDoUpdate({ target: [topicAutoDeleteSettings.chatId, topicAutoDeleteSettings.threadId], set: { enabled: nextOn } }));
      if (nextOn) await kv.set(`elisha:tad_on:${cid}:${tid}`, 1).catch(() => {});
      else await safeKvDel(`elisha:tad_on:${cid}:${tid}`);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Auto-Delete → ${nextOn ? 'ON' : 'OFF'}` }).catch(() => {});
    } else if (act === 'interval') {
      const opts = [5, 15, 30, 60, 360, 1440];
      const nxt = opts[(opts.indexOf(Number(cur.intervalMinutes)) + 1) % opts.length];
      await safeRun(db.insert(topicAutoDeleteSettings).values({ ...cur, intervalMinutes: nxt }).onConflictDoUpdate({ target: [topicAutoDeleteSettings.chatId, topicAutoDeleteSettings.threadId], set: { intervalMinutes: nxt } }));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Interval → ${nxt} min` }).catch(() => {});
    } else if (act === 'delete_now') {
      const due = await db.select().from(topicAutoDeleteMessages).where(and(eq(topicAutoDeleteMessages.chatId, cid), eq(topicAutoDeleteMessages.threadId, tid))).limit(30).all().catch(() => []);
      let del = 0;
      for (const m of due) {
        await api.deleteMessage({ chat_id: m.chatId, message_id: m.messageId }).catch(() => {});
        await safeRun(db.delete(topicAutoDeleteMessages).where(and(eq(topicAutoDeleteMessages.chatId, m.chatId), eq(topicAutoDeleteMessages.threadId, m.threadId), eq(topicAutoDeleteMessages.messageId, m.messageId))));
        del += 1;
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🧹 Deleted ${del} queued msg(s)!`, show_alert: true }).catch(() => {});
    }
    await edit(await renderTopicAutoDeletePanel(cid, tid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  // Topic Cleanup Studio (`tdel:go|all|stop:{cid}:{tid}:{sec}`)
  if (data.startsWith('tdel:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const [, act, cidStr, tidStr, secStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    const mode = act === 'stop' ? 'stop' : act === 'all' ? 'all' : 'recent';
    const res = await workerTopicDelete({
      chat_id: cid,
      chat_title: cq.message?.chat?.title || String(cid),
      topic_id: tid || null,
      mode,
      seconds: Number(secStr || 3600),
      label: act.toUpperCase(),
      async_run: true,
      notify_dm: true,
    });
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: res?.ok ? `🚂 Railway Telethon ${mode.toUpperCase()} started!` : (res?.error || 'Worker offline'),
      show_alert: true,
    }).catch(() => {});
    return true;
  }

  // Voice Studio v52 (`vc52:mode|voice:{uid}:...`)
  if (data.startsWith('vc52:')) {
    const [, act, targetUidStr, val] = data.split(':');
    const tUid = Number(targetUidStr || uid);
    if (tUid !== uid && !owner) return true;
    const saved = (await kv.get(VOICE_CFG_KEY(tUid)).catch(() => null)) || { mode: 'text_only', voice: VOICE_PROFILES[0] };
    if (act === 'mode' && VOICE_MODES.includes(val)) {
      saved.mode = val;
      await kv.set(VOICE_CFG_KEY(tUid), saved).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Voice Mode → ${val.toUpperCase()}` }).catch(() => {});
    } else if (act === 'voice') {
      saved.voice = VOICE_PROFILES[(VOICE_PROFILES.indexOf(saved.voice) + 1) % VOICE_PROFILES.length];
      await kv.set(VOICE_CFG_KEY(tUid), saved).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Voice → ${saved.voice}` }).catch(() => {});
    }
    await edit(await renderVoiceStudioPanel(tUid, owner));
    return true;
  }

  // Inline Voting Campaign System (`elvote:*`)
  if (data.startsWith('elvote:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'cast') {
      const cid = Number(parts[2] || 0);
      const optIdx = Number(parts[3] || 0);
      const list = await loadVoteCampaigns();
      const camp = list.find((x) => Number(x.id) === cid);
      if (!camp || camp.closed) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 Voting is closed!', show_alert: true }).catch(() => {});
        return true;
      }
      camp.votes = camp.votes || {};
      camp.votes[String(uid)] = optIdx;
      await kv.set(ELVOTE_LIST_KEY, list).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Voted for: ${camp.options[optIdx] || optIdx + 1}` }).catch(() => {});
      await edit(renderLiveVoteCard(camp));
      return true;
    }

    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'create') {
      await kv.set(ELVOTE_WIZ_KEY(uid), { ts: nowSec() }, { ttl: 600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: '🗳️ Send vote campaign in format:\n<code>Question? | Option 1 | Option 2 | Option 3</code>\n<i>(Cancel: /cancel)</i>', parse_mode: 'HTML' }).catch(() => {});
    } else if (act === 'delete') {
      const cid = Number(parts[2] || 0);
      const next = (await loadVoteCampaigns()).filter((x) => Number(x.id) !== cid);
      await kv.set(ELVOTE_LIST_KEY, next).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🗑 Deleted #${cid}` }).catch(() => {});
      await edit(await renderVotingHub());
    } else if (act === 'manage') {
      const cid = Number(parts[2] || 0);
      const list = await loadVoteCampaigns();
      const camp = list.find((x) => Number(x.id) === cid);
      if (!camp) return true;
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const card = renderLiveVoteCard(camp);
      await edit({
        text: card.text,
        reply_markup: {
          inline_keyboard: [
            [
              { text: camp.closed ? '🔓 Reopen Vote' : '🔒 Close Vote', callback_data: `elvote:close:${cid}` },
              { text: '🗑 Delete', callback_data: `elvote:delete:${cid}` },
            ],
            [{ text: '⬅️ All Campaigns', callback_data: 'elvote:list' }],
          ],
        },
      });
    } else if (act === 'close') {
      const cid = Number(parts[2] || 0);
      const list = await loadVoteCampaigns();
      const camp = list.find((x) => Number(x.id) === cid);
      if (camp) {
        camp.closed = !camp.closed;
        await kv.set(ELVOTE_LIST_KEY, list).catch(() => {});
      }
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: camp?.closed ? '🔒 Closed' : '🔓 Reopened' }).catch(() => {});
      await edit(await renderVotingHub());
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderVotingHub());
    }
    return true;
  }

  return false;
}

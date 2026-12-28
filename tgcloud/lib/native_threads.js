import { cache, db } from 'sdk';
import { api } from './tg_api.js';
import { askElishaAi } from './ai_client.js';
import { CONFIG, escapeHtml, safeSlice } from './config.js';
import { getModeBool, toggleModeFlag } from './native_modes_settings.js';

const sidebar = [
  ['ai_study', '🧠 AI Study & Doubts'],
  ['daily_quiz', '📝 Daily Quiz Arena'],
  ['tracker_360', '🎯 Tracker 360 & Planner'],
  ['daily_series', '🎬 Daily Series & Updates'],
];

function listThreads(userId) {
  return db.all(
    'SELECT * FROM dm_private_threads WHERE user_id = :userId ORDER BY updated_at DESC LIMIT 20',
    { ':userId': userId },
  );
}

async function saveThread(userId, threadId, threadKey, title, increment = 0) {
  const result = await db.run(
    "INSERT INTO dm_private_threads (user_id, thread_id, thread_key, title, msg_count, updated_at) " +
    "VALUES (:user, :thread, :key, :title, :count, :updated) " +
    "ON CONFLICT (user_id, thread_id) DO UPDATE SET " +
    "thread_key = CASE WHEN excluded.thread_key = 'general' THEN thread_key ELSE excluded.thread_key END, " +
    "title = CASE WHEN excluded.title = '' THEN title ELSE excluded.title END, " +
    "msg_count = msg_count + excluded.msg_count, updated_at = excluded.updated_at RETURNING *",
    {
      ':user': userId, ':thread': threadId, ':key': threadKey, ':title': title,
      ':count': increment, ':updated': new Date().toISOString(),
    },
  );
  return result.rows[0];
}

async function provisionSidebar(userId) {
  const lockKey = 'sidebar-provision:' + userId;
  if (!await cache.add(lockKey, 1, { ttl: 60 })) return listThreads(userId);
  try {
    const existing = new Set((await listThreads(userId)).map((thread) => thread.thread_key));
    for (const [key, title] of sidebar) {
      if (existing.has(key)) continue;
      let topic;
      try {
        topic = await api.createForumTopic({ chat_id: userId, name: title });
      } catch {
        break;
      }
      const threadId = topic?.message_thread_id;
      if (!threadId) continue;
      await saveThread(userId, threadId, key, title);
      await api.sendMessage({
        chat_id: userId, message_thread_id: threadId, parse_mode: 'HTML',
        text: '✨ <b>' + escapeHtml(title) + '</b> thread ready!\n' +
          'Yahan directly apna message ya question bhejo — Elisha live stream reply degi.',
      }).catch(() => {});
    }
    return listThreads(userId);
  } finally {
    await cache.delete(lockKey);
  }
}

export async function handleThreadCommand(msg) {
  if (msg?.chat?.type !== 'private' || !msg.from?.id || msg.business_connection_id) return false;
  const match = /^\/(threads|newthread)(?:@(\w+))?(?:\s|$)/i.exec(msg.text || '');
  if (!match || (match[2] && match[2].toLowerCase() !== CONFIG.botUsername.toLowerCase())) return false;
  const userId = msg.from.id;
  const reply = (text, reply_markup) => api.sendMessage({
    chat_id: msg.chat.id, text, parse_mode: 'HTML', reply_markup,
    ...(msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {}),
    reply_parameters: { message_id: msg.message_id },
  });
  if (match[1].toLowerCase() === 'newthread') {
    const title = safeSlice(msg.text.slice(match[0].length).trim().replace(/\s+/g, ' '), 60);
    if (!title) {
      await reply('✏️ Usage: <code>/newthread Organic Chemistry Doubts</code>');
      return true;
    }
    try {
      const topic = await api.createForumTopic({ chat_id: userId, name: title });
      if (topic?.message_thread_id > 0) {
        await saveThread(userId, topic.message_thread_id, 'custom', title);
        await api.sendMessage({
          chat_id: userId, message_thread_id: topic.message_thread_id, parse_mode: 'HTML',
          text: '🧵 <b>' + escapeHtml(title) + '</b> created!\nAsk anything inside this thread.',
        });
        await reply('✅ Created private thread: <b>' + escapeHtml(title) + '</b>');
      }
    } catch (error) {
      await reply('ℹ️ Telegram Sidebar thread creation returned: <code>' +
        escapeHtml(safeSlice(error.message, 140)) + '</code>\n' +
        '<i>Make sure Threaded Mode is active in your Telegram client!</i>');
    }
    return true;
  }

  const threads = await provisionSidebar(userId);
  const streaming = await getModeBool('threaded_streaming');
  const lines = [
    '🧵 <b>ELISHA THREADED &amp; SIDEBAR MODE</b>',
    '━━━━━━━━━━━━━━━━━━━━━━━━',
    '• <b>Live Streaming Responses:</b> ' + (streaming ? '🟢 ON (Draft + Live Stream)' : '🔴 OFF'),
    '• <b>Active Sidebar Threads:</b> <code>' + threads.length + '</code>',
    '',
  ];
  if (threads.length) {
    for (const thread of threads.slice(0, 10)) {
      lines.push('• <b>' + escapeHtml(thread.title || thread.thread_key) + '</b> (ID <code>' +
        thread.thread_id + '</code> · ' + thread.msg_count + ' msgs)');
    }
  } else {
    lines.push('<i>Telegram Sidebar threads will auto-sync as soon as you open a thread or tap below!</i>');
  }
  lines.push('\n💡 <i>Tip:</i> <code>/newthread Physics Doubts</code> likh kar naya custom thread bana sakte ho.');
  await reply(lines.join('\n'), { inline_keyboard: [[
    { text: '➕ Sync Sidebar Threads', callback_data: 'nmthr:sync' },
    { text: '⚡ Stream: ' + (streaming ? 'ON' : 'OFF'), callback_data: 'nmthr:stream' },
  ]] });
  return true;
}

export async function handleThreadCallback(cq) {
  if (!['nmthr:sync', 'nmthr:stream'].includes(cq?.data) || !cq.from?.id) return false;
  let text;
  const answer = (value) => api.answerCallbackQuery({ callback_query_id: cq.id, text: value });
  if (cq.data === 'nmthr:sync') {
    await answer('🧵 Syncing Sidebar Threads...');
    const threads = await provisionSidebar(cq.from.id);
    text = '✅ Synced <b>' + threads.length + '</b> Sidebar thread(s)! Check your left sidebar in Telegram.';
  } else {
    const enabled = await toggleModeFlag('threaded_streaming');
    await answer('Live Streaming: ' + (enabled ? 'ON' : 'OFF'));
    text = '⚡ Live Streaming Responses: <b>' + (enabled ? '🟢 ON' : '🔴 OFF') + '</b>';
  }
  const address = cq.inline_message_id
    ? { inline_message_id: cq.inline_message_id }
    : { chat_id: cq.message?.chat.id, message_id: cq.message?.message_id };
  await api.editMessageText({ ...address, text, parse_mode: 'HTML' }).catch(() => {});
  return true;
}

async function sendThreadReply(chatId, threadId, reply) {
  const final = { chat_id: chatId, message_thread_id: threadId, text: safeSlice(reply, 4096), disable_web_page_preview: true };
  if (Array.from(final.text).length < 75 || !await getModeBool('threaded_streaming')) return api.sendMessage(final);

  // The isolate has no timers. Send consecutive Bot API drafts, then the message.
  const words = final.text.split(' ');
  const step = Math.max(6, Math.floor(words.length / 4));
  const chunks = [];
  for (let i = step; i < words.length; i += step) chunks.push(words.slice(0, i).join(' '));
  if (!chunks.length) return api.sendMessage(final);
  const draftId = 100000 + Math.floor(Math.random() * 999900000);
  try {
    for (const chunk of chunks) {
      await api.sendMessageDraft({
        chat_id: chatId, message_thread_id: threadId, draft_id: draftId, text: chunk + ' ▍',
      });
    }
  } catch {
    const first = await api.sendMessage({ ...final, text: chunks[0] + ' ▍' }).catch(() => null);
    if (!first?.message_id) return api.sendMessage(final);
    const address = { chat_id: chatId, message_id: first.message_id, disable_web_page_preview: true };
    for (const chunk of chunks.slice(1)) {
      await api.editMessageText({ ...address, text: chunk + ' ▍' }).catch(() => {});
    }
    return api.editMessageText({ ...address, text: final.text });
  }
  return api.sendMessage(final);
}

export async function handleThreadMessage(msg) {
  const prompt = msg?.text?.trim();
  const threadId = msg?.message_thread_id;
  if (msg?.chat?.type !== 'private' || !msg.from?.id || msg.from.is_bot || msg.business_connection_id ||
      threadId <= 1 || !threadId || !prompt || msg.text.startsWith('/')) return false;
  const title = msg.reply_to_message?.forum_topic_created?.name || '';
  const thread = await saveThread(msg.from.id, threadId, 'general', title, 1);
  const chatId = msg.chat.id;
  await api.sendChatAction({ chat_id: chatId, message_thread_id: threadId, action: 'typing' }).catch(() => {});
  const answer = await askElishaAi({
    chatId, userName: msg.from.first_name || 'Friend', prompt, threadTag: 'private-' + threadId,
    systemPromptOverride: "You are Elisha. Reply in warm Roman Hinglish or English.\n\nActive Private Sidebar Thread: '" +
      (thread?.title || 'Private Thread') + "'. Keep reply crisp, warm, and focused on this thread.",
  });
  const clean = String(answer?.text || '').replace(/[\u0900-\u097f]+/g, '').trim();
  if (!clean) return false;
  await sendThreadReply(chatId, threadId, clean);
  return true;
}

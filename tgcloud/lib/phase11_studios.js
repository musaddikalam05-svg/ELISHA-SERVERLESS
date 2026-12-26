import { db, kv, tasks } from 'sdk';
import { api } from './tg_api.js';
import { groups } from '../schema.js';
import {
  escapeHtml,
  isChatAdmin,
  isOwner,
  nowSec,
  safeKvDel,
  safeSlice,
  sendTempReply,
} from './config.js';
import { askElishaAi } from './ai_client.js';

const SCHOLARS_STATE_KEY = 'elisha:scholars_dm_state_v1';
const DESTS_KEY = 'elisha:sendfile_dests_v1';
const SF_QUEUE_KEY = (uid) => `elisha:sf_queue:${uid}`;
const SF_ACTIVE_KEY = (uid) => `elisha:sf_sending_on:${uid}`;
const SENT_WIZ_KEY = (uid) => `elisha:sent_wiz:${uid}`;
const SHAYARI_TOPICS_KEY = 'elisha:shayari_topics_v1';

const SHAYARI_POOL = [
  'Manzil unhi ko milti hai, jinke sapno mein jaan hoti hai; pankhon se kuch nahi hota, hauslon se udaan hoti hai. ✨',
  'Waqt lagta hai par sitaare bhi chamakte hain, bas har roz apni mehnat par bharosa rakhna. 🌙',
  'Kitaabon se dosti kar lo yaar, yeh kabhi dhokha nahi deti aur seedha AIIMS tak pahucha deti hain. 🩺🔥',
  'Raat jitni gehri hoti hai, subah ka ujala utna hi shaandaar hota hai — padhai mat chhodna. ⭐',
  'Chhote-chhote roz ke kadam hi ek din sabse bada rank bana dete hain. 🚀',
];

export async function clearPhase11Wizards(uid) {
  await safeKvDel(SENT_WIZ_KEY(uid));
  await safeKvDel(SF_ACTIVE_KEY(uid));
}

// 1. SCHOLARS KINGDOM DM STUDIO (Files #101 & #102)
export async function renderScholarsDmStudio(flash = '') {
  const [actRow, totRow, st] = await Promise.all([
    db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
    db.get('SELECT COUNT(*) as c FROM dm_contacts').catch(() => ({ c: 0 })),
    kv.get(SCHOLARS_STATE_KEY).catch(() => null),
  ]);
  const state = st && typeof st === 'object' ? st : { cursor: 0, lastMsgId: 0, lastChatId: 0, running: false };
  return {
    text:
      '👑 <b>SCHOLARS KINGDOM DM BROADCAST STUDIO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• 🟢 <b>Active Reachable Scholars:</b> <code>${Number(actRow?.c || 0).toLocaleString('en-IN')}</code> / <code>${Number(totRow?.c || 0).toLocaleString('en-IN')}</code>\n` +
      `• 📍 <b>Wave Cursor Offset:</b> <code>${state.cursor || 0}</code>\n` +
      `• 📨 <b>Saved Creative:</b> ${state.lastMsgId ? `<code>Msg #${state.lastMsgId}</code>` : '<i>Reply to any DM message with /scholars to arm creative</i>'}\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Runs safe 20-user Serverless chunks via broadcast_chunk task (zero timeout/OOM).</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🚀 Run Wave Batch', callback_data: 'scholars_dm:run_batch' },
          { text: '🔄 Reset Cursor', callback_data: 'scholars_dm:reset_cursor' },
        ],
        [
          { text: '📣 Promo Hub', callback_data: 'mpro:open_promo' },
          { text: '🎬 Video Stories', callback_data: 'dms:vstory' },
        ],
        [{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

export async function armScholarsCreative(fromChatId, messageId) {
  const cur = (await kv.get(SCHOLARS_STATE_KEY).catch(() => null)) || { cursor: 0 };
  await kv.set(SCHOLARS_STATE_KEY, { ...cur, lastChatId: fromChatId, lastMsgId: messageId, updatedAt: nowSec() }).catch(() => {});
}

// 2. SENDFILE & DESTINATIONS STUDIO (File #104)
export async function listDestinations() {
  const saved = (await kv.get(DESTS_KEY).catch(() => null)) || [];
  if (saved.length) return saved;
  const grpRows = await db.select().from(groups).all().catch(() => []);
  return grpRows.slice(0, 12).map((g) => ({ chatId: g.id, threadId: 0, title: g.title || String(g.id) }));
}

export async function addDestination(chatId, threadId, title) {
  const list = (await kv.get(DESTS_KEY).catch(() => null)) || [];
  const exists = list.some((d) => Number(d.chatId) === Number(chatId) && Number(d.threadId || 0) === Number(threadId || 0));
  if (!exists) {
    list.unshift({ chatId: Number(chatId), threadId: Number(threadId || 0), title: safeSlice(title || String(chatId), 40) });
    await kv.set(DESTS_KEY, list.slice(0, 25)).catch(() => {});
  }
  return list;
}

export async function renderSendfileStudio(uid) {
  const [dests, q, isOn] = await Promise.all([
    listDestinations(),
    kv.get(SF_QUEUE_KEY(uid)).catch(() => null),
    kv.get(SF_ACTIVE_KEY(uid)).catch(() => null),
  ]);
  const queue = Array.isArray(q) ? q : [];
  const kb = dests.slice(0, 10).map((d) => [
    {
      text: `📤 ${safeSlice(d.title, 26)}${d.threadId ? ` (#${d.threadId})` : ''}`,
      callback_data: `sf:dest:${d.chatId}:${d.threadId || 0}`,
    },
  ]);
  kb.push([
    { text: isOn ? '🔴 Sending Mode: ON' : '🟢 Turn Sending ON', callback_data: 'sf:togmode' },
    { text: `🧹 Clear Queue (${queue.length})`, callback_data: 'sf:clear' },
  ]);
  kb.push([{ text: '⬅️ Back to Menu', callback_data: 'mpro:home' }]);

  return {
    text:
      '📦 <b>ELISHA SENDFILE &amp; DESTINATIONS PRO</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Queue Mode (<code>/sendingon</code>):</b> ${isOn ? '🟢 CAPTURING FILES' : '⚪ OFF'}\n` +
      `• <b>Queued Messages/Files:</b> <code>${queue.length}</code>\n` +
      `• <b>Saved Destinations:</b> <code>${dests.length}</code> (Bind any topic via <code>/destinations add</code>)\n\n` +
      '<i>Turn Sending ON, forward/send any PDFs/photos/videos in DM, then tap a destination below to deliver cleanly!</i>',
    reply_markup: { inline_keyboard: kb },
  };
}

// 3. `/senttext` & `/sentcard` NUMBERED BATCH POSTER (File #105)
export async function renderSentDestinationPicker(mode = 'text') {
  const dests = await listDestinations();
  const kb = dests.slice(0, 12).map((d) => [
    {
      text: `${mode === 'card' ? '🃏' : '📝'} ${safeSlice(d.title, 28)}${d.threadId ? ` (#${d.threadId})` : ''}`,
      callback_data: `sent:dest:${d.chatId}:${d.threadId || 0}:${mode}`,
    },
  ]);
  kb.push([{ text: '⬅️ Cancel', callback_data: 'mpro:home' }]);
  return {
    text: `${mode === 'card' ? '🃏 <b>SENTCARD STUDIO</b>' : '📝 <b>SENTTEXT STUDIO</b>'}\n━━━━━━━━━━━━━━━━━━\nSelect target group/topic — then send numbered lines (<code>1. ...</code>, <code>2. ...</code>) to publish sequentially:`,
    reply_markup: { inline_keyboard: kb },
  };
}

function parseNumberedItems(text) {
  const raw = String(text || '').trim();
  if (!raw) return [];
  const lines = raw.split('\n').map((l) => l.trim()).filter(Boolean);
  const numRe = /^\d+[.)]\s+/;
  const numbered = lines.filter((l) => numRe.test(l));
  if (numbered.length >= 2) {
    return numbered.map((l) => l.replace(numRe, '').trim()).filter(Boolean);
  }
  return [raw];
}

// 4. 8-HOUR AUTO-SHAYARI TOPIC ENGINE (File #109)
export async function handleShayariCommand(msg, arg, { owner, admin }) {
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const isPrivate = msg.chat.type === 'private';
  const low = String(arg || '').trim().toLowerCase();

  if (!isPrivate && (owner || admin) && (low === 'on' || low === 'off')) {
    const map = (await kv.get(SHAYARI_TOPICS_KEY).catch(() => null)) || {};
    const k = `${chatId}:${threadId}`;
    if (low === 'on') {
      map[k] = { chatId, threadId, title: msg.chat.title || String(chatId), lastSentTs: 0 };
      await kv.set(SHAYARI_TOPICS_KEY, map).catch(() => {});
      await sendTempReply(chatId, `🌙 <b>8-Hour Auto-Shayari ON!</b> Topic <code>${threadId || 'General'}</code> bound.`, { threadId });
    } else {
      delete map[k];
      await kv.set(SHAYARI_TOPICS_KEY, map).catch(() => {});
      await sendTempReply(chatId, '🌙 Auto-Shayari disabled for this topic.', { threadId });
    }
    return;
  }

  let textOut = SHAYARI_POOL[Math.floor(Math.random() * SHAYARI_POOL.length)];
  if (low && low !== 'on' && low !== 'off') {
    const ai = await askElishaAi({
      chatId,
      userName: msg.from?.first_name || 'Dost',
      prompt: `Write a crisp 2-line soulful Roman Hinglish motivational shayari on topic: ${arg}. Output ONLY the shayari.`,
      mode: 'group',
      maxTokens: 120,
    });
    if (ai?.text) textOut = ai.text.trim();
  }
  await api.sendMessage({
    chat_id: chatId,
    text: `🌙 <i>${escapeHtml(safeSlice(textOut, 500))}</i>`,
    parse_mode: 'HTML',
    ...(threadId ? { message_thread_id: threadId } : {}),
  }).catch(() => {});
}

export async function tickShayariTopics() {
  const map = await kv.get(SHAYARI_TOPICS_KEY).catch(() => null);
  if (!map || typeof map !== 'object') return;
  const now = nowSec();
  let changed = false;
  for (const [k, rec] of Object.entries(map)) {
    if (!rec || !rec.chatId) continue;
    if (now - Number(rec.lastSentTs || 0) < 8 * 3600) continue;
    const line = SHAYARI_POOL[Math.floor(Math.random() * SHAYARI_POOL.length)];
    await api.sendMessage({
      chat_id: Number(rec.chatId),
      text: `🌙 <b>ELISHA SHAYARI BREAK</b>\n━━━━━━━━━━━━━━━━━━\n<i>${escapeHtml(line)}</i>`,
      parse_mode: 'HTML',
      ...(rec.threadId ? { message_thread_id: Number(rec.threadId) } : {}),
    }).catch(() => {});
    map[k] = { ...rec, lastSentTs: now };
    changed = true;
  }
  if (changed) await kv.set(SHAYARI_TOPICS_KEY, map).catch(() => {});
}

// 5. CONSUME PHASE 11 DM WIZARDS
export async function tryConsumePhase11Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const raw = (msg.text || '').trim();
  if (raw.startsWith('/')) return false;

  const sfOn = await kv.get(SF_ACTIVE_KEY(uid)).catch(() => null);
  if (sfOn) {
    const q = (await kv.get(SF_QUEUE_KEY(uid)).catch(() => null)) || [];
    q.push({ fromChatId: msg.chat.id, messageId: msg.message_id });
    await kv.set(SF_QUEUE_KEY(uid), q.slice(-30), { ttl: 3600 }).catch(() => {});
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `📥 Queued item <b>#${q.length}</b>. Send more files or run <code>/sendfile</code> to pick destination &amp; deliver!`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  const sWiz = await kv.get(SENT_WIZ_KEY(uid)).catch(() => null);
  if (sWiz && sWiz.chatId && raw) {
    await safeKvDel(SENT_WIZ_KEY(uid));
    const items = parseNumberedItems(raw).slice(0, 15);
    let posted = 0;
    for (let i = 0; i < items.length; i++) {
      const body =
        sWiz.mode === 'card'
          ? `🃏 <b>STUDY CARD #${i + 1}</b>\n━━━━━━━━━━━━━━━━━━\n${escapeHtml(safeSlice(items[i], 1200))}\n\n<i>— ✨ ELISHA Academy</i>`
          : items[i];
      try {
        await api.sendMessage({
          chat_id: Number(sWiz.chatId),
          text: body,
          parse_mode: 'HTML',
          ...(sWiz.threadId ? { message_thread_id: Number(sWiz.threadId) } : {}),
        });
        posted += 1;
      } catch {
        // skip
      }
    }
    await api.sendMessage({
      chat_id: msg.chat.id,
      text: `✅ Published <code>${posted}/${items.length}</code> ${sWiz.mode === 'card' ? 'study card(s)' : 'message(s)'} to <code>${sWiz.chatId}</code>!`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  return false;
}

// 6. PHASE 11 CALLBACK ROUTER (`scholars_dm:`, `sf:`, `sent:`, `sm:`, `secret:`)
export async function handlePhase11Callback(cq) {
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

  if (data.startsWith('scholars_dm:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const act = data.split(':')[1];
    const st = (await kv.get(SCHOLARS_STATE_KEY).catch(() => null)) || { cursor: 0, lastMsgId: 0, lastChatId: 0 };
    if (act === 'reset_cursor' || act === 'reset_dead') {
      st.cursor = 0;
      await kv.set(SCHOLARS_STATE_KEY, st).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Wave cursor reset to 0 🔄' }).catch(() => {});
      await edit(await renderScholarsDmStudio('🔄 Cursor reset to <code>0</code>!'));
    } else if (act === 'run_batch' || act === 'run_active') {
      if (!st.lastMsgId || !st.lastChatId) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Reply to any message with /scholars first to arm creative!', show_alert: true }).catch(() => {});
        return true;
      }
      await tasks.enqueue('broadcast_chunk', {
        fromChatId: st.lastChatId,
        messageId: st.lastMsgId,
        offset: Number(st.cursor || 0),
        sent: 0,
        failed: 0,
        ownerId: uid,
      }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🚀 Scholars Wave Broadcast Launched!', show_alert: true }).catch(() => {});
      await edit(await renderScholarsDmStudio('🚀 <b>Wave Broadcast Running</b> in safe 20-user chunks!'));
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderScholarsDmStudio());
    }
    return true;
  }

  if (data.startsWith('sf:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'togmode') {
      const cur = Boolean(await kv.get(SF_ACTIVE_KEY(uid)).catch(() => null));
      if (cur) await safeKvDel(SF_ACTIVE_KEY(uid));
      else await kv.set(SF_ACTIVE_KEY(uid), true, { ttl: 1800 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: cur ? 'Sending Mode OFF' : '🟢 Sending Mode ON — send files now!' }).catch(() => {});
      await edit(await renderSendfileStudio(uid));
    } else if (act === 'clear') {
      await kv.set(SF_QUEUE_KEY(uid), []).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Queue cleared 🧹' }).catch(() => {});
      await edit(await renderSendfileStudio(uid));
    } else if (act === 'dest') {
      const cid = Number(parts[2] || 0);
      const tid = Number(parts[3] || 0);
      const q = (await kv.get(SF_QUEUE_KEY(uid)).catch(() => null)) || [];
      if (!q.length) {
        await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Queue is empty! Turn Sending ON & send files first.', show_alert: true }).catch(() => {});
        return true;
      }
      let ok = 0;
      for (const item of q.slice(0, 20)) {
        try {
          await api.copyMessage({
            chat_id: cid,
            from_chat_id: item.fromChatId,
            message_id: item.messageId,
            ...(tid ? { message_thread_id: tid } : {}),
          });
          ok += 1;
        } catch {
          // skip
        }
      }
      await kv.set(SF_QUEUE_KEY(uid), []).catch(() => {});
      await safeKvDel(SF_ACTIVE_KEY(uid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Delivered ${ok}/${q.length} file(s)!`, show_alert: true }).catch(() => {});
      await edit(await renderSendfileStudio(uid));
    }
    return true;
  }

  if (data.startsWith('sent:dest:')) {
    if (!owner) return true;
    const [, , cidStr, tidStr, mode] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    await kv.set(SENT_WIZ_KEY(uid), { chatId: cid, threadId: tid, mode: mode || 'text', ts: nowSec() }, { ttl: 600 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({
      chat_id: cq.message.chat.id,
      text: `✏️ <b>Target Selected:</b> <code>${cid}</code> (Topic <code>${tid || 'General'}</code>)\nNow paste your numbered lines (<code>1. ...</code>, <code>2. ...</code>) or single text to publish!\n<i>(Cancel: /sentstop)</i>`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  if (data.startsWith('sm:')) {
    const [, act, cidStr, tidStr] = data.split(':');
    const cid = Number(cidStr || 0);
    const tid = Number(tidStr || 0);
    if (!cid || !tid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'ban') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔨 Banned!', show_alert: true }).catch(() => {});
      await edit({ text: `🔨 <b>Smart Mod:</b> Banned user <code>${tid}</code>.` });
    } else if (act === 'kick') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.unbanChatMember({ chat_id: cid, user_id: tid, only_if_banned: true }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '👢 Kicked!', show_alert: true }).catch(() => {});
      await edit({ text: `👢 <b>Smart Mod:</b> Kicked user <code>${tid}</code>.` });
    } else if (act === 'unmute') {
      await api.restrictChatMember({
        chat_id: cid,
        user_id: tid,
        permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true },
      }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Unmuted!' }).catch(() => {});
      await edit({ text: `🔊 <b>Smart Mod:</b> Unmuted user <code>${tid}</code>.` });
    }
    return true;
  }

  if (data.startsWith('secret:')) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔒 This secret expired — create a fresh one with /secret or /whisper!', show_alert: true }).catch(() => {});
    return true;
  }

  return false;
}

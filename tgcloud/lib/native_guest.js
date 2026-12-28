import { cache, db } from 'sdk';
import { askElishaAi } from './ai_client.js';
import { CONFIG, safeSlice } from './config.js';
import { getModeBool } from './native_modes_settings.js';
import { api } from './tg_api.js';

const guestPrompt =
  'You are Elisha, replying in Guest Chat Mode where someone mentioned @Elisha_m_bot in an external chat. ' +
  'Be warm, sharp, witty, and helpful in 2-4 crisp Roman Hinglish/English sentences (NO Devanagari script).';
const guestFallback =
  'Hey! Main Elisha hoon ✨ Mujhse poora study, quiz aur AI chat karne ke liye DM open karo!';

let botUsername;

export async function handleGuestMention(msg) {
  const chat = msg?.chat;
  const user = msg?.from;
  if (!chat || !user || user.is_bot || !['group', 'supergroup'].includes(chat.type)) return false;
  const rawText = (msg.text || msg.caption || '').trim();
  if (!rawText || rawText.startsWith('/') || !rawText.includes('@')) return false;
  const entities = [...(msg.entities || []), ...(msg.caption_entities || [])];
  if (entities.some(({ type }) => type === 'bot_command')) return false;
  if (!await getModeBool('guest_chat_mode')) return false;

  if (!botUsername) {
    const bot = await api.getMe().catch(() => null);
    botUsername = bot?.username?.replace(/^@/, '');
  }
  const username = botUsername || CONFIG.botUsername;
  if (!username || !/^\w+$/.test(username)) return false;
  const pattern = new RegExp('@' + username + '\\b', 'i');
  const sourceText = msg.text || msg.caption || '';
  const mentioned = pattern.test(rawText) || entities.some(({ type, offset, length }) =>
    type === 'mention' && sourceText.slice(offset, offset + length).toLowerCase() === '@' + username.toLowerCase(),
  );
  if (!mentioned) return false;
  if (await db.get('SELECT 1 FROM groups WHERE id = :id', { ':id': chat.id }).catch(() => null)) return false;

  const chatKey = 'guest-chat:' + chat.id;
  const userKey = 'guest-user:' + user.id;
  if (await cache.get(userKey) || !await cache.add(chatKey, 1, { ttl: 10 })) return false;
  if (!await cache.add(userKey, 1, { ttl: 30 })) {
    await cache.delete(chatKey);
    return false;
  }

  const cleaned = rawText.replace(new RegExp(pattern.source, 'gi'), '').trim() || 'Hi Elisha!';
  await api.sendChatAction({ chat_id: chat.id, action: 'typing' }).catch(() => {});
  let reply;
  try {
    const result = await askElishaAi({
      chatId: chat.id, mode: 'guest', prompt: cleaned, systemPromptOverride: guestPrompt,
    });
    reply = result
      ? String(result.text || '').replace(/[\u0900-\u097f]+/g, '').replace(/\*{1,3}([^*\n]+)\*{1,3}/g, '$1').trim()
      : guestFallback;
  } catch {
    reply = guestFallback;
  }
  if (!reply) return false;

  await api.sendMessage({
    chat_id: chat.id,
    ...(msg.message_thread_id ? { message_thread_id: msg.message_thread_id } : {}),
    reply_parameters: { message_id: msg.message_id },
    text: safeSlice(reply, 3500),
    reply_markup: { inline_keyboard: [[{
      text: '💬 Open Elisha DM & Academy',
      url: 'https://t.me/' + username + '?start=guest',
    }]] },
  }).catch(() => {});
  return true;
}

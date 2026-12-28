import { api } from 'sdk';
import { escapeHtml } from '../config.js';
import { sendCatalogMessage } from '../group_ui.js';

export const button = (text, callback_data, style) => ({ text, callback_data, ...(style && { style }) });
export const markup = inline_keyboard => ({ inline_keyboard });
export const fullName = user => [user?.first_name, user?.last_name].filter(Boolean).join(' ') || user?.username || 'User';
export const mention = (id, name) => `<a href="tg://user?id=${id}">${escapeHtml(name)}</a>`;
export const answer = (cq, text, show_alert = false) => api.answerCallbackQuery({ callback_query_id: cq.id, text, show_alert }).catch(() => {});
export const deleteMessage = msg => api.deleteMessage({ chat_id: msg.chat.id, message_id: msg.message_id }).catch(() => {});
export const groupMessage = msg => ['group', 'supergroup'].includes(msg?.chat?.type);
export const topic = msg => msg.is_topic_message && msg.message_thread_id > 1 ? msg.message_thread_id : undefined;
export const jumpLink = msg => msg.chat.username ? `https://t.me/${msg.chat.username}/${msg.message_id}` : String(msg.chat.id).startsWith('-100') ? `https://t.me/c/${String(msg.chat.id).slice(4)}/${msg.message_id}` : '';

export async function send(msg, text, { reply_markup, key, thread = topic(msg), reply = false, html = true, ...extra } = {}) {
  const params = { chat_id: msg.chat.id, text, reply_markup, message_thread_id: thread, parse_mode: html ? 'HTML' : undefined, ...extra };
  if (reply && msg.message_id) params.reply_parameters = { message_id: msg.message_id, allow_sending_without_reply: true };
  try {
    return await sendCatalogMessage(api, key, msg.chat, 'sendMessage', params);
  } catch (err) {
    if (thread && /thread not found/i.test(err.description || err.message)) {
      delete params.message_thread_id;
      return sendCatalogMessage(api, key, msg.chat, 'sendMessage', params);
    }
    throw err;
  }
}

export function edit(cq, text, reply_markup = markup([]), html = true, key, placeholders) {
  return sendCatalogMessage(api, key, cq.message.chat, 'editMessageText', {
    chat_id: cq.message.chat.id, message_id: cq.message.message_id,
    text, parse_mode: html ? 'HTML' : undefined, reply_markup,
  }, placeholders).catch(err => {
    if (!/not modified/i.test(err.description || err.message)) throw err;
  });
}

export function actionKeyboard(chatId, userId, prefix) {
  const cb = (label, action, style) => button(label, `${prefix}:${action}:${chatId}:${userId}`, style);
  return markup([[cb('👢 KICK', 'kick', 'danger'), cb('🔨 BAN', 'ban', 'danger')], [cb('🔊 UNMUTE', 'unmute', 'success')]]);
}

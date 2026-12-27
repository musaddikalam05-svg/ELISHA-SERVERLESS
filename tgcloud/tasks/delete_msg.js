import { isPowerEnabled } from '../lib/power.js';
import { api } from '../lib/tg_api.js';

export default async function (input) {
  if (!await isPowerEnabled()) return;
  if (!input?.chatId || !input?.messageId) return;
  await api.deleteMessage({ chat_id: input.chatId, message_id: input.messageId }).catch(() => {});
}

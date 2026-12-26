import { db, tasks } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq, asc } from 'sdk/db';
import { dmContacts } from '../schema.js';

const CHUNK = 20;

export default async function (input, ctx) {
  const offset = Number(input?.offset || 0);
  let sent = Number(input?.sent || 0);
  let failed = Number(input?.failed || 0);
  const isVideo = input?.kind === 'video_story';

  const batch = await db
    .select()
    .from(dmContacts)
    .where(eq(dmContacts.active, true))
    .orderBy(asc(dmContacts.userId))
    .limit(CHUNK)
    .offset(offset)
    .all()
    .catch(() => []);

  if (!batch.length) {
    if (input?.ownerId) {
      const title = isVideo ? `🎬 Day ${input.dayNum} Video Story Broadcast Complete!` : '✅ DM Broadcast Complete!';
      await api.sendMessage({
        chat_id: input.ownerId,
        text: `<b>${title}</b>\n• Sent: <code>${sent}</code>\n• Failed/Blocked: <code>${failed}</code>`,
        parse_mode: 'HTML',
      }).catch(() => {});
    }
    return;
  }

  for (const row of batch) {
    try {
      if (isVideo) {
        await api.sendVideo({
          chat_id: row.userId,
          video: input.fileId,
          caption: input.caption || '',
          parse_mode: 'HTML',
          ...(input.replyMarkup ? { reply_markup: input.replyMarkup } : {}),
        });
      } else {
        await api.copyMessage({ chat_id: row.userId, from_chat_id: input.fromChatId, message_id: input.messageId });
      }
      sent += 1;
    } catch {
      failed += 1;
    }
  }

  await tasks.enqueue(ctx?.task?.name || 'broadcast_chunk', { ...input, offset: offset + batch.length, sent, failed }, { delay: 2 }).catch(() => {});
}

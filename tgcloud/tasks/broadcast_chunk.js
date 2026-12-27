import { isPowerEnabled } from '../lib/power.js';
import { db, tasks } from 'sdk';
import { api } from '../lib/tg_api.js';
import { eq, asc, and, gt } from 'sdk/db';
import { dmContacts } from '../schema.js';

const CHUNK = 20;

export default async function (input, ctx) {
  if (!await isPowerEnabled()) return;
  let cursor = Number(input?.cursor || 0);
  let sent = Number(input?.sent || 0);
  let failed = Number(input?.failed || 0);
  const isVideo = input?.kind === 'video_story';

  const batch = await db
    .select()
    .from(dmContacts)
    .where(and(eq(dmContacts.active, true), gt(dmContacts.userId, cursor)))
    .orderBy(asc(dmContacts.userId))
    .limit(CHUNK)
    .offset(cursor ? 0 : Number(input?.offset || 0))
    .all();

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
    } catch (error) {
      if (error?.code === 429 && Number(input?.retries || 0) < 3) {
        const delay = Math.min(86400, Math.max(1, Number(error.parameters?.retry_after || 5)));
        await tasks.enqueue('broadcast_chunk', { ...input, cursor, sent, failed, retries: Number(input?.retries || 0) + 1 }, { delay });
        return;
      }
      failed += 1;
    }
    cursor = row.userId;
  }

  await tasks.enqueue('broadcast_chunk', { ...input, cursor, sent, failed, retries: 0 }, { delay: 2 });
}

import { db } from 'sdk';
import { api } from '../lib/tg_api.js';
import { lt, eq, and } from 'sdk/db';
import { topicAutoDeleteSettings, topicAutoDeleteMessages } from '../schema.js';
import { nowSec, safeRun } from '../lib/config.js';
import { tickAllDayQuizzes } from '../lib/quiz_engine.js';
import { tickScheduledModes } from '../lib/moderation.js';
import { tickVideoStoryAutoBroadcast } from '../lib/video_story.js';
import { tickDailyAutoQuiz } from '../lib/autoquiz_daily.js';
import { tickDailyCountdown, tickDripPractice } from '../lib/phase4_studios.js';
import { tickShayariTopics } from '../lib/phase11_studios.js';
import { tickYakeenAnnouncement } from '../lib/phase14_studios.js';

async function sweepTopicAutoDelete() {
  const now = nowSec();
  const cfgs = await db.select().from(topicAutoDeleteSettings).where(eq(topicAutoDeleteSettings.enabled, true)).all().catch(() => []);
  for (const c of cfgs) {
    const cutoff = now - Math.max(1, Number(c.intervalMinutes || 15)) * 60;
    const due = await db
      .select()
      .from(topicAutoDeleteMessages)
      .where(and(eq(topicAutoDeleteMessages.chatId, c.chatId), eq(topicAutoDeleteMessages.threadId, c.threadId), lt(topicAutoDeleteMessages.createdAt, cutoff)))
      .limit(30)
      .all()
      .catch(() => []);
    for (const m of due) {
      await api.deleteMessage({ chat_id: m.chatId, message_id: m.messageId }).catch(() => {});
      await safeRun(
        db.delete(topicAutoDeleteMessages).where(
          and(eq(topicAutoDeleteMessages.chatId, m.chatId), eq(topicAutoDeleteMessages.threadId, m.threadId), eq(topicAutoDeleteMessages.messageId, m.messageId))
        )
      );
    }
  }
}

export default async function () {
  await tickScheduledModes().catch(() => {});
  await tickAllDayQuizzes().catch(() => {});
  await sweepTopicAutoDelete().catch(() => {});
  await tickVideoStoryAutoBroadcast().catch(() => {});
  await tickDailyAutoQuiz().catch(() => {});
  await tickDailyCountdown().catch(() => {});
  await tickDripPractice().catch(() => {});
  await tickShayariTopics().catch(() => {});
  await tickYakeenAnnouncement().catch(() => {});
}

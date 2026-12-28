import { isRuntimeReady } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { db, kv } from 'sdk';
import { api } from '../lib/tg_api.js';
import { lt, eq, and } from 'sdk/db';
import { topicAutoDeleteSettings, topicAutoDeleteMessages } from '../schema.js';
import { nowSec } from '../lib/config.js';
import { tickAllDayQuizzes } from '../lib/quiz_engine.js';
import { tickGroupEngagement } from '../lib/settings_engagement.js';
import { runBanListAutoclean } from '../lib/phase4/ban_words.js';
import { tickScheduledModes } from '../lib/moderation.js';
import { tickVideoStoryAutoBroadcast } from '../lib/video_story.js';
import { tickScheduledQuizAlerts } from '../lib/scheduled_quiz_alerts.js';
import { tickDailyAutoQuiz } from '../lib/autoquiz_daily.js';
import { tickDailyCountdown, tickDripPractice } from '../lib/phase4_studios.js';
import { tickShayariTopics } from '../lib/phase11_studios.js';
import { tickYakeenAnnouncement } from '../lib/phase14_studios.js';

async function sweepTopicAutoDelete() {
  const now = nowSec();
  const cfgs = await db.select().from(topicAutoDeleteSettings).where(eq(topicAutoDeleteSettings.enabled, true)).all();
  for (const c of cfgs) {
    const cutoff = now - Math.max(1, Number(c.intervalMinutes || 15)) * 60;
    const due = await db
      .select()
      .from(topicAutoDeleteMessages)
      .where(and(eq(topicAutoDeleteMessages.chatId, c.chatId), eq(topicAutoDeleteMessages.threadId, c.threadId), lt(topicAutoDeleteMessages.createdAt, cutoff)))
      .limit(Math.min(500, Math.max(1, Number(await kv.get(`elisha:tad_thresh:${c.chatId}`)) || 50)))
      .all();
    for (const m of due) {
      try {
        await api.deleteMessage({ chat_id: m.chatId, message_id: m.messageId });
      } catch (error) {
        // Retry transient failures on the next sweep while deletion is possible.
        if (now - m.createdAt < 48 * 3600 && !/message to delete not found/i.test(error?.description || '')) {
          if (error?.code === 429) throw error;
          continue;
        }
      }
      await db.delete(topicAutoDeleteMessages).where(
          and(eq(topicAutoDeleteMessages.chatId, m.chatId), eq(topicAutoDeleteMessages.threadId, m.threadId), eq(topicAutoDeleteMessages.messageId, m.messageId))
      ).run();
    }
  }
}

export default async function () {
  if (!await isPowerEnabled() || !await isRuntimeReady()) return;
  const jobs = { tickScheduledModes, tickGroupEngagement, tickAllDayQuizzes, sweepTopicAutoDelete,
    tickVideoStoryAutoBroadcast, tickDailyAutoQuiz, tickScheduledQuizAlerts, tickDailyCountdown,
    tickDripPractice, tickShayariTopics, tickYakeenAnnouncement, runBanListAutoclean };
  const failed = [];
  for (const [name, run] of Object.entries(jobs)) {
    try {
      await run();
    } catch {
      failed.push(name);
    }
  }
  if (failed.length) throw new Error(`Scheduled jobs failed: ${failed.join(', ')}`);
}

import { db } from 'sdk';
import { api } from './tg_api.js';
import { getIstParts } from './config.js';
import { loadAutoQuizConfig } from './autoquiz_daily.js';
import { istTimestamp, tickAutoQuizAlert } from './quiz_alert_delivery.js';

function scheduledTime(value) {
  const raw = String(value || '').trim();
  if (!raw) return NaN;
  const iso = raw.replace(' ', 'T');
  return Date.parse(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso) ? iso : iso + '+05:30');
}

export async function tickScheduledQuizAlerts(now = Date.now()) {
  const day = getIstParts(new Date(now)).dayKey;
  const midnight = istTimestamp(day, '00:00');
  const seven = istTimestamp(day, '07:00');
  if (now < seven) return;
  const [config, runs] = await Promise.all([
    loadAutoQuizConfig(),
    db.all(
      "SELECT r.id, r.scheduled_at, r.status, r.seconds_per_question, r.alert_message_id, " +
      "COALESCE(NULLIF(q.subject, ''), r.subject) AS subject, q.title, q.id AS quiz_id, " +
      "COALESCE(r.target_chat_id, q.target_chat_id) AS chat_id, COALESCE(r.target_thread_id, q.target_thread_id) AS thread_id " +
      "FROM quiz_runs r JOIN quizzes q ON q.id = r.quiz_id " +
      "WHERE LOWER(r.status) IN ('scheduled', 'pending', 'running') AND r.scheduled_at IS NOT NULL " +
      "AND COALESCE(r.target_chat_id, q.target_chat_id) < 0 ORDER BY r.scheduled_at",
    ),
  ]);
  const seen = new Set();
  for (const run of runs) {
    const due = scheduledTime(run.scheduled_at);
    const running = String(run.status).toLowerCase() === 'running';
    if (!Number.isFinite(due) || due < midnight || due >= midnight + 86400_000 ||
        (due <= now ? !running : running) || seen.has(run.chat_id)) continue;
    seen.add(run.chat_id);
    const questions = await db.all(
      "SELECT q.chapter, (SELECT b.subject FROM question_bank b WHERE LOWER(TRIM(b.chapter)) = LOWER(TRIM(q.chapter)) " +
      "AND TRIM(b.subject) <> '' ORDER BY b.id DESC LIMIT 1) AS subject FROM questions q WHERE q.quiz_id = :id ORDER BY q.id",
      { ':id': run.quiz_id },
    );
    if (!questions.length) continue;
    const items = questions.filter((item) => item.chapter?.trim()).map((item) => ({
      subject: item.subject || run.subject || 'Mixed', chapter: item.chapter,
    }));
    if (!items.length) items.push({ subject: run.subject || 'Mixed', chapter: 'Chapter not set' });
    const group = {
      ...config.groups[run.chat_id],
      chat_id: run.chat_id, thread_id: run.thread_id, question_count: questions.length,
      title_template: run.title, seconds_per_question: run.seconds_per_question,
      last_alert_message_id: run.alert_message_id,
    };
    await tickAutoQuizAlert(group, items, now, due, api, 'group_b53a58c42930eb44')
      .catch((error) => console.warn('Scheduled quiz alert failed', run.id, error.message));
  }
}

import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and, desc } from 'sdk/db';
import {
  quizPollMappings,
  allDayQuizPollTracking,
  quizScores,
  allDayQuizConfigs,
  memberStickerUsers,
  memberStickerSettings,
  users,
} from '../schema.js';
import { escapeHtml, getIstParts, nowSec, safeRun, safeSlice } from './config.js';

const OPT_MAP = { A: 0, B: 1, C: 2, D: 3 };

export async function getQbSummary() {
  const rows = await db.all(
    'SELECT subject, COUNT(*) as cnt FROM question_bank GROUP BY subject ORDER BY cnt DESC LIMIT 25'
  );
  const totalRow = await db.get('SELECT COUNT(*) as total FROM question_bank');
  return { total: Number(totalRow?.total || 0), bySubject: rows || [] };
}

export async function pickRandomQuestion({ subject = '', chapter = '', examType = '' } = {}) {
  if (subject && chapter) {
    const row = await db.get(
      'SELECT * FROM question_bank WHERE LOWER(subject) LIKE :sub AND LOWER(chapter) LIKE :ch ORDER BY RANDOM() LIMIT 1',
      { ':sub': `%${subject.toLowerCase()}%`, ':ch': `%${chapter.toLowerCase()}%` }
    );
    if (row) return row;
  }
  if (subject) {
    const row = await db.get(
      'SELECT * FROM question_bank WHERE LOWER(subject) LIKE :sub ORDER BY RANDOM() LIMIT 1',
      { ':sub': `%${subject.toLowerCase()}%` }
    );
    if (row) return row;
  }
  if (examType) {
    const row = await db.get(
      'SELECT * FROM question_bank WHERE LOWER(exam_type) = :ex ORDER BY RANDOM() LIMIT 1',
      { ':ex': examType.toLowerCase() }
    );
    if (row) return row;
  }
  return await db.get('SELECT * FROM question_bank ORDER BY RANDOM() LIMIT 1');
}

export async function sendQuestionPoll(chatId, q, { threadId = 0, configId = 0, prefixTag = '' } = {}) {
  if (!q) return null;
  const qText = safeSlice(`${prefixTag ? prefixTag + ' ' : ''}[${q.subject || 'Quiz'}] ${q.question_text || q.questionText || ''}`.trim(), 295);
  const opts = [
    safeSlice(q.option_a ?? q.optionA ?? 'A', 98) || 'A',
    safeSlice(q.option_b ?? q.optionB ?? 'B', 98) || 'B',
    safeSlice(q.option_c ?? q.optionC ?? 'C', 98) || 'C',
    safeSlice(q.option_d ?? q.optionD ?? 'D', 98) || 'D',
  ];
  const corrLetter = String(q.correct_option ?? q.correctOption ?? 'A').trim().toUpperCase();
  const correctIndex = OPT_MAP[corrLetter] ?? 0;
  const explanation = safeSlice(String(q.explanation || '').trim(), 195);

  const params = {
    chat_id: chatId,
    question: qText,
    options: opts.map((text) => ({ text })),
    type: 'quiz',
    correct_option_id: correctIndex,
    is_anonymous: false,
  };
  if (explanation) params.explanation = explanation;
  if (threadId > 0) params.message_thread_id = threadId;

  const sent = await api.sendPoll(params);
  if (sent && sent.poll && sent.poll.id) {
    if (q.quiz_run_id || q.quizRunId) {
      await db.insert(quizPollMappings).values({
        pollId:sent.poll.id,quizRunId:Number(q.quiz_run_id || q.quizRunId),
        chatId,questionId:Number(q.id),correctIndex,configId,createdAt:nowSec()
      }).onConflictDoUpdate({target:quizPollMappings.pollId,set:{chatId,correctIndex}}).run();
    } else {
      // Bank questions use Python's bank-poll tracking table, never a fake QuizRun.
      await db.insert(allDayQuizPollTracking).values({
        pollId:sent.poll.id,configId:Number(configId),chatId,threadId,
        questionId:Number(q.id),questionText:q.question_text || q.questionText || '',
        correctOption:corrLetter,explanation:q.explanation || '',optionsJson:JSON.stringify(opts),
        messageId:sent.message_id,createdAt:new Date().toISOString()
      }).onConflictDoUpdate({target:allDayQuizPollTracking.pollId,set:{messageId:sent.message_id}}).run();
    }
  }
  return sent;
}

export async function recordPollAnswer(pollAnswer) {
  const pollId = pollAnswer?.poll_id;
  const user = pollAnswer?.user;
  const chosen = Array.isArray(pollAnswer?.option_ids) ? pollAnswer.option_ids[0] : -1;
  if (!pollId || !user?.id || !Number.isInteger(chosen) || chosen < 0 || chosen > 3) return;

  let mapping = await db
    .select()
    .from(quizPollMappings)
    .where(eq(quizPollMappings.pollId, pollId))
    .get();
  if (!mapping) {
    const bankMapping=await db.select().from(allDayQuizPollTracking).where(eq(allDayQuizPollTracking.pollId,pollId)).get();
    if (bankMapping) mapping={...bankMapping,correctIndex:OPT_MAP[bankMapping.correctOption] ?? 0};
  }
  if (!mapping) return;

  const isCorrect = Number(chosen) === Number(mapping.correctIndex);
  const deltaPts = isCorrect ? 4 : -1;
  const { dayKey } = getIstParts();
  const uid = Number(user.id);
  // Telegram may re-deliver an update. Only the first quiz answer scores.
  const key = `elisha:poll_ans:${pollId}:${uid}`;
  if (!await kv.add(key, { chosen, ts: nowSec() }, { ttl: 86400 * 30 })) return;
  const cid = Number(mapping.chatId);
  const fname = safeSlice(user.first_name || 'Student', 64) || 'Student';

  // Increment in SQLite so simultaneous answers to different polls cannot
  // overwrite one another's scores.
  let score;
  try {
    const result = await db.run(
      `INSERT INTO quiz_scores (chat_id, user_id, day_key, first_name, correct, attempts, points)
       VALUES (:cid, :uid, :day, :name, :cc, 1, :pts)
       ON CONFLICT(chat_id, user_id, day_key) DO UPDATE SET
         first_name = excluded.first_name, correct = quiz_scores.correct + :cc,
         attempts = quiz_scores.attempts + 1, points = quiz_scores.points + :pts
       RETURNING correct, attempts`,
      { ':cid': cid, ':uid': uid, ':day': dayKey, ':name': fname, ':cc': isCorrect ? 1 : 0, ':pts': deltaPts }
    );
    score = result.rows?.[0];
  } catch (error) {
    await kv.delete(key);
    throw error;
  }
  await db.run(
    `INSERT INTO users (id, username, first_name, last_name, points, correct_count, attempt_count, updated_at)
     VALUES (:id, :un, :fn, :ln, :pts, :cc, 1, :ts)
     ON CONFLICT(id) DO UPDATE SET
       username = excluded.username,
       first_name = excluded.first_name,
       points = users.points + :pts,
       correct_count = users.correct_count + :cc,
       attempt_count = users.attempt_count + 1,
       updated_at = :ts`,
    {
      ':id': uid,
      ':un': String(user.username || ''),
      ':fn': fname,
      ':ln': String(user.last_name || ''),
      ':pts': deltaPts,
      ':cc': isCorrect ? 1 : 0,
      ':ts': nowSec(),
    }
  );

  const nextCorrect = Number(score?.correct || 0);
  const nextAttempts = Number(score?.attempts || 0);
  // Auto-unlock Sticker Pass: 20+ correct with >= 60% accuracy
  const acc = nextAttempts > 0 ? (nextCorrect / nextAttempts) * 100 : 0;
  if (nextCorrect >= 20 && acc >= 60) {
    const spOn = await db
      .select()
      .from(memberStickerSettings)
      .where(eq(memberStickerSettings.chatId, cid))
      .get().catch(() => null);
    if (spOn && spOn.enabled) {
      await safeRun(
        db
        .insert(memberStickerUsers)
        .values({
          chatId: cid,
          userId: uid,
          username: String(user.username || ''),
          displayName: fname,
          updatedAt: nowSec(),
        })
        .onConflictDoUpdate({
          target: [memberStickerUsers.chatId, memberStickerUsers.userId],
          set: { displayName: fname, updatedAt: nowSec() },
        })
      );
    }
  }
}

export async function renderLeaderboard(chatId, dayKeyOverride = null) {
  const { dayKey } = getIstParts();
  const dk = dayKeyOverride || dayKey;
  const rows = await db
    .select()
    .from(quizScores)
    .where(and(eq(quizScores.chatId, chatId), eq(quizScores.dayKey, dk)))
    .orderBy(desc(quizScores.points), desc(quizScores.correct))
    .limit(15)
    .all();

  if (!rows.length) {
    return `🏆 <b>DAILY QUIZ LEADERBOARD (${dk})</b>\n\nAbhi tak kisi ne poll attempt nahi kiya. <code>/quiz</code> se start karo!`;
  }
  const medals = ['🥇', '🥈', '🥉'];
  const lines = rows.map((r, i) => {
    const acc = r.attempts > 0 ? Math.round((r.correct / r.attempts) * 100) : 0;
    const tag = medals[i] || `${i + 1}.`;
    return `${tag} <b>${escapeHtml(r.firstName || 'Student')}</b> — <code>${r.points} pts</code> (${r.correct}/${r.attempts} · ${acc}%)`;
  });
  return `🏆 <b>ELISHA DAILY LEADERBOARD (${dk})</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n')}`;
}

export async function renderRichestBoard() {
  const rows = await db
    .select()
    .from(users)
    .orderBy(desc(users.points))
    .limit(15)
    .all().catch(() => []);
  const medals = ['👑', '🥈', '🥉'];
  const lines = rows.map((u, i) => `${medals[i] || `${i + 1}.`} <b>${escapeHtml(u.firstName || 'Student')}</b> — <code>${u.points} pts</code>`);
  return `💎 <b>ELISHA RICHEST / TOP RANKERS</b>\n━━━━━━━━━━━━━━━━━━\n${lines.join('\n') || 'No records yet.'}`;
}

export async function tickAllDayQuizzes() {
  const now = nowSec();
  const activeCfgs = await db
    .select()
    .from(allDayQuizConfigs)
    .where(eq(allDayQuizConfigs.active, true))
    .all();

  let failures = 0;
  for (const cfg of activeCfgs) {
    const gap = Math.max(2, Number(cfg.intervalMinutes || 15)) * 60;
    if (now - Number(cfg.lastSentTs || 0) < gap) continue;

    let q = null;
    let qIds = [];
    try {
      qIds = JSON.parse(cfg.questionIdsJson || '[]');
    } catch {
      qIds = [];
    }
    const idx = Math.max(0, Number(cfg.nextIndex) || 0);
    if (Array.isArray(qIds) && idx < qIds.length) {
      q = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': Number(qIds[idx]) });
    }
    if (!q) {
      let subs = [];
      try {
        subs = JSON.parse(cfg.subjectsJson || '[]');
      } catch {
        subs = [];
      }
      const subPick = Array.isArray(subs) && subs.length ? subs[idx % subs.length] : '';
      q = await pickRandomQuestion({ subject: subPick });
    }
    if (!q) continue;
    const lease = `elisha:quiz_tick:${cfg.id}:${idx}`;
    if (!await kv.add(lease, now, { ttl: 90 })) continue;
    try {
      const sent = await sendQuestionPoll(cfg.chatId, q, {
        threadId: cfg.threadId || 0,
        configId: cfg.id,
        prefixTag: `Q#${idx + 1}`,
      });
      await db.update(allDayQuizConfigs)
        .set({
          nextIndex: idx + 1,
          currentPollId: sent?.poll?.id || '',
          lastSentTs: now,
          status: 'running',
        })
        .where(eq(allDayQuizConfigs.id, cfg.id)).run();
    } catch {
      failures++;
    }
  }
  if (failures) throw new Error(`Failed to deliver ${failures} scheduled quiz(es)`);
}

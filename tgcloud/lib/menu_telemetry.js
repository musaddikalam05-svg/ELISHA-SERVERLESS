import { db } from 'sdk';

const cut = (value, size) => Array.from(String(value)).slice(0, size).join('');
// menu_pro_studio.py:170–189. Source records launches, not arbitrary button taps.
export async function logProLaunch(kind, title, chatId, targetTitle, total, sent, userId) {
  try {
    await db.run(`INSERT INTO pro_launches(kind,title,target_chat_id,target_title,total_items,sent_items,created_by,ts)
      VALUES (:kind,:title,:chat,:target,:total,:sent,:uid,:ts)`, {
      ':kind': kind, ':title': cut(title,120), ':chat': Number(chatId), ':target': cut(targetTitle || String(chatId),80),
      ':total': Math.trunc(Number(total)), ':sent': Math.trunc(Number(sent)), ':uid': Number(userId), ':ts': Date.now()/1000,
    });
  } catch { /* Python's launch audit is best effort and does not abort a sent batch. */ }
}
export async function recentProLaunches(limit = 8) {
  try { return await db.all('SELECT * FROM pro_launches ORDER BY id DESC LIMIT :limit', { ':limit': limit }); }
  catch { return []; }
}
export async function countProLaunches() {
  try { return Number((await db.get('SELECT COUNT(*) AS n FROM pro_launches'))?.n || 0); }
  catch { return 0; }
}

// menu_pro_studio.py:310–356. Native quiz_runs are distinct from All-Day Quiz configs.
export async function readMenuQuizTelemetry() {
  const [quizzes, runs] = await Promise.all([
    db.get('SELECT COUNT(*) AS n FROM quizzes'),
    db.all('SELECT LOWER(status) AS status, COUNT(*) AS n FROM quiz_runs GROUP BY LOWER(status)'),
  ]);
  const sum = statuses => runs.filter(row => statuses.includes(row.status)).reduce((total,row) => total + Number(row.n),0);
  return { quizzesSaved:Number(quizzes?.n || 0), runsActive:sum(['running','active','in_progress','live']), runsScheduled:sum(['scheduled','pending']), runsCompleted:sum(['completed','finished','done']) };
}

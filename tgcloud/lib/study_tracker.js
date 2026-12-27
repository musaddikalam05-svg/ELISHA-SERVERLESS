import { kv } from 'sdk';
import { api } from './tg_api.js';
import { escapeHtml, getIstParts } from './config.js';

const USER_KEY = (uid) => `elisha:st_user:${uid}`;
const BOARD_KEY = (dayKey) => `elisha:st_board:${dayKey}`;
const BATCHES = ['NEET 2027', 'JEE 2027', 'Dropper Yakeen 2.0', 'Class 12 Boards', 'Class 11 Foundation'];

const MEMBER_INDEX = 'elisha:st_members';
export async function rememberTrackerMember(user) {
  if (!user?.id) return;
  const entry = { uid: user.id, name: [user.first_name, user.last_name].filter(Boolean).join(' ').slice(0, 64) || 'Student',
    username: user.username || 'none', created: Date.now() };
  if (!await kv.add(`elisha:st_joined:${user.id}`, entry.created)) return;
  try {
    let current = await kv.get(MEMBER_INDEX);
    for (let i = 0; i < 5; i++) {
      const next = [entry, ...(current || [])].sort((a, b) => b.created - a.created).slice(0, 50);
      const result = await kv.compareAndSwap(MEMBER_INDEX, current, next);
      if (result.ok) return;
      current = result.value;
    }
    throw new Error('Tracker member index busy');
  } catch (error) {
    await kv.delete(`elisha:st_joined:${user.id}`);
    throw error;
  }
}

export async function sendLatestTrackerMembers(chatId) {
  const rows = await kv.get(MEMBER_INDEX) || [];
  if (!rows.length) return api.sendMessage({ chat_id: chatId, text: 'No tracker members yet.' });
  for (let i = 0; i < rows.length; i += 20) {
    const text = rows.slice(i, i + 20).map(r => `${r.name} (@${r.username}) · ${r.uid} · registered`).join('\n');
    await api.sendMessage({ chat_id: chatId, text });
  }
}

async function getTrackerUser(uid, name = 'Student') {
  const rec = (await kv.get(USER_KEY(uid)).catch(() => null)) || {
    uid,
    name,
    batch: 'NEET 2027',
    dailyGoal: 8,
    totalHours: 0,
    streak: 0,
    lastDay: '',
    days: {},
  };
  if (name) rec.name = name;
  if (!rec.batch) rec.batch = 'NEET 2027';
  return rec;
}

export function normalizeStudySubject(raw) {
  const low = String(raw || '').toLowerCase();
  if (low.startsWith('phy')) return 'Physics';
  if (low.startsWith('che')) return 'Chemistry';
  if (low.startsWith('mat')) return 'Maths';
  return 'Biology';
}

export async function logStudyHours(uid, name, subject, hours) {
  const dayKey = getIstParts().dayKey;
  const rec = await getTrackerUser(uid, name);
  if (!rec.days[dayKey]) {
    rec.days[dayKey] = { Physics: 0, Chemistry: 0, Biology: 0, Maths: 0, total: 0 };
    if (rec.lastDay !== dayKey) {
      rec.streak = (rec.streak || 0) + 1;
      rec.lastDay = dayKey;
    }
  }
  const d = rec.days[dayKey];
  const sub = normalizeStudySubject(subject);
  const safeH = Math.max(0.25, Math.min(16, Number(hours || 1)));
  d[sub] = Math.round(((d[sub] || 0) + safeH) * 10) / 10;
  d.total = Math.round(((d.total || 0) + safeH) * 10) / 10;
  rec.totalHours = Math.round(((rec.totalHours || 0) + safeH) * 10) / 10;
  rec.lastLog = { dayKey, sub, hrs: safeH };

  const ks = Object.keys(rec.days).sort();
  if (ks.length > 14) {
    for (const old of ks.slice(0, ks.length - 14)) delete rec.days[old];
  }
  await kv.set(USER_KEY(uid), rec).catch(() => {});

  const board = (await kv.get(BOARD_KEY(dayKey)).catch(() => null)) || {};
  board[String(uid)] = { name: rec.name, hours: d.total, streak: rec.streak };
  await kv.set(BOARD_KEY(dayKey), board, { ttl: 86400 * 7 }).catch(() => {});
  return rec;
}

export async function undoLastStudyLog(uid, name) {
  const rec = await getTrackerUser(uid, name);
  const last = rec.lastLog;
  if (!last || !rec.days[last.dayKey]) return { ok: false, rec };
  const d = rec.days[last.dayKey];
  d[last.sub] = Math.max(0, Math.round(((d[last.sub] || 0) - last.hrs) * 10) / 10);
  d.total = Math.max(0, Math.round(((d.total || 0) - last.hrs) * 10) / 10);
  rec.totalHours = Math.max(0, Math.round(((rec.totalHours || 0) - last.hrs) * 10) / 10);
  delete rec.lastLog;
  await kv.set(USER_KEY(uid), rec).catch(() => {});
  const board = (await kv.get(BOARD_KEY(last.dayKey)).catch(() => null)) || {};
  board[String(uid)] = { name: rec.name, hours: d.total, streak: rec.streak };
  await kv.set(BOARD_KEY(last.dayKey), board, { ttl: 86400 * 7 }).catch(() => {});
  return { ok: true, rec, undone: last };
}

export async function renderStudyTrackerView(uid, name = 'Student') {
  const dayKey = getIstParts().dayKey;
  const rec = await getTrackerUser(uid, name);
  const today = rec.days[dayKey] || { Physics: 0, Chemistry: 0, Biology: 0, Maths: 0, total: 0 };
  const goal = rec.dailyGoal || 8;
  const pct = Math.min(100, Math.round((today.total / goal) * 100));
  const filled = Math.round(pct / 10);
  const bar = '🟩'.repeat(filled) + '⬜'.repeat(10 - filled);

  const text =
    '📈 <b>ELISHA NEET/JEE STUDY TRACKER PRO</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `👤 <b>Scholar:</b> ${escapeHtml(rec.name)}  ·  🎓 <code>${escapeHtml(rec.batch)}</code>\n` +
    `🔥 <b>Streak:</b> <code>${rec.streak || 0} day(s)</code>  ·  ⏱️ <b>Lifetime:</b> <code>${rec.totalHours || 0}h</code>  ·  📅 <code>${dayKey}</code>\n\n` +
    `🎯 <b>Today:</b> <code>${today.total}h / ${goal}h</code> (<b>${pct}%</b>)\n${bar}\n\n` +
    `• ⚛️ <b>Physics:</b> <code>${today.Physics || 0}h</code>\n` +
    `• 🧪 <b>Chemistry:</b> <code>${today.Chemistry || 0}h</code>\n` +
    `• 🧬 <b>Biology:</b> <code>${today.Biology || 0}h</code>\n` +
    `• 📐 <b>Maths:</b> <code>${today.Maths || 0}h</code>\n\n` +
    '<i>Tip: Quick-log anytime via <code>/tracker 2 Physics</code> or tap below:</i>';

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '+1h ⚛️ Physics', callback_data: 'st:add:Physics:1' },
          { text: '+1h 🧪 Chemistry', callback_data: 'st:add:Chemistry:1' },
        ],
        [
          { text: '+1h 🧬 Biology', callback_data: 'st:add:Biology:1' },
          { text: '+1h 📐 Maths', callback_data: 'st:add:Maths:1' },
        ],
        [
          { text: '+0.5h Revision', callback_data: 'st:add:Biology:0.5' },
          { text: '🎯 Goal Cycle', callback_data: 'st:goal' },
          { text: '↩️ Undo', callback_data: 'st:undo' },
        ],
        [
          { text: '📅 7-Day History', callback_data: 'st:hist' },
          { text: '🎓 Batch', callback_data: 'st:batch' },
          { text: '🏆 Board', callback_data: 'st:board' },
        ],
      ],
    },
  };
}

export async function renderStudyHistoryView(uid, name = 'Student') {
  const rec = await getTrackerUser(uid, name);
  const days = Object.keys(rec.days || {}).sort().reverse().slice(0, 7);
  const lines = days.map((dk) => {
    const d = rec.days[dk];
    const bar = '🟩'.repeat(Math.min(10, Math.round(((d.total || 0) / (rec.dailyGoal || 8)) * 10)));
    return `• <code>${dk}</code> — <b>${d.total || 0}h</b> ${bar} (P:${d.Physics || 0} C:${d.Chemistry || 0} B:${d.Biology || 0})`;
  });
  return {
    text:
      `📅 <b>7-DAY STUDY HISTORY — ${escapeHtml(rec.name)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      (lines.length ? lines.join('\n') : '<i>No study logs recorded yet.</i>') +
      `\n\n⏱️ <b>Lifetime Total:</b> <code>${rec.totalHours || 0}h</code> · 🔥 <b>Streak:</b> <code>${rec.streak || 0}d</code>`,
    reply_markup: { inline_keyboard: [[{ text: '⬅️ Back to Tracker', callback_data: 'st:home' }]] },
  };
}

export async function renderStudyBoardView() {
  const dayKey = getIstParts().dayKey;
  const board = (await kv.get(BOARD_KEY(dayKey)).catch(() => null)) || {};
  const list = Object.values(board)
    .sort((a, b) => (b.hours || 0) - (a.hours || 0))
    .slice(0, 15);
  const medals = ['🥇', '🥈', '🥉'];
  const lines = list.map((r, i) => `${medals[i] || `#${i + 1}`} <b>${escapeHtml(r.name || 'Student')}</b> — <code>${r.hours}h</code> (🔥 ${r.streak || 1}d)`);
  return {
    text:
      `🏆 <b>TODAY'S STUDY TOPPERS (${dayKey})</b>\n━━━━━━━━━━━━━━━━━━\n` +
      (lines.length ? lines.join('\n') : 'Aaj abhi kisi ne hours log nahi kiye — <code>/tracker</code> se start karo!'),
    reply_markup: { inline_keyboard: [[{ text: '📈 My Study Tracker', callback_data: 'st:home' }]] },
  };
}

export async function handleStudyTrackerCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('st:') && !data.startsWith('study:')) return false;
  const uid = cq.from.id;
  const name = cq.from.first_name || 'Student';
  const parts = data.split(':');
  const act = parts[1];

  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      reply_markup: v.reply_markup,
    }).catch(() => {});
  };

  if (act === 'add') {
    const sub = parts[2] || 'Biology';
    const hrs = Number(parts[3] || 1);
    await logStudyHours(uid, name, sub, hrs);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Logged +${hrs}h in ${sub}! 🔥` }).catch(() => {});
    await edit(await renderStudyTrackerView(uid, name));
    return true;
  }
  if (act === 'undo') {
    const r = await undoLastStudyLog(uid, name);
    await api.answerCallbackQuery({
      callback_query_id: cq.id,
      text: r.ok ? `↩️ Undid -${r.undone.hrs}h (${r.undone.sub})` : 'Nothing to undo!',
    }).catch(() => {});
    await edit(await renderStudyTrackerView(uid, name));
    return true;
  }
  if (act === 'goal') {
    const rec = await getTrackerUser(uid, name);
    const goals = [4, 6, 8, 10, 12, 14];
    const next = goals[(goals.indexOf(rec.dailyGoal) + 1) % goals.length];
    rec.dailyGoal = next;
    await kv.set(USER_KEY(uid), rec).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Daily goal set to ${next}h 🎯` }).catch(() => {});
    await edit(await renderStudyTrackerView(uid, name));
    return true;
  }
  if (act === 'batch') {
    const rec = await getTrackerUser(uid, name);
    rec.batch = BATCHES[(BATCHES.indexOf(rec.batch) + 1) % BATCHES.length];
    await kv.set(USER_KEY(uid), rec).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Batch → ${rec.batch} 🎓` }).catch(() => {});
    await edit(await renderStudyTrackerView(uid, name));
    return true;
  }
  await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  const v =
    act === 'board'
      ? await renderStudyBoardView()
      : act === 'hist'
      ? await renderStudyHistoryView(uid, name)
      : await renderStudyTrackerView(uid, name);
  await edit(v);
  return true;
}

import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and, desc } from 'sdk/db';
import { miniappUsers, miniappSavedQuestions, miniappSessions, questionBank } from '../schema.js';
import { escapeHtml, getIstParts, notifyOwnerDm, nowSec, safeRun } from './config.js';
import { askElishaAi } from './ai_client.js';
import { avatarImage, practicePdf, storePdf } from './miniapp_files.js';
import { checkout, paymentConfig, paymentImage } from './miniapp_payments.js';
import { logStudyHours } from './study_tracker.js';

const LOCK_KEY = (uid) => `elisha:applock_v15:${uid}`;
const SUPPORT_AI_KEY = (uid) => `elisha:v61_sup:${uid}`;
const SUPPORT_TICKETS_KEY = 'elisha:v61_owner_tickets';
const REPORTS_KEY = 'elisha:q_reports_v10';
const STUDY_PLAN_KEY = (uid) => `elisha:study_plan:${uid}`;
const FOCUS_KEY = (uid) => `elisha:study_focus:${uid}`;
const MISTAKES_KEY = (uid) => `elisha:mistakes_master:${uid}`;
const FLASH_KEY = (uid) => `elisha:flash_stats:${uid}`;
const QOTD_WHO_KEY = (dayKey) => `elisha:qotd_who:${dayKey}`;
const COUPONS_KEY = 'elisha:coupons_v10';

const AVATAR_PRESETS = [
  { id: 'scholar_dark', name: 'Scholar Dark', emoji: '🎓', free: true },
  { id: 'neet_doctor', name: 'Future Doctor', emoji: '🩺', free: true },
  { id: 'jee_rocket', name: 'IIT Rocket', emoji: '🚀', free: true },
  { id: 'crown_pro', name: 'Royal Crown', emoji: '👑', free: true },
  { id: 'dna_helix', name: 'Bio Master', emoji: '🧬', free: true },
  { id: 'atom_phys', name: 'Physics Ace', emoji: '⚛️', free: true },
  { id: 'flask_chem', name: 'Chem Wizard', emoji: '🧪', free: true },
  { id: 'fire_streak', name: 'Streak Fire', emoji: '🔥', free: true },
];

export async function getUserLockStatus(uid, includeSecret = false) {
  const st = (await kv.get(LOCK_KEY(uid)).catch(() => null)) || {
    enabled: false,
    has_password: false,
    password: '',
    recovery_email: '',
    prompt_dismissed: false,
  };
  const out = {
    enabled: Boolean(st.enabled && st.has_password),
    locked: Boolean(st.enabled && st.has_password),
    has_password: Boolean(st.has_password),
    has_pin: Boolean(st.has_password),
    recovery_email: String(st.recovery_email || ''),
    prompt_dismissed: Boolean(st.prompt_dismissed),
  };
  if (includeSecret) out.password = String(st.password || '');
  return out;
}

export async function recordQotdAnswer(uid, profile, isCorrect, pickedOption) {
  const dayKey = getIstParts().dayKey;
  const list = (await kv.get(QOTD_WHO_KEY(dayKey)).catch(() => null)) || [];
  const filtered = list.filter((x) => Number(x.user_id) !== Number(uid));
  filtered.unshift({
    user_id: uid,
    first_name: profile.customDisplayName || profile.firstName || 'Scholar',
    username: profile.username || '',
    is_correct: Boolean(isCorrect),
    picked: String(pickedOption || ''),
    answered_at: getIstParts().prettyIst,
  });
  await kv.set(QOTD_WHO_KEY(dayKey), filtered.slice(0, 100), { ttl: 86400 * 3 }).catch(() => {});
  return filtered.length;
}

export async function getStoreItems() {
  return (await kv.get('elisha:store_items_v10').catch(() => null)) || [
      {
        id: 'doc_electrochemistry_500q_5565',
        title: 'ELECTROCHEMISTRY 500Q',
        category: 'Q-banks',
        subject: 'Chemistry',
        pages: 203,
        size_label: '1.5 MB',
        price_inr: 0,
        price_stars: 0,
        is_free: true,
        requires_pass: false,
        is_locked: false,
        cover_color: '#0ea5e9',
        description: 'High-yield 500 NCERT & PYQ questions for Electrochemistry',
        is_featured: true,
        owned: true,
      },
    ];
}

export const getAvatars = async () => await kv.get('elisha:miniapp_avatars') || AVATAR_PRESETS.map(a => ({ ...a }));

function payload(row) {
  try { return JSON.parse(row.payloadJson); } catch { return {}; }
}

function sessionSummary(row) {
  const p = payload(row);
  const correct = Number(p.correct_count || 0), wrong = Number(p.wrong_count || 0);
  const total = p.question_ids?.length || p.questions?.length || p.count || p.total_questions || correct+wrong+Number(p.skipped_count || 0);
  const finished_at = new Date(row.updatedAt * 1000).toISOString();
  return { session_id: row.sessionId, sessionId: row.sessionId, status: row.status, title: p.title || 'Practice Session',
    mode: p.mode || 'practice', subject: p.subject || 'Mixed', subjects: p.subjects || [], chapters: p.chapters || [],
    total, total_questions: total, attempted: correct+wrong, correct, wrong, skipped: Math.max(0,total-correct-wrong),
    accuracy: Math.round(100*correct/Math.max(1,total)), score: 4*correct-wrong, max_marks: total*4,
    duration_sec: p.duration_sec || 0, started_at: p.started_at || finished_at, finished_at, last_at: finished_at,
    is_whole_session: true, date_label: getIstParts(new Date(finished_at)).dayKey };
}

export async function readSessions(uid, limit) {
  const rows = await db.select().from(miniappSessions).where(eq(miniappSessions.userId, uid))
    .orderBy(desc(miniappSessions.updatedAt)).limit(limit).all();
  if (rows.length) return rows.map(sessionSummary);
  // Older migration wrote summary-only history into KV.
  const legacy=await kv.get('elisha:ma_recent_prac:'+uid);
  return (Array.isArray(legacy)?legacy:[]).slice(0,limit).map(r=>({
    ...r,session_id:String(r.session_id || r.id),total:r.total || r.total_questions || 0,
    total_questions:r.total || r.total_questions || 0,legacy_summary_only:true
  }));
}

export async function handleStudentExtraRoute({ route, method, body, query, uid, owner, profile, normalizeQ }) {
  const avatar = route.match(/^\/api\/avatar\/(bot|user\/(\d+)|preset\/([\w-]+))$/);
  if (avatar) {
    const id = avatar[1] === 'bot' ? (await api.getMe({}))?.id : Number(avatar[2]);
    let selected = avatar[3];
    if (avatar[2] && !query.original) {
      const user = id === uid ? profile : await db.select().from(miniappUsers).where(eq(miniappUsers.userId,id)).get();
      selected = user?.selectedAvatar;
    }
    const preset = selected && (await getAvatars()).find(a => a.id === selected && a.active !== false);
    if (avatar[3] && !preset) return { ok: false, error: 'Avatar not found.' };
    return avatarImage(id,preset);
  }
  if (route === '/api/practice/send_pdf_dm' && Array.isArray(body.question_ids)) {
    const ids = body.question_ids.map(Number).filter(Number.isSafeInteger).slice(0,100);
    const rows = ids.length ? await db.all(`SELECT * FROM question_bank WHERE id IN (${ids.join(',')})`) : [];
    if (!rows.length) return { ok: false, error: 'Session questions unavailable.' };
    const items = rows.map(q => ({ ...normalizeQ(q), selected_option: body.user_answers?.[q.id] }));
    const correct = items.filter(q => q.selected_option === q.correct_option).length;
    const wrong = items.filter(q => q.selected_option && q.selected_option !== q.correct_option).length;
    return practicePdf(uid, { ...body, items, correct, wrong, skipped: items.length-correct-wrong,
      accuracy_pct: Math.round(100*correct/Math.max(1,correct+wrong)) });
  }
  if (route.startsWith('/api/v29/pdf/download/') || route.startsWith('/api/practice/pdf_download/')) return practicePdf(uid, body, route.split('/').pop());
  if (route === '/api/v29/pdf/practice_report' || route === '/api/practice/send_pdf_dm') return practicePdf(uid, body);
  if (route === '/api/payments/qr_svg' || route.startsWith('/api/v24/pay/qr/')) {
    return paymentImage(uid, route === '/api/payments/qr_svg' ? null : route.split('/').pop(), query);
  }

  // ── 1. QOTD Who Answered ──
  if (route === '/api/qotd/who_answered') {
    const dayKey = getIstParts().dayKey;
    const list = (await kv.get(QOTD_WHO_KEY(dayKey)).catch(() => null)) || [];
    const mine = list.find((x) => Number(x.user_id) === Number(uid));
    const canView = Boolean(owner || mine);
    const question = await kv.get(`elisha:qotd:${dayKey}`);
    return {
      ok: true,
      qotd_date: dayKey,
      total_answered: list.length, total_correct: list.filter(a => a.is_correct).length,
      subject: question?.subject || '', chapter: question?.chapter || '',
      question_text: question?.question_text || '', options: question?.options || [],
      can_view_answers: canView,
      my_answer: mine || null,
      participants: canView ? list : [],
      users: canView ? list : [],
    };
  }

  // ── 2. App Lock PIN v15 (`/api/security/lock/*`) ──
  if (route === '/api/security/lock/status') {
    return { ok: true, lock: await getUserLockStatus(uid, false) };
  }
  if (route === '/api/security/lock/dismiss_prompt') {
    const cur = await getUserLockStatus(uid, true);
    await kv.set(LOCK_KEY(uid), { ...cur, prompt_dismissed: true }).catch(() => {});
    return { ok: true, lock: await getUserLockStatus(uid, false) };
  }
  if (route === '/api/security/lock/setup') {
    const cur = await getUserLockStatus(uid, true);
    const curPw = String(body.current_password || '').trim();
    const newPw = String(body.new_password || '').trim();
    if (cur.has_password && curPw !== cur.password) {
      return { ok: false, error: 'Current password incorrect.' };
    }
    if (!newPw || newPw.length < 4 || newPw.length > 20) {
      return { ok: false, error: 'Password must be 4–20 characters.' };
    }
    const next = {
      enabled: body.enabled !== false,
      has_password: true,
      password: newPw,
      recovery_email: String(body.recovery_email ?? cur.recovery_email ?? '').trim(),
      prompt_dismissed: true,
    };
    await kv.set(LOCK_KEY(uid), next).catch(() => {});
    return { ok: true, lock: await getUserLockStatus(uid, false) };
  }
  if (route === '/api/security/lock/verify') {
    const cur = await getUserLockStatus(uid, true);
    const val = String(body.password || '').trim();
    if (!cur.has_password || val === cur.password) {
      return { ok: true, unlocked: true, lock: await getUserLockStatus(uid, false) };
    }
    return { ok: false, unlocked: false, error: 'Incorrect password.' };
  }
  if (route === '/api/security/lock/toggle') {
    const cur = await getUserLockStatus(uid, true);
    if (!cur.has_password) return { ok: false, error: 'Set a password first.' };
    await kv.set(LOCK_KEY(uid), { ...cur, enabled: Boolean(body.enabled) }).catch(() => {});
    return { ok: true, lock: await getUserLockStatus(uid, false) };
  }
  if (route === '/api/security/lock/email') {
    const cur = await getUserLockStatus(uid, true);
    await kv.set(LOCK_KEY(uid), { ...cur, recovery_email: String(body.recovery_email || '').trim() }).catch(() => {});
    return { ok: true, lock: await getUserLockStatus(uid, false) };
  }
  if (route === '/api/security/lock/forgot') {
    const otp = String(Math.floor(100000 + Math.random() * 900000));
    await kv.set(`elisha:lock_otp:${uid}`, otp, { ttl: 600 }).catch(() => {});
    const sent = await api.sendMessage({
      chat_id: uid,
      text: `🔐 <b>ELISHA App Lock Recovery OTP</b>\nYour 6-digit reset code is: <code>${otp}</code>\n<i>Valid for 10 minutes.</i>`,
      parse_mode: 'HTML',
    }).catch(() => {});
    const email = (await getUserLockStatus(uid)).recovery_email;
    return { ok: Boolean(sent), sent_dm: Boolean(sent), masked_email: email.replace(/^(.).*@/,'$1***@'),
      message: sent ? '6-digit OTP sent to your Telegram DM!' : 'Unable to send the code.' };
  }
  if (route === '/api/security/lock/reset') {
    const savedOtp = await kv.get(`elisha:lock_otp:${uid}`).catch(() => null);
    const otp = String(body.otp_code || '').trim();
    const npw = String(body.new_password || '').trim();
    if (!savedOtp || otp !== String(savedOtp)) return { ok: false, error: 'Invalid or expired OTP.' };
    if (!npw || npw.length < 4) return { ok: false, error: 'New password must be at least 4 characters.' };
    const cur = await getUserLockStatus(uid, true);
    await kv.set(LOCK_KEY(uid), { ...cur, enabled: true, has_password: true, password: npw, prompt_dismissed: true }).catch(() => {});
    return { ok: true, unlocked: true, lock: await getUserLockStatus(uid, false) };
  }

  // ── 3. Support Pro v61 Tickets (Student <-> Owner Desk!) ──
  if (route === '/api/v61/support/hub' || route === '/api/v24/support/session') {
    const [aiMsgs, allTickets] = await Promise.all([
      kv.get(SUPPORT_AI_KEY(uid)).catch(() => null),
      kv.get(SUPPORT_TICKETS_KEY).catch(() => null),
    ]);
    const list = Array.isArray(allTickets) ? allTickets : [];
    const myTickets = owner ? list : list.filter((t) => Number(t.user_id) === Number(uid));
    return {
      ok: true,
      is_owner: owner,
      default_contact: profile.username ? `@${profile.username}` : String(uid),
      ai_messages: Array.isArray(aiMsgs) ? aiMsgs : [],
      messages: Array.isArray(aiMsgs) ? aiMsgs : [],
      tickets: myTickets,
      active_ticket: myTickets.find((t) => t.status !== 'resolved') || myTickets[0] || null,
    };
  }
  if (route === '/api/v61/support/owner/create' || route === '/api/v24/support/escalate') {
    const allTickets = (await kv.get(SUPPORT_TICKETS_KEY).catch(() => null)) || [];
    const tid = Date.now() % 1000000;
    const subj = String(body.subject || body.category || 'Support Request').slice(0, 80);
    const msgTxt = String(body.message || body.description || 'Need help').slice(0, 800);
    const tk = {
      id: tid,
      user_id: uid,
      user_name: profile.customDisplayName || profile.firstName || 'Scholar',
      username: profile.username || '',
      subject: subj,
      category: String(body.category || 'general'),
      contact_info: String(body.contact_info || ''),
      status: 'open',
      created_at: getIstParts().prettyIst,
      messages: [{ sender: 'user', text: msgTxt, ts: getIstParts().prettyIst }],
    };
    allTickets.unshift(tk);
    await kv.set(SUPPORT_TICKETS_KEY, allTickets.slice(0, 80)).catch(() => {});
    await notifyOwnerDm(
      `🎫 <b>NEW MINI APP SUPPORT TICKET #${tid}</b>\n` +
        `👤 ${escapeHtml(tk.user_name)} (<code>${uid}</code>)\n` +
        `📌 <b>${escapeHtml(subj)}</b>\n` +
        `💬 ${escapeHtml(msgTxt.slice(0, 300))}\n\n` +
        `Reply in Mini App Owner Desk or <code>/dmreply ${uid} your reply</code>`
    );
    const myTickets = owner ? allTickets : allTickets.filter((t) => Number(t.user_id) === Number(uid));
    return { ok: true, ticket: tk, tickets: myTickets, active_ticket: tk };
  }
  if (route === '/api/v61/support/owner/send') {
    const tid = Number(body.ticket_id || 0);
    const msgTxt = String(body.message || '').trim().slice(0, 800);
    const allTickets = (await kv.get(SUPPORT_TICKETS_KEY).catch(() => null)) || [];
    const tk = allTickets.find((t) => Number(t.id) === tid && (owner || Number(t.user_id) === Number(uid)));
    if (!tk || !msgTxt) return { ok: false, error: 'Ticket not found or empty message.' };
    tk.messages.push({ sender: owner && Number(tk.user_id) !== Number(uid) ? 'owner' : 'user', text: msgTxt, ts: getIstParts().prettyIst });
    await kv.set(SUPPORT_TICKETS_KEY, allTickets).catch(() => {});
    if (!owner) {
      await notifyOwnerDm(`💬 <b>Ticket #${tid} Reply</b> from ${escapeHtml(tk.user_name)} (<code>${uid}</code>):\n${escapeHtml(msgTxt.slice(0, 300))}`);
    }
    return { ok: true, ticket: tk, active_ticket: tk };
  }
  if (route === '/api/v61/support/owner/resolve') {
    const tid = Number(body.ticket_id || 0);
    const allTickets = (await kv.get(SUPPORT_TICKETS_KEY).catch(() => null)) || [];
    const tk = allTickets.find((t) => Number(t.id) === tid && (owner || Number(t.user_id) === Number(uid)));
    if (tk) {
      tk.status = 'resolved';
      await kv.set(SUPPORT_TICKETS_KEY, allTickets).catch(() => {});
    }
    return { ok: true, ticket: tk || null };
  }

  // ── 4. Practice Reports, Pause, Finish, Mistakes & Flashcards ──
  if (route === '/api/practice/report' || route === '/api/v28/practice/flag_question') {
    const list = (await kv.get(REPORTS_KEY).catch(() => null)) || [];
    const rep = {
      id: Date.now() % 1000000,
      question_id: Number(body.question_id || 0),
      user_id: uid,
      user_name: profile.firstName || 'Scholar',
      reason: String(body.reason || body.note || 'Flagged question').slice(0, 240),
      status: 'open',
      created_at: getIstParts().prettyIst,
    };
    list.unshift(rep);
    await kv.set(REPORTS_KEY, list.slice(0, 100)).catch(() => {});
    return { ok: true, report: rep, message: 'Question reported to Owner!' };
  }
  if (route === '/api/practice/sessions/save' || route === '/api/v28/practice/pause' || route === '/api/v28/practice/finish') {
    const sid = String(body.session_id || `ps_${uid}_${Date.now().toString(36)}`);
    const status = route.endsWith('/pause') ? 'paused' : 'completed';
    const current = await db.select().from(miniappSessions).where(eq(miniappSessions.sessionId,sid)).get();
    if (current && current.userId !== uid) return { ok: false, error: 'Session not found.' };
    const row = { sessionId: sid, userId: uid, status, payloadJson: JSON.stringify({ ...(current ? payload(current) : {}), ...body }), updatedAt: nowSec() };
    if (current) await db.update(miniappSessions).set(row).where(and(eq(miniappSessions.sessionId,sid),eq(miniappSessions.userId,uid))).run();
    else await db.insert(miniappSessions).values(row).run();
    return { ok: true, session_id: sid, status, session: sessionSummary(row) };
  }
  if (/^\/api\/(?:practice\/sessions|v28\/practice\/session)\/[^/]+$/.test(route)) {
    const sid = route.split('/').pop();
    const row = await db.select().from(miniappSessions).where(and(eq(miniappSessions.sessionId,sid),eq(miniappSessions.userId,uid))).get();
    if (!row || row.userId !== uid) return { ok: false, error: 'Session not found.' };
    const p = payload(row);
    const ids = (p.question_ids || []).slice(0,200).map(Number).filter(Number.isSafeInteger);
    const bank = ids.length ? await db.all(`SELECT * FROM question_bank WHERE id IN (${ids.join(',')})`) : [];
    const questions = ids.length ? ids.map(id => bank.find(q => q.id === id)).filter(Boolean).map(r => {
      const q = normalizeQ(r), picked = p.user_answers?.[q.id] || null;
      const correct = q.correct_option === picked;
      return { ...q, question_id: q.id, selected_option: picked, is_correct: correct, status: !picked ? 'skipped' : correct ? 'correct' : 'wrong' };
    }) : p.questions || [];
    return { ...p, ok: true, session_id: sid, session: sessionSummary(row), questions };
  }
  if (route === '/api/mistakes/master') {
    const qid = Number(body.question_id || 0);
    const set = new Set((await kv.get(MISTAKES_KEY(uid)).catch(() => null)) || []);
    if (qid) set.add(qid);
    await kv.set(MISTAKES_KEY(uid), [...set]).catch(() => {});
    return { ok: true, question_id: qid, mastered_count: set.size };
  }
  if (route === '/api/flash/stats' || route === '/api/flash/finish') {
    const st = (await kv.get(FLASH_KEY(uid)).catch(() => null)) || { reviewed: 0, mastered: 0, sessions: 0 };
    if (route === '/api/flash/stats') return { ok: true, ...st, stats: st };
    const answers = (body.results || []).slice(0,90);
    const ids = answers.map(a => Number(a.question_id)).filter(Number.isSafeInteger);
    const bank = ids.length ? await db.all(`SELECT id,correct_option FROM question_bank WHERE id IN (${ids.join(',')})`) : [];
    const keys = new Map(bank.map(q => [q.id,q.correct_option]));
    let speed_bonus = 0, streak_bonus = 0, best_streak = 0, streak = 0, correct = 0;
    const evaluated = [];
    for (const answer of answers) {
      const id = Number(answer.question_id);
      if (!keys.has(id)) continue;
      const selected = answer.selected_option || null, key = keys.get(id);
      keys.delete(id);
      const ok = key === selected;
      streak = ok ? streak+1 : 0;
      if (ok) correct++;
      best_streak = Math.max(best_streak,streak);
      const speed = ok ? Math.round(5*Math.max(0, Math.min(1, Number(answer.time_left_sec || 0)/Math.max(1,Number(body.pace_sec || 10))))) : 0;
      const bonus = ok ? Math.min(10,2*(streak-1)) : 0;
      speed_bonus += speed; streak_bonus += bonus;
      evaluated.push({ question_id: id, selected_option: selected, correct_option: key, is_correct: ok, points: ok ? 10+speed+bonus : 0 });
    }
    const total = evaluated.length;
    if (!total) return { ok: false, error: 'No valid flash answers.' };
    const perfect_bonus = correct === total && total >= 5 ? 5 : 0, day = getIstParts().dayKey;
    const today = st.day === day ? st.coins_today : 0;
    const coins_awarded = Math.min(100-today, correct*10+perfect_bonus);
    st.reviewed += total; st.mastered += correct; st.sessions++;
    st.day = day; st.coins_today = today+coins_awarded;
    await kv.set(FLASH_KEY(uid), st);
    if (coins_awarded) await db.update(miniappUsers).set({ appPoints: profile.appPoints+coins_awarded }).where(eq(miniappUsers.userId,uid)).run();
    return { ok: true, evaluated, stats: st, total, correct, wrong: total-correct, best_streak, coins_awarded,
      accuracy_pct: Math.round(100*correct/total), score: correct*10+speed_bonus+streak_bonus, speed_bonus, streak_bonus, perfect_bonus };
  }

  // ── 5. Study Focus & Study Plan ──
  if (route === '/api/study/plan' || route === '/api/study/plan/check') {
    const st = (await kv.get(STUDY_PLAN_KEY(uid)).catch(() => null)) || { tasks: [] };
    if (route === '/api/study/plan' && method === 'POST' && (body.daily_hours || body.target_exam)) {
      const subjects = body.weak_subjects?.length ? body.weak_subjects : ['Physics','Chemistry','Biology'];
      st.tasks = subjects.map((subject,i) => ({ id: String(i+1), subject, title: subject, done: false,
        minutes: Math.round(Number(body.daily_hours || 8)*60/subjects.length) }));
      await kv.set(STUDY_PLAN_KEY(uid), st);
    } else if (route === '/api/study/plan' && (body.title || body.tasks)) {
      if (Array.isArray(body.tasks)) st.tasks = body.tasks.slice(0, 40);
      else st.tasks.unshift({ id: Date.now(), title: String(body.title).slice(0, 120), done: false, created_at: getIstParts().dayKey });
      await kv.set(STUDY_PLAN_KEY(uid), st).catch(() => {});
    } else if (route === '/api/study/plan/check' && (body.block_id ?? body.id) != null) {
      const t = st.tasks.find((x) => String(x.id) === String(body.block_id ?? body.id));
      if (t) t.done = !t.done;
      await kv.set(STUDY_PLAN_KEY(uid), st).catch(() => {});
    }
    return { ok: true, tasks: st.tasks, study_plan: { ...st, blocks: st.tasks }, checked_blocks: st.tasks.filter(t => t.done).map(t => t.id) };
  }
  if (route.startsWith('/api/study/focus')) {
    const st = (await kv.get(FOCUS_KEY(uid)).catch(() => null)) || { total_minutes: 0, sessions: 0, allowed_apps: ['ELISHA Academy', 'NCERT Reader'] };
    const day = getIstParts().dayKey, logs = st.logs || [];
    const minutes = Math.min(1440,Math.max(0,Number(body.minutes ?? 25)));
    const integrity_pct = Math.min(100, Math.max(0,Number(body.integrity_pct ?? 100)));
    if (route === '/api/study/focus' && minutes > 0) {
      logs.unshift({ day, subject: body.subject || 'General', minutes, integrity_pct, distractions: Number(body.distractions || 0) });
      st.logs = logs.slice(0,200);
      await logStudyHours(uid, profile?.firstName || 'Student', String(body.subject || 'Biology'), Math.max(0.25, Math.round((minutes / 60) * 10) / 10)).catch(() => {});
      st.total_minutes += minutes;
      st.sessions += 1;
      await kv.set(FOCUS_KEY(uid), st).catch(() => {});
    } else if (route === '/api/study/focus/allowed_apps' && Array.isArray(body.allowed_apps)) {
      st.allowed_apps = body.allowed_apps.slice(0, 20);
      await kv.set(FOCUS_KEY(uid), st).catch(() => {});
    }
    const sum = rows => rows.reduce((t,r) => t+r.minutes,0);
    const today_minutes = sum(logs.filter(l => l.day === day));
    const week_minutes = sum(logs.filter(l => l.day >= getIstParts(new Date(Date.now()-6*86400000)).dayKey));
    return { ok: true, ...st, logs, today_minutes, week_minutes, integrity_pct, minutes_logged: minutes, today_focus_minutes: today_minutes,
      avg_integrity: Math.round(logs.reduce((t,r) => t+r.integrity_pct,0)/Math.max(1,logs.length)) };
  }

  // ── 6. NEET/JEE Math v26 ──
  if (route === '/api/v26/math/overview') {
    const rows = await db.all("SELECT chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(subject) LIKE '%math%' GROUP BY chapter ORDER BY cnt DESC LIMIT 40").catch(() => []);
    const total = (rows || []).reduce((a, r) => a + Number(r.cnt || 0), 0);
    return { ok: true, total, chapters: rows || [], track: (await kv.get(`elisha:v26_track:${uid}`).catch(() => null)) || 'NEET' };
  }
  if (route === '/api/v26/math/questions') {
    const cnt = Math.max(5, Math.min(40, Number(query.count || body.count || 15)));
    const rows = await db.all("SELECT * FROM question_bank WHERE LOWER(subject) LIKE '%math%' ORDER BY RANDOM() LIMIT :n", { ':n': cnt }).catch(() => []);
    return { ok: true, questions: (rows || []).map(normalizeQ) };
  }
  if (route === '/api/v26/math/answer') {
    const isCorrect = Boolean(body.is_correct);
    const nextPts = (profile.appPoints || 0) + (isCorrect ? 4 : 0);
    await safeRun(db.update(miniappUsers).set({ appPoints: nextPts, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    return { ok: true, is_correct: isCorrect, app_points: nextPts };
  }
  if (route === '/api/v26/track') {
    const tr = String(body.track || 'NEET').toUpperCase();
    await kv.set(`elisha:v26_track:${uid}`, tr).catch(() => {});
    return { ok: true, track: tr };
  }

  // ── 7. Avatars, Shine Profile v49, Coupons, Activity Recent ──
  if (route === '/api/avatars') {
    return { ok: true, avatars: await getAvatars(), original_url: `/api/avatar/user/${uid}?original=1`, selected_avatar: profile.selectedAvatar || 'scholar_dark' };
  }
  if (route === '/api/avatars/equip') {
    const av = String(body.avatar_id || body.selected_avatar || 'scholar_dark').slice(0, 40);
    await safeRun(db.update(miniappUsers).set({ selectedAvatar: av, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    return { ok: true, selected_avatar: av };
  }
  if (route === '/api/v49/profile/update') {
    const upd = { updatedAt: nowSec() };
    if (body.custom_display_name !== undefined) upd.customDisplayName = String(body.custom_display_name).slice(0, 50);
    if (body.theme) upd.theme = String(body.theme).slice(0, 20);
    if (body.selected_avatar) upd.selectedAvatar = String(body.selected_avatar).slice(0, 40);
    await safeRun(db.update(miniappUsers).set(upd).where(eq(miniappUsers.userId, uid)));
    return { ok: true, updated: upd };
  }
  if (route === '/api/v49/gmail/status') {
    return { ok: true, linked: false, gmail: '', email: '', available: false };
  }
  if (route === '/api/activity/recent') {
    const sess = await readSessions(uid,10);
    const stats = await kv.get(`elisha:ma_ans_stats:${uid}`);
    return { ok: true, recent_practice: sess, recent_sessions: sess, recent_questions: stats?.recent || [] };
  }
  if (route === '/api/coupons/redeem') {
    const code = String(body.code || '').trim().toUpperCase();
    const list = (await kv.get(COUPONS_KEY).catch(() => null)) || [];
    const hit = list.find((c) => c.code === code && c.active && c.uses < c.max_uses);
    if (!hit) return { ok: false, error: 'Invalid or expired coupon code.' };
    hit.uses += 1;
    await kv.set(COUPONS_KEY, list).catch(() => {});
    await safeRun(db.update(miniappUsers).set({ hasPass: true, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    return { ok: true, code, message: `🎉 Coupon ${code} redeemed! ELISHA Pass activated!`, has_pass: true };
  }
  if (route === '/api/payments/pass_plans') {
    return {
      ok: true,
      payment_settings: await paymentConfig(), plans: [
        { id: 'monthly', name: '30-Day ELISHA Pass', days: 30, price_inr: 49, stars: 35 },
        { id: 'quarterly', name: '90-Day NEET Pro Pass', days: 90, price_inr: 129, stars: 90 },
      ],
    };
  }

  // ── 8. STORE, LIBRARY, V20 STUDIO & MISTAKES NOTEBOOK ──
  if (['/api/store','/api/library','/api/store/claim','/api/v20/pdfs_meta','/api/v20/library','/api/v20/cart'].includes(route) || route.startsWith('/api/pdf/file/')) {
    const lib = new Set((await kv.get(`elisha:user_lib:${uid}`) || []).map(String));
    const items = (await getStoreItems()).map(item => {
      const purchased = lib.has(String(item.id));
      const can_read = owner || purchased || (!item.is_locked && (item.requires_pass ? profile.hasPass : item.is_free));
      return { ...item, purchased, owned: Boolean(can_read), can_read: Boolean(can_read), has_local_pdf: Boolean(item.has_local_pdf) };
    });
    const key = String(body.pdf_key || body.item_id || decodeURIComponent(route.split('/').pop()));
    const item = items.find(i => String(i.id) === key);
    if (route.startsWith('/api/pdf/file/') || route === '/api/store/claim') {
      if (!item?.can_read) return { ok: false, error: 'Item unavailable.' };
      if (route.startsWith('/api/pdf/file/')) return storePdf(key);
      if (!item.requires_pass) {
        lib.add(key);
        await kv.set(`elisha:user_lib:${uid}`, [...lib]);
      }
      return { ok: true, claimed: true, item, item_id: key, message: 'Added to your Library!' };
    }
    if (route === '/api/store' || route === '/api/library') {
      const filtered = items.filter(i => (route === '/api/store' || i.can_read)
        && (!query.category || query.category === 'All' || query.category === i.category)
        && (!query.subject || query.subject === 'All' || query.subject === i.subject)
        && String(i.title).toLowerCase().includes(String(query.q || '').trim().toLowerCase()));
      return { ok: true, items: filtered };
    }

    const stateKey = `elisha:v20_state:${uid}`;
    const st = await kv.get(stateKey) || {};
    const saved = new Set(st.saved_keys || st.saved || []), cart = new Set(st.cart_keys || st.cart || []);
    const pinned = new Set(st.pinned_keys || []), removed = new Set(st.removed_keys || []);
    const recent_map = st.recent_map || {};
    if (route.endsWith('/cart')) {
      if (body.action === 'clear') cart.clear();
      else if (body.action === 'save_free_bulk') {
        for (const pdf of items) {
          if (pdf.is_free && pdf.can_read && body.bulk_keys?.includes(pdf.id)) {
            saved.add(pdf.id); removed.delete(pdf.id); cart.delete(pdf.id);
          }
        }
      } else if (body.action === 'remove') cart.delete(key);
      else if (item) cart.add(key);
      else return { ok: false, error: 'Unknown PDF.' };
    } else if (route.endsWith('/library')) {
      if (body.action === 'remove') {
        removed.add(key); saved.delete(key); pinned.delete(key); delete recent_map[key];
      } else if (!item?.can_read) return { ok: false, error: 'Item unavailable.' };
      else {
        removed.delete(key);
        saved.add(key);
        if (body.action === 'pin') pinned.has(key) ? pinned.delete(key) : pinned.add(key);
        if (body.action === 'mark_read') recent_map[key] = nowSec();
      }
    }
    const state = { saved_keys: [...saved], cart_keys: [...cart], pinned_keys: [...pinned], removed_keys: [...removed], recent_map };
    if (!route.endsWith('/pdfs_meta')) await kv.set(stateKey,state);
    return { ok: true, ...state, state, pdfs: items, items, saved: state.saved_keys, cart: state.cart_keys };
  }
  if (route === '/api/mistakes') {
    const ansStats = (await kv.get(`elisha:ma_ans_stats:${uid}`).catch(() => null)) || { mistakes: [] };
    const mastered = new Set((await kv.get(MISTAKES_KEY(uid)).catch(() => null)) || []);
    const ids = (ansStats.mistakes || []).map(Number).filter((id) => id > 0 && !mastered.has(id)).slice(0, 60);
    let rows = [];
    if (ids.length) {
      rows = (await db.all(`SELECT * FROM question_bank WHERE id IN (${ids.join(',')})`).catch(() => [])) || [];
    }
    const subF = String(query.subject || '').toLowerCase();
    const qF = String(query.q || '').toLowerCase();
    const items = rows
      .map((r) => normalizeQ(r))
      .filter((q) => (!subF || subF === 'all' || String(q.subject).toLowerCase().includes(subF)) && (!qF || String(q.question_text).toLowerCase().includes(qF)));
    const by_subject = {}, chapters = {};
    for (const q of items) {
      by_subject[q.subject] = (by_subject[q.subject] || 0)+1;
      chapters[q.chapter] = (chapters[q.chapter] || 0)+1;
    }
    const top_weak_chapters = Object.entries(chapters).map(([chapter,count]) => ({ chapter,count })).sort((a,b) => b.count-a.count).slice(0,10);
    return { ok: true, items, mistakes: items, total: items.length, total_mistakes: items.length, by_subject, top_weak_chapters };
  }
  // ── 9. PAYMENTS, TELEGRAM STARS INVOICE & AUTOPAY V24 ──
  if (route === '/api/payments/checkout' || route === '/api/v24/pay/config') {
    const cfg = await paymentConfig();
    if (route.endsWith('/config')) return { ok: true, ...cfg, config: cfg };
    const target = await checkout(query);
    return target.error ? target : { ok: true, ...cfg, config: cfg, checkout: target };
  }
  if (route === '/api/payments/stars_invoice') {
    const title = String(body.item_title || 'ELISHA Scholar Pass').slice(0, 32);
    const stars = Math.max(1, Number(body.stars || body.price_stars || 35));
    try {
      const invUrl = await api.createInvoiceLink({
        title,
        description: `Unlock ${title} on ELISHA Academy Pro`,
        payload: `pass:${uid}:${body.target_id || 'monthly'}`,
        currency: 'XTR',
        prices: [{ label: title, amount: stars }],
      });
      return { ok: true, invoice_url: invUrl, stars, message: 'Invoice ready.' };
    } catch (e) {
      return { ok: false, error: e?.message || 'Stars invoice unavailable right now.' };
    }
  }
  if (route === '/api/payments/upi_submit' || route === '/api/v24/pay/create_order' || route === '/api/v24/pay/auto_confirm' || route === '/api/v24/pay/razorpay_verify') {
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    const oid = route !== '/api/v24/pay/create_order' && body.order_id
      ? String(body.order_id) : ('ELP'+Date.now().toString(36)+Math.random().toString(36).slice(2,6)).toUpperCase();
    const existing = orders.find(o => o.order_id === oid);
    if (existing && existing.user_id !== uid) return { ok: false, error: 'Order not found.' };
    if (route === '/api/v24/pay/auto_confirm') {
      if (!existing) return { ok: false, error: 'Order not found.' };
      const status = existing.status === 'pending' && existing.created_ts < nowSec()-1800 ? 'expired' : existing.status;
      return { ok: true, order: existing, status, message: status === 'pending' ? 'Awaiting verified payment.' : status };
    }
    if (route === '/api/v24/pay/razorpay_verify') return { ok: false, error: 'Razorpay verification is unavailable.' };
    if (route === '/api/v24/pay/create_order') {
      const target = await checkout(body, oid);
      if (target.error) return target;
      const amt = target.price_inr;
      const ord = {
        order_id: oid,
        id: oid,
        user_id: uid,
        user_name: profile.customDisplayName || profile.firstName || 'Scholar',
        target_type: String(body.target_type || 'pass'),
        target_id: String(body.target_id || 'monthly'),
        item_title: String(body.item_title || 'ELISHA Scholar Pass'),
        amount_inr: amt, payable_amount_inr: amt, created_ts: nowSec(), upi_link: target.upi_link,
        status: 'pending',
        utr_ref: '',
        created_at: getIstParts().prettyIst,
      };
      orders.unshift(ord);
      await kv.set('elisha:v24_pay_orders', orders.slice(0, 100));
      return { ok: true, order: { ...ord, qr_data_url: target.qr_url }, order_id: oid, upi_link: target.upi_link, amount_inr: amt, status: 'pending' };
    }
    const utr = String(body.utr_ref || body.utr || 'Submitted').trim();
    const target = existing || await checkout(body, oid);
    if (target.error) return target;
    const rec = {
      order_id: oid,
      id: oid,
      user_id: uid,
      user_name: profile.customDisplayName || profile.firstName || 'Scholar',
      target_type: String(body.target_type || 'pass'),
      target_id: String(body.target_id || 'monthly'),
      item_title: String(body.item_title || 'ELISHA Scholar Pass'),
      amount_inr: target.price_inr ?? target.amount_inr,
      utr_ref: utr,
      status: 'pending', created_ts: nowSec(),
      created_at: getIstParts().prettyIst,
    };
    if (existing) {
      if (existing.status !== 'pending' || existing.utr_ref) return { ok: true, order_id: oid, order: existing, status: existing.status };
      Object.assign(rec, existing, { utr_ref: utr });
      orders.splice(orders.indexOf(existing),1);
    }
    orders.unshift(rec);
    await kv.set('elisha:v24_pay_orders', orders.slice(0, 100));
    await notifyOwnerDm(
      `💳 <b>NEW UPI PAYMENT SUBMITTED</b>\n` +
        `• <b>Order:</b> <code>${oid}</code>\n` +
        `• <b>User:</b> ${escapeHtml(rec.user_name)} (<code>${uid}</code>)\n` +
        `• <b>Item:</b> ${escapeHtml(rec.item_title)} (₹${rec.amount_inr})\n` +
        `• <b>UTR:</b> <code>${escapeHtml(utr)}</code>`,
      {
        inline_keyboard: [[
          { text: '✅ Approve & Activate Pass', callback_data: `upay:ok:${oid}:${uid}` },
          { text: '❌ Reject', callback_data: `upay:no:${oid}:${uid}` },
        ]],
      }
    );
    return { ok: true, order_id: oid, status: rec.status, message: 'Payment submitted! Owner will verify & activate your Pass shortly.' };
  }
  if (route.startsWith('/api/v24/pay/status')) {
    const oid = route.split('/').pop();
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    const found = orders.find((o) => String(o.order_id) === String(oid) && (owner || o.user_id === uid));
    return found ? { ok: true, order_id: oid, status: found.status, order: found } : { ok: false, error: 'Order not found.' };
  }

  // ── 10. Test results and Telegram Mini App account ──
  if (route === '/api/v99/videostory/import') {
    return { ok: false, error: 'External video imports require a signed raw HTTP request. This endpoint only accepts Telegram Mini App JSON.' };
  }
  if (['/api/web_auth/config','/api/web_auth/me'].includes(route)) {
    return { ok: true, authenticated: true, token: null, google_enabled: false, user: { user_id: uid, first_name: profile.firstName, username: profile.username } };
  }
  if (route.startsWith('/api/v49/gmail/') || route.startsWith('/api/web_auth/')) {
    return { ok: false, error: 'This Mini App uses Telegram sign-in. Website accounts and Gmail linking are unavailable.' };
  }

  return null;
}

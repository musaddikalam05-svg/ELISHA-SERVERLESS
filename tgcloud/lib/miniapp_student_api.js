import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { miniappUsers, miniappSavedQuestions, miniappSessions, questionBank } from '../schema.js';
import { escapeHtml, getIstParts, isOwner, notifyOwnerDm, nowSec, safeRun } from './config.js';
import { askElishaAi } from './ai_client.js';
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

export async function handleStudentExtraRoute({ route, body, query, uid, owner, profile, normalizeQ }) {
  // ── 1. QOTD Who Answered ──
  if (route === '/api/qotd/who_answered') {
    const dayKey = getIstParts().dayKey;
    const list = (await kv.get(QOTD_WHO_KEY(dayKey)).catch(() => null)) || [];
    const mine = list.find((x) => Number(x.user_id) === Number(uid));
    const canView = Boolean(owner || mine);
    return {
      ok: true,
      qotd_date: dayKey,
      total_answered: list.length,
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
    if (cur.has_password && curPw && curPw !== cur.password) {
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
    await api.sendMessage({
      chat_id: uid,
      text: `🔐 <b>ELISHA App Lock Recovery OTP</b>\nYour 6-digit reset code is: <code>${otp}</code>\n<i>Valid for 10 minutes.</i>`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return { ok: true, message: '6-digit OTP sent to your Telegram DM!' };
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
    const status = route.endsWith('/finish') ? 'completed' : 'paused';
    await safeRun(
      db.insert(miniappSessions)
        .values({ sessionId: sid, userId: uid, status, payloadJson: JSON.stringify(body).slice(0, 6000), updatedAt: nowSec() })
        .onConflictDoUpdate({ target: miniappSessions.sessionId, set: { status, payloadJson: JSON.stringify(body).slice(0, 6000), updatedAt: nowSec() } })
    );
    return { ok: true, session_id: sid, status };
  }
  if (route === '/api/mistakes/master') {
    const qid = Number(body.question_id || 0);
    const set = new Set((await kv.get(MISTAKES_KEY(uid)).catch(() => null)) || []);
    if (qid) set.add(qid);
    await kv.set(MISTAKES_KEY(uid), [...set]).catch(() => {});
    return { ok: true, mastered_count: set.size };
  }
  if (route === '/api/flash/stats' || route === '/api/flash/finish') {
    const st = (await kv.get(FLASH_KEY(uid)).catch(() => null)) || { reviewed: 0, mastered: 0, sessions: 0 };
    if (route === '/api/flash/finish') {
      st.reviewed += Number(body.reviewed || body.total || 0);
      st.mastered += Number(body.mastered || body.known || 0);
      st.sessions += 1;
      await kv.set(FLASH_KEY(uid), st).catch(() => {});
    }
    return { ok: true, ...st };
  }

  // ── 5. Study Focus & Study Plan ──
  if (route === '/api/study/plan' || route === '/api/study/plan/check') {
    const st = (await kv.get(STUDY_PLAN_KEY(uid)).catch(() => null)) || { tasks: [] };
    if (route === '/api/study/plan' && (body.title || body.tasks)) {
      if (Array.isArray(body.tasks)) st.tasks = body.tasks.slice(0, 40);
      else st.tasks.unshift({ id: Date.now(), title: String(body.title).slice(0, 120), done: false, created_at: getIstParts().dayKey });
      await kv.set(STUDY_PLAN_KEY(uid), st).catch(() => {});
    } else if (route === '/api/study/plan/check' && body.id != null) {
      const t = st.tasks.find((x) => String(x.id) === String(body.id));
      if (t) t.done = !t.done;
      await kv.set(STUDY_PLAN_KEY(uid), st).catch(() => {});
    }
    return { ok: true, tasks: st.tasks };
  }
  if (route.startsWith('/api/study/focus')) {
    const st = (await kv.get(FOCUS_KEY(uid)).catch(() => null)) || { total_minutes: 0, sessions: 0, allowed_apps: ['ELISHA Academy', 'NCERT Reader'] };
    if (route === '/api/study/focus' && Number(body.minutes || 0) > 0) {
      await logStudyHours(uid, profile?.firstName || 'Student', String(body.subject || 'Biology'), Math.max(0.25, Math.round((Number(body.minutes || 0) / 60) * 10) / 10)).catch(() => {});
      st.total_minutes += Number(body.minutes);
      st.sessions += 1;
      await kv.set(FOCUS_KEY(uid), st).catch(() => {});
    } else if (route === '/api/study/focus/allowed_apps' && Array.isArray(body.allowed_apps)) {
      st.allowed_apps = body.allowed_apps.slice(0, 20);
      await kv.set(FOCUS_KEY(uid), st).catch(() => {});
    }
    return { ok: true, ...st };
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
    return { ok: true, avatars: AVATAR_PRESETS, selected_avatar: profile.selectedAvatar || 'scholar_dark' };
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
    return { ok: true, linked: false, email: '' };
  }
  if (route === '/api/activity/recent') {
    const sess = await db.select().from(miniappSessions).where(eq(miniappSessions.userId, uid)).limit(10).all().catch(() => []);
    return { ok: true, recent_sessions: sess || [], recent_questions: [] };
  }
  if (route === '/api/coupons/redeem') {
    const code = String(body.code || '').trim().toUpperCase();
    const list = (await kv.get(COUPONS_KEY).catch(() => null)) || [];
    const hit = list.find((c) => c.code === code && c.active && c.uses < c.max_uses);
    if (!hit) return { ok: false, error: 'Invalid or expired coupon code.' };
    hit.uses += 1;
    await kv.set(COUPONS_KEY, list).catch(() => {});
    await safeRun(db.update(miniappUsers).set({ hasPass: true, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    return { ok: true, message: `🎉 Coupon ${code} redeemed! ELISHA Pass activated!`, has_pass: true };
  }
  if (route === '/api/payments/pass_plans') {
    return {
      ok: true,
      plans: [
        { id: 'monthly', name: '30-Day ELISHA Pass', days: 30, price_inr: 49, stars: 35 },
        { id: 'quarterly', name: '90-Day NEET Pro Pass', days: 90, price_inr: 129, stars: 90 },
      ],
    };
  }

  // ── 8. STORE, LIBRARY, V20 STUDIO & MISTAKES NOTEBOOK ──
  if (route === '/api/store') {
    const items = (await kv.get('elisha:store_items_v10').catch(() => null)) || [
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
    const cat = String(query.category || 'All');
    const sub = String(query.subject || 'All');
    const qStr = String(query.q || '').trim().toLowerCase();
    const libIds = new Set((await kv.get(`elisha:user_lib:${uid}`).catch(() => null)) || []);
    const filtered = items
      .filter((it) => (cat === 'All' || !cat || it.category === cat) && (sub === 'All' || !sub || it.subject === sub) && (!qStr || String(it.title || '').toLowerCase().includes(qStr)))
      .map((it) => ({ ...it, owned: Boolean(it.is_free || owner || profile.hasPass || libIds.has(it.id)) }));
    return { ok: true, items: filtered };
  }
  if (route === '/api/library') {
    const items = (await kv.get('elisha:store_items_v10').catch(() => null)) || [];
    const libIds = new Set((await kv.get(`elisha:user_lib:${uid}`).catch(() => null)) || []);
    const qStr = String(query.q || '').trim().toLowerCase();
    const mine = items.filter((it) => (it.is_free || libIds.has(it.id) || owner) && (!qStr || String(it.title || '').toLowerCase().includes(qStr)));
    return { ok: true, items: mine };
  }
  if (route === '/api/store/claim') {
    const itemId = String(body.item_id || '');
    const lib = new Set((await kv.get(`elisha:user_lib:${uid}`).catch(() => null)) || []);
    if (itemId) lib.add(itemId);
    await kv.set(`elisha:user_lib:${uid}`, [...lib]).catch(() => {});
    return { ok: true, claimed: true, item_id: itemId, message: 'Added to your Library!' };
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
    return { ok: true, items, mistakes: items, total: items.length };
  }
  if (route === '/api/v20/pdfs_meta' || route === '/api/v20/library' || route === '/api/v20/cart') {
    const st = (await kv.get(`elisha:v20_state:${uid}`).catch(() => null)) || { saved: [], cart: [] };
    if (route === '/api/v20/library' && body.pdf_key) {
      const set = new Set(st.saved || []);
      if (body.action === 'remove') set.delete(body.pdf_key);
      else set.add(body.pdf_key);
      st.saved = [...set];
      await kv.set(`elisha:v20_state:${uid}`, st).catch(() => {});
    } else if (route === '/api/v20/cart' && body.pdf_key) {
      const set = new Set(st.cart || []);
      if (body.action === 'remove') set.delete(body.pdf_key);
      else set.add(body.pdf_key);
      st.cart = [...set];
      await kv.set(`elisha:v20_state:${uid}`, st).catch(() => {});
    }
    return { ok: true, state: st, pdfs: [], items: [], saved: st.saved, cart: st.cart };
  }

  // ── 9. PAYMENTS, TELEGRAM STARS INVOICE & AUTOPAY V24 ──
  if (route === '/api/payments/checkout' || route === '/api/v24/pay/config') {
    const cfg = (await kv.get('elisha:v24_autopay_cfg').catch(() => null)) || {
      upi_id: 'musaddik31370-1@oksbi',
      upi_name: 'ELISHA Academy',
      upi_enabled: true,
      stars_enabled: true,
      pass_price_inr: 49,
      pass_price_stars: 35,
      pass_duration_days: 30,
      razorpay_enabled: false,
    };
    return { ok: true, ...cfg, config: cfg };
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
      return { ok: true, invoice_url: invUrl };
    } catch (e) {
      return { ok: false, error: e?.message || 'Stars invoice unavailable right now.' };
    }
  }
  if (route === '/api/payments/upi_submit' || route === '/api/v24/pay/create_order' || route === '/api/v24/pay/auto_confirm' || route === '/api/v24/pay/razorpay_verify') {
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    const oid = String(body.order_id || `EL${Date.now().toString(36).toUpperCase()}`);
    if (route === '/api/v24/pay/create_order') {
      const amt = Math.max(1, Number(body.amount_inr || 49));
      const ord = {
        order_id: oid,
        id: oid,
        user_id: uid,
        user_name: profile.customDisplayName || profile.firstName || 'Scholar',
        target_type: String(body.target_type || 'pass'),
        target_id: String(body.target_id || 'monthly'),
        item_title: String(body.item_title || 'ELISHA Scholar Pass'),
        amount_inr: amt,
        status: 'pending',
        utr_ref: '',
        created_at: getIstParts().prettyIst,
      };
      orders.unshift(ord);
      await kv.set('elisha:v24_pay_orders', orders.slice(0, 100)).catch(() => {});
      const upiLink = `upi://pay?pa=musaddik31370-1@oksbi&pn=ELISHA%20Academy&am=${amt}&cu=INR&tn=${oid}`;
      return { ok: true, order: ord, order_id: oid, upi_link: upiLink, amount_inr: amt, status: 'pending' };
    }
    const utr = String(body.utr_ref || body.utr || 'Submitted').trim();
    const rec = {
      order_id: oid,
      id: oid,
      user_id: uid,
      user_name: profile.customDisplayName || profile.firstName || 'Scholar',
      target_type: String(body.target_type || 'pass'),
      target_id: String(body.target_id || 'monthly'),
      item_title: String(body.item_title || 'ELISHA Scholar Pass'),
      amount_inr: Number(body.amount_inr || 49),
      utr_ref: utr,
      status: 'submitted',
      created_at: getIstParts().prettyIst,
    };
    orders.unshift(rec);
    await kv.set('elisha:v24_pay_orders', orders.slice(0, 100)).catch(() => {});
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
    return { ok: true, order_id: oid, status: 'submitted', message: 'Payment submitted! Owner will verify & activate your Pass shortly.' };
  }
  if (route.startsWith('/api/v24/pay/status')) {
    const oid = route.split('/').pop();
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    const found = orders.find((o) => String(o.order_id) === String(oid));
    return { ok: true, order_id: oid, status: found?.status || 'pending', order: found || null };
  }

  // ── 10. SESSION DETAILS, TEST RESULTS, PDF REPORTS & WEB AUTH / GMAIL STUBS ──
  if (route.startsWith('/api/v28/practice/session')) {
    const sid = route.split('/').pop();
    const row = await db.select().from(miniappSessions).where(eq(miniappSessions.sessionId, String(sid))).get().catch(() => null);
    let payload = {};
    try { payload = JSON.parse(row?.payloadJson || '{}'); } catch {}
    return { ok: true, session_id: sid, session: row || null, ...payload };
  }
  if (route.startsWith('/api/tests/result')) {
    const attId = route.split('/').pop();
    const att = await kv.get(`elisha:cbt_att_detail:${uid}:${attId}`).catch(() => null);
    return att ? { ok: true, ...(att.summary || {}), attempt: att, questions: att.questions || [] } : { ok: true, result: null };
  }
  if (route === '/api/v29/pdf/practice_report' || route === '/api/practice/send_pdf_dm' || route.startsWith('/api/practice/pdf_download') || route.startsWith('/api/pdf/file')) {
    const title = String(body.title || 'Practice Session Report');
    const cor = Number(body.correct || 0);
    const wrg = Number(body.wrong || 0);
    const tot = Number(body.total || (cor + wrg) || 0);
    await api.sendMessage({
      chat_id: uid,
      text: `📊 <b>ELISHA PRACTICE REPORT — ${escapeHtml(title)}</b>\n━━━━━━━━━━━━━━━━━━\n• ✅ <b>Correct:</b> <code>${cor}</code>\n• ❌ <b>Wrong:</b> <code>${wrg}</code>\n• 📝 <b>Total:</b> <code>${tot}</code>\n• 🎯 <b>Accuracy:</b> <code>${tot > 0 ? Math.round((cor / tot) * 100) : 0}%</code>`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return { ok: true, sent_dm: true, message: 'Summary report sent to your Telegram DM!' };
  }
  if (route.startsWith('/api/web_auth')) {
    return { ok: true, authenticated: true, google_enabled: false, user: { user_id: uid, first_name: profile.firstName, username: profile.username } };
  }
  if (route.startsWith('/api/v49/gmail')) {
    return { ok: true, linked: false, email: '', message: 'Telegram Mini App auth is active (no Gmail linking needed).' };
  }

  return null;
}

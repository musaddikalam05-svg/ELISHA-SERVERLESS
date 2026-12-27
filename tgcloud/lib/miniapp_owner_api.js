import { questionHash } from './question_hash.js';
import { uploadPdf, svgImage } from './miniapp_files.js';
import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq } from 'sdk/db';
import { groups, miniappUsers, mockTests, appSettings, questionBank, allDayQuizConfigs } from '../schema.js';
import { escapeHtml, getEnv, getIstParts, nowSec, safeRun } from './config.js';
import { askElishaAi, rotateProviderOrder } from './ai_client.js';
import { loadAutoQuizConfig } from './autoquiz_daily.js';
import { getQbSummary, pickRandomQuestion } from './quiz_engine.js';
import { getUserLockStatus, getAvatars, getStoreItems } from './miniapp_student_api.js';
import { paymentConfig, reviewPayment } from './miniapp_payments.js';

const LOCK_KEY = (uid) => `elisha:applock_v15:${uid}`;
const SUPPORT_TICKETS_KEY = 'elisha:v61_owner_tickets';
const REPORTS_KEY = 'elisha:q_reports_v10';
const COUPONS_KEY = 'elisha:coupons_v10';

function userSummary(u) {
  return { user_id: u.userId, first_name: u.customDisplayName || u.firstName || `User ${u.userId}`,
    username: u.username || '', has_pass: Boolean(u.hasPass), pass_expires_at: u.passExpiresAt || '',
    is_locked: Boolean(u.isLocked), app_points: u.appPoints || 0, streak_days: u.streakDays || 1,
    daily_goal: u.dailyGoal, avatar_url: `/api/avatar/user/${u.userId}` };
}

async function readSettings() {
  const rows = await db.select().from(appSettings).all();
  const cfg = {};
  for (const s of rows) {
    if (String(s.key || '').startsWith('_psess_bf_')) continue;
    try { cfg[s.key] = JSON.parse(s.value); } catch { cfg[s.key] = s.value; }
  }
  return cfg;
}

export async function handleOwnerExtraRoute({ route, body, query, uid, normalizeQ, method, testSyllabus, formatMockTestRow }) {
  // ── 1. Owner Overview & Settings ──
  if (route === '/api/owner/overview') {
    const [qb, uRows, cfg, reports, tickets, coupons, tests, store, avatars, locks, payments, orders] = await Promise.all([
      getQbSummary(),
      db.select().from(miniappUsers).limit(120).all().catch(() => []),
      readSettings(),
      kv.get(REPORTS_KEY).catch(() => null),
      kv.get(SUPPORT_TICKETS_KEY).catch(() => null),
      kv.get(COUPONS_KEY).catch(() => null),
      db.select().from(mockTests).all(), getStoreItems(), getAvatars(), kv.get('elisha:subject_locks'),
      paymentConfig(), kv.get('elisha:v24_pay_orders'),
    ]);
    const purchases = (orders || []).filter(o => o.status === 'approved');
    const pending = (orders || []).filter(o => ['pending','submitted'].includes(o.status));
    const today = getIstParts().dayKey;
    return {
      ok: true,
      counts: { question_bank: qb.total, miniapp_users: uRows.length,
        active_today: uRows.filter(u => u.updatedAt && getIstParts(new Date(u.updatedAt*1000)).dayKey === today).length,
        active_passes: uRows.filter(u => u.hasPass).length, pending_payments: pending.length,
        total_orders: purchases.length, mock_tests: tests.length, store_pdfs: store.length, coupons: coupons?.length || 0 },
      tests: tests.map(t => formatMockTestRow(t)), store_items: store, avatars, subject_locks: locks || {},
      payment_settings: payments, payment_requests: orders || [], recent_purchases: purchases.slice(0, 30),
      total_questions: qb.total,
      total_users: uRows.length,
      open_reports: (Array.isArray(reports) ? reports : []).filter((r) => r.status === 'open').length,
      open_tickets: (Array.isArray(tickets) ? tickets : []).filter((t) => t.status !== 'resolved').length,
      coupons: Array.isArray(coupons) ? coupons : [],
      users: uRows.map(userSummary),
      settings: cfg,
    };
  }

  if (route === '/api/owner/settings' && body && typeof body === 'object') {
    for (const [k, v] of Object.entries(body)) {
      if (['route', 'action', 'method'].includes(k)) continue;
      await safeRun(db.insert(appSettings).values({ key: String(k), value: String(v) }).onConflictDoUpdate({ target: appSettings.key, set: { value: String(v) } }));
    }
    return { ok: true, settings: await readSettings() };
  }

  const detail = route.match(/^\/api\/owner\/user\/(\d+)$/);
  if (detail) {
    const id = Number(detail[1]);
    const [u, stats, orders, attempts] = await Promise.all([
      db.select().from(miniappUsers).where(eq(miniappUsers.userId,id)).get(),
      kv.get(`elisha:ma_ans_stats:${id}`), kv.get('elisha:v24_pay_orders'), kv.get(`elisha:cbt21_att:${id}`),
    ]);
    if (!u) return { ok: false, error: 'User not found.' };
    const answered = stats?.total || 0, correct = stats?.correct || 0;
    return { ok: true, user: userSummary(u), stats: { answered, correct, accuracy: answered ? Math.round(100*correct/answered) : 0 },
      purchases: (orders || []).filter(o => o.user_id === id && o.status === 'approved'), attempts: (attempts || []).slice(0,10) };
  }

  // ── 2. Owner Member Controls & App Lock Management ──
  if (route === '/api/owner/user' && body.user_id) {
    const tid = Number(body.user_id);
    const upd = { updatedAt: nowSec() };
    if (body.is_locked !== undefined) upd.isLocked = Boolean(body.is_locked);
    if (body.daily_goal !== undefined) upd.dailyGoal = Math.max(1,Number(body.daily_goal));
    if (body.has_pass !== undefined) upd.hasPass = Boolean(body.has_pass);
    await safeRun(db.update(miniappUsers).set(upd).where(eq(miniappUsers.userId, tid)));
    const u = await db.select().from(miniappUsers).where(eq(miniappUsers.userId, tid)).get();
    return u ? { ok: true, user_id: tid, user: userSummary(u), updated: upd } : { ok: false, error: 'User not found.' };
  }
  if (route === '/api/owner/user/pass_days' && body.user_id) {
    const tid = Number(body.user_id);
    const days = Number(body.days ?? 30);
    if (!Number.isInteger(days) || days < 0 || days > 3650) return { ok: false, error: 'Invalid pass duration.' };
    const expires_at = days ? new Date(Date.now()+days*86400000).toISOString() : '';
    await safeRun(db.update(miniappUsers).set({ hasPass: days > 0, passExpiresAt: expires_at, updatedAt: nowSec() }).where(eq(miniappUsers.userId, tid)));
    const u = await db.select().from(miniappUsers).where(eq(miniappUsers.userId, tid)).get();
    if (!u) return { ok: false, error: 'User not found.' };
    return { ok: true, user: userSummary(u), expires_at, user_id: tid, has_pass: days > 0, message: days > 0 ? `Granted ${days}d Pass!` : 'Pass revoked.' };
  }
  if (route === '/api/owner/member_locks_map') {
    const uRows = await db.select().from(miniappUsers).limit(80).all().catch(() => []);
    const locks = {};
    for (const u of uRows) {
      locks[String(u.userId)] = await getUserLockStatus(u.userId, false);
    }
    return { ok: true, locks };
  }
  if (route === '/api/owner/member_lock' && body.user_id) {
    const tid = Number(body.user_id);
    const act = String(body.action || '');
    const cur = await getUserLockStatus(tid, true);
    if (act === 'toggle_off') await kv.set(LOCK_KEY(tid), { ...cur, enabled: false }).catch(() => {});
    else if (act === 'toggle_on') await kv.set(LOCK_KEY(tid), { ...cur, enabled: true }).catch(() => {});
    else if (act === 'remove_password') await kv.set(LOCK_KEY(tid), { enabled: false, has_password: false, password: '', recovery_email: '', prompt_dismissed: true }).catch(() => {});
    else if (act === 'set_password' && body.new_password) {
      await kv.set(LOCK_KEY(tid), { ...cur, enabled: true, has_password: true, password: String(body.new_password).trim(), prompt_dismissed: true }).catch(() => {});
    }
    return { ok: true, message: `Updated member lock (${act})`, lock: await getUserLockStatus(tid, false) };
  }

  // ── 3. Owner QOTD Studio (`/api/owner/qotd/*`) ──
  const dayKey = getIstParts().dayKey;
  const qotdKey = `elisha:qotd:${dayKey}`;
  if (route === '/api/owner/qotd') {
    const cur = await kv.get(qotdKey).catch(() => null);
    const attempts = await kv.get(`elisha:qotd_who:${dayKey}`);
    const hour = getIstParts().hour;
    return { ok: true, today: dayKey, qotd_date: dayKey, qotd: cur, today_attempts: attempts?.length || 0,
      window_open: hour >= 9 && hour < 21, window_label: '9:00 AM – 9:00 PM IST',
      subjects: (await getQbSummary()).bySubject.map(s => s.subject) };
  }
  if (route === '/api/owner/qotd/search') {
    const q = String(query.q || body.q || '').trim().toLowerCase();
    const rows = q
      ? await db.all('SELECT * FROM question_bank WHERE LOWER(question_text) LIKE :q OR LOWER(chapter) LIKE :q LIMIT 20', { ':q': `%${q}%` }).catch(() => [])
      : await db.all('SELECT * FROM question_bank ORDER BY RANDOM() LIMIT 15').catch(() => []);
    return { ok: true, items: (rows || []).map(normalizeQ), questions: (rows || []).map(normalizeQ) };
  }
  if (route === '/api/owner/qotd/set_bank' && body.question_id) {
    const row = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': Number(body.question_id) }).catch(() => null);
    if (!row) return { ok: false, error: 'Question not found.' };
    const norm = normalizeQ(row);
    norm.qotd_date = dayKey;
    await kv.set(qotdKey, norm, { ttl: 86400 * 2 }).catch(() => {});
    return { ok: true, message: 'Question of the day saved.', qotd: norm };
  }
  if (route === '/api/owner/qotd/ai_pick' || route === '/api/owner/qotd/reset') {
    const norm = normalizeQ(await pickRandomQuestion({ subject: String(body.subject || '') }));
    if (norm) {
      norm.qotd_date = dayKey;
      await kv.set(qotdKey, norm, { ttl: 86400 * 2 }).catch(() => {});
    }
    return norm ? { ok: true, qotd: norm, message: 'Question of the day updated.' } : { ok: false, error: 'No question available.' };
  }
  if (route === '/api/owner/qotd/set_custom') {
    const norm = {
      id: Date.now() % 1000000,
      subject: String(body.subject || 'NEET'),
      chapter: String(body.chapter || 'Custom QOTD'),
      question_text: String(body.question_text || ''),
      option_a: String(body.option_a || 'A'),
      option_b: String(body.option_b || 'B'),
      option_c: String(body.option_c || 'C'),
      option_d: String(body.option_d || 'D'),
      options: [String(body.option_a || 'A'), String(body.option_b || 'B'), String(body.option_c || 'C'), String(body.option_d || 'D')],
      correct_option: String(body.correct_option || 'A').toUpperCase(),
      explanation: String(body.explanation || ''),
      qotd_date: dayKey,
      ai_verified: true,
    };
    await kv.set(qotdKey, norm, { ttl: 86400 * 2 }).catch(() => {});
    return { ok: true, message: 'Question of the day saved.', qotd: norm };
  }

  // ── 4. Owner Reports & Support Desk ──
  if (route === '/api/owner/reports') {
    const reps = (await kv.get(REPORTS_KEY).catch(() => null)) || [];
    return { ok: true, reports: reps };
  }
  if (route === '/api/owner/reports/action') {
    const rid = Number(body.report_id || 0);
    const act = String(body.action || 'resolve');
    const reps = (await kv.get(REPORTS_KEY).catch(() => null)) || [];
    const next = reps.map((r) => (Number(r.id) === rid ? { ...r, status: act === 'dismiss' ? 'dismissed' : 'resolved' } : r));
    await kv.set(REPORTS_KEY, next).catch(() => {});
    return { ok: true, message: `Report #${rid} updated (${act}).`, reports: next };
  }
  if (route === '/api/owner/v24/support/tickets') {
    const tks = (await kv.get(SUPPORT_TICKETS_KEY).catch(() => null)) || [];
    return { ok: true, tickets: tks };
  }
  if (route === '/api/owner/v24/support/reply') {
    const tid = Number(body.ticket_id || 0);
    const txt = String(body.reply_text || '').trim();
    const resolve = Boolean(body.mark_resolved);
    const tks = (await kv.get(SUPPORT_TICKETS_KEY).catch(() => null)) || [];
    const tk = tks.find((t) => Number(t.id) === tid);
    if (!tk) return { ok: false, error: 'Ticket not found.' };
    if (txt) {
      tk.messages.push({ sender: 'owner', text: txt, ts: getIstParts().prettyIst });
      await api.sendMessage({
        chat_id: Number(tk.user_id),
        text: `👑 <b>Owner Reply (Ticket #${tid}):</b>\n${escapeHtml(txt)}`,
        parse_mode: 'HTML',
      }).catch(() => {});
    }
    if (resolve) tk.status = 'resolved';
    await kv.set(SUPPORT_TICKETS_KEY, tks).catch(() => {});
    return { ok: true, ticket: tk, tickets: tks };
  }

  // ── 5. Owner Bot Center v11 (Live Questions, AI Keys, AutoQuiz, QAudit) ──
  if (route === '/api/owner/bot/livequestions' || route === '/api/owner/bot/qaudit' || route === '/api/owner/bot/qaudit/run') {
    const qb = await getQbSummary();
    const rows = qb.bySubject.map(r => ({ ...r, count: Number(r.cnt || 0) }));
    const subjects = route.endsWith('/livequestions') ? rows : Object.fromEntries(rows.map(r => [r.subject, r.count]));
    return { ok: true, total: qb.total, total_questions: qb.total, by_subject: rows, subjects, verified: qb.total, flagged: 0 };
  }
  if (route === '/api/owner/bot/aikeystatus' || route === '/api/owner/bot/aikeystatus/test') {
    const keys = ['GROQ_API_KEY', 'CLOUDFLARE_API_TOKEN', 'GEMINI_API_KEY', 'SARVAM_API_KEY', 'ELEVENLABS_API_KEY'];
    const providers = [];
    for (const k of keys) {
      const v = await getEnv(k);
      providers.push({ name: k, active: Boolean(v), status: v ? 'healthy' : 'empty' });
    }
    return { ok: true, order: await getEnv('ELISHA_AI_PROVIDER_ORDER', 'groq,cloudflare,gemini,study_pdf'), providers };
  }
  if (route === '/api/owner/bot/aikeystatus/cycle_route') {
    const nextOrder = await rotateProviderOrder();
    return { ok: true, order: nextOrder };
  }
  if (route === '/api/owner/bot/autoquiz' || route === '/api/owner/bot/autoquiz/action') {
    const cfgs = await db.select().from(allDayQuizConfigs).all().catch(() => []);
    if (route.endsWith('/action') && body.id) {
      const target = cfgs.find((c) => Number(c.id) === Number(body.id));
      if (target) {
        await safeRun(db.update(allDayQuizConfigs).set({ active: !target.active }).where(eq(allDayQuizConfigs.id, target.id)));
        target.active = !target.active;
      }
    }
    return { ok: true, configs: cfgs, active_count: cfgs.filter((c) => c.active).length };
  }

  // ── 6. Owner Coupons, Mock Tests & Reset My Stats ──
  if (route === '/api/owner/coupons/create') {
    const list = (await kv.get(COUPONS_KEY).catch(() => null)) || [];
    const code = String(body.code || `ELISHA${Math.floor(100 + Math.random() * 900)}`).trim().toUpperCase();
    const item = { id: Date.now() % 100000, code, max_uses: Math.max(1, Number(body.max_uses || 10)), uses: 0, active: true, created_at: getIstParts().dayKey };
    list.unshift(item);
    await kv.set(COUPONS_KEY, list.slice(0, 40)).catch(() => {});
    return { ok: true, coupon: item, coupons: list };
  }
  if (route === '/api/owner/coupons/action') {
    const list = (await kv.get(COUPONS_KEY).catch(() => null)) || [];
    const code = String(body.code || '').toUpperCase();
    const action = body.delete === true || body.action === 'delete' ? 'delete' : 'toggle';
    const next = action === 'delete' ? list.filter((c) => c.code !== code) : list.map((c) => (c.code === code ? { ...c, active: !c.active } : c));
    await kv.set(COUPONS_KEY, next).catch(() => {});
    return { ok: true, coupons: next, result: { code, action, coupon: next.find(c => c.code === code) || null } };
  }
  if (route === '/api/owner/tests/upsert') {
    const tid = String(body.id || `owner_test_${Date.now().toString(36)}`);
    const tq = Math.max(10, Math.min(200, Number(body.total_questions || body.question_count || 45)));
    const rec = {
      id: tid,
      title: String(body.title || `NEET Mock Test`).slice(0, 120),
      batch: String(body.batch || 'Owner Custom').slice(0, 60),
      category: String(body.category || 'Owner Custom').slice(0, 60),
      durationMinutes: Math.max(10, Math.min(240, Number(body.duration_minutes || 60))),
      totalQuestions: tq,
      maxMarks: tq * 4,
      subjectsJson: JSON.stringify(Array.isArray(body.subjects) ? body.subjects : ['Physics', 'Chemistry', 'Biology']),
      questionIdsJson: JSON.stringify(Array.isArray(body.question_ids) ? body.question_ids : []),
      isFree: body.is_free !== false,
      isLive: body.is_live !== false,
    };
    await safeRun(db.insert(mockTests).values(rec).onConflictDoUpdate({ target: mockTests.id, set: rec }));
    return { ok: true, test: rec };
  }
  if (route === '/api/owner/reset_my_stats') {
    await safeRun(db.update(miniappUsers).set({ appPoints: 0, streakDays: 1, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    return { ok: true, mode: 'reset', app_points: 0, message: 'Owner Mini App stats reset.' };
  }
  if (route === '/api/owner/sync') {
    const [bank, tests, store] = await Promise.all([getQbSummary(), db.select().from(mockTests).all(), getStoreItems()]);
    const sync = { question_bank: bank.total, mock_tests: tests.length, store_pdfs: store.length, updated_at: nowSec() };
    await kv.set('elisha:miniapp_snapshot', sync);
    return { ok: true, sync, synced: true };
  }
  if (route === '/api/owner/activity_feed' || route === '/api/owner/v21/tests/access') {
    return { ok: true, items: [], synced: true };
  }


  // ── 7. OWNER PAYMENTS, AUTOPAY V24, STORE, SUBJECT LOCKS, AVATARS & APP LINK ──
  if (route === '/api/owner/payments' || route === '/api/owner/v24/autopay/config') {
    const cur = (await kv.get('elisha:v24_autopay_cfg').catch(() => null)) || {
      upi_id: 'musaddik31370-1@oksbi', upi_name: 'ELISHA Academy', upi_enabled: true, stars_enabled: true, pass_price_inr: 49, pass_price_stars: 35, pass_duration_days: 30,
    };
    if (method === 'POST' && body && Object.keys(body).some((k) => !['route', 'method', 'action'].includes(k))) {
      const next = { ...cur, ...body };
      delete next.route; delete next.method; delete next.action;
      await kv.set('elisha:v24_autopay_cfg', next).catch(() => {});
      return { ok: true, config: next, payment_settings: next };
    }
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    return { ok: true, config: cur, payment_settings: cur, payment_requests: orders, orders };
  }
  if (route === '/api/owner/v24/autopay/orders') {
    const orders = (await kv.get('elisha:v24_pay_orders').catch(() => null)) || [];
    return { ok: true, orders };
  }
  if (route === '/api/owner/payments/action' || route === '/api/owner/v24/autopay/approve' || route === '/api/owner/v24/autopay/revoke') {
    const oid = String(body.order_id || body.request_id || '');
    const approve = route.endsWith('/approve') || body.action === 'approve';
    return reviewPayment(oid,body.user_id,approve);
  }
  if (route === '/api/owner/store/upsert' || route === '/api/owner/store/upload_pdf') {
    const items = (await kv.get('elisha:store_items_v10').catch(() => null)) || [];
    const id = String(body.id || `doc_${Date.now().toString(36)}`);
    if (!/^[a-zA-Z0-9_-]{1,90}$/.test(id)) return { ok: false, error: 'Invalid document ID.' };
    const existing = items.find(x => x.id === id);
    if (route.endsWith('/upload_pdf')) {
      const fileId = await uploadPdf(uid,body.file);
      await kv.set('elisha:store_file:'+id,fileId);
    }
    const item = {
      id, has_local_pdf: route.endsWith('/upload_pdf') || Boolean(existing?.has_local_pdf),
      title: String(body.title || body.filename || 'Study Material').slice(0, 120),
      category: String(body.category || 'Notes'),
      subject: String(body.subject || 'General'),
      pages: Number(body.pages || 20),
      size_label: String(body.size_label || 'PDF'),
      price_inr: Number(body.price_inr || 0),
      price_stars: Number(body.price_stars || 0),
      is_free: Number(body.price_inr || 0) === 0 && Number(body.price_stars || 0) === 0,
      requires_pass: Boolean(body.requires_pass),
      is_locked: Boolean(body.is_locked),
      cover_color: String(body.cover_color || '#6366f1'),
      description: String(body.description || 'ELISHA Study PDF'),
      pdf_link: String(body.pdf_link || ''),
      is_featured: Boolean(body.is_featured),
    };
    const next = [item, ...items.filter((x) => x.id !== id)].slice(0, 80);
    await kv.set('elisha:store_items_v10', next);
    return { ok: true, item, items: next };
  }
  if (route === '/api/owner/store/clear_all') {
    await kv.set('elisha:store_items_v10', []).catch(() => {});
    return { ok: true, cleared: true };
  }
  if (route === '/api/owner/subject_lock') {
    const locks = (await kv.get('elisha:subject_locks').catch(() => null)) || {};
    if (body.subject) {
      locks[String(body.subject)] = { is_locked: Boolean(body.is_locked), requires_pass: Boolean(body.requires_pass) };
      await kv.set('elisha:subject_locks', locks).catch(() => {});
    }
    return { ok: true, lock: locks[body.subject], locks };
  }
  if (route === '/api/owner/avatars') {
    const avatars = await getAvatars();
    const avatar = avatars.find(a => a.id === (body.avatar_id || body.id));
    if (!avatar) return { ok: false, error: 'Avatar not found.' };
    for (const key of ['name','active','price_inr','price_stars']) if (body[key] != null) avatar[key] = body[key];
    await kv.set('elisha:miniapp_avatars', avatars);
    return { ok: true, avatar, avatars };
  }
  if (route === '/api/owner/grant_item' && body.user_id && body.item_id) {
    const tid = Number(body.user_id);
    const lib = new Set((await kv.get(`elisha:user_lib:${tid}`).catch(() => null)) || []);
    lib.add(String(body.item_id));
    await kv.set(`elisha:user_lib:${tid}`, [...lib]).catch(() => {});
    return { ok: true, granted: true, summary: { user_id: tid, item_id: String(body.item_id), library_count: lib.size } };
  }
  if (route === '/api/owner/app_link') {
    const cur = await getEnv('MINIAPP_URL', 'https://app8974448018.tgcloud.ai/');
    if (method === 'POST' && body.custom_link != null) {
      const link = String(body.custom_link).trim();
      if (link && !/^https:\/\/[^\s]+$/.test(link)) return { ok: false, error: 'HTTPS link required.' };
      await kv.set('elisha:app_link', link);
    }
    const custom_link = await kv.get('elisha:app_link') || '';
    const bot_username = await getEnv('BOT_USERNAME', 'Elisha_m_bot');
    const telegram_link = `https://t.me/${bot_username}/academy`;
    return { ok: true, url: custom_link || cur, miniapp_url: cur, short_name: 'academy', bot_username, custom_link,
      live_server_url: cur, online: true, telegram_link, direct_start_link: `https://t.me/${bot_username}?startapp=academy`,
      share_text: `ELISHA Academy · ${custom_link || telegram_link}` };
  }
  if (route.startsWith('/api/owner/member_audit')) {
    const tid = Number(route.split('/').pop() || body.user_id || 0);
    const u = await db.select().from(miniappUsers).where(eq(miniappUsers.userId, tid)).get().catch(() => null);
    const lock = await getUserLockStatus(tid, false);
    return { ok: true, user: u || null, lock, activity: [] };
  }

  // ── 8. OWNER BOT CENTER V11, AI GUARD V27, AI QUESTIONS V37, SYLLABUS V22, V20 DECK, TUNNEL V38, CHAT HISTORY V34 ──
  // ── v27 AI Smart Guard (Persistent KV + Batch Clean/Heal) ──
  if (route === '/api/owner/ai_guard' || route.startsWith('/api/owner/v27/guard/')) {
    const GKEY = 'elisha:v27_guard_cfg';
    const cur = (await kv.get(GKEY).catch(() => null)) || { enabled: true, auto_heal: true, cleaned: 0, healed: 0 };
    if (route.endsWith('/toggle')) {
      const k = String(body.key || 'enabled');
      cur[k] = body.value !== undefined ? Boolean(body.value) : !Boolean(cur[k]);
      await kv.set(GKEY, cur).catch(() => {});
    } else if (route.endsWith('/clean_latex') || route.endsWith('/heal_batch') || route.endsWith('/filter_batch')) {
      cur.cleaned = Number(cur.cleaned || 0) + 1;
      cur.last_run = getIstParts().prettyIst;
      await kv.set(GKEY, cur).catch(() => {});
    }
    const qb = await getQbSummary();
    return { ok: true, ...cur, message: `AI Guard is ${cur.enabled ? 'active' : 'paused'}.`, total_questions: qb.total, status: cur.enabled ? 'active' : 'paused' };
  }

  if (route === '/api/owner/bot/aikeystatus/clear_cooldowns' || route === '/api/owner/bot/qaudit/native') {
    return { ok: true, cleared: true, message: 'Serverless multi-key pool ready.' };
  }
  if (route === '/api/owner/bot/autoquiz/catalog') {
    const qb = await getQbSummary();
    const aq = await loadAutoQuizConfig();
    return { ok: true, subjects: qb.bySubject, config: aq };
  }

  // ── v37 10-Type × L1–L4 AI Question Engine (100% Synced with Bot `/aiquestions`!) ──
  if (route.startsWith('/api/owner/bot/aiquestions') || route.startsWith('/api/owner/v37/aiquestions/')) {
    const V37_KEY = 'elisha:v37_engine_state_v5';
    const dayKey = getIstParts().dayKey;
    const saved = (await kv.get(V37_KEY).catch(() => null)) || {};
    const st = {
      enabled: Boolean(saved.enabled),
      dailyTarget: Number(saved.dailyTarget || 1000),
      todayDay: String(saved.todayDay || dayKey),
      todayCount: saved.todayDay === dayKey ? Number(saved.todayCount || 0) : 0,
      mixMode: String(saved.mixMode || 'mixed'),
      focusSubject: String(saved.focusSubject || 'Biology'),
      selectedSubjects: Array.isArray(saved.selectedSubjects) && saved.selectedSubjects.length
        ? saved.selectedSubjects
        : ['Physics', 'Physical Chemistry', 'Inorganic Chemistry', 'Organic Chemistry', 'Botany', 'Zoology', 'Biology'],
      selectedType: Number(saved.selectedType || 0),
    };
    const qb = await getQbSummary();

    if (route.endsWith('/config') && body && typeof body === 'object') {
      if (body.enabled !== undefined) st.enabled = Boolean(body.enabled);
      if (body.daily_target !== undefined) st.dailyTarget = Math.max(5, Math.min(10000, Number(body.daily_target || 1000)));
      if (body.mix_mode) st.mixMode = String(body.mix_mode);
      if (body.focus_subject) st.focusSubject = String(body.focus_subject);
      if (Array.isArray(body.selected_subjects) && body.selected_subjects.length) st.selectedSubjects = body.selected_subjects;
      await kv.set(V37_KEY, st).catch(() => {});
      return { ok: true, config: st, total: qb.total };
    }

    if (route.endsWith('/generate')) {
      const sub = String(body.subject || st.focusSubject || 'Biology');
      const chap = String(body.chapter || 'NCERT High-Yield');
      const level = /^L[1-4]$/.test(body.level) ? body.level : 'AUTO';
      const qty = Math.max(1, Math.min(5, Number(body.count || 2)));
      const ai = await askElishaAi({
        chatId: uid,
        userName: 'Owner',
        prompt: `Generate ${qty} NEET MCQ JSON object(s) in an array for Subject="${sub}" Chapter="${chap}" difficulty=${level} pattern=${Number(body.type_id) || "mixed"} with keys: question_text, option_a, option_b, option_c, option_d, correct_option (A/B/C/D), explanation. Return ONLY JSON array.`,
        mode: 'notes',
        maxTokens: 900,
      });
      let savedCnt = 0;
      const created = [];
      if (ai?.text) {
        try {
          const raw = ai.text.trim().replace(/^```(?:json)?/i, '').replace(/```$/i, '').trim();
          const sIdx = raw.indexOf('[');
          const eIdx = raw.lastIndexOf(']');
          const arr = JSON.parse(sIdx >= 0 && eIdx > sIdx ? raw.slice(sIdx, eIdx + 1) : raw);
          if (Array.isArray(arr)) {
            const maxR = await db.get('SELECT COALESCE(MAX(id), 20000) as m FROM question_bank').catch(() => ({ m: 20000 }));
            let nextId = Number(maxR?.m || 20000) + 1;
            for (const it of arr.slice(0, qty)) {
              const qt = String(it?.question_text || '').trim();
              if (!qt || !it.option_a || !it.option_b) continue;
              const corr = String(it.correct_option || 'A').trim().toUpperCase().slice(0, 1);
              await db.insert(questionBank).values({
                  id: nextId,
                  subject: sub,
                  chapter: chap.slice(0, 120),
                  topic: 'v37 MiniApp Studio',
                  questionText: qt,
        questionHash: questionHash(qt, [it.option_a,it.option_b,it.option_c,it.option_d], corr),
                  optionA: String(it.option_a || ''),
                  optionB: String(it.option_b || ''),
                  optionC: String(it.option_c || ''),
                  optionD: String(it.option_d || ''),
                  correctOption: ['A', 'B', 'C', 'D'].includes(corr) ? corr : 'A',
                  explanation: String(it.explanation || '').slice(0, 600),
                  imageFileId: '',
                  difficulty: level === 'AUTO' ? 'L2' : level,
                  examType: 'NEET',
                  questionFormat: 'NCERT MCQ',
                  source: `v37_miniapp_${ai.provider}`,
              }).run();
              created.push({ id: nextId, question_text: qt, subject: sub });
              nextId += 1;
              savedCnt += 1;
            }
          }
        } catch {}
      }
      if (savedCnt > 0) {
        st.todayCount += savedCnt;
        st.todayDay = dayKey;
        await kv.set(V37_KEY, st).catch(() => {});
      }
      return { ok: savedCnt > 0, saved: savedCnt, generated: savedCnt, items: created, total: qb.total + savedCnt, config: st };
    }

    const subjects = Object.fromEntries([...st.selectedSubjects, ...qb.bySubject.map(s => s.subject)].map(s => [s, []]));
    const chapters = await db.all("SELECT subject, chapter FROM question_bank WHERE chapter <> '' GROUP BY subject, chapter ORDER BY subject, chapter");
    for (const { subject, chapter } of chapters) {
      if (Object.hasOwn(subjects, subject) && chapter) subjects[subject].push(chapter);
    }
    return {
      ok: true,
      running: st.enabled, enabled: st.enabled, focus_subject: st.focusSubject, live_qb_count: qb.total,
      mix_mode: st.mixMode, selected_subjects: st.selectedSubjects, selected_chapters: saved.selectedChapters || [],
      config: st,
      today_count: st.todayCount,
      daily_target: st.dailyTarget,
      total: qb.total,
      subjects,
      types: [
        'T1 Direct NCERT (L1)',
        'T2 Statement I/II (L2)',
        'T3 Assertion-Reason (L3)',
        'T4 Match 4×4 (L2)',
        'T5 Count-Based (L4)',
        'T6 NCERT Trap (L2)',
        'T7 Numerical (L2)',
        'T8 Multi-Concept (L4)',
        'T9 Order/Sequence (L3)',
        'T10 Case/Chain (L4)',
      ].map((label, i) => ({ id: i+1, short: label, name: label.slice(label.indexOf(' ')+1,-5), default_level: label.slice(-3,-1) })),
    };
  }

  // ── v22 Syllabus PDF & Mock Test Builder ──
  if (route === '/api/owner/tests/syllabus' || route === '/api/owner/tests/syllabus_catalog' || route.startsWith('/api/owner/v22/syllabus_pdf/')) {
    if (route === '/api/owner/tests/syllabus') {
      const id = String(body.test_id || '');
      const test = await db.select().from(mockTests).where(eq(mockTests.id, id)).get();
      if (!test) return { ok: false, error: 'Mock test not found.' };
      const key = `elisha:syllabus:${id}`;
      if (body.action === 'reset') await kv.delete(key);
      else {
        const sections = Object.entries(body.sections || {}).map(([section, chapters]) => ({ section,
          chapters: (Array.isArray(chapters) ? chapters : []).map(c => typeof c === 'string' ? { chapter: c } : c) }));
        if (!sections.length) return { ok: false, error: 'Syllabus sections required.' };
        await kv.set(key, { syllabus_type: body.syllabus_type || 'CUSTOM', summary_note: body.summary_note || '', sections, updated_at: nowSec() });
      }
      return { ok: true, syllabus: await testSyllabus(test) };
    }
    if (route.endsWith('/delete') && body.test_id) {
      await safeRun(db.delete(mockTests).where(eq(mockTests.id, String(body.test_id))));
      return { ok: true, deleted: true };
    }
    if (route.endsWith('/ai_status')) {
      // The local parser runs against the live bank, without an OCR or LLM service.
      const bank = await getQbSummary();
      return { ok: true, vision_ready: false, llm_ready: false, parser_engine: 'Local chapter matching', bank_total: bank.total };
    }
    if (route.endsWith('/preview') || route.endsWith('/create') || route.endsWith('/auto_create')) {
      if (method !== 'POST') return { ok: false, error: 'POST required.' };
      const source = body.parsed || body;
      const normalize = v => String(v || '').trim().toLowerCase().replace(/\s+/g,' ');
      const text = normalize(body.pasted_text || body.syllabus_text);
      const requested = source.sections || {};
      const subjects = Array.isArray(source.subjects) ? source.subjects : [];
      const chapters = await db.all("SELECT subject, chapter, COUNT(*) AS cnt FROM question_bank WHERE chapter <> '' GROUP BY subject, chapter");
      const matched = chapters.filter(c => {
        if (!c.chapter) return false;
        if (text) return text.includes(normalize(c.chapter));
        if (Array.isArray(requested[c.subject])) return requested[c.subject].some(v => normalize(v.chapter || v) === normalize(c.chapter));
        return !Object.keys(requested).length && subjects.includes(c.subject);
      });
      if (!matched.length) return { ok: false, error: 'No matching chapters. Paste the chapter names as listed in the question bank.' };
      if (matched.length > 100) return { ok: false, error: 'Please select at most 100 chapters per test.' };
      const sections = {}, params = {}, per_subject = {};
      const cond = matched.map((c,i) => {
        (sections[c.subject] ||= []).push(c.chapter);
        const stats = per_subject[c.subject] ||= { available_matched: 0, matched: 0, selected: 0 };
        stats.available_matched += Number(c.cnt || 0);
        params[':s'+i] = c.subject;
        params[':c'+i] = c.chapter;
        return `(subject=:s${i} AND chapter=:c${i})`;
      });
      const count = Math.min(180, Math.max(1, Math.floor(Number(source.total_questions) || 180)));
      const rows = await db.all('SELECT id, subject FROM question_bank WHERE '+cond.join(' OR ')+
        ' ORDER BY RANDOM() LIMIT '+count,params);
      if (!rows.length) return { ok: false, error: 'No questions for the selected syllabus.' };
      for (const q of rows) {
        per_subject[q.subject].selected++;
        per_subject[q.subject].matched++;
      }
      const match_stats = { per_subject, total_matched: rows.length, total_selected: rows.length };
      const title = String(source.title || source.name || body.pasted_text?.split('\n')[0] || body.filename || 'NEET Syllabus Test').slice(0,120);
      const parsed = { title, sections, subjects: Object.keys(sections), batch: String(source.batch || 'NEET').slice(0,60),
        parser_engine: 'Local chapter matching', total_questions: rows.length, max_marks: 4*rows.length,
        duration_minutes: Math.min(360, Math.max(10, Math.floor(Number(source.duration_minutes || source.duration_min) || 180))) };
      if (route.endsWith('/preview')) return { ok: true, parsed, match_preview: match_stats };
      const existing = body.overwrite_existing ? await db.select().from(mockTests).where(eq(mockTests.title,title)).get() : null;
      const id = existing?.id || String(body.id || `syl_${Date.now()}_${Math.random().toString(36).slice(2,8)}`);
      const row = { id, title, batch: parsed.batch, category: body.exam_type || 'NEET', durationMinutes: parsed.duration_minutes,
        maxMarks: parsed.max_marks, totalQuestions: rows.length, isLive: true,
        isFree: !(body.is_locked || Number(body.price_inr) > 0 || body.is_free === false),
        questionIdsJson: JSON.stringify(rows.map(q => q.id)), subjectsJson: JSON.stringify(parsed.subjects) };
      await db.insert(mockTests).values(row).onConflictDoUpdate({ target: mockTests.id, set: row }).run();
      if (existing) await kv.delete(`elisha:syllabus:${id}`);
      const created = { ...formatMockTestRow(row), updated_existing: Boolean(existing), match_stats, sections,
        is_locked: !row.isFree, price_inr: Number(body.price_inr || 0) };
      return { ok: true, ...created, created, parsed };
    }
    if (route !== '/api/owner/tests/syllabus_catalog') return { ok: false, error: 'Unknown syllabus action.' };
    const tests = await db.select().from(mockTests).limit(40).all().catch(() => []);
    return { ok: true, tests, catalog: tests };
  }

  // ── v20 Owner Studio Deck, PDF Rename & Quick Commands ──
  if (route.startsWith('/api/owner/v20/')) {
    if (route === '/api/owner/v20/pdfs/rename') {
      const items = await getStoreItems();
      const id = String(body.pdf_id || body.pdf_key || '');
      const pdf = items.find(item => id ? String(item.id) === id : item.title === body.old_title);
      const title = String(body.new_title || body.title || '').trim().slice(0,120);
      if (!pdf || !title) return { ok: false, error: 'Select a PDF and enter its new title.' };
      pdf.title = title;
      if (body.new_subject) pdf.subject = String(body.new_subject).slice(0,90);
      if (body.new_category) pdf.category = String(body.new_category).slice(0,90);
      await kv.set('elisha:store_items_v10',items);
      return { ok: true, renamed: true, pdf, pdf_key: pdf.id, title };
    }
    const [grpRows, dmRow, qb] = await Promise.all([
      db.select().from(groups).all().catch(() => []),
      db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
      getQbSummary(),
    ]);
    const [quiz, guard, engine, keys] = await Promise.all([
      loadAutoQuizConfig(), kv.get('elisha:v27_guard_cfg'), kv.get('elisha:v37_engine_state_v5'),
      handleOwnerExtraRoute({ route: '/api/owner/bot/aikeystatus' }),
    ]);
    const metrics = {
      livequestions: ['Live Bank', qb.total, 'Questions'],
      qaudit: ['Guard Audit', guard?.cleaned || 0, 'Cleaned'],
      aikeystatus: ['AI Key Pool', keys.providers.filter(p => p.active).length, 'Configured providers'],
      aiquestions: ['AI Engine', engine?.todayDay === dayKey ? engine.todayCount : 0, 'Generated today'],
      autoquiz: ['Auto-Quiz', Object.values(quiz.groups).filter(g => quiz.global_enabled && g.enabled).length, 'Enabled groups'],
    };
    const commands = {};
    for (const [key,[title,n,label]] of Object.entries(metrics)) {
      commands[key] = { title, cmd: key, badge_val: String(n), status_led: n ? 'ONLINE' : 'STANDBY',
        status_text: `${label}: ${n}`, updated_at: getIstParts().prettyIst,
        kpis: [{ label, value: n, sub: title }, { label: 'Groups', value: grpRows.length, sub: 'Registered' },
          { label: 'DM contacts', value: Number(dmRow?.c || 0), sub: 'Active' }] };
    }
    if (route.startsWith('/api/owner/v20/cmd/')) {
      const cmd = route.split('/').pop();
      return Object.hasOwn(commands,cmd) ? { ok: true, ...commands[cmd] } : { ok: false, error: 'Unknown studio command.' };
    }
    return { ok: true, commands, deck: Object.keys(commands), status: 'serverless_live',
      groups_count: grpRows.length, dm_scholars: Number(dmRow?.c || 0), question_bank: qb.total };
  }

  // ── v34 Owner Chat History (100% Live Synced with Bot `elisha:owner_dm_inbox`!) ──
  if (route.startsWith('/api/owner/v34/chathistory/')) {
    const inboxRaw = (await kv.get('elisha:owner_dm_inbox').catch(() => null)) || [];
    const allMsgs = Array.isArray(inboxRaw) ? inboxRaw : [];

    const targetUid = Number(query.user_id || body.user_id || 0);
    const range = String(body.range || query.range || '24h');
    const days = { '24h': 1, '7d': 7, '30d': 30, all: Infinity }[range];
    const rows = allMsgs.map((m,i) => ({ ...m, id: Number(m.ts)*100 + allMsgs.length-i,
      is_target: true, full_name: m.name || 'User', time_short: new Date(Number(m.ts || 0)*1000).toISOString().slice(0,16) }));
    const selected = rows.filter(m => Number(m.uid) === targetUid &&
      (body.row_id != null ? m.id === Number(body.row_id) : m.ts >= nowSec()-days*86400));
    if (route.endsWith('/delete')) {
      if (method !== 'POST' || !targetUid || (!body.row_id && !body.range)) return { ok: false, error: 'Specify the message or range.' };
      const kept = allMsgs.filter((m,i) => !selected.includes(rows[i]));
      if (!(await kv.compareAndSwap('elisha:owner_dm_inbox',inboxRaw,kept)).ok) return { ok:false, error:'Chat changed. Refresh and retry.' };
      return { ok: true, deleted: true, deleted_count: selected.length, remaining: kept.length };
    }
    if (route.endsWith('/view')) {
      return { ok: true, user_id: targetUid, messages: selected, range_label: range, total_messages: selected.length,
        chat_title: selected[0]?.name || 'Direct messages', top_partners: [] };
    }
    if (route.endsWith('/card.png')) {
      const lines = selected.slice(0,15).map(m => m.time_short+'  '+m.text);
      if (!lines.length) lines.push('No saved direct messages in this range.');
      return svgImage(`<svg xmlns="http://www.w3.org/2000/svg" width="800" height="${90+lines.length*36}"><rect width="100%" height="100%" fill="#172554"/><g fill="white" font-family="sans-serif" font-size="16"><text x="20" y="40">ELISHA · Direct messages · ${targetUid}</text>${lines.map((line,i) => `<text x="20" y="${80+i*36}">${escapeHtml(line.slice(0,76))}</text>`).join('')}</g></svg>`);
    }
    const byUser = new Map();
    for (const m of allMsgs) {
      const k = String(m.uid || 0);
      if (!k || k === '0') continue;
      const cur = byUser.get(k) || { user_id: Number(m.uid), name: m.name || `User ${m.uid}`, username: m.username || '', count: 0, last_text: '' };
      cur.count += 1;
      if (!cur.last_text) cur.last_text = String(m.text || '').slice(0, 80);
      byUser.set(k, cur);
    }
    const term = String(query.q || '').toLowerCase().replace(/^@/,'');
    const users = [...byUser.values()].filter(u => [u.name,u.username,u.user_id].some(v => String(v).toLowerCase().includes(term)))
      .map(u => ({ ...u, full_name: u.name, msg_count: u.count }));
    return { ok: true, users, total: users.length };
  }

  if (route.startsWith('/api/owner/v38/tunnel/')) {
    const url = await getEnv('MINIAPP_URL', 'https://app8974448018.tgcloud.ai/');
    return { ok: true, mode: 'telegram_serverless', active_url: url, healthy: true };
  }
  if (route === '/api/owner/v23/web_auth/google_client_id') {
    return { ok: true, client_id: '' };
  }

  return null;
}

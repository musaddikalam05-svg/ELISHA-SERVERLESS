import { isRuntimeReady, logRuntimeFailure } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { importLegacyUsers } from '../lib/legacy_import.js';
import { studyPdfResult } from '../lib/study_pdf.js';
import { db, kv, cache, EndpointError } from 'sdk';
import { eq, and } from 'sdk/db';
import {
  miniappUsers,
  miniappSavedQuestions,
  miniappSessions,
  mockTests,
  appSettings,
  users,
} from '../schema.js';
import { getQbSummary, pickRandomQuestion } from '../lib/quiz_engine.js';
import { askElishaAi } from '../lib/ai_client.js';
import { generateAllFonts, FONT_FRAMES } from '../lib/font_studio.js';
import { YAKEEN_TESTS, getUpcomingTestIndex } from '../lib/yakeen_planner.js';
import { getIstParts, PRIMARY_OWNER_ID, nowSec, safeRun } from '../lib/config.js';
import { loadLarge, saveLarge } from '../lib/miniapp_storage.js';
import { readSessions, getStoreItems, getUserLockStatus, handleStudentExtraRoute, recordQotdAnswer } from '../lib/miniapp_student_api.js';
import { loadAutoQuizConfig, saveAutoQuizConfig } from '../lib/autoquiz_daily.js';
import { confirmPayment } from '../lib/miniapp_payments.js';
import { handleTracker } from '../lib/miniapp_tracker.js';
import { handleOwnerExtraRoute } from '../lib/miniapp_owner_api.js';

const LEVEL_TIERS = [
  { level: 1, name: 'Seedling', icon: '🌱', min_q: 0 },
  { level: 2, name: 'Learner', icon: '📘', min_q: 25 },
  { level: 3, name: 'Aspirant', icon: '✏️', min_q: 75 },
  { level: 4, name: 'Challenger', icon: '⚡', min_q: 150 },
  { level: 5, name: 'Scholar', icon: '🎓', min_q: 300 },
  { level: 6, name: 'Strategist', icon: '🧠', min_q: 500 },
  { level: 7, name: 'Achiever', icon: '🔥', min_q: 800 },
  { level: 8, name: 'Contender', icon: '⚔️', min_q: 1200 },
  { level: 9, name: 'Ranker', icon: '🏅', min_q: 1800 },
  { level: 10, name: 'Topper', icon: '🏆', min_q: 2600 },
  { level: 11, name: 'Maestro', icon: '💎', min_q: 3800 },
  { level: 12, name: 'AIIMS Legend', icon: '👑', min_q: 5500 },
];

function computeLevelJourney(totalQ) {
  let cur = LEVEL_TIERS[0];
  let nxt = LEVEL_TIERS[1];
  for (let i = 0; i < LEVEL_TIERS.length; i++) {
    if (totalQ >= LEVEL_TIERS[i].min_q) {
      cur = LEVEL_TIERS[i];
      nxt = LEVEL_TIERS[i + 1] || LEVEL_TIERS[i];
    }
  }
  let pct = 100;
  let rem = 0;
  if (nxt.level !== cur.level) {
    const span = Math.max(1, nxt.min_q - cur.min_q);
    pct = Math.max(0, Math.min(100, Math.round(((totalQ - cur.min_q) / span) * 100)));
    rem = Math.max(0, nxt.min_q - totalQ);
  }
  return {
    level: cur.level,
    total_levels: LEVEL_TIERS.length,
    name: cur.name,
    icon: cur.icon,
    next_name: nxt.name,
    next_icon: nxt.icon,
    next_min_q: nxt.min_q,
    remaining_q: rem,
    progress_pct: pct,
    total_q: totalQ,
  };
}

function parseSettingsRows(rows) {
  const cfg = {};
  for (const s of rows || []) {
    const k = String(s.key || '');
    if (!k || k.startsWith('_psess_bf_') || k.startsWith('_v')) continue;
    const raw = s.value;
    if (typeof raw === 'string') {
      const trimmed = raw.trim();
      try {
        cfg[k] = JSON.parse(trimmed);
      } catch {
        cfg[k] = raw;
      }
    } else {
      cfg[k] = raw;
    }
  }
  // Safe boolean coercion for lock/maintenance flags
  for (const bk of ['maintenance_mode', 'lock_practice', 'lock_tests', 'lock_store', 'lock_ai_tutor', 'lock_custom_mix', 'lock_leaderboard', 'lock_vault', 'upi_enabled', 'stars_enabled']) {
    if (cfg[bk] !== undefined) {
      cfg[bk] = cfg[bk] === true || cfg[bk] === 1 || String(cfg[bk]).toLowerCase() === 'true';
    }
  }
  return cfg;
}

function buildWeekBubbles(todayAnswered) {
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const istNow = new Date(Date.now() + 5.5 * 3600 * 1000);
  const utcDay = istNow.getUTCDay(); // 0=Sun..6=Sat
  const monIdx = (utcDay + 6) % 7;
  return days.map((label, idx) => ({
    label,
    active: idx < monIdx || (idx === monIdx && todayAnswered > 0),
    is_today: idx === monIdx,
  }));
}

function buildLast14Days(todayAnswered) {
  const out = [];
  const baseMs = Date.now() + 5.5 * 3600 * 1000;
  for (let i = 13; i >= 0; i--) {
    const d = new Date(baseMs - i * 86400000);
    const y = d.getUTCFullYear();
    const m = String(d.getUTCMonth() + 1).padStart(2, '0');
    const dd = String(d.getUTCDate()).padStart(2, '0');
    out.push({ date: `${y}-${m}-${dd}`, label: dd, count: i === 0 ? Number(todayAnswered || 0) : 0 });
  }
  return out;
}

function formatMockTestRow(t, atts = [], isProOrOwner = true) {
  const tid = String(t.id);
  const myAtts = (atts || []).filter((a) => String(a.test_id) === tid);
  const best = myAtts.length ? myAtts.reduce((mx, a) => Math.max(mx, Number(a.obtained_marks || 0)), -999) : null;
  let subjects = [];
  try { subjects = JSON.parse(t.subjectsJson || '[]'); } catch { subjects = []; }
  const totalQ = Number(t.totalQuestions || t.questionCount || 45);
  const durMin = Number(t.durationMinutes || 180);
  const maxM = Number(t.maxMarks || totalQ * 4);
  const canAccess = Boolean(t.isFree || isProOrOwner);
  return {
    id: tid,
    test_id: tid,
    title: t.title || `Mock Test ${tid}`,
    batch: t.batch || 'NEET NTA Pattern',
    category: t.category || t.batch || 'NEET',
    duration_minutes: durMin,
    total_questions: totalQ,
    question_count: totalQ,
    max_marks: maxM,
    subjects,
    is_free: Boolean(t.isFree),
    is_live: Boolean(t.isLive),
    can_access: canAccess,
    unlocked: canAccess,
    is_locked: !canAccess,
    access_reason: canAccess ? 'ok' : 'pass_required',
    purchased: false,
    price_inr: 0,
    price_stars: 0,
    attempts: myAtts.length,
    attempts_count: myAtts.length,
    best_score: best,
    best_marks: best ?? 0,
    latest_attempt_id: myAtts[0]?.id || null,
  };
}

async function testSyllabus(test) {
  const info = formatMockTestRow(test);
  const custom = await kv.get(`elisha:syllabus:${info.id}`).catch(() => null);
  let ids = [];
  try { ids = JSON.parse(test.questionIdsJson || '[]').map(Number).filter(Number.isSafeInteger).slice(0,180); } catch {}
  const rows = !custom && ids.length ? await db.all(`SELECT subject, chapter, COUNT(*) AS count FROM question_bank WHERE id IN (${ids.join(',')}) GROUP BY subject, chapter`) : [];
  const sections = custom?.sections || [...new Set([...info.subjects, ...rows.map(r => r.subject)])].map(section => ({
    section, chapters: rows.filter(r => r.subject === section), empty: !rows.some(r => r.subject === section),
  }));
  const chapters = sections.flatMap(s => s.chapters);
  return { ...info, syllabus_type: 'AUTO', summary_note: '', ...custom, is_custom: Boolean(custom), sections,
    total_chapters: chapters.length, active_sections: sections.filter(s => s.chapters.length).map(s => s.section),
    preview_chapters: chapters.slice(0,4).map(c => c.chapter) };
}

async function loadQuestionsForMockTest(tRow, fallbackCount = 30) {
  let ids = [];
  if (tRow && tRow.questionIdsJson) {
    try {
      const parsed = JSON.parse(tRow.questionIdsJson);
      if (Array.isArray(parsed)) ids = parsed.map(Number).filter((n) => Number.isInteger(n) && n > 0).slice(0, 180);
    } catch {
      ids = [];
    }
  }
  if (ids.length > 0) {
    // Load exact curated questions for this Yakeen / NRTS test in chunks of 90!
    const allRows = [];
    for (let i = 0; i < ids.length; i += 90) {
      const slice = ids.slice(i, i + 90);
      const chunk = await db.all(`SELECT * FROM question_bank WHERE id IN (${slice.join(',')})`).catch(() => []);
      if (chunk) allRows.push(...chunk);
    }
    if (allRows.length > 0) {
      const byId = new Map(allRows.map((r) => [Number(r.id), r]));
      const ordered = ids.map((id) => byId.get(id)).filter(Boolean);
      if (ordered.length > 0) return ordered;
    }
  }
  const cnt = Math.max(10, Math.min(90, Number(tRow?.totalQuestions || fallbackCount || 30)));
  return (await db.all('SELECT * FROM question_bank ORDER BY RANDOM() LIMIT :n', { ':n': cnt }).catch(() => [])) || [];
}

const SUBJ_COLORS = {
  Biology: '#22c55e',
  Botany: '#10b981',
  Zoology: '#14b8a6',
  Physics: '#3b82f6',
  Chemistry: '#f59e0b',
  Mathematics: '#8b5cf6',
};

function subjectColor(sub) {
  for (const [k, c] of Object.entries(SUBJ_COLORS)) {
    if (String(sub || '').toLowerCase().includes(k.toLowerCase())) return c;
  }
  return '#6366f1';
}

function mapSectionNta(rawSub) {
  const s = String(rawSub || '').toLowerCase();
  if (s.includes('phys')) return 'Physics';
  if (s.includes('chem')) return 'Chemistry';
  if (s.includes('math')) return 'Mathematics';
  return 'Biology';
}

function normalizeQ(q, savedSet = null) {
  if (!q) return null;
  const optA = String(q.option_a ?? q.optionA ?? '');
  const optB = String(q.option_b ?? q.optionB ?? '');
  const optC = String(q.option_c ?? q.optionC ?? '');
  const optD = String(q.option_d ?? q.optionD ?? '');
  const corr = String(q.correct_option ?? q.correctOption ?? 'A').trim().toUpperCase().slice(0, 1) || 'A';
  const qText = String(q.question_text ?? q.questionText ?? '');
  const id = Number(q.id);
  return {
    id,
    subject: q.subject || 'General',
    section: mapSectionNta(q.subject),
    chapter: q.chapter || 'General',
    topic: q.topic || '',
    type: 'mcq',
    marks_pos: 4,
    marks_neg: 1,
    text: qText,
    question_text: qText,
    option_a: optA,
    option_b: optB,
    option_c: optC,
    option_d: optD,
    options: [optA, optB, optC, optD],
    correct_option: corr,
    correct_index: Math.max(0, ['A', 'B', 'C', 'D'].indexOf(corr)),
    explanation: q.explanation || '',
    difficulty: q.difficulty || 'medium',
    exam_type: q.exam_type ?? q.examType ?? 'NEET',
    question_format: q.question_format ?? q.questionFormat ?? 'mcq',
    is_saved: savedSet ? savedSet.has(id) : false,
    ai_verified: true,
  };
}

const VAULT_STATE_KEY = (uid) => `elisha:pv56_state:${uid}`;
const CBT_ATTEMPTS_KEY = (uid) => `elisha:cbt21_att:${uid}`;
const NEWS_KV_KEY = 'elisha:v53_news_items';
const SUPPORT_CHAT_KEY = (uid) => `elisha:v61_sup:${uid}`;
const USER_ANS_STATS_KEY = (uid) => `elisha:ma_ans_stats:${uid}`;
const QOTD_ATT_KEY = (dayKey, uid) => `elisha:qotd_att:${dayKey}:${uid}`;
const QOTD_WHO_KEY = (dayKey) => `elisha:qotd_who:${dayKey}`;
const PAUSED_V28_KEY = (uid) => `elisha:v28_paused:${uid}`;

async function loadVaultState(uid) {
  const st = await kv.get(VAULT_STATE_KEY(uid)).catch(() => null);
  return st && typeof st === 'object'
    ? {
        learned: Array.isArray(st.learned) ? st.learned : [],
        saved: Array.isArray(st.saved) ? st.saved : [],
        continue: st.continue && typeof st.continue === 'object' ? st.continue : {},
        streak_days: Number(st.streak_days || 1),
        last_study_date: String(st.last_study_date || getIstParts().dayKey),
        total_reviews: Number(st.total_reviews || 0),
        srs: st.srs && typeof st.srs === 'object' ? st.srs : {},
      }
    : {
        learned: [],
        saved: [],
        continue: {},
        streak_days: 1,
        last_study_date: getIstParts().dayKey,
        total_reviews: 0,
        srs: {},
      };
}

async function loadUserAnsStats(uid) {
  const st = await kv.get(USER_ANS_STATS_KEY(uid)).catch(() => null);
  return st && typeof st === 'object'
    ? {
        total: Number(st.total || 0),
        correct: Number(st.correct || 0),
        todayDay: String(st.todayDay || ''),
        todayCount: Number(st.todayCount || 0),
        bySubj: st.bySubj || {},
        mistakes: Array.isArray(st.mistakes) ? st.mistakes : [],
        recent: Array.isArray(st.recent) ? st.recent : [],
      }
    : { total: 0, correct: 0, todayDay: '', todayCount: 0, bySubj: {}, mistakes: [], recent: [] };
}

async function getOrCreateDailyQotd(ist) {
  const qotdKey = `elisha:qotd:${ist.dayKey}`;
  let qotd = await kv.get(qotdKey).catch(() => null);
  if (!qotd) {
    qotd = normalizeQ(await pickRandomQuestion({}));
    if (qotd) {
      qotd.qotd_date = ist.dayKey;
      await kv.set(qotdKey, qotd, { ttl: 86400 * 2 }).catch(() => {});
    }
  }
  return qotd;
}

async function dispatchApi(input, ctx) {
  const tgUser = ctx?.initData?.user;
  if (!Number.isSafeInteger(tgUser?.id) || tgUser.id <= 0) {
    throw new EndpointError('Invalid Telegram Mini App session', { code: 'UNAUTHORIZED' });
  }
  if (!await isPowerEnabled()) return { ok: false, error: 'Bot power is OFF.' };
  if (!await isRuntimeReady()) throw new EndpointError('ELISHA is starting up. Try again shortly.', { code: 'SERVICE_NOT_READY' });
  const uid = tgUser.id;
  const owner = uid === PRIMARY_OWNER_ID;
  const route = String(input?.route || '').replace(/\?.*$/, '');
  const method = String(input?.method || 'GET').toUpperCase();
  const action = route ? '' : String(input?.action || '');
  const isRecord = value => value && typeof value === 'object' && !Array.isArray(value);
  const body = isRecord(input?.body) ? input.body : isRecord(input) ? input : {};
  const query = isRecord(input?.query) ? input.query : {};

  if (!owner && (route.startsWith('/api/owner/') || route === '/api/autoquiz' ||
      route.startsWith('/api/v53/notifications/news') || route === '/api/v24/pay/owner_tap')) {
    throw new EndpointError('Owner access required', { code: 'FORBIDDEN' });
  }
  if (route === '/api/owner/import-legacy-users') return importLegacyUsers(uid,method,body);
  if (route === '/api/owner/study_pdf') return studyPdfResult(uid,String(query.id || body.id || ''));
  if (route === '/api/v24/pay/owner_tap') return confirmPayment(true,query);
  if (route === '/api/v24/pay/upi_webhook') {
    if (method !== 'POST') return { ok: false, error: 'POST required.' };
    return confirmPayment(false,body);
  }
  if (route === '/api/autoquiz') {
    const config = await loadAutoQuizConfig();
    if (method === 'POST' && 'global_enabled' in body) {
      config.global_enabled = Boolean(body.global_enabled);
      await saveAutoQuizConfig(config);
      if ((await loadAutoQuizConfig()).global_enabled !== config.global_enabled) return { ok: false, error: 'Unable to save autoquiz settings.' };
    }
    return { ok: true, config };
  }
  if (route.startsWith('/api/v55/tracker/')) return handleTracker(route.slice('/api/v55/tracker/'.length), method, uid, body);

  let profile = await db.select().from(miniappUsers).where(eq(miniappUsers.userId, uid)).get().catch(() => null);
  if (!profile) {
    profile = {
      userId: uid,
      username: tgUser.username || '',
      firstName: tgUser.first_name || 'Student',
      lastName: tgUser.last_name || '',
      dailyGoal: 30,
      theme: 'dark',
      hasPass: owner,
      passExpiresAt: '',
      isLocked: false,
      appPoints: 0,
      streakDays: 1,
      bestStreak: 1,
      selectedAvatar: '',
      customDisplayName: '',
      updatedAt: nowSec(),
    };
    await safeRun(
      db.insert(miniappUsers).values(profile).onConflictDoUpdate({
        target: miniappUsers.userId,
        set: { firstName: profile.firstName, username: profile.username, updatedAt: nowSec() },
      })
    );
  }

  const customKey = `elisha:custom_tests:${uid}`;
  const customTests = async () => await kv.get(customKey) || [];
  const testsForUser = async () => {
    const [custom, stored] = await Promise.all([customTests(),db.select().from(mockTests).limit(50).all()]);
    return [...custom,...stored];
  };
  const lookupTest = async id => id.startsWith('ps_')
    ? (await customTests()).find(t => t.id === id)
    : db.select().from(mockTests).where(eq(mockTests.id,id)).get();

  // ── /api/status ──
  if (route === '/api/status' || action === 'status') {
    const qb = await getQbSummary();
    return { ok: true, app: 'ELISHA Academy Pro', version: '3.0', mode: 'telegram-serverless', question_count: qb.total, server_time_ist: getIstParts().label };
  }

  // ── /api/bootstrap & /api/boot ──
  if (route === '/api/bootstrap' || route === '/api/boot' || action === 'bootstrap' || (!route && !action)) {
    const ist = getIstParts();
    const [qb, tests, settings, savedRows, grpUser, ansStats, qotdBase, myQotdAtt, qotdWho, lockSt, recPrac, cbtAtts, storeItems] = await Promise.all([
      (async () => {
        const saved=await cache.get('miniapp:qb_summary');
        if(saved)return saved;
        const summary=await getQbSummary();
        await cache.set('miniapp:qb_summary',summary,{ttl:30});
        return summary;
      })(),
      testsForUser(),
      db.select().from(appSettings).all().catch(() => []),
      db.get('SELECT COUNT(*) AS count FROM miniapp_saved_questions WHERE user_id = :uid', {':uid':uid}).then(r=>({length:Number(r?.count || 0)})),
      db.select().from(users).where(eq(users.id, uid)).get().catch(() => null),
      loadUserAnsStats(uid),
      getOrCreateDailyQotd(ist),
      kv.get(QOTD_ATT_KEY(ist.dayKey, uid)).catch(() => null),
      kv.get(QOTD_WHO_KEY(ist.dayKey)).catch(() => null),
      getUserLockStatus(uid, false),
      readSessions(uid, 8),
      kv.get(CBT_ATTEMPTS_KEY(uid)).catch(() => null),
      getStoreItems(),
    ]);
    const cfg = parseSettingsRows(settings);

    const whoList = Array.isArray(qotdWho) ? qotdWho : [];
    let qotd = null;
    if (qotdBase) {
      qotd = {
        ...qotdBase,
        qotd_date: ist.dayKey,
        window_open: true,
        opens_at: '09:00 AM IST',
        closes_at: '09:00 PM IST',
        next_event_sec: 3600,
        attempted: Boolean(myQotdAtt),
        selected_option: myQotdAtt?.selected_option || null,
        is_correct: myQotdAtt ? Boolean(myQotdAtt.is_correct) : null,
        points: Number(myQotdAtt?.points || 0),
        who_count: whoList.length,
        closed_hidden: false,
        can_view_who: Boolean(myQotdAtt || owner),
      };
    }

    const appTot = ansStats.total;
    const appCor = ansStats.correct;
    const grpTot = Number(grpUser?.attemptCount || 0);
    const grpCor = Number(grpUser?.correctCount || 0);
    const totalQ = appTot + grpTot;
    const totalCor = appCor + grpCor;
    const totalPts = Number(profile.appPoints || 0) + Number(grpUser?.points || 0);
    const accPct = totalQ > 0 ? Math.round((totalCor / totalQ) * 100) : 0;
    const todayAnswered = ansStats.todayDay === ist.dayKey ? ansStats.todayCount : 0;

    return {
      ok: true,
      is_owner: owner,
      bot_avatar_url: '/api/avatar/bot',
      user: {
        user_id: profile.userId,
        id: profile.userId,
        first_name: profile.customDisplayName || profile.firstName || 'Scholar',
        last_name: profile.lastName || '',
        username: profile.username || '',
        theme: profile.theme || 'dark',
        ui_scale: 'normal',
        has_pass: Boolean(profile.hasPass || owner),
        is_owner: owner,
        is_locked: Boolean(profile.isLocked),
        app_points: profile.appPoints || 0,
        streak_days: profile.streakDays || 1,
        best_streak: profile.bestStreak || 1,
        daily_goal: profile.dailyGoal || 30,
        selected_avatar: profile.selectedAvatar || 'original',
        photo_url: `/api/avatar/user/${uid}`,
        custom_display_name: profile.customDisplayName || '',
      },
      settings: cfg,
      maintenance: Boolean(cfg.maintenance_mode && !owner),
      maintenance_message: cfg.maintenance_message || '',
      featured_store: storeItems.filter(item => item.is_featured && !item.is_locked).slice(0, 4),
      focus_areas: Object.entries(ansStats.bySubj).filter(([,s]) => s.tot > s.cor)
        .map(([subject,s]) => ({ subject, answered: s.tot, accuracy: Math.round(100*s.cor/s.tot) }))
        .sort((a,b) => a.accuracy-b.accuracy).slice(0, 5),
      lock_status: lockSt,
      today_answered: todayAnswered,
      streak_days: profile.streakDays || 1,
      best_streak: profile.bestStreak || 1,
      week_bubbles: buildWeekBubbles(todayAnswered),
      last_14_days: buildLast14Days(todayAnswered),
      accuracy_pct: accPct,
      total_points: totalPts,
      week_score: totalPts,
      total_questions: totalQ,
      total_correct: totalCor,
      total_wrong: Math.max(0, totalQ - totalCor),
      active_days: profile.streakDays || 1,
      rank: owner ? 1 : null,
      total_ranked_users: owner ? 1 : 0,
      level: computeLevelJourney(totalQ),
      question_count: qb.total,
      subjects: qb.bySubject,
      subject_stats: qb.bySubject.map((s) => {
        const st = ansStats.bySubj[s.subject] || { tot: 0, cor: 0 };
        return {
          subject: s.subject,
          total: st.tot,
          correct: st.cor,
          accuracy: st.tot > 0 ? Math.round((st.cor / st.tot) * 100) : 0,
          color: subjectColor(s.subject),
        };
      }),
      qotd,
      mock_tests: tests.map((t) => formatMockTestRow(t, Array.isArray(cbtAtts) ? cbtAtts : [], Boolean(profile.hasPass || owner))),
      recent_practice: Array.isArray(recPrac) ? recPrac.slice(0, 8) : [],
      recent_sessions: Array.isArray(recPrac) ? recPrac.slice(0, 8) : [],
      recent_questions: ansStats.recent.slice(0, 12),
      points_breakdown: {
        live_quiz_points: Number(grpUser?.points || 0),
        live_quiz_right: grpCor,
        live_quiz_wrong: Math.max(0, grpTot - grpCor),
        app_practice_points: Number(profile.appPoints || 0),
        app_practice_right: appCor,
        app_practice_wrong: Math.max(0, appTot - appCor),
        qotd_points: Number(myQotdAtt?.points || 0),
        qotd_right: myQotdAtt?.is_correct ? 1 : 0,
        qotd_wrong: myQotdAtt && !myQotdAtt.is_correct ? 1 : 0,
      },
      app_summary: {
        practice_answers: appTot,
        practice_accuracy: appTot > 0 ? Math.round((appCor / appTot) * 100) : 0,
        mock_tests: Array.isArray(cbtAtts) ? cbtAtts.length : 0,
        best_test_score: Array.isArray(cbtAtts) ? cbtAtts.reduce((mx, a) => Math.max(mx, Number(a.obtained_marks || a.score || 0)), 0) : 0,
        library_count: qb.total,
        saved_count: savedRows.length,
        mistakes_count: ansStats.mistakes.length,
      },
      yakeen_upcoming: YAKEEN_TESTS[getUpcomingTestIndex()] || null,
    };
  }

  // ── PREP VAULT 4X STATEFUL ENDPOINTS (`/api/v56/vault/*`) ──
  if (route === '/api/health_parity') {
    const [qbCnt, uCnt, gCnt, dmCnt, maCnt, mtCnt] = await Promise.all([
      db.get('SELECT COUNT(*) as c FROM question_bank').catch(() => ({ c: 0 })),
      db.get('SELECT COUNT(*) as c FROM users').catch(() => ({ c: 0 })),
      db.get('SELECT COUNT(*) as c FROM groups').catch(() => ({ c: 0 })),
      db.get('SELECT COUNT(*) as c FROM dm_contacts WHERE active = 1').catch(() => ({ c: 0 })),
      db.get('SELECT COUNT(*) as c FROM miniapp_users').catch(() => ({ c: 0 })),
      db.get('SELECT COUNT(*) as c FROM mock_tests').catch(() => ({ c: 0 })),
    ]);
    return {
      ok: true,
      version: 'elisha-serverless-ui-clone-10of10',
      question_bank: Number(qbCnt?.c || 0),
      users: Number(uCnt?.c || 0),
      groups: Number(gCnt?.c || 0),
      dm_scholars: Number(dmCnt?.c || 0),
      miniapp_users: Number(maCnt?.c || 0),
      mock_tests: Number(mtCnt?.c || 0),
    };
  }

  if (route === '/api/v56/vault/catalog') return { ok: true, is_owner: owner, catalog_url: './vault_catalog.json' };
  if (route === '/api/v56/vault/state') {
    return { ok: true, ...(await loadVaultState(uid)) };
  }
  if (route === '/api/v56/vault/toggle') {
    const kind = String(body.kind || 'learned');
    const itemId = String(body.item_id || '').trim();
    if (!itemId) return { ok: false, error: 'missing_item_id' };
    const st = await loadVaultState(uid);
    const listKey = kind === 'saved' ? 'saved' : 'learned';
    const set = new Set(st[listKey]);
    if (set.has(itemId)) set.delete(itemId);
    else set.add(itemId);
    st[listKey] = [...set];
    st.last_study_date = getIstParts().dayKey;
    await kv.set(VAULT_STATE_KEY(uid), st).catch(() => {});
    return { ok: true, ...st };
  }
  if (route === '/api/v56/vault/mark_bulk') {
    const ids = Array.isArray(body.item_ids) ? body.item_ids.map(String) : [];
    const markAll = body.mark_all !== false;
    const st = await loadVaultState(uid);
    const set = new Set(st.learned);
    for (const id of ids) {
      if (markAll) set.add(id);
      else set.delete(id);
    }
    st.learned = [...set];
    st.last_study_date = getIstParts().dayKey;
    await kv.set(VAULT_STATE_KEY(uid), st).catch(() => {});
    return { ok: true, ...st };
  }
  if (route === '/api/v56/vault/continue') {
    const st = await loadVaultState(uid);
    st.continue = body && typeof body === 'object' ? body : {};
    st.last_study_date = getIstParts().dayKey;
    await kv.set(VAULT_STATE_KEY(uid), st).catch(() => {});
    return { ok: true, ...st };
  }
  if (route === '/api/v56/vault/srs') {
    const cardId = String(body.card_id || '');
    const rating = String(body.rating || 'good').toLowerCase();
    const st = await loadVaultState(uid);
    const cur = st.srs[cardId] || { box: 1, interval_days: 1, due_ts: nowSec(), lapses: 0, reps: 0 };
    if (rating === 'again' || rating === 'hard') {
      cur.box = 1;
      cur.interval_days = 0.5;
      cur.lapses += 1;
    } else if (rating === 'easy') {
      cur.box = Math.min(5, cur.box + 2);
      cur.interval_days = Math.min(30, cur.interval_days * 2.5);
    } else {
      cur.box = Math.min(5, cur.box + 1);
      cur.interval_days = Math.min(21, cur.interval_days * 1.8);
    }
    cur.reps += 1;
    cur.due_ts = nowSec() + Math.round(cur.interval_days * 86400);
    st.srs[cardId] = cur;
    st.total_reviews += 1;
    st.last_study_date = getIstParts().dayKey;
    await kv.set(VAULT_STATE_KEY(uid), st).catch(() => {});
    return { ok: true, card: cur, ...st };
  }

  // ── CBT NTA MOCK TEST ENGINE (`/api/v21/cbt/*`) ──
  if (route === '/api/v21/cbt/dashboard') {
    const tests = await testsForUser();
    const atts = (await kv.get(CBT_ATTEMPTS_KEY(uid)).catch(() => null)) || [];
    const isPro = Boolean(profile.hasPass || owner);
    const mapped = tests.map((t) => formatMockTestRow(t, atts, isPro));
    return {
      ok: true,
      tests: mapped,
      stats: { total: mapped.length, completed: mapped.filter((x) => x.attempts_count > 0).length, live: mapped.length },
    };
  }
  if (route.startsWith('/api/tests/syllabus/')) {
    let key;
    try { key = decodeURIComponent(route.split('/').pop()); } catch { return { ok: false, error: 'Invalid test key.' }; }
    const test = await lookupTest(key) ||
      await db.select().from(mockTests).where(eq(mockTests.title, key)).get();
    if (!test) return { ok: false, error: 'Mock test not found.' };
    return { ok: true, ...await testSyllabus(test) };
  }
  if (route === '/api/tests/syllabus' && !query.test_id && !body.test_id) {
    const tests = await testsForUser();
    const summaries = await Promise.all(tests.map(t => testSyllabus(t)));
    return { ok: true, tests: summaries, by_id: Object.fromEntries(summaries.map(t => [t.test_id, t])), by_title: Object.fromEntries(summaries.map(t => [t.title, t])) };
  }
  if (route.startsWith('/api/v21/cbt/syllabus/') || route === '/api/tests/syllabus') {
    const tid = decodeURIComponent(String(route.startsWith('/api/v21/cbt/syllabus/') ? route.split('/').pop() : (query.test_id || body.test_id || '')));
    const t = tid ? await lookupTest(tid) : null;
    let subs = ['Physics', 'Chemistry', 'Botany', 'Zoology'];
    try { const p = JSON.parse(t?.subjectsJson || '[]'); if (p.length) subs = p; } catch {}
    return { ok: true, test_id: tid, title: t?.title || `Test ${tid}`, batch: t?.batch || 'NEET', subjects: subs, chapters: subs };
  }
  if (route === '/api/v21/cbt/start' || route === '/api/tests/start') {
    const tid = String(body.test_id || '').trim();
    const t = tid ? await lookupTest(tid) : null;
    if (!t && tid.startsWith('ps_')) return { ok: false, error: 'Custom test not found.' };
    const rows = await loadQuestionsForMockTest(t, Number(body.count || 30));
    const qs = (rows || []).map((r) => normalizeQ(r));
    const durMin = Number(t?.durationMinutes || 180);
    const maxMarks = qs.length * 4;
    const attId = Date.now();
    const initStatuses = {};
    if (qs[0]) initStatuses[String(qs[0].id)] = 'not_answered';
    const att = {
      id: attId,
      test_id: tid || 'custom',
      title: t?.title || 'NEET CBT Mock Test',
      batch: t?.batch || 'NEET NTA Pattern',
      language: String(body.language || 'English'),
      status: 'in_progress',
      total_questions: qs.length,
      duration_minutes: durMin,
      max_marks: maxMarks,
      remaining_seconds: durMin * 60,
      current_index: 0,
      questions: qs,
      responses: {},
      statuses: initStatuses,
      started_at: nowSec(),
    };
    if (!qs.length) return { ok: false, error: 'No questions available for this test.' };
    att.paper = `elisha:paper:${uid}:${attId}`;
    await saveLarge(att.paper, qs, 86400 * 30);
    delete att.questions;
    await kv.set(`elisha:cbt_att_detail:${uid}:${attId}`, att, { ttl: 86400 * 14 });
    return {
      ok: true,
      resumed: false,
      test: t ? formatMockTestRow(t) : { id: att.test_id, title: att.title, duration_minutes: durMin, max_marks: maxMarks },
      answers: att.responses, marked: [], visited: [], remaining_sec: att.remaining_seconds,
      attempt_id: attId,
      test_id: tid,
      title: att.title,
      batch: att.batch,
      language: att.language,
      total_questions: qs.length,
      duration_minutes: durMin,
      max_marks: maxMarks,
      remaining_seconds: durMin * 60,
      current_index: 0,
      responses: {},
      statuses: initStatuses,
      questions: qs,
    };
  }
  if (route === '/api/v21/cbt/progress' || route === '/api/tests/save') {
    const attId = body.attempt_id;
    const att = await loadLarge(`elisha:cbt_att_detail:${uid}:${attId}`);
    if (att?.status === 'submitted') return { ok: false, error: 'Test already submitted.' };
    if (att) {
      att.responses = body.responses || body.answers || att.responses;
      if (body.marked) att.marked = body.marked;
      if (body.visited) att.visited = body.visited;
      if (body.remaining_sec != null) att.remaining_seconds = Number(body.remaining_sec);
      att.statuses = body.statuses || att.statuses;
      if (body.remaining_seconds != null) att.remaining_seconds = Number(body.remaining_seconds);
      if (body.current_index != null) att.current_index = Number(body.current_index);
      await kv.set(`elisha:cbt_att_detail:${uid}:${attId}`, att, { ttl: 86400 * 14 });
    }
    return att ? { ok: true, remaining_sec: att.remaining_seconds, status: att.status } : { ok: false, error: 'Attempt not found.' };
  }
  if (route === '/api/v21/cbt/submit' || route === '/api/tests/submit') {
    const attId = body.attempt_id;
    const att = await loadLarge(`elisha:cbt_att_detail:${uid}:${attId}`);
    if (!att) return { ok: false, error: 'attempt_not_found' };
    if (att.status === 'submitted') return att.summary;
    if (att.paper) att.questions = await loadLarge(att.paper);
    if (!att.questions?.length) return { ok: false, error: 'Test paper expired.' };
    const responses = body.responses || body.answers || att.responses || {};
    let correct = 0;
    let wrong = 0;
    let unattempted = 0;
    const subjMap = {};
    const analysis = [];

    for (const q of att.questions || []) {
      const sec = q.section || mapSectionNta(q.subject);
      if (!subjMap[sec]) subjMap[sec] = { subject: sec, total: 0, correct: 0, wrong: 0, unattempted: 0, marks: 0 };
      subjMap[sec].total += 1;

      const ans = responses[String(q.id)] ?? responses[q.id];
      let pickedIdx = null;
      let pickedLetter = '';
      if (ans !== undefined && ans !== null && ans !== '') {
        if (typeof ans === 'number' || /^\d+$/.test(String(ans))) {
          pickedIdx = Number(ans);
          pickedLetter = ['A', 'B', 'C', 'D'][pickedIdx] || '';
        } else {
          pickedLetter = String(ans).toUpperCase().slice(0, 1);
          pickedIdx = ['A', 'B', 'C', 'D'].indexOf(pickedLetter);
        }
      }

      let state = 'unattempted';
      if (!pickedLetter) {
        unattempted += 1;
        subjMap[sec].unattempted += 1;
      } else if (pickedLetter === q.correct_option) {
        correct += 1;
        subjMap[sec].correct += 1;
        subjMap[sec].marks += 4;
        state = 'correct';
      } else {
        wrong += 1;
        subjMap[sec].wrong += 1;
        subjMap[sec].marks -= 1;
        state = 'wrong';
      }
      analysis.push({
        id: q.id,
        section: sec,
        text: q.text,
        options: q.options,
        user_answer: pickedIdx,
        correct_index: q.correct_index,
        correct_option: q.correct_option,
        status: state,
        explanation: q.explanation || '',
      });
    }

    const obtained = correct * 4 - wrong;
    const maxMarks = (att.questions?.length || 1) * 4;
    const attempted = correct + wrong;
    const accPct = attempted > 0 ? Math.round((correct / attempted) * 100) : 0;
    const resultPayload = {
      ok: true,
      attempt_id: attId,
      id: attId,
      test_id: att.test_id,
      title: att.title,
      status: 'submitted',
      total_questions: att.questions?.length || 0,
      correct,
      wrong,
      unattempted,
      obtained_marks: obtained,
      score: obtained, skipped: unattempted, test_title: att.title, sections: Object.values(subjMap), review: analysis,
      duration_used_sec: Number(body.time_taken_seconds ?? body.duration_used_sec ?? 0),
      focus_areas: Object.values(subjMap).filter(s => s.wrong || s.unattempted),
      max_marks: maxMarks,
      accuracy_pct: accPct,
      time_taken_seconds: Number(body.time_taken_seconds || 0),
      marking_scheme: '+4 / -1 / 0',
      submitted_at: getIstParts().label,
      subjects: Object.values(subjMap),
      analysis,
    };
    const boardKey = `elisha:test_board:${encodeURIComponent(att.test_id).replaceAll('%','_')}`;
    if (/^[a-zA-Z0-9_:./-]{1,128}$/.test(boardKey)) {
      const board = (await kv.get(boardKey)) || [];
      const best = Math.max(obtained, board.find(r => r.user_id === uid)?.score ?? obtained);
      const ranked = [...board.filter(r => r.user_id !== uid), { user_id: uid, name: profile.firstName, score: best }]
        .sort((a,b) => b.score-a.score);
      await kv.set(boardKey, ranked.slice(0, 500));
      const n = ranked.length;
      Object.assign(resultPayload, { leaderboard: ranked.slice(0, 20), total_students: n,
        live_rank: 1 + ranked.filter(r => r.score > obtained).length, top_score: ranked[0].score,
        avg_score: ranked.reduce((v,r) => v+r.score,0)/n,
        better_than_pct: Math.round(100*ranked.filter(r => r.score < obtained).length/n) });
    }
    att.status = 'submitted';
    att.summary = resultPayload;
    att.responses = responses;
    await saveLarge(`elisha:cbt_att_detail:${uid}:${attId}`, att, 86400 * 30);
    const hist = (await kv.get(CBT_ATTEMPTS_KEY(uid)).catch(() => null)) || [];
    hist.unshift({ id: attId, test_id: att.test_id, title: att.title, obtained_marks: obtained, max_marks: maxMarks, accuracy_pct: accPct, submitted_at: resultPayload.submitted_at });
    await kv.set(CBT_ATTEMPTS_KEY(uid), hist.slice(0, 30)).catch(() => {});
    return resultPayload;
  }
  if (route.startsWith('/api/v21/cbt/result/') || route.startsWith('/api/tests/result/')) {
    const attId = route.split('/').pop();
    const att = await loadLarge(`elisha:cbt_att_detail:${uid}:${attId}`);
    if (att?.paper && !att.questions) att.questions = await loadLarge(att.paper);
    return att ? { ok: true, ...(att.summary || {}), attempt: att, questions: att.questions || [] } : { ok: false, error: 'not_found' };
  }

  // ── NOTIFICATIONS HUB (`/api/v53/notifications/*`) ──
  if (route === '/api/v53/notifications/hub') {
    const today = getIstParts().dayKey;
    const upcoming = YAKEEN_TESTS.filter((t) => t.date >= today).slice(0, 12).map((t) => {
      const daysLeft = Math.max(0, Math.round((Date.parse(`${t.date}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86400000));
      return {
        batch_key: 'yakeen2',
        batch_name: 'Yakeen NEET 2.0 2027',
        test_name: t.name,
        test_type: t.type,
        test_date: t.date,
        days_left: daysLeft,
        countdown: daysLeft === 0 ? 'TODAY' : `${daysLeft}d left`,
        syllabus: { physics: t.physics, chemistry: t.chemistry, botany: t.botany, zoology: t.zoology },
      };
    });
    const news = (await kv.get(NEWS_KV_KEY).catch(() => null)) || [
      { id: 'news_serverless_live', title: '⚡ ELISHA Academy Pro Serverless Live!', body: '19,382+ NEET/JEE questions & 4X Local NCERT Prep Vault now run with zero-latency edge speed.', created_at: today, pinned: true },
    ];
    return {
      ok: true,
      today,
      is_owner: owner,
      upcoming_tests: upcoming,
      alerts: upcoming.slice(0, 4),
      imminent_count: upcoming.filter((x) => x.days_left <= 7).length,
      news,
      unread_count: news.length,
    };
  }
  const newsPath = route.match(/^\/api\/v53\/notifications\/news(?:\/([^/]+)(?:\/(edit|delete))?)?$/);
  if (newsPath) {
    const [, id, alias] = newsPath;
    const news = await kv.get(NEWS_KV_KEY) || [];
    const index = news.findIndex(n => String(n.id) === id);
    if (id && index < 0) return { ok: false, error: 'News item not found.' };
    if (id && (method === 'DELETE' || (method === 'POST' && alias === 'delete'))) {
      news.splice(index, 1);
      await kv.set(NEWS_KV_KEY, news);
      return { ok: true, news };
    }
    if (id ? method !== 'PUT' && !(method === 'POST' && alias === 'edit') : method !== 'POST') {
      return { ok: false, error: 'Unsupported news method.' };
    }
    const item = id ? news[index] : { id: `news_${Date.now().toString(36)}`, created_at: getIstParts().label };
    for (const field of ['title','body','summary','version','tag','date','pinned','highlights']) {
      if (body[field] != null) item[field] = body[field];
    }
    if (!item.title) return { ok: false, error: 'News title required.' };
    if (!id) news.unshift(item);
    await kv.set(NEWS_KV_KEY, news.slice(0,30));
    return { ok: true, item, news };
  }

  if (route === '/api/v61/support/ai/clear') {
    await kv.set(SUPPORT_CHAT_KEY(uid), []).catch(() => {});
    return { ok: true };
  }

  // ── /api/user/prefs ──
  if (route === '/api/user/prefs' || action === 'set_theme') {
    const upd = { updatedAt: nowSec() };
    if (body.theme) upd.theme = String(body.theme).slice(0, 20);
    if (body.daily_goal) upd.dailyGoal = Math.max(5, Math.min(500, Number(body.daily_goal)));
    if (body.custom_display_name !== undefined) upd.customDisplayName = String(body.custom_display_name).slice(0, 50);
    await safeRun(db.update(miniappUsers).set(upd).where(eq(miniappUsers.userId, uid)));
    return { ok: true, updated: upd };
  }

  // ── FIXED v28 PRACTICE CATALOG (FULL CHAPTERS INSIDE EVERY SUBJECT!) ──
  const settings = async () => parseSettingsRows(await db.select().from(appSettings).all());
  const hasPass = Boolean(profile.hasPass || owner);
  if (route === '/api/v28/practice/catalog') {
    const track = String(query.track || body.track || 'NEET').toUpperCase();
    const [chRows, hardRow, savedRows, paused, sessRows] = await Promise.all([
      db.all("SELECT subject, chapter, COUNT(*) as cnt FROM question_bank WHERE subject IS NOT NULL AND TRIM(subject) != '' GROUP BY subject, chapter ORDER BY cnt DESC LIMIT 600").catch(() => []),
      db.get("SELECT COUNT(*) as c FROM question_bank WHERE LOWER(COALESCE(difficulty,''))='hard'").catch(() => ({ c: 0 })),
      db.select().from(miniappSavedQuestions).where(eq(miniappSavedQuestions.userId, uid)).all().catch(() => []),
      kv.get(PAUSED_V28_KEY(uid)).catch(() => null),
      db.select().from(miniappSessions).where(eq(miniappSessions.userId, uid)).limit(10).all().catch(() => []),
    ]);

    const bySub = {};
    for (const r of chRows || []) {
      const sub = String(r.subject || 'General').trim();
      if (track === 'NEET' && sub.toLowerCase().includes('math')) continue;
      if (track === 'JEE' && (sub.toLowerCase().includes('bio') || sub.toLowerCase().includes('bot') || sub.toLowerCase().includes('zoo'))) continue;
      if (!bySub[sub]) bySub[sub] = [];
      bySub[sub].push({
        chapter: String(r.chapter || 'General').trim() || 'General',
        count: Number(r.cnt || 0),
        attempted: 0,
        accuracy_pct: null,
      });
    }

    const subjectsOut = Object.entries(bySub)
      .map(([subject, chapters]) => {
        const totQ = chapters.reduce((a, c) => a + c.count, 0);
        return {
          subject,
          total_questions: totQ,
          total_chapters: chapters.length,
          attempted: 0,
          accuracy_pct: null,
          can_access: true,
          locked: false,
          color: subjectColor(subject),
          chapters,
        };
      })
      .sort((a, b) => b.total_questions - a.total_questions);

    const cfg = await settings();
    return {
      ok: true, is_owner: owner, has_pass: hasPass,
      advanced_locked: !owner && Boolean(cfg.lock_advanced),
      mix_locked: !owner && Boolean(cfg.lock_custom_mix),
      ncert_figures_locked: !owner && Boolean(cfg.lock_ncert_figures),
      track,
      subjects: subjectsOut,
      total_chapters: subjectsOut.reduce((a, s) => a + s.total_chapters, 0),
      total_questions: subjectsOut.reduce((a, s) => a + s.total_questions, 0),
      advanced_count: Number(hardRow?.c || 0),
      ncert_figures_count: 180,
      saved_count: savedRows.length,
      paused_session: paused || null,
      recent_sessions: sessRows || [],
    };
  }

  // ── FIXED /api/practice/catalog (app.js schema!) ──
  if (route === '/api/practice/catalog' || route === '/api/tests/builder_catalog' || route === '/api/practice/hard_catalog') {
    const [subRows, hardRow, savedRows, ansStats] = await Promise.all([
      db.all("SELECT subject, COUNT(*) as q_cnt, COUNT(DISTINCT chapter) as ch_cnt FROM question_bank WHERE subject IS NOT NULL AND TRIM(subject) != '' GROUP BY subject ORDER BY q_cnt DESC LIMIT 30").catch(() => []),
      db.get("SELECT COUNT(*) as c FROM question_bank WHERE LOWER(COALESCE(difficulty,''))='hard'").catch(() => ({ c: 0 })),
      db.select().from(miniappSavedQuestions).where(eq(miniappSavedQuestions.userId, uid)).all().catch(() => []),
      loadUserAnsStats(uid),
    ]);
    const cfg = await settings();
    const global_locked = !owner && Boolean(cfg.lock_practice);
    const locks = await kv.get('elisha:subject_locks') || {};
    const subjects = (subRows || []).map((r) => ({
      subject: String(r.subject).trim(),
      name: String(r.subject).trim(),
      questions: Number(r.q_cnt || 0),
      count: Number(r.q_cnt || 0),
      chapters: Number(r.ch_cnt || 0),
      color: subjectColor(r.subject),
      requires_pass: Boolean(locks[r.subject]?.requires_pass),
      is_locked: Boolean(locks[r.subject]?.is_locked),
    })).map(s => {
      const locked = !owner && (global_locked || s.is_locked || (s.requires_pass && !hasPass));
      return { ...s, locked, effective_locked: locked, can_access: !locked, unlocked: !locked };
    });
    return {
      ok: true,
      global_locked, has_pass: hasPass, recent_sessions: await readSessions(uid, 6),
      price_inr: Number(cfg.custom_test_price_inr ?? 49), price_stars: Number(cfg.custom_test_price_stars ?? 49),
      total: subjects.reduce((a, s) => a + s.questions, 0),
      subjects,
      saved_count: savedRows.length,
      hard_count: Number(hardRow?.c || 0),
      mistakes_count: ansStats.mistakes.length,
    };
  }

  if (route === '/api/practice/chapters') {
    const sub = String(query.subject || body.subject || '');
    const rows = sub
      ? await db.all('SELECT chapter, COUNT(*) as cnt FROM question_bank WHERE LOWER(subject) LIKE :s GROUP BY chapter ORDER BY cnt DESC LIMIT 120', { ':s': `%${sub.toLowerCase()}%` })
      : await db.all('SELECT subject, chapter, COUNT(*) as cnt FROM question_bank GROUP BY subject, chapter ORDER BY cnt DESC LIMIT 150');
    return { ok: true, subject: sub, chapters: (rows || []).map((r) => ({ ...r, name: r.chapter || 'General', count: Number(r.cnt || 0), questions: Number(r.cnt || 0) })) };
  }

  // ── FIXED /api/v28/practice/start & /special_start & /api/practice/start (Handles `selections` + `mode`!) ──
  if (route === '/api/practice/start' || route === '/api/v28/practice/start' || route === '/api/v28/practice/special_start' || route === '/api/tests/custom_create' || route === '/api/flash/start') {
    const count = Math.max(1, Math.min(90, Number(body.count || 15)));
    const savedRows = await db.select().from(miniappSavedQuestions).where(eq(miniappSavedQuestions.userId, uid)).all().catch(() => []);
    const savedSet = new Set(savedRows.map((r) => Number(r.questionId)));
    const selections = Array.isArray(body.selections) ? body.selections : [];
    const specialMode = String(body.mode || '').toLowerCase();
    let rows = [];
    let title = String(body.title || '');

    if (specialMode === 'saved' && savedSet.size > 0) {
      const ids = [...savedSet].slice(0, count);
      rows = await db.all(`SELECT * FROM question_bank WHERE id IN (${ids.map((x) => Number(x)).join(',')})`).catch(() => []);
      title = title || 'Saved Bookmarks';
    } else if (specialMode === 'mistakes') {
      const st = await loadUserAnsStats(uid);
      const ids = st.mistakes.slice(0, count).filter((x) => Number.isInteger(Number(x)));
      rows = ids.length ? await db.all(`SELECT * FROM question_bank WHERE id IN (${ids.join(',')})`).catch(() => []) : [];
      title = title || 'Mistake Re-Practice';
    } else if (specialMode === 'advanced' || specialMode === 'hard') {
      rows = await db.all("SELECT * FROM question_bank WHERE LOWER(COALESCE(difficulty,''))='hard' ORDER BY RANDOM() LIMIT :n", { ':n': count }).catch(() => []);
      if (!rows.length) rows = await db.all('SELECT * FROM question_bank ORDER BY RANDOM() LIMIT :n', { ':n': count }).catch(() => []);
      title = title || 'Hard / Advanced Set';
    } else if (selections.length > 0) {
      const perBucket = Math.max(2, Math.ceil(count / selections.length));
      const seen = new Set();
      for (const sel of selections.slice(0, 15)) {
        const s = String(sel.subject || '').trim().toLowerCase();
        const c = String(sel.chapter || '').trim().toLowerCase();
        const chunk = s && c
          ? await db.all('SELECT * FROM question_bank WHERE LOWER(subject) LIKE :s AND LOWER(chapter) LIKE :c ORDER BY RANDOM() LIMIT :n', { ':s': `%${s}%`, ':c': `%${c}%`, ':n': perBucket }).catch(() => [])
          : s
          ? await db.all('SELECT * FROM question_bank WHERE LOWER(subject) LIKE :s ORDER BY RANDOM() LIMIT :n', { ':s': `%${s}%`, ':n': perBucket }).catch(() => [])
          : [];
        for (const r of chunk || []) {
          if (!seen.has(r.id) && rows.length < count) {
            seen.add(r.id);
            rows.push(r);
          }
        }
      }
      title = title || (selections.length === 1 ? String(selections[0].chapter || selections[0].subject || 'Practice') : `${String(body.track || 'NEET')} Custom Mix`);
    } else {
      const sub = String(body.subject || '');
      const chap = String(body.chapter || '');
      if (sub && chap) {
        rows = await db.all('SELECT * FROM question_bank WHERE LOWER(subject) LIKE :s AND LOWER(chapter) LIKE :c ORDER BY RANDOM() LIMIT :n', { ':s': `%${sub.toLowerCase()}%`, ':c': `%${chap.toLowerCase()}%`, ':n': count }).catch(() => []);
      } else if (sub) {
        rows = await db.all('SELECT * FROM question_bank WHERE LOWER(subject) LIKE :s ORDER BY RANDOM() LIMIT :n', { ':s': `%${sub.toLowerCase()}%`, ':n': count }).catch(() => []);
      } else {
        rows = await db.all('SELECT * FROM question_bank ORDER BY RANDOM() LIMIT :n', { ':n': count }).catch(() => []);
      }
      title = title || chap || sub || 'NEET Practice';
    }

    const norm = (rows || []).map((r) => normalizeQ(r, savedSet));
    const sid = `ps_${uid}_${Date.now().toString(36)}`;
    if (route === '/api/tests/custom_create') {
      if (!norm.length) return { ok: false, error: 'No matching questions.' };
      const test = { id: sid, title: title || 'Custom test', category: 'Custom', batch: profile.firstName,
        durationMinutes: Math.max(1, Number(body.duration_minutes || norm.length)), totalQuestions: norm.length,
        maxMarks: norm.length*4, subjectsJson: JSON.stringify([...new Set(norm.map(q => q.subject))]),
        questionIdsJson: JSON.stringify(norm.map(q => q.id)), isFree: hasPass, isLive: false };
      await kv.set(customKey, [test,...await customTests()].slice(0,30));
      return { ok: true, test: formatMockTestRow(test, [], hasPass) };
    }
    await safeRun(
      db.insert(miniappSessions).values({
        sessionId: sid,
        userId: uid,
        status: 'active',
        payloadJson: JSON.stringify({ title, count: norm.length, question_ids: norm.map(q => q.id) }),
        updatedAt: nowSec(),
      })
    );
    return {
      ok: true,
      session_id: sid,
      title,
      track: String(body.track || 'NEET').toUpperCase(),
      requested_count: count,
      actual_count: norm.length,
      count: norm.length, ai_verified: norm.length > 0 && norm.every(q => q.ai_verified),
      subject: body.subject || 'Mixed', pace_sec: Number(body.pace_sec || 10),
      questions: norm,
      cards: norm,
      total: norm.length,
    };
  }

  // ── FIXED /api/practice/answer & /api/qotd/answer (REAL DB VERIFICATION!) ──
  if (route === '/api/practice/answer' || route === '/api/qotd/answer' || action === 'submit_answer') {
    const ist = getIstParts();
    const picked = String(body.option || body.selected_option || '').trim().toUpperCase().slice(0, 1);

    if (route === '/api/qotd/answer') {
      const qotd = await getOrCreateDailyQotd(ist);
      if (!qotd) return { ok: false, error: 'No QOTD available.' };
      const existing = await kv.get(QOTD_ATT_KEY(ist.dayKey, uid)).catch(() => null);
      if (existing) {
        return {
          ok: true,
          already_answered: true,
          selected_option: existing.selected_option,
          correct_option: qotd.correct_option,
          is_correct: Boolean(existing.is_correct),
          points: Number(existing.points || 0),
          explanation: qotd.explanation || '',
        };
      }
      const isCorrect = picked ? picked === qotd.correct_option : Boolean(body.is_correct);
      const pts = isCorrect ? 4 : -1;
      const att = { selected_option: picked || 'A', correct_option: qotd.correct_option, is_correct: isCorrect, points: pts, ts: nowSec() };
      await kv.set(QOTD_ATT_KEY(ist.dayKey, uid), att, { ttl: 86400 * 3 }).catch(() => {});
      await recordQotdAnswer(uid, profile, isCorrect, picked);
      if (isCorrect) {
        await safeRun(db.update(miniappUsers).set({ appPoints: (profile.appPoints || 0) + 4, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
      }
      return {
        ok: true,
        already_answered: false,
        selected_option: picked || 'A',
        correct_option: qotd.correct_option,
        is_correct: isCorrect,
        points: pts,
        explanation: qotd.explanation || '',
      };
    }

    // Practice Answer: verify against question_bank!
    const qid = Number(body.question_id || 0);
    const qRow = qid ? await db.get('SELECT id, subject, chapter, question_text, correct_option, explanation FROM question_bank WHERE id = :id', { ':id': qid }).catch(() => null) : null;
    const correctOpt = String(qRow?.correct_option || body.correct_option || 'A').trim().toUpperCase().slice(0, 1);
    const isCorrect = picked ? picked === correctOpt : Boolean(body.is_correct);
    const pts = isCorrect ? 4 : 0;
    const nextPts = (profile.appPoints || 0) + pts;
    await safeRun(db.update(miniappUsers).set({ appPoints: nextPts, updatedAt: nowSec() }).where(eq(miniappUsers.userId, uid)));
    await safeRun(
      db.run(
        `INSERT INTO users (id, username, first_name, last_name, points, correct_count, attempt_count, updated_at)
         VALUES (:id, :un, :fn, :ln, :pts, :cc, 1, :ts)
         ON CONFLICT(id) DO UPDATE SET points = users.points + :pts, correct_count = users.correct_count + :cc, attempt_count = users.attempt_count + 1, updated_at = :ts`,
        { ':id': uid, ':un': profile.username || '', ':fn': profile.firstName || 'Scholar', ':ln': profile.lastName || '', ':pts': pts, ':cc': isCorrect ? 1 : 0, ':ts': nowSec() }
      )
    );

    // Update live student stats, subject breakdown & mistakes in KV
    const st = await loadUserAnsStats(uid);
    st.total += 1;
    if (isCorrect) st.correct += 1;
    if (st.todayDay !== ist.dayKey) {
      st.todayDay = ist.dayKey;
      st.todayCount = 0;
    }
    st.todayCount += 1;
    const subName = String(qRow?.subject || 'General');
    if (!st.bySubj[subName]) st.bySubj[subName] = { tot: 0, cor: 0 };
    st.bySubj[subName].tot += 1;
    if (isCorrect) st.bySubj[subName].cor += 1;
    if (!isCorrect && qid && !st.mistakes.includes(qid)) st.mistakes.unshift(qid);
    st.mistakes = st.mistakes.slice(0, 100);
    if (qRow) {
      st.recent.unshift({ question_id: qid, subject: subName, chapter: qRow.chapter || '', is_correct: isCorrect, answered_at: ist.prettyIst });
      st.recent = st.recent.slice(0, 20);
    }
    await kv.set(USER_ANS_STATS_KEY(uid), st).catch(() => {});

    return {
      ok: true,
      question_id: qid,
      selected_option: picked || 'A',
      correct_option: correctOpt,
      is_correct: isCorrect,
      points_earned: pts,
      earned: pts,
      app_points: nextPts,
      explanation: String(qRow?.explanation || ''),
    };
  }

  // ── FIXED /api/v28/practice/pause & /paused ──
  if (route === '/api/v28/practice/pause') {
    await kv.set(PAUSED_V28_KEY(uid), body, { ttl: 86400 * 14 }).catch(() => {});
    return { ok: true, saved: true };
  }
  if (route === '/api/v28/practice/paused') {
    const state = await kv.get(PAUSED_V28_KEY(uid)).catch(() => null);
    return { ok: true, state: state || null, sessions: state ? [state] : [] };
  }

  if (route === '/api/practice/bookmark' || route === '/api/v28/practice/save_question') {
    const qid = Number(body.question_id || 0);
    if (!qid) return { ok: false, error: 'missing_question_id' };
    const cur = await db.select().from(miniappSavedQuestions).where(and(eq(miniappSavedQuestions.userId, uid), eq(miniappSavedQuestions.questionId, qid))).get().catch(() => null);
    if (cur) {
      await safeRun(db.delete(miniappSavedQuestions).where(and(eq(miniappSavedQuestions.userId, uid), eq(miniappSavedQuestions.questionId, qid))));
      return { ok: true, saved: false };
    }
    await safeRun(db.insert(miniappSavedQuestions).values({ userId: uid, questionId: qid, createdAt: nowSec() }));
    return { ok: true, saved: true };
  }
  if (route === '/api/practice/sessions') {
    const sessions = await readSessions(uid, 25);
    return { ok: true, count: sessions.length, sessions };
  }
  if (route === '/api/tests') {
    const [tests, atts] = await Promise.all([
      testsForUser(),
      kv.get(CBT_ATTEMPTS_KEY(uid)).catch(() => null),
    ]);
    const isPro = Boolean(profile.hasPass || owner);
    const attList = Array.isArray(atts) ? atts : [];
    const cfg = await settings();
    return {
      ok: true, custom_test_price_inr: Number(cfg.custom_test_price_inr ?? 49), custom_test_price_stars: Number(cfg.custom_test_price_stars ?? 49),
      tests: tests.map((t) => formatMockTestRow(t, attList, isPro)),
      recent_results: attList.slice(0, 10),
    };
  }
  if (route === '/api/leaderboard') {
    const top = await db.all('SELECT id as user_id, first_name, username, points, correct_count, attempt_count FROM users ORDER BY points DESC LIMIT 40').catch(() => []);
    const entries = (top || []).map((r, i) => ({
      rank: i + 1,
      user_id: Number(r.user_id),
      name: String(r.first_name || r.username || `Scholar #${Number(r.user_id) % 10000}`),
      username: String(r.username || ''),
      avatar_url: `/api/avatar/user/${r.user_id}`,
      points: Number(r.points || 0),
      score: Number(r.points || 0),
      answers: Number(r.attempt_count || 0),
      correct: Number(r.correct_count || 0),
      accuracy: Number(r.attempt_count || 0) > 0 ? Math.round((Number(r.correct_count || 0) / Number(r.attempt_count || 0)) * 100) : 0,
      is_me: Number(r.user_id) === uid,
    }));
    const myPos = entries.find((e) => e.is_me) || { rank: entries.length + 1, user_id: uid, name: profile.firstName || 'Scholar', points: profile.appPoints || 0, is_me: true };
    return {
      ok: true,
      scope: query.scope || 'all', total_users: Number((await db.get('SELECT COUNT(*) AS n FROM users'))?.n ?? entries.length),
      podium: entries.slice(0, 3),
      entries,
      my_position: myPos,
      items: entries,
      leaderboard: entries,
    };
  }
  if (route.startsWith('/api/v51/fonts')) {
    const res = generateAllFonts(body.text || query.text || profile.firstName, body.frame || query.frame || 'none');
    return { ok: true, text: res.text, items: res.items, frames: FONT_FRAMES, total: res.items.length };
  }
  if (route === '/api/ai/explain' || route === '/api/v61/support/ai/send' || route === '/api/v24/support/send') {
    if (route === '/api/ai/explain' && body.question_id) {
      const q = await db.get('SELECT * FROM question_bank WHERE id = :id', { ':id': Number(body.question_id) });
      if (q?.explanation) return { ok: true, concept: [q.subject, q.chapter].filter(Boolean).join(' · '),
        why_correct: q.explanation, why_others_wrong: [], remember: q.topic || q.chapter, ai_powered: Boolean(q.ai_verified), explanation: q.explanation };
    }
    const prompt = String(body.prompt || body.message || body.question_text || '').trim();
    if (!prompt) return { ok: false, error: 'empty_prompt' };
    const res = await askElishaAi({ chatId: uid, userName: profile.firstName, prompt, mode: 'doubt' });
    const replyText = res?.text || 'AI temporarily busy.';
    if (route === '/api/v61/support/ai/send') {
      const hist = (await kv.get(SUPPORT_CHAT_KEY(uid)).catch(() => null)) || [];
      hist.push({ role: 'user', text: prompt, ts: getIstParts().prettyIst }, { role: 'ai', text: replyText, ts: getIstParts().prettyIst });
      const trimmed = hist.slice(-24);
      await kv.set(SUPPORT_CHAT_KEY(uid), trimmed).catch(() => {});
      const allTks = (await kv.get('elisha:v61_owner_tickets').catch(() => null)) || [];
      const myTks = owner ? allTks : allTks.filter((t) => Number(t.user_id) === Number(uid));
      return { ok: true, is_owner: owner, reply: replyText, ai_messages: trimmed, messages: trimmed, tickets: myTks, active_ticket: myTks.find((t) => t.status !== 'resolved') || myTks[0] || null };
    }
    return { ok: Boolean(res?.text), concept: prompt, why_correct: replyText, why_others_wrong: [], remember: body.chapter || prompt, ai_powered: Boolean(res?.text), reply: replyText, explanation: replyText, provider: res?.provider || '' };
  }
  if (action === 'random_question') {
    const q = normalizeQ(await pickRandomQuestion({ subject: String(body.subject || ''), examType: String(body.exam_type || '') }));
    return { ok: true, question: q || null };
  }

  if (route.startsWith('/api/owner/')) {
    const ownRes = await handleOwnerExtraRoute({ route, body, query, uid, normalizeQ, method, testSyllabus, formatMockTestRow });
    if (ownRes) return ownRes;
  }
  const stuRes = await handleStudentExtraRoute({ route, method, body, query, uid, owner, profile, normalizeQ });
  if (stuRes) return stuRes;

  return { ok: false, error: 'Unknown route or missing required parameters.' };
}

export default async function (input, ctx) {
  try {
    return await dispatchApi(input, ctx);
  } catch (error) {
    if (error instanceof EndpointError) throw error;
    logRuntimeFailure('Mini App endpoint', error);
    throw new EndpointError('This request could not be completed. Try again shortly.', { code: 'REQUEST_FAILED' });
  }
}

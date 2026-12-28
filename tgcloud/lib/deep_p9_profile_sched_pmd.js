import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, desc } from 'sdk/db';
import { groups, users, quizScores, allDayQuizConfigs, chupLocks } from '../schema.js';
import {
  escapeHtml,
  getIstParts,
  isOwner,
  nowSec,
  safeKvDel,
  safeRun,
  safeSlice,
} from './config.js';
import { getTrackedGroupMembers } from './phase6_studios.js';
import { savePersonalMute } from './phase8_studios.js';

const PROF_THEME_KEY = (uid) => `elisha:prof_theme_v9:${uid}`;
const DMP_CFG_KEY = 'elisha:dmpromo_v9_cfg';
const PMD_STATE_KEY = (uid) => `elisha:pmd_dm_state:${uid}`;
const DP9_WIZ_KEY = (uid) => `elisha:dp9_wiz:${uid}`;

export const TEN_PROFILE_THEMES = [
  { id: 0, name: 'Silk Matte Dark', tier: 'Signature', icon: '🖤', border: '━━━━━━━━━━━━━━', desc: 'Clean obsidian matte luxury' },
  { id: 1, name: 'Royal Gold Crown', tier: 'Elite', icon: '👑', border: '══════════════', desc: 'Regal gold topper frame' },
  { id: 2, name: 'Cyber Neon Blue', tier: 'Pro', icon: '⚡', border: '◈━━━━━━━━━━━━◈', desc: 'Electric cyan NEET pulse' },
  { id: 3, name: 'Emerald Scholar', tier: 'Bio Pro', icon: '🌿', border: '🌿━━━━━━━━━━🌿', desc: 'Botany & medical green glow' },
  { id: 4, name: 'Rose Quartz Aura', tier: 'Aesthetic', icon: '🩷', border: '✧━━━━━━━━━━━━✧', desc: 'Warm pastel rose velvet' },
  { id: 5, name: 'Midnight AMOLED', tier: 'Ultra', icon: '🌌', border: '▪━━━━━━━━━━━━▪', desc: 'Pure midnight OLED contrast' },
  { id: 6, name: 'Crimson Phoenix', tier: 'Ranker', icon: '🔥', border: '🔥━━━━━━━━━━🔥', desc: 'High-intensity ranker fire' },
  { id: 7, name: 'Paper Minimalist', tier: 'Classic', icon: '📄', border: '──────────────', desc: 'Crisp NCERT textbook look' },
  { id: 8, name: 'Solar Amber Gold', tier: 'Topper', icon: '☀️', border: '✦━━━━━━━━━━━━✦', desc: 'Morning sunrise focus vibe' },
  { id: 9, name: 'Diamond Frost', tier: 'Platinum', icon: '💎', border: '❖━━━━━━━━━━━━❖', desc: 'Icy platinum precision frame' },
];

const DM_PROMO_TEXT =
  '꒰ა ✨ <b>𝑯𝒆𝒍𝒍𝒐, 𝒍𝒊𝒕𝒕𝒍𝒆 𝒔𝒕𝒂𝒓!</b> ໒꒱\n' +
  '૮₍ ˶ᵔ ᵕ ᵔ˶ ₎ა 🩷\n\n' +
  "<i>Psst… I've got a little invitation just for you!</i> 🌷🧸\n\n" +
  'Welcome to your gateway to\n' +
  '✨ <b>𝑺𝒄𝒉𝒐𝒍𝒂𝒓’𝒔 𝑲𝒊𝒏𝒈𝒅𝒐𝒎</b> ✨\n\n' +
  '<blockquote>' +
  '✨ A lovely community for NEET × JEE aspirants\n' +
  '📚 Study discussions &amp; resources\n' +
  '📝 Group quizzes &amp; MCQ practice\n' +
  '🏆 Leaderboards &amp; friendly competition\n' +
  '🌙 Motivation, growth &amp; study buddies' +
  '</blockquote>\n\n' +
  "Whether you're dreaming of a white coat 🩺 or an engineering future ⚡, there's a place for you here!\n\n" +
  '୨ৎ ♡ <b>Tap the button below and meet your new study family!</b> 🧸💌';

export async function clearDeepP9Wizards(uid) {
  await safeKvDel(DP9_WIZ_KEY(uid));
}

// ==============================================================================
// 1. 10-THEME PROFILE CARD STUDIO (`prof:`, `card_design:`, `/profile`)
// ==============================================================================
export async function renderThemedProfileCard(uid, firstName = 'Scholar', activeTab = 'overview') {
  const [u, themeIdxRaw, stRec] = await Promise.all([
    db.select().from(users).where(eq(users.id, Number(uid))).get().catch(() => null),
    kv.get(PROF_THEME_KEY(uid)).catch(() => null),
    kv.get(`elisha:st_user:${uid}`).catch(() => null),
  ]);
  const themeIdx = Math.max(0, Math.min(9, Number(themeIdxRaw || 0)));
  const th = TEN_PROFILE_THEMES[themeIdx] || TEN_PROFILE_THEMES[0];
  const name = escapeHtml(safeSlice(firstName || u?.firstName || 'Scholar', 30));
  const pts = Number(u?.points || 0) + Number(u?.bonusPoints || 0);
  const att = Number(u?.attemptCount || 0);
  const cor = Number(u?.correctCount || 0);
  const wrg = Math.max(0, att - cor);
  const acc = att > 0 ? Math.round((cor / att) * 100) : 0;
  const rankBadge = pts >= 500 ? '👑 Grandmaster' : pts >= 200 ? '🏆 Topper' : pts >= 60 ? '⚡ Rising Star' : '🌱 Scholar';

  let body = '';
  if (activeTab === 'activity') {
    body =
      '📊 <b>QUIZ ACTIVITY &amp; ACCURACY</b>\n' +
      `• ✅ Correct: <code>${cor}</code>  ·  ❌ Wrong: <code>${wrg}</code>\n` +
      `• 🎯 Total Attempted: <code>${att}</code>  ·  Accuracy: <b>${acc}%</b>\n` +
      `• 🔥 Study Streak: <code>${stRec?.streak || 0} day(s)</code>  ·  ⏱️ Logged: <code>${stRec?.totalHours || 0}h</code>`;
  } else if (activeTab === 'subjects') {
    const today = stRec?.days?.[getIstParts().dayKey] || {};
    body =
      '📚 <b>SUBJECT FOCUS (TODAY)</b>\n' +
      `• ⚛️ Physics: <code>${today.Physics || 0}h</code>\n` +
      `• 🧪 Chemistry: <code>${today.Chemistry || 0}h</code>\n` +
      `• 🧬 Biology: <code>${today.Biology || 0}h</code>\n` +
      `• 📐 Maths: <code>${today.Maths || 0}h</code>\n` +
      `• 🎓 Batch: <code>${escapeHtml(stRec?.batch || 'NEET 2027')}</code>`;
  } else {
    body =
      `👤 <b>${name}</b>  ·  <code>${uid}</code>\n` +
      `🏅 <b>Rank Tier:</b> ${rankBadge}${u?.customRole ? ` · 🏷️ ${escapeHtml(u.customRole)}` : ''}\n` +
      `🏆 <b>Total Score:</b> <code>${pts}</code> pts (Bonus: <code>${u?.bonusPoints || 0}</code>)\n` +
      `🎯 <b>Accuracy:</b> <b>${acc}%</b> (<code>${cor}/${att}</code>)  ·  🔥 <b>Streak:</b> <code>${stRec?.streak || 0}d</code>`;
  }

  const text =
    `${th.icon} <b>ELISHA SCHOLAR PROFILE · ${escapeHtml(th.name.toUpperCase())}</b>\n` +
    `${th.border}\n` +
    `<blockquote>${body}</blockquote>\n` +
    `<i>🎨 Theme #${themeIdx + 1}/10 (${escapeHtml(th.tier)})</i>`;

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: activeTab === 'overview' ? '● Overview' : 'Overview', callback_data: `prof:overview:${uid}` },
          { text: activeTab === 'activity' ? '● Activity' : 'Activity', callback_data: `prof:activity:${uid}` },
          { text: activeTab === 'subjects' ? '● Subjects' : 'Subjects', callback_data: `prof:subjects:${uid}` },
        ],
        [{ text: `🎨 Customize Theme (${th.name})`, callback_data: `card_design:open:${themeIdx}:${uid}` }],
      ],
    },
  };
}

async function renderCardThemePicker(uid, idx = 0) {
  const safeIdx = ((Number(idx || 0) % TEN_PROFILE_THEMES.length) + TEN_PROFILE_THEMES.length) % TEN_PROFILE_THEMES.length;
  const equipped = Number((await kv.get(PROF_THEME_KEY(uid)).catch(() => null)) || 0);
  const th = TEN_PROFILE_THEMES[safeIdx];
  const isEq = equipped === safeIdx;

  return {
    text:
      `${th.icon} <b>PROFILE CARD THEME STUDIO (#${safeIdx + 1}/10)</b>\n` +
      `${th.border}\n` +
      `🎨 <b>Theme:</b> <b>${escapeHtml(th.name)}</b> (<code>${escapeHtml(th.tier)}</code>)\n` +
      `✨ <b>Style:</b> <i>${escapeHtml(th.desc)}</i>\n` +
      `📌 <b>Status:</b> ${isEq ? '✅ Currently Equipped' : '⚪ Previewing'}`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '◀ Prev', callback_data: `card_design:prev:${(safeIdx + 9) % 10}:${uid}` },
          { text: `${safeIdx + 1} / 10`, callback_data: `card_design:noop:${safeIdx}:${uid}` },
          { text: 'Next ▶', callback_data: `card_design:next:${(safeIdx + 1) % 10}:${uid}` },
        ],
        [{ text: isEq ? '✅ Equipped' : '✨ Equip This Theme', callback_data: `card_design:equip:${safeIdx}:${uid}` }],
        [{ text: '⬅️ Back to Profile', callback_data: `prof:overview:${uid}` }],
      ],
    },
  };
}

// ==============================================================================
// 2. GROUP ALL-TIME STATS (`stats_all_time_group:`)
// ==============================================================================
export async function renderGroupAllTimeStats(gid) {
  const [g, rows] = await Promise.all([
    db.select().from(groups).where(eq(groups.id, gid)).get().catch(() => null),
    db.select().from(quizScores).where(eq(quizScores.chatId, gid)).orderBy(desc(quizScores.points)).limit(25).all().catch(() => []),
  ]);
  const byUser = new Map();
  for (const r of rows) {
    const k = Number(r.userId);
    const cur = byUser.get(k) || { name: r.firstName || `User ${k}`, pts: 0, cor: 0, att: 0 };
    cur.pts += Number(r.points || 0);
    cur.cor += Number(r.correct || 0);
    cur.att += Number(r.attempts || 0);
    byUser.set(k, cur);
  }
  const top = [...byUser.values()].sort((a, b) => b.pts - a.pts).slice(0, 10);
  const medals = ['🥇', '🥈', '🥉'];
  const lines = [
    `🏆 <b>ALL-TIME GROUP STATS — ${escapeHtml(safeSlice(g?.title || String(gid), 30))}</b>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  if (!top.length) {
    lines.push('<i>No quiz scores recorded for this group yet. Run /quiz or /alldayquiz!</i>');
  } else {
    top.forEach((u, i) => {
      const acc = u.att ? Math.round((u.cor / u.att) * 100) : 0;
      lines.push(`${medals[i] || `#${i + 1}`} <b>${escapeHtml(safeSlice(u.name, 22))}</b> — <code>${u.pts}</code> pts (${acc}%)`);
    });
  }
  return {
    text: lines.join('\n'),
    reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] },
  };
}

// ==============================================================================
// 3. DM PROMO STUDIO (`/dmpromo`, `dmp:*`)
// ==============================================================================
export async function renderDmPromoStudio(flash = '') {
  const cfg = (await kv.get(DMP_CFG_KEY).catch(() => null)) || { mode: 'first', taps: 0 };
  const mode = String(cfg.mode || 'first');
  return {
    text:
      '🩷 <b>DM PROMO CARD STUDIO (/dmpromo)</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Trigger Mode:</b> <code>${mode.toUpperCase()}</code>\n` +
      `• <b>Total Invite Taps:</b> <code>${Number(cfg.taps || 0)}</code>\n` +
      (flash ? `\n${flash}\n` : '') +
      '\n<i>Controls the Scholar\'s Kingdom welcome invitation card sent in private DM:</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: `${mode === 'first' ? '✅ ' : ''}First Start`, callback_data: 'dmp:mode:first' },
          { text: `${mode === 'every' ? '✅ ' : ''}Every Start`, callback_data: 'dmp:mode:every' },
          { text: `${mode === 'off' ? '✅ ' : ''}OFF`, callback_data: 'dmp:mode:off' },
        ],
        [
          { text: '👁️ Preview Promo Card', callback_data: 'dmp:preview' },
          { text: '⚡ Easy Buttons', callback_data: 'ebtn:open:dm_promo_card:0' },
        ],
        [{ text: '🏠 Main Menu', callback_data: 'mpro:home' }],
      ],
    },
  };
}

// ==============================================================================
// 4. PERSONAL MUTE DM PAGINATED PICKER (`pmd_group:`, `pmd_page:`, `pmd_user:`, `pmd_duration:`, `pmd_search`, `pmd_cancel`)
// ==============================================================================
export async function renderPmdGroupPicker() {
  const grpRows = await db.select().from(groups).all().catch(() => []);
  const kb = grpRows.slice(0, 14).map((g) => [
    { text: `🔇 ${safeSlice(g.title || String(g.id), 32)}`, callback_data: `pmd_group:${g.id}` },
  ]);
  kb.push([{ text: '❌ Cancel', callback_data: 'pmd_cancel' }]);
  return {
    text: '🔇 <b>PERSONAL MUTE (DM CONTROL)</b>\n━━━━━━━━━━━━━━━━━━\nSelect the group where you want to mute a member:',
    reply_markup: { inline_keyboard: kb },
  };
}

async function renderPmdMemberPicker(uid, gid, page = 0, query = '') {
  const all = await getTrackedGroupMembers(gid);
  const qLow = String(query || '').trim().toLowerCase();
  const filtered = qLow
    ? all.filter((m) => String(m.name || '').toLowerCase().includes(qLow) || String(m.username || '').toLowerCase().includes(qLow) || String(m.id).includes(qLow))
    : all;

  const per = 8;
  const totalPages = Math.max(1, Math.ceil(filtered.length / per));
  const pg = Math.max(0, Math.min(totalPages - 1, Number(page || 0)));
  const slice = filtered.slice(pg * per, (pg + 1) * per);

  const kb = slice.map((m) => [
    { text: `👤 ${safeSlice(m.name || String(m.id), 22)}${m.username ? ` (@${safeSlice(m.username, 12)})` : ''}`, callback_data: `pmd_user:${m.id}` },
  ]);
  const nav = [];
  if (pg > 0) nav.push({ text: '⬅️ Prev', callback_data: `pmd_page:${pg - 1}` });
  if (pg + 1 < totalPages) nav.push({ text: 'Next ➡️', callback_data: `pmd_page:${pg + 1}` });
  if (nav.length) kb.push(nav);
  kb.push([
    { text: '🔍 Search Member', callback_data: 'pmd_search' },
    { text: '❌ Cancel', callback_data: 'pmd_cancel' },
  ]);

  return {
    text:
      `🔇 <b>SELECT MEMBER TO MUTE</b> (Group <code>${gid}</code>)\n` +
      `Page <code>${pg + 1}/${totalPages}</code> · Tracked: <code>${filtered.length}</code>` +
      (qLow ? ` · Filter: <code>${escapeHtml(qLow)}</code>` : ''),
    reply_markup: { inline_keyboard: kb },
  };
}

function renderPmdDurationPicker(gid, targetId, targetName = 'Member') {
  return {
    text:
      '⏱️ <b>SELECT MUTE DURATION</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Group:</b> <code>${gid}</code>\n` +
      `• <b>Member:</b> <b>${escapeHtml(safeSlice(targetName, 30))}</b> (<code>${targetId}</code>)`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '⏱️ 10 Minutes', callback_data: 'pmd_duration:600' },
          { text: '⏱️ 30 Minutes', callback_data: 'pmd_duration:1800' },
        ],
        [
          { text: '🕐 1 Hour', callback_data: 'pmd_duration:3600' },
          { text: '🕕 6 Hours', callback_data: 'pmd_duration:21600' },
        ],
        [
          { text: '📅 24 Hours', callback_data: 'pmd_duration:86400' },
          { text: '♾️ Permanent', callback_data: 'pmd_duration:0' },
        ],
        [{ text: '❌ Cancel', callback_data: 'pmd_cancel' }],
      ],
    },
  };
}

// ==============================================================================
// 5. CONSUME DEEP PHASE 9 DM WIZARDS (PMD Member Search & Schedule Rename)
// ==============================================================================
export async function tryConsumeDeepP9Wizard(msg) {
  if (!msg || msg.chat?.type !== 'private' || !msg.from?.id) return false;
  const uid = msg.from.id;
  if (!(await isOwner(uid))) return false;
  const wiz = await kv.get(DP9_WIZ_KEY(uid)).catch(() => null);
  if (!wiz || !wiz.kind) return false;
  const raw = (msg.text || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  await clearDeepP9Wizards(uid);

  if (wiz.kind === 'pmd_search') {
    const st = await kv.get(PMD_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid) return true;
    st.query = raw.slice(0, 40);
    await kv.set(PMD_STATE_KEY(uid), st, { ttl: 900 }).catch(() => {});
    const v = await renderPmdMemberPicker(uid, st.gid, 0, st.query);
    await api.sendMessage({ chat_id: msg.chat.id, text: v.text, parse_mode: 'HTML', reply_markup: v.reply_markup }).catch(() => {});
    return true;
  }

  if (wiz.kind === 'sched_rename' && wiz.runId) {
    await safeRun(db.update(allDayQuizConfigs).set({ title: safeSlice(raw, 48) }).where(eq(allDayQuizConfigs.chatId, Number(wiz.runId))));
    await api.sendMessage({ chat_id: msg.chat.id, text: `✅ Renamed scheduled quiz label to <b>${escapeHtml(raw)}</b>!`, parse_mode: 'HTML' }).catch(() => {});
    return true;
  }
  return false;
}

// ==============================================================================
// 6. DEEP PHASE 9 MASTER CALLBACK ROUTER
// ==============================================================================
const DP9_EXACT = new Set(['pmd_cancel', 'pmd_search']);
const DP9_PREFIXES = [
  'prof:', 'card_design:', 'stats_all_time_group:',
  'schedule_cancel:', 'schedule_ping:', 'schedule_rename:',
  'dmp:', 'pmd_group:', 'pmd_page:', 'pmd_user:', 'pmd_duration:',
];

export async function handleDeepP9Callback(cq) {
  const data = String(cq.data || '');
  if (!DP9_EXACT.has(data) && !DP9_PREFIXES.some((p) => data.startsWith(p))) return false;

  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
      disable_web_page_preview: true,
    }).catch(() => {});
  };

  // A. 10-Theme Profile Card (`prof:`, `card_design:`) — Public for own card!
  if (data.startsWith('prof:')) {
    const parts = data.split(':');
    const tab = parts[1] || 'overview';
    const cardOwner = Number(parts[2] || uid);
    if (cardOwner && cardOwner !== uid && !owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'This belongs to another user — send /profile to view your own!', show_alert: true }).catch(() => {});
      return true;
    }
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderThemedProfileCard(cardOwner, cq.from?.first_name || 'Scholar', tab));
    return true;
  }
  if (data.startsWith('card_design:')) {
    const parts = data.split(':');
    const act = parts[1] || 'open';
    const idx = Number(parts[2] || 0);
    const cardOwner = Number(parts[3] || uid);
    if (cardOwner && cardOwner !== uid && !owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Send /profile to customize your own theme!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'noop') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `10 Unique Themes • #${idx + 1}` }).catch(() => {});
      return true;
    }
    if (act === 'equip') {
      await kv.set(PROF_THEME_KEY(cardOwner), idx % 10).catch(() => {});
      const th = TEN_PROFILE_THEMES[idx % 10];
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `✅ Equipped "${th.name}"!` }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    }
    await edit(await renderCardThemePicker(cardOwner, idx));
    return true;
  }

  // B. Group All-Time Stats (`stats_all_time_group:`)
  if (data.startsWith('stats_all_time_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderGroupAllTimeStats(gid));
    return true;
  }

  // Remaining actions are strictly Owner-only!
  if (!owner) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
    return true;
  }

  // C. Schedule Manager (`schedule_cancel:`, `schedule_ping:`, `schedule_rename:`)
  if (data.startsWith('schedule_cancel:') || data.startsWith('schedule_ping:') || data.startsWith('schedule_rename:')) {
    const [prefix, idStr] = data.split(':');
    const runId = Number(idStr || 0);
    if (prefix === 'schedule_cancel') {
      await safeRun(db.update(allDayQuizConfigs).set({ active: false }).where(eq(allDayQuizConfigs.chatId, runId)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '⏹️ Scheduled quiz cancelled!', show_alert: true }).catch(() => {});
      await edit({ text: `⏹️ <b>Scheduled Quiz Cancelled</b> for <code>${runId}</code>.`, reply_markup: { inline_keyboard: [[{ text: '⬅️ Schedules', callback_data: 'schedule_list' }]] } });
    } else if (prefix === 'schedule_ping') {
      await api.sendMessage({ chat_id: runId, text: '🔔 <b>Quiz Reminder!</b> A scheduled NEET/JEE quiz is coming up soon — get ready! ⚡', parse_mode: 'HTML' }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔔 Reminder ping sent to group!', show_alert: true }).catch(() => {});
    } else {
      await kv.set(DP9_WIZ_KEY(uid), { kind: 'sched_rename', runId, ts: nowSec() }, { ttl: 300 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await api.sendMessage({ chat_id: cq.message.chat.id, text: `✏️ Send new label/subject for scheduled quiz <code>${runId}</code> (/cancel to abort):`, parse_mode: 'HTML' }).catch(() => {});
    }
    return true;
  }

  // D. DM Promo Studio (`dmp:*`)
  if (data.startsWith('dmp:')) {
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'mode' && ['first', 'every', 'off'].includes(parts[2])) {
      const cfg = (await kv.get(DMP_CFG_KEY).catch(() => null)) || { mode: 'first', taps: 0 };
      cfg.mode = parts[2];
      await kv.set(DMP_CFG_KEY, cfg).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `DM Promo Mode → ${cfg.mode.toUpperCase()}` }).catch(() => {});
      await edit(await renderDmPromoStudio());
    } else if (act === 'preview') {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Sending DM Promo preview 🩷' }).catch(() => {});
      await api.sendMessage({
        chat_id: cq.message.chat.id,
        text: DM_PROMO_TEXT,
        parse_mode: 'HTML',
        reply_markup: { inline_keyboard: [[{ text: '✨ Join Scholar’s Kingdom ✨', url: 'https://t.me/+EC2B1tRO7Qo3NTY1' }]] },
      }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderDmPromoStudio());
    }
    return true;
  }

  // E. Personal Mute DM Paginated Picker (`pmd_*`)
  if (data === 'pmd_cancel') {
    await safeKvDel(PMD_STATE_KEY(uid));
    await clearDeepP9Wizards(uid);
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
    await edit({ text: '✅ Personal Mute DM cancelled.', reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] } });
    return true;
  }
  if (data === 'pmd_search') {
    await kv.set(DP9_WIZ_KEY(uid), { kind: 'pmd_search', ts: nowSec() }, { ttl: 300 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await api.sendMessage({ chat_id: cq.message.chat.id, text: '🔍 Send member name, <code>@username</code>, or ID to filter (/cancel to abort):', parse_mode: 'HTML' }).catch(() => {});
    return true;
  }
  if (data.startsWith('pmd_group:')) {
    const gid = Number(data.split(':')[1] || 0);
    await kv.set(PMD_STATE_KEY(uid), { gid, query: '', targetId: 0, targetName: '' }, { ttl: 900 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderPmdMemberPicker(uid, gid, 0, ''));
    return true;
  }
  if (data.startsWith('pmd_page:')) {
    const pg = Number(data.split(':')[1] || 0);
    const st = await kv.get(PMD_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid) return true;
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(await renderPmdMemberPicker(uid, st.gid, pg, st.query || ''));
    return true;
  }
  if (data.startsWith('pmd_user:')) {
    const tid = Number(data.split(':')[1] || 0);
    const st = await kv.get(PMD_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid || !tid) return true;
    const all = await getTrackedGroupMembers(st.gid);
    const hit = all.find((m) => Number(m.id) === tid);
    st.targetId = tid;
    st.targetName = hit?.name || `User ${tid}`;
    await kv.set(PMD_STATE_KEY(uid), st, { ttl: 900 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    await edit(renderPmdDurationPicker(st.gid, tid, st.targetName));
    return true;
  }
  if (data.startsWith('pmd_duration:')) {
    const sec = Number(data.split(':')[1] || 0);
    const st = await kv.get(PMD_STATE_KEY(uid)).catch(() => null);
    if (!st?.gid || !st?.targetId) return true;
    const until = sec > 0 ? nowSec() + sec : 0;
    await api.restrictChatMember({
      chat_id: st.gid,
      user_id: st.targetId,
      ...(until ? { until_date: until } : {}),
      permissions: { can_send_messages: false },
    }).catch(() => {});
    await safeRun(
      db.insert(chupLocks)
        .values({ chatId: st.gid, userId: st.targetId, lockedBy: uid, untilTs: until, lockedAt: new Date().toISOString() })
        .onConflictDoUpdate({ target: [chupLocks.chatId, chupLocks.userId], set: { lockedBy: uid, untilTs: until } })
    );
    await savePersonalMute(st.gid, st.targetId, { name: st.targetName, durationSec: sec, mutedByOwner: true });
    await safeKvDel(PMD_STATE_KEY(uid));
    const durLbl = sec === 0 ? 'Permanent' : sec < 3600 ? `${Math.round(sec / 60)}m` : `${Math.round(sec / 3600)}h`;
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🔇 Muted ${st.targetName} (${durLbl})!`, show_alert: true }).catch(() => {});
    await edit({
      text: `🔇 <b>Personal Mute Active!</b>\n👤 <b>${escapeHtml(st.targetName)}</b> (<code>${st.targetId}</code>)\n🏘 Group: <code>${st.gid}</code> · Duration: <code>${durLbl}</code>`,
      reply_markup: { inline_keyboard: [[{ text: '🏠 Main Menu', callback_data: 'mpro:home' }]] },
    });
    return true;
  }

  return false;
}

import { db, kv, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import {
  users,
  groups,
  miniappUsers,
  miniappSavedQuestions,
  approvedMembers,
  groupWarnings,
} from '../schema.js';
import {
  escapeHtml,
  getGroupSetting,
  isChatAdmin,
  isOwner,
  nowSec,
  parseBoolSetting,
  safeRun,
  safeSlice,
  sendTempReply,
  setGroupSetting,
} from './config.js';
import { addWarning } from './moderation.js';
import { approveMemberWithDefaults, buildApprovePermsPanel, getRealReplyUser } from './approve_perms.js';
import { pickRandomQuestion, sendQuestionPoll } from './quiz_engine.js';
import { recordSangmataProfileChange } from './phase10_studios.js';

const SWIPE_KEY = (tok) => `elisha:idswipe:${tok}`;
const MEM_STICKER_KEY = (chatId) => `elisha:mem_sticker_ban:${chatId}`;

const CUSTOM_ROLES = [
  { id: 'Topper 🏆', label: '🏆 Topper' },
  { id: 'Mentor 🧠', label: '🧠 Mentor' },
  { id: 'Helper ✨', label: '✨ Helper' },
  { id: 'Scholar Pro 🎓', label: '🎓 Scholar Pro' },
  { id: 'VIP 👑', label: '👑 VIP' },
  { id: '', label: '🗑 Remove Role' },
];

// 1. THROTTLED GROUP MEMBER TRACKER (File #60: member_tracker.py)
export async function trackGroupMemberThrottled(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private' || !msg.from || msg.from.is_bot) return;
  const uid = msg.from.id;
  const cid = msg.chat.id;
  const ok = await cache.add(`mtrack:${cid}:${uid}`, 1, { ttl: 600 }).catch(() => false);
  if (!ok) return;
  await recordSangmataProfileChange(msg.from).catch(() => {});
  await safeRun(
    db.run(
      `INSERT INTO users (id, username, first_name, last_name, points, correct_count, attempt_count, updated_at)
       VALUES (:id, :un, :fn, :ln, 0, 0, 0, :ts)
       ON CONFLICT(id) DO UPDATE SET username = excluded.username, first_name = excluded.first_name, last_name = excluded.last_name, updated_at = :ts`,
      {
        ':id': uid,
        ':un': String(msg.from.username || ''),
        ':fn': safeSlice(msg.from.first_name || 'Student', 64),
        ':ln': safeSlice(msg.from.last_name || '', 64),
        ':ts': nowSec(),
      }
    )
  );
  const gmKey = `elisha:grp_members:${cid}`;
  const gm = (await kv.get(gmKey).catch(() => null)) || [];
  const nextGm = [
    { id: uid, name: safeSlice(msg.from.first_name || 'Student', 36), username: String(msg.from.username || '') },
    ...(Array.isArray(gm) ? gm.filter((x) => Number(x.id) !== uid) : []),
  ].slice(0, 60);
  await kv.set(gmKey, nextGm, { ttl: 86400 * 14 }).catch(() => {});
}

export async function getTrackedGroupMembers(chatId) {
  const gm = await kv.get(`elisha:grp_members:${chatId}`).catch(() => null);
  if (Array.isArray(gm) && gm.length) return gm;
  const rows = await db
    .all('SELECT DISTINCT user_id as id, first_name as name FROM quiz_scores WHERE chat_id = :cid LIMIT 40', { ':cid': Number(chatId) })
    .catch(() => []);
  return rows.map((r) => ({ id: Number(r.id), name: String(r.name || `User ${r.id}`), username: '' }));
}

// 2. PER-MEMBER STICKER BLOCK ("Elisha sticker off / on") (File #59)
export async function isMemberStickerBlocked(chatId, userId) {
  if (!chatId || !userId || (await isOwner(userId))) return false;
  const map = await kv.get(MEM_STICKER_KEY(chatId)).catch(() => null);
  return Boolean(map && map[String(userId)]);
}

export async function tryHandleMemberStickerPhrase(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private') return false;
  const uid = msg.from?.id || 0;
  if (!(await isOwner(uid))) return false;
  const raw = (msg.text || '').trim();
  const m = raw.match(/^elisha\s+stickers?\s+(off|on)(?:\s+@?([a-zA-Z0-9_]+))?$/i);
  if (!m) return false;

  const turnOff = m[1].toLowerCase() === 'off';
  const ref = m[2] || '';
  const repUser = getRealReplyUser(msg);
  let targetId = repUser?.id || 0;
  let targetLabel = repUser?.first_name || '';

  if (!targetId && ref) {
    if (/^\d+$/.test(ref)) {
      targetId = Number(ref);
      targetLabel = `User ${targetId}`;
    } else {
      const row = await db.get('SELECT id, first_name FROM users WHERE LOWER(username) = :u LIMIT 1', { ':u': ref.toLowerCase() }).catch(() => null);
      if (row) {
        targetId = Number(row.id);
        targetLabel = row.first_name || `@${ref}`;
      }
    }
  }
  if (!targetId) {
    await sendTempReply(msg.chat.id, 'Reply to a member (or pass <code>@username</code>): <code>Elisha sticker off</code> / <code>Elisha sticker on</code>', { threadId: msg.message_thread_id || 0, deleteAfterSec: 10 });
    return true;
  }
  if (await isOwner(targetId)) return true;

  const map = (await kv.get(MEM_STICKER_KEY(msg.chat.id)).catch(() => null)) || {};
  if (turnOff) map[String(targetId)] = { name: targetLabel, ts: nowSec() };
  else delete map[String(targetId)];
  await kv.set(MEM_STICKER_KEY(msg.chat.id), map).catch(() => {});

  await sendTempReply(
    msg.chat.id,
    turnOff
      ? `🚫 Stickers disabled for <b>${escapeHtml(safeSlice(targetLabel || String(targetId), 32))}</b> in this group.`
      : `✅ Stickers re-enabled for <b>${escapeHtml(safeSlice(targetLabel || String(targetId), 32))}</b>.`,
    { threadId: msg.message_thread_id || 0, deleteAfterSec: 12 }
  );
  return true;
}

// 3. OWNER-ONLY `/swipe` / `/idswipe` ACCOUNT MIGRATION ENGINE (File #52)
async function resolveUserIdRef(tok) {
  const clean = String(tok || '').trim().replace(/^@/, '');
  if (!clean) return 0;
  if (/^\d+$/.test(clean)) return Number(clean);
  const row = await db.get('SELECT id FROM users WHERE LOWER(username) = :u LIMIT 1', { ':u': clean.toLowerCase() }).catch(() => null);
  return row ? Number(row.id) : 0;
}

export async function startIdSwipePreview(msg, arg) {
  const uid = msg.from?.id || 0;
  if (!(await isOwner(uid))) return;

  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const parts = String(arg || '').split(/\s+/).filter(Boolean);
  const repUser = getRealReplyUser(msg);

  let oldId = 0;
  let newId = 0;

  if (repUser && parts.length >= 1) {
    oldId = await resolveUserIdRef(parts[0]);
    newId = repUser.id;
  } else if (parts.length >= 2) {
    oldId = await resolveUserIdRef(parts[0]);
    newId = await resolveUserIdRef(parts[1]);
  }

  if (!oldId || !newId || oldId === newId) {
    await api.sendMessage({
      chat_id: chatId,
      text:
        '🔁 <b>ELISHA ID SWIPE PRO (Account Migration)</b>\n' +
        '━━━━━━━━━━━━━━━━━━\n' +
        '• <b>Direct:</b> <code>/swipe &lt;old_user_id&gt; &lt;new_user_id&gt;</code>\n' +
        '• <b>Reply to NEW user:</b> <code>/swipe &lt;old_user_id&gt;</code>\n' +
        '<i>Transfers points, bonus, accuracy, Mini App Pass, streak &amp; saved questions cleanly!</i>',
      parse_mode: 'HTML',
      ...(threadId ? { message_thread_id: threadId } : {}),
    });
    return;
  }

  const tok = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  await kv.set(SWIPE_KEY(tok), { oldId, newId, ownerId: uid }, { ttl: 600 }).catch(() => {});
  const view = await renderIdSwipeCard(tok, oldId, newId);
  await api.sendMessage({
    chat_id: chatId,
    text: view.text,
    parse_mode: 'HTML',
    reply_markup: view.reply_markup,
    ...(threadId ? { message_thread_id: threadId } : {}),
  });
}

async function renderIdSwipeCard(tok, oldId, newId) {
  const [oldU, newU, oldMa, newMa] = await Promise.all([
    db.select().from(users).where(eq(users.id, oldId)).get().catch(() => null),
    db.select().from(users).where(eq(users.id, newId)).get().catch(() => null),
    db.select().from(miniappUsers).where(eq(miniappUsers.userId, oldId)).get().catch(() => null),
    db.select().from(miniappUsers).where(eq(miniappUsers.userId, newId)).get().catch(() => null),
  ]);
  return {
    text:
      '🔁 <b>ID SWIPE PRO — MIGRATION PREVIEW</b>\n' +
      '━━━━━━━━━━━━━━━━━━\n' +
      `📤 <b>OLD Account:</b> <code>${oldId}</code> (${escapeHtml(oldU?.firstName || oldMa?.firstName || 'Unknown')})\n` +
      `   • Bot Points: <code>${oldU?.points || 0}</code> · App Points: <code>${oldMa?.appPoints || 0}</code> · Pass: ${oldMa?.hasPass ? '✅' : '⚪'}\n\n` +
      `📥 <b>NEW Account:</b> <code>${newId}</code> (${escapeHtml(newU?.firstName || newMa?.firstName || 'Unknown')})\n` +
      `   • Bot Points: <code>${newU?.points || 0}</code> · App Points: <code>${newMa?.appPoints || 0}</code> · Pass: ${newMa?.hasPass ? '✅' : '⚪'}\n\n` +
      '<i>Confirming merges OLD stats + Pass + saved questions into NEW account:</i>',
    reply_markup: {
      inline_keyboard: [
        [{ text: '🔁 Swap Old ↔ New', callback_data: `idswipe:swap:${tok}` }],
        [
          { text: '✅ Confirm Migration', callback_data: `idswipe:go:${tok}` },
          { text: '❌ Cancel', callback_data: `idswipe:cancel:${tok}` },
        ],
      ],
    },
  };
}

async function executeIdSwipeMigration(oldId, newId) {
  const [oldU, oldMa, oldSaved] = await Promise.all([
    db.select().from(users).where(eq(users.id, oldId)).get().catch(() => null),
    db.select().from(miniappUsers).where(eq(miniappUsers.userId, oldId)).get().catch(() => null),
    db.select().from(miniappSavedQuestions).where(eq(miniappSavedQuestions.userId, oldId)).all().catch(() => []),
  ]);

  if (oldU) {
    await safeRun(
      db.run(
        `INSERT INTO users (id, username, first_name, last_name, points, bonus_points, correct_count, attempt_count, streak_days, custom_role, updated_at)
         VALUES (:nid, '', :fn, '', :pts, :bp, :cc, :ac, :sd, :cr, :ts)
         ON CONFLICT(id) DO UPDATE SET
           points = users.points + :pts,
           bonus_points = users.bonus_points + :bp,
           correct_count = users.correct_count + :cc,
           attempt_count = users.attempt_count + :ac,
           streak_days = MAX(users.streak_days, :sd),
           custom_role = CASE WHEN users.custom_role = '' THEN :cr ELSE users.custom_role END,
           updated_at = :ts`,
        {
          ':nid': newId,
          ':fn': oldU.firstName || `User ${newId}`,
          ':pts': Number(oldU.points || 0),
          ':bp': Number(oldU.bonusPoints || 0),
          ':cc': Number(oldU.correctCount || 0),
          ':ac': Number(oldU.attemptCount || 0),
          ':sd': Number(oldU.streakDays || 0),
          ':cr': String(oldU.customRole || ''),
          ':ts': nowSec(),
        }
      )
    );
    await safeRun(db.update(users).set({ points: 0, bonusPoints: 0, correctCount: 0, attemptCount: 0 }).where(eq(users.id, oldId)));
  }

  if (oldMa) {
    const newMa = await db.select().from(miniappUsers).where(eq(miniappUsers.userId, newId)).get().catch(() => null);
    await safeRun(
      db.insert(miniappUsers)
        .values({
          userId: newId,
          firstName: newMa?.firstName || oldMa.firstName || `User ${newId}`,
          appPoints: Number(newMa?.appPoints || 0) + Number(oldMa.appPoints || 0),
          hasPass: Boolean(newMa?.hasPass || oldMa.hasPass),
          streakDays: Math.max(Number(newMa?.streakDays || 0), Number(oldMa.streakDays || 0)),
          bestStreak: Math.max(Number(newMa?.bestStreak || 0), Number(oldMa.bestStreak || 0)),
          updatedAt: nowSec(),
        })
        .onConflictDoUpdate({
          target: miniappUsers.userId,
          set: {
            appPoints: Number(newMa?.appPoints || 0) + Number(oldMa.appPoints || 0),
            hasPass: Boolean(newMa?.hasPass || oldMa.hasPass),
            streakDays: Math.max(Number(newMa?.streakDays || 0), Number(oldMa.streakDays || 0)),
            bestStreak: Math.max(Number(newMa?.bestStreak || 0), Number(oldMa.bestStreak || 0)),
            updatedAt: nowSec(),
          },
        })
    );
    await safeRun(db.update(miniappUsers).set({ appPoints: 0, hasPass: false }).where(eq(miniappUsers.userId, oldId)));
  }

  for (const sv of oldSaved || []) {
    await safeRun(
      db.insert(miniappSavedQuestions)
        .values({ userId: newId, questionId: sv.questionId, createdAt: nowSec() })
        .onConflictDoUpdate({ target: [miniappSavedQuestions.userId, miniappSavedQuestions.questionId], set: { createdAt: nowSec() } })
    );
  }
  return { botPts: oldU?.points || 0, appPts: oldMa?.appPoints || 0, savedMoved: (oldSaved || []).length };
}

// 4. INTERACTIVE `/info` & MEMBER INFO PLUS PANEL (Files #53 & #58)
export async function renderMemberInfoPlusPanel(chatId, targetUser, viewerIsAdmin = false, isPrivate = false) {
  const tid = Number(targetUser.id);
  const [u, wRow, apRow, stBlocked] = await Promise.all([
    db.select().from(users).where(eq(users.id, tid)).get().catch(() => null),
    isPrivate ? null : db.select().from(groupWarnings).where(and(eq(groupWarnings.chatId, chatId), eq(groupWarnings.userId, tid))).get().catch(() => null),
    isPrivate ? null : db.select().from(approvedMembers).where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, tid))).get().catch(() => null),
    isPrivate ? false : isMemberStickerBlocked(chatId, tid),
  ]);

  const acc = u && u.attemptCount > 0 ? Math.round((u.correctCount / u.attemptCount) * 100) : 0;
  const name = escapeHtml(safeSlice(targetUser.first_name || u?.firstName || `User ${tid}`, 40));
  const uname = targetUser.username || u?.username ? `@${escapeHtml(targetUser.username || u.username)}` : 'None';
  const roleBadge = u?.customRole ? `\n• <b>Custom Role:</b> <code>${escapeHtml(u.customRole)}</code>` : '';

  const text =
    '🪪 <b>ELISHA MEMBER INFO PLUS</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `• <b>Name:</b> ${name}\n` +
    `• <b>Username:</b> ${uname}  ·  <b>ID:</b> <code>${tid}</code>${roleBadge}\n` +
    `• <b>Points:</b> <code>${u?.points || 0}</code> (Bonus: <code>${u?.bonusPoints || 0}</code>)\n` +
    `• <b>Quiz Accuracy:</b> <code>${acc}%</code> (${u?.correctCount || 0}/${u?.attemptCount || 0})\n` +
    (!isPrivate
      ? `• <b>Warnings:</b> <code>${wRow?.count || 0}/5</code>  ·  <b>Approved:</b> ${apRow ? '✅ Yes' : '⚪ No'}\n` +
        `• <b>Sticker Lock:</b> ${stBlocked ? '🚫 Blocked' : '✅ Allowed'}`
      : '');

  if (isPrivate || !viewerIsAdmin) {
    return { text, reply_markup: undefined };
  }

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🔇 Mute 1h', callback_data: `info:mute:${chatId}:${tid}` },
          { text: '🔊 Unmute', callback_data: `info:unmute:${chatId}:${tid}` },
          { text: '⚠️ Warn', callback_data: `info:warn:${chatId}:${tid}` },
        ],
        [
          { text: '🛡️ Approve', callback_data: `info:approve:${chatId}:${tid}` },
          { text: '🎭 Set Role', callback_data: `mplus:role:${chatId}:${tid}` },
          { text: '🧹 Clear Warns', callback_data: `info:clearwarns:${chatId}:${tid}` },
        ],
        [
          { text: '👢 Kick', callback_data: `info:kick:${chatId}:${tid}` },
          { text: '🔨 Ban', callback_data: `info:ban:${chatId}:${tid}` },
          { text: '🔄 Refresh', callback_data: `info:refresh:${chatId}:${tid}` },
        ],
      ],
    },
  };
}

// 5. INTERACTIVE JOIN CAPTCHA CONFIG PANEL (File #54: join_captcha.py)
export async function renderJoinCaptchaPanel(chatId, title = 'Group') {
  const on = parseBoolSetting(await getGroupSetting(chatId, 'join_captcha_enabled', '0'), false);
  const timeout = Number((await getGroupSetting(chatId, 'join_captcha_timeout', '180')) || 180);
  return {
    text:
      `🛡️ <b>JOIN CAPTCHA PRO — ${escapeHtml(title)}</b>\n` +
      '━━━━━━━━━━━━━━━━━━\n' +
      `• <b>Status:</b> ${on ? '🟢 ON' : '⚪ OFF'}\n` +
      `• <b>Verify Timeout:</b> <code>${timeout}s</code>\n` +
      '<i>New members are muted until they tap "✅ I am Human (Unmute)".</i>',
    reply_markup: {
      inline_keyboard: [
        [
          { text: on ? '🔴 Turn OFF' : '🟢 Turn ON', callback_data: `jc:${chatId}:tog` },
          { text: `⏱️ Timeout: ${timeout}s`, callback_data: `jc:${chatId}:time` },
        ],
        [
          { text: '◀️ Back', callback_data: `settings_antispam:${chatId}` },
          { text: '🏠 Dashboard', callback_data: `settings_group:${chatId}` },
        ],
      ],
    },
  };
}

// 6. INTERACTIVE LIBRARY QUIZ BUILDER (File #56: library_quiz.py)
export async function renderLibraryQuizBuilder(step = 'group', chatId = 0, subject = 'ALL') {
  if (step === 'group') {
    const grpRows = await db.select().from(groups).all().catch(() => []);
    const kb = grpRows.slice(0, 12).map((g) => [
      { text: `📍 ${safeSlice(g.title || g.id, 30)}`, callback_data: `libq:grp:${g.id}` },
    ]);
    kb.push([{ text: '⬅️ Back', callback_data: 'menu_quiz_generation' }]);
    return { text: '📚 <b>LIBRARY QUIZ LAUNCHER</b>\nStep 1/3 — Select target group:', reply_markup: { inline_keyboard: kb } };
  }
  if (step === 'subject') {
    const subs = ['ALL', 'Biology', 'Botany', 'Zoology', 'Physics', 'Chemistry'];
    const kb = [];
    for (let i = 0; i < subs.length; i += 2) {
      kb.push(subs.slice(i, i + 2).map((s) => ({ text: `🧬 ${s}`, callback_data: `libq:sub:${chatId}:${s}` })));
    }
    kb.push([{ text: '⬅️ Change Group', callback_data: 'libq:home' }]);
    return { text: `📚 <b>LIBRARY QUIZ LAUNCHER</b>\nStep 2/3 — Group <code>${chatId}</code>\nSelect Subject:`, reply_markup: { inline_keyboard: kb } };
  }
  return {
    text: `📚 <b>LIBRARY QUIZ LAUNCHER</b>\nStep 3/3 — Group <code>${chatId}</code> · Subject: <b>${escapeHtml(subject)}</b>\nChoose question count to launch now:`,
    reply_markup: {
      inline_keyboard: [
        [
          { text: '🚀 3 Polls', callback_data: `libq:go:${chatId}:${subject}:3` },
          { text: '🚀 5 Polls', callback_data: `libq:go:${chatId}:${subject}:5` },
          { text: '🚀 10 Polls', callback_data: `libq:go:${chatId}:${subject}:10` },
        ],
        [{ text: '⬅️ Change Subject', callback_data: `libq:grp:${chatId}` }],
      ],
    },
  };
}

// 7. PHASE 6 CALLBACK ROUTER (`idswipe:`, `info:`, `mplus:`, `jc:`, `libq:`)
export async function handlePhase6Callback(cq) {
  const data = String(cq.data || '');
  const uid = cq.from?.id || 0;
  const owner = await isOwner(uid);
  const edit = async (v) => {
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: v.text,
      parse_mode: 'HTML',
      ...(v.reply_markup ? { reply_markup: v.reply_markup } : {}),
    }).catch(() => {});
  };

  if (data.startsWith('idswipe:')) {
    if (!owner) return true;
    const [, act, tok] = data.split(':');
    const rec = await kv.get(SWIPE_KEY(tok)).catch(() => null);
    if (!rec) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Migration preview expired.', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'cancel') {
      await kv.set(SWIPE_KEY(tok), null, { ttl: 1 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Cancelled' }).catch(() => {});
      await edit({ text: '❌ ID Swipe migration cancelled.' });
      return true;
    }
    if (act === 'swap') {
      const next = { ...rec, oldId: rec.newId, newId: rec.oldId };
      await kv.set(SWIPE_KEY(tok), next, { ttl: 600 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Swapped Old ↔ New 🔁' }).catch(() => {});
      await edit(await renderIdSwipeCard(tok, next.oldId, next.newId));
      return true;
    }
    if (act === 'go') {
      const res = await executeIdSwipeMigration(rec.oldId, rec.newId);
      await kv.set(SWIPE_KEY(tok), null, { ttl: 1 }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Migration Complete ✅', show_alert: true }).catch(() => {});
      await edit({
        text:
          `✅ <b>ID SWIPE MIGRATION COMPLETE!</b>\n` +
          `• <code>${rec.oldId}</code> ➔ <code>${rec.newId}</code>\n` +
          `• Transferred: <code>+${res.botPts}</code> Bot pts · <code>+${res.appPts}</code> App pts · <code>${res.savedMoved}</code> saved Qs`,
      });
      return true;
    }
    return true;
  }

  if (data.startsWith('info:') || data.startsWith('mplus:')) {
    const parts = data.split(':');
    const prefix = parts[0];
    const act = parts[1];
    const cid = Number(parts[2] || 0);
    const tid = Number(parts[3] || 0);
    if (!cid || !tid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin / Owner only!', show_alert: true }).catch(() => {});
      return true;
    }

    if (prefix === 'mplus' && act === 'role') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      const kb = CUSTOM_ROLES.map((r, i) => [{ text: r.label, callback_data: `mplus:setrole:${cid}:${tid}:${i}` }]);
      kb.push([{ text: '⬅️ Back to Info', callback_data: `info:refresh:${cid}:${tid}` }]);
      await edit({ text: `🎭 <b>SELECT CUSTOM DISPLAY ROLE</b> for <code>${tid}</code>:`, reply_markup: { inline_keyboard: kb } });
      return true;
    }
    if (prefix === 'mplus' && act === 'setrole') {
      const roleObj = CUSTOM_ROLES[Number(parts[4] || 0)] || CUSTOM_ROLES[0];
      await safeRun(
        db.run(
          `INSERT INTO users (id, username, first_name, last_name, custom_role, updated_at)
           VALUES (:id, '', :fn, '', :cr, :ts)
           ON CONFLICT(id) DO UPDATE SET custom_role = :cr, updated_at = :ts`,
          { ':id': tid, ':fn': `User ${tid}`, ':cr': roleObj.id, ':ts': nowSec() }
        )
      );
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: roleObj.id ? `Role set: ${roleObj.id}` : 'Role removed' }).catch(() => {});
      await edit(await renderMemberInfoPlusPanel(cid, { id: tid }, true, false));
      return true;
    }

    if (act === 'mute') {
      await api.restrictChatMember({ chat_id: cid, user_id: tid, until_date: nowSec() + 3600, permissions: { can_send_messages: false } }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔇 Muted for 1 hour' }).catch(() => {});
    } else if (act === 'unmute') {
      await api.restrictChatMember({ chat_id: cid, user_id: tid, permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true } }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔊 Unmuted!' }).catch(() => {});
    } else if (act === 'warn') {
      const cnt = await addWarning(cid, tid, 'Info panel warn');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `⚠️ Warned (${cnt}/5)` }).catch(() => {});
    } else if (act === 'clearwarns') {
      await safeRun(db.delete(groupWarnings).where(and(eq(groupWarnings.chatId, cid), eq(groupWarnings.userId, tid))));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🧹 Warnings cleared!' }).catch(() => {});
    } else if (act === 'approve') {
      const perms = await approveMemberWithDefaults(cid, tid, uid);
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🛡️ Approved!' }).catch(() => {});
      await edit(buildApprovePermsPanel(cid, tid, `User ${tid}`, perms));
      return true;
    } else if (act === 'kick') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.unbanChatMember({ chat_id: cid, user_id: tid, only_if_banned: true }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '👢 Kicked!', show_alert: true }).catch(() => {});
    } else if (act === 'ban') {
      await api.banChatMember({ chat_id: cid, user_id: tid }).catch(() => {});
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '🔨 Banned!', show_alert: true }).catch(() => {});
    } else {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Refreshed 🔄' }).catch(() => {});
    }
    await edit(await renderMemberInfoPlusPanel(cid, { id: tid }, true, false));
    return true;
  }

  if (data.startsWith('jc:')) {
    const [, cidStr, act] = data.split(':');
    const cid = Number(cidStr || 0);
    if (!cid || !(await isChatAdmin(cid, uid))) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Admin only!', show_alert: true }).catch(() => {});
      return true;
    }
    if (act === 'tog') {
      const cur = parseBoolSetting(await getGroupSetting(cid, 'join_captcha_enabled', '0'), false);
      await setGroupSetting(cid, 'join_captcha_enabled', cur ? '0' : '1');
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Captcha → ${cur ? 'OFF' : 'ON'}` }).catch(() => {});
    } else if (act === 'open') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
    } else if (act === 'time') {
      const opts = [60, 120, 180, 300];
      const cur = Number((await getGroupSetting(cid, 'join_captcha_timeout', '180')) || 180);
      const nxt = opts[(opts.indexOf(cur) + 1) % opts.length];
      await setGroupSetting(cid, 'join_captcha_timeout', String(nxt));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `Timeout → ${nxt}s` }).catch(() => {});
    }
    await edit(await renderJoinCaptchaPanel(cid, cq.message?.chat?.title || 'Group'));
    return true;
  }

  if (data.startsWith('libq:')) {
    if (!owner) {
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Owner only!', show_alert: true }).catch(() => {});
      return true;
    }
    const parts = data.split(':');
    const act = parts[1];
    if (act === 'home') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderLibraryQuizBuilder('group'));
    } else if (act === 'grp') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderLibraryQuizBuilder('subject', Number(parts[2])));
    } else if (act === 'sub') {
      await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
      await edit(await renderLibraryQuizBuilder('count', Number(parts[2]), parts[3] || 'ALL'));
    } else if (act === 'go') {
      const cid = Number(parts[2]);
      const sub = parts[3] === 'ALL' ? '' : parts[3];
      const cnt = Math.max(1, Math.min(10, Number(parts[4] || 3)));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: `🚀 Launching ${cnt} polls...` }).catch(() => {});
      let sent = 0;
      for (let i = 0; i < cnt; i++) {
        const q = await pickRandomQuestion({ subject: sub });
        if (!q) break;
        await sendQuestionPoll(cid, q, { prefixTag: `📚 ${i + 1}/${cnt}` }).catch(() => {});
        sent += 1;
      }
      await edit({
        text: `✅ <b>Library Quiz Sent!</b>\nPosted <code>${sent}</code> ${escapeHtml(parts[3])} quiz poll(s) into <code>${cid}</code>!`,
        reply_markup: { inline_keyboard: [[{ text: '📚 Launch Another', callback_data: 'libq:home' }], [{ text: '⬅️ Menu', callback_data: 'mpro:home' }]] },
      });
    }
    return true;
  }

  return false;
}

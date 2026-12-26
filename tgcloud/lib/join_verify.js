import { db, kv, tasks, cache } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { joinRequestPending } from '../schema.js';
import { escapeHtml, getGroupSetting, notifyOwnerDm, nowSec, safeKvDel, safeRun, safeSlice } from './config.js';
import { getJoinReqApprovers } from './owner_tools.js';
import {
  getJoinReqAutoDmCfg,
  markDossierHumanVerified,
  recordAndDispatchJoinRequest,
} from './deep_p5_joinreq_intel.js';

export const FOLLOWUP_TEXT =
  '⏳ <b>Quick Reminder!</b>\n\n' +
  'Please tap the correct option from the <b>4 buttons</b> in the <b>Quick Check</b> above to complete your human verification — admins will review your request once verified. ✨';

const MAX_ATTEMPTS = 3;
const HVQ_SESS_KEY = (chatId, userId) => `elisha:hvq_v117:${chatId}:${userId}`;

const QUIZ_BANK = [
  { q: 'Tap the <b>Apple</b> 🍎', ok: '🍎 Apple', bad: ['🍌 Banana', '🥭 Mango', '🍇 Grapes'] },
  { q: 'Tap the <b>Lion</b> 🦁', ok: '🦁 Lion', bad: ['🐧 Penguin', '🐸 Frog', '🦉 Owl'] },
  { q: 'Tap the <b>Red</b> circle 🔴', ok: '🔴 Red', bad: ['🔵 Blue', '🟢 Green', '🟡 Yellow'] },
  { q: 'Tap the <b>Rocket</b> 🚀', ok: '🚀 Rocket', bad: ['🚲 Bicycle', '🚂 Train', '🚢 Ship'] },
  { q: 'Tap the <b>Sun</b> ☀️', ok: '☀️ Sun', bad: ['❄️ Snowflake', '🌈 Rainbow', '☁️ Cloud'] },
  { q: 'Opposite of <b>HOT</b>?', ok: 'Cold', bad: ['Fast', 'Loud', 'Tall'] },
  { q: 'Opposite of <b>DAY</b>?', ok: 'Night', bad: ['Bright', 'Warm', 'Early'] },
  { q: 'Capital of <b>India</b>?', ok: 'New Delhi', bad: ['Mumbai', 'Pune', 'Goa'] },
  { q: 'Capital of <b>Japan</b>?', ok: 'Tokyo', bad: ['Osaka', 'Kyoto', 'Seoul'] },
  { q: 'Opposite of <b>BIG</b>?', ok: 'Small', bad: ['Heavy', 'Long', 'Wide'] },
  { q: 'Opposite of <b>OPEN</b>?', ok: 'Closed', bad: ['Clean', 'Empty', 'Quiet'] },
  { q: 'Opposite of <b>LIGHT</b>?', ok: 'Dark', bad: ['Soft', 'Clear', 'Thin'] },
  { q: 'Opposite of <b>STRONG</b>?', ok: 'Weak', bad: ['Sharp', 'Fresh', 'Deep'] },
  { q: 'Capital of <b>France</b>?', ok: 'Paris', bad: ['Lyon', 'Rome', 'Madrid'] },
  { q: 'Capital of <b>Italy</b>?', ok: 'Rome', bad: ['Milan', 'Venice', 'Paris'] },
  { q: 'What is <b>2 + 5</b>?', ok: '7', bad: ['6', '8', '9'] },
  { q: 'What is <b>9 − 4</b>?', ok: '5', bad: ['3', '6', '4'] },
  { q: 'What is <b>3 × 4</b>?', ok: '12', bad: ['9', '14', '16'] },
  { q: 'Odd one out: 🍎 🍌 🍇 🚗', ok: '🚗 Car', bad: ['🍎 Apple', '🍌 Banana', '🍇 Grapes'] },
  { q: 'Odd one out: 🦁 🐼 🦊 📱', ok: '📱 Phone', bad: ['🦁 Lion', '🐼 Panda', '🦊 Fox'] },
];

function simpleToken(chatId, userId, opt, salt = '') {
  const s = `hvq:${chatId}:${userId}:${opt}:${salt}`;
  let h = 2166136261;
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(36).slice(0, 6);
}

function shuffled(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function buildQuizCard(firstName, chatTitle, chatId, userId, attemptsLeft, { isFresh = true, excludeIdx = -1 } = {}) {
  let qIdx = Math.floor(Math.random() * QUIZ_BANK.length);
  if (qIdx === excludeIdx) qIdx = (qIdx + 1) % QUIZ_BANK.length;
  const item = QUIZ_BANK[qIdx];
  const opts = shuffled([item.ok, ...item.bad]);
  const nonce = String(attemptsLeft);
  const okTok = simpleToken(chatId, userId, item.ok, nonce);

  const safeName = escapeHtml(firstName || 'Friend');
  const safeGroup = escapeHtml(chatTitle || 'our community');
  const header = isFresh
    ? '✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴊᴏɪɴ ᴠᴇʀɪꜰɪᴄᴀᴛɪᴏɴ</b>\n' +
      '━━━━━━━━━━━━━━\n\n' +
      `Hello, <b>${safeName}</b> 🌸\n` +
      `Thanks for asking to join <b>${safeGroup}</b>.\n` +
      "Please answer one quick question so the admins know you're a real person.\n\n"
    : '✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴛʀʏ ᴀɢᴀɪɴ</b>\n' +
      '━━━━━━━━━━━━━━\n\n' +
      `That wasn't the right one, <b>${safeName}</b> — try this quick check instead!\n\n`;

  const text =
    header +
    '<blockquote>❝ <b>𝗤𝘂𝗶𝗰𝗸 𝗖𝗵𝗲𝗰𝗸</b> ❞\n' +
    `${item.q}\n\n` +
    `🎯 ᴀᴛᴛᴇᴍᴘᴛꜱ ʟᴇꜰᴛ · <b>${attemptsLeft}</b>\n` +
    '⏳ ɴᴏ ᴛɪᴍᴇ ʟɪᴍɪᴛ</blockquote>';

  const kb = [
    [
      { text: opts[0], callback_data: `hvq:${chatId}:${userId}:${simpleToken(chatId, userId, opts[0], nonce)}` },
      { text: opts[1], callback_data: `hvq:${chatId}:${userId}:${simpleToken(chatId, userId, opts[1], nonce)}` },
    ],
    [
      { text: opts[2], callback_data: `hvq:${chatId}:${userId}:${simpleToken(chatId, userId, opts[2], nonce)}` },
      { text: opts[3], callback_data: `hvq:${chatId}:${userId}:${simpleToken(chatId, userId, opts[3], nonce)}` },
    ],
  ];

  return { text, kb, okTok, qIdx };
}

function buildPassedCard(firstName, chatTitle) {
  const safeName = escapeHtml(firstName || 'Friend');
  const safeGroup = escapeHtml(chatTitle || 'our community');
  return (
    '✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴠᴇʀɪꜰɪᴄᴀᴛɪᴏɴ ᴘᴀꜱꜱᴇᴅ</b>\n' +
    '━━━━━━━━━━━━━━\n\n' +
    `Awesome, <b>${safeName}</b>! You're verified. 🌸\n\n` +
    '<blockquote>' +
    `🛡 Your request to join <b>${safeGroup}</b> is now marked <b>Human Verified</b>.\n` +
    '🕰 Admins check requests by hand, so it may take a little while.\n' +
    "🔔 You'll be added automatically the moment they approve you!" +
    '</blockquote>\n\n' +
    "Sit tight, keep studying, and stay focused — I'll message you here as soon as you're in! ✨"
  );
}

function buildFailedCard() {
  return (
    '✨ <b>𝑬𝑳𝑰𝑺𝑯𝑨 · ᴄʜᴇᴄᴋ ɴᴏᴛ ᴘᴀꜱꜱᴇᴅ</b>\n' +
    '━━━━━━━━━━━━━━\n' +
    "That wasn't the right answer this time. 😔\n" +
    "I've let the admins know. They will decide on your request."
  );
}

export async function handleJoinRequest(req) {
  const chatId = req?.chat?.id;
  const user = req?.from;
  if (!chatId || !user || !user.id) return;

  const dedupKey = `jr_dedup:${chatId}:${user.id}`;
  if (!(await cache.add(dedupKey, 1, { ttl: 20 }).catch(() => true))) return;

  const jrCfg = await getJoinReqAutoDmCfg();
  if (!jrCfg.enabled) return;

  const disabled = (await getGroupSetting(chatId, 'join_verify_disabled', '0')) === '1';
  if (disabled) return;

  const firstName = user.first_name || 'Friend';
  const chatTitle = req.chat.title || 'our community';
  const card = buildQuizCard(firstName, chatTitle, chatId, user.id, MAX_ATTEMPTS, { isFresh: true });

  const t0 = Date.now();
  let dmDelivered = false;
  let errDetail = '';
  try {
    const sent = await api.sendMessage({
      chat_id: user.id,
      text: card.text,
      parse_mode: 'HTML',
      reply_markup: { inline_keyboard: card.kb },
    });
    dmDelivered = Boolean(sent?.message_id);
    const dmMsgId = sent?.message_id || 0;

    await safeRun(
      db
        .insert(joinRequestPending)
        .values({
          chatId,
          userId: user.id,
          expectedHash: card.okTok,
          dmMsgId,
          verified: false,
          createdAt: nowSec(),
        })
        .onConflictDoUpdate({
          target: [joinRequestPending.chatId, joinRequestPending.userId],
          set: { expectedHash: card.okTok, dmMsgId, verified: false, createdAt: nowSec() },
        })
    );

    await kv.set(
      HVQ_SESS_KEY(chatId, user.id),
      {
        chatId: Number(chatId),
        userId: Number(user.id),
        chatTitle: safeSlice(chatTitle, 48),
        firstName: safeSlice(firstName, 36),
        attemptsLeft: MAX_ATTEMPTS,
        lastQIdx: card.qIdx,
        expectedHash: card.okTok,
        dmMsgId,
        ts: nowSec(),
      },
      { ttl: 86400 }
    ).catch(() => {});

    await tasks.enqueue('followupReminder', { chatId, userId: user.id, dmMsgId }, { delay: 25 }).catch(() => {});
  } catch (e) {
    errDetail = String(e?.message || 'Forbidden');
  }

  // Dispatch Dual-Blockquote Owner + Approvers Dossier Card (NEVER auto-approves!)
  await recordAndDispatchJoinRequest({
    req,
    chatId,
    chatTitle,
    user,
    dmDelivered,
    dmMs: Math.max(1, Date.now() - t0),
    errDetail,
  }).catch(() => {});
}

export async function runFollowupReminder(input) {
  const chatId = Number(input?.chatId || 0);
  const userId = Number(input?.userId || 0);
  const dmMsgId = Number(input?.dmMsgId || 0);
  if (!chatId || !userId) return;

  const row = await db
    .select()
    .from(joinRequestPending)
    .where(and(eq(joinRequestPending.chatId, chatId), eq(joinRequestPending.userId, userId)))
    .get()
    .catch(() => null);
  if (!row || row.verified) return;

  try {
    if (dmMsgId > 0) {
      await api.pinChatMessage({ chat_id: userId, message_id: dmMsgId, disable_notification: false }).catch(() => {});
    }
    await api.sendMessage({ chat_id: userId, text: FOLLOWUP_TEXT, parse_mode: 'HTML' });
  } catch {
    // ignore
  }
}

export async function handleHvqCallback(cq) {
  const parts = String(cq.data || '').split(':');
  if (parts.length < 4) return false;
  const chatId = Number(parts[1]);
  const targetUid = Number(parts[2]);
  const pickedTok = parts[3];
  const actorUid = Number(cq.from?.id || 0);

  if (actorUid !== targetUid) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'This verification check is not for you.', show_alert: true }).catch(() => {});
    return true;
  }

  const [row, sess] = await Promise.all([
    db.select().from(joinRequestPending).where(and(eq(joinRequestPending.chatId, chatId), eq(joinRequestPending.userId, targetUid))).get().catch(() => null),
    kv.get(HVQ_SESS_KEY(chatId, targetUid)).catch(() => null),
  ]);

  if (!row) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Verification expired or already completed!' }).catch(() => {});
    return true;
  }
  if (row.verified) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Already verified! Waiting for manual admin approval.' }).catch(() => {});
    return true;
  }

  const expected = sess?.expectedHash || row.expectedHash;
  const firstName = sess?.firstName || cq.from?.first_name || 'Friend';
  const chatTitle = sess?.chatTitle || 'our community';

  // WRONG ANSWER -> Decrement attempts (3 -> 2 -> 1 -> Failed!)
  if (pickedTok !== expected) {
    const remaining = Math.max(0, Number(sess?.attemptsLeft ?? MAX_ATTEMPTS) - 1);
    if (remaining <= 0) {
      await safeKvDel(HVQ_SESS_KEY(chatId, targetUid));
      await api.answerCallbackQuery({ callback_query_id: cq.id, text: '❌ Verification failed (0 attempts left).', show_alert: true }).catch(() => {});
      await api.editMessageText({
        chat_id: cq.message.chat.id,
        message_id: cq.message.message_id,
        text: buildFailedCard(),
        parse_mode: 'HTML',
      }).catch(() => {});
      await markDossierHumanVerified(chatId, targetUid, false, firstName).catch(() => {});
      return true;
    }

    const nextCard = buildQuizCard(firstName, chatTitle, chatId, targetUid, remaining, {
      isFresh: false,
      excludeIdx: Number(sess?.lastQIdx ?? -1),
    });
    await safeRun(
      db.update(joinRequestPending).set({ expectedHash: nextCard.okTok }).where(and(eq(joinRequestPending.chatId, chatId), eq(joinRequestPending.userId, targetUid)))
    );
    await kv.set(
      HVQ_SESS_KEY(chatId, targetUid),
      { ...(sess || {}), chatId, userId: targetUid, chatTitle, firstName, attemptsLeft: remaining, lastQIdx: nextCard.qIdx, expectedHash: nextCard.okTok, ts: nowSec() },
      { ttl: 86400 }
    ).catch(() => {});

    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `❌ Wrong option! ${remaining} attempt(s) left.` }).catch(() => {});
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: nextCard.text,
      parse_mode: 'HTML',
      reply_markup: { inline_keyboard: nextCard.kb },
    }).catch(() => {});
    return true;
  }

  // PASSED! NEVER auto-approve — strictly manual approval by Owner / Approvers!
  await safeRun(
    db.update(joinRequestPending).set({ verified: true }).where(and(eq(joinRequestPending.chatId, chatId), eq(joinRequestPending.userId, targetUid)))
  );
  await safeKvDel(HVQ_SESS_KEY(chatId, targetUid));

  await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✅ Verified! Owner notified for manual approval.' }).catch(() => {});
  await api.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: buildPassedCard(firstName, chatTitle),
    parse_mode: 'HTML',
  }).catch(() => {});

  // Update the live Owner + Approvers Dossier Card with `🟢 HUMAN VERIFIED` badge!
  const updatedDossier = await markDossierHumanVerified(chatId, targetUid, true, firstName).catch(() => false);
  if (!updatedDossier) {
    const fullName = [cq.from?.first_name, cq.from?.last_name].filter(Boolean).join(' ').trim() || firstName;
    const un = cq.from?.username ? ` (@${escapeHtml(cq.from.username)})` : '';
    const pingText =
      '🟢 <b>HUMAN VERIFIED JOIN REQUEST</b>\n' +
      `👤 <a href="tg://user?id=${targetUid}">${escapeHtml(fullName)}</a>${un} (<code>${targetUid}</code>)\n` +
      `🏘 <b>Group:</b> ${escapeHtml(chatTitle)} (<code>${chatId}</code>)\n` +
      '<i>Waiting for your manual Accept / Reject.</i>';
    await notifyOwnerDm(pingText);
    const approvers = await getJoinReqApprovers();
    for (const aid of approvers.slice(0, 10)) {
      await api.sendMessage({ chat_id: aid, text: pingText, parse_mode: 'HTML' }).catch(() => {});
    }
  }
  return true;
}

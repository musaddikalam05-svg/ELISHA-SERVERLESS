import { db, kv } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { approvedMembers } from '../schema.js';
import { escapeHtml, isChatAdmin, isOwner, nowSec, safeRun, safeSlice } from './config.js';

export const APPROVE_PERM_LABELS = [
  ['total_silence', 'TOTAL SILENCE'],
  ['emergency_mute', 'EMERGENCY MUTE'],
  ['night_mode', 'NIGHT MODE'],
  ['class_mode', 'CLASS MODE'],
  ['general_mute', 'GENERAL MUTE'],
];

export const DEFAULT_APPROVE_PERMS = {
  total_silence: true,
  emergency_mute: true,
  night_mode: true,
  class_mode: true,
  general_mute: true,
};

const PERMS_KEY = (chatId, userId) => `elisha:app_perms:${chatId}:${userId}`;

export function getRealReplyUser(msg) {
  const rep = msg?.reply_to_message;
  if (!rep) return null;
  if (
    rep.forum_topic_created ||
    rep.forum_topic_reopened ||
    rep.forum_topic_edited ||
    rep.general_forum_topic_hidden ||
    rep.general_forum_topic_unhidden
  ) {
    return null;
  }
  const tid = msg.message_thread_id || 0;
  if (tid && rep.message_id === tid) return null;
  return rep.from || null;
}

export async function getMemberApprovePerms(chatId, userId) {
  const row = await db
    .select()
    .from(approvedMembers)
    .where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, userId)))
    .get()
    .catch(() => null);
  if (!row) return null;
  const saved = await kv.get(PERMS_KEY(chatId, userId)).catch(() => null);
  return saved && typeof saved === 'object' ? { ...DEFAULT_APPROVE_PERMS, ...saved } : { ...DEFAULT_APPROVE_PERMS };
}

export async function isMemberExemptFor(chatId, userId, permKey) {
  const perms = await getMemberApprovePerms(chatId, userId);
  if (!perms) return false;
  return Boolean(perms[permKey]);
}

export async function approveMemberWithDefaults(chatId, userId, approvedBy) {
  await safeRun(
    db
      .insert(approvedMembers)
      .values({ chatId, userId, approvedBy, addedAt: nowSec() })
      .onConflictDoUpdate({ target: [approvedMembers.chatId, approvedMembers.userId], set: { addedAt: nowSec() } })
  );
  const existing = await kv.get(PERMS_KEY(chatId, userId)).catch(() => null);
  const perms = existing && typeof existing === 'object' ? { ...DEFAULT_APPROVE_PERMS, ...existing } : { ...DEFAULT_APPROVE_PERMS };
  await kv.set(PERMS_KEY(chatId, userId), perms).catch(() => {});
  return perms;
}

export function buildApprovePermsPanel(chatId, targetId, targetLabel, perms) {
  const st = (v) => (v ? '🟢 On' : '🔴 Off');
  const lines = [
    '🛡️ <b>Member Permissions</b>',
    `👤 <b>User:</b> ${escapeHtml(safeSlice(targetLabel, 40))} (<code>${targetId}</code>)`,
    '━━━━━━━━━━━━━━━━━━',
    ...APPROVE_PERM_LABELS.map(([k, lbl]) => `• <b>${lbl}:</b> ${st(Boolean(perms[k]))}`),
    '',
    '<i>Tap any switch below to allow/restrict bypass:</i>',
  ];
  const kb = APPROVE_PERM_LABELS.map(([k, lbl]) => [
    { text: `${lbl}: ${st(Boolean(perms[k]))}`, callback_data: `aperm:tog:${chatId}:${targetId}:${k}` },
  ]);
  kb.push([
    { text: '✅ All ON', callback_data: `aperm:all:${chatId}:${targetId}:1` },
    { text: '🚫 Revoke Approval', callback_data: `aperm:del:${chatId}:${targetId}` },
  ]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function handleApprovePermsCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('aperm:')) return false;
  const parts = data.split(':');
  const act = parts[1];
  const chatId = Number(parts[2] || 0);
  const targetId = Number(parts[3] || 0);
  const actorId = cq.from?.id || 0;

  if (!chatId || !targetId) return true;
  if (!(await isChatAdmin(chatId, actorId))) {
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: '✨ Only Admins / Owner can change member permissions!', show_alert: true }).catch(() => {});
    return true;
  }

  if (act === 'del') {
    await safeRun(db.delete(approvedMembers).where(and(eq(approvedMembers.chatId, chatId), eq(approvedMembers.userId, targetId))));
    await kv.set(PERMS_KEY(chatId, targetId), null, { ttl: 1 }).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: 'Approval revoked 🚫' }).catch(() => {});
    await api.editMessageText({
      chat_id: cq.message.chat.id,
      message_id: cq.message.message_id,
      text: `🚫 Revoked approval &amp; exemptions for user <code>${targetId}</code>.`,
      parse_mode: 'HTML',
    }).catch(() => {});
    return true;
  }

  let perms = (await getMemberApprovePerms(chatId, targetId)) || (await approveMemberWithDefaults(chatId, targetId, actorId));
  if (act === 'tog' && parts[4]) {
    const key = parts[4];
    perms[key] = !Boolean(perms[key]);
    await kv.set(PERMS_KEY(chatId, targetId), perms).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: `${key.toUpperCase()}: ${perms[key] ? 'ON' : 'OFF'}` }).catch(() => {});
  } else if (act === 'all') {
    const val = parts[4] === '1';
    for (const [k] of APPROVE_PERM_LABELS) perms[k] = val;
    await kv.set(PERMS_KEY(chatId, targetId), perms).catch(() => {});
    await api.answerCallbackQuery({ callback_query_id: cq.id, text: val ? 'All 5 exemptions ON ✅' : 'All OFF' }).catch(() => {});
  }

  const label = `User ${targetId}`;
  const v = buildApprovePermsPanel(chatId, targetId, label, perms);
  await api.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: v.text,
    parse_mode: 'HTML',
    reply_markup: v.reply_markup,
  }).catch(() => {});
  return true;
}

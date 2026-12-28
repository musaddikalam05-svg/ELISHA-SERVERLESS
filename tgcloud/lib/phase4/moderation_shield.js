import { api, db, kv } from 'sdk';
import { isOwner } from '../config.js';

const sendFields = ['messages', 'audios', 'documents', 'photos', 'videos', 'video_notes', 'voice_notes', 'polls', 'other_messages', 'add_web_page_previews'];
export const permissions = allow => Object.fromEntries(sendFields.map(field => [field.startsWith('add_') ? 'can_' + field : 'can_send_' + field, allow]));
export const member = (chat_id, user_id) => api.getChatMember({ chat_id, user_id }).catch(() => null);
export const protectedMember = async (chatId, userId, snapshot) => await isOwner(userId) || ['administrator', 'creator'].includes((snapshot ?? await member(chatId, userId))?.status);
export const absent = status => ['kicked', 'banned', 'left'].includes(status);
const ids = (chat_id, user_id) => ({ chat_id, user_id });
const bindings = (chatId, userId) => ({ ':c': chatId, ':u': userId });

export async function canModerate(msg) {
  if (msg.sender_chat?.id === msg.chat.id || await isOwner(msg.from?.id)) return true;
  const actor = await member(msg.chat.id, msg.from?.id);
  return actor?.status === 'creator' || (actor?.status === 'administrator' && actor.can_restrict_members === true);
}

export async function purgeMutes(chatId, userId, ban = false) {
  const cleared = [];
  for (const [table, source] of [
    ['ban_word_mutes', 'ban_words'], ['group_spam_restrictions', 'group_spam'],
    ['join_captcha_pending', 'join_captcha'], ['phase4_smart_mutes', 'smart_ai'],
    ['phase4_flood_events', 'flood'], ['phase4_flood_state', 'flood'],
    ...(ban ? [['group_personal_mutes', 'personal'], ['elisha_chup_locks', 'chup']] : []),
  ]) {
    const result = await db.run(`DELETE FROM ${table} WHERE chat_id=:c AND user_id=:u`, bindings(chatId, userId)).catch(() => null);
    if (result?.rowsAffected && !cleared.includes(source)) cleared.push(source);
  }
  const state = await db.get('SELECT muted FROM phase4_bio_state WHERE chat_id=:c AND user_id=:u', bindings(chatId, userId)).catch(() => null);
  if (state?.muted) {
    cleared.push('bio_link');
    await db.run('UPDATE phase4_bio_state SET muted=0, dismiss_until=:d WHERE chat_id=:c AND user_id=:u', {
      ...bindings(chatId, userId), ':d': ban ? 0 : Math.floor(Date.now() / 1000) + 86400,
    });
  }
  if (ban) {
    const personal = await kv.get('elisha:personal_mutes');
    if (personal?.[`${chatId}:${userId}`]) {
      delete personal[`${chatId}:${userId}`];
      await kv.set('elisha:personal_mutes', personal);
    }
  }
  return cleared;
}

export function recentlyBanned(chatId, userId) {
  return kv.get(`phase4:ban:${chatId}:${userId}`).catch(() => null);
}

export async function moderate(chatId, userId, action, { seconds = 0, snapshot, permissionPatch } = {}) {
  const target = snapshot ?? await member(chatId, userId);
  if (await protectedMember(chatId, userId, target)) return false;
  const who = ids(chatId, userId);
  if (action === 'ban' || action === 'kick') {
    if (await shieldedMemberAction('banChatMember')(who) === false) return false;
    if (action === 'ban') return true;
  }
  if (['unban', 'kick'].includes(action)) {
    return await shieldedMemberAction('unbanChatMember')({ ...who, only_if_banned: true }) !== false;
  }
  if (absent(target?.status) || await recentlyBanned(chatId, userId)) return false;
  if (action === 'mute') {
    return await api.restrictChatMember({
      ...who, permissions: permissionPatch || permissions(false),
      ...(seconds > 0 && { until_date: Math.floor(Date.now() / 1000) + seconds }),
    }) !== false;
  }
  if (action === 'unmute') {
    const group = await api.getChat({ chat_id: chatId }).catch(() => null);
    const restore = group?.permissions?.can_send_messages ? group.permissions : permissions(true);
    if (await api.restrictChatMember({ ...who, permissions: permissionPatch || restore }) === false) return false;
    await purgeMutes(chatId, userId);
    return true;
  }
  return false;
}

export function shieldedMemberAction(method) {
  return async params => {
    const { chat_id: chatId, user_id: userId } = params;
    if (!(Number(chatId) < 0) || !(userId > 0)) return api[method](params);
    const key = `phase4:ban:${chatId}:${userId}`;
    if (method === 'restrictChatMember') {
      if (await recentlyBanned(chatId, userId) || absent((await member(chatId, userId))?.status)) return false;
      return api[method](params);
    }
    if (method === 'unbanChatMember') {
      const result = await api[method](params);
      if (result !== false) await kv.delete(key);
      return result;
    }
    await kv.set(key, true, { ttl: 180 });
    let result;
    try {
      result = await api[method](params);
    } catch (err) {
      await kv.delete(key).catch(() => {});
      throw err;
    }
    if (result === false) await kv.delete(key);
    else await purgeMutes(chatId, userId, true).catch(() => {});
    return result;
  };
}

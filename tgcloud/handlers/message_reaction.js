import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { cache } from 'sdk';
import { api } from '../lib/tg_api.js';
import { escapeHtml, getGroupSetting, isOwner, notifyOwnerDm, parseBoolSetting, sendTempReply } from '../lib/config.js';

async function handleUpdate (mr) {
  if (!await isPowerEnabled()) return;
  if (!mr || !mr.chat || !mr.user) return;
  const chatId = mr.chat.id;
  const uid = mr.user.id;
  if (!uid || mr.user.is_bot || (await isOwner(uid))) return;

  const newReacts = Array.isArray(mr.new_reaction) ? mr.new_reaction : [];
  if (!newReacts.length) return;

  const locked = parseBoolSetting(await getGroupSetting(chatId, 'reaction_lock', '0'), false);
  if (!locked) return;

  // Warn user gently (rate-limited once per 2 mins) & notify owner
  if (await cache.add(`rlk_warn:${chatId}:${uid}`, 1, { ttl: 120 }).catch(() => false)) {
    await sendTempReply(
      chatId,
      `🔒 <b>Reaction Lock Active:</b> ${escapeHtml(mr.user.first_name || 'Member')}, non-owner reactions are locked in this group.`,
      { deleteAfterSec: 10 }
    );
    await notifyOwnerDm(
      `🔒 <b>Reaction Lock Alert</b> in <b>${escapeHtml(mr.chat.title || String(chatId))}</b>\n👤 ${escapeHtml(mr.user.first_name || 'User')} (<code>${uid}</code>) reacted on msg <code>#${mr.message_id}</code>.`
    );
  }
}

export default protectUpdate('message_reaction', handleUpdate);

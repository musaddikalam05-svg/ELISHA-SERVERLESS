import { protectUpdate } from '../lib/runtime_ready.js';
import { isPowerEnabled } from '../lib/power.js';
import { trackRaidJoins } from '../lib/moderation.js';
import { api } from '../lib/tg_api.js';
import { escapeHtml, getGroupSetting, isOwner, notifyOwnerDm } from '../lib/config.js';
import { workerDemoteBot, workerNeutralizeAdmin } from '../lib/worker_client.js';
import { handleOwnerMuteNativeSync } from '../lib/phase8_studios.js';

async function handleUpdate (cm) {
  if (!await isPowerEnabled()) return;
  if (!cm || !cm.chat || !cm.new_chat_member) return;
  const chatId = cm.chat.id;
  const actor = cm.from;
  const target = cm.new_chat_member.user;
  const newStatus = cm.new_chat_member.status;
  if (!target || !actor) return;

  if (['group', 'supergroup'].includes(cm.chat.type) && newStatus === 'member' &&
      ['left', 'kicked'].includes(cm.old_chat_member?.status) && !target.is_bot) {
    await trackRaidJoins(chatId, [target]).catch(() => {});
  }

  // Owner Mute Guard native UI sync
  await handleOwnerMuteNativeSync(cm).catch(() => {});

  const isJoinedOrPromoted = newStatus === 'member' || newStatus === 'administrator';
  if (target.is_bot && isJoinedOrPromoted) {
    const me = await api.getMe().catch(() => null);
    if (me && target.id === me.id) return;
    if (await isOwner(actor.id)) return;

    const guardOn = (await getGroupSetting(chatId, 'block_adding_bots', '1')) !== '0';
    if (!guardOn) return;

    let botApiBan = false;
    try {
      await api.banChatMember({ chat_id: chatId, user_id: target.id });
      botApiBan = true;
    } catch {
      // Railway Telethon handles admin-bots
    }

    const demoteRes = await workerDemoteBot(chatId, target.id, true);
    const neutRes = await workerNeutralizeAdmin(chatId, actor.id);

    await notifyOwnerDm(
      `🚨 <b>UNAUTHORIZED BOT BLOCKED (HYBRID SHIELD)</b>\n` +
        `━━━━━━━━━━━━━━━━━━\n` +
        `• <b>Group:</b> ${escapeHtml(cm.chat.title || String(chatId))} (<code>${chatId}</code>)\n` +
        `• <b>Bot:</b> @${escapeHtml(target.username || String(target.id))} (<code>${target.id}</code>)\n` +
        `• <b>Added By:</b> ${escapeHtml(actor.first_name || 'Admin')} (<code>${actor.id}</code>)\n` +
        `• <b>Bot API Ban:</b> <code>${botApiBan}</code>\n` +
        `• <b>Railway Telethon Demote/Kick:</b> <code>${demoteRes.ok ? 'SUCCESS' : (demoteRes.error || 'FAIL')}</code>\n` +
        `• <b>Rogue Admin Neutralized (add_admins=OFF):</b> <code>${neutRes.ok ? 'YES' : (neutRes.error || 'SKIP')}</code>`
    );
  }
}

export default protectUpdate('chat_member', handleUpdate);

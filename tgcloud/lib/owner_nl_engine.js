import { db } from 'sdk';
import { api } from './tg_api.js';
import { eq, and } from 'sdk/db';
import { groups, chupLocks, totalSilenceSettings, quietModeSettings } from '../schema.js';
import { escapeHtml, isOwner, nowSec, safeRun, sendTempReply, setGroupSetting } from './config.js';
import { addWarning } from './moderation.js';
import { approveMemberWithDefaults, buildApprovePermsPanel, getRealReplyUser } from './approve_perms.js';
import { loadOwnerAiCfg, savePersonalMute, removePersonalMute } from './phase8_studios.js';

const ELISHA_WORD_RE = /(?:^|[\s,@!?.:;"'(\[])elisha(?:$|[\s,!?.:;"')\]])/i;
const ACTION_HINT_RE_EXTRA = /\b(?:night\s*mode|class\s*mode|day\s*mode|emergency\s*mute|status)\b/i;
const ACTION_HINT_RE = /\b(?:mute|unmute|chup|bol|ban|unban|kick|nikal|bhaga|warn|pin|unpin|delete|del|uda|hata|approve|unapprove|close|reopen|band|bnd|khol|allow|block|sticker|stickers|gif|gifs|photo|photos|video|videos|link|links|forward|forwards|whole\s+group|sabko)\b/i;

function parseDurationSec(text) {
  let total = 0;
  const re = /\b(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|h|hr|hrs|hour|hours|ghanta|ghante|d|day|days|din)\b/gi;
  let m;
  while ((m = re.exec(text)) !== null) {
    const val = Number(m[1]);
    const u = m[2].toLowerCase();
    if (u.startsWith('s')) total += val;
    else if (u.startsWith('m')) total += val * 60;
    else if (u.startsWith('h') || u.startsWith('gh')) total += val * 3600;
    else if (u.startsWith('d')) total += val * 86400;
  }
  return total > 0 ? Math.max(30, total) : 0;
}

export async function tryHandleOwnerNlAction(msg) {
  if (!msg || !msg.chat || msg.chat.type === 'private') return false;
  const uid = msg.from?.id || 0;
  if (!(await isOwner(uid))) return false;
  const raw = (msg.text || msg.caption || '').trim();
  if (!raw || raw.startsWith('/')) return false;
  if (!ELISHA_WORD_RE.test(raw) || (!ACTION_HINT_RE.test(raw) && !ACTION_HINT_RE_EXTRA.test(raw))) return false;

  const aiCfg = await loadOwnerAiCfg();
  if (!aiCfg.enabled) return false;
  const low = raw.toLowerCase();
  const chatId = msg.chat.id;
  const threadId = msg.message_thread_id || 0;
  const repUser = getRealReplyUser(msg);
  const repMsg = repUser ? msg.reply_to_message : null;
  const tName = repUser ? escapeHtml(repUser.first_name || 'Member') : '';

  // 0. Exact owner_phrase_engine.py: Night Mode / Class Mode / Emergency Mute + quiet ✅ reaction!
  const parseHhmm = (h, m) => Math.max(0, Math.min(1439, Number(h) * 60 + Number(m || 0)));
  const timeMatch = low.match(/(\d{1,2})(?::(\d{2}))?\s*(?:to|se|-)\s*(\d{1,2})(?::(\d{2}))?/);
  if (/\b(?:night\s*mode|raat\s*mode)\b/i.test(low)) {
    const cur = (await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null)) || { chatId, nightEnabled: false, nightStartMinute: 1380, nightEndMinute: 360, dayEnabled: false, dayStartMinute: 540, dayEndMinute: 1020 };
    const next = { ...cur, updatedAt: nowSec() };
    if (timeMatch) {
      next.nightStartMinute = parseHhmm(timeMatch[1], timeMatch[2]);
      next.nightEndMinute = parseHhmm(timeMatch[3], timeMatch[4]);
      next.nightEnabled = true;
    } else if (/\b(?:off|band|disable)\b/i.test(low)) next.nightEnabled = false;
    else if (/\b(?:on|chalu|enable|start)\b/i.test(low)) next.nightEnabled = true;
    await safeRun(db.insert(quietModeSettings).values(next).onConflictDoUpdate({ target: quietModeSettings.chatId, set: next }));
    await api.setMessageReaction({ chat_id: chatId, message_id: msg.message_id, reaction: [{ type: 'emoji', emoji: '✅' }] }).catch(() => {});
    return true;
  }
  if (/\b(?:class\s*mode|day\s*mode)\b/i.test(low)) {
    const cur = (await db.select().from(quietModeSettings).where(eq(quietModeSettings.chatId, chatId)).get().catch(() => null)) || { chatId, nightEnabled: false, nightStartMinute: 1380, nightEndMinute: 360, dayEnabled: false, dayStartMinute: 540, dayEndMinute: 1020 };
    const next = { ...cur, updatedAt: nowSec() };
    if (timeMatch) {
      next.dayStartMinute = parseHhmm(timeMatch[1], timeMatch[2]);
      next.dayEndMinute = parseHhmm(timeMatch[3], timeMatch[4]);
      next.dayEnabled = true;
    } else if (/\b(?:off|band|disable)\b/i.test(low)) next.dayEnabled = false;
    else if (/\b(?:on|chalu|enable|start)\b/i.test(low)) next.dayEnabled = true;
    await safeRun(db.insert(quietModeSettings).values(next).onConflictDoUpdate({ target: quietModeSettings.chatId, set: next }));
    await api.setMessageReaction({ chat_id: chatId, message_id: msg.message_id, reaction: [{ type: 'emoji', emoji: '✅' }] }).catch(() => {});
    return true;
  }
  if (/\bemergency\s*mute\b/i.test(low)) {
    const turnOff = /\b(?:off|band|disable|khol)\b/i.test(low);
    await setGroupSetting(chatId, 'emergency_mute', turnOff ? '0' : '1');
    await api.setMessageReaction({ chat_id: chatId, message_id: msg.message_id, reaction: [{ type: 'emoji', emoji: '✅' }] }).catch(() => {});
    return true;
  }

  // 1. Quick Group AI Silence / Resume ("Elisha chup" / "Elisha bol") without reply
  if (!repUser && /\belisha\s+(?:chup|shaant|quiet|silent)\b/i.test(low) && !/whole\s+group|sabko|group/.test(low)) {
    await safeRun(db.update(groups).set({ aiEnabled: false }).where(eq(groups.id, chatId)));
    await sendTempReply(chatId, '🔕 Group AI paused. Resume karne ke liye <code>Elisha bol</code> likho.', { threadId, deleteAfterSec: 10 });
    return true;
  }
  if (!repUser && /\belisha\s+(?:bol|wapas|start|on)\b/i.test(low) && !/whole\s+group|group/.test(low)) {
    await safeRun(db.update(groups).set({ aiEnabled: true }).where(eq(groups.id, chatId)));
    await sendTempReply(chatId, '✨ Group AI resumed! Boliye kya haal hai? 😊', { threadId, deleteAfterSec: 10 });
    return true;
  }

  // 2. Whole-group Total Silence / Unmute
  if (/\b(?:unmute\s+whole\s+group|group\s+khol|unmute\s+group|sabko\s+unmute|silence\s+off|total\s+silence\s+off)\b/i.test(low)) {
    await safeRun(db.insert(totalSilenceSettings).values({ chatId, enabled: false, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: false, updatedAt: nowSec() } }));
    await api.setChatPermissions({ chat_id: chatId, permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true } }).catch(() => {});
    await sendTempReply(chatId, '🔓 <b>Whole Group Unmuted!</b> Total Silence OFF.', { threadId, deleteAfterSec: 12 });
    return true;
  }
  if (/\b(?:mute\s+whole\s+group|group\s+band|mute\s+group|sabko\s+chup|silence\s+on|total\s+silence\s+on)\b/i.test(low)) {
    await safeRun(db.insert(totalSilenceSettings).values({ chatId, enabled: true, updatedAt: nowSec() }).onConflictDoUpdate({ target: totalSilenceSettings.chatId, set: { enabled: true, updatedAt: nowSec() } }));
    await sendTempReply(chatId, '🤐 <b>Whole Group Muted!</b> Total Silence ON.', { threadId, deleteAfterSec: 12 });
    return true;
  }

  // 3. Forum Topic Close / Reopen
  if (threadId > 0 && /\b(?:topic\s+close|close\s+topic|topic\s+band)\b/i.test(low)) {
    await api.closeForumTopic({ chat_id: chatId, message_thread_id: threadId }).catch(() => {});
    await sendTempReply(chatId, '🔒 Forum topic closed.', { threadId, deleteAfterSec: 8 });
    return true;
  }
  if (threadId > 0 && /\b(?:topic\s+reopen|reopen\s+topic|open\s+topic|topic\s+khol)\b/i.test(low)) {
    await api.reopenForumTopic({ chat_id: chatId, message_thread_id: threadId }).catch(() => {});
    await sendTempReply(chatId, '🔓 Forum topic reopened.', { threadId, deleteAfterSec: 8 });
    return true;
  }

  // 4. Media / Link Locks ("Elisha stickers band karo", "Elisha links allow karo")
  const lockMap = [
    [/\b(?:stickers?|stikers?)\b/i, 'media_sticker', 'Stickers', true],
    [/\b(?:gifs?|animations?)\b/i, 'media_gif', 'GIFs', true],
    [/\b(?:photos?|pics?|images?)\b/i, 'media_photo', 'Photos', true],
    [/\b(?:videos?|vids?)\b/i, 'media_video', 'Videos', true],
    [/\b(?:forwards?|fwd)\b/i, 'forwards_allowed', 'Forwards', true],
    [/\b(?:links?|urls?)\b/i, 'block_links', 'Link Filter', false],
  ];
  const isTurnOff = /\b(?:band|bnd|block|rok|off|disable|lock)\b/i.test(low);
  const isTurnOn = /\b(?:khol|allow|unblock|on|enable|unlock)\b/i.test(low);
  if (!repUser && (isTurnOff || isTurnOn)) {
    for (const [re, key, label, allowStyle] of lockMap) {
      if (re.test(low)) {
        const val = allowStyle ? (isTurnOn ? '1' : '0') : (isTurnOff ? '1' : '0');
        await setGroupSetting(chatId, key, val);
        const stateTxt = allowStyle ? (val === '1' ? '✅ Allowed' : '🚫 Blocked') : (val === '1' ? '🚫 Blocked' : '✅ Allowed');
        await sendTempReply(chatId, `⚙️ <b>${label}:</b> ${stateTxt}`, { threadId, deleteAfterSec: 12 });
        return true;
      }
    }
  }

  // 5. Replied User / Message Actions
  if (!repUser || !repMsg) return false;
  if (await isOwner(repUser.id)) return false;

  if (/\b(?:delete|del|uda|hata)\b/i.test(low)) {
    await api.deleteMessage({ chat_id: chatId, message_id: repMsg.message_id }).catch(() => {});
    await api.deleteMessage({ chat_id: chatId, message_id: msg.message_id }).catch(() => {});
    return true;
  }
  if (/\bunpin\b/i.test(low)) {
    await api.unpinChatMessage({ chat_id: chatId, message_id: repMsg.message_id }).catch(() => {});
    await sendTempReply(chatId, '📌 Unpinned message.', { threadId, deleteAfterSec: 8 });
    return true;
  }
  if (/\bpin\b/i.test(low)) {
    await api.pinChatMessage({ chat_id: chatId, message_id: repMsg.message_id, disable_notification: false }).catch(() => {});
    await sendTempReply(chatId, '📌 Pinned message!', { threadId, deleteAfterSec: 8 });
    return true;
  }
  if (/\bunmute\b/i.test(low)) {
    await api.restrictChatMember({
      chat_id: chatId,
      user_id: repUser.id,
      permissions: { can_send_messages: true, can_send_photos: true, can_send_videos: true, can_send_other_messages: true },
    }).catch(() => {});
    await safeRun(db.delete(chupLocks).where(and(eq(chupLocks.chatId, chatId), eq(chupLocks.userId, repUser.id))));
    await removePersonalMute(chatId, repUser.id);
    await sendTempReply(chatId, `🔊 Unmuted <b>${tName}</b>.`, { threadId, deleteAfterSec: 10 });
    return true;
  }
  if (/\bmute\b/i.test(low)) {
    const dur = parseDurationSec(low);
    await api.restrictChatMember({
      chat_id: chatId,
      user_id: repUser.id,
      ...(dur > 0 ? { until_date: nowSec() + dur } : {}),
      permissions: { can_send_messages: false },
    }).catch(() => {});
    await savePersonalMute(chatId, repUser.id, { name: repUser.first_name || 'Member', durationSec: dur, mutedByOwner: true });
    await sendTempReply(chatId, `🔇 Muted <b>${tName}</b>${dur > 0 ? ` for <code>${Math.round(dur / 60)}m</code>` : ''} (🛡️ Owner Protected).`, { threadId, deleteAfterSec: 12 });
    return true;
  }
  if (/\bchup\b/i.test(low)) {
    await safeRun(db.insert(chupLocks).values({ chatId, userId: repUser.id, untilTs: 0, lockedBy: uid }).onConflictDoUpdate({ target: [chupLocks.chatId, chupLocks.userId], set: { untilTs: 0, lockedBy: uid } }));
    await sendTempReply(chatId, `🤫 <b>${tName}</b> ab <code>/chup</code> lock mein hai.`, { threadId, deleteAfterSec: 10 });
    return true;
  }
  if (/\bunban\b/i.test(low)) {
    await api.unbanChatMember({ chat_id: chatId, user_id: repUser.id, only_if_banned: true }).catch(() => {});
    await sendTempReply(chatId, `✅ Unbanned <b>${tName}</b>.`, { threadId, deleteAfterSec: 10 });
    return true;
  }
  if (/\bban\b/i.test(low)) {
    await api.banChatMember({ chat_id: chatId, user_id: repUser.id }).catch(() => {});
    await sendTempReply(chatId, `🔨 Banned <b>${tName}</b>.`, { threadId, deleteAfterSec: 12 });
    return true;
  }
  if (/\b(?:kick|nikal|bhaga)\b/i.test(low)) {
    await api.banChatMember({ chat_id: chatId, user_id: repUser.id }).catch(() => {});
    await api.unbanChatMember({ chat_id: chatId, user_id: repUser.id, only_if_banned: true }).catch(() => {});
    await sendTempReply(chatId, `👢 Kicked <b>${tName}</b>.`, { threadId, deleteAfterSec: 12 });
    return true;
  }
  if (/\bwarn\b/i.test(low)) {
    const cnt = await addWarning(chatId, repUser.id, 'Owner NL warn');
    await sendTempReply(chatId, `⚠️ Warned <b>${tName}</b> (<code>${cnt}/5</code>).`, { threadId, deleteAfterSec: 12 });
    return true;
  }
  if (/\bapprove\b/i.test(low)) {
    const perms = await approveMemberWithDefaults(chatId, repUser.id, msg.from.id);
    const panel = buildApprovePermsPanel(chatId, repUser.id, repUser.first_name || String(repUser.id), perms);
    await api.sendMessage({ chat_id: chatId, text: panel.text, parse_mode: 'HTML', reply_markup: panel.reply_markup, ...(threadId ? { message_thread_id: threadId } : {}) });
    return true;
  }
  return false;
}

import { api, db } from 'sdk';
import { escapeHtml, isChatAdmin, isOwner, nowSec } from '../config.js';
import { askElishaAi } from '../ai_client.js';
import { hasModerationLink, ownerActionNotice } from './ban_words.js';
import { member, moderate, protectedMember } from './moderation_shield.js';
import { aiJson } from './profanity.js';
import { answer, button, deleteMessage, edit, fullName, groupMessage, jumpLink, markup, mention, send } from './shared.js';

const pair = (chatId, userId) => ({ ':c': chatId, ':u': userId });
const mute = (cid, uid) => db.get('SELECT expires_at FROM phase4_smart_mutes WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
const clear = (cid, uid) => db.run('DELETE FROM phase4_smart_mutes WHERE chat_id=:c AND user_id=:u', pair(cid, uid));
const reviewPrompt = "\nYou are a multilingual Telegram group safety moderator.\n\nAnalyze the following message in any language or script.\nDetect inappropriate behaviour such as:\n- Serious harassment or bullying\n- Hate speech or hateful targeting\n- Threats\n- Severe personal abuse\n- Sexual or otherwise inappropriate content\n- Repeated targeted humiliation\n\nIMPORTANT DECISION RULES:\n- Default to flag=false when the meaning is ambiguous or unclear.\n- Do not flag casual banter, light roasting, memes, sarcasm, or friendly teasing.\n- Do not flag isolated mild slang or non-targeted informal language.\n- Do not flag disagreement, criticism, frustration, or ordinary debate unless it becomes severe personal abuse, threats, hate speech, or targeted harassment.\n- Flag only clear and meaningful violations supported by the actual message.\n- Sexual content means explicit sexual or vulgar content, not innocent educational discussion.\n- Consider context and intent; do not judge a message only because it contains a slang word.\n- Never punish a user for a harmless message merely because it could be interpreted negatively.\n\nDo not flag normal jokes, friendly teasing, academic discussion,\nordinary disagreement, or harmless slang.\n\nReturn ONLY valid JSON in this exact format:\n{\n  \"flag\": true or false,\n  \"review\": \"short neutral review in English, maximum 180 characters\"\n}\n\nDo not repeat offensive words, slurs, sexual details, or the original\nmessage in the review. If uncertain, return flag false.\n\nMESSAGE:\n";

// As in the Python registration, detect/auto-delete are available to callers
// while the production update router only registers the alert actions.
export async function smartAutoDelete(msg) {
  if (!groupMessage(msg) || !msg.from || msg.from.is_bot || hasModerationLink(msg)) return false;
  const cid = msg.chat.id, uid = msg.from.id;
  const row = await mute(cid, uid);
  if (!row) return false;
  if (row.expires_at <= nowSec()) {
    await clear(cid, uid);
    return false;
  }
  if (await protectedMember(cid, uid)) return false;
  await deleteMessage(msg);
  return true;
}

export async function smartAiDetection(msg) {
  const text = (msg.text || msg.caption || '').trim();
  if (!groupMessage(msg) || !msg.from || msg.from.is_bot || text.length < 2 || text.startsWith('/') || hasModerationLink(msg)) return false;
  const cid = msg.chat.id, uid = msg.from.id;
  if (await isChatAdmin(cid, uid) || await mute(cid, uid)) return false;
  const response = await askElishaAi({ chatId: cid, prompt: reviewPrompt + text.slice(0, 2500), maxTokens: 160 }).catch(() => null);
  const verdict = aiJson(response?.text);
  if (verdict?.flag !== true) return false;
  const claim = await db.run('INSERT OR IGNORE INTO phase4_smart_mutes VALUES (:c,:u,:t)', { ...pair(cid, uid), ':t': nowSec() + 1800 });
  if (!claim.rowsAffected) return false;
  const review = escapeHtml(String(verdict.review || 'Potentially inappropriate behaviour detected.').trim().replace(/\s+/g, ' ').slice(0, 180));
  const rows = [];
  const jump = jumpLink(msg);
  if (jump) rows.push([{ text: '🔗 Jump to message', url: jump }]);
  rows.push([button('🔓 Unmute', `sm:unmute:${cid}:${uid}`), button('🚫 Ban', `sm:ban:${cid}:${uid}`), button('👢 Kick', `sm:kick:${cid}:${uid}`)]);
  await send({ chat: msg.chat }, `🟡 <b>Content Review Required</b>\n\n👤 <b>User:</b> ${mention(uid, fullName(msg.from))}\n📍 <b>Group:</b> ${escapeHtml(msg.chat.title || 'Group')}\n\n💬 <b>Reason:</b>\n${review}\n\n🔇 <b>Temporary Mute:</b> 30 minutes`, { reply_markup: markup(rows) }).catch(() => {});
  return true;
}

export async function handleSmartModerationCallback(cq) {
  const [prefix, action, rawChat, rawUser] = String(cq.data).split(':');
  if (prefix !== 'sm') return false;
  const cid = Number(rawChat), uid = Number(rawUser);
  if (!cid || !uid) await answer(cq, '🙂‍↔️ Invalid action.', true);
  else if (!await isChatAdmin(cid, cq.from.id)) await answer(cq, '🚫 Only group admins can use this.', true);
  else {
    const target = await member(cid, uid);
    if (await protectedMember(cid, uid, target)) {
      await answer(cq, await isOwner(uid) ? '🛡️ This user is protected.' : target?.status === 'creator' ? '👑 Group owner cannot be moderated.' : '🛡️ Another administrator cannot be moderated.', true);
      return true;
    }
    try {
      const [result, label] = {
        unmute: ['🔓 Auto-delete stopped.', '✅ Unmuted by an admin.'],
        ban: ['🚫 User banned.', '🚫 Banned by an admin.'],
        kick: ['👢 User kicked.', '👢 Kicked by an admin.'],
      }[action] || ['🙂‍↔️ Unknown action.', '👢 Kicked by an admin.'];
      if (['ban', 'kick'].includes(action) && !await moderate(cid, uid, action, { snapshot: target })) throw new Error('Permission denied');
      if (['unmute', 'ban', 'kick'].includes(action)) await clear(cid, uid);
      const msg = cq.message;
      if (msg?.text != null) await edit(cq, msg.text + '\n\n' + label, markup([]), false);
      else if (msg?.caption != null) await api.editMessageCaption({ chat_id: msg.chat.id, message_id: msg.message_id, caption: msg.caption + '\n\n' + label, reply_markup: markup([]) });
      await ownerActionNotice(cid, msg?.chat.title, label.slice(0, -1), uid, fullName(target?.user), cq.from.id, 'Smart Moderation alert', msg?.message_thread_id);
      await answer(cq, result, true);
    } catch {
      await answer(cq, '🙂‍↔️ Action failed. Check bot permissions.', true);
    }
  }
  return true;
}

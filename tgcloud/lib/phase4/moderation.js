import { api, db } from 'sdk';
import { escapeHtml, isOwner } from '../config.js';
import { workerResolveEntity } from '../worker_client.js';
import { ownerActionNotice } from './ban_words.js';
import { canModerate, member, moderate } from './moderation_shield.js';
import { fullName, groupMessage, mention, send } from './shared.js';

const command = /^(?:(?:Elisha\s+)|\/)(ban|unban|kick)\b(?:@\w+)?/i;
const service = ['forum_topic_created', 'forum_topic_edited', 'forum_topic_closed', 'forum_topic_reopened', 'general_forum_topic_hidden', 'general_forum_topic_unhidden'];
export const replyUser = msg => service.some(key => msg.reply_to_message?.[key]) ? null : msg.reply_to_message?.from;
export const divider = '▬▬▬▬▬▬▬▬▬▬▬▬▬▬▬';
export const card = (title, lines) => [divider, title, '✼ ✧ ₊', divider, ...lines, divider].join('\n');

async function resolveName(name, warnings = false) {
  const resolved = await workerResolveEntity(name, false);
  const user = resolved?.user || resolved?.entity || resolved;
  if (resolved?.ok && user?.id) return user;
  const rows = await db.all(`SELECT id,username,first_name,last_name FROM users
    WHERE lower(username)=lower(:name)${warnings ? '' : ' OR lower(first_name)=lower(:name)'} LIMIT 2`, { ':name': name });
  return rows.length === 1 ? rows[0] : null;
}

export async function resolveTarget(msg, rest, warning = false) {
  const reply = replyUser(msg);
  if (!warning && reply) return reply;
  const named = rest.match(/@([A-Za-z0-9_]{1,32})/)?.[1];
  const mentionEntity = msg.entities?.find(ent => ent.type === 'text_mention' && ent.user);
  if (warning && named) return resolveName(named, true);
  if (warning && mentionEntity) return mentionEntity.user;
  const digits = rest.match(/(?<![A-Za-z0-9_])\d{5,15}(?![A-Za-z0-9_])/)?.[0];
  if (digits) {
    const id = Number(digits);
    return (await member(msg.chat.id, id))?.user || { id, first_name: `User ${id}` };
  }
  if (mentionEntity) return mentionEntity.user;
  if (named) return resolveName(named);
  if (!warning && /^elisha\s/i.test(msg.text) && /^[\w.-]+$/.test(rest)) return resolveName(rest);
  return reply;
}

export async function botModerationRole(chatId) {
  const bot = await api.getMe().catch(() => null);
  return bot ? member(chatId, bot.id) : null;
}

export async function handleModerationCommand(msg) {
  if (!groupMessage(msg)) return false;
  const raw = String(msg.text || '').trim();
  const match = raw.match(command);
  if (!match) return false;
  if (!await canModerate(msg)) return true;
  const cid = msg.chat.id;
  const action = match[1].toLowerCase();
  const reply = (text, key, html = true) => send(msg, text, { reply: true, key, html });
  const bot = await botModerationRole(cid);
  if (bot?.status !== 'creator' && !(bot?.status === 'administrator' && bot.can_restrict_members)) {
    await reply('🙂‍↔️ I need <b>Ban Users</b> permission to use this moderation command.', 'group_buk_permission');
    return true;
  }
  const rest = raw.slice(match[0].length).trim();
  const target = await resolveTarget(msg, rest);
  if (!target) {
    await reply('⚠️ <b>Target user not found.</b>\nPlease verify the username or user ID and try again.', 'group_buk_target_missing');
    return true;
  }
  const uid = target.id;
  const name = target.first_name || target.username || 'User';
  if (await isOwner(uid)) return true;
  const current = await member(cid, uid);
  if (current?.user?.id !== uid) {
    await reply("🙂‍↔️ I couldn't find that member in this group.", 'group_buk_member_missing', false);
    return true;
  }
  if (current.status === 'creator') return true;
  if (current.status === 'administrator') {
    await reply("🛡️ This user is an administrator.\n🙂‍↔️ I can't moderate another admin.", 'group_buk_admin_protected', false);
    return true;
  }
  if (action === 'kick' && ['left', 'kicked'].includes(current.status)) {
    await reply('ℹ️ This user is not currently in this group.', 'group_buk_member_left', false);
    return true;
  }
  if (action !== 'unban' && !['member', 'restricted', 'left', 'kicked'].includes(current.status)) {
    await reply('🙂‍↔️ This user cannot be moderated.', 'group_buk_invalid_target', false);
    return true;
  }
  const who = '👤 User: ' + mention(uid, name);
  try {
    if (!await moderate(cid, uid, action, { snapshot: current })) return true;
    if (action === 'ban') {
      const actor = msg.from ? fullName(msg.from) : msg.sender_chat?.title || 'Unknown admin';
      const reason = replyUser(msg) ? rest : rest.replace(/^\S+(?:\s+|$)/, '');
      await reply(`══════════════════════\n☾ 🔨 <b>𝗕𝗔𝗡𝗡𝗘𝗗</b> 🔨 ☾\n˚ ✧ ˚ ✧ ˚ ✧ ˚\n══════════════════════\n\n${who}\n🛡 Banned by: ${escapeHtml(actor)}${reason ? '\n📝 Reason: ' + escapeHtml(reason) : ''}\n\n══════════════════════`, 'group_ban_success');
    } else if (action === 'unban') {
      await reply(card('🔓 <b>𝚄𝙽𝙱𝙰𝙽𝙽𝙴𝙳</b> 🔓', [who, '<blockquote>✅ <b>Status:</b> can chat again</blockquote>']), 'group_unban_success');
    } else {
      await reply(card('👢 <b>KICKED</b> 👢', [who, '🛡️ Status: <b>removed from group</b>']), 'group_kick_success');
    }
    const label = { ban: '🚫 Banned', unban: '🔓 Unbanned', kick: '👢 Kicked' }[action];
    await ownerActionNotice(cid, msg.chat.title, `${label} by an admin`, uid, name, msg.from?.id, `/${action} command`, msg.message_thread_id);
  } catch {
    if (action === 'unban') await reply('🙂‍↔️ Unable to unban this user.', 'group_unban_failure', false);
    else await reply(`🙂‍↔️ Unable to ${action} this user.\nPlease check my admin permissions.`, 'group_buk_action_failure', false);
  }
  return true;
}
